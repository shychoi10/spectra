#!/usr/bin/env python3
"""Step 4 — TR·Tdoc의 검토 근거를 회수하고 웹 보강 입력을 관리한다.

Step 1~3 결과에 경쟁 후보·평가 기록을 추가한다. FFS·미결 cue는 해당 문헌 시점의
표지이며 현재 해소 여부는 후속 근거와 별도로 대조한다. 축 verdict와 Step 3의 활동량
집계는 유지한다. Tdoc 시계열 비교는 Step 3에서 읽고 회의번호는 같은 WG 안에서 비교한다.

이 모듈은 웹 요청을 수행하지 않는다. emit_gaps는 보강 조건과 대상을 내보내고,
intake_web는 승인된 세션이 회수한 결과의 형식·출처·대응 관계를 검사한다.
TR 본문은 text, 규격 필터는 trNumber를 사용한다. Tdoc 본문은 content를 사용하며
specNumber 필터를 허용하지 않는다. 어휘 선정은 Step 1의 검색어 구분을 재사용한다.

## Changelog
현재 판본의 동작 계약을 정리합니다.
- 1.3.2: TR·TDoc 검토 근거와 웹 보강 대상을 구성하고, 승인된 세션의 웹 입력을 출처·조건·축에 따라 검사한다.
- 1.3.3: 저장된 회수만 사용하는 --refresh-gaps와 입력 SHA256 대조를 추가한다.
"""
from __future__ import annotations

__version__ = "1.3.3"

import argparse
import copy
import fcntl
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import planning_common
from planning_common import (contract, live_collections, log_dir, qscroll_all, run_cypher,
                    text_field, tokenize, wg_labels, write_json)
import layer_sweep
import plan_doc
from layer_sweep import VERDICT_INCONCLUSIVE


# ---------------------------------------------------------------------------
# 상수 — 일반 3GPP 심의 어휘. feature·spec 리터럴을 두지 않는다(teaching-to-the-test 금지)
# ---------------------------------------------------------------------------

# 역할은 절 제목 대신 본문의 표현으로 분류한다(step_4 문서 절차 3).
# 단독 'candidate'는 'candidate cell' 같은 기술 용어와 구분하기 어려우므로
# 후보 표지에 포함하지 않는다. 아래 목록의 제안·선택지 표현을 사용한다.
_ROLE_CUES: dict = {
    # 우선순위 — FFS 등 미결 표지가 있는 원문을 먼저 분류한다. 현재 해소 여부는 별도 대조한다.
    "open_issue": [
        "ffs", "for further study", "further studied", "is left for", "left for future",
        "to be determined", "not concluded", "open issue", "remains open",
        "further discussion", "deferred to", "in a future release", "later release",
    ],
    "agreement": [
        "it was agreed", "was agreed", "were agreed", "it is agreed", "agreement was",
        "agreements", "is concluded", "it is concluded", "conclusion is", "consensus",
        "as a conclusion", "the following was agreed",
    ],
    "evaluation": [
        "evaluation result", "evaluation results", "simulation result",
        "simulation results", "performance evaluation", "evaluation assumption",
        "observation", "compared with", "compared to", "in terms of latency",
        "gain over", "link level", "system level",
    ],
    "candidate": [
        "candidate solution", "candidate scheme", "candidate approach",
        "candidate option", "alternative", "alt 1", "alt1", "alt 2", "alt2",
        "option 1", "option 2", "opt 1", "opt 2", "proposal", "proposed solution",
        "solution 1", "solution 2", "two options", "the following options",
    ],
}
_ROLE_PRECEDENCE = ("open_issue", "agreement", "evaluation", "candidate")

# 3GPP study item 코드 명명 규약. 그래프에 study→work item 계보 엣지가 없으므로
# 전이는 코드 명명과 시계열로 **유도**하며, 유도했다는 사실을 기록에 남긴다.
_STUDY_ITEM_PREFIX = "FS_"


def _role_surfaces() -> dict:
    """축 지도에서 study role 토큰별 독자 표기를 읽는다."""
    d = (planning_common.load_axis_map().get("audience_vocabulary") or {}).get("study_role_surface") or {}
    return {str(k): str(v).strip() for k, v in d.items() if str(v).strip()} \
        if isinstance(d, dict) else {}

_RE_URL = re.compile(r"https?://", re.IGNORECASE)
_RE_CHUNKID = re.compile(r"\b[0-9]{2}\.[0-9]{3}-[0-9A-Za-z.\-]+-[0-9]{3}\b|\b[A-Z][0-9]-[0-9]{6,7}-[0-9]{3}\b")

_Q_STUDY_ITEMS = """
MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem)
WHERE toLower(w.workItemCode) STARTS WITH toLower($prefix)
  AND ANY(tok IN $stems WHERE toLower(w.workItemCode) CONTAINS tok)
OPTIONAL MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
RETURN w.workItemCode AS code, count(DISTINCT t) AS tdocs,
       min(m.meetingNumberInt) AS first_meeting, max(m.meetingNumberInt) AS last_meeting
ORDER BY tdocs DESC
"""


# ---------------------------------------------------------------------------
# 컬렉션 계약 자가검사
# ---------------------------------------------------------------------------

def collections_of(kind: str) -> dict:
    """선언된 파티션별 컬렉션을 반환한다. 없는 파티션도 누락 상태를 확인할 수 있게 남긴다."""
    parts = list(contract(kind).get("partitions") or [])
    live = set(live_collections())
    present, missing = [], []
    for p in parts:
        name = f"{p.replace('_', '').lower()}_{kind}"
        (present if name in live else missing).append(name)
    return {"kind": kind, "declared_partitions": parts, "present": present,
            "missing": missing, "body_field": contract(kind).get("body_field"),
            "spec_field": contract(kind).get("spec_field")}


