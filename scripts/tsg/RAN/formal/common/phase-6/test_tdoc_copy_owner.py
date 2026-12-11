"""한 회의에서 동일한 원문이 복사된 TDoc 폴더의 문서 소유권 판정을 검사한다.

공용 규칙(`tdoc_copy_owner.foreign_copies`)과 제외된 폴더에서 원래 소유 문서를 다시
선택하는 규칙(`own_document`), 03에서 04·05로 전달하는 문서 경로 기록
(`sync_record`·`recorded_documents`)을 합성 문서와 대체 KG 응답으로 검사한다.
RAN1~5의 실제 03 `meeting_slots`를 호출하며 Neo4j 연결만 대체한다. 이 연결은 전달받은
회의 ID가 WG 규칙에 따라 정규화됐는지도 확인한다. 합성 번호·회의를 사용하고 모든 파일은
검사 후 삭제되는 임시 폴더에만 작성한다. 실제 코퍼스·파싱 산출물·KG는 변경하지 않는다.

사용:
    python3 scripts/tsg/RAN/formal/common/phase-6/test_tdoc_copy_owner.py
    python3 .../test_tdoc_copy_owner.py --source DIR   # DIR/lib_RAN{N}.py·DIR/p03_RAN{N}.py를 기존 모듈 경로 기준으로 읽는다
"""
import argparse
import io
import json
import sys
import tempfile
import types
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
COMMON = ROOT / "scripts/tsg/RAN/formal/common"
WGS = ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5")
sys.path.insert(0, str(COMMON))
import tdoc_copy_owner as own  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def docx(*paras: str, salt: str = "") -> bytes:
    """문단 텍스트를 담은 최소 DOCX를 만든다. `salt`는 파일 바이트를 구별하는 빈 XML 부품이다."""
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paras)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
        if salt:
            z.writestr(f"customXml/{salt}.xml", "")
    return buf.getvalue()


def number_of(name: str) -> str:
    return name.strip()


def foreign(files: dict[str, tuple[str, bytes]], titles: dict[str, str]) -> dict:
    """{번호: (파일 이름, 바이트)}를 임시 폴더에 작성해 소유권 규칙을 실행한다."""
    with tempfile.TemporaryDirectory() as tmp:
        picks = {}
        for n, (name, data) in files.items():
            d = Path(tmp) / n
            d.mkdir()
            (d / name).write_bytes(data)
            picks[n] = d / name
        asked = []

        def kg(nums):
            asked.append(list(nums))
            return {n: titles[n] for n in nums if n in titles}
        out = own.foreign_copies(picks, kg, number_of)
    return {n: (how, others) for n, (how, others) in out.items()}, asked


def rule_cases() -> None:
    A, B = "R9-9990001", "R9-9990002"
    doc = docx("Agenda item: 1", "Title: Discussion on beam reporting", "Source: x")
    got, asked = foreign({A: (f"{A}.docx", doc), B: (f"{B}.docx", doc)},
                         {A: "Discussion on beam reporting", B: "Reply LS on timing"})
    check("원문과 KG 제목이 일치하는 TDoc을 유지하고 다른 TDoc은 제외한다", got == {B: ("title", [A])}, repr(got))
    check("동일 바이트 그룹의 KG 제목만 한 번에 조회한다", asked == [[A, B]], repr(asked))

    cr = docx("CHANGE REQUEST", "Title:", "Correction on TS38.213 timing", "Source to WG: x")
    got, _ = foreign({A: (f"{A}.docx", cr), B: (f"{B}.docx", cr)},
                     {A: "Draft CR on something else", B: "Correction on TS 38.213 timing"})
    check("빈 제목 필드는 다음 문단에서 읽고 영문자·숫자 경계를 구분해 비교한다",
          got == {A: ("title", [B])}, repr(got))

    got, _ = foreign({A: (f"{B} discussion.docx", doc), B: (f"{B} discussion.docx", doc)},
                     {A: "Discussion on beam reporting", B: "Discussion on beam reporting"})
    check("제목이 모두 일치하면 다른 TDoc 번호로 시작하는 파일이 있는 폴더를 제외한다",
          got == {A: ("name", [B])}, repr(got))

    got, _ = foreign({A: (f"Draft{B} CR.docx", doc), B: (f"{B}.docx", doc)}, {})
    check("파일 이름의 초안 표시 뒤에서도 TDoc 번호를 식별한다", got == {A: ("name", [B])}, repr(got))

    got, _ = foreign({A: ("plan.docx", doc), B: ("annex.docx", doc)},
                     {A: "Discussion on beam reporting", B: "Discussion on beam reporting"})
    check("제목과 파일 이름으로 소유권을 판정할 수 없으면 모두 유지한다", got == {}, repr(got))

    got, _ = foreign({A: (f"{B}.docx", doc), B: (f"{A}.docx", doc)}, {})
    check("후보가 모두 제외되는 모순이 생기면 모두 유지한다", got == {}, repr(got))

    got, asked = foreign({A: (f"{A}.docx", doc), B: (f"{B}.docx", docx("Title: Discussion on beam reporting",
                                                                       salt="s"))},
                         {B: "Reply LS on timing"})
    check("바이트가 다르면 동일 문서로 묶지 않고 KG도 조회하지 않는다", got == {} and asked == [], repr((got, asked)))


