#!/usr/bin/env python3
"""Tier 3: 회귀 방지 CQ — backfill placeholder 0 baseline + backfill 이력 수 + recovery 마커.

RAN5 는 placeholder 자체가 0 이라 backfill CQ 를 두지 않는다.
"""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts" / "common" / "common"))
import axis  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emitted_gates  # noqa: E402

TIER3 = [
    # (wg, phase, cq_id, category, question, cypher)
    # 1. backfill placeholder 0 baseline (4 WG)
    ("RAN1", 1, "CQ-RAN1-P1-DQ-T3-01", "data_quality_no_backfill_placeholder",
     "RAN1 KG에 phase-6-backfill placeholder Tdoc이 0건인가? (재발 시 즉시 NO_DATA — Phase-1 적재 누락 회귀 감지)",
     "MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' AND NOT (t)--() WITH count(t) AS c WHERE c = 0 RETURN c, 0 AS threshold, 'no_orphan_placeholder' AS status"),
    ("RAN2", 1, "CQ-RAN2-P1-DQ-T3-01", "data_quality_no_backfill_placeholder",
     "RAN2 KG에 phase-6-backfill orphan placeholder가 0건인가?",
     "MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' AND NOT (t)--() WITH count(t) AS c WHERE c = 0 RETURN c, 0 AS threshold"),
    ("RAN3", 1, "CQ-RAN3-P1-DQ-T3-01", "data_quality_no_backfill_placeholder",
     "RAN3 KG에 phase-6-backfill orphan placeholder가 0건인가? (RAN3는 14.85% placeholder 사고 이력)",
     "MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' AND NOT (t)--() WITH count(t) AS c WHERE c = 0 RETURN c, 0 AS threshold"),
    ("RAN4", 1, "CQ-RAN4-P1-DQ-T3-01", "data_quality_no_backfill_placeholder",
     "RAN4 KG에 phase-6-backfill orphan placeholder가 0건인가?",
     "MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' AND NOT (t)--() WITH count(t) AS c WHERE c = 0 RETURN c, 0 AS threshold"),
    # 2. self-loop 0 baseline 은 Tier 1 에 있어 여기 두지 않는다
    # 3. backfill placeholder 자체 카운트 baseline (history 보존)
    ("RAN3", 1, "CQ-RAN3-P1-DQ-T3-02", "data_quality_backfill_history",
     "RAN3 phase-6-backfill 표시 Tdoc 카운트가 baseline 8,682 ±5%? (recovery 후에도 마커 유지로 history 추적)",
     "MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' WITH count(t) AS c WHERE c >= 8248 AND c <= 9116 RETURN c, 8248 AS lo, 9116 AS hi"),
    ("RAN4", 1, "CQ-RAN4-P1-DQ-T3-02", "data_quality_backfill_history",
     "RAN4 phase-6-backfill 표시 Tdoc 카운트(_createdBy 문자열 일치)가 baseline 2,948 ±5%?",
     "MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' WITH count(t) AS c WHERE c >= 2800 AND c <= 3095 RETURN c, 2800 AS lo, 3095 AS hi"),
    ("RAN2", 1, "CQ-RAN2-P1-DQ-T3-02", "data_quality_backfill_history",
     "RAN2 phase-6-backfill 표시 Tdoc 카운트가 baseline 2,244 ±5%?",
     "MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' WITH count(t) AS c WHERE c >= 2132 AND c <= 2356 RETURN c, 2132 AS lo, 2356 AS hi"),
    # 4. recovery 마커 카운트 baseline (롤백 감지)
    ("RAN1", 1, "CQ-RAN1-P1-DQ-T3-03", "data_quality_recovery_marker",
     "RAN1 recovery PRESENTED_AT 마커가 1건 이상 존재? (롤백 감지)",
     "MATCH ()-[r:PRESENTED_AT]->() WHERE r.recoveredBy STARTS WITH 'phase-6-backfill-recovery' WITH count(r) AS c WHERE c >= 1 RETURN c"),
]

# 기준선을 왜 그 값으로 정했는지. 숫자 옆에 두어야 한쪽만 낡지 않는다.
NOTES = {
    "CQ-RAN4-P1-DQ-T3-02": (
        "재고정 3,527 → 2,948. RAN4 의 APOC mergeNodes 가 phase-4 와 "
        "phase-6 backfill 이 겹친 Tdoc 의 _createdBy 를 문자열에서 리스트 "
        "['phase-4-backfill', 'phase-6-backfill'] 로 합쳤고, 이 gate 의 문자열 일치가 그 "
        "노드들을 세지 않게 됐다. 실측: 리스트형 _createdBy 를 가진 RAN4 Tdoc 579 건 "
        "모두가 이 리스트 값이고(다른 WG 는 0 건), 문자열 일치 2,920 · 리스트 포함 3,499. "
        "디스크 재고정 기록은 대역만 [3351, 3703] → [2800, 3095] 로 남기고 사유에 "
        "578 건이라 적었는데, 대역은 반올림으로는 한 기준선으로 풀리지 않고 절단으로 "
        "int(2948*0.95)=2800 · int(2948*1.05)=3095 에 하나로 풀리며 "
        "2,948 = 3,527 − 579 다. 생성기 리터럴은 재고정 전 대역에 멈춰 있어 디스크 "
        "정본에 맞췄다. 같은 문자열 일치가 T3-01 의 고아 검사에서도 이 579 건을 보지 "
        "못한다(지금 리스트형 고아는 0 건)."
    ),
}

DATE = "2026-04-25"

USAGE = """usage: generate_tier3.py [--verify-only] [--rebaseline]

  (기본)          디스크 gate 와 리터럴이 같을 때만 다시 쓴다
  --verify-only   쓰기 없이 대조만
  --rebaseline    cypher gate 가 바뀌거나 디스크의 CQ 가 빠지는 재생성을 명시적으로 승인
"""


def out_path_for(wg: str, phase: int) -> Path:
    return axis.tree_path("logs", wg=wg, phase=phase) / "cq_test_dataset.dq_tier3_candidates.json"


def build_questions() -> dict[tuple[str, int], list[dict]]:
    grouped: dict[tuple[str, int], list[dict]] = {}
    for wg, phase, cq_id, cat, q, cypher in TIER3:
        entry = {"id": cq_id, "category": cat, "question": q, "cypher": cypher}
        if cq_id in NOTES:
            entry["baseline_note"] = NOTES[cq_id]
        grouped.setdefault((wg, phase), []).append(entry)
    return grouped


def make_metadata(wg: str, phase: int) -> dict:
    return {
        "version": "DQ-T3-v1.0",
        "wg": wg,
        "phase": phase,
        "purpose": f"{wg} Phase-{phase} backfill placeholder 재발 방지 CQ (Tier 3)",
        "baseline_date": DATE,
        "note": "phase-6-backfill 사고(2026-04-25) 이후 회귀 방지용. recovery 후 영구 baseline.",
    }


def main(argv: list[str] | None = None) -> int:
    flags = emitted_gates.parse_flags(sys.argv[1:] if argv is None else argv, USAGE)
    if flags is None:
        return 2
    verify_only, rebaseline = flags
    return emitted_gates.run(build_questions(), out_path_for, make_metadata,
                             verify_only=verify_only, rebaseline=rebaseline,
                             label="tier3 candidates", literal_name="TIER3", note_place="NOTES")


if __name__ == "__main__":
    sys.exit(main())
