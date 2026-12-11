"""An existing meeting with empty Docs is an empty document surface."""
import contextlib
import logging
from pathlib import Path
import sys
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import prescan_corpus_shape as prescan


class EmptySurfaceTests(unittest.TestCase):
    def test_unreadable_subdirectory_is_not_an_empty_scan(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            with patch.object(prescan.os, 'scandir', side_effect=PermissionError('fixture')):
                with self.assertRaises(PermissionError):
                    prescan._files_below(root)
            with patch.object(prescan, '_corpus', return_value=root), \
                    patch.object(prescan.os, 'scandir', side_effect=PermissionError('fixture')):
                with self.assertRaises(PermissionError):
                    prescan.scan_document_trees('RAN1')

    def test_recursive_inventory_keeps_files_and_names_unfollowed_symlinks(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'child').mkdir()
            item = root / 'child' / 'fixture.txt'
            item.write_text('fixture')
            (root / 'linked').symlink_to(root / 'child', target_is_directory=True)
            with patch.object(prescan, 'PROJECT_ROOT', root):
                files, skipped = prescan._files_below(root)
            self.assertEqual(files, [item])
            self.assertEqual(skipped, ['linked'])

    def test_failed_load_restores_module_cache_and_logging(self):
        name = '_prescan_failure_fixture'
        ref_name = '_ref_parse_ts_docx_FIXTURE'
        old_handler, old_basic = logging.FileHandler, logging.basicConfig
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'fixture.py'
            for loader in ('muted', 'reference'):
                module_name = name if loader == 'muted' else ref_name
                for error in (ValueError, KeyboardInterrupt):
                    path.write_text(f"partial = True\nraise {error.__name__}('fixture')\n")
                    for existed in (False, True):
                        with self.subTest(loader=loader, error=error, existed=existed), \
                                patch.dict(sys.modules), \
                                patch.object(prescan, '_ts_parser_path', return_value=path):
                            previous = SimpleNamespace(previous=True)
                            if existed:
                                sys.modules[module_name] = previous
                            else:
                                sys.modules.pop(module_name, None)
                            prescan._reference_parser.cache_clear()
                            with self.assertRaises(error):
                                if loader == 'muted':
                                    prescan._load_muted(path, module_name)
                                else:
                                    prescan._reference_parser('FIXTURE')
                            if existed:
                                self.assertIs(sys.modules[module_name], previous)
                            else:
                                self.assertNotIn(module_name, sys.modules)
                            self.assertIs(logging.FileHandler, old_handler)
                            self.assertIs(logging.basicConfig, old_basic)
        prescan._reference_parser.cache_clear()

    def test_module_is_registered_for_dataclasses_and_logging_is_muted(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'fixture.py'
            path.write_text("from __future__ import annotations\n"
                            "from dataclasses import dataclass\n"
                            "import logging\n"
                            f"logging.basicConfig(handlers=[logging.FileHandler({str(Path(work) / 'unused')!r})])\n"
                            "@dataclass\nclass Item:\n    value: int = 3\n")
            old_handler, old_basic = logging.FileHandler, logging.basicConfig
            with patch.dict(sys.modules):
                module = prescan._load_muted(path, '_prescan_success_fixture')
                self.assertIs(sys.modules[module.__name__], module)
                self.assertEqual(module.Item().value, 3)
            self.assertIs(logging.FileHandler, old_handler)
            self.assertIs(logging.basicConfig, old_basic)
            self.assertEqual(list(Path(work).iterdir()), [path])

    def test_document_shape_follows_package_main_relationship(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            meeting = root / 'TSGR1_1'
            docs = meeting / 'Docs'
            pack = docs / 'R1-123456'
            pack.mkdir(parents=True)
            document = pack / 'fixture.docx'
            with zipfile.ZipFile(document, 'w') as archive:
                archive.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Type="http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument" '
                    'Target="/word/body%20part.xml" Id="main"/></Relationships>')
                archive.writestr('word/body part.xml', '<fixture/>')
            consumer = SimpleNamespace(find_docx_file=lambda path: document)
            rules = {'available': True, 'docs_child': {'value': 'Docs'}}
            with patch.object(prescan, '_corpus', return_value=root), \
                    patch.object(prescan, '_tdoc_meetings', return_value=[meeting]), \
                    patch.object(prescan, '_tdoc_rules_or_absent', return_value=(rules, None)), \
                    patch.object(prescan, '_tdoc_consumer', return_value=(consumer, 'fixture')):
                result = prescan.scan_tdoc_document_shape('RAN1', 'RAN1')
            self.assertEqual(result['ooxml_body_cell'], {'있음': 1, '없음': 0})

    def test_empty_docs_marks_both_document_and_pack_surfaces(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            meeting = root/'TSGR1_1'
            docs = meeting/'Docs'
            docs.mkdir(parents=True)
            rules = {k: {'value': v} for k,v in dict(docs_child='Docs',
                      document_suffixes=['.docx'], dropped_name_prefixes=[]).items()}
            rules['available'] = True
            consumer = SimpleNamespace(find_docx_file=lambda p: None,
                        get_all_meeting_folders=lambda p,w: [meeting])
            with contextlib.ExitStack() as stack:
                for key,value in [('_corpus',root), ('_tdoc_meetings',[meeting]),
                        ('_tdoc_rules_or_absent',(rules,None)), ('_tdoc_consumer',(consumer,'fixture')),
                        ('_tdoc_docs_cells',([docs],'이름 그대로')), ('_rel','fixture')]:
                    stack.enter_context(patch.object(prescan,key,return_value=value))
                for method in [prescan.scan_tdoc_document_shape, prescan.scan_tdoc_pack_slots]:
                    result = method('RAN1','RAN1')
                    self.assertTrue(result['vacuous'], method.__name__)
                    self.assertTrue(result['absences'], method.__name__)


if __name__ == '__main__':
    unittest.main()
