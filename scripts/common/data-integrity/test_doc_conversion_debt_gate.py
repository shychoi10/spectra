#!/usr/bin/env python3
"""미변환 문서의 경로별 근거와 기준 파일 대조를 합성 자료로 확인한다.

미변환 합계가 같아도 다른 문서로 바뀌면 검사에서 식별해야 한다. 실제 main에
작은 임시 코퍼스와 변환 기록을 전달해 경로, 파일 형식 표지, 소비하는 단계의
유무를 함께 검사한다. 기준 파일 게시 실패·중단 시 기존 바이트 보존도 확인한다.

사용:
    python3 scripts/common/data-integrity/test_doc_conversion_debt_gate.py"""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
GATE = PROJECT_ROOT / "scripts" / "common" / "data-integrity" / "check_doc_conversion_debt.py"
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

_spec = importlib.util.spec_from_file_location("_debt_gate", GATE)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

FORMAL = "data/corpus/tsg/RAN/formal/meetings/RAN1/derived/M1"

# 입력 머리 표지에 따른 게이트 정책을 대조한다. DRM 원인·변환 가능성·실제 Word
# 가독성은 이 합성 바이트로 검증하지 않는다.
HEADS = {
    "NASCA": b"<## NASCA DRM FILE ##>",
    "TSD": b"%TSD-Header-##",
    "RTF": rb"{\rtf1\ansi\deff0 3GPP}",
    # 이름이 `.docx` 인 후보의 머리. 실제 ZIP·OLE 컨테이너는 만들지 않는다.
    "OLE": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
    "PK": b"PK\x03\x04",
    "ZERO": b"",
}

#: 형제 후보 자리표. PK 머리만 있으며 유효한 ZIP 문서가 아니다.
CONV = HEADS["PK"] + b"y"


def build(tmp, formal_docs, email_docs, ledger_rows, links=(), extra=(), ooxml=()):
    """가짜 코퍼스 한 벌.

    docs 항목 = (이름, 변환본 있음?, 바이트[, 머리]).

    머리를 주면 그 바이트를 앞에 둔다 — 입력의 머리로 갈리는 판정을 시험하려면
    이름과 크기만으로는 부족하다.
    links 항목 = (레이어, 이름, 어디를 보는가) — "source" | "elsewhere" | "dangling".
    extra 항목 = (파티션, 레이어, 이름, 변환본 있음?, 바이트) — 파티션과 레이어를 직접 고르는 자리.
    ooxml 항목 = (파티션, 레이어, 이름, 머리, 변환본 머리 또는 None) — `이름.docx` 와 그 곁의
    `이름.docx.docx`. 머리가 "ZERO" 이면 0바이트다.

    extra와 ooxml에서 파티션을 지정하여 판정이 레이어 이름만으로 결정되지 않고
    (파티션, 레이어) 선언을 따르는지 검사한다.
    """
    tmp = Path(tmp)
    # 레지스트리의 순회 시작점을 사용해 실제 검사기와 같은 경로 구조를 만든다.
    corpus = axis.tree_root("corpus", root=tmp)
    for layer, docs in (("formal", formal_docs), ("email", email_docs)):
        d = corpus / "RAN" / layer / "meetings" / "RAN1" / "derived" / "M1"
        d.mkdir(parents=True, exist_ok=True)
        for entry in docs:
            name, conv, size = entry[:3]
            head = HEADS[entry[3]] if len(entry) > 3 else b""
            (d / f"{name}.doc").write_bytes(head + b"x" * size)
            if conv:
                (d / f"{name}.docx").write_bytes(CONV)

    for layer, name, kind in links:
        derived = corpus / "RAN" / layer / "meetings" / "RAN1" / "derived" / "M1"
        derived.mkdir(parents=True, exist_ok=True)
        if kind == "source":
            src = corpus / "RAN" / layer / "meetings" / "RAN1" / "source" / "att"
        elif kind == "elsewhere":
            src = tmp / "somewhere"
        else:
            src = tmp / "gone"
        src.mkdir(parents=True, exist_ok=True)
        target = src / f"{name}.doc"
        target.write_bytes(b"z")
        (derived / f"{name}.doc").symlink_to(target)
        if kind == "dangling":
            target.unlink()
    for partition, layer, name, conv, size in extra:
        d = corpus / partition / layer / "meetings" / f"{partition}1" / "derived" / "M1"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.doc").write_bytes(b"x" * size)
        if conv:
            (d / f"{name}.docx").write_bytes(CONV)

    for partition, layer, name, head, conv in ooxml:
        d = corpus / partition / layer / "meetings" / f"{partition}1" / "derived" / "M1"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{name}.docx").write_bytes(HEADS[head] + (b"x" * 10 if head != "ZERO" else b""))
        if conv is not None:
            (d / f"{name}.docx.docx").write_bytes(HEADS[conv] + b"y")

    led = tmp / "logs" / "led.tsv"
    led.parent.mkdir(parents=True, exist_ok=True)
    led.write_text("증상\t원인\t경로\t바이트\n"
                   + "".join(f"s\tc\t{r}\t1\n" for r in ledger_rows), encoding="utf-8")
    gate.PROJECT_ROOT, gate.CORPUS, gate.LEDGER = tmp, corpus, led
    gate.BASELINE = tmp / "base.json"


