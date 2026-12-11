#!/usr/bin/env python3
"""01_validate_hard_anchor_cq.py — E-3 S5: hard 앵커 CQ-3-1~10 게이트 검증

Spec: docs/tsg/RAN/email/RAN5/phase-3/design-spec/hard_anchor_spec.md §8 (CQ 게이트)
Ontology: ontology/schema/email-ontology.ttl — D tdoc-ontology.ttl 동결
Cycle: Email Layer E / E-3 / S5 (결과검수 게이트)
배경:
    E-3 hard 앵커 파이프라인(Resolution 임베딩 ① → semantic 후보 ② → θ 절단 ③ →
    결정론 보조 채널 ④ meeting·agenda / ⑤ cr)의 결과를 CQ-3-1~10으로 검증한다. 모든 판정은 라이브
    Neo4j(RAN5)·Qdrant 재측정과 독립 산출물(런 로그 ##METRICS##, θ 도출 JSON)
    대조해 실행 시 계산한다. θ는 측정 분포에서 읽으며, 고정 검사 조건은 등록된 인코더의 dim /
    Cosine / 토큰 상한 7,500 / E-1 easy 총수 3,305 — 임계값이 아니라 선행 단계
    실측 계약이다. CQ-3-9는 seeded 표본(기본 500 청크)을 생성 스크립트 ②의 헬퍼를
    importlib로 재사용해 top-1 선택·클램프·Section
    release 변형 확장·corroboration 4신호·θ/stoplist 적용 결과를 표본마다
    재계산해 저장된 간선과 비교한다. 이 검사에서 LLM을 호출하지 않는다.
    §3.5 게이트: CQ-3-1~10 전부 blocking — 100% PASS 아니면 exit 1.
사용: python3 scripts/tsg/RAN/email/RAN5/phase-3/validation/01_validate_hard_anchor_cq.py [--sample N]
LLM 호출: 없음 (임베딩 호출도 없음 — Qdrant 저장 벡터 재사용)

## Changelog
- 1.2.0: CQ-3-10 데이터구동화 — Section 커버리지를 하드코딩 리터럴 대신 라이브
  재측정(measure_section_coverage: KG∩VDB distinct (spec, sectionNumber) 쌍 / KG-쌍).
  문서 마커도 라이브값으로 대조(baked-literal 부류 제거; RAN1/2/3 3-WG corroboration).
- 1.1.0: 결정론 cr 채널(⑤ 04_generate_cr_anchors.py) 편입 — DET_CHANNELS·CQ-3-5
  exact 조건(t:CR AND t.tdocNumber = r.entity_URI)·선행 산출물 게이트 확장.
- 1.0.0: 최초 작성 (CQ-3-1~10).
"""
from __future__ import annotations

__version__ = "1.2.0"

import argparse
import importlib.util
import json
import math
import random
import sys
import time
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase, READ_ACCESS
from qdrant_client import QdrantClient, models as qm

# scripts/tsg/RAN/email/RAN5/phase-3/validation/ 에서 .git 보유 조상 = 저장소 루트
PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
load_dotenv(PROJECT_ROOT / ".env")

# 생성 스크립트 ②의 상수·헬퍼·preload를 그대로 재사용 — CQ-3-9 결정론 재계산의 전제
_S3_PATH = PROJECT_ROOT / "scripts/tsg/RAN/email/RAN5/phase-3/neo4j/01_generate_hard_anchors.py"
_spec = importlib.util.spec_from_file_location("hard_anchor_s3", _S3_PATH)
s3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s3)

LOG_DIR = PROJECT_ROOT / "logs/tsg/RAN/email/RAN5/phase-3"
EMBED_LOG = LOG_DIR / "resolution_embed_run.log"
THETA_JSON_PATH = LOG_DIR / "s4_theta_derivation.json"
DET_STATS_PATH = LOG_DIR / "s4_deterministic_channel_stats.json"
CR_STATS_PATH = LOG_DIR / "s4_cr_channel_stats.json"
RESULTS_DOC = PROJECT_ROOT / "docs/tsg/RAN/email/RAN5/phase-3/step3_measured_results.md"
CQ_DATASET_PATH = LOG_DIR / "cq_test_dataset.json"
OUTPUT_PATH = LOG_DIR / "cq_anchor_results.json"

RES_COLL = "ran5_resolution_chunks"
TS_SECTIONS_COLL = RES_COLL.replace("_resolution_chunks", "_ts_sections")  # D Phase-7 VDB(커버리지 산정)
EMAIL_FIELDS = ["chunkId", "messageId", "subject", "bracketIds", "meetingAnchors"]
SEMANTIC_CHANNELS = ("tdoc", "resolution", "section")
DET_CHANNELS = ("meeting", "agenda", "cr")
HARD_CHANNELS = SEMANTIC_CHANNELS + DET_CHANNELS  # E-3 산출 = channel 보유 앵커(easy 판별자)
STATE_ENUM = ["candidate", "provisional", "active", "stale", "retired"]

# 기대 차원은 encoder_for(RES_COLL).dim에서 읽어 컬렉션 선언과 일치시킨다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.embedding_registry import encoder_for  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

EMBED_DIM = encoder_for(RES_COLL).dim
DISTANCE_NAME = "Cosine"
HARD_MAX_TOKEN = 7500
# E-1에서 측정한 easy 앵커 총수를 상태 구분 없이 비교한다.
# E-4가 active를 stale로 바꾸므로 active 건수를 이 값과 비교하지 않는다.
# 새 설치는 main에서 최초 E-1 측정 기록의 값으로 교체한다.
EASY_BASELINE = 3305

SAMPLE_SEED = 1729   # 공개 재현 파라미터 (Script ③ RNG_SEED와 동일 계열)
SCORE_TOL = 1e-6     # Neo4j double 왕복 대비 점수 허용 오차
CSO_TOL = 1e-9       # jaccard round(4) 재계산 동일성 허용 오차


def parse_metrics_log(path: Path) -> dict:
    """런 로그 말미 ##METRICS## JSON 파싱 (독립 산출물 대조용)."""
    text = path.read_text(encoding="utf-8")
    idx = text.rindex("##METRICS##")
    return json.loads(text[idx + len("##METRICS##"):])


