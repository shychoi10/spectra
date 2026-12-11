#!/usr/bin/env python3
"""test_check_source_slot_purity.py — source 경로의 자체 변환물 판정 시험.

일반 입력에서 검사가 통과하는 것만으로는 위반 검출 능력을 확인할 수 없다.
위반 사례를 포함한 입력은 실패하고, 위반이 아닌 입력은 통과하는지 확인한다.

파일의 생성 프로그램 정보만으로 판정하면, 기고자가 LibreOffice로 작성한 배포본을
자체 변환물로 오인하여 source 경로의 위반으로 처리할 수 있다. 이 오탐 사례를
시험하여, 같은 디렉터리에서 같은 기본 이름의 `.doc` 존재 여부도 확인하는 규칙을 검증한다.
실제 main·scan을 임시 파일에 직접 호출하고 JSON 보고서도 대조한다. 축 경로는
모형으로 제공하며 외부 프로세스·네트워크 호출은 차단한다.

Usage:
    python3 scripts/common/data-integrity/test_check_source_slot_purity.py

Exit: 0 = 전부 통과 / 1 = 하나라도 실패
LLM 호출: 없음
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_source_slot_purity.py"

OUR = "LibreOffice/7.3.7.2$Linux_X86_64 LibreOffice_project/30$Build-2"
THEIRS = "LibreOffice/25.8.3.2$Linux_X86_64 LibreOffice_project/580$Build-2"
WORD = "Microsoft Office Word"


def make_docx(path: Path, application: str) -> None:
    """`<Application>` 만 있으면 이 게이트에는 충분한 최소 OOXML."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", "<w:document/>")
        zf.writestr(
            "docProps/app.xml",
            f'<?xml version="1.0"?><Properties><Application>{application}'
            "</Application></Properties>",
        )


def _load_gate():
    axis = types.ModuleType("axis")
    axis.tree_root = lambda *args, **kwargs: Path("__synthetic_unused__")
    spec = importlib.util.spec_from_file_location("_purity_fixture_gate", GATE)
    gate = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {"axis": axis}), \
            mock.patch.dict(os.environ, {"SPECTRA_CORPUS_ROOT": "__synthetic_unused__",
                                        "SPECTRA_PURITY_MIN": "1"}), \
            mock.patch.object(sys, "path", list(sys.path)):
        spec.loader.exec_module(gate)
    return gate


def expected_report(scanned, floor, thin, *, ours=(), theirs=0):
    return {"훑음": scanned, "최소대상": floor, "대상부족": thin,
            "위반": len(ours), "기고자_LibreOffice_배포본": theirs, "목록": list(ours)}


def run_gate(corpus: Path, floor: int, expected: dict) -> int:
    gate = _load_gate()
    output = io.StringIO()
    with mock.patch.object(gate, "CORPUS", corpus), \
            mock.patch.object(gate, "MIN_SCANNED", floor), \
            mock.patch.object(sys, "argv", [str(GATE), "--json"]), \
            contextlib.redirect_stdout(output):
        rc = gate.main()
    actual = json.loads(output.getvalue())
    assert actual == expected, (actual, expected)
    return rc


def bed(tmp: Path) -> Path:
    """모든 시나리오의 공통 입력으로 source 경로에 여러 배포본을 생성한다."""
    corpus = tmp / "corpus"
    src = corpus / "RAN" / "formal" / "TS" / "RAN1" / "source" / "38.331"
    for i in range(4):
        make_docx(src / f"dist-{i}.docx", WORD)
    return corpus


CASES: list[tuple[str, str]] = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


@case("깨끗한 트리는 통과한다")
def p_clean(tmp: Path) -> bool:
    return run_gate(bed(tmp), 4, expected_report(4, 4, False)) == 0


