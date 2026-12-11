#!/usr/bin/env python3
"""선택 자료의 WG·TS/TR·Release 결합과 DAG·manifest 경계를 검사한다.

Spec: docs/common/process/internal_install_guide.md 범위 선택.
Cycle: 명시 자료 선택 → 단계와 파일 신원 확인 → 다른 판본·종류 거절.
LLM·DB·모델·네트워크 호출: 없음. 원문 대역은 임시 폴더에 저장한다.
"""
from __future__ import annotations

from copy import deepcopy
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / 'scripts/common')]
import bounded_scope as bs
import bounded_spec_sources as sources
import bounded_ts
import bounded_tr
import prepare_scope
from bootstrap_runtime import Refused, file_hash
from common.operation_targets import bounded_spec_targets
import stage_graph as sg


def document_scope(*documents):
    wgs = sorted({value.split(':')[0] for value in documents})
    base = {'wgs': wgs, 'requested': {wg: None for wg in wgs}, 'full': False,
            'company_min_tdocs': 10, 'meetings': {}, 'written': {}}
    return {**base, **bs.selection_from_options(build_mode='bounded', documents=documents,
                wgs=wgs, requested=base['requested'])}


class DocumentSelectionTests(unittest.TestCase):
    def test_legacy_one_kind_supports_all_rans_without_reinterpreting_ts_identity(self):
        for wg in bs.TDOC_WGS:
            for kind in bs.SPEC_KINDS:
                with self.subTest(wg=wg, kind=kind):
                    base = {'wgs': [wg], 'requested': {wg: None}, 'full': False,
                            'company_min_tdocs': 10}
                    scope = {**base, **bs.selection_from_options(build_mode='bounded',
                        wgs=[wg], requested=base['requested'], data_kinds=[kind],
                        specs=[f'{wg}:38.211'], releases=[18])}
                    self.assertEqual(bs.selected_documents(scope),
                        [{'wg': wg, 'kind': kind, 'spec': '38.211', 'release': 'Rel-18'}])
                    self.assertNotIn('documents', scope['selection'])

    def test_exact_document_rows_never_expand_to_summary_cross_product(self):
        scope = document_scope('RAN1:TS:38.211:18', 'RAN1:TR:38.843:Rel-17',
                               'RAN3:TS:38.460:19', 'RAN3:TR:38.743:18')
        self.assertEqual(len(bs.selected_documents(scope)), 4)
        self.assertEqual(bs.specs_for(scope, 'RAN1', 'TS'), ['38.211'])
        self.assertEqual(bs.specs_for(scope, 'RAN1', 'TR'), ['38.843'])
        self.assertEqual(bs.specs_for(scope, 'RAN2', 'TS'), [])
        for row in bs.selected_documents(scope):
            bs.require_allowed_spec(scope, row['wg'], row['kind'], row['spec'], row['release'])
        for args in (('RAN1', 'TS', '38.211', 17), ('RAN1', 'TS', '38.843', 17),
                     ('RAN3', 'TS', '38.211', 18)):
            with self.subTest(args=args), self.assertRaises(Refused):
                bs.require_allowed_spec(scope, *args)
        same = document_scope('RAN3:TR:38.743:18', 'RAN3:TS:38.460:19',
                              'RAN1:TR:38.843:17', 'RAN1:TS:38.211:Rel-18')
        self.assertEqual(scope['namespace'], same['namespace'])

    def test_ambiguous_or_unscoped_documents_are_refused_without_io(self):
        base = dict(build_mode='bounded', wgs=['RAN1'], requested={'RAN1': None},
                    documents=['RAN1:TS:38.211:18'])
        changes = [dict(documents=['RAN2:TS:38.211:18']), dict(data_kinds=['TR']),
            dict(data_kinds=['TS', 'TS']), dict(specs=['RAN1:38.211']), dict(releases=[18]),
            dict(mail_from='2026-01-01'), dict(requested={'RAN1': [115, 116]}),
            dict(documents=['RAN1:TS:38.211:18', 'RAN1:TS:38.211:19']),
            dict(documents=['RAN1:TS:38.211:18', 'RAN1:TS:38.211:Rel-18']),
            dict(documents=['RAN1:TS:38.211:0']), dict(documents=['RAN1:TR:38.211:36']),
            dict(documents=['RAN1:CR:38.211:18']), dict(documents=['RAN1:TS:../x:18']),
            dict(documents=['RAN1:TS:38.211']), dict(documents=[None]),
            dict(wgs=['RAN1', 'RAN3'], requested={'RAN1': None, 'RAN3': None})]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(Refused):
                bs.selection_from_options(**{**base, **change})

    def test_summary_drift_and_invalid_rows_are_rejected_before_namespace_check(self):
        scope = document_scope('RAN1:TS:38.211:18', 'RAN1:TR:38.843:19')
        for mutation in ({'releases': [18]}, {'specs': {'RAN1': ['38.211']}},
                         {'data_kinds': ['TS']}, {'documents': None},
                         {'documents': [{'wg': 'RAN1'}]}, {'documents': [True]}):
            changed = deepcopy(scope)
            changed['selection'].update(mutation)
            with self.subTest(mutation=mutation), self.assertRaises(Refused):
                bs.validate_selection(changed, check_namespace=False)

    def test_document_changes_cannot_be_silently_ignored_by_readonly_queries(self):
        for query in (['--show'], ['--list-meetings', 'RAN1']):
            with self.subTest(query=query), patch.object(sys, 'argv',
                    ['prepare', *query, '--document', 'RAN1:TS:38.211:18']), \
                    patch.object(prepare_scope, '_main') as action, redirect_stderr(io.StringIO()):
                self.assertEqual(prepare_scope.main(), 2)
                action.assert_not_called()

    def test_dag_contains_only_selected_kind_wg_steps_and_actual_files(self):
        graph = sg.load()
        original = deepcopy(graph)
        scope = document_scope('RAN1:TS:38.211:18', 'RAN4:TS:38.124:17',
                               'RAN5:TR:38.903:16')
        steps = sg.expand_for_scope(graph, scope)
        self.assertEqual(len(steps), 2 * len(bounded_ts.ACTIONS) + len(bounded_tr.ACTIONS))
        self.assertEqual({(step.stage_id.split('.')[1], step.wg) for step in steps},
                         {('ts', 'RAN1'), ('ts', 'RAN4'), ('tr', 'RAN5')})
        for step in steps:
            kind = step.stage_id.split('.')[1].upper()
            location = sources.paths(sg.PROJECT_ROOT, scope, step.wg, kind)
            for contract in [*step.inputs, *step.outputs]:
                self.assertNotIn('{', contract['path'])
            receipt = [row['path'] for row in step.outputs if '/receipts/' in row['path']]
            self.assertEqual(len(receipt), 1)
            self.assertTrue(receipt[0].startswith(location['work'].relative_to(sg.PROJECT_ROOT).as_posix()))
            if step.stage_id == 'bounded.ts.jsonld':
                self.assertEqual(sg.PROJECT_ROOT / step.outputs[0]['path'], location['instances'])
            if step.stage_id == 'bounded.tr.parse':
                self.assertEqual(sg.PROJECT_ROOT / step.outputs[0]['path'],
                                 location['parsed'] / 'selected_tr_documents.json')
        self.assertEqual(graph, original)
        sg.require_scope_dependencies(graph, scope, steps, {'steps': {}})

    def test_same_wg_tr_cannot_skip_unfinished_ts_stages(self):
        scope = document_scope('RAN1:TS:38.211:18', 'RAN1:TR:38.843:18')
        graph = sg.load()
        steps = sg.expand_for_scope(graph, scope)
        tr_steps = [step for step in steps if step.stage_id.startswith('bounded.tr.')]
        for records in ({}, {'bounded.ts.cq@RAN1': {'status': 'failed'}},
                        {'bounded.ts.cq@RAN3': {'status': 'done'}}):
            with self.subTest(records=records), self.assertRaisesRegex(ValueError, '선행'):
                sg.require_scope_dependencies(graph, scope, tr_steps, {'steps': records})
        sg.require_scope_dependencies(graph, scope, tr_steps,
                                      {'steps': {'bounded.ts.cq@RAN1': {'status': 'done'}}})

    def test_manifest_and_update_targets_keep_material_identity(self):
        scope = document_scope('RAN1:TS:38.211:18', 'RAN1:TR:38.843:19')
        self.assertEqual(bounded_spec_targets(scope, 'RAN1', 'ts'), ['38.211'])
        self.assertEqual(bounded_spec_targets(scope, 'RAN1', 'tr'), ['38.843'])
        with self.assertRaisesRegex(ValueError, '범위'):
            bounded_spec_targets(scope, 'RAN1', 'ts', ['38.843'])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            body = root / 'source.txt'
            body.write_text('synthetic source')
            base = {'schema': 1, 'scope_digest': bs.selection_digest(scope), 'wg': 'RAN1',
                    'kind': 'TR', 'files': {'source.txt': file_hash(body)},
                    'pairs': [{'spec': '38.843', 'release': 'Rel-19'}]}
            path = bs.material_work_dir(root, scope, 'RAN1', 'TR') / 'source-manifest.json'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(base))
            self.assertEqual(bs.validate_manifest(root, scope, path), base)
            for change in ({'kind': 'TS'}, {'wg': 'RAN3'},
                           {'pairs': [{'spec': '38.843', 'release': 'Rel-18'}]}):
                path.write_text(json.dumps({**base, **change}))
                with self.subTest(change=change), self.assertRaises(Refused):
                    bs.validate_manifest(root, scope, path)

    def test_subsequent_material_provision_verifies_the_existing_instance(self):
        scope = document_scope('RAN1:TS:38.211:18', 'RAN1:TR:38.843:18')
        for state in (None, 'running', 'exited'):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                module = SimpleNamespace(container_state=Mock(return_value=state))
                runner = Mock()
                with patch.object(sources.subprocess, 'run', return_value=SimpleNamespace(returncode=0)):
                    result = sources.provision(root, scope, 'RAN1', runner=runner,
                                               module_loader=Mock(return_value=module))
                expected = ['--wg', 'RAN1', '--phase', '1']
                if state is not None:
                    expected.append('--verify-only')
                runner.assert_called_once_with(root, Path('scripts/common/infra/provision_neo4j_instance.py'),
                                               *expected)
                self.assertEqual(result['neo4j_mode'], 'create' if state is None else 'verify')
        with tempfile.TemporaryDirectory() as directory:
            runner = Mock(side_effect=Refused('다른 마운트'))
            with patch.object(sources.subprocess, 'run') as compose, self.assertRaises(Refused):
                sources.provision(Path(directory), scope, 'RAN1', runner=runner,
                    module_loader=Mock(return_value=SimpleNamespace(container_state=lambda name: 'running')))
            compose.assert_not_called()