def filter_key_selfcheck() -> dict:
    """Tdoc 컬렉션 계약의 spec_field가 null인지 확인하고, 아니면 예외를 발생시킨다."""
    tr_field = contract("tr_sections").get("spec_field")
    td_field = contract("tdoc_chunks").get("spec_field")
    if tr_field != "trNumber":
        raise ValueError(f"tr_sections spec_field 계약 위반: {tr_field!r} (기대 'trNumber')")
    if td_field is not None:
        raise ValueError(f"tdoc_chunks spec_field 가 null 이 아님: {td_field!r} — "
                         "spec 필터가 붙으면 예외 없이 0건이 된다")
    return {
        "tr_sections.spec_field": tr_field,
        "tdoc_chunks.spec_field": td_field,
        "tr_sections.body_field": contract("tr_sections").get("body_field"),
        "tdoc_chunks.body_field": contract("tdoc_chunks").get("body_field"),
        "spec_filter_applied": False,
        "note": "이 Step 은 feature 어휘 프로브이므로 두 계열 모두 spec 필터를 걸지 않는다. "
                "specNumber 키는 어느 질의에도 등장하지 않는다.",
    }


def _guard_no_spec_filter(collection: str, must: list) -> None:
    """`specNumber` 가 tr/tdoc 질의 필터에 섞이면 즉시 끊는다."""
    for cond in must or []:
        if cond.get("key") == "specNumber":
            raise ValueError(f"{collection}: specNumber 필터 금지 — 조용한 0건의 원인")


# ---------------------------------------------------------------------------
# 보강 대상 선정 (step_4 절차 1)
# ---------------------------------------------------------------------------

def select_targets(sweep: dict) -> list:
    """모든 축에 대해 선정 여부와 사유를 기록한다."""
    out = []
    for ax in sweep.get("axes") or []:
        v = ax.get("verdict")
        used = sum(1 for p in ax.get("probes") or [] for h in p.get("hits") or []
                   if h.get("disposition") == "used")
        if v == planning_common.VERDICT_OUT_OF_CORPUS:
            role, reason = "primary", "적재 범위 밖 — 웹 보강 조건 ① 대상"
        elif v == planning_common.VERDICT_ABSENT:
            role, reason = "primary", "corpus 안 결손 — 왜 없는지(아직 study 단계인가/다른 축 흡수)를 TR 에서 찾는다"
        elif v == VERDICT_INCONCLUSIVE:
            role, reason = "primary", ("어휘 갈래 미소진 — 이 Step 은 소진을 대신하지 않는다. "
                                       "Step 1 로 되돌릴 축(TR 배경을 붙여 정리된 것처럼 만들지 않는다)")
        else:
            role = "background"
            reason = (f"축 근거 회수됨(used hit {used}건) — 의사결정 배경이 필요한 자리에 "
                      "TR 배경을 붙인다. verdict 는 불변")
        out.append({"axis_id": ax.get("axis_id"), "verdict": v, "used_hits": used,
                    "role": role, "reason": reason,
                    "return_to_step1": v == VERDICT_INCONCLUSIVE})
    return out


# ---------------------------------------------------------------------------
# 프로브 어휘 선정 — Step 1 어휘를 그대로 쓰되 어느 term 을 돌렸는지 기록한다
# ---------------------------------------------------------------------------

def term_selection(vocab: dict, tr_collections: list) -> dict:
    """TR census로 검색어를 선택하고 선택 기록을 반환한다. Tdoc census는 수행하지 않는다.

    기존 측정에서 41 term × 6 TR 컬렉션은 2.5초였고, ran2_tdoc_chunks의 LTM exact count는
    18.69초였다. 이는 당시 측정값이다. Tdoc은 census 없이 의미검색으로 조회하며,
    Tdoc 검색 결과 0건을 census에 근거한 부재 판정으로 사용하지 않는다."""
    idents = layer_sweep.identity_terms(vocab)
    acronyms = list(vocab.get("acronym") or [])
    rows, selected, skipped = [], [], []
    for term in idents:
        toks = tokenize(term)
        hit_cols = []
        for col in tr_collections:
            r = planning_common.count_matched_total(col, None, toks, kind="tr_sections")
            rows.append({"collection": col, "term": term, "matched": r["matched"],
                         "total": r["total"], "text_field": r["text_field"]})
            if r["matched"]:
                hit_cols.append({"collection": col, "matched": r["matched"], "total": r["total"]})
        if hit_cols or term in acronyms:
            selected.append(term)
        else:
            skipped.append({"term": term,
                            "reason": "TR 파티션 전량 census matched=0 ∧ 약어 갈래 아님 — "
                                      "TR 프로브 대상에서 제외(census 근거 부착)"})
    return {
        "rule": ("TR은 census matched>0 인 식별 어휘와 약어 갈래 전량을 프로브한다. "
                 "Tdoc은 Step 1 식별 어휘 전량을 프로브한다. TR의 census 0건을 Tdoc에 적용하지 않는다."),
        "identity_terms": len(idents),
        "selected": selected,
        "selected_by_kind": {"tr_sections": selected, "tdoc_chunks": idents},
        "skipped": skipped,
        "tr_census": rows,
        "tdoc_census": {
            "run": False,
            "reason": ("100만 chunk 규모 컬렉션의 exact count + MatchText 는 전수 스캔이라 "
                       "term 당 십수 초가 걸린 기존 측정(ran2_tdoc_chunks/'LTM' 18.69초)이 있다. "
                       "Tdoc은 식별 어휘 전량을 의미검색으로 프로브한다."),
            "consequence": "Tdoc 프로브의 0건은 부재 근거가 아니다(census 미부착).",
        },
    }


