#!/usr/bin/env python3
"""Step 1 — 레이어 축 스윕. 축 지도의 `axes` 를 순회하며 census + semantic probe 로 축 verdict 를 낸다.

verdict 는 넷이다.
- `recovered`      : 의미검색 hit 중 disposition=used 가 하나 이상 (§0.6 semantic 게이트 충족)
- `out_of_corpus`  : 그 spec 이 corpus 에 없음 — corpus_membership 조회 기록 첨부
- `absent`         : 프로브 어휘 3갈래 전부 소진 ∧ 전 컬렉션 census matched=0 ∧ 모집단 total>0
- `inconclusive`   : 위 어디에도 못 미치는 상태 (사유 필수 기록)

🔴 `absent` 는 3갈래(① 약어 ② 풀네임·서술형 ③ 앵커 식별자) 소진 전에는 코드가 내지 않는다.
축 지도 `phy_channels` 주석에 남은 실측이 근거다 — 약어 단독 프로브는 38.212 에서 거짓
결손을 냈고, 앵커 식별자 `EarlyUL-SyncConfig` 로 프로브하니 같은 축에서 규범 chunk 가
verbatim 회수됐다. 미소진 상태의 결손은 `inconclusive` + 사유다.

프로브 어휘가 수십 개라 전 컬렉션 × 전 어휘 의미검색은 비용이 크다. 그래서 semantic
프로브 대상을 이렇게 고른다(임의 상한이 아니라 census 실측이 고르게 한다).
  ① 갈래별 대표어 1개는 무조건 (갈래 소진의 증거)
  ② census matched>0 인 어휘 전부 (본문에 실제로 있는 어휘)
선택된 어휘에 구조적 lexical enum(ieName prefix)도 시도한다. enum 결과가 별도의 어휘
선택 기준이 되지는 않는다. census 검색 조건과 semantic hit 의 문자열 판정은 다르므로,
이 선별이 가능한 used hit 전량을 보존한다는 보장은 여기서 검증하지 않는다.

🔴 회수·결손 주장은 **feature 식별 어휘**로만 한다(`identity_terms` 참조). Step 0 의
서술형 갈래에는 개념 이웃 어휘(`handover`·`mobility`·`source cell`)가 섞여 들어오므로,
그것만 들어 있는 chunk 를 축 근거로 승격시키면 false-join 이고, 그것의 census 로 부재를
주장하면 대상이 어긋난 결손 주장이 된다.

## Changelog
- 1.10.0: 실제 used 원문 anchor의 조상·형제 절 전체를 같은 판본 P3/P7/KG와 대조한다.
  Qdrant 조회는 현재 P7의 전체 chunkId 집합에 결속해 과거 판본과 구분한다.
  기존 체크포인트에 특정 spec의 구조 회수만 추가할 수 있으며 원 census·처분은 보존한다.
  검색 토큰 전량 대조는 본문과 토큰 모두 소문자로 정규화한다. 대문자 약어가 섞인 여러
  낱말 질의도 실제 본문에 모든 낱말과 feature 식별자가 있을 때만 채택한다.
- 1.9.0: 실제 문자열 본문 필드 전부를 census와 동일한 OR-of-AND 조건으로 조회한다.
  content/text가 함께 사는 컬렉션에서 첫 점의 필드로 다른 판본 본문을 누락하지 않는다.
- 1.0.0: 최초 구현. 2회전 스윕(앵커 갈래 2회전) · census 기반 프로브 선별 · 4-verdict 판정.
- 1.1.0: 식별 어휘/이웃 어휘 분리(귀속·결손 주장 범위) · census matched chunk 실회수 프로브
  추가 · census/probe 중복키에 spec 포함(같은 컬렉션을 공유하는 두 spec 이 조용히 1회만
  스윕되던 결함).
- 1.2.0: 프로브에 `lexical_class` 를 실어 갈래 소진 검사가 질의 모양 역추론에 기대지
  않게 함(표기 SoT = 축 지도 `probe_vocabulary.lanes[].lexical_class`).
- 1.2.1: `_identity_hit` 의 어휘별 경계 regex 를 컴파일 캐시로. 판정 의미 무변경(속도만).
- 1.3.0: lexical 프로브 hit 이 회수된 chunk 자신의 spec 을 싣도록 함(질의에 건 spec 을
  되쓰면 spec 조건이 실제로 들었는지 되짚을 수 없다 — 판정 불가를 통과로 세지 않기 위함).
- 1.4.0: census 대상을 축 선언(`collection_kinds`)에서 corpus 실측(`common.spec_partitions`)
  과의 합집합으로 넓힘. 선언만 따르면 CR 파티션을 적지 않은 축이 TS 만 세고 결손을 선언한다.
- 1.5.0: 본문 사전을 chunkId → 컬렉션별 항목 목록으로 바꿈. id 하나로 키를 잡으면 같은 id 를
  실은 다른 컬렉션의 probe 가 앞선 본문을 덮어, 합성이 회수 기록과 다른 본문에서
  span·조건을 뜬다(실측: 잘린 적재본을 읽어 규범 조건 트리를 0줄로 봄).
- 1.6.0: 구조적 lexical 프로브가 목록 헬퍼의 화면용 텍스트를 본문으로 싣던 것을 고침. 그
  헬퍼는 목록에 쓰라고 앞부분만 잘라 주는데(실측: 5,290자 본문이 3,000자로), 그 값이 본문
  사전에 들어가 케이스가 회수한 위치의 본문과 다른 글을 들었다 — 뒤에 서 있는 규범 조건은
  아무도 못 본 채 "그 절에는 없다" 로 실린다. 회수는 목록으로 하되 본문은 그 자리에서 다시
  읽고, 다시 읽지 못하면 본문 자리를 비운다(앞부분을 본문이라 부르지 않는다).
- 1.8.0: 처분 사유의 `질의 낱말` 을 `검색어` 로 바꿨다. 낱말은 우리끼리 쓰던 말이라 원장
  본문에 그대로 실리면 읽는 사람이 "어떤 어휘로 찾았는데 없더라" 를 한 번 더 옮겨 읽어야
  한다. 표기 하나가 바뀌는 것이 아니라 사유 문장 전체가 검색 행위의 말로 통일된다.
- 1.7.0: hit 처분 사유를 읽는 사람의 말로 바꿨다. 사유 문장은 원장 본문에 그대로 실리는데
  파이프라인 안쪽 말(표면형·토큰·승격·미출현)로 쓰여 있어, 구현 담당자가 "왜 이 근거를 안
  썼는가" 를 읽으려면 우리 장치의 이름을 먼저 알아야 했다.
"""
from __future__ import annotations

