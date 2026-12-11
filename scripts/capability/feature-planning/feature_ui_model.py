#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning 문서를 읽기 전용 웹 화면에 표시하는 데이터 모델.

생성된 문서 조각과 근거 원장을 읽고, 조회 기록의 답변 해시를 문서와 대조합니다.
`synthesis.json`을 다시 렌더하지 않으며, 내용별 규칙은 별도의 검증 게이트가 확인합니다.
담당 그룹·레이어·판정값·빈 값의 표기는 `plan_doc`의 선언에서 읽습니다.

화면에 표시할 표는 문서의 열 구성을 유지합니다. 필터에 사용할 값은
`plan_doc.tables()`가 선언에 따라 복원한 열에서 읽고, 줄 번호로 두 결과를 연결합니다.

## Changelog
- 1.0.0: 신설. 계보표 전달본 판정 · 조각 블록 파싱 · 선언 기반 facet · 원장 되짚기.
- 1.1.0: 판본 층 폐지. 전달본 판정을 계보표에서 회수 기록 `case_id` 선언으로 옮김.
- 1.2.0: 목차 접근자 신설. 지면이 머리글에 단 절 번호를 뷰가 버리고 제 분류로 다시
  묶고 있었다 — 화면과 지면이 같은 자리를 다른 이름으로 부르던 자리를 지면 쪽으로
  되돌린다.
- 1.3.0: 전달본 대조가 케이스의 이름까지 함께 읽어 돌려주던 것을 거둔다. 이름을 선언하는
  자리는 `deliverable()` 하나이고, 같은 선언을 두 함수가 각자 읽으면 한쪽만 고친 회전에
  둘이 갈린다.
- 1.4.0: 조각 이름판을 둘로 가른다. 장의 이름은 지면이 짓고 가로지르는 보기의 이름은
  생성기가 짓는데 한 이름판을 함께 쓰고 있었다 — 지면이 생성기의 이름을 차지하는 날
  한 자리에 두 번 쓰이고 나중 것만 남는다.