def run(argv):
    buf = io.StringIO()
    with mock.patch.object(sys, "argv", ["check_doc_conversion_debt"] + argv), contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = gate.main()
    return rc, buf.getvalue()


CASES = [
    # (이름, formal, email, 원장, 기대 exit, 기대 문구, 먼저 동결?, 링크)
    ("원장에 적힌 미변환은 통과한다",
     [("A", False, 10)], [("E1", False, 10)], [f"{FORMAL}/A.doc"], 0, "[PASS]", True),
    ("원장에 없는 미변환은 동결로 덮이지 않는다",
     [("A", False, 10), ("B", False, 10)], [("E1", False, 10)], [f"{FORMAL}/A.doc"],
     1, "설명되지 않은 미변환 1건", True),
    ("합계가 같아도 치환은 걸린다",
     [("A", True, 10), ("B", False, 10)], [("E1", False, 10)], [f"{FORMAL}/A.doc"],
     1, "설명되지 않은 미변환 1건", True),
    ("변환된 원장 항목은 stale 로 걸린다",
     [("A", True, 10)], [("E1", False, 10)], [f"{FORMAL}/A.doc"],
     1, "더는 미변환이 아닌 항목 1건", True),
    ("소비자 없는 레이어는 미설명이 막지 않는다",
     [], [("E1", False, 10), ("E2", False, 10)], [], 0, "[PASS]", True),
    ("0바이트는 미설명으로 세지 않는다",
     [("A", False, 0)], [("E1", False, 10)], [], 0, "0바이트 1", True),
    ("훑은 게 없으면 실패한다", [], [], [], 1, "하나도 훑지 못했다", False),
    ("원본을 보는 심링크는 부채가 아니다",
     [("A", False, 10)], [], [f"{FORMAL}/A.doc"], 0, "원본 링크 2",
     True, [("email", "L1", "source"), ("email", "L2", "source")]),
    ("원본 밖을 보는 심링크는 그 자리에서 멈춘다",
     [("A", False, 10)], [], [f"{FORMAL}/A.doc"], 1, "어디를 보는지 모르는 심링크 1건",
     True, [("email", "L1", "elsewhere")]),
    ("끊긴 심링크도 그 자리에서 멈춘다",
     [("A", False, 10)], [], [f"{FORMAL}/A.doc"], 1, "어디를 보는지 모르는 심링크 1건",
     True, [("email", "L1", "dangling")]),
    # 이름의 존재를 내용의 존재로 읽으면, 열지 못한 것 위에 남은 산출물이 변환 완료로
    # 세어지고 그 자리는 영영 조용해진다. 원장에 이유가 적힌 자리이므로 통과하되,
    # "더는 미변환이 아니다"로 뒤집히면 안 된다.
    ("NASCA 표지 입력은 형제가 있어도 제외하지 않는다",
     [("A", True, 10, "NASCA")], [], [f"{FORMAL}/A.doc"], 0, "원장 1 · 미설명 0", True),
    ("TSD 표지 입력도 제외하지 않는다",
     [("A", True, 10, "TSD")], [], [f"{FORMAL}/A.doc"], 0, "원장 1 · 미설명 0", True),
    # 대조: "OLE 가 아니다"로 넓히면 멀쩡한 문서가 함께 잘린다.
    ("[대조] RTF 표지 .doc 는 형제 존재로 제외한다",
     [("A", True, 10, "RTF"), ("B", False, 10)], [], [f"{FORMAL}/B.doc"], 0,
     "미변환 1 (원장 1 · 미설명 0)", True),
    # 사용 코드가 있는가는 레이어가 아니라 **자리**(파티션, 레이어)의 성질이다. 레이어로만
    # 적으면 먼저 들어온 파티션의 판정이 뒤에 오는 파티션의 무표기 기본값이 된다
    # (CLAUDE.md §5.3). 아래 둘이 그 접힘을 가른다 — 앞은 모르는 자리를 막고,
    # 뒤는 "막는다"가 자리를 가리지 않고 번지지 않는지 본다.
    ("선언되지 않은 파티션은 통과하지 못한다",
     [], [], [], 1, "소비자 판정이 없는 레이어", False, (),
     (("ZZ", "formal", "A", False, 10),)),
    ("[대조] 선언된 비소비 자리의 미변환은 막지 않는다",
     [], [], [], 0, "[PASS]", True, (),
     (("RAN", "email", "A", False, 10),)),
    # .docx 이름과 머리 표지가 다른 경우를 대조한다. 파서 실행은 하지 않는다.
    ("OLE 머리 .docx 후보는 미설명으로 걸린다",
     [], [], [], 1, "설명되지 않은 미변환 1건", True, (), (),
     (("RAN", "formal", "W", "OLE", None),)),
    ("PK 머리 형제가 곁에 있으면 제외한다",
     [], [], [], 0, "`.docx`/`.docm` 2건", True, (), (),
     (("RAN", "formal", "W", "OLE", "PK"),)),
    ("PK 머리 없는 형제는 제외 근거가 아니다",
     [], [], [], 1, "설명되지 않은 미변환 2건", True, (), (),
     (("RAN", "formal", "W", "OLE", "OLE"),)),
    ("NASCA 표지 .docx 는 PK 형제가 있어도 제외하지 않는다",
     [], [], [f"{FORMAL}/W.docx"], 0, "원장 1 · 미설명 0", True, (), (),
     (("RAN", "formal", "W", "NASCA", "PK"),)),
    ("0바이트 .docx 는 0바이트로 센다",
     [], [], [], 0, "0바이트 1", True, (), (),
     (("RAN", "formal", "W", "ZERO", None),)),
    ("[대조] PK 머리 .docx 는 후보 계수에서 제외한다",
     [], [], [], 0, "미변환 0 (원장 0 · 미설명 0)", True, (), (),
     (("RAN", "formal", "W", "PK", None),)),
    ("[대조] 소비자 없는 자리의 .docx 는 머리를 읽지 않는다",
     [], [], [], 0, "[PASS]", True, (), (),
     (("RAN", "email", "W", "OLE", None),)),
    ("판정 없는 자리의 읽히지 않는 .docx 도 멈춘다",
     [], [], [], 1, "소비자 판정이 없는 레이어", False, (), (),
     (("ZZ", "formal", "W", "OLE", None),)),
    ("원장의 .docx 가 PK 형제로 제외되면 stale 로 걸린다",
     [], [], [f"{FORMAL}/W.docx"], 1, "더는 미변환이 아닌 항목 1건", True, (), (),
     (("RAN", "formal", "W", "OLE", "PK"),)),
]