__version__ = "1.10.0"

import argparse
import json
import re
import sys
from pathlib import Path

import planning_common
from planning_common import (ANSWER_PIPELINE, BODIES_NAME, VERDICT_ABSENT, VERDICT_OUT_OF_CORPUS,
                    VERDICT_RECOVERED, axes, collections_for,
                    count_matched_total, dedup_hits, live_collections, log_dir,
                    semantic_probe, strip_internal, tokenize, write_json)
from cross_layer_join import extract_anchors, is_ie_like, verbatim_span

sys.path.insert(0, str(ANSWER_PIPELINE)) if str(ANSWER_PIPELINE) not in sys.path else None
import catalog_helpers  # noqa: E402
import corpus_membership  # noqa: E402
import plan_doc  # noqa: E402  (근거 위치의 종류와 값을 판정하는 공통 함수)

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# verdict 어휘는 retrieval_log 스키마의 것이라 planning_common 이 정본이다. 여기서는 이름만 빌린다.
VERDICT_INCONCLUSIVE = planning_common.VERDICT_INCONCLUSIVE

# 축 지도 retrieval.probe_vocabulary.lanes[].id ↔ feature_resolve 의 probe_vocabulary 키.
_LANE_KEYS = {
    "acronym": "abbreviation",
    "expanded_or_descriptive": "descriptive",
    "anchor_identifier": "anchor",
}

_QC = None


def _qc():
    """catalog_helpers 가 corpus 를 조회할 QdrantClient 를 필요할 때 만든다."""
    global _QC
    if _QC is None:
        from qdrant_client import QdrantClient
        _QC = QdrantClient(url=planning_common.QDRANT)
    return _QC


def lanes() -> list[dict]:
    return ((planning_common.load_axis_map().get("retrieval") or {}).get("probe_vocabulary") or {}).get("lanes") or []


def lane_class(lane_id: str) -> str:
    """갈래 id → retrieval_log 스키마의 `probes[].lexical_class`. 표기는 축 지도가 정한다."""
    for ln in lanes():
        if ln.get("id") == lane_id:
            return str(ln.get("lexical_class") or "")
    return ""


def vocabulary(step0: dict) -> dict:
    """Step 0 어휘를 축 지도에 선언된 lane_id별 목록으로 반환한다."""
    pv = step0.get("probe_vocabulary") or {}
    out = {}
    for lane in lanes():
        key = _LANE_KEYS[lane["id"]]
        seen, terms = set(), []
        for t in pv.get(key) or []:
            t = (t or "").strip()
            if t and t.lower() not in seen:
                seen.add(t.lower())
                terms.append(t)
        out[lane["id"]] = terms
    return out


def _initials(term: str) -> str:
    """표면형의 토큰 이니셜. `L1/L2-triggered mobility` → `LLTM`."""
    return "".join(t[0] for t in re.split(r"[^A-Za-z0-9]+", term) if t).upper()


def _is_subsequence(sub: str, seq: str) -> bool:
    it = iter(seq)
    return all(ch in it for ch in sub)


def identity_terms(vocab: dict) -> list[str]:
    """feature 식별 어휘 — 본문에 이것이 있어야 chunk 를 이 feature 에 귀속시킨다.

    Step 0 의 서술형 갈래는 `domain_synonyms` 활성 그룹의 ts_terms 를 통째로 싣는다.
    그래서 feature 자신의 이름(`LTM cell switch`, `L1/L2-triggered mobility`)과 개념
    이웃 어휘(`handover`, `mobility`, `source cell`, `DAPS`, `CHO`)가 한 리스트에
    섞인다. 실측: LTM 케이스 서술형 37개 중 카탈로그 고유 항목 0개, 전량 동의어 확장분.
    이웃 어휘는 약어를 쓰지 않는 규범 본문을 찾는 데 필요하므로 프로브에서는 그대로
    쓰되, 그것만 들어 있는 chunk 를 근거로 승격시키지는 않는다(false-join 금지).

    식별 판정은 기계적 검사 둘뿐이고(손-리스트 없음), **약어 갈래를 뺀 모든 갈래에 같은
    검사를 건다**.
      ① 약어를 문자열로 품은 표면형          — `LTM cell switch`, `LTM-Config-r18`
      ② 약어가 토큰 이니셜의 부분수열인 표면형 — `L1/L2-triggered mobility` → LLTM ⊇ LTM

    앵커 갈래를 이 검사에서 면제하면 안 된다. 앵커는 feature 어휘와 같은 span 안에서
    공기했다는 이유로 수확되는데, 한 번 같이 나왔다는 사실은 그 표면형 자체가 feature
    를 가리킨다는 뜻이 아니다. 면제된 동안 `MAC CE`·`DL BWP`·`OCTET STRING`·`HANDOVER
    REQUEST`·`DAPS HO` 같은 범용 어휘가 식별 어휘로 올라 있었고(실측: 앵커 719종 중 305종
    이 ①②를 통과하지 못한다), 그 어휘 하나만 든 chunk 가 used 로 승격돼 결손 축이 회수
    축으로 뒤집혔다 — 이것이 이 파일이 막겠다고 적어 둔 바로 그 false-join 이다.
    앵커는 프로브 어휘로는 그대로 쓴다(도달 범위는 넓히되 귀속은 본문 어휘로 판정한다).
    """
    acr = [t.strip() for t in (vocab.get("acronym") or []) if (t or "").strip()]
    keys = [a.upper() for a in acr if " " not in a and a.isalnum() and len(a) >= 2]

    def bears_identity(term: str) -> bool:
        low = (term or "").lower()
        if any(a.lower() in low for a in acr):
            return True
        ini = _initials(term)
        return len(ini) >= 2 and any(len(ini) >= len(k) and _is_subsequence(k, ini) for k in keys)

    out, seen = [], set()

    def _add(t: str) -> None:
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)

    for t in acr:
        _add(t)
    for lane in ("anchor_identifier", "expanded_or_descriptive"):
        for t in vocab.get(lane) or []:
            if bears_identity(t):
                _add(t)
    return out


_IDENT_RE_CACHE: dict[str, "re.Pattern[str]"] = {}


