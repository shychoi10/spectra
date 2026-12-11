#!/usr/bin/env python3
"""ts_update_references.py — 실제 TS 판본의 추가 Release 참조를 발행한다.

Spec: Phase-11 TS-1의 재파싱·적재 전 검증과 최초 Phase-1 신원 보존 계약.
Ontology: 원래 Phase-1 Release 및 검증된 Spec 허브만 재사용한다.
Cycle: 실제 parsed TS → native Release 생성 → 추가 참조·SHA → SHACL → native 적재.
배경: 새 Release는 기존 회의 목록의 Release 집합보다 먼저 나타날 수 있다.
사용: validate_ts_inputs(config, root, driver) 안에서 호출한다.
LLM 호출: 없음. 그래프 쓰기는 기존 Phase-1 참조 적재기만 수행한다.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import warnings

from common import axis
from common.atomic_io import publish_text_set

NAMES = ('specs.jsonld', 'releases.jsonld', 'manifest.json')
DIRECTORY = 'ts-update-references'


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require_plain_path(root: Path, path: Path) -> None:
    """root부터 대상까지 각 경로 구성요소의 symlink를 읽기·게시 전에 거절한다."""
    root, path = Path(root).absolute(), Path(path).absolute()
    try:
        parts = path.relative_to(root).parts
    except ValueError as error:
        raise ValueError('TS 참조 경로는 소스 트리 안이어야 한다') from error
    if '..' in parts:
        raise ValueError('TS 참조 경로에 상위 디렉터리 이동이 있다')
    current = root
    for part in ('', *parts):
        current /= part
        if current.is_symlink():
            raise ValueError('TS 참조 경로 또는 조상 디렉터리에 심볼릭 링크가 있다')


def location(root: Path, wg: str) -> Path:
    if wg not in {f'RAN{i}' for i in range(1, 6)}:
        raise ValueError('TS 참조 WG는 RAN1~RAN5여야 한다')
    directory = axis.tree_path('ontology_instances', root=root, wg=wg, phase=1) / DIRECTORY
    for path in (directory, *(directory / name for name in NAMES)):
        require_plain_path(root, path)
    return directory


@contextmanager
def native_module(path: Path, name: str):
    """Phase-1의 WG별 flat import·검색 경로를 호출 뒤 복원한다."""
    names = ('tdoc_list_binding', 'meeting_id')
    previous = {key: sys.modules.pop(key) for key in names if key in sys.modules}
    before = sys.path[:]
    try:
        with warnings.catch_warnings():
            spec = importlib.util.spec_from_file_location(name, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            yield module
    finally:
        sys.path[:] = before
        for key in names:
            sys.modules.pop(key, None)
        sys.modules.update(previous)


def property_value(node: dict, key: str):
    values = [node[name] for name in (key, 'tdoc:' + key) if name in node]
    if not values or any(item != values[0] for item in values):
        raise ValueError('TS 추가 참조의 속성 신원이 없거나 충돌한다: ' + key)
    return values[0]


def identities(document: dict, kind: str) -> dict:
    rows = document.get('@graph')
    if not isinstance(rows, list):
        raise ValueError('TS 참조의 @graph 목록이 없다')
    result = {}
    for node in rows:
        if not isinstance(node, dict):
            raise ValueError('TS 참조 노드는 객체여야 한다')
        types = node.get('@type', [])
        types = types if isinstance(types, list) else [types]
        if types != ['tdoc:' + kind]:
            raise ValueError('TS 참조의 native 클래스가 다르다')
        key = property_value(node, 'releaseName' if kind == 'Release' else 'specNumber')
        if not isinstance(key, str):
            raise ValueError('TS 참조의 신원 값은 문자열이어야 한다')
        if kind == 'Release':
            valid = bool(re.fullmatch(r'Rel-[0-9]+', key))
            identity = 'tdoc:release/' + key.replace('-', '_')
        else:
            valid = bool(re.fullmatch(r'[0-9]{2}\.[0-9]{3}(?:-[0-9]+)?', key))
            identity = 'tdoc:spec/' + key.replace('.', '_')
            if any(name in node for name in ('specRelease', 'tdoc:specRelease', 'inReleaseOf',
                                              'tdoc:inReleaseOf', 'specInRelease', 'tdoc:specInRelease')):
                raise ValueError('TS 참조 Spec은 기존의 추상 허브여야 한다')
        if not valid or node.get('@id') != identity or key in result:
            raise ValueError('TS 참조의 정규 ID·신원 또는 중복이 다르다')
        result[key] = node
    return result


def merge_rows(previous: dict, following: dict) -> dict:
    """기존 속성을 보존하고 동일 신원의 서로 다른 값은 거절한다."""
    result = {key: dict(row) for key, row in previous.items()}
    for key, row in following.items():
        current = result.setdefault(key, {})
        if any(current[name] != value for name, value in row.items() if name in current):
            raise ValueError('기존 TS 참조의 사용자 속성과 생성 값이 충돌한다: ' + key)
        current.update(row)
    return result


def source_snapshot(root: Path, wg: str, parsed_dir: Path | None = None) -> dict[str, str]:
    phase1 = location(root, wg).parent
    parsed_dir = parsed_dir or root / 'ontology/output/tsg/RAN/formal/parsed_ts' / wg
    require_plain_path(root, parsed_dir)
    paths = [phase1 / 'specs.jsonld', phase1 / 'releases.jsonld',
             *sorted(parsed_dir.glob('ts_*_Rel-*.json'))]
    if len(paths) <= 2:
        raise ValueError('TS 추가 참조의 실제 재파싱 입력이 없다')
    summary = parsed_dir / 'parse_summary_release.json'
    require_plain_path(root, summary)
    if summary.exists():
        paths.append(summary)
    result = {}
    for path in paths:
        require_plain_path(root, path)
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError('TS 참조 입력은 소스 트리 안의 실제 파일이어야 한다')
        result[path.relative_to(root).as_posix()] = digest(path.read_bytes())
    return result


def reference_documents(root: Path, wg: str):
    """SHACL·재개 때 실제 추가 참조와 그 baseline·재파싱 SHA를 검사한다."""
    directory = location(root, wg)
    if not directory.exists():
        return []
    if directory.is_symlink() or {path.name for path in directory.iterdir()} != set(NAMES):
        raise ValueError('TS 추가 참조 묶음의 파일 집합이 다르다')
    if any((directory / name).is_symlink() for name in NAMES):
        raise ValueError('TS 추가 참조 묶음에 심볼릭 링크가 있다')
    manifest = json.loads((directory / 'manifest.json').read_text())
    if (manifest.get('schema') != 1 or manifest.get('wg') != wg
            or manifest.get('source_files') != source_snapshot(root, wg)
            or manifest.get('files') != {name: digest((directory / name).read_bytes())
                                       for name in NAMES[:2]}):
        raise ValueError('TS 추가 참조의 baseline·재파싱·게시 SHA가 다르다')
    documents = [json.loads((directory / name).read_text()) for name in NAMES[:2]]
    identities(documents[0], 'Spec')
    identities(documents[1], 'Release')
    return documents


def reference_checkpoint(root: Path, wg: str) -> dict:
    """검증된 추가 참조 묶음의 경로·SHA를 Phase-11 완료 기록에 연결한다."""
    reference_documents(root, wg)
    directory = location(root, wg)
    path = directory / 'manifest.json'
    manifest = json.loads(path.read_text())
    return {'manifest': path.relative_to(root).as_posix(), 'sha256': digest(path.read_bytes()),
            'files': manifest['files'], 'source_files': manifest['source_files']}


def validate_and_load_references(config, root: Path, driver, validate) -> dict | bool:
    """최초 P1을 보존한 채 추가 참조를 검사·적재하고 실패 시 묶음을 복원한다."""
    import pandas as pd
    root = Path(root)
    previous = {}
    published = None
    committed = False
    try:
        directory = location(root, config.wg_name)
        sources = source_snapshot(root, config.wg_name, config.parsed_dir('ts'))
        phase1 = directory.parent
        base_specs = json.loads((phase1 / 'specs.jsonld').read_text())
        base_releases = json.loads((phase1 / 'releases.jsonld').read_text())
        specs = identities(base_specs, 'Spec')
        releases = identities(base_releases, 'Release')
        parsed = [json.loads((root / name).read_text()) for name in sources
                  if Path(name).match('ts_*_Rel-*.json')]
        for row in parsed:
            if (not isinstance(row, dict) or row.get('spec_number') not in specs
                    or not isinstance(row.get('release'), str)
                    or not re.fullmatch(r'Rel-[0-9]+', row['release'])):
                raise ValueError('실제 재파싱 TS의 Release 또는 기존 검증된 Spec 허브가 없다')
        names = {row['release'] for row in parsed}
        if directory.exists():
            # 이전 판본의 manifest는 source 동기화 전 SHA를 보유할 수 있다.
            # 파일 자체의 SHA·종류는 먼저 확인하고 현재 실제 입력과 의미를 다시 대조한다.
            if directory.is_symlink() or {p.name for p in directory.iterdir()} != set(NAMES):
                raise ValueError('이전 TS 추가 참조 묶음의 파일 집합이 다르다')
            if any((directory / name).is_symlink() for name in NAMES):
                raise ValueError('이전 TS 추가 참조 묶음에 심볼릭 링크가 있다')
            previous = {name: (directory / name).read_bytes() for name in NAMES}
            old = json.loads(previous['manifest.json'])
            if (old.get('schema') != 1 or old.get('wg') != config.wg_name
                    or old.get('files') != {name: digest(previous[name]) for name in NAMES[:2]}):
                raise ValueError('이전 TS 추가 참조의 게시 SHA가 다르다')
            prior_specs = identities(json.loads(previous['specs.jsonld']), 'Spec')
            prior_releases = identities(json.loads(previous['releases.jsonld']), 'Release')
            if not set(prior_specs) <= set(specs) or not set(prior_releases) <= set(releases) | names:
                raise ValueError('이전 TS 추가 참조에 현재 실제 입력 밖의 신원이 있다')
            specs = merge_rows(prior_specs, specs)
            releases = merge_rows(prior_releases, releases)
        generator_path = config.phase_script(1, 'jsonld', '02_reference_classes.py')
        with native_module(generator_path, '_ts_update_reference_generator') as generator:
            generated = generator.generate_releases([pd.DataFrame({'Release': sorted(names)})])
            if set(generated) != names:
                raise ValueError('native Phase-1 생성기의 실제 TS Release 집합이 다르다')
            releases = merge_rows(releases, generated)
            documents = {'specs.jsonld': generator.prepare_jsonld(specs, 'Spec'),
                         'releases.jsonld': generator.prepare_jsonld(releases, 'Release')}
        texts = {name: json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False)
                 for name, document in documents.items()}
        manifest = {'schema': 1, 'wg': config.wg_name, 'source_files': sources,
                    'files': {name: digest(text.encode()) for name, text in texts.items()},
                    'generator': 'phase-1/02_reference_classes.py:generate_releases/prepare_jsonld'}
        texts['manifest.json'] = json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False)
        if source_snapshot(root, config.wg_name, config.parsed_dir('ts')) != sources:
            raise ValueError('TS 추가 참조 생성 중 baseline·재파싱 입력이 바뀌었다')
        directory.mkdir(parents=True, exist_ok=True)
        published = texts
        publish_text_set([(directory / name, texts[name]) for name in NAMES])
        if not validate(config, root):
            return False
        reference_documents(root, config.wg_name)
        # bounded TS/TR도 사용하는 기존 공용 native 쿼리와 실제 WG mount를 지정한다.
        loader_path = config.phase_script(1, 'neo4j', '01_load_kg.py').parents[3] / 'RAN1/phase-1/neo4j/01_load_kg.py'
        with native_module(loader_path, '_ts_update_reference_loader') as loader:
            loader.load_spec_release_references(driver, import_base=axis.import_url(config.wg_name, 1)
                                                .rstrip('/') + '/' + DIRECTORY)
        checkpoint = reference_checkpoint(root, config.wg_name)
        committed = True
        return checkpoint
    except Exception as error:
        print('  ERROR: TS 추가 참조 생성·검사·적재 실패: ' + type(error).__name__ + ': ' + str(error))
        return False
    finally:
        if published is not None and not committed:
            directory = location(root, config.wg_name)
            current = {name: (directory / name).read_bytes() if (directory / name).exists() else None
                       for name in NAMES}
            # 묶음 게시 자체가 실패하면 publish_text_set이 이미 복원한다.
            if current != {name: previous.get(name) for name in NAMES}:
                if current != {name: published[name].encode() for name in NAMES}:
                    raise RuntimeError('TS 추가 참조가 처리 중 바뀌어 사용자 파일을 덮어쓰지 않는다')
                publish_text_set([(directory / name, previous[name].decode() if name in previous else None)
                                  for name in NAMES])
            if not previous and directory.exists() and not any(directory.iterdir()):
                directory.rmdir()
