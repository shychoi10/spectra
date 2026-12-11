#!/usr/bin/env python3
"""CR 목록 공용화의 파티션·요청·원자적 출력·미완료 판정을 합성 입력으로 검사한다.

Spec: docs/tsg/build/phase-0/step_2_change_requests.md §2·4.
Ontology: 임시 CSV의 TSG TDoc 신원과 Release별 파일.
Cycle: 목록 생성 → 파일 존재 검증 → 오류 반례.
배경: 같은 TDoc의 조회를 줄이면서 WG·Release별 산출 계약을 유지한다.
사용: python3 -B scripts/tsg/RAN/formal/common/phase-0/test_cr_download_lists.py
LLM 호출: 없음. HTTP는 모형 응답이며 모든 산출은 임시 디렉토리에 쓴다.
"""
import contextlib
import csv
import io
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cr_download_lists as cr


class Clock:
    def __init__(self):
        self.value = 0.0
        self.sleeps = []

    def monotonic(self):
        return self.value

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.value += seconds


class DownloadListTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="spectra-cr-list-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.layout = cr.Layout(self.root, "RAN2")
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.stderr = self.stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        self.stack.enter_context(patch.object(cr, 'source_headers', return_value={'User-Agent': 'SPECTRA/1.0'}))
        # 검증 코드에 새 HTTP 경로가 생겨도 실제 외부 요청으로 빠지지 않게 한다.
        self.http = self.stack.enter_context(patch.object(
            cr.requests, "get", side_effect=AssertionError("unexpected HTTP")))

    def csv(self, release, tdocs, *, layout=None):
        layout = layout or self.layout
        path = layout.source / release / "metadata/cr_list.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["tsg_tdoc", "spec_number", "cr_number"])
            for i, tdoc in enumerate(tdocs):
                writer.writerow([tdoc, "00.000", str(i)])
        return path

    def previous_output(self):
        self.layout.output.parent.mkdir(parents=True, exist_ok=True)
        self.layout.output.write_bytes(b"previous input\n")

    def test_release_discovery_orders_numerically_without_upper_bound(self):
        for name in ("Rel-100", "Rel-20", "Rel-15", "Rel-14", "Rel-bad"):
            (self.layout.source / name).mkdir(parents=True)
        (self.layout.source / "Rel-21").write_text("file")
        self.assertEqual(cr.discover_releases(self.layout), ["Rel-15", "Rel-20", "Rel-100"])

    def test_one_lookup_per_successful_tdoc_preserves_all_release_targets(self):
        self.csv("Rel-15", ["RP-9900001", "RP-9900001", "-", ""])
        self.csv("Rel-16", ["RP-9900001", "RP-9900002"])
        resolver = cr.PortalResolver()
        clock = Clock()
        seen = []

        def lookup(url):
            seen.append((url, clock.value))
            return "https://www.3gpp.org/ftp/example/" + url.rsplit("=", 1)[1] + ".zip", ""

        with patch.object(cr, "extract_ftp_url_from_portal", side_effect=lookup), \
                patch.object(cr.time, "monotonic", clock.monotonic), \
                patch.object(cr.time, "sleep", clock.sleep):
            self.assertEqual(cr.generate_lists(self.layout, resolver), 0)
        self.assertEqual(resolver.requests_sent, 2)
        self.assertEqual([when for _, when in seen], [0.0, 3.0])
        text = self.layout.output.read_text()
        self.assertEqual(text.count("  out=RP-9900001.zip\n"), 2)
        self.assertEqual(text.count("  out=RP-9900002.zip\n"), 1)
        for release in ("Rel-15", "Rel-16"):
            self.assertIn(f"  dir={self.layout.source / release / 'TSG'}\n", text)
        self.http.assert_not_called()

    def test_retry_spacing_carries_across_releases_and_failures_are_not_cached(self):
        self.csv("Rel-15", ["RP-9900001"])
        self.csv("Rel-16", ["RP-9900001"])
        clock = Clock()
        seen = []

        def lookup(url):
            seen.append(clock.value)
            return "", "HTTP 407 (Proxy-Authenticate 있음)"

        resolver = cr.PortalResolver()
        with patch.object(cr, "extract_ftp_url_from_portal", side_effect=lookup), \
                patch.object(cr.time, "monotonic", clock.monotonic), \
                patch.object(cr.time, "sleep", clock.sleep):
            self.assertEqual(cr.generate_lists(self.layout, resolver), 1)
        self.assertEqual(seen, [0.0, 3.0, 6.0, 9.0, 12.0, 15.0])
        self.assertEqual(resolver.cache, {})
        self.assertEqual(self.layout.output.read_bytes(), b"")
        self.assertEqual(self.stderr.getvalue().count("CR Portal 요청 오류"), 1)
        self.assertIn("6회", self.stderr.getvalue())

    def test_partial_resolution_writes_successes_and_returns_failure(self):
        self.csv("Rel-15", ["RP-9900001", "RP-9900002"])
        resolver = cr.PortalResolver()
        resolver.resolve = lambda t: "https://www.3gpp.org/ftp/example/one.zip" if t == "RP-9900001" else ""
        self.assertEqual(cr.generate_lists(self.layout, resolver), 1)
        self.assertIn("out=RP-9900001.zip", self.layout.output.read_text())
        self.assertNotIn("RP-9900002", self.layout.output.read_text())

    def test_missing_release_list_is_failure_even_with_another_success(self):
        self.csv("Rel-15", ["RP-9900001"])
        (self.layout.source / "Rel-16").mkdir()
        resolver = cr.PortalResolver()
        resolver.resolve = lambda _: "https://www.3gpp.org/ftp/example/one.zip"
        self.assertEqual(cr.generate_lists(self.layout, resolver), 1)
        self.assertIn("out=RP-9900001.zip", self.layout.output.read_text())

    def test_late_invalid_csv_is_rejected_before_http_and_clears_old_list(self):
        self.csv("Rel-15", ["RP-9900001"])
        invalid = self.csv("Rel-16", [])
        invalid.write_text("wrong_column\nvalue\n")
        self.previous_output()
        self.assertEqual(cr.generate_lists(self.layout), 1)
        self.http.assert_not_called()
        self.assertEqual(self.layout.output.read_bytes(), b"")

    def test_unsafe_document_ids_and_ragged_csv_rows_never_reach_http(self):
        for bad in ("../RP-9900001", "RP-9900001\\other", "RP-9900001\nout=bad", "RP-9900001?extra=x"):
            with self.subTest(bad=bad):
                self.csv("Rel-15", [bad])
                self.assertEqual(cr.generate_lists(self.layout), 1)
                self.assertEqual(self.layout.output.read_bytes(), b"")
        invalid = self.csv("Rel-15", [])
        for row in ("RP-9900001", "RP-9900001,00.000,1,unexpected"):
            invalid.write_text("tsg_tdoc,spec_number,cr_number\n" + row + "\n")
            self.assertEqual(cr.generate_lists(self.layout), 1)
        self.http.assert_not_called()

    def test_zero_input_replaces_stale_download_list_and_fails(self):
        self.previous_output()
        self.assertEqual(cr.generate_lists(self.layout), 1)
        self.assertEqual(self.layout.output.read_bytes(), b"")

    def test_duplicate_headers_and_unclosed_quotes_are_rejected_before_http(self):
        invalid = self.csv("Rel-15", [])
        for text in (
            'tsg_tdoc,spec_number,cr_number,tsg_tdoc\nRP-9900001,00.000,1,RP-9900002\n',
            'tsg_tdoc,spec_number,cr_number\nRP-9900001,00.000,"unclosed\n',
        ):
            with self.subTest(text=text):
                invalid.write_text(text)
                self.assertEqual(cr.generate_lists(self.layout), 1)
                self.assertEqual(self.layout.output.read_bytes(), b"")
        self.http.assert_not_called()

    def test_atomic_write_failure_preserves_previous_output_and_cleans_temporary(self):
        self.previous_output()
        with patch.object(cr.os, "replace", side_effect=OSError("replace failed")):
            with self.assertRaises(OSError):
                cr.write_aria2c_input_file(self.layout, [])
        self.assertEqual(self.layout.output.read_bytes(), b"previous input\n")
        self.assertEqual(list(self.layout.output.parent.iterdir()), [self.layout.output])

    def test_partition_paths_are_separate_and_independent_of_current_directory(self):
        for wg in cr.WGS:
            layout = cr.Layout(self.root, wg)
            self.csv("Rel-15", ["RP-9900001"], layout=layout)
            resolver = cr.PortalResolver()
            resolver.resolve = lambda _: "https://www.3gpp.org/ftp/example/one.zip"
            self.assertEqual(cr.generate_lists(layout, resolver), 0)
            self.assertIn(f"/{wg}/source/Rel-15/TSG", layout.output.read_text())
        self.assertEqual(len({cr.Layout(self.root, wg).output for wg in cr.WGS}), 5)

    def test_verification_counts_unique_tdocs_and_detects_pending_control(self):
        self.csv("Rel-15", ["RP-9900001", "RP-9900001", "RP-9900002"])
        target = self.layout.source / "Rel-15/TSG"
        target.mkdir()
        # 존재 검증의 계약이다. 압축물 CRC 검증을 수행했다고 해석하지 않는다.
        (target / "RP-9900001.zip").write_bytes(b"presence fixture")
        (target / "RP-9900002.zip").write_bytes(b"presence fixture")
        control = target / "RP-9900002.zip.aria2"
        control.touch()
        expected, missing = cr.verify_release(self.layout, "Rel-15")
        self.assertEqual(expected, 2)
        self.assertEqual([tdoc for tdoc, _ in missing], ["RP-9900002"])
        self.assertEqual(cr.verify_lists(self.layout), 1)
        control.unlink()
        self.assertEqual(cr.verify_lists(self.layout), 0)
        (target / "RP-9900001.zip").unlink()
        self.assertEqual(cr.verify_lists(self.layout), 1)

    def test_valid_empty_csv_has_zero_expected_but_absent_csv_is_failure(self):
        self.csv("Rel-15", [])
        self.assertEqual(cr.verify_release(self.layout, "Rel-15"), (0, []))
        self.assertEqual(cr.verify_lists(self.layout), 0)
        (self.layout.source / "Rel-16").mkdir()
        self.assertEqual(cr.verify_lists(self.layout), 1)

    def test_symlink_inputs_and_output_do_not_touch_external_bytes(self):
        outer = self.root / "outside.txt"
        outer.write_bytes(b"preserve me")
        for kind in ("csv", "output"):
            with self.subTest(kind=kind):
                path = self.csv("Rel-15", []) if kind == "csv" else self.layout.output
                path.parent.mkdir(parents=True, exist_ok=True)
                path.unlink(missing_ok=True)
                path.symlink_to(outer)
                with self.assertRaises(cr.Refused):
                    cr.generate_lists(self.layout)
                self.assertEqual(outer.read_bytes(), b"preserve me")
                path.unlink()

    def test_portal_http_errors_and_malformed_response_are_unresolved(self):
        self.http.side_effect = cr.requests.Timeout("fixture")
        url, error = cr.extract_ftp_url_from_portal("https://example.invalid/fixture")
        self.assertEqual(url, "")
        self.assertIn("시간 초과", error)
        self.assertEqual(self.http.call_args.kwargs["headers"], {"User-Agent": "SPECTRA/1.0"})
        self.http.side_effect = None
        for body in ("login page", "window.location.href='https://evil.invalid/file'",
                     "window.location.href='https://www.3gpp.org/ftp/test\nout=bad'"):
            self.http.return_value = SimpleNamespace(text=body, raise_for_status=lambda: None)
            self.assertEqual(cr.extract_ftp_url_from_portal("https://example.invalid/fixture"), ("", ""))
        self.http.return_value = SimpleNamespace(
            text="window.location.href='https://www.3gpp.org/ftp/example/fixture.zip'",
            raise_for_status=lambda: None)
        self.assertEqual(cr.extract_ftp_url_from_portal("https://example.invalid/fixture"),
                         ("https://www.3gpp.org/ftp/example/fixture.zip", ""))

    def test_legacy_entrypoints_pass_explicit_partition_and_operation(self):
        for wg in cr.WGS:
            for filename, action in (("02_generate_download_list.py", "list"),
                                     ("04_verify_downloads.py", "verify")):
                with self.subTest(wg=wg, action=action), patch.object(cr, "main", return_value=7) as main:
                    path = cr.axis.tree_path("scripts", wg=wg, phase=0) / "change-requests" / filename
                    entry = runpy.run_path(str(path))
                    self.assertEqual(entry["main"](), 7)
                    main.assert_called_once_with(action=action, wg=wg)

    def test_common_cli_requires_partition_and_legacy_cli_retains_help(self):
        script = Path(cr.__file__)
        result = subprocess.run([sys.executable, "-B", str(script), "verify"],
                                capture_output=True, text=True, cwd=self.root)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--wg", result.stderr)
        for wg in cr.WGS:
            path = cr.axis.tree_path("scripts", wg=wg, phase=0) / "change-requests/04_verify_downloads.py"
            result = subprocess.run([sys.executable, "-B", str(path), "--help"],
                                    capture_output=True, text=True, cwd=self.root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("CR", result.stdout)


if __name__ == "__main__":
    unittest.main()
