"""이메일 E-3 의미 기반 후보 앵커 생성의 공통 엔진.

Spec: 각 WG phase-3/design-spec/hard_anchor_spec.md §1·4·5·7·10.
Ontology: EmailMessage에서 TDoc·Resolution·Section으로 향하는 candidate ANCHORS.
Cycle: 저장 벡터 검색, 결정론 동점 처리, 참조 대조, 배치 적재와 실행 범위 기록.
배경: WG별 컬렉션·TDoc 접두사·연결 정보는 진입점에 두고 같은 처리와 검사를 공유한다.
사용: 각 WG phase-3/neo4j/01_generate_hard_anchors.py에서 호출한다.
LLM 호출: 없음. 저장 벡터를 재사용한다.
"""
from __future__ import annotations

import json
import math
import re
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from neo4j import READ_ACCESS


class EmailPointScan:
    """메일 포인트 스캔의 신원·페이지 연속성·전후 모집단 수를 검사한다.

    전량 실행과 명시한 limit 실행을 구분한다. limit 실행도 스캔한 포인트의
    중복과 잘못된 신원을 허용하지 않으며, 자동 재시도 없이 오류로 중단한다.
    """

    def __init__(self, expected_points: int):
        if type(expected_points) is not int or expected_points < 0:
            raise ValueError("Email point count must be a nonnegative integer")
        self.expected_points = expected_points
        self.seen_ids = set()
        self.seen_chunks = set()
        self.seen_offsets = set()

    @property
    def count(self):
        return len(self.seen_chunks)

    def next_offset(self, offset):
        if offset is not None:
            if (type(offset) not in (int, str) or offset in self.seen_offsets
                    or isinstance(offset, str) and not offset.strip()):
                raise ValueError("Email scroll continuation is invalid or repeated")
            self.seen_offsets.add(offset)

    def payload(self, point_id, payload):
        if not isinstance(payload, dict):
            raise ValueError("Email payload must be an object")
        cid, mid = payload.get("chunkId"), payload.get("messageId")
        if (type(point_id) not in (int, str)
                or isinstance(point_id, str) and not point_id.strip()
                or point_id in self.seen_ids
                or not isinstance(cid, str) or not cid.strip() or cid in self.seen_chunks
                or not isinstance(mid, str) or not mid.strip()):
            raise ValueError("Email point/chunk/message identity is missing or duplicated")
        self.seen_ids.add(point_id)
        self.seen_chunks.add(cid)
        return payload

    def finish(self, current_points, *, limit=None):
        if limit is not None and (type(limit) is not int or limit <= 0):
            raise ValueError("Email scan limit must be a positive integer")
        expected = self.expected_points if limit is None else min(limit, self.expected_points)
        if (type(current_points) is not int or current_points != self.expected_points
                or self.count != expected):
            raise ValueError("Email scan did not cover the complete stable requested point population")


@dataclass(frozen=True)
class SemanticSettings:
    """실행 WG의 검색 대상과 결과 경로."""

    email_collection: str
    channels: dict
    top_k: int
    uri: str
    auth: Any
    output: Path
    version: str


@dataclass(frozen=True)
class SemanticServices:
    """WG 진입점의 공개 함수와 연결 생성기를 전달한다."""

    open_vectors: Callable
    open_graph: Callable
    query_request: Callable
    preload: Callable
    writer: Callable
    tokens: Callable
    bracket_tdocs: Callable
    meeting_token: Callable
    subject_agendas: Callable
    tiebreak: Callable
    meeting_id: Callable
    similarity: Callable
    publish: Callable


