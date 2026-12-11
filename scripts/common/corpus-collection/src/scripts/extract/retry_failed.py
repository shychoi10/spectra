#!/usr/bin/env python3
"""retry_failed.py — 실패 ZIP의 7z 재추출과 완성 산출물 배치.

배경: 실패·시간 초과의 부분 산출물이 resume 완료 판정으로 남지 않게 한다.
Spec: scripts/common/corpus-collection/docs/cleanup-guide.md (재추출 도구).
Ontology: 없음. Cycle: 없음. LLM 호출: 없음.
- 로그에서 실패 파일 자동 파싱
- 7z fallback으로 Deflate64 및 인코딩 문제 해결
- 재추출 후 결과 리포트 생성
"""

import subprocess
import os
import shutil
import tempfile
import re
from pathlib import Path
import logging
from datetime import datetime

# 설정
WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
LOG_DIR = WORKSPACE_ROOT / "logs" / "extract"
RETRY_LOG_DIR = LOG_DIR / "retry"
RETRY_LOG = RETRY_LOG_DIR / f"retry_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

def setup_logging():
    RETRY_LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(RETRY_LOG),
            logging.StreamHandler()
        ]
    )

def check_7z_installed():
    """7z 설치 여부 확인"""
    try:
        subprocess.run(['7z'], capture_output=True, check=False)
        return True
    except FileNotFoundError:
        return False

def parse_failed_files(log_pattern):
    """로그에서 실패 파일 파싱"""
    failed_files = {
        "deflate64": [],
        "encoding_issue": [],
        "bad_zip": [],
        "macosx": []
    }

    for log_file in WORKSPACE_ROOT.glob(log_pattern):
        with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                if "ERROR" not in line:
                    continue

                # ZIP 파일 경로 추출 (루트 접두는 무엇이든 무시하고 data/ 이하만 취해 현재 루트 기준으로 재구성)
                match = re.search(r'/(data/data_(?:raw|processed|extracted)/[^:]+\.zip)', line)
                if not match:
                    continue

                filepath = WORKSPACE_ROOT / match.group(1)

                # 분류
                if "__MACOSX" in str(filepath):
                    failed_files["macosx"].append(filepath)
                elif "compression method is not supported" in line:
                    failed_files["deflate64"].append(filepath)
                elif "Bad ZIP" in line:
                    if filepath.exists() and filepath.stat().st_size > 1024:  # 1KB 이상
                        # 크기가 있는 Bad ZIP은 인코딩 문제일 가능성
                        failed_files["encoding_issue"].append(filepath)
                    else:
                        failed_files["bad_zip"].append(filepath)
                else:
                    failed_files["bad_zip"].append(filepath)

    # 중복 제거
    for key in failed_files:
        failed_files[key] = list(set(failed_files[key]))

    return failed_files

def get_extract_dir(zip_path, category):
    """ZIP 파일의 추출 디렉토리 계산"""
    if "data_raw" in str(zip_path):
        relative_path = zip_path.relative_to(WORKSPACE_ROOT / "data" / "data_raw")
        extract_dir = WORKSPACE_ROOT / "data" / "data_extracted" / relative_path.parent / zip_path.stem
    else:
        # 이미 data_extracted 안에 있는 nested ZIP
        extract_dir = zip_path.parent / zip_path.stem

    return extract_dir

def extract_with_7z(zip_path, extract_dir):
    """완성된 해제·병합 산출물만 배치하고 실패 시 기존 목적지를 보존한다."""
    work = None
    preserve_work = False
    try:
        if extract_dir.is_symlink() or (extract_dir.exists() and not extract_dir.is_dir()):
            raise ValueError('추출 목적지는 실제 디렉토리여야 합니다')
        extract_dir.parent.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(dir=extract_dir.parent, prefix=f'.{extract_dir.name}.retry-'))
        unpacked = work / 'unpacked'
        unpacked.mkdir()
        result = subprocess.run(
            ['7z', 'x', '-y', f'-o{unpacked}', str(zip_path)],
            capture_output=True,
            text=True,
            timeout=120
        )
        if result.returncode != 0:
            logging.error(f"✗ 7z failed: {zip_path.name} - {result.stderr[:200]}")
            return False
        members = list(unpacked.rglob('*'))
        if not any(p.is_file() for p in members):
            logging.error(f"✗ Empty extraction: {zip_path.name}")
            return False
        if any(p.is_symlink() for p in members):
            raise ValueError('추출된 심링크는 목적지에 병합하지 않습니다')

        merged = work / 'merged'
        if extract_dir.exists():
            shutil.copytree(extract_dir, merged, symlinks=True)
        else:
            merged.mkdir()
        # 기존 링크를 따라 외부 파일을 바꾸지 않도록 임시 병합 경로도 확인한다.
        for member in members:
            target = merged / member.relative_to(unpacked)
            if any(p.is_symlink() for p in (target, *target.parents) if p != work.parent):
                raise ValueError('병합 경로가 심링크를 가리킵니다')
        shutil.copytree(unpacked, merged, dirs_exist_ok=True, symlinks=True)
        previous = work / 'previous'
        had_destination = extract_dir.exists()
        try:
            if had_destination:
                os.replace(extract_dir, previous)
            os.replace(merged, extract_dir)
        except BaseException:
            # rename이 끝난 직후 중단되면 호출은 예외를 내도 경로는 이미 이동했다.
            # 완료 플래그 대신 실제 경로를 확인해 이전 디렉토리를 복원한다.
            try:
                if previous.exists():
                    if extract_dir.exists():
                        os.replace(extract_dir, merged)
                    os.replace(previous, extract_dir)
                elif not had_destination and extract_dir.exists() and not merged.exists():
                    os.replace(extract_dir, merged)
            except BaseException:
                # 복원 자체가 실패해도 기존 바이트는 삭제하지 않는다.
                preserve_work = True
                logging.error(f"✗ Restore existing destination from: {previous}")
                raise
            raise
        logging.info(f"✓ Extracted: {zip_path.name}")
        return True
    except subprocess.TimeoutExpired:
        logging.error(f"✗ Timeout: {zip_path.name}")
        return False
    except Exception as e:
        logging.error(f"✗ Error: {zip_path.name} - {e}")
        return False
    finally:
        if work is not None and not preserve_work:
            shutil.rmtree(work)

