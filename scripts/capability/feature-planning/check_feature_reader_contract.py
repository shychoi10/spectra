#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning 산출물 — 독자 계약 게이트.

독자용 어휘, 주체별 장 구성, 개시 조건에 따른 절차 구분, release별 근거와 배치를
검사합니다. 검사 어휘는 `docs/capability/feature-planning/steps/layer_axis_map.yaml`
선언에서 읽으며, 마크다운 파싱은 `plan_doc`을 사용합니다.

규약
- blocking FAIL이 하나라도 있으면 exit 1입니다. 대상이 없으면 SKIP으로 exit 0이므로
  실제 검증 여부는 판정 행과 함께 확인합니다.
- `artifact.*`는 산출물의 존재·읽기 등 전제 확인입니다. blocking 검사가 전부 SKIP이거나
  전제 확인뿐이면 `case.nothing_adjudicated`로 FAIL을 보고합니다.

## Changelog
- 1.13.0: 무접사 절도 실제 used 회수 기록·본문 바이트·현재 판본을 결속해 묶음과
  행마다 대조한다. 다른 판본만 든 행과 조회·본문·컬렉션 결속 오류를 차단한다.
- 1.0.0: 신설. 조어·판정 표기·용어집 동기화 · 역할 챕터 골격/주체 배치 · 절차 갈래 선언/개시
  근거/단계 귀속 · release 분리/기본→delta 순서/무접사 귀속 주장.
- 1.1.0: 섹션 분할 읽기 뷰 3행(`parts.*`)을 더했다. 분할 뷰의 파일 목록, 정규화한 텍스트의 재결합, 인덱스를 본체와 대조한다.
- 1.2.0: 보호 표기 4행(`vocab.protected_*`)을 더했다. 조어 금지 하나만 두면 그것을 지키려다
  표준이 정해 둔 영문 표기까지 한국어로 옮기는 반대편 결함이 열린 채로 남는다 — 검토자가
  읽고 "오히려 알아보기 힘들다" 고 지적한 자리가 그 반대편이다. 두 검사는 한 계약의 양면이다.
- 1.3.0: 앞선 손질에서 함께 선 두 행을 이력에 올린다 — `vocab.match_rule_declared`(보호 표기의
  대조 규칙을 계약이 선언했는가)와 `lane.step_means_declared`(단계마다 그 단계를 움직이는
  제어 수단 — RRC IE · MAC CE · 단말 능력 — 이 선언에서 왔는가). 두 행은 코드보다 먼저 서
  있었고 이 changelog 에만 없었다. 게이트가 자기가 자란 자리를 적지 않으면 blocking 행
  계수가 어디서 늘었는지 되짚을 수 없다(layer_coverage 1.4.0 과 같은 자리의 결손이다).
- 1.4.0: release 귀속을 행 단위로 내렸다 — `release.row_own_evidence`(행이 자기 묶음의
  release 근거를 인용하는가)와 `release.row_identifier_release`(행이 말하는 식별자가 corpus
  이름에서 요구하는 release 보다 낮은 묶음에 실려 있지 않은가). 앞의 세 행은 판정 단위가
  묶음이라, 두 release 근거가 섞인 묶음 안에서 한 행만 반대쪽 release 의 것이면 전부 통과한다.
  뒤 행의 대조 상대는 산출물 밖이다 — ASN.1 IE 이름과 단말 능력 이름이 `-rNN` 접미사를 이름의
  일부로 갖고 있으므로 그 이름이 행의 최소 release 를 산출물과 무관하게 정한다.
- 1.5.0: `release.inline_label_identifier` 추가. 앞의 다섯 행은 전부 release 묶음 헤딩을 판정
  단위로 삼는다 — 표 칸이나 문장 안에 손으로 적힌 라벨('… (R18)')은 어느 행도 읽지 않아,
  같은 귀속 오류가 헤딩에서 막히고 제약값 표에서 그대로 나갔다. 같은 등록부에 대고 판정한다.
- 1.6.0: `artifact.unmapped_stated` · `artifact.coverage_stated` 추가. 제어 아티팩트 표의
  두 계약(찾지 못한 칸은 빈칸이 아니라 표기로 적는다 · 갈래마다 몇 단계가 대응을 얻었는지
  적는다)은 선언에만 있고 집행이 없었다. 확보 수는 표에서 다시 세어 맞대는데, 적힌 수를
  그대로 받으면 생성기가 자기 계산을 자기가 확인하는 꼴이 된다. 세는 꼴은 선언
  (`render.coverage_form`)에서 읽어 렌더러와 검사가 같은 자리를 본다.
- 1.7.0: `release.row_unadjudicated`(advisory)를 더했다. 1.4.0 의 두 행은 각자 자기 대상만
  본다 — 하나는 release 접사를 단 근거를 든 행만, 다른 하나는 registry 가 아는 이름을 든
  행만 판정한다. 두 조건에 모두 걸리지 않는 행은 어느 쪽에서도 세지 않은 채 두 PASS 뒤로
  지나간다. 7단계 blind 재유도가 그 자리를 세 번 짚어(근거만 보고 release 를 판정불가로
  적었다) 침묵이 실제로 독자에게 보이는 결손임이 드러났다. advisory 인 이유는 수리가 행마다
  release 근거를 어떤 꼴로 달지의 계약 변경이라 사용자 결정 영역이기 때문이다(CLAUDE.md
  §3.1). blocking 으로 올릴 조건: 행 단위 release 근거 표기가 계약에 서면.
- 1.8.0: `vocab.protected_candidates_adjudicated`(blocking)를 더하고, 한국어 표기를 찾는
  경계를 앞쪽으로도 넓혔다. 1.2.0 의 네 행은 **선언에 오른 표기**만 본다 — 무엇을 선언에
  올릴지는 사람의 기억에 맡겨져 있었고, 리뷰어가 건넨 표는 표본이지 목록이 아니다. 새 행은
  선언 `audience_vocabulary.protected_terms.candidate_detection` 이 정한 갈래(병기된 자리 ·
  원문 표기가 본문에 없는 자리 · 보호 표기 앞에 다른 말이 붙어 한 어절이 된 자리)로 후보를
  기계로 뽑고, 뽑힌 것이 `terms` 나 `non_terms` 중 한 곳에서 판정되지 않은 채 남으면 FAIL로 보고한다.
  검사 코드에는 도메인 낱말을 적지 않는다 — 잡는 것은 표기의 자리이고 무엇이 용어인지는
  전부 선언이 정한다. 구현된 갈래 집합은 선언된 갈래와 맞대어(`IMPLEMENTED_SOURCES`) 선언만
  자라고 코드가 조용한 상태를 막는다. 경계는 세 번째 갈래를 세우며 함께 고쳤다 — 앞 경계를
  `isalnum()` 으로 잡고 있었는데 한국어 음절은 그 판정이 참이라, 앞에 한 글자가 붙은 순간
  보호 표기가 인식되지 않았다(fp-cycle-04 FP-P-059).
- 1.9.0: 조어 대조 경계를 머리 쪽으로도 열었다(`eojeol_prefix` → `eojeol_affix`). 어절이
  조어로 *시작할 때만* 보던 동안 '결박' 은 금지 목록에 대체어까지 달고 등재돼 있었는데도
  본문의 '미결박' 60건이 여섯 판본을 통과했다 — 1.8.0 이 보호 표기 쪽에서 고친 앞 경계
  결손과 같은 결함이 조어 쪽에 남아 있었다(한쪽만 보는 경계). 대조 구현은 `plan_doc.coined_hit`
  한 자리로 모아 두 검사가 규칙을 따로 들지 못하게 하고, `vocab.match_rule_declared` 에
  머리 규칙·접두 원소·한 음절 예외 세 줄을 더해 선언이 비면 FAIL로 보고하게 했다.
- 1.10.0: 조어 대조가 보는 산출물을 선언에서 읽는다(`plan_doc.audience_body_files`). 종전에는
  본체와 범위 문서 두 파일만 코드가 골라 넘겨, 선언이 계약에 올려 둔 원장 마크다운이 대조
  밖이었다. 범위는 선언 한 자리에만 두고 검사는 그 목록을 그대로 돈다.
- 1.11.0: 라틴 표기 후보를 본문·판정 목록과 맞댈 때 영어 수 변화를 함께 본다
  (`candidate_detection.english_inflection`). 한국어 쪽은 1.8.0 부터 어미를 안고 대조하는데
  라틴 쪽만 글자 그대로 맞대고 있어, 이미 판정을 받은 이름의 복수형이 새 후보로 다시 섰다
  (Serving Cell 이 목록에 있는데 Serving Cells 가 미판정으로 남는 꼴). 판정이 표기 하나에만
  붙고 그 표기의 수 변화형마다 사람이 같은 판정을 되풀이해 적게 되는 자리라, 되풀이를
  선언한 규칙 하나로 옮긴다. 되돌린 꼴이 실제로 본문에 서 있거나 이미 판정을 받았을 때만
  후보에서 내리므로 검출이 조용해지지 않는다. 짝은 선언에서 오고, 선언이 비면 이 행은
  FAIL로 보고한다 — 규칙을 선언에 적어 놓고 코드가 돌지 않는 상태를 남기지 않는다.
- 1.12.0: `artifact.unmapped_axis_grounded` 의 사유를 둘로 가른다 — 칸이 선언된 부재 축 표기로
  서 있으면 그것은 선언 밖에서 지어낸 문구가 아니라 **물러난 표기**다. 빈 자리 표기는 선언이
  축 어휘와 대상 꼴에서 조립하므로 대상 문구를 고치는 순간 이미 렌더된 판본의 칸이 어느 현행
  표기와도 일치하지 않게 되는데, 종전 사유는 그 칸을 산출물이 지어낸 문구로 읽어 읽는 쪽을
  산출물·등록부·게이트로 차례로 보냈다. 판정은 그대로 blocking FAIL 이다 — 동결본이 현행 선언과
  어긋나는 것은 사실이고 현행 선언에 맞춰 산출물을 재생성하도록 안내한다. 바뀐 것은 어디를 고쳐야 하는지다. 같은 결함
  클래스가 `check_feature_span_provenance` 1.14.0 의 자리표 칸에도 있었고 그쪽과 같은 방식으로 수정했다.
  같은 행의 분모도 함께 고친다 — 종전 사유는 "빈 자리 칸 {seen}건 중 … {bad}건" 이라 적었는데
  `seen` 은 되읽힌 칸만 세고 `bad` 는 되읽히지 않은 칸을 포함해, 이번처럼 전량이 되읽히지 않는
  판본에서는 "0건 중 161건" 이라는 성립하지 않는 문장이 나왔다. 분모를 살핀 칸으로 바꾸고
  되읽힌 수는 괄호로 따로 든다.
"""
from __future__ import annotations

__version__ = "1.13.0"

import argparse
import json
import re
import sys
import urllib.error
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_common      # noqa: E402
import plan_doc    # noqa: E402
import plan_split  # noqa: E402
import release_registry  # noqa: E402  (식별자 release 의 단일 출처 — 게이트가 재구현하지 않는다)

CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"

# blocking FAIL 시 요약 줄에 찍는 토큰. rule_registry.yaml 항목의 `blocking_token` 이
# 가리키는 실제 문자열이며, 강제는 exit code 로 이뤄진다(run_all_integrity_checks.py 경유).
BLOCKING_TOKEN = "FEATURE-READER-CONTRACT"

# 산출물이 열린다는 사실만 말하는 전제 확인 검사의 이름 접두.
PRECONDITION_FAMILY = "artifact"

# 어절 양끝에서 떼어 내는 표기 문자. 조어 대조는 낱말 자체를 보므로 서식 문자는 제거한다.
_PUNCT = " \t\r\n.,·—–-:;()[]{}<>\"'`…!?~/|*«»“”‘’、。"


# ---------------------------------------------------------------------------
# 본문 훑기 — 예외 구역을 뺀 산문 줄만 남긴다
# ---------------------------------------------------------------------------

def _glossary_titles() -> set:
    """조어와 대응어를 함께 적을 수 있도록 선언된 부록 제목을 반환한다."""
    skel = plan_doc.document_skeleton()
    out = set()
    for ap in (skel.get("appendices") or []):
        if "glossary" in [str(k) for k in (ap.get("content") or [])]:
            t = str(ap.get("title") or "").strip()
            if t:
                out.add(t)
    return out


def _visible_lines(doc: plan_doc.Doc, exempt_titles: set):
    """코드 블록과 선언된 예외 구역을 제외한 원문 줄을 번호와 함께 반환한다."""
    skip = set()
    for head in doc.heads:
        if head["title"].strip() in exempt_titles:
            skip.update(range(head["line"], head["end"]))
    return [(i + 1, line) for i, line in enumerate(doc.lines)
            if not doc.code[i] and i not in skip]


def prose_lines(doc: plan_doc.Doc, exempt_titles: set) -> list:
    """코드 블록·예외 구역·인라인 코드 내용을 제외한 (줄번호, 본문)을 반환한다.

    인라인 코드의 chunkId 등 기계 식별자는 독자 어휘 검사에서 제외한다.
    예외 구역은 audience_vocabulary.exempt_regions 선언에서 읽는다.
    """
    return [(number, plan_doc.strip_inline_code(line))
            for number, line in _visible_lines(doc, exempt_titles)]


def _tail_ok(tail: str, suffixes: tuple) -> bool:
    """접미부가 허용 어미들의 결합으로 이루어졌는지 검사한다.

    예를 들어 '에서의'는 '에서'와 '의'의 결합으로 검사한다. 조어 검사와 동일한
    plan_doc._is_concat을 사용하며 규칙은 match_rule.tail 선언에서 읽는다.
    """
    return plan_doc._is_concat(tail, tuple(suffixes))


def _korean_hit(text: str, term: str, suffixes: tuple) -> bool:
    """plan_doc.coined_hit으로 조어의 어절 경계를 검사한다.

    suffixes는 호출 호환을 위해 받으며 사용하지 않는다. 접사 규칙은 plan_doc이 선언에서 읽는다."""
    return plan_doc.coined_hit(text, term)


# ---------------------------------------------------------------------------
# 소절·챕터 짝짓기
# ---------------------------------------------------------------------------

def axis_heads(doc: plan_doc.Doc) -> list:
    """근거 상태가 있는 ### 헤딩에 판정 메타데이터를 추가해 반환한다."""
    meta = {s["line"]: s for s in plan_doc.axis_sections(doc.text)}
    out = []
    for h in doc.at(3):
        m = meta.get(h["line"] + 1)
        if not m:
            continue
        item = dict(h)
        item.update({"surface": m["surface"], "verdict": m["verdict"], "axis_id": m["axis_id"]})
        out.append(item)
    return out


