#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_feature_constant_column.py — 표의 상수 열과 요약 문구를 검사하는 게이트.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (`table_rendering.constant_column`)
Ontology: n/a (산출물 검증 도구)

선언된 최소 행수 이상의 표에서 모든 데이터 행의 값이 같은 열을 찾는다.
상수 열과 판정 열의 처리 기준, 최소 데이터 행수와 요약 문구는 선언에서 읽는다.
열을 요약했다고 쓴 문구와 바로 뒤 표의 머리글이 일치하는지도 검사한다.
계약 표의 상수 열은 공용 파서의 복원 요건에 맞춰 advisory로 보고한다.

`test_constant_column_gate.py`는 정상 입력과 항목별 변형 입력의 판정을 대조한다.

사용:
    python3 check_feature_constant_column.py
    CASE_DIR='/absolute/path/to/your/case'  # 실제 케이스 경로로 바꾼다.
    python3 check_feature_constant_column.py --case-dir "$CASE_DIR"

exit 0 = blocking 위반 0건 또는 케이스 없음(SKIP).
케이스가 있으나 판정이 없거나 blocking 위반이 있으면 exit 1.
LLM 호출: 0건.

## Changelog
- 1.1.0: 계약 표도 공용 파서가 복원하는 가역 접기 경로를 쓰도록 안내를 정합화. 판정 기준 유지.
- 1.0.0: 최초 — 상수 열 · 상수 판정 열 · 접기 문구 정합 세 blocking 행 + 계약 표 advisory.
"""
from __future__ import annotations

__version__ = "1.1.0"

import argparse
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import plan_doc  # noqa: E402
from markdown_structure import fence_mask  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
BLOCKING_TOKEN = "FEATURE-CONSTANT-COLUMN"
PRECONDITION_FAMILY = "artifact"
MAX_SHOWN = 6


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(PROJECT_ROOT))
    except Exception:
        return str(p)


# ---------------------------------------------------------------------------
# 코드 블록을 제외한 Markdown 본문에서 표를 추출한다
# ---------------------------------------------------------------------------

_ROW = re.compile(r"^\s*\|(.+)\|\s*$")


def _split(body: str) -> list:
    return [re.sub(r"\s+", " ", c.replace("\\|", "|")).strip()
            for c in re.split(r"(?<!\\)\|", body)]


def _is_rule(body: str) -> bool:
    return set(body.replace("|", "").replace(" ", "")) <= {"-", ":"}


def tables(text: str):
    """코드 블록 밖 표의 (머리글 줄번호, 머리글, 데이터 행)을 순서대로 반환한다.

    데이터 행의 열 수가 머리글과 달라지면 해당 표의 수집을 끝낸다.
    """
    lines = text.split("\n")
    lines = ["" if fenced else line for line, fenced in zip(lines, fence_mask(lines))]
    i = 0
    while i < len(lines):
        m = _ROW.match(lines[i])
        nxt = _ROW.match(lines[i + 1]) if i + 1 < len(lines) else None
        if not m or _is_rule(m.group(1)) or not nxt or not _is_rule(nxt.group(1)):
            i += 1
            continue
        header = _split(m.group(1))
        rows, j = [], i + 2
        while j < len(lines):
            rm = _ROW.match(lines[j])
            if not rm or _is_rule(rm.group(1)):
                break
            cells = _split(rm.group(1))
            if len(cells) != len(header):
                break
            rows.append(cells)
            j += 1
        yield (i + 1, header, rows)
        i = j


def plan_pages(case_dir: Path) -> list:
    out = []
    for p in sorted(Path(case_dir).rglob("*.md")):
        out.append((p, p.read_text(encoding="utf-8")))
    return out


# ---------------------------------------------------------------------------
# 선언에서 읽는 값
# ---------------------------------------------------------------------------

def contract_headers() -> list:
    """공용 파서가 요약된 열을 복원할 수 있는 계약 표의 머리글을 반환한다."""
    out = []
    for name in sorted(plan_doc.constant_column_contract_tables()):
        try:
            out.append([str(c).strip() for c in plan_doc.ledger_table(name)["columns"]])
        except KeyError:
            continue
    return out


def verdict_columns() -> set:
    """판정 종류 선언의 `verdict_column` 값을 모은다.

    `evidence_roles.verdict`는 역할 배치이므로 이 집합의 기준으로 사용하지 않는다.
    해당 역할에 배치된 집계 열과 실제 판정 열을 구분한다."""
    return {str(k["verdict_column"]).strip()
            for k in plan_doc.judgment_kinds() if k.get("verdict_column")}


def _form_re(form: str) -> re.Pattern:
    """설정된 요약 문구를 정규식으로 만들고 column·value를 추출하도록 한다."""
    parts, pos = [], 0
    for m in re.finditer(r"\{(column|value)\}", form):
        parts.append(re.escape(form[pos:m.start()]))
        parts.append(f"(?P<{m.group(1)}>.+?)" if m.group(1) == "column" else "(?P<value>.+)")
        pos = m.end()
    parts.append(re.escape(form[pos:]))
    return re.compile(r"^>\s*" + "".join(parts) + r"\s*$")


def fold_notes() -> list:
    cc = plan_doc.constant_column()
    return [_form_re(str(cc["note_form"])), _form_re(str(cc["empty_form"]))]


# ---------------------------------------------------------------------------
# 검사
# ---------------------------------------------------------------------------

def constant_columns(header: list, rows: list) -> list:
    return [c for i, c in enumerate(header) if len({r[i] for r in rows}) == 1]


def _where(hits: list) -> str:
    head = " · ".join(f"{f}:{ln} `{col}`({n}행)" for f, ln, col, n in hits[:MAX_SHOWN])
    return head + (f" … 외 {len(hits) - MAX_SHOWN}건" if len(hits) > MAX_SHOWN else "")


def check_case(case_dir: Path) -> list:
    rows: list = []
    cc = plan_doc.constant_column()
    min_rows = int(cc.get("min_rows") or 2)
    contracts = contract_headers()
    verdicts = verdict_columns()
    try:
        pages = plan_pages(case_dir)
    except (OSError, UnicodeDecodeError) as exc:
        return [("table.constant_column", "blocking", "FAIL", f"검사할 문서를 읽을 수 없음: {exc}")]

    reader_hits, contract_hits, verdict_hits = [], [], []
    n_tables = 0
    for p, text in pages:
        for ln, header, body in tables(text):
            if len(body) < min_rows:
                continue
            n_tables += 1
            const = constant_columns(header, body)
            if not const:
                continue
            bucket = contract_hits if header in contracts else reader_hits
            for col in const:
                bucket.append((_rel(p), ln, col, len(body)))
                if bucket is reader_hits and col in verdicts:
                    verdict_hits.append((_rel(p), ln, col, len(body)))

    if not n_tables:
        rows.append(("table.constant_column", "blocking", "SKIP",
                     f"데이터 행 {min_rows}개 이상인 표 0건 — 대조 불가(SKIP)"))
        rows.append(("table.constant_verdict", "blocking", "SKIP",
                     "판정 표 0건 — 대조 불가(SKIP)"))
    else:
        rows.append(("table.constant_column", "blocking",
                     "FAIL" if reader_hits else "PASS",
                     f"데이터 행 {min_rows}개 이상인 표 {n_tables}건 — "
                     + (f"모든 행이 같은 값인 열 {len(reader_hits)}건: {_where(reader_hits)}. "
                        "행을 가르지 않는 열은 표의 성질이므로 표 위에 한 번 적고 뺀다"
                        if reader_hits else "행을 가르지 않는 열 0건")))
        rows.append(("table.constant_verdict", "blocking",
                     "FAIL" if verdict_hits else ("SKIP" if not verdicts else "PASS"),
                     f"선언된 판정 열 {len(verdicts)}종 대조 — "
                     + (f"모든 행이 같은 판정인 표 {len(verdict_hits)}건: {_where(verdict_hits)}. "
                        "떨어질 수 없는 판정은 검사가 아니다 — 불변식 한 문장과 건수로 적는다"
                        if verdict_hits else
                        ("판정 열 선언 0종 — 대조 불가(SKIP)" if not verdicts
                         else "모든 행이 같은 판정인 표 0건"))))

    # 열 요약 문구가 가리키는 열이 바로 뒤 표의 머리글에 남아 있는지 검사한다.
    forms = fold_notes()
    notes, stale = 0, []
    for p, text in pages:
        lines = text.split("\n")
        lines = ["" if fenced else line for line, fenced in zip(lines, fence_mask(lines))]
        for i, line in enumerate(lines):
            m = next((r.match(line) for r in forms if r.match(line)), None)
            if not m:
                continue
            notes += 1
            nxt = next((h for ln, h, _b in tables("\n".join(lines[i + 1:])) if ln <= 3), None)
            if nxt and m.group("column") in nxt:
                stale.append((_rel(p), i + 1, m.group("column"), len(nxt)))
    rows.append(("table.fold_note_consistent", "blocking",
                 "FAIL" if stale else ("SKIP" if not notes else "PASS"),
                 f"접기 문구 {notes}건 — "
                 + (f"문구가 가리키는 열이 뒤 표에 그대로 남은 자리 {len(stale)}건: {_where(stale)}. "
                    "같은 값을 두 번 말한다" if stale
                    else ("접기 문구 0건 — 대조 불가(SKIP)" if not notes
                          else "전부 뒤 표 머리글에서 빠져 있다"))))

    rows.append(("table.contract_constant_column", "advisory",
                 "FAIL" if contract_hits else ("SKIP" if not n_tables else "PASS"),
                 f"계약 표 {len(contracts)}종(접힌 열은 공용 파서가 복원) — "
                 + (f"모든 행이 같은 값인 열 {len(contract_hits)}건: {_where(contract_hits)}. "
                    "복원 가능한 상수 열은 값을 표 위에 보존하고 접는다"
                    if contract_hits else
                    ("표 0건 — 대조 불가(SKIP)" if not n_tables
                     else "행을 가르지 않는 열 0건"))))
    return rows


def adjudicated(case_rows: list) -> int:
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def vacuous(case_rows: list) -> bool:
    if any(t == "blocking" and s == "FAIL" for _, t, s, _ in case_rows):
        return False
    return not adjudicated(case_rows)


def iter_cases(case_dir: str | None) -> list:
    if case_dir:
        return [Path(case_dir).resolve()]
    if not CASES_ROOT.is_dir():
        return []
    return planning_common.walk_case_dirs(CASES_ROOT)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 상수 열 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_constant_column v{__version__} ===")
    try:
        cc = plan_doc.constant_column()
    except KeyError as e:
        print(f"[FAIL] blocking  (전체)/table.declared — {e}")
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL 1건, exit 1")
        return 1
    print(f"규칙 SoT : {_rel(planning_common.AXIS_MAP_PATH)} "
          f"(최소 {cc.get('min_rows')}행 · 계약 표 {len(contract_headers())}종 · "
          f"판정 열 {len(verdict_columns())}종)")

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): {_rel(CASES_ROOT)} 케이스 0건. "
              f"이 실행은 아무것도 검증하지 않았다(무결성 근거 아님).")
        print("\n[요약] 케이스 0건 — 검사 대상 없음(SKIP)")
        return 0

    tally: list = []
    for cd in cases:
        if not cd.is_dir():
            print(f"[FAIL] blocking  {cd.name}/artifact.case_dir — 디렉토리 부재: {cd}")
            tally.append(("blocking", "FAIL"))
            continue
        label = planning_common.case_label(cd)
        print(f"\n--- case: {label} ---")
        case_rows = check_case(cd)
        case_rows.insert(0, planning_common.name_resolution_row(cd))
        for check, tier, status, detail in case_rows:
            print(f"[{status}] {tier:<8s} {label}/{check} — {detail}")
            tally.append((tier, status))
        if vacuous(case_rows):
            n_blocking = sum(1 for _, t, _, _ in case_rows if t == "blocking")
            print(f"[FAIL] blocking  {label}/case.nothing_adjudicated — "
                  f"blocking 검사 {n_blocking}건이 전부 SKIP 이거나 산출물 존재 확인뿐 — "
                  f"이 케이스는 아무것도 검증되지 않았다. 무검증은 통과가 아니다.")
            tally.append(("blocking", "FAIL"))

    blocking_fail = sum(1 for t, s in tally if t == "blocking" and s == "FAIL")
    adv_fail = sum(1 for t, s in tally if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 케이스 {len(cases)}건 / 검사 {len(tally)}건 — "
          f"PASS {sum(1 for _, s in tally if s == 'PASS')}, "
          f"FAIL {blocking_fail + adv_fail} (blocking {blocking_fail} / advisory {adv_fail}), "
          f"SKIP {sum(1 for _, s in tally if s == 'SKIP')}")
    if blocking_fail:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {blocking_fail}건, exit 1")
    return 1 if blocking_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
