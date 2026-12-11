#!/usr/bin/env python3
"""
Extract RAN1 Change Request ZIP files
- `source/<Release>/TSG/` 의 zip 을 전부 푼다(CR 목록 `metadata/cr_list.csv` 로 거르지 않는다)
- 안쪽 zip 까지 끝까지 푼다(zip 옆 제 이름 폴더, zip 은 남긴다)
- Parallel extraction with 8 workers
- Resume capability (skip already extracted, nested zips re-checked)
"""

import argparse
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from tqdm import tqdm

# Paths
WORKSPACE_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(WORKSPACE_ROOT / "scripts" / "common" / "common"))
import os_residue  # noqa: E402
import zip_names  # noqa: E402 — 플래그 없이 담긴 UTF-8 이름을 되찾아 푼다
import rar_archive  # noqa: E402 — 7z 가 풀지 못하는 RAR 를 libarchive 로 푼다
SOURCE_DIR = WORKSPACE_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / "RAN1" / "source"
EXTRACT_DIR = WORKSPACE_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "change-requests" / "RAN1" / "derived"
LOG_DIR = WORKSPACE_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-0" / "change-requests"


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


def pack_zips():
    """`source/<Release>/TSG/` 에 놓인 zip 전부.

    CR 목록(`metadata/cr_list.csv`)의 `tsg_tdoc` 칸으로 거르지 않는다. 목록은 포털에서 긁은
    시점에서 멈춰 그 뒤 회의의 묶음을 모르고, 총회에 바로 올라온 CR(파일 이름이 RP 번호뿐)도
    빠뜨린다. 그런 묶음도 원본 폴더에는 들어와 있고, 읽어 보면 이 WG 의 CR 을 담는다.
    phase-4 표지 파서와 phase-8 CR 청크는 derived 의 묶음 폴더를 그대로 모으므로, 여기서
    거르면 그 CR 은 KG 와 VDB 어디에도 남지 않는다. Release 폴더도 고르지 않는다.

    확장자는 접어서 고른다 — `.ZIP`/`.Zip` 배포본이 실제로 존재하고,
    glob 의 리터럴 비교는 그것들을 실패가 아니라 부재로 만든다.
    """
    return sorted(p for p in SOURCE_DIR.glob("Rel-*/TSG/*")
                  if p.is_file() and p.suffix.lower() == ".zip")


def drop_failed_output(directory):
    """열지 못한 아카이브의 목적지를 부분 산출물째 치운다.

    남겨 두면 실패한 자리가 처리된 자리와 똑같이 생겨, 다음 실행이 건너뛴다.
    이 지점에 닿았다는 것은 목적지가 방금 만들어졌거나 비어 있었다는 뜻이다
    (기존 내용이 있었다면 별도 임시 해제·대조 경로로 갔다). 그러므로 통째로 지운다.
    """
    shutil.rmtree(directory, ignore_errors=True)


