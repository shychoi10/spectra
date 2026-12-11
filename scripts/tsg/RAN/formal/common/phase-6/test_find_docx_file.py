"""Phase-6 `find_docx_file`·`tdoc_documents`·`parse_documents`를 RAN1~5 진입점으로 검사한다.

TDoc 폴더 하나에 문서 후보가 여럿일 때 어느 하나를 고르는지, 직속에 문서가 없을 때
하위 폴더를 탐색하는지, 본문 문서 뒤에 어느 표지를 추가하는지, 여러 문서를 합친 파싱 산출물의
문단 · 표 번호가 문서 하나씩 파싱한 것과 맞는지를 합성 폴더로 확인한다. 번호는 코퍼스에 없는 합성 번호다.
같은 회의에서 다른 TDoc의 원문이 복사된 폴더를 제외하는 규칙은 회의 단위로 적용하므로
`test_tdoc_copy_owner.py` 가 따로 시험한다.
합성 입력과 파싱 산출물은 검사 후 삭제되는 임시 폴더에만 작성한다. 실제 코퍼스는 변경하지 않는다.

사용:
    python3 scripts/tsg/RAN/formal/common/phase-6/test_find_docx_file.py
    python3 .../test_find_docx_file.py --source DIR   # DIR/parse_tdoc_lib_RAN{N}.py 작업본을 배포 자리에 놓은 것처럼 읽는다
"""
import argparse
import io
import sys
import tempfile
import types
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
WGS = ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5")
ZIP = b"PK\x03\x04" + bytes(26)
OLE = bytes.fromhex("d0cf11e0a1b11ae1") + bytes(24)


