#!/usr/bin/env python3
"""
data_extracted 아래의 중첩 ZIP을 각 ZIP과 같은 디렉터리에 추출한다.

ZIP 원본을 보존하고, 새로 나타난 ZIP이 없을 때까지 최대 20회 탐색한다.
기본 병렬 작업 수는 8개이며 __MACOSX 하위 멤버는 추출에서 제외한다.
"""

import os
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
import logging
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
import argparse
from extract_common import extract_checked

# Paths
WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
EXTRACT_DIR = WORKSPACE_ROOT / "data" / "data_extracted"
LOG_DIR = WORKSPACE_ROOT / "logs" / "extract"
# 추출 중인 임시 디렉토리의 이름 접두. 중단돼 남은 임시 디렉토리 속 ZIP 은 탐색에서 뺀다.
STAGE_PREFIX = ".nested-extract-"

def setup_logging():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"nested_zips_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )

def extract_zip_inplace(zip_path):
    """
    Extract a ZIP file in its own directory
    Returns: (status, zip_name, extracted_files_count)
    """
    try:
        # Extract to same directory as ZIP
        extract_dir = zip_path.parent

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            # Get file list
            members = zip_ref.namelist()

            # Filter out __MACOSX
            members = [m for m in members if not (
                len(PurePosixPath(m).parts) > 1 and PurePosixPath(m).parts[0] == '__MACOSX')]

            if not members:
                return ('empty', zip_path.name, 0)

            # 임시 디렉토리에 전부 풀린 뒤에만 제자리로 옮긴다. 바로 풀면 CRC 오류 등으로 중간에 멈췄을 때
            # 앞서 풀린 파일이 남아, 다음 단계가 불완전한 내용을 완전한 추출물로 읽는다.
            stage = Path(tempfile.mkdtemp(dir=extract_dir, prefix=STAGE_PREFIX))
            try:
                count = extract_checked(zip_ref, stage, members)
                # Check every final path before publishing any member. The temporary
                # extraction tree is safe, but an existing destination symlink may escape it.
                for source in stage.rglob('*'):
                    target = extract_dir / source.relative_to(stage)
                    for component in (target, *target.parents):
                        if component == extract_dir:
                            break
                        if component.is_symlink():
                            raise ValueError('추출 목적지에 심볼릭 링크가 있습니다')
                for root, dirs, files in os.walk(stage):
                    rel = Path(root).relative_to(stage)
                    (extract_dir / rel).mkdir(parents=True, exist_ok=True)
                    for name in files:
                        os.replace(Path(root) / name, extract_dir / rel / name)
            finally:
                shutil.rmtree(stage, ignore_errors=True)
            return ('success', zip_path.name, count)

    except zipfile.BadZipFile:
        logging.error(f"✗ Bad ZIP file: {zip_path}")
        return ('bad_zip', zip_path.name, 0)
    except Exception as e:
        logging.error(f"✗ Error extracting {zip_path}: {e}")
        return ('error', zip_path.name, 0)

def find_all_zips(base_dir):
    """Find all ZIP files recursively"""
    return sorted(z for z in base_dir.rglob("*.zip")
                  if not any(part.startswith(STAGE_PREFIX) for part in z.relative_to(base_dir).parts))

def main():
    setup_logging()
    parser = argparse.ArgumentParser(description='Extract all nested ZIP files recursively')
    parser.add_argument('--workers', type=int, default=8, help='Number of parallel workers (default: 8)')
    parser.add_argument('--dry-run', action='store_true', help='Show what would be extracted without doing it')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("workers는 양수여야 합니다")

    logging.info("="*60)
    logging.info("Nested ZIP Extraction (Recursive)")
    logging.info(f"Base directory: {EXTRACT_DIR}")
    logging.info(f"Workers: {args.workers}")
    logging.info(f"Dry run: {args.dry_run}")
    logging.info("="*60)

    if not EXTRACT_DIR.exists():
        logging.error(f"Directory not found: {EXTRACT_DIR}")
        return 1

    round_num = 1
    total_extracted = 0
    total_files = 0
    # 제자리 추출은 바깥 ZIP 을 지우지 않으므로 다음 라운드의 탐색에 같은 ZIP 이 다시 걸린다.
    # 한 번 시도한 ZIP 을 기억해 새로 드러난 ZIP 만 풀고, 새 ZIP 이 없으면 멈춘다.
    attempted = set()
    failed = []

    while True:
        logging.info(f"\n{'='*60}")
        logging.info(f"Round {round_num}: Searching for ZIP files...")
        logging.info(f"{'='*60}")

        zip_files = [z for z in find_all_zips(EXTRACT_DIR) if z not in attempted]

        if not zip_files:
            logging.info("새로 추출할 ZIP 파일이 없습니다")
            break

        logging.info(f"Found {len(zip_files)} ZIP files")

        if args.dry_run:
            logging.info("\n🔍 DRY RUN - Would extract:")
            for i, zf in enumerate(zip_files[:20], 1):
                rel_path = zf.relative_to(EXTRACT_DIR)
                logging.info(f"  {i}. {rel_path}")
            if len(zip_files) > 20:
                logging.info(f"  ... and {len(zip_files) - 20} more")
            return 0

        # Extract in parallel
        success_count = 0
        fail_count = 0
        files_extracted = 0

        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            futures = {executor.submit(extract_zip_inplace, zip_file): zip_file for zip_file in zip_files}
            attempted.update(zip_files)

            with tqdm(total=len(zip_files), desc=f"Round {round_num}") as pbar:
                for future in as_completed(futures):
                    status, filename, file_count = future.result()
                    if status == 'success':
                        success_count += 1
                        files_extracted += file_count
                    else:
                        fail_count += 1
                        failed.append(futures[future])
                    pbar.update(1)

        logging.info(f"\nRound {round_num} Complete:")
        logging.info(f"  ✅ Success: {success_count}")
        logging.info(f"  ❌ Failed: {fail_count}")
        logging.info(f"  📄 Files extracted: {files_extracted}")

        total_extracted += success_count
        total_files += files_extracted
        round_num += 1

        # Safety limit
        if round_num > 20:
            logging.warning("최대 20회에 도달하여 추출을 중단합니다")
            failed.extend(z for z in find_all_zips(EXTRACT_DIR) if z not in attempted)
            break

    logging.info(f"\n{'='*60}")
    logging.info("FINAL SUMMARY")
    logging.info(f"{'='*60}")
    logging.info(f"Total rounds: {round_num - 1}")
    logging.info(f"Total ZIPs extracted: {total_extracted}")
    logging.info(f"Total files extracted: {total_files}")

    # Final verification: 풀리지 않은 ZIP 만 남은 것으로 센다(풀린 ZIP 은 제자리에 그대로 있다).
    remaining_zips = sorted(failed)
    logging.info(f"\n✅ Failed ZIP files: {len(remaining_zips)}")

    if remaining_zips:
        logging.warning("일부 ZIP 파일의 추출을 완료하지 못했습니다:")
        for zf in remaining_zips[:10]:
            rel_path = zf.relative_to(EXTRACT_DIR)
            logging.warning(f"  - {rel_path}")
    else:
        logging.info("시도한 ZIP의 추출이 완료되었습니다")
    return 1 if remaining_zips else 0

if __name__ == "__main__":
    raise SystemExit(main())