def chapter_index(doc: plan_doc.Doc) -> dict:
    """## 챕터를 번호를 제외한 제목으로 색인한다."""
    return {c["name"].strip(): c for c in doc.chapters()}


# ---------------------------------------------------------------------------
# 검사 — 어휘
# ---------------------------------------------------------------------------

def check_vocab_coined(body_docs) -> tuple:
    """선언된 독자용 산출물 전체에서 조어를 검사한다.

    검사 파일 목록은 선언에서 읽는다. 과거에는 목록이 선언과 코드에 각각 있어
    일부 산출물에 검사가 적용되지 않았으므로 파일 목록을 이 함수에 중복 선언하지 않는다.
    """
    av = plan_doc.audience_vocabulary()
    terms = [t for t in (av.get("coined_terms") or []) if isinstance(t, dict) and t.get("term")]
    if not terms:
        return ("vocab.coined_term_in_body", "blocking", "SKIP",
                "audience_vocabulary.coined_terms 선언 없음 — 대조 불가(SKIP)")
    exempt = _glossary_titles()
    hits = []
    for doc in body_docs:
        if doc is None:
            continue
        name = doc.path.name if doc.path else "(문서)"
        for lineno, text in prose_lines(doc, exempt):
            if not text.strip():
                continue
            for t in terms:
                term = str(t["term"])
                if plan_doc.coined_hit(text, term):
                    hits.append((name, lineno, term, str(t.get("replacement") or "")))
    if hits:
        head = " · ".join(f"{n}:{l} `{t}`→{r or '?'}" for n, l, t, r in hits[:6])
        return ("vocab.coined_term_in_body", "blocking", "FAIL",
                f"생산자 조어가 본문에 남음 {len(hits)}건 — {head}"
                f"{' …' if len(hits) > 6 else ''}")
    scanned = [d.path.name for d in body_docs if d is not None and d.path]
    return ("vocab.coined_term_in_body", "blocking", "PASS",
            f"조어 {len(terms)}종 대조 — 산출물 {len(scanned)}종({' · '.join(scanned)}) 잔존 0건")


# ---------------------------------------------------------------------------
# 검사 — 보호 표기(표준이 정해 둔 영문 표기를 옮기지 않는다)
# ---------------------------------------------------------------------------

def _protected_block() -> dict:
    return plan_doc.audience_vocabulary().get("protected_terms") or {}


def _protected_terms() -> list:
    return [t for t in (_protected_block().get("terms") or [])
            if isinstance(t, dict) and t.get("ko")]


def _by_action(action: str) -> list:
    return [t for t in _protected_terms() if str(t.get("action")) == action]


def body_lines(doc: plan_doc.Doc, exempt_titles: set) -> list:
    """코드 블록·예외 구역을 제외하고 (줄번호, 백틱만 제거한 본문)을 반환한다.

    인라인 코드의 내용은 보호 표기 대조에 필요하므로 유지한다.
    조어·기계 토큰 검사에 사용하는 prose_lines는 인라인 코드 내용도 제외한다.
    """
    return [(number, line.replace("`", " "))
            for number, line in _visible_lines(doc, exempt_titles)]


# 문장 경계. 마침표류 뒤의 공백과 표 칸 구분자 `|` 를 경계로 본다. 표에서는 칸 하나가
# 독자가 한눈에 읽는 단위이므로, 옆 칸의 영문은 "나란히" 가 아니다.
_SENT_BOUND = re.compile(r"(?<=[.!?])\s+|\|")


def sentences(text: str) -> list:
    """첫 등장 표기의 병기 범위를 검사할 (시작 오프셋, 문장) 목록을 반환한다."""
    out, pos = [], 0
    for m in _SENT_BOUND.finditer(text):
        out.append((pos, text[pos:m.start()]))
        pos = m.end()
    out.append((pos, text[pos:]))
    return out


def _ko_spans(text: str, term: str, suffixes: tuple) -> list:
    """공백을 포함한 한국어 표기의 등장 범위를 반환한다.

    표기 앞이 낱말 경계이고 뒤의 문자열이 허용 어미의 결합인 경우만 포함한다.
    이를 통해 '자원 집합'처럼 여러 어절로 이루어진 표기도 검사한다.
    """
    out, i, n = [], 0, len(term)
    while True:
        j = text.find(term, i)
        if j < 0:
            return out
        i = j + n
        if j > 0 and text[j - 1].isalnum():
            continue
        tail = re.match(r"[0-9A-Za-z가-힣]*", text[j + n:]).group(0)
        if _tail_ok(tail, suffixes):
            out.append(j)


def _suffixes() -> tuple:
    av = plan_doc.audience_vocabulary()
    return tuple(str(s) for s in ((av.get("match_rule") or {}).get("allowed_suffixes") or [""]))


def _en_present(text: str, en: str) -> bool:
    return re.search(rf"(?<![0-9A-Za-z]){re.escape(en)}(?![0-9A-Za-z])", text, re.I) is not None


def _scan(docs, terms, suffixes) -> list:
    """표기의 등장 순서대로 (문서명, 줄번호, 표기, 문장, 선언 항목)을 반환한다."""
    exempt = _glossary_titles()
    hits = []
    for doc in docs:
        if doc is None:
            continue
        name = doc.path.name if doc.path else "(문서)"
        for lineno, text in body_lines(doc, exempt):
            if not text.strip():
                continue
            spans = None
            for t in terms:
                ko = str(t["ko"])
                for off in _ko_spans(text, ko, suffixes):
                    if spans is None:
                        spans = sentences(text)
                    sent = next(s for p, s in reversed(spans) if p <= off)
                    hits.append((name, lineno, ko, sent, t))
    return hits


MATCH_BOUNDARY = "eojeol_affix"
MATCH_HEAD = "concatenation_of_atoms"
MATCH_TAIL = "concatenation_of_atoms"


def check_match_rule() -> tuple:
    """표기 대조 규칙의 선언이 구현과 일치하는지 검사한다.

    경계·접두부·접미부 처리 방식과 허용 접사 목록을 확인한다. 필요한 선언이
    없거나 구현과 다르면 FAIL로 보고해 일부 표기만 검사되는 상태를 구분한다.
    """
    cid = "vocab.match_rule_declared"
    mr = plan_doc.audience_vocabulary().get("match_rule") or {}
    if not mr:
        return (cid, "blocking", "FAIL",
                "audience_vocabulary.match_rule 선언 부재 — 대조가 맨꼴로 좁아져 붙은 어미가 "
                "달린 자리는 검사 대상 밖이 된다(위반 없음과 구별되지 않는다)")
    bad = []
    if str(mr.get("boundary")) != MATCH_BOUNDARY:
        bad.append(f"boundary='{mr.get('boundary')}' — 코드는 '{MATCH_BOUNDARY}' 로 대조한다")
    if str(mr.get("tail")) != MATCH_TAIL:
        bad.append(f"tail='{mr.get('tail')}' — 코드는 '{MATCH_TAIL}' 로 쪼갠다")
    if str(mr.get("head")) != MATCH_HEAD:
        bad.append(f"head='{mr.get('head')}' — 코드는 '{MATCH_HEAD}' 로 쪼갠다")
    atoms = [str(a) for a in (mr.get("allowed_suffixes") or []) if str(a)]
    if not atoms:
        bad.append("allowed_suffixes 가 비어 대조가 맨꼴만 남는다")
    pres = [str(a) for a in (mr.get("allowed_prefixes") or []) if str(a)]
    if not pres:
        bad.append("allowed_prefixes 가 비어 머리 쪽 대조가 사라진다 — "
                   "'미결박' 이 여섯 판본을 지나간 자리다")
    min_len = mr.get("prefix_min_term_length")
    if type(min_len) is not int or min_len < 1:
        bad.append("prefix_min_term_length는 양의 정수여야 한다")
    if bad:
        return (cid, "blocking", "FAIL",
                f"대조 규칙 선언과 구현이 갈림 {len(bad)}건 — " + " · ".join(bad))
    return (cid, "blocking", "PASS",
            f"경계 '{MATCH_BOUNDARY}' · 머리 '{MATCH_HEAD}' · 꼬리 '{MATCH_TAIL}' · "
            f"어미 원소 {len(atoms)}종 · 접두 원소 {len(pres)}종({min_len}음절 이상 조어에만) — "
            "선언과 구현이 같은 자리")


# 이름 자리 = 독자가 목차와 표 머리에서 "이 칸이 무엇을 담는가" 를 읽는 자리다
# (`title` · `columns` · `*_column`). 여기에는 이름을 적는다. 축마다 `question` 이 따로 있어
# 물음은 그 자리에서 던지므로, 이름 자리에 물음을 적으면 합성기가 제목과 물음을 잇달아 찍어
# 같은 문장이 두 번 읽히고 제목은 가리키는 일을 하지 못한다. 어휘 대조로는 걸리지 않는 결함이다
# — 쓰인 낱말은 전부 이미 `일반어` 로 판정된 것들이고, 어긋난 것은 낱말이 아니라 문장 꼴이다.
NAME_SLOT_ENDINGS = ("는가", "은가", "인가", "나요", "까요", "까", "느냐", "냐", "는지", "은지")
NAME_SLOT_WORDS = ("무엇", "무슨", "왜", "어디", "누가", "누구", "어떻게", "어떤", "언제", "얼마")
# 의문사는 어절 전체와 맞대야 한다 — 글자만 겹치는 '왜곡'·'어떤가지' 를 잡지 않기 위해서다.
NAME_SLOT_PARTICLES = ("", "가", "이", "을", "를", "은", "는", "에", "에서",
                       "로", "으로", "와", "과", "의", "나")


def _name_slots(node, path: str, out: list) -> None:
    """선언의 title과 열 이름 필드를 재귀적으로 수집한다."""
    if isinstance(node, dict):
        for k, v in node.items():
            key = str(k)
            here = f"{path}.{key}" if path else key
            if key == "title" and isinstance(v, str):
                out.append((here, v))
            elif (key == "columns" or key.endswith("_columns")) and isinstance(v, list):
                for i, x in enumerate(v):
                    if isinstance(x, str):
                        out.append((f"{here}[{i}]", x))
            elif key.endswith("_column") and isinstance(v, str):
                out.append((here, v))
            else:
                _name_slots(v, here, out)
    elif isinstance(node, list):
        for i, x in enumerate(node):
            _name_slots(x, f"{path}[{i}]", out)


def _question_form(name: str):
    """이름이 질문 형태이면 판정 사유를, 그 외에는 None을 반환한다."""
    s = str(name).strip()
    if not s:
        return None
    if s.endswith("?"):
        return "물음표로 끝난다"
    eojeols = [e.strip(_PUNCT) for e in s.split()]
    eojeols = [e for e in eojeols if e]
    if not eojeols:
        return None
    last = eojeols[-1]
    for end in NAME_SLOT_ENDINGS:
        if last.endswith(end) and len(last) > len(end):
            return f"의문형 어미 '{end}' 로 끝난다"
    forms = {w + part for w in NAME_SLOT_WORDS for part in NAME_SLOT_PARTICLES}
    for e in eojeols:
        if e in forms:
            return f"의문사 '{e}' 가 들어 있다"
    return None


