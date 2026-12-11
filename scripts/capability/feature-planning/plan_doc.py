#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning 산출물의 공통 구조 파서.

감사기와 게이트가 같은 헤딩·표·항목을 찾도록 공통 파싱 함수를 제공합니다.

여기에 있는 것은 두 가지뿐입니다.

1. **선언 접근자** — 축 지도(`layer_axis_map.yaml`)와 섹션 계약(`steps/step_5_synthesis.md`)이
   정본인 값들을 그대로 꺼내 옵니다. 표기 문자열을 이 파일에 상수로 두지 않습니다. 렌더러와
   검사가 같은 선언에서 표기를 읽습니다.
2. **구조 파싱** — 헤딩 트리 · 표 · 항목 bullet · 인라인 코드. 문서의 *뜻*은 판정하지
   않습니다. 의미에 대한 판정은 각 게이트가 수행합니다.

규약
- import 전용이며 정상 파싱에서는 출력하지 않습니다.
- 필수 선언 접근자는 선언 누락·형식 오류에 `SystemExit`로 중단할 수 있습니다. 선택 선언은
  접근자별로 빈 값이나 기본값을 돌려줍니다. 호출자는 이 차이를 보존하여 설정 오류를 보고합니다.

## Changelog
- 1.0.0: audit_feature_plan.py의 판정 줄·소절 파싱을 옮기고 역할 챕터, 절차 갈래,
  release 묶음, 주체 태그와 표 파싱을 추가했다.
- 1.1.0: 제약 항목 식별자와 값 범위 선언을 축 지도 형식에 따라 파싱한다.
- 1.2.0: 이름과 범위 선언 사이의 내용으로 연결 여부를 구분한다. 다른 필드의 ASN.1을
  해당 이름의 범위로 사용하지 않도록 하고, constant_definition_forms로 상수 정의를 구분한다.
- 1.3.0: grounding_ranges, 값 셀 형식과 근거 열 접근자를 추가했다. 산문 범위도 구분한다.
- 1.4.0: 원장에 인용 위치를 기록하도록 범위 선언의 끝 위치(end)를 반환한다.
- 1.5.0: reader_split 선언과 합성 입력 파일명 접근자를 추가했다.
- 1.6.0: 주어 대조를 위한 actor_cue_form, actor_subject_res, actor_attribution,
  verification_frame_res와 axis_specs를 추가했다. 테스트 틀이 없으면 (None, [])를 반환한다.
- 1.7.0: 제어 아티팩트 표를 공통 파서로 읽도록 artifact_tables, artifact_cells,
  artifact_name_re와 artifact_match_key를 추가했다. 연결과 정의는 각각 원문과 대조한다.
- 1.8.0: 어휘 검사 범위를 audience_body_files 선언에서 읽는다. 이전 실측에서
  00_feature_scope.md 38종과 02_evidence_ledger.md 57종이 어휘 판정 없이 통과했다.
  선언이 목록이 아니면 중단한다.
- 1.9.0: overview_table에 숫자 열의 이름과 회수 기록 경로를 함께 선언했다.
  이전에는 표시 상한을 근거 건수로 표시해 열한 레이어가 모두 같은 수로 나타났다.
- 1.10.0: scope_table에서 상태별 이유 칸 필수 조건을 읽는다.
- 1.11.0: declared_column_shapes와 is_declared_shape로 선언된 열 구성을 수집한다.
  열 목록을 수동 관리할 때 새 계약 표를 제외하던 문제를 처리했다.
- 1.12.0: parse_fold_notes, fold_restore_shape와 fold_is_reversible을 추가했다.
  1.11.0에서 그대로 두었던 상수 열 스물넷도 유일하게 복원할 수 있으면 접는다.
  독자에게는 값 설명과 축약 표를 제공하고 검사기는 원래 열 구성으로 복원해 읽는다.
- 1.13.0: quote_above로 표 위 접기 설명을 읽는다. 별도 파서가 접힌 판정 표 하나를
  산출물 누락으로 처리했던 이력이 있어 공통 함수를 사용한다.
