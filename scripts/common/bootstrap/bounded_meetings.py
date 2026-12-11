#!/usr/bin/env python3
"""선택 회의의 실제 TDoc을 기존 Phase-0·1·6 처리기로 구축한다.

Spec: docs/common/process/internal_install_guide.md 회의 자료 선택 구축.
Ontology: 선택 TDoc·회의·참조 Spec 허브와 본문 청크의 신원을 대조한다.
Cycle: 공식 목록 → 원문 SHA → 목록 메타데이터 KG → 본문·표·그림·수식 → 로컬 VDB.
회의 보고서의 결정 추출은 Phase-2의 별도 작업이다. 이 경로는 TDoc 메타데이터와
본문 검색을 검증하며, 전체 자료 CQ나 TS·CR·TR 구축 결과를 대신하지 않는다.
배경: 선택한 회의의 원래 처리기를 연결해 개인 PC의 업무 범위를 단계적으로 구축한다.
사용: run_bootstrap.py가 고정된 scope와 단계 상태를 전달해 호출한다.
LLM 호출: 없음. urls/download는 공식 자료, embed/cq는 등록된 로컬 인코더를 사용한다.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stage_graph as sg
import bounded_scope as bs
import bounded_spec_sources as sources
from bootstrap_runtime import (Refused, file_hash, file_manifest, lock_fds, relative_file,
                               require_inherited_lock)
from atomic_io import write_json_atomic

ROOT = sg.PROJECT_ROOT
sys.path.insert(0, str(ROOT / 'scripts/common'))
ACTIONS = ('preflight', 'urls', 'download', 'transform', 'inputs', 'counts', 'jsonld', 'shacl',
           'provision', 'load', 'parse', 'media', 'metadata', 'embed', 'cq')
MEETING_SEED = {'tree': 'corpus', 'doc_type': 'meetings', 'slot': 'source', 'file': 'meeting_list.txt'}


def require(condition, message: str) -> None:
    if not condition:
        raise Refused(message)


def save_json(root: Path, path: Path, data) -> None:
    relative_file(root, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, data)


def read_json(root: Path, path: Path):
    relative_file(root, path)
    return json.loads(path.read_text(encoding='utf-8'))


def load_module(relative: Path, name: str):
    """WG별 원래 진입점을 현재 자식 프로세스에서 읽는다."""
    path = ROOT / relative
    spec = importlib.util.spec_from_file_location(name, path)
    require(spec is not None and spec.loader is not None, '원래 처리기 모듈을 읽지 못했다')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(module)
    return module


def run_cli(root: Path, relative: Path, *args: str) -> None:
    relative_file(root, root / relative)
    result = subprocess.run([sys.executable, '-B', str(root / relative), *map(str, args)],
                            cwd=root, pass_fds=lock_fds(root), check=False)
    require(result.returncode == 0,
            f'선택 회의 처리기가 실패했다: {relative.as_posix()} (exit {result.returncode})')


def formal(wg: str) -> Path:
    return Path('scripts/tsg/RAN/formal') / wg


def paths(root: Path, scope: dict, wg: str) -> dict[str, Path]:
    bs.validate_selection(scope)
    require(scope['selection']['data_kinds'] == ['tdoc'] and wg in scope['wgs'],
            'TDoc 구축의 선택 WG가 다르다')
    return {'source': sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='source', root=root),
            'derived': sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='derived', root=root),
            'input': sg.axis.tree_path('ontology_input', wg=wg, doc_type='meetings', root=root),
            'instances': sg.axis.tree_path('ontology_instances', wg=wg, phase=1, root=root),
            'chunks': sg.axis.tree_path('vectordb_parsed', wg=wg, doc_type='tdocs', root=root),
            'urls': sg.axis.tree_path('logs', wg=wg, phase=0, root=root) / 'urls',
            'work': bs.work_dir(root, scope, wg)}


def all_files(root: Path, base: Path) -> list[Path]:
    relative_file(root, base)
    result = []
    if base.exists():
        for path in sorted(base.rglob('*')):
            relative_file(root, path)
            if path.is_file():
                result.append(path)
    return result


def require_empty_workspace(root: Path, scope: dict) -> None:
    """초기 실행은 선택 WG의 생성 영역에서 prepare_scope의 초기 입력만 허용한다."""
    bs.validate_selection(scope)
    require(scope['selection']['data_kinds'] == ['tdoc'], '선택 회의 구축 범위가 아니다')
    allowed = set(scope.get('written', {}))
    roots = set()
    for wg in scope['wgs']:
        roots.add(bs.work_dir(root, scope, wg))
        roots.add(sg.axis.tree_path('ontology_intermediate', wg=wg, root=root))
        for tree in ('corpus', 'ontology_input', 'ontology_output', 'vectordb_parsed'):
            for kind in sg.axis.DOC_TYPES_BY_TREE[tree]:
                roots.add(sg.axis.tree_path(tree, wg=wg, doc_type=kind, root=root))
        for phase in range(1, 10):
            roots.add(sg.axis.tree_path('ontology_instances', wg=wg, phase=phase, root=root))
        for track in ('formal', 'email'):
            roots.add(sg.axis.tree_path('logs', wg=wg, track=track, root=root))
            if track == 'email':
                roots.add(sg.axis.tree_path('corpus', wg=wg, track=track, root=root))
    for base in sorted(roots):
        for path in all_files(root, base):
            require(relative_file(root, path) in allowed,
                    '선택 회의 구축은 빈 자료·산출 영역에서 시작한다. 기존 파일을 보존한다: '
                    + relative_file(root, path))


def selected_folders(root: Path, scope: dict, wg: str) -> list[str]:
    """추적되는 전체 회의 seed에서 같은 선택을 재현하고 준비된 목록의 SHA를 확인한다."""
    locations = paths(root, scope, wg)
    return check_selected_folders(root, scope, wg, source=locations['source'], work=locations['work'])


def check_selected_folders(root: Path, scope: dict, wg: str, *, source: Path, work: Path) -> list[str]:
    """TDoc·회의록 경로가 같은 회의 seed와 선택 목록의 신원을 검사한다."""
    bs.validate_selection(scope)
    require(bs.is_meeting_scope(scope) and wg in scope['wgs'], '회의 선택 범위의 WG·자료 종류가 다르다')
    relative_file(root, source)
    relative_file(root, work)
    seed = root / sg.seed_store(MEETING_SEED, wg).relative_to(sg.PROJECT_ROOT)
    relative_file(root, seed)
    names = sg.meeting_names(seed.read_text(encoding='utf-8'), wg)
    picked = sg.select_meetings(names, wg, scope['requested'][wg], scope.get('meeting_filters', {}).get(wg))
    require(picked and picked == scope.get('meetings', {}).get(wg), '회의 seed의 실제 선택과 고정 범위가 다르다')
    identities = [sg.meeting_identity(folder, wg) for folder in picked]
    require(all(identities) and len(identities) == len(set(identities)),
            '처리할 수 없는 회의나 같은 정규 회의의 대체 폴더가 겹친다. 정확한 회의 폴더를 선택한다')
    preflight_path = work / 'receipts/preflight.json'
    if preflight_path.exists():
        saved = read_json(root, preflight_path)
        require(saved.get('scope_digest') == bs.selection_digest(scope) and saved.get('wg') == wg
                and saved.get('result', {}).get('meeting_seed_sha256') == file_hash(seed),
                '초기 점검 이후 공식 회의 seed의 SHA가 달라졌다')
    listing = source / 'meeting_list.txt'
    relative_file(root, listing)
    require(listing.read_bytes() == ('\n'.join(picked) + '\n').encode('utf-8')
            and scope.get('written', {}).get(relative_file(root, listing)) == file_hash(listing),
            '실제 회의 목록·SHA가 준비된 선택 범위와 다르다')
    require(all(Path(name).name == name and name not in {'.', '..'} for name in picked),
            '회의 폴더 이름이 안전한 단일 경로 요소가 아니다')
    return picked


def corpus_inventory(root: Path, scope: dict, wg: str, *, derived: bool = True) -> dict[str, str]:
    locations = paths(root, scope, wg)
    selected = set(selected_folders(root, scope, wg))
    result = {}
    for slot in ('source', 'derived') if derived else ('source',):
        base = locations[slot]
        for path in all_files(root, base):
            parts = path.relative_to(base).parts
            require((slot == 'source' and parts == ('meeting_list.txt',))
                    or (len(parts) >= 2 and parts[0] in selected),
                    '선택 회의 밖의 원문·변환본이 있다: ' + relative_file(root, path))
            result[relative_file(root, path)] = file_hash(path)
    return result


def preflight(root: Path, scope: dict, wg: str) -> dict:
    folders = selected_folders(root, scope, wg)
    return {'scope_digest': bs.selection_digest(scope), 'namespace': scope['namespace'],
            'meetings': folders, 'meeting_seed_sha256': file_hash(
                root / sg.seed_store(MEETING_SEED, wg).relative_to(sg.PROJECT_ROOT)),
            'validation_scope': 'selected_meeting_TDocs', 'full_corpus_CQ_executed': False}


def url_contract(root: Path, scope: dict, wg: str):
    locations = paths(root, scope, wg)
    downloader = load_module(Path('scripts/common/bootstrap/download_meetings.py'), 'bounded_meeting_download')
    jobs = downloader.read_jobs(root, locations['urls'] / 'urls_aria2.txt', locations['source'])
    contract = downloader.scope_contract(root, wg, locations['source'], jobs)
    require(set(contract['meetings']) == set(selected_folders(root, scope, wg)),
            '공식 URL 목록의 회의 선택이 고정 범위와 다르다')
    return jobs, contract


def urls(root: Path, scope: dict, wg: str) -> dict:
    preflight(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-0/meetings/collect_urls.py')
    jobs, contract = url_contract(root, scope, wg)
    result = {'meetings': contract['meetings'], 'download_files': len(jobs),
              'free_bytes': shutil.disk_usage(root).free, 'download_bytes_known': False,
              'size_note': '파일 수는 공식 목록 실측이다. 원문·해제·벡터 총용량은 아직 측정하지 않았다.'}
    # 다운로드 전에 대상 파일 수와 현재 여유 공간을 보여 준다. 범위 크기를 전체 WG 참고치로 추정하지 않는다.
    print(json.dumps({'selected_meeting_download_plan': result}, ensure_ascii=False), flush=True)
    return result


def download(root: Path, scope: dict, wg: str) -> dict:
    from resource_budget import DiskBudget, read_policy
    locations = paths(root, scope, wg)
    jobs, contract = url_contract(root, scope, wg)
    policy = read_policy()
    capacity = DiskBudget(minimum_free_bytes=policy['minimum_free_bytes'],
               maximum_new_bytes=policy['maximum_new_bytes'], baselines=policy['disk_baselines']).check(
                   [{'path': root, 'required_bytes': 0}])
    require(capacity['state'] == 'ready', '선택 회의 다운로드 전 저장 공간 정책을 충족하지 못했다')
    run_cli(root, Path('scripts/common/bootstrap/download_meetings.py'), '--wg', wg, '--workers', '1')
    receipt = locations['urls'] / 'downloads.json'
    report = read_json(root, receipt)
    listing = locations['urls'] / 'urls_aria2.txt'
    require(report.get('wg') == wg and report.get('complete') is True
            and report.get('scope') == contract and report.get('listing_sha256') == file_hash(listing)
            and report.get('total_files') == len(jobs)
            and set(report.get('files', {})) == {row['path'] for row in jobs},
            '공식 원문 수집 완료·선택 조건·파일 집합이 다르다')
    inventory = corpus_inventory(root, scope, wg, derived=False)
    source_prefix = relative_file(root, locations['source']) + '/'
    require(set(inventory) == {row['path'] for row in jobs} | {source_prefix + 'meeting_list.txt'},
            '공식 다운로드 목록 밖의 원문이 있거나 받은 원문이 없다')
    for job in jobs:
        record = report['files'][job['path']]
        target = root / job['path']
        require(record.get('path') == job['path'] and record.get('url') == job['url']
                and record.get('sha256') == inventory[job['path']]
                and record.get('bytes') == target.stat().st_size and record.get('validation'),
                '다운로드 검증 기록과 실제 원문 신원이 다르다')
    evidence = [receipt, listing, locations['urls'] / 'listing_manifest.json',
                root / sg.seed_store(MEETING_SEED, wg).relative_to(sg.PROJECT_ROOT),
                *all_files(root, locations['urls'] / 'listing-pages')]
    document = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg,
                'meetings': selected_folders(root, scope, wg), 'files': {**inventory, **file_manifest(root, evidence)},
                'download_receipt': relative_file(root, receipt)}
    save_json(root, locations['work'] / 'source-manifest.json', document)
    source_manifest(root, scope, wg)
    return {'source_files': len(jobs), 'meetings': contract['meetings'],
            'source_manifest': relative_file(root, locations['work'] / 'source-manifest.json')}


def source_manifest(root: Path, scope: dict, wg: str) -> dict:
    locations = paths(root, scope, wg)
    path = locations['work'] / 'source-manifest.json'
    document = bs.validate_manifest(root, scope, path)
    require(document.get('wg') == wg and document.get('meetings') == selected_folders(root, scope, wg),
            '원문 manifest의 회의 범위가 다르다')
    prefix = relative_file(root, locations['source']) + '/'
    require(corpus_inventory(root, scope, wg, derived=False)
            == {name: sha for name, sha in document['files'].items() if name.startswith(prefix)},
            '다운로드 이후 회의 원문 파일이 추가·삭제·변경되었다')
    return document


def effective_folders(root: Path, scope: dict, wg: str) -> list[str]:
    document = source_manifest(root, scope, wg)
    receipt = read_json(root, root / document['download_receipt'])
    contract = receipt['scope']
    skipped = set(contract['excluded_by_normalizer']) | set(contract['official_inventory']['placeholder_aliases'])
    result = [folder for folder in document['meetings'] if folder not in skipped]
    require(result, '실제 TDoc 회의가 없는 선택 범위이다')
    return result


def transform(root: Path, scope: dict, wg: str) -> dict:
    document = source_manifest(root, scope, wg)
    for folder in effective_folders(root, scope, wg):
        run_cli(root, formal(wg) / 'phase-10/data-collection/02_extract_meeting.py', folder, '--wg', wg)
        run_cli(root, formal(wg) / 'phase-10/data-collection/03_transform_meeting.py', folder, '--wg', wg)
    source_manifest(root, scope, wg)
    inventory = corpus_inventory(root, scope, wg)
    require(any('/derived/' in name for name in inventory), '선택 회의의 해제·변환본이 없다')
    body = {**document, 'files': {**document['files'], **inventory}}
    save_json(root, paths(root, scope, wg)['work'] / 'body-manifest.json', body)
    return {'body_manifest': relative_file(root, paths(root, scope, wg)['work'] / 'body-manifest.json'),
            'derived_files': sum('/derived/' in name for name in inventory)}


def body_manifest(root: Path, scope: dict, wg: str) -> dict:
    source_manifest(root, scope, wg)
    document = bs.validate_manifest(root, scope, paths(root, scope, wg)['work'] / 'body-manifest.json')
    prefixes = tuple(relative_file(root, paths(root, scope, wg)[slot]) + '/' for slot in ('source', 'derived'))
    require(document.get('wg') == wg and document.get('meetings') == selected_folders(root, scope, wg)
            and corpus_inventory(root, scope, wg) == {
                name: sha for name, sha in document['files'].items() if name.startswith(prefixes)},
            '선택 회의 본문 manifest 밖의 원문·변환본이 추가·삭제·변경되었다')
    return document


def prepare_optional_titles(root: Path, scope: dict, wg: str) -> dict:
    """참조하는 Spec 허브는 생성하되 실제로 받지 않은 TS/TR 제목을 만들어 내지 않는다."""
    path = root / 'ontology/input/spec_titles.json'
    relative_file(root, path)
    created = not path.exists()
    if created:
        save_json(root, path, {'_metadata': {'source': 'selected_meeting_TDoc_references',
            'title_collection': 'not_requested', 'description': 'Spec numbers come from selected TDoc Lists; titles are optional.'},
            'specs': {}})
    document = read_json(root, path)
    require(isinstance(document, dict) and isinstance(document.get('specs'), dict)
            and all(isinstance(number, str) and bs.SPEC_RE.fullmatch(number)
                    and isinstance(title, str) and title.strip() for number, title in document['specs'].items()),
            '기존 Spec 제목 매핑의 형식이 다르다. 실제 표지 근거가 있는 매핑을 준비한다')
    result = {'path': relative_file(root, path), 'sha256': file_hash(path), 'created': created,
              'title_count': len(document['specs']), 'title_collection': 'not_requested',
              'optional_property': 'tdoc:specTitle', 'fabricated_titles': False}
    save_json(root, paths(root, scope, wg)['work'] / 'spec-title-status.json', result)
    return result


def inputs(root: Path, scope: dict, wg: str) -> dict:
    body_manifest(root, scope, wg)
    preparer = load_module(Path('scripts/common/bootstrap/prepare_inputs.py'), 'bounded_meeting_inputs')
    report = preparer.prepare_meetings(root, wg, require_final_report=False)
    require({row['folder'] for row in report['meetings']} == set(effective_folders(root, scope, wg)),
            '선택 회의와 실제 TDoc 목록 입력 승격 범위가 다르다')
    titles = prepare_optional_titles(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-1/jsonld/01_company_normalization.py',
            '--min-company-tdocs', str(scope.get('company_min_tdocs', 10)))
    return {'meetings': report['meetings'], 'outputs': report['outputs'], 'spec_titles': titles,
            'final_report_required': False}


def counts(root: Path, scope: dict, wg: str) -> dict:
    body_manifest(root, scope, wg)
    script = Path('scripts/common/bootstrap/prepare_phase1_counts.py')
    args = ('--wg', wg, '--scope-file', 'logs/common/bootstrap/scope.json')
    if wg == 'RAN1':
        run_cli(root, script, *args, '--source-only')
    run_cli(root, script, *args)
    path = root / f'logs/common/bootstrap/formal-p1-contracts/{wg}/expected-counts.json'
    return {'expected_counts': relative_file(root, path), 'sha256': file_hash(path)}


def jsonld(root: Path, scope: dict, wg: str) -> dict:
    body_manifest(root, scope, wg)
    for name in ('02_reference_classes.py', '03_tdoc_instances.py', '04_validation.py'):
        run_cli(root, formal(wg) / 'phase-1/jsonld' / name)
    locations = paths(root, scope, wg)
    documents = instance_documents(root, scope, wg)
    inputs_receipt = read_json(root, root / f'logs/common/bootstrap/inputs/meetings-{wg}.json')
    evidence = [root / row['path'] for row in inputs_receipt['outputs']]
    evidence += [root / f'logs/common/bootstrap/inputs/meetings-{wg}.json',
                 root / 'ontology/input/spec_titles.json',
                 root / f'logs/common/bootstrap/formal-p1-contracts/{wg}/expected-counts.json']
    evidence += all_files(root, root / f'ontology/intermediate/tsg/RAN/formal/{wg}/phase-1')
    evidence += all_files(root, locations['instances'])
    manifest = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg,
                'files': file_manifest(root, evidence)}
    save_json(root, locations['work'] / 'metadata-manifest.json', manifest)
    return {'documents': len(documents), 'tdocs': sum('tdoc:tdocNumber' in row for doc in documents for row in doc['@graph']),
            'validation': 'original_source_count_identity_and_properties'}


def instance_documents(root: Path, scope: dict, wg: str) -> list[dict]:
    body_manifest(root, scope, wg)
    return read_instance_documents(root, wg)


def read_instance_documents(root: Path, wg: str) -> list[dict]:
    """Phase-1 산출물을 읽는다. 초기·누적 범위의 SHA 검사는 각 실행기가 먼저 수행한다."""
    directory = sg.axis.tree_path('ontology_instances', wg=wg, phase=1, root=root)
    documents = []
    for path in all_files(root, directory):
        # 원래 생성기의 진단 기록은 manifest에 보존하고 RDF 데이터에서는 제외한다.
        if path.parent == directory and path.name in {
                'contact_scope.txt', 'duplicate_input_merge.txt', 'swapped_date_columns.txt',
                'skipped_non_tdoc_files.txt'}:
            continue
        require(path.suffix == '.jsonld', 'Phase-1 산출 영역에 알려지지 않은 파일이 있다: ' + path.name)
        data = read_json(root, path)
        require(isinstance(data, dict) and isinstance(data.get('@graph'), list), 'Phase-1 JSON-LD 객체·@graph가 다르다')
        documents.append(data)
    require(documents and any('tdoc:tdocNumber' in row for doc in documents for row in doc['@graph']),
            '선택 TDoc JSON-LD가 없다')
    return documents


def metadata_manifest(root: Path, scope: dict, wg: str) -> dict:
    instance_documents(root, scope, wg)
    return bs.validate_manifest(root, scope, paths(root, scope, wg)['work'] / 'metadata-manifest.json')


def shacl(root: Path, scope: dict, wg: str) -> dict:
    metadata_manifest(root, scope, wg)
    return validate_connected_documents(root, instance_documents(root, scope, wg))


def validate_connected_documents(root: Path, documents: list[dict]) -> dict:
    """초기 또는 누적 Phase-1 문서 전체의 클래스·교차노드·논리 제약을 검사한다."""
    require(isinstance(documents, list) and documents
            and all(isinstance(document, dict) and isinstance(document.get('@graph'), list) for document in documents)
            and any(isinstance(row, dict) and 'tdoc:tdocNumber' in row
                    for document in documents for row in document['@graph']),
            '연결 SHACL 검사에는 실제 TDoc JSON-LD 문서가 필요하다')
    from ontology.jsonld_context import require_core_rdf_targets
    from common.rdf_terms import normalize_string_literals
    from rdflib import Graph
    from pyshacl import validate
    from validate_formal_shacl import build_profile
    graph = Graph()
    for document in documents:
        graph += require_core_rdf_targets(document)
    schema = Graph().parse(root / 'ontology/schema/tdoc-ontology.ttl')
    shapes = Graph().parse(root / 'ontology/schema/tdoc-ontology-shapes.ttl')
    # 원래 Phase-1 게이트의 속성 표현 검사와 정본의 논리·교차노드 제약을 함께 적용한다.
    profile, _ = build_profile(schema, shapes, phase=1)
    shapes += profile
    conforms, _, report = validate(normalize_string_literals(graph),
        shacl_graph=normalize_string_literals(shapes), ont_graph=schema,
        inference='none', do_owl_imports=False, advanced=False)
    require(conforms, '선택 회의의 연결된 Phase-1 SHACL 실패: ' + report[:6000])
    return {'passed': True, 'profile': 'connected_selected_phase1_TDoc_metadata', 'triples': len(graph),
            'full_corpus_CQ_executed': False}


def provision(root: Path, scope: dict, wg: str) -> dict:
    metadata_manifest(root, scope, wg)
    run_cli(root, Path('scripts/common/infra/provision_neo4j_instance.py'), '--wg', wg, '--phase', '1')
    result = subprocess.run(['docker', 'compose', '--project-name', 'qdrant', '-f',
        str(root / 'scripts/common/infra/qdrant/docker-compose.yml'), 'up', '-d'],
        cwd=root, pass_fds=lock_fds(root), check=False)
    require(result.returncode == 0, '선택 회의의 공용 Qdrant 서비스를 준비하지 못했다')
    return {'neo4j': wg, 'qdrant': 'shared', 'namespace': scope['namespace']}


def load(root: Path, scope: dict, wg: str) -> dict:
    metadata_manifest(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-1/neo4j/01_load_kg.py')
    return {'loader': 'original_phase1_metadata_loader', 'manual_cypher_patch': False}


def normalizer(wg: str):
    return load_module(formal(wg) / 'phase-10/core/config_loader.py', 'bounded_meeting_identity_' + wg)


def parsed_meetings(root: Path, scope: dict, wg: str) -> list[str]:
    module = normalizer(wg)
    expected = {module.normalize_meeting_id(folder, wg=wg) for folder in effective_folders(root, scope, wg)}
    directory = paths(root, scope, wg)['chunks']
    names = []
    if directory.is_dir():
        for child in sorted(directory.iterdir()):
            relative_file(root, child)
            if child.is_dir():
                require(module.canonicalize_meeting_id(child.name, wg=wg) in expected,
                        '선택 회의 밖의 파싱 산출물이 있다: ' + child.name)
                names.append(child.name)
    require(names and {module.canonicalize_meeting_id(name, wg=wg) for name in names} == expected,
            '선택 회의의 실제 파싱 산출 디렉토리가 누락되었다')
    return names


def parse(root: Path, scope: dict, wg: str) -> dict:
    metadata_manifest(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-6/tdoc-parser/03_parse_full_scope.py',
            '--wg', wg, '--workers', '1', '--resume', '--meetings', ','.join(effective_folders(root, scope, wg)))
    return {'parsed_meetings': parsed_meetings(root, scope, wg), 'workers': 1}


def media(root: Path, scope: dict, wg: str) -> dict:
    metadata_manifest(root, scope, wg)
    names = parsed_meetings(root, scope, wg)
    for meeting in names:
        for script in ('04_enhance_figures.py', '05_enhance_equations.py', '06_update_chunks.py', '07_rechunk_all.py'):
            args = ['--wg', wg, '--meeting', meeting, '--workers', '1']
            if script != '07_rechunk_all.py':
                args.append('--resume')
            run_cli(root, formal(wg) / 'phase-6/tdoc-parser' / script, *args)
    return {'meetings': names, 'media': ['tables', 'figures', 'equations'], 'parser': 'original_phase6_media_and_rechunk'}


def metadata(root: Path, scope: dict, wg: str) -> dict:
    metadata_manifest(root, scope, wg)
    parsed_meetings(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-6/metadata/01_enrich_metadata.py', '--wg', wg)
    chunks = chunk_rows(root, scope, wg)
    locations = paths(root, scope, wg)
    save_json(root, locations['work'] / 'chunks-manifest.json',
              {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg,
               'files': file_manifest(root, all_files(root, locations['chunks']))})
    return {'chunks': len(chunks), 'meetings': parsed_meetings(root, scope, wg)}


def chunk_rows(root: Path, scope: dict, wg: str) -> list[dict]:
    metadata_manifest(root, scope, wg)
    names = parsed_meetings(root, scope, wg)
    return read_chunk_rows(root, wg, names)


def read_chunk_rows(root: Path, wg: str, names: list[str]) -> list[dict]:
    """실행기가 검증한 초기·누적 회의 폴더에서 원래 적재기의 청크 계약을 적용한다."""
    require(names and len(names) == len(set(names)), '검증할 파싱 회의를 중복 없이 명시한다')
    loader = load_module(formal(wg) / 'phase-6/qdrant/02_load_qdrant.py', 'bounded_meeting_chunk_loader')
    missing = []
    directory = sg.axis.tree_path('vectordb_parsed', wg=wg, doc_type='tdocs', root=root)
    rows = list(loader.load_chunks_from_directory(directory, meetings=names, no_output=missing))
    require(not missing, '선택 회의에 chunks.json이 없는 파싱 폴더가 있다')
    loader._accept_chunks(rows)
    rows, _ = loader.drop_misplaced(rows)
    rows = [row for row in rows if row['content'].strip()]
    require(rows, '선택 회의의 검색 가능한 본문 청크가 없다')
    require(not loader.report_id_collisions(rows), '선택 회의의 서로 다른 청크가 같은 벡터 ID를 사용한다')
    require(len({row['chunkId'] for row in rows}) == len(rows), '선택 청크 ID가 중복되었다')
    return rows


def chunks_manifest(root: Path, scope: dict, wg: str) -> dict:
    chunk_rows(root, scope, wg)
    locations = paths(root, scope, wg)
    document = bs.validate_manifest(root, scope, locations['work'] / 'chunks-manifest.json')
    require(file_manifest(root, all_files(root, locations['chunks'])) == document['files'],
            '임베딩 입력 동결 이후 파싱 파일이 추가·삭제·변경되었다')
    return document


def embed(root: Path, scope: dict, wg: str) -> dict:
    chunks_manifest(root, scope, wg)
    rows = chunk_rows(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-6/qdrant/02_load_qdrant.py', '--wg', wg, '--resume',
            '--collection', wg.lower() + '_tdoc_chunks', '--meetings', ','.join(parsed_meetings(root, scope, wg)))
    chunks_manifest(root, scope, wg)
    return {'collection': wg.lower() + '_tdoc_chunks', 'input_chunks': len(rows), 'loader': 'original_local_TDoc_loader'}


def verify_kg_rows(expected: list[dict], rows: list[dict], *, expected_meetings: set[str],
                   physical_tdocs: set[str]) -> None:
    """목록 JSON-LD 신원은 정확히 대조하고 원래 파서가 보완한 노드는 실제 본문에 한정한다."""
    wanted = {(row['@id'], row['tdoc:tdocNumber'], row['presentedAt']) for row in expected}
    actual = Counter((row['id'], row['number'], row['meeting']) for row in rows)
    require(all(actual[value] == 1 for value in wanted), '범위 CQ: TDoc 목록 신원·회의 연결이 KG와 다르다')
    for row in rows:
        key = (row['id'], row['number'], row['meeting'])
        if key not in wanted:
            require(row.get('created_by') == 'phase-6-backfill' and row['number'] in physical_tdocs
                    and row.get('canonical_meeting') in expected_meetings and actual[key] == 1,
                    '범위 CQ: 선택 목록·실제 본문으로 설명되지 않는 KG TDoc이 있다')


def verify_document_meetings(documents: list[dict], meetings: set[str]) -> list[dict]:
    """생성된 회의 노드와 모든 TDoc의 presentedAt가 승인한 회의 집합에 속하는지 확인한다."""
    meeting_rows, tdocs = [], []
    for document in documents:
        for row in document['@graph']:
            types = row.get('@type', [])
            types = types if isinstance(types, list) else [types]
            if 'tdoc:Meeting' in types:
                meeting_rows.append(row)
            if 'tdoc:tdocNumber' in row:
                tdocs.append(row)
    require(Counter(row.get('tdoc:canonicalMeetingNumber') for row in meeting_rows)
            == Counter({meeting: 1 for meeting in meetings}),
            '범위 CQ: 생성된 Meeting 목록이 승인한 실제 회의 집합과 다르다')
    meeting_ids = {row['@id'] for row in meeting_rows}
    require(len(meeting_ids) == len(meeting_rows) and tdocs
            and all(row.get('presentedAt') in meeting_ids for row in tdocs),
            '범위 CQ: 생성된 TDoc의 회의 연결이 승인한 Meeting 집합 밖에 있다')
    return tdocs


def verify_vector_rows(expected: list[dict] | dict[str, dict], points, seen: set[str], *,
                       dimension: int,
                       expected_ids: dict[str, int] | None = None) -> None:
    """저장 벡터의 수치와 실제 입력의 본문·회의·청크 신원을 대조한다."""
    wanted = expected if isinstance(expected, dict) else {row['chunkId']: row for row in expected}
    for point in points:
        payload = point.payload or {}
        key = payload.get('chunkId')
        require(key in wanted and key not in seen, '범위 CQ: 범위 밖 또는 중복 벡터 청크가 있다')
        require(all(payload.get(field) == wanted[key][field] for field in
                    ('tdocNumber', 'meetingId', 'content', 'chunkIndex', 'sectionTitle')),
                '범위 CQ: 실제 본문·회의·청크 신원과 벡터 payload가 다르다')
        require(all(payload.get(field) == wanted[key].get(field) for field in
                    ('type', 'tokenCount', 'release', 'agendaItem', 'title', 'chunkType') if field in wanted[key]),
                '범위 CQ: 벡터 payload의 문서 메타데이터가 실제 임베딩 입력과 다르다')
        if 'source' in wanted[key]:
            source, actual_source = wanted[key]['source'], payload.get('source')
            require(isinstance(source, list) and isinstance(actual_source, list)
                    and all(isinstance(value, str) for value in source + actual_source)
                    and set(source) == set(actual_source),
                    '범위 CQ: 벡터 payload의 제출 회사가 실제 임베딩 입력과 다르다')
        if expected_ids is not None:
            require(point.id == expected_ids[key], '범위 CQ: 원래 적재기의 벡터 포인트 ID와 다르다')
        require(sources.valid_dense_vector(getattr(point, 'vector', None), dimension, normalized=True),
                '범위 CQ: 저장 벡터의 차원·유한수·단위 norm이 등록 인코더와 다르다')
        seen.add(key)


def cq(root: Path, scope: dict, wg: str) -> dict:
    chunks_manifest(root, scope, wg)
    return validate_cumulative_tdocs(root, wg, instance_documents(root, scope, wg),
        chunk_rows(root, scope, wg), effective_folders(root, scope, wg), parsed_meetings(root, scope, wg))


def validate_cumulative_tdocs(root: Path, wg: str, documents: list[dict], chunks: list[dict],
                              folders: list[str], parsed_names: list[str]) -> dict:
    """초기·누적 자료의 KG·저장 벡터·실제 검색을 같은 기준으로 검사한다.

    누적 TDoc마다 대표 청크 하나를 재인코딩하므로 검증 시간은 문서 수에 따라 증가한다.
    저장 벡터는 최대 256포인트씩 읽고 대표 본문도 한 번에 하나씩 인코딩한다.
    """
    from common import credentials
    from common.qdrant_generation import check_scroll_progress
    from neo4j import GraphDatabase
    from qdrant_client import QdrantClient
    from types import SimpleNamespace
    require(documents and chunks and folders and parsed_names, '범위 CQ의 목록·본문·회의 입력이 비었다')
    identities = normalizer(wg)
    meetings = {identities.normalize_meeting_id(folder, wg=wg) for folder in folders}
    require('' not in meetings and {identities.canonicalize_meeting_id(name, wg=wg) for name in parsed_names} == meetings,
            '범위 CQ의 실제 파싱 회의와 선택한 공식 회의가 다르다')
    expected = verify_document_meetings(documents, meetings)
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            rows = session.execute_read(lambda tx: [dict(row) for row in tx.run(
                'MATCH (t:Tdoc) OPTIONAL MATCH (t)-[:PRESENTED_AT]->(m:Meeting) '
                'RETURN t.id AS id,t.tdocNumber AS number,m.id AS meeting,'
                'm.canonicalMeetingNumber AS canonical_meeting,t._createdBy AS created_by')])
    verify_kg_rows(expected, rows, expected_meetings=meetings,
                   physical_tdocs={row['tdocNumber'] for row in chunks})
    post = load_module(formal(wg) / 'phase-10/validation/post_validate.py', 'bounded_meeting_cq')
    config = SimpleNamespace(wg=wg, neo4j_uri=sg.axis.bolt_uri(wg), neo4j_user=credentials.neo4j_auth()[0],
        neo4j_password=credentials.neo4j_auth()[1], neo4j_database='neo4j', qdrant_host='localhost',
        qdrant_port=6333, qdrant_tdoc_collection=wg.lower() + '_tdoc_chunks',
        derived_dir=sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='derived', root=root))
    checks = []
    for meeting in sorted(meetings):
        with post.PostValidator(config, meeting) as validator:
            results = [validator._cq_k1(), validator._cq_k2(), validator._cq_k4(), validator._cq_k5(),
                       *validator.run_vdb_validation()]
            require(results and all(row.passed for row in results),
                    '범위 CQ: 대상 회의 KG/VDB 검사 실패: ' + ', '.join(row.cq_id for row in results if not row.passed))
            checks.extend({'meeting': meeting, 'id': row.cq_id, 'passed': row.passed, 'value': row.value,
                           'detail': row.detail} for row in results)
    collection = wg.lower() + '_tdoc_chunks'
    client = QdrantClient(url='http://localhost:6333', timeout=120)
    seen = set()
    wanted_chunks = {row['chunkId']: row for row in chunks}
    loader = load_module(formal(wg) / 'phase-6/qdrant/02_load_qdrant.py', 'bounded_meeting_cq_loader')
    expected_ids = {row['chunkId']: loader.generate_point_id(row['tdocNumber'], row['chunkIndex']) for row in chunks}
    try:
        dimension = sources.verify_dense_collection(client, collection)
        samples, sampled_docs = {}, set()
        for row in chunks:
            if row['tdocNumber'] in sampled_docs:
                continue
            identity = expected_ids[row['chunkId']]
            require(identity not in samples and isinstance(row['content'], str) and row['content'].strip(),
                    '범위 CQ: TDoc 대표 본문의 point ID가 겹치거나 입력이 비었다')
            # 원래 TDoc 적재기는 공백을 보존한 content를 문서 모드로 전달한다.
            samples[identity] = row['content']
            sampled_docs.add(row['tdocNumber'])
        document_checks = []
        offset, offsets = None, set()
        while True:
            points, next_offset = client.scroll(collection_name=collection, limit=256, offset=offset,
                                                 with_payload=True, with_vectors=True)
            verify_vector_rows(wanted_chunks, points, seen, dimension=dimension, expected_ids=expected_ids)
            stored = {point.id: point.vector for point in points if point.id in samples}
            if stored:
                document_checks.extend(sources.verify_document_vector_samples(
                    collection, {identity: samples[identity] for identity in stored}, stored))
            check_scroll_progress(next_offset, offsets)
            if next_offset is None:
                break
            offset = next_offset
        require(seen == {row['chunkId'] for row in chunks}, '범위 CQ: 실제 입력의 벡터 청크가 누락되었다')
        require({row['point_id'] for row in document_checks} == samples.keys(),
                '범위 CQ: TDoc 대표 본문의 저장 벡터 대조가 누락되었다')
    finally:
        client.close()
    search = load_module(formal(wg) / 'phase-6/validation/04_validate_search.py', 'bounded_meeting_search')
    searcher = search.SearchClient(search.Config(collection_name=collection))
    probes = []
    try:
        for meeting in parsed_names:
            row = next(chunk for chunk in chunks if chunk['meetingId'] == meeting)
            query = row['sectionTitle'] or row['content']
            hits = searcher.search(query, top_k=1, meeting_id_filter=meeting)
            require(hits and all(hit['meetingId'] == meeting
                    and any(chunk['tdocNumber'] == hit['tdocNumber'] and chunk['meetingId'] == meeting for chunk in chunks)
                    for hit in hits), '범위 CQ: 실제 로컬 검색에서 선택 회의의 본문을 얻지 못했다')
            probes.append({'meeting': meeting, 'query': query, 'tdocs': [hit['tdocNumber'] for hit in hits]})
    finally:
        searcher.close()
    import run_bootstrap
    return {'passed': True, 'validation_scope': 'selected_meeting_TDocs', 'meetings': sorted(meetings),
            'kg_tdocs': len(rows), 'vector_chunks': len(seen), 'questions': checks, 'search_probes': probes,
            'stored_vector_dimension': dimension, 'document_vector_samples': document_checks,
            'neo4j': run_bootstrap.neo4j_checkpoint(wg),
            'qdrant': {'collection': collection, **run_bootstrap.qdrant_checkpoint()[collection]},
            'full_corpus_CQ_executed': False, 'resolution_CQ_executed': False,
            'title_collection': 'not_requested'}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--action', required=True, choices=ACTIONS)
    parser.add_argument('--wg', required=True, choices=[f'RAN{n}' for n in range(1, 6)])
    args = parser.parse_args(argv)
    try:
        require_inherited_lock(ROOT)
        scope = bs.load_contract(ROOT)
        require(scope is not None, '선택 회의 구축 범위가 없다')
        state = read_json(ROOT, ROOT / 'logs/common/bootstrap/state.json')
        key = f'bounded.meetings.{args.action}@{args.wg}'
        require(state.get('context', {}).get('scope') == scope
                and state.get('steps', {}).get(key, {}).get('status') == 'running',
                '제한 처리기는 실행기의 고정 범위·running 단계 안에서 실행한다')
        result = globals()[args.action](ROOT, scope, args.wg)
        save_json(ROOT, paths(ROOT, scope, args.wg)['work'] / 'receipts' / (args.action + '.json'),
                  {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': args.wg,
                   'action': args.action, 'result': result})
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (Refused, OSError, ValueError, KeyError, TypeError) as error:
        message = str(error) if isinstance(error, Refused) else type(error).__name__
        print('선택 회의 구축 거절: ' + message, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
