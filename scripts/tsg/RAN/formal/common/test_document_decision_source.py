#!/usr/bin/env python3
"""Synthetic classifier regressions without downloaded or parsed source documents.

Spec: docs/tsg/build/standards/decision_disposition_contract.md.
All document identifiers and decision fields below are synthetic test inputs.
Historical test method names are retained so individual regression commands remain valid.
Run with unittest discovery from this directory; no DB, network or LLM calls.
"""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile
import decision_disposition as d
import document_decision_source as source
from document_decision_source import classify_document_decision, document_decisions, annex_cr_table_events, annex_source_evidence, approval_outputs, incorporation, INCORPORATION_RULE, IN_PRINCIPLE_WORD, LIST_LINE_METHOD, output_qualifiers_end

def event(text, target='R5-990001', formal_count=1):
    return {'subject_tdoc': target, 'meeting_id': 'RAN5#999', 'document_entry': {'decisionText': 'Decision: ' + text, 'formalDocumentDecisionParagraphs': formal_count}}
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
HEADER = ['Tdoc', 'Title', 'Spec', 'CR #', 'rev', 'REL']
MIXED_HEADER = ['Spec', 'CR #', 'rev', 'cat', 'REL', 'RAN2 Tdoc', 'Title', 'SI/WI', 'RAN2 Source', 'RAN2 status', 'RAN Tdoc', 'RAN status', 'Remarks']

def row(target='R2-990001', title='Synthetic row A'):
    return [target, title, '38.331', '0001', '', 'Rel-17']

def mixed_row(target='R2-990001', status='agreed', remarks=''):
    return ['38.331', '0001', '1', 'F', 'Rel-17', target, 'Synthetic mixed row', 'Synthetic WI', 'Example company', status, 'RP-990001', 'approved', remarks]

class SyntheticSourceFixture:

    def fixture(self, blocks, meeting='RAN2#999'):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-synthetic-decision-')
        self.addCleanup(temporary.cleanup)
        self.addCleanup(d.source_blocks.cache_clear)
        self.addCleanup(source._EVENT_CACHE.clear)
        self.addCleanup(source._ANNEX_CACHE.clear)
        root = Path(temporary.name)
        doc = ET.Element(W + 'document')
        body = ET.SubElement(doc, W + 'body')

        def para(parent, text):
            item = ET.SubElement(parent, W + 'p')
            run = ET.SubElement(item, W + 'r')
            ET.SubElement(run, W + 't').text = text
        for block in blocks:
            if isinstance(block, str):
                para(body, block)
            else:
                table = ET.SubElement(body, W + 'tbl')
                for cells in block:
                    tr = ET.SubElement(table, W + 'tr')
                    for text in cells:
                        para(ET.SubElement(tr, W + 'tc'), text)
        with zipfile.ZipFile(root / 'synthetic.docx', 'w') as archive:
            archive.writestr('word/document.xml', ET.tostring(doc))
        report = {'meeting_id': meeting, 'docx_path': 'synthetic.docx'}
        (root / 'synthetic-report.json').write_text(json.dumps(report), encoding='utf-8')
        return (root, json.loads((root / 'synthetic-report.json').read_text(encoding='utf-8')))

    def annex(self, blocks=None):
        if blocks is None:
            blocks = ['Annex A: List of agreed CRs', [HEADER, row(), row('', 'Synthetic unbound neighbor'), row('R2-990002', 'Synthetic row B')]]
        (root, report) = self.fixture(blocks)
        (events, stats) = annex_cr_table_events(report, root)
        return (root, report, events, stats)

    def entry(self, text, target='R2-990001', cr=None, formal=False):
        blocks = [target + ' Synthetic decision entry']
        if formal:
            blocks.append('Type: CR')
        blocks.append(text)
        (root, report) = self.fixture(blocks, 'RAN' + target[1] + '#999')
        listed = {target: ('synthetic decision entry', cr[0] if cr else None, cr[1] if cr else '')}
        with patch.object(source, '_list_titles', return_value=(listed, 'synthetic list identity')):
            (events, _) = document_decisions(report, root)
        self.assertEqual(len(events), 1)
        return events[0]

class DocumentStatusRules(SyntheticSourceFixture, unittest.TestCase):

    def code(self, text, target=None):
        return classify_document_decision(event(text), target)[0]

    def test_observed_past_email_fields(self):
        for text in ['The document was email approved.', 'The document was for email approved.', 'The document was email agreed.']:
            self.assertEqual(self.code(text), 'agreed', text)
        self.assertEqual(self.code('The document was email endorsed.'), 'endorsed')
        self.assertEqual(self.code('The document was for revised to R5-990002.'), 'revised')
        self.assertEqual(self.code('Revised to R5-990002.'), 'revised')

    def test_email_field_preserves_modality_scope_and_history(self):
        for text in ['The document will be email approved.', 'The document was not email approved.', 'The document was email approved if the CR is corrected.', 'The document was email approved in RAN5#998.', 'The document was previously email approved.']:
            self.assertNotEqual(self.code(text), 'agreed', text)
        self.assertEqual(self.code('The document was email approved with changes.'), 'conditionally_agreed')
        self.assertEqual(self.code('The document was email approved except section 2.'), 'partially_agreed')

    def test_named_output_approval_belongs_to_output(self):
        for text in ['The document was email approved as R5-990002.', 'The document was revised and email approved as R5-990002.', 'The document was revised and approved as R5-990002.']:
            self.assertEqual(self.code(text), 'revised', text)
            self.assertEqual(self.code(text, 'R5-990002'), 'agreed', text)
        conditional = 'The document was email approved as R5-990002 with changes.'
        self.assertEqual(self.code(conditional, 'R5-990002'), 'agreed')

    def test_named_output_keeps_unresolved_context_pending(self):
        for text in ['The document will be approved as R5-990002.', 'The document was not approved as R5-990002.', 'The document was approved as R5-990002 if it is corrected.', 'The document was previously approved as R5-990002.', 'The document was approved as R5-990002 in RAN5#998.']:
            self.assertEqual(self.code(text), 'ambiguous', text)
            self.assertNotEqual(self.code(text, 'R5-990002'), 'agreed', text)

    def test_technical_and_multiple_formal_decisions_remain_pending(self):
        self.assertEqual(self.code('20.1 and 20.2 shall be merged.'), 'ambiguous')
        self.assertEqual(classify_document_decision(event('The document was agreed.', formal_count=2))[0], 'ambiguous')

    def test_explicit_formal_nonapproval_and_qualified_fields(self):
        statuses = {'not treated': 'not_treated', 'merged': 'merged', 'not concluded': 'not_concluded', 'replied to': 'replied_to', 'technically endorsed': 'endorsed', 'Partially approved': 'partially_agreed', 'Partially-approved': 'partially_agreed'}
        for (status, expected) in statuses.items():
            self.assertEqual(self.code('The document was ' + status + '.'), expected)
        self.assertEqual(self.code('The document was merged to R5-990002.'), 'merged')
        self.assertEqual(self.code('The document was replied to in R5-990002.'), 'replied_to')
        self.assertEqual(self.code('The document was merged to R5-990002.', 'R5-990002'), 'ambiguous')
        self.assertEqual(self.code('The document was replied to in R5-990002.', 'R5-990002'), 'ambiguous')
        for text in ['The document will be merged.', 'The document was not merged.', 'The document was merged if the CR is corrected.', 'The document was previously merged.', 'The document was merged in RAN5#998.', 'The document was Partially approved if corrected.', 'The document was technically endorsed in RAN5#998.']:
            self.assertEqual(self.code(text), 'ambiguous', text)

    def test_actual_ran4_observed_withdrawn_typo_keeps_scope(self):  # Synthetic DOCX input; the historical regression name remains stable.
        self.assertEqual(self.code('The document was withdrrawn.'), 'withdrawn')
        for text in ['The document will be withdrrawn.', 'The document was not withdrrawn.', 'The document was withdrrawn if corrected.', 'The document was previously withdrrawn.', 'The document was withdrrawn in RAN4#998.']:
            self.assertEqual(self.code(text), 'ambiguous', text)

    def test_actual_ran3_formal_extended_status_fields(self):
        statuses = [('not treated', 'not_treated'), ('merged', 'merged'), ('not concluded', 'not_concluded'), ('technically endorsed', 'endorsed'), ('replied to', 'replied_to'), ('Partially approved', 'partially_agreed')]
        blocks = []
        for (i, (status, _)) in enumerate(statuses, 1):
            blocks.extend([f'R3-{990000 + i} Synthetic status entry', 'Type: CR', 'Decision: The document was ' + status + '.'])
        (root, report) = self.fixture(blocks, 'RAN3#999')
        (events, stats) = document_decisions(report, root)
        self.assertEqual(len(events), len(statuses))
        self.assertEqual(stats['unboundTypeMetadataBlocks'], [])
        self.assertEqual([classify_document_decision(e)[0] for e in events], [v for (_, v) in statuses])

