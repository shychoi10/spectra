#!/usr/bin/env python3
"""Build selected TR documents and body vectors with each WG's native readers.

Spec: docs/common/process/internal_install_guide.md, selected document builds.
Ontology: verified TechnicalReport, Spec hub, release-keyed Spec and Release.
Cycle: selected source -> native metadata/chunks -> connected SHACL -> KG/VDB CQ.
The document/body profile keeps impact and work-item adjudication in their full
build workflow. It creates document evidence from the selected original bytes.
LLM calls: none; embedding and search use the registered local encoder.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bounded_scope as bs
import bounded_spec_sources as sources
import stage_graph as sg
from bootstrap_runtime import Refused, file_hash, file_manifest, relative_file, require_inherited_lock
from bounded_spec_sources import all_files, load_module, require, run_cli, save_json

ROOT = sg.PROJECT_ROOT
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common.atomic_io import copy_file_atomic, publish_json_set
WGS = tuple(f'RAN{n}' for n in range(1, 6))
ACTIONS = ('preflight', 'download', 'transform', 'references', 'parse', 'jsonld',
           'shacl', 'provision', 'load', 'chunks', 'embed', 'cq')
PROFILE = 'selected_TR_document_and_body_evidence'


def selected_wg(scope: dict, wg: str | None) -> str:
    bs.validate_selection(scope)
    choices = {row['wg'] for row in bs.selected_documents(scope, kind='TR')}
    if wg is None and len(choices) == 1:
        wg = next(iter(choices))
    require(wg in choices and wg in WGS, '선택 TR의 WG를 명시한다')
    return wg


def paths(root: Path, scope: dict, wg: str | None = None) -> dict[str, Path]:
    return sources.paths(root, scope, selected_wg(scope, wg), 'TR')


def preflight(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    relative_file(root, paths(root, scope, wg)['work'])
    # The runner checks the entire workspace/DB once before any TS/TR material.
    return {'scope_digest': bs.selection_digest(scope), 'namespace': scope['namespace'],
            'validation_scope': PROFILE, 'full_corpus_CQ_executed': False}


def input_dir(root: Path, scope: dict, wg: str) -> Path:
    selected_wg(scope, wg)
    return sg.axis.tree_path('ontology_input', wg=wg, doc_type='TR', root=root)


def native(wg: str, phase: int, name: str):
    return load_module(Path(f'scripts/tsg/RAN/formal/{wg}/phase-{phase}') / name,
                       f'bounded_tr_{wg}_{phase}_{Path(name).stem}')


def download(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.download(root, scope, selected_wg(scope, wg), 'TR')


def transform(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.transform(root, scope, selected_wg(scope, wg), 'TR')


def source_manifest(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.source_manifest(root, scope, selected_wg(scope, wg), 'TR')


def body_manifest(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.body_manifest(root, scope, selected_wg(scope, wg), 'TR')


def references(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.references(root, scope, selected_wg(scope, wg), 'TR')


def promote_inputs(root: Path, scope: dict, wg: str) -> dict[str, str]:
    """Make the native single-edition input view from verified DOCX candidates."""
    manifest = body_manifest(root, scope, wg)
    directory = input_dir(root, scope, wg)
    copies = {}
    for pair in manifest['pairs']:
        for name in pair['body_files']:
            original = root / name
            require(original.suffix.lower() == '.docx', 'TR 본문 후보는 DOCX여야 한다')
            target = directory / pair['spec'] / original.name
            relative = relative_file(root, target)
            require(relative not in copies, 'TR 원문 후보의 파일 이름이 겹친다')
            copies[relative] = name
    require(copies, '선택 TR의 본문 후보가 없다')
    require({relative_file(root, path) for path in all_files(root, directory)} <= set(copies),
            '선택 TR 승격 영역에 범위 밖 파일이 있다')
    # Inspect every existing destination before writing any new copy.
    for destination, original in copies.items():
        target = root / destination
        require(not target.exists() or file_hash(target) == manifest['files'][original],
                '선택 TR 승격본과 검증 원문의 SHA가 다르다')
    for destination, original in copies.items():
        target = root / destination
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            copy_file_atomic(root / original, target)
    document = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'TR',
                'files': file_manifest(root, [root / name for name in copies]), 'copies': copies,
                'pairs': manifest['pairs']}
    save_json(root, paths(root, scope, wg)['work'] / 'input-manifest.json', document)
    return copies


def verified_inputs(root: Path, scope: dict, wg: str) -> dict[str, str]:
    manifest = body_manifest(root, scope, wg)
    document = bs.validate_manifest(root, scope, paths(root, scope, wg)['work'] / 'input-manifest.json')
    expected = {relative_file(root, input_dir(root, scope, wg) / pair['spec'] / Path(name).name): name
                for pair in manifest['pairs'] for name in pair['body_files']}
    require(document.get('wg') == wg and document.get('kind') == 'TR'
            and document['pairs'] == manifest['pairs']
            and document.get('copies') == expected
            and document['files'] == {target: manifest['files'][original] for target, original in expected.items()}
            and {relative_file(root, p) for p in all_files(root, input_dir(root, scope, wg))} == set(expected),
            'TR 승격 영역의 본문 신원·SHA 또는 파일 집합이 다르다')
    return expected


def read_native_reports(root: Path, scope: dict, wg: str) -> list[dict]:
    parser = native(wg, 5, 'tr-parser/01_parse_tr_docs.py')
    specs = {row['spec'] for row in body_manifest(root, scope, wg)['pairs']}
    reports = []
    for spec in sorted(specs):
        directory = input_dir(root, scope, wg) / spec
        if wg in {'RAN4', 'RAN5'}:
            report = parser.parse_single_tr(directory, spec, specs)
        else:
            report = parser.parse_single_tr(directory, specs)
        require(isinstance(report, dict), f'{wg} 원래 TR 파서가 본문을 읽지 못했다: {spec}')
        reports.append(report)
    return reports


def parse(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    promote_inputs(root, scope, wg)
    directory = paths(root, scope, wg)['parsed']
    require({p.relative_to(directory).as_posix() for p in all_files(root, directory)} <= {'selected_tr_documents.json'},
            '선택 TR 파싱 영역에 범위 밖 산출물이 있다')
    reports = read_native_reports(root, scope, wg)
    validate_reports(root, scope, wg, reports)
    target = directory / 'selected_tr_documents.json'
    save_json(root, target, {'schema': 1, 'wg': wg, 'kind': 'TR', 'documents': reports,
                            'scope_digest': bs.selection_digest(scope), 'profile': PROFILE})
    save_json(root, paths(root, scope, wg)['work'] / 'parsed-manifest.json', {
        'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'TR',
        'files': file_manifest(root, [target]), 'profile': PROFILE,
        'pairs': body_manifest(root, scope, wg)['pairs']})
    return {'documents': len(parsed_documents(root, scope, wg)), 'profile': PROFILE,
            'parser': f'{wg}/phase-5:parse_single_tr', 'impact_adjudication': 'full_build_workflow'}


def validate_reports(root: Path, scope: dict, wg: str, reports: list[dict]) -> None:
    manifest = body_manifest(root, scope, wg)
    expected = {row['spec']: row for row in manifest['pairs']}
    require(isinstance(reports, list) and len(reports) == len(expected)
            and all(isinstance(row, dict) for row in reports)
            and Counter(row.get('trNumber') for row in reports) == Counter(expected.keys()),
            '원래 TR 파서의 규격 집합이 선택 범위와 다르다')
    copies = verified_inputs(root, scope, wg)
    for report in reports:
        pair = expected[report['trNumber']]
        filename = report.get('sourceFile', report.get('fileName', report.get('_sourceFile')))
        require(report.get('trVersion') == pair['version']
                and report.get('targetRelease') == pair['release']
                and all(isinstance(report.get(key), str) and report[key].strip()
                        for key in ('trTitle', 'trStatus'))
                and isinstance(filename, str)
                and relative_file(root, input_dir(root, scope, wg) / pair['spec'] / filename) in copies,
                '실제 TR 파서의 규격·Release·판본·제목·원문 신원이 다르다')


def parsed_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    wg = selected_wg(scope, wg)
    verified_inputs(root, scope, wg)
    directory = paths(root, scope, wg)['parsed']
    require({p.relative_to(directory).as_posix() for p in all_files(root, directory)} == {'selected_tr_documents.json'},
            '선택 TR 파싱 영역의 파일 집합이 다르다')
    proof = bs.validate_manifest(root, scope, paths(root, scope, wg)['work'] / 'parsed-manifest.json')
    target = directory / 'selected_tr_documents.json'
    require(proof.get('wg') == wg and proof.get('kind') == 'TR' and proof.get('profile') == PROFILE
            and proof['pairs'] == body_manifest(root, scope, wg)['pairs']
            and set(proof['files']) == {relative_file(root, target)}, 'TR 파싱 manifest의 범위가 다르다')
    document = json.loads(target.read_text())
    require(document.get('scope_digest') == bs.selection_digest(scope) and document.get('wg') == wg
            and document.get('kind') == 'TR' and document.get('profile') == PROFILE,
            'TR 파싱 문서의 고정 범위가 다르다')
    reports = document.get('documents')
    validate_reports(root, scope, wg, reports)
    return reports


def native_report_nodes(root: Path, scope: dict, wg: str) -> list[dict]:
    reports = parsed_documents(root, scope, wg)
    if wg == 'RAN5':
        fields = ('trNumber', 'trVersion', 'trTitle', 'trStatus', 'scope', 'conclusions',
                  'studyItemRpNumber', 'workItemRpNumber')
        return [{'@id': 'tr:' + row['trNumber'], '@type': 'TechnicalReport',
                 **{key: row[key] for key in fields if row.get(key)},
                 'targetRelease': 'release:' + row['targetRelease'],
                 'referencesTR': ['tr:' + number for number in row.get('referencesTR', [])]}
                for row in reports]
    generator = native(wg, 5, 'tr-parser/02_generate_tr_jsonld.py')
    if wg == 'RAN1':
        return [generator.create_technical_report_instance(report, []) for report in reports]
    if wg in {'RAN2', 'RAN3'}:
        return generator.generate_tr_instances(reports)
    return generator.generate_jsonld(reports, [])['@graph']


def projected_documents(root: Path, scope: dict, wg: str) -> dict[str, dict]:
    from ontology.jsonld_context import canonical_document
    reports = native_report_nodes(root, scope, wg)
    manifest = body_manifest(root, scope, wg)
    variants = [{'@id': f"tdoc:spec/{row['spec'].replace('.', '_')}/{row['release']}",
                 '@type': 'tdoc:Spec', 'tdoc:specNumber': row['spec'],
                 'tdoc:specRelease': row['release'], 'tdoc:specVersion': row['version'],
                 'tdoc:inReleaseOf': {'@id': 'tdoc:spec/' + row['spec'].replace('.', '_')},
                 'tdoc:specInRelease': {'@id': 'tdoc:release/' + row['release'].replace('-', '_')}}
                for row in manifest['pairs']]
    return {name: canonical_document({'@graph': nodes}, wg=wg) for name, nodes in
            (('selected_technical_reports.jsonld', reports), ('selected_tr_specs.jsonld', variants))}


def jsonld(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    documents = projected_documents(root, scope, wg)
    directory = paths(root, scope, wg)['instances']
    require({p.relative_to(directory).as_posix() for p in all_files(root, directory)} <= set(documents),
            '선택 TR JSON-LD 영역에 범위 밖 산출물이 있다')
    for name in documents:
        relative_file(root, directory / name)
    publish_json_set([(directory / name, document) for name, document in documents.items()])
    instance_documents(root, scope, wg)
    return {'documents': sorted(documents), 'profile': PROFILE,
            'nodes': sum(len(row['@graph']) for row in documents.values())}


def instance_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    wg = selected_wg(scope, wg)
    documents = sources.reference_documents(root, scope, wg, 'TR')
    expected = projected_documents(root, scope, wg)
    directory = paths(root, scope, wg)['instances']
    require({p.relative_to(directory).as_posix() for p in all_files(root, directory)} == set(expected),
            '선택 TR JSON-LD 영역의 파일 집합이 다르다')
    for name, document in expected.items():
        actual = json.loads((directory / name).read_text())
        require(actual == document, 'TR JSON-LD의 원래 문서 값·선택 Release 투영이 다르다')
        documents.append(actual)
    return documents


def shacl(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    return sources.shacl_documents(root, instance_documents(root, scope, wg), PROFILE)


def provision(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    instance_documents(root, scope, wg)
    return sources.provision(root, scope, wg)


def load(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    instance_documents(root, scope, wg)
    from common import credentials
    from neo4j import GraphDatabase
    reference_loader = load_module(Path('scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py'),
                                   'bounded_tr_reference_loader')
    loader = native(wg, 5, 'neo4j/01_load_tr_ontology.py')
    # RAN3's native document reader already carries the verified selected Release.
    # Its new variant layer follows the same id convention as its TS/RAN2 layer.
    variants = native('RAN2' if wg == 'RAN3' else wg, 5, 'neo4j/02_load_tr_release_specs.py')
    reports = parsed_documents(root, scope, wg)
    nodes = native_report_nodes(root, scope, wg)
    phase1 = sg.axis.tree_path('ontology_instances', wg=wg, phase=1, root=root)
    suffix = paths(root, scope, wg)['references'].relative_to(phase1).as_posix()
    import_base = sg.axis.import_url(wg, 1).rstrip('/')
    if suffix != '.':
        import_base += '/' + suffix
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        reference_loader.load_spec_release_references(driver, import_base=import_base)
        with driver.session() as session:
            loader.create_indexes(session)
            with session.begin_transaction() as tx:
                incoming = reports if wg == 'RAN5' else nodes
                count = loader.load_tr_nodes(tx, incoming)
                count = len(count) if isinstance(count, list) else count
                require(count == len(reports), 'TR 적재기의 문서 수가 선택 파서와 다르다')
                if wg == 'RAN1':
                    links = loader.create_tr_release_relations(tx, nodes)
                    loader.create_tr_reference_relations(tx, nodes)
                else:
                    links = loader.create_target_release(tx, incoming)
                    loader.create_references_tr(tx, incoming)
                require(links == len(reports), 'TR 적재기의 선택 Release 연결이 빠졌다')
                for row in body_manifest(root, scope, wg)['pairs']:
                    values = dict(specNumber=row['spec'], specRelease=row['release'],
                        specVersion=row['version'], variantId=f"tdoc:spec/{row['spec'].replace('.', '_')}/{row['release']}",
                        releaseId='tdoc:release/' + row['release'].replace('-', '_'))
                    linked = tx.run(variants.MERGE_VARIANT, **values).single()
                    require(linked and linked['hub_linked'] == 1 and linked['rel_linked'] == 1,
                            'TR release 변형의 허브·Release 연결이 다르다')
                    verified = tx.run(variants.VERIFY_VARIANT, specNumber=row['spec'],
                                      specRelease=row['release']).single()
                    require(verified and all(verified[key] == 1 for key in
                            ('variants', 'in_release_of', 'spec_in_release')), 'TR release 변형의 신원이 겹치거나 연결이 빠졌다')
                tx.commit()
    return {'documents': len(reports), 'profile': PROFILE,
            'loader': f'{wg}/phase-5:native_document_and_release_functions',
            'reference_loader': 'phase-1:load_spec_release_references',
            'impact_adjudication': 'full_build_workflow'}


def body_parser(wg: str):
    name = '01_parse_tr_sections.py' if wg == 'RAN5' else '01_parse_tr_chunks.py'
    return native(wg, 9, 'tr-parser/' + name)


def native_body_selection(root: Path, scope: dict, wg: str, parser=None) -> dict[str, dict]:
    copies = verified_inputs(root, scope, wg)
    parser = parser or body_parser(wg)
    expected = {row['spec'] for row in body_manifest(root, scope, wg)['pairs']}
    if wg == 'RAN5':
        metadata_parser = native(wg, 5, 'tr-parser/01_parse_tr_docs.py')
        found = {}
        for spec in sorted(expected):
            directory = input_dir(root, scope, wg) / spec
            names = [p.name for p in directory.iterdir() if p.is_file() and p.suffix.lower() == '.docx']
            name = metadata_parser.select_main_docx_filename(directory, names)
            require(name, 'RAN5 원래 TR 선택기가 본문을 얻지 못했다')
            found[spec] = {'main': directory / name, 'annexes': []}
    else:
        parser.INPUT_DIR = input_dir(root, scope, wg)
        found = parser.discover_tr_files()
        if wg == 'RAN2':
            found = {spec: {'main': path, 'annexes': []} for spec, path in found.items()}
    require(set(found) == expected, '원래 TR 벡터 파서가 선택 규격의 본문을 모두 고르지 못했다')
    for row in found.values():
        consumed = [row['main'], *row.get('annexes', [])]
        require(all(relative_file(root, p) in copies for p in consumed),
                '원래 TR 벡터 파서가 검증 manifest 밖의 본문을 골랐다')
        row['sourceFiles'] = [copies[relative_file(root, p)] for p in consumed]
    return found


def release_payload(document: dict) -> dict:
    return {'release': document['release'], 'specReleases': [document['release']],
            'trVersion': document['trVersion'], 'sourceFiles': document['sourceFiles'],
            'releaseAware': False}


def chunks(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    instance_documents(root, scope, wg)
    parser = body_parser(wg)
    found = native_body_selection(root, scope, wg, parser)
    reports = {row['trNumber']: row for row in parsed_documents(root, scope, wg)}
    results = []
    for spec, info in sorted(found.items()):
        report = reports[spec]
        if wg == 'RAN5':
            sections, _ = parser.parse_tr_for_vectordb(spec, info['main'])
            rows, stats = parser.generate_chunks(sections, spec, report)
        elif wg == 'RAN2':
            sections = parser.parse_tr_for_vectordb(spec, info['main'])
            rows, stats = parser.generate_chunks(sections, spec, report['targetRelease'], report['trStatus'])
        else:
            sections = parser.parse_tr_with_annexes(spec, info)
            rows, stats = parser.generate_chunks(sections, spec, report['targetRelease'], report['trStatus'])
        require(rows, f'{wg} 원래 TR 벡터 파서가 본문 청크를 얻지 못했다: {spec}')
        document = {'trNumber': spec, 'release': report['targetRelease'], 'trVersion': report['trVersion'],
                    'sourceFiles': info['sourceFiles'], 'stats': stats, 'chunks': rows}
        for row in rows:
            row.update(release_payload(document))
            if wg == 'RAN5':
                row['sourceFile'] = info['main'].name
        results.append(document)
    directory = paths(root, scope, wg)['chunks']
    expected = {f"{row['trNumber']}/chunks.json" for row in results} | {'parse_summary.json'}
    require({p.relative_to(directory).as_posix() for p in all_files(root, directory)} <= expected,
            '선택 TR 청크 영역에 범위 밖 산출물이 있다')
    for document in results:
        save_json(root, directory / document['trNumber'] / 'chunks.json', document)
    save_json(root, directory / 'parse_summary.json', {'wg': wg, 'kind': 'TR', 'profile': PROFILE,
        'documents': len(results), 'chunks': sum(len(row['chunks']) for row in results)})
    save_json(root, paths(root, scope, wg)['work'] / 'chunks-manifest.json', {
        'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'TR',
        'files': file_manifest(root, all_files(root, directory)),
        'pairs': body_manifest(root, scope, wg)['pairs']})
    checked = chunk_documents(root, scope, wg)
    return {'documents': len(checked), 'chunks': sum(len(row['chunks']) for row in checked),
            'parser': f'{wg}/phase-9:native_body_and_chunk_functions', 'profile': PROFILE}


def chunk_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    wg = selected_wg(scope, wg)
    reports = {row['trNumber']: row for row in parsed_documents(root, scope, wg)}
    found = native_body_selection(root, scope, wg)
    directory = paths(root, scope, wg)['chunks']
    expected = {spec + '/chunks.json' for spec in reports} | {'parse_summary.json'}
    require({p.relative_to(directory).as_posix() for p in all_files(root, directory)} == expected,
            '선택 TR 청크 영역의 파일 집합이 다르다')
    proof = bs.validate_manifest(root, scope, paths(root, scope, wg)['work'] / 'chunks-manifest.json')
    require(proof.get('wg') == wg and proof.get('kind') == 'TR'
            and proof['pairs'] == body_manifest(root, scope, wg)['pairs']
            and set(proof['files']) == {relative_file(root, p) for p in all_files(root, directory)},
            'TR 청크 manifest의 범위가 다르다')
    result, seen = [], set()
    section_field = 'sectionId' if wg == 'RAN5' else 'trSectionId'
    for spec, report in sorted(reports.items()):
        document = json.loads((directory / spec / 'chunks.json').read_text())
        require((document.get('trNumber'), document.get('release'), document.get('trVersion'), document.get('sourceFiles')) ==
                (spec, report['targetRelease'], report['trVersion'], found[spec]['sourceFiles'])
                and isinstance(document.get('chunks'), list) and document['chunks'],
                'TR 벡터 원문의 규격·Release·판본·본문 출처가 다르다')
        for row in document['chunks']:
            require(isinstance(row.get('chunkId'), str) and row['chunkId'].startswith(spec + '-')
                    and row['chunkId'] not in seen and row.get('trNumber') == spec
                    and isinstance(row.get(section_field), str) and row[section_field].startswith(spec + '-')
                    and isinstance(row.get('text'), str) and row['text'].strip()
                    and all(row.get(key) == value for key, value in release_payload(document).items())
                    and row.get('sourceFile') in {Path(name).name for name in document['sourceFiles']},
                    'TR 벡터 청크의 고유 신원·본문·Release·출처가 다르다')
            seen.add(row['chunkId'])
        result.append(document)
    return result


def verify_vector_inventory(client, collection: str, documents: list[dict], point_id, *, provenance=True) -> set[str]:
    dimension = sources.verify_dense_collection(client, collection)
    expected = {row['chunkId']: (row, document) for document in documents for row in document['chunks']}
    require(client.count(collection, exact=True).count == len(expected),
            '범위 CQ: 실제 TR 벡터 포인트 수가 선택 청크와 다르다')
    seen, offsets, offset = set(), set(), None
    while True:
        points, offset = client.scroll(collection, limit=128, offset=offset, with_payload=True, with_vectors=True)
        for point in points:
            payload = point.payload or {}
            identity = payload.get('chunkId')
            require(identity in expected and identity not in seen and point.id == point_id(identity),
                    '범위 CQ: 범위 밖·중복 TR 벡터 청크 또는 잘못된 포인트 ID가 있다')
            require(sources.valid_dense_vector(point.vector, dimension, normalized=True),
                    '범위 CQ: 저장 TR 벡터의 차원·유한수·단위 norm이 다르다')
            row, document = expected[identity]
            require(all(payload.get(key) == row.get(key) for key in
                        ('text', 'trNumber', 'trSectionId', 'sectionId', 'sectionNumber', 'sourceFile',
                         'sectionTitle', 'level', 'chunkIndex', 'totalChunks', 'tokenCount'))
                    and all(payload.get(key) == row[key] for key in
                        ('status', 'isAnnex', 'hasTable', 'chunkType', 'trTitle', 'trStatus') if key in row),
                    '범위 CQ: 실제 TR 벡터 본문·절·원문 연결이 선택 청크와 다르다')
            if provenance:
                require(all(payload.get(key) == value for key, value in release_payload(document).items()),
                        '범위 CQ: 실제 TR 벡터 Release·판본·출처가 다르다')
            seen.add(identity)
        if offset is None:
            break
        require(str(offset) not in offsets, '범위 CQ: TR 벡터 페이지 커서가 반복된다')
        offsets.add(str(offset))
    require(seen == set(expected), '범위 CQ: 선택 TR 벡터 청크가 빠졌다')
    return seen


def embed(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    documents = chunk_documents(root, scope, wg)
    relative = Path(f'scripts/tsg/RAN/formal/{wg}/phase-9/qdrant/01_load_qdrant.py')
    run_cli(root, relative, '--resume')
    loader = native(wg, 9, 'qdrant/01_load_qdrant.py')
    from qdrant_client import QdrantClient
    collection = wg.lower() + '_tr_sections'
    client = QdrantClient(url='http://localhost:6333')
    try:
        verify_vector_inventory(client, collection, documents, loader.generate_point_id, provenance=False)
        from qdrant_client.http.models import PayloadSchemaType
        for field in ('release', 'specReleases', 'trVersion', 'sourceFiles'):
            client.create_payload_index(collection_name=collection, field_name=field,
                                        field_schema=PayloadSchemaType.KEYWORD, wait=True)
        for document in documents:
            ids = [loader.generate_point_id(row['chunkId']) for row in document['chunks']]
            for start in range(0, len(ids), 128):
                client.set_payload(collection_name=collection, payload=release_payload(document),
                                   points=ids[start:start + 128], wait=True)
        verify_vector_inventory(client, collection, documents, loader.generate_point_id)
    finally:
        client.close()
    return {'collection': collection, 'input_chunks': sum(len(row['chunks']) for row in documents),
            'loader': f'{wg}/phase-9:native_local_Qdrant_loader', 'profile': PROFILE}


def verify_tr_references(reports: dict[str, dict], edges) -> int:
    """Check the native bibliography's selected endpoints and inverse edges exactly."""
    expected = {(source, target) for source, report in reports.items()
                for target in report.get('referencesTR', []) if target in reports and target != source}
    desired = {('REFERENCES_TR', source, target) for source, target in expected}
    desired |= {('REFERENCED_BY_TR', target, source) for source, target in expected}
    require(all(row['source_is_tr'] is True and row['target_is_tr'] is True for row in edges)
            and Counter((row['relation'], row['source'], row['target']) for row in edges) == Counter(desired),
            '범위 CQ: 실제 TR 참조·역참조의 방향·중복·선택 대상이 원래 참고문헌과 다르다')
    return len(expected)


