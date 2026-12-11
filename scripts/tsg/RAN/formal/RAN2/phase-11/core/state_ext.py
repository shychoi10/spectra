#!/usr/bin/env python3
"""RAN2 Phase-11 상태 관리 진입점. TS·CR·TR 공통 상태 계약을 사용한다."""
from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
import axis
from phase11_state import (TaskResult, Phase11StateManager as _StateManager,
                           write_json_atomic)

DEFAULT_STATE_PATH = axis.tree_path("logs", wg="RAN2", phase=11, root=PROJECT_ROOT) / "phase11_state.json"


class Phase11StateManager(_StateManager):
    """WG별 기본 경로와 공통 상태 전이를 연결한다."""

    def __init__(self, state_path: Path | None = None):
        super().__init__(state_path or DEFAULT_STATE_PATH)

    def _write_json(self, path: Path, data, *, indent: int = 2) -> None:
        # 호출자가 이 진입점의 writer를 교체해도 저장 경로에 그대로 적용한다.
        write_json_atomic(path, data, indent=indent)


def load_phase11_state(state_path: Path | None = None) -> Phase11StateManager:
    """선택한 경로 또는 해당 WG 기본 경로에서 상태를 읽는다."""
    return Phase11StateManager(state_path)