def own_cases() -> None:
    mine = docx("Title: Reply LS on timing", salt="mine")
    theirs = docx("Title: Discussion on beam reporting")
    both = docx("Title: Discussion on beam reporting and reply LS on timing", salt="both")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "R9-9990002"
        folder.mkdir()
        pick = Path(tmp) / "R9-9990001.docx"
        pick.write_bytes(theirs)
        (folder / "R9-9990001.docx").write_bytes(theirs)
        (folder / "Reply LS.docx").write_bytes(mine)
        (folder / "~$Reply LS.docx").write_bytes(mine)
        (folder / "__MACOSX").mkdir()
        (folder / "__MACOSX" / "Reply LS.docx").write_bytes(mine)
        args = ([pick], "Reply LS on timing", ["Discussion on beam reporting"])
        got = own.own_document(folder, *args)
        check("제외된 폴더에서 해당 TDoc의 KG 제목에만 일치하는 원문을 다시 선택한다",
              got == folder / "Reply LS.docx", repr(got))
        (folder / "Second.docx").write_bytes(docx("Title: Reply LS on timing", salt="2"))
        got = own.own_document(folder, *args)
        check("후보가 둘이면 고르지 않는다", got is None, repr(got))
        (folder / "Second.docx").unlink()
        (folder / "Reply LS.docx").write_bytes(both)
        got = own.own_document(folder, [pick], "Reply LS on timing", ["Discussion on beam reporting"])
        check("다른 TDoc의 KG 제목에도 일치하는 원문은 다시 선택하지 않는다", got is None, repr(got))
        (folder / "Reply LS.docx").write_bytes(theirs)
        got = own.own_document(folder, *args)
        check("기존 선택 문서와 바이트가 같은 파일은 대체 후보에서 제외한다", got is None, repr(got))

        parsed = Path(tmp) / "parsed" / "R9-9990002"
        check("기록이 없으면 None", own.recorded_documents(parsed, folder) is None)
        own.sync_record(parsed, folder, [folder / "Reply LS.docx"])
        got = own.recorded_documents(parsed, folder)
        check("기록한 문서를 폴더 기준 상대 경로로 다시 읽는다", got == [folder / "Reply LS.docx"], repr(got))
        own.sync_record(parsed, folder, None)
        check("폴더 규칙대로 읽는 번호는 기록을 지운다",
              not (parsed / own.RECORD).exists() and own.recorded_documents(parsed, folder) is None)


def accepted_title_cases() -> None:
    """소유자 판정에도 namespace와 변경 추적을 해석한 현재 제목을 쓴다."""
    xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           '<w:body><w:p><w:r><w:t>Title: </w:t></w:r>'
           '<w:moveFrom><w:r><w:t>Former owner title</w:t></w:r></w:moveFrom>'
           '<w:moveTo><w:r><w:t>Current owner title</w:t></w:r></w:moveTo>'
           '</w:p></w:body></w:document>')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'tracked.docx'
        for label, source in (('변경 추적에서 옮겨진 이전 제목은 제외한다', xml),
                              ('XML namespace 접두사가 달라도 같은 제목을 읽는다',
                               xml.replace('w:', 'm:').replace('xmlns:w=', 'xmlns:m='))):
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('word/document.xml', source)
            check(label, own.doc_title(path) == 'Current owner title', own.doc_title(path))