def list_line_event(text, target='R2-9950009'):
    return {'subject_tdoc': target, 'meeting_id': 'RAN2#999bis', 'document_entry': {'decisionText': '=>\t' + text, 'formalDocumentDecisionParagraphs': 1, 'typeEvidenceMethod': LIST_LINE_METHOD, 'statusLineFollowsHeader': True, 'emptyParagraphBeforeStatusLine': False}}

class QualifiedRevisionOutputs(unittest.TestCase):
    """An approval that names its output with a qualifier before the number revises the header."""
    (HEADER, OUTPUT) = ('R2-9950009', 'R2-9950010')

    def codes(self, text):
        row = list_line_event(text, self.HEADER)
        if text.startswith('Decision:'):
            row['document_entry']['decisionText'] = text
        elif text.startswith('The CR '):
            row['document_entry']['listedCR'] = {'crNumber': '1234', 'spec': '38.331'}
        return {target: classify_document_decision(row, target)[0] for target in [self.HEADER] + approval_outputs(row['document_entry']['decisionText'])}

    def test_leading_qualifier_names_the_output(self):
        cases = {'Agreed in principle in R2-9950010': 'conditionally_agreed', 'Agreed-in-principle in R2-9950010': 'conditionally_agreed', 'agreed in-principle in R2-9950010': 'conditionally_agreed', 'Agreed (in principle) in R2-9950010': 'conditionally_agreed', 'Agreed in principle (with the changes above) in R2-9950010': 'conditionally_agreed', 'Agreed in principle unseen in R2-9950010': 'conditionally_agreed', 'Agreed with these changes as R2-9950010 (Rel-16)': 'agreed', 'Agreed with this change as R2-9950010': 'agreed', 'Agreed with the changes above in R2-9950010': 'agreed', 'Agreed without the second change in R2-9950010': 'agreed', 'Agreed unseen in R2-9950010': 'agreed', 'Agreed as CR7009 to 36.002 (Rel-14) in R2-9950010': 'agreed', 'Agreed in a new CR 1432 rev6 in R2-9950010': 'agreed', 'Agreed as v0.6.0 in R2-9950010': 'agreed'}
        for (text, expected) in cases.items():
            self.assertEqual(self.codes(text), {self.HEADER: 'revised', self.OUTPUT: expected}, text)

    def test_formal_field_with_leading_change_names_the_output(self):
        text = 'The document was approved with changes as R5-9950015.'
        self.assertEqual(classify_document_decision(event(text))[0], 'revised')
        self.assertEqual(classify_document_decision(event(text), 'R5-9950015')[0], 'agreed')
        self.assertEqual(approval_outputs('Decision: ' + text), ['R5-9950015'])

    def test_change_phrase_reads_the_same_on_either_side_of_the_output(self):
        self.assertEqual(self.codes('Agreed in R2-9950010'), {self.HEADER: 'revised', self.OUTPUT: 'agreed'})
        for (before, after) in [('Agreed with changes in R2-9950010', 'Agreed in R2-9950010 with changes'), ('Agreed with the change above in R2-9950010', 'The CR is agreed in R2-9950010 with the change above'), ('Agreed with the editorial change above in R2-9950010', 'The CR is agreed in R2-9950010 with the editorial change above'), ('Agreed in principle with the changes above in R2-9950010', 'The CR is agreed in principle in R2-9950010 with the changes above')]:
            self.assertEqual(self.codes(before), self.codes(after), after)
        self.assertEqual(self.codes('The CR is agreed in R2-9950010 with the change above'), {self.HEADER: 'revised', self.OUTPUT: 'agreed'})
        self.assertEqual(self.codes('Agreed in R2-9950010 in principle with the changes above'), {self.HEADER: 'revised', self.OUTPUT: 'conditionally_agreed'})

    def test_output_descriptor_before_a_trailing_change_phrase(self):
        for text in ['The CR is agreed in R2-9950010 r1 with the change above', 'The CR is agreed in R2-9950010 CR rev2 with the changes above', 'Agreed in R2-9950010 36003CR7020r1 with addition of a fixture note on CR cover sheet.', 'Decision: Final CR is agreed in R2-9950010 (TS36.003, Rel-15, CR7021) with “example field” modified to “the example field”', 'Agreed in R2-9950010 38.005 CR7001 Rel-14, F with correction of “fixture graph” on cover sheet', 'Agreed in R2-9950010 (with revision number 1)', 'Decision: The CR is agreed in R2-9950010, with the following changes:']:
            expected = {self.OUTPUT: 'agreed'} if text.startswith('Decision:') else {self.HEADER: 'revised', self.OUTPUT: 'agreed'}
            self.assertEqual({k: v for (k, v) in self.codes(text).items() if k in expected}, expected, text)

    def test_parenthesized_number_after_a_change_phrase_is_the_output(self):
        for text in ['Agreed with the above change (R2-9950010).', 'Agreed with the above correction (R2-9950010)', 'Agreed with the correction of fixture cover page (including fixture typo) (R2-9950010)', 'Agreed with adding “and fixture reception” after “fixture transmission” in the field description (R2-9950010)']:
            self.assertEqual(self.codes(text), {self.HEADER: 'revised', self.OUTPUT: 'agreed'}, text)
        self.assertEqual(self.codes('Agreed with the above change (R2-9950010)'), self.codes('Agreed with the above change in R2-9950010'))
        for text in ['Agreed (R2-9950010)', 'Agreed in principle (R2-9950010)', 'Agreed only with NOTE (R2-9950010)', 'Agreed with the proposal (R2-9950010)', 'Agreed with the changes proposed (R2-9950010)', 'The CR is agreed (and R2-9950010 for revision is withdrawn)']:
            self.assertEqual(approval_outputs(text), [], text)
            self.assertNotEqual(self.codes(text)[self.HEADER], 'revised', text)

    def test_change_phrase_after_the_output_may_name_where_the_change_came_from(self):
        for text in ['Agreed in R2-9950010, with reflecting the change in R2-9950011', 'Agreed in R2-9950010, with the changes from R2-9950011']:
            self.assertEqual(self.codes(text), {self.HEADER: 'revised', self.OUTPUT: 'agreed'}, text)
        self.assertEqual(output_qualifiers_end(', with reflecting the change in R2-9950011'), len(', with reflecting the change in R2-9950011'))

    def test_bare_cr_number_after_the_output_is_its_descriptor(self):
        for text in ['Agreed in R2-9950010 CR7002, with correct deletion of the fixture row', 'Agreed in R2-9950010 CR7002 rev 1 to TS 38.002', 'Agreed in R2-9950010 CR#0013']:
            self.assertEqual(self.codes(text), {self.HEADER: 'revised', self.OUTPUT: 'agreed'}, text)

    def test_text_after_the_output_that_is_not_a_change_phrase_is_read_as_stated(self):
        self.assertEqual(self.codes('Agreed in R2-9950010, assuming the following update: “fixture value”')[self.OUTPUT], 'conditionally_agreed')
        self.assertEqual(output_qualifiers_end(', with shadow CRs in R2-9950013 and R2-9950014'), 0)
        self.assertEqual(output_qualifiers_end(' (not agreed)'), 0)

    def test_number_that_is_not_the_approved_output_is_not_an_output(self):
        for text in ['Agreed as in R2-9950010', 'Agreed with the proposal in R2-9950010', 'Agreed with the changes proposed in R2-9950010', 'Agreed with the changes as in R2-9950010', 'Agreed, but then revised by MCC in R2-9950010', 'Agreed and merged in R2-9950010', 'Agreed, final version in R2-9950010', 'Agreed in a first step as R2-9950010', 'Agreed in principle for all proposals in R2-9950010', 'Agreed with the addition of the fixture column in the table as in R2-9950010']:
            self.assertEqual(approval_outputs(text), [], text)
            self.assertNotEqual(self.codes(text)[self.HEADER], 'revised', text)

    def test_baseline_approval_coordinated_with_a_revision_revises_the_header(self):
        text = 'Agreed as a baseline and revised in R2-9950010'
        self.assertEqual(approval_outputs(text), [], text)
        self.assertEqual(self.codes(text)[self.HEADER], 'revised', text)

    def test_change_phrase_does_not_cross_a_nested_approval(self):
        text = 'Agreed with addition of a fixture label: agreed in R2-9950010'
        self.assertEqual(self.codes(text), {self.HEADER: 'ambiguous', self.OUTPUT: 'ambiguous'})

    def test_change_phrase_does_not_run_into_a_final_version(self):
        for text in ['Approved with this change, final version in R2-9950010', 'Agreed with these changes, final version in R2-9950010']:
            self.assertEqual(approval_outputs(text), [], text)
            self.assertNotEqual(self.codes(text)[self.HEADER], 'revised', text)

    def test_field_that_revises_the_header_keeps_revised_when_its_output_stays_pending(self):
        for text in ['Revised, with this update, agreed unseen in R2-9950010 (rev 1)', 'Revised in R2-9950011 – agreed in R2-9950010 as CR7019 to 36.003 Rel-14, F.']:
            self.assertEqual(approval_outputs(text), [self.OUTPUT], text)
            self.assertEqual(self.codes(text), {self.HEADER: 'revised', self.OUTPUT: 'ambiguous'}, text)
        text = 'The CR is revised with the above change and agreed in R2-9950010 unseen.'
        row = list_line_event(text, self.HEADER)
        self.assertEqual(classify_document_decision(row)[::2], ('ambiguous', 'CR_subject_on_header_not_listed_as_CR'))
        row['document_entry']['listedCR'] = {'crNumber': '1234', 'spec': '38.331'}
        self.assertEqual(classify_document_decision(row)[0], 'revised')  # The named output replaces the header document.
        self.assertEqual(classify_document_decision(row, self.OUTPUT)[::2], ('agreed', 'explicit_document_revision_output_clause_approval'))

    def test_output_clause_after_the_header_revision_carries_the_output_approval(self):
        cases = {'Revised for cover sheet update, revision is agreed unseen in R2-9950010': 'agreed', 'Revised to be Cat F CR. Agreed in principle in R2-9950010': 'conditionally_agreed'}
        for (text, expected) in cases.items():
            self.assertEqual(approval_outputs(text), [self.OUTPUT], text)
            self.assertEqual(self.codes(text), {self.HEADER: 'revised', self.OUTPUT: expected}, text)

    def test_output_clause_does_not_decide_a_header_with_another_predicate(self):
        for text in ['Endorsed and agreed in R2-9950010 by email', 'Endorsed. Final version agreed in R2-9950010']:
            self.assertEqual(self.codes(text), {self.HEADER: 'ambiguous', self.OUTPUT: 'agreed'}, text)
        self.assertEqual(self.codes('Endorsed. Final version agreed in principle in R2-9950010'), {self.HEADER: 'ambiguous', self.OUTPUT: 'conditionally_agreed'})
        self.assertEqual(self.codes('Endorsed. Final version will be agreed in R2-9950010'), {self.HEADER: 'ambiguous', self.OUTPUT: 'ambiguous'})
        row = list_line_event('Endorsed. Final version agreed in R2-9950010 to be included in the running CR', self.HEADER)
        self.assertEqual(classify_document_decision(row, self.OUTPUT)[::2], ('ambiguous', INCORPORATION_RULE))

    def test_source_event_references_the_qualified_output(self):
        import document_decision_source as source
        texts = ['R5-9990001\tFirst listed title\tSource A', 'Type: CR', 'Decision: The document was agreed with these changes as R5-9990011.']
        blocks = [ET.Element(source.W + 'p') for _ in texts]
        self.addCleanup(source._EVENT_CACHE.clear)
        source._EVENT_CACHE.clear()
        with tempfile.TemporaryDirectory() as directory, patch.object(d, 'source_blocks', return_value=(texts, 'synthetic qualified output hash', blocks)):
            (events, _) = document_decisions({'meeting_id': 'RAN5#999', 'docx_path': 'source.docx'}, Path(directory))
        self.assertEqual(events[0]['referenced_tdocs'], ['R5-9990001', 'R5-9990011'])
        self.assertEqual(classify_document_decision(events[0])[0], 'revised')
        self.assertEqual(classify_document_decision(events[0], 'R5-9990011')[0], 'agreed')

    def test_hyphenated_in_principle_is_conditional(self):
        for text in ['Agreed-in-principle', 'Agreed in-principle', 'Agreed in principle']:
            self.assertEqual(self.codes(text), {self.HEADER: 'conditionally_agreed'}, text)

    def test_misspelled_in_principle_is_conditional(self):
        for spelling in ['inprinciple', 'in princple', 'in principe', 'in principel', 'in principal', 'in priciple']:
            self.assertEqual(self.codes('Agreed ' + spelling), {self.HEADER: 'conditionally_agreed'}, spelling)
            self.assertEqual(self.codes(f'Agreed {spelling} in R2-9950010'), {self.HEADER: 'revised', self.OUTPUT: 'conditionally_agreed'}, spelling)
        self.assertEqual(d.IN_PRINCIPLE_WORD, IN_PRINCIPLE_WORD)
        for spelling in ['in principle', 'in-principle', 'inprinciple', 'in princple', 'in principel', 'in principal']:
            self.assertEqual(d.classify_statement(f'{self.OUTPUT} is agreed {spelling}', self.OUTPUT)[0], 'conditionally_agreed', spelling)
        self.assertEqual(d.classify_statement(f'{self.OUTPUT} is agreed', self.OUTPUT)[0], 'agreed')
        for text in ['Agreed principle', 'Agreed with the principle of option 2', 'Agreed, principal changes only']:
            self.assertNotEqual(self.codes(text)[self.HEADER], 'conditionally_agreed', text)

    def test_incorporation_is_not_whole_unconditional_approval(self):
        for text in ['Agreed to be included in the running CR', 'Agreed to be added to the rapporteur CR', 'Agreed to be merged into the MAC running CR', 'Agreed to be included in the RRC rapporteur CR', 'Agreed to be merged into R2-9950008', 'Agreed to be included in the running 36.006 CR', 'Agreed to be added to the TR', 'Agreed to be added to next version of TR', 'Agreed to be added to TS', 'Agreed to be included in revised SI TP', 'Agreed to include TP in running CR', 'Agreed to include in the rapporteur CR on fixture corrections.', 'Agreed changes to be merged into R2-9950008', 'Agreed, merge with rapporteur CR', 'Agreed, Merged with the rapporteur CR', 'Agreed and merged into R2-9950007/R2-9950006', 'Agreed as "and fixture selection" and added to the rapporteur CR', 'Agreed (To be included in the baseline).']:
            row = list_line_event(text, self.HEADER)
            self.assertEqual(classify_document_decision(row)[::2], ('ambiguous', INCORPORATION_RULE), text)
        self.assertEqual(self.codes('Agreed in R2-9950010 to be included in the running CR'), {self.HEADER: 'revised', self.OUTPUT: 'ambiguous'})
        self.assertEqual(self.codes('Agreed in R2-9950010 to be included in the TR'), {self.HEADER: 'revised', self.OUTPUT: 'ambiguous'})
        row = list_line_event('The CR is agreed and merged into R2-9950007', self.HEADER)
        row['document_entry']['listedCR'] = {'crNumber': '1234', 'spec': '38.331'}
        self.assertEqual(classify_document_decision(row)[::2], ('ambiguous', INCORPORATION_RULE))

    def test_incorporation_reading_needs_a_receiving_document_and_no_negation(self):
        for text in ['Agreed not to be merged into the running CR', 'Agreed, never to be included in the TR', 'Agreed to be included in the next meeting agenda', 'Agreed to include the note', 'Agreed to be merged and revised by the rapporteur', 'Agreed with the changes included above']:
            self.assertIsNone(incorporation(text), text)
        self.assertEqual(incorporation('Agreed to be included in the CR which is endorsed')[0], 'to be included in the CR')

    def test_inclusion_rule_leaves_other_predicates(self):
        self.assertEqual(self.codes('Endorsed to be merged in the rapporteur CR'), {self.HEADER: 'endorsed'})
        self.assertEqual(self.codes('Agreed in principle (to be merged into a single LPP CR)'), {self.HEADER: 'conditionally_agreed'})
        self.assertEqual(self.codes('Agreed in principe, to be merged with the rapporteur CR'), {self.HEADER: 'conditionally_agreed'})

    def test_TP_object_approval_accepts_part_of_the_paper(self):
        for text in ['Agreed TP and editor will reflect it', 'Agreed TPs, and editors will take care it', 'Agreed TPs for 36.001 and 36.004 (not 36.005), and editors will take care it', 'Agreed TP, and editors will take care it', 'Approved the text proposal', 'Agreed TP to be included in the running CR']:
            row = list_line_event(text, self.HEADER)
            self.assertEqual(classify_document_decision(row)[::2], ('partially_agreed', 'document_TP_object_approval'), text)
        self.assertEqual(self.codes('Agreed TP with changes'), {self.HEADER: 'conditionally_agreed'})
        row = list_line_event('Agreed TP in R2-9950005', self.HEADER)
        self.assertNotEqual(classify_document_decision(row)[2], 'document_TP_object_approval')

    def test_approval_of_another_bare_number_leaves_the_header_unresolved(self):
        for text in ['Agreed R2-9950005', 'Agreed R2-9950005 CR Rev 1', 'Approved CR R2-9950005', 'Agreed in principle R2-9950005']:
            self.assertEqual(approval_outputs(text), [], text)
            row = list_line_event(text, self.HEADER)
            self.assertEqual(classify_document_decision(row)[::2], ('ambiguous', 'approval_of_another_number_without_relation'), text)
        row = list_line_event('The CR is agreed R2-9950012 with the changes above', self.HEADER)
        row['document_entry']['listedCR'] = {'crNumber': '1234', 'spec': '38.331'}
        self.assertEqual(classify_document_decision(row)[::2], ('ambiguous', 'approval_of_another_number_without_relation'))
        self.assertEqual(self.codes('Agreed R2-9950009'), {self.HEADER: 'agreed'})