_TOKEN_RE = re.compile(r"[a-z0-9]+")
# 회의 태그 표면형 실측: '101-e' '100b-e' '100e' '106bis-e' '90bis' '84b' →
# 숫자 + (bis|b)? + (-e|e)? 로 정규화, canonical 키 = 숫자+('b'?)
_MEET_TOK_RE = re.compile(r"^(\d+)(bis|b)?(-?e)?$")
# subject agenda 표면형: 'AI x.y' 또는 '[x.y.z]'
_AI_RE = re.compile(r"\bAI\s*(\d+(?:\.\d+)+)", re.IGNORECASE)
_BR_AI_RE = re.compile(r"\[(\d+(?:\.\d+)+)\]")


def tokenize(s: str) -> frozenset:
    """소문자 영숫자 토큰(길이>=2) 집합 — corr_subject_overlap Jaccard 입력."""
    if not s:
        return frozenset()
    return frozenset(t for t in _TOKEN_RE.findall(s.lower()) if len(t) >= 2)


def jaccard(a: frozenset, b: frozenset):
    """Jaccard 유사도. 어느 쪽이든 비면 None(N/A) — 0.0(불일치)과 구분."""
    if not a or not b:
        return None
    return round(len(a & b) / len(a | b), 4)


def norm_meet_key(tok: str):
    """회의 표면형 → canonical 키('100b' 등). 비회의 토큰은 None(자연 탈락)."""
    m = _MEET_TOK_RE.match(tok.strip().lower())
    if not m:
        return None
    return m.group(1) + ("b" if m.group(2) else "")


def meet_key_from_id(meeting_str: str):
    """'WG#112b-e' / 'WG#100' 형 → canonical 키."""
    if not meeting_str:
        return None
    tail = meeting_str.split("#", 1)[1] if "#" in meeting_str else meeting_str
    return norm_meet_key(tail)


def extract_subject_agendas(subject: str) -> frozenset:
    """subject 에서 agenda 번호('9.3.1' 형) 추출 — S4 결정론 채널 통계 전용."""
    if not subject:
        return frozenset()
    return frozenset(_AI_RE.findall(subject)) | frozenset(_BR_AI_RE.findall(subject))


def best_hit_key(h, ch, br_tdocs, meet_keys, subj_toks, res_meet, res_tokens, *,
                 meeting_key, tokens, similarity):
    """동점 best-hit 전순서 키 (Spec §4.1) — 작을수록 우선.

    D 코퍼스는 동일 문서를 다른 Tdoc 번호로 재제출한 사례를 포함한다 → 벡터가 동일해
    코사인이 비트 단위로 같고, Qdrant 반환순은 그 동점군 안에서 임의다. `hits[0]` 의존은
    재실행마다 다른 앵커를 낳으므로(= MERGE 키가 흔들려 멱등성도 깨짐, §7) 규칙 기반
    전순서로 확정한다. 키 순서 = bracket 인용 일치 → 회의 일치 → subject Jaccard 내림차순
    → entity_URI 사전순 → point id(동일 URI를 가리키는 다른 청크 — 앵커 내용은 같고
    총순서만 닫음).

    여기서 계산한 신호는 **선택 순서에만** 쓰이고 relevance_score(= 가공 없는 코사인)에
    섞이지 않는다 → §4 "corroboration scalar 폴딩 금지" 위반 아님(가중치 없음, 동점일
    때만 발동하므로 점수가 다른 hit 사이 순위는 불변). 저장되는 corr_* 신호는 별개 정의
    (예: cbm은 top-k 집합 대상)이므로 이 함수의 per-hit 판정과 혼동하지 말 것.
    """
    hp = h.payload or {}
    if ch == "tdoc":
        uri = hp.get("tdocNumber") or ""
        bracket = uri in br_tdocs
        hit_meet = meeting_key(hp.get("meetingId"))
        meeting = bool(meet_keys and hit_meet and hit_meet in meet_keys)
        jac = similarity(subj_toks, tokens(hp.get("title") or ""))
    elif ch == "resolution":
        uri = hp.get("resolutionId") or ""
        bracket = False
        meeting = bool(meet_keys and (meet_keys & (res_meet.get(uri) or frozenset())))
        jac = similarity(subj_toks, res_tokens.get(uri, frozenset()))
    else:  # section — 회의/bracket 상응 신호 없음(N/A), subject overlap 만 유효
        uri = f"{hp.get('specNumber')}#{hp.get('sectionNumber')}"
        bracket, meeting = False, False
        jac = similarity(subj_toks, tokens(hp.get("sectionTitle") or ""))
    # jac None(=한쪽 토큰 공집합, N/A) → 1.0 으로 최후순 (유효 Jaccard 의 -jac 는 [-1,0])
    return (0 if bracket else 1, 0 if meeting else 1,
            -jac if jac is not None else 1.0, uri, h.id)


