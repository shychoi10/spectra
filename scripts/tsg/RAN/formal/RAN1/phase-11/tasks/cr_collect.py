#!/usr/bin/env python3
"""RAN1 Phase-11 CR-0 진입점. 설정된 회의·Release 범위로 공통 수집기를 실행한다.

TDoc 팩의 재사용은 URL과 문서 SHA를 확인한다. 부분 추출·중단 후에는 누락한
문서만 복구하며 기존 파일과 내용이 충돌하면 수집을 거절한다.
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.config_ext import canonicalize_meeting_id
from phase11_cr_collection import (
    REQUIRED_COLUMNS, TSGDownloader as _TSGDownloader,
    _refresh_cr_csv as _shared_refresh, _load_cr_csv as _shared_load,
    _find_cr_csvs as _shared_find, _filter_by_meeting as _shared_filter,
    _detect_release_dir as _shared_release, run_cr_collect as _run_cr_collect,
)

logger = logging.getLogger(__name__)
MAX_RETRIES = 3


class TSGDownloader(_TSGDownloader):
    """WG의 설정을 받아 검증 가능한 TSG CR 팩을 수집한다."""

    def __init__(self, tsg_ftp_url: str, timeout: int = 60, verify_ssl: bool = True):
        super().__init__(tsg_ftp_url, timeout, verify_ssl,
                         session_factory=requests.Session, task_logger=logger,
                         max_retries=MAX_RETRIES)


def _refresh_cr_csv(config) -> str | None:
    """설정된 WG와 Release 범위의 Portal CR 목록을 갱신한다."""
    return _shared_refresh(config, task_logger=logger)


def _load_cr_csv(csv_path: Path) -> list[dict]:
    """필수 열과 행 구조를 검사한 CR 목록을 읽는다."""
    return _shared_load(csv_path)


def _find_cr_csvs(cr_csv_dir: Path) -> list[Path]:
    """루트와 Release별 CR 목록을 찾는다."""
    return _shared_find(cr_csv_dir)


def _filter_by_meeting(rows: list[dict], meeting_id: str) -> list[dict]:
    """현재 WG의 회의 ID 정규화 규칙으로 CR 행을 선택한다."""
    return _shared_filter(rows, meeting_id, canonicalize_meeting_id=canonicalize_meeting_id)


def _detect_release_dir(row: dict) -> str | None:
    """Rel-숫자 형식의 Release 폴더명만 반환한다."""
    return _shared_release(row)


def run_cr_collect(config, state, meetings: list[str] | None = None,
                   dry_run: bool = False) -> dict:
    """대상 회의의 CR을 수집한다. dry-run은 CSV 조회만 수행한다."""
    return _run_cr_collect(
        config, state, meetings, dry_run, refresh_csv=_refresh_cr_csv,
        find_csvs=_find_cr_csvs, load_csv=_load_cr_csv,
        filter_meeting=lambda rows, meeting: _filter_by_meeting(rows, meeting),
        detect_release=lambda row: _detect_release_dir(row),
        downloader_factory=lambda **options: TSGDownloader(**options),
        task_logger=logger,
    )
