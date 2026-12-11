#!/usr/bin/env python3
"""
Phase-10 작업 1, 단계 1-1: 신규 미팅 FTP 다운로드

3GPP FTP에서 대상 미팅의 Docs/ + Report/ 폴더를 스캔하고
aria2c input 파일을 생성한 후 다운로드를 실행한다.

Usage:
    # aria2c input 생성만 (다운로드 안 함)
    python3 scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py TSGR2_123 --dry-run

    # 생성 + 다운로드 실행
    python3 scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py TSGR2_123

Spec 참조: Phase-10 §3.1 Task 1, Phase-0 Step-1
Ontology: 회의 원시 문서를 수집하며 온톨로지 인스턴스는 후속 단계가 만든다.
Cycle: 목록 확인 → 수집 입력 게시 → 전송 → 보유·무결성 확인.
배경: 회의 범위의 경로와 원시 파일을 보존하며 수집 실패를 전달한다.
사용: 위 CLI로 회의 한 건을 실행한다.
LLM: 사용하지 않는다.
"""

import argparse
import hashlib
import os
import json
import re
import tempfile
import zipfile
import zlib
import shutil
import shlex
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urljoin

import requests
from bs4 import BeautifulSoup

# CA 설정은 requests와 aria2의 인증서 검증을 유지한다.

# === Configuration ===
PROJECT_ROOT = Path(__file__).resolve().parents[7]  # spectra/
# `source`의 파일은 다른 경로와 하드링크로 연결될 수 있다. 기존 파일에 쓰면
# 같은 inode를 참조하는 파일도 변경되므로 다운로드 전에 하드링크를 분리한다.
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "data-integrity"))
from source_slot import unshare_aria2c_targets

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from source_http import describe_request_failure, source_headers  # noqa: E402
from tls_policy import aria2_tls_options  # noqa: E402
from atomic_io import write_text_atomic  # noqa: E402
import zip_names  # noqa: E402 — 항목 이름이 중앙 목록과 지역 머리에서 다른 zip 도 내용을 읽는다
import archive_head  # noqa: E402 — `.zip` 이름 파일의 실제 형식을 머리 바이트로 가른다

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # phase-10/
from core.config_loader import normalize_meeting_id  # noqa: E402
from core import minutes_recognizer  # noqa: E402

# 지원 WG와 FTP URL·코퍼스·로그 경로는 axis 레지스트리에서 조회한다.
SUPPORTED_WGS = axis.wgs_of("RAN")

# 런타임에 설정되는 전역 (main에서 WG 인자로 설정)
WG = "RAN2"
BASE_FTP_URL = axis.ftp_url(WG, trailing_slash=True)
SOURCE_DIR = axis.tree_path("corpus", wg=WG, doc_type="meetings", slot="source")
LOGS_DIR = axis.tree_path("logs", wg=WG, phase="phase-10")

# 다운로드 대상 폴더 (Phase-0 Step-1 기준).
# `Docs`는 고정 이름이고, 회의록 폴더(`Report`·`Reports`)는 실행 시 목록에서 찾는다.
# 확정 회의록이 아직 발행되지 않았을 때는 오류와 구분하여 종료코드 3을 반환한다.
EXIT_NOT_READY = 3
NOT_READY_MARKER = "[NOT_READY]"

FIXED_FOLDERS = ["Docs"]

SESSION = requests.Session()


def _source_get(url: str, *, timeout: int) -> requests.Response:
    SESSION.headers.update(source_headers())
    return SESSION.get(url, timeout=timeout)


def _configure_wg(wg: str) -> None:
    """WG에 따라 전역 경로/URL 재설정."""
    global BASE_FTP_URL, SOURCE_DIR, LOGS_DIR, WG
    if wg not in SUPPORTED_WGS:
        raise ValueError(f"Unknown WG: {wg}. 허용: {list(SUPPORTED_WGS)}")
    WG = wg
    BASE_FTP_URL = axis.ftp_url(wg, trailing_slash=True)
    SOURCE_DIR = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="source")
    LOGS_DIR = axis.tree_path("logs", wg=wg, phase="phase-10")


def validate_meeting_id(meeting_id: str) -> bool:
    """FTP 폴더명이 회의인지 판별한다.

    core.config_loader.normalize_meeting_id의 WG별 회의명 규칙을 사용한다.
    """
    return bool(normalize_meeting_id(meeting_id, wg=WG))


