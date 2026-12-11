#!/usr/bin/env python3
"""Documentation examples preserve their Markdown fence boundaries."""
from pathlib import Path
from contextlib import redirect_stdout
import io
import sys
import tempfile
import unittest
from unittest.mock import patch

import check_broken_refs as refs


class BrokenRefFences(unittest.TestCase):
    def test_actual_main_rejects_unreadable_or_missing_inputs_then_retries(self):
        with tempfile.TemporaryDirectory(prefix="broken-ref-input-") as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            guide = docs / "guide.md"
            guide.write_text("ordinary prose\n", encoding="utf-8")
            original_read = Path.read_text

            def run(target="docs"):
                with patch.object(refs, "PROJECT_ROOT", root), \
                        patch.object(refs, "MEMORY_DIR", root / "absent-memory"), \
                        patch.object(refs, "assert_axis_vocab_populated", return_value=None), \
                        patch.object(sys, "argv", ["check_broken_refs", "--target", target, "--strict"]), \
                        redirect_stdout(io.StringIO()):
                    return refs.main()

            self.assertEqual(run(), 0)
            guide.write_bytes(b"\xff")
            self.assertEqual(run(), 2)
            guide.write_text("ordinary prose\n", encoding="utf-8")
            for failure in (OSError, KeyboardInterrupt):
                def fail_read(path, *args, **kwargs):
                    if path == guide:
                        raise failure("synthetic unreadable source")
                    return original_read(path, *args, **kwargs)
                with self.subTest(failure=failure.__name__), patch.object(Path, "read_text", fail_read):
                    if failure is KeyboardInterrupt:
                        with self.assertRaises(KeyboardInterrupt):
                            run()
                    else:
                        self.assertEqual(run(), 2)
                self.assertEqual(run(), 0)
            def broken_walk(*args, onerror, **kwargs):
                onerror(OSError("synthetic directory walk failure"))
                return iter(())
            with patch.object(refs.os, "walk", broken_walk):
                self.assertEqual(run(), 2)
            self.assertEqual(run(), 0)
            guide.write_text("`docs/not-present.md`\n", encoding="utf-8")
            with patch.object(refs, "discovered_mirror_root", return_value=None):
                self.assertEqual(run(), 1)
            guide.unlink()
            docs.rmdir()
            self.assertEqual(run(), 2)
            self.assertEqual(run("memory"), 2)
            docs.mkdir()
            self.assertEqual(run(), 0)

    def scan(self, markdown):
        with tempfile.TemporaryDirectory(prefix="broken-ref-fences-") as tmp:
            root = Path(tmp)
            docs = root / "docs"
            docs.mkdir()
            (docs / "guide.md").write_text(markdown, encoding="utf-8")
            with patch.object(refs, "discovered_mirror_root", return_value=None):
                return [(line, ref) for _, line, ref, _ in refs.scan_dir(docs, root)]

    def test_long_backtick_fence_preserves_inner_short_fence(self):
        markdown = ("````markdown\n```bash\n`docs/inside.md`\n```\n"
                    "`docs/still-inside.md`\n````\n`docs/visible.md`\n")
        self.assertEqual(self.scan(markdown), [(7, "docs/visible.md")])

    def test_tilde_fence_requires_matching_width_and_empty_closing_tail(self):
        markdown = ("~~~~text\n`docs/inside.md`\n~~~\n`docs/short.md`\n"
                    "~~~~ not a close\n`docs/tail.md`\n~~~~\n`docs/visible.md`\n")
        self.assertEqual(self.scan(markdown), [(8, "docs/visible.md")])

    def test_backtick_fence_ignores_tilde_marker(self):
        markdown = "```text\n~~~\n`docs/inside.md`\n```\n`docs/visible.md`\n"
        self.assertEqual(self.scan(markdown), [(5, "docs/visible.md")])


if __name__ == "__main__":
    unittest.main()