def check_name_slot_form() -> tuple:
    """선언의 이름 필드를 _question_form으로 검사해 물음 형태인 항목을 보고한다."""
    cid = "skeleton.name_slot_form"
    slots = []
    _name_slots(plan_doc.axis_map(), "", slots)
    if not slots:
        return (cid, "blocking", "FAIL",
                "선언에서 이름 자리를 하나도 찾지 못했다 — 훑기가 비면 위반 0건과 구별되지 않는다")
    bad = []
    for where, value in slots:
        why = _question_form(value)
        if why:
            bad.append((where, value, why))
    if bad:
        head = " · ".join(f"{w} '{v}'({why})" for w, v, why in bad[:5])
        return (cid, "blocking", "FAIL",
                f"이름 자리에 물음을 적은 곳 {len(bad)}건 — {head}"
                f"{' …' if len(bad) > 5 else ''} · 물음은 축마다 있는 `question` 자리에서 "
                "던지므로, 제목까지 물음이면 같은 문장이 잇달아 두 번 읽힌다")
    return (cid, "blocking", "PASS",
            f"이름 자리 {len(slots)}곳(고유 {len({v for _w, v in slots})}종) — 물음 꼴 0건")


def check_protected_declaration() -> tuple:
    """보호 표기의 동작 종류와 관련 필드가 각 검사에서 지원하는 선언인지 확인한다."""
    blk = _protected_block()
    terms = _protected_terms()
    if not terms:
        return ("vocab.protected_declaration", "blocking", "SKIP",
                "audience_vocabulary.protected_terms 선언 없음 — 대조 불가(SKIP)")
    known = set((blk.get("surface_forms") or {}).keys())
    if not known:
        return ("vocab.protected_declaration", "blocking", "FAIL",
                "protected_terms.surface_forms 부재 — 행동 이름을 대조할 자리가 없다")
    # 통일 대상은 이 선언이 인정한 표기여야 한다. 한국어 표기와 영문 표기 둘 다 여기 해당한다 —
    # 한 개념의 한국어 표기가 `keep_source` 로 바뀌면 통일 대상도 영문 쪽으로 따라가므로, 한국어
    # 표기만 인정하면 "통일하라고 지시한 표기를 다른 행이 금지" 하는 모순이 선다.
    surfaces = {str(t["ko"]) for t in terms} | {str(t.get("en") or "") for t in terms}
    surfaces.discard("")
    bad = []
    for t in terms:
        act = str(t.get("action"))
        if act not in known:
            bad.append(f"'{t['ko']}' 행동 `{act}` 미선언")
        elif act == "unify" and str(t.get("unify_to") or "") not in surfaces:
            bad.append(f"'{t['ko']}' 통일 대상 '{t.get('unify_to')}' 이 목록 밖")
        if not str(t.get("en") or "").strip():
            bad.append(f"'{t['ko']}' 표준 표기 미기재")
    for item in _detection().get("non_terms") or []:
        if not isinstance(item, dict) or "source_context" not in item:
            continue
        ctx = item["source_context"]
        forms = ctx.get("quoted_forms") if isinstance(ctx, dict) else None
        if (not isinstance(ctx, dict) or set(ctx) != {"chunk_id", "quoted_forms"}
                or not str(ctx.get("chunk_id") or "").strip()
                or not str(item.get("en") or "").strip()
                or not str(item.get("why") or "").strip()
                or not isinstance(forms, list) or not forms
                or any(not isinstance(q, str) or not q.strip()
                       or str(item["en"]) not in q for q in forms)):
            bad.append(f"'{item.get('en')}' 원문 문맥 판정의 chunkId·인용·사유 결함")
    if bad:
        return ("vocab.protected_declaration", "blocking", "FAIL",
                f"보호 표기 선언 결함 {len(bad)}건 — " + " · ".join(bad[:5]))
    return ("vocab.protected_declaration", "blocking", "PASS",
            f"보호 표기 {len(terms)}종 · 행동 {len(known)}종 전부 선언 안에서 해석됨")


def check_protected_keep_source(scope_doc, plan_doc_obj) -> tuple:
    terms = _by_action("keep_source")
    if not terms:
        return ("vocab.protected_keep_source", "blocking", "SKIP",
                "`keep_source` 로 선언된 표기 없음 — 대조 대상 없음(SKIP)")
    hits = _scan((scope_doc, plan_doc_obj), terms, _suffixes())
    if hits:
        head = " · ".join(f"{n}:{l} '{k}'→{t['en']}" for n, l, k, _s, t in hits[:6])
        return ("vocab.protected_keep_source", "blocking", "FAIL",
                f"표준 표기를 한국어로 옮긴 자리 {len(hits)}건 — {head}"
                f"{' …' if len(hits) > 6 else ''}")
    return ("vocab.protected_keep_source", "blocking", "PASS",
            f"영문 유지 표기 {len(terms)}종 대조 — 옮겨 적은 자리 0건")


def check_protected_unify(scope_doc, plan_doc_obj) -> tuple:
    terms = _by_action("unify")
    if not terms:
        return ("vocab.protected_unify", "blocking", "SKIP",
                "`unify` 로 선언된 표기 없음 — 대조 대상 없음(SKIP)")
    hits = _scan((scope_doc, plan_doc_obj), terms, _suffixes())
    if hits:
        head = " · ".join(f"{n}:{l} '{k}'→'{t.get('unify_to')}'" for n, l, k, _s, t in hits[:6])
        return ("vocab.protected_unify", "blocking", "FAIL",
                f"한 개념을 두 표기로 적은 자리 {len(hits)}건 — {head}"
                f"{' …' if len(hits) > 6 else ''}")
    return ("vocab.protected_unify", "blocking", "PASS",
            f"통일 대상 {len(terms)}종 대조 — 비표준 표기 잔존 0건")


# 후보 검출의 두 모양. 어느 쪽도 이 도메인의 용어를 코드에 적지 않는다 — 잡는 것은 표기의
# 자리이지 표기 자체이고, 무엇이 용어이고 무엇이 아닌지는 선언이 정한다.
_PAREN_PAIR = re.compile(r"[가-힣]+(?:\s[가-힣]+){0,2}\s*\(([A-Za-z][A-Za-z0-9 \-/·,\.]*?)\)")
_TITLE_PHRASE = re.compile(r"\b([A-Z][a-z]+(?:[ -][A-Z][a-z]+)+)\b")


def _detection() -> dict:
    return _protected_block().get("candidate_detection") or {}


def _adjudicated_en() -> set:
    """보호 표기와 전역 비전문용어 목록에 선언된 라틴 표기 집합을 반환한다."""
    out = {str(t.get("en") or "").lower() for t in _protected_terms() if t.get("en")}
    for n in _detection().get("non_terms") or []:
        if isinstance(n, dict) and n.get("en") and "source_context" not in n:
            out.add(str(n["en"]).lower())
    return out


_FUSED_LEAD = re.compile(r"[0-9A-Za-z가-힣]+$")

# 이 갈래 이름들은 선언(`candidate_detection.sources`)과 아래 구현이 같은 것을 가리키는지
# 대조하는 데만 쓴다. 도메인 표기가 아니라 갈래 이름이므로 코드에 서도 검사가 사례를 외우는
# 자리가 되지 않는다.
IMPLEMENTED_SOURCES = {"paired_in_body", "source_term_absent_from_body", "prefix_fused"}


def _adjudicated_ko() -> set:
    """보호 표기와 비전문용어 목록에 선언된 한국어 표기 집합을 반환한다."""
    out = {str(t.get("ko") or "") for t in _protected_terms() if t.get("ko")}
    for n in _detection().get("non_terms") or []:
        if isinstance(n, dict) and n.get("ko"):
            out.add(str(n["ko"]))
    return out


def _exempt_parenthetical(en: str) -> bool:
    for rule in _detection().get("exempt_parentheticals") or []:
        pat = str((rule or {}).get("pattern") or "")
        if pat and re.match(pat, en):
            return True
    return False


def _function_word_initial(phrase: str) -> bool:
    words = set((_detection().get("phrase_boundary") or {}).get("function_word_initial") or [])
    head = re.split(r"[ -]", phrase)[0]
    return head in words


def _english_inflections(phrase: str) -> set:
    """선언된 접미사 변환 쌍으로 마지막 낱말을 변환한 후보 집합을 반환한다."""
    pairs = (_detection().get("english_inflection") or {}).get("tail_suffix_pairs") or []
    head, _sep, tail = phrase.rpartition(" ")
    if not tail:
        head, tail = "", phrase
    out = set()
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        suf, repl = str(pair[0]), str(pair[1])
        if suf and tail.endswith(suf) and len(tail) > len(suf):
            base = tail[: -len(suf)] + repl
            out.add(f"{head} {base}".strip())
    return out - {phrase}


def _ledger_source_contexts(case_dir: Path) -> list:
    """원장에서 25자 초과·라틴 문자 포함·한글 미포함인 표 셀과 해당 행의 인라인 코드 집합을 반환한다."""
    f = case_dir / plan_doc.LEDGER_NAME
    doc = _load_document(f, optional=True)
    if doc is None:
        return []
    cells = []
    for _number, line in _visible_lines(doc, set()):
        if not line.startswith("|"):
            continue
        for cell in line.split("|")[1:-1]:
            cell = cell.strip()
            if len(cell) > 25 and re.search(r"[A-Za-z]", cell) and not re.search(r"[가-힣]", cell):
                cells.append((cell, set(plan_doc.INLINE_CODE_RE.findall(line))))
    return cells


def _source_scoped_nonterm(phrase: str, cell: str, ids: set) -> bool:
    """현재 인용에만 적용되는 비전문용어 선언과 원문 표 셀을 대조한다.

    선언된 chunkId가 현재 표 행에 있고 인용 표기가 현재 셀에 있어야 한다. 같은 표기를
    다른 원문이나 본문 병기에 사용한 경우에는 이 예외를 적용하지 않는다.
    """
    for item in _detection().get("non_terms") or []:
        if not isinstance(item, dict) or str(item.get("en") or "").lower() != phrase.lower():
            continue
        ctx = item.get("source_context")
        if (isinstance(ctx, dict) and ctx.get("chunk_id") in ids
                and any(isinstance(q, str) and phrase in q and q in cell
                        for q in ctx.get("quoted_forms") or [])):
            return True
    return False


