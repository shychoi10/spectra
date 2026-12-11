#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_feature_judgment_output.py — 기획 문서의 판정 표와 담당별 구성을 검사한다.

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml
      (`judgments` · `document_skeleton` · `owner_groups`)
Ontology: n/a (산출물 검증 도구)

판정 표의 필수 칸·판정어·미판정 건수, 회수 앵커의 수록 여부, 선행 조건과 순서,
목차, 담당별 항목 배치, 같은 축의 항목 종류별 배정 경로를 검사한다.
판정 내용의 정확성은 해당 원문과 대조하는 별도 검사·검토에서 확인한다.
선언이 허용한 fallback·축 소유 배정과 빈 담당 장의 없음 표기를 수용한다.

판정 종류·열 이름·담당·표기는 선언에서 읽는다. 배정 경로는 합성기를 호출하지 않고
선언에서 계산해 산출물과 대조한다. `test_judgment_output_gate.py`는 정상 입력과
변이 입력으로 판정 및 종료 코드를 대조한다.

사용:
    python3 check_feature_judgment_output.py                 # cases/ 전체 순회
    python3 check_feature_judgment_output.py --case-dir "docs/capability/feature-planning/cases/my-feature-case"

blocking FAIL이 있으면 exit 1, 나머지는 exit 0이다. 케이스 0건은 SKIP으로 보고하고,
케이스의 내용 판정이 모두 생략되면 `case.nothing_adjudicated`로 FAIL을 보고한다.
LLM 호출: 0건.

## Changelog
- 1.0.0: 최초 — 판정 꼴 · 종류 존재 · 앵커 수록 · 순서 정합 · 목차 · 담당 자족 · 태그 짝.
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import plan_doc  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
BLOCKING_TOKEN = "FEATURE-JUDGMENT-OUTPUT"
PRECONDITION_FAMILY = "artifact"

JUDGMENT_CONTENT_PREFIX = "judgment_"
NUMBER_PREFIX = re.compile(r"^\d+(?:\.\d+)*\.?\s+")
HEADING = re.compile(r"^(#{1,6})\s+(\S.*)$")


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(PROJECT_ROOT))
    except Exception:
        return str(p)


def _norm(title: str) -> str:
    """렌더러가 붙인 장 번호를 제거해 선언된 제목과 비교할 수 있게 한다."""
    return NUMBER_PREFIX.sub("", str(title or "").strip()).strip()


# ---------------------------------------------------------------------------
# 기획 문서의 본문 파일과 제목·표
# ---------------------------------------------------------------------------

def headings(lines: list) -> list:
    """(줄번호, 깊이, 제목). 코드 울타리 안은 제목이 아니다."""
    inside = plan_doc.fence_mask(lines)
    out = []
    for i, line in enumerate(lines):
        if inside[i]:
            continue
        m = HEADING.match(line)
        if m:
            out.append((i + 1, len(m.group(1)), m.group(2).strip()))
    return out


def chapter_level() -> int:
    lv = plan_doc.reader_split().get("split_level")
    try:
        return int(lv)
    except (TypeError, ValueError):
        return 0


def plan_page(case_dir: Path):
    """선언된 장 제목이 가장 많이 일치하는 본문 후보를 반환한다.

    본문 후보 파일명은 선언에서 읽고, 선언된 장 제목과의 일치 건수로 선택한다.
    분할 뷰와 본문 사이의 바이트 일치는 reader_split.binding에서 별도로 검사한다.
    """
    lv = chapter_level()
    want = {_norm(c.get("title")) for c in plan_doc.chapters() + plan_doc.appendices()}
    best = None
    for name in plan_doc.audience_body_files():
        p = case_dir / str(name)
        if not p.is_file():
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        lines = text.split("\n")
        hit = sum(1 for _ln, d, t in headings(lines) if d == lv and _norm(t) in want)
        if hit and (best is None or hit > best[2]):
            best = (p, lines, hit)
    return best


