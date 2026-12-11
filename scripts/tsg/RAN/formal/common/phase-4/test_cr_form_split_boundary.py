"""phase-4 `find_cr_form_table` 의 분할 서식 경계 시험 (RAN1~5 CR 파서 다섯 벌).

서식 본문 한 벌을 표 둘로 나눈 모양마다 다섯 WG 파서가 서식 표를 찾는지(받음) 못 찾는지(거부)를 고정한다.
10행 하한은 서식 본문 이름 칸을 가진 표의 행만 더한다. 그래서 metadata 칸(Title · Source · … · Date)만 든
앞 표의 행은 세지 않고, 앞 표가 metadata 뿐인 5+9 · Date 6+8 은 거부된다(지원 범위 밖). 같은 행을 8+6 ·
10+4 · Date 7+7 로 나누면 뒤 표와 이어진 앞 표도 이름 칸을 가지므로 받는다. 인용 표뿐인 문서와 인용 표에
빈 문단 · filler 표가 붙은 문서는 거부하고, 인용 표 뒤에 온 통째 서식은 받는다. 글 있는 문단으로 끊긴
8+6 은 한 서식으로 잇지 않으므로 거부한다.
받은 경우는 파서가 쓰는 `cr_form_slot.form_value` 로 본문 네 칸이 제 값인지도 본다.

문서는 python-docx 로 메모리에서 만들고 저장 · 다시 열기만 한다. 산출물을 만들지 않는다.

사용:
    python3 scripts/tsg/RAN/formal/common/phase-4/test_cr_form_split_boundary.py
"""
import importlib.util
import io
import sys
from pathlib import Path

from docx import Document

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
FORMAL = ROOT / "scripts/tsg/RAN/formal"
sys.path.insert(0, str(FORMAL / "common"))
import cr_form_slot  # noqa: E402

PARSERS = {wg: FORMAL / wg / "phase-4/cr-parser" / ("01_parse_cr_documents.py" if wg == "RAN5"
                                                   else "02_parse_cr_documents.py")
           for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5")}

# 서식 한 벌 14행. Date 칸이 없고 Reason for change 가 6번째 행이다.
PLAIN = [("Title:", "AUDIT_TITLE"), ("Source to WG:", "Audit"), ("Work item code:", "AUDIT_WI"),
         ("Category:", "F"), ("Release:", "Rel-19"), ("Reason for change:", "REASON_MARKER"),
         ("Summary of change:", "SUMMARY_MARKER"), ("Consequences if not approved:", "CONSEQUENCE_MARKER"),
         ("Clauses affected:", "5.5a.3.2"), ("Other specs affected:", ""),
         ("Other core specifications", "38.104"), ("Test specifications", "38.521-1"),
         ("O&M specifications", "28.532"), ("", "")]
# Date 칸이 있어 Reason for change 가 7번째 행이다.
DATED = [("Title:", "AUDIT_TITLE"), ("Source:", "Audit"), ("Work item code:", "AUDIT_WI"), ("Category:", "F"),
         ("Release:", "Rel-19"), ("Date:", "2026-01-01"), ("Reason for change:", "REASON_MARKER"),
         ("Summary of change:", "SUMMARY_MARKER"), ("Consequences if not approved:", "CONSEQUENCE_MARKER"),
         ("Clauses affected:", "5.1"), ("Other specs affected:", "38.300"), ("Other related CRs:", "38.523-1"),
         ("O&M specifications", "28.541"), ("Other comments:", "AUDIT")]
QUOTE = [("Reason for change", "QUOTE"), ("Summary of change", "QUOTE"), ("Other", "QUOTE")]
FIELDS = {"reason for change": "REASON_MARKER", "summary of change": "SUMMARY_MARKER",
          "consequences if not approved": "CONSEQUENCE_MARKER"}

# (이름, 행, 나눌 자리, 두 표 사이 문단 글, 앞에 붙는 것, 받는가)
CASES = [
    ("통째", PLAIN, None, "", "header", True),
    ("8+6", PLAIN, 8, "", "header", True),
    ("10+4", PLAIN, 10, "", "header", True),
    ("5+9 (앞 표가 metadata 뿐)", PLAIN, 5, "", "header", False),
    ("Date 7+7", DATED, 7, "", "header", True),
    ("Date 6+8 (앞 표가 metadata 뿐)", DATED, 6, "", "header", False),
    ("글 있는 문단으로 끊긴 8+6", PLAIN, 8, "Change 1 technical body", "header", False),
    ("인용 표 뒤 통째", PLAIN, None, "", "quote", True),
    ("인용 표뿐", QUOTE, None, "", "none", False),
    ("인용 표 + 빈 문단 + filler 표", QUOTE + [("FILLER", "not a form")] * 9, 3, "", "none", False),
]


def table(doc, rows):
    t = doc.add_table(rows=len(rows), cols=len(rows[0]))
    for row, vals in zip(t.rows, rows):
        for cell, v in zip(row.cells, vals):
            cell.text = v


def make(rows, split, separator, prefix):
    d = Document()
    d.add_paragraph("3GPP TSG RAN AUDIT")
    if prefix == "header":
        table(d, [("38.101-1", "CR", "0001", "rev", "0", "Current version:", "19.1.0")])
    elif prefix == "quote":
        table(d, QUOTE)
        d.add_paragraph("Meaningful unrelated discussion boundary")
    for i, part in enumerate([rows] if split is None else [rows[:split], rows[split:]]):
        if i:
            d.add_paragraph(separator)
        table(d, part)
    buf = io.BytesIO()
    d.save(buf)
    buf.seek(0)
    return Document(buf)


def load(wg: str, path: Path):
    spec = importlib.util.spec_from_file_location(f"phase4_cr_parser_{wg}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    mods = {wg: load(wg, p) for wg, p in PARSERS.items()}
    failures = []
    verdicts = {}
    for name, rows, split, sep, prefix, expected in CASES:
        clauses = "5.1" if rows is DATED else "5.5a.3.2"
        for wg, mod in mods.items():
            found = mod.find_cr_form_table(make(rows, split, sep, prefix))
            verdicts.setdefault(name, {})[wg] = found is not None
            if (found is not None) != expected:
                failures.append(f"{wg} {name}: 기대 {'받음' if expected else '거부'}, 실제 "
                                f"{'받음' if found is not None else '거부'}")
                continue
            if found is None:
                continue
            want = dict(FIELDS, **{"clauses affected": clauses})
            for label, value in want.items():
                got = cr_form_slot.form_value(found, label)
                if got != value:
                    failures.append(f"{wg} {name}: {label} = {got!r}, 기대 {value!r}")
    for name, by_wg in verdicts.items():
        if len(set(by_wg.values())) != 1:
            failures.append(f"{name}: 다섯 WG 판정이 다르다 {by_wg}")
    for name, by_wg in verdicts.items():
        print(f"{'받음' if all(by_wg.values()) else '거부' if not any(by_wg.values()) else '갈림'}  {name}")
    if failures:
        print("\n".join(["FAIL"] + failures))
        return 1
    print(f"PASS {len(CASES)} 경우 × {len(PARSERS)} WG")
    return 0


if __name__ == "__main__":
    sys.exit(main())