def check_protected_candidates(case_dir, plan_doc_obj) -> tuple:
    """본문·인용 원문·보호 표기의 접두 결합에서 선언에 없는 용어 후보를 찾는다.

    병기된 라틴 표기, 인용 원문에서 추출한 표기, 보호 표기 앞에 다른 말이 붙은 한국어
    표기를 기존 판정 목록과 대조한다. 이 검사는 후보의 선언 누락을 보고하며 번역의
    적절성을 의미적으로 판정하지 않는다."""
    cid = "vocab.protected_candidates_adjudicated"
    det = _detection()
    if not det.get("sources"):
        return (cid, "blocking", "SKIP",
                "candidate_detection 선언 없음 — 후보를 뽑을 규칙이 없다(SKIP)")
    declared = {str(src.get("id")) for src in det["sources"] if isinstance(src, dict)}
    if declared != IMPLEMENTED_SOURCES:
        return (cid, "blocking", "FAIL",
                f"선언한 갈래와 도는 갈래가 다르다 — 선언에만 "
                f"{sorted(declared - IMPLEMENTED_SOURCES) or '없음'} · 구현에만 "
                f"{sorted(IMPLEMENTED_SOURCES - declared) or '없음'}. 선언이 늘어도 "
                f"코드가 돌지 않으면 후보 수가 줄어든 것이 결함이 줄어서가 아니다")
    if not (det.get("english_inflection") or {}).get("tail_suffix_pairs"):
        return (cid, "blocking", "FAIL",
                "candidate_detection.english_inflection.tail_suffix_pairs 선언 없음 — 라틴 "
                "표기를 글자 그대로만 맞대면 이미 판정한 이름의 수 변화형이 매번 새 후보로 "
                "다시 선다. 규칙이 없는 채로 도는 것은 통과가 아니다")
    known = _adjudicated_en()
    lines = body_lines(plan_doc_obj, _glossary_titles())
    body_text = "\n".join(t for _l, t in lines)

    paired: dict = {}
    for lineno, text in lines:
        for m in _PAREN_PAIR.finditer(text):
            en = m.group(1).strip()
            if en.lower() in known or _exempt_parenthetical(en):
                continue
            paired.setdefault(en, lineno)

    try:
        source_contexts = _ledger_source_contexts(case_dir)
    except (OSError, ValueError) as exc:
        return (cid, "blocking", "FAIL", f"근거 대장을 읽지 못함: {exc}")
    absent: dict = {}
    for cell, source_ids in source_contexts:
        for m in _TITLE_PHRASE.finditer(cell):
            ph = m.group(1)
            forms = {ph} | _english_inflections(ph)
            if any(f in body_text or f.lower() in known for f in forms):
                continue
            if _function_word_initial(ph):
                continue
            if _source_scoped_nonterm(ph, cell, source_ids):
                continue
            absent[ph] = absent.get(ph, 0) + 1

    adj_ko = _adjudicated_ko()
    ko_surfaces = [str(t.get("ko") or "") for t in _protected_terms()]
    fused: dict = {}
    for lineno, text in lines:
        for ko in ko_surfaces:
            if not ko:
                continue
            for m in re.finditer(re.escape(ko), text):
                i = m.start()
                if i == 0 or not text[i - 1].isalnum():
                    continue
                lead = _FUSED_LEAD.search(text[:i])
                if not lead:
                    continue
                cand = lead.group(0) + ko
                if cand in adj_ko:
                    continue
                fused.setdefault(cand, lineno)

    n_src = len(source_contexts)
    if not lines:
        return (cid, "blocking", "SKIP", "본문 줄 0건 — 후보를 뽑을 대상이 없다(SKIP)")
    if paired or absent or fused:
        n_all = len(paired) + len(absent) + len(fused)
        head = " · ".join(
            [f"본문 병기 {e}(줄 {l})" for e, l in list(paired.items())[:3]]
            + [f"원문에 서고 본문에 없음 {e}({n}회)" for e, n in list(absent.items())[:3]]
            + [f"앞말이 붙어 한 어절 {k}(줄 {l})" for k, l in list(fused.items())[:3]])
        return (cid, "blocking", "FAIL",
                f"판정이 나지 않은 표기 후보 {n_all}종 — {head}"
                f"{' …' if n_all > 9 else ''} — 목록에 올리거나 "
                f"non_terms 로 판정해야 한다. 미판정 후보가 남으면 무엇을 옮겨 적었는지 "
                f"모르는 상태이므로 통과가 아니다")
    return (cid, "blocking", "PASS",
            f"후보 세 갈래 전부 판정됨 — 본문 병기 자리 {len(lines)}줄 · 인용 원문 칸 "
            f"{n_src}개 · 보호 표기 {len(ko_surfaces)}종의 어절 융합 대조 "
            f"(판정된 표기 라틴 {len(known)}종 · 한국어 {len(adj_ko)}종 기준)")


def check_protected_pairing(scope_doc, plan_doc_obj) -> tuple:
    """한국어 보호 표기의 문서별 첫 등장에 라틴 표기가 병기됐는지 검사한다.

    같은 문장 또는 표 셀 안에서 대조한다. 한 산출물의 병기로 다른 산출물의
    요구를 충족한 것으로 처리하지 않는다.
    """
    terms = _by_action("pair_first_mention")
    if not terms:
        return ("vocab.protected_pair_first_mention", "blocking", "SKIP",
                "`pair_first_mention` 로 선언된 표기 없음 — 대조 대상 없음(SKIP)")
    hits = _scan((scope_doc, plan_doc_obj), terms, _suffixes())
    first, bad = {}, []
    for name, lineno, ko, sent, t in hits:
        if (name, ko) in first:
            continue
        first[(name, ko)] = lineno
        if not _en_present(sent, str(t["en"])):
            bad.append((name, lineno, ko, str(t["en"])))
    if bad:
        head = " · ".join(f"{n}:{l} '{k}' 옆에 {e} 없음" for n, l, k, e in bad[:6])
        return ("vocab.protected_pair_first_mention", "blocking", "FAIL",
                f"첫 등장 병기 누락 {len(bad)}건 — {head}"
                f"{' …' if len(bad) > 6 else ''}")
    if not first:
        return ("vocab.protected_pair_first_mention", "blocking", "SKIP",
                f"병기 대상 {len(terms)}종이 본문에 한 번도 등장하지 않음 — 검사 대상 0건(SKIP)")
    return ("vocab.protected_pair_first_mention", "blocking", "PASS",
            f"첫 등장 {len(first)}건 전부 같은 문장 안에서 표준 표기와 병기됨")


def check_vocab_verdict(plan_doc_obj) -> tuple:
    back = plan_doc.verdict_surfaces()
    if not back:
        return ("vocab.verdict_surface", "blocking", "SKIP",
                "audience_vocabulary.verdict_surface 선언 없음 — 대조 불가(SKIP)")
    secs = plan_doc.axis_sections(plan_doc_obj.text)
    if not secs:
        return ("vocab.verdict_surface", "blocking", "FAIL",
                f"`{plan_doc.verdict_label()}:` 줄을 가진 레이어 소절 0건 — "
                "표기가 선언과 갈렸거나 소절이 없다. 어느 쪽이든 소절 대상 검사가 전부 "
                "조용해지므로 통과로 세지 않는다")
    bad = [(s["line"], s["surface"]) for s in secs if s["verdict"] is None]
    tokens = sorted(set(back.values()))
    leaked = []
    for lineno, text in prose_lines(plan_doc_obj, _glossary_titles()):
        for tok in tokens:
            if re.search(rf"\b{re.escape(tok)}\b", text):
                leaked.append((lineno, tok))
    if bad or leaked:
        parts = []
        if bad:
            parts.append("선언에 없는 표기 " + " · ".join(f"{l}행 '{s}'" for l, s in bad[:4]))
        if leaked:
            parts.append("기계 판정값 노출 " + " · ".join(f"{l}행 `{t}`" for l, t in leaked[:4]))
        return ("vocab.verdict_surface", "blocking", "FAIL",
                f"소절 {len(secs)}건 — " + " / ".join(parts))
    return ("vocab.verdict_surface", "blocking", "PASS",
            f"소절 {len(secs)}건 전부 선언된 표기 {len(back)}종 안 · 기계 판정값 노출 0건")


def check_vocab_machine_token(scope_doc, plan_doc_obj) -> tuple:
    """선언된 기계 토큰이 산문에 남았는지 검사한다.

    coined_terms 검사는 조어를 대상으로 하며, 이 검사는 gap_id 같은 식별자를
    대상으로 한다. 검사할 토큰 목록은 선언에서 읽는다."""
    toks = plan_doc.machine_tokens()
    if not toks:
        return ("vocab.machine_token", "blocking", "SKIP",
                "audience_vocabulary 에 `*_surface` 선언 없음 — 대조 불가(SKIP)")
    exempt = _glossary_titles()
    hits = []
    for doc in (scope_doc, plan_doc_obj):
        if doc is None:
            continue
        name = doc.path.name if doc.path else "(문서)"
        for lineno, text in prose_lines(doc, exempt):
            if not text.strip():
                continue
            for tok, family in toks.items():
                # 기계 토큰은 소문자 snake_case 다. 대소문자를 무시하면 표준 IE 이름
                # (Candidate Cell 등)을 오탐하므로 대조는 대소문자를 가린다.
                if re.search(rf"(?<![A-Za-z0-9_]){re.escape(tok)}(?![A-Za-z0-9_])", text):
                    hits.append((name, lineno, tok, family))
    if hits:
        head = " · ".join(f"{n}:{l} `{t}`({f})" for n, l, t, f in hits[:6])
        return ("vocab.machine_token", "blocking", "FAIL",
                f"기계 토큰이 본문에 남음 {len(hits)}건 — {head}"
                f"{' …' if len(hits) > 6 else ''} — 선언의 독자 표기로 렌더한다")
    return ("vocab.machine_token", "blocking", "PASS",
            f"선언된 기계 토큰 {len(toks)}종 대조 — 본문 잔존 0건")


def check_vocab_glossary_sync() -> tuple:
    try:
        coined = plan_doc.glossary_coined_terms()
    except (OSError, ValueError) as exc:
        return ("vocab.glossary_sync", "blocking", "FAIL", f"용어집을 읽지 못함: {exc}")
    declared = [str(t.get("term")) for t in (plan_doc.audience_vocabulary().get("coined_terms") or [])
                if isinstance(t, dict) and t.get("term")]
    if not declared:
        return ("vocab.glossary_sync", "blocking", "SKIP",
                "audience_vocabulary.coined_terms 선언 없음 — 대조 불가(SKIP)")
    if not coined:
        return ("vocab.glossary_sync", "blocking", "SKIP",
                f"{_rel(plan_doc.GLOSSARY_PATH)} 에서 [SPECTRA-coined] 표제어 0건 — 대조 대상 없음(SKIP)")
    missing = [(t, ln) for t, ln in coined if not any(d in t for d in declared)]
    if missing:
        return ("vocab.glossary_sync", "blocking", "FAIL",
                f"용어집이 조어로 표시했는데 금지 목록에 없는 표제어 {len(missing)}건 — "
                + " · ".join(f"'{t}'({ln}행)" for t, ln in missing[:5])
                + " — 새 조어를 만들면서 목록에 넣지 않는 것이 이 계약의 유일한 우회 경로다")
    return ("vocab.glossary_sync", "blocking", "PASS",
            f"[SPECTRA-coined] 표제어 {len(coined)}건 전부 금지 목록 {len(declared)}종에 대응")


# ---------------------------------------------------------------------------
# 검사 — 역할 챕터 골격
# ---------------------------------------------------------------------------

def check_skeleton_chapters(doc) -> tuple:
    skel = plan_doc.document_skeleton()
    decl = sorted((skel.get("chapters") or []), key=lambda c: c.get("order") or 0)
    aps = list(skel.get("appendices") or [])
    if not decl:
        return ("skeleton.role_chapters", "blocking", "SKIP",
                "document_skeleton.chapters 선언 없음 — 대조 불가(SKIP)")
    idx = chapter_index(doc)
    missing = [str(c.get("title")) for c in decl if str(c.get("title") or "").strip() not in idx]
    miss_ap = [str(a.get("title")) for a in aps if str(a.get("title") or "").strip() not in idx]
    declared_titles = {str(c.get("title") or "").strip() for c in decl}
    declared_titles |= {str(a.get("title") or "").strip() for a in aps}
    extra = [c["name"] for c in doc.chapters() if c["name"].strip() not in declared_titles]
    order_bad = []
    seen = [c for c in doc.chapters() if c["name"].strip() in
            {str(x.get("title") or "").strip() for x in decl}]
    want = [str(c.get("title") or "").strip() for c in decl if str(c.get("title") or "").strip() in idx]
    got = [c["name"].strip() for c in seen]
    if got != want:
        order_bad = [f"선언 {want} ≠ 본문 {got}"]
    if missing or miss_ap or extra or order_bad:
        parts = []
        if missing:
            parts.append(f"누락 챕터 {missing}")
        if miss_ap:
            parts.append(f"누락 부록 {miss_ap}")
        if extra:
            parts.append(f"선언에 없는 챕터 {extra}")
        if order_bad:
            parts.append("순서 어긋남 — " + order_bad[0])
        return ("skeleton.role_chapters", "blocking", "FAIL",
                "역할 챕터 골격이 선언과 갈림 — " + " / ".join(parts))
    return ("skeleton.role_chapters", "blocking", "PASS",
            f"챕터 {len(decl)}건이 선언 순서대로 존재 · 선언된 부록 {len(aps)}건 존재")


def check_skeleton_placement(doc) -> tuple:
    skel = plan_doc.document_skeleton()
    actors = plan_doc.normative_actors()
    if not actors or not (skel.get("chapters") or []):
        return ("skeleton.actor_chapter_placement", "blocking", "SKIP",
                "normative_actors 또는 document_skeleton.chapters 선언 없음 — 대조 불가(SKIP)")
    side_of = {str(c.get("title") or "").strip(): c.get("side") for c in skel["chapters"]}
    surf = plan_doc.side_surface()
    bad, checked = [], 0
    for ch in doc.chapters():
        name = ch["name"].strip()
        if name not in side_of:
            continue
        want = side_of[name]
        for b in plan_doc.bullets(doc.lines[ch["line"] + 1:ch["end"]], ch["line"] + 1):
            a = plan_doc.parse_actor_bullet(b["text"])
            if a is None:
                continue
            checked += 1
            got = (actors.get(a["surface"]) or {}).get("side")
            if got != want:
                bad.append((b["line"] + 1, a["surface"],
                            surf.get(str(got), str(got)), surf.get(str(want), str(want) or "역할 없음")))
    if not checked:
        return ("skeleton.actor_chapter_placement", "blocking", "FAIL",
                "주체 태그가 달린 행위 항목 0건 — 역할 배정을 판정할 재료가 없다. "
                "행위 항목이 주체 없이 쓰였거나 태그 표기가 선언과 갈렸다")
    if bad:
        return ("skeleton.actor_chapter_placement", "blocking", "FAIL",
                f"주체와 챕터 역할이 어긋난 항목 {len(bad)}건 / 검사 {checked}건 — "
                + " · ".join(f"{l}행 [{s}]({g}) → {w} 챕터" for l, s, g, w in bad[:5]))
    return ("skeleton.actor_chapter_placement", "blocking", "PASS",
            f"주체 태그 항목 {checked}건 전부 자기 역할 챕터에 있음")