def zipped(tag: str, title: str = "") -> bytes:
    """내용이 서로 다른 ZIP 문서. 묶음은 바이트가 같은 사본을 한 번만 읽으므로 문서마다 바이트를 달리한다.
    `title` 이 있으면 그 Title 필드 문단을 본문 첫 줄로 둔다(표지 서신 판별용)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f"<w:document><w:body><w:p><w:r><w:t>Title: {title}</w:t></w:r></w:p>"
                                        f"<w:p><w:r><w:t>{tag}</w:t></w:r></w:p></w:body></w:document>")
    return buf.getvalue()

# (설명, 폴더 이름, {폴더 기준 상대 경로: 내용}, 기대하는 상대 경로 또는 None)
CASES = [
    ("후보 없음", "R1-9990001", {"notes.txt": ZIP}, None),
    ("후보 하나는 내용과 상관없이 그대로", "R1-9990001", {"R1-9990001.docx": OLE}, "R1-9990001.docx"),
    ("이름만 .docx 인 원본보다 ZIP 변환본", "R1-9990001",
     {"R1-9990001.docx": OLE, "R1-9990001.docx.docx": ZIP}, "R1-9990001.docx.docx"),
    ("제 번호 파일이 초안 CR 보다 먼저", "R1-9990001",
     {"38331_CR0001_(Rel-18)_R1-9990001.docx": ZIP, "R1-9990001 discussion.docx": ZIP},
     "R1-9990001 discussion.docx"),
    ("번호 구분자 변형도 제 번호", "R1-9990001",
     {"Annex.docx": ZIP, "R1_9990001_reply.docx": ZIP}, "R1_9990001_reply.docx"),
    ("번호 뒤에 숫자가 더 붙으면 제 번호가 아니다", "R1-9990001",
     {"R1-99900012.docx": ZIP, "Z draft.docx": ZIP}, "R1-99900012.docx"),
    ("줄기가 앞머리이면 짧은 쪽", "R1-9990001",
     {"R1-9990001 report annexes.docx": ZIP, "R1-9990001 report.docx": ZIP}, "R1-9990001 report.docx"),
    ("같은 줄기면 .docx 가 .docm 보다 먼저", "R1-9990001",
     {"R1-9990001.docm": ZIP, "R1-9990001.docx": ZIP}, "R1-9990001.docx"),
    ("나머지는 이름 차례", "R1-9990001",
     {"R1-9990001_rm.docx": ZIP, "R1-9990001_cl.docx": ZIP}, "R1-9990001_cl.docx"),
    ("AppleDouble · Word 소유자 파일은 후보가 아니다", "R1-9990001",
     {"._R1-9990001.docx": ZIP, "~$9990001.docx": ZIP, "x.docx": ZIP}, "x.docx"),
    ("직속에 문서가 없으면 하위 폴더로 내려간다", "R1-9990001",
     {"R1-9990001/R1-9990001 discussion.docx": ZIP}, "R1-9990001/R1-9990001 discussion.docx"),
    ("직속 파일이 zip 뿐이면 내려간다", "R1-9990001",
     {"R1-9990001.zip": ZIP, "R1-9990001/R1-9990001.docx": ZIP}, "R1-9990001/R1-9990001.docx"),
    ("직속 찌꺼기는 내려가는 것을 막지 않는다", "R1-9990001",
     {"~$9990001.docx": ZIP, "s/R1-9990001.docx": ZIP}, "s/R1-9990001.docx"),
    ("직속에 다른 형식의 바탕 문서가 있으면 내려가지 않는다", "R1-9990001",
     {"R1-9990001.pptx": ZIP, "R1-9990001/R1-9990001.docx": ZIP}, None),
    ("직속 문서가 있으면 하위 폴더는 보지 않는다", "R1-9990001",
     {"a.docx": ZIP, "R1-9990001/R1-9990001.docx": ZIP}, "a.docx"),
    ("__MACOSX 아래는 문서가 아니다", "R1-9990001",
     {"__MACOSX/R1-9990001/R1-9990001.docx": ZIP, "x/y.docx": ZIP}, "x/y.docx"),
    ("내려간 자리에서도 제 번호가 깊이보다 먼저", "R1-9990001",
     {"sub/CR draft.docx": ZIP, "sub/deep/R1-9990001 main.docx": ZIP}, "sub/deep/R1-9990001 main.docx"),
    ("제 번호끼리는 얕은 쪽", "R1-9990001",
     {"a/b/R1-9990001.docx": ZIP, "z/R1-9990001 v2.docx": ZIP}, "z/R1-9990001 v2.docx"),
    ("표지에만 제 번호가 붙어도 본문이 먼저", "R1-9990001",
     {"R1-9990001 38.999-090 cover page.docx": ZIP, "38999-090_cl.docx": ZIP}, "38999-090_cl.docx"),
    ("둘 다 제 번호면 이름 차례가 앞선 표지보다 본문", "R1-9990001",
     {"R1-9990001_Cover sheet.docx": ZIP, "R1-9990001 TR 38 999 (clean).docx": ZIP},
     "R1-9990001 TR 38 999 (clean).docx"),
    ("붙여 쓴 표지 이름도 표지", "R1-9990001",
     {"R1-9990001_coverpage38.999_v020.docx": ZIP, "R1-9990001_coversheet.docx": ZIP, "draft.docx": ZIP},
     "draft.docx"),
    ("coverage · discovery 는 표지가 아니다", "R1-9990001",
     {"R1-9990001 coverage enhancement.docx": ZIP, "annex.docx": ZIP},
     "R1-9990001 coverage enhancement.docx"),
    ("표지뿐이면 표지", "R1-9990001", {"R1-9990001_Cover.docx": ZIP}, "R1-9990001_Cover.docx"),
]

# (설명, 폴더 이름, {폴더 기준 상대 경로: 내용}, 기대하는 묶음 — 바탕 문서 다음 표지)
BUNDLES = [
    ("후보 없음은 빈 묶음", "R1-9990001", {"notes.txt": ZIP}, []),
    ("표지 이름 문서는 본문 뒤에 붙는다", "R1-9990001",
     {"R1-9990001 38.999-090 cover page.docx": zipped("c"), "38999-090_cl.docx": zipped("b")},
     ["38999-090_cl.docx", "R1-9990001 38.999-090 cover page.docx"]),
    ("표지끼리는 고르기 차례", "R1-9990001",
     {"R1-9990001_coversheet.docx": zipped("c2"), "R1-9990001_Cover.docx": zipped("c1"), "draft.docx": zipped("b")},
     ["draft.docx", "R1-9990001_Cover.docx", "R1-9990001_coversheet.docx"]),
    ("바이트가 같은 표지 사본은 한 번만", "R1-9990001",
     {"R1-9990001_Cover sheet.docx": zipped("b"), "R1-9990001 TR 38 999 (clean).docx": zipped("b")},
     ["R1-9990001 TR 38 999 (clean).docx"]),
    ("후보가 모두 표지면 바탕 문서 하나", "R1-9990001",
     {"R1-9990001_Cover sheet.docx": zipped("c2"), "R1-9990001_Cover.docx": zipped("c1")},
     ["R1-9990001_Cover.docx"]),
    ("ZIP 이 아닌 표지는 붙이지 않는다", "R1-9990001",
     {"R1-9990001_Cover.docx": OLE, "R1-9990001 main.docx": zipped("b")}, ["R1-9990001 main.docx"]),
    ("규격 본문에 밀린 표지 서신은 본문 뒤에 붙는다", "R1-9990001",
     {"R1-9990001.docx": zipped("l", "TS 38.999 v1.0.0 draft"), "38999-100-clean.docx": zipped("b")},
     ["38999-100-clean.docx", "R1-9990001.docx"]),
    ("규격 번호로 시작하지 않는 Title 은 표지 서신이 아니다", "R1-9990001",
     {"R1-9990001.docx": zipped("l", "pCR to TS 38.999"), "38999-100-clean.docx": zipped("b")},
     ["R1-9990001.docx"]),
    ("부속서 같은 다른 형제 문서는 묶음에 들지 않는다", "R1-9990001",
     {"R1-9990001 discussion.docx": zipped("b"), "annex.docx": zipped("a")}, ["R1-9990001 discussion.docx"]),
]


def write_folder(tmp: str, folder: str, files: dict) -> Path:
    d = Path(tmp) / folder
    d.mkdir()
    # 생성 순서를 뒤집어 파일 시스템의 iterdir() 반환 순서에 의존하는 구현을 검사한다.
    for name, data in reversed(list(files.items())):
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(data)
    return d


def docx_bytes(heading: str, lines: list[str], cells: list[str]) -> bytes:
    """python-docx 로 만든 문서 — 제목 문단 · 본문 문단 · 표 하나."""
    import docx
    doc = docx.Document()
    doc.add_heading(heading, level=1)
    for line in lines:
        doc.add_paragraph(line)
    table = doc.add_table(rows=1, cols=len(cells))
    for cell, text in zip(table.rows[0].cells, cells):
        cell.text = text
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def parse_bundle_case(lib) -> list[str]:
    """여러 문서의 파싱 결과를 합칠 때 문단 수 합·절 문단 인덱스 오프셋·연속 표 번호를 검사한다.

    `bundle_equation_sites`에서 사용하는 `paragraph_total`과 03의 `paragraph_count`도 비교한다.
    실패한 검사 항목의 이름을 반환한다.
    """
    with tempfile.TemporaryDirectory() as tmp:
        d = write_folder(tmp, "R1-9990001", {
            "R1-9990001 38.999-090 cover page.docx": docx_bytes("1 Cover", ["Reason for change"], ["a", "b"]),
            "38999-090_cl.docx": docx_bytes("1 Scope", ["Body text", "More body"], ["c", "d"]),
        })
        paths = lib.tdoc_documents(d)
        if len(paths) != 2:
            return [f"묶음 {len(paths)}건"]
        singles = [lib.TdocParser(p, "R1-9990001").parse() for p in paths]
        import tdoc_body_source_metadata
        # Synthetic IDs have no reviewed corpus projection; keep this test local.
        with patch.object(tdoc_body_source_metadata, "overlays", return_value={}):
            out = lib.parse_documents(paths, "R1-9990001")
        totals = [lib.TdocParser(p, "R1-9990001").paragraph_total() for p in paths]
        bad = []
        if out.paragraph_count != sum(s.paragraph_count for s in singles):
            bad.append("문단 수 합")
        if totals != [s.paragraph_count for s in singles]:
            bad.append("paragraph_total")
        base = singles[0].paragraph_count
        moved = [(s.start_idx + base, s.end_idx + base) for s in singles[1].sections]
        if [(s.start_idx, s.end_idx) for s in out.sections[len(singles[0].sections):]] != moved:
            bad.append("절 문단 번호")
        if [t.table_id for t in out.tables] != ["TBL-R1-9990001-001", "TBL-R1-9990001-002"]:
            bad.append(f"표 번호 {[t.table_id for t in out.tables]}")
        if lib.bundle_equation_sites(paths, "R1-9990001") != []:
            bad.append("수식 자리")
    return bad


def load(wg: str, source: Path | None) -> types.ModuleType:
    live = ROOT / "scripts/tsg/RAN/formal" / wg / "phase-6/tdoc-parser"
    src = (source / f"parse_tdoc_lib_{wg}.py") if source else live / "parse_tdoc_lib.py"
    sys.path.insert(0, str(live))
    try:
        mod = types.ModuleType(f"parse_tdoc_lib_{wg}")
        mod.__file__ = str(live / "parse_tdoc_lib.py")
        sys.modules[mod.__name__] = mod
        exec(compile(src.read_text(encoding="utf-8"), str(src), "exec"), mod.__dict__)
    finally:
        sys.path.remove(str(live))
    return mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path)
    args = ap.parse_args()
    fails = 0
    for wg in WGS:
        lib = load(wg, args.source)
        for why, folder, files, want in CASES:
            with tempfile.TemporaryDirectory() as tmp:
                d = write_folder(tmp, folder, files)
                got = lib.find_docx_file(d)
                got = got.relative_to(d).as_posix() if got else None
            ok = got == want
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'} {wg} {why}: {got!r}" + ("" if ok else f" (기대 {want!r})"))
        for why, folder, files, want in BUNDLES:
            with tempfile.TemporaryDirectory() as tmp:
                d = write_folder(tmp, folder, files)
                got = [p.relative_to(d).as_posix() for p in lib.tdoc_documents(d)]
            ok = got == want
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'} {wg} 묶음 · {why}: {got!r}" + ("" if ok else f" (기대 {want!r})"))
        bad = parse_bundle_case(lib)
        fails += bool(bad)
        print(f"{'PASS' if not bad else 'FAIL'} {wg} 묶음 파싱 잇기" + (f": {bad}" if bad else ""))
    total = len(WGS) * (len(CASES) + len(BUNDLES) + 1)
    print(f"{total - fails}/{total} 통과")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
