#!/usr/bin/env python3
"""01_load_rrc_parameters.py — ASN.1 IE (RRC + interface IE) item-level 적재. Qdrant ASN.1 chunks → :RRCParameter Neo4j 노드.

Spec: docs/tsg/RAN/formal/RAN3/phase-3/design-spec/tdoc_ontology_specs(TS).md §Step 8 (Entity Layer v3.0)
Ontology: ontology/schema/tdoc-ontology.ttl (현재 스키마의 owl:versionInfo 참조)

5 RAN entity-loader 35 스크립트 중 하나. 본 스크립트는 thin wrapper —
모든 추출/적재 로직은 scripts/common/ontology/entity_loader_common.py
에 위치. RAN-specific 차이는 RAN_CONFIGS['RAN3'] lookup.

LLM 호출: 0건.

사용:
  python3 scripts/tsg/RAN/formal/RAN3/phase-3/entity-loader/01_load_rrc_parameters.py [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / "scripts" / "common" / "ontology"))

from entity_loader_common import (  # noqa: E402
    RAN_CONFIGS,
    LoaderReport,
    get_neo4j,
    get_qdrant,
    iso_now,
    load_entities,
    write_report,
    CYPHER_LOAD_RRC_PARAMETER,
    extract_rrc_parameters,
)


RAN = "RAN3"
ENTITY_CLASS = "RRCParameter"


def main(dry_run: bool = False) -> int:
    cfg = RAN_CONFIGS[RAN]
    report = LoaderReport(ran=RAN, entity_class=ENTITY_CLASS, in_scope=True,
                          started_at=iso_now())

    if not cfg.asn1_collection:
        report.skipped_reason = f"{RAN} has no ASN.1 collection (cfg.asn1_collection is None)"
        report.ended_at = iso_now()
        write_report(report)
        print(f"[SKIP] {RAN} {ENTITY_CLASS}: no ASN.1 collection")
        return 0

    client = get_qdrant(cfg)
    try:
        # 읽을 컬렉션이 없으면 SDK 404 로 죽기 전에 원인을 알리고, Neo4j·보고서를 쓰기 전에 멈춘다.
        if not client.collection_exists(cfg.asn1_collection):
            print(f"[ERROR] {RAN} {ENTITY_CLASS}: Qdrant collection '{cfg.asn1_collection}' not found at "
                  f"{cfg.qdrant_host}:{cfg.qdrant_port}; build it first (bootstrap stage p7.aux, apply_p1_to_wg.py). "
                  f"Nothing was written.", file=sys.stderr)
            return 1
        print(f"[{RAN}] {ENTITY_CLASS}: extracting from Qdrant…")
        extracted = list(extract_rrc_parameters(client, cfg.asn1_collection))
        report.extracted = len(extracted)
        print(f"[{RAN}] {ENTITY_CLASS}: extracted {len(extracted)} records")
    finally:
        client.close()

    rows = [
        {
            "ie_name": r.ie_name,
            "spec_number": r.spec_number,
            "ie_kind": r.ie_kind,
            "release": r.release,
            "asn1_chunk_id": r.asn1_chunk_id,
            "is_capability_composite": r.is_capability_composite,
            "section_id": r.section_id,
        }
        for r in extracted
        if r.spec_number and r.ie_name
    ]

    if dry_run:
        print(f"[DRY-RUN] {RAN} {ENTITY_CLASS}: would load {len(rows)} rows. Sample: {rows[:2]}")
        return 0

    driver = get_neo4j(cfg)
    try:
        res = load_entities(driver, CYPHER_LOAD_RRC_PARAMETER, rows)
        report.loaded = res["requested"]
        report.links = {"definedInSection": res}
        print(f"[OK] {RAN} {ENTITY_CLASS}: loaded {res['requested']} Neo4j nodes, "
              f"definedInSection {res['linked']}/{res['requested']} (port {cfg.neo4j_port})")
    finally:
        driver.close()

    report.ended_at = iso_now()
    out = write_report(report)
    print(f"[OK] {RAN} {ENTITY_CLASS}: report at {out}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    sys.exit(main(dry_run=args.dry_run))
