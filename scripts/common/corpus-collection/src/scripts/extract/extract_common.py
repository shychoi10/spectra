#!/usr/bin/env python3
"""
ZIP 추출 공통 모듈

세 가지 추출 모드 지원:
  - specs: 단순 추출 (단일 스레드)
  - change-requests: 병렬 추출 + resume
  - meetings: 재귀 추출 + 병렬 + resume
"""

import zipfile
import logging
import os
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm
from nested_zip_verification import verify_extracted_zip


def _get_tsg_group(wg_name):
    """WG → TSG 그룹 매핑."""
    if wg_name in {'RAN1','RAN2','RAN3','RAN4','RAN5'}: return 'tsg_ran'
    if wg_name in {'TSG_RAN'}: return 'plenary'
    raise ValueError(f"Unknown WG: {wg_name}")

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]

ALL_WGS = ['RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5',
           'TSG_RAN']


def setup_logging(log_dir: Path, label: str):
    """로깅 설정."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"extraction_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    logging.basicConfig(
        force=True,
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )


def extract_checked(zf, dest, members=None):
    """모든 멤버의 목적지를 확인한 뒤 추출합니다."""
    selected = zf.infolist() if members is None else [zf.getinfo(n) for n in members]
    root = Path(dest).resolve()
    identities = set()
    for info in selected:
        name = info.filename
        parts = PurePosixPath(name).parts
        if (not parts or name.startswith('/') or '\\' in name or '..' in parts or ':' in parts[0]
                or parts in identities
                or not (root / name).resolve().is_relative_to(root)):
            raise ValueError('ZIP 멤버 경로가 안전하지 않거나 중복됩니다')
        identities.add(parts)
    for info in selected:
        zf.extract(info, dest)
    return len(selected)


def _extract_staged(zip_path, dest, extract_root, nested=None):
    """추출을 완성한 임시 디렉토리만 목적지로 옮깁니다."""
    if not dest.resolve().is_relative_to(extract_root.resolve()):
        raise ValueError('추출 목적지가 지정한 디렉토리 밖을 가리킵니다')
    dest.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(dir=dest.parent, prefix=f'.{dest.name}.extract-'))
    try:
        with zipfile.ZipFile(zip_path) as zf:
            extract_checked(zf, stage)
        if nested is not None:
            nested(stage)
        os.replace(stage, dest)
    finally:
        if stage.exists():
            shutil.rmtree(stage)


# ── Specs 추출 (단순) ────────────────────────────────────────

def _extract_zip_simple(zip_path: Path, source_dir: Path, extract_dir: Path):
    """단순 ZIP 추출 (specs용)."""
    try:
        relative_path = zip_path.relative_to(source_dir)
        dest = extract_dir / relative_path.parent
        if not dest.resolve().is_relative_to(extract_dir.resolve()):
            raise ValueError('추출 목적지가 지정한 디렉토리 밖을 가리킵니다')
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(zip_path, 'r') as zf:
            extract_checked(zf, dest)
        logging.info(f"✓ Extracted: {zip_path.name}")
        return True
    except zipfile.BadZipFile:
        logging.error(f"✗ Bad ZIP file: {zip_path}")
        return False
    except Exception as e:
        logging.error(f"✗ Error extracting {zip_path}: {e}")
        return False


def extract_specs(wg: str, glob_pattern: str = "*/Rel-*/*.zip"):
    """
    Spec ZIP 파일 추출.

    Args:
        wg: 워킹 그룹 이름 (예: "RAN2", "TSG_RAN")
        glob_pattern: ZIP 파일 검색 패턴 (기본: release-aware 레이아웃 {spec}/Rel-NN/*.zip)
    """
    source_dir = WORKSPACE_ROOT / "data" / "data_raw" / "specs" / _get_tsg_group(wg) / wg
    extract_dir = WORKSPACE_ROOT / "data" / "data_extracted" / "specs" / _get_tsg_group(wg) / wg
    log_dir = WORKSPACE_ROOT / "logs" / "extract" / "specs" / _get_tsg_group(wg) / wg

    setup_logging(log_dir, f"{wg} Specs")

    logging.info("=" * 60)
    logging.info(f"{wg} Specifications Extraction")
    logging.info(f"Source: {source_dir}")
    logging.info(f"Extract to: {extract_dir}")
    logging.info("=" * 60)

    if not source_dir.exists():
        logging.error(f"Source directory not found: {source_dir}")
        return False

    zip_files = sorted(source_dir.glob(glob_pattern))
    if not zip_files:
        logging.warning("No ZIP files found")
        return False

    logging.info(f"Found {len(zip_files)} ZIP files")

    success = sum(1 for z in zip_files if _extract_zip_simple(z, source_dir, extract_dir))
    fail = len(zip_files) - success

    logging.info("=" * 60)
    logging.info(f"Total: {len(zip_files)} | Success: {success} | Failed: {fail}")
    logging.info(f"Success Rate: {success / len(zip_files) * 100:.2f}%")
    logging.info("=" * 60)
    return fail == 0


# ── Change-Requests 추출 (병렬 + resume) ─────────────────────

def _extract_zip_flat(zip_path: Path, source_dir: Path, extract_dir: Path):
    """ZIP 추출 + resume (change-requests용)."""
    relative_path = zip_path.relative_to(source_dir)
    dest = extract_dir / relative_path.parent / zip_path.stem

    try:
        if not dest.resolve().is_relative_to(extract_dir.resolve()):
            raise ValueError('추출 목적지가 지정한 디렉토리 밖을 가리킵니다')
        if dest.exists() and any(dest.iterdir()):
            verified, reason = verify_extracted_zip(zip_path, extracted_root=dest)
            if verified:
                return 'skipped'
            raise ValueError(f'기존 추출 캐시를 보존합니다. 별도 재생성 필요: {reason}')
        _extract_staged(zip_path, dest, extract_dir)
        return 'success'
    except zipfile.BadZipFile:
        logging.error(f"✗ Bad ZIP file: {zip_path}")
        return 'bad_zip'
    except Exception as e:
        logging.error(f"✗ Error extracting {zip_path}: {e}")
        return 'error'


def extract_crs(wg: str, workers: int = 8, glob_pattern: str = "Rel-*/*/*.zip"):
    """
    Change Request ZIP 파일 병렬 추출.

    Args:
        wg: 워킹 그룹 이름 (예: "RAN2")
        workers: 병렬 워커 수
        glob_pattern: ZIP 파일 검색 패턴
    """
    source_dir = WORKSPACE_ROOT / "data" / "data_raw" / "change-requests" / _get_tsg_group(wg) / wg
    extract_dir = WORKSPACE_ROOT / "data" / "data_extracted" / "change-requests" / _get_tsg_group(wg) / wg
    log_dir = WORKSPACE_ROOT / "logs" / "extract" / "change-requests" / _get_tsg_group(wg) / wg

    setup_logging(log_dir, f"{wg} CRs")

    logging.info("=" * 60)
    logging.info(f"{wg} Change Requests Extraction")
    logging.info(f"Source: {source_dir}")
    logging.info(f"Extract to: {extract_dir}")
    logging.info(f"Workers: {workers}")
    logging.info("=" * 60)

    if not source_dir.exists():
        logging.error(f"Source directory not found: {source_dir}")
        return False

    zip_files = sorted(source_dir.glob(glob_pattern))
    if not zip_files:
        logging.warning("No ZIP files found")
        return False

    logging.info(f"Found {len(zip_files)} ZIP files")

    success = skip = fail = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_extract_zip_flat, z, source_dir, extract_dir): z for z in zip_files}
        with tqdm(total=len(zip_files), desc="Extracting CRs") as pbar:
            for future in as_completed(futures):
                status = future.result()
                if status == 'success':
                    success += 1
                elif status == 'skipped':
                    skip += 1
                else:
                    fail += 1
                pbar.update(1)

    logging.info("=" * 60)
    logging.info(f"Total: {len(zip_files)} | Success: {success} | Skipped: {skip} | Failed: {fail}")
    if (len(zip_files) - skip) > 0:
        logging.info(f"Success Rate: {success / (len(zip_files) - skip) * 100:.2f}%")
    logging.info("=" * 60)
    return fail == 0


# ── Meetings 추출 (재귀 + 병렬 + resume) ─────────────────────

def _extract_zip_recursive(zip_path, source_dir, extract_dir, max_depth=10, current_depth=0):
    """재귀 ZIP 추출 (meetings용)."""
    if current_depth == 0:
        relative_path = zip_path.relative_to(source_dir)
        dest = extract_dir / relative_path.parent / zip_path.stem
    else:
        dest = zip_path.parent / zip_path.stem

    try:
        if not dest.resolve().is_relative_to(extract_dir.resolve()):
            raise ValueError('추출 목적지가 지정한 디렉토리 밖을 가리킵니다')
        def extract_nested(stage):
            nested_zips = list(stage.rglob("*.zip"))
            if nested_zips and current_depth >= max_depth:
                raise ValueError('최대 깊이에 도달하여 중첩 ZIP 추출이 남아 있습니다')
            for nested_zip in nested_zips:
                status, _, _ = _extract_zip_recursive(
                    nested_zip, source_dir, extract_dir, max_depth, current_depth + 1)
                if status not in ('success', 'skipped'):
                    raise RuntimeError(f'중첩 ZIP 추출 실패: {nested_zip.name}')

        if dest.exists() and any(dest.iterdir()):
            verified, reason = verify_extracted_zip(zip_path, extracted_root=dest)
            if not verified:
                raise ValueError(f'기존 추출 캐시를 보존합니다. 별도 재생성 필요: {reason}')
            extract_nested(dest)
            return ('skipped', zip_path.name, current_depth)

        _extract_staged(zip_path, dest, extract_dir, extract_nested)

        return ('success', zip_path.name, current_depth)
    except zipfile.BadZipFile:
        logging.error(f"✗ Bad ZIP file: {zip_path}")
        return ('bad_zip', zip_path.name, current_depth)
    except Exception as e:
        logging.error(f"✗ Error extracting {zip_path}: {e}")
        return ('error', zip_path.name, current_depth)


def extract_meetings(wg: str, dir_glob: str = "*", workers: int = 8,
                     folders=("Docs", "Report"),
                     extra_folders=None):
    """
    Meeting ZIP 파일 재귀 병렬 추출.

    Args:
        wg: 워킹 그룹 이름 (예: "RAN2")
        dir_glob: 회의 디렉토리 glob (기본 "*" = 전체, 예: "TSGR2_*")
        workers: 병렬 워커 수
        folders: 검색할 하위 폴더 목록
        extra_folders: 추가 검색 폴더 (예: 오타 변형 "Histroy")
    """
    source_dir = WORKSPACE_ROOT / "data" / "data_raw" / "meetings" / _get_tsg_group(wg) / wg
    extract_dir = WORKSPACE_ROOT / "data" / "data_extracted" / "meetings" / _get_tsg_group(wg) / wg
    log_dir = WORKSPACE_ROOT / "logs" / "extract" / "meetings" / _get_tsg_group(wg) / wg

    setup_logging(log_dir, f"{wg} Meetings")

    logging.info("=" * 60)
    logging.info(f"{wg} Meetings Extraction")
    logging.info(f"Source: {source_dir}")
    logging.info(f"Extract to: {extract_dir}")
    logging.info(f"Workers: {workers}")
    logging.info("Mode: Full nested extraction (recursive)")
    logging.info("=" * 60)

    if not source_dir.exists():
        logging.error(f"Source directory not found: {source_dir}")
        return False

    all_zips = []
    zip_counts = {}

    # 기본 폴더들
    for folder in folders:
        pattern = f"{dir_glob}/{folder}/*.zip"
        zips = list(source_dir.glob(pattern))
        # Report/History 도 포함
        history_pattern = f"{dir_glob}/{folder}/History/*.zip"
        history_zips = list(source_dir.glob(history_pattern))
        zip_counts[folder] = len(zips)
        if history_zips:
            zip_counts[f"{folder}/History"] = len(history_zips)
        all_zips.extend(zips + history_zips)

    # 추가 폴더 (오타 변형 등)
    if extra_folders:
        for folder in extra_folders:
            pattern = f"{dir_glob}/{folder}/*.zip"
            zips = list(source_dir.glob(pattern))
            if zips:
                zip_counts[f"{folder} (variant)"] = len(zips)
                all_zips.extend(zips)

    if not all_zips:
        logging.warning("No ZIP files found")
        return False

    for name, count in zip_counts.items():
        logging.info(f"  - {name}: {count:,}")
    logging.info(f"  - Total: {len(all_zips):,}")

    success = skip = fail = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_extract_zip_recursive, z, source_dir, extract_dir): z for z in all_zips}
        with tqdm(total=len(all_zips), desc="Extracting Meetings") as pbar:
            for future in as_completed(futures):
                status, _, _ = future.result()
                if status == 'success':
                    success += 1
                elif status == 'skipped':
                    skip += 1
                else:
                    fail += 1
                pbar.update(1)

    logging.info("=" * 60)
    logging.info(f"Total: {len(all_zips):,} | Success: {success:,} | Skipped: {skip:,} | Failed: {fail:,}")
    if (len(all_zips) - skip) > 0:
        logging.info(f"Success Rate: {success / (len(all_zips) - skip) * 100:.2f}%")
    logging.info("=" * 60)
    return fail == 0