# ---------------------------------------------------------------------------
# role 라벨링 — 본문 cue 기반
# ---------------------------------------------------------------------------

def role_of(body: str) -> tuple:
    """(role, cue). cue 미검출이면 (None, None) — 추정으로 role 을 붙이지 않는다.

    같은 절에 합의 문구와 FFS 가 함께 있으면 `open_issue` 표지를 우선 기록한다.
    이 분류는 해당 원문의 cue를 나타내며 현재 미해소 상태를 판정하지 않는다.
    """
    low = (body or "").lower()
    for role in _ROLE_PRECEDENCE:
        for cue in _ROLE_CUES[role]:
            if re.search(r"(?<![0-9a-z])" + re.escape(cue) + r"(?![0-9a-z])", low):
                return role, cue
    return None, None


def anchor_attribution(step2: dict | None, idents: list) -> dict:
    """Step 2 조인 기록에서 feature 식별 앵커별 축 색인을 구성한다.

    일반 형식 어휘는 Step 1 식별 검사로 제외하며, 별도 앵커를 새로 추출하지 않는다."""
    index: dict = {}
    for j in (step2 or {}).get("cross_layer_joins") or []:
        anchor = (j.get("anchor") or "").strip()
        if not anchor or not layer_sweep._identity_hit(anchor, idents):
            continue
        slot = index.setdefault(anchor.lower(), {"anchor": anchor, "axes": {}})
        for p in j.get("pairs") or []:
            ax = p.get("axis")
            if ax:
                slot["axes"].setdefault(ax, p.get("chunkId"))
    rx = None
    if index:
        terms = sorted(index, key=len, reverse=True)
        rx = re.compile(r"(?<![0-9a-z])(" + "|".join(re.escape(t) for t in terms)
                        + r")(?![0-9a-z])")
    return {"index": index, "re": rx,
            "feature_anchors": len(index),
            "note": ("Step 2 조인 앵커 중 feature 식별 어휘만 — 일반 형식 어휘 앵커는 축 변별력이 "
                     "없어 제외")}


def related_axes(body: str, axis_specs: dict, anchors: dict | None = None) -> tuple:
    """본문에서 대상 spec 번호 또는 Step 2 feature 앵커가 verbatim 일치하는 축을 모두 반환한다.

    각 축은 독립적으로 대조한다. Step 2 입력이 없으면 spec 번호 일치만 사용한다."""
    body = body or ""
    hits: dict = {}
    for axis_id, specs in axis_specs.items():
        for spec in specs:
            if spec and re.search(r"(?<![0-9.])" + re.escape(spec)
                                  + r"(?![0-9]|\.\d|-\d)", body):
                hits[axis_id] = {"axis_id": axis_id, "via": "spec_number",
                                 "basis": f"본문에 축 대상 표준 번호 {spec!r} 표기가 그대로 있음"}
                break

    rx = (anchors or {}).get("re")
    if rx is not None:
        found = sorted({mo.group(1) for mo in rx.finditer(body.lower())})
        index = anchors["index"]
        for axis_id in axis_specs:
            if axis_id in hits:
                continue
            for key in found:
                chunk_id = (index.get(key) or {}).get("axes", {}).get(axis_id)
                if chunk_id:
                    hits[axis_id] = {
                        "axis_id": axis_id, "via": "join_anchor",
                        "basis": (f"본문에 연결 지점 {index[key]['anchor']!r} 표기가 그대로 있고 "
                                  f"같은 연결 지점이 축 회수 본문 {chunk_id} 에도 그대로 있음"
                                  f"(Step 2 조인 기록)"),
                    }
                    break

    out = [hits[a] for a in axis_specs if a in hits]
    if not out:
        return [], ("본문에 어느 레이어의 대상 표준 번호도, 레이어 근거 본문과 공유하는 feature 연결 "
                    "지점도 그대로 있지 않음 — 레이어 무관 일반 배경")
    return out, (f"{len(out)}개 축 귀속(" + ", ".join(f"{d['axis_id']}:{d['via']}" for d in out)
                 + ") — 각 축의 근거는 서로 독립으로 본문에 그대로 있음")


# ---------------------------------------------------------------------------
# 프로브
# ---------------------------------------------------------------------------

def _payload_index(collection: str, chunk_ids: list) -> dict:
    """chunkId별 payload를 배치 조회하며 누락·상이한 중복 신원을 거부한다."""
    out = {}
    if any(not isinstance(c, str) or not c.strip() for c in chunk_ids):
        raise ValueError(f"{collection}: 비어 있지 않은 문자열 chunkId 필요")
    ids = list(dict.fromkeys(chunk_ids))
    for i in range(0, len(ids), 128):
        batch = ids[i:i + 128]
        must = [{"key": "chunkId", "match": {"any": batch}}]
        _guard_no_spec_filter(collection, must)
        for pl in qscroll_all(collection, must, page=len(batch)):
            if not isinstance(pl, dict):
                raise ValueError(f"{collection}: payload 객체 필요")
            key = pl.get("chunkId")
            if key not in batch:
                raise ValueError(f"{collection}: 요청한 chunkId와 다른 payload 응답")
            if key in out and out[key] != pl:
                raise ValueError(f"{collection}: 같은 chunkId의 payload가 서로 다름: {key}")
            out[key] = pl
        missing = set(batch) - out.keys()
        if missing:
            raise ValueError(f"{collection}: payload 미회수: {', '.join(sorted(missing))}")
    return out


