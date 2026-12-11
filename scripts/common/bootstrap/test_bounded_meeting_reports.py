#!/usr/bin/env python3
"""선택 회의록의 원문 경계·native 결정 신원·재개 거절 조건을 검사한다.

Spec: docs/common/process/internal_install_guide.md 자료별 선택 구축.
Ontology: 실제 목록의 Meeting/Tdoc와 원래 Phase-2 Resolution 투영.
Cycle: 작은 합성 원문·공식 목록 대역 → 선택·SHA·native 함수 계약 → 변조 거절.
배경: 회의록 단독 구축이 일반 TDoc 본문이나 선택 밖 회의를 소비하지 않도록 한다.
사용: python3 -m unittest discover -s scripts/common/bootstrap -p test_bounded_meeting_reports.py
LLM·DB·모델·네트워크 호출: 없음. native 순수 함수를 AST로 분리해 직접 비교한다.
"""
from __future__ import annotations

import ast
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import copy
import io
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

import bounded_meeting_reports as m
from common import resolution_vectors as native_vectors


def native_functions(wg, names, *, ran1=False):
    """실제 native 함수 AST만 실행한다. 모델·parser 의존성과 실행 진입점은 열지 않는다."""
    source = m.ROOT / m.formal(wg) / 'phase-2' / (
        'ontology/01_generate_jsonld.py' if ran1 else 'report-parser/01_parse_all.py')
    tree = ast.parse(source.read_text(encoding='utf-8'), filename=str(source))
    selected = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    if {node.name for node in selected} != set(names):
        raise AssertionError('native 함수 이름이 바뀌었다: ' + wg)
    namespace = {'re': re, 'Path': Path, 'CONTEXT': {}}
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'JSONLD_FILES' for t in node.targets):
            namespace['JSONLD_FILES'] = ast.literal_eval(node.value)
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(source), 'exec'), namespace)
    return SimpleNamespace(**{name: namespace[name] for name in names})


def native_metadata_loader(wg, names, **namespace):
    filename = '02_load_roles.py' if wg == 'RAN1' else '01_load_decisions.py'
    source = m.ROOT / m.formal(wg) / 'phase-2/neo4j' / filename
    tree = ast.parse(source.read_text(encoding='utf-8'), filename=str(source))
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
    if {node.name for node in functions} != set(names):
        raise AssertionError('native metadata loader 함수 이름이 바뀌었다')
    namespace.setdefault('CompanyResolver', object)
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), namespace)
    return SimpleNamespace(**{name: namespace[name] for name in names})


def metadata(wg='RAN2', number='115-e'):
    meeting = 'tdoc:meeting/' + wg + '_' + number
    tdoc = f'R{wg[-1]}-2600001'
    return {'@graph': [
        {'@id': meeting, '@type': 'tdoc:Meeting', 'tdoc:canonicalMeetingNumber': wg + '#115'},
        {'@id': 'tdoc:' + tdoc, '@type': 'tdoc:Tdoc', 'tdoc:tdocNumber': tdoc, 'presentedAt': meeting}]}


def decision(wg='RAN2', *, rid=None):
    return {'decision_id': rid or 'AGR-115-8.1-001', 'agenda_item': '8.1',
            'content': 'The selected technical proposal was agreed.', 'sequence': 1,
            'referenced_tdocs': [f'R{wg[-1]}-2600001', f'R{wg[-1]}-2500999'],
            'session_context': 'First session', 'note': 'Actual source note', 'body_blocks': [7, 11]}


class ReportSelectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.scope = self.make_scope('RAN2', ['TSGR2_115-e'])

    def write(self, path, content='synthetic source'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        return path

    def make_scope(self, wg, folders):
        scope = {'build_mode': 'bounded', 'full': False, 'wgs': [wg],
                 'requested': {wg: None}, 'meetings': {wg: folders},
                 'meeting_filters': {wg: {'include': folders}}, 'company_min_tdocs': 10,
                 'selection': {'data_kinds': ['meetings'], 'specs': {}, 'releases': [], 'mail': None}}
        scope['namespace'] = m.bs.selection_digest(scope)[:16]
        seed = self.root / m.sg.seed_store(m.meetings.MEETING_SEED, wg).relative_to(m.sg.PROJECT_ROOT)
        self.write(seed, '\n'.join(folders) + '\n')
        listing = m.paths(self.root, scope, wg)['source'] / 'meeting_list.txt'
        self.write(listing, '\n'.join(folders) + '\n')
        scope['written'] = {listing.relative_to(self.root).as_posix(): m.file_hash(listing)}
        return scope

    def job(self, name, *, directory='Report', folder='TSGR2_115-e'):
        source = m.paths(self.root, self.scope, 'RAN2')['source'].relative_to(self.root)
        return {'url': 'https://www.3gpp.org/ftp/example/' + folder + '/' + directory + '/' + name,
                'path': (source / folder / directory / name).as_posix()}

    def contract(self):
        return {'excluded_by_normalizer': [], 'official_inventory': {
            'placeholder_aliases': {}, 'special_downloads': {}, 'name_mappings': {}}}

    def recognizer(self):
        def rank(name):
            if 'draft' in name.lower():
                return 1
            if re.search(r'report|minutes|^R2-\d+\.', name, re.I):
                return 3
            return None
        return SimpleNamespace(RANK_PUBLISHED=2, classify=rank,
                               is_report_dir=lambda name: name.lower() in {'report', 'reports'})

    def test_exact_original_folder_and_material_work_paths_all_wgs(self):
        for number in range(1, 6):
            wg = f'RAN{number}'
            for tail in ('115-e', '115bis'):
                with self.subTest(wg=wg, tail=tail):
                    scope = self.make_scope(wg, [f'TSGR{number}_{tail}'])
                    self.assertEqual(m.selected_folders(self.root, scope, wg), scope['meetings'][wg])
                    self.assertEqual(m.paths(self.root, scope, wg)['work'].name, 'meetings')
                    self.assertFalse(m.preflight(self.root, scope, wg)['tdoc_body_download'])

    def test_tdoc_material_cannot_invoke_report_adapter(self):
        scope = copy.deepcopy(self.scope)
        scope['selection']['data_kinds'] = ['tdoc']
        scope['namespace'] = m.bs.selection_digest(scope)[:16]
        with self.assertRaises(m.Refused):
            m.paths(self.root, scope, 'RAN2')

    def test_remote_neo4j_target_stops_all_write_entries_before_readers_and_clients_each_wg(self):
        for number in range(1, 6):
            wg = f'RAN{number}'
            scope = self.make_scope(wg, [f'TSGR{number}_115-e'])
            for configuration_source, host in (('process', 'synthetic-remote'), ('dotenv', 'synthetic-remote'),
                                               ('process', '127.0.0.2'), ('process', '[::1]')):
                with self.subTest(wg=wg, source=configuration_source, host=host), patch.dict(os.environ, {}, clear=True), ExitStack() as stack:
                    target = self.root / '.env'
                    if target.exists():
                        target.unlink()
                    value = f'bolt://{host}:{m.sg.axis.bolt_port(wg)}'
                    if configuration_source == 'process':
                        os.environ['NEO4J_URI'] = value
                    else:
                        target.write_text(f'NEO4J_BOLT={value}\n')
                    before = {path.relative_to(self.root).as_posix(): path.read_bytes()
                              for path in self.root.rglob('*') if path.is_file()}
                    boundaries = [stack.enter_context(patch.object(m, name)) for name in
                        ('selected_folders', 'instance_documents', 'chunk_points', 'native', 'read_metadata_kg', 'read_kg', 'run_cli')]
                    boundaries.append(stack.enter_context(patch.object(m.sources, 'provision')))
                    driver = Mock(side_effect=AssertionError('a client must not be opened'))
                    stack.enter_context(patch.dict(sys.modules, {'neo4j': SimpleNamespace(
                        GraphDatabase=SimpleNamespace(driver=driver))}))
                    for action in (m.preflight, m.provision, m.load, m.embed):
                        with self.assertRaisesRegex(m.Refused, 'Neo4j'):
                            action(self.root, scope, wg)
                    for boundary in [*boundaries, driver]:
                        boundary.assert_not_called()
                    self.assertEqual({path.relative_to(self.root).as_posix(): path.read_bytes()
                                      for path in self.root.rglob('*') if path.is_file()}, before)
            target.unlink(missing_ok=True)

    def test_local_neo4j_aliases_reach_load_boundary_each_wg(self):
        for number in range(1, 6):
            wg = f'RAN{number}'
            scope = self.make_scope(wg, [f'TSGR{number}_115-e'])
            for host in ('localhost', '127.0.0.1'):
                with self.subTest(wg=wg, host=host), \
                        patch.dict(os.environ, {'NEO4J_URI': f'bolt://{host}:{m.sg.axis.bolt_port(wg)}'}, clear=True), \
                        patch.object(m, 'instance_documents', side_effect=RuntimeError('synthetic native input boundary')) as reader, \
                        patch.object(m, 'run_cli') as writer:
                    with self.assertRaisesRegex(RuntimeError, 'synthetic native input boundary'):
                        m.load(self.root, scope, wg)
                    reader.assert_called_once_with(self.root, scope, wg)
                    writer.assert_not_called()

    def test_only_metadata_and_report_candidates_are_downloaded(self):
        jobs = [self.job('TDoc_List_Meeting.xlsx', directory='Docs'),
                self.job('Final_Report_RAN2.zip'), self.job('R2-2600002.zip', directory='Docs'),
                self.job('Draft_Report.docx'), self.job('agenda.pdf'), self.job('unrelated.zip')]
        with patch.object(m, 'native', return_value=self.recognizer()):
            selected = m.selected_jobs(self.root, self.scope, 'RAN2', jobs, self.contract())
        self.assertEqual([row['path'] for row in selected], [jobs[0]['path'], jobs[1]['path']])
        self.assertEqual([row['role'] for row in selected], ['tdoc_list_metadata', 'final_report_candidate'])

    def test_report_selection_requires_both_actual_metadata_and_report(self):
        for jobs in ([self.job('Final_Report.docx')], [self.job('TDoc_List.xlsx', directory='Docs')]):
            with self.subTest(jobs=jobs), patch.object(m, 'native', return_value=self.recognizer()), self.assertRaises(m.Refused):
                m.selected_jobs(self.root, self.scope, 'RAN2', jobs, self.contract())

    def test_foreign_meeting_url_is_rejected_before_any_download(self):
        jobs = [self.job('TDoc_List.xlsx'), self.job('Final_Report.docx', folder='TSGR2_116')]
        with patch.object(m, 'native', return_value=self.recognizer()), self.assertRaises(m.Refused):
            m.selected_jobs(self.root, self.scope, 'RAN2', jobs, self.contract())

    def test_official_special_transport_mapping_is_preserved(self):
        jobs = [self.job('TDoc_List.xlsx'), self.job('Final_Report.zip')]
        contract = self.contract()
        transport = {'remote_name': 'official archive', 'local_name': 'Final_Report.zip'}
        contract['official_inventory']['special_downloads'][jobs[1]['path']] = transport
        with patch.object(m, 'native', return_value=self.recognizer()):
            selected = m.selected_jobs(self.root, self.scope, 'RAN2', jobs, contract)
        self.assertEqual(selected[1]['source_transport'], transport)
        self.assertEqual(selected[1]['url'], jobs[1]['url'])

    def source_snapshot(self):
        locations = m.paths(self.root, self.scope, 'RAN2')
        listing = self.write(locations['urls'] / 'urls_aria2.txt', 'synthetic official listing')
        jobs = [dict(self.job('Final_Report.docx'), role='final_report_candidate')]
        raw = self.write(self.root / jobs[0]['path'])
        record = dict(jobs[0], bytes=raw.stat().st_size, sha256=m.file_hash(raw), validation='zip-crc')
        receipt = locations['work'] / 'downloads.json'
        m.save_json(self.root, receipt, {'complete': True, 'jobs': jobs, 'files': {jobs[0]['path']: record}})
        m.seal(self.root, self.scope, 'RAN2', 'urls', [listing], selected_jobs=jobs)
        m.seal(self.root, self.scope, 'RAN2', 'source',
               [listing, raw, receipt, locations['source'] / 'meeting_list.txt'], selected_jobs=jobs)
        return raw, locations

    def test_source_sha_change_and_added_tdoc_body_are_rejected(self):
        raw, locations = self.source_snapshot()
        m.source_manifest(self.root, self.scope, 'RAN2')
        self.write(locations['source'] / 'TSGR2_115-e/Docs/R2-2600002.zip')
        with self.assertRaises(m.Refused):
            m.source_manifest(self.root, self.scope, 'RAN2')
        (locations['source'] / 'TSGR2_115-e/Docs/R2-2600002.zip').unlink()
        self.write(raw, 'changed original source')
        with self.assertRaises(m.Refused):
            m.source_manifest(self.root, self.scope, 'RAN2')

    def test_source_and_derived_outside_meeting_are_rejected(self):
        for slot in ('source', 'derived'):
            with self.subTest(slot=slot):
                locations = m.paths(self.root, self.scope, 'RAN2')
                path = self.write(locations[slot] / 'TSGR2_116/Report/Final_Report.docx')
                with self.assertRaises(m.Refused):
                    m.corpus_inventory(self.root, self.scope, 'RAN2', derived=True)
                path.unlink()

    def test_cli_requires_inherited_lock_and_running_scope(self):
        with patch.object(m, 'require_inherited_lock', side_effect=m.Refused('lock')), \
                patch.object(m.bs, 'load_contract') as loader, redirect_stderr(io.StringIO()):
            self.assertEqual(m.main(['--wg', 'RAN2', '--action', 'preflight']), 2)
            loader.assert_not_called()
        with patch.object(m, 'require_inherited_lock'), patch.object(m.bs, 'load_contract', return_value=self.scope), \
                patch.object(m, 'read_json', return_value={'context': {'scope': self.scope}, 'steps': {}}), \
                patch.object(m, 'preflight') as action, redirect_stderr(io.StringIO()):
            self.assertEqual(m.main(['--wg', 'RAN2', '--action', 'preflight']), 2)
            action.assert_not_called()

    def test_native_import_paths_and_wg_modules_are_restored_on_failure(self):
        before = list(sys.path)
        key = '_bounded_reports_test_RAN2'
        native_module = SimpleNamespace(__file__=str(self.root / m.formal('RAN2') / 'phase-2/report-parser/models.py'))
        prior = SimpleNamespace(__file__='/tmp/prior-native-module.py')
        with patch.dict(sys.modules, {key: prior}):
            with self.assertRaisesRegex(RuntimeError, 'synthetic interruption'):
                with m.native_environment(self.root, 'RAN2'):
                    sys.path.insert(0, '/tmp/synthetic-report-import')
                    sys.modules[key] = native_module
                    sys.modules['_bounded_reports_added_RAN2'] = native_module
                    raise RuntimeError('synthetic interruption')
            self.assertIs(sys.modules[key], prior)
            self.assertNotIn('_bounded_reports_added_RAN2', sys.modules)
        self.assertEqual(sys.path, before)


class NativeResolutionTests(unittest.TestCase):
    def test_all_native_resolution_builders_keep_original_body_id_and_relation(self):
        for wg in ('RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                functions = native_functions(wg, ['_agenda_meeting_part', '_build_resolution_jsonld'])
                source = decision(wg, rid='CON-115-8.1-001' if wg == 'RAN5' else None)
                source['subject_tdoc'] = 'R5-2600001'
                meeting = f'tdoc:meeting/{wg}_115-e'
                args = (source, meeting, '115-e')
                node = functions._build_resolution_jsonld(*args) if wg == 'RAN5' else functions._build_resolution_jsonld(*args, 'Agreement')
                documents = [metadata(wg), {'@graph': [node]}]
                snapshot = copy.deepcopy(documents)
                expected = [{'rid': source['decision_id'], 'content': source['content'],
                             'isAgreement': wg != 'RAN5', 'resolutionScope': None}]
                self.assertEqual(m.source_rows(documents), expected)
                self.assertEqual(m.value(node, 'madeAt'), meeting)
                self.assertIn('8.1', m.value(node, 'resolutionBelongsTo'))
                self.assertEqual(documents, snapshot)
                outside = m.verify_resolution_scope(documents)['references_outside_selected_metadata']
                self.assertEqual(outside, [{'resolutionId': source['decision_id'], 'tdoc': f'tdoc:R{wg[-1]}-2500999'}])
                if wg == 'RAN5':
                    self.assertEqual(node['aboutTdoc'], 'tdoc:R5-2600001')

    def test_ran1_native_summary_and_embedded_resolution_shape_are_preserved(self):
        names = ['generate_resolution_id_uri', 'generate_meeting_uri', 'generate_agenda_uri',
                 'generate_tdoc_uri', 'generate_figure_uri', 'generate_table_uri', 'generate_chart_uri',
                 '_build_embedded_lookup', '_find_embedded_refs', '_build_resolution_instance', 'generate_agreements_jsonld']
        functions = native_functions('RAN1', names, ran1=True)
        source = decision('RAN1')
        report = {'meeting_id': 'RAN1#115-e', 'agreements': [source], 'figures': [], 'tables': [], 'charts': []}
        native = functions.generate_agreements_jsonld([report])
        documents = [metadata('RAN1'), native]
        self.assertEqual(m.source_rows(documents)[0]['content'], source['content'])
        self.assertEqual(m.resolution_nodes(documents), native['@graph'])
        self.assertEqual(m.value(native['@graph'][0], 'madeAt'), 'tdoc:meeting/RAN1_115-e')

    def test_ran5_native_conclusions_only_parser_contract_is_accepted(self):
        report = {'meeting_id': 'RAN5#115-e', 'conclusions': [decision('RAN5', rid='CON-115-8.1-001')]}
        m.verify_parsed_reports([report], {'RAN5#115'}, lambda value: value.removesuffix('-e'))
        for foreign in ('RAN5#116', 'RAN2#115'):
            altered = dict(report, meeting_id=foreign)
            with self.subTest(foreign=foreign), self.assertRaises(m.Refused):
                m.verify_parsed_reports([altered], {'RAN5#115'}, lambda value: value.removesuffix('-e'))

    def test_resolution_outside_actual_metadata_meeting_is_rejected(self):
        functions = native_functions('RAN2', ['_agenda_meeting_part', '_build_resolution_jsonld'])
        node = functions._build_resolution_jsonld(decision(), 'tdoc:meeting/RAN2_116', '116', 'Agreement')
        with self.assertRaisesRegex(m.Refused, 'Meeting'):
            m.verify_resolution_scope([metadata(), {'@graph': [node]}])

    def test_document_disposition_native_resolution_is_included_without_fabricated_tdoc(self):
        node = {'@id': 'tdoc:resolution/DOC-115-R2-2600001-b18', '@type': ['tdoc:Resolution', 'tdoc:Agreement'],
                'tdoc:resolutionId': 'DOC-115-R2-2600001-b18', 'tdoc:content': 'Actual accepted list decision.',
                'tdoc:resolutionScope': 'document_disposition', 'madeAt': 'tdoc:meeting/RAN2_115-e'}
        documents = [metadata(), {'@graph': [node]}]
        self.assertEqual(m.source_rows(documents), [{'rid': node['tdoc:resolutionId'], 'content': node['tdoc:content'],
            'isAgreement': True, 'resolutionScope': 'document_disposition'}])
        self.assertEqual(len(documents[0]['@graph']), 2)

    def test_kg_exact_population_content_meeting_and_verified_reference_gate(self):
        functions = native_functions('RAN2', ['_agenda_meeting_part', '_build_resolution_jsonld'])
        node = functions._build_resolution_jsonld(decision(), 'tdoc:meeting/RAN2_115-e', '115-e', 'Agreement')
        documents = [metadata(), {'@graph': [node]}]
        row = dict(m.source_rows(documents)[0], meetings=['tdoc:meeting/RAN2_115-e'], references=['R2-2600001'])
        m.verify_kg_rows(documents, [row])
        m.verify_kg_rows(documents, [], complete=False)
        for rows in ([], [row, row], [dict(row, content='invented')], [dict(row, meetings=['tdoc:meeting/RAN2_116'])],
                     [dict(row, references=['R2-2500999'])], [dict(row, isAgreement=False)]):
            with self.subTest(rows=rows), self.assertRaises(m.Refused):
                m.verify_kg_rows(documents, rows)

    def test_metadata_readback_rejects_outside_meeting_or_tdoc_on_retry(self):
        documents = [metadata()]
        rows = [{'kind': 'Meeting', 'id': 'tdoc:meeting/RAN2_115-e', 'canonical': 'RAN2#115', 'number': None, 'meeting': None},
                {'kind': 'Tdoc', 'id': 'tdoc:R2-2600001', 'canonical': None, 'number': 'R2-2600001', 'meeting': 'tdoc:meeting/RAN2_115-e'}]
        m.verify_metadata_rows(documents, rows)
        m.verify_metadata_rows(documents, rows[:1], complete=False)
        for added in (dict(rows[0], id='tdoc:meeting/RAN2_116'), dict(rows[1], number='R2-2600002')):
            with self.subTest(added=added), self.assertRaises(m.Refused):
                m.verify_metadata_rows(documents, [*rows, added], complete=False)


class MetadataProjectionTests(unittest.TestCase):
    def ran1_roles(self):
        base = metadata('RAN1')
        meeting = base['@graph'][0]['@id']
        numbers = [f'R1-{2600000 + index}' for index in range(130)]
        base['@graph'][1:] = [{'@id': 'tdoc:' + number, '@type': 'tdoc:Tdoc',
            'tdoc:tdocNumber': number, 'presentedAt': meeting} for number in numbers]
        report = {'meeting_id': 'RAN1#115-e', 'moderator_summaries': [
            {'tdoc_number': number, 'title': 'Synthetic moderator report', 'company': 'Synthetic company'}
            for number in numbers[:99]], 'session_notes': [
            {'tdoc_number': number, 'title': 'Synthetic session notes', 'company': 'Synthetic company'}
            for number in numbers[99:]]}
        functions = native_functions('RAN1', ['generate_summaries_jsonld', 'generate_session_notes_jsonld',
            'generate_tdoc_uri', 'generate_meeting_uri', 'generate_company_uri', '_primary_role_agenda'], ran1=True)
        # The source placement receipt is outside this identity/lookup test.
        functions.generate_summaries_jsonld.__globals__['_add_reported_placement'] = lambda *args: None
        registered = {'tdoc:' + number: 'tdoc:agenda/RAN1_115-8.1' for number in numbers}
        summaries = functions.generate_summaries_jsonld([report], registered, placements={})
        notes = functions.generate_session_notes_jsonld([report], registered, placements={})
        rows = [{'kind': 'Meeting', 'id': meeting, 'canonical': 'RAN1#115', 'number': None, 'meeting': None}]
        rows += [{'kind': 'Tdoc', 'id': 'tdoc:' + number, 'canonical': None, 'number': number,
                  'meeting': meeting} for number in numbers]
        return [base, summaries, notes], rows

    def test_ran1_130_native_roles_extend_existing_tdocs_without_duplicate_rows(self):
        documents, rows = self.ran1_roles()
        queries, attachments = [], []
        numbers = {row['number'] for row in rows if row['kind'] == 'Tdoc'}
        def run(query, **params):
            queries.append((query, params))
            return SimpleNamespace(single=lambda: {'matched': int(params.get('tdocNumber') in numbers)})
        loader = native_metadata_loader('RAN1', ['create_summary_nodes', 'create_session_notes_nodes',
            'create_summary_relationships', 'create_session_notes_relationships'],
            ATTACHMENTS=SimpleNamespace(run=lambda tx, relation, query, **params: attachments.append((relation, query, params))))
        tx = SimpleNamespace(run=run)
        resolver = SimpleNamespace(resolve=lambda *args: None)
        loader.create_summary_nodes(tx, documents[1]['@graph'])
        loader.create_session_notes_nodes(tx, documents[2]['@graph'])
        loader.create_summary_relationships(tx, documents[1]['@graph'], 'synthetic-run', resolver)
        loader.create_session_notes_relationships(tx, documents[2]['@graph'], 'synthetic-run', resolver)
        self.assertEqual(len(queries), 130)
        self.assertTrue(all('WHERE t.tdocNumber = $tdocNumber' in query and 'CREATE (' not in query
                            for query, _ in queries))
        presentations = [params for relation, _, params in attachments if relation == 'PRESENTED_AT']
        self.assertEqual(len(presentations), 130)
        self.assertEqual({(p['tdocNumber'], p['meetingId']) for p in presentations},
                         {(row['number'], row['meeting']) for row in rows if row['kind'] == 'Tdoc'})
        self.assertEqual(sum(len(doc['@graph']) for doc in documents), 261)
        m.verify_metadata_rows(documents, rows)
        m.verify_metadata_rows(documents, rows[:2], complete=False)

    def test_ran1_roles_refuse_identity_meeting_source_and_physical_duplicates(self):
        documents, rows = self.ran1_roles()
        for field, replacement in (('@id', 'tdoc:R1-2999999'), ('tdocNumber', 'R1-2999999'),
                                   ('meeting', 'tdoc:meeting/RAN1_116'), ('meeting', None)):
            changed = copy.deepcopy(documents)
            changed[1]['@graph'][0][field] = replacement
            with self.subTest(source_field=field), self.assertRaises(m.Refused):
                m.verify_metadata_rows(changed, rows)
        for changed_rows in (rows[:-1], [*rows, rows[1]],
                [rows[0], dict(rows[1], id='tdoc:R1-2999999'), *rows[2:]],
                [rows[0], dict(rows[1], number='R1-2999999'), *rows[2:]],
                [rows[0], dict(rows[1], meeting=None), *rows[2:]]):
            with self.subTest(actual_rows=len(changed_rows)), self.assertRaises(m.Refused):
                m.verify_metadata_rows(documents, changed_rows)
        duplicate_source = copy.deepcopy(documents)
        duplicate_source[0]['@graph'].append(copy.deepcopy(duplicate_source[0]['@graph'][1]))
        with self.assertRaisesRegex(m.Refused, '중복'):
            m.verify_metadata_rows(duplicate_source, rows)

    def test_ran1_role_meeting_merges_exact_declared_edges_and_rejects_duplicates(self):
        base = metadata('RAN1')
        other = dict(base['@graph'][0], **{'@id': 'tdoc:meeting/RAN1_116', 'tdoc:canonicalMeetingNumber': 'RAN1#116'})
        base['@graph'].append(other)
        role = {'@id': 'tdoc:R1-2600001', '@type': 'SessionNotes', 'tdocNumber': 'R1-2600001',
                'meeting': other['@id']}
        rows = [{'kind': 'Meeting', 'id': node['@id'], 'canonical': node['tdoc:canonicalMeetingNumber'],
                 'number': None, 'meeting': None} for node in (base['@graph'][0], other)]
        rows += [{'kind': 'Tdoc', 'id': role['@id'], 'canonical': None, 'number': role['tdocNumber'],
                  'meeting': meeting} for meeting in (base['@graph'][0]['@id'], other['@id'])]
        documents = [base, {'@graph': [role]}]
        m.verify_metadata_rows(documents, rows)
        for actual in (rows[:-1], [*rows, rows[-1]]):
            with self.assertRaises(m.Refused):
                m.verify_metadata_rows(documents, actual)

    def test_ran3_native_summary_generator_and_loader_keep_distinct_summary_id(self):
        functions = native_functions('RAN3', ['generate_jsonld', '_agenda_meeting_part', '_embedded_blocks'])
        generated = {}
        namespace = functions.generate_jsonld.__globals__
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'RAN3_115-e.json').write_text(json.dumps({'summaries': [
                {'summary_id': 'SUM-115-8.1-1', 'agenda_item': '8.1'}]}))
            namespace.update(json=json, OUTPUT_DIR=root, INSTANCES_DIR=root / 'instances',
                generate_for_wg=lambda *args: None,
                _save_jsonld=lambda path, context, graph: generated.update({path.name: {'@graph': graph}}))
            with redirect_stdout(io.StringIO()):
                functions.generate_jsonld()
        document = generated['summaries.jsonld']
        calls = []
        loader = native_metadata_loader('RAN3', ['create_summary_nodes'])
        loader.create_summary_nodes(SimpleNamespace(run=lambda query, **params: calls.append((query, params))), document['@graph'])
        self.assertIn('MERGE (sum:Tdoc:Summary {summaryId: s.summaryId})', calls[0][0])
        identity = calls[0][1]['summaries'][0]['summaryId']
        self.assertEqual(identity, 'SUM-115-8.1-1')
        base = metadata('RAN3')
        rows = [{'kind': 'Meeting', 'id': base['@graph'][0]['@id'], 'canonical': 'RAN3#115', 'number': None, 'meeting': None},
                {'kind': 'Tdoc', 'id': base['@graph'][1]['@id'], 'canonical': None, 'number': 'R3-2600001', 'meeting': base['@graph'][0]['@id']},
                {'kind': 'Tdoc', 'id': None, 'canonical': None, 'number': None, 'meeting': base['@graph'][0]['@id'], 'summary_id': identity}]
        documents = [base, document]
        m.verify_metadata_rows(documents, rows)
        m.verify_metadata_rows(documents, rows[:2], complete=False)
        for actual in (rows[:-1], [*rows, rows[-1]], [*rows, dict(rows[-1], summary_id='SUM-outside')],
                       [*rows[:-1], dict(rows[-1], summary_id='SUM-wrong')],
                       [*rows[:-1], dict(rows[-1], summary_id=None)],
                       [*rows[:-1], dict(rows[-1], id=document['@graph'][0]['@id'])]):
            with self.subTest(actual_rows=len(actual)), self.assertRaises(m.Refused):
                m.verify_metadata_rows(documents, actual)
        duplicate_source = [base, {'@graph': document['@graph'] * 2}]
        with self.assertRaisesRegex(m.Refused, '중복'):
            m.verify_metadata_rows(duplicate_source, rows)

    def test_metadata_reader_projects_summary_id_and_other_wgs_use_none(self):
        for number in range(1, 6):
            wg = 'RAN' + str(number)
            base = metadata(wg)
            rows = [{'kind': 'Meeting', 'id': base['@graph'][0]['@id'], 'canonical': wg + '#115', 'number': None, 'meeting': None, 'summary_id': None},
                    {'kind': 'Tdoc', 'id': base['@graph'][1]['@id'], 'canonical': None, 'number': f'R{number}-2600001', 'meeting': base['@graph'][0]['@id'], 'summary_id': None}]
            factory = MagicMock()
            session = factory.return_value.__enter__.return_value.session.return_value.__enter__.return_value
            tx = Mock()
            tx.run.return_value = rows
            session.execute_read.side_effect = lambda operation: operation(tx)
            with self.subTest(wg=wg), patch.dict(sys.modules, {'neo4j': SimpleNamespace(GraphDatabase=SimpleNamespace(driver=factory))}), \
                 patch('common.credentials.neo4j_auth', return_value=object()):
                actual = m.read_metadata_kg(wg)
                m.verify_metadata_rows([base], actual)
            query = tx.run.call_args.args[0]
            self.assertIn('null AS summary_id UNION ALL', query)
            self.assertIn('t.summaryId AS summary_id', query)
            self.assertEqual(factory.call_args.args[0], m.sg.axis.bolt_uri(wg))


class VectorClient:
    """close-only Qdrant 계약의 point 대역. 검색 점수는 저장 벡터의 cosine이다."""
    def __init__(self, expected, vectors):
        self.points = [SimpleNamespace(id=pid, payload=copy.deepcopy(payload), vector=list(vectors[pid]))
                       for pid, payload in expected.items()]
        self.config = SimpleNamespace(size=3, distance=SimpleNamespace(value='Cosine'))
        self.reported_count = len(expected)
        self.pages = None
        self.scroll_calls, self.query_calls = [], []
        self.alter_hits = lambda mode, hits: hits
        self.close_calls = 0

    def close(self):
        self.close_calls += 1

    def get_collection(self, collection):
        return SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(vectors=self.config)))

    def count(self, **kwargs):
        return SimpleNamespace(count=self.reported_count)

    def scroll(self, **kwargs):
        self.scroll_calls.append(kwargs)
        return self.pages[kwargs['offset']] if self.pages is not None else (copy.deepcopy(self.points), None)

    def query_points(self, **kwargs):
        self.query_calls.append(kwargs)
        conditions = kwargs['query_filter'].must if kwargs['query_filter'] else []
        mode = conditions[0].match.value if conditions else None
        selected = [point for point in self.points if all(
            point.payload.get(condition.key) == condition.match.value for condition in conditions)]
        hits = [SimpleNamespace(id=point.id, payload=copy.deepcopy(point.payload),
                                score=m.cosine(kwargs['query'], point.vector)) for point in selected]
        hits.sort(key=lambda hit: (-hit.score, hit.id))
        return SimpleNamespace(points=self.alter_hits(mode, hits[:kwargs['limit']]))


