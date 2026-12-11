#!/usr/bin/env python3
"""02_load_tr_release_specs.py — RAN4 living TR의 release-키 Spec 변형 노드 가산 (TR release-aware).

Spec: docs/tsg/build/improvement-plans/tr-release-aware-plan.md §3 Stage 3
Ontology: tdoc:Spec(TS or TR 공용 클래스) + tdoc:inReleaseOf — TTL v4.1 의미 범위 내, 변경 없음.
Cycle: tr-release-aware (TS release-aware hybrid 패턴의 선별 TR 확장)
배경: TS는 release-키 Spec 변형(specNumber+specRelease)+IN_RELEASE_OF→hub 구조 완료
  (phase-3 01_load_ts_structure.py). living TR(RAN4: 38.741/38.761/38.817-01/38.849/38.854/38.863/38.870/38.921)은 hub만
  존재 → 동일 패턴으로 (TR, release-final)별 변형 노드를 순수 가산한다.
  버전 출처 = data/corpus/tsg/RAN/formal/TR/RAN4/source/metadata/release_download_metadata.csv (다운로드 실측).
  RAN4 변형 노드의 `specInRelease` 는 TS 설계서 Release Integrity R5 대로 Release 노드 IRI(`tdoc:release/Rel_NN`)다.
사용:
  python3 scripts/tsg/RAN/formal/RAN4/phase-5/neo4j/02_load_tr_release_specs.py
  → Neo4j(bolt://localhost:7690) 가산 + logs/common/RAN4/release-aware-migration/tr_kg_report.json
LLM 호출: 0건 (CSV 읽기 + Cypher MERGE만).
"""
from __future__ import annotations

__version__ = "1.0.0"

import csv
import json
import os
from pathlib import Path

from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402

WG = "RAN4"
NEO4J_URI = axis.bolt_uri("RAN4")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()
CSV_PATH = PROJECT_ROOT / "data" / "corpus" / "tsg" / "RAN" / "formal" / "TR" / WG / "source" / "metadata" / "release_download_metadata.csv"
REPORT_DIR = PROJECT_ROOT / "logs" / "common" / WG / "release-aware-migration"
# 폴더에 그 판이 있다고 기록된 행만 쓴다. 실패 · 다른 판 있음 · 못 쓰는 zip 행의 version 은
# 폴더에 없는 판 번호라서, 그대로 쓰면 디스크에 없는 판의 변형을 만든다.
ON_DISK_STATUSES = {"Downloaded", "Exists"}

MERGE_VARIANT = """
// release-키 Spec 변형 — hub(specRelease 없음)와 2-속성 MERGE로 충돌 불가
MERGE (rsp:Spec {specNumber: $specNumber, specRelease: $specRelease})
SET rsp.specInRelease = $releaseId,
    rsp.specVersion = $specVersion
WITH rsp
OPTIONAL MATCH (rel:Release {id: $releaseId})
FOREACH (_ IN CASE WHEN rel IS NULL THEN [] ELSE [1] END |
    MERGE (rsp)-[:SPEC_IN_RELEASE]->(rel))
WITH rsp, rel
MATCH (hub:Spec {specNumber: $specNumber}) WHERE hub.specRelease IS NULL
MERGE (rsp)-[:IN_RELEASE_OF]->(hub)
RETURN count(hub) AS hub_linked, count(rel) AS rel_linked
"""

# 점검은 적재 뒤의 상태만 본다. 전후 차이를 CSV 행 수와 맞추면 이미 적재된 DB 에서
# 다시 돌릴 때(차이 0) 늘 실패하고, 한 번 중간에 실패한 뒤에는 고쳐도 통과할 수 없다.
VERIFY_VARIANT = """
MATCH (v:Spec {specNumber: $specNumber, specRelease: $specRelease})
RETURN count(v) AS variants,
       sum(COUNT { (v)-[:IN_RELEASE_OF]->(:Spec) }) AS in_release_of,
       sum(COUNT { (v)-[:SPEC_IN_RELEASE]->(:Release) }) AS spec_in_release
"""

COUNTS = {
    "spec_variants": "MATCH (s:Spec) WHERE s.specRelease IS NOT NULL RETURN count(s) AS n",
    "spec_hubs": "MATCH (s:Spec) WHERE s.specRelease IS NULL RETURN count(s) AS n",
    "in_release_of": "MATCH (:Spec)-[r:IN_RELEASE_OF]->(:Spec) RETURN count(r) AS n",
    "spec_in_release": "MATCH (:Spec)-[r:SPEC_IN_RELEASE]->(:Release) RETURN count(r) AS n",
    "total_nodes": "MATCH (n) RETURN count(n) AS n",
    "total_rels": "MATCH ()-[r]->() RETURN count(r) AS n",
}


def snapshot(session) -> dict:
    return {k: session.run(q).single()["n"] for k, q in COUNTS.items()}


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    with open(CSV_PATH, encoding="utf-8", newline="") as handle:
        all_rows = list(csv.DictReader(handle))
    rows = [r for r in all_rows if r.get("status") in ON_DISK_STATUSES]
    if not rows:
        raise ValueError("No downloaded TR release rows for the selected scope")
    skipped = len(all_rows) - len(rows)
    print(f"[{WG}] TR release-final 메타데이터 {len(all_rows)}행 — {CSV_PATH.name} "
          f"(적재 {len(rows)}행, 폴더에 없는 판 {skipped}행 제외)")

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
    results = []
    with driver, driver.session() as session:
        pre = snapshot(session)
        with session.begin_transaction() as tx:
            for row in rows:
                spec, release, version = row["spec"], row["release"], row["version"]
                rec = tx.run(
                    MERGE_VARIANT,
                    specNumber=spec,
                    specRelease=release,
                    specVersion=version,
                    releaseId=f"tdoc:release/{release.replace('-', '_')}",
                ).single()
                end = tx.run(VERIFY_VARIANT, specNumber=spec, specRelease=release).single()
                results.append({"spec": spec, "release": release, "version": version,
                                "hub_linked": rec["hub_linked"], "rel_linked": rec["rel_linked"],
                                "variants": end["variants"], "in_release_of": end["in_release_of"],
                                "spec_in_release": end["spec_in_release"]})
                print(f"  {spec} {release} v{version}: hub_linked={rec['hub_linked']} rel_linked={rec['rel_linked']}")
            post = snapshot(tx)

            gates = {
                "one_variant_each": all(r["variants"] == 1 for r in results),
                "one_in_release_of_each": all(r["in_release_of"] == 1 for r in results),
                "optional_spec_in_release_unique": all(r["spec_in_release"] in (0, 1) for r in results),
                "hub_count_unchanged": post["spec_hubs"] == pre["spec_hubs"],
                "only_variants_added": (post["total_nodes"] - pre["total_nodes"]
                                        == post["spec_variants"] - pre["spec_variants"]),
            }
            if not all(gates.values()):
                raise RuntimeError(f"TR release variant validation failed: {gates}")
            tx.commit()

    report = {"wg": WG, "csv_rows": len(all_rows), "skipped_not_on_disk": skipped, "pre": pre, "post": post,
              "gates": gates, "variants": results}
    out = REPORT_DIR / "tr_kg_report.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\ngates: {gates}")
    print(f"저장: {out}")
    if not all(gates.values()):
        raise SystemExit(f"[FAIL] gate 불통과: {[k for k, v in gates.items() if not v]}")


if __name__ == "__main__":
    main()
