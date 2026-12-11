#!/usr/bin/env python3
"""회의 zip 추출기가 안쪽 zip 을 푸는 규칙을 합성 자료로 시험한다 (RAN1~5 의 phase-0 `extract_meetings.py` · phase-10 `02_extract_meeting.py` 열 벌).

붙드는 결함: 바깥 zip 이 이미 풀린 자리를 건너뛸 때 안쪽 zip 까지 건너뛰는 것. TDoc zip 안에
제 번호 zip 하나만 든 기고는 안쪽이 풀려야 TDoc 폴더에 문서가 생긴다. 함께 보는 것: 추출
잔재(`__MACOSX/` · `._*`)는 zip 이름이어도 열지 않는다 · 목적지가 파일이면 멈추지 않고
실패로 센다 · 못 푼 자리는 목적지를 남기지 않는다 · zipfile 이 모르는 압축 방식(Deflate64)의
zip 과 온전한 한 벌 뒤에 다른 판의 꼬리가 남은 zip 은 7z 로 풀고, 잘린 zip 은 실패로 남긴다 ·
7z 가 풀지 못한 RAR 는 `rar_archive.extract` 로 한 번 더 연다(이 저장소에는 RAR 를 만드는 도구가
없어 그 자리는 RAR 서명만 보고 문서 하나를 쓰는 대역으로 바꿔 부르는지만 본다). 회의록 폴더(`Report/`)는 두 추출기가
같은 배치를 내는지 본다 — 하위 폴더 이름과 상관없이 zip 은 원본과 같은 상대 자리에 제 이름
폴더로 풀리고, 평면으로 겹쳐 풀리지 않으며, zip 이 아닌 파일은 같은 자리로 복사되고,
`Archive/` 아래는 건드리지 않는다. 번호는 코퍼스에 없는 합성 번호다.
임시 폴더 밖에 산출물을 만들지 않는다.

사용:
    python3 scripts/tsg/RAN/formal/common/phase-0/test_inner_zip_extraction.py
    python3 .../test_inner_zip_extraction.py --source DIR   # DIR/p0_RAN{N}.py · DIR/p10_RAN{N}.py 작업본을 배포 자리에 놓은 것처럼 읽는다
"""
import argparse
import contextlib
import io
import logging
import shutil
import subprocess
import sys
import tempfile
import types
import zipfile
from pathlib import Path

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
COMMON = ROOT / "scripts" / "common" / "common"
WGS = ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5")
NUM = "R9-9990001"
DOC = b"PK\x03\x04" + bytes(64)

RESULTS: list[tuple[str, bool, str]] = []

RARN = "R9-9990007"
RAR_JUNK = b"Rar!\x1a\x07\x01\x00" + bytes(64)


