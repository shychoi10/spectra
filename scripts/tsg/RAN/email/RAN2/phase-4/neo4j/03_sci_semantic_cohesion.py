#!/usr/bin/env python3
"""03_sci_semantic_cohesion.py — E-4 SCI(앵커 의미 결집도) 전량 정확 산출 (RAN2)

Spec: docs/tsg/RAN/email/RAN2/phase-4/design-spec/anchor_health_spec.md
      §6(SCI 계약: 적용 = 의미 3채널 tdoc/resolution/section 의 candidate 앵커 +
      easy 채널(specRelease가 없는 Spec을 참조하는 모집단); 결정론 2채널 meeting/agenda 제외 —
      co-location 링크이지 의미 링크 아님. 전량 정확 계산(적응 A4): 단위벡터 v_i 에서
      μ = (‖Σv‖² − n)/(n(n−1)) 합벡터 항등식, 쌍별 cos 제곱합 = (‖G‖_F² − n)/2
      (G = VVᵀ; n > d 이면 ‖VᵀV‖_F² 로 동치 계산), σ² = E[s²] − μ²,
      SCI(e) = μ − α·σ². α 하드코딩 금지 — 엔티티별 (μ, σ²) 실측 분포의 산포비
      std_pop(μ)/std_pop(σ²) 로 도출하고 원시값을 전량 저장해 재도출 가능하게 한다)
      §9(LLM·임베딩 0) §10(읽기 전용 — 두 TTL·Qdrant·Neo4j 전부 무변경)
Ontology: ontology/schema/email-ontology.ttl (E층 분리 — D `ontology/schema/tdoc-ontology.ttl` FROZEN.
      E↔D 연결은 ANCHORS 엣지이며, 대상별 이메일 벡터의 유사도 분포를 계산한다.
      Neo4j·Qdrant는 읽고 측정 결과는 JSON 파일에 저장한다)
Cycle: Email Layer E-4 S3 — Script ③
배경: op2의 SCI를 ANCHORS 대상 엔티티(D 노드)별로 산출한다. 같은 대상을 참조하는
      이메일 벡터의 쌍별 코사인 유사도 평균 μ와 분산 σ²로 SCI = μ − α·σ²를 계산한다.
      벡터는 저장분만 재사용(신규 임베딩 0): 의미 3채널은 ANCHORS.context_chunk_id →
      ran2_email_chunks payload.chunkId 로 회수. easy 채널은 E-1 적재가
      context_chunk_id 에 threadKey 를 기록(실측: scripts/tsg/RAN/email/RAN2/phase-1/neo4j/
      01_load_email_kg.py — 스레드-수준 앵커)했고 스레드-수준 벡터 컬렉션은 없으므로
      v_i = 그 스레드의 저장 청크 벡터를 각각 정규화해 평균 후 재정규화한 방향 벡터로
      정의한다. 이 정의는 엣지당 v 1개인 S0 §7 쌍 기저(계약 `sci` 절의 easy 채널 쌍 수)와 신규
      임베딩 0 을 동시에 만족하는 회수 의미론이다. 단 all-empty-body 스레드(E-2 §7 면제
      — 본문 없어 로더가 청크 0)는 대표벡터가 없어 의미측정 모집단에서 제외한다(Spec §6;
      앵커 자체는 KG 에 보존). §6-2 의 근사 불채택은 쌍별 계산의 표본/centroid 근사 금지
      이지 스레드-수준 앵커의 v_i 정의와 별개다(Spec §6 명세 보강과 짝).
      n = 1 엔티티는 쌍이 없어 SCI 미정의 — 분리 계수만 기록(쌍 합 계약 영향 0).
사용: python3 scripts/tsg/RAN/email/RAN2/phase-4/neo4j/03_sci_semantic_cohesion.py
      (Qdrant 6333 + Neo4j RAN2 필요 · 저장된 벡터와 그래프에서 통계를 다시 계산)
재비준: ... 03_sci_semantic_cohesion.py --ratify-sci --basis "<왜 다시 비준하는가>"
      (READ 세션 + 벡터 없는 읽기 전용 scroll 로 sci 절만 다시 재서 비준 계약에 새 기록을 덧붙이고
      끝낸다. 일반 SCI 통계 파일과 그래프는 갱신하지 않으며 이전 검증 기록은 유지한다)
LLM 호출: 없음 (임베딩 포함 외부 API 호출 0 — Spec §9; 벡터는 기저장분 scroll 재사용)

## Changelog
- 1.2.0: `--ratify-sci --basis` 재비준 경로(scope_contract.ratify 공통 경로)를 추가했다 — 채널 계수를
  `channel_scope` 로 떼어 본 실행과 재측정이 같은 규칙을 쓴다. Neo4j 세션을 READ 로 열었다. 주석의 계약
  수치를 지우고 계약 절을 가리키게 했다.
- 1.1.0: EXPECTED_* 계약치를 코드 리터럴 대신 docs 의 비준 계약(ratified_scope_contract.json, `sci` 절)에서 읽는다 — 값은 바꾸지 않았다.
- 1.0.0: 최초 작성.
"""
from __future__ import annotations

