#!/usr/bin/env python3
"""WG 회의 URL 수집의 기존 진입점. 공식 목록 검증은 공통 meeting_urls를 사용한다.

Spec: docs/tsg/build/phase-0/step_1_meetings.md.
Ontology: WG 회의 원문 목록·저장 경로·SHA 계약.
Cycle: 선택 회의의 Docs/Report 목록 수집.
사용: 저장소 루트에서 이 스크립트를 실행한다.
LLM 호출: 없음. 해당 WG의 공식 3GPP 목록에만 접근한다.
"""
import sys
from pathlib import Path
# 기존 테스트와 호출자가 요청·대기 동작을 교체할 수 있도록 유지한다.
import requests
import time

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-0"))
from meeting_urls import CollectionSettings, MeetingURLCollector, axis, ftp_listing  # noqa: E402

WG = "RAN2"
SOURCE_DIR = axis.tree_path("corpus", wg=WG, doc_type="meetings", slot="source")
FTP_PREFIX = axis.FTP_BASE + "/"
BASE_URL = axis.ftp_url(WG, trailing_slash=True)
MEETING_LIST_FILE = SOURCE_DIR / "meeting_list.txt"
OUTPUT_FILE = axis.tree_path("logs", wg=WG, phase=0) / "urls/urls_aria2.txt"
BASE_DIR = str(SOURCE_DIR.relative_to(axis.PROJECT_ROOT))
FOLDERS = ftp_listing.meeting_folders(WG)
TIMEOUT, RETRY_COUNT, DELAY_BETWEEN_REQUESTS, MAX_DEPTH = 30, 3, 0.5, 5
LISTING_PAGES = []


def _collector():
    settings = CollectionSettings(
        wg=WG, meeting_list_file=MEETING_LIST_FILE, output_file=OUTPUT_FILE,
        base_dir=BASE_DIR, base_url=BASE_URL, folders=FOLDERS, timeout=TIMEOUT,
        retry_count=RETRY_COUNT, delay=DELAY_BETWEEN_REQUESTS, max_depth=MAX_DEPTH)
    return MeetingURLCollector(settings, pages=LISTING_PAGES, fetch=fetch_directory_listing)


def load_meeting_list():
    return _collector().load_meeting_list()


def fetch_directory_listing(url):
    return _collector().fetch_directory_listing(url)


def collect_files_recursively(url, local_dir, failures, depth=0):
    return _collector().collect_files_recursively(url, local_dir, failures, depth)


def collect_all_urls(failures):
    return _collector().collect_all_urls(failures)


def write_aria2_input_file(files, output_file):
    return _collector().write_aria2_input_file(files, output_file)


def main():
    return _collector().main()


if __name__ == "__main__":
    raise SystemExit(main())
