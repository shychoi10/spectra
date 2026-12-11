"""회의록 공통 인식기에 연결하는 WG별 진입점과 정책을 검사·갱신한다.

알고리즘 정본은 minutes_recognizer_common.py이며 이 도구는 WG명·draft 정책과
공개 함수 연결만 담은 진입점을 만든다. 기본 실행은 읽기 전용 검사다.
"""
import argparse
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
from atomic_io import write_text_atomic  # noqa: E402

REL = "phase-10/core/minutes_recognizer.py"
BASE = PROJECT_ROOT / "scripts/tsg/RAN/formal"

# RAN5는 발행본에도 draft 파일명을 사용하는 정책을 유지한다.
DRAFT_IS_A_STATE = {"RAN1": True, "RAN2": True, "RAN3": True, "RAN4": True, "RAN5": False}


def render(wg: str) -> str:
    """WG 정책과 공통 구현의 공개 API를 연결하는 작은 진입점을 반환한다."""
    draft = DRAFT_IS_A_STATE[wg]
    return f'''#!/usr/bin/env python3
"""{wg} 회의록 인식 진입점. 분류·선정은 공통 엔진, WG 정책은 이 파일에서 지정한다."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-10"))
from minutes_recognizer_common import (MinutesRecognizer, RANK_FINAL, RANK_PUBLISHED,
                                       RANK_DRAFT, COVERAGE_MIN, COVERAGE_BAND)

WG = "{wg}"
DRAFT_IS_A_STATE = {draft}
_recognizer = MinutesRecognizer(wg=WG, draft_is_a_state=DRAFT_IS_A_STATE)

is_report_dir = _recognizer.is_report_dir
is_archive_dir = _recognizer.is_archive_dir
archived = _recognizer.archived
find_report_dirs = _recognizer.find_report_dirs
is_known_non_minutes = _recognizer.is_known_non_minutes
classify = _recognizer.classify
sort_key = _recognizer.sort_key
pick = _recognizer.pick
decide = _recognizer.decide
meeting_tdoc_ids = _recognizer.meeting_tdoc_ids
cited_tdoc_ids = _recognizer.cited_tdoc_ids
tdoc_coverage = _recognizer.tdoc_coverage
find_submitted_candidates = _recognizer.find_submitted_candidates
walk_report_files = _recognizer.walk_report_files
saved_at = _recognizer.saved_at
tdoc_order = _recognizer.tdoc_order
name_shape = _recognizer.name_shape
newer = _recognizer.newer
find_report = _recognizer.find_report
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="진입점과 WG 정책의 일치 여부를 확인한다 (기본값)")
    mode.add_argument("--apply", action="store_true", help="어긋난 진입점을 파일별로 원자 교체한다")
    apply_ = parser.parse_args().apply
    drift = 0
    for wg in DRAFT_IS_A_STATE:
        dst = BASE / wg / REL
        want = render(wg)
        have = dst.read_text(encoding="utf-8") if dst.exists() else None
        if have == want:
            print(f"  {wg}: 같음")
            continue
        drift += 1
        print(f"  {wg}: {'없음' if have is None else '어긋남'}")
        if apply_:
            write_text_atomic(dst, want)
            print(f"    → 진입점 갱신: {dst.relative_to(PROJECT_ROOT)}")
    if drift and not apply_:
        print(f"어긋난 진입점 {drift}개 — --apply 로 맞춥니다.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