def record_cases() -> None:
    """기록 파일 저장이 중단돼도 기존 JSON을 보존하고 기록 경로를 TDoc 폴더 안으로 제한한다."""
    from common import atomic_io

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder, parsed = root / "docs", root / "parsed"
        folder.mkdir()
        parsed.mkdir()
        rec = parsed / own.RECORD
        outside = root / "outside.docx"
        outside.write_bytes(b"outside")
        (folder / "escape.docx").symlink_to(outside)
        old = '{"documents": ["old.docx"]}\n'
        invalid = [str(outside), "../outside.docx", "escape.docx", "", ".", 42]
        for name in invalid:
            rec.write_text(json.dumps({"documents": [name]}), encoding="utf-8")
            try:
                own.recorded_documents(parsed, folder)
            except ValueError:
                check(f"잘못된 기록 경로 거절: {name!r}", True)
            else:
                check(f"잘못된 기록 경로 거절: {name!r}", False)
        for bad in ({"documents": "a.docx"}, {"documents": None}, []):
            rec.write_text(json.dumps(bad), encoding="utf-8")
            try:
                own.recorded_documents(parsed, folder)
            except ValueError:
                check(f"잘못된 기록 목록 거절: {bad!r}", True)
            else:
                check(f"잘못된 기록 목록 거절: {bad!r}", False)
        for document in (outside, folder / ".." / "outside.docx", folder / "escape.docx"):
            rec.write_text(old, encoding="utf-8")
            try:
                own.sync_record(parsed, folder, [document])
            except ValueError:
                check(f"폴더 밖 문서 게시 거절: {document.name}", rec.read_text() == old)
            else:
                check(f"폴더 밖 문서 게시 거절: {document.name}", False)

        absent = folder / "nested" / "missing.docx"
        own.sync_record(parsed, folder, [absent])
        check("아직 존재하지 않는 상대 문서 경로 계약 유지",
              own.recorded_documents(parsed, folder) == [absent] and not absent.exists())
        inside = folder / "inside.docx"
        inside.write_bytes(b"inside")
        alias = folder / "alias.docx"
        alias.symlink_to(inside)
        own.sync_record(parsed, folder, [alias])
        check("폴더 안으로 향하는 심볼릭 링크 허용", own.recorded_documents(parsed, folder) == [alias])

        for boundary in ("fsync", "replace"):
            for error in (OSError, KeyboardInterrupt):
                rec.write_text(old, encoding="utf-8")
                rec.chmod(0o640)
                try:
                    with patch.object(atomic_io.os, boundary, side_effect=error("injected")):
                        own.sync_record(parsed, folder, [absent])
                except error:
                    check(f"{boundary}/{error.__name__} 기존 기록과 임시 파일 정리",
                          rec.read_text() == old and sorted(parsed.iterdir()) == [rec])
                else:
                    check(f"{boundary}/{error.__name__} 예외 전달", False)
                own.sync_record(parsed, folder, [absent])
                check(f"{boundary}/{error.__name__} 재시도와 권한 보존",
                      own.recorded_documents(parsed, folder) == [absent]
                      and rec.stat().st_mode & 0o777 == 0o640)
        rec.unlink()
        rec.symlink_to(outside)
        try:
            own.sync_record(parsed, folder, [absent])
        except ValueError:
            check("기록 출력 심볼릭 링크 거절과 대상 바이트 보존", outside.read_bytes() == b"outside")
        else:
            check("기록 출력 심볼릭 링크 거절과 대상 바이트 보존", False)


class Session:
    def __init__(self, titles, seen):
        self.titles, self.seen = titles, seen

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def run(self, query, mid, nums):
        self.seen.append(mid)
        return [{"n": n, "title": self.titles[n]} for n in nums if n in self.titles]


class Driver:
    def __init__(self, titles):
        self.titles, self.seen = titles, []

    def session(self):
        return Session(self.titles, self.seen)


def load(path: Path, live: Path, name: str) -> types.ModuleType:
    """`path` 의 소스를 `live` 자리에 놓인 모듈처럼 읽는다."""
    mod = types.ModuleType(name)
    mod.__file__ = str(live)
    sys.modules[name] = mod
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), mod.__dict__)
    return mod