# ANCHORS MERGE 키 = (context_chunk_id, entity_URI) — Spec §5.
# 타깃 키 유일성 실측 확인: Tdoc.tdocNumber/Resolution.resolutionId/Section.sectionId/
# EmailMessage.id 전부 nodes==distinct (중복 엣지 불가).
_CY_COMMON_SET = """
SET a.relevance_score = r.score, a.temporal_validity = $ts,
    a.source_tier = $tier, a.state = $state, a.channel = r.ch,
    a.corr_bracketId_match = r.cbm, a.corr_meeting_match = r.cmm,
    a.corr_subject_overlap = r.cso, a.corr_bracketId_tdoc_direct = r.cbtd
"""
CYPHER = {
    "tdoc": (
        "UNWIND $rows AS r MATCH (m:EmailMessage {id: r.mid}) "
        "MATCH (t:Tdoc {tdocNumber: r.uri}) "
        "MERGE (m)-[a:ANCHORS {context_chunk_id: r.cid, entity_URI: r.uri}]->(t) "
        + _CY_COMMON_SET + " RETURN count(a) AS n"
    ),
    "resolution": (
        "UNWIND $rows AS r MATCH (m:EmailMessage {id: r.mid}) "
        "MATCH (t:Resolution {resolutionId: r.uri}) "
        "MERGE (m)-[a:ANCHORS {context_chunk_id: r.cid, entity_URI: r.uri}]->(t) "
        + _CY_COMMON_SET + " RETURN count(a) AS n"
    ),
    "section": (
        "UNWIND $rows AS r MATCH (m:EmailMessage {id: r.mid}) "
        "MATCH (t:Section {sectionId: r.uri}) "
        "MERGE (m)-[a:ANCHORS {context_chunk_id: r.cid, entity_URI: r.uri}]->(t) "
        + _CY_COMMON_SET + " RETURN count(a) AS n"
    ),
}


def preload_references(driver, *, meeting_key, tokens):
    """Neo4j 프리로드 — corroboration 결정론 신호용 (읽기 전용)."""
    with driver.session(default_access_mode=READ_ACCESS) as s:
        tdoc_set = {r["tn"] for r in s.run("MATCH (t:Tdoc) RETURN t.tdocNumber AS tn")}
        res_meet = {}
        for r in s.run(
            "MATCH (r:Resolution)-[:MADE_AT]->(m:Meeting) "
            "RETURN r.resolutionId AS rid, collect(m.canonicalMeetingNumber) AS ms"
        ):
            keys = {meeting_key(x) for x in r["ms"]} - {None}
            if keys:
                res_meet[r["rid"]] = frozenset(keys)
        res_tokens = {}
        for r in s.run("MATCH (r:Resolution) RETURN r.resolutionId AS rid, r.content AS c"):
            res_tokens[r["rid"]] = tokens(r["c"] or "")
        # BELONGS_TO_SPEC이 있는 Phase-3 절만 연결 대상으로 읽는다.
        # 다른 관계 때문에 남아 있는 이전 절에는 새 앵커를 만들지 않는다.
        section_ids = {r["sid"] for r in s.run(
            "MATCH (x:Section)-[:BELONGS_TO_SPEC]->(:Spec) RETURN x.sectionId AS sid")}
    return tdoc_set, res_meet, res_tokens, section_ids


