"""Small loader-input fixtures for the shared CR/TR structural build gates."""
from __future__ import annotations

import ast
from collections import defaultdict
from copy import deepcopy
import csv
import hashlib
import importlib.util
import json
import logging
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('formal_structure_fixture', Path(__file__).with_name('validate_formal_structure.py'))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class StructureFixtures(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf-8')

    def graph(self, path, rows, wg):
        context = {'tr': 'https://w3id.org/spectra#tr/', 'impact': 'https://w3id.org/spectra#trimpact/',
                   'trimpact': 'https://w3id.org/spectra#trimpact/'}
        document = gate.canonical_document({'@context': context, '@graph': rows}, wg=wg)
        self.write(path, document)

    def mutate(self, path, fn):
        data = json.loads(path.read_text())
        fn(data)
        self.write(path, data)

    def cr(self, wg):
        number = f'R{wg[-1]}-250001'
        source = {'tdoc_number': number, 'reason_for_change': 'Specify the mapping.',
                  'summary_of_change': '', 'consequences_if_not_approved': None,
                  'cr_pack_id': 'RP-250001', 'affects_core_spec': ['38.211'],
                  'spec_number': '38.211', 'clauses_affected': '7.3', 'release': 'Rel-19'}
        parsed = self.root / 'ontology/output/tsg/RAN/formal/parsed_cr' / wg
        self.write(parsed / 'cr_documents.json', {'metadata': {'unique_crs': 1},
                   'cr_documents' if wg == 'RAN1' else 'documents': [source]})
        if wg == 'RAN5':
            self.write(parsed / 'crpacks.json', {'packs': [{'crPackId': 'RP-250001',
                       'tdocNumbers': [number], 'crCount': 1}]})
            return parsed
        directory = gate.instance_dir(self.root, wg, 4)
        section = 'tdoc:section/38.211-Rel-19-7.3'
        self.graph(directory / 'crpacks.jsonld', [{'@id': 'tdoc:crpack/RP-250001', '@type': 'CRPack',
                   'crPackId': 'RP-250001', 'hasCR': ['tdoc:' + number]}], wg)
        self.graph(directory / 'cr_extensions.jsonld', [{'@id': 'tdoc:' + number, '@type': 'CR',
                   'reasonForChange': source['reason_for_change'], 'belongsToCRPack': 'tdoc:crpack/RP-250001',
                   'affectsCoreSpec': 'tdoc:spec/38_211', 'modifiesSection': section}], wg)
        self.graph(directory / 'section_extensions.jsonld', [{'@id': section, '@type': 'Section',
                   'modifiedByCR': 'tdoc:' + number}], wg)
        self.graph(directory / 'spec_dynamic.jsonld', [{'@id': 'tdoc:spec/38_211', '@type': 'Spec',
                   'specNumber': '38.211'}], wg)
        phase1 = gate.instance_dir(self.root, wg, 1)
        self.graph(phase1 / 'tdocs.jsonld', [{'@id': 'tdoc:' + number, '@type': 'Tdoc'}], wg)
        self.graph(phase1 / 'specs.jsonld', [], wg)
        if wg == 'RAN4':
            self.write(self.root / 'ontology/output/tsg/RAN/formal/parsed_ts' / wg / 'ts_38.211_Rel-19.json',
                       {'sections': [{'sectionId': '38.211-Rel-19-7.3'}]})
        else:
            self.graph(gate.instance_dir(self.root, wg, 3) / 'release-aware/sections.jsonld',
                       [{'@id': section, '@type': 'Section', 'sectionId': '38.211-Rel-19-7.3'}], wg)
        return directory

    def tr(self, wg):
        source = [{'trNumber': '38.900', 'trVersion': '19.0.0', 'trTitle': 'Study of mapping',
                   'trStatus': 'Completed', 'scope': '', 'conclusions': None, 'targetRelease': 'Rel-19'}]
        parsed = self.root / 'ontology/output/tsg/RAN/formal/parsed_tr' / wg
        if wg == 'RAN1':
            self.write(parsed / 'tr_metadata.json', {'technicalReports': source})
        else:
            self.write(parsed / 'tr_documents.json', {'documents': source} if wg in {'RAN2', 'RAN3'} else source)
        csv_rows = [{'trNumber': '38.900', 'impactType': 'ExtendSection', 'impactsSpec': '38.211',
                     'impactsSection': '7.3', 'impactDescription': 'Mapping proposal.'},
                    {'trNumber': '38.900', 'impactType': 'NoChange', 'impactsSpec': '',
                     'impactsSection': '', 'impactDescription': 'No change in this scope.'},
                    {'trNumber': '38.901', 'impactType': 'NoChange', 'impactsSpec': '',
                     'impactsSection': '', 'impactDescription': 'Outside the selected scope.'}]
        csv_path = self.root / 'ontology/input/tsg/RAN/formal/TR' / wg / 'tr_impact_mapping.csv'
        csv_path.parent.mkdir(parents=True)
        with csv_path.open('w', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(csv_rows[0]))
            writer.writeheader()
            writer.writerows(csv_rows)
        impacts = []
        for i, row in enumerate(csv_rows[:2]):
            iid = '38.900-' + (row['impactsSpec'] or 'NoChange')
            if row['impactsSection']:
                iid += '-S' + row['impactsSection']
            if wg == 'RAN5':
                impact = {**row, 'trImpactId': iid}
                impact = gate.evidence_instance(self.root, wg, impact)
            else:
                impact = {'@id': 'impact:' + iid, '@type': 'TRImpact', 'trImpactId': iid,
                          'impactType': row['impactType'], 'impactOfTR': 'tr:38.900',
                          'impactDescription': row['impactDescription']}
                if row['impactsSpec']:
                    impact['impactsSpec'] = 'spec:' + row['impactsSpec']
                if row['impactsSection']:
                    impact['affectedSection'] = row['impactsSection']
                if wg == 'RAN4':
                    impact['impactOfTR'] = {'@id': impact['impactOfTR']}
                impact = gate.evidence_instance(self.root, wg, impact)
            impacts.append(impact)
        report = {key: val for key, val in source[0].items() if val}
        report.update({'@id': 'tr:38.900', '@type': 'TechnicalReport',
                       'hasTRImpact': [row['@id'] for row in impacts] if wg != 'RAN5' else []})
        directory = gate.instance_dir(self.root, wg, 5)
        if wg == 'RAN5':
            self.write(parsed / 'tr_impacts.json', impacts)
            return parsed / 'tr_impacts.json'
        if wg == 'RAN1':
            self.graph(directory / 'technical_reports.jsonld', [report], wg)
            self.graph(directory / 'tr_impacts.jsonld', impacts, wg)
            return directory / 'tr_impacts.jsonld'
        self.graph(directory / 'tr_ontology.jsonld', [report, *impacts], wg)
        return directory / 'tr_ontology.jsonld'

    def test_all_five_wgs_actual_cr_formats(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                self.cr(wg)
                self.assertEqual(gate.validate_cr(self.root, wg)['cr_documents'], 1)

    def functions(self, path, names, env):
        """Run producer definitions without importing their CLI/DB setup."""
        nodes = [node for node in ast.parse(path.read_text()).body
                 if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names]
        self.assertEqual({node.name for node in nodes}, set(names))
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), env)
        return env

    def test_cr_gate_accepts_real_generator_outputs_all_four_wgs(self):
        title_path = self.root / 'spec_titles.json'
        self.write(title_path, {'specs': {'38.211': 'Physical channels and modulation'}})
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4'):
            with self.subTest(wg=wg), patch.object(sys, 'path', sys.path.copy()), \
                    patch.dict(os.environ, {'NEO4J_PASSWORD': 'synthetic-cr-generator'}):
                directory = self.cr(wg)
                path = ROOT / 'scripts/tsg/RAN/formal' / wg / 'phase-4/cr-parser/03_generate_cr_jsonld.py'
                # WG 진입점의 공통 모듈 import와 실제 생성 함수를 함께 검사한다.
                producer_spec = importlib.util.spec_from_file_location('cr_structure_producer_' + wg, path)
                producer = importlib.util.module_from_spec(producer_spec)
                producer_spec.loader.exec_module(producer)
                parsed = self.root / 'ontology/output/tsg/RAN/formal/parsed_cr' / wg / 'cr_documents.json'
                data = json.loads(parsed.read_text())
                index = producer.SectionIndex([('38.211-Rel-19-7.3', '7.3')])
                number = f'R{wg[-1]}-250001'
                packs = producer.generate_crpacks({'crpacks': []}, data, {number})
                extensions, needed = producer.generate_cr_extensions(data, {number}, set(), index)
                sections = producer.generate_section_extensions(extensions)
                with patch.object(producer, 'SPEC_TITLES_FILE', title_path):
                    dynamic = producer.generate_dynamic_specs(needed)
                for filename, rows in (('crpacks.jsonld', packs), ('cr_extensions.jsonld', extensions),
                                       ('section_extensions.jsonld', sections), ('spec_dynamic.jsonld', dynamic)):
                    self.graph(directory / filename, rows, wg)
                self.assertEqual(gate.validate_cr(self.root, wg)['cr_extensions'], 1)

    def test_ran5_real_pack_aggregator_matches_direct_gate(self):
        parsed = self.cr('RAN5')
        source = json.loads((parsed / 'cr_documents.json').read_text())['documents'][0]
        env = self.functions(ROOT / 'scripts/tsg/RAN/formal/RAN5/phase-4/cr-parser/01_parse_cr_documents.py',
                             ('build_crpacks',), {'defaultdict': defaultdict, 'collect_pack_covers': lambda: {}})
        packs, _ = env['build_crpacks']([SimpleNamespace(**source)])
        self.write(parsed / 'crpacks.json', {'packs': packs})
        self.assertEqual(gate.validate_cr(self.root, 'RAN5')['crpacks'], 1)

    def test_tr_gate_accepts_real_generator_outputs_all_five_wgs(self):
        from tr_impact_evidence import assess_impacts
        base = ROOT / 'scripts/tsg/RAN/formal'
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                self.tr(wg)
                parsed = self.root / 'ontology/output/tsg/RAN/formal/parsed_tr' / wg
                if wg == 'RAN1':
                    source = json.loads((parsed / 'tr_metadata.json').read_text())['technicalReports']
                else:
                    source = json.loads((parsed / 'tr_documents.json').read_text())
                    if isinstance(source, dict):
                        source = source['documents']
                csv_path = self.root / 'ontology/input/tsg/RAN/formal/TR' / wg / 'tr_impact_mapping.csv'
                with csv_path.open() as stream:
                    rows = [row for row in csv.DictReader(stream) if row['trNumber'] == '38.900']
                env = {'PROJECT_ROOT': self.root, 'assess_impacts': assess_impacts,
                       'evidence_instance': gate.evidence_instance, 're': re, 'csv': csv,
                       'logger': logging.getLogger('producer-fixture'), 'IMPACT_CSV': csv_path}
                directory = gate.instance_dir(self.root, wg, 5)
                if wg == 'RAN1':
                    env = self.functions(base / wg / 'phase-5/tr-parser/02_generate_tr_jsonld.py',
                           ('generate_tr_id', 'generate_tr_impact_id', 'generate_release_id', 'generate_spec_id',
                            'create_technical_report_instance', 'create_tr_impact_instance'), env)
                    impacts = [env['create_tr_impact_instance'](row) for row in rows]
                    reports = [env['create_technical_report_instance'](source[0], [row['@id'] for row in impacts])]
                    self.graph(directory / 'technical_reports.jsonld', reports, wg)
                    self.graph(directory / 'tr_impacts.jsonld', impacts, wg)
                elif wg in {'RAN2', 'RAN3'}:
                    env = self.functions(base / wg / 'phase-5/tr-parser/02_generate_tr_jsonld.py',
                           ('generate_tr_instances', 'generate_impact_instances', 'build_hasTRImpact'), env)
                    reports = env['generate_tr_instances'](source)
                    impacts = env['generate_impact_instances'](rows)
                    env['build_hasTRImpact'](reports, impacts)
                    self.graph(directory / 'tr_ontology.jsonld', reports + impacts, wg)
                elif wg == 'RAN4':
                    env = self.functions(base / wg / 'phase-5/tr-parser/02_generate_tr_jsonld.py',
                                         ('build_impact_id', 'generate_jsonld'), env)
                    self.graph(directory / 'tr_ontology.jsonld', env['generate_jsonld'](source, rows)['@graph'], wg)
                else:
                    env = self.functions(base / wg / 'phase-5/tr-parser/01_parse_tr_docs.py', ('load_impact_mapping',), env)
                    impacts = [row for row in env['load_impact_mapping']() if row['trNumber'] == '38.900']
                    self.write(parsed / 'tr_impacts.json', impacts)
                self.assertEqual(gate.validate_tr(self.root, wg)['tr_impacts'], 2)

    def test_all_five_wgs_actual_tr_formats_preserve_nochange(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                self.tr(wg)
                self.assertEqual(gate.validate_tr(self.root, wg), {'technical_reports': 1, 'tr_impacts': 2})

    def test_cr_missing_or_duplicate_source_identity_and_count_are_rejected(self):
        self.cr('RAN2')
        path = self.root / 'ontology/output/tsg/RAN/formal/parsed_cr/RAN2/cr_documents.json'
        original = json.loads(path.read_text())
        for change in (lambda data: data['documents'].clear(),
                       lambda data: data['documents'].append(deepcopy(data['documents'][0])),
                       lambda data: data['documents'][0].pop('tdoc_number'),
                       lambda data: data['metadata'].update(unique_crs=2)):
            self.write(path, original)
            self.mutate(path, change)
            with self.assertRaises(ValueError):
                gate.validate_cr(self.root, 'RAN2')

    def test_cr_four_file_relationship_and_value_mutations_are_rejected(self):
        directory = self.cr('RAN3')
        mutations = [('cr_extensions.jsonld', lambda rows: rows[0].update(reasonForChange='Changed text')),
                     ('cr_extensions.jsonld', lambda rows: rows.clear()),
                     ('crpacks.jsonld', lambda rows: rows[0].update(hasCR='tdoc:R3-UNKNOWN')),
                     ('crpacks.jsonld', lambda rows: rows[0].update(crPackId='RP-WRONG')),
                     ('section_extensions.jsonld', lambda rows: rows[0].update(modifiedByCR='tdoc:R3-UNKNOWN')),
                     ('spec_dynamic.jsonld', lambda rows: rows.clear())]
        for filename, mutation in mutations:
            with self.subTest(filename=filename):
                path = directory / filename
                original = path.read_text()
                self.mutate(path, lambda data: mutation(data['@graph']))
                with self.assertRaises(ValueError):
                    gate.validate_cr(self.root, 'RAN3')
                path.write_text(original)

    def test_cr_unknown_phase3_section_is_rejected_even_with_matching_inverse(self):
        self.cr('RAN4')
        path = self.root / 'ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_38.211_Rel-19.json'
        self.write(path, {'sections': []})
        with self.assertRaisesRegex(ValueError, 'unknown Phase-3'):
            gate.validate_cr(self.root, 'RAN4')

    def test_ran5_pack_membership_and_native_field_types_are_checked(self):
        parsed = self.cr('RAN5')
        path = parsed / 'crpacks.json'
        original = path.read_text()
        self.mutate(path, lambda data: data['packs'][0].update(tdocNumbers=['R5-UNKNOWN']))
        with self.assertRaisesRegex(ValueError, 'Unknown CRPack'):
            gate.validate_cr(self.root, 'RAN5')
        path.write_text(original)
        self.mutate(parsed / 'cr_documents.json', lambda data: data['documents'][0].update(affects_core_spec='38.211'))
        with self.assertRaisesRegex(ValueError, 'affects_core_spec'):
            gate.validate_cr(self.root, 'RAN5')

    def test_tr_dropped_claim_and_forged_evidence_are_rejected_all_wgs(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                path = self.tr(wg)
                original = path.read_text()
                def change(data, *, forged):
                    rows = data if isinstance(data, list) else data['@graph']
                    impacts = [row for row in rows if gate.value(row, 'trImpactId')]
                    if forged:
                        impacts[0]['evidenceStatus'] = 'source_verified'
                    else:
                        rows.remove(impacts[-1])
                self.mutate(path, lambda data: change(data, forged=False))
                with self.assertRaisesRegex(ValueError, 'claims differ'):
                    gate.validate_tr(self.root, wg)
                path.write_text(original)
                self.mutate(path, lambda data: change(data, forged=True))
                with self.assertRaisesRegex(ValueError, 'evidenceStatus'):
                    gate.validate_tr(self.root, wg)

    def test_verified_evidence_roundtrip_preserves_canonical_and_direct_forms(self):
        for wg in ('RAN1', 'RAN2', 'RAN3', 'RAN4', 'RAN5'):
            with self.subTest(wg=wg):
                path = self.tr(wg)
                document = json.loads(path.read_text())
                rows = document if isinstance(document, list) else document['@graph']
                impact = next(row for row in rows if gate.value(row, 'impactType') == 'ExtendSection')
                quote = 'TR 38.900 changes TS 38.211 clause 7.3 in the reviewed scope.'
                evidence_file = self.root / (wg + '-decision.txt')
                evidence_file.write_text(quote)
                evidence = {'kind': 'incorporation', 'path': evidence_file.name,
                            'sha256': hashlib.sha256(evidence_file.read_bytes()).hexdigest(),
                            'quote': quote, 'locator': 'paragraph 1'}
                entry = {'claim': gate.claim_of(impact), 'status': 'verified',
                         'reviewExplanation': 'The source states the bounded change.',
                         'verifiedImpactDescription': gate.value(impact, 'impactDescription'),
                         'incorporationEvidence': evidence, 'verifiedImpactScope': 'existing_section_change',
                         'scopeAssessment': {'scope': 'existing_section_change',
                            'explanation': 'Explicit change to the reviewed clause.', 'evidence': [evidence]}}
                self.write(self.root / 'ontology/input/tsg/RAN/formal/TR' / wg / 'tr_impact_evidence.json',
                           {'schema': 1, 'wg': wg, 'claims': [entry]})
                for row in rows:
                    if gate.value(row, 'trImpactId'):
                        gate.evidence_instance(self.root, wg, row)
                if wg == 'RAN5':
                    self.write(path, rows)
                else:
                    # RAN2/3 producers use prefixed properties; the other
                    # producers use bare names and RAN4 reference objects.
                    if wg in {'RAN2', 'RAN3'}:
                        rows = [{key if key.startswith('@') else 'tdoc:' + key: val
                                 for key, val in row.items()} for row in rows]
                    self.graph(path, rows, wg)
                self.assertEqual(gate.validate_tr(self.root, wg)['tr_impacts'], 2)
                evidence_file.write_text('The source changed after verification.')
                with self.assertRaisesRegex(ValueError, 'SHA'):
                    gate.validate_tr(self.root, wg)

    def test_tr_inverse_and_unknown_source_and_required_fields_are_rejected(self):
        path = self.tr('RAN2')
        original = path.read_text()
        changes = [lambda rows: rows[0].pop('hasTRImpact'),
                   lambda rows: rows[1].update(impactOfTR='tr:38.999'),
                   lambda rows: rows[0].pop('trVersion'),
                   lambda rows: rows.append(deepcopy(rows[1]))]
        for change in changes:
            self.mutate(path, lambda data: change(data['@graph']))
            with self.assertRaises(ValueError):
                gate.validate_tr(self.root, 'RAN2')
            path.write_text(original)

    def test_ran1_original_detailed_gate_runs_and_failure_propagates(self):
        for phase, filename in ((4, '04_validate_cr_jsonld.py'), (5, '03_validate_jsonld.py')):
            with self.subTest(phase=phase), patch.object(gate, 'validate_cr', return_value={}), \
                    patch.object(gate, 'validate_tr', return_value={}), \
                    patch.object(gate.subprocess, 'run', return_value=Mock(returncode=7)) as run:
                self.assertEqual(gate.main(['--wg', 'RAN1', '--phase', str(phase)]), 7)
                self.assertEqual(Path(run.call_args.args[0][-1]).name, filename)
        with patch.object(gate, 'validate_cr', side_effect=ValueError('broken')), patch.object(gate.subprocess, 'run') as run:
            self.assertEqual(gate.main(['--wg', 'RAN1', '--phase', '4']), 1)
            run.assert_not_called()

    def test_ran3_generator_scopes_csv_before_generating_or_writing(self):
        path = ROOT / 'scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/02_generate_tr_jsonld.py'
        node = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef) and n.name == 'main')
        inputs = [{'trNumber': '38.900'}]
        rows = [{'trNumber': '38.900'}, {'trNumber': '38.901'}]
        capture = Mock(side_effect=RuntimeError('selected rows reached generator'))
        env = {'logger': logging.getLogger('scope-fixture'), 'load_tr_documents': lambda: inputs,
               'load_csv_mapping': lambda: rows, 'generate_tr_instances': lambda _: [], 'generate_impact_instances': capture}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec'), env)
        with self.assertRaisesRegex(RuntimeError, 'selected rows'):
            env['main']()
        capture.assert_called_once_with([rows[0]])
        for invalid in ([], [{}], [{'trNumber': ''}], [{'trNumber': '38.900'}, {'trNumber': '38.900'}]):
            inputs[:] = invalid
            capture.reset_mock()
            with self.assertRaises(ValueError):
                env['main']()
            capture.assert_not_called()


if __name__ == '__main__':
    unittest.main()