__version__ = "1.2.0"

import argparse
import importlib.util
import json
import math
import random
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from neo4j import READ_ACCESS, GraphDatabase

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
QDRANT = "http://localhost:6333"
COLLECTION = "ran2_email_chunks"
# 저장소 루트 .env의 자격증명을 common.credentials로 읽는다.
# 개별 스크립트에 자격증명 기본값을 중복 저장하지 않는다.
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402

# EXPECTED_*는 scope_contract.contract_path가 가리키는 저장된 측정값을 읽는다.
# 불일치하면 입력·설정·측정 기록을 대조하고 계약 갱신 필요성을 확인한다.
_CONTRACT_SRC = (axis.tree_path("scripts", tsg="RAN", track="email", root=_ROOT)
                 / "common" / "phase-4" / "scope_contract.py")
_spec = importlib.util.spec_from_file_location("email_e4_scope_contract", _CONTRACT_SRC)
scope_contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scope_contract)
WG = "RAN2"
NEO4J_URI = axis.bolt_uri("RAN2")
NEO4J_AUTH = credentials.neo4j_auth()
STATS_PATH = _ROOT / "logs/tsg/RAN/email/RAN2/phase-4/s3_sci_stats.json"

if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    _SCI, _SCI_META = scope_contract.current(WG, "sci")
# Spec §6 / S0 §7의 실측 기준이다. 불일치하면 입력·분할 설정과 측정 기록을 대조한다.
# 청커는 인코더 토크나이저로 길이를 계산하므로, 토크나이저가 바뀌면 같은 원문에서도
# 분할 지점과 청크 수가 달라질 수 있다. 기준 포인트 수는 로더의 처리 내역으로 확인한다:
# chunks == upserted + skipped, messages_chunked == 단계 B의 디스크 측정값.
# 검사 대상 컬렉션의 현재 포인트 수를 기대값으로 복사하면 독립적인 비교가 되지 않는다.
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_POINTS = _SCI["points"]

# 기대 차원은 컬렉션의 인코더 선언에서 읽는다.
# 차원을 상수로 중복 저장하면 인코더 선언이 바뀐 뒤에도 이전 값으로 검사할 수 있다.
from common.embedding_registry import encoder_for  # noqa: E402

VEC_DIM = encoder_for(COLLECTION).dim

