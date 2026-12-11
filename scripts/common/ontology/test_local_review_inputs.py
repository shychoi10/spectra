#!/usr/bin/env python3
"""Fresh-PC review inputs preserve pending state and exact source checks.

Spec: internal_ontology_guide.md; no retained corpus/review ledger distribution.
Ontology: Sections remain available until local Procedure/Feature review.
Cycle: tiny local chunks -> pending draft -> explicit review -> strict bindings.
LLM/network/DB calls: none; all generated files live in temporary directories.
"""
from contextlib import ExitStack, redirect_stdout
import importlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml
import entity_loader_common as entities
import load_feature_grounding as features
import procedure_evidence as procedures
from common import axis

ROOT = Path(__file__).resolve().parents[3]
FORMAL = ROOT / 'scripts/tsg/RAN/formal'
sys.path.insert(0, str(FORMAL / 'common'))


class LocalReviewInputs(unittest.TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-local-review-')))
        config = self.root / 'ontology/config'
        config.mkdir(parents=True)
        self.procedures = config / 'procedure_source_assessments.json'
        self.features = config / 'feature_grounding_assertions.json'
        (config / 'feature_catalog.yaml').write_text(yaml.safe_dump({
            'catalog_version': 'fixture', 'features': [{'name': 'Fixture concept'}]}))
        self.stack.enter_context(patch.object(procedures, 'MANIFEST', self.procedures))
        self.stack.enter_context(patch.object(features, 'ROOT', self.root))
        self.stack.enter_context(patch.object(features, 'MANIFEST', self.features))
        self.stack.enter_context(patch.object(features, 'LOG', self.root / 'logs'))
        self.chunk = {'chunkId': 'fixture-chunk', 'specNumber': '38.213',
            'sectionNumber': '6.1', 'sectionTitle': 'Fixture operational procedure',
            'specReleases': ['Rel-19'], 'text': 'A fixture UE shall perform the following action.\nThen it reports the result.'}

    def write_procedures(self, manifest):
        self.procedures.write_text(json.dumps(manifest))

    def test_absent_and_empty_procedure_inputs_leave_source_units_pending(self):
        for manifest in (None, {'version': 'local', 'reviewStatus': 'awaiting_local_review', 'assessments': []}):
            with self.subTest(manifest=manifest):
                if manifest is not None:
                    self.write_procedures(manifest)
                self.assertFalse(procedures.has_local_reviews('RAN1'))
                self.assertEqual(list(procedures.assess_source_units([self.chunk], 'RAN1'))[0]['unitKind'], 'pending')
                with patch.object(entities, 'iter_qdrant_points', side_effect=AssertionError('No unreviewed scan')):
                    self.assertEqual(list(entities.extract_procedures(None, 'ran1_ts_sections', {'38.213'})), [])

    def test_malformed_local_review_input_is_an_error(self):
        self.write_procedures({'assessments': 'invalid'})
        with self.assertRaisesRegex(ValueError, 'assessments list'):
            procedures.load_assessments()
        self.features.write_text(json.dumps({'assertions': 'invalid'}))
        with self.assertRaisesRegex(ValueError, 'assertions list'):
            features.load_manifest()

    def test_real_chunk_draft_requires_review_and_does_not_promote_by_title(self):
        draft = procedures.draft_assessments([self.chunk], 'RAN1')
        self.write_procedures(draft)
        entry = draft['assessments'][0]
        self.assertEqual(entry['sourceChunks'][0]['textSha256'], procedures.text_sha(self.chunk))
        self.assertIn(entry['sourceQuote'], self.chunk['text'])
        self.assertEqual(entry['unitKind'], 'pending')
        self.assertFalse(procedures.has_local_reviews('RAN1'))
        self.assertEqual(list(procedures.assess_source_units([self.chunk], 'RAN1'))[0]['unitKind'], 'pending')
        entry.update(unitKind='individual_protocol_procedure', verdict='confirmed_procedure',
                     reviewExplanation='Synthetic review confirms an explicit protocol action plan.')
        self.write_procedures(draft)
        self.assertTrue(procedures.has_local_reviews('RAN1'))
        with patch.object(entities, 'iter_qdrant_points', return_value=iter([self.chunk])):
            extracted = list(entities.extract_procedures(None, 'ran1_ts_sections', {'38.213'}))
        self.assertEqual(extracted[0].section_id, '38.213-Rel-19-6.1')

    def test_changed_local_body_or_edition_remains_pending_after_review(self):
        draft = procedures.draft_assessments([self.chunk], 'RAN1')
        draft['assessments'][0].update(unitKind='individual_protocol_procedure',
            verdict='confirmed_procedure',
            reviewExplanation='Synthetic semantic review of the exact supplied fixture.')
        self.write_procedures(draft)
        for changed in (dict(self.chunk, text='Different source.'), dict(self.chunk, specReleases=['Rel-20'])):
            with self.subTest(changed=changed):
                self.assertEqual(list(procedures.assess_source_units([changed], 'RAN1'))[0]['unitKind'], 'pending')

    def test_missing_quote_still_refuses_reviewed_classification(self):
        draft = procedures.draft_assessments([self.chunk], 'RAN1')
        draft['assessments'][0].update(unitKind='individual_protocol_procedure', sourceQuote='Invented passage.')
        draft['assessments'][0].update(verdict='confirmed_procedure')
        self.write_procedures(draft)
        with self.assertRaisesRegex(ValueError, 'quote missing'):
            list(procedures.assess_source_units([self.chunk], 'RAN1'))

    def test_duplicate_review_units_are_rejected_instead_of_overwritten(self):
        draft = procedures.draft_assessments([self.chunk], 'RAN1')
        draft['assessments'].append(dict(draft['assessments'][0]))
        self.write_procedures(draft)
        with self.assertRaisesRegex(ValueError, 'Duplicate Procedure review'):
            procedures.load_assessments()

    def test_minimal_pending_review_stays_pending_without_evidence(self):
        draft = procedures.draft_assessments([self.chunk], 'RAN1')
        entry = draft['assessments'][0]
        draft['assessments'] = [{key: entry[key] for key in
            ('wg', 'specNumber', 'sectionNumber', 'procedureName', 'unitKind')}]
        self.write_procedures(draft)
        self.assertFalse(procedures.has_local_reviews('RAN1'))
        self.assertEqual(list(procedures.assess_source_units([self.chunk], 'RAN1'))[0]['unitKind'], 'pending')

    def test_reviewed_classification_requires_its_verdict_and_literal_evidence(self):
        for field, value in [('verdict', 'pending'), ('sourceQuote', ''),
                             ('sourceQuote', '   '), ('reviewExplanation', ''),
                             ('sourceChunks', []), ('sourceReleases', ['Rel-20']),
                             ('sourceQuoteLocator', {'chunkId': 'unreviewed-chunk'})]:
            with self.subTest(field=field, value=value):
                draft = procedures.draft_assessments([self.chunk], 'RAN1')
                draft['assessments'][0].update(unitKind='individual_protocol_procedure',
                    verdict='confirmed_procedure', reviewExplanation='Explicit fixture review.')
                draft['assessments'][0][field] = value
                self.write_procedures(draft)
                with self.assertRaises(ValueError):
                    list(procedures.assess_source_units([self.chunk], 'RAN1'))

    def test_draft_cli_uses_real_release_and_preserves_existing_output(self):
        path = self.root / 'chunks.json'
        chunk = dict(self.chunk)
        chunk.pop('specReleases')
        path.write_text(json.dumps({'chunks': [chunk]}))
        args = ['--wg', 'RAN1', '--input', str(path), '--release', 'Rel-19', '--output', str(self.procedures)]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(procedures.main(args), 0)
        before = self.procedures.read_bytes()
        self.assertEqual(json.loads(before)['assessments'][0]['sourceReleases'], ['Rel-19'])
        with self.assertRaises(FileExistsError), redirect_stdout(io.StringIO()):
            procedures.main(args)
        self.assertEqual(self.procedures.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, 'actual source release'):
            procedures.draft_assessments([chunk], 'RAN1')
        with self.assertRaisesRegex(ValueError, 'identity, text'):
            procedures.draft_assessments([dict(self.chunk, text=' \n ')], 'RAN1')

    def test_review_quote_belongs_to_its_declared_chunk(self):
        second = dict(self.chunk, chunkId='second-chunk', text='A different literal source passage.')
        draft = procedures.draft_assessments([self.chunk, second], 'RAN1')
        draft['assessments'][0].update(unitKind='individual_protocol_procedure',
            verdict='confirmed_procedure', reviewExplanation='Explicit fixture review.',
            sourceQuote=second['text'])
        self.write_procedures(draft)
        with self.assertRaisesRegex(ValueError, 'quote missing'):
            list(procedures.assess_source_units([self.chunk, second], 'RAN1'))

    def test_absent_and_empty_feature_inputs_do_no_service_or_file_writes(self):
        for manifest in (None, {'schemaVersion': 1, 'catalogVersion': 'local',
                               'reviewStatus': 'awaiting_local_review', 'assertions': []}):
            with self.subTest(manifest=manifest):
                if manifest is not None:
                    self.features.write_text(json.dumps(manifest))
                with patch.object(features.GraphDatabase, 'driver', side_effect=AssertionError('No graph call')), \
                     patch.object(features, 'capability_seeds', side_effect=AssertionError('No Qdrant call')), \
                     redirect_stdout(io.StringIO()):
                    result = features.run(wg='RAN1', apply=True)
                self.assertEqual(result['state'], 'awaiting_local_review')
                self.assertEqual(result['mode'], 'not_applied')
                self.assertEqual(result['appliedWorkingGroups'], [])
                self.assertFalse((self.root / 'logs').exists())

    def test_pending_feature_template_cannot_smuggle_assertions(self):
        self.features.write_text(json.dumps({'reviewStatus': 'awaiting_local_review',
            'assertions': [{'evidenceStatus': 'source_verified'}]}))
        with self.assertRaisesRegex(ValueError, 'pending Feature template'):
            features.load_manifest()

    def test_thin_loaders_show_awaiting_review_without_services(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            names = ['06_load_features.py'] + (['03_load_procedures.py'] if wg in ('RAN1', 'RAN2', 'RAN3') else [])
            for name in names:
                with self.subTest(wg=wg, name=name):
                    path = axis.tree_path('scripts', wg=wg, phase=3, root=ROOT) / 'entity-loader' / name
                    spec = importlib.util.spec_from_file_location('local_review_' + wg + name, path)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    with patch.object(features.GraphDatabase, 'driver', side_effect=AssertionError('No graph call')), \
                         patch.object(entities, 'get_qdrant', side_effect=AssertionError('No Qdrant call')), \
                         redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(module.main(dry_run=False), 0)
                    self.assertIn('awaiting_local_review', output.getvalue().casefold())

    def test_optional_ts_context_scopes_require_an_explicit_local_file(self):
        helper = importlib.import_module('prepare_ts_source_context_split')
        self.assertIsNone(helper.default_context_plan(self.root))
        path = self.root / 'ontology/config/ts_source_context_scopes.json'
        path.write_text(json.dumps({'schema': 'ts-source-context-scope/1', 'cases': []}))
        self.assertEqual(helper.default_context_plan(self.root), path)

    def test_optional_tr_identity_override_is_empty_without_local_review(self):
        identity = importlib.import_module('tr_source_identity')
        source = self.root / 'source.docx'
        self.assertIsNone(identity.resolution_for(self.root, 'RAN1', '38.999', source))
        path = self.root / identity.CONFIG
        path.write_text(json.dumps({'schema': 1, 'resolutions': []}))
        self.assertIsNone(identity.resolution_for(self.root, 'RAN1', '38.999', source))
        path.write_text(json.dumps({'schema': 'invalid', 'resolutions': []}))
        with self.assertRaisesRegex(ValueError, 'Invalid TR'):
            identity.resolution_for(self.root, 'RAN1', '38.999', source)

    def test_optional_tr_identity_fingerprint_detects_a_new_local_override(self):
        review = importlib.import_module('review_tr_impact_sources')
        with patch.object(review, 'ROOT', self.root), patch.object(review, 'WGS', ()):
            before = review._assessment_source_fingerprints()
            config = self.root / 'ontology/config/tr_source_identity_resolutions.json'
            self.assertIsNone(before[config])
            review._check_fingerprints(before)
            config.write_text(json.dumps({'schema': 1, 'resolutions': []}))
            with self.assertRaisesRegex(ValueError, 'Assessment source changed'):
                review._check_fingerprints(before)


if __name__ == '__main__':
    unittest.main()
