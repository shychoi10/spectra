"""Meeting updates reuse the initial Company threshold before collecting data."""
import ast
import json
import logging
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT / "scripts/common"))
from common.company_scope import recorded_company_min_tdocs


def production(wg, root):
    path = ROOT / f"scripts/tsg/RAN/formal/{wg}/phase-10/pipelines/meeting_pipeline.py"
    cls = next(node for node in ast.parse(path.read_text()).body
               if isinstance(node, ast.ClassDef) and node.name == "MeetingPipeline")
    cls.body = [node for node in cls.body if isinstance(node, ast.FunctionDef)
                and node.name in {"_task_2_kg_tdoc", "validate"}]
    env = dict(Path=Path, PROJECT_ROOT=root, logger=logging.getLogger("scope-test"),
               recorded_company_min_tdocs=recorded_company_min_tdocs)
    exec(compile(ast.Module([cls], []), str(path), "exec"), env)
    pipeline = env["MeetingPipeline"]()
    pipeline._meeting_id = f"{wg}#123"
    pipeline._config = SimpleNamespace(wg=wg)
    return pipeline


class CompanyScope(unittest.TestCase):
    def test_all_wgs_forward_recorded_value_and_reject_bad_value_before_collection(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            scope = root / "logs/common/bootstrap/scope.json"
            scope.parent.mkdir(parents=True)
            for wg in (f"RAN{i}" for i in range(1, 6)):
                pipeline = production(wg, root)
                calls = []
                pipeline._run_script = lambda path, args=None, **kwargs: calls.append((path.name, args)) or {}
                for value in (None, 1, 10):
                    if value is None:
                        scope.unlink(missing_ok=True)
                    else:
                        scope.write_text(json.dumps({"company_min_tdocs": value}))
                    calls.clear()
                    self.assertEqual(pipeline._task_2_kg_tdoc(), {})
                    self.assertEqual(calls[0], ("01_company_normalization.py",
                        ["--min-company-tdocs", str(value if value is not None else 10)]))
                for value in (0, -1, True, "1", 1.5, None):
                    scope.write_text(json.dumps({"company_min_tdocs": value}))
                    with self.subTest(wg=wg, value=value):
                        ok, reason = pipeline.validate(tasks=(1, 2, 3, 4))
                        self.assertFalse(ok)
                        self.assertIn("회사 구축 범위 오류", reason)
                for text in ("[]", "null", "{broken"):
                    scope.write_text(text)
                    self.assertFalse(pipeline.validate(tasks=(1, 2))[0])


if __name__ == "__main__":
    unittest.main()
