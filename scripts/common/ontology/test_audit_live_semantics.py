#!/usr/bin/env python3
"""test_audit_live_semantics.py — verify inherited class disjointness checks.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: actual core declarations → asserted label groups → disjointness verdict.
배경: inherited incompatibility and valid superclass/subclass pairs need distinct verdicts.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_audit_live_semantics.py
LLM 호출: 없음. Local RDF graphs are checked without database access.
"""
from pathlib import Path
import sys
import unittest

from rdflib import Graph, Namespace, RDFS

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_live_semantics import disjoint_type_violations

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
T = Namespace('https://w3id.org/spectra#')


class ActualClassSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.schema = Graph().parse(ROOT / 'ontology/schema/tdoc-ontology.ttl')

    def test_source_unit_cannot_also_be_a_procedure(self):
        actual = disjoint_type_violations(self.schema, [dict(labels=['SourceUnit', 'Procedure'], nodes=7)])
        self.assertEqual(len(actual), 1)
        self.assertEqual(actual[0]['nodes'], 7)

    def test_inherited_disjointness_is_still_checked(self):
        self.schema.add((T.ProcedureSubtype, RDFS.subClassOf, T.Procedure))
        self.schema.add((T.SourceSubtype, RDFS.subClassOf, T.SourceUnit))
        self.assertEqual(len(disjoint_type_violations(self.schema,
                         [dict(labels=['ProcedureSubtype', 'SourceSubtype'], nodes=1)])), 1)

    def test_tdoc_and_its_cr_subclass_are_compatible(self):
        self.assertEqual(disjoint_type_violations(self.schema,
                         [dict(labels=['Tdoc', 'CR'], nodes=1)]), [])


if __name__ == '__main__':
    unittest.main()
