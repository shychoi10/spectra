#!/usr/bin/env python3
"""Git path enumeration preserves Unicode, whitespace and embedded newlines."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import check_axis_grammar as grammar
import check_common_hub_consumers as consumers


def git_listing(names):
    """Model Git's default quoted display and its lossless NUL protocol."""
    def run(command, **kwargs):
        if "-z" in command:
            output = "\0".join(names) + "\0"
        else:
            output = "\n".join(json.dumps(name) for name in names) + "\n"
        return subprocess.CompletedProcess(command, 0, stdout=output)
    return run


class GitPathProtocol(unittest.TestCase):
    def test_source_files_keep_whole_unicode_and_newline_paths(self):
        names = ["docs/설치 안내.md", "docs/line\nbreak.md", "docs/missing.md"]
        with tempfile.TemporaryDirectory(prefix="git-path-protocol-") as tmp:
            root = Path(tmp)
            for name in names[:2]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("guide", encoding="utf-8")
            with patch.object(grammar, "SCAN_ROOT", root), \
                    patch.object(grammar, "_NESTED", []), \
                    patch.object(grammar.subprocess, "run", side_effect=git_listing(names)):
                present, absent = grammar.source_files()
            self.assertEqual([name for name, _ in present], names[:2])
            self.assertEqual(absent, names[2:])

    def test_nested_project_roots_keep_whole_paths(self):
        names = ["연결 도구/pyproject.toml", "line\nbreak/pyproject.toml",
                 "pyproject.toml", "other/config.toml"]
        with patch.object(grammar.subprocess, "run", side_effect=git_listing(names)):
            self.assertEqual(grammar.nested_project_roots(),
                             ["line\nbreak/", "연결 도구/"])

    def test_ignored_directories_preserve_unicode_and_newlines(self):
        names = ["작업 캐시/", "line\nbreak/", "single-file.py"]
        with patch.object(consumers.subprocess, "run", side_effect=git_listing(names)):
            directories, note = consumers.ignored_dirs(Path("synthetic-root"))
        self.assertEqual(directories, {"작업 캐시", "line\nbreak"})
        self.assertEqual(note, "")


if __name__ == "__main__":
    unittest.main()
