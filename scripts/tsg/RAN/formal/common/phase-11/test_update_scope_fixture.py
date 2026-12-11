#!/usr/bin/env python3
"""test_update_scope_fixture.py — 갱신 합성 검사의 범위 입력 격리와 복원을 검증한다.

Spec: full·bounded TS/TR·TDoc 설치에서 동일한 단위 검사 fixture를 사용한다.
Ontology: 실제 범위 리더·적재 가드를 보존하고 설치 scope 파일의 바이트를 유지한다.
Cycle: 합성 설치 범위 → 임시 full 범위 → 원래 bounded 가드 복원.
배경: 설치된 범위가 임베딩·수집·사전 검사 회귀의 기대 경로를 바꾸면 안 된다.
사용: python3 -B -m unittest discover -s scripts/tsg/RAN/formal/common/phase-11 -p test_update_scope_fixture.py
LLM·네트워크·DB·모델 호출: 없음. 임시 범위 JSON만 사용한다.
"""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(Path(__file__).resolve().parents[1]),
               str(Path(__file__).resolve().parent),
               str(ROOT / "scripts/common/bootstrap")]
from update_scope_fixture import full_update_scope, install_full_update_scope
from common import operation_targets
from bounded_scope import selection_from_options
from phase11_collection import bounded_update_scope as collection_scope


def host_scope(kind):
    if kind in {"missing", "full"}:
        return None if kind == "missing" else {"build_mode": "full"}
    requested = {"RAN2": [115, 115] if kind == "tdoc" else None}
    base = {"wgs": ["RAN2"], "requested": requested, "full": False,
            "company_min_tdocs": 10, "meetings": {}, "written": {}}
    if kind == "tdoc":
        base["meetings"] = {"RAN2": ["TSGR2_115"]}
        options = {"data_kinds": ["tdoc"]}
    else:
        documents = {"TS": ["RAN2:TS:38.314:18"],
                     "TR": ["RAN2:TR:38.822:15"],
                     "mixed": ["RAN2:TS:38.314:18", "RAN2:TR:38.822:15"]}
        options = {"documents": documents[kind]}
    return {**base, **selection_from_options(build_mode="bounded", wgs=base["wgs"],
                                             requested=requested, **options)}


class UpdateScopeFixtureTests(unittest.TestCase):
    def test_full_fixture_is_independent_of_installed_scope_and_keeps_guards(self):
        original_axis = operation_targets.axis
        original_root = original_axis.PROJECT_ROOT
        before_path = sys.path[:]
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before_path))
        for kind in ("missing", "full", "TS", "TR", "mixed", "tdoc"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                path = root / "logs/common/bootstrap/scope.json"
                scope = host_scope(kind)
                if scope is not None:
                    path.parent.mkdir(parents=True)
                    path.write_text(json.dumps(scope), encoding="utf-8")
                before = path.read_bytes() if path.exists() else None
                host_axis = SimpleNamespace(**vars(original_axis))
                host_axis.PROJECT_ROOT = root
                expected = scope if kind not in {"missing", "full"} else None
                with patch.object(operation_targets, "axis", host_axis):
                    self.assertEqual(operation_targets.bounded_update_scope(), expected)
                    with full_update_scope() as fixture_root:
                        self.assertNotEqual(fixture_root, root)
                        self.assertFalse((fixture_root / "logs/common/bootstrap/scope.json").exists())
                        self.assertIs(operation_targets.axis.bolt_uri, original_axis.bolt_uri)
                        self.assertEqual(original_axis.PROJECT_ROOT, original_root)
                        self.assertIsNone(operation_targets.bounded_update_scope())
                        self.assertIsNone(collection_scope())
                        self.assertEqual(operation_targets.phase10_target_errors(object(), (1,)), [])
                        self.assertEqual(operation_targets.phase11_target_errors(object(), "ts", 0), [])
                    self.assertIs(operation_targets.axis, host_axis)
                    self.assertEqual(operation_targets.bounded_update_scope(), expected)
                    if expected is not None:
                        self.assertTrue(operation_targets.phase10_target_errors(object(), (1,)))
                        self.assertTrue(operation_targets.phase11_target_errors(
                            SimpleNamespace(wg_name="RAN2"), "ts", 0, ["38.314"]))
                self.assertEqual(path.read_bytes() if path.exists() else None, before)
        self.assertIs(operation_targets.axis, original_axis)

    def test_testcase_cleanup_restores_scope_after_failure(self):
        original_axis = operation_targets.axis
        case = unittest.TestCase()
        with self.assertRaisesRegex(RuntimeError, "synthetic interruption"):
            try:
                root = install_full_update_scope(case)
                self.assertEqual(operation_targets.axis.PROJECT_ROOT, root)
                self.assertIsNone(collection_scope())
                raise RuntimeError("synthetic interruption")
            finally:
                case.doCleanups()
        self.assertIs(operation_targets.axis, original_axis)
        self.assertFalse(root.exists())


if __name__ == "__main__":
    unittest.main()