class OutputClauseInLongerField(unittest.TestCase):
    """An approval clause that names an output inside a longer Decision field settles that output alone."""
    (HEADER, OUTPUT, SECOND) = ('R1-9950001', 'R1-9950002', 'R1-9950003')

    def codes(self, text):
        row = {'subject_tdoc': self.HEADER, 'meeting_id': 'RAN1#999', 'document_entry': {'decisionText': 'Decision: ' + text, 'formalDocumentDecisionParagraphs': 1}}
        return {target: classify_document_decision(row, target)[0] for target in [self.HEADER] + approval_outputs(row['document_entry']['decisionText'])}

    def test_output_clause_after_another_statement_is_read_on_the_output(self):
        cases = {'The draft LS is endorsed. Final LS is approved in R1-9950002.': 'agreed', 'The draft LS is endorsed, final LS is approved in R1-9950002.': 'agreed', 'The draft CR is endorsed & final CR is agreed in R1-9950002.': 'agreed', 'The draft CR is endorsed.and final CR is agreed in R1-9950002 (38.004, CR7006).': 'agreed', 'As per email decision posted on March 9th, the final CR is agreed in R1-9950002.': 'agreed', 'The CR is endorsed. Final CR is agreed as CR7018r1 to 36.003 (Rel-14, F) in R1-9950002.': 'agreed', 'The draft LS is endorsed. Final LS is approved in R1-9950002 with the following updates: x.': 'agreed', 'The draft CR is endorsed. Final CR is agreed in R1-9950002 (TS36.002, Rel-15, CR7022) with the fixture summary field in the header modified to:': 'agreed', 'The draft CR is endorsed. Final CR is agreed in R1-9950002 (38.004, CR7005), assuming the following updates:': 'conditionally_agreed', 'The draft LS is endorsed, assuming "RAN1 meeting" modified to "RAN WG1 meeting". Final LS is approved in R1-9950002.': 'agreed', 'The draft CR is endorsed. Final CR is agreed in principle in R1-9950002.': 'conditionally_agreed'}
        for (text, expected) in cases.items():
            self.assertEqual(self.codes(text), {self.HEADER: 'ambiguous', self.OUTPUT: expected}, text)

    def test_noted_header_and_agreed_output_are_separate_statements(self):
        for text in ['The document is noted and agreed as CR7008 to 36.001 in R1-9950002.', 'The document is noted. Agreed as CR7015 to 36.003 in R1-9950002.']:
            self.assertEqual(self.codes(text), {self.HEADER: 'ambiguous', self.OUTPUT: 'agreed'}, text)

    def test_each_coordinated_clause_settles_its_own_output(self):
        text = 'CR7016r1 to 36.003 is agreed in R1-9950002 and CR7017r1 to 36.003 is agreed in R1-9950003.'
        self.assertEqual(self.codes(text), {self.HEADER: 'ambiguous', self.OUTPUT: 'agreed', self.SECOND: 'agreed'})

    def test_clause_that_does_not_settle_its_output_stays_pending(self):
        for text in ['The CR is endorsed. Final CR to be prepared and agreed as CR7013 to 36.001 in R1-9950002', 'The draft LS is endorsed (assuming RAN4 being deleted from ACTION) and final LS is approved in R1-9950002.', 'The document is noted, agreed in R1-9950002.', 'The draft CR is endorsed. Final CR is agreed in R1-9950002 (38.004, CR7007). Decision is reverted, and therefore R1-9950002 is considered withdrawn.', 'The document is noted, further revised and agreed in R1-9950002. The FFS parts in R1-9950002 are for email discussion.', 'Final LS is approved in R1-9950002, revised post-meeting in R1-9950004 due to a typo.']:
            self.assertEqual(self.codes(text)[self.OUTPUT], 'ambiguous', text)
        text = 'The document is noted and agreed as CR7008 to 36.001 in R1-9950002, then further agreed as rev1 in R1-9950003.'
        self.assertEqual(self.codes(text), {self.HEADER: 'ambiguous', self.OUTPUT: 'ambiguous', self.SECOND: 'ambiguous'})
        text = 'The document is endorsed and final version is approved in R1-9950002, further revised to correct fixture metadata. Finally approved in R1-9950003.'
        self.assertEqual(self.codes(text), {self.HEADER: 'ambiguous', self.OUTPUT: 'ambiguous', self.SECOND: 'agreed'})

