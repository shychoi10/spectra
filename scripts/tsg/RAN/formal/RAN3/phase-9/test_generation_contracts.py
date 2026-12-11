"""Offline checks for TR identity admission, search verdicts, and atomic output."""
import ast
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent


def actual(relative, names, env):
    path = HERE / relative
    nodes = [node for node in ast.parse(path.read_text()).body
             if getattr(node, "name", "") in names]
    exec(compile(ast.Module(nodes, []), str(path), "exec"), env)
    return env


class GenerationContracts(unittest.TestCase):
    def test_identity_admission_rejects_blank_duplicate_and_hash_collision(self):
        env = actual("qdrant/01_load_qdrant.py", {"generate_point_id", "_accept_chunks"},
                     dict(hashlib=hashlib))
        accept = env["_accept_chunks"]
        for identities in ([" "], ["x", "x"]):
            with self.subTest(identities=identities), self.assertRaises(ValueError):
                accept([dict(chunkId=value, trNumber="38.900", text="") for value in identities])
        env["generate_point_id"] = lambda identity: 1
        with self.assertRaises(ValueError):
            accept([dict(chunkId=value, trNumber="38.900", text="") for value in ("x", "y")])

    def test_search_verdicts_respect_section_boundaries_and_labels(self):
        evaluate = actual("validation/01_validate_search.py", {"evaluate_cq"},
                          dict(math=math))["evaluate_cq"]
        results = [dict(trSectionId="38.900-5.10", score=.8)]
        self.assertEqual(evaluate(dict(expected_sections=["38.900-5.1"]), results)["status"], "FAIL")
        self.assertEqual(evaluate(dict(expected_sections=["38.900-5"]), results)["status"], "PASS")
        for mode in ("prefix", "exact_any", "noise_check"):
            with self.subTest(mode=mode):
                self.assertEqual(evaluate(dict(match_mode=mode), results)["status"], "UNVERIFIED_LABELS")
        with self.assertRaises(ValueError):
            evaluate({}, [dict(trSectionId="38.900-5", score=float("nan"))])

    def test_interrupted_json_write_preserves_previous_generation(self):
        class InterruptedJSON:
            @staticmethod
            def dump(data, stream, **kwargs):
                stream.write("partial")
                raise KeyboardInterrupt()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dest = root / "38.900" / "chunks.json"
            dest.parent.mkdir()
            dest.write_text("previous")
            env = actual("tr-parser/01_parse_tr_chunks.py", {"save_chunks"},
                         dict(Path=Path, datetime=datetime, tempfile=tempfile, OUTPUT_DIR=root,
                              json=InterruptedJSON))
            with self.assertRaises(KeyboardInterrupt):
                env["save_chunks"]([], {}, "38.900")
            self.assertEqual(dest.read_text(), "previous")
            self.assertEqual(list(dest.parent.iterdir()), [dest])
            env["json"] = json
            env["save_chunks"]([], {}, "38.900")
            self.assertEqual(json.loads(dest.read_text())["chunks"], [])
            self.assertEqual(list(dest.parent.iterdir()), [dest])


if __name__ == "__main__":
    unittest.main()
