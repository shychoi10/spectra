#!/usr/bin/env python3
"""bounded_spec_sources.py — 선택 자료의 원문·참조·저장값 검증을 공유한다.

Spec: docs/common/process/internal_install_guide.md 범위 선택.
Ontology: 실제 표지의 Spec/Release 허브와 자료별 입력 manifest.
Cycle: 공식 Release 수집 → 변환 → 원문 SHA → 참조 JSON-LD → SHACL.
배경: 선택 TS/TR를 자료별로 격리하고 기존 WG 처리기의 입력 신원을 보존한다.
사용: TS/TR·최종 회의록·CR·메일의 선택 구축 action에서 호출한다.
LLM 호출: 없음. download는 공식 원격 자료를, 문서 벡터 대조는 등록된 로컬 인코더를 사용한다.
"""
from __future__ import annotations

import hashlib
import builtins
import importlib.util
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bounded_scope as bs
import stage_graph as sg
from bootstrap_runtime import Refused, file_hash, file_manifest, lock_fds, relative_file
from atomic_io import write_json_atomic

ROOT = sg.PROJECT_ROOT
sys.path.insert(0, str(ROOT / 'scripts/common'))
PHASE0 = Path('scripts/tsg/RAN/formal/common/phase-0')


def require(value, message):
    if not value:
        raise Refused(message)


def require_local_neo4j_target(root: Path, wg: str) -> None:
    """Keep bounded writers on the local WG instance checked by the runner.

    Inspect both the current process target and the process/.env merge used by
    bootstrap children. Native entry points differ in whether they read .env;
    Both routes retain axis/native's localhost aliases and registered WG port.
    Numeric hosts must exactly match the provisioner's HOST_BIND; alternate
    loopback addresses are separate targets. Native DNS behavior is preserved.
    Configuration values stay out of errors and the environment stays unchanged.
    """
    from common import credentials
    target = root / '.env'
    relative_file(root, target)
    configured = credentials.env_file_values(target)
    names = ('NEO4J_URI', 'NEO4J_BOLT')
    current = {name: os.environ.get(name) for name in names}
    merged = {name: current[name] or configured.get(name) for name in names}
    expected_port = sg.axis.bolt_port(wg)
    infra_key = '_bounded_local_neo4j_target_infra'
    infra = sys.modules.get(infra_key) or load_module(
        Path('scripts/common/infra/provision_neo4j_instance.py'), infra_key)
    registered_bind = ipaddress.ip_address(infra.HOST_BIND)
    for environment in (current, merged):
        value = environment['NEO4J_URI'] or environment['NEO4J_BOLT'] or sg.axis.bolt_uri(wg)
        valid = False
        try:
            parsed = urlsplit(value)
            host = parsed.hostname
            allowed_host = host in ('localhost', 'localhost.')
            if host and not allowed_host:
                allowed_host = ipaddress.ip_address(host) == registered_bind
            port = parsed.port if parsed.port is not None else 7687
            valid = (parsed.scheme in ('bolt', 'bolt+s', 'bolt+ssc', 'neo4j', 'neo4j+s', 'neo4j+ssc')
                     and allowed_host and port == expected_port
                     and parsed.username is None and parsed.password is None
                     and parsed.path in ('', '/') and not parsed.query and not parsed.fragment
                     and not any(character.isspace() or ord(character) < 32 or ord(character) == 127
                                 for character in value))
        except (TypeError, ValueError):
            valid = False
        require(valid, '제한 구축의 Neo4j 대상은 해당 WG의 로컬 등록 포트와 일치해야 한다')


def valid_dense_vector(vector, dimension: int, *, normalized=False) -> bool:
    """차원·유한수·양의 norm과 선택적으로 float32 단위 norm을 검사한다."""
    try:
        if (not isinstance(vector, list) or len(vector) != dimension
                or not all(type(value) in (int, float) and math.isfinite(value) for value in vector)):
            return False
        norm_squared = sum(value * value for value in vector)
        return (math.isfinite(norm_squared) and norm_squared > 0
                and (not normalized or abs(norm_squared - 1.0) <= dimension * 2 ** -23))
    except (OverflowError, TypeError, ValueError):
        return False