def rar_stand_in() -> types.SimpleNamespace:
    """RAR 서명이면 문서 하나를 쓰고 참을 돌리는 `rar_archive` 대역."""
    def extract(archive, dest):
        if Path(archive).read_bytes()[:6] != RAR_JUNK[:6]:
            return False
        Path(dest).mkdir(parents=True, exist_ok=True)
        (Path(dest) / f"{RARN} discussion.doc").write_bytes(b"rar")
        return True
    return types.SimpleNamespace(extract=extract)


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def zip_of(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


INNER = zip_of({f"{NUM} discussion.docx": DOC})
OUTER = zip_of({f"{NUM} discussion.zip": INNER})
# 중앙 목록이 없는 잘린 zip — 지역 머리는 있으나 어떤 해제기로도 온전히 풀리지 않는다.
CUT = OUTER[: len(OUTER) // 2]
D64 = "R9-9990004"
# 온전한 zip 한 벌 뒤에 더 길던 다른 판의 꼬리(중앙 목록과 끝 기록)가 남은 zip — 짧은 판으로
# 덮어쓰고 잘라 내지 않은 모양이다. zipfile 은 꼬리의 중앙 목록을 읽어 CRC 불일치로 거부한다.
TAILN = "R9-9990006"
TAIL_NEW = zip_of({f"{TAILN} discussion.docx": DOC})
TAIL = TAIL_NEW + zip_of({f"{TAILN} discussion.docx": DOC * 40})[len(TAIL_NEW):]


def deflate64_zip() -> bytes:
    """Deflate64 로 압축한 zip. 표준 라이브러리는 이 방식으로 쓰지 못해 7z 로 만든다."""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / f"{D64} discussion.docx").write_bytes(DOC * 64)
        (t / "inner.zip").write_bytes(INNER)
        subprocess.run(["7z", "a", "-tzip", "-mm=Deflate64", str(t / "out.zip"),
                        str(t / f"{D64} discussion.docx"), str(t / "inner.zip")],
                       check=True, capture_output=True)
        data = (t / "out.zip").read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert all(i.compress_type == 9 for i in z.infolist()), "Deflate64 가 아니다"
    return data


D64_ZIP = deflate64_zip()

# 회의록 폴더 원본 — {상대 경로: 내용}. 판본 zip 둘이 같은 이름의 문서를 담는다.
REPORT_SRC = {
    "Draft_Report_v010.zip": zip_of({"Draft_Report.docx": DOC, "annex.zip": zip_of({"annex.docx": DOC})}),
    "History/Draft_Report_v005.zip": zip_of({"Draft_Report.docx": DOC}),
    "Reports/Draft_Report_v011.zip": zip_of({"Draft_Report.docx": DOC}),
    "Archive/Draft_Report_v001.zip": zip_of({"Draft_Report.docx": DOC}),
    "TdocList.xlsx": DOC,
    "Reports/Chair_Notes.docx": DOC,
}
# 기대하는 derived `Report/` 아래 파일 전부
REPORT_WANT = {
    "Draft_Report_v010/Draft_Report.docx",
    "Draft_Report_v010/annex/annex.docx",
    "Draft_Report_v010/annex.zip",
    "History/Draft_Report_v005/Draft_Report.docx",
    "Reports/Draft_Report_v011/Draft_Report.docx",
    "TdocList.xlsx",
    "Reports/Chair_Notes.docx",
}


def write_report(report_src: Path) -> None:
    for rel, data in REPORT_SRC.items():
        (report_src / rel).parent.mkdir(parents=True, exist_ok=True)
        (report_src / rel).write_bytes(data)


def report_layout(report_out: Path) -> set[str]:
    if not report_out.is_dir():
        return set()
    return {p.relative_to(report_out).as_posix() for p in report_out.rglob("*") if p.is_file()}


def load(path: Path, live: Path, name: str) -> types.ModuleType:
    """`path` 의 소스를 `live` 자리에 놓인 모듈처럼 읽는다."""
    if str(COMMON) not in sys.path:
        sys.path.insert(0, str(COMMON))
    mod = types.ModuleType(name)
    mod.__file__ = str(live)
    sys.modules[name] = mod
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), mod.__dict__)
    return mod