def chapter_spans(lines: list) -> dict:
    """선언된 장 id → (시작줄, 끝줄). 제목으로 맞대고, 번호는 보지 않는다."""
    lv = chapter_level()
    heads = [h for h in headings(lines) if h[1] <= lv]
    spans = {}
    for idx, (ln, depth, title) in enumerate(heads):
        if depth != lv:
            continue
        end = heads[idx + 1][0] - 1 if idx + 1 < len(heads) else len(lines)
        spans.setdefault(_norm(title), (ln, end))
    out = {}
    for c in plan_doc.chapters() + plan_doc.appendices():
        s = spans.get(_norm(c.get("title")))
        if s:
            out[str(c.get("id"))] = s
    return out


def block_span(lines: list, span: tuple, title: str):
    """장 안에서 제목 하나가 여는 구간. 다음 같은 깊이 이상 제목 앞에서 닫는다."""
    lv = chapter_level() + 1
    inner = [h for h in headings(lines) if span[0] < h[0] <= span[1]]
    for idx, (ln, depth, t) in enumerate(inner):
        if depth != lv or _norm(t) != _norm(title):
            continue
        end = span[1]
        for ln2, d2, _t2 in inner[idx + 1:]:
            if d2 <= lv:
                end = ln2 - 1
                break
        return (ln, end)
    return None


def region_tables(lines: list, region: tuple) -> list:
    lo, hi = region
    return plan_doc.tables(lines[lo:hi], offset=lo)


def region_text(lines: list, region: tuple) -> str:
    lo, hi = region
    return "\n".join(lines[lo:hi])


def judgment_blocks() -> list:
    """각 장의 content 선언에서 (장 선언, 판정 종류 ID) 목록을 추출한다."""
    kinds = {str(k.get("id")) for k in plan_doc.judgment_kinds()}
    out = []
    for c in plan_doc.chapters() + plan_doc.appendices():
        for key in (c.get("content") or []):
            s = str(key)
            if s.startswith(JUDGMENT_CONTENT_PREFIX):
                kid = s[len(JUDGMENT_CONTENT_PREFIX):]
                if kid in kinds:
                    out.append((c, kid))
    return out


def absence_starts() -> tuple:
    """없음 표기 세 갈래. 빈 판정 자리는 이 가운데 하나로 열린다."""
    return tuple(sorted({str(v) for v in (plan_doc.absence_axes() or {}).values() if str(v).strip()}))


def opens_with_absence(text: str, starts: tuple) -> bool:
    lines = text.split("\n")
    for raw, fenced in zip(lines, plan_doc.fence_mask(lines)):
        if fenced:
            continue
        s = raw.strip().lstrip("> ").strip()
        if s and any(s.startswith(a) for a in starts):
            return True
    return False


# ---------------------------------------------------------------------------
# 배정 경로 — 선언에서 다시 계산한다(합성기를 부르지 않는다)
# ---------------------------------------------------------------------------

def owner_view() -> dict:
    """담당 그룹 → {주체 표기, 총칭 주체 표기, 소유 축, side, order}."""
    actors = plan_doc.normative_actors()
    view = {}
    for g in plan_doc.owner_groups().get("groups") or []:
        gid = str(g.get("id") or "")
        if not gid:
            continue
        ids = {str(x) for x in (g.get("actors") or [])}
        surfaces = {s for s, a in actors.items() if str(a.get("id")) in ids}
        generic = {s for s in surfaces if [str(x) for x in (actors[s].get("axes") or [])] == ["*"]}
        owning = set()
        for s in surfaces:
            owning |= {str(x) for x in (actors[s].get("owning_axes") or [])}
        view[gid] = {"surfaces": surfaces, "generic": generic, "owning": owning,
                     "side": str(g.get("side") or ""), "order": g.get("order") or 0,
                     "surface": str(g.get("surface") or "")}
    return view


def route(row: dict, axis_id: str, view: dict) -> tuple:
    """항목 하나의 (담당 그룹, 배정 경로). `owner_groups.route` 가 연 세 경로 그대로다."""
    surface = str((row or {}).get("actor") or "").strip() if isinstance(row, dict) else ""
    def group_of(s):
        for gid, v in view.items():
            if s in v["surfaces"]:
                return gid
        return ""
    def axis_owner(aid):
        for gid, v in view.items():
            if str(aid) in v["owning"]:
                return gid
        return ""
    if surface:
        gid = group_of(surface)
        is_generic = any(surface in v["generic"] for v in view.values())
        if gid and not is_generic:
            return gid, "actor"
        ax = axis_owner(axis_id)
        if ax and gid and view[ax]["side"] == view[gid]["side"]:
            return ax, "axis"
        if gid:
            return gid, "actor"
    ax = axis_owner(axis_id)
    if ax:
        return ax, "axis"
    return plan_doc.owner_fallback(), "fallback"


