#!/usr/bin/env python3
"""Neo4j의 TDoc 번호, 근거 파일, 회의 연결과 이메일 앵커를 검사한다.

파싱 결과를 다시 만들더라도 이전 번호로 적재된 노드는 그래프에 남을 수 있다.
이 검사는 파일 식별자 검사와 별도로 그래프의 다음 조건을 확인한다.

1. `tdocNumber`가 있는 Tdoc의 번호가 `common.tdoc_number.tdoc_number_of`의
   정규화 결과와 일치한다.
2. `_createdBy`에 `phase-6-backfill`이 있는 노드는 같은 번호의 파싱 결과 또는
   Phase-1 목록 행을 근거로 갖는다. 정리 도구와 같은 `backfill_provenance` 판정을 사용한다.
3. Tdoc을 가리키는 ANCHORS의 `entity_URI`가 대상의 `tdocNumber`와 일치한다.
4. 같은 Tdoc과 Meeting 사이의 PRESENTED_AT 관계가 중복되지 않는다.
5. Tdoc의 속성에 빈 문자열이 없다. 값이 없을 때는 속성을 생략한다.
6. Meeting을 가리키는 ANCHORS의 `entity_URI`가 대상의 `id`와 일치한다.

대상은 RAN1~5다. 번호 검사는 `tdocNumber`가 있는 노드에 적용하므로,
`summaryId`로 식별하는 RAN3 Summary 노드는 번호 검사의 대상에서 제외한다.
다른 파티션으로 확장할 때는 대상 노드와 판정 조건을 확인한 후 포트 목록을 확장한다.

모든 대상에서 검사를 수행하고 위반이 없으면 exit 0이다. 접속 오류, 검사 대상 0건,
위반 발견은 exit 1이다. 검사는 읽기 전용이며 결과를 JSON으로 저장한다.
정리는 `scripts/tsg/RAN/formal/common/prune_stale_backfill.py`에서 별도로 수행한다
(기본 동작은 dry-run).

사용:
    python3 scripts/common/data-integrity/check_kg_tdoc_identity.py
    python3 scripts/common/data-integrity/check_kg_tdoc_identity.py --wg RAN2
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from neo4j import GraphDatabase

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, backfill_provenance, credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

#: WG별 포트는 axis 레지스트리에서 조회한다.
COVERED_TSGS = ("RAN",)
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)
FIX = "scripts/tsg/RAN/formal/common/prune_stale_backfill.py"


def check_wg(wg: str) -> dict:
    driver = GraphDatabase.driver(f"bolt://localhost:{BOLT_PORTS[wg]}",
                                  auth=credentials.neo4j_auth())
    try:
        with driver.session(default_access_mode="READ") as session:
            total = session.run(
                "MATCH (t:Tdoc) WHERE t.tdocNumber IS NOT NULL RETURN count(t) AS c").single()["c"]
            if type(total) is not int or total < 0:
                raise ValueError("Tdoc count must be a nonnegative integer")
            noncanon = backfill_provenance.noncanonical_numbers(session)
            stale = backfill_provenance.stale_nodes(session, wg)
            drifted = backfill_provenance.drifted_anchor_keys(session)
            meeting_drift = backfill_provenance.drifted_meeting_anchor_keys(session)
            parallel = backfill_provenance.parallel_presented_at(session)
            empty = backfill_provenance.empty_string_properties(session)
    finally:
        driver.close()
    return {"wg": wg, "tdocs": total, "noncanonical": noncanon,
            "empty_string_properties": [{k: e[k] for k in ("name", "keys", "verdict")} for e in empty],
            "drifted_anchor_keys": [{k: d[k] for k in ("key", "number", "fixable")} for d in drifted],
            "drifted_meeting_anchor_keys": [{k: d[k] for k in ("key", "number", "fixable")}
                                            for d in meeting_drift],
            "stale_backfill": [{k: s[k] for k in ("name", "twin", "verdict", "reason", "edges")}
                               for s in stale],
            "parallel_presented_at": [{k: g[k] for k in ("name", "meeting", "verdict", "reason")}
                                      for g in parallel]}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wg", default="ALL", choices=["ALL", *BOLT_PORTS])
    args = ap.parse_args(argv[1:])

    targets = list(BOLT_PORTS) if args.wg == "ALL" else [args.wg]
    results, blocking = [], 0
    for wg in targets:
        try:
            r = check_wg(wg)
        except Exception as exc:
            print(f"🔴 [{wg}] 닿지 못함: {exc}")
            results.append({"wg": wg, "error": str(exc)})
            blocking += 1
            continue
        results.append(r)
        if r["tdocs"] == 0:
            print(f"🔴 [{wg}] tdocNumber 를 가진 Tdoc 0 — 위반이 없는 것이 아니라 검사 대상이 없다")
            blocking += 1
            continue
        drift = r["drifted_anchor_keys"]
        mdrift = r["drifted_meeting_anchor_keys"]
        par = r["parallel_presented_at"]
        empty = r["empty_string_properties"]
        bad = (len(r["noncanonical"]) + len(r["stale_backfill"]) + len(drift) + len(mdrift)
               + len(par) + len(empty))
        blocking += bad
        print(f"{'🔴' if bad else '✅'} [{wg}] Tdoc {r['tdocs']:,} · 정규형 아님 "
              f"{len(r['noncanonical'])} · 근거 잃은 backfill {len(r['stale_backfill'])} · "
              f"옛 이름 앵커 키 {len(drift)} · 옛 이름 회의 앵커 키 {len(mdrift)} · "
              f"같은 회의로 나란한 PRESENTED_AT {len(par)} · "
              f"빈 문자열 속성을 든 Tdoc {len(empty)}")
        if empty:
            keys = Counter(k for e in empty for k in e["keys"])
            print(f"  🔴 빈 문자열 속성: {dict(sorted(keys.items()))} (예: {empty[0]['name']!r})")
        for g in par:
            print(f"  🔴 같은 회의로 나란한 PRESENTED_AT: {g['name']!r} @ {g['meeting']!r} {g['verdict']}")
        for key, n in sorted({(d["key"], d["number"]) for d in drift}, key=str):
            print(f"  🔴 앵커 키가 옛 이름: {key!r} → {n!r}")
        for (key, mid), c in sorted(Counter((d["key"], d["number"]) for d in mdrift).items(), key=str):
            print(f"  🔴 회의 앵커 키가 옛 id: {key!r} → {mid!r} ({c})")
        for n in r["noncanonical"]:
            print(f"  🔴 정규형 아님: {n!r}")
        for s in r["stale_backfill"]:
            tail = f" — {s['reason']}" if s["reason"] else ""
            print(f"  🔴 근거 잃은 backfill: {s['name']!r} (정규 번호 {s['twin']!r}) "
                  f"{s['verdict']}{tail}")

    out = PROJECT_ROOT / "logs" / "common" / "data-integrity" / "kg_tdoc_identity_check.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(out, results)
    except OSError as exc:
        print(f"🔴 기록 저장 실패: {exc}")
        return 1
    print(f"\n기록: {out.relative_to(PROJECT_ROOT)}")
    if blocking:
        print(f"🔴 KG Tdoc 신원 위반 {blocking}건 — 정리: {FIX}")
        return 1
    print("✅ 모든 WG 에서 Tdoc 은 정규 번호로 서고, phase-6-backfill 노드는 근거를 갖고, "
          "앵커 키는 대상 번호 · 회의 id 와 같고, 한 회의에는 PRESENTED_AT 이 하나씩이고, "
          "빈 문자열 속성이 없다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