def probe_collection(collection: str, kind: str, term: str, idents: list, top: int = 16) -> dict:
    """spec 필터 없이 의미검색을 한 번 수행한다."""
    _guard_no_spec_filter(collection, planning_common.spec_condition(None, kind))
    rec = layer_sweep._probe_semantic(collection, None, kind, term, idents, top=top)
    rec["spec_filter"] = None
    return rec


def _element(hit: dict, collection: str, kind: str, term: str, payload: dict,
             axis_specs: dict, anchors: dict | None = None) -> dict:
    """study.trs[] 원소 1개. Tdoc 도 같은 구조를 쓰되 `tr` 자리에 tdocNumber 를 적는다."""
    chunk_id = hit.get("chunkId")
    if not isinstance(chunk_id, str) or not chunk_id.strip() or payload.get("chunkId") != chunk_id:
        raise ValueError(f"{collection}: 검색 hit와 payload의 chunkId 불일치")
    body = planning_common.body_of(payload, collection, kind)
    if hit.get("_body") != body:
        raise ValueError(f"{collection}/{chunk_id}: 검색 본문과 payload 본문 불일치")
    spec = payload.get("specNumber") or payload.get("trNumber")
    destination = plan_doc.destination_of(payload)
    if (hit.get("spec") != spec or hit.get("sectionNumber") != payload.get("sectionNumber")
            or (hit.get("destinationKind") or "", hit.get("destination") or "") != destination):
        raise ValueError(f"{collection}/{chunk_id}: 검색 hit와 payload의 문서·위치 불일치")
    disp, reason = hit.get("disposition"), hit.get("reason")
    role, cue = role_of(body)
    if disp == "used" and not role:
        disp = "dropped"
        reason = ("본문에 feature 검색어는 있으나 심의 성격을 가르는 표현(후보·평가·합의·미결) 없음 — "
                  "성격 없이 인용 금지(절 제목 추정 금지). 본문을 읽어 성격을 정하는 일은 기계가 하지 않는다")
    axes, axes_note = related_axes(body, axis_specs, anchors)
    if kind == "tr_sections":
        ident = payload.get("trNumber")
    else:
        ident = (payload or {}).get("tdocNumber")
    return {
        "tr": ident,
        "collection": collection,
        "chunkId": hit.get("chunkId"),
        "section": payload.get("sectionNumber"),
        # 문서 내 위치의 종류와 값을 보존한다. 절 번호가 없는 TDoc도 같은 필드로 기록한다.
        **dict(zip(("destinationKind", "destination"),
                   destination)),
        "role": role,
        "role_cue": cue,
        "score": hit.get("score"),
        "disposition": disp,
        "reason": reason,
        "related_axes": axes,
        "related_axes_note": axes_note,
        "query": term,
        "release": (payload or {}).get("release"),
        "meeting": (payload or {}).get("meetingId"),
        "agenda_item": (payload or {}).get("agendaItem"),
    }


def sweep_study(vocab: dict, selection: dict, sweep: dict, step2: dict | None = None) -> tuple:
    """선정 term과 TR·Tdoc 컬렉션을 조회해 원소 목록·프로브 기록·0건 분류를 반환한다.

    related_axes로 축을 대응시키며 Step 2 입력이 없으면 spec 번호 일치만 사용한다."""
    idents = layer_sweep.identity_terms(vocab)
    axis_specs = {a["axis_id"]: list(a.get("specs") or []) for a in sweep.get("axes") or []}
    anchors = anchor_attribution(step2, idents)
    tr = collections_of("tr_sections")
    td = collections_of("tdoc_chunks")

    elements, probes, zeros = [], [], []
    for kind, cols in (("tr_sections", tr["present"]), ("tdoc_chunks", td["present"])):
        for col in cols:
            pending = []
            terms = selection.get("selected_by_kind", {}).get(
                kind, idents if kind == "tdoc_chunks" else selection["selected"])
            for term in terms:
                rec = probe_collection(col, kind, term, idents)
                probes.append({k: v for k, v in rec.items() if k != "hits"}
                              | {"hits": len(rec["hits"])})
                if not rec["hits"]:
                    zeros.append({"collection": col, "query": term, "kind": kind,
                                  "classification": "true_miss",
                                  "reason": ("spec 필터 미적용(계약 자가검사 통과) ∧ 본문 키 "
                                             f"{text_field(col, kind)!r} 사용 — 필터 오용 0건이 아니라 "
                                             "의미검색 실제 미회수")})
                pending.append((term, rec["hits"]))
            ids = [h.get("chunkId") for _, hits in pending for h in hits]
            pidx = _payload_index(col, ids)
            for term, hits in pending:
                for h in hits:
                    elements.append(_element(h, col, kind, term,
                                             pidx.get(h.get("chunkId")) or {}, axis_specs,
                                             anchors))
    return elements, probes, {"zero_results": zeros, "collections": {"tr": tr, "tdoc": td},
                              "anchor_attribution": {k: v for k, v in anchors.items()
                                                     if k not in ("index", "re")}}


# ---------------------------------------------------------------------------
# study → work item 전이 (step_4 절차 4) — 유도 판정임을 기록에 남긴다
# ---------------------------------------------------------------------------

def _stems(codes: list) -> list:
    """대응 WI 코드에서 대조용 어간을 뽑는다(숫자 접미·release 접미 제거)."""
    out = []
    for code in codes or []:
        for tok in re.split(r"[_\-]", str(code)):
            if re.fullmatch(r"(?:r|rel|release)\d*", tok, re.IGNORECASE):
                continue
            t = re.sub(r"\d+$", "", tok).lower()
            if len(t) >= 3 and t not in ("core", "perf", "nr"):
                out.append(t)
    return sorted(set(out))