def validate_anchor(row: dict, *, source_tier: str, state: str):
    """Spec §5 빌드타임 무결성 — 위반 시 로더 abort."""
    if type(row["score"]) not in (int, float) or not math.isfinite(row["score"]) or not (0.0 <= row["score"] < 1.0):
        sys.exit(f"[ABORT] relevance_score 불변식 위반(<1.0): {row}")
    for k in ("mid", "uri", "cid", "ch"):
        if not isinstance(row[k], str) or not row[k].strip():
            sys.exit(f"[ABORT] 필수 필드 누락 {k}: {row}")
    if source_tier == "official" or state != "candidate":
        sys.exit("[ABORT] source_tier/state 불변식 위반")


class EmailAnchorWriter:
    """채널별 버퍼 + 배치 UNWIND MERGE. written vs submitted 괴리 추적."""

    def __init__(self, driver, run_ts: str, batch: int = 4000, *,
                 channels, cyphers, source_tier, state, validate):
        self.channels = tuple(channels)
        self.cyphers = cyphers
        self.source_tier, self.state, self.validate = source_tier, state, validate
        self.driver = driver
        self.run_ts = run_ts
        self.batch = batch
        self.buf = {ch: [] for ch in self.channels}
        self.submitted = {ch: 0 for ch in self.channels}
        self.written = {ch: 0 for ch in self.channels}

    def add(self, ch: str, row: dict):
        self.validate(row)
        self.buf[ch].append(row)
        self.submitted[ch] += 1
        if len(self.buf[ch]) >= self.batch:
            self.flush(ch)

    def flush(self, ch: str):
        rows = self.buf[ch]
        if not rows:
            return
        with self.driver.session() as s:
            rec = s.run(
                self.cyphers[ch], rows=rows, ts=self.run_ts, tier=self.source_tier(), state=self.state()
            ).single()
            self.written[ch] += rec["n"]
        self.buf[ch] = []

    def flush_all(self):
        for ch in self.channels:
            self.flush(ch)


