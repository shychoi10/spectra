#!/usr/bin/env python3
"""prepare_phase1_counts.py — 새 설치의 Phase-1 원본 자료 기준의 예상 건수 계약을 만든다.

Spec: 각 WG Phase-1 Step 7 §6·§11 및 공통 phase1_count_contract.
Ontology: 기존 11개 클래스 계수·신원·정규화 규칙을 보존한다.
Cycle: 회의 원본 자료·회사 정규화 → 기대수 확정 → JSON-LD 생성·검증.
배경: 개발 스냅샷 계수 대신 선택한 새 원본 자료를 검증 기준으로 사용한다.
사용: python3 scripts/common/bootstrap/prepare_phase1_counts.py --wg RAN1 --scope-file logs/common/bootstrap/scope.json
LLM 호출: 없음. 파일 읽기·계약 생성만 수행하며 DB·네트워크 접근 없음.
"""
import argparse
from pathlib import Path
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
from phase1_count_contract import Refused, prepare, read, source_identity  # noqa: E402
from agenda_source_supplements import prepare_source_ledger  # noqa: E402
from bootstrap_runtime import bootstrap_lock  # noqa: E402


def prepare_agendas(root, wg, scope_file, *, allow_create=True):
    """Bind report-only parent agendas to the selected promotion receipt."""
    root = Path(root)
    if wg != 'RAN1':
        raise Refused('원문 의제 보충 준비는 RAN1 단계에서 수행한다')
    before, _ = source_identity(root, wg, scope_file)
    receipt = read(root, root / f'logs/common/bootstrap/inputs/meetings-{wg}.json')
    result = prepare_source_ledger(root, wg, {row['meeting_id'] for row in receipt['meetings']},
                                   expected_inputs=before['sources'], allow_create=allow_create)
    after, _ = source_identity(root, wg, scope_file)
    if any(after['sources'].get(name) != sha for name, sha in before['sources'].items()):
        raise Refused('Phase-1 의제 근거 준비 중 승격 원본 자료가 변경됐다')
    return result


def prepare_counts(root, wg, scope_file):
    """Validate prepared source closure before sealing the original WG counts."""
    if wg == 'RAN1':
        prepare_agendas(root, wg, scope_file, allow_create=False)
    return prepare(root, wg, scope_file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wg', required=True, choices=[f'RAN{i}' for i in range(1, 6)])
    parser.add_argument('--scope-file', type=Path, required=True)
    parser.add_argument('--source-only', action='store_true', help='RAN1 원문 의제 목록만 준비한다')
    args = parser.parse_args()
    try:
        with bootstrap_lock(ROOT):
            if args.source_only:
                result = prepare_agendas(ROOT, args.wg, args.scope_file)
                print(f"Source agenda ledger prepared: {result['ledger']}")
                return 0
            result = prepare_counts(ROOT, args.wg, args.scope_file)
        print(f"Phase-1 source expected counts sealed: {args.wg} {result['expected_counts']}")
        return 0
    except (Refused, OSError, ValueError, KeyError) as exc:
        print('FAIL: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
