#!/usr/bin/env python3
"""audit_filename_versioning.py — Python 파일명의 버전 접미사를 검사한다.

Spec: docs/common/standards/versioning_standard.md
      docs/capability/answer/flywheel/lessons/patterns.yaml P-016
Cycle: 파일명 검사 후 등록된 예외와 보존 기록을 확인한다.
배경:
    파일명은 기능을 나타내고, 코드의 버전은 ``__version__``과 Git 이력으로
    추적한다. 같은 기능의 파일에 버전 접미사를 붙여 여러 사본을 유지하면
    사용할 파일과 import 경로가 모호해진다. 이 도구는 접미사와 등록 예외를 검사한다.

사용:
    python3 scripts/common/data-integrity/audit_filename_versioning.py
    python3 scripts/common/data-integrity/audit_filename_versioning.py --strict
    python3 scripts/common/data-integrity/audit_filename_versioning.py --json

검사 항목:
    F-01: scripts/ 하위 Python 파일명 끝의 ``_v[0-9]+`` 접미사 검출
    F-02: 버전 접미사와 다른 의미로 쓰이는 등록 예외 허용
    F-03: 빌드 캐시 제외. 기존 보존 기록에 경로·크기·SHA256이 등록된
          연구 원본은 원장 전체를 검증해 보존하고, 누락·변조는 실패로 보고한다.

LLM 호출: 0건. 파일명과 보존 기록을 검사한다.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import json
import re
import sys
from pathlib import Path

from frozen_sources import verify_frozen_sources

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

# F-01: 검출 패턴 — 파일명 끝부분에 _v<digit(s)> 가 있는 .py
#       예: retrieve_v3.py / generate_answer_v3.py / classify_procedures_v2.py
#       반드시 stem 끝에서만 매칭 (중간 _v3 가 의미 있는 경우 차단하지 않도록 보수적)
VERSION_SUFFIX_PATTERN = re.compile(r"_v\d+$")

# F-02: 의미 있는 예외 — 파일명의 v 가 버전이 아니라 의미 자체 (ontology version name 등)
#       프로젝트 루트 기준 상대 경로로 표기.
WHITELIST_RELATIVE: set[str] = set()

# F-03: 제외 경로 조각 — 빌드 캐시만. archive 폴더 convention 없음 (git history = archive).
EXCLUDE_PATH_PARTS: set[str] = {"__pycache__", ".ipynb_checkpoints"}


def is_excluded(path: Path) -> bool:
    """빌드 캐시 디렉토리 안 파일만 검사 제외."""
    return any(part in EXCLUDE_PATH_PARTS for part in path.parts)


def is_whitelisted(path: Path) -> bool:
    """의미 있는 예외 (whitelist) 여부."""
    rel = path.relative_to(PROJECT_ROOT).as_posix()
    return rel in WHITELIST_RELATIVE


def has_version_suffix(path: Path) -> bool:
    """파일 stem 끝에 ``_v<digit(s)>`` 패턴 존재 여부."""
    return bool(VERSION_SUFFIX_PATTERN.search(path.stem))


def scan() -> tuple[list[Path], list[Path]]:
    """scripts/ 전수 스캔.

    Returns:
        (violations, whitelisted_hits)
        violations: 정책 위반 (정정 필요)
        whitelisted_hits: whitelist 로 허용된 사례 (정보 표시)
    """
    violations: list[Path] = []
    whitelisted_hits: list[Path] = []

    if not SCRIPTS_DIR.is_dir():
        raise FileNotFoundError(f"scripts/ 검사 디렉토리가 없습니다: {SCRIPTS_DIR}")

    for py in sorted(SCRIPTS_DIR.rglob("*.py")):
        if is_excluded(py):
            continue
        if not has_version_suffix(py):
            continue
        if is_whitelisted(py):
            whitelisted_hits.append(py)
        else:
            violations.append(py)

    return violations, whitelisted_hits


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Python 파일명 versioning anti-pattern 검출 (F-01~F-03)."
    )
    ap.add_argument(
        "--strict",
        action="store_true",
        help="위반 1건 이상 시 exit 1 (run_all_integrity_checks 통합용)",
    )
    ap.add_argument(
        "--json",
        action="store_true",
        help="결과를 JSON 으로 출력",
    )
    args = ap.parse_args()

    scan_errors = []
    try:
        violations, whitelisted_hits = scan()
    except OSError as exc:
        violations, whitelisted_hits = [], []
        scan_errors.append(str(exc))
    preserved_sources, preservation_errors = verify_frozen_sources(PROJECT_ROOT)
    preserved_hits = [p for p in violations if p.relative_to(PROJECT_ROOT).as_posix() in preserved_sources]
    violations = [p for p in violations if p not in preserved_hits]

    if args.json:
        payload = {
            "version": __version__,
            "violations": [
                p.relative_to(PROJECT_ROOT).as_posix() for p in violations
            ],
            "whitelisted_hits": [
                p.relative_to(PROJECT_ROOT).as_posix() for p in whitelisted_hits
            ],
            "violation_count": len(violations),
            "whitelisted_count": len(whitelisted_hits),
            "preserved_sources_checked": len(preserved_sources),
            "preserved_hits": [p.relative_to(PROJECT_ROOT).as_posix() for p in preserved_hits],
            "preservation_errors": preservation_errors,
            "scan_errors": scan_errors,
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print("=" * 70)
        print(f"기존 보존 원장 검증: {len(preserved_sources)}개 소스 · 고정 파일명 {len(preserved_hits)}개")
        for error in preservation_errors:
            print(f"🔴 {error}")
        for error in scan_errors:
            print(f"🔴 {error}")
        print("audit_filename_versioning — F-01~F-03 검사")
        print("=" * 70)

        if whitelisted_hits:
            print(f"\n[INFO] whitelist (의미 있는 예외) {len(whitelisted_hits)}건:")
            for p in whitelisted_hits:
                print(f"  · {p.relative_to(PROJECT_ROOT).as_posix()}")

        if violations:
            print(f"\n🔴 정책 위반 {len(violations)}건 발견:")
            for p in violations:
                print(f"  ✗ {p.relative_to(PROJECT_ROOT).as_posix()}")
            print()
            print("정정 가이드 (docs/common/standards/versioning_standard.md):")
            print("  1. 파일명에서 `_v<N>` 접미사 제거 (`git mv`)")
            print("  2. 같은 commit 에서 모든 `from <old> import` 경로 정정")
            print(
                "  3. 파일 안 `__version__ = \"X.Y.Z\"` 변수 +"
                " docstring Changelog 섹션으로 버전 추적"
            )
            print("  4. 옛 파일은 `git rm` 으로 깔끔히 삭제 — git history 가 유일한 archive (별도 _archived/ 폴더 신설 금지)")
        elif not preservation_errors and not scan_errors:
            print(f"\n✅ 정책 위반 0건 (whitelist {len(whitelisted_hits)}건 제외).")
        else:
            print("\n🔴 검사 전제 확인 실패 — 검사 경로·보존 원장을 먼저 확인해야 한다.")

        print()
        print(f"총 위반 {len(violations)}건 / whitelist {len(whitelisted_hits)}건")

    if args.strict and (violations or preservation_errors or scan_errors):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
