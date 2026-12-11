#!/usr/bin/env python3
"""phase11_ts_entity.py — TS 엔티티 적재기를 실행하고 완료 상태를 기록한다.

Spec: docs/common/process/internal_update_guide.md §3.
Ontology: 하위 entity-loader는 ontology/schema/tdoc-ontology.ttl을 따른다.
Cycle: Phase-11 TS-3의 엔티티 갱신 및 실행 결과 기록.
배경: 대상 목록과 WG별 entity-loader 경로를 전달해 실행 범위를 확인한다.
사용: WG tasks/ts_entity.py가 실행기·환경변수·상태 관리자를 전달한다.
LLM 호출: 없음.
"""
from __future__ import annotations

from datetime import datetime, timezone


def run_ts_entity(config, state, targets, dry_run: bool = False, *,
                  entity_loader_dir, executable, run_process, timeout_error,
                  child_environment, record, logger) -> dict:
    """TS entity-loader를 실행하고 성공한 대상의 TS-3 이력을 기록한다."""
    started_at = datetime.now(timezone.utc)
    targets = list(targets or [])
    if not targets:
        return {"status": "FAILED", "reason": "TS-3 검증 대상을 명시하거나 scope_specs를 설정하세요",
                "processed_specs": [], "failed_specs": [], "elapsed_sec": 0.0}
    runner = entity_loader_dir / "99_run_all.py"
    if not runner.exists():
        # 실행기가 없는 것은 범위 밖이라 건너뛴 것이 아니라 필수 단계를 못 돌린 것이다.
        msg = f"필수 entity-loader 실행기 부재: {runner}"
        logger.error(msg)
        return {
            "status": "FAILED",
            "processed_specs": [], "failed_specs": targets,
            "reason": msg,
            "elapsed_sec": 0.0,
        }

    cmd = [executable, str(runner)]
    if dry_run:
        cmd.append("--dry-run")

    if not dry_run:
        for spec in targets or []:
            state.reopen_ts(spec)

    logger.info(f"TS-3 entity-loader: {' '.join(cmd)}")
    try:
        result = run_process(cmd, env=child_environment(config), capture_output=True, text=True, timeout=1800)
    except timeout_error:
        msg = "entity-loader timeout (30min)"
        return {
            "status": "FAILED",
            "processed_specs": [], "failed_specs": targets,
            "reason": msg,
            "elapsed_sec": (datetime.now(timezone.utc) - started_at).total_seconds(),
        }

    elapsed = (datetime.now(timezone.utc) - started_at).total_seconds()
    status = "SUCCESS" if result.returncode == 0 else "FAILED"
    if result.returncode != 0:
        logger.error(f"entity-loader exit {result.returncode}: {result.stderr[:500]}")
    if result.returncode == 0:
        record(state, targets, dry_run)
    return {
        "status": status,
        "processed_specs": targets if result.returncode == 0 and not dry_run else [],
        "failed_specs": targets if result.returncode != 0 else [],
        **({} if result.returncode == 0 else {"reason": f"entity-loader exit {result.returncode}"}),
        "returncode": result.returncode,
        "elapsed_sec": round(elapsed, 1),
        "stdout_tail": result.stdout.strip().splitlines()[-20:] if result.stdout else [],
    }


def record_completion(state, targets, dry_run: bool) -> None:
    """성공한 대상별 TS-3 이력을 기록한다. 사후 CQ와 완료 판정은 파이프라인이 수행한다."""
    if dry_run or not targets:
        return
    for spec in targets:
        state.complete_ts_task(spec, 3, {"entity_loader": "SUCCESS"})
