#!/usr/bin/env python3
"""
Phase-11 실행 로그·이력 유틸. Spec §4.2 구현.

Phase-10 meeting_pipeline.py의 로깅 패턴을 Phase-11 3개 파이프라인에 맞게 확장한다.

입력: WG·파이프라인·대상과 실행 결과.
출력: 실행 로그 핸들러와 JSON 보고서·누적 이력.
Spec: docs/tsg/RAN/formal/RAN2/phase-11/design-spec/TS_TR_CR_update.md §4.2.
실패: 기록 오류는 호출자에게 전달하고 소유 핸들러와 이전 로그 수준을 정리한다.
배경: 중단·종료 오류와 겹친 실행에서도 전역 로거의 이전 설정을 보존한다.
LLM: 로그·이력 저장에는 모델 호출을 사용하지 않는다.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from .state_ext import write_json_atomic

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[7]  # spectra/
LOG_BASE = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "phase-11"
HISTORY_PATH = LOG_BASE / "update_history.json"


def _wg_log_base(wg: str | None) -> Path:
    """WG별 로그 루트. RAN1 → logs/tsg/RAN/formal/RAN1/phase-11/, RAN2 → logs/tsg/RAN/formal/RAN2/phase-11/."""
    if wg:
        return PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / wg / "phase-11"
    return LOG_BASE


def make_run_dir(pipeline: str, target_id: str, wg: str | None = None) -> Path:
    """Spec §4.2: WG별 logs/tsg/RAN/formal/{WG}/phase-11/{날짜}_{파이프라인}_{대상ID}/ (WG 미지정 시 logs/tsg/RAN/formal/phase-11/) 생성."""
    date_str = datetime.now().strftime("%Y%m%d")
    safe_id = target_id.replace("#", "_").replace(".", "_")
    base = _wg_log_base(wg)
    run_dir = base / f"{date_str}_{pipeline.upper()}_{safe_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def setup_file_logging(run_dir: Path) -> logging.FileHandler:
    """Spec §4.2: pipeline.log 파일 핸들러 추가.

    파일: DEBUG 레벨 이상 (subprocess stdout/stderr 전체 포함).
    콘솔: INFO 레벨 유지.
    """
    log_path = run_dir / "pipeline.log"
    root = logging.getLogger()
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler._phase11_previous_root_level = root.level
    try:
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        logger.info("로그 저장 경로: %s", log_path)
    except BaseException:
        remove_file_handler(handler)
        raise
    return handler


def save_validation_report(run_dir: Path, pipeline: str, target_id: str,
                           cq_results: list, task_metrics: dict) -> None:
    """Spec §4.2: validation_report.json 저장."""
    data = {
        "pipeline": pipeline,
        "target": target_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cq_summary": summarize_cq(cq_results),
        "cq_results": cq_results,
        "metrics": task_metrics,
    }
    path = run_dir / "validation_report.json"
    write_json_atomic(path, data)
    logger.info("검증 리포트 저장: %s", path)


def append_history(pipeline: str, target_id: str, duration_seconds: int,
                   scenario: str, tasks_run: list[str], status: str,
                   cq_result: str, metrics: dict, wg: str | None = None) -> None:
    """Spec §4.2: update_history.json 누적 append.

    Phase-10과 Phase-11의 이력 파일은 별도로 관리한다.
    RAN2는 logs/tsg/RAN/formal/RAN2/phase-11/update_history.json으로 분리 저장.
    """
    date_str = datetime.now().strftime("%Y%m%d")
    safe_id = target_id.replace("#", "_").replace(".", "_")

    record = {
        "run_id": f"{date_str}_{pipeline.upper()}_{safe_id}",
        "pipeline": pipeline,
        "target": target_id,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "duration_seconds": duration_seconds,
        "scenario": scenario,
        "tasks_run": tasks_run,
        "status": status,
        "cq_result": cq_result,
        "metrics": metrics,
    }

    history_path = _wg_log_base(wg) / "update_history.json"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history = []
    if history_path.exists():
        with open(history_path, encoding="utf-8") as f:
            history = json.load(f)

    history.append(record)

    write_json_atomic(history_path, history)
    logger.info("업데이트 이력 기록: %s (run_id=%s)",
                history_path.name, record["run_id"])


def remove_file_handler(handler: logging.FileHandler) -> None:
    """핸들러를 분리·종료하고 마지막 실행 로그 종료 시 이전 레벨을 복원한다."""
    root = logging.getLogger()
    level_attr = "_phase11_previous_root_level"
    owned = [h for h in root.handlers if hasattr(h, level_attr)]
    root.removeHandler(handler)
    try:
        handler.close()
    finally:
        if hasattr(handler, level_attr):
            previous_level = getattr(handler, level_attr)
            if owned and owned[0] is handler and len(owned) > 1:
                # 겹친 실행 로그를 생성 순서대로 닫아도 최초 레벨을 보존한다.
                setattr(owned[1], level_attr, previous_level)
            elif not any(hasattr(h, level_attr) for h in root.handlers):
                root.setLevel(previous_level)
            delattr(handler, level_attr)


def summarize_cq(cq_results: list) -> str:
    """CQ 결과 요약 문자열. 예: '7/10 PASS, 3 SKIP'.

    SKIP 은 passed=True 로 끝나지만 검증하지 못한 항목이라 PASS 로 세지 않고 따로 적는다.
    검증 보고서의 cq_summary 와 이력의 cq_result 가 이 함수 하나로 같은 형식을 쓴다.
    """
    if not cq_results:
        return "N/A"
    skipped = sum(1 for r in cq_results if r.get("status") == "SKIP")
    passed = sum(1 for r in cq_results
                 if r.get("passed", False) and r.get("status") != "SKIP")
    summary = f"{passed}/{len(cq_results)} PASS"
    return f"{summary}, {skipped} SKIP" if skipped else summary
