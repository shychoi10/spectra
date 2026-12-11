#!/usr/bin/env python3
"""RAN2 Phase-11 CR-2 진입점. 보관 중인 WG 전체 CR 입력을 갱신한다."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/RAN2/phase-11"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from core.config_ext import Phase11Config
from core.state_ext import Phase11StateManager
from common.operation_targets import child_environment
import cr_inputs
from phase11_cr_vdb import run_cr_vdb as _run_cr_vdb

STEP_NAMES = ["CR 청크 파싱", "Qdrant 적재"]


def _get_phase8_scripts(config: Phase11Config) -> list[Path]:
    """Phase-8 CR VDB 스크립트 경로 (WG-aware)."""
    return [
        config.phase_script(8, "cr-parser", "01_parse_cr_chunks.py"),
        config.phase_script(8, "qdrant", "01_load_qdrant.py"),
    ]


def _cr_input_root_mismatch(config: Phase11Config) -> str | None:
    """Phase-8 스크립트가 실제로 읽을 CR 입력 루트가 설정과 다르면 그 사유를 돌려준다.

    Phase-8 스크립트는 인자 없이 cr_inputs.derived_dir(WG) 만 읽는다. CR-0 은
    phase11.cr.docx_input_dir 에 내려받으므로 두 자리가 다르면 새로 받은 CR 을 빼고
    옛 슬롯으로 다시 지은 뒤 SUCCESS 를 남긴다. 그래서 다르면 돌리지 않는다.
    """
    read_root = cr_inputs.derived_dir(config.wg_name)
    if config.cr_docx_input_dir.resolve() != read_root.resolve():
        return (f"CR 입력 루트 불일치 — 설정 {config.cr_docx_input_dir} 이지만 "
                f"Phase-8 스크립트는 {read_root} 만 읽는다")
    return None


def run_cr_vdb(config: Phase11Config, state: Phase11StateManager,
               targets: list[str] | None = None, dry_run: bool = False) -> dict:
    """설정된 CR 입력과 실제 하위 파서 입력을 대조한 뒤 공통 실행기를 호출한다."""
    return _run_cr_vdb(
        config, state, targets, dry_run, project_root=PROJECT_ROOT,
        input_root=cr_inputs.derived_dir(config.wg_name),
        mismatch_checker=_cr_input_root_mismatch, scripts_for=_get_phase8_scripts,
        step_names=STEP_NAMES, child_environment=child_environment,
        run_process=subprocess.run, executable=sys.executable,
    )
