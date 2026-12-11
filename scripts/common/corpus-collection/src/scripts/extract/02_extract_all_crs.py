#!/usr/bin/env python3
"""Change Request ZIP on-demand 추출 드라이버.

사용:
  python3 02_extract_all_crs.py                    # WG 전체
  python3 02_extract_all_crs.py --wg RAN1 --workers 4
  python3 02_extract_all_crs.py --wg RAN2 --glob "Rel-17/wg_docs/*.zip"

출력: data/data_extracted/change-requests/{tsg_group}/{WG}/ (재생성 캐시)
"""
import argparse

from extract_common import ALL_WGS, extract_crs


def main():
    ap = argparse.ArgumentParser(description="CR ZIP on-demand 추출")
    ap.add_argument("--wg", nargs="+", default=ALL_WGS, choices=ALL_WGS,
                    help="대상 WG (기본: 전체)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--glob", default="Rel-*/*/*.zip",
                    help="ZIP 검색 패턴 (기본: wg_docs + TSG 전체)")
    args = ap.parse_args()
    if args.workers < 1:
        ap.error("workers는 양수여야 합니다")

    ok = True
    for wg in args.wg:
        ok = bool(extract_crs(wg, workers=args.workers, glob_pattern=args.glob)) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