def verify_dense_collection(client, collection: str) -> int:
    """컬렉션의 단일 dense 벡터 설정을 등록 차원·Cosine 거리와 대조한다."""
    from common.embedding_registry import encoder_for
    dimension = encoder_for(collection).dim
    config = client.get_collection(collection).config.params.vectors
    require(not isinstance(config, dict) and getattr(config, 'size', None) == dimension
            and str(getattr(getattr(config, 'distance', None), 'value',
                            getattr(config, 'distance', None))).lower() == 'cosine',
            '컬렉션의 벡터 차원·거리가 등록 인코더와 다르다')
    return dimension


def verify_selected_spec_vectors(client, collection: str, documents: list[dict], point_id) -> list[dict]:
    """규격·Release별 대표 TS/TR 본문을 실제 저장 벡터와 다시 대조한다.

    각 원래 적재기가 앞뒤 공백을 제거한 뒤 전달하는 문서 입력을 사용한다.
    전체 포인트의 설정·차원 검사는 호출자의 inventory 검사에서 수행하며,
    여기서는 규격마다 한 청크를 재인코딩해 본문과 저장 벡터의 대응도 확인한다.
    """
    samples = {}
    for document in documents:
        target = next((row for row in document.get('chunks', [])
                       if isinstance(row.get('text'), str) and row['text'].strip()), None)
        require(target is not None, '선택 규격의 대표 본문 벡터 입력이 비었다')
        identity = point_id(target['chunkId'])
        require(identity not in samples, '선택 규격의 대표 벡터 point ID가 겹친다')
        samples[identity] = target['text'].strip()
    require(samples, '선택 규격의 대표 벡터 입력이 없다')
    stored = {}
    identities = list(samples)
    for start in range(0, len(identities), 128):
        requested = identities[start:start + 128]
        points = client.retrieve(collection_name=collection, ids=requested,
                                 with_payload=False, with_vectors=True)
        for point in points:
            require(point.id in requested and point.id not in stored,
                    '선택 규격의 대표 저장 벡터 ID가 요청과 다르거나 겹친다')
            stored[point.id] = point.vector
    require(stored.keys() == samples.keys(), '선택 규격의 대표 저장 벡터가 빠졌다')
    return verify_document_vector_samples(collection, samples, stored)


def verify_document_vector_samples(collection: str, samples: dict, stored: dict) -> list[dict]:
    """선택 단위의 대표 본문을 재인코딩해 저장 벡터와 대조한다.

    호출자가 원래 적재기에 전달한 정확한 문서 입력과 point ID를 지정한다.
    Qdrant의 float32 저장·정규화에 대한 성분 누적 오차 한도로 dim * 2**-23을
    사용한다. 전체 벡터 재인코딩이나 검색 관련성 평가와 구분한다.
    """
    from common.embedding_registry import embed_local, encoder_for
    require(isinstance(samples, dict) and samples, '문서 벡터 대조의 대표 입력이 비었다')
    encoder = encoder_for(collection)
    tolerance = encoder.dim * (2 ** -23)
    require(0 < tolerance < 1, '문서 벡터 대조의 등록 차원이 유효하지 않다')

    checked = []
    for identity, text in samples.items():
        require(identity in stored and isinstance(text, str) and text.strip(),
                '문서 벡터 대조의 point ID·실제 본문이 없다')
        previous = stored[identity]
        require(valid_dense_vector(previous, encoder.dim), '문서 벡터 대조의 저장 벡터가 유효하지 않다')
        vectors = embed_local(encoder, [text], batch_size=1, input_kind='document')
        require(isinstance(vectors, list) and len(vectors) == 1 and valid_dense_vector(vectors[0], encoder.dim),
                '문서 벡터 재인코딩 결과 수·차원·유한값·norm이 유효하지 않다')
        current = vectors[0]
        cosine = (sum(left * right for left, right in zip(previous, current))
                  / math.sqrt(sum(value * value for value in previous)
                              * sum(value * value for value in current)))
        require(math.isfinite(cosine) and abs(1 - cosine) <= tolerance,
                '대표 본문의 등록 문서 인코더와 저장 벡터가 다르다')
        checked.append({'point_id': identity, 'input_sha256': hashlib.sha256(text.encode()).hexdigest(),
                        'encoder_key': encoder.key, 'model': encoder.model, 'revision': encoder.revision,
                        'cosine': cosine, 'cosine_tolerance': tolerance})
    return checked


