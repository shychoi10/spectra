#!/usr/bin/env python3
"""CR 다운로드 완료와 임시 입력 정리를 합성 파일로 확인한다.

실제 WG 진입점을 읽고 aria2c와 공유 해제만 대체한다. 네트워크와 운영 원문은
사용하지 않으며, 검증용 파일은 TemporaryDirectory와 함께 정리된다.
"""
import contextlib
import functools
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile


ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
WGS = ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5")
WG = os.environ.get("SPECTRA_TEST_WG", "RAN1")
if WG not in WGS:
    raise ValueError("unsupported WG")


def load(wg):
    path = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-0/change-requests/03_download_with_aria2c.py"
    spec = importlib.util.spec_from_file_location("cr_completion_" + wg, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DownloadCompletionTests(unittest.TestCase):
    def test_actual_main_applies_empty_policy_then_downloads_and_skips_intact_retry(self):
        module = load(WG)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            logs = root / f"logs/tsg/RAN/formal/{WG}/phase-0/change-requests"
            logs.mkdir(parents=True)
            source = logs / "aria2c_input_tsg.txt"
            target = root / "synthetic.zip"
            def execute(*args, **kwargs):
                with zipfile.ZipFile(target, "w") as archive:
                    archive.writestr("body.txt", "synthetic original")
                return subprocess.CompletedProcess(args[0], 0)
            create = functools.partial(tempfile.NamedTemporaryFile, dir=root)
            @contextlib.contextmanager
            def working_directory():
                previous = Path.cwd()
                try:
                    os.chdir(root)
                    yield
                finally:
                    os.chdir(previous)
            with (working_directory(), patch.object(module, "check_aria2c", return_value=True),
                  patch.object(module, "discover_releases", return_value=[]),
                  patch.object(module, "unshare_aria2c_targets", return_value=0),
                  patch.object(module.tempfile, "NamedTemporaryFile", create),
                  patch.object(module.subprocess, "run", side_effect=execute) as process,
                  contextlib.redirect_stdout(io.StringIO())):
                for empty in ("", " \n\n"):
                    source.write_text(empty)
                    self.assertEqual(module.main(), 0 if WG in ("RAN2", "RAN4", "RAN5") else 1)
                    process.assert_not_called()
                source.write_text(f"https://example.invalid/synthetic.zip\n  dir={root}\n  out={target.name}\n")
                self.assertEqual(module.main(), 0)
                prior = target.read_bytes()
                self.assertEqual(process.call_count, 1)
                self.assertEqual(module.main(), 0)
                self.assertEqual(process.call_count, 1)
                self.assertEqual(target.read_bytes(), prior)
                self.assertEqual(list(root.glob("tmp*.txt")), [])

    def test_pending_input_write_fault_cleans_temporary_and_retry_succeeds(self):
        module = load(WG)
        original = tempfile.NamedTemporaryFile
        for fault in (OSError, KeyboardInterrupt):
            with self.subTest(fault=fault.__name__), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = root / "input.txt"
                source.write_text(f"https://example.invalid/synthetic.zip\n  dir={root}\n  out=synthetic.zip\n")
                prior = source.read_bytes()
                created = []
                class InterruptedInput:
                    def __init__(self, *args, **kwargs):
                        self.stream = original(*args, dir=root, **kwargs)
                        self.name = self.stream.name
                        created.append(Path(self.name))
                    def __enter__(self):
                        self.stream.__enter__()
                        return self
                    def __exit__(self, *args):
                        return self.stream.__exit__(*args)
                    def writelines(self, lines):
                        raise fault("synthetic input write failure")
                with (patch.object(module.tempfile, "NamedTemporaryFile", InterruptedInput),
                      patch.object(module, "unshare_aria2c_targets") as prepare,
                      patch.object(module.subprocess, "run") as process,
                      contextlib.redirect_stdout(io.StringIO())):
                    if fault is KeyboardInterrupt:
                        with self.assertRaises(KeyboardInterrupt):
                            module.download_with_aria2c(source, root / "download.log", "synthetic")
                    else:
                        self.assertFalse(module.download_with_aria2c(source, root / "download.log", "synthetic"))
                    prepare.assert_not_called()
                    process.assert_not_called()
                self.assertTrue(created)
                self.assertTrue(all(not path.exists() for path in created))
                self.assertEqual(source.read_bytes(), prior)
                result, calls = self.invoke(WG, write_target=True)
                self.assertTrue(result)
                self.assertEqual(calls, 1)

    def invoke(self, wg, *, preparation_error=None, write_target=False):
        module = load(wg)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "synthetic.zip"
            source = root / "input.txt"
            source.write_text(
                f"https://example.invalid/synthetic.zip\n  dir={root}\n  out={target.name}\n",
                encoding="utf-8")
            observed_inputs = []

            def prepare(path):
                observed_inputs.append(path)
                self.assertTrue(path.is_file())
                if preparation_error:
                    raise preparation_error
                return 0

            def execute(*args, **kwargs):
                if write_target:
                    with zipfile.ZipFile(target, "w") as archive:
                        archive.writestr("synthetic.txt", "test content")
                return subprocess.CompletedProcess(args[0], 0)

            # Keep even the downloader's temporary input within this fixture.
            create = functools.partial(tempfile.NamedTemporaryFile, dir=root)
            with (patch.object(module.tempfile, "NamedTemporaryFile", create),
                  patch.object(module, "unshare_aria2c_targets", side_effect=prepare),
                  patch.object(module.subprocess, "run", side_effect=execute) as process,
                  contextlib.redirect_stdout(io.StringIO())):
                try:
                    result = module.download_with_aria2c(source, root / "download.log", "synthetic")
                finally:
                    self.assertTrue(observed_inputs)
                    self.assertTrue(all(not path.exists() for path in observed_inputs))
            return result, process.call_count

    def test_exit_zero_requires_every_expected_target(self):
        for wg in WGS:
            with self.subTest(wg=wg):
                result, calls = self.invoke(wg)
                self.assertFalse(result)
                self.assertEqual(calls, 1)

    def test_preparation_failure_cleans_input_before_return(self):
        for wg in WGS:
            with self.subTest(wg=wg):
                result, calls = self.invoke(wg, preparation_error=OSError("synthetic preparation failure"))
                self.assertFalse(result)
                self.assertEqual(calls, 0)

    def test_valid_archive_success_cleans_input(self):
        for wg in WGS:
            with self.subTest(wg=wg):
                result, calls = self.invoke(wg, write_target=True)
                self.assertTrue(result)
                self.assertEqual(calls, 1)

    def test_empty_input_preserves_each_wg_policy_without_running_aria2c(self):
        for wg in WGS:
            with self.subTest(wg=wg), tempfile.TemporaryDirectory() as directory:
                module = load(wg)
                source = Path(directory) / "empty.txt"
                source.write_text(" \n\n", encoding="utf-8")
                with (patch.object(module.subprocess, "run") as process,
                      patch.object(module, "unshare_aria2c_targets") as prepare,
                      contextlib.redirect_stdout(io.StringIO())):
                    self.assertEqual(
                        module.download_with_aria2c(source, Path(directory) / "run.log", "synthetic"),
                        wg in ("RAN2", "RAN4", "RAN5"),
                    )
                    process.assert_not_called()
                    prepare.assert_not_called()


if __name__ == "__main__":
    unittest.main()
