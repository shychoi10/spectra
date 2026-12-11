#!/usr/bin/env python3
"""Spec: E-4 append-only ratification; Ontology: per-WG contract sections; Cycle: resume.
배경: 동시 비준과 쓰기 실패가 기존 계약을 보존하는지 검증한다.
사용: python3 -B scripts/tsg/RAN/email/common/phase-4/test_ratification_history.py
LLM 호출: 0. 임시 계약 파일만 사용한다.
"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import scope_contract as contract


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "contract.json"
        self.path.write_text(json.dumps({"wg": "RAN1", "ratifications": []}))
        self.path.chmod(0o640)

    def append(self, n):
        return contract.append_ratification("RAN1", {"s": {"n": n}}, ratified_run=str(n),
            basis="offline fixture", provenance={}, path=self.path)

    def test_concurrent_append_keeps_every_entry_once(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(self.append, range(24)))
        rows = json.loads(self.path.read_text())["ratifications"]
        self.assertEqual([r["seq"] for r in rows], list(range(1, 25)))
        self.assertEqual({r["ratified_run"] for r in rows}, {str(n) for n in range(24)})
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)

    def test_stale_comparison_cannot_commit_misleading_previous_provenance(self):
        self.append(0)
        original = contract.current
        changed = False
        def race(*args, **kwargs):
            nonlocal changed
            result = original(*args, **kwargs)
            if not changed:
                changed = True
                self.append(99)
            return result
        with patch.object(contract, "current", race), self.assertRaises(SystemExit):
            contract.ratify("RAN1", {"s": {"n": 2}}, script="fixture", kind="fixture",
                basis="fixture", ratified_run="stale", path=self.path)
        rows = json.loads(self.path.read_text())["ratifications"]
        self.assertEqual([r["ratified_run"] for r in rows], ["0", "99"])

    def test_replace_failure_keeps_previous_bytes_and_cleans_temp(self):
        before = self.path.read_bytes()
        with patch.object(contract.os, "replace", side_effect=OSError("fixture replace failure")), self.assertRaises(OSError):
            self.append(1)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.glob(".contract-*")), [])


if __name__ == "__main__":
    unittest.main()