def scroll_records(qc, coll, fields, batch=10000, *, with_vectors=False):
    """빈 중간 페이지도 next offset이 끝날 때까지 순회한다."""
    offset = None
    while True:
        pts, offset = qc.scroll(coll, limit=batch, offset=offset,
                                with_payload=fields, with_vectors=with_vectors)
        yield from pts
        if offset is None:
            break


def scroll_points(qc, coll, fields, batch=10000):
    """(point_id, payload) 전수 스트림."""
    for point in scroll_records(qc, coll, fields, batch):
        yield point.id, (point.payload or {})


# ---------------------------------------------------------------------------
# CQ-3-1 ~ CQ-3-7
# ---------------------------------------------------------------------------
def _id_set_gap(qd_ids, neo_ids):
    """두 저장소의 ID 집합 차이(양방향). 수가 같아도 ID 가 다르면 여기서 드러난다."""
    only_neo4j, only_qdrant = sorted(neo_ids - qd_ids), sorted(qd_ids - neo_ids)
    return only_neo4j, only_qdrant


def _finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def cq_3_1(qc, driver, embed_metrics):
    """Resolution 임베딩 모집단 = Neo4j Resolution 의 resolutionId 집합 (개체 기준).

    판정은 ID 집합의 양방향 일치와 런 로그의 개수 일치를 따로 본다. 수만 비교하면
    재파싱으로 ID 가 바뀐 Resolution 이 같은 수의 낡은 포인트와 맞바꿔져도 통과한다.
    point 총수와 다청크 overflow 는 기록형이다.
    """
    qd_ids, points_total, bad_ids = set(), 0, 0
    for _, pl in scroll_points(qc, RES_COLL, ["resolutionId"]):
        points_total += 1
        rid = pl.get("resolutionId")
        if isinstance(rid, str) and rid.strip():
            qd_ids.add(rid)
        else:
            bad_ids += 1
    neo_ids, neo_total = set(), 0
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        for rec in sess.run("MATCH (r:Resolution) RETURN r.resolutionId AS i"):
            neo_total += 1
            if isinstance(rec["i"], str) and rec["i"].strip():
                neo_ids.add(rec["i"])
    only_neo4j, only_qdrant = _id_set_gap(qd_ids, neo_ids)
    log_res = embed_metrics.get("resolutions")
    identity_ok = not only_neo4j and not only_qdrant and bad_ids == 0
    count_ok = (type(log_res) is int and log_res > 0
                and len(qd_ids) == len(neo_ids) == neo_total == log_res)
    return {
        "actual": {"qdrant_distinct_resolutionId": len(qd_ids),
                   "neo4j_distinct_resolutionId": len(neo_ids),
                   "only_neo4j": len(only_neo4j), "only_qdrant": len(only_qdrant),
                   "log_resolutions": log_res, "invalid_resolutionId": bad_ids},
        "expected": {"only_neo4j": 0, "only_qdrant": 0,
                     "count": "qdrant_distinct == neo4j_distinct == 런 로그 resolutions"},
        "pass": identity_ok and count_ok,
        "detail": (f"ID 집합 {'일치' if identity_ok else '불일치'} · 수 "
                   f"{'일치' if count_ok else '불일치'} · Neo4j 에만 예시="
                   f"{only_neo4j[:3]} Qdrant 에만 예시={only_qdrant[:3]} · "
                   f"기록형: Qdrant point 총수={points_total} (= distinct "
                   f"{len(qd_ids)} + 다청크 overflow "
                   f"{points_total - len(qd_ids)}건; 런 로그 multi_chunk_resolutions="
                   f"{embed_metrics.get('multi_chunk_resolutions')}) · "
                   f"Neo4j Resolution 노드 총수={neo_total}"),
    }


def cq_3_2(qc, driver, embed_metrics):
    """isAgreement=true resolutionId 집합 == Neo4j :Resolution:Agreement resolutionId 집합."""
    agr_ids, flags, bad_payloads = set(), set(), 0
    for _, pl in scroll_points(qc, RES_COLL, ["resolutionId", "isAgreement"]):
        rid, flag = pl.get("resolutionId"), pl.get("isAgreement")
        if not isinstance(rid, str) or not rid.strip() or type(flag) is not bool:
            bad_payloads += 1
            continue
        flags.add((rid, flag))
        if flag:
            agr_ids.add(rid)
    neo_agr, neo_total = set(), 0
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        for rec in sess.run("MATCH (r:Resolution:Agreement) RETURN r.resolutionId AS i"):
            neo_total += 1
            if isinstance(rec["i"], str) and rec["i"].strip():
                neo_agr.add(rec["i"])
    only_neo4j, only_qdrant = _id_set_gap(agr_ids, neo_agr)
    log_agr = (embed_metrics.get("type_counts") or {}).get("AGR")
    label_disagreements = sum(flag != (rid in neo_agr) for rid, flag in flags)
    identity_ok = (not only_neo4j and not only_qdrant
                   and bad_payloads == 0 and label_disagreements == 0)
    count_ok = (type(log_agr) is int and log_agr >= 0
                and len(agr_ids) == len(neo_agr) == neo_total == log_agr)
    return {
        "actual": {"qdrant_isAgreement_distinct": len(agr_ids),
                   "neo4j_dual_label": len(neo_agr),
                   "only_neo4j": len(only_neo4j), "only_qdrant": len(only_qdrant),
                   "log_type_AGR": log_agr, "invalid_payloads": bad_payloads,
                   "label_disagreements": label_disagreements},
        "expected": {"only_neo4j": 0, "only_qdrant": 0,
                     "count": "qdrant distinct == Neo4j :Resolution:Agreement == 런 로그 AGR"},
        "pass": identity_ok and count_ok,
        "detail": (f"ID 집합 {'일치' if identity_ok else '불일치'} · 수 "
                   f"{'일치' if count_ok else '불일치'} · Neo4j 에만 예시="
                   f"{only_neo4j[:3]} Qdrant 에만 예시={only_qdrant[:3]} · "
                   f"런 로그 type_counts={embed_metrics.get('type_counts')}"),
    }