def generate_semantic_anchors(settings: SemanticSettings, services: SemanticServices, *,
                              limit: int | None, page_size: int):
    """채널별 의미 후보를 생성하고 완전한 실행과 소량 실행의 기록을 구분한다."""
    EMAIL_COLL, CHANNELS, TOP_K = settings.email_collection, settings.channels, settings.top_k
    NEO4J_URI, NEO4J_AUTH, STATS_PATH = settings.uri, settings.auth, settings.output
    preload, AnchorWriter = services.preload, services.writer
    tokenize, extract_bracket_tdocs = services.tokens, services.bracket_tdocs
    norm_meet_key, extract_subject_agendas = services.meeting_token, services.subject_agendas
    tiebreak_key, meet_key_from_id, jaccard = services.tiebreak, services.meeting_id, services.similarity
    if limit is not None and (type(limit) is not int or limit <= 0):
        raise ValueError("--limit 은 1 이상 — 전량은 --limit 을 빼고 실행한다")
    if type(page_size) is not int or page_size <= 0:
        raise ValueError("--page-size 는 1 이상이어야 합니다")
    t0 = time.time()
    run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    qc = services.open_vectors(host="localhost", port=6333, timeout=120)
    driver = None
    try:
        scan = EmailPointScan(qc.count(EMAIL_COLL, exact=True).count)
        driver = services.open_graph(NEO4J_URI, auth=NEO4J_AUTH)
        print("[preload] Neo4j corroboration 맵 로딩...", flush=True)
        tdoc_set, res_meet, res_tokens, section_ids = preload(driver)
        print(f"[preload] tdocNumber={len(tdoc_set)} res_meet={len(res_meet)} "
              f"res_tokens={len(res_tokens)} sectionId={len(section_ids)}", flush=True)

        writer = AnchorWriter(driver, run_ts)
        stats = {
            "chunks_scanned": 0,
            "clamped_scores": 0,
            "section_variant_no_kg": 0,
            "no_hit": {ch: 0 for ch in CHANNELS},
            # best-hit 동점(코사인 비트 동일)으로 §4.1 전순서가 실제 발동한 청크×채널 수
            "tied_top1": {ch: 0 for ch in CHANNELS},
            # S4 결정론 채널 relevance 도출용 실측 일치율 (비교 가능 표본만 집계)
            "meeting_agree_tdoc": {"agree": 0, "total": 0},
            "meeting_agree_resolution": {"agree": 0, "total": 0},
            "agenda_agree_tdoc": {"agree": 0, "total": 0},
        }
        offset = None
        page_no = 0
        exhausted = False
        email_fields = ["chunkId", "messageId", "subject", "bracketIds", "meetingAnchors"]
        while True:
            points, offset = qc.scroll(
                EMAIL_COLL,
                limit=min(page_size, limit - stats["chunks_scanned"]) if limit is not None else page_size,
                offset=offset,
                with_payload=email_fields, with_vectors=True,
            )
            scan.next_offset(offset)
            if not points:
                if offset is None:
                    exhausted = True
                    break
                continue
            truncated_page = False
            if limit is not None:
                remaining = limit - stats["chunks_scanned"]
                truncated_page = len(points) > remaining
                points = points[:remaining]
            for point in points:
                scan.payload(getattr(point, "id", None), getattr(point, "payload", None))
            if scan.count > scan.expected_points:
                raise ValueError("Email semantic scan exceeds its initial exact point count")
            page_no += 1
            vecs = [p.vector for p in points]
            hits_by_ch = {}
            for ch, (coll, fields) in CHANNELS.items():
                reqs = [services.query_request(query=v, limit=TOP_K, with_payload=fields) for v in vecs]
                hits_by_ch[ch] = qc.query_batch_points(coll, requests=reqs)

            for i, p in enumerate(points):
                pl = p.payload
                cid, mid = pl.get("chunkId"), pl.get("messageId")
                subj_toks = tokenize(pl.get("subject") or "")
                br_tdocs = extract_bracket_tdocs(pl.get("bracketIds"))
                meet_keys = {norm_meet_key(t) for t in (pl.get("meetingAnchors") or [])} - {None}
                subj_agendas = extract_subject_agendas(pl.get("subject") or "")
                cbtd = bool(br_tdocs & tdoc_set)
                stats["chunks_scanned"] += 1

                for ch in CHANNELS:
                    hits = hits_by_ch[ch][i].points
                    if not hits:
                        stats["no_hit"][ch] += 1
                        continue
                    if any(type(h.score) not in (int, float) or not math.isfinite(h.score) for h in hits):
                        raise ValueError(f"{ch}: relevance scores must be finite numbers")
                    best = max(h.score for h in hits)
                    tied = [h for h in hits if h.score == best]  # 비트 동일만 동점(실측 격차 0.0)
                    if len(tied) > 1:
                        stats["tied_top1"][ch] += 1
                        top1 = min(tied, key=lambda h: tiebreak_key(
                            h, ch, br_tdocs, meet_keys, subj_toks, res_meet, res_tokens))
                    else:
                        top1 = tied[0]
                    hp = top1.payload or {}
                    score = top1.score
                    if score >= 1.0:  # cosine 상한 — candidate 불변식(<1.0) 경계 처리
                        score = 0.9999
                        stats["clamped_scores"] += 1
                    cbm, cmm, cso, uri = False, None, None, None
                    if ch == "tdoc":
                        uri = hp.get("tdocNumber")
                        cbm = bool(br_tdocs & {h.payload.get("tdocNumber") for h in hits if h.payload})
                        hit_meet = meet_key_from_id(hp.get("meetingId"))
                        if meet_keys and hit_meet:
                            cmm = hit_meet in meet_keys
                            stats["meeting_agree_tdoc"]["total"] += 1
                            stats["meeting_agree_tdoc"]["agree"] += int(cmm)
                        cso = jaccard(subj_toks, tokenize(hp.get("title") or ""))
                        if subj_agendas and hp.get("agendaItem"):
                            stats["agenda_agree_tdoc"]["total"] += 1
                            stats["agenda_agree_tdoc"]["agree"] += int(hp["agendaItem"] in subj_agendas)
                    elif ch == "resolution":
                        uri = hp.get("resolutionId")
                        r_meets = res_meet.get(uri)
                        if meet_keys and r_meets:
                            cmm = bool(meet_keys & r_meets)
                            stats["meeting_agree_resolution"]["total"] += 1
                            stats["meeting_agree_resolution"]["agree"] += int(cmm)
                        cso = jaccard(subj_toks, res_tokens.get(uri, frozenset()))
                    else:  # section
                        cso = jaccard(subj_toks, tokenize(hp.get("sectionTitle") or ""))
                    if ch == "section":
                        # hit된 텍스트-버전이 유효한 release 변형 노드 전부로 확장 (docstring)
                        uris = []
                        for rel in hp.get("specReleases") or []:
                            cand = f"{hp.get('specNumber')}-{rel}-{hp.get('sectionNumber')}"
                            if cand in section_ids:
                                uris.append(cand)
                            else:
                                stats["section_variant_no_kg"] += 1
                    else:
                        uris = [uri] if uri else []
                    if not uris:
                        stats["no_hit"][ch] += 1
                        continue
                    for u in uris:
                        writer.add(ch, {
                            "mid": mid, "uri": u, "cid": cid, "score": float(score),
                            "ch": ch, "cbm": cbm, "cmm": cmm, "cso": cso, "cbtd": cbtd,
                        })

            if page_no % 50 == 0:
                print(f"  progress: pages={page_no} chunks={stats['chunks_scanned']} "
                      f"submitted={writer.submitted} ({time.time()-t0:.0f}s)", flush=True)
            if offset is None:
                exhausted = not truncated_page
                break
            if limit is not None and stats["chunks_scanned"] >= limit:
                break

        # 전량 여부는 --limit 유무가 아니라 실제로 컬렉션 끝까지 읽었고 스캔 수가 현재 email
        # 포인트 수와 같은가로 정한다. 전량이 아닌 통계는 정본 경로에 쓰지 않는다
        # (03 은 정본의 일치율로 결정론 채널 relevance 와 지원 여부를 정한다).
        email_points = qc.count(EMAIL_COLL, exact=True).count
        scan.finish(email_points, limit=limit)
        writer.flush_all()
        complete = exhausted and stats["chunks_scanned"] == email_points
    finally:
        try:
            if driver is not None:
                driver.close()
        finally:
            qc.close()
    metrics = {
        "run_ts": run_ts,
        "script_version": settings.version,
        "email_collection": EMAIL_COLL,
        "limit": limit,
        "email_points": email_points,
        "complete": complete,
        "chunks_scanned": stats["chunks_scanned"],
        "submitted": writer.submitted,
        "written": writer.written,
        "write_discrepancy": {ch: writer.submitted[ch] - writer.written[ch] for ch in CHANNELS},
        "no_hit": stats["no_hit"],
        "tied_top1": stats["tied_top1"],
        "clamped_scores": stats["clamped_scores"],
        "section_variant_no_kg": stats["section_variant_no_kg"],
        "meeting_agree_tdoc": stats["meeting_agree_tdoc"],
        "meeting_agree_resolution": stats["meeting_agree_resolution"],
        "agenda_agree_tdoc": stats["agenda_agree_tdoc"],
        "elapsed_sec": round(time.time() - t0, 1),
    }
    out_path = STATS_PATH if complete else STATS_PATH.with_name(STATS_PATH.stem + ".smoke.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    services.publish(out_path, metrics)
    print("##METRICS##")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