class SyntheticDocumentCache(unittest.TestCase):

    def test_reusing_source_bytes_preserves_each_report_meeting(self):
        import document_decision_source as source
        texts = ['R5-9990001 Synthetic title', 'Type: CR', 'Decision: The document was agreed.']
        blocks = [ET.Element(source.W + 'p') for _ in texts]
        with tempfile.TemporaryDirectory() as directory, patch.object(d, 'source_blocks', return_value=(texts, 'synthetic source hash', blocks)):
            root = Path(directory)
            (first, _) = document_decisions({'meeting_id': 'RAN5#991', 'docx_path': 'source.docx'}, root)
            (second, _) = document_decisions({'meeting_id': 'RAN5#992', 'docx_path': 'source.docx'}, root)
        self.assertEqual(first[0]['meeting_id'], 'RAN5#991')
        self.assertEqual(second[0]['meeting_id'], 'RAN5#992')
        self.assertTrue(first[0]['decision_id'].startswith('DOC-991-'))
        self.assertTrue(second[0]['decision_id'].startswith('DOC-992-'))

class ListLineHeaders(SyntheticSourceFixture, unittest.TestCase):
    """A header without Type or Source metadata is accepted on the TDoc list's own title."""
    TEXTS = ['R5-9990001\tFirst listed title\tSource A', 'Decision: CR7003 to 38.001 is agreed.', 'R5-9990002\tA title the list does not carry\tSource B', 'Decision: The document is noted.', 'R5-9990003\tThird listed title\tSource C', 'Decision: The document is noted.']
    LISTED = {'R5-9990001': ('first listed title', '7003', '38.001'), 'R5-9990002': ('second listed title', None, ''), 'R5-9990003': ('third listed title', None, '')}

    def source(self, listed):
        import document_decision_source as source
        blocks = [ET.Element(source.W + 'p') for _ in self.TEXTS]
        self.addCleanup(source._EVENT_CACHE.clear)
        source._EVENT_CACHE.clear()
        with tempfile.TemporaryDirectory() as directory, patch.object(d, 'source_blocks', return_value=(self.TEXTS, 'synthetic list-line hash', blocks)), patch.object(source, '_list_titles', return_value=(listed, 'synthetic list hash')):
            return document_decisions({'meeting_id': 'RAN5#999', 'docx_path': 'source.docx'}, Path(directory))

    def test_listed_title_binds_each_decision_to_its_nearest_header(self):
        (events, stats) = self.source(self.LISTED)
        self.assertEqual([(e['subject_tdoc'], e['body_blocks']) for e in events], [('R5-9990001', [0, 2]), ('R5-9990003', [4, 6])])
        self.assertEqual(stats['listLineHeaders'], 2)
        self.assertEqual(events[0]['document_entry']['listedCR'], {'crNumber': '7003', 'spec': '38.001'})
        self.assertNotIn('listedCR', events[1]['document_entry'])

    def test_noted_document_with_own_cr_agreed_reads_as_agreed(self):
        (own, _) = self.source(self.LISTED)

        def read(text, listed=True):
            entry = {**own[0]['document_entry'], 'decisionText': 'Decision: ' + text}
            if not listed:
                entry.pop('listedCR')
            return classify_document_decision({**own[0], 'document_entry': entry})[::2]
        for text in ['The document is noted and CR7003 to 38.001 is agreed.', 'The document is noted and Rel-15 CR7003 to 38.001 is agreed.', 'The document is noted and shadow CR7003 to 38.001 Rel-16 is agreed.', 'The document is noted and CR7003 cat F to 38.001 (Rel-15) is agreed.', 'The document is noted and CR7003 to Rel-15 38.001 is agreed']:
            self.assertEqual(read(text), ('agreed', 'noted_document_own_CR_descriptor_agreement'), text)
        for text in ['The document is noted and CR7003r1 to 38.001 is agreed.', 'The document is noted and CR7004 to 38.001 is agreed.', 'The document is noted and CR7003 to 38.003 is agreed.', 'The document is noted and CR7003 to 38.001 is agreed in principle.', 'The document is noted and CR7003 to 38.001 is agreed. Cover sheet to be corrected by MCC.', 'The document is noted and agreed as CR7003 to 38.001 in R5-9990009.']:
            self.assertEqual(read(text), ('ambiguous', 'noted_document_CR_agreement_requires_adjudication'), text)
        second = ('ambiguous', 'noted_document_with_second_outcome_requires_adjudication')
        for (text, listed) in [('The document is noted and CR7003 to 38.001 is not agreed.', True), ('The document is noted and the TP is agreed.', True), ('The document is noted and CR7003 to 38.001 is agreed.', False), ('The document is noted and agreed as CR7008 to 36.001 in R5-9990009.', False), ('The document is noted. Agreed as CR7010 to 36.001 in R5-9990009.', False), ('The document is noted, revised in R5-9990009 and agreed as CR7011 to 36.001 in:', False), ('The document is noted. Further revised in R5-9990009.', False), ('The document is noted and LS is agreed.', False), ('The document is noted and the draft CR is endorsed.', False), ('The document (CR7012 to 36.001) is noted and revised in:', False), ('The document (TR38.005 v0.2.1) is noted and endorsed as version 0.3.0 in R5-9990009.', False), ('The document (RAN3 response to RAN1 LS in R5-9990009) is noted. RAN3 has agreed to update its specifications.', False)]:
            self.assertEqual(read(text, listed), second, text)
        self.assertEqual(read('The document (CR7003 to 38.001) is noted and CR7003 to 38.001 is agreed.'), ('agreed', 'noted_document_own_CR_descriptor_agreement'))
        for text in ['The document is noted.', 'The document is noted for information.', 'The document was noted (some proposals to be discussed offline)', 'The document (draft LS) is noted.']:
            self.assertEqual(read(text, listed=False)[0], 'noted', text)

    def test_unlisted_documents_produce_no_event(self):
        (events, stats) = self.source({})
        self.assertEqual(events, [])
        self.assertEqual(stats.get('listLineHeaders', 0), 0)

    def test_named_cr_agreement_requires_the_header_documents_own_cr(self):
        (own, _) = self.source(self.LISTED)
        self.assertEqual(classify_document_decision(own[0])[::2], ('agreed', 'explicit_own_CR_descriptor_agreement'))
        for (number, spec) in [('7004', '38.001'), ('7003', '38.003')]:
            (other, _) = self.source({**self.LISTED, 'R5-9990001': ('first listed title', number, spec)})
            self.assertEqual(classify_document_decision(other[0])[::2], ('ambiguous', 'named_CR_differs_from_header_document'))

    def test_listed_line_quoted_inside_an_open_fielded_entry_starts_no_entry(self):
        texts = ['R5-9990004\tDiscussion paper', 'Type: discussion\t\tFor: Endorsement', 'Abstract:', 'R5-9990001\tFirst listed title\t38.001', 'Decision: The document was noted.', 'R5-9990003\tThird listed title', 'Decision: The document was agreed.']
        with patch.object(self, 'TEXTS', texts):
            (events, stats) = self.source(self.LISTED)
        self.assertEqual([(e['subject_tdoc'], e['body_blocks']) for e in events], [('R5-9990004', [0, 5]), ('R5-9990003', [5, 7])])
        self.assertEqual(stats['listLineHeaders'], 1)

    def status_events(self, texts, listed=None):
        with patch.object(self, 'TEXTS', texts):
            return self.source(listed or self.LISTED)[0]

    def test_label_less_status_lines_are_fields_of_list_line_entries_only(self):
        events = self.status_events(['R5-9990001\tFirst listed title\tSource A', '=>\tThe CR is agreed', 'R5-9990003\tThird listed title\tSource C', '[218] Noted', 'R5-9990004\tFielded paper', 'Type: discussion\t\tFor: Endorsement', 'Noted'])
        self.assertEqual([(e['subject_tdoc'], classify_document_decision(e)[0]) for e in events], [('R5-9990001', 'agreed'), ('R5-9990003', 'noted')])

    def test_caption_lines_and_cr_subject_on_non_cr_header_are_not_dispositions(self):
        events = self.status_events(['R5-9990003\tThird listed title\tSource C', 'Withdrawn contributions:', '=> Not pursued CRs:', '=> The CR is endorsed'])
        self.assertEqual([classify_document_decision(e)[::2] for e in events], [('ambiguous', 'CR_subject_on_header_not_listed_as_CR')])

    def test_bare_status_word_after_discussion_binds_only_in_a_cr_entry(self):
        (cr, paper) = self.status_events(['R5-9990001\tFirst listed title\tSource A', 'Company X asks about the release.', 'Agreed', 'R5-9990003\tThird listed title\tSource C', 'Proposal 1: use option A.', 'Agreed'])
        self.assertEqual(classify_document_decision(cr)[0], 'agreed')
        self.assertEqual(classify_document_decision(paper)[::2], ('ambiguous', 'bare_status_line_after_discussion_in_non_CR_entry'))
        (marked, adjacent) = self.status_events(['R5-9990003\tThird listed title\tSource C', 'Proposal 1: use option A.', '=> Noted', 'R5-9990002\tSecond listed title\tSource B', 'Noted'])
        self.assertEqual([classify_document_decision(e)[0] for e in (marked, adjacent)], ['noted', 'noted'])

    def test_bare_status_word_after_an_empty_paragraph_names_no_document(self):
        (detached, marked) = self.status_events(['R5-9990001\tFirst listed title\tSource A', '', 'Not treated.', 'R5-9990003\tThird listed title\tSource C', '', '=> Noted'])
        self.assertEqual(classify_document_decision(detached)[::2], ('ambiguous', 'bare_status_line_detached_by_empty_paragraph'))
        self.assertEqual(classify_document_decision(marked)[0], 'noted')

    def test_named_cr_sentence_forms(self):
        from document_decision_source import named_cr_agreement
        self.assertEqual(named_cr_agreement('As per email decision posted on March 9th, CR7003 to 38.001 is agreed.'), ('38.001', 7003))
        for text in ['The document is noted and CR7014r1 to 36.003 is agreed.', 'CR7003 to 38.001 is agreed in principle.', 'CR7003 to 38.001 and CR7004 to 38.003 are agreed.']:
            self.assertIsNone(named_cr_agreement(text), text)

    def test_actual_ran1_group_not_treated_line_stays_pending(self):
        (root, report) = self.fixture(['R1-990001 Synthetic group entry', '', 'Not treated.'], 'RAN1#999')
        with patch.object(source, '_list_titles', return_value=({'R1-990001': ('synthetic group entry', None, '')}, 'synthetic group list')):
            (events, _) = document_decisions(report, root)
        self.assertEqual(len(events), 1)
        line = events[0]
        self.assertEqual(line['document_entry']['decisionText'], 'Not treated.')
        self.assertEqual(classify_document_decision(line)[::2], ('ambiguous', 'bare_status_line_detached_by_empty_paragraph'))

    def test_actual_ran5_quoted_cr_list_keeps_the_decision_with_its_discussion_paper(self):
        texts = ['R5-9990004 Discussion paper', 'Type: discussion', 'Abstract:', 'R5-9990001 First listed title', 'Decision: The document was noted.']
        with patch.object(self, 'TEXTS', texts):
            (events, _) = self.source(self.LISTED)
        self.assertEqual({e['subject_tdoc'] for e in events if e['document_entry']['decisionBlock'] == 4}, {'R5-9990004'})
        self.assertEqual(classify_document_decision(events[0])[0], 'noted')

    def test_actual_ran1_email_decision_names_its_own_cr(self):
        (root, report) = self.fixture(['R1-990001 Synthetic email entry', 'Decision: As per email decision posted on March 9th, CR0001 to 38.331 is agreed.', 'Annex B: List of CRs agreed at RAN1 #999', [HEADER, row('R1-990001')]], 'RAN1#999')
        listed = {'R1-990001': ('synthetic email entry', '0001', '38.331')}
        with patch.object(source, '_list_titles', return_value=(listed, 'synthetic email list')):
            (events, _) = document_decisions(report, root)
        found = [e for e in events if e['subject_tdoc'] == 'R1-990001']
        self.assertEqual(sorted((e['document_entry'].get('sourceKind') == 'annex_cr_table_row' for e in found)), [False, True])
        rows = [e for e in found if e['document_entry'].get('sourceKind') != 'annex_cr_table_row']
        self.assertEqual(rows[0]['document_entry']['listedCR'], {'crNumber': '0001', 'spec': '38.331'})
        self.assertEqual(classify_document_decision(rows[0])[0], 'agreed')

    def test_actual_ran4_decision_moves_from_the_preceding_document_to_its_own_header(self):
        (root, report) = self.fixture(['R4-990001 First synthetic header', 'Decision: The document was noted.', 'R4-990002 Second synthetic header', 'Decision: The document was agreed.'], 'RAN4#999')
        listed = {'R4-990001': ('first synthetic header', None, ''), 'R4-990002': ('second synthetic header', None, '')}
        with patch.object(source, '_list_titles', return_value=(listed, 'synthetic boundary list')):
            (events, _) = document_decisions(report, root)
        self.assertEqual({e['subject_tdoc'] for e in events if e['document_entry']['decisionBlock'] == 3}, {'R4-990002'})
        self.assertEqual([classify_document_decision(e)[0] for e in events], ['noted', 'agreed'])

