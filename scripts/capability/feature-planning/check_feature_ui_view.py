#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_feature_ui_view.py — 웹 뷰의 데이터와 현재 기획 문서의 일치를 검사한다.

Spec: docs/capability/feature-planning/README.md §2 배치 계약(`cases/<FEATURE>_probe/ui/`)
Ontology: n/a (산출물 검증 도구)

문서 해시·케이스 ID, JS가 참조하는 필드, 장·공통 표의 데이터 파일,
선언·실측·항목 수, 담당 목록, 링크 대상, 문서와 목차의 일치를 검사한다.
본문 검색 함수의 정의·호출과 머리글 앵커, 색인에서 케이스 뷰로의 검색어 전달,
독자용 문장의 금지 어휘도 선언과 대조한다.

레이아웃·문장의 가독성·본문 내용의 정확성은 별도 검토 대상이다. 뷰가 없는
케이스는 SKIP으로 보고한다. 필드 검사는 `D.name` 형태의 정적 참조를,
검색 링크 검사는 항목 경로를 대상으로 한다. 화면 주석은 선언에 따라 어휘 검사에서
제외한다. 담당·장·판정 이름은 산출물의 선언에서 읽고, 생성기를 실행하지 않고
기존 산출물끼리 대조한다.

`test_ui_view_gate.py`는 정상 뷰와 변이 뷰의 판정 및 종료 코드를 대조한다.

사용:
    python3 check_feature_ui_view.py                 # cases/ 전체 순회
    python3 check_feature_ui_view.py --case-dir "docs/capability/feature-planning/cases/my-feature-case"

blocking FAIL이 있으면 exit 1, 나머지는 exit 0이다. 뷰가 있더라도 내용 판정이
모두 생략되면 `case.nothing_adjudicated`로 FAIL을 보고한다. LLM 호출: 0건.

## Changelog
- 1.0.0: 케이스 경로 해석, 필수 파일, 문서 해시, 필드 이름, 데이터 파일,
  항목 수, 담당 목록, 링크 대상을 검사하는 행을 추가했다.
- 1.1.0: 케이스 경로 해석에 회수 기록의 `case_id`를 사용하고,
  형제 판본의 뷰를 검사하던 행을 제거했다.
- 1.2.0: 목차 일치 검사(⑦)를 추가하고 데이터 파일 존재 검사를 목차의 모든 장으로
  확대했다. 이전에는 뷰가 절 번호를 자체 분류로 바꾸거나 산문뿐인 장을 누락할 수 있었다.
- 1.3.0: 장 데이터와 공통 표 데이터를 파일명 접두사로 구분하고 필드 형식 검사(⑨)를
  추가했다. 이전에는 두 종류가 같은 이름을 사용하면 하나의 파일을 함께 참조할 수 있었다.
- 1.4.0: 본문 검색 함수 검사(⑩)와 색인의 검색어 전달 검사(⑪)를 추가했다.
  이전 검사는 생성기의 색인만 검색하는 구현도 허용했다. 색인 검사는 케이스 순회와
  별도로 실행한다. 케이스 목록이 비어 있으면 전체 실행을 SKIP으로 보고한다.
- 1.5.0: 화면 문장의 독자 어휘 검사(⑧)를 추가했다. 이전에는 마크다운 세 파일만
  검사했다. 화면 검사도 `coined_terms`를 사용하며 케이스 순회와 별도로 한 번 실행한다.
