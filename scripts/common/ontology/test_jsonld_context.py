"""RDF serialization and raw Neo4j loader identity regression tests.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: local JSON-LD generation → standard RDF parsing → loader query parameters
LLM 호출 / DB 연결: 없음
"""
from __future__ import annotations

import importlib.util
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from rdflib import Graph, Literal, Namespace, RDF, URIRef, XSD

ROOT = next(p for p in Path(__file__).resolve().parents if (p / '.git').exists())
sys.path.insert(0, str(ROOT / 'scripts/common'))
from common import axis  # noqa: E402
from ontology import jsonld_context  # noqa: E402
from ontology.jsonld_context import (  # noqa: E402
    SPECTRA_NAMESPACE, canonical_document, reference_identifier, schema_datatypes,
    require_core_rdf_targets,
)

TDOC = Namespace(SPECTRA_NAMESPACE)
FORMAL = ROOT / 'scripts/tsg/RAN/formal'


def module_at(relative: str):
    parts = Path(relative).parts
    path = axis.tree_path('scripts', wg=parts[0], root=ROOT).joinpath(*parts[1:])
    spec = importlib.util.spec_from_file_location('jsonld_test_' + path.parent.parent.parent.name + '_' + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    # Each WG has script-local modules named models/report_parser. Loading a
    # second WG in this one test process must not inherit the first WG's cache.
    def parser_module(value):
        filename = getattr(value, '__file__', None)
        if not filename:
            return False
        path = Path(filename).resolve()
        return path.is_relative_to(FORMAL) and 'report-parser' in path.parts

    previous = {name: value for name, value in sys.modules.items() if parser_module(value)}
    before_path = list(sys.path)
    for name in previous:
        sys.modules.pop(name, None)
    try:
        spec.loader.exec_module(module)
    finally:
        for name, value in list(sys.modules.items()):
            if parser_module(value):
                sys.modules.pop(name, None)
        sys.modules.update(previous)
        sys.path[:] = before_path
    return module


class _Result:
    def single(self):
        return {'cnt': 1, 'n': 1, 'count': 1, 'match_type': 'exact', 'candidates': 1}


class _Session:
    """Capture query bindings; a test never creates a driver or connection."""
    def __init__(self):
        self.calls = []

    def run(self, query, **parameters):
        self.calls.append((query, parameters))
        return _Result()

    def execute_write(self, action):
        return action(self)


class JsonldContextTests(unittest.TestCase):
    def setUp(self):
        # This catalog is an explicit synthetic input, independent of a
        # developer's parsed Phase-1 output or a populated local database.
        temporary = tempfile.TemporaryDirectory(prefix='spectra-jsonld-context-')
        self.addCleanup(temporary.cleanup)
        fixture_root = Path(temporary.name)
        catalog = axis.tree_path('ontology_intermediate', wg='RAN3', root=fixture_root) / 'phase-1/company_aliases_significant.json'
        catalog.parent.mkdir(parents=True)
        catalog.write_text(json.dumps({
            'CMCC': {'aliases': []},
            'Lenovo': {'aliases': []},
            'Huawei': {'aliases': ['HW']},
        }), encoding='utf-8')
        catalog_root = patch.object(jsonld_context, 'PROJECT_ROOT', fixture_root)
        catalog_root.start()
        self.addCleanup(catalog_root.stop)
        # Loader modules resolve their credential at import time. Tests call
        # only query functions with _Session, using this synthetic value.
        credential = patch.dict(os.environ, {'NEO4J_PASSWORD': 'synthetic-offline-test-only'})
        credential.start()
        self.addCleanup(credential.stop)

    def parse(self, document):
        return Graph().parse(data=json.dumps(canonical_document(document)), format='json-ld')

    def test_legacy_document_context_maps_meeting_and_agenda_to_artifact_roles(self):
        document = {'@context': {'meeting': {'@id': 'tdoc:meeting', '@type': '@id'},
                                  'agenda': {'@id': 'tdoc:agenda', '@type': '@id'}}, '@graph': [
            {'@id': 'tdoc:R1-1', '@type': 'Summary', 'meeting': 'tdoc:meeting/RAN1_100',
             'agenda': 'tdoc:agenda/100-6.2'},
            {'@id': 'tdoc:R1-2', '@type': 'SessionNotes', 'tdoc:meeting': 'tdoc:meeting/RAN1_100',
             'tdoc:agenda': 'tdoc:agenda/100-6.2'}]}
        graph = self.parse(document)
        for target in (TDOC['R1-1'], TDOC['R1-2']):
            self.assertIn((target, TDOC.presentedAt, TDOC['meeting/RAN1_100']), graph)
            self.assertIn((target, TDOC.belongsTo, TDOC['agenda/100-6.2']), graph)
            self.assertFalse(list(graph.objects(target, TDOC.madeAt)))
        self.assertEqual(canonical_document(document)['@graph'], document['@graph'])

    def test_report_and_section_properties_expand_to_declared_kinds(self):
        graph = self.parse({'@graph': [
            {'@id': 'tdoc:resolution/x', '@type': 'Resolution', 'aboutTdoc': 'tdoc:R5-1'},
            {'@id': 'tdoc:R5-1', 'discussionText': 'The entry was discussed.'},
            {'@id': 'section:38.331-Rel-18-2', '@type': 'Section',
             'referencesSpec': ['spec:38.300']},
            {'@id': 'spec:38.300', '@type': 'Spec', 'tdoc:wg': 'RAN2'}]})
        self.assertIn((TDOC['resolution/x'], TDOC.aboutTdoc, TDOC['R5-1']), graph)
        self.assertIn((TDOC['section/38.331-Rel-18-2'], TDOC.referencesSpec, TDOC['spec/38_300']), graph)
        self.assertIn((TDOC['R5-1'], TDOC.discussionText,
                       Literal('The entry was discussed.', datatype=XSD.string)), graph)
        self.assertIn((TDOC['spec/38_300'], TDOC.wg, Literal('RAN2', datatype=XSD.string)), graph)

    def test_ran1_saved_summary_and_session_notes_keep_artifact_roles(self):
        producer = module_at('RAN1/phase-2/ontology/01_generate_jsonld.py')
        with tempfile.TemporaryDirectory() as directory, patch.object(producer, 'OUTPUT_DIR', Path(directory)):
            root = Path(directory)
            source = root / 'report.docx'
            document = Document()
            document.styles.add_style('toc 1', WD_STYLE_TYPE.PARAGRAPH)
            document.add_paragraph('6.2\tFixture topic\t1', style='toc 1')
            document.add_paragraph('Fixture topic', style='Heading 1')
            document.add_paragraph('R1-2000001 Fixture summary')
            document.add_paragraph('R1-2000002 Fixture notes')
            document.save(source)
            report = {'meeting_id': 'RAN1#100', 'docx_path': 'report.docx',
                      'sections': [dict(agenda_number='6.2', title='Fixture topic',
                                        heading_level=1, start_index=1, end_index=4)],
                      'fl_summaries': [{'tdoc_number': 'R1-2000001', 'title': 'Fixture summary',
                                        'company': 'Huawei', 'agenda_item': '6.2', 'round_number': 2,
                                        'paragraph_index': 2}],
                      'session_notes': [{'tdoc_number': 'R1-2000002', 'title': 'Fixture notes',
                                         'company': 'Huawei', 'agenda_item': '6.2', 'paragraph_index': 3}]}
            registered = {f'tdoc:{number}': 'tdoc:agenda/100-6.2'
                          for number in ('R1-2000001', 'R1-2000002')}
            for filename, generate, number, cls in (
                ('summaries.jsonld', producer.generate_summaries_jsonld, 'R1-2000001', TDOC.Summary),
                ('session_notes.jsonld', producer.generate_session_notes_jsonld, 'R1-2000002', TDOC.SessionNotes),
            ):
                with self.subTest(filename=filename):
                    with patch.object(producer, 'PROJECT_ROOT', root):
                        produced = generate([report], registered_agendas=registered)
                    producer.save_jsonld(produced, filename)
                    saved = json.loads((Path(directory) / filename).read_text())
                    # Parse the bytes written by the actual serializer, without
                    # applying the helper a second time in this test.
                    graph = Graph().parse(data=json.dumps(saved), format='json-ld')
                    subject = TDOC[number]
                    self.assertIn((subject, RDF.type, cls), graph)
                    self.assertIn((subject, TDOC.presentedAt, TDOC['meeting/RAN1_100']), graph)
                    self.assertIn((subject, TDOC.belongsTo, TDOC['agenda/100-6.2']), graph)
                    self.assertFalse(list(graph.objects(subject, TDOC.meeting)))
                    self.assertFalse(list(graph.objects(subject, TDOC.agenda)))
                    self.assertEqual(saved['@graph'], produced['@graph'])

    def test_ran5_discussion_generation_saves_a_literal_body(self):
        producer = module_at('RAN5/phase-2/report-parser/01_parse_all.py')
        body = 'Discuss spec:38.331, then retain the original wording.'
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            parsed, output = directory / 'parsed', directory / 'instances'
            parsed.mkdir()
            (parsed / 'RAN5_100.json').write_text(json.dumps({
                'discussions': [{'tdoc_number': 'R5-2300001', 'text': body}]}))
            with patch.multiple(producer, OUTPUT_DIR=parsed, INSTANCES_DIR=output), \
                    patch.object(producer, 'generate_for_wg', return_value={}):
                producer.generate_jsonld()
            saved = json.loads((output / 'discussions.jsonld').read_text())
            graph = Graph().parse(data=json.dumps(saved), format='json-ld')
            self.assertEqual(saved['@graph'], [{'@id': 'tdoc:R5-2300001', 'discussionText': body}])
            self.assertIn((TDOC['R5-2300001'], TDOC.discussionText,
                           Literal(body, datatype=XSD.string)), graph)

    def test_unprefixed_ran4_attributes_and_object_links_survive_standard_rdf(self):
        document = {'@context': {'tr': 'http://example.org/tdoc-ontology/tr/'}, '@graph': [
            {'@id': 'tr:38.999', '@type': 'TechnicalReport', 'trNumber': '38.999',
             'targetRelease': {'@id': 'rel:Rel-16'}, 'hasTRImpact': [{'@id': 'impact:one'}]},
            {'@id': 'impact:one', '@type': 'TRImpact', 'trImpactId': 'one',
             'impactOfTR': {'@id': 'tr:38.999'}, 'impactsSpec': {'@id': 'spec:38.214'}},
            {'@id': 'tdoc:spec/38_214', '@type': 'Spec', 'tdoc:specNumber': '38.214'},
            {'@id': 'tdoc:release/Rel_16', '@type': 'Release', 'tdoc:releaseName': 'Rel-16'},
        ]}
        graph = self.parse(document)
        self.assertIn((TDOC['tr/38.999'], RDF.type, TDOC.TechnicalReport), graph)
        self.assertIn((TDOC['tr/38.999'], TDOC.trNumber, Literal('38.999', datatype=XSD.string)), graph)
        self.assertIn((TDOC['tr/38.999'], TDOC.targetRelease, TDOC['release/Rel_16']), graph)
        self.assertIn((TDOC['trimpact/one'], TDOC.impactsSpec, TDOC['spec/38_214']), graph)
        self.assertIn((TDOC['trimpact/one'], TDOC.impactOfTR, TDOC['tr/38.999']), graph)
        self.assertFalse(any(str(value).startswith('file:') for triple in graph for value in triple))

    def test_bare_and_prefixed_relations_and_schema_datatypes(self):
        document = {'@graph': [
            {'@id': 'tr:x', '@type': 'TechnicalReport', 'tdoc:targetRelease': 'Rel-19',
             'tdoc:hasTRImpact': ['impact:y'], 'tdoc:trNumber': '38.999'},
            {'@id': 'tdoc:R1-1', '@type': 'tdoc:Tdoc', 'tdoc:uploadedDate': '2026-10-30T01:02:03',
             'hasFFS': True, 'sequence': 2},
        ]}
        graph = self.parse(document)
        self.assertIn((TDOC['tr/x'], TDOC.targetRelease, TDOC['release/Rel_19']), graph)
        self.assertIn((TDOC['tr/x'], TDOC.hasTRImpact, TDOC['trimpact/y']), graph)
        self.assertEqual(next(graph.objects(TDOC['R1-1'], TDOC.uploadedDate)).datatype, XSD.dateTime)
        self.assertEqual(next(graph.objects(TDOC['R1-1'], TDOC.hasFFS)).datatype, XSD.boolean)
        self.assertEqual(next(graph.objects(TDOC['R1-1'], TDOC.sequence)).datatype, XSD.integer)
        self.assertEqual(schema_datatypes()['uploadedDate'], XSD.dateTime)

    def test_normalization_is_pure_idempotent_and_does_not_edit_literal_content(self):
        original = {'@context': {}, '@graph': [
            {'@id': 'spec:38.214', '@type': 'Spec', 'specNumber': '38.214',
             'trTitle': 'spec:38.214 release:Rel-16 section:5.1',
             'impactsSpec': 'spec:38.214', 'targetRelease': 'release:Rel-16'},
        ]}
        snapshot = json.dumps(original, sort_keys=True)
        normalized = canonical_document(original)
        self.assertEqual(json.dumps(original, sort_keys=True), snapshot)
        self.assertEqual(normalized, canonical_document(normalized))
        self.assertEqual(normalized['@graph'][0]['trTitle'], original['@graph'][0]['trTitle'])
        self.assertEqual(normalized['@graph'][0]['@id'], 'tdoc:spec/38_214')

    def test_declared_company_aliases_and_joint_moderators_resolve_without_inventing_aliases(self):
        document = {'@graph': [{'@id': 'tdoc:summary/test', '@type': ['Tdoc', 'Summary'],
                               'moderatedBy': 'tdoc:company/CMCC, Lenovo'}]}
        normalized = canonical_document(document, wg='RAN3')
        self.assertEqual(normalized['@graph'][0]['moderatedBy'], ['tdoc:company/CMCC', 'tdoc:company/Lenovo'])
        document['@graph'][0]['moderatedBy'] = 'tdoc:company/HW'
        self.assertEqual(canonical_document(document, wg='RAN3')['@graph'][0]['moderatedBy'], 'tdoc:company/Huawei')
        document['@graph'][0]['moderatedBy'] = 'tdoc:company/Unknown_Unlisted_Company'
        self.assertEqual(canonical_document(document, wg='RAN3')['@graph'][0]['moderatedBy'],
                         'tdoc:company/Unknown_Unlisted_Company')

    def test_validator_rejects_wrong_namespace_and_zero_canonical_class_targets(self):
        wrong_namespace = {'@context': {'tdoc': 'http://3gpp.org/ontology/tdoc#'},
                           '@graph': [{'@id': 'tdoc:section/x', '@type': 'tdoc:Section'}]}
        with self.assertRaisesRegex(ValueError, 'core namespace'):
            require_core_rdf_targets(wrong_namespace)
        document = canonical_document(wrong_namespace)
        document['@context']['Section'] = 'http://example.org/Section'
        document['@graph'][0]['@type'] = 'Section'
        with self.assertRaisesRegex(ValueError, 'zero canonical RDF targets'):
            require_core_rdf_targets(document)

    def test_company_aliases_preserve_distinct_raw_identifiers(self):
        catalog = self._testMethodName + '.json'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / catalog
            names = ['Fixture/A', 'Fixture_A', 'Fixture A', 'Fixture%2FA', '국내 회사', 'Dual/A', 'Dual-A']
            path.write_text(json.dumps({name: {'aliases': []} for name in names}))
            aliases = jsonld_context._company_aliases(str(path), path.stat().st_mtime_ns)
            targets = ['tdoc:company/' + jsonld_context.identifier_component(name) for name in names]
            self.assertEqual(len(set(targets)), len(names))
            for target in targets:
                self.assertEqual(jsonld_context._resolve_company_reference(target, aliases, False), target)
            # A historical slug shared by two different names cannot merge them.
            self.assertNotIn('tdoc:company/dual_a', aliases)

    def test_company_canonical_names_cannot_collide_after_casefold(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'company_aliases.json'
            path.write_text(json.dumps({'Example': {'aliases': []},
                                        'EXAMPLE': {'aliases': []}}))
            with self.assertRaises(ValueError) as raised:
                jsonld_context._company_aliases(str(path), path.stat().st_mtime_ns)
            self.assertIn('Example', str(raised.exception))
            self.assertIn('EXAMPLE', str(raised.exception))

    def test_unknown_company_references_match_encoded_nodes_and_are_idempotent(self):
        raw = ['New/A', 'New_A', 'New A', 'New%2FA', '국내 회사']
        ids = ['tdoc:company/' + jsonld_context.identifier_component(name) for name in raw]
        document = {'@graph': [
            *({'@id': identifier, '@type': 'Company', 'companyName': name}
              for identifier, name in zip(ids, raw)),
            {'@id': 'tdoc:summary/fixture', '@type': 'Summary', 'moderatedBy': ids},
        ]}
        result = canonical_document(document, wg='RAN3')
        self.assertEqual(result['@graph'][-1]['moderatedBy'], ids)
        self.assertEqual([node['@id'] for node in result['@graph'][:-1]], ids)
        self.assertEqual(canonical_document(result, wg='RAN3'), result)

    def test_ran3_summary_producer_uses_tdoc_artifact_relations(self):
        producer = module_at('RAN3/phase-2/report-parser/01_parse_all.py')
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            producer.OUTPUT_DIR = directory / 'input'
            producer.INSTANCES_DIR = directory / 'output'
            producer.OUTPUT_DIR.mkdir()
            report = {'summaries': [{'summary_id': 'SUM-119-10.2.2-001', 'summary_type': 'Moderator',
                                     'agenda_item': '10.2.2', 'moderator_company': 'CMCC, Lenovo'}]}
            (producer.OUTPUT_DIR/'RAN3_119.json').write_text(json.dumps(report))
            # This fixture exercises Summary roles, not the separate whole-WG
            # source-document disposition producer.
            with patch.object(producer, 'generate_for_wg'):
                producer.generate_jsonld()
            result = json.loads((producer.INSTANCES_DIR/'summaries.jsonld').read_text())
            node = result['@graph'][0]
            self.assertEqual(node['presentedAt'], 'tdoc:meeting/RAN3_119')
            self.assertEqual(node['belongsTo'], 'tdoc:agenda/119-10.2.2')
            self.assertNotIn('madeAt', node)
            self.assertNotIn('resolutionBelongsTo', node)
            self.assertEqual(node['moderatedBy'], ['tdoc:company/CMCC', 'tdoc:company/Lenovo'])
            loader = module_at('RAN3/phase-2/neo4j/01_load_decisions.py')
            session = _Session()
            loader.create_summary_relationships(session, [node])
            queries = '\n'.join(query for query, _ in session.calls)
            self.assertIn('[e:PRESENTED_AT]', queries)
            self.assertIn('[rel:BELONGS_TO]', queries)
            self.assertNotIn('[e:MADE_AT]', queries)
            self.assertNotIn('[rel:RESOLUTION_BELONGS_TO]', queries)
            moderators = [parameters['companyId'] for _, parameters in session.calls if 'companyId' in parameters]
            self.assertEqual(moderators, ['tdoc:company/CMCC', 'tdoc:company/Lenovo'])

    def test_old_and_core_reference_spellings_decode_to_same_loader_keys(self):
        cases = [(['spec:38.101-1', 'tdoc:spec/38_101-1', TDOC['spec/38_101-1']], '38.101-1'),
                 (['Rel-16', 'rel:Rel-16', 'release:Rel-16', 'tdoc:release/Rel_16', TDOC['release/Rel_16']], 'Rel-16'),
                 (['tr:38.999', 'tdoc:tr/38_999', TDOC['tr/38_999']], '38.999'),
                 (['impact:one', 'trimpact:one'], 'one')]
        for spellings, expected in cases:
            for spelling in spellings:
                with self.subTest(spelling=spelling):
                    self.assertEqual(reference_identifier(str(spelling)), expected)
                    self.assertEqual(reference_identifier({'@id': str(spelling)}), expected)

    def test_external_reference_titles_remain_distinct_reversible_iris(self):
        raw = 'COM 15 – LS 405 – E (R1-1611451)'
        document = {'@graph': [{'@id': 'tdoc:R1-1613773', '@type': 'tdoc:LS',
                                'replyTo': 'tdoc:' + raw}]}
        result = canonical_document(document)
        graph = require_core_rdf_targets(result)
        target = graph.value(TDOC['R1-1613773'], TDOC.replyTo)
        self.assertTrue(str(target).startswith(SPECTRA_NAMESPACE))
        self.assertNotIn(' ', str(target))
        self.assertEqual(reference_identifier(result['@graph'][0]['replyTo']), raw)
        self.assertEqual(canonical_document(result), result)

    def test_phase3_source_produces_release_variant_hub_and_release_contract(self):
        from pyshacl import validate
        for wg in ('RAN1', 'RAN2', 'RAN3'):
            with self.subTest(wg=wg):
                producer = module_at(f'{wg}/phase-3/ts-parser/generate_ts_jsonld.py')
                document = producer.generate_spec_extensions([
                    {'spec_number': '38.214', 'release': 'Rel-19', 'sections': [], 'specVersion': '19.0.0'}])
                variant = document['@graph'][0]
                self.assertEqual(variant['specNumber'], '38.214')
                self.assertEqual(variant['inReleaseOf'], 'tdoc:spec/38_214')
                document['@graph'] += [
                    {'@id': 'tdoc:spec/38_214', '@type': 'Spec', 'specNumber': '38.214'},
                    {'@id': 'tdoc:release/Rel_19', '@type': 'Release', 'releaseName': 'Rel-19'}]
                conforms, _, report = validate(self.parse(document),
                    shacl_graph=str(ROOT/'ontology/schema/tdoc-ontology-shapes.ttl'),
                    ont_graph=str(ROOT/'ontology/schema/tdoc-ontology.ttl'), inference='rdfs')
                self.assertTrue(conforms, report)

    def test_each_phase5_loader_uses_same_spec_release_query_bindings_after_normalization(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'TSG_RAN'):
            with self.subTest(wg=wg):
                loader = module_at(f'{wg}/phase-5/neo4j/01_load_tr_ontology.py')
                if wg == 'RAN1':
                    old = {'@context': {}, '@graph': [
                        {'@id': 'tr:x', '@type': 'TechnicalReport', 'trNumber': '38.999', 'targetRelease': 'release:Rel-16'},
                        {'@id': 'impact:i', '@type': 'TRImpact', 'trImpactId': 'i', 'impactsSpec': 'spec:38.214'}]}
                    function_calls = [('create_release_nodes', [0]), ('create_impact_spec_relations', [1])]
                elif wg == 'RAN4':
                    old = {'@context': {}, '@graph': [
                        {'@id': 'tr:x', '@type': 'TechnicalReport', 'trNumber': '38.999', 'targetRelease': {'@id': 'rel:Rel-16'}},
                        {'@id': 'impact:i', '@type': 'TRImpact', 'trImpactId': 'i', 'impactsSpec': {'@id': 'spec:38.214'}}]}
                    function_calls = [('create_target_release', [0]), ('create_impacts_spec', [1])]
                else:
                    old = {'@context': {}, '@graph': [
                        {'@id': 'tr:x', '@type': 'TechnicalReport', 'tdoc:trNumber': '38.999', 'tdoc:targetRelease': 'Rel-16'},
                        {'@id': 'impact:i', '@type': 'TRImpact', 'tdoc:trImpactId': 'i', 'tdoc:impactsSpec': 'spec:38.214'}]}
                    function_calls = [('create_target_release', [0])]
                    if wg != 'TSG_RAN': function_calls += [('create_impacts_spec', [1])]
                # Both URI representations pass the actual source-verification
                # contract against the same synthetic native source and receipt.
                description = 'Synthetic TR 38.999 results specify creation of the new TS 38.214.'
                old['@graph'][1].update(trNumber='38.999', impactType='NewTS',
                                         impactDescription=description)
                new = canonical_document(old)
                with tempfile.TemporaryDirectory() as directory:
                    fixture_root = Path(directory)
                    source = fixture_root / 'source.txt'
                    source.write_text(description, encoding='utf-8')
                    manifest = axis.tree_path('ontology_input', wg=wg, doc_type='TR', root=fixture_root) / 'tr_impact_evidence.json'
                    manifest.parent.mkdir(parents=True)
                    evidence = {'kind': 'incorporation', 'path': 'source.txt',
                        'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
                        'quote': description, 'locator': 'line 1'}
                    manifest.write_text(json.dumps({'schema': 1, 'wg': wg, 'claims': [{
                        'claim': {'trNumber': '38.999', 'impactType': 'NewTS',
                                  'impactsSpec': '38.214', 'impactsSection': ''},
                        'status': 'verified', 'verifiedImpactDescription': description,
                        'incorporationEvidence': evidence,
                        'verifiedImpactScope': 'new_specification',
                        'scopeAssessment': {'scope': 'new_specification',
                            'explanation': 'Synthetic source explicitly specifies creation of a new specification.',
                            'evidence': [evidence]},
                        'reviewExplanation': 'Synthetic fixture explicitly states the tested incorporation.'}]}))
                    with patch.object(loader, 'PROJECT_ROOT', fixture_root):
                        for name, indices in function_calls:
                            old_session, new_session = _Session(), _Session()
                            getattr(loader, name)(old_session, [old['@graph'][i] for i in indices])
                            getattr(loader, name)(new_session, [new['@graph'][i] for i in indices])
                            self.assertTrue(old_session.calls)
                            self.assertEqual(old_session.calls, new_session.calls)
                            if 'impact' in name:
                                self.assertIn('IMPACTS_SPEC', old_session.calls[0][0])
                                self.assertNotIn('CANDIDATE_IMPACTS_SPEC', old_session.calls[0][0])
                                source.write_text(description + ' changed', encoding='utf-8')
                                refused = _Session()
                                with self.assertRaises(ValueError):
                                    getattr(loader, name)(refused, [old['@graph'][i] for i in indices])
                                self.assertEqual(refused.calls, [])
                                source.write_text(description, encoding='utf-8')
                if wg == 'TSG_RAN':
                    grounded = module_at('TSG_RAN/phase-5/neo4j/02_load_grounded_impact.py')
                    self.assertEqual(grounded._local('spec:38.214'), grounded._local('tdoc:spec/38_214'))


if __name__ == '__main__':
    unittest.main()