def save_json(root: Path, path: Path, document) -> None:
    relative_file(root, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, document)


def load_module(relative: Path, name: str):
    path = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    # WG 처리기는 같은 이름의 형제 모듈을 각자 갖는다. 이미 읽은 다른 WG의
    # 전역 import 캐시를 재사용하지 않고 실제 형제 파일을 디렉터리별로 결속한다.
    original_import = builtins.__import__
    def local_import(imported, globals=None, locals=None, fromlist=(), level=0):
        sibling = path.parent / (imported + '.py')
        if level == 0 and imported.isidentifier() and sibling.is_file():
            cached = sys.modules.get(imported)
            if cached is not None and getattr(cached, '__file__', None) is not None \
                    and Path(cached.__file__).resolve() == sibling.resolve():
                return original_import(imported, globals, locals, fromlist, level)
            key = '_bounded_sibling_' + hashlib.sha256(str(sibling.resolve()).encode()).hexdigest()[:24]
            if key not in sys.modules:
                load_module(sibling.relative_to(ROOT), key)
            return sys.modules[key]
        return original_import(imported, globals, locals, fromlist, level)
    module.__builtins__ = {**vars(builtins), '__import__': local_import}
    sys.modules[name] = module
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def run_cli(root: Path, relative: Path, *arguments: str) -> None:
    relative_file(root, root / relative)
    result = subprocess.run([sys.executable, '-B', str(root / relative), *map(str, arguments)],
                            cwd=root, pass_fds=lock_fds(root), check=False)
    if result.returncode:
        raise Refused(f'선택 구축의 원래 처리기가 실패했다: {relative.as_posix()} (exit {result.returncode})')


def provision(root: Path, scope: dict, wg: str, *, phase=1, runner=None, module_loader=None) -> dict:
    """첫 자료는 DB를 만들고 같은 실행의 후속 자료는 선언과 실물을 대조한다.

    실행기는 첫 단계 전에 기존 DB·볼륨을 거절한다. 재시도 또는 같은 WG의
    TS→TR 전환에서는 생성된 컨테이너의 이미지·사용자·포트·읽기 전용 마운트를
    원래 provision 도구로 다시 검사하며 기존 볼륨을 교체하지 않는다.
    실제 파일을 읽는 자료는 해당 phase를 지정한다. 메일처럼 클라이언트가
    Cypher로 적재하는 자료는 phase=None을 명시해 호스트 입력 마운트를 생략한다.
    """
    bs.validate_selection(scope)
    require(wg in scope['wgs'], '선택한 DB의 WG가 구축 범위 밖이다')
    runner, module_loader = runner or run_cli, module_loader or load_module
    relative = Path('scripts/common/infra/provision_neo4j_instance.py')
    infra = module_loader(relative, 'bounded_spec_infrastructure')
    container = sg.axis.neo4j_instance(wg)['container']
    arguments = ['--wg', wg]
    arguments += ['--without-import'] if phase is None else ['--phase', str(phase)]
    mode = 'create'
    if infra.container_state(container) is not None:
        arguments.append('--verify-only')
        mode = 'verify'
    runner(root, relative, *arguments)
    result = subprocess.run(['docker', 'compose', '--project-name', 'qdrant', '-f',
        str(root / 'scripts/common/infra/qdrant/docker-compose.yml'), 'up', '-d'],
        cwd=root, check=False, pass_fds=lock_fds(root))
    require(result.returncode == 0, '선택 자료의 Qdrant 서비스를 준비하지 못했다')
    return {'neo4j': wg, 'neo4j_mode': mode, 'qdrant': 'shared', 'namespace': scope['namespace']}