def _meeting_number(value) -> int | None:
    """meetingNumberInt의 정수 값만 순서 비교에 쓴다."""
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def study_to_wi(step0: dict, step3: dict | None) -> dict:
    """study item(`FS_` 계열)과 대응 WI 의 연결을 코드 명명 + 시계열로 유도한다.

    🔴 그래프에 계보 엣지가 없다. 여기서 나오는 것은 **유도 판정**이고, 그래프에서 읽은
    사실과 같은 어조로 쓰면 뒤에서 구분되지 않으므로 `derived: true` 를 붙인다.
    대응 WI 쪽 시계열은 Step 3 산출물에서 WG별로 읽는다(활동량 재집계 금지).
    회의번호의 순서는 같은 WG 안에서만 비교한다.
    """
    wb = step0.get("wi_binding") or {}
    codes = list(wb.get("codes") or [])
    stems = _stems(codes)
    rec = {"derived": True, "bound_codes": codes, "stems": stems,
           "method": ("WorkItem 코드 접두 FS_ ∧ 연결 코드 어간 포함 → 후보. 계보 엣지가 아니라 "
                      "명명 규약과 Tdoc 회의 시계열로 유도한 판정"),
           "candidates": [], "bound_timeline": {}, "errors": {}, "note": ""}
    if not codes or not stems:
        rec["note"] = "연결 코드 부재 — study 전이 유도 불가(SKIP)"
        return rec
    for wg in wg_labels():
        try:
            rows = run_cypher(wg, _Q_STUDY_ITEMS, prefix=_STUDY_ITEM_PREFIX, stems=stems)
        except Exception as e:
            rec["errors"][wg] = f"{type(e).__name__}: {e}"
            continue
        for r in rows:
            rec["candidates"].append({"wg": wg, "code": r.get("code"),
                                      "tdocs": r.get("tdocs"),
                                      "first_meeting": r.get("first_meeting"),
                                      "last_meeting": r.get("last_meeting")})
    if step3:
        by_wg = {}
        for meeting in step3.get("meetings") or []:
            wg = meeting.get("wg")
            number = _meeting_number(meeting.get("meetingNumberInt"))
            if not isinstance(wg, str) or not wg.strip() or number is None:
                continue
            timeline = by_wg.setdefault(wg, {"first_meeting": number, "last_meeting": number})
            timeline["first_meeting"] = min(timeline["first_meeting"], number)
            timeline["last_meeting"] = max(timeline["last_meeting"], number)
        # 단일 WG일 때만 기존 단일 범위 필드에도 값을 싣는다.
        single = next(iter(by_wg.values())) if len(by_wg) == 1 else {}
        rec["bound_timeline"] = {"source": "Step 3 activity.meetings (WG별, 재집계 아님)",
                                 "by_wg": by_wg,
                                 "first_meeting": single.get("first_meeting"),
                                 "last_meeting": single.get("last_meeting")}
    for c in rec["candidates"]:
        bt = rec["bound_timeline"].get("by_wg", {}).get(c["wg"], {}).get("first_meeting")
        first = _meeting_number(c.get("first_meeting"))
        c["precedes_bound_wi"] = None if bt is None or first is None else first < bt
    if not rec["candidates"]:
        rec["note"] = ("study item 조회 오류로 전이 후보를 확인하지 못함 — errors의 WG별 오류를 확인한다"
                       if rec["errors"] else
                       "FS_ 접두 WorkItem 중 연결 코드 어간을 포함하는 항목 0건 — "
                       "study item 전이 미확인(부재 주장 아님: 명명 규약 대조의 한계)")
    return rec


# ---------------------------------------------------------------------------
# 웹 보강 — gap 내보내기와 수납 검증 (모듈은 웹을 호출하지 않는다)
# ---------------------------------------------------------------------------