class LocalNeo4jTargetTests(unittest.TestCase):
    def test_loopback_aliases_and_registered_ports_are_accepted_each_wg(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {}, clear=True):
            root = Path(temporary)
            for wg in bs.TDOC_WGS:
                port = sg.axis.bolt_port(wg)
                sources.require_local_neo4j_target(root, wg)
                for scheme in ('bolt', 'bolt+s', 'bolt+ssc', 'neo4j', 'neo4j+s', 'neo4j+ssc'):
                    for host in ('localhost', 'LOCALHOST', 'localhost.', '127.0.0.1'):
                        for name in ('NEO4J_URI', 'NEO4J_BOLT'):
                            with self.subTest(wg=wg, scheme=scheme, host=host, name=name), \
                                    patch.dict(os.environ, {name: f'{scheme}://{host}:{port}'}, clear=True):
                                sources.require_local_neo4j_target(root, wg)

    def test_foreign_hosts_ports_auth_and_malformed_targets_are_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for wg in bs.TDOC_WGS:
                port = sg.axis.bolt_port(wg)
                cases = (f'bolt://synthetic-remote:{port}', f'bolt://localhost.example:{port}',
                         f'bolt://127.0.0.1.example:{port}', f'bolt://192.0.2.1:{port}',
                         f'bolt://127.0.0.2:{port}', f'bolt://127.1.2.3:{port}', f'bolt://[::1]:{port}',
                         f'bolt://0.0.0.0:{port}', f'bolt://[::]:{port}',
                         f'bolt://localhost:{port + 1}', f'bolt://localhost:0',
                         f'bolt://{secrets.token_urlsafe(12)}:{secrets.token_urlsafe(24)}@localhost:{port}',
                         f'bolt://@localhost:{port}',
                         f'http://localhost:{port}', f'file://localhost:{port}',
                         f'bolt://localhost:{port}/other', f'bolt://localhost:{port}?routing=other',
                         f'bolt://localhost:{port}#other', f'bolt://localhost:{port}\n',
                         f'bolt://[::1:{port}', 'bolt://', 'localhost', f'\x01bolt://localhost:{port}')
                for name in ('NEO4J_URI', 'NEO4J_BOLT'):
                    for value in cases:
                        with self.subTest(wg=wg, name=name, value=value), \
                                patch.dict(os.environ, {name: value}, clear=True), self.assertRaises(Refused):
                            sources.require_local_neo4j_target(root, wg)

    def test_process_and_dotenv_routes_both_stay_local_without_mutation(self):
        wg = 'RAN2'
        local = f'bolt://127.0.0.1:{sg.axis.bolt_port(wg)}'
        remote = f'bolt://synthetic-remote:{sg.axis.bolt_port(wg)}'
        cases = (({}, {}, True), ({}, {'NEO4J_BOLT': local}, True),
                 ({'NEO4J_URI': local}, {'NEO4J_URI': remote}, True),
                 ({'NEO4J_URI': local, 'NEO4J_BOLT': remote}, {}, True),
                 ({}, {'NEO4J_URI': remote}, False),
                 ({'NEO4J_URI': ''}, {'NEO4J_URI': remote}, False),
                 ({'NEO4J_BOLT': remote}, {'NEO4J_URI': local}, False),
                 ({'NEO4J_URI': '', 'NEO4J_BOLT': remote}, {'NEO4J_URI': local}, False),
                 ({'NEO4J_BOLT': local}, {'NEO4J_URI': remote}, False),
                 ({}, {'NEO4J_URI': '\x00' + local}, False))
        for environment, configured, allowed in cases:
            with self.subTest(environment=environment, configured=configured), tempfile.TemporaryDirectory() as temporary, \
                    patch.dict(os.environ, environment, clear=True):
                root = Path(temporary)
                target = root / '.env'
                target.write_text(''.join(f'export {key}="{value}"\n' for key, value in configured.items()))
                before = target.read_bytes()
                if allowed:
                    sources.require_local_neo4j_target(root, wg)
                else:
                    with self.assertRaises(Refused):
                        sources.require_local_neo4j_target(root, wg)
                self.assertEqual(dict(os.environ), environment)
                self.assertEqual(target.read_bytes(), before)

    def test_defaults_and_localhost_aliases_preserve_native_DNS_contract_without_lookup(self):
        with tempfile.TemporaryDirectory() as temporary, \
                patch('socket.getaddrinfo', side_effect=AssertionError('the guard preserves native DNS behavior')) as resolver:
            for wg in bs.TDOC_WGS:
                port = sg.axis.bolt_port(wg)
                environments = ({}, {'NEO4J_URI': f'bolt://localhost:{port}'},
                    {'NEO4J_BOLT': f'neo4j://localhost.:{port}'}, {'NEO4J_URI': f'bolt://127.0.0.1:{port}'})
                for environment in environments:
                    with self.subTest(wg=wg, environment=environment), patch.dict(os.environ, environment, clear=True):
                        sources.require_local_neo4j_target(Path(temporary), wg)
            resolver.assert_not_called()

    def test_uri_credentials_are_refused_without_secret_output(self):
        secret = secrets.token_urlsafe(32)
        value = f'bolt://synthetic:{secret}@localhost:{sg.axis.bolt_port("RAN2")}'
        for configuration_source in ('process', 'dotenv'):
            with self.subTest(source=configuration_source), tempfile.TemporaryDirectory() as temporary, \
                    patch.dict(os.environ, {}, clear=True), redirect_stdout(io.StringIO()) as output, \
                    redirect_stderr(io.StringIO()) as error_output:
                root = Path(temporary)
                if configuration_source == 'process':
                    os.environ['NEO4J_URI'] = value
                else:
                    (root / '.env').write_text(f'NEO4J_BOLT={value}\n')
                with self.assertRaises(Refused) as error:
                    sources.require_local_neo4j_target(root, 'RAN2')
                self.assertNotIn(secret, str(error.exception))
                self.assertEqual(output.getvalue(), '')
                self.assertEqual(error_output.getvalue(), '')


