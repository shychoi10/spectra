#!/usr/bin/env python3
"""test_prepare_tr_mappings.py — TR 정형 입력의 원본 자료·행별 근거·독립 검토·소비 계약 검사.

Spec: docs/common/process/internal_deployment_readiness.md.
Ontology: 기존 TRImpact 4종 및 TR-WorkItem 관계.
Cycle: 새 원본 자료의 로컬 생산/인수 fixture.
배경: 과거 CSV/호스트 DB 없이 동일 소비 스키마와 허위 수용 거절을 검증한다.
사용: PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s scripts/common/bootstrap -p test_prepare_tr_mappings.py
LLM 호출: 없음. 승인 CLI는 mock, 원문은 임시 fixture.
"""
from __future__ import annotations

import copy
import csv
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from docx import Document
from openpyxl import Workbook
import prepare_inputs as prep
import prepare_tr_mappings as tr
from tr_impact_evidence import assess_impacts


class TRMappingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / '.git').mkdir()

    def fixture(self, wg='RAN1', kind='NewTS', section='', tracked_delete=False):
        mapping = self.root / 'data/inventory/RAN/wg_spec_mapping.json'
        mapping.parent.mkdir(parents=True, exist_ok=True)
        mapping.write_text(json.dumps({wg: {'TR': ['38.889'], 'TS': ['38.211']}}))
        source = prep.axis.tree_path('corpus', wg=wg, doc_type='TR', slot='source', root=self.root) / '38.889/38889-j00.docx'
        source.parent.mkdir(parents=True)
        doc = Document()
        doc.add_paragraph('3GPP TR 38.889 V19.0.0')
        doc.add_paragraph('Fixture report (Release 19)')
        quote = {
            'NewTS': 'The approved study TR 38.889 resulted in creation of new TS 38.211.',
            'NewSection': 'TR 38.889 resulted in addition of new clause 9.1 to TS 38.211.',
            'ExtendSection': 'The approved TR 38.889 results extended existing clause 9.1 of TS 38.211.',
            'NoChange': 'The final decision for TR 38.889 was to make no changes to any TS.',
        }[kind]
        paragraph = doc.add_paragraph(quote)
        if tracked_delete:
            from docx.oxml import OxmlElement
            deleted = OxmlElement('w:del')
            for run in list(paragraph._p):
                deleted.append(run)
            paragraph._p.append(deleted)
        doc.add_paragraph('The approved work item NR_FIXTURE is associated with TR 38.889.')
        doc.save(source)
        prep.prepare_tr(self.root, wg)
        if wg == 'RAN1':
            path = prep.axis.tree_path('ontology_instances', wg=wg, phase=1, root=self.root) / 'work_items.jsonld'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'@graph': [{'tdoc:workItemCode': 'NR_FIXTURE'}]}))
        value, directory = tr.pack(self.root, wg)
        evidence = {k: value['documents'][0][k] for k in ('source', 'source_sha256', 'document', 'document_sha256')}
        impact = {'id': 'i1', 'trNumber': '38.889', 'impactType': kind,
                  'impactsSpec': '' if kind == 'NoChange' else '38.211', 'impactsSection': section,
                  'impactDescription': quote, 'rationale': 'The fixture explicitly records the completed editing result.',
                  'evidence': [{**evidence, 'unit': 'p:2', 'quote': quote, 'role': 'editing_result'}]}
        if kind != 'NoChange':
            impact['scopeAssessment'] = {
                'scope': {'NewTS': 'new_specification', 'NewSection': 'new_section',
                          'ExtendSection': 'existing_section_change'}[kind],
                'explanation': 'The literal fixture decision specifies this completed editing operation.',
                'evidence': copy.deepcopy(impact['evidence']),
            }
        wi = {'id': 'w1', 'trNumber': '38.889', 'workItemCode': 'NR_FIXTURE',
              'rationale': 'Explicit approved work-item association.',
              'evidence': [{**evidence, 'unit': 'p:3', 'quote': 'The approved work item NR_FIXTURE is associated with TR 38.889.'}]}
        claims = {'schema': 1, 'pack_sha256': tr.sha(value), 'agent': 'fixture-author',
                  'impacts': [impact], 'workitems': [wi] if wg == 'RAN1' else [],
                  'coverage': [{'trNumber': '38.889', 'impact_ids': ['i1'],
                                'workitem_ids': ['w1'] if wg == 'RAN1' else [],
                                'workitem_search': 'Fixture source paragraph 3 inspected.'}], 'unresolved': []}
        review = {'schema': 1, 'pack_sha256': tr.sha(value), 'claims_sha256': tr.sha(claims),
                  'agent': 'fixture-independent-review', 'verdict': 'accepted', 'coverage_complete': True,
                  'checks': [{'id': r['id'], 'supported': True, 'scope_supported': True,
                              'reason': 'Checked the literal completed result, operation scope and source association.'}
                             for r in claims['impacts'] + claims['workitems']]}
        return value, directory, claims, review

    def save_decisions(self, directory, claims, review):
        prep.write_json(directory / 'claims.json', claims)
        prep.write_json(directory / 'review.json', review)

    def test_build_uses_two_separate_runner_invocations_then_verifies(self):
        value, directory, claims, review = self.fixture()
        config = self.root / 'runner.json'
        config.write_text('{"argv":["approved-cli","--json"]}')
        with patch.object(tr, 'run_agent', side_effect=[claims, review]) as run:
            report = tr.build(self.root, 'RAN1', 'build', config)
        self.assertEqual(run.call_count, 2)
        self.assertIn(str(self.root.resolve()), run.call_args_list[0].args[1])
        self.assertIn(str(self.root.resolve()), run.call_args_list[1].args[1])
        self.assertIn('독립 검토', run.call_args_list[1].args[1])
        self.assertEqual(report['status'], 'accepted')
        self.assertEqual(tr.build(self.root, 'RAN1', 'verify')['status'], 'accepted')

    def test_saved_decisions_build_and_verify_without_reading_unused_runner(self):
        _, directory, claims, review = self.fixture()
        self.save_decisions(directory, claims, review)
        unused_config = self.root / 'missing-runner.json'
        with patch.object(tr, 'runner_argv') as configure, patch.object(tr, 'run_agent') as run:
            report = tr.build(self.root, 'RAN1', 'build', unused_config)
            verified = tr.build(self.root, 'RAN1', 'verify', unused_config)
        configure.assert_not_called()
        run.assert_not_called()
        self.assertEqual(report['status'], 'accepted')
        self.assertEqual(verified['pack_sha256'], report['pack_sha256'])

    def test_current_session_decisions_resume_from_same_pack_without_cli(self):
        value, directory, claims, review = self.fixture()
        relative = directory.relative_to(self.root).as_posix()
        with patch.object(tr, 'runner_argv') as configure, patch.object(tr, 'run_agent') as run:
            with self.assertRaises(ValueError) as pending_author:
                tr.build(self.root, 'RAN1', 'build')
            message = str(pending_author.exception)
            for path in ('pack.json', 'author-task.md', 'claims.json'):
                self.assertIn(f'{relative}/{path}', message)
            self.assertIn('다른 독립 실행', message)
            self.assertIn('--retry-step p5.prepare.mappings@RAN1', message)
            self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))
            prep.write_json(directory / 'claims.json', claims)

            with self.assertRaises(ValueError) as pending_review:
                tr.build(self.root, 'RAN1', 'build')
            message = str(pending_review.exception)
            for path in ('pack.json', 'review-task.md', 'review.json'):
                self.assertIn(f'{relative}/{path}', message)
            self.assertIn(tr.sha(claims), (directory / 'review-task.md').read_text())
            self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))
            self.assertFalse((self.root / prep.EVIDENCE / 'tr-mappings-RAN1.json').exists())
            prep.write_json(directory / 'review.json', review)

            report = tr.build(self.root, 'RAN1', 'build')
            verified = tr.build(self.root, 'RAN1', 'verify')
        configure.assert_not_called()
        run.assert_not_called()
        self.assertEqual(report['status'], 'accepted')
        self.assertEqual(verified['pack_sha256'], tr.sha(value))
        current, current_directory = tr.pack(self.root, 'RAN1')
        self.assertEqual(current_directory, directory)
        self.assertEqual(tr.sha(current), tr.sha(value))

    def test_configured_runner_only_generates_missing_independent_review(self):
        _, directory, claims, review = self.fixture()
        prep.write_json(directory / 'claims.json', claims)
        original = (directory / 'claims.json').read_bytes()
        config = self.root / 'runner.json'
        config.write_text('{"argv":["approved-cli","--json"]}')
        with patch.object(tr, 'run_agent', return_value=review) as run:
            report = tr.build(self.root, 'RAN1', 'build', config)
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], ['approved-cli', '--json'])
        self.assertIn('독립 검토', run.call_args.args[1])
        self.assertIn(tr.sha(claims), run.call_args.args[1])
        self.assertEqual((directory / 'claims.json').read_bytes(), original)
        self.assertEqual(report['status'], 'accepted')

    def test_all_impact_types_and_existing_wg_consumers_read_generated_csv(self):
        cases = [('RAN1', 'NewTS', ''), ('RAN2', 'ExtendSection', '9.1'),
                 ('RAN3', 'NoChange', ''), ('RAN4', 'NewSection', '9.1'), ('RAN5', 'ExtendSection', '9.1')]
        for wg, kind, section in cases:
            with self.subTest(wg=wg):
                # Each case is an independent new raw corpus.
                child = tempfile.TemporaryDirectory(); self.addCleanup(child.cleanup)
                self.root = Path(child.name); (self.root / '.git').mkdir()
                value, directory, claims, review = self.fixture(wg, kind, section)
                self.save_decisions(directory, claims, review)
                report = tr.publish(self.root, value, directory, claims, review)
                target = prep.axis.tree_path('ontology_input', wg=wg, doc_type='TR', root=self.root) / 'tr_impact_mapping.csv'
                name = '01_parse_tr_docs.py' if wg == 'RAN5' else '02_generate_tr_jsonld.py'
                module = prep.load_module(prep.axis.tree_path('scripts', wg=wg, phase=5) / 'tr-parser' / name, f'_tr_consumer_{wg}')
                field = 'CSV_PATH' if wg in ('RAN2', 'RAN3') else 'IMPACT_CSV'
                fn = module.load_csv_mapping if wg in ('RAN2', 'RAN3') else module.load_impact_mapping
                with patch.object(module, field, target), patch.object(module, 'PROJECT_ROOT', self.root):
                    rows = fn()
                self.assertEqual(rows[0]['impactType'], kind)
                self.assertEqual(rows[0]['trNumber'], '38.889')
                self.assertEqual(report['impact_rows'], 1)
                # Exercise the shared evidence gate even for CSV-only consumers.
                assess_impacts(self.root, wg, rows)
                self.assertEqual(rows[0]['evidenceStatus'], 'pending' if kind == 'NoChange' else 'source_verified')
                if kind != 'NoChange':
                    self.assertEqual(rows[0]['verifiedImpactScope'], claims['impacts'][0]['scopeAssessment']['scope'])
                if wg == 'RAN1':
                    # CSV 소비만 검사하므로 호스트 .env 대신 시험 범위의 가짜 자격증명을 사용한다.
                    with patch.dict(os.environ, {'NEO4J_PASSWORD': 'fixture-only'}), \
                         patch('neo4j.GraphDatabase.driver', side_effect=AssertionError('CSV fixture must not open a DB driver')):
                        loader = prep.load_module(prep.axis.tree_path('scripts', wg=wg, phase=5) / 'neo4j/01_load_tr_ontology.py', '_tr_wi_consumer')
                        with patch.object(loader, 'TR_WORKITEM_CSV', target.with_name('tr_workitem_mapping.csv')):
                            self.assertEqual(loader.load_tr_workitem_mapping(), {'38.889': ['NR_FIXTURE']})

    def causal_publication(self):
        value, directory, claims, review = self.fixture('RAN5', 'ExtendSection', '9.1')
        self.save_decisions(directory, claims, review)
        report = tr.publish(self.root, value, directory, claims, review)
        target = prep.axis.tree_path('ontology_input', wg='RAN5', doc_type='TR', root=self.root)
        consumer = prep.load_module(prep.axis.tree_path('scripts', wg='RAN5', phase=5) /
                                    'tr-parser/01_parse_tr_docs.py', '_receipt_consumer_RAN5')
        return value, directory, claims, review, report, target, consumer

    def test_causal_receipt_binds_native_quote_review_and_output_hashes(self):
        value, directory, claims, review, report, target, consumer = self.causal_publication()
        receipt = json.loads((target / 'tr_impact_evidence.json').read_text())
        entry = receipt['claims'][0]
        evidence = claims['impacts'][0]['evidence'][0]
        self.assertEqual(entry['incorporationEvidence'], {
            'kind': 'incorporation', 'path': evidence['document'], 'sha256': evidence['document_sha256'],
            'quote': evidence['quote'], 'locator': evidence['unit']})
        self.assertEqual(entry['sourceQuoteEvidence'], evidence)
        self.assertEqual(entry['sourceEvidence'], [entry['incorporationEvidence']])
        self.assertEqual(entry['verifiedImpactScope'], claims['impacts'][0]['scopeAssessment']['scope'])
        self.assertEqual(entry['scopeAssessment']['evidence'], [entry['incorporationEvidence']])
        self.assertEqual(entry['verifiedImpactDescription'], claims['impacts'][0]['impactDescription'].strip())
        self.assertIn(review['checks'][0]['reason'], entry['reviewExplanation'])
        self.assertEqual((receipt['claims_sha256'], receipt['review_sha256']), (tr.sha(claims), tr.sha(review)))
        pinned = {row['path']: row['sha256'] for row in report['outputs']}
        self.assertEqual(pinned[(target / 'tr_impact_evidence.json').relative_to(self.root).as_posix()],
                         prep.digest(target / 'tr_impact_evidence.json'))
        with patch.object(consumer, 'PROJECT_ROOT', self.root), patch.object(consumer, 'IMPACT_CSV', target / 'tr_impact_mapping.csv'):
            self.assertEqual(consumer.load_impact_mapping()[0]['impactType'], 'ExtendSection')
        self.assertEqual(tr.build(self.root, 'RAN5', 'verify')['status'], 'accepted')

    def test_missing_or_tampered_receipt_keeps_candidates_or_rejects_invalid_evidence(self):
        value, directory, claims, review, report, target, consumer = self.causal_publication()
        receipt_path = target / 'tr_impact_evidence.json'
        original = receipt_path.read_bytes()
        for mutation in ('missing', 'quote', 'sha256', 'status', 'claim', 'scope', 'scope_quote'):
            with self.subTest(mutation=mutation):
                receipt_path.write_bytes(original)
                if mutation == 'missing':
                    receipt_path.unlink()
                else:
                    receipt = json.loads(original)
                    entry = receipt['claims'][0]
                    if mutation in ('quote', 'sha256'):
                        entry['incorporationEvidence'][mutation] = 'not-the-recorded-source'
                    elif mutation == 'status':
                        entry['status'] = 'pending'
                    elif mutation == 'scope':
                        entry.pop('verifiedImpactScope')
                    elif mutation == 'scope_quote':
                        entry['scopeAssessment']['evidence'][0]['quote'] = 'not-the-recorded-source'
                    else:
                        entry['claim']['impactsSection'] = '9.9'
                    prep.write_json(receipt_path, receipt)
                with patch.object(consumer, 'PROJECT_ROOT', self.root), patch.object(consumer, 'IMPACT_CSV', target / 'tr_impact_mapping.csv'):
                    if mutation in ('missing', 'status', 'claim'):
                        row = consumer.load_impact_mapping()[0]
                        self.assertEqual(row['evidenceStatus'], 'pending')
                        self.assertEqual(row['candidateImpactsSpec'], '38.211')
                        self.assertEqual(row['affectedSection'], '9.1')
                        self.assertNotIn('impactsSpec', row)
                        self.assertNotIn('impactsSection', row)
                        self.assertNotIn('verifiedImpactScope', row)
                    else:
                        with self.assertRaises(ValueError):
                            consumer.load_impact_mapping()
                with self.assertRaises(ValueError):
                    tr.build(self.root, 'RAN5', 'verify')
        receipt_path.write_bytes(original)
        source = self.root / claims['impacts'][0]['evidence'][0]['source']
        source.write_bytes(b'changed native source')
        with patch.object(consumer, 'PROJECT_ROOT', self.root), patch.object(consumer, 'IMPACT_CSV', target / 'tr_impact_mapping.csv'):
            with self.assertRaises(ValueError):
                consumer.load_impact_mapping()
        with self.assertRaises(ValueError):
            tr.build(self.root, 'RAN5', 'verify')

    def test_non_owned_receipt_collision_preserves_csv_and_acceptance_record(self):
        value, directory, claims, review, report, target, consumer = self.causal_publication()
        receipt = target / 'tr_impact_evidence.json'
        receipt.write_bytes(b'non-owned historical receipt')
        csv_path = target / 'tr_impact_mapping.csv'
        report_path = self.root / prep.EVIDENCE / 'tr-mappings-RAN5.json'
        before = (csv_path.read_bytes(), report_path.read_bytes(), receipt.read_bytes())
        with self.assertRaisesRegex(ValueError, '덮지 않습니다'):
            tr.publish(self.root, value, directory, claims, review)
        self.assertEqual(before, (csv_path.read_bytes(), report_path.read_bytes(), receipt.read_bytes()))

    def test_existing_fixed_temporary_names_are_preserved_during_publication(self):
        value, directory, claims, review = self.fixture('RAN5', 'ExtendSection', '9.1')
        self.save_decisions(directory, claims, review)
        target = prep.axis.tree_path('ontology_input', wg='RAN5', doc_type='TR', root=self.root)
        temporary_files = [target / '.tr_impact_mapping.csv.tmp', target / '.tr_impact_evidence.json.tmp']
        for path in temporary_files:
            path.write_bytes(b'unrelated preexisting temporary bytes')
        tr.publish(self.root, value, directory, claims, review)
        for path in temporary_files:
            self.assertTrue(path.is_file(), 'publication removed unrelated temporary file: ' + path.name)
            self.assertEqual(path.read_bytes(), b'unrelated preexisting temporary bytes')

    def test_disk_decisions_must_match_accepted_objects_before_any_publication(self):
        value, directory, claims, review = self.fixture()
        for name in ('claims', 'review'):
            with self.subTest(name=name):
                self.save_decisions(directory, claims, review)
                changed = copy.deepcopy(claims if name == 'claims' else review)
                changed['agent'] += '-other-run'
                prep.write_json(directory / (name + '.json'), changed)
                with self.assertRaisesRegex(ValueError, '판정 객체'):
                    tr.publish(self.root, value, directory, claims, review)
                self.assertFalse(list(self.root.rglob('tr_impact_mapping.csv')))
                self.assertFalse(list(self.root.rglob('tr_impact_evidence.json')))

    def test_native_causal_receipt_selects_supported_direct_evidence_and_refuses_only_conversion(self):
        value, directory, claims, review = self.fixture('RAN5', 'ExtendSection', '9.1')
        direct = claims['impacts'][0]['evidence'][0]
        converted = prep.axis.tree_path('corpus', wg='RAN5', doc_type='TR', slot='derived', root=self.root) / 'decision.docx'
        converted.parent.mkdir(parents=True, exist_ok=True)
        converted.write_bytes((self.root / direct['source']).read_bytes())
        prep.write_json(converted.with_name(converted.name + '.source.json'), {
            'source': direct['source'], 'source_sha256': direct['source_sha256'], 'output_sha256': prep.digest(converted)})
        derived = {**direct, 'document': converted.relative_to(self.root).as_posix(), 'document_sha256': prep.digest(converted)}
        claims['impacts'][0]['evidence'] = [derived]
        claims['impacts'][0]['scopeAssessment']['evidence'] = [derived]
        review['claims_sha256'] = tr.sha(claims)
        self.save_decisions(directory, claims, review)
        with self.assertRaisesRegex(ValueError, '직접 DOCX/UTF-8'):
            tr.publish(self.root, value, directory, claims, review)
        self.assertFalse(list(self.root.rglob('tr_impact_evidence.json')))
        header = {**direct, 'unit': 'p:0', 'quote': value['documents'][0]['paragraphs'][0]}
        claims['impacts'][0]['evidence'] = [header, derived, direct]
        claims['impacts'][0]['scopeAssessment']['evidence'] = [direct]
        review['claims_sha256'] = tr.sha(claims)
        self.save_decisions(directory, claims, review)
        tr.publish(self.root, value, directory, claims, review)
        receipt = json.loads((prep.axis.tree_path('ontology_input', wg='RAN5', doc_type='TR', root=self.root) / 'tr_impact_evidence.json').read_text())
        self.assertEqual(receipt['claims'][0]['incorporationEvidence']['path'], direct['document'])
        self.assertEqual(receipt['claims'][0]['incorporationEvidence']['quote'], direct['quote'])
        self.assertEqual(receipt['claims'][0]['incorporationEvidence']['locator'], direct['unit'])

    def test_deleted_docx_quote_cannot_create_a_verified_causal_receipt(self):
        value, directory, claims, review = self.fixture('RAN5', 'ExtendSection', '9.1', tracked_delete=True)
        self.save_decisions(directory, claims, review)
        with self.assertRaisesRegex(ValueError, '직접 DOCX/UTF-8'):
            tr.publish(self.root, value, directory, claims, review)
        self.assertFalse(list(self.root.rglob('tr_impact_evidence.json')))

    def test_scope_conversion_without_direct_source_preserves_previous_publication(self):
        value, directory, claims, review, report, target, _ = self.causal_publication()
        before = {path: path.read_bytes() for path in
                  (target / 'tr_impact_mapping.csv', target / 'tr_impact_evidence.json',
                   self.root / prep.EVIDENCE / 'tr-mappings-RAN5.json')}
        direct = claims['impacts'][0]['evidence'][0]
        converted = prep.axis.tree_path('corpus', wg='RAN5', doc_type='TR', slot='derived', root=self.root) / 'scope.docx'
        converted.parent.mkdir(parents=True, exist_ok=True)
        converted.write_bytes((self.root / direct['source']).read_bytes())
        prep.write_json(converted.with_name(converted.name + '.source.json'), {
            'source': direct['source'], 'source_sha256': direct['source_sha256'], 'output_sha256': prep.digest(converted)})
        derived = {**direct, 'document': converted.relative_to(self.root).as_posix(),
                   'document_sha256': prep.digest(converted)}
        claims['impacts'][0]['evidence'].append(derived)
        claims['impacts'][0]['scopeAssessment']['evidence'] = [derived]
        review['claims_sha256'] = tr.sha(claims)
        self.save_decisions(directory, claims, review)
        with self.assertRaisesRegex(ValueError, '작업 범위 판정.*직접 DOCX/UTF-8'):
            tr.publish(self.root, value, directory, claims, review)
        self.assertEqual(before, {path: path.read_bytes() for path in before})

    def test_nochange_emits_empty_causal_receipt_without_inventing_change(self):
        value, directory, claims, review = self.fixture('RAN3', 'NoChange', '')
        self.save_decisions(directory, claims, review)
        tr.publish(self.root, value, directory, claims, review)
        receipt_path = prep.axis.tree_path('ontology_input', wg='RAN3', doc_type='TR', root=self.root) / 'tr_impact_evidence.json'
        self.assertEqual(json.loads(receipt_path.read_text())['claims'], [])
        self.assertEqual(tr.build(self.root, 'RAN3', 'verify')['status'], 'accepted')
        receipt_path.unlink()
        with self.assertRaises(ValueError):
            tr.build(self.root, 'RAN3', 'verify')

    def test_pack_and_missing_agent_do_not_create_csv(self):
        _, _, _, _ = self.fixture()
        self.assertEqual(tr.build(self.root, 'RAN1', 'pack')['status'], 'prepared')
        with self.assertRaises(ValueError): tr.build(self.root, 'RAN1', 'build')
        self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))

    def test_quote_hash_wrong_scope_and_similarity_only_are_rejected(self):
        value, _, claims, _ = self.fixture()
        changes = [lambda c: c['impacts'][0]['evidence'][0].update(quote='invented'),
                   lambda c: c['impacts'][0]['evidence'][0].update(source_sha256='0'*64),
                   lambda c: c['impacts'][0].update(trNumber='38.999'),
                   lambda c: c['impacts'][0]['evidence'][0].update(role='topical_similarity'),
                   lambda c: c['impacts'][0].update(impactsSpec='38.212'),
                   lambda c: c['impacts'][0].update(impactType='NewSection', impactsSection=' \t '),
                   lambda c: c['impacts'][0].update(impactType='TopicalCandidate')]
        for mutate in changes:
            bad = copy.deepcopy(claims); mutate(bad)
            with self.subTest(change=changes.index(mutate)), self.assertRaises(ValueError):
                tr.verified_claims(self.root, value, bad)

    def test_unresolved_coverage_nochange_and_workitem_protections(self):
        value, _, claims, _ = self.fixture()
        changes = [lambda c: c.update(unresolved=[{'trNumber':'38.889','needed':'decision source'}]),
                   lambda c: c.update(coverage=[]),
                   lambda c: c['impacts'][0].update(impactType='NoChange'),
                   lambda c: c['workitems'][0].update(workItemCode='UNCONFIRMED'),
                   lambda c: c.update(workitems=[])]
        for mutate in changes:
            bad = copy.deepcopy(claims); mutate(bad)
            with self.subTest(change=changes.index(mutate)), self.assertRaises(ValueError):
                tr.verified_claims(self.root, value, bad)

    def test_missing_rejected_stale_or_incomplete_independent_review_never_publishes(self):
        value, directory, claims, review = self.fixture()
        changes = [lambda r: r.update(verdict='rejected'), lambda r: r.update(claims_sha256='0'*64),
                   lambda r: r.update(checks=[]), lambda r: r['checks'][0].update(supported=False),
                   lambda r: r.update(coverage_complete=False)]
        for mutate in changes:
            bad = copy.deepcopy(review); mutate(bad)
            self.save_decisions(directory, claims, bad)
            with self.subTest(change=changes.index(mutate)), self.assertRaises(ValueError):
                tr.publish(self.root, value, directory, claims, bad)
        self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))

    def test_operation_scope_requires_explicit_source_binding_and_independent_acceptance(self):
        value, directory, claims, review = self.fixture('RAN5', 'ExtendSection', '9.1')
        changes = [lambda row: row.pop('scopeAssessment'),
                   lambda row: row['scopeAssessment'].update(scope='new_specification'),
                   lambda row: row['scopeAssessment'].update(scope=[]),
                   lambda row: row['scopeAssessment'].update(explanation=' '),
                   lambda row: row['scopeAssessment'].update(evidence=[]),
                   lambda row: row['scopeAssessment']['evidence'][0].update(quote='invented scope')]
        for index, mutate in enumerate(changes):
            bad = copy.deepcopy(claims)
            mutate(bad['impacts'][0])
            with self.subTest(scope=index), self.assertRaises(ValueError):
                tr.verified_claims(self.root, value, bad)
        for accepted in (None, False, 'true', 1):
            bad = copy.deepcopy(review)
            bad['checks'][0]['scope_supported'] = accepted
            self.save_decisions(directory, claims, bad)
            with self.subTest(review=accepted), self.assertRaisesRegex(ValueError, '작업 범위'):
                tr.publish(self.root, value, directory, claims, bad)
            self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))

    def test_cached_self_review_cannot_publish_even_with_valid_evidence_and_acceptance(self):
        value, directory, claims, review = self.fixture()
        for identity in (claims['agent'], '  ' + claims['agent'] + '  '):
            rejected = copy.deepcopy(review)
            rejected['agent'] = identity
            self.save_decisions(directory, claims, rejected)
            with self.subTest(identity=identity), self.assertRaisesRegex(ValueError, '서로 다른 실행'):
                tr.build(self.root, 'RAN1', 'build')
            self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))
            self.assertFalse((self.root / prep.EVIDENCE / 'tr-mappings-RAN1.json').exists())

    def test_non_string_or_blank_execution_identities_are_rejected(self):
        value, directory, claims, review = self.fixture()
        for identity in (None, '', '  ', True, ['fixture-author'], {'run': 'fixture-author'}):
            with self.subTest(identity=identity):
                bad_claims = copy.deepcopy(claims)
                bad_claims['agent'] = identity
                with self.assertRaises(ValueError):
                    tr.verified_claims(self.root, value, bad_claims)
                bad_review = copy.deepcopy(review)
                bad_review['agent'] = identity
                with self.assertRaises(ValueError):
                    tr.publish(self.root, value, directory, claims, bad_review)
                self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))

    def test_review_reason_and_workitem_search_require_actual_text(self):
        value, directory, claims, review = self.fixture()
        for text in (None, '', '  ', True, 1, ['read source'], {'checked': True}):
            with self.subTest(text=text):
                bad_claims = copy.deepcopy(claims)
                bad_claims['coverage'][0]['workitem_search'] = text
                with self.assertRaisesRegex(ValueError, 'WorkItem 확인 범위'):
                    tr.verified_claims(self.root, value, bad_claims)
                bad_review = copy.deepcopy(review)
                bad_review['checks'][0]['reason'] = text
                self.save_decisions(directory, claims, bad_review)
                with self.assertRaisesRegex(ValueError, '행별 근거'):
                    tr.publish(self.root, value, directory, claims, bad_review)
                self.assertFalse(list(self.root.rglob('tr_*mapping.csv')))
        for check in (None, 'accepted', ['accepted']):
            malformed = copy.deepcopy(review)
            malformed['checks'][0] = check
            with self.subTest(check=check), self.assertRaisesRegex(ValueError, '행별 근거'):
                tr.verified_review(value, claims, malformed)
        self.save_decisions(directory, claims, review)
        self.assertEqual(tr.publish(self.root, value, directory, claims, review)['status'], 'accepted')
        self.assertEqual(tr.build(self.root, 'RAN1', 'verify')['status'], 'accepted')

    def test_existing_csv_and_source_mutation_are_preserved_or_rejected(self):
        value, directory, claims, review = self.fixture()
        self.save_decisions(directory, claims, review)
        target = prep.axis.tree_path('ontology_input', wg='RAN1', doc_type='TR', root=self.root) / 'tr_impact_mapping.csv'
        target.write_text('existing unrelated CSV bytes')
        with self.assertRaises(ValueError): tr.publish(self.root, value, directory, claims, review)
        self.assertEqual(target.read_text(), 'existing unrelated CSV bytes')
        source = self.root / value['documents'][0]['source']
        source.write_bytes(b'changed original')
        with self.assertRaises(ValueError): tr.publish(self.root, value, directory, claims, review)

    def test_zip_workitem_source_row_and_member_hash_are_verified(self):
        _, _, _, _ = self.fixture()
        path = prep.axis.tree_path('corpus', wg='RAN1', doc_type='meetings', slot='source', root=self.root) / 'TSGR1_123/WI.zip'
        path.parent.mkdir(parents=True)
        book = Workbook(); sheet = book.active
        sheet.append(['TR', 'WorkItem']); sheet.append(['38.889', 'NR_FIXTURE'])
        stream = io.BytesIO(); book.save(stream); raw=stream.getvalue()
        with zipfile.ZipFile(path, 'w') as archive: archive.writestr('workplan.xlsx', raw)
        evidence = {'source':path.relative_to(self.root).as_posix(), 'source_sha256':prep.digest(path),
                    'member':'workplan.xlsx', 'document_sha256':__import__('hashlib').sha256(raw).hexdigest(),
                    'unit':'s:0:r:2', 'quote':'38.889 | NR_FIXTURE'}
        self.assertEqual(tr.verify_quote(self.root,evidence), evidence['quote'])
        evidence['member']='../workplan.xlsx'
        with self.assertRaises(ValueError): tr.verify_quote(self.root,evidence)

    def test_raw_navigation_uses_physical_csv_lines_and_new_zip_changes_pack(self):
        initial, _, _, _ = self.fixture()
        base = prep.axis.tree_path('corpus', wg='RAN1', doc_type='change-requests', slot='source', root=self.root) / 'Rel-19'
        metadata = base / 'metadata/cr_list.csv'; metadata.parent.mkdir(parents=True)
        with metadata.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=['spec_number','wg_tdoc','tsg_tdoc','work_items','remarks'])
            writer.writeheader()
            writer.writerow({'spec_number':'38.211','wg_tdoc':'R1-260001','tsg_tdoc':'RP-260002',
                             'work_items':'NR_FIXTURE','remarks':'Raw navigation for TR 38.889\ncontinued metadata line'})
        before, _ = tr.pack(self.root, initial['wg'])
        candidate = before['source_index']['cr_candidates'][0]
        self.assertEqual(candidate['units'], ['r:2','r:3'])
        self.assertEqual(set(candidate['matches'][0]['reasons']), {'literal_tr','referenced_ts','literal_workitem'})
        self.assertEqual(candidate['available_archives'], [])
        archive = base / 'wg_docs/R1-260001.zip'; archive.parent.mkdir()
        with zipfile.ZipFile(archive, 'w') as stream: stream.writestr('decision.txt','TR 38.889 raw fixture decision')
        after, _ = tr.pack(self.root, 'RAN1')
        self.assertNotEqual(tr.sha(before), tr.sha(after))
        self.assertEqual(after['source_index']['cr_candidates'][0]['available_archives'][0]['sha256'], prep.digest(archive))
        with self.assertRaises(ValueError): tr.fresh_pack(self.root, before)
        tr.fresh_pack(self.root, after)

    def test_explicit_raw_context_and_linked_conversion_are_fingerprinted(self):
        previous, _, _, _ = self.fixture()
        source = prep.axis.tree_path('corpus', wg='RAN1', doc_type='meetings', slot='source', root=self.root) / 'TSGR1_123/decision.doc'
        source.parent.mkdir(parents=True); source.write_bytes(b'raw legacy document fixture')
        converted = prep.axis.tree_path('corpus', wg='RAN1', doc_type='meetings', slot='derived', root=self.root) / 'TSGR1_123/decision.docx'
        converted.parent.mkdir(parents=True)
        document = Document(); document.add_paragraph('Fixture completed decision for TR 38.889'); document.save(converted)
        sidecar = converted.with_name(converted.name + '.source.json')
        prep.write_json(sidecar, {'source':source.relative_to(self.root).as_posix(),
                                 'source_sha256':prep.digest(source),'output_sha256':prep.digest(converted)})
        context = [source.relative_to(self.root).as_posix()]
        value, _ = tr.pack(self.root, 'RAN1', context)
        self.assertNotEqual(tr.sha(previous), tr.sha(value))
        indexed = {row['path'] for row in value['source_index']['inputs']}
        self.assertTrue({p.relative_to(self.root).as_posix() for p in (source, converted, sidecar)} <= indexed)
        source.write_bytes(b'changed source')
        with self.assertRaises(ValueError): tr.fresh_pack(self.root, value)

    def test_explicit_context_refuses_parsed_or_external_sources(self):
        _, _, _, _ = self.fixture()
        path = self.root / 'ontology/input/pretend.txt'; path.parent.mkdir(parents=True,exist_ok=True); path.write_text('derived answer')
        for context in ([path.relative_to(self.root).as_posix()], ['../outside.txt']):
            with self.subTest(context=context), self.assertRaises(ValueError):
                tr.pack(self.root,'RAN1',context)


if __name__ == '__main__':
    unittest.main()
