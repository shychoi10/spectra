#!/usr/bin/env python3
"""Check source preservation and concurrent-write guards in RDF context refresh.

Spec: docs/common/process/internal_ontology_guide.md
Ontology: ontology/schema/tdoc-ontology.ttl
Cycle: old RDF bindings → context refresh → guarded atomic replacement.
배경: refresh must preserve source fields and refuse a changed preimage.
사용: python3 -B -m unittest discover -s scripts/common/ontology -p test_canonicalize_formal_instances.py
LLM 호출 / DB 연결: 없음. Tests use temporary files and the local schema.
"""
from pathlib import Path
import gzip
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canonicalize_formal_instances as canonicalizer
from canonicalize_formal_instances import replace_checked, sha256, transform


class ContextRefreshTests(unittest.TestCase):
    def test_context_refresh_preserves_original_source_fields_and_identifiers(self):
        document = {'@context': {'tdoc': 'http://example.org/old/'}, '@graph': [
            {'@id': 'tdoc:R1-123', '@type': 'Summary', 'meeting': 'RAN1 #100',
             'agenda': '6.2', 'text': 'Literal\nsource text', 'unknownSourceField': 17}]}
        refreshed = transform(document, 'RAN1', 'phase-2', contexts_only=True)
        self.assertEqual(refreshed['@graph'], document['@graph'])
        self.assertEqual(refreshed['@context']['meeting']['@id'],
                         'https://w3id.org/spectra#presentedAt')
        self.assertEqual(document['@context'], {'tdoc': 'http://example.org/old/'})

    def test_changed_preimage_is_preserved_and_replacement_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'instances.jsonld'
            path.write_bytes(b'concurrent source update')
            with self.assertRaisesRegex(ValueError, 'Concurrent instance change'):
                replace_checked(path, sha256(b'reviewed source'), b'updated context')
            self.assertEqual(path.read_bytes(), b'concurrent source update')

    def test_atomic_replacement_reads_back_exact_utf8_and_preserves_mode(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'instances.jsonld'
            path.write_bytes(b'original')
            path.chmod(0o640)
            replacement = '{"text": "원문", "@graph": []}\n'.encode()
            replace_checked(path, sha256(b'original'), replacement)
            self.assertEqual(path.read_bytes(), replacement)
            self.assertEqual(path.stat().st_mode & 0o777, 0o640)
            self.assertEqual(list(Path(folder).iterdir()), [path])

    def test_final_generation_detects_interleaving_and_rollback_preserves_new_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            records, applied, paths = [], [], []
            for name in ('one.jsonld', 'two.jsonld'):
                path = root / name
                path.write_bytes(b'applied')
                (root / (name + '.gz')).write_bytes(gzip.compress(b'original'))
                records.append({'file': name, 'beforeSha256': sha256(b'original'),
                                'afterSha256': sha256(b'applied')})
                applied.append({'path': name, 'preimage': name + '.gz', **records[-1]})
                paths.append(path)
            paths[0].write_bytes(b'new source from another writer')
            with patch.object(canonicalizer, 'ROOT', root), patch.object(canonicalizer, 'BASE', root):
                with self.assertRaisesRegex(ValueError, 'Final instance generation changed'):
                    canonicalizer.verify_generation(records, paths, write=True, whole_directory=True)
                self.assertEqual(canonicalizer.rollback_applied(applied), ['one.jsonld'])
            self.assertEqual(paths[0].read_bytes(), b'new source from another writer')
            self.assertEqual(paths[1].read_bytes(), b'original')

    def test_new_file_cannot_silently_escape_full_generation_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'new.jsonld').write_bytes(b'new population')
            with patch.object(canonicalizer, 'BASE', root):
                with self.assertRaisesRegex(ValueError, 'population changed'):
                    canonicalizer.verify_generation([], [], write=False, whole_directory=True)


if __name__ == '__main__':
    unittest.main()
