#!/usr/bin/env python3
"""Resolution content → exact source-fenced Qdrant generation.

Spec: docs/tsg/RAN/email/RAN5/phase-3/design-spec/hard_anchor_spec.md
Ontology: Resolution.resolutionId, content and Agreement kind are the source contract.
Cycle: E-3 source generation synchronization.
Usage: python3 scripts/tsg/RAN/email/RAN5/phase-3/qdrant/01_load_resolution_chunks.py [--estimate] [--recreate] [--prune-absent]
LLM calls: zero. New embeddings use the pinned local collection encoder.

The common reconciler archives changed points and their vectors, checks positive
coverage and source stability, then prunes obsolete points. All write runs use
this complete-generation contract; the historical flags remain accepted.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

__version__ = "2.0.0"
ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common.resolution_vectors import projection, read_source, reconcile  # noqa: E402

WG = "RAN5"


def run(estimate: bool, recreate: bool = False, prune_absent: bool = False):
    if estimate:
        rows = read_source(WG)
        expected = projection(rows)
        report = dict(wg=WG, sourceResolutions=len(rows), expectedPoints=len(expected),
                      tokens=sum(p["tokenLen"] for p in expected.values()), embeddingsCalled=0)
        print(json.dumps(report, ensure_ascii=False))
        return report
    return reconcile(WG, apply=True)


def main():
    parser = argparse.ArgumentParser(description="Journalled exact Resolution vector generation")
    parser.add_argument("--estimate", action="store_true", help="Count current source chunks without embeddings or vector writes")
    parser.add_argument("--recreate", action="store_true", help="Synchronize the complete current source generation")
    parser.add_argument("--prune-absent", action="store_true", help="Accepted compatibility flag; complete-generation synchronization always prunes after verification")
    args = parser.parse_args()
    run(estimate=args.estimate, recreate=args.recreate, prune_absent=args.prune_absent)


if __name__ == "__main__":
    main()
