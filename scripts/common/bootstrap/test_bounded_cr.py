#!/usr/bin/env python3
"""Native CR pack fixtures exercise exact scope, original bytes and document parity.

Spec: selected CR document/body profile in the internal install guide.
Ontology: official pack -> native form -> CR/CRPack/Release/Spec -> changed body.
Cycle: synthetic HTTP ZIP/DOCX -> real WG readers/generators -> connected SHACL.
Network, DB and model clients are unused. The token-count and embedding boundary
fixtures check input preservation; they do not measure encoder/search quality.
"""
from contextlib import contextmanager, ExitStack, redirect_stdout, redirect_stderr
from copy import deepcopy
from dataclasses import asdict
import ast
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

import bounded_scope as bs
import bounded_cr as cr
from bootstrap_runtime import Refused, file_hash, bootstrap_lock, LOCK_ENV

URL = 'https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/TSGR_102/Docs/RP-233707.zip'
SPECS = {'RAN1': '38.211', 'RAN2': '38.331', 'RAN3': '38.413', 'RAN4': '38.101-1', 'RAN5': '38.521-1'}
TDOCS = {'RAN1': 'R1-9900001', 'RAN2': 'R2-9900001', 'RAN3': 'R3-990001',
         'RAN4': 'R4-9900001', 'RAN5': 'R5-990001'}


def selected_scope(wg='RAN1', release=18, packs=None):
    requested = {wg: None}
    return dict(wgs=[wg], requested=requested, company_min_tdocs=10, full=False, meetings={}, written={},
        **bs.selection_from_options(build_mode='bounded', wgs=[wg], requested=requested,
            cr_packs=packs or [f'{wg}:{release}:{URL}']))


def docx_bytes(wg, release=18, *, tdoc=None, spec=None, cr_number='0123', release_evidence=True):
    from docx import Document
    from docx.oxml import OxmlElement
    document = Document()
    document.add_paragraph(f'3GPP TSG RAN WG{wg[-1]} Meeting #999 {tdoc or TDOCS[wg]}')
    document.add_paragraph('CR-Form-v12.2')
    document.add_paragraph('CHANGE REQUEST')
    rows = [[spec or SPECS[wg], 'CR', cr_number, 'rev', '1', 'Current version:', f'{release}.0.0'],
            ['Release:', f'Rel-{release}' if release_evidence else ''], ['Title:', 'Synthetic selected radio change'], ['Category:', 'F'],
            ['Source to WG:', 'Synthetic source'], ['Work item code:', 'SYNTHETIC_WI'],
            ['Reason for change:', 'Synthetic reason preserves source-owned radio evidence.'],
            ['Summary of change:', 'Synthetic summary changes the radio condition.'],
            ['Consequences if not approved:', 'Synthetic consequence keeps the original condition.'],
            ['Clauses affected:', '4'], ['Synthetic field 1', 'Synthetic value 1'], ['Synthetic field 2', 'Synthetic value 2']]
    form = document.add_table(rows=len(rows), cols=7)
    for row, values in zip(form.rows, rows):
        for cell, value in zip(row.cells, values):
            cell.text = value
    document.add_paragraph('Proposed change')
    document.add_heading('4 Synthetic radio evidence', 1)
    document.add_paragraph('BEFORE_TABLE ' + 'The selected radio condition retains its complete source evidence. ' * 23)
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = 'Parameter', 'Evidence'
    table.cell(1, 0).text, table.cell(1, 1).text = 'TABLE_EVIDENCE', 'exact native value'
    paragraph = document.add_paragraph('AFTER_TABLE ')
    equation, run, token = OxmlElement('m:oMath'), OxmlElement('m:r'), OxmlElement('m:t')
    token.text = 'MATH_EVIDENCE=alpha+beta'
    run.append(token); equation.append(run); paragraph._p.append(equation)
    document.add_paragraph('AFTER_MATH ' + 'The proposed condition preserves the complete ordered evidence. ' * 23)
    buffer = io.BytesIO(); document.save(buffer)
    return buffer.getvalue()


def cover_bytes(wg, *, tdoc=None, release=18, spec=None):
    from docx import Document
    document = Document()
    document.add_paragraph('3GPP TSG-RAN Meeting #102')
    headers = ['TS', 'CR', 'Rev', 'Rel', 'Title', 'Cat', 'Vsn', '@ Mtg', 'TD#',
               'Source to WG', 'Work Item', 'Clauses affected', 'Other Aff Specs']
    values = [spec or SPECS[wg], '0123', '1', str(release), 'Synthetic selected radio change',
              'F', f'{release}.0.0', f'{wg}#999', tdoc or TDOCS[wg], 'Synthetic source', 'SYNTHETIC_WI', '4', '']
    table = document.add_table(rows=2, cols=len(headers))
    for row, texts in zip(table.rows, (headers, values)):
        for cell, value in zip(row.cells, texts):
            cell.text = value
    buffer = io.BytesIO(); document.save(buffer)
    return buffer.getvalue()


