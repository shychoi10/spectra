#!/usr/bin/env python3
"""test_tdoc_identifier_hygiene.py — 식별자 검사의 실제 관측과 빈 대상을 구분한다.

Spec: check_tdoc_identifier_hygiene의 대상·정규화 계약.
Cycle: 합성 파싱 트리 → 읽기 전용 검사.
LLM 호출: 없음. 임시 디렉터리만 사용한다.
"""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("identifier_gate_fixture", HERE / "check_tdoc_identifier_hygiene.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class ObservationTests(unittest.TestCase):
    def test_empty_and_unidentified_trees_do_not_pass(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name)
            self.assertTrue(gate.scan(base)[0])
            path = base / "RAN1/RAN1#123/R1-2600001/chunks.json"
            path.parent.mkdir(parents=True)
            for chunks in ([], [{}]):
                path.write_text(json.dumps({"tdocNumber": "R1-2600001", "chunks": chunks}))
                bad, docs, ids = gate.scan(base)
                self.assertTrue(bad)
                self.assertEqual((docs, ids), (1, 0))

    def test_actual_valid_and_noncanonical_identifiers_are_distinguished(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name) / "RAN1/RAN1#123/R1-2600001/chunks.json"
            path.parent.mkdir(parents=True)
            for number, valid in (("R1-2600001", True), ("r1-2600001", False)):
                path.write_text(json.dumps({"tdocNumber": number,
                    "chunks": [{"chunkId": number + "-000"}]}))
                bad, docs, ids = gate.scan(Path(name))
                self.assertEqual(not bad, valid)
                self.assertEqual((docs, ids), (1, 1))


if __name__ == "__main__":
    unittest.main()