def extract_with_7z(archive, dest):
    """zipfile 이 열지 못한 아카이브를 7z 로 연다. 7z 이 없으면 실패로 돌린다."""
    exe = shutil.which("7z") or shutil.which("7za")
    if exe is None:
        return False
    try:
        result = subprocess.run([exe, "x", "-y", "-p-", f"-o{dest}", "--", str(archive)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=600)
    except (OSError, subprocess.SubprocessError):
        return False
    # 종료코드 0 만 성공으로 본다. 7z 은 지원하지 않는 압축 방식을 만나면 0바이트 자리표를
    # 만들어 두고 오류로 끝낸다 — 산출물의 존재를 성공의 증거로 삼지 않는다.
    return result.returncode == 0 and dest.is_dir() and any(dest.iterdir())


def extract_nested_archives(extract_dir, max_depth, current_depth):
    """해제된 트리 안의 zip 을 이어서 연다. 실패한 안쪽 zip 의 결과 목록을 돌려준다.

    TSG 묶음 zip 은 CR 마다 WG 회의 TDoc zip 을 담고, 그 안에 다시 시험 허용치 분석 zip 을
    담기도 한다. 확장자는 접어서 찾고, 추출 잔재(`__MACOSX/` 아래 · `._*`)는 zip 이름을
    달고 있어도 열지 않는다.
    """
    if current_depth >= max_depth:
        return []
    failed = []
    nested_zips = sorted(
        p for p in extract_dir.rglob("*")
        if p.is_file() and p.suffix.lower() == ".zip"
        and os_residue.classify_path(p.relative_to(extract_dir)) is None
    )
    for nested_zip in nested_zips:
        failed.extend(r for r in extract_zip_recursive(nested_zip, max_depth, current_depth + 1)
                      if r[0] in ('bad_zip', 'error'))
    return failed


def same_bytes(left, right):
    """큰 문서를 메모리에 모으지 않고 기존 항목과 원본 해제 결과를 비교한다."""
    with left.open('rb') as a, right.open('rb') as b:
        while True:
            block = a.read(1 << 20)
            if block != b.read(1 << 20):
                return False
            if not block:
                return True


def resume_existing(zip_path, extract_dir, max_depth, current_depth):
    """원본을 임시 해제해 기존 항목을 먼저 대조하고, 없는 항목만 덮어쓰기 없이 보충한다."""
    try:
        with tempfile.TemporaryDirectory(prefix='.cr-resume-', dir=extract_dir.parent) as temporary:
            staged = Path(temporary) / 'content'
            results = extract_zip_recursive(zip_path, max_depth=0, dest=staged)
            if results[0][0] != 'success':
                return results
            paths = sorted(staged.rglob('*'))
            # 모든 충돌을 먼저 확인한다. 사용자 추가 파일과 기존 파생물은 그대로 둔다.
            for source in paths:
                target = extract_dir / source.relative_to(staged)
                if source.is_symlink() or target.is_symlink() or target.exists() and (
                        source.is_dir() != target.is_dir() or
                        source.is_file() and not same_bytes(source, target)):
                    raise ValueError(f'기존 추출 항목이 원본과 다름: {target}')
            added = False
            for source in paths:
                target = extract_dir / source.relative_to(staged)
                if source.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                elif not target.exists():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        os.link(source, target)
                        added = True
                    except FileExistsError:
                        if target.is_symlink() or not target.is_file() or not same_bytes(source, target):
                            raise ValueError(f'추출 보충 중 목적지 충돌: {target}')
        return [('success' if added else 'skipped', zip_path)] + extract_nested_archives(
            extract_dir, max_depth, current_depth)
    except Exception as exc:
        logging.error(f'✗ 기존 추출 결과 대조·보충 실패: {zip_path}: {exc}')
        return [('error', zip_path)]


def extract_zip_recursive(zip_path, max_depth=10, current_depth=0, dest=None):
    """zip 하나를 풀고 안쪽 zip 을 끝까지 푼다. [(상태, 경로)] — 이 zip 과 실패한 안쪽 zip.

    바깥 zip 은 `EXTRACT_DIR` 의 같은 상대 자리에 제 이름 폴더로 푼다. 안쪽 zip 은 zip 옆에
    제 이름 폴더로 풀고 zip 은 남긴다 — 회의 추출기(`extract_meetings.py`)와 같은 배치다.
    zip 을 지우고 안쪽 항목을 바깥 폴더에 평평하게 쏟으면, 변환 단계가 문서가 원본 zip 에
    담겨 온 것인지 제 변환본인지를 가리지 못해, 담겨 온 `.docx` 를 옆 `.doc` 의 변환본으로
    덮어쓴다. 같은 이름의 항목을 담은 두 안쪽 zip 도 한 자리에서 서로 덮는다.
    """
    if current_depth == 0:
        extract_dir = dest if dest is not None else EXTRACT_DIR / zip_path.relative_to(SOURCE_DIR).parent / zip_path.stem
    else:
        extract_dir = zip_path.parent / zip_path.stem

    if extract_dir.is_symlink() or extract_dir.exists() and not extract_dir.is_dir():
        logging.error(f"✗ 목적지가 일반 디렉터리가 아니라 풀 수 없음: {extract_dir}")
        return [('error', zip_path)]

    # 디렉터리가 비어 있지 않아도 부분 해제일 수 있다. 원본과 대조하고 부족한 항목을 보충한 뒤
    # 안쪽 zip 도 다시 확인한다. 기존 항목이 다르면 원본과 사용자 파일을 보존하며 실패한다.
    if extract_dir.exists() and any(extract_dir.iterdir()):
        return resume_existing(zip_path, extract_dir, max_depth, current_depth)

    try:
        extract_dir.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_names.extractall(zip_ref, extract_dir)
        os_residue.purge(extract_dir)
        return [('success', zip_path)] + extract_nested_archives(extract_dir, max_depth, current_depth)

    except (zipfile.BadZipFile, NotImplementedError, zlib.error, EOFError):
        # zip 이어도 zipfile 이 못 푸는 것이 깨졌다는 뜻은 아니다 — Deflate64(압축 방식 9)는
        # NotImplementedError 로 멈추고, 온전한 zip 한 벌 뒤에 다른 판의 꼬리가 남은 zip 은
        # CRC 오류로 멈추지만 7z 은 둘 다 온전히 푼다. 7z 로 풀기 전에 zipfile 이 쓴 항목을
        # 지운다 — 두 도구가 이름 인코딩을 다르게 읽으면 같은 항목이 두 이름으로 겹쳐 남는다.
        # 이 저장소의 p7zip 은 RAR 압축 해제 코덱이 빠진 배포판이라 RAR 를 목록까지만 읽고 풀지 못한다. 그래서 libarchive 로 한 번 더 연다.
        drop_failed_output(extract_dir)
        if extract_with_7z(zip_path, extract_dir) or rar_archive.extract(zip_path, extract_dir):
            os_residue.purge(extract_dir)
            return [('success', zip_path)] + extract_nested_archives(extract_dir, max_depth, current_depth)
        drop_failed_output(extract_dir)
        logging.error(f"✗ Bad ZIP file: {zip_path}")
        return [('bad_zip', zip_path)]
    except Exception as e:
        drop_failed_output(extract_dir)
        logging.error(f"✗ Error extracting {zip_path}: {e}")
        return [('error', zip_path)]


def main():
    parser = argparse.ArgumentParser(description='Extract RAN1 Change Request ZIP files')
    parser.add_argument('--workers', type=int, default=8, help='Number of parallel workers (default: 8)')
    parser.add_argument('--dest', type=Path, default=None,
                        help='derived 대신 이 폴더 아래에 같은 배치로 푼다(빈 폴더에서 다시 만들어 견줄 때)')
    args = parser.parse_args()
    global EXTRACT_DIR
    if args.dest is not None:
        EXTRACT_DIR = args.dest.resolve()
    setup_logging()

    logging.info("="*60)
    logging.info("RAN1 Change Requests Extraction")
    logging.info(f"Source: {SOURCE_DIR}")
    logging.info(f"Extract to: {EXTRACT_DIR}")
    logging.info(f"Workers: {args.workers}")
    logging.info("="*60)

    if not SOURCE_DIR.exists():
        logging.error(f"Source directory not found: {SOURCE_DIR}")
        return 1

    zip_files = pack_zips()
    if not zip_files:
        logging.warning("No ZIP files found")
        return 1

    logging.info(f"TSG zip: {len(zip_files)}")

    counts = {'success': 0, 'skipped': 0, 'bad_zip': 0, 'error': 0}
    nested_failed = {}
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(extract_zip_recursive, zip_file): zip_file for zip_file in zip_files}
        with tqdm(total=len(zip_files), desc="Extracting CRs") as pbar:
            for future in as_completed(futures):
                results = future.result()
                counts[results[0][0]] += 1
                nested_failed.update((r[1], r[0]) for r in results[1:] if r[0] in ('bad_zip', 'error'))
                pbar.update(1)

    logging.info("="*60)
    logging.info("Extraction Summary")
    logging.info(f"Total: {len(zip_files)}")
    logging.info(f"Success: {counts['success']}")
    logging.info(f"Skipped (already extracted): {counts['skipped']}")
    logging.info(f"Failed: {counts['bad_zip'] + counts['error']}")
    logging.info(f"안쪽 zip 실패: {len(nested_failed)}")
    for path, status in sorted(nested_failed.items(), key=lambda r: str(r[0])):
        logging.info(f"  {status}: {path}")
    logging.info("="*60)
    return 1 if counts['bad_zip'] + counts['error'] or nested_failed else 0


if __name__ == "__main__":
    sys.exit(main())