"""
from __future__ import annotations

__version__ = "1.4.0"

import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common    # noqa: E402
import plan_doc  # noqa: E402

# 케이스별 웹 화면은 해당 케이스의 ui 디렉터리에 생성한다.
# 디렉터리 배치는 docs/capability/feature-planning/README.md §2를 따른다.
UI_DIR_NAME = "ui"

# 문서의 장과 생성기의 별도 표가 같은 키를 사용해도 파일을 덮어쓰지 않도록
# 장에는 ch-, 별도 표에는 x- 접두사를 붙인다.
PART_PREFIX = "data-"
PART_KINDS = {"chapter": "ch-", "table": "x-"}


def part_stem(kind: str, key: str) -> str:
    """조각 이름(`data-` 와 `.js` 사이). 파일 안이 선언하는 키도 같은 이 이름이다."""
    return PART_KINDS[kind] + key


def part_split(stem: str) -> tuple:
    """파일 이름의 접두사로 (종류, 키)를 반환하고, 미등록 접두사는 빈 종류로 반환한다."""
    for kind, pre in PART_KINDS.items():
        if stem.startswith(pre):
            return (kind, stem[len(pre):])
    return ("", stem)


HEAD_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
UL_RE = re.compile(r"^(\s*)-\s+(.*\S)\s*$")
LEAD_NUM_RE = re.compile(r"^(\d+(?:\.\d+)*)[.\s]")


# ---------------------------------------------------------------------------
# 전달본 판정
# ---------------------------------------------------------------------------

def read_case_log(case_root: Path) -> dict:
    """UI 생성과 검증에 사용할 회수 기록을 JSON 객체로 읽는다."""
    log = Path(case_root) / plan_doc.LOG_NAME
    try:
        declaration = json.loads(log.read_text(encoding="utf-8"))
        if not isinstance(declaration, dict):
            raise ValueError("회수 기록은 JSON 객체여야 한다")
    except (OSError, ValueError) as e:
        raise ValueError(f"회수 기록을 읽지 못했다: {_rel(log)} — {e}") from e
    return declaration


def deliverable(case_root: Path, *, declaration: dict | None = None) -> tuple:
    """케이스 디렉터리와 조회 기록에 선언된 case_id를 반환한다.

    case_id가 비어 있거나 문자열이 아니면 오류로 처리하며, 디렉터리명으로 추정하지 않는다.
    """
    root = Path(case_root)
    if declaration is None:
        declaration = read_case_log(root)
    cid = declaration.get("case_id")
    if not isinstance(cid, str) or not cid.strip():
        raise ValueError(f"case_id는 비어 있지 않은 문자열이어야 한다: {_rel(root / plan_doc.LOG_NAME)}")
    return root, cid


def delivery_check(rev: Path, *, declaration: dict | None = None) -> dict:
    """조회 기록의 answer_sha256을 실제 문서 해시와 대조한다.

    문서·provenance·선언 해시가 없거나 해시가 다르면 오류로 처리한다.
    case_id 검사는 deliverable()이 담당한다.
    """
    rev = Path(rev)
    plan = rev / plan_doc.PLAN_NAME
    log = rev / plan_doc.LOG_NAME
    if not plan.is_file():
        raise ValueError(f"본체 부재: {_rel(plan)}")
    if declaration is None:
        declaration = read_case_log(rev)
    prov = declaration.get("provenance", {})
    if not isinstance(prov, dict):
        raise ValueError(f"provenance는 JSON 객체여야 한다: {_rel(log)}")
    declared = str(prov.get("answer_sha256") or "")
    actual = planning_common.sha256_file(plan)
    if not declared:
        raise ValueError(f"회수 기록이 답의 해시를 선언하지 않았다: {_rel(log)}")
    if declared != actual:
        raise ValueError(f"전달본 불일치 — 회수 기록이 선언한 해시({declared[:16]}…)와 "
                         f"지면의 해시({actual[:16]}…)가 다르다: {_rel(plan)}")
    return {"answer_sha256": actual, "pipeline": str(prov.get("pipeline") or "")}


# ---------------------------------------------------------------------------
# 문서 파싱 — 화면 표시용 블록
# ---------------------------------------------------------------------------

def blocks(lines: list) -> list:
    """제목·표·인용·글머리 목록·문단을 화면 표시용 블록으로 읽는다.

    표의 열은 문서에 적힌 구성을 유지하며, 선언에서 생략된 열을 복원하지 않는다.
    """
    out: list = []
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        if not raw.strip():
            i += 1
            continue
        m = HEAD_RE.match(raw)
        if m:
            out.append({"t": "h", "level": len(m.group(1)), "text": m.group(2), "line": i})
            i += 1
            continue
        s = raw.lstrip()
        if s.startswith("|"):
            nxt = lines[i + 1].lstrip() if i + 1 < n else ""
            if nxt.startswith("|") and set(nxt) <= set("|-: "):
                cols = plan_doc.split_cells(raw)
                start = i
                i += 2
                rows = []
                while i < n and lines[i].lstrip().startswith("|"):
                    rows.append(plan_doc.split_cells(lines[i]))
                    i += 1
                out.append({"t": "table", "columns": cols, "rows": rows, "line": start})
                continue
        if s.startswith(">"):
            start = i
            q = []
            while i < n and lines[i].lstrip().startswith(">"):
                q.append(lines[i].lstrip()[1:].strip())
                i += 1
            out.append({"t": "quote", "lines": q, "line": start})
            continue
        if UL_RE.match(raw):
            start = i
            items = []
            while i < n and UL_RE.match(lines[i]):
                mm = UL_RE.match(lines[i])
                items.append({"indent": len(mm.group(1)), "text": mm.group(2), "line": i})
                i += 1
            out.append({"t": "ul", "items": items, "line": start})
            continue
        start = i
        para = [raw.strip()]
        i += 1
        while i < n and lines[i].strip() and not HEAD_RE.match(lines[i]) \
                and not lines[i].lstrip().startswith(("|", ">")) and not UL_RE.match(lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append({"t": "p", "text": " ".join(para), "line": start})
    return out


def anchor_for(text: str, level: int, line: int) -> str:
    """제목의 선두 절 번호를 s-번호 형태의 HTML 앵커 ID로 반환한다.

    절 번호가 없으면 헤딩 수준과 원문 줄 번호를 조합한 h수준-줄번호를 반환한다."""
    m = LEAD_NUM_RE.match(text)
    if m:
        return "s-" + m.group(1).replace(".", "-")
    return f"h{level}-{line}"


def head_parts(text: str) -> tuple:
    """머리글에서 절 번호와 나머지 제목을 분리한다.

    절 번호가 없으면 빈 번호와 원래 제목을 반환한다.
    """
    m = LEAD_NUM_RE.match(str(text))
    if not m:
        return "", str(text)
    return m.group(1), str(text)[m.end():].strip()


def outline(lines: list) -> list:
    """헤딩 블록을 문서 순서대로 읽어 목차 항목 목록을 반환한다.

    각 항목에는 level·num·title·anchor·line을 기록한다. 번호와 제목은 head_parts로
    분리하고, 번호 없는 제목과 부록 표기는 제목에 유지한다. 본문과 같은 anchor_for를
    사용해 링크 대상 ID를 계산한다."""
    out = []
    for b in blocks(lines):
        if b["t"] != "h":
            continue
        text = str(b["text"])
        num, title = head_parts(text)
        out.append({"level": b["level"], "num": num, "title": title,
                    "anchor": anchor_for(text, b["level"], b["line"]),
                    "line": b["line"]})
    return out


def chapter_with(content_key: str) -> str:
    """content에 주어진 키를 포함하는 장의 id를 선언에서 찾고, 없으면 빈 문자열을 반환한다."""
    for cid, c in chapter_index().items():
        if str(content_key) in [str(x) for x in (c.get("content") or [])]:
            return str(cid)
    return ""


def matrix(rows: list) -> dict:
    """선언된 담당과 축별 항목 수를 집계한다.

    담당 또는 축이 선언에 없는 항목은 unplaced에 별도로 집계한다.
    """
    gs = [str(g.get("id")) for g in groups()]
    axs = [str(a.get("id")) for a in (plan_doc.axis_map().get("axes") or [])]
    cells = {g: {a: 0 for a in axs} for g in gs}
    unplaced = 0
    for it in rows:
        g, a = str(it.get("owner") or ""), str(it.get("axis") or "")
        if g in cells and a in cells[g]:
            cells[g][a] += 1
        else:
            unplaced += 1
    return {"owners": gs, "axes": axs, "cells": cells, "unplaced": unplaced}


def counts_agree(rev: Path) -> dict:
    """목차에 선언된 담당 장별 항목 수를 해당 문서 조각의 실제 항목 수와 대조한다.

    담당은 장 선언의 owner로 결정한다. 목차 조각·표의 부재, 여러 장 제목의 동시 일치,
    문서 조각의 부재와 해석할 수 없는 계수를 notes에 기록한다. 담당이 없는 장은 제외한다.
    """
    ps = {p["key"]: p for p in parts(rev)}
    nk = chapter_with("navigation")
    if nk not in ps:
        return {"rows": [], "notes": [{"code": "navigation.part_absent", "chapter": nk}]}
    nav = navigation(ps[nk])
    ccol = str(nav.get("count_column") or "")
    if not nav["rows"]:
        return {"rows": [], "notes": [{"code": "navigation.table_absent", "chapter": nk}]}
    titles = {str(c.get("title") or "").strip(): cid
              for cid, c in chapter_index().items() if c.get("owner")}
    rows, notes = [], []
    for r in nav["rows"]:
        hit = sorted({titles[s] for s in (str(v).strip() for v in r.values()) if s in titles})
        if len(hit) > 1:
            notes.append({"code": "navigation.chapter_ambiguous", "chapters": hit})
            continue
        if not hit:
            continue
        cid = hit[0]
        gid = chapter_owner(cid)
        if cid not in ps:
            notes.append({"code": "navigation.chapter_absent", "chapter": cid})
            continue
        raw = str(r.get(ccol) or "").strip()
        try:
            declared = int(raw) if re.fullmatch(r"\d+", raw) else None
        except ValueError:
            declared = None
        if declared is None:
            notes.append({"code": "navigation.count_unreadable", "owner": gid, "value": raw})
            continue
        got = len(items(ps[cid]))
        rows.append({"owner": gid, "chapter": cid, "declared": declared,
                     "measured": got, "agree": declared == got})
    return {"rows": rows, "notes": notes}


# ---------------------------------------------------------------------------
# 항목 — 선언이 이름을 준 세 블록에 실린 것
# ---------------------------------------------------------------------------

def section_axis(title: str):
    """소절 제목이 선언된 standard_concept로 시작하는 축의 id를 반환한다.

    일치하는 축이 정확히 하나가 아니면 None을 반환한다.
    """
    bare = re.sub(r"^\d+(\.\d+)*\s*", "", str(title)).strip()
    hit = [str(a.get("id")) for a in (plan_doc.axis_map().get("axes") or [])
           if str(a.get("standard_concept") or "") and bare.startswith(str(a["standard_concept"]))]
    return hit[0] if len(hit) == 1 else None


def chapter_owner(chapter_id: str) -> str:
    return str((chapter_index().get(str(chapter_id)) or {}).get("owner") or "")


def owner_by_surface(surface: str) -> str:
    """담당 그룹의 surface와 일치하는 id를 반환하고, 없으면 빈 문자열을 반환한다."""
    for g in groups():
        if str(g.get("surface")) == str(surface):
            return str(g.get("id"))
    return ""


def _evidence(text: str, ledger_ids=None) -> list:
    """인라인 코드의 고유 토큰을 추출하고, ledger_ids가 주어지면 등록된 근거만 남긴다."""
    out = []
    for tok in plan_doc.INLINE_CODE_RE.findall(str(text)):
        t = tok.strip()
        if t and (ledger_ids is None or t in ledger_ids) and t not in out:
            out.append(t)
    return out


def items(part: dict, ledger_ids=None) -> list:
    """문서 조각의 선언된 항목 블록을 읽어 담당·축·본문·근거를 반환한다.

    담당은 장 선언에서, 축은 소절 제목에서 결정하며 항목의 주체 담당은 별도로 기록한다.
    """
    doc = plan_doc.Doc.load(part["path"])
    labels = item_block_labels()
    owner = chapter_owner(part["key"])
    am = plan_doc.axis_map()
    table_spec = {"constraint_bounds": (am.get("constraint_bounds") or {}).get("table") or {},
                  "completion_criteria": (am.get("completion_criteria") or {}).get("table") or {}}
    out = []
    for h3 in doc.at(3):
        title3 = h3["title"].strip()
        sec = {"title": title3, "line": h3["line"],
               "anchor": anchor_for(title3, 3, h3["line"])}
        axis = section_axis(title3)
        for h4 in doc.children(h3, 4):
            label = h4["title"].strip()
            block = labels.get(label)
            if block is None:
                continue
            base = {"kind": label, "block": block, "owner": owner,
                    "axis": axis or "", "section": sec, "part": part["name"]}
            if block in table_spec:
                spec = table_spec[block]
                name_col = str(spec.get("item_column") or spec.get("reading_column") or "")
                ev_col = str(spec.get("evidence_column") or "")
                for t in plan_doc.tables(h4["body"], offset=h4["line"] + 1):
                    for r in t["rows"]:
                        row = plan_doc.row_map(t, r)
                        out.append(dict(base, text=str(row.get(name_col) or "").strip(),
                                        actor="", actor_owner="", release="", cells=row,
                                        evidence=_evidence(row.get(ev_col, ""), ledger_ids),
                                        line=t["line"]))
                continue
            release = ""
            for n, ln in enumerate(h4["body"]):
                m = HEAD_RE.match(ln)
                if m:
                    release = m.group(2).strip()
                    continue
                pa = plan_doc.parse_actor_bullet(ln)
                if not pa:
                    continue
                out.append(dict(base, text=pa["text"], actor=pa["surface"],
                                actor_owner=owner_of_surface(pa["surface"]), release=release,
                                cells={}, evidence=_evidence(ln, ledger_ids),
                                line=h4["line"] + 1 + n))
    return out


# ---------------------------------------------------------------------------
# 판정 · 절차 · 선언된 표
# ---------------------------------------------------------------------------

def declared_tables(lines: list, columns, offset: int = 0) -> list:
    want = [str(c).strip() for c in (columns or [])]
    if not want:
        return []
    return [t for t in plan_doc.tables(lines, offset=offset)
            if [str(c).strip() for c in t["columns"]] == want]


def judgment_tables(lines: list, offset: int = 0) -> list:
    """열 구성이 선언된 판정 종류와 일치하는 표를 읽고 판정 표기를 id로 변환한다."""
    out = []
    for t in plan_doc.tables(lines, offset=offset):
        cols = [str(c).strip() for c in t["columns"]]
        k = plan_doc.judgment_kind_by_columns(cols)
        if not k:
            continue
        kid = str(k.get("id"))
        roles = plan_doc.judgment_roles(kid) or {}
        back = {str(v): str(kk) for kk, v in (plan_doc.judgment_verdicts(kid) or {}).items()}
        vcol = str(roles.get("verdict") or "")
        rows = []
        for r in t["rows"]:
            row = plan_doc.row_map(t, r)
            surf = str(row.get(vcol) or "").strip()
            rows.append({"cells": row, "verdict": back.get(surf, ""), "surface": surf})
        out.append({"id": kid, "title": str(k.get("title") or ""), "columns": cols,
                    "verdict_column": vcol, "rows": rows, "line": t["line"]})
    return out


def lanes(part: dict) -> list:
    """선언된 절차별 개시 조건과 단계 표를 읽고, 단계의 주체를 구분자로 나누어 반환한다."""
    doc = plan_doc.Doc.load(part["path"])
    st = (plan_doc.axis_map().get("procedure_order") or {}).get("step_table") or {}
    sep = str(st.get("actors_peer_separator") or "")
    acol = str(st.get("actors_column") or "")
    out = []
    for lane in plan_doc.lane_sections(doc):
        h = lane["head"]
        steps = []
        for t in declared_tables(h["body"], st.get("columns"), offset=h["line"] + 1):
            for r in t["rows"]:
                row = plan_doc.row_map(t, r)
                pair = str(row.get(acol) or "")
                parties = [x.strip() for x in pair.split(sep)] if sep and sep in pair else [pair.strip()]
                steps.append({"cells": row, "parties": [p for p in parties if p]})
        out.append({"name": lane["name"], "trigger": lane["trigger"], "line": lane["line"],
                    "anchor": anchor_for(h["title"].strip(), h["level"], h["line"]),
                    "steps": steps})
    return out


def navigation(part: dict) -> dict:
    """목차 표와 담당 배정 판정표를 읽고, 항목 수는 문서에 기재된 값을 유지한다."""
    lines = Path(part["path"]).read_text(encoding="utf-8").splitlines()
    nav = (plan_doc.axis_map().get("document_skeleton") or {}).get("navigation") or {}
    out = {"columns": [], "rows": [], "routing": None}
    ts = declared_tables(lines, nav.get("columns"))
    if ts:
        out["columns"] = [str(c).strip() for c in ts[0]["columns"]]
        out["rows"] = [plan_doc.row_map(ts[0], r) for r in ts[0]["rows"]]
        out["place_column"] = str(nav.get("place_column") or "")
        out["owner_column"] = str(nav.get("owner_column") or "")
        out["count_column"] = str(nav.get("count_column") or "")
        out["appendix_place"] = str(nav.get("appendix_place") or "")
    jt = [j for j in judgment_tables(lines) if j["id"] == "routing"]
    if jt:
        out["routing"] = jt[0]
    return out


def overview(part: dict) -> dict:
    """요약 표의 축·판정 표기를 선언된 id로 변환해 화면 필터에 연결한다."""
    lines = Path(part["path"]).read_text(encoding="utf-8").splitlines()
    ov = plan_doc.overview_table()
    cols = [str(c).strip() for c in (ov.get("columns") or [])]
    acol = str(ov.get("axis_column") or (cols[0] if cols else ""))
    ids = {str(a.get("id")) for a in (plan_doc.axis_map().get("axes") or [])}
    back = plan_doc.verdict_surfaces()
    scol = str(ov.get("state_column") or "")
    rows = []
    for t in declared_tables(lines, cols):
        for r in t["rows"]:
            row = plan_doc.row_map(t, r)
            got = [x for x in plan_doc.INLINE_CODE_RE.findall(str(row.get(acol) or "")) if x in ids]
            rows.append({"cells": row, "axis": got[0] if len(got) == 1 else "",
                         "verdict": back.get(str(row.get(scol) or "").strip(), "")})
    return {"columns": cols, "rows": rows, "axis_column": acol, "state_column": scol}


def _rel(p) -> str:
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


# ---------------------------------------------------------------------------
# 선언에서 읽는 용어
# ---------------------------------------------------------------------------

def owner_of_actor(actor_id: str) -> str:
    """주체 id를 포함하는 담당 그룹을 찾고, 없으면 선언된 기본 담당을 반환한다."""
    for g in plan_doc.owner_groups().get("groups") or []:
        if str(actor_id) in [str(x) for x in (g.get("actors") or [])]:
            return str(g.get("id"))
    return plan_doc.owner_fallback()


def owner_of_surface(surface: str) -> str:
    """태그 표기에 해당하는 주체의 담당 그룹을 반환하고, 미등록 표기는 기본 담당으로 처리한다."""
    a = plan_doc.normative_actors().get(str(surface))
    return owner_of_actor(str(a.get("id"))) if a else plan_doc.owner_fallback()


def groups() -> list:
    """담당 그룹 선언의 복사본을 order 값으로 정렬해 반환한다."""
    gs = [dict(g) for g in plan_doc.owner_groups().get("groups") or []]
    gs.sort(key=lambda g: int(g.get("order") or 0))
    return gs


def _walk(node, path=""):
    if isinstance(node, dict):
        yield path, node
        for k, v in node.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")


def item_block_labels() -> dict:
    """비어 있지 않은 item_label을 해당 설정 경로에 연결한다.

    같은 표기가 여러 번 선언되면 처음 발견한 경로를 유지한다.
    """
    out: dict = {}
    for path, node in _walk(plan_doc.axis_map()):
        lab = node.get("item_label")
        if isinstance(lab, str) and lab.strip():
            out.setdefault(lab.strip(), path)
    return out


# ---------------------------------------------------------------------------
# 조각과 장
# ---------------------------------------------------------------------------

def parts(rev: Path) -> list:
    """분할 읽기 뷰의 조각. 색인 파일은 선언된 이름으로 걸러 낸다."""
    rs = plan_doc.axis_map().get("reader_split") or {}
    root = Path(rev) / Path(plan_doc.PLAN_NAME).stem
    if not root.is_dir():
        return []
    index_name = str(rs.get("index_name") or "")
    out = []
    for p in sorted(root.glob("*.md")):
        if p.name == index_name:
            continue
        idx, _, key = p.stem.partition("_")
        out.append({"name": p.name, "index": idx, "key": key, "path": p})
    return out


def chapter_index() -> dict:
    """장과 부록의 id를 해당 선언에 연결하는 색인을 반환한다."""
    out = {}
    for c in plan_doc.chapters():
        out[str(c.get("id"))] = dict(c, kind="chapter")
    for a in plan_doc.appendices():
        out[str(a.get("id"))] = dict(a, kind="appendix")
    return out


# ---------------------------------------------------------------------------
# 근거 원장과 id 색인
# ---------------------------------------------------------------------------

def ledger_index(rev: Path) -> dict:
    """선언된 열 구성과 일치하는 근거 원장 표를 읽어 id 색인을 만든다.

    id_column이 실제 열에 없으면 행은 유지하고 notes에 기록하며 id는 색인하지 않는다.
    파일이나 선언된 표가 없을 때도 notes에 누락을 기록한다.
    """
    path = Path(rev) / plan_doc.LEDGER_NAME
    result = {"ids": {}, "tables": {}, "notes": []}
    if not path.is_file():
        result["notes"].append({"code": "ledger.absent", "detail": _rel(path)})
        return result
    lines = path.read_text(encoding="utf-8").splitlines()
    contracts = (plan_doc.evidence_ledger().get("tables") or {})
    seen = {name: 0 for name in contracts}
    for t in plan_doc.tables(lines):
        cols = [str(c).strip() for c in (t.get("columns") or [])]
        for name, spec in contracts.items():
            if cols != [str(c).strip() for c in (spec.get("columns") or [])]:
                continue
            seen[name] += 1
            declared = str(spec.get("id_column") or "").strip()
            entry = result["tables"].setdefault(
                name, {"columns": cols, "rows": [], "id_column": None, "line": t.get("line")})
            if declared and declared in cols:
                entry["id_column"] = declared
                idx = cols.index(declared)
                for r in t.get("rows") or []:
                    cell = r[idx] if idx < len(r) else ""
                    for token in plan_doc.INLINE_CODE_RE.findall(cell):
                        if token.strip():
                            result["ids"].setdefault(token.strip(), name)
            elif declared:
                note = {"code": "ledger.id_column_unresolved", "table": name,
                        "declared": declared, "columns": cols}
                if note not in result["notes"]:
                    result["notes"].append(note)
            entry["rows"].extend(t.get("rows") or [])
            break
    for name, n in seen.items():
        if not n:
            result["notes"].append({"code": "ledger.table_absent", "table": name})
    return result


# ---------------------------------------------------------------------------
# 부록 A — 항목 이름과 문서 위치
# ---------------------------------------------------------------------------

def _site_re():
    """선언된 site_form과 담당 표기로 문서 위치를 찾는 정규식을 만든다.

    owner와 숫자 절 번호를 각각 캡처하며, 형식이나 담당 표기가 없으면 None을 반환한다.
    """
    form = str((plan_doc.anchor_index() or {}).get("site_form") or "")
    surfaces = [str(g.get("surface")) for g in groups() if g.get("surface")]
    if not form or not surfaces:
        return None
    pat = re.escape(form)
    pat = pat.replace(re.escape("{owner}"), "(?P<owner>" + "|".join(re.escape(s) for s in surfaces) + ")")
    pat = pat.replace(re.escape("{coord}"), r"(?P<coord>[0-9]+(?:\.[0-9]+)*)")
    return re.compile(pat)


def anchor_rows(rev: Path) -> list:
    """부록 A의 이름·종류·담당·문서 위치·근거를 선언된 열에서 읽는다."""
    spec = plan_doc.anchor_index() or {}
    cols_decl = [str(c).strip() for c in (spec.get("columns") or [])]
    if not cols_decl:
        return []
    plan = Path(rev) / plan_doc.PLAN_NAME
    if not plan.is_file():
        return []
    lines = plan.read_text(encoding="utf-8").splitlines()
    site_re = _site_re()
    kind_surface = {v: k for k, v in
                    ((plan_doc.axis_map().get("audience_vocabulary") or {})
                     .get("anchor_kind_surface") or {}).items()}
    absent_site = str(spec.get("absent_site") or "")
    out = []
    for t in plan_doc.tables(lines):
        cols = [str(c).strip() for c in (t.get("columns") or [])]
        if cols != cols_decl:
            continue
        for r in t.get("rows") or []:
            row = plan_doc.row_map(t, r)
            name_cell = str(row.get(str(spec.get("name_column"))) or "")
            names = plan_doc.INLINE_CODE_RE.findall(name_cell)
            kind_cell = str(row.get(str(spec.get("kind_column"))) or "").strip()
            owner_cell = str(row.get(str(spec.get("owner_column"))) or "")
            site_cell = str(row.get(str(spec.get("site_column"))) or "")
            sites = []
            if site_re is not None and site_cell.strip() != absent_site:
                for m in site_re.finditer(site_cell):
                    sites.append({"owner": m.group("owner"), "coord": m.group("coord"),
                                  "anchor": "s-" + m.group("coord").replace(".", "-")})
            owners = []
            if site_re is not None:
                for m in site_re.finditer(owner_cell):
                    if m.group("owner") not in owners:
                        owners.append(m.group("owner"))
            evidence = []
            for c in cols:
                if c in (str(spec.get("name_column")), str(spec.get("site_column")),
                         str(spec.get("owner_column")), str(spec.get("kind_column"))):
                    continue
                evidence.extend(x.strip() for x in
                                plan_doc.INLINE_CODE_RE.findall(str(row.get(c) or "")) if x.strip())
            out.append({"name": names[0] if names else name_cell.strip(),
                        "kind": kind_cell, "kind_id": kind_surface.get(kind_cell, ""),
                        "owners": owners, "sites": sites, "evidence": evidence,
                        "body_absent": site_cell.strip() == absent_site})
    return out


if __name__ == "__main__":
    raise SystemExit("이 모듈은 build_feature_ui.py 가 읽습니다 — 직접 실행할 진입점이 아닙니다")
