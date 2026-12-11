#!/usr/bin/env python3
"""RAN5 Phase-11 TR-0 수집 진입점. 공통 수집기는 WG별 스캐너와 설정을 전달받는다."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from phase11_collection import check_tr_impact_csv, run_collection

logger = logging.getLogger(__name__)


def _check_tr_impact_csv(config, tr_number: str) -> bool:
    """해당 TR의 영향 CSV 등록 여부를 확인한다."""
    return check_tr_impact_csv(config, tr_number, logger=logger)


def run_tr_collect(config, state, targets: list[str] | None = None,
                   dry_run: bool = False) -> dict:
    """대상 문서를 수집한다. None은 기본 범위, 빈 목록은 수집 생략을 뜻한다."""
    from core.ftp_scanner import FTPScanner
    return run_collection(config, state, targets, dry_run, family="tr",
                          scanner_factory=FTPScanner, logger=logger,
                          check_impact=_check_tr_impact_csv)
