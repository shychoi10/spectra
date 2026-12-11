#!/usr/bin/env python3
"""같은 원문 SHA에서 RAN1~5 전체·선택 TS 처리 결과를 직접 비교한다.

Spec: docs/common/process/internal_install_guide.md 선택 규격 구축.
Ontology: native Section·표·그림·인용·Spec/Release와 본문 벡터 출처.
Cycle: 합성 공식 ZIP/DOCX → 전체/선택 파서 → native 적재 인자·검색 필터 비교.
배경: WG별 처리 규칙과 선택 edition의 원문·관계 결속을 함께 보존한다.
사용: python -B -m unittest test_bounded_ts_backends (bootstrap 디렉터리).
LLM·네트워크·DB·모델 호출 없음. 토큰 수·벡터·외부 클라이언트는 합성 대역이다.
"""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import gzip
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
from types import SimpleNamespace
import zipfile

import bounded_scope as bs
import bounded_spec_sources as sources
import bounded_ts as ts
from bootstrap_runtime import Refused, file_hash


SPECS = {'RAN1': ('38.214', '38.213'), 'RAN2': ('38.314', '38.306'),
         'RAN3': ('38.460', '38.461'), 'RAN4': ('38.124', '38.104'),
         'RAN5': ('38.523-2', '38.521-1')}


def scope_for(rows):
    wgs = sorted({row[0] for row in rows})
    base = {'wgs': wgs, 'requested': {wg: None for wg in wgs}, 'company_min_tdocs': 10,
            'full': False, 'meetings': {}, 'written': {}}
    return {**base, **bs.selection_from_options(build_mode='bounded',
        documents=[':'.join(map(str, row)) for row in rows], wgs=wgs, requested=base['requested'])}


def stable(document):
    # 실행 시각만 비교 대상에서 뺀다. 원문 경로·엔티티·관계·본문은 모두 비교한다.
    return {key: value for key, value in document.items() if key not in {'parse_date', 'parseDate'}}


def native_kg_snapshot(parsed, wg):
    """DB 대신 native 적재기의 실제 Cypher 인자로 저장 속성과 관계를 기록한다."""
    from common import credentials
    with patch.object(credentials, 'neo4j_password', return_value='synthetic'):
        loader = ts.load_module(ts.formal(wg) / 'phase-3/neo4j/01_load_ts_structure.py', 'native_kg_snapshot_' + wg)
    session = MagicMock()
    session.run.return_value.single.return_value = {'cnt': 1}
    if wg in {'RAN4', 'RAN5'}:
        for name in ('load_sections', 'load_hierarchy', 'load_has_section', 'load_tables',
                     'load_figures', 'load_refs_section', 'load_refs_spec'):
            getattr(loader, name)(session, parsed)
    else:
        documents, _ = ts.structure_documents(parsed, wg)
        for name, filename in (('load_section_nodes', 'sections'), ('load_section_hierarchy', 'sections'),
                              ('load_table_nodes', 'ts_tables'), ('load_figure_nodes', 'ts_figures'),
                              ('load_references', 'sections')):
            getattr(loader, name)(session, documents[filename + '.jsonld']['@graph'])
        if wg != 'RAN1':
            loader.load_references_spec(session, documents['sections.jsonld']['@graph'])
        roots = loader.load_spec_has_section if wg == 'RAN1' else loader.load_spec_extensions
        roots(session, documents['spec_extensions.jsonld']['@graph'])

    rows = {'sections': [], 'tables': [], 'figures': [], 'edges': []}

    def edge(name, source, target):
        record = {'relation': name}
        for prefix, (label, identity, release) in (('source', source), ('target', target)):
            key = {'Section': 'sectionId', 'Spec': 'specNumber', 'TSTable': 'tableId', 'TSFigure': 'figureId'}[label]
            record[prefix + 'Labels'] = [label]
            record[prefix] = {key: identity, **({'specRelease': release} if release is not None else {})}
        if record not in rows['edges']:
            rows['edges'].append(record)

    for call in session.run.call_args_list:
        query, params = call.args[0], call.kwargs
        if 'MERGE (sec:Section' in query:
            for item in params['batch']:
                owner = (item.get('specNumber', params.get('specNumber')), item.get('specRelease', params.get('specRelease')))
                rows['sections'].append({'id': item['sectionId'], 'spec': owner[0], 'number': item['sectionNumber'],
                                        'title': item['sectionTitle'], 'level': item['level'], 'isVoid': item['isVoid']})
                edge('BELONGS_TO_SPEC', ('Section', item['sectionId'], None), ('Spec', *owner))
        elif 'MERGE (tbl:TSTable' in query or 'MERGE (fig:TSFigure' in query:
            table = 'MERGE (tbl:TSTable' in query
            key, prefix, label = ('tables', 'table', 'TSTable') if table else ('figures', 'figure', 'TSFigure')
            for item in params['batch']:
                rows[key].append({'id': item[prefix + 'Id'], 'number': item[prefix + 'Number'],
                                  'caption': item[prefix + 'Caption']})
                if item['sectionId'] is not None:
                    node, section = (label, item[prefix + 'Id'], None), ('Section', item['sectionId'], None)
                    edge('CONTAINS_TABLE' if table else 'CONTAINS_FIGURE', section, node)
                    edge('TABLE_IN_SECTION' if table else 'FIGURE_IN_SECTION', node, section)
        elif '[:PARENT_SECTION]' in query:
            for item in params['batch']:
                child, parent = ('Section', item.get('childId', item.get('cid')), None), ('Section', item.get('parentId', item.get('pid')), None)
                edge('PARENT_SECTION', child, parent)
                edge('HAS_SUB_SECTION', parent, child)
        elif '[:REFERENCES_SECTION]' in query:
            for item in params['batch']:
                source, target = ('Section', item.get('srcId', item.get('src')), None), ('Section', item.get('tgtId', item.get('tgt')), None)
                edge('REFERENCES_SECTION', source, target)
                edge('REFERENCED_BY_SECTION', target, source)
        elif '[:REFERENCES_SPEC]' in query:
            for item in params['batch']:
                edge('REFERENCES_SPEC', ('Section', item.get('srcId', item.get('src')), None),
                     ('Spec', item.get('specNum', item.get('spec')), None))
        elif '[:HAS_SECTION]' in query:
            owner = ('Spec', params.get('specNum', params.get('sn')), params.get('specRel', params.get('rel')))
            for identity in params.get('sectionIds', params.get('ids', [])):
                edge('HAS_SECTION', owner, ('Section', identity, None))
        else:
            raise AssertionError('검증에 반영하지 않은 native TS 적재 쿼리: ' + query)

    def run(query):
        for marker, key in (('MATCH (s:Section)', 'sections'), ('MATCH (t:TSTable)', 'tables'),
                            ('MATCH (f:TSFigure)', 'figures'), ('MATCH (a)-[r:', 'edges')):
            if marker in query:
                return rows[key]
        raise AssertionError(query)
    return ts.read_kg_structure(SimpleNamespace(run=run))


