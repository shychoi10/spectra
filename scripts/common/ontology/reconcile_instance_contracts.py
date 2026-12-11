#!/usr/bin/env python3
"""reconcile_instance_contracts.py — 정본과 배포된 식별자·관계 역할을 대조한다.

Spec: ontology/schema/tdoc-ontology.ttl, 각 WG phase-1 적재기의 source-first 규칙.
Ontology: https://w3id.org/spectra
Cycle: 정본·배포 인스턴스 계약 검증.
배경: MERGE로 남은 옛 역간선과 이름 별칭을 실제 원본 자료의 선언으로 정합화한다.
사용: python3 scripts/common/ontology/reconcile_instance_contracts.py [--apply]
LLM 호출: 없음.

기본은 읽기 전용이다. 쓰기 전 원상 복원에 필요한 값·간선 속성을 보고서에
기록하고, WG별 트랜잭션 안에서 다시 읽어 계획 이후의 변경을 검사한다.
재실행 가능한 운영 정합화와 회귀 검증을 위해 보존한다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS
import yaml

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts" / "common"))
sys.path.insert(0, str(ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
from common import axis, credentials  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
from json_stream import iter_array  # noqa: E402
from ontology.entity_loader_common import extract_release_from_ie_name  # noqa: E402

FEATURE_QUERY = """
MATCH (f:Feature)
RETURN f.name AS name, f.featureName AS featureName,
       f.introducedInRelease AS introducedInRelease
ORDER BY name
"""
REVISION_QUERY = """
MATCH (t:Tdoc)-[r:IS_REVISION_OF]->(p:Tdoc)
WITH t, collect({id: p.id, properties: properties(r)}) AS edges,
     collect(DISTINCT p.id) AS targets
WHERE size(targets) > 1
RETURN t.id AS id, t.tdocNumber AS number, t._isRevisionOf AS declared,
       edges ORDER BY id
"""
SUMMARY_QUERY = """
MATCH (s:Summary)-[r]->(target)
WHERE type(r) IN ['MADE_AT', 'RESOLUTION_BELONGS_TO']
RETURN elementId(s) AS subject, labels(s) AS labels, properties(s) AS subjectProperties,
       elementId(r) AS edge, type(r) AS relation, properties(r) AS properties,
       elementId(target) AS target, labels(target) AS targetLabels,
       properties(target) AS targetProperties
ORDER BY subject, relation, target, edge
"""
LEGACY_PACK_QUERY = """
MATCH (c:CR) WHERE c.crPackId IS NOT NULL
RETURN elementId(c) AS subject, c.id AS id, c.crPackId AS value,
       c.legacyCrPackReference AS preserved,
       [(c)-[:BELONGS_TO_CR_PACK]->(p:CRPack) | p.crPackId] AS linked
ORDER BY subject
"""
IE_RELEASE_QUERY = """
MATCH (n:RRCParameter)
RETURN elementId(n) AS subject, n.ieName AS name, n.specNumber AS specNumber,
       n.release AS release