# ---------------------------------------------------------------------------
# 검사 — 절차 갈래
# ---------------------------------------------------------------------------

def _real_lanes(doc) -> list:
    """이름이 비어 있는 렌더러 자리표시자를 제외하고 절차 갈래를 반환한다."""
    return [l for l in plan_doc.lane_sections(doc) if l["name"].strip()]


def check_lane_declared(doc) -> tuple:
    skel = plan_doc.document_skeleton()
    chaps = [c for c in (skel.get("chapters") or [])
             if "lanes" in [str(k) for k in (c.get("content") or [])]]
    if not chaps:
        return ("lane.declared", "blocking", "SKIP",
                "절차 갈래를 담는 챕터 선언 없음 — 대조 불가(SKIP)")
    if not plan_doc.lane_prefix():
        return ("lane.declared", "blocking", "SKIP",
                "procedure_lanes.render.section_prefix 선언 없음 — 갈래 절을 특정할 수 없음(SKIP)")
    idx = chapter_index(doc)
    lanes = _real_lanes(doc)
    empty, seen = [], 0
    for c in chaps:
        t = str(c.get("title") or "").strip()
        ch = idx.get(t)
        if ch is None:
            continue                      # 챕터 부재는 skeleton.role_chapters 의 몫
        seen += 1
        n = sum(1 for l in lanes if ch["line"] < l["head"]["line"] < ch["end"])
        if n == 0:
            empty.append(t)
    if not seen:
        return ("lane.declared", "blocking", "SKIP",
                f"갈래를 담는다고 선언된 챕터 {len(chaps)}건이 본문에 없음 — 대조 대상 없음(SKIP)")
    if empty:
        return ("lane.declared", "blocking", "FAIL",
                f"절차 갈래가 세워지지 않은 챕터 {len(empty)}건 — {' · '.join(empty)} — "
                "개시 조건이 다른 동작을 한 절차로 묶으면 담당자가 자기 갈래를 떼어 읽지 못한다")
    return ("lane.declared", "blocking", "PASS",
            f"갈래를 담는 챕터 {seen}건 전부 갈래 보유 (문서 전체 갈래 {len(lanes)}건)")


def check_lane_trigger(doc) -> tuple:
    lab = plan_doc.lane_trigger_label()
    if not lab:
        return ("lane.trigger_grounded", "blocking", "SKIP",
                "procedure_lanes.render.trigger_label 선언 없음 — 대조 불가(SKIP)")
    lanes = _real_lanes(doc)
    if not lanes:
        return ("lane.trigger_grounded", "blocking", "SKIP",
                "이름 붙은 갈래 0건 — 대조 대상 없음(SKIP)")
    bad = []
    for l in lanes:
        trg = l["trigger"]
        if not trg:
            bad.append((l["line"], l["name"], f"`{lab}:` 줄 없음"))
        elif plan_doc.UNFILLED_RE.search(trg) or not plan_doc.INLINE_CODE_RE.findall(trg):
            bad.append((l["line"], l["name"], "개시 조건에 근거 chunkId 없음"))
    if bad:
        return ("lane.trigger_grounded", "blocking", "FAIL",
                f"근거 없는 갈래 {len(bad)}건 / {len(lanes)}건 — "
                + " · ".join(f"{l}행 '{n}' {why}" for l, n, why in bad[:5]))
    return ("lane.trigger_grounded", "blocking", "PASS",
            f"갈래 {len(lanes)}건 전부 개시 조건과 근거 chunkId 보유")


def check_lane_steps(doc) -> tuple:
    cols = [str(c) for c in ((plan_doc.procedure_order().get("step_table") or {}).get("columns") or [])]
    if not cols:
        return ("lane.step_assignment", "blocking", "SKIP",
                "procedure_order.step_table.columns 선언 없음 — 단계 표를 특정할 수 없음(SKIP)")
    lanes = plan_doc.lane_sections(doc)
    spans = [(l["head"]["line"], l["head"]["end"]) for l in lanes if l["name"].strip()]
    steps = [t for t in plan_doc.tables(doc.lines) if [str(c) for c in t["columns"]] == cols]
    if not steps:
        return ("lane.step_assignment", "blocking", "SKIP",
                "단계 표 0건 — 대조 대상 없음(SKIP)")
    empty = [t["line"] + 1 for t in steps if not t["rows"]]
    if empty:
        return ("lane.step_assignment", "blocking", "FAIL",
                f"단계가 없는 표 {len(empty)}건 — " + " · ".join(map(str, empty)))
    orphan = [t["line"] + 1 for t in steps
              if not any(a < t["line"] < b for a, b in spans)]
    if orphan:
        return ("lane.step_assignment", "blocking", "FAIL",
                f"갈래에 속하지 않은 단계 표 {len(orphan)}건 — "
                + " · ".join(f"{l}행" for l in orphan[:5])
                + " — 갈래 밖 단계는 어느 개시 조건에서 도는지 알 수 없다")
    return ("lane.step_assignment", "blocking", "PASS",
            f"단계 표 {len(steps)}건 전부 갈래 {len(spans)}건 안에 귀속")


def check_lane_step_means(doc) -> tuple:
    """단계 표의 교환 수단이 선언된 표기 집합에 속하는지 검사한다.

    대안 구분자로 연결한 표기는 각각 확인한다. 교환이 없는 단계의 전용 표기는
    상대 구분자가 있는 단계에서 허용하지 않는다. 표기와 구분자는 선언에서 읽는다.
    """
    cid = "lane.step_means_declared"
    tbl = (plan_doc.procedure_order().get("step_table") or {})
    cols = [str(c) for c in (tbl.get("columns") or [])]
    means_col = plan_doc.step_column("means")
    actors_col = plan_doc.step_column("actors")
    absent = plan_doc.means_absent_surface()
    sep = plan_doc.actors_peer_separator()
    alt = plan_doc.means_alternation_separator()
    surfaces = set(plan_doc.exchange_means_surfaces().values())
    if not cols or not means_col or not actors_col:
        return (cid, "blocking", "SKIP",
                "procedure_order.step_table 의 열·역할 선언 없음 — 대조 불가(SKIP)")
    if not surfaces:
        return (cid, "blocking", "FAIL",
                "audience_vocabulary.exchange_means_surface 선언 부재 — 대조할 표기 집합이 "
                "없으면 이 열은 무엇을 적어도 통과한다")
    if not absent or not sep or not alt:
        return (cid, "blocking", "FAIL",
                "procedure_order.step_table 의 means_absent_surface · actors_peer_separator · "
                "means_alternation_separator 선언 부재 — 오간 것이 없는 단계와 분류를 빠뜨린 단계가 한 모양으로 적히면 "
                "뒤쪽이 이 검사를 빠져나간다")
    steps = [t for t in plan_doc.tables(doc.lines) if [str(c) for c in t["columns"]] == cols]
    if not steps:
        return (cid, "blocking", "SKIP", "단계 표 0건 — 대조 대상 없음(SKIP)")
    if any(not t["rows"] for t in steps):
        return (cid, "blocking", "FAIL", "단계가 없는 표는 교환 수단을 판정할 수 없음")
    bad, hidden, seen, n_absent = [], [], 0, 0
    for t in steps:
        for r in t["rows"]:
            cell = plan_doc.cell(t, r, means_col).strip()
            who = plan_doc.cell(t, r, actors_col)
            seen += 1
            if cell == absent:
                n_absent += 1
                if sep in who:
                    hidden.append((t["line"] + 1, " ".join(who.split())))
                continue
            # 규격이 대안으로 적은 단계는 수단이 여럿이다. 이어 붙은 표기를 통째로 대조하면
            # 대안을 적은 칸이 전부 '선언 밖' 으로 잡히므로, 선언된 구분자로 갈라 각각 본다.
            parts = [x.strip() for x in cell.split(alt)] if alt in cell else [cell]
            out = [x for x in parts if x not in surfaces]
            if out:
                # 칸을 비운 것과 선언 밖 표기를 적은 것은 고칠 곳이 다르다. 앞엣것은
                # 단계가 무엇을 주고받는지 아직 정해지지 않은 것이고, 뒤엣것은 정해 놓고
                # 선언과 다른 이름으로 적은 것이다. 한 문장으로 묶으면 오진이 된다.
                blank = (not cell) or cell == "-" or bool(plan_doc.UNFILLED_RE.search(cell))
                bad.append((t["line"] + 1, (out[0] or "(빈칸)"), blank))
    if bad:
        unfilled = [(l, c) for l, c, b in bad if b]
        offname = [(l, c) for l, c, b in bad if not b]
        parts_msg = []
        if unfilled:
            parts_msg.append(f"교환 수단 칸이 비어 있는 단계 {len(unfilled)}건 — "
                             + " · ".join(f"{l}행" for l, _ in unfilled[:5])
                             + " (무엇이 오가는지 아직 정해지지 않았다)")
        if offname:
            parts_msg.append(f"선언 밖 표기로 적은 단계 {len(offname)}건 — "
                             + " · ".join(f"{l}행 '{c[:18]}'" for l, c in offname[:5]))
        return (cid, "blocking", "FAIL",
                f"교환 수단이 선언과 맞지 않는 단계 {len(bad)}건 / 단계 {seen}건 — "
                + " / ".join(parts_msg)
                + f" — 선언된 표기 {len(surfaces)}종 안에서만 적는다")
    if hidden:
        return (cid, "blocking", "FAIL",
                f"상대가 있는데 '{absent}' 로 적힌 단계 {len(hidden)}건 / 단계 {seen}건 — "
                + " · ".join(f"{l}행 '{w[:24]}'" for l, w in hidden[:5])
                + " — 주고받은 것이 있는 단계는 그 수단을 이름으로 적는다")
    return (cid, "blocking", "PASS",
            f"단계 {seen}건 전부 선언된 교환 수단 표기 {len(surfaces)}종 안 "
            f"(오간 것 없는 단계 {n_absent}건은 '{absent}', 상대 있는 단계에는 쓰이지 않음) — "
            "절차와 제어 수단이 한 줄에서 대조된다")


# ---------------------------------------------------------------------------
# 검사 — release 분리
# ---------------------------------------------------------------------------

def _action_blocks(doc) -> list:
    """축 소절마다의 '해야 하는 동작' 블록. release 묶음은 이 블록 안에서만 렌더된다."""
    label = plan_doc.item_label("normative_actor_rules")
    out = []
    if not label:
        return out
    for s in axis_heads(doc):
        blk = plan_doc.item_block(doc, s, label)
        if blk is not None:
            out.append((s, blk))
    return out


def _groups(doc, blk) -> list:
    """블록 안의 release 묶음 헤딩 — (헤딩, 파싱 결과) 문서 순서."""
    out = []
    for h in doc.children(blk, level=blk["level"] + 1):
        g = plan_doc.parse_release_heading(h["title"])
        if g is not None:
            out.append((h, g))
    return out


def check_release_split(doc, evidence=None) -> tuple:
    if not plan_doc.release_label_res() or not plan_doc.release_infix_res():
        return ("release.split_required", "blocking", "SKIP",
                "release_attribution.label_surface / chunk_infix 선언 없음 — 대조 불가(SKIP)")
    blocks = _action_blocks(doc)
    if not blocks:
        return ("release.split_required", "blocking", "SKIP",
                f"'{plan_doc.item_label('normative_actor_rules')}' 블록 0건 — 대조 대상 없음(SKIP)")
    bad = []
    for s, blk in blocks:
        rels = plan_doc.releases_cited("\n".join(blk["body"]))
        if evidence is not None:
            rels |= evidence.cited("\n".join(blk["body"]))
        if len(rels) >= 2 and not _groups(doc, blk):
            bad.append((blk["line"] + 1, s.get("axis_id") or s["title"], sorted(rels)))
    if bad:
        return ("release.split_required", "blocking", "FAIL",
                f"두 release 이상을 인용하면서 묶음이 갈리지 않은 블록 {len(bad)}건 — "
                + " · ".join(f"{l}행 `{a}` {r}" for l, a, r in bad[:5])
                + " — 섞여 있으면 어느 동작이 어느 release 의 것인지 독자가 갈라낼 수 없다")
    return ("release.split_required", "blocking", "PASS",
            f"행위 블록 {len(blocks)}건 — 다중 release 인용 블록 전부 묶음 분리됨")