class DocumentVectorSampleTests(unittest.TestCase):
    def setUp(self):
        self.encoder = SimpleNamespace(dim=2, key='synthetic-local', model='synthetic/model', revision='a' * 40)

    def check_samples(self, samples, stored, output):
        with patch('common.embedding_registry.encoder_for', return_value=self.encoder) as lookup, \
                patch('common.embedding_registry.embed_local', side_effect=output) as embed:
            result = sources.verify_document_vector_samples('synthetic_chunks', samples, stored)
        lookup.assert_called_once_with('synthetic_chunks')
        return result, embed

    def test_exact_document_inputs_and_registered_model_are_recorded_for_each_sample(self):
        samples = {17: '  original document input  ', 23: 'second native input'}
        result, embed = self.check_samples(samples, {17: [1.0, 1e-8], 23: [0.0, 1.0]},
                                          [[[1.0, 0.0]], [[0.0, 1.0]]])
        self.assertEqual([row['point_id'] for row in result], [17, 23])
        self.assertEqual(result[0]['input_sha256'], sources.hashlib.sha256(samples[17].encode()).hexdigest())
        self.assertEqual(result[0]['revision'], self.encoder.revision)
        self.assertEqual(result[0]['model'], self.encoder.model)
        self.assertEqual(result[0]['cosine_tolerance'], 2 * (2 ** -23))
        self.assertEqual(embed.call_count, 2)
        self.assertEqual(embed.call_args_list[0].args, (self.encoder, [samples[17]]))
        self.assertEqual(embed.call_args_list[0].kwargs, {'batch_size': 1, 'input_kind': 'document'})

    def test_different_finite_unit_vector_is_rejected_despite_matching_id_and_body(self):
        for vector in ([0.0, 1.0], [-1.0, 0.0]):
            with self.subTest(vector=vector), self.assertRaisesRegex(Refused, '저장 벡터가 다르다'):
                self.check_samples({17: 'actual document'}, {17: vector}, [[[1.0, 0.0]]])

    def test_missing_or_invalid_stored_vector_is_rejected_before_model_execution(self):
        cases = [({}, {}), ({17: ''}, {17: [1.0, 0.0]}), ({17: 'input'}, {}),
                 *[({17: 'input'}, {17: vector}) for vector in
                   (None, [1.0], [0.0, 0.0], [float('nan'), 1.0], [float('inf'), 0.0], [True, 0.0])]]
        for samples, stored in cases:
            with self.subTest(stored=stored), patch('common.embedding_registry.encoder_for', return_value=self.encoder), \
                    patch('common.embedding_registry.embed_local') as embed, self.assertRaises(Refused):
                sources.verify_document_vector_samples('synthetic_chunks', samples, stored)
            embed.assert_not_called()

    def test_invalid_reencoded_cardinality_and_vector_are_rejected(self):
        for result in (None, [], [[1.0, 0.0], [1.0, 0.0]], [[0.0, 0.0]], [[1.0]],
                       [[float('nan'), 0.0]], [[float('inf'), 1.0]], [[True, 0.0]]):
            with self.subTest(result=result), self.assertRaises(Refused):
                self.check_samples({17: 'actual document'}, {17: [1.0, 0.0]}, [result])

    def test_dense_collection_rejects_wrong_dimension_distance_and_named_vectors(self):
        for config in (SimpleNamespace(size=3, distance='Cosine'),
                       SimpleNamespace(size=2, distance='Dot'),
                       {'body': SimpleNamespace(size=2, distance='Cosine')}, None):
            client = SimpleNamespace(get_collection=lambda *_: SimpleNamespace(
                config=SimpleNamespace(params=SimpleNamespace(vectors=config))))
            with self.subTest(config=config), patch('common.embedding_registry.encoder_for', return_value=self.encoder), \
                    self.assertRaisesRegex(Refused, '차원·거리'):
                sources.verify_dense_collection(client, 'synthetic_chunks')

    def test_geometry_rejects_missing_nonfinite_zero_and_nonunit_dense_vectors(self):
        self.assertTrue(sources.valid_dense_vector([1.0, 0.0], 2, normalized=True))
        for vector in (None, {}, [1.0], [0.0, 0.0], [2.0, 0.0], [True, 0.0],
                       [float('nan'), 1.0], [float('inf'), 0.0], [10 ** 1000, 0.0]):
            with self.subTest(vector=repr(vector)[:40]):
                self.assertFalse(sources.valid_dense_vector(vector, 2, normalized=True))

    def test_ts_and_tr_sample_reencoding_uses_actual_stored_vectors_and_native_trim_each_wg(self):
        from qdrant_client import QdrantClient, models
        for wg in ('ran1', 'ran2', 'ran3', 'ran4', 'ran5'):
            for kind in ('ts', 'tr'):
                with self.subTest(wg=wg, kind=kind):
                    collection = f'{wg}_{kind}_sections'
                    client = QdrantClient(location=':memory:')
                    try:
                        client.create_collection(collection, vectors_config=models.VectorParams(
                            size=2, distance=models.Distance.COSINE))
                        docs = [{'chunks': [{'chunkId': 'first', 'text': '  native input  '}]},
                                {'chunks': [{'chunkId': 'second', 'text': '\nsecond input\n'}]}]
                        ids = {'first': 17, 'second': 23}
                        client.upsert(collection, points=[models.PointStruct(id=17, vector=[1.0, 0.0]),
                                                          models.PointStruct(id=23, vector=[0.0, 1.0])])
                        with patch('common.embedding_registry.encoder_for', return_value=self.encoder), \
                                patch('common.embedding_registry.embed_local', side_effect=[[[1.0, 0.0]], [[0.0, 1.0]]]) as embed:
                            result = sources.verify_selected_spec_vectors(client, collection, docs, ids.__getitem__)
                        self.assertEqual([row['point_id'] for row in result], [17, 23])
                        self.assertEqual([call.args[1] for call in embed.call_args_list],
                                         [['native input'], ['second input']])
                        # Correct payload/IDs and a finite unit vector from another
                        # document must still fail the same-input comparison.
                        client.upsert(collection, points=[models.PointStruct(id=17, vector=[0.0, 1.0])])
                        with patch('common.embedding_registry.encoder_for', return_value=self.encoder), \
                                patch('common.embedding_registry.embed_local', return_value=[[1.0, 0.0]]), \
                                self.assertRaisesRegex(Refused, '저장 벡터가 다르다'):
                            sources.verify_selected_spec_vectors(client, collection, docs, ids.__getitem__)
                    finally:
                        client.close()

    def test_selected_spec_missing_or_duplicate_points_fail_before_reencoding(self):
        docs = [{'chunks': [{'chunkId': 'first', 'text': 'input'}]}]
        point = SimpleNamespace(id=17, vector=[1.0, 0.0])
        for points in ([], [point, point], [SimpleNamespace(id=18, vector=[1.0, 0.0])]):
            with self.subTest(points=points), patch('common.embedding_registry.embed_local') as embed, \
                    self.assertRaises(Refused):
                client = SimpleNamespace(retrieve=Mock(return_value=points))
                sources.verify_selected_spec_vectors(client, 'synthetic', docs, lambda _: 17)
            embed.assert_not_called()

    def test_ts_and_tr_inventory_checks_every_stored_vector_and_repeated_cursor_each_wg(self):
        for kind in ('TS', 'TR'):
            for wg in ('ran1', 'ran2', 'ran3', 'ran4', 'ran5'):
                with self.subTest(kind=kind, wg=wg):
                    chunk = {'chunkId': '38.900-1-001', 'text': 'actual body', 'sectionId': '38.900-1',
                             'sectionNumber': '1', 'sectionTitle': 'Scope', 'level': 1,
                             'chunkIndex': 1, 'totalChunks': 1}
                    document = {'release': 'Rel-18', 'sourceFiles': ['actual.docx'], 'chunks': [chunk]}
                    if kind == 'TS':
                        chunk['specNumber'] = document['specNumber'] = '38.900'
                        payload = {**chunk, 'parentSectionId': '',
                                   **bounded_ts.release_payload(document, '18.0.0')}
                        check = lambda client: bounded_ts.verify_vector_inventory(
                            client, wg + '_ts_sections', [document], {'38.900': '18.0.0'}, lambda _: 17)
                    else:
                        chunk['trNumber'] = document['trNumber'] = '38.900'
                        document['trVersion'] = '18.0.0'
                        payload = {**chunk, **bounded_tr.release_payload(document)}
                        check = lambda client: bounded_tr.verify_vector_inventory(
                            client, wg + '_tr_sections', [document], lambda _: 17)
                    point = SimpleNamespace(id=17, payload=payload, vector=[1.0, 0.0])
                    client = SimpleNamespace(
                        count=lambda *_, **__: SimpleNamespace(count=1),
                        get_collection=lambda *_: SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
                            vectors=SimpleNamespace(size=2, distance='Cosine')))),
                        scroll=Mock(return_value=([point], None)))
                    with patch('common.embedding_registry.encoder_for', return_value=self.encoder):
                        self.assertEqual(check(client), {chunk['chunkId']})
                        self.assertTrue(client.scroll.call_args.kwargs['with_vectors'])
                        for invalid in (None, [0.0, 0.0], [2.0, 0.0], [1.0], {'body': [1.0, 0.0]},
                                        [float('nan'), 1.0], [float('inf'), 0.0]):
                            point.vector = invalid
                            with self.subTest(invalid=invalid), self.assertRaisesRegex(Refused, '저장 .* 벡터'):
                                check(client)
                        point.vector = [1.0, 0.0]
                        client.scroll.side_effect = [([point], 'repeated'), ([], 'repeated')]
                        with self.assertRaisesRegex(Refused, '페이지 커서가 반복'):
                            check(client)


if __name__ == '__main__':
    unittest.main()