class ActualDocumentEntries(SyntheticSourceFixture, unittest.TestCase):

    def test_discussion_document_citations_do_not_cut_entry(self):
        (root, report) = self.fixture(['R5-990001 Synthetic first entry', 'Type: CR', 'Discussion: related identifier R4-990001 is mentioned for context.', 'Decision: The document was agreed.', 'R5-990002 Synthetic second entry', 'Type: CR', 'Decision: The document was revised.'], 'RAN5#999')
        (events, stats) = document_decisions(report, root)
        self.assertEqual(stats['checkedDocumentEntries'], 2)
        self.assertEqual(events[0]['document_entry']['entryBoundaryEnd'], 4)
        self.assertIn('R4-990001', events[0]['content'])
        self.assertEqual([classify_document_decision(e)[0] for e in events], ['agreed', 'revised'])

    def test_actual_approved_as_revises_checked_predecessor(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (root, report) = self.fixture(['R5-990001 Synthetic predecessor', 'Type: CR', 'Decision: The document was approved as R5-990002.'], 'RAN5#999')
        (events, _) = document_decisions(report, root)
        self.assertEqual(events[0]['referenced_tdocs'], ['R5-990001', 'R5-990002'])
        self.assertEqual(classify_document_decision(events[0])[0], 'revised')
        self.assertEqual(classify_document_decision(events[0], 'R5-990002')[0], 'agreed')
        self.assertNotEqual(classify_document_decision(events[0], 'R5-990003')[0], 'agreed')

    def test_actual_legacy_and_technical_decisions_keep_scope(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (root, report) = self.fixture(['R5-990001 Synthetic legacy entry\nSource: Example company\n38.331 CR 0001', 'Decision: 1.1 and 1.2 shall be merged.', 'Decision: The document was revised.'], 'RAN5#999')
        (events, _) = document_decisions(report, root)
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]['document_entry']['documentType'], 'CR')
        self.assertEqual(events[0]['document_entry']['formalDocumentDecisionParagraphs'], 1)
        self.assertEqual([classify_document_decision(e)[0] for e in events], ['ambiguous', 'revised'])

