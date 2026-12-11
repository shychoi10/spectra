"""Tiny RDF/direct-input fixtures for bounded build SHACL and WG validation.

No models, databases, network, local corpora or retained output are used.
"""
import importlib.util
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import validate_formal_shacl as gate
from rdflib import Graph, OWL, RDF


class FormalShaclTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = Graph().parse(gate.ROOT / 'ontology/schema/tdoc-ontology.ttl')
        cls.shapes = Graph().parse(gate.ROOT / 'ontology/schema/tdoc-ontology-shapes.ttl')
        cls.profile, cls.deferred = gate.build_profile(cls.schema, cls.shapes)

    def check(self, *rows, phase=None):
        profile = self.profile if phase is None else gate.build_profile(self.schema, self.shapes, phase=phase)[0]
        return gate.validate_batch(gate.canonical_document({'@graph': list(rows)}), self.schema, profile)

    def test_all_named_core_classes_have_a_shape(self):
        classes = {c for c in self.schema.subjects(RDF.type, OWL.Class) if str(c).startswith(str(gate.TDOC))}
        self.assertTrue(classes)
        self.assertFalse(classes - set(self.shapes.objects(None, gate.SH.targetClass)))

    def test_main_writes_atomic_receipt_with_initially_absent_log_parent(self):
        document = gate.canonical_document({'@graph': [
            {'@id': 'tdoc:meeting/clean', '@type': 'tdoc:Meeting', 'meetingNumber': 'RAN1#1'}]})
        source = gate.ROOT / 'ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/meetings.jsonld'
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / 'logs/formal/RAN1/phase-1'
            self.assertFalse(output.exists())
            with patch.object(gate.axis, 'tree_path', return_value=output), \
                    patch.object(gate, 'documents', return_value=iter([(source, document)])), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(['--wg', 'RAN1', '--phase', '1']), 0)
            receipt = json.loads((output / 'shacl-local-values.json').read_text())
            self.assertTrue(receipt['passed'])
            self.assertEqual(receipt['focus_node_visits'], 1)
            self.assertGreater(receipt['profile_shape_nodes'], 0)
            self.assertEqual({path.name for path in output.iterdir()}, {'shacl-local-values.json'})

    def test_new_identity_shapes_validate_values_and_iri_identity(self):
        self.assertEqual(self.check({'@id': 'tdoc:meeting/x', '@type': 'tdoc:Meeting', 'meetingNumber': 'RAN2#1'}), 1)
        for node in ({'@id': '_:blank', '@type': 'tdoc:Meeting', 'meetingNumber': 'RAN2#1'},
                     {'@id': 'tdoc:meeting/x', '@type': 'tdoc:Meeting', 'meetingNumber': {'@value': 42, '@type': 'http://www.w3.org/2001/XMLSchema#integer'}}):
            with self.subTest(node=node), self.assertRaisesRegex(ValueError, 'SHACL'):
                self.check(node)

    def test_existing_required_relation_is_enforced(self):
        section = {'@id': 'tdoc:section/x', '@type': 'tdoc:Section', 'sectionNumber': '1'}
        with self.assertRaisesRegex(ValueError, 'SHACL'):
            self.check(section)
        owned = {**section, 'belongsToSpec': {'@id': 'tdoc:spec/x'}}
        # 소속 관계만 있고 그 사본인 specNumber 가 없으면 Section 신원이 완성되지 않는다.
        with self.assertRaisesRegex(ValueError, 'specNumber'):
            self.check(owned)
        self.assertEqual(self.check({**owned, 'specNumber': '38.211'}), 1)

    def test_object_properties_reject_literals(self):
        # Deliberately bypass canonical_document, which normally represents
        # references as IRIs: the gate must detect a corrupt serialized input.
        document = gate.canonical_document({'@graph': [{'@id': 'tdoc:section/x', '@type': 'tdoc:Section'}]})
        document['@graph'][0]['belongsToSpec'] = {'@value': 'tdoc:spec/x'}
        with self.assertRaisesRegex(ValueError, 'SHACL'):
            gate.validate_batch(document, self.schema, self.profile)

    def test_qualified_assertion_required_fields_are_enforced(self):
        with self.assertRaisesRegex(ValueError, 'SHACL'):
            self.check({'@id': 'tdoc:impact/x', '@type': 'tdoc:TRImpact', 'trImpactId': 'x'})
        self.assertEqual(self.check({'@id': 'tdoc:impact/x', '@type': 'tdoc:TRImpact', 'trImpactId': 'x', 'impactType': 'TopicalCandidate', 'evidenceStatus': 'pending', 'assessmentMethod': 'source-review'}), 1)

    def test_named_same_node_shape_is_applied_to_feature_assertions(self):
        with self.assertRaisesRegex(ValueError, 'SHACL'):
            self.check({'@id': 'tdoc:assertion/x', '@type': 'tdoc:FeatureAssertion'})

    def test_no_focus_input_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'no typed core'):
            self.check({'@id': 'tdoc:unknown/x', '@type': 'UnknownForeignClass'})

    def test_cross_file_constraints_are_explicitly_deferred(self):
        self.assertGreater(self.deferred[str(gate.SH.sparql)], 0)
        self.assertGreater(self.deferred[str(gate.SH['class'])], 0)
        self.assertFalse(any(self.profile.triples((None, gate.SH.sparql, None))))

    def test_phase4_partial_section_defers_only_required_field(self):
        fragment = {'@id': 'tdoc:section/x', '@type': 'tdoc:Section', 'modifiedByCR': {'@id': 'tdoc:cr/x'}}
        self.assertEqual(self.check(fragment, phase=4), 1)
        profile, deferred = gate.build_profile(self.schema, self.shapes, phase=4)
        # Section 의 필수 필드는 소속 관계와 그 사본인 specNumber 둘이고, 둘 다 p3.shacl 에서 본다.
        self.assertEqual(deferred['phase4_partial_section_minCount'], 2)
        self.assertTrue(any(profile.triples((None, gate.SH.nodeKind, gate.SH.IRI))))

    def put(self, root, kind, wg, name, data):
        path = root / 'ontology/output/tsg/RAN/formal' / kind / wg / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))
        return path

    def test_direct_ran4_and_ran5_ts_inputs_have_the_same_shacl_checks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for wg in ('RAN4', 'RAN5'):
                self.put(root, 'parsed_ts', wg, 'ts_38.211_Rel-18.json',
                         {'spec_number': '38.211', 'release': 'Rel-18', 'tables': [], 'figures': [], 'sections': [
                             {'sectionId': '38.211-Rel-18-1', 'sectionNumber': '1', 'sectionTitle': 'Scope', 'level': 1}]})
                docs = list(gate.documents(root, wg, 3))
                self.assertEqual(len(docs), 1)
                self.assertEqual(gate.validate_batch(docs[0][1], self.schema, self.profile), 2)

    def test_direct_ts_values_are_not_dropped_or_silently_coerced(self):
        document = {'spec_number': '38.211', 'release': 'Rel-18', 'tables': [], 'figures': [],
                    'sections': [{'sectionId': '38.211-Rel-18-1', 'sectionNumber': '1',
                                  'sectionTitle': 'Scope', 'level': 1, 'isVoid': 'invalid_boolean'}]}
        with self.assertRaisesRegex(ValueError, 'isVoid: native boolean'):
            gate.project_ts_document(document)
        document['sections'][0]['isVoid'] = False
        document['tables'] = [{'tableId': 'table-1', 'tableNumber': '1',
                               'tableCaption': 123, 'sectionId': '38.211-Rel-18-1'}]
        with self.assertRaisesRegex(ValueError, 'tableCaption: native string'):
            gate.project_ts_document(document)

    def test_direct_ran5_cr_inputs_reject_missing_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.put(root, 'parsed_cr', 'RAN5', 'crpacks.json', {'packs': [{'crPackId': 'RP-1'}]})
            self.put(root, 'parsed_cr', 'RAN5', 'cr_documents.json', {'documents': [{}]})
            with self.assertRaisesRegex(ValueError, 'tdoc_number'):
                list(gate.documents(root, 'RAN5', 4))

    def test_direct_ran5_tr_accepts_explicit_zero_impacts_but_not_missing_documents(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = self.put(root, 'parsed_tr', 'RAN5', 'tr_documents.json', [
                {'trNumber': '38.901', 'trTitle': 'Test', 'trVersion': '18.0.0', 'trStatus': 'Completed'}])
            self.put(root, 'parsed_tr', 'RAN5', 'tr_impacts.json', [])
            docs = list(gate.documents(root, 'RAN5', 5))
            self.assertEqual(sum(len(doc['@graph']) for _, doc in docs), 1)
            path.write_text('[]')
            with self.assertRaisesRegex(ValueError, 'no TR documents'):
                list(gate.documents(root, 'RAN5', 5))


class DirectTsRelationProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = gate.ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-3/ts-parser/generate_ts_jsonld.py'
        spec = importlib.util.spec_from_file_location('ts_generator_for_projection', path)
        cls.generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.generator)

    def data(self, number='38.211'):
        root, child = number + '-Rel-18-1', number + '-Rel-18-1.1'
        return {'spec_number': number, 'release': 'Rel-18', 'specVersion': '18.0.0',
                'sections': [
                    {'sectionId': root, 'sectionNumber': '1', 'sectionTitle': 'Scope', 'level': 1,
                     'isVoid': False, 'parentSectionId': None, 'childSectionIds': [child],
                     'references': [child]},
                    {'sectionId': child, 'sectionNumber': '1.1', 'sectionTitle': 'Details', 'level': 2,
                     'isVoid': False, 'parentSectionId': root, 'childSectionIds': [], 'references': []}],
                'tables': [{'tableId': number + '-Rel-18-table-1', 'tableNumber': '1',
                            'tableCaption': 'Table', 'sectionId': child}],
                'figures': [{'figureId': number + '-Rel-18-figure-1', 'figureNumber': '1',
                             'figureCaption': 'Figure', 'sectionId': root}]}

    def test_all_eleven_relation_values_match_real_jsonld_generator(self):
        data = self.data()
        producer = self.generator
        generated = [producer.generate_sections([data], producer.build_referenced_by([data]),
                     producer.build_contains([data], 'tables', 'tableId'),
                     producer.build_contains([data], 'figures', 'figureId')),
                     producer.generate_tables([data]), producer.generate_figures([data]),
                     producer.generate_spec_extensions([data])]
        source = Graph()
        for document in generated:
            source += gate.require_core_rdf_targets(gate.canonical_document(document))
        projected = gate.require_core_rdf_targets(gate.project_ts_document(data))
        names = ['belongsToSpec', 'hasSection', 'parentSection', 'hasSubSection',
                 'referencesSection', 'referencedBySection', 'containsTable', 'containsFigure',
                 'tableInSection', 'figureInSection', 'specInRelease']
        predicates = {gate.TDOC[name] for name in names}

        def values(graph):
            # The direct loader joins by section/table/figure identity properties,
            # not JSON-LD IRIs. Normalize only the projection's established local
            # IRI spellings to compare each represented source relationship.
            def normalize(term):
                return str(term).replace('#spec/38_211-Rel-18', '#spec/38_211/Rel-18').replace(
                    '#table/', '#ts_table/').replace('#figure/', '#ts_figure/')
            return {(normalize(s), str(p), normalize(o)) for s, p, o in graph if p in predicates}

        self.assertEqual({p for _, p, _ in projected if p in predicates}, predicates)
        self.assertEqual(values(projected), values(source))

    def test_hierarchy_uses_actual_loader_parent_field(self):
        data = self.data()
        # Direct loaders construct HAS_SUB_SECTION from parentSectionId. A stale
        # redundant child list must not alter the projected loader relation.
        data['sections'][0]['childSectionIds'] = ['not-a-real-child']
        document = gate.project_ts_document(data)
        parent = document['@graph'][1]
        self.assertEqual(parent['hasSubSection'], ['tdoc:section/38.211-Rel-18-1.1'])
        self.assertNotIn('not-a-real-child', str(document))

    def test_cross_file_incoming_references_and_no_fabricated_targets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for wg in ('RAN4', 'RAN5'):
                directory = root / 'ontology/output/tsg/RAN/formal/parsed_ts' / wg
                directory.mkdir(parents=True)
                first, second = self.data(), self.data('38.212')
                target = second['sections'][1]['sectionId']
                source = first['sections'][0]['sectionId']
                dangling = '38.299-Rel-18-99'
                first['sections'][0]['references'] += [target, target, dangling]
                for data in (first, second):
                    (directory / ('ts_' + data['spec_number'] + '_Rel-18.json')).write_text(json.dumps(data))
                docs = list(gate.documents(root, wg, 3))
                graph = Graph()
                for _, document in docs:
                    graph += gate.require_core_rdf_targets(document)
                source_iri = gate.TDOC['section/' + source]
                target_iri = gate.TDOC['section/' + target]
                self.assertIn((target_iri, gate.TDOC.referencedBySection, source_iri), graph)
                self.assertIn((source_iri, gate.TDOC.referencesSection, target_iri), graph)
                self.assertFalse(list(graph.triples((gate.TDOC['section/' + dangling], None, None))))
                target_row = next(row for _, document in docs for row in document['@graph']
                                  if row['@id'] == 'tdoc:section/' + target)
                self.assertEqual(target_row['referencedBySection'].count('tdoc:section/' + source), 1)

    def test_reference_index_is_removed_on_completion_error_and_close(self):
        with tempfile.TemporaryDirectory() as fixture:
            root = Path(fixture)
            path = root / 'ts_38.211_Rel-18.json'
            path.write_text(json.dumps(self.data()))
            original_temporary = tempfile.TemporaryDirectory
            directories = []

            def temporary(**kwargs):
                instance = original_temporary(**kwargs)
                directories.append(Path(instance.name))
                return instance

            with patch.object(gate.tempfile, 'TemporaryDirectory', side_effect=temporary):
                self.assertEqual(len(list(gate.direct_ts_documents([path]))), 1)
                partial = gate.direct_ts_documents([path])
                next(partial)
                partial.close()
                broken = self.data()
                broken['tables'][0].pop('tableNumber')
                path.write_text(json.dumps(broken))
                with self.assertRaises(KeyError):
                    list(gate.direct_ts_documents([path]))
            self.assertEqual(len(directories), 3)
            self.assertTrue(all(not directory.exists() for directory in directories))


class ConnectedHubTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shapes = Graph().parse(gate.ROOT / 'ontology/schema/tdoc-ontology-shapes.ttl')

    def rows(self):
        return [{'@id': 'tdoc:spec/38_211', '@type': 'tdoc:Spec', 'specNumber': '38.211'},
                {'@id': 'tdoc:release/Rel_19', '@type': 'tdoc:Release', 'releaseName': 'Rel-19'},
                {'@id': 'tdoc:spec/38_211/Rel-19', '@type': 'tdoc:Spec', 'specNumber': '38.211',
                 'specRelease': 'Rel-19', 'inReleaseOf': 'tdoc:spec/38_211',
                 'specInRelease': 'tdoc:release/Rel_19'}]

    def check(self, rows):
        # One generated node per file also exercises cross-file lookup.
        docs = (gate.canonical_document({'@graph': [row]}) for row in rows)
        return gate.validate_hub_contract(docs, self.shapes)

    def test_connected_profile_retains_original_logic_type_and_sparql(self):
        profile = gate.hub_profile(self.shapes)
        for predicate in (gate.SH.xone, gate.SH['class'], gate.SH.node, gate.SH.sparql):
            self.assertTrue(any(profile.triples((None, predicate, None))), str(predicate))
        self.assertEqual(set(profile.objects(None, gate.SH.sparql)),
                         set(self.shapes.objects(gate.TDOC.SpecHybridShape, gate.SH.sparql)))
        self.assertIn((gate.TDOC.InReleaseOfHubTargetShape, gate.SH['class'], gate.TDOC.Spec), profile)

    def test_valid_generated_reference_hub_and_variant_pass(self):
        result = self.check(self.rows())
        self.assertEqual(result['variants'], 1)
        self.assertEqual(result['spec_nodes'], 2)
        self.assertFalse(result['full_corpus_shacl_conformance'])

    def test_missing_or_wrong_type_hub_fails(self):
        rows = self.rows()
        for replacement in (None, {**rows[0], '@type': 'tdoc:Meeting'}):
            with self.subTest(replacement=replacement), self.assertRaisesRegex(ValueError, 'SHACL hub contract'):
                self.check(([replacement] if replacement else []) + rows[1:])

    def test_hybrid_role_and_target_types_are_enforced(self):
        for mutate in (lambda rows: rows[0].update(specRelease='Rel-18'),
                       lambda rows: rows[2].pop('inReleaseOf'),
                       lambda rows: rows[1].update({'@type': 'tdoc:Meeting'}),
                       lambda rows: rows[2].pop('specRelease')):
            rows = self.rows(); mutate(rows)
            with self.subTest(rows=rows), self.assertRaisesRegex(ValueError, 'SHACL hub contract'):
                self.check(rows)

    def test_wrong_variant_type_cannot_hide_beside_another_valid_variant(self):
        rows = self.rows()
        rows.append({**rows[2], '@id': 'tdoc:spec/wrong-type', '@type': 'tdoc:Meeting'})
        with self.assertRaisesRegex(ValueError, 'explicit Spec type'):
            self.check(rows)

    def test_original_sparql_number_and_release_checks_are_executed(self):
        for index, field, value in [(0, 'specNumber', '38.212'), (1, 'releaseName', 'Rel-18')]:
            rows = self.rows(); rows[index][field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'SHACL hub contract'):
                self.check(rows)

    def test_duplicate_release_key_is_checked_across_connected_bundles(self):
        rows = self.rows(); rows.append({**rows[2], '@id': 'tdoc:spec/duplicate'})
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.check(rows)

    def test_graphs_stay_bounded_and_temporary_index_is_removed_on_failure(self):
        rows = self.rows()
        second = [{**row, '@id': row['@id'].replace('38_211', '38_212'),
                   **({'specNumber': '38.212'} if 'specNumber' in row else {}),
                   **({'inReleaseOf': 'tdoc:spec/38_212'} if 'inReleaseOf' in row else {})}
                  for row in self.rows() if row['@type'] != 'tdoc:Release']
        sizes = []
        original_validate = gate.validate
        def capture(graph, **kwargs):
            sizes.append(len(graph))
            return original_validate(graph, **kwargs)
        with patch.object(gate, 'validate', side_effect=capture):
            self.assertEqual(self.check(rows + second)['variants'], 2)
        self.assertTrue(sizes)
        self.assertLessEqual(max(sizes), 10)
        original_temporary = tempfile.TemporaryDirectory
        directories = []
        def temporary(**kwargs):
            instance = original_temporary(**kwargs)
            directories.append(Path(instance.name))
            return instance
        with patch.object(gate.tempfile, 'TemporaryDirectory', side_effect=temporary):
            with self.assertRaisesRegex(ValueError, 'SHACL hub contract'):
                self.check(rows[1:])
        self.assertTrue(directories)
        self.assertTrue(all(not path.exists() for path in directories))

    def test_missing_references_cannot_be_synthesized_from_parsed_ts(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, 'requires Phase-1 reference JSON-LD'):
                list(gate.hub_documents(Path(directory), 'RAN1'))

    def test_direct_ts_projection_contains_no_fabricated_reference_targets(self):
        document = gate.project_ts_document({'spec_number': '38.211', 'release': 'Rel-19',
                                            'sections': [], 'tables': [], 'figures': []})
        self.assertEqual(len(document['@graph']), 1)
        with self.assertRaisesRegex(ValueError, 'SHACL hub contract'):
            gate.validate_hub_contract([document], self.shapes)