def phase0(wg: str, source: Path | None) -> None:
    rel = Path("scripts/tsg/RAN/formal") / wg / "phase-0/extract/extract_meetings.py"
    src = (source / f"p0_{wg}.py") if source else ROOT / rel
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        # 시험용 저장소 뿌리 — 모듈이 읽을 때 만드는 로그 폴더가 여기 생긴다.
        (t / ".git").mkdir()
        (t / rel).parent.mkdir(parents=True)
        root_logger = logging.getLogger()
        before = list(root_logger.handlers)
        mod = load(src, t / rel, f"extract_meetings_{wg}")
        for h in root_logger.handlers[len(before):]:
            root_logger.removeHandler(h)
            h.close()
        logging.disable(logging.CRITICAL)
        mod.SOURCE_DIR = t / "source"
        mod.EXTRACT_DIR = t / "derived"
        docs_src = mod.SOURCE_DIR / "TSGR9_900" / "Docs"
        docs_src.mkdir(parents=True)
        docs_out = mod.EXTRACT_DIR / "TSGR9_900" / "Docs"

        z = docs_src / f"{NUM}.zip"
        z.write_bytes(OUTER)
        st = mod.extract_zip_recursive(z)[0]
        got = docs_out / NUM / f"{NUM} discussion" / f"{NUM} discussion.docx"
        check(f"{wg} p0 처음 풀 때 안쪽 zip 도 푼다", st == "success" and got.is_file(), st)

        # 앞선 해제가 바깥만 풀어 둔 자리 — 재실행이 안쪽을 풀어야 한다
        shutil.rmtree(docs_out / NUM / f"{NUM} discussion")
        st = mod.extract_zip_recursive(z)[0]
        check(f"{wg} p0 이미 풀린 자리에서도 안쪽 zip 을 푼다", st == "skipped" and got.is_file(), st)

        # 잔재는 zip 이름이어도 열지 않는다
        here = docs_out / NUM
        (here / "__MACOSX").mkdir()
        (here / "__MACOSX" / "x.zip").write_bytes(INNER)
        (here / "._y.zip").write_bytes(INNER)
        mod.extract_zip_recursive(z)
        check(f"{wg} p0 잔재 zip 은 열지 않는다",
              not (here / "__MACOSX" / "x").exists() and not (here / "._y").exists())

        # 목적지 자리가 파일이면 실패로 센다
        z2 = docs_src / "R9-9990002.zip"
        z2.write_bytes(OUTER)
        (docs_out / "R9-9990002").write_bytes(b"x")
        try:
            st = mod.extract_zip_recursive(z2)[0]
        except OSError as e:
            st = f"{type(e).__name__}"
        check(f"{wg} p0 목적지가 파일이면 실패로 센다", st == "error", st)

        # zipfile 이 모르는 압축 방식은 7z 로 푼다 · 잘린 zip 은 실패로 남긴다
        z3 = docs_src / f"{D64}.zip"
        z3.write_bytes(D64_ZIP)
        st = mod.extract_zip_recursive(z3)[0]
        here = docs_out / D64
        check(f"{wg} p0 Deflate64 zip 은 7z 로 풀고 안쪽 zip 도 푼다",
              st == "success" and (here / f"{D64} discussion.docx").read_bytes() == DOC * 64
              and (here / "inner" / f"{NUM} discussion.docx").is_file(), st)
        z4 = docs_src / "R9-9990005.zip"
        z4.write_bytes(CUT)
        st = mod.extract_zip_recursive(z4)[0]
        check(f"{wg} p0 잘린 zip 은 실패로 세고 목적지를 남기지 않는다",
              st == "bad_zip" and not (docs_out / "R9-9990005").exists(), st)
        z6 = docs_src / f"{RARN}.zip"
        z6.write_bytes(RAR_JUNK)
        real, mod.rar_archive = getattr(mod, "rar_archive", None), rar_stand_in()
        try:
            st = mod.extract_zip_recursive(z6)[0]
        finally:
            mod.rar_archive = real
        check(f"{wg} p0 7z 가 못 푼 RAR 는 rar_archive 로 연다",
              st == "success" and (docs_out / RARN / f"{RARN} discussion.doc").is_file(), st)
        z5 = docs_src / f"{TAILN}.zip"
        z5.write_bytes(TAIL)
        st = mod.extract_zip_recursive(z5)[0]
        check(f"{wg} p0 다른 판의 꼬리가 남은 zip 은 앞의 온전한 한 벌을 푼다",
              st == "success" and sorted(p.name for p in (docs_out / TAILN).iterdir())
              == [f"{TAILN} discussion.docx"]
              and (docs_out / TAILN / f"{TAILN} discussion.docx").read_bytes() == DOC, st)

        # 회의록 폴더 — main 이 모으는 자리와 배치
        write_report(mod.SOURCE_DIR / "TSGR9_900" / "Report")
        argv = sys.argv
        sys.argv = ["extract_meetings.py", "--workers", "1", "--meeting", "TSGR9_900"]
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                mod.main()
                mod.main()
        finally:
            sys.argv = argv
        got = report_layout(mod.EXTRACT_DIR / "TSGR9_900" / "Report")
        check(f"{wg} p0 회의록 zip 은 하위 폴더까지 제 이름 폴더로 풀고 나머지 파일은 복사한다",
              got == REPORT_WANT, f"남음 {sorted(got - REPORT_WANT)} · 빠짐 {sorted(REPORT_WANT - got)}")
        logging.disable(logging.NOTSET)


