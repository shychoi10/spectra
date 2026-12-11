#!/usr/bin/env python3
"""미해제 입력 검사의 무관측 거부와 backlog 계약을 임시 ZIP으로 확인한다.

실제 axis·코퍼스·baseline·7z·RAR 해독기는 실행하지 않는다. 시험은 main()에서만
실행하며, --source로 보존한 이전 검사기를 같은 자료에 대조할 수 있다.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import types
import zipfile
from pathlib import Path
from unittest import mock

GATE_PATH = Path(__file__).with_name("check_unextracted_inputs.py")
EMPTY = {"leftover": {}}
PRIOR = {"leftover": {"fixture": {"old/Docs/input": "깨짐"}}}


def denied(*args, **kwargs):
    raise AssertionError("시험에서 실제 경로·외부 프로세스·RAR 해독을 호출했다")


def load_gate(source):
    axis = types.ModuleType("axis")
    axis.wgs_in = lambda covered: ("fixture",)
    axis.tree_path = denied
    spec = importlib.util.spec_from_file_location("_unextracted_fixture_gate", source)
    gate = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {"axis": axis}):
        spec.loader.exec_module(gate)
    return gate


def prepare(root, shape):
    src = root / "corpus" / "fixture" / "source" / "meeting" / "Docs"
    drv = root / "corpus" / "fixture" / "derived" / "meeting" / "Docs"
    if shape == "missing":
        return
    src.mkdir(parents=True)
    if shape == "empty":
        return
    if shape == "nonzip":
        (src / "input.txt").write_text("outside zip selection", encoding="utf-8")
        (src / "folder.zip").mkdir()
        return
    with zipfile.ZipFile(src / "input.zip", "w") as z:
        if shape != "benign":
            z.writestr("body.txt", "synthetic body")
    if shape == "matched":
        (drv / "input").mkdir(parents=True)
        (drv / "input" / "body.txt").write_text("synthetic body", encoding="utf-8")
    elif shape in ("partial", "benign"):
        drv.mkdir(parents=True)
        (drv / "other.txt").write_text("another document", encoding="utf-8")


def case(gate, label, shape, freeze, before, after, want_rc, needle, wgs=("fixture",)):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        baseline = root / "baseline" / "base.json"
        prepare(root, shape)
        if before is not None:
            baseline.parent.mkdir()
            baseline.write_text(json.dumps(before, ensure_ascii=False) + "\n", encoding="utf-8")
        initial = baseline.read_bytes() if baseline.exists() else None
        buf = io.StringIO()
        argv = ["check_unextracted_inputs"] + (["--freeze"] if freeze else [])
        with (mock.patch.object(gate, "PROJECT_ROOT", root),
              mock.patch.object(gate, "BASELINE", baseline),
              mock.patch.object(gate, "WGS", list(wgs)),
              mock.patch.object(gate, "corpus_meetings", side_effect=lambda wg: root / "corpus" / wg),
              mock.patch.object(gate.subprocess, "run", side_effect=denied),
              mock.patch.object(gate.rar_archive, "reads", side_effect=denied),
              mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(buf)):
            rc = gate.main()
        output = buf.getvalue()
        actual = json.loads(baseline.read_text(encoding="utf-8")) if baseline.exists() else None
        preserved = not freeze or want_rc == 0 or (
            (baseline.read_bytes() if baseline.exists() else None) == initial)
        parent_ok = before is not None or after is not None or not baseline.parent.exists()
        ok = rc == want_rc and needle in output and actual == after and preserved and parent_ok
        return {"label": label, "pass": ok, "exit": rc, "expected_exit": want_rc,
                "needle_found": needle in output, "baseline_matches": actual == after,
                "existing_bytes_preserved": preserved, "no_empty_parent_created": parent_ok,
                "output": output}


def run_cases(gate):
    cases = []
    for label, shape, wgs in (
        ("WG 목록 없음", "missing", ()),
        ("source 루트 없음", "missing", ("fixture",)),
        ("빈 source 슬롯", "empty", ("fixture",)),
        ("ZIP 입력 없음", "nonzip", ("fixture",)),
    ):
        cases.append(case(gate, label, shape, False, EMPTY, EMPTY, 1, "입력 zip 신원이 0", wgs))
        cases.append(case(gate, label + " 동결 거부", shape, True, None, None, 1,
                          "입력 zip 신원이 0", wgs))
    cases.extend([
        case(gate, "무관측 동결은 기존 기준값 보존", "missing", True, PRIOR, PRIOR, 1, "입력 zip 신원이 0"),
        case(gate, "해제된 입력은 정상 통과", "matched", False, EMPTY, EMPTY, 0, "신원·사유 모두 동일"),
        case(gate, "미변환 backlog는 실패에 싣지 않음", "backlog", False, EMPTY, EMPTY, 0, "backlog 1 zip"),
        case(gate, "입력이 있는 backlog 동결 허용", "backlog", True, None, EMPTY, 0, "동결:"),
        case(gate, "부분 잔여는 여전히 실패", "partial", False, EMPTY, EMPTY, 1, "input(미해제)"),
        case(gate, "빈 ZIP의 부분 후보는 정상 제외", "benign", False, EMPTY, EMPTY, 0, "내용 없음 1"),
        case(gate, "빈 마지막 WG가 앞 WG 관측을 지우지 않음", "matched", False, EMPTY, EMPTY, 0,
             "신원·사유 모두 동일", ("fixture", "absent")),
    ])
    for label, invalid in (
        ("최상위 배열", []), ("필드 누락", {}), ("leftover 배열", {"leftover": []}),
        ("다른 WG", {"leftover": {"other": {}}}),
        ("사유 숫자", {"leftover": {"fixture": {"input": 0}}}),
        ("사유 공백", {"leftover": {"fixture": {"input": " "}}}),
        ("신원 공백", {"leftover": {"fixture": {" ": "깨짐"}}}),
    ):
        cases.append(case(gate, label, "matched", False, invalid, invalid, 1,
                          "검사 또는 baseline 저장 실패"))
    return cases


def publication_failures(gate):
    results = []
    for error in (OSError("synthetic replace failure"), KeyboardInterrupt()):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            baseline = root / "baseline.json"
            baseline.write_text(json.dumps(PRIOR), encoding="utf-8")
            before = baseline.read_bytes()
            interrupted = False
            with mock.patch.object(gate, "PROJECT_ROOT", root), \
                 mock.patch.object(gate, "BASELINE", baseline), \
                 mock.patch.object(gate, "WGS", ["fixture"]), \
                 mock.patch.object(gate, "scan", return_value=([], [], 1)), \
                 mock.patch.object(sys, "argv", ["gate", "--freeze"]), \
                 mock.patch("common.atomic_io.os.replace", side_effect=error), \
                 contextlib.redirect_stdout(io.StringIO()):
                try:
                    rc = gate.main()
                except KeyboardInterrupt:
                    interrupted = True
                    rc = None
            ok = (interrupted if isinstance(error, KeyboardInterrupt) else rc == 1)
            ok = ok and baseline.read_bytes() == before and list(root.iterdir()) == [baseline]
            results.append({"label": type(error).__name__ + " 동결 원본 보존·임시 정리",
                            "pass": ok})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=GATE_PATH)
    args = parser.parse_args()
    gate = load_gate(args.source)
    results = run_cases(gate) + publication_failures(gate)
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(row["pass"] for row in results) else 1


if __name__ == "__main__":
    sys.exit(main())
