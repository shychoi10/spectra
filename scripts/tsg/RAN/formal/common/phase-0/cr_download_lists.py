#!/usr/bin/env python3
"""CR 목록의 TSG TDoc 다운로드 입력 생성과 파일 존재 검증.

Spec: docs/tsg/build/phase-0/step_2_change_requests.md §2·4.
Ontology: CR 목록의 TSG TDoc 신원과 Release별 원문 경로.
Cycle: CR 목록 수집 → FTP 주소 확인 → 다운로드 → 파일 존재 검증.
배경: WG에 공통인 절차를 한 구현에서 유지하며 각 WG 진입점을 보존한다.
사용: python3 scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py list --wg RAN2
      python3 scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py verify --wg RAN2
LLM 호출: 없음. list는 Portal HTTP 조회, verify는 로컬 파일 조회만 수행한다.

list는 같은 실행에서 성공한 TDoc 주소를 Release 사이에 재사용한다. 출력은
Release별로 유지하며, 주소 하나라도 얻지 못하면 부분 목록을 쓰고 exit 1이다.
verify는 파일 존재와 aria2 제어 파일만 확인한다. 압축물 검사는 다운로드 단계가 맡는다.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from dataclasses import dataclass
import os
from pathlib import Path
import re
import sys
import tempfile
import time

import requests

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
import axis  # noqa: E402
from source_http import describe_request_failure, source_headers  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/bootstrap"))
from bootstrap_runtime import Refused, relative_file  # noqa: E402

WGS = axis.wgs_in(("RAN",))
RELEASE_DIR = re.compile(r"^Rel-(\d+)$")
TDOC_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
PORTAL_TDOC_URL = "http://portal.3gpp.org/ngppapp/DownloadTDoc.aspx?contributionUid={}"
REQUEST_INTERVAL = 3


@dataclass(frozen=True)
class Layout:
    root: Path
    wg: str

    def __post_init__(self):
        if self.wg not in WGS:
            raise ValueError(f"지원하는 WG: {', '.join(WGS)}")

    @property
    def source(self) -> Path:
        return axis.tree_path("corpus", root=self.root, wg=self.wg,
                              doc_type="change-requests", slot="source")

    @property
    def output(self) -> Path:
        return axis.tree_path("logs", root=self.root, wg=self.wg, phase=0) / "change-requests/aria2c_input_tsg.txt"


def discover_releases(layout: Layout) -> list[str]:
    """수집된 Rel-N(N≥15) 디렉토리를 번호순으로 반환한다."""
    relative_file(layout.root, layout.source)
    if not layout.source.is_dir():
        return []
    found = []
    for path in layout.source.iterdir():
        match = RELEASE_DIR.fullmatch(path.name)
        if match and int(match[1]) >= 15:
            relative_file(layout.root, path)
            if path.is_dir():
                found.append((int(match[1]), path.name))
    return [name for _, name in sorted(found)]


def expected_tdocs(layout: Layout, release: str) -> dict[str, list[tuple[str, str]]] | None:
    """고유 TSG TDoc → (spec, CR). 없는 CSV는 None, 잘못된 형식은 실패한다."""
    if RELEASE_DIR.fullmatch(release) is None:
        raise ValueError("Release는 Rel-N 형식을 사용한다")
    path = layout.source / release / "metadata/cr_list.csv"
    relative_file(layout.root, path)
    if not path.is_file():
        return None
    out: dict[str, list[tuple[str, str]]] = {}
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        required = {"tsg_tdoc", "spec_number", "cr_number"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"{release}: CR CSV 필수 열 누락")
        if len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError(f"{release}: CR CSV 열 이름 중복")
        for row in reader:
            if None in row or any(row.get(key) is None for key in required):
                raise ValueError(f"{release}: CR CSV 행의 열 개수가 맞지 않는다")
            tdoc = row["tsg_tdoc"].strip()
            if not tdoc or tdoc == "-":
                continue
            # 문서 식별자를 URL과 파일 이름에 모두 사용하므로 경로·줄바꿈을 거절한다.
            if TDOC_NAME.fullmatch(tdoc) is None:
                raise ValueError(f"{release}: CR CSV의 TSG TDoc 식별자 형식 오류")
            out.setdefault(tdoc, []).append((row["spec_number"], row["cr_number"]))
    return out


def extract_ftp_url_from_portal(portal_url: str) -> tuple[str, str]:
    """공식 Portal의 이동 주소와 값이 없는 경우의 요청 오류를 반환한다."""
    try:
        response = requests.get(portal_url, headers=source_headers(), timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        return "", describe_request_failure(exc)
    match = re.search(r"window\.location\.href='(https://www\.3gpp\.org/ftp/[^'\r\n]+)'", response.text)
    return (match[1] if match else ""), ""


class PortalResolver:
    """요청 간격과 같은 실행에서 확인한 주소만 관리한다. 실패는 캐시하지 않는다."""

    def __init__(self):
        self.cache: dict[str, str] = {}
        self.last_request: float | None = None
        self.requests_sent = 0
        self.http_errors: Counter[str] = Counter()

    def resolve(self, tdoc: str) -> str:
        if tdoc in self.cache:
            return self.cache[tdoc]
        for _ in range(3):
            if self.last_request is not None:
                delay = REQUEST_INTERVAL - (time.monotonic() - self.last_request)
                if delay > 0:
                    time.sleep(delay)
            self.last_request = time.monotonic()
            self.requests_sent += 1
            url, error = extract_ftp_url_from_portal(PORTAL_TDOC_URL.format(tdoc))
            if error:
                self.http_errors[error] += 1
            if url:
                self.cache[tdoc] = url
                return url
        return ""


def write_aria2c_input_file(layout: Layout, urls: list[dict[str, str]]) -> None:
    """같은 파일시스템의 임시 파일에서 입력 목록을 원자적으로 교체한다."""
    output = layout.output
    relative_file(layout.root, output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                         prefix=".aria2c-input-", delete=False) as stream:
            temporary = Path(stream.name)
            for item in urls:
                stream.write(f"{item['url']}\n  dir={item['output_dir']}\n  out={item['filename']}\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def generate_lists(layout: Layout, resolver: PortalResolver | None = None) -> int:
    resolver = resolver or PortalResolver()
    urls: list[dict[str, str]] = []
    failed = []
    releases = discover_releases(layout)
    # CSV 형식을 전부 검사한 뒤 네트워크를 사용한다. 잘못된 입력은 옛 목록으로 진행하지 않는다.
    try:
        inputs = [(release, expected_tdocs(layout, release)) for release in releases]
    except (ValueError, csv.Error) as exc:
        write_aria2c_input_file(layout, [])
        print(f"CR 목록 오류: {exc}", file=sys.stderr)
        return 1
    for release, expected in inputs:
        print(f"[{layout.wg} {release}]")
        if expected is None:
            failed.append(release)
            print("  cr_list.csv 없음")
            continue
        for tdoc in expected:
            url = resolver.resolve(tdoc)
            if not url:
                failed.append(tdoc)
                continue
            urls.append({"url": url, "filename": f"{tdoc}.zip",
                         "output_dir": (layout.source / release / "TSG").as_posix()})
        print(f"  고유 TSG TDoc: {len(expected)}")
    # 0건·실패도 이번 결과로 교체하여 이전 실행의 주소를 그대로 내려받지 않게 한다.
    write_aria2c_input_file(layout, urls)
    print(f"다운로드 항목 {len(urls)}개 · 주소 확인 실패/목록 누락 {len(failed)}개")
    if failed:
        print("미완료: " + ", ".join(failed[:20]))
        for detail, count in resolver.http_errors.most_common(3):
            print(f"CR Portal 요청 오류 {count}회: {detail}", file=sys.stderr)
    return 1 if failed or not urls else 0


def verify_release(layout: Layout, release: str) -> tuple[int, list | None]:
    """(고유 TDoc 수, 없는 TDoc와 CR 목록). CSV가 없으면 (0, None)."""
    expected = expected_tdocs(layout, release)
    if expected is None:
        print(f"[{release}] cr_list.csv 없음")
        return 0, None
    missing = []
    for tdoc in sorted(expected):
        target = layout.source / release / "TSG" / f"{tdoc}.zip"
        control = target.with_name(target.name + ".aria2")
        relative_file(layout.root, target)
        relative_file(layout.root, control)
        if not target.is_file() or control.exists():
            missing.append((tdoc, expected[tdoc]))
    print(f"[{release}] TSG TDocs: {len(expected) - len(missing)}/{len(expected)}")
    for tdoc, crs in missing[:20]:
        specs = ", ".join(f"{spec} CR{number}" for spec, number in crs[:3])
        print(f"  - {tdoc} ({specs}{' ...' if len(crs) > 3 else ''})")
    if len(missing) > 20:
        print(f"  ... {len(missing) - 20}개 더 있음")
    return len(expected), missing


def verify_lists(layout: Layout) -> int:
    total_expected = total_missing = 0
    no_list = []
    releases = discover_releases(layout)
    if not releases:
        no_list.append(layout.source.as_posix())
    for release in releases:
        expected, missing = verify_release(layout, release)
        if missing is None:
            no_list.append(release)
        else:
            total_expected += expected
            total_missing += len(missing)
    print(f"{layout.wg}: 기대 {total_expected}개 · 미완료 {total_missing}개 · 목록 누락 {len(no_list)}개")
    if no_list or total_missing:
        print("CR 목록과 다운로드를 확인하고 02 → 03을 다시 실행한다.")
        return 1
    print("목록의 모든 TSG TDoc 파일이 있고 aria2 제어 파일이 없다.")
    return 0


def main(argv: list[str] | None = None, *, action: str | None = None,
         wg: str | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    if action is None:
        parser.add_argument("action", choices=("list", "verify"))
    if wg is None:
        parser.add_argument("--wg", required=True, choices=WGS)
    args = parser.parse_args(argv)
    layout = Layout(PROJECT_ROOT, wg or args.wg)
    try:
        operation = action or args.action
        return generate_lists(layout) if operation == "list" else verify_lists(layout)
    except (Refused, ValueError, OSError, csv.Error) as exc:
        print(f"CR 목록 처리 실패: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
