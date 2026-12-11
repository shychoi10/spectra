#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_feature_ui.py — feature 케이스를 로컬에서 열람할 웹 뷰로 변환한다.

케이스의 retrieval_log에 선언된 식별자로 결과 문서와 근거 원장을 읽고,
케이스 하위 `ui/`에 웹 파일을 생성한다. 전체 케이스 색인도 함께 생성한다.
새 feature도 같은 케이스 구조를 따르면 이 생성기를 사용할 수 있다.

생성기는 전달본 해시를 대조하며 품질 판정은 별도 게이트에서 수행한다.
문서에 선언된 항목 수와 실제 집계값은 `feature_ui_model.counts_agree`로
나란히 표시한다. 담당 배정은 각 항목이 수록된 장을 기준으로 표시한다.
뷰를 케이스 하위에 두어 케이스를 정리할 때 함께 관리한다
(`docs/capability/feature-planning/README.md` §2).

첫 화면에는 요약만 싣고 장별 본문은 선택할 때 `data-ch-<장>.js`에서 읽는다.
로컬 `file://` 열람을 지원하도록 `fetch` 대신 `<script src>`를 사용한다.

## Changelog
- 1.0.0: 전달본 판정, 분할 payload, 케이스 색인 추가.
- 1.1.0: 케이스 디렉토리를 전달본으로 사용하고 케이스마다 열람 링크 하나를 제공.
- 1.2.0: 모든 장을 분할 파일에 포함하고 머리글 앵커와 번호를 미리 생성.
- 1.3.0: 케이스 이름을 선언에서 한 번만 읽어 중복 표시 제거.
- 1.4.0: 장별 파일과 공통 표 파일의 이름 공간 분리. 중복 파일명은 생성 시 오류 처리.
- 1.5.0: 색인에서 입력한 검색어를 케이스 뷰로 전달해 해당 본문에서 검색.
"""
from __future__ import annotations

__version__ = "1.5.0"

import argparse
import fcntl
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_doc              # noqa: E402
import feature_ui_assets as assets    # noqa: E402
import feature_ui_model as model      # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
INDEX_NAME = "index.html"
SHELL_NAME = "index.html"
CSS_NAME = "view.css"
JS_NAME = "view.js"
DATA_NAME = "data.js"
SEARCH_CAP = 4000


def _rel(p) -> str:
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def _js(obj) -> str:
    """HTML의 script 요소에 넣을 JSON을 직렬화하고 `<`를 이스케이프한다.

    값 안의 `</script>`가 HTML 요소를 종료하지 않도록 처리한다.
    JSON을 다시 읽을 때 문자열 값은 원래대로 복원된다.
    """
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c")


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _compact(it: dict) -> dict:
    """항목을 뷰의 데이터 형식으로 변환한다. 반복 전송량을 줄이도록 짧은 키를 쓴다."""
    text = str(it.get("text") or "")
    cells = {k: v for k, v in (it.get("cells") or {}).items()
             if str(v).strip() and str(v).strip() != text}
    sec = it.get("section") or {}
    return {"l": it.get("kind") or "",        # 선언된 항목 종류
            "t": text,                         # 문서 본문에 적힌 문장
            "o": it.get("owner") or "",       # 담당 그룹 id
            "g": it.get("actor") or "",       # 주체 태그 표기
            "go": it.get("actor_owner") or "",  # 그 주체가 속한 담당
            "r": it.get("release") or "",     # release 머리말
            "a": it.get("axis") or "",        # 레이어 id
            "c": cells,                        # 본문과 중복되지 않는 표 셀
            "e": it.get("evidence") or [],    # 항목이 인용한 근거 ID
            "ln": it.get("line"),              # 원문 문서의 줄 번호
            "s": {"t": str(sec.get("title") or ""), "a": str(sec.get("anchor") or "")}}


def _with_anchors(bs: list) -> list:
    """머리글에 앵커와 번호를 붙인다. 목차와 본문이 같은 `model.anchor_for`를 사용한다."""
    for b in bs:
        if b.get("t") == "h":
            text = str(b.get("text") or "")
            b["anchor"] = model.anchor_for(text, int(b.get("level") or 1), int(b.get("line") or 0))
            b["num"], b["ttl"] = model.head_parts(text)
    return bs


def collect(case_root: Path) -> dict:
    """케이스의 선언·전달본·근거 원장·장별 본문을 읽어 뷰 데이터를 구성한다."""
    declaration = model.read_case_log(case_root)
    root, case_id = model.deliverable(case_root, declaration=declaration)
    meta = model.delivery_check(root, declaration=declaration)

    parts = model.parts(root)
    by_key = {p["key"]: p for p in parts}
    chapters = model.chapter_index()
    ledger = model.ledger_index(root)
    ledger_ids = set(ledger.get("ids") or {})
    groups = model.groups()

    item_keys = [p["key"] for p in parts if (chapters.get(p["key"]) or {}).get("owner")]
    per_items = {k: model.items(by_key[k], ledger_ids) for k in item_keys}

    # 배정·순서 판정표도 포함하도록 담당 장뿐 아니라 모든 장을 읽는다.
    per_judg = {}
    per_blocks, per_outline = {}, {}
    for p in parts:
        lines = Path(p["path"]).read_text(encoding="utf-8").splitlines()
        per_blocks[p["key"]] = _with_anchors(model.blocks(lines))
        per_outline[p["key"]] = model.outline(lines)
        js = model.judgment_tables(lines)
        if js:
            per_judg[p["key"]] = js

    rows_all = [it for k in item_keys for it in per_items[k]]

    # 선언된 항목 수의 파싱 규칙은 `counts_agree`로 통일한다.
    counts = model.counts_agree(root)
    declared = {r["owner"]: r["declared"] for r in counts["rows"]}

    ov_key = model.chapter_with("overview_table")
    ov = (model.overview(by_key[ov_key]) if ov_key in by_key
          else {"columns": [], "rows": [], "axis_column": "", "state_column": ""})

    lane_key = model.chapter_with("lanes")
    lns = model.lanes(by_key[lane_key]) if lane_key in by_key else []
    step = (plan_doc.axis_map().get("procedure_order") or {}).get("step_table") or {}
    party_owner = {}
    for lane in lns:
        for s in lane["steps"]:
            for p in s.get("parties") or []:
                if p and p not in party_owner:
                    party_owner[p] = model.owner_of_surface(p)

    terms_key = model.chapter_with("glossary")
    terms = {"columns": [], "rows": []}
    if terms_key in by_key:
        tl = Path(by_key[terms_key]["path"]).read_text(encoding="utf-8").splitlines()
        ts = plan_doc.tables(tl)
        if ts:
            terms = {"columns": [str(c).strip() for c in ts[0]["columns"]],
                     "rows": [plan_doc.row_map(ts[0], r) for r in ts[0]["rows"]]}

    # 장별 항목 유무와 관계없이 선언에 정해진 종류 순서를 유지한다.
    kinds, judgment_chapters = [], {}
    for kd in plan_doc.judgment_kinds():
        kid = str(kd.get("id") or "")
        keys = [p["key"] for p in parts
                if any(j["id"] == kid for j in per_judg.get(p["key"], []))]
        if not keys:
            continue
        kinds.append({"id": kid, "title": str(kd.get("title") or kid)})
        judgment_chapters[kid] = keys

    verdict_labels = {}
    for kd in plan_doc.judgment_kinds():
        for vid, surf in (plan_doc.judgment_verdicts(str(kd.get("id"))) or {}).items():
            verdict_labels.setdefault(str(vid), str(surf))

    return {"root": root, "case_id": case_id, "meta": meta, "parts": parts,
            "by_key": by_key, "chapters": chapters, "ledger": ledger,
            "groups": groups, "item_keys": item_keys, "per_items": per_items,
            "per_judg": per_judg, "rows_all": rows_all, "declared": declared,
            "judgment_chapters": judgment_chapters,
            "per_blocks": per_blocks, "per_outline": per_outline,
            # 산문으로만 구성된 장도 열 수 있도록 모든 장의 payload를 생성한다.
            "payload_keys": [p["key"] for p in parts],
            "overview": ov, "lanes": lns, "step": step, "party_owner": party_owner,
            "terms": terms, "kinds": kinds, "verdict_labels": verdict_labels,
            "counts": counts, "matrix": model.matrix(rows_all),
            "anchors": model.anchor_rows(root)}


def anchors_payload(got: dict) -> dict:
    """부록 A의 담당 표기를 뷰에서 사용하는 그룹 ID로 변환한다."""
    spec = plan_doc.anchor_index() or {}
    form = str(spec.get("site_form") or "")
    cols = [str(c).strip() for c in (spec.get("columns") or [])]
    name_col = str(spec.get("name_column") or "")
    kind_col = str(spec.get("kind_column") or "")
    owner_col = str(spec.get("owner_column") or "")
    site_col = str(spec.get("site_column") or "")
    rows = []
    for a in got["anchors"]:
        sites = []
        for s in a.get("sites") or []:
            surf = str(s.get("owner") or "")
            raw = form.format(owner=surf, coord=s.get("coord")) if form else surf
            sites.append({"owner": model.owner_by_surface(surf),
                          "coord": str(s.get("coord") or ""), "raw": raw})
        owners = [model.owner_by_surface(s) for s in (a.get("owners") or [])]
        rows.append({"name": a["name"], "kind": a.get("kind") or "",
                     "owners": [o for o in owners if o], "sites": sites,
                     "absent": bool(a.get("body_absent")),
                     "cells": {name_col: a["name"], kind_col: a.get("kind") or "",
                               owner_col: ", ".join(a.get("owners") or []),
                               site_col: " · ".join(s["raw"] for s in sites) or
                                         str(spec.get("absent_site") or "")}})
    return {"columns": cols, "rows": rows, "site_column": site_col}


def search_payload(got: dict) -> dict:
    """검색 색인. 행 형식은 [종류, 링크, 문장, 태그]이며 종류는 선언과 부록 A에서 읽는다."""
    short = {str(g["id"]): str(g.get("short") or g["id"]) for g in got["groups"]}
    rows = []
    for k in got["item_keys"]:
        for n, it in enumerate(got["per_items"][k]):
            rows.append([str(it.get("kind") or ""), f"#/c/{k}/i/{n}",
                         str(it.get("text") or ""), short.get(str(it.get("owner") or ""), "")])
    for a in got["anchors"]:
        tag = ", ".join(short.get(model.owner_by_surface(s), "")
                        for s in (a.get("owners") or []) if model.owner_by_surface(s))
        rows.append([str(a.get("kind") or ""), "#/anchors", str(a.get("name") or ""), tag])
    scol = str(got["step"].get("step_column") or "")
    if not scol:
        cols = [str(c).strip() for c in (got["step"].get("columns") or [])]
        scol = cols[1] if len(cols) > 1 else ""
    for lane in got["lanes"]:
        for s in lane["steps"]:
            txt = str((s.get("cells") or {}).get(scol) or "").strip()
            if txt:
                rows.append([lane["name"], "#/flow", txt, " → ".join(s.get("parties") or [])])
    return {"rows": rows[:SEARCH_CAP], "total": len(rows)}


def backrefs_payload(got: dict) -> dict:
    """근거 ID별로 그 근거를 인용한 항목의 위치를 모은다."""
    out: dict = {}
    for k in got["item_keys"]:
        for n, it in enumerate(got["per_items"][k]):
            for e in it.get("evidence") or []:
                out.setdefault(e, []).append([k, n, str(it.get("text") or "")])
    return {"map": out}


def shell_payload(case_root: Path, got: dict) -> dict:
    """첫 화면에 필요한 요약 데이터를 구성한다. 장별 본문은 별도로 읽는다."""
    chapters = got["chapters"]
    by_owner_chapter = {str(c.get("owner")): cid
                        for cid, c in chapters.items() if c.get("owner")}
    measured = {k: len(v) for k, v in got["per_items"].items()}
    axes = [{"id": str(a.get("id")), "concept": str(a.get("standard_concept") or ""),
             "specs": [str(s) for s in (a.get("specs") or [])]}
            for a in (plan_doc.axis_map().get("axes") or []) if a.get("id")]
    gs = []
    for g in got["groups"]:
        gid = str(g["id"])
        cid = by_owner_chapter.get(gid, "")
        gs.append({"id": gid, "surface": str(g.get("surface") or ""),
                   "short": str(g.get("short") or ""), "side": str(g.get("side") or ""),
                   "chapter": cid, "count_declared": got["declared"].get(gid),
                   "count_measured": measured.get(cid, 0)})
    # 목차와 본문이 같은 제목을 표시하도록 문서 머리글에서 번호와 제목을 읽는다.
    chs = []
    for p in got["parts"]:
        c = chapters.get(p["key"]) or {}
        gid = str(c.get("owner") or "")
        ol = got["per_outline"].get(p["key"]) or []
        top = next((e for e in ol if e["level"] <= 2), None)
        secs = [{"n": e["num"], "t": e["title"], "a": e["anchor"]}
                for e in ol if e["level"] == 3]
        chs.append({"key": p["key"], "file": p["name"],
                    "title": str(c.get("title") or p["key"]),
                    "num": str((top or {}).get("num") or ""),
                    "head": str((top or {}).get("title") or ""),
                    "anchor": str((top or {}).get("anchor") or ""),
                    "sections": secs,
                    "owner": gid, "side": str(c.get("side") or ""),
                    "kind": str(c.get("kind") or ""),
                    "count_declared": got["declared"].get(gid)})
    lane_cols = [str(c).strip() for c in (got["step"].get("columns") or [])]
    return {
        # 케이스 ID는 `model.deliverable`이 검증한 선언값을 사용한다.
        "case_id": got["case_id"],
        "sha256": str(got["meta"].get("answer_sha256") or ""),
        "pipeline": str(got["meta"].get("pipeline") or ""),
        # 링크 경로는 실제 분할 문서의 디렉토리에서 읽는다.
        "source_dir": "../" + Path(got["parts"][0]["path"]).parent.name,
        "groups": gs,
        "axes": axes,
        "chapters": chs,
        "item_chapters": got["item_keys"],
        "matrix": got["matrix"],
        "counts": got["counts"],
        "overview": got["overview"],
        "lanes": [{"name": l["name"], "trigger": l["trigger"], "steps": l["steps"]}
                  for l in got["lanes"]],
        "lane_columns": lane_cols,
        "lane_actor_column": str(got["step"].get("actors_column") or ""),
        "party_owner": got["party_owner"],
        "terms": got["terms"],
        "ledger": {"ids": len(got["ledger"].get("ids") or {}),
                   "notes": got["ledger"].get("notes") or []},
        # 탐색 목록과 화면 제목이 함께 사용할 공통 뷰 이름을 정의한다.
        "views": [
            {"id": "/", "title": "이 기능 한눈에",
             "hint": "담당별 · 레이어별 해야 할 일 건수"},
            {"id": "flow", "title": "절차 — 담당끼리 주고받는 순서",
             "hint": "누가 무엇을 언제 넘기는가"},
            {"id": "anchors", "title": "표준 이름으로 찾기",
             "hint": "IE·필드 · 메시지 · MAC CE · 절 번호"},
            {"id": "terms", "title": "용어 표",
             "hint": "줄인 말과 풀어 쓴 말의 대조"},
            {"id": "src", "title": "이 화면의 출처",
             "hint": "어느 문서를 읽었고 수가 맞는가"},
        ],
        "judgment_kinds": got["kinds"],
        "judgment_chapters": got["judgment_chapters"],
        "verdict_labels": got["verdict_labels"],
        "notes": [],
    }


def _publish_ui(ui: Path, texts: dict[str, str]) -> None:
    """새 화면을 준비한 뒤 교체한다. 복원 실패 시 이전 화면의 경로를 보존한다.

    같은 케이스의 생성기는 부모 디렉터리 잠금을 공유한다. 디렉터리 두 번의 rename은
    전원 중단이나 잠금을 쓰지 않는 독자에게 하나의 원자적 교체를 제공하지 않는다.
    """
    fd = os.open(ui.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if ui.is_symlink() or (ui.exists() and not ui.is_dir()):
            raise ValueError(f"UI 출력은 일반 디렉터리여야 합니다: {ui}")
        work = Path(tempfile.mkdtemp(prefix=f".{ui.name}-build-", dir=ui.parent))
        keep_recovery = False
        try:
            stage, backup = work / "next", work / "previous"
            if ui.exists():
                shutil.copytree(ui, stage, symlinks=True)
            else:
                stage.mkdir()
            for old in stage.iterdir():
                if (old.is_file() or old.is_symlink()) and (
                        old.name in (SHELL_NAME, CSS_NAME, JS_NAME, DATA_NAME)
                        or (old.name.startswith(model.PART_PREFIX)
                            and old.name.endswith(".js"))):
                    old.unlink()
            for name, text in texts.items():
                if Path(name).name != name or name in {".", ".."}:
                    raise ValueError(f"UI 파일 이름은 단일 경로 요소여야 합니다: {name!r}")
                write_text_atomic(stage / name, text)
            try:
                if ui.exists():
                    ui.rename(backup)
                stage.rename(ui)
            except BaseException:
                if backup.exists():
                    try:
                        if ui.exists():
                            ui.rename(stage)
                        backup.rename(ui)
                    except BaseException as recovery_error:
                        keep_recovery = True
                        raise RuntimeError(f"이전 UI 복원 필요: {backup}") from recovery_error
                raise
        finally:
            if not keep_recovery:
                shutil.rmtree(work)
    finally:
        os.close(fd)


def write_case(case_root: Path) -> dict:
    got = collect(case_root)
    ui = got["root"] / model.UI_DIR_NAME

    shell = shell_payload(case_root, got)
    texts = {}

    def put(name: str, text: str):
        # 중복 파일명이 앞서 생성한 payload를 덮어쓰기 전에 오류로 처리한다.
        if name in texts:
            raise ValueError(f"UI 데이터 파일 이름이 중복되었습니다: {name!r}")
        texts[name] = text

    def put_part(kind: str, key: str, payload: dict):
        """`model.part_stem` 규칙에 따라 분할 데이터 파일 하나를 생성한다."""
        stem = model.part_stem(kind, key)
        put(f"{model.PART_PREFIX}{stem}.js",
            f"window.FEATURE_UI.__part({_js(stem)}, {_js(payload)});\n")

    put(SHELL_NAME, assets.SHELL_HTML
        .replace("__TITLE__", _esc(shell["case_id"]))
        .replace("__CASE__", _esc(shell["case_id"])))
    put(CSS_NAME, assets.VIEW_CSS)
    put(JS_NAME, assets.VIEW_JS)
    put(DATA_NAME, "window.FEATURE_UI = " + _js(shell) + ";\n")

    for k in got["payload_keys"]:
        payload = {"items": [_compact(it) for it in got["per_items"].get(k, [])],
                   "judgments": got["per_judg"].get(k, []),
                   "blocks": got["per_blocks"].get(k, [])}
        put_part("chapter", k, payload)

    for key, payload in (("anchors", anchors_payload(got)),
                         ("search", search_payload(got)),
                         ("backrefs", backrefs_payload(got))):
        put_part("table", key, payload)

    _publish_ui(ui, texts)
    return {"case": case_root.name, "case_id": got["case_id"], "ui": ui,
            "files": list(texts), "items": len(got["rows_all"]),
            "counts": got["counts"], "anchors": len(got["anchors"]),
            "sha256": shell["sha256"]}


def write_index(built: list) -> Path:
    """케이스별 요약과 열람 링크를 담은 색인을 생성한다.

    색인은 이번 호출에서 성공한 `built` 목록으로 덮어쓴다. `--case-dir` 로 한 케이스만
    만들 때 기존 전체 색인을 유지하려면 `--no-index` 를 함께 준다.

    케이스마다 현재 뷰로 연결되는 링크 하나를 제공한다. 검색어는 링크를 통해
    해당 케이스로 전달하고, 본문을 가진 케이스 뷰에서 검색한다.
    """
    cols = ("기능", "해야 할 일", "표준 이름", "문서 sha256")
    head = "".join(f"<th>{_esc(c)}</th>" for c in cols) + "<th>보기</th>"
    body = []
    for b in built:
        href = f"{_esc(b['case'])}/{model.UI_DIR_NAME}/{SHELL_NAME}"
        body.append(
            f'<tr data-case="{_esc(b["case"])}"><td>{_esc(b["case"])}</td>'
            f"<td>{b['items']}</td><td>{b['anchors']}</td>"
            f'<td class="mono">{_esc(b["sha256"][:16])}…</td>'
            f'<td><a class="door" href="{href}">열람</a></td></tr>')
    block = (f'<div class="case"><table><thead><tr>{head}</tr></thead>'
             f'<tbody>{"".join(body)}</tbody></table></div>')
    out = CASES_ROOT / INDEX_NAME
    write_text_atomic(out, assets.INDEX_HTML.replace("__CASES__", block))
    return out


def iter_cases(case_dir: str | None) -> list:
    if case_dir:
        return [Path(case_dir).resolve()]
    if not CASES_ROOT.is_dir():
        return []
    return sorted(p for p in CASES_ROOT.iterdir()
                  if p.is_dir() and not p.name.startswith("."))


def main() -> int:
    ap = argparse.ArgumentParser(description="feature 케이스 열람 웹 뷰 생성기")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체)")
    ap.add_argument("--no-index", action="store_true", help="케이스 색인을 내지 않는다")
    args = ap.parse_args()

    print(f"=== build_feature_ui v{__version__} ===")
    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] 케이스 0건: {_rel(CASES_ROOT)} — 아무것도 만들지 않았다")
        return 0

    built, failed = [], 0
    for cd in cases:
        try:
            got = write_case(cd)
        except ValueError as e:
            print(f"[FAIL] {cd.name} — {e}")
            failed += 1
            continue
        built.append(got)
        bad = [r for r in (got["counts"].get("rows") or []) if not r["agree"]]
        print(f"[OK]   {got['case']} — 파일 {len(got['files'])}개 · "
              f"항목 {got['items']}건 · 이름 {got['anchors']}건 · "
              f"수 대조 {len(got['counts'].get('rows') or [])}담당 중 어긋남 {len(bad)}건 "
              f"→ {_rel(got['ui'])}")
        for n in got["counts"].get("notes") or []:
            print(f"       표지 {n.get('code')} — {n.get('owner') or n.get('chapter') or ''}")

    if built and not args.no_index:
        print(f"[OK]   색인 → {_rel(write_index(built))}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