def read_failures():
    """열기·read 오류만 주입해 후보 유지와 기존 원장·자리 정책을 확인한다."""
    checks = []
    original_open = Path.open

    class FailedRead(io.BytesIO):
        def read(self, *args):
            raise OSError("synthetic head read failure")

    scenarios = (
        (".doc", "open", "RTF", ".docx"),
        (".doc", "read", "RTF", ".doc.docx"),
        (".docx", "open", "PK", None),
        (".docm", "read", "PK", None),
        (".docx", "open", "OLE", ".docx.docx"),
        (".docm", "read", "OLE", ".docm.docx"),
    )
    for suffix, fault, head, sibling in scenarios:
        with tempfile.TemporaryDirectory() as tmp:
            build(tmp, [], [], [])
            target = Path(tmp) / FORMAL / ("A" + suffix)
            target.write_bytes(HEADS[head] + b"x")
            if sibling:
                target.with_name("A" + sibling).write_bytes(CONV)
            healthy = gate.measure()
            freeze_rc, _ = run(["--freeze"])
            baseline = gate.BASELINE.read_bytes()
            attempts = []

            def faulty_open(path, mode="r", *args, **kwargs):
                if path == target and mode == "rb":
                    attempts.append(fault)
                    if fault == "open":
                        raise PermissionError("synthetic head open failure")
                    return FailedRead()
                return original_open(path, mode, *args, **kwargs)

            with mock.patch.object(Path, "open", faulty_open):
                measured = gate.measure()
                paths = gate.collect("RAN/formal", unexplained_only=True)
                rc, out = run([])
                blocked_rc, blocked_out = run(["--freeze"])
                baseline_held = gate.BASELINE.read_bytes() == baseline
            restored = gate.measure()
            restored_rc, _ = run([])
            rel = str(target.relative_to(Path(tmp)))
            counts = measured["layers"]["RAN/formal"]
            results = {
                "healthy candidate excluded": healthy["layers"]["RAN/formal"]["pending"] == 0,
                "healthy freeze": freeze_rc == 0,
                "stat still succeeds": target.stat().st_size > 0,
                "unreadable candidate unexplained": counts["pending"] == counts["unexplained"] == 1,
                "unexplained list retains path": paths == [rel],
                "ordinary measurement blocked": rc == 1 and "설명되지 않은 미변환 1건" in out,
                "freeze blocked": blocked_rc == 1 and "설명되지 않은 미변환 1건" in blocked_out,
                "baseline bytes held": baseline_held,
                "fault reached": len(attempts) == 4,
                "readability restored": restored == healthy,
                "restored measurement passes": restored_rc == 0,
            }
            for label, ok in results.items():
                checks.append((f"{suffix}/{fault}: {label}", ok))

    # 원장 항목은 읽기 실패 후에도 기존 설명된 후보 정책을 따른다. 무조건적인 IO 차단은 아니다.
    with tempfile.TemporaryDirectory() as tmp:
        rel = f"{FORMAL}/A.doc"
        build(tmp, [("A", True, 10)], [], [rel])
        target = Path(tmp) / rel

        def denied_open(path, mode="r", *args, **kwargs):
            if path == target and mode == "rb":
                raise PermissionError("synthetic explained input open failure")
            return original_open(path, mode, *args, **kwargs)

        with mock.patch.object(Path, "open", denied_open):
            measured = gate.measure()
            rc, _ = run(["--freeze"])
            after_rc, _ = run([])
            frozen = json.loads(gate.BASELINE.read_text()) if gate.BASELINE.exists() else {}
        counts = measured["layers"]["RAN/formal"]
        checks.extend((
            ("ledger: unreadable path remains explained", counts["pending"] == counts["explained"] == 1 and counts["unexplained"] == 0),
            ("ledger: path is not stale", measured["ledger_stale"] == []),
            ("ledger: existing freeze policy", rc == after_rc == 0 and frozen.get("RAN/formal") == counts),
        ))

    with tempfile.TemporaryDirectory() as tmp:
        build(tmp, [], [], [], extra=(("ZZ", "formal", "A", True, 10),))
        target = gate.CORPUS / "ZZ/formal/meetings/ZZ1/derived/M1/A.doc"

        def unknown_open(path, mode="r", *args, **kwargs):
            if path == target and mode == "rb":
                raise PermissionError("synthetic unknown input open failure")
            return original_open(path, mode, *args, **kwargs)

        with mock.patch.object(Path, "open", unknown_open):
            measured = gate.measure()
            rc, out = run([])
            freeze_rc, _ = run(["--freeze"])
        checks.extend((
            ("unknown: unreadable candidate retains undeclared cell", measured["unknown"] == {"ZZ/formal": 1}),
            ("unknown: measurement blocked before baseline", rc == freeze_rc == 1 and "소비자 판정이 없는 레이어" in out),
            ("unknown: freeze writes no baseline", not gate.BASELINE.exists()),
        ))

    for label, ok in checks:
        if not ok:
            print(f"  ❌ 입력 머리 오류: {label}")
    passed = sum(ok for _, ok in checks)
    print(f"입력 머리 오류 대조: {passed}/{len(checks)} 통과 (합성 open/read 실패)")
    return passed == len(checks)