class Fixture:
    def __init__(self, case, wg, releases=(18, 18), *, mixed=False):
        from docx import Document
        from docx.enum.style import WD_STYLE_TYPE
        self.case, self.wg = case, wg
        self.stack = ExitStack()
        case.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-ts-native-diff-')))
        first, peer = SPECS[wg]
        rows = [(wg, 'TS', first, releases[0]), (wg, 'TS', peer, releases[1])]
        if mixed:
            rows.append((wg, 'TR', '38.900', 18))
        self.scope = scope_for(rows)
        self.locations = ts.paths(self.root, self.scope, wg)
        self.calls = []
        mapping = self.root / 'data/inventory/RAN/wg_spec_mapping.json'
        ts.save_json(self.root, mapping, {wg: {kind: sorted(row[2] for row in rows if row[1] == kind)
                                              for kind in {row[1] for row in rows}}})
        archives = {}
        for _, kind, spec, release in rows:
            directory = sources.paths(self.root, self.scope, wg, kind)['source'] / spec / f'Rel-{release}'
            directory.mkdir(parents=True)
            document = directory / (spec.replace('.', '') + '.docx')
            doc = Document()
            for caption_style in ('TH', 'TF'):
                doc.styles.add_style(caption_style, WD_STYLE_TYPE.PARAGRAPH)
            doc.add_paragraph(f'3GPP {kind} {spec} V{release}.0.0')
            doc.add_paragraph('Technical Specification Group Radio Access Network')
            doc.add_paragraph('Synthetic native differential procedure')
            doc.add_paragraph(f'(Release {release})')
            doc.add_heading('1 Scope', 1)
            doc.add_paragraph('This synthetic document defines an explicit interoperable radio procedure.')
            doc.add_heading('2 References', 1)
            other = peer if spec == first else first
            doc.add_paragraph(f'[1] 3GPP TS {other}: Synthetic peer procedure.')
            doc.add_heading('3 Procedures', 1)
            doc.add_paragraph(f'The procedure follows clause 1 and TS {other}. '
                              f'The procedure also follows clause 1 of 3GPP TS {other}.')
            doc.add_heading('3.1 Details', 2)
            doc.add_paragraph('The transmitter applies the configured synthetic radio parameters.')
            doc.add_paragraph('Table 3.1-1: Synthetic procedure values', style='TH')
            table = doc.add_table(rows=2, cols=2)
            table.cell(0, 0).text = 'Parameter'
            table.cell(0, 1).text = 'Value'
            table.cell(1, 0).text = 'Synthetic power'
            table.cell(1, 1).text = 'Apply clause 1.'
            doc.add_paragraph('Figure 3.1-1: Synthetic procedure flow', style='TF')
            if wg == 'RAN4':
                doc.styles.add_style('Heading 2.Head2A.2', WD_STYLE_TYPE.PARAGRAPH)
                doc.add_paragraph('3.2 Extended heading', style='Heading 2.Head2A.2')
                doc.add_paragraph('A native RAN4 heading retains its section number and text.')
            doc.add_heading('4 Void', 1)
            doc.add_paragraph('Void')
            doc.add_paragraph('Annex A (normative): Synthetic annex', style='Heading 8')
            doc.add_paragraph('This annex defines a complete synthetic calibration procedure.')
            doc.save(document)
            archive = directory / (spec.replace('.', '') + '.zip')
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.write(document, document.name)
            archives[(kind, spec)] = archive
        plan = self.root / 'ontology/config/ts_source_context_splits.json.gz'
        plan.parent.mkdir(parents=True)
        plan.write_bytes(gzip.compress(json.dumps({'records': [], 'sourceSections': []}).encode()))
        downloader = ts.load_module(ts.PHASE0 / 'download_ts_releases.py', 'native_diff_downloader')
        for kind in {row[1] for row in rows}:
            for release in sorted({row[3] for row in rows if row[1] == kind}):
                specs = sorted(row[2] for row in rows if row[1] == kind and row[3] == release)
                contract = {'wg': wg, 'doc_type': kind, 'specs': specs, 'min_release': None,
                            'max_release': None, 'releases': [release], 'dry_run': False}
                receipt = downloader.selection_receipt_path(self.root, f'spec-archive-{kind}-{wg}', contract, full=False)
                ts.save_json(self.root, receipt, {'schema': 1, 'kind': 'release-archive', 'wg': wg,
                    'doc_type': kind, 'status': 'complete', 'dry_run': False,
                    'mapping_sha256': file_hash(mapping), 'selected_specs': specs,
                    'selection': {key: contract[key] for key in ('min_release', 'max_release', 'releases')},
                    'specs': [{'spec': spec, 'selected_release_finals': [{'release': f'Rel-{release}',
                        'version': f'{release}.0.0', 'filename': archives[(kind, spec)].name}]} for spec in specs]})
        self.stack.enter_context(patch.object(ts, 'run_cli', side_effect=self.cli))
        self.stack.enter_context(redirect_stdout(io.StringIO()))

    def cli(self, root, relative, *arguments):
        self.calls.append((relative, arguments))
        if relative.name.startswith('validate_'):
            module = ts.load_module(relative, 'native_diff_validator')
            with patch.object(module, 'PROJECT_ROOT', root), patch.object(sys, 'argv', ['validator', *arguments]):
                try:
                    result = module.main()
                except SystemExit as error:
                    self.case.assertEqual(error.code, 0)
                else:
                    self.case.assertIn(result, (None, 0))
        elif relative.name not in {'download_ts_releases.py', 'transform_ts_doc_to_docx.py'}:
            self.case.fail('합성 검증에서 외부 처리를 실행하려 했다: ' + str(relative))

    def body(self):
        ts.download(self.root, self.scope, self.wg)
        ts.transform(self.root, self.scope, self.wg)

    def instances(self):
        self.body()
        ts.references(self.root, self.scope, self.wg)
        ts.parse(self.root, self.scope, self.wg)
        ts.jsonld(self.root, self.scope, self.wg)

    def native_parse(self):
        module = ts.load_module(ts.formal(self.wg) / 'phase-3/ts-parser/parse_ts_docx.py', 'native_full_ts_parser')
        with patch.object(module, 'PROJECT_ROOT', self.root), \
                patch.object(module, 'TS_DIR', self.root / 'data/corpus/tsg/RAN/formal/TS'), \
                patch.object(sys, 'argv', ['native_parser', '--wg', self.wg]):
            module.main()
        return ts.parsed_documents(self.root, self.scope, self.wg)

    def vector_module(self, relative, name):
        module = ts.load_module(relative, name)
        module.PROJECT_ROOT = self.root
        module.SOURCE_DIR = self.locations['source']
        module.OUTPUT_DIR = self.locations['chunks']
        module._encoder_tokens = lambda text: len(text.split())
        return module

    def chunks(self):
        original = ts.load_module
        def load(relative, name):
            if relative.name == '01_parse_ts_sections.py':
                module = original(relative, name)
                module.PROJECT_ROOT, module.SOURCE_DIR = self.root, self.locations['source']
                module.OUTPUT_DIR = self.locations['chunks']
                module._encoder_tokens = lambda text: len(text.split())
                return module
            return original(relative, name)
        import common.chunker as chunker
        with patch.object(chunker, 'count_tokens', side_effect=lambda text, **_: len(text.split())), \
                patch.object(ts, 'load_module', side_effect=load):
            ts.chunks(self.root, self.scope, self.wg)
        return ts.chunk_documents(self.root, self.scope, self.wg)


