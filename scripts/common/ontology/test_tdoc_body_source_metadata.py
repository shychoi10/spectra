#!/usr/bin/env python3
"""test_tdoc_body_source_metadata.py — exercise source/registration separation.

Spec: per-view cover ledger and metadata-only artifact/payload projection.
Ontology: source title and CR revision are distinct from registered facts and approval.
Cycle: actual OOXML fixtures → evidence validation → preservation/idempotency checks.
배경: a cover revision or title must never silently replace registration provenance.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_tdoc_body_source_metadata.py
LLM 호출: none. Temporary local files and service-free tests only.
"""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET
import zipfile
from types import SimpleNamespace

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
sys.path.insert(0, str(Path(__file__).parent))
import decision_disposition as dd
import tdoc_body_source_metadata as metadata
from reconcile_tdoc_body_source_metadata import project_cr_file
import reconcile_tdoc_body_source_metadata as reconciler
from common import axis

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


class ReconciliationConnectionTests(unittest.TestCase):
    def test_cli_closes_its_connection_after_success_and_failure(self):
        for failure in (False, True):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                client = Mock()
                with patch.object(reconciler, 'ROOT', root), \
                        patch.object(reconciler, 'QdrantClient', return_value=client), \
                        patch.object(reconciler, 'reconcile', return_value=0,
                                     side_effect=ValueError('fixture') if failure else None):
                    args = ['--wg', 'RAN4', '--out', str(root / 'receipt.json')]
                    if failure:
                        with self.assertRaisesRegex(ValueError, 'fixture'):
                            reconciler.main(args)
                    else:
                        self.assertEqual(reconciler.main(args), 0)
                    client.close.assert_called_once_with()


def docx(path, target, title, revision):
    root = ET.Element(W + 'document'); body = ET.SubElement(root, W + 'body')
    def paragraph(text):
        p = ET.SubElement(body, W + 'p'); r = ET.SubElement(p, W + 'r'); ET.SubElement(r, W + 't').text = text
    def table(rows):
        table = ET.SubElement(body, W + 'tbl')
        for cells in rows:
            row = ET.SubElement(table, W + 'tr')
            for text in cells:
                cell = ET.SubElement(row, W + 'tc'); p = ET.SubElement(cell, W + 'p')
                r = ET.SubElement(p, W + 'r'); ET.SubElement(r, W + 't').text = text
    paragraph('3GPP TSG-RAN WG4 Meeting #99 ' + target); paragraph('Meeting location')
    table([['38.133', 'CR', '0011', 'rev', revision, 'Current version:', '17.0.0']])
    paragraph(''); paragraph(''); paragraph('')
    table([['Title:', title], ['Category:', 'F', 'Release:', 'Rel-17']])
    paragraph(''); paragraph('Actual body kept unchanged')
    with zipfile.ZipFile(path, 'w') as package:
        package.writestr('word/document.xml', ET.tostring(root, encoding='utf-8'))


class OwnIdentityBoundaryTests(unittest.TestCase):
    def test_frontmatter_requires_a_complete_document_identifier(self):
        for token, expected in (
            ('R1-123456X', []), ('R1-123456789', []), ('xR1-123456', []),
            ('R1-123456-2', []), ('R1-123456_2', []),
            ('R1-123456.', ['R1-123456']), ('[R1- 123456]', ['R1-123456']),
        ):
            with self.subTest(token=token):
                self.assertEqual(metadata.own_frontmatter([token, 'CHANGE REQUEST'])['ownIds'], expected)

    def test_native_cover_and_latest_history_require_the_complete_identifier(self):
        import tdoc_document_supplements as document
        import tdoc_source_supplements as supplement
        locator = 'word/document.xml accepted body blocks [0,1)'
        for method in ('own_cover', 'latest_document_history_revision'):
            for token, valid in (('R1-123456X', False), ('R1-123456789', False),
                                 ('xR1-123456', False), ('R1-123456-2', False),
                                 ('R1-123456_2', False), ('R1-123456.', True),
                                 ('[R1-123456]', True)):
                quote = token if method == 'own_cover' else (
                    'Document history\nOwn document R1-123456\n| V1.0 | ' + token + ' |')
                row = dict(target='R1-123456', sourceIdentity={}, meetingSourceFiles=[],
                           report=dict(path='report.docx', sourceSHA256='synthetic'),
                           nativeIdentity=dict(locator=locator, text=quote, method=method))
                with self.subTest(method=method, token=token), patch.object(
                        document, 'native_blocks', return_value={locator: quote}), patch.object(
                        supplement, 'checked_path', side_effect=RuntimeError('report validation reached')) as report:
                    if valid:
                        with self.assertRaisesRegex(RuntimeError, 'report validation reached'):
                            document.validate_document(Path('/synthetic'), row)
                        report.assert_called_once()
                    else:
                        with self.assertRaises(supplement.SupplementError):
                            document.validate_document(Path('/synthetic'), row)
                        report.assert_not_called()


class BodyMetadataTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='body-source-metadata-', dir='/tmp')
        self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name)
        metadata.overlays.cache_clear(); self.addCleanup(metadata.overlays.cache_clear)
        self.target = 'R4-2100001'
        self.node = {'@id': 'tdoc:' + self.target, 'tdoc:title': '(reserved)',
                     'modifies': 'tdoc:spec/38_133', 'tdoc:crNumber': '0011',
                     'tdoc:crRevision': '2', 'targetRelease': 'tdoc:release/Rel_17'}
        self.phase1 = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN4/tdocs.jsonld'
        self.phase1.parent.mkdir(parents=True); self.phase1.write_text(json.dumps({'@graph': [self.node]}))
        self.record = dict(target=self.target, registeredFacts=metadata.registered_facts(self.node),
                           decisionIdentityStatus='unresolved_source_document', views={})
        for view, title, revision in [('tdoc', 'WG body title', '1'), ('cr', 'CR-pack body title', '2')]:
            path = self.root / (view + '.docx'); docx(path, self.target, title, revision)
            texts, digest, _ = dd.source_blocks(str(path)); facts = metadata.cover_facts(texts)
            self.record['views'][view] = dict(kind='docx', path=path.name, sha256=digest,
                facts=facts, ownIds=[self.target], evidence=[dict(locator=f'word/document.xml accepted body blocks [{i},{i + 1})', quote=texts[i]) for i in range(8)])
            dd.source_blocks.cache_clear()
        self.ledger = metadata.ledger_path(self.root, 'RAN4'); self.ledger.parent.mkdir(parents=True)
        self.write_ledger()

    def write_ledger(self):
        self.ledger.write_text(json.dumps(dict(schema=1, wg='RAN4', records=[self.record])))
        metadata.overlays.cache_clear()

    def test_distinct_views_keep_their_actual_title_and_revision_without_approval(self):
        wg = metadata.overlays(self.root, 'RAN4', 'tdoc')[self.target]
        cr = metadata.overlays(self.root, 'RAN4', 'cr')[self.target]
        self.assertEqual(wg['coverSourceTitle'], 'WG body title')
        self.assertEqual(cr['coverSourceTitle'], 'CR-pack body title')
        self.assertEqual(wg['bodySourceMetadata']['fieldStatus']['crRevision'], 'different_values')
        self.assertEqual(cr['bodySourceMetadata']['fieldStatus']['crRevision'], 'same_value')
        self.assertEqual(wg['bodySourceMetadata']['decisionAttributionStatus'], 'unresolved_source_document')
        self.assertNotIn('sourceDispositionCode', wg)

    def test_projection_preserves_body_identity_unknown_fields_and_is_idempotent(self):
        projection = metadata.overlays(self.root, 'RAN4', 'tdoc')[self.target]
        original = dict(tdocNumber=self.target, chunkId='unchanged', content='body bytes',
                        title='(reserved)', release='Rel-17', unknown={'retain': [1, 2]})
        before = copy.deepcopy(original); after = metadata.overlay_payload(original, projection)
        self.assertEqual(original, before)
        self.assertEqual(after['title'], 'WG body title'); self.assertEqual(after['registeredTitle'], '(reserved)')
        self.assertEqual(after['content'], original['content']); self.assertEqual(after['unknown'], original['unknown'])
        self.assertEqual(metadata.overlay_payload(after, projection), after)

    def test_quote_tampering_is_rejected(self):
        self.record['views']['tdoc']['evidence'][0]['quote'] += ' changed'; self.write_ledger()
        with self.assertRaisesRegex(ValueError, 'quote/locator'): metadata.overlays(self.root, 'RAN4', 'tdoc')

    def test_source_byte_change_is_rejected(self):
        (self.root / 'tdoc.docx').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA changed'): metadata.overlays(self.root, 'RAN4', 'tdoc')

    def test_registered_fact_change_requires_readjudication(self):
        self.node['tdoc:title'] = 'New registration'; self.phase1.write_text(json.dumps({'@graph': [self.node]}))
        with self.assertRaisesRegex(ValueError, 'Registration facts changed'): metadata.overlays(self.root, 'RAN4', 'tdoc')

    def test_stale_own_id_without_official_envelope_is_rejected(self):
        path = self.root / 'tdoc.docx'; docx(path, 'R4-2100002', 'WG body title', '1')
        texts, digest, _ = dd.source_blocks(str(path)); source = self.record['views']['tdoc']
        source.update(sha256=digest, ownIds=['R4-2100002'], evidence=[dict(locator=f'word/document.xml accepted body blocks [{i},{i + 1})', quote=texts[i]) for i in range(8)])
        dd.source_blocks.cache_clear(); self.write_ledger()
        with self.assertRaisesRegex(ValueError, 'official envelope'): metadata.overlays(self.root, 'RAN4', 'tdoc')

    def test_unassigned_revision_does_not_become_zero(self):
        facts = metadata.cover_facts(['', '', '| 38.133 | CR | <CR#> | rev | - | Current version: | 17.0.0 |'])
        self.assertIsNone(facts['crRevision']['value']); self.assertEqual(facts['crRevision']['sourceValue'], '-')
        self.assertEqual(metadata.status('crRevision', '0', facts['crRevision']), 'cover_unassigned')

    def test_observed_cr_prefix_tr_prefix_and_help_symbols_keep_raw_values(self):
        # Retained R2-1817183, R2-1708357 and R2-165853 cover rows.
        for text, expected in (
            ('| 38.331 | CR | CR0333 | rev | 1 | Current version: | 15.3.0 |',
             ('38.331', '0333', '1')),
            ('| TR 36.754 | CR | 0001 | rev | - | Current version: | 15.0.0 |',
             ('36.754', '0001', None)),
            ('| ⌘ | 36.331 | CR | 2306 | ⌘\trev | 1 | ⌘\tCurrent version: | 13.2.0 | ⌘ |',
             ('36.331', '2306', '1')),
        ):
            with self.subTest(text=text):
                facts = metadata.cover_facts([text])
                self.assertEqual(tuple(facts[f]['value'] for f in
                                       ('specNumber', 'crNumber', 'crRevision')), expected)
        self.assertEqual(metadata.cover_facts([
            '| 38.331 | CR | CR0333 | rev | 1 | Current version: | 15.3.0 |'
        ])['crNumber']['sourceValue'], 'CR0333')
        for value in ('<CR#>', 'CRNum', 'CR0333 draft', '-'):
            facts = metadata.cover_facts([
                f'| 38.331 | CR | {value} | rev | - | Current version: | 15.3.0 |'])
            self.assertIsNone(facts['crNumber']['value'])
            self.assertIsNone(facts['crRevision']['value'])

    def test_observed_release_space_keeps_original_cover_spelling(self):
        # R2-163971's Release cell is literally "Rel- 13".
        release = metadata.cover_facts(['| Category: | F | Release: | Rel- 13 |'])['release']
        self.assertEqual(release['value'], 'Rel-13')
        self.assertEqual(release['sourceValue'], 'Rel- 13')

    def test_fragmented_frontmatter_and_explicit_predecessor_keep_current_identity(self):
        # Observed RAN2 covers include a blank first paragraph or put the own
        # label beside the meeting location. A revision-of label is historical.
        for frontmatter in (['', 'Meeting #94 R2-164487'],
                            ['Meeting #103', 'Gothenburg R2-1813019'],
                            ['Meeting #104 R2-188559', 'Revision of R2-1816727']):
            got = metadata.own_frontmatter(frontmatter + [
                'CR-Form-v11.2 CHANGE REQUEST', 'Technical references R2-999999'])
            self.assertEqual(len(got['ownIds']), 1)
            self.assertNotIn('R2-999999', got['ownIds'])
            self.assertNotIn('R2-1816727', got['ownIds'])
        got = metadata.own_frontmatter(['Meeting R2-188559\rRevision of R2-1816727\rCR-Form-v11.2'])
        self.assertEqual(got['ownIds'], ['R2-188559'])
        self.assertEqual(got['predecessorIds'], ['R2-1816727'])
        got = metadata.own_frontmatter(['Meeting R2-1809191', 'Related R3-183321', 'CR-Form-v11.2'])
        self.assertEqual(got['ownIds'], ['R2-1809191'])

    def test_later_own_paragraph_is_verified_against_actual_ooxml(self):
        path = self.root / 'tdoc.docx'
        with zipfile.ZipFile(path) as package:
            document = ET.fromstring(package.read('word/document.xml'))
        body = document.find(W + 'body')
        body.insert(0, ET.Element(W + 'p'))
        with zipfile.ZipFile(path, 'w') as package:
            package.writestr('word/document.xml', ET.tostring(document, encoding='utf-8'))
        dd.source_blocks.cache_clear()
        texts, digest, _ = dd.source_blocks(str(path))
        source = self.record['views']['tdoc']
        source.update(sha256=digest, facts=metadata.cover_facts(texts),
                      evidence=[dict(locator=f'word/document.xml accepted body blocks [{i},{i + 1})',
                                     quote=texts[i]) for i in range(len(texts))])
        dd.source_blocks.cache_clear(); self.write_ledger()
        self.assertIn(self.target, metadata.overlays(self.root, 'RAN4', 'tdoc'))

    def test_new_source_variant_cannot_inherit_reviewed_cover(self):
        metadata.validate_source_selection(self.root, 'RAN4', 'tdoc', self.target, [self.root / 'tdoc.docx'])
        with self.assertRaisesRegex(ValueError, 'selection differs'):
            metadata.validate_source_selection(self.root, 'RAN4', 'tdoc', self.target, [self.root / 'cr.docx'])

    def test_streamed_artifact_retains_unknown_values_row_order_and_body(self):
        projection = metadata.overlays(self.root, 'RAN4', 'cr')[self.target]
        original = {'before': {'unknown': True}, 'metadata': {'totalChunks': 2}, 'chunks': [
            dict(tdocNumber=self.target, chunkId='a', text='exact body', title='registered', unknown=7),
            dict(tdocNumber='R4-other', chunkId='b', text='unrelated', title='untouched')], 'after': [3]}
        path, output = self.root / 'artifact.json', self.root / 'projected.json'; path.write_text(json.dumps(original))
        got = project_cr_file(path, {self.target: projection}, output); after = json.loads(output.read_text())
        self.assertEqual(after['chunks'][0]['text'], 'exact body'); self.assertEqual(after['chunks'][0]['chunkId'], 'a')
        self.assertEqual(after['chunks'][1], original['chunks'][1]); self.assertEqual(after['metadata'], original['metadata'])
        self.assertEqual(after['before'], original['before']); self.assertEqual(after['after'], original['after'])
        again = project_cr_file(output, {self.target: projection})
        self.assertEqual(again['changedRows'], 0)
        for field in ('projectedRowsSha256', 'protectedRowsSha256', 'topLevelValuesSha256'):
            self.assertEqual(got[field], again[field])

    def test_four_real_phase6_loaders_forward_both_titles_and_provenance(self):
        projection = metadata.overlays(self.root, 'RAN4', 'tdoc')[self.target]
        original = dict(tdocNumber=self.target, meetingId='RAN4#99', source=['Company'],
                        type='other', release='Rel-17', agendaItem='1', title='(reserved)')
        projected = metadata.overlay_payload(original, projection)
        path = self.root / 'parsed' / 'RAN4#99' / self.target / 'chunks.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(tdocNumber=self.target, metadata=projected,
            chunks=[dict(chunkId='fixed-id', chunkIndex=1, sectionTitle='Section', content='unchanged body', tokenCount=2)])))
        for wg in ('RAN2', 'RAN3', 'RAN4', 'RAN5'):
            module_path = axis.tree_path('scripts', wg=wg, phase=6, root=ROOT) / 'qdrant/02_load_qdrant.py'
            spec = importlib.util.spec_from_file_location('_body_metadata_loader_' + wg, module_path)
            module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)
            rows = list(module.load_chunks_from_directory(self.root / 'parsed'))
            points, failed = module.process_batch(SimpleNamespace(embed_texts=lambda texts: [[1.0, 0.0] for _ in texts]), ['unchanged body'], rows)
            self.assertEqual(failed, 0); self.assertEqual(len(points), 1)
            payload = points[0].payload
            self.assertEqual(payload['content'], 'unchanged body')
            for key in ('title', 'registeredTitle', 'coverSourceTitle', 'sourceMetadataStatus', 'bodySourceMetadata'):
                self.assertEqual(payload[key], projected[key], (wg, key))


if __name__ == '__main__':
    unittest.main()
