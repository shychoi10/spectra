#!/usr/bin/env python3
"""test_source_manifest.py — 로컬 후보의 파일 누락·변조·외부 참조를 검사한다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 2.
Ontology: 해당 없음 (소스 무결성).
Cycle: 사내 배포 준비.
배경: 빈 Git 저장소인 로컬 후보를 공개 커밋과 구분하여 검증한다.
사용: python -m unittest discover -s scripts/common/bootstrap -p test_source_manifest.py
LLM 호출: 0건.
"""
import hashlib
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import check_stage_graph as check


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.file = self.root / 'module.py'
        self.file.write_text('VALUE = 1\n')
        self.row = {'path': 'module.py', 'sha256': hashlib.sha256(self.file.read_bytes()).hexdigest()}
        self.manifest = self.root / 'manifest.json'

    def write(self, rows):
        self.manifest.write_text(json.dumps({'files': rows, 'generated_files': []}))

    def test_membership_requires_matching_bytes(self):
        self.write([self.row])
        self.assertEqual(check.manifest_files(self.manifest, self.root), {'module.py'})
        self.file.write_text('VALUE = 2\n')
        with self.assertRaisesRegex(ValueError, '해시 불일치'):
            check.manifest_files(self.manifest, self.root)

    def test_missing_file_rejected(self):
        self.write([self.row])
        self.file.unlink()
        with self.assertRaises(ValueError):
            check.manifest_files(self.manifest, self.root)

    def test_duplicate_and_traversal_rejected(self):
        for rows in ([self.row, self.row], [{'path': '../outside.py', 'sha256': 'x'}]):
            self.write(rows)
            with self.assertRaises(ValueError):
                check.manifest_files(self.manifest, self.root)

    def test_symlink_rejected(self):
        (self.root / 'alias.py').symlink_to(self.file)
        self.write([dict(self.row, path='alias.py')])
        with self.assertRaises(ValueError):
            check.manifest_files(self.manifest, self.root)

    def test_empty_manifest_rejected(self):
        self.write([])
        with self.assertRaises(ValueError):
            check.manifest_files(self.manifest, self.root)

    def test_invalid_document_list_row_and_path_types_are_controlled_errors(self):
        documents = ([], None, 3, {'files': None}, {'generated_files': {}},
                     {'files': [None]}, {'files': [3]}, {'files': ['module.py']},
                     {'files': [{'path': 3}]}, {'files': [{'path': None}]},
                     {'files': [dict(self.row, path='./module.py')]})
        for document in documents:
            with self.subTest(document=document):
                self.manifest.write_text(json.dumps(document))
                with self.assertRaises(ValueError):
                    check.manifest_files(self.manifest, self.root)
        for document in ([], None, 3):
            self.manifest.write_text(json.dumps(document))
            with self.assertRaises(ValueError):
                check.manifest_exclusions(self.manifest)

    def test_malformed_source_manifest_cli_fails_without_traceback(self):
        for document in ([], {'files': [3]}, {'files': [None]}):
            self.manifest.write_text(json.dumps(document))
            output = io.StringIO()
            with mock.patch.object(check.sg, 'load', return_value={'stages': []}), \
                 mock.patch.object(check.sg, 'expand', return_value=[]), \
                 mock.patch('sys.argv', ['check_stage_graph.py', '--source-manifest', str(self.manifest)]), \
                 redirect_stdout(output):
                self.assertEqual(check.main(), 1)
            self.assertIn('FAIL — source manifest:', output.getvalue())
            self.assertNotIn('Traceback', output.getvalue())

    def test_excluded_file_and_directory_require_documented_boundary(self):
        self.manifest.write_text(json.dumps({'excluded': [
            {'path': 'scripts/migrations/', 'reason': 'excluded_directory'},
            {'path': 'scripts/oneoff.py', 'reason': 'maintenance_or_research_only'},
        ]}))
        exclusions = check.manifest_exclusions(self.manifest)
        self.assertIsNotNone(check.documented_omission('scripts/migrations/repair.py', exclusions))
        self.assertIsNotNone(check.documented_omission('scripts/oneoff.py', exclusions))
        self.assertIsNone(check.documented_omission('scripts/migrations_other/repair.py', exclusions))
        self.assertIsNone(check.documented_omission('scripts/oneoff.py.extra', exclusions))
        self.assertIsNone(check.documented_omission('scripts/required.py', exclusions))

    def test_no_exclusion_policy_does_not_explain_absence(self):
        self.write([self.row])
        self.assertIsNone(check.documented_omission('scripts/migrations/repair.py', check.manifest_exclusions(self.manifest)))

    def test_malformed_or_traversing_exclusion_policy_is_rejected(self):
        for row in ({'path': '../outside/', 'reason': 'policy'}, {'path': 'scripts/missing.py', 'reason': ''}, {'path': 'scripts/./missing.py', 'reason': 'policy'}):
            self.manifest.write_text(json.dumps({'excluded': [row]}))
            with self.assertRaises(ValueError):
                check.manifest_exclusions(self.manifest)

    def test_source_mode_omissions_preserve_missing_execution_failures(self):
        graph = {'stages': [{'id': 'selected', 'wgs': ['RAN1'], 'kind': 'gate', 'run': 'module.py'}],
                 'excluded': [{'wgs': ['RAN1'], 'at': {}, 'run': 'repair.py', 'why': 'one-off repair'}]}
        verify = check.manifest_files
        def run(selected, excluded):
            self.manifest.write_text(json.dumps({'files': [self.row], 'excluded': excluded}))
            step = check.sg.Step('selected', 'RAN1', 'gate', selected, [], None)
            output = io.StringIO()
            with mock.patch.object(check, 'ROOT', self.root), \
                 mock.patch.object(check.sg, 'load', return_value=graph), \
                 mock.patch.object(check.sg, 'expand', return_value=[step]), \
                 mock.patch.object(check.sg, 'load_scope', return_value=None), \
                 mock.patch.object(check.sg, 'resolve_at', return_value=self.root / 'scripts/migrations'), \
                 mock.patch.object(check.sg, 'excluded_paths', return_value={}), \
                 mock.patch.object(check, 'manifest_files', side_effect=lambda p: verify(p, self.root)), \
                 mock.patch.object(check, 'entry_scripts', return_value={self.file}), \
                 mock.patch.object(check, 'closure', return_value=(set(), set())), \
                 mock.patch.object(check, 'pinned_dists', return_value=set()), \
                 mock.patch.object(check, 'third_party_imports', return_value={}), \
                 mock.patch.object(check, 'check_args', return_value=[]), \
                 mock.patch('sys.argv', ['check_stage_graph.py', '--source-manifest', str(self.manifest)]), \
                 redirect_stdout(output):
                result = check.main()
            return result, output.getvalue()
        policy = [{'path': 'scripts/migrations/', 'reason': 'excluded_directory'}]
        result, output = run(self.file, policy)
        self.assertEqual(result, 0)
        self.assertIn('사유를 기록한 excluded 파일 생략 1건', output)
        self.assertIn('one-off repair', output)
        result, output = run(self.file, [])
        self.assertEqual(result, 1)
        self.assertIn('[7 빠짐없음]', output)
        result, output = run(self.root / 'scripts/migrations/selected.py', policy)
        self.assertEqual(result, 1)
        self.assertIn('[2 실재]', output)


if __name__ == '__main__':
    unittest.main()
