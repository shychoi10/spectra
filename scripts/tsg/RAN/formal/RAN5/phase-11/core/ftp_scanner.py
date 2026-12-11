#!/usr/bin/env python3
"""RAN5 TS/TR FTP 스캐너 진입점. DOCX 선택 정책과 공통 구현을 연결한다."""
from __future__ import annotations

import logging
import sys
import zipfile
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-11"))
from collection_publication import publish_collected_documents
from phase11_ftp import FTPScanResult, FTPScanner as _FTPScanner, _doc_to_prefix
from tls_policy import require_tls_verification

logger = logging.getLogger(__name__)
MAX_RETRIES = 3
BODY_MATCH = "document_number"


class FTPScanner(_FTPScanner):
    """WG의 기존 본문 식별 정책을 유지하며 공통 FTP 수집기를 사용한다."""

    def __init__(self, ftp_root_url: str, timeout: int = 60,
                 verify_ssl: bool = True, pinned_archives: dict | None = None):
        super().__init__(ftp_root_url, timeout, verify_ssl, pinned_archives,
                         body_match=BODY_MATCH, session_factory=requests.Session,
                         task_logger=logger, max_retries=MAX_RETRIES)

    def _publish_documents(self, unpack_dir: Path, dest_dir: Path, names: list[str]) -> None:
        publish_collected_documents(unpack_dir, dest_dir, names)