def _ident_re(term: str) -> "re.Pattern[str]":
    """어휘 1개의 경계 regex(컴파일 캐시). 판정 의미는 바꾸지 않는다.

    `re` 내부 캐시는 512개에서 넘치는데, 이 판정기는 어휘 수백 개 × 조인 수천 건 규모로
    호출된다(전수 집계에서 실제로 멈췄다). 컴파일 결과를 여기서 들고 있는다.
    """
    rx = _IDENT_RE_CACHE.get(term)
    if rx is None:
        rx = re.compile(r"(?<![0-9a-z])" + re.escape(term) + r"(?![0-9a-z])")
        _IDENT_RE_CACHE[term] = rx
    return rx


def _identity_hit(text: str, idents: list[str]) -> str | None:
    """본문에 verbatim 으로 있는 식별 어휘 1개(없으면 None). 경계는 영숫자 기준."""
    low = (text or "").lower()
    for t in idents:
        tl = (t or "").strip().lower()
        if tl and _ident_re(tl).search(low):
            return t
    return None


def axis_targets(axis: dict) -> list[dict]:
    """축 → 조회 대상 [{spec, kind, collection}] — 두 갈래의 합집합.

    ① 축이 선언한 kind 를 spec_registry 로 해석한 컬렉션(본체 + 샤드). 선언했는데 그 spec 의
       청크가 0건인 자리도 남겨야 모집단 total=0 근거가 선다.
    ② `common.spec_partitions` — 그 spec 이 **실제로** 적재된 전 컬렉션.

    ②가 없으면 분모는 손으로 적은 목록만큼만 넓다. 그 목록은 결함이 나올 때마다 한 축씩
    이어 붙여 온 것이라 형제 축에 번지지 않고, 빠진 파티션은 세지도 않은 채 결손 주장이 선다
    (`census_partitions.rule` 이 "TS 파티션만 세고 absent 를 선언하는 것" 을 이 트랙의 관측된
    오판 형태로 지목해 금지한 자리다). 분모의 권위를 선언에서 corpus 로 옮기는 것이 ②다.
    """
    out: list[dict] = []
    seen: set[tuple[str, str, str]] = set()

    def add(spec: str, kind: str, col: str) -> None:
        if (spec, kind, col) in seen:
            return
        seen.add((spec, kind, col))
        out.append({"spec": spec, "kind": kind, "collection": col})

    for spec in axis.get("specs") or []:
        for kind in axis.get("collection_kinds") or ["sections"]:
            for col in collections_for(spec, kind):
                add(spec, kind, col)
        for col, kind, _total in planning_common.spec_partitions(spec):
            add(spec, kind, col)
    return out


def _has_all_tokens(text: str, toks: list[str]) -> bool:
    if not text or not toks:
        return False
    low = text.lower()
    return all(re.search(r"(?<![0-9a-z])" + re.escape(t.lower()) + r"(?![0-9a-z])", low) for t in toks)


def _disposition(hit_text: str, term: str, toks: list[str], idents: list[str]) -> tuple[str, str]:
    """hit 처분 — 근거는 본문이다. 🔴 모든 hit 에 disposition + reason 을 붙인다.

    used 는 두 조건을 함께 요구한다. ① 질의가 본문에 그대로(또는 토큰 전량) 존재
    ② 본문에 feature 식별 어휘가 그대로 존재. ②가 없으면 이웃 어휘 공기만으로 회수 단위
    를 이 feature 에 귀속시키는 것이라 드롭한다.
    """
    as_is = bool(term) and term.lower() in (hit_text or "").lower()
    if not as_is and not _has_all_tokens(hit_text, toks):
        return "dropped", (f"뜻이 가까운 상위 후보지만 검색어 {planning_common.names(toks)} 중 본문에 없는 것이 있음 — "
                           "본문에 그대로 있는 근거 없음(근거 없이 채택하지 않는다)")
    ident = _identity_hit(hit_text, idents)
    if not ident:
        return "dropped", (f"본문에 {term!r} 표기는 있으나 feature 검색어(약어·풀네임·연결 지점) "
                           "없음 — 뜻이 가까운 말이 함께 나온 것만으로는 이 레이어에 넣지 않는다")
    how = (f"{term!r} 표기가 그대로 있고" if as_is
           else f"{planning_common.names(toks)} 검색어가 모두 있고")
    return "used", f"본문에 {how} feature 검색어 {ident!r} 도 그대로 있음"


def _probe_semantic(collection: str, spec: str, kind: str, term: str,
                    idents: list[str], top: int = 16) -> dict:
    """dedup 후 top 건을 목표로 의미검색 후보 수를 최대 8*top 까지 늘린다.

    후보가 적거나 상한에 닿으면 top 보다 적은 hit 을 반환할 수 있다.
    """
    toks = tokenize(term)
    limit, raw = top, []
    while True:
        raw = semantic_probe(collection, term, top=limit, spec=spec, kind=kind)
        ded = dedup_hits(raw)
        if len(ded) >= top or len(raw) < limit or limit >= 8 * top:
            break
        limit *= 2
    hits = []
    for h in ded[:top]:
        disp, reason = _disposition(h.get("_searchable") or h.get("_body") or "", term, toks, idents)
        rec = strip_internal([h])[0]
        rec["disposition"], rec["reason"] = disp, reason
        rec["_body"] = h.get("_body") or ""
        hits.append(rec)
    return {"kind": "semantic", "query": term, "collection": collection, "collection_kind": kind,
            "spec": spec, "top": top, "requested_limit": limit, "raw_hits": len(raw),
            "deduped": len(ded), "hits": hits}


