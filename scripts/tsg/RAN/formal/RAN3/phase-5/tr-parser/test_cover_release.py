#!/usr/bin/env python3
"""TR cover metadata takes precedence over an older filename release."""
import ast
import logging
from pathlib import Path
import unittest

SOURCE = Path(__file__).with_name('01_parse_tr_docs.py')


class CoverRelease(unittest.TestCase):
    def test_cover_version_and_release_override_filename_as_a_pair(self):
        tree = ast.parse(SOURCE.read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == 'parse_single_tr')
        env = dict(Path=Path, logger=logging.getLogger('synthetic.tr'),
            select_main_docx=lambda path: path / '38423-i00.docx',
            extract_tr_number=lambda name: name,
            extract_version_and_release=lambda name: ('18.0.0', 'Rel-18'),
            extract_version_release_from_cover=lambda path: ('19.1.0', 'Rel-19'),
            infer_tr_status=lambda *args: 'Completed',
            extract_heading1_sections=lambda doc: {}, extract_scope=lambda sections: '',
            extract_conclusions=lambda sections: '', extract_title=lambda *args: 'Synthetic',
            extract_rp_numbers=lambda *args, **kwargs: (None, None),
            extract_tr_references=lambda *args: [],
            docx_text=type('Reader', (), {'open_document': staticmethod(lambda path: object())}))
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(SOURCE), 'exec'), env)
        actual = env['parse_single_tr'](Path('38.423'), {'38.423'})
        self.assertEqual((actual['trVersion'], actual['targetRelease']), ('19.1.0', 'Rel-19'))
        env['extract_version_release_from_cover'] = lambda path: (None, None)
        actual = env['parse_single_tr'](Path('38.423'), {'38.423'})
        self.assertEqual((actual['trVersion'], actual['targetRelease']), ('18.0.0', 'Rel-18'))


if __name__ == '__main__':
    unittest.main()
