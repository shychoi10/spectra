#!/usr/bin/env python3
"""전 카테고리 on-demand 추출 일괄 실행 (specs → CR → meetings).

사용:
  python3 run_all.py                # WG 전체 × 3개 카테고리
  python3 run_all.py --wg RAN2 RAN4 # 일부 WG만
"""
import argparse

from extract_common import ALL_WGS, extract_specs, extract_crs, extract_meetings


def main():
    ap = argparse.ArgumentParser(description="전 카테고리 on-demand 추출")
    ap.add_argument("--wg", nargs="+", default=ALL_WGS, choices=ALL_WGS)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    if args.workers < 1:
        ap.error("workers는 양수여야 합니다")

    ok = True
    for wg in args.wg:
        ok = bool(extract_specs(wg)) and ok
        ok = bool(extract_crs(wg, workers=args.workers)) and ok
        ok = bool(extract_meetings(wg, workers=args.workers)) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
