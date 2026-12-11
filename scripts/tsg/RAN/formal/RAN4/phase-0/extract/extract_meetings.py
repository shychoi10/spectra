#!/usr/bin/env python3
"""
Extract RAN4 Meeting ZIP files
- Full nested extraction (recursive)
- Processes Docs/*.zip and every file under Report/ (subfolders included, Archive/ excluded)
- Parallel extraction with 8 workers
- Resume capability
- 원본 폴더가 없거나 고른 회의에 zip 도 회의록 파일도 없으면 exit 1.
  원격 archive 손상은 로그에 기록한다. 다운로드 실패·중첩 해제 실패·회의록 복사 실패는 exit 1로 끝난다.
  실패한 원본은 머리 바이트 부류(`archive_head`)와 함께 로그 폴더의 `failures_*.tsv` 에 이름을 남긴다.
  서버가 파일 대신 돌려준 웹 응답(HTML·XML)은 손상이 아니라 다운로드 실패이므로 상태를
  `download_failed` 로 따로 세고 같은 목록에 재수집 대상으로 올린다.
"""

import zipfile
import zlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import argparse

# Paths
WORKSPACE_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(WORKSPACE_ROOT / "scripts" / "common" / "common"))
import os_residue  # noqa: E402
import zip_names  # noqa: E402 — 플래그 없이 담긴 UTF-8 이름을 되찾아 푼다
import rar_archive  # noqa: E402 — 7z 가 풀지 못하는 RAR 를 libarchive 로 푼다
import archive_head  # noqa: E402 — `.zip` 이름 파일의 실제 형식을 머리 바이트로 가른다
from atomic_io import copy_file_atomic  # noqa: E402
SOURCE_DIR = WORKSPACE_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "meetings" / "RAN4" / "source"
EXTRACT_DIR = WORKSPACE_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "meetings" / "RAN4" / "derived"
LOG_DIR = WORKSPACE_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-0" / "extract" / "meetings"