def io_boundaries():
    """탐색·기준 입력·게시 실패 뒤 같은 실제 main의 복구를 확인한다."""
    checks = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "derived"
        root.mkdir()
        build(root, [], [("E", False, 1)], [])
        source = gate.CORPUS / "RAN/formal/source/ignored.doc"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"x")
        measured = gate.measure()
        checks.append(("external derived ancestor ignored", measured["scanned"]["doc"] == 1))
        checks.append(("healthy freeze", run(["--freeze"])[0] == run([])[0] == 0))
        old = gate.BASELINE.read_bytes()
        blocked = gate.CORPUS / "ZZ/formal/blocked"
        hidden = blocked / "nested/derived/bad.DOC"
        hidden.parent.mkdir(parents=True)
        hidden.write_bytes(b"x")
        original_scandir = os.scandir

        def denied(path):
            if Path(path) == blocked:
                raise PermissionError("synthetic directory discovery failure")
            return original_scandir(path)

        with mock.patch.object(os, "scandir", denied):
            for argv in ([], ["--freeze"], ["--list", "RAN/formal"]):
                rc, out = run(argv)
                checks.append((f"discovery error {argv}", rc == 1 and "discovery failure" in out))
            checks.append(("discovery preserves baseline", gate.BASELINE.read_bytes() == old))
        checks.append(("restored traversal observes hidden unknown", run([])[0] == 1))
        hidden.unlink()
        checks.append(("traversal retry", run([])[0] == 0))
        for bad in (b"[]", b"{", b"\xff", b'{"RAN/formal": []}',
                    b'{"RAN/formal":{"pending":false,"explained":false,"unexplained":false,"zero_byte":false,"linked":false}}',
                    b'{"RAN/formal":{"pending":-1}}', b'{"RAN/formal":{"pending":0.0}}'):
            gate.BASELINE.write_bytes(bad)
            checks.append((f"invalid baseline {bad!r}", run([])[0] == 1 and gate.BASELINE.read_bytes() == bad))
            gate.BASELINE.write_bytes(old)
            checks.append(("baseline retry", run([])[0] == 0))
        loop = Path(root) / FORMAL / "cycle.doc"
        loop.symlink_to(loop.name)
        checks.append(("cyclic link classified", run([])[0] == 1 and "dangling" in run([])[1]))
        loop.unlink()
        checks.append(("cyclic link retry", run([])[0] == 0))

    import atomic_io

    class PartialWrite:
        def __init__(self, stream, error):
            self.stream, self.error = stream, error

        def __enter__(self):
            self.stream.__enter__()
            return self

        def __exit__(self, *args):
            return self.stream.__exit__(*args)

        def __getattr__(self, name):
            return getattr(self.stream, name)

        def write(self, text):
            self.stream.write(text[:3])
            self.stream.flush()
            raise self.error("synthetic partial write")

    for existing in (False, True):
        for stage in ("write", "fsync", "replace"):
            for error in (OSError, KeyboardInterrupt):
                with tempfile.TemporaryDirectory() as tmp:
                    build(tmp, [], [("E", False, 1)], [])
                    if existing:
                        run(["--freeze"])
                    before = gate.BASELINE.read_bytes() if existing else None
                    original = atomic_io.tempfile.NamedTemporaryFile
                    if stage == "write":
                        patch = mock.patch.object(atomic_io.tempfile, "NamedTemporaryFile", lambda *a, **k: PartialWrite(original(*a, **k), error))
                    else:
                        patch = mock.patch.object(atomic_io.os, stage, side_effect=error("synthetic publication failure"))
                    interrupted = False
                    with patch:
                        try:
                            rc, _ = run(["--freeze"])
                        except KeyboardInterrupt:
                            interrupted = True
                            rc = None
                    label = f"{existing}/{stage}/{error.__name__}"
                    checks.append((label + " result", interrupted if error is KeyboardInterrupt else rc == 1))
                    after = gate.BASELINE.read_bytes() if gate.BASELINE.exists() else None
                    checks.append((label + " previous bytes", after == before))
                    checks.append((label + " no temp", list(Path(tmp).glob(".base.json.*.tmp")) == []))
                    checks.append((label + " retry", run(["--freeze"])[0] == run([])[0] == 0))

    for label, ok in checks:
        if not ok:
            print(f"  ❌ IO 경계: {label}")
    passed = sum(ok for _, ok in checks)
    print(f"IO 경계 대조: {passed}/{len(checks)} 통과 (합성 입력·실패·중단·재실행)")
    return passed == len(checks)


