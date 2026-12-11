#!/usr/bin/env python3
"""99_run_all.py — Phase-3 Step 8 entity-loader 01~06 순차 실행 (orchestrator).

Spec: docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md §Step 8 (Entity Layer v3.0)
Ontology: ontology/schema/tdoc-ontology.ttl (현재 스키마의 owl:versionInfo 참조)

같은 디렉토리의 01~06 을 하위 프로세스로 차례로 부른다. 하나가 실패해도 나머지를 계속 부르고,
실패가 있으면 마지막으로 실패한 스크립트의 종료 코드로 끝난다. --dry-run 은 각 스크립트에 그대로 넘긴다.

LLM 호출: 0건.

사용:
  python3 scripts/tsg/RAN/formal/RAN1/phase-3/entity-loader/99_run_all.py [--dry-run]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


RAN = "RAN1"

LOADER_SCRIPTS = [
    "01_load_rrc_parameters.py",
    "02_load_capability_items.py",
    "03_load_procedures.py",
    "04_load_performance_requirements.py",
    "05_load_conformance_tests.py",
    "06_load_features.py",
]


def main(dry_run: bool = False) -> int:
    here = Path(__file__).resolve().parent
    exit_code = 0
    print(f"=== {RAN} entity-loader orchestration (Spec §Step 8) ===")
    for script in LOADER_SCRIPTS:
        path = here / script
        if not path.exists():
            print(f"[ERR] missing: {path}")
            exit_code = 1
            continue
        cmd = [sys.executable, str(path)]
        if dry_run:
            cmd.append("--dry-run")
        print(f"\n[RUN] {script}")
        try:
            r = subprocess.run(cmd, check=False)
        except OSError as error:
            print(f"[ERR] {script} could not start: {error}")
            exit_code = 1
            continue
        if r.returncode != 0:
            print(f"[ERR] {script} returned {r.returncode}")
            exit_code = r.returncode
    print(f"\n=== {RAN} entity-loader orchestration complete (exit={exit_code}) ===")
    return exit_code


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    sys.exit(main(dry_run=args.dry_run))
