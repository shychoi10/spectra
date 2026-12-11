#!/usr/bin/env python3
"""check_parsed_content_legibility.py 반증 시험.

합성 저장소 트리에서 오류 입력은 실패하고 정상 입력은 통과하는지 확인한다.
통과만 확인하면 실제로 아무것도 검사하지 않는 게이트도 통과할 수 있다.

사용: python3 test_check_parsed_content_legibility.py
"""
from __future__ import annotations

import json
import contextlib
import importlib.util
import io
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_parsed_content_legibility.py"

LEDGER_REL = "logs/common/data-axis-restructure/unconvertible_doc.tsv"
DOCS_REL = "data/corpus/tsg/RAN/formal/meetings/{wg}/derived/{folder}/Docs/{tdoc}"
PARSED_REL = "vectordb/parsed/tdocs/{wg}/{meeting}/{tdoc}"

# 코퍼스 문자군 밖 — 포장된 바이트를 UTF-16 으로 읽었을 때의 모습.
GARBLED = "".join(chr(0x4E00 + (i * 37) % 0x4000) for i in range(400))
# 정상 영문 본문.
PROSE = ("The UE shall report CSI according to the configured reporting setting. " * 6)
# CJK 구두점이 섞인 정상 문서 — 코퍼스 실측에서 문자군 점수가 가장 낮았던 집단에 해당한다.
MIXED = ("".join("Section text ｜｜｜｜｜" for _ in range(20)))


def write_doc(root: Path, wg: str, folder: str, tdoc: str, names: list[str]) -> Path:
    d = root / DOCS_REL.format(wg=wg, folder=folder, tdoc=tdoc)
    d.mkdir(parents=True, exist_ok=True)
    for n in names:
        (d / n).write_bytes(b"\x00" * 64)
    return d


def write_parsed(root: Path, wg: str, meeting: str, tdoc: str, *bodies: str) -> Path:
    d = root / PARSED_REL.format(wg=wg, meeting=meeting, tdoc=tdoc)
    d.mkdir(parents=True, exist_ok=True)
    (d / "chunks.json").write_text(json.dumps(
        {"tdocNumber": tdoc,
         "chunks": [{"chunkId": f"{tdoc}-{i:03d}", "content": b} for i, b in enumerate(bodies)]},
        ensure_ascii=False), encoding="utf-8")
    return d


def write_ledger(root: Path, rows: list[tuple[str, str, str]]) -> None:
    p = root / LEDGER_REL
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = ["증상\t원인\t경로\t바이트"]
    for 증상, 원인, 경로 in rows:
        lines.append(f"{증상}\t{원인}\t{경로}\t100")
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build(tmp: Path, case: str) -> Path:
    root = tmp / case
    (root / ".git").mkdir(parents=True)
    write_ledger(root, [])
    # 어느 경우에도 정상 문서 하나는 트리에 있다 — 검사가 대상을 실제로 잡는지 본다.
    write_parsed(root, "RAN1", "RAN1#100", "R1-2000001", PROSE)

    if case == "clean":
        pass
    elif case == "ledger_bound_has_parse":
        d = write_doc(root, "RAN2", "TSGR2_103", "R2-1813423", ["R2-1813423.doc"])
        write_ledger(root, [("본문 스트림 없음", "DRM 포장",
                             (d / "R2-1813423.doc").relative_to(root).as_posix())])
        # 문자군 검사로는 실패하지 않도록 정상 산문을 사용한다.
        # 이를 통해 원장에 기재된 문서의 파싱 산출물 검사가 작동하는지 확인한다.
        write_parsed(root, "RAN2", "RAN2#103", "R2-1813423", PROSE)
    elif case == "ledger_has_readable_sibling":
        d = write_doc(root, "RAN4", "TSGR4_79", "R4-163858",
                      ["R4-163858.doc", "R4-163858.docx"])
        write_ledger(root, [("본문 스트림 없음", "DRM 포장",
                             (d / "R4-163858.doc").relative_to(root).as_posix())])
        write_parsed(root, "RAN4", "RAN4#79", "R4-163858", PROSE)
    elif case == "unlisted_garbled":
        write_parsed(root, "RAN3", "RAN3#102", "R3-186571", GARBLED)
    elif case == "mixed_script_ok":
        write_parsed(root, "RAN5", "RAN5#110", "R5-260001", MIXED)
    elif case == "partly_garbled":
        # 정상 청크와 깨진 청크를 한 문서에 둔다. 문서 단위로 합쳐 측정하면
        # 오류 비율이 낮아져 통과하므로, 청크 단위로 검사하는지 확인한다.
        write_parsed(root, "RAN3", "RAN3#102", "R3-186574", PROSE * 3, GARBLED)
    elif case == "short_body_skipped":
        write_parsed(root, "RAN5", "RAN5#110", "R5-260002", GARBLED[:50])
    elif case in ("empty_tree", "only_short_body"):
        (root / PARSED_REL.format(wg="RAN1", meeting="RAN1#100", tdoc="R1-2000001") / "chunks.json").unlink()
        if case == "only_short_body":
            write_parsed(root, "RAN1", "RAN1#100", "R1-2000001", PROSE[:50])
    else:
        raise AssertionError(case)
    return root