def item_kinds() -> tuple:
    """합성 결과의 축별 항목 키: actions, bounds, completion."""
    return ("actions", "bounds", "completion")


def _case_object(case_dir: Path, name: str) -> dict | None:
    """파일 부재와 읽기·형식 오류를 구분한다. 오류는 해당 판정 행에서 FAIL로 보고한다."""
    p = case_dir / name
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not isinstance(d, dict):
        raise ValueError(f"{name} 루트는 객체여야 함")
    return d


def synth_axes(case_dir: Path) -> dict:
    d = _case_object(case_dir, "synthesis.json")
    if d is None:
        return {}
    ax = d.get("axes")
    if not isinstance(ax, dict):
        raise ValueError("synthesis.json axes는 객체여야 함")
    for aid, axis in ax.items():
        if not isinstance(axis, dict):
            raise ValueError(f"synthesis.json axes.{aid}는 객체여야 함")
        for key in item_kinds():
            if key in axis and (not isinstance(axis[key], list)
                                or any(not isinstance(row, dict) for row in axis[key])):
                raise ValueError(f"synthesis.json axes.{aid}.{key}는 객체 항목의 목록이어야 함")
    return ax


def joins(case_dir: Path) -> list:
    d = _case_object(case_dir, "retrieval_log.json")
    if d is None:
        return []
    v = d.get("cross_layer_joins")
    if not isinstance(v, list):
        raise ValueError("retrieval_log.json cross_layer_joins는 목록이어야 함")
    if any(not isinstance(row, dict) or not isinstance(row.get("anchor"), str)
           or not row["anchor"].strip() for row in v):
        raise ValueError("retrieval_log.json 각 교차 결과에는 비어 있지 않은 문자열 anchor가 필요함")
    return v


# ---------------------------------------------------------------------------
# 판정 행
# ---------------------------------------------------------------------------

def check_kinds_present(lines: list, spans: dict, starts: tuple) -> tuple:
    """각 판정 블록에 선언된 제목과 표 또는 없음 표기가 있는지 검사한다."""
    blocks = judgment_blocks()
    bad, seen = [], 0
    for chapter, kid in blocks:
        cid = str(chapter.get("id"))
        title = str(plan_doc.judgment_kind(kid).get("title") or "")
        span = spans.get(cid)
        if not span:
            bad.append(f"{cid}: 장 자체가 지면에 없다")
            continue
        if not title:
            bad.append(f"{cid}/{kid}: judgments.kinds[{kid}].title 미선언")
            continue
        reg = block_span(lines, span, title)
        if not reg:
            bad.append(f"{cid}/{kid}: 판정 제목 `{title}` 없음")
            continue
        cols = plan_doc.judgment_columns(kid)
        has_table = any(t["columns"] == cols and t["rows"] for t in region_tables(lines, reg))
        seen += int(has_table)
        if not has_table and not opens_with_absence(region_text(lines, reg), starts):
            bad.append(f"{cid}/{kid}: 표도 없음 표기도 없다")
    missing_kind = [str(k.get("id")) for k in plan_doc.judgment_kinds()
                    if not str(k.get("title") or "").strip()
                    or not any(_norm(str(k["title"])) in _norm(t)
                               for _ln, _d, t in headings(lines))]
    if not blocks:
        return ("judgment.kinds_present", "blocking", "FAIL",
                "어느 장도 판정 블록을 선언하지 않았다 — 검사 대상 0건은 통과가 아니다. "
                "document_skeleton.chapters[].content 에 판정이 없으면 산출물은 전사다")
    if missing_kind:
        bad.append(f"선언된 판정 종류인데 지면 어디에도 제목이 없다: {', '.join(missing_kind)}")
    if bad:
        return ("judgment.kinds_present", "blocking", "FAIL",
                f"판정 자리 {len(bad)}건 미성립 / 선언 {len(blocks)}건 — " + "; ".join(bad[:6]))
    return ("judgment.kinds_present", "blocking", "PASS",
            f"선언된 판정 자리 {len(blocks)}건 전부 제목과 표(또는 없음 표기)를 갖췄다 "
            f"(표를 실제로 세운 자리 {seen}건 · 판정 종류 {len(plan_doc.judgment_kinds())}종)")


