#!/usr/bin/env python3
"""check_section_spec_number.py — 모든 Section 의 specNumber 가 소속 Spec 에서 옮긴 값과 같은가.

무엇을 지키는가
---------------
`Section.specNumber` 는 `(sec)-[:BELONGS_TO_SPEC]->(sp)` 의 사본이다. 정의와 상태 분류는
`scripts/common/common/section_spec_number.py` 한 곳에 있고, 이 게이트와 채움 도구
(`scripts/tsg/RAN/formal/common/backfill_section_spec_number.py`)가 같은 판정을 쓴다.

사본이 빠지면 Section 을 규격 번호로 거르는 질의가 오류 없이 빈 결과를 돌려준다. 값이 있는
노드와 없는 노드가 한 그래프에 섞이면, 결과가 비었는지 값이 없는지를 질의 쪽에서 가를 수
없다. 그래서 일부만 있는 상태도 전부 없는 상태와 똑같이 막는다.

성공 기준
---------
WG 파티션마다 Section 이 하나 이상 있고, 모든 Section 의 상태가 `agree` 이며,
`ownerIdMismatch` 가 0 이면 exit 0. 아니면 exit 1.
접속하지 못한 파티션과 Section 이 0 개인 WG 파티션도 exit 1 이다 — 보지 않은 자리를
통과로 적지 않는다. plenary 파티션(TSG_RAN)은 TS 구조를 적재하지 않으므로 Section 라벨이
없으면 해당 없음으로 적고, 라벨이 있으면 WG 와 같은 기준으로 판정한다.

Spec:     docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md Step 5 §3.1 · Step 6 §3
Ontology: ontology/schema/tdoc-ontology-shapes.ttl SectionBelongsToReleaseKeyedShape
Cycle:    Section 신원 속성의 정의 · 적재 · 감사를 한 정의로 묶는다.
LLM 호출: 없음 (읽기 전용 Cypher 계수)

사용:
    python3 scripts/common/data-integrity/check_section_spec_number.py
    python3 ... --wg RAN4
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from neo4j import READ_ACCESS, GraphDatabase

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, credentials, section_spec_number  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

COVERED_TSGS = ("RAN",)
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS, include_plenary=True)
PLENARY = {axis.plenary_of(tsg) for tsg in COVERED_TSGS}
BACKFILL = "scripts/tsg/RAN/formal/common/backfill_section_spec_number.py"
EXAMPLE_KEYS = ("missing", "disagree", "noOwner", "multiOwner", "badOwner", "ownerIdMismatch")


def check_wg(wg: str, examples: int) -> dict:
    # 예시 수집은 상태가 다른 행의 null 을 일부러 건너뛴다. 그 사실을 알리는 서버 경고를 끈다.
    driver = GraphDatabase.driver(axis.bolt_uri(wg), auth=credentials.neo4j_auth(),
                                  notifications_min_severity="OFF")
    try:
        with driver.session(default_access_mode=READ_ACCESS) as session:
            return {"wg": wg, **section_spec_number.audit(session, examples)}
    finally:
        driver.close()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wg", default="ALL", choices=["ALL", *BOLT_PORTS])
    ap.add_argument("--examples", type=int, default=5, help="상태마다 보일 예시 수")
    args = ap.parse_args(argv[1:])

    targets = list(BOLT_PORTS) if args.wg == "ALL" else [args.wg]
    results, blocking, to_fill = [], 0, []

    for wg in targets:
        try:
            r = check_wg(wg, args.examples)
        except Exception as exc:
            print(f"🔴 [{wg}] 닿지 못함: {exc}")
            results.append({"wg": wg, "error": str(exc)})
            blocking += 1
            continue
        results.append(r)

        if r["sections"] == 0:
            if wg in PLENARY:
                print(f"➖ [{wg}] Section 라벨 없음 — TS 구조를 적재하지 않는 plenary 파티션")
                continue
            print(f"🔴 [{wg}] Section 0 — 위반이 없는 것이 아니라 검사 대상이 없다")
            blocking += 1
            continue

        bad = section_spec_number.blocking_count(r)
        blocking += bad
        mark = "🔴" if bad else "✅"
        counts = " · ".join(f"{k} {r[k]}" for k in ("agree", *EXAMPLE_KEYS))
        print(f"{mark} [{wg}] Section {r['sections']} — {counts}")
        for key in EXAMPLE_KEYS:
            for ex in r.get(f"{key}Examples") or []:
                print(f"  🔴 {key}: {ex}")
        if r["missing"]:
            to_fill.append(wg)

    out = PROJECT_ROOT / "logs" / "common" / "data-integrity" / "section_spec_number_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out, results)
    print(f"\n기록: {out.relative_to(PROJECT_ROOT)}")

    if not targets:
        print("🔴 검사 대상 파티션 없음")
        return 1
    if blocking:
        print(f"🔴 Section.specNumber 위반 {blocking}건")
        if to_fill:
            wg_arg = to_fill[0] if len(to_fill) == 1 else "ALL"
            print(f"   빠진 값 채우기(먼저 dry-run): python3 {BACKFILL} --wg {wg_arg}")
        return 1
    print("✅ 모든 Section 의 specNumber 가 소속 Spec 의 specNumber 와 같다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
