#!/usr/bin/env python3
"""Meeting ZIP on-demand 추출 드라이버 (중첩 ZIP 재귀 처리).

사용:
  python3 03_extract_all_meetings.py                       # WG 전체
  python3 03_extract_all_meetings.py --wg RAN2 --dir-glob "TSGR2_97*"

출력: data/data_extracted/meetings/{tsg_group}/{WG}/ (재생성 캐시)
"""
import argparse

from extract_common import ALL_WGS, extract_meetings


def main():
    ap = argparse.ArgumentParser(description="Meeting ZIP on-demand 추출")
    ap.add_argument("--wg", nargs="+", default=ALL_WGS, choices=ALL_WGS,
                    help="대상 WG (기본: 전체)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--dir-glob", default="*",
                    help='회의 디렉토리 glob (기본 "*" = 전체)')
    args = ap.parse_args()
    if args.workers < 1:
        ap.error("workers는 양수여야 합니다")

    ok = True
    for wg in args.wg:
        ok = bool(extract_meetings(wg, dir_glob=args.dir_glob, workers=args.workers)) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