def check_rows_adjudicated(lines: list, spans: dict) -> tuple:
    """판정 행의 필수 역할·판정어와 미판정 건수 공개를 선언에 따라 검사한다."""
    bad, graded, tables_seen = [], 0, 0
    for chapter, kid in judgment_blocks():
        cid = str(chapter.get("id"))
        span = spans.get(cid)
        title = str(plan_doc.judgment_kind(kid).get("title") or "")
        if not span or not title:
            continue
        reg = block_span(lines, span, title)
        if not reg:
            continue
        cols = plan_doc.judgment_columns(kid)
        roles = plan_doc.judgment_roles(kid)
        verdicts = set(plan_doc.judgment_verdicts(kid).values())
        undecided = plan_doc.judgment_verdicts(kid).get("undecided")
        kind = plan_doc.judgment_kind(kid)
        why_col = str(kind.get("why_column") or "")
        why_kinds = {str(v) for v in (kind.get("why_kinds") or {}).values()}
        for t in region_tables(lines, reg):
            if t["columns"] != cols:
                continue
            tables_seen += 1
            n_und = 0
            for r in t["rows"]:
                graded += 1
                m = plan_doc.row_map(t, r)
                for role, col in roles.items():
                    if col is None:
                        continue
                    if col not in cols:
                        bad.append(f"{cid}/{kid}: 역할 {role} 이 가리키는 열 `{col}` 이 표에 없다")
                        continue
                    if not str(m.get(col, "")).strip():
                        bad.append(f"{cid}/{kid}:{t['line'] + 1} 역할 {role}(`{col}`) 칸이 비었다 "
                                   f"— 한 칸이라도 비면 그 행은 판정이 아니라 전사다")
                vcol = roles.get("verdict")
                v = str(m.get(vcol, "")).strip() if vcol else ""
                if verdicts and v and v not in verdicts:
                    bad.append(f"{cid}/{kid}:{t['line'] + 1} 판정어 `{v}` 가 선언 밖이다")
                if undecided and v == undecided:
                    n_und += 1
                if why_kinds and why_col and why_col in cols:
                    w = str(m.get(why_col, "")).strip()
                    if w and w not in why_kinds:
                        bad.append(f"{cid}/{kid}:{t['line'] + 1} `{why_col}` 칸 `{w}` 가 선언 밖이다")
            rule_role = roles.get("rule")
            const = str(kind.get("constant_rule") or "").strip()
            if rule_role is None and t["rows"]:
                if not const:
                    bad.append(f"{cid}/{kid}: 도출 규칙이 열에도 없고 constant_rule 선언도 없다")
                elif const not in region_text(lines, reg):
                    bad.append(f"{cid}/{kid}: 표 아래에 도출 규칙 문장이 없다")
            if n_und:
                body = "\n".join(ln for ln in region_text(lines, reg).split("\n")
                                 if not ln.lstrip().startswith("|"))
                if not any(undecided in ln and str(n_und) in ln and str(len(t["rows"])) in ln
                           for ln in body.split("\n")):
                    bad.append(f"{cid}/{kid}: 판정 못 한 {n_und}건을 세어 밝힌 줄이 없다 "
                               f"(전체 {len(t['rows'])}건) — 빼면 판정률이 늘 100% 로 보인다")
    if not graded:
        return ("judgment.rows_adjudicated", "blocking", "FAIL",
                "판정 행이 한 건도 없다 — 검사 대상 0건은 통과가 아니다")
    if bad:
        return ("judgment.rows_adjudicated", "blocking", "FAIL",
                f"판정 행 결함 {len(bad)}건 / 표 {tables_seen}장 · 행 {graded}건 — "
                + "; ".join(bad[:6]))
    return ("judgment.rows_adjudicated", "blocking", "PASS",
            f"판정 표 {tables_seen}장 · 행 {graded}건 전부 선언된 필수 역할을 채웠고 판정어가 선언 안이며, "
            f"판정 못 한 것을 세어 밝혔다")