"""
from __future__ import annotations

__version__ = "1.13.0"

import re
from functools import lru_cache
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common  # noqa: E402
from markdown_structure import fence_mask  # noqa: E402

SECTION_DOCTRINE_PATH = PROJECT_ROOT / "docs/capability/feature-planning/steps/step_5_synthesis.md"
GLOSSARY_PATH = PROJECT_ROOT / "docs/capability/feature-planning/steps/glossary.md"

SCOPE_NAME = "00_feature_scope.md"
PLAN_NAME = "01_feature_plan.md"
LEDGER_NAME = "02_evidence_ledger.md"
LOG_NAME = "retrieval_log.json"
SYNTHESIS_NAME = "synthesis.json"

# 합성이 채우지 않은 자리를 표시하는 마커의 *문법*. 특정 문구를 리터럴로 박으면 문구가 바뀌는
# 순간 검사가 오류 보고 없이 0건이 된다. 전각 괄호 쌍만 본다.
UNFILLED_RE = re.compile(r"〔[^〕\n]{0,80}〕")

HEAD_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
H3_RE = re.compile(r"^###\s+(.*\S)\s*$")
SUBHEAD_RE = re.compile(r"^#{4,6}\s+(.*\S)\s*$")

# 헤딩 안의 레이어 id — 백틱으로 감싼 첫 토막. 이름(사람 말)은 바뀌어도 id 는 SoT 키다.
AXIS_ID_RE = re.compile(r"`([A-Za-z0-9_.\-]+)`")

def axis_id_of_title(title: str) -> str | None:
    """제목의 백틱 토큰 중 선언된 축 id를 찾는다. 없으면 standard_concept가 긴 순서로 대조하고, 일치가 없으면 None을 반환한다."""
    ids = {str(a.get("id")) for a in (axis_map().get("axes") or []) if a.get("id")}
    for tok in AXIS_ID_RE.findall(title or ""):
        if tok in ids:
            return tok
    named = sorted(((str(a.get("standard_concept") or ""), str(a.get("id")))
                    for a in (axis_map().get("axes") or []) if a.get("id")),
                   key=lambda x: -len(x[0]))
    for name, aid in named:
        if name and name in (title or ""):
            return aid
    return None


# 챕터 제목 앞의 번호. 렌더러가 `## {i}. {title}` 로 내므로 번호는 구조가 아니라 표기다.
CHAPTER_NUM_RE = re.compile(r"^(\d+)\.\s*(.*\S)\s*$")

# 섹션 계약 SoT 의 항목 표기 `**(a) 라벨**`.
DOCTRINE_LABEL_RE = re.compile(r"\*\*\(([a-z])\)\s*([^*]+?)\*\*")

INLINE_CODE_RE = re.compile(r"`([^`\n]*)`")
CELL_SPLIT_RE = re.compile(r"(?<!\\)\|")


# ---------------------------------------------------------------------------
# 조사 — 앞말에 따라 갈리므로 f-string 안에 리터럴로 박지 않는다
# ---------------------------------------------------------------------------

# 앞말의 끝소리로 갈리는 짝. `으로/로` 만 받침 ㄹ 에서 뒷쪽을 쓴다.
_JOSA_PAIRS = {
    "이/가": ("이", "가"), "은/는": ("은", "는"), "을/를": ("을", "를"),
    "과/와": ("과", "와"), "으로/로": ("으로", "로"),
}


def josa(word: str, pair: str) -> str:
    """앞말의 마지막 한글 음절 받침에 따라 선언된 조사 짝을 고른다.

    선언에 없는 조사 짝이나 한글로 끝나지 않는 앞말은 ValueError로 보고한다."""
    if pair not in _JOSA_PAIRS:
        raise ValueError(f"조사 짝이 선언에 없다: {pair!r} (있는 짝: {', '.join(_JOSA_PAIRS)})")
    with_batchim, without = _JOSA_PAIRS[pair]
    last = (word or "")[-1:]
    if not ("\uac00" <= last <= "\ud7a3"):
        raise ValueError(f"한글로 끝나지 않아 조사를 고를 수 없다: {word!r} — "
                         "조사가 값에 직접 붙지 않는 문구를 사용하세요")
    jong = (ord(last) - 0xAC00) % 28
    if jong == 0:
        return without
    if jong == 8 and pair == "으로/로":   # 받침 ㄹ 은 `로` 를 쓴다
        return without
    return with_batchim


# ---------------------------------------------------------------------------
# 선언 접근자 — 값은 전부 SoT 에서 온다
# ---------------------------------------------------------------------------

def axis_map() -> dict:
    try:
        return planning_common.load_axis_map()
    except (OSError, ValueError, yaml.YAMLError):
        return {}


def _block(key: str) -> dict:
    d = axis_map().get(key)
    return d if isinstance(d, dict) else {}


def document_skeleton() -> dict:
    return _block("document_skeleton")


def navigation() -> dict:
    """렌더러와 검사기가 공유하는 목차 표의 열 이름과 표시 형식을 읽는다."""
    d = document_skeleton().get("navigation")
    return d if isinstance(d, dict) else {}


def chapters() -> list:
    """선언된 장을 order 값으로 정렬한다. order가 없는 장은 뒤에 배치한다."""
    ch = document_skeleton().get("chapters")
    if not isinstance(ch, list):
        return []
    got = [c for c in ch if isinstance(c, dict) and c.get("id")]
    return sorted(got, key=lambda c: (c.get("order") is None, c.get("order") or 0))


def appendices() -> list:
    ap = document_skeleton().get("appendices")
    return [a for a in ap if isinstance(a, dict) and a.get("id")] if isinstance(ap, list) else []


def owner_groups() -> dict:
    """담당 그룹 선언. 배정 경로(route)와 fallback 이 여기 있다."""
    return _block("owner_groups")


def owner_fallback() -> str:
    return str(owner_groups().get("fallback") or "")


def table_rendering() -> dict:
    return _block("table_rendering")


def constant_column() -> dict:
    """table_rendering.constant_column 규칙을 읽는다. 선언이나 note_form이 없으면 KeyError를 발생시킨다."""
    d = table_rendering().get("constant_column")
    if not isinstance(d, dict) or not d.get("note_form"):
        raise KeyError("table_rendering.constant_column 미선언")
    return d


def constant_column_contract_tables() -> set:
    """evidence_ledger.tables에서 fold가 표시한 가역 접기 대상 표를 읽는다. 대상 표 이름이나 적용 조건이 없으면 KeyError를 발생시킨다."""
    ct = constant_column().get("contract_tables") or {}
    applies = str(ct.get("applies") or "").strip()
    if not applies:
        raise KeyError("table_rendering.constant_column.contract_tables.applies 미선언")
    names = {str(n) for n, t in (evidence_ledger().get("tables") or {}).items()
             if isinstance(t, dict) and str(t.get("fold") or "").strip() == applies}
    if not names:
        raise KeyError(f"evidence_ledger.tables 에 fold: {applies} 로 표시된 표가 없다"
                       " — 계약 표 0건은 계약 표 없음과 구분되지 않는다")
    return names


def declared_column_shapes() -> frozenset:
    """선언 파일의 columns 목록을 재귀적으로 모아 열 구성 집합을 만든다.

    열 이름으로 표를 식별하는 검사에서 사용하는 복원 기준이다. 이전에는 계약 표 이름 세 벌만 나열해 판정 표 여섯 종을 제외한 이력이 있다."""
    # 설정을 다시 읽거나 수정한 뒤에도 현재 열 구성을 사용한다.
    out: set = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "columns" and isinstance(v, list) and \
                        all(isinstance(x, str) for x in v):
                    out.add(tuple(str(x).strip() for x in v))
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(axis_map())
    return frozenset(out)


def is_declared_shape(cols: list) -> bool:
    """입력 열 이름과 순서가 선언된 열 구성 중 하나와 일치하는지 확인한다."""
    return tuple(str(c).strip() for c in cols) in declared_column_shapes()


# --- 접은 열 되돌리기 -------------------------------------------------------
#
# 표 위 설명에 기록한 열과 값을 공통 파서에서 복원한다.
# 각 검사기는 복원된 열 구성을 사용해 같은 표를 식별한다.


def _fold_form_names() -> tuple:
    """접기 문구 종류를 구체적인 형식부터 반환한다. 판정 문구를 일반 문구보다 먼저 대조한다."""
    return ("verdict_form", "empty_form", "note_form")


def _fold_forms() -> tuple:
    """선언된 접기 문구를 정규식으로 만든다. 각 값은 다음 접기 문구의 시작이나 줄 끝까지만 대조한다."""
    cc = constant_column()
    return _compiled_fold_forms(tuple(str(cc[k]) for k in _fold_form_names() if cc.get(k)))


@lru_cache(maxsize=8)
def _compiled_fold_forms(forms: tuple) -> tuple:
    """문구 값별로 컴파일해 선언을 바꾼 뒤에도 새 형식을 읽는다."""
    heads = sorted({f.split("{", 1)[0] for f in forms}, key=len, reverse=True)
    tail = "|".join(re.escape(h) for h in heads)
    out = []
    for form in forms:
        parts, pos = [], 0
        for m in re.finditer(r"\{(\w+)\}", form):
            parts.append(re.escape(form[pos:m.start()]))
            parts.append(f"(?P<{m.group(1)}>.+?)")
            pos = m.end()
        parts.append(re.escape(form[pos:]))
        out.append(re.compile("".join(parts) + rf"(?=\s*(?:{tail}|$))"))
    return tuple(out), tuple(heads)


def parse_fold_notes(text: str) -> list:
    """접기 문구 한 줄 → [(열 이름, 값)]. 문구가 아니면 빈 목록."""
    rxs, heads = _fold_forms()
    if not rxs:
        return []
    head_re = re.compile("|".join(re.escape(h) for h in heads))
    at = [m.start() for m in head_re.finditer(text)]
    out = []
    for i, s in enumerate(at):
        # 한 줄에 이어진 문구를 분리해 각 값이 다음 문구까지 포함하지 않도록 한다.
        seg = text[s:(at[i + 1] if i + 1 < len(at) else len(text))].strip()
        for rx in rxs:
            mm = rx.match(seg)
            if not mm:
                continue
            g = mm.groupdict()
            out.append((str(g.get("column") or "").strip(),
                        str(g.get("value") or "").strip().replace("\\|", "|")))
            break
    return out


def fold_restore_shape(kept: list, folded: list):
    """접힌 열을 복원할 수 있는 선언된 열 구성이 정확히 하나면 반환한다. 후보가 없거나 여럿이면 None을 반환한다."""
    kept = [str(c).strip() for c in kept]
    fold = [str(c).strip() for c in folded]
    if not fold:
        return None
    hits = [s for s in declared_column_shapes()
            if len(s) == len(kept) + len(fold)
            and not (set(fold) - set(s))
            and [c for c in s if c not in fold] == kept]
    return hits[0] if len(hits) == 1 else None


def fold_is_reversible(cols: list, kept: list, folded: list) -> bool:
    """선언된 열 구성은 원래 구성으로만 복원되는지 확인한다. 선언 밖 구성은 선언된 구성으로 잘못 복원되지 않아야 한다."""
    got = fold_restore_shape(kept, folded)
    if is_declared_shape(cols):
        return got is not None and list(got) == [str(c).strip() for c in cols]
    return got is None


def verdict_column_names() -> set:
    """verdict_column을 선언한 판정 종류의 열 이름 집합."""
    return {str(k["verdict_column"]).strip()
            for k in judgment_kinds() if k.get("verdict_column")}


def judgment_kind_by_columns(cols: list):
    """이 열 구성을 가진 판정 종류. 없으면 None."""
    want = [str(c).strip() for c in cols]
    for k in judgment_kinds():
        if [str(c).strip() for c in (k.get("columns") or [])] == want:
            return k
    return None


def judgments() -> dict:
    """판정 선언. 판정의 종류·열·판정어·도출 규칙을 코드가 갖지 않는다."""
    return _block("judgments")


def judgment_kinds() -> list:
    ks = judgments().get("kinds")
    return [k for k in ks if isinstance(k, dict) and k.get("id")] if isinstance(ks, list) else []


def judgment_kind(kid: str) -> dict:
    for k in judgment_kinds():
        if str(k.get("id")) == str(kid):
            return k
    return {}


def judgment_columns(kid: str) -> list:
    cols = judgment_kind(kid).get("columns")
    return [str(c) for c in cols] if isinstance(cols, list) else []


def judgment_roles(kid: str) -> dict:
    """판정 종류별 evidence_roles 열 대응. null인 역할은 표 밖 constant_rule을 사용한다."""
    r = judgment_kind(kid).get("evidence_roles")
    if not isinstance(r, dict):
        return {}
    return {str(k): (str(v) if v else None) for k, v in r.items()}


def judgment_verdicts(kid: str) -> dict:
    """verdicts_from이 있으면 해당 판정 종류의 표기를 읽고, 없으면 자체 verdicts를 반환한다."""
    k = judgment_kind(kid)
    src = k.get("verdicts_from")
    if src:
        k = judgment_kind(str(src))
    v = k.get("verdicts")
    return {str(a): str(b) for a, b in v.items()} if isinstance(v, dict) else {}


def anchor_index() -> dict:
    """이름 색인 표의 열 구성과 본문 미수록 표기."""
    d = judgments().get("anchor_index")
    return d if isinstance(d, dict) else {}


def procedure_lanes() -> dict:
    return _block("procedure_lanes")


def overview_table() -> dict:
    """한눈에 보기 표의 열 구성과 숫자 칸의 출처. 렌더러와 검사가 같이 읽는다."""
    return _block("overview_table")


def scope_table() -> dict:
    """답할 수 있는 범위 표의 열 구성과, 상태 칸이 이유 칸을 부르는 조건."""
    return _block("scope_table")


def overview_count_paths() -> dict:
    """숫자 칸 이름 → 회수 기록에서 그 값을 꺼낼 경로. 경로가 없는 칸은 값이 None 이다."""
    cols = overview_table().get("count_columns")
    if not isinstance(cols, list):
        return {}
    return {str(c.get("column")): (str(c["log_path"]) if c.get("log_path") else None)
            for c in cols if isinstance(c, dict) and c.get("column")}


def log_path_value(entry: dict, path: str):
    """축 항목 아래의 점 경로를 따라 값을 읽는다. 중간 항목이나 값이 없으면 None을 반환한다."""
    cur = entry
    for key in str(path).split("."):
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def reader_split() -> dict:
    return _block("reader_split")


def procedure_order() -> dict:
    return _block("procedure_order")


def release_attribution() -> dict:
    return _block("release_attribution")


def constraint_bounds() -> dict:
    return _block("constraint_bounds")


def completion_criteria() -> dict:
    return _block("completion_criteria")


def normative_actor_rules() -> dict:
    return _block("normative_actor_rules")


def audience_vocabulary() -> dict:
    return _block("audience_vocabulary")


def audience_body_files() -> list:
    """어휘 검사 대상 파일 이름을 audience_vocabulary.applies_to에서 읽는다.

    유효한 파일 이름 목록이 없으면 종료한다. 검사기별 목록 차이를 방지하기 위해 대상 파일은
    이 선언에서 공통으로 읽는다."""
    v = audience_vocabulary().get("applies_to")
    names = [str(x).strip() for x in v if str(x).strip()] if isinstance(v, list) else []
    if not names:
        sys.exit("[plan_doc] audience_vocabulary.applies_to 가 파일 이름 목록이 아니다 — "
                 "어휘 계약이 어느 산출물에 걸리는지 선언에서 읽을 수 없으면 검사 범위가 없다")
    return names


def evidence_ledger() -> dict:
    return _block("evidence_ledger")


def body_citation() -> dict:
    """본문 chunkId 인용의 형식 선언. 필수 선언이 없으면 중단한다."""
    d = evidence_ledger().get("body_citation")
    if not isinstance(d, dict) or not d.get("columns") or not d.get("tail"):
        raise KeyError("evidence_ledger.body_citation 미선언 — 본문 인용 자리를 코드가 짓지 않는다")
    return d


def ledger_table(name: str) -> dict:
    """요청한 종류의 원장 표 계약. 필수 선언이 없으면 중단한다."""
    t = (evidence_ledger().get("tables") or {}).get(name)
    if not isinstance(t, dict) or not t.get("columns"):
        raise KeyError(f"evidence_ledger.tables 에 {name!r} 표 계약 없음")
    return t


def normative_tree() -> dict:
    """규범 조건 트리의 형식 선언. 필수 선언이 없으면 중단한다."""
    d = evidence_ledger().get("normative_tree")
    if not isinstance(d, dict) or not d.get("line_pattern"):
        raise KeyError("evidence_ledger.normative_tree 미선언 — 조건 트리 줄의 형식을 "
                       "코드가 짓지 않는다")
    return d


@lru_cache(maxsize=8)
def _tree_matcher(pattern: str, depth_group: int) -> tuple:
    """선언의 패턴·깊이 그룹별로 컴파일 결과를 재사용한다."""
    return re.compile(pattern), depth_group


def tree_depths(body: str) -> list:
    """본문 각 줄의 규범 조건 트리 깊이를 반환한다. 트리 줄이 아니면 None을 반환한다.

    렌더러와 검사기가 같은 줄을 트리로 인식하도록 normative_tree의 패턴과 깊이 그룹을 사용한다.
    """
    d = normative_tree()
    rx, g = _tree_matcher(str(d["line_pattern"]), int(d.get("depth_group") or 1))
    out = []
    for line in str(body or "").split("\n"):
        m = rx.match(line)
        out.append(int(m.group(g)) if m else None)
    return out


def ledger_placeholder() -> dict:
    """원장 placeholder의 상태 id별 표시 문자열을 부재 상태 어휘 선언으로 구성한다."""
    d = evidence_ledger().get("placeholder") or {}
    out = {str(k): str(v) for k, v in d.items() if isinstance(v, str) and k != "surface_from"}
    for st in (d.get("states") or []):
        sid = str(st.get("id") or "").strip()
        if sid:
            out[sid] = absence_phrase(str(st.get("axis") or ""), str(st.get("object") or ""))
    return out


def ledger_destination() -> dict:
    """위치 값을 찾을 필드와 우선순위 선언을 읽는다. 선언이 없으면 중단한다."""
    d = (evidence_ledger().get("destination") or {})
    if not isinstance(d, dict) or not d.get("ladder"):
        raise KeyError("evidence_ledger.destination.ladder 미선언")
    return d


def destination_of(payload: dict) -> tuple:
    """chunk payload에서 선언된 필드 우선순위에 따라 첫 위치 값을 반환한다.

    반환값은 (yields, value)이며, 문서 종류별 절 번호·IE 이름·개정 대상 절을 구분한다."""
    d = ledger_destination()
    head_ph = str(d.get("clause_placeholder_head") or "")
    sep = str(d.get("cr_scope_separator") or "·")
    spec = str(payload.get("specNumber") or payload.get("trNumber") or "").strip()
    for step in (d.get("ladder") or []):
        key, yields = str(step.get("key") or ""), str(step.get("yields") or "")
        val = payload
        for part in key.split("."):
            val = val.get(part) if isinstance(val, dict) else None
        if not val:
            continue
        if isinstance(val, (list, tuple)):
            vals = [str(x).strip() for x in val if str(x).strip()]
            if not vals:
                continue
            if yields == "cr_scope":
                return (yields, sep.join(_clause_head(v, spec, head_ph)[1] for v in vals))
            val = vals[0]
        val = str(val).strip()
        if yields == "cr_scope":
            parts = [x.strip() for x in re.split(r"[,;]", val) if x.strip()]
            return (yields, sep.join(_clause_head(v, spec, head_ph)[1] for v in parts) or val)
        kind, head = _clause_head(val, spec, head_ph)
        if not head:
            continue
        return (kind if yields == "clause" else yields, head)
    return ("", "")


def _clause_head(value: str, spec: str, head_ph: str) -> tuple:
    """절 필드에서 탭 뒤 제목과 spec 접두를 제외한 절 번호를 구한다. 절 번호가 자리표이면 뒤따르는 이름을 사용한다."""
    head, _, tail = str(value).partition("\t")
    head = head.strip()
    if head_ph and head == head_ph:
        return ("identifier", tail.strip() or head)
    if spec and head.startswith(spec + "-"):
        head = head[len(spec) + 1:]
    return ("clause", head)


def destination_surface(yields: str, value: str, absent_key: str = "absent") -> str:
    """목적지 종류와 값을 선언된 형식으로 표시한다. 값이 없으면 absent_key의 표기를 사용하며 해당 표기가 없으면 ValueError를 발생시킨다."""
    d = ledger_destination()
    if not str(value or "").strip():
        surf = str(d.get(absent_key) or "").strip()
        if not surf:
            raise ValueError(f"evidence_ledger.destination.{absent_key} 미선언 — 부재 표기를 "
                             "선언 없이 지어내면 그 자리의 사정이 표기에서 사라진다")
        return surf
    form = (d.get("yields") or {}).get(yields)
    return str(form).replace("{value}", str(value)) if form else str(value)


def normative_actors() -> dict:
    """주체 표기를 키로 선언을 반환한다. 같은 표기가 중복되면 뒤의 선언으로 덮어쓴다."""
    d = axis_map().get("normative_actors") or {}
    rows = d.get("actors") if isinstance(d, dict) else d
    out = {}
    for a in (rows or []):
        if isinstance(a, dict) and str(a.get("surface") or "").strip():
            out[str(a["surface"]).strip()] = a
    return out


def actor_cue_form() -> dict:
    """근거 본문의 주체 표현을 찾는 공통 정규식 설정인 normative_actors.cue_form을 읽는다."""
    d = _block("normative_actors").get("cue_form")
    return d if isinstance(d, dict) else {}


def actor_subject_res(actor: dict) -> list:
    """주체의 subject_name과 공용 cue_form을 조합해 주어 정규식 목록을 만든다. 유효한 조합이 없으면 빈 목록을 반환한다."""
    form = actor_cue_form()
    name = str((actor or {}).get("subject_name") or "").strip()
    pats = form.get("patterns") or []
    if not name or not pats:
        return []
    fields = {"subject": str((actor or {}).get("subject_pattern") or re.escape(name)),
              "modifier": str(form.get("modifier") or ""),
              "guard": str(form.get("guard") or "")}
    out = []
    for p in pats:
        rx = str((p or {}).get("regex") or "")
        if not rx:
            continue
        for k, v in fields.items():
            rx = rx.replace("{" + k + "}", v)   # str.format 은 {0,2} 를 자리 이름으로 읽는다
        try:
            out.append(re.compile(rx))
        except re.error:
            continue
    return out


def actor_open_subject_res() -> list:
    """cue_form에서 open_subject로 표시한 주어 형식의 정규식을 만든다. 주어 이름은 제한하지 않아 규범 주어가 없는 본문과 선언 밖 주체가 있는 본문을 구분할 수 있다."""
    form = actor_cue_form()
    fields = {"modifier": str(form.get("modifier") or ""),
              "guard": str(form.get("guard") or "")}
    out = []
    for p in (form.get("patterns") or []):
        if not (p or {}).get("open_subject"):
            continue
        rx = str((p or {}).get("regex") or "")
        if not rx:
            continue
        rx = rx.replace("{subject}", r"[A-Za-z][A-Za-z0-9/-]*")
        for k, v in fields.items():
            rx = rx.replace("{" + k + "}", v)
        try:
            out.append(re.compile(rx))
        except re.error:
            continue
    return out


def verification_frame_res() -> tuple:
    """선언된 테스트 목적 틀의 (side, 정규식 목록)을 반환한다. 선언이 없으면 (None, [])를 반환한다."""
    d = _block("normative_actors").get("verification_frame")
    if not isinstance(d, dict):
        return (None, [])
    out = []
    for p in (d.get("patterns") or []):
        rx = str((p or {}).get("regex") or "")
        if not rx:
            continue
        try:
            out.append(re.compile(rx))
        except re.error:
            continue
    side = str(d.get("side") or "").strip() or None
    return (side, out)


def axis_specs() -> dict:
    """축 지도에서 축 id별 대상 spec 번호를 읽는다."""
    out = {}
    for a in (axis_map().get("axes") or []):
        if isinstance(a, dict) and a.get("id"):
            out[str(a["id"])] = [str(s) for s in (a.get("specs") or [])]
    return out


def side_surface() -> dict:
    d = (document_skeleton().get("side_surface") or {})
    return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}


def _source_lines(path: Path) -> list:
    """선택 정본의 실제 부재만 허용하고 읽기·UTF-8 오류는 호출자에게 전달한다."""
    try:
        return path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        if path.is_symlink():
            raise
        return []


def doctrine_labels() -> list:
    """축 섹션이 유지해야 하는 항목 라벨 — Step 5 문서가 정본."""
    lines = _source_lines(SECTION_DOCTRINE_PATH)
    mask = fence_mask(lines)
    text = "\n".join("" if mask[i] else line for i, line in enumerate(lines))
    return [lab.strip() for _, lab in DOCTRINE_LABEL_RE.findall(text) if lab.strip()]


def item_label(block_key: str) -> str:
    """선언 블록의 item_label을 공백 제거 후 반환한다. 없으면 빈 문자열을 반환한다."""
    return str(_block(block_key).get("item_label") or "").strip()


def glossary_coined_terms() -> list:
    """용어집이 `[SPECTRA-coined]` 로 표시한 표제어 (한국어 표기, 줄 번호)."""
    out = []
    lines = _source_lines(GLOSSARY_PATH)
    mask = fence_mask(lines)
    for i, ln in enumerate(lines):
        if mask[i]:
            continue
        m = HEAD_RE.match(ln)
        if not m or "[SPECTRA-coined]" not in m.group(2):
            continue
        title = m.group(2)
        title = re.sub(r"`?\[SPECTRA-coined\]`?", "", title)
        title = re.sub(r"^[\d.]+\s*", "", title)          # 번호 제거
        title = re.sub(r"\([^)]*\)", "", title)            # 영문 병기 제거
        term = title.strip(" .·")
        if term:
            out.append((term, i + 1))
    return out


# ---------------------------------------------------------------------------
# 조어 대조 — 경계 규칙은 선언이 정본이고 구현은 이 한 자리에만 있다
# ---------------------------------------------------------------------------

_COINED_PUNCT = " \t\r\n.,·—–-:;()[]{}<>\"'`…!?~/|*«»\u201c\u201d\u2018\u2019、。"


def coined_match_rule() -> dict:
    """조어 대조 경계 규칙(`audience_vocabulary.match_rule`)."""
    return audience_vocabulary().get("match_rule") or {}


def _is_concat(s: str, atoms: tuple) -> bool:
    """s를 비어 있지 않은 atoms의 연결로 구성할 수 있는지 확인한다. 빈 s는 True를 반환한다."""
    atoms = tuple(a for a in atoms if a)
    if not s:
        return True
    reach = [False] * (len(s) + 1)
    reach[0] = True
    for i in range(len(s)):
        if not reach[i]:
            continue
        for a in atoms:
            if s.startswith(a, i):
                reach[i + len(a)] = True
    return reach[len(s)]


def coined_hit(text: str, term: str) -> bool:
    """조어와 그 앞뒤 접사 조합을 선언된 경계 규칙으로 대조한다.

    ASCII 용어는 단어 경계와 대소문자 무시로 대조한다."""
    term = str(term)
    if not term:
        return False
    mr = coined_match_rule()
    sufs = tuple(str(a) for a in (mr.get("allowed_suffixes") or []))
    pres = tuple(str(a) for a in (mr.get("allowed_prefixes") or []))
    try:
        min_len = int(mr.get("prefix_min_term_length") or 0)
    except (TypeError, ValueError):
        min_len = 0
    if term.isascii():
        return bool(re.search(rf"\b{re.escape(term)}\b", str(text), re.I))
    for raw in str(text).split():
        tok = raw.strip(_COINED_PUNCT)
        if term not in tok:
            continue
        head, tail = tok.split(term, 1)
        if head and (len(term) < min_len or not _is_concat(head, pres)):
            continue
        if not _is_concat(tail, sufs):
            continue
        return True
    return False


BODY_EXEMPT_REGIONS = (
    re.compile(r"`[^`]*`"),               # 인용한 표준 원문 · IE · 절 번호
    re.compile(r"^\s{4,}\S.*$", re.M),    # 들여쓴 코드 블록
)


def mask_exempt(text: str) -> str:
    """어휘 검사에서 제외하는 인라인 코드와 들여쓴 코드 줄을 같은 길이의 공백으로 바꾼다."""
    for rx in BODY_EXEMPT_REGIONS:
        text = rx.sub(lambda m: " " * len(m.group(0)), text)
    return text


def stem_of(word: str) -> str:
    """선언된 어미를 연결해 분리할 수 있는 가장 짧은 어간을 반환한다. 어미 목록 순서와 관계없이 검사하고를 검사로 분리한다."""
    atoms = tuple(str(a) for a in (coined_match_rule().get("allowed_suffixes") or []) if str(a))
    for k in range(1, len(word) + 1):
        if _is_concat(word[k:], atoms):
            return word[:k]
    return word


def body_stems(text: str) -> dict:
    """인용·코드 제외 규칙과 어미 분리 규칙을 적용해 본문의 {어간: 출현수}를 반환한다."""
    out: dict = {}
    for w in re.findall(r"[가-힣]+", mask_exempt(text)):
        st = stem_of(w)
        if st:
            out[st] = out.get(st, 0) + 1
    return out


# ---------------------------------------------------------------------------
# 근거 상태(verdict) — 머리말과 표기는 축 지도가 정본이다
# ---------------------------------------------------------------------------

def harvested_repair() -> dict:
    """추출한 식별자 값의 표시 형식을 정규화하는 harvested_value_repair 선언을 읽는다."""
    m = axis_map()
    blk = m.get("harvested_value_repair")
    if not isinstance(blk, dict) or not blk.get("seats"):
        raise KeyError("layer_axis_map.yaml 에 harvested_value_repair.seats 가 없다")
    return blk


def repair_seats() -> dict:
    """필드 이름(seat)을 해당 필드의 정규화 규칙 이름(repair)에 대응시킨다."""
    return {str(s["seat"]): str(s["repair"])
            for s in harvested_repair()["seats"] if s.get("seat") and s.get("repair")}


def repair_value(seat: str, value):
    """필드 값을 선언된 정규식으로 대조해 지정한 캡처 그룹을 반환한다. 규칙이 없거나 일치하지 않으면 입력 값을 반환한다."""
    name = repair_seats().get(str(seat))
    if not name or value is None:
        return value
    spec = (harvested_repair().get("repairs") or {}).get(name)
    if not isinstance(spec, dict) or not spec.get("matches"):
        return value
    m = re.fullmatch(str(spec["matches"]), str(value).strip())
    if not m:
        return value
    return m.group(int(spec.get("keep_group") or 1))


def absence_vocabulary() -> dict:
    """부재 상태의 어휘 선언을 읽는다. axes가 없으면 KeyError를 발생시킨다. 이전에는 같은 부재가 아홉 가지 표기로 표시된 이력이 있다."""
    d = _block("absence_vocabulary")
    if not d.get("axes"):
        raise KeyError("absence_vocabulary.axes 미선언 — 없음을 적는 표기를 코드가 짓지 않는다")
    return d


def screen_surfaces() -> dict:
    """화면의 어휘 검사 범위 선언을 읽는다. surfaces가 없으면 KeyError를 발생시킨다. 이전에는 마크다운 세 파일만 검사하고 화면은 제외한 이력이 있다."""
    d = (audience_vocabulary().get("screen_surfaces") or {})
    if not d.get("surfaces"):
        raise KeyError("audience_vocabulary.screen_surfaces.surfaces 미선언 — "
                       "화면이 계약 안에 서는 자리를 코드가 짓지 않는다")
    return d


def absence_surface(axis_id: str) -> str:
    """부재 상태 축 id에 대응하는 표시 문자열을 선언에서 읽는다."""
    s = absence_axes().get(axis_id, "")
    if not s:
        raise KeyError(f"absence_vocabulary.axes 에 {axis_id!r} 축 없음 — 표기를 지어 쓰지 않는다")
    return s


def absence_phrase(axis_id: str, obj: str = "") -> str:
    """선언된 composition.form으로 축과 대상 표기를 연결한다. 대상 생략 여부는 fold_absence_column에서 결정한다."""
    surf = absence_surface(axis_id)
    obj = str(obj).strip()
    if not obj:
        return surf
    form = str((absence_vocabulary().get("composition") or {}).get("form")
               or "{axis_surface} — {object}")
    return form.replace("{axis_surface}", surf).replace("{object}", obj)


def absence_column_echo(cell: str, column: str) -> str:
    """칸이 열 이름을 되풀이하는 선언된 표기이면 대상 부분을 생략한 축 표기를 반환한다. 해당하지 않으면 빈 문자열을 반환한다."""
    comp = absence_vocabulary().get("composition") or {}
    if not (comp.get("omit_object_in_column") or {}).get("when"):
        return ""
    col, v = str(column).strip(), str(cell).strip()
    if not col or not v:
        return ""
    form = str(comp.get("form") or "{axis_surface} — {object}")
    for surf in absence_axes().values():
        if not surf:
            continue
        px = form.replace("{axis_surface}", surf).replace("{object}", "")
        if v.startswith(px) and col in v[len(px):].strip():
            return surf
    return ""


def fold_absence_column(column: str, values) -> dict:
    """한 열의 생략 가능한 표기를 {원래 값: 표시할 값}으로 반환한다.

    입력 값과 선언된 자리표 전체에서 생략 후 값이 중복되지 않을 때만 적용한다. 중복이 있거나 생략할 값이 없으면 빈 dict를 반환한다."""
    uniq = sorted({str(v).strip() for v in values})
    domain = sorted(set(uniq) | {str(v).strip() for v in ledger_placeholder().values()})
    cand = {}
    for v in domain:
        surf = absence_column_echo(v, column)
        if surf:
            cand[v] = surf
    if not cand:
        return {}
    after = [cand.get(v, v) for v in domain]
    if len(set(after)) != len(domain):
        return {}
    return {v: cand[v] for v in uniq if v in cand}


def absence_axes() -> dict:
    """축 id → 독자 표기."""
    return {str(a.get("id")): str(a.get("surface") or "").strip()
            for a in absence_vocabulary().get("axes") or [] if a.get("id")}


def absence_retired() -> list:
    """이전 부재 표기 목록을 읽는다. 검사기는 표 칸 전체가 목록 중 하나와 일치하면 위반으로 처리한다."""
    d = absence_vocabulary().get("retired_surfaces") or {}
    return [str(x).strip() for x in (d.get("surfaces") or []) if str(x).strip()]


def absence_exempt() -> list:
    """부재 상태 표기 검사에서 제외하도록 선언된 문자열 목록을 읽는다."""
    return [str(e.get("surface") or "").strip()
            for e in absence_vocabulary().get("exempt") or [] if e.get("surface")]


def absence_key_block() -> dict:
    """부재 상태의 의미와 다음 조치를 설명하는 블록의 선언."""
    return absence_vocabulary().get("key_block") or {}


def absence_binding() -> dict:
    """부재 표기의 binding 선언을 정규화해 반환한다."""
    b = absence_vocabulary().get("binding")
    if isinstance(b, dict):
        return dict(b)
    return {str(r.get("id")): str(r.get("rule") or "")
            for r in (b or []) if isinstance(r, dict) and r.get("id")}


def absence_citation_required() -> set:
    """requires_citation을 선언한 부재 축을 반환한다."""
    rule = absence_vocabulary().get("axis_evidence_rule") or {}
    return {str(l.get("axis")) for l in (rule.get("licenses") or [])
            if l.get("requires_citation")}


def reader_word(term: str) -> str:
    """생성 코드 용어에 선언된 replacement 문자열을 반환한다. 없으면 빈 문자열을 반환한다. 이전에는 조인 표 머리글이 채택 근거 대신 채택 여부로 표시된 이력이 있다."""
    for it in (audience_vocabulary().get("coined_terms") or []):
        if isinstance(it, dict) and str(it.get("term")) == term:
            r = it.get("replacement")
            return str(r).strip() if isinstance(r, str) else ""
    return ""


def audience_column(key: str) -> str:
    """audience_vocabulary에서 요청한 열 머리글을 읽는다. 없으면 빈 문자열을 반환한다."""
    v = (audience_vocabulary() or {}).get(key)
    return str(v).strip() if isinstance(v, str) else ""


def verdict_label() -> str:
    """근거 상태 줄의 머리말을 선언에서 읽는다."""
    return reader_word("verdict")


def verdict_text(verdict_id: str) -> str:
    """선언된 판정값을 본문 표시 문자열에 대응시킨다."""
    d = audience_vocabulary().get("verdict_surface") or {}
    return str(d.get(str(verdict_id)) or "").strip()


def verdict_surfaces() -> dict:
    """본문 표시 문자열을 선언된 판정값에 대응시킨다."""
    d = audience_vocabulary().get("verdict_surface") or {}
    return {str(v).strip(): str(k) for k, v in d.items() if str(v).strip()}


def _surface_map(key: str) -> dict:
    """기계 토큰을 독자 표기에 대응시킨다. 빈 표기와 선언에 없는 토큰은 결과에서 제외한다."""
    d = audience_vocabulary().get(key) or {}
    return {str(k): str(v).strip() for k, v in d.items() if str(v).strip()} \
        if isinstance(d, dict) else {}


def machine_tokens() -> dict:
    """audience_vocabulary의 *_surface 선언에서 ASCII 밑줄 복합 토큰을 모아 {토큰: 계열}로 반환한다. 일반 영어 단어와의 오탐을 줄이기 위해 단일 단어는 이 목록에서 제외한다."""
    out = {}
    for key, val in (audience_vocabulary() or {}).items():
        if not (isinstance(key, str) and key.endswith("_surface") and isinstance(val, dict)):
            continue
        for tok in val:
            tok = str(tok).strip()
            if tok and tok.isascii() and "_" in tok:
                out.setdefault(tok, key)
    return out


def verdict_re():
    """선언된 근거 상태 머리말과 공백을 포함한 표기를 읽을 정규식. 머리말이 없으면 None을 반환한다."""
    lab = verdict_label()
    return re.compile(rf"^{re.escape(lab)}:\s*(.+?)\s*$") if lab else None


# ---------------------------------------------------------------------------
# 표기 → 정규식 — 선언한 서식에서 문법을 짓는다
# ---------------------------------------------------------------------------

def _surface_re(surface: str, fields: dict, tail: str = "") -> re.Pattern | None:
    """선언된 표기 문자열을 정규식으로 바꾼다. `{name}` 자리는 `fields[name]` 패턴이 된다.

    표기를 그대로 이스케이프한 뒤 자리표시자만 되돌리므로, 선언을 고치면 문법이 따라 바뀐다.
    검사 쪽에 별도 패턴을 두면 선언과 갈릴 수 있어 그 경로 자체를 만들지 않는다.
    """
    if not surface:
        return None
    pat = re.escape(surface)
    for name, sub in fields.items():
        pat = pat.replace(re.escape("{" + name + "}"), sub)
    pat = pat.replace(re.escape("…"), tail or ".*")
    return re.compile(r"^\s*" + pat.strip() + r"\s*$")


def actor_tag_re():
    """행위 항목의 주체 태그 문법 — `normative_actor_rules.tag_surface` 가 정본."""
    return _surface_re(str(normative_actor_rules().get("tag_surface") or ""),
                       {"surface": r"(?P<surface>[^\]\n]+?)"}, tail=r"(?P<text>.*)")


def lane_prefix() -> str:
    return str((procedure_lanes().get("render") or {}).get("section_prefix") or "")


def lane_trigger_label() -> str:
    return str((procedure_lanes().get("render") or {}).get("trigger_label") or "")


def lane_trigger_re():
    lab = lane_trigger_label()
    return re.compile(rf"^{re.escape(lab)}:\s*(.+?)\s*$") if lab else None


def release_label_res() -> list:
    """base·delta·untagged 제목의 (종류, 정규식)을 선언된 표시 문자열이 긴 순서로 반환한다."""
    surf = (release_attribution().get("label_surface") or {})
    out = []
    for kind, fields in (("base", {"release": r"(?P<release>\S+)"}),
                         ("delta", {"release": r"(?P<release>\S+)",
                                    "base": r"(?P<base>[^\s)]+)"}),
                         ("untagged", {})):
        rx = _surface_re(str(surf.get(kind) or ""), fields)
        if rx is not None:
            out.append((kind, rx))
    # delta 가 base 를 접두로 포함할 수 있으므로 긴 표기부터 본다.
    return sorted(out, key=lambda kv: -len(str(surf.get(kv[0]) or "")))


def parse_release_heading(title: str) -> dict | None:
    """release 묶음 제목을 읽는다. 묶음이 아니면 None."""
    for kind, rx in release_label_res():
        m = rx.match(str(title))
        if m:
            g = m.groupdict()
            return {"kind": kind, "release": g.get("release"), "base": g.get("base")}
    return None


def release_infix_res() -> list:
    """chunkId 의 release 접사 문법 — `release_attribution.chunk_infix` 가 정본.

    corpus 에 관례가 둘이다(절 chunk 의 `-Rel-19-`, ASN.1 chunk 의 `-r19-`). 한 꼴만 알면
    다른 꼴로 적힌 근거는 '접사 없음' 으로 읽히고, 접사 없음은 release 없음과 구분되지 않는다.
    """
    pats = release_attribution().get("chunk_infix")
    if isinstance(pats, str):
        pats = [pats]
    return [re.compile(str(p).strip()) for p in (pats or []) if str(p).strip()]


def inline_release_label_re():
    """산문·표 칸에 손으로 적힌 release 라벨 꼴 — 선언이 정본."""
    pat = str(release_attribution().get("inline_release_label") or "").strip()
    return re.compile(pat) if pat else None


def releases_cited(text: str) -> set:
    """본문 한 구역이 인용한 release 번호 집합. 접사 없는 chunkId 는 세지 않는다."""
    rxs = release_infix_res()
    if not rxs:
        return set()
    out = set()
    for code in INLINE_CODE_RE.findall(str(text)):
        for rx in rxs:
            for m in rx.finditer(code):
                out.add(m.group(1) if m.groups() else m.group(0))
    return out


def release_sort_key(rel) -> int:
    m = re.search(r"(\d+)", str(rel or ""))
    return int(m.group(1)) if m else 10 ** 6


# ---------------------------------------------------------------------------
# 구조 파싱
# ---------------------------------------------------------------------------

def strip_inline_code(s: str) -> str:
    """인라인 코드 span 을 지운다. chunkId·식별자는 어휘 검사의 예외 구역이다."""
    return INLINE_CODE_RE.sub(" ", str(s))


class Doc:
    """마크다운 산출물 하나. 헤딩 트리와 줄 목록만 들고 있고 판정은 하지 않는다."""

    def __init__(self, text: str, path: Path | None = None):
        self.path = path
        self.text = text
        self.lines = text.splitlines()
        self.code = fence_mask(self.lines)
        self.heads = self._heads()

    @classmethod
    def load(cls, path: Path):
        return cls(Path(path).read_text(encoding="utf-8"), Path(path))

    def _heads(self) -> list:
        hs = []
        for i, ln in enumerate(self.lines):
            if self.code[i]:
                continue
            m = HEAD_RE.match(ln)
            if m:
                hs.append({"level": len(m.group(1)), "title": m.group(2).strip(), "line": i})
        for n, h in enumerate(hs):
            end = len(self.lines)
            for j in range(n + 1, len(hs)):
                if hs[j]["level"] <= h["level"]:
                    end = hs[j]["line"]
                    break
            nxt = hs[n + 1]["line"] if n + 1 < len(hs) else len(self.lines)
            h["end"] = end
            h["body"] = self.lines[h["line"] + 1:end]      # 하위 헤딩까지 포함한 구역
            h["own"] = self.lines[h["line"] + 1:nxt]       # 자기 줄만 (하위 헤딩 제외)
        return hs

    def at(self, level: int) -> list:
        return [h for h in self.heads if h["level"] == level]

    def children(self, head: dict, level: int | None = None) -> list:
        return [h for h in self.heads
                if head["line"] < h["line"] < head["end"]
                and (level is None or h["level"] == level)
                and (level is not None or h["level"] == head["level"] + 1)]

    def descendants(self, head: dict) -> list:
        return [h for h in self.heads if head["line"] < h["line"] < head["end"]]

    def chapters(self) -> list:
        """`##` 헤딩. 번호는 표기라 분리해 돌려주고, 제목은 번호를 뗀 것으로 맞춘다."""
        out = []
        for h in self.at(2):
            m = CHAPTER_NUM_RE.match(h["title"])
            item = dict(h)
            item["number"] = int(m.group(1)) if m else None
            item["name"] = (m.group(2) if m else h["title"]).strip()
            out.append(item)
        return out


def quote_above(lines: list, start: int) -> str:
    """표 위의 가장 가까운 비어 있지 않은 줄이 인용문이면 >를 제거해 반환한다. 아니면 빈 문자열을 반환한다."""
    j = start - 1
    while j >= 0 and not lines[j].strip():
        j -= 1
    s = lines[j].strip() if j >= 0 else ""
    return s[1:].strip() if s.startswith(">") else ""


def _unfold(cols: list, rows: list, note: str) -> tuple:
    """표 위 접기 설명으로 열 구성을 유일하게 복원할 수 있으면 복원한다. 아니면 입력 표를 그대로 반환한다."""
    notes = parse_fold_notes(note)
    if not notes:
        return cols, rows
    shape = fold_restore_shape(cols, [c for c, _ in notes])
    if not shape:
        return cols, rows
    val = dict(notes)
    out = []
    for r in rows:
        it = iter(r)
        out.append([val[c] if c in val else next(it, "") for c in shape])
    return list(shape), out


def tables(lines: list, offset: int = 0) -> list:
    """헤더 다음 줄이 구분선인 마크다운 표를 추출한다. 코드 블록 안의 표는 제외한다.

    표 위 설명으로 열 구성을 유일하게 복원할 수 있으면 생략된 열과 값을 복원한다.
    복원 기준은 table_rendering.constant_column.binding.fold_only_if_reversible 선언을 따른다.
    """
    out, i = [], 0
    mask = fence_mask(lines)
    while i < len(lines):
        if mask[i]:
            i += 1
            continue
        cur = lines[i].lstrip()
        nxt = lines[i + 1].lstrip() if i + 1 < len(lines) else ""
        if cur.startswith("|") and nxt.startswith("|") and set(nxt) <= set("|-: "):
            cols = split_cells(lines[i])
            start = i
            i += 2
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(split_cells(lines[i]))
                i += 1
            cols, rows = _unfold(cols, rows, quote_above(lines, start))
            out.append({"columns": cols, "rows": rows, "line": offset + start})
            continue
        i += 1
    return out


def split_cells(line: str) -> list:
    """표 한 줄 → 칸 목록. 렌더러가 이스케이프한 파이프를 되돌린다."""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in CELL_SPLIT_RE.split(s)]


def row_map(table: dict, row: list) -> dict:
    """선언된 각 열 이름을 해당 칸 값에 대응시킨다. 누락된 칸은 빈 문자열로 채우고 추가 칸은 제외한다."""
    return {str(c): (row[i] if i < len(row) else "") for i, c in enumerate(table.get("columns") or [])}


def bullets(lines: list, offset: int = 0) -> list:
    """들여쓰기 없는 `- ` 항목. 하위 들여쓰기 줄은 앞 항목에 붙이지 않는다(판정 단위는 줄이다)."""
    out = []
    mask = fence_mask(lines)
    for i, ln in enumerate(lines):
        if mask[i]:
            continue
        if ln.startswith("- "):
            out.append({"line": offset + i, "text": ln})
    return out


def parse_actor_bullet(line: str) -> dict | None:
    """주체 태그와 항목 본문을 {surface, text}로 반환한다. 태그 형식이 없거나 일치하지 않으면 None을 반환한다."""
    rx = actor_tag_re()
    if rx is None:
        return None
    m = rx.match(str(line))
    if not m:
        return None
    g = m.groupdict()
    return {"surface": (g.get("surface") or "").strip(), "text": (g.get("text") or "").strip()}


def axis_sections(plan_text: str) -> list:
    """각 ### 블록의 첫 비어 있지 않은 줄이 근거 상태 줄이면 레이어 소절로 반환한다.

    surface는 본문 표기이며, verdict는 선언의 기계 값이다. 선언에 없는 표기는 verdict=None으로 보존한다."""
    vre = verdict_re()
    if vre is None:
        return []
    back = verdict_surfaces()
    lines = plan_text.splitlines()
    mask = fence_mask(lines)
    heads = [(i, m.group(1)) for i, ln in enumerate(lines) if not mask[i] and (m := H3_RE.match(ln))]
    out = []
    for n, (start, title) in enumerate(heads):
        end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        body = lines[start + 1:end]
        surface = None
        for ln in body:
            if not ln.strip():
                continue
            m = vre.match(ln)
            surface = m.group(1).strip() if m else None
            break
        if surface:
            out.append({"title": title, "surface": surface, "verdict": back.get(surface),
                        "axis_id": axis_id_of_title(title),
                        "line": start + 1, "body": body})
    return out


def section_labels(body: list) -> list:
    """섹션 안의 항목 라벨 — 하위 헤딩(`####` 이상) 또는 들여쓰기 없는 짧은 단독 줄.

    항목을 하위 헤딩으로 세우면 편집기 개요에서 축 안쪽까지 접히고, 나열을 표로 낼 때 앞뒤
    줄과 한 문단으로 병합되지 않는다. 두 표기를 모두 라벨로 읽는다 — 검사가 보는 것은
    표기가 아니라 '축마다 계약 항목이 다 있는가' 이므로 판정 의미는 그대로다.
    """
    vre = verdict_re()
    out = []
    for ln in body:
        if m := SUBHEAD_RE.match(ln):
            out.append(m.group(1).strip())
            continue
        if not ln or ln[:1].isspace() or ln.startswith(("#", "-", "|", ">", "`")):
            continue
        s = ln.strip()
        if not s or (vre is not None and vre.match(s)) or len(s) > 40:
            continue
        out.append(s)
    return out


def item_block(doc: Doc, section: dict, label: str) -> dict | None:
    """소절의 하위 헤딩 중 label과 제목이 일치하는 첫 블록을 반환한다. 없으면 None을 반환한다."""
    if not label:
        return None
    for h in doc.descendants(section):
        if h["level"] > section["level"] and h["title"].strip() == label.strip():
            return h
    return None


def lane_sections(doc: Doc) -> list:
    """절차 갈래 절. 제목 접두와 개시 조건 머리말은 선언에서 온다."""
    pre = lane_prefix()
    if not pre:
        return []
    bare = pre.rstrip(" —·-")
    trg = lane_trigger_re()
    out = []
    for h in doc.at(3):
        title = re.sub(r"^\d+(\.\d+)*\s*", "", h["title"]).strip()
        if not title.startswith(bare):
            continue
        name = title[len(pre):].strip() if title.startswith(pre) else title[len(bare):].strip()
        trigger, tline = None, None
        for i, ln in enumerate(h["own"]):
            if trg is not None and (m := trg.match(ln.strip())):
                trigger, tline = m.group(1).strip(), h["line"] + 1 + i
                break
        out.append({"head": h, "name": name, "trigger": trigger, "trigger_line": tline,
                    "line": h["line"] + 1})
    return out


# ---------------------------------------------------------------------------
# 제약값 — 항목의 식별자와 corpus의 값 범위 선언을 대조한다.
# 식별자 구분자와 범위 형식은 constraint_bounds 선언에서 읽는다.
# ---------------------------------------------------------------------------

def bounds_identifier_re():
    """identifier_form의 한 글자 구분자로 감싼 식별자를 추출하는 정규식을 반환한다. 구분자가 한 글자가 아니면 None을 반환한다."""
    delim = str(constraint_bounds().get("identifier_form") or "")
    if len(delim) != 1:
        return None
    d = re.escape(delim)
    return re.compile(d + r"([^" + d + r"\n]+)" + d)


def bounds_identifiers(item) -> list:
    """항목 문자열에서 선언된 구분자로 감싼 식별자를 중복 없이 추출한다."""
    rx = bounds_identifier_re()
    if rx is None:
        return []
    out, seen = [], set()
    for s in rx.findall(str(item)):
        t = s.strip()
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def range_declaration() -> dict:
    return constraint_bounds().get("range_declaration") or {}


def range_declaration_res() -> dict:
    """선언된 범위 형식별 정규식을 대소문자 구분 없이 컴파일한다. 잘못된 정규식은 제외한다."""
    out = {}
    for k, p in (range_declaration().get("patterns") or {}).items():
        try:
            out[str(k)] = re.compile(str(p), re.I)
        except re.error:
            continue
    return out


def range_window() -> int:
    try:
        return int(range_declaration().get("window") or 0)
    except (TypeError, ValueError):
        return 0


def is_symbolic_bound(token) -> bool:
    """범위 끝이 값이 아니라 다시 찾아야 할 상수 이름인가."""
    pat = str(range_declaration().get("symbolic_bound") or "")
    if not pat:
        return False
    try:
        return bool(re.match(pat, str(token).strip()))
    except re.error:
        return False


def attachment_gap_re():
    """식별자와 범위 선언 사이에 허용하는 문자열의 정규식을 반환한다. 선언이 없거나 잘못됐으면 None을 반환한다."""
    pat = str(range_declaration().get("attachment_gap") or "")
    if not pat:
        return None
    try:
        return re.compile(pat)
    except re.error:
        return None


def identifier_occurrences(identifier: str, text: str):
    """식별자 전체가 일치하는 위치만 낸다. 다른 필드 이름의 일부는 근거가 아니다."""
    return re.finditer(rf"(?<![\w-]){re.escape(identifier)}(?![\w-])", text)


def range_declarations_for(identifier: str, text: str) -> list:
    """identifier 뒤 window 안의 값 범위 선언을 위치 정보와 함께 반환한다.

    각 항목은 form, raw, ends, symbolic, at, distance, end, gap, attached를 포함한다. at은 식별자 시작 위치이며 distance와 end는 식별자 끝을 기준으로 한 선언 위치다. raw는 선언 안쪽 문자열, ends는 ..로 나눈 범위 끝, symbolic은 상수 이름인 끝 값이다. gap을 attachment_gap 규칙과 대조해 attached를 정하며, 가까운 다른 식별자의 선언도 선택하지 않고 후보로 반환한다."""
    ident = str(identifier or "").strip()
    body = str(text or "")
    win, res = range_window(), range_declaration_res()
    gap_re = attachment_gap_re()
    if not ident or not body or win <= 0 or not res:
        return []
    out = []
    for m in identifier_occurrences(ident, body):
        seg = body[m.end(): m.end() + win]
        for form, rx in res.items():
            for mm in rx.finditer(seg):
                raw = (mm.group(1) or "").strip()
                if not raw:
                    continue
                ends = [e.strip() for e in raw.split("..")] if ".." in raw else [raw]
                gap = seg[:mm.start()]
                out.append({"form": form, "raw": raw, "ends": ends,
                            "symbolic": [e for e in ends if is_symbolic_bound(e)],
                            "at": m.start(), "distance": mm.start(), "end": mm.end(),
                            "gap": gap,
                            "attached": bool(gap_re.match(gap)) if gap_re else True})
    out.sort(key=lambda d: (d["at"], d["distance"]))
    return out


def attached_range(identifier: str, text: str) -> dict | None:
    """식별자와 범위 선언 사이의 gap 규칙을 만족하는 후보 중 거리가 가장 짧은 것을 반환한다. 없으면 None을 반환한다."""
    ds = [d for d in range_declarations_for(identifier, text) if d["attached"]]
    if not ds:
        return None
    return min(ds, key=lambda d: d["distance"])


def prose_range_re():
    """산문의 값 범위 표기를 찾는 정규식을 반환한다. 선언이 없거나 잘못됐으면 None을 반환한다."""
    pat = str(range_declaration().get("prose_range_pattern") or "")
    if not pat:
        return None
    try:
        return re.compile(pat)
    except re.error:
        return None


def grounding_ranges(identifier: str, text: str) -> dict:
    """identifier의 범위 후보를 {attached, prose}로 구분해 반환한다. attached는 이름과 선언 사이 gap 규칙을 만족하는 범위이며, prose는 검색 창 안의 prose_range_pattern 대조 결과다."""
    ident = str(identifier or "").strip()
    body = str(text or "")
    win = range_window()
    out = {"attached": [], "prose": []}
    if not ident or not body or win <= 0:
        return out
    d = attached_range(ident, body)
    if d:
        out["attached"].append(d)
    rx = prose_range_re()
    if rx:
        for m in identifier_occurrences(ident, body):
            seg = body[m.end(): m.end() + win]
            for mm in rx.finditer(seg):
                raw = (mm.group(1) or "").strip()
                if raw and raw not in out["prose"]:
                    out["prose"].append(raw)
    return out


def grounding_value_form_re():
    """근거의 값과 대조할 숫자 셀 형식의 정규식을 반환한다. cell_domain_forms.numeric과 구분해 식별자의 release 접미사나 열거값 속 숫자를 값으로 대조하지 않도록 한다."""
    tbl = (constraint_bounds().get("table") or {})
    pat = str(tbl.get("grounding_value_form") or "")
    if not pat:
        return None
    try:
        return re.compile(pat)
    except re.error:
        return None


def bounds_evidence_column() -> str:
    """제약 표에서 근거를 싣는 열 이름. 열 위치 대신 선언된 열 이름을 사용한다."""
    tbl = (constraint_bounds().get("table") or {})
    return str(tbl.get("evidence_column") or "")


def bounds_item_column() -> str:
    """제약 표의 항목 이름 열을 선언에서 읽는다."""
    tbl = (constraint_bounds().get("table") or {})
    return str(tbl.get("item_column") or "")


def step_column(role: str) -> str:
    """절차 단계 표에서 지정한 역할의 열 이름을 읽는다. 선언이 없으면 빈 문자열을 반환한다."""
    tbl = (procedure_order().get("step_table") or {})
    return str(tbl.get(f"{role}_column") or "")


def actors_peer_separator() -> str:
    """'주체 → 상대' 칸의 구분자. 렌더러와 검사가 같은 선언을 본다."""
    tbl = (procedure_order().get("step_table") or {})
    return str(tbl.get("actors_peer_separator") or "")


def means_alternation_separator() -> str:
    """규격이 대안으로 적은 수단들을 잇는 표기. 렌더러와 검사가 같은 선언을 본다."""
    tbl = (procedure_order().get("step_table") or {})
    return str(tbl.get("means_alternation_separator") or "")


def means_absent_surface() -> str:
    """procedure_order.step_table의 means_absent_surface를 반환한다. 선언이 없으면 빈 문자열이다."""
    tbl = (procedure_order().get("step_table") or {})
    return str(tbl.get("means_absent_surface") or "").strip()


def exchange_means_surfaces() -> dict:
    """교환 수단 id를 독자 표기에 대응시킨다. 빈 표기는 제외한다."""
    m = audience_vocabulary().get("exchange_means_surface") or {}
    return {str(k): str(v) for k, v in m.items() if str(v).strip()}


def completion_column(role: str) -> str:
    """completion_criteria.table의 {role}_column 값을 문자열로 반환한다.

    역할에 해당하는 선언이 없거나 값이 비면 빈 문자열을 반환한다. 열 번호로 추정하지 않는다."""
    tbl = (completion_criteria().get("table") or {})
    return str(tbl.get(f"{role}_column") or "")


def completion_anchor_absent() -> str:
    """연결할 절차·단계가 없음을 명시하는 표시 문자열을 읽는다."""
    tbl = (completion_criteria().get("table") or {})
    return str(tbl.get("anchor_absent_surface") or "")


def constant_definition_forms() -> list:
    """상수의 값 정의로 취급할 범위 형식 목록을 선언에서 읽는다."""
    v = range_declaration().get("constant_definition_forms") or []
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else []


def symbol_reference_forms() -> list:
    """범위 끝의 상수 참조를 허용하는 형식 목록을 읽는다. 열거값 이름과 상수 참조를 구분하는 데 사용한다."""
    v = range_declaration().get("symbol_reference_forms") or []
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else []


def axis_heads(doc) -> list:
    """근거 상태 줄로 인식된 레벨 3 헤딩에 surface, verdict, axis_id를 추가한다."""
    meta = {s["line"]: s for s in axis_sections(doc.text)}
    out = []
    for h in doc.at(3):
        m = meta.get(h["line"] + 1)
        if not m:
            continue
        item = dict(h)
        item.update({"surface": m["surface"], "verdict": m["verdict"],
                     "axis_id": m["axis_id"]})
        out.append(item)
    return out


def item_blocks(doc, heads: list, block_key: str) -> list:
    """(소절, 항목 블록) 목록. 항목 라벨은 선언에서 온다."""
    label = item_label(block_key)
    if not label:
        return []
    out = []
    for s in heads:
        blk = item_block(doc, s, label)
        if blk is not None:
            out.append((s, blk))
    return out


def block_tables(doc, blk: dict, cols: list) -> list:
    """블록 안에서 선언된 열로 **끝나는** 표. 앞에 붙는 열(모음 표의 레이어 칸)은 허용한다."""
    out = []
    n = len(cols)
    for t in tables(blk["body"], blk["line"] + 1):
        got = [str(c) for c in t["columns"]]
        if len(got) >= n and got[len(got) - n:] == [str(c) for c in cols]:
            out.append(t)
    return out


def cell(t: dict, row: list, col: str) -> str:
    return str(row_map(t, row).get(col, "")).strip()


def bounds_table_cfg() -> tuple:
    """제약 표의 열 · 값 칸 · 값 어휘. 세 게이트가 같은 선언을 본다."""
    tbl = constraint_bounds().get("table") or {}
    cols = [str(c) for c in (tbl.get("columns") or [])]
    bcols = [str(c) for c in (tbl.get("bound_columns") or [])]
    dom = {str(k): str(v).strip() for k, v in (tbl.get("cell_domain") or {}).items()}
    return cols, bcols, dom


def bounds_claims(doc, heads: list, states: list) -> list:
    """지정한 상태를 값 칸에 포함하는 제약 행을 {line, axis_id, item, cells}로 반환한다. 발행 전 검사와 corpus 대조가 같은 행 추출 함수를 사용한다."""
    cols, bcols, _ = bounds_table_cfg()
    item_col = bounds_item_column()
    if not cols or not bcols or not states or not item_col:
        return []
    want = {str(x) for x in states}
    out = []
    for s, blk in item_blocks(doc, heads, "constraint_bounds"):
        for t in block_tables(doc, blk, cols):
            for r in t["rows"]:
                cells = {c: cell(t, r, c) for c in bcols}
                if any(v in want for v in cells.values()):
                    out.append({"line": t["line"] + 1,
                                "axis_id": s.get("axis_id") or s["title"],
                                "item": cell(t, r, item_col), "cells": cells})
    return out


def cell_domain_form_res() -> dict:
    """제약 표의 값 분류별 정규식을 컴파일한다. 점으로 구분한 필드 경로는 constraint_bounds에서 참조하며, 없거나 잘못된 패턴은 제외한다."""
    cb = constraint_bounds()
    forms = (cb.get("table") or {}).get("cell_domain_forms") or {}
    out = {}
    for key, val in forms.items():
        pat = str(val or "")
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+", pat):
            node = cb
            for part in pat.split("."):
                node = node.get(part) if isinstance(node, dict) else None
                if node is None:
                    break
            pat = str(node or "")
        if not pat:
            continue
        try:
            out[str(key)] = re.compile(pat)
        except re.error:
            continue
    return out


# ---------------------------------------------------------------------------
# 제어 아티팩트 표 — 선언 하나를 세 게이트가 같이 본다
# ---------------------------------------------------------------------------

def control_artifact_map() -> dict:
    return _block("control_artifact_map")


def artifact_kinds() -> dict:
    """아티팩트 종류 id별로 열 이름·정의 필드·표시 형식 선언을 반환한다."""
    return {str(k.get("id")): k for k in (control_artifact_map().get("artifact_kinds") or [])
            if k.get("id") and k.get("column")}


def artifact_suffix_re() -> re.Pattern:
    pat = ((control_artifact_map().get("release_suffix_key") or {}).get("pattern"))
    if not pat:
        raise ValueError("축 지도 control_artifact_map.release_suffix_key.pattern 미선언")
    return re.compile(pat)


def artifact_registry(step5b: dict) -> dict:
    """정의 등록부: {종류: {대조 키: (표기, [chunkId], 경로)}}.

    접미사를 제외한 키로 후보를 합친다. primary_over_fallback 선언에 따라 resolution 경로를 우선하고, 같은 우선순위에서는 더 긴 표기를 유지한다."""
    suf = artifact_suffix_re()
    prefer = bool((control_artifact_map().get("kind_precedence") or {}).get("primary_over_fallback"))
    reg: dict = {}
    for r in (step5b.get("identifiers") or []):
        name = str(r.get("display") or r.get("name") or "").strip()
        if not name:
            continue
        key = suf.sub("", name)
        for kind, hits in (r.get("sites") or {}).items():
            ids = [h["chunkId"] for h in hits if h.get("chunkId")]
            if not ids:
                continue
            path = (r.get("via") or {}).get(kind) or ""
            cur = reg.setdefault(kind, {}).get(key)
            if cur and prefer and cur[2] == "resolution" and path != "resolution":
                continue
            if cur and not (prefer and path == "resolution" and cur[2] != "resolution"):
                # 같은 우선순위에서는 더 긴 표기를 남긴다.
                if len(cur[0]) >= len(name):
                    continue
            reg[kind][key] = (name, ids, path)
    return reg


def artifact_spans(names: list, kind: str, s: str) -> dict:
    """이름별 대조 위치를 반환한다. longest_name_wins이면 더 긴 이름의 위치 안에 포함된 짧은 이름의 위치를 제외한다."""
    raw = {}
    for key in names:
        got = [(m.start(), m.end()) for m in artifact_name_re(key, kind).finditer(s)]
        if got:
            raw[key] = got
    if (control_artifact_map()["linkage"].get("name_match") or {}).get("overlap") != "longest_name_wins":
        return raw
    out = {}
    for key, spans in raw.items():
        kept = [sp for sp in spans
                if not any(o != key and any(a <= sp[0] and sp[1] <= b and (b - a) > (sp[1] - sp[0])
                                            for a, b in raw[o])
                           for o in raw)]
        if kept:
            out[key] = kept
    return out


def artifact_nonuse_spans(step: dict) -> dict:
    """Validate explicit background/non-use mentions; return only their name spans.

    The original step and evidence stay intact. A unique verbatim anchor identifies
    an occurrence, so a different occurrence of the same name can still be used.
    """
    if "artifact_mentions" not in step:
        return {}
    mentions, text = step["artifact_mentions"], step.get("text")
    if not isinstance(mentions, list) or not isinstance(text, str):
        raise ValueError("artifact_mentions requires a list and a string step text")
    result, anchors = {}, []
    for mention in mentions:
        if (not isinstance(mention, dict)
                or set(mention) != {"kind", "name", "role", "verbatim"}
                or any(not isinstance(v, str) or not v.strip() for v in mention.values())):
            raise ValueError("artifact mention requires kind, name, role, verbatim strings")
        kind, name, role, quote = (mention[k] for k in ("kind", "name", "role", "verbatim"))
        if kind not in artifact_kinds() or role not in {"background", "not_used"}:
            raise ValueError("unknown artifact mention kind or role")
        starts = [m.start() for m in re.finditer(r"(?=" + re.escape(quote) + r")", text)]
        if len(starts) != 1:
            raise ValueError("artifact mention verbatim must occur exactly once in step text")
        start, end = starts[0], starts[0] + len(quote)
        if any(start < b and a < end for a, b in anchors):
            raise ValueError("duplicate or overlapping artifact mention anchors")
        rx = artifact_name_re(name, kind)
        matches = list(rx.finditer(quote)) if rx else []
        if len(matches) != 1:
            raise ValueError("artifact mention verbatim must contain its exact name once")
        anchors.append((start, end))
        match = matches[0]
        result.setdefault(kind, []).append((start + match.start(), start + match.end()))
    return result


def artifact_unmapped_states() -> list:
    """id, axis, object_form을 모두 가진 미대응 상태 선언을 반환한다."""
    ua = control_artifact_map().get("unmapped_axes") or {}
    return [s for s in (ua.get("states") or [])
            if s.get("id") and s.get("axis") and s.get("object_form")]


def artifact_unmapped_evidence_objects() -> dict:
    """미대응 상태별 근거 칸 문구를 반환한다. 빈 문구는 제외한다."""
    ua = control_artifact_map().get("unmapped_axes") or {}
    return {str(k): str(v).strip()
            for k, v in ((ua.get("evidence_column") or {}).get("objects") or {}).items()
            if str(v).strip()}


def artifact_unmapped_state(state_id: str, column: str = "", names: str = "") -> str:
    """상태 선언의 object_form에 column과 names를 치환한 뒤 absence_phrase로 표시한다. 상태가 없거나 필수 열 이름이 누락되면 예외를 발생시킨다."""
    st = next((x for x in artifact_unmapped_states() if str(x.get("id")) == state_id), None)
    if st is None:
        raise KeyError(f"control_artifact_map.unmapped_axes.states 에 {state_id!r} 없음 — "
                       "빈 칸의 축을 코드가 고르지 않는다")
    form = str(st["object_form"])
    if "{column}" in form and not str(column).strip():
        raise ValueError(
            f"unmapped_axes.states {state_id!r} 의 대상 꼴은 열 이름을 치환해 세우는데 "
            "열 이름이 필요하지만 전달되지 않았다")
    obj = form.replace("{column}", str(column)).replace("{names}", str(names))
    return absence_phrase(str(st["axis"]), obj)


UNMAPPED_NAMES_SLOT = "{names}"


def artifact_unmapped_patterns() -> list:
    """미대응 표기를 읽는 (상태 id, 열, 정규식, 이름 포함 여부) 목록을 만든다. 표기 생성과 열 생략에 사용하는 공통 규칙을 재사용한다."""
    cols = sorted({str(k.get("column")) for k in artifact_kinds().values() if k.get("column")})
    ev = artifact_unmapped_evidence_objects()
    ev_col = str((control_artifact_map().get("table") or {}).get("evidence_column") or "")

    per_col = {}
    for col in cols:
        per_col.setdefault(col, [])
        for st in artifact_unmapped_states():
            sid = str(st["id"])
            per_col[col].append((sid,
                                 artifact_unmapped_state(sid, column=col,
                                                         names=UNMAPPED_NAMES_SLOT),
                                 UNMAPPED_NAMES_SLOT in str(st["object_form"])))
    if ev_col:
        per_col.setdefault(ev_col, [])
        for st in artifact_unmapped_states():
            sid = str(st["id"])
            if sid in ev:
                per_col[ev_col].append((sid, absence_phrase(str(st["axis"]), ev[sid]), False))

    out = []
    for col, items in per_col.items():
        # 렌더러와 같은 함수로 열 생략 여부를 판단하고 생략된 표기도 함께 인식한다.
        fold = fold_absence_column(col, [lit for _s, lit, _n in items])
        for sid, lit, has_names in items:
            rx = re.escape(lit).replace(re.escape(UNMAPPED_NAMES_SLOT), r"(?P<names>.+?)")
            out.append((sid, col, re.compile(r"\A" + rx + r"\Z"), has_names))
            if lit in fold:
                out.append((sid, col,
                            re.compile(r"\A" + re.escape(fold[lit]) + r"\Z"), False))
    return out


def artifact_unmapped_read(column: str, cell: str) -> tuple:
    """열의 미대응 표기를 읽어 (상태 id, 이름 목록)을 반환한다. 일치하지 않으면 ("", [])를 반환한다."""
    text = str(cell or "").strip()
    for sid, col, rx, has_names in artifact_unmapped_patterns():
        if col != str(column):
            continue
        m = rx.match(text)
        if not m:
            continue
        names = ([t.strip() for t in INLINE_CODE_RE.findall(m.group("names")) if t.strip()]
                 if has_names else [])
        return sid, names
    return "", []


def artifact_cell_parts(cell: str) -> list:
    """같은 칸의 확인 이름과 미확인 상태를 각각의 표시 줄로 구분한다."""
    return [part.strip() for part in re.split(r"<br\s*/?>", str(cell or ""), flags=re.I)
            if part.strip()]


def artifact_grounded_names(column: str, cell: str) -> list:
    """미확인 상태에 적힌 이름은 근거 확인 이름 목록에서 제외한다."""
    return [name.strip() for part in artifact_cell_parts(cell)
            if not artifact_unmapped_read(column, part)[0]
            for name in INLINE_CODE_RE.findall(part) if name.strip()]


def _artifact_suffix_re():
    pat = str((control_artifact_map().get("release_suffix_key") or {}).get("pattern") or "")
    if not pat:
        return None
    try:
        return re.compile(pat)
    except re.error:
        return None


def artifact_match_key(name: str) -> str:
    """대조 키 — release 접미사를 뗀 꼴. 표기에서 지우는 것이 아니라 대조할 때만 뗀다."""
    rx = _artifact_suffix_re()
    m = rx.search(str(name or "")) if rx is not None else None
    return str(name or "")[:m.start()] if m else str(name or "")


def artifact_name_re(name: str, kind_id: str):
    """선언된 식별자 경계, release 접미사 허용 여부, 종류별 대소문자 규칙으로 이름 정규식을 만든다. 이름이나 경계 선언이 없거나 정규식이 잘못됐으면 None을 반환한다."""
    nm = ((control_artifact_map().get("linkage") or {}).get("name_match") or {})
    chars = str(nm.get("identifier_chars") or "")
    if not chars or not str(name or ""):
        return None
    tail = ""
    if nm.get("release_suffix_tolerant"):
        rx = _artifact_suffix_re()
        if rx is not None:
            tail = "(?:" + rx.pattern.rstrip("$") + ")?"
    fold = str((nm.get("case_by_kind") or {}).get(str(kind_id)) or "") == "insensitive"
    try:
        return re.compile(f"(?<![{chars}]){re.escape(str(name))}{tail}(?![{chars}])",
                          re.IGNORECASE if fold else 0)
    except re.error:
        return None


def artifact_tables(doc) -> list:
    """각 절차 갈래의 아티팩트 표와 같은 번호로 연결할 단계 표 행을 함께 반환한다. 필수 열 선언이 없으면 빈 목록을 반환한다."""
    cam = control_artifact_map()
    tb = cam.get("table") or {}
    num_c, step_c = str(tb.get("number_column") or ""), str(tb.get("step_column") or "")
    ev_c = str(tb.get("evidence_column") or "")
    st = procedure_order().get("step_table") or {}
    st_cols = [str(c) for c in (st.get("columns") or [])]
    st_num = str(st.get("number_column") or "")
    if not (num_c and step_c and ev_c and st_cols and st_num):
        return []
    out = []
    for lane in lane_sections(doc):
        body, off = lane["head"]["body"], lane["head"]["line"] + 1
        art, steps = None, {}
        for t in tables(body, off):
            cols = [str(c) for c in t["columns"]]
            if cols == st_cols:
                for r in t["rows"]:
                    m = row_map(t, r)
                    steps[str(m.get(st_num, "")).strip()] = m
            elif len(cols) >= 3 and cols[0] == num_c and cols[1] == step_c and cols[-1] == ev_c:
                art = t
        if art is not None:
            out.append({"lane": lane, "table": art, "steps": steps})
    return out


def artifact_cells(entry: dict) -> list:
    """아티팩트 표에 인라인 코드로 표시한 이름을 행 번호·종류·정의 chunkId·같은 번호의 단계 표 행과 함께 반환한다. 미대응 상태 표기는 제외한다."""
    cam = control_artifact_map()
    tb = cam.get("table") or {}
    num_c, ev_c = str(tb.get("number_column") or ""), str(tb.get("evidence_column") or "")
    by_col = {str(k.get("column")): kid for kid, k in artifact_kinds().items()}
    st_ev = step_column("evidence")
    out = []
    for r in entry["table"]["rows"]:
        m = row_map(entry["table"], r)
        num = str(m.get(num_c, "")).strip()
        sites = [t.strip() for t in INLINE_CODE_RE.findall(str(m.get(ev_c, ""))) if t.strip()]
        step = entry["steps"].get(num)
        step_ids = ([t.strip() for t in INLINE_CODE_RE.findall(str(step.get(st_ev, "")))
                     if t.strip()] if step else [])
        for col, kid in by_col.items():
            cellv = str(m.get(col, "")).strip()
            for nm in artifact_grounded_names(col, cellv):
                out.append({"number": num, "kind": kid, "column": col, "name": nm,
                            "sites": sites, "step_ids": step_ids, "has_step": step is not None,
                            "line": entry["table"]["line"]})
    return out


def artifact_coverage_re():
    """선언된 coverage_form과 coverage_label로 대응 건수 줄의 정규식을 만든다. 선언이 없거나 정규식이 잘못됐으면 None을 반환한다."""
    rd = (control_artifact_map().get("render") or {})
    form, label = str(rd.get("coverage_form") or ""), str(rd.get("coverage_label") or "")
    if not form or not label:
        return None
    try:
        pat = re.escape(form).replace(re.escape("{label}"), re.escape(label))
        pat = pat.replace(re.escape("{steps}"), r"(?P<steps>\d+)")
        pat = pat.replace(re.escape("{covered}"), r"(?P<covered>\d+)")
        return re.compile(pat)
    except re.error:
        return None


def ledger_rows(ledger_text: str) -> tuple:
    """원장의 선언된 표들에서 (표 이름, 행 사전) 을 뽑는다. 표 계약과 열 이름이 어긋나면
    그 표는 0행이 되므로, 계약별로 실제로 몇 표를 찾았는지도 함께 돌려준다."""
    lines = ledger_text.splitlines()
    tabs = tables(lines)
    contracts = (evidence_ledger().get("tables") or {})
    found: dict = {k: 0 for k in contracts}
    rows: list = []
    for t in tabs:
        cols = [str(c) for c in (t.get("columns") or [])]
        for name, spec in contracts.items():
            if cols != [str(c) for c in (spec.get("columns") or [])]:
                continue
            found[name] += 1
            for r in t.get("rows") or []:
                rows.append((name, spec, row_map(t, r), t.get("line")))
            break
    return rows, found, contracts


def ledger_ids(rows: list) -> set:
    """원장이 실제로 실은 chunkId 전량. 표마다 id 칸 이름이 다르므로 계약에서 읽는다."""
    out: set = set()
    for _name, spec, row, _line in rows:
        column = spec.get("id_column")
        cell = str(row.get(str(column)) or "").strip() if column else ""
        out.update(t.strip() for t in INLINE_CODE_RE.findall(cell) if t.strip())
    return out
