#!/usr/bin/env python3
"""원문 계층 lexical 회수의 신원·판본·본문 반례. 서비스와 모델은 호출하지 않는다."""
import ast
import copy
import importlib.util
import io
import json
import itertools
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from urllib.error import HTTPError
from unittest.mock import patch
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = next(p for p in HERE.parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common/common'))
spec = importlib.util.spec_from_file_location('section_ancestry', HERE / 'section_ancestry.py')
a = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = a
spec.loader.exec_module(a)


class AncestryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.spec, self.wg, self.release = '38.211', 'RAN1', 'Rel-19'
        self.parent = {'sectionId': '38.211-Rel-19-6.3.1', 'sectionNumber': '6.3.1',
            'sectionTitle': 'Physical uplink shared channel', 'level': 3,
            'parentSectionId': '38.211-Rel-19-6.3',
            'childSectionIds': ['38.211-Rel-19-6.3.1.2', '38.211-Rel-19-6.3.1.5']}
        self.children = [{'sectionId': '38.211-Rel-19-' + n, 'sectionNumber': n,
            'sectionTitle': title, 'level': 4, 'parentSectionId': self.parent['sectionId'],
            'childSectionIds': []} for n, title in [('6.3.1.2', 'Modulation'), ('6.3.1.5', 'Precoding')]]
        self.source = self.root / 'data/corpus/tsg/RAN/formal/TS/RAN1/source/38.211/Rel-19/38211-j50.docx'
        self.source.parent.mkdir(parents=True)
        lines = ['3GPP TS 38.211 V19.5.0', '(Release 19)', 'PUSCH\tPhysical Uplink Shared Channel']
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        for line in lines:
            xml += '<w:p>' + ''.join('<w:r><w:t>' + t + '</w:t></w:r>' + ('<w:r><w:tab/></w:r>' if i == 0 and '\t' in line else '') for i, t in enumerate(line.split('\t'))) + '</w:p>'
        xml += '</w:body></w:document>'
        with zipfile.ZipFile(self.source, 'w') as z:
            z.writestr('word/document.xml', xml)
        self.archive = self.source.with_suffix('.zip')
        with zipfile.ZipFile(self.archive, 'w') as z:
            z.write(self.source, self.source.name)
        self.pin = self.root / 'scripts/common/bootstrap/config/input.json'
        self.write(self.pin, {'inputs': [{'wg': self.wg, 'spec': self.spec, 'release': self.release,
            'version': '19.5.0', 'url': 'https://www.3gpp.org/ftp/Specs/archive/38_series/38.211/38211-j50.zip',
            'docx_member': self.source.name, 'sha256': a.sha(self.archive), 'bytes': self.archive.stat().st_size}]})
        self.p3 = {'spec_number': self.spec, 'release': self.release, 'specVersion': '19.5.0',
                   'parts': [self.source.name], 'sections': [self.parent, *self.children]}
        self.p3path = self.root / 'ontology/output/tsg/RAN/formal/parsed_ts/RAN1/ts_38.211_Rel-19.json'
        self.chunks = []
        for child, texts in zip(self.children, [['modulated symbols'], ['first ', 'second']]):
            for i, text in enumerate(texts, 1):
                self.chunks.append({'chunkId': f"38.211-{child['sectionNumber']}-{i:03d}",
                    'sectionId': f"38.211-{child['sectionNumber']}", 'specNumber': self.spec,
                    'sectionNumber': child['sectionNumber'], 'sectionTitle': child['sectionTitle'],
                    'level': 4, 'parentSectionId': '38.211-6.3.1', 'chunkIndex': i,
                    'totalChunks': len(texts), 'text': text, 'tokenCount': len(text) // 4})
        self.p7 = {'specNumber': self.spec, 'release': self.release,
                   'sourceFiles': [str(self.source.relative_to(self.root))], 'chunks': self.chunks}
        self.p7path = self.root / 'vectordb/parsed/ts/RAN1/38.211/chunks.json'
        self.write(self.p3path, self.p3)
        self.write(self.p7path, self.p7)
        self.raw3 = copy.deepcopy({s['sectionId']: s for s in self.p3['sections']})
        self.raw7 = {c['sectionNumber']: {'title': c['sectionTitle'], 'parent': '38.211-6.3.1', 'level': c['level'],
                'text': '\n'.join(x['text'] for x in self.chunks if x['sectionNumber'] == c['sectionNumber'])} for c in self.children}
        self.points = [{'id': i, 'payload': copy.deepcopy(c)} for i, c in enumerate(self.chunks)]
        self.step0 = {'feature_keyword': 'PUSCH', 'probe_vocabulary': {'abbreviation': ['PUSCH'],
                      'anchor': ['Physical uplink shared channel', 'Mapping to physical resources']}}

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def call(self, **kwargs):
        return a.validate(self.root, self.wg, self.spec, 'ran1_ts_sections', self.step0,
            graph=kwargs.pop('graph', lambda *args: {'database_id': 'fresh', 'verified': True}),
            scroll=kwargs.pop('scroll', lambda *args: copy.deepcopy(self.points)),
            replay_source=lambda *args: (self.raw3, self.raw7), **kwargs)

    def test_actual_children_and_complete_split_bodies_have_no_semantic_score(self):
        result = self.call()
        self.assertEqual(len(result['hits']), 3)
        self.assertEqual(result['top'], 3)
        self.assertEqual(result['structural_provenance']['queried_section_count'], 2)
        self.assertTrue(all(h['score'] is None and h['disposition'] == 'used' for h in result['hits']))
        self.assertEqual(result['structural_provenance']['definition']['abbreviation'], 'PUSCH')

    def test_arbitrary_anchor_without_feature_definition_never_identifies_parent(self):
        self.step0['probe_vocabulary']['abbreviation'] = ['PDSCH']
        self.assertIsNone(self.call())

    def test_title_substring_is_not_an_exact_feature_name(self):
        self.parent['sectionTitle'] += ' extension'
        self.write(self.p3path, self.p3)
        self.assertIsNone(self.call())

    def test_sibling_and_numeric_prefix_are_not_direct_children(self):
        self.children[0]['sectionNumber'] = '6.3.10.2'
        self.write(self.p3path, self.p3)
        with self.assertRaisesRegex(a.UnboundSource, '직접 자식'):
            self.call()

    def test_source_edition_disagreement_is_rejected(self):
        self.p3['specVersion'] = '19.4.0'
        self.write(self.p3path, self.p3)
        with self.assertRaisesRegex(a.UnboundSource, '판본'):
            self.call()

    def test_multiple_sources_are_rejected(self):
        self.p7['sourceFiles'].append(self.p7['sourceFiles'][0])
        self.write(self.p7path, self.p7)
        with self.assertRaisesRegex(a.UnboundSource, '복수 원문'):
            self.call()

    def test_unattested_origin_is_rejected(self):
        self.pin.unlink()
        with self.assertRaises(a.UnboundSource):
            self.call()

    def test_official_full_build_directory_receipts_bind_the_same_archive(self):
        self.pin.unlink()
        corpus = self.source.parents[2]
        metadata = corpus / 'metadata/release_download_metadata.csv'
        metadata.parent.mkdir(parents=True)
        metadata.write_text('spec,release,version,filename,status\n38.211,Rel-19,19.5.0,38211-j50.zip,Downloaded\n')
        row = {'spec': self.spec, 'availability': 'available', 'download_urls': {
            self.archive.name: 'https://www.3gpp.org/ftp/Specs/archive/38_series/38.211/' + self.archive.name}}
        for key in ('parent_listing', 'directory_listing'):
            raw = self.root / ('logs/' + key + '.html')
            raw.parent.mkdir(exist_ok=True)
            raw.write_text('<html>official listing</html>')
            row[key] = {'http_status': 200, 'raw_html': str(raw.relative_to(self.root)),
                        'sha256': a.sha(raw), 'size_bytes': raw.stat().st_size}
        self.write(self.root / 'logs/common/bootstrap/inputs/spec-archive-TS-RAN1.json',
                   {'status': 'complete', 'wg': self.wg, 'doc_type': 'TS', 'specs': [row]})
        response = io.BytesIO(self.archive.read_bytes())
        response.status, response.url = 200, row['download_urls'][self.archive.name]
        with patch.object(a, 'urlopen', return_value=response):
            result = self.call()
        self.assertEqual(result['structural_provenance']['origin']['kind'], 'official_listing_and_current_archive')
        official_bytes = self.archive.read_bytes()
        with self.archive.open('ab') as stream:
            stream.write(b'local bytes outside official ZIP')
        response = io.BytesIO(official_bytes)
        response.status, response.url = 200, row['download_urls'][self.archive.name]
        with patch.object(a, 'urlopen', return_value=response), self.assertRaisesRegex(a.UnboundSource, '원바이트'):
            self.call()
        (self.root / 'logs/directory_listing.html').write_text('changed')
        with self.assertRaisesRegex(a.UnboundSource, '원바이트'):
            self.call()

    def test_live_graph_rejects_foreign_parents_duplicate_edges_and_parent_edition(self):
        rows = [{'title': self.parent['sectionTitle'], 'child': c['sectionId'],
            'child_title': c['sectionTitle'], 'spec': self.spec, 'release': self.release,
            'version': '19.5.0', 'parent_spec': self.spec, 'parent_release': self.release,
            'parent_version': '19.5.0', 'forward': 1, 'backward': 1, 'specs': 1,
            'parents': [self.parent['sectionId']], 'parent_nodes': 1, 'incoming': 1,
            'incoming_parents': 1, 'spec_edges': 1, 'parent_spec_edges': 1} for c in self.children]
        active = copy.deepcopy(rows)
        parent_count = 1
        class Result(list):
            def single(self):
                return self[0] if self else {'id': 'fresh'}
        class Session:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def run(self, query, **kwargs):
                return Result([{'n': parent_count}] if 'count(p)' in query else active if kwargs else [])
        driver = SimpleNamespace(session=lambda **k: Session(), close=lambda: None)
        neo4j = ModuleType('neo4j')
        neo4j.GraphDatabase = SimpleNamespace(driver=lambda *a, **k: driver)
        neo4j.READ_ACCESS = 'READ'
        common = ModuleType('planning_common')
        common.bolt_uri = lambda wg: 'bolt://unused'
        common.NEO4J_AUTH = ('fixture', 'fixture')
        with patch.dict(sys.modules, neo4j=neo4j, planning_common=common):
            self.assertEqual(a.live_graph(self.wg, self.parent, self.children, self.spec,
                                         self.release, '19.5.0')['rows'], rows)
            for key, value in [('parents', ['foreign']), ('parent_nodes', 2),
                               ('incoming', 2), ('spec_edges', 2), ('parent_version', '19.4.0')]:
                with self.subTest(key=key):
                    active[0][key] = value
                    with self.assertRaisesRegex(a.UnboundSource, '현재 KG'):
                        a.live_graph(self.wg, self.parent, self.children, self.spec, self.release, '19.5.0')
                    active[:] = copy.deepcopy(rows)
            parent_count = 2
            with self.assertRaisesRegex(a.UnboundSource, '부모 노드'):
                a.live_graph(self.wg, self.parent, self.children, self.spec, self.release, '19.5.0')

    def test_original_parser_structure_must_match_stored_p3(self):
        self.raw3[self.children[0]['sectionId']]['sectionTitle'] = 'different'
        with self.assertRaisesRegex(a.UnboundSource, '재해석'):
            self.call()

    def test_stored_body_cannot_be_promoted_when_absent_from_original_source(self):
        self.chunks[0]['text'] = 'forged material'
        self.write(self.p7path, self.p7)
        with self.assertRaisesRegex(a.UnboundSource, 'span'):
            self.call()

    def test_duplicate_point_even_with_identical_payload_is_rejected(self):
        self.points.append(copy.deepcopy(self.points[0]))
        self.points[-1]['id'] = 999
        with self.assertRaisesRegex(a.UnboundSource, '복수점'):
            self.call()

    def test_payload_type_and_body_drift_are_rejected(self):
        for key, value in [('chunkIndex', True), ('text', 'different'), ('specNumber', '38.212')]:
            with self.subTest(key=key):
                before = copy.deepcopy(self.points)
                self.points[0]['payload'][key] = value
                with self.assertRaises(a.UnboundSource):
                    self.call()
                self.points = before

    def test_missing_split_or_hole_is_rejected(self):
        self.chunks.pop()
        self.write(self.p7path, self.p7)
        with self.assertRaisesRegex(a.UnboundSource, '청크'):
            self.call()

    def test_negative_token_count_is_rejected_even_when_current_point_matches(self):
        self.chunks[0]['tokenCount'] = -1
        self.points[0]['payload']['tokenCount'] = -1
        self.write(self.p7path, self.p7)
        with self.assertRaisesRegex(a.UnboundSource, 'tokenCount'):
            self.call()

    def test_repeated_overlap_is_resolved_without_losing_complete_coverage(self):
        for source, bodies in [('aaaaaa', ['aaaa', 'aaaa']),
                               ('abababXYZ', ['ab', 'abab', 'ba', 'bXYZ'])]:
            with self.subTest(source=source):
                chunks = [{'chunkIndex': i, 'totalChunks': len(bodies), 'level': 1,
                           'tokenCount': 1, 'text': body} for i, body in enumerate(bodies, 1)]
                a.check_chunks(chunks, source)

    def test_span_coverage_matches_exhaustive_small_source_assignments(self):
        bodies = [''.join(chars) for size in (1, 2)
                  for chars in itertools.product('ab', repeat=size)]
        for size in range(1, 5):
            for chars in itertools.product('ab', repeat=size):
                source = ''.join(chars)
                for count in (2, 3):
                    for parts in itertools.product(bodies, repeat=count):
                        positions = [[p for p in range(len(source)) if source.startswith(body, p)]
                                     for body in parts]
                        expected = any(starts[0] == 0
                            and starts[-1] + len(parts[-1]) == len(source)
                            and all(start <= old + len(parts[i - 1]) <= start + len(parts[i])
                                    for i, (old, start) in enumerate(zip(starts, starts[1:]), 1))
                            for starts in itertools.product(*positions))
                        chunks = [{'chunkIndex': i, 'totalChunks': count, 'level': 1,
                                   'tokenCount': 1, 'text': body} for i, body in enumerate(parts, 1)]
                        try:
                            a.check_chunks(chunks, source)
                        except a.UnboundSource:
                            accepted = False
                        else:
                            accepted = True
                        self.assertEqual(accepted, expected, (source, parts))

    def test_overlapping_search_matches_bounded_brute_force(self):
        bodies = [''.join(chars) for size in range(1, 4)
                  for chars in itertools.product('ab', repeat=size)]
        for size in range(5):
            for chars in itertools.product('ab', repeat=size):
                source = ''.join(chars)
                for body in bodies:
                    for start in range(size + 1):
                        for stop in range(start, size + 3):
                            expected = [p for p in range(start, min(stop, size))
                                        if p + len(body) <= min(stop, size)
                                        and source.startswith(body, p)]
                            self.assertEqual(list(a._overlapping_starts(source, body, start, stop)),
                                             expected, (source, body, start, stop))

    def test_whole_body_child_missing_is_not_a_void_or_container(self):
        self.p7['chunks'] = [c for c in self.chunks if c['sectionNumber'] != '6.3.1.2']
        self.write(self.p7path, self.p7)
        with self.assertRaisesRegex(a.UnboundSource, '전량 누락'):
            self.call()

    def test_only_original_void_and_container_exclusions_can_skip_children(self):
        self.p7['chunks'] = [c for c in self.chunks if c['sectionNumber'] != '6.3.1.2']
        self.write(self.p7path, self.p7)
        points = [p for p in self.points if p['payload']['sectionNumber'] != '6.3.1.2']
        for reason in ('void', 'container'):
            self.raw7['6.3.1.2']['excluded'] = reason
            result = self.call(scroll=lambda *args: copy.deepcopy(points))
            self.assertEqual(result['structural_provenance']['excluded_children'],
                             [{'sectionNumber': '6.3.1.2', 'reason': reason}])

    def test_change_during_read_is_rejected(self):
        count = 0
        def scroll(*args):
            nonlocal count
            count += 1
            if count == 2:
                self.source.write_bytes(b'changed')
            return copy.deepcopy(self.points)
        with self.assertRaisesRegex(a.UnboundSource, '검증 중'):
            self.call(scroll=scroll)

    def anchor_fixture(self):
        branch = copy.deepcopy(self.children[0])
        branch['sectionTitle'] = 'Configuration branch'
        branch['childSectionIds'] = [branch['sectionId'] + '.1', branch['sectionId'] + '.2']
        children = [{**copy.deepcopy(branch), 'sectionId': branch['sectionId'] + suffix,
            'sectionNumber': branch['sectionNumber'] + suffix, 'sectionTitle': title,
            'level': 5, 'parentSectionId': branch['sectionId'], 'childSectionIds': []}
            for suffix, title in [('.1', 'Test purpose'), ('.2', 'Test applicability')]]
        self.parent['childSectionIds'] = [branch['sectionId']]
        self.p3['sections'] = [self.parent, branch, *children]
        self.chunks = [{**copy.deepcopy(self.chunks[0]), 'chunkId': f"38.211-{c['sectionNumber']}-001",
            'sectionId': f"38.211-{c['sectionNumber']}", 'sectionNumber': c['sectionNumber'],
            'sectionTitle': c['sectionTitle'], 'level': c['level'],
            'parentSectionId': '38.211-' + branch['sectionNumber'], 'totalChunks': 1,
            'text': text, 'tokenCount': len(text) // 4}
            for c, text in zip(children, ['Verify transmission behavior.', 'PUSCH applicability.'])]
        self.p7['chunks'] = self.chunks
        self.write(self.p3path, self.p3)
        self.write(self.p7path, self.p7)
        self.raw3 = {s['sectionId']: copy.deepcopy(s) for s in self.p3['sections']}
        self.raw7 = {c['sectionNumber']: {'title': c['sectionTitle'],
            'parent': c['parentSectionId'], 'level': c['level'], 'text': c['text']}
            for c in self.chunks}
        self.raw7[branch['sectionNumber']] = {'title': branch['sectionTitle'],
            'parent': '38.211-' + self.parent['sectionNumber'], 'excluded': 'container'}
        self.points = [{'id': i, 'payload': copy.deepcopy(c)} for i, c in enumerate(self.chunks)]
        anchor = {'chunkId': self.chunks[1]['chunkId'], 'disposition': 'used', 'body': self.chunks[1]['text']}
        return branch, children, anchor

    def test_used_anchor_recovers_complete_siblings_under_verified_feature_ancestor(self):
        branch, children, anchor = self.anchor_fixture()
        graph_parents = []
        result = self.call(anchors=[anchor], graph=lambda parent, *args: graph_parents.append(parent['sectionId']) or {})
        self.assertEqual({h['chunkId'] for h in result['hits']}, {c['chunkId'] for c in self.chunks})
        proof = result['structural_provenance']['definition']['used_anchor_paths'][0]
        self.assertEqual(proof['path'], [children[1]['sectionId'], branch['sectionId'], self.parent['sectionId']])
        self.assertEqual(proof['identity_ancestor'], self.parent['sectionId'])
        self.assertEqual(set(graph_parents), {branch['sectionId'], self.parent['sectionId']})

    def test_anchor_requires_used_actual_body_and_current_point(self):
        _, _, anchor = self.anchor_fixture()
        for key, value in [('disposition', 'dropped'), ('body', 'PUSCH forged body')]:
            with self.subTest(key=key), self.assertRaisesRegex(a.UnboundSource, 'anchor'):
                self.call(anchors=[{**anchor, key: value}])
        self.points[1]['payload']['text'] = 'PUSCH drift'
        with self.assertRaisesRegex(a.UnboundSource, '11필드'):
            self.call(anchors=[anchor])

    def test_legacy_anchor_is_not_relabelled_as_current_source(self):
        _, _, anchor = self.anchor_fixture()
        legacy = {**anchor, 'chunkId': '38.211-Rel-18-6.3.1.2.2-001'}
        result = self.call(anchors=[legacy, anchor])
        definition = result['structural_provenance']['definition']
        self.assertEqual(definition['excluded_anchors'], [{'chunkId': legacy['chunkId'], 'reason': 'not_in_current_source'}])
        self.assertEqual(len(definition['used_anchor_paths']), 1)

    def test_anchor_without_feature_ancestor_or_with_cycle_is_rejected(self):
        branch, _, anchor = self.anchor_fixture()
        self.parent['sectionTitle'] = 'Unrelated feature'
        self.parent['parentSectionId'] = None
        self.write(self.p3path, self.p3)
        self.assertIsNone(self.call(anchors=[anchor]))
        branch['parentSectionId'] = branch['sectionId']
        self.write(self.p3path, self.p3)
        with self.assertRaisesRegex(a.UnboundSource, '순환'):
            self.call(anchors=[anchor])

    def test_all_body_parts_and_cover_must_belong_to_the_same_archive(self):
        cover = self.source.with_name(self.source.stem + '_cover.docx')
        self.source.rename(cover)
        parts = [self.source.with_name(self.source.stem + suffix + '.docx') for suffix in ('_s01', '_s02')]
        for part in parts:
            part.write_bytes(cover.read_bytes())
        self.p7['sourceFiles'] = [str(p.relative_to(self.root)) for p in parts]
        self.p3['parts'] = [p.name for p in parts]
        self.write(self.p7path, self.p7)
        self.write(self.p3path, self.p3)
        with zipfile.ZipFile(self.archive, 'w') as z:
            for part in [cover, *parts]:
                z.write(part, part.name)
        pin = json.loads(self.pin.read_text())
        pin['inputs'][0].update(docx_member=cover.name, sha256=a.sha(self.archive), bytes=self.archive.stat().st_size)
        self.write(self.pin, pin)
        result = self.call()
        self.assertTrue(all(str(p.relative_to(self.root)) in result['structural_provenance']['files'] for p in [cover, *parts]))
        self.p7['sourceFiles'].pop()
        self.write(self.p7path, self.p7)
        with self.assertRaisesRegex(a.UnboundSource, '전체 본문 파트'):
            self.call()

    def test_current_official_archive_fallback_requires_exact_complete_bytes(self):
        self.pin.unlink()
        metadata = self.source.parents[2] / 'metadata/release_download_metadata.csv'
        metadata.parent.mkdir(parents=True)
        metadata.write_text('spec,release,version,filename,status\n38.211,Rel-19,19.5.0,38211-j50.zip,Downloaded\n')
        url = 'https://www.3gpp.org/ftp/Specs/archive/38_series/38.211/38211-j50.zip'
        def response(raw):
            stream = io.BytesIO(raw)
            stream.status, stream.url = 200, url
            return stream
        with patch.object(a, 'urlopen', return_value=response(self.archive.read_bytes())):
            result = self.call()
        self.assertEqual(result['structural_provenance']['origin']['kind'], 'official_archive_current_byte_recheck')
        with patch.object(a, 'urlopen', return_value=response(self.archive.read_bytes()[:-1])):
            with self.assertRaisesRegex(a.UnboundSource, '원바이트'):
                self.call()

    def test_current_official_archive_authentication_error_does_not_expose_response_text(self):
        url = 'https://www.3gpp.org/ftp/fixture.zip?hidden=synthetic-private-url'
        failure = HTTPError(url, 407, 'synthetic-private-status-text',
                            {'Proxy-Authenticate': 'synthetic-private-header'}, None)
        with patch.object(a, 'source_headers', return_value={'User-Agent': 'SPECTRA/1.0 (approved)'}), \
                patch.object(a, 'urlopen', side_effect=failure) as transport, \
                self.assertRaisesRegex(a.UnboundSource, 'HTTP 407') as raised:
            a.remote_archive(self.archive, url)
        self.assertEqual(transport.call_args.args[0].get_header('User-agent'), 'SPECTRA/1.0 (approved)')
        self.assertIn('Proxy-Authenticate 있음', str(raised.exception))
        self.assertNotIn('synthetic-private', str(raised.exception))
        self.assertTrue(raised.exception.__suppress_context__)

    def test_append_only_hook_preserves_existing_verdict_dropped_and_census(self):
        tree = ast.parse((HERE / 'layer_sweep.py').read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'append_section_ancestry')
        verdict = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_verdict')
        ns = {'Path': Path, 'sys': sys, 'planning_common': SimpleNamespace(PROJECT_ROOT=self.root, census_claims=lambda r: ''),
              'VERDICT_RECOVERED': 'recovered', 'VERDICT_INCONCLUSIVE': 'inconclusive',
              'VERDICT_OUT_OF_CORPUS': 'out_of_corpus', 'VERDICT_ABSENT': 'absent'}
        exec(compile(ast.Module(body=[verdict, fn], type_ignores=[]), '<actual hook>', 'exec'), ns)
        registry = ModuleType('spec_registry')
        registry.wg_for_spec = lambda s: self.wg
        registry.collection_for_spec = lambda s, k: 'ran1_ts_sections'
        records = [{'verdict': 'inconclusive', 'targets': ['fixture'], 'membership': [],
            'lanes_exhausted': {'acronym': True}, 'census': [{'matched': 0, 'total': 1, 'identity': True}], 'probes': [
            {'kind': 'semantic', 'collection_kind': 'sections', 'collection': 'ran1_ts_sections',
             'spec': self.spec, 'hits': [{'chunkId': 'dropped-id', 'disposition': 'dropped'}]}]}]
        before = copy.deepcopy(records)
        result = self.call()
        with patch.dict(sys.modules, spec_registry=registry), patch.object(a, 'validate', return_value=result):
            ns['append_section_ancestry'](records, self.step0, client=object(), graph=object())
            ns['append_section_ancestry'](records, self.step0, client=object(), graph=object())
        self.assertEqual(records[0]['probes'][:1], before[0]['probes'])
        self.assertEqual(records[0]['census'], before[0]['census'])
        self.assertEqual(records[0]['verdict'], before[0]['verdict'])
        self.assertEqual(len(records[0]['probes']), 2)
        with patch.dict(sys.modules, spec_registry=registry), patch.object(a, 'validate', return_value=result):
            absent = copy.deepcopy(before)
            absent[0]['verdict'] = 'absent'
            ns['append_section_ancestry'](absent, self.step0, client=object(), graph=object())
        self.assertEqual(absent[0]['verdict'], 'inconclusive')

    def test_checkpoint_interruption_keeps_old_json_and_can_retry(self):
        import os
        tree = ast.parse((HERE / 'layer_sweep.py').read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'extend_checkpoint')
        d = self.root / 'checkpoint'
        self.write(d / 'step0_feature_resolve.json', self.step0)
        original = {'axes': [{'axis_id': 'phy', 'verdict': 'recovered', 'probes': []}]}
        self.write(d / 'step1_layer_sweep.json', original)
        self.write(d / 'step1_bodies.json', {})
        def append(records, step0, **kwargs):
            records[0]['probes'].append(copy.deepcopy(self.call()))
        ns = {'json': json, 'Path': Path, 'log_dir': lambda case: d,
              'BODIES_NAME': 'step1_bodies.json', 'append_section_ancestry': append,
              'write_json': __import__('planning_common').write_json}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), '<actual checkpoint>', 'exec'), ns)
        replace = os.replace
        calls = []
        def interrupted(src, dst):
            calls.append(Path(dst).name)
            if len(calls) == 2:
                raise RuntimeError('cancel before checkpoint promotion')
            replace(src, dst)
        with patch('os.replace', side_effect=interrupted):
            with self.assertRaisesRegex(RuntimeError, 'cancel'):
                ns['extend_checkpoint']('fixture')
        self.assertEqual(calls, ['step1_bodies.json', 'step1_layer_sweep.json'])
        self.assertEqual(json.loads((d / 'step1_layer_sweep.json').read_text()), original)
        self.assertEqual(set(json.loads((d / 'step1_bodies.json').read_text())), {c['chunkId'] for c in self.chunks})
        self.assertEqual(len(list(d.iterdir())), 3)
        ns['extend_checkpoint']('fixture')
        self.assertEqual(len(json.loads((d / 'step1_layer_sweep.json').read_text())['axes'][0]['probes']), 1)

    def test_actual_sweep_main_publication_failure_and_retry(self):
        import os
        import layer_sweep as sweep
        from common import atomic_io
        checkpoint = self.root / 'main-checkpoint'
        checkpoint.mkdir()
        target, bodies = checkpoint / 'step1_layer_sweep.json', checkpoint / sweep.BODIES_NAME
        old_sweep, old_bodies = {'previous': True}, {'previous-body': []}
        new_sweep = {'axes': [], 'harvested_anchors': [], 'round2_axes': []}
        new_bodies = {'new-body': [{'body': 'Synthetic source.', 'collection': 'fixture'}]}
        for operation in ('replace', 'fsync'):
            for position in (1, 2):
                for failure in (OSError, KeyboardInterrupt):
                    with self.subTest(operation=operation, position=position, failure=failure):
                        self.write(target, old_sweep)
                        self.write(bodies, old_bodies)
                        original = getattr(os, operation)
                        calls = []

                        def fail_one(*args, **kwargs):
                            calls.append(args)
                            if len(calls) == position:
                                raise failure('synthetic publication interruption')
                            return original(*args, **kwargs)

                        with patch.object(sweep, 'run', return_value=(new_sweep, new_bodies)), \
                                patch.object(sweep, 'log_dir', return_value=checkpoint), \
                                patch.object(sys, 'argv', ['sweep', '--case-id', 'fixture']), \
                                patch.object(sys, 'stdout', io.StringIO()):
                            with patch.object(atomic_io.os, operation, side_effect=fail_one):
                                with self.assertRaises(failure):
                                    sweep.main()
                            self.assertEqual(json.loads(target.read_text()), old_sweep)
                            self.assertEqual(json.loads(bodies.read_text()),
                                             old_bodies if position == 1 else new_bodies)
                            self.assertEqual({p.name for p in checkpoint.iterdir()},
                                             {target.name, bodies.name})
                            self.assertEqual(sweep.main(), 0)
                        self.assertEqual(json.loads(target.read_text()), new_sweep)
                        self.assertEqual(json.loads(bodies.read_text()), new_bodies)

    def test_second_round_reuses_completed_lexical_queries(self):
        import layer_sweep as sweep
        target = {'spec': 'fixture-spec', 'kind': 'asn1_chunks', 'collection': 'fixture'}
        axis = {'id': 'fixture-axis', 'specs': [target['spec']]}
        vocab = {'acronym': ['FIX']}
        lexical = {'kind': 'lexical', 'query': 'FIX', 'collection': 'fixture',
                   'spec': target['spec'], 'hits': []}
        semantic = dict(lexical, kind='semantic')
        count = dict(target, total=1, matched=0)
        with patch.object(sweep, 'axis_targets', return_value=[target]), \
                patch.object(sweep, 'lanes', return_value=[{'id': 'acronym'}]), \
                patch.object(sweep, 'lane_class', return_value='abbreviation'), \
                patch.object(sweep, 'live_collections', return_value=['fixture']), \
                patch.object(sweep, 'count_matched_total', return_value=count) as census, \
                patch.object(sweep, '_probe_lexical', return_value=lexical) as enum, \
                patch.object(sweep, '_probe_semantic', return_value=semantic) as meaning:
            first = sweep.sweep_axis(axis, vocab, 1)
            second = sweep.sweep_axis(axis, vocab, 2, prev=first)
        self.assertEqual(enum.call_count, 1)
        self.assertEqual(meaning.call_count, 1)
        self.assertEqual(census.call_count, 1)
        self.assertEqual(first, second)

    def test_hook_uses_only_original_used_hits_and_collection_bound_checkpoint_body(self):
        tree = ast.parse((HERE / 'layer_sweep.py').read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'append_section_ancestry')
        ns = {'Path': Path, 'sys': sys, 'planning_common': SimpleNamespace(PROJECT_ROOT=self.root)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), '<actual hook>', 'exec'), ns)
        registry = ModuleType('spec_registry')
        registry.wg_for_spec = lambda s: self.wg
        registry.collection_for_spec = lambda s, k: 'ran1_ts_sections'
        original = {'collection_kind': 'sections', 'collection': 'ran1_ts_sections', 'spec': self.spec,
            'hits': [{'chunkId': 'used', 'disposition': 'used'}, {'chunkId': 'drop', 'disposition': 'dropped'}]}
        prior = {**copy.deepcopy(original), 'probe_method': a.METHOD, 'error': 'old error',
                 'hits': [{'chunkId': 'self-proof', 'disposition': 'used'}]}
        records = [{'probes': [original, prior]}]
        bodies = {'used': [{'collection': 'other_collection', 'body': 'wrong'},
                           {'collection': 'ran1_ts_sections', 'body': 'PUSCH actual'}],
                  'self-proof': [{'collection': 'ran1_ts_sections', 'body': 'PUSCH circular'}]}
        with patch.dict(sys.modules, spec_registry=registry), patch.object(a, 'validate', return_value=None) as validate:
            ns['append_section_ancestry'](records, self.step0, client=object(), graph=object(), bodies=bodies)
        self.assertEqual(validate.call_args.kwargs['anchors'],
                         [{'chunkId': 'used', 'disposition': 'used', 'body': 'PUSCH actual'}])

    def test_live_query_binds_the_whole_current_source_chunk_set(self):
        seen = []
        class Client:
            def scroll(self, **kwargs):
                seen.append(kwargs)
                return [], None
        identifiers = [c['chunkId'] for c in self.chunks]
        self.assertEqual(a.live_scroll(Client(), 'ran1_ts_sections', self.spec,
            [c['sectionNumber'] for c in self.children], identifiers), [])
        must = seen[0]['scroll_filter'].model_dump(exclude_none=True)['must']
        selected = next(row for row in must if row['key'] == 'chunkId')
        self.assertEqual(selected['match'], {'any': identifiers})
        self.assertEqual({row['key'] for row in must}, {'chunkId', 'sectionNumber', 'specNumber'})
        self.assertNotIn('38.211-Rel-18-6.3.1.2-001', selected['match']['any'])

    def test_live_scroll_rejects_repeated_offset_without_unbounded_requests(self):
        class Client:
            def __init__(self):
                self.calls = []

            def scroll(self, **kwargs):
                self.calls.append(kwargs)
                if len(self.calls) > 4:
                    raise AssertionError("합성 scroll 호출 상한을 초과했습니다")
                return [], "A"

        client = Client()
        with self.assertRaisesRegex(a.UnboundSource, "offset"):
            a.live_scroll(client, 'ran1_ts_sections', self.spec,
                          [c['sectionNumber'] for c in self.children],
                          [c['chunkId'] for c in self.chunks])
        self.assertEqual(len(client.calls), 2)
        self.assertEqual([row['offset'] for row in client.calls], [None, "A"])

    def test_live_scroll_rejects_offset_cycle_without_unbounded_requests(self):
        class Client:
            def __init__(self):
                self.calls = []

            def scroll(self, **kwargs):
                self.calls.append(kwargs)
                if len(self.calls) > 4:
                    raise AssertionError("합성 scroll 호출 상한을 초과했습니다")
                return [], "A" if len(self.calls) % 2 else "B"

        client = Client()
        with self.assertRaisesRegex(a.UnboundSource, "offset"):
            a.live_scroll(client, 'ran1_ts_sections', self.spec,
                          [c['sectionNumber'] for c in self.children],
                          [c['chunkId'] for c in self.chunks])
        self.assertEqual(len(client.calls), 3)
        self.assertEqual([row['offset'] for row in client.calls], [None, "A", "B"])

    def test_live_scroll_accepts_empty_middle_page_before_terminal_response(self):
        points = [SimpleNamespace(id="2", payload={'chunkId': 'second'}),
                  SimpleNamespace(id="1", payload={'chunkId': 'first'})]
        responses = [([points[0]], "A"), ([], "B"), ([points[1]], None)]
        seen = []

        class Client:
            def scroll(self, **kwargs):
                seen.append(kwargs)
                if len(seen) > len(responses):
                    raise AssertionError("정상 terminal 응답 뒤 추가 scroll 요청")
                return responses[len(seen) - 1]

        identifiers = [c['chunkId'] for c in self.chunks]
        result = a.live_scroll(Client(), 'ran1_ts_sections', self.spec,
                               [c['sectionNumber'] for c in self.children], identifiers)
        self.assertEqual(result, [{'id': point.id, 'payload': point.payload}
                                  for point in reversed(points)])
        self.assertEqual([row['offset'] for row in seen], [None, "A", "B"])
        filters = [row['scroll_filter'].model_dump(exclude_none=True) for row in seen]
        self.assertEqual(filters, [filters[0]] * 3)
        selected = next(row for row in filters[0]['must'] if row['key'] == 'chunkId')
        self.assertEqual(selected['match'], {'any': identifiers})

    def test_scoped_supplement_keeps_original_probes_outside_requested_spec(self):
        tree = ast.parse((HERE / 'layer_sweep.py').read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'append_section_ancestry')
        ns = {'Path': Path, 'sys': sys, 'planning_common': SimpleNamespace(PROJECT_ROOT=self.root)}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), '<actual hook>', 'exec'), ns)
        registry = ModuleType('spec_registry')
        registry.wg_for_spec = lambda s: self.wg
        registry.collection_for_spec = lambda s, k: 'ran1_ts_sections'
        records = [{'probes': [{'collection_kind': 'sections', 'collection': 'ran1_ts_sections',
            'spec': spec, 'hits': [{'chunkId': spec + '-old', 'disposition': 'dropped'}]}
            for spec in [self.spec, '38.212']]}]
        original = copy.deepcopy(records)
        with patch.dict(sys.modules, spec_registry=registry), patch.object(a, 'validate', return_value=None) as validate:
            ns['append_section_ancestry'](records, self.step0, client=object(), graph=object(), only_specs=[self.spec])
        self.assertEqual(validate.call_count, 1)
        self.assertEqual(validate.call_args.args[2], self.spec)
        self.assertEqual(records, original)