def phase10(wg: str, source: Path | None) -> None:
    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-10/data-collection/02_extract_meeting.py"
    src = (source / f"p10_{wg}.py") if source else live
    mod = load(src, live, f"extract_meeting_p10_{wg}")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        # _configure_wg는 공용 axis의 source/derived 슬롯을 사용한다.
        # 이 시험은 같은 슬롯 구조를 임시 트리로 보낸다.
        mod._slots = lambda selected: (t / selected / "source", t / selected / "derived")
        docs_src = t / wg / "source" / "TSGR9_900" / "Docs"
        docs_src.mkdir(parents=True)
        docs_out = t / wg / "derived" / "TSGR9_900" / "Docs"
        (docs_src / f"{NUM}.zip").write_bytes(OUTER)
        (docs_src / "R9-9990003.zip").write_bytes(b"not an archive at all" * 4)
        (docs_src / f"{D64}.zip").write_bytes(D64_ZIP)
        (docs_src / "R9-9990005.zip").write_bytes(CUT)
        (docs_src / f"{TAILN}.zip").write_bytes(TAIL)
        (docs_src / f"{RARN}.zip").write_bytes(RAR_JUNK)
        mod.rar_archive = rar_stand_in()

        def run() -> str:
            out = io.StringIO()
            argv = sys.argv
            sys.argv = ["02_extract_meeting.py", "TSGR9_900", "--wg", wg]
            try:
                with contextlib.redirect_stdout(out):
                    mod.main()
            finally:
                sys.argv = argv
            return out.getvalue()

        got = docs_out / NUM / f"{NUM} discussion" / f"{NUM} discussion.docx"
        run()
        check(f"{wg} p10 처음 풀 때 안쪽 zip 도 푼다", got.is_file())
        check(f"{wg} p10 못 푼 바깥 zip 은 목적지를 남기지 않는다",
              not (docs_out / "R9-9990003").exists())
        here = docs_out / D64
        check(f"{wg} p10 Deflate64 zip 은 7z 로 풀고 안쪽 zip 도 푼다",
              (here / f"{D64} discussion.docx").is_file()
              and (here / f"{D64} discussion.docx").read_bytes() == DOC * 64
              and (here / "inner" / f"{NUM} discussion.docx").is_file())
        check(f"{wg} p10 7z 가 못 푼 RAR 는 rar_archive 로 연다",
              (docs_out / RARN / f"{RARN} discussion.doc").is_file())
        check(f"{wg} p10 잘린 zip 은 목적지를 남기지 않는다",
              not (docs_out / "R9-9990005").exists())
        tail = docs_out / TAILN
        check(f"{wg} p10 다른 판의 꼬리가 남은 zip 은 앞의 온전한 한 벌을 푼다",
              tail.is_dir() and sorted(p.name for p in tail.iterdir()) == [f"{TAILN} discussion.docx"]
              and (tail / f"{TAILN} discussion.docx").read_bytes() == DOC)

        shutil.rmtree(docs_out / NUM / f"{NUM} discussion", ignore_errors=True)
        here = docs_out / NUM
        (here / "._y.zip").write_bytes(INNER)
        (here / "bad.zip").write_bytes(b"not an archive at all" * 4)
        run()
        check(f"{wg} p10 이미 풀린 자리에서도 안쪽 zip 을 푼다", got.is_file())
        check(f"{wg} p10 잔재 zip 은 열지 않는다", not (here / "._y").exists())
        check(f"{wg} p10 못 푼 안쪽 zip 은 목적지를 남기지 않는다", not (here / "bad").exists())

        # 회의록 폴더 — 두 번 돌려도 같은 배치
        write_report(t / wg / "source" / "TSGR9_900" / "Report")
        run()
        run()
        got = report_layout(t / wg / "derived" / "TSGR9_900" / "Report")
        check(f"{wg} p10 회의록 zip 은 하위 폴더까지 제 이름 폴더로 풀고 나머지 파일은 복사한다",
              got == REPORT_WANT, f"남음 {sorted(got - REPORT_WANT)} · 빠짐 {sorted(REPORT_WANT - got)}")


