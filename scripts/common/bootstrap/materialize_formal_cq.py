#!/usr/bin/env python3
"""materialize_formal_cq.py — authored CQ 정본을 기존 검증기의 입력 위치에 놓는다.

Spec: scripts/common/bootstrap/seeds/formal-cq/README.md.
Ontology: 질문·Cypher·expected·판정술어를 그대로 보존한다.
Cycle: source-only 설치의 Phase-1~9 검증 입력 준비.
배경: 실행 로그에 있던 설계 정의를 실행 결과와 분리한 정본으로 승격한다.
사용: python scripts/common/bootstrap/materialize_formal_cq.py --wg RAN1
LLM 호출: 0건. 네트워크·DB 접근 없음.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common/common'))
import axis  # noqa: E402

SEEDS = Path('scripts/common/bootstrap/seeds/formal-cq')
INDEX = SEEDS / 'provenance.json'
WGS = tuple(f'RAN{i}' for i in range(1, 6)) + ('TSG_RAN',)
MEASURED_FIELDS = {'stats', 'totalPoints', 'neo4j_uri'}
DELEGATED = {('RAN1', 4): 'scripts/tsg/RAN/formal/RAN1/phase-4/validation/01_create_cq_dataset.py:build_dataset'}


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def safe_path(root: Path, relative: str | Path) -> Path:
    relative = Path(relative)
    if relative.is_absolute() or '..' in relative.parts:
        raise ValueError(f'저장소 상대경로가 필요합니다: {relative}')
    path = root / relative
    if path.is_symlink() or any(p.is_symlink() for p in path.parents if p != root.parent):
        raise ValueError(f'CQ 입력의 symlink를 거절합니다: {relative}')
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'저장소 밖 CQ 입력: {relative}')
    return path


def catalog(root: Path, *, index_raw: bytes | None = None) -> tuple[dict, dict[str, tuple[dict, bytes]]]:
    index = json.loads(safe_path(root, INDEX).read_bytes() if index_raw is None else index_raw)
    if index.get('schema') != 1 or index.get('classification') != 'authored_competency_question_contracts':
        raise ValueError('지원하는 authored CQ provenance가 아닙니다')
    expected = {(wg, phase) for wg in WGS for phase in (range(1, 10) if wg != 'TSG_RAN' else (9,))}
    actual = set()
    loaded = {}
    for entry in index.get('definitions', []):
        key = (entry.get('wg'), entry.get('phase'))
        if key not in expected or key in actual:
            raise ValueError(f'CQ 정본의 중복/범위 오류: {key}')
        if entry.get('existing_producer') != DELEGATED.get(key):
            raise ValueError(f'CQ 기존 생산자 위임 계약 불일치: {key}')
        actual.add(key)
        relative = (SEEDS / key[0] / f'phase-{key[1]}.json').as_posix()
        if entry.get('path') != relative:
            raise ValueError('CQ 정본 경로와 WG/phase가 다릅니다')
        raw = safe_path(root, relative).read_bytes()
        if sha(raw) != entry.get('sha256'):
            raise ValueError(f'CQ 정본 SHA 불일치: {relative}')
        value = json.loads(raw)
        field = entry.get('question_field')
        if field not in ('questions', 'cqs') or set(value) - {'metadata', field}:
            raise ValueError(f'CQ 정의와 결과가 섞인 구조: {relative}')
        questions = value.get(field)
        if not isinstance(questions, list) or not questions or any(not isinstance(q, dict) for q in questions):
            raise ValueError(f'CQ 문항 배열이 없습니다: {relative}')
        if len(questions) != entry.get('question_count') or sha(canonical(questions)) != entry.get('questions_sha256'):
            raise ValueError(f'CQ 질문·기대값 계약 불일치: {relative}')
        metadata = value.get('metadata', {})
        if not isinstance(metadata, dict):
            raise ValueError(f'CQ metadata 객체가 아닙니다: {relative}')
        if MEASURED_FIELDS & metadata.keys():
            raise ValueError(f'CQ 정본에 호스트/측정 metadata가 있습니다: {relative}')
        loaded[relative] = (entry, raw)
    if actual != expected or len(loaded) != index.get('definition_count') or sum(e['question_count'] for e, _ in loaded.values()) != index.get('question_count'):
        raise ValueError('CQ 정본 범위가 완전하지 않습니다')
    return index, loaded


def atomic_bytes(path: Path, raw: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f'.{path.name}.', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def materialize(root: Path, wg: str) -> dict:
    if wg not in WGS:
        raise ValueError(f'지원 범위 밖 WG: {wg}')
    scope_path = safe_path(root, 'logs/common/bootstrap/scope.json')
    scope_raw = scope_path.read_bytes()
    scope = json.loads(scope_raw)
    if wg not in scope.get('wgs', []):
        raise ValueError(f'선택 범위 밖 WG: {wg}')
    index_raw = safe_path(root, INDEX).read_bytes()
    _, definitions = catalog(root, index_raw=index_raw)
    receipt_path = safe_path(root, f'logs/common/bootstrap/inputs/formal-cq-{wg}.json')
    previous = json.loads(receipt_path.read_text(encoding='utf-8')) if receipt_path.exists() else {}
    if previous and (previous.get('schema') != 1 or previous.get('wg') != wg or
                     previous.get('classification') != 'materialized_authored_definitions'):
        raise ValueError('CQ 기존 관리 검증 기록의 WG/형식이 다릅니다')
    managed = {e['path']: e['sha256'] for e in previous.get('files', [])}
    writes = []
    preimages = {}
    delegated = []
    # 모든 대상과 기존 바이트를 먼저 확인한다. 모든 대상의 검증이 끝난 뒤에 완료 상태를 기록한다.
    for entry, raw in definitions.values():
        if entry['wg'] != wg:
            continue
        target = axis.tree_path('logs', wg=wg, phase=entry['phase'], root=root) / 'cq_test_dataset.json'
        relative = target.relative_to(root).as_posix()
        target = safe_path(root, relative)
        if entry.get('existing_producer'):
            delegated.append({'path': relative, 'producer': entry['existing_producer'],
                              'questions_sha256': entry['questions_sha256']})
            continue
        existing = target.read_bytes() if target.exists() else None
        if existing is not None and existing != raw and sha(existing) != managed.get(relative):
            raise ValueError(f'관리되지 않은 기존 CQ 입력을 보존합니다: {relative}')
        preimages[target] = existing
        writes.append((target, raw))
    files = [{'path': p.relative_to(root).as_posix(), 'sha256': sha(raw)} for p, raw in writes]
    receipt = {'schema': 1, 'wg': wg, 'classification': 'materialized_authored_definitions',
               'scope_sha256': sha(scope_raw), 'provenance_sha256': sha(index_raw),
               'files': files, 'delegated_to_existing_producer': delegated,
               'status': 'definitions_ready', 'validation_results_included': False}
    for target, raw in writes:
        safe_path(root, target.relative_to(root))
        existing = target.read_bytes() if target.exists() else None
        if existing != preimages[target]:
            raise ValueError(f'준비 중 CQ 입력이 변경되었습니다: {target.relative_to(root)}')
        if existing != raw:
            atomic_bytes(target, raw)
    atomic_bytes(receipt_path, json.dumps(receipt, ensure_ascii=False, indent=2).encode('utf-8') + b'\n')
    return receipt


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--wg', choices=WGS, required=True)
    args = parser.parse_args(argv)
    try:
        receipt = materialize(ROOT, args.wg)
        print(f"READY: {args.wg} CQ definitions {len(receipt['files'])}, existing producer {len(receipt['delegated_to_existing_producer'])}; validation remains pending")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'FAIL: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