def check_anchor_recorded(case_dir: Path, lines: list, spans: dict) -> tuple:
    """cross_layer_joins에서 회수한 앵커가 산출물의 앵커 표에 모두 있는지 검사한다."""
    decl = plan_doc.anchor_index()
    cols = [str(c) for c in (decl.get("columns") or [])]
    name_col = str(decl.get("name_column") or "")
    if not cols or not name_col:
        return ("judgment.anchor_recorded", "blocking", "SKIP",
                "judgments.anchor_index 미선언 — 대조 불가(SKIP). 검사 대상 0건은 통과가 아니다")
    try:
        got = joins(case_dir)
    except (OSError, ValueError) as exc:
        return ("judgment.anchor_recorded", "blocking", "FAIL",
                f"회수 기록 읽기·형식 오류: {type(exc).__name__}: {exc}")
    if not got:
        return ("judgment.anchor_recorded", "blocking", "SKIP",
                "회수 기록에 축 교차 결과 0건 — 대조 대상 없음(SKIP)")
    want = {str(j.get("anchor")).strip() for j in got
            if isinstance(j, dict) and str(j.get("anchor") or "").strip()}
    listed, where = set(), None
    for cid, span in spans.items():
        for t in plan_doc.tables(lines[span[0]:span[1]], offset=span[0]):
            if t["columns"] != cols:
                continue
            where = cid
            for r in t["rows"]:
                v = str(plan_doc.row_map(t, r).get(name_col, "")).strip().strip("`").strip()
                if v:
                    listed.add(v)
    if where is None:
        return ("judgment.anchor_recorded", "blocking", "FAIL",
                f"이름 색인 표가 산출물에 없다 — 회수한 앵커 {len(want)}종이 갈 자리가 없다. "
                f"회수량과 수록량의 차이가 사라지면 안 뒤진 것과 안 실은 것이 한 모양이 된다")
    missing = sorted(want - listed)
    if missing:
        return ("judgment.anchor_recorded", "blocking", "FAIL",
                f"회수한 앵커 {len(missing)}/{len(want)}종이 이름 색인(`{where}`)에 없다 — "
                + ", ".join(f"`{m}`" for m in missing[:8]))
    return ("judgment.anchor_recorded", "blocking", "PASS",
            f"축 교차 {len(got)}건이 건진 앵커 {len(want)}종 전부 이름 색인(`{where}`) "
            f"{len(listed)}행 안에 있다")


def check_order_consistency(lines: list, spans: dict) -> tuple:
    """번호 순서가 그 문서가 스스로 적은 종속 관계와 맞는가."""
    kid = None
    for _c, k in judgment_blocks():
        if plan_doc.judgment_kind(k).get("satisfier_column"):
            kid = k
            break
    if not kid:
        return ("judgment.order_consistency", "blocking", "SKIP",
                "선행 관계를 적는 판정 종류가 선언에 없다 — 대조 불가(SKIP)")
    kind = plan_doc.judgment_kind(kid)
    cols = plan_doc.judgment_columns(kid)
    step_col = str(kind.get("step_column") or "")
    sat_col = str(kind.get("satisfier_column") or "")
    vcol = str(kind.get("verdict_column") or "")
    vmap = plan_doc.judgment_verdicts(kid)
    bad, n = [], 0
    for cid, span in spans.items():
        for t in plan_doc.tables(lines[span[0]:span[1]], offset=span[0]):
            if t["columns"] != cols:
                continue
            for r in t["rows"]:
                m = plan_doc.row_map(t, r)
                step = re.findall(r"\d+", str(m.get(step_col, "")))
                sats = re.findall(r"\d+", str(m.get(sat_col, "")))
                v = str(m.get(vcol, "")).strip()
                if not step:
                    bad.append(f"{cid}:{t['line'] + 1} 단계 번호를 읽을 수 없다")
                    continue
                n += 1
                s = int(step[0])
                if not sats:
                    if v != vmap.get("undecided"):
                        bad.append(f"{cid}:{t['line'] + 1} 만족 단계 지목이 없는데 판정이 `{v}`")
                    continue
                inverted = [x for x in sats if int(x) >= s]
                want = vmap.get("inverted") if inverted else vmap.get("consistent")
                if inverted:
                    bad.append(f"{cid}:{t['line'] + 1} 단계 {s} 의 선행 조건을 단계 "
                               f"{', '.join(inverted)} 가 만족시킨다 — 번호가 종속의 반대다")
                elif v != want:
                    bad.append(f"{cid}:{t['line'] + 1} 판정 `{v}` 가 계산과 어긋난다(`{want}` 이어야)")
    if not n:
        return ("judgment.order_consistency", "blocking", "FAIL",
                "순서 판정 표가 산출물에 없다 — 검사 대상 0건은 통과가 아니다")
    if bad:
        return ("judgment.order_consistency", "blocking", "FAIL",
                f"순서 어긋남 {len(bad)}/{n}행 — " + "; ".join(bad[:6]))
    return ("judgment.order_consistency", "blocking", "PASS",
            f"순서 판정 {n}행 전부 만족 단계가 종속 단계보다 앞선 번호이고 판정 칸이 그와 일치한다")


