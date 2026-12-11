#!/usr/bin/env python3
"""
누락 CR aria2c 다운로드 (03b가 생성한 aria2c_input_missing_{wg,tsg}.txt 사용)
사용자 중단은 호출자에게 전달하며 다음 WG·문서 종류를 시작하지 않는다.

Usage:
    python3 src/scripts/change-requests/04b_download_missing.py
    python3 src/scripts/change-requests/04b_download_missing.py --wg RAN1
"""
import subprocess, argparse, sys
from pathlib import Path
from datetime import datetime

TSG_OF = {
    "RAN1": "tsg_ran", "RAN2": "tsg_ran", "RAN3": "tsg_ran", "RAN4": "tsg_ran", "RAN5": "tsg_ran",
}
ALL_WGS = list(TSG_OF.keys())
BASE = Path(__file__).resolve().parents[3]


def download_one(wg, kind):
    in_path = BASE / f'logs/change-requests/{TSG_OF[wg]}/{wg}/aria2c_input_missing_{kind}.txt'
    log_path = BASE / f'logs/change-requests/{TSG_OF[wg]}/{wg}/aria2c_missing_{kind}.log'
    if not in_path.exists():
        return ('skip', 0)
    with in_path.open(encoding='utf-8') as f:
        n = sum(1 for ln in f if ln.startswith('http'))
    if n == 0:
        return ('empty', 0)
    print(f"\n[{wg}/{kind}] {n} files to download")
    cmd = [
        'aria2c', f'--input-file={in_path}',
        '--max-connection-per-server=16', '--split=5',
        '--max-concurrent-downloads=20', '--min-split-size=1M',
        '--continue=true', '--auto-file-renaming=false', '--allow-overwrite=true',
        '--max-tries=5', '--retry-wait=3', '--timeout=60', '--connect-timeout=30',
        '--console-log-level=warn', '--summary-interval=60',
        f'--log={log_path}', '--log-level=info',
    ]
    try:
        subprocess.run(cmd, check=True, cwd=BASE)
        return ('ok', n)
    except subprocess.CalledProcessError as e:
        return (f'partial(exit={e.returncode})', n)
    except OSError as e:
        return (f'failed({e})', n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--wg', help='특정 WG만 (콤마 구분 복수 지정 가능, 예: RAN1,RAN4)')
    args = ap.parse_args()
    print('='*80)
    print(f"Missing CR Downloader  ({datetime.now()})")
    print('='*80)
    targets = [w.strip().upper() for w in args.wg.split(',')] if args.wg else ALL_WGS
    if any(wg not in TSG_OF for wg in targets):
        ap.error('잘못된 WG 이름입니다')
    summary = []
    for wg in targets:
        for kind in ('wg','tsg'):
            status, n = download_one(wg, kind)
            print(f"  ↳ {wg}/{kind}: {status} ({n} entries)")
            summary.append((wg, kind, status, n))
    print()
    print("="*80)
    print("Summary")
    print("="*80)
    for wg, kind, status, n in summary:
        print(f"  {wg}/{kind}: {status} ({n})")
    return 0 if all(status in ('ok', 'skip', 'empty') for _, _, status, _ in summary) else 1

if __name__ == '__main__':
    sys.exit(main())