"""
from __future__ import annotations

__version__ = "1.5.0"

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
import feature_ui_model as model  # noqa: E402
import plan_doc  # noqa: E402

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"
BLOCKING_TOKEN = "FEATURE-UI-VIEW"
PRECONDITION_FAMILY = "artifact"

# 뷰 파일명과 직렬화 형식. 담당·장·판정 이름은 산출물의 선언에서 읽는다.
UI_DIR = "ui"
SHELL_NAME = "data.js"
REQUIRED_FILES = ("index.html", "view.css", "view.js", SHELL_NAME)
# 데이터 파일의 접두사는 model의 선언을 사용해 생성기와 읽기 규칙을 공유한다.
PART_GLOB = model.PART_PREFIX + "*.js"
ANCHORS_KEY = "anchors"
SEARCH_KEY = "search"
ITEM_OWNER_KEY = "o"
# 장 데이터의 필수 필드이며 화면의 p.items·p.judgments·p.blocks 참조와 대응한다.
CHAPTER_FIELDS = ("items", "judgments", "blocks")

_SHELL_RE = re.compile(r"^\s*window\.FEATURE_UI\s*=\s*(\{.*\})\s*;\s*$", re.S)
_PART_RE = re.compile(
    r"^\s*window\.FEATURE_UI\.__part\(\s*(\"(?:[^\"\\]|\\.)*\")\s*,\s*(\{.*\})\s*\)\s*;\s*$", re.S)
_READ_RE = re.compile(r"D\.([A-Za-z_][A-Za-z_0-9]*)")
_ASSIGN_RE = re.compile(r"D\.([A-Za-z_][A-Za-z_0-9]*)\s*=(?!=)")
_ROUTE_RE = re.compile(r"^#/c/([A-Za-z_0-9]+)/i/(\d+)$")
_TABLE_CALL_RE = re.compile(r"needTable\(\s*'([A-Za-z_0-9]+)'")
# 본문 검색에 사용하는 함수 이름과 호출 형식. 장 데이터의 blocks를 검색하는 구현과 연결된다.
BODY_SCAN_FN = "bodyRows"
_BODY_SCAN_RE = re.compile(r"function\s+%s\s*\(" % BODY_SCAN_FN)
_BODY_CALL_RE = re.compile(r"%s\(\s*c\.key" % BODY_SCAN_FN)
# 색인에서 케이스 뷰로 검색어를 전달하는 HTML·경로 형식. 회귀도 이 상수를 사용한다.
INDEX_QUERY_ID = "q"
INDEX_DOOR_CLASS = "door"
SEARCH_ROUTE = "#/s/"
_DOOR_MARK = 'class="%s"' % INDEX_DOOR_CLASS
_INDEX_QUERY_RE = re.compile(r'id="%s"' % re.escape(INDEX_QUERY_ID))
_INDEX_DOOR_RE = re.compile(r"'%s'\s*\+\s*encodeURIComponent" % re.escape(SEARCH_ROUTE))
# 화면 문장에서 주석을 제외하고 HTML 본문과 JS 문자열을 추출한다.
# 검사할 용어 목록은 audience_vocabulary.coined_terms에서 읽는다.
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_LINE_COMMENT = re.compile(r"(?m)^\s*//.*$")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_HTML_TEXT = re.compile(r">([^<>]+)<")
_JS_STR = re.compile(r"'((?:[^'\\\n]|\\.)*)'|\"((?:[^\"\\\n]|\\.)*)\"")
_HANGUL = re.compile(r"[가-힣]")


def _rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(PROJECT_ROOT))
    except Exception:
        return str(p)


# ---------------------------------------------------------------------------
# 기존 웹 화면의 데이터 읽기
# ---------------------------------------------------------------------------

def read_shell(ui: Path) -> dict:
    m = _SHELL_RE.match((ui / SHELL_NAME).read_text(encoding="utf-8"))
    if not m:
        raise ValueError(f"{SHELL_NAME}에 window.FEATURE_UI 객체 대입문이 없다")
    shell = json.loads(m.group(1))
    for key in ("chapters", "groups"):
        if key in shell:
            _object_rows(shell[key], key)
    for group in shell.get("groups", []):
        if not isinstance(group.get("id"), str) or not group["id"].strip():
            raise ValueError("groups.id는 비어 있지 않은 문자열이어야 한다")
    for chapter in shell.get("chapters", []):
        if "sections" in chapter:
            _object_rows(chapter["sections"], "chapters의 sections")
    if "counts" in shell:
        if not isinstance(shell["counts"], dict):
            raise ValueError("counts는 객체여야 한다")
        if "rows" in shell["counts"]:
            _object_rows(shell["counts"]["rows"], "counts의 rows")
    if "item_chapters" in shell:
        _string_rows(shell["item_chapters"], "item_chapters")
    if "judgment_chapters" in shell:
        if not isinstance(shell["judgment_chapters"], dict):
            raise ValueError("judgment_chapters는 객체여야 한다")
        for keys in shell["judgment_chapters"].values():
            _string_rows(keys, "judgment_chapters의 장 목록")
    return shell


def _object_rows(value, label: str) -> None:
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise ValueError(f"{label}는 객체의 배열이어야 한다")


def _string_rows(value, label: str) -> None:
    if not isinstance(value, list) or any(not isinstance(row, str) for row in value):
        raise ValueError(f"{label}는 문자열의 배열이어야 한다")


def _validate_part(kind: str, key: str, payload: dict) -> None:
    """실제로 읽는 배열의 형태를 확인한다. 필수 필드는 별도 판정 행에서 검사한다."""
    if kind == "chapter":
        for field in CHAPTER_FIELDS:
            if field in payload:
                _object_rows(payload[field], field)
    elif kind == "table" and key == ANCHORS_KEY and "rows" in payload:
        _object_rows(payload["rows"], "anchors의 rows")
        for row in payload["rows"]:
            if "owners" in row:
                _string_rows(row["owners"], "anchors의 owners")
            if "sites" in row:
                _object_rows(row["sites"], "anchors의 sites")
    elif kind == "table" and key == SEARCH_KEY and "rows" in payload:
        rows = payload["rows"]
        if not isinstance(rows, list) or any(
                not isinstance(row, list) or len(row) < 2 or not isinstance(row[1], str)
                for row in rows):
            raise ValueError("search.rows는 검색 경로를 두 번째 값으로 가진 배열의 배열이어야 한다")


def read_parts(ui: Path) -> tuple:
    """(장 데이터, 공통 표 데이터, 읽기·형식 오류 목록)을 반환한다.

    파일명과 내부 선언 키를 대조하고 model.PART_KINDS의 접두사로 종류를 구분한다.
    접두사·키·내용 형식이 맞지 않는 파일은 오류 목록에 추가한다."""
    chapters, tables, bad = {}, {}, []
    for p in sorted(ui.glob(PART_GLOB)):
        stem = p.name[len(model.PART_PREFIX):-len(".js")]
        try:
            m = _PART_RE.match(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeError) as e:
            bad.append(f"{p.name}: 읽지 못했다({e})")
            continue
        if not m:
            bad.append(f"{p.name}: window.FEATURE_UI.__part 호출 형식이 아니다")
            continue
        try:
            declared, payload = json.loads(m.group(1)), json.loads(m.group(2))
        except ValueError as e:
            bad.append(f"{p.name}: 읽지 못했다({e})")
            continue
        if str(declared) != stem:
            bad.append(f"{p.name}: 선언한 키 {declared!r} 가 파일 이름 {stem!r} 과 다르다")
            continue
        kind, key = model.part_split(stem)
        try:
            _validate_part(kind, key, payload)
        except ValueError as e:
            bad.append(f"{p.name}: {e}")
            continue
        if kind == "chapter":
            chapters[key] = payload
        elif kind == "table":
            tables[key] = payload
        else:
            bad.append(f"{p.name}: 데이터 파일의 종류를 구분하는 접두사가 없다"
                       f"(허용 접두사: {' · '.join(sorted(model.PART_KINDS.values()))})")
    return chapters, tables, bad


def wanted_chapters(shell: dict) -> set:
    """목차, item_chapters, judgment_chapters가 참조하는 장 키의 합집합을 반환한다."""
    out = {str(c.get("key")) for c in (shell.get("chapters") or []) if c.get("key")}
    out |= {str(k) for k in (shell.get("item_chapters") or [])}
    for keys in (shell.get("judgment_chapters") or {}).values():
        out |= {str(k) for k in (keys or [])}
    return out


# ---------------------------------------------------------------------------
# 판정 행
# ---------------------------------------------------------------------------

def check_delivery(target: Path) -> tuple:
    """(행, 판정할 케이스). 케이스가 이름을 선언하지 않으면 후속 검사는 실행하지 않는다."""
    name = "artifact.delivery_resolved"
    try:
        case_root, case_id = model.deliverable(target)
    except (ValueError, OSError) as e:
        return ((name, "blocking", "FAIL", str(e)), None)
    return ((name, "blocking", "PASS",
             f"조회 기록에 선언된 case_id {case_id!r} — {_rel(case_root)}"), case_root)


def check_present(case_root: Path) -> tuple:
    """검사 행·ui 디렉터리·데이터 선언을 반환하고, 부재나 읽기 실패 시 후속 검사를 중단한다."""
    name = "artifact.ui_present"
    ui = case_root / UI_DIR
    if not ui.is_dir():
        if ui.exists() or ui.is_symlink():
            return ((name, "blocking", "FAIL", f"뷰 경로가 디렉터리가 아니다: {_rel(ui)}"), None, None)
        return ((name, "blocking", "SKIP",
                 f"이 feature 에는 아직 뷰가 없다({_rel(ui)} 부재) — 대조 대상 없음. "
                 f"통과가 아니라 이 실행에서 뷰 계약이 판정되지 않았다는 뜻이다"), None, None)
    missing = [n for n in REQUIRED_FILES if not (ui / n).is_file()]
    if missing:
        return ((name, "blocking", "FAIL",
                 f"뷰의 필수 파일 {len(missing)}건이 없다: {', '.join(missing)}"), ui, None)
    try:
        shell = read_shell(ui)
    except (ValueError, OSError) as e:
        return ((name, "blocking", "FAIL", f"뷰의 선언을 읽지 못했다: {e}"), ui, None)
    return ((name, "blocking", "PASS",
             f"필수 뷰 파일 {len(REQUIRED_FILES)}개 확인 · 데이터 선언 {len(shell)}개"), ui, shell)


def check_not_stale(case_root: Path, shell: dict) -> tuple:
    """뷰에 기록된 SHA-256과 케이스 ID를 현재 문서·디렉토리와 대조한다."""
    name = "view.not_stale"
    plan = case_root / plan_doc.PLAN_NAME
    if not plan.is_file():
        return (name, "blocking", "FAIL",
                f"뷰의 기준 기획 문서가 없다: {_rel(plan)}")
    bad = []
    declared = str(shell.get("sha256") or "")
    actual = planning_common.sha256_file(plan)
    if not declared:
        bad.append("뷰에 기획 문서의 SHA-256이 없다")
    elif declared != actual:
        bad.append(f"뷰에 기록된 SHA-256({declared[:16]}…)과 현재 기획 문서의 SHA-256"
                   f"({actual[:16]}…)이 다르다")
    seat = str(shell.get("case_id") or "")
    if seat != case_root.name:
        bad.append(f"뷰의 case_id {seat!r}와 케이스 디렉터리 이름 {case_root.name!r}이 다르다")
    if bad:
        return (name, "blocking", "FAIL", " · ".join(bad))
    return (name, "blocking", "PASS",
            f"기획 문서의 SHA-256 일치({actual[:16]}…) · case_id와 디렉터리 이름 일치({case_root.name})")


def check_fields(ui: Path, shell: dict, *, js: str | None = None) -> tuple:
    """JS의 D.name 참조 중 대입 대상이 아닌 이름이 shell에 있는지 검사한다."""
    name = "view.fields_backed"
    if js is None:
        js = (ui / "view.js").read_text(encoding="utf-8")
    assigned = set(_ASSIGN_RE.findall(js))
    read = set(_READ_RE.findall(js)) - assigned
    if not read:
        return (name, "blocking", "FAIL",
                "view.js에서 D.name 형식의 데이터 필드 참조를 찾지 못해 필드를 대조할 수 없다")
    missing = sorted(read - set(shell))
    if missing:
        return (name, "blocking", "FAIL",
                f"view.js가 참조하지만 데이터 선언에 없는 필드 {len(missing)}개: {', '.join(missing)}")
    return (name, "blocking", "PASS",
            f"view.js가 참조하는 필드 {len(read)}개가 데이터 선언에 있다(전체 선언 {len(shell)}개)")


def check_payloads(ui: Path, shell: dict, chapters: dict, tables: dict,
                   bad_parts: list, *, js: str | None = None) -> tuple:
    """참조한 장·공통 표의 파일 존재와 참조되지 않은 파일을 검사한다.

    장은 목차·항목·판정의 참조 목록과, 공통 표는 JS의 needTable 호출과 대조한다."""
    name = "view.payloads_complete"
    if js is None:
        js = (ui / "view.js").read_text(encoding="utf-8")
    want = wanted_chapters(shell)
    called = set(_TABLE_CALL_RE.findall(js))
    bad = list(bad_parts)
    if not want:
        bad.append("뷰의 참조 장 목록이 비어 있어 장 데이터를 대조할 수 없다")
    if not called:
        bad.append("view.js에서 needTable 호출을 찾지 못해 공통 표 데이터를 대조할 수 없다")
    missing = sorted(want - set(chapters))
    if missing:
        bad.append(f"뷰가 참조하지만 데이터 파일이 없는 장 {len(missing)}개: {', '.join(missing)}")
    orphan = sorted(set(chapters) - want)
    if orphan:
        bad.append(f"목차·항목·판정 목록에서 참조하지 않는 장 데이터 {len(orphan)}개: {', '.join(orphan)}")
    unmade = sorted(called - set(tables))
    if unmade:
        bad.append(f"needTable에서 참조하지만 데이터 파일이 없는 공통 표 {len(unmade)}개: "
                   f"{', '.join(unmade)}")
    idle = sorted(set(tables) - called)
    if idle:
        bad.append(f"needTable에서 참조하지 않는 공통 표 데이터 {len(idle)}개: {', '.join(idle)}")
    if bad:
        return (name, "blocking", "FAIL", " · ".join(bad))
    return (name, "blocking", "PASS",
            f"참조된 장 {len(want)}개와 공통 표 {len(called)}개의 데이터 파일을 확인했다")


def check_part_shapes(chapters: dict, tables: dict) -> tuple:
    """장 데이터에 items·judgments·blocks가 있고 공통 표에는 이 필드가 없는지 검사한다.

    공통 표의 빈 객체도 오류로 보고한다. 필드 내용과 원문 의미의 일치는 별도 검사 대상이다."""
    name = "view.part_shape_matches_kind"
    bad = []
    # _PART_RE가 JSON 객체 형식만 허용하므로 이 단계에서는 필드 구성을 검사한다.
    for key in sorted(chapters):
        p = chapters[key]
        lack = [f for f in CHAPTER_FIELDS if f not in p]
        if lack:
            bad.append(f"장 데이터 {key!r}에 필수 필드 {', '.join(lack)}이 없다")
    for key in sorted(tables):
        p = tables[key]
        if not p:
            bad.append(f"공통 표 데이터 {key!r}가 빈 객체다")
        wear = [f for f in CHAPTER_FIELDS if f in p]
        if wear:
            bad.append(f"공통 표 데이터 {key!r}에 장 전용 필드({', '.join(wear)})가 있다")
    if not chapters and not tables:
        bad.append("장·공통 표 데이터가 모두 없어 필드 구성을 검사할 수 없다")
    if bad:
        return (name, "blocking", "FAIL", " · ".join(bad))
    return (name, "blocking", "PASS",
            f"장 데이터 {len(chapters)}개에 {'·'.join(CHAPTER_FIELDS)} 필드가 있고, "
            f"공통 표 {len(tables)}개에는 장 전용 필드가 없다")


def check_outline(ui: Path, shell: dict) -> tuple:
    """원문 파일의 장 번호·제목과 3단계 머리글 목록을 뷰의 목차와 대조한다.
    원문 머리글 해석은 model.outline을 사용한다."""
    name = "view.outline_matches_page"
    chs = shell.get("chapters") or []
    if not chs:
        return (name, "blocking", "FAIL",
                "뷰의 장 목록이 비어 있어 원문 목차를 대조할 수 없다")
    src = ui / str(shell.get("source_dir") or "")
    bad, secs = [], 0
    for c in chs:
        key = str(c.get("key") or "?")
        f = src / str(c.get("file") or "")
        if not f.is_file():
            bad.append(f"{key}: 원문 파일이 없다({c.get('file')})")
            continue
        ol = model.outline(f.read_text(encoding="utf-8").splitlines())
        top = next((e for e in ol if e["level"] <= 2), None)
        if top is None:
            bad.append(f"{key}: 원문에 장 제목으로 사용할 머리글이 없다")
            continue
        if str(c.get("num") or "") != top["num"] or str(c.get("head") or "") != top["title"]:
            bad.append(f"{key}: 뷰 목차의 {c.get('num')!r}·{c.get('head')!r}와 "
                       f"원문의 {top['num']!r}·{top['title']!r}가 다르다")
        want = [(e["num"], e["title"], e["anchor"]) for e in ol if e["level"] == 3]
        got = [(str(x.get("n") or ""), str(x.get("t") or ""), str(x.get("a") or ""))
               for x in (c.get("sections") or [])]
        if want != got:
            bad.append(f"{key}: 뷰의 절 목록 {len(got)}행과 원문의 절 목록 {len(want)}행이 다르다")
        secs += len(want)
    if bad:
        return (name, "blocking", "FAIL",
                f"뷰 목차와 원문이 일치하지 않는 항목 {len(bad)}건: {'; '.join(bad[:5])}")
    return (name, "blocking", "PASS",
            f"장 {len(chs)}개의 번호·제목과 절 목록 {secs}행이 원문 머리글과 일치한다")


def check_counts(shell: dict, chapters: dict, case_root: Path | None = None) -> tuple:
    """문서·뷰의 선언 수, 뷰의 실측 수, 장 데이터의 담당별 항목 수를 대조한다."""
    name = "view.counts_agree"
    rows = ((shell.get("counts") or {}).get("rows") or [])
    if not rows:
        return (name, "blocking", "FAIL",
                "항목 수 집계 행이 없어 선언·실측 값을 대조할 수 없다")
    tally: dict = {}
    for p in chapters.values():
        for it in (p.get("items") or []):
            o = str(it.get(ITEM_OWNER_KEY) or "")
            tally[o] = tally.get(o, 0) + 1
    bad = []
    if case_root is not None:
        try:
            source = model.counts_agree(case_root)
            source_rows = source.get("rows") or []
            if source.get("notes") or not source_rows:
                bad.append("current source navigation counts could not be fully resolved")
            source_counts = {(str(r.get("owner") or ""), str(r.get("chapter") or "")): r.get("declared") for r in source_rows}
            ui_counts = {(str(r.get("owner") or ""), str(r.get("chapter") or "")): r.get("declared") for r in rows}
            if source_counts != ui_counts:
                bad.append("UI declared counts differ from current source navigation declarations")
        except (OSError, ValueError, KeyError, SystemExit) as e:
            bad.append(f"source count validation incomplete: {type(e).__name__}")
    seen = set()
    for r in rows:
        owner = str(r.get("owner") or "")
        key = (owner, str(r.get("chapter") or ""))
        if key in seen:
            bad.append(f"{owner}: 담당·장 집계 행이 중복됐다")
        seen.add(key)
        dec, mea = r.get("declared"), r.get("measured")
        if type(dec) is not int or type(mea) is not int or dec < 0 or mea < 0:
            bad.append(f"{owner}: 선언·실측은 0 이상의 정수여야 한다")
        if dec != mea or r.get("agree") is not True:
            bad.append(f"{owner}: 선언 수 {dec}와 실측 수 {mea}가 다르거나 agree가 true가 아니다")
        got = tally.get(owner, 0)
        if mea != got:
            bad.append(f"{owner}: 뷰의 실측 항목 수 {mea}와 장 데이터의 항목 수 {got}가 다르다")
    extra = sorted(o for o in tally if o not in {str(r.get("owner") or "") for r in rows})
    if extra:
        bad.append(f"집계 행에 없는 담당의 항목이 있다: {', '.join(extra)}")
    if bad:
        return (name, "blocking", "FAIL", f"항목 수 대조 오류 {len(bad)}건: {'; '.join(bad[:6])}")
    return (name, "blocking", "PASS",
            f"집계 {len(rows)}행의 선언 수·실측 수·장 데이터 항목 수가 같다(항목 {sum(tally.values())}건)")


def check_owners(shell: dict, tables: dict) -> tuple:
    """이름 색인의 담당 목록이 비어 있지 않고 모든 담당 ID가 groups에 있는지 검사한다."""
    name = "view.owner_resolved"
    ids = {str(g.get("id")) for g in (shell.get("groups") or [])}
    if not ids:
        return (name, "blocking", "FAIL", "뷰의 groups가 비어 있어 담당 ID를 대조할 수 없다")
    an = tables.get(ANCHORS_KEY)
    if an is None:
        return (name, "blocking", "FAIL",
                f"이름 색인 데이터({ANCHORS_KEY})가 없어 담당 ID를 검사할 수 없다")
    rows = an.get("rows") or []
    if not rows:
        return (name, "blocking", "SKIP",
                "이름 0건 — 대조 대상 없음이며 통과가 아니다")
    empty, unknown = [], set()
    for r in rows:
        owners = [str(x) for x in (r.get("owners") or [])]
        if not owners:
            empty.append(str(r.get("name") or "?"))
        unknown |= {o for o in owners if o not in ids}
        for s in (r.get("sites") or []):
            o = str(s.get("owner") or "")
            if o and o not in ids:
                unknown.add(o)
    bad = []
    if empty:
        bad.append(f"담당이 빈 이름 {len(empty)}건: {', '.join(empty[:5])}")
    if unknown:
        bad.append(f"groups에 등록되지 않은 담당 ID {len(unknown)}개: {', '.join(sorted(unknown)[:5])}")
    if bad:
        return (name, "blocking", "FAIL", " · ".join(bad))
    return (name, "blocking", "PASS",
            f"이름 색인 {len(rows)}행의 담당이 비어 있지 않고 모든 담당 ID가 groups의 {len(ids)}개 ID에 포함된다")


def check_links(ui: Path, shell: dict, chapters: dict, tables: dict) -> tuple:
    """원문 파일 존재와 해석 가능한 항목 검색 경로의 장·항목 인덱스를 검사한다."""
    name = "view.links_resolve"
    bad = []
    src = str(shell.get("source_dir") or "")
    base = None
    if not src:
        bad.append("source_dir에 원문 디렉터리 경로가 없다")
    else:
        cand = ui / src
        if cand.is_dir():
            base = cand
        else:
            bad.append(f"source_dir의 원문 디렉터리가 없다: {src}")
    if base is not None:
        decl = shell.get("chapters") or []
        if not decl:
            bad.append("뷰의 chapters 목록이 비어 있어 원문 파일을 대조할 수 없다")
        miss = [str(c.get("file") or "") for c in decl
                if not (base / str(c.get("file") or "")).is_file()]
        if miss:
            bad.append(f"원문 파일 {len(miss)}개가 없다: {', '.join(miss[:4])}")
    sp = tables.get(SEARCH_KEY)
    if sp is None:
        bad.append(f"검색 데이터({SEARCH_KEY})가 없다")
    else:
        srows = sp.get("rows") or []
        hit, dead = 0, []
        for r in srows:
            m = _ROUTE_RE.match(str(r[1]) if len(r) > 1 else "")
            if not m:
                continue
            hit += 1
            items = (chapters.get(m.group(1)) or {}).get("items")
            try:
                position = int(m.group(2))
            except ValueError:
                position = None
            if items is None or position is None or position >= len(items):
                dead.append(str(r[1])[:160])
        if srows and not hit:
            bad.append("검색 데이터에서 #/c/<장 키>/i/<항목 인덱스> 형식의 항목 링크를 한 건도 찾지 못했다")
        if dead:
            bad.append(f"장 또는 항목 인덱스가 유효하지 않은 검색 링크 {len(dead)}개: {', '.join(dead[:4])}")
    if bad:
        return (name, "blocking", "FAIL", " · ".join(bad))
    nsearch = len((tables.get(SEARCH_KEY) or {}).get("rows") or [])
    return (name, "blocking", "PASS",
            f"원문 파일 {len(shell.get('chapters') or [])}개가 {src}에 존재 · "
            f"검색 {nsearch}행 중 해석 가능한 항목 링크의 장·항목 인덱스를 확인했다")


def check_search_body(ui: Path, chapters: dict, *, js: str | None = None) -> tuple:
    """JS의 본문 검색 함수 정의·호출과 장별 본문·머리글 앵커를 검사한다.

    정적 코드 패턴과 데이터 존재를 확인한다. 검색 결과의 실제 동작은 JS 회귀에서 확인한다."""
    name = "view.search_reads_body"
    if js is None:
        js = (ui / "view.js").read_text(encoding="utf-8")
    bad = []
    if not _BODY_SCAN_RE.search(js):
        bad.append("view.js에 본문 검색 함수 bodyRows의 정의를 찾지 못했다")
    if not _BODY_CALL_RE.search(js):
        bad.append("view.js에 장 키(c.key)를 전달하는 bodyRows 호출을 찾지 못했다")
    if not chapters:
        bad.append("장 데이터가 없어 본문과 머리글 앵커를 검사할 수 없다")
    empty, unanchored, heads = [], [], 0
    for key in sorted(chapters):
        blocks = chapters[key].get("blocks")
        if not blocks:
            empty.append(key)
            continue
        for b in blocks:
            if not isinstance(b, dict) or b.get("t") != "h":
                continue
            heads += 1
            if not str(b.get("anchor") or ""):
                unanchored.append(f"{key}:{str(b.get('text') or '')[:20]}")
    if empty:
        bad.append(f"blocks가 비어 있는 장 {len(empty)}개: {', '.join(empty[:4])}")
    if unanchored:
        bad.append(f"anchor가 없는 머리글 {len(unanchored)}개: {', '.join(unanchored[:3])}")
    if chapters and not heads:
        bad.append("장 데이터에 머리글 블록(t=h)이 없어 앵커를 검사할 수 없다")
    if bad:
        return (name, "blocking", "FAIL", " · ".join(bad))
    return (name, "blocking", "PASS",
            f"본문 검색 함수의 정의·장별 호출 패턴과 장 {len(chapters)}개의 blocks, 머리글 {heads}개의 anchor를 확인했다")


def check_index_door(index: Path) -> tuple:
    """케이스 색인의 검색 입력, 케이스 링크, 인코딩된 검색어 전달 패턴을 검사한다."""
    name = "view.index_hands_over_query"
    if not index.is_file():
        return (name, "blocking", "FAIL",
                f"케이스 색인 HTML 파일이 없다: {_rel(index)}")
    try:
        html = index.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as e:
        return (name, "blocking", "FAIL", f"케이스 색인을 읽지 못했다: {e}")
    bad = []
    ndoor = html.count(_DOOR_MARK)
    if not _INDEX_QUERY_RE.search(html):
        bad.append("케이스 색인에 검색어 입력 요소(id=q)가 없다")
    if not ndoor:
        bad.append("케이스 색인에 케이스 링크(class=door)가 없어 검색어 전달을 대조할 수 없다")
    if not _INDEX_DOOR_RE.search(html):
        bad.append("케이스 뷰로 인코딩된 검색어를 전달하는 #/s/ 경로 생성 패턴이 없다")
    if bad:
        return (name, "blocking", "FAIL", " · ".join(bad))
    return (name, "blocking", "PASS",
            f"검색어 입력·케이스 링크 {ndoor}개와 인코딩된 검색어 전달 패턴을 확인했다")


def screen_sentences(path: Path, how: str) -> list:
    """선언에 따라 주석을 제외한 뒤 HTML 텍스트·JS 문자열에서 한글이 포함된 문장을 추린다."""
    raw = path.read_text(encoding="utf-8")
    body = _HTML_COMMENT.sub(" ", _LINE_COMMENT.sub(" ", _BLOCK_COMMENT.sub(" ", raw)))
    out = []
    if "html_text" in how:
        out += [m.group(1) for m in _HTML_TEXT.finditer(body)]
    if "string_literals" in how:
        out += [m.group(1) or m.group(2) or "" for m in _JS_STR.finditer(body)]
    return [t for t in out if _HANGUL.search(t)]


def check_reader_words(cases: list, index: Path) -> tuple:
    """선언된 화면 파일의 문장을 audience_vocabulary.coined_terms와 대조한다.

    파일·읽기 방식은 screen_surfaces에서 읽는다. protected_terms의 병기 여부는
    문서 검사에서 확인하며, 이 함수는 화면의 금지 어휘만 검사한다."""
    name = "view.reader_words"
    decl = plan_doc.screen_surfaces()
    terms = [t for t in (plan_doc.audience_vocabulary().get("coined_terms") or [])
             if isinstance(t, dict) and t.get("term")]
    if not terms:
        return (name, "blocking", "SKIP",
                "audience_vocabulary.coined_terms 선언 없음 — 대조 불가(SKIP)")
    seats: list = []
    for surf in decl.get("surfaces") or []:
        path, scope, how = surf.get("path"), surf.get("scope"), str(surf.get("read") or "")
        if scope == "cases_root":
            seats.append((index.parent / path, how))
        elif scope == "case":
            seats += [(c / path, how) for c in cases]
        else:
            return (name, "blocking", "FAIL",
                    f"screen_surfaces에 지원하지 않는 scope가 있다: {scope!r}")
    present = [(q, how) for q, how in seats if q.is_file()]
    if not present:
        return (name, "blocking", "SKIP",
                f"선언된 화면 파일 {len(seats)}개가 모두 없어 문장을 검사할 수 없다(SKIP)")
    bad, scanned = [], 0
    for q, how in present:
        try:
            lines = screen_sentences(q, how)
        except (OSError, UnicodeError) as e:
            bad.append(f"{_rel(q)}: 화면 문장을 읽지 못했다({e})")
            continue
        scanned += len(lines)
        for text in lines:
            for t in terms:
                if not plan_doc.coined_hit(text, str(t["term"])):
                    continue
                bad.append(f"{_rel(q)}: {t['term']!r} → {t.get('replacement') or '?'} "
                           f"(…{text.strip()[:38]}…)")
    if not scanned:
        bad.append(f"화면 파일 {len(present)}개에서 한글 문장을 추출하지 못해 어휘를 검사할 수 없다")
    if bad:
        return (name, "blocking", "FAIL",
                f"화면 문장 어휘 검사 오류 {len(bad)}건: " + " · ".join(bad[:4]))
    return (name, "blocking", "PASS",
            f"화면 파일 {len(present)}개의 한글 문장 {scanned}개에서 금지 어휘 {len(terms)}개를 대조했다")


# ---------------------------------------------------------------------------
# 진입점
# ---------------------------------------------------------------------------

def check_case(target: Path) -> tuple:
    """(판정 행 묶음, 판정한 케이스, 뷰가 있었는가)."""
    row, case_root = check_delivery(target)
    rows = [row]
    if case_root is None:
        return rows, None, False
    row, ui, shell = check_present(case_root)
    rows.append(row)
    if shell is None:
        return rows, case_root, row[2] != "SKIP"
    try:
        js = (ui / "view.js").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as e:
        rows[-1] = ("artifact.ui_present", "blocking", "FAIL", f"화면 코드를 읽지 못했다: {e}")
        return rows, case_root, True
    chapters, tables, bad_parts = read_parts(ui)
    try:
        rows.append(check_not_stale(case_root, shell))
    except (OSError, ValueError) as e:
        rows.append(("view.not_stale", "blocking", "FAIL", f"기획 문서의 해시를 읽지 못했다: {e}"))
    rows.append(check_fields(ui, shell, js=js))
    rows.append(check_payloads(ui, shell, chapters, tables, bad_parts, js=js))
    rows.append(check_part_shapes(chapters, tables))
    try:
        rows.append(check_outline(ui, shell))
    except (OSError, ValueError) as e:
        rows.append(("view.outline_matches_page", "blocking", "FAIL", f"기획 문서의 목차를 읽지 못했다: {e}"))
    rows.append(check_counts(shell, chapters, case_root))
    rows.append(check_owners(shell, tables))
    rows.append(check_links(ui, shell, chapters, tables))
    rows.append(check_search_body(ui, chapters, js=js))
    return rows, case_root, True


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
    ap = argparse.ArgumentParser(description="feature-planning 열람 뷰 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()
    print(f"=== check_feature_ui_view v{__version__} ===")

    cases = iter_cases(args.case_dir)
    if not cases:
        print(f"[SKIP] blocking (전체) — 검사 대상 없음(SKIP): {_rel(CASES_ROOT)} feature 0건. "
              f"이 실행은 아무것도 검증하지 않았다(무결성 근거 아님).")
        print("\n[요약] feature 0건 — 검사 대상 없음(SKIP)")
        return 0

    tally: list = []
    # 색인은 전체 케이스가 공유하므로 케이스 순회 전에 한 번 검사한다.
    idx = check_index_door(CASES_ROOT / "index.html")
    print(f"[{idx[2]}] {idx[1]:<8s} (전체)/{idx[0]} — {idx[3]}")
    tally.append((idx[1], idx[2]))
    words = check_reader_words(cases, CASES_ROOT / "index.html")
    print(f"[{words[2]}] {words[1]:<8s} (전체)/{words[0]} — {words[3]}")
    tally.append((words[1], words[2]))
    viewless = 0
    for target in cases:
        case_rows, case_root, has_view = check_case(target)
        label = planning_common.case_label(case_root) if case_root is not None else target.name
        if case_root is not None:
            case_rows.insert(0, planning_common.name_resolution_row(case_root))
        print(f"\n--- case: {label} ---")
        for check, tier, status, detail in case_rows:
            print(f"[{status}] {tier:<8s} {label}/{check} — {detail}")
            tally.append((tier, status))
        if not has_view:
            viewless += 1
            continue
        if vacuous(case_rows):
            detail = ("뷰가 있으나 내용 검사의 PASS·FAIL 판정이 없어 검증이 완료되지 않았다")
            print(f"[FAIL] blocking {label}/case.nothing_adjudicated — {detail}")
            tally.append(("blocking", "FAIL"))

    blocking_fail = sum(1 for t, s in tally if t == "blocking" and s == "FAIL")
    adv_fail = sum(1 for t, s in tally if t == "advisory" and s == "FAIL")
    print(f"\n[요약] feature {len(cases)}건(뷰 없음 {viewless}건) / 검사 {len(tally)}건 — "
          f"blocking FAIL {blocking_fail}건 · advisory FAIL {adv_fail}건")
    if blocking_fail:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {blocking_fail}건, exit 1")
    return 1 if blocking_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