class ReceiptBodyCacheTests(unittest.TestCase):
    """실제 캐시 보강 함수의 출처·기존 입력 보존·실패 시 게시 금지 반례."""

    def setUp(self):
        import hashlib
        import layer_sweep
        import planning_common
        import plan_doc
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sweep, self.common, self.plan = layer_sweep, planning_common, plan_doc
        self.cache = self.root / planning_common.BODIES_NAME
        self.log = self.root / plan_doc.LOG_NAME
        self.ledger = self.root / plan_doc.LEDGER_NAME
        self.old = {'existing': [{'collection': 'fixture', 'body': 'Existing full body.', 'tag': 'preserve'}]}
        self.cache.write_text(json.dumps(self.old))
        self.log.write_text(json.dumps({'case_id': 'fixture', 'study': {'trs': [
            {'chunkId': 'missing', 'collection': 'fixture'}]}}))
        self.ledger.write_text('| id |\n| --- |\n| `missing` |\n')
        self.sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        self.hashes = self.sha(self.cache), self.sha(self.log)
        for obj, attr, value in [(planning_common, 'log_dir_ro', lambda cid: self.root),
                (planning_common, 'contract_kind_for_collection', lambda coll: 'sections'),
                (planning_common, 'body_of', lambda payload, coll, kind: payload.get('text', '')),
                (plan_doc, 'evidence_ledger', lambda: {'tables': {
                    'fixture': {'columns': ['id'], 'id_column': 'id'}}})]:
            patcher = patch.object(obj, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_cache(self, payloads=None, query=None):
        if payloads is None:
            payloads = [{'chunkId': 'missing', 'text': 'Actual entire body.'}]
        with patch.object(self.common, 'qscroll_all', side_effect=query or (lambda *args, **kw: payloads)):
            return self.sweep.cache_receipted_bodies('fixture', self.root, *self.hashes)

    def test_exact_body_addition_preserves_existing_entries_and_receipts(self):
        before_log, before_ledger = self.log.read_bytes(), self.ledger.read_bytes()
        result = self.run_cache()
        data = json.loads(self.cache.read_bytes())
        self.assertEqual(data['existing'], self.old['existing'])
        self.assertEqual(data['missing'][0]['body'], 'Actual entire body.')
        receipt = data['missing'][0]['cache_fill']
        self.assertEqual(receipt['source_cache_sha256'], self.hashes[0])
        self.assertEqual(receipt['channels'], ['study'])
        self.assertEqual(receipt['body_sha256'], __import__('hashlib').sha256(b'Actual entire body.').hexdigest())
        self.assertTrue(receipt['queried_at_utc'])
        self.assertEqual(len(result['added']), 1)
        self.assertEqual(self.log.read_bytes(), before_log)
        self.assertEqual(self.ledger.read_bytes(), before_ledger)

    def test_missing_empty_wrong_id_and_different_duplicate_bodies_never_publish(self):
        before = self.cache.read_bytes()
        for payloads in ([], [{'chunkId': 'missing', 'text': ''}],
                         [{'chunkId': 'other', 'text': 'Wrong source.'}],
                         [{'chunkId': 'missing', 'text': 'One'}, {'chunkId': 'missing', 'text': 'Two'}]):
            with self.subTest(payloads=payloads), self.assertRaises(ValueError):
                self.run_cache(payloads)
            self.assertEqual(self.cache.read_bytes(), before)

    def test_input_sha_drift_and_query_interruption_do_not_publish(self):
        before = self.cache.read_bytes()
        self.hashes = '0' * 64, self.hashes[1]
        with self.assertRaises(ValueError):
            self.run_cache()
        self.assertEqual(self.cache.read_bytes(), before)
        self.hashes = self.sha(self.cache), self.sha(self.log)
        def drift(*args, **kwargs):
            self.log.write_text(self.log.read_text() + ' ')
            return [{'chunkId': 'missing', 'text': 'Full body.'}]
        with self.assertRaisesRegex(ValueError, '조회 중'):
            self.run_cache(query=drift)
        self.assertEqual(self.cache.read_bytes(), before)
        self.hashes = self.sha(self.cache), self.sha(self.log)
        with self.assertRaises(RuntimeError):
            self.run_cache(query=lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError('interrupted')))
        self.assertEqual(self.cache.read_bytes(), before)

    def test_atomic_failure_preserves_original_cache(self):
        before = self.cache.read_bytes()
        with patch('os.replace', side_effect=OSError('publication failed')):
            with self.assertRaises(OSError):
                self.run_cache()
        self.assertEqual(self.cache.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         sorted([self.cache.name, self.log.name, self.ledger.name]))

    def test_producer_code_drift_during_query_does_not_publish(self):
        producer = self.root / 'producer.py'
        producer.write_text('# executed producer version\n')
        before = self.cache.read_bytes()
        def drift(*args, **kwargs):
            producer.write_text('# changed during query\n')
            return [{'chunkId': 'missing', 'text': 'Full body.'}]
        with patch.object(self.sweep, '__file__', str(producer)):
            with self.assertRaisesRegex(ValueError, '생산기 코드'):
                self.run_cache(query=drift)
        self.assertEqual(self.cache.read_bytes(), before)

    def test_existing_other_collection_is_preserved_and_noop_does_not_query(self):
        original = [{'collection': 'different', 'body': 'Other collection body.'}]
        self.old['missing'] = original
        self.cache.write_text(json.dumps(self.old))
        self.hashes = self.sha(self.cache), self.sha(self.log)
        self.run_cache()
        self.assertEqual(json.loads(self.cache.read_bytes())['missing'][:1], original)
        self.hashes = self.sha(self.cache), self.sha(self.log)
        before = self.cache.read_bytes()
        with patch.object(self.common, 'qscroll_all', side_effect=AssertionError('must not query')):
            result = self.sweep.cache_receipted_bodies('fixture', self.root, *self.hashes)
        self.assertEqual(result['added'], [])
        self.assertEqual(self.cache.read_bytes(), before)

if __name__ == '__main__':
    unittest.main()
