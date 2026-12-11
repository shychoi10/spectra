#!/usr/bin/env python3
"""RAN1 CR TSG 다운로드 진입점. 파일 검사와 재시도는 공통 엔진에서 수행한다."""
from pathlib import Path
import subprocess
import sys
import tempfile

_ROOT = Path(__file__).resolve().parents[7]
_COMMON = _ROOT / "scripts/tsg/RAN/formal/common/phase-0"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))
sys.path.insert(0, str(_ROOT / "scripts/common/data-integrity"))
from source_slot import unshare_aria2c_targets
import cr_download as _download
from cr_download import (
    _RELEASE_DIR, archive_damage, check_aria2c, count_files_to_download,
    fetch_fresh, file_sha256, intact, pending_entries, pending_sources,
    pending_targets, settle_damaged,
)

WG = "RAN1"
SOURCE_BASE = Path("data/corpus/tsg/RAN/formal/change-requests/RAN1/source")
# 기존 WG 단계의 빈 목록 완료 판정은 유지한다. 누락 파일은 모든 WG에서 실패한다.
ALLOW_EMPTY_INPUT = False


def discover_releases():
    return _download.discover_releases(SOURCE_BASE)


def download_with_aria2c(input_file, log_file, desc):
    return _download.download_with_aria2c(
        input_file, log_file, desc, prepare_targets=unshare_aria2c_targets,
        allow_empty=ALLOW_EMPTY_INPUT,
    )


def main():
    return _download.run(
        WG, SOURCE_BASE, Path(f"logs/tsg/RAN/formal/{WG}/phase-0/change-requests"),
        check_aria2c=check_aria2c, discover_releases=discover_releases,
        download_with_aria2c=download_with_aria2c,
    )


if __name__ == "__main__":
    sys.exit(main())