def cq_3_3(qc, embed_metrics):
    """임베딩 무결성: dim/Cosine · embed_failed 0 · payload tokenLen ≤ hard_max."""
    info = qc.get_collection(RES_COLL)
    vp = info.config.params.vectors
    size = getattr(vp, "size", None)
    dist = getattr(getattr(vp, "distance", None), "value", str(getattr(vp, "distance", None)))
    max_tok, n_tok, bad_tok, bad_vectors = 0, 0, 0, 0
    for point in scroll_records(qc, RES_COLL, ["tokenLen"], with_vectors=True):
        pl = point.payload or {}
        tl = pl.get("tokenLen")
        if type(tl) is int and tl >= 0:
            n_tok += 1
            max_tok = max(max_tok, tl)
        else:
            bad_tok += 1
        vector = point.vector
        if (not isinstance(vector, (list, tuple)) or len(vector) != EMBED_DIM
                or any(not _finite_number(value) for value in vector)
                or not any(value != 0 for value in vector)):
            bad_vectors += 1
    failed = embed_metrics.get("embed_failed")
    ok = (type(size) is int and size == EMBED_DIM and dist == DISTANCE_NAME
          and type(failed) is int and failed == 0 and bad_tok == 0 and bad_vectors == 0
          and n_tok == info.points_count and max_tok <= HARD_MAX_TOKEN)
    return {
        "actual": {"dim": size, "distance": dist, "embed_failed": failed,
                   "max_tokenLen": max_tok, "tokenLen_present": n_tok,
                   "invalid_tokenLen": bad_tok, "invalid_vectors": bad_vectors},
        "expected": {"dim": EMBED_DIM, "distance": DISTANCE_NAME, "embed_failed": 0,
                     "max_tokenLen": f"<= {HARD_MAX_TOKEN}",
                     "tokenLen_present": info.points_count},
        "pass": ok,
        "detail": f"points_count={info.points_count}",
    }


def cq_3_4(driver):
    """모든 candidate 앵커 6필드 완비 · source_tier≠official · 0.0<=relevance<1.0."""
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        rec = sess.run(
            "MATCH ()-[r:ANCHORS]->() WHERE r.state = 'candidate' "
            "RETURN count(r) AS total, "
            "sum(CASE WHEN r.relevance_score IS NULL OR r.temporal_validity IS NULL "
            "  OR r.source_tier IS NULL OR r.context_chunk_id IS NULL "
            "  OR r.entity_URI IS NULL THEN 1 ELSE 0 END) AS n_missing, "
            "sum(CASE WHEN r.source_tier = 'official' THEN 1 ELSE 0 END) AS n_official, "
            "sum(CASE WHEN r.relevance_score IS NULL OR r.relevance_score < 0.0 "
            "  OR r.relevance_score >= 1.0 THEN 1 ELSE 0 END) AS n_score_bad"
        ).single()
        per_ch = {row["ch"]: row["n"] for row in sess.run(
            "MATCH ()-[r:ANCHORS]->() WHERE r.state = 'candidate' "
            "RETURN r.channel AS ch, count(r) AS n")}
    ok = (rec["total"] > 0 and rec["n_missing"] == 0
          and rec["n_official"] == 0 and rec["n_score_bad"] == 0)
    return {
        "actual": {"total": rec["total"], "missing_fields": rec["n_missing"],
                   "tier_official": rec["n_official"], "score_out_of_range": rec["n_score_bad"]},
        "expected": {"total": "> 0", "missing_fields": 0,
                     "tier_official": 0, "score_out_of_range": 0},
        "pass": ok,
        "detail": f"채널별 candidate 수={per_ch}",
    }


# 채널 → (타깃 라벨·키) 매칭 조건: dangling = 채널 총수 − 매칭 수
_CH_TARGET_COND = {
    "tdoc": "t:Tdoc AND t.tdocNumber = r.entity_URI",
    "resolution": "t:Resolution AND t.resolutionId = r.entity_URI",
    "section": "t:Section AND t.sectionId = r.entity_URI",
    "meeting": "t:Meeting AND t.id = r.entity_URI",
    "agenda": ("t:AgendaItem AND r.entity_URI = "
               "'AI::' + t.meetingNumber + '::' + t.agendaNumber"),
    "cr": "t:CR AND t.tdocNumber = r.entity_URI",
}


def cq_3_5(driver, det_stats, cr_stats):
    """entity_URI 실재: 채널별 dangling 0 (타깃 라벨 + 키 일치)."""
    dangling, totals = {}, {}
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        for ch, cond in _CH_TARGET_COND.items():
            total = sess.run(
                "MATCH ()-[r:ANCHORS]->() WHERE r.state='candidate' AND r.channel=$ch "
                "RETURN count(r) AS n", ch=ch).single()["n"]
            matched = sess.run(
                f"MATCH ()-[r:ANCHORS]->(t) WHERE r.state='candidate' AND r.channel=$ch "
                f"AND {cond} RETURN count(r) AS n", ch=ch).single()["n"]
            totals[ch], dangling[ch] = total, total - matched
    ok = all(v == 0 for v in dangling.values())
    det_note = ""
    if det_stats:
        det_note = (f" · ④ write_discrepancy={det_stats.get('write_discrepancy')} "
                    f"ambiguous_dropped={det_stats.get('ambiguous_canonical_dropped')}")
    if cr_stats:
        det_note += (f" · ⑤ write_discrepancy={cr_stats.get('write_discrepancy')} "
                     f"tdoc_preserved={cr_stats.get('tdoc_preserved')}")
    return {
        "actual": {"dangling": dangling},
        "expected": {"dangling": {ch: 0 for ch in _CH_TARGET_COND}},
        "pass": ok,
        "detail": f"채널별 candidate 총수={totals}{det_note}",
    }