def discover_report_folders(meeting_id: str) -> list[str]:
    """회의 폴더 목록에서 회의록 폴더를 찾는다.

    폴더 이름 판정은 `core/minutes_recognizer`에 위임한다.
    """
    root_url = f"{BASE_FTP_URL}{meeting_id}/"
    try:
        resp = _source_get(root_url, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as e:
        raise RuntimeError(f"회의 폴더 목록 접근 실패: {describe_request_failure(e)}") from None
    _, subdirs, _ = parse_listing(resp.text, root_url)
    found = minutes_recognizer.find_report_dirs(subdirs)
    if not found:
        shown = ", ".join(sorted(subdirs)[:6]) or "(없음)"
        print(f"  [WARN] 회의록 폴더를 찾지 못했습니다. 하위 디렉토리: {shown}")
    return found


def check_final_report(meeting_id: str) -> dict:
    """회의록 발행 상태를 확인한다 (Spec §2.3 D-5).

    원격 파일 목록과 보관 폴더 여부를 `core/minutes_recognizer`에 전달하여
    회의록 파일명·판본의 발행 상태를 판정한다.
    """
    try:
        report_dirs = discover_report_folders(meeting_id)
    except RuntimeError as exc:
        return {"status": "ERROR", "reason": str(exc)}
    if not report_dirs:
        return {"status": "NOT_READY", "reason": "회의록 폴더가 아직 없습니다"}

    names: list[str] = []
    in_archive: list[int] = []
    for report_dir in report_dirs:
        dir_url = f"{BASE_FTP_URL}{meeting_id}/{report_dir}/"
        try:
            resp = _source_get(dir_url, timeout=30)
            resp.raise_for_status()
        except requests.RequestException as e:
            return {"status": "ERROR", "reason": f"회의록 목록 접근 실패: {describe_request_failure(e)}"}
        file_urls, subdirs, _ = parse_listing(resp.text, dir_url)
        files = [unquote(Path(u).name) for u in file_urls]
        names.extend(files)
        in_archive.extend([0] * len(files))
        # 하위 폴더 한 단계까지 확인한다. 보관 폴더(`History/`·`Archive/`) 여부를
        # 함께 전달하여 보관 판본과 현재 판본의 우선순위를 구분한다.
        for sub in sorted(subdirs):
            sub_url = f"{dir_url}{sub}/"
            try:
                sub_resp = _source_get(sub_url, timeout=30)
                sub_resp.raise_for_status()
            except requests.RequestException as e:
                return {"status": "ERROR", "reason": f"회의록 하위 목록 접근 실패: {describe_request_failure(e)}"}
            sub_urls, _, _ = parse_listing(sub_resp.text, sub_url)
            sub_files = [unquote(Path(u).name) for u in sub_urls]
            names.extend(sub_files)
            in_archive.extend([minutes_recognizer.archived([sub])] * len(sub_files))

    return minutes_recognizer.decide(names, in_archive)

def parse_listing(html: str, url: str) -> tuple[list[str], list[str], dict[str, str]]:
    """목록 페이지 한 장을 (파일 URL, 하위 디렉토리 이름, 파일 URL 별 크기 칸) 으로 가른다.

    파일과 하위 디렉토리가 함께 있는 목록을 처리한다. 링크의 class="file" 또는
    행의 크기 칸에 값이 있으면 파일로 분류하고, 두 표시가 다르면 경고한다.
    두 표시가 모두 없으면 하위 디렉토리로 분류한다.

    다운로드 후 크기를 대조할 수 있도록 파일 URL별 크기 표기도 반환한다.
    """
    soup = BeautifulSoup(html, "html.parser")
    file_urls: list[str] = []
    subdirs: list[str] = []
    sizes: dict[str, str] = {}

    for row in soup.find_all("tr"):
        cells = row.find_all("td")
        if len(cells) < 5:
            continue
        anchor = cells[2].find("a")
        href = anchor.get("href", "") if anchor else ""
        if not href:
            continue
        name = unquote(href.rstrip("/").rsplit("/", 1)[-1])
        if not name:
            continue
        by_class = "file" in (anchor.get("class") or [])
        by_size = bool(cells[4].get_text(strip=True))
        if by_class != by_size:
            print(f"  [WARN] 목록 문법이 어긋납니다 — {name}:"
                  f" class={anchor.get('class')} 크기칸={cells[4].get_text(strip=True)!r}")
        if by_class or by_size:
            file_url = urljoin(url, href)
            file_urls.append(file_url)
            sizes[file_url] = cells[4].get_text(strip=True)
        else:
            subdirs.append(name)

    return file_urls, subdirs, sizes


def scan_ftp_flat(url: str) -> tuple[list[str], list[str], dict[str, str]]:
    """FTP 디렉토리 한 장의 파일 URL 목록 · 하위 디렉토리 이름 · 크기 칸 (재귀 없음).

    하위 디렉토리는 재귀 수집하지 않고 이름을 반환하여 호출부가 처리 범위를 정한다.
    """
    try:
        resp = _source_get(url, timeout=60)
        resp.raise_for_status()
    except requests.RequestException as e:
        raise RuntimeError(f"FTP 목록 접근 실패: {describe_request_failure(e)}") from None

    file_urls, subdirs, sizes = parse_listing(resp.text, url)

    if not file_urls and not subdirs:
        # 표를 읽지 못한 것과 진짜 빈 폴더는 다르다. 자식 링크가 있는데 표에서
        # 아무것도 나오지 않았다면 문법이 어긋난 것이므로, 0 을 적지 않고 알린 뒤
        # 링크 쪽 판정으로 되돌아간다.
        soup = BeautifulSoup(resp.text, "html.parser")
        loose = []
        for link in soup.find_all("a"):
            href = link.get("href", "")
            if not href or href.startswith("?") or href.startswith("/"):
                continue
            if href == "../" or href.endswith("/"):
                continue
            loose.append(urljoin(url, href))
        if loose:
            print(f"  [WARN] 목록 표를 읽지 못했습니다 — 링크 {len(loose)}건을 파일로 봅니다: {url}")
            return loose, [], {}

    return file_urls, subdirs, sizes


# 목록의 크기 칸은 1024 단위 값을 소수 한 자리에서 버림해 쉼표 소수점으로 적는다
# ("123,3 KB"). 수십 MB 문서도 KB 로 적힌다.
_LISTED_SIZE_RE = re.compile(r"^(\d+)[,.](\d)\s*(B|KB|MB|GB)$")
_LISTED_UNIT = {"B": 1, "KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}


def listed_size_agrees(n_bytes: int, listed: str) -> bool | None:
    """로컬 파일 크기가 목록의 버림 표시값과 일치하는지 반환한다. 형식이 다르면 None.

    목록은 단위의 1/10까지 표시하므로 그보다 작은 크기 차이는 구분하지 못한다.
    """
    m = _LISTED_SIZE_RE.match(listed.strip())
    if not m:
        return None
    tenths = int(m.group(1)) * 10 + int(m.group(2))
    return n_bytes * 10 // _LISTED_UNIT[m.group(3)] == tenths


def meeting_relative_path(meeting_id: str, url: str) -> str:
    """이 회의 URL에 속하고 로컬 회의 폴더 안에 놓이는 경로만 돌려준다."""
    base_url = f"{BASE_FTP_URL}{meeting_id}/"
    if not url.startswith(base_url) or any(c in url for c in "\r\n\x00"):
        raise ValueError(f"회의 범위 밖 URL: {url!r}")
    relative = unquote(url[len(base_url):])
    if (not relative or "\\" in relative
            or any(c in relative for c in "\r\n\x00")
            or any(part in ("", ".", "..") for part in relative.split("/"))):
        raise ValueError(f"유효하지 않은 파일 경로: {relative!r}")
    local_base = (SOURCE_DIR / meeting_id).resolve()
    if not (local_base / relative).resolve().is_relative_to(local_base):
        raise ValueError(f"회의 폴더 밖 저장 경로: {relative!r}")
    return relative


def generate_aria2c_input(meeting_id: str, file_urls: list[str], output_path: Path) -> int:
    """aria2c input 파일 생성. 각 줄: URL + 저장 경로."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    local_base = SOURCE_DIR / meeting_id

    lines = []
    for url in file_urls:
        # URL → 상대 경로 계산
        rel_path = meeting_relative_path(meeting_id, url)
        local_path = local_base / rel_path
        lines.append(url)
        lines.append(f"  dir={local_path.parent}")
        lines.append(f"  out={local_path.name}")

    write_text_atomic(output_path, "\n".join(lines) + "\n")
    return len(file_urls)


# aria2 는 실패를 두 모양으로 적는다. 오류코드와 URI 가 한 줄에 같이 나오기도 하고
# (errorCode=3 URI=...), URI 는 앞선 "Download aborted. URI=..." 줄에만 나오기도 한다.
_ARIA2_URI_RE = re.compile(r"URI=(\S+)")
_ARIA2_ERRCODE_RE = re.compile(r"errorCode=(\d+)")
# aria2 오류코드 3 = Resource not found(HTTP 404).
ARIA2_RESOURCE_NOT_FOUND = "3"


def parse_aria2c_failures(log_text: str) -> tuple[dict[str, set[str]], int]:
    """aria2 로그 조각에서 실패를 오류코드별 URI 집합으로 가른다.

    URI 를 어느 줄에서도 붙이지 못한 실패는 따로 세어 돌려준다 — 그런 실패가
    하나라도 있으면 무엇이 실패했는지 모르는 것이므로 면제 판단을 해서는 안 된다.
    """
    by_code: dict[str, set[str]] = {}
    unattributed = 0
    last_uri = ""
    for line in log_text.splitlines():
        m_uri = _ARIA2_URI_RE.search(line)
        if m_uri:
            last_uri = m_uri.group(1)
        m_code = _ARIA2_ERRCODE_RE.search(line)
        if not m_code:
            continue
        if not last_uri:
            unattributed += 1
            continue
        by_code.setdefault(m_code.group(1), set()).add(last_uri)
    return by_code, unattributed


def held_files(local_dir: Path, listed: dict[str, str] | None = None) -> set[str]:
    """온전히 받아 둔 파일의 상대 이름 집합.

    aria2c 는 받다 만 파일 옆에 `.aria2` 제어 파일을 남긴다. 그 파일이 있으면
    이름은 있어도 내용은 아직 다 오지 않은 것이므로 보유로 세지 않는다.
    다운로드 대상 선택과 수집 완료 판정에서 같은 보유 파일 기준을 사용한다.

    제어 파일만으로는 모자란다. aria2 는 제어 파일을 정해진 간격과 정상 종료 때만
    쓰므로, 받는 도중 기계가 꺼지거나 프로세스가 강제로 끝나면 제어 파일 없이 앞부분만
    든 파일이 남는다 — 이름도 있고 표시도 없어 다 받은 파일과 똑같아 보인다. 그래서
    `listed`(상대 이름 → 목록 크기 칸)가 주어지면 길이가 그 칸과 어긋나는 파일도
    보유로 세지 않는다(`short_files`).
    """
    if not local_dir.exists():
        return set()
    names = {str(p.relative_to(local_dir)) for p in local_dir.rglob("*") if p.is_file()}
    partial = {n[: -len(".aria2")] for n in names if n.endswith(".aria2")}
    held = {n for n in names if not n.endswith(".aria2")} - partial
    return held - set(short_files(local_dir, listed or {}, held)[0])


def short_files(local_dir: Path, listed: dict[str, str],
                names: set[str]) -> tuple[list[str], list[str]]:
    """`names` 가운데 길이가 목록 크기 칸과 어긋나는 것과 칸을 읽지 못한 것.

    칸을 읽지 못한 이름은 길이로 판정하지 못하므로 제어 파일 규칙만 따른다 —
    따로 돌려주어 호출부가 그 수를 알린다.
    """
    short, unreadable = [], []
    for name in sorted(names):
        if name not in listed:
            continue
        agrees = listed_size_agrees((local_dir / name).stat().st_size, listed[name])
        if agrees is None:
            unreadable.append(name)
        elif not agrees:
            short.append(name)
    return short, unreadable


def archive_damage(path: Path) -> str | None:
    """받은 `path` 가 온전하지 않으면 그 사유, 아니면 None.

    형식은 확장자가 아니라 머리 바이트로 가른다(`archive_head.sniff`). 이름이 `.zip` 인 파일이
    0바이트이거나, 서버가 파일 대신 돌려준 웹 응답(HTML·XML)이거나, ZIP · 7z · RAR 어느 서명도
    아니고 zipfile 도 읽지 못하면 받은 것으로 치지 않는다 — 그 사유를 돌려주어 다시 받을 목록에
    오르게 한다(`archive_head.download_failure`). `.zip` 이름의 7z 는 `7z t` 로, RAR 는 7z 에 해제
    코덱이 없어 libarchive 로(`archive_head.rar_readable`) 끝까지 읽어 본다.

    파이썬 zipfile 이 읽지 못한다고 깨진 것은 아니다. 항목 이름이 중앙 목록과 지역 머리에서 다른
    zip 은 표준 `testzip()` 이 멈추지만 내용은 온전하다 — 그래서 `zip_names.testzip` 으로 읽는다.
    Deflate64(압축 방식 9)는 zipfile 이 풀지 못하고, 온전한 zip 한 벌 뒤에 더 길던 다른 판의
    꼬리(중앙 목록과 끝 기록)가 남은 zip 은 zipfile 이 꼬리의 중앙 목록을 읽어 CRC 불일치로 읽는다.
    그래서 zipfile 이 거부한 파일은 7z 로 한 번 더 시험해(`7z t`) 종료코드 0 이면 온전한 것으로 본다.
    두 판이 이어 붙은 파일과 잘린 파일은 7z 도 거부한다. 7z 를 부르지 못하거나 시간 안에 끝나지
    않으면 zipfile 의 판정을 따른다.
    이름이 `.zip` 이 아닌 파일은 ZIP 형식일 때만 검사한다. 나머지 형식(PDF · 옛 Word · HTML 문서)은
    담긴 검사값이 없어 판정하지 못하므로 None 이다 — 회의 폴더에는 HTML 문서가 정상으로 올라온다.
    """
    kind = archive_head.sniff(path)
    if archive_head.expects_archive(path):
        failure = archive_head.download_failure(kind, path)
        if failure is not None:
            return failure
        if kind == "rar":
            # 읽을 도구가 없으면(None) 판정하지 않는다 — 도구 부재를 손상으로 읽지 않는다.
            return "RAR 를 끝까지 읽지 못함" if archive_head.rar_readable(path) is False else None
        if kind == "7z":
            try:
                cp = subprocess.run(["7z", "t", "-p-", "--", str(path)],
                                    capture_output=True, timeout=600)
            except (subprocess.TimeoutExpired, OSError):
                return None
            return None if cp.returncode == 0 else "7z 시험 실패"
    elif kind != "zip":
        return None
    try:
        with zipfile.ZipFile(path) as z:
            bad = zip_names.testzip(z)
        if bad is None:
            return None
        why = f"CRC 불일치 {bad}"
    except (OSError, zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError,
            RuntimeError, ValueError) as e:
        why = f"{type(e).__name__}: {e}"
    try:
        cp = subprocess.run(["7z", "t", "-p-", "--", str(path)], capture_output=True, timeout=600)
    except (subprocess.TimeoutExpired, OSError):
        return why
    return None if cp.returncode == 0 else why


def damaged_archives(local_dir: Path, names) -> list[tuple[str, str]]:
    """`names` 가운데 받은 것으로 칠 수 없거나 온전하지 않은 것과 그 사유(`archive_damage`).

    길이가 목록 크기 칸과 맞아도 내용이 온전하다는 뜻은 아니다. 이어 받기는 로컬 파일이 원격의
    앞부분이라고 가정하는데, 회의 목록(`TDoc_List_*.xlsx`)처럼 같은 이름으로 다시 만들어 올리는
    파일은 그 사이 원격이 바뀌어 있어 두 판이 이어 붙는다. 길이는 새 판과 같고 앞부분만 옛 판이라
    길이 판정을 통과한다. ZIP 형식은 항목마다 CRC 를 지니므로 그런 파일을 가려낼 수 있다.
    """
    out = []
    for name in names:
        why = archive_damage(local_dir / name)
        if why is not None:
            out.append((name, why))
    return out


def fetch_fresh(url: str, dest: Path) -> bool:
    """`url` 을 연결 하나로 처음부터 받아 `dest` 에 쓴다. 종료코드 0 이고 파일이 생겼을 때만 성공이다."""
    cmd = [
        "aria2c",
        "--continue=false",
        "--allow-overwrite=true",
        "--auto-file-renaming=false",
        *aria2_tls_options(),
        "--max-connection-per-server=1",
        "--split=1",
        "--console-log-level=warn",
        "--summary-interval=0",
        f"--dir={dest.parent}",
        f"--out={dest.name}",
        url,
    ]
    try:
        cp = subprocess.run(cmd, capture_output=True, timeout=1800)
    except (subprocess.TimeoutExpired, OSError):
        return False
    return cp.returncode == 0 and dest.is_file()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def settle_damaged(local_dir: Path, damaged: list[tuple[str, str]], wanted: dict[str, str],
                   fetch=fetch_fresh) -> tuple[list[str], list[tuple[str, str]], list[tuple[str, str]]]:
    """무결성 검사를 통과하지 못한 파일을 다시 받아 손상 원인을 구분한다.

    돌려주는 것: (다시 받아 온전해진 이름, 원격 판이 깨진 이름과 사유, 지운 이름과 사유).
    다시 받은 판이 온전하면 그 판으로 바꾼다. 다시 받은 판도 깨져 있고 바이트가 첫 판과 같으면
    원격에 올라 있는 판 자체가 깨진 것이다 — 지우면 다음 실행이 같은 바이트를 또 받아 또 지우므로
    반복 실행으로 복구되지 않는다. 그런 파일은 보존하고 경고한다(추출 실패는 후속 단계가
    집계한다). 다시 받은 바이트도 손상됐고 이전 파일과 다르면 기존 파일을 지우고 실패로 반환한다.
    """
    repaired: list[str] = []
    upstream: list[tuple[str, str]] = []
    failed: list[tuple[str, str]] = []
    for name, why in damaged:
        path = local_dir / name
        # 같은 파일 시스템에 받아야 os.replace 로 바꿀 수 있다.
        with tempfile.TemporaryDirectory(prefix=".refetch-", dir=path.parent) as tmp:
            fresh = Path(tmp) / path.name
            got = fetch(wanted[name], fresh)
            if got and archive_damage(fresh) is None:
                os.replace(fresh, path)
                repaired.append(name)
                continue
            if got and file_sha256(fresh) == file_sha256(path):
                upstream.append((name, why))
                continue
        path.unlink()
        failed.append((name, why))
    return repaired, upstream, failed


def resolve_aria2c_outcome(wanted: dict[str, str], local_dir: Path,
                           log_text: str,
                           listed: dict[str, str] | None = None) -> tuple[bool, list[str], str]:
    """aria2c의 실패가 서버 목록의 404 항목으로만 설명되는지 판정한다.

    전체 서버 목록의 각 파일이 로컬에 있거나 이번 실행에서 404로 확인되어야 한다.
    로컬에 보유한 파일이 하나 이상이고, 출처를 확인할 수 없는 실패나 다른 오류코드가
    없을 때만 성공으로 처리한다. 재실행에서 404 파일만 요청했어도 전체 목록을 기준으로 판정한다.
    """
    by_code, unattributed = parse_aria2c_failures(log_text)
    if unattributed:
        return False, [], f"URI 를 붙이지 못한 실패 {unattributed}건"
    if not by_code:
        return False, [], "이번 실행의 로그에서 실패 항목을 읽지 못했다"
    other = {code: uris for code, uris in by_code.items() if code != ARIA2_RESOURCE_NOT_FOUND}
    if other:
        detail = " · ".join(f"코드 {c} {len(u)}건" for c, u in sorted(other.items()))
        return False, [], f"404 가 아닌 실패가 있다({detail})"

    not_found = by_code[ARIA2_RESOURCE_NOT_FOUND]
    stray = not_found - set(wanted.values())
    if stray:
        return False, [], f"요청하지 않은 URL 이 실패 목록에 있다({len(stray)}건)"

    held = held_files(local_dir, listed)
    not_found_names = {name for name, url in wanted.items() if url in not_found}
    uncovered = sorted(set(wanted) - held - not_found_names)
    if uncovered:
        return False, [], f"404 도 아니고 도착하지도 않은 파일 {len(uncovered)}건(예: {uncovered[0]})"
    arrived = len(set(wanted) & held)
    if not arrived:
        return False, [], "서버가 광고한 것 중 온전히 받아 둔 파일이 하나도 없다"
    return True, sorted(not_found), (
        f"서버에 없는 {len(not_found_names)}건을 뺀 {arrived}건이 모두 도착했다")


def run_aria2c(input_file: Path, log_file: Path, wanted: dict[str, str],
               local_dir: Path, listed: dict[str, str] | None = None) -> bool:
    """aria2c 실행. Phase-0 Step-1 설정 재사용."""
    freed = unshare_aria2c_targets(input_file)
    if freed:
        print(f"  받기 전 공유 끊음: {freed}자리")

    cmd = [
        "aria2c",
        f"--input-file={input_file}",
        "--max-connection-per-server=16",
        "--split=5",
        "--max-concurrent-downloads=20",
        # 이어 받지 않는다. 받을 이름의 자리에 남은 바이트는 실행 전에 지운다(main).
        "--continue=false",
        "--allow-overwrite=false",
        "--auto-file-renaming=false",
        *aria2_tls_options(),
        f"--log={log_file}",
        "--log-level=warn",
        "--console-log-level=notice",
    ]

    # aria2 는 --log 에 덧붙인다. 이번 실행이 쓴 부분만 읽어야 지난 실행의 실패가
    # 이번 판정에 섞이지 않는다.
    log_offset = log_file.stat().st_size if log_file.exists() else 0

    print(f"\n  aria2c 실행 중... (로그: {log_file})")
    result = subprocess.run(cmd, capture_output=False)
    if result.returncode == 0:
        # 종료코드 0이어도 서버 목록의 파일이 크기·제어 파일 검사를 통과했는지 확인한다.
        uncovered = sorted(set(wanted) - held_files(local_dir, listed))
        if uncovered:
            print(f"  aria2c 종료코드 0 — 그러나 목록 길이대로 손에 없는 파일 {len(uncovered)}건"
                  f"(예: {uncovered[0]})")
            return False
        return True

    log_text = ""
    if log_file.exists():
        with log_file.open("rb") as fh:
            fh.seek(log_offset)
            log_text = fh.read().decode("utf-8", errors="replace")

    ok, not_found, reason = resolve_aria2c_outcome(wanted, local_dir, log_text, listed)
    print(f"  aria2c 종료코드 {result.returncode} — {reason}")
    if not ok:
        return False

    record = log_file.with_suffix(".notfound.txt")
    record.write_text("\n".join(not_found) + "\n", encoding="utf-8")
    print(f"  서버가 목록에 적어 놓고 내주지 않은 URL {len(not_found)}건 (기록: {record})")
    for uri in not_found:
        print(f"    404 {uri}")
    return True


def _main():
    parser = argparse.ArgumentParser(description="Phase-10: 신규 미팅 FTP 다운로드")
    parser.add_argument("meeting_id", help="미팅 식별자 (예: TSGR2_123, TSGR2_131)")
    parser.add_argument("--wg", default="RAN2", choices=list(SUPPORTED_WGS),
                        help="Working Group (기본: RAN2)")
    parser.add_argument("--dry-run", action="store_true", help="aria2c input 생성만, 다운로드 안 함")
    parser.add_argument("--skip-report-check", action="store_true", help="Final Report 확인 생략")
    parser.add_argument("--source-manifest", type=Path,
                        help="WG·회의·경로·크기·SHA256이 고정된 선택 파일 JSON")
    args = parser.parse_args()

    # WG 설정 (전역 경로/URL 업데이트)
    _configure_wg(args.wg)

    meeting_id = args.meeting_id

    # 1. 미팅 ID 검증
    if not validate_meeting_id(meeting_id):
        print(f"[ERROR] 회의 폴더가 아닙니다: {meeting_id} (현재 WG: {args.wg})")
        wg_num = args.wg[-1]
        print(f"  예: TSGR{wg_num}_123, TSGR{wg_num}_124b, TSGR{wg_num}_123-bis")
        print("  애드혹(AHs)·워크숍·취소된 회의는 받지 않습니다.")
        sys.exit(1)

    selection = None
    if args.source_manifest is not None:
        from collection_sources import load_meeting_sources
        try:
            selection = load_meeting_sources(args.source_manifest, wg=WG,
                meeting=meeting_id, base_url=BASE_FTP_URL)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))

    print(f"=== Phase-10 작업 1: {meeting_id} 데이터 수집 ===\n")

    # 3. Final Report 확인 (Spec §2.3 D-5)
    if not args.skip_report_check:
        print("[1/4] Final Report 확인 중...")
        report_status = check_final_report(meeting_id)
        print(f"  상태: {report_status['status']}")

        if report_status["status"] == "COMPLETE":
            print(f"  파일: {report_status['file']}")
        elif report_status["status"] == "DRAFT":
            print(f"  [WARN] Draft만 존재: {report_status['file']}")
            print("  Final Report가 아직 발행되지 않았습니다. 처리 대상이 아닙니다.")
            print(f"{NOT_READY_MARKER} final_report_draft: {report_status['file']}")
            sys.exit(EXIT_NOT_READY)
        elif report_status["status"] == "UNRECOGNIZED":
            # "없다"와 "알아보지 못한다"를 한 줄로 적으면, 명명 규칙이 바뀐 날
            # 그 회의가 조용히 미발행으로 읽힌다.
            print(f"  [ERROR] {report_status.get('reason', 'unknown')}")
            sys.exit(1)
        elif report_status["status"] == "NOT_READY":
            print(f"{NOT_READY_MARKER} final_report_not_ready: {report_status.get('reason', 'unknown')}")
            sys.exit(EXIT_NOT_READY)
        elif report_status["status"] == "ERROR":
            print(f"  [ERROR] Report 확인 실패: {report_status.get('reason', 'unknown')}")
            sys.exit(1)
    else:
        print("[1/4] Final Report 확인 생략 (--skip-report-check)")

    if selection is not None:
        from collection_sources import collect_meeting_sources
        try:
            if not args.dry_run:
                SESSION.headers.update(source_headers())
            receipt = collect_meeting_sources(selection, SOURCE_DIR / meeting_id, SESSION,
                                              dry_run=args.dry_run)
        except (OSError, ValueError) as exc:
            detail = describe_request_failure(exc) if isinstance(exc, requests.RequestException) else str(exc)
            print(f"[ERROR] 선택 파일 수집 실패: {detail}")
            sys.exit(1)
        print("##METRICS##" + json.dumps(receipt, ensure_ascii=False))
        return

    # 4. FTP 스캔
    all_files = []
    sizes: dict[str, str] = {}
    report_folders = discover_report_folders(meeting_id)
    for folder in FIXED_FOLDERS + report_folders:
        folder_url = f"{BASE_FTP_URL}{meeting_id}/{folder}/"
        print(f"\n[2/4] FTP 스캔: {folder}/ ...")
        files, subdirs, folder_sizes = scan_ftp_flat(folder_url)
        sizes.update(folder_sizes)
        print(f"  {folder}/: {len(files)} files")
        if folder in report_folders:
            # 발행 판정과 같은 깊이: 회의록 폴더의 바로 아래 한 단계까지 수집한다.
            for sub in sorted(subdirs):
                nested_files, _, nested_sizes = scan_ftp_flat(f"{folder_url}{sub}/")
                files.extend(nested_files)
                sizes.update(nested_sizes)
        elif subdirs:
            print(f"  {folder}/: 하위 디렉토리 {len(subdirs)}건 — 이 단계의 수집 범위"
                  f" 밖입니다(받지 않음): {', '.join(subdirs)}")
        all_files.extend(files)

    if not all_files:
        print("\n[ERROR] 다운로드할 파일이 없습니다.")
        sys.exit(1)

    # 원격 파일 목록과 로컬 보유 파일을 대조한다. 저장 경로는 aria2c 입력 생성과
    # 같은 함수를 사용하여 계산한다.
    wanted = {meeting_relative_path(meeting_id, url): url for url in all_files}
    listed = {name: sizes[url] for name, url in wanted.items() if url in sizes}

    local_dir = SOURCE_DIR / meeting_id
    held = held_files(local_dir, listed)
    on_disk = {name for name in wanted if (local_dir / name).is_file()
               and not (local_dir / f"{name}.aria2").exists()}
    short, unreadable = short_files(local_dir, listed, on_disk)
    if unreadable:
        print(f"  [WARN] 목록 크기 칸을 읽지 못해 길이로 판정하지 못한 파일 {len(unreadable)}건"
              f"(예: {unreadable[0]} = {listed[unreadable[0]]!r})")
    missing = sorted(set(wanted) - held)
    # 받을 이름의 자리에 남은 바이트(길이가 어긋난 파일 · `.aria2` 제어 파일이 붙은 받다 만
    # 파일)는 이어 받지 않고 지운 뒤 처음부터 받는다. 이어 받기는 로컬 파일이 원격의 앞부분이라고
    # 가정하는데, 원격이 다른 판으로 바뀐 경우 두 판을 이어 붙인다 — 제어 파일이 있어도 같다.
    # 이 경로만 삭제하므로 같은 inode를 참조하는 다른 하드링크의 내용은 보존된다.
    if missing and not args.dry_run and not shutil.which("aria2c"):
        print("[ERROR] aria2c가 설치되어 있지 않습니다.")
        print("  설치: sudo apt install -y aria2")
        sys.exit(1)
    if not args.dry_run:
        for name in missing:
            path = local_dir / name
            control = local_dir / f"{name}.aria2"
            if path.is_file():
                why = (f"목록 길이와 어긋남(로컬 {path.stat().st_size}B · 목록 {listed[name]})"
                       if name in short else "받다 만 자리")
                print(f"  처음부터 다시 받음: {name} ({why})")
                path.unlink()
            if control.is_file():
                control.unlink()
    print(f"\n  FTP {len(wanted)}건 · 보유 {len(set(wanted) & held)}건 · 부족 {len(missing)}건")
    if not missing:
        print("  받을 것이 없습니다.")
        return

    all_files = [wanted[name] for name in missing]
    print(f"  받을 파일 수: {len(all_files)}")

    # 5. aria2c input 생성
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    input_file = LOGS_DIR / f"aria2c_input_{meeting_id}.txt"
    log_file = LOGS_DIR / f"aria2c_download_{meeting_id}.log"

    print(f"\n[3/4] aria2c input 생성: {input_file}")
    count = generate_aria2c_input(meeting_id, all_files, input_file)
    print(f"  {count} files → {input_file}")

    if args.dry_run:
        print("\n[DRY RUN] 다운로드 생략. aria2c input 파일만 생성됨.")
        command = ["aria2c", f"--input-file={input_file}", *aria2_tls_options()]
        print("  수동 실행: " + shlex.join(command))
        return

    # 6. aria2c 다운로드
    print("\n[4/4] 다운로드 시작...")
    success = run_aria2c(input_file, log_file, wanted, local_dir, listed)

    if success:
        # 이번에 받은 ZIP 형식 파일은 CRC 까지 읽는다. 깨진 것은 처음부터 한 번 더 받아
        # 전송 중 손상인지 원격 파일 자체의 손상인지 구분한다(settle_damaged).
        damaged = damaged_archives(local_dir, sorted(set(missing) & held_files(local_dir, listed)))
        repaired, upstream, failed = settle_damaged(local_dir, damaged, wanted)
        for name in repaired:
            print(f"  다시 받아 온전해짐: {name}")
        for name, why in upstream:
            print(f"  [WARN] 원격 판이 깨져 있어 그대로 둠(다시 받은 판과 바이트가 같음): {name} ({why})")
        for name, why in failed:
            print(f"  [ERROR] 받은 파일이 온전하지 않아 지움: {name} ({why})")
        success = not failed

    if success:
        # 다운로드 후 파일 수 확인
        downloaded = sum(1 for _ in local_dir.rglob("*") if _.is_file()) if local_dir.exists() else 0
        print("\n=== 완료 ===")
        print(f"  다운로드 경로: {local_dir}")
        print(f"  로컬 파일 수: {downloaded}")
    else:
        print(f"\n[ERROR] aria2c 다운로드 실패. 로그 확인: {log_file}")
        sys.exit(1)


def main():
    try:
        return _main()
    finally:
        SESSION.close()


if __name__ == "__main__":
    main()