class NativeDifferentialTests(unittest.TestCase):
    def test_same_source_sha_preserves_all_native_parser_entities_and_relations(self):
        for wg in ts.WGS:
            with self.subTest(wg=wg):
                fixture = Fixture(self, wg)
                fixture.body()
                before = sources.corpus_inventory(fixture.root, fixture.scope, wg, 'TS')
                ts.parse(fixture.root, fixture.scope, wg)
                bounded = [stable(row) for row in ts.parsed_documents(fixture.root, fixture.scope, wg)]
                native = [stable(row) for row in fixture.native_parse()]
                self.assertEqual(native, bounded)
                self.assertEqual(sources.corpus_inventory(fixture.root, fixture.scope, wg, 'TS'), before)
                self.assertTrue(all(row['tables'] and row['figures'] for row in bounded))
                self.assertTrue(all(any(section['references'] for section in row['sections']) for row in bounded))
                self.assertTrue(all(any(section['isVoid'] for section in row['sections']) for row in bounded))
                self.assertTrue(all(any(section['sectionNumber'] == 'A' for section in row['sections']) for row in bounded))
                if wg == 'RAN4':
                    self.assertTrue(all(any(s['sectionNumber'] == '3.2' for s in row['sections']) for row in bounded))

    def test_native_jsonld_and_connected_shacl_match_each_wg_contract(self):
        for wg in ts.WGS:
            with self.subTest(wg=wg):
                fixture = Fixture(self, wg)
                fixture.instances()
                directory = fixture.locations['instances']
                bounded = {path.name: json.loads(path.read_text()) for path in directory.glob('*.jsonld')}
                if wg in {'RAN1', 'RAN2', 'RAN3'}:
                    generator = ts.load_module(ts.formal(wg) / 'phase-3/ts-parser/generate_ts_jsonld.py',
                                               'native_full_ts_jsonld')
                    with patch.object(generator, 'PROJECT_ROOT', fixture.root), \
                            patch.object(sys, 'argv', ['native_jsonld', '--wg', wg]):
                        generator.main()
                    native = {path.name: json.loads(path.read_text()) for path in directory.glob('*.jsonld')}
                    if wg in {'RAN2', 'RAN3'}:
                        # native KG 적재기는 TS-only URI의 Release를 벗겨 hub에 연결한다.
                        # 선택 산출물은 그 실제 hub IRI를 직접 기록하며 나머지는 바이트 값이 같다.
                        for node in native['sections.jsonld']['@graph']:
                            if 'referencesSpec' in node:
                                node['referencesSpec'] = [uri.rsplit('/Rel-', 1)[0] for uri in node['referencesSpec']]
                    self.assertEqual(bounded, native)
                    for name, document in bounded.items():
                        ts.save_json(fixture.root, directory / name, document)
                else:
                    phase3 = ts.sg.axis.tree_path('ontology_instances', wg=wg, phase=3, root=fixture.root)
                    self.assertFalse(phase3.exists())
                    self.assertIn('shacl-projection', directory.parts)
                for name in ('tdoc-ontology.ttl', 'tdoc-ontology-shapes.ttl'):
                    target = fixture.root / 'ontology/schema' / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ts.ROOT / 'ontology/schema' / name, target)
                self.assertTrue(ts.shacl(fixture.root, fixture.scope, wg)['passed'])

    def test_native_chunk_text_ids_sources_and_wg_payload_fields_are_preserved(self):
        for wg in ts.WGS:
            with self.subTest(wg=wg):
                fixture = Fixture(self, wg)
                fixture.instances()
                bounded = fixture.chunks()
                parser = fixture.vector_module(ts.formal(wg) / 'phase-7/ts-parser/01_parse_ts_sections.py',
                                               'native_full_ts_chunks')
                parser.TS_SPECS = list(SPECS[wg])
                import common.chunker as chunker
                with patch.object(chunker, 'count_tokens', side_effect=lambda text, **_: len(text.split())):
                    parser.main()
                native = ts.chunk_documents(fixture.root, fixture.scope, wg)
                self.assertEqual([stable(row) for row in native], [stable(row) for row in bounded])
                loader = ts.load_module(ts.formal(wg) / 'phase-7/qdrant/01_load_qdrant.py',
                                        'native_ts_payload_' + wg)
                chunks = [chunk for row in bounded for chunk in row['chunks']]
                encoder = SimpleNamespace(embed_texts=lambda texts: [
                    [1.0 if column == index else 0.0 for column in range(1024)]
                    for index in range(len(texts))])
                with patch.object(loader, 'count_tokens', side_effect=lambda text: len(text.split())):
                    points, failed = loader.process_batch(encoder, [row['text'] for row in chunks], chunks)
                self.assertEqual(failed, 0)
                self.assertEqual([point.payload['text'] for point in points], [row['text'] for row in chunks])
                self.assertEqual([point.id for point in points], [loader.generate_point_id(row['chunkId']) for row in chunks])
                self.assertTrue(all(point.payload['specNumber'] == row['specNumber']
                                    for point, row in zip(points, chunks)))
                if wg == 'RAN5':
                    self.assertTrue(any(point.payload['isAnnex'] for point in points))
                    self.assertTrue(any(point.payload['hasTables'] for point in points))
                    self.assertTrue(any(point.payload['hasFigures'] for point in points))
                self.assertTrue(all('sourceFiles' not in point.payload and 'specVersion' not in point.payload for point in points))
                versions = {row['spec']: row['version'] for row in ts.body_manifest(fixture.root, fixture.scope, wg)['pairs']}
                client = SimpleNamespace(count=lambda *a, **kw: SimpleNamespace(count=len(points)),
                    get_collection=lambda *_: SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
                        vectors=SimpleNamespace(size=1024, distance='Cosine')))),
                    scroll=lambda *a, **kw: (points, None))
                ts.verify_vector_inventory(client, wg.lower() + '_ts_sections', bounded, versions, loader.generate_point_id, provenance=False)
                original = deepcopy(points[0].payload)
                for key in ('parentSectionId', 'sourceContext', 'chunkType', 'isAnnex', 'hasTables', 'hasFigures'):
                    with self.subTest(wg=wg, stale_payload=key):
                        points[0].payload = {**original, key: 'stale value'}
                        with self.assertRaisesRegex(Refused, '청크의 결속'):
                            ts.verify_vector_inventory(client, wg.lower() + '_ts_sections', bounded, versions, loader.generate_point_id, provenance=False)
                points[0].payload = {key: value for key, value in original.items() if key != 'parentSectionId'}
                with self.assertRaisesRegex(Refused, '청크의 결속'):
                    ts.verify_vector_inventory(client, wg.lower() + '_ts_sections', bounded, versions, loader.generate_point_id, provenance=False)
                points[0].payload = original
                for key in ('sourceContext', 'chunkType'):
                    with self.subTest(wg=wg, missing_optional=key):
                        chunks[0][key] = 'verified current value'
                        points[0].payload[key] = chunks[0][key]
                        ts.verify_vector_inventory(client, wg.lower() + '_ts_sections', bounded, versions, loader.generate_point_id, provenance=False)
                        del points[0].payload[key]
                        with self.assertRaisesRegex(Refused, '청크의 결속'):
                            ts.verify_vector_inventory(client, wg.lower() + '_ts_sections', bounded, versions, loader.generate_point_id, provenance=False)
                        del chunks[0][key]

    def test_actual_kg_structure_matches_native_loads_and_rejects_every_node_and_edge_mutation(self):
        for wg in ts.WGS:
            with self.subTest(wg=wg):
                fixture = Fixture(self, wg)
                fixture.instances()
                parsed = ts.parsed_documents(fixture.root, fixture.scope, wg)
                if wg in {'RAN4', 'RAN5'}:
                    parsed[0]['sections'][3]['parentSectionId'] = None
                    parsed[0]['sections'][3]['level'] = 2
                actual = native_kg_snapshot(parsed, wg)
                self.assertEqual(ts.verify_kg_structure(parsed, wg, actual)['kg_sections'], len(actual['sections']))
                nullable = deepcopy(parsed)
                for document in nullable:
                    document['tables'][0]['tableCaption'] = ''
                    document['tables'][0]['sectionId'] = None
                    document['figures'][0].pop('figureCaption', None)
                    document['figures'][0]['sectionId'] = None
                ts.verify_kg_structure(nullable, wg, native_kg_snapshot(nullable, wg))
                for index, replacement in ((4, float(actual['sections'][0][4])),
                                           (5, int(actual['sections'][0][5]))):
                    changed = deepcopy(actual)
                    item = list(changed['sections'][0])
                    item[index] = replacement
                    changed['sections'][0] = tuple(item)
                    with self.assertRaisesRegex(Refused, '실제 KG'):
                        ts.verify_kg_structure(parsed, wg, changed)
                for key in ('sections', 'tables', 'figures'):
                    for index in range(len(actual[key][0])):
                        with self.subTest(wg=wg, node_kind=key, property_index=index):
                            changed = deepcopy(actual)
                            item = list(changed[key][0])
                            item[index] = 'different stored value'
                            changed[key][0] = tuple(item)
                            with self.assertRaisesRegex(Refused, '실제 KG'):
                                ts.verify_kg_structure(parsed, wg, changed)
                    for replacement in (actual[key][1:], actual[key] + [actual[key][0]]):
                        with self.subTest(wg=wg, missing_or_duplicate=key):
                            with self.assertRaisesRegex(Refused, '실제 KG'):
                                ts.verify_kg_structure(parsed, wg, {**actual, key: replacement})
                for relation in {edge[0] for edge in actual['edges']}:
                    identity = next(index for index, edge in enumerate(actual['edges']) if edge[0] == relation)
                    for alteration in ('missing', 'duplicate', 'reverse', 'wrong_release'):
                        with self.subTest(wg=wg, relation=relation, alteration=alteration):
                            changed = deepcopy(actual)
                            edge = changed['edges'][identity]
                            if alteration == 'missing':
                                del changed['edges'][identity]
                            elif alteration == 'duplicate':
                                changed['edges'].append(edge)
                            elif alteration == 'reverse':
                                changed['edges'][identity] = (edge[0], *edge[4:], *edge[1:4])
                            elif edge[4] == 'Spec':
                                changed['edges'][identity] = (*edge[:6], 'Rel-99')
                            else:
                                changed['edges'][identity] = (*edge[:5], edge[5].replace('Rel-18', 'Rel-99'), edge[6])
                            with self.assertRaisesRegex(Refused, '실제 KG'):
                                ts.verify_kg_structure(parsed, wg, changed)

    def test_ran4_and_ran5_actual_native_loads_match_without_loading_projection(self):
        from common import credentials
        for wg in ('RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                fixture = Fixture(self, wg)
                fixture.instances()
                bounded = ts.parsed_documents(fixture.root, fixture.scope, wg)
                native = fixture.native_parse()
                with patch.object(credentials, 'neo4j_password', return_value='synthetic'):
                    loader = ts.load_module(ts.formal(wg) / 'phase-3/neo4j/01_load_ts_structure.py',
                                            'native_ts_kg_' + wg)
                functions = ('load_release_spec_nodes', 'load_sections', 'load_hierarchy', 'load_has_section',
                             'load_tables', 'load_figures', 'load_refs_section', 'load_refs_spec')
                def capture(parsed):
                    session = MagicMock()
                    session.run.return_value.single.return_value = {'cnt': 1, 'linked': 1, 'sir': 1}
                    for name in functions:
                        getattr(loader, name)(session, parsed)
                    return session.run.call_args_list
                actual = capture(bounded)
                self.assertEqual(actual, capture(native))
                self.assertTrue(any('sp.specRelease IS NULL' in call.args[0] for call in actual))
                projection, _ = ts.structure_documents(bounded, wg)
                nodes = {node['sectionId']: node for node in projection['sections.jsonld']['@graph']}
                for call in actual:
                    query, params = call.args[0], call.kwargs
                    if 'MERGE (sec:Section' in query:
                        for section in params['batch']:
                            node = nodes[section['sectionId']]
                            self.assertEqual({key: node[key] for key in section}, section)
                            self.assertIn(params['specRelease'], node['belongsToSpec'])
                    elif '[:REFERENCES_SPEC]' in query:
                        for relation in params['batch']:
                            self.assertIn('tdoc:spec/' + relation['spec'].replace('.', '_'),
                                          nodes[relation['src']]['referencesSpec'])
                    elif '[:REFERENCES_SECTION]' in query:
                        for relation in params['batch']:
                            self.assertIn('tdoc:section/' + relation['tgt'], nodes[relation['src']]['referencesSection'])
                orphan = deepcopy(bounded)
                orphan[0]['sections'][3]['parentSectionId'] = None
                orphan[0]['sections'][3]['level'] = 2
                session = MagicMock()
                session.run.return_value.single.return_value = {'cnt': 1}
                loader.load_has_section(session, orphan)
                root_projection, generator = ts.structure_documents(orphan, wg)
                extension_nodes = {node['@id']: node for node in root_projection['spec_extensions.jsonld']['@graph']}
                for call in session.run.call_args_list:
                    owner = generator.spec_uri(call.kwargs['sn'], call.kwargs['rel'])
                    self.assertEqual(extension_nodes[owner]['hasSection'],
                                     [generator.section_uri(identity) for identity in call.kwargs['ids']])
                from neo4j import GraphDatabase
                with patch.object(ts, 'run_cli') as cli, patch.object(credentials, 'neo4j_auth', return_value=('neo4j', 'synthetic')), \
                        patch.object(GraphDatabase, 'driver', return_value=MagicMock()):
                    ts.load(fixture.root, fixture.scope, wg)
                cli.assert_called_once_with(fixture.root, ts.formal(wg) / 'phase-3/neo4j/01_load_ts_structure.py')


class MaterialBoundaryTests(unittest.TestCase):
    def test_sibling_imports_remain_bound_to_their_native_directory_across_wgs(self):
        with tempfile.TemporaryDirectory(prefix='spectra-native-imports-') as directory:
            root = Path(directory)
            for wg in ('RAN1', 'RAN3'):
                folder = root / wg
                folder.mkdir()
                (folder / 'spectra_fixture_binding.py').write_text('marker = ' + repr(wg) + '\n')
                (folder / 'producer.py').write_text(
                    'from spectra_fixture_binding import marker\n'
                    'def delayed():\n'
                    '    from spectra_fixture_binding import marker\n'
                    '    return marker\n')
            foreign = SimpleNamespace(marker='other', __file__=str(root / 'other/binding.py'))
            with patch.object(sources, 'ROOT', root), \
                    patch.dict(sys.modules, {'spectra_fixture_binding': foreign}):
                first = sources.load_module(Path('RAN1/producer.py'), 'synthetic_wg1_producer')
                second = sources.load_module(Path('RAN3/producer.py'), 'synthetic_wg3_producer')
                self.assertEqual((first.marker, second.marker), ('RAN1', 'RAN3'))
                self.assertEqual((first.delayed(), second.delayed()), ('RAN1', 'RAN3'))
                self.assertIs(sys.modules['spectra_fixture_binding'], foreign)

    def test_selected_historical_release_uses_native_default_layer_and_explicit_release_filter(self):
        for wg in ts.WGS:
            with self.subTest(wg=wg):
                module = ts.load_module(ts.formal(wg) / 'phase-7/validation/01_validate_search.py',
                                        'native_ts_release_search_' + wg)
                client = module.SearchClient.__new__(module.SearchClient)
                client.config = module.Config(use_rerank=False)
                client.embed_query = lambda query: [0.0, 1.0]
                document = {'specNumber': SPECS[wg][0], 'release': 'Rel-17', 'sourceFiles': ['verified/body.docx'],
                    'chunks': [{'chunkId': SPECS[wg][0] + '-1-001'}]}
                payload = {'chunkId': document['chunks'][0]['chunkId'], 'specNumber': document['specNumber'],
                           'sectionId': document['specNumber'] + '-1', 'sectionTitle': 'Scope',
                           'text': 'The transmitter applies the configured radio parameters.'}
                payload.update(ts.release_payload(document, '17.0.0'))
                client.qdrant = MagicMock()
                client.qdrant.query_points.return_value = SimpleNamespace(points=[SimpleNamespace(payload=payload, score=0.9)])
                hits = client.search('configured radio parameters', top_k=1, spec_filter=document['specNumber'])
                self.assertEqual(hits[0]['chunkId'], payload['chunkId'])
                default_filter = client.qdrant.query_points.call_args.kwargs['query_filter']
                self.assertTrue(any(condition.key == 'releaseAware' and condition.match.value is True
                                    for condition in default_filter.must_not))
                self.assertFalse(payload['releaseAware'])
                result = ts.release_search(client, wg.lower() + '_ts_sections', document, 'radio parameters')
                self.assertEqual(result[0].payload['release'], 'Rel-17')
                selected_filter = client.qdrant.query_points.call_args.kwargs['query_filter']
                self.assertEqual({condition.key: condition.match.value for condition in selected_filter.must},
                                 {'specNumber': document['specNumber'], 'specReleases': 'Rel-17'})
                payload['release'] = 'Rel-18'
                with self.assertRaisesRegex(Refused, 'Release 검색'):
                    ts.release_search(client, wg.lower() + '_ts_sections', document, 'radio parameters')

    def test_release_groups_and_mixed_reference_files_keep_independent_sha(self):
        fixture = Fixture(self, 'RAN2', releases=(18, 17), mixed=True)
        fixture.body()
        calls = [args for relative, args in fixture.calls if relative.name == 'download_ts_releases.py']
        self.assertEqual(calls, [('--wg', 'RAN2', '--doc-type', 'TS', '--specs', SPECS['RAN2'][1], '--releases', '17'),
                                 ('--wg', 'RAN2', '--doc-type', 'TS', '--specs', SPECS['RAN2'][0], '--releases', '18')])
        ts.references(fixture.root, fixture.scope, 'RAN2')
        manifest = ts.source_manifest(fixture.root, fixture.scope, 'RAN2')
        self.assertEqual(len(manifest['download_receipts']), 2)
        self.assertEqual(len(set(manifest['download_receipts'])), 2)
        reference_hashes = {path: file_hash(path) for path in fixture.locations['references'].glob('*.jsonld')}
        sources.download(fixture.root, fixture.scope, 'RAN2', 'TR', runner=fixture.cli)
        sources.transform(fixture.root, fixture.scope, 'RAN2', 'TR', runner=fixture.cli)
        sources.references(fixture.root, fixture.scope, 'RAN2', 'TR')
        self.assertEqual(reference_hashes, {path: file_hash(path) for path in reference_hashes})
        ts.reference_documents(fixture.root, fixture.scope, 'RAN2')
        for name in manifest['download_receipts']:
            self.assertEqual(manifest['files'][name], file_hash(fixture.root / name))
        changed = fixture.root / manifest['download_receipts'][0]
        changed.write_text('{}')
        with self.assertRaises(Refused):
            ts.source_manifest(fixture.root, fixture.scope, 'RAN2')

    def test_mixed_release_ts_only_references_survive_source_jsonld_and_native_kg_hubs(self):
        for wg in ('RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                fixture = Fixture(self, wg, releases=(18, 17))
                fixture.instances()
                parsed = ts.parsed_documents(fixture.root, fixture.scope, wg)
                ids = {section['sectionId'] for row in parsed for section in row['sections']}
                for row in parsed:
                    for section in row['sections']:
                        self.assertTrue(all(target in ids and '-' + row['release'] + '-' in target
                                            for target in section['references']))
                spec_targets = {target for row in parsed for section in row['sections']
                                for target in section['referencesSpec']}
                self.assertEqual(spec_targets, set(SPECS[wg]))
                sections = json.loads((fixture.locations['instances'] / 'sections.jsonld').read_text())['@graph']
                actual_hubs = {node['@id'] for node in json.loads(
                    (fixture.locations['references'] / 'specs.jsonld').read_text())['@graph']}
                expected_refs = {(section['sectionId'], 'tdoc:spec/' + target.replace('.', '_'))
                                 for row in parsed for section in row['sections'] for target in section['referencesSpec']}
                jsonld_refs = {(section['sectionId'], target) for section in sections
                               for target in section.get('referencesSpec', [])}
                self.assertEqual(expected_refs, jsonld_refs)
                self.assertTrue(all(target in actual_hubs for _, target in jsonld_refs))
                extensions = json.loads((fixture.locations['instances'] / 'spec_extensions.jsonld').read_text())['@graph']
                self.assertEqual({(node['specNumber'], node['specRelease']) for node in extensions},
                                 {(row['spec_number'], row['release']) for row in parsed})
                actual = native_kg_snapshot(parsed, wg)
                ts.verify_kg_structure(parsed, wg, actual)
                loaded_refs = {(edge[2], 'tdoc:spec/' + edge[5].replace('.', '_'))
                               for edge in actual['edges'] if edge[0] == 'REFERENCES_SPEC'}
                self.assertEqual(loaded_refs, jsonld_refs)
                self.assertTrue(all(edge[6] is None for edge in actual['edges'] if edge[0] == 'REFERENCES_SPEC'))
                if wg in {'RAN2', 'RAN3'}:
                    validators = [args for relative, args in fixture.calls if relative.name == 'validate_ts_jsonld.py']
                    self.assertEqual(validators, [('--wg', wg, '--reference-hubs',
                                                   str(fixture.locations['references'] / 'specs.jsonld'))])
                    for name in ('tdoc-ontology.ttl', 'tdoc-ontology-shapes.ttl'):
                        target = fixture.root / 'ontology/schema' / name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(ts.ROOT / 'ontology/schema' / name, target)
                    self.assertTrue(ts.shacl(fixture.root, fixture.scope, wg)['passed'])

    def test_vector_provenance_preserves_native_payload_and_rejects_wrong_ids_or_release(self):
        document = {'specNumber': '38.460', 'release': 'Rel-17', 'sourceFiles': ['verified/body.docx'],
                    'chunks': [{'chunkId': '38.460-1-001', 'sectionId': '38.460-1', 'specNumber': '38.460',
                        'sectionNumber': '1', 'sectionTitle': 'Scope', 'level': 1, 'chunkIndex': 1,
                        'totalChunks': 1, 'text': 'This procedure configures the radio transmitter.'}]}
        native = {**deepcopy(document['chunks'][0]), 'parentSectionId': ''}
        point = SimpleNamespace(id=7, payload=deepcopy(native), vector=[1.0] + [0.0] * 1023)
        collection = 'ran3_ts_sections'
        client = SimpleNamespace(count=lambda *args, **kwargs: SimpleNamespace(count=1),
                                 get_collection=lambda *_: SimpleNamespace(config=SimpleNamespace(
                                     params=SimpleNamespace(vectors=SimpleNamespace(size=1024, distance='Cosine')))),
                                 scroll=lambda *args, **kwargs: ([point], None))
        versions = {'38.460': '17.0.0'}
        ts.verify_vector_inventory(client, collection, [document], versions, lambda identity: 7, provenance=False)
        extra = ts.release_payload(document, versions['38.460'])
        point.payload.update(extra)
        self.assertEqual({key: point.payload[key] for key in native}, native)
        self.assertNotIn('isLatest', extra)
        self.assertFalse(extra['releaseAware'])
        ts.verify_vector_inventory(client, collection, [document], versions, lambda identity: 7)
        point.payload['specReleases'] = ['Rel-18']
        with self.assertRaisesRegex(Refused, 'Release'):
            ts.verify_vector_inventory(client, collection, [document], versions, lambda identity: 7)
        point.payload.update(extra)
        point.id = 8
        with self.assertRaisesRegex(Refused, '포인트 ID'):
            ts.verify_vector_inventory(client, collection, [document], versions, lambda identity: 7)


if __name__ == '__main__':
    unittest.main()
