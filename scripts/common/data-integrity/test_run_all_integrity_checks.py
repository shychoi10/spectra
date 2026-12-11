#!/usr/bin/env python3
"""통합 검사 실행기의 목록 대조·오류 보고·배포 후보 검증 회귀 검사.

검사 명령은 가짜 실행 함수로 대체한다. 목록이 달라도 모든 검사를 실행한 뒤 실패하는지,
시간 초과·실행 오류를 위반 발견과 구분하는지, 사용자 중단을 전파하는지 확인한다.
배포 후보 검사는 임시 파일과 합성 manifest를 사용한다.

사용:
    python3 scripts/common/data-integrity/test_run_all_integrity_checks.py
"""

import importlib.util
import io
import contextlib
import sys
import subprocess
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
RUNNER = Path(__file__).resolve().parent / "run_all_integrity_checks.py"


def load_runner():
    """실행기를 모듈로 불러온다. 실제 검사 명령은 run_main에서 가짜 함수로 대체한다."""
    spec = importlib.util.spec_from_file_location("_suite_under_test", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_main(mod, drift_header: bool, injure: str = "", strict: bool = False) -> tuple[int, list[str], str]:
    """실행기의 (종료 코드, 실행한 검사 이름, 출력)를 반환한다.

    mixed는 첫 검사에 124, 두 번째 검사에 1을 반환한다. cut-only는 첫 검사에만
    124를 반환해 시간 초과만으로도 --strict가 실패하는지 확인한다.
    launch-only는 첫 검사에 125를 반환한다. 오류 주입은 등록된 순서를 기준으로 한다.
    """
    ran: list[str] = []

    def stub(name, cmd, strict):
        ran.append(name)
        # 실제 실행 함수와 같은 (이름, 종료 코드, 요약, 소요 초) 형식을 반환한다.
        if injure and len(ran) == 1:
            if injure == "launch-only":
                return name, 125, "실행 오류", 0.0
            return name, 124, "timeout", 600.0
        if injure == "mixed" and len(ran) == 2:
            return name, 1, "", 3.0
        return name, 0, "", 0.0

    original_doc, original_run = mod.__doc__, mod.run_tool
    mod.run_tool = stub
    if drift_header:
        # 실행 목록은 유지하고 헤더에서 항목 한 개만 삭제해 불일치를 주입한다.
        mod.__doc__ = "\n".join(
            ln for ln in (original_doc or "").splitlines()
            if "feature_docs_layout" not in ln
        )
    buf = io.StringIO()
    argv = sys.argv
    sys.argv = ["run_all_integrity_checks.py"] + (["--strict"] if strict else [])
    try:
        with contextlib.redirect_stdout(buf):
            code = mod.main()
    finally:
        sys.argv = argv
        mod.__doc__, mod.run_tool = original_doc, original_run
    return code, ran, buf.getvalue()


def _row(out: str, name: str) -> str | None:
    """검사 이름과 exit=를 포함한 요약 행을 반환한다. 해당 행이 없으면 None을 반환한다."""
    for ln in out.splitlines():
        if name in ln and "exit=" in ln:
            return ln
    return None


class ReleaseProfileTests(unittest.TestCase):
    """배포 파일 변경, 검사 실패, 빈 테스트 집합을 통과로 기록하지 않는다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.member = self.root / 'example.py'
        self.member.write_text('value = 1\n')
        self.manifest = self.root / 'internal_release_manifest.json'
        self.manifest.write_text(json.dumps({'files': [], 'generated_files': [
            {'path': 'example.py', 'sha256': hashlib.sha256(self.member.read_bytes()).hexdigest()}
        ]}))
        self.mod = load_runner()

    def run_profile(self, tool=None, tools=None, report=None):
        tools = [('fixture', ['fixture'])] if tools is None else tools
        with patch.object(self.mod, 'PROJECT_ROOT', self.root), \
                patch.object(self.mod, 'release_tools', return_value=tools), \
                patch.object(self.mod, 'run_tool', side_effect=tool or (
                    lambda name, command, strict: (name, 0, '', 0.0))), \
                contextlib.redirect_stdout(io.StringIO()):
            return self.mod.run_release_profile(report_path=report)

    def test_checks_generated_members_and_rejects_changed_bytes(self):
        self.assertEqual(len(self.mod.release_binding(self.root)), 64)
        self.member.write_text('value = 2\n')
        with self.assertRaisesRegex(ValueError, 'manifest'):
            self.run_profile()

    def test_member_hashing_uses_bounded_reads(self):
        content = b'fixture\x00' * (300 * 1024)
        self.member.write_bytes(content)
        self.manifest.write_text(json.dumps({'files': [
            {'path': 'example.py', 'sha256': hashlib.sha256(content).hexdigest()}]}))
        open_path = Path.open
        reads = []

        class BoundedReader(io.BytesIO):
            def read(self, size=-1):
                self_test.assertGreater(size, 0)
                self_test.assertLessEqual(size, 1024 * 1024)
                reads.append(size)
                return super().read(size)

        self_test = self

        def open_member(path, *args, **kwargs):
            if path == self.member:
                return BoundedReader(content)
            return open_path(path, *args, **kwargs)

        with patch.object(Path, 'open', open_member):
            self.assertEqual(len(self.mod.release_binding(self.root)), 64)
        self.assertGreaterEqual(len(reads), 3)

    def test_changed_candidate_during_test_is_rejected(self):
        def mutate(name, command, strict):
            self.member.write_text('changed\n')
            return name, 0, '', 0.0
        with self.assertRaisesRegex(ValueError, 'manifest'):
            self.run_profile(tool=mutate)

    def test_report_binds_manifest_and_separates_live_smoke(self):
        report = self.root / 'result.json'
        self.assertEqual(self.run_profile(report=report), 0)
        value = json.loads(report.read_text())
        self.assertTrue(value['passed'])
        self.assertEqual(value['candidate_manifest_sha256'], self.mod.release_binding(self.root))
        self.assertEqual(value['live_db_model_smoke'], 'not_run')
        with self.assertRaisesRegex(ValueError, '이미'):
            self.run_profile(report=report)

    def test_failed_or_missing_checks_block_completion(self):
        for exit_code in (1, 124, 125):
            with self.subTest(exit_code=exit_code):
                self.assertEqual(self.run_profile(tool=lambda n, c, s: (n, exit_code, '', 0.0)), 1)
        self.assertEqual(self.run_profile(tools=[]), 1)

    def test_invalid_member_paths_and_duplicates_are_rejected(self):
        digest = hashlib.sha256(self.member.read_bytes()).hexdigest()
        for paths in (['../example.py'], ['/tmp/example.py'], ['example.py', 'example.py']):
            self.manifest.write_text(json.dumps({'files': [
                {'path': path, 'sha256': digest} for path in paths]}))
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                self.mod.release_binding(self.root)

    def test_discovery_requires_at_least_one_case(self):
        command = self.mod.release_tools()[0][1]
        command[-2] = str(self.root)
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('RELEASE_TEST_COUNT=0', result.stdout)
        self.assertIn('RELEASE_TEST_DISCOVERED_COUNT=0', result.stdout)
        self.assertIn('RELEASE_TEST_EXECUTED_COUNT=0', result.stdout)
        self.assertIn('RELEASE_TEST_SKIPPED_COUNT=0', result.stdout)

    def test_procedural_checks_have_direct_execution_entries(self):
        # 이 검사는 unittest 클래스가 아니라 main()에서 판정한다.
        # discover만 사용하면 파일을 불러와도 실제 적재 경로를 검사하지 않는다.
        tools = dict(self.mod.release_tools())
        for group, filename in (
                ('qdrant_resume_cases', 'test_qdrant_resume_identity.py'),
                ('meeting_archive_cases', 'test_inner_zip_extraction.py'),
                ('meeting_transform_cases', 'test_transform_routing.py'),
                ('resident_rule_pointer_cases', 'test_check_resident_rule_pointers.py'),
                ('archive_head_cases', 'test_archive_head.py'),
                ('rar_archive_cases', 'test_rar_archive.py'),
                ('zip_names_cases', 'test_zip_names.py'),
                ('apply_base_to_ran_cases', 'test_apply_base_to_ran.py'),
                ('audit_capability_mapping_coverage_cases', 'test_audit_capability_mapping_coverage.py'),
                ('domain_utils_cases', 'test_domain_utils.py'),
                ('extract_section_domains_cases', 'test_extract_section_domains.py'),
                ('merge_wg_synonyms_cases', 'test_merge_wg_synonyms.py')):
            with self.subTest(group=group):
                command = tools[group]
                self.assertNotIn('-c', command)
                self.assertEqual(Path(command[-1]).name, filename)
                self.assertTrue(Path(command[-1]).is_file())

    def test_release_includes_source_only_provenance_and_repeated_load_regressions(self):
        tools = dict(self.mod.release_tools())
        self.assertEqual(tools['formal_units'][-2:], [
            'scripts/tsg/RAN/formal/common', 'test_*.py'])
        self.assertEqual(set(json.loads(tools['report_asset_units'][-1])),
                         {'test_report_publication', 'test_load_transaction'})
        command = tools['config_consumer_cases']
        self.assertNotIn('-c', command)
        self.assertEqual(Path(command[-1]).name, 'test_check_config_knob_liveness.py')
        self.assertTrue(Path(command[-1]).is_file())

        command = tools['cr_partial_output_units']
        self.assertEqual(command[-2:], [
            'scripts/tsg/RAN/formal/RAN4/phase-4/cr-parser',
            'test_fresh_partial_output.py'])
        self.assertTrue((PROJECT_ROOT / command[-2] / command[-1]).is_file())

    def test_release_discovers_new_formal_tests_without_a_manual_allowlist(self):
        command = dict(self.mod.release_tools())['formal_units']
        self.assertEqual(command[-1], 'test_*.py')
        command[-2] = str(self.root)
        (self.root / 'test_new_formal_contract.py').write_text(
            'import unittest\nclass NewContract(unittest.TestCase):\n'
            '    def test_required(self): self.fail("new formal contract failed")\n')
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('RELEASE_TEST_DISCOVERED_COUNT=1', result.stdout)
        self.assertIn('RELEASE_TEST_EXECUTED_COUNT=1', result.stdout)
        self.assertIn('new formal contract failed', result.stderr)

    def test_release_runs_each_archive_workgroup_and_entity_loading_regression(self):
        tools = dict(self.mod.release_tools())
        for number in range(1, 6):
            with self.subTest(wg=number):
                command = tools[f'archive_boundaries_ran{number}_units']
                self.assertIn(f"os.environ['SPECTRA_TEST_WG'] = 'RAN{number}'", command[3])
                self.assertEqual(command[-2:], [
                    'scripts/tsg/RAN/formal/RAN1/phase-0', 'test_archive_execution_boundaries.py'])
                self.assertTrue((PROJECT_ROOT / command[-2] / command[-1]).is_file())
        self.assertEqual(tools['entity_loading_units'][-1], 'test_load_feature_grounding.py')

    def test_discovery_rejects_all_skipped_and_reports_actual_execution(self):
        command = self.mod.release_tools()[0][1]
        command[-2] = str(self.root)
        fixture = self.root / 'test_fixture.py'
        skipped_case = ("import unittest\n"
                        "@unittest.skip('synthetic optional input')\n"
                        "class OptionalCase(unittest.TestCase):\n"
                        "    def test_optional(self): pass\n")
        cases = (
            ('all_skipped', skipped_case, 1, 1, 0, 1),
            ('class_setup_skipped', "import unittest\nclass OptionalCase(unittest.TestCase):\n"
             "    @classmethod\n    def setUpClass(cls): raise unittest.SkipTest('synthetic missing class input')\n"
             "    def test_optional(self): pass\n", 1, 1, 0, 1),
            ('partial_skipped', skipped_case +
             "class RequiredCase(unittest.TestCase):\n    def test_required(self): pass\n", 0, 2, 1, 1),
            ('class_setup_and_required', "import unittest\nclass OptionalCase(unittest.TestCase):\n"
             "    @classmethod\n    def setUpClass(cls): raise unittest.SkipTest('synthetic missing class input')\n"
             "    def test_optional(self): pass\n"
             "class RequiredCase(unittest.TestCase):\n    def test_required(self): pass\n", 0, 2, 1, 1),
            ('all_subtests_skipped', "import unittest\nclass OptionalCase(unittest.TestCase):\n"
             "    def test_optional(self):\n        for value in range(3):\n"
             "            with self.subTest(value=value): self.skipTest('synthetic missing subtest input')\n",
             1, 1, 0, 3),
            ('nested_subtests_skipped', "import unittest\nclass OptionalCase(unittest.TestCase):\n"
             "    def test_optional(self):\n        with self.subTest(outer=1):\n"
             "            with self.subTest(inner=1): self.skipTest('synthetic missing nested input')\n",
             1, 1, 0, 1),
            ('mixed_subtests', "import unittest\nclass RequiredCase(unittest.TestCase):\n"
             "    def test_required(self):\n        for value in range(3):\n"
             "            with self.subTest(value=value):\n"
             "                if value: self.skipTest('synthetic optional subtest')\n"
             "                self.assertEqual(value, 0)\n", 0, 1, 1, 2),
            ('all_skipped_subtests_and_required', "import unittest\nclass OptionalCase(unittest.TestCase):\n"
             "    def test_optional(self):\n        for value in range(3):\n"
             "            with self.subTest(value=value): self.skipTest('synthetic missing subtest input')\n"
             "class RequiredCase(unittest.TestCase):\n    def test_required(self): pass\n", 0, 2, 1, 3),
            ('failed_subtest', "import unittest\nclass RequiredCase(unittest.TestCase):\n"
             "    def test_required(self):\n        with self.subTest(value=1): self.fail('synthetic failure')\n",
             1, 1, 1, 0),
            ('failing', "import unittest\nclass RequiredCase(unittest.TestCase):\n"
             "    def test_required(self): self.fail('synthetic failure')\n", 1, 1, 1, 0),
        )
        for name, contents, exit_code, discovered, executed, skipped in cases:
            with self.subTest(name=name):
                fixture.write_text(contents)
                result = subprocess.run(command, capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, exit_code, result.stderr)
                for marker, count in (('DISCOVERED', discovered), ('EXECUTED', executed), ('SKIPPED', skipped)):
                    self.assertIn(f'RELEASE_TEST_{marker}_COUNT={count}', result.stdout)


def main() -> int:
    mod = load_runner()
    failures = []

    code, ran, out = run_main(mod, drift_header=False)
    if code != 0:
        failures.append(f"목록이 맞는데 종료코드 {code}")
    if "manifest_drift" in out:
        failures.append("목록이 맞는데 manifest_drift 행이 섰다")
    clean_count, out_clean = len(ran), out
    if clean_count < 30:
        failures.append(f"돈 게이트가 {clean_count}건뿐 — stub 배선이 끊겼다")
    print(f"  목록이 맞으면: 게이트 {clean_count}건 실행 · 종료코드 {code}")

    code, ran, out = run_main(mod, drift_header=True)
    if len(ran) != clean_count:
        failures.append(f"목록이 어긋나자 게이트가 {clean_count}→{len(ran)}건으로 줄었다")
    if code != 1:
        failures.append(f"목록이 어긋났는데 종료코드 {code} — blocking 이 아니다")
    if "manifest_drift" not in out:
        failures.append("목록이 어긋났는데 요약에 manifest_drift 행이 없다")
    print(f"  목록이 어긋나면: 게이트 {len(ran)}건 실행 · 종료코드 {code}")

    # 정상 실행에는 판정 없음 표시가 없어야 한다. 이후 시간 초과와 위반 발견을 구분해 확인한다.
    if "판정이 없다" in out_clean:
        failures.append("아무도 잘리지 않았는데 「판정이 없다」가 요약에 섰다 — 무조건 찍는 글자다")

    # 검사 실패에 따른 종료 코드는 --strict에서 확인한다. 기본 모드는 실패 요약만 제공한다.
    code, ran, out = run_main(mod, drift_header=False, injure="mixed", strict=True)
    cut, found = ran[0], ran[1]
    row_cut = _row(out, cut)
    row_found = _row(out, found)
    if code == 0:
        failures.append("한도에 잘린 검사가 있는데 종료코드 0 — 판정 없음을 통과로 셌다")
    if row_cut is None or "exit=124" not in row_cut:
        failures.append(f"요약에 {cut} 의 exit=124 행이 없다")
    elif "시간 초과로 검사를 완료하지 못했습니다" not in row_cut:
        failures.append(f"{cut} 은 한도에 잘렸는데 요약 행이 위반 발견과 구분되지 않는다")
    if row_found is not None and "판정이 없다" in row_found:
        failures.append(f"{found} 는 위반을 찾았는데 판정 없음으로 표시됐다")
    closing = [ln for ln in out.splitlines() if "시간 초과로 결과를 확인하지 못했습니다" in ln]
    if not closing:
        failures.append("총계 아래에 몇 건이 판정 없이 끝났는지 적는 줄이 없다")
    elif cut not in closing[-1] or found in closing[-1]:
        failures.append(f"판정 없음 줄이 지목하는 이름이 어긋난다: {closing[-1].strip()}")
    print(f"  한 건이 한도에 잘리면: {cut} 은 판정 없음 · {found} 는 위반 발견 · 종료코드 {code}")

    # 다른 위반이 없는 경우에도 시간 초과 한 건으로 종료 코드 1을 반환해야 한다.
    code, ran, out = run_main(mod, drift_header=False, injure="cut-only", strict=True)
    lone = ran[0]
    others = [ln for ln in out.splitlines() if "exit=" in ln and "exit=0" not in ln]
    if code == 0:
        failures.append(f"{lone} 만 한도에 잘렸는데 종료코드 0 — 판정 없음을 통과로 셌다")
    if len(others) != 1:
        failures.append(f"잘린 것이 하나뿐인데 실패 행이 {len(others)}건 — 사례가 흐려졌다")
    print(f"  잘린 것이 하나뿐이면: {lone} 하나로 종료코드 {code}")

    code, ran, out = run_main(mod, drift_header=False, injure="launch-only", strict=True)
    row = _row(out, ran[0])
    if code != 1 or len(ran) != clean_count or row is None or "실행 오류" not in row:
        failures.append("실행 오류 뒤 남은 도구 실행·판정 없음 표시·strict 차단이 어긋남")

    # 실제 실행 어댑터의 오류를 주입한다. 외부 프로세스나 실제 검사는 실행하지 않는다.
    for error, expected in ((OSError("fixture launcher"), 125),
                            (UnicodeDecodeError("utf8", b"\xff", 0, 1, "fixture"), 125),
                            (subprocess.TimeoutExpired(["fixture"], 1), 124)):
        with patch.object(mod, "invoke", side_effect=error), \
                contextlib.redirect_stdout(io.StringIO()):
            name, status, summary, elapsed = mod.run_tool("fixture", ["fixture"], True)
        if name != "fixture" or status != expected or elapsed < 0 or not summary:
            failures.append(f"실제 실행 어댑터 오류 변환 실패: {type(error).__name__}")
    with patch.object(mod, "invoke", side_effect=KeyboardInterrupt()), \
            contextlib.redirect_stdout(io.StringIO()):
        try:
            mod.run_tool("fixture", ["fixture"], True)
        except KeyboardInterrupt:
            pass
        else:
            failures.append("사용자 중단이 전파되지 않음")

    result = unittest.TextTestRunner(verbosity=1).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(ReleaseProfileTests))
    if not result.wasSuccessful():
        failures.append('배포 후보 검사 회귀 테스트 실패')

    if failures:
        print("\n🔴 반증됨")
        for f in failures:
            print(f"    - {f}")
        return 1
    print("\n✅ 통과 — 목록·timeout·실행 오류의 보고와 strict 차단, 사용자 중단 전파")
    return 0


if __name__ == "__main__":
    sys.exit(main())