def emit_gaps(sweep: dict, elements: list, selection: list) -> list:
    """웹 보강 조건과 축·대상 정보를 gap 목록으로 내보낸다.

    corpus 밖 spec 식별 확인과 배경·일정·경쟁 구도 보강 조건을 구분한다.
    실제 웹 회수는 승인된 세션에서 수행한다."""
    by_axis = {}
    for e in elements:
        if e.get("disposition") != "used":
            continue
        for d in e.get("related_axes") or []:
            by_axis.setdefault(d["axis_id"], []).append(e["role"])
    gaps = []
    for sel in selection:
        ax = sel["axis_id"]
        specs = next((a.get("specs") for a in sweep.get("axes") or []
                      if a.get("axis_id") == ax), []) or []
        if sel["verdict"] == planning_common.VERDICT_OUT_OF_CORPUS:
            gaps.append({
                "gap_id": f"{ax}.out_of_corpus", "condition": "①", "axis_id": ax,
                "gap": (f"레이어 `{ax}` 의 대상 표준 계열이 SPECTRA 수집 범위 밖이라"
                        f"({planning_common.names(specs)}), 인용된 표준 번호·절 번호를 수집 범위 안의 "
                        "원문으로 확인할 수 없다"),
                "what_to_confirm": ("인용된 표준 번호 자신의 문서에서 해당 절 번호와 제목을 "
                                    "원문 그대로 확인(같은 계열의 다른 문서나 상위 목록 인용으로 "
                                    "대체 금지)"),
                "status": "open",
            })
        elif sel["verdict"] == planning_common.VERDICT_RECOVERED:
            roles = set(by_axis.get(ax) or [])
            if not (roles & {"candidate", "evaluation"}):
                # role 은 기계 토큰이다. 이 산문은 산출물 본문에 그대로 실리므로
                # 선언된 독자 표기로 옮겨 적는다(옮길 표기가 없으면 그대로 두고 게이트가 잡는다).
                rsur = _role_surfaces()
                shown = [rsur.get(r, r) for r in sorted(roles)]
                gaps.append({
                    "gap_id": f"{ax}.background", "condition": "②", "axis_id": ax,
                    "gap": (f"레이어 `{ax}` 의 의사결정 배경을 이번 TR·Tdoc 검색에서 확인하지 못했다"
                            f"(찾은 근거의 성격: {planning_common.names(shown)}). "
                            "이는 이번 검색 결과이며 수집 범위 전체의 배경 부재를 판정하는 값은 아니다"),
                    "what_to_confirm": (f"레이어 `{ax}` 의 기존 TS·CR 근거에 담긴 변경 이유 · 회의 · 논의 순서를 먼저 대조한다. "
                                        "추가 배경 확인이 필요하면 웹 검색 조건 ②에 해당하는지 판단한다"),
                    "requires_gap_review": True,
                    "status": "open",
                })
        elif sel["verdict"] == VERDICT_INCONCLUSIVE:
            gaps.append({
                "gap_id": f"{ax}.inconclusive", "condition": None, "axis_id": ax,
                "gap": "검색 어휘 갈래를 다 쓰지 않음",
                "what_to_confirm": "없음 — 웹 대상 아님. Step 1 로 되돌려 갈래를 소진한다",
                "status": "return_to_step1",
            })
    return gaps


def intake_web(records: list, gaps: list) -> tuple:
    """승인된 Claude·Codex 세션이 직접 회수한 웹 근거와 실행 주체를 수납한다.

    HTTP(S) 출처·verbatim, 내보낸 gap의 키·조건·축, chunkId 혼입을 검사한다.
    배경 보강 후보에는 조건 ② 적용 근거(condition_justification)를 요구하고 보존한다.
    그 근거의 의미는 승인된 에이전트가 원문과 대조한다. 요약을 verbatim 으로
    적었는지는 기계로 판정할 수 없으므로 여기서 걸리지 않는다 — 그 확인은 왕복 확인
    (step_4 검증 8) 에서 사람이 한다.
    """
    if not isinstance(gaps, list):
        raise ValueError("내보낸 gap 목록은 리스트여야 합니다")
    exported = {}
    for gap in gaps:
        if not isinstance(gap, dict) or not isinstance(gap.get("gap_id"), str) or not gap["gap_id"]:
            raise ValueError("내보낸 gap에는 비어 있지 않은 gap_id가 필요합니다")
        if gap["gap_id"] in exported:
            raise ValueError(f"내보낸 gap_id가 중복되었습니다: {gap['gap_id']}")
        exported[gap["gap_id"]] = gap
    if records is None:
        records = []
    if not isinstance(records, list):
        raise ValueError("웹 근거 수납 입력은 리스트여야 합니다")
    accepted, rejected = [], []
    for r in records:
        if not isinstance(r, dict):
            rejected.append({"record": r, "errors": ["웹 근거 항목은 객체여야 합니다"]})
            continue
        errs = []
        values = {}
        for field in ("gap", "url", "verbatim", "retrieved_by", "gap_id", "axis_id"):
            value = r.get(field)
            if not isinstance(value, str):
                errs.append(f"{field} 문자열 필요")
                value = ""
            values[field] = value.strip()
        gap, url, vb = (values[key] for key in ("gap", "url", "verbatim"))
        by, gid = values["retrieved_by"], values["gap_id"]
        if not gap:
            errs.append("gap 공백 — 무엇이 없어서 나갔는지 미기재")
        if not url:
            errs.append("url 공백 — 재현 불가")
        else:
            try:
                parsed_url = urlsplit(url)
                valid_url = parsed_url.scheme.lower() in {"http", "https"} and bool(parsed_url.hostname)
                if any(char.isspace() for char in url):
                    valid_url = False
            except ValueError:
                valid_url = False
            if not valid_url:
                errs.append("url은 호스트를 포함한 HTTP(S) 주소여야 합니다")
        if not vb:
            errs.append("verbatim 공백 — 근거 아님")
        if by not in {"claude-direct", "codex-direct"}:
            errs.append(f"retrieved_by={by!r} — 실제 회수 주체 'claude-direct' 또는 'codex-direct' 필요")
        if r.get("condition") not in ("①", "②"):
            errs.append("condition 미귀속 — 조건 ①·② 중 하나에 붙지 않으면 corpus 회수를 웹으로 대체한 것")
        source = exported.get(gid)
        justification = None
        if source is None:
            errs.append(f"gap_id {gid!r} 가 내보낸 gap 목록에 없음")
        else:
            if source.get("condition") not in ("①", "②") or source.get("status") != "open":
                errs.append("gap_id가 웹 보강 대상으로 내보낸 열린 gap이 아님")
            if r.get("condition") != source.get("condition"):
                errs.append("condition이 내보낸 gap의 조건과 다름")
            if not values["axis_id"] or values["axis_id"] != source.get("axis_id"):
                errs.append("axis_id가 내보낸 gap의 축과 다름")
            if source.get("requires_gap_review"):
                rationale = r.get("condition_justification")
                if not isinstance(rationale, str) or not rationale.strip():
                    errs.append("condition_justification 필요 — 회수된 결과값과 배경 확인 필요성을 대조해 기록")
                else:
                    justification = rationale.strip()
        if _RE_CHUNKID.search(vb) or _RE_CHUNKID.search(gap):
            errs.append("chunkId 혼입 — corpus 안/밖 경계 위반")
        if errs:
            rejected.append({"record": r, "errors": errs})
            continue
        accepted.append({"gap": gap, "url": url, "verbatim": vb,
                         "retrieved_by": by,
                         "condition": r.get("condition"), "gap_id": gid,
                         "axis_id": values["axis_id"],
                         **({"condition_justification": justification} if justification else {})})
    return accepted, rejected


