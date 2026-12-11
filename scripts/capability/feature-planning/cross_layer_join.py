#!/usr/bin/env python3
"""Step 2 — 서로 다른 축의 회수 본문에서 같은 앵커를 확인해 조인한다.

축 지도가 선언한 식별자 종류와 body_of 본문 선택 규칙을 사용한다.
앵커를 포함한 verbatim span을 두 축 이상에서 확인한 항목만 조인으로 남긴다.
메타데이터 문자열을 본문 span으로 사용하지 않는다. 조인 pair에는 회수 위치를 함께 기록한다.

## Changelog
현재 판본의 동작 계약을 정리합니다.
- 1.4.0: 서로 다른 두 축 이상의 본문에서 확인한 동일 앵커를 조인하고, 원문 구간과 조회 위치를 함께 기록한다.
"""
from __future__ import annotations

__version__ = "1.4.0"

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from planning_common import (ANSWER_PIPELINE, AXIS_MAP_PATH, BODIES_NAME, body_entries, body_of, body_text, load_axis_map,
                    log_dir, names, qscroll, write_json)

sys.path.insert(0, str(ANSWER_PIPELINE)) if str(ANSWER_PIPELINE) not in sys.path else None
import retrieve  # noqa: E402

# 축 지도 anchor_identifier_kinds.id → retrieval_log cross_layer_joins[].kind enum.
# 두 SoT 의 표면형이 다르므로 매핑이 필요하다. 축 지도에 미등록 id 가 생기면
# anchor_kinds() 가 즉시 예외를 던진다(조용한 누락 금지).
_KIND_SCHEMA = {
    "asn1_ie_or_field": "asn1_ie",
    "mac_ce_name": "mac_ce",
    "dci_format_or_field": "dci_field",
    "clause_citation": "clause_citation",
    "signalling_message_or_procedure": "inter_node_message",
}


def anchor_kinds() -> dict:
    """축 지도가 선언한 앵커 종류 → {id: {schema_kind, source_axes}}."""
    out = {}
    for k in load_axis_map().get("anchor_identifier_kinds") or []:
        kid = k["id"]
        if kid not in _KIND_SCHEMA:
            raise KeyError(f"축 지도의 앵커 종류 {kid!r} 가 retrieval_log kind 로 매핑되지 않음")
        out[kid] = {"schema_kind": _KIND_SCHEMA[kid], "source_axes": k.get("source_axes") or []}
    return out


def join_rule() -> str:
    return load_axis_map().get("join_rule") or ""


# ---------------------------------------------------------------------------
# 앵커 추출 — 표면형 morphology 기반 (feature 리터럴 없음)
# ---------------------------------------------------------------------------

_RE_HYPHEN_TOKEN = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)+\b")
_RE_RELEASE_TAG = re.compile(r"^[Rr]el-\d+[a-z]?$")
_RE_CAMEL = re.compile(r"[a-z][A-Z]")
_RE_REL_SUFFIX = re.compile(r"-r\d+[a-z]?$")
# 노드 역할과 이동 범위 자체는 ASN.1 식별자가 아니다. 전체 토큰만 판정하므로
# gNB-DU-UE-F1AP-ID 같은 필드 이름·release 접미사를 가진 IE는 제외하지 않는다.
_RE_NODE_OR_TOPOLOGY = re.compile(
    r"(?:(?:inter|intra)-)?(?:gNB|eNB|ng-eNB)(?:-(?:CU(?:-CP|-UP)?|DU))?s?$")
# MAC CE 이름은 title-case 명사구다. 앞 단어가 전부 대문자 시작일 때만 이름으로 본다
# (소문자 단어를 허용하면 문장 전체를 삼킨다 — 소문자 포함 이름은 미포착 한계).
# 다단어 이름의 낱말 사이 공백은 같은 줄 안에서만 인정한다(`[ \t]`). `\s` 를 쓰면 표
# 칸이 줄바꿈으로 접힌 자리에서 서로 다른 칸의 조각이 한 이름으로 붙는다 — 그렇게 만든
# 표면형은 코퍼스 어디에도 없고, 표의 한 칸에 담기지도 않아 색인에서 조용히 사라진다.
_RE_MAC_CE = re.compile(r"\b((?:[A-Z][A-Za-z0-9\-]*[ \t]+)+MAC[ \t]+CE)\b")
_RE_DCI = re.compile(r"\bDCI[ \t]+format[ \t]+\d+[_\-]\d+[A-Za-z]?\b", re.IGNORECASE)
# 대문자 다단어는 메시지의 표면형 후보다. 본문의 명명 근거 없이 종류를 확정하지 않는다.
_RE_ALLCAPS = re.compile(r"\b[A-Z][A-Z0-9]+(?:[ \t]+[A-Z][A-Z0-9]+)+\b")
# 문장 첫머리라서 대문자일 뿐인 기능어. 이름의 일부가 아니므로 앵커 앞에서 떼어낸다
# (문법상 한정사·접속사 닫힌 집합이지 임의 불용어 목록이 아니다).
_LEADING_FUNCTION_WORDS = {
    "the", "a", "an", "this", "that", "these", "those", "each", "every", "both",
    "and", "or", "if", "when", "for", "one", "new", "corresponding", "associated",
}


