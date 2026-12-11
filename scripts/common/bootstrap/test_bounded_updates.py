#!/usr/bin/env python3
"""선택 구축 이후 Phase-10/11의 지원 범위와 불변 generation 경계를 검사한다.

Spec: docs/common/process/internal_update_guide.md.
Ontology: 선택한 규격과 Release의 원문 신원을 유지한다.
Cycle: 저장된 선택 → 갱신 사전 검사 → FTP 판본 선택.
사용: python3 -B scripts/common/bootstrap/test_bounded_updates.py
LLM·네트워크·DB·모델 호출: 없음. 임시 범위와 스캐너 대역을 사용한다.
"""
from __future__ import annotations

from copy import deepcopy
import json
import logging
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE), str(ROOT / 'scripts/common'),
                str(ROOT / 'scripts/common/common'),
                str(ROOT / 'scripts/tsg/RAN/formal/common/phase-11')]
import bounded_scope
from common import operation_targets as targets
import phase11_collection as collection
import phase11_ftp as ftp


class BoundedUpdateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-bounded-update-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.scope = {
            'build_mode': 'bounded', 'full': False, 'wgs': ['RAN1'],
            'requested': {'RAN1': None}, 'company_min_tdocs': 10,
            'selection': {'data_kinds': ['TS'], 'specs': {'RAN1': ['38.211']},
                          'releases': [18], 'mail': None},
        }
        self.scope['namespace'] = bounded_scope.selection_digest(self.scope)[:16]
        self.scope_file = self.root / 'logs/common/bootstrap/scope.json'
        self.scope_file.parent.mkdir(parents=True)
        self.scope_file.write_text(json.dumps(self.scope))
        control = patch.object(targets.axis, 'PROJECT_ROOT', self.root)
        control.start()
        self.addCleanup(control.stop)
        self.config = SimpleNamespace(wg_name='RAN1', wg='RAN1',
                                      ts_scope_specs=['38.211', '38.214'],
                                      ftp_root_url='https://example.invalid/archive',
                                      ftp_timeout=1, ftp_verify_ssl=True,
                                      get_ts_docx_dir=lambda number: self.root / number)

    def test_no_meeting_update_runs_against_ts_only_scope(self):
        with patch.object(targets, 'canonical_neo4j_errors', side_effect=AssertionError('DB check')):
            self.assertTrue(targets.phase10_target_errors(self.config))

    def test_explicit_allowed_target_is_required_before_collection(self):
        self.assertTrue(targets.phase11_target_errors(self.config, 'ts', 0))
        self.assertTrue(targets.phase11_target_errors(self.config, 'tr', 0, ['38.211']))
        self.assertTrue(targets.phase11_target_errors(self.config, 'ts', 0, ['38.214']))
        for task in (None, 0, 1, 2, 3):
            with self.subTest(task=task):
                self.assertIn('generation', ' '.join(targets.phase11_target_errors(
                    self.config, 'ts', task, ['38.211'])))

    def test_invalid_saved_selection_cannot_fall_back_to_full(self):
        invalid = deepcopy(self.scope)
        invalid['selection']['releases'] = [19]
        self.scope_file.write_text(json.dumps(invalid))
        self.assertTrue(targets.phase11_target_errors(self.config, 'ts', 0, ['38.211']))

    def test_scanner_selects_latest_version_within_release(self):
        session = Mock(headers={})
        scanner = ftp.FTPScanner('https://example.invalid/archive', session_factory=lambda: session)
        self.addCleanup(scanner.close)
        archives = ['38211-h99.zip', '38211-i10.zip', '38211-i20.zip', '38211-j10.zip']
        self.assertEqual(scanner._detect_latest(archives, '38211'), ('j10', '38211-j10.zip'))
        scanner.restrict_releases([18])
        self.assertEqual(scanner._detect_latest(archives, '38211'), ('i20', '38211-i20.zip'))
        destination = self.root / 'uncreated' / 'docx'
        self.assertEqual(scanner.download_and_extract('38.211', '38211-j10.zip', destination)['status'], 'FAILED')
        self.assertFalse(destination.parent.exists())
        session.get.assert_not_called()

    def test_collection_validates_all_results_before_any_download_or_state_write(self):
        scanner = Mock()
        scanner.scan_versions.return_value = [
            SimpleNamespace(doc_number='38.211', error='', ftp_version='i20'),
            SimpleNamespace(doc_number='38.214', error='', ftp_version='j00'),
        ]
        state = Mock()
        state.get_all_ts_versions.return_value = {}
        with self.assertRaisesRegex(ValueError, '선택 범위 밖'):
            collection.run_collection(self.config, state, ['38.211'], family='ts',
                                      dry_run=True,
                                      scanner_factory=lambda **kwargs: scanner,
                                      logger=logging.getLogger(__name__))
        scanner.restrict_releases.assert_called_once_with([18])
        scanner.scan_versions.assert_called_once_with(['38.211'], {})
        scanner.download_and_extract.assert_not_called()
        state.complete_ts_task.assert_not_called()
        scanner.close.assert_called_once()

    def test_latest_release_outside_contract_is_refused_before_writes(self):
        scanner = Mock()
        scanner.scan_versions.return_value = [SimpleNamespace(doc_number='38.211', error='', ftp_version='j00')]
        state = Mock()
        state.get_all_ts_versions.return_value = {}
        with self.assertRaisesRegex(ValueError, 'Release'):
            collection.run_collection(self.config, state, ['38.211'], family='ts',
                                      dry_run=True,
                                      scanner_factory=lambda **kwargs: scanner,
                                      logger=logging.getLogger(__name__))
        scanner.download_and_extract.assert_not_called()
        state.complete_ts_task.assert_not_called()

    def test_live_collection_refuses_before_scanner_source_or_state_mutation(self):
        scanner_factory = Mock(side_effect=AssertionError('scanner construction'))
        state = Mock()
        before = self.scope_file.read_bytes()
        with self.assertRaisesRegex(ValueError, 'generation'):
            collection.run_collection(self.config, state, ['38.211'], family='ts',
                scanner_factory=scanner_factory, logger=logging.getLogger(__name__))
        scanner_factory.assert_not_called()
        state.reopen_ts.assert_not_called()
        state.complete_ts_task.assert_not_called()
        state.update_ts_version.assert_not_called()
        self.assertEqual(self.scope_file.read_bytes(), before)
        self.assertFalse((self.root / '38.211').exists())

    def test_selected_collection_dry_run_changes_no_source_or_state(self):
        scanner = Mock()
        scanner.scan_versions.return_value = [SimpleNamespace(doc_number='38.211', error='',
            ftp_version='i20', state_version='i10', changed=True, is_new=False,
            zip_filename='38211-i20.zip')]
        state = Mock()
        state.get_all_ts_versions.return_value = {'38.211': 'i10'}
        state.get_ts_entry.return_value = {'status': 'completed'}
        before = self.scope_file.read_bytes()
        result = collection.run_collection(self.config, state, ['38.211'], family='ts', dry_run=True,
                    scanner_factory=lambda **kwargs: scanner, logger=logging.getLogger(__name__))
        self.assertEqual(result['collected'], [{'spec': '38.211', 'version': 'i20', 'dry_run': True}])
        scanner.restrict_releases.assert_called_once_with([18])
        scanner.download_and_extract.assert_not_called()
        scanner.close.assert_called_once()
        state.reopen_ts.assert_not_called()
        state.complete_ts_task.assert_not_called()
        state.update_ts_version.assert_not_called()
        self.assertEqual(self.scope_file.read_bytes(), before)
        self.assertFalse((self.root / '38.211').exists())

    def test_full_collection_and_task_zero_keep_existing_live_behavior(self):
        self.scope_file.unlink()
        self.assertEqual(targets.phase11_target_errors(self.config, 'ts', 0, ['38.211']), [])
        self.assertEqual(targets.phase10_target_errors(self.config, tasks=(1,)), [])
        scanner = Mock()
        scanner.scan_versions.return_value = [SimpleNamespace(doc_number='38.211', error='',
            ftp_version='i20', state_version='i10', changed=True, is_new=False,
            zip_filename='38211-i20.zip')]
        scanner.download_and_extract.return_value = {'status': 'SUCCESS', 'docx_files': ['synthetic.docx']}
        state = Mock()
        state.get_all_ts_versions.return_value = {'38.211': 'i10'}
        state.get_ts_entry.return_value = {'status': 'completed'}
        result = collection.run_collection(self.config, state, ['38.211'], family='ts',
                    scanner_factory=lambda **kwargs: scanner, logger=logging.getLogger(__name__))
        self.assertEqual(result['collected_count'], 1)
        scanner.restrict_releases.assert_not_called()
        scanner.download_and_extract.assert_called_once()
        state.reopen_ts.assert_called_once_with('38.211')
        state.complete_ts_task.assert_called_once()
        state.update_ts_version.assert_called_once_with('38.211', 'i20')


if __name__ == '__main__':
    unittest.main()