def legacy_ts(scope: dict, wg: str, kind: str) -> bool:
    return (wg == 'RAN1' and kind == 'TS' and scope.get('wgs') == ['RAN1']
            and scope.get('selection', {}).get('data_kinds') == ['TS']
            and 'documents' not in scope.get('selection', {}))


def paths(root: Path, scope: dict, wg: str, kind: str) -> dict[str, Path]:
    require(kind in {'TS', 'TR'}, '선택 규격의 자료 종류는 TS 또는 TR이다')
    work = bs.material_work_dir(root, scope, wg, kind)
    references = sg.axis.tree_path('ontology_instances', wg=wg, phase=1, root=root)
    if not legacy_ts(scope, wg, kind):
        references = references / 'selected-specs' / kind
    instances = sg.axis.tree_path('ontology_instances', wg=wg,
                                  phase=3 if kind == 'TS' else 5, root=root)
    if kind == 'TS':
        instances = (work / 'shacl-projection' if wg in {'RAN4', 'RAN5'}
                     else instances / 'release-aware')
    return {'source': sg.axis.tree_path('corpus', wg=wg, doc_type=kind, slot='source', root=root),
            'derived': sg.axis.tree_path('corpus', wg=wg, doc_type=kind, slot='derived', root=root),
            'parsed': sg.axis.tree_path('ontology_output', wg=wg,
                                         doc_type='parsed_' + kind.lower(), root=root),
            'references': references, 'instances': instances,
            'chunks': sg.axis.tree_path('vectordb_parsed', wg=wg, doc_type=kind.lower(), root=root),
            'work': work}


def owned_roots(root: Path, scope: dict, wg: str) -> list[Path]:
    roots = [bs.work_dir(root, scope, wg)]
    for tree in ('corpus', 'ontology_input', 'ontology_output', 'vectordb_parsed'):
        for kind in sg.axis.DOC_TYPES_BY_TREE[tree]:
            roots.append(sg.axis.tree_path(tree, wg=wg, doc_type=kind, root=root))
    for phase in range(1, 10):
        roots.append(sg.axis.tree_path('ontology_instances', wg=wg, phase=phase, root=root))
    for track in ('formal', 'email'):
        roots.append(sg.axis.tree_path('logs', wg=wg, track=track, root=root))
        if track == 'email':
            roots.append(sg.axis.tree_path('corpus', wg=wg, track=track, root=root))
    return sorted(set(roots))


def all_files(root: Path, base: Path) -> list[Path]:
    relative_file(root, base)
    if not base.exists():
        return []
    found = []
    for path in sorted(base.rglob('*')):
        relative_file(root, path)
        if path.is_file():
            found.append(path)
    return found


def require_empty_workspace(root: Path, scope: dict) -> None:
    """최초 실행은 선택 WG의 생성 영역에서 초기 입력만 허용한다."""
    bs.validate_selection(scope)
    allowed = set(scope.get('written', {}))
    for wg in scope['wgs']:
        for base in owned_roots(root, scope, wg):
            for path in all_files(root, base):
                require(relative_file(root, path) in allowed,
                        '제한 구축은 빈 자료·산출 영역에서 시작한다. 기존 파일을 보존한다: '
                        + relative_file(root, path))