def is_ie_like(tok: str) -> bool:
    """ASN.1 IE·필드 이름 morphology — camelCase 전이 또는 -rNN 릴리스 접미사."""
    if _RE_RELEASE_TAG.match(tok) or _RE_NODE_OR_TOPOLOGY.fullmatch(tok):
        return False
    return bool(_RE_REL_SUFFIX.search(tok) or _RE_CAMEL.search(tok))


def _strip_leading_function_words(phrase: str) -> str:
    """문장 첫머리 대문자 기능어를 앵커에서 떼어낸다 ("The X MAC CE" → "X MAC CE")."""
    words = phrase.split()
    while len(words) > 2 and words[0].lower() in _LEADING_FUNCTION_WORDS:
        words = words[1:]
    return " ".join(words)


def extract_anchors(text: str) -> list[dict]:
    """본문 1건 → 앵커 후보 [{anchor, kind_id}] (kind_id 는 축 지도 id).

    clause_citation 은 spec 번호를 동반한 참조만 취한다. 맨 절 번호(`5.3.5`)는 spec 이
    없으면 축 사이에서 같은 대상을 가리킨다고 볼 수 없어 조인 키로 쓰지 않는다.
    """
    if not text:
        return []
    found: list[dict] = []
    seen: set = set()

    def add(anchor: str, kind_id: str) -> None:
        a = anchor.strip()
        if not a or (a, kind_id) in seen:
            return
        seen.add((a, kind_id))
        found.append({"anchor": a, "kind_id": kind_id})

    for m in _RE_HYPHEN_TOKEN.finditer(text):
        token = m.group(0)
        if _RE_NODE_OR_TOPOLOGY.fullmatch(token):
            add(token, "unclassified_term")
        elif is_ie_like(token):
            add(token, "asn1_ie_or_field")
    mac_spans = []
    for m in _RE_MAC_CE.finditer(text):
        mac_spans.append((m.start(1), m.end(1)))
        add(_strip_leading_function_words(m.group(1)), "mac_ce_name")
    for m in _RE_DCI.finditer(text):
        add(m.group(0), "dci_format_or_field")
    for m in _RE_ALLCAPS.finditer(text):
        # 이미 MAC CE 이름으로 분류된 구간(꼬리의 "MAC CE" 등)은 메시지 이름이 아니다.
        if any(m.start() < e and s < m.end() for s, e in mac_spans):
            continue
        add(m.group(0), "signalling_message_or_procedure"
            if message_name_span(text, m.group(0)) else "unclassified_term")
    # clause_citation + camelCase 아닌 IE 표면형은 answer_pipeline 의 참조 추출기를 재사용한다.
    for ref in retrieve.extract_multi_hop_refs(text):
        if ref["kind"] == "external_spec":
            add(ref["ref"], "clause_citation")
        elif ref["kind"] == "entity":
            add(ref["ref"], "unclassified_term" if _RE_NODE_OR_TOPOLOGY.fullmatch(ref["ref"])
                else "asn1_ie_or_field")
    return found


def message_name_span(body: str, anchor: str) -> str | None:
    """실제 산문이 NAME message로 명명한 구간만 반환한다. 대문자·제목·축은 증명이 아니다."""
    pat = re.compile(r"(?<![0-9A-Za-z._-])" + re.escape(anchor)
                     + r"(?![0-9A-Za-z_-])[ \t]+messages?\b", re.IGNORECASE)
    match = pat.search(body)
    return match.group(0) if match else None


def verbatim_span(body: str, anchor: str) -> str | None:
    """본문에서 앵커를 포함한 verbatim span(문장 또는 줄)을 돌려준다 — 없으면 None.

    반환값은 반드시 body 의 부분문자열이다(호출부에서 재확인). payload 메타데이터는
    입력으로 들어오지 않는다 — body_of() 산출물만 넣는다.
    """
    if not body or not anchor:
        return None
    pat = re.compile(r"(?<![0-9A-Za-z._-])" + re.escape(anchor) + r"(?![0-9A-Za-z_-])")
    m = pat.search(body)
    if not m:
        return None
    line_start = body.rfind("\n", 0, m.start()) + 1
    line_end = body.find("\n", m.end())
    line_end = len(body) if line_end < 0 else line_end
    span = body[line_start:line_end]
    # 줄이 여러 문장이면 앵커가 든 문장만 취한다(더 좁은 verbatim 이 더 강한 증거).
    rel = m.start() - line_start
    seps = (". ", "? ", "! ")
    cuts = [span.rfind(s, 0, rel) + len(s) for s in seps if span.rfind(s, 0, rel) >= 0]
    s_start = max(cuts) if cuts else 0
    ends = [e for e in (span.find(s, rel + len(anchor)) for s in seps) if e >= 0]
    s_end = min(ends) if ends else -1
    sent = span[s_start:(s_end + 1 if s_end >= 0 else len(span))].strip()
    out = sent if (sent and anchor in sent) else span.strip()
    return out if out and out in body else None