def phase10_exit_contract(wg: str, source: Path | None) -> None:
    """실제 main과 CLI 진입부가 해제 실패를 후속 단계에 전달하는지 본다."""
    import ast
    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-10/data-collection/02_extract_meeting.py"
    src = (source / f"p10_{wg}.py") if source else live
    mod = load(src, live, f"extract_exit_p10_{wg}")
    tree = ast.parse(src.read_text(encoding="utf-8"), filename=str(src))
    entrypoint = compile(ast.Module(body=[tree.body[-1]], type_ignores=[]), str(src), "exec")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        mod._slots = lambda selected: (root / "source", root / "derived")
        scenarios = {
            "docs": {"Docs/R9-9990001.zip": CUT},
            "inner": {"Docs/R9-9990001.zip": zip_of({"broken.zip": CUT})},
            "report": {"Report/Draft.zip": CUT},
            "mixed": {"Docs/R9-9990001.zip": INNER, "Docs/R9-9990002.zip": CUT},
            "normal": {"Docs/R9-9990001.zip": INNER},
            "empty": {},
        }
        for index, (kind, files) in enumerate(scenarios.items(), 1):
            meeting = f"TSGR9_{910 + index}"
            source_dir = root / "source" / meeting
            source_dir.mkdir(parents=True)
            for rel, data in files.items():
                target = source_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            before = {p.relative_to(source_dir).as_posix(): p.read_bytes()
                      for p in source_dir.rglob("*") if p.is_file()}
            derived = root / "derived" / meeting
            derived.mkdir(parents=True)
            (derived / "unrelated.txt").write_bytes(b"keep")
            argv = sys.argv
            sys.argv = ["02_extract_meeting.py", meeting, "--wg", wg]
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    result = mod.main()
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        exec(entrypoint, {"__name__": "__main__", "main": mod.main})
                except SystemExit as error:
                    cli_result = error.code
                else:
                    cli_result = 0
            finally:
                sys.argv = argv
            want = 0 if kind == "normal" or (kind == "empty" and wg != "RAN1") else 1
            check(f"{wg} p10 {kind} main 실패 상태", result == want, repr(result))
            check(f"{wg} p10 {kind} CLI 실패 상태", cli_result == want, repr(cli_result))
            after = {p.relative_to(source_dir).as_posix(): p.read_bytes()
                     for p in source_dir.rglob("*") if p.is_file()}
            check(f"{wg} p10 {kind} 원문·무관 산출물 보존",
                  before == after and (derived / "unrelated.txt").read_bytes() == b"keep")
            if kind == "mixed":
                check(f"{wg} p10 실패와 함께 정상 기고도 처리",
                      (derived / "Docs/R9-9990001" / f"{NUM} discussion.docx").read_bytes() == DOC)


