"""Selected extraction failures propagate while recorded archive damage keeps its policy."""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextlib
import io
import logging
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).parent / "extract/extract_meetings.py"


class ExtractStatus(unittest.TestCase):
    def test_declared_failure_categories_and_empty_selection(self):
        node = next(n for n in ast.parse(SOURCE.read_text()).body if getattr(n, "name", "") == "main")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for status, copy_error, empty, expected in (("bad_zip", False, False, 0),
                    ("download_failed", False, False, 1), ("nested_error", False, False, 1),
                    ("success", True, False, 1), ("success", False, True, 1)):
                class Progress:
                    def __enter__(self): return self
                    def __exit__(self, *args): pass
                    def update(self, count): pass
                log = logging.getLogger("synthetic-extraction")
                log.addHandler(logging.NullHandler())
                log.propagate = False
                env = dict(setup_logging=lambda: None, argparse=argparse, logging=log,
                    SOURCE_DIR=root, EXTRACT_DIR=root, WORKSPACE_ROOT=root,
                    zips_under=lambda pattern: [] if empty else [root / "synthetic.zip"],
                    report_files=lambda target: [root / "synthetic.docx"] if copy_error else [],
                    ThreadPoolExecutor=ThreadPoolExecutor, as_completed=as_completed,
                    tqdm=lambda **kw: Progress(),
                    extract_zip_recursive=lambda path: (status, path.name, 0),
                    failure_kind=lambda path: "zip", write_failures=lambda rows: None,
                    copy_report_file=lambda path: "error")
                exec(compile(ast.Module([node], []), str(SOURCE), "exec"), env)
                with self.subTest(status=status, copy_error=copy_error, empty=empty), \
                     patch.object(sys, "argv", ["extract", "--workers", "1"]), \
                     contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(env["main"](), expected)


if __name__ == "__main__":
    unittest.main()
