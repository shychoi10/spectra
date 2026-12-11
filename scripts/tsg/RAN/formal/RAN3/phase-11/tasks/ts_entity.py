#!/usr/bin/env python3
"""RAN3 Phase-11 TS-3 진입점. 해당 WG의 entity-loader를 실행한다.

실행기는 WG의 보관 입력 전체를 재대조하고 targets는 완료 이력·사후 CQ 대상을
지정한다. 개별 적재기의 트랜잭션은 실행기 전체를 묶지 않는다.
"""
from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
ENTITY_LOADER_DIR = PROJECT_ROOT / "scripts/tsg/RAN/formal/RAN3/phase-3/entity-loader"
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from phase11_ts_entity import record_completion, run_ts_entity as _run_ts_entity

logger = logging.getLogger(__name__)


def run_ts_entity(config, state, targets, dry_run: bool = False) -> dict:
    """설정과 선택 대상을 해당 WG의 공통 TS-3 실행기에 전달한다."""
    from common.operation_targets import child_environment
    return _run_ts_entity(
        config, state, targets, dry_run, entity_loader_dir=ENTITY_LOADER_DIR,
        executable=sys.executable, run_process=subprocess.run,
        timeout_error=subprocess.TimeoutExpired, child_environment=child_environment,
        record=_record, logger=logger,
    )


def _record(state, targets, dry_run: bool) -> None:
    """성공한 대상의 TS-3 이력을 기록한다. 사후 CQ는 파이프라인이 판정한다."""
    record_completion(state, targets, dry_run)