def cq_3_6(driver, email_cids):
    """context_chunk_id 실재: candidate cid 집합 ⊆ ran5_email_chunks chunkId 집합."""
    cand = set()
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        for rec in sess.run("MATCH ()-[r:ANCHORS]->() WHERE r.state='candidate' "
                            "RETURN DISTINCT r.context_chunk_id AS cid"):
            cand.add(rec["cid"])
    orphans = cand - email_cids
    return {
        "actual": {"candidate_distinct_cid": len(cand), "orphan_cid": len(orphans)},
        "expected": {"orphan_cid": 0},
        "pass": len(orphans) == 0,
        "detail": (f"이메일 청크 모집단={len(email_cids)} · orphan 예시="
                   f"{sorted(orphans)[:3] if orphans else []}"),
    }


def cq_3_7(driver):
    """easy/hard 배타 (Spec §8) — easy 총수·간선 유형·허용 state 값을 검사한다.

    판별자 = **channel 유무**(easy=없음 / hard=있음). 상태(state)는 판별자가 아니다: E-4가
    easy를 active→stale로 옮기고 contact 앵커는 provisional로 존재하므로, 상태를 열거하거나
    상태별 총수를 고정하면 허용된 상태 전이에도 실패할 수 있다.
    이 검사는 (1) easy 총수, (2) easy/hard별 노드 라벨·relevance 조건, (3) state 허용값 5개를 확인한다.
    """
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        easy_total = sess.run(
            "MATCH ()-[r:ANCHORS]->() WHERE r.channel IS NULL "
            "RETURN count(r) AS n").single()["n"]
        easy_bad = sess.run(
            "MATCH (a)-[r:ANCHORS]->(b) WHERE r.channel IS NULL "
            "AND (NOT (a:EmailThread AND b:Spec) OR r.relevance_score <> 1.0) "
            "RETURN count(r) AS n").single()["n"]
        hard_bad = sess.run(
            "MATCH (a)-[r:ANCHORS]->() WHERE r.channel IN $chs "
            "AND (NOT a:EmailMessage OR r.relevance_score = 1.0) "
            "RETURN count(r) AS n", chs=list(HARD_CHANNELS)).single()["n"]
        bad_state = sess.run(
            "MATCH ()-[r:ANCHORS]->() WHERE r.state IS NULL OR NOT r.state IN $st "
            "RETURN count(r) AS n", st=STATE_ENUM).single()["n"]
        hard_total = sess.run(
            "MATCH ()-[r:ANCHORS]->() WHERE r.channel IN $chs "
            "RETURN count(r) AS n", chs=list(HARD_CHANNELS)).single()["n"]
        unknown_channel = sess.run(
            "MATCH ()-[r:ANCHORS]->() WHERE r.channel IS NOT NULL "
            "AND NOT r.channel IN $chs RETURN count(r) AS n",
            chs=[*HARD_CHANNELS, "contact"]).single()["n"]
    ok = (easy_total == EASY_BASELINE and easy_bad == 0
          and hard_bad == 0 and bad_state == 0 and unknown_channel == 0)
    return {
        "actual": {"easy_total_channel_null": easy_total,
                   "easy_shape_violation": easy_bad,
                   "hard_shape_violation": hard_bad,
                   "state_outside_p7_enum": bad_state,
                   "unknown_channel": unknown_channel},
        "expected": {"easy_total_channel_null": EASY_BASELINE,
                     "easy_shape_violation": 0, "hard_shape_violation": 0,
                     "state_outside_p7_enum": 0},
        "pass": ok,
        "detail": (f"hard(channel 보유) 총수={hard_total} · easy = channel 부재 + "
                   f"EmailThread→Spec + relevance 1.0, hard = channel 보유 + "
                   f"EmailMessage 출발 + relevance≠1.0 조건을 검사한다. easy 총수는 상태 전이와 "
                   f"무관하게 E-1 산출 총수와 비교한다"),
    }


# ---------------------------------------------------------------------------
# CQ-3-8 ~ CQ-3-10
# ---------------------------------------------------------------------------
def cq_3_8(driver, theta_json):
    """θ 도출 기록: 재계산 일치 + dry_run 아님 + live min>=θ + post_counts 일치 + stoplist 잔존 0."""
    problems = []
    if theta_json.get("dry_run") is not False:
        problems.append("θ 도출 JSON이 dry-run 산출물(절단 미수행)")
    thetas = {}
    for ch in SEMANTIC_CHANNELS:
        rec = (theta_json.get("theta") or {}).get(ch)
        if not rec:
            problems.append(f"{ch}: theta 기록 없음")
            continue
        np95, valley = rec.get("noise_p95"), rec.get("valley")
        values = [np95, rec.get("theta")] + ([valley] if valley is not None else [])
        if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
            problems.append(f"{ch}: theta/noise/valley must be finite numbers")
            continue
        recomputed = max(np95, valley) if valley is not None else np95
        if abs(rec.get("theta") - recomputed) > 1e-12:
            problems.append(f"{ch}: theta {rec.get('theta')} != 재계산 {recomputed}")
        thetas[ch] = rec.get("theta")
        nc = ((theta_json.get("noise_control") or {}).get("channels") or {}).get(ch) or {}
        if not _finite_number(nc.get("p95")) or nc.get("p95") != np95:
            problems.append(f"{ch}: noise_control p95 != theta noise_p95")
    stop_uris = sorted({u for e in (theta_json.get("stoplist") or {}).get("entries", [])
                        for u in e.get("uris", [])})
    live_min, live_n, n_stop_live = {}, {}, 0
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        for ch in SEMANTIC_CHANNELS:
            rec = sess.run(
                "MATCH ()-[r:ANCHORS]->() WHERE r.channel=$ch AND r.state='candidate' "
                "RETURN min(r.relevance_score) AS mn, count(r) AS n", ch=ch).single()
            live_min[ch], live_n[ch] = rec["mn"], rec["n"]
            post = ((theta_json.get("prune") or {}).get("post_counts") or {}).get(ch)
            if type(post) is not int or type(live_n[ch]) is not int or live_n[ch] != post:
                problems.append(f"{ch}: 라이브 {live_n[ch]} != prune 기록 post_counts {post}")
            if live_n[ch] == 0:
                problems.append(f"{ch}: 절단 후 후보 0건")
            elif not _finite_number(live_min[ch]):
                problems.append(f"{ch}: live min must be a finite number")
            elif thetas.get(ch) is not None and live_min[ch] < thetas[ch] - 1e-12:
                problems.append(f"{ch}: live min {live_min[ch]} < theta {thetas[ch]}")
        if stop_uris:
            n_stop_live = sess.run(
                "MATCH ()-[r:ANCHORS]->() WHERE r.channel='section' AND r.state='candidate' "
                "AND r.entity_URI IN $u RETURN count(r) AS n", u=stop_uris).single()["n"]
            if n_stop_live != 0:
                problems.append(f"stoplist URI 라이브 잔존 {n_stop_live}건")
    return {"actual": {"theta": thetas,
                       "live_min": {ch: value if _finite_number(value) else repr(value)
                                    for ch, value in live_min.items()}, "live_counts": live_n,
                       "stoplist_uris": len(stop_uris), "stoplist_live_edges": n_stop_live,
                       "problems": problems},
            "expected": "theta==max(noise_p95,valley) · dry_run 아님 · live min>=theta · "
                        "post_counts 일치 · stoplist 잔존 0",
            "pass": not problems,
            "detail": (f"rng_seed={theta_json.get('rng_seed')} "
                       f"n_noise={theta_json.get('n_noise')} "
                       f"n_boot={theta_json.get('n_boot')} — 측정 분포 도출 근거 기록 존재"
                       f"(하드코딩 아님)")}


