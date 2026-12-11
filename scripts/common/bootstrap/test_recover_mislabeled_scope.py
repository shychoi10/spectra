#!/usr/bin/env python3
"""압축 회수의 구축 범위와 독립 전체 조사 호환성을 임시 파일로 확인한다.

Spec: prepare_scope.py 의 선택 WG/회의 및 TS·TR·CR·메일 WG 전체 계약.
Ontology: 압축 분류·회수 판정과 CQ/schema 는 변경하지 않는다.
Cycle: source 열람과 derived 쓰기 전에 범위 경로를 확인한다.
사용: python3 -B -m unittest discover -s scripts/common/bootstrap -p test_recover_mislabeled_scope.py -v
실데이터·DB·네트워크·7z 호출 없음.
"""
from contextlib import ExitStack, redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "data-integrity/recover_mislabeled_archives.py"
SPEC = importlib.util.spec_from_file_location("recover_mislabeled_scope_tested", MODULE_PATH)
recovery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(recovery)


class RecoveryScopeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="spectra-recovery-scope-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(recovery, "PROJECT_ROOT", self.root))
        stack.enter_context(patch.object(recovery, "CORPUS", recovery.axis.tree_root("corpus", root=self.root)))
        self.scope_file = self.root / "logs/common/bootstrap/scope.json"
        self.source = self.source_root("RAN1", "meetings")
        self.seed = self.source / "meeting_list.txt"
        self.seed.parent.mkdir(parents=True)
        self.seed.write_text("TSGR1_122b\n", encoding="utf-8")
        self.scope = {"wgs": ["RAN1"], "requested": {"RAN1": [122, 122]},
                      "full": False, "meetings": {"RAN1": ["TSGR1_122b"]},
                      "written": {self.seed.relative_to(self.root).as_posix():
                                  hashlib.sha256(self.seed.read_bytes()).hexdigest()}}
        self.write_scope()
        self.selected = [self.put(self.source / "TSGR1_122b/Docs/selected.zip")]
        for kind in ("TS", "TR", "change-requests"):
            self.selected.append(self.put(self.source_root("RAN1", kind) / "Rel-19/a.zip"))
        self.selected.append(self.put(self.source_root("RAN1", None, track="email") / "older/a.zip"))
        self.outside = [self.put(self.source / "TSGR1_121/Docs/outside.zip"),
                        self.put(self.source_root("RAN2", "meetings") / "TSGR2_122/Docs/outside.zip"),
                        self.put(self.source_root("RAN2", "TS") / "Rel-19/outside.zip")]

    def source_root(self, wg, kind, track="formal"):
        return recovery.axis.tree_path("corpus", wg=wg, doc_type=kind, track=track,
                                       slot="source", root=self.root)

    def put(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(path.relative_to(self.root).as_posix().encode("utf-8"))
        return path

    def write_scope(self):
        self.scope_file.parent.mkdir(parents=True, exist_ok=True)
        self.scope_file.write_text(json.dumps(self.scope), encoding="utf-8")

    def classified(self, **kwargs):
        with patch.object(recovery, "downstream_reads", return_value=(False, False)) as reader, \
                patch.object(recovery, "archive_state", return_value=("회수가능", 1)):
            result = recovery.survey(**kwargs)
        return result, {call.args[0] for call in reader.call_args_list}

    def test_selected_meeting_and_whole_selected_wg_other_types_only(self):
        # 선택 밖 폴더를 열거하지 않아야 한다. 그 안의 symlink 도 읽을 필요가 없다.
        (self.source / "TSGR1_121/Docs/irrelevant.zip").symlink_to(self.outside[1])
        result, read = self.classified(scope_file=self.scope_file)
        self.assertEqual(read, set(self.selected))
        self.assertEqual(result["scanned"], len(self.selected))
        self.assertEqual(set(result), {"scanned", *recovery.SURVEY_BUCKETS})

    def test_apply_neither_reads_nor_changes_outside_archives(self):
        before = {path: (path.read_bytes(), path.stat()) for path in self.outside}

        def extract(argv, **kwargs):
            self.assertIn(Path(argv[-1]), self.selected)
            target = Path(next(arg[2:] for arg in argv if arg.startswith("-o")))
            (target / "recovered.txt").write_bytes(b"fixture")
            return subprocess.CompletedProcess(argv, 0)

        with patch.object(recovery, "downstream_reads", return_value=(False, False)) as reader, \
                patch.object(recovery, "archive_state", return_value=("회수가능", 1)), \
                patch.object(recovery.subprocess, "run", side_effect=extract), \
                patch("sys.argv", [str(MODULE_PATH), "--apply", "--scope-file", str(self.scope_file)]), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(recovery.main(), 0)
        self.assertEqual({call.args[0] for call in reader.call_args_list}, set(self.selected))
        for path, (data, stat) in before.items():
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(path.stat().st_mtime_ns, stat.st_mtime_ns)
            self.assertFalse(recovery.derived_dir_for(path).exists())
        self.assertTrue(all((recovery.derived_dir_for(path) / "recovered.txt").is_file()
                            for path in self.selected))

    def test_unscoped_survey_still_scans_all_source_archives(self):
        result, read = self.classified()
        self.assertEqual(read, set(self.selected + self.outside))
        self.assertEqual(result["scanned"], len(read))

    def assert_refused_before_read(self):
        with patch.object(recovery, "downstream_reads") as reader:
            with self.assertRaises((ValueError, OSError)):
                recovery.survey(scope_file=self.scope_file)
            reader.assert_not_called()
        self.assertFalse(any(recovery.CORPUS.rglob("recovered.txt")))

    def test_invalid_scope_and_outside_wg_are_refused(self):
        original = json.loads(self.scope_file.read_text())
        for mutate in (lambda scope: scope.update(wgs=[]),
                       lambda scope: scope.update(wgs=["RAN9"]),
                       lambda scope: scope.update(wgs=["RAN1", "RAN1"]),
                       lambda scope: scope["meetings"].update(RAN2=["TSGR2_122"]),
                       lambda scope: scope.update(meetings={"RAN1": ["TSGR2_122"]}),
                       lambda scope: scope.pop("written")):
            with self.subTest(mutate=mutate):
                self.scope = json.loads(json.dumps(original))
                mutate(self.scope)
                self.write_scope()
                self.assert_refused_before_read()

    def test_traversal_and_malformed_meeting_names_are_refused(self):
        for name in ("../TSGR1_122b", "/TSGR1_122b", "TSGR1_122b/../TSGR1_121",
                     "TSGR1_122b\\Docs", "TSGR1_122b\n"):
            with self.subTest(name=name):
                self.scope["meetings"]["RAN1"] = [name]
                self.write_scope()
                self.assert_refused_before_read()

    def test_seed_content_or_recorded_hash_drift_is_refused(self):
        self.seed.write_text("TSGR1_121\n")
        self.assert_refused_before_read()
        self.seed.write_text("TSGR1_122b\n")
        self.scope["written"][self.seed.relative_to(self.root).as_posix()] = "0" * 64
        self.write_scope()
        self.assert_refused_before_read()

    def test_preexisting_equivalent_seed_without_written_row_is_supported(self):
        self.seed.write_bytes(b"RAN1 meetings\r\n== list ==\r\nSource: fixture\r\n"
                              b"  TSGR1_122b  \r\nTotal: 1\r\n")
        self.scope["written"] = {}
        self.write_scope()
        result, read = self.classified(scope_file=self.scope_file)
        self.assertEqual(read, set(self.selected))
        self.assertEqual(result["scanned"], len(self.selected))

    def test_symlink_in_selected_source_is_refused_before_any_archive_read(self):
        (self.selected[-1].parent / "zz-link.zip").symlink_to(self.outside[0])
        self.assert_refused_before_read()

    def test_symlink_in_derived_ancestor_is_refused(self):
        derived = self.source.parent / "derived"
        derived.symlink_to(self.outside[0].parent, target_is_directory=True)
        self.assert_refused_before_read()

    def test_scope_file_symlink_and_traversal_are_refused(self):
        actual = self.scope_file.with_name("actual.json")
        self.scope_file.rename(actual)
        self.scope_file.symlink_to(actual)
        self.assert_refused_before_read()
        self.scope_file.unlink()
        self.scope_file = actual.parent / "unused/../actual.json"
        self.assert_refused_before_read()

    def test_cli_invalid_scope_writes_neither_output_nor_derived(self):
        self.scope["wgs"] = ["RAN2"]
        self.write_scope()
        ledger = self.root / "ledger.tsv"
        with patch("sys.argv", [str(MODULE_PATH), "--apply", "--scope-file", str(self.scope_file),
                                "--ledger", str(ledger)]), redirect_stderr(io.StringIO()):
            self.assertEqual(recovery.main(), 1)
        self.assertFalse(ledger.exists())
        self.assertFalse(any(recovery.CORPUS.rglob("recovered.txt")))

    def test_both_common_stages_pass_the_scope_file(self):
        import stage_graph as sg
        wanted = {"p0.extract.mislabeled", "email.p0.extract_mislabeled"}
        steps = [step for step in sg.expand(sg.load()) if step.stage_id in wanted]
        self.assertEqual({step.stage_id for step in steps}, wanted)
        for step in steps:
            self.assertEqual(step.argv, ["--apply", "--scope-file", "logs/common/bootstrap/scope.json"])


if __name__ == "__main__":
    unittest.main()
