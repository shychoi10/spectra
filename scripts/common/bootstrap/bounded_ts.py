#!/usr/bin/env python3
"""bounded_ts.py — 검증된 선택 TS를 원래 파서·KG·VDB 적재기로 구축한다.

Spec: docs/common/process/internal_install_guide.md 범위 고르기.
Ontology: 실제 표지의 Spec·Release 허브와 release별 Section·벡터 신원.
Cycle: 다운로드 → 입력 manifest → 원래 파서·SHACL → KG·VDB → 범위 CQ.
배경: 회의 전체 구축의 참조 입력을 실제 선택 규격의 표지에서 얻는다.
사용: run_bootstrap.py가 선택한 bounded DAG의 --action으로 실행한다.
LLM 호출: 없음. download만 공식 원격 자료에 접근하며 embed·cq는 로컬 모델을 쓴다.
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stage_graph as sg
import bounded_scope as bs
import bounded_spec_sources as sources
from bootstrap_runtime import Refused, file_hash, file_manifest, lock_fds, relative_file, require_inherited_lock
from atomic_io import write_json_atomic

ROOT = sg.PROJECT_ROOT
sys.path.insert(0, str(ROOT / 'scripts/common'))
FORMAL = Path('scripts/tsg/RAN/formal/RAN1')
PHASE0 = Path('scripts/tsg/RAN/formal/common/phase-0')
ACTIONS = ('preflight', 'download', 'transform', 'source_context', 'references', 'parse', 'jsonld',
           'shacl', 'provision', 'load', 'chunks', 'embed', 'cq')
WGS = tuple(f'RAN{i}' for i in range(1, 6))


def require(value, message):
    if not value:
        raise Refused(message)


def save_json(root: Path, path: Path, document) -> None:
    relative_file(root, path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, document)


def load_module(relative: Path, name: str):
    return sources.load_module(relative, name)


def run_cli(root: Path, relative: Path, *arguments: str) -> None:
    relative_file(root, root / relative)
    result = subprocess.run([sys.executable, '-B', str(root / relative), *map(str, arguments)],
                            cwd=root, pass_fds=lock_fds(root), check=False)
    if result.returncode:
        raise Refused(f'선택 구축의 원래 처리기가 실패했다: {relative.as_posix()} (exit {result.returncode})')


def selected_wg(scope: dict, wg: str | None = None) -> str:
    candidates = sorted({row['wg'] for row in bs.selected_documents(scope, kind='TS')})
    if wg is None:
        require(len(candidates) == 1, '선택 TS 처리에는 한 WG를 명시한다')
        return candidates[0]
    require(wg in candidates, '선택 TS 처리 WG가 고정 범위 밖이다')
    return wg


def formal(wg: str) -> Path:
    return Path('scripts/tsg/RAN/formal') / wg


def paths(root: Path, scope: dict, wg: str | None = None) -> dict[str, Path]:
    return sources.paths(root, scope, selected_wg(scope, wg), 'TS')


def owned_roots(root: Path, scope: dict, wg: str | None = None) -> list[Path]:
    return sources.owned_roots(root, scope, selected_wg(scope, wg))


def all_files(root: Path, base: Path) -> list[Path]:
    return sources.all_files(root, base)


def require_empty_workspace(root: Path, scope: dict) -> None:
    sources.require_empty_workspace(root, scope)


def corpus_inventory(root: Path, scope: dict, wg: str | None = None) -> dict[str, str]:
    return sources.corpus_inventory(root, scope, selected_wg(scope, wg), 'TS')


def download(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.download(root, scope, selected_wg(scope, wg), 'TS',
                            runner=run_cli, module_loader=load_module)


def source_manifest(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.source_manifest(root, scope, selected_wg(scope, wg), 'TS')


def transform(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.transform(root, scope, selected_wg(scope, wg), 'TS',
                             runner=run_cli, module_loader=load_module)


def body_manifest(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.body_manifest(root, scope, selected_wg(scope, wg), 'TS', module_loader=load_module)


def verified_cover_titles(root: Path, document: dict) -> tuple[dict, list]:
    return sources.verified_cover_titles(root, document, 'TS', module_loader=load_module)


def references(root: Path, scope: dict, wg: str | None = None) -> dict:
    return sources.references(root, scope, selected_wg(scope, wg), 'TS', module_loader=load_module)


def reference_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    return sources.reference_documents(root, scope, selected_wg(scope, wg), 'TS', module_loader=load_module)


def source_context(root: Path, scope: dict, wg: str | None = None) -> dict:
    """유지 중인 원문 문맥 계획과 실제 선택한 edition의 호환성을 적재 전에 확인한다."""
    wg = selected_wg(scope, wg)
    document = body_manifest(root, scope, wg)
    plan_path = root / 'ontology/config/ts_source_context_splits.json.gz'
    relative_file(root, plan_path)
    plan = json.loads(gzip.decompress(plan_path.read_bytes()))
    require(isinstance(plan, dict) and isinstance(plan.get('records'), list)
            and all(isinstance(row, dict) for row in plan['records']),
            '유지 중인 TS 원문 문맥 계획의 records 계약이 다르다')
    publication = load_module(Path('scripts/tsg/RAN/formal/common/ts_source_context_publication.py'),
                              'bounded_ts_context_publication')
    editions = []
    for pair in document['pairs']:
        try:
            context = publication.producer_source_context(wg, pair['spec'], pair['release'],
                        [root / name for name in pair['body_files']], root)
        except ValueError as error:
            raise Refused('선택 원문의 문맥 계획 SHA가 다르다. 원래 prepare_ts_source_context_split.py와 '
                          'publish_ts_source_context_plan.py로 실제 원문의 SHA를 기록한 계획을 준비한다') from error
        edition = [wg, pair['spec'], pair['release']]
        editions.append({'edition': edition, 'reviewed_records': sum(
            row.get('edition') == edition for row in plan['records']),
            'path': 'verified_reviewed_context' if context else 'original_parser_source_contract'})
    return {'passed': True, 'plan_sha256': file_hash(plan_path), 'editions': editions,
            'source_manifest_digest': file_hash(paths(root, scope, wg)['work'] / 'body-manifest.json')}


def parsed_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    wg = selected_wg(scope, wg)
    document = body_manifest(root, scope, wg)
    expected = {f"ts_{row['spec']}_{row['release']}.json" for row in document['pairs']}
    directory = paths(root, scope, wg)['parsed']
    require({p.name for p in all_files(root, directory)} == expected | {'parse_summary_release.json'},
            '선택 TS 파싱 영역에 manifest 밖의 산출물이 있거나 선택 산출물이 없다')
    result = []
    for row in document['pairs']:
        data = json.loads((directory / f"ts_{row['spec']}_{row['release']}.json").read_text())
        require((data.get('spec_number'), data.get('release'), data.get('specVersion')) ==
                (row['spec'], row['release'], row['version']) and data.get('sections'),
                '실제 TS 파서의 규격·Release·판본·Section 신원이 다르다')
        result.append(data)
    return result


def parse(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    document = body_manifest(root, scope, wg)
    parser = load_module(formal(wg) / 'phase-3/ts-parser/parse_ts_docx.py', 'bounded_ts_parser')
    results = [parser.parse_spec_release(row['spec'], row['release'],
                paths(root, scope, wg)['source'] / row['spec'] / row['release']) for row in document['pairs']]
    specs = {row['spec'] for row in document['pairs']}
    ids_by_release = {}
    for result in results:
        ids_by_release.setdefault(result.release, set()).update(section.section_id for section in result.sections)
    for result in results:
        require(result.sections and result.spec_version != 'unknown', '원래 TS 파서가 본문·판본을 얻지 못했다')
        bibliography = parser.ts_citation.build_bibliography([paragraph for section in result.sections
            if parser.ts_citation.is_references_section(section.section_title) for paragraph in section._body_paragraphs])
        # 절 인용은 같은 Release에 실제로 존재하는 ID로만 해소한다. 절 번호 없는
        # TS 참조는 Release를 특정하지 않으므로 모든 선택 규격의 추상 hub를 유지한다.
        for section in result.sections:
            resolved = parser.extract_references(section, f'{result.spec_number}-{result.release}-',
                                                   specs, ids_by_release[result.release], bibliography)
            if wg == 'RAN1':
                section.references = resolved
            else:
                section.references, section.references_spec = resolved
        target = paths(root, scope, wg)['parsed'] / f'ts_{result.spec_number}_{result.release}.json'
        save_json(root, target, parser.to_output_dict(result))
    save_json(root, paths(root, scope, wg)['parsed'] / 'parse_summary_release.json', {
        'wg': wg, 'total': {'spec_releases': len(results), 'specs': len(specs),
            'sections': sum(len(row.sections) for row in results),
            'tables': sum(len(row.tables) for row in results), 'figures': sum(len(row.figures) for row in results),
            'void_sections': sum(section.is_void for row in results for section in row.sections),
            'references': sum(len(section.references) for row in results for section in row.sections),
            'references_spec': sum(len(getattr(section, 'references_spec', []))
                                   for row in results for section in row.sections),
            'warnings': sum(len(row.warnings) for row in results)},
        'per_spec_release': {f'{row.spec_number}_{row.release}': {'version': row.spec_version,
            'parts': len(row.parts), 'sections': len(row.sections),
            'tables': len(row.tables), 'figures': len(row.figures),
            'warnings': len(row.warnings)} for row in results},
        'skipped_spec_releases': [], 'excluded_specs': []})
    output = parsed_documents(root, scope, wg)
    return {'documents': len(output), 'sections': sum(len(row['sections']) for row in output),
            'parser': 'original_parse_spec_release_and_reference_resolver'}


def structure_documents(parsed: list[dict], wg: str) -> tuple[dict, object]:
    """원래 JSON-LD 또는 직접 JSON 적재 계약과 같은 SHACL 투영을 만든다."""
    generator_wg = wg if wg in {'RAN1', 'RAN2', 'RAN3'} else 'RAN3'
    generator = load_module(formal(generator_wg) / 'phase-3/ts-parser/generate_ts_jsonld.py',
                             'bounded_ts_jsonld')
    incoming = generator.build_referenced_by(parsed)
    tables = generator.build_contains(parsed, 'tables', 'tableId')
    figures = generator.build_contains(parsed, 'figures', 'figureId')
    documents = {'sections.jsonld': generator.generate_sections(parsed, incoming, tables, figures),
                 'ts_tables.jsonld': generator.generate_tables(parsed),
                 'ts_figures.jsonld': generator.generate_figures(parsed),
                 'spec_extensions.jsonld': generator.generate_spec_extensions(parsed)}
    if wg in {'RAN2', 'RAN3', 'RAN4', 'RAN5'}:
        # 원래 모든 REFERENCES_SPEC 적재기는 Section→추상 Spec hub로 연결한다.
        # 선택 JSON-LD도 실제 Phase-1 hub IRI를 써서 같은 의미를 직접 보존한다.
        originals = {section['sectionId']: section for row in parsed for section in row['sections']}
        for node in documents['sections.jsonld']['@graph']:
            targets = originals[node['sectionId']].get('referencesSpec', [])
            if targets:
                node['referencesSpec'] = ['tdoc:spec/' + target.replace('.', '_') for target in targets]
    if wg in {'RAN4', 'RAN5'}:
        # 원래 load_has_section은 부모가 없는 절을 Spec에 연결한다. 원문의
        # 제목 수준이 2 이상이어도 부모 절이 없으면 같은 root 관계를 유지한다.
        extensions = {node['@id']: node for node in documents['spec_extensions.jsonld']['@graph']}
        for row in parsed:
            node = extensions[generator.spec_uri(row['spec_number'], row['release'])]
            roots = [generator.section_uri(section['sectionId']) for section in row['sections']
                     if section.get('parentSectionId') is None]
            if roots:
                node['hasSection'] = roots
            else:
                node.pop('hasSection', None)
    return documents, generator


def jsonld(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    parsed = parsed_documents(root, scope, wg)
    documents, generator = structure_documents(parsed, wg)
    projection = wg in {'RAN4', 'RAN5'}
    if projection:
        run_cli(root, formal(wg) / 'phase-3/ts-parser/validate_release_integrity.py', '--wg', wg)
    paths(root, scope, wg)['instances'].mkdir(parents=True, exist_ok=True)
    for name, document in documents.items():
        if projection:
            save_json(root, paths(root, scope, wg)['instances'] / name,
                      generator.canonical_document(document, wg=wg))
        elif wg == 'RAN2':
            generator.save_jsonld(document, paths(root, scope, wg)['instances'], name)
        else:
            generator.save_jsonld(document, paths(root, scope, wg)['instances'], name, wg=wg)
    if not projection:
        arguments = ['--wg', wg]
        if wg in {'RAN2', 'RAN3'}:
            arguments.extend(['--reference-hubs', str(paths(root, scope, wg)['references'] / 'specs.jsonld')])
        run_cli(root, formal(wg) / 'phase-3/ts-parser/validate_ts_jsonld.py', *arguments)
    return {'documents': sorted(documents), 'nodes': sum(len(doc['@graph']) for doc in documents.values()),
            'native_loader_input': 'parsed_JSON' if projection else 'JSON-LD',
            'shacl_projection_only': projection}


def instance_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    wg = selected_wg(scope, wg)
    parsed = parsed_documents(root, scope, wg)
    documents = reference_documents(root, scope, wg)
    names = {'sections.jsonld', 'ts_tables.jsonld', 'ts_figures.jsonld', 'spec_extensions.jsonld'}
    require({p.name for p in all_files(root, paths(root, scope, wg)['instances'])} == names,
            '선택 TS JSON-LD 산출 영역의 파일 집합이 다르다')
    actual = {name: json.loads((paths(root, scope, wg)['instances'] / name).read_text()) for name in sorted(names)}
    if wg in {'RAN4', 'RAN5'}:
        expected, generator = structure_documents(parsed, wg)
        require(actual == {name: generator.canonical_document(document, wg=wg)
                           for name, document in expected.items()},
                '선택 TS의 SHACL 투영이 원래 parsed-JSON 적재 입력과 다르다')
    documents.extend(actual.values())
    return documents


def shacl(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    documents = instance_documents(root, scope, wg)
    return sources.shacl_documents(root, documents, 'TS')


def provision(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    instance_documents(root, scope, wg)
    return sources.provision(root, scope, wg, runner=run_cli, module_loader=load_module)


def load(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    document = body_manifest(root, scope, wg)
    instance_documents(root, scope, wg)
    from common import credentials
    from neo4j import GraphDatabase
    # 공통 Spec/Release 쿼리는 기존 RAN1 helper를 쓰고 실제 WG의 mount를 지정한다.
    loader = load_module(FORMAL / 'phase-1/neo4j/01_load_kg.py', 'bounded_reference_loader')
    reference_root = sg.axis.tree_path('ontology_instances', wg=wg, phase=1, root=root)
    reference_suffix = paths(root, scope, wg)['references'].relative_to(reference_root).as_posix()
    import_base = sg.axis.import_url(wg, 1)
    if reference_suffix != '.':
        import_base = import_base.rstrip('/') + '/' + reference_suffix
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        loader.load_spec_release_references(driver, import_base=import_base)
    run_cli(root, formal(wg) / 'phase-3/neo4j/01_load_ts_structure.py')
    return {'loader': 'original_release_aware_TS_structure',
            'reference_loader': 'phase-1/01_load_kg.py:load_spec_release_references',
            'reference_pairs': len(document['pairs']), 'manual_cypher_patch': False}


def chunks(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    instance_documents(root, scope, wg)
    source_context(root, scope, wg)
    parser = load_module(formal(wg) / 'phase-7/ts-parser/01_parse_ts_sections.py', 'bounded_ts_body_parser')
    parser.TS_SPECS = list(bs.specs_for(scope, wg, 'TS'))
    parser.main()
    rows = chunk_documents(root, scope, wg)
    return {'documents': len(rows), 'chunks': sum(len(row['chunks']) for row in rows),
            'parser': 'original_TS_section_parser_with_verified_selected_specs'}


def kg_section_id(spec: str, release: str, section: str) -> str:
    prefix = spec + '-'
    require(isinstance(section, str) and section.startswith(prefix), '벡터 Section 식별자가 선택 규격 밖이다')
    return section if section.startswith(prefix + release + '-') else prefix + release + '-' + section[len(prefix):]


def chunk_documents(root: Path, scope: dict, wg: str | None = None) -> list[dict]:
    wg = selected_wg(scope, wg)
    manifest = body_manifest(root, scope, wg)
    parsed = parsed_documents(root, scope, wg)
    ids = {section['sectionId'] for row in parsed for section in row['sections']}
    directory = paths(root, scope, wg)['chunks']
    expected = {'parse_summary.json', *(spec + '/chunks.json' for spec in bs.specs_for(scope, wg, 'TS'))}
    require({p.relative_to(directory).as_posix() for p in all_files(root, directory)} == expected,
            '선택 TS 벡터 파싱 영역에 범위 밖 산출물이 있거나 선택 산출물이 없다')
    results, chunk_ids = [], set()
    for row in manifest['pairs']:
        data = json.loads((directory / row['spec'] / 'chunks.json').read_text())
        require((data.get('specNumber'), data.get('release'), data.get('sourceFiles')) ==
                (row['spec'], row['release'], row['body_files']) and data.get('chunks'),
                '벡터 파서의 실제 원문 신원이 본문 manifest와 다르다')
        for chunk in data['chunks']:
            require(isinstance(chunk.get('text'), str) and chunk['text'].strip()
                    and chunk.get('specNumber') == row['spec']
                    and isinstance(chunk.get('chunkId'), str) and chunk['chunkId'] not in chunk_ids
                    and kg_section_id(row['spec'], row['release'], chunk.get('sectionId')) in ids,
                    '실제 TS 벡터 청크의 본문·고유 식별자·KG Section 연결이 다르다')
            chunk_ids.add(chunk['chunkId'])
        results.append(data)
    return results


def embed(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    rows = chunk_documents(root, scope, wg)
    run_cli(root, formal(wg) / 'phase-7/qdrant/01_load_qdrant.py', '--resume')
    loader = load_module(formal(wg) / 'phase-7/qdrant/01_load_qdrant.py', 'bounded_ts_vector_loader')
    versions = {row['spec']: row['version'] for row in body_manifest(root, scope, wg)['pairs']}
    from qdrant_client import QdrantClient
    collection = f'{wg.lower()}_ts_sections'
    client = QdrantClient(url='http://localhost:6333')
    try:
        verify_vector_inventory(client, collection, rows, versions, loader.generate_point_id, provenance=False)
        for document in rows:
            ids = [loader.generate_point_id(chunk['chunkId']) for chunk in document['chunks']]
            for start in range(0, len(ids), 128):
                client.set_payload(collection_name=collection,
                    payload=release_payload(document, versions[document['specNumber']]),
                    points=ids[start:start + 128], wait=True)
        verify_vector_inventory(client, collection, rows, versions, loader.generate_point_id)
    finally:
        client.close()
    return {'collection': f'{wg.lower()}_ts_sections', 'input_chunks': sum(len(row['chunks']) for row in rows),
            'loader': 'original_local_TS_Qdrant_loader'}


def release_payload(document: dict, version: str) -> dict:
    # 선택 환경의 대표 본문 층이다. 공식 전체 목록의 최신판 여부는 주장하지 않는다.
    return {'release': document['release'], 'specReleases': [document['release']],
            'specVersion': version, 'sourceFiles': document['sourceFiles'], 'releaseAware': False}


def verify_vector_inventory(client, collection: str, documents: list[dict], versions: dict,
                            point_id, *, provenance=True) -> set[str]:
    """전체 포인트의 벡터 설정·수치와 본문·고유 ID·판본을 대조한다."""
    dimension = sources.verify_dense_collection(client, collection)
    expected = {chunk['chunkId']: (chunk, document) for document in documents for chunk in document['chunks']}
    require(client.count(collection, exact=True).count == len(expected),
            '범위 CQ: 실제 벡터 포인트 수가 선택 파서 산출과 다르다')
    seen, offsets, offset = set(), set(), None
    while True:
        points, offset = client.scroll(collection, limit=128, offset=offset,
                                        with_payload=True, with_vectors=True)
        for point in points:
            payload = point.payload or {}
            identity = payload.get('chunkId')
            require(identity in expected and identity not in seen and point.id == point_id(identity),
                    '범위 CQ: 실제 벡터 포인트에 범위 밖·중복 청크 또는 잘못된 포인트 ID가 있다')
            require(sources.valid_dense_vector(point.vector, dimension, normalized=True),
                    '범위 CQ: 저장 TS 벡터의 차원·유한수·단위 norm이 다르다')
            chunk, document = expected[identity]
            keys = ('text', 'specNumber', 'sectionId', 'sectionNumber', 'sectionTitle',
                    'level', 'chunkIndex', 'totalChunks')
            require(all(payload.get(key) == chunk.get(key) for key in keys)
                    and 'parentSectionId' in payload
                    and payload['parentSectionId'] == chunk.get('parentSectionId', '')
                    and all((key in payload) == (key in chunk) and payload.get(key) == chunk.get(key)
                            for key in ('sourceContext', 'chunkType', 'isAnnex', 'hasTables', 'hasFigures')),
                    '범위 CQ: 실제 벡터 본문·규격·Section과 원래 청크의 결속이 다르다')
            if provenance:
                require(all(payload.get(key) == value for key, value in
                            release_payload(document, versions[document['specNumber']]).items()),
                        '범위 CQ: 실제 벡터 Release·판본·본문 출처가 다르다')
            seen.add(identity)
        if offset is None:
            break
        require(str(offset) not in offsets, '범위 CQ: TS 벡터 페이지 커서가 반복된다')
        offsets.add(str(offset))
    require(seen == set(expected), '범위 CQ: 실제 벡터 청크 신원이 빠졌다')
    return seen


def release_search(search_client, collection: str, document: dict, query: str):
    """등록된 로컬 질의 인코더와 명시 Release 필터로 같은 edition을 조회한다."""
    from qdrant_client.http.models import FieldCondition, Filter, MatchValue
    result = search_client.qdrant.query_points(collection_name=collection,
        query=search_client.embed_query(query), with_payload=True, limit=1,
        query_filter=Filter(must=[
            FieldCondition(key='specNumber', match=MatchValue(value=document['specNumber'])),
            FieldCondition(key='specReleases', match=MatchValue(value=document['release']))],
            must_not=[FieldCondition(key='releaseAware', match=MatchValue(value=True))]))
    allowed = {chunk['chunkId'] for chunk in document['chunks']}
    require(result.points and all((hit.payload or {}).get('chunkId') in allowed
            and (hit.payload or {}).get('specNumber') == document['specNumber']
            and (hit.payload or {}).get('release') == document['release'] for hit in result.points),
            '범위 CQ: 실제 로컬 Release 검색에서 선택 TS 근거를 얻지 못했다')
    return result.points


def expected_kg_structure(parsed: list[dict], wg: str) -> dict:
    """원래 WG 적재기가 MERGE하는 노드 속성과 방향별 관계를 원문 파싱에서 얻는다."""
    result = {'sections': [], 'tables': [], 'figures': [], 'edges': set()}

    def edge(name, source, target):
        # native MERGE는 입력의 같은 관계를 하나로 저장한다. 실제 DB의 중복은 따로 센다.
        result['edges'].add((name, *source, *target))

    for document in parsed:
        spec = ('Spec', document['spec_number'], document['release'])
        for section in document['sections']:
            sid = section['sectionId']
            node = ('Section', sid, None)
            result['sections'].append((sid, document['spec_number'], section['sectionNumber'],
                section['sectionTitle'], section['level'], section.get('isVoid', False)))
            edge('BELONGS_TO_SPEC', node, spec)
            parent = section.get('parentSectionId')
            if parent:
                edge('PARENT_SECTION', node, ('Section', parent, None))
                edge('HAS_SUB_SECTION', ('Section', parent, None), node)
            root = parent is None if wg in {'RAN4', 'RAN5'} else section['level'] == 1
            if root:
                edge('HAS_SECTION', spec, node)
            for target in section.get('references', []):
                edge('REFERENCES_SECTION', node, ('Section', target, None))
                edge('REFERENCED_BY_SECTION', ('Section', target, None), node)
            if wg != 'RAN1':
                for target in section.get('referencesSpec', []):
                    edge('REFERENCES_SPEC', node, ('Spec', target, None))
        for key, label, prefix, contains, inverse in (
                ('tables', 'TSTable', 'table', 'CONTAINS_TABLE', 'TABLE_IN_SECTION'),
                ('figures', 'TSFigure', 'figure', 'CONTAINS_FIGURE', 'FIGURE_IN_SECTION')):
            for item in document[key]:
                identity = item[prefix + 'Id']
                caption = item.get(prefix + 'Caption')
                section_id = item.get('sectionId')
                if wg in {'RAN1', 'RAN2', 'RAN3'}:
                    # 원래 JSON-LD 생성기는 빈 caption·sectionId를 생략한다. 직접
                    # JSON 적재 WG는 빈 문자열을 그대로 SET하는 차이를 보존한다.
                    caption = caption or None
                    section_id = section_id or None
                result[key].append((identity, item[prefix + 'Number'], caption))
                if section_id is not None:
                    section = ('Section', section_id, None)
                    node = (label, identity, None)
                    edge(contains, section, node)
                    edge(inverse, node, section)
    result['edges'] = list(result['edges'])
    return result


def read_kg_structure(tx) -> dict:
    """실제 저장된 TS 노드와 원래 TS 적재기가 소유한 관계를 빠짐없이 읽는다."""
    sections = tx.run('MATCH (s:Section) RETURN s.sectionId AS id,s.specNumber AS spec,'
        's.sectionNumber AS number,s.sectionTitle AS title,s.level AS level,s.isVoid AS isVoid')
    tables = tx.run('MATCH (t:TSTable) RETURN t.tableId AS id,t.tableNumber AS number,t.tableCaption AS caption')
    figures = tx.run('MATCH (f:TSFigure) RETURN f.figureId AS id,f.figureNumber AS number,f.figureCaption AS caption')
    # TR의 impact 관계는 별도 계약이다. 잘못된 hub/root·외부 endpoint도 함께 읽는다.
    relations = ('BELONGS_TO_SPEC|HAS_SECTION|HAS_SUB_SECTION|PARENT_SECTION|CONTAINS_TABLE|'
                 'TABLE_IN_SECTION|CONTAINS_FIGURE|FIGURE_IN_SECTION|REFERENCES_SECTION|'
                 'REFERENCED_BY_SECTION|REFERENCES_SPEC')
    edges = tx.run('MATCH (a)-[r:' + relations + ']->(b) '
        'RETURN type(r) AS relation,labels(a) AS sourceLabels,properties(a) AS source,'
        'labels(b) AS targetLabels,properties(b) AS target')

    def endpoint(labels, properties):
        kinds = [(label, key) for label, key in (('Section', 'sectionId'), ('TSTable', 'tableId'),
                 ('TSFigure', 'figureId'), ('Spec', 'specNumber')) if label in labels]
        require(len(kinds) == 1 and isinstance(properties.get(kinds[0][1]), str),
                '범위 CQ: 실제 KG TS 관계의 endpoint 라벨 또는 고유 식별자가 다르다')
        label, key = kinds[0]
        return label, properties[key], properties.get('specRelease') if label == 'Spec' else None

    return {'sections': [(row['id'], row['spec'], row['number'], row['title'], row['level'], row['isVoid'])
                         for row in sections],
            'tables': [(row['id'], row['number'], row['caption']) for row in tables],
            'figures': [(row['id'], row['number'], row['caption']) for row in figures],
            'edges': [(row['relation'], *endpoint(row['sourceLabels'], row['source']),
                       *endpoint(row['targetLabels'], row['target'])) for row in edges]}


def verify_kg_structure(parsed: list[dict], wg: str, actual: dict) -> dict:
    expected = expected_kg_structure(parsed, wg)
    # bool/int 등 Python의 느슨한 동등성이 실제 저장 자료형 변형을 숨기지 않게 한다.
    def counts(rows):
        return Counter(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows)
    for key, label in (('sections', 'Section 속성'), ('tables', '표 속성'),
                       ('figures', '그림 속성'), ('edges', '소속·계층·표·그림·인용 관계')):
        require(counts(actual[key]) == counts(expected[key]),
                f'범위 CQ: 실제 KG {label}의 전수 집합이 원래 TS 적재 계약과 다르다')
    return {'kg_' + key: len(actual[key]) for key in expected}


def cq(root: Path, scope: dict, wg: str | None = None) -> dict:
    wg = selected_wg(scope, wg)
    manifest = body_manifest(root, scope, wg)
    parsed = parsed_documents(root, scope, wg)
    docs = chunk_documents(root, scope, wg)
    from common import credentials
    from neo4j import GraphDatabase
    from qdrant_client import QdrantClient
    expected_chunks = {chunk['chunkId']: (chunk, row) for row in docs for chunk in row['chunks']}
    selected_pairs = {(row['spec'], row['release']) for row in manifest['pairs']}
    with GraphDatabase.driver(sg.axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode='READ') as session:
            def read(tx):
                variants = list(tx.run('MATCH (s:Spec) WHERE s.specRelease IS NOT NULL '
                    'OPTIONAL MATCH (s)-[:IN_RELEASE_OF]->(h:Spec) '
                    'OPTIONAL MATCH (s)-[:SPEC_IN_RELEASE]->(r:Release) '
                    'RETURN s.specNumber AS spec,s.specRelease AS release,s.specVersion AS version,'
                    'h.specNumber AS hub,h.specRelease AS hubRelease,r.releaseName AS releaseName'))
                return variants, read_kg_structure(tx)
            variants, structure = session.execute_read(read)
    # 같은 WG의 TS/TR action은 하나의 Neo4j를 사용한다. 현재까지 적재된 모든
    # 판본은 전체 고정 선택에 속하고, 이 action의 TS 판본은 모두 존재해야 한다.
    allowed_pairs = {(row['spec'], row['release']) for row in bs.selected_documents(scope, wg)}
    require(Counter((row['spec'], row['release']) for row in variants) <= Counter(allowed_pairs),
            '범위 CQ: 실제 KG에 고정 TS/TR 선택 밖의 규격 판본이나 중복 신원이 있다')
    selected_specs = bs.specs_for(scope, wg, 'TS')
    variants = [row for row in variants if row['spec'] in selected_specs]
    expected_versions = {(row['spec'], row['release']): row['version'] for row in manifest['pairs']}
    require(Counter((row['spec'], row['release']) for row in variants) == Counter(selected_pairs)
            and all(row['version'] == expected_versions[(row['spec'], row['release'])]
                    and row['hub'] == row['spec'] and row['hubRelease'] is None
                    and row['releaseName'] == row['release'] for row in variants),
            '범위 CQ: 실제 KG의 규격 판본·참조 허브·Release 연결이 다르다')
    structure_counts = verify_kg_structure(parsed, wg, structure)
    client = QdrantClient(url='http://localhost:6333')
    versions = {row['spec']: row['version'] for row in manifest['pairs']}
    loader = load_module(formal(wg) / 'phase-7/qdrant/01_load_qdrant.py', 'bounded_ts_vector_loader')
    try:
        seen = verify_vector_inventory(client, f'{wg.lower()}_ts_sections', docs, versions,
                                       loader.generate_point_id)
        document_checks = sources.verify_selected_spec_vectors(
            client, f'{wg.lower()}_ts_sections', docs, loader.generate_point_id)
    finally:
        client.close()
    require(seen == set(expected_chunks), '범위 CQ: 실제 벡터 청크 신원이 빠졌다')
    search = load_module(formal(wg) / 'phase-7/validation/01_validate_search.py', 'bounded_ts_search')
    search_client = search.SearchClient(search.Config())
    probes = []
    try:
        for row in docs:
            target = next(chunk for chunk in row['chunks'] if chunk['text'].strip())
            query = target.get('sectionTitle') or target['text']
            hits = search_client.search(query, top_k=1, spec_filter=row['specNumber'])
            require(hits and all(hit.get('chunkId') in expected_chunks
                    and expected_chunks[hit['chunkId']][1]['specNumber'] == row['specNumber']
                    and hit.get('specNumber') == row['specNumber']
                    and hit.get('sectionId') == expected_chunks[hit['chunkId']][0]['sectionId']
                    and hit.get('evidence_kind') == 'body' for hit in hits),
                    '범위 CQ: 실제 로컬 검색에서 선택 자료의 KG 결속 청크를 얻지 못했다')
            filtered = release_search(search_client, f'{wg.lower()}_ts_sections', row, query)
            probes.append({'spec': row['specNumber'], 'release': row['release'], 'query': query,
                           'chunk_ids': [hit['chunkId'] for hit in hits],
                           'release_chunk_ids': [hit.payload['chunkId'] for hit in filtered]})
    finally:
        close = getattr(search_client, 'close', None)
        if close is not None:
            close()
        else:
            search_client.qdrant.close()
    return {'passed': True, 'validation_scope': 'selected_TS_source_KG_VDB_and_search',
            'source_pairs': len(selected_pairs), **structure_counts, 'vector_chunks': len(seen),
            'search_probes': probes, 'document_vector_samples': document_checks,
            'full_corpus_CQ_executed': False,
            'questions': [{'id': key, 'passed': True} for key in
                          ('source_identity', 'release_hub_links', 'KG_section_identity', 'KG_native_structure',
                           'vector_identity_and_KG_join', 'stored_vector_geometry', 'document_vector_samples',
                           'local_search', 'local_release_search')]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--action', choices=ACTIONS, required=True)
    parser.add_argument('--wg', choices=WGS, required=True)
    args = parser.parse_args(argv)
    try:
        require_inherited_lock(ROOT)
        scope = bs.load_contract(ROOT)
        require(scope is not None, '제한 구축 범위가 없다')
        state_path = ROOT / 'logs/common/bootstrap/state.json'
        relative_file(ROOT, state_path)
        state = json.loads(state_path.read_text())
        key = f'bounded.ts.{args.action}@{args.wg}'
        require(state.get('context', {}).get('scope') == scope
                and state.get('steps', {}).get(key, {}).get('status') == 'running',
                '제한 처리기는 실행기의 고정 범위·running 단계 안에서 실행한다')
        bs.validate_selection(scope)
        selected_wg(scope, args.wg)
        if args.action == 'preflight':
            result = {'scope_digest': bs.selection_digest(scope), 'namespace': scope['namespace'],
                      'validation_scope': 'selected_TS', 'full_corpus_CQ_executed': False}
        else:
            result = globals()[args.action](ROOT, scope, args.wg)
        output = paths(ROOT, scope, args.wg)['work'] / 'receipts' / (args.action + '.json')
        save_json(ROOT, output, {'schema': 1, 'scope_digest': bs.selection_digest(scope),
                                'wg': args.wg, 'kind': 'TS', 'action': args.action, 'result': result})
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (Refused, OSError, ValueError, KeyError, TypeError) as error:
        message = str(error) if isinstance(error, Refused) else type(error).__name__
        print(f'제한 구축 거절: {message}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
