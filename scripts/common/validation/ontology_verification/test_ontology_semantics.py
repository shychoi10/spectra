"""test_ontology_semantics.py — source-located entities and executable SHACL scope.

Spec: ontology/schema/tdoc-ontology.ttl and tdoc-ontology-shapes.ttl.
Ontology: release-keyed ownership, source-located entities, assessed evidence.
Cycle: actual schema + discriminating valid/invalid fixtures → SHACL/OWL checks.
배경: semantic constraints must reject identity-collapsing source relationships.
사용: python3 -B -m unittest discover -s scripts/common/validation/ontology_verification -p test_ontology_semantics.py
LLM 호출: 없음.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from pyshacl.entrypoints import meta_validate
from rdflib import Graph, Namespace, RDF, RDFS, URIRef
from rdflib.collection import Collection
from rdflib.namespace import OWL

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checkers import check_doc_consistency, check_instances, check_structure, check_syntax

ROOT = Path(__file__).resolve().parents[4]
CORE = ROOT / "ontology/schema/tdoc-ontology.ttl"
SHAPES = CORE.with_name("tdoc-ontology-shapes.ttl")
T = Namespace("https://w3id.org/spectra#")
E = Namespace("urn:ontology-test:")
PREFIX = '@prefix t: <https://w3id.org/spectra#> . @prefix e: <urn:ontology-test:> . '
HYBRID = '''
e:hub a t:Spec ; t:specNumber "38.321" .
e:variant a t:Spec ; t:specNumber "38.321" ; t:specRelease "Rel-19" ;
    t:inReleaseOf e:hub ; t:specInRelease e:release .
e:release a t:Release ; t:releaseName "Rel-19" .
e:section a t:Section ; t:belongsToSpec e:variant ; t:specNumber "38.321" .
'''
PROCEDURE = '''e:proc a t:Procedure ; t:procedureName "BFR Procedure" ;
    t:specNumber "38.321" ; t:sectionNumber "5.17" ; t:granularity "item" ;
    t:definedInSection e:section .'''


class OntologySemanticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = Graph().parse(CORE)
        cls.shapes = Graph().parse(SHAPES)
        # Check the shape grammar itself, before testing data inference. OWL-RL
        # applied to the shapes would add sameAs statements to path blank nodes.
        conforms, _, report = meta_validate(cls.shapes, inference="none")
        if not conforms:
            raise AssertionError(str(report))

    def graph(self, body):
        return Graph().parse(data=PREFIX + body, format="turtle")

    def test_document_resolution_scope_has_resolution_domain_and_closed_values(self):
        self.assertIn((T.resolutionScope, RDFS.domain, T.Resolution), self.schema)
        self.assertTrue(self.conforms('e:event a t:Resolution ; t:resolutionScope "document_disposition" .')[0])
        self.assertFalse(self.conforms('e:event a t:Resolution ; t:resolutionScope "unreviewed_approval" .')[0])

    def conforms(self, body, inference="rdfs"):
        result, _, report = validate(
            self.graph(body), shacl_graph=self.shapes, ont_graph=self.schema,
            inference=inference, do_owl_imports=False, meta_shacl=False,
        )
        return bool(result), str(report)

    def test_entity_source_identifiers_preserve_independent_types(self):
        for name in ("RRCParameter", "CapabilityItem", "Procedure",
                     "PerformanceRequirement", "ConformanceTest"):
            with self.subTest(entity=name):
                locator = ' ; t:sectionNumber "5.17"' if name in ("Procedure", "ConformanceTest") else ""
                graph = self.schema + self.graph(
                    f'e:entity a t:{name} ; t:specNumber "38.321"{locator} .')
                DeductiveClosure(OWLRL_Semantics).expand(graph)
                self.assertNotIn((E.entity, RDF.type, T.Spec), graph)
                self.assertNotIn((E.entity, RDF.type, T.Section), graph)

    def test_source_located_procedure_conforms_before_and_after_inference(self):
        for inference in ("none", "rdfs", "owlrl"):
            with self.subTest(inference=inference):
                conforms, report = self.conforms(HYBRID + PROCEDURE, inference)
                self.assertTrue(conforms, report)

    def test_assessed_source_unit_preserves_its_scope_under_inference(self):
        body = HYBRID + '''e:unit a t:SourceUnit ;
            t:sourceUnitTitle "Elementary Procedure Definitions" ;
            t:specNumber "38.321" ; t:sectionNumber "9.3.3" ;
            t:granularity "item" ; t:sourceUnitInSection e:section .'''
        result, report = self.conforms(body)
        self.assertTrue(result, report)
        graph = self.schema + self.graph(body)
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        for kind in (T.Procedure, T.Section, T.Spec):
            self.assertNotIn((E.unit, RDF.type, kind), graph)
        self.assertFalse(self.conforms(body + 'e:unit a t:Procedure .')[0])
        self.assertFalse(self.conforms(body.replace(' ; t:sourceUnitInSection e:section', ''))[0])

    def test_resolution_markers_preserve_non_agreement_kinds(self):
        for kind in ("WorkingAssumption", "Conclusion"):
            with self.subTest(kind=kind):
                graph = self.schema + self.graph(
                    f'e:resolution a t:{kind} ; t:hasFFS true ; t:hasTBD false .')
                DeductiveClosure(OWLRL_Semantics).expand(graph)
                self.assertIn((E.resolution, RDF.type, T.Resolution), graph)
                self.assertNotIn((E.resolution, RDF.type, T.Agreement), graph)

    def test_agenda_meeting_locator_preserves_artifact_type(self):
        graph = self.schema + self.graph(
            'e:agenda a t:AgendaItem ; t:meetingNumber "120" .')
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertNotIn((E.agenda, RDF.type, T.Meeting), graph)

    def test_registered_and_reported_agendas_preserve_reused_document_contexts(self):
        self.assertNotIn((T.reportedUnderAgenda, RDF.type, OWL.FunctionalProperty), self.schema)
        self.assertIn((T.reportedUnderAgenda, RDFS.domain, T.Tdoc), self.schema)
        self.assertIn((T.reportedUnderAgenda, RDFS.range, T.AgendaItem), self.schema)
        graph = self.schema + self.graph('''
            e:document a t:Summary ; t:belongsTo e:registered ;
                t:reportedUnderAgenda e:reported1, e:reported2 .
            e:registered a t:AgendaItem .
            e:reported1 a t:AgendaItem . e:reported2 a t:AgendaItem .''')
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertNotIn((E.reported1, OWL.sameAs, E.reported2), graph)
        self.assertEqual(set(graph.objects(E.document, T.belongsTo)), {E.registered})
        self.assertEqual(set(graph.objects(E.document, T.reportedUnderAgenda)),
                         {E.reported1, E.reported2})

    def test_chart_path_domain_covers_observed_chart_asset(self):
        expression = self.schema.value(T.filePath, RDFS.domain)
        self.assertEqual({T.Figure, T.Table, T.Chart}, set(Collection(
            self.schema, self.schema.value(expression, OWL.unionOf))))

    def test_joint_moderators_preserve_distinct_company_identities(self):
        graph = self.schema + self.graph('''
            e:summary a t:Summary ; t:moderatedBy e:CMCC, e:Lenovo .
            e:CMCC a t:Company ; <http://www.w3.org/2002/07/owl#differentFrom> e:Lenovo .
            e:Lenovo a t:Company .
        ''')
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertNotIn((E.CMCC, OWL.sameAs, E.Lenovo), graph)
        self.assertNotIn((E.Lenovo, OWL.sameAs, E.CMCC), graph)

    def test_feature_distinction_rejects_self_reference_without_class_disjointness(self):
        self.assertIn((T.disjointWith, RDF.type, OWL.SymmetricProperty), self.schema)
        self.assertIn((T.disjointWith, RDF.type, OWL.IrreflexiveProperty), self.schema)
        distinct = '''e:one a t:Feature ; t:featureName "One" ;
                t:introducedInRelease "Rel-15" ; t:disjointWith e:two .
            e:two a t:Feature ; t:featureName "Two" ; t:introducedInRelease "Rel-15" .'''
        self.assertTrue(self.conforms(distinct)[0])
        self.assertFalse(self.conforms(distinct.replace('t:disjointWith e:two',
                                                       't:disjointWith e:one'))[0])
        graph = self.schema + self.graph(distinct)
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertIn((E.two, T.disjointWith, E.one), graph)
        self.assertNotIn((E.one, OWL.disjointWith, E.two), graph)

    def test_feature_components_cover_all_five_entity_classes(self):
        expected = {T.Section, T.RRCParameter, T.CapabilityItem, T.Procedure,
                    T.PerformanceRequirement, T.ConformanceTest}
        for prop, predicate in ((T.hasComponent, RDFS.range), (T.partOfFeature, RDFS.domain)):
            expression = self.schema.value(prop, predicate)
            self.assertEqual(expected, set(Collection(
                self.schema, self.schema.value(expression, OWL.unionOf))))
        graph = self.schema + self.graph('''
            e:feature t:hasPerfRequirement e:requirement ; t:hasConformanceTest e:test .
        ''')
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        for node in (E.requirement, E.test):
            self.assertIn((E.feature, T.hasComponent, node), graph)
            self.assertIn((node, T.partOfFeature, E.feature), graph)

    def test_observed_38355_asn1_source_conforms_and_unknown_source_fails(self):
        observed = 'e:ie a t:RRCParameter ; t:ieName "SL-TimeStamp" ; t:specNumber "38.355" ; t:granularity "item" .'
        conforms, report = self.conforms(observed)
        self.assertTrue(conforms, report)
        self.assertFalse(self.conforms(observed.replace('"38.355"', '"38.999"'))[0])

    def test_release_variant_requires_linked_release(self):
        self.assertFalse(self.conforms(HYBRID.replace(' ; t:specInRelease e:release', ''))[0])

    def test_release_variant_and_hub_share_spec_number(self):
        invalid = HYBRID.replace('e:hub a t:Spec ; t:specNumber "38.321"',
                                  'e:hub a t:Spec ; t:specNumber "38.331"')
        self.assertFalse(self.conforms(invalid)[0])

    def test_release_string_matches_release_node(self):
        invalid = HYBRID.replace('t:releaseName "Rel-19"', 't:releaseName "Rel-15"')
        self.assertFalse(self.conforms(invalid)[0])

    def test_release_node_requires_a_single_name(self):
        invalid = HYBRID.replace('t:releaseName "Rel-19"', 't:releaseName "Rel-19", "Rel-15"')
        self.assertFalse(self.conforms(invalid)[0])

    def test_duplicate_spec_release_keys_fail(self):
        duplicate = '''e:duplicate a t:Spec ; t:specNumber "38.321" ;
            t:specRelease "Rel-19" ; t:inReleaseOf e:hub ; t:specInRelease e:release .'''
        self.assertFalse(self.conforms(HYBRID + duplicate)[0])

    def second_spec(self):
        return '''e:otherHub a t:Spec ; t:specNumber "38.331" .
            e:otherVariant a t:Spec ; t:specNumber "38.331" ;
                t:specRelease "Rel-19" ; t:inReleaseOf e:otherHub ;
                t:specInRelease e:release .'''

    def test_top_level_section_owner_matches_has_section_without_merging_specs(self):
        valid = HYBRID + self.second_spec() + 'e:variant t:hasSection e:section .'
        self.assertTrue(self.conforms(valid)[0])
        invalid = valid.replace('e:variant t:hasSection', 'e:otherVariant t:hasSection')
        self.assertFalse(self.conforms(invalid)[0])
        multiple_owners = valid + 'e:otherVariant t:hasSection e:section .'
        self.assertFalse(self.conforms(multiple_owners)[0])
        graph = self.schema + self.graph(valid)
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertNotIn((E.variant, OWL.sameAs, E.otherVariant), graph)
        self.assertNotIn((E.hub, OWL.sameAs, E.otherHub), graph)

    def test_parent_and_child_sections_share_their_release_keyed_owner(self):
        valid = HYBRID + self.second_spec() + '''
            e:child a t:Section ; t:belongsToSpec e:variant ; t:specNumber "38.321" ;
                t:parentSection e:section .'''
        self.assertTrue(self.conforms(valid)[0])
        # 사본까지 함께 옮겨서 부모와 자식의 소속 불일치 하나만 남긴다.
        invalid = valid.replace('e:child a t:Section ; t:belongsToSpec e:variant ; t:specNumber "38.321"',
                                'e:child a t:Section ; t:belongsToSpec e:otherVariant ; t:specNumber "38.331"')
        self.assertFalse(self.conforms(invalid)[0])
        next_release = '''e:nextRelease a t:Release ; t:releaseName "Rel-20" .
            e:nextVariant a t:Spec ; t:specNumber "38.321" ;
                t:specRelease "Rel-20" ; t:inReleaseOf e:hub ;
                t:specInRelease e:nextRelease .'''
        wrong_release = valid.replace('e:child a t:Section ; t:belongsToSpec e:variant',
                                      'e:child a t:Section ; t:belongsToSpec e:nextVariant')
        self.assertFalse(self.conforms(wrong_release + next_release)[0])

    def test_section_spec_number_is_the_owner_copy(self):
        self.assertTrue(self.conforms(HYBRID)[0])
        missing = HYBRID.replace('t:belongsToSpec e:variant ; t:specNumber "38.321" .',
                                 't:belongsToSpec e:variant .')
        self.assertNotEqual(missing, HYBRID)
        wrong = HYBRID.replace('t:belongsToSpec e:variant ; t:specNumber "38.321"',
                               't:belongsToSpec e:variant ; t:specNumber "38.331"')
        extra = HYBRID.replace('t:belongsToSpec e:variant ; t:specNumber "38.321"',
                               't:belongsToSpec e:variant ; t:specNumber "38.321", "38.331"')
        for body, message in ((missing, "Section MUST carry exactly one specNumber"),
                              (wrong, "Section specNumber MUST equal"),
                              (extra, "Section MUST carry exactly one specNumber")):
            conforms, report = self.conforms(body)
            self.assertFalse(conforms)
            self.assertIn(message, str(report))

    def test_hub_does_not_carry_release_membership(self):
        self.assertFalse(self.conforms(HYBRID + 'e:hub t:specInRelease e:release .')[0])

    def test_versions_and_shape_import_are_synchronized(self):
        core_iri = URIRef("https://w3id.org/spectra")
        shape_iri = URIRef("https://w3id.org/spectra/shapes")
        core_version = self.schema.value(core_iri, OWL.versionInfo)
        shape_version = self.shapes.value(shape_iri, OWL.versionInfo)
        self.assertEqual(str(core_version), "7.2.0")
        self.assertEqual(str(core_version), str(shape_version))
        self.assertIn((shape_iri, OWL.imports, self.schema.value(core_iri, OWL.versionIRI)), self.shapes)
        date = URIRef("http://purl.org/dc/elements/1.1/date")
        self.assertEqual(str(self.schema.value(core_iri, date)), "2026-11-12")
        self.assertEqual(str(self.shapes.value(shape_iri, date)), "2026-11-12")

    def evidence(self):
        return ('t:evidencePath "data/minutes.docx" ; '
                't:evidenceSha256 "' + 'a' * 64 + '" ; '
                't:evidenceLocator "XML w:p[1513:1521], zero-based" ; '
                't:evidenceQuote "R1-2601678 was withdrawn. R1-2601728 was agreed."')

    def disposition(self, code="agreed", status="source_verified"):
        return f'''e:decision a t:Resolution ; t:references e:withdrawn, e:accepted .
            e:d a t:DecisionDisposition ; t:dispositionId "d" ;
                t:dispositionOf e:decision ; t:dispositionTarget e:accepted ;
                t:targetTdocNumber "R1-2601728" ; t:dispositionCode "{code}" ;
                t:evidenceStatus "{status}" ; t:assessmentMethod "exact target clause" ;
                {self.evidence()} .'''

    def test_source_grounded_disposition_conforms(self):
        result, report = self.conforms(self.disposition())
        self.assertTrue(result, report)

    def test_explicit_nonapproval_document_dispositions_have_distinct_codes(self):
        for code in ('not_treated', 'merged', 'not_concluded', 'replied_to'):
            with self.subTest(code=code):
                self.assertTrue(self.conforms(self.disposition(code=code))[0])

    def test_citation_does_not_entail_agreement_of_every_target(self):
        graph = self.schema + self.graph(self.disposition())
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertIn((E.d, T.dispositionTarget, E.accepted), graph)
        self.assertNotIn((E.d, T.dispositionTarget, E.withdrawn), graph)
        self.assertNotIn((E.decision, T.dispositionTarget, E.withdrawn), graph)

    def test_verified_claim_requires_exact_evidence_contract(self):
        body = self.disposition()
        for invalid in (body.replace('a' * 64, 'not-a-hash'),
                        body.replace('t:evidenceQuote "R1-2601678 was withdrawn. R1-2601728 was agreed."',
                                     't:evidenceQuote ""'),
                        body.replace('t:evidenceLocator "XML w:p[1513:1521], zero-based" ;', ''),
                        body.replace('"source_verified"', '"verified"')):
            with self.subTest(body=invalid):
                self.assertFalse(self.conforms(invalid)[0])

    def test_pending_disposition_preserves_ambiguity_and_rejects_agreed(self):
        self.assertFalse(self.conforms(self.disposition(status="pending"))[0])
        result, report = self.conforms(self.disposition(code="ambiguous", status="pending"))
        self.assertTrue(result, report)

    def test_verified_feature_assertion_supports_multiple_evidence_fragments(self):
        body = f'''e:claim a t:FeatureAssertion ; t:evidenceStatus "source_verified" ;
            t:assessmentMethod "two specification source spans" ;
            t:assertionSubject e:capability ; t:assertionObject e:ie ;
            t:assertionPredicateIRI "https://w3id.org/spectra#definedByIE"^^<http://www.w3.org/2001/XMLSchema#anyURI> ;
            t:hasEvidence e:fragment1, e:fragment2 .
            e:fragment1 a t:EvidenceFragment ; {self.evidence()} .
            e:fragment2 a t:EvidenceFragment ; {self.evidence()} .'''
        result, report = self.conforms(body)
        self.assertTrue(result, report)
        graph = self.schema + self.graph(body)
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertNotIn((E.capability, T.definedByIE, E.ie), graph)
        for wrong_type in (T.TRImpact, T.DecisionDisposition, T.Resolution):
            self.assertNotIn((E.fragment1, RDF.type, wrong_type), graph)
            self.assertNotIn((E.claim, RDF.type, wrong_type), graph)

    def test_pending_tr_claim_uses_candidate_targets(self):
        body = '''e:claim a t:TRImpact ; t:trImpactId "38.885-38.211" ;
            t:impactType "NewTS" ; t:evidenceStatus "pending" ;
            t:assessmentMethod "source review queue" ; t:candidateImpactsSpec e:hub .
            e:hub a t:Spec ; t:specNumber "38.211" .'''
        result, report = self.conforms(body)
        self.assertTrue(result, report)
        graph = self.schema + self.graph(body)
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertNotIn((E.claim, T.impactsSpec, E.hub), graph)
        self.assertFalse(self.conforms(body.replace('t:candidateImpactsSpec', 't:impactsSpec'))[0])
        self.assertFalse(self.conforms(body + 'e:hub t:specImpactedBy e:claim .')[0])

    def test_tr_recommendation_has_its_own_meaning_and_generic_evidence_type(self):
        body = f'''e:record a t:EvidenceAssertion ; t:assertionId "tr-recommendation" ;
            t:evidenceStatus "source_verified" ; t:assessmentMethod "explicit source recommendation" ;
            t:assertionSubject e:report ; t:assertionObject e:spec ;
            t:assertionPredicateIRI "https://w3id.org/spectra#recommendsChangeToSpec"^^<http://www.w3.org/2001/XMLSchema#anyURI> ;
            {self.evidence()} .
            e:report t:recommendsChangeToSpec e:spec .
            e:spec a t:Spec ; t:specNumber "38.211" .'''
        result, report = self.conforms(body)
        self.assertTrue(result, report)
        graph = self.schema + self.graph(body)
        DeductiveClosure(OWLRL_Semantics).expand(graph)
        self.assertIn((E.report, T.discussesSpec, E.spec), graph)
        self.assertNotIn((E.record, RDF.type, T.FeatureAssertion), graph)
        self.assertNotIn((E.record, RDF.type, T.TRImpact), graph)
        self.assertNotIn((E.report, T.impactsSpec, E.spec), graph)
        self.assertFalse(self.conforms(body.replace('t:assertionObject e:spec ;', ''))[0])

    def test_verified_causal_tr_requires_spec_and_source_evidence(self):
        body = f'''e:claim a t:TRImpact ; t:trImpactId "38.885-38.211" ;
            t:impactType "NewTS" ; t:evidenceStatus "source_verified" ;
            t:verifiedImpactScope "new_specification" ;
            t:assessmentMethod "explicit source reference" ; {self.evidence()} ;
            t:impactsSpec e:hub . e:hub a t:Spec ; t:specNumber "38.211" .'''
        result, report = self.conforms(body)
        self.assertTrue(result, report)
        self.assertFalse(self.conforms(body.replace('t:verifiedImpactScope "new_specification" ;', ''))[0])
        self.assertFalse(self.conforms(body.replace('"new_specification"', '"unreviewed_operation"'))[0])
        self.assertFalse(self.conforms(body.replace('"new_specification"', '"explicit_no_change"'))[0])
        self.assertFalse(self.conforms(body.replace(' ;\n            t:impactsSpec e:hub', ''))[0])

    def test_nochange_is_a_claim_and_does_not_imply_causal_impact(self):
        body = '''e:claim a t:TRImpact ; t:trImpactId "38.885-none" ;
            t:impactType "NoChange" ; t:evidenceStatus "pending" ;
            t:assessmentMethod "source review queue" .'''
        result, report = self.conforms(body)
        self.assertTrue(result, report)
        self.assertFalse(self.conforms(body + 'e:claim t:impactsSpec e:hub . e:hub a t:Spec ; t:specNumber "38.211" .')[0])

    def test_topical_candidate_preserves_pending_retrieval_semantics(self):
        body = '''e:claim a t:TRImpact ; t:trImpactId "38.805-38.413" ;
            t:impactType "TopicalCandidate" ; t:evidenceStatus "pending" ;
            t:assessmentMethod "two hop topical retrieval" ; t:candidateImpactsSpec e:hub .
            e:hub a t:Spec ; t:specNumber "38.413" .'''
        self.assertTrue(self.conforms(body)[0])
        self.assertFalse(self.conforms(body.replace('t:candidateImpactsSpec', 't:impactsSpec'))[0])
        self.assertFalse(self.conforms(body.replace(' ; t:candidateImpactsSpec e:hub', ''))[0])
        self.assertFalse(self.conforms(body.replace('"pending"', '"source_verified"') +
            f'e:claim {self.evidence()} .')[0])


class DocConsistencyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.schema = self.root / "ontology/schema.ttl"
        self.schema.parent.mkdir()
        self.schema.write_text(
            '# Phase-1\n@prefix owl: <http://www.w3.org/2002/07/owl#> . '
            '<https://synthetic.invalid/schema#Example> a owl:Class .\n', encoding="utf-8")
        self.readme = self.root / "ontology/README.md"
        self.readme.write_text(
            '# Phase-1\n\n| Class | Description |\n| --- | --- |\n'
            '| Example | Synthetic declaration |\n', encoding="utf-8")

    def test_actual_matching_class_and_phase_declarations_pass(self):
        result = check_doc_consistency(self.schema, self.root)
        self.assertTrue(result.passed, result.issues)
        self.assertEqual(result.doc_classes, {"Example"})
        self.assertEqual(result.phase_mismatches, [])

    def test_missing_class_and_phase_declarations_are_reported(self):
        self.readme.write_text(
            '| Class | Description |\n| --- | --- |\n'
            '| Missing | Synthetic declaration |\n', encoding="utf-8")
        result = check_doc_consistency(self.schema, self.root)
        self.assertFalse(result.passed)
        self.assertEqual(result.missing_in_ttl, {"Missing"})
        self.assertEqual(len(result.phase_mismatches), 1)
        self.readme.unlink()
        missing_readme = check_doc_consistency(self.schema, self.root)
        self.assertFalse(missing_readme.passed)
        self.assertTrue(any("README.md" in issue for issue in missing_readme.issues))

    def test_phase_source_read_errors_cannot_be_reported_as_consistent(self):
        original_read = Path.read_text
        for error in (OSError, UnicodeError):
            with self.subTest(error=error.__name__):
                def fail_phase_source(path, *args, **kwargs):
                    if path == self.schema:
                        raise error("synthetic phase source read failure")
                    return original_read(path, *args, **kwargs)
                with patch.object(Path, "read_text", fail_phase_source):
                    result = check_doc_consistency(self.schema, self.root)
                self.assertFalse(result.passed)
                self.assertTrue(any("synthetic phase source read failure" in issue
                                    for issue in result.issues))


class ExecutableValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def write(self, name, content):
        path = Path(self.temp.name) / name
        path.write_text(content, encoding="utf-8")
        return path

    def test_empty_input_and_foreign_namespace_have_no_successful_focus(self):
        for body in ("", '@prefix wrong: <http://example.com/tdoc#> . <urn:p> a wrong:Procedure .'):
            with self.subTest(body=body):
                result = check_instances(self.write("input.ttl", body), CORE, SHAPES)
                self.assertFalse(result.passed)
                self.assertEqual(result.focus_nodes, 0)

    def test_valid_input_reports_focus_and_enforces_requested_scope(self):
        path = self.write("input.ttl", PREFIX + HYBRID + PROCEDURE)
        result = check_instances(path, CORE, SHAPES, required_classes=(str(T.Procedure),))
        self.assertTrue(result.passed, result.issues)
        self.assertGreater(result.focus_nodes, 0)
        self.assertFalse(check_instances(path, CORE, SHAPES,
                                        required_classes=(str(T.RRCParameter),)).passed)
        self.assertFalse(check_instances(path, CORE, SHAPES,
                                        required_classes=(str(T.Tdoc),)).passed)

    def test_cli_runs_shacl_and_returns_machine_readable_evidence(self):
        path = self.write("input.ttl", PREFIX + HYBRID + PROCEDURE)
        command = [sys.executable, "-B", str(CORE.parents[2] / "scripts/common/validation/ontology_verification/validate_ontology.py"),
                   "--check", "shacl", "--data", str(path), "--json"]
        run = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        result = json.loads(run.stdout)["result"]
        self.assertTrue(result["passed"])
        self.assertGreater(result["focus_nodes"], 0)
        invalid = self.write("invalid.ttl", "")
        command[command.index(str(path))] = str(invalid)
        self.assertEqual(subprocess.run(command, capture_output=True).returncode, 1)

    def test_empty_ontology_is_rejected(self):
        self.assertFalse(check_syntax(self.write("empty.ttl", "")).passed)

    def test_undeclared_datatype_domain_and_union_member_are_rejected(self):
        prefix = '@prefix t: <urn:local:> . @prefix owl: <http://www.w3.org/2002/07/owl#> . @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> . '
        for domain in ('t:Missing', '[ a owl:Class ; owl:unionOf ( t:Present t:Missing ) ]'):
            path = self.write("schema.ttl", prefix + f't:Present a owl:Class . t:p a owl:DatatypeProperty ; rdfs:domain {domain} .')
            self.assertFalse(check_structure(path).passed)

    def test_external_foaf_range_is_valid_in_email_ontology(self):
        self.assertTrue(check_structure(CORE.with_name("email-ontology.ttl")).passed)


if __name__ == "__main__":
    unittest.main()
