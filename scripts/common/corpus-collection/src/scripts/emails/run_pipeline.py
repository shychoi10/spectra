#!/usr/bin/env python3
"""
ETSI 메일 크롤링 전체 파이프라인 실행기

Usage:
    # RAN1 전체 파이프라인
    python3 src/scripts/emails/run_pipeline.py --wg RAN1

    # 특정 단계만 실행
    python3 src/scripts/emails/run_pipeline.py --wg RAN2 --step 2,3

    # 테스트: RAN1, 아카이브 1개, 메시지 1개
    python3 src/scripts/emails/run_pipeline.py --wg RAN1 --test

    # 실패 재시도
    python3 src/scripts/emails/run_pipeline.py --wg RAN2 --step 3 --retry-failed
"""

import argparse
import subprocess
import sys
import time
from common import WG_LIST_NAMES
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).parent

STEPS = {
    1: ("01_crawl_archives.py",     "아카이브 목록 수집"),
    2: ("02_crawl_messages.py",     "메시지 인덱스 수집"),
    3: ("03_crawl_message_detail.py", "메시지 상세 + 본문 수집"),
    4: ("04_verify.py",             "검증"),
}


def run_step(step_num, wg, extra_args=None):
    """단계 실행 및 소요 시간 측정"""
    script, label = STEPS[step_num]
    script_path = SCRIPTS_DIR / script
    cmd = [sys.executable, '-B', str(script_path), '--wg', wg]
    if extra_args:
        cmd += extra_args

    print(f"\n{'='*60}")
    print(f"Step {step_num}: {label} [{wg}]")
    print(f"  명령: {' '.join(cmd)}")
    print(f"{'='*60}")

    start = time.time()
    result = subprocess.run(cmd, cwd=str(WORKSPACE_ROOT))
    elapsed = time.time() - start

    mins, secs = divmod(int(elapsed), 60)
    status = "✓ 완료" if result.returncode == 0 else "✗ 실패"
    print(f"\n  {status} (소요: {mins}분 {secs}초)")
    return result.returncode == 0


def main():
    parser = argparse.ArgumentParser(description='ETSI 메일 크롤링 파이프라인')
    parser.add_argument('--wg', default='RAN1',
                        help='대상 WG (예: RAN1, RAN2, ALL)')
    parser.add_argument('--step', default='1,2,3,4',
                        help='실행할 단계 (예: 1,2,3,4 또는 2,3)')
    parser.add_argument('--test', action='store_true',
                        help='테스트 모드: 아카이브 1개, 메시지 1개만 처리')
    parser.add_argument('--start-archive', default=None,
                        help='Step 2 시작 아카이브 코드. 미지정 시 WG별 NR 기본값 사용')
    parser.add_argument('--retry-failed', action='store_true',
                        help='Step 3에서 실패 메시지 재시도')
    parser.add_argument('--workers2', type=int, default=10,
                        help='Step 2 workers (기본: 10)')
    parser.add_argument('--workers3', type=int, default=15,
                        help='Step 3 workers (기본: 15)')
    args = parser.parse_args()

    try:
        steps = [int(s.strip()) for s in args.step.split(',')]
    except ValueError:
        parser.error("step은 쉼표로 구분한 정수여야 합니다")
    invalid_steps = [s for s in steps if s not in STEPS]
    if invalid_steps:
        parser.error(f"잘못된 단계: {invalid_steps}")

    if args.wg.upper() == 'ALL':
        targets = list(WG_LIST_NAMES.keys())
    else:
        targets = [w.strip().upper() for w in args.wg.split(',')]

    invalid_wgs = [w for w in targets if w not in WG_LIST_NAMES]
    if invalid_wgs:
        parser.error(f"잘못된 WG: {invalid_wgs}")

    if args.workers2 < 1 or args.workers3 < 1:
        parser.error("workers는 양수여야 합니다")
    print(f"\n{'='*60}")
    print("ETSI 메일 크롤링 파이프라인")
    print(f"  대상 WG : {targets}")
    print(f"  실행 단계: {steps}")
    print(f"  테스트 모드: {args.test}")
    print(f"{'='*60}")

    total_start = time.time()
    all_ok = True

    for wg in targets:
        print(f"\n\n{'#'*60}")
        print(f"# WG: {wg}")
        print(f"{'#'*60}")

        for step in steps:
            extra = []

            if step == 1 and args.test:
                pass  # 1단계는 항상 전체 (빠름)

            if step == 2:
                extra += ['--workers', str(args.workers2)]
                if args.test:
                    extra += ['--limit', '1']
                if args.start_archive:
                    extra += ['--start-archive', args.start_archive]

            if step == 3:
                extra += ['--workers', str(args.workers3)]
                if args.test:
                    extra += ['--limit', '1']
                if args.retry_failed:
                    extra += ['--retry-failed']

            ok = run_step(step, wg, extra)
            if not ok:
                print(f"\n✗ Step {step} [{wg}] 실패. 파이프라인 중단.")
                all_ok = False
                break

    total_elapsed = time.time() - total_start
    mins, secs = divmod(int(total_elapsed), 60)
    hours, mins = divmod(mins, 60)

    print(f"\n{'='*60}")
    if all_ok:
        print(f"✓ 파이프라인 완료 (총 소요: {hours}시간 {mins}분 {secs}초)")
    else:
        print(f"✗ 파이프라인 일부 실패 (총 소요: {hours}시간 {mins}분 {secs}초)")
    print(f"{'='*60}")
    return 0 if all_ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