def check_release_order(doc) -> tuple:
    if not plan_doc.release_label_res():
        return ("release.base_then_delta", "blocking", "SKIP",
                "release_attribution.label_surface 선언 없음 — 대조 불가(SKIP)")
    blocks = _action_blocks(doc)
    seen, bad = 0, []
    for s, blk in blocks:
        gs = _groups(doc, blk)
        kinds = [g["kind"] for _, g in gs]
        if not gs or not any(k in ("base", "delta") for k in kinds):
            continue
        seen += 1
        aid = s.get("axis_id") or s["title"]
        bases = [(h, g) for h, g in gs if g["kind"] == "base"]
        if len(bases) != 1:
            bad.append((blk["line"] + 1, aid, f"기본 묶음 {len(bases)}건(정확히 1건이어야 함)"))
            continue
        bh, bg = bases[0]
        brel = plan_doc.release_sort_key(bg.get("release"))
        others = [plan_doc.release_sort_key(g.get("release")) for _, g in gs
                  if g["kind"] in ("base", "delta")]
        if brel != min(others):
            bad.append((blk["line"] + 1, aid, f"기본 묶음이 최저 release 가 아님({bg.get('release')})"))
            continue
        for h, g in gs:
            if g["kind"] == "delta" and plan_doc.release_sort_key(g.get("base")) != brel:
                bad.append((h["line"] + 1, aid,
                            f"delta 묶음이 지목한 기준 release({g.get('base')}) ≠ 기본 묶음({bg.get('release')})"))
        order = [(0 if g["kind"] == "base" else (1 if g["kind"] == "delta" else 2),
                  plan_doc.release_sort_key(g.get("release"))) for _, g in gs]
        if order != sorted(order):
            bad.append((blk["line"] + 1, aid, "기본 → delta → 미확정 순서가 아님"))
    if not seen:
        return ("release.base_then_delta", "blocking", "SKIP",
                "release 묶음이 갈린 행위 블록 0건 — 대조 대상 없음(SKIP)")
    if bad:
        return ("release.base_then_delta", "blocking", "FAIL",
                f"묶음 구성이 어긋난 블록 {len(bad)}건 / {seen}건 — "
                + " · ".join(f"{l}행 `{a}` {w}" for l, a, w in bad[:5]))
    return ("release.base_then_delta", "blocking", "PASS",
            f"묶음이 갈린 블록 {seen}건 전부 기본 1건 → 그 대비 delta 순서")


def _identifier_releases(text: str) -> set:
    """인용한 식별자의 등록된 최소 release 집합을 반환한다. 등록부를 읽지 못하면 빈 집합이다."""
    try:
        if not release_registry.index():
            return set()
    except (ValueError, OSError, urllib.error.URLError):
        return set()
    out = set()
    for tok in plan_doc.INLINE_CODE_RE.findall(str(text)):
        need = release_registry.min_release(str(tok).strip())
        if need is not None:
            out.add(need)
    return out


def check_release_untagged(doc, evidence=None) -> tuple:
    if not plan_doc.release_infix_res() or not plan_doc.release_label_res():
        return ("release.untagged_claim", "blocking", "SKIP",
                "release_attribution.chunk_infix / label_surface 선언 없음 — 대조 불가(SKIP)")
    seen, bad = 0, []
    for s, blk in _action_blocks(doc):
        aid = s.get("axis_id") or s["title"]
        for h, g in _groups(doc, blk):
            if g["kind"] not in ("base", "delta"):
                continue                  # base·delta 이외의 묶음은 특정 release 귀속 검사에서 제외한다
            seen += 1
            want = plan_doc.release_sort_key(g.get("release"))
            body = "\n".join(h["body"])
            cited = {plan_doc.release_sort_key(r) for r in plan_doc.releases_cited(body)}
            # chunkId에 release 접미사가 없어도 인용한 식별자의 등록된 최소 release를 대조한다.
            # RAN1 절 청크처럼 식별자 키에 release가 없는 컬렉션도 이 경로로 검사한다.
            cited |= _identifier_releases(body)
            if evidence is not None:
                cited |= evidence.cited(body)
            if want not in cited:
                bad.append((h["line"] + 1, aid, str(g.get("release"))))
    if evidence is not None and evidence.errors:
        return ("release.untagged_claim", "blocking", "FAIL",
                "현재 원문 판본 결속 실패 — " + " · ".join(
                    f"{cid}: {why}" for cid, why in list(evidence.errors.items())[:5]))
    if not seen:
        return ("release.untagged_claim", "blocking", "SKIP",
                "release 를 주장하는 묶음 0건 — 대조 대상 없음(SKIP)")
    if bad:
        return ("release.untagged_claim", "blocking", "FAIL",
                f"자기 release 근거 없이 release 를 주장한 묶음 {len(bad)}건 / {seen}건 — "
                + " · ".join(f"{l}행 `{a}` {r}" for l, a, r in bad[:5])
                + " — 접사 없는 chunkId 는 'release 무관' 이 아니라 '귀속 미확정' 이다")
    return ("release.untagged_claim", "blocking", "PASS",
            f"release 주장 묶음 {seen}건 전부 같은 release 근거를 인용 (접사·식별자 이름·원문 판본)")


def _group_rows(doc) -> list:
    """(축 id, 묶음 헤딩, 파싱 결과, 항목 줄) — release 를 주장하는 묶음의 행 전량."""
    out = []
    for s_, blk in _action_blocks(doc):
        aid = s_.get("axis_id") or s_["title"]
        for h, g in _groups(doc, blk):
            if g["kind"] not in ("base", "delta"):
                continue          # base·delta 이외의 묶음은 특정 release 귀속 검사에서 제외한다
            for b in plan_doc.bullets(h["body"], offset=h["line"] + 1):
                out.append((aid, h, g, b))
    return out


def check_release_row_evidence(doc, evidence=None) -> tuple:
    """각 행의 근거 release 집합에 해당 행이 속한 release 묶음이 포함되는지 검사한다.

    본문의 release 접미사에서 얻은 집합에 evidence가 제공하는 cited 집합을 합친다.
    집합이 빈 행은 제외하고, 묶음의 release가 없는 행을 FAIL로 보고한다. 필요한
    표기 선언이나 대조할 행이 없으면 SKIP이다."""
    cid = "release.row_own_evidence"
    if not plan_doc.release_infix_res() or not plan_doc.release_label_res():
        return (cid, "blocking", "SKIP",
                "release_attribution.chunk_infix / label_surface 선언 없음 — 대조 불가(SKIP)")
    seen, bad = 0, []
    for aid, _h, g, b in _group_rows(doc):
        cited = {plan_doc.release_sort_key(r) for r in plan_doc.releases_cited(b["text"])}
        if evidence is not None:
            cited |= evidence.cited(b["text"])
        if not cited:
            continue              # 접사 없는 근거만 든 행은 이 자리에서 판정 대상이 아니다
        seen += 1
        want = plan_doc.release_sort_key(g.get("release"))
        if want not in cited:
            bad.append((b["line"] + 1, aid, str(g.get("release")), sorted(cited)))
    if not seen:
        return (cid, "blocking", "SKIP",
                "release 접사 근거를 든 행 0건 — 대조 대상 없음(SKIP)")
    if bad:
        return (cid, "blocking", "FAIL",
                f"자기 묶음의 release 근거 없이 그 묶음에 실린 행 {len(bad)}건 / {seen}건 — "
                + " · ".join(f"{l}행 `{a}` 묶음 {r} ↔ 근거 {c}" for l, a, r, c in bad[:5])
                + " — 묶음이 두 release 를 함께 인용하면 묶음 단위 검사로는 이 어긋남이 보이지 않는다")
    return (cid, "blocking", "PASS",
            f"release 접사 근거를 든 행 {seen}건 전부 자기 묶음과 같은 release 근거를 인용")


def check_release_row_identifier(doc) -> tuple:
    """각 행의 식별자에 등록된 최소 release와 해당 release 묶음을 비교한다.

    ASN.1 IE·단말 능력 등 corpus 식별자의 최소 release를 등록부에서 읽는다.
    chunkId에 release 접미사가 없는 행도 등록된 식별자를 인용하면 검사한다.
    """
    cid = "release.row_identifier_release"
    if not plan_doc.release_label_res():
        return (cid, "blocking", "SKIP",
                "release_attribution.label_surface 선언 없음 — 대조 불가(SKIP)")
    try:
        idx = release_registry.index()
    except (ValueError, OSError, urllib.error.URLError) as e:
        return (cid, "blocking", "SKIP", f"식별자 registry 를 세우지 못함 — 대조 불가(SKIP): {e}")
    if not idx:
        return (cid, "blocking", "SKIP", "식별자 registry 0종 — 대조 불가(SKIP)")
    seen, judged, bad = 0, 0, []
    for aid, _h, g, b in _group_rows(doc):
        seen += 1
        want = plan_doc.release_sort_key(g.get("release"))
        for tok in plan_doc.INLINE_CODE_RE.findall(b["text"]):
            tok = str(tok).strip()
            if not tok or plan_doc.releases_cited(f"`{tok}`"):
                continue          # chunkId 인용은 위 행(row_own_evidence)의 소관이다
            need = release_registry.min_release(tok)
            if need is None:
                continue
            judged += 1
            if need > want:
                bad.append((b["line"] + 1, aid, tok, need, str(g.get("release"))))
    if not judged:
        return (cid, "blocking", "SKIP",
                f"release 를 주장하는 행 {seen}건 중 registry 가 아는 식별자를 든 행 0건 — 대조 대상 없음(SKIP)")
    if bad:
        return (cid, "blocking", "FAIL",
                f"corpus 이름이 요구하는 release 보다 낮은 묶음에 실린 식별자 {len(bad)}건 / 판정 {judged}건 — "
                + " · ".join(f"{l}행 `{a}` `{t}` → Rel-{n} 인데 묶음은 {r}" for l, a, t, n, r in bad[:5])
                + " — 이름에 실린 접미사가 release 근거이며, 그 이름을 말하는 행은 그 release 묶음에 선다")
    return (cid, "blocking", "PASS",
            f"묶음에 실린 식별자 {judged}건 전부 corpus 이름이 요구하는 release 이상 묶음에 있다"
            f" (registry 이름 {len(idx)}종 기준, release 주장 행 {seen}건)")


def check_release_row_unadjudicated(doc, evidence=None) -> tuple:
    """release 묶음의 행 중 근거·식별자로 release를 대조할 수 없는 행을 집계한다.

    release 접미사 또는 evidence.cited가 있는 행, registry에서 최소 release를 찾을 수
    있는 식별자를 인용한 행을 각각 센다. 어느 조건에도 해당하지 않는 행은 advisory
    FAIL이다. 표기 선언이나 registry를 읽을 수 없으면 SKIP이며 대상 행이 없으면 PASS다."""
    cid = "release.row_unadjudicated"
    if not plan_doc.release_infix_res() or not plan_doc.release_label_res():
        return (cid, "advisory", "SKIP",
                "release_attribution.chunk_infix / label_surface 선언 없음 — 대조 불가(SKIP)")
    try:
        idx = release_registry.index()
    except (ValueError, OSError, urllib.error.URLError) as e:
        return (cid, "advisory", "SKIP", f"식별자 registry 를 세우지 못함 — 대조 불가(SKIP): {e}")
    if not idx:
        return (cid, "advisory", "SKIP", "식별자 registry 0종 — 대조 불가(SKIP)")
    seen, by_infix, by_name, mute = 0, 0, 0, []
    for aid, _h, g, b in _group_rows(doc):
        seen += 1
        if plan_doc.releases_cited(b["text"]):
            by_infix += 1
            continue
        if evidence is not None and evidence.cited(b["text"]):
            by_infix += 1
            continue
        named = False
        for tok in plan_doc.INLINE_CODE_RE.findall(b["text"]):
            tok = str(tok).strip()
            if tok and release_registry.min_release(tok) is not None:
                named = True
                break
        if named:
            by_name += 1
        else:
            mute.append((b["line"] + 1, aid, str(g.get("release"))))
    if not seen:
        return (cid, "advisory", "PASS",
                "release 를 주장하는 행 0건 — 판정 대상이 없다(대상 없음을 밝힘)")
    if mute:
        return (cid, "advisory", "FAIL",
                f"release 를 주장하면서 어느 release 검사에도 걸리지 않는 행 {len(mute)}건 / {seen}건 "
                f"(접사 근거 {by_infix}건 · 이름으로 닫힘 {by_name}건) — "
                + " · ".join(f"{l}행 `{a}` 묶음 {r}" for l, a, r in mute[:5])
                + " — 두 검사의 PASS 는 이 행들을 보고 낸 것이 아니므로, 세지 않으면 침묵이 통과로 읽힌다")
    return (cid, "advisory", "PASS",
            f"release 를 주장하는 행 {seen}건 전부 한쪽 이상으로 판정된다 "
            f"(접사 근거 {by_infix}건 · 이름으로 닫힘 {by_name}건)")

