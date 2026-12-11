#!/usr/bin/env python3
"""Keep local namespace dependencies and build-entry coverage distinct.

Spec: check_stage_graph.py import closure and executable coverage contracts.
Cycle: temporary source tree → dependency classification → coverage membership.
Fixtures only; no Git, network, model or database access.
"""
from contextlib import ExitStack
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import check_stage_graph as checker


class StageGraphClassificationTests(unittest.TestCase):
    def test_all_executable_registries_participate_in_script_validation(self):
        graph = {'partitions': {'RAN': ['RAN1', 'RAN2']},
                 'stages': [{'id': 'full'}],
                 'bounded_stages': [{'id': 'selected.ts'}],
                 'bounded_tr_stages': [{'id': 'selected.tr'}],
                 'bounded_meeting_stages': [{'id': 'selected.tdoc'}]}
        registries = checker.executable_graphs(graph)
        self.assertEqual([row['id'] for registry in registries for row in registry['stages']],
                         ['full', 'selected.ts', 'selected.tr', 'selected.tdoc'])
        self.assertTrue(all(registry['partitions'] == graph['partitions'] for registry in registries))
        self.assertEqual(graph['stages'], [{'id': 'full'}])
        for malformed in (None, {}, ['not a stage']):
            for key in ('bounded_meeting_stages', 'bounded_tr_stages'):
                with self.subTest(key=key, malformed=malformed), self.assertRaises(ValueError):
                    checker.executable_graphs({**graph, key: malformed})

    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        stack.enter_context(patch.object(checker, "ROOT", self.root))
        stack.enter_context(patch.object(checker, "SCRIPTS", self.scripts))
        stack.enter_context(patch.object(checker, "_MODULE_INDEX", None))
        stack.enter_context(patch.object(checker, "_PACKAGE_DIRS", {}))
        stack.enter_context(patch.object(checker, "_known_external", side_effect=lambda name: name == "external_ns"))
        stack.enter_context(patch.object(checker, "is_external", return_value=False))

    def put(self, relative, content):
        path = self.scripts / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_namespace_import_keeps_actual_modules_in_dependency_closure(self):
        entry = self.put("app/main.py", "import ontology.rdf_mapping as export\n")
        mapping = self.put("common/ontology/rdf_mapping.py", "from ontology.jsonld_context import schema\n")
        context = self.put("common/ontology/jsonld_context.py", "schema = {}\n")
        self.assertFalse((mapping.parent / "__init__.py").exists())
        self.assertEqual(checker.third_party_imports(entry), {})
        self.assertEqual(checker.third_party_imports(mapping), {})
        dependencies, ambiguous = checker.closure(entry)
        self.assertEqual(dependencies, {mapping, context})
        self.assertFalse(ambiguous)

    def test_nested_namespace_and_from_import_resolve_real_source(self):
        entry = self.put("app/main.py", "from tree.middle import leaf\n")
        leaf = self.put("common/tree/middle/leaf.py", "VALUE = 1\n")
        self.assertEqual(checker.third_party_imports(entry), {})
        self.assertEqual(checker.closure(entry), ({leaf}, set()))

    def test_missing_module_and_empty_directory_stay_external_requirements(self):
        entry = self.put("app/main.py", "import missing\nimport empty_ns\n")
        (self.scripts / "common/empty_ns").mkdir(parents=True)
        self.assertEqual(checker.third_party_imports(entry), {"missing": True, "empty_ns": True})

    def test_known_external_package_cannot_be_hidden_by_local_namespace(self):
        entry = self.put("app/main.py", "from external_ns import helper\n")
        self.put("common/external_ns/helper.py", "VALUE = 1\n")
        self.assertEqual(checker.third_party_imports(entry), {"external_ns": True})

    def test_regular_package_still_tracks_initialization_and_child(self):
        entry = self.put("app/main.py", "from regular import child\n")
        init = self.put("common/regular/__init__.py", "VALUE = 1\n")
        child = self.put("common/regular/child.py", "VALUE = 2\n")
        self.assertEqual(checker.third_party_imports(entry), {})
        self.assertEqual(checker.closure(entry), ({init, child}, set()))

    def test_test_filename_is_not_an_automatic_build_entry_exemption(self):
        regression = self.put("coverage/test_regression.py", "import unittest\nif __name__ == '__main__': unittest.main()\n")
        production = self.put("coverage/test_pipeline.py", "if __name__ == '__main__': print('run')\n")
        with patch.object(checker, "COVERAGE_ROOTS", [regression.parent]):
            self.assertEqual(checker.entry_scripts(), {regression, production})

    def test_installed_virtualenv_imports_do_not_hide_project_entries(self):
        entry = self.put("coverage/standalone.py", "print('run')\n")
        for name in ('.venv', '.venv-cpu', '.venv-gpu', '__pycache__'):
            self.put(f"bootstrap/{name}/lib/site-packages/unrelated.py", "import standalone\n")
            self.put(f"coverage/{name}/installed_entry.py", "if __name__ == '__main__': print('installed')\n")
        with patch.object(checker, "COVERAGE_ROOTS", [entry.parent]), \
                patch.object(checker.Path, 'read_text', autospec=True, side_effect=Path.read_text) as read:
            self.assertEqual(checker.entry_scripts(), {entry})
        self.assertFalse(any(any(part == '.venv' or part.startswith('.venv-') or part == '__pycache__'
                                 for part in call.args[0].parts) for call in read.call_args_list))
        self.assertNotIn('unrelated', checker.module_index())
        self.assertNotIn('installed_entry', checker.module_index())
        self.assertNotIn('standalone', checker.imported_stems())

    def test_normal_source_directory_with_similar_name_is_still_checked(self):
        source = self.put('coverage/venv_support/standalone.py', "print('run')\n")
        with patch.object(checker, 'COVERAGE_ROOTS', [source.parents[1]]):
            self.assertEqual(checker.entry_scripts(), {source})
        self.assertIn(source, checker.module_index()['standalone'])

    def test_required_options_accept_both_argparse_value_forms(self):
        entry = self.put("app/main.py", "import argparse\np = argparse.ArgumentParser()\np.add_argument('--wg', required=True)\n")
        for argv in (("--wg", "RAN1"), ("--wg=RAN1",)):
            with self.subTest(argv=argv):
                self.assertEqual(checker.check_args(SimpleNamespace(script=entry, argv=argv)), [])
        self.assertEqual(checker.check_args(SimpleNamespace(script=entry, argv=())), ["필수 옵션 --wg 이 빠졌다"])

    def test_shared_dependency_scan_is_reused_without_losing_cycles_or_new_run_edits(self):
        first = self.put('app/first.py', 'import shared\n')
        second = self.put('app/second.py', 'import shared\n')
        shared = self.put('common/common/shared.py', 'import leaf\n')
        leaf = self.put('common/common/leaf.py', 'import shared\n')
        cache = {}
        with patch.object(checker, 'local_deps', wraps=checker.local_deps) as inspected:
            self.assertEqual(checker.closure(first, cache), ({shared, leaf}, set()))
            self.assertEqual(checker.closure(second, cache), ({shared, leaf}, set()))
        self.assertEqual(inspected.call_count, 4)
        shared.write_text('VALUE = 1\n', encoding='utf-8')
        self.assertEqual(checker.closure(first), ({shared}, set()))

    def test_required_option_accepts_each_declared_alias(self):
        entry = self.put("app/aliases.py", "import argparse\np = argparse.ArgumentParser()\np.add_argument('-w', '--wg', '--partition', required=True)\n")
        for argv in (("-w", "RAN1"), ("--wg", "RAN1"), ("--partition=RAN1",)):
            with self.subTest(argv=argv):
                self.assertEqual(checker.check_args(SimpleNamespace(script=entry, argv=argv)), [])
        self.assertEqual(checker.check_args(SimpleNamespace(script=entry, argv=("--", "--wg", "RAN1"))),
                         ["필수 옵션 -w 이 빠졌다"])



if __name__ == "__main__":
    unittest.main()
