#!/usr/bin/env python3
"""initialize_fresh_contract.py — 새 설치의 E-1·E-3 계약 CLI.

Spec: hard_anchor_spec §8 및 email_ontology_specs §3.5.
Ontology: easy ANCHORS 보존과 실제 Section KG∩VDB 커버리지.
Cycle: CQ 준비 → E-1 최초 기준 → E-3 측정 저장.
배경: 설치기 잠금 안에서 최초 측정을 변경 없이 보존한다.
사용: --wg RAN1 --phase prepare|baseline|cr-probe|coverage.
LLM 호출: 없음. 로컬 DB 읽기 전용 측정.
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fresh_contract as contract
from bootstrap_runtime import bootstrap_lock, Refused


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wg', required=True, choices=[f'RAN{n}' for n in range(1, 6)])
    parser.add_argument('--phase', required=True, choices=('prepare', 'baseline', 'cr-probe', 'coverage'))
    args = parser.parse_args()
    try:
        with bootstrap_lock(contract.ROOT):
            {'prepare': contract.prepare, 'baseline': contract.baseline, 'cr-probe': contract.seal_cr_probe,
             'coverage': contract.seal_coverage}[args.phase](args.wg)
    except (Refused, OSError, KeyError, ValueError) as exc:
        print('ABORT: ' + str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