def setup_logging():
    """실행할 때만 로그 파일을 연다 — 모듈을 읽기만 하는 시험·점검이 빈 로그를 남기지 않게."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"extraction_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )

# 기고자는 자기 작업 폴더를 통째로 압축해 올린다. 그래서 zip 안에는 문서와 함께
# OS·워드가 만든 파일이 들어온다 — macOS 의 AppleDouble 리소스 포크(`__MACOSX/`
# 와 평면으로 풀린 `._*`)와 워드의 소유자 파일(`~$*`). 이들은 문서가 아니면서
# 문서의 확장자를 그대로 달고 있어, 폴더를 훑어 문서를 고르는 파서의 목록에
# 문서인 척 섞인다. 신규 수집 경로는 이미 이 어휘를 알고 있었고 여기만 몰랐다.
# 어휘와 걷는 방법은 `scripts/common/common/os_residue.py` 한 집에 선언되어 있다 —
# 잔재를 판정하는 게이트가 읽는 바로 그 집이다.


def cleanup_os_metadata(target_dir):
    """방금 푼 트리에서 추출 잔재를 걷어낸다. 삭제한 항목 수를 돌려준다.

    중첩 zip 을 이어서 열기 **전에** 부른다 — `__MACOSX/` 안에도 `._x.zip` 이 들어
    있어, 걷어내지 않으면 잔재를 입력으로 삼아 한 겹 더 파고든다.
    """
    return os_residue.purge(target_dir)


def drop_failed_output(directory):
    """열지 못한 아카이브의 목적지를 부분 산출물째 치운다.

    빈 디렉토리든 0바이트 잔해든, 남겨 두면 실패한 자리가 처리된 자리와
    똑같이 생긴다 — 이름의 존재를 내용의 존재로 읽는 사용 코드에게 그 자리는
    영영 조용하다. 실패는 실패의 모습으로 남겨야 다시 찾아올 수 있다.

    이 지점에 닿았다는 것은 목적지가 방금 만들어졌거나 비어 있었다는 뜻이다
    (내용이 있었다면 위쪽에서 skipped 로 돌아갔다). 그러므로 통째로 지운다.
    """
    try:
        shutil.rmtree(directory, ignore_errors=True)
    except OSError:
        pass


def extract_with_7z(archive, dest):
    """zipfile 이 열지 못한 아카이브를 7z 로 연다.

    확장자는 포맷을 보증하지 않는다. 7z 이 없는 환경에서는 그냥 실패로 돌려
    호출부가 평소의 실패 경로를 타게 한다.
    """
    exe = shutil.which("7z") or shutil.which("7za")
    if exe is None:
        return False
    try:
        result = subprocess.run([exe, "x", "-y", f"-o{dest}", str(archive)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=600)
    except (OSError, subprocess.SubprocessError):
        return False
    # 종료코드 0 만 성공으로 본다. 7z 은 지원하지 않는 압축 방식을 만나면
    # 자리표만 한 0바이트 파일을 만들어 두고 오류로 끝낸다 — 산출물의 존재를
    # 성공의 증거로 삼으면 그 잔해가 정상 해제와 구별되지 않는다.
    return result.returncode == 0 and dest.is_dir() and any(dest.iterdir())


def extract_nested_archives(extract_dir, max_depth, current_depth):
    """해제된 트리 안의 zip 을 이어서 연다.

    확장자는 접어서 찾는다 — `rglob("*.zip")` 은 리터럴 비교라 `.ZIP` 으로
    배포된 첨부가 실패로 남지 않고 그냥 없는 것이 된다. 추출 잔재(`__MACOSX/`
    아래 · `._*`)는 zip 이름을 달고 있어도 열지 않는다 — 이미 풀려 있던 자리는
    잔재를 걷어낸 적이 없을 수 있다.
    """
    if current_depth >= max_depth:
        return True
    nested_zips = [
        p for p in extract_dir.rglob("*")
        if p.is_file() and p.suffix.lower() == ".zip"
        and os_residue.classify_path(p.relative_to(extract_dir)) is None
    ]
    ok = True
    for nested_zip in nested_zips:
        status, _, _ = extract_zip_recursive(nested_zip, max_depth, current_depth + 1)
        if status not in ("success", "skipped"):
            logging.error(f"✗ 중첩 추출 실패 ({status}): {nested_zip}")
            ok = False
    return ok


def failure_kind(zip_path):
    """못 연 원본의 머리 바이트 부류(`archive_head.sniff`). 읽지 못하면 `unreadable`."""
    try:
        return archive_head.sniff(zip_path)
    except OSError:
        return "unreadable"


def write_failures(failures):
    """실패한 원본 zip 을 `상태 · 머리 부류 · 경로` 로 로그 폴더에 적는다. 없으면 쓰지 않는다.

    `download_failed` 줄이 재수집 목록이다. 경로는 저장소 루트 기준 상대 경로로 적는다.
    """
    if not failures:
        return None
    out = LOG_DIR / f"failures_{datetime.now().strftime('%Y%m%d_%H%M%S')}.tsv"
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("status\tkind\tpath\n")
        for path, status, kind in sorted(failures, key=lambda t: str(t[0])):
            fh.write(f"{status}\t{kind}\t{Path(path).relative_to(WORKSPACE_ROOT)}\n")
    return out


def extract_zip_recursive(zip_path, max_depth=10, current_depth=0):
    """
    Extract a ZIP file and recursively extract any ZIP files inside it

    Args:
        zip_path: Path to ZIP file
        max_depth: Maximum recursion depth (prevent infinite loops)
        current_depth: Current recursion depth

    Returns:
        Tuple of (status, filename, depth)
    """
    # Only calculate relative path for top-level ZIPs (from SOURCE_DIR)
    # Nested ZIPs are already in EXTRACT_DIR, extract in-place
    if current_depth == 0:
        # Top-level ZIP: extract to EXTRACT_DIR with same structure
        relative_path = zip_path.relative_to(SOURCE_DIR)
        extract_dir = EXTRACT_DIR / relative_path.parent / zip_path.stem
    else:
        # Nested ZIP: extract in current location (already in EXTRACT_DIR)
        extract_dir = zip_path.parent / zip_path.stem

    if extract_dir.exists() and not extract_dir.is_dir():
        logging.error(f"✗ 목적지가 파일이라 풀 수 없음: {extract_dir}")
        return ('error', zip_path.name, current_depth)

    # Skip if already extracted (resume capability)
    # 건너뛰는 것은 이 zip 을 다시 푸는 일뿐이다. 안쪽 zip 은 이미 풀린 자리에서도
    # 다시 본다 — 바깥만 풀고 안쪽을 남긴 앞선 해제가 있으면, 여기서 바로 돌아갈 때
    # 그 안쪽 zip 은 어떤 재실행으로도 풀리지 않는다. TDoc 폴더에 제 번호 zip 하나만
    # 든 자리는 그 zip 이 풀려야 문서가 생긴다.
    if extract_dir.exists() and any(extract_dir.iterdir()):
        if not extract_nested_archives(extract_dir, max_depth, current_depth):
            return ('nested_error', zip_path.name, current_depth)
        return ('skipped', zip_path.name, current_depth)

    try:
        extract_dir.mkdir(parents=True, exist_ok=True)

        # Extract the ZIP file
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_names.extractall(zip_ref, extract_dir)

        cleanup_os_metadata(extract_dir)
        if not extract_nested_archives(extract_dir, max_depth, current_depth):
            return ('nested_error', zip_path.name, current_depth)
        return ('success', zip_path.name, current_depth)

    except (zipfile.BadZipFile, NotImplementedError, zlib.error, EOFError):
        # 확장자가 `.zip` 이어도 내용이 zip 이라는 보증은 없다 — RAR 로 압축해
        # `.zip` 이름으로 올린 기고가 실제로 있다. zip 이어도 zipfile 이 못 푸는 것이
        # 깨졌다는 뜻은 아니다 — Deflate64(압축 방식 9)는 zipfile 이 모르는 방식이라
        # NotImplementedError 로 멈춘다. 온전한 zip 한 벌 뒤에 더 길던 다른 판의 꼬리(중앙
        # 목록과 끝 기록)가 남은 zip 은 zipfile 이 파일 끝의 끝 기록을 따라 그 꼬리의 중앙
        # 목록을 읽어 CRC 오류로 멈추지만, 7z 은 앞의 온전한 한 벌을 CRC 까지 맞게 푼다.
        # 열 수 있으면 열고, 못 열면 만들어 두기만 한 목적지를 부분 산출물째 치운다.
        # 이 저장소의 p7zip 은 RAR 압축 해제 코덱이 빠진 배포판이라 RAR 를 목록까지만 읽고 풀지 못한다. 그래서 libarchive 로 한 번 더 연다.
        # 7z 로 풀기 전에 zipfile 이 멈추기 전까지 쓴 항목을 지운다 — 두 도구가 이름
        # 인코딩을 다르게 읽으면 같은 항목이 두 이름으로 겹쳐 남는다.
        drop_failed_output(extract_dir)
        if extract_with_7z(zip_path, extract_dir) or rar_archive.extract(zip_path, extract_dir):
            cleanup_os_metadata(extract_dir)
            if not extract_nested_archives(extract_dir, max_depth, current_depth):
                return ('nested_error', zip_path.name, current_depth)
            return ('success', zip_path.name, current_depth)
        drop_failed_output(extract_dir)
        # 서버에서 받은 원본(깊이 0)이 웹 응답이면 깨진 아카이브가 아니라 받지 못한 것이다.
        # 아카이브 안에서 나온 zip 은 서버 응답일 수 없으므로 이 갈래를 타지 않는다.
        kind = failure_kind(zip_path)
        if current_depth == 0 and kind == "markup":
            logging.error(f"✗ 다운로드 실패(웹 응답) — 재수집 대상: {zip_path}")
            return ('download_failed', zip_path.name, current_depth)
        logging.error(f"✗ Bad ZIP file ({kind}): {zip_path}")
        return ('bad_zip', zip_path.name, current_depth)
    except Exception as e:
        drop_failed_output(extract_dir)
        logging.error(f"✗ Error extracting {zip_path}: {e}")
        return ('error', zip_path.name, current_depth)

# 회의록 폴더(`Report/`)에서 풀지 않는 보관 폴더. `Archive/` 는 같은 회의의 옛 판본 묶음이라
# 풀지 않는다. 같은 이름이면 깊이와 상관없이 건너뛴다.
SKIP_REPORT_DIRS = {"archive"}


def report_files(target):
    """`{target}/Report/` 아래 파일을 하위 폴더까지 모은다. 보관 폴더(`Archive/`) 아래와 추출 잔재는 뺀다.

    하위 폴더 이름을 정해 두고 고르면(`History/` 만 보는 식) 다른 이름의 폴더에 놓인 판본이
    실패로 남지 않고 그냥 없는 것이 된다. 그래서 이름을 고르지 않고 내려가며 보관 폴더만 뺀다.
    """
    out = []
    for report in sorted(SOURCE_DIR.glob(f"{target}/Report")):
        if not report.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(report):
            dirnames[:] = sorted(d for d in dirnames if d.lower() not in SKIP_REPORT_DIRS)
            for name in sorted(filenames):
                path = Path(dirpath) / name
                if os_residue.classify_path(path.relative_to(report)) is None:
                    out.append(path)
    return out


def copy_report_file(path):
    """zip 이 아닌 회의록 파일을 derived 의 같은 상대 자리로 복사한다. 크기와 수정 시각이 같으면 건너뛴다."""
    dest = EXTRACT_DIR / path.relative_to(SOURCE_DIR)
    if dest.is_dir():
        logging.error(f"✗ 목적지가 폴더라 복사할 수 없음: {dest}")
        return 'error'
    st = path.stat()
    if dest.is_file():
        dt = dest.stat()
        if dt.st_size == st.st_size and int(dt.st_mtime) == int(st.st_mtime):
            return 'skipped'
    dest.parent.mkdir(parents=True, exist_ok=True)
    copy_file_atomic(path, dest)
    return 'copied'


def zips_under(pattern):
    """SOURCE_DIR 아래 `pattern` 에 걸리는 zip 을 확장자 대소문자와 무관하게 모은다.

    glob 의 `*.zip` 은 리터럴 비교라 `.ZIP`/`.Zip` 으로 배포된 문서를 통째로 지나친다.
    지나친 문서는 실패로 기록되지 않고 그냥 없는 것이 되므로, 확장자는 접어서 비교한다.
    """
    return [p for p in SOURCE_DIR.glob(pattern) if p.is_file() and p.suffix.lower() == ".zip"]

def main():
    setup_logging()
    parser = argparse.ArgumentParser(description='Extract RAN4 Meeting ZIP files')
    parser.add_argument('--workers', type=int, default=8, help='Number of parallel workers (default: 8)')
    parser.add_argument(
        '--meeting', action='append', default=None,
        help='이 회의 디렉토리만 대상으로 한다(반복 가능). 생략하면 전체 회의.')
    args = parser.parse_args()

    # 회의를 지정하지 않으면 전체를 훑는다. 지정하면 그 회의만 — 과거에 빠진
    # 한 회의를 되채울 때 전체 코퍼스를 다시 훑지 않기 위해서다.
    targets = args.meeting or ["TSGR4_*"]

    logging.info("="*60)
    logging.info("RAN4 Meetings Extraction")
    logging.info(f"Source: {SOURCE_DIR}")
    logging.info(f"Extract to: {EXTRACT_DIR}")
    logging.info(f"Workers: {args.workers}")
    logging.info("Mode: Full nested extraction (recursive)")
    logging.info("="*60)

    if not SOURCE_DIR.exists():
        logging.error(f"Source directory not found: {SOURCE_DIR}")
        return 1

    # 모으는 자리: `Docs/` 의 zip 과 `Report/` 아래(하위 폴더 포함, `Archive/` 제외)의 zip.
    # zip 은 원본과 같은 상대 자리에 제 이름 폴더로 풀고, `Report/` 의 zip 이 아닌 파일은 같은
    # 상대 자리로 복사한다 — phase-10 `02_extract_meeting.py` 와 같은 배치다.
    docs_zips = [z for t in targets for z in zips_under(f"{t}/Docs/*")]
    report_all = [p for t in targets for p in report_files(t)]
    report_zips = [p for p in report_all if p.suffix.lower() == ".zip"]
    report_other = [p for p in report_all if p.suffix.lower() != ".zip"]

    # 반복되거나 겹치는 회의 선택에서도 같은 경로는 한 번만 처리한다.
    all_zips = list(dict.fromkeys(docs_zips + report_zips))
    report_other = list(dict.fromkeys(report_other))

    if not all_zips and not report_other:
        logging.error("No ZIP files found")
        return 1

    logging.info("Found files:")
    logging.info(f"  - Docs zip:            {len(docs_zips):,}")
    logging.info(f"  - Report zip:          {len(report_zips):,}")
    logging.info(f"  - Report 기타 파일:    {len(report_other):,}")
    logging.info(f"  - Total zip:           {len(all_zips):,}")

    # Extract in parallel
    success_count = 0
    skip_count = 0
    fail_count = 0
    failures = []

    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(extract_zip_recursive, zip_file): zip_file for zip_file in all_zips}

        with tqdm(total=len(all_zips), desc="Extracting Meetings") as pbar:
            for future in as_completed(futures):
                status, filename, depth = future.result()
                if status == 'success':
                    success_count += 1
                elif status == 'skipped':
                    skip_count += 1
                else:
                    fail_count += 1
                    failures.append((futures[future], status, failure_kind(futures[future])))
                pbar.update(1)

    copied = {'copied': 0, 'skipped': 0, 'error': 0}
    for path in report_other:
        copied[copy_report_file(path)] += 1

    # Summary
    logging.info("="*60)
    logging.info("Extraction Summary")
    logging.info(f"Total: {len(all_zips):,}")
    logging.info(f"Success: {success_count:,}")
    logging.info(f"Skipped (already extracted): {skip_count:,}")
    logging.info(f"Failed: {fail_count:,}")
    recollect = sum(1 for _, status, _ in failures if status == 'download_failed')
    if recollect:
        logging.info(f"  - 다운로드 실패(웹 응답, 재수집 대상): {recollect:,}")
    failures_file = write_failures(failures)
    if failures_file is not None:
        logging.info(f"  - 실패 목록: {failures_file.relative_to(WORKSPACE_ROOT)}")
    logging.info(f"Report files copied: {copied['copied']:,}, unchanged: {copied['skipped']:,}, failed: {copied['error']:,}")
    if (len(all_zips) - skip_count) > 0:
        logging.info(f"Success Rate: {success_count/(len(all_zips)-skip_count)*100:.2f}%")
    logging.info("="*60)
    return 1 if copied['error'] or any(status in ('download_failed', 'nested_error', 'error')
                                      for _, status, _ in failures) else 0

if __name__ == "__main__":
    sys.exit(main())
