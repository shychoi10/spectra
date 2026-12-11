#!/usr/bin/env python3
"""06_load_features.py — 원문 근거 manifest → Feature·capability encoding·근거 assertion의 트랜잭션 적재.

Spec: docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md §Step 8 (Entity Layer v3.0)
Ontology: ontology/schema/tdoc-ontology.ttl (현재 스키마의 owl:versionInfo 참조)

원문 SHA·인용·endpoint를 검증하고 전체 before-image journal을 보존한다.
공통 적재 구현은 scripts/common/ontology/load_feature_grounding.py.

LLM 호출: 0건.

사용:
  python3 scripts/tsg/RAN/formal/RAN1/phase-3/entity-loader/06_load_features.py [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / "scripts" / "common" / "ontology"))



RAN = "RAN1"
ENTITY_CLASS = "Feature"


def main(dry_run: bool = False) -> int:
    from load_feature_grounding import load_manifest, run
    if dry_run:
        manifest, fragments, _ = load_manifest()
        if manifest.get('reviewStatus') == 'awaiting_local_review':
            print(f"[AWAITING_LOCAL_REVIEW] {RAN} Feature: supply reviewed evidence from this PC's fresh sources. No graph writes.")
            return 0
        print(f"[DRY-RUN] {RAN}: reviewed assertions={len(manifest['assertions'])}, source fragments={len(fragments)}")
        return 0
    run(wg=RAN, apply=True)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    sys.exit(main(dry_run=args.dry_run))
