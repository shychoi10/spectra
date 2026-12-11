#!/usr/bin/env python3
"""test_audit_formal_jsonld.py — reject undeclared expanded RDF properties.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: standard RDF parsing → schema property contract → audit failure.
배경: an unknown predicate must not silently escape object/datatype validation.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_audit_formal_jsonld.py
LLM 호출: 없음. Tests use actual local schema declarations and RDF terms.
"""
from pathlib import Path
from contextlib import ExitStack, redirect_stdout
from dataclasses import dataclass
import io
import json
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from rdflib import Graph, Literal, Namespace, OWL, RDF, XSD

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit_formal_jsonld import ROOT, FunctionalPropertyAudit, property_contract_error
import audit_formal_jsonld
from common import atomic_io

T = Namespace('https://w3id.org/spectra#')


class PredicateContractTests(unittest.TestCase):
    def test_empty_instance_directory_cannot_be_reported_as_a_successful_audit(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(audit_formal_jsonld, 'BASE', Path(directory) / 'empty'), \
                patch.object(sys, 'argv', ['audit_formal_jsonld.py', '--out-dir', str(Path(directory) / 'out')]):
            with self.assertRaisesRegex(ValueError, 'at least one instance'):
                audit_formal_jsonld.main()
            self.assertFalse((Path(directory) / 'out').exists())

    def setUp(self):
        schema = Graph().parse(ROOT/'ontology/schema/tdoc-ontology.ttl', format='turtle')
        self.objects = set(schema.subjects(RDF.type, OWL.ObjectProperty))
        self.data = {p: schema.value(p, Namespace('http://www.w3.org/2000/01/rdf-schema#').range)
                     for p in schema.subjects(RDF.type, OWL.DatatypeProperty)}
        self.declared = self.objects | set(self.data) | set(schema.subjects(RDF.type, OWL.AnnotationProperty))

    def issue(self, predicate, obj):
        return property_contract_error(predicate, obj, self.objects, self.data, self.declared)

    def test_unknown_property_cannot_pass_by_missing_a_declared_kind(self):
        self.assertEqual(self.issue(T.misspelledSourceRelation, T['R5-1']), 'undeclared_property')
        self.assertEqual(self.issue(T.misspelledSourceText, Literal('text')), 'undeclared_property')

    def test_declared_document_and_section_relations_require_iris(self):
        for predicate in (T.aboutTdoc, T.referencesSpec):
            with self.subTest(predicate=predicate):
                self.assertEqual(self.issue(predicate, Literal('tdoc:R5-1')), 'object_property_non_iri')
                self.assertIsNone(self.issue(predicate, T['R5-1']))

    def test_actual_literal_contracts_and_rdf_type_are_preserved(self):
        self.assertEqual(self.issue(T.discussionText, Literal('text')), 'datatype_mismatch')
        self.assertIsNone(self.issue(T.discussionText, Literal('text', datatype=XSD.string)))
        self.assertEqual(self.issue(T.sequence, Literal('bad', datatype=XSD.integer)), 'invalid_lexical_form')
        self.assertIsNone(self.issue(RDF.type, T.Section))


class CrossArtifactFunctionalTests(unittest.TestCase):
    def setUp(self):
        schema = Graph().parse(ROOT/'ontology/schema/tdoc-ontology.ttl', format='turtle')
        self.audit = FunctionalPropertyAudit(schema)
        self.addCleanup(self.audit.close)

    def graph(self, predicate, *values):
        graph = Graph()
        for value in values:
            graph.add((T['R1-2002705'], predicate, value))
        return graph

    def test_shared_subject_conflict_is_detected_across_separately_valid_files(self):
        self.audit.add_graph('RAN1', 'phase-1.jsonld', self.graph(T.belongsTo, T['agenda/100b-6.2.1.1']))
        self.audit.add_graph('RAN1', 'phase-2.jsonld', self.graph(T.belongsTo, T['agenda/100b-6.2.2.1']))
        result = self.audit.report()
        self.assertFalse(result['passed'])
        self.assertEqual(result['conflictCount'], 1)
        self.assertEqual(result['conflicts'][0]['distinctValues'], 2)
        self.assertEqual({source for rows in result['conflicts'][0]['values'].values()
                          for source in rows}, {'phase-1.jsonld', 'phase-2.jsonld'})

    def test_repeated_canonical_values_and_independent_wg_partitions_are_preserved(self):
        self.audit.add_graph('RAN1', 'phase-1.jsonld', self.graph(T.belongsTo, T.one))
        self.audit.add_graph('RAN1', 'phase-2.jsonld', self.graph(T.belongsTo, T.one))
        self.audit.add_graph('RAN2', 'phase-2.jsonld', self.graph(T.belongsTo, T.two))
        self.audit.add_graph('RAN1', 'repeat-meeting.jsonld', self.graph(T.presentedAt, T.meeting1, T.meeting2))
        result = self.audit.report()
        self.assertTrue(result['passed'])
        self.assertEqual(result['workgroups']['RAN1'],
                         {'functionalBindings':1, 'distinctValueTriples':1, 'sourceAssertions':2})

    def test_functional_literal_values_use_rdf_string_identity(self):
        self.audit.add_graph('RAN1', 'one.jsonld', self.graph(T.granularity, Literal('item')))
        self.audit.add_graph('RAN1', 'two.jsonld', self.graph(T.granularity, Literal('item', datatype=XSD.string)))
        self.assertTrue(self.audit.report()['passed'])
        self.audit.add_graph('RAN1', 'three.jsonld', self.graph(T.granularity, Literal('section')))
        self.assertEqual(self.audit.report()['conflictCount'], 1)


@dataclass
class SyntheticValidation:
    passed: bool = True
    message: str = 'synthetic validation'


class AuditPublicationTests(unittest.TestCase):
    """Exercise actual main/SQLite/publication using only temporary RDF inputs."""

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.base, self.out = self.root/'instances', self.root/'out'
        self.source = self.base/'phase1/RAN1/tiny.jsonld'
        self.source.parent.mkdir(parents=True)
        self.document = {'@context': {'tdoc': audit_formal_jsonld.SPECTRA_NAMESPACE,
                                      '@vocab': audit_formal_jsonld.SPECTRA_NAMESPACE},
                         '@graph': [{'@id': 'tdoc:spec/tiny', '@type': 'Spec'}]}
        self.source.write_text(json.dumps(self.document))
        schema = self.root/'ontology/schema'
        schema.mkdir(parents=True)
        (schema/'tdoc-ontology.ttl').write_text(
            '@prefix owl: <http://www.w3.org/2002/07/owl#> .\n'
            f'<{audit_formal_jsonld.SPECTRA_NAMESPACE}Spec> a owl:Class .\n')
        (schema/'tdoc-ontology-shapes.ttl').write_text('')
        self.stack.enter_context(patch.multiple(audit_formal_jsonld,
                                               ROOT=self.root, BASE=self.base, OUT=self.out))
        self.stack.enter_context(patch.object(audit_formal_jsonld, 'schema_datatypes', return_value={}))
        self.stack.enter_context(patch.object(audit_formal_jsonld, 'schema_object_properties', return_value=set()))
        self.stack.enter_context(patch.object(audit_formal_jsonld, 'add_parsed_structural_closure', return_value={}))
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        self.connections = []
        auditor = FunctionalPropertyAudit

        def capture(schema):
            result = auditor(schema)
            self.connections.append(result.db)
            return result

        self.stack.enter_context(patch.object(audit_formal_jsonld, 'FunctionalPropertyAudit', side_effect=capture))
        self.seed_outputs()

    def seed_outputs(self):
        self.out.mkdir(exist_ok=True)
        for name in ('jsonld_structure_ran1.ttl', 'jsonld_rdf_audit.json',
                     'jsonld_structure_validation.json'):
            (self.out/name).write_text('old '+name)
        self.old_outputs = self.snapshot()

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.out.iterdir() if p.is_file()}

    def assert_closed(self):
        self.assertTrue(self.connections)
        for connection in self.connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute('SELECT 1')

    def run_audit(self, *, validate=False, checker=None):
        def accept(path, schema, shapes, **kwargs):
            self.assertNotEqual(path.parent, self.out)
            self.assertEqual(path.suffix, '.ttl')
            self.assertEqual(len(Graph().parse(path, format='turtle')), 1)
            self.assertEqual(self.snapshot(), self.old_outputs)
            return SyntheticValidation()

        checker = checker or accept
        argv = ['audit_formal_jsonld.py'] + (['--validate-structure'] if validate else [])
        with patch.object(sys, 'argv', argv), patch.dict(sys.modules, {
                'checkers': SimpleNamespace(),
                'checkers.instances': SimpleNamespace(check_instances=checker)}):
            audit_formal_jsonld.main()

    def test_constructor_create_failure_closes_actual_sqlite_connection(self):
        for error in (ValueError, KeyboardInterrupt):
            with self.subTest(error=error.__name__):
                class FailingConnection(sqlite3.Connection):
                    def execute(self, sql, *args, **kwargs):
                        if sql.startswith('CREATE TABLE'):
                            raise error('synthetic create failure')
                        return super().execute(sql, *args, **kwargs)

                connection = sqlite3.connect(':memory:', factory=FailingConnection)
                with patch.object(audit_formal_jsonld.sqlite3, 'connect', return_value=connection):
                    with self.assertRaises(error):
                        FunctionalPropertyAudit(Graph())
                with self.assertRaises(sqlite3.ProgrammingError):
                    connection.execute('SELECT 1')

    def test_source_read_and_parse_failures_close_and_preserve_outputs(self):
        read = Path.read_bytes
        for boundary in ('read', 'parse'):
            for error in (ValueError, KeyboardInterrupt):
                with self.subTest(boundary=boundary, error=error.__name__), ExitStack() as patches:
                    if boundary == 'read':
                        def fail_source(path):
                            if path == self.source:
                                raise error('synthetic read failure')
                            return read(path)
                        patches.enter_context(patch.object(Path, 'read_bytes', fail_source))
                    else:
                        patches.enter_context(patch.object(audit_formal_jsonld, 'require_core_rdf_targets',
                                                           side_effect=error('synthetic parse failure')))
                    with self.assertRaises(error):
                        self.run_audit()
                self.assertEqual(self.snapshot(), self.old_outputs)
                self.assert_closed()

    def test_publication_prepare_fsync_replace_failures_rollback_and_retry(self):
        write, fsync, replace = atomic_io.write_text_atomic, atomic_io.os.fsync, atomic_io.os.replace
        for boundary in ('prepare', 'fsync', 'second_replace'):
            for error in (OSError, KeyboardInterrupt):
                with self.subTest(boundary=boundary, error=error.__name__):
                    self.seed_outputs()
                    calls = 0

                    def fail_once(*args, **kwargs):
                        nonlocal calls
                        if boundary != 'second_replace' or Path(args[1]).parent == self.out:
                            calls += 1
                            if calls == (2 if boundary == 'second_replace' else 1):
                                raise error('synthetic publication failure')
                        original = {'prepare': write, 'fsync': fsync, 'second_replace': replace}[boundary]
                        return original(*args, **kwargs)

                    owner, name = ((atomic_io, 'write_text_atomic') if boundary == 'prepare'
                                   else (atomic_io.os, 'fsync' if boundary == 'fsync' else 'replace'))
                    with patch.object(owner, name, side_effect=fail_once), self.assertRaises(error):
                        self.run_audit()
                    self.assertEqual(self.snapshot(), self.old_outputs)
                    self.assertFalse(any(p.is_dir() for p in self.out.iterdir()))
                    self.assert_closed()
                    self.run_audit()
                    self.assertEqual(json.loads((self.out/'jsonld_rdf_audit.json').read_text())['files'], 1)
                    self.assertFalse((self.out/'jsonld_structure_validation.json').exists())
                    self.assert_closed()

    def test_validator_exception_and_interrupt_preserve_old_outputs(self):
        for error in (ValueError, KeyboardInterrupt):
            with self.subTest(error=error.__name__):
                def fail(*args, **kwargs):
                    raise error('synthetic validation failure')
                with self.assertRaises(error):
                    self.run_audit(validate=True, checker=fail)
                self.assertEqual(self.snapshot(), self.old_outputs)
                self.assert_closed()

    def test_generation_change_during_validation_rejects_publication(self):
        def mutate(*args, **kwargs):
            self.source.write_text(json.dumps(self.document)+'\n')
            return SyntheticValidation()
        with self.assertRaisesRegex(ValueError, 'source generation changed'):
            self.run_audit(validate=True, checker=mutate)
        self.assertEqual(self.snapshot(), self.old_outputs)
        self.assert_closed()

    def test_empty_rdf_union_is_rejected_without_changing_parser_empty_graph_contract(self):
        empty = {**self.document, '@graph': []}
        self.assertEqual(len(audit_formal_jsonld.require_core_rdf_targets(empty)), 0)
        self.source.write_text(json.dumps(empty))
        with self.assertRaisesRegex(ValueError, 'RDF|triple|empty'):
            self.run_audit()
        self.assertEqual(self.snapshot(), self.old_outputs)
        self.assert_closed()

    def test_complete_failed_validation_receipt_is_published_then_exit_one(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_audit(validate=True, checker=lambda *a, **k: SyntheticValidation(False))
        self.assertEqual(raised.exception.code, 1)
        receipt = json.loads((self.out/'jsonld_structure_validation.json').read_text())
        self.assertFalse(receipt['passed'])
        self.assertTrue(receipt['generationUnchanged'])
        self.assertEqual(len(Graph().parse(self.out/'jsonld_structure_ran1.ttl', format='turtle')), 1)
        self.assertEqual(json.loads((self.out/'jsonld_rdf_audit.json').read_text())['sumFileRdfTriples'], 1)
        self.assert_closed()

    def test_successful_staged_validation_then_rdf_only_removes_old_validation(self):
        self.run_audit(validate=True)
        self.assertTrue(json.loads((self.out/'jsonld_structure_validation.json').read_text())['passed'])
        self.run_audit()
        self.assertFalse((self.out/'jsonld_structure_validation.json').exists())
        self.assert_closed()


if __name__ == '__main__':
    unittest.main()