def _probe_census(collection: str, spec: str, kind: str, term: str,
                  idents: list[str], matched: int) -> dict:
    """census 로 세어진 matched chunk 를 실제로 회수한다(kind=lexical).

    census 는 수만 주므로 그 자체에는 chunkId 도 본문도 없다. 결손이 아닌데 semantic
    top-k 가 놓친 상태(§0.6 상 '회수' 주장은 못 하지만 근거는 실재)에서 그 chunk 를
    Step 2 앵커 조인과 verdict 사유로 넘기려면 본문이 필요하다. 식별 어휘에만 돌린다 —
    이웃 어휘의 matched chunk 는 이 feature 의 근거가 아니기 때문이다.
    """
    toks = tokenize(term)
    body_filter = planning_common.body_text_filter(collection, kind, toks)
    if not body_filter:
        raise ValueError(f"{collection} census 회수 본문 필드 없음")
    must = planning_common.spec_condition(spec, kind) + body_filter
    rows = planning_common.qscroll(collection, must, limit=max(matched, 1))
    hits = []
    for pl in rows:
        body = planning_common.body_of(pl, collection, kind)
        disp, reason = _disposition(body, term, toks, idents)
        asn1 = pl.get("asn1")
        sect = pl.get("sectionNumber") or (asn1.get("ieName") if isinstance(asn1, dict) else None)
        dkind, dval = plan_doc.destination_of(pl)
        hits.append({"chunkId": pl.get("chunkId"), "score": None,
                     "spec": pl.get("specNumber") or pl.get("trNumber"),
                     "sectionNumber": sect, "sectionTitle": pl.get("sectionTitle"),
                     "destinationKind": dkind, "destination": dval,
                     "disposition": disp, "reason": reason, "_body": body})
    return {"kind": "lexical", "query": term, "collection": collection, "collection_kind": kind,
            "spec": spec, "top": matched, "method": "census matched chunk scroll (단일토큰 AND)",
            "scrolled": len(rows), "hits": hits}


def _bodies_at_site(collection: str, kind: str, chunk_ids: list) -> dict:
    """주어진 컬렉션에서 chunkId별 첫 번째 점의 실제 본문을 읽어 반환한다.

    목록 표시용 텍스트를 본문으로 대체하지 않는다."""
    ids = [c for c in dict.fromkeys(chunk_ids) if c]
    out: dict = {}
    for i in range(0, len(ids), 64):
        batch = ids[i:i + 64]
        rows = planning_common.qscroll(collection, [{"key": "chunkId", "match": {"any": batch}}],
                              limit=len(batch) * 4)
        for pl in rows:
            cid = pl.get("chunkId")
            if cid and cid not in out:
                out[cid] = planning_common.body_of(pl, collection, kind)
    return out


def _probe_lexical(collection: str, spec: str, kind: str, term: str,
                   idents: list[str], top: int = 16) -> dict | None:
    """구조적 lexical enum — ieName prefix 매칭. 단일 토큰 어휘에만 의미가 있다.

    `enumerate_capabilities_by_pattern` 은 쓰지 않는다. 그 헬퍼는 `releaseAware=True` 를
    must_not 으로 걸어 release 변종을 제외하는데, 축 지도 `fanout_rules.isLatest_filter`
    는 변종 전량 회수 후 chunkId dedup 을 요구하기 때문이다. capabilities 계열은
    census(단일토큰 AND)와 semantic 으로 다룬다.
    """
    if kind not in ("asn1_chunks", "ie_descriptions") or " " in term:
        return None
    try:
        rows = catalog_helpers.enumerate_ies_by_prefix(_qc(), collection, term, spec=spec, limit=200)
    except Exception as e:
        return {"kind": "lexical", "query": term, "collection": collection, "collection_kind": kind,
                "spec": spec, "top": top, "hits": [], "error": f"{type(e).__name__}: {e}"}
    toks = tokenize(term)
    kept = rows[:top]
    full = _bodies_at_site(collection, kind, [r.get("chunkId") for r in kept])
    hits = []
    for r in kept:
        # 원문 조회에 성공한 본문만 body에 저장한다. 본문이 없으면 목록 텍스트로
        # disposition을 판정하되 body는 빈 문자열로 유지한다.
        body = full.get(r.get("chunkId")) or ""
        judged = body or (r.get("text") or "")
        disp, reason = _disposition(judged, term, toks, idents)
        if not body and judged:
            reason = f"{reason} · 저장소에서 원문 본문을 다시 읽지 못해 목록 텍스트로 판정"
        if (disp == "dropped" and term.lower() in (r.get("ieName") or "").lower()
                and _identity_hit(r.get("ieName") or "", idents)):
            disp = "used"
            reason = (f"ieName prefix 정확 매칭: {r.get('ieName')!r} "
                      f"(이름이 곧 식별자이고 산문에는 그 표기가 서지 않는 자리)")
        # 회수한 chunk 가 스스로 어느 spec 인지 밝히게 한다. 질의에 건 spec 을 그대로
        # 되쓰면 spec 조건이 실제로 들었는지 아무도 되짚을 수 없다(질의값 ≠ 회수값).
        hits.append({"chunkId": r.get("chunkId"), "score": None,
                     "spec": r.get("specNumber"),
                     "sectionNumber": r.get("ieName"), "disposition": disp, "reason": reason,
                     "_body": body})
    return {"kind": "lexical", "query": term, "collection": collection, "collection_kind": kind,
            "spec": spec, "top": top, "enumerated": len(rows), "hits": hits}


