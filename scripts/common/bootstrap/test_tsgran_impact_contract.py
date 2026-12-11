#!/usr/bin/env python3
"""test_tsgran_impact_contract.py — TSG_RAN 새 증거팩→판정→JSON-LD 인계 검사.

Spec: docs/common/process/internal_deployment_readiness.md fresh 구축.
Ontology: 기존 TopicalCandidate/undetermined 의미와 Spec 허브를 검증한다.
Cycle: Stage A evidence → B fixed adjudication → C JSON-LD.
배경: 호스트 DB·파싱물·과거 로그에 기대지 않는 source 인계 fixture.
사용: PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s scripts/common/bootstrap -p test_tsgran_impact_contract.py
LLM 호출: 없음. Qdrant client는 합성 stub, 실제 서비스에 접속하지 않는다.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from rdflib import Graph, Literal, Namespace, RDF, XSD

import prepare_inputs as prep

PARSER = prep.PROJECT_ROOT / 'scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser'
sys.path.insert(0, str(PARSER))
import impact_evidence_contract as contract


class TSGImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build = prep.load_module(PARSER / '03_build_impact_evidence.py', '_test_tsgran_build')
        cls.cluster = prep.load_module(PARSER / '04_cluster_impact_candidates.py', '_test_tsgran_cluster')
        cls.adjudicate = prep.load_module(PARSER / '05_adjudicate_grounded_impact.py', '_test_tsgran_adjudicate')
        cls.jsonld = prep.load_module(PARSER / '06_generate_grounded_jsonld.py', '_test_tsgran_jsonld')

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        # The actual producer main() parses CLI flags. Keep unittest discovery
        # arguments outside the synthetic command under test.
        argv = patch.object(sys, 'argv', ['06_generate_grounded_jsonld.py'])
        argv.start(); self.addCleanup(argv.stop)
        self.root = Path(temporary.name)
        self.parsed = contract.parsed_path(self.root)
        contract.atomic_json(self.parsed, {'documents': [{'trNumber': '38.889'}, {'trNumber': '38.890'}]})
        self.directory = self.root / 'logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence'

    def pack(self, number, *, strong=True):
        candidate = {'wg': 'RAN2', 'specNumber': '38.211', 'sectionNumber': '7.1',
                     'sectionTitle': 'Physical channel mapping', 'chunkId': 'fixture-chunk-1', 'score': .8, 'z': 4.,
                     'specReleases': ['Rel-19'], 'drivenBy': {'trSectionId': 'fixture-source-1', 'sectionTitle': 'Conclusions'}}
        return {'trNumber': number, 'trTitle': 'Fixture report', 'trStatus': 'Completed', 'targetRelease': 'Rel-19',
                'impactSections': [], 'tsCandidates': [candidate] if strong else [],
                'method': {'nullModel': {'familySize': 100}, 'embedModel': {'ran2_ts_sections': 'BAAI/bge-m3'}}}

    def build_packs(self):
        started = contract.begin_build(self.root, self.directory)
        for number in started['expected_trs']:
            contract.atomic_json(self.directory / f'{number}.json', self.pack(number, strong=number == '38.889'))
        return contract.finish_build(self.root, self.directory, started)

    def run_chain(self):
        mapping = self.root / 'ontology/input/tsg/RAN/formal/TR/TSG_RAN/tr_impact_grounded.json'
        output = self.root / 'ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_grounded_impact.jsonld'
        with patch.object(self.cluster, 'PROJECT_ROOT', self.root), patch.object(self.cluster, 'EVID_DIR', self.directory), \
                patch.object(self.cluster, 'OUT_PATH', self.directory / '_clusters.json'):
            self.cluster.main()
        with patch.object(self.adjudicate, 'PROJECT_ROOT', self.root), patch.object(self.adjudicate, 'EVID_DIR', self.directory), \
                patch.object(self.adjudicate, 'OUT_MAPPING', mapping), \
                patch.object(self.adjudicate, 'OUT_REPORT', self.directory / '_adjudication_report.md'):
            self.adjudicate.main()
        with patch.object(self.jsonld, 'PROJECT_ROOT', self.root), patch.object(self.jsonld, 'MAPPING_PATH', mapping), \
                patch.object(self.jsonld, 'OUTPUT_DIR', output.parent), patch.object(self.jsonld, 'OUTPUT_PATH', output):
            self.jsonld.main()
        return mapping, output

    def test_complete_fresh_chain_retains_existing_topical_and_undetermined_semantics(self):
        self.build_packs()
        mapping, output = self.run_chain()
        value = json.loads(mapping.read_text())
        self.assertEqual(len(value['edges']), 1)
        self.assertEqual(value['edges'][0]['impactType'], 'TopicalCandidate')
        self.assertEqual([row['trNumber'] for row in value['undetermined']], ['38.890'])
        document = json.loads(output.read_text())
        graph = document['@graph']
        self.assertEqual(sorted(row['@type'] for row in graph), ['Spec', 'TRImpact'])
        self.assertNotIn('tdoc:impactsSection', graph[0])
        rdf = Graph().parse(data=json.dumps(document), format='json-ld')
        core = Namespace('https://w3id.org/spectra#')
        # The actual main() serializer must preserve named classes and the
        # typed WG literal even though its local input context is prefix-only.
        self.assertIn((core['spec/38_211'], RDF.type, core.Spec), rdf)
        self.assertIn((core['spec/38_211'], core.wg,
                       Literal('RAN2', datatype=XSD.string)), rdf)
        impact = core['trimpact/38.889-38.211']
        self.assertIn((impact, RDF.type, core.TRImpact), rdf)
        self.assertIn((impact, core.candidateImpactsSpec, core['spec/38_211']), rdf)
        self.assertIn((impact, core.evidenceStatus, Literal('pending', datatype=XSD.string)), rdf)
        self.assertFalse(list(rdf.objects(impact, core.impactsSpec)))

    def test_prior_pack_is_preserved_but_never_consumed_outside_current_manifest(self):
        extra = self.directory / '38.999.json'
        contract.atomic_json(extra, self.pack('38.999'))
        before = extra.read_bytes()
        manifest = self.build_packs()
        self.assertEqual(manifest['ignored_prior_pack_files'], ['38.999.json'])
        self.assertEqual([row['trNumber'] for row in contract.load_packs(self.root, self.directory)[0]], ['38.889', '38.890'])
        mapping, _ = self.run_chain()
        self.assertNotIn('38.999', mapping.read_text())
        self.assertEqual(extra.read_bytes(), before)

    def test_jsonld_refuses_stale_mapping_manifest_and_incomplete_tr_coverage(self):
        self.build_packs()
        mapping, output = self.run_chain()
        original = json.loads(mapping.read_text())
        output_before = output.read_bytes()
        mutations = [lambda value: value['meta'].update(sourceEvidenceManifest={}),
                     lambda value: value.update(undetermined=[])]
        for mutate in mutations:
            value = copy.deepcopy(original); mutate(value); contract.atomic_json(mapping, value)
            with self.subTest(case=mutations.index(mutate)), patch.object(self.jsonld, 'PROJECT_ROOT', self.root), \
                    patch.object(self.jsonld, 'MAPPING_PATH', mapping), patch.object(self.jsonld, 'OUTPUT_DIR', output.parent), \
                    patch.object(self.jsonld, 'OUTPUT_PATH', output), self.assertRaises(ValueError):
                self.jsonld.main()
            self.assertEqual(output.read_bytes(), output_before)

    def test_missing_or_building_manifest_rejects_legacy_pack_glob(self):
        prior = self.directory / '38.889.json'
        contract.atomic_json(prior, self.pack('38.889'))
        before = prior.read_bytes()
        with self.assertRaisesRegex(ValueError, '파일 경로가 안전하지 않음'):
            contract.load_packs(self.root, self.directory)
        self.assertEqual(prior.read_bytes(), before)
        contract.begin_build(self.root, self.directory)
        with self.assertRaises(ValueError):
            contract.load_packs(self.root, self.directory)

    def test_input_changed_during_build_or_after_manifest_is_rejected(self):
        started = contract.begin_build(self.root, self.directory)
        contract.atomic_json(self.parsed, {'documents': [{'trNumber': '38.889'}]})
        with self.assertRaises(ValueError):
            contract.finish_build(self.root, self.directory, started)
        self.build_packs()
        contract.atomic_json(self.parsed, {'documents': [{'trNumber': '38.777'}]})
        with self.assertRaises(ValueError):
            contract.load_packs(self.root, self.directory)

    def test_changed_pack_or_incomplete_output_contract_is_rejected(self):
        self.build_packs()
        path = self.directory / '_build_manifest.json'
        valid = json.loads(path.read_text())
        for records in ([], valid['outputs'] + [valid['outputs'][0]], [{'path': '../escape.json'}]):
            contract.atomic_json(path, {**valid, 'outputs': records})
            with self.assertRaises(ValueError):
                contract.load_packs(self.root, self.directory)
        contract.atomic_json(path, valid)
        contract.atomic_json(self.directory / '38.889.json', self.pack('38.999'))
        with self.assertRaises(ValueError):
            contract.load_packs(self.root, self.directory)

    def test_empty_or_duplicate_parsed_scope_and_nan_outputs_are_rejected(self):
        for rows in ([], [{'trNumber': '38.889'}, {'trNumber': '38.889'}], [{'trNumber': '../escape'}]):
            contract.atomic_json(self.parsed, {'documents': rows})
            with self.assertRaises(ValueError):
                contract.begin_build(self.root, self.directory)
        with self.assertRaises(ValueError):
            contract.atomic_json(self.root / 'nan.json', {'score': float('nan')})
        self.assertFalse((self.root / 'nan.json').exists())

    def test_null_model_rejects_empty_zero_and_nonfinite_vectors(self):
        class Client:
            def __init__(self, count, vectors): self.total, self.vectors = count, vectors
            def count(self, *args, **kwargs): return SimpleNamespace(count=self.total)
            def scroll(self, *args, **kwargs): return [SimpleNamespace(vector=v) for v in self.vectors], None
        for count, vectors in ((0, []), (2, [[0., 0.], [0., 1.]]), (2, [[1., 0.], [float('nan'), 1.]]), (2, [[1., 0.]])):
            with self.subTest(count=count, vectors=vectors), self.assertRaises(ValueError):
                self.build.NullModel(Client(count, vectors))
        null = self.build.NullModel(Client(2, [[1., 0.], [0., 1.]]))
        with self.assertRaises(ValueError): null.stats('ran1_ts_sections', [1., 1.])
        with self.assertRaises(ValueError): null.stats('ran1_ts_sections', [1., 0., 0.])
        mean, spread = null.stats('ran1_ts_sections', [1., 0.])
        self.assertGreater(spread, 0)


if __name__ == '__main__':
    unittest.main()