def cq_3_9(qc, driver, theta_json, email_map, sample_n):
    """고정 seed 표본의 corroboration·top-1·θ/stoplist 결과를 재계산해 허용 오차 내에서 비교한다."""
    thetas = {ch: theta_json["theta"][ch]["theta"] for ch in SEMANTIC_CHANNELS}
    stop_set = {u for e in theta_json["stoplist"]["entries"] for u in e.get("uris", [])}
    rng = random.Random(SAMPLE_SEED)
    universe = sorted(email_map)
    sample = rng.sample(universe, min(sample_n, len(universe)))

    pts = []
    ids = [email_map[c] for c in sample]
    for i in range(0, len(ids), 200):
        pts.extend(qc.retrieve(s3.EMAIL_COLL, ids=ids[i:i + 200],
                               with_payload=EMAIL_FIELDS, with_vectors=True))
    got = {(p.payload or {}).get("chunkId") for p in pts}
    missing_pts = sorted(set(sample) - got)
    if len(pts) != len(sample) or got != set(sample):
        raise ValueError("CQ-3-9 retrieve 결과가 표본 chunkId 집합·개수와 다릅니다")
    for point in pts:
        payload = point.payload or {}
        cid, mid = payload.get("chunkId"), payload.get("messageId")
        if (not isinstance(cid, str) or not cid or type(point.id) not in (int, str)
                or type(email_map[cid]) not in (int, str) or point.id != email_map[cid]
                or not isinstance(mid, str) or not mid):
            raise ValueError("CQ-3-9 표본의 chunkId/point id/messageId가 잘못되었습니다")
        subject, brackets, meetings = (payload.get("subject"), payload.get("bracketIds"),
                                       payload.get("meetingAnchors"))
        if subject is not None and not isinstance(subject, str):
            raise ValueError("CQ-3-9 subject는 문자열이어야 합니다")
        for name, values in (("bracketIds", brackets), ("meetingAnchors", meetings)):
            if values is not None and (not isinstance(values, list)
                                      or any(not isinstance(v, str) for v in values)):
                raise ValueError(f"CQ-3-9 {name}는 문자열 목록이어야 합니다")
        if (not isinstance(point.vector, (list, tuple)) or not point.vector
                or any(not _finite_number(value) for value in point.vector)):
            raise ValueError("CQ-3-9 표본 벡터가 비어 있거나 비유한 값입니다")

    tdoc_set, res_meet, res_tokens, section_ids = s3.preload(driver)

    vecs = [p.vector for p in pts]
    hits_by_ch = {ch: [] for ch in SEMANTIC_CHANNELS}
    for ch, (coll, fields) in s3.CHANNELS.items():
        for i in range(0, len(vecs), 128):
            reqs = [qm.QueryRequest(query=v, limit=s3.TOP_K, with_payload=fields)
                    for v in vecs[i:i + 128]]
            responses = qc.query_batch_points(coll, requests=reqs)
            if len(responses) != len(reqs):
                raise ValueError(f"CQ-3-9 {ch} 응답 개수가 요청과 다릅니다")
            hits_by_ch[ch].extend(responses)

    predicted, pred_below, pred_stop, tied_n = {}, 0, 0, 0
    for i, p in enumerate(pts):
        pl = p.payload or {}
        cid, mid = pl.get("chunkId"), pl.get("messageId")
        subj_toks = s3.tokenize(pl.get("subject") or "")
        br_tdocs = s3.extract_bracket_tdocs(pl.get("bracketIds"))
        meet_keys = {s3.norm_meet_key(t) for t in (pl.get("meetingAnchors") or [])} - {None}
        cbtd = bool(br_tdocs & tdoc_set)
        for ch in SEMANTIC_CHANNELS:
            hits = hits_by_ch[ch][i].points
            if not hits:
                continue
            if any(not _finite_number(hit.score) for hit in hits):
                raise ValueError(f"CQ-3-9 {ch} 검색 점수는 유한한 숫자여야 합니다")
            # Spec §4.1 전순서 — ②와 동일 규칙(헬퍼 재사용)으로 동점 best-hit 확정.
            # hits[0]을 선택하면 동점 결과의 반환 순서에 따라 대상이 달라질 수 있으므로 같은 정렬 규칙을 적용한다.
            best = max(h.score for h in hits)
            tied = [h for h in hits if h.score == best]
            if len(tied) > 1:
                tied_n += 1
                top1 = min(tied, key=lambda h: s3.tiebreak_key(
                    h, ch, br_tdocs, meet_keys, subj_toks, res_meet, res_tokens))
            else:
                top1 = tied[0]
            hp = top1.payload or {}
            score = top1.score
            if score >= 1.0:
                score = 0.9999
            cbm, cmm, cso, uri = False, None, None, None
            if ch == "tdoc":
                uri = hp.get("tdocNumber")
                cbm = bool(br_tdocs & {h.payload.get("tdocNumber")
                                       for h in hits if h.payload})
                hit_meet = s3.meet_key_from_id(hp.get("meetingId"))
                if meet_keys and hit_meet:
                    cmm = hit_meet in meet_keys
                cso = s3.jaccard(subj_toks, s3.tokenize(hp.get("title") or ""))
            elif ch == "resolution":
                uri = hp.get("resolutionId")
                r_meets = res_meet.get(uri)
                if meet_keys and r_meets:
                    cmm = bool(meet_keys & r_meets)
                cso = s3.jaccard(subj_toks, res_tokens.get(uri, frozenset()))
            else:
                cso = s3.jaccard(subj_toks, s3.tokenize(hp.get("sectionTitle") or ""))
            if ch == "section":
                uris = []
                for rel in hp.get("specReleases") or []:
                    cand = f"{hp.get('specNumber')}-{rel}-{hp.get('sectionNumber')}"
                    if cand in section_ids:
                        uris.append(cand)
            else:
                uris = [uri] if uri else []
            for u in uris:
                if float(score) < thetas[ch]:
                    pred_below += 1
                    continue
                if ch == "section" and u in stop_set:
                    pred_stop += 1
                    continue
                predicted[(cid, ch, u)] = {"mid": mid, "score": float(score),
                                           "cbm": cbm, "cmm": cmm, "cso": cso,
                                           "cbtd": cbtd}

    # 같은 (chunk, channel, URI)의 간선을 목록에 모두 보관한다. 한 행만 저장하면 조회 순서에 따라
    # 다른 message를 참조하는 중복 간선이 덮어써져 검사에서 누락될 수 있다.
    live = {}
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        for i in range(0, len(sample), 500):
            for rec in sess.run(
                    "MATCH (m:EmailMessage)-[r:ANCHORS]->() "
                    "WHERE r.state='candidate' AND r.channel IN $chs "
                    "AND r.context_chunk_id IN $cids "
                    "RETURN m.id AS mid, r.context_chunk_id AS cid, r.channel AS ch, "
                    "r.entity_URI AS uri, r.relevance_score AS score, "
                    "r.corr_bracketId_match AS cbm, r.corr_meeting_match AS cmm, "
                    "r.corr_subject_overlap AS cso, "
                    "r.corr_bracketId_tdoc_direct AS cbtd",
                    chs=list(SEMANTIC_CHANNELS), cids=sample[i:i + 500]):
                live.setdefault((rec["cid"], rec["ch"], rec["uri"]), []).append({
                    "mid": rec["mid"], "score": rec["score"], "cbm": rec["cbm"],
                    "cmm": rec["cmm"], "cso": rec["cso"], "cbtd": rec["cbtd"]})
    live_rows = sum(len(v) for v in live.values())
    duplicates = sorted((k, len(v)) for k, v in live.items() if len(v) > 1)

    def _near_theta(ch, sc):
        return _finite_number(sc) and abs(sc - thetas[ch]) <= SCORE_TOL

    missing, unexpected, boundary = [], [], 0
    for k in set(predicted) - set(live):
        if _near_theta(k[1], predicted[k]["score"]):
            boundary += 1
        else:
            missing.append(k)
    for k in set(live) - set(predicted):
        for lv in live[k]:
            if _near_theta(k[1], lv["score"]):
                boundary += 1
            else:
                unexpected.append(k)

    mismatches = []
    for k, lv in ((k, lv) for k in set(predicted) & set(live) for lv in live[k]):
        pr = predicted[k]
        if lv["mid"] != pr["mid"]:
            mismatches.append((k, "mid", pr["mid"], lv["mid"]))
        if not _finite_number(lv["score"]) or abs(lv["score"] - pr["score"]) > SCORE_TOL:
            mismatches.append((k, "score", pr["score"], lv["score"]))
        for sig in ("cbm", "cbtd"):
            if type(lv[sig]) is not bool or lv[sig] != pr[sig]:
                mismatches.append((k, sig, pr[sig], lv[sig]))
        if (lv["cmm"] is None) != (pr["cmm"] is None) or (
                pr["cmm"] is not None and (type(lv["cmm"]) is not bool
                                            or lv["cmm"] != pr["cmm"])):
            mismatches.append((k, "cmm", pr["cmm"], lv["cmm"]))
        if (lv["cso"] is None) != (pr["cso"] is None) or (
                pr["cso"] is not None and (not _finite_number(lv["cso"])
                                            or abs(lv["cso"] - pr["cso"]) > CSO_TOL)):
            mismatches.append((k, "cso", pr["cso"], lv["cso"]))

    # 표본이 비면 비교가 한 번도 일어나지 않는다 — 검사 부재를 PASS 로 두지 않는다.
    ok = (bool(sample) and not missing_pts and not missing and not unexpected
          and not mismatches and not duplicates)
    return {"actual": {"sample_chunks": len(sample), "retrieved": len(pts),
                       "predicted_survivors": len(predicted), "live_edges": live_rows,
                       "live_edge_keys": len(live),
                       "duplicate_edge_keys": len(duplicates),
                       "missing": len(missing), "unexpected": len(unexpected),
                       "value_mismatch": len(mismatches),
                       "boundary_tolerance_excused": boundary,
                       "pred_pruned_below_theta": pred_below,
                       "pred_stoplisted": pred_stop,
                       "tiebreak_invoked": tied_n},
            "expected": {"sample_chunks": ">0", "missing": 0, "unexpected": 0,
                         "value_mismatch": 0, "duplicate_edge_keys": 0,
                         "retrieved": len(sample)},
            "pass": ok,
            "detail": (f"seed={SAMPLE_SEED} · ② 헬퍼 importlib 재사용 재계산"
                       f"(저장 벡터 재사용, LLM·임베딩 호출 0) · "
                       f"missing 예시={missing[:3]} unexpected 예시={unexpected[:3]} "
                       f"mismatch 예시={mismatches[:3]} 미회수 표본={missing_pts[:3]} "
                       f"중복 간선 예시={duplicates[:3]}")}


