#!/usr/bin/env python3
"""test_schema_extension.py — exercise a personal property/relation extension.

Spec: docs/common/process/internal_ontology_guide.md, 사용자 속성·관계 확장하기.
Ontology: a temporary additive extension of the current core schema and shapes.
Cycle: schema → JSON-LD → RDF projection → positive/negative SHACL fixtures.
배경: a new relation must remain an IRI and keep a real, identified target.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_schema_extension.py -v
LLM 호출: 없음. Network, DB writes and production schema changes: none.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pyshacl import validate
from rdflib import Graph, Literal, Namespace, RDF, XSD

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
from ontology import jsonld_context, rdf_mapping  # noqa: E402

T = Namespace('https://w3id.org/spectra#')
PREFIX = '''@prefix tdoc: <https://w3id.org/spectra#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
'''
ADDITIONS = '''
tdoc:engineeringTag a owl:DatatypeProperty ; rdfs:domain tdoc:Tdoc ;
    rdfs:range xsd:string ; rdfs:label "engineering tag"@en .
tdoc:reviewDependsOn a owl:ObjectProperty ; rdfs:domain tdoc:Tdoc ;
    rdfs:range tdoc:Tdoc ; rdfs:label "review depends on"@en .
'''
SHAPES = '''
tdoc:EngineeringReviewShape a sh:NodeShape ; sh:targetClass tdoc:Tdoc ;
    sh:property [ sh:path tdoc:engineeringTag ; sh:datatype xsd:string ; sh:maxCount 1 ] ;
    sh:property [ sh:path tdoc:reviewDependsOn ; sh:nodeKind sh:IRI ; sh:class tdoc:Tdoc ;
        sh:node [ sh:property [ sh:path tdoc:tdocNumber ; sh:minCount 1 ;
            sh:maxCount 1 ; sh:datatype xsd:string ] ] ] ;
    sh:sparql [ sh:message "A review dependency must identify another document." ;
        sh:select "SELECT $this WHERE { $this <https://w3id.org/spectra#reviewDependsOn> $this }" ] .
'''


class SchemaExtensionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='spectra-schema-extension-')
        self.addCleanup(temporary.cleanup)
        self.schema_path = Path(temporary.name) / 'extended.ttl'
        self.schema_path.write_text(
            (ROOT / 'ontology/schema/tdoc-ontology.ttl').read_text() + '\n' + PREFIX + ADDITIONS,
            encoding='utf-8')
        self.schema = Graph().parse(self.schema_path, format='turtle')
        self.shapes = Graph().parse(ROOT / 'ontology/schema/tdoc-ontology-shapes.ttl', format='turtle')
        self.shapes.parse(data=PREFIX + SHAPES, format='turtle')
        self.document = {'@graph': [
            {'@id': 'tdoc:R1-fixture-A', '@type': 'Tdoc', 'tdoc:tdocNumber': 'R1-fixture-A',
             'engineeringTag': 'beam-management', 'reviewDependsOn': ['tdoc:R1-fixture-B']},
            {'@id': 'tdoc:R1-fixture-B', '@type': 'Tdoc', 'tdoc:tdocNumber': 'R1-fixture-B'},
        ]}

    def graph(self, document):
        bound = jsonld_context.canonical_document(document, schema_path=self.schema_path)
        return jsonld_context.require_core_rdf_targets(bound)

    def conforms(self, document):
        conform, _, report = validate(
            self.graph(document), shacl_graph=self.shapes, ont_graph=self.schema,
            inference='rdfs', do_owl_imports=False,
        )
        return bool(conform), str(report)

    def test_schema_controls_literal_and_relationship_kinds(self):
        graph = self.graph(self.document)
        self.assertIn((T['R1-fixture-A'], T.engineeringTag, Literal('beam-management', datatype=XSD.string)), graph)
        self.assertIn((T['R1-fixture-A'], T.reviewDependsOn, T['R1-fixture-B']), graph)
        self.assertEqual(list(graph.objects(T['R1-fixture-A'], RDF.type)), [T.Tdoc])
        self.assertTrue(self.conforms(self.document)[0])

    def test_graph_projection_uses_the_same_declared_predicates(self):
        with patch.object(jsonld_context, 'SCHEMA_PATH', self.schema_path):
            graph = Graph()
            source, _ = rdf_mapping.add_node(graph, 'RAN1', ['Tdoc'],
                {'id': 'tdoc:R1-fixture-A', 'tdocNumber': 'R1-fixture-A',
                 'engineeringTag': 'beam-management'})
            target, _ = rdf_mapping.add_node(graph, 'RAN1', ['Tdoc'],
                {'id': 'tdoc:R1-fixture-B', 'tdocNumber': 'R1-fixture-B'})
            predicate = rdf_mapping.core_relationship_predicate('REVIEW_DEPENDS_ON')
            graph.add((source, predicate, target))
            self.assertEqual(predicate, T.reviewDependsOn)
            # The projection uses RDF 1.1 simple strings; JSON-LD's explicit
            # xsd:string representation has the same SHACL datatype.
            self.assertIn((source, T.engineeringTag, Literal('beam-management')), graph)
            conform, _, report = validate(graph, shacl_graph=self.shapes, ont_graph=self.schema,
                inference='rdfs', do_owl_imports=False)
            self.assertTrue(conform, str(report))

    def test_multiple_tags_and_wrong_datatype_fail(self):
        for value in (['beam-management', 'mobility'],
                      {'@value': 7, '@type': str(XSD.integer)}):
            with self.subTest(value=value):
                document = copy.deepcopy(self.document)
                document['@graph'][0]['engineeringTag'] = value
                self.assertFalse(self.conforms(document)[0])

    def test_literal_relationship_missing_target_and_self_link_fail(self):
        for value in ({'@value': 'tdoc:R1-fixture-B'},
                      'tdoc:R1-fixture-missing', 'tdoc:R1-fixture-A'):
            with self.subTest(value=value):
                document = copy.deepcopy(self.document)
                document['@graph'][0]['reviewDependsOn'] = value
                self.assertFalse(self.conforms(document)[0])

    def test_serialization_preserves_input_and_repeated_identity(self):
        before = json.dumps(self.document, sort_keys=True)
        first = self.graph(self.document)
        second = self.graph(self.document)
        self.assertEqual(set(first), set(second))
        self.assertEqual(json.dumps(self.document, sort_keys=True), before)

    def test_figure_additional_files_remain_optional_string_values(self):
        figure = {'@id': 'tdoc:figure/fixture', '@type': 'Figure',
                  'figureId': 'FIG-fixture', 'filePath': 'figures/main.png'}
        self.assertTrue(self.conforms({'@graph': [figure]})[0])
        document = {'@graph': [{**figure,
            'moreFilePaths': ['figures/part-2.png', 'figures/drawing.xml']}]}
        graph = self.graph(document)
        self.assertEqual(set(graph.objects(T['figure/fixture'], T.moreFilePaths)), {
            Literal('figures/part-2.png', datatype=XSD.string),
            Literal('figures/drawing.xml', datatype=XSD.string),
        })
        self.assertTrue(self.conforms(document)[0])
        for invalid in ('', {'@value': 7, '@type': str(XSD.integer)}):
            with self.subTest(invalid=invalid):
                document['@graph'][0]['moreFilePaths'] = [invalid]
                self.assertFalse(self.conforms(document)[0])


if __name__ == '__main__':
    unittest.main()