def archive_bytes(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in files.items():
            archive.writestr(name, value)
    return buffer.getvalue()


class Response:
    status_code = 200
    def __init__(self, url, data):
        self.url, self.data = url, data
        self.headers = {'Content-Length': str(len(data)), 'Content-Type': 'application/zip'}
    def __enter__(self):
        return self
    def __exit__(self, *_):
        return False
    def raise_for_status(self):
        pass
    def iter_content(self, **_):
        for offset in range(0, len(self.data), 8192):
            yield self.data[offset:offset + 8192]


class BoundedCRTests(unittest.TestCase):
    @contextmanager
    def fixture(self, wg='RAN1', release=18, *, files=None):
        with ExitStack() as stack:
            root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='spectra-bounded-cr-')))
            scope = selected_scope(wg, release)
            native_name = f'{TDOCS[wg]} {SPECS[wg].replace(".", "")}_CR0123r1.docx'
            originals = files or {native_name: docx_bytes(wg, release), 'RP-233707_cover.docx': cover_bytes(wg, release=release)}
            packed = archive_bytes(originals)
            for name in ('tdoc-ontology.ttl', 'tdoc-ontology-shapes.ttl'):
                target = root / 'ontology/schema' / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(cr.ROOT / 'ontology/schema' / name, target)
            from common import chunker
            stack.enter_context(patch.object(chunker, 'count_tokens', side_effect=lambda text, **_: len(text.split())))
            stack.enter_context(patch('common.credentials.neo4j_password', return_value='synthetic'))
            stack.enter_context(patch('requests.get', side_effect=lambda url, **_: Response(url, packed)))
            stack.enter_context(redirect_stdout(io.StringIO()))
            yield SimpleNamespace(root=root, scope=scope, wg=wg, release=release, files=originals,
                                  packed=packed, native_name=native_name, paths=cr.paths(root, scope, wg))

    def build_body(self, fixture):
        cr.urls(fixture.root, fixture.scope, fixture.wg)
        cr.download(fixture.root, fixture.scope, fixture.wg)
        cr.transform(fixture.root, fixture.scope, fixture.wg)

    def build_metadata(self, fixture):
        self.build_body(fixture)
        cr.parse(fixture.root, fixture.scope, fixture.wg)
        cr.jsonld(fixture.root, fixture.scope, fixture.wg)

    def test_actual_native_form_projection_and_connected_shacl_each_wg(self):
        for wg in cr.WGS:
            with self.subTest(wg=wg), self.fixture(wg) as fixture:
                self.build_metadata(fixture)
                rows = cr.parsed_documents(fixture.root, fixture.scope, wg)
                self.assertEqual(len(rows), 1)
                row = rows[0]
                self.assertEqual((row['tdoc_number'], row['spec_number'], row['release'], row['cr_pack_id']),
                                 (TDOCS[wg], SPECS[wg], 'Rel-18', 'RP-233707'))
                self.assertEqual(row['cr_number'], '0123')
                self.assertIn('Synthetic reason', row['reason_for_change'])
                nodes = [node for document in cr.instance_documents(fixture.root, fixture.scope, wg) for node in document['@graph']]
                self.assertEqual(sum(node['@type'].removeprefix('tdoc:') == 'CR' for node in nodes), 1)
                self.assertFalse(any(node['@type'].removeprefix('tdoc:') in ('Section', 'WorkItem', 'Decision', 'Agreement') for node in nodes))
                self.assertFalse(any('modifiesSection' in node or 'modifiedByCR' in node for node in nodes))
                self.assertTrue(cr.shacl(fixture.root, fixture.scope, wg)['passed'])
                self.assertEqual(cr.source_manifest(fixture.root, fixture.scope, wg)['files'],
                                 cr._inventory(fixture.root, fixture.paths['source']))

    def independent_native(self, fixture):
        """Full-shaped native input in another root; call original cores directly."""
        with tempfile.TemporaryDirectory(prefix='spectra-native-cr-') as temporary:
            root = Path(temporary)
            location = cr.paths(root, fixture.scope, fixture.wg)
            shutil.copytree(fixture.paths['derived'], location['derived'])
            # Verify every input byte before parsing; relative paths match native slots.
            self.assertEqual(cr._inventory(root, location['derived']), cr._inventory(fixture.root, fixture.paths['derived']))
            parser = cr._parser(fixture.wg)
            body_path = cr.pack_directory(location['derived'], cr.selected_packs(fixture.scope, fixture.wg)[0]) / fixture.native_name
            import cr_inputs, cr_other_wg, tsg_cr_decision
            with ExitStack() as stack:
                stack.enter_context(patch.object(cr_inputs.axis, 'PROJECT_ROOT', root))
                stack.enter_context(patch.object(cr_other_wg, '_ROOT', root))
                stack.enter_context(patch.object(tsg_cr_decision, '_ROOT', root))
                stack.enter_context(patch.object(tsg_cr_decision, 'REPORTS', root / 'unselected_meetings'))
                cr_other_wg._slot.cache_clear(); tsg_cr_decision._lists.cache_clear()
                for key, value in (('PROJECT_ROOT', root), ('INPUT_DIR', location['derived']), ('OUTPUT_DIR', location['parsed'])):
                    setattr(parser, key, value)
                location['parsed'].mkdir(parents=True)
                if fixture.wg != 'RAN5':
                    cover_parser = cr.native(fixture.wg, 4, 'cr-parser/01_parse_cover_sheets.py')
                    cover_parser.PROJECT_ROOT = root
                    cover = cover_parser.parse_cover_sheet(body_path.parent / 'RP-233707_cover.docx', 'Rel-18')
                    cr.save_json(root, location['parsed'] / 'cover_sheets.json', {'crpacks': [asdict(cover)]})
                original = parser.parse_cr_document(body_path, 'Rel-18')
                self.assertFalse(original.errors)
                record = parser.cr_record(original)
                cr.save_json(root, location['parsed'] / 'cr_documents.json',
                             {'cr_documents' if fixture.wg == 'RAN1' else 'documents': [record], 'metadata': {}})
                if fixture.wg == 'RAN5':
                    packs, stats = parser.build_crpacks([original])
                    cr.save_json(root, location['parsed'] / 'crpacks.json', {'packs': packs, 'metadata': stats})
                chunker = cr.native(fixture.wg, 8, 'cr-parser/01_parse_cr_chunks.py')
                chunker.PROJECT_ROOT, chunker.INPUT_DIR = root, location['derived']
                if fixture.wg != 'RAN5':
                    chunker.PHASE4_DIR = location['parsed']
                    cover_map, cr_map = chunker.load_phase4_metadata()
                    collected = chunker.collect_cr_files(cover_map, cr_map)[0] if fixture.wg == 'RAN4' else chunker.collect_cr_files()
                    self.assertEqual(collected, [body_path])
                    native_chunks = chunker.parse_single_cr(body_path, cover_map, cr_map)
                else:
                    chunker.PHASE4_META = location['parsed'] / 'cr_documents.json'
                    reader = chunker._Reader()
                    try:
                        form, proposal, error, _ = reader.read(str(body_path))
                        self.assertIsNotNone(form, error)
                        self.assertIsNotNone(proposal, error)
                        form.tdoc_number, form.spec_number, form.release = record['tdoc_number'], record['spec_number'], record['release']
                        meta = {'cr_number': record['cr_number'], 'rev': record['rev'],
                                'cr_pack_id': record['cr_pack_id'], 'meeting': '', 'tsg_meeting': 'RAN#102',
                                'source': '', 'title': record['title'], 'work_item': record['work_item']}
                        import cr_identity
                        native_chunks = chunker.generate_cr_chunks(form, *proposal,
                            phase4_meta=meta, cr_number=cr_identity.cr_label(meta))
                    finally:
                        reader.close()
                # Explicit native CLI serialization is checked separately for WG5.
                rows = chunker._harden_per_cr([cr.native_chunk_dict(row, fixture.wg) for row in native_chunks])
                cr_other_wg._slot.cache_clear(); tsg_cr_decision._lists.cache_clear()
                return record, rows

    def test_original_bytes_native_order_ID_body_and_encoder_input_each_wg(self):
        for wg in cr.WGS:
            with self.subTest(wg=wg), self.fixture(wg) as fixture:
                self.build_metadata(fixture)
                before_source = cr._inventory(fixture.root, fixture.paths['source'])
                before_body = cr._inventory(fixture.root, fixture.paths['derived'])
                cr.chunks(fixture.root, fixture.scope, wg)
                stored = cr.chunk_document(fixture.root, fixture.scope, wg)
                native_record, native_rows = self.independent_native(fixture)
                self.assertEqual(cr.parsed_documents(fixture.root, fixture.scope, wg)[0], native_record)
                actual = stored['chunks']
                self.assertEqual(len(actual), len(native_rows))
                for bounded, original in zip(actual, native_rows):
                    self.assertEqual({key: bounded[key] for key in original}, original)
                    self.assertEqual(set(bounded) - set(original), set(cr.PROVENANCE_FIELDS) - set(original))
                text = '\n'.join(row['text'] for row in actual)
                self.assertLess(text.index('BEFORE_TABLE'), text.index('TABLE_EVIDENCE'))
                self.assertLess(text.index('TABLE_EVIDENCE'), text.index('AFTER_TABLE'))
                self.assertLess(text.index('AFTER_TABLE'), text.index('MATH_EVIDENCE'))
                self.assertLess(text.index('MATH_EVIDENCE'), text.index('AFTER_MATH'))
                loader = cr.native(wg, 8, 'qdrant/01_load_qdrant.py')
                captured = []
                encoder = SimpleNamespace(embed_texts=lambda texts: captured.extend(texts) or [[1.0, 0.0] for _ in texts])
                points, failed = loader.process_batch(encoder, [row['text'].strip() for row in actual], actual)
                self.assertEqual(failed, 0)
                self.assertEqual(captured, [row['text'].strip() for row in native_rows])
                self.assertEqual([point.id for point in points], [loader.generate_point_id(row['chunkId']) for row in native_rows])
                self.assertEqual(before_source, cr._inventory(fixture.root, fixture.paths['source']))
                self.assertEqual(before_body, cr._inventory(fixture.root, fixture.paths['derived']))

    def test_native_actual_release_intersection_and_foreign_WG_exclusion(self):
        for wg in cr.WGS:
            foreign = 'RAN2' if wg != 'RAN2' else 'RAN1'
            files = {f'{TDOCS[wg]} {SPECS[wg].replace(".", "")}_CR0123r1.docx': docx_bytes(wg),
                     f'{TDOCS[wg][:-1]}2 old.docx': docx_bytes(wg, 17, tdoc=TDOCS[wg][:-1]+'2'),
                     f'{TDOCS[foreign]} foreign.docx': docx_bytes(foreign),
                     'RP-233707_cover.docx': cover_bytes(wg)}
            with self.subTest(wg=wg), self.fixture(wg, files=files) as fixture:
                self.build_metadata(fixture)
                cr.chunks(fixture.root, fixture.scope, wg)
                self.assertEqual({row['tdocNumber'] for row in cr.chunk_document(fixture.root, fixture.scope, wg)['chunks']}, {TDOCS[wg]})
                document = json.loads((fixture.paths['parsed'] / 'cr_documents.json').read_text())
                self.assertEqual(len(document['metadata']['selection_excluded']), 1)
                self.assertTrue(document['metadata']['other_wg_cr'])
                self.assertEqual(len(cr.body_manifest(fixture.root, fixture.scope, wg)['files']), 4)

    def test_empty_actual_release_intersection_preserves_previous_output(self):
        with self.fixture(files={'R1-9900001.docx': docx_bytes('RAN1', 17)}) as fixture:
            self.build_body(fixture)
            target = fixture.paths['parsed'] / 'cr_documents.json'
            target.parent.mkdir(parents=True)
            target.write_text('previous-output')
            with self.assertRaises(Refused):
                cr.parse(fixture.root, fixture.scope, fixture.wg)
            self.assertEqual(target.read_text(), 'previous-output')

    def test_nested_same_basename_full_inventory_and_tampering(self):
        nested = archive_bytes({'same.docx': docx_bytes('RAN1')})
        files = {'a.zip': nested, 'b.zip': nested}
        with self.fixture(files=files) as fixture:
            self.build_body(fixture)
            proof = cr.body_manifest(fixture.root, fixture.scope, fixture.wg)
            expected = {'a.zip', 'b.zip', 'a/same.docx', 'b/same.docx'}
            base = cr.pack_directory(fixture.paths['derived'], cr.selected_packs(fixture.scope, fixture.wg)[0])
            self.assertEqual({(fixture.root / name).relative_to(base).as_posix() for name in proof['files']}, expected)
            (base / 'b/same.docx').unlink()
            with self.assertRaises((Refused, OSError)):
                cr.body_manifest(fixture.root, fixture.scope, fixture.wg)

    def test_zip_traversal_symlink_duplicate_and_nested_conflict_are_refused(self):
        for name in ('../escape.docx', '/absolute.docx', 'C:/escape.docx', 'a\\escape.docx'):
            with self.subTest(name=name), self.assertRaises(Refused):
                cr.check_archive(io.BytesIO(archive_bytes({name: b'bad'})))
        for kind in ('symlink', 'duplicate', 'nested'):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w') as archive:
                if kind == 'symlink':
                    entry = zipfile.ZipInfo('link'); entry.create_system = 3; entry.external_attr = (stat.S_IFLNK | 0o777) << 16
                    archive.writestr(entry, '../escape')
                elif kind == 'duplicate':
                    archive.writestr('same', 'one')
                    with self.assertWarns(UserWarning):
                        archive.writestr('same', 'two')
                else:
                    archive.writestr('nested.zip', archive_bytes({'../escape.docx': b'bad'}))
            with self.subTest(kind=kind), self.assertRaises(Refused):
                cr.check_archive(io.BytesIO(buffer.getvalue()))

    def test_scope_or_source_manifest_tampering_is_refused(self):
        with self.fixture() as fixture:
            self.build_body(fixture)
            path = fixture.paths['work'] / 'source-manifest.json'
            proof = json.loads(path.read_text()); proof['packs'][0]['release'] = 'Rel-17'
            path.write_text(json.dumps(proof))
            with self.assertRaises(Refused):
                cr.body_manifest(fixture.root, fixture.scope, fixture.wg)
        with self.fixture() as fixture:
            self.build_body(fixture)
            target = next(fixture.paths['source'].rglob('*.zip'))
            with target.open('ab') as stream:
                stream.write(b'tampered')
            with self.assertRaises(Refused):
                cr.body_manifest(fixture.root, fixture.scope, fixture.wg)

    def test_invalid_native_JSONLD_values_are_refused_even_with_rehashed_manifest(self):
        with self.fixture() as fixture:
            self.build_metadata(fixture)
            path = fixture.paths['instances'] / 'cr_extensions.jsonld'
            document = json.loads(path.read_text()); document['@graph'][0]['tdoc:reasonForChange'] = 'invented'
            path.write_text(json.dumps(document))
            proof = fixture.paths['work'] / 'metadata-manifest.json'
            manifest = json.loads(proof.read_text()); manifest['files'][path.relative_to(fixture.root).as_posix()] = file_hash(path)
            proof.write_text(json.dumps(manifest))
            with self.assertRaises(Refused):
                cr.instance_documents(fixture.root, fixture.scope, fixture.wg)

    def test_native_vector_ID_text_release_and_inventory_are_exact(self):
        with self.fixture() as fixture:
            self.build_metadata(fixture)
            cr.chunks(fixture.root, fixture.scope, fixture.wg)
            document = cr.chunk_document(fixture.root, fixture.scope, fixture.wg)
            loader = cr.native(fixture.wg, 8, 'qdrant/01_load_qdrant.py')
            points = [SimpleNamespace(id=loader.generate_point_id(row['chunkId']), payload=deepcopy(row), vector=[1.0, 0.0]) for row in document['chunks']]
            client = SimpleNamespace(get_collections=lambda: SimpleNamespace(collections=[SimpleNamespace(name='synthetic')]),
                count=lambda *_, **__: SimpleNamespace(count=len(points)), scroll=lambda *_, **__: (points, None),
                get_collection=lambda *_: SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
                    vectors=SimpleNamespace(size=2, distance='Cosine')))))
            cr.verify_vector_inventory(client, 'synthetic', document, loader.generate_point_id, dimension=2)
            for field, value in (('text', 'altered body'), ('release', 'Rel-17'), ('sourceFiles', ['foreign.docx'])):
                before = deepcopy(points[0].payload)
                points[0].payload[field] = value
                with self.subTest(field=field), self.assertRaises(Refused):
                    cr.verify_vector_inventory(client, 'synthetic', document, loader.generate_point_id, dimension=2)
                points[0].payload = before
            points[0].id += 1
            with self.assertRaises(Refused):
                cr.verify_vector_inventory(client, 'synthetic', document, loader.generate_point_id, dimension=2)

    def test_native_graph_properties_and_directed_pack_cross_spec_are_exact(self):
        with self.fixture() as fixture:
            self.build_metadata(fixture)
            records = cr.parsed_documents(fixture.root, fixture.scope, fixture.wg)
            records[0]['affects_core_spec'] = ['38.212']
            facts = cr.graph_values(records)
            nodes = [{'kind': 'CR', 'identity': row['tdocNumber'], 'properties': {**row,
                      'scopeDigest': bs.selection_digest(fixture.scope), 'validationProfile': cr.PROFILE}} for row in facts]
            nodes += [{'kind': 'CRPack', 'identity': 'RP-233707', 'properties': {'tsgMeeting': 'RAN#102'}}]
            nodes += [{'kind': 'Spec', 'identity': spec, 'properties': {'id': cr._uri('spec', spec)}} for spec in ('38.211', '38.212')]
            nodes += [{'kind': 'Release', 'identity': 'Rel-18', 'properties': {'id': cr._uri('release', 'Rel-18')}}]
            wanted = {('BELONGS_TO_CR_PACK', 'CR', TDOCS['RAN1'], 'CRPack', 'RP-233707'),
                      ('HAS_CR', 'CRPack', 'RP-233707', 'CR', TDOCS['RAN1']),
                      ('MODIFIES', 'CR', TDOCS['RAN1'], 'Spec', '38.211'),
                      ('TARGET_RELEASE', 'CR', TDOCS['RAN1'], 'Release', 'Rel-18'),
                      ('AFFECTS_CORE_SPEC', 'CR', TDOCS['RAN1'], 'Spec', '38.212')}
            edges = [dict(zip(('relation', 'source_kind', 'source', 'target_kind', 'target'), edge)) for edge in sorted(wanted)]
            for node in nodes:
                node['labels'] = [node['kind']]
            cr.verify_graph_inventory(fixture.scope, records, {'RP-233707': 'RAN#102'}, nodes, edges)
            for field, value in (('reasonForChange', 'invented'), ('release', None), ('crNumber', '9999')):
                before = nodes[0]['properties'][field]; nodes[0]['properties'][field] = value
                with self.subTest(field=field), self.assertRaises(Refused):
                    cr.verify_graph_inventory(fixture.scope, records, {'RP-233707': 'RAN#102'}, nodes, edges)
                nodes[0]['properties'][field] = before
            for invalid in (edges[:-1], edges + [edges[0]], [{**row, 'relation': 'MODIFIES_SECTION'} if index == 0 else row for index, row in enumerate(edges)]):
                with self.assertRaises(Refused):
                    cr.verify_graph_inventory(fixture.scope, records, {'RP-233707': 'RAN#102'}, nodes, invalid)

    def test_actual_labels_reject_merged_other_material_and_duplicate_labels(self):
        with self.fixture() as fixture:
            self.build_metadata(fixture)
            rows = cr.parsed_documents(fixture.root, fixture.scope, fixture.wg)
            nodes = [{'kind': 'CR', 'identity': TDOCS['RAN1'], 'labels': ['CR'],
                      'properties': {**cr.graph_values(rows)[0], 'scopeDigest': bs.selection_digest(fixture.scope),
                                     'validationProfile': cr.PROFILE}},
                     {'kind': 'CRPack', 'identity': 'RP-233707', 'labels': ['CRPack'], 'properties': {'tsgMeeting': 'RAN#102'}},
                     {'kind': 'Spec', 'identity': '38.211', 'labels': ['Spec'], 'properties': {'id': cr._uri('spec', '38.211')}},
                     {'kind': 'Release', 'identity': 'Rel-18', 'labels': ['Release'], 'properties': {'id': cr._uri('release', 'Rel-18')}}]
            edges = [dict(zip(('relation', 'source_kind', 'source', 'target_kind', 'target'), edge))
                     for edge in cr.expected_graph_edges(rows)]
            cr.verify_graph_inventory(fixture.scope, rows, {'RP-233707': 'RAN#102'}, nodes, edges)
            for labels in (['CR', 'Tdoc'], ['CR', 'TR'], ['CR', 'CR'], [], ['Tdoc']):
                nodes[0]['labels'] = labels
                with self.subTest(labels=labels), self.assertRaises(Refused):
                    cr.verify_graph_inventory(fixture.scope, rows, {'RP-233707': 'RAN#102'}, nodes, edges)

    def test_other_material_collections_of_selected_WG_must_be_empty(self):
        document = {'chunks': [{'chunkId': 'native-id', 'text': 'original native body'}]}
        point = SimpleNamespace(id=1, payload=deepcopy(document['chunks'][0]), vector=[1.0, 0.0])
        counts = {'ran1_cr_chunks': 1, 'ran1_ts_sections': 0, 'ran1_email_chunks': 0, 'ran2_cr_chunks': 10}
        client = SimpleNamespace(get_collections=lambda: SimpleNamespace(collections=[SimpleNamespace(name=name) for name in counts]),
            get_collection=lambda *_: SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(vectors=SimpleNamespace(size=2, distance='Cosine')))),
            count=lambda name=None, **kwargs: SimpleNamespace(count=counts[name or kwargs['collection_name']]),
            scroll=lambda *_, **__: ([point], None))
        cr.verify_vector_inventory(client, 'ran1_cr_chunks', document, lambda _: 1, dimension=2)
        for name in ('ran1_ts_sections', 'ran1_email_chunks'):
            counts[name] = 1
            with self.subTest(collection=name), self.assertRaises(Refused):
                cr.verify_vector_inventory(client, 'ran1_cr_chunks', document, lambda _: 1, dimension=2)
            counts[name] = 0
        del counts['ran1_cr_chunks']
        with self.assertRaises(Refused):
            cr.verify_vector_inventory(client, 'ran1_cr_chunks', document, lambda _: 1, dimension=2)

    def test_native_directory_release_fallback_is_refused_without_source_evidence_each_WG(self):
        for wg in cr.WGS:
            files = {TDOCS[wg] + '.docx': docx_bytes(wg, release_evidence=False)}
            with self.subTest(wg=wg), self.fixture(wg, files=files) as fixture:
                self.build_body(fixture)
                with self.assertRaisesRegex(Refused, 'Release 근거'):
                    cr.parse(fixture.root, fixture.scope, wg)
                self.assertFalse((fixture.paths['work'] / 'parsed-manifest.json').exists())
                self.assertFalse(fixture.paths['parsed'].exists())
        # An explicit native filename token remains valid even when the form's
        # Release cell is blank: this is the original parser's first evidence.
        with self.fixture(files={'R1-9900001 (Rel-18).docx': docx_bytes('RAN1', release_evidence=False)}) as fixture:
            self.build_metadata(fixture)
            self.assertEqual(cr.parsed_documents(fixture.root, fixture.scope, fixture.wg)[0]['release'], 'Rel-18')

    def test_registered_vector_geometry_and_collection_configuration(self):
        document = {'chunks': [{'chunkId': 'native-id', 'text': 'original native body'}]}
        point = SimpleNamespace(id=1, payload=deepcopy(document['chunks'][0]), vector=[1.0, 0.0])
        config = SimpleNamespace(size=2, distance='Cosine')
        client = SimpleNamespace(get_collections=lambda: SimpleNamespace(collections=[SimpleNamespace(name='synthetic')]),
            get_collection=lambda *_: SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(vectors=config))),
            count=lambda *_, **__: SimpleNamespace(count=1), scroll=lambda *_, **__: ([point], None))
        self.assertEqual(cr.verify_vector_inventory(client, 'synthetic', document, lambda _: 1, dimension=2), {'native-id': [1.0, 0.0]})
        for vector in ([0.0, 0.0], [float('nan'), 0], [float('inf'), 0], [1.0], [True, 0], [2.0, 0.0]):
            point.vector = vector
            with self.subTest(vector=vector), self.assertRaises(Refused):
                cr.verify_vector_inventory(client, 'synthetic', document, lambda _: 1, dimension=2)
        point.vector = [1.0, 0.0]
        for size, distance in ((3, 'Cosine'), (2, 'Dot'), (2, 'Euclid')):
            config.size, config.distance = size, distance
            with self.subTest(size=size, distance=distance), self.assertRaises(Refused):
                cr.verify_vector_inventory(client, 'synthetic', document, lambda _: 1, dimension=2)

    def test_exact_cosine_search_accepts_native_inputs_and_rejects_score_rank_payload_leaks(self):
        rows = [{'chunkId': identity, 'tdocNumber': 'R1-9900001', 'release': 'Rel-18', 'specReleases': ['Rel-18'],
                 'chunkType': 'body', 'text': 'Exact native radio body ' + identity} for identity in ('first', 'middle', 'last')]
        vectors = {'first': [1.0, 0.0], 'middle': [0.6, 0.8], 'last': [-1.0, 0.0]}
        point_ids = {'first': 1, 'middle': 2, 'last': 3}
        corruption, captured = [None], []
        def query(**kwargs):
            self.assertTrue(kwargs['search_params'].exact)
            captured.append(kwargs['query'])
            outside = kwargs['query_filter'] and any(condition.match.value == '__outside_selected_CR__'
                for condition in kwargs['query_filter'].must)
            hits = [] if outside else [SimpleNamespace(id=point_ids[row['chunkId']], score=vectors[row['chunkId']][0], payload=deepcopy(row)) for row in rows]
            if hits:
                if corruption[0] == 'score': hits[0].score = 0.75
                if corruption[0] == 'rank': hits.reverse()
                if corruption[0] == 'duplicate': hits[-1] = hits[0]
                if corruption[0] == 'payload': hits[0].payload['text'] = 'altered'
                if corruption[0] == 'unknown': hits[0].id = 99
                if corruption[0] == 'missing': hits.pop()
            elif corruption[0] == 'outside':
                hits = [SimpleNamespace(id=1, score=1.0, payload=deepcopy(rows[0]))]
            return SimpleNamespace(points=hits)
        with patch('common.embedding_registry.encoder_for', return_value=SimpleNamespace(dim=2)), \
                patch('common.embedding_registry.embed_query_local', return_value=[1.0, 0.0]) as encoder:
            result = cr.verify_search(SimpleNamespace(query_points=query), 'synthetic', {'chunks': rows}, vectors, point_ids.__getitem__)
            self.assertEqual({row['mode'] for row in result}, {'exact_CR_and_Release', 'selected_collection', 'outside_selected_Release'})
            encoder.assert_called_once_with('synthetic', rows[0]['text'][:600])
            self.assertTrue(all(vector == [1.0, 0.0] for vector in captured))
            for kind in ('score', 'rank', 'duplicate', 'payload', 'unknown', 'missing', 'outside'):
                corruption[0] = kind
                with self.subTest(kind=kind), self.assertRaises(Refused):
                    cr.verify_search(SimpleNamespace(query_points=query), 'synthetic', {'chunks': rows}, vectors, point_ids.__getitem__)

    def test_document_samples_preserve_native_body_order_strip_and_point_identity(self):
        rows = [
            {'chunkId': 'second-header', 'tdocNumber': 'R1-9900002', 'release': 'Rel-18',
             'chunkType': 'header', 'text': 'second header'},
            {'chunkId': 'second-section', 'tdocNumber': 'R1-9900002', 'release': 'Rel-18',
             'chunkType': 'body_section', 'text': '\n  native section body\t', 'content': 'unused fallback'},
            {'chunkId': 'second-body', 'tdocNumber': 'R1-9900002', 'release': 'Rel-18',
             'chunkType': 'body', 'text': 'later native body'},
            {'chunkId': 'first-header', 'tdocNumber': 'R1-9900001', 'release': 'Rel-18',
             'chunkType': 'header', 'text': 'first header'},
            {'chunkId': 'first-body', 'tdocNumber': 'R1-9900001', 'release': 'Rel-18',
             'chunkType': 'body', 'text': '  exact\n native body \n'},
            {'chunkId': 'first-later-body', 'tdocNumber': 'R1-9900001', 'release': 'Rel-18',
             'chunkType': 'body', 'text': 'later first body'},
            {'chunkId': 'old-header', 'tdocNumber': 'R1-9900001', 'release': 'Rel-17',
             'chunkType': 'header', 'text': '\t actual old native header \n'},
            {'chunkId': 'old-later-header', 'tdocNumber': 'R1-9900001', 'release': 'Rel-17',
             'chunkType': 'header', 'text': 'later old header'},
        ]
        ids = {row['chunkId']: index + 11 for index, row in enumerate(rows)}
        vectors = {row['chunkId']: [float(index), 1.0] for index, row in enumerate(rows)}
        proof = [{'point_id': ids[key], 'cosine': 1.0} for key in ('old-header', 'first-body', 'second-section')]
        with patch.object(cr.sources, 'verify_document_vector_samples', return_value=proof) as verify:
            self.assertIs(cr.verify_document_samples('ran1_cr_chunks', {'chunks': rows}, vectors, ids.__getitem__), proof)
        chosen = ('old-header', 'first-body', 'second-section')
        verify.assert_called_once_with('ran1_cr_chunks',
            {ids[key]: value for key, value in zip(chosen,
                ('actual old native header', 'exact\n native body', 'native section body'))},
            {ids[key]: vectors[key] for key in chosen})
        self.assertEqual(list(verify.call_args.args[1]), [ids[key] for key in chosen])

    def test_document_samples_refuse_empty_missing_native_types_and_missing_vectors(self):
        row = {'chunkId': 'selected-body', 'tdocNumber': 'R1-9900001', 'release': 'Rel-18',
               'chunkType': 'body', 'text': 'native body'}
        cases = (([], {}), ([{**row, 'chunkType': 'invented'}], {'selected-body': [1.0, 0.0]}),
                 ([row], {}), ([{**row, 'text': ' \t\n'}], {'selected-body': [1.0, 0.0]}))
        with patch.object(cr.sources, 'verify_document_vector_samples') as verify:
            for rows, vectors in cases:
                with self.subTest(rows=rows, missing_vectors=not vectors), self.assertRaises(Refused):
                    cr.verify_document_samples('ran1_cr_chunks', {'chunks': rows}, vectors, lambda _: 17)
            verify.assert_not_called()
        with patch.object(cr.sources, 'verify_document_vector_samples', side_effect=Refused('document vector mismatch')) as verify:
            with self.assertRaisesRegex(Refused, 'document vector mismatch'):
                cr.verify_document_samples('ran1_cr_chunks', {'chunks': [row]}, {'selected-body': [0.0, 1.0]}, lambda _: 17)
            verify.assert_called_once_with('ran1_cr_chunks', {17: 'native body'}, {17: [0.0, 1.0]})

    def test_CQ_returns_document_vector_samples_from_native_input_and_stored_point(self):
        row = {'chunkId': 'native-body', 'tdocNumber': 'R1-9900001', 'release': 'Rel-18',
               'chunkType': 'body', 'text': '\n native body \t'}
        vectors = {'native-body': [1.0, 0.0]}
        proof = [{'point_id': 19, 'cosine': 1.0}]
        documents = [{'@graph': [{'@type': 'CRPack', 'tdoc:crPackId': 'RP-233707', 'tdoc:tsgMeeting': 'RAN#102'}]}]
        with tempfile.TemporaryDirectory(prefix='spectra-cr-cq-sample-') as temporary, \
                patch.object(cr, 'instance_documents', return_value=documents), \
                patch.object(cr, 'parsed_documents', return_value=[{'tdoc_number': 'R1-9900001'}]), \
                patch.object(cr, 'chunk_document', return_value={'chunks': [row]}), \
                patch.object(cr, 'verify_graph_inventory', return_value={'cr_documents': 1}), \
                patch.object(cr, 'native', return_value=SimpleNamespace(generate_point_id=lambda _: 19)), \
                patch('common.credentials.neo4j_auth', return_value=('neo4j', 'synthetic')), \
                patch('neo4j.GraphDatabase.driver') as driver, \
                patch('qdrant_client.QdrantClient') as qdrant, \
                patch.object(cr, 'verify_vector_inventory', return_value=vectors), \
                patch.object(cr, 'verify_search', return_value=[]), \
                patch.object(cr.sources, 'verify_document_vector_samples', return_value=proof) as verify:
            driver.return_value.__enter__.return_value.session.return_value.__enter__.return_value.execute_read.return_value = ([], [])
            result = cr.cq(Path(temporary), selected_scope(), 'RAN1')
        self.assertIs(result['document_vector_samples'], proof)
        verify.assert_called_once_with('ran1_cr_chunks', {19: 'native body'}, {19: [1.0, 0.0]})
        qdrant.return_value.close.assert_called_once_with()

    def test_chunk_source_reassignment_to_retained_other_release_is_refused_after_rehash(self):
        files = {'R1-9900001.docx': docx_bytes('RAN1'), 'R1-9900002 old.docx': docx_bytes('RAN1', 17, tdoc='R1-9900002'),
                 'RP-233707_cover.docx': cover_bytes('RAN1')}
        with self.fixture(files=files) as fixture:
            self.build_metadata(fixture)
            cr.chunks(fixture.root, fixture.scope, fixture.wg)
            target = fixture.paths['chunks'] / 'ran1_cr_chunks.json'
            document = json.loads(target.read_text())
            outside = next(name for name in cr.body_manifest(fixture.root, fixture.scope, fixture.wg)['files'] if 'old.docx' in name)
            document['selected_sources'][TDOCS['RAN1']] = [outside]
            for row in document['chunks']:
                row['sourceFiles'] = [outside]
            target.write_text(json.dumps(document))
            proof = fixture.paths['work'] / 'chunks-manifest.json'
            manifest = json.loads(proof.read_text())
            manifest['files'][target.relative_to(fixture.root).as_posix()] = file_hash(target)
            proof.write_text(json.dumps(manifest))
            with self.assertRaises(Refused):
                cr.chunk_document(fixture.root, fixture.scope, fixture.wg)

    def test_phase4_provision_uses_actual_CR_instances_mount(self):
        with self.fixture() as fixture:
            self.build_metadata(fixture)
            with patch.object(cr.sources, 'provision', return_value={'native': 'infrastructure'}) as provision:
                self.assertEqual(cr.provision(fixture.root, fixture.scope, fixture.wg), {'native': 'infrastructure'})
                provision.assert_called_once_with(fixture.root, fixture.scope, fixture.wg, phase=4)

    def test_transform_pending_publication_recovers_identical_original_bytes(self):
        with self.fixture() as fixture:
            cr.urls(fixture.root, fixture.scope, fixture.wg)
            cr.download(fixture.root, fixture.scope, fixture.wg)
            original_save = cr.save_json
            def fail_manifest(root, target, value):
                if target.name == 'body-manifest.json':
                    raise OSError('synthetic interruption after directory publication')
                return original_save(root, target, value)
            before = cr._inventory(fixture.root, fixture.paths['source'])
            with patch.object(cr, 'save_json', side_effect=fail_manifest), self.assertRaises(OSError):
                cr.transform(fixture.root, fixture.scope, fixture.wg)
            published = cr._inventory(fixture.root, fixture.paths['derived'])
            self.assertTrue(published)
            self.assertTrue((fixture.paths['work'] / 'body-pending.json').is_file())
            self.assertFalse((fixture.paths['work'] / 'body-manifest.json').exists())
            converter = cr.native('RAN1', 0, 'transform/01_transform_doc_to_docx.py')
            with patch.object(converter, 'process_file', side_effect=AssertionError('reconversion changes original proof')):
                self.assertTrue(cr.transform(fixture.root, fixture.scope, fixture.wg)['recovered'])
            self.assertEqual(before, cr._inventory(fixture.root, fixture.paths['source']))
            self.assertEqual(published, cr.body_manifest(fixture.root, fixture.scope, fixture.wg)['files'])

    def test_native_output_sets_roll_back_on_partial_publication_failure(self):
        from common import atomic_io
        for action, slot, manifest in (('parse', 'parsed', 'parsed-manifest.json'),
                ('jsonld', 'instances', 'metadata-manifest.json'), ('chunks', 'chunks', 'chunks-manifest.json')):
            with self.subTest(action=action), self.fixture() as fixture:
                self.build_metadata(fixture)
                cr.chunks(fixture.root, fixture.scope, fixture.wg)
                before = cr._inventory(fixture.root, fixture.paths[slot])
                manifest_bytes = (fixture.paths['work'] / manifest).read_bytes()
                original_replace, attempted = atomic_io.os.replace, []
                def interrupted(source, destination):
                    if Path(destination).parent == fixture.paths[slot] and Path(source).parent.name == 'new':
                        attempted.append(destination)
                        if len(attempted) == 2:
                            raise OSError('synthetic second publication failure')
                    return original_replace(source, destination)
                with patch.object(atomic_io.os, 'replace', side_effect=interrupted), self.assertRaises(OSError):
                    getattr(cr, action)(fixture.root, fixture.scope, fixture.wg)
                self.assertEqual(len(attempted), 2)
                self.assertEqual(before, cr._inventory(fixture.root, fixture.paths[slot]))
                self.assertEqual(manifest_bytes, (fixture.paths['work'] / manifest).read_bytes())
                getattr(cr, action)(fixture.root, fixture.scope, fixture.wg)

    def test_meeting_ledgers_are_outside_pack_profile(self):
        with self.fixture() as fixture:
            ledger = cr.sg.axis.tree_path('ontology_input', wg='RAN2', doc_type='meetings', root=fixture.root) / 'tdoc_source_supplements.json'
            ledger.parent.mkdir(parents=True); ledger.write_text('{}')
            with self.assertRaises(Refused):
                cr.preflight(fixture.root, fixture.scope, fixture.wg)

    def test_update_target_overrides_are_refused_before_native_readers_or_writes_each_wg(self):
        for wg in cr.WGS:
            cases = ({'SPECTRA_UPDATE_WG': wg}, {'SPECTRA_UPDATE_WG': 'RAN5' if wg != 'RAN5' else 'RAN1'},
                     {'SPECTRA_UPDATE_WG': ''}, {'SPECTRA_CR_COLLECTION': 'ran2_cr_chunks'},
                     {'SPECTRA_UPDATE_WG': wg, 'SPECTRA_CR_COLLECTION': wg.lower() + '_cr_chunks',
                      'QDRANT_HOST': 'localhost', 'QDRANT_PORT': '6333'},
                     {'SPECTRA_UPDATE_WG': wg, 'SPECTRA_CR_COLLECTION': 'ran2_cr_chunks',
                      'QDRANT_HOST': 'synthetic-other-service', 'QDRANT_PORT': '16333'})
            for environment in cases:
                with self.subTest(wg=wg, environment=environment), tempfile.TemporaryDirectory() as temporary, \
                        patch.dict(os.environ, environment, clear=True), \
                        patch.object(cr, 'chunk_document') as readers, patch.object(cr, 'run_cli') as writer, \
                        patch.object(cr, 'native') as native:
                    root, scope = Path(temporary), selected_scope(wg)
                    for action in (cr.preflight, cr.embed):
                        with self.assertRaisesRegex(Refused, 'Phase-11'):
                            action(root, scope, wg)
                    readers.assert_not_called()
                    native.assert_not_called()
                    writer.assert_not_called()
                    self.assertFalse(list(root.iterdir()))

    def test_dotenv_update_target_overrides_are_refused_without_environment_or_file_mutation(self):
        cases = ('export SPECTRA_UPDATE_WG="RAN1"\nQDRANT_HOST=synthetic-other-service\n'
                 'QDRANT_PORT=16333\nSPECTRA_CR_COLLECTION=ran2_cr_chunks\n',
                 'SPECTRA_CR_COLLECTION=\n')
        for contents in cases:
            with self.subTest(contents=contents), tempfile.TemporaryDirectory() as temporary, \
                    patch.dict(os.environ, {}, clear=True), patch.object(cr, 'chunk_document') as readers, \
                    patch.object(cr, 'run_cli') as writer, patch.object(cr, 'native') as native:
                root, scope = Path(temporary), selected_scope()
                target = root / '.env'
                target.write_text(contents)
                original = target.read_bytes()
                for action in (cr.preflight, cr.embed):
                    with self.assertRaisesRegex(Refused, 'Phase-11'):
                        action(root, scope, 'RAN1')
                self.assertEqual(target.read_bytes(), original)
                self.assertEqual(dict(os.environ), {})
                readers.assert_not_called()
                writer.assert_not_called()
                native.assert_not_called()

    def test_default_target_environment_reaches_native_boundary_each_wg(self):
        from common.operation_targets import child_qdrant_settings
        for wg in cr.WGS:
            for environment in ({}, {'QDRANT_HOST': 'synthetic-unused-service', 'QDRANT_PORT': '16333'}):
                with self.subTest(wg=wg, environment=environment), tempfile.TemporaryDirectory() as temporary, \
                        patch.dict(os.environ, environment, clear=True), \
                        patch.object(cr, 'chunk_document', return_value={'chunks': []}) as readers, \
                        patch.object(cr, 'run_cli', side_effect=RuntimeError('synthetic native write boundary')) as writer, \
                        patch.object(cr, 'native') as native:
                    root, scope = Path(temporary), selected_scope(wg)
                    (root / '.env').write_text('NEO4J_PASSWORD=synthetic\n')
                    self.assertEqual(cr.preflight(root, scope, wg)['profile'], cr.PROFILE)
                    self.assertEqual(child_qdrant_settings(wg, wg.lower() + '_cr_chunks'),
                                     ('localhost', 6333, wg.lower() + '_cr_chunks'))
                    with self.assertRaisesRegex(RuntimeError, 'synthetic native write boundary'):
                        cr.embed(root, scope, wg)
                    readers.assert_called_once_with(root, scope, wg)
                    writer.assert_called_once_with(root,
                        Path(f'scripts/tsg/RAN/formal/{wg}/phase-8/qdrant/01_load_qdrant.py'), '--resume')
                    native.assert_not_called()

    def test_update_target_refusal_cannot_publish_a_success_receipt(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {'SPECTRA_UPDATE_WG': 'RAN1'}, clear=True):
            root, scope = Path(temporary), selected_scope()
            state_path = root / 'logs/common/bootstrap/state.json'
            state_path.parent.mkdir(parents=True)
            state_path.write_text(json.dumps({'context': {'scope': scope},
                'steps': {'bounded.cr.embed@RAN1': {'status': 'running'}}}))
            state_path.with_name('scope.json').write_text(json.dumps(scope))
            original_state = state_path.read_bytes()
            with bootstrap_lock(root), patch.object(cr, 'ROOT', root), \
                    patch.object(cr, 'chunk_document') as readers, patch.object(cr, 'run_cli') as writer, \
                    redirect_stderr(io.StringIO()):
                self.assertEqual(cr.main(['--action', 'embed', '--wg', 'RAN1']), 2)
            readers.assert_not_called()
            writer.assert_not_called()
            self.assertEqual(state_path.read_bytes(), original_state)
            self.assertFalse(list(root.rglob('receipts')))

    def test_remote_neo4j_target_stops_all_write_entries_before_readers_and_clients_each_wg(self):
        for wg in cr.WGS:
            for configuration_source, host in (('process', 'synthetic-remote'), ('dotenv', 'synthetic-remote'),
                                               ('process', '127.0.0.2'), ('process', '[::1]')):
                with self.subTest(wg=wg, source=configuration_source, host=host), tempfile.TemporaryDirectory() as temporary, \
                        patch.dict(os.environ, {}, clear=True), ExitStack() as stack:
                    root, scope = Path(temporary), selected_scope(wg)
                    value = f'bolt://{host}:{cr.sg.axis.bolt_port(wg)}'
                    if configuration_source == 'process':
                        os.environ['NEO4J_URI'] = value
                    else:
                        (root / '.env').write_text(f'NEO4J_BOLT={value}\n')
                    (root / 'retained-source-sentinel.txt').write_text('original synthetic source')
                    before = {path.name: path.read_bytes() for path in root.iterdir()}
                    boundaries = [stack.enter_context(patch.object(cr, name)) for name in
                        ('instance_documents', 'parsed_documents', 'projected_documents', 'chunk_document', 'native', 'run_cli')]
                    boundaries.append(stack.enter_context(patch.object(cr.sources, 'provision')))
                    driver = Mock(side_effect=AssertionError('a client must not be opened'))
                    stack.enter_context(patch.dict(sys.modules, {'neo4j': SimpleNamespace(
                        GraphDatabase=SimpleNamespace(driver=driver))}))
                    for action in (cr.preflight, cr.provision, cr.load, cr.embed):
                        with self.assertRaisesRegex(Refused, 'Neo4j'):
                            action(root, scope, wg)
                    for boundary in [*boundaries, driver]:
                        boundary.assert_not_called()
                    self.assertEqual({path.name: path.read_bytes() for path in root.iterdir()}, before)

    def test_local_neo4j_aliases_reach_load_boundary_each_wg(self):
        for wg in cr.WGS:
            for host in ('localhost', '127.0.0.1'):
                with self.subTest(wg=wg, host=host), tempfile.TemporaryDirectory() as temporary, \
                        patch.dict(os.environ, {'NEO4J_URI': f'bolt://{host}:{cr.sg.axis.bolt_port(wg)}'}, clear=True), \
                        patch.object(cr, 'instance_documents', side_effect=RuntimeError('synthetic native input boundary')) as reader, \
                        patch.object(cr, 'native') as native:
                    root, scope = Path(temporary), selected_scope(wg)
                    with self.assertRaisesRegex(RuntimeError, 'synthetic native input boundary'):
                        cr.load(root, scope, wg)
                    reader.assert_called_once_with(root, scope, wg)
                    native.assert_not_called()

    def test_HTTP_source_identity_and_byte_bound_fail_before_publication(self):
        for fault in ('redirect', 'length', 'stream'):
            with self.subTest(fault=fault), self.fixture() as fixture:
                cr.urls(fixture.root, fixture.scope, fixture.wg)
                response = Response(URL, fixture.packed)
                if fault == 'redirect': response.url = URL.replace('233707', '233708')
                if fault == 'length': response.headers['Content-Length'] = str(cr.MAX_SOURCE_BYTES + 1)
                if fault == 'stream': response.headers.pop('Content-Length')
                with patch('requests.get', return_value=response), \
                        patch.object(cr, 'MAX_SOURCE_BYTES', 10 if fault == 'stream' else cr.MAX_SOURCE_BYTES), \
                        self.assertRaises((ValueError, Refused)):
                    cr.download(fixture.root, fixture.scope, fixture.wg)
                self.assertFalse(cr.all_files(fixture.root, fixture.paths['source']))
                self.assertFalse((fixture.paths['work'] / 'source-manifest.json').exists())

    def test_RAN5_published_field_mapping_matches_original_CLI_AST(self):
        original = cr.ROOT / 'scripts/tsg/RAN/formal/RAN5/phase-8/cr-parser/01_parse_cr_chunks.py'
        tree = ast.parse(original.read_text())
        candidates = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                pairs = {value.attr: key.value for key, value in zip(node.keys, node.values)
                         if isinstance(key, ast.Constant) and isinstance(key.value, str) and isinstance(value, ast.Attribute)
                         and isinstance(value.value, ast.Name) and value.value.id == 'c'}
                if pairs.get('chunk_id') == 'chunkId':
                    candidates.append(pairs)
        self.assertEqual(candidates, [cr.WG5_CHUNK_FIELDS])

    def test_real_runner_passes_inherited_FD_and_running_state_is_required(self):
        import run_bootstrap as runner
        import stage_graph
        with tempfile.TemporaryDirectory(prefix='spectra-cr-lock-') as temporary, patch.dict(os.environ, {}, clear=False):
            os.environ.pop(LOCK_ENV, None)
            root, scope = Path(temporary), selected_scope()
            state_path = root / 'logs/common/bootstrap/state.json'
            state_path.parent.mkdir(parents=True)
            state = {'context': {'scope': scope}, 'steps': {'bounded.cr.preflight@RAN1': {'status': 'running'}}}
            state_path.write_text(json.dumps(state))
            state_path.with_name('scope.json').write_text(json.dumps(scope))
            script = root / 'bounded-cli.py'
            script.write_text('import sys; from pathlib import Path\n'
                + f'sys.path.insert(0, {str(cr.HERE)!r})\n'
                + 'import bounded_cr as backend\nbackend.ROOT=Path(sys.argv.pop(1))\nraise SystemExit(backend.main())\n')
            step = stage_graph.Step('bounded.cr.preflight', 'RAN1', 'gate', script,
                                    [str(root), '--wg', 'RAN1', '--action', 'preflight'], None)
            receipt = cr.paths(root, scope, 'RAN1')['work'] / 'receipts/preflight.json'
            direct = subprocess.run(runner.command(step), capture_output=True, text=True, timeout=15)
            self.assertEqual(direct.returncode, 2, direct.stdout + direct.stderr)
            self.assertFalse(receipt.exists())
            with bootstrap_lock(root) as fd, patch.object(runner, 'PROJECT_ROOT', root), \
                    patch.object(runner, 'STEP_LOG_DIR', root / 'logs/common/bootstrap/steps'), \
                    patch.object(runner, 'child_env', side_effect=lambda: dict(os.environ)), \
                    patch.object(runner, 'resource_monitor', return_value=None), redirect_stdout(io.StringIO()):
                self.assertEqual(runner.run_step(step)[0], 0)
                self.assertEqual(json.loads(receipt.read_text())['kind'], 'CR')
                state['steps']['bounded.cr.preflight@RAN1']['status'] = 'done'
                state_path.write_text(json.dumps(state))
                old_receipt = receipt.read_bytes()
                self.assertEqual(runner.run_step(step)[0], 2)
                self.assertEqual(receipt.read_bytes(), old_receipt)

    def test_direct_CLI_cannot_run_without_runner_lock_or_receipt(self):
        with tempfile.TemporaryDirectory(prefix='spectra-cr-cli-') as temporary:
            root = Path(temporary)
            with patch.object(cr, 'ROOT', root), redirect_stderr(io.StringIO()):
                self.assertEqual(cr.main(['--action', 'preflight', '--wg', 'RAN1']), 2)
            self.assertFalse((root / 'logs/common/bootstrap/state.json').exists())
            self.assertFalse(list(root.rglob('receipts')))


if __name__ == '__main__':
    unittest.main()