class ActualQualifiedRevisionOutputs(SyntheticSourceFixture, unittest.TestCase):
    """Qualifier regressions use generated entries with independent output identities."""

    def test_header_is_revised_and_output_carries_the_approval(self):
        cases = [('Agreed in principle in R2-990002', 'conditionally_agreed'), ('Agreed-in-principle in R2-990002', 'conditionally_agreed'), ('Agreed (in principle) in R2-990002', 'conditionally_agreed'), ('Agreed in principle unseen in R2-990002', 'conditionally_agreed'), ('Agreed with these changes as R2-990002', 'agreed'), ('Agreed with this change as R2-990002', 'agreed'), ('Agreed unseen in R2-990002', 'agreed'), ('Agreed without the second change in R2-990002', 'agreed')]
        for (text, expected) in cases:
            with self.subTest(text=text):
                item = self.entry('=>\t' + text)
                self.assertEqual(item['referenced_tdocs'], ['R2-990001', 'R2-990002'])
                self.assertEqual(classify_document_decision(item)[0], 'revised')
                self.assertEqual(classify_document_decision(item, 'R2-990002')[0], expected)

    def test_running_CR_inclusion_stays_pending(self):
        item = self.entry('=>\tAgreed to be included in the running CR')
        self.assertEqual(item['document_entry']['decisionText'], '=>\tAgreed to be included in the running CR')
        self.assertEqual(classify_document_decision(item)[::2], ('ambiguous', INCORPORATION_RULE))

