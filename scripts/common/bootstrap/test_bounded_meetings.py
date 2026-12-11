#!/usr/bin/env python3
"""선택 회의 DAG의 자료 신원·범위·KG/VDB 연결 거절 조건을 검사한다.

Spec: docs/common/process/internal_install_guide.md 회의 자료 선택 구축.
Ontology: TDoc 목록 신원, 회의 연결, 실제 본문 청크와 벡터 payload 대조.
Cycle: 합성 회의 seed·파일·manifest → 실제 계약 함수 → 정상·변조 검사.
배경: 전체 WG 자료나 다른 회의가 제한 구축에 조용히 섞이지 않도록 한다.
사용: python3 -m unittest discover -s scripts/common/bootstrap -p test_bounded_meetings.py
LLM 호출: 없음. DB·모델·네트워크 없이 임시 디렉토리만 사용한다.
"""
import copy
from contextlib import contextmanager
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import bounded_meetings as m


class MeetingContractTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.scope = self.make_scope('RAN1', ['TSGR1_115'])

    def write(self, path, text='fixture'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def make_scope(self, wg, folders, *, bounds=None, seed=None):
        scope = {'build_mode': 'bounded', 'full': False, 'wgs': [wg],
            'requested': {wg: bounds}, 'meetings': {wg: folders},
            'selection': {'data_kinds': ['tdoc'], 'specs': {}, 'releases': [], 'mail': None},
            'company_min_tdocs': 1}
        if bounds is None:
            scope['meeting_filters'] = {wg: {'include': folders}}
        scope['namespace'] = m.bs.selection_digest(scope)[:16]
        seed_path = self.root / m.sg.seed_store(m.MEETING_SEED, wg).relative_to(m.sg.PROJECT_ROOT)
        self.write(seed_path, '\n'.join(seed or folders) + '\n')
        listing = m.paths(self.root, scope, wg)['source'] / 'meeting_list.txt'
        self.write(listing, '\n'.join(folders) + '\n')
        scope['written'] = {listing.relative_to(self.root).as_posix(): m.file_hash(listing)}
        return scope

    def snapshot(self, scope=None):
        scope = scope or self.scope
        wg = scope['wgs'][0]
        paths = m.paths(self.root, scope, wg)
        for folder in scope['meetings'][wg]:
            self.write(paths['source'] / folder / 'R1-260001.zip', 'raw source')
        receipt = paths['urls'] / 'downloads.json'
        m.save_json(self.root, receipt, {'scope': {'excluded_by_normalizer': [],
            'official_inventory': {'placeholder_aliases': []}}})
        source = {'schema': 1, 'wg': wg, 'scope_digest': m.bs.selection_digest(scope),
            'meetings': scope['meetings'][wg], 'files': {**m.corpus_inventory(self.root, scope, wg, derived=False),
                **m.file_manifest(self.root, [receipt])},
            'download_receipt': receipt.relative_to(self.root).as_posix()}
        m.save_json(self.root, paths['work'] / 'source-manifest.json', source)
        return paths, source

    def test_all_wgs_preserve_exact_meeting_folder_names(self):
        for number in range(1, 6):
            wg = f'RAN{number}'
            folders = [f'TSGR{number}_115-e', f'TSGR{number}_115bis']
            if number == 5:
                folders.append('TSGR5__116_NewYork')
            scope = self.make_scope(wg, folders)
            with self.subTest(wg=wg):
                self.assertEqual(m.selected_folders(self.root, scope, wg), folders)
                self.assertEqual(m.preflight(self.root, scope, wg)['validation_scope'], 'selected_meeting_TDocs')

    def test_closed_range_keeps_all_real_aliases_inside_bounds(self):
        folders = ['TSGR1_115-e', 'TSGR1_115bis', 'TSGR1_116']
        scope = self.make_scope('RAN1', folders, bounds=[115, 116],
            seed=['TSGR1_114', *folders, 'TSGR1_117'])
        self.assertEqual(m.selected_folders(self.root, scope, 'RAN1'), folders)

    def test_saved_scope_with_duplicate_or_unprocessable_meetings_is_refused(self):
        for folders in (['TSGR1_115', 'TSGR1_115-e'], ['TSGR1_115-cancelled']):
            with self.subTest(folders=folders):
                scope = self.make_scope('RAN1', folders)
                with self.assertRaisesRegex(m.Refused, '정규 회의'):
                    m.selected_folders(self.root, scope, 'RAN1')

    def test_seed_change_or_prepared_list_change_is_rejected(self):
        path = m.paths(self.root, self.scope, 'RAN1')['source'] / 'meeting_list.txt'
        self.write(path, 'TSGR1_116\n')
        with self.assertRaises(m.Refused):
            m.selected_folders(self.root, self.scope, 'RAN1')
        self.scope = self.make_scope('RAN1', ['TSGR1_115'])
        seed = self.root / m.sg.seed_store(m.MEETING_SEED, 'RAN1').relative_to(m.sg.PROJECT_ROOT)
        self.write(seed, 'TSGR1_116\n')
        with self.assertRaises((m.Refused, ValueError)):
            m.selected_folders(self.root, self.scope, 'RAN1')

    def test_original_seed_sha_is_preserved_after_preflight(self):
        result = m.preflight(self.root, self.scope, 'RAN1')
        receipt = m.paths(self.root, self.scope, 'RAN1')['work'] / 'receipts/preflight.json'
        m.save_json(self.root, receipt, {'scope_digest': m.bs.selection_digest(self.scope), 'wg': 'RAN1',
                                       'result': result})
        seed = self.root / m.sg.seed_store(m.MEETING_SEED, 'RAN1').relative_to(m.sg.PROJECT_ROOT)
        self.write(seed, 'TSGR1_115\nTSGR1_116\n')
        with self.assertRaisesRegex(m.Refused, 'seed의 SHA'):
            m.selected_folders(self.root, self.scope, 'RAN1')

    def test_fresh_workspace_preserves_existing_files_by_refusing(self):
        m.require_empty_workspace(self.root, self.scope)
        locations = m.paths(self.root, self.scope, 'RAN1')
        original = self.write(locations['source'] / 'TSGR1_115/old.zip')
        with self.assertRaises(m.Refused):
            m.require_empty_workspace(self.root, self.scope)
        self.assertTrue(original.exists())

    def test_source_manifest_rejects_additions_changes_and_outside_meetings(self):
        paths, document = self.snapshot()
        self.assertEqual(m.source_manifest(self.root, self.scope, 'RAN1'), document)
        extra = self.write(paths['source'] / 'TSGR1_115/extra.zip')
        with self.assertRaises(m.Refused):
            m.source_manifest(self.root, self.scope, 'RAN1')
        extra.unlink()
        original = paths['source'] / 'TSGR1_115/R1-260001.zip'
        self.write(original, 'changed source')
        with self.assertRaises(m.Refused):
            m.source_manifest(self.root, self.scope, 'RAN1')
        self.write(original, 'raw source')
        outside = self.write(paths['source'] / 'TSGR1_116/elsewhere.zip')
        with self.assertRaises(m.Refused):
            m.corpus_inventory(self.root, self.scope, 'RAN1')
        outside.unlink()

    def test_derived_manifest_rejects_changed_or_outside_body(self):
        paths, source = self.snapshot()
        body = self.write(paths['derived'] / 'TSGR1_115/TDocs/R1-260001.docx')
        document = {**source, 'files': {**source['files'], **m.corpus_inventory(self.root, self.scope, 'RAN1')}}
        m.save_json(self.root, paths['work'] / 'body-manifest.json', document)
        self.assertEqual(m.body_manifest(self.root, self.scope, 'RAN1'), document)
        self.write(body, 'changed body')
        with self.assertRaises(m.Refused):
            m.body_manifest(self.root, self.scope, 'RAN1')

    def test_symlink_is_refused_without_reading_its_target(self):
        paths = m.paths(self.root, self.scope, 'RAN1')
        outside = self.root.parent / 'outside-bounded-fixture'
        (paths['source'] / 'TSGR1_115').mkdir()
        (paths['source'] / 'TSGR1_115/link').symlink_to(outside)
        with self.assertRaises(m.Refused):
            m.corpus_inventory(self.root, self.scope, 'RAN1')

    def test_optional_spec_titles_do_not_invent_a_title(self):
        result = m.prepare_optional_titles(self.root, self.scope, 'RAN1')
        self.assertEqual(result['title_collection'], 'not_requested')
        self.assertFalse(result['fabricated_titles'])
        self.assertEqual(m.read_json(self.root, self.root / result['path'])['specs'], {})
        self.assertFalse(m.prepare_optional_titles(self.root, self.scope, 'RAN1')['created'])

    def test_input_company_minimum_is_forwarded_and_final_report_is_optional(self):
        preparer = SimpleNamespace(prepare_meetings=lambda *args, **kwargs: {
            'meetings': [{'folder': 'TSGR1_115'}], 'outputs': []})
        for minimum in (1, 10):
            scope = copy.deepcopy(self.scope)
            scope['company_min_tdocs'] = minimum
            scope['namespace'] = m.bs.selection_digest(scope)[:16]
            with self.subTest(minimum=minimum), patch.object(m, 'body_manifest'), \
                    patch.object(m, 'effective_folders', return_value=['TSGR1_115']), \
                    patch.object(m, 'load_module', return_value=preparer), patch.object(m, 'run_cli') as cli:
                result = m.inputs(self.root, scope, 'RAN1')
            self.assertFalse(result['final_report_required'])
            self.assertEqual(cli.call_args.args[-2:], ('--min-company-tdocs', str(minimum)))

    def test_disk_refusal_happens_before_download(self):
        import resource_budget
        with patch.object(m, 'url_contract', return_value=([], {})), \
                patch.object(resource_budget.DiskBudget, 'check', return_value={'state': 'blocked'}), \
                patch.object(m, 'run_cli') as cli:
            with self.assertRaises(m.Refused):
                m.download(self.root, self.scope, 'RAN1')
        cli.assert_not_called()

    def test_media_uses_one_worker_for_every_selected_meeting_and_wg(self):
        scripts = ('04_enhance_figures.py', '05_enhance_equations.py',
                   '06_update_chunks.py', '07_rechunk_all.py')
        for number in range(1, 6):
            wg = f'RAN{number}'
            scope = self.make_scope(wg, [f'TSGR{number}_115-e', f'TSGR{number}_115bis'])
            meetings = [f'{wg}#115', f'{wg}#115bis']
            with self.subTest(wg=wg), patch.object(m, 'metadata_manifest'), \
                    patch.object(m, 'parsed_meetings', return_value=meetings), \
                    patch.object(m, 'run_cli') as cli:
                result = m.media(self.root, scope, wg)
            expected = []
            for meeting in meetings:
                for script in scripts:
                    args = (self.root, m.formal(wg) / 'phase-6/tdoc-parser' / script,
                            '--wg', wg, '--meeting', meeting, '--workers', '1')
                    if script != '07_rechunk_all.py':
                        args += ('--resume',)
                    expected.append(args)
            self.assertEqual([call.args for call in cli.call_args_list], expected)
            self.assertEqual(result['meetings'], meetings)

    def test_kg_requires_list_identity_and_only_allows_physical_parser_backfill(self):
        expected = [{'@id': 'tdoc:R1-260001', 'tdoc:tdocNumber': 'R1-260001',
                     'presentedAt': 'tdoc:meeting/RAN1_115'}]
        row = {'id': 'tdoc:R1-260001', 'number': 'R1-260001', 'meeting': 'tdoc:meeting/RAN1_115'}
        options = {'expected_meetings': {'RAN1#115'}, 'physical_tdocs': {'R1-260002'}}
        m.verify_kg_rows(expected, [row], **options)
        for actual in ([], [row, row], [{**row, 'meeting': 'tdoc:meeting/RAN1_116'}]):
            with self.subTest(actual=actual), self.assertRaises(m.Refused):
                m.verify_kg_rows(expected, actual, **options)
        extra = {'id': 'tdoc:R1-260002', 'number': 'R1-260002', 'meeting': 'tdoc:meeting/RAN1_115',
                 'canonical_meeting': 'RAN1#115', 'created_by': 'phase-6-backfill'}
        m.verify_kg_rows(expected, [row, extra], **options)
        with self.assertRaises(m.Refused):
            m.verify_kg_rows(expected, [row, {**extra, 'created_by': None}], **options)

    def test_vector_payload_must_match_exact_frozen_input_and_not_duplicate(self):
        row = {'chunkId': 'R1-260001_0', 'tdocNumber': 'R1-260001', 'meetingId': 'RAN1#115',
               'content': 'actual body', 'chunkIndex': 0, 'sectionTitle': 'Scope'}
        point = SimpleNamespace(payload=copy.deepcopy(row), vector=[1.0, 0.0])
        seen = set()
        m.verify_vector_rows([row], [point], seen, dimension=2)
        self.assertEqual(seen, {row['chunkId']})
        with self.assertRaises(m.Refused):
            m.verify_vector_rows([row], [point], seen, dimension=2)
        for field in row:
            with self.subTest(field=field), self.assertRaises(m.Refused):
                m.verify_vector_rows([row], [SimpleNamespace(payload={**row, field: 'changed'},
                    vector=[1.0, 0.0])], set(), dimension=2)

    def test_all_stored_vectors_require_registered_dimension_and_unit_norm(self):
        row = {'chunkId': 'R1-260001_0', 'tdocNumber': 'R1-260001', 'meetingId': 'RAN1#115',
               'content': 'actual body', 'chunkIndex': 0, 'sectionTitle': 'Scope'}
        for vector in (None, [], [1.0], [True, 0.0], [float('nan'), 0.0],
                       [float('inf'), 0.0], [0.0, 0.0], [2.0, 0.0], {'dense': [1.0, 0.0]}):
            with self.subTest(vector=vector), self.assertRaises(m.Refused):
                m.verify_vector_rows([row], [SimpleNamespace(payload=row, vector=vector)], set(), dimension=2)
        # float32 단위 벡터의 반올림 오차는 허용한다.
        m.verify_vector_rows([row], [SimpleNamespace(payload=row, vector=[0.70710677, 0.70710677])],
                             set(), dimension=2)

    def test_connected_shacl_rejects_empty_documents_before_shape_execution(self):
        for documents in ([], [{'@graph': []}], [{'@graph': [{'@type': 'tdoc:Meeting'}]}]):
            with self.subTest(documents=documents), self.assertRaises(m.Refused):
                m.validate_connected_documents(self.root, documents)

    def test_vector_point_id_and_metadata_match_original_input(self):
        row = {'chunkId': 'R1-260001_0', 'tdocNumber': 'R1-260001', 'meetingId': 'RAN1#115',
               'content': 'actual body', 'chunkIndex': 0, 'sectionTitle': 'Scope', 'source': ['Fixture company']}
        m.verify_vector_rows({row['chunkId']: row}, [SimpleNamespace(id=17, payload=row, vector=[1.0, 0.0])],
                             set(), dimension=2, expected_ids={row['chunkId']: 17})
        with self.assertRaises(m.Refused):
            m.verify_vector_rows([row], [SimpleNamespace(id=18, payload=row, vector=[1.0, 0.0])],
                                 set(), dimension=2, expected_ids={row['chunkId']: 17})
        with self.assertRaises(m.Refused):
            m.verify_vector_rows([row], [SimpleNamespace(payload={**row, 'source': ['Other company']},
                vector=[1.0, 0.0])], set(), dimension=2)

    def test_document_meeting_membership_is_checked_even_when_graph_would_match_it(self):
        meeting = {'@id': 'tdoc:meeting/RAN1_115', '@type': 'tdoc:Meeting',
                   'tdoc:canonicalMeetingNumber': 'RAN1#115'}
        tdoc = {'@id': 'tdoc:R1-260001', '@type': 'tdoc:Tdoc', 'tdoc:tdocNumber': 'R1-260001',
                'presentedAt': meeting['@id']}
        documents = [{'@graph': [meeting, tdoc]}]
        self.assertEqual(m.verify_document_meetings(documents, {'RAN1#115'}), [tdoc])
        for rows in ([meeting, {**tdoc, 'presentedAt': 'tdoc:meeting/RAN1_116'}],
                     [{**meeting, 'tdoc:canonicalMeetingNumber': 'RAN1#116'}, tdoc],
                     [meeting, meeting, tdoc]):
            with self.subTest(rows=rows), self.assertRaises(m.Refused):
                m.verify_document_meetings([{'@graph': rows}], {'RAN1#115'})

    @contextmanager
    def cumulative_cq_fixture(self, chunks=None, *, vector_config=None):
        chunks = chunks or [{'chunkId': 'R1-260001_0', 'tdocNumber': 'R1-260001', 'meetingId': 'RAN1#115',
            'content': ' \nActual fixture body \n', 'chunkIndex': 0, 'sectionTitle': 'Scope', 'source': ['Fixture']}]
        meetings = sorted({row['meetingId'] for row in chunks})
        tdocs = {row['tdocNumber']: row for row in chunks}
        def meeting_id(meeting):
            return 'tdoc:meeting/' + meeting.replace('#', '_')
        documents = [{'@graph': [
            *({'@id': meeting_id(meeting), '@type': 'tdoc:Meeting',
               'tdoc:canonicalMeetingNumber': meeting} for meeting in meetings),
            *({'@id': 'tdoc:' + number, '@type': 'tdoc:Tdoc', 'tdoc:tdocNumber': number,
               'presentedAt': meeting_id(row['meetingId'])} for number, row in tdocs.items())]}]
        actual = [{'id': 'tdoc:' + number, 'number': number, 'meeting': meeting_id(row['meetingId']),
                   'canonical_meeting': row['meetingId'], 'created_by': None} for number, row in tdocs.items()]
        driver = MagicMock()
        driver.__enter__.return_value = driver
        session = driver.session.return_value.__enter__.return_value
        session.execute_read.return_value = actual
        client = MagicMock()
        client.get_collection.return_value.config.params.vectors = (
            vector_config if vector_config is not None else SimpleNamespace(size=2, distance='Cosine'))
        ids = {(row['tdocNumber'], row['chunkIndex']): 17 + index for index, row in enumerate(chunks)}
        points = [SimpleNamespace(id=ids[(row['tdocNumber'], row['chunkIndex'])], payload=row,
                                  vector=[1.0, 0.0]) for row in chunks]
        pages = [(points, None)]
        def result(name):
            return SimpleNamespace(cq_id=name, passed=True, value=1, detail='fixture')
        validator = MagicMock()
        validator.__enter__.return_value = validator
        for name in ('_cq_k1', '_cq_k2', '_cq_k4', '_cq_k5'):
            getattr(validator, name).return_value = result(name)
        validator.run_vdb_validation.return_value = [result('V' + str(index)) for index in range(1, 5)]
        searcher = MagicMock()
        searcher.search.side_effect = lambda query, **kwargs: [next(
            {'meetingId': row['meetingId'], 'tdocNumber': row['tdocNumber']}
            for row in chunks if row['meetingId'] == kwargs['meeting_id_filter'])]
        modules = {'bounded_meeting_cq': SimpleNamespace(PostValidator=lambda *args: validator),
            'bounded_meeting_cq_loader': SimpleNamespace(generate_point_id=lambda *args: ids[args]),
            'bounded_meeting_search': SimpleNamespace(Config=lambda **args: args, SearchClient=lambda config: searcher)}
        checkpoints = SimpleNamespace(neo4j_checkpoint=lambda wg: {'database_id': 'fixture'},
            qdrant_checkpoint=lambda: {'ran1_tdoc_chunks': {'points': len(points)}})
        identities = SimpleNamespace(normalize_meeting_id=lambda folder, **kwargs: folder.replace('TSGR1_', 'RAN1#'),
                                     canonicalize_meeting_id=lambda name, **kwargs: name)
        encoder = SimpleNamespace(dim=2, key='fixture', model='local-fixture', revision='fixture-revision')
        def run():
            client.scroll.side_effect = list(pages)
            return m.validate_cumulative_tdocs(self.root, 'RAN1', documents, chunks,
                [meeting.replace('RAN1#', 'TSGR1_') for meeting in meetings], meetings)
        with patch('neo4j.GraphDatabase.driver', return_value=driver), \
                patch('qdrant_client.QdrantClient', return_value=client), \
                patch('common.credentials.neo4j_auth', return_value=('fixture', 'fixture')), \
                patch.object(m, 'normalizer', return_value=identities), \
                patch.object(m, 'load_module', side_effect=lambda relative, name: modules[name]), \
                patch('common.embedding_registry.encoder_for', return_value=encoder), \
                patch('common.embedding_registry.embed_local', return_value=[[1.0, 0.0]]) as embed, \
                patch.dict('sys.modules', {'run_bootstrap': checkpoints}):
            yield SimpleNamespace(run=run, chunks=chunks, points=points, pages=pages, encoder=encoder,
                                  client=client, searcher=searcher, validator=validator, embed=embed)

    def test_cumulative_cq_orchestration_reuses_selected_checks_and_closes_clients(self):
        with self.cumulative_cq_fixture() as fixture:
            report = fixture.run()
            self.assertTrue(report['passed'])
            self.assertEqual(len(report['questions']), 8)
            self.assertFalse(report['full_corpus_CQ_executed'])
            self.assertFalse(report['resolution_CQ_executed'])
            self.assertEqual(report['vector_chunks'], 1)
            self.assertEqual(report['stored_vector_dimension'], 2)
            self.assertEqual([row['point_id'] for row in report['document_vector_samples']], [17])
            fixture.embed.assert_called_once_with(fixture.encoder, [fixture.chunks[0]['content']],
                                                 batch_size=1, input_kind='document')
            fixture.client.scroll.assert_called_once_with(collection_name='ran1_tdoc_chunks', limit=256,
                offset=None, with_payload=True, with_vectors=True)
            fixture.client.close.assert_called_once()
            fixture.searcher.close.assert_called_once()
            fixture.validator._cq_k3.assert_not_called()

    def test_cumulative_cq_rejects_collection_configuration_before_reading_vectors(self):
        for config in (SimpleNamespace(size=3, distance='Cosine'), SimpleNamespace(size=2, distance='Dot'),
                       {'named': SimpleNamespace(size=2, distance='Cosine')}):
            with self.subTest(config=config), self.cumulative_cq_fixture(vector_config=config) as fixture:
                with self.assertRaisesRegex(m.Refused, '벡터 차원·거리'):
                    fixture.run()
                fixture.client.close.assert_called_once()
                fixture.client.scroll.assert_not_called()
                fixture.embed.assert_not_called()

    def test_cumulative_cq_rejects_wrong_unit_vector_and_rechecks_on_resume(self):
        with self.cumulative_cq_fixture() as fixture:
            fixture.points[0].vector = [0.0, 1.0]
            with self.assertRaisesRegex(m.Refused, '등록 문서 인코더와 저장 벡터'):
                fixture.run()
            fixture.client.close.assert_called_once()
            fixture.searcher.search.assert_not_called()
            fixture.points[0].vector = [1.0, 0.0]
            self.assertTrue(fixture.run()['passed'])
            self.assertEqual(fixture.embed.call_count, 2)
            self.assertEqual(fixture.client.close.call_count, 2)

    def test_cumulative_cq_checks_old_and_added_tdocs_in_bounded_pages(self):
        chunks = [
            {'chunkId': 'old_0', 'tdocNumber': 'old', 'meetingId': 'RAN1#115', 'content': ' old body ',
             'chunkIndex': 0, 'sectionTitle': 'Old'},
            {'chunkId': 'old_1', 'tdocNumber': 'old', 'meetingId': 'RAN1#115', 'content': 'old second body',
             'chunkIndex': 1, 'sectionTitle': 'Old second'},
            {'chunkId': 'new_0', 'tdocNumber': 'new', 'meetingId': 'RAN1#116', 'content': '\nnew body\n',
             'chunkIndex': 0, 'sectionTitle': 'New'}]
        with self.cumulative_cq_fixture(chunks) as fixture:
            fixture.pages[:] = [(fixture.points[:2], 19), (fixture.points[2:], None)]
            fixture.points[0].vector = [0.0, 1.0]
            with self.assertRaisesRegex(m.Refused, '등록 문서 인코더와 저장 벡터'):
                fixture.run()
            fixture.points[0].vector = [1.0, 0.0]
            fixture.embed.reset_mock()
            report = fixture.run()
            self.assertEqual(report['meetings'], ['RAN1#115', 'RAN1#116'])
            self.assertEqual(report['vector_chunks'], 3)
            self.assertEqual([row['point_id'] for row in report['document_vector_samples']], [17, 19])
            self.assertEqual([call.args[1] for call in fixture.embed.call_args_list],
                             [[' old body '], ['\nnew body\n']])
            self.assertTrue(all(call.kwargs['limit'] == 256 and call.kwargs['with_vectors']
                                for call in fixture.client.scroll.call_args_list))
            # 대표 이외의 청크도 올바른 payload만으로 잘못된 벡터를 통과시키지 않는다.
            fixture.points[1].vector = [0.0, 0.0]
            with self.assertRaisesRegex(m.Refused, '단위 norm'):
                fixture.run()


if __name__ == '__main__':
    unittest.main()
