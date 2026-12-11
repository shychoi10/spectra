#!/usr/bin/env python3
"""RAN5 회의록 인식 진입점. 분류·선정은 공통 엔진, WG 정책은 이 파일에서 지정한다."""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common/phase-10"))
from minutes_recognizer_common import (MinutesRecognizer, RANK_FINAL, RANK_PUBLISHED,
                                       RANK_DRAFT, COVERAGE_MIN, COVERAGE_BAND)

WG = "RAN5"
DRAFT_IS_A_STATE = False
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
