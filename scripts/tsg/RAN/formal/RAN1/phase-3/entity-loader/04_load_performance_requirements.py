#!/usr/bin/env python3
"""04_load_performance_requirements.py — RAN4 38.133/38.101-x perf req variable item-level 적재 (TEvaluate_*, DLTM 등).

Spec: docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md §Step 8 (Entity Layer v3.0)
Ontology: ontology/schema/tdoc-ontology.ttl (현재 스키마의 owl:versionInfo 참조)

5 RAN entity-loader 35 스크립트 중 하나. 본 스크립트는 thin wrapper —
모든 추출/적재 로직은 scripts/common/ontology/entity_loader_common.py
에 위치. RAN-specific 차이는 RAN_CONFIGS['RAN1'] lookup.

LLM 호출: 0건.

사용:
  python3 scripts/tsg/RAN/formal/RAN1/phase-3/entity-loader/04_load_performance_requirements.py [--dry-run]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / "scripts" / "common" / "ontology"))

from entity_loader_common import (  # noqa: E402
    LoaderReport,
    iso_now,
    write_report,
)


RAN = "RAN1"
ENTITY_CLASS = "PerformanceRequirement"


def main(dry_run: bool = False) -> int:
    report = LoaderReport(ran=RAN, entity_class=ENTITY_CLASS, in_scope=False,
                          skipped_reason="RAN1 not in scope for PerformanceRequirement (Spec §Step 8 §2)",
                          started_at=iso_now())
    report.ended_at = iso_now()
    if dry_run:
        print(f"[DRY-RUN] {RAN} {ENTITY_CLASS}: {report.skipped_reason}")
        return 0
    out = write_report(report)
    print(f"[SKIP] {RAN} {ENTITY_CLASS}: out of scope per Spec — report at {out}")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    sys.exit(main(dry_run=args.dry_run))
