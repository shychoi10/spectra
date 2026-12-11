#!/usr/bin/env python3
"""Compatibility entry point for source-reviewed Feature loading.

Spec: docs/common/process/spectra_operations_rulebook.md §3/§4
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: source validation → full preimage → scoped transaction → invariants.
사용: python3 scripts/common/ontology/load_feature_instances_neo4j.py [--apply]
LLM 호출: 없음
"""
from __future__ import annotations
import argparse
from load_feature_grounding import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.apply and args.dry_run:
        parser.error('--apply and --dry-run are mutually exclusive')
    run(apply=args.apply)


if __name__ == '__main__':
    main()
