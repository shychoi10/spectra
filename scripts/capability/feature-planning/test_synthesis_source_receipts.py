#!/usr/bin/env python3
"""합성 입력 판본과 표시 앵커의 근거를 실제 함수로 검사한다.

Step 6 계약: 파싱한 Step 입력의 바이트·길이·해시를 함께 기록하고,
표에 표시한 각 앵커의 chunkId를 같은 행의 근거 칸에 싣는다.
실제 서비스 대신 임시 JSON과 합성 앵커를 사용한다.
"""
import ast
import hashlib
import json
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).with_name("synthesize.py")


def actual_functions(*names, **dependencies):
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"), filename=str(SOURCE))
    nodes = [node for node in tree.body
             if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in nodes} == set(names)
    namespace = {"json": json, "Path": Path, **dependencies}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), namespace)
    return namespace


class SynthesisSourceReceipts(unittest.TestCase):
    def test_step_receipt_records_the_parsed_generation_after_replacement(self):
        with tempfile.TemporaryDirectory(prefix="synthesis-receipt-") as tmp:
            root = Path(tmp)
            path = root / "step.json"
            old = '{"generation":"처음"}'.encode("utf-8")
            new = b'{"generation":"replacement with another byte length"}'
            path.write_bytes(old)
            read_bytes, read_text = Path.read_bytes, Path.read_text
            replaced = []

            def read_then_replace(p, method, *args, **kwargs):
                result = method(p, *args, **kwargs)
                if p == path and not replaced:
                    path.write_bytes(new)
                    replaced.append(True)
                return result

            ns = actual_functions("load_steps", PROJECT_ROOT=root,
                STEP_FILES={"step": (path.name, "synthetic.py")},
                BODIES_FILE="missing.json", log_dir=lambda cid: root,
                sha256_bytes=lambda raw: hashlib.sha256(raw).hexdigest(),
                sha256_file=lambda p: hashlib.sha256(read_bytes(p)).hexdigest())
            with patch.object(Path, "read_bytes", lambda p: read_then_replace(p, read_bytes)), \
                    patch.object(Path, "read_text", lambda p, *a, **k:
                                 read_then_replace(p, read_text, *a, **k)):
                result = ns["load_steps"]("synthetic")
            self.assertEqual(result["step"], json.loads(old.decode("utf-8")))
            self.assertEqual(result["sources"], [{"path": path.name,
                "bytes": len(old), "sha256": hashlib.sha256(old).hexdigest()}])
            self.assertEqual(path.read_bytes(), new)
            # 실제 render binding도 변경된 입력을 거부해야 한다.
            binding = actual_functions("render_binding", PROJECT_ROOT=root,
                sha256_file=lambda p: hashlib.sha256(p.read_bytes()).hexdigest())
            with self.assertRaisesRegex(ValueError, "Step source changed"):
                binding["render_binding"](root,
                    {"truncation": {"sources": result["sources"]}})

    def test_step_receipts_preserve_unchanged_json_and_missing_file_error(self):
        with tempfile.TemporaryDirectory(prefix="synthesis-receipt-") as tmp:
            root = Path(tmp)
            raw = b'{"kept":[1,2]}'
            (root / "step.json").write_bytes(raw)
            ns = actual_functions("load_steps", PROJECT_ROOT=root,
                STEP_FILES={"step": ("step.json", "synthetic.py")},
                BODIES_FILE="missing.json", log_dir=lambda cid: root,
                sha256_bytes=lambda data: hashlib.sha256(data).hexdigest(),
                sha256_file=lambda p: hashlib.sha256(p.read_bytes()).hexdigest())
            self.assertEqual(ns["load_steps"]("synthetic")["step"], {"kept": [1, 2]})
            (root / "step.json").unlink()
            with self.assertRaises(FileNotFoundError):
                ns["load_steps"]("synthetic")

    def test_every_displayed_impact_anchor_has_its_evidence(self):
        ns = actual_functions("_impact_rows", "_ev_cell", PENDING="pending",
            plan_doc=types.SimpleNamespace(body_citation=lambda: {"separator": " · "}),
            _owner_sort=lambda ctx, peers: sorted(peers),
            _owner_label=lambda ctx, owner: owner)
        anchors = [{"anchor": f"name{i}", "owners": ["a", "b"],
                    "chunkId": f"chunk{i}"} for i in range(5)]
        for top in (2, 4, 5):
            with self.subTest(top=top):
                result = ns["_impact_rows"]({"top": top}, anchors)
                for owner in ("a", "b"):
                    row, = result[owner]
                    self.assertEqual(row[1], 5)
                    self.assertEqual(row[3], " · ".join(f"`chunk{i}`" for i in range(top)))
                    for i in range(5):
                        self.assertEqual(f"`name{i}`" in row[2], i < top)


if __name__ == "__main__":
    unittest.main()
