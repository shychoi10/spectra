#!/usr/bin/env python3
"""
Phase-11 Task TR-1: TR 메타데이터 KG 반영. Spec §3 TR-1 구현.

멱등 전략: "생성 또는 갱신" (MERGE 패턴, trNumber 기준).
호출 전략: 파싱=import(대상 TR만), JSON-LD/Neo4j=subprocess(MERGE 멱등이므로 전체 OK).
선행 조건: Task TS-1 완료 (impactsSection 대상 Section 존재).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-11"))

from core.config_ext import Phase11Config  # noqa: E402
from common.operation_targets import child_environment  # noqa: E402
from core.state_ext import Phase11StateManager, write_json_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_pick  # noqa: E402

import logging  # noqa: E402
logger = logging.getLogger(__name__)


def _import_phase5_parser(config: Phase11Config):
    """Phase-5 파서 WG-aware 지연 import."""
    import importlib.util
    path = config.phase_script(5, "tr-parser", "01_parse_tr_docs.py")
    spec = importlib.util.spec_from_file_location(f"parse_tr_docs_{config.wg_name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_tr_docx(config: Phase11Config, tr_number: str) -> Path | None:
    """TR DOCX 파일 경로 탐색. spec 번호 패턴 매칭으로 본문 선택.

    ZIP에 TDoc 기고문 등 비본문 .docx가 포함될 수 있으므로,
    spec 번호(예: 38769)가 파일명에 포함된 파일을 우선 선택한다.
    그 가운데 Annex 파일과 Redline 판(`_rm.`)은 다른 후보가 남을 때 빼고,
    정리판(`_cl.`)이 있으면 그것을 고른다(Phase-9 discover_tr_files 와 같은 규칙).
    남은 파일이 여러 개면 알파벳 마지막(= 최신 버전)을 반환.
    매칭 파일이 없으면 같은 규칙을 거친 파일 가운데 알파벳 첫 번째를 fallback으로 반환.
    """
    tr_dir = config.get_tr_docx_dir(tr_number)
    if not tr_dir.exists():
        return None

    doc_id = tr_number.replace(".", "").replace("-", "").lower()
    all_docx = [f for f in tr_dir.iterdir()
                if f.suffix.lower() == ".docx" and not f.name.startswith("~")]

    if not all_docx:
        return None

    # spec 번호 패턴 매칭 (예: "38769" in "38769-k00.docx")
    matching = [f for f in all_docx
                if doc_id in f.name.replace("-", "").replace(".", "").lower()]

    # presentation 파일과 표지 제외 (표지 파일명에도 spec 번호가 들어가 알파벳 정렬만으로는
    # 표지가 선택될 수 있음; 표지 판정은 docx_pick, phase-5 select_main_docx와 동일 규칙).
    # 본문 후보가 남을 때만 제외 적용.
    def _prefer_body(files: list[Path]) -> list[Path]:
        body = [f for f in files
                if "presentation" not in f.name.lower()
                and not docx_pick.is_cover(f)]
        return body or files

    # Annex 파일과 Redline 판(`_rm.`)은 본문이 아니다. 이름순으로는 둘 다 본문 뒤에 와서
    # 마지막 판으로 잡히므로 다른 후보가 남을 때 빼고, 정리판(`_cl.`)이 있으면 그것을 고른다.
    def _prefer_main(files: list[Path]) -> list[Path]:
        rest = [f for f in files if "annex" not in f.name.lower()] or files
        rest = [f for f in rest if "_rm." not in f.name.lower()] or rest
        return [f for f in rest if "_cl." in f.name.lower()] or rest

    matching = _prefer_main(_prefer_body(matching))

    if matching:
        return sorted(matching)[-1]  # 최신 버전

    # fallback: 경고에 실제로 돌려주는 파일 이름을 적는다
    chosen = sorted(_prefer_main(_prefer_body(all_docx)))[0]
    logger.warning("[%s] spec 번호 매칭 .docx 없음, fallback: %s",
                   tr_number, chosen.name)
    return chosen


def run_jsonld_generation(config: Phase11Config) -> bool:
    """Phase-5 JSON-LD 생성 subprocess 실행 (WG-aware)."""
    script = config.phase_script(5, "tr-parser", "02_generate_tr_jsonld.py")
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(PROJECT_ROOT),
        env=child_environment(config),
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if result.returncode != 0:
        print(f"  ERROR: JSON-LD 생성 실패: {result.stderr[:500]}")
        return False
    return True


def run_neo4j_load(config: Phase11Config) -> bool:
    """초기 구축과 같은 TR 입력 검사를 통과한 뒤 Phase-5 적재기를 실행한다."""
    bootstrap = PROJECT_ROOT / "scripts/common/bootstrap"
    gate_args = ["--wg", config.wg_name, "--phase", "5"]
    steps = (
        (bootstrap / "validate_formal_structure.py", gate_args, "TR 적재 입력 구조 검사"),
        (bootstrap / "validate_formal_shacl.py", gate_args, "TR 적재 입력 SHACL 검사"),
        (config.phase_script(5, "neo4j", "01_load_tr_ontology.py"), [], "Neo4j 적재"),
    )
    for script, arguments, name in steps:
        result = subprocess.run(
            [sys.executable, str(script), *arguments],
            cwd=str(PROJECT_ROOT),
            env=child_environment(config),
            capture_output=True,
            text=True,
            timeout=1800,
        )
        if result.returncode != 0:
            print(f"  ERROR: {name} 실패: {result.stderr[:500]}")
            return False
    return True


def get_all_tr_numbers(config: Phase11Config) -> list[str]:
    """TR 입력 디렉토리에서 모든 TR 번호 목록 추출."""
    tr_dirs = []
    if config.tr_docx_input_dir.exists():
        for d in config.tr_docx_input_dir.iterdir():
            if d.is_dir() and not d.name.startswith("."):
                tr_dirs.append(d.name)
    return sorted(tr_dirs)


def run_tr_kg(
    config: Phase11Config,
    state: Phase11StateManager,
    targets: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    """Task TR-1 실행.

    Args:
        config: Phase-11 설정
        state: Phase-11 상태 관리자
        targets: 대상 TR 번호 목록 (None이면 전체)
        dry_run: True이면 검증만

    Returns:
        실행 결과 메트릭 dict
    """
    trs = get_all_tr_numbers(config) if targets is None else targets
    start_time = datetime.now(timezone.utc)

    metrics = {
        "status": "SUCCESS",
        "processed_trs": [],
        "skipped_trs": [],
        "failed_trs": [],
        "start_time": start_time.isoformat(),
    }

    print(f"\n{'=' * 60}")
    print(f"Task TR-1: TR 메타데이터 KG 반영 ({'DRY-RUN' if dry_run else 'LIVE'})")
    print(f"  대상: {len(trs)}건")
    print(f"{'=' * 60}\n")

    if not trs:
        metrics["status"] = "NO_DATA"
        return metrics

    # Phase-5 파서 로드 (WG-aware)
    p5 = _import_phase5_parser(config)
    PARSED_DIR = config.parsed_dir("tr")

    # 전체 TR 번호 집합 (참조 해석용)
    all_tr_numbers = set(get_all_tr_numbers(config))

    if not dry_run:
        PARSED_DIR.mkdir(parents=True, exist_ok=True)
    parsed_results: dict[str, dict] = {}

    for i, tr in enumerate(trs, 1):
        print(f"  [{i}/{len(trs)}] {tr}")

        tr_dir = config.get_tr_docx_dir(tr)
        if not tr_dir.exists():
            print(f"    SKIP: 디렉토리 없음 ({tr_dir})")
            metrics["skipped_trs"].append(tr)
            continue

        try:
            # RAN4: parse_single_tr(dir_path, dir_name, all_tr_numbers) — 3 args
            # RAN2: parse_single_tr(dir_path) — 1 arg
            # RAN4 signature 준수
            import inspect
            sig = inspect.signature(p5.parse_single_tr)
            n_params = len(sig.parameters)
            if n_params >= 3:
                result = p5.parse_single_tr(tr_dir, tr_dir.name, all_tr_numbers)
            elif n_params == 2:
                result = p5.parse_single_tr(tr_dir, all_tr_numbers)
            else:
                result = p5.parse_single_tr(tr_dir)
            if result is None:
                print("    SKIP: 파싱 결과 없음 (DOCX 없음?)")
                metrics["skipped_trs"].append(tr)
                continue
            title = result.get('trTitle', 'N/A') if isinstance(result, dict) else 'N/A'
            print(f"    파싱 완료: {title[:50]}")
            metrics["processed_trs"].append(tr)
            if isinstance(result, dict):
                parsed_results[tr] = result
        except Exception as e:
            print(f"    ERROR: 파싱 실패 — {e}")
            metrics["failed_trs"].append(tr)
            continue

    if not metrics["processed_trs"]:
        print("\n  처리할 TR이 없습니다.")
        # 모든 TR 이 실패해 처리분이 빈 것은 할 일이 없는 것과 다르다.
        metrics["status"] = "FAILED" if metrics["failed_trs"] else "NO_DATA"
        return metrics

    # 일부 TR 만 실패해도 상태가 SUCCESS 로 남으면 상위 파이프라인이 그 실패를 모른다.
    if metrics["failed_trs"]:
        metrics["status"] = "PARTIAL"

    if dry_run:
        print("\n  DRY-RUN: JSON-LD 생성 및 Neo4j 적재 건너뜀")
        metrics["end_time"] = datetime.now(timezone.utc).isoformat()
        return metrics

    # 파싱 결과를 tr_documents.json에 반영 — JSON-LD subprocess가 이 파일을
    # 입력으로 읽으므로, 갱신 없이는 stale 버전이 Neo4j에 MERGE됨.
    docs_path = PARSED_DIR / "tr_documents.json"
    if parsed_results:
        if docs_path.exists():
            with open(docs_path, encoding="utf-8") as f:
                docs_data = json.load(f)
        else:
            docs_data = []
        docs = docs_data if isinstance(docs_data, list) else (
            docs_data.get("technicalReports") if isinstance(docs_data, dict) else None)
        # 목록 키가 없는 dict 에 새 목록을 만들어 쓰면 이번 파싱분만 남은 파일이 디스크에 남고, 생성기는 그 dict 에서 멈춘다.
        # 실패할 입력이면 파일을 바꾸기 전에 끝낸다.
        if not isinstance(docs, list):
            print(f"  ERROR: tr_documents.json 에 TR 목록이 없음: {docs_path}")
            metrics["status"] = "FAILED"
            return metrics
        by_number = {d.get("trNumber"): i for i, d in enumerate(docs)}
        for tr, result in parsed_results.items():
            key = result.get("trNumber", tr)
            if key in by_number:
                docs[by_number[key]] = result
            else:
                docs.append(result)
        for tr in parsed_results:
            state.reopen_tr(tr)
        write_json_atomic(docs_path, docs_data)
        print(f"\n  tr_documents.json 갱신: {len(parsed_results)}건 반영")

    # JSON-LD 생성 (subprocess, 전체)
    print("\n  JSON-LD 생성 중...")
    if not run_jsonld_generation(config):
        metrics["status"] = "FAILED"
        return metrics
    print("    JSON-LD 생성 완료")

    # Neo4j 적재 (subprocess, 전체 MERGE)
    print("  Neo4j 적재 중...")
    if not run_neo4j_load(config):
        metrics["status"] = "FAILED"
        return metrics
    print("    Neo4j 적재 완료")

    # 상태 기록
    for tr in metrics["processed_trs"]:
        state.complete_tr_task(tr, 1, {
            "processed": True,
        })

    metrics["end_time"] = datetime.now(timezone.utc).isoformat()
    print(f"\n  Task TR-1 완료: {len(metrics['processed_trs'])}건 처리")
    return metrics
