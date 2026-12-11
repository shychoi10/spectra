#!/usr/bin/env python3
"""Selected TRs retain native WG metadata, ordered body and encoder input.

Spec: docs/common/process/internal_install_guide.md selected document builds.
Ontology: original cover -> TechnicalReport/Spec/Release -> body provenance.
Cycle: synthetic ZIP/DOCX -> real WG readers/generators -> connected SHACL.
No network, DB or model calls. A token counter and an input-capturing encoder
stand in only for those resource boundaries; they do not measure model quality.
"""
from contextlib import contextmanager, ExitStack, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import bounded_scope as bs
import bounded_spec_sources as sources
import bounded_tr as tr
from bootstrap_runtime import Refused, file_hash


SPECS = {'RAN1': '38.843', 'RAN2': '38.822', 'RAN3': '38.743',
         'RAN4': '38.849', 'RAN5': '38.903'}


def selected_scope(wg='RAN1', release=18, documents=None):
    documents = documents or [f'{wg}:TR:{SPECS[wg]}:{release}']
    wgs = sorted({value.split(':')[0] for value in documents})
    base = {'wgs': wgs, 'requested': {value: None for value in wgs},
            'company_min_tdocs': 10, 'full': False, 'meetings': {}, 'written': {}}
    return {**base, **bs.selection_from_options(build_mode='bounded', documents=documents,
                wgs=wgs, requested=base['requested'])}


def write_docx(path, spec, release, *, annex=False, references=()):
    from docx import Document
    from docx.enum.style import WD_STYLE_TYPE
    from docx.oxml import OxmlElement
    document = Document()
    if annex:
        document.add_heading('Annex A (informative):', 1)
        document.add_paragraph('Synthetic annex evidence')
        document.add_heading('A.1 Annex procedure', 2)
        document.add_paragraph('ANNEX_EVIDENCE ' + 'The annex preserves the selected study evidence. ' * 12)
    else:
        document.styles.add_style('ZT', WD_STYLE_TYPE.PARAGRAPH)
        document.add_paragraph(f'3GPP TR {spec} V{release}.0.0')
        document.add_paragraph('Technical Specification Group Radio Access Network;')
        document.add_paragraph('Study on synthetic selected document evidence', style='ZT')
        document.add_paragraph(f'(Release {release})')
        document.add_heading('1 Scope', 1)
        document.add_paragraph('Study on synthetic selected document evidence. ' +
                               'This report describes the selected radio study procedure. ' * 8)
        document.add_heading('2 References', 1)
        for text in references or ['This synthetic report has no external normative reference.']:
            document.add_paragraph(text)
        document.add_heading('3 Definitions', 1)
        document.add_paragraph('The synthetic terms identify local radio study conditions. ' * 8)
        document.add_heading('4 Evidence procedure', 1)
        document.add_paragraph('BEFORE_TABLE ' + 'The radio procedure evaluates the selected evidence. ' * 10)
        document.add_paragraph('Table 4-1: Synthetic ordered evidence', style='Caption')
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = 'Parameter'
        table.cell(0, 1).text = 'Evidence'
        table.cell(1, 0).text = 'TABLE_EVIDENCE'
        table.cell(1, 1).text = 'verified radio value'
        paragraph = document.add_paragraph('AFTER_TABLE ')
        math = OxmlElement('m:oMath')
        run, token = OxmlElement('m:r'), OxmlElement('m:t')
        token.text = 'MATH_EVIDENCE=alpha+beta'
        run.append(token)
        math.append(run)
        paragraph._p.append(math)
        document.add_paragraph('AFTER_MATH ' + 'The procedure retains all measured parameter definitions. ' * 10)
        document.add_heading('5 Conclusions', 1)
        document.add_paragraph('The study preserves the ordered document evidence for this procedure. ' * 8)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)


