#!/usr/bin/env python3
"""회의 범위 사전검사의 반례를 실제 authored CQ와 임시 seed로 검사한다.

Spec: docs/common/process/internal_install_guide.md 범위 고르기.
Ontology: 원래 CQ·guard·Meeting/AgendaItem 회의 조건의 의미 보존.
Cycle: 다운로드·DB 접근 전 실행 범위 검증.
배경: 좁은 범위는 부분 가공에 쓰며 포함한 CQ의 필수 회의는 보존한다.
사용: python3 -B -m unittest discover -s scripts/common/bootstrap -p test_cq_scope_preflight.py -v
LLM 호출: 0건. 네트워크·DB·모델 호출 없음.
"""
from contextlib import ExitStack, redirect_stdout
from dataclasses import replace
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import cq_scope_preflight as preflight
import bounded_scope as bs
import materialize_formal_cq as cq
import run_bootstrap as runner
import stage_graph as sg
from bootstrap_runtime import Refused


class CQScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        original_root = sg.PROJECT_ROOT
        self.graph = sg.load()
        original_steps = sg.expand(self.graph)
        self.steps = [replace(step,
            script=self.root / step.script.relative_to(original_root) if step.script else None,
            seeds=[self.root / path.relative_to(original_root) for path in step.seeds])
            for step in original_steps]
        paths = [cq.INDEX, preflight.GUARD]
        paths.extend(path.relative_to(original_root) for path in (original_root / cq.SEEDS).rglob('*.json'))
        paths.extend(step.script.relative_to(original_root) for step in original_steps
                     if step.kind == 'gate' and step.script and '/formal/' in step.script.as_posix()
                     and step.script.parent.name == 'validation' and '_validate' in step.script.stem)
        for step in original_steps:
            for spec in step.seed_specs:
                if sg.is_meeting_list(spec):
                    paths.append(sg.seed_store(spec, step.wg).relative_to(original_root))
        for relative in set(paths):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original_root / relative, target)
        stack = ExitStack()
        self.addCleanup(stack.close)
        for item in (patch.object(sg, 'PROJECT_ROOT', self.root),
                     patch.object(sg, 'SEED_STORE', self.root / 'scripts/common/bootstrap/seeds'),
                     patch.object(runner, 'PROJECT_ROOT', self.root)):
            stack.enter_context(item)

    def scope(self, requested):
        scope = {'wgs': list(requested), 'requested': requested, 'meetings': {}, 'written': {}}
        for wg, bounds in requested.items():
            for step in self.steps:
                if step.wg != wg:
                    continue
                for target, spec in zip(step.seeds, step.seed_specs):
                    if not sg.is_meeting_list(spec):
                        continue
                    names = sg.meeting_names(sg.seed_store(spec, wg).read_text(), wg)
                    selected = [name for name in names if (number := sg.meeting_number(name)) is not None
                                and (bounds is None or ((bounds[0] is None or number >= bounds[0])
                                                       and (bounds[1] is None or number <= bounds[1])))]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text('\n'.join(selected) + '\n')
                    scope['meetings'][wg] = selected
                    scope['written'][target.relative_to(self.root).as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
        return scope

    def select(self, wgs, start=None, until=None):
        return runner.select(self.steps, wgs, start, until)

    def audit(self, scope, start=None, until=None):
        return preflight.audit(self.root, self.select(scope['wgs'], start, until), scope, self.steps)

    def snapshot(self):
        return {path.relative_to(self.root).as_posix(): path.read_bytes()
                for path in self.root.rglob('*') if path.is_file()}

    def test_bounded_tdoc_scope_checks_actual_promoted_folders_without_models_or_db(self):
        scope = self.scope({'RAN1': [121, 121]})
        scope.update({'full': False, 'company_min_tdocs': 10})
        scope.update(bs.selection_from_options(build_mode='bounded', data_kinds=['tdoc'],
            wgs=scope['wgs'], requested=scope['requested']))
        before = self.snapshot()
        report = preflight.audit(self.root, [], scope)
        self.assertEqual(report['validation_scope'], 'selected_meeting_TDocs')
        self.assertFalse(report['full_corpus_CQ_executed'])
        self.assertEqual(report['selected_meetings'], scope['meetings'])
        self.assertEqual(len(report['files']), 2)
        self.assertEqual(before, self.snapshot())
        source = sg.SEED_STORE / 'meeting_list_ran1.txt'
        source.write_text(source.read_text() + '\nTSGR1_121b\n')
        with self.assertRaisesRegex(Refused, '실제 선택과 고정 범위'):
            preflight.audit(self.root, [], scope)

    def test_bounded_tdoc_scope_rejects_modified_meeting_list_before_execution_context(self):
        scope = self.scope({'RAN1': [121, 121]})
        scope.update({'full': False, 'company_min_tdocs': 10})
        scope.update(bs.selection_from_options(build_mode='bounded', data_kinds=['tdoc'],
            wgs=scope['wgs'], requested=scope['requested']))
        target = self.root / next(iter(scope['written']))
        target.write_text('TSGR1_120\n')
        with patch.object(sg, 'load_scope', return_value=scope), \
                patch.object(runner, 'execution_context') as context:
            with self.assertRaisesRegex(Refused, '실제 회의 목록'):
                runner.execute([], {'steps': {}}, False)
        context.assert_not_called()

    def test_all_46_definitions_meeting_and_agenda_numbers_are_covered_without_writes(self):
        scope = self.scope({wg: None for wg in cq.WGS})
        before = self.snapshot()
        report = self.audit(scope)
        self.assertEqual(len(report['stages']), 46)
        self.assertEqual({phase: sum(phase == number for _, number in preflight.consumers(self.root, self.steps))
                          for phase in range(1, 10)}, {**{phase: 5 for phase in range(1, 9)}, 9: 6})
        self.assertEqual(len(report['anchors']), 48)
        self.assertEqual(sum(row['prop'] == 'canonicalMeetingNumber' for row in report['anchors']), 31)
        self.assertEqual(report['missing'], [])
        preflight.require(report)
        self.assertEqual(before, self.snapshot())
        self.assertTrue(all(len(value) == 64 for value in report['files'].values()))

    def test_range_110_120_reports_all_original_meeting_properties(self):
        report = self.audit(self.scope({'RAN1': [110, 120]}))
        self.assertEqual([(r['phase'], r['question_id'], r['value']) for r in report['missing']],
                         [(1, 'CQ1-2', 'RAN1#121'), (1, 'CQ1-5', 'RAN1#121'),
                          (2, 'CQ1-2', 'RAN1#100'), (2, 'CQ1-3', 'RAN1#121'),
                          (4, 'CQ4-5', 'RAN1#121')])
        with self.assertRaisesRegex(Refused, 'CQ1-2'):
            preflight.require(report)

    def check_scope_cli(self, scope):
        with ExitStack() as stack:
            for item in (patch('sys.argv', ['run_bootstrap.py', '--check-scope']),
                         patch.object(sg, 'load', return_value=self.graph),
                         patch.object(sg, 'expand', return_value=self.steps),
                         patch.object(sg, 'load_scope', return_value=scope),
                         patch.object(runner, 'load_state', side_effect=AssertionError('state')),
                         patch.object(runner, 'execution_context', side_effect=AssertionError('model')),
                         patch.object(runner, 'resource_checkpoint', side_effect=AssertionError('DB')),
                         patch.object(runner, 'bootstrap_lock', side_effect=AssertionError('lock')),
                         redirect_stdout(io.StringIO())):
                stack.enter_context(item)
            return runner.main()

    def test_cli_check_scope_accepts_full_scope_without_model_db_state_or_writes(self):
        scope = self.scope({'RAN1': None})
        before = self.snapshot()
        self.assertEqual(self.check_scope_cli(scope), 0)
        self.assertEqual(before, self.snapshot())

    def test_cli_check_scope_rejects_missing_anchor_before_model_db_or_state(self):
        scope = self.scope({'RAN1': [110, 120]})
        before = self.snapshot()
        self.assertEqual(self.check_scope_cli(scope), 2)
        self.assertEqual(before, self.snapshot())

    def test_cli_check_scope_requires_prepared_scope(self):
        self.assertEqual(self.check_scope_cli(None), 2)

    def test_authored_absent_label_exception_preserves_original_guard_semantics(self):
        scope = self.scope({'RAN1': [110, 120]})
        relative = cq.SEEDS / 'RAN1/phase-1.json'
        path = self.root / relative
        value = json.loads(path.read_text())
        for question in value['questions']:
            if question['id'] == 'CQ1-2':
                question['absent_by_design'] = ['label:Meeting']
        path.write_text(json.dumps(value))
        index_path = self.root / cq.INDEX
        index = json.loads(index_path.read_text())
        entry = next(row for row in index['definitions'] if row['path'] == relative.as_posix())
        entry['sha256'] = cq.sha(path.read_bytes())
        entry['questions_sha256'] = cq.sha(cq.canonical(value['questions']))
        index_path.write_text(json.dumps(index))
        before = self.snapshot()
        report = self.audit(scope)
        self.assertEqual([(row['phase'], row['question_id']) for row in report['missing']],
                         [(1, 'CQ1-5'), (2, 'CQ1-2'), (2, 'CQ1-3'), (4, 'CQ4-5')])
        self.assertEqual(before, self.snapshot())

    def test_115_preserves_agenda_anchor_but_rejects_missing_full_cq_meetings(self):
        report = self.audit(self.scope({'RAN1': [115, 115]}))
        self.assertEqual(len(report['missing']), 13)
        self.assertFalse(any('AgendaItem' in row['labels'] for row in report['missing']))

    def test_agenda_item_meeting_anchor_is_not_omitted(self):
        report = self.audit(self.scope({'RAN1': [120, 121]}), 'p2.parse', 'p2.cq')
        self.assertEqual([(row['question_id'], row['value'], row['labels']) for row in report['missing']
                          if 'AgendaItem' in row['labels']],
                         [('CQ1-1', '115', ['AgendaItem'])])

    def test_canonical_only_gap_is_rejected_and_included_scope_passes_without_writes(self):
        scope = self.scope({'RAN4': [113, 113]})
        before = self.snapshot()
        report = self.audit(scope, 'p1.load', 'p1.cq')
        self.assertEqual([(row['question_id'], row['prop'], row['value']) for row in report['missing']],
                         [('CQ6-1', 'canonicalMeetingNumber', 'RAN4#117')])
        with self.assertRaisesRegex(Refused, r'Meeting\.canonicalMeetingNumber=RAN4#117'):
            preflight.require(report)
        self.assertEqual(before, self.snapshot())
        scope = self.scope({'RAN4': [113, 117]})
        before = self.snapshot()
        report = self.audit(scope, 'p1.load', 'p1.cq')
        self.assertEqual(report['missing'], [])
        preflight.require(report)
        self.assertEqual(before, self.snapshot())

    def test_canonical_bis_checks_numeric_scope_without_asserting_exact_node_identity(self):
        scope = self.scope({'RAN3': [121, 121]})
        report = self.audit(scope, 'p1.load', 'p1.cq')
        self.assertEqual([(row['prop'], row['value'], row['number']) for row in report['anchors']],
                         [('canonicalMeetingNumber', 'RAN3#121bis', 121)])
        self.assertEqual(report['missing'], [])
        scope = self.scope({'RAN3': [120, 120]})
        report = self.audit(scope, 'p1.load', 'p1.cq')
        self.assertEqual([row['value'] for row in report['missing']], ['RAN3#121bis'])

    def test_canonical_property_on_agenda_item_does_not_gain_meeting_semantics(self):
        scope = self.scope({'RAN1': None})
        before = self.snapshot()
        with patch.object(preflight.runpy, 'run_path', return_value={
                'extract_anchors': lambda query: [{'labels': ['AgendaItem'],
                    'prop': 'canonicalMeetingNumber', 'value': 'not-a-meeting'}]}):
            report = self.audit(scope, 'p1.load', 'p1.cq')
        self.assertEqual(report['anchors'], [])
        self.assertEqual(report['missing'], [])
        self.assertEqual(before, self.snapshot())

    def test_electronic_meeting_uses_seed_number_without_claiming_exact_node_identity(self):
        scope = self.scope({'RAN2': [113, 113]})
        report = self.audit(scope, 'p4.load', 'p4.cq')
        self.assertEqual([row['value'] for row in report['anchors']], ['RAN2#113-e'])
        self.assertEqual(report['missing'], [])
        scope = self.scope({'RAN2': [115, 115]})
        self.assertEqual(self.audit(scope, 'p4.load', 'p4.cq')['missing'][0]['value'], 'RAN2#113-e')

    def test_until_before_cq_allows_115_partial_processing_and_from_limits_diagnostics(self):
        scope = self.scope({'RAN1': [115, 115]})
        report = self.audit(scope, until='p1.load')
        self.assertEqual(report['stages'], [])
        preflight.require(report)
        report = self.audit(scope, 'p2.parse', 'p2.cq')
        self.assertEqual([(row['question_id'], row['value']) for row in report['missing']],
                         [('CQ1-2', 'RAN1#100'), ('CQ1-3', 'RAN1#121')])
        report = self.audit(scope, 'p4.load', 'p4.cq_ran1')
        self.assertEqual(len(report['missing']), 1)
        self.assertEqual(report['missing'][0]['phase'], 4)

    def test_prepared_seed_tamper_and_scope_list_tamper_are_rejected(self):
        scope = self.scope({'RAN1': None})
        target = self.root / next(iter(scope['written']))
        target.write_text('TSGR1_120\n')
        with self.assertRaisesRegex(Refused, 'SHA'):
            self.audit(scope)
        scope = self.scope({'RAN1': None})
        scope['meetings']['RAN1'].pop()
        with self.assertRaisesRegex(Refused, '목록이 다르다'):
            self.audit(scope)

    def test_exact_folder_conditions_are_replayed_before_cq_scope_checks(self):
        scope = self.scope({'RAN1': None})
        original = scope['meetings']['RAN1']
        chosen = [name for name in original if sg.meeting_number(name) in (100, 115, 120, 121)]
        scope['meeting_filters'] = {'RAN1': {'include': chosen}}
        target = self.root / next(iter(scope['written']))
        target.write_text('\n'.join(chosen) + '\n')
        scope['written'][target.relative_to(self.root).as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
        scope['meetings']['RAN1'] = chosen
        before = self.snapshot()
        report = self.audit(scope)
        self.assertEqual(report['missing'], [])
        self.assertEqual(before, self.snapshot())
        scope['meeting_filters']['RAN1']['include'].pop()
        with self.assertRaisesRegex(Refused, '목록이 다르다'):
            self.audit(scope)

    def test_folder_exclusion_cannot_hide_a_required_cq_meeting(self):
        scope = self.scope({'RAN1': None})
        excluded = [name for name in scope['meetings']['RAN1'] if sg.meeting_number(name) == 121]
        selected = [name for name in scope['meetings']['RAN1'] if name not in excluded]
        scope['meeting_filters'] = {'RAN1': {'exclude': excluded}}
        scope['meetings']['RAN1'] = selected
        target = self.root / next(iter(scope['written']))
        target.write_text('\n'.join(selected) + '\n')
        scope['written'][target.relative_to(self.root).as_posix()] = hashlib.sha256(target.read_bytes()).hexdigest()
        with self.assertRaisesRegex(Refused, '121'):
            preflight.require(self.audit(scope))

    def test_seed_source_and_authored_cq_changes_are_not_silently_accepted(self):
        scope = self.scope({'RAN1': None})
        source = sg.SEED_STORE / 'meeting_list_ran1.txt'
        source.write_text(source.read_text().replace('TSGR1_121', 'TSGR1_999'))
        with self.assertRaisesRegex(Refused, '목록이 다르다'):
            self.audit(scope)
        question = self.root / cq.SEEDS / 'RAN1/phase-1.json'
        question.write_bytes(question.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'SHA'):
            self.audit(scope)

    def test_execute_refuses_before_context_model_db_stage_or_state_write(self):
        scope = self.scope({'RAN1': [110, 120]})
        before = self.snapshot()
        with patch.object(sg, 'load_scope', return_value=scope), \
             patch.object(sg, 'expand', return_value=self.steps), \
             patch.object(runner, 'execution_context') as context, \
             patch.object(runner, 'resource_checkpoint') as resources, \
             patch.object(runner, 'run_step') as run, \
             patch.object(runner, 'save_state') as save:
            with self.assertRaisesRegex(Refused, 'CQ4-5'):
                runner.execute(self.select(['RAN1']), {'steps': {}}, False)
        for mock in (context, resources, run, save):
            mock.assert_not_called()
        self.assertEqual(before, self.snapshot())

    def test_plan_displays_missing_questions_and_does_not_change_actual_bytes(self):
        scope = self.scope({'RAN1': [110, 120]})
        before = self.snapshot()
        output = io.StringIO()
        with patch.object(sg, 'load_scope', return_value=scope), \
             patch.object(sg, 'expand', return_value=self.steps), \
             patch.object(runner, 'env_missing', return_value=[]), redirect_stdout(output):
            runner.plan(self.select(['RAN1']), {'steps': {}}, self.graph)
        self.assertIn('CQ1-2', output.getvalue())
        self.assertIn('CQ4-5', output.getvalue())
        self.assertEqual(before, self.snapshot())


if __name__ == '__main__':
    unittest.main()
