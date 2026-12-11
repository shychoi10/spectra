#!/usr/bin/env python3
"""test_tdoc_supplement_vectors.py — verify source projection preservation.

Spec: scripts/tsg/RAN/formal/common/tdoc_supplement_vectors.py
Ontology: supplement identity, source bodies and existing vectors retain their bindings.
Cycle: temporary artifacts and service fixtures → guarded append → exact readback.
배경: repeated or partial supplements must preserve existing bodies and vectors.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_tdoc_supplement_vectors.py
LLM 호출: 없음. Fixtures use temporary directories and an in-memory service substitute.
"""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import tdoc_supplement_vectors as supplement  # noqa: E402


def chunk(target, index, text=None):
    return dict(tdocNumber=target, chunkId=f'{target}-{index}', text=text or f'body {target} {index}',
                chunkIndex=index, strategy='hierarchical', tokenCount=4,
                unknown={'source': 'preserved', 'unicode': '원문'})


class SupplementArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='tdoc-supplement-test-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.run = self.root / 'receipt'
        self.run.mkdir()
        self.path = self.root / 'chunks.json'
        self.root_patch = patch.object(supplement, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def artifact(self, chunks, **extra_metadata):
        metadata = dict(totalChunks=len(chunks), processed=1 if chunks else 0,
                        totalFiles=1 if chunks else 0,
                        strategyDistribution={'hierarchical': 1} if chunks else {},
                        provenance={'input': 'original', 'language': '한국어'})
        metadata.update(extra_metadata)
        document = dict(metadata=metadata, chunks=chunks)
        self.path.write_text(json.dumps(document, ensure_ascii=False))
        return document

    def test_append_preserves_original_chunks_and_has_exact_preimage_then_is_idempotent(self):
        original = self.artifact([chunk('R5-old', 0)])
        before = self.path.read_bytes()
        additions = [chunk('R5-new', 0), chunk('R5-new', 1)]
        receipt = supplement.append_cr_artifact(self.path, additions, self.run)
        after = json.loads(self.path.read_text())
        self.assertEqual(after['chunks'], original['chunks'] + additions)
        self.assertEqual(after['metadata']['provenance'], original['metadata']['provenance'])
        self.assertEqual(after['metadata']['totalChunks'], 3)
        self.assertEqual(after['metadata']['processed'], 2)
        self.assertEqual(after['metadata']['totalFiles'], 2)
        self.assertEqual(after['metadata']['strategyDistribution'], {'hierarchical': 2})
        self.assertEqual(gzip.decompress((self.root / receipt['backup']).read_bytes()), before)
        self.assertEqual(receipt['sha256'], __import__('hashlib').sha256(before).hexdigest())
        saved = self.path.read_bytes()
        files = sorted(p.name for p in self.run.iterdir())
        self.assertIsNone(supplement.append_cr_artifact(self.path, additions, self.run))
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(sorted(p.name for p in self.run.iterdir()), files)

    def test_existing_source_body_keeps_its_original_metadata(self):
        old = dict(chunk('R5-existing', 0), meeting='', source='', originalGeneration=8)
        original = self.artifact([old])
        self.assertIsNone(supplement.append_cr_artifact(
            self.path, [dict(old, meeting='RAN5#100', source='Source company')], self.run))
        self.assertEqual(json.loads(self.path.read_text()), original)

    def test_snake_case_metadata_and_unknown_top_level_values_are_preserved(self):
        old = {**chunk('R4-old', 0), 'chunkType': 'header', 'strategy': 'A'}
        document = {'metadata': dict(total_chunks=1, total_cr_files=1, header_chunks=1,
            body_chunks=0, strategy_distribution={'A': 1}, unknown='retained'),
            'unknownBefore': ['source', {'keep': True}], 'chunks': [old],
            'unknownAfter': {'opaque': 8}}
        self.path.write_text(json.dumps(document))
        additions = [{**chunk('R4-new', 0), 'chunkType': 'header', 'strategy': 'B'},
                     {**chunk('R4-new', 1), 'chunkType': 'body', 'strategy': 'B'}]
        supplement.append_cr_artifact(self.path, additions, self.run,
                                      provenance_field='sourceClassifications')
        after = json.loads(self.path.read_text())
        self.assertEqual(after['chunks'], [old] + additions)
        self.assertEqual(after['unknownBefore'], document['unknownBefore'])
        self.assertEqual(after['unknownAfter'], document['unknownAfter'])
        self.assertEqual(after['metadata'], dict(total_chunks=3, total_cr_files=2,
            header_chunks=2, body_chunks=1, strategy_distribution={'A': 1, 'B': 1},
            unknown='retained', sourceClassifications=['R4-new']))

    def test_partial_stale_or_duplicate_occupied_source_fails_before_write(self):
        for occupied, expected in [
                ([chunk('R5-existing', 0)], [chunk('R5-existing', 0), chunk('R5-existing', 1)]),
                ([chunk('R5-existing', 0, 'stale')], [chunk('R5-existing', 0, 'source truth')]),
                ([chunk('R5-existing', 0)] * 2, [chunk('R5-existing', 0)])]:
            with self.subTest(occupied=occupied):
                self.artifact(occupied)
                before = self.path.read_bytes()
                with self.assertRaises(ValueError):
                    supplement.append_cr_artifact(self.path, expected, self.run)
                self.assertEqual(self.path.read_bytes(), before)
                self.assertFalse(list(self.run.iterdir()))

    def test_first_append_to_empty_canonical_artifact_is_valid_json(self):
        self.artifact([])
        additions = [chunk('R5-new', 0)]
        supplement.append_cr_artifact(self.path, additions, self.run)
        self.assertEqual(json.loads(self.path.read_text())['chunks'], additions)

    def test_multiple_append_batches_keep_all_supplement_lineage(self):
        self.artifact([chunk('R5-earlier', 0)], sourceSupplements=['R5-earlier'])
        before = self.path.read_bytes()
        first = supplement.append_cr_artifact(self.path, [chunk('R5-new', 0)], self.run)
        middle = self.path.read_bytes()
        second = supplement.append_cr_artifact(self.path, [chunk('R5-later', 0)], self.run)
        self.assertNotEqual(first['backup'], second['backup'])
        self.assertEqual(gzip.decompress((self.root / first['backup']).read_bytes()), before)
        self.assertEqual(gzip.decompress((self.root / second['backup']).read_bytes()), middle)
        journals = sorted(self.run.glob('*.journal.json'))
        self.assertEqual(len(journals), 2)
        self.assertEqual({json.loads(p.read_text())['preimage']['backup'] for p in journals},
                         {first['backup'], second['backup']})
        saved_files = sorted(p.name for p in self.run.iterdir())
        self.assertIsNone(supplement.append_cr_artifact(self.path, [chunk('R5-later', 0)], self.run))
        self.assertEqual(sorted(p.name for p in self.run.iterdir()), saved_files)
        metadata = json.loads(self.path.read_text())['metadata']
        self.assertEqual(metadata['sourceSupplements'], ['R5-earlier', 'R5-later', 'R5-new'])
        self.assertEqual(metadata['processed'], 3)
        self.assertEqual(metadata['totalFiles'], 3)


class SupplementVectorTests(unittest.TestCase):
    """Exercise the apply path with an in-memory service and the real guards."""
    def exercise(self, *, fault=None, repeat=False, native=False):
        with tempfile.TemporaryDirectory(prefix='tdoc-supplement-vector-test-', dir='/tmp') as tmp:
            root = Path(tmp)
            target = 'R5-999999'
            chunks = [dict(chunkIndex=i, content=f'actual source body {i}', tokenCount=4)
                      for i in range(2)]
            metadata = dict(type='other' if native else 'CR', source='Company', release='Rel-18', title='Source title')
            cr_chunks = [chunk(target, i) for i in range(2)]

            def pid(*parts):
                return str(uuid.uuid5(uuid.NAMESPACE_URL, ':'.join(map(str, parts))))

            tdoc_expected = supplement.tdoc_payloads(target, 'RAN5#100', metadata, chunks)
            existing = {}
            for name, values, key in [('ran5_tdoc_chunks', tdoc_expected, 'tdoc'),
                                      ('ran5_cr_chunks', cr_chunks, 'cr')]:
                payload = dict(values[0], retainedMetadata='original-generation')
                point_id = pid(target, 0) if key == 'tdoc' else pid(payload['chunkId'])
                existing[name] = {point_id: SimpleNamespace(id=point_id, payload=payload, vector=[0., 1.])}
            before = deepcopy(existing)
            if fault == 'occupied_body':
                next(iter(existing['ran5_tdoc_chunks'].values())).payload['content'] = 'another source body'

            class Client:
                def __init__(self):
                    self.points = deepcopy(existing)
                    self.inserted = set()
                    self.upserts = 0
                    self.collections_read = []
                    self.closes = 0

                def close(self):
                    self.closes += 1
                    if fault in {'close_primary', 'close_interrupt', 'close_only'}:
                        raise RuntimeError('synthetic close failure')

                def scroll(self, name, **kwargs):
                    self.collections_read.append(name)
                    if fault in {'close_primary', 'close_interrupt'}:
                        error = KeyboardInterrupt if fault == 'close_interrupt' else ValueError
                        raise error('synthetic primary failure')
                    if fault in {'cursor_repeat', 'cursor_cycle'}:
                        cursors = (7, 7) if fault == 'cursor_repeat' else ('a', 'b', 'a')
                        index = len(self.collections_read) - 1
                        if index >= len(cursors):
                            raise AssertionError('scroll cursor sentinel')
                        return [], cursors[index]
                    return deepcopy(list(self.points[name].values())), None

                def get_collection(self, name):
                    return SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
                        vectors=SimpleNamespace(size=2, distance='Cosine'))))

                def retrieve(self, name, ids, **kwargs):
                    points = deepcopy([self.points[name][i] for i in ids if i in self.points[name]])
                    if fault == 'foreign_id' and not points:
                        return [SimpleNamespace(id=ids[0], payload={'tdocNumber': 'foreign'}, vector=[0., 1.])]
                    if fault == 'concurrent_id' and not points and (root / 'vectordb').exists():
                        return [SimpleNamespace(id=ids[0], payload={'tdocNumber': target}, vector=[0., 1.])]
                    if kwargs.get('with_vectors'):
                        for point in points:
                            if fault == 'new_vector' and (name, point.id) in self.inserted:
                                point.vector = [1., 0.]
                            if fault == 'existing_vector' and point.id in before[name]:
                                point.vector = [1., 0.]
                    return points

                def upsert(self, name, points, wait):
                    self.upserts += len(points)
                    for point in points:
                        norm = sum(v*v for v in point.vector) ** .5
                        vector = [struct.unpack('f', struct.pack('f', v / norm))[0] for v in point.vector]
                        self.points[name][point.id] = SimpleNamespace(
                            id=point.id, payload=deepcopy(point.payload), vector=vector)
                        self.inserted.add((name, point.id))

            client = Client()
            resolver_counts = dict(created=0, closed=0)
            self.addCleanup(lambda: self.assertEqual(resolver_counts['closed'], resolver_counts['created']))

            class Resolver:
                _connected = True
                def __init__(self, **kwargs): resolver_counts['created'] += 1
                def connect(self):
                    if fault == 'resolver_connect':
                        raise RuntimeError('synthetic metadata connection failure')
                    if fault in {'resolver_primary', 'resolver_interrupt'}:
                        error = KeyboardInterrupt if fault == 'resolver_interrupt' else ValueError
                        raise error('synthetic metadata primary failure')
                def close(self):
                    resolver_counts['closed'] += 1
                    if fault in {'resolver_primary', 'resolver_interrupt', 'resolver_close_only'}:
                        raise RuntimeError('synthetic metadata close failure')
                def resolve_metadata(self, *args): return metadata

            class Output:
                def __init__(self, base): self.base = base
                def generate(self, content, chunks, metadata, meeting):
                    path = self.base / meeting / content.tdoc_number / 'chunks.json'
                    path.write_text(json.dumps(dict(metadata=metadata, chunks=chunks)))

            lib = SimpleNamespace(MetadataResolver=Resolver, OutputGenerator=Output,
                parse_documents=lambda *a: SimpleNamespace(tdoc_number=target, sections=[]),
                ChunkEngine=lambda: SimpleNamespace(chunk_sections=lambda *a, **kw: deepcopy(chunks)))
            cr = SimpleNamespace(_harden_per_cr=lambda c: deepcopy(cr_chunks))
            modules = {'_supp_RAN5_tdoc': lib, '_supp_RAN5_cr': cr,
                       '_supp_RAN5_tdoc_loader': SimpleNamespace(generate_point_id=pid),
                       '_supp_RAN5_cr_loader': SimpleNamespace(generate_point_id=pid)}
            rows = [dict(target=target, path='source.docx', sha256='checked-source', sourceIdentity={'type': 'CR'})]
            if native:
                rows[0].update(path='source.xlsx', kind='document', sourceIdentity={'type': 'other'})
                rows.append(dict(target='R5-word', path='word.docx', sha256='checked-word',
                                 sourceIdentity={'type': 'CR'}))
            if fault == 'wrong_type':
                rows[0]['sourceIdentity']['type'] = 'discussion'
            if fault == 'empty_body':
                chunks[1]['content'] = ''
            if fault == 'duplicate_id':
                chunks[1]['chunkIndex'] = chunks[0]['chunkIndex']
            from contextlib import ExitStack
            with ExitStack() as stack:
                fences = iter([{'source.xlsx': 'first'}, {'source.xlsx': 'changed'}])
                for name, value in dict(ROOT=root, validated_records=lambda *a: rows,
                        source_fence=(lambda *a: next(fences)) if fault == 'source_fence' else
                                     lambda wg, selected: {r['path']: r['sha256'] for r in selected},
                        meeting_number=lambda *a: 'RAN5#100',
                        load_module=lambda path, name: modules[name],
                        native_metadata=lambda resolver, wg, selected: {r['target']: metadata for r in selected},
                        parse_cr_supplements=lambda *a: [], enforce_hard_max=lambda c, **kw: c,
                        native_content=lambda *a: SimpleNamespace(tdoc_number=target, sections=[]),
                        append_cr_artifact=lambda *a: None, force_hf_offline=lambda: None,
                        rested=lambda fn, *a, **kw: fn(*a, **kw),
                        embed_local=lambda encoder, texts, **kw: [[3., 4.] for text in texts],
                        encoder_for=lambda name: SimpleNamespace(dim=2)).items():
                    stack.enter_context(patch.object(supplement, name, value))
                factory = stack.enter_context(patch('qdrant_client.QdrantClient', return_value=client))
                stack.callback(lambda: self.assertEqual(client.closes, factory.call_count))
                if fault in {'foreign_id', 'occupied_body', 'wrong_type', 'empty_body', 'duplicate_id',
                             'source_fence', 'concurrent_id', 'cursor_repeat', 'cursor_cycle',
                             'close_primary', 'close_interrupt'}:
                    try:
                        supplement.reconcile('RAN5', apply=True, native_only=native)
                    finally:
                        self.assertEqual(client.upserts, 0)
                        self.assertFalse((root / 'vectordb').exists() and fault != 'concurrent_id')
                    self.fail('The malformed source or occupied point was accepted')
                result = supplement.reconcile('RAN5', apply=True, native_only=native)
                self.assertEqual(result['status'], 'complete')
                self.assertEqual(result['newVectorsReadBack'], 1 if native else 2)
                self.assertEqual(client.upserts, 1 if native else 2)
                if native:
                    self.assertEqual(client.collections_read, ['ran5_tdoc_chunks'])
                    self.assertFalse((root / 'vectordb/parsed/cr').exists())
                for name, points in before.items():
                    for point_id, point in points.items():
                        self.assertEqual(client.points[name][point_id].payload, point.payload)
                        self.assertEqual(client.points[name][point_id].vector, point.vector)
                if repeat:
                    again = supplement.reconcile('RAN5', apply=True, native_only=native)
                    self.assertEqual(again['newVectorsReadBack'], 0)
                    self.assertEqual(client.upserts, 1 if native else 2)

    def test_existing_vectors_stay_exact_new_float32_normalized_vectors_read_back_and_retry_is_noop(self):
        self.exercise(repeat=True)

    def test_different_but_valid_new_vector_fails_readback(self):
        with self.assertRaisesRegex(RuntimeError, 'embedding readback differs'):
            self.exercise(fault='new_vector')

    def test_existing_vector_change_fails_readback(self):
        with self.assertRaisesRegex(RuntimeError, 'Existing supplement vector changed'):
            self.exercise(fault='existing_vector')

    def test_native_path_preserves_existing_vectors_retries_without_addition_and_never_opens_cr(self):
        self.exercise(native=True, repeat=True)

    def test_native_source_type_empty_body_duplicate_id_and_source_fence_fail_before_mutation(self):
        for fault in ('wrong_type', 'empty_body', 'duplicate_id', 'source_fence'):
            with self.subTest(fault=fault), self.assertRaises((ValueError, RuntimeError)):
                self.exercise(native=True, fault=fault)

    def test_occupied_body_or_foreign_filtered_id_fails_before_artifact_write(self):
        for native in (False, True):
            for fault in ('occupied_body', 'foreign_id'):
                with self.subTest(native=native, fault=fault), self.assertRaises(ValueError):
                    self.exercise(native=native, fault=fault)

    def test_repeated_or_cyclic_cursor_stops_and_closes_before_artifact_write(self):
        for fault in ('cursor_repeat', 'cursor_cycle'):
            with self.subTest(fault=fault), self.assertRaisesRegex(ValueError, 'cursor repeated or cycled'):
                self.exercise(fault=fault)

    def test_metadata_connection_failure_closes_the_created_resolver(self):
        with self.assertRaisesRegex(RuntimeError, 'metadata connection failure'):
            self.exercise(fault='resolver_connect')

    def test_metadata_close_preserves_a_primary_error_or_interrupt_and_reports_its_own_failure(self):
        for fault, error in (('resolver_primary', ValueError), ('resolver_interrupt', KeyboardInterrupt)):
            with self.subTest(fault=fault), self.assertRaisesRegex(error, 'metadata primary failure') as caught:
                self.exercise(fault=fault)
            self.assertTrue(any('Metadata resolver close also failed' in note
                                for note in caught.exception.__notes__))
        with self.assertRaisesRegex(RuntimeError, 'metadata close failure'):
            self.exercise(fault='resolver_close_only')

    def test_client_close_preserves_a_primary_error_or_interrupt_and_reports_its_own_failure(self):
        for fault, error in (('close_primary', ValueError), ('close_interrupt', KeyboardInterrupt)):
            with self.subTest(fault=fault), self.assertRaisesRegex(error, 'primary failure') as caught:
                self.exercise(fault=fault)
            self.assertTrue(any('close also failed' in note for note in caught.exception.__notes__))
        with self.assertRaisesRegex(RuntimeError, 'close failure'):
            self.exercise(fault='close_only')

    def test_native_id_appearing_after_preflight_refuses_upsert(self):
        with self.assertRaisesRegex(RuntimeError, 'appeared concurrently'):
            self.exercise(native=True, fault='concurrent_id')


class NativeMetadataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='native-metadata-test-', dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN5'
        self.base.mkdir(parents=True)
        self.row = dict(target='R5-example', sourceIdentity=dict(tdocNumber='R5-example',
            type='Work Plan', title='Actual native source title', meetingNumber='RAN5#87',
            canonicalMeetingNumber='RAN5#87'))
        self.document = {'@id': 'tdoc:R5-example', 'tdoc:tdocNumber': 'R5-example',
                         'tdoc:title': self.row['sourceIdentity']['title'], 'tdoc:type': 'Work Plan',
                         'presentedAt': 'tdoc:meeting/RAN5_87-e'}
        self.meeting = {'@id': 'tdoc:meeting/RAN5_87-e', 'tdoc:meetingNumber': 'RAN5#87-e',
                        'tdoc:workingGroup': 'RAN5'}
        self.documents, self.meetings = [self.document], [self.meeting]
        self.live = [dict(target='R5-example', type='Work Plan', title=self.document['tdoc:title'],
                          meetings=['RAN5#87-e'], meetingNodes=['actual-meeting-node'],
                          element='actual-document-node')]
        self.metadata = dict(tdocNumber='R5-example', meetingId='RAN5#87-e', type='Work Plan',
                             title=self.document['tdoc:title'], source=['Company'], release='Rel-18')
        test = self

        class Session:
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def run(self, query, **parameters):
                test.assertIn('PRESENTED_AT', query)
                test.assertEqual(parameters, {'targets': ['R5-example']})
                return SimpleNamespace(data=lambda: deepcopy(test.live))

        self.resolver = SimpleNamespace(_driver=SimpleNamespace(session=lambda: Session()),
                                        resolve_metadata=lambda *args: deepcopy(self.metadata))
        self.root_patch = patch.object(supplement, 'ROOT', self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def check(self, rows=None):
        (self.base / 'tdocs.jsonld').write_text(json.dumps({'@graph': self.documents}))
        (self.base / 'meetings.jsonld').write_text(json.dumps({'@graph': self.meetings}))
        before = [(p, p.read_bytes()) for p in self.base.iterdir()]
        try:
            return supplement.native_metadata(self.resolver, 'RAN5', rows or [self.row])
        finally:
            for path, data in before:
                self.assertEqual(path.read_bytes(), data)

    def test_exact_native_identity_and_actual_electronic_meeting_return_original_metadata(self):
        self.assertEqual(self.check(), {'R5-example': self.metadata})

    def test_wrong_nonempty_live_title_type_or_meeting_fails(self):
        original = deepcopy(self.live[0])
        for key, value in [('title', 'Other nonempty title'), ('type', 'discussion'),
                           ('meetings', ['RAN5#86']), ('meetings', []),
                           ('meetings', ['RAN5#87-e', 'RAN5#88']),
                           ('meetingNodes', []), ('meetingNodes', ['one', 'two'])]:
            self.live = [dict(original, **{key: value})]
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.check()

    def test_missing_or_duplicate_live_and_retained_nodes_fail(self):
        live, documents = deepcopy(self.live), deepcopy(self.documents)
        for field, value in [('live', []), ('live', live * 2),
                             ('documents', []), ('documents', documents * 2)]:
            self.live, self.documents = deepcopy(live), deepcopy(documents)
            setattr(self, field, value)
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.check()

    def test_retained_title_type_meeting_endpoint_and_working_group_must_match(self):
        original = deepcopy(self.document)
        for key, value in [('tdoc:title', 'Different retained title'), ('tdoc:type', 'discussion'),
                           ('presentedAt', 'tdoc:missing-meeting')]:
            self.documents = [dict(original, **{key: value})]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check()
        self.documents = [original]
        self.meeting['tdoc:workingGroup'] = 'RAN4'
        with self.assertRaises(ValueError):
            self.check()

    def test_duplicate_retained_meeting_or_source_identity_fails(self):
        self.meetings *= 2
        with self.assertRaises(ValueError):
            self.check()
        self.meetings = [self.meeting]
        with self.assertRaises(ValueError):
            self.check([self.row, deepcopy(self.row)])

    def test_metadata_resolution_cannot_substitute_another_title_type_identity_or_meeting(self):
        original = deepcopy(self.metadata)
        for key, value in [('title', 'Another nonempty title'), ('type', 'CR'),
                           ('tdocNumber', 'R5-other'), ('meetingId', 'RAN5#88')]:
            self.metadata = dict(original, **{key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check()

    def test_live_query_failure_and_unexpected_identity_propagate(self):
        self.live[0]['target'] = 'R5-other'
        with self.assertRaises(ValueError):
            self.check()
        with patch.object(self.resolver._driver, 'session', side_effect=RuntimeError('offline')):
            with self.assertRaisesRegex(RuntimeError, 'offline'):
                self.check()


@unittest.skipUnless(
    (ROOT / 'ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_supplements.json').is_file(),
    '로컬 원문 manifest를 사용하는 통합검사입니다. 합성 단위검사에는 원문이 필요하지 않습니다.')
class NativeProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = ROOT / 'ontology/input/tsg/RAN/formal/meetings/RAN5/tdoc_source_supplements.json'
        cls.manifest = manifest
        cls.before = manifest.read_bytes()
        cls.rows = supplement.native_rows(json.loads(cls.before)['records'])
        cls.lib = supplement.load_module(
            ROOT / 'scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/parse_tdoc_lib.py',
            '_native_supplement_projection_test')

    def test_actual_checked_native_sources_retain_every_nonempty_locator_and_exact_text(self):
        from tdoc_document_supplements import native_blocks
        from pptx_search_text import search_blocks
        formats = {Path(row['path']).suffix.lower() for row in self.rows}
        self.assertEqual(formats, {'.pptx', '.xlsx', '.xls'})
        for row in self.rows:
            with self.subTest(target=row['target']):
                blocks = native_blocks(ROOT, row)
                identity_blocks = deepcopy(blocks)
                if Path(row['path']).suffix.lower() == '.pptx':
                    blocks = search_blocks(ROOT / row['path'])
                    self.assertEqual(list(blocks), list(identity_blocks))
                content = supplement.native_content(self.lib, 'RAN5', row)
                self.assertEqual(content.tdoc_number, row['target'])
                self.assertEqual(content.doc_type, row['sourceIdentity']['type'])
                self.assertEqual(content.paragraph_count, len(blocks))
                self.assertTrue(content.sections)
                self.assertFalse(content.tables or content.figures or content.equations)
                for locator, text in blocks.items():
                    if text.strip():
                        self.assertTrue(any(f'[{locator}] {text}' in s.content for s in content.sections))
                self.assertEqual(native_blocks(ROOT, row), identity_blocks)
        self.assertEqual(self.manifest.read_bytes(), self.before)

    def test_unsupported_or_unqualified_native_formats_and_empty_selection_fail(self):
        for changes in (dict(path='source.pdf'), dict(kind='CR'),
                        dict(path='source.xls', nativeView=None),
                        dict(path='source.xls', nativeView={'path': 'wrong.docx'}),
                        dict(path='source.pptx', nativeView={'path': 'foreign.xlsx'})):
            row = dict(self.rows[0], **changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                supplement.native_rows([row])
        with self.assertRaisesRegex(ValueError, 'No validated native'):
            supplement.native_rows([dict(self.rows[0], path='source.docx')])

    def test_original_sha_native_identity_and_derived_lineage_cannot_change(self):
        row = deepcopy(self.rows[0]); row['sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            supplement.native_content(self.lib, 'RAN5', row)
        row = deepcopy(self.rows[0]); row['nativeIdentity']['text'] += ' changed'
        with self.assertRaises(ValueError):
            supplement.native_content(self.lib, 'RAN5', row)
        row = deepcopy(next(r for r in self.rows if r.get('nativeView')))
        row['nativeView']['conversionLineage']['sourceSha256'] = '0' * 64
        with self.assertRaises(ValueError):
            supplement.native_content(self.lib, 'RAN5', row)

    def test_empty_malformed_or_foreign_locator_body_never_becomes_placeholder_content(self):
        from contextlib import ExitStack
        row = next(r for r in self.rows if Path(r['path']).suffix.lower() == '.pptx')
        for blocks in ({}, {'presentation slide 1': ' \n'},
                       {'unknown locator': 'source text'}, {'presentation slide 1': None},
                       {'workbook sheet \'s\' cell A1': 'wrong source format'}):
            with self.subTest(blocks=blocks), ExitStack() as stack:
                stack.enter_context(patch('tdoc_source_supplements.validate_record', return_value=row))
                stack.enter_context(patch('tdoc_body_source_metadata.validate_source_selection'))
                stack.enter_context(patch('tdoc_document_supplements.native_blocks', return_value=blocks))
                with self.assertRaises(ValueError):
                    supplement.native_content(self.lib, 'RAN5', row)


if __name__ == '__main__':
    unittest.main()