class SyntheticTRTests(unittest.TestCase):
    @contextmanager
    def fixture(self, wg='RAN1', release=18, *, cover_release=None, annex=False):
        with ExitStack() as stack:
            root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-selected-tr-')))
            scope, spec = selected_scope(wg, release), SPECS[wg]
            locations = tr.paths(root, scope, wg)
            directory = locations['source'] / spec / f'Rel-{release}'
            stem = spec.replace('.', '') + '-' + '0123456789abcdefghijklmnopqrstuvwxyz'[release] + '00'
            original = directory / (stem + '.docx')
            write_docx(original, spec, cover_release if cover_release is not None else release)
            originals = [original]
            if annex:
                auxiliary = directory / (stem + '-AnnexA.docx')
                write_docx(auxiliary, spec, release, annex=True)
                originals.append(auxiliary)
            archive = directory / (stem + '.zip')
            with zipfile.ZipFile(archive, 'w') as bundle:
                for path in originals:
                    bundle.write(path, path.name)
            mapping = root / 'data/inventory/RAN/wg_spec_mapping.json'
            sources.save_json(root, mapping, {wg: {'TR': [spec]}})
            downloader = sources.load_module(sources.PHASE0 / 'download_ts_releases.py',
                                              'synthetic_tr_release_downloader')
            contract = {'wg': wg, 'doc_type': 'TR', 'specs': [spec], 'min_release': None,
                        'max_release': None, 'releases': [release], 'dry_run': False}
            receipt = downloader.selection_receipt_path(root, f'spec-archive-TR-{wg}', contract, full=False)
            sources.save_json(root, receipt, {'schema': 1, 'kind': 'release-archive',
                'wg': wg, 'doc_type': 'TR', 'status': 'complete', 'dry_run': False,
                'mapping_sha256': file_hash(mapping), 'selected_specs': [spec],
                'selection': {key: contract[key] for key in ('min_release', 'max_release', 'releases')},
                'specs': [{'spec': spec, 'selected_release_finals': [{'release': f'Rel-{release}',
                    'version': f'{release}.0.0', 'filename': archive.name}]}]})
            for name in ('tdoc-ontology.ttl', 'tdoc-ontology-shapes.ttl'):
                target = root / 'ontology/schema' / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(tr.ROOT / 'ontology/schema' / name, target)
            cli = stack.enter_context(patch.object(sources, 'run_cli'))
            stack.enter_context(redirect_stdout(io.StringIO()))
            yield SimpleNamespace(root=root, wg=wg, spec=spec, release=release, scope=scope,
                                  locations=locations, original=original, originals=originals,
                                  archive=archive, receipt=receipt, cli=cli)

    def build_body(self, fixture):
        tr.download(fixture.root, fixture.scope, fixture.wg)
        tr.transform(fixture.root, fixture.scope, fixture.wg)

    def build_instances(self, fixture):
        self.build_body(fixture)
        tr.references(fixture.root, fixture.scope, fixture.wg)
        tr.parse(fixture.root, fixture.scope, fixture.wg)
        tr.jsonld(fixture.root, fixture.scope, fixture.wg)

    def baseline(self, fixture):
        """Run the original core functions over an independent full-shaped input."""
        directory = fixture.root / 'original-full-input' / fixture.spec
        directory.mkdir(parents=True)
        for path in fixture.originals:
            shutil.copyfile(path, directory / path.name)
            self.assertEqual(file_hash(path), file_hash(directory / path.name))
        metadata = tr.native(fixture.wg, 5, 'tr-parser/01_parse_tr_docs.py')
        report = (metadata.parse_single_tr(directory, fixture.spec, {fixture.spec})
                  if fixture.wg in {'RAN4', 'RAN5'} else metadata.parse_single_tr(directory, {fixture.spec}))
        parser = tr.body_parser(fixture.wg)
        if fixture.wg == 'RAN5':
            name = metadata.select_main_docx_filename(directory, [path.name for path in directory.iterdir()])
            sections, _ = parser.parse_tr_for_vectordb(fixture.spec, directory / name)
            rows, stats = parser.generate_chunks(sections, fixture.spec, report)
        else:
            parser.INPUT_DIR = directory.parent
            chosen = parser.discover_tr_files()[fixture.spec]
            if fixture.wg == 'RAN2':
                sections = parser.parse_tr_for_vectordb(fixture.spec, chosen)
            else:
                sections = parser.parse_tr_with_annexes(fixture.spec, chosen)
            rows, stats = parser.generate_chunks(sections, fixture.spec, report['targetRelease'], report['trStatus'])
        return report, rows, stats

    def test_actual_cover_native_metadata_jsonld_and_connected_shacl_each_wg(self):
        for wg in tr.WGS:
            with self.subTest(wg=wg), self.fixture(wg) as fixture:
                self.build_instances(fixture)
                reports = tr.parsed_documents(fixture.root, fixture.scope, wg)
                self.assertEqual(len(reports), 1)
                self.assertEqual((reports[0]['trNumber'], reports[0]['trVersion'], reports[0]['targetRelease']),
                                 (fixture.spec, '18.0.0', 'Rel-18'))
                self.assertIn('Study on synthetic', reports[0]['trTitle'])
                documents = tr.instance_documents(fixture.root, fixture.scope, wg)
                rows = [row for document in documents for row in document['@graph']]
                self.assertEqual(sum(row['@type'].removeprefix('tdoc:') == 'TechnicalReport' for row in rows), 1)
                self.assertFalse(any(row['@type'].removeprefix('tdoc:') in {'TRImpact', 'WorkItem'} for row in rows))
                self.assertFalse(any(key in row for row in rows for key in
                                     ('tdoc:hasImpact', 'tdoc:relatedToWorkItem', 'assessedCategory')))
                variant = next(row for row in rows if 'tdoc:specRelease' in row)
                self.assertEqual((variant['tdoc:specNumber'], variant['tdoc:specRelease'], variant['tdoc:specVersion']),
                                 (fixture.spec, 'Rel-18', '18.0.0'))
                report = tr.shacl(fixture.root, fixture.scope, wg)
                self.assertTrue(report['passed'])
                self.assertFalse(report['full_corpus_CQ_executed'])

    def test_native_ordered_body_chunks_and_embedding_inputs_are_unchanged_each_wg(self):
        import common.chunker as chunker
        for wg in tr.WGS:
            with self.subTest(wg=wg), self.fixture(wg, annex=wg in {'RAN1', 'RAN3', 'RAN4'}) as fixture, \
                    patch.object(chunker, 'count_tokens', side_effect=lambda value, **_: len(value.split())):
                self.build_instances(fixture)
                original_report, original_rows, original_stats = self.baseline(fixture)
                self.assertEqual(tr.parsed_documents(fixture.root, fixture.scope, wg), [original_report])
                tr.chunks(fixture.root, fixture.scope, wg)
                document = tr.chunk_documents(fixture.root, fixture.scope, wg)[0]
                bounded_rows = document['chunks']
                self.assertEqual(document['stats'], original_stats)
                self.assertEqual([{key: row[key] for key in original} for row, original in
                                  zip(bounded_rows, original_rows)], original_rows)
                self.assertEqual(len(bounded_rows), len(original_rows))
                procedure = next(row for row in bounded_rows if row['sectionNumber'] == '4')
                markers = ['BEFORE_TABLE', 'TABLE_EVIDENCE', 'AFTER_TABLE', 'MATH_EVIDENCE', 'AFTER_MATH']
                offsets = [procedure['text'].index(marker) for marker in markers]
                self.assertEqual(offsets, sorted(offsets))
                self.assertTrue(all(row['specReleases'] == ['Rel-18'] and row['trVersion'] == '18.0.0'
                                    for row in bounded_rows))
                if wg in {'RAN1', 'RAN3', 'RAN4'}:
                    annex_rows = [row for row in bounded_rows if row.get('isAnnex')]
                    self.assertTrue(annex_rows)
                    self.assertIn('ANNEX_EVIDENCE', '\n'.join(row['text'] for row in annex_rows))
                    self.assertEqual(len(document['sourceFiles']), 2)
                if wg == 'RAN5':
                    self.assertTrue(procedure['hasTable'])
                    self.assertIn('sectionId', procedure)
                loader = tr.native(wg, 9, 'qdrant/01_load_qdrant.py')
                captured = []
                def capture(texts):
                    captured.append(list(texts))
                    return [[1.0] + [0.0] * 1023 for _ in texts]
                boundary = SimpleNamespace(embed_texts=capture)
                native_points, native_failed = loader.process_batch(boundary, [row['text'] for row in original_rows], original_rows)
                selected_points, selected_failed = loader.process_batch(boundary, [row['text'] for row in bounded_rows], bounded_rows)
                self.assertEqual(captured[0], captured[1])
                self.assertEqual((native_failed, selected_failed), (0, 0))
                self.assertEqual([(point.id, point.vector) for point in native_points],
                                 [(point.id, point.vector) for point in selected_points])
                self.assertEqual([point.payload['text'] for point in native_points],
                                 [point.payload['text'] for point in selected_points])
                inventory = SimpleNamespace(count=lambda *_, **__: SimpleNamespace(count=len(selected_points)),
                    get_collection=lambda *_: SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
                        vectors=SimpleNamespace(size=1024, distance='Cosine')))),
                    scroll=lambda *_, **__: (selected_points, None))
                self.assertEqual(len(tr.verify_vector_inventory(inventory, wg.lower() + '_tr_sections', [document],
                                     loader.generate_point_id, provenance=False)), len(selected_points))
                selected_points[0].id ^= 1
                with self.assertRaisesRegex(Refused, '포인트 ID'):
                    tr.verify_vector_inventory(inventory, wg.lower() + '_tr_sections', [document],
                                                loader.generate_point_id, provenance=False)

    def test_ran3_selected_historical_release_follows_actual_cover(self):
        import common.chunker as chunker
        with self.fixture('RAN3', release=16) as fixture, \
                patch.object(chunker, 'count_tokens', side_effect=lambda value, **_: len(value.split())):
            self.build_instances(fixture)
            report, native_rows, _ = self.baseline(fixture)
            self.assertEqual(report['targetRelease'], 'Rel-16')
            tr.chunks(fixture.root, fixture.scope, fixture.wg)
            document = tr.chunk_documents(fixture.root, fixture.scope, fixture.wg)[0]
            self.assertEqual(document['release'], 'Rel-16')
            self.assertEqual([row['text'] for row in document['chunks']], [row['text'] for row in native_rows])
            self.assertTrue(all(row['specReleases'] == ['Rel-16'] and row['trVersion'] == '16.0.0'
                                and row['releaseAware'] is False for row in document['chunks']))
            self.assertTrue(all('isLatest' not in row for row in document['chunks']))

    def test_jsonld_publish_failure_restores_previous_complete_pair(self):
        from common import atomic_io
        with self.fixture() as fixture:
            self.build_instances(fixture)
            directory = fixture.locations['instances']
            # Valid alternative whitespace makes the first replacement observable.
            for path in directory.iterdir():
                path.write_text('\n' + path.read_text())
            previous = {path: path.read_bytes() for path in directory.iterdir()}
            real_replace, failed = atomic_io.os.replace, []
            def replace(source, target):
                if (Path(source).parent.name == 'new' and Path(target).name == 'selected_tr_specs.jsonld'
                        and not failed):
                    failed.append(str(target))
                    raise OSError('synthetic publication boundary failure')
                return real_replace(source, target)
            with patch.object(atomic_io.os, 'replace', side_effect=replace):
                with self.assertRaisesRegex(OSError, 'publication boundary'):
                    tr.jsonld(fixture.root, fixture.scope, fixture.wg)
            self.assertEqual(len(failed), 1)
            self.assertEqual({path: path.read_bytes() for path in directory.iterdir()}, previous)
            self.assertEqual(len(tr.instance_documents(fixture.root, fixture.scope, fixture.wg)), 4)

    def test_input_copy_failure_leaves_no_partial_docx_and_retry_succeeds(self):
        from common import atomic_io
        with self.fixture() as fixture:
            self.build_body(fixture)
            target = tr.input_dir(fixture.root, fixture.scope, fixture.wg) / fixture.spec / fixture.original.name
            real_replace = atomic_io.os.replace
            def replace(source, destination):
                if Path(destination) == target:
                    raise OSError('synthetic copy publication failure')
                return real_replace(source, destination)
            with patch.object(atomic_io.os, 'replace', side_effect=replace):
                with self.assertRaisesRegex(OSError, 'copy publication'):
                    tr.parse(fixture.root, fixture.scope, fixture.wg)
            self.assertFalse(target.exists())
            self.assertEqual(list(target.parent.iterdir()), [])
            self.assertEqual(tr.parse(fixture.root, fixture.scope, fixture.wg)['documents'], 1)
            self.assertEqual(file_hash(target), file_hash(fixture.original))

    def test_real_cover_release_mismatch_is_refused_before_parse(self):
        with self.fixture(cover_release=17) as fixture:
            tr.download(fixture.root, fixture.scope, fixture.wg)
            with self.assertRaisesRegex(Refused, '표지'):
                tr.transform(fixture.root, fixture.scope, fixture.wg)
            self.assertFalse((fixture.locations['parsed'] / 'selected_tr_documents.json').exists())

    def test_changed_zip_member_is_refused_before_promotion(self):
        with self.fixture() as fixture:
            fixture.original.write_bytes(b'changed after official archive extraction')
            with self.assertRaisesRegex(Refused, 'ZIP.*SHA'):
                tr.download(fixture.root, fixture.scope, fixture.wg)
            self.assertFalse(tr.input_dir(fixture.root, fixture.scope, fixture.wg).exists())

    def test_input_contamination_is_refused_before_reparse(self):
        with self.fixture() as fixture:
            self.build_instances(fixture)
            output = fixture.locations['parsed'] / 'selected_tr_documents.json'
            before = output.read_bytes()
            foreign = tr.input_dir(fixture.root, fixture.scope, fixture.wg) / '38.999/38999-i00.docx'
            foreign.parent.mkdir(parents=True)
            shutil.copyfile(fixture.original, foreign)
            with self.assertRaisesRegex(Refused, '범위 밖'):
                tr.parse(fixture.root, fixture.scope, fixture.wg)
            self.assertEqual(output.read_bytes(), before)

    def test_nested_same_name_outputs_are_refused_before_read_or_publish(self):
        with self.fixture() as fixture:
            self.build_instances(fixture)
            references = lambda root, scope, wg: sources.reference_documents(root, scope, wg, 'TR')
            cases = [('parsed', 'selected_tr_documents.json', (tr.parse, tr.parsed_documents)),
                     ('instances', 'selected_technical_reports.jsonld', (tr.jsonld, tr.instance_documents)),
                     ('instances', 'selected_tr_specs.jsonld', (tr.jsonld, tr.instance_documents)),
                     ('references', 'specs.jsonld', (references,)),
                     ('references', 'releases.jsonld', (references,))]
            for slot, name, checks in cases:
                directory = fixture.locations[slot]
                original, extra = directory / name, directory / 'nested' / name
                before = {path: path.read_bytes() for path in directory.iterdir() if path.is_file()}
                extra.parent.mkdir()
                shutil.copyfile(original, extra)
                try:
                    for check in checks:
                        with self.subTest(slot=slot, name=name, action=check.__name__), \
                                self.assertRaisesRegex(Refused, '범위 밖|파일 집합|선택 산출물 밖'):
                            check(fixture.root, fixture.scope, fixture.wg)
                    self.assertEqual({path: path.read_bytes() for path in before}, before)
                finally:
                    extra.unlink()
                    extra.parent.rmdir()
                self.assertEqual(len(tr.instance_documents(fixture.root, fixture.scope, fixture.wg)), 4)

    def test_changed_parsed_and_projected_metadata_are_refused(self):
        with self.fixture('RAN5') as fixture:
            self.build_instances(fixture)
            target = fixture.locations['instances'] / 'selected_technical_reports.jsonld'
            document = json.loads(target.read_text())
            document['@graph'][0]['tdoc:trTitle'] = 'A different report'
            sources.save_json(fixture.root, target, document)
            with self.assertRaisesRegex(Refused, 'JSON-LD'):
                tr.instance_documents(fixture.root, fixture.scope, fixture.wg)
            tr.jsonld(fixture.root, fixture.scope, fixture.wg)
            target = fixture.locations['parsed'] / 'selected_tr_documents.json'
            document = json.loads(target.read_text())
            document['documents'][0]['targetRelease'] = 'Rel-17'
            sources.save_json(fixture.root, target, document)
            with self.assertRaises(Refused):
                tr.parsed_documents(fixture.root, fixture.scope, fixture.wg)

    def test_authoritative_shacl_checks_connected_release_variant(self):
        with self.fixture() as fixture:
            self.build_instances(fixture)
            documents = deepcopy(tr.instance_documents(fixture.root, fixture.scope, fixture.wg))
            variant = next(row for document in documents for row in document['@graph'] if 'tdoc:specRelease' in row)
            variant['tdoc:specInRelease'] = {'@id': 'tdoc:release/Rel_17'}
            with self.assertRaisesRegex(Refused, 'SHACL'):
                sources.shacl_documents(fixture.root, documents, 'synthetic_TR_release_mismatch')

    def test_reference_inventory_matches_real_native_bibliography_and_loader_bindings_each_wg(self):
        for wg in tr.WGS:
            with self.subTest(wg=wg), tempfile.TemporaryDirectory(prefix='spectra-tr-citations-') as temporary, \
                    redirect_stdout(io.StringIO()):
                root, source, target, outside = Path(temporary), SPECS[wg], '38.999', '38.998'
                corpus = {source, target, outside}
                parser = tr.native(wg, 5, 'tr-parser/01_parse_tr_docs.py')
                reports = {}
                for number in (source, target):
                    directory = root / number
                    path = directory / (number.replace('.', '') + '-i00.docx')
                    citations = ([f'[1] 3GPP TR {target}: "Selected cited study".',
                                  f'[2] 3GPP TR {outside}: "Unselected cited study".',
                                  '[3] R1-123456: "TP to TR 38.997".'] if number == source else [])
                    write_docx(path, number, 18, references=citations)
                    report = (parser.parse_single_tr(directory, number, corpus) if wg in {'RAN4', 'RAN5'}
                              else parser.parse_single_tr(directory, corpus))
                    reports[number] = report
                self.assertEqual(set(reports[source]['referencesTR']), {target, outside})
                self.assertEqual(reports[target]['referencesTR'], [])

                if wg == 'RAN5':
                    nodes = list(reports.values())
                else:
                    generator = tr.native(wg, 5, 'tr-parser/02_generate_tr_jsonld.py')
                    if wg == 'RAN1':
                        nodes = [generator.create_technical_report_instance(row, []) for row in reports.values()]
                    elif wg in {'RAN2', 'RAN3'}:
                        nodes = generator.generate_tr_instances(list(reports.values()))
                    else:
                        nodes = generator.generate_jsonld(list(reports.values()), [])['@graph']
                # Native loaders capture credentials at import; this test only records Cypher.
                with patch('common.credentials.neo4j_password', return_value='synthetic'):
                    loader = tr.native(wg, 5, 'neo4j/01_load_tr_ontology.py')
                bindings = []
                def record(query, **params):
                    # Observe real native Cypher/endpoint bindings without executing a DB.
                    self.assertIn('MERGE (src)-[:REFERENCES_TR]->(tgt)', query)
                    self.assertIn('MERGE (tgt)-[:REFERENCED_BY_TR]->(src)', query)
                    self.assertIn('WHERE src <> tgt', query)
                    bindings.append((params.get('srcNumber', params.get('src')),
                                     params.get('tgtNumber', params.get('tgt'))))
                    return SimpleNamespace(single=lambda: {'cnt': 0})
                transaction = SimpleNamespace(run=record)
                function = loader.create_tr_reference_relations if wg == 'RAN1' else loader.create_references_tr
                function(transaction, nodes)
                self.assertEqual(set(bindings), {(source, target), (source, outside)})
                edges = []
                for start, end in bindings:
                    if start in reports and end in reports:
                        edges += [{'relation': 'REFERENCES_TR', 'source': start, 'target': end,
                                   'source_is_tr': True, 'target_is_tr': True},
                                  {'relation': 'REFERENCED_BY_TR', 'source': end, 'target': start,
                                   'source_is_tr': True, 'target_is_tr': True}]
                self.assertEqual(tr.verify_tr_references(reports, edges), 1)
                invalid = {
                    'missing_forward': edges[1:],
                    'missing_inverse': edges[:1],
                    'duplicate': edges + edges[:1],
                    'inverse_direction': [edges[0], {**edges[1], 'source': source, 'target': target}],
                    'outside_endpoint': edges + [{**edges[0], 'target': outside}],
                    'wrong_label': [{**edges[0], 'target_is_tr': False}, edges[1]],
                }
                for reason, actual in invalid.items():
                    with self.subTest(reason=reason), self.assertRaisesRegex(Refused, '참조·역참조'):
                        tr.verify_tr_references(reports, actual)

    def test_empty_native_bibliographies_accept_no_relations(self):
        reports = {'38.843': {'referencesTR': ['38.998', '38.843']}}
        self.assertEqual(tr.verify_tr_references(reports, []), 0)

    def test_rp_cq_matches_real_native_generator_and_loader_policies_each_wg(self):
        fields = ('studyItemRpNumber', 'workItemRpNumber')
        cases = [('missing', {}), ('null', dict.fromkeys(fields)), ('empty', dict.fromkeys(fields, '')),
                 ('valid', dict(zip(fields, ('RP-123456', 'RP-654321')))),
                 ('unconfirmed', dict(zip(fields, ('RP-12345', ' RP-123456'))))]
        for wg in tr.WGS:
            with patch('common.credentials.neo4j_password', return_value='synthetic'):
                loader = tr.native(wg, 5, 'neo4j/01_load_tr_ontology.py')
            generator = None if wg == 'RAN5' else tr.native(wg, 5, 'tr-parser/02_generate_tr_jsonld.py')
            for case, values in cases:
                with self.subTest(wg=wg, case=case), redirect_stdout(io.StringIO()):
                    report = {'trNumber': SPECS[wg], 'trVersion': '18.0.0', 'trTitle': 'Synthetic RP evidence',
                              'trStatus': 'Published', 'scope': 'Study scope', 'conclusions': 'Study result',
                              'targetRelease': 'Rel-18', 'referencesTR': [], **values}
                    if wg == 'RAN1':
                        nodes = [generator.create_technical_report_instance(report, [])]
                    elif wg in {'RAN2', 'RAN3'}:
                        nodes = generator.generate_tr_instances([report])
                    elif wg == 'RAN4':
                        nodes = generator.generate_jsonld([report], [])['@graph']
                    else:
                        nodes = [report]
                    captured = []
                    def record(query, **params):
                        if wg == 'RAN1':
                            for field in fields:
                                self.assertIn(f"t.{field} = CASE WHEN tr.{field} <> '' THEN tr.{field} ELSE null END", query)
                            batch = params['batch'][0]
                            captured.append({field: None if batch[field] == '' else batch[field] for field in fields})
                        else:
                            for field in fields:
                                self.assertIn(f'tr.{field} = ${field}', query)
                            captured.append({field: params[field] for field in fields})
                        return SimpleNamespace(single=lambda: {'cnt': 1})
                    loader.load_tr_nodes(SimpleNamespace(run=record), nodes)
                    # Explicit expected outcomes independently pin the native null/empty policies.
                    expected = dict.fromkeys(fields)
                    if (case == 'valid' or case == 'unconfirmed' and wg == 'RAN1'
                            or case in {'empty', 'unconfirmed'} and wg in {'RAN4', 'RAN5'}):
                        expected = dict(values)
                    self.assertEqual(captured, [expected])
                    tr.verify_tr_rp_values(wg, report, captured[0])
                    for field in fields:
                        wrong_values = [None, 'RP-999999'] if expected[field] is not None else ['', 'RP-999999']
                        for wrong in wrong_values:
                            with self.subTest(field=field, wrong=wrong), self.assertRaisesRegex(Refused, field):
                                tr.verify_tr_rp_values(wg, report, {**captured[0], field: wrong})

    def test_cq_reads_both_rp_properties_and_rejects_corruption_before_vectors(self):
        from common import credentials
        from neo4j import GraphDatabase
        with self.fixture() as fixture:
            self.build_instances(fixture)
            report = tr.parsed_documents(fixture.root, fixture.scope, fixture.wg)[0]
            stored = {'spec': report['trNumber'], 'version': report['trVersion'], 'title': report['trTitle'],
                      'status': report['trStatus'], 'release': report['targetRelease'],
                      'scope': report.get('scope'), 'conclusions': report.get('conclusions'),
                      'studyItemRpNumber': None, 'workItemRpNumber': None}
            def read(query, **params):
                if query.startswith('MATCH (t:TechnicalReport) OPTIONAL MATCH'):
                    for field in ('studyItemRpNumber', 'workItemRpNumber'):
                        self.assertIn(f't.{field} AS {field}', query)
                    return [stored]
                if query.startswith('MATCH (t:TechnicalReport)-[r]'):
                    return SimpleNamespace(single=lambda: {'n': 0})
                return []
            @contextmanager
            def session(**kwargs):
                self.assertEqual(kwargs, {'default_access_mode': 'READ'})
                yield SimpleNamespace(execute_read=lambda callback: callback(SimpleNamespace(run=read)))
            @contextmanager
            def driver(*args, **kwargs):
                yield SimpleNamespace(session=session)
            with patch.object(GraphDatabase, 'driver', side_effect=driver), \
                    patch.object(credentials, 'neo4j_auth', return_value=('neo4j', 'synthetic')), \
                    patch.object(tr, 'chunk_documents', return_value=[]), patch('qdrant_client.QdrantClient') as vector:
                for field in ('studyItemRpNumber', 'workItemRpNumber'):
                    stored[field] = 'RP-999999'
                    with self.subTest(field=field), self.assertRaisesRegex(Refused, field):
                        tr.cq(fixture.root, fixture.scope, fixture.wg)
                    stored[field] = None
                vector.assert_not_called()

    def test_material_paths_isolate_mixed_ts_tr_references_and_work(self):
        scope = selected_scope(documents=['RAN1:TS:38.214:18', 'RAN1:TR:38.843:17', 'RAN3:TR:38.743:16'])
        root = Path('/tmp/spectra-selected-tr-path-contract')
        tr_paths, ts_paths = tr.paths(root, scope, 'RAN1'), sources.paths(root, scope, 'RAN1', 'TS')
        self.assertNotEqual(tr_paths['references'], ts_paths['references'])
        self.assertNotEqual(tr_paths['work'], ts_paths['work'])
        self.assertEqual(tr_paths['instances'].name, 'RAN1')
        self.assertFalse(tr.preflight(root, scope, 'RAN1')['full_corpus_CQ_executed'])
        with self.assertRaises(Refused):
            tr.paths(root, scope, 'RAN2')


if __name__ == '__main__':
    unittest.main()
