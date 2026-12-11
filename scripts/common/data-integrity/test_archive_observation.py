#!/usr/bin/env python3
"""test_archive_observation.py — 압축 관찰과 회수 종료 상태를 확인한다.

Spec: scripts/common/data-integrity/README.md (아카이브 조사·회수 도구 계약).
Ontology: source와 derived 파일 상태만 검증하며 KG는 변경하지 않는다.
Cycle: 조사와 회수의 실패 신호를 종료코드까지 전달한다.
배경: 도구 오류를 손실로 오인하거나 회수 실패를 성공으로 보고하지 않도록 한다.
사용: python3 -B scripts/common/data-integrity/test_archive_observation.py
LLM 호출: 없음. 임시 파일과 fake 7z만 사용한다.
"""
from contextlib import redirect_stdout
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import recover_mislabeled_archives as recovery


class ArchiveObservationTests(unittest.TestCase):
    def test_unavailable_tool_is_unverified(self):
        with patch.object(recovery,'_run7z',return_value=None):
            self.assertEqual(recovery.archive_state(Path('fixture.zip')),('미검증',0))

    def test_generic_error_is_unverified_and_explicit_unsupported_method_is_codec(self):
        listing = subprocess.CompletedProcess([],0,stdout=b'2020-01-01 file',stderr=b'')
        for error,expected in [(b'CRC failed','미검증'),(b'Unsupported Method','코덱미지원')]:
            test = subprocess.CompletedProcess([],2,stdout=b'',stderr=error)
            with patch.object(recovery,'_run7z',side_effect=[listing,test]):
                self.assertEqual(recovery.archive_state(Path('fixture.zip')),(expected,1))


