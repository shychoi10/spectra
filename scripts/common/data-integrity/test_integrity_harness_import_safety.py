#!/usr/bin/env python3
"""Integrity harness imports register tests; main() starts loaders and fixtures.

Import the maintained files from an unrelated temporary working directory with
processes, gate loaders, directory scans and fixture creation refused. The
separate harness suites exercise their actual gate cases on synthetic inputs.
"""
from __future__ import annotations

import argparse
import builtins
import contextlib
# Preload the harnesses' standard-library dependencies before loader guards.
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


HERE = Path(__file__).resolve().parent
HARNESS_NAMES = (
    "test_archive_format_mismatch_gate",
    "test_corpus_bundle_loss_gate",
    "test_check_derived_slot_accountability",
    "test_check_absolute_paths",
)
GATE_NAMES = {
    "check_absolute_paths", "check_archive_format_mismatch",
    "recover_mislabeled_archives", "check_corpus_bundle_loss",
    "check_derived_slot_accountability",
}


def import_quietly(name):
    """Execute the actual source loader while refusing work started by its code."""
    source = HERE / (name + ".py")
    spec = importlib.util.spec_from_file_location("_quiet_" + name, source)
    module = importlib.util.module_from_spec(spec)
    execute = spec.loader.exec_module
    original_import = builtins.__import__
    blocked = []

    def denied(*args, **kwargs):
        blocked.append("import activity")
        raise AssertionError("harness import started a loader, process, scan or fixture")

    def guarded_import(import_name, *args, **kwargs):
        if import_name.rsplit(".", 1)[-1] in GATE_NAMES:
            denied()
        return original_import(import_name, *args, **kwargs)

    def profile(frame, event, arg):
        if event != "call":
            return
        filename = frame.f_code.co_filename
        if filename in gate_files:
            denied()
        if filename == str(source) and frame.f_code.co_name not in {"<module>", "<genexpr>"}:
            # The derived harness decorates case functions to register them.
            registering = (name == "test_check_derived_slot_accountability"
                           and frame.f_code.co_name in {"case", "deco"})
            if not registering:
                denied()

    gate_files = {str(HERE / (gate + ".py")) for gate in GATE_NAMES}
    before_profile = sys.getprofile()
    before_cwd = Path.cwd()
    stdout, stderr = io.StringIO(), io.StringIO()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.chdir(tmp)
            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.dict(sys.modules))
                stack.enter_context(mock.patch.object(sys, "path", list(sys.path)))
                import_path = list(sys.path)
                stack.enter_context(mock.patch.object(sys, "dont_write_bytecode", True))
                argv = [str(source), "--unexpected-import-argument"]
                stack.enter_context(mock.patch.object(sys, "argv", argv.copy()))
                stack.enter_context(mock.patch.dict(os.environ, {
                    "SPECTRA_ABS_PATHS_GATE": str(HERE / "check_absolute_paths.py"),
                    "SPECTRA_CORPUS_ROOT": str(Path(tmp) / "unused-corpus"),
                    "PYTHONDONTWRITEBYTECODE": "1",
                }))
                stack.enter_context(mock.patch.object(builtins, "__import__", guarded_import))
                for obj, attribute in (
                    (subprocess, "run"), (subprocess, "Popen"),
                    (os, "system"), (os, "popen"),
                    (os, "listdir"), (os, "scandir"), (os, "walk"),
                    (os, "open"), (os, "mkdir"), (os, "makedirs"),
                    (os, "remove"), (os, "unlink"), (os, "rename"), (os, "replace"),
                    (builtins, "open"), (io, "open"),
                    (socket, "socket"), (socket, "create_connection"),
                    (tempfile, "TemporaryDirectory"), (tempfile, "mkdtemp"),
                    (tempfile, "mkstemp"),
                    (Path, "glob"), (Path, "rglob"), (Path, "iterdir"),
                    (Path, "read_text"), (Path, "read_bytes"),
                    (Path, "write_text"), (Path, "write_bytes"),
                    (Path, "mkdir"), (Path, "symlink_to"),
                    (argparse.ArgumentParser, "parse_args"),
                    (importlib.util, "spec_from_file_location"),
                    (importlib.machinery.SourceFileLoader, "exec_module"),
                ):
                    stack.enter_context(mock.patch.object(obj, attribute, side_effect=denied))
                stack.enter_context(contextlib.redirect_stdout(stdout))
                stack.enter_context(contextlib.redirect_stderr(stderr))
                sys.setprofile(profile)
                try:
                    execute(module)
                finally:
                    sys.setprofile(before_profile)
                assert not blocked, "harness import caught a refused operation"
                assert sys.argv == argv, "harness import changed CLI arguments"
                assert sys.path == import_path, "harness import changed module search paths"
                assert Path.cwd() == Path(tmp), "harness import changed working directory"
                assert stdout.getvalue() == "", stdout.getvalue()
                assert stderr.getvalue() == "", stderr.getvalue()
            assert list(Path(tmp).iterdir()) == [], "harness import created fixture data"
        finally:
            os.chdir(before_cwd)
    return module


