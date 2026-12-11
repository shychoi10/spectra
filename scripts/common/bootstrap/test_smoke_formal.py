"""Check bounded transport and evidence without services, models or real GETs.

The Phase-3 fixture runs the production JSON-LD generator on one synthetic
parsed TS. Live smoke separately uses the manifest's pinned official samples.
"""
from __future__ import annotations

from contextlib import redirect_stdout
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
from requests.exceptions import ChunkedEncodingError, ProxyError, SSLError
import shutil
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import warnings
import zipfile


SPEC = importlib.util.spec_from_file_location('smoke_formal_test_target',
                                           Path(__file__).with_name('smoke_formal.py'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
smoke = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke)

TS_EXTENSIONS = Path('ontology/output/tsg/RAN/formal/instances/phase-3/RAN1/release-aware/spec_extensions.jsonld')


def fixture_profile():
    prefix = 'https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/TSGR1_115/'
    rows = [
        ('meeting_list', prefix + 'Docs/TDoc_List_Meeting_RAN1%23115.xlsx',
         'meetings/RAN1/source/TSGR1_115/Docs/TDoc_List_Meeting_RAN1#115.xlsx', None),
        ('tdoc', prefix + 'Docs/R1-2311456.zip',
         'meetings/RAN1/source/TSGR1_115/Docs/R1-2311456.zip', 'sample.docx'),
        ('report', prefix + 'Report/Final_Minutes_report_RAN1%23115_v100.zip',
         'meetings/RAN1/source/TSGR1_115/Report/Final_Minutes_report_RAN1#115_v100.zip', 'report.docx'),
        ('cr', 'https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/TSGR_102/Docs/RP-233707.zip',
         'change-requests/RAN1/source/Rel-18/TSG/RP-233707.zip', None),
        ('tr', 'https://www.3gpp.org/ftp/Specs/archive/38_series/38.867/38867-i00.zip',
         'TR/RAN1/source/38.867/38867-i00.zip', '38867-i00.docx'),
    ]
    inputs = []
    for kind, url, source, member in rows:
        row = dict(kind=kind, url=url, bytes=1, sha256=hashlib.sha256(b'x').hexdigest(),
                   source_path='data/corpus/tsg/RAN/formal/' + source)
        if member:
            row['docx_member'] = member
        if kind == 'tdoc':
            row['tdoc_number'] = 'R1-2311456'
        inputs.append(row)
    return {'formal_samples': dict(wg='RAN1', meeting='TSGR1_115', meeting_id='RAN1#115', inputs=inputs)}


class Response:
    status_code = 200

    def __init__(self, row, body=b'x'):
        self.url = row['url']
        self.headers = {'Content-Length': str(row['bytes'])}
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def iter_content(self, chunk_size):
        yield self.body


class FormalSmokeTests(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory(prefix='spectra-formal-unit-')
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.profile = fixture_profile()

    def test_plan_is_read_only_and_exposes_original_loaders(self):
        with patch.object(Path, 'mkdir', side_effect=AssertionError('write in plan')):
            steps = smoke.plan(self.profile)
        by_id = {row['id']: row for row in steps}
        self.assertEqual(len(by_id), len(steps))
        for name in ['p1.load', 'p2.load.decisions', 'p2.load.roles', 'p2.load.embedded',
                     'p4.load', 'p6.vectors', 'p8.vectors', 'p9.vectors', 'p9.releases.load']:
            self.assertTrue(by_id['formal.' + name]['argv'][0].endswith('.py'))
        self.assertNotIn('argv', by_id['formal.p5.load'])
        self.assertIn('p3.load', by_id['formal.p4.load']['after'])
        self.assertIn('formal.p8.parse', by_id['formal.p8.search-cache']['after'])
        self.assertIn('formal.p8.search-cache', by_id['formal.p8.search']['after'])
        self.assertNotIn('formal.integration', by_id)  # Runner schedules it after updates.

    def integration_fixture(self, *, email=False):
        meeting, agenda = 'tdoc:meeting/RAN1_115', 'tdoc:agenda/RAN1_115-5_1'
        spec, rel19, rel18 = 'tdoc:spec/38_211', 'tdoc:release/Rel_19', 'tdoc:release/Rel_18'
        company, body, cr, pack = 'tdoc:company/Example', 'tdoc:R1-2311456', 'tdoc:R1-2312747', 'tdoc:crpack/RP-233707'
        def write(phase, name, rows):
            target = self.root / f'ontology/output/tsg/RAN/formal/instances/phase-{phase}/RAN1/{name}.jsonld'
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps({'@graph': rows}))
        write(1, 'references', [
            {'@id': meeting, '@type': 'tdoc:Meeting', 'tdoc:meetingNumber': 'RAN1#115'},
            {'@id': agenda, '@type': 'tdoc:AgendaItem'}, {'@id': company, '@type': 'tdoc:Company'},
            {'@id': spec, '@type': 'tdoc:Spec', 'tdoc:specNumber': '38.211'},
            *[{'@id': identity, '@type': 'tdoc:Release', 'tdoc:releaseName': name}
              for identity, name in [(rel18, 'Rel-18'), (rel19, 'Rel-19')]],
        ])
        write(1, 'tdocs', [
            {'@id': body, '@type': 'tdoc:CR', 'tdoc:tdocNumber': 'R1-2311456', 'presentedAt': meeting,
             'belongsTo': agenda, 'submittedBy': [company], 'modifies': spec, 'targetRelease': rel18},
            {'@id': cr, '@type': 'tdoc:CR', 'tdoc:tdocNumber': 'R1-2312747', 'modifies': spec},
        ])
        write(2, 'resolutions_agreements', [
            {'@id': 'tdoc:resolution/fixture', '@type': ['tdoc:Resolution', 'tdoc:Agreement'],
             'resolutionId': 'fixture-resolution', 'madeAt': meeting, 'references': body},
        ])
        # Exercise the actual Phase-3 publisher so the fixture cannot silently
        # reproduce the integration reader's assumptions about its output path.
        parsed = self.root / 'ontology/output/tsg/RAN/formal/parsed_ts/RAN1/ts_38.211_Rel-19.json'
        parsed.parent.mkdir(parents=True)
        parsed.write_text(json.dumps({'spec_number': '38.211', 'release': 'Rel-19',
                                     'sections': [{'sectionId': '38.211-Rel-19-1', 'sectionNumber': '1',
                                                   'sectionTitle': 'Synthetic section', 'level': 1,
                                                   'isVoid': False, 'parentSectionId': None,
                                                   'childSectionIds': []}],
                                     'tables': [], 'figures': []}))
        generator = Path(__file__).resolve().parents[3] / (
            'scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/generate_ts_jsonld.py')
        generator_spec = importlib.util.spec_from_file_location('phase3_generator_fixture', generator)
        module = importlib.util.module_from_spec(generator_spec)
        with patch.object(sys, 'path', list(sys.path)):
            generator_spec.loader.exec_module(module)
        with patch.object(module, 'PROJECT_ROOT', self.root), \
                patch.object(sys, 'argv', [str(generator), '--wg', 'RAN1']), redirect_stdout(io.StringIO()):
            module.main()
        write(4, 'crpacks', [{'@id': pack, '@type': 'tdoc:CRPack', 'tdoc:crPackId': 'RP-233707', 'hasCR': cr}])
        write(4, 'cr_extensions', [
            {'@id': cr, '@type': 'tdoc:CR', 'belongsToCRPack': pack, 'affectsCoreSpec': spec},
        ])
        write(5, 'technical_reports', [
            {'@id': 'tr:38.867', '@type': 'TechnicalReport', 'trNumber': '38.867',
             'trVersion': '18.0.0', 'targetRelease': rel18},
        ])
        if email:
            self.profile['email'] = {'messages': [{'archive_code': '2311C', 'msg_id': 'fixture.2311C'}]}
            target = self.root / 'data/corpus/tsg/RAN/email/RAN1/threads.jsonl'
            target.parent.mkdir(parents=True)
            target.write_text(json.dumps({'thread_key': 'fixture-thread', 'spec_anchors': ['38.211'],
                                         'messages': [{'archive_code': '2311C', 'msg_id': 'fixture.2311C',
                                                       'sender_raw': 'Example Sender'}]}) + '\n')
            for relative in ['scripts/tsg/RAN/email/common/phase-1/email_kg_rows.py',
                             'scripts/tsg/RAN/email/common/phase-0/message_identity.py']:
                target = self.root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(Path(__file__).resolve().parents[3] / relative, target)

    @staticmethod
    def integration_session(mutate=None):
        session = MagicMock()
        def run(query, *, rows):
            if 'count(link)' in query:
                result = [dict(token=row['token'], relationships=1) for row in rows]
            else:
                result = [dict(token=row['token'], nodes=1, valid=1) for row in rows]
            return mutate(query, rows, result) if mutate else result
        session.run.side_effect = run
        return session

    def test_integration_verifies_original_representatives_and_email_easy_bridge_read_only(self):
        self.integration_fixture(email=True)
        with patch.object(Path, 'mkdir', side_effect=AssertionError('integration writes')):
            contract = smoke.integration_contract(self.root, self.profile)
            session = self.integration_session()
            checked = smoke.verify_integration(session, contract)
        self.assertEqual(checked['relationships']['PRESENTED_AT'], 1)
        self.assertEqual(checked['relationships']['MADE_AT'], 1)
        self.assertEqual(checked['relationships']['REFERENCES'], 1)
        self.assertEqual(checked['relationships']['AFFECTS_CORE_SPEC'], 1)
        self.assertEqual(checked['relationships']['ANCHORS'], 1)
        self.assertEqual(checked['relationships']['TARGET_RELEASE'], 2)
        self.assertEqual(checked['nodes']['EmailMessage'], 1)
        emitted_ts = (self.root / TS_EXTENSIONS).read_bytes()
        self.assertIn({'path': TS_EXTENSIONS.as_posix(), 'bytes': len(emitted_ts),
                       'sha256': hashlib.sha256(emitted_ts).hexdigest()}, contract['sources'])
        ts_paths = [row for row in checked['representative_paths']
                    if row['relation'] in {'IN_RELEASE_OF', 'SPEC_IN_RELEASE'}]
        self.assertEqual({row['relation'] for row in ts_paths}, {'IN_RELEASE_OF', 'SPEC_IN_RELEASE'})
        self.assertTrue(all(row['provenance']['path'] == TS_EXTENSIONS.as_posix() for row in ts_paths))
        self.assertTrue(all(path['provenance']['path'] for path in checked['representative_paths']))
        self.assertTrue(any('TRImpact' in item['path'] for item in contract['pending']))
        self.assertTrue(all('MERGE ' not in call.args[0] and 'CREATE ' not in call.args[0]
                            for call in session.run.call_args_list))
        pack = next(row for row in contract['nodes'] if row['label'] == 'CRPack')
        self.assertEqual(pack['properties'], {})  # Original CRPack loader uses crPackId, not id.

    def test_integration_refuses_flat_phase3_file_if_release_aware_output_is_missing(self):
        self.integration_fixture()
        canonical = self.root / TS_EXTENSIONS
        canonical.rename(canonical.parent.parent / canonical.name)
        with self.assertRaises(ValueError) as caught:
            smoke.integration_contract(self.root, self.profile)
        self.assertIn(f'integration source JSON-LD is missing: {TS_EXTENSIONS.as_posix()}', str(caught.exception))

    def test_integration_rejects_missing_or_duplicate_emitted_relationship(self):
        self.integration_fixture()
        contract = smoke.integration_contract(self.root, self.profile)
        for observed in [0, 2]:
            def mutate(query, rows, result):
                if 'link:PRESENTED_AT' in query:
                    result[0]['relationships'] = observed
                return result
            with self.subTest(observed=observed), self.assertRaisesRegex(ValueError, 'PRESENTED_AT'):
                smoke.verify_integration(self.integration_session(mutate), contract)

    def test_integration_rejects_wrong_identity_duplicates_and_same_size_wrong_result(self):
        self.integration_fixture()
        contract = smoke.integration_contract(self.root, self.profile)
        for field, observed in [('valid', 0), ('nodes', 2), ('token', 'different-source-id')]:
            def mutate(query, rows, result):
                if 'count(n)' in query and rows[0]['label'] == 'Tdoc':
                    result[0][field] = observed
                return result
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'unique matching KG identity'):
                smoke.verify_integration(self.integration_session(mutate), contract)

    def test_integration_refuses_source_dangling_or_foreign_meeting(self):
        self.integration_fixture()
        target = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/tdocs.jsonld'
        original = json.loads(target.read_bytes())
        for field, foreign in [('presentedAt', 'tdoc:meeting/RAN1_999'), ('belongsTo', 'tdoc:agenda/missing')]:
            data = deepcopy(original)
            data['@graph'][0][field] = foreign
            target.write_text(json.dumps(data))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'source endpoint is missing'):
                smoke.integration_contract(self.root, self.profile)

    def test_integration_records_source_absent_optional_links_without_inventing_edges(self):
        self.integration_fixture()
        target = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/tdocs.jsonld'
        data = json.loads(target.read_bytes())
        for row in data['@graph']:
            row.pop('modifies', None)
        target.write_text(json.dumps(data))
        target = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-4/RAN1/cr_extensions.jsonld'
        data = json.loads(target.read_bytes())
        data['@graph'][0].pop('affectsCoreSpec')
        target.write_text(json.dumps(data))
        contract = smoke.integration_contract(self.root, self.profile)
        checked = smoke.verify_integration(self.integration_session(), contract)
        self.assertNotIn('AFFECTS_CORE_SPEC', checked['relationships'])
        self.assertNotIn('MODIFIES', checked['relationships'])
        self.assertTrue(any(item['path'] == 'R1-2312747 -> Spec' for item in contract['pending']))

    def test_integration_retains_cover_derived_ts_release_after_meeting_references_are_regenerated(self):
        self.integration_fixture()
        target = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/references.jsonld'
        data = json.loads(target.read_bytes())
        data['@graph'] = [row for row in data['@graph'] if row['@id'] != 'tdoc:release/Rel_19']
        target.write_text(json.dumps(data))
        contract = smoke.integration_contract(self.root, self.profile)
        checked = smoke.verify_integration(self.integration_session(), contract)
        self.assertEqual(checked['relationships']['SPEC_IN_RELEASE'], 1)
        release = next(row for row in contract['nodes'] if row['identity'] == {'releaseName': 'Rel-19'})
        self.assertEqual(release['properties']['id'], 'tdoc:release/Rel_19')

    def test_integration_accepts_original_cr_backfill_without_a_phase1_id(self):
        self.integration_fixture()
        target = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/tdocs.jsonld'
        data = json.loads(target.read_bytes())
        data['@graph'] = [row for row in data['@graph'] if row['@id'] != 'tdoc:R1-2312747']
        target.write_text(json.dumps(data))
        contract = smoke.integration_contract(self.root, self.profile)
        cr = next(row for row in contract['nodes'] if row['label'] == 'CR')
        self.assertEqual(cr['identity'], {'tdocNumber': 'R1-2312747'})
        self.assertEqual(cr['properties'], {})
        checked = smoke.verify_integration(self.integration_session(), contract)
        self.assertEqual(checked['relationships']['BELONGS_TO_CR_PACK'], 1)
        self.assertEqual(checked['relationships']['AFFECTS_CORE_SPEC'], 1)

    def test_formal_search_requires_unique_kg_endpoint_for_each_actual_hit(self):
        for rows in [[{'id': 'R1-2311456', 'nodes': 0}], [{'id': 'R1-2311456', 'nodes': 2}],
                     [{'id': 'another-document', 'nodes': 1}], [{'id': 'R1-2311456', 'nodes': 1}]]:
            session = MagicMock()
            session.run.return_value = rows
            driver = MagicMock()
            driver.__enter__.return_value = driver
            driver.session.return_value.__enter__.return_value = session
            client = SimpleNamespace(qdrant=SimpleNamespace(count=lambda *a, **kw: SimpleNamespace(count=1), close=lambda: None),
                                     search=lambda *a, **kw: [{'tdocNumber': 'R1-2311456'}])
            module = SimpleNamespace(Config=lambda **kw: kw, SearchClient=lambda config: client)
            imports = {'neo4j': SimpleNamespace(GraphDatabase=SimpleNamespace(driver=lambda *a, **kw: driver)),
                       'common': SimpleNamespace(axis=SimpleNamespace(bolt_uri=lambda wg: 'fixture'),
                                                 credentials=SimpleNamespace(neo4j_auth=lambda: ('fixture', 'fixture')))}
            with patch.object(smoke, 'load_module', return_value=module), \
                    patch.object(smoke, 'chunk_receipt', return_value={'chunks': 1, 'documents': ['R1-2311456']}), \
                    patch.dict(sys.modules, imports):
                if rows == [{'id': 'R1-2311456', 'nodes': 1}]:
                    self.assertEqual(smoke.search_and_join(self.root, 6)['KG_joined'], ['R1-2311456'])
                else:
                    with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, 'unique KG document'):
                        smoke.search_and_join(self.root, 6)

    def build_cr_cache_fixture(self):
        builder = self.root / smoke.CR_CACHE_BUILDER
        builder.parent.mkdir(parents=True)
        shutil.copyfile(Path(__file__).resolve().parents[2] / 'tsg/RAN/formal/common/cr_hybrid_search.py', builder)
        source = self.root / 'vectordb/parsed/cr/RAN1/ran1_cr_chunks.json'
        source.parent.mkdir(parents=True)
        source.write_text(json.dumps({'chunks': [
            {'chunkId': 'R1-2312747_header', 'tdocNumber': 'R1-2312747',
             'chunkType': 'header', 'title': 'Sidelink maintenance',
             'text': 'Reason for change: sidelink positioning reference signal maintenance'}]}))
        return smoke.prepare_cr_search_cache(self.root)

    def test_actual_bounded_cr_cache_builder_and_original_reader(self):
        result = self.build_cr_cache_fixture()
        self.assertEqual(result['chunks'], 1)
        self.assertEqual(result['documents'], ['R1-2312747'])
        self.assertEqual(result['builder_mode'], 'local-small')
        self.assertFalse(result['full_corpus_CQ_executed'])
        for key in ('manifest', 'receipt', 'cache'):
            self.assertTrue(result[key]['path'].startswith('logs/common/bootstrap/formal/cr-search/'))
        config = smoke.cr_search_cache_config(self.root)
        module = smoke.load_module(self.root, smoke.CR_CACHE_BUILDER, 'smoke_formal_cache_fixture')
        spec = module.resolve_cache_spec(collection_name='ran1_cr_chunks',
                                        source_path=self.root / 'vectordb/parsed/cr/RAN1/ran1_cr_chunks.json',
                                        cache_root=config['search_cache_root'],
                                        manifest_path=config['search_manifest_path'],
                                        manifest_sha256=config['search_manifest_sha256'])
        with module.SearchCache(spec) as reader:
            self.assertEqual(reader.generation['chunks'], 1)
            self.assertEqual(reader.lexical_features('sidelink positioning', include_body=True)
                             ['positiveEvidenceDocuments'], 1)

    def test_cr_search_cache_refuses_changed_source_manifest_code_or_cache(self):
        result = self.build_cr_cache_fixture()
        paths = [self.root / 'vectordb/parsed/cr/RAN1/ran1_cr_chunks.json',
                 self.root / result['manifest']['path'], self.root / smoke.CR_CACHE_BUILDER,
                 self.root / result['cache']['path']]
        for path in paths:
            before = path.read_bytes()
            with self.subTest(path=path.relative_to(self.root)):
                path.write_bytes(before + b' ')
                try:
                    with self.assertRaisesRegex(ValueError, 'measured generation'):
                        smoke.cr_search_cache_config(self.root)
                finally:
                    path.write_bytes(before)

    def test_cr_search_cache_refuses_external_receipt_cache_path(self):
        self.build_cr_cache_fixture()
        path = self.root / smoke.CR_CACHE_STATE / 'build_receipt.json'
        value = json.loads(path.read_bytes())
        value['cachePath'] = str(self.root / 'outside.sqlite')
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, 'outside its private work state'):
            smoke.cr_search_cache_config(self.root)

    def test_wrong_wg_meeting_and_duplicate_kind_are_rejected(self):
        for field, value in [('wg', 'RAN2'), ('meeting', 'TSGR1_116'), ('meeting_id', 'RAN1#115bis')]:
            profile = deepcopy(self.profile); profile['formal_samples'][field] = value
            with self.assertRaises(ValueError):
                smoke.validate_profile(profile)
        self.profile['formal_samples']['inputs'][0]['kind'] = 'tdoc'
        with self.assertRaises(ValueError):
            smoke.validate_profile(self.profile)

    def test_manifest_paths_and_unpinned_transports_are_rejected(self):
        bad = [('source_path', '../outside'), ('docx_member', '../body.docx'),
               ('url', 'http://www.3gpp.org/ftp/a'), ('url', 'https://example.org/a.zip'),
               ('url', self.profile['formal_samples']['inputs'][1]['url'] + '?extra=1'),
               ('sha256', 'x' * 64), ('bytes', True), ('bytes', smoke.MAX_INPUT_BYTES + 1),
               ('tdoc_number', 'R1-2311457')]
        for field, value in bad:
            with self.subTest(field=field, value=value):
                profile = deepcopy(self.profile)
                profile['formal_samples']['inputs'][1][field] = value
                with self.assertRaises(ValueError):
                    smoke.validate_profile(profile)

    def test_total_download_bound_is_checked(self):
        for row in self.profile['formal_samples']['inputs']:
            row['bytes'] = 2 << 20
        with self.assertRaisesRegex(ValueError, 'total download'):
            smoke.validate_profile(self.profile)

    def test_existing_pinned_source_never_downloads(self):
        row = self.profile['formal_samples']['inputs'][0]
        target = self.root / row['source_path']; target.parent.mkdir(parents=True); target.write_bytes(b'x')
        with patch('requests.get', side_effect=AssertionError('duplicate GET')):
            actual, received = smoke.fetch(self.root, row)
        self.assertEqual(actual, target)
        self.assertFalse(received)

    def test_existing_corruption_is_not_overwritten(self):
        row = self.profile['formal_samples']['inputs'][0]
        target = self.root / row['source_path']; target.parent.mkdir(parents=True); target.write_bytes(b'y')
        with patch('requests.get', side_effect=AssertionError('redownload on corruption')):
            with self.assertRaisesRegex(ValueError, 'existing formal source'):
                smoke.fetch(self.root, row)
        self.assertEqual(target.read_bytes(), b'y')

    def test_received_hash_mismatch_removes_partial(self):
        row = self.profile['formal_samples']['inputs'][0]
        with patch('requests.get', return_value=Response(row, b'y')) as get:
            with self.assertRaisesRegex(ValueError, 'SHA-256 differs at the expected size'):
                smoke.fetch(self.root, row)
        get.assert_called_once()
        self.assertEqual(list(self.root.rglob('.pinned-*')), [])
        self.assertFalse((self.root / row['source_path']).exists())

    def test_response_larger_than_pin_removes_partial(self):
        row = self.profile['formal_samples']['inputs'][0]
        with patch('requests.get', return_value=Response(row, b'xx')) as get:
            with self.assertRaisesRegex(ValueError, r'expected 1 bytes \(received 2\)'):
                smoke.fetch(self.root, row)
        get.assert_called_once()
        self.assertEqual(list(self.root.rglob('.pinned-*')), [])

    def test_other_url_and_permanent_status_fail_without_retry(self):
        row = self.profile['formal_samples']['inputs'][0]
        for field, value, reason in [('url', row['url'] + '/redirect', 'response URL differs'),
                                     ('status_code', 302, 'HTTP 302'),
                                     ('status_code', 403, 'HTTP 403'),
                                     ('status_code', 407, 'HTTP 407')]:
            response = Response(row)
            setattr(response, field, value)
            with self.subTest(field=field, value=value), patch('requests.get', return_value=response) as get:
                with self.assertRaisesRegex(ValueError, reason):
                    smoke.fetch(self.root, row)
                get.assert_called_once()
            self.assertFalse((self.root / row['source_path']).exists())

    def test_short_body_and_transient_http_are_retried_from_zero(self):
        row = self.profile['formal_samples']['inputs'][0]
        busy = Response(row)
        busy.status_code = 429
        short = Response(row, b'')
        complete = Response(row)
        complete.headers = {'Content-Encoding': 'gzip', 'Content-Length': '21'}
        responses = [busy, short, complete]
        with patch('requests.get', side_effect=responses) as get, patch('common.collection_sources.time.sleep') as wait:
            path, received = smoke.fetch(self.root, row)
        self.assertTrue(received)
        self.assertEqual(path.read_bytes(), b'x')
        self.assertEqual(get.call_count, 3)
        self.assertEqual([entry.args for entry in wait.call_args_list], [(1,), (2,)])
        self.assertEqual(list(self.root.rglob('.pinned-*')), [])

    def test_interrupted_transfer_exhausts_the_retry_budget_and_cleans_up(self):
        row = self.profile['formal_samples']['inputs'][0]

        class Interrupted(Response):
            def iter_content(self, chunk_size):
                yield b'x'
                raise ChunkedEncodingError('synthetic confidential proxy detail')

        with patch('requests.get', return_value=Interrupted(row)) as get, patch('common.collection_sources.time.sleep'):
            with self.assertRaisesRegex(ValueError, r'전송이 완료되기 전에 연결이 끊겼습니다.*attempts: 3') as failure:
                smoke.fetch(self.root, row)
            self.assertNotIn('confidential proxy detail', str(failure.exception))
        self.assertEqual(get.call_count, 3)
        self.assertEqual(list(self.root.rglob('.pinned-*')), [])
        self.assertFalse((self.root / row['source_path']).exists())

    def test_tls_and_proxy_errors_are_sanitized_without_retry(self):
        row = self.profile['formal_samples']['inputs'][0]
        for error, expected in ((SSLError, 'TLS 연결 또는 인증서 검증 실패'),
                                (ProxyError, '프록시 연결 실패')):
            with self.subTest(error=error), patch('requests.get', side_effect=error('synthetic secret')) as get:
                with self.assertRaisesRegex(ValueError, expected) as failure:
                    smoke.fetch(self.root, row)
                self.assertNotIn('secret', str(failure.exception))
                get.assert_called_once()

    def test_exact_received_bytes_are_published_once(self):
        row = self.profile['formal_samples']['inputs'][0]
        with patch('requests.get', return_value=Response(row)) as get:
            actual, received = smoke.fetch(self.root, row)
            self.assertTrue(received)
            self.assertEqual(actual.read_bytes(), b'x')
            smoke.fetch(self.root, row)
        self.assertEqual(get.call_count, 1)
        self.assertFalse(get.call_args.kwargs['allow_redirects'])

    def test_symlink_source_refused_without_access(self):
        (self.root / 'data').symlink_to(self.root, target_is_directory=True)
        with patch('requests.get', side_effect=AssertionError('GET for symlink')):
            with self.assertRaisesRegex(ValueError, 'symlink'):
                smoke.fetch(self.root, self.profile['formal_samples']['inputs'][0])

    def test_hostile_zip_members_are_rejected(self):
        for name in ['../escape.docx', '/absolute.docx', 'dir\\body.docx']:
            archive = self.root / 'input.zip'
            with zipfile.ZipFile(archive, 'w') as output:
                output.writestr(name, b'x')
            with self.subTest(name=name), self.assertRaises(ValueError):
                smoke.verify_archive(archive)

    def test_zip_duplicate_and_symlink_are_rejected(self):
        archive = self.root / 'input.zip'
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with zipfile.ZipFile(archive, 'w') as output:
                output.writestr('a.docx', b'x'); output.writestr('a.docx', b'y')
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            smoke.verify_archive(archive)
        info = zipfile.ZipInfo('link.docx'); info.external_attr = (stat.S_IFLNK | 0o777) << 16
        with zipfile.ZipFile(archive, 'w') as output:
            output.writestr(info, 'outside')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            smoke.verify_archive(archive)

    def test_adapter_requires_private_identity_before_original_parser(self):
        with patch.object(smoke, 'prepare_inputs', side_effect=AssertionError('called too soon')):
            with self.assertRaisesRegex(ValueError, 'private smoke work identity'):
                smoke.run_step('formal.p0.inputs', self.root, self.profile)

    def test_original_cli_failure_does_not_return_success_evidence(self):
        (self.root / '.smoke-work.json').write_text(json.dumps({'source_root': str(self.root)}))
        with patch.object(smoke, 'run_cli', side_effect=ValueError('original parser failed')):
            with self.assertRaisesRegex(ValueError, 'original parser failed'):
                smoke.run_step('formal.p5.parse', self.root, self.profile)

    def test_empty_or_wrong_identity_chunks_are_not_accepted(self):
        path = self.root / 'vectordb/parsed/tr/RAN1/38.867/chunks.json'
        path.parent.mkdir(parents=True)
        for value in [{'chunks': []}, {'chunks': [{'text': 'x', 'trNumber': '38.901'}]},
                      {'chunks': [{'text': 'x', 'trNumber': '38.867'}, {'text': 'x'}]},
                      {'chunks': [{'text': '', 'trNumber': '38.867'}]}]:
            path.write_text(json.dumps(value))
            with self.assertRaises(ValueError):
                smoke.chunk_receipt(self.root, 9)

    def test_release_point_reader_closes_clients_without_context_manager_support(self):
        path = self.root / 'vectordb/parsed/tr/RAN1/release-aware/release_groups.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({'wg': 'RAN1', 'trs': {'38.867': {'releases': ['Rel-18']}},
            'latest_groups': [{'identity': 'one'}], 'embed_groups': [], 'stats': {}}))
        class Client:
            closed = False
            def __init__(self, fail):
                self.fail = fail
            def scroll(self, collection, **kwargs):
                if self.fail:
                    raise OSError('readback unavailable')
                return [SimpleNamespace(payload={'trNumber': '38.867', 'isLatest': True,
                    'specReleases': ['Rel-18']})], None
            def close(self):
                self.closed = True
        for failure in (False, True):
            with self.subTest(readback_failure=failure):
                client = Client(failure)
                with patch('qdrant_client.QdrantClient', return_value=client), \
                        patch.object(smoke, 'chunk_receipt', return_value={'chunks': 1}):
                    if failure:
                        with self.assertRaisesRegex(OSError, 'readback unavailable'):
                            smoke.release_receipt(self.root, check_points=True)
                    else:
                        self.assertEqual(smoke.release_receipt(self.root, check_points=True)['points_verified'], 1)
                self.assertTrue(client.closed)

    def test_single_release_receipt_keeps_quality_claim_separate(self):
        path = self.root / 'vectordb/parsed/tr/RAN1/release-aware/release_groups.json'
        path.parent.mkdir(parents=True)
        value = {'wg': 'RAN1', 'trs': {'38.867': {'releases': ['Rel-18']}},
                 'latest_groups': [{'tr': '38.867', 'sectionNumber': '1'}], 'embed_groups': [], 'stats': {}}
        path.write_text(json.dumps(value))
        self.assertFalse(smoke.release_receipt(self.root)['cross_release_quality_evaluated'])
        value['stats']['parse_failures'] = 1; path.write_text(json.dumps(value))
        with self.assertRaises(ValueError):
            smoke.release_receipt(self.root)


if __name__ == '__main__':
    unittest.main()
