#!/usr/bin/env python3
"""test_prepare_scope.py — 초기 입력 신원·범위 재사용과 쓰기 경계의 회귀 검사.

Spec: docs/common/process/internal_install_guide.md 범위 고르기.
Ontology: 선택한 WG·회의 범위와 입력 SHA 계약.
Cycle: 임시 저장소 준비 → 범위 변경·거절 → 바이트 대조.
배경: 관리 입력의 정상 갱신과 원본 파일 보호를 함께 검증한다.
사용: python3 -m unittest test_prepare_scope (bootstrap을 PYTHONPATH에 지정).
LLM 호출: 없음. 네트워크 접근: 없음.
"""
import contextlib
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import prepare_scope as scope


class ExistingSeedTests(unittest.TestCase):
    def test_existing_equivalent_seed_is_pinned_for_downstream_readers(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            target, store = root / 'data/meetings.txt', root / 'seed.txt'
            target.parent.mkdir()
            store.write_text('RAN1#1\n')
            target.write_bytes(b'RAN1#1\r\n')
            receipt = root / 'scope.json'
            step = SimpleNamespace(wg='RAN1', seeds=[target], seed_specs=[{}])
            with contextlib.ExitStack() as stack:
                for obj, key, value in [(scope, 'PROJECT_ROOT', root), (scope, 'STATE_FILE', root/'state.json'),
                        (scope.sg, 'SCOPE_FILE', receipt), (scope.sg, 'SPECIAL_WGS', [])]:
                    stack.enter_context(patch.object(obj, key, value))
                for key, value in [('load_scope', None), ('load', {}), ('expand', [step]),
                        ('seed_store', store), ('is_meeting_list', True), ('seed_view', ['RAN1#1'])]:
                    stack.enter_context(patch.object(scope.sg, key, return_value=value))
                stack.enter_context(patch.object(scope.sg, 'meeting_names', side_effect=lambda s,w: s.splitlines()))
                stack.enter_context(patch.object(scope.sg, 'meeting_number', side_effect=lambda s: int(s.split('#')[1])))
                stack.enter_context(patch('sys.argv', ['prepare', '--build-mode', 'full', '--scope', 'RAN1']))
                stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
                self.assertEqual(scope._main(), 0)
            data = json.loads(receipt.read_text())
            self.assertEqual(data['written']['data/meetings.txt'], hashlib.sha256(target.read_bytes()).hexdigest())
            self.assertEqual(target.read_bytes(), b'RAN1#1\r\n')


class ScopeChoiceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-scope-fixture-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.receipt = self.root / 'logs/common/bootstrap/scope.json'
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for obj, key, value in [(scope, 'PROJECT_ROOT', self.root),
                                (scope, 'STATE_FILE', self.receipt.with_name('state.json')),
                                (scope.sg, 'SCOPE_FILE', self.receipt),
                                (scope.sg, 'SPECIAL_WGS', [])]:
            self.stack.enter_context(patch.object(obj, key, value))
        self.stack.enter_context(patch.object(scope.sg, 'load', return_value={}))
        self.stack.enter_context(patch.object(scope.sg, 'expand', return_value=[
            SimpleNamespace(wg=wg, seeds=[], seed_specs=[])
            for wg in ('RAN1', 'RAN2')]))
        self.stack.enter_context(patch.object(scope.sg, 'missing_scope_dependencies', return_value={}))

    def run_scope(self, *args):
        with patch('sys.argv', ['prepare_scope.py', *args]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return scope.main()

    def test_fresh_scope_omission_does_not_lock_or_write(self):
        with patch.object(scope, 'bootstrap_lock', side_effect=AssertionError('lock')):
            self.assertEqual(self.run_scope(), 2)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_fresh_wg_selection_without_mode_does_not_lock_or_write(self):
        for args in (('--scope', 'RAN1'), ('--scope', 'RAN1', '--min-company-tdocs', '1')):
            with self.subTest(args=args), \
                    patch.object(scope, 'bootstrap_lock', side_effect=AssertionError('lock')):
                self.assertEqual(self.run_scope(*args), 2)
            self.assertEqual(list(self.root.iterdir()), [])

    def test_unstarted_full_scope_change_requires_explicit_mode_before_lock(self):
        self.assertEqual(self.run_scope('--build-mode', 'full', '--scope', 'RAN1'), 0)
        before = self.receipt.read_bytes()
        with patch.object(scope, 'bootstrap_lock', side_effect=AssertionError('lock')):
            self.assertEqual(self.run_scope('--scope', 'RAN2'), 2)
        self.assertEqual(self.receipt.read_bytes(), before)
        self.assertEqual(self.run_scope('--build-mode', 'full', '--scope', 'RAN2'), 0)
        self.assertEqual(json.loads(self.receipt.read_text())['wgs'], ['RAN2'])

    def test_show_without_saved_scope_is_read_only(self):
        with patch.object(scope, 'bootstrap_lock', side_effect=AssertionError('lock')):
            self.assertEqual(self.run_scope('--show'), 0)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_saved_scope_is_reused_and_show_preserves_its_bytes(self):
        self.assertEqual(self.run_scope('--build-mode', 'full', '--scope', 'RAN1'), 0)
        before = self.receipt.read_bytes()
        self.assertEqual(self.run_scope(), 0)
        self.assertEqual(self.receipt.read_bytes(), before)
        with patch.object(scope, 'bootstrap_lock', side_effect=AssertionError('lock')):
            self.assertEqual(self.run_scope('--show'), 0)
        self.assertEqual(self.receipt.read_bytes(), before)

    def test_explicit_all_working_groups_remain_supported(self):
        self.assertEqual(self.run_scope('--build-mode', 'full', '--scope', 'RAN1', '--scope', 'RAN2'), 0)
        saved = json.loads(self.receipt.read_text())
        self.assertEqual(saved['requested'], {'RAN1': None, 'RAN2': None})
        self.assertEqual(saved['wgs'], ['RAN1', 'RAN2'])
        self.assertTrue(saved['full'])

    def test_company_threshold_is_recorded_and_reused(self):
        self.assertEqual(self.run_scope('--build-mode', 'full', '--scope', 'RAN2', '--min-company-tdocs', '1'), 0)
        self.assertEqual(json.loads(self.receipt.read_text())['company_min_tdocs'], 1)
        before = self.receipt.read_bytes()
        self.assertEqual(self.run_scope(), 0)
        self.assertEqual(self.receipt.read_bytes(), before)

    def test_invalid_company_threshold_and_query_changes_leave_scope_untouched(self):
        self.assertEqual(self.run_scope('--build-mode', 'full', '--scope', 'RAN1'), 0)
        before = self.receipt.read_bytes()
        for args in [('--min-company-tdocs', '0'), ('--min-company-tdocs', '-1'),
                     ('--show', '--min-company-tdocs', '1')]:
            with self.subTest(args=args):
                self.assertEqual(self.run_scope(*args), 2)
                self.assertEqual(self.receipt.read_bytes(), before)
        saved = json.loads(before)
        saved['company_min_tdocs'] = True
        self.receipt.write_text(json.dumps(saved))
        corrupt = self.receipt.read_bytes()
        self.assertEqual(self.run_scope(), 2)
        self.assertEqual(self.receipt.read_bytes(), corrupt)

    def test_company_threshold_change_is_refused_after_build_starts(self):
        self.assertEqual(self.run_scope('--build-mode', 'full', '--scope', 'RAN1', '--min-company-tdocs', '1'), 0)
        before = self.receipt.read_bytes()
        self.receipt.with_name('state.json').write_text('{"steps":{"first":{"status":"done"}}}')
        self.assertEqual(self.run_scope('--build-mode', 'full', '--min-company-tdocs', '10'), 2)
        self.assertEqual(self.receipt.read_bytes(), before)


class SeedPathBoundaryTests(unittest.TestCase):
    def fixture(self, root):
        receipt = root / 'logs/common/bootstrap/scope.json'
        receipt.parent.mkdir(parents=True)
        target = root / 'data/meetings.txt'
        target.parent.mkdir()
        target.write_bytes(b'TSGR1_1\n')
        store = root / 'seeds/meetings.txt'
        store.parent.mkdir()
        store.write_bytes(b'TSGR1_1\nTSGR1_2\n')
        previous = {'requested': {'RAN1': [1, 1]}, 'wgs': ['RAN1'],
                    'meetings': {'RAN1': ['TSGR1_1']}, 'full': False,
                    'written': {'data/meetings.txt': scope.sha256(target.read_bytes())}}
        receipt.write_text(json.dumps(previous))
        step = SimpleNamespace(wg='RAN1', seeds=[target],
                               seed_specs=[{'doc_type': 'meetings', 'file': 'meeting_list.txt'}])
        return receipt, target, store, previous, step

    def run_fixture(self, root, receipt, store, step, *args):
        with contextlib.ExitStack() as stack:
            for obj, key, value in [(scope, 'PROJECT_ROOT', root),
                                    (scope, 'STATE_FILE', receipt.with_name('state.json')),
                                    (scope.sg, 'SCOPE_FILE', receipt),
                                    (scope.sg, 'SPECIAL_WGS', [])]:
                stack.enter_context(patch.object(obj, key, value))
            for key, value in [('load', {}), ('expand', [step]), ('seed_store', store),
                               ('missing_scope_dependencies', {})]:
                stack.enter_context(patch.object(scope.sg, key, **(
                    {'side_effect': value} if key == 'seed_store' and callable(value)
                    else {'return_value': value})))
            stack.enter_context(patch('sys.argv', ['prepare_scope.py', *args]))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            return scope.main()

    def test_managed_seed_can_change_both_directions_and_reuse_scope(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            receipt, target, store, _, step = self.fixture(root)
            for meeting in (2, 1):
                self.assertEqual(self.run_fixture(root, receipt, store, step,
                                                 '--build-mode', 'full', '--scope', f'RAN1:{meeting}'), 0)
                self.assertEqual(target.read_text(), f'TSGR1_{meeting}\n')
                saved = json.loads(receipt.read_text())
                self.assertEqual(saved['written']['data/meetings.txt'], scope.sha256(target.read_bytes()))
                before = {p: p.read_bytes() for p in (receipt, target)}
                self.assertEqual(self.run_fixture(root, receipt, store, step), 0)
                self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_seed_replace_failure_preserves_previous_seed_scope_and_hardlink(self):
        import os
        import atomic_io
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            receipt, target, store, _, step = self.fixture(root)
            sibling = target.with_name('original.txt')
            os.link(target, sibling)
            before = {p: p.read_bytes() for p in (receipt, target, sibling)}
            with patch.object(atomic_io.os, 'replace', side_effect=OSError('injected replacement failure')):
                with self.assertRaisesRegex(OSError, 'injected replacement failure'):
                    self.run_fixture(root, receipt, store, step, '--build-mode', 'full', '--scope', 'RAN1:2')
            self.assertEqual({p: p.read_bytes() for p in before}, before)
            self.assertEqual(sorted(p.name for p in target.parent.iterdir()), ['meetings.txt', 'original.txt'])

    def test_scope_replace_failure_preserves_previous_receipt_and_cleans_temporary(self):
        import atomic_io
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            receipt, target, store, _, step = self.fixture(root)
            before = {p: p.read_bytes() for p in (receipt, target)}
            with patch.object(atomic_io.os, 'replace', side_effect=OSError('injected replacement failure')):
                with self.assertRaisesRegex(OSError, 'injected replacement failure'):
                    self.run_fixture(root, receipt, store, step)
            self.assertEqual({p: p.read_bytes() for p in before}, before)
            self.assertEqual(sorted(p.name for p in receipt.parent.iterdir()), ['.lock', 'scope.json'])

    def test_exact_folder_filter_distinguishes_bis_reuses_and_pins_downstream_input(self):
        import prepare_inputs
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            receipt, target, store, _, step = self.fixture(root)
            store.write_text('TSGR1_1\nTSGR1_1bis\nTSGR1_2\n')
            self.assertEqual(self.run_fixture(root, receipt, store, step, '--build-mode', 'full', '--scope', 'RAN1:1',
                                              '--meeting', 'RAN1:TSGR1_1bis'), 0)
            self.assertEqual(target.read_text(), 'TSGR1_1bis\n')
            saved = json.loads(receipt.read_text())
            self.assertEqual(saved['meeting_filters'], {'RAN1': {'include': ['TSGR1_1bis']}})
            self.assertEqual(saved['meetings']['RAN1'], ['TSGR1_1bis'])
            self.assertEqual(prepare_inputs.selected_meetings(root, 'RAN1'), ['TSGR1_1bis'])
            before = {p: p.read_bytes() for p in (receipt, target)}
            self.assertEqual(self.run_fixture(root, receipt, store, step), 0)
            self.assertEqual({p: p.read_bytes() for p in before}, before)
            self.assertEqual(self.run_fixture(root, receipt, store, step, '--show', '--details'), 0)
            self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_exclusion_and_disjoint_exact_folders_preserve_catalog_order(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            receipt, target, store, _, step = self.fixture(root)
            store.write_text('TSGR1_1\nTSGR1_1bis\nTSGR1_2\nTSGR1_3\n')
            self.assertEqual(self.run_fixture(root, receipt, store, step, '--build-mode', 'full', '--scope', 'RAN1',
                                              '--exclude-meeting', 'RAN1:TSGR1_1bis'), 0)
            self.assertEqual(target.read_text(), 'TSGR1_1\nTSGR1_2\nTSGR1_3\n')
            self.assertEqual(self.run_fixture(root, receipt, store, step, '--build-mode', 'full', '--scope', 'RAN1',
                                              '--meeting', 'RAN1:TSGR1_3',
                                              '--meeting', 'RAN1:TSGR1_1'), 0)
            self.assertEqual(target.read_text(), 'TSGR1_1\nTSGR1_3\n')
            # Explicit --scope without folder conditions resets them before a build starts.
            self.assertEqual(self.run_fixture(root, receipt, store, step, '--build-mode', 'full', '--scope', 'RAN1'), 0)
            self.assertEqual(target.read_bytes(), store.read_bytes())
            self.assertNotIn('meeting_filters', json.loads(receipt.read_text()))

    def test_invalid_or_conflicting_folder_conditions_never_change_seeds_or_scope(self):
        cases = [('--meeting', 'RAN1:absent'), ('--meeting', 'RAN2:TSGR1_1'),
                 ('--meeting', 'TSGR1_1'), ('--meeting', 'RAN1:../escape'),
                 ('--meeting', 'RAN1:TSGR1_1', '--exclude-meeting', 'RAN1:TSGR1_1'),
                 ('--meeting', 'RAN1:TSGR1_1', '--meeting', 'RAN1:TSGR1_1'),
                 ('--build-mode', 'full', '--scope', 'RAN1:1', '--meeting', 'RAN1:TSGR1_2')]
        for args in cases:
            with self.subTest(args=args), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                receipt, target, store, _, step = self.fixture(root)
                before = {p: p.read_bytes() for p in (receipt, target)}
                self.assertEqual(self.run_fixture(root, receipt, store, step, '--build-mode', 'full', *args), 2)
                self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_folder_only_change_is_refused_after_any_build_step(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            receipt, target, store, _, step = self.fixture(root)
            receipt.with_name('state.json').write_text('{"steps":{"first":{"status":"running"}}}')
            before = {p: p.read_bytes() for p in (receipt, target)}
            self.assertEqual(self.run_fixture(root, receipt, store, step,
                                              '--build-mode', 'full', '--meeting', 'RAN1:TSGR1_1'), 2)
            self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_corrupted_saved_selection_never_succeeds_as_an_empty_or_broader_scope(self):
        cases = [lambda s: s.update(meeting_filters=None),
                 lambda s: s.update(meeting_filters={'RAN2': {'include': ['TSGR2_1']}}),
                 lambda s: s.update(requested={}),
                 lambda s: s.update(requested={'RAN9': None}, wgs=['RAN9']),
                 lambda s: s.update(requested={'RAN1': [2, 1]}),
                 lambda s: s.update(wgs=[]),
                 lambda s: s.update(meeting_filters={'RAN1': {'include': 'TSGR1_1'}})]
        for corrupt in cases:
            with self.subTest(corrupt=corrupt), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                receipt, target, store, previous, step = self.fixture(root)
                corrupt(previous)
                receipt.write_text(json.dumps(previous))
                before = {p: p.read_bytes() for p in (receipt, target)}
                self.assertEqual(self.run_fixture(root, receipt, store, step), 2)
                self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_catalog_query_is_read_only_and_rejects_combined_write_flags(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            receipt, target, store, _, step = self.fixture(root)
            before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
            with patch.object(scope, 'bootstrap_lock', side_effect=AssertionError('lock')):
                self.assertEqual(self.run_fixture(root, receipt, store, step,
                                                  '--list-meetings', 'RAN1'), 0)
                self.assertEqual(self.run_fixture(root, receipt, store, step,
                                                  '--list-meetings', 'RAN1', '--build-mode', 'full', '--scope', 'RAN1'), 2)
                self.assertEqual(self.run_fixture(root, receipt, store, step, '--details'), 2)
            self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_started_run_and_unmanaged_seed_refuse_without_changing_existing_bytes(self):
        for defect in ('started', 'edited'):
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                receipt, target, store, _, step = self.fixture(root)
                if defect == 'started':
                    receipt.with_name('state.json').write_text('{"steps":{"first":{}}}')
                else:
                    target.write_text('TSGR1_1\n# manual input\n')
                before = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
                self.assertEqual(self.run_fixture(root, receipt, store, step, '--build-mode', 'full', '--scope', 'RAN1:2'), 2)
                self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_unsafe_paths_are_refused_before_seed_or_external_bytes_change(self):
        defects = ('source', 'source_parent', 'target', 'target_parent',
                   'scope', 'scope_tmp', 'state', 'control_parent', 'lock',
                   'previous_symlink', 'previous_escape', 'dangling_target',
                   'internal_source', 'internal_target')
        for defect in defects:
            with self.subTest(defect=defect), tempfile.TemporaryDirectory() as name:
                outer = Path(name)
                root = outer / 'repo'
                root.mkdir()
                receipt, target, store, previous, step = self.fixture(root)
                external = outer / 'original.txt'
                external.write_bytes(b'TSGR1_1\n')
                if defect in ('source', 'target', 'scope', 'scope_tmp', 'state', 'lock', 'dangling_target',
                              'internal_source', 'internal_target'):
                    path = {'source': store, 'target': target, 'scope': receipt,
                            'scope_tmp': receipt.with_suffix('.tmp'),
                            'state': receipt.with_name('state.json'),
                            'lock': receipt.with_name('.lock'), 'dangling_target': target,
                            'internal_source': store, 'internal_target': target}[defect]
                    if path.exists():
                        path.unlink()
                    # Scope symlinks contain valid JSON so refusal cannot rely on a parse error.
                    if defect == 'scope':
                        external.write_text(json.dumps(previous))
                    elif defect == 'state':
                        external.write_text('{}')
                    elif defect in ('source', 'internal_source'):
                        external.write_bytes(b'TSGR1_1\nTSGR1_2\n')
                    if defect.startswith('internal_'):
                        external = root / 'ordinary-input.txt'
                        external.write_bytes(b'TSGR1_1\nTSGR1_2\n' if defect == 'internal_source' else b'TSGR1_1\n')
                    path.symlink_to(outer / 'absent.txt' if defect == 'dangling_target' else external)
                elif defect in ('source_parent', 'target_parent', 'control_parent'):
                    parent = {'source_parent': store.parent, 'target_parent': target.parent,
                              'control_parent': receipt.parent}[defect]
                    destination = outer / 'external-directory'
                    parent.rename(destination)
                    parent.symlink_to(destination, target_is_directory=True)
                else:
                    if defect == 'previous_symlink':
                        old = root / 'data/old.txt'
                        old.symlink_to(external)
                        key = 'data/old.txt'
                    else:
                        key = '../original.txt'
                    previous['written'][key] = scope.sha256(external.read_bytes())
                    receipt.write_text(json.dumps(previous))
                before = {p: p.read_bytes() for p in outer.rglob('*')
                          if p.is_file() and not p.is_symlink()}
                self.assertEqual(self.run_fixture(root, receipt, store, step, '--build-mode', 'full', '--scope', 'RAN1:2'), 2)
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertFalse((outer / 'absent.txt').exists())
                if defect == 'control_parent':
                    self.assertFalse((outer / 'external-directory/.lock').exists())

    def test_later_unsafe_seed_cannot_partially_publish_an_earlier_seed(self):
        for unsafe in ('source', 'target'):
            with self.subTest(unsafe=unsafe), tempfile.TemporaryDirectory() as name:
                outer = Path(name)
                root = outer / 'repo'
                root.mkdir()
                receipt, target, store, _, step = self.fixture(root)
                later = root / 'data/later.txt'
                other_store = root / 'seeds/later.txt'
                other_store.write_bytes(store.read_bytes())
                external = outer / 'original.txt'
                external.write_bytes(store.read_bytes())
                if unsafe == 'source':
                    other_store.unlink()
                    other_store.symlink_to(external)
                else:
                    later.symlink_to(external)
                step.seeds.append(later)
                step.seed_specs.append(step.seed_specs[0].copy())
                def seed_store(spec, wg):
                    return store if spec is step.seed_specs[0] else other_store
                before = {p: p.read_bytes() for p in (receipt, target, external)}
                self.assertEqual(self.run_fixture(root, receipt, seed_store, step,
                                                 '--build-mode', 'full', '--scope', 'RAN1:2'), 2)
                self.assertEqual({p: p.read_bytes() for p in before}, before)
                self.assertFalse(later.exists() and not later.is_symlink())


if __name__ == '__main__':
    unittest.main()