# ---------------------------------------------------------------------------
# 검증 (step_4 문서 §검증 3~6)
# ---------------------------------------------------------------------------

def verdict_invariance(before: dict, sweep: dict) -> dict:
    now = {a.get("axis_id"): a.get("verdict") for a in sweep.get("axes") or []}
    diff = {k: [before.get(k), now.get(k)] for k in set(before) | set(now)
            if before.get(k) != now.get(k)}
    return {"changed": diff, "invariant": not diff,
            "note": "이 Step 은 verdict 를 쓰지 않는다. diff 가 있으면 study·web 근거가 축 판정에 샌 것"}


def isolation_check(elements: list, web: list) -> dict:
    url_in_study = [e["chunkId"] for e in elements
                    if _RE_URL.search(json.dumps(e, ensure_ascii=False))]
    chunk_in_web = [w.get("url") for w in web
                    if _RE_CHUNKID.search(json.dumps(w, ensure_ascii=False))]
    return {"url_in_study": url_in_study, "chunkid_in_web": chunk_in_web,
            "isolated": not url_in_study and not chunk_in_web}


def agreement_crosscheck(elements: list, sweep: dict) -> list:
    """합의와 대조할 TS 절 후보를 세며, 내용 일치 여부는 후속 원문 대조에 맡긴다."""
    ts_used = {a.get("axis_id"): len({(p.get("collection"), h["chunkId"])
                                     for p in a.get("probes") or []
                                     if p.get("collection_kind") == "sections" and p.get("collection")
                                     for h in p.get("hits") or []
                                     if h.get("disposition") == "used" and h.get("chunkId")})
               for a in sweep.get("axes") or []}
    out = []
    for e in elements:
        if e.get("role") != "agreement" or e.get("disposition") != "used":
            continue
        axes = [d["axis_id"] for d in e.get("related_axes") or []]
        hits = {ax: ts_used.get(ax, 0) for ax in axes}
        candidates = [ax for ax in axes if ts_used.get(ax)]
        out.append({"chunkId": e["chunkId"], "related_axes": axes,
                    "ts_used_hits": hits,
                    "ts_evidence_available": bool(candidates),
                    "ts_candidate_axes": candidates,
                    "ts_corroborated": None,
                    "corroborated_axes": [],
                    "requires_source_comparison": True,
                    "note": ("관련 축의 TS 절 후보를 원문 합의·후속 CR과 대조해 규범 반영 여부를 확인한다. "
                             "후보 회수만으로 내용 일치가 확인되지는 않는다.") if candidates else
                            "관련 축의 TS 절 후보가 회수되지 않았다. 규범 반영 여부는 후속 원문 대조로 확인한다."})
    return out


# ---------------------------------------------------------------------------
# 실행
# ---------------------------------------------------------------------------

def run(case_id: str, step0: dict | None = None, sweep: dict | None = None,
        step2: dict | None = None, step3: dict | None = None,
        web_records: list | None = None) -> dict:
    d = log_dir(case_id)
    if step0 is None:
        step0 = json.loads((d / "step0_feature_resolve.json").read_text(encoding="utf-8"))
    if sweep is None:
        sweep = json.loads((d / "step1_layer_sweep.json").read_text(encoding="utf-8"))
    if step2 is None:
        p = d / "step2_cross_layer_join.json"
        step2 = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    if step3 is None:
        p = d / "step3_wi_activity.json"
        step3 = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    if web_records is None:
        p = d / "step4_web_intake.json"
        web_records = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    checks = {"filter_key_selfcheck": filter_key_selfcheck()}
    before = {a.get("axis_id"): a.get("verdict") for a in sweep.get("axes") or []}

    vocab = layer_sweep.vocabulary(step0)
    tr = collections_of("tr_sections")
    sel_terms = term_selection(vocab, tr["present"])
    targets = select_targets(sweep)
    elements, probes, meta = sweep_study(vocab, sel_terms, sweep, step2)
    transition = study_to_wi(step0, step3)
    gaps = emit_gaps(sweep, elements, targets)
    accepted, rejected = intake_web(web_records, gaps)

    checks["verdict_invariance"] = verdict_invariance(before, sweep)
    checks["isolation"] = isolation_check(elements, accepted)
    checks["agreement_crosscheck"] = agreement_crosscheck(elements, sweep)
    checks["zero_results"] = meta["zero_results"]
    checks["collections"] = meta["collections"]
    checks["anchor_attribution"] = meta["anchor_attribution"]
    checks["web_intake_rejected"] = rejected

    used = [e for e in elements if e.get("disposition") == "used"]
    return {
        "case_id": case_id,
        "feature_keyword": step0.get("feature_keyword"),
        "selection": targets,
        "term_selection": sel_terms,
        "probes": probes,
        "study": {"trs": elements},
        "study_to_wi": transition,
        "gaps": gaps,
        "web_reinforcement": accepted,
        "summary": {"elements": len(elements), "used": len(used),
                    "roles": {r: sum(1 for e in used if e.get("role") == r)
                              for r in _ROLE_PRECEDENCE},
                    "axis_attributed": sum(1 for e in used if e.get("related_axes")),
                    "attribution_by_via": {
                        v: sum(1 for e in used for d in e.get("related_axes") or []
                               if d.get("via") == v)
                        for v in ("spec_number", "join_anchor")},
                    "gaps_open": sum(1 for g in gaps if g["status"] == "open")},
        "checks": checks,
    }


