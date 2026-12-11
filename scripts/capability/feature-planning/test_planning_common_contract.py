#!/usr/bin/env python3
"""Offline scope and lifecycle counterexamples for planning infrastructure."""
from pathlib import Path
import copy
import tempfile
import json
import os
import socket
import plan_split
import unittest
from unittest.mock import patch
import planning_common as common
from common import atomic_io


class JsonPublicationContract(unittest.TestCase):
    def test_roundtrip_keeps_unicode_and_existing_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'step.json'
            path.write_text('old', encoding='utf-8')
            path.chmod(0o640)
            value = {'feature': '연결성', 'rows': [1, None, True]}
            self.assertEqual(common.write_json(path, value), path)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), value)
            self.assertIn('연결성', path.read_text(encoding='utf-8'))
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_serialization_failures_preserve_existing_bytes_and_do_not_create_parents(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'step.json'
            prior = b'{"prior":true}\n'
            path.write_bytes(prior)
            for bad in (object(), float('nan'), float('inf'), -float('inf')):
                with self.subTest(bad=type(bad).__name__):
                    with self.assertRaises((ValueError, TypeError)):
                        common.write_json(path, {'nested': [bad]})
                    self.assertEqual(path.read_bytes(), prior)
                    new = Path(tmp) / 'not-created' / 'step.json'
                    with self.assertRaises((ValueError, TypeError)):
                        common.write_json(new, {'nested': [bad]})
                    self.assertFalse(new.parent.exists())
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_storage_failures_preserve_prior_result_and_remove_staging_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'retrieval_log.json'
            prior = b'{"closed":true}\n'
            path.write_bytes(prior)
            path.chmod(0o640)
            for operation in ('fsync', 'replace'):
                with self.subTest(operation=operation), \
                     patch.object(atomic_io.os, operation, side_effect=OSError('synthetic I/O failure')):
                    with self.assertRaises(OSError):
                        common.write_json(path, {'closed': False})
                self.assertEqual(path.read_bytes(), prior)
                self.assertEqual(path.stat().st_mode & 0o777, 0o640)
                self.assertEqual(list(path.parent.iterdir()), [path])

    def test_new_json_uses_private_mode_and_creates_its_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new' / 'step.json'
            common.write_json(path, {'ready': True})
            self.assertEqual(json.loads(path.read_text()), {'ready': True})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_json_target_aliases_preserve_the_link_and_external_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / 'target.json'
            target.write_bytes(b'{"prior":true}\n')
            path = root / 'alias.json'
            for destination in (target, root / 'missing.json'):
                with self.subTest(destination=destination):
                    path.symlink_to(destination)
                    with self.assertRaisesRegex(ValueError, '심볼릭 링크'):
                        common.write_json(path, {'new': True})
                    self.assertTrue(path.is_symlink())
                    self.assertEqual(target.read_bytes(), b'{"prior":true}\n')
                    self.assertFalse((root / 'missing.json').exists())
                    path.unlink()


class ScopeContract(unittest.TestCase):
    def test_axis_map_rejects_malformed_shapes_and_preserves_control(self):
        original = copy.deepcopy(common.load_axis_map())
        changes = [([], None, None), (True, None, None), (None, None, None),
                   ('schema_version', None, 2.0), ('axes', None, []),
                   ('axes', None, [False])]
        changes += [(key, None, []) for key in
                    ('collection_contracts', 'census', 'wi_matching', 'retrieval', 'table_rendering')]
        changes += [('axes', key, value) for key in ('specs', 'collection_kinds')
                    for value in ('sections', [], [True], [''])]
        changes += [(key, 'row', False) for key in common._IDENTITY_KEYS]
        changes += [(key, 'identity', value) for key in common._IDENTITY_KEYS
                    for value in (12, True, '', ' surrounding ')]
        for block, target, value in changes:
            changed = copy.deepcopy(original)
            if not isinstance(block, str):
                changed = block
            elif target == 'row' or target == 'identity':
                rows_key, identity = common._IDENTITY_KEYS[block]
                rows = changed[block][rows_key] if rows_key else changed[block]
                if target == 'row':
                    rows.append(value)
                else:
                    rows[0][identity] = value
            elif target:
                changed[block][0][target] = value
            else:
                changed[block] = value
            with self.subTest(block=block, target=target, value=value), self.assertRaises(ValueError):
                common.validate_axis_map(changed)
            self.assertEqual(common.validate_axis_map(copy.deepcopy(original)), original)

    def test_count_response_requires_nonnegative_json_integer_and_keeps_filter(self):
        filters = [{'key': 'specNumber', 'match': {'value': 'synthetic'}}]
        for value in (0, 1, 2 ** 80):
            for must in ([], filters):
                with self.subTest(value=value, filtered=bool(must)), \
                        patch.object(common, 'qpost', return_value={'result': {'count': value}}) as post:
                    self.assertEqual(common.qcount('synthetic', must), value)
                    expected = {'exact': True}
                    if must:
                        expected['filter'] = {'must': filters}
                    post.assert_called_once_with('/collections/synthetic/points/count', expected)
        for bad in (True, False, 1.5, 1.0, -1, '3', '', None, [], {}, float('nan'), float('inf')):
            with self.subTest(value=repr(bad)), \
                    patch.object(common, 'qpost', return_value={'result': {'count': bad}}):
                with self.assertRaisesRegex(ValueError, 'count'):
                    common.qcount('synthetic', [])

    def test_invalid_or_interrupted_partition_count_is_not_cached_and_can_retry(self):
        self.addCleanup(common.spec_partitions.cache_clear)
        for bad in (True, 1.5, -1, '3', KeyboardInterrupt('synthetic interruption')):
            common.spec_partitions.cache_clear()
            first = bad if isinstance(bad, BaseException) else {'result': {'count': bad}}
            error = KeyboardInterrupt if isinstance(bad, BaseException) else ValueError
            with self.subTest(value=repr(bad)), \
                    patch.object(common, 'live_collections', return_value=('synthetic',)), \
                    patch.object(common, 'contract_kind_for_collection', return_value='sections'), \
                    patch.object(common, 'qpost', side_effect=[first, {'result': {'count': 2}}]) as post:
                with self.assertRaises(error):
                    common.spec_partitions('38.331')
                self.assertEqual(common.spec_partitions('38.331'), (('synthetic', 'sections', 2),))
                self.assertEqual(common.spec_partitions('38.331'), (('synthetic', 'sections', 2),))
                self.assertEqual(post.call_count, 2)

    def test_census_rejects_invalid_counts_instead_of_publishing_zero_or_truncation(self):
        with patch.object(common, 'text_fields', return_value=('text',)), \
                patch.object(common, 'contract', return_value={'spec_field': 'specNumber'}):
            for counts in ((True, 0), (3, 1.5), (3, -1), (3, '0')):
                with self.subTest(counts=counts), patch.object(common, 'qpost', side_effect=[
                        {'result': {'count': value}} for value in counts]):
                    with self.assertRaises(ValueError):
                        common.count_matched_total('synthetic', '38.331', ['alpha'])
            with patch.object(common, 'qpost', side_effect=[{'result': {'count': value}} for value in (3, 0)]):
                result = common.count_matched_total('synthetic', '38.331', ['alpha'])
            self.assertEqual((result['total'], result['matched']), (3, 0))
        for key in ('matched', 'total'):
            for bad in (True, False, 1.5, -1, '3', None):
                row = {'matched': 0, 'total': 3, 'identity': True, key: bad}
                with self.subTest(key=key, value=repr(bad)), self.assertRaises(ValueError):
                    common.census_groups([row])
        rows = [{'spec': 's', 'collection': 'c', 'matched': 2, 'total': 5, 'identity': True},
                {'spec': 's', 'collection': 'c', 'matched': 3, 'total': 6},
                {'spec': 's', 'collection': 'c', 'matched': 1, 'total': 4, 'identity': True}]
        self.assertEqual(common.census_groups(rows), [{'spec': 's', 'collection': 'c',
                         'matched': 2, 'total': 6, 'identity_terms': 2, 'other_matched': 3}])

    def test_spec_partitions_skips_kinds_without_a_spec_field(self):
        kinds = {'mail': 'email_chunks', 'tdoc': 'tdoc_chunks',
                 'resolution': 'resolution_chunks', 'undeclared': None}
        common.spec_partitions.cache_clear()
        self.addCleanup(common.spec_partitions.cache_clear)
        with patch.object(common, 'live_collections', return_value=tuple(kinds)), \
             patch.object(common, 'contract_kind_for_collection', side_effect=kinds.get), \
             patch.object(common, 'qcount') as count:
            self.assertEqual(common.spec_partitions('38.331'), ())
            count.assert_not_called()

    def test_spec_partitions_queries_every_spec_bearing_live_collection(self):
        kinds = {'sections_first': 'sections', 'sections_second': 'sections',
                 'asn1': 'asn1_chunks', 'capability': 'capabilities',
                 'ie': 'ie_descriptions', 'cr': 'cr_chunks', 'tr': 'tr_sections'}
        totals = (2, 3, 0, 5, 6, 7, 8)
        common.spec_partitions.cache_clear()
        self.addCleanup(common.spec_partitions.cache_clear)
        with patch.object(common, 'live_collections', return_value=tuple(kinds)), \
             patch.object(common, 'contract_kind_for_collection', side_effect=kinds.get), \
             patch.object(common, 'qcount', side_effect=totals) as count:
            self.assertEqual(common.spec_partitions('38.331'), tuple(
                (collection, kind, total)
                for (collection, kind), total in zip(kinds.items(), totals) if total))
        self.assertEqual([call.args for call in count.call_args_list], [
            (collection, [{'key': common.contract(kind)['spec_field'],
                           'match': {'value': '38.331'}}])
            for collection, kind in kinds.items()])

    def test_spec_partitions_propagates_count_and_transport_errors(self):
        self.addCleanup(common.spec_partitions.cache_clear)
        for response, error_type in (({'result': {'count': 'invalid'}}, ValueError),
                                     (ConnectionError('transport failed'), ConnectionError)):
            common.spec_partitions.cache_clear()
            with self.subTest(error=error_type.__name__), \
                 patch.object(common, 'live_collections', return_value=('sections',)), \
                 patch.object(common, 'contract_kind_for_collection', return_value='sections'), \
                 patch.object(common, 'qpost', side_effect=[response]) as post:
                with self.assertRaises(error_type):
                    common.spec_partitions('38.331')
                post.assert_called_once_with('/collections/sections/points/count', {
                    'exact': True,
                    'filter': {'must': [{'key': 'specNumber', 'match': {'value': '38.331'}}]}})

    def test_unsupported_spec_filter_fails_before_query(self):
        with patch.object(common, 'contract', return_value={}), patch.object(common, 'qpost') as post:
            self.assertEqual(common.spec_condition(None, 'synthetic'), [])
            with self.assertRaisesRegex(ValueError, 'spec_field'):
                common.spec_condition('38.331', 'synthetic')
            post.assert_not_called()

    def test_census_missing_body_or_tokens_is_not_zero_evidence(self):
        for fields, tokens in (((), ['alpha']), (('text',), [])):
            with self.subTest(fields=fields, tokens=tokens), patch.object(common, 'text_fields', return_value=fields), patch.object(common, 'qcount') as count:
                with self.assertRaises(ValueError): common.count_matched_total('synthetic', None, tokens)
                count.assert_not_called()

    def test_full_scroll_keeps_filter_and_all_pages(self):
        query = [{'key':'spec', 'match':{'value':'one'}}]
        pages = [{'result':{'points':[{'payload':{'id':1}}], 'next_page_offset':0}},
                 {'result':{'points':[{'payload':{'id':2}}], 'next_page_offset':None}}]
        with patch.object(common, 'qpost', side_effect=pages) as post:
            self.assertEqual(common.qscroll_all('synthetic', query, page=1), [{'id':1}, {'id':2}])
        self.assertEqual(post.call_args_list[1].args[1]['offset'], 0)
        for call in post.call_args_list: self.assertEqual(call.args[1]['filter'], {'must':query})

    def test_repeated_scroll_offset_and_missing_points_fail(self):
        with patch.object(common, 'qpost', return_value={'result':{'points':[], 'next_page_offset':'same'}}) as post:
            with self.assertRaisesRegex(ValueError, 'offset'): common.qscroll_all('synthetic', [])
            self.assertEqual(post.call_count, 2)
        with patch.object(common, 'qpost', return_value={'result':{}}):
            with self.assertRaisesRegex(ValueError, 'points'): common.qscroll_all('synthetic', [])
        for bad in (0, -1, True, 1.5):
            with self.subTest(bad=bad), patch.object(common, 'qpost') as post:
                with self.assertRaises(ValueError): common.qscroll_all('synthetic', [], page=bad)
                post.assert_not_called()

    def test_body_field_discovery_rejects_repeated_offset(self):
        common.text_fields.cache_clear()
        with patch.object(common, '_declared_body_fields', return_value=['body']), patch.object(common, 'qpost', return_value={'result':{'points':[], 'next_page_offset':1}}):
            with self.assertRaisesRegex(ValueError, 'offset'): common.text_fields('synthetic', 'synthetic')
        common.text_fields.cache_clear()


class LifecycleContract(unittest.TestCase):
    def test_case_walk_rejects_external_internal_and_cyclic_directory_aliases(self):
        for kind in ('external', 'internal', 'cycle', 'root'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                outer = Path(tmp)
                root = outer / 'cases'
                root.mkdir()
                target = outer / 'outside' if kind == 'external' else root / 'group' / 'case'
                target.mkdir(parents=True)
                evidence = target / 'retrieval_log.json'
                evidence.write_text('{"case_id":"synthetic"}')
                if kind == 'root':
                    alias = outer / 'root-alias'
                    alias.symlink_to(root, target_is_directory=True)
                    root = alias
                else:
                    alias = root / 'alias' if kind != 'cycle' else root / 'group' / 'loop'
                    alias.symlink_to(root if kind == 'cycle' else target, target_is_directory=True)
                with self.assertRaisesRegex(ValueError, '심볼릭 링크'):
                    common.walk_case_dirs(root)
                self.assertTrue(alias.is_symlink())
                self.assertEqual(evidence.read_text(), '{"case_id":"synthetic"}')

    def test_case_walk_keeps_nested_cases_and_empty_groups_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('a_direct/nested', 'b_group/z_version', 'b_group/a_version',
                         'c_empty/deep', '.hidden', 'd_hidden_only/.hidden'):
                (root / name).mkdir(parents=True)
            for name in ('a_direct/00_feature_scope.md', 'a_direct/nested/01_feature_plan.md',
                         'b_group/z_version/retrieval_log.json', 'b_group/a_version/synthesis.json',
                         '.hidden/01_feature_plan.md', 'd_hidden_only/.hidden/retrieval_log.json'):
                (root / name).write_text('synthetic incomplete case', encoding='utf-8')
            (root / 'ordinary_file').write_text('not a directory', encoding='utf-8')
            expected = [root / name for name in
                        ('a_direct', 'b_group/a_version', 'b_group/z_version',
                         'c_empty', 'd_hidden_only')]
            self.assertEqual(common.walk_case_dirs(root), expected)

    def test_case_walk_recognizes_each_partial_contract(self):
        names = ('00_feature_scope.md', '01_feature_plan.md', '02_evidence_ledger.md',
                 'retrieval_log.json', 'synthesis.json')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, name in enumerate(names):
                case = root / 'group' / str(index)
                case.mkdir(parents=True)
                (case / name).write_text('synthetic incomplete case', encoding='utf-8')
            self.assertEqual(common.walk_case_dirs(root),
                             [root / 'group' / str(index) for index in range(len(names))])

    def test_gate_case_selection_keeps_partial_contracts_and_empty_groups(self):
        import ast
        from types import SimpleNamespace

        names = ('00_feature_scope.md', '01_feature_plan.md', '02_evidence_ledger.md',
                 'retrieval_log.json', 'synthesis.json')
        modules = ('check_feature_absence_vocabulary', 'check_feature_constant_column',
                   'check_feature_judgment_output', 'check_feature_ui_view')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for index, name in enumerate(names):
                case = root / 'group' / str(index)
                case.mkdir(parents=True)
                (case / name).write_text('synthetic partial contract', encoding='utf-8')
            (root / 'empty_group' / 'deep').mkdir(parents=True)
            (root / '.hidden').mkdir()
            (root / '.hidden' / 'retrieval_log.json').write_text('{}', encoding='utf-8')
            expected = [root / 'empty_group'] + [root / 'group' / str(i) for i in range(5)]
            for module in modules:
                with self.subTest(module=module):
                    path = Path(__file__).resolve().parent / (module + '.py')
                    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
                    selector = next(n for n in tree.body
                                    if isinstance(n, ast.FunctionDef) and n.name == 'iter_cases')
                    namespace = {'Path': Path, 'CASES_ROOT': root, 'planning_common': common,
                                 'plan_doc': SimpleNamespace(LOG_NAME='retrieval_log.json')}
                    exec(compile(ast.Module(body=[selector], type_ignores=[]), str(path), 'exec'), namespace)
                    select = namespace['iter_cases']
                    self.assertEqual(select(None), expected)
                    explicit = root / 'explicit_missing_case'
                    self.assertEqual(select(str(explicit)), [explicit.resolve()])
                    namespace['CASES_ROOT'] = root / 'missing'
                    self.assertEqual(select(None), [])

    def test_case_walk_empty_root_and_missing_root_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(common.walk_case_dirs(root), [])
            with self.assertRaises(FileNotFoundError):
                common.walk_case_dirs(root / 'missing')

    def test_case_ids_and_symlink_log_target_cannot_escape(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(common, 'PROJECT_ROOT', Path(tmp)):
            for bad in ('', '.', '..', '../outside', '/tmp/outside', 'a/b', 'a\\b', 'a\x00b'):
                with self.subTest(bad=bad), self.assertRaises(ValueError): common.log_dir(bad)
            root = Path(tmp)/'logs/capability/feature-planning'; root.mkdir(parents=True)
            outside = Path(tmp)/'outside'; outside.mkdir()
            (root/'alias').symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError): common.log_dir('alias')
            self.assertEqual(list(outside.iterdir()), [])
            self.assertFalse((root/'read-only').exists())
            common.log_dir_ro('read-only')
            self.assertFalse((root/'read-only').exists())

    def test_symlink_in_log_ancestor_cannot_escape_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); project=root/'project'; project.mkdir(); outside=root/'outside'; outside.mkdir()
            (project/'logs').symlink_to(outside, target_is_directory=True)
            with patch.object(common, 'PROJECT_ROOT', project), self.assertRaisesRegex(ValueError, '프로젝트 밖'):
                common.log_dir('fixture')
            self.assertEqual(list(outside.iterdir()), [])

    def test_duplicate_case_declarations_fail_for_both_directories(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(common, 'CASES_ROOT', Path(tmp)):
            for name in ('first', 'second'):
                d = Path(tmp)/name; d.mkdir(); (d/'retrieval_log.json').write_text(json.dumps({'case_id':'same'}))
            with self.assertRaisesRegex(ValueError, '여러 곳'): common.case_dir_for('same')
            for name in ('first', 'second'):
                self.assertEqual(common.name_resolution_row(Path(tmp)/name)[2], 'FAIL')

    def test_case_declaration_requires_json_object_and_can_retry_after_repair(self):
        malformed = (b'[]', b'null', b'false', b'3', b'"name"', b'{', b'\xff')
        with tempfile.TemporaryDirectory() as tmp, patch.object(common, 'CASES_ROOT', Path(tmp)):
            case = Path(tmp) / 'version'; case.mkdir()
            path = case / 'retrieval_log.json'
            for data in malformed:
                with self.subTest(data=data):
                    path.write_bytes(data)
                    self.assertEqual(common.name_resolution_row(case)[2], 'FAIL')
                    self.assertEqual(common.case_label(case), 'version')
                    with self.assertRaises(ValueError):
                        common.case_dir_resolution('declared')
                    self.assertEqual(path.read_bytes(), data)
                    path.write_text('{"case_id":"declared"}', encoding='utf-8')
                    self.assertEqual(common.name_resolution_row(case)[2], 'PASS')
                    self.assertEqual(common.case_label(case), 'declared')
                    self.assertEqual(common.case_dir_resolution('declared'), (case, 'declared'))
            path.unlink()
            self.assertEqual(common.name_resolution_row(case)[2], 'SKIP')
            self.assertEqual(common.case_label(case), 'version')

    def test_case_declaration_read_errors_and_interruptions_preserve_source_and_retry(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(common, 'CASES_ROOT', Path(tmp)):
            case = Path(tmp) / 'version'; case.mkdir()
            path = case / 'retrieval_log.json'
            data = b'{"case_id":"declared"}'
            path.write_bytes(data)
            for error in (OSError('synthetic read failure'), KeyboardInterrupt('synthetic interrupt')):
                with self.subTest(error=type(error).__name__):
                    with patch.object(Path, 'read_text', side_effect=error):
                        if isinstance(error, OSError):
                            self.assertEqual(common.name_resolution_row(case)[2], 'FAIL')
                            self.assertEqual(common.case_label(case), 'version')
                            with self.assertRaises(ValueError):
                                common.case_dir_resolution('declared')
                        else:
                            for operation, args in ((common.name_resolution_row, (case,)),
                                                    (common.case_label, (case,)),
                                                    (common.case_dir_resolution, ('declared',))):
                                with self.assertRaises(KeyboardInterrupt): operation(*args)
                    self.assertEqual(path.read_bytes(), data)
                    self.assertEqual(common.name_resolution_row(case)[2], 'PASS')
                    self.assertEqual(common.case_label(case), 'declared')
                    self.assertEqual(common.case_dir_resolution('declared'), (case, 'declared'))

    def test_resolution_rejects_partial_traversal_and_retries_without_writing(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(common, 'CASES_ROOT', Path(tmp)):
            root = Path(tmp)
            case = root / 'a_version'; case.mkdir()
            log = case / 'retrieval_log.json'
            log.write_text('{"case_id":"declared"}', encoding='utf-8')
            denied = root / 'z_denied'; denied.mkdir()
            before = log.read_bytes()
            scandir = os.scandir
            for error in (PermissionError('synthetic traversal denial'), KeyboardInterrupt('stop')):
                def fail_one(path):
                    if Path(path) == denied:
                        raise error
                    return scandir(path)
                with self.subTest(error=type(error).__name__), patch.object(os, 'scandir', fail_one):
                    with self.assertRaises(type(error)):
                        common.case_dir_resolution('declared')
                self.assertEqual(common.case_dir_resolution('declared'), (case, 'declared'))
                self.assertEqual(log.read_bytes(), before)
            alias = root / 'alias'
            alias.symlink_to(case, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, '심볼릭 링크'):
                common.case_dir_resolution('declared')
            alias.unlink()
            log.unlink()
            log.symlink_to(root / 'missing')
            with self.assertRaisesRegex(ValueError, '심볼릭 링크'):
                common.case_dir_resolution('declared')
            log.unlink()
            log.mkdir()
            with self.assertRaises(ValueError):
                common.case_dir_resolution('declared')
            log.rmdir()
            for value in ([], True, None, '../escape', ''):
                log.write_text(json.dumps({'case_id': value}), encoding='utf-8')
                with self.subTest(value=value), self.assertRaises(ValueError):
                    common.case_dir_resolution('declared')
            log.write_bytes(before)
            self.assertEqual(common.case_dir_resolution('declared'), (case, 'declared'))
            self.assertEqual({p.name for p in root.iterdir()}, {'a_version', 'z_denied'})

    def test_split_preflight_preserves_external_and_existing_files(self):
        cfg = {'index_name':'README.md'}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); case = root/'case'; case.mkdir(); outside = root/'outside'; outside.mkdir()
            sentinel = outside/'keep.md'; sentinel.write_text('preserve')
            d = plan_split.parts_dir(case); d.symlink_to(outside, target_is_directory=True)
            parts = [{'name':'01_head.md', 'text':'synthetic'}]
            with patch.object(plan_split, 'build', return_value=(parts, 'index')), patch.object(plan_split, 'config', return_value=cfg):
                with self.assertRaisesRegex(ValueError, '심볼릭'): plan_split.write_split(case)
            self.assertEqual(sentinel.read_text(), 'preserve'); d.unlink(); d.mkdir()
            old = d/'old.md'; old.write_text('preserve')
            for name in ('../escape.md', '/tmp/escape.md', 'README.md'):
                with self.subTest(name=name), patch.object(plan_split, 'build', return_value=([{'name':name,'text':'new'}], 'index')), patch.object(plan_split, 'config', return_value=cfg):
                    with self.assertRaises(ValueError): plan_split.write_split(case)
                self.assertEqual(old.read_text(), 'preserve')
            with patch.object(plan_split, 'build', return_value=(parts, 'index')), patch.object(plan_split, 'config', return_value=cfg):
                written = plan_split.write_split(case)
            self.assertEqual([p.name for p in written], ['README.md','01_head.md'])
            self.assertFalse(old.exists())

    def test_split_keeps_source_separators_without_trailing_blank_lines(self):
        cfg = {'split_level': 2, 'index_name': 'README.md',
               'part_pattern': '{index:02d}_{key}.md', 'head_key': 'head'}
        source = ('# 기획\n\n소개  \n다음 줄\n\u00a0\n\n\n'
                  '## 첫 절\n\n| 값 |\n| --- |\n| α |\n\n'
                  '## 둘째 절\n본문\n')
        with patch.object(plan_split, 'config', return_value=cfg):
            parts = plan_split.plan_parts(source)
        self.assertEqual(len(parts), 3)
        self.assertEqual(''.join(part['text'] for part in parts), source)
        self.assertEqual(parts[0]['text'], '# 기획\n\n소개  \n다음 줄\n\u00a0\n')
        self.assertTrue(parts[1]['text'].startswith('\n\n## 첫 절\n'))
        self.assertTrue(parts[2]['text'].startswith('\n## 둘째 절\n'))
        lines = source.splitlines(keepends=True)
        for part in parts:
            self.assertTrue(part['text'].endswith('\n'))
            self.assertFalse(part['text'].endswith('\n\n'))
            self.assertEqual(part['text'], ''.join(
                lines[part['first_line'] - 1:part['last_line']]))
            self.assertEqual(part['lines'], len(part['text'].splitlines()))
            self.assertEqual(part['bytes'], len(part['text'].encode('utf-8')))

    def test_split_write_and_publication_failures_preserve_old_view_and_retry(self):
        parts = [{'name': '01_head.md', 'text': 'new body'}]
        cfg = {'index_name': 'README.md'}
        original_rename = Path.rename
        for phase in ('write', 'publish', 'interrupt'):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as tmp:
                case = Path(tmp); d = plan_split.parts_dir(case); d.mkdir()
                old = d / 'old.md'; old.write_text('old complete view')
                def rename(path, target):
                    if path.name == 'view':
                        if phase == 'interrupt':
                            raise KeyboardInterrupt('synthetic interrupted publication')
                        raise OSError('synthetic failed publication')
                    return original_rename(path, target)
                error = KeyboardInterrupt if phase == 'interrupt' else OSError
                injection = (patch.object(plan_split, 'write_text_atomic', side_effect=OSError('write'))
                             if phase == 'write' else patch.object(Path, 'rename', rename))
                with patch.object(plan_split, 'build', return_value=(parts, 'new index')), \
                        patch.object(plan_split, 'config', return_value=cfg):
                    with injection, self.assertRaises(error):
                        plan_split.write_split(case)
                    self.assertEqual(old.read_text(), 'old complete view')
                    self.assertEqual(list(case.iterdir()), [d])
                    written = plan_split.write_split(case)
                    self.assertEqual([p.read_text() for p in written], ['new index', 'new body'])
                    self.assertFalse(old.exists())
                    self.assertEqual(list(case.iterdir()), [d])

    def test_split_failed_restore_keeps_recoverable_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp); d = plan_split.parts_dir(case); d.mkdir()
            (d / 'old.md').write_text('recoverable original')
            original_rename = Path.rename
            def rename(path, target):
                if path.name in {'view', 'previous'}:
                    raise OSError('synthetic publish and restore failure')
                return original_rename(path, target)
            with patch.object(plan_split, 'build', return_value=([], 'new index')), \
                    patch.object(plan_split, 'config', return_value={'index_name': 'README.md'}), \
                    patch.object(Path, 'rename', rename), self.assertRaises(OSError):
                plan_split.write_split(case)
            backups = list(case.glob('.*.split-*/previous/old.md'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(), 'recoverable original')

    def test_split_competing_writer_fails_before_building(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            fd = plan_split.os.open(case, plan_split.os.O_RDONLY | plan_split.os.O_DIRECTORY)
            try:
                plan_split.fcntl.flock(fd, plan_split.fcntl.LOCK_EX | plan_split.fcntl.LOCK_NB)
                with patch.object(plan_split, 'build') as build, self.assertRaises(BlockingIOError):
                    plan_split.write_split(case)
                build.assert_not_called()
                self.assertEqual(list(case.iterdir()), [])
            finally:
                plan_split.os.close(fd)

    def test_split_verification_rejects_aliases_bad_names_and_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp); d = plan_split.parts_dir(case)
            parts = [{'name': '01_head.md', 'text': 'body'}]
            cfg = {'index_name': 'README.md'}
            (case / plan_split.plan_doc.PLAN_NAME).write_text('body')
            with patch.object(plan_split, 'build', return_value=(parts, 'index')), \
                    patch.object(plan_split, 'config', return_value=cfg):
                plan_split.write_split(case)
                self.assertTrue(all(v[0] == 'PASS' for v in plan_split.verify(case).values()))
                external = case / 'external.md'; external.write_text('body')
                chunk = d / parts[0]['name']; chunk.unlink(); chunk.symlink_to(external)
                self.assertEqual(plan_split.verify(case)['present'][0], 'FAIL')
                self.assertEqual(external.read_text(), 'body')
                chunk.unlink(); chunk.write_bytes(b'\xff')
                self.assertEqual(plan_split.verify(case)['byte_identical'][0], 'FAIL')
                chunk.write_text('body')
                self.assertTrue(all(v[0] == 'PASS' for v in plan_split.verify(case).values()))
                parts[0]['name'] = '../external.md'
                self.assertEqual(plan_split.verify(case)['present'][0], 'FAIL')

    def test_split_special_entries_fail_without_removing_the_existing_view(self):
        for kind in ('fifo', 'socket', 'directory'):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as tmp:
                case = Path(tmp); d = plan_split.parts_dir(case)
                parts = [{'name': '01_head.md', 'text': 'body'}]
                (case / plan_split.plan_doc.PLAN_NAME).write_text('body')
                with patch.object(plan_split, 'build', return_value=(parts, 'index')), \
                        patch.object(plan_split, 'config', return_value={'index_name': 'README.md'}):
                    plan_split.write_split(case)
                    prior = {p.name: p.read_bytes() for p in d.iterdir()}
                    special = d / 'unmanaged'
                    with socket.socket(socket.AF_UNIX) as endpoint:
                        if kind == 'fifo':
                            os.mkfifo(special)
                        elif kind == 'socket':
                            endpoint.bind(str(special))
                        else:
                            special.mkdir()
                        self.assertEqual(plan_split.verify(case)['present'][0], 'FAIL')
                        with self.assertRaises(ValueError):
                            plan_split.write_split(case)
                        self.assertTrue(special.exists())
                        self.assertEqual({p.name: p.read_bytes() for p in d.iterdir()
                                          if p.is_file()}, prior)
                    special.rmdir() if kind == 'directory' else special.unlink()
                    plan_split.write_split(case)
                    self.assertTrue(all(v[0] == 'PASS' for v in plan_split.verify(case).values()))


if __name__ == '__main__': unittest.main(verbosity=2)
