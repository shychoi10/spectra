#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_feature_absence_vocabulary.py — 부재 표기와 근거 인용을 대조하는 게이트.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (`absence_vocabulary`)
Ontology: n/a (산출물 검증 도구)

표의 셀에 사용한 부재 표기를 선언된 축 및 대응 설명과 대조한다.
축 표기, 폐기된 표기, 적용 제외 표기와 인용 요건은 선언에서 읽는다.
인용이 필요한 축은 근거 열의 값이 비었거나 부재 표기인지 검사한다.
폐기된 표기는 셀 전체가 일치할 때 검사하며, 현행 축은 표기 또는 표기 뒤에 공백이 붙은 셀에서 센다.

`test_absence_gate.py`는 정상 입력과 항목별 변형 입력의 판정을 대조한다.

사용:
    python3 check_feature_absence_vocabulary.py
    python3 check_feature_absence_vocabulary.py --case-dir "path/to/case"

exit 0 = blocking 위반 0건 또는 케이스 없음(SKIP).
케이스가 있으나 판정이 없거나 blocking 위반이 있으면 exit 1.
LLM 호출: 0건.

## Changelog
- 1.0.0: 최초: 부재 축, 폐기 표기, 인용 요건, 부재 표기 설명 블록 검사.
- 1.1.0: 선언 처방 대조 추가 — 물러난 표기를 아직 쓰라고 적어 둔 선언 자리를 본다.
- 1.2.0: `absence.axis_assigned`(세는 자리) → `absence.axis_keyed`(맞대는 자리).
  종전 검사는 축 표기가 있으면 PASS, 없으면 SKIP으로 반환했다. 본문에 사용한 축과
  설명 표에 정의된 축을 대조해 설명이 없는 축을 FAIL로 보고하도록 바꿨다.
  축 표기 수는 PASS 메시지에 유지한다.
"""
from __future__ import annotations

__version__ = "1.2.0"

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
BLOCKING_TOKEN = "FEATURE-ABSENCE-VOCABULARY"
PRECONDITION_FAMILY = "artifact"


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(PROJECT_ROOT))
    except Exception:
        return str(p)


# ---------------------------------------------------------------------------
# Markdown 문서의 표 파싱
# ---------------------------------------------------------------------------

def plan_pages(case_dir: Path) -> list:
    """케이스 디렉토리 아래의 모든 Markdown 파일과 UTF-8 본문을 정렬해 반환한다."""
    out = []
    for p in sorted(case_dir.rglob("*.md")):
        out.append((p, p.read_text(encoding="utf-8")))
    return out


_ROW = re.compile(r"^\s*\|(.+)\|\s*$")


def _split(body: str) -> list:
    return [re.sub(r"\s+", " ", c.replace("\\|", "|")).strip()
            for c in re.split(r"(?<!\\)\|", body)]


def _is_rule(body: str) -> bool:
    return set(body.replace("|", "").replace(" ", "")) <= {"-", ":"}


def table_rows(text: str):
    """코드 펜스 밖의 표 데이터 행을 (줄 번호, 머리글, 셀 목록)으로 반환한다."""
    lines = text.split("\n")
    lines = ["" if fenced else line for line, fenced in zip(lines, fence_mask(lines))]
    header: list = []
    for i, line in enumerate(lines):
        m = _ROW.match(line)
        if not m:
            header = []
            continue
        body = m.group(1)
        if _is_rule(body):
            continue
        nxt = _ROW.match(lines[i + 1]) if i + 1 < len(lines) else None
        if nxt and _is_rule(nxt.group(1)):
            header = _split(body)
            continue
        yield (i + 1, header, _split(body))


def table_cells(text: str) -> list:
    return [(ln, c) for ln, _h, cells in table_rows(text) for c in cells]


def key_surfaces(pages: list, columns: list) -> set:
    """선언된 열 구성을 가진 표에서 첫 번째 셀의 표기 집합을 반환한다.

    표 제목이나 순서 대신 선언된 열 이름과 순서를 사용한다."""
    want = [str(c).strip() for c in columns]
    out = set()
    for _p, text in pages:
        for _ln, header, cells in table_rows(text):
            if header == want and cells and cells[0]:
                out.add(cells[0])
    return out


def row_evidence(header: list, cells: list, seats: set) -> str | None:
    """선언된 근거 열 중 첫 열의 값을 반환하고 해당 열이 없으면 None을 반환한다."""
    for i, name in enumerate(header):
        if name in seats and i < len(cells):
            return cells[i]
    return None


# ---------------------------------------------------------------------------
# 검사
# ---------------------------------------------------------------------------

def _scalar_paths(node, path=""):
    """중첩된 사전·리스트에서 문자열 값을 찾아 (설정 경로, 값)으로 반환한다."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _scalar_paths(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _scalar_paths(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