ORDER BY subject
"""


def references(value) -> list[str]:
    values = value if isinstance(value, list) else [value]
    return sorted({v.get("@id") if isinstance(v, dict) else v for v in values if v})


def plan_features(rows: list[dict], catalog: dict[str, str]) -> list[dict]:
    if not rows:
        raise ValueError("Feature 검사 대상이 없습니다")
    names = [r["name"] for r in rows]
    if len(set(names)) != len(names) or set(names) != set(catalog):
        raise ValueError("Feature 이름 집합이 카탈로그와 다릅니다")
    changes = []
    for r in rows:
        name = r["name"]
        if r["introducedInRelease"] != catalog[name]:
            raise ValueError(f"Feature release와 카탈로그가 다릅니다: {name}")
        if r["featureName"] not in (None, name):
            raise ValueError(f"Feature 이름과 별칭이 충돌합니다: {name}")
        if r["featureName"] is None:
            changes.append({"name": name, "featureName": name})
    return changes


def plan_revisions(rows: list[dict], sources: dict[str, dict]) -> list[dict]:
    changes = []
    for r in rows:
        source = sources.get(r["id"])
        if source is None:
            raise ValueError(f"개정 관계의 원본 JSON-LD가 없습니다: {r['id']}")
        declared = references(source.get("isRevisionOf"))
        if len(declared) != 1 or references(r["declared"]) != declared:
            raise ValueError(f"원본 자료와 배포 선언이 다르거나 단일 개정이 아닙니다: {r['id']}")
        if declared[0] not in {e["id"] for e in r["edges"]}:
            raise ValueError(f"정본 개정 타깃이 배포 간선에 없습니다: {r['id']}")
        remove = [e for e in r["edges"] if e["id"] != declared[0]]
        changes.append({"id": r["id"], "keep": declared[0], "remove": remove})
    return changes


def plan_semantic_repairs(state: dict) -> dict:
    """Keep document roles, pack references and ASN.1 suffix releases distinct."""
    result = {"summary_edges": [], "legacy_pack_references": [], "ie_releases": []}
    roles = {"MADE_AT": ("PRESENTED_AT", "Meeting"),
             "RESOLUTION_BELONGS_TO": ("BELONGS_TO", "AgendaItem")}
    for row in state["summary_edges"]:
        new_relation, target_class = roles[row["relation"]]
        if "Resolution" in row["labels"] or target_class not in row["targetLabels"]:
            raise ValueError("Summary의 문서 역할 또는 관계 타깃을 확인해야 합니다")
        result["summary_edges"].append({**row, "new_relation": new_relation})
    for row in state["legacy_pack_references"]:
        if row["preserved"] not in (None, row["value"]):
            raise ValueError("기존 CR Pack 원값 보존 필드가 충돌합니다")
        result["legacy_pack_references"].append(row)
    for row in state["ie_releases"]:
        expected = extract_release_from_ie_name(row["name"] or "")
        if expected is None or row["release"] == expected:
            continue
        legacy = "Rel-v" + row["name"].rsplit("-v", 1)[-1]
        if row["release"] not in (None, legacy):
            raise ValueError(f"IE release가 이름 접미사에서 읽은 판본과 충돌합니다: {row['name']}")
        result["ie_releases"].append({**row, "expected": expected})
    return result


def read_state(session) -> dict:
    revisions = [dict(r) for r in session.run(REVISION_QUERY)]
    for row in revisions:
        row["edges"].sort(key=lambda e: (e["id"], json.dumps(e["properties"], sort_keys=True)))
    return {"features": [dict(r) for r in session.run(FEATURE_QUERY)],
            "revisions": revisions,
            "summary_edges": [dict(r) for r in session.run(SUMMARY_QUERY)],
            "legacy_pack_references": [dict(r) for r in session.run(LEGACY_PACK_QUERY)],
            "ie_releases": [dict(r) for r in session.run(IE_RELEASE_QUERY)]}


def source_nodes(wg: str, wanted: set[str]) -> dict[str, dict]:
    if not wanted:
        return {}
    path = axis.tree_path("ontology_instances", wg=wg, phase=1) / "tdocs.jsonld"
    found = {}
    for node in iter_array(path, "@graph"):
        if node.get("@id") in wanted:
            if node["@id"] in found:
                raise ValueError(f"원본 JSON-LD의 개체 ID가 중복됩니다: {node['@id']}")
            found[node["@id"]] = node
    return found


def apply_plan(driver, before: dict, changes: dict) -> dict:
    with driver.session() as session, session.begin_transaction() as tx:
        if read_state(tx) != before:
            raise ValueError("계획 후 DB 상태가 바뀌었습니다. 새 dry-run이 필요합니다")
        features = tx.run("""
            UNWIND $rows AS row
            MATCH (f:Feature {name: row.name})
            SET f.featureName = row.featureName
            RETURN count(f) AS count
        """, rows=changes["features"]).single()["count"]
        removed = 0
        for row in changes["revisions"]:
            removed += tx.run("""
                MATCH (t:Tdoc {id: $id})-[r:IS_REVISION_OF]->(p:Tdoc)
                WHERE p.id IN $remove
                DELETE r RETURN count(r) AS count
            """, id=row["id"], remove=[e["id"] for e in row["remove"]]).single()["count"]
        if features != len(changes["features"]) or removed != sum(len(r["remove"]) for r in changes["revisions"]):
            raise ValueError("계획과 실제 변경 건수가 다릅니다")
        migrated = 0
        for row in changes["summary_edges"]:
            new_type = row["new_relation"]  # fixed allowlist from plan_semantic_repairs
            if new_type not in {"PRESENTED_AT", "BELONGS_TO"}:
                raise ValueError("지원하지 않는 Summary 관계입니다")
            existing = [dict(r["props"]) for r in tx.run(
                f"MATCH (s)-[r:{new_type}]->(t) WHERE elementId(s)=$subject AND elementId(t)=$target RETURN properties(r) AS props",
                subject=row["subject"], target=row["target"])]
            if len(existing) > 1 or any(k in p and p[k] != v for p in existing
                                        for k, v in row["properties"].items()):
                raise ValueError("Summary의 기존 정본 간선 속성이 충돌합니다")
            migrated += tx.run(
                f"MATCH (s)-[r]->(t) WHERE elementId(r)=$edge MERGE (s)-[n:{new_type}]->(t) SET n += $props DELETE r RETURN count(r) AS count",
                edge=row["edge"], props=row["properties"]).single()["count"]
        packs = tx.run("""
            UNWIND $rows AS row MATCH (c:CR) WHERE elementId(c)=row.subject
            SET c.legacyCrPackReference=row.value REMOVE c.crPackId
            RETURN count(c) AS count
        """, rows=changes["legacy_pack_references"]).single()["count"]
        releases = tx.run("""
            UNWIND $rows AS row MATCH (n:RRCParameter) WHERE elementId(n)=row.subject
            SET n.release=row.expected RETURN count(n) AS count
        """, rows=changes["ie_releases"]).single()["count"]
        if (migrated, packs, releases) != tuple(len(changes[k]) for k in
                ("summary_edges", "legacy_pack_references", "ie_releases")):
            raise ValueError("의미 역할 정합화 건수가 계획과 다릅니다")
        after = read_state(tx)
        if after["revisions"] or any(r["featureName"] != r["name"] for r in after["features"]):
            raise ValueError("정합화 후 계약 위반이 남았습니다")
        if any(plan_semantic_repairs(after).values()):
            raise ValueError("정합화 후 의미 역할 위반이 남았습니다")
        tx.commit()
    return {"features_updated": features, "stale_revision_edges_removed": removed,
            "summary_edges_migrated": migrated, "pack_references_preserved": packs,
            "ie_releases_corrected": releases,
            "after": after}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wg", choices=axis.wgs_of("RAN"), action="append")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--output", type=Path, default=axis.tree_path("logs", head="build") /
                    "ontology" / "instance_contract_reconciliation.json")
    args = ap.parse_args()
    catalog = yaml.safe_load((ROOT / "ontology" / "config" / "feature_catalog.yaml").read_text())
    names = {f["name"]: f["introduced_in_release"] for f in catalog["features"]}
    report = {"mode": "apply" if args.apply else "dry-run", "workgroups": []}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    def save():
        write_text_atomic(args.output, json.dumps(report, ensure_ascii=False, indent=2))
    for wg in args.wg or axis.wgs_of("RAN"):
        driver = GraphDatabase.driver(axis.bolt_uri(wg), auth=credentials.neo4j_auth())
        try:
            with driver.session(default_access_mode=READ_ACCESS) as session:
                before = read_state(session)
            sources = source_nodes(wg, {r["id"] for r in before["revisions"]})
            changes = {"features": plan_features(before["features"], names),
                       "revisions": plan_revisions(before["revisions"], sources),
                       **plan_semantic_repairs(before)}
            row = {"wg": wg, "before": before, "changes": changes, "applied": False}
            report["workgroups"].append(row)
            save()
            if args.apply:
                row["result"] = apply_plan(driver, before, changes)
                row["applied"] = True
                save()
            print(json.dumps({"wg": wg, "feature_updates": len(changes["features"]),
                              "revision_subjects": len(changes["revisions"]),
                              "semantic_changes": {k: len(changes[k]) for k in
                                  ("summary_edges", "legacy_pack_references", "ie_releases")},
                              "applied": row["applied"]}, ensure_ascii=False))
        except Exception as exc:
            report["error"] = {"wg": wg, "message": str(exc)}
            save()
            raise
        finally:
            driver.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