class MultiWgPhase7Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = gate.ROOT / 'scripts/tsg/RAN/formal/RAN1/phase-7/validation'
        cls.modules = {}
        for name, filename in [('kg', '03_validate_kg_connection.py'), ('text', '02_spot_check_text.py')]:
            spec = importlib.util.spec_from_file_location('phase7_' + name, base / filename)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cls.modules[name] = module

    def test_caption_reference_retains_omml_and_annotated_equation_objects(self):
        from docx import Document
        from docx.enum.style import WD_STYLE_TYPE
        from docx.oxml import OxmlElement
        module = self.modules['text']
        doc = Document()
        for style in ('TH', 'TF'):
            doc.styles.add_style(style, WD_STYLE_TYPE.PARAGRAPH)
        doc.add_heading('1 Scope', level=1)
        caption = doc.add_paragraph('Table 1: spacing ', style='TH')
        math = OxmlElement('m:oMath')
        run = OxmlElement('m:r')
        text = OxmlElement('m:t')
        text.text = 'Δf=1.25 kHz'
        run.append(text)
        math.append(run)
        caption._p.append(math)
        deleted = OxmlElement('w:del')
        deleted_run = OxmlElement('w:r')
        deleted_text = OxmlElement('w:t')
        deleted_text.text = 'removed caption value'
        deleted_run.append(deleted_text)
        deleted.append(deleted_run)
        caption._p.append(deleted)
        figure = doc.add_paragraph('Figure 1: cyclic shift ', style='TF')
        equation = OxmlElement('w:object')
        equation.set(module.docx_text.EQUATION_TEXT, 'N_CS=13')
        figure._p.append(equation)
        reference = module.extract_section_text_independent(Path('fixture.docx'), '38.211', '1',
                                                            document=doc)
        self.assertTrue(reference['found'])
        self.assertIn('Δf=1.25 kHz', reference['text'])
        self.assertIn('N_CS=13', reference['text'])
        self.assertNotIn('removed caption value', reference['text'])
        self.assertTrue(reference['has_math'])
        self.assertEqual(reference['omml_para_count'], 1)
        self.assertEqual(reference['total_para_count'], 2)

    def test_spot_check_opens_one_source_once_for_several_sampled_sections(self):
        from docx import Document
        module = self.modules['text']
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'source.docx'
            doc = Document()
            samples = []
            for number, body in [('1', 'first section body'), ('2', 'second section body')]:
                doc.add_heading(f'{number} Scope', level=1)
                doc.add_paragraph(body)
                samples.append({'chunkId': f'38.211-{number}-001', 'sectionId': f'38.211-{number}',
                                'specNumber': '38.211', 'sectionNumber': number, 'text': body,
                                'chunkIndex': 1, 'totalChunks': 1, 'tokenCount': 4})
            doc.save(source)
            with patch.object(module, 'load_all_chunks', return_value=samples), \
                    patch.object(module, 'select_samples', return_value=list(reversed(samples))), \
                    patch.object(module, 'find_docx_paths', return_value=[source]), \
                    patch.object(module, 'OUTPUT_PATH', root / 'check.json'), \
                    patch.object(module.docx_text, 'open_document', wraps=module.docx_text.open_document) as opened, \
                    patch.object(sys, 'argv', ['spot-check']), redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(), 0)
            opened.assert_called_once_with(str(source))
            report = json.loads((root / 'check.json').read_text())
            self.assertEqual(report['summary'], {'pass': 2, 'warn': 0, 'fail': 0, 'skip': 0})

    def test_direct_ts_kg_input_checks_actual_edition(self):
        module = self.modules['kg']
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / 'ts_38.211_Rel-18.json'
            data = {'spec_number': '38.211', 'release': 'Rel-18', 'sections': [
                {'sectionId': '38.211-Rel-18-1', 'sectionNumber': '1'}]}
            path.write_text(json.dumps(data))
            with patch.object(module, 'PARSED_TS_BASE', root):
                self.assertEqual(module.load_phase3_section_ids(), {'38.211-Rel-18-1'})
                data['release'] = 'Rel-19'
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, 'edition differ'):
                    module.load_phase3_section_ids()

    def test_text_reference_uses_duplicate_identity_in_source_order(self):
        module = self.modules['text']
        refs = [dict(found=True, text='first', has_math=False, omml_para_count=0, total_para_count=1, table_count=0),
                dict(found=True, text='second', has_math=True, omml_para_count=1, total_para_count=2, table_count=1)]
        with patch.object(module, 'extract_section_text_independent', side_effect=refs):
            result = module.extract_sources_independent(['part1', 'part2'], '38.211', '1', '38.211-1-dup2')
        self.assertEqual(result['text'], 'second')
        self.assertEqual(result['total_para_count'], 2)
        self.assertTrue(result['has_math'])
        with patch.object(module, 'extract_section_text_independent', side_effect=refs):
            first = module.extract_sources_independent(['part1', 'part2'], '38.211', '1', '38.211-1')
        self.assertEqual(first['text'], 'first')

    def test_text_reference_uses_actual_docx_parts_without_merging_repeated_sections(self):
        from docx import Document
        module = self.modules['text']
        with tempfile.TemporaryDirectory() as temporary:
            paths = []
            for index, text in enumerate(('first source body', 'second source body'), 1):
                path = Path(temporary) / f'part{index}.docx'
                doc = Document()
                doc.add_heading('1 Scope', level=1)
                doc.add_paragraph(text)
                doc.save(path)
                paths.append(path)
            first = module.extract_sources_independent(paths, '38.211', '1', '38.211-1')
            second = module.extract_sources_independent(paths, '38.211', '1', '38.211-1-dup2')
            self.assertIn('first source body', first['text'])
            self.assertNotIn('second source body', first['text'])
            self.assertIn('second source body', second['text'])
            self.assertNotIn('first source body', second['text'])
            self.assertFalse(module.extract_sources_independent(paths, '38.211', '1', '38.211-1-dup3')['found'])

    def test_stage_coverage_uses_shared_validation_for_every_wg(self):
        import yaml
        stages = yaml.safe_load((gate.ROOT / 'scripts/common/bootstrap/stages.yaml').read_text())['stages']
        by_id = {row['id']: row for row in stages}
        for ident in ['p1.shacl', 'p3.shacl', 'p4.shacl', 'p5.shacl', 'p7.check.text', 'p7.check.kg']:
            self.assertEqual(by_id[ident]['wgs'], 'RAN')


if __name__ == '__main__':
    unittest.main()
