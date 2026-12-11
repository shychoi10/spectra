#!/usr/bin/env python3
"""잔재 게이트를 합성 임시 폴더로 확인한다. 실제 코퍼스·purge는 실행하지 않는다.

--source로 보존한 이전 구현을 같은 시험에 대조한다. 실제 공용 이름 판정과 실제
게이트 main/scan을 사용하며, 축 경로만 모형으로 바꾸고 외부 호출은 막는다.
"""
import argparse
import contextlib
import importlib.util
import io
import socket
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).with_name("check_corpus_extraction_residue.py")
HELPER = Path(__file__).parent.parent / "common" / "os_residue.py"
BASE = "RAN/formal/TS/RAN1/derived/"
RESULTS = []
BLOCKED = []


def denied(*args, **kwargs):
    BLOCKED.append("external_call")
    raise AssertionError("합성 시험이 외부 호출을 시도했다")


def load(source):
    spec = importlib.util.spec_from_file_location("os_residue", HELPER)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    axis = types.ModuleType("axis")
    axis.tree_root = lambda *args, **kwargs: Path("__synthetic_unused__")
    with mock.patch.dict(sys.modules, {"axis": axis, "os_residue": helper}):
        spec = importlib.util.spec_from_file_location("_residue_fixture_gate", source)
        gate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gate)
    return gate


def trial(gate, label, files, expected_found, expected_walked, expected_return,
          corpus_exists=True, arguments=(), required=()):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        corpus = root / "corpus"
        if corpus_exists:
            corpus.mkdir()
        for name in files:
            path = corpus / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"synthetic fixture")
        scans = []
        original_scan = gate.scan

        def scan():
            found, walked = original_scan()
            scans.append({"found": found, "walked": walked})
            return found, walked

        output = io.StringIO()
        error = None
        with (mock.patch.object(gate, "CORPUS", corpus),
              mock.patch.object(gate, "PROJECT_ROOT", root),
              mock.patch.object(gate, "scan", scan),
              mock.patch.object(sys, "argv", ["residue_fixture", *arguments]),
              contextlib.redirect_stdout(output)):
            try:
                rc = gate.main()
            except Exception as exc:
                rc, error = None, f"{type(exc).__name__}: {exc}"
        expected = [] if expected_found is None else [{
            "found": sorted(("corpus/" + name, kind) for name, kind in expected_found),
            "walked": expected_walked}]
        actual = [{"found": sorted(item["found"]), "walked": item["walked"]}
                  for item in scans]
        text = output.getvalue()
        ok = (error is None and rc == expected_return and actual == expected
              and all(fragment in text for fragment in required))
        RESULTS.append({"label": label, "pass": ok, "main_return": rc,
                        "expected_return": expected_return, "scans": actual,
                        "expected_scans": expected, "error": error, "output": text})
    print(f"  {'✅' if ok else '🔴'} {label}")
    return ok


def run(gate):
    checks = []
    checks.append(trial(gate, "없는 코퍼스는 조사 없이 실패", [], None, None, 1,
                        corpus_exists=False, required=("[FAIL]",)))
    checks.append(trial(gate, "derived 폴더가 없는 트리는 실패", [], [], 0, 1,
                        required=("검사 대상 0",)))
    checks.append(trial(gate, "정상 문서는 통과하고 source 잔재는 제외",
                        [BASE + "doc.docx", "RAN/formal/TS/RAN1/source/._source.docx"],
                        [], 1, 0, required=("[PASS]",)))
    flat = [("._fork.docx", "fork_file"), ("~$lock.docx", "word_lock_file"),
            (".DS_Store", ".DS_Store"), ("Thumbs.db", "Thumbs.db"),
            ("desktop.ini", "desktop.ini")]
    checks.append(trial(gate, "평면 잔재 다섯 갈래는 실패",
                        [BASE + name for name, _ in flat],
                        [(BASE + name, kind) for name, kind in flat], 1, 1))
    fork = BASE + "__MACOSX"
    checks.append(trial(gate, "포크 하위 폴더의 파일은 중복 집계하지 않는다",
                        [fork + "/deep/._fork.docx", fork + "/deep/~$lock.docx"],
                        [(fork, "__MACOSX/")], 1, 1))
    checks.append(trial(gate, "포크 안의 포크도 바깥 폴더 한 건으로 센다",
                        [fork + "/deep/__MACOSX/deeper/._fork.docx"],
                        [(fork, "__MACOSX/")], 1, 1))
    checks.append(trial(gate, "일반 하위 폴더의 잔재는 계속 찾는다",
                        [BASE + "sub/doc.docx", BASE + "sub/._nested.docx"],
                        [(BASE + "sub/._nested.docx", "fork_file")], 2, 1))
    many = [BASE + f"._{i}.docx" for i in range(21)]
    checks.append(trial(gate, "--list는 검출한 모든 항목을 출력한다", many,
                        [(name, "fork_file") for name in many], 1, 1,
                        arguments=("--list",), required=tuple(many)))
    checks.append(failure_contract(gate))
    return all(checks)


def failure_contract(gate):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "derived" / "project"
        corpus = root / "corpus"
        (corpus / "source").mkdir(parents=True)
        (corpus / "source/doc.docx").write_bytes(b"fixture")
        with (mock.patch.object(gate, "CORPUS", corpus),
              mock.patch.object(gate, "PROJECT_ROOT", root),
              mock.patch.object(sys, "argv", ["residue_fixture"])):
            def run_main():
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    rc = gate.main()
                return rc, output.getvalue()
            rc, out = run_main()
            assert rc == 1 and "검사 대상 0" in out
            derived = corpus / "RAN/derived"
            derived.mkdir(parents=True)
            assert run_main()[0] == 0
            hidden = derived / "hidden"
            hidden.mkdir()
            residue = hidden / "._hidden.docx"
            residue.write_bytes(b"fixture")
            original_scandir = gate.os.scandir
            attempts = []
            def denied_scan(path):
                if Path(path) == hidden:
                    attempts.append(path)
                    raise PermissionError("synthetic subtree denial")
                return original_scandir(path)
            with mock.patch.object(gate.os, "scandir", side_effect=denied_scan):
                rc, out = run_main()
                assert rc == 1 and "순회 오류" in out and "[PASS]" not in out
            assert attempts
            assert run_main()[0] == 1
            residue.unlink()
            with mock.patch.object(gate.os, "scandir", side_effect=KeyboardInterrupt):
                try:
                    run_main()
                    raise AssertionError("interruption swallowed")
                except KeyboardInterrupt:
                    pass
            assert run_main()[0] == 0
    RESULTS.append({"label": "상위 derived 이름·하위 순회 실패·중단·재실행", "pass": True})
    print("  ✅ 상위 derived 이름·하위 순회 실패·중단·재실행")
    return True


def main():
    RESULTS.clear()
    BLOCKED.clear()
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    with (mock.patch.object(socket, "socket", side_effect=denied),
          mock.patch.object(socket, "create_connection", side_effect=denied),
          mock.patch.object(subprocess, "Popen", side_effect=denied)):
        ok = run(load(args.source))
    passed = sum(item["pass"] for item in RESULTS)
    print(f"[요약] 검사 {len(RESULTS)}건 — 통과 {passed}, 실패 {len(RESULTS) - passed}")
    return 0 if ok and not BLOCKED else 1


if __name__ == "__main__":
    sys.exit(main())
