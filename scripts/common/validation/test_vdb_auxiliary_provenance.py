"""Actual source-edition and declared-FK boundaries of the auxiliary audit."""
import unittest
import copy
import hashlib
import tempfile
import zipfile
from pathlib import Path
from collections import Counter
from types import SimpleNamespace
from unittest.mock import Mock, patch
import vdb_auxiliary_provenance as audit
from vdb_auxiliary_provenance import join_point, reconcile_references, source_text_with_headings

class AuxiliaryJoins(unittest.TestCase):
    @staticmethod
    def document(body):
        import io
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('word/document.xml',
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>3GPP TS 38.331 V19.0.0</w:t></w:r></w:p>'
                f'<w:p><w:r><w:t>{body}</w:t></w:r></w:p></w:body></w:document>')
        return stream.getvalue()

    def test_source_reconstruction_rejects_replacement_between_cover_and_body(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.docx'
            source.write_bytes(self.document('Original body'))
            release = audit.source_release
            def replace_after_cover(*args, **kwargs):
                result = release(*args, **kwargs)
                source.write_bytes(self.document('Different body'))
                return result
            with patch.object(audit, 'ROOT', root), \
                    patch.object(audit.desc, 'find_docx_parts', return_value=[source]), \
                    patch.object(audit.desc, 'spec_dir', return_value=root), \
                    patch.object(audit, 'source_release', side_effect=replace_after_cover):
                with self.assertRaisesRegex(ValueError, 'source changed'):
                    audit.source_units('RAN2', '38.331', 'description')

    def test_asn1_definition_and_provenance_use_the_supplied_source_bytes(self):
        import common.embedding_registry as registry
        original = self.document('Example ::= INTEGER (0..3)')
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source.docx'
            source.write_bytes(self.document('Different ::= BOOLEAN'))
            with patch.object(registry, 'require_local', return_value=SimpleNamespace(max_tokens=8)), \
                    patch.object(registry, 'load_local_tokenizer', return_value=lambda *a, **kw: {'input_ids': [1, 2, 3]}), \
                    patch.object(audit.asn, 'count_tokens', return_value=10):
                chunks = audit.asn.extract_asn1_from_docx([source], '38.331',
                                                       source_snapshots={source: original})
            self.assertEqual(len(chunks), 1)
            self.assertEqual(chunks[0]['asn1']['ieName'], 'Example')
            self.assertEqual(chunks[0]['sourceDefinition']['sha256'], hashlib.sha256(original).hexdigest())

    def test_asn1_source_units_use_the_declared_collection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.docx'
            source.write_bytes(self.document('Example ::= INTEGER (0..3)'))
            with patch.object(audit, 'ROOT', root), \
                    patch.object(audit.desc, 'find_docx_parts', return_value=[source]), \
                    patch.object(audit.desc, 'spec_dir', return_value=root), \
                    patch.object(audit.asn, 'extract_asn1_from_docx', return_value=[]) as extract:
                chunks, origins, metadata = audit.source_units('RAN2', '38.331', 'asn1')
            self.assertEqual((chunks, origins), ([], {}))
            self.assertEqual(metadata['release'], 'Rel-19')
            self.assertEqual(extract.call_args.kwargs['collection_name'],
                             audit.axis.qdrant_collection('RAN2', 'ts_asn1_chunks'))
            self.assertEqual(extract.call_args.kwargs['source_snapshots'],
                             {source: source.read_bytes()})

    def test_repeated_scroll_offset_stops_before_another_request(self):
        client = Mock()
        client.count.return_value = SimpleNamespace(count=0)
        client.scroll.side_effect = [([], 7), ([], 7), RuntimeError('unbounded scroll')]
        with self.assertRaisesRegex(ValueError, 'repeated scroll offset'):
            audit.scroll(client, 'synthetic')
        self.assertEqual(client.scroll.call_count, 2)

    def test_empty_collection_selection_has_a_failure_receipt_and_closes_client(self):
        client = Mock()
        client.get_collections.return_value = SimpleNamespace(collections=[])
        with tempfile.TemporaryDirectory() as directory, patch.object(audit, 'get_qdrant', return_value=client):
            output = Path(directory) / 'audit.json'
            self.assertEqual(audit.main(['--out', str(output)]), 1)
            report = __import__('json').loads(output.read_text())
            self.assertTrue(report['errors'])
            client.close.assert_called_once()

    def test_failed_save_preserves_previous_receipt_and_removes_temporary_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'receipt.json'
            path.write_bytes(b'previous complete receipt')
            with patch('os.replace', side_effect=OSError('fixture publish failed')):
                with self.assertRaises(OSError):
                    audit.save(path, {'new': 'receipt'})
            self.assertEqual(path.read_bytes(), b'previous complete receipt')
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_reference_reconciliation_detects_changes_to_unrelated_payload(self):
        class Point:
            def __init__(self):
                self.payload = {'text': 'immutable source', 'chunkId': 'preserve-id'}
                self.vector = [1.0, 0.0]
            def model_dump(self, **kwargs):
                return copy.deepcopy({'id': 7, 'payload': self.payload, 'vector': self.vector})
        point = Point()
        client = Mock()
        client.retrieve.side_effect = lambda *a, **kw: [copy.deepcopy(point)]
        def mutate(*args, payload, **kwargs):
            point.payload.update(payload)
            point.payload['chunkId'] = 'unexpected-change'
        client.set_payload.side_effect = mutate
        fresh = dict(text='immutable source', sectionTitle='Reference', asn1={'ieKind': 'SOURCE_REFERENCE'},
                     sourceUnitKind='reference_excerpt', sourceHeader='Header', referenceTargetSpec='38.331')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'journal.json'
            with self.assertRaisesRegex(ValueError, 'readback|preimage'):
                reconcile_references(client, [('synthetic', 7, fresh)], path)
            self.assertFalse(__import__('json').loads(path.read_text())['writes'][0]['applied'])

    def test_description_math_locator_uses_the_actual_producer_projection(self):
        xml = '''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"><w:body>
            <w:p><w:pPr><w:pStyle w:val="Heading3"/></w:pPr><w:r><w:t>6.3.2 Fields</w:t></w:r></w:p>
            <w:p><w:r><w:t>Before </w:t></w:r><m:oMath><m:r><m:t>N</m:t></m:r></m:oMath><w:r><w:t> after.</w:t></w:r></w:p>
            <w:p><w:pPr><w:pStyle w:val="Heading3"/></w:pPr><w:r><w:t>6.3.3 Next</w:t></w:r></w:p>
            </w:body></w:document>'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'source.docx'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('word/document.xml', xml)
            before = path.read_bytes()
            text, headings = source_text_with_headings(path, 'description')
            legacy, _ = source_text_with_headings(path, 'asn1')
            import vdb_auxiliary_provenance as audit
            producer = audit.desc.extract_docx_text(path)
            self.assertEqual(text, producer)
            self.assertIn('N', text)
            self.assertNotEqual(text, legacy)
            self.assertEqual(text[headings[1][0]:], '6.3.3 Next')
            self.assertEqual(headings[0], (0, '6.3.2'))
            self.assertEqual(path.read_bytes(), before)

    def test_synthetic_namespace_is_not_a_section_fk(self):
        payload = {'chunkId':'38.331-asn1-X-001','sectionId':'38.331-asn1-X','specNumber':'38.331','asn1':{'ieName':'X'}}
        entity = {'properties':{'asn1ChunkId':payload['chunkId']},'sections':['38.331-Rel-19-6.3.2']}
        result = join_point(payload,'asn1',{('38.331','X'):[entity]},{'38.331-Rel-19-6.3.2'},Counter({'38.331':1}),'Rel-19',{'sourceSectionNumber':'6.3.2'})
        self.assertEqual(result['errors'],[])

    def test_wrong_actual_source_release_is_detected(self):
        payload = {'chunkId':'x','specNumber':'38.331','asn1':{'ieName':'X'}}
        entity = {'properties':{'asn1ChunkId':'x'},'sections':['38.331-Rel-19-6.3.2']}
        result = join_point(payload,'asn1',{('38.331','X'):[entity]},{'38.331-Rel-19-6.3.2'},Counter({'38.331':1}),'Rel-18',{'sourceSectionNumber':'6.3.2'})
        self.assertIn('actual_source_section_absent',result['errors'])
        self.assertIn('rrc_source_section_edition_mismatch',result['errors'])

    def test_optional_catalog_rows_are_not_required_kg_entities(self):
        payload = {'chunkId':'cap-x','specNumber':'38.306','capability':{'feature':'NotSelected'}}
        result = join_point(payload,'capability',{}, {'38.306-Rel-19-4.2'},Counter({'38.306':1}),'Rel-19',{'sourceSectionNumber':'4.2'})
        self.assertEqual(result['entityExactMatchCount'],0)
        self.assertEqual(result['errors'],[])

    def test_declared_rrc_chunk_fk_is_required(self):
        payload = {'chunkId':'actual','specNumber':'38.331','asn1':{'ieName':'X'}}
        entity = {'properties':{'asn1ChunkId':'stale'},'sections':['38.331-Rel-19-6.3.2']}
        result = join_point(payload,'asn1',{('38.331','X'):[entity]},{'38.331-Rel-19-6.3.2'},Counter({'38.331':1}),'Rel-19',{'sourceSectionNumber':'6.3.2'})
        self.assertIn('declared_asn1_chunk_fk_mismatch',result['errors'])

    def test_reference_reconciliation_has_durable_full_preimage_and_preserves_vector(self):
        class Point:
            id = 7
            def __init__(self):
                self.payload = {'text':'immutable source','sectionTitle':'old','asn1':{'ieKind':'FIELD_DESCRIPTIONS'}}
                self.vector = [0.25, -0.5]
            def model_dump(self, **kwargs):
                return copy.deepcopy({'id':self.id,'payload':self.payload,'vector':self.vector})
        point = Point()
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory)/'journal.json'
            class Client:
                def retrieve(self,*args,**kwargs): return [copy.deepcopy(point)]
                def set_payload(self,*args,payload,**kwargs):
                    self.saved = __import__('json').loads(journal.read_text())
                    point.payload.update(payload)
            client = Client()
            fresh = {'text':'immutable source','sectionTitle':'Reference to X in TS 38.331','asn1':{'ieKind':'SOURCE_REFERENCE'},'sourceUnitKind':'reference_excerpt','sourceHeader':'see X in TS 38.331','referenceTargetSpec':'38.331'}
            reconcile_references(client,[('synthetic',7,fresh)],journal)
            self.assertEqual(client.saved['writes'][0]['before']['vector'],[0.25,-0.5])
            self.assertFalse(client.saved['writes'][0]['applied'])
            self.assertEqual(point.payload['text'],'immutable source')
            self.assertEqual(point.vector,[0.25,-0.5])
            with self.assertRaisesRegex(ValueError,'immutable preimage'):
                reconcile_references(client,[],journal)

if __name__ == '__main__': unittest.main()