def corpus_inventory(root: Path, scope: dict, wg: str, kind: str) -> dict[str, str]:
    """선택 edition 밖의 원문·변환본을 원래 WG 처리기의 입력에서 차단한다."""
    require(bs.selected_documents(scope, wg, kind), '선택한 WG의 규격 자료가 없다')
    result = {}
    for slot in ('source', 'derived'):
        base = paths(root, scope, wg, kind)[slot]
        for path in all_files(root, base):
            parts = path.relative_to(base).parts
            if slot == 'source' and parts == ('metadata', 'release_download_metadata.csv'):
                pass
            else:
                require(len(parts) >= 3, '선택 규격의 규격·Release 폴더 구조가 다르다')
                bs.require_allowed_spec(scope, wg, kind, parts[0], parts[1])
            result[relative_file(root, path)] = file_hash(path)
    return result


def download(root: Path, scope: dict, wg: str, kind: str, *, runner=None, module_loader=None) -> dict:
    runner, module_loader = runner or run_cli, module_loader or load_module
    selected = bs.selected_documents(scope, wg, kind)
    require(selected, '선택한 WG의 규격 자료가 없다')
    locations = paths(root, scope, wg, kind)
    require(not all_files(root, locations['derived']),
            f'공식 원문 수집 전에 기존 {kind} 변환본이 있다')
    mapping = root / 'data/inventory/RAN/wg_spec_mapping.json'
    relative_file(root, mapping)
    downloader = module_loader(PHASE0 / 'download_ts_releases.py', 'bounded_release_downloader')
    groups = {}
    for row in selected:
        groups.setdefault(bs.release_number(row['release']), []).append(row['spec'])
    pairs, receipts = [], []
    import zip_names
    for release, specs in sorted(groups.items()):
        specs = sorted(specs)
        runner(root, PHASE0 / 'download_ts_releases.py', '--wg', wg, '--doc-type', kind,
               '--specs', *specs, '--releases', str(release))
        contract = {'wg': wg, 'doc_type': kind, 'specs': specs, 'min_release': None,
                    'max_release': None, 'releases': [release], 'dry_run': False}
        receipt = downloader.selection_receipt_path(root, f'spec-archive-{kind}-{wg}', contract, full=False)
        relative_file(root, receipt)
        report = json.loads(receipt.read_text())
        require(report.get('schema') == 1 and report.get('kind') == 'release-archive'
                and report.get('wg') == wg and report.get('doc_type') == kind
                and report.get('mapping_sha256') == file_hash(mapping)
                and report.get('status') == 'complete' and report.get('dry_run') is False
                and sorted(report.get('selected_specs', [])) == specs
                and report.get('selection') == {key: contract[key]
                    for key in ('min_release', 'max_release', 'releases')},
                '공식 원문 수집 기록의 완료·선택 조건이 다르다')
        receipts.append(receipt)
        rows = report.get('specs', [])
        require(isinstance(rows, list) and len(rows) == len(specs)
                and {item.get('spec') for item in rows} == set(specs),
                '공식 원문 수집 기록의 선택 규격 집합이 다르다')
        for item in rows:
            spec = item.get('spec')
            finals = item.get('selected_release_finals', [])
            require(len(finals) == 1, '선택한 규격의 공식 Release final을 확인하지 못했다')
            edition = finals[0]
            bs.require_allowed_spec(scope, wg, kind, spec, edition.get('release'))
            require(edition.get('release') == f'Rel-{release}', '공식 수집 판본의 Release가 선택 묶음과 다르다')
            directory = locations['source'] / spec / edition['release']
            archive = directory / edition['filename']
            relative_file(root, archive)
            require(archive.is_file(), '공식 목록의 선택 ZIP이 없다')
            expected_members = {}
            with zipfile.ZipFile(archive) as bundle:
                for member in zip_names.members(bundle):
                    if member.is_dir():
                        continue
                    require(not Path(member.filename).is_absolute() and '..' not in Path(member.filename).parts,
                            'ZIP 항목의 경로가 선택 Release 폴더 밖이다')
                    target = directory / member.filename
                    relative_file(root, target)
                    require(target != archive and target not in expected_members, 'ZIP 항목의 원문 신원이 겹친다')
                    digest = hashlib.sha256()
                    with bundle.open(member) as stream:
                        for block in iter(lambda: stream.read(1024 * 1024), b''):
                            digest.update(block)
                    expected_members[target] = digest.hexdigest()
            require(expected_members and file_manifest(root, expected_members) == {
                relative_file(root, path): digest for path, digest in expected_members.items()},
                '해제한 원문과 실제 ZIP 항목의 SHA가 다르다')
            require(set(all_files(root, directory)) == {archive, *expected_members},
                    '선택 ZIP 밖의 기존 원문이 Release 폴더에 있다')
            pairs.append({'spec': spec, 'release': edition['release'], 'version': edition['version'],
                          'archive': relative_file(root, archive),
                          'source_files': sorted(relative_file(root, path) for path in expected_members)})
    inventory = corpus_inventory(root, scope, wg, kind)
    inventory.update(file_manifest(root, [*receipts, mapping]))
    document = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': kind,
                'files': inventory, 'pairs': sorted(pairs, key=lambda row: (row['spec'], row['release'])),
                'download_receipts': [relative_file(root, path) for path in receipts]}
    if len(receipts) == 1:
        document['download_receipt'] = relative_file(root, receipts[0])
    manifest = locations['work'] / 'source-manifest.json'
    save_json(root, manifest, document)
    bs.validate_manifest(root, scope, manifest)
    return {'source_manifest': relative_file(root, manifest), 'pairs': len(pairs)}


