#!/usr/bin/env python3
"""Source-adjudicated metadata overlay regressions.

Spec: Phase-4/6/8 source identity and native document population contracts.
Ontology: own CR number/revision and unchanged document body provenance.
Cycle: source-bound fixture → explicit metadata projection → preservation checks.
배경: metadata corrections retain source bodies and distinguish CR-pack input scope.
사용: python3 -m unittest discover -s scripts/common/ontology -p test_tdoc_source_metadata.py.
LLM 호출: none. Local fixtures only.
"""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import tdoc_source_metadata as metadata  # noqa: E402


class SourceMetadataTests(unittest.TestCase):
    def test_partial_cr_identity_correction_preserves_revision_and_zero_padding(self):
        self.assertEqual(metadata.corrected_label('CR0290r2', {'cr_number': '0129'}), 'CR0129r2')
        self.assertEqual(metadata.corrected_label('CR0290r2', {'rev': '3'}), 'CR0290r3')
        self.assertEqual(metadata.corrected_label('CR0290r2', {'rev': '0'}), 'CR0290')
        self.assertEqual(metadata.corrected_label('CR0290', {'release': 'Rel-18'}), 'CR0290')
        with self.assertRaises(ValueError):
            metadata.corrected_label('unstructured label', {'cr_number': '0129'})

    def test_combined_number_revision_projection_preserves_phase4_representation(self):
        record = dict(cr_number='0290r2', rev=None, title='body title')
        self.assertEqual(metadata.overlay_record(record, {'cr_number': '0129'}),
                         {'cr_number': ['0290r2', '0129r2']})
        self.assertEqual(record, dict(cr_number='0129r2', rev=None, title='body title'))
        metadata.overlay_record(record, {'rev': '3'})
        self.assertEqual(record['cr_number'], '0129r3')
        self.assertIsNone(record['rev'])

    def test_chunk_identity_overlay_preserves_body_pid_order_and_unrelated_section_references(self):
        source = dict(chunkId='R5-237472-modified-0', chunkIndex=4, totalChunks=7,
                      text='Actual unchanged source text', bodySnippet='Original snippet',
                      specNumber='36.521-3', release='Rel-17', crNumber='CR0290r2',
                      sectionIds=['36.521-3-6.1', '36.521-30-1', '38.508-1-4'],
                      chunkSectionId='36.521-3-6.1', unknown={'a': 1})
        before = deepcopy(source)
        after = metadata.overlay_chunk(source, {'spec_number': '38.508-1', 'release': 'Rel-18',
                                                 'cr_number': '0129'})
        self.assertEqual(source, before)
        self.assertEqual(after['sectionIds'], ['38.508-1-6.1', '36.521-30-1', '38.508-1-4'])
        self.assertEqual(after['chunkSectionId'], '38.508-1-6.1')
        self.assertEqual(after['crNumber'], 'CR0129r2')
        for field in ('chunkId', 'chunkIndex', 'totalChunks', 'text', 'bodySnippet', 'unknown'):
            self.assertEqual(after[field], source[field])
        self.assertEqual(metadata.overlay_chunk(after, {'spec_number': '38.508-1', 'release': 'Rel-18',
                                                       'cr_number': '0129'}), after)

    def test_tdoc_projection_changes_only_release(self):
        source = dict(content='Original Tdoc body', chunkId='R5-1-000', tokenCount=5,
                      release='Rel-17', title='Original title')
        after = metadata.overlay_chunk(source, {'release': 'Rel-18', 'spec_number': '38.508-1',
                                                'cr_number': '0129'}, tdoc=True)
        self.assertEqual(after, dict(source, release='Rel-18'))

    def test_phase4_narrower_input_population_is_recorded_and_existing_body_is_retained(self):
        record = SimpleNamespace(tdoc_number='R5-existing', source_path='source.docx',
                                 release='Rel-17', body='original body')
        parser = SimpleNamespace(PROJECT_ROOT=ROOT, WG='RAN5')
        with patch.object(metadata, 'validated_records', return_value=[]) as validate, \
             patch('tdoc_classification_views.source_body_rows', return_value=[]), \
             patch.object(metadata, 'identity_fields', return_value={
                 'R5-existing': {'release': 'Rel-18'}, 'R5-outside': {'release': 'Rel-19'}}):
            receipt = metadata.phase4_sources(parser, [record], selected_meetings={'RAN5#111'})
        validate.assert_called_once_with(ROOT, 'RAN5', {'RAN5#111'})
        self.assertEqual(receipt['correctionsOutsideInputPopulation'], ['R5-outside'])
        self.assertEqual(record.release, 'Rel-18')
        self.assertEqual(record.body, 'original body')

    def test_phase4_duplicate_identity_fails_before_source_projection(self):
        record = SimpleNamespace(tdoc_number='R5-existing')
        with self.assertRaisesRegex(ValueError, 'deduplicated'):
            metadata.phase4_sources(SimpleNamespace(PROJECT_ROOT=ROOT, WG='RAN5'), [record, record],
                                    selected_meetings={'RAN5#111'})

    def test_classified_native_source_has_no_invented_cr_pack(self):
        record = SimpleNamespace(tdoc_number='R3-233526', source_path='actual.docx', errors=[],
                                 release='Rel-18', cr_pack_id='', body='retained original body',
                                 spec_number='38.413', cr_number='0891', rev='7', category='')
        calls = []
        def parse(path, release, *, source_pack_id=None):
            calls.append((path, release, source_pack_id))
            return record
        parser = SimpleNamespace(PROJECT_ROOT=ROOT, WG='RAN3', parse_cr_document=parse)
        row = dict(target=record.tdoc_number, deltas=[
                   dict(field='modifies',sourceBackedValue='tdoc:spec/38_413'),
                   dict(field='tdoc:crNumber',sourceBackedValue='0891'),
                   dict(field='tdoc:crRevision',sourceBackedValue='7')],
                   coverIdentity=dict(path='actual.docx', metadata={'Release': 'Rel-18'}))
        with patch.object(metadata, 'validated_records', return_value=[]), \
             patch('tdoc_classification_views.source_body_rows', return_value=[row]), \
             patch.object(metadata, 'identity_fields', return_value={record.tdoc_number: {'release': 'Rel-18'}}):
            records = []
            receipt = metadata.phase4_sources(parser, records, selected_meetings={'RAN3#120'})
        self.assertEqual(calls, [(ROOT / 'actual.docx', 'Rel-18', '')])
        self.assertEqual(receipt['sourceClassifications'], [record.tdoc_number])
        self.assertEqual(record.cr_pack_id, '')
        self.assertEqual(record.body, 'retained original body')


if __name__ == '__main__':
    unittest.main()