# ---------------------------------------------------------------------------
# 입력 수집 — Step 1 이 used 로 처분한 chunk 본문
# ---------------------------------------------------------------------------

def _fetch_body(collection: str, chunk_id: str, kind: str) -> str:
    """원문 점 하나를 다시 조회하고 컬렉션 계약 body_of로 본문을 선택한다."""
    pts = qscroll(collection, [{"key": "chunkId", "match": {"value": chunk_id}}], limit=2)
    if len(pts) > 1:
        raise ValueError(f"{collection}/{chunk_id} 원문 점이 여러 개입니다")
    if pts and pts[0].get("chunkId") != chunk_id:
        raise ValueError(f"{collection}/{chunk_id} 조회 결과의 chunkId가 다릅니다")
    return body_of(pts[0], collection, kind) if pts else ""


def collect_chunks(sweep: dict, bodies: dict, *, offline: bool = False) -> list[dict]:
    """Step 1의 disposition=used hit을 조인 입력 목록으로 변환한다.

    같은 축·컬렉션·chunkId의 중복만 제외하며, 다른 컬렉션의 동명 id는 각각 보존한다."""
    out: list[dict] = []
    seen: set = set()
    for ax in sweep.get("axes") or []:
        for probe in ax.get("probes") or []:
            col = probe.get("collection")
            for hit in probe.get("hits") or []:
                if hit.get("disposition") != "used":
                    continue
                cid = hit.get("chunkId")
                key = (ax["axis_id"], col, cid)
                if not cid or key in seen:
                    continue
                seen.add(key)
                # 현재 probe의 컬렉션과 일치하는 캐시 본문만 선택한다.
                # 같은 chunkId가 다른 컬렉션에도 있을 수 있으므로 chunkId만으로
                # 본문을 고르면 해당 probe가 회수하지 않은 본문에서 앵커를 추출할 수 있다.
                kind = probe.get("collection_kind") or "sections"
                entries = body_entries(bodies.get(cid))
                mine = [e for e in entries if e.get("collection") == col]
                held = {body_text(e) for e in mine} - {""}
                if len(held) > 1:
                    raise ValueError(f"{col}/{cid} 보관 본문이 서로 다릅니다")
                body = next(iter(held), "")
                if not body:
                    if offline:
                        raise ValueError(f"{col}/{cid} 오프라인 원문 캐시가 없습니다")
                    body = _fetch_body(col, cid, kind)
                if body:
                    # hit에 기록된 규격·절·대상 위치 정보를 조인 입력에도 보존한다.
                    # spec·sectionNumber·destinationKind·destination을 제외하면 조인 결과에서
                    # 해당 청크의 위치를 확인할 수 없다.
                    out.append({"axis_id": ax["axis_id"], "chunkId": cid,
                                "collection": col, "kind": kind, "body": body,
                                "spec": hit.get("spec"),
                                "sectionNumber": hit.get("sectionNumber"),
                                "destinationKind": hit.get("destinationKind"),
                                "destination": hit.get("destination")})
    return out


