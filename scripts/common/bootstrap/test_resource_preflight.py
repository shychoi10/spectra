#!/usr/bin/env python3
"""Exercise persistent install resource budgets with temporary storage only.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: temporary install identity → fixed baseline → refused incompatible resume.
LLM calls: 0. Network access: 0. Docker and memory counters are synthetic.
"""
from __future__ import annotations

from contextlib import ExitStack, redirect_stderr, redirect_stdout
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
SPEC = importlib.util.spec_from_file_location("resource_preflight", Path(__file__).with_name("resource_preflight.py"))
preflight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preflight)
import resource_budget


class ResourcePreflightTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo, self.venv = self.root / "repo", self.root / "venv"
        self.repo.mkdir()
        self.state = self.root / "checkpoints/resource.json"
        self.environ = {"XDG_CACHE_HOME": str(self.root / "cache"), "TMPDIR": str(self.root / "tmp")}
        self.contexts = ExitStack()
        self.addCleanup(self.contexts.close)
        self.usage = self.contexts.enter_context(patch.object(resource_budget.shutil, "disk_usage", return_value=SimpleNamespace(free=1000000)))
        self.contexts.enter_context(patch.object(preflight, "require_memory", return_value={"state": "observed", "available_bytes": 2000000}))

    def run_preflight(self, **changes):
        args = dict(repo=self.repo, venv=self.venv, state_path=self.state, run_key="work-cpu",
                    environ=self.environ, inspect_docker=False)
        args.update(changes)
        return preflight.preflight(**args)

    def add_distinct_docker_filesystem(self):
        docker = self.root / "docker"
        docker.mkdir()
        docker_device = self.repo.stat().st_dev + 1
        original_stat = Path.stat

        def separate_device(path, *args, **kwargs):
            observed = original_stat(path, *args, **kwargs)
            if path == docker or docker in path.parents:
                fields = list(observed)
                fields[2] = docker_device
                return os.stat_result(fields)
            return observed

        self.contexts.enter_context(patch.object(Path, "stat", new=separate_device))
        free = {"repository": 1000000, "docker": 2000000}
        self.usage.side_effect = lambda path: SimpleNamespace(
            free=free["docker" if Path(path) == docker or docker in Path(path).parents else "repository"])
        return docker, free

    def run_monitor_cli(self, command, *, environ=None, options=()):
        argv = ["resource_preflight", "--repo", str(self.repo), "--venv", str(self.venv),
                "--state", str(self.state), "--run-key", "work-cpu", "--no-docker-inspection",
                *options, "--monitor-command", *command]
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(sys, "argv", argv), patch.dict(os.environ, environ or self.environ, clear=True), \
             redirect_stdout(stdout), redirect_stderr(stderr):
            result = preflight.main()
        return result, stdout.getvalue(), stderr.getvalue()

    def test_initial_preflight_aggregates_storage_and_persists_baseline(self):
        report = self.run_preflight()
        self.assertEqual(report["state"], "resource_reserves_checked")
        self.assertEqual(len(report["disk"]["filesystems"]), 1)
        self.assertIsNone(report["expected_peak_bytes"])
        self.assertIsNone(report["model_memory_required_bytes"])
        self.assertEqual(report["expected_peak_state"], "unknown")
        state = json.loads(self.state.read_text())
        self.assertEqual(state["contract"]["run_key"], "work-cpu")
        self.assertEqual(set(state["contract"]["storage_paths"]), {"repository", "virtual_environment", "pip_cache",
            "huggingface_home", "huggingface_hub", "temporary_files", "additional_0"})
        self.assertEqual(next(iter(state["baselines"].values()))["free_bytes"], 1000000)
        self.assertEqual(self.state.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.venv.exists())

    def test_resume_keeps_original_baseline_across_declining_space(self):
        first = self.run_preflight()
        before = self.state.read_bytes()
        self.usage.return_value = SimpleNamespace(free=900000)
        second = self.run_preflight()
        self.assertEqual(first["environment"], second["environment"])
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(second["disk"]["known_projected_new_bytes"], 100000)

    def test_maximum_growth_is_preserved_on_resume(self):
        env = {**self.environ, "SPECTRA_MAX_NEW_BYTES": "150000"}
        first = self.run_preflight(environ=env)
        before = self.state.read_bytes()
        self.usage.return_value = SimpleNamespace(free=849999)
        env.update(first["environment"])
        with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
            self.run_preflight(environ=env)
        self.assertEqual(self.state.read_bytes(), before)

    def test_run_policy_or_storage_changes_are_refused_without_reset(self):
        self.run_preflight()
        before = self.state.read_bytes()
        for changes in ({"run_key": "smoke-cpu"}, {"venv": self.root / "other-venv"},
                        {"environ": {**self.environ, "SPECTRA_MIN_FREE_BYTES": "1"}},
                        {"environ": {**self.environ, "PIP_CACHE_DIR": str(self.root / "other-cache")}}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "contract_changed"):
                self.run_preflight(**changes)
            self.assertEqual(self.state.read_bytes(), before)

    def test_inherited_changed_baseline_is_refused(self):
        report = self.run_preflight()
        baselines = json.loads(report["environment"]["SPECTRA_DISK_BUDGET_BASELINE"])
        next(iter(baselines.values()))["free_bytes"] -= 1
        env = {**self.environ, "SPECTRA_DISK_BUDGET_BASELINE": json.dumps(baselines)}
        with self.assertRaisesRegex(ValueError, "inherited_baseline_changed"):
            self.run_preflight(environ=env)

    def test_low_resources_stop_before_checkpoint_directory_is_created(self):
        self.usage.return_value = SimpleNamespace(free=0)
        other = self.root / "other-data"
        other.write_bytes(b"keep")
        with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
            self.run_preflight(environ={**self.environ, "SPECTRA_MIN_FREE_BYTES": "1"})
        self.assertFalse(self.state.parent.exists())
        self.assertEqual(other.read_bytes(), b"keep")

    def test_state_symlink_is_refused_without_touching_the_target(self):
        other = self.root / "other-data"
        other.write_bytes(b"keep")
        self.state.parent.mkdir()
        self.state.symlink_to(other)
        with self.assertRaisesRegex(ValueError, "checkpoint_symlink_refused"):
            self.run_preflight()
        self.assertEqual(other.read_bytes(), b"keep")

    def test_docker_unavailable_is_reported_and_does_not_invent_a_location(self):
        with patch.object(preflight, "inspect_docker_root", return_value=(None, "docker_root_unavailable")):
            report = self.run_preflight(inspect_docker=True)
        self.assertEqual(report["storage"]["unknown_locations"], ["docker_root_unavailable"])
        self.assertNotIn("docker_root", report["storage"]["paths"])

    def test_docker_becoming_available_extends_the_same_run_baseline(self):
        self.run_preflight()
        docker = self.root / "docker"
        docker.mkdir()
        report = self.run_preflight(docker_root=docker)
        self.assertIn("docker_root", report["storage"]["paths"])
        self.assertEqual(json.loads(self.state.read_text())["contract"]["run_key"], "work-cpu")

    def test_third_preflight_accepts_stale_parent_after_new_filesystem_discovery(self):
        docker, free = self.add_distinct_docker_filesystem()
        env = {**self.environ, "SPECTRA_MAX_NEW_BYTES": "350000"}
        first = self.run_preflight(environ=env)
        parent_env = {**env, **first["environment"]}
        original = json.loads(first["environment"]["SPECTRA_DISK_BUDGET_BASELINE"])
        second = self.run_preflight(environ=parent_env, docker_root=docker)
        expanded = json.loads(second["environment"]["SPECTRA_DISK_BUDGET_BASELINE"])
        self.assertEqual(len(original), 1)
        self.assertEqual(len(expanded), 2)
        self.assertTrue(original.items() <= expanded.items())
        self.assertEqual(expanded[str(docker.stat().st_dev)], {"free_bytes": 2000000, "path": str(docker)})
        before = self.state.read_bytes()
        free.update(repository=900000, docker=1800000)
        third = self.run_preflight(environ=parent_env, docker_root=docker)
        self.assertEqual(third["environment"], second["environment"])
        self.assertEqual(third["disk"]["known_projected_new_bytes"], 300000)
        self.assertEqual(self.state.read_bytes(), before)

    def test_resume_retains_new_filesystem_when_docker_is_not_rediscovered(self):
        docker, free = self.add_distinct_docker_filesystem()
        env = {**self.environ, "SPECTRA_MAX_NEW_BYTES": "350000"}
        self.run_preflight(environ=env)
        expanded = self.run_preflight(environ=env, docker_root=docker)
        before = self.state.read_bytes()
        free.update(repository=900000, docker=1800000)
        resumed = self.run_preflight(environ=env)
        self.assertNotIn("docker_root", resumed["storage"]["paths"])
        self.assertEqual(resumed["environment"], expanded["environment"])
        self.assertEqual(resumed["disk"]["known_projected_new_bytes"], 300000)
        free["docker"] = 1749999
        with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
            self.run_preflight(environ=env)
        self.assertEqual(self.state.read_bytes(), before)

    def test_stale_parent_does_not_allow_changed_added_or_deleted_baselines(self):
        docker, _ = self.add_distinct_docker_filesystem()
        first = self.run_preflight()
        original = json.loads(first["environment"]["SPECTRA_DISK_BUDGET_BASELINE"])
        self.run_preflight(environ={**self.environ, **first["environment"]}, docker_root=docker)
        saved = self.state.read_text()
        original_device = next(iter(original))
        changed_free = {key: dict(value) for key, value in original.items()}
        changed_free[original_device]["free_bytes"] += 1
        changed_path = {key: dict(value) for key, value in original.items()}
        changed_path[original_device]["path"] = str(self.root)
        extra_device = str(max(map(int, json.loads(saved)["baselines"])) + 1)
        added = {**original, extra_device: {"free_bytes": 1000000, "path": str(self.repo)}}
        deleted = json.loads(saved)
        del deleted["baselines"][original_device]
        cases = (("changed_free", changed_free, saved), ("changed_path", changed_path, saved),
                 ("untracked_addition", added, saved), ("checkpoint_deletion", original, json.dumps(deleted)))
        for name, inherited, checkpoint in cases:
            with self.subTest(name=name):
                self.state.write_text(checkpoint)
                before = self.state.read_bytes()
                env = {**self.environ, "SPECTRA_DISK_BUDGET_BASELINE": json.dumps(inherited)}
                with self.assertRaisesRegex(ValueError, "inherited_baseline_changed"):
                    self.run_preflight(environ=env, docker_root=docker)
                self.assertEqual(self.state.read_bytes(), before)

    def test_export_shell_quotes_paths_and_emits_only_exports_on_stdout(self):
        self.environ["PIP_CACHE_DIR"] = str(self.root / "cache with 'quotes' and $(literal)")
        stdout, stderr = io.StringIO(), io.StringIO()
        argv = ["resource_preflight", "--repo", str(self.repo), "--venv", str(self.venv),
                "--state", str(self.state), "--run-key", "work-cpu", "--no-docker-inspection", "--export-shell"]
        with patch.object(sys, "argv", argv), patch.dict(os.environ, self.environ, clear=True), \
             redirect_stdout(stdout), redirect_stderr(stderr):
            self.assertEqual(preflight.main(), 0)
        tokens = shlex.split(stdout.getvalue())
        self.assertEqual(tokens[0], "export")
        key, _, value = tokens[1].partition("=")
        self.assertEqual(key, "SPECTRA_DISK_BUDGET_BASELINE")
        self.assertIsInstance(json.loads(value), dict)
        self.assertEqual(json.loads(stderr.getvalue())["expected_peak_state"], "unknown")

    def test_runtime_monitor_retains_inherited_baseline_between_quiet_polls(self):
        env = {**self.environ, "SPECTRA_MAX_NEW_BYTES": "150000"}
        setup = self.run_preflight(environ=env)
        env.update(setup["environment"])
        checkpoint = self.state.read_bytes()
        with patch.object(preflight, "inspect_docker_root") as docker:
            monitor = preflight.runtime_monitor(self.repo, self.venv, env)
            baseline = env["SPECTRA_DISK_BUDGET_BASELINE"]
            self.usage.return_value = SimpleNamespace(free=900000)
            self.assertEqual(monitor()["known_projected_new_bytes"], 100000)
            self.usage.return_value = SimpleNamespace(free=849999)
            with self.assertRaisesRegex(resource_budget.ResourceBudgetError, "disk_budget_blocked"):
                monitor()
            self.assertEqual(env["SPECTRA_DISK_BUDGET_BASELINE"], baseline)
            docker.assert_not_called()
        self.assertEqual(self.state.read_bytes(), checkpoint)

    def test_runtime_monitor_rechecks_memory_and_preserves_original_failure(self):
        env = dict(self.environ)
        monitor = preflight.runtime_monitor(self.repo, self.venv, env)
        error = resource_budget.ResourceBudgetError("memory_budget_unknown", {"available_bytes": None})
        with patch.object(preflight, "require_memory", side_effect=error):
            with self.assertRaises(resource_budget.ResourceBudgetError) as raised:
                monitor()
        self.assertIs(raised.exception, error)
        self.assertFalse(self.state.exists())

    def test_runtime_monitor_includes_selected_output_path_without_creating_it(self):
        env = dict(self.environ)
        output = self.root / "selected-smoke-output"
        monitor = preflight.runtime_monitor(self.repo, self.venv, env, extra_paths=(output,))
        report = monitor()
        observed = [path for filesystem in report["filesystems"] for path in filesystem["paths"]]
        self.assertIn(str(output), observed)
        self.assertFalse(output.exists())

    def test_later_output_discovery_keeps_the_install_contract_and_baseline(self):
        first = self.run_preflight()
        before = json.loads(self.state.read_text())
        output = self.root / "later-smoke-output"
        env = {**self.environ, **first["environment"]}
        report = self.run_preflight(environ=env, observed_paths=(output,))
        after = json.loads(self.state.read_text())
        self.assertEqual(before["contract"], after["contract"])
        self.assertEqual(before["baselines"], after["baselines"])
        self.assertEqual(report["storage"]["paths"]["observed_0"], str(output))
        self.assertFalse(output.exists())

    def test_monitor_cli_unknown_memory_stops_before_child_and_preserves_checkpoint(self):
        self.run_preflight()
        before = self.state.read_bytes()
        import process_stream
        error = resource_budget.ResourceBudgetError("memory_budget_unknown", {"available_bytes": None})
        with patch.object(preflight, "require_memory", side_effect=error), \
             patch.object(process_stream.subprocess, "Popen") as launch:
            code, stdout, stderr = self.run_monitor_cli([sys.executable, "-B", "-c", "raise SystemExit(99)"])
        launch.assert_not_called()
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("memory_budget_unknown", stderr)
        self.assertEqual(self.state.read_bytes(), before)

    def test_monitor_cli_changed_filesystem_identity_keeps_checkpoint_and_refuses_child(self):
        self.run_preflight()
        checkpoint = json.loads(self.state.read_text())
        missing_device = str(max(map(int, checkpoint["baselines"])) + 1000)
        checkpoint["baselines"][missing_device] = {"path": str(self.repo), "free_bytes": 1000000}
        self.state.write_text(json.dumps(checkpoint))
        before = self.state.read_bytes()
        environ = {**self.environ, "SPECTRA_DISK_BUDGET_BASELINE": json.dumps(checkpoint["baselines"])}
        import process_stream
        with patch.object(process_stream.subprocess, "Popen") as launch:
            code, stdout, stderr = self.run_monitor_cli([sys.executable, "-B", "-c", "raise SystemExit(99)"],
                                                       environ=environ)
        launch.assert_not_called()
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("budget_baseline_filesystem_unavailable", stderr)
        self.assertEqual(self.state.read_bytes(), before)

    def test_monitor_cli_passes_extra_paths_baseline_and_literal_arguments_to_child(self):
        output = self.root / "selected-output"
        self.run_preflight(extra_paths=(output,))
        script = ("import json, os, sys; print(json.dumps({'baseline': "
                  "json.loads(os.environ['SPECTRA_DISK_BUDGET_BASELINE']), 'tail': sys.argv[1:]})); "
                  "raise SystemExit(7)")
        with patch.object(preflight, "runtime_monitor", wraps=preflight.runtime_monitor) as monitor:
            code, stdout, stderr = self.run_monitor_cli(
                [sys.executable, "-B", "-c", script, "--literal=space and $(text)"],
                options=("--path", str(output)))
        self.assertEqual(code, 7)
        self.assertEqual(stderr, "")
        report = json.loads(stdout)
        self.assertEqual(report["tail"], ["--literal=space and $(text)"])
        self.assertEqual(report["baseline"], json.loads(self.state.read_text())["baselines"])
        self.assertEqual(monitor.call_args.kwargs["extra_paths"], [output])
        self.assertFalse(output.exists())

    def test_monitor_cli_passes_expanded_checkpoint_and_writer_lock_from_stale_parent(self):
        from bootstrap_runtime import bootstrap_lock
        docker, _ = self.add_distinct_docker_filesystem()
        first = self.run_preflight()
        parent_env = {**self.environ, **first["environment"]}
        expanded = self.run_preflight(environ=parent_env, docker_root=docker)
        before = self.state.read_bytes()
        script = ("import json, os, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
                  "from bootstrap_runtime import bootstrap_lock\n"
                  "with bootstrap_lock(Path(sys.argv[2])) as fd:\n"
                  " print(json.dumps({'lock_fd': fd, 'baseline': "
                  "json.loads(os.environ['SPECTRA_DISK_BUDGET_BASELINE'])}))\n")
        with patch.dict(os.environ, parent_env, clear=True), bootstrap_lock(self.repo) as fd:
            code, stdout, stderr = self.run_monitor_cli(
                [sys.executable, "-B", "-c", script, str(Path(preflight.__file__).parent), str(self.repo)],
                environ=os.environ.copy())
        self.assertEqual(code, 0, stderr)
        self.assertEqual(stderr, "")
        observed = json.loads(stdout)
        self.assertEqual(observed["lock_fd"], fd)
        self.assertEqual(observed["baseline"], json.loads(expanded["environment"]["SPECTRA_DISK_BUDGET_BASELINE"]))
        self.assertEqual(len(observed["baseline"]), 2)
        self.assertEqual(self.state.read_bytes(), before)

    def test_monitor_cli_refuses_invalid_inherited_writer_lock_before_child(self):
        from bootstrap_runtime import LOCK_ENV
        self.run_preflight()
        before = self.state.read_bytes()
        import process_stream
        with patch.object(process_stream.subprocess, "Popen") as launch:
            code, stdout, stderr = self.run_monitor_cli(
                [sys.executable, "-B", "-c", "raise SystemExit(99)"],
                environ={**self.environ, LOCK_ENV: "-1"})
        launch.assert_not_called()
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("상속된 구축 잠금을 확인하지 못했다", stderr)
        self.assertEqual(self.state.read_bytes(), before)

    def test_monitor_cli_stops_quiet_child_and_preserves_partial_and_other_data(self):
        environ = {**self.environ, "SPECTRA_MAX_NEW_BYTES": "150000"}
        self.run_preflight(environ=environ)
        before = self.state.read_bytes()
        partial, other = self.root / "partial.bin", self.root / "other-data.bin"
        other.write_bytes(b"preserved other data")
        self.usage.side_effect = lambda path: SimpleNamespace(free=800000 if partial.exists() else 1000000)
        script = "import pathlib,sys,time; pathlib.Path(sys.argv[1]).write_bytes(b'partial work'); time.sleep(10)"
        import process_stream
        original, processes = process_stream.subprocess.Popen, []
        def launch(*args, **kwargs):
            process = original(*args, **kwargs)
            processes.append(process)
            return process
        with patch.object(process_stream.subprocess, "Popen", side_effect=launch):
            code, stdout, stderr = self.run_monitor_cli([sys.executable, "-B", "-c", script, str(partial)],
                                                       environ=environ)
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "")
        self.assertIn("disk_budget_blocked", stderr)
        self.assertEqual(len(processes), 1)
        self.assertIsNotNone(processes[0].returncode)
        self.assertEqual(partial.read_bytes(), b"partial work")
        self.assertEqual(other.read_bytes(), b"preserved other data")
        self.assertEqual(self.state.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
