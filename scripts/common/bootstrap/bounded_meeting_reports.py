#!/usr/bin/env python3
"""선택 회의의 공식 목록·최종 회의록을 원래 Phase-1·2 처리기로 구축한다.

Spec: docs/common/process/internal_install_guide.md 자료별 선택 구축.
Ontology: 실제 목록의 Meeting/Tdoc/Agenda와 원문 Resolution, 결정 본문 벡터.
Cycle: 공식 목록 → 선택 원문 SHA → native 파싱·JSON-LD·SHACL → KG·VDB·범위 CQ.
TDoc 목록은 참조 신원의 근거로 사용한다. TDoc 본문 일괄 수집은 별도 경로다.
사용: run_bootstrap.py의 고정 scope·running 단계·상속 잠금 안에서 실행한다.
LLM 호출: 없음. embed/cq는 등록된 로컬 인코더를 사용한다.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing, contextmanager
import importlib.util
import hashlib
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bounded_meetings as meetings
import bounded_scope as bs
import bounded_spec_sources as sources
import stage_graph as sg
from bootstrap_runtime import Refused, file_hash, file_manifest, relative_file, require_inherited_lock

ROOT = sg.PROJECT_ROOT
sys.path.insert(0, str(ROOT / 'scripts/common'))
ACTIONS = ('preflight', 'urls', 'download', 'transform', 'parse', 'jsonld', 'shacl',
           'provision', 'load', 'chunks', 'embed', 'cq')
PROFILE = 'selected_final_meeting_reports'
STAGE_PREFIX = 'bounded.meeting_reports'
require = meetings.require
read_json = meetings.read_json
save_json = meetings.save_json
run_cli = meetings.run_cli
all_files = meetings.all_files
formal = meetings.formal
require_empty_workspace = sources.require_empty_workspace


@contextmanager
def native_environment(root: Path, wg: str):
    """action 종료·실패 후 WG의 flat import와 검색 경로를 원래 상태로 돌린다."""
    previous_paths, previous_modules = list(sys.path), dict(sys.modules)
    owned = (root / formal(wg)).resolve()
    try:
        yield
    finally:
        sys.path[:] = previous_paths
        for name, module in list(sys.modules.items()):
            filename = getattr(module, '__file__', None)
            if name.startswith('_bounded_reports_') or (isinstance(filename, str)
                    and Path(filename).resolve().is_relative_to(owned)):
                if name in previous_modules:
                    sys.modules[name] = previous_modules[name]
                else:
                    sys.modules.pop(name, None)


def paths(root: Path, scope: dict, wg: str) -> dict[str, Path]:
    bs.validate_selection(scope)
    require(scope['selection']['data_kinds'] == ['meetings'] and wg in scope['wgs'],
            '최종 회의록 단독 선택 범위의 WG만 처리한다')
    return {'source': sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='source', root=root),
            'derived': sg.axis.tree_path('corpus', wg=wg, doc_type='meetings', slot='derived', root=root),
            'input': sg.axis.tree_path('ontology_input', wg=wg, doc_type='meetings', root=root),
            'parsed': sg.axis.tree_path('ontology_output', wg=wg, doc_type='parsed_reports', root=root),
            'references': sg.axis.tree_path('ontology_instances', wg=wg, phase=1, root=root),
            'instances': sg.axis.tree_path('ontology_instances', wg=wg, phase=2, root=root),
            'urls': sg.axis.tree_path('logs', wg=wg, phase=0, root=root) / 'urls',
            'work': bs.material_work_dir(root, scope, wg, 'meetings')}


def selected_folders(root: Path, scope: dict, wg: str) -> list[str]:
    locations = paths(root, scope, wg)
    return meetings.check_selected_folders(root, scope, wg,
        source=locations['source'], work=locations['work'])


def native(root: Path, wg: str, phase: int, filename: str):
    """한 action 프로세스에서 해당 WG의 실제 모듈만 사용한다."""
    path = root / formal(wg) / f'phase-{phase}' / filename
    relative_file(root, path)
    parser = sys.modules.get('report_parser')
    if phase == 2 and parser is not None:
        require(Path(parser.__file__).resolve().parent == path.parent.resolve(),
                '서로 다른 WG의 native report_parser를 한 프로세스에 섞지 않는다')
    key = '_bounded_reports_' + wg + '_' + str(phase) + '_' + path.stem
    spec = importlib.util.spec_from_file_location(key, path)
    require(spec is not None and spec.loader is not None, '원래 회의록 처리기를 읽지 못했다')
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    sys.path.insert(0, str(path.parent))
    spec.loader.exec_module(module)
    return module


def normalizer(root: Path, wg: str):
    return native(root, wg, 10, 'core/config_loader.py')


def manifest(root: Path, scope: dict, wg: str, name: str) -> dict:
    document = bs.validate_manifest(root, scope, paths(root, scope, wg)['work'] / (name + '-manifest.json'))
    require(document.get('meetings') == selected_folders(root, scope, wg),
            '회의록 manifest의 실제 회의 폴더가 고정 범위와 다르다')
    return document


def seal(root: Path, scope: dict, wg: str, name: str, files, **extra) -> dict:
    document = {'schema': 1, 'kind': 'meetings', 'scope_digest': bs.selection_digest(scope),
                'wg': wg, 'meetings': selected_folders(root, scope, wg),
                'files': file_manifest(root, files), **extra}
    save_json(root, paths(root, scope, wg)['work'] / (name + '-manifest.json'), document)
    return document


def preflight(root: Path, scope: dict, wg: str) -> dict:
    sources.require_local_neo4j_target(root, wg)
    folders = selected_folders(root, scope, wg)
    seed = root / sg.seed_store(meetings.MEETING_SEED, wg).relative_to(sg.PROJECT_ROOT)
    return {'meetings': folders, 'meeting_seed_sha256': file_hash(seed),
            'validation_scope': PROFILE, 'tdoc_body_download': False,
            'full_corpus_CQ_executed': False, 'namespace': scope['namespace']}


def url_contract(root: Path, scope: dict, wg: str):
    import download_meetings as downloads
    locations = paths(root, scope, wg)
    selected_folders(root, scope, wg)
    jobs = downloads.read_jobs(root, locations['urls'] / 'urls_aria2.txt', locations['source'])
    contract = downloads.scope_contract(root, wg, locations['source'], jobs)
    return jobs, contract


def selected_jobs(root: Path, scope: dict, wg: str, jobs: list[dict], contract: dict) -> list[dict]:
    """공식 목록에 있는 목록·회의록만 고른다. 일반 Docs/Rn-번호.zip은 수신하지 않는다."""
    locations = paths(root, scope, wg)
    recognizer = native(root, wg, 10, 'core/minutes_recognizer.py')
    source_relative = locations['source'].relative_to(root)
    folders = set(selected_folders(root, scope, wg))
    picked, coverage = [], {folder: set() for folder in folders}
    office = {'.xlsx', '.xlsm', '.xls', '.doc', '.docx', '.docm', '.zip', '.7z', '.rar'}
    for original in jobs:
        local = Path(original['path']).relative_to(source_relative)
        require(len(local.parts) >= 3 and local.parts[0] in folders,
                '공식 목록에 선택 밖 회의나 자료 폴더가 있다')
        filename = local.name
        if Path(filename).suffix.lower() not in office:
            continue
        lower = filename.lower()
        if 'tdoc_list' in lower:
            role = 'tdoc_list_metadata'
        else:
            # 원래 recognizer는 Report 안의 번호 전용 파일도 회의록 후보로 본다.
            # Docs에서는 report/minutes라는 이름 근거까지 요구한다.
            in_reports = recognizer.is_report_dir(local.parts[1])
            named_report = bool(re.search(r'report|minutes', lower))
            rank = recognizer.classify(filename)
            if not ((in_reports or named_report) and rank is not None
                    and rank >= recognizer.RANK_PUBLISHED):
                continue
            role = 'final_report_candidate'
        job = dict(original, role=role)
        for field, table in (('source_transport', 'special_downloads'), ('name_mapping', 'name_mappings')):
            if job['path'] in contract['official_inventory'][table]:
                job[field] = contract['official_inventory'][table][job['path']]
        picked.append(job)
        coverage[local.parts[0]].add(role)
    excluded = set(contract['excluded_by_normalizer']) | set(contract['official_inventory']['placeholder_aliases'])
    for folder in sorted(folders - excluded):
        require(coverage[folder] == {'tdoc_list_metadata', 'final_report_candidate'},
                '선택 회의의 공식 목록에서 TDoc_List와 최종 회의록 후보를 확인하지 못했다: ' + folder)
    require(picked and folders - excluded, '구축할 최종 회의록 원문이 없다')
    return picked


def urls(root: Path, scope: dict, wg: str) -> dict:
    preflight(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-0/meetings/collect_urls.py')
    jobs, contract = url_contract(root, scope, wg)
    picked = selected_jobs(root, scope, wg, jobs, contract)
    listing = paths(root, scope, wg)['urls']
    files = [listing / 'urls_aria2.txt', listing / 'listing_manifest.json']
    files += all_files(root, listing / 'listing-pages')
    seal(root, scope, wg, 'urls', files, selected_jobs=picked, official_inventory=contract)
    return {'official_listed_files': len(jobs), 'selected_download_files': len(picked),
            'tdoc_body_download': False, 'selection': 'official_TDoc_List_and_report_candidates'}


def corpus_inventory(root: Path, scope: dict, wg: str, *, derived=False) -> dict[str, str]:
    locations = paths(root, scope, wg)
    allowed = set(selected_folders(root, scope, wg))
    files = []
    for slot in ('source', 'derived') if derived else ('source',):
        for path in all_files(root, locations[slot]):
            local = path.relative_to(locations[slot])
            require((slot == 'source' and local.parts == ('meeting_list.txt',))
                    or (len(local.parts) >= 2 and local.parts[0] in allowed),
                    '회의록 원문·변환 영역에 선택 밖 회의 파일이 있다')
            files.append(path)
    return file_manifest(root, files)


def download(root: Path, scope: dict, wg: str) -> dict:
    import download_meetings as downloads
    from resource_budget import DiskBudget, read_policy
    proof = manifest(root, scope, wg, 'urls')
    jobs, contract = url_contract(root, scope, wg)
    selected = selected_jobs(root, scope, wg, jobs, contract)
    require(proof['selected_jobs'] == selected and proof['official_inventory'] == contract,
            '다운로드 직전 공식 회의록 선택이 바뀌었다')
    policy = read_policy()
    capacity = DiskBudget(minimum_free_bytes=policy['minimum_free_bytes'],
        maximum_new_bytes=policy['maximum_new_bytes'], baselines=policy['disk_baselines']).check(
            [{'path': root, 'required_bytes': 0}])
    require(capacity['state'] == 'ready', '회의록 다운로드 전 저장 공간 정책을 충족하지 못했다')
    locations = paths(root, scope, wg)
    receipt = locations['work'] / 'downloads.json'
    state = read_json(root, receipt) if receipt.exists() else {
        'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg,
        'jobs': selected, 'files': {}, 'complete': False}
    require(state.get('scope_digest') == bs.selection_digest(scope) and state.get('wg') == wg
            and state.get('jobs') == selected and isinstance(state.get('files'), dict)
            and set(state['files']) <= {job['path'] for job in selected},
            '회의록 다운로드 재개 검증 기록의 범위가 다르다')
    allowed = {relative_file(root, locations['source'] / 'meeting_list.txt')} | {job['path'] for job in selected}
    require(set(corpus_inventory(root, scope, wg)) <= allowed,
            '회의록 전용 다운로드 영역에 선택하지 않은 원문이 있다')
    state['complete'] = False
    save_json(root, receipt, state)
    for job in selected:
        record = downloads.download_one(root, locations['source'], job, state['files'].get(job['path']),
                                       locations['work'] / 'file-receipts')
        state['files'][job['path']] = record
        save_json(root, receipt, state)
    require(url_contract(root, scope, wg) == (jobs, contract), '다운로드 중 공식 회의 목록이 바뀌었다')
    state['complete'] = True
    save_json(root, receipt, state)
    evidence = [root / name for name in proof['files']]
    evidence += [root / name for name in corpus_inventory(root, scope, wg)]
    evidence += [receipt, *all_files(root, locations['work'] / 'file-receipts')]
    seal(root, scope, wg, 'source', evidence, selected_jobs=selected)
    source_manifest(root, scope, wg)
    return {'downloaded_files': len(selected), 'tdoc_body_download': False}


def source_manifest(root: Path, scope: dict, wg: str) -> dict:
    proof = manifest(root, scope, wg, 'source')
    urls_proof = manifest(root, scope, wg, 'urls')
    locations = paths(root, scope, wg)
    state = read_json(root, locations['work'] / 'downloads.json')
    selected = proof['selected_jobs']
    require(selected == urls_proof['selected_jobs'] and state.get('complete') is True
            and state.get('jobs') == selected and set(state.get('files', {})) == {row['path'] for row in selected},
            '회의록 다운로드의 선택 원문·완료 검증 기록이 다르다')
    for job in selected:
        record = state['files'][job['path']]
        path = root / job['path']
        require(all(record.get(key) == value for key, value in job.items())
                and path.stat().st_size == record.get('bytes') and file_hash(path) == record.get('sha256')
                and record.get('validation') in {'zip-crc', '7z-test', 'http-length-and-sha256'},
                '회의록 원문의 공식 URL·바이트·SHA·형식 검증 기록이 다르다')
    wanted = {relative_file(root, locations['source'] / 'meeting_list.txt')} | {row['path'] for row in selected}
    require(set(corpus_inventory(root, scope, wg)) == wanted, '회의록 전용 원문 집합에 추가·누락 파일이 있다')
    return proof


def effective_folders(root: Path, scope: dict, wg: str) -> list[str]:
    _, contract = url_contract(root, scope, wg)
    excluded = set(contract['excluded_by_normalizer']) | set(contract['official_inventory']['placeholder_aliases'])
    return [folder for folder in selected_folders(root, scope, wg) if folder not in excluded]


def transform(root: Path, scope: dict, wg: str) -> dict:
    import prepare_inputs
    proof = source_manifest(root, scope, wg)
    for folder in effective_folders(root, scope, wg):
        run_cli(root, formal(wg) / 'phase-10/data-collection/02_extract_meeting.py', folder, '--wg', wg)
        run_cli(root, formal(wg) / 'phase-10/data-collection/03_transform_meeting.py', folder, '--wg', wg)
    source_manifest(root, scope, wg)
    prepared = prepare_inputs.prepare_meetings(root, wg, require_final_report=True)
    require({row['folder'] for row in prepared['meetings']} == set(effective_folders(root, scope, wg)),
            '원래 회의록·목록 승격기가 고정 범위와 다른 회의를 선택했다')
    titles = root / 'ontology/input/spec_titles.json'
    if not titles.exists():
        save_json(root, titles, {'_metadata': {'source': PROFILE, 'title_collection': 'not_requested'}, 'specs': {}})
    document = read_json(root, titles)
    require(isinstance(document.get('specs'), dict) and not document['specs'],
            '회의록 단독 초기 구축은 실제 목록의 Spec 번호 허브만 준비한다')
    run_cli(root, formal(wg) / 'phase-1/jsonld/01_company_normalization.py',
            '--min-company-tdocs', str(scope.get('company_min_tdocs', 10)))
    evidence = [root / name for name in proof['files']]
    evidence += [root / row['path'] for row in prepared['outputs']]
    evidence += [root / f'logs/common/bootstrap/inputs/meetings-{wg}.json', titles]
    evidence += [root / name for name in corpus_inventory(root, scope, wg, derived=True)]
    evidence += all_files(root, root / f'ontology/intermediate/tsg/RAN/formal/{wg}/phase-1')
    seal(root, scope, wg, 'body', evidence, prepared_meetings=prepared['meetings'])
    return {'meetings': prepared['meetings'], 'outputs': prepared['outputs'],
            'final_report_required': True, 'metadata_source': 'actual_TDoc_List'}


def body_manifest(root: Path, scope: dict, wg: str) -> dict:
    source_manifest(root, scope, wg)
    proof = manifest(root, scope, wg, 'body')
    locations = paths(root, scope, wg)
    prefixes = tuple(relative_file(root, locations[slot]) + '/' for slot in ('source', 'derived'))
    require(corpus_inventory(root, scope, wg, derived=True) == {
        name: digest for name, digest in proof['files'].items() if name.startswith(prefixes)},
        '회의록 본문 검증 이후 원문·변환 파일이 추가·삭제·변경됐다')
    target = locations['input']
    promoted = {row['path']: row['sha256'] for row in read_json(root,
        root / f'logs/common/bootstrap/inputs/meetings-{wg}.json')['outputs']}
    require(file_manifest(root, all_files(root, target / 'TDoc_List') + all_files(root, target / 'Final_Report')) == promoted,
            '회의록·목록 승격 영역에 검증하지 않은 입력이 있다')
    return proof


def verify_parsed_reports(reports: list[dict], expected_meetings: set[str], canonicalize) -> None:
    require(reports and all(isinstance(row, dict) and isinstance(row.get('meeting_id'), str) for row in reports),
            '선택 회의록의 native 파싱 결과가 없다')
    identities = [canonicalize(row['meeting_id']) for row in reports]
    require(len(identities) == len(set(identities)) and set(identities) == expected_meetings,
            'native 회의록 파싱 결과에 선택 밖 회의·중복·누락이 있다')
    for row in reports:
        kinds = ('conclusions',) if row['meeting_id'].startswith('RAN5#') else (
            'agreements', 'conclusions', 'working_assumptions')
        for kind in kinds:
            require(isinstance(row.get(kind), list), 'native 회의록 결정 목록의 형식이 다르다')
            require(all(isinstance(d, dict) and isinstance(d.get('decision_id'), str)
                        and isinstance(d.get('content'), str) and d['content'].strip()
                        for d in row[kind]), 'native 결정의 실제 ID·본문이 비었다')


def parsed_reports(root: Path, scope: dict, wg: str, *, check_manifest=True) -> list[dict]:
    body_manifest(root, scope, wg)
    locations = paths(root, scope, wg)
    module = normalizer(root, wg)
    expected = {module.normalize_meeting_id(folder, wg=wg) for folder in effective_folders(root, scope, wg)}
    reports = []
    files = all_files(root, locations['parsed'])
    for path in files:
        require(path.parent == locations['parsed'] and path.name.startswith(wg + '_') and path.suffix == '.json',
                'native 파싱 영역에 알려지지 않은 회의록 파일이 있다')
        row = read_json(root, path)
        require(path.stem == row.get('meeting_id', '').replace('#', '_'), '회의록 파일명과 native 회의 ID가 다르다')
        require(relative_file(root, root / row['docx_path']) in manifest(root, scope, wg, 'body')['files'],
                'native 회의록이 승격 원문 manifest 밖의 DOCX를 참조한다')
        reports.append(row)
    verify_parsed_reports(reports, expected, lambda mid: module.canonicalize_meeting_id(mid, wg=wg))
    if check_manifest:
        proof = manifest(root, scope, wg, 'parsed')
        require(proof['parsed_files'] == file_manifest(root, files), '검증 이후 native 파싱 파일 집합이 바뀌었다')
    return reports


def parse(root: Path, scope: dict, wg: str) -> dict:
    body = body_manifest(root, scope, wg)
    script = Path('scripts/common/bootstrap/prepare_phase1_counts.py')
    arguments = ('--wg', wg, '--scope-file', 'logs/common/bootstrap/scope.json')
    if wg == 'RAN1':
        run_cli(root, script, *arguments, '--source-only')
    run_cli(root, script, *arguments)
    parser = native(root, wg, 2, 'report-parser/01_parse_all.py')
    locations = paths(root, scope, wg)
    module = normalizer(root, wg)
    expected = {module.normalize_meeting_id(folder, wg=wg) for folder in effective_folders(root, scope, wg)}
    reports = parser.get_all_reports()
    actual = [module.canonicalize_meeting_id(parser.ReportParser._extract_meeting_id(path), wg=wg) for path in reports]
    require(len(actual) == len(set(actual)) and set(actual) == expected, 'native 파서의 실제 입력 회의가 고정 범위와 다르다')
    require(all(relative_file(root, path) in body['files'] for path in reports), 'native 파서 입력이 검증 원문 밖이다')
    locations['parsed'].mkdir(parents=True, exist_ok=True)
    results = [parser.parse_single_report(path) for path in reports]
    require(all(row.get('status') == 'success' for row in results), 'native 최종 회의록 파싱이 실패했다')
    parsed_reports(root, scope, wg, check_manifest=False)
    parsed_files = all_files(root, locations['parsed'])
    evidence = [root / name for name in body['files']] + parsed_files
    for kind in ('figures', 'tables', 'charts'):
        evidence += all_files(root, sg.axis.tree_path('ontology_output', wg=wg, doc_type=kind, root=root))
    evidence += [root / f'logs/common/bootstrap/formal-p1-contracts/{wg}/expected-counts.json']
    evidence += all_files(root, locations['input'])
    seal(root, scope, wg, 'parsed', evidence, parsed_files=file_manifest(root, parsed_files))
    return {'reports': len(results), 'native_parser': wg + '/phase-2:parse_single_report', 'results': results}


def jsonld(root: Path, scope: dict, wg: str) -> dict:
    parsed_reports(root, scope, wg)
    for name in ('02_reference_classes.py', '03_tdoc_instances.py', '04_validation.py'):
        run_cli(root, formal(wg) / 'phase-1/jsonld' / name)
    if wg == 'RAN1':
        run_cli(root, formal(wg) / 'phase-2/ontology/01_generate_jsonld.py')
    else:
        native(root, wg, 2, 'report-parser/01_parse_all.py').generate_jsonld()
    locations = paths(root, scope, wg)
    evidence = [root / name for name in manifest(root, scope, wg, 'parsed')['files']]
    evidence += all_files(root, locations['references']) + all_files(root, locations['instances'])
    seal(root, scope, wg, 'metadata', evidence)
    documents = instance_documents(root, scope, wg)
    resolutions = resolution_nodes(documents)
    require(resolutions, '선택 회의록에 검색할 native Resolution 본문이 없다')
    return {'documents': len(documents), 'resolutions': len(resolutions), 'generator': 'original_WG_Phase1_and_Phase2'}


def instance_documents(root: Path, scope: dict, wg: str) -> list[dict]:
    parsed_reports(root, scope, wg)
    proof = manifest(root, scope, wg, 'metadata')
    locations = paths(root, scope, wg)
    documents = meetings.read_instance_documents(root, wg)
    files = all_files(root, locations['instances'])
    require(files and all(path.suffix == '.jsonld' and path.parent == locations['instances'] for path in files),
            'native Phase2 영역의 산출 파일 형식이 다르다')
    documents += [read_json(root, path) for path in files]
    for key in ('references', 'instances'):
        prefix = relative_file(root, locations[key]) + '/'
        require(file_manifest(root, all_files(root, locations[key])) == {
            name: sha for name, sha in proof['files'].items() if name.startswith(prefix)},
            'native 회의록 JSON-LD에 추가·누락·변경 파일이 있다')
    module = normalizer(root, wg)
    expected = {module.normalize_meeting_id(folder, wg=wg) for folder in effective_folders(root, scope, wg)}
    meetings.verify_document_meetings(documents, expected)
    verify_resolution_scope(documents)
    return documents


def value(node: dict, key: str, default=None):
    return node.get(key, node.get('tdoc:' + key, default))


def iri(raw):
    return raw.get('@id') if isinstance(raw, dict) else raw


def types(node: dict) -> set[str]:
    raw = node.get('@type', [])
    return {str(item).removeprefix('tdoc:') for item in (raw if isinstance(raw, list) else [raw])}


def resolution_nodes(documents: list[dict]) -> list[dict]:
    nodes = [node for doc in documents for node in doc['@graph'] if 'Resolution' in types(node)]
    ids = [value(node, 'resolutionId') for node in nodes]
    require(all(isinstance(key, str) and key for key in ids) and len(ids) == len(set(ids)),
            'native Resolution ID가 비었거나 중복되었다')
    return nodes


def verify_resolution_scope(documents: list[dict]) -> dict:
    """Meeting은 실제 목록만, 범위 밖 Tdoc 참조는 원래 텍스트 ID와 함께 별도 집계한다."""
    nodes = [node for doc in documents for node in doc['@graph']]
    meeting_ids = {node['@id'] for node in nodes if 'Meeting' in types(node)}
    tdocs = {node['@id'] for node in nodes if 'Tdoc' in types(node)}
    resolutions = resolution_nodes(documents)
    outside = []
    for node in resolutions:
        require(iri(value(node, 'madeAt')) in meeting_ids, 'Resolution이 실제 선택 Meeting 메타데이터 밖을 참조한다')
        refs = value(node, 'references', [])
        for ref in refs if isinstance(refs, list) else [refs]:
            target = iri(ref)
            if target not in tdocs:
                outside.append({'resolutionId': value(node, 'resolutionId'), 'tdoc': target})
    return {'references_outside_selected_metadata': outside,
            'reference_policy': 'native_links_to_verified_selected_metadata_only'}


def shacl(root: Path, scope: dict, wg: str) -> dict:
    return sources.shacl_documents(root, instance_documents(root, scope, wg), PROFILE)


def provision(root: Path, scope: dict, wg: str) -> dict:
    sources.require_local_neo4j_target(root, wg)
    instance_documents(root, scope, wg)
    return sources.provision(root, scope, wg)


def source_rows(documents: list[dict]) -> list[dict]:
    return sorted([{'rid': value(node, 'resolutionId'), 'content': value(node, 'content'),
                    'isAgreement': 'Agreement' in types(node), 'resolutionScope': value(node, 'resolutionScope')}
                   for node in resolution_nodes(documents)], key=lambda row: row['rid'])


def verify_kg_rows(documents: list[dict], rows: list[dict], *, complete=True) -> None:
    expected = {value(node, 'resolutionId'): node for node in resolution_nodes(documents)}
    observed = Counter(row['rid'] for row in rows)
    wanted = Counter(expected.keys())
    require(observed == wanted if complete else observed <= wanted,
            '회의록 KG에 Resolution 추가·누락·중복이 있다')
    tdocs = {value(node, 'tdocNumber') for doc in documents for node in doc['@graph']
             if value(node, 'tdocNumber') is not None}
    for row in rows:
        node = expected[row['rid']]
        require(row['content'] == value(node, 'content') and row['isAgreement'] == ('Agreement' in types(node))
                and row.get('resolutionScope') == value(node, 'resolutionScope')
                and row['meetings'] == [iri(value(node, 'madeAt'))],
                '회의록 KG의 결정 본문·종류·Meeting 연결이 native JSON-LD와 다르다')
        refs = value(node, 'references', [])
        refs = refs if isinstance(refs, list) else [refs]
        wanted = {iri(ref).removeprefix('tdoc:') for ref in refs if isinstance(iri(ref), str)
                  and iri(ref).removeprefix('tdoc:') in tdocs}
        require(Counter(row['references']) == Counter(wanted),
                '회의록 KG의 확인된 TDoc 참조가 native JSON-LD와 다르다')
    verify_resolution_scope(documents)


def verify_metadata_rows(documents: list[dict], rows: list[dict], *, complete=True) -> None:
    """실제 목록과 native 역할의 물리 신원·선언된 회의 연결을 정확히 대조한다."""
    expected, roles, summary_ids, summary_meetings = [], [], set(), []
    for document in documents:
        for node in document['@graph']:
            if 'Meeting' in types(node):
                expected.append(('Meeting', node['@id'], value(node, 'canonicalMeetingNumber'), None, None, None))
            elif value(node, 'tdocNumber') is not None:
                if types(node) & {'Summary', 'SessionNotes'} and value(node, 'meeting') is not None:
                    roles.append(node)
                else:
                    expected.append(('Tdoc', node['@id'], None, value(node, 'tdocNumber'),
                                     iri(value(node, 'presentedAt')), None))
            elif 'Summary' in types(node):
                identity = node.get('@id')
                require(isinstance(identity, str) and identity.startswith('tdoc:summary/')
                        and len(identity) > len('tdoc:summary/') and identity not in summary_ids,
                        '원본 JSON-LD의 Summary 식별자가 비었거나 중복되었다')
                summary_ids.add(identity)
                summary_meetings.append(iri(value(node, 'presentedAt')))
                expected.append(('Tdoc', None, None, None, iri(value(node, 'presentedAt')),
                                 identity.removeprefix('tdoc:summary/')))
    wanted = Counter(expected)
    require(all(count == 1 for count in wanted.values()), '원본 회의·기고문 메타데이터에 중복 행이 있다')
    meetings = {row[1] for row in expected if row[0] == 'Meeting'}
    require(all(meeting in meetings for meeting in summary_meetings),
            '원본 Summary의 회의 연결이 실제 선택 목록 밖이다')
    for node in roles:
        number, meeting = value(node, 'tdocNumber'), iri(value(node, 'meeting'))
        parents = {row[1] for row in expected if row[0] == 'Tdoc' and row[3] == number}
        require(parents == {node['@id']} and meeting in meetings,
                '회의록 역할의 신원·회의 연결이 실제 선택 목록과 다르다')
        # Native RAN1 roles extend the Phase-1 Tdoc by number and MERGE the
        # declared report meeting. One physical node/edge has one expected row.
        wanted[('Tdoc', node['@id'], None, number, meeting, None)] = 1
    observed = Counter((row['kind'], row['id'], row['canonical'], row['number'], row['meeting'],
                        row.get('summary_id')) for row in rows)
    require(wanted and (observed == wanted if complete else observed <= wanted),
            '회의록 KG의 Meeting·Tdoc 메타데이터가 실제 선택 목록과 다르다')


def read_metadata_kg(wg: str) -> list[dict]:
    from common import credentials
    from neo4j import GraphDatabase
    query = ("MATCH (m:Meeting) RETURN 'Meeting' AS kind,m.id AS id,m.canonicalMeetingNumber AS canonical,"
             'null AS number,null AS meeting,null AS summary_id UNION ALL '
             "MATCH (t:Tdoc) OPTIONAL MATCH (t)-[:PRESENTED_AT]->(m:Meeting) RETURN 'Tdoc' AS kind,"
             't.id AS id,null AS canonical,t.tdocNumber AS number,m.id AS meeting,t.summaryId AS summary_id')
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            return session.execute_read(lambda tx: [dict(row) for row in tx.run(query)])


def read_kg(wg: str):
    from common import credentials
    from neo4j import GraphDatabase
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            return session.execute_read(lambda tx: [dict(row) for row in tx.run(
                'MATCH (r:Resolution) OPTIONAL MATCH (r)-[:MADE_AT]->(m:Meeting) '
                "RETURN r.resolutionId AS rid,r.content AS content,'Agreement' IN labels(r) AS isAgreement,"
                'r.resolutionScope AS resolutionScope,collect(m.id) AS meetings,'
                '[(r)-[:REFERENCES]->(t:Tdoc) | t.tdocNumber] AS references ORDER BY rid')])


def load(root: Path, scope: dict, wg: str) -> dict:
    sources.require_local_neo4j_target(root, wg)
    from common import credentials
    from neo4j import GraphDatabase
    documents = instance_documents(root, scope, wg)
    locations = paths(root, scope, wg)
    intent = locations['work'] / 'load-intent.json'
    identity = {'scope_digest': bs.selection_digest(scope), 'wg': wg,
                'metadata_manifest_sha256': file_hash(locations['work'] / 'metadata-manifest.json')}
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            total = session.run('MATCH (n) RETURN count(n) AS n').single()['n']
    if intent.exists():
        require(read_json(root, intent) == identity, 'KG 적재 재개의 회의록 범위·생성 입력이 다르다')
    else:
        require(total == 0, '회의록 첫 적재는 빈 WG Neo4j에서 시작한다')
        save_json(root, intent, identity)
    # 적재가 중단된 동일 scope는 native MERGE/transaction을 재실행한다.
    # 외부 Resolution의 삭제·병합으로 오염을 감추지 않는다.
    allowed = {value(node, 'resolutionId') for node in resolution_nodes(documents)}
    verify_metadata_rows(documents, read_metadata_kg(wg), complete=False)
    verify_kg_rows(documents, read_kg(wg), complete=False)
    run_cli(root, formal(wg) / 'phase-1/neo4j/01_load_kg.py')
    run_cli(root, formal(wg) / 'phase-2/neo4j/01_load_decisions.py')
    if wg == 'RAN1':
        for filename in ('02_load_roles.py', '03_load_embedded.py'):
            run_cli(root, formal(wg) / 'phase-2/neo4j' / filename)
    verify_kg_rows(documents, read_kg(wg))
    verify_metadata_rows(documents, read_metadata_kg(wg))
    return {'loader': 'original_WG_Phase1_and_Phase2', 'resolutions': len(allowed),
            **verify_resolution_scope(documents)}


def projected_chunks(documents: list[dict]) -> dict[int, dict]:
    from common.resolution_vectors import projection
    return projection(source_rows(documents))


def chunks(root: Path, scope: dict, wg: str) -> dict:
    documents = instance_documents(root, scope, wg)
    verify_kg_rows(documents, read_kg(wg))
    verify_metadata_rows(documents, read_metadata_kg(wg))
    expected = projected_chunks(documents)
    target = paths(root, scope, wg)['work'] / 'resolution-chunks.json'
    save_json(root, target, {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg,
        'source_rows': source_rows(documents), 'points': [{'id': pid, 'payload': payload} for pid, payload in expected.items()]})
    seal(root, scope, wg, 'chunks', [target])
    return {'resolution_chunks': len(expected), 'chunker': 'common.resolution_vectors.projection'}


def chunk_points(root: Path, scope: dict, wg: str) -> dict[int, dict]:
    documents = instance_documents(root, scope, wg)
    manifest(root, scope, wg, 'chunks')
    actual = read_json(root, paths(root, scope, wg)['work'] / 'resolution-chunks.json')
    expected = projected_chunks(documents)
    require(actual.get('scope_digest') == bs.selection_digest(scope) and actual.get('wg') == wg
            and actual.get('source_rows') == source_rows(documents)
            and actual.get('points') == [{'id': pid, 'payload': payload} for pid, payload in expected.items()],
            '결정 청크가 실제 native Resolution 본문 투영과 다르다')
    return expected


def expected_vector_payloads(documents: list[dict], expected: dict[int, dict], collection: str) -> dict[int, dict]:
    """최초 native 적재기의 본문과 원문 generation·인코더 출처를 정확히 대조한다."""
    from common.embedding_registry import encoder_for
    from common.resolution_vectors import source_digest
    encoder = encoder_for(collection)
    provenance = {'sourceGenerationSha256': source_digest(source_rows(documents)),
                  'embeddingModel': encoder.model, 'embeddingRevision': encoder.revision,
                  'embeddingEncoderKey': encoder.key}
    return {pid: {**payload, **provenance} for pid, payload in expected.items()}


def verify_vector_rows(expected: dict[int, dict], actual: dict[int, dict]) -> None:
    require(actual.keys() == expected.keys(), '결정 벡터의 point ID 집합이 native 투영과 다르다')
    source_ids = {str(pid): pid for pid in expected}
    reuse_keys = {'vectorReuseSourcePointId', 'vectorReuseTextSha256', 'observedCollectionEncoderKey'}
    for pid, payload in actual.items():
        wanted = expected[pid]
        extra = set(payload) - set(wanted)
        if extra:
            require(extra == reuse_keys, '결정 벡터의 native 재사용 출처 키 집합이 다르다')
            source = payload['vectorReuseSourcePointId']
            require(isinstance(source, str) and source in source_ids and source_ids[source] != pid
                    and expected[source_ids[source]]['text'] == wanted['text']
                    and 'embeddingEncoderKey' in wanted,
                    '결정 벡터의 재사용 원본이 선택한 다른 동일 본문 point가 아니다')
            wanted = {**wanted, 'vectorReuseSourcePointId': source,
                      'vectorReuseTextSha256': hashlib.sha256(wanted['text'].encode()).hexdigest(),
                      'observedCollectionEncoderKey': wanted['embeddingEncoderKey']}
        require(payload == wanted,
                '결정 벡터의 본문·native generation·인코더·재사용 출처가 다르다')


def valid_vector(vector, dimension: int, *, stored=False) -> None:
    require(isinstance(vector, list) and len(vector) == dimension
            and all(type(number) in (int, float) and math.isfinite(number) for number in vector),
            '결정 벡터의 등록 차원·유한값 검사가 실패했다')
    norm = math.sqrt(sum(number * number for number in vector))
    require(math.isfinite(norm) and norm > 0 and (not stored or abs(norm - 1.0) <= 1e-3),
            '결정 cosine 벡터의 양의 norm·저장 정규화 검사가 실패했다')


def verify_vector_inventory(client, collection: str, expected: dict[int, dict], *, dimension=None,
                            observed_payloads: dict | None = None) -> dict[int, list]:
    """실제 저장 벡터를 포함한 전체 point 집합을 선택 원문의 native 투영과 대조한다."""
    if dimension is None:
        from common.embedding_registry import encoder_for
        dimension = encoder_for(collection).dim
    require(expected, '선택 회의록의 결정 벡터 투영이 비었다')
    config = client.get_collection(collection).config.params.vectors
    require(not isinstance(config, dict) and config.size == dimension
            and str(getattr(config.distance, 'value', config.distance)).lower() == 'cosine',
            '결정 컬렉션의 차원·거리가 등록된 native 인코더와 다르다')
    require(client.count(collection_name=collection, exact=True).count == len(expected),
            '실제 결정 벡터 수가 선택 원문의 청크 수와 다르다')
    actual, payloads, offsets, offset = {}, {}, set(), None
    while True:
        points, following = client.scroll(collection_name=collection, limit=128, offset=offset,
                                           with_payload=True, with_vectors=True)
        for point in points:
            require(point.id in expected and point.id not in actual,
                    '결정 벡터에 선택 밖 또는 중복 point ID가 있다')
            valid_vector(point.vector, dimension, stored=True)
            actual[point.id] = point.vector
            payloads[point.id] = point.payload
        if following is None:
            break
        require(following != offset and str(following) not in offsets,
                '결정 벡터 페이지 커서가 반복된다')
        offsets.add(str(following))
        offset = following
    require(actual.keys() == expected.keys(), '선택 회의록의 실제 결정 벡터가 빠졌다')
    verify_vector_rows(expected, payloads)
    if observed_payloads is not None:
        require(isinstance(observed_payloads, dict) and not observed_payloads,
                '검증된 결정 벡터 payload의 반환 영역이 비어 있어야 한다')
        observed_payloads.update(payloads)
    return actual


def meeting_representatives(documents: list[dict], expected: dict[int, dict]) -> dict[str, int]:
    """본문이 있는 각 회의의 실제 Resolution 청크 하나를 결정적으로 선택한다."""
    by_id = {value(node, 'resolutionId'): iri(value(node, 'madeAt')) for node in resolution_nodes(documents)}
    selected = {}
    for pid, payload in sorted(expected.items()):
        require(payload.get('resolutionId') in by_id, '결정 청크의 Resolution이 선택 원문에 없다')
        selected.setdefault(by_id[payload['resolutionId']], pid)
    require(set(selected) == set(by_id.values()), '선택 회의의 결정 대표 청크가 빠졌다')
    return dict(sorted(selected.items()))


def cosine(left: list, right: list) -> float:
    return math.fsum(a * b for a, b in zip(left, right)) / math.sqrt(
        math.fsum(a * a for a in left) * math.fsum(b * b for b in right))


def verify_search(client, collection: str, expected: dict[int, dict], stored: dict[int, list],
                  representatives: dict[str, int], *, dimension=None) -> list[dict]:
    """등록 질의 인코더와 저장 벡터의 exact cosine 순위·필터를 대조한다."""
    from common.embedding_registry import embed_query_local, encoder_for
    from qdrant_client.models import FieldCondition, Filter, MatchValue, SearchParams
    dimension = encoder_for(collection).dim if dimension is None else dimension
    # float32 저장·누적 연산의 차원별 오차 한도. 관련성 점수의 허용 기준과 구분한다.
    tolerance = dimension * 2.0 ** -23
    probes = []
    for index, (meeting_id, pid) in enumerate(representatives.items()):
        target = expected[pid]
        query = target['text']
        vector = embed_query_local(collection, query)
        valid_vector(vector, dimension)
        population = {key: payload for key, payload in expected.items()
                      if payload['resolutionId'] == target['resolutionId']}
        checks = [('exact_resolution', population, Filter(must=[FieldCondition(
            key='resolutionId', match=MatchValue(value=target['resolutionId']))]))]
        if index == 0:
            checks += [('selected_collection', expected, None),
                       ('outside_resolution', {}, Filter(must=[FieldCondition(
                           key='resolutionId', match=MatchValue(value='__outside_selected_reports__'))]))]
        for mode, selected, query_filter in checks:
            scores = {key: cosine(vector, stored[key]) for key in selected}
            limit = min(3, len(scores)) if scores else 1
            hits = client.query_points(collection_name=collection, query=vector, query_filter=query_filter,
                search_params=SearchParams(exact=True), limit=limit, with_payload=True).points
            require(len(hits) == min(limit, len(scores)), '결정 exact 검색의 선택·범위 밖 결과 수가 다르다')
            threshold = sorted(scores.values(), reverse=True)[limit - 1] if scores else math.inf
            previous = math.inf
            for hit in hits:
                require(hit.id in scores and type(hit.score) in (int, float) and math.isfinite(hit.score)
                        and abs(hit.score - scores[hit.id]) <= tolerance
                        and scores[hit.id] >= threshold - tolerance and hit.score <= previous + tolerance
                        and hit.payload == selected[hit.id],
                        '결정 exact 검색의 point ID·payload·cosine·동점 허용 순위가 다르다')
                previous = hit.score
            require(len({hit.id for hit in hits}) == len(hits), '결정 exact 검색에 중복 결과가 있다')
            probes.append({'meeting': meeting_id, 'resolutionId': target['resolutionId'], 'mode': mode,
                           'hits': len(hits), 'point_ids': [hit.id for hit in hits],
                           'query_sha256': hashlib.sha256(query.encode()).hexdigest(),
                           'cosine_tolerance': tolerance})
    return probes


def embed(root: Path, scope: dict, wg: str) -> dict:
    sources.require_local_neo4j_target(root, wg)
    from common import resolution_vectors as vectors
    from common.service_endpoints import QDRANT_URL
    from qdrant_client import QdrantClient
    documents = instance_documents(root, scope, wg)
    verify_kg_rows(documents, read_kg(wg))
    verify_metadata_rows(documents, read_metadata_kg(wg))
    expected = chunk_points(root, scope, wg)
    collection = sg.axis.qdrant_collection(wg, 'resolution_chunks')
    with closing(QdrantClient(url=QDRANT_URL, timeout=120)) as client:
        current = vectors.scan(client, collection) if client.collection_exists(collection) else {}
        require(set(current) <= set(expected) and all(vectors.payload_equal(payload, expected[pid]) for pid, payload in current.items()),
                '결정 벡터 컬렉션에 선택 밖 자료나 다른 본문이 있다')
    require(vectors.read_source(wg) == source_rows(documents), '임베딩 직전 KG 결정 본문이 바뀌었다')
    result = vectors.reconcile(wg, apply=True, report_root=paths(root, scope, wg)['work'] / 'vector-reconciliation')
    require(result.get('status') == 'verified', 'native 결정 벡터 적재의 최종 검증이 완료되지 않았다')
    return {'collection': collection, 'vector_chunks': len(expected), 'loader': 'common.resolution_vectors.reconcile',
            'status': result['status']}


def cq(root: Path, scope: dict, wg: str) -> dict:
    from common.service_endpoints import QDRANT_URL
    from qdrant_client import QdrantClient
    documents = instance_documents(root, scope, wg)
    verify_kg_rows(documents, read_kg(wg))
    verify_metadata_rows(documents, read_metadata_kg(wg))
    expected = chunk_points(root, scope, wg)
    collection = sg.axis.qdrant_collection(wg, 'resolution_chunks')
    expected = expected_vector_payloads(documents, expected, collection)
    representatives = meeting_representatives(documents, expected)
    with closing(QdrantClient(url=QDRANT_URL, timeout=120)) as client:
        payloads = {}
        stored = verify_vector_inventory(client, collection, expected, observed_payloads=payloads)
        samples = {pid: expected[pid]['text'] for pid in representatives.values()}
        document_samples = sources.verify_document_vector_samples(collection, samples, stored)
        probes = verify_search(client, collection, payloads, stored, representatives)
    return {'passed': True, 'validation_scope': PROFILE, 'resolutions': len(resolution_nodes(documents)),
            'vector_chunks': len(expected), 'document_vector_samples': document_samples,
            'search_probes': probes, 'full_corpus_CQ_executed': False,
            'retrieval_relevance_evaluation': False,
            **verify_resolution_scope(documents)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--action', required=True, choices=ACTIONS)
    parser.add_argument('--wg', required=True, choices=[f'RAN{number}' for number in range(1, 6)])
    args = parser.parse_args(argv)
    try:
        require_inherited_lock(ROOT)
        scope = bs.load_contract(ROOT)
        require(scope is not None, '선택 회의록 구축 범위가 없다')
        state = read_json(ROOT, ROOT / 'logs/common/bootstrap/state.json')
        key = f'{STAGE_PREFIX}.{args.action}@{args.wg}'
        require(state.get('context', {}).get('scope') == scope
                and state.get('steps', {}).get(key, {}).get('status') == 'running',
                '회의록 처리기는 실행기의 고정 범위·running 단계 안에서 실행한다')
        with native_environment(ROOT, args.wg):
            result = globals()[args.action](ROOT, scope, args.wg)
        save_json(ROOT, paths(ROOT, scope, args.wg)['work'] / 'receipts' / (args.action + '.json'),
            {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': args.wg, 'kind': 'meetings',
             'action': args.action, 'result': result})
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (Refused, OSError, ValueError, KeyError, TypeError) as error:
        message = str(error) if isinstance(error, Refused) else type(error).__name__
        print('선택 회의록 구축 거절: ' + message, file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