def check_entry_points(lines: list, spans: dict) -> tuple:
    """목차가 있고, 목차가 선언된 장 전부를 순서대로 가리키며, 그 자리가 실제로 있는가."""
    nav = plan_doc.navigation()
    cols = [str(c) for c in (nav.get("columns") or [])]
    if not cols:
        return ("navigation.entry_points", "blocking", "SKIP",
                "document_skeleton.navigation.columns 미선언 — 대조 불가(SKIP)")
    title_col = None
    for c in cols:
        if c not in (str(nav.get("place_column") or ""), str(nav.get("owner_column") or ""),
                     str(nav.get("count_column") or "")):
            title_col = c
            break
    if not title_col:
        return ("navigation.entry_points", "blocking", "SKIP",
                "목차 열 가운데 장 이름을 담는 열을 선언에서 가릴 수 없다(SKIP)")
    toc = None
    for cid, span in spans.items():
        for t in plan_doc.tables(lines[span[0]:span[1]], offset=span[0]):
            if t["columns"] == cols:
                toc = (cid, t)
                break
        if toc:
            break
    if not toc:
        return ("navigation.entry_points", "blocking", "FAIL",
                "목차 표가 산출물에 없다 — 목차 없는 산출물은 독자가 제 몫을 찾는 데 "
                "직접 검색보다 느리다")
    cid, t = toc
    listed = [_norm(str(plan_doc.row_map(t, r).get(title_col, ""))) for r in t["rows"]]
    listed = [x for x in listed if x]
    declared = [_norm(str(c.get("title"))) for c in plan_doc.chapters() + plan_doc.appendices()]
    bad = []
    if listed != declared:
        miss = [d for d in declared if d not in listed]
        extra = [x for x in listed if x not in declared]
        if miss:
            bad.append(f"목차에 빠진 장 {len(miss)}건: {', '.join(miss[:5])}")
        if extra:
            bad.append(f"선언 밖 항목 {len(extra)}건: {', '.join(extra[:5])}")
        if not miss and not extra:
            bad.append("목차 순서가 선언 순서와 다르다")
    present = {_norm(x) for _ln, _d, x in headings(lines)}
    dangling = [x for x in listed if x not in present]
    if dangling:
        bad.append(f"가리키는 자리가 지면에 없는 목차 행 {len(dangling)}건: {', '.join(dangling[:5])}")
    skips = []
    prev = 0
    for ln, depth, title in headings(lines):
        if prev and depth > prev + 1:
            skips.append(f"{ln}행 {prev}→{depth} `{title[:24]}`")
        prev = depth
    if skips:
        bad.append(f"제목 깊이를 건너뛴 자리 {len(skips)}건: {'; '.join(skips[:4])} — "
                   f"건너뛴 자리에서 목차가 약속한 층이 끊긴다")
    if bad:
        return ("navigation.entry_points", "blocking", "FAIL", " / ".join(bad))
    return ("navigation.entry_points", "blocking", "PASS",
            f"목차(`{cid}`) {len(listed)}행이 선언된 장 전부를 순서대로 가리키고 그 자리가 "
            f"모두 지면에 있다 · 제목 깊이 건너뜀 0건")