def measure_section_coverage(qc, driver):
    """Section 의미앵커 커버리지 라이브 재측정(현재 저장된 KG·VDB 값 사용 — §0.1).

    커버리지 = (KG distinct (spec, sectionNumber) 쌍 ∩ ran{N}_ts_sections VDB 임베딩 쌍)
    / KG distinct 쌍 총수. spec = Section 이 BELONGS_TO_SPEC 로 잇는 Spec 의 specNumber
    (릴리스 구분 없이 집계). sectionId를 첫 하이픈에서 끊으면 여러 부로 된 규격(38.521-1·38.521-2)이
    모두 `38.521`로 처리되어 VDB 의 specNumber 와 맞지 않고, 다른 부의 같은 번호가 한 쌍으로
    합쳐진다. 소속 Spec이 없는 Section은 (None, 번호)로 저장되어 미임베딩 쌍에 포함된다. 미임베딩 쌍은
    D Phase-7 VDB 에 없어 의미앵커 불가(known limitation). RAN1 설계-스펙의
    커버리지 정의로 현재 저장된 값을 계산 — KG∩VDB 분자·KG-쌍 분모(§0.5 3-WG corroboration).
    """
    kg = set()
    with driver.session(default_access_mode=READ_ACCESS) as sess:
        for rec in sess.run(
                "MATCH (x:Section) WHERE x.sectionId IS NOT NULL AND "
                "x.sectionNumber IS NOT NULL "
                "OPTIONAL MATCH (x)-[:BELONGS_TO_SPEC]->(sp:Spec) "
                "RETURN sp.specNumber AS spec, x.sectionNumber AS sn"):
            kg.add((rec["spec"], str(rec["sn"])))
    vdb = set()
    for _, pl in scroll_points(qc, TS_SECTIONS_COLL, ["specNumber", "sectionNumber"]):
        sp, sn = pl.get("specNumber"), pl.get("sectionNumber")
        if sp is not None and sn is not None:
            vdb.add((sp, str(sn)))
    n_kg, n_emb = len(kg), len(kg & vdb)
    pct = round(100.0 * n_emb / n_kg, 1) if n_kg else 0.0
    return {"embedded": n_emb, "kg_pairs": n_kg, "gap": n_kg - n_emb,
            "pct": pct, "frac": f"{n_emb}/{n_kg}", "pct_str": f"{pct:.1f}"}