def sweep_axis(axis: dict, vocab: dict, round_no: int, prev: dict | None = None) -> dict:
    """축 1개 스윕 → axis 레코드. prev 가 있으면 그 census/probe 를 이어받아 누적한다."""
    targets = axis_targets(axis)
    rec = {
        "axis_id": axis["id"], "specs": list(axis.get("specs") or []),
        "standard_concept": axis.get("standard_concept"),
        "collection_kinds": list(axis.get("collection_kinds") or []),
        "targets": [t["collection"] for t in targets],
        "verdict": VERDICT_INCONCLUSIVE, "verdict_reason": "",
        "lanes_exhausted": {}, "probes": [], "census": [], "membership": [],
    }
    if prev:
        rec["probes"] = list(prev.get("probes") or [])
        rec["census"] = list(prev.get("census") or [])
        rec["membership"] = list(prev.get("membership") or [])

    lane_ids = [ln["id"] for ln in lanes()]
    active = {ln: vocab.get(ln) or [] for ln in lane_ids}
    idents = identity_terms(vocab)
    rec["identity_terms"] = idents
    # 🔴 중복키에 spec 을 포함한다. 한 컬렉션이 여러 spec 을 담으므로(예: 38.211·38.212 →
    # ran1_ts_sections) 컬렉션만으로 dedup 하면 두 번째 spec 이 통째로 스킵된다.
    # 앵커 갈래는 다른 축의 회수 결과에 의존한다(축 지도 ordering) — 1회전은 Step 0 시드
    # 앵커만, 2회전은 회수 앵커를 더해 돈다. 갈래 자체는 두 회전 모두 활성이다.
    done_q = {(p["collection"], p.get("spec"), p["query"],
               p.get("probe_method") or p["kind"]) for p in rec["probes"]}
    done_c = {(c["collection"], c.get("spec"), c.get("term")) for c in rec["census"]}

    # --- census: 전 컬렉션 × 전 어휘 (결손 주장의 유일한 근거 형식) ---
    for t in targets:
        for lane_id, terms in active.items():
            for term in terms:
                if (t["collection"], t["spec"], term) in done_c:
                    continue
                toks = tokenize(term)
                if not toks:
                    continue
                row = count_matched_total(t["collection"], t["spec"], toks, kind=t["kind"])
                row["term"], row["lane"] = term, lane_id
                row["identity"] = term in idents
                row["round"] = round_no
                rec["census"].append(row)
                done_c.add((t["collection"], t["spec"], term))

    # --- out_of_corpus 판정: 모집단 total 이 전 컬렉션 0 이면 적재 여부 조회 기록을 추가한다 ---
    live = live_collections()
    totals = {}
    for row in rec["census"]:
        totals.setdefault(row["spec"], []).append(row["total"])
    missing_specs = []
    for spec in rec["specs"]:
        if not totals.get(spec) or max(totals[spec]) == 0:
            m = corpus_membership.membership(spec, live)
            rec["membership"].append(m)
            if m["verdict"] == "OUT" or not m["qdrant_hits"]:
                missing_specs.append(spec)

    # --- semantic/lexical probe: census 가 고른 어휘만 ---
    for t in targets:
        if not totals.get(t["spec"]) or max(totals[t["spec"]]) == 0:
            continue
        chosen: list[tuple[str, str, int]] = []
        for lane_id, terms in active.items():
            if not terms:
                continue
            for i, term in enumerate(terms):
                hit_rows = [c for c in rec["census"]
                            if c["collection"] == t["collection"] and c.get("spec") == t["spec"]
                            and c.get("term") == term]
                matched = max([c["matched"] for c in hit_rows] or [0])
                if i == 0 or matched > 0:      # 갈래 대표어 1개는 소진 증거로 무조건
                    chosen.append((lane_id, term, matched))
        seen_term = set()
        for lane_id, term, matched in chosen:
            if term.lower() in seen_term:
                continue
            seen_term.add(term.lower())
            key = (t["collection"], t["spec"], term)
            if key + ("ie_prefix_enum",) not in done_q:
                lx = _probe_lexical(t["collection"], t["spec"], t["kind"], term, idents)
                if lx:
                    lx["lane"], lx["round"] = lane_id, round_no
                    lx["probe_method"] = "ie_prefix_enum"
                    rec["probes"].append(lx)
                    done_q.add(key + ("ie_prefix_enum",))
            if matched > 0 and term in idents and key + ("census_scroll",) not in done_q:
                cs = _probe_census(t["collection"], t["spec"], t["kind"], term, idents, matched)
                cs["lane"], cs["round"] = lane_id, round_no
                cs["probe_method"] = "census_scroll"
                rec["probes"].append(cs)
                done_q.add(key + ("census_scroll",))
            if key + ("semantic",) in done_q:
                continue
            p = _probe_semantic(t["collection"], t["spec"], t["kind"], term, idents)
            p["lane"], p["round"] = lane_id, round_no
            p["probe_method"] = "semantic"
            rec["probes"].append(p)
            done_q.add(key + ("semantic",))

    # 갈래 소진은 게이트가 프로브 단위로 되짚는다. 질의 모양을 역추론하게 두면 같은 어휘를
    # 두 갈래로 읽는 자리가 생기므로, 어느 갈래에서 나온 프로브인지 생성 시점에 못박는다.
    for p in rec["probes"]:
        cls = lane_class(p.get("lane"))
        if cls:
            p["lexical_class"] = cls

    rec["lanes_exhausted"] = {ln: bool(active.get(ln)) for ln in lane_ids}
    rec["verdict"], rec["verdict_reason"] = _verdict(rec, missing_specs)
    return rec


def _verdict(rec: dict, missing_specs: list[str]) -> tuple[str, str]:
    """축 verdict 판정 — 회수 실패를 부재로 승격시키지 않는 것이 이 함수의 전부다.

    일반 probe의 used hit은 본문 식별 어휘를 요구한다(`_disposition`). 구조적 lexical은
    원문의 전체명·약어 정의와 실제 부모 귀속 proof를 별도로 요구한다. 결손 주장 census도
    식별 어휘 행만 센다. 이웃 어휘(`handover`)의
    matched 로 회수를 주장하면 false-join 이고, 그 0건으로 부재를 주장하면 대상이
    어긋난 결손 주장이 된다.
    """
    sem_used = [h for p in rec["probes"] if p["kind"] == "semantic"
                for h in p["hits"] if h["disposition"] == "used"]
    lex_used = [h for p in rec["probes"] if p["kind"] == "lexical"
                for h in p["hits"] if h["disposition"] == "used"]
    if sem_used:
        top = max(h["score"] or 0 for h in sem_used)
        return VERDICT_RECOVERED, f"semantic used hit {len(sem_used)}건 (top score {top})"
    if not rec["targets"]:
        return VERDICT_OUT_OF_CORPUS, "축 spec 에 대응하는 live 컬렉션 없음"
    if missing_specs:
        return VERDICT_OUT_OF_CORPUS, ("수집 범위 밖 spec: " + ", ".join(missing_specs) +
                                       " (corpus_membership 조회 기록 첨부)")
    ident_rows = [c for c in rec["census"] if c.get("identity")]
    matched_rows = [c for c in ident_rows if c["matched"] > 0]
    unexhausted = [ln for ln, ok in rec["lanes_exhausted"].items() if not ok]
    if lex_used or matched_rows:
        ev = planning_common.census_claims(matched_rows) or "lexical enum hit"
        return VERDICT_INCONCLUSIVE, ("lexical 근거만 존재하고 semantic used hit 이 없음 — "
                                      f"§0.6 게이트상 '회수' 주장 불가: {ev}")
    if unexhausted:
        return VERDICT_INCONCLUSIVE, ("프로브 어휘 갈래 미소진: " + ", ".join(unexhausted) +
                                      " — 소진 전 absent 주장 금지")
    if not any(c["total"] > 0 for c in rec["census"]):
        return VERDICT_OUT_OF_CORPUS, "모집단 total=0 (spec 필터 결과 chunk 0건)"
    if not ident_rows:
        return VERDICT_INCONCLUSIVE, "검색어 census 행 없음 — 결손 주장의 근거 형식 미충족"
    # 주장 표기는 축 지도 선언이 정본이다. 여기서 문장을 따로 지으면 같은 주장이 기록과
    # 지면에서 다른 모양으로 서고, 잘라 적으면 전수의 무게가 조용히 줄어든다.
    return VERDICT_ABSENT, ("3갈래 소진 ∧ 검색어 census 전체 matched=0 — " +
                            planning_common.census_claims(ident_rows))