if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED = _SCI["channels"]
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_TOTAL_PAIRS = _SCI["total_pairs"]
# 스크립트 ① 전이 뒤 easy 상태 분해 — 합 = 원 easy 모집단(보존 불변식). 값은 계약 `sci` 절의
# easy_states 에서 읽는다(전이 면제 WG 면 전부 active 다 — 계약 `transition` 절 참조).
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_EASY_STATES = _SCI["easy_states"]
# all-empty-body easy 스레드 = 본문 없어 로더가 청크 0 산출(E-2 §7 면제분) → 대표벡터
# 없어 의미측정 모집단에서 제외. 기대 면제 수와 다르면 입력·설정과 spec을 대조한다.
# EASY_VECTOR_PAIRS = KG easy 쌍 수에서 면제 스레드가 참조하는 Spec별 C(d,2) 감소를 반영한 값
# (스코프 쌍 수 · 면제 수 · 반영값 모두 계약 `sci` 절에서 읽는다).
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_EASY_EXEMPT = _SCI["easy_exempt"]
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_EASY_VECTOR_PAIRS = _SCI["easy_vector_pairs"]

# 대수적으로 같은 두 계산 경로의 결과 차이를 1e-9와 비교한다. 벡터는 float64로 저장한다.
# 기존 오차 추산은 N ≤ d_max²·dim에서 √N·eps ≈ 1e-11, float32 단위-노름 오차 ~1e-7이다.
# 실제 통과 여부는 아래 허용차 비교로 결정한다. seed는 교차검증 표본 선택에 사용한다.
XCHECK_TOL = 1e-9
XCHECK_SEED = 42
XCHECK_PER_CHANNEL = 5

CY_SEM = """
MATCH ()-[a:ANCHORS]->()
WHERE a.state = 'candidate' AND a.channel = $ch
RETURN a.entity_URI AS uri, a.context_chunk_id AS cid
"""
# easy 모집단 = 스크립트 ① 과 동일한 원 active 총량(전이 후 active+stale) — Spec §2.
CY_EASY = """
MATCH (th:EmailThread)-[a:ANCHORS]->(h:Spec)
WHERE a.state IN ['active', 'stale'] AND h.specRelease IS NULL
RETURN a.entity_URI AS uri, a.context_chunk_id AS cid, a.state AS state
"""


