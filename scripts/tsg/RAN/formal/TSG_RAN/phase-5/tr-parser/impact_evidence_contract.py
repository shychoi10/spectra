#!/usr/bin/env python3
"""impact_evidence_contract.py — TSG_RAN fresh 증거팩의 입력·범위·SHA 인계 계약.

Spec: docs/common/process/internal_deployment_readiness.md 원본 자료 재구축.
Ontology: 기존 TopicalCandidate 판정과 JSON-LD 속성을 유지한다.
Cycle: Phase-7/9 local VDB → Phase-5 증거/집계/판정/직렬화.
배경: 이전 로그 폴더의 팩이 현재 TR 범위와 섞이지 않도록 실제 생산 manifest만 소비한다.
사용: 03/04/05/06에서 import. 독립 실행 단계가 아니다.
LLM 호출: 없음. 파일 해시와 범위만 검사한다.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def parsed_path(root: Path) -> Path:
    return root / 'ontology/output/tsg/RAN/formal/parsed_tr/TSG_RAN/tr_documents.json'


def source_snapshot(root: Path, path: Path) -> tuple[bytes, dict]:
    if (path.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or not path.is_file()
            or any(parent.is_symlink() for parent in path.parents if parent != root and parent.is_relative_to(root))):
        raise ValueError('TSG_RAN 입력/팩의 파일 경로가 안전하지 않음')
    data = path.read_bytes()
    return data, {'path': path.relative_to(root).as_posix(),
                  'sha256': hashlib.sha256(data).hexdigest(), 'size_bytes': len(data)}


def source_record(root: Path, path: Path) -> dict:
    return source_snapshot(root, path)[1]


def json_snapshot(root: Path, path: Path) -> tuple[dict, dict]:
    data, record = source_snapshot(root, path)
    return json.loads(data), record


def expected_trs(root: Path) -> tuple[list[str], dict]:
    path = parsed_path(root)
    document, record = json_snapshot(root, path)
    documents = document['documents']
    numbers = [row['trNumber'] for row in documents]
    if not numbers or len(numbers) != len(set(numbers)) or any(
            not isinstance(number, str) or Path(number).name != number or number in ('.', '..') for number in numbers):
        raise ValueError('TSG_RAN parsed TR 범위가 비었거나 중복/잘못된 신원')
    return sorted(numbers), record


def begin_build(root: Path, directory: Path) -> dict:
    expected, source = expected_trs(root)
    value = {'schema': 1, 'status': 'building', 'input': source, 'expected_trs': expected}
    atomic_json(directory / '_build_manifest.json', value)
    return value


def finish_build(root: Path, directory: Path, started: dict) -> dict:
    expected, source = expected_trs(root)
    if expected != started['expected_trs'] or source != started['input']:
        raise ValueError('증거 수집 도중 parsed TR 입력이 변경됨')
    records = []
    for number in expected:
        path = directory / f'{number}.json'
        pack, record = json_snapshot(root, path)
        if pack.get('trNumber') != number:
            raise ValueError('TSG_RAN 생산 팩과 TR 신원 불일치')
        records.append(record)
    ignored = sorted(path.name for path in directory.glob('*.json')
                     if not path.name.startswith('_') and path.name not in {f'{number}.json' for number in expected})
    value = {**started, 'status': 'complete', 'outputs': records, 'ignored_prior_pack_files': ignored}
    atomic_json(directory / '_build_manifest.json', value)
    return value


def load_packs(root: Path, directory: Path) -> tuple[list[dict], dict]:
    path = directory / '_build_manifest.json'
    value, manifest_record = json_snapshot(root, path)
    expected, source = expected_trs(root)
    if (value.get('schema') != 1 or value.get('status') != 'complete'
            or value.get('input') != source or value.get('expected_trs') != expected):
        raise ValueError('현재 parsed TR 범위의 완료된 증거 manifest가 아님; 03부터 재생산하세요')
    records = value.get('outputs', [])
    target_paths = {(directory / f'{number}.json').relative_to(root).as_posix() for number in expected}
    if len(records) != len(expected) or {row.get('path') for row in records} != target_paths:
        raise ValueError('TSG_RAN 증거팩 전수 산출 계약 누락/중복')
    packs = []
    for row in records:
        target = root / row['path']
        pack, record = json_snapshot(root, target)
        if record != row:
            raise ValueError('TSG_RAN 증거팩 SHA/크기 변경')
        if pack.get('trNumber') != target.stem:
            raise ValueError('TSG_RAN 증거팩 내부 신원 불일치')
        packs.append(pack)
    return packs, manifest_record