def cq_3_10(qc, driver):
    """Section 커버리지 known limitation 기록: 라이브 커버리지(embedded/KG 쌍)·미임베딩 gap
    쌍·백분율 명시 + '앵커 0' 단정 부재. 리터럴 하드코딩 없이 라이브 재측정값을 문서에서 확인."""
    cov = measure_section_coverage(qc, driver)
    if not RESULTS_DOC.exists():
        return {"actual": {"coverage": cov, "doc": "부재"}, "expected": str(RESULTS_DOC),
                "pass": False, "detail": "step3_measured_results.md 미작성"}
    text = RESULTS_DOC.read_text(encoding="utf-8")
    markers = {cov["frac"]: cov["frac"] in text,
               cov["pct_str"]: cov["pct_str"] in text,
               str(cov["gap"]): str(cov["gap"]) in text,
               "known limitation": "known limitation" in text.lower()}
    forbidden_anchor_zero = "앵커 0" in text
    ok = all(markers.values()) and not forbidden_anchor_zero
    return {"actual": {"coverage": cov, "markers": markers,
                       "forbidden_anchor_zero_claim": forbidden_anchor_zero},
            "expected": f"라이브 커버리지 마커({cov['frac']}·{cov['pct_str']}%·{cov['gap']}쌍)"
                        " + 'known limitation' + '앵커 0' 단정 부재",
            "pass": ok, "detail": f"doc={RESULTS_DOC} · 라이브 재측정(하드코딩 리터럴 0)"}


QUESTIONS = [
    ("CQ-3-1", "population-integrity",
     "Qdrant ran5_resolution_chunks의 resolutionId 집합이 Neo4j Resolution resolutionId"
     " 집합과 양방향으로 같고 그 수가 ① 런 로그와 일치하는가? (point 총수는 다청크 분할로"
     " 별도 기록)"),
    ("CQ-3-2", "dual-label",
     "isAgreement=true resolutionId 집합이 Neo4j :Resolution:Agreement resolutionId 집합과"
     " 양방향으로 같고 그 수가 런 로그 AGR과 일치하는가? (point 수 기준 비교 금지)"),
    ("CQ-3-3", "embedding-integrity",
     "임베딩이 선언된 공간의 dim·Cosine이고 embed_failed=0이며 모든 point의 tokenLen이"
     " hard_max(7,500) 이하인가?"),
    ("CQ-3-4", "field-integrity",
     "모든 candidate 앵커가 6필드 완비이고 source_tier가 official이 아니며"
     " 0.0<=relevance_score<1.0인가?"),
    ("CQ-3-5", "uri-referential",
     "모든 candidate 앵커의 entity_URI가 채널별 해당 D 노드의 라벨과 식별자에 일치하는가(dangling 0)?"),
    ("CQ-3-6", "chunk-referential",
     "모든 candidate 앵커의 context_chunk_id가 ran5_email_chunks에 실재하는가(orphan 0)?"),
    ("CQ-3-7", "easy-hard-exclusivity",
     "E-1 easy(channel 부재)와 E-3 hard(channel 보유)가 서로소이고"
     " easy 총수(상태 무관)가 E-1 산출 3,305와 일치하는가?"),
    ("CQ-3-8", "theta-derivation",
     "채널별 θ가 측정 분포(잡음 대조 p95 + bimodal valley)에서 도출·기록되었고"
     "(하드코딩 아님) 라이브 엣지가 θ 절단·stoplist와 정합인가?"),
    ("CQ-3-9", "corroboration-determinism",
     "seeded 표본 재계산(top-1 선택·클램프·release 변형 확장·corroboration 4신호·생존"
     " 예측)이 저장된 간선과 점수·θ 경계 허용 오차 내에서 일치하고 같은 (chunk, channel, URI) 간선이 하나뿐인가"
     "(LLM 0)?"),
    ("CQ-3-10", "coverage-honesty",
     "Section 미임베딩 커버리지(라이브 embedded/KG 쌍·백분율·미임베딩 gap 쌍)가 known"
     " limitation으로 기록되었고 '앵커 0' 단정이 없는가?"),
]