def check_release_inline_label(doc) -> tuple:
    """산문·표 셀의 release 라벨을 같은 행의 식별자별 최소 release와 대조한다.

    식별자 뒤에서 다음 식별자 앞까지의 라벨을 사용한다. 식별자가 하나뿐인
    행에서는 식별자 위치에 라벨이 없을 때 release 전용 셀의 값을 사용한다.
    """
    cid = "release.inline_label_identifier"
    lab_re = plan_doc.inline_release_label_re()
    if lab_re is None:
        return (cid, "blocking", "SKIP",
                "release_attribution.inline_release_label 선언 없음 — 대조 불가(SKIP)")
    try:
        idx = release_registry.index()
    except (ValueError, OSError, urllib.error.URLError) as e:
        return (cid, "blocking", "SKIP", f"식별자 registry 를 세우지 못함 — 대조 불가(SKIP): {e}")
    if not idx:
        return (cid, "blocking", "SKIP", "식별자 registry 0종 — 대조 불가(SKIP)")
    judged, bad = 0, []
    for i, ln in enumerate(doc.lines):
        if doc.code[i]:
            continue
        # A label attached to a later identifier cannot validate an earlier one.
        # Split table cells first; within a cell each identifier owns the prose up
        # to the next identifier. Only explicitly attached labels are judged.
        for cell in ln.split("|"):
            tokens = list(plan_doc.INLINE_CODE_RE.finditer(cell))
            for j, match in enumerate(tokens):
                tok = match.group(1).strip()
                need = release_registry.min_release(tok)
                if need is None:
                    continue
                end = tokens[j + 1].start() if j + 1 < len(tokens) else len(cell)
                labels = [int(m.group(1)) for m in lab_re.finditer(cell[match.end():end])]
                if not labels and len(plan_doc.INLINE_CODE_RE.findall(ln)) == 1:
                    # A dedicated table release column has an unambiguous owner
                    # when this row names exactly one identifier.
                    labels = [int(m.group(1)) for m in lab_re.finditer(plan_doc.strip_inline_code(ln))]
                if not labels:
                    continue  # No label is attached to this identifier.
                judged += 1
                if need > max(labels):
                    bad.append((i + 1, tok, need, max(labels)))
    if not judged:
        return (cid, "blocking", "SKIP",
                "release 라벨과 registry 가 아는 식별자가 함께 선 줄 0건 — 대조 대상 없음(SKIP)")
    if bad:
        return (cid, "blocking", "FAIL",
                f"라벨이 식별자가 요구하는 release 보다 낮은 줄 {len(bad)}건 / 판정 {judged}건 — "
                + " · ".join(f"{l}행 `{t}` → Rel-{n} 인데 라벨은 R{g}" for l, t, n, g in bad[:5])
                + " — 헤딩 밖에 손으로 적은 라벨도 같은 귀속 주장이며 같은 자리에서 판정된다")
    return (cid, "blocking", "PASS",
            f"release 라벨과 식별자가 함께 선 줄 {judged}건 전부 라벨이 식별자가 요구하는 release 이상")


# ---------------------------------------------------------------------------
# 검사 — 섹션 분할 읽기 뷰
# ---------------------------------------------------------------------------
#
# 분할 문서가 본문의 내용을 유지하는지 plan_split.verify로 확인한다.
# UTF-8로 읽고 개행을 정규화한 텍스트를 재결합해 비교하며 원본 파일 바이트의 동일성은 검사하지 않는다.

# ---------------------------------------------------------------------------
# 검사 — 제어 아티팩트 표가 독자에게 지는 계약
# ---------------------------------------------------------------------------

def check_artifact_unmapped(doc) -> tuple:
    """아티팩트 표의 대응 칸이 비어 있으면 FAIL을 반환한다.

    대응을 찾지 못한 상태는 선언된 부재 표기로 작성하도록 요구한다."""
    name = "artifact.unmapped_stated"
    states = plan_doc.artifact_unmapped_states()
    kinds = plan_doc.artifact_kinds()
    if not states or not kinds:
        return (name, "blocking", "SKIP",
                "control_artifact_map.unmapped_axes / artifact_kinds 선언 없음(SKIP)")
    entries = plan_doc.artifact_tables(doc)
    if not entries:
        return (name, "blocking", "SKIP", "제어 아티팩트 표 0건 — 검사 대상 없음(SKIP)")
    tb = plan_doc.control_artifact_map().get("table") or {}
    num_c = str(tb.get("number_column") or "")
    ev_c = str(tb.get("evidence_column") or "")
    cols = {str(k.get("column")) for k in kinds.values()} | ({ev_c} if ev_c else set())
    blank, cells = [], 0
    for e in entries:
        t = e["table"]
        present = [c for c in (str(x) for x in t["columns"]) if c in cols]
        for r in t["rows"]:
            m = plan_doc.row_map(t, r)
            for c in present:
                cells += 1
                if not str(m.get(c, "")).strip():
                    blank.append((t["line"], str(m.get(num_c, "")).strip(), c))
    surf = " · ".join(sorted({sid for sid, _c, _rx, _n in plan_doc.artifact_unmapped_patterns()}))
    if blank:
        return (name, "blocking", "FAIL",
                f"빈칸으로 남은 대응 칸 {len(blank)}건 / {cells}건 — "
                + " · ".join(f"{l}행 #{n} [{c}]" for l, n, c in blank[:5])
                + f" — 싣지 못한 자리는 선언된 상태({surf})의 축으로 적는다"
                  "(빈칸은 없는 자리와 갈리지 않는다)")
    return (name, "blocking", "PASS",
            f"표 {len(entries)}건의 대응 칸 {cells}건 전부 표기 보유(빈 자리 상태 {surf} 포함)")


DEFINITION_SITES_NAME = "step5_definition_sites.json"


def _definition_registry(case_dir: Path, *, case_log=None) -> tuple:
    """케이스 로그에 연결된 정의 위치 등록부와 읽기 실패 사유를 반환한다.

    step5_definition_sites.json의 형식을 검증한 뒤 artifact_registry를 읽는다.
    """
    log = release_registry.read_case_log(case_dir) if case_log is None else case_log
    cid = log.get("case_id", "")
    if not cid:
        return {}, "retrieval_log.json 에 case_id 가 없어 정의 자리 등록부를 찾지 못했다"
    path = planning_common.log_dir_ro(cid) / DEFINITION_SITES_NAME
    doc = _load_document(path, optional=True)
    if doc is None:
        return {}, f"정의 자리 등록부가 케이스 로그에 없다 ({path})"
    raw = json.loads(doc.text)
    if not isinstance(raw, dict):
        raise ValueError("정의 자리 등록부의 최상위 값은 객체여야 함")
    identifiers = raw.get("identifiers", [])
    if not isinstance(identifiers, list):
        raise ValueError("정의 자리 등록부의 identifiers는 배열이어야 함")
    for item in identifiers:
        if not isinstance(item, dict):
            raise ValueError("정의 자리 등록부의 항목은 객체여야 함")
        if not isinstance(item.get("sites", {}), dict) or not isinstance(item.get("via", {}), dict):
            raise ValueError("정의 자리 등록부의 sites와 via는 객체여야 함")
        for hits in item.get("sites", {}).values():
            if (not isinstance(hits, list) or any(not isinstance(hit, dict) for hit in hits)
                    or any("chunkId" in hit and not isinstance(hit["chunkId"], str) for hit in hits)):
                raise ValueError("정의 자리 등록부의 sites 값은 청크 객체 배열이어야 함")
    reg = plan_doc.artifact_registry(raw)
    return (reg, "") if reg else ({}, "정의 자리 등록부가 비었다")


def _retired_absence_surface(cell: str) -> str:
    """현행 형식과 다른 부재 표기이면 사유를 반환하고 그 외에는 빈 문자열을 반환한다.

    선언된 부재 축으로 시작하지만 현행 형식과 일치하지 않는 표기를 구분한다.
    축과 대상 형식은 선언에서 읽으며 현행 형식은 먼저 제외한다."""
    text = re.sub(r"\s+", " ", str(cell or "")).strip()
    if not text:
        return ""
    cols = [str(k.get("column")) for k in plan_doc.artifact_kinds().values() if k.get("column")]
    cols.append(str((plan_doc.control_artifact_map().get("table") or {}).get("evidence_column") or ""))
    for col in sorted({c for c in cols if c}):
        if plan_doc.artifact_unmapped_read(col, text)[0]:
            return ""
    for aid, surf in (plan_doc.absence_axes() or {}).items():
        s = re.sub(r"\s+", " ", str(surf or "")).strip()
        if s and text.startswith(s):
            return (f"축 `{aid}`")
    return ""


def check_artifact_unmapped_axis(case_dir: Path, doc, *, case_log=None) -> tuple:
    """부재 표기, 상태 선언, 정의 위치 등록부의 이름을 대조한다.

    선언 밖 표기와 이전 표기를 구분해 보고한다. 이름을 요구하는 상태는 해당 이름이
    종류별 등록부에 있는지 확인한다. 이름을 요구하지 않는 상태에서는 표의 단계 문장에
    같은 종류의 등록부 이름이 등장하면 불일치로 보고한다. 단계 문장에서 이름을 찾지
    못한 경우에는 전체 서술의 부재까지 판정하지 않는다.
    """
    name = "artifact.unmapped_axis_grounded"
    states = plan_doc.artifact_unmapped_states()
    kinds = plan_doc.artifact_kinds()
    if not states or not kinds:
        return (name, "blocking", "SKIP",
                "control_artifact_map.unmapped_axes / artifact_kinds 선언 없음(SKIP)")
    entries = plan_doc.artifact_tables(doc)
    if not entries:
        return (name, "blocking", "SKIP", "제어 아티팩트 표 0건 — 검사 대상 없음(SKIP)")
    try:
        reg, why = _definition_registry(case_dir, case_log=case_log)
    except (OSError, ValueError) as exc:
        return (name, "blocking", "FAIL", f"정의 자리 등록부 입력 오류: {exc}")
    if not reg:
        return (name, "blocking", "SKIP", f"{why} — 되짚지 못한 것은 통과가 아니다(SKIP)")
    tb = plan_doc.control_artifact_map().get("table") or {}
    num_c, step_c = str(tb.get("number_column") or ""), str(tb.get("step_column") or "")
    ev_c = str(tb.get("evidence_column") or "")
    by_col = {str(k.get("column")): kid for kid, k in kinds.items()}
    suf = plan_doc.artifact_suffix_re()
    outside, unnamed, unknown, miscast, seen = [], [], [], [], 0
    retired = []          # 부재 축 접두사는 있으나 현행 표기 형식과 일치하지 않는 칸
    looked = 0            # 선언된 상태로 해석한 칸 수와 별도로 검사한 전체 칸 수를 센다
    for e in entries:
        t = e["table"]
        present = [c for c in (str(x) for x in t["columns"])
                   if c in by_col or c == ev_c]
        for r in t["rows"]:
            m = plan_doc.row_map(t, r)
            num, sent = str(m.get(num_c, "")).strip(), str(m.get(step_c, ""))
            for col in present:
                cell = str(m.get(col, "")).strip()
                if not cell:
                    continue                      # 빈칸은 artifact.unmapped_stated 가 맡는다
                looked += 1
                for cell in plan_doc.artifact_cell_parts(cell):
                    sid, names = plan_doc.artifact_unmapped_read(col, cell)
                    if not sid:
                        if not plan_doc.INLINE_CODE_RE.search(cell):
                            why = _retired_absence_surface(cell)
                            (retired if why else outside).append(
                                (t["line"], num, col, cell if not why else f"{cell} [{why}]"))
                        continue
                    seen += 1
                    if col not in by_col:
                        continue          # 인용 칸의 축은 종류 칸들이 정한다 — 여기선 표기만 본다
                    kind = by_col[col]
                    if any(str(x.get("id")) == sid and "{names}" in str(x.get("object_form"))
                           for x in states):
                        if not names:
                            unnamed.append((t["line"], num, col))
                            continue
                        bad = [n for n in names if suf.sub("", n) not in (reg.get(kind) or {})]
                        if bad:
                            unknown.append((t["line"], num, col, bad[:2]))
                        continue
                    hit = plan_doc.artifact_spans(list(reg.get(kind) or {}), kind, sent)
                    if hit:
                        miscast.append((t["line"], num, col, sorted(hit)[:2]))
    bad = len(outside) + len(retired) + len(unnamed) + len(unknown) + len(miscast)
    if bad:
        parts = []
        if retired:
            parts.append(f"현행 형식과 일치하지 않는 부재 표기 {len(retired)}건 — 선언된 부재 축 "
                         "표기로 시작하지만 현재 형식에는 없다. 산출물 표기와 현행 선언을 "
                         "대조하고 필요하면 산출물을 재생성한다 ("
                         + " · ".join(f"{l}행 #{n} [{c}] {v[:44]}" for l, n, c, v in retired[:3])
                         + ")")
        if outside:
            parts.append(f"선언 밖 문구 {len(outside)}건 ("
                         + " · ".join(f"{l}행 #{n} [{c}] {v[:24]}" for l, n, c, v in outside[:3])
                         + ")")
        if unnamed:
            parts.append(f"무엇을 못 찾았는지 이름을 들지 않은 칸 {len(unnamed)}건 ("
                         + " · ".join(f"{l}행 #{n} [{c}]" for l, n, c in unnamed[:3]) + ")")
        if unknown:
            parts.append(f"등록부에 없는 이름을 든 칸 {len(unknown)}건 ("
                         + " · ".join(f"{l}행 #{n} [{c}] {b}" for l, n, c, b in unknown[:3]) + ")")
        if miscast:
            parts.append(f"단계 서술이 부르는데 성립하지 않는다고 적은 칸 {len(miscast)}건 ("
                         + " · ".join(f"{l}행 #{n} [{c}] {b}" for l, n, c, b in miscast[:3]) + ")")
        return (name, "blocking", "FAIL",
                f"살핀 칸 {looked}건 중 축이 서지 못한 자리 {bad}건"
                f"(그중 선언된 상태로 되읽힌 칸 {seen}건) — " + " · ".join(parts)
                + " — 틀린 축은 빈 칸보다 나쁘다(독자를 없는 것을 찾으러 보낸다)")
    return (name, "blocking", "PASS" if seen else "SKIP",
            f"빈 자리 칸 {seen}건 전부 선언된 상태로 서고, 못 찾았다고 적은 칸은 등록부에 실재하는 "
            f"이름을 들며, 성립하지 않는다고 적은 칸의 단계 서술은 그 종류를 부르지 않는다"
            if seen else "빈 자리 칸 0건 — 대조 대상 0건은 통과가 아니다(SKIP)")


