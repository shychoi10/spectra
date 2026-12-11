#!/usr/bin/env python3
"""Spec ZIP on-demand 추출 드라이버.

사용:
  python3 01_extract_all_specs.py                  # WG 전체
  python3 01_extract_all_specs.py --wg RAN2 RAN4   # 일부 WG만
  python3 01_extract_all_specs.py --wg RAN4 --glob "38.101-1/Rel-*/*.zip"

출력: data/data_extracted/specs/{tsg_group}/{WG}/ (재생성 캐시 — 용도 끝나면 삭제 가능)
"""
import argparse

from extract_common import ALL_WGS, extract_specs


def main():
    ap = argparse.ArgumentParser(description="Spec ZIP on-demand 추출")
    ap.add_argument("--wg", nargs="+", default=ALL_WGS, choices=ALL_WGS,
                    help="대상 WG (기본: 전체)")
    ap.add_argument("--glob", default="*/Rel-*/*.zip",
                    help="ZIP 검색 패턴 (기본: release-aware 레이아웃 전체)")
    args = ap.parse_args()

    ok = True
    for wg in args.wg:
        ok = bool(extract_specs(wg, glob_pattern=args.glob)) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
