#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""산출물의 한국어 표기를 단어집 판정과 조어 선언에 대조한다.

선언된 독자용 산출물에서 plan_doc.body_stems로 어간을 추출한다. 보호 어휘와 표기를
제외한 어간의 판정을 확인하고 생성 코드어휘·과번역 표기가 있으면 FAIL로 보고한다.
조어 경계는 plan_doc.coined_hit으로 검사한다. 검사 파일 목록과 백틱 제외 규칙은
plan_doc 선언을 따른다. 단어집의 항목 수와 기록 계수도 대조한다.
케이스별 본문 계수는 해당 케이스의 측정 기록에 적용한다. blocking FAIL이면 exit 1이다.

## Changelog
- 1.0.0: 본문 어간 판정·조어 대조·선언 표기 검사 추가.
- 1.1.0: 케이스 순회와 식별 판정 행을 공통 러너에 연결.
- 1.2.0: plan_doc.audience_body_files에서 검사 범위를 읽고 파일별 위반 수를 보고.
  계약 파일이 없으면 body.readable을 FAIL로 판정.
- 1.3.0: 단어집 구획별 항목 수와 source 계수를 대조. 다른 케이스의 계수는 SKIP.
- 1.4.0: case_measurements의 해당 케이스 계수를 검증하고 공유 어휘 판정은 보존."""
from __future__ import annotations

import argparse
import pathlib
import re
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import planning_common     # noqa: E402
import plan_doc  # noqa: E402

__version__ = "1.4.0"

BLOCKING_TOKEN = "FEATURE-TRANSLATION-LEXICON"

HERE = pathlib.Path(__file__).resolve()
REPO = next(p for p in HERE.parents if (p / ".git").exists())
STEPS = REPO / "docs" / "capability" / "feature-planning" / "steps"
AXIS_MAP = STEPS / "layer_axis_map.yaml"
LEXICON = STEPS / "translation_lexicon.yaml"
CASES_ROOT = REPO / "docs" / "capability" / "feature-planning" / "cases"

def _rel(p: pathlib.Path) -> str:
    try:
        return str(p.relative_to(REPO))
    except ValueError:
        return str(p)


def _load(path: pathlib.Path) -> dict:
    return planning_common.compose_absence_surfaces(
        yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def coined_hits(text: str, coined: list) -> dict:
    """제외 구간을 가린 뒤 plan_doc.coined_hit으로 줄별 조어를 찾아 표기별 위치를 반환한다."""
    masked = plan_doc.mask_exempt(text)
    hits: dict = {}
    for c in coined:
        for line in masked.splitlines():
            line = line.replace("|", " ")
            if plan_doc.coined_hit(line, c):
                hits.setdefault(c, []).append(line.strip()[:40])
    return hits


def surface_strings(node, path: str = ""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from surface_strings(v, f"{path}.{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from surface_strings(v, f"{path}[{i}]")
    elif isinstance(node, str):
        yield path, node


def check(case_dir: pathlib.Path) -> list:
    rows: list = []
    axis = _load(AXIS_MAP)
    av = axis.get("audience_vocabulary") or {}
    coined = [c["term"] for c in (av.get("coined_terms") or []) if c.get("term")]

    if not LEXICON.exists():
        rows.append(("lexicon.present", "blocking", "FAIL",
                     f"단어집이 없다: {_rel(LEXICON)} — 판정할 자리가 없으면 검사도 없다"))
        return rows
    lex = _load(LEXICON)
    verdict = {t["term"]: t.get("verdict") for t in (lex.get("terms") or []) if t.get("term")}
    rows.append(("lexicon.present", "blocking", "PASS",
                 f"단어집 {len(verdict)}종 판정 적재 — {_rel(LEXICON)}"))

    # 검사할 산출물 파일 목록은 audience_body_files 선언에서 읽는다.
    names = plan_doc.audience_body_files()
    missing = [n for n in names if not (case_dir / n).is_file()]
    if missing:
        rows.append(("body.readable", "blocking", "FAIL",
                     f"계약 산출물 {len(missing)}종 없음: " + " · ".join(missing)
                     + " — 선언이 계약 대상이라 적은 파일이 없으면 대조 대상이 0건이 되고,"
                       " 0건은 위반 없음과 구분되지 않는다"))
        return rows
    bodies = {n: (case_dir / n).read_text(encoding="utf-8") for n in names}
    body = "\n".join(bodies.values())
    rows.append(("body.readable", "blocking", "PASS",
                 f"계약 산출물 {len(names)}종 적재 — " + " · ".join(names)))

    # 1) 본문에서 추출한 어간 중 보호·선언 어휘를 제외하고 판정 누락을 검사한다.
    seen = plan_doc.body_stems(body)
    declared = set()
    for c in coined:
        declared.add(c)
    for t in (av.get("protected_terms") or []):
        declared.add(t["term"] if isinstance(t, dict) else str(t))
    for p, s in surface_strings(axis):
        if ("surface" in p or "_column" in p) and len(s) < 60:
            declared.update(re.findall(r"[가-힣]+", s))
    unjudged = sorted(st for st in seen if st not in declared
                      and (not isinstance(verdict.get(st), str) or not verdict[st].strip()))
    if unjudged:
        rows.append(("lexicon.every_stem_adjudicated", "blocking", "FAIL",
                     f"판정 없는 표기 {len(unjudged)}종: " + " · ".join(unjudged[:12])
                     + (" …" if len(unjudged) > 12 else "")
                     + " — 단어집에 한 줄을 얻기 전에는 본문에 남을 수 없다"))
    else:
        rows.append(("lexicon.every_stem_adjudicated", "blocking", "PASS",
                     f"본문 어간 {len(seen)}종 중 보호·선언 어휘를 제외한 항목에 미판정 0건"))

    # 2) 고쳐야 한다고 판정된 표기가 그대로 남아 있는가
    must_fix = sorted((st, verdict[st], seen[st]) for st in seen
                      if verdict.get(st) in ("생산자어휘", "과번역"))
    if must_fix:
        rows.append(("lexicon.no_flagged_term_in_body", "blocking", "FAIL",
                     f"고칠 표기 {len(must_fix)}종 / {sum(n for _, _, n in must_fix)}회 잔존: "
                     + " · ".join(f"{t}({v},{n})" for t, v, n in must_fix[:10])
                     + (" …" if len(must_fix) > 10 else "")))
    else:
        rows.append(("lexicon.no_flagged_term_in_body", "blocking", "PASS",
                     "생산자 어휘·과번역 판정 표기 0건"))

    # 3) 조어 대조 — 접두사가 붙어도 같은 낱말로 본다
    per_file = {n: coined_hits(t, coined) for n, t in bodies.items()}
    hits: dict = {}
    for n, h in per_file.items():
        for c, v in h.items():
            hits.setdefault(c, []).extend(f"{n}: {x}" for x in v)
    if hits:
        where = " · ".join(f"{n} {sum(len(v) for v in h.values())}건"
                           for n, h in per_file.items() if h)
        rows.append(("lexicon.coined_term_boundary", "blocking", "FAIL",
                     f"금지 조어 {len(hits)}종이 본문에 있다: "
                     + " · ".join(f"`{c}` {len(v)}건" for c, v in list(hits.items())[:6])
                     + f" — 접두사가 붙어도 같은 낱말이다 ({where})"))
    else:
        rows.append(("lexicon.coined_term_boundary", "blocking", "PASS",
                     f"금지 조어 {len(coined)}종, 접두·어미 양쪽 대조로 본문 0건"))

    # 4) 선언된 독자 표기 자체가 금지 조어를 품고 있는가
    bad = []
    for p, s in surface_strings(axis):
        if ("surface" not in p and "_column" not in p) or len(s) >= 60:
            continue
        for c in coined_hits(s, coined):
            bad.append(f"{p.lstrip('.')}={s!r}←{c}")
    if bad:
        rows.append(("lexicon.declared_surface_clean", "blocking", "FAIL",
                     f"선언 표기 {len(bad)}건이 금지 조어를 품었다: " + " · ".join(bad[:5])
                     + " — 선언은 검사 밖이므로 여기서 새면 본문 검사로는 잡히지 않는다"))
    else:
        rows.append(("lexicon.declared_surface_clean", "blocking", "PASS",
                     "렌더러가 쓰는 독자 표기 선언에 금지 조어 0건"))

    # 5) 구획 주석과 source에 기록된 계수를 실제 term 행 수와 대조한다.
    raw = LEXICON.read_text(encoding="utf-8")
    sections: list = []          # [구획 이름, 선언한 종수, 실제 행 수]
    counted, cur = 0, None
    for line in raw.splitlines():
        m = re.match(r"\s*#\s*──\s*(\S+)\s*\((\d+)종\)", line)
        if m:
            cur = [m.group(1), int(m.group(2)), 0]
            sections.append(cur)
            continue
        if re.match(r"\s*-\s*\{?\s*term:", line):
            counted += 1
            if cur is not None:
                cur[2] += 1
    src = lex.get("source") or {}
    stale = [f"{n} 구획 선언 {d}종 ≠ 실제 {a}종" for n, d, a in sections if d != a]
    in_sections = sum(a for _, _, a in sections)
    if in_sections != counted:
        stale.append(f"구획 합 {in_sections}종 ≠ 전체 행 {counted}종"
                     " — 어느 구획에도 들지 않은 행이 있다")
    if counted != len(verdict):
        stale.append(f"행 {counted}종 ≠ 판정 적재 {len(verdict)}종"
                     " — 같은 표기가 두 줄에 앉아 한쪽 판정이 묻혔다")
    if src.get("terms_recorded") != len(verdict):
        stale.append(f"terms_recorded 선언 {src.get('terms_recorded')} ≠ 실제 {len(verdict)}")
    if list(src.get("documents") or []) != list(names):
        stale.append(f"documents 선언 {list(src.get('documents') or [])}"
                     f" ≠ 계약 산출물 {list(names)}")
    if not sections:
        stale.append("구획 머리가 한 줄도 없다 — 셀 대상이 없으면 통과가 아니라 검사 부재다")
    if stale:
        rows.append(("lexicon.self_description_current", "blocking", "FAIL",
                     "단어집이 스스로 적은 수가 낡았다: " + " · ".join(stale)
                     + " — 손으로 적은 수는 행을 더할 때마다 낡는다"))
    else:
        rows.append(("lexicon.self_description_current", "blocking", "PASS",
                     f"자기기술 일치 — 구획 {len(sections)}개 계수 일치"
                     f" · terms_recorded {len(verdict)} · 계약 산출물 목록"))

    # 5-b) 공유 단어 판정과 케이스별 본문 측정값을 구분해 현재 케이스의 계수를 고른다.
    # source는 seen 계수의 원 출처이므로 새 케이스를 잴 때 그 수를 덮어쓰지 않는다.
    label = planning_common.case_label(case_dir)
    measured = (lex.get("case_measurements") or {}).get(label)
    if measured is None and src.get("case") == label:
        measured = src
    if measured is None:
        rows.append(("lexicon.self_description_stem_count", "blocking", "SKIP",
                     f"이 케이스({label!r})의 본문 실측 선언 없음 — source 의 "
                     f"{src.get('case')!r} 계수를 대신 쓰지 않았다"))
    elif (not isinstance(measured, dict)
          or list(measured.get("documents") or []) != list(names)):
        rows.append(("lexicon.self_description_stem_count", "blocking", "FAIL",
                     f"{label!r} 본문 실측 선언의 documents 가 계약 산출물 {list(names)}와 다르다"))
    elif measured.get("stems_in_body") != len(seen):
        rows.append(("lexicon.self_description_stem_count", "blocking", "FAIL",
                     f"stems_in_body 선언 {measured.get('stems_in_body')} ≠ 이 본문 실측 {len(seen)}"
                     f" — 선언이 가리키는 케이스가 바로 이 케이스인데 수가 다르다"))
    else:
        rows.append(("lexicon.self_description_stem_count", "blocking", "PASS",
                     f"stems_in_body {len(seen)}종 — 선언이 가리킨 케이스 {label!r} 본문과 일치"))
    return rows


PRECONDITION_FAMILY = "artifact"
_walk_cases = planning_common.walk_case_dirs

def iter_cases(case_dir: str | None) -> list:
    if case_dir:
        p = pathlib.Path(case_dir)
        if not p.is_absolute():
            p = (CASES_ROOT / case_dir) if not p.exists() else p.resolve()
        return [p]
    if not CASES_ROOT.is_dir():
        return []
    return _walk_cases(CASES_ROOT)


def adjudicated(case_rows: list) -> int:
    """artifact 계열을 제외하고 PASS·FAIL로 판정한 blocking 검사 수를 반환한다."""
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def main() -> int:
    ap = argparse.ArgumentParser(description="산출물 한국어 표기 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_translation_lexicon v{__version__} ===")
    print(f"단어집   : {_rel(LEXICON)}")
    print(f"케이스   : {_rel(CASES_ROOT)}")

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking  (전체) — 검사 대상 없음(SKIP): "
              f"{_rel(CASES_ROOT)} 가 없거나 케이스 디렉토리 0건. "
              f"이 실행은 아무것도 검증하지 않았다(무결성 근거 아님).")
        print("\n[요약] 케이스 0건 / 검사 0건 — 검사 대상 없음(SKIP), exit 0")
        return 0

    rows: list = []
    for cd in cases:
        if not cd.is_dir():
            print(f"[FAIL] blocking  {cd.name}/artifact.case_dir — 디렉토리 부재: {cd}")
            rows.append(("blocking", "FAIL"))
            continue
        label = planning_common.case_label(cd)
        print(f"\n--- case: {label} ---")
        case_rows = check(cd)
        case_rows.insert(0, planning_common.name_resolution_row(cd))
        for chk, tier, status, detail in case_rows:
            print(f"[{status}] {tier:<8s} {label}/{chk} — {detail}")
            rows.append((tier, status))
        has_fail = any(t == "blocking" and s == "FAIL" for _, t, s, _ in case_rows)
        if not has_fail and not adjudicated(case_rows):
            n_blocking = sum(1 for _, t, _, _ in case_rows if t == "blocking")
            print(f"[FAIL] blocking  {label}/case.nothing_adjudicated — "
                  f"blocking 검사 {n_blocking}건이 전부 SKIP 이거나 산출물 존재 확인뿐 — "
                  f"이 케이스는 아무것도 검증되지 않았다. 무검증은 통과가 아니다.")
            rows.append(("blocking", "FAIL"))

    bf = sum(1 for t, s in rows if t == "blocking" and s == "FAIL")
    af = sum(1 for t, s in rows if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 케이스 {len(cases)}건 / 검사 {len(rows)}건 — "
          f"PASS {sum(1 for _, s in rows if s == 'PASS')}, FAIL {bf + af} "
          f"(blocking {bf} / advisory {af}), SKIP {sum(1 for _, s in rows if s == 'SKIP')}")
    if bf:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {bf}건, exit 1")
    return 1 if bf else 0


if __name__ == "__main__":
    sys.exit(main())