def main():
    setup_logging()
    logging.info("="*60)
    logging.info("실패 파일 재추출 시작")
    logging.info(f"로그 파일: {RETRY_LOG}")
    logging.info("="*60)

    # 1. 7z 설치 확인
    if not check_7z_installed():
        logging.error("7z가 설치되지 않았습니다.")
        logging.error("설치 명령: sudo apt-get install p7zip-full")
        return 1

    logging.info("✓ 7z 설치 확인 완료")

    # 2. 실패 파일 파싱
    logging.info("\n로그 파일에서 실패 파일 파싱 중...")
    failed_files = parse_failed_files("logs/extract/**/extraction_*.log")

    logging.info("\n파싱 결과:")
    logging.info(f"  Deflate64 압축: {len(failed_files['deflate64'])}개")
    logging.info(f"  인코딩 문제: {len(failed_files['encoding_issue'])}개")
    logging.info(f"  손상된 ZIP: {len(failed_files['bad_zip'])}개")
    logging.info(f"  __MACOSX: {len(failed_files['macosx'])}개 (무시)")

    # 3. 재추출
    results = {
        "deflate64": {"success": 0, "failed": 0, "total": len(failed_files['deflate64'])},
        "encoding_issue": {"success": 0, "failed": 0, "total": len(failed_files['encoding_issue'])}
    }

    # Deflate64 재추출
    if failed_files["deflate64"]:
        logging.info(f"\n{'='*60}")
        logging.info(f"Deflate64 압축 파일 재추출 ({len(failed_files['deflate64'])}개)")
        logging.info("="*60)

        for zip_path in failed_files["deflate64"]:
            if not zip_path.exists():
                logging.warning(f"⚠ 파일 없음: {zip_path}")
                results["deflate64"]["failed"] += 1
                continue

            # 카테고리 판단
            if "specs" in str(zip_path):
                category = "specs"
            elif "change-requests" in str(zip_path):
                category = "change-requests"
            elif "meetings" in str(zip_path):
                category = "meetings"
            else:
                category = "unknown"

            extract_dir = get_extract_dir(zip_path, category)

            if extract_with_7z(zip_path, extract_dir):
                results["deflate64"]["success"] += 1
            else:
                results["deflate64"]["failed"] += 1

    # 인코딩 문제 재추출
    if failed_files["encoding_issue"]:
        logging.info(f"\n{'='*60}")
        logging.info(f"인코딩 문제 파일 재추출 ({len(failed_files['encoding_issue'])}개)")
        logging.info("="*60)

        for zip_path in failed_files["encoding_issue"]:
            if not zip_path.exists():
                logging.warning(f"⚠ 파일 없음: {zip_path}")
                results["encoding_issue"]["failed"] += 1
                continue

            # 카테고리 판단
            if "specs" in str(zip_path):
                category = "specs"
            elif "change-requests" in str(zip_path):
                category = "change-requests"
            elif "meetings" in str(zip_path):
                category = "meetings"
            else:
                category = "unknown"

            extract_dir = get_extract_dir(zip_path, category)

            if extract_with_7z(zip_path, extract_dir):
                results["encoding_issue"]["success"] += 1
            else:
                results["encoding_issue"]["failed"] += 1

    # 4. 결과 리포트
    logging.info("\n" + "="*60)
    logging.info("재추출 결과")
    logging.info("="*60)

    total_attempted = results['deflate64']['total'] + results['encoding_issue']['total']
    total_success = results['deflate64']['success'] + results['encoding_issue']['success']
    total_failed = results['deflate64']['failed'] + results['encoding_issue']['failed']

    if results['deflate64']['total'] > 0:
        logging.info(f"Deflate64: {results['deflate64']['success']}/{results['deflate64']['total']} 성공 "
                    f"({results['deflate64']['success']/results['deflate64']['total']*100:.1f}%)")

    if results['encoding_issue']['total'] > 0:
        logging.info(f"인코딩 문제: {results['encoding_issue']['success']}/{results['encoding_issue']['total']} 성공 "
                    f"({results['encoding_issue']['success']/results['encoding_issue']['total']*100:.1f}%)")

    logging.info(f"\n전체: {total_success}/{total_attempted} 성공 ({total_success/max(total_attempted,1)*100:.1f}%)")

    # 5. 손상된 ZIP 통계
    if failed_files["bad_zip"]:
        logging.info(f"\n⚠ 재다운로드 필요 (손상된 ZIP): {len(failed_files['bad_zip'])}개")
        logging.info("   → 원본 URL 목록 생성 후 aria2c 재다운로드 필요")

    logging.info("="*60)
    return 1 if total_failed or failed_files["bad_zip"] else 0

if __name__ == "__main__":
    raise SystemExit(main())