def harvest_anchors(records: list[dict], vocab: dict) -> list[str]:
    """1회전 used hit 본문 → 2회전 앵커 갈래 증분.

    feature 어휘와 같은 verbatim span 안에서 함께 나타난 앵커만 취한다. 그 제약이
    없으면 chunk 안의 무관한 IE 전부가 프로브 어휘가 된다. `EarlyUL-SyncConfig` 가
    이 경로로 잡히는 것이 축 지도 phy_channels 주석의 실측이다.
    """
    idents = identity_terms(vocab)
    known = {t.lower() for terms in vocab.values() for t in terms}
    out, seen = [], set()
    for rec in records:
        for p in rec["probes"]:
            for h in p["hits"]:
                if h["disposition"] != "used":
                    continue
                body = h.get("_body") or ""
                for a in extract_anchors(body):
                    if a["kind_id"] == "clause_citation":
                        continue
                    anchor = a["anchor"]
                    if anchor.lower() in known or anchor.lower() in seen:
                        continue
                    span = verbatim_span(body, anchor)
                    if not span:
                        continue
                    if not _identity_hit(span, idents):
                        continue
                    if " " not in anchor and not is_ie_like(anchor):
                        continue
                    seen.add(anchor.lower())
                    out.append(anchor)
    return out


def run(case_id: str, step0: dict | None = None, only_axes: list[str] | None = None) -> tuple[dict, dict]:
    d = log_dir(case_id)
    if step0 is None:
        step0 = json.loads((d / "step0_feature_resolve.json").read_text(encoding="utf-8"))
    vocab = vocabulary(step0)
    axis_list = [a for a in axes() if (not only_axes or a["id"] in only_axes)]

    records = [sweep_axis(a, vocab, 1) for a in axis_list]

    # 2회전 — 앵커 갈래 증분으로 미회수 축만 다시 돈다(회수된 축은 verdict 가 바뀌지 않는다).
    harvested = harvest_anchors(records, vocab)
    round2 = []
    if harvested:
        vocab2 = dict(vocab)
        vocab2["anchor_identifier"] = list(vocab.get("anchor_identifier") or []) + harvested
        for i, rec in enumerate(records):
            if rec["verdict"] == VERDICT_RECOVERED or rec["verdict"] == VERDICT_OUT_OF_CORPUS:
                continue
            axis_def = next(a for a in axis_list if a["id"] == rec["axis_id"])
            records[i] = sweep_axis(axis_def, vocab2, 2, prev=rec)
            round2.append(rec["axis_id"])

    append_section_ancestry(records, step0)

    # 본문 사전 = chunkId → 컬렉션별 항목 목록. 회수 위치가 (컬렉션, chunkId) 쌍이므로
    # 캐시도 두 짝으로 담는다 — id 하나로 키를 잡으면 같은 id 를 실은 다른 컬렉션의 probe 가
    # 앞선 본문을 덮고, 합성이 회수 기록과 다른 본문에서 span·조건을 뜨게 된다.
    # 같은 컬렉션 안에서 같은 id 가 둘 이상인 적재는 먼저 뜬 본문을 남긴다(그 갈림은 적재
    # 성질이라 `corpus.chunk_id_unique` 가 따로 공시한다).
    bodies = {}
    for rec in records:
        for p in rec["probes"]:
            for h in p["hits"]:
                body = h.pop("_body", "")
                if h["disposition"] == "used" and body and h.get("chunkId"):
                    cur = bodies.setdefault(h["chunkId"], [])
                    if not any(e["collection"] == p["collection"] for e in cur):
                        cur.append({"collection": p["collection"], "kind": p["collection_kind"],
                                    "axis_id": rec["axis_id"], "body": body})
    for cid in bodies:
        bodies[cid].sort(key=lambda e: e["collection"])
    sweep = {
        "case_id": case_id, "feature_keyword": step0.get("feature_keyword"),
        "vocabulary_size": {k: len(v) for k, v in vocab.items()},
        "harvested_anchors": harvested, "round2_axes": round2,
        "census_rule": (planning_common.load_axis_map().get("census") or {}).get("rule"),
        "retrieval_gate": ((planning_common.load_axis_map().get("retrieval") or {}).get("gate")),
        "axes": records,
    }
    return sweep, bodies