class ActualApprovalObjects(SyntheticSourceFixture, unittest.TestCase):
    """Generated entries distinguish a text proposal, another number, and whole-document approval."""

    def test_each_entry_keeps_its_approval_object(self):
        cases = [('Decision: Agreed TP and editor will reflect it', 'partially_agreed', 'document_TP_object_approval'), ('=>\tAgreed R2-990003', 'ambiguous', 'approval_of_another_number_without_relation'), ('Agreed, merge with rapporteur CR', 'ambiguous', INCORPORATION_RULE), ('Decision: The document was Agreed (To be included in the baseline).', 'ambiguous', INCORPORATION_RULE), ('=>\tAgreed in principel', 'conditionally_agreed', 'checked_document_decision_field:explicit_target_predicate'), ('=>\tThe CR is agreed in principle R2-990003 with fixture analysis added', 'ambiguous', 'approval_of_another_number_without_relation')]
        for (text, code, rule) in cases:
            with self.subTest(text=text):
                item = self.entry(text, cr=('0001', '38.331'))
                self.assertEqual(item['document_entry']['decisionText'], text)
                self.assertEqual(item['referenced_tdocs'], ['R2-990001'])
                self.assertEqual(classify_document_decision(item)[::2], (code, rule))

class ActualCoordinatedRevisionOutput(SyntheticSourceFixture, unittest.TestCase):
    """A baseline agreement plus a revision names no settled disposition for the new output."""

    def test_header_is_revised_and_output_is_not_disposed_here(self):
        text = '=>\tThe CR is agreed as a baseline and revised in R2-990002'
        item = self.entry(text, cr=('0001', '38.331'))
        self.assertEqual(item['document_entry']['decisionText'], text)
        self.assertEqual(classify_document_decision(item)[::2], ('revised', 'checked_document_decision_field:explicit_target_coordinated_revision_output'))
        self.assertEqual(classify_document_decision(item, 'R2-990002')[0], 'ambiguous')

class ActualOutputClauses(SyntheticSourceFixture, unittest.TestCase):
    """Generated fields keep the header and each approved or pending output separate."""

    def test_each_output_is_read_from_its_own_clause(self):
        cases = [('The draft LS is endorsed. Final LS is approved in R1-990002.', {'R1-990001': 'ambiguous', 'R1-990002': 'agreed'}), ('The draft CR is endorsed & final CR is agreed in R1-990002.', {'R1-990001': 'ambiguous', 'R1-990002': 'agreed'}), ('The draft CR is endorsed. Final CR is agreed in principle in R1-990002.', {'R1-990001': 'ambiguous', 'R1-990002': 'conditionally_agreed'}), ('The CR is endorsed. Final CR to be prepared and agreed in R1-990002.', {'R1-990001': 'ambiguous', 'R1-990002': 'ambiguous'}), ('The document is endorsed and final version is approved in R1-990002, further revised to correct fixture metadata. Finally approved in R1-990003.', {'R1-990001': 'ambiguous', 'R1-990002': 'ambiguous', 'R1-990003': 'agreed'}), ('The document was revised. Final version is agreed in R1-990002.', {'R1-990001': 'revised', 'R1-990002': 'agreed'})]
        for (text, expected) in cases:
            with self.subTest(text=text):
                item = self.entry('Decision: ' + text, target='R1-990001', formal=True)
                self.assertEqual(item['referenced_tdocs'], list(expected))
                self.assertEqual({target: classify_document_decision(item, target)[0] for target in expected}, expected)

