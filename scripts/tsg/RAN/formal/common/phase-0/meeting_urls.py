#!/usr/bin/env python3
"""5WG 회의 원문 URL 목록을 같은 공식 FTP 검증 규칙으로 수집한다.

Spec: docs/tsg/build/phase-0/step_1_meetings.md.
Ontology: 선택 회의 목록과 원문 URL·저장 경로의 신원 계약.
Cycle: 회의 상위 목록 → 자료 폴더 재귀 목록 → 다운로드 입력·SHA 기록.
배경: WG별 기존 진입점은 유지하고 목록 탐색·검증·출력은 이 구현을 공유한다.
사용: python3 scripts/tsg/RAN/formal/common/phase-0/meeting_urls.py --wg RAN1
LLM 호출: 없음. 선택 WG의 3GPP 공식 목록에만 접근한다.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from typing import Callable
from urllib.parse import urljoin

import requests

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
import axis  # noqa: E402
import ftp_listing  # noqa: E402
from source_http import describe_request_failure, describe_response_failure, source_headers  # noqa: E402


@dataclass
class CollectionSettings:
    wg: str
    meeting_list_file: Path
    output_file: Path
    base_dir: str
    base_url: str
    folders: list[str]
    timeout: int = 30
    retry_count: int = 3
    delay: float = 0.5
    max_depth: int = 5

    @classmethod
    def for_wg(cls, wg: str) -> CollectionSettings:
        folders = ftp_listing.meeting_folders(wg)
        source = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="source")
        return cls(wg, source / "meeting_list.txt",
                   axis.tree_path("logs", wg=wg, phase=0) / "urls/urls_aria2.txt",
                   str(source.relative_to(axis.PROJECT_ROOT)),
                   axis.ftp_url(wg, trailing_slash=True), folders)


class MeetingURLCollector:
    """WG별 설정과 수집 기록을 개별 인스턴스에 보관한다."""

    def __init__(self, settings: CollectionSettings, *, pages: list | None = None,
                 fetch: Callable | None = None):
        self.settings = settings
        self.pages = [] if pages is None else pages
        self.fetch = self.fetch_directory_listing if fetch is None else fetch

    def load_meeting_list(self):
        """머리줄과 빈 줄을 제외하고 회의 목록의 순서를 유지한다."""
        meetings = []
        with open(self.settings.meeting_list_file, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith(('==', self.settings.wg, 'Source:', 'Total:')):
                    meetings.append(line)
        return meetings

    def fetch_directory_listing(self, url):
        """목록 HTML과 오류를 반환한다.

        404는 (None, None), 재시도 후 오류는 (None, 사유)로 구분한다.
        호출자는 선택 회의와 상위 목록에 표시된 폴더의 404도 수집 실패로 기록한다.
        """
        error = None
        headers = source_headers()
        for attempt in range(self.settings.retry_count):
            try:
                response = requests.get(url, timeout=self.settings.timeout, allow_redirects=False, headers=headers)
            except requests.exceptions.RequestException as e:
                error = describe_request_failure(e)
            else:
                if response.status_code == 404:
                    return None, None
                if response.status_code == 200:
                    try:
                        if ftp_listing.directory_url(response.url) != ftp_listing.directory_url(url):
                            raise ValueError("FTP 목록이 다른 디렉터리로 redirect됨")
                    except ValueError as exc:
                        return None, str(exc)
                    return response.content, None
                error = describe_response_failure(response)
            if attempt < self.settings.retry_count - 1:
                time.sleep(2)
        return None, error

    def collect_files_recursively(self, url, local_dir, failures, depth=0):
        """하위 폴더를 따라 파일의 url·dir·filename을 순서대로 모은다.

        읽지 못한 목록은 (주소, 사유)로 failures에 기록한다.
        """
        indent = "  " * depth
        if depth > self.settings.max_depth:
            print(f"{indent}✗ 하위 폴더가 {self.settings.max_depth} 단보다 깊다: {url}")
            failures.append((url, f"하위 폴더가 {self.settings.max_depth} 단보다 깊다"))
            return []

        print(f"{indent}Scanning: {url}")

        html, error = self.fetch(url)
        if error:
            print(f"{indent}  ✗ {error}")
            failures.append((url, error))
            return []
        if html is None:
            failures.append((url, "광고된 디렉터리가 HTTP 404를 반환함"))
            return []
        try:
            entries = ftp_listing.parse_listing(html, url)
            self.pages.append(ftp_listing.save_page(self.settings.output_file.parent, url, html, entries))
        except (ValueError, OSError) as exc:
            failures.append((url, str(exc)))
            return []
        all_files = []
        for entry in entries:
            if entry["kind"] == "directory":
                subdir_local = Path(local_dir) / entry["name"]
                print(f"{indent}  → Found subdirectory: {entry['name']}")
                all_files.extend(self.collect_files_recursively(
                    entry["url"], str(subdir_local), failures, depth + 1))
            else:
                all_files.append({"url": entry["url"], "dir": local_dir, "filename": entry["name"]})

        print(f"{indent}  Found {len([f for f in all_files if Path(f['dir']) == Path(local_dir)])} files in this directory")
        time.sleep(self.settings.delay)

        return all_files

    def collect_all_urls(self, failures):
        """선택한 회의 순서에 따라 공식 목록을 검증하고 원문 URL을 모은다."""
        print("=" * 70)
        print(f"3GPP {self.settings.wg} URL Collector")
        print("=" * 70)

        print(f"\nLoading meeting list from: {self.settings.meeting_list_file}")
        meetings = self.load_meeting_list()
        print(f"Found {len(meetings)} meetings to process\n")

        all_files = []
        self.pages.clear()
        total_meetings = len(meetings)

        for idx, meeting in enumerate(meetings, 1):
            print(f"\n[{idx}/{total_meetings}] Processing: {meeting}")
            print("-" * 70)

            meeting_files = []
            root_url = urljoin(self.settings.base_url, meeting + "/")
            html, error = self.fetch(root_url)
            if error or html is None:
                failures.append((root_url, error or "선택 회의의 상위 디렉터리가 HTTP404"))
                continue
            try:
                entries = ftp_listing.parse_listing(html, root_url)
                self.pages.append(ftp_listing.save_page(self.settings.output_file.parent, root_url, html, entries))
            except (ValueError, OSError) as exc:
                failures.append((root_url, str(exc)))
                continue
            advertised = {entry["name"]: entry for entry in entries if entry["name"] in self.settings.folders}
            if any(entry["kind"] != "directory" for entry in advertised.values()):
                failures.append((root_url, "자료 폴더가 파일로 광고됨"))
                continue
            for folder in self.settings.folders:
                if folder not in advertised:
                    print(f"  → {folder}: 공식 전체 상위 목록에 없음")
                    continue
                print(f"\n  Folder: {folder}/")
                folder_url = advertised[folder]["url"]
                local_dir = Path(self.settings.base_dir) / meeting / folder

                files = self.collect_files_recursively(folder_url, str(local_dir), failures)

                if files:
                    print(f"  → Total files collected from {folder}: {len(files)}")
                    meeting_files.extend(files)
                else:
                    print("  → No files found")

            print(f"\n  Total files from {meeting}: {len(meeting_files)}")
            all_files.extend(meeting_files)
            time.sleep(self.settings.delay)

        return all_files

    def write_aria2_input_file(self, files, output_file):
        """다운로드 입력 목록과 검증에 사용할 SHA 기록을 저장한다."""
        print(f"\n{'=' * 70}")
        print(f"Writing aria2c input file: {output_file}")
        print(f"Total files to download: {len(files)}")

        lines = []
        for file_info in files:
            safe_url = file_info["url"].replace("#", "%23")
            lines.extend((safe_url, f"  dir={file_info['dir']}", f"  out={file_info['filename']}"))
        payload = ("\n".join(lines) + "\n").encode("utf-8")
        ftp_listing.atomic_bytes(Path(output_file), payload)
        manifest = {"schema": 1, "wg": self.settings.wg, "base_url": self.settings.base_url, "folders": self.settings.folders,
                    "meetings": self.load_meeting_list(), "pages": self.pages,
                    "meeting_list_sha256": ftp_listing.digest(self.settings.meeting_list_file.read_bytes()),
                    "urls_sha256": ftp_listing.digest(payload),
                    "completed_at": datetime.now(timezone.utc).isoformat()}
        ftp_listing.atomic_bytes(Path(output_file).parent / "listing_manifest.json",
                                 (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))

        print(f"✓ Successfully wrote {len(files)} file entries")
        print("받기: 빌드 그래프의 p0.meetings.download 단계 (scripts/common/bootstrap/stages.yaml)")
        print("받은 뒤: python3 scripts/common/data-integrity/check_meeting_archive_crc.py")

    def main(self):
        failures = []
        all_files = self.collect_all_urls(failures)

        if failures:
            print(f"\n✗ 목록을 읽지 못한 폴더 {len(failures)}곳 — 입력 파일을 쓰지 않는다")
            for url, why in failures[:20]:
                print(f"  - {url}  ({why})")
            if len(failures) > 20:
                print(f"  ... 외 {len(failures) - 20}곳")
            return 1

        if not all_files:
            print("\n✗ 모은 파일이 없다 — 입력 파일을 쓰지 않는다")
            return 1

        self.write_aria2_input_file(all_files, self.settings.output_file)

        print(f"\n{'=' * 70}")
        print(f"✓ {self.settings.wg} URL collection completed successfully!")
        print(f"{'=' * 70}\n")
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--wg", required=True, choices=axis.wgs_in(("RAN",)))
    args = parser.parse_args(argv)
    return MeetingURLCollector(CollectionSettings.for_wg(args.wg)).main()


if __name__ == "__main__":
    raise SystemExit(main())