def check_self_sufficiency(case_dir: Path, lines: list, spans: dict) -> tuple:
    """담당별 배정 경로 건수와 필요한 축별 소절이 산출물에 반영됐는지 검사한다.

    합성기를 호출하지 않고 선언에서 배정 경로를 다시 계산해 담당 장의 집계와 대조한다.
    각 담당에게 배정된 항목의 축이 해당 담당 장의 소절에 포함됐는지도 확인한다.
    """
    try:
        axes = synth_axes(case_dir)
    except (OSError, ValueError) as exc:
        return ("owner.self_sufficiency", "blocking", "FAIL",
                f"합성 결과 읽기·형식 오류: {type(exc).__name__}: {exc}")
    if not axes:
        return ("owner.self_sufficiency", "blocking", "SKIP",
                "합성 결과에 축 항목이 없다 — 대조 대상 없음(SKIP)")
    view = owner_view()
    if not view:
        return ("owner.self_sufficiency", "blocking", "SKIP", "owner_groups.groups 미선언(SKIP)")
    tally, owner_axes = {}, {}
    for aid, a in axes.items():
        for key in item_kinds():
            for r in (a.get(key) or []):
                gid, path = route(r, str(aid), view)
                d = tally.setdefault(gid, {"total": 0, "actor": 0, "axis": 0, "fallback": 0})
                d["total"] += 1
                d[path] += 1
                owner_axes.setdefault(gid, set()).add(str(aid))
    rk = plan_doc.judgment_kind("routing") if plan_doc.judgment_kind("routing") else {}
    bad = []
    cols = plan_doc.judgment_columns("routing")
    printed = {}
    if cols:
        for cid, span in spans.items():
            for t in plan_doc.tables(lines[span[0]:span[1]], offset=span[0]):
                if t["columns"] != cols:
                    continue
                for r in t["rows"]:
                    m = plan_doc.row_map(t, r)
                    key = str(m.get(str(rk.get("owner_column") or cols[0]), ""))
                    nums = [int(x) for x in re.findall(r"\d+", " ".join(
                        str(m.get(c, "")) for c in cols[1:]))]
                    printed[key] = nums
    if not printed:
        bad.append("배정 경로 표가 산출물에 없다 — 배정이 옳은지 독자가 확인할 길이 없다")
    else:
        for gid, d in sorted(tally.items()):
            surf = view.get(gid, {}).get("surface") or gid
            hit = [v for k, v in printed.items() if k.startswith(surf)]
            if not hit:
                bad.append(f"경로 표에 담당 `{surf}` 행이 없다")
                continue
            want = [d["total"], d["actor"], d["axis"], d["fallback"]]
            if hit[0][:4] != want:
                bad.append(f"`{surf}` 경로 분포 어긋남 — 산출물 {hit[0][:4]} / 선언 재계산 {want}")
    lv = chapter_level() + 1
    for chapter in plan_doc.chapters():
        gid = str(chapter.get("owner") or "")
        if not gid or gid not in owner_axes:
            continue
        span = spans.get(str(chapter.get("id")))
        if not span:
            bad.append(f"{chapter.get('id')}: 담당 장이 지면에 없다")
            continue
        seen = set()
        for _ln, depth, title in headings(lines):
            if depth == lv and span[0] < _ln <= span[1]:
                aid = plan_doc.axis_id_of_title(title)
                if aid:
                    seen.add(aid)
        missing = sorted(owner_axes[gid] - seen)
        if missing:
            bad.append(f"{chapter.get('id')}: 이 담당의 항목이 실린 레이어 {', '.join(missing)} 의 "
                       f"소절이 이 장에 없다 — 다른 장을 읽어야 제 몫이 끝난다")
    if bad:
        return ("owner.self_sufficiency", "blocking", "FAIL",
                f"자족 결함 {len(bad)}건 — " + "; ".join(bad[:6]))
    return ("owner.self_sufficiency", "blocking", "PASS",
            f"담당 {len(tally)}그룹의 배정 경로 분포가 선언 재계산과 일치하고, 각 담당의 "
            f"항목이 실린 레이어 소절이 모두 그 담당 장 안에 있다 "
            f"(항목 {sum(d['total'] for d in tally.values())}건)")


