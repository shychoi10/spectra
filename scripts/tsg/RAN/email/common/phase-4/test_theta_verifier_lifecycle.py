"""Keep independent theta verification importable and close failed sessions."""
from contextlib import ExitStack, redirect_stdout
import importlib.util
import io
from types import SimpleNamespace
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

PROJECT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(PROJECT / 'scripts/common'))
from common import credentials
from neo4j import GraphDatabase


class ThetaVerifierLifecycleTests(unittest.TestCase):
    def load(self, wg):
        path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/verification/verify_theta_manifest.py'
        spec = importlib.util.spec_from_file_location(f'theta_verifier_fixture_{wg}', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_import_never_reads_records_or_connects(self):
        for wg in range(1, 6):
            with (patch.object(Path, 'read_text', side_effect=AssertionError('record read at import')),
                  patch.object(credentials, 'neo4j_auth') as auth,
                  patch.object(GraphDatabase, 'driver') as connect):
                self.load(wg)
                auth.assert_not_called()
                connect.assert_not_called()

    def test_records_precede_connection_and_session_failure_closes(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for wg in range(1, 6):
                module = self.load(wg)
                directory = root / f'logs/tsg/RAN/email/RAN{wg}/phase-4'
                directory.mkdir(parents=True)
                for name in ('theta_manifest', 'tds_stats', 'sci_stats'):
                    (directory / f's3_{name}.json').write_text('{}')
                with ExitStack() as stack:
                    stack.enter_context(patch.object(module, 'ROOT', root))
                    stack.enter_context(patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    driver = MagicMock()
                    connect = stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
                    (directory / 's3_sci_stats.json').write_text('{broken')
                    with self.assertRaises(json.JSONDecodeError):
                        module.main()
                    connect.assert_not_called()
                    (directory / 's3_tds_stats.json').write_text(json.dumps(dict(groups=[dict(
                        pairs=[dict(tds=v, excluded_reasons=[]) for v in (.1, .2)])])))
                    (directory / 's3_sci_stats.json').write_text(json.dumps(dict(entities=[dict(
                        channel=ch, entity_URI=ch, n=2, sci=.1)
                        for ch in ('tdoc', 'resolution', 'section', 'easy')])))
                    driver.session.side_effect = RuntimeError('synthetic session failure')
                    with self.assertRaisesRegex(RuntimeError, 'synthetic session failure'):
                        module.main()
                    driver.close.assert_called_once()

    def test_ran3_single_observation_and_source_integrity(self):
        module = self.load(3)
        self.assertEqual(module.quartiles([.2]), (.2, .2, .2))
        module.MAN = {}
        module.TDS = dict(groups=[dict(pairs=[dict(tds=.1, excluded_reasons=[])])])
        entities = [dict(channel=ch, entity_URI=ch, n=2, sci=.2)
                    for ch in ('tdoc', 'resolution', 'section', 'easy')]
        module.SCI = dict(entities=entities)
        normal = module.source_values()
        for bad in (None, True, '0.2', float('nan'), float('inf')):
            with patch.dict(entities[0], sci=bad), self.assertRaises(ValueError):
                module.source_values()
        for field, bad in (('channel', 'unknown'), ('entity_URI', ''), ('n', True)):
            with patch.dict(entities[0], {field: bad}), self.assertRaises(ValueError):
                module.source_values()
        entities.append(dict(entities[0]))
        with self.assertRaises(ValueError): module.source_values()
        entities.pop()
        self.assertEqual(module.source_values(), normal)


    def test_ran4_actual_verifier_source_validation_single_observation_and_retry(self):
        self._assert_actual_verifier_source_validation_single_observation_and_retry(4)

    def test_ran5_actual_verifier_source_validation_single_observation_and_retry(self):
        self._assert_actual_verifier_source_validation_single_observation_and_retry(5)

    def _assert_actual_verifier_source_validation_single_observation_and_retry(self, wg):
        module = self.load(wg)
        path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/neo4j/05_theta_manifest.py'
        spec = importlib.util.spec_from_file_location(f'verifier_manifest_fixture_{wg}', path)
        producer = importlib.util.module_from_spec(spec)
        producer._EMAIL_E4_MEASUREMENT_ONLY = True
        # The producer reads credentials at import; this fixture uses no local .env.
        with (patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')),
              patch.object(GraphDatabase, 'driver') as import_connect):
            spec.loader.exec_module(producer)
            import_connect.assert_not_called()
        self.assertEqual(producer.NEO4J_AUTH, ('fixture', 'fixture'))
        scores = [.1, .6, .7, .8, .9, .95, .1, .2, .3, .3, .4, .4]
        rows = [(value, i < 6) for i, value in enumerate(scores)]
        tds = dict(groups=[dict(pairs=[dict(tds=v, excluded_reasons=[]) for v in (.1, .2, .4, .7)])],
                   anchored_intersection=dict(detail=[]))
        sci = dict(entities=[dict(channel=ch, entity_URI=ch, n=2, sci=.2)
                             for ch in ('tdoc', 'resolution', 'section', 'easy')])
        with patch.object(producer, 'EXPECTED_TDS', dict(basis=4, excluded=0)):
            drift = producer.derive_theta_drift(tds)
        approve = {ch: producer.derive_theta_approve(ch, rows) for ch in producer.SEM_CHANNELS}
        hold = {ch: producer.derive_theta_hold(ch, rows, 0.) for ch in producer.SEM_CHANNELS}
        manifest = dict(theta=dict(approve=approve, hold=hold, drift=drift),
            manifest=dict(semantic={ch: dict(total=12, promote_candidates=5, hold_band=7,
                    hold_gate_fail=0, retire_candidates=0) for ch in producer.SEM_CHANNELS},
                drift_review_sections=dict(theta_drift=drift['theta'], n_flagged=0, sections=[]),
                state_writes=0, qdrant_writes=0), audit=dict(identical=True))
        for values in (approve, hold):
            for value in values.values(): value.pop('_theta_raw')
        drift.pop('_theta_raw')
        driver = MagicMock()
        session = driver.session.return_value.__enter__.return_value
        malformed = None
        def query(cypher, **params):
            result = MagicMock()
            if 'RETURN a.relevance_score AS r' in cypher:
                return [dict(r=v) for v in scores]
            if 'RETURN min(a.relevance_score)' in cypher:
                result.single.return_value = dict(m=.1)
                return result
            th, ta, thr = params['th'], params['ta'], params['thr']
            counts = dict(total=len(rows), retire=sum(v < th for v, _ in rows),
                band=sum(th <= v < ta for v, _ in rows),
                promote=sum(v >= ta and gate for v, gate in rows),
                gfail=sum(v >= ta and not gate for v, gate in rows),
                near_ta=sum(abs(v-ta) < 1e-6 for v, _ in rows),
                in_round_gap=sum(th <= v < thr for v, _ in rows))
            if malformed is not None: counts['retire'] = malformed
            result.single.return_value = counts
            return result
        session.run.side_effect = query
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            directory = root / f'logs/tsg/RAN/email/RAN{wg}/phase-4'
            directory.mkdir(parents=True)
            paths = {name: directory / f's3_{name}.json' for name in
                     ('theta_manifest', 'tds_stats', 'sci_stats')}
            stack.enter_context(patch.object(module, 'ROOT', root))
            stack.enter_context(patch.object(credentials, 'neo4j_auth', return_value=('fixture','fixture')))
            connect = stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
            stack.enter_context(redirect_stdout(io.StringIO()))
            def invoke(*, refresh_coherence=True):
                if refresh_coherence:
                    with patch.object(producer, 'EXPECTED_SCI_ENTITIES', len(sci['entities'])):
                        manifest['theta']['coherence'] = producer.derive_theta_coherence(sci)
                for name, value in (('theta_manifest', manifest), ('tds_stats', tds), ('sci_stats', sci)):
                    paths[name].write_text(json.dumps(value))
                previous = {name: path.read_bytes() for name, path in paths.items()}
                try: return module.main()
                finally:
                    self.assertEqual(previous, {name: path.read_bytes() for name, path in paths.items()})
            self.assertEqual(invoke(), 0)
            self.assertEqual(invoke(), 0)
            # One SCI entity per channel is a valid producer distribution.
            for ch in ('tdoc','resolution','section','easy'):
                sci['entities'].append(dict(channel=ch, entity_URI=ch+'2', n=2, sci=.3))
            self.assertEqual(invoke(), 0)
            for bad in (False, -1, '0'):
                malformed = bad
                with self.assertRaises(ValueError): invoke()
                malformed = None
                self.assertEqual(invoke(), 0)
            for field, bad in (('state_writes',False), ('qdrant_writes',False)):
                manifest['manifest'][field] = bad
                self.assertEqual(invoke(), 1)
                manifest['manifest'][field] = 0
                self.assertEqual(invoke(), 0)
            manifest['audit']['identical'] = 1
            self.assertEqual(invoke(), 1)
            manifest['audit']['identical'] = True
            self.assertEqual(invoke(), 0)
            # Corrupt source identities are rejected before opening a driver.
            for field, bad in (('channel','unknown'), ('entity_URI',''), ('n',True),
                               ('sci',True), ('sci','0.2'), ('sci',float('nan'))):
                previous = sci['entities'][0][field]
                sci['entities'][0][field] = bad
                calls = connect.call_count
                try:
                    with self.assertRaises(ValueError): invoke(refresh_coherence=False)
                    self.assertEqual(connect.call_count, calls)
                finally: sci['entities'][0][field] = previous
                self.assertEqual(invoke(), 0)
            sci['entities'].append(dict(sci['entities'][0]))
            calls = connect.call_count
            with self.assertRaises(ValueError): invoke(refresh_coherence=False)
            self.assertEqual(connect.call_count, calls)
            sci['entities'].pop()
            self.assertEqual(invoke(), 0)
            if wg == 5:
                pair = tds['groups'][0]['pairs'][0]
                for field, bad in (('tds', False), ('tds', float('nan')),
                                   ('excluded_reasons', 'excluded')):
                    previous = pair[field]
                    pair[field] = bad
                    calls = connect.call_count
                    try:
                        with self.assertRaises(ValueError): invoke()
                        self.assertEqual(connect.call_count, calls)
                    finally: pair[field] = previous
                    self.assertEqual(invoke(), 0)
                saved_pairs = tds['groups'][0]['pairs']
                for pairs in ([], [saved_pairs[0]], [saved_pairs[0]] * 4):
                    tds['groups'][0]['pairs'] = pairs
                    calls = connect.call_count
                    with self.assertRaises(ValueError): invoke()
                    self.assertEqual(connect.call_count, calls)
                    tds['groups'][0]['pairs'] = saved_pairs
                    self.assertEqual(invoke(), 0)
            for target in (driver.session, session.run):
                saved = target.side_effect
                for exception in (OSError, KeyboardInterrupt):
                    target.side_effect = exception('synthetic verifier failure')
                    try:
                        with self.assertRaises(exception): invoke()
                    finally: target.side_effect = saved
                    self.assertEqual(invoke(), 0)
            self.assertEqual(driver.close.call_count, connect.call_count)
            for call in driver.session.call_args_list:
                self.assertEqual(call.kwargs, {'default_access_mode': module.READ_ACCESS})


class TdsSourceBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/neo4j/02_tds_release_drift.py'
                spec = importlib.util.spec_from_file_location(f'tds_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                module._EMAIL_E4_MEASUREMENT_ONLY = True
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def test_all_wg_reject_invalid_point_identity_and_release_types(self):
        from copy import deepcopy
        point = dict(id=1, payload=dict(specNumber='99.001', sectionNumber='1',
            sectionId='99.001-1', chunkIndex=0, specReleases=['Rel-17']), vector=[1., 0.])
        for module in self.modules:
            grouped, excluded = module.group_points([point])
            self.assertEqual((len(grouped), excluded), (1, []))
            for field, value in (('chunkIndex', True), ('_v2Split', 'false'),
                                 ('sectionId', None), ('specReleases', 'Rel-17')):
                bad = deepcopy(point)
                bad['payload'][field] = value
                with self.subTest(module=module.__name__, field=field), self.assertRaises(ValueError):
                    module.group_points([bad])
            for bad_id in (True, None, ''):
                with self.assertRaises(ValueError):
                    module.group_points([dict(point, id=bad_id)])
            with self.assertRaises(ValueError):
                module.group_points([point, point])
            with self.assertRaises(ValueError):
                module.canonical_sid(None)
            with self.assertRaises((ValueError, SystemExit)):
                module.rel_span(['Rel-17', None])

    def test_each_wg_scroll_target_and_repeated_page_guard(self):
        for module in self.modules:
            urls = []
            def response(request, **kwargs):
                urls.append(request.full_url)
                return io.BytesIO(json.dumps(dict(result=dict(points=[], next_page_offset='repeat'))).encode())
            with patch.object(module.urllib.request, 'urlopen', side_effect=response):
                with self.assertRaisesRegex(ValueError, 'offset 중복'):
                    module.scroll_all_points(with_vector=False)
            self.assertEqual(len(urls), 2)
            self.assertTrue(all(url == f'{module.QDRANT}/collections/{module.COLLECTION}/points/scroll'
                                for url in urls))

    def test_vectors_have_same_nonzero_dimension_and_finite_numeric_components(self):
        for module in self.modules:
            self.assertEqual(module.one_minus_cos([1., 0.], [0., 1.]), 1.)
            self.assertEqual(module.one_minus_cos([1., 0.], [1., 0.]), 0.)
            for left, right in (([], []), ([1.], [1., 1.]), (None, [1.]),
                                ([float('nan')], [1.]), ([float('inf')], [1.]),
                                ([True], [1.]), (['1'], [1.]), ([1e308], [1e308])):
                with self.assertRaises(SystemExit):
                    module.one_minus_cos(left, right)

    def test_empty_basis_precedes_connection_and_failed_query_closes_driver(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for module in self.modules:
                points = [dict(id=i, vector=[1., 0.], payload=dict(
                    specNumber='99.001', sectionNumber='1', chunkIndex=1,
                    sectionId='99.001-1', specReleases=[f'Rel-{i}'])) for i in (1, 2)]
                with ExitStack() as stack:
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    stack.enter_context(patch.object(module.scope_contract, 'require_execution'))
                    for attribute, value in (('EXPECTED_POINTS', 2), ('EXPECTED_GROUPS', 1),
                                             ('EXPECTED_MULTI_GROUPS', 1), ('EXPECTED_ALL_PAIRS', 1)):
                        stack.enter_context(patch.object(module, attribute, value, create=True))
                    stack.enter_context(patch.object(module, '_ROOT', root))
                    output = root / 'output.json'
                    output.write_text('previous complete record')
                    stack.enter_context(patch.object(module, 'STATS_PATH', output))
                    scroll = stack.enter_context(patch.object(module, 'scroll_all_points', return_value=points))
                    driver = MagicMock()
                    connect = stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
                    # Both endpoints use one release span: all pairs are excluded from the TDS basis.
                    points[1]['payload']['specReleases'] = ['Rel-1']
                    with self.assertRaisesRegex(SystemExit, 'TDS 기저가 비어'):
                        module.main([])
                    connect.assert_not_called()
                    self.assertEqual(output.read_text(), 'previous complete record')
                    points[1]['payload']['specReleases'] = ['Rel-2']
                    session = driver.session.return_value.__enter__.return_value
                    session.run.side_effect = RuntimeError('synthetic query failure')
                    with self.assertRaisesRegex(RuntimeError, 'synthetic query failure'):
                        module.main([])
                    driver.close.assert_called_once()
                    self.assertEqual(output.read_text(), 'previous complete record')
                    session.run.side_effect = None
                    session.run.return_value = []
                    module.main([])
                    saved = json.loads(output.read_text())
                    self.assertEqual(saved['pairs_tds_basis'], 1)
                    self.assertEqual(saved['tds_distribution']['mean'], 0.)


class SciSourceBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from common import embedding_registry
        cls.modules = []
        with (patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')),
              patch.object(embedding_registry, 'encoder_for', return_value=SimpleNamespace(dim=2))):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/neo4j/03_sci_semantic_cohesion.py'
                spec = importlib.util.spec_from_file_location(f'sci_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                module._EMAIL_E4_MEASUREMENT_ONLY = True
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def test_scroll_rejects_nonfinite_and_wrong_shape_vectors(self):
        for module in self.modules:
            for vector in ([float('nan'), 1.], [float('inf'), 1.], [[1.], [0.]], 1., [1.]):
                response = dict(result=dict(points=[dict(id=1, payload=dict(chunkId='c', threadKey='t'),
                                                        vector=vector)], next_page_offset=None))
                stream = io.StringIO(json.dumps(response))
                with (patch.object(module, 'EXPECTED_POINTS', 1, create=True),
                      patch.object(module.urllib.request, 'urlopen', return_value=stream)):
                    with self.assertRaises(SystemExit):
                        module.scroll_vectors({'c'}, {'t'})
            stream = io.StringIO(json.dumps(dict(result=dict(points=[dict(id=1,
                payload=dict(chunkId='c', threadKey='t'), vector=[3., 4.])], next_page_offset=None))))
            with (patch.object(module, 'EXPECTED_POINTS', 1, create=True),
                  patch.object(module.urllib.request, 'urlopen', return_value=stream)):
                vectors, sums, counts, total, low, high = module.scroll_vectors({'c'}, {'t'})
            self.assertTrue(module.np.allclose(vectors['c'], [.6, .8]))
            self.assertTrue(module.np.allclose(sums['t'], [.6, .8]))
            self.assertEqual((counts, total, low, high), ({'t': 1}, 1, 5., 5.))

    def test_all_wg_easy_exemptions_require_actual_empty_source_in_measurement_and_main(self):
        from copy import deepcopy
        for module in self.modules:
            with self.subTest(wg=module.WG), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = root / 'data/corpus/tsg/RAN/email' / module.WG / 'threads.jsonl'
                source.parent.mkdir(parents=True)
                records = [dict(wg=module.WG, thread_key=key, messages=[dict(
                    body_original=body, body_original_len=len(body))])
                    for key, body in (('body-a', 'first'), ('body-b', 'second'), ('empty', ''))]
                groups = {ch: {'fresh-' + ch: ['c1', 'c2']}
                          for ch in ('tdoc', 'resolution', 'section')}
                groups['easy'] = {'fresh-easy': ['body-a', 'body-b', 'empty']}
                points = [dict(id=n, payload=dict(chunkId=cid, threadKey=tk))
                          for n, (cid, tk) in enumerate((('c1', 'body-a'), ('c2', 'body-a'),
                                                       ('easy-only', 'body-b')), 1)]
                values = deepcopy(points)
                counts = {'body-a': 2, 'body-b': 1, 'empty': 0}
                sums = {'body-a': module.np.array([2., 0.]), 'body-b': module.np.array([0., 1.]),
                        'empty': module.np.array([0., 0.])}
                def write(rows):
                    source.write_text(''.join(json.dumps(row) + '\n' for row in rows))
                def response(*args, **kwargs):
                    return io.StringIO(json.dumps(dict(result=dict(points=deepcopy(values),
                                                                  next_page_offset=None))))
                write(records)
                with (patch.object(module, '_ROOT', root),
                      patch.object(module, 'EXPECTED_EASY_EXEMPT', 1, create=True),
                      patch.object(module, 'fetch_channel_groups', return_value=(groups, {'active': 3})),
                      patch.object(GraphDatabase, 'driver', return_value=MagicMock()),
                      patch.object(module.urllib.request, 'urlopen', side_effect=response)):
                    measured, _ = module.measure_sci_section()
                    self.assertEqual(measured['easy_exempt'], 1)
                    self.assertEqual(measured['samples'][-1]['members'], ['body-a', 'body-b'])
                    reps, exempt = module.build_easy_reps(sums, counts)
                    self.assertEqual(exempt, {'empty'})
                    self.assertEqual(set(reps), {'body-a', 'body-b'})
                    # An easy-only vector loss must not acquire an empty-body exemption.
                    values[:] = points[:2]
                    with self.assertRaisesRegex(ValueError, '빈 본문과 다릅니다'):
                        module.measure_sci_section()
                    with self.assertRaisesRegex(ValueError, '빈 본문과 다릅니다'):
                        module.build_easy_reps(sums, dict(counts, **{'body-b': 0}))
                    values[:] = points
                    with self.assertRaisesRegex(ValueError, '빈 본문과 다릅니다'):
                        module.build_easy_reps(sums, dict(counts, empty=1))
                    mutations = [records[:1] + records[2:], records + [records[0]],
                                 [dict(records[0], thread_key=None)] + records[1:],
                                 [dict(records[0], wg='other')] + records[1:],
                                 [dict(records[0], messages=[dict(body_original='first', body_original_len=0)])]]
                    for invalid in mutations:
                        write(invalid)
                        with self.assertRaises(ValueError): module.measure_sci_section()
                        with self.assertRaises(ValueError): module.build_easy_reps(sums, counts)
                    source.write_text('{truncated')
                    with self.assertRaises(ValueError): module.measure_sci_section()
                    with self.assertRaises(ValueError): module.build_easy_reps(sums, counts)
                    write(records)
                    self.assertEqual(module.measure_sci_section()[0]['easy_exempt'], 1)
                    self.assertEqual(module.build_easy_reps(sums, counts)[1], {'empty'})

    def test_failed_scope_closes_driver(self):
        for module in self.modules:
            driver = MagicMock()
            with (patch.object(module.scope_contract, 'require_execution'),
                  patch.object(GraphDatabase, 'driver', return_value=driver),
                  patch.object(module, 'fetch_channel_groups', side_effect=SystemExit('synthetic scope mismatch')),
                  redirect_stdout(io.StringIO())):
                with self.assertRaisesRegex(SystemExit, 'synthetic scope mismatch'):
                    module.main([])
            driver.close.assert_called_once()

    def test_ran2_through_ran5_scroll_reject_coerced_components(self):
        for module in self.modules[1:]:
            for vector in ([True, False], ['1', '0'], [1., False], {'x': 1}):
                response = dict(result=dict(points=[dict(id=1, payload=dict(chunkId='c', threadKey='t'),
                                                        vector=vector)], next_page_offset=None))
                with (patch.object(module, 'EXPECTED_POINTS', 1, create=True),
                      patch.object(module.urllib.request, 'urlopen', return_value=io.StringIO(json.dumps(response)))):
                    with self.assertRaisesRegex(SystemExit, '숫자 배열이 아닌'):
                        module.scroll_vectors({'c'}, {'t'})

    def test_ran3_scroll_identity_and_pagination_are_shared_with_ratification(self):
        self.check_scroll_identity_and_pagination(self.modules[2])

    def test_ran4_scroll_identity_and_pagination_are_shared_with_ratification(self):
        self.check_scroll_identity_and_pagination(self.modules[3])

    def test_ran5_scroll_identity_and_pagination_are_shared_with_ratification(self):
        self.check_scroll_identity_and_pagination(self.modules[4])

    def check_scroll_identity_and_pagination(self, module):
        point = dict(payload=dict(chunkId='easy-only', threadKey='t'), vector=[3., 4.])
        for with_vector in (False, True):
            for field in ('chunkId', 'threadKey'):
                for bad in (None, '', True, 7):
                    altered = dict(point, payload=dict(point['payload'], **{field: bad}))
                    response = dict(result=dict(points=[altered], next_page_offset=None))
                    with (self.subTest(with_vector=with_vector, field=field, value=bad),
                          patch.object(module.urllib.request, 'urlopen',
                                       return_value=io.StringIO(json.dumps(response)))):
                        with self.assertRaisesRegex(SystemExit, 'chunkId/threadKey'):
                            list(module.scroll_points(with_vector=with_vector))
            pages = [dict(result=dict(points=[point], next_page_offset=1)),
                     dict(result=dict(points=[point], next_page_offset=None))]
            with patch.object(module.urllib.request, 'urlopen',
                              side_effect=[io.StringIO(json.dumps(p)) for p in pages]):
                with self.assertRaisesRegex(SystemExit, '중복'):
                    list(module.scroll_points(with_vector=with_vector))
            pages = [dict(result=dict(points=[], next_page_offset=1)) for _ in range(2)]
            with patch.object(module.urllib.request, 'urlopen',
                              side_effect=[io.StringIO(json.dumps(p)) for p in pages]):
                with self.assertRaisesRegex(SystemExit, 'offset 반복'):
                    list(module.scroll_points(with_vector=with_vector))
            with patch.object(module.urllib.request, 'urlopen', return_value=io.StringIO(json.dumps(
                    dict(result=dict(points=[point], next_page_offset=None))))):
                self.assertEqual(list(module.scroll_points(with_vector=with_vector)), [point])


    def _check_both_gram_shapes(self, module):
        from itertools import combinations
        rng = module.np.random.default_rng(17)
        for n in (2, 3, 6):
            for dimension in (1, 2, 4):
                vectors = rng.normal(size=(n, dimension))
                vectors /= module.np.linalg.norm(vectors, axis=1)[:, None]
                pairs = [float(a @ b) for a, b in combinations(vectors, 2)]
                mu, variance = module.entity_mu_var(vectors)
                self.assertAlmostEqual(mu, float(module.np.mean(pairs)), places=9)
                self.assertAlmostEqual(variance, float(module.np.var(pairs)), places=9)

    def test_ran4_both_gram_shapes_match_independent_pairwise_oracle(self):
        self._check_both_gram_shapes(self.modules[3])

    def test_ran5_both_gram_shapes_match_independent_pairwise_oracle(self):
        self._check_both_gram_shapes(self.modules[4])

    def _check_actual_main_pairwise_and_retry(self, module):
        from copy import deepcopy
        from itertools import combinations
        vectors = [[1., 0.], [0., 1.], [-1., 0.], [1., 1.],
                   [0., -1.], [.6, .8], [.8, -.6], [.6, -.8]]
        threads = ['t1', 't2', 't3', 't1', 't4', 't5', 't1', 't1']
        points = [dict(id=i, payload=dict(chunkId=f'c{i}', threadKey=tk), vector=v)
                  for i, (v, tk) in enumerate(zip(vectors, threads), 1)]
        groups = dict(tdoc={'u1': ['c1', 'c2', 'c3']},
                      resolution={'u2': ['c1', 'c4', 'c5']},
                      section={'u3': ['c2', 'c4', 'c6']},
                      easy={'u4': ['t1', 't2', 't3', 't4', 't5']})
        expected = {ch: dict(entities=1, edges=n, pairs=n * (n - 1) // 2, d_max=n)
                    for ch, n in (('tdoc', 3), ('resolution', 3), ('section', 3), ('easy', 5))}
        mode, values, current_groups = {'case': 'normal'}, deepcopy(points), deepcopy(groups)
        closed, responses = [], []

        class Driver:
            def session(self, **kwargs):
                if kwargs != dict(default_access_mode=module.READ_ACCESS):
                    raise AssertionError('SCI requires READ access')
                if mode['case'].startswith('session'):
                    raise (KeyboardInterrupt if mode['case'].endswith('_interrupt') else OSError)('session')
                return self
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def run(self, query, **kwargs):
                if mode['case'].startswith('query'):
                    raise (KeyboardInterrupt if mode['case'].endswith('_interrupt') else OSError)('query')
                ch = 'easy' if query == module.CY_EASY else kwargs['ch']
                return [dict(uri=uri, cid=cid, **({'state': 'active'} if ch == 'easy' else {}))
                        for uri, members in current_groups[ch].items() for cid in members]
            def close(self): closed.append(True)

        def urlopen(request, **kwargs):
            if mode['case'].startswith('http'):
                raise (KeyboardInterrupt if mode['case'].endswith('_interrupt') else OSError)('HTTP')
            body = json.loads(request.data)
            page = deepcopy(values[:4] if body.get('offset') is None else values[4:])
            if not body['with_vector']:
                for point in page: point.pop('vector', None)
            offset = 'next' if body.get('offset') is None or mode['case'] == 'offset' else None
            response = io.BytesIO(json.dumps(dict(result=dict(points=page, next_page_offset=offset))).encode())
            responses.append(response)
            return response

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / 'stats.json'
            source = root / 'data/corpus/tsg/RAN/email' / module.WG / 'threads.jsonl'
            source.parent.mkdir(parents=True)
            source.write_text(''.join(json.dumps(dict(wg=module.WG, thread_key=tk,
                messages=[dict(body_original='text', body_original_len=4)])) + '\n'
                for tk in sorted(set(threads))))
            with (patch.multiple(module, _EMAIL_E4_MEASUREMENT_ONLY=False, _ROOT=root,
                    STATS_PATH=output, EXPECTED_POINTS=8, EXPECTED=expected,
                    EXPECTED_TOTAL_PAIRS=19, EXPECTED_EASY_STATES={'active': 5},
                    EXPECTED_EASY_EXEMPT=0, EXPECTED_EASY_VECTOR_PAIRS=10, create=True),
                  patch.object(GraphDatabase, 'driver', side_effect=lambda *a, **kw: Driver()) as connect,
                  patch.object(module.urllib.request, 'urlopen', side_effect=urlopen),
                  redirect_stdout(io.StringIO())):
                def run():
                    module.main([])
                    return json.loads(output.read_text())

                report = run()
                unit = {p['payload']['chunkId']: module.np.array(p['vector']) /
                        module.np.linalg.norm(p['vector']) for p in points}
                reps = {}
                for tk in set(threads):
                    total = sum((unit[p['payload']['chunkId']] for p in points
                                 if p['payload']['threadKey'] == tk), module.np.zeros(2))
                    reps[tk] = total / module.np.linalg.norm(total)
                oracle = {}
                for ch, by_uri in groups.items():
                    for uri, members in by_uri.items():
                        vec = reps if ch == 'easy' else unit
                        pairs = [float(vec[a] @ vec[b]) for a, b in combinations(members, 2)]
                        oracle[ch, uri] = (float(module.np.mean(pairs)), float(module.np.var(pairs)))
                alpha = module.np.std([v[0] for v in oracle.values()]) / module.np.std([v[1] for v in oracle.values()])
                self.assertAlmostEqual(report['alpha']['value'], alpha, places=9)
                for record in report['entities']:
                    mu, variance = oracle[record['channel'], record['entity_URI']]
                    for actual, wanted in ((record['mu'], mu), (record['var'], variance),
                                           (record['sci'], mu - alpha * variance)):
                        self.assertAlmostEqual(actual, wanted, places=9)
                baseline = dict(report)
                baseline.pop('run_ts')
                measured, _ = module.measure_sci_section()
                self.assertEqual((measured['points'], measured['total_pairs'],
                                  measured['easy_vector_pairs'], measured['easy_exempt']), (8, 19, 10, 0))
                for case in ('bool_vector', 'string_vector', 'easy_duplicate', 'missing_thread',
                        'blank_uri', 'bad_chunk', 'nan', 'zero', 'dimension', 'missing_sem',
                        'partial', 'offset', 'http', 'http_interrupt', 'session',
                        'session_interrupt', 'query', 'query_interrupt'):
                    mode['case'], values, current_groups = case, deepcopy(points), deepcopy(groups)
                    if case == 'bool_vector': values[0]['vector'] = [True, False]
                    if case == 'string_vector': values[1]['vector'] = ['0', '1']
                    if case == 'easy_duplicate': values[-1] = deepcopy(values[-2])
                    if case == 'missing_thread': values[-1]['payload'].pop('threadKey')
                    if case == 'blank_uri': current_groups['tdoc'][''] = current_groups['tdoc'].pop('u1')
                    if case == 'bad_chunk': values[-1]['payload']['chunkId'] = True
                    if case == 'nan': values[0]['vector'] = [float('nan'), 0.]
                    if case == 'zero': values[0]['vector'] = [0., 0.]
                    if case == 'dimension': values[0]['vector'] = [1.]
                    if case == 'missing_sem': values[0]['payload']['chunkId'] = 'other'
                    if case == 'partial': values.pop()
                    old = output.read_bytes()
                    with self.subTest(case=case), self.assertRaises((OSError, SystemExit, KeyboardInterrupt)):
                        run()
                    self.assertEqual(output.read_bytes(), old)
                    if case in ('easy_duplicate', 'missing_thread', 'blank_uri', 'bad_chunk', 'missing_sem', 'offset'):
                        with self.assertRaises(SystemExit): module.measure_sci_section()
                    mode['case'], values, current_groups = 'normal', deepcopy(points), deepcopy(groups)
                    recovered = run()
                    recovered.pop('run_ts')
                    self.assertEqual(recovered, baseline)
                for boundary in ('fsync', 'replace'):
                    for fault in (OSError, KeyboardInterrupt):
                        old = output.read_bytes()
                        with patch('common.atomic_io.os.' + boundary, side_effect=fault('publication')), self.assertRaises(fault):
                            run()
                        self.assertEqual(output.read_bytes(), old)
                        self.assertEqual(list(root.glob('.*.tmp')), [])
                        recovered = run()
                        recovered.pop('run_ts')
                        self.assertEqual(recovered, baseline)
                self.assertEqual(len(closed), connect.call_count)
                self.assertTrue(all(response.closed for response in responses))

    def test_ran4_actual_main_matches_pairwise_oracle_preserves_report_and_retries(self):
        self._check_actual_main_pairwise_and_retry(self.modules[3])

    def test_ran5_actual_main_matches_pairwise_oracle_preserves_report_and_retries(self):
        self._check_actual_main_pairwise_and_retry(self.modules[4])


class HealthProbeSourceBoundaryTests(unittest.TestCase):
    def load(self, directory, filename, *, measurement=False, wg=2):
        path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/{directory}/{filename}'
        spec = importlib.util.spec_from_file_location(f'health_fixture_{directory}_{filename}', path)
        module = importlib.util.module_from_spec(spec)
        module._EMAIL_E4_MEASUREMENT_ONLY = measurement
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            spec.loader.exec_module(module)
        return module

    def test_numeric_vectors_and_unique_semantic_point(self):
        module = self.load('verification', 'cq_probe_anchor_health.py')
        for vector in ([True, False], [1., False], ['1', '0'], [float('nan'), 0.]):
            with self.assertRaises(ValueError):
                module._norm(vector)
        module.m03 = SimpleNamespace(COLLECTION='fixture', VEC_DIM=2)
        with patch.object(module, 'scroll_by', return_value=[dict(vector=[3., 4.])]) as scroll:
            self.assertTrue(module.np.allclose(module._semantic_rep('chunk'), [.6, .8]))
            scroll.return_value *= 2
            with self.assertRaisesRegex(RuntimeError, '중복'):
                module._semantic_rep('chunk')

    def test_ccr_rechecks_dual_label_contract_and_recovers(self):
        module = self.load('verification', 'cq_probe_anchor_health.py')
        ccr = self.load('neo4j', '04_ccr_coverage.py', measurement=True)
        module.m04, module.drv = ccr, MagicMock()
        dual = {'cr_pop': 1, 'dual': 1}

        def query(session, cypher):
            if cypher == ccr.CY_STATES:
                return [dict(state='candidate', n=1)]
            if cypher == ccr.CY_SECTION_NODES:
                return []
            if cypher == ccr.CY_CR_DUAL:
                return [dict(dual)]
            label = next(lb for lb in ccr.CLASS_ORDER if cypher == ccr.CY_CLASS.format(label=lb))
            return [dict(pop=0 if label == 'Section' else 1, cov_naive=0, cov_confirmed=0)]

        module.m01 = SimpleNamespace(q=query)
        with ExitStack() as stack:
            for name, value in dict(EXPECTED_STATES={'candidate': 1}, EXPECTED_CR_DUAL=dict(dual),
                    EXPECTED_NAIVE={lb: dict(population=0 if lb == 'Section' else 1, covered=0,
                                            ccr=None if lb == 'Section' else 1.) for lb in ccr.CLASS_ORDER},
                    EXPECTED_PAIRS=dict(kg=0, embedded=0, unembedded=0, embedded_only=0),
                    EXPECTED_TS_POINTS=0).items():
                stack.enter_context(patch.object(ccr, name, value, create=True))
            stack.enter_context(patch.object(ccr, 'scroll_embedded_pairs', return_value=(set(), 0)))
            stack.enter_context(redirect_stdout(io.StringIO()))
            module.cq7()
            self.assertEqual(module.RESULTS[-1]['status'], 'PASS')
            dual['dual'] = 0
            module.cq7()
            self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
            dual['dual'] = 1
            module.cq7()
            self.assertEqual(module.RESULTS[-1]['status'], 'PASS')

    def test_ran3_vector_lookup_and_filtered_scroll_identity(self):
        self._assert_vector_lookup_and_filtered_scroll_identity(3)

    def test_ran4_vector_lookup_and_filtered_scroll_identity(self):
        self._assert_vector_lookup_and_filtered_scroll_identity(4)

    def test_ran5_vector_lookup_and_filtered_scroll_identity(self):
        self._assert_vector_lookup_and_filtered_scroll_identity(5)

    def _assert_vector_lookup_and_filtered_scroll_identity(self, wg):
        module = self.load('verification', 'cq_probe_anchor_health.py', wg=wg)
        for vector in ([True, False], [1., False], ['1', '0'], [float('nan'), 0.]):
            with self.assertRaises(ValueError):
                module._norm(vector)
        self.assertEqual(module._cos([3., 0.], [0., 4.]), 0.)
        for result in ([dict(id='wrong', vector=[1., 0.])],
                       [dict(id=1, vector=[1., 0.])] * 2,
                       [dict(id=1, vector={'a': [1., 0.], 'b': [0., 1.]})]):
            with patch.object(module, '_qpost', return_value=dict(result=result)):
                with self.assertRaises(ValueError):
                    module.retrieve_vec('fixture', 1)
        with patch.object(module, '_qpost', return_value=dict(result=[dict(id=1, vector=[3., 4.])])):
            self.assertEqual(module.retrieve_vec('fixture', 1), [3., 4.])
        if wg in (4, 5):
            for bad in (True, 1.0):
                with patch.object(module, '_qpost', return_value=dict(result=[dict(id=bad, vector=[3., 4.])])):
                    with self.assertRaises(ValueError): module.retrieve_vec('fixture', 1)
            for bad in (True, 1.0, '', ' '):
                with patch.object(module, '_qpost') as transport:
                    with self.assertRaises(ValueError): module.retrieve_vec('fixture', bad)
                    transport.assert_not_called()
            with patch.object(module, '_qpost', return_value=dict(result=[dict(id='fixture', vector=[3., 4.])])):
                self.assertEqual(module.retrieve_vec('fixture', 'fixture'), [3., 4.])

        point = dict(id=1, payload=dict(chunkId='c'), vector=[3., 4.])
        for pages in ((dict(points=[point, point], next_page_offset=None),),
                      (dict(points=[dict(point, payload=dict(chunkId='wrong'))], next_page_offset=None),),
                      (dict(points=[], next_page_offset=1),) * 2):
            with patch.object(module, '_qpost', side_effect=[dict(result=p) for p in pages]):
                with self.assertRaises(ValueError):
                    module.scroll_by('fixture', 'chunkId', 'c')
        pages = [dict(points=[], next_page_offset=1), dict(points=[point], next_page_offset=None)]
        with patch.object(module, '_qpost', side_effect=[dict(result=p) for p in pages]):
            self.assertEqual(module.scroll_by('fixture', 'chunkId', 'c'), [point])
        module.m03 = SimpleNamespace(COLLECTION='fixture', VEC_DIM=2)
        with patch.object(module, 'scroll_by', return_value=[point] * 2):
            with self.assertRaisesRegex(RuntimeError, '중복'):
                module._semantic_rep('c')

    def test_ran3_actual_dispatch_ccr_inputs_and_atomic_recovery(self):
        self._assert_dispatch_ccr_inputs_and_atomic_recovery(3)

    def test_ran4_actual_dispatch_ccr_inputs_and_atomic_recovery(self):
        self._assert_dispatch_ccr_inputs_and_atomic_recovery(4)

    def test_ran5_actual_dispatch_ccr_inputs_and_atomic_recovery(self):
        self._assert_dispatch_ccr_inputs_and_atomic_recovery(5)

    def _assert_dispatch_ccr_inputs_and_atomic_recovery(self, wg):
        from common import atomic_io
        module = self.load('verification', 'cq_probe_anchor_health.py', wg=wg)
        ccr = self.load('neo4j', '04_ccr_coverage.py', measurement=True, wg=wg)
        states, sections = [dict(state='candidate', n=1)], []
        dual = dict(cr_pop=1, dual=1)
        records = {lb: dict(pop=0 if wg in (4, 5) and lb == 'Section' else 1,
                           cov_naive=0, cov_confirmed=0) for lb in ccr.CLASS_ORDER}
        driver = MagicMock()
        session = driver.session.return_value.__enter__.return_value
        def query(cypher, **params):
            if cypher == ccr.CY_STATES:
                return states
            if cypher == ccr.CY_SECTION_NODES:
                return sections
            if cypher == ccr.CY_CR_DUAL:
                return [dict(dual)]
            return [records[next(lb for lb in ccr.CLASS_ORDER if cypher == ccr.CY_CLASS.format(label=lb))]]
        session.run.side_effect = query
        demo = SimpleNamespace(WG=f'RAN{wg}', NEO4J_URI='fixture', NEO4J_AUTH=('fixture', 'fixture'),
            q=lambda ses, cypher: list(ses.run(cypher)), scope_contract=ccr.scope_contract)
        real_order = module.ORDER
        # Exercise the actual dispatch/input/CCR/output boundary. The other nine CQ
        # predicates are explicit PASS stubs outside this lifecycle test's scope.
        order = [(cid, fn if cid == 'CQ-4-7' else
                  lambda cid=cid: module.record(cid, 'PASS', {}, {})) for cid, fn in real_order]
        def load(name, path):
            return ccr if name == 'ccr04' else SimpleNamespace() if name == 'sci03' else demo
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            for filename in ('s3_release_supersession_si_stats.json', 's3_theta_manifest.json',
                             's3_tds_stats.json'):
                (root / filename).write_text('{}')
            channels = ('tdoc', 'resolution', 'section', 'easy')
            sci = dict(entities=[dict(channel=ch, entity_URI=f'fixture-{ch}', n=2,
                                     sci=.2, mu=.3, var=.1) for ch in channels])
            groups = {ch: {f'fixture-{ch}': [f'{ch}-a', f'{ch}-b']} for ch in channels}
            sci_contract = ccr.scope_contract.sci_measurement_samples(groups, set())
            contract_file = root / 'scope-contract.json'
            contract_file.write_text(json.dumps(dict(wg=f'RAN{wg}', ratifications=[dict(
                sections=dict(scope={}, transition={}, audit={}, qdrant={}, sci=sci_contract))])))
            stack.enter_context(patch.object(ccr.scope_contract, 'contract_path', return_value=contract_file))
            questions = [dict(id=cid, blocking=True) for cid, _ in order]
            def inputs():
                (root / 's3_sci_stats.json').write_text(json.dumps(sci))
                (root / 'cq_test_dataset.json').write_text(json.dumps(dict(questions=questions)))
            inputs()
            output = root / 'cq_anchor_results.json'
            for name, value in dict(EXPECTED_STATES={'candidate': 1}, EXPECTED_CR_DUAL=dict(dual),
                    EXPECTED_NAIVE={lb: dict(population=records[lb]['pop'], covered=0,
                                            ccr=1. if records[lb]['pop'] else None) for lb in ccr.CLASS_ORDER},
                    EXPECTED_PAIRS=dict(kg=0, embedded=0, unembedded=0, embedded_only=0),
                    EXPECTED_TS_POINTS=0).items():
                stack.enter_context(patch.object(ccr, name, value, create=True))
            stack.enter_context(patch.object(ccr, 'scroll_embedded_pairs', return_value=(set(), 0)))
            stack.enter_context(patch.object(module, 'P4', root))
            stack.enter_context(patch.object(module, 'ORDER', order))
            stack.enter_context(patch.object(module, 'load_module', side_effect=load))
            connect = stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
            stack.enter_context(redirect_stdout(io.StringIO()))
            def run(expected):
                with self.assertRaises(SystemExit) as error:
                    module.run([])
                self.assertEqual(error.exception.code, expected)
                return json.loads(output.read_text())
            normal = run(0)
            for invalid in ('duplicate_question', 'missing_question', 'duplicate_entity', 'unknown_channel'):
                old = output.read_bytes()
                old_questions, old_entities = list(questions), list(sci['entities'])
                if invalid == 'duplicate_question': questions.append(dict(questions[0]))
                if invalid == 'missing_question': questions.pop()
                if invalid == 'duplicate_entity': sci['entities'].append(dict(sci['entities'][0]))
                if invalid == 'unknown_channel': sci['entities'][0] = dict(channel='unknown', entity_URI='x')
                inputs()
                calls = connect.call_count
                with self.assertRaises(ValueError): module.run([])
                self.assertEqual(connect.call_count, calls)
                self.assertEqual(output.read_bytes(), old)
                questions[:], sci['entities'][:] = old_questions, old_entities
                inputs()
                run(0)
            dual['dual'] = 0
            failed = run(1)
            self.assertFalse(failed['all_pass'])
            dual['dual'] = 1
            run(0)
            states.append(dict(states[0]))
            self.assertEqual(run(1)['results'][6]['status'], 'FAIL')
            states.pop()
            records['Section']['cov_confirmed'] = 1
            self.assertEqual(run(1)['results'][6]['status'], 'FAIL')
            records['Section']['cov_confirmed'] = 0
            for operation in ('fsync', 'replace'):
                for exception in (OSError, KeyboardInterrupt):
                    old = output.read_bytes()
                    with patch.object(atomic_io.os, operation, side_effect=exception('synthetic publish failure')):
                        with self.assertRaises(exception): module.run([])
                    self.assertEqual(output.read_bytes(), old)
                    self.assertFalse(list(root.glob('*.tmp')))
                    run(0)
            repeated = run(0)
            for result in (normal, repeated): result.pop('run_ts')
            self.assertEqual(normal, repeated)
            self.assertEqual(driver.close.call_count, connect.call_count)


    def test_ran4_stale_predicate_uses_native_scope_and_boundary_rows(self):
        module = self.load('verification', 'cq_probe_anchor_health.py', wg=4)
        demo = self.load('neo4j', '01_release_supersession_demo.py', measurement=True, wg=4)
        scope = [dict(hub='99.001', n_anchor=1, variant_releases=['Rel-18'])]
        boundaries = [dict(rel='Rel-18', boundary_mtg=100)]
        edges = [dict(threadKey='thread1', state='stale', tv='2020-01-01T00:00:00Z')]
        driver = MagicMock()
        session = driver.session.return_value.__enter__.return_value
        def query(cypher, **params):
            if cypher == demo.CY_SCOPE: return scope
            if cypher == demo.CY_BOUNDARY: return boundaries
            if cypher == demo.CY_MEETING_DATES: return [dict(v='2024-01-01T00:00:00Z')]
            if cypher == demo.CY_HUB_EDGES: return edges
            if cypher == module.CY_TOTAL_STALE: return [dict(n=1)]
            raise AssertionError(cypher)
        session.run.side_effect = query
        with (patch.object(module, 'm01', demo), patch.object(module, 'drv', driver),
              patch.object(module, 'SCOPE', dict(hubs_total=1, hubs_decidable=1,
                  population=1, population_decidable=1)),
              patch.object(module, 'TRANSITION', dict(stale_total=1)),
              redirect_stdout(io.StringIO())):
            module.cq2()
            self.assertEqual(module.RESULTS[-1]['status'], 'PASS')
            normal = module.RESULTS[-1]
            for container, field, bad in ((scope[0], 'variant_releases', ['Rel-18', 'bad']),
                    (scope[0], 'n_anchor', True), (scope[0], 'hub', ''),
                    (scope[0], 'variant_releases', 'Rel-18'),
                    (boundaries[0], 'boundary_mtg', True)):
                previous = container[field]
                container[field] = bad
                module.guard('CQ-4-2', module.cq2)
                self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
                container[field] = previous
                module.cq2()
                self.assertEqual(module.RESULTS[-1], normal)
            scope.append(dict(scope[0]))
            module.guard('CQ-4-2', module.cq2)
            self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
            scope.pop()
            module.cq2()
            self.assertEqual(module.RESULTS[-1], normal)
            edges[0]['tv'] = '2025-01-01T00:00:00Z'
            module.cq2()
            self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
            edges[0]['tv'] = '2020-01-01T00:00:00Z'
            module.cq2()
            self.assertEqual(module.RESULTS[-1], normal)

    def test_ran5_exempt_scope_native_inputs_and_rerun(self):
        module = self.load('verification', 'cq_probe_anchor_health.py', wg=5)
        demo = self.load('neo4j', '01_release_supersession_demo.py', measurement=True, wg=5)
        scope = [dict(hub='99.001', n_anchor=1, variant_releases=['Rel-16', 'Rel-17'])]
        boundaries = [dict(rel=f'Rel-{n}', boundary_mtg=n) for n in (16, 17)]
        si = dict(release_supersession_exempt=True, numerator_stale=0,
                  denominator_decidable_population=1, si_value=None,
                  undecidable_hub_count=0, undecidable_anchor_count=0)
        driver = MagicMock()
        session = driver.session.return_value.__enter__.return_value
        def query(cypher, **params):
            if cypher == demo.CY_SCOPE: return scope
            if cypher == demo.CY_BOUNDARY: return boundaries
            if cypher == demo.CY_MEETING_DATES:
                return [dict(v='2020-01-01T00:00:00Z' if params['mtg'] == 16 else '2019-01-01T00:00:00Z')]
            if cypher == module.CY_TOTAL_STALE: return [dict(n=0)]
            raise AssertionError(cypher)
        session.run.side_effect = query
        with (patch.object(module, 'm01', demo), patch.object(module, 'drv', driver),
              patch.object(module, 'SI', dict(si=si)),
              patch.object(module, 'SCOPE', dict(hubs_total=1, hubs_decidable=1,
                  population=1, population_decidable=1)),
              patch.object(module, 'TRANSITION', dict(stale_total=0, si_value=None,
                  era_inversions=[[16, 17]], release_supersession_exempt=True)),
              redirect_stdout(io.StringIO())):
            for fn in (module.cq2, module.cq4):
                fn()
                self.assertEqual(module.RESULTS[-1]['status'], 'PASS')
                normal = module.RESULTS[-1]
                si['release_supersession_exempt'] = 'false'
                module.guard(normal['id'], fn)
                self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
                si['release_supersession_exempt'] = True
                fn()
                self.assertEqual(module.RESULTS[-1], normal)
            for container, field, bad in ((scope[0], 'n_anchor', True),
                    (scope[0], 'hub', ''), (scope[0], 'variant_releases', ['bad']),
                    (boundaries[0], 'boundary_mtg', True)):
                previous = container[field]
                container[field] = bad
                module.guard('CQ-4-2', module.cq2)
                self.assertEqual(module.RESULTS[-1]['status'], 'FAIL')
                container[field] = previous
                module.cq2()
                self.assertEqual(module.RESULTS[-1]['status'], 'PASS')

    def test_ran4_declared_source_and_theta_channel_completeness(self):
        self._assert_declared_source_and_theta_channel_completeness(4)

    def test_ran5_declared_source_and_theta_channel_completeness(self):
        self._assert_declared_source_and_theta_channel_completeness(5)

    def _assert_declared_source_and_theta_channel_completeness(self, wg):
        module = self.load('verification', 'cq_probe_anchor_health.py', wg=wg)
        names = ('01_release_supersession_demo.py', '02_tds_release_drift.py',
                 '03_sci_semantic_cohesion.py', '04_ccr_coverage.py', '05_theta_manifest.py')
        semantic = {ch: {} for ch in ('tdoc', 'resolution', 'section')}
        deterministic = {ch: dict(n=1, match_key_ok=1, mismatch=0, non_target_label=0,
                                  recomputation='a.match_key = target')
                         for ch in (('meeting', 'cr') if wg == 5 else ('meeting', 'agenda', 'cr'))}
        theta = dict(approve=dict(semantic), hold=dict(semantic),
                     coherence={**semantic, 'easy': {}})
        manifest = dict(semantic=semantic, deterministic=deterministic,
                        qdrant_writes=0, state_writes=0)
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            for name in names: (root / name).write_text('# synthetic source\n')
            stack.enter_context(patch.object(module, 'NEO4J_DIR', root))
            stack.enter_context(patch.object(module, 'MAN', dict(manifest=manifest, theta=theta)))
            stack.enter_context(patch.object(module, 'QDRANT_PTS',
                dict(ts_sections_points=1, email_chunks_points=1)))
            transport = stack.enter_context(patch.object(module, '_qpost',
                return_value=dict(result=dict(count=1))))
            stack.enter_context(redirect_stdout(io.StringIO()))
            def check(fn, expected):
                fn()
                self.assertEqual(module.RESULTS[-1]['status'], expected)
            check(module.cq9, 'PASS')
            for name in names:
                (root / name).unlink()
                check(module.cq9, 'FAIL')
                (root / name).write_text('# synthetic source\n')
                check(module.cq9, 'PASS')
            for key in ('qdrant_writes', 'state_writes'):
                manifest[key] = False
                check(module.cq9, 'FAIL')
                manifest[key] = 0
                check(module.cq9, 'PASS')
            (root / names[0]).write_text('url = "https://api.openai.com/v1/embeddings"\n')
            check(module.cq9, 'FAIL')
            (root / names[0]).write_text('# synthetic source\n')
            check(module.cq9, 'PASS')
            transport.return_value = dict(result=dict(count=True))
            with self.assertRaises(ValueError): module.cq9()
            transport.return_value = dict(result=dict(count=1))
            check(module.cq9, 'PASS')
            check(module.cq10, 'PASS')
            for channel_set in theta.values():
                previous = dict(channel_set)
                channel_set.clear()
                check(module.cq10, 'FAIL')
                channel_set.update(previous)
                check(module.cq10, 'PASS')
                channel_set['meeting'] = {}
                check(module.cq10, 'FAIL')
                del channel_set['meeting']
                check(module.cq10, 'PASS')
            for field, bad in (('non_target_label', 1), ('non_target_label', False),
                               ('recomputation', True), ('recomputation', ' ')):
                previous = deterministic['cr'][field]
                deterministic['cr'][field] = bad
                check(module.cq10, 'FAIL')
                deterministic['cr'][field] = previous
                check(module.cq10, 'PASS')


class CcrSourceBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/neo4j/04_ccr_coverage.py'
                spec = importlib.util.spec_from_file_location(f'ccr_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                module._EMAIL_E4_MEASUREMENT_ONLY = True
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def test_scope_failure_closes_driver_and_preserves_previous_report(self):
        for module in self.modules:
            driver = MagicMock()
            driver.session.side_effect = RuntimeError('synthetic CCR query failure')
            with (patch.object(module.scope_contract, 'require_execution'),
                  patch.object(GraphDatabase, 'driver', return_value=driver)):
                with self.assertRaisesRegex(RuntimeError, 'synthetic CCR query failure'):
                    module.main([])
            driver.close.assert_called_once()

    def test_empty_ratified_classes_keep_null_denominators(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for module in self.modules:
                driver = MagicMock()
                session = driver.session.return_value.__enter__.return_value
                def query(cypher):
                    if cypher == module.CY_STATES or cypher == module.CY_SECTION_NODES:
                        return []
                    result = MagicMock()
                    if cypher == module.CY_CR_DUAL:
                        result.single.return_value = dict(cr_pop=0, dual=0)
                    else:
                        result.single.return_value = dict(pop=0, cov_naive=0, cov_confirmed=0)
                    return result
                session.run.side_effect = query
                output = root / f'{module.WG}.json'
                with ExitStack() as stack:
                    for name, value in dict(_ROOT=root, STATS_PATH=output, EXPECTED_STATES={},
                            EXPECTED_NAIVE={lb: dict(population=0, covered=0, ccr=None)
                                            for lb in module.CLASS_ORDER},
                            EXPECTED_CR_DUAL=dict(cr_pop=0, dual=0), EXPECTED_TS_POINTS=0,
                            EXPECTED_PAIRS=dict(kg=0, embedded=0, unembedded=0, embedded_only=0),
                            NOTE_CR='fixture', NOTE_SECTION='fixture').items():
                        stack.enter_context(patch.object(module, name, value, create=True))
                    stack.enter_context(patch.object(module.scope_contract, 'require_execution'))
                    stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
                    stack.enter_context(patch.object(module, 'scroll_embedded_pairs', return_value=(set(), 0)))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    self.assertEqual(module.main([]), 0)
                    saved = json.loads(output.read_text())
                    self.assertIsNone(saved['classes']['Section']['naive']['ccr'])
                    self.assertIsNone(saved['classes']['Section']['measurability']['measurable_denominator']['naive']['ccr'])
                    # A different ratified population still fails the original gate.
                    module.EXPECTED_NAIVE['Section'] = dict(population=1, covered=0, ccr=1.)
                    self.assertEqual(module.main([]), 1)
                self.assertEqual(driver.close.call_count, 2)

    def test_ran3_actual_main_measurement_identity_and_atomic_recovery(self):
        self._assert_ccr_identity_and_recovery(self.modules[2])

    def test_ran4_actual_main_measurement_identity_and_atomic_recovery(self):
        self._assert_ccr_identity_and_recovery(self.modules[3])

    def test_ran5_actual_main_measurement_identity_and_atomic_recovery(self):
        self._assert_ccr_identity_and_recovery(self.modules[4])

    def _assert_ccr_identity_and_recovery(self, module):
        from common import atomic_io
        state_rows = [dict(state='candidate', n=1)]
        sections = [dict(sid=f'99.001-Rel-18-{i}', anchored=i == 1,
                         anchored_confirmed=False) for i in (1, 2)]
        records = {lb: dict(pop=2 if lb == 'Section' else 0,
                           cov_naive=1 if lb == 'Section' else 0, cov_confirmed=0)
                   for lb in module.CLASS_ORDER}
        expected = {lb: dict(population=r['pop'], covered=r['cov_naive'],
                             ccr=.5 if lb == 'Section' else None) for lb, r in records.items()}
        points = [dict(id=i, payload=dict(specNumber='99.001', sectionNumber='1')) for i in (1, 2)]
        mode = None
        responses = []

        def query(cypher):
            if cypher == module.CY_STATES:
                return state_rows
            if cypher == module.CY_SECTION_NODES:
                return sections
            result = MagicMock()
            result.single.return_value = (dict(cr_pop=0, dual=0) if cypher == module.CY_CR_DUAL else
                next(records[lb] for lb in module.CLASS_ORDER if cypher == module.CY_CLASS.format(label=lb)))
            return result

        def scroll(request, **kwargs):
            body = json.loads(request.data)
            self.assertFalse(body['with_vector'])
            if mode in ('http', 'http_interrupt'):
                raise (KeyboardInterrupt if mode == 'http_interrupt' else OSError)('synthetic HTTP failure')
            index = int('offset' in body)
            response = io.StringIO(json.dumps(dict(result=dict(
                points=[] if mode == 'offset' else [points[index]],
                next_page_offset=1 if not index or mode == 'offset' else None))))
            responses.append(response)
            return response

        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            output = root / 'ccr.json'
            driver = MagicMock()
            session = driver.session.return_value.__enter__.return_value
            session.run.side_effect = query
            for name, value in dict(_ROOT=root, STATS_PATH=output, EXPECTED_STATES={'candidate': 1},
                    EXPECTED_NAIVE=expected, EXPECTED_CR_DUAL=dict(cr_pop=0, dual=0), EXPECTED_TS_POINTS=2,
                    EXPECTED_PAIRS=dict(kg=2, embedded=1, unembedded=1, embedded_only=0),
                    NOTE_CR='fixture', NOTE_SECTION='fixture').items():
                stack.enter_context(patch.object(module, name, value, create=True))
            stack.enter_context(patch.object(module.scope_contract, 'require_execution'))
            stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
            stack.enter_context(patch.object(module.urllib.request, 'urlopen', side_effect=scroll))
            stack.enter_context(redirect_stdout(io.StringIO()))
            self.assertEqual(module.main([]), 0)
            normal = json.loads(output.read_text())
            measured, _meta = module.measure_ccr_section()
            self.assertEqual(measured['naive'], expected)
            self.assertEqual(measured['pairs'], module.EXPECTED_PAIRS)
            self.assertEqual(normal['classes']['Section']['measurability']['nodes'],
                             dict(measurable=1, unmeasurable=1))
            old = output.read_bytes()
            for container, key, bad in ((records['Section'], 'cov_confirmed', 2),
                    (records['Section'], 'cov_naive', True),
                    (records['Section'], 'cov_confirmed', True),
                    (records['Section'], 'pop', -1),
                    (records['Section'], 'cov_naive', 3), (sections[0], 'sid', '99.001-Rel-x-1'),
                    (sections[0], 'anchored', 'false'), (sections[1], 'sid', sections[0]['sid']),
                    (points[1], 'id', 1), (points[0]['payload'], 'sectionNumber', 1),
                    (state_rows[0], 'n', True)):
                original = container[key]
                container[key] = bad
                for call in (lambda: module.main([]), module.measure_ccr_section):
                    with self.assertRaises(ValueError):
                        call()
                    self.assertEqual(output.read_bytes(), old)
                container[key] = original
                self.assertEqual(module.main([]), 0)
                old = output.read_bytes()
            if module.WG in ('RAN4', 'RAN5'):
                for field, bad in (('anchored', False), ('anchored_confirmed', True)):
                    original = sections[0][field]
                    sections[0][field] = bad
                    for call in (lambda: module.main([]), module.measure_ccr_section):
                        with self.assertRaises(ValueError): call()
                        self.assertEqual(output.read_bytes(), old)
                    sections[0][field] = original
                    self.assertEqual(module.main([]), 0)
                    old = output.read_bytes()
            state_rows.append(dict(state='candidate', n=1))
            for call in (lambda: module.main([]), module.measure_ccr_section):
                with self.assertRaises(ValueError): call()
                self.assertEqual(output.read_bytes(), old)
            state_rows.pop()
            self.assertEqual(module.main([]), 0)
            old = output.read_bytes()
            for mode in ('http', 'http_interrupt', 'offset'):
                for call in (lambda: module.main([]), module.measure_ccr_section):
                    with self.assertRaises((OSError, ValueError, KeyboardInterrupt)):
                        call()
                    self.assertEqual(output.read_bytes(), old)
            mode = None
            self.assertEqual(module.main([]), 0)
            old = output.read_bytes()
            for target in (driver.session, session.run):
                saved_effect = target.side_effect
                for failure in (OSError('synthetic query failure'), KeyboardInterrupt()):
                    target.side_effect = failure
                    try:
                        for call in (lambda: module.main([]), module.measure_ccr_section):
                            with self.assertRaises(type(failure)): call()
                            self.assertEqual(output.read_bytes(), old)
                    finally:
                        target.side_effect = saved_effect
                    self.assertEqual(module.main([]), 0)
                    old = output.read_bytes()
            for operation in ('fsync', 'replace'):
                for failure in (OSError('synthetic publication failure'), KeyboardInterrupt()):
                    with patch.object(atomic_io.os, operation, side_effect=failure):
                        with self.assertRaises(type(failure)):
                            module.main([])
                    self.assertEqual(output.read_bytes(), old)
                    self.assertEqual(list(root.iterdir()), [output])
                    self.assertEqual(module.main([]), 0)
                    old = output.read_bytes()
            state_rows[0]['n'] = 2
            self.assertEqual(module.main([]), 1)
            self.assertEqual(json.loads(output.read_text())['gates']['state_preservation'], 'FAIL')
            state_rows[0]['n'] = 1
            self.assertEqual(module.main([]), 0)
            repeated = json.loads(output.read_text())
            normal.pop('run_ts')
            repeated.pop('run_ts')
            self.assertEqual(normal, repeated)
            self.assertEqual(driver.close.call_count, driver.session.call_count)
            driver.session.assert_called_with(default_access_mode=module.READ_ACCESS)
            self.assertTrue(all(response.closed for response in responses))


class ThetaManifestSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/neo4j/05_theta_manifest.py'
                spec = importlib.util.spec_from_file_location(f'manifest_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def test_nonfinite_inputs_cannot_be_classified_or_reported(self):
        for module in self.modules:
            with redirect_stdout(io.StringIO()):
                for bad in (float('nan'), float('inf'), True, '0.8', None):
                    with self.assertRaises(SystemExit):
                        module.classify('tdoc', [(bad, True)], .7, .5)
                    with self.assertRaises(SystemExit):
                        module.classify('tdoc', [(.8, True)], bad, .5)
                    with self.assertRaises(SystemExit):
                        module.fd_params([.1, bad, .9])
                    with self.assertRaises(SystemExit):
                        module.tukey_fences([bad])
                self.assertEqual(module.classify('tdoc', [(.4, True), (.6, True), (.8, True), (.8, False)], .7, .5),
                    dict(promote_candidates=1, hold_band=1, hold_gate_fail=1, hold_total=2, retire_candidates=1, total=4))
                self.assertIsNone(module.fd_params([]))
                self.assertEqual(module.tukey_fences([1.]), (1., 1., 1., 1.))

    def test_ran3_source_record_identities_and_grouped_counts(self):
        self._assert_manifest_record_identities(self.modules[2])

    def test_ran4_source_record_identities_and_grouped_counts(self):
        self._assert_manifest_record_identities(self.modules[3])

    def test_ran5_source_record_identities_and_grouped_counts(self):
        self._assert_manifest_record_identities(self.modules[4])

    def _assert_manifest_record_identities(self, module):
        session = MagicMock()
        record = dict(r=.8, cbm=False, cmm=False, cbtd=True, cso=None, tier='academic', cid='c1')
        session.run.return_value = [record]
        self.assertEqual(len(module.fetch_semantic(session, 'section')), 1)
        with redirect_stdout(io.StringIO()):
            for field in ('tier', 'cid'):
                for bad in (None, '', True, 1):
                    with patch.dict(record, {field: bad}), self.assertRaises(SystemExit):
                        module.fetch_semantic(session, 'section')
            for rows in ([dict(state='candidate', n=True)], [dict(state='', n=1)],
                         [dict(state='candidate', n=1)] * 2):
                session.run.return_value = rows
                with self.assertRaises(SystemExit):
                    module.grouped_counts(session, 'fixture', 'state')
        session.run.return_value = [dict(state='candidate', n=1)]
        self.assertEqual(module.grouped_counts(session, 'fixture', 'state'), {'candidate': 1})
        entities = [dict(channel=ch, entity_URI=f'{ch}{i}', sci=v, n=2)
                    for ch in module.SCI_CHANNELS for i, v in enumerate((.1, .2))]
        with patch.object(module, 'EXPECTED_SCI_ENTITIES', 8), redirect_stdout(io.StringIO()):
            normal = module.derive_theta_coherence(dict(entities=entities))
            self.assertEqual(sum(value['n'] for value in normal.values()), 8)
            for field, bad in (('channel', 'unknown'), ('entity_URI', entities[1]['entity_URI']),
                               ('n', True), ('n', 1), ('sci', float('nan'))):
                with patch.dict(entities[0], {field: bad}), self.assertRaises(SystemExit):
                    module.derive_theta_coherence(dict(entities=entities))
            self.assertEqual(module.derive_theta_coherence(dict(entities=entities)), normal)
        with (patch.object(module, 'EXPECTED_TDS', dict(basis=2, excluded=1, intersection=1)),
              redirect_stdout(io.StringIO())):
            pair = dict(tds=None, excluded_reasons=['same_span'])
            tds = dict(groups=[dict(pairs=[dict(tds=.1, excluded_reasons=[]),
                                         dict(tds=.2, excluded_reasons=[]), pair])])
            self.assertEqual(module.derive_theta_drift(tds)['basis_n'], 2)
            with patch.dict(pair, excluded_reasons='same_span'), self.assertRaises(SystemExit):
                module.derive_theta_drift(tds)
            detail = dict(sectionId='', groups=[dict(pair_tds=[.4])])
            with self.assertRaises(SystemExit):
                module.drift_review(dict(anchored_intersection=dict(detail=[detail])), .3)
            detail['sectionId'] = '99.001-1'
            self.assertEqual(module.drift_review(dict(anchored_intersection=dict(detail=[detail])), .3)[0]
                             ['n_pairs_ge_theta'], 1)

    def test_ran4_actual_manifest_source_audits_publication_and_retry(self):
        self._assert_actual_manifest(self.modules[3])

    def test_ran5_actual_manifest_source_audits_publication_and_retry(self):
        self._assert_actual_manifest(self.modules[4])

    def test_ran1_actual_manifest_uses_selected_scope(self):
        self._assert_actual_manifest(self.modules[0], full=False)

    def test_ran2_actual_manifest_uses_selected_scope(self):
        self._assert_actual_manifest(self.modules[1], full=False)

    def test_ran3_actual_manifest_uses_selected_scope(self):
        self._assert_actual_manifest(self.modules[2], full=False)

    def _assert_actual_manifest(self, module, *, full=True):
        from common import atomic_io
        scores = [.1, .6, .7, .8, .9, .95, .1, .2, .3, .3, .4, .4]
        semantic = {ch: [dict(r=v, cbm=False, cmm=False, cbtd=i < 6,
                             cso=None, tier='academic', cid=f'{ch}{i}')
                         for i, v in enumerate(scores)] for ch in module.SEM_CHANNELS}
        det_channels = ('meeting', 'cr') if 'RAN5' in Path(module.__file__).parts else ('meeting', 'agenda', 'cr')
        candidate_count = 36 + len(det_channels)
        total_count = candidate_count + 1
        states = [dict(state='candidate', n=candidate_count), dict(state='active', n=1)]
        channels = [dict(ch=ch, n=12) for ch in module.SEM_CHANNELS]
        channels.extend(dict(ch=ch, n=1) for ch in det_channels)
        tiers = [dict(tier='academic', n=total_count)]
        deterministic = dict(n=1, ok=1)
        sci = dict(entities=[dict(channel=ch, entity_URI=f'{ch}{i}', sci=v, n=6,
                                  mu=.2 + i * .1, var=.05 + i * .02)
                             for ch in module.SCI_CHANNELS for i, v in enumerate((.1, .2))])
        tds = dict(points_scrolled=6, groups_total=1, groups_multi_variant=1,
                   pairs_all_c_n_2=15, pairs_adjacent=5, pairs_tds_basis=4, pairs_excluded=1,
                   groups=[dict(group=['99.001', '1', 0], sectionId='99.001-1',
                                n_variants=6, n_pairs_tds_basis=4,
                                pairs=[dict(tds=v) for v in (.1, .2, .4, .7)]
                                     + [dict(tds=None, excluded_reasons=['same_span'])])],
                   anchored_intersection=dict(intersection_count=1, detail=[dict(sectionId='99.001-Rel-18-1',
                       groups=[dict(pair_tds=[.7])])]))
        mode = None
        audits = 0
        def query(cypher, **parameters):
            nonlocal audits
            if cypher == module.CY_SEM_ROWS:
                return semantic[parameters['ch']]
            if cypher == module.CY_STATES: return states
            if cypher == module.CY_CHANNELS: return channels
            if cypher == module.CY_TIERS: return tiers
            result = MagicMock()
            if cypher == module.CY_NODES:
                audits += 1
                result.single.return_value = dict(n=101 if mode == 'post' and audits % 2 == 0 else 100)
            elif cypher == module.CY_RELS: result.single.return_value = dict(n=200)
            elif cypher in (module.CY_DET_MEETING, module.CY_DET_AGENDA, module.CY_DET_CR):
                result.single.return_value = deterministic
            elif cypher in (module.CY_DET_MEETING_BAD, module.CY_DET_AGENDA_BAD, module.CY_DET_CR_BAD):
                result.single.return_value = dict(bad=0)
            elif cypher in (module.CY_DET_MEETING_SAMPLES, module.CY_DET_AGENDA_SAMPLES,
                            module.CY_DET_CR_SAMPLES):
                return [dict(match_key='bad', target='good')]
            else: raise AssertionError(f'unexpected query: {cypher}')
            return result
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            root = Path(td)
            output = root / 'manifest.json'
            driver = MagicMock()
            session = driver.session.return_value.__enter__.return_value
            session.run.side_effect = query
            paths = {name: root / f'{name}.json'
                     for name in ('E3_THETA_PATH', 'TDS_STATS_PATH', 'SCI_STATS_PATH')}
            frozen_audit = dict(nodes=100, rels=200, anchors_total=total_count,
                                candidate=candidate_count, active=1, stale=0)
            groups = {ch: {f'{ch}{i}': [f'{ch}{i}{letter}' for letter in 'abcdef'] for i in (0, 1)}
                      for ch in module.SCI_CHANNELS}
            sci_contract = dict(channels={ch: dict(edges=12) for ch in module.SEM_CHANNELS},
                                **module.scope_contract.sci_measurement_samples(groups, set()))
            manifest_audit = dict(nodes=100, rels=200, anchors=total_count,
                                  states={'candidate': candidate_count, 'active': 1},
                                  candidate_channels={r['ch']: r['n'] for r in channels})
            sections = dict(audit=dict(stored=dict(frozen_audit), live=dict(frozen_audit),
                manifest=dict(audit=manifest_audit, corroboration={ch: dict(cbm=0, cmm=0, cbtd=6)
                            for ch in module.SEM_CHANNELS})), sci=sci_contract,
                tds=dict(points=6, groups=1, multi_groups=1, all_pairs=15))
            contract_path = root / 'scope-contract.json'
            def save_contract():
                contract_path.write_text(json.dumps(dict(wg=module.WG,
                    ratifications=[dict(seq=1, sections=sections)])))
            save_contract()
            stack.enter_context(patch.object(module.scope_contract, 'contract_path', return_value=contract_path))
            for name, value in dict(_ROOT=root, OUT_PATH=output, **paths).items():
                stack.enter_context(patch.object(module, name, value))
            stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
            stack.enter_context(redirect_stdout(io.StringIO()))
            def invoke():
                paths['E3_THETA_PATH'].write_text(json.dumps(
                    dict(theta={ch: dict(theta=0.) for ch in module.SEM_CHANNELS})))
                paths['TDS_STATS_PATH'].write_text(json.dumps(tds))
                paths['SCI_STATS_PATH'].write_text(json.dumps(sci))
                nonlocal audits
                audits = 0
                return module.main()
            self.assertIsNone(invoke())
            normal = json.loads(output.read_text())
            self.assertTrue(normal['audit']['identical'])
            self.assertEqual(set(normal['manifest']['deterministic']), set(det_channels))
            self.assertEqual(normal['theta']['approve']['tdoc']['theta'], .493111)
            self.assertEqual(normal['theta']['hold']['tdoc']['theta'], .1)
            self.assertEqual(normal['manifest']['semantic']['section'],
                dict(promote_candidates=5, hold_band=7, hold_gate_fail=0,
                     hold_total=7, retire_candidates=0, total=12))
            self.assertEqual(sum(v['n'] for v in normal['theta']['coherence'].values()), 8)
            self.assertEqual(normal['manifest']['state_writes'], 0)
            self.assertEqual(normal['manifest']['qdrant_writes'], 0)
            old = output.read_bytes()
            # All five actual entry points read the selected-scope contract, without old WG totals/URIs.
            for section, key, bad in ((sections['audit'], 'manifest', None),
                    (sci_contract, 'samples', []),
                    (sci_contract, 'eligible_entities', {ch: 0 for ch in module.SCI_CHANNELS}),
                    (sections['tds'], 'points', 7)):
                previous = section[key]
                section[key] = bad
                save_contract()
                driver.reset_mock()
                try:
                    with self.assertRaises((SystemExit, ValueError)): invoke()
                    driver.session.assert_not_called()
                    self.assertEqual(output.read_bytes(), old)
                finally:
                    section[key] = previous
                    save_contract()
            first = sci['entities'][0]
            for key, bad in (('entity_URI', 'not-in-selected-scope'), ('n', 3)):
                previous = first[key]
                first[key] = bad
                driver.reset_mock()
                try:
                    with self.assertRaises(SystemExit): invoke()
                    driver.session.assert_not_called()
                    self.assertEqual(output.read_bytes(), old)
                finally: first[key] = previous
            previous = manifest_audit['nodes']
            manifest_audit['nodes'] = 999
            save_contract()
            with self.assertRaises(SystemExit): invoke()
            self.assertEqual(output.read_bytes(), old)
            manifest_audit['nodes'] = previous
            save_contract()
            self.assertIsNone(invoke())
            if not full:
                return
            driver.reset_mock()
            old = output.read_bytes()
            mutations = ((semantic['section'][0], 'cid', None),
                         (semantic['tdoc'][0], 'tier', ''),
                         (semantic['resolution'][0], 'cbtd', 'false'),
                         (semantic['tdoc'][0], 'r', True),
                         (states[0], 'n', True), (channels[0], 'ch', ''),
                         (tiers[0], 'n', True), (tiers[0], 'n', total_count - 1),
                         (sci['entities'][0], 'channel', 'unknown'),
                         (sci['entities'][0], 'entity_URI', sci['entities'][1]['entity_URI']),
                         (sci['entities'][0], 'n', True),
                         (sci['entities'][0], 'sci', float('nan')),
                         (tds['groups'][0]['pairs'][-1], 'excluded_reasons', 'same_span'),
                         (tds['anchored_intersection']['detail'][0], 'sectionId', ''),
                         (deterministic, 'ok', True), (deterministic, 'ok', 2))
            for container, key, bad in mutations:
                previous = container[key]
                container[key] = bad
                try:
                    with self.assertRaises(SystemExit): invoke()
                    self.assertEqual(output.read_bytes(), old)
                finally: container[key] = previous
                self.assertIsNone(invoke())
                old = output.read_bytes()
            for rows in (states, channels, tiers):
                rows.append(dict(rows[0]))
                try:
                    with self.assertRaises(SystemExit): invoke()
                    self.assertEqual(output.read_bytes(), old)
                finally: rows.pop()
                self.assertIsNone(invoke())
                old = output.read_bytes()
            mode = 'post'
            with self.assertRaises(SystemExit): invoke()
            self.assertEqual(output.read_bytes(), old)
            mode = None
            for target in (driver.session, session.run):
                saved_effect = target.side_effect
                for failure in (OSError('synthetic query error'), KeyboardInterrupt()):
                    target.side_effect = failure
                    try:
                        with self.assertRaises(type(failure)): invoke()
                        self.assertEqual(output.read_bytes(), old)
                    finally: target.side_effect = saved_effect
                    self.assertIsNone(invoke())
                    old = output.read_bytes()
            for operation in ('fsync', 'replace'):
                for failure in (OSError('synthetic publication error'), KeyboardInterrupt()):
                    with patch.object(atomic_io.os, operation, side_effect=failure):
                        with self.assertRaises(type(failure)): invoke()
                    self.assertEqual(output.read_bytes(), old)
                    self.assertEqual(set(root.iterdir()), {output, contract_path, *paths.values()})
                    self.assertIsNone(invoke())
                    old = output.read_bytes()
            # Deterministic mismatches remain recorded findings, as the source policy specifies.
            deterministic['ok'] = 0
            self.assertIsNone(invoke())
            self.assertEqual(json.loads(output.read_text())['manifest']['deterministic']['meeting']['mismatch'], 1)
            deterministic['ok'] = 1
            self.assertIsNone(invoke())
            repeated = json.loads(output.read_text())
            normal.pop('run_ts'); repeated.pop('run_ts')
            self.assertEqual(normal, repeated)
            for call in driver.session.call_args_list:
                self.assertEqual(call.kwargs, {'default_access_mode': module.READ_ACCESS})
            self.assertEqual(driver.close.call_count, driver.session.call_count)

    def test_prerequisites_precede_connection_and_failed_audit_closes(self):
        with tempfile.TemporaryDirectory() as td:
            for module in self.modules:
                driver = MagicMock()
                with ExitStack() as stack:
                    for name in ('E3_THETA_PATH', 'TDS_STATS_PATH', 'SCI_STATS_PATH'):
                        path = Path(td) / name
                        path.write_text('{}')
                        stack.enter_context(patch.object(module, name, path))
                    module.SCI_STATS_PATH.write_text('{broken')
                    connect = stack.enter_context(patch.object(GraphDatabase, 'driver', return_value=driver))
                    with self.assertRaises(json.JSONDecodeError):
                        module.main()
                    connect.assert_not_called()
                    module.SCI_STATS_PATH.write_text('{}')
                    stack.enter_context(patch.object(module.scope_contract, 'theta_expectations', return_value={}))
                    stack.enter_context(patch.object(module, 'run_audit', side_effect=SystemExit('synthetic gate failure')))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    with self.assertRaisesRegex(SystemExit, 'synthetic gate failure'):
                        module.main()
                    driver.close.assert_called_once()


class ReleaseSupersessionBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.modules = []
        with patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture')):
            for wg in range(1, 6):
                path = PROJECT / f'scripts/tsg/RAN/email/RAN{wg}/phase-4/neo4j/01_release_supersession_demo.py'
                spec = importlib.util.spec_from_file_location(f'release_fixture_{wg}', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                cls.modules.append(module)

    def test_invalid_dates_and_missing_boundaries_stop_before_writes(self):
        for module in self.modules:
            for value in (None, 1, [], {}):
                self.assertEqual(module.parse_reservation(value), (None, 'unparsed'))
                self.assertIsNone(module.rel_num(value))
            self.assertEqual(module.parse_reservation('2025-01-01T09:00:00+09:00')[0].hour, 0)
            self.assertIsNone(module.parse_reservation('1/1/2025 00:00:00 AM')[0])
            self.assertEqual(module.parse_reservation('1/1/2025 12:00:00 AM')[0].hour, 0)
            driver = MagicMock()
            audit = dict(nodes=2, rels=1, anchors_total=1, active=1, stale=0, candidate=0)
            scope = [dict(hub='99.001', n_anchor=1, variant_releases=['Rel-21'])]
            ratified = dict(population=1, population_decidable=1, decidable={'99.001': 1},
                            undecidable={}, hubs_decidable=1)
            queries = []

            def query(session, cypher, **params):
                queries.append(cypher)
                return [audit] if cypher == module.CY_AUDIT else scope if cypher == module.CY_SCOPE else []

            with (patch.object(module.scope_contract, 'require_execution'),
                  patch.object(module, 'load_ratified_scope', return_value=ratified),
                  patch.object(GraphDatabase, 'driver', return_value=driver),
                  patch.object(module, 'q', side_effect=query), redirect_stdout(io.StringIO())):
                with self.assertRaisesRegex((SystemExit, ValueError), 'boundary meeting'):
                    module.main([])
            driver.close.assert_called_once()
            self.assertNotIn(module.CY_TRANSITION, queries)
            with patch.object(module, 'q', return_value=[]):
                if hasattr(module, 'boundary_rows'):
                    with self.assertRaisesRegex(ValueError, 'boundary meeting'):
                        module.measure_transition(None, scope, audit)
                else:
                    with self.assertRaisesRegex(SystemExit, 'era_start 도출 실패'):
                        module.measure_transition(None, scope, audit)

    def test_ran5_ratification_matches_main_equal_era_exemption(self):
        module = self.modules[-1]
        when = module.datetime(2025, 1, 1)
        scope = [dict(hub='99.001', n_anchor=1, variant_releases=['Rel-17'])]
        boundary = [dict(rel='Rel-16', boundary_mtg=1), dict(rel='Rel-17', boundary_mtg=2)]
        eras = {rel: (when, dict(era_start=when.isoformat())) for rel in ('Rel-16', 'Rel-17')}
        with (patch.object(module, 'q', return_value=boundary),
              patch.object(module, 'derive_era_starts', return_value=eras),
              patch.object(module, '_stored_si_record', return_value=None)):
            result, evidence = module.measure_transition(None, scope, dict(stale=0))
        self.assertTrue(result['release_supersession_exempt'])
        self.assertIsNone(result['si_value'])
        self.assertEqual(evidence['predicate_stale'], 0)

    def test_ran2_transition_commits_only_after_all_hubs_and_audits(self):
        self.check_transition_atomicity(self.modules[1])

    def test_ran1_transition_commits_only_after_all_hubs_and_audits(self):
        self.check_transition_atomicity(self.modules[0])

    def test_ran4_transition_commits_only_after_all_hubs_and_audits(self):
        self.check_transition_atomicity(self.modules[3])

    def test_ran4_interrupt_and_publication_failures_preserve_previous_record(self):
        self.check_transition_atomicity(self.modules[3], failures=(
            'second_interrupt', 'audit_interrupt', 'commit', 'commit_interrupt',
            'fsync', 'fsync_interrupt', 'replace', 'replace_interrupt'))

    def test_ran5_transition_commits_only_after_all_hubs_and_audits(self):
        self.check_transition_atomicity(self.modules[4])

    def test_ran5_interrupt_and_publication_failures_preserve_previous_record(self):
        self.check_transition_atomicity(self.modules[4], failures=(
            'second_interrupt', 'audit_interrupt', 'commit', 'commit_interrupt',
            'fsync', 'fsync_interrupt', 'replace', 'replace_interrupt'))

    def test_ran5_actual_main_equal_era_exemption_preserves_active_state(self):
        module = self.modules[4]
        scope = [dict(hub='H1', n_anchor=2, variant_releases=['Rel-17'])]
        ratified = dict(population=2, population_decidable=2, decidable={'H1': 2},
                        undecidable={}, hubs_decidable=1)
        audit = dict(nodes=4, rels=2, anchors_total=2, active=2, stale=0, candidate=0)
        driver = MagicMock()
        session = driver.session.return_value.__enter__.return_value
        transaction = session.begin_transaction.return_value.__enter__.return_value
        queries = []

        def query(cypher, **params):
            queries.append(cypher)
            if cypher == module.CY_AUDIT: return [audit]
            if cypher == module.CY_SCOPE: return scope
            if cypher == module.CY_BOUNDARY:
                return [dict(rel=rel, boundary_mtg=i, n_tdocs=1)
                        for i, rel in enumerate(('Rel-16', 'Rel-17'), 10)]
            if cypher == module.CY_MEETING_DATES:
                return [dict(v='2021-01-01T00:00:00Z')]
            self.fail('Exempt pipeline reached edge evaluation or transition')

        transaction.run.side_effect = query
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / 'stats.json'
            with (patch.object(module.scope_contract, 'require_execution'),
                  patch.object(module, 'load_ratified_scope', return_value=ratified),
                  patch.object(GraphDatabase, 'driver', return_value=driver),
                  patch.object(module, '_ROOT', Path(td)),
                  patch.object(module, 'STATS_PATH', output), redirect_stdout(io.StringIO())):
                for _ in range(2):
                    module.main([])
                    result = json.loads(output.read_text())
                    self.assertTrue(result['release_supersession_exempt']['exempt'])
                    self.assertIsNone(result['si']['si_value'])
                    self.assertEqual(result['audit_after'], audit)
                    self.assertEqual(result['per_hub'], [])
            self.assertEqual(transaction.commit.call_count, 2)
            self.assertEqual(driver.close.call_count, 2)
            self.assertNotIn(module.CY_TRANSITION, queries)

    def _check_integer_boundary_contract(self, module):
        scope = [dict(hub='H1', n_anchor=1, variant_releases=['Rel-16'])]
        audit = dict(nodes=3, rels=1, anchors_total=1, active=1, stale=0, candidate=0)
        ratified = dict(population=1, population_decidable=1, decidable={'H1': 1},
                        undecidable={}, hubs_decidable=1)
        for value in (True, None, '10', 10.):
            driver = MagicMock()
            queries = []

            def query(session, cypher, **params):
                queries.append(cypher)
                if cypher == module.CY_AUDIT: return [audit]
                if cypher == module.CY_SCOPE: return scope
                if cypher == module.CY_BOUNDARY:
                    return [dict(rel='Rel-16', boundary_mtg=value)]
                self.fail('Invalid boundary reached later query')

            with (patch.object(module, 'load_ratified_scope', return_value=ratified),
                  patch.object(GraphDatabase, 'driver', return_value=driver),
                  patch.object(module, 'q', side_effect=query),
                  patch.object(module.scope_contract, 'ratify') as publish,
                  redirect_stdout(io.StringIO())):
                for operation in (lambda: module.main([]),
                                  lambda: module.ratify(['transition'], 'fixture', 'fixture')):
                    with self.assertRaisesRegex(ValueError, 'boundary meeting'):
                        operation()
                publish.assert_not_called()
            self.assertEqual(driver.close.call_count, 2)
            self.assertNotIn(module.CY_TRANSITION, queries)
        with patch.object(module, 'q', return_value=[dict(rel='Rel-16', boundary_mtg=10)]):
            self.assertEqual(module.boundary_rows(None)[0]['boundary_mtg'], 10)

    def test_ran4_ratification_and_execution_share_integer_boundary_contract(self):
        self._check_integer_boundary_contract(self.modules[3])

    def test_ran5_ratification_and_execution_share_integer_boundary_contract(self):
        self._check_integer_boundary_contract(self.modules[4])

    def check_transition_atomicity(self, module, failures=('second', 'audit', None)):
        scope = [dict(hub=h, n_anchor=1, variant_releases=['Rel-16']) for h in ('H1', 'H2')]
        ratified = dict(population=2, population_decidable=2,
                        decidable={'H1': 1, 'H2': 1}, undecidable={}, hubs_decidable=2)
        with tempfile.TemporaryDirectory() as td:
            for failure in failures:
                boundary = failure.removesuffix('_interrupt') if failure else None
                fault = KeyboardInterrupt if failure and failure.endswith('_interrupt') else OSError
                live = {'H1': 'active', 'H2': 'active'}
                transactions, writes = [], []
                driver = MagicMock()
                session = driver.session.return_value.__enter__.return_value

                def begin():
                    staged = live.copy()
                    transaction = MagicMock()
                    transaction.__enter__.return_value = transaction
                    def commit():
                        if failure and boundary == 'commit':
                            raise fault('commit failed')
                        live.update(staged)

                    transaction.commit.side_effect = commit

                    def query(cypher, **params):
                        if cypher == module.CY_AUDIT:
                            if failure == 'audit_interrupt' and writes:
                                raise KeyboardInterrupt('audit interrupted')
                            stale = sum(s == 'stale' for s in staged.values())
                            rels = 4 if failure == 'audit' and writes else 3
                            return [dict(nodes=6, rels=rels, anchors_total=3,
                                         active=2 - stale, stale=stale, candidate=1)]
                        if cypher == module.CY_SCOPE:
                            return scope
                        if cypher == module.CY_BOUNDARY:
                            return [dict(rel='Rel-16', boundary_mtg=10, n_tdocs=2)]
                        if cypher == module.CY_MEETING_DATES:
                            return [dict(v='2021-01-01T00:00:00Z')]
                        if cypher == module.CY_HUB_EDGES:
                            hub = params['hub']
                            return [dict(threadKey=hub, state=staged[hub],
                                         tv='2020-01-01T00:00:00Z')]
                        if cypher == module.CY_TRANSITION:
                            hub = params['hub']
                            writes.append(hub)
                            if failure and boundary == 'second' and hub == 'H2':
                                raise fault('second hub write failed')
                            staged[hub] = 'stale'
                            return [dict(n=1)]
                        self.fail('Unexpected query')

                    transaction.run.side_effect = query
                    transactions.append(transaction)
                    return transaction

                session.begin_transaction.side_effect = begin
                output = Path(td) / 'stats.json'
                output.write_text('previous complete record')
                with (patch.object(module.scope_contract, 'require_execution'),
                      patch.object(module, 'load_ratified_scope', return_value=ratified),
                      patch.object(GraphDatabase, 'driver', return_value=driver),
                      patch.object(module, '_ROOT', Path(td)),
                      patch.object(module, 'STATS_PATH', output), redirect_stdout(io.StringIO())):
                    if failure:
                        with ExitStack() as stack:
                            if boundary in ('fsync', 'replace'):
                                stack.enter_context(patch('common.atomic_io.os.' + boundary,
                                                          side_effect=fault('publication failed')))
                            with self.assertRaises((OSError, SystemExit, KeyboardInterrupt)):
                                module.main([])
                        committed = boundary in ('fsync', 'replace')
                        self.assertEqual(live, dict.fromkeys(('H1', 'H2'),
                                                            'stale' if committed else 'active'))
                        if boundary not in ('commit', 'fsync', 'replace'):
                            transactions[0].commit.assert_not_called()
                        self.assertEqual(output.read_text(), 'previous complete record')
                        self.assertEqual(list(Path(td).glob('.*.tmp')), [])
                        failure = None
                        module.main([])
                        self.assertEqual(live, {'H1': 'stale', 'H2': 'stale'})
                        transactions[-1].commit.assert_called_once()
                        self.assertEqual(json.loads(output.read_text())['si']['si_value'], 1.)
                        module.main([])
                        self.assertTrue(all(row['new_stale'] == 0 for row in
                                            json.loads(output.read_text())['per_hub']))
                    else:
                        module.main([])
                        transactions[0].commit.assert_called_once()
                        self.assertEqual(live, {'H1': 'stale', 'H2': 'stale'})
                        self.assertEqual(json.loads(output.read_text())['si']['si_value'], 1.)
                        self.assertEqual(writes, ['H1', 'H2'])
                        module.main([])
                        transactions[1].commit.assert_called_once()
                        self.assertEqual(writes, ['H1', 'H2'])
                        self.assertTrue(all(row['new_stale'] == 0 for row in
                                            json.loads(output.read_text())['per_hub']))
                self.assertEqual(driver.close.call_count, len(transactions))
                session.run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