class ActualAnnexRows(SyntheticSourceFixture, unittest.TestCase):

    def test_actual_ran2_target_has_its_exact_row_without_approving_its_neighbor(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (root, _, events, stats) = self.annex()
        self.assertEqual(len(events), 2)
        entry = events[0]
        self.assertEqual(entry['document_entry']['annexTable']['acceptedRow'], 1)
        self.assertEqual(classify_document_decision(entry)[0], 'agreed')
        self.assertEqual(entry['document_entry']['sourceFields'], {'title': 'Synthetic row A', 'spec': '38.331', 'crNumber': '0001', 'crRevision': None, 'release': 'Rel-17'})
        self.assertEqual(len(stats['annexUnboundRows']), 1)
        evidence = annex_source_evidence(entry, root)
        self.assertIn('table block 1 row 1;', evidence['locator'])
        self.assertNotIn('Synthetic row B', evidence['quote'])
        self.assertEqual(entry['referenced_tdocs'], ['R2-990001'])
        self.assertEqual(classify_document_decision(entry, 'R2-990002')[0], 'ambiguous')

    def test_actual_principle_footer_cannot_become_whole_approval(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (root, _, events, _) = self.annex(['Annex A: List of agreed CRs', [HEADER, row(), row('R2-990002')], '2 CRs agreed in principle.'])
        self.assertEqual(len(events), 2)
        self.assertEqual({classify_document_decision(e)[0] for e in events}, {'ambiguous'})
        self.assertTrue(all(('agreed in principle' in e['content'] for e in events)))
        annex_source_evidence(events[0], root)

    def test_source_event_total_includes_annex_without_inventing_headers(self):
        (root, report, _, _) = self.annex()
        (events, stats) = document_decisions(report, root)
        self.assertEqual(stats['sourceDecisionEvents'], len(events))
        self.assertEqual(stats['annexSourceRowEvents'], 2)
        self.assertEqual(stats['sourceDecisionEvents'], stats['headerDecisionEvents'] + 2)
        self.assertEqual(stats['explicitCREvents'], stats['headerExplicitCREvents'] + 2)
        self.assertEqual(stats['checkedHeaders'], 0)

    def test_actual_separate_agreed_and_draft_lists_keep_their_own_scope(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (_, _, events, stats) = self.annex(['Annex A: List of agreed CRs', 'Agreed CRs', [HEADER, row()], 'In principle agreed draftCRs', [HEADER, row('R2-990002'), row('', 'Synthetic unbound row')]])
        agreed = [e for e in events if classify_document_decision(e)[0] == 'agreed']
        pending = [e for e in events if classify_document_decision(e)[0] == 'ambiguous']
        self.assertEqual([e['subject_tdoc'] for e in agreed], ['R2-990001'])
        self.assertEqual([e['subject_tdoc'] for e in pending], ['R2-990002'])
        self.assertEqual(len(stats['annexUnboundRows']), 1)
        self.assertNotIn('In principle agreed draftCRs', agreed[0]['content'])
        self.assertNotEqual(agreed[0]['document_entry']['annexTable']['tableBlock'], pending[0]['document_entry']['annexTable']['tableBlock'])

    def test_actual_mixed_table_uses_wg_column_and_does_not_dispose_remarks_ids(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (root, _, events, stats) = self.annex(['Annex A: List of agreed CRs', [MIXED_HEADER, mixed_row(remarks='Related R2-990099'), mixed_row('R1-990003', remarks='Related R2-990098'), mixed_row('R2-990002', 'endorsed'), mixed_row('R2-990003', 'endorsed')]])
        self.assertEqual(len(events), 3)
        self.assertEqual(len(stats['annexUnboundRows']), 1)
        self.assertEqual(events[0]['document_entry']['annexTable']['targetColumn'], 5)
        self.assertEqual(events[0]['referenced_tdocs'], ['R2-990001'])
        self.assertNotIn('R2-990099', {e['subject_tdoc'] for e in events})
        self.assertEqual(sum((classify_document_decision(e)[0] == 'endorsed' for e in events)), 2)
        annex_source_evidence(events[0], root)

    def test_actual_wg_agreement_does_not_take_tsg_approval_status(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (_, _, events, _) = self.annex(['Annex A: List of agreed CRs', [MIXED_HEADER, mixed_row(status='agreed')]])
        self.assertEqual(classify_document_decision(events[0])[0], 'agreed')
        status = events[0]['document_entry']['annexTable']['statusSource']
        self.assertEqual(status['kind'], 'explicit_WG_status_cell')
        self.assertEqual(status['column'], 9)
        (_, _, pending, _) = self.annex(['Annex A: List of agreed CRs', [MIXED_HEADER, mixed_row(status='pending')]])
        self.assertEqual(classify_document_decision(pending[0])[0], 'ambiguous')

    def test_actual_endorsed_neighbor_table_cannot_inherit_agreed_caption(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (_, _, events, _) = self.annex(['Annex A: List of agreed CRs', [HEADER, row()], 'Endorsed CRs', [HEADER, row('R2-990002')]])
        self.assertEqual([classify_document_decision(e)[0] for e in events], ['agreed', 'endorsed'])

    def test_row_header_scope_field_and_source_sha_tampering_are_rejected(self):  # Synthetic DOCX input; the historical regression name remains stable.
        (root, _, events, _) = self.annex()
        mutations = [lambda e: e['document_entry']['annexTable']['rowCells'].__setitem__(0, 'R2-990009'), lambda e: e['document_entry']['annexTable']['headerCells'].__setitem__(0, 'RAN Tdoc'), lambda e: e['document_entry']['annexTable']['governingContext'][0].__setitem__('text', 'Synthetic changed scope'), lambda e: e['document_entry']['annexTable'].__setitem__('sourceSha256', '0' * 64), lambda e: e['document_entry']['sourceFields'].__setitem__('crRevision', '9')]
        for mutate in mutations:
            with self.subTest(mutation=mutations.index(mutate)):
                entry = copy.deepcopy(events[0])
                mutate(entry)
                with self.assertRaises(ValueError):
                    annex_source_evidence(entry, root)
        with (root / 'synthetic.docx').open('ab') as target:
            target.write(b'synthetic-byte-drift')
        with self.assertRaisesRegex(ValueError, 'bytes changed'):
            annex_source_evidence(events[0], root)

    def test_wgs_without_annex_column_names_keep_their_existing_source_production(self):
        for wg in ('RAN3', 'RAN4', 'RAN5'):
            self.assertEqual(annex_cr_table_events({'meeting_id': wg + '#999'}), ([], {}))

    def test_generated_event_cannot_mutate_cached_source_truth(self):
        (root, report, events, _) = self.annex()
        entry = events[0]
        (old, replacement) = (entry['subject_tdoc'], 'R2-9999999')
        entry['subject_tdoc'] = replacement
        entry['referenced_tdocs'] = [replacement]
        entry['decision_id'] = entry['decision_id'].replace(old, replacement)
        entry['content'] = entry['content'].replace(old, replacement)
        entry['document_entry']['decisionText'] = entry['document_entry']['decisionText'].replace(old, replacement)
        entry['document_entry']['annexTable']['rowCells'][0] = replacement
        with self.assertRaisesRegex(ValueError, 'changed'):
            annex_source_evidence(entry, root)
        (fresh, _) = annex_cr_table_events(report, root)
        self.assertEqual(fresh[0]['subject_tdoc'], old)
        annex_source_evidence(fresh[0], root)

    def test_global_principle_footer_takes_priority_over_wg_agreed_cell(self):
        (root, _, events, _) = self.annex(['Annex A: List of agreed CRs', [MIXED_HEADER, mixed_row(status='agreed')], '1 CR agreed in principle.'])
        self.assertEqual(len(events), 1)
        self.assertEqual(classify_document_decision(events[0])[0], 'ambiguous')
        self.assertEqual(events[0]['document_entry']['annexTable']['statusSource']['kind'], 'in_principle_table_scope')
        annex_source_evidence(events[0], root)

    def test_ran1_heading_and_lead_in_paragraph_set_each_table_scope(self):
        cases = [('agreed', [], 'agreed', 1), ('endorsed', [], 'endorsed', 1), ('agreed', ['Endorsed CRs'], 'endorsed', 2), ('agreed', ['The following CRs are endorsed.'], 'endorsed', 2), ('agreed', ['The following CRs (although agreed) require a fixture note.'], 'agreed', 2)]
        for (title_scope, lead_in, expected, context) in cases:
            with self.subTest(title_scope=title_scope, lead_in=lead_in):
                (root, report) = self.fixture(['Annex B: List of CRs ' + title_scope + ' at RAN1 #999', *lead_in, [HEADER, row('R1-990001')]], 'RAN1#999')
                (events, _) = annex_cr_table_events(report, root)
                self.assertEqual(len(events), 1)
                item = events[0]
                table = item['document_entry']['annexTable']
                self.assertEqual((table['tableScope'], len(table['governingContext'])), (expected, context))
                self.assertEqual(classify_document_decision(item)[0], expected)
                self.assertTrue(annex_source_evidence(item, root)['subjectChecked'])
                self.assertRegex(table['governingContext'][0]['text'], '^Annex B: List of (draft )?CRs (agreed|endorsed) at RAN1 #')

    def test_ran1_rows_bind_only_a_written_ran1_document_number(self):
        (root, report) = self.fixture(['Annex B: List of CRs agreed at RAN1 #999', [HEADER, row('R1-990001'), row('R2-990001'), row('R1-990002')]], 'RAN1#999')
        (events, stats) = annex_cr_table_events(report, root)
        self.assertEqual(len(events), 2)
        self.assertEqual(len(stats['annexUnboundRows']), 1)
        for item in events:
            self.assertRegex(item['subject_tdoc'], '^R1-\\d{6,8}$')
            self.assertIn(item['subject_tdoc'], item['document_entry']['annexTable']['rowCells'])
            annex_source_evidence(item, root)
if __name__ == '__main__':
    unittest.main()