def verify_tr_rp_values(wg: str, report: dict, stored) -> None:
    """Compare RP properties using the native generator/loader's null policy."""
    for field in ('studyItemRpNumber', 'workItemRpNumber'):
        expected = report.get(field)
        if wg in {'RAN2', 'RAN3'}:
            expected = (expected if isinstance(expected, str)
                        and re.fullmatch(r'RP-\d{6}', expected) else None)
        elif wg == 'RAN1':
            expected = expected or None
        require(stored[field] == expected, '범위 CQ: 실제 TR 문서의 RP 원문 값이 다르다: ' + field)


def cq(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    instance_documents(root, scope, wg)
    reports = {row['trNumber']: row for row in parsed_documents(root, scope, wg)}
    documents = chunk_documents(root, scope, wg)
    from common import credentials
    from neo4j import GraphDatabase
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import FieldCondition, Filter, MatchValue
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            def read(tx):
                stored = list(tx.run('MATCH (t:TechnicalReport) OPTIONAL MATCH (t)-[:TARGET_RELEASE]->(r:Release) '
                    'RETURN t.trNumber AS spec,t.trVersion AS version,t.trTitle AS title,t.trStatus AS status,'
                    't.scope AS scope,t.conclusions AS conclusions,r.releaseName AS release,'
                    't.studyItemRpNumber AS studyItemRpNumber,t.workItemRpNumber AS workItemRpNumber'))
                variants = list(tx.run('MATCH (v:Spec) WHERE v.specRelease IS NOT NULL AND v.specNumber IN $specs '
                    'OPTIONAL MATCH (v)-[:IN_RELEASE_OF]->(h:Spec) OPTIONAL MATCH (v)-[:SPEC_IN_RELEASE]->(r:Release) '
                    'RETURN v.specNumber AS spec,v.specRelease AS release,v.specVersion AS version,'
                    'h.specNumber AS hub,h.specRelease AS hubRelease,r.releaseName AS releaseName', specs=sorted(reports)))
                assertions = tx.run('MATCH (t:TechnicalReport)-[r]->() WHERE type(r) IN '
                    "['HAS_TR_IMPACT','RELATED_TO_WORK_ITEM'] RETURN count(r) AS n").single()['n']
                references = list(tx.run('MATCH (s)-[r]->(t) WHERE type(r) IN '
                    "['REFERENCES_TR','REFERENCED_BY_TR'] "
                    'RETURN type(r) AS relation,s.trNumber AS source,t.trNumber AS target,'
                    's:TechnicalReport AS source_is_tr,t:TechnicalReport AS target_is_tr'))
                return stored, variants, assertions, references
            stored, variants, assertions, references = session.execute_read(read)
    require(Counter(row['spec'] for row in stored) == Counter(reports.keys()) and assertions == 0,
            '범위 CQ: 실제 TR 문서 집합 또는 문서 근거 프로필이 다르다')
    for row in stored:
        report = reports[row['spec']]
        require((row['version'], row['title'], row['status'], row['release']) ==
                (report['trVersion'], report['trTitle'], report['trStatus'], report['targetRelease'])
                and all((row[key] or None) == (report.get(key) or None) for key in ('scope', 'conclusions')),
                '범위 CQ: 실제 TR 문서의 판본·Release·원문 값이 다르다')
        verify_tr_rp_values(wg, report, row)
    expected_pairs = {(spec, report['targetRelease']) for spec, report in reports.items()}
    require(Counter((row['spec'], row['release']) for row in variants) == Counter(expected_pairs)
            and all(row['version'] == reports[row['spec']]['trVersion'] and row['hub'] == row['spec']
                and row['hubRelease'] is None and row['releaseName'] == row['release'] for row in variants),
            '범위 CQ: 실제 TR Spec 판본·허브·Release 연결이 다르다')
    reference_pairs = verify_tr_references(reports, references)
    collection = wg.lower() + '_tr_sections'
    client = QdrantClient(url='http://localhost:6333')
    try:
        loader = native(wg, 9, 'qdrant/01_load_qdrant.py')
        seen = verify_vector_inventory(client, collection, documents, loader.generate_point_id)
        document_checks = sources.verify_selected_spec_vectors(client, collection, documents, loader.generate_point_id)
    finally:
        client.close()
    search = native(wg, 9, 'validation/01_validate_search.py')
    search_client = search.SearchClient(search.Config(use_rerank=False))
    probes = []
    try:
        for document in documents:
            target = document['chunks'][0]
            query = target.get('sectionTitle') or target['text']
            result = search_client.qdrant.query_points(collection_name=collection,
                query=search_client.embed_query(query), with_payload=True, limit=1,
                query_filter=Filter(must=[
                    FieldCondition(key='trNumber', match=MatchValue(value=document['trNumber'])),
                    FieldCondition(key='specReleases', match=MatchValue(value=document['release']))]))
            allowed = {row['chunkId'] for row in document['chunks']}
            require(result.points and all((hit.payload or {}).get('chunkId') in allowed
                    and (hit.payload or {}).get('trNumber') == document['trNumber']
                    and (hit.payload or {}).get('release') == document['release'] for hit in result.points),
                    '범위 CQ: 실제 로컬 Release 검색에서 선택 TR 근거를 얻지 못했다')
            probes.append({'spec': document['trNumber'], 'release': document['release'],
                           'query': query, 'chunk_ids': [hit.payload['chunkId'] for hit in result.points]})
    finally:
        search_client.qdrant.close()
    return {'passed': True, 'validation_scope': PROFILE, 'source_pairs': len(reports),
            'kg_documents': len(stored), 'kg_reference_pairs': reference_pairs,
            'vector_chunks': len(seen), 'search_probes': probes, 'document_vector_samples': document_checks,
            'full_corpus_CQ_executed': False, 'impact_adjudication': 'full_build_workflow',
            'questions': [{'id': key, 'passed': True} for key in
                ('source_identity', 'TR_document_values', 'release_hub_links', 'TR_bibliographic_references',
                 'vector_body_document_join', 'stored_vector_geometry', 'document_vector_samples', 'local_release_search')]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--action', choices=ACTIONS, required=True)
    parser.add_argument('--wg', choices=WGS, required=True)
    args = parser.parse_args(argv)
    try:
        require_inherited_lock(ROOT)
        scope = bs.load_contract(ROOT)
        require(scope is not None, '제한 구축 범위가 없다')
        wg = selected_wg(scope, args.wg)
        state_path = ROOT / 'logs/common/bootstrap/state.json'
        relative_file(ROOT, state_path)
        state = json.loads(state_path.read_text())
        key = f'bounded.tr.{args.action}@{wg}'
        require(state.get('context', {}).get('scope') == scope
                and state.get('steps', {}).get(key, {}).get('status') == 'running',
                '제한 TR 처리기는 실행기의 고정 범위·running 단계 안에서 실행한다')
        result = globals()[args.action](ROOT, scope, wg)
        save_json(ROOT, paths(ROOT, scope, wg)['work'] / 'receipts' / (args.action + '.json'), {
            'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': wg, 'kind': 'TR',
            'action': args.action, 'result': result})
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (Refused, OSError, ValueError, KeyError, TypeError) as error:
        message = str(error) if isinstance(error, Refused) else type(error).__name__
        print(f'제한 TR 구축 거절: {message}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