def main():
    ap = argparse.ArgumentParser(description="E-3 hard 앵커 CQ-3-1~10 게이트(전부 blocking)")
    ap.add_argument("--sample", type=int, default=500,
                    help="CQ-3-9 표본 청크 수(동일 모집단에 고정 seed로 표본 선택)")
    args = ap.parse_args()
    if args.sample <= 0:
        ap.error("--sample 은 1 이상 — 표본 0 이면 CQ-3-9 비교가 일어나지 않는다")

    # 새 설치는 최초 E-1 보존량과 실제 E-3 커버리지의 저장된 검증 기록을 읽는다.
    # env가 없는 기존 설치는 위의 역사 계약을 그대로 사용한다.
    import os
    if os.environ.get("SPECTRA_EMAIL_E3_CONTRACT_ROOT"):
        global EASY_BASELINE, RESULTS_DOC, QUESTIONS
        helper_path = PROJECT_ROOT / "scripts/tsg/RAN/email/common/phase-3/fresh_contract.py"
        helper_spec = importlib.util.spec_from_file_location("email_e3_fresh_contract", helper_path)
        helper = importlib.util.module_from_spec(helper_spec)
        helper_spec.loader.exec_module(helper)
        EASY_BASELINE, RESULTS_DOC = helper.consume("RAN5")
        QUESTIONS = [(qid, cat, ("E-1 easy(channel 부재)와 E-3 hard(channel 보유)가 서로소이고 "
                     f"easy 총수(상태 무관)가 최초 E-1 실측 {EASY_BASELINE:,}와 일치하는가?"
                     if qid == "CQ-3-7" else question)) for qid, cat, question in QUESTIONS]

    missing_pre = [str(p) for p in (EMBED_LOG, THETA_JSON_PATH, DET_STATS_PATH,
                                    CR_STATS_PATH)
                   if not p.exists()]
    if missing_pre:
        sys.exit(f"ABORT: 선행 산출물 부재 — {missing_pre}")

    embed_metrics = parse_metrics_log(EMBED_LOG)
    theta_json = json.loads(THETA_JSON_PATH.read_text(encoding="utf-8"))
    det_stats = json.loads(DET_STATS_PATH.read_text(encoding="utf-8"))
    cr_stats = json.loads(CR_STATS_PATH.read_text(encoding="utf-8"))

    with closing(QdrantClient(host="localhost", port=6333, timeout=120)) as qc, \
            closing(GraphDatabase.driver(s3.NEO4J_URI, auth=s3.NEO4J_AUTH)) as driver:
        print(f"[setup] {s3.EMAIL_COLL} chunkId→point_id 맵 로딩...")
        email_map, n_pts = {}, 0
        for pid, pl in scroll_points(qc, s3.EMAIL_COLL, ["chunkId"]):
            n_pts += 1
            cid = pl.get("chunkId")
            if not isinstance(cid, str) or not cid.strip() or cid in email_map:
                raise ValueError("email chunkId가 없거나 중복입니다")
            email_map[cid] = pid
        print(f"[setup] points={n_pts} distinct_chunkId={len(email_map)}")

        verdicts = {
            "CQ-3-1": cq_3_1(qc, driver, embed_metrics),
            "CQ-3-2": cq_3_2(qc, driver, embed_metrics),
            "CQ-3-3": cq_3_3(qc, embed_metrics),
            "CQ-3-4": cq_3_4(driver),
            "CQ-3-5": cq_3_5(driver, det_stats, cr_stats),
            "CQ-3-6": cq_3_6(driver, set(email_map)),
            "CQ-3-7": cq_3_7(driver),
            "CQ-3-8": cq_3_8(driver, theta_json),
            "CQ-3-9": cq_3_9(qc, driver, theta_json, email_map, args.sample),
            "CQ-3-10": cq_3_10(qc, driver),
        }

    results, n_fail = [], 0
    for cq_id, cat, question in QUESTIONS:
        v = verdicts[cq_id]
        status = "PASS" if v["pass"] else "FAIL"
        n_fail += 0 if v["pass"] else 1
        print(f"{'✅' if v['pass'] else '❌'} {cq_id} [{cat}] {status}")
        print(f"   actual={json.dumps(v['actual'], ensure_ascii=False, default=str)}")
        if v.get("detail"):
            print(f"   {v['detail']}")
        results.append({"id": cq_id, "category": cat, "blocking": True,
                        "question": question, "status": status,
                        "actual": v["actual"], "expected": v["expected"],
                        "detail": v.get("detail", "")})

    write_json_atomic(CQ_DATASET_PATH, {
        "dataset": "ran5_email_hard_anchor_cq",
        "blocking_total": len(QUESTIONS),
        "questions": [{"id": q[0], "category": q[1], "blocking": True,
                       "question": q[2]} for q in QUESTIONS],
    })

    gate = n_fail == 0
    write_json_atomic(OUTPUT_PATH, {
        "metadata": {"run_ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                     "dataset": "ran5_email_hard_anchor_cq",
                     "sample_seed": SAMPLE_SEED, "sample_n": args.sample,
                     "blocking_total": len(QUESTIONS), "blocking_fail": n_fail,
                     "gate_100pct": gate},
        "results": results,
    })
    print(f"\n게이트: {'PASS' if gate else 'FAIL'} "
          f"({len(QUESTIONS) - n_fail}/{len(QUESTIONS)} blocking PASS)")
    print(f"결과: {OUTPUT_PATH}")
    return 0 if gate else 1


if __name__ == "__main__":
    sys.exit(main())
