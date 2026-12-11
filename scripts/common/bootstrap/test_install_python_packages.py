#!/usr/bin/env python3
"""One-command package failure/recovery fixtures without pip or network access.

Spec: docs/common/process/internal_deployment_readiness.md.
Cycle: direct transfer failure → exact thin deps → bounded offline install.
LLM calls: 0. Network and installed package changes: 0.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
SPEC = importlib.util.spec_from_file_location("install_python_packages", Path(__file__).with_name("install_python_packages.py"))
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)


class PackageInstallTests(unittest.TestCase):
    @unittest.skipUnless(os.name == "posix", "WSL/Linux process-group contract")
    def test_terminal_failure_stops_package_process_and_descendant(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "child.py"
            script.write_text(
                "import subprocess, sys, time\n"
                "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
                "print(child.pid, flush=True)\n"
                "time.sleep(120)\n")
            original_popen, processes, children = subprocess.Popen, [], []
            def launch(*args, **kwargs):
                process = original_popen(*args, **kwargs)
                processes.append(process)
                return process
            def fail_print(value, **kwargs):
                children.append(int(value.strip()))
                raise BrokenPipeError("fixture terminal closed")
            handlers = {sig: signal.getsignal(sig) for sig in
                        (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)}
            with patch.object(installer.subprocess, "Popen", side_effect=launch), \
                 patch("builtins.print", side_effect=fail_print):
                with self.assertRaises(BrokenPipeError):
                    installer.command([sys.executable, str(script)], root / "pip.log", root)
            self.assertIsNotNone(processes[0].returncode)
            self.assertEqual(len(children), 1)
            state = Path(f"/proc/{children[0]}/stat")
            if state.exists():
                self.assertEqual(state.read_text().split(")", 1)[1].split()[0], "Z")
            self.assertEqual((root / "pip.log").stat().st_mode & 0o777, 0o600)
            for sig, previous in handlers.items():
                self.assertEqual(signal.getsignal(sig), previous)

    def requirements(self, root):
        path = root / "requirements.txt"
        path.write_text("requests==2.32.5\nfilelock==4.1.0\ntorch==2.11.0\n")
        return path

    def test_direct_success_does_not_fetch_or_resolve_again(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            def runner(argv, log, repo):
                calls.append(argv)
                return 0
            report = installer.install_packages(self.requirements(root), root / "cache", root=root, runner=runner)
            self.assertFalse(report["bounded_wheel_path_used"])
            self.assertEqual([row["step"] for row in report["steps"]], ["pip-direct", "pip-check"])

    def test_direct_failure_uses_exact_thin_pins_then_offline_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            def runner(argv, log, repo):
                calls.append(argv)
                return 1 if len(calls) == 1 else 0
            report = installer.install_packages(self.requirements(root), root / "cache", root=root, runner=runner)
            self.assertEqual([row["step"] for row in report["steps"]], ["pip-direct", "thin-bootstrap", "pip-resolve", "wheel-prefetch", "pip-offline", "pip-check"])
            self.assertIn("requests==2.32.5", calls[1])
            self.assertIn("filelock==4.1.0", calls[1])
            self.assertIn("--dry-run", calls[2])
            self.assertIn("--no-index", calls[4])
            self.assertIn("--find-links", calls[4])
            self.assertEqual(calls[3][calls[3].index("--transfer-mode") + 1], "auto")

    def test_bounded_mode_skips_first_large_direct_transfer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            report = installer.install_packages(self.requirements(root), root / "cache", root=root,
                                               mode="bounded", runner=lambda argv, log, repo: calls.append(argv) or 0)
            self.assertEqual(report["steps"][0]["step"], "thin-bootstrap")
            self.assertTrue(report["bounded_wheel_path_used"])

    def test_explicit_pip_mode_preserves_failure_without_fallback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            with self.assertRaisesRegex(ValueError, "pip-direct"):
                installer.install_packages(self.requirements(root), root / "cache", root=root,
                                           mode="pip", runner=lambda argv, log, repo: calls.append(argv) or 1)
            self.assertEqual(len(calls), 1)

    def test_prefetch_failure_cannot_reach_offline_install_or_success(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            def runner(argv, log, repo):
                calls.append(argv)
                return 1 if "prefetch_python_wheels.py" in argv[1] else 0
            with self.assertRaisesRegex(ValueError, "wheel-prefetch"):
                installer.install_packages(self.requirements(root), root / "cache", root=root, mode="bounded", runner=runner)
            self.assertFalse(any("--no-index" in argv for argv in calls))
            self.assertFalse(list((root / "cache").rglob("install-receipt.json")))

    def test_constraints_are_passed_to_every_pip_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            constraint = root / "constraints.txt"
            constraint.write_text("requests==2.32.5\n")
            installer.install_packages(self.requirements(root), root / "cache", root=root, mode="bounded", constraints=constraint,
                                       runner=lambda argv, log, repo: calls.append(argv) or 0)
            for argv in calls:
                if "install" in argv:
                    self.assertIn("-c", argv)
                    frozen = Path(argv[argv.index("-c") + 1])
                    self.assertNotEqual(frozen, constraint)
                    self.assertEqual(frozen.read_bytes(), constraint.read_bytes())
                if "-r" in argv:
                    self.assertNotEqual(Path(argv[argv.index("-r") + 1]), root / "requirements.txt")

    def test_input_change_during_install_refuses_success_receipt(self):
        for name in ("requirements", "constraints"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                requirements = self.requirements(root)
                constraint = root / "constraints.txt"
                constraint.write_text("requests==2.32.5\n")
                target = requirements if name == "requirements" else constraint
                def runner(argv, log, repo):
                    target.write_text(target.read_text() + "# changed\n")
                    return 0
                with self.assertRaisesRegex(ValueError, "package_input_changed_during_install"):
                    installer.install_packages(requirements, root / "cache", root=root,
                                               constraints=constraint, runner=runner)
                self.assertFalse(list((root / "cache").rglob("install-receipt.json")))

    def test_receipt_symlink_does_not_overwrite_external_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            requirements = self.requirements(root)
            external = root / "preserved.json"
            external.write_text("preserved\n")
            def runner(argv, log, repo):
                (log.parent / "install-receipt.json").symlink_to(external)
                return 0
            with self.assertRaisesRegex(ValueError, "symlink_refused"):
                installer.install_packages(requirements, root / "cache", root=root,
                                           runner=lambda argv, log, repo: runner(argv, log, repo) if "check" in argv else 0)
            self.assertEqual(external.read_text(), "preserved\n")

    def test_atomic_receipt_failure_preserves_previous_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            receipt = root / "receipt.json"
            receipt.write_bytes(b"previous\n")
            with patch.object(installer.os, "replace", side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    installer.atomic_private_write(receipt, b"replacement\n")
            self.assertEqual(receipt.read_bytes(), b"previous\n")
            self.assertEqual(list(root.iterdir()), [receipt])

    def test_explicit_wheelhouse_is_forwarded_for_reverification(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            wheelhouse = root / "new-verified-wheels"
            installer.install_packages(self.requirements(root), root / "cache", root=root,
                                       mode="bounded", wheelhouse=wheelhouse,
                                       runner=lambda argv, log, repo: calls.append(argv) or 0)
            self.assertEqual(sum(str(wheelhouse) in argv for argv in calls), 2)

    def test_transfer_mode_from_environment_and_explicit_override_reaches_prefetch(self):
        for environment_mode, explicit in (("auto", None), ("range", None), ("full", None), ("full", "range")):
            with self.subTest(environment_mode=environment_mode, explicit=explicit), \
                 tempfile.TemporaryDirectory() as temporary:
                root, calls = Path(temporary), []
                with patch.dict(os.environ, {"SPECTRA_WHEEL_DOWNLOAD_MODE": environment_mode}), \
                     contextlib.redirect_stdout(io.StringIO()):
                    result = installer.install_packages(self.requirements(root), root / "cache", root=root,
                                                        mode="bounded", transfer_mode=explicit,
                                                        runner=lambda argv, log, repo: calls.append((log.stem, argv)) or 0)
                expected = explicit or environment_mode
                command = dict(calls)["wheel-prefetch"]
                self.assertEqual(command[command.index("--transfer-mode") + 1], expected)
                self.assertEqual(result["wheel_transfer_mode"], expected)
                receipt = next((root / "cache").rglob("install-receipt.json"))
                self.assertEqual(json.loads(receipt.read_text())["wheel_transfer_mode"], expected)

    def test_invalid_transfer_mode_stops_before_input_cache_or_commands(self):
        for explicit in (None, "invalid"):
            with self.subTest(explicit=explicit), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                with patch.dict(os.environ, {"SPECTRA_WHEEL_DOWNLOAD_MODE": "invalid"}), \
                     patch.object(installer, "input_bytes", side_effect=AssertionError("input")), \
                     self.assertRaisesRegex(ValueError, "invalid_wheel_transfer_mode"):
                    installer.install_packages(root / "missing.txt", root / "cache", root=root,
                                               transfer_mode=explicit, runner=lambda *args: self.fail("command"))
                self.assertEqual(list(root.iterdir()), [])

    def test_invalid_environment_mode_stops_cli_before_lock_or_cache(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            output = io.StringIO()
            with patch("sys.argv", ["install_python_packages.py", "--execute", "--requirements", str(root / "missing.txt"),
                                    "--cache-root", str(root / "cache")]), \
                 patch.dict(os.environ, {"SPECTRA_WHEEL_DOWNLOAD_MODE": "invalid"}), \
                 patch.object(installer, "bootstrap_lock", side_effect=AssertionError("lock")), \
                 patch.object(installer, "select_profile", side_effect=AssertionError("input")), \
                 contextlib.redirect_stdout(output):
                self.assertEqual(installer.main(), 1)
            self.assertEqual(json.loads(output.getvalue())["reason"], "invalid_wheel_transfer_mode")
            self.assertEqual(list(root.iterdir()), [])

    def test_default_dryrun_has_no_installer_or_lock_side_effect(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            requirements = self.requirements(root)
            output = io.StringIO()
            with patch("sys.argv", ["install_python_packages.py", "--requirements", str(requirements), "--cache-root", str(root / "cache")]), patch.object(installer, "bootstrap_lock", side_effect=AssertionError("lock")), contextlib.redirect_stdout(output):
                self.assertEqual(installer.main(), 0)
            self.assertEqual(json.loads(output.getvalue())["state"], "dry_run")
            self.assertFalse((root / "cache").exists())

    def test_credentials_in_package_urls_are_redacted(self):
        self.assertNotIn("secret", installer.redacted_line("failed https://user:secret" + chr(64) + "package.invalid/file?token=secret"))


if __name__ == "__main__":
    unittest.main()
