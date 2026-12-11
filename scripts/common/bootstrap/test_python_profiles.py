#!/usr/bin/env python3
"""CPU package/profile recovery and origin regressions with synthetic metadata only.

Spec: docs/common/process/internal_install_guide.md.
Cycle: profile selection → isolated package identity → checked CPU resolution.
Network, package installation, model loading, and DB calls: 0.
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).parent))
import python_profiles as profiles
import install_python_packages as installer
import prefetch_python_wheels as prefetch


REQUIREMENTS = b"requests==2.32.5\nfilelock==4.1.0\ntorch==2.11.0\nnumpy==2.2.6\n"


def put_environment(path: Path, *, profile=None, packages=None) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "pyvenv.cfg").write_text("home = synthetic-fixture\n")
    if profile is not None:
        (path / profiles.PROFILE_MARKER).write_text(json.dumps(profiles.profile_identity(profile)))
    for name, version in (packages or {}).items():
        distribution = path / "lib/python3.10/site-packages" / (name + "-" + version + ".dist-info")
        distribution.mkdir(parents=True, exist_ok=True)
        (distribution / "METADATA").write_text("Name: " + name + "\nVersion: " + version + "\n")
    return path


class ProfileIdentityTests(unittest.TestCase):
    def test_cpu_reuses_all_common_pins_and_pins_the_official_torch_hash(self):
        common = profiles.exact_pins(REQUIREMENTS)
        cpu = profiles.profile_pins(REQUIREMENTS, "cpu")
        self.assertEqual({k: v for k, v in common.items() if k != "torch"},
                         {k: v for k, v in cpu.items() if k != "torch"})
        self.assertEqual(cpu["torch"], "2.11.0+cpu")
        online = profiles.profile_requirements(REQUIREMENTS, "cpu", online=True).decode()
        offline = profiles.profile_requirements(REQUIREMENTS, "cpu", online=False).decode()
        self.assertIn(profiles.CPU_TORCH["url"] + "#sha256=" + profiles.CPU_TORCH["sha256"], online)
        self.assertNotIn("https://", offline)
        self.assertIn("torch==2.11.0+cpu", offline)
        self.assertEqual(profiles.profile_requirements(REQUIREMENTS, "gpu", online=True), REQUIREMENTS)
        with self.assertRaisesRegex(ValueError, "common_torch_pin_disagree"):
            profiles.profile_pins(REQUIREMENTS.replace(b"torch==2.11.0", b"torch==2.12.0"), "cpu")

    def test_selection_reuses_cpu_and_requires_a_choice_when_both_venvs_exist(self):
        with tempfile.TemporaryDirectory() as temporary:
            here = Path(temporary)
            self.assertEqual(profiles.select_profile(bootstrap_directory=here, environ={}), "gpu")
            cpu = put_environment(here / ".venv-cpu", profile="cpu")
            self.assertEqual(profiles.select_profile(bootstrap_directory=here, environ={}), "cpu")
            put_environment(here / ".venv", profile="gpu")
            with self.assertRaisesRegex(ValueError, "multiple_python_environments"):
                profiles.select_profile(bootstrap_directory=here, environ={})
            self.assertEqual(profiles.select_profile(bootstrap_directory=here,
                                                     environ={"VIRTUAL_ENV": str(cpu)}), "cpu")
            self.assertEqual(profiles.select_profile("gpu", bootstrap_directory=here,
                                                     environ={profiles.PROFILE_ENV: "cpu"}), "gpu")

    def test_existing_cuda_or_cpu_environment_cannot_change_profile(self):
        cases = [("cpu", {"torch": "2.11.0"}), ("gpu", {"torch": "2.11.0+cpu"}),
                 ("cpu", {"nvidia-cublas": "13.0"}), ("cpu", {"triton": "3.6.0"})]
        for requested, packages in cases:
            with self.subTest(profile=requested, packages=packages), tempfile.TemporaryDirectory() as temporary:
                environment = put_environment(Path(temporary) / "venv", packages=packages)
                before = {str(p.relative_to(environment)): p.read_bytes() for p in environment.rglob("*") if p.is_file()}
                with self.assertRaisesRegex(ValueError, "profile_mismatch|without_cuda_packages"):
                    profiles.check_environment_profile(requested, environment, require_venv=True)
                self.assertEqual(before, {str(p.relative_to(environment)): p.read_bytes() for p in environment.rglob("*") if p.is_file()})

    def test_marker_mismatch_and_symlinks_are_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            environment = put_environment(root / "venv", profile="gpu")
            with self.assertRaisesRegex(ValueError, "profile_mismatch"):
                profiles.check_environment_profile("cpu", environment)
            marker = environment / profiles.PROFILE_MARKER
            before = marker.read_bytes()
            target = root / "retained.json"
            target.write_bytes(before)
            marker.unlink(); marker.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "symlink_refused"):
                profiles.check_environment_profile("gpu", environment)
            self.assertEqual(target.read_bytes(), before)

    def test_standard_lib64_alias_does_not_duplicate_distributions(self):
        with tempfile.TemporaryDirectory() as temporary:
            environment = put_environment(Path(temporary) / "venv", packages={"torch": "2.11.0+cpu"})
            (environment / "lib64").symlink_to("lib", target_is_directory=True)
            self.assertEqual(profiles.environment_packages(environment), {"torch": "2.11.0+cpu"})

    def test_cpu_wheel_compatibility_is_checked_without_importing_torch(self):
        with patch.object(profiles.sys, "version_info", (3, 10, 12)), \
             patch.object(profiles.platform, "system", return_value="Linux"), \
             patch.object(profiles.platform, "machine", return_value="x86_64"), \
             patch.object(profiles.platform, "libc_ver", return_value=("glibc", "2.28")):
            profiles.check_cpu_compatibility()
            with patch.object(profiles.platform, "libc_ver", return_value=("glibc", "2.27")), \
                 self.assertRaisesRegex(ValueError, "glibc_2.28"):
                profiles.check_cpu_compatibility()
            with patch.object(profiles.sys, "version_info", (3, 11, 0)), \
                 self.assertRaisesRegex(ValueError, "cpython_3.10"):
                profiles.check_cpu_compatibility()
            with patch.object(profiles.platform, "machine", return_value="aarch64"), \
                 self.assertRaisesRegex(ValueError, "linux_x86_64"):
                profiles.check_cpu_compatibility()


class CpuInstallTests(unittest.TestCase):
    def test_bounded_cpu_prefetch_precedes_local_resolution_and_offline_install(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            environment = put_environment(root / "venv")
            def runner(argv, log, repo):
                calls.append((log.stem, argv))
                if "install" in argv and "--no-index" in argv:
                    put_environment(environment, packages={"torch": "2.11.0+cpu"})
                return 0
            with patch.object(installer, "check_cpu_compatibility"), contextlib.redirect_stdout(io.StringIO()):
                result = installer.install_packages(requirements, root / "cache", root=root, profile="cpu",
                                                    mode="bounded", environment=environment, runner=runner,
                                                    transfer_mode="full")
            self.assertEqual([step for step, _ in calls], ["thin-bootstrap", "cpu-wheel-prefetch", "pip-resolve", "wheel-prefetch", "pip-offline", "pip-check"])
            commands = dict(calls)
            self.assertIn("--cpu-torch-only", commands["cpu-wheel-prefetch"])
            for step in ("cpu-wheel-prefetch", "wheel-prefetch"):
                argv = commands[step]
                self.assertEqual(argv[argv.index("--transfer-mode") + 1], "full")
            for step in ("pip-resolve", "pip-offline"):
                argv = commands[step]
                self.assertIn("--find-links", argv)
                self.assertTrue(argv[argv.index("--find-links") + 1].endswith("wheels-cpu"))
                frozen = Path(argv[argv.index("-r") + 1]).read_text()
                self.assertIn("torch==2.11.0+cpu", frozen)
                self.assertNotIn("https://", frozen)
            self.assertEqual(profiles.read_profile_identity(environment), "cpu")
            receipt = next((root / "cache").rglob("install-receipt.json"))
            self.assertEqual(json.loads(receipt.read_text())["profile"], "cpu")
            self.assertEqual(result["profile_contract_sha256"], profiles.profile_contract_sha256("cpu"))
            self.assertEqual(result["wheel_transfer_mode"], "full")

    def test_cpu_auto_forwards_full_policy_to_both_prefetch_steps(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            requirements = root / "requirements.txt"
            requirements.write_bytes(REQUIREMENTS)
            with patch.object(installer, "check_cpu_compatibility"), \
                 patch.dict(os.environ, {"SPECTRA_WHEEL_DOWNLOAD_MODE": "full"}), \
                 contextlib.redirect_stdout(io.StringIO()):
                installer.install_packages(requirements, root / "cache", root=root, profile="cpu", mode="auto",
                                           runner=lambda argv, log, repo: calls.append((log.stem, argv)) or 0)
            commands = dict(calls)
            self.assertNotIn("pip-direct", commands)
            for step in ("cpu-wheel-prefetch", "wheel-prefetch"):
                argv = commands[step]
                self.assertEqual(argv[argv.index("--transfer-mode") + 1], "full")

    def test_direct_cpu_uses_hashed_url_without_an_extra_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            def runner(argv, log, repo):
                calls.append(argv)
                if "-r" in argv:
                    contents = Path(argv[argv.index("-r") + 1]).read_text()
                    self.assertIn("torch @ " + profiles.CPU_TORCH["url"], contents)
                    self.assertIn("#sha256=" + profiles.CPU_TORCH["sha256"], contents)
                return 0
            with patch.object(installer, "check_cpu_compatibility"), contextlib.redirect_stdout(io.StringIO()):
                result = installer.install_packages(requirements, root / "cache", root=root, profile="cpu", mode="pip", runner=runner)
            self.assertFalse(result["bounded_wheel_path_used"])
            self.assertEqual(len(calls), 2)
            self.assertFalse(any("--extra-index-url" in argv for argv in calls))

    def test_wrong_environment_stops_before_commands_or_cache_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            environment = put_environment(root / "existing-gpu", profile="gpu", packages={"torch": "2.11.0"})
            before = (environment / profiles.PROFILE_MARKER).read_bytes()
            with patch.object(installer, "check_cpu_compatibility"), self.assertRaisesRegex(ValueError, "profile_mismatch"):
                installer.install_packages(requirements, root / "cache", root=root, profile="cpu", environment=environment,
                                           runner=lambda *args: calls.append(args) or 0)
            self.assertEqual(calls, [])
            self.assertFalse((root / "cache").exists())
            self.assertEqual((environment / profiles.PROFILE_MARKER).read_bytes(), before)

    def test_failed_pip_check_never_records_a_new_cpu_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            environment = put_environment(root / "cpu")
            with patch.object(installer, "check_cpu_compatibility"), contextlib.redirect_stdout(io.StringIO()), \
                 self.assertRaisesRegex(ValueError, "pip-check"):
                installer.install_packages(requirements, root / "cache", root=root, profile="cpu", environment=environment,
                                           runner=lambda argv, *args: 1 if "check" in argv else 0)
            self.assertFalse((environment / profiles.PROFILE_MARKER).exists())
            self.assertFalse(list((root / "cache").rglob("install-receipt.json")))

    def test_cpu_cache_identity_cannot_reuse_gpu_install_receipts(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            with patch.object(installer, "check_cpu_compatibility"), contextlib.redirect_stdout(io.StringIO()):
                for profile in ("gpu", "cpu"):
                    installer.install_packages(requirements, root / "cache", root=root, profile=profile, runner=lambda *args: 0)
            receipts = list((root / "cache").rglob("install-receipt.json"))
            self.assertEqual(len(receipts), 2)
            self.assertEqual({json.loads(path.read_text())["profile"] for path in receipts}, {"cpu", "gpu"})

    def test_inherited_resource_budget_stops_before_cache_or_package_changes(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            baseline = {str(root.stat().st_dev): {"free_bytes": 1200, "path": str(root)}}
            with patch.dict(os.environ, {"SPECTRA_MAX_NEW_BYTES": "100", "SPECTRA_MIN_FREE_BYTES": "0",
                                         "SPECTRA_DISK_BUDGET_BASELINE": json.dumps(baseline)}), \
                 patch("resource_budget.shutil.disk_usage", return_value=SimpleNamespace(free=1000)), \
                 self.assertRaisesRegex(ValueError, "disk_budget_blocked"):
                installer.install_packages(requirements, root / "cache", root=root,
                                           runner=lambda *args: calls.append(args) or 0)
            self.assertEqual(calls, [])
            self.assertFalse((root / "cache").exists())

    def test_offline_install_checks_unpacked_payload_before_starting_pip(self):
        with tempfile.TemporaryDirectory() as temporary:
            root, calls = Path(temporary), []
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            wheels = root / "wheels"; wheels.mkdir()
            wheel = wheels / "sample-1.0-py3-none-any.whl"
            with zipfile.ZipFile(wheel, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("sample/payload.bin", b"x" * (128 * 1024))
            report = {"version": "1", "install": [{"metadata": {"name": "sample", "version": "1.0"},
                      "download_info": {"url": wheel.as_uri(), "archive_info": {"hashes": {"sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()}}}}]}
            def runner(argv, log, repo):
                calls.append(log.stem)
                if "--report" in argv and "pip" in argv:
                    Path(argv[argv.index("--report") + 1]).write_text(json.dumps(report))
                return 0
            with patch.dict(os.environ, {"SPECTRA_MAX_NEW_BYTES": "100000", "SPECTRA_MIN_FREE_BYTES": "0", "SPECTRA_DISK_BUDGET_BASELINE": "{}"}), \
                 patch("resource_budget.shutil.disk_usage", return_value=SimpleNamespace(free=1000000)), \
                 contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, "disk_budget_blocked"):
                installer.install_packages(requirements, root / "cache", root=root, mode="bounded", wheelhouse=wheels, runner=runner)
            self.assertEqual(calls[-1], "wheel-prefetch")
            self.assertNotIn("pip-offline", calls)
            self.assertFalse(list((root / "cache").rglob("install-receipt.json")))


class CpuWheelOriginTests(unittest.TestCase):
    def report(self):
        pin = profiles.CPU_TORCH
        return {"version": "1", "install": [{"metadata": {"name": "torch", "version": pin["version"]},
                 "download_info": {"url": pin["url"], "archive_info": {"hashes": {"sha256": pin["sha256"]}}}}]}

    def test_exact_cpu_pin_is_the_only_extra_remote_source(self):
        report = self.report()
        self.assertEqual(prefetch.wheel_rows(report, Path("synthetic-wheels"), "cpu")[0]["origin"], "pytorch-cpu")
        for field, value in [("url", profiles.CPU_TORCH["url"].replace("download-r2.pytorch.org", "download.pytorch.org")),
                             ("url", profiles.CPU_TORCH["url"] + "?token=unexpected"),
                             ("sha256", "a" * 64), ("version", "2.11.0+cu130"), ("name", "numpy")]:
            with self.subTest(field=field, value=value):
                mutated = copy.deepcopy(report)
                item = mutated["install"][0]
                if field in {"name", "version"}:
                    item["metadata"][field] = value
                elif field == "sha256":
                    item["download_info"]["archive_info"]["hashes"][field] = value
                else:
                    item["download_info"][field] = value
                with self.assertRaises(ValueError):
                    prefetch.wheel_rows(mutated, Path("synthetic-wheels"), "cpu")
        with self.assertRaisesRegex(ValueError, "cpu_torch_requires_cpu_profile"):
            prefetch.wheel_rows(report, Path("synthetic-wheels"), "gpu")

    def test_cuda_dependency_resolution_is_refused_for_cpu(self):
        report = self.report()
        report["install"][0]["metadata"]["name"] = "nvidia-cublas"
        with self.assertRaisesRegex(ValueError, "cuda_package_in_cpu_resolution"):
            prefetch.wheel_rows(report, Path("synthetic-wheels"), "cpu")

    def test_official_index_must_agree_with_both_pinned_hashes(self):
        pin = profiles.CPU_TORCH
        original = ('<a href="' + pin["url"] + '#sha256=' + pin["sha256"] +
                    '" data-core-metadata="sha256=' + pin["metadata_sha256"] + '">torch</a>')
        class Response:
            url = pin["index_url"]
            def __init__(self, html): self.html = html
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def raise_for_status(self): pass
            def iter_content(self, size): yield self.html.encode()
        with patch.dict(sys.modules, {"requests": SimpleNamespace(get=lambda *a, **k: Response(original))}):
            self.assertEqual(prefetch.official_cpu_wheel()["sha256"], pin["sha256"])
        for html in (original.replace(pin["sha256"], "a" * 64),
                     original.replace(pin["metadata_sha256"], "b" * 64), original + original,
                     original.replace("download-r2.pytorch.org", "other.invalid")):
            with self.subTest(html=html), patch.dict(sys.modules, {"requests": SimpleNamespace(get=lambda *a, **k: Response(html))}), \
                 self.assertRaisesRegex(ValueError, "official_cpu_index"):
                prefetch.official_cpu_wheel()

    def test_cpu_download_and_reuse_verify_the_same_size_and_hash(self):
        contents = b"synthetic CPU wheel bytes"
        with tempfile.TemporaryDirectory() as temporary, \
             patch.dict(profiles.CPU_TORCH, {"bytes": len(contents), "sha256": hashlib.sha256(contents).hexdigest()}), \
             patch.object(prefetch, "official_cpu_wheel", return_value=profiles.CPU_TORCH), \
             contextlib.redirect_stdout(io.StringIO()):
            wheelhouse = Path(temporary)
            row = profiles.cpu_wheel_row()
            def download(url, partial, size, sha, **kwargs):
                self.assertEqual((url, size, sha), (row["url"], len(contents), row["sha256"]))
                self.assertEqual(kwargs["transfer_mode"], "auto")
                partial.write_bytes(contents)
                return {"transfer_mode": "range"}
            with patch.object(prefetch, "download_verified", side_effect=download) as transfer:
                self.assertFalse(prefetch.prepare_wheel(row, wheelhouse, 1)["reused_verified_wheel"])
                self.assertTrue(prefetch.prepare_wheel(row, wheelhouse, 1)["reused_verified_wheel"])
                self.assertEqual(transfer.call_count, 1)
                (wheelhouse / row["filename"]).write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "existing_wheel_size_or_sha256_mismatch"):
                    prefetch.prepare_wheel(row, wheelhouse, 1)

    def test_cpu_only_preview_has_no_download_or_writes(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "wheels"
            output = io.StringIO()
            with patch("sys.argv", ["prefetch_python_wheels.py", "--profile", "cpu", "--cpu-torch-only", "--wheelhouse", str(cache)]), \
                 patch.object(prefetch, "prepare_wheel", side_effect=AssertionError("network")), contextlib.redirect_stdout(output):
                self.assertEqual(prefetch.main(), 0)
            self.assertEqual(json.loads(output.getvalue())["profile"], "cpu")
            self.assertFalse(cache.exists())

    def test_prefetch_checks_the_whole_wheel_batch_before_any_transfer(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report = root / "report.json"
            report.write_text(json.dumps({"version": "1", "install": [
                {"metadata": {"name": name, "version": "1.0"}, "download_info": {
                    "url": "https://files.pythonhosted.org/" + name + "-1.0-py3-none-any.whl",
                    "archive_info": {"hashes": {"sha256": "a" * 64}}}}
                for name in ("first", "second")]}))
            output = io.StringIO()
            with patch("sys.argv", ["prefetch_python_wheels.py", "--execute", "--profile", "gpu", "--report", str(report), "--wheelhouse", str(root / "wheels")]), \
                 patch.dict(os.environ, {"SPECTRA_MAX_NEW_BYTES": "7000", "SPECTRA_MIN_FREE_BYTES": "0", "SPECTRA_DISK_BUDGET_BASELINE": "{}"}), \
                 patch("resource_budget.shutil.disk_usage", return_value=SimpleNamespace(free=100000)), \
                 patch.object(prefetch, "verified_wheel_size", return_value=4000), \
                 patch.object(prefetch, "prepare_wheel", side_effect=AssertionError("transfer must not start")) as transfer, \
                 contextlib.redirect_stdout(output):
                self.assertEqual(prefetch.main(), 1)
            self.assertEqual(json.loads(output.getvalue())["reason"], "disk_budget_blocked")
            self.assertEqual(json.loads(output.getvalue())["resource_budget"]["known_projected_new_bytes"], 8192)
            transfer.assert_not_called()


class CpuDoctorTests(unittest.TestCase):
    def test_cpu_version_is_compared_against_cpu_pin(self):
        import doctor
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            requirements = root / "requirements.txt"; requirements.write_bytes(REQUIREMENTS)
            environment = put_environment(root / "venv", profile="cpu", packages={"torch": "2.11.0+cpu"})
            pins = profiles.profile_pins(REQUIREMENTS, "cpu")
            with patch.object(doctor, "REQUIREMENTS", requirements), patch.object(doctor.sys, "prefix", str(environment)), \
                 patch.object(doctor.metadata, "version", side_effect=lambda name: pins[name]):
                report = doctor.Report(); doctor.check_python(report, profile="cpu")
            self.assertEqual(report.count("FAIL"), 0)
            self.assertEqual(report.count("WARN"), 0)
            self.assertTrue(any(row["what"] == "torch 2.11.0+cpu" for row in report.rows))

    def test_cpu_device_check_accepts_cpu_build_and_rejects_cuda_build(self):
        import doctor
        for cuda_build, available, expected in [(None, False, "OK"), ("13.0", False, "FAIL"), (None, True, "FAIL")]:
            torch = SimpleNamespace(version=SimpleNamespace(cuda=cuda_build),
                                    cuda=SimpleNamespace(is_available=lambda: available))
            with self.subTest(build=cuda_build, available=available), patch.dict(sys.modules, {"torch": torch}):
                report = doctor.Report(); doctor.check_gpu(report, profile="cpu")
                self.assertEqual(report.rows[0]["status"], expected)


if __name__ == "__main__":
    unittest.main()