def source_manifest(root: Path, scope: dict, wg: str, kind: str) -> dict:
    locations = paths(root, scope, wg, kind)
    document = bs.validate_manifest(root, scope, locations['work'] / 'source-manifest.json')
    actual = {name: value for name, value in corpus_inventory(root, scope, wg, kind).items()
              if '/source/' in name}
    expected = {name: value for name, value in document['files'].items() if '/source/' in name}
    require(actual == expected, f'다운로드 이후 {kind} 원문 파일이 추가·삭제되었다')
    return document


def material_bodies(directory: Path, kind: str, module_loader) -> list[Path]:
    slots = module_loader(PHASE0 / 'ts_release_slots.py', 'bounded_verified_slots')
    return slots.body_parts(directory) if kind == 'TS' else slots.release_docx(directory)


def transform(root: Path, scope: dict, wg: str, kind: str, *, runner=None, module_loader=None) -> dict:
    runner, module_loader = runner or run_cli, module_loader or load_module
    source = source_manifest(root, scope, wg, kind)
    preparer = module_loader(Path('scripts/common/bootstrap/prepare_inputs.py'), 'bounded_title_preparer')
    if kind == 'TS':
        runner(root, PHASE0 / 'transform_ts_doc_to_docx.py', '--wg', wg, '--workers', '1')
    else:
        for row in source['pairs']:
            for name in row['source_files']:
                original = root / name
                if original.suffix.lower() == '.doc':
                    preparer.converted_doc(root, original)
    source_manifest(root, scope, wg, kind)
    cover_reader = module_loader(PHASE0 / 'ts_cover_metadata.py', 'bounded_ts_cover')
    heading = re.compile(r'^3GPP\s+' + kind + r'\s+(\d{2}\.\d{3}(?:-\d+)*)\s*V(\d+\.\d+\.\d+)')
    pairs = []
    locations = paths(root, scope, wg, kind)
    for original in source['pairs']:
        spec, release = original['spec'], original['release']
        directory = locations['source'] / spec / release
        bodies = material_bodies(directory, kind, module_loader)
        require(bodies, f'선택 규격의 실제 {kind} 본문 DOCX를 찾지 못했다')
        doc = cover_reader._find_doc(directory)
        if kind == 'TR':
            candidates = []
            for path in bodies:
                metadata = preparer.cover_metadata(path, kind, spec)
                if metadata and (metadata['release'], metadata['version']) == (release, original['version']):
                    candidates.append(path)
            doc = doc if doc in candidates else next(iter(candidates), None)
        require(doc is not None and doc.suffix.lower() == '.docx', f'검증할 실제 {kind} 표지 DOCX가 없다')
        identities = {(match[1], match[2]) for line in cover_reader.read_cover_paragraphs(doc)
                      if (match := heading.match(line))}
        require(identities == {(spec, original['version'])} and cover_reader.cover_release(doc) == release,
                f'실제 {kind} 표지의 규격·Release·판본이 공식 수집 신원과 다르다')
        pairs.append({**original, 'cover': relative_file(root, doc),
                      'body_files': [relative_file(root, path) for path in bodies]})
    document = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': kind,
                'files': {**source['files'], **corpus_inventory(root, scope, wg, kind)}, 'pairs': pairs}
    manifest = locations['work'] / 'body-manifest.json'
    save_json(root, manifest, document)
    bs.validate_manifest(root, scope, manifest)
    return {'body_manifest': relative_file(root, manifest), 'pairs': len(pairs)}