CASES = [
    ("clean", 0, "깨끗한 트리"),
    ("ledger_bound_has_parse", 1, "원장 기재 ∧ 읽히는 형제 없음 ∧ 파싱 산출 있음"),
    ("ledger_has_readable_sibling", 0, "원장 기재이나 .docx 형제가 있다"),
    ("unlisted_garbled", 1, "원장에 없어도 본문이 문자군 밖"),
    ("mixed_script_ok", 0, "CJK 구두점 섞인 정상 문서"),
    ("partly_garbled", 1, "한 문서에 깨진 청크가 섞여 있다"),
    ("short_body_skipped", 0, "200자 미만 본문은 재지 않는다"),
    ("empty_tree", 1, "빈 파싱 트리는 측정 대상 부족"),
    ("only_short_body", 1, "짧은 본문만 있으면 문자군 무판정"),
]


class LegibilityBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def denied(*args, **kwargs):
            raise AssertionError("network denied")
        for target in (patch.object(socket.socket, 'connect', denied),
                       patch.object(socket, 'create_connection', denied)):
            target.start()
            cls.addClassCleanup(target.stop)
        spec = importlib.util.spec_from_file_location('legibility_boundary', GATE)
        cls.gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.gate)

    def run_gate(self, root, *arguments):
        with patch.object(sys, 'argv', ['check', '--root', str(root), *arguments]), \
                contextlib.redirect_stdout(io.StringIO()):
            return self.gate.main()

    def test_malformed_chunk_cannot_hide_beside_healthy_document(self):
        with tempfile.TemporaryDirectory() as name:
            root = build(Path(name), 'clean')
            bad = write_parsed(root, 'RAN2', 'RAN2#1', 'R2-1', PROSE) / 'chunks.json'
            good = bad.read_bytes()
            for value in (b'{}', b'{"chunks":{}}', b'{"chunks":[1]}',
                          b'{"chunks":[{"content":true}]}',
                          b'{"chunks":[{"text":12}]}', b'\xff', b'broken'):
                with self.subTest(value=value):
                    bad.write_bytes(value)
                    self.assertEqual(self.run_gate(root), 1)
                    self.assertEqual(bad.read_bytes(), value)
                    bad.write_bytes(good)
                    self.assertEqual(self.run_gate(root), 0)
            # A legacy list and an image-only empty body retain their valid shape.
            for value in ([{'text': PROSE}], {'chunks': [{'content': None}, {'content': ''}]}):
                bad.write_text(json.dumps(value))
                self.assertEqual(self.run_gate(root), 0)

    def test_inventory_read_failures_and_interruptions_remain_visible(self):
        with tempfile.TemporaryDirectory() as name:
            root = build(Path(name), 'clean')
            bad = write_parsed(root, 'RAN2', 'RAN2#1', 'R2-1', PROSE) / 'chunks.json'
            real_iter, real_read = Path.iterdir, Path.read_text
            for boundary in ('inventory', 'content'):
                for error in (PermissionError, KeyboardInterrupt):
                    def inventory(path):
                        if path == bad.parent.parent:
                            raise error('synthetic unreadable nested directory')
                        return real_iter(path)
                    def read(path, *args, **kwargs):
                        if path == bad:
                            raise error('synthetic unreadable chunks file')
                        return real_read(path, *args, **kwargs)
                    target = patch.object(Path, 'iterdir', inventory) if boundary == 'inventory' else patch.object(Path, 'read_text', read)
                    with self.subTest(boundary=boundary, error=error), target:
                        if error is KeyboardInterrupt:
                            with self.assertRaises(KeyboardInterrupt):
                                self.run_gate(root)
                        else:
                            self.assertEqual(self.run_gate(root), 1)
                    self.assertEqual(self.run_gate(root), 0)

    def test_ledger_shape_and_readable_sibling_file_contract(self):
        with tempfile.TemporaryDirectory() as name:
            root = build(Path(name), 'ledger_bound_has_parse')
            ledger = root / LEDGER_REL
            old = ledger.read_bytes()
            for bad in (b'', b'wrong_header\nignored\n',
                        '경로\t경로\nx\ty\n'.encode(), '경로\t원인\n\tx\n'.encode(),
                        '경로\nx\ty\n'.encode(), b'\xff'):
                ledger.write_bytes(bad)
                self.assertEqual(self.run_gate(root), 1)
                self.assertEqual(ledger.read_bytes(), bad)
            ledger.write_bytes(old)
            sibling = next((root / 'data').rglob('*.doc')).with_suffix('.docx')
            sibling.mkdir()
            self.assertEqual(self.run_gate(root), 1)
            sibling.rmdir()
            sibling.write_bytes(b'synthetic readable sibling marker')
            self.assertEqual(self.run_gate(root), 0)

    def test_vdb_requested_observation_closes_on_failure_interrupt_and_retry(self):
        with tempfile.TemporaryDirectory() as name:
            root = build(Path(name), 'ledger_bound_has_parse')
            parsed = root / PARSED_REL.format(wg='RAN2', meeting='RAN2#103', tdoc='R2-1813423') / 'chunks.json'
            parsed.unlink()
            client = Mock()
            client.get_collections.return_value.collections = [SimpleNamespace(name='ran2_tdoc_chunks')]
            client.scroll.return_value = ([], None)
            with patch('qdrant_client.QdrantClient', return_value=client):
                self.assertEqual(self.run_gate(root, '--with-vdb'), 0)
                client.close.assert_called_once_with()
                for boundary in (client.get_collections, client.scroll):
                    for error in (OSError, KeyboardInterrupt):
                        client.reset_mock()
                        boundary.side_effect = error('synthetic VDB observation failure')
                        try:
                            if error is KeyboardInterrupt:
                                with self.assertRaises(KeyboardInterrupt):
                                    self.run_gate(root, '--with-vdb')
                            else:
                                self.assertEqual(self.run_gate(root, '--with-vdb'), 1)
                            client.close.assert_called_once_with()
                        finally:
                            boundary.side_effect = None
                        self.assertEqual(self.run_gate(root, '--with-vdb'), 0)
                client.reset_mock()
                client.get_collections.return_value.collections = []
                self.assertEqual(self.run_gate(root, '--with-vdb'), 1)
                client.close.assert_called_once_with()
                client.get_collections.return_value.collections = [SimpleNamespace(name='ran2_tdoc_chunks')]
                client.scroll.return_value = ([SimpleNamespace(payload={'chunkId': 'bad-point'})], None)
                self.assertEqual(self.run_gate(root, '--with-vdb'), 1)
                client.scroll.return_value = ([], None)
                self.assertEqual(self.run_gate(root, '--with-vdb'), 0)


def main() -> int:
    ok = True
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for case, want, label in CASES:
            root = build(tmp, case)
            r = subprocess.run([sys.executable, str(GATE), "--root", str(root)],
                               capture_output=True, text=True)
            got = r.returncode
            mark = "✅" if got == want else "🔴"
            if got != want:
                ok = False
            print(f"{mark} {label}: exit {got} (기대 {want})")
            if got != want:
                print("   " + (r.stdout or "").strip().replace("\n", "\n   "))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(LegibilityBoundaryTests)
    ok = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() and ok
    print("모두 통과" if ok else "실패 있음")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