def check_kind_tag_parity(case_dir: Path) -> tuple:
    """같은 축의 항목 종류별로 주체 태그 유무가 일치하는지 검사한다.

    종류별 태그 유무가 다르면 담당 배정 경로가 달라질 수 있다.
    fallback이나 축 소유 경로는 허용하며 종류 간 차이를 보고한다."""
    try:
        axes = synth_axes(case_dir)
    except (OSError, ValueError) as exc:
        return ("routing.kind_tag_parity", "blocking", "FAIL",
                f"합성 결과 읽기·형식 오류: {type(exc).__name__}: {exc}")
    if not axes:
        return ("routing.kind_tag_parity", "blocking", "SKIP",
                "합성 결과에 축 항목이 없다 — 대조 대상 없음(SKIP)")
    bad, checked = [], 0
    for aid, a in sorted(axes.items()):
        state = {}
        for key in item_kinds():
            rows = a.get(key) or []
            if not rows:
                continue
            tagged = sum(1 for r in rows
                         if isinstance(r, dict) and str(r.get("actor") or "").strip())
            state[key] = (tagged, len(rows))
        if len(state) < 2:
            continue
        checked += 1
        has = {k for k, (t, _n) in state.items() if t}
        hasnt = {k for k, (t, n) in state.items() if t < n}
        if has and hasnt - has:
            detail = " · ".join(f"{k} {t}/{n}" for k, (t, n) in sorted(state.items()))
            bad.append(f"`{aid}`: {detail}")
        elif has and hasnt & has:
            detail = " · ".join(f"{k} {t}/{n}" for k, (t, n) in sorted(state.items()))
            bad.append(f"`{aid}`: 같은 종류 안에서도 갈린다 — {detail}")
    if not checked:
        return ("routing.kind_tag_parity", "blocking", "FAIL",
                "두 종류 이상을 함께 가진 축이 없다 — 검사 대상 0건은 통과가 아니다")
    if bad:
        return ("routing.kind_tag_parity", "blocking", "FAIL",
                f"종류마다 주체 태그가 갈리는 축 {len(bad)}/{checked}종 — " + "; ".join(bad[:5]))
    return ("routing.kind_tag_parity", "blocking", "PASS",
            f"두 종류 이상을 가진 축 {checked}종 전부 종류 사이에 주체 태그 유무가 갈리지 않는다")


# ---------------------------------------------------------------------------

def check_case(case_dir: Path) -> list:
    rows = []
    page = plan_page(case_dir)
    if not page:
        rows.append(("artifact.plan_doc", "blocking", "FAIL",
                     f"선언된 장 제목을 인 지면이 케이스에 없다 "
                     f"({', '.join(plan_doc.audience_body_files())}) — 판정을 볼 자리가 없다"))
        return rows
    path, lines, hit = page
    spans = chapter_spans(lines)
    rows.append(("artifact.plan_doc", "blocking", "PASS",
                 f"{_rel(path)} — 선언된 장 {len(spans)}/"
                 f"{len(plan_doc.chapters()) + len(plan_doc.appendices())}개를 지면에서 찾았다 "
                 f"(제목 일치 {hit}건)"))
    starts = absence_starts()
    rows.append(check_kinds_present(lines, spans, starts))
    rows.append(check_rows_adjudicated(lines, spans))
    rows.append(check_anchor_recorded(case_dir, lines, spans))
    rows.append(check_order_consistency(lines, spans))
    rows.append(check_entry_points(lines, spans))
    rows.append(check_self_sufficiency(case_dir, lines, spans))
    rows.append(check_kind_tag_parity(case_dir))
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
    ap = argparse.ArgumentParser(description="feature-planning 판정 산출 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_judgment_output v{__version__} ===")
    kinds = plan_doc.judgment_kinds()
    if not kinds:
        print("[FAIL] blocking  (전체)/judgment.declared — 축 지도가 판정 종류를 "
              "하나도 선언하지 않았다 — 종류를 코드가 만들지 않는다")
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL 1건, exit 1")
        return 1
    print(f"판정 SoT : {_rel(planning_common.AXIS_MAP_PATH)} (판정 종류 {len(kinds)}종 · "
          f"담당 그룹 {len(owner_view())}개 · 장 {len(plan_doc.chapters())}"
          f"+부록 {len(plan_doc.appendices())})")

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
