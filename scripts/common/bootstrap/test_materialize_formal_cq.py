#!/usr/bin/env python3
"""test_materialize_formal_cq.py — authored CQ의 의미 보존과 fresh 입력 준비를 검사한다.

Spec: scripts/common/bootstrap/seeds/formal-cq/README.md.
Ontology: 기존 CQ 정의·판정 조건 보존.
Cycle: 내부 설치 입력 계약.
배경: 호스트 로그가 없는 후보에서 검증기 입력이 재현되어야 한다.
사용: python -m unittest discover -s scripts/common/bootstrap -p test_materialize_formal_cq.py
LLM 호출: 0건. 네트워크·서비스·DB 접근 없음.
"""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import materialize_formal_cq as cq
import stage_graph as sg


class FormalCQTests(unittest.TestCase):
    def test_provenance_receipt_hashes_the_same_bytes_as_catalog_validation(self):
        index_path = self.root / cq.INDEX
        original_read = Path.read_bytes
        reads = []
        def read(path):
            raw = original_read(path)
            if path == index_path:
                reads.append(raw)
            return raw
        with patch.object(Path, 'read_bytes', new=read):
            receipt = cq.materialize(self.root, 'RAN5')
        self.assertEqual(len(reads), 1)
        self.assertEqual(receipt['provenance_sha256'], cq.sha(reads[0]))

    def test_later_concurrent_edit_is_preserved_and_has_no_success_receipt(self):
        target = self.root / 'logs/tsg/RAN/formal/RAN5/phase-9/cq_test_dataset.json'
        original_write = cq.atomic_bytes
        def write(path, raw):
            original_write(path, raw)
            if path.name == 'cq_test_dataset.json' and '/phase-1/' in str(path):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b'concurrent user definition')
        with patch.object(cq, 'atomic_bytes', side_effect=write):
            with self.assertRaisesRegex(ValueError, '준비 중 CQ 입력이 변경'):
                cq.materialize(self.root, 'RAN5')
        self.assertEqual(target.read_bytes(), b'concurrent user definition')
        self.assertFalse((self.root / 'logs/common/bootstrap/inputs/formal-cq-RAN5.json').exists())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(cq.ROOT / cq.SEEDS, self.root / cq.SEEDS)
        self.scope = self.root / 'logs/common/bootstrap/scope.json'
        self.scope.parent.mkdir(parents=True)
        self.scope.write_text(json.dumps({'wgs': ['RAN1', 'RAN5', 'TSG_RAN']}))

    def write_index(self, index):
        (self.root / cq.INDEX).write_text(json.dumps(index, ensure_ascii=False))

    def test_all_46_authored_definitions_and_1029_question_contracts_validate(self):
        index, loaded = cq.catalog(self.root)
        self.assertEqual(len(loaded), 46)
        self.assertEqual(sum(e['question_count'] for e, _ in loaded.values()), 1029)
        self.assertEqual(index['audit']['question_results_removed'], 0)
        for entry, raw in loaded.values():
            value = json.loads(raw)
            self.assertFalse(cq.MEASURED_FIELDS & value.get('metadata', {}).keys())
            self.assertEqual(cq.sha(cq.canonical(value[entry['question_field']])), entry['questions_sha256'])

    def test_document_answer_summaries_are_excluded_without_changing_retrieval_contracts(self):
        # Hashes were recorded from the reviewed definitions with only the unused
        # document-derived answer field removed; no source text is kept here.
        expected = {
            'RAN1': (13, '624aa0a64f28f371dc6ed1f272f332411e66edcd656d0776898272b23032872b'),
            'RAN3': (6, '909708e2a5d63e29d7dd44229cc0243f32f2eed6922f618240556d551e1c34f5'),
            'RAN4': (6, 'a78197f5f9f16b850499cd987424cbebc6cc87f0a5b74886cc7fcdfd7bfb63e3'),
        }
        self.scope.write_text(json.dumps({'wgs': list(expected)}))
        _, loaded = cq.catalog(self.root)
        for wg, (count, contract_sha) in expected.items():
            with self.subTest(wg=wg):
                relative = (cq.SEEDS / wg / 'phase-6.json').as_posix()
                entry, raw = loaded[relative]
                questions = json.loads(raw)['questions']
                self.assertEqual(len(questions), count)
                self.assertTrue(all('ground_truth' not in question for question in questions))
                self.assertEqual(cq.sha(cq.canonical(questions)), contract_sha)
                revision = entry['definition_revisions'][-1]
                self.assertEqual(revision['classification'], 'document_derived_answer_summary_exclusion')
                self.assertFalse(revision['expected_and_threshold_fields_modified'])
                changes = revision['changes']
                self.assertEqual({row['path'] for row in changes},
                                 {f'questions[{i}].ground_truth' for i in range(count)})
                self.assertTrue(all(set(row) == {'question_id', 'path', 'sha256', 'reason'}
                                    for row in changes))
                self.assertTrue(all(len(row['sha256']) == 64 and
                                    set(row['sha256']) <= set('0123456789abcdef') for row in changes))
                receipt = cq.materialize(self.root, wg)
                output = next(row for row in receipt['files'] if '/phase-6/' in row['path'])
                self.assertEqual((self.root / output['path']).read_bytes(), raw)
        generic = json.loads(loaded[(cq.SEEDS / 'RAN1/phase-7.json').as_posix()][1])
        self.assertEqual(sum('ground_truth' in row for row in generic['questions']), 5)

    def test_question_wording_matches_existing_limits_and_target_approval(self):
        _, loaded = cq.catalog(self.root)
        def question(phase, identifier):
            value = json.loads(loaded[(cq.SEEDS / f'RAN1/phase-{phase}.json').as_posix()][1])
            return next(row for row in value['questions'] if row['id'] == identifier)
        agenda = question(1, 'CQ1-9')
        self.assertIn('앞 10개', agenda['question'])
        self.assertIn('LIMIT 10', agenda['cypher'])
        sections = question(4, 'CQ4-3')
        self.assertIn('최대 15건', sections['question'])
        self.assertIn('LIMIT 15', sections['cypher'])
        resolution = question(3, 'CQ045')
        self.assertIn('수정 대상', resolution['question'])
        self.assertNotIn('반영되었', resolution['question'])
        self.assertIn("dispositionCode: 'agreed'", resolution['cypher'])
        self.assertIn("evidenceStatus: 'source_verified'", resolution['cypher'])

    def test_fresh_only_selected_wg_and_repeat_have_same_bytes_and_hashes(self):
        receipt = cq.materialize(self.root, 'RAN5')
        self.assertEqual(len(receipt['files']), 9)
        self.assertEqual(receipt['status'], 'definitions_ready')
        self.assertFalse(receipt['validation_results_included'])
        first = {e['path']: (self.root / e['path']).read_bytes() for e in receipt['files']}
        for row in receipt['files']:
            self.assertEqual(cq.sha(first[row['path']]), row['sha256'])
        self.assertEqual(cq.materialize(self.root, 'RAN5'), receipt)
        self.assertEqual(first, {p: (self.root / p).read_bytes() for p in first})
        self.assertFalse((self.root / 'logs/tsg/RAN/formal/RAN1').exists())
        self.assertFalse((self.root / 'logs/tsg/RAN/formal/TSG_RAN').exists())

    def test_tsgran_has_phase9_only(self):
        receipt = cq.materialize(self.root, 'TSG_RAN')
        self.assertEqual(len(receipt['files']), 1)
        self.assertIn('/phase-9/', receipt['files'][0]['path'])

    def test_ran1_phase4_delegates_to_original_equivalent_producer(self):
        receipt = cq.materialize(self.root, 'RAN1')
        self.assertEqual(len(receipt['files']), 8)
        delegated = receipt['delegated_to_existing_producer']
        self.assertEqual(len(delegated), 1)
        self.assertFalse((self.root / delegated[0]['path']).exists())
        path = cq.ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-4/validation/01_create_cq_dataset.py'
        spec = importlib.util.spec_from_file_location('original_ran1_p4_cq', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(cq.sha(cq.canonical(module.build_dataset()['questions'])), delegated[0]['questions_sha256'])

    def test_outside_scope_is_rejected_before_any_definition_write(self):
        with self.assertRaisesRegex(ValueError, '선택 범위 밖'):
            cq.materialize(self.root, 'RAN2')
        self.assertFalse((self.root / 'logs/tsg').exists())

    def test_unmanaged_existing_file_is_preserved_and_preflight_is_all_or_nothing(self):
        path = self.root / 'logs/tsg/RAN/formal/RAN5/phase-9/cq_test_dataset.json'
        path.parent.mkdir(parents=True)
        path.write_text('{"user_definition":true}')
        with self.assertRaisesRegex(ValueError, '관리되지 않은'):
            cq.materialize(self.root, 'RAN5')
        self.assertEqual(path.read_text(), '{"user_definition":true}')
        self.assertFalse(path.parents[1].joinpath('phase-1/cq_test_dataset.json').exists())
        self.assertFalse((self.root / 'logs/common/bootstrap/inputs/formal-cq-RAN5.json').exists())

    def test_changed_managed_output_is_not_silently_overwritten(self):
        receipt = cq.materialize(self.root, 'RAN5')
        path = self.root / receipt['files'][0]['path']
        path.write_text('{"manual_change":true}')
        with self.assertRaisesRegex(ValueError, '관리되지 않은'):
            cq.materialize(self.root, 'RAN5')
        self.assertEqual(path.read_text(), '{"manual_change":true}')

    def test_missing_seed_fails_before_writes(self):
        (self.root / cq.SEEDS / 'RAN5/phase-7.json').unlink()
        with self.assertRaises(OSError):
            cq.materialize(self.root, 'RAN5')
        self.assertFalse((self.root / 'logs/tsg').exists())

    def test_question_mutation_cannot_pass_by_updating_only_file_hash(self):
        index = json.loads((self.root / cq.INDEX).read_text())
        entry = next(e for e in index['definitions'] if e['wg'] == 'RAN5' and e['phase'] == 1)
        path = self.root / entry['path']
        value = json.loads(path.read_text())
        value[entry['question_field']][0]['cypher'] = 'RETURN 1'
        path.write_text(json.dumps(value))
        entry['sha256'] = cq.sha(path.read_bytes())
        self.write_index(index)
        with self.assertRaisesRegex(ValueError, '질문·기대값 계약 불일치'):
            cq.materialize(self.root, 'RAN5')
        self.assertFalse((self.root / 'logs/tsg').exists())

    def test_host_measurement_metadata_and_top_level_results_rejected(self):
        for extra in ('stats', 'results'):
            with self.subTest(extra=extra):
                index = json.loads((self.root / cq.INDEX).read_text())
                entry = next(e for e in index['definitions'] if e['wg'] == 'RAN5' and e['phase'] == 1)
                path = self.root / entry['path']
                value = json.loads(path.read_text())
                value.setdefault('metadata', {}).pop('stats', None)
                value.pop('results', None)
                if extra == 'stats':
                    value['metadata']['stats'] = {'total_points': 123}
                else:
                    value['results'] = [{'passed': True}]
                path.write_text(json.dumps(value))
                entry['sha256'] = cq.sha(path.read_bytes())
                self.write_index(index)
                with self.assertRaises(ValueError):
                    cq.materialize(self.root, 'RAN5')
                self.assertFalse((self.root / 'logs/tsg').exists())

    def test_incomplete_or_duplicate_catalog_rejected(self):
        original = json.loads((self.root / cq.INDEX).read_text())
        for rows in (original['definitions'][:-1], original['definitions'] + [original['definitions'][0]]):
            self.write_index({**original, 'definitions': rows})
            with self.assertRaises(ValueError):
                cq.catalog(self.root)

    def test_arbitrary_delegation_cannot_leave_missing_inputs(self):
        index = json.loads((self.root / cq.INDEX).read_text())
        index['definitions'][0]['existing_producer'] = 'imaginary_producer'
        self.write_index(index)
        with self.assertRaisesRegex(ValueError, '생산자 위임 계약'):
            cq.materialize(self.root, 'RAN1')
        self.assertFalse((self.root / 'logs/tsg').exists())

    def test_symlink_target_rejected_before_writes(self):
        outside = self.root / 'other'
        outside.mkdir()
        link = self.root / 'logs/tsg'
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            cq.materialize(self.root, 'RAN5')
        self.assertEqual(list(outside.iterdir()), [])

    def test_preparation_precedes_every_formal_cq_consumer(self):
        steps = sg.expand(sg.load())
        positions = {s.key: i for i, s in enumerate(steps)}
        for step in steps:
            if not step.script or step.wg not in cq.WGS:
                continue
            path = step.script
            if path.is_file() and 'cq_test_dataset.json' in path.read_text(encoding='utf-8'):
                if '/formal/' in path.as_posix() and '/validation/' in path.as_posix():
                    self.assertLess(positions[f'p0.prepare.cq@{step.wg}'], positions[step.key], step.key)


if __name__ == '__main__':
    unittest.main()
