#!/usr/bin/env python3
"""test_procedure_evidence.py — edition-bound source-unit classification.

Spec: operations rulebook §3–4; ontology/config/procedure_source_assessments.json.
Ontology: individual action plans retain their assessed source unit and edition.
Cycle: current canonical source bundles → assessment receipt → extractor.
배경: 현행 표시 본문과 동결된 과거 source snapshot의 세대를 구분한다.
사용: unittest discover -s scripts/common/ontology -p test_procedure_evidence.py.
LLM 호출: 없음. No DB or model calls.
"""
import collections
import copy
import json
import unittest
from unittest.mock import patch

from procedure_evidence import ROOT, MANIFEST, assess_source_units, unit_key
import entity_loader_common as common


class ProcedureEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST.read_text())
        cls.canonical = {}
        for wg in common.RAN_CONFIGS:
            root = ROOT / 'vectordb/parsed/ts' / wg
            plan = json.loads((root / 'release-aware/release_groups.json').read_text())
            releases = {(g['spec'], g['sectionNumber']): g['releases']
                        for g in plan['latest_groups']}
            reviewed = {unit_key(e) for e in cls.manifest['assessments'] if e['wg'] == wg}
            rows = []
            for spec, meta in plan['specs'].items():
                document = json.loads((root / spec / 'chunks.json').read_text())
                for chunk in document['chunks']:
                    row = dict(chunk, specReleases=releases.get(
                        (spec, chunk['sectionNumber']), [meta['newest']]))
                    if unit_key(row) in reviewed:
                        rows.append(row)
            for group in plan['embed_groups']:
                for chunk in group['chunks']:
                    row = dict(chunk, specReleases=group['releases'])
                    if unit_key(row) in reviewed:
                        rows.append(row)
            cls.canonical[wg] = rows

    def payloads(self,wg):
        return self.canonical[wg]

    def test_all_current_source_units_match_their_exact_semantic_receipts(self):
        counts=collections.Counter()
        for wg in common.RAN_CONFIGS:
            units=list(assess_source_units(self.payloads(wg),wg))
            self.assertTrue(all(u['unitKind'] != 'pending' for u in units))
            counts.update(u['unitKind'] for u in units if u['assessment'])
        self.assertEqual(counts['individual_protocol_procedure'],166)
        self.assertEqual(sum(counts.values()),234)
        self.assertEqual(counts['message_definition'],44)
        self.assertEqual(counts['information_element_definition'],6)

    def test_legacy_rel16_plan_is_preserved_and_different_rel19_header_is_not_a_plan(self):
        with patch.object(common,'iter_qdrant_points',return_value=iter(self.payloads('RAN1'))):
            rows=list(common.extract_procedures(None,'ran1_ts_sections',{'38.213','38.214'}))
        found=[r for r in rows if r.spec_number=='38.213' and r.section_number=='16.3']
        self.assertEqual(len(found),1)
        self.assertEqual(found[0].procedure_name,'UE procedure for reporting HARQ-ACK on sidelink')
        self.assertEqual(found[0].section_id,'38.213-Rel-16-16.3')
        self.assertIsNone(found[0].release)  # source snapshot does not assert first introduction.

    def test_changed_body_does_not_reuse_old_semantic_classification(self):
        payloads=copy.deepcopy(self.payloads('RAN1'))
        for p in payloads:
            if p['sectionNumber']=='16.3' and 'sidelink' in p['sectionTitle']:
                p['text']='This clause is now a message format definition.'
        found=[u for u in assess_source_units(payloads,'RAN1') if u['key'][1]=='16.3' and 'sidelink' in u['key'][2]]
        self.assertEqual(found[0]['unitKind'],'pending')

    def test_criticality_handling_is_retained_when_source_defines_conditional_node_actions(self):
        units=list(assess_source_units(self.payloads('RAN3'),'RAN3'))
        found=[u for u in units if u['key'][0]=='38.413' and u['key'][1] in ('10.3.4.1','10.3.4.2')]
        self.assertEqual(len(found),2)
        self.assertTrue(all(u['unitKind']=='individual_protocol_procedure' for u in found))


if __name__=='__main__':
    unittest.main()
