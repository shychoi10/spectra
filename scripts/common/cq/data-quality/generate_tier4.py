#!/usr/bin/env python3
"""Tier 4: 노드 식별자 필드 결손 0 baseline + Meeting · backfill 노드 orphan 0 baseline.

목적: 향후 적재 사고 시 즉시 NO_DATA로 alarm.
- 식별자 필드 결손 0 (`Spec.specNumber` · `Meeting.meetingNumber` 두 필드)
- Meeting orphan 0
- 'phase-N-backfill' 마커 노드 orphan 0 (recovery 마커 제외)
- RAN1 backfill은 원시 orphan 건수를 보고하고 source·현재 canonical 규칙의 참조 무결성을 판정
- Meeting.id 결손 0 · 비표준 `meeting:` 접두 0
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common" / "common"))
import axis  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emitted_gates  # noqa: E402
import reference_integrity  # noqa: E402

#: 이 스크립트의 실행 대상 TSG. **사유**: CQ 데이터셋(logs/tsg/{TSG}/formal/…)이 아직 RAN 에만 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
DATE = "2026-04-27"

# Meeting.id 두 검사는 원래 디스크에만 추가돼 있다가 이 생성기의 재실행에 지워졌다.
# 남은 것은 뜻을 적은 기록뿐이라 cypher 는 그 뜻에서 다시 썼다.
_RECONSTRUCTED = (
    "재구성본. Phase-2 MERGE 와 orphan-recovery 가 정규화 없이 Meeting 을 만들어 "
    "{what} 노드가 생긴 결함의 회귀 검사로 5 WG dq_tier4 에 추가됐던 CQ 다"
    "(docs/common/process/implementation_process.md 교훈 60). "
    "그때 디스크에만 쓰였고 생성기 리터럴에 없어 재생성에 지워졌으며 원래 cypher 는 "
    "어디에도 남지 않았다. 기록은 추가 범위를 「5 WG 각각 T4-05 + T4-06」과 「80 → 85」"
    "로 서로 어긋나게 적었는데, 앞의 것을 따랐다. 재구성 당시 5 WG 실측 0 건."
)

# (category, question template, cypher, baseline_note | None) — 모든 WG 에 같은 0 baseline
TIER4_PER_WG = [
    ("data_quality_id_no_loss_spec",
     "{wg} KG의 Spec.specNumber 결손/이상값(콤마, 빈값)이 0건인가?",
     "MATCH (s:Spec) WHERE s.specNumber IS NULL OR s.specNumber = '' OR s.specNumber CONTAINS ',' OR s.specNumber = '-' WITH count(s) AS c WHERE c = 0 RETURN c, 0 AS threshold",
     None),
    ("data_quality_id_no_loss_meeting",
     "{wg} KG의 Meeting.meetingNumber 결손이 0건인가?",
     "MATCH (m:Meeting) WHERE m.meetingNumber IS NULL OR m.meetingNumber = '' WITH count(m) AS c WHERE c = 0 RETURN c, 0 AS threshold",
     None),
    ("data_quality_orphan_meeting",
     "{wg} KG의 Meeting orphan이 0건인가? (모든 Meeting은 최소 한 관계로 연결되어야)",
     "MATCH (m:Meeting) WHERE NOT (m)--() WITH count(m) AS c WHERE c = 0 RETURN c, 0 AS threshold",
     None),
    ("data_quality_no_orphan_backfill",
     "{wg} KG에 phase-N-backfill 마커 보유 + orphan인 노드가 0건인가? (recovery 후 baseline)",
     "MATCH (n) WHERE n._createdBy IS NOT NULL AND n._createdBy CONTAINS 'backfill' AND NOT n._createdBy CONTAINS 'recovery' AND NOT (n)--() WITH count(n) AS c WHERE c = 0 RETURN c, 0 AS threshold",
     None),
    ("data_quality_meeting_id_not_null",
     "{wg} KG에 id 가 없는 Meeting 이 0건인가? (정규화 없이 MERGE 된 placeholder 회귀 감지)",
     "MATCH (m:Meeting) WHERE m.id IS NULL WITH count(m) AS c WHERE c = 0 RETURN c, 0 AS threshold",
     _RECONSTRUCTED.format(what="id 가 없는 Meeting")),
    ("data_quality_meeting_id_prefix",
     "{wg} KG에 id 가 비표준 'meeting:' 접두인 Meeting 이 0건인가? (정상 접두 'tdoc:meeting/')",
     "MATCH (m:Meeting) WHERE m.id STARTS WITH 'meeting:' WITH count(m) AS c WHERE c = 0 RETURN c, 0 AS threshold",
     _RECONSTRUCTED.format(what="id 가 'meeting:' 접두인 Meeting")),
]

USAGE = """usage: generate_tier4.py [--verify-only] [--rebaseline]

  (기본)          디스크 gate 와 리터럴이 같을 때만 다시 쓴다
  --verify-only   쓰기 없이 대조만
  --rebaseline    cypher gate 가 바뀌거나 디스크의 CQ 가 빠지는 재생성을 명시적으로 승인
"""


def out_path_for(wg: str, phase: int) -> Path:
    return axis.tree_path("logs", wg=wg, phase=phase) / "cq_test_dataset.dq_tier4_candidates.json"


def build_questions() -> dict[tuple[str, int], list[dict]]:
    grouped: dict[tuple[str, int], list[dict]] = {}
    for wg in WGS:
        for i, (cat, q_tpl, cypher, note) in enumerate(TIER4_PER_WG, start=1):
            entry = {
                "id": f"CQ-{wg}-P1-DQ-T4-{i:02d}",
                "category": cat,
                "question": q_tpl.format(wg=wg),
                "cypher": cypher,
            }
            if note:
                entry["baseline_note"] = note
            if wg == "RAN1" and cat == "data_quality_no_orphan_backfill":
                entry.update({
                    "question": "RAN1 KG의 backfill 마커 보유·recovery 마커 제외 노드 중 관계 없는 원시 건수를 보고하고, source·현재 canonical 생성 규칙·예상 연결을 검증했을 때 설명되지 않는 참조 무결성 결함이 0건인가?",
                    "cypher": "MATCH (n) WHERE n._createdBy IS NOT NULL AND n._createdBy CONTAINS 'backfill' AND NOT n._createdBy CONTAINS 'recovery' AND NOT (n)--() RETURN count(n) AS raw_backfill_orphan_count",
                    "evaluation": reference_integrity.evaluation_spec("backfill_orphans"),
                })
            grouped.setdefault((wg, 1), []).append(entry)
    return grouped


def make_metadata(wg: str, phase: int) -> dict:
    return {
        "version": "DQ-T4-v1.0",
        "wg": wg, "phase": phase,
        "purpose": f"{wg} Phase-{phase} 식별자 결손 + Meeting orphan + backfill orphan 0 baseline",
        "baseline_date": DATE,
        "note": "5가지 root cause + recovery 사고 후 영구 회귀 방지용",
    }


def main(argv: list[str] | None = None) -> int:
    flags = emitted_gates.parse_flags(sys.argv[1:] if argv is None else argv, USAGE)
    if flags is None:
        return 2
    verify_only, rebaseline = flags
    return emitted_gates.run(build_questions(), out_path_for, make_metadata,
                             verify_only=verify_only, rebaseline=rebaseline,
                             label="tier4 candidates", literal_name="TIER4_PER_WG", note_place="TIER4_PER_WG 의 baseline_note")


if __name__ == "__main__":
    sys.exit(main())
