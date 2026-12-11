#!/usr/bin/env python3
"""test_ts_update_references.py — 새 Release의 실제 참조와 최초 P1 보존을 검사한다.

Spec: Phase-11 TS-1의 추가 참조·실패 복원 계약.
Ontology: native Release·검증된 기존 Spec 허브·실제 SHACL hybrid 제약.
Cycle: 합성 재파싱 → native 참조 생성 → 실제 SHACL → 적재 호출 대조.
배경: 회의 목록에 없는 Release도 검증된 입력과 동일한 그래프 신원을 갖는다.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-11/test_ts_update_references.py
LLM·DB·모델·네트워크 호출: 없음. 작은 임시 파일과 적재 기록만 사용한다.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path[:0] = [str(ROOT / 'scripts/tsg/RAN/formal/common'),
               str(ROOT / 'scripts/common'), str(ROOT / 'scripts/common/bootstrap')]
import ts_update_references as references
import phase1_count_contract as counts
import validate_formal_shacl as gate
from common import credentials
from rdflib import Graph


class TsUpdateReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shapes = Graph().parse(ROOT / 'ontology/schema/tdoc-ontology-shapes.ttl')

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='spectra-ts-reference-fixture-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.events = []
        self.queries = []
        for owner, name in ((socket.socket, 'connect'), (socket, 'create_connection')):
            guard = patch.object(owner, name, side_effect=AssertionError('network forbidden'))
            guard.start()
            self.addCleanup(guard.stop)
        credentials_guard = patch.object(credentials, 'neo4j_auth', return_value=('fixture', 'fixture'))
        credentials_guard.start()
        self.addCleanup(credentials_guard.stop)
        native = references.native_module

        @contextmanager
        def recording_native(path, name):
            with native(path, name) as module:
                if name == '_ts_update_reference_loader':
                    def query(driver, statement, *args, **kwargs):
                        self.events.append('native_reference_load')
                        self.queries.append(statement)
                        if getattr(self, 'loader_error', False):
                            raise RuntimeError('synthetic reference load failure')
                        return [], 0
                    with patch.object(module, 'run_query', side_effect=query):
                        yield module
                else:
                    yield module
        loader_guard = patch.object(references, 'native_module', side_effect=recording_native)
        loader_guard.start()
        self.addCleanup(loader_guard.stop)

    def fixture(self, wg='RAN1'):
        self.wg = wg
        self.phase1 = references.location(self.root, wg).parent
        self.phase1.mkdir(parents=True)
        for name in ('meetings', 'companies', 'contacts', 'work_items', 'agenda_items',
                     'working_groups', 'tdocs'):
            (self.phase1 / (name + '.jsonld')).write_text(json.dumps({'@graph': []}))
        (self.phase1 / 'specs.jsonld').write_text(json.dumps(gate.canonical_document({'@graph': [
            {'@id': 'tdoc:spec/38_211', '@type': 'tdoc:Spec', 'tdoc:specNumber': '38.211',
             'tdoc:specTitle': 'Actual existing fixture title'}]}), ensure_ascii=False, indent=1))
        (self.phase1 / 'releases.jsonld').write_text(json.dumps(gate.canonical_document({'@graph': [
            {'@id': 'tdoc:release/Rel_18', '@type': 'tdoc:Release', 'tdoc:releaseName': 'Rel-18'}]}),
            ensure_ascii=False, indent=1))
        self.parsed = self.root / 'ontology/output/tsg/RAN/formal/parsed_ts' / wg
        self.parsed.mkdir(parents=True)
        self.initial_contract = self.root / 'logs/common/bootstrap/formal-p1-contracts' / wg / 'expected-counts.json'
        self.initial_contract.parent.mkdir(parents=True)
        self.initial_contract.write_bytes(b'{"initial_sealed_contract":"fixture"}\n')
        self.config = SimpleNamespace(wg_name=wg, parsed_dir=lambda kind: self.parsed,
            phase_script=lambda phase, folder, name: ROOT / 'scripts/tsg/RAN/formal' / wg
                / f'phase-{phase}' / folder / name)
        self.add_release('Rel-18')
        self.add_release('Rel-19')
        self.baseline = {p: p.read_bytes() for p in self.phase1.glob('*.jsonld')}
        self.baseline[self.initial_contract] = self.initial_contract.read_bytes()
        return self.config

    def add_release(self, release):
        sid = '38.211-' + release + '-1'
        data = {'spec_number': '38.211', 'release': release,
                'specVersion': release.removeprefix('Rel-') + '.5.0',
                'stats': {'sections': 1, 'tables': 0, 'figures': 0},
                'sections': [{'sectionId': sid, 'sectionNumber': '1', 'sectionTitle': 'Scope',
                              'level': 1, 'isVoid': False, 'parentSectionId': None,
                              'childSectionIds': [], 'references': []}], 'tables': [], 'figures': []}
        (self.parsed / ('ts_38.211_' + release + '.json')).write_text(json.dumps(data))
        if self.wg not in ('RAN4', 'RAN5'):
            with references.native_module(self.config.phase_script(3, 'ts-parser', 'generate_ts_jsonld.py'),
                                          '_fixture_actual_ts_generator') as generator:
                parsed = [json.loads(path.read_text()) for path in sorted(self.parsed.glob('ts_*_Rel-*.json'))]
                document = gate.canonical_document(generator.generate_spec_extensions(parsed), wg=self.wg)
            output = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-3' / self.wg / 'release-aware'
            output.mkdir(parents=True, exist_ok=True)
            (output / 'spec_extensions.jsonld').write_text(json.dumps(document))

    def check(self, config, root):
        self.events.append('shacl')
        result = gate.validate_hub_contract(gate.hub_documents(root, config.wg_name), self.shapes)
        self.assertEqual(result['variants'], len(list(self.parsed.glob('ts_*_Rel-*.json'))))
        return True

    def run_update(self, validator=None):
        with redirect_stdout(io.StringIO()):
            return references.validate_and_load_references(self.config, self.root, object(), validator or self.check)

    def assert_baseline_unchanged(self):
        self.assertEqual({path: path.read_bytes() for path in self.baseline}, self.baseline)
        # Execute the original initial-ID and nine-file checkpoint checks, with
        # only the already-sealed contract reader supplied by the tiny fixture.
        identities = {name: [] for name in counts.CLASSES}
        identities['Release'] = ['tdoc:release/Rel_18']
        identities['Spec'] = ['tdoc:spec/38_211']
        sealed = {'expected_identity_sha256': {name: counts.digest(values) for name, values in identities.items()}}
        with patch.dict(os.environ, {counts.ENV: '1'}), \
                patch.object(counts, 'validated_contract', return_value=sealed):
            before = counts.jsonld_checkpoint(self.root, self.phase1)
            counts.verify_jsonld_identities(self.root, self.wg, self.phase1)
            counts.verify_jsonld_checkpoint(self.root, self.phase1, before)

    def test_all_five_wgs_generate_real_release_and_keep_initial_contract(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                self.fixture(wg)
                with self.assertRaisesRegex(ValueError, 'SHACL hub contract'):
                    self.check(self.config, self.root)
                self.events.clear()
                before_path = sys.path[:]
                before_modules = {name: sys.modules.get(name) for name in ('meeting_id', 'tdoc_list_binding')}
                self.assertTrue(self.run_update())
                self.assertEqual(sys.path, before_path)
                self.assertEqual({name: sys.modules.get(name) for name in before_modules}, before_modules)
                self.assertEqual(self.events, ['shacl', 'native_reference_load', 'native_reference_load'])
                docs = references.reference_documents(self.root, wg)
                self.assertEqual(set(references.identities(docs[1], 'Release')), {'Rel-18', 'Rel-19'})
                self.assertIn('/' + wg + '/ts-update-references/releases.jsonld', self.queries[-2])
                self.assertIn('/' + wg + '/ts-update-references/specs.jsonld', self.queries[-1])
                self.assert_baseline_unchanged()

    def test_retries_are_stable_and_another_actual_release_is_append_only(self):
        self.fixture()
        self.assertTrue(self.run_update())
        directory = references.location(self.root, self.wg)
        previous = {p.name: p.read_bytes() for p in directory.iterdir()}
        self.assertTrue(self.run_update())
        self.assertEqual(previous, {p.name: p.read_bytes() for p in directory.iterdir()})
        self.add_release('Rel-20')
        self.assertTrue(self.run_update())
        docs = references.reference_documents(self.root, self.wg)
        self.assertEqual(set(references.identities(docs[1], 'Release')), {'Rel-18', 'Rel-19', 'Rel-20'})
        self.assert_baseline_unchanged()

    def test_checkpoint_binds_actual_reference_outputs_and_native_summary(self):
        self.fixture()
        summary = self.parsed / 'parse_summary_release.json'
        summary.write_text('{"native_summary":"fixture"}')
        checkpoint = self.run_update()
        self.assertIsInstance(checkpoint, dict)
        self.assertEqual(checkpoint, references.reference_checkpoint(self.root, self.wg))
        path = self.root / checkpoint['manifest']
        self.assertEqual(checkpoint['sha256'], references.digest(path.read_bytes()))
        self.assertEqual(checkpoint['source_files'][summary.relative_to(self.root).as_posix()],
                         references.digest(summary.read_bytes()))
        summary.write_text('{"native_summary":"changed"}')
        with self.assertRaisesRegex(ValueError, 'SHA'):
            references.reference_checkpoint(self.root, self.wg)
        self.assert_baseline_unchanged()

    def test_shacl_error_failure_and_interruption_restore_previous_or_absent_bundle(self):
        self.fixture()
        directory = references.location(self.root, self.wg)
        for seeded in (False, True):
            if seeded:
                self.assertTrue(self.run_update())
            before = {p.name: p.read_bytes() for p in directory.iterdir()} if directory.exists() else None
            for failure in (False, RuntimeError('synthetic SHACL failure'), KeyboardInterrupt('interruption')):
                def reject(config, root):
                    self.check(config, root)
                    if isinstance(failure, BaseException):
                        raise failure
                    return False
                self.events.clear()
                if isinstance(failure, KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        self.run_update(reject)
                else:
                    self.assertFalse(self.run_update(reject))
                after = {p.name: p.read_bytes() for p in directory.iterdir()} if directory.exists() else None
                self.assertEqual(after, before)
                self.assertNotIn('native_reference_load', self.events)
                self.assert_baseline_unchanged()

    def test_native_loader_failure_restores_bundle_and_never_claims_success(self):
        self.fixture()
        self.loader_error = True
        self.assertFalse(self.run_update())
        self.assertFalse(references.location(self.root, self.wg).exists())
        self.assert_baseline_unchanged()

    def test_unknown_hub_and_conflicting_release_are_rejected_before_native_load(self):
        self.fixture()
        original = (self.phase1 / 'specs.jsonld').read_bytes()
        (self.phase1 / 'specs.jsonld').write_text(json.dumps({'@graph': []}))
        self.assertFalse(self.run_update())
        self.assertFalse(self.events)
        (self.phase1 / 'specs.jsonld').write_bytes(original)
        target = self.phase1 / 'releases.jsonld'
        document = json.loads(target.read_text())
        document['@graph'][0]['tdoc:releaseName'] = 'Rel-19'
        target.write_text(json.dumps(document))
        edited = target.read_bytes()
        self.assertFalse(self.run_update())
        self.assertEqual(target.read_bytes(), edited)
        self.assertFalse(self.events)
        self.assertFalse(references.location(self.root, self.wg).exists())

    def test_overlay_sha_and_source_sha_tamper_are_rejected(self):
        self.fixture()
        self.assertTrue(self.run_update())
        directory = references.location(self.root, self.wg)
        path = directory / 'releases.jsonld'
        original = path.read_bytes()
        path.write_bytes(original + b' ')
        self.events.clear()
        with self.assertRaisesRegex(ValueError, 'SHA'):
            references.reference_documents(self.root, self.wg)
        self.assertFalse(self.run_update())
        self.assertEqual(path.read_bytes(), original + b' ')
        self.assertFalse(self.events)
        path.write_bytes(original)
        parsed = self.parsed / 'ts_38.211_Rel-19.json'
        parsed.write_bytes(parsed.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'SHA'):
            references.reference_documents(self.root, self.wg)
        # A real retry refreshes source SHA only after rerunning the full gate.
        self.assertTrue(self.run_update())
        self.assert_baseline_unchanged()

    def test_input_change_during_gate_preserves_user_file_and_restores_overlay(self):
        self.fixture()
        parsed = self.parsed / 'ts_38.211_Rel-19.json'
        before = parsed.read_bytes()
        def changing(config, root):
            self.check(config, root)
            parsed.write_bytes(before + b' ')
            return True
        self.assertFalse(self.run_update(changing))
        self.assertEqual(parsed.read_bytes(), before + b' ')
        self.assertFalse(references.location(self.root, self.wg).exists())
        self.assertNotIn('native_reference_load', self.events)
        self.assert_baseline_unchanged()

    def assert_alias_refused_before_generation(self, inspection_root):
        def inventory():
            result = {}
            for path in inspection_root.rglob('*'):
                name = path.relative_to(inspection_root).as_posix()
                if path.is_symlink():
                    result[name] = ('symlink', os.readlink(path))
                elif path.is_file():
                    result[name] = ('file', path.read_bytes())
                elif path.is_dir():
                    result[name] = ('directory', None)
            return result

        before = inventory()
        self.events.clear()
        self.queries.clear()
        with patch.object(references, 'native_module') as native, \
                patch.object(references, 'publish_text_set') as publish:
            self.assertFalse(self.run_update())
            native.assert_not_called()
            publish.assert_not_called()
            for reader in (references.source_snapshot, references.reference_documents,
                           references.reference_checkpoint):
                with self.subTest(reader=reader.__name__), self.assertRaisesRegex(ValueError, '심볼릭 링크'):
                    reader(self.root, self.wg)
        self.assertEqual(self.events, [])
        self.assertEqual(self.queries, [])
        self.assertEqual(inventory(), before)

    def test_phase1_wg_ancestor_alias_is_refused_before_generation_or_database(self):
        self.fixture('RAN2')
        self.assertTrue(self.run_update())
        target = self.phase1.with_name('RAN1')
        self.phase1.rename(target)
        self.phase1.symlink_to(target, target_is_directory=True)
        self.assert_alias_refused_before_generation(self.root)

    def test_parsed_wg_ancestor_alias_is_refused_before_generation_or_database(self):
        self.fixture('RAN2')
        self.assertTrue(self.run_update())
        target = self.parsed.with_name('RAN1')
        self.parsed.rename(target)
        self.parsed.symlink_to(target, target_is_directory=True)
        self.assert_alias_refused_before_generation(self.root)

    def test_reference_output_alias_is_refused_before_generation_or_database(self):
        self.fixture('RAN2')
        self.assertTrue(self.run_update())
        directory = references.location(self.root, self.wg)
        target = references.location(self.root, 'RAN1')
        target.parent.mkdir(parents=True)
        directory.rename(target)
        directory.symlink_to(target, target_is_directory=True)
        self.assert_alias_refused_before_generation(self.root)

    def test_source_root_alias_is_refused_before_generation_or_database(self):
        self.fixture('RAN2')
        self.assertTrue(self.run_update())
        inspection_root = self.root
        alias = self.root / 'root-alias'
        alias.symlink_to(self.root, target_is_directory=True)
        self.root = alias
        self.assert_alias_refused_before_generation(inspection_root)

    def test_atomic_publication_interruption_restores_previous_bundle(self):
        self.fixture()
        self.assertTrue(self.run_update())
        directory = references.location(self.root, self.wg)
        before = {p.name: p.read_bytes() for p in directory.iterdir()}
        original_replace = os.replace
        def interrupt(source, destination):
            original_replace(source, destination)
            if Path(source).parent.name == 'new' and Path(destination).name == 'releases.jsonld':
                raise KeyboardInterrupt('synthetic publication interruption')
        self.events.clear()
        with patch.object(os, 'replace', side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            self.run_update()
        self.assertEqual({p.name: p.read_bytes() for p in directory.iterdir()}, before)
        self.assertFalse(self.events)
        self.assert_baseline_unchanged()

    def test_all_actual_task_gates_receive_the_live_driver_before_scope_delete(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            path = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-11/tasks/ts_kg.py'
            function = next(node for node in ast.parse(path.read_text()).body
                            if isinstance(node, ast.FunctionDef) and node.name == 'run_ts_kg')
            gate_call = next(node for node in ast.walk(function) if isinstance(node, ast.Call)
                             and isinstance(node.func, ast.Name)
                             and node.func.id in ('validate_ts_inputs', 'validate_direct_ts_inputs'))
            deletion = next(node for node in ast.walk(function) if isinstance(node, ast.Call)
                            and isinstance(node.func, ast.Name) and node.func.id == 'snapshot_ts_scope')
            self.assertEqual([ast.unparse(arg) for arg in gate_call.args], ['config', 'PROJECT_ROOT', 'driver'])
            self.assertLess(gate_call.lineno, deletion.lineno)


if __name__ == '__main__':
    unittest.main()
