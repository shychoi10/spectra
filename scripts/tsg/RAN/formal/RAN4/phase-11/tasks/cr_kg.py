#!/usr/bin/env python3
"""
Phase-11 Task CR-1: CR 본문 KG 반영. Spec §3 CR-1 구현.

멱등 전략: "생성 또는 갱신" (MERGE 패턴, crPackId/tdocNumber 기준).
호출 전략: subprocess 전체 실행 (MERGE 멱등).

실행 순서:
  1. Phase-4 01_parse_cover_sheets.py (Cover Sheet 파싱)
  2. Phase-4 02_parse_cr_documents.py (CR 문서 파싱)
  3. Phase-4 03_generate_cr_jsonld.py (JSON-LD 생성)
  4. 공통 validate_formal_structure.py (CR 구조 검사)
  5. 공통 validate_formal_shacl.py (SHACL 값 검사)
  6. Phase-4 neo4j/01_load_cr_ontology.py (Neo4j 적재)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-11"))

from core.config_ext import Phase11Config  # noqa: E402
from common.operation_targets import child_environment  # noqa: E402
from core.state_ext import Phase11StateManager  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import cr_inputs  # noqa: E402 — Phase-4 스크립트가 읽는 CR 슬롯
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from phase11_cr_kg import run_cr_kg as _run_cr_kg  # noqa: E402

STEP_NAMES = [
    "Cover Sheet 파싱",
    "CR 문서 파싱",
    "JSON-LD 생성",
    "Neo4j 적재",
]


def _get_phase4_scripts(config: Phase11Config) -> list[Path]:
    """Phase-4 CR 처리 스크립트 경로 (WG-aware)."""
    return [
        config.phase_script(4, "cr-parser", "01_parse_cover_sheets.py"),
        config.phase_script(4, "cr-parser", "02_parse_cr_documents.py"),
        config.phase_script(4, "cr-parser", "03_generate_cr_jsonld.py"),
        config.phase_script(4, "neo4j", "01_load_cr_ontology.py"),
    ]


def _cr_input_root_mismatch(config: Phase11Config) -> str | None:
    """Phase-4 스크립트가 실제로 읽을 CR 입력 루트가 설정과 다르면 그 사유를 돌려준다.

    Phase-4 스크립트는 인자 없이 cr_inputs.derived_dir(WG) 만 읽는다. CR-0 은
    phase11.cr.docx_input_dir 에 내려받으므로 두 자리가 다르면 새로 받은 CR 을 빼고
    옛 슬롯으로 다시 지은 뒤 SUCCESS 를 남긴다. 그래서 다르면 돌리지 않는다.
    """
    read_root = cr_inputs.derived_dir(config.wg_name)
    if config.cr_docx_input_dir.resolve() != read_root.resolve():
        return (f"CR 입력 루트 불일치 — 설정 {config.cr_docx_input_dir} 이지만 "
                f"Phase-4 스크립트는 {read_root} 만 읽는다")
    return None


def run_cr_kg(
    config: Phase11Config,
    state: Phase11StateManager,
    targets: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    """WG 전체 CR 입력을 검사한 뒤 적재하며 targets는 회의 이력에 사용한다."""
    return _run_cr_kg(
        config, state, targets, dry_run,
        project_root=PROJECT_ROOT,
        mismatch_checker=_cr_input_root_mismatch,
        script_steps=lambda cfg: list(zip(_get_phase4_scripts(cfg), STEP_NAMES)),
        child_environment=child_environment,
        run_process=subprocess.run,
        executable=sys.executable,
        timeout=3600,
    )
