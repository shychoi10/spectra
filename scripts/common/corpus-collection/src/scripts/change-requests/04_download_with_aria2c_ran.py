#!/usr/bin/env python3
"""
aria2c를 사용한 CR TDoc 다운로드 - RAN 통합 (WG + TSG)
=======================================================

각 RAN WG의 aria2c_input_wg.txt 및 aria2c_input_tsg.txt를 순차 실행.
사용자 중단은 호출자에게 전달하며 다음 WG·문서 종류를 시작하지 않는다.

Usage:
    python3 src/scripts/change-requests/04_download_with_aria2c_ran.py
    python3 src/scripts/change-requests/04_download_with_aria2c_ran.py --wg RAN2
    python3 src/scripts/change-requests/04_download_with_aria2c_ran.py --kind wg
"""

import subprocess
import shutil
import argparse
from pathlib import Path
from datetime import datetime

TSG_OF = {
    "RAN1": "tsg_ran", "RAN2": "tsg_ran", "RAN3": "tsg_ran", "RAN4": "tsg_ran", "RAN5": "tsg_ran",
    "TSG_RAN": "plenary",
}


WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]
KINDS = ["wg", "tsg"]
BASE = Path(__file__).resolve().parents[3]


def check_aria2c():
    executable = shutil.which('aria2c')
    if executable:
        print(f"✓ aria2c found: {executable}")
        return True
    print("✗ aria2c not found! Install: sudo apt install -y aria2")
    return False


def count_files(input_file):
    if not Path(input_file).exists():
        return 0
    with open(input_file, 'r', encoding='utf-8') as f:
        return sum(1 for ln in f if ln.startswith('http'))


def download_wg_kind(wg, kind):
    print(f"\n{'=' * 80}")
    print(f"[{wg}/{kind.upper()}] TDoc Download")
    print(f"{'=' * 80}")

    input_file = BASE / f"logs/change-requests/{TSG_OF[wg]}/{wg}/aria2c_input_{kind}.txt"
    log_file = BASE / f"logs/change-requests/{TSG_OF[wg]}/{wg}/aria2c_download_{kind}.log"
    if not input_file.exists():
        print(f"  ✗ {input_file} missing — run 03 first")
        return False

    n = count_files(input_file)
    if n == 0:
        print("  ✓ Nothing to download")
        return True
    print(f"  Files: {n}")

    # 받을 폴더는 목록의 dir= 줄이 정한다. 릴리스를 따로 열거하지 않아 03 이 고른 범위와 어긋나지 않는다.
    for line in input_file.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("dir="):
            (BASE / line.strip()[len("dir="):]).mkdir(parents=True, exist_ok=True)

    cmd = [
        "aria2c",
        f"--input-file={input_file}",
        "--max-connection-per-server=16",
        "--split=5",
        "--max-concurrent-downloads=20",
        "--min-split-size=1M",
        "--continue=true",
        "--auto-file-renaming=false",
        "--allow-overwrite=true",
        "--max-tries=5",
        "--retry-wait=3",
        "--timeout=60",
        "--connect-timeout=30",
        "--console-log-level=warn",
        "--summary-interval=60",
        f"--log={log_file}",
        "--log-level=info",
    ]
    try:
        subprocess.run(cmd, check=True, cwd=BASE)
        print(f"  ✓ {wg}/{kind} completed")
        return True
    except subprocess.CalledProcessError as e:
        print(f"  ✗ aria2c exit={e.returncode} (some files may still have downloaded)")
        return False
    except OSError as e:
        print(f"  ✗ aria2c 실행 실패: {e}")
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--wg', type=str.upper, choices=WGS, help='특정 WG만', default=None)
    parser.add_argument('--kind', type=str.lower, choices=KINDS, help='wg | tsg (default: both)', default=None)
    args = parser.parse_args()

    print("=" * 80)
    print("RAN CR Downloader with aria2c (WG + TSG)")
    print("=" * 80)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)

    if not check_aria2c():
        return 1

    target_wgs = [args.wg.upper()] if args.wg else WGS
    target_kinds = [args.kind.lower()] if args.kind else KINDS

    results = {}
    for wg in target_wgs:
        for kind in target_kinds:
            results[(wg, kind)] = download_wg_kind(wg, kind)

    print(f"\n{'=' * 80}")
    print("Summary")
    print(f"{'=' * 80}")
    for (wg, kind), ok in results.items():
        print(f"  {wg}/{kind}: {'✓ ok' if ok else '✗ partial'}")
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