class IntegrityHarnessImportSafetyTests(unittest.TestCase):
    def test_archive_import_starts_no_work(self):
        self.assertIsNone(import_quietly(HARNESS_NAMES[0]).gate)

    def test_corpus_bundle_import_starts_no_work(self):
        self.assertIsNone(import_quietly(HARNESS_NAMES[1]).gate)

    def test_derived_slot_import_registers_cases_without_running_them(self):
        module = import_quietly(HARNESS_NAMES[2])
        self.assertTrue(module.CASES)
        self.assertTrue(all(callable(fn) for _, fn in module.CASES))

    def test_absolute_paths_import_starts_no_loader_or_fixtures(self):
        module = import_quietly("test_check_absolute_paths")
        self.assertIsNone(module._G)
        self.assertIsNone(module.EXEMPT_PATH)
        self.assertIsNone(module.EXEMPT_COUNT)
        self.assertEqual(module.CASES, [])

    def test_absolute_paths_import_guards_reject_eager_work(self):
        source = HERE / "test_check_absolute_paths.py"
        body = source.read_text(encoding="utf-8")
        for eager in (
            "_initialize()",
            "_G = _gate_module()",
            "CASES = _cases()",
            "subprocess.run(['git', 'status'])",
            "tempfile.TemporaryDirectory()",
            "try:\n    _gate_module()\nexcept AssertionError:\n    pass",
        ):
            with self.subTest(eager=eager):
                code = compile(body + "\n" + eager + "\n", str(source), "exec")
                with mock.patch.object(importlib.machinery.SourceFileLoader,
                                       "get_code", return_value=code):
                    with self.assertRaises(AssertionError):
                        import_quietly("test_check_absolute_paths")

    def test_absolute_paths_main_loads_gate_before_building_cases(self):
        module = import_quietly("test_check_absolute_paths")
        gate = type("Gate", (), {"EXEMPT": [("docs/counted.md", "RECORD", 2, "fixture")]})()
        calls = []

        def load():
            calls.append("load")
            return gate

        def cases():
            self.assertIs(module._G, gate)
            self.assertEqual((module.EXEMPT_PATH, module.EXEMPT_COUNT),
                             ("docs/counted.md", 2))
            calls.append("cases")
            return []

        def roles():
            calls.append("roles")
            return [("synthetic lifecycle", True, "")]

        output = io.StringIO()
        # This is an initialization-order test. Every probe family is isolated;
        # the companion test below exercises all real cases against temporary files.
        with contextlib.ExitStack() as stack:
            loader = stack.enter_context(mock.patch.object(module, "_gate_module", side_effect=load))
            fixtures = stack.enter_context(mock.patch.object(module, "_cases", side_effect=cases))
            other_probes = [stack.enter_context(mock.patch.object(module, name, return_value=[]))
                            for name in vars(module) if name.endswith("_probes")
                            and name != "actor_role_probes"]
            probes = stack.enter_context(mock.patch.object(module, "actor_role_probes", side_effect=roles))
            stack.enter_context(contextlib.redirect_stdout(output))
            self.assertEqual(module.main(), 0)
            for probe in other_probes:
                probe.assert_called_once_with()
        loader.assert_called_once_with()
        fixtures.assert_called_once_with()
        probes.assert_called_once_with()
        self.assertEqual(calls, ["load", "cases", "roles"])
        self.assertIn("1/1", output.getvalue())

    def test_absolute_paths_native_cases_preserve_temporary_inputs(self):
        """Exercise the saved probe's real Git/CLI boundary without a report file."""
        module = import_quietly("test_check_absolute_paths")
        gate_bytes = module.GATE.read_bytes()
        real_run = subprocess.run
        git_commands, gate_calls, tracked_by_root = [], [], {}
        temporary_roots = set()
        import_origin = Path.cwd()

        def snapshot(root):
            files, directories = {}, set()
            for path in root.rglob("*"):
                rel = path.relative_to(root)
                if rel.parts[0] == ".git" or rel == module.GATE_SEAT / module.GATE.name:
                    continue
                if path.is_symlink():
                    files[str(rel)] = ("symlink", os.readlink(path))
                elif path.is_dir():
                    directories.add(str(rel))
                else:
                    self.assertTrue(path.is_file())
                    files[str(rel)] = ("file", path.read_bytes())
            return files, directories

        def observed_run(argv, **kwargs):
            self.assertIsInstance(argv, list)
            if argv[0] == "git":
                root = Path(kwargs["cwd"]).resolve()
                self.assertTrue(root.is_relative_to(Path(tempfile.gettempdir()).resolve()))
                if argv[1] == "init":
                    self.assertEqual(argv, ["git", "init", "-q", "."])
                    temporary_roots.add(root)
                elif argv[1] == "config":
                    self.assertIn(argv[2], ("user.email", "user.name"))
                    self.assertEqual(len(argv), 4)
                else:
                    self.assertEqual(argv[1:3], ["add", "--"])
                    tracked_by_root[root] = argv[3:]
                self.assertIn(root, temporary_roots)
                result = real_run(argv, **kwargs)
                self.assertEqual(result.returncode, 0)
                git_commands.append((root, argv[1]))
                return result
            self.assertEqual(len(argv), 2)
            self.assertEqual(argv[0], sys.executable)
            seat = Path(argv[1]).resolve()
            root = seat.parents[3]
            self.assertIn(root, temporary_roots)
            self.assertEqual(seat, root / module.GATE_SEAT / module.GATE.name)
            self.assertEqual(seat.read_bytes(), gate_bytes)
            self.assertNotIn(str(seat.relative_to(root)), tracked_by_root.get(root, []))
            before = snapshot(root)
            self.assertNotIn("cwd", kwargs)
            result = real_run(argv, cwd=root, **kwargs)
            self.assertEqual(snapshot(root), before)
            self.assertEqual(seat.read_bytes(), gate_bytes)
            gate_calls.append(result)
            return result

        output = io.StringIO()
        with (mock.patch.dict(os.environ, {"GIT_CONFIG_NOSYSTEM": "1",
                                         "GIT_CONFIG_GLOBAL": os.devnull,
                                         "PYTHONDONTWRITEBYTECODE": "1"}),
              mock.patch.object(subprocess, "run", side_effect=observed_run),
              mock.patch.object(socket, "socket", side_effect=AssertionError("unexpected socket")),
              mock.patch.object(socket, "create_connection", side_effect=AssertionError("unexpected socket")),
              contextlib.redirect_stdout(output)):
            self.assertEqual(module.main(), 0, output.getvalue())
        self.assertEqual(len(module.CASES), 12)
        self.assertEqual(len(gate_calls), 12)
        self.assertEqual(len(git_commands), 47)
        self.assertEqual(len(temporary_roots), 12)
        role_count = output.getvalue().count("actor role:")
        self.assertGreater(role_count, 0)
        totals = re.findall(r"^([0-9]+)/([0-9]+) ✅$", output.getvalue(), re.MULTILINE)
        self.assertEqual(totals, [(str(len(module.CASES) + role_count),
                                   str(len(module.CASES) + role_count))])
        self.assertNotIn("🔴 actor role:", output.getvalue())
        self.assertEqual(Path.cwd(), import_origin)
        self.assertTrue(all(not root.exists() for root in temporary_roots))

    def assert_main_starts_work(self, name, cases_name):
        module = import_quietly(name)
        gate = object()
        calls = []

        def load():
            calls.append("load")
            return gate

        def cases():
            self.assertIs(module.gate, gate)
            calls.append("cases")
            return [(True, "synthetic lifecycle", 0, 0, True)]

        output = io.StringIO()
        with (mock.patch.object(module, "_load_gate", side_effect=load) as loader,
              mock.patch.object(module, cases_name, side_effect=cases) as fixtures,
              contextlib.redirect_stdout(output)):
            self.assertEqual(module.main(), 0)
        loader.assert_called_once_with()
        fixtures.assert_called_once_with()
        self.assertEqual(calls, ["load", "cases"])
        self.assertIn("1/1", output.getvalue())

    def test_archive_main_loads_gate_before_running_cases(self):
        self.assert_main_starts_work(HARNESS_NAMES[0], "run_cases")

    def test_corpus_bundle_main_loads_gate_before_running_cases(self):
        self.assert_main_starts_work(HARNESS_NAMES[1], "_cases")


if __name__ == "__main__":
    unittest.main()