def phase10_resume_contract(wg: str, source: Path | None) -> None:
    """임의 파일·부분 추출·중단을 완료로 읽지 않고 기존 바이트를 보존한다."""
    from unittest.mock import patch
    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-10/data-collection/02_extract_meeting.py"
    mod = load(source / f"p10_{wg}.py" if source else live, live, f"extract_resume_{wg}")
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        mod._slots = lambda _: (root / "source", root / "derived")

        def run(meeting):
            with patch.object(sys, "argv", [str(live), meeting, "--wg", wg]), contextlib.redirect_stdout(io.StringIO()):
                return mod.main()

        for index, location in enumerate(["outer", "inner", "report"], 1):
            meeting = f"TSGR9_{950 + index}"
            relative = "Report/report.zip" if location == "report" else "Docs/document.zip"
            archive = root / "source" / meeting / relative
            archive.parent.mkdir(parents=True)
            body_zip = zip_of({"body.txt": b"body"})
            archive.write_bytes(zip_of({"inner.zip": body_zip}) if location == "inner" else body_zip)
            original = archive.read_bytes()
            destination = root / "derived" / meeting / Path(relative).with_suffix("")
            if location == "inner":
                destination.mkdir(parents=True)
                (destination / "inner.zip").write_bytes(body_zip)
                destination /= "inner"
            destination.mkdir(parents=True)
            note = destination / "unrelated.txt"
            note.write_bytes(b"keep")
            result = run(meeting)
            check(f"{wg} p10 {location} 부분 추출 보충·기존 파일 보존",
                  result == 0 and (destination / "body.txt").read_bytes() == b"body"
                  and note.read_bytes() == b"keep" and archive.read_bytes() == original)
            snapshot = {p: p.read_bytes() for p in (root / "derived" / meeting).rglob("*") if p.is_file()}
            check(f"{wg} p10 {location} 같은 ZIP 재실행 결과 보존",
                  run(meeting) == 0 and all(p.read_bytes() == data for p, data in snapshot.items()))

        archive = root / "source/TSGR9_960/Docs/document.zip"
        archive.parent.mkdir(parents=True)
        archive.write_bytes(zip_of({"a-added.txt": b"first", "body.txt": b"body"}))
        original = archive.read_bytes()
        destination = root / "derived/TSGR9_960/Docs/document"
        destination.mkdir(parents=True)
        body = destination / "body.txt"
        body.write_bytes(b"user changed")
        check(f"{wg} p10 충돌 전체 선검사·기존 바이트 보존",
              run("TSGR9_960") == 1 and body.read_bytes() == b"user changed"
              and not (destination / "a-added.txt").exists() and archive.read_bytes() == original)
        body.rename(destination / "user-preserved.txt")
        check(f"{wg} p10 충돌 분리 후 재시도", run("TSGR9_960") == 0
              and body.read_bytes() == b"body" and (destination / "user-preserved.txt").read_bytes() == b"user changed")

        for index, error_type in enumerate([OSError, KeyboardInterrupt], 1):
            meeting = f"TSGR9_{970 + index}"
            archive = root / "source" / meeting / "Docs/document.zip"
            archive.parent.mkdir(parents=True)
            archive.write_bytes(zip_of({"a.txt": b"first", "b.txt": b"second"}))
            original = archive.read_bytes()
            link = Path.hardlink_to
            calls = []

            def interrupted(target, source):
                calls.append(target)
                if len(calls) == 2:
                    raise error_type("synthetic publication failure")
                return link(target, source)

            try:
                with patch.object(Path, "hardlink_to", interrupted):
                    result = run(meeting)
            except KeyboardInterrupt:
                result = "interrupted"
            check(f"{wg} p10 {error_type.__name__} 실패·임시물 정리·재시도",
                  result == ("interrupted" if error_type is KeyboardInterrupt else 1)
                  and not list((root / "derived").rglob(".extract-*"))
                  and archive.read_bytes() == original and run(meeting) == 0)

        nested = root / "nested-control"
        nested.mkdir()
        (nested / "outer.zip").write_bytes(zip_of({"middle.zip": zip_of({"inner.zip": INNER})}))
        with contextlib.redirect_stdout(io.StringIO()):
            limited = mod.extract_inner_archives(nested, max_depth=0)
            normal = mod.extract_inner_archives(nested)
            with patch.object(mod, "resume_archive", wraps=mod.resume_archive) as resumed:
                repeated = mod.extract_inner_archives(nested)
        check(f"{wg} p10 깊이 한도에 남은 ZIP은 실패", limited["failed"] == 1)
        check(f"{wg} p10 재실행 중첩 ZIP은 각각 한 번만 대조",
              normal["failed"] == repeated["failed"] == 0 and resumed.call_count == 3)