def wiring(wg: str, source: Path | None) -> None:
    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-6/tdoc-parser"
    sys.path.insert(0, str(live))
    try:
        sys.modules.pop("parse_tdoc_lib", None)
        load((source / f"lib_{wg}.py") if source else live / "parse_tdoc_lib.py",
             live / "parse_tdoc_lib.py", "parse_tdoc_lib")
        p03 = load((source / f"p03_{wg}.py") if source else live / "03_parse_full_scope.py",
                   live / "03_parse_full_scope.py", f"_p6_scope_test_{wg}")
    finally:
        sys.path.remove(str(live))
        sys.modules.pop("parse_tdoc_lib", None)

    A, B, C = (f"R{wg[-1]}-999000{i}" for i in (1, 2, 3))
    meeting = f"{wg}#100-bis-e"
    canonical_meeting = f"{wg}#100bis"
    doc = docx("Title: Discussion on beam reporting")
    with tempfile.TemporaryDirectory() as tmp:
        docs = Path(tmp) / "Docs"
        for n, name, data in ((A, f"{A}.docx", doc), (B, f"{A}.docx", doc),
                              (C, f"{C}.docx", docx("Title: Other", salt="c"))):
            (docs / n).mkdir(parents=True)
            (docs / n / name).write_bytes(data)
        drv = Driver({A: "Discussion on beam reporting", B: "Reply LS on timing"})
        slots, left, foreign_ = p03.meeting_slots(docs, meeting, drv)
        other = "R9-9990004"
        (docs / other).mkdir()
        (docs / other / f"{other}.docx").write_bytes(doc)
        scoped, rejected, _ = p03.meeting_slots(docs, meeting, drv)
        check(f"{wg} 다른 WG의 TDoc 번호는 파싱 대상에서 제외한다",
              other not in [n for _, _, n in scoped]
              and len(rejected["foreign_wg"]) == 1, repr(rejected["foreign_wg"]))
    check(f"{wg} meeting_slots가 다른 TDoc 원문의 사본을 파싱 대상에서 제외한다",
          [n for _, _, n in slots] == [A, C] and set(foreign_) == {B}
          and len(left["foreign_copy"]) == 1, repr(([n for _, _, n in slots], foreign_, left)))
    check(f"{wg} KG는 정규화한 회의 ID로 조회한다",
          drv.seen and set(drv.seen) == {canonical_meeting}, repr(drv.seen))

    # 파일 이름순 선택이 다른 TDoc의 사본을 고르더라도 같은 폴더의 원래 소유 문서를 다시 선택한다.
    with tempfile.TemporaryDirectory() as tmp:
        docs = Path(tmp) / "Docs"
        for n, name, data in ((A, f"{A}.docx", doc), (B, f"{A}.docx", doc),
                              (B, "Reply LS.docx", docx("Title: Reply LS on timing", salt="b"))):
            (docs / n).mkdir(parents=True, exist_ok=True)
            (docs / n / name).write_bytes(data)
        # KG 제목이 없으면 대체 원문의 소유권을 확인할 수 없어 파일 이름 판정으로 해당 폴더를 제외한다.
        before = p03.meeting_slots(docs, meeting, Driver({}))[2]
        drv = Driver({A: "Discussion on beam reporting", B: "Reply LS on timing"})
        regained: dict = {}
        slots, left, foreign_ = p03.meeting_slots(docs, meeting, drv, None, regained)
        got = {n: dx.name for _, dx, n in slots}
    check(f"{wg} 사전 조건: 기본 폴더 선택이 다른 TDoc의 사본을 고른다",
          before == {B: ("name", [A])}, repr(before))
    check(f"{wg} meeting_slots가 제외된 폴더에서 원래 소유 문서를 다시 선택한다",
          got == {A: f"{A}.docx", B: "Reply LS.docx"} and not foreign_ and not left["foreign_copy"]
          and set(regained) == {B} and regained[B].name == "Reply LS.docx",
          repr((got, foreign_, left["foreign_copy"], regained)))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path)
    args = ap.parse_args()
    rule_cases()
    own_cases()
    accepted_title_cases()
    record_cases()
    for wg in WGS:
        wiring(wg, args.source)
    fails = 0
    for label, ok, detail in RESULTS:
        fails += not ok
        print(f"{'PASS' if ok else 'FAIL'} {label}" + ("" if ok or not detail else f" ({detail})"))
    print(f"{len(RESULTS) - fails}/{len(RESULTS)} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