def body_manifest(root: Path, scope: dict, wg: str, kind: str, *, module_loader=None) -> dict:
    module_loader = module_loader or load_module
    source_manifest(root, scope, wg, kind)
    locations = paths(root, scope, wg, kind)
    document = bs.validate_manifest(root, scope, locations['work'] / 'body-manifest.json')
    expected = {name: value for name, value in document['files'].items()
                if '/source/' in name or '/derived/' in name}
    require(corpus_inventory(root, scope, wg, kind) == expected,
            f'본문 manifest 밖의 {kind} 원문·변환본이 추가·삭제되었다')
    for row in document['pairs']:
        actual = [relative_file(root, path) for path in
                  material_bodies(locations['source'] / row['spec'] / row['release'], kind, module_loader)]
        require(actual == row.get('body_files'), f'원래 {kind} 처리기의 실제 본문 후보가 검증 manifest와 다르다')
    return document


def verified_cover_titles(root: Path, document: dict, kind: str, *, module_loader=None) -> tuple[dict, list]:
    module_loader = module_loader or load_module
    preparer = module_loader(Path('scripts/common/bootstrap/prepare_inputs.py'), 'bounded_title_preparer')
    titles, sources = {}, []
    for row in document['pairs']:
        cover = preparer.cover_metadata(root / row['cover'], kind, row['spec'])
        require(cover is not None and (cover['spec'], cover['release'], cover['version']) ==
                (row['spec'], row['release'], row['version']) and cover['title'].strip(),
                f'실제 {kind} 표지에서 규격·Release·판본과 일치하는 제목을 얻지 못했다')
        titles[row['spec']] = cover['title']
        sources.append({'document': row['cover'], 'sha256': document['files'][row['cover']],
                        'reader': 'prepare_inputs.py:cover_metadata'})
    return titles, sources


def references(root: Path, scope: dict, wg: str, kind: str, *, module_loader=None) -> dict:
    module_loader = module_loader or load_module
    document = body_manifest(root, scope, wg, kind, module_loader=module_loader)
    import pandas as pd
    titles, sources = verified_cover_titles(root, document, kind, module_loader=module_loader)
    locations = paths(root, scope, wg, kind)
    title_input = locations['work'] / 'spec-titles.json'
    save_json(root, title_input, {'_metadata': {'scope_digest': bs.selection_digest(scope),
                'sources': sources}, 'specs': titles})
    generator = module_loader(Path(f'scripts/tsg/RAN/formal/{wg}/phase-1/jsonld/02_reference_classes.py'),
                               'bounded_reference_generator')
    generator.SPEC_TITLES_FILE = title_input
    frames = [pd.DataFrame([{'Spec': row['spec'], 'Release': row['release']} for row in document['pairs']])]
    specs = generator.generate_specs(frames)
    releases = generator.generate_releases(frames)
    require(set(specs) == set(titles) and set(releases) == {row['release'] for row in document['pairs']},
            '원래 Phase1 reference generator의 선택 신원 집합이 다르다')
    locations['references'].mkdir(parents=True, exist_ok=True)
    for filename, cls, rows in (('specs', 'Spec', specs), ('releases', 'Release', releases)):
        generator.save_jsonld(rows, locations['references'] / (filename + '.jsonld'), cls)
    return {'specs': sorted(specs), 'releases': sorted(releases),
            'identity_source': f'verified_actual_{kind}_cover', 'title_sources': sources,
            'title_input': relative_file(root, title_input),
            'generator': 'phase-1/02_reference_classes.py:generate_specs/generate_releases'}