class NativeVectorClient(VectorClient):
    """실제 reconcile의 게시 결과를 보관한다. provenance는 대역이 만들지 않는다."""
    def __init__(self):
        super().__init__({}, {})
        self.config.distance = 'Cosine'
        self.exists = False
        self.interrupt_after_first = False

    def collection_exists(self, collection):
        return self.exists

    def create_collection(self, **kwargs):
        self.exists = True

    def create_payload_index(self, *args, **kwargs):
        pass

    def scroll(self, *args, **kwargs):
        return super().scroll(**kwargs)

    def upsert(self, collection, points, **kwargs):
        if self.interrupt_after_first and self.points:
            self.interrupt_after_first = False
            raise RuntimeError('synthetic native interruption after first batch')
        by_id = {point.id: point for point in self.points}
        by_id.update({point.id: copy.deepcopy(point) for point in points})
        self.points = list(by_id.values())
        self.reported_count = len(self.points)

    def retrieve(self, collection, ids, **kwargs):
        return [copy.deepcopy(point) for point in self.points if point.id in ids]

class ReportVectorTests(unittest.TestCase):
    def setUp(self):
        self.expected = {pid: {'resolutionId': rid, 'chunkId': rid + '#' + str(index),
            'text': 'Complete native payload text ' + str(pid), 'charLen': 31,
            'tokenLen': 8, 'isAgreement': rid == 'AGR-a', 'resolutionType': rid.split('-')[0],
            'resolutionScope': None} for pid, rid, index in (
                (11, 'AGR-a', 0), (12, 'AGR-a', 1), (21, 'CON-b', 0), (22, 'CON-b', 1))}
        self.vectors = {11: [1., 0., 0.], 12: [0., 1., 0.],
                        21: [-1., 0., 0.], 22: [-.8, -.6, 0.]}
        self.documents = [metadata(), metadata(number='116'), {'@graph': [
            {'@id': 'tdoc:resolution/' + rid, '@type': 'tdoc:Resolution',
             'tdoc:resolutionId': rid, 'tdoc:content': 'Actual decision ' + rid,
             'madeAt': 'tdoc:meeting/RAN2_' + meeting}
            for rid, meeting in [('AGR-a', '115-e'), ('CON-b', '116')]]}]
        self.representatives = {'tdoc:meeting/RAN2_115-e': 11, 'tdoc:meeting/RAN2_116': 21}
        self.encoder_calls = []
        self.encoder = SimpleNamespace(provider='local', dim=3, model='synthetic-model',
                                       revision='synthetic-revision', key='synthetic-encoder')

    def dependencies(self, client, *, query=None):
        def encode(collection, text):
            self.encoder_calls.append((collection, text))
            return [.8, .6, 0.] if query is None else query
        registry = SimpleNamespace(encoder_for=lambda collection: self.encoder,
                                   embed_query_local=encode)
        models = SimpleNamespace(**{name: SimpleNamespace for name in
            ('FieldCondition', 'Filter', 'MatchValue', 'SearchParams')})
        return patch.dict(sys.modules, {'common.embedding_registry': registry,
            'qdrant_client': SimpleNamespace(QdrantClient=lambda **kwargs: client),
            'qdrant_client.models': models})

    def test_inventory_checks_collection_and_reads_all_actual_vectors(self):
        client = VectorClient(self.expected, self.vectors)
        client.pages = {None: (client.points[:2], 21), 21: (client.points[2:], None)}
        self.assertEqual(m.verify_vector_inventory(client, 'test', self.expected, dimension=3), self.vectors)
        self.assertTrue(all(call['with_vectors'] and call['with_payload'] for call in client.scroll_calls))

    def test_inventory_rejects_wrong_collection_geometry(self):
        for config in (SimpleNamespace(size=2, distance='Cosine'),
                       SimpleNamespace(size=3, distance='Dot'), {'named': SimpleNamespace(size=3)}):
            client = VectorClient(self.expected, self.vectors)
            client.config = config
            with self.subTest(config=config), self.assertRaises(m.Refused):
                m.verify_vector_inventory(client, 'test', self.expected, dimension=3)

    def test_inventory_rejects_bad_vectors_even_with_correct_payload(self):
        for vector in ([1., 0.], [math.nan, 0., 0.], [math.inf, 0., 0.], [0., 0., 0.],
                       [2., 0., 0.], [True, 0., 0.]):
            client = VectorClient(self.expected, self.vectors)
            client.points[0].vector = vector
            with self.subTest(vector=vector), self.assertRaises(m.Refused):
                m.verify_vector_inventory(client, 'test', self.expected, dimension=3)

    def test_inventory_rejects_missing_extra_duplicate_and_payload_tamper(self):
        for kind in ('missing', 'extra', 'duplicate', 'payload', 'count'):
            client = VectorClient(self.expected, self.vectors)
            if kind == 'missing':
                client.points.pop()
            elif kind == 'extra':
                client.points.append(SimpleNamespace(id=99, payload=self.expected[11], vector=self.vectors[11]))
            elif kind == 'duplicate':
                client.points[1] = copy.deepcopy(client.points[0])
            elif kind == 'payload':
                client.points[0].payload['unexpected'] = 'unverified value'
            else:
                client.reported_count += 1
            with self.subTest(kind=kind), self.assertRaises(m.Refused):
                m.verify_vector_inventory(client, 'test', self.expected, dimension=3)

    def test_inventory_refuses_nonadvancing_cursor(self):
        client = VectorClient(self.expected, self.vectors)
        client.pages = {None: (client.points[:1], 7), 7: ([], 7)}
        with self.assertRaisesRegex(m.Refused, '커서'):
            m.verify_vector_inventory(client, 'test', self.expected, dimension=3)

    def test_representatives_cover_each_actual_meeting(self):
        self.assertEqual(m.meeting_representatives(self.documents, self.expected), self.representatives)
        for altered in ({pid: row for pid, row in self.expected.items() if pid < 20},
                        {**self.expected, 99: dict(self.expected[11], resolutionId='AGR-foreign')}):
            with self.subTest(altered=altered), self.assertRaises(m.Refused):
                m.meeting_representatives(self.documents, altered)

    def test_exact_search_compares_stored_cosine_rank_and_outside_filter(self):
        client = VectorClient(self.expected, self.vectors)
        with self.dependencies(client):
            probes = m.verify_search(client, 'test', self.expected, self.vectors, self.representatives)
        self.assertEqual([probe['mode'] for probe in probes],
                         ['exact_resolution', 'selected_collection', 'outside_resolution', 'exact_resolution'])
        self.assertEqual(probes[1]['point_ids'], [11, 12, 21])
        self.assertEqual(probes[2]['hits'], 0)
        self.assertTrue(all(call['search_params'].exact for call in client.query_calls))
        self.assertEqual(self.encoder_calls, [('test', self.expected[11]['text']), ('test', self.expected[21]['text'])])
        self.assertEqual(probes[0]['cosine_tolerance'], 3 * 2.0 ** -23)
        with self.dependencies(client, query=[0., 0., 0.]), self.assertRaises(m.Refused):
            m.verify_search(client, 'test', self.expected, self.vectors, self.representatives)

    def test_exact_search_refuses_wrong_scores_ranks_payload_and_outside_hits(self):
        for kind in ('score', 'nonfinite', 'rank', 'payload', 'duplicate', 'not_top', 'missing', 'outside'):
            client = VectorClient(self.expected, self.vectors)
            def corrupt(mode, original):
                hits = copy.deepcopy(original)
                if kind == 'outside' and mode == '__outside_selected_reports__':
                    return [SimpleNamespace(id=11, payload=self.expected[11], score=.8)]
                if mode is not None:
                    return hits
                if kind == 'score':
                    hits[0].score += .02
                elif kind == 'nonfinite':
                    hits[0].score = math.nan
                elif kind == 'rank':
                    hits.reverse()
                elif kind == 'payload':
                    hits[0].payload['text'] = 'different source body'
                elif kind == 'duplicate':
                    hits[1] = copy.deepcopy(hits[0])
                elif kind == 'not_top':
                    hits[-1] = SimpleNamespace(id=22, payload=self.expected[22], score=-1.)
                elif kind == 'missing':
                    hits.pop()
                return hits
            client.alter_hits = corrupt
            with self.subTest(kind=kind), self.dependencies(client), self.assertRaises(m.Refused):
                m.verify_search(client, 'test', self.expected, self.vectors, self.representatives)

    def test_embed_close_only_client_closes_on_success_refusal_and_scan_error(self):
        for outcome in ('success', 'outside_point', 'scan_error'):
            with self.subTest(outcome=outcome), ExitStack() as stack:
                client = NativeVectorClient()
                client.exists = True
                self.assertFalse(hasattr(client, '__enter__'))
                self.assertFalse(hasattr(client, '__exit__'))
                if outcome == 'outside_point':
                    client.points = [SimpleNamespace(id=99, payload=self.expected[11], vector=self.vectors[11])]
                elif outcome == 'scan_error':
                    client.scroll = Mock(side_effect=RuntimeError('synthetic scan failure'))
                stack.enter_context(self.dependencies(client))
                stack.enter_context(patch.object(m.sources, 'require_local_neo4j_target'))
                stack.enter_context(patch.object(m, 'instance_documents', return_value=self.documents))
                for name in ('read_kg', 'read_metadata_kg', 'verify_kg_rows', 'verify_metadata_rows'):
                    stack.enter_context(patch.object(m, name))
                stack.enter_context(patch.object(m, 'chunk_points', return_value=self.expected))
                stack.enter_context(patch.object(m, 'paths', return_value={'work': Path('/unused')}))
                source = stack.enter_context(patch.object(native_vectors, 'read_source',
                    return_value=m.source_rows(self.documents)))
                def reconcile(*args, **kwargs):
                    self.assertEqual(client.close_calls, 1)
                    return {'status': 'verified'}
                writer = stack.enter_context(patch.object(native_vectors, 'reconcile', side_effect=reconcile))
                if outcome == 'success':
                    result = m.embed(Path('/unused'), {}, 'RAN2')
                    self.assertEqual(result['status'], 'verified')
                    self.assertEqual(result['vector_chunks'], len(self.expected))
                    source.assert_called_once_with('RAN2')
                    writer.assert_called_once()
                else:
                    error, message = ((m.Refused, '선택 밖') if outcome == 'outside_point'
                                      else (RuntimeError, 'synthetic scan failure'))
                    with self.assertRaisesRegex(error, message):
                        m.embed(Path('/unused'), {}, 'RAN2')
                    source.assert_not_called()
                    writer.assert_not_called()
                self.assertEqual(client.close_calls, 1)

    def run_cq(self, client, sample_check):
        with self.dependencies(client), patch.object(m, 'instance_documents', return_value=self.documents), \
             patch.object(m, 'read_kg', return_value=[]), patch.object(m, 'read_metadata_kg', return_value=[]), \
             patch.object(m, 'verify_kg_rows'), patch.object(m, 'verify_metadata_rows'), \
             patch.object(m, 'chunk_points', return_value=self.expected), \
             patch.object(m.sources, 'verify_document_vector_samples', side_effect=sample_check, create=True) as verify:
            result = m.cq(Path('/unused'), {}, 'RAN2')
        return result, verify

    def cq_client(self):
        with patch('common.embedding_registry.encoder_for', return_value=self.encoder):
            payloads = m.expected_vector_payloads(self.documents, self.expected, 'test')
        return VectorClient(payloads, self.vectors)

    def test_cq_checks_native_text_samples_and_records_evaluation_boundary(self):
        client = self.cq_client()
        result, verify = self.run_cq(client, lambda *args: {'samples': 2})
        verify.assert_called_once_with(m.sg.axis.qdrant_collection('RAN2', 'resolution_chunks'),
            {11: self.expected[11]['text'], 21: self.expected[21]['text']}, self.vectors)
        self.assertEqual(result['document_vector_samples'], {'samples': 2})
        self.assertEqual(result['vector_chunks'], 4)
        self.assertFalse(result['retrieval_relevance_evaluation'])
        self.assertFalse(result['full_corpus_CQ_executed'])
        self.assertEqual(client.close_calls, 1)

    def test_cq_close_only_client_closes_on_inventory_sample_and_search_errors(self):
        for boundary in ('inventory', 'sample', 'search'):
            with self.subTest(boundary=boundary):
                client = self.cq_client()
                self.assertFalse(hasattr(client, '__enter__'))
                self.assertFalse(hasattr(client, '__exit__'))
                sample_check = Mock(return_value={'samples': 2})
                if boundary == 'inventory':
                    client.points[0].payload['text'] = 'a different source body'
                    error, message = m.Refused, '결정 벡터'
                elif boundary == 'sample':
                    sample_check.side_effect = RuntimeError('synthetic document sample failure')
                    error, message = RuntimeError, 'synthetic document sample failure'
                else:
                    client.alter_hits = Mock(side_effect=RuntimeError('synthetic search failure'))
                    error, message = RuntimeError, 'synthetic search failure'
                with self.assertRaisesRegex(error, message):
                    self.run_cq(client, sample_check)
                self.assertEqual(client.close_calls, 1)
                if boundary == 'inventory':
                    sample_check.assert_not_called()
                else:
                    sample_check.assert_called_once()
                self.assertEqual(len(client.query_calls), 1 if boundary == 'search' else 0)

    def test_cq_refuses_unit_vector_with_wrong_document_encoding(self):
        client = self.cq_client()
        client.points[0].vector = [0., 0., 1.]
        # 차원·finite·unit norm은 통과한다. 대표 원문의 재인코딩 대조가 거절해야 한다.
        def sample_check(collection, samples, stored):
            self.assertEqual(samples, {11: self.expected[11]['text'], 21: self.expected[21]['text']})
            for pid in samples:
                m.require(m.cosine(self.vectors[pid], stored[pid]) >= 1 - 3 * 2.0 ** -23,
                          '대표 문서 벡터가 등록된 실제 인코더의 결과와 다르다')
            return {'samples': len(samples)}
        with self.assertRaisesRegex(m.Refused, '대표 문서 벡터'):
            self.run_cq(client, sample_check)

    def native_reconciled_client(self, *, resume_reuse=False):
        """실제 projection/reconcile/merged_payload를 실행하고 외부 서비스만 대역화한다."""
        client = NativeVectorClient()
        self.documents = copy.deepcopy(self.documents)
        for node in self.documents[-1]['@graph']:
            if node['tdoc:resolutionId'].startswith('AGR-'):
                node['@type'] = ['tdoc:Resolution', 'tdoc:Agreement']
            if resume_reuse:
                node['tdoc:content'] = 'Repeated native decision body.'
        if resume_reuse:
            third = copy.deepcopy(self.documents[-1]['@graph'][-1])
            third.update({'@id': 'tdoc:resolution/WA-c', 'tdoc:resolutionId': 'WA-c',
                          'tdoc:content': 'A different native decision body.'})
            self.documents[-1]['@graph'].append(third)
        rows = m.source_rows(self.documents)
        models = SimpleNamespace(PointStruct=SimpleNamespace, PointIdsList=SimpleNamespace,
            VectorParams=SimpleNamespace, Distance=SimpleNamespace(COSINE='Cosine'),
            PayloadSchemaType=SimpleNamespace(KEYWORD='keyword', BOOL='bool'))
        with tempfile.TemporaryDirectory() as temporary, ExitStack() as stack:
            root = Path(temporary)
            stack.enter_context(patch.object(native_vectors.axis, 'PROJECT_ROOT', root))
            stack.enter_context(patch.object(native_vectors, 'read_source', return_value=rows))
            # 이 회귀의 대상은 native 게시 payload 계약이다. 토큰·모델 실행은 하지 않는다.
            stack.enter_context(patch.object(native_vectors, 'split_giant_section_v2', side_effect=lambda paragraphs, **_: paragraphs))
            stack.enter_context(patch.object(native_vectors, 'count_tokens', side_effect=lambda text: len(text.split())))
            self.expected = native_vectors.projection(rows)
            by_text = {text: ([1., 0., 0.] if index == 0 else [0., 1., 0.])
                       for index, text in enumerate(dict.fromkeys(row['text'] for row in self.expected.values()))}
            self.vectors = {pid: by_text[row['text']] for pid, row in self.expected.items()}
            stack.enter_context(patch.object(native_vectors, 'encoder_for', return_value=self.encoder))
            stack.enter_context(patch.object(native_vectors, 'embed_local',
                side_effect=lambda encoder, texts, **_: [by_text[text] for text in texts]))
            stack.enter_context(patch.object(native_vectors, 'force_hf_offline'))
            stack.enter_context(patch.object(native_vectors, 'rested', side_effect=lambda function, *args, **kwargs: function(*args, **kwargs)))
            stack.enter_context(patch.dict(sys.modules, {'qdrant_client': SimpleNamespace(QdrantClient=lambda **_: client),
                'qdrant_client.http.models': models}))
            with redirect_stdout(io.StringIO()):
                if resume_reuse:
                    batches = native_vectors.batches
                    stack.enter_context(patch.object(native_vectors, 'batches', side_effect=lambda items, size=128: batches(items, size=1)))
                    client.interrupt_after_first = True
                    with self.assertRaisesRegex(RuntimeError, 'synthetic native interruption'):
                        native_vectors.reconcile('RAN2', apply=True, report_root=root / 'validation')
                    self.assertEqual(len(client.points), 1)
                result = native_vectors.reconcile('RAN2', apply=True, report_root=root / 'validation')
            self.assertEqual(result['status'], 'verified')
            if resume_reuse:
                self.assertEqual(result['counts']['reuse'], 1)
                self.assertEqual(result['counts']['unchanged'], 1)
        self.representatives = m.meeting_representatives(self.documents, self.expected)
        return client

    def test_cq_accepts_actual_native_reconcile_payload_and_search_hits(self):
        client = self.native_reconciled_client()
        result, _ = self.run_cq(client, lambda *args: {'samples': 2})
        self.assertTrue(result['passed'])
        self.assertEqual(result['vector_chunks'], 2)
        self.assertEqual(len(client.query_calls), 4)
        self.assertEqual(set(client.points[0].payload) - set(next(iter(self.expected.values()))),
            {'sourceGenerationSha256', 'embeddingModel', 'embeddingRevision', 'embeddingEncoderKey'})

    def test_native_provenance_missing_tampered_or_extra_key_is_refused_in_inventory_and_search(self):
        client = self.native_reconciled_client()
        pristine = copy.deepcopy(client.points)
        fields = ('sourceGenerationSha256', 'embeddingModel', 'embeddingRevision', 'embeddingEncoderKey')
        for boundary in ('inventory', 'search'):
            for field in fields + ('unexpected',):
                for change in ('missing', 'tampered') if field != 'unexpected' else ('extra',):
                    with self.subTest(boundary=boundary, field=field, change=change):
                        client.points = copy.deepcopy(pristine)
                        def corrupt(payload):
                            if change == 'missing':
                                payload.pop(field)
                            else:
                                payload[field] = 'unverified synthetic value'
                        if boundary == 'inventory':
                            corrupt(client.points[0].payload)
                            client.alter_hits = lambda mode, hits: hits
                        else:
                            def alter(mode, hits):
                                if hits:
                                    corrupt(hits[0].payload)
                                return hits
                            client.alter_hits = alter
                        with self.assertRaisesRegex(m.Refused, '벡터|exact 검색'):
                            self.run_cq(client, lambda *args: {'samples': 2})

    def test_cq_accepts_actual_native_partial_retry_with_exact_text_vector_reuse(self):
        client = self.native_reconciled_client(resume_reuse=True)
        reused = [point for point in client.points if 'vectorReuseSourcePointId' in point.payload]
        self.assertEqual(len(reused), 1)
        result, _ = self.run_cq(client, lambda *args: {'samples': 2})
        self.assertTrue(result['passed'])
        self.assertEqual(result['vector_chunks'], 3)

    def test_native_reuse_provenance_requires_complete_keys_selected_other_same_text_source_sha_and_encoder(self):
        client = self.native_reconciled_client(resume_reuse=True)
        pristine = copy.deepcopy(client.points)
        reused = next(point for point in pristine if 'vectorReuseSourcePointId' in point.payload)
        different = next(point for point in pristine if point.payload['text'] != reused.payload['text'])
        cases = [('missing', key) for key in
                 ('vectorReuseSourcePointId', 'vectorReuseTextSha256', 'observedCollectionEncoderKey')]
        cases += [('source', str(reused.id)), ('source', '__outside_selection__'),
                  ('source', str(different.id)), ('sha', 'unverified'), ('encoder', 'unregistered'), ('extra', 'unexpected')]
        for boundary in ('inventory', 'search'):
            for kind, value in cases:
                with self.subTest(boundary=boundary, kind=kind, value=value):
                    client.points = copy.deepcopy(pristine)
                    def corrupt(payload):
                        if kind == 'missing':
                            payload.pop(value)
                        elif kind == 'source':
                            payload['vectorReuseSourcePointId'] = value
                        elif kind == 'sha':
                            payload['vectorReuseTextSha256'] = value
                        elif kind == 'encoder':
                            payload['observedCollectionEncoderKey'] = value
                        else:
                            payload[value] = 'unverified value'
                    if boundary == 'inventory':
                        corrupt(next(point.payload for point in client.points if point.id == reused.id))
                        client.alter_hits = lambda mode, hits: hits
                    else:
                        def alter(mode, hits):
                            for hit in hits:
                                if hit.id == reused.id:
                                    corrupt(hit.payload)
                            return hits
                        client.alter_hits = alter
                    with self.assertRaisesRegex(m.Refused, '벡터|exact 검색'):
                        self.run_cq(client, lambda *args: {'samples': 2})


if __name__ == '__main__':
    unittest.main()