def retired_prescription_row() -> tuple:
    """폐기된 표기를 값으로 권고하는 YAML 선언의 위치를 보고한다.

    `absence_vocabulary`와 같은 블록은 제외하고, 나머지 문자열 값을
    폐기된 표기 집합과 완전 일치로 비교한다."""
    steps_dir = planning_common.AXIS_MAP_PATH.parent
    retired = set(plan_doc.absence_retired())
    if not retired:
        return ("absence.retired_surface_not_prescribed", "blocking", "SKIP",
                "물러난 표기 선언이 비어 있다 — 대조 불가(SKIP)")
    ledger = plan_doc.absence_vocabulary()
    hits, scanned = [], 0
    for f in sorted(steps_dir.glob("*.yaml")):
        try:
            doc = planning_common.load_yaml(f) if hasattr(planning_common, "load_yaml") else None
        except Exception:
            doc = None
        if doc is None:
            import yaml as _y
            doc = _y.safe_load(f.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            continue
        scanned += 1
        for top, sub in doc.items():
            if sub == ledger:          # 폐기 표기 목록 자체를 검사 대상 처방에서 제외한다.
                continue
            for path, val in _scalar_paths(sub, f"{top}"):
                if val.strip() in retired:
                    hits.append(f"{f.name}:{path} `{val.strip()}`")
    return ("absence.retired_surface_not_prescribed", "blocking",
            "FAIL" if hits else "PASS",
            (f"물러난 표기를 처방하는 선언 {len(hits)}자리 — " + "; ".join(hits[:5])
             + (f" 외 {len(hits) - 5}자리" if len(hits) > 5 else "")
             + " — 본문에서 걷어도 처방이 남으면 다음 회전에 되살아난다")
            if hits else
            f"선언 {scanned}종을 훑어 물러난 표기 {len(retired)}종을 처방하는 자리 0건")


def local_minting_row() -> tuple:
    """현행 축 표기를 직접 문자열로 적은 YAML 선언의 위치를 보고한다.

    `no_local_minting`이 활성화된 경우 `absence_vocabulary`와 같은 블록을
    제외한다. 나머지 문자열이 축 표기와 같거나 그 뒤에 공백이 붙으면 보고한다."""
    steps_dir = planning_common.AXIS_MAP_PATH.parent
    axes = plan_doc.absence_axes()
    if not axes:
        return ("absence.no_local_minting", "blocking", "SKIP",
                "축 표기 선언이 비어 있다 — 대조 불가(SKIP)")
    if not plan_doc.absence_binding().get("no_local_minting"):
        return ("absence.no_local_minting", "blocking", "SKIP",
                "absence_vocabulary.binding.no_local_minting 미선언 — 대조 불가(SKIP)")
    ledger = plan_doc.absence_vocabulary()
    surfaces = {v.strip() for v in axes.values() if str(v).strip()}
    hits, scanned = [], 0
    for f in sorted(steps_dir.glob("*.yaml")):
        import yaml as _y
        doc = _y.safe_load(f.read_text(encoding="utf-8"))
        if not isinstance(doc, dict):
            continue
        scanned += 1
        for top, sub in doc.items():
            if sub == ledger:
                continue
            for path, val in _scalar_paths(sub, str(top)):
                v = val.strip()
                if not any(v == sf or v.startswith(sf + " ") for sf in surfaces):
                    continue
                hits.append(f"{f.name}:{path} `{v}`")
    return ("absence.no_local_minting", "blocking", "FAIL" if hits else "PASS",
            (f"축 표기를 제 자리에 다시 적은 선언 {len(hits)}자리 — "
             + "; ".join(hits[:5]) + (f" 외 {len(hits) - 5}자리" if len(hits) > 5 else "")
             + " — 표기를 짓는 자리가 둘이면 축을 고친 날 한쪽만 옛 표기로 남는다. "
               "축 id 를 참조하고 표기는 조립하라")
            if hits else
            f"선언 {scanned}종을 훑어 축 표기 {len(surfaces)}종을 리터럴로 다시 적은 자리 0건")


def check_case(cd: Path) -> list:
    rows: list = []
    try:
        pages = plan_pages(cd)
    except (OSError, UnicodeDecodeError) as exc:
        return [("artifact.pages", "blocking", "FAIL", f"검사할 문서를 읽을 수 없음: {exc}")]
    if not pages:
        return [("artifact.pages", "blocking", "SKIP",
                 f"검사할 Markdown 문서가 없다: {_rel(cd)} — 대조 불가(SKIP)")]

    axes = plan_doc.absence_axes()                 # id → 표기
    surfaces = {v: k for k, v in axes.items()}     # 표기 → id
    retired = plan_doc.absence_retired()
    exempt = set(plan_doc.absence_exempt())
    need_cite = plan_doc.absence_citation_required()

    if not axes or not retired:
        return [("absence.declared", "blocking", "SKIP",
                 "absence_vocabulary 선언이 비어 있다 — 대조 불가(SKIP)")]

    # (1) 축 표기가 서로 겹치지 않는가. 한 표기가 두 축을 뜻하면 독자는 고를 수 없다.
    dup = [s for s in axes.values() if list(axes.values()).count(s) > 1]
    pre = [s for s in axes.values()
           for t in axes.values() if s != t and t.startswith(s)]
    rows.append(("absence.axis_surface_distinct", "blocking",
                 "FAIL" if (dup or pre) else "PASS",
                 f"축 {len(axes)}종 표기 {sorted(axes.values())} — "
                 + ("겹침: " + ", ".join(sorted(set(dup + pre))) if (dup or pre)
                    else "서로 겹치지 않는다")))

    # (2) 면제 표기를 제외하고 셀 전체가 폐기 표기와 일치하는지 검사한다.
    hits: list = []
    for path, text in pages:
        for ln, cell in table_cells(text):
            if cell in exempt:
                continue
            if cell in retired:
                hits.append((path, ln, cell))
    rows.append(("absence.retired_surface_gone", "blocking",
                 "FAIL" if hits else "PASS",
                 (f"물러난 표기가 칸 전체로 선 자리 {len(hits)}건 — "
                  + "; ".join(f"{_rel(p)}:{ln} `{c}`" for p, ln, c in hits[:5])
                  + (f" 외 {len(hits) - 5}건" if len(hits) > 5 else ""))
                 if hits else
                 f"물러난 표기 {len(retired)}종이 칸 전체로 선 자리 0건 "
                 f"(칸 {sum(len(table_cells(t)) for _, t in pages)}개 대조)"))

    # (3) 본문에 사용한 축 표기가 대응 설명 표에도 있는지 대조한다.
    axis_cells: list = []
    for path, text in pages:
        for ln, header, cells in table_rows(text):
            for cell in cells:
                for surf, aid in surfaces.items():
                    if cell == surf or cell.startswith(surf + " "):
                        axis_cells.append((path, ln, aid, cell, header, cells))
                        break
    key_cols = [str(c).strip() for c in (plan_doc.absence_key_block().get("columns") or [])]
    census = ", ".join(f"{a} {sum(1 for c in axis_cells if c[2] == a)}건" for a in sorted(axes))
    if not key_cols:
        rows.append(("absence.axis_keyed", "blocking", "SKIP",
                     "absence_vocabulary.key_block.columns 미선언 — 대조 불가(SKIP)"))
    elif not axis_cells:
        rows.append(("absence.axis_keyed", "blocking", "SKIP",
                     "축 표기를 단 칸이 한 건도 없다 — 대조 대상 0건(SKIP). 0건은 통과가 아니다"))
    else:
        keyed = key_surfaces(pages, key_cols)
        used = {axes[aid] for _p, _ln, aid, _c, _h, _cs in axis_cells}
        unkeyed = sorted(used - keyed)
        where = {s: next(f"{_rel(p)}:{ln}" for p, ln, aid, _c, _h, _cs in axis_cells
                         if axes[aid] == s) for s in unkeyed}
        rows.append(("absence.axis_keyed", "blocking",
                     "FAIL" if unkeyed else "PASS",
                     (f"부재 표기 설명 표가 뜻을 적지 않은 축 {len(unkeyed)}종 — "
                      + "; ".join(f"`{s}` ({where[s]})" for s in unkeyed)
                      + f" — 부재 표기 설명 표에 선 표기 {sorted(keyed)}. 표기를 통일해도 그 축의 "
                        f"뜻이 없으면 독자는 그 칸 앞에서 할 일을 모른다")
                     if unkeyed else
                     f"본문이 쓴 축 {len(used)}종 전부 부재 표기 설명 표에 뜻이 있다 "
                     f"(축 표기를 단 칸 {len(axis_cells)}건 — {census})"))

    # (4) 인용을 요구하는 축은 그 행의 근거 열에 인용을 달았는가.
    seats = {str(c).strip() for c in (plan_doc.body_citation().get("columns") or [])}
    subject = [c for c in axis_cells if c[2] in need_cite]
    graded = [(p, ln, cell, row_evidence(header, cells, seats))
              for p, ln, _a, cell, header, cells in subject]
    graded = [g for g in graded if g[3] is not None]
    if not graded:
        rows.append(("absence.cited_axis_grounded", "blocking", "SKIP",
                     f"인용을 요구하는 축({', '.join(sorted(need_cite))})이 근거 열을 둔 표에 "
                     f"선 자리 0건 — 대조 대상 없음(SKIP). 검사 대상 0건은 통과가 아니다."))
    else:
        bare = [(p, ln, c) for p, ln, c, ev in graded
                if not ev or ev in retired or ev in surfaces
                or any(ev.startswith(sf + " ") for sf in surfaces)]
        rows.append(("absence.cited_axis_grounded", "blocking",
                     "FAIL" if bare else "PASS",
                     (f"근거 열이 빈 자리 {len(bare)}/{len(graded)}건 — "
                      + "; ".join(f"{_rel(p)}:{ln} `{c}`" for p, ln, c in bare[:5]))
                     if bare else
                     f"인용을 요구하는 축 {len(graded)}건 전부 그 행의 근거 열에 인용이 있다"))

    # (5) 축의 뜻을 설명하는 블록의 선언된 제목이 코드 펜스 밖에 있는지 검사한다.
    heading = str(plan_doc.absence_key_block().get("heading") or "").strip()
    if not heading:
        rows.append(("absence.reader_key_present", "blocking", "SKIP",
                     "absence_vocabulary.key_block.heading 미선언 — 대조 불가(SKIP)"))
    else:
        where = []
        for p, text in pages:
            lines = text.split("\n")
            if any(heading in line for line, fenced in zip(lines, fence_mask(lines)) if not fenced):
                where.append(_rel(p))
        rows.append(("absence.reader_key_present", "blocking",
                     "PASS" if where else "FAIL",
                     f"부재 표기 설명 블록 `{heading}` — "
                     + (f"{', '.join(where)} 에 있다" if where
                        else "검사한 문서에 없다. 표기를 통일해도 뜻을 적지 않으면 "
                             "독자는 셋을 같은 것으로 읽는다")))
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
    ap = argparse.ArgumentParser(description="feature-planning 빈 자리 표기 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_absence_vocabulary v{__version__} ===")
    try:
        axes = plan_doc.absence_axes()
    except KeyError as e:
        print(f"[FAIL] blocking  (전체)/absence.declared — {e}")
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL 1건, exit 1")
        return 1
    print(f"표기 SoT : {_rel(planning_common.AXIS_MAP_PATH)} (축 {len(axes)}종 · "
          f"물러난 표기 {len(plan_doc.absence_retired())}종)")

    tally_pre: list = []
    for decl in (retired_prescription_row(), local_minting_row()):
        print(f"[{decl[2]}] {decl[1]:<8s} (선언)/{decl[0]} — {decl[3]}")
        tally_pre.append((decl[1], decl[2]))

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): {_rel(CASES_ROOT)} 케이스 0건. "
              f"이 실행은 아무것도 검증하지 않았다(무결성 근거 아님).")
        n_fail = sum(1 for t, st in tally_pre if t == "blocking" and st == "FAIL")
        print(f"\n[요약] 케이스 0건 / 선언 검사 {len(tally_pre)}건 — "
              f"검사 대상 없음(SKIP), blocking FAIL {n_fail}건")
        if n_fail:
            print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {n_fail}건, exit 1")
        return 1 if n_fail else 0

    tally: list = list(tally_pre)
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
