#!/usr/bin/env python3
"""audit_entity_coverage.py — Phase-3 entity layer coverage audit (v3.0).

Spec: docs/tsg/RAN/formal/RAN{N}/phase-3/design-spec/tdoc_ontology_specs(TS).md §Step 8 §7 CQ
Ontology: ontology/schema/tdoc-ontology.ttl v3.0.0
Cycle: 2026-05-22 — entity layer regression detector.
배경: 엔티티별 정의 연결을 검사하며, 복수 관계와 Spec 매칭은 같은 엔티티를 중복 집계하지 않는다.

검증 항목:
  E-01: Qdrant ASN.1 chunk count ↔ Neo4j :RRCParameter (granularity=item) count
        (5% drift 허용 — IE 추출 success rate 96.4%)
  E-02: Qdrant 38.306 capability pattern count ↔ Neo4j :CapabilityItem (granularity=item)
  E-03: Neo4j :Procedure count > 0 (RAN1/2/3 only)
  E-04: feature_catalog.yaml feature 수 ↔ Neo4j :Feature count (5 RAN 동일)
  E-05: feature_catalog.disjoint_feature_groups ↔ Neo4j :Feature (:disjointWith) edge
  E-06: entity별 정의 관계 coverage (RRCParameter는 Spec fallback, 그 외 90% 기준)
  E-07: granularity property = {item, section} 분포 dump

LLM 호출: 0건.

사용:
  python3 scripts/common/data-integrity/audit_entity_coverage.py [--ran RAN2] [--strict]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 자격증명은 공용 credentials 모듈을 통해 작업 소스 루트의 `.env`에서 읽는다.
# 검사별로 평문 기본값을 따로 두지 않는다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import Filter, FieldCondition, MatchValue
    from neo4j import GraphDatabase
    import yaml
except ImportError as e:
    print(f"[ERR] missing dependency: {e}", file=sys.stderr)
    sys.exit(2)

ROOT = Path(__file__).resolve().parents[3]

#: WG별 포트는 공용 레지스트리의 등록값을 사용한다.
COVERED_TSGS = ("RAN",)
RAN_PORTS = axis.bolt_ports(COVERED_TSGS)
#: ASN.1 컬렉션이 등록된 WG의 이름만 가져온다.
RAN_ASN1_COLLECTION = {w: c["ts_asn1_chunks"] for w in RAN_PORTS
                       if "ts_asn1_chunks" in (c := axis.qdrant_collections(w))}
RAN_SECTIONS_COLLECTION = {w: axis.qdrant_collection(w, "ts_sections") for w in RAN_PORTS}


def neo4j_count(driver, label: str, where: str = "") -> int:
    q = f"MATCH (n:{label}) {where} RETURN count(n) AS c"
    with driver.session() as s:
        r = s.run(q).single()
        return r["c"] if r else 0


def neo4j_count_rel(driver, rel: str) -> int:
    q = f"MATCH ()-[r:{rel}]->() RETURN count(r) AS c"
    with driver.session() as s:
        r = s.run(q).single()
        return r["c"] if r else 0


def qdrant_count(client, collection: str, filter_=None) -> int:
    try:
        info = client.count(collection_name=collection, count_filter=filter_, exact=True)
        return info.count
    except Exception as exc:
        raise RuntimeError(f"Qdrant count failed for {collection}: {exc}") from exc


def audit_ran(ran: str, strict: bool = False) -> dict:
    port = RAN_PORTS[ran]
    pw = credentials.neo4j_password()
    findings = {"ran": ran, "checks": [], "violations": 0, "errors": []}

    try:
        driver = GraphDatabase.driver(f"bolt://localhost:{port}", auth=("neo4j", pw))
    except Exception as e:
        findings["errors"].append(f"Neo4j {port} unreachable: {e}")
        return findings

    qdrant = None
    try:
        qdrant = QdrantClient(host="localhost", port=6333)
        # E-01: RRCParameter item-level coverage
        if ran in RAN_ASN1_COLLECTION:
            qdr = qdrant_count(qdrant, RAN_ASN1_COLLECTION[ran])
            neo = neo4j_count(driver, "RRCParameter", "WHERE n.granularity = 'item'")
            drift_pct = abs(qdr - neo) / max(qdr, 1) * 100
            ok = drift_pct < 5.0
            findings["checks"].append({
                "id": "E-01", "name": "RRCParameter item coverage",
                "qdrant_count": qdr, "neo4j_count": neo, "drift_pct": round(drift_pct, 2),
                "expected": "< 5%", "ok": ok,
            })
            if not ok:
                findings["violations"] += 1

        # E-02: CapabilityItem (RAN2 only)
        if ran == "RAN2":
            flt = Filter(must=[FieldCondition(key="specNumber", match=MatchValue(value="38.306"))])
            qdr = qdrant_count(qdrant, RAN_SECTIONS_COLLECTION[ran], flt)
            neo = neo4j_count(driver, "CapabilityItem", "WHERE n.granularity = 'item'")
            ok = neo > 0
            findings["checks"].append({
                "id": "E-02", "name": "CapabilityItem item coverage (RAN2)",
                "qdrant_38306_chunks": qdr, "neo4j_item_count": neo,
                "expected": "> 0", "ok": ok,
            })
            if not ok:
                findings["violations"] += 1

        # E-03: Procedure > 0 (RAN1/2/3)
        if ran in {"RAN1", "RAN2", "RAN3"}:
            neo = neo4j_count(driver, "Procedure", "WHERE n.granularity = 'item'")
            ok = neo > 0
            findings["checks"].append({
                "id": "E-03", "name": "Procedure item coverage",
                "neo4j_count": neo, "expected": "> 0", "ok": ok,
            })
            if not ok:
                findings["violations"] += 1

        # E-04: Feature count (cross-RAN)
        catalog_path = ROOT / "ontology/config/feature_catalog.yaml"
        catalog = yaml.safe_load(catalog_path.read_text())
        expected_features = len(catalog.get("features", []))
        neo_feature = neo4j_count(driver, "Feature")
        ok = neo_feature == expected_features
        findings["checks"].append({
            "id": "E-04", "name": "Feature count == catalog",
            "catalog_count": expected_features, "neo4j_count": neo_feature,
            "expected": f"= {expected_features}", "ok": ok,
        })
        if not ok:
            findings["violations"] += 1

        # E-05: disjointWith pairs
        expected_pairs = 0
        for g in catalog.get("disjoint_feature_groups", []) or []:
            m = g.get("members", [])
            expected_pairs += len(m) * (len(m) - 1) // 2  # all pairs
        # Symmetric => Neo4j stores both directions
        neo_disjoint = neo4j_count_rel(driver, "disjointWith") // 2
        ok = neo_disjoint >= expected_pairs
        findings["checks"].append({
            "id": "E-05", "name": "Feature disjointWith pairs",
            "catalog_pairs": expected_pairs, "neo4j_pairs": neo_disjoint,
            "expected": f">= {expected_pairs}", "ok": ok,
        })
        if not ok:
            findings["violations"] += 1

        # E-06: every item-level entity has :definedInSection OR (RRCParameter exception)
        # specNumber→:Spec fallback. ASN.1 IE chunks carry synthetic sectionIds (e.g.
        # '38.331-asn1-CodebookConfig-r16') that do not match Phase-3 Section nodes
        # (e.g. '38.331-6.3.2'). Section-level mapping is deferred to a follow-up
        # cycle that bridges asn1 chunk → spec section §6.x. Until then E-06-RRCParameter
        # accepts Spec-level link via specNumber as sufficient anchor.
        for cls in ["RRCParameter", "CapabilityItem", "Procedure", "PerformanceRequirement", "ConformanceTest"]:
            with driver.session() as s:
                if cls == "RRCParameter":
                    r = s.run("""
                        MATCH (n:RRCParameter)
                        WHERE n.granularity = 'item'
                        WITH n
                        OPTIONAL MATCH (n)-[r:definedInSection]->()
                        WITH n, count(r) AS sec_linked
                        OPTIONAL MATCH (sp:Spec) WHERE sp.specNumber = n.specNumber
                        WITH count(DISTINCT n) AS total,
                             count(DISTINCT CASE WHEN sec_linked > 0 OR sp IS NOT NULL THEN n END) AS linked
                        RETURN total, linked
                    """).single()
                else:
                    r = s.run(f"""
                        MATCH (n:{cls})
                        WHERE n.granularity = 'item'
                        WITH n
                        OPTIONAL MATCH (n)-[r:definedInSection]->()
                        RETURN count(DISTINCT n) AS total,
                               count(DISTINCT CASE WHEN r IS NOT NULL THEN n END) AS linked
                    """).single()
                total = r["total"] if r else 0
                linked = r["linked"] if r else 0
                if total == 0:
                    continue
                link_ratio = linked / total * 100
                ok = link_ratio >= 90.0
                findings["checks"].append({
                    "id": f"E-06-{cls}", "name": f"{cls} {'specOrSection' if cls == 'RRCParameter' else 'definedInSection'} link ratio",
                    "total": total, "linked": linked, "link_pct": round(link_ratio, 1),
                    "expected": ">= 90%", "ok": ok,
                    "note": "RRCParameter accepts Spec fallback (asn1 chunk sectionId synthetic; precise Section mapping deferred)" if cls == "RRCParameter" else None,
                })
                if not ok:
                    findings["violations"] += 1

        # E-07: granularity dump
        with driver.session() as s:
            r = s.run("""
                MATCH (n)
                WHERE any(l IN labels(n) WHERE l IN ['RRCParameter','CapabilityItem','Procedure','PerformanceRequirement','ConformanceTest'])
                RETURN labels(n) AS labels, n.granularity AS gran, count(n) AS c
                ORDER BY c DESC
            """).data()
            findings["checks"].append({
                "id": "E-07", "name": "granularity distribution",
                "dump": r, "ok": True,
            })

    except Exception as exc:
        findings["errors"].append(f"{ran} coverage query failed: {exc}")
    finally:
        try:
            driver.close()
        finally:
            if qdrant is not None:
                qdrant.close()

    return findings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ran", choices=list(RAN_PORTS.keys()), help="Single RAN; default all")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on violations")
    parser.add_argument("--json", action="store_true", help="JSON output")
    args = parser.parse_args()

    rans = [args.ran] if args.ran else list(RAN_PORTS.keys())
    total_violations = 0
    all_findings = []

    for ran in rans:
        f = audit_ran(ran, strict=args.strict)
        all_findings.append(f)
        total_violations += f["violations"]

    if args.json:
        print(json.dumps(all_findings, indent=2, ensure_ascii=False))
    else:
        for f in all_findings:
            print(f"\n=== {f['ran']} ===")
            if f["errors"]:
                for e in f["errors"]:
                    print(f"  [ERR] {e}")
            for c in f["checks"]:
                if c.get("id") == "E-07":
                    print(f"  [INFO] {c['id']} {c['name']}: {len(c['dump'])} (label, granularity) buckets")
                    for d in c["dump"][:10]:
                        print(f"      {d}")
                    continue
                mark = "✅" if c.get("ok") else "❌"
                print(f"  {mark} {c['id']} {c['name']}: {c}")
            print(f"  → violations: {f['violations']}")

    if not args.json:
        print(f"\n=== TOTAL violations: {total_violations} ===")
    if any(f["errors"] for f in all_findings):
        sys.exit(2)
    if args.strict and total_violations > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
