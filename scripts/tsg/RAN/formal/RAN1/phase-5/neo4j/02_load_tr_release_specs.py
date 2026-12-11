#!/usr/bin/env python3
"""02_load_tr_release_specs.py — RAN1 living TR의 release-키 Spec 변형 노드 가산 (TR release-aware).

Spec: docs/tsg/build/improvement-plans/tr-release-aware-plan.md §3 Stage 3
Ontology: tdoc:Spec(TS or TR 공용 클래스) + tdoc:inReleaseOf — TTL v4.1 의미 범위 내, 변경 없음.
Cycle: tr-release-aware (TS release-aware hybrid 패턴의 선별 TR 확장)
배경: TS는 release-키 Spec 변형(specNumber+specRelease)+IN_RELEASE_OF→hub 구조 완료
  (phase-3 01_load_ts_structure.py). living TR(RAN1: 38.769/38.843/38.901)은 hub만
  존재 → 동일 패턴으로 (TR, release-final)별 변형 노드를 순수 가산한다.
  버전 출처 = data/corpus/tsg/RAN/formal/TR/RAN1/source/metadata/release_download_metadata.csv (다운로드 실측).
  RAN1 변형 노드 관례 = `id` 속성 (RAN4/5의 specInRelease와 다름 — 기존 TS 변형 실측 준수).
사용:
  python3 scripts/tsg/RAN/formal/RAN1/phase-5/neo4j/02_load_tr_release_specs.py
  → Neo4j(bolt://localhost:7687) 가산 + logs/common/RAN1/release-aware-migration/tr_kg_report.json
LLM 호출: 0건 (CSV 읽기 + Cypher MERGE만).
"""
from __future__ import annotations

__version__ = "1.0.0"

import csv
import os
import sys
from contextlib import closing
from pathlib import Path

from neo4j import GraphDatabase

PROJECT_ROOT = Path(__file__).resolve().parents[7]

# 공용 credentials 모듈이 저장소 루트의 .env와 환경변수에서 자격증명을 읽는다.
# 각 적재기에는 별도의 평문 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

WG = "RAN1"
NEO4J_URI = axis.bolt_uri("RAN1")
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
SET rsp.id = $variantId,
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


def load_metadata():
    with CSV_PATH.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames or not {"spec", "release", "version", "status"}.issubset(reader.fieldnames):
            raise ValueError(f"{CSV_PATH}: spec/release/version/status columns required")
        all_rows = list(reader)
    rows = [r for r in all_rows if r.get("status") in ON_DISK_STATUSES]
    if not rows:
        raise ValueError(f"{CSV_PATH}: no downloaded or existing release variants")
    seen = set()
    for row in rows:
        if None in row or any(not isinstance(row.get(key), str) or not row[key].strip()
                              or row[key] != row[key].strip()
                              for key in ("spec", "release", "version")):
            raise ValueError(f"{CSV_PATH}: malformed selected release metadata")
        identity = (row["spec"], row["release"])
        if identity in seen:
            raise ValueError(f"{CSV_PATH}: duplicate Spec/release: {identity}")
        seen.add(identity)
    return all_rows, rows


def main() -> None:
    all_rows, rows = load_metadata()
    skipped = len(all_rows) - len(rows)
    print(f"[{WG}] TR release-final 메타데이터 {len(all_rows)}행 — {CSV_PATH.name} "
          f"(적재 {len(rows)}행, 폴더에 없는 판 {skipped}행 제외)")

    results = []
    with closing(GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))) as driver, \
            driver.session() as session, session.begin_transaction() as transaction:
        pre = snapshot(transaction)
        for row in rows:
            spec, release, version = row["spec"], row["release"], row["version"]
            spec_us = spec.replace(".", "_")  # 38.817-01 → 38_817-01 (hyphen 유지)
            rec = transaction.run(
                MERGE_VARIANT,
                specNumber=spec,
                specRelease=release,
                specVersion=version,
                variantId=f"tdoc:spec/{spec_us}/{release}",
                releaseId=f"tdoc:release/{release.replace('-', '_')}",
            ).single()
            if rec is None:
                raise ValueError(f"{spec} {release}: Spec hub was not found")
            end = transaction.run(VERIFY_VARIANT, specNumber=spec, specRelease=release).single()
            results.append({"spec": spec, "release": release, "version": version,
                            "hub_linked": rec["hub_linked"], "rel_linked": rec["rel_linked"],
                            "variants": end["variants"], "in_release_of": end["in_release_of"],
                            "spec_in_release": end["spec_in_release"]})
            print(f"  {spec} {release} v{version}: hub_linked={rec['hub_linked']} rel_linked={rec['rel_linked']}")
        post = snapshot(transaction)

        gates = {
            "one_variant_each": all(r["variants"] == 1 for r in results),
            "current_hub_link_each": all(r["hub_linked"] == 1 for r in results),
            "current_release_link_each": all(r["rel_linked"] == 1 for r in results),
            "one_in_release_of_each": all(r["in_release_of"] == 1 for r in results),
            "one_spec_in_release_each": all(r["spec_in_release"] == 1 for r in results),
            "hub_count_unchanged": post["spec_hubs"] == pre["spec_hubs"],
            "only_variants_added": (post["total_nodes"] - pre["total_nodes"]
                                    == post["spec_variants"] - pre["spec_variants"]),
        }
        if not all(gates.values()):
            raise SystemExit(f"[FAIL] gate 불통과: {[k for k, v in gates.items() if not v]}")
        transaction.commit()
    report = {"wg": WG, "csv_rows": len(all_rows), "skipped_not_on_disk": skipped, "pre": pre, "post": post,
              "gates": gates, "variants": results}
    out = REPORT_DIR / "tr_kg_report.json"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out, report)
    print(f"\ngates: {gates}")
    print(f"저장: {out}")


if __name__ == "__main__":
    main()