def join(chunks: list[dict]) -> tuple[list[dict], list[dict]]:
    """앵커별 축 교차 조인. 축 2개 이상에서 verbatim 이 확인된 앵커만 조인으로 남는다."""
    kinds = anchor_kinds()
    # 실제 명명 구간을 먼저 모아 같은 메시지를 이름만으로 참조한 다른 축도 잇는다.
    # 메타데이터 제목이나 대문자 형태만으로는 이 목록에 올라가지 않는다.
    named: dict = {}
    extracted = []
    for ch in chunks:
        anchors = extract_anchors(ch["body"])
        extracted.append((ch, anchors))
        for a in anchors:
            if a["kind_id"] != "signalling_message_or_procedure":
                continue
            span = message_name_span(ch["body"], a["anchor"])
            receipt = {"axis": ch["axis_id"], "chunkId": ch["chunkId"],
                       "collection": ch.get("collection"), "verbatim": span}
            receipts = named.setdefault(a["anchor"], [])
            if receipt not in receipts:
                receipts.append(receipt)
    cand: dict = {}
    for ch, anchors in extracted:
        for a in anchors:
            span = verbatim_span(ch["body"], a["anchor"])
            if not span:
                continue
            kind_id = a["kind_id"]
            if kind_id == "unclassified_term" and a["anchor"] in named:
                kind_id = "signalling_message_or_procedure"
            key = (a["anchor"], kind_id)
            cand.setdefault(key, []).append(
                {"axis": ch["axis_id"], "chunkId": ch["chunkId"],
                 "collection": ch.get("collection"), "verbatim": span,
                 "spec": ch.get("spec"), "sectionNumber": ch.get("sectionNumber"),
                 "destinationKind": ch.get("destinationKind"),
                 "destination": ch.get("destination")})

    joins, rejected = [], []
    for (anchor, kind_id), pairs in sorted(cand.items(), key=lambda kv: (-len(kv[1]), kv[0][0])):
        axes_hit = sorted({p["axis"] for p in pairs})
        if kind_id == "unclassified_term":
            record = {"anchor": anchor, "kind": "unclassified_term",
                      "axes": axes_hit, "chunks": len(pairs),
                      "reason": "식별자·메시지 종류를 확인하지 못한 일반 용어 — 종류 미분류"}
            if _RE_NODE_OR_TOPOLOGY.fullmatch(anchor):
                record["reason"] = "망 노드·이동 범위 — 연결 지점의 식별자 종류 밖이며 원문에 존재함"
                record["pairs"] = pairs
            rejected.append(record)
            continue
        if len(axes_hit) < 2:
            rejected.append({"anchor": anchor, "kind": kinds[kind_id]["schema_kind"],
                             "axes": axes_hit, "chunks": len(pairs),
                             "reason": "한 레이어 본문에서만 그대로 발견 — 레이어 간 연결 불성립"})
            continue
        record = {"anchor": anchor, "kind": kinds[kind_id]["schema_kind"], "pairs": pairs}
        if kind_id == "signalling_message_or_procedure":
            record["classification_evidence"] = named[anchor]
        joins.append(record)
    return joins, rejected


def run(case_id: str, sweep: dict | None = None, bodies: dict | None = None,
        *, offline: bool = False) -> dict:
    d = log_dir(case_id)
    if sweep is None:
        sweep = json.loads((d / "step1_layer_sweep.json").read_text(encoding="utf-8"))
    if bodies is None:
        p = d / BODIES_NAME
        bodies = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    chunks = collect_chunks(sweep, bodies, offline=offline)
    joins, rejected = join(chunks)
    return {
        "case_id": case_id,
        "rule": join_rule(),
        "input_chunks": len(chunks),
        "input_axes": sorted({c["axis_id"] for c in chunks}),
        "cross_layer_joins": joins,
        "rejected_anchors": rejected,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Step 2 — 앵커 기반 크로스레이어 조인")
    ap.add_argument("--case-id", required=True)
    ap.add_argument("--out", default=None)
    ap.add_argument("--offline", action="store_true", help="기존 본문 캐시만 사용하며 누락이면 중단")
    ap.add_argument("--expected-sha256", help="덮어쓸 기존 Step 2 파일의 검토한 SHA256")
    args = ap.parse_args()

    out = Path(args.out) if args.out else log_dir(args.case_id) / "step2_cross_layer_join.json"
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    expected = args.expected_sha256
    if expected and (not out.is_file() or digest(out) != expected):
        raise ValueError("기존 Step 2의 SHA256이 검토한 입력과 다릅니다")
    d = log_dir(args.case_id)
    inputs = [Path(__file__), AXIS_MAP_PATH, d / "step1_layer_sweep.json", d / BODIES_NAME]
    before = {p: digest(p) for p in inputs if p.is_file()}
    res = run(args.case_id, offline=args.offline)
    if any(not p.is_file() or digest(p) != sha for p, sha in before.items()):
        raise ValueError("Step 2 실행 중 생산기·입력이 바뀌어 게시하지 않습니다")
    if expected and (not out.is_file() or digest(out) != expected):
        raise ValueError("Step 2 실행 중 기존 결과가 바뀌어 게시하지 않습니다")
    res["classification_provenance"] = {
        "producer_sha256": before[Path(__file__)], "offline": args.offline,
        "inputs": {p.name: sha for p, sha in before.items() if p != Path(__file__)}}
    write_json(out, res)

    print(f"input chunks : {res['input_chunks']} (축 {len(res['input_axes'])}개)")
    print(f"joins        : {len(res['cross_layer_joins'])}  rejected: {len(res['rejected_anchors'])}")
    for j in res["cross_layer_joins"][:10]:
        print(f"  [{j['kind']:18s}] {j['anchor'][:44]:44s} "
              f"축 {names(sorted({p['axis'] for p in j['pairs']}))}")
    print(f"-> {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