def phase10_source_replacement_contract(wg: str, source: Path | None) -> None:
    """같은 원본 경로의 ZIP 내용이 바뀌면 기존 해제 결과의 충돌을 보고한다."""
    from unittest.mock import patch

    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-10/data-collection/02_extract_meeting.py"
    mod = load(source / f"p10_{wg}.py" if source else live, live, f"extract_replaced_{wg}")
    # 실제 Task1을 읽고 다운로드 경계만 대체한다. 해제는 실제 main을 호출한다.
    for key in [key for key in sys.modules if key.split(".")[0] in ("core", "validation")]:
        del sys.modules[key]
    pipeline_path = live.parents[1] / "pipelines/meeting_pipeline.py"
    saved_path = list(sys.path)
    try:
        pipeline = load(pipeline_path, pipeline_path, f"replacement_pipeline_{wg}")
    finally:
        sys.path[:] = saved_path
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        mod._slots = lambda _: (root / "source", root / "derived")

        def run(meeting):
            with patch.object(sys, "argv", [str(live), meeting, "--wg", wg]), contextlib.redirect_stdout(io.StringIO()):
                return mod.main()

        for index, location in enumerate(("outer", "inner", "report"), 1):
            meeting = f"TSGR9_{980 + index}"
            relative = "Report/report.zip" if location == "report" else "Docs/document.zip"
            archive = root / "source" / meeting / relative
            archive.parent.mkdir(parents=True)
            first = zip_of({"body.txt": b"original body"})
            second = zip_of({"a-added.txt": b"new file", "body.txt": b"replacement body"})
            archive.write_bytes(zip_of({"inner.zip": first}) if location == "inner" else first)
            initial = run(meeting)
            destination = root / "derived" / meeting / Path(relative).with_suffix("")
            body_directory = destination / "inner" if location == "inner" else destination
            # 사용자의 별도 파일도 충돌 처리 중 그대로 남아야 한다.
            note = body_directory / "user-note.txt"
            note.write_bytes(b"personal note")
            before = {path.relative_to(root / "derived" / meeting).as_posix(): path.read_bytes()
                      for path in (root / "derived" / meeting).rglob("*") if path.is_file()}
            archive.write_bytes(zip_of({"inner.zip": second}) if location == "inner" else second)
            replacement = archive.read_bytes()
            result = run(meeting)
            after = {path.relative_to(root / "derived" / meeting).as_posix(): path.read_bytes()
                     for path in (root / "derived" / meeting).rglob("*") if path.is_file()}
            check(f"{wg} p10 {location} 같은 원본 경로의 ZIP 교체 충돌·기존 결과 보존",
                  initial == 0 and result == 1 and before == after
                  and archive.read_bytes() == replacement and not (body_directory / "a-added.txt").exists())

            task = object.__new__(pipeline.MeetingPipeline)
            task._config = types.SimpleNamespace(wg=wg, source_dir=root / "source", derived_dir=root / "derived")
            task._ftp_folder, task._meeting_id, task._dry_run = meeting, f"{wg}#{980 + index}", False
            task._find_final_report = lambda: None
            calls, later = [], []
            task._unconverted_documents = lambda: later.append("transform selection") or []
            task._prepare_input_files = lambda: later.append("prepare inputs") or True

            def run_script(path, args, description):
                calls.append(path.name)
                if path.name == "01_download_meeting.py":
                    return {"downloaded": 1}
                if path.name == "02_extract_meeting.py":
                    return {} if run(meeting) == 0 else None
                later.append(path.name)
                return {}

            task._run_script = run_script
            with contextlib.redirect_stdout(io.StringIO()):
                outcome = task._task_1_collect()
            check(f"{wg} p10 {location} 실제 Task1 해제 충돌 이후 변환·입력 준비 호출 없음",
                  outcome is None and calls == ["01_download_meeting.py", "02_extract_meeting.py"]
                  and not later and archive.read_bytes() == replacement)

        # 기존 안쪽 ZIP 경로만 교체된 경우도 그 하위의 기존 문서를 덮어쓰지 않는다.
        nested = root / "nested-source"
        nested.mkdir()
        nested_zip = nested / "nested.zip"
        nested_zip.write_bytes(zip_of({"body.txt": b"old"}))
        with contextlib.redirect_stdout(io.StringIO()):
            original_result = mod.extract_inner_archives(nested)
        (nested / "nested/user-note.txt").write_bytes(b"keep")
        nested_zip.write_bytes(zip_of({"a-added.txt": b"new", "body.txt": b"changed"}))
        with contextlib.redirect_stdout(io.StringIO()):
            changed_result = mod.extract_inner_archives(nested)
        check(f"{wg} p10 기존 안쪽 ZIP의 교체도 충돌을 보고하고 추가 게시 없음",
              original_result["failed"] == 0 and changed_result["failed"] == 1
              and (nested / "nested/body.txt").read_bytes() == b"old"
              and (nested / "nested/user-note.txt").read_bytes() == b"keep"
              and not (nested / "nested/a-added.txt").exists())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path)
    args = ap.parse_args()
    RESULTS.clear()
    for wg in WGS:
        phase0(wg, args.source)
        phase10(wg, args.source)
        phase10_exit_contract(wg, args.source)
        phase10_resume_contract(wg, args.source)
        phase10_source_replacement_contract(wg, args.source)
    fails = 0
    for label, ok, detail in RESULTS:
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} {label}" + ("" if ok or not detail else f" ({detail})"))
    print(f"{len(RESULTS) - fails}/{len(RESULTS)} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
