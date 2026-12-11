#!/usr/bin/env python3
"""Audit/apply the journalled exact Resolution-to-Qdrant source projection.

Spec: docs/tsg/RAN/email/RAN2/phase-3/design-spec/hard_anchor_spec.md
Ontology: Resolution identity/content projection, canonical local vector space.
Cycle: ontology source-grounded generation reconciliation.
Usage: python3 scripts/common/ontology/reconcile_resolution_vectors.py [--apply] [--wg RAN2]
LLM calls: zero; new embeddings use only the declared local encoder.
"""
import argparse
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common.resolution_vectors import reconcile, reconcile_anchors  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--anchors-only", action="store_true",
                        help="Refresh Resolution email candidates from the verified vector generation")
    parser.add_argument("--wg", action="append", choices=[f"RAN{i}" for i in range(1, 6)])
    args = parser.parse_args()
    for wg in args.wg or [f"RAN{i}" for i in range(1, 6)]:
        (reconcile_anchors if args.anchors_only else reconcile)(wg, apply=args.apply)


if __name__ == "__main__":
    main()