def _main() -> int:
    results = []
    for entry in CASES:
        label, formal, email, ledger, want_rc, needle, freeze = entry[:7]
        links = entry[7] if len(entry) > 7 else ()
        extra = entry[8] if len(entry) > 8 else ()
        ooxml = entry[9] if len(entry) > 9 else ()
        with tempfile.TemporaryDirectory() as tmp:
            build(tmp, formal, email, ledger, links, extra, ooxml)
            if freeze:
                run(["--freeze"])
            rc, out = run([])
        ok = rc == want_rc and needle in out
        results.append((ok, label, rc, want_rc, needle in out))
        if not ok:
            print(f"--- {label} 실제 출력 ---\n{out}")

    for ok, label, rc, want, hit in results:
        print(f"  {'✅' if ok else '❌'} {label}  (exit={rc} 기대={want} 문구={hit})")
    passed = sum(1 for r in results if r[0])
    print(f"\n{passed}/{len(results)} 통과")
    reads_ok = read_failures()
    boundaries_ok = io_boundaries()
    return 0 if passed == len(results) and reads_ok and boundaries_ok else 1


def main() -> int:
    names = ("PROJECT_ROOT", "CORPUS", "LEDGER", "BASELINE")
    previous = {name: getattr(gate, name) for name in names}
    try:
        return _main()
    finally:
        for name, value in previous.items():
            setattr(gate, name, value)


if __name__ == "__main__":
    sys.exit(main())
