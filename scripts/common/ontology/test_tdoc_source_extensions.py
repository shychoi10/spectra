#!/usr/bin/env python3
"""test_tdoc_source_extensions.py — native CR text projection regressions.

Spec: Phase-4 Reason/Summary/Consequences source ownership and full preimage guards.
Ontology: source-form text independent of disposition and source-document class.
Cycle: own-source fixtures → native reparse → minimal canonical/live projection.
배경: restored CR inputs retain their semantic form fields in every maintained view.
사용: python3 -m unittest discover -s scripts/common/ontology -p test_tdoc_source_extensions.py.
LLM 호출: none. Local temporary fixtures only.
"""
import copy
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/tsg/RAN/formal/common'))
import reconcile_tdoc_source_extensions as c


class SourceExtensionTests(unittest.TestCase):
    def test_canonical_projection_keeps_unknown_fields_edges_order_and_source_status(self):
        document={'@context':{'tdoc':'bound namespace'},'unknown':[9], '@graph':[
            {'@id':'tdoc:R4-existing','@type':'tdoc:CR','unknown':{'keep':True},'belongsToCRPack':'old'}]}
        before=copy.deepcopy(document)
        properties={'tdoc:R4-existing':{'reasonForChange':'Actual source reason'},
                    'tdoc:R4-new':{'summaryOfChange':'Actual summary'}}
        after=c.project_extensions(document,properties)
        self.assertEqual(document,before)
        self.assertEqual(after['@context'],document['@context'])
        self.assertEqual(after['unknown'],[9])
        self.assertEqual(after['@graph'][0]['belongsToCRPack'],'old')
        self.assertEqual(after['@graph'][0]['unknown'],{'keep':True})
        self.assertNotIn('evidenceStatus',after['@graph'][1])
        self.assertEqual(c.project_extensions(after,properties),after)

    def test_existing_text_or_class_conflict_is_rejected(self):
        for row in [{'@id':'tdoc:x','@type':'tdoc:CR','tdoc:reasonForChange':'Other source'},
                    {'@id':'tdoc:x','@type':'tdoc:Section'}]:
            with self.subTest(row=row),self.assertRaises(ValueError):
                c.project_extensions({'@graph':[row]},{'tdoc:x':{'reasonForChange':'Actual reason'}})

    def test_native_reparse_requires_matching_source_text_and_explicit_no_pack(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'own.docx';p.write_bytes(b'unchanged source bytes')
            record=dict(tdoc_number='R4-own',source_path='own.docx',reason_for_change='Actual reason',
                        summary_of_change='Actual summary',consequences_if_not_approved=None,release='Rel-18',errors=[])
            calls=[]
            parsed=SimpleNamespace(**record)
            def parse(path,release,*,source_pack_id=None):
                calls.append((path,release,source_pack_id));return parsed
            parser=SimpleNamespace(parse_cr_document=parse)
            got=c.source_properties([record],['R4-own'],{'own.docx':c.sha(p)},root,parser)
            self.assertEqual(calls,[(p,'Rel-18','')])
            self.assertEqual(got,{'tdoc:R4-own':{'reasonForChange':'Actual reason','summaryOfChange':'Actual summary'}})
            parsed.summary_of_change='A different retained source'
            with self.assertRaises(ValueError):c.source_properties([record],['R4-own'],{'own.docx':c.sha(p)},root,parser)
            with self.assertRaises(ValueError):c.source_properties([record],['R4-own'],{},root)

    def test_expected_committed_state_preserves_full_node_and_edge_preimage(self):
        before={'nodes':[{'elementId':'stable','labels':['CR','Tdoc'],
            'properties':{'id':'tdoc:x','unknown':[1]}}], 'edges':[{'id':'original edge','properties':{'x':2}}]}
        original=copy.deepcopy(before)
        after=c.expected_live(before,{'tdoc:x':{'summaryOfChange':'Actual source'}})
        self.assertEqual(before,original)
        self.assertEqual(after['edges'],before['edges'])
        self.assertEqual(after['nodes'][0]['properties']['unknown'],[1])
        self.assertEqual(after['nodes'][0]['properties']['summaryOfChange'],'Actual source')


if __name__=='__main__':unittest.main()