@case("source 경로에 자체 변환물이 있으면 실패한다")
def p_our_derivative_fails(tmp: Path) -> bool:
    c = bed(tmp)
    d = c / "RAN" / "formal" / "TS" / "RAN1" / "source" / "38.331"
    (d / "38331-g00.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    make_docx(d / "38331-g00.docx", OUR)
    return run_gate(c, 4, expected_report(5, 4, False, ours=[
        {"path": str(d / "38331-g00.docx"), "생성기": OUR}])) == 1


@case("기고자의 LibreOffice 배포본은 통과한다")
def p_contributor_libreoffice_passes(tmp: Path) -> bool:
    c = bed(tmp)
    d = c / "RAN" / "email" / "RAN2" / "source" / "attachments" / "2508D"
    make_docx(d / "draft-contribution.docx", THEIRS)
    return run_gate(c, 4, expected_report(5, 4, False, theirs=1)) == 0


@case("같은 기본 이름의 .doc이 있어도 Word 배포본은 통과한다")
def p_word_with_doc_sibling_passes(tmp: Path) -> bool:
    c = bed(tmp)
    d = c / "RAN" / "formal" / "TS" / "RAN1" / "source" / "38.331"
    (d / "both.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    make_docx(d / "both.docx", WORD)
    return run_gate(c, 4, expected_report(5, 4, False)) == 0


@case("derived 슬롯의 우리 변환물은 위반이 아니다")
def p_work_slot_is_free(tmp: Path) -> bool:
    c = bed(tmp)
    d = c / "RAN" / "formal" / "TS" / "RAN1" / "derived" / "38.331"
    (d / "38331-g00.doc").parent.mkdir(parents=True, exist_ok=True)
    (d / "38331-g00.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    make_docx(d / "38331-g00.docx", OUR)
    return run_gate(c, 4, expected_report(4, 4, False)) == 0


@case("검사 수가 최솟값 미만이면 위반이 없어도 실패한다")
def p_vacuous_scan_fails(tmp: Path) -> bool:
    return run_gate(bed(tmp), 9000, expected_report(4, 9000, True)) == 1


@case("트리가 통째로 없으면 조용히 통과하지 않는다")
def p_missing_tree_fails(tmp: Path) -> bool:
    return run_gate(tmp / "없는자리", 4, expected_report(0, 4, True)) == 1


@case("시험용 최소 검사 수가 0이어도 없는 트리는 실패한다")
def p_missing_tree_zero_floor_fails(tmp: Path) -> bool:
    return run_gate(tmp / "없는자리", 0, expected_report(0, 0, True)) == 1


@case("시험용 최소 검사 수가 0이어도 빈 트리는 실패한다")
def p_empty_tree_zero_floor_fails(tmp: Path) -> bool:
    corpus = tmp / "corpus"
    corpus.mkdir()
    return run_gate(corpus, 0, expected_report(0, 0, True)) == 1


@case("시험용 최소 검사 수가 음수여도 없는 트리는 실패한다")
def p_missing_tree_negative_floor_fails(tmp: Path) -> bool:
    return run_gate(tmp / "없는자리", -1, expected_report(0, -1, True)) == 1


@case("시험용 최소 검사 수가 0이고 대상이 있으면 통과한다")
def p_clean_zero_floor_passes(tmp: Path) -> bool:
    return run_gate(bed(tmp), 0, expected_report(4, 0, False)) == 0


@case("손상된 OOXML과 XML은 읽기 실패이며 복구 후 재검사한다")
def p_corrupt_input_fails(tmp: Path) -> bool:
    corpus = bed(tmp)
    path = next(corpus.rglob("dist-0.docx"))
    gate = _load_gate()
    original = path.read_bytes()
    for corrupt in ("zip", "xml"):
        if corrupt == "zip":
            path.write_bytes(b"not a zip")
        else:
            with zipfile.ZipFile(path, "w") as zf:
                zf.writestr("docProps/app.xml", b"<Properties>broken")
        output = io.StringIO()
        with mock.patch.object(gate, "CORPUS", corpus), \
                mock.patch.object(sys, "argv", [str(GATE), "--json"]), \
                contextlib.redirect_stdout(output):
            assert gate.main() == 1
        assert str(path) in json.loads(output.getvalue())["읽기실패"]
        path.write_bytes(original)
        assert run_gate(corpus, 4, expected_report(4, 4, False)) == 0
    return True


@case("생성기 XML의 네임스페이스와 선택 메타데이터 부재를 구분한다")
def p_xml_application_contract(tmp: Path) -> bool:
    path = tmp / "probe.docx"
    gate = _load_gate()
    for body, expected in ((
            '<ep:Properties xmlns:ep="urn:test"><ep:Application>LibreOffice &amp; Co'
            '</ep:Application></ep:Properties>', 'LibreOffice & Co'),
            ('<Properties/>', None)):
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("docProps/app.xml", body)
        assert gate.generator(path) == expected
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("word/document.xml", "<document/>")
    assert gate.generator(path) is None
    return True


@case("파일·경로 읽기 실패는 정상 판정이 아니며 중단은 전파한다")
def p_io_failures(tmp: Path) -> bool:
    corpus = bed(tmp)
    gate = _load_gate()
    original_open = zipfile.ZipFile
    path = next(corpus.rglob("dist-0.docx"))
    for error in (PermissionError, KeyboardInterrupt):
        def failing_open(file, *args, **kwargs):
            if Path(file) == path:
                raise error("synthetic read failure")
            return original_open(file, *args, **kwargs)
        with mock.patch.object(zipfile, "ZipFile", failing_open):
            try:
                gate.scan(corpus)
            except (RuntimeError, KeyboardInterrupt) as exc:
                assert isinstance(exc, KeyboardInterrupt) == (error is KeyboardInterrupt)
            else:
                raise AssertionError("읽기 실패가 정상 검사로 처리됐습니다")
        assert gate.scan(corpus) == (4, [], [])

    def failing_walk(root, *, onerror):
        onerror(PermissionError("synthetic traversal failure"))
        return iter(())
    with mock.patch.object(gate.os, "walk", failing_walk):
        try:
            gate.scan(corpus)
        except RuntimeError as exc:
            assert "순회" in str(exc)
        else:
            raise AssertionError("경로 순회 실패가 정상 검사로 처리됐습니다")
    return gate.scan(corpus) == (4, [], [])


def main() -> int:
    ok = 0
    with contextlib.ExitStack() as stack:
        for target in ((subprocess, "run"), (subprocess, "Popen"),
                       (socket, "socket"), (socket, "create_connection")):
            stack.enter_context(mock.patch.object(*target, side_effect=AssertionError(
                "합성 순도 시험의 외부 프로세스·네트워크 호출")))
        for name, fn in CASES:
            with tempfile.TemporaryDirectory() as td:
                passed = fn(Path(td))
            print(f"  {'✅' if passed else '🔴'} {name}")
            ok += bool(passed)
    print(f"\n{ok}/{len(CASES)} 통과")
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
