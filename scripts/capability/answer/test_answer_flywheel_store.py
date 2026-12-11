#!/usr/bin/env python3
"""test_answer_flywheel_store.py — declaration coverage with synthetic lesson documents.

Spec: docs/capability/answer/flywheel/lessons/README.md.
Ontology: collection counts and cycle declarations.
Cycle: validate declared totals against synthetic measured populations.
배경: 선언이 없는 저장소가 정합 검사에 통과하는 회귀를 검사한다.
사용: python3 -B -m unittest scripts.capability.answer.test_answer_flywheel_store.
LLM 호출: 0건. Execute current production dig/main AST functions with a mocked
loader; module imports and actual lesson-store reads stay outside this boundary.
"""
import ast
import contextlib
import copy
import io
from pathlib import Path
import unittest


PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


class DeclarationCoverageTests(unittest.TestCase):
    def setUp(self):
        self.source = PROJECT_ROOT / "scripts/capability/answer/check_answer_flywheel_store.py"
        tree = ast.parse(self.source.read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and n.name in ("dig", "main")]
        constants = {}
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id in ("COLLECTIONS", "DECLARATIONS"):
                        constants[target.id] = ast.literal_eval(node.value)
        self.docs = {
            "taxonomy.yaml": {"categories": []},
            "patterns.yaml": {"patterns": []},
            "fix_recipes.yaml": {"recipes": []},
            "antipatterns.yaml": {"antipatterns": []},
            "stats.yaml": {},
        }
        self.ns = {**constants, "load": lambda name: copy.deepcopy(self.docs[name])}
        self.assertEqual({n.name for n in nodes}, {"dig", "main"})
        isolated = ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[]))
        exec(compile(isolated, str(self.source), "exec"), self.ns)

    def run_main(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = self.ns["main"]()
        return code, output.getvalue()

    def test_no_declarations_cannot_pass(self):
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("대조할 총계 선언이 없어", text)
        self.assertNotIn("✅ 총계 정합", text)

    def test_matching_declared_counts_still_pass(self):
        self.docs["patterns.yaml"] = {"patterns": [{"id": "synthetic-pattern"}],
                                      "total_patterns": 1}
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("대조한 선언 1건", text)
        self.assertIn("✅ 총계 정합", text)

    def test_mismatched_count_still_fails(self):
        self.docs["taxonomy.yaml"]["total_categories"] = 1
        code, text = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("불일치 1건", text)

    def test_only_cycle_declarations_still_pass_when_matching(self):
        self.docs["stats.yaml"] = {
            "cumulative": {"total_cycles": 3, "numbered_cycles": 1,
                           "out_of_cycle_batches": 2},
            "cycles": [{"id": "cycle-synthetic"}, {"id": "other-synthetic"}],
        }
        code, text = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("대조한 선언 2건", text)

    def test_non_integer_and_negative_counts_cannot_match_by_coercion(self):
        self.docs["patterns.yaml"]["patterns"] = [{"id": "fixture"}]
        for declared in (True, 1.0, "1", -1):
            with self.subTest(declared=declared):
                self.docs["patterns.yaml"]["total_patterns"] = declared
                self.assertEqual(self.run_main()[0], 1)

    def test_malformed_documents_and_cycle_containers_fail_without_crashing(self):
        original = copy.deepcopy(self.docs)
        for name, doc in (("taxonomy.yaml", []),
                          ("stats.yaml", {"cumulative": []}),
                          ("stats.yaml", {"cycles": None}),
                          ("stats.yaml", {"cycles": [None]}),
                          ("stats.yaml", {"cycles": [{"id": True}]}),
                          ("stats.yaml", {"cycles": [{"id": " "}]})):
            with self.subTest(name=name, doc=doc):
                self.docs = copy.deepcopy(original)
                self.docs[name] = doc
                self.assertEqual(self.run_main()[0], 1)

    def test_cycle_totals_require_both_valid_operands(self):
        for cumulative in ({"total_cycles": 0},
                           {"total_cycles": 1, "numbered_cycles": 1},
                           {"total_cycles": 1, "numbered_cycles": True, "out_of_cycle_batches": 0},
                           {"total_cycles": 1, "numbered_cycles": 1, "out_of_cycle_batches": -1},
                           {"total_cycles": 1.0, "numbered_cycles": 1, "out_of_cycle_batches": 0}):
            with self.subTest(cumulative=cumulative):
                self.docs["stats.yaml"] = {"cumulative": cumulative, "cycles": [{"id": "cycle-fixture"}]}
                self.assertEqual(self.run_main()[0], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