def reference_documents(root: Path, scope: dict, wg: str, kind: str, *, module_loader=None) -> list[dict]:
    module_loader = module_loader or load_module
    document = body_manifest(root, scope, wg, kind, module_loader=module_loader)
    titles, sources = verified_cover_titles(root, document, kind, module_loader=module_loader)
    expected_input = {'_metadata': {'scope_digest': bs.selection_digest(scope), 'sources': sources},
                      'specs': titles}
    locations = paths(root, scope, wg, kind)
    require(json.loads((locations['work'] / 'spec-titles.json').read_text()) == expected_input,
            'Phase1 reference generator의 제목 입력이 검증 표지와 다르다')
    directory = locations['references']
    require({path.relative_to(directory).as_posix() for path in all_files(root, directory)}
            == {'specs.jsonld', 'releases.jsonld'},
            '선택 Phase1 참조 영역에 선택 산출물 밖의 파일이 있다')
    specs, releases = [json.loads((directory / name).read_text())
                        for name in ('specs.jsonld', 'releases.jsonld')]
    spec_rows, release_rows = specs.get('@graph'), releases.get('@graph')
    require(isinstance(spec_rows, list) and len(spec_rows) == len(titles)
            and all(isinstance(row, dict) and row.get('@id') == 'tdoc:spec/' + str(row.get('tdoc:specNumber')).replace('.', '_')
                    and row.get('@type') == 'tdoc:Spec' and row.get('tdoc:specNumber') in titles
                    and row.get('tdoc:specTitle') == titles[row['tdoc:specNumber']]
                    and 'specRelease' not in row and 'tdoc:specRelease' not in row for row in spec_rows)
            and {row['tdoc:specNumber'] for row in spec_rows} == set(titles),
            '원래 Phase1 Spec JSON-LD가 실제 표지 신원·제목과 다르다')
    expected_releases = {row['release'] for row in document['pairs']}
    require(isinstance(release_rows, list) and len(release_rows) == len(expected_releases)
            and all(isinstance(row, dict) and row.get('tdoc:releaseName') in expected_releases
                    and row.get('@id') == 'tdoc:release/' + row['tdoc:releaseName'].replace('-', '_')
                    and row.get('@type') == 'tdoc:Release' for row in release_rows)
            and {row['tdoc:releaseName'] for row in release_rows} == expected_releases,
            '원래 Phase1 Release JSON-LD가 실제 표지 신원과 다르다')
    return [specs, releases]


def shacl_documents(root: Path, documents: list[dict], label: str) -> dict:
    from ontology.jsonld_context import require_core_rdf_targets
    from common.rdf_terms import normalize_string_literals
    from rdflib import Graph
    from pyshacl import validate
    data = Graph()
    for document in documents:
        data += require_core_rdf_targets(document)
    schema = Graph().parse(root / 'ontology/schema/tdoc-ontology.ttl')
    shapes = Graph().parse(root / 'ontology/schema/tdoc-ontology-shapes.ttl')
    conforms, _, report = validate(normalize_string_literals(data), shacl_graph=normalize_string_literals(shapes),
                                    ont_graph=schema, inference='none', do_owl_imports=False, advanced=False)
    require(conforms, f'선택 {label}의 연결된 전체 SHACL 검사 실패: ' + report[:6000])
    return {'passed': True, 'profile': 'authoritative_shapes_connected_selected_' + label,
            'triples': len(data), 'full_corpus_CQ_executed': False}