class RecoveryExitTests(unittest.TestCase):
    def run_recovery(self, *, apply=True, returncode=0, content=b"recovered",
                     existing=False, unverified=False, twin=False, error=None, empty_dest=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source/fixture.zip"
            source.parent.mkdir()
            source.write_bytes(b"original archive")
            dest = root / "derived/fixture"
            unrelated = root / "derived/unrelated.txt"
            unrelated.parent.mkdir()
            unrelated.write_bytes(b"preserve unrelated")
            if existing or empty_dest:
                dest.mkdir()
            if existing:
                (dest / "existing.txt").write_bytes(b"preserve existing")
            rec = {"path": "source/fixture.zip", "bytes": source.stat().st_size,
                   "entries": 1}
            survey = {"scanned": 1, **{key: [] for key in recovery.SURVEY_BUCKETS}}
            survey["unverified" if unverified else "recoverable"] = [
                {**rec, "why": "미검증"} if unverified else rec]

            def extract(argv, **kwargs):
                self.assertEqual(argv[:4], ["7z", "x", "-p-", "-y"])
                self.assertEqual(argv[-2:], ["--", str(source)])
                self.assertIn(f"-o{dest}", argv)
                self.assertEqual(kwargs, {"capture_output": True, "timeout": 600})
                if content is not None:
                    (dest / "recovered.txt").write_bytes(content)
                if error is not None:
                    raise error
                return subprocess.CompletedProcess(argv, returncode)

            argv = [str(Path(recovery.__file__))] + (["--apply"] if apply else [])
            output = io.StringIO()
            with patch.object(recovery, "PROJECT_ROOT", root), \
                    patch.object(recovery, "CORPUS", root), \
                    patch.object(recovery, "survey", return_value=survey), \
                    patch.object(recovery, "filled_twin", return_value="twin.zip" if twin else None), \
                    patch.object(recovery.subprocess, "run", side_effect=extract) as runner, \
                    patch("sys.argv", argv), redirect_stdout(output):
                if isinstance(error, KeyboardInterrupt):
                    with self.assertRaises(KeyboardInterrupt):
                        recovery.main()
                    rc = None
                else:
                    rc = recovery.main()
            self.assertEqual(source.read_bytes(), b"original archive")
            self.assertEqual(unrelated.read_bytes(), b"preserve unrelated")
            if existing:
                self.assertEqual((dest / "existing.txt").read_bytes(), b"preserve existing")
            if apply and not unverified and not existing and not twin:
                self.assertEqual(runner.call_count, 1)
                if error is not None or returncode or content is None:
                    if empty_dest:
                        self.assertTrue(dest.is_dir(), "기존 빈 디렉터리는 보존한다")
                        self.assertEqual(list(dest.iterdir()), [])
                    else:
                        self.assertFalse(dest.exists(), "실패한 부분 회수 산출을 남기지 않는다")
                    with patch.object(recovery, "PROJECT_ROOT", root):
                        self.assertEqual(recovery.recover(rec, False, [rec]), "회수예정")
                else:
                    self.assertEqual((dest / "recovered.txt").read_bytes(), content)
            else:
                runner.assert_not_called()
                if not existing:
                    self.assertFalse(dest.exists())
            return rc, output.getvalue()

    def test_successful_apply_is_success(self):
        rc, out = self.run_recovery()
        self.assertEqual(rc, 0)
        self.assertIn("회수", out)

    def test_extraction_failure_is_failure_and_cleans_partial_output(self):
        rc, out = self.run_recovery(returncode=2)
        self.assertEqual(rc, 1)
        self.assertIn("실패", out)

    def test_interrupted_extraction_cleans_partial_output_and_can_retry(self):
        for empty_dest in (False, True):
            with self.subTest(empty_dest=empty_dest):
                self.run_recovery(error=KeyboardInterrupt(), empty_dest=empty_dest)

    def test_success_code_without_output_is_failure(self):
        rc, out = self.run_recovery(content=None)
        self.assertEqual(rc, 1)
        self.assertIn("실패", out)

    def test_timeout_is_failure_and_leaves_no_apparently_complete_output(self):
        for empty_dest in (False, True):
            with self.subTest(empty_dest=empty_dest):
                rc, out = self.run_recovery(error=subprocess.TimeoutExpired("7z", 600),
                                            empty_dest=empty_dest)
                self.assertEqual(rc, 1)
                self.assertIn("실패", out)

    def test_oserror_is_failure_and_leaves_no_apparently_complete_output(self):
        for empty_dest in (False, True):
            with self.subTest(empty_dest=empty_dest):
                rc, out = self.run_recovery(error=OSError("fixture extraction error"),
                                            empty_dest=empty_dest)
                self.assertEqual(rc, 1)
                self.assertIn("실패", out)

    def test_failed_output_preserves_a_preexisting_empty_directory(self):
        for returncode, content in ((2, b"partial"), (0, None)):
            with self.subTest(returncode=returncode):
                rc, _ = self.run_recovery(returncode=returncode, content=content, empty_dest=True)
                self.assertEqual(rc, 1)

    def test_dry_run_is_success_without_extracting(self):
        rc, out = self.run_recovery(apply=False)
        self.assertEqual(rc, 0)
        self.assertIn("회수예정", out)

    def test_existing_output_is_success_without_extracting(self):
        rc, out = self.run_recovery(existing=True)
        self.assertEqual(rc, 0)
        self.assertIn("이미있음", out)

    def test_filled_twin_is_success_without_extracting(self):
        rc, out = self.run_recovery(twin=True)
        self.assertEqual(rc, 0)
        self.assertIn("사본이풀려있음", out)

    def test_unverified_remains_failure_in_both_modes(self):
        for apply in (False, True):
            with self.subTest(apply=apply):
                rc, _ = self.run_recovery(apply=apply, unverified=True)
                self.assertEqual(rc, 1)

    def test_actual_main_report_failure_preserves_old_file_and_removes_temp(self):
        import atomic_io
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            survey = {"scanned": 1, **{key: [] for key in recovery.SURVEY_BUCKETS}}
            for option, filename in (("--json", "survey.json"), ("--ledger", "ledger.tsv")):
                report = root / filename
                for operation in ("fsync", "replace"):
                    for error in (OSError("fixture"), KeyboardInterrupt()):
                        with self.subTest(option=option, operation=operation,
                                          error=type(error).__name__):
                            report.write_bytes(b"previous report\n")
                            with patch.object(recovery, "CORPUS", root), \
                                    patch.object(recovery, "survey", return_value=survey), \
                                    patch("sys.argv", ["recover", option, str(report)]), \
                                    redirect_stdout(io.StringIO()):
                                with patch.object(atomic_io.os, operation, side_effect=error):
                                    with self.assertRaises(type(error)):
                                        recovery.main()
                                self.assertEqual(report.read_bytes(), b"previous report\n")
                                self.assertEqual(list(root.glob(f".{filename}.*.tmp")), [])
                                self.assertEqual(recovery.main(), 0)
                                self.assertNotEqual(report.read_bytes(), b"previous report\n")


if __name__ == '__main__':
    unittest.main()
