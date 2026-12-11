"""Source-semantic regression tests for Feature/capability assertions.

Spec: operations rulebook §3/§4. Uses actual locally retained standard sources.
No database writes, model calls, or network calls.
"""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from rdflib import Graph, RDF, URIRef
from feature_grounding import (ROOT, canonical_capability_name,
    current_capability_definitions, validate_evidence)
from load_feature_grounding import load_manifest
from common import axis
import ontology.rdf_mapping as export
import entity_loader_common as common


class FeatureGrounding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.fragments, cls.catalog = load_manifest()

    def test_every_definition_and_all_current_capabilities_have_source_evidence(self):
        assertions=self.manifest['assertions']
        self.assertEqual(len([r for r in assertions if r['kind']=='feature_definition']),22)
        caps={r['subject']['name'] for r in assertions if r['kind']=='capability_encoding'}
        self.assertEqual(len(caps),112)
        self.assertTrue(all(c in current_capability_definitions() for c in caps))
        self.assertTrue(all(r['evidenceStatus']=='source_verified' for r in assertions))

    def test_configuration_mention_is_not_a_capability_and_perbc_is_exact_source_alias(self):
        self.assertIsNone(canonical_capability_name('ltm-SchedulingRequestInfo-r19'))
        self.assertEqual(canonical_capability_name('codebookParametersfetype2PerBC-r17'),
                         'codebookParametersfetype2perBC-r17')
        payloads=[{'specNumber':'38.306','sectionNumber':'4.2.7.2','chunkId':'test',
                   'sectionId':'38.306-Rel-19-4.2.7.2','text':'ltm-SchedulingRequestInfo-r19'}]
        with patch.object(common,'iter_qdrant_points',return_value=iter(payloads)):
            self.assertEqual(list(common.extract_capability_items(None,'test',declared=['ltm-SchedulingRequestInfo-r19'])),[])

    def test_source_edit_or_quote_change_invalidates_verified_receipt(self):
        evidence=copy.deepcopy(next(iter(self.fragments.values())))
        evidence['evidenceQuote']+=' invented support'
        with self.assertRaises(ValueError):validate_evidence(evidence)

    def test_actual_relations_replace_the_three_global_supersession_claims(self):
        replacements=[r for r in self.manifest['assertions'] if r['kind']=='replacement_reconciliation']
        self.assertEqual(len(replacements),3)
        self.assertTrue(all(r['predicate'].endswith('#relatedFeature') for r in replacements))
        self.assertTrue(all(not f.get('replaced_by') for f in self.catalog['features']))
        ltm=[r for r in self.manifest['assertions'] if r['kind']=='feature_procedure' and r['object'].get('sectionNumber')=='5.18.35']
        self.assertEqual(len(ltm),1)

    def test_spcell_capability_scope_is_grounded_without_scell_substitution(self):
        assertions=[r for r in self.manifest['assertions']
                    if r['kind']=='feature_capability'
                    and r['object']['name']=='spCell-BFR-CBRA-r16']
        self.assertEqual(len(assertions),1)
        self.assertEqual(assertions[0]['subject']['name'],
                         'Beam Failure Detection / Recovery (Rel-15 base)')
        self.assertTrue(any('sending BFR MAC CE for SpCell BFR' in e['evidenceQuote']
                            for e in assertions[0]['evidenceRows']))
        paths=[ROOT/'ontology/config/domain_synonyms_base.json']
        paths.extend(axis.tree_path('ontology_config', wg=f'RAN{wg}', root=ROOT)/'domain_synonyms.json'
                     for wg in range(1,6))
        for path in paths:
            groups=json.loads(path.read_text())['synonyms']
            aliases=[group['capability_aliases']['SCell BFR'] for group in groups.values()
                     if 'SCell BFR' in group.get('capability_aliases',{})]
            self.assertEqual(aliases,[['maxNumberSCellBFR-r16','unifiedJointTCI-SCellBFR-r17']])

    def test_core_export_preserves_assertion_identity_and_unloaded_target_reference(self):
        g=Graph()
        a,_=export.add_node(g,'RAN2',['FeatureAssertion'],{'assertionId':'a','evidenceStatus':'source_verified'})
        self.assertTrue(str(a).endswith('/FeatureAssertion/a'))
        self.assertEqual(export.core_relationship_predicate('wasDerivedFrom'),URIRef('http://www.w3.org/ns/prov#wasDerivedFrom'))
        d,_=export.add_node(g,'RAN2',['DecisionDisposition'],{'dispositionId':'d','targetTdocNumber':'R2-1234567'})
        export.add_unloaded_disposition_references(g,'RAN2',[(d,'R2-1234567')],{})
        target=export.node_iri('RAN2','Tdoc','tdoc:R2-1234567')
        self.assertIn((d,export.SPECTRA.dispositionTarget,target),g)
        self.assertNotIn((target,RDF.type,export.SPECTRA.Tdoc),g)
        f1,_=export.add_node(g,'RAN1',['Feature'],{'featureName':'same feature'})
        f2,_=export.add_node(g,'RAN2',['Feature'],{'featureName':'same feature'})
        self.assertEqual(f1,f2)
        explicit=URIRef('urn:actual-loaded-target')
        g.set((d,export.SPECTRA.dispositionTarget,explicit))
        export.add_unloaded_disposition_references(g,'RAN2',[(d,'R2-1234567')],{})
        self.assertEqual(list(g.objects(d,export.SPECTRA.dispositionTarget)),[explicit])
        unit={'specNumber':'38.413','sectionNumber':'9.3.3','sourceUnitTitle':'Message formats','updatedAt':'old'}
        identity=export.pick_id('SourceUnit',unit)
        unit['updatedAt']='new'
        self.assertEqual(export.pick_id('SourceUnit',unit),identity)


if __name__=='__main__':unittest.main()