def check_artifact_coverage(doc) -> tuple:
    """각 아티팩트 표의 전체 단계 수와 하나 이상 대응이 있는 단계 수를 선언 수치와 비교한다.

    어느 아티팩트 종류 열이든 비어 있지 않고 부재 표기가 아닌 칸이 있으면 해당 단계를
    대응 확보 1건으로 센다. 종류별 개수를 따로 세지 않는다. 표 뒤의 첫 coverage_form
    표기와 두 수를 비교하며, 빈 표·표기 누락·수치 불일치는 FAIL이다."""
    name = "artifact.coverage_stated"
    rx = plan_doc.artifact_coverage_re()
    kinds = plan_doc.artifact_kinds()
    if rx is None or not kinds or not plan_doc.artifact_unmapped_states():
        return (name, "blocking", "SKIP",
                "control_artifact_map.render.coverage_form / unmapped_axes 선언 없음(SKIP)")
    entries = plan_doc.artifact_tables(doc)
    if not entries:
        return (name, "blocking", "SKIP", "제어 아티팩트 표 0건 — 검사 대상 없음(SKIP)")
    by_col = {str(k.get("column")): kid for kid, k in kinds.items()}
    missing, wrong, ok = [], [], 0
    for e in entries:
        t = e["table"]
        if not t["rows"]:
            return (name, "blocking", "FAIL", "단계가 없는 제어 아티팩트 표")
        present = [c for c in (str(x) for x in t["columns"]) if c in by_col]
        total = len(t["rows"])
        covered = 0
        for r in t["rows"]:
            m = plan_doc.row_map(t, r)
            if any(plan_doc.artifact_grounded_names(c, m.get(c, ""))
                   for c in present):
                covered += 1
        body, off = e["lane"]["head"]["body"], e["lane"]["head"]["line"] + 1
        found = None
        for i, ln in enumerate(body):
            if doc.code[i + off]:
                continue
            m = rx.search(ln)
            if m and i + off > t["line"]:
                try:
                    found = (i + off, int(m.group("steps")), int(m.group("covered")))
                except ValueError:
                    return (name, "blocking", "FAIL", "대응 확보 수치를 정수로 읽을 수 없음")
                break
        if found is None:
            missing.append((t["line"], e["lane"]["name"]))
        elif (found[1], found[2]) != (total, covered):
            wrong.append((found[0], e["lane"]["name"], found[1], found[2], total, covered))
        else:
            ok += 1
    if missing:
        return (name, "blocking", "FAIL",
                f"대응 확보를 적지 않은 갈래 {len(missing)}건 / {len(entries)}건 — "
                + " · ".join(f"{l}행 `{n}`" for l, n in missing[:5])
                + " — 적지 않으면 전량 공란인 표도 표가 섰다는 사실로 읽힌다")
    if wrong:
        return (name, "blocking", "FAIL",
                f"적힌 대응 확보가 표와 어긋난 갈래 {len(wrong)}건 / {len(entries)}건 — "
                + " · ".join(f"{l}행 `{n}` 적힘 {a}/{b} ← 실측 {c}/{d}"
                             for l, n, a, b, c, d in wrong[:5])
                + " — 수는 표에서 다시 센다")
    return (name, "blocking", "PASS",
            f"제어 아티팩트 표 {ok}건 전부 대응 확보를 적었고 그 수가 표 실측과 일치")


def check_parts(case_dir: Path) -> list:
    """분할 문서의 파일 목록·정규화한 텍스트 재결합·색인을 각각 검사한 3행을 반환한다."""
    res = plan_split.verify(case_dir)
    return [("parts.present", "blocking", *res["present"]),
            ("parts.byte_identical", "blocking", *res["byte_identical"]),
            ("parts.index_current", "blocking", *res["index_current"])]


# ---------------------------------------------------------------------------
# 케이스 단위 실행
# ---------------------------------------------------------------------------

def _load_document(path: Path, *, optional=False):
    """UTF-8 문서를 읽고 선택 입력의 실제 부재만 허용한다."""
    try:
        return plan_doc.Doc.load(path)
    except FileNotFoundError:
        if optional and not path.is_symlink():
            return None
        raise


def check_case(case_dir: Path) -> list:
    rows = []
    plan_path = case_dir / plan_doc.PLAN_NAME
    scope_path = case_dir / plan_doc.SCOPE_NAME
    if not plan_path.is_file():
        rows.append(("artifact.plan_doc", "blocking", "FAIL",
                     f"산출물 부재: {_rel(plan_path)}"))
        return rows
    try:
        pdoc = _load_document(plan_path)
        sdoc = _load_document(scope_path, optional=True)
        # 선언된 추가 본문에도 같은 읽기·UTF-8 기준을 적용한다.
        loaded = {plan_doc.PLAN_NAME: pdoc, plan_doc.SCOPE_NAME: sdoc}
        body_docs = []
        for name in plan_doc.audience_body_files():
            if name not in loaded:
                loaded[name] = _load_document(case_dir / name, optional=True)
            body_docs.append(loaded[name])
    except (OSError, ValueError) as e:
        rows.append(("artifact.plan_doc", "blocking", "FAIL", f"산출물을 열지 못함: {e}"))
        return rows
    rows.append(("artifact.plan_doc", "blocking", "PASS",
                 f"{_rel(plan_path)} 헤딩 {len(pdoc.heads)}건"
                 + ("" if sdoc is not None else f" · {plan_doc.SCOPE_NAME} 부재")))

    rows.append(check_match_rule())
    rows.append(check_name_slot_form())
    rows.append(check_vocab_coined(body_docs))
    rows.append(check_protected_declaration())
    rows.append(check_protected_keep_source(sdoc, pdoc))
    rows.append(check_protected_unify(sdoc, pdoc))
    rows.append(check_protected_pairing(sdoc, pdoc))
    rows.append(check_protected_candidates(case_dir, pdoc))
    rows.append(check_vocab_machine_token(sdoc, pdoc))
    rows.append(check_vocab_verdict(pdoc))
    rows.append(check_vocab_glossary_sync())
    rows.append(check_skeleton_chapters(pdoc))
    rows.append(check_skeleton_placement(pdoc))
    rows.append(check_lane_declared(pdoc))
    rows.append(check_lane_trigger(pdoc))
    rows.append(check_lane_steps(pdoc))
    rows.append(check_lane_step_means(pdoc))
    case_log = None
    try:
        case_log = release_registry.read_case_log(case_dir)
        release_evidence = release_registry.EvidenceReleases.from_case(case_dir, log=case_log)
    except (ValueError, TypeError, OSError) as exc:
        release_evidence = release_registry.EvidenceReleases({}, {})
        release_evidence.errors["retrieval_log/body_cache"] = str(exc)
    rows.append(check_release_split(pdoc, release_evidence))
    rows.append(check_release_order(pdoc))
    rows.append(check_release_untagged(pdoc, release_evidence))
    rows.append(check_release_row_evidence(pdoc, release_evidence))
    rows.append(check_release_row_identifier(pdoc))
    rows.append(check_release_row_unadjudicated(pdoc, release_evidence))
    rows.append(check_release_inline_label(pdoc))
    rows.append(check_artifact_unmapped(pdoc))
    rows.append(check_artifact_coverage(pdoc))
    rows.append(check_artifact_unmapped_axis(case_dir, pdoc, case_log=case_log))
    rows.extend(check_parts(case_dir))
    return rows


# ---------------------------------------------------------------------------
# 러너
# ---------------------------------------------------------------------------

# 각 하위 디렉토리에서 계약 파일이 발견되면 해당 디렉토리를 케이스로 반환한다.
# 계약 파일이 없으면 더 하위의 케이스를 찾고, 그곳에도 없으면 해당 하위 디렉토리를 반환한다.
# 필수 파일이 누락된 디렉토리도 게이트가 검사하도록 유지한다.
_walk_cases = planning_common.walk_case_dirs

def iter_cases(case_dir: str | None) -> list:
    if case_dir:
        p = Path(case_dir)
        if not p.is_absolute():
            p = (CASES_ROOT / case_dir) if not p.exists() else p.resolve()
        return [p]
    if not CASES_ROOT.is_dir():
        return []
    return _walk_cases(CASES_ROOT)


def _rel(p: Path) -> str:
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def adjudicated(case_rows: list) -> int:
    """산출물 확인을 제외하고 실제 PASS 또는 FAIL로 판정한 blocking 검사 수를 반환한다."""
    return sum(1 for check, tier, status, _ in case_rows
               if tier == "blocking" and status in ("PASS", "FAIL")
               and str(check).split(".", 1)[0] != PRECONDITION_FAMILY)


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 산출물 독자 계약 게이트")
    ap.add_argument("--case-dir", help="케이스 디렉토리 (생략 시 cases/ 전체 순회)")
    args = ap.parse_args()

    print(f"=== check_feature_reader_contract v{__version__} ===")
    print(f"선언 SoT : {_rel(planning_common.AXIS_MAP_PATH)}")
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
        case_rows = check_case(cd)
        case_rows.insert(0, planning_common.name_resolution_row(cd))
        for check, tier, status, detail in case_rows:
            print(f"[{status}] {tier:<8s} {label}/{check} — {detail}")
            rows.append((tier, status))
        has_fail = any(t == "blocking" and s == "FAIL" for _, t, s, _ in case_rows)
        if not has_fail and not adjudicated(case_rows):
            n_blocking = sum(1 for _, t, _, _ in case_rows if t == "blocking")
            print(f"[FAIL] blocking  {label}/case.nothing_adjudicated — "
                  f"blocking 검사 {n_blocking}건이 전부 SKIP 이거나 산출물 존재 확인뿐 — "
                  f"이 케이스는 아무것도 검증되지 않았다. 무검증은 통과가 아니다.")
            rows.append(("blocking", "FAIL"))

    blocking_fail = sum(1 for t, s in rows if t == "blocking" and s == "FAIL")
    adv_fail = sum(1 for t, s in rows if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 케이스 {len(cases)}건 / 검사 {len(rows)}건 — "
          f"PASS {sum(1 for _, s in rows if s == 'PASS')}, "
          f"FAIL {blocking_fail + adv_fail} (blocking {blocking_fail} / advisory {adv_fail}), "
          f"SKIP {sum(1 for _, s in rows if s == 'SKIP')}")
    if blocking_fail:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {blocking_fail}건, exit 1")
    return 1 if blocking_fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
