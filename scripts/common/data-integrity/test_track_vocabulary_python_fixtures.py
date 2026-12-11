#!/usr/bin/env python3
"""test_track_vocabulary_python_fixtures.py — 검사기 fixture와 순수 최적화 경계 회귀를 확인한다.

Spec: CLAUDE.md §3.1 · docs/common/standards/versioning_standard.md
Ontology: 해당 없음 (오프라인 회귀 검사).
Cycle: 검토·정리 도구의 경계 회귀 유지.
배경: 검증된 fixture 투영과 패치·예외·캐시 경계를 함께 유지한다.
사용: python3 scripts/common/data-integrity/test_track_vocabulary_python_fixtures.py
LLM 호출: 0건 (임시 fixture와 로컬 검사).
"""
import ast
import importlib.util
import json
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import check_track_vocabulary_leak as vocabulary


class PythonFixtureBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(vocabulary._repository_parser_fixture_selftests())
        cls.relative, _, cls.fixture = cls.cases[0]

    def test_verified_writer_and_active_use_mutations(self):
        for relative, expected_rule, source in self.cases:
            with self.subTest(expected_rule=expected_rule, source=source[-150:]):
                findings = vocabulary.scan_lines(relative, source.splitlines())
                if expected_rule is None:
                    self.assertEqual(findings, [])
                else:
                    self.assertIn(expected_rule, [row[1] for row in findings])

    def test_scan_file_uses_patched_root_and_preserves_findings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "scripts" / "fixture.py"
            path.parent.mkdir()
            with patch.object(vocabulary, "PROJECT_ROOT", root):
                for _, _, source in self.cases[:3]:
                    path.write_text(source, encoding="utf-8")
                    findings = vocabulary.scan_file(path)
                    self.assertEqual(
                        findings,
                        vocabulary.scan_lines("scripts/fixture.py", source.split("\n")))
                    for line, _, text in findings:
                        self.assertEqual(text, source.split("\n")[line - 1].strip())

    def test_original_path_and_binding_hooks_still_control_the_projection(self):
        for hook in ("_git_observed_path", "_python_fixture_bindings_intact"):
            with self.subTest(hook=hook):
                self.assertEqual(vocabulary.scan_lines(self.relative, self.fixture.splitlines()), [])
                with patch.object(vocabulary, hook, return_value=False) as replacement:
                    findings = vocabulary.scan_lines(self.relative, self.fixture.splitlines())
                self.assertIn("V-02", [row[1] for row in findings])
                replacement.assert_called()

    def test_original_proof_hook_errors_are_propagated(self):
        for hook in ("_rejected_snapshot_arguments", "_rejected_scan_arguments",
                     "_repository_parser_fixture_arguments", "_python_fixture_bindings_intact"):
            with self.subTest(hook=hook):
                with patch.object(vocabulary, hook, side_effect=RuntimeError("proof unavailable")):
                    with self.assertRaisesRegex(RuntimeError, "proof unavailable"):
                        vocabulary.scan_lines(self.relative, self.fixture.splitlines())

    def test_original_stdlib_bindings_are_forwarded(self):
        parse = Mock(wraps=ast.parse)
        ast_proxy = SimpleNamespace(**dict(vars(ast), parse=parse))
        with patch.object(vocabulary, "ast", ast_proxy):
            self.assertEqual(vocabulary.scan_lines(self.relative, self.fixture.splitlines()), [])
        parse.assert_called()
        match = Mock(return_value=None)
        re_proxy = SimpleNamespace(**dict(vars(re), fullmatch=match))
        with patch.object(vocabulary, "re", re_proxy):
            findings = vocabulary.scan_lines(self.relative, self.fixture.splitlines())
        self.assertIn("V-02", [row[1] for row in findings])
        match.assert_called()

    def test_unparsed_source_remains_visible_and_keeps_input_identity(self):
        for source in ("invalid [", "\x00", "value = '한글'", ""):
            with self.subTest(source=source):
                lines = source.splitlines()
                self.assertIs(vocabulary._python_fixture_view(lines), lines)

    def test_file_location_import_keeps_sys_path_unchanged(self):
        sibling_directory = Path(vocabulary.__file__).resolve().parent
        without_sibling = [value for value in sys.path if Path(value).resolve() != sibling_directory]
        with patch.object(sys, "path", without_sibling):
            before = list(sys.path)
            spec = importlib.util.spec_from_file_location("fixture_checker_import", vocabulary.__file__)
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            self.assertEqual(sys.path, before)
            self.assertEqual(loaded.scan_lines(self.relative, self.fixture.splitlines()), [])

    def test_symlink_file_location_import_uses_the_source_sibling(self):
        with tempfile.TemporaryDirectory() as directory:
            link = Path(directory) / "checker.py"
            link.symlink_to(vocabulary.__file__)
            spec = importlib.util.spec_from_file_location("linked_fixture_checker", link)
            loaded = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(loaded)
            self.assertEqual(loaded.scan_lines(self.relative, self.fixture.splitlines()), [])


    def _legacy_writer(self, body=None, setup_tail=""):
        path = vocabulary.pub_paths(self.fixture)[0]
        source = (
            "from pathlib import Path\nimport tempfile\nimport unittest\n"
            "class Example(unittest.TestCase):\n"
            "    def setUp(self):\n"
            "        self.tmp = tempfile.TemporaryDirectory()\n"
            "        self.root = Path(self.tmp.name)\n"
            + setup_tail
            + "    def put(self, path, value):\n"
            "        p = self.root / path\n"
            "        p.parent.mkdir(parents=True, exist_ok=True)\n"
            "        p.write_text(value)\n"
            "        return p\n"
            "    def test_fixture(self):\n"
            + (body if body is not None else f"        self.put({path!r}, 'fixture')\n"))
        return source, path

    def test_pattern_captures_invalidate_protected_fixture_bindings(self):
        for statement in (
            "match None:\n            case Path:\n                pass",
            "match []:\n            case [*Path]:\n                pass",
            "match {}:\n            case {**Path}:\n                pass",
            "match None:\n            case object(Path):\n                pass",
            "match None:\n            case (1 as Path) | (2 as Path):\n                pass",
            "match (Path := None):\n            case _:\n                pass",
            "match None:\n            case _ if (Path := None):\n                pass",
        ):
            source, _ = self._legacy_writer(setup_tail="        " + statement + "\n")
            with self.subTest(statement=statement):
                self.assertFalse(vocabulary._python_fixture_bindings_intact(ast.parse(source)))
                self.assertIn("V-02", [row[1] for row in vocabulary.scan_lines(self.relative, source.splitlines())])
        for name in ("self", "json", "str"):
            source, _ = self._legacy_writer(
                body=f"        match None:\n            case {name}:\n                pass\n"
                     f"        self.put({vocabulary.pub_paths(self.fixture)[0]!r}, 'fixture')\n")
            with self.subTest(name=name):
                self.assertFalse(vocabulary._python_fixture_bindings_intact(ast.parse(source)))
        source, _ = self._legacy_writer(
            setup_tail="        match None:\n            case Path:\n                pass\n")
        namespace = {}
        exec(compile(source, "<temporary-fixture>", "exec"), namespace)
        instance = namespace["Example"]()
        try:
            with self.assertRaises(UnboundLocalError):
                instance.setUp()
        finally:
            instance.tmp.cleanup()

    def test_pattern_captures_invalidate_local_fixture_aliases(self):
        path = vocabulary.pub_paths(self.fixture)[0]
        for pattern, subject in (("value", "None"), ("[*value]", "[]"), ("{**value}", "{}")):
            body = (f"        value = {path!r}\n"
                    f"        match {subject}:\n            case {pattern}:\n                pass\n"
                    "        self.put('scripts/example.py', value)\n")
            source, _ = self._legacy_writer(body=body)
            with self.subTest(pattern=pattern):
                self.assertIn("V-02", [row[1] for row in vocabulary.scan_lines(self.relative, source.splitlines())])
        source, _ = self._legacy_writer(
            body=f"        path = self.root / {path!r}\n"
                 "        match None:\n            case path:\n                pass\n"
                 "        path.write_text('fixture')\n")
        self.assertIn("V-02", [row[1] for row in vocabulary.scan_lines(self.relative, source.splitlines())])
        repository = self.fixture.replace(
            "        path = self.write(producer,",
            "        match None:\n            case producer:\n                pass\n"
            "        path = self.write(producer,")
        self.assertNotEqual(repository, self.fixture)
        self.assertIn("V-02", [row[1] for row in vocabulary.scan_lines(self.relative, repository.splitlines())])

    def test_unrelated_and_nested_local_captures_keep_verified_fixture_roles(self):
        source, _ = self._legacy_writer(
            setup_tail="        match None:\n            case unrelated:\n                pass\n")
        self.assertEqual(vocabulary.scan_lines(self.relative, source.splitlines()), [])
        path = vocabulary.pub_paths(self.fixture)[0]
        for definition in (
            "        def nested():\n            match None:\n                case value:\n                    pass\n",
            "        class Nested:\n            match None:\n                case value:\n                    pass\n",
        ):
            source, _ = self._legacy_writer(
                body=f"        value = {path!r}\n" + definition
                     + "        self.put('scripts/example.py', value)\n")
            with self.subTest(definition=definition):
                self.assertEqual(vocabulary.scan_lines(self.relative, source.splitlines()), [])
        repository = self.fixture.replace(
            "        path = self.write(producer,",
            "        match None:\n            case unrelated:\n                pass\n"
            "        path = self.write(producer,")
        self.assertEqual(vocabulary.scan_lines(self.relative, repository.splitlines()), [])



class PureScannerFastPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = list(vocabulary._repository_parser_fixture_selftests())
        cls.path = next(path for _, _, source in cases
                        for path in vocabulary.pub_paths(source)
                        if path.endswith(".md") and not path.endswith("/README.md"))
        cls.locator = next(json.loads(source) for relative, rule, source
                           in vocabulary._structural_selftest_cases()
                           if relative.endswith(".json") and rule == "V-03"
                           and source.startswith('"L') and "@" in source)

    def test_plain_str_guards_preserve_subclass_and_invalid_input_behavior(self):
        class MaskedContains(str):
            def __contains__(self, value):
                return False

        self.assertEqual(vocabulary.pub_paths(MaskedContains(self.path)), [self.path])
        value = MaskedContains(self.locator)
        expected = vocabulary._standard_page_locator_view(self.locator)
        self.assertNotEqual(expected, value)
        self.assertEqual(vocabulary._standard_page_locator_view(value), expected)
        for function in (vocabulary.pub_paths, vocabulary._standard_page_locator_view):
            with self.subTest(function=function.__name__):
                with self.assertRaises(TypeError):
                    function(None)

    def test_patched_scanner_hooks_keep_their_positive_findings(self):
        relative = "scripts/common/synthetic_fast_path.sh"
        with patch.object(vocabulary, "pub_paths", return_value=[self.path]):
            self.assertIn("V-02", [row[1] for row in vocabulary.scan_lines(relative, ["plain"])])
        with patch.object(vocabulary, "_standard_page_locator_view", return_value=self.locator):
            self.assertIn("V-03", [row[1] for row in vocabulary.scan_lines(relative, ["plain L123"])])
        name = "publication_only_example.md"
        with patch.object(vocabulary, "PUB_ONLY_MD", vocabulary.PUB_ONLY_MD | {name}):
            matcher = SimpleNamespace(finditer=lambda value: re.finditer("(" + name + ")", name))
            with patch.object(vocabulary, "BARE_MD", matcher):
                self.assertIn("V-05", [row[1] for row in vocabulary.scan_lines(relative, ["plain L123"])])
            converter = SimpleNamespace(sub=lambda replacement, value: name)
            with patch.object(vocabulary, "BRACE_MEMBERS", converter):
                self.assertIn("V-05", [row[1] for row in vocabulary.scan_lines(relative, ["plain L123"])])

    def test_warm_normalization_keeps_altered_regex_errors_visible(self):
        vocabulary._field_role("activeCommand")
        for function, binding in ((vocabulary._field_role, "sub"),
                                  (vocabulary._standard_page_locator_view, "sub"),
                                  (vocabulary._standard_page_locator_view, "search")):
            with self.subTest(function=function.__name__, binding=binding):
                replacement = Mock(side_effect=RuntimeError("regex unavailable"))
                proxy = SimpleNamespace(**dict(vars(re), **{binding: replacement}))
                with patch.object(vocabulary, "re", proxy):
                    with self.assertRaisesRegex(RuntimeError, "regex unavailable"):
                        function("activeCommand")
                replacement.assert_called()

    def test_normalization_cache_is_bounded_and_excludes_large_or_subclass_keys(self):
        cache = vocabulary._cached_field_role
        cache.cache_clear()
        self.addCleanup(cache.cache_clear)
        for number in range(4100):
            self.assertEqual(vocabulary._field_role("activeCommand" + str(number)),
                             "active_command" + str(number))
        info = cache.cache_info()
        self.assertEqual(info.maxsize, 4096)
        self.assertLessEqual(info.currsize, info.maxsize)
        hits, misses = info.hits, info.misses
        for key in ("a" * 257, type("Role", (str,), {})("activeCommand")):
            vocabulary._field_role(key)
        self.assertEqual((cache.cache_info().hits, cache.cache_info().misses),
                         (hits, misses))

if __name__ == "__main__":
    unittest.main()