def channel_scope(by_uri):
    """한 채널의 스코프 계수(엔티티 · 엣지 · 쌍 C(d,2) 합 · 최대 차수) — 계약 `sci.channels` 의 형식."""
    return {"entities": len(by_uri),
            "edges": sum(len(m) for m in by_uri.values()),
            "pairs": sum(len(m) * (len(m) - 1) // 2 for m in by_uri.values()),
            "d_max": max((len(m) for m in by_uri.values()), default=0)}


def fetch_channel_groups(session, gate: bool = True):
    """4채널 (entity_URI → [cid...]) 회수 + S0 §7 스코프 계약 게이트.

    `gate=False`는 재측정(--ratify-sci)용이다. 계약 대조는 생략하고 null·중복이면 SystemExit를 발생시킨다.
    """
    groups, easy_states = {}, {}
    for ch in ("tdoc", "resolution", "section", "easy"):
        by_uri = {}
        rows = session.run(CY_EASY) if ch == "easy" else session.run(CY_SEM, ch=ch)
        for r in rows:
            uri, cid = r["uri"], r["cid"]
            if cid is None or uri is None:
                sys.exit(f"[ABORT] {ch}: null uri/cid 발견 — 앵커 필드 계약 위반")
            by_uri.setdefault(uri, []).append(cid)
            if ch == "easy":
                easy_states[r["state"]] = easy_states.get(r["state"], 0) + 1
        # MERGE 키는 (context_chunk_id, entity_URI)이며, 같은 그룹에 cid가 중복되면 중단한다.
        for uri, members in by_uri.items():
            if len(members) != len(set(members)):
                sys.exit(f"[ABORT] {ch}: 그룹 내 cid 중복 — {uri}")
        got = channel_scope(by_uri)
        if gate and got != EXPECTED[ch]:
            sys.exit(f"[ABORT] {ch}: 스코프 계약 불일치 — 기대 {EXPECTED[ch]} / 실측 {got}")
        groups[ch] = by_uri
        print(f"  [{ch}] entities={got['entities']:,} edges={got['edges']:,} "
              f"pairs={got['pairs']:,} d_max={got['d_max']:,}")
    if gate and easy_states != EXPECTED_EASY_STATES:
        sys.exit(f"[ABORT] easy 상태 분해 불일치 — 기대 {EXPECTED_EASY_STATES} / 실측 {easy_states}")
    if gate and sum(EXPECTED[ch]["pairs"] for ch in EXPECTED) != EXPECTED_TOTAL_PAIRS:
        sys.exit("[ABORT] 채널별 기대 쌍 수의 합이 전체 기대 쌍 수와 다릅니다")
    return groups, easy_states


def measure_sci_section():
    """sci 절을 READ 세션 + 벡터 없는 읽기 전용 scroll 로 다시 잰다(계약 대조 없음 — 재비준용 측정).

    본 실행과 같은 규칙을 쓴다: 채널 계수는 `channel_scope`, easy 면제 = 저장 청크 0 인 easy 스레드,
    easy_vector_pairs = easy 엔티티마다 면제 아닌 소속 스레드 수 n' 의 C(n',2) 합. 의미채널 chunkId 가
    컬렉션에서 빠졌으면 본 실행 [2] 처럼 ABORT 한다(빠진 채로 잰 계약은 본 실행이 통과할 수 없다).
    """
    drv = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with drv.session(default_access_mode=READ_ACCESS) as s:
            groups, easy_states = fetch_channel_groups(s, gate=False)
    finally:
        drv.close()
    sem_need = {c for ch in ("tdoc", "resolution", "section") for m in groups[ch].values() for c in m}
    easy_need = {c for m in groups["easy"].values() for c in m}
    thread_cnt = dict.fromkeys(easy_need, 0)
    sem_seen, total, offset = set(), 0, None
    while True:
        body = {"limit": 1024, "with_vector": False,
                "with_payload": {"include": ["chunkId", "threadKey"]}}
        if offset is not None:
            body["offset"] = offset
        req = urllib.request.Request(
            f"{QDRANT}/collections/{COLLECTION}/points/scroll",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.load(r)["result"]
        for p in res["points"]:
            total += 1
            cid, tk = p["payload"].get("chunkId"), p["payload"].get("threadKey")
            if cid in sem_need:
                if cid in sem_seen:
                    sys.exit(f"[ABORT] chunkId 중복 포인트: {cid}")
                sem_seen.add(cid)
            if tk in thread_cnt:
                thread_cnt[tk] += 1
        offset = res.get("next_page_offset")
        if offset is None:
            break
    missing_sem = sem_need - sem_seen
    if missing_sem:
        sys.exit(f"[ABORT] 의미채널 chunkId {len(missing_sem)}건 미회수 — 해당 chunkId의 적재 상태를 확인하세요")
    exempt = scope_contract.easy_body_exemptions(WG, thread_cnt, root=_ROOT)
    channels = {ch: channel_scope(groups[ch]) for ch in ("tdoc", "resolution", "section", "easy")}
    vec_pairs = 0
    for members in groups["easy"].values():
        n = sum(1 for m in members if m not in exempt)
        vec_pairs += n * (n - 1) // 2
    value = {"points": total, "channels": channels,
             "total_pairs": sum(c["pairs"] for c in channels.values()),
             "easy_states": easy_states, "easy_exempt": len(exempt),
             "easy_vector_pairs": vec_pairs}
    value.update(scope_contract.sci_measurement_samples(groups, exempt))
    return value, {"collection": COLLECTION}


def ratify_sci(basis: str) -> dict:
    value, measure = measure_sci_section()
    run_ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entry = scope_contract.ratify(
        WG, {"sci": value}, script=f"{Path(__file__).name} {__version__}",
        kind="재측정 — READ 세션(CY_SEM · CY_EASY) + 읽기 전용 Qdrant scroll(벡터 없음)", basis=basis,
        ratified_run=run_ts, measure={"sci": measure})
    print("[ratify] 검증 기준 기록을 추가했습니다. SCI 통계 파일과 그래프는 유지하며, 통계 계산은 옵션 없이 실행하세요")
    return entry


RATIFY_SECTIONS = {"sci": "sci 절(채널 스코프 · easy 상태 · 면제 · 포인트 수)을 READ 세션과 읽기 전용 scroll 로 다시 잰다"}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=f"E-4 SCI 산출 ({WG})")
    scope_contract.add_ratify_args(ap, RATIFY_SECTIONS)
    args = ap.parse_args(argv)
    args.ratify = scope_contract.selected_sections(ap, args, RATIFY_SECTIONS)
    return args


def scroll_vectors(sem_need, easy_need):
    """단일 전량 scroll — 의미채널 청크 벡터 + easy 스레드 합벡터 동시 수집."""
    sem_vecs = {}
    thread_sum = {tk: np.zeros(VEC_DIM, dtype=np.float64) for tk in easy_need}
    thread_cnt = dict.fromkeys(easy_need, 0)
    total, offset = 0, None
    norm_min, norm_max = math.inf, -math.inf
    while True:
        body = {"limit": 1024, "with_vector": True,
                "with_payload": {"include": ["chunkId", "threadKey"]}}
        if offset is not None:
            body["offset"] = offset
        req = urllib.request.Request(
            f"{QDRANT}/collections/{COLLECTION}/points/scroll",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.load(r)["result"]
        for p in res["points"]:
            total += 1
            cid = p["payload"].get("chunkId")
            tk = p["payload"].get("threadKey")
            hit_sem, hit_easy = cid in sem_need, tk in easy_need
            if not hit_sem and not hit_easy:
                continue
            raw_vector = p["vector"]
            # JSON 숫자만 허용한다. NumPy의 bool/문자열 자동 변환은 손상된 저장값을 숨긴다.
            if not isinstance(raw_vector, list) or any(type(x) not in (int, float) for x in raw_vector):
                sys.exit(f"[ABORT] 숫자 배열이 아닌 벡터 포인트: {cid}")
            v = np.asarray(raw_vector, dtype=np.float64)
            if v.shape != (VEC_DIM,):
                sys.exit(f"[ABORT] 벡터 모양 {v.shape} ≠ ({VEC_DIM},): {cid}")
            if not np.isfinite(v).all():
                sys.exit(f"[ABORT] 유한 숫자가 아닌 벡터 포인트: {cid}")
            nrm = float(np.linalg.norm(v))
            if not math.isfinite(nrm) or nrm < 1e-12:
                sys.exit(f"[ABORT] 유효한 노름이 없는 벡터 포인트: {cid}")
            norm_min, norm_max = min(norm_min, nrm), max(norm_max, nrm)
            v /= nrm  # 명시 L2 정규화 — §6 단위벡터 전제(저장 norm 범위는 기록으로 남김)
            if hit_sem:
                if cid in sem_vecs:
                    sys.exit(f"[ABORT] chunkId 중복 포인트: {cid}")
                sem_vecs[cid] = v
            if hit_easy:
                thread_sum[tk] += v
                thread_cnt[tk] += 1
        offset = res.get("next_page_offset")
        if offset is None:
            break
    if total != EXPECTED_POINTS:
        sys.exit(f"[ABORT] 포인트 수 {total:,} ≠ 계약 {EXPECTED_POINTS:,}")
    return sem_vecs, thread_sum, thread_cnt, total, norm_min, norm_max


def build_easy_reps(thread_sum, thread_cnt):
    """스레드 대표벡터 = 소속 저장 청크 단위벡터의 평균을 재정규화한 방향 벡터.
    정규 메일의 모든 본문 길이가 0이고 저장 청크도 없는 스레드만 E-2 §7에 따라 제외한다.
    본문이 있는 스레드의 청크 부재, 입력에 없는 스레드 및 빈 본문의 잔여 포인트는 거절한다.
    면제 건수가 기대값과 다르면 중단한다. 입력·설정과 spec을 대조한 뒤 기준 갱신을 판단한다."""
    exempt = sorted(scope_contract.easy_body_exemptions(WG, thread_cnt, root=_ROOT))
    if len(exempt) != EXPECTED_EASY_EXEMPT:
        sys.exit(f"[ABORT] easy 빈-본문 면제 {len(exempt)}건 ≠ 계약 {EXPECTED_EASY_EXEMPT} "
                 f"— 예: {exempt[:3]}")
    reps = {}
    for tk, s in thread_sum.items():
        if thread_cnt[tk] == 0:
            continue
        m = s / thread_cnt[tk]
        nrm = float(np.linalg.norm(m))
        if nrm < 1e-12:
            sys.exit(f"[ABORT] 스레드 평균 영벡터: {tk}")
        reps[tk] = m / nrm
    return reps, set(exempt)


def entity_mu_var(V):
    """항등식 경로: μ = (‖Σv‖²−n)/(n(n−1)), E[s²] = (‖G‖_F²−n)/(n(n−1)), σ² = E[s²]−μ²."""
    n, d = V.shape
    s = V.sum(axis=0)
    mu = (float(s @ s) - n) / (n * (n - 1))
    if n <= d:
        G = V @ V.T
    else:
        G = V.T @ V  # ‖VVᵀ‖_F² = ‖VᵀV‖_F² — n > d 이면 d×d Gram 이 동치·저비용
    fro2 = float(np.einsum("ij,ij->", G, G))
    es2 = (fro2 - n) / (n * (n - 1))
    return mu, es2 - mu * mu


def entity_mu_var_direct(V):
    """검증 경로: 쌍별 cosine 행렬을 명시 구성(대각도 실측 사용 — 단위 전제 비의존)."""
    n = V.shape[0]
    G = V @ V.T
    diag = np.diagonal(G)
    mu = (float(G.sum()) - float(diag.sum())) / (n * (n - 1))
    off2 = float(np.einsum("ij,ij->", G, G)) - float((diag ** 2).sum())
    es2 = off2 / (n * (n - 1))
    return mu, es2 - mu * mu


def dist(vals):
    """분포 요약 — nearest-rank 백분위(스크립트 ② 관행과 동일)."""
    v = sorted(vals)
    def pct(p):
        return v[max(0, math.ceil(p / 100 * len(v)) - 1)]
    return {"n": len(v), "min": v[0], "p50": pct(50), "p90": pct(90), "max": v[-1]}


def main(argv=None):
    scope_contract.require_execution(globals())
    args = parse_args(argv)
    if args.ratify:
        ratify_sci(args.basis)
        return
    print("[1/6] Neo4j 4채널 범위 조회 및 저장된 검증 기준 대조")
    drv = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with drv.session(default_access_mode=READ_ACCESS) as s:
            groups, easy_states = fetch_channel_groups(s)
    finally:
        drv.close()
    sem_need = set()
    for ch in ("tdoc", "resolution", "section"):
        for members in groups[ch].values():
            sem_need.update(members)
    easy_need = set()
    for members in groups["easy"].values():
        easy_need.update(members)
    print(f"  의미채널 distinct chunkId={len(sem_need):,} · easy distinct threadKey={len(easy_need):,}")

    print("[2/6] Qdrant 전량 scroll (저장 벡터 재사용 — 신규 임베딩 0)")
    sem_vecs, thread_sum, thread_cnt, total, norm_min, norm_max = scroll_vectors(sem_need, easy_need)
    missing_sem = sem_need - set(sem_vecs)
    if missing_sem:
        sys.exit(f"[ABORT] 의미채널 chunkId {len(missing_sem)}건 미회수 — 예: {sorted(missing_sem)[:3]}")
    print(f"  scroll={total:,} · sem 회수={len(sem_vecs):,} · 저장 norm=[{norm_min:.9f}, {norm_max:.9f}]")

    print("[3/6] easy 스레드 대표벡터 산출")
    reps, easy_exempt = build_easy_reps(thread_sum, thread_cnt)
    print(f"  threads={len(reps):,} (면제 {len(easy_exempt)}건 제외) · "
          f"스레드당 청크 {dist(list(thread_cnt.values()))}")

    print("[4/6] 엔티티별 μ/σ² 전량 정확 계산 (float64)")
    records, n1_counts = [], {}
    var_negative = 0
    for ch in ("tdoc", "resolution", "section", "easy"):
        vec_of = reps if ch == "easy" else sem_vecs
        n1 = eligible = ch_pairs = 0
        for uri in sorted(groups[ch]):
            members = sorted(groups[ch][uri])
            if ch == "easy":
                members = [m for m in members if m in vec_of]  # 빈-본문 면제 스레드 제외
            n = len(members)
            if n < 2:
                n1 += 1
                continue
            V = np.empty((n, VEC_DIM), dtype=np.float64)
            for i, cid in enumerate(members):
                V[i] = vec_of[cid]
            mu, var = entity_mu_var(V)
            if var < 0:
                var_negative += 1  # 부동소수 잔차 가능 영역 — 원시값 그대로 기록
            records.append({"channel": ch, "entity_URI": uri, "n": n,
                            "pairs": n * (n - 1) // 2, "mu": mu, "var": var})
            eligible += 1
            ch_pairs += n * (n - 1) // 2
        n1_counts[ch] = n1
        exp_pairs = EXPECTED_EASY_VECTOR_PAIRS if ch == "easy" else EXPECTED[ch]["pairs"]
        if ch_pairs != exp_pairs:
            sys.exit(f"[ABORT] {ch}: 계산된 쌍 합 {ch_pairs:,} ≠ 계약 {exp_pairs:,}")
        print(f"  [{ch}] eligible={eligible:,} n1={n1:,} pairs={ch_pairs:,}")

    print("[5/6] 항등식 교차검증 (결정론 seed 표본 + 채널별 최대 n 강제 포함)")
    rng = random.Random(XCHECK_SEED)
    by_ch = {ch: [r for r in records if r["channel"] == ch] for ch in EXPECTED}
    xchecks = []
    for ch in ("tdoc", "resolution", "section", "easy"):
        recs = by_ch[ch]
        biggest = max(recs, key=lambda r: r["n"])
        pool = [r for r in recs if r is not biggest]
        picked = [biggest] + rng.sample(pool, min(XCHECK_PER_CHANNEL - 1, len(pool)))
        vec_of = reps if ch == "easy" else sem_vecs
        for r in picked:
            members = sorted(groups[ch][r["entity_URI"]])
            if ch == "easy":
                members = [m for m in members if m in vec_of]  # 빈-본문 면제 스레드 제외
            V = np.empty((len(members), VEC_DIM), dtype=np.float64)
            for i, cid in enumerate(members):
                V[i] = vec_of[cid]
            mu_d, var_d = entity_mu_var_direct(V)
            d_mu, d_var = abs(mu_d - r["mu"]), abs(var_d - r["var"])
            ok = d_mu <= XCHECK_TOL and d_var <= XCHECK_TOL
            xchecks.append({"channel": ch, "entity_URI": r["entity_URI"], "n": r["n"],
                            "abs_diff_mu": d_mu, "abs_diff_sigma2": d_var, "pass": ok})
            if not ok:
                sys.exit(f"[ABORT] 항등식 교차검증 실패: {ch} {r['entity_URI']} "
                         f"Δμ={d_mu:.3e} Δσ²={d_var:.3e}")
        print(f"  [{ch}] {len(picked)}건 PASS (최대 n={biggest['n']:,} 포함)")

    print("[6/6] α 도출(산포비) + SCI + JSON 기록")
    mus = np.array([r["mu"] for r in records])
    sig2 = np.array([r["var"] for r in records])
    std_mu, std_sig2 = float(mus.std(ddof=0)), float(sig2.std(ddof=0))
    if not math.isfinite(std_mu) or not math.isfinite(std_sig2) or std_sig2 <= 0:
        sys.exit("[ABORT] 유효한 분포 산포 없음 — α 산포비 도출 불가")
    alpha = std_mu / std_sig2
    for r in records:
        r["sci"] = r["mu"] - alpha * r["var"]
    stats = {
        "run_ts": datetime.now(timezone.utc).isoformat(),
        "spec": "docs/tsg/RAN/email/RAN2/phase-4/design-spec/anchor_health_spec.md §6",
        "population": {ch: dict(EXPECTED[ch],
                                n1_entities=n1_counts[ch],
                                eligible_entities=EXPECTED[ch]["entities"] - n1_counts[ch])
                       for ch in EXPECTED},
        "total_pairs": EXPECTED_TOTAL_PAIRS,
        "easy_channel": {
            "population": ("state IN ['active','stale'] — 스크립트 ① 전이 후에도 원 모집단 "
                            f"{sum(EXPECTED_EASY_STATES.values()):,} 불변"),
            "state_breakdown": easy_states,
            "vector_semantics": ("context_chunk_id = threadKey(E-1 스레드-수준 앵커 실측) → "
                                 "v = 해당 스레드 저장 청크 단위벡터의 평균 재정규화"),
            "empty_body_exempt": {
                "count": len(easy_exempt), "threads": sorted(easy_exempt),
                "reason": ("본문 없어 로더가 청크 0 산출 — E-2 §7 면제 · 의미측정 제외"
                           "(앵커는 KG 보존) · 데이터-구동 판정(0 회수 청크)")},
            "vector_eligible_pairs": EXPECTED_EASY_VECTOR_PAIRS,
            "threads": len(reps),
            "thread_chunks": dist(list(thread_cnt.values())),
        },
        "vector_source": {"collection": COLLECTION, "points_scanned": total,
                          "sem_chunk_vectors": len(sem_vecs),
                          "stored_norm_min": norm_min, "stored_norm_max": norm_max,
                          "normalization": "회수 후 명시 L2 정규화(단위벡터 전제 충족)"},
        "identity_crosscheck": {
            "seed": XCHECK_SEED, "tolerance": XCHECK_TOL, "samples": xchecks,
            "max_abs_diff": max(max(x["abs_diff_mu"], x["abs_diff_sigma2"]) for x in xchecks),
            "all_pass": all(x["pass"] for x in xchecks)},
        "alpha": {"method": "std_pop(mu) / std_pop(sigma2) — 4채널 합산 n≥2 엔티티 전량, 하드코딩 0",
                  "std_mu": std_mu, "std_sigma2": std_sig2, "value": alpha,
                  "entities_used": len(records)},
        "var_negative_entities": var_negative,
        "channel_distributions": {ch: {"mu": dist([r["mu"] for r in by_ch[ch]]),
                                       "sigma2": dist([r["var"] for r in by_ch[ch]]),
                                       "sci": dist([r["sci"] for r in by_ch[ch]])}
                                  for ch in EXPECTED},
        "entities": records,
    }
    STATS_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATS_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  α = {alpha:.9f} (std_μ={std_mu:.9f} / std_σ²={std_sig2:.9f}) · "
          f"엔티티 {len(records):,} · σ²<0 잔차 {var_negative}건")
    for ch in ("tdoc", "resolution", "section", "easy"):
        d = stats["channel_distributions"][ch]["sci"]
        print(f"  [{ch}] SCI n={d['n']:,} min={d['min']:.6f} p50={d['p50']:.6f} "
              f"p90={d['p90']:.6f} max={d['max']:.6f}")
    print(f"  기록 → {STATS_PATH.relative_to(_ROOT)}")
    print("S3_SCRIPT3_DONE EXIT=0")


if __name__ == "__main__":
    main()