def append_section_ancestry(records: list[dict], step0: dict, *, root=None,
                            client=None, graph=None, bodies=None, only_specs=None) -> list[dict]:
    """정식 실행과 기존 체크포인트 모두 같은 자동 structural lexical 경로를 쓴다.

    기존 probe/처분을 보존하고 새 회수 기록을 붙인 뒤 원 술어로 축 verdict를 갱신한다. source가 불명확하면
    used를 만들지 않고 원인 기록을 남긴다. 토크나이저와 의미검색은 호출하지 않는다.
    """
    import section_ancestry as ancestry
    import spec_registry
    root = Path(root or planning_common.PROJECT_ROOT)
    anchors = {}
    for rec in records:
        for probe in rec.get("probes", []):
            if probe.get("collection_kind") != "sections" or probe.get("probe_method") == ancestry.METHOD:
                continue
            key = (probe.get("collection"), probe.get("spec"))
            if not all(key):
                continue
            for hit in probe.get("hits", []):
                cid = hit.get("chunkId")
                if not cid or hit.get("disposition") != "used":
                    continue
                body = hit.get("_body")
                if body is None and bodies is not None:
                    matches = [entry.get("body") for entry in bodies.get(cid, [])
                               if entry.get("collection") == key[0]]
                    if len(matches) != 1:
                        continue
                    body = matches[0]
                if not isinstance(body, str) or not body:
                    continue
                candidate = {"chunkId": cid, "disposition": "used", "body": body}
                prior = anchors.setdefault(key, {}).get(cid)
                if prior is not None and prior != candidate:
                    raise ValueError("동일 collection/chunkId used anchor의 본문 불일치")
                anchors[key][cid] = candidate
    cache = {}
    for rec in records:
        added_used = False
        pairs = {(p.get("collection"), p.get("spec")) for p in rec.get("probes", [])
                 if p.get("collection_kind") == "sections" and p.get("collection") and p.get("spec")}
        for collection, spec in sorted(pairs):
            if only_specs is not None and spec not in only_specs:
                continue
            if any(p.get("probe_method") == ancestry.METHOD and not p.get("error") and p.get("collection") == collection
                   and p.get("spec") == spec for p in rec.get("probes", [])):
                continue
            key = (collection, spec)
            if key not in cache:
                try:
                    wg = spec_registry.wg_for_spec(spec)
                    if not wg or collection != spec_registry.collection_for_spec(spec, "sections"):
                        continue
                    qc = client if client is not None else _qc()
                    print(f"[section_ancestry] {collection} {spec}: 원문·판본 검증", file=sys.stderr, flush=True)
                    cache[key] = ancestry.validate(
                        root, wg, spec, collection, step0,
                        anchors=list(anchors.get(key, {}).values()),
                        graph=graph or (lambda *args, _wg=wg: ancestry.live_graph(_wg, *args)),
                        scroll=lambda col, number, children, identifiers: ancestry.live_scroll(qc, col, number, children, identifiers))
                except Exception as error:
                    cache[key] = {"kind": "lexical", "query": step0.get("feature_keyword", ""),
                        "collection": collection, "collection_kind": "sections", "spec": spec,
                        "method": ancestry.METHOD, "probe_method": ancestry.METHOD,
                        "lane": "anchor_identifier", "lexical_class": "anchor_identifier",
                        "round": 1, "top": 0, "hits": [],
                        "error": f"{type(error).__name__}: {error}"}
            if cache[key] is not None:
                # 각 축에서 _body를 소비하므로 cache의 dict/list를 공유하지 않는다.
                import copy
                rec.setdefault("probes", []).append(copy.deepcopy(cache[key]))
                added_used |= any(h.get("disposition") == "used" for h in cache[key]["hits"])
        if added_used:
            missing = [m["spec"] for m in rec.get("membership", [])
                       if m.get("verdict") == "OUT" or not m.get("qdrant_hits")]
            rec["verdict"], rec["verdict_reason"] = _verdict(rec, sorted(set(missing)))
    return records


def extend_checkpoint(case_id: str, only_specs=None) -> dict:
    """원 Step 0~4를 재조회하지 않고 기존 Step1/본문에 새 lexical 회수 기록만 추가한다."""
    d = log_dir(case_id)
    step0 = json.loads((d / "step0_feature_resolve.json").read_text(encoding="utf-8"))
    target = d / "step1_layer_sweep.json"
    sweep = json.loads(target.read_text(encoding="utf-8"))
    bodies = json.loads((d / BODIES_NAME).read_text(encoding="utf-8"))
    old_lengths = [len(a.get("probes", [])) for a in sweep["axes"]]
    append_section_ancestry(sweep["axes"], step0, bodies=bodies, only_specs=only_specs)
    for rec, old in zip(sweep["axes"], old_lengths):
        for probe in rec["probes"][old:]:
            for hit in probe["hits"]:
                body = hit.pop("_body", "")
                if hit["disposition"] == "used" and body:
                    entries = bodies.setdefault(hit["chunkId"], [])
                    same = [entry for entry in entries if entry["collection"] == probe["collection"]]
                    if same and any(entry.get("body") != body for entry in same):
                        raise ValueError("기존 Step1 본문과 structural 원문이 다름")
                    if not same:
                        entries.append({"collection": probe["collection"], "kind": "sections",
                                        "axis_id": rec["axis_id"], "body": body})
    # 본문을 먼저 승격한다. 두 저장 사이 중단되면 다음 실행이 원문을 다시 검증해
    # probe를 붙일 수 있고, probe만 남아 본문 복구가 불가능한 상태를 만들지 않는다.
    write_json(d / BODIES_NAME, bodies)
    write_json(target, sweep)
    return sweep