def refresh_gaps(record: dict, sweep: dict) -> dict:
    """회수·판정·본문을 유지하고 저장된 근거에서 미확인 항목만 다시 도출한다."""
    if not record.get("case_id") or record.get("case_id") != sweep.get("case_id"):
        raise ValueError("저장된 Step 1과 Step 4의 case_id가 일치해야 합니다")
    selected = record.get("selection") or []
    current = {a.get("axis_id"): a.get("verdict") for a in sweep.get("axes") or []}
    prior = {a.get("axis_id"): a.get("verdict") for a in selected}
    if not current or len(prior) != len(selected) or prior != current:
        raise ValueError("저장된 Step 4 선정 축·판정이 Step 1과 다릅니다. 회수 입력을 검토하세요")
    checks = record.get("checks") or {}
    if (checks.get("verdict_invariance", {}).get("invariant") is not True
            or checks.get("isolation", {}).get("isolated") is not True
            or checks.get("web_intake_rejected")):
        raise ValueError("기존 Step 4의 판정·출처 경계·웹 수납 오류를 먼저 해결해야 합니다")
    gaps = emit_gaps(sweep, record.get("study", {}).get("trs") or [], selected)
    _, rejected = intake_web(record.get("web_reinforcement") or [], gaps)
    if rejected:
        raise ValueError("재도출한 gap 조건에 기존 웹 근거가 맞지 않습니다. 웹 입력을 재검토하세요")
    result = copy.deepcopy(record)
    result["gaps"] = gaps
    result.setdefault("summary", {})["gaps_open"] = sum(g["status"] == "open" for g in gaps)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description="Step 4 — study 축(TR·Tdoc) 회수 + 웹 gap 인터페이스")
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--refresh-gaps", action="store_true", help="DB·웹 조회 없이 저장된 회수에서 gap만 재도출")
    ap.add_argument("--expected-sha256", help="--refresh-gaps 대상 Step 4의 검토 당시 SHA256")
    args = ap.parse_args()

    if args.refresh_gaps:
        if args.out:
            ap.error("--refresh-gaps는 현행 입력을 갱신하므로 --out과 함께 사용하지 않습니다")
        d = planning_common.log_dir_ro(args.case_id)
        path, sweep_path = d / "step4_study_web.json", d / "step1_layer_sweep.json"
        if path.is_symlink() or sweep_path.is_symlink():
            ap.error("오프라인 입력은 일반 파일이어야 합니다")
        with path.open("rb") as stream:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            original, sweep_raw = stream.read(), sweep_path.read_bytes()
            if args.expected_sha256 != hashlib.sha256(original).hexdigest():
                ap.error("Step 4 SHA256이 검토 당시 값과 다릅니다")
            res = refresh_gaps(json.loads(original), json.loads(sweep_raw))
            if res.get("case_id") != args.case_id:
                ap.error("저장된 회수 case_id와 요청한 case_id가 다릅니다")
            res["gap_derivation"] = {
                "operation": "offline_refresh",
                "source_step4_sha256": hashlib.sha256(original).hexdigest(),
                "source_step1_sha256": hashlib.sha256(sweep_raw).hexdigest(),
                "producer_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            }
            if path.read_bytes() != original or sweep_path.read_bytes() != sweep_raw:
                raise ValueError("gap 도출 중 회수 입력이 바뀌었습니다")
            write_json(path, res)
            write_json(d / "step4_web_gaps.json", res["gaps"])
        print(f"offline gap refresh: {len(res['gaps'])}건 — 회수·본문·점수·판정 유지")
        return 0
    if args.expected_sha256:
        ap.error("--expected-sha256은 --refresh-gaps와 함께 사용합니다")
    res = run(args.case_id)
    d = log_dir(args.case_id)
    out = Path(args.out) if args.out else d / "step4_study_web.json"
    write_json(out, res)
    write_json(d / "step4_web_gaps.json", res["gaps"])

    s = res["summary"]
    print(f"elements={s['elements']} used={s['used']} roles={s['roles']}")
    print(f"axis attributed={s['axis_attributed']}/{s['used']} "
          f"via={s['attribution_by_via']} "
          f"feature anchors={res['checks']['anchor_attribution']['feature_anchors']}")
    terms = res["term_selection"]["selected_by_kind"]
    print(f"terms TR={len(terms['tr_sections'])} Tdoc={len(terms['tdoc_chunks'])}/"
          f"{res['term_selection']['identity_terms']}  probes={len(res['probes'])}")
    print(f"gaps open={s['gaps_open']}  web accepted={len(res['web_reinforcement'])} "
          f"rejected={len(res['checks']['web_intake_rejected'])}")
    print(f"verdict invariant={res['checks']['verdict_invariance']['invariant']}  "
          f"isolated={res['checks']['isolation']['isolated']}")
    print(f"-> {out}", file=sys.stderr)
    checks = res["checks"]
    failed = (checks["verdict_invariance"]["invariant"] is not True
              or checks["isolation"]["isolated"] is not True
              or bool(checks["web_intake_rejected"]))
    if failed:
        print("Step 4 검증 실패: 저장된 checks에서 판정·출처 경계·웹 수납 오류를 확인하세요.", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
