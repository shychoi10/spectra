#!/usr/bin/env python3
"""phase11_collection.py — TS·TR 증분 수집과 재시도를 실행한다.

Spec: docs/common/process/internal_update_guide.md §3~4.
Ontology: 직접 적재하지 않음. 후속 적재는 ontology/schema/tdoc-ontology.ttl을 따른다.
Cycle: Phase-11 TS-0·TR-0의 수집 및 상태 기록.
배경: WG별 대상 범위·고정 ZIP·TR 영향 검사는 각 진입점에서 지정한다.
사용: WG tasks/ts_collect.py·tr_collect.py에서 run_collection을 호출한다.
LLM 호출: 없음.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path
import sys

_COMMON = Path(__file__).resolve().parents[6] / "scripts/common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
from common.operation_targets import bounded_spec_targets, bounded_update_scope


def check_tr_impact_csv(config, tr_number: str, *, logger) -> bool:
    """TR 영향 CSV에 해당 TR이 등록되어 있는지 확인한다."""
    if not config.tr_impact_csv.exists():
        logger.warning("TRImpact CSV 미존재: %s", config.tr_impact_csv)
        return False
    with open(config.tr_impact_csv, encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if (row.get("trNumber") or row.get("tr_number", "")).strip() == tr_number:
                return True
    return False


def run_collection(config, state, targets=None, dry_run: bool = False, *,
                   family: str, scanner_factory, logger, check_impact=None) -> dict:
    """선택한 문서의 수집·재시도 상태를 기록하고 스캐너 연결을 항상 정리한다.

    TS는 설정된 규격 범위와 고정 ZIP을 사용한다. TR은 기존 추적 목록을 기본
    범위로 사용하고, 신규 TR의 영향 CSV 등록 여부를 별도로 보고한다.
    """
    if family not in {"ts", "tr"}:
        raise ValueError(f"unsupported collection family: {family}")
    is_tr = family == "tr"
    if is_tr and check_impact is None:
        raise ValueError("TR collection requires an impact CSV checker")
    start_time = datetime.now(timezone.utc)
    if targets is not None:
        specs = targets
    elif is_tr:
        specs = list(state.get_all_tr_versions())
    else:
        specs = config.ts_scope_specs
    scope = bounded_update_scope()
    if scope is not None:
        specs = bounded_spec_targets(scope, config.wg_name, family, targets)
        if not dry_run:
            raise ValueError("제한 구축의 원문 수집은 generation 검증이 연결될 때까지 명시 대상 dry-run만 "
                             "지원합니다. 최초 manifest와 현재 KG/VDB를 보존합니다")
    if not specs:
        if is_tr:
            logger.warning("대상 TR 범위가 비어 수집을 생략합니다")
        return {
            "status": "SUCCESS", "collected": [], "skipped": [], "failed": [],
            **({"new_trs": []} if is_tr else {}),
            "collected_count": 0, "unchanged_count": 0, "failed_count": 0,
            "total_scanned": 0, "start_time": start_time.isoformat(),
            "end_time": datetime.now(timezone.utc).isoformat(),
        }
    options = {"ftp_root_url": config.ftp_root_url,
               "timeout": config.ftp_timeout, "verify_ssl": config.ftp_verify_ssl}
    if not is_tr and getattr(config, "ts_pinned_archives", {}):
        options["pinned_archives"] = config.ts_pinned_archives
    scanner = scanner_factory(**options)
    try:
        if scope is not None:
            scanner.restrict_releases(scope["selection"]["releases"])
        versions = getattr(state, f"get_all_{family}_versions")
        results = scanner.scan_versions(specs, versions())
        if scope is not None:
            for scanned in results:
                if scanned.doc_number not in specs:
                    raise ValueError("FTP 결과에 선택 범위 밖 규격이 포함되어 있다")
                if not scanned.error and (len(scanned.ftp_version) != 3
                        or int(scanned.ftp_version[0], 36) not in scope["selection"]["releases"]):
                    raise ValueError("FTP 결과의 Release가 저장된 구축 범위를 벗어난다")
        collected, skipped, failed, new_trs = [], [], [], []
        for scanned in results:
            if scanned.error:
                failed.append({"spec": scanned.doc_number, "reason": scanned.error})
                continue
            entry = getattr(state, f"get_{family}_entry")(scanned.doc_number)
            pending = entry is not None and entry.get("status") != "completed"
            # 같은 판본이어도 KG·VectorDB 갱신이 중단된 문서는 다시 처리한다.
            if not scanned.changed and not pending:
                skipped.append(scanned.doc_number)
                logger.info("[%s] 변경 없음 (v%s), 건너뜀", scanned.doc_number, scanned.ftp_version)
                continue
            if is_tr and scanned.is_new:
                has_impact = check_impact(config, scanned.doc_number)
                new_trs.append({"tr_number": scanned.doc_number,
                                "version": scanned.ftp_version,
                                "impact_csv_exists": has_impact})
                if not has_impact:
                    logger.warning("[%s] 신규 TR 감지. TRImpact CSV 갱신 후 TR-1 실행 필요",
                                   scanned.doc_number)
            item = {"spec": scanned.doc_number, "version": scanned.ftp_version}
            if is_tr:
                item["is_new"] = scanned.is_new
            if dry_run:
                logger.info("[DRY-RUN] [%s] 다운로드 대상: %s → %s", scanned.doc_number,
                            scanned.state_version or "(신규)", scanned.ftp_version)
                collected.append({**item, "dry_run": True})
                continue
            destination = getattr(config, f"get_{family}_docx_dir")(scanned.doc_number)
            result = scanner.download_and_extract(scanned.doc_number, scanned.zip_filename, destination)
            if result["status"] == "SUCCESS":
                collected.append({**item, "docx_files": result["docx_files"]})
                getattr(state, f"reopen_{family}")(scanned.doc_number)
                getattr(state, f"complete_{family}_task")(scanned.doc_number, 0, {
                    "version": scanned.ftp_version, "docx_files": result["docx_files"],
                })
                if not is_tr and result.get("source"):
                    collected[-1]["source"] = result["source"]
                getattr(state, f"update_{family}_version")(scanned.doc_number, scanned.ftp_version)
            else:
                failed.append({"spec": scanned.doc_number, "reason": result["error"]})
                getattr(state, f"fail_{family}_task")(scanned.doc_number, 0, result["error"])
        status = "FAILED" if failed and not collected else "PARTIAL" if failed else "SUCCESS"
        metrics = {
            "status": status, "collected": collected, "skipped": skipped, "failed": failed,
            "collected_count": len(collected), "unchanged_count": len(skipped),
            "failed_count": len(failed), "total_scanned": len(results),
            "start_time": start_time.isoformat(),
            "end_time": datetime.now(timezone.utc).isoformat(),
        }
        if is_tr:
            metrics.update(new_trs=new_trs, new_tr_count=len(new_trs))
        logger.info("%s-0 완료: 수집 %d / 변경없음 %d / 실패 %d (전체 %d)",
                    family.upper(), len(collected), len(skipped), len(failed), len(results))
        return metrics
    finally:
        scanner.close()