def cache_receipted_bodies(case_id: str, case_dir: Path, expected_bodies_sha256: str,
                          expected_log_sha256: str) -> dict:
    """현행 원장의 회수 위치에 없는 캐시만 실제 원본문 조회로 추가한다.

    기존 본문·회수 결과는 보존한다. 새 항목은 조회 시점과 입력/수신 바이트의
    SHA를 기록하며, 캐시 보강은 원문 통독이나 새 검색 실험의 완료를 뜻하지 않는다.
    """
    import datetime
    import fcntl
    import hashlib
    # 원장 인용 자리와 다섯 회수 채널은 실제 검증기와 같은 공통 계약으로 읽는다.

    planning_common.validate_case_id(case_id)
    case_dir = Path(case_dir)
    cache_path = planning_common.log_dir_ro(case_id) / BODIES_NAME
    log_path = case_dir / plan_doc.LOG_NAME
    ledger_path = case_dir / plan_doc.LEDGER_NAME
    producer_path = Path(__file__)
    paths = [cache_path, log_path, ledger_path, producer_path]
    if any(path.is_symlink() or not path.is_file() for path in paths):
        raise ValueError("캐시·회수 기록·원장은 실제 정규 파일이어야 한다")
    if not all(isinstance(s, str) and re.fullmatch(r"[0-9a-f]{64}", s)
               for s in (expected_bodies_sha256, expected_log_sha256)):
        raise ValueError("검토한 캐시와 회수 기록의 SHA256을 모두 지정해야 한다")
    digest = lambda raw: hashlib.sha256(raw).hexdigest()
    with cache_path.open("rb") as locked:
        fcntl.flock(locked.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        originals = {path: path.read_bytes() for path in paths}
        if (digest(originals[cache_path]) != expected_bodies_sha256
                or digest(originals[log_path]) != expected_log_sha256):
            raise ValueError("검토 이후 캐시 또는 회수 기록 SHA가 바뀌었다")
        raw = json.loads(originals[cache_path])
        log = json.loads(originals[log_path])
        if log.get("case_id") != case_id:
            raise ValueError("회수 기록의 case_id가 요청과 다르다")
        source = raw.get("bodies") if isinstance(raw, dict) and "bodies" in raw else raw
        if not isinstance(source, dict):
            raise ValueError("본문 캐시는 객체여야 한다")
        rows, found, contracts = plan_doc.ledger_rows(originals[ledger_path].decode("utf-8"))
        cited = plan_doc.ledger_ids(rows)
        if not cited or not contracts or any(not count for count in found.values()):
            raise ValueError("선언된 원장 표와 인용이 모두 있어야 한다")
        receipts = planning_common.receipt_collections(log)
        missing = []
        for cid in sorted(cited):
            colls = sorted(receipts.get(cid) or [])
            if not colls:
                raise ValueError(f"회수 기록에 없는 인용: {cid}")
            entries = planning_common.body_entries(source.get(cid))
            if cid in source and (not isinstance(source[cid], list)
                                  or any(not planning_common.body_collection(e) for e in entries)):
                raise ValueError(f"기존 캐시의 출처 형식을 먼저 확인해야 한다: {cid}")
            for coll in colls:
                existing = [e for e in entries if planning_common.body_collection(e) == coll]
                if existing:
                    if any(not planning_common.body_text(e) for e in existing):
                        raise ValueError(f"빈 기존 캐시를 덮어쓸 수 없다: {coll}/{cid}")
                    continue
                missing.append((cid, coll))
        channel_sources = {}
        for channel, items in (("study", (log.get("study") or {}).get("trs") or []),
                                   ("bounds_probes", [r for p in log.get("bounds_probes") or []
                                                      for r in p.get("receipts") or []]),
                                   ("definition_sites", [r for p in log.get("definition_sites") or []
                                                        for r in p.get("receipts") or []]),
                                   ("cross_layer_joins", [r for p in log.get("cross_layer_joins") or []
                                                         for r in p.get("pairs") or []]),
                                   ("axes", [dict(h, collection=p.get("collection"))
                                             for a in log.get("axes") or [] for p in a.get("probes") or []
                                             for h in p.get("hits") or []])):
            for r in items:
                channel_sources.setdefault((r.get("chunkId"), r.get("collection")), set()).add(channel)
        added = []
        for cid, coll in missing:
            kind = planning_common.contract_kind_for_collection(coll)
            bodies = set()
            for payload in planning_common.qscroll_all(
                    coll, [{"key": "chunkId", "match": {"value": cid}}], page=64):
                if payload.get("chunkId") != cid:
                    raise ValueError(f"정확 ID 조회에 다른 ID가 반환되었다: {coll}/{cid}")
                body = planning_common.body_of(payload, coll, kind)
                if not body:
                    raise ValueError(f"회수 위치의 본문이 비어 있다: {coll}/{cid}")
                bodies.add(body)
            if len(bodies) != 1:
                raise ValueError(f"유일한 전체 본문을 확인하지 못했다: {coll}/{cid} ({len(bodies)}종)")
            body = next(iter(bodies))
            entry = {"collection": coll, "kind": kind, "axis_id": "", "body": body,
                     "cache_fill": {"operation": "exact_receipt_body_read",
                                    "queried_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                                    "channels": sorted(channel_sources.get((cid, coll), ())),
                                    "producer_sha256": digest(originals[producer_path]),
                                    "source_cache_sha256": expected_bodies_sha256,
                                    "source_log_sha256": expected_log_sha256,
                                    "source_ledger_sha256": digest(originals[ledger_path]),
                                    "body_sha256": digest(body.encode("utf-8"))}}
            source.setdefault(cid, []).append(entry)
            added.append({"chunkId": cid, "collection": coll})
        if any(path.is_symlink() or path.read_bytes() != before
               for path, before in originals.items()):
            raise ValueError("조회 중 캐시·회수 기록·원장·생산기 코드가 바뀌어 게시하지 않는다")
        if added:
            write_json(cache_path, raw)
        return {"added": added, "previous_sha256": expected_bodies_sha256,
                "sha256": digest(cache_path.read_bytes())}


def main() -> int:
    ap = argparse.ArgumentParser(description="Step 1 — 레이어 축 스윕(census + semantic probe)")
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--axis", action="append", default=None, help="특정 축만 (반복 지정)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--structural-only", action="store_true", help="기존 체크포인트에 원문 계층 lexical 조회 기록만 추가")
    ap.add_argument("--structural-spec", action="append", default=None,
                    help="구조 회수를 추가할 spec(반복 지정); 기존 census·프로브는 보존")
    ap.add_argument("--cache-receipted-bodies", action="store_true",
                    help="현행 원장 회수 위치의 누락된 전체 본문 캐시만 읽기 조회로 보강")
    ap.add_argument("--case-dir", type=Path)
    ap.add_argument("--expected-bodies-sha256")
    ap.add_argument("--expected-log-sha256")
    args = ap.parse_args()

    if args.cache_receipted_bodies:
        if (args.axis or args.out or args.structural_only or args.structural_spec
                or not args.case_dir):
            ap.error("--cache-receipted-bodies는 --case-dir 및 검토한 두 SHA와 단독 사용한다")
        result = cache_receipted_bodies(args.case_id, args.case_dir,
                                       args.expected_bodies_sha256, args.expected_log_sha256)
        print(f"본문 캐시 추가 {len(result['added'])}건 · SHA256 {result['sha256']}")
        return 0
    if args.case_dir or args.expected_bodies_sha256 or args.expected_log_sha256:
        ap.error("캐시 보강 인자는 --cache-receipted-bodies와 함께 쓴다")

    if args.structural_only:
        if args.axis or args.out:
            ap.error("--structural-only는 --axis/--out과 함께 쓰지 않는다")
        extend_checkpoint(args.case_id, only_specs=args.structural_spec)
        return 0

    if args.structural_spec:
        ap.error("--structural-spec은 --structural-only와 함께 쓴다")

    sweep, bodies = run(args.case_id, only_axes=args.axis)
    out = Path(args.out) if args.out else log_dir(args.case_id) / "step1_layer_sweep.json"
    # 체크포인트 확장과 같은 순서로 저장한다. 두 파일은 각각 원자 교체되며,
    # 본문 저장 실패 뒤 새 회수 기록만 남는 상태를 피한다. 실패한 실행은 다시 수행한다.
    write_json(log_dir(args.case_id) / BODIES_NAME, bodies)
    write_json(out, sweep)

    for rec in sweep["axes"]:
        print(f"{rec['axis_id']:20s} {rec['verdict']:14s} "
              f"probes={len(rec['probes']):3d} census={len(rec['census']):3d}  {rec['verdict_reason'][:70]}")
    print(f"harvested anchors: {len(sweep['harvested_anchors'])} / round2: {sweep['round2_axes']}")
    print(f"-> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
