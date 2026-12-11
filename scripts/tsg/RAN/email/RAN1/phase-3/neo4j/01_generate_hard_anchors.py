#!/usr/bin/env python3
"""01_generate_hard_anchors.py — E-3 hard 앵커 생성: 이메일 청크 → D 노드 semantic 후보 ANCHORS (E-3 / S3)

Spec: docs/tsg/RAN/email/RAN1/phase-3/design-spec/hard_anchor_spec.md
      §1(채널: Tdoc PRIMARY·Resolution CORE·Section SECONDARY) §4(약한 감독 — 결정론
      corroboration 4신호, scalar 폴딩 금지) §5(앵커 객체 6필드 + 저장 형태)
      §7(멱등 MERGE·RAN 독립) §10.1(θ 없이 전량 후보 생성 — θ 절단은 S4)
Ontology: ontology/schema/email-ontology.ttl (E층 분리 SoT). D `ontology/schema/tdoc-ontology.ttl` FROZEN —
      본 스크립트는 D 스키마를 변경하지 않고 기존 D 노드에 ANCHORS 엣지만 가산.
Cycle: Email Layer E-3 (hard 앵커) S3 — Script ② (Script ① = qdrant/01_load_resolution_chunks.py)
배경: E-1 easy 앵커(EmailThread-[:ANCHORS {state:'active', relevance_score:1.0}]->Spec)는
      명시 spec 참조만 커버. E-3는 implicit citation L⊆E×D를 semantic-search-first로
      후보화: ran1_email_chunks 저장 벡터(재임베딩 0)로 3개 semantic 채널 컬렉션을
      top-k 질의, 채널별 best-hit 1건 = 후보 앵커(state='candidate', relevance<1.0).
      결정론 Meeting/AgendaItem 채널의 앵커 기록은 S4로 이월 — §4의 relevance 정의가
      semantic cosine 기반이라 S3 시점에 결정론 채널의 relevance 값이 존재하지 않고,
      임의 상수 부여는 금지되므로(임의 기준 금지 원칙) S3 산출(semantic 채널과
      결정론 신호의 실측 일치율)에서 도출한다. 본 스크립트는 그 일치율 통계를
      집계해 JSON으로 저장(S4 입력). corroboration 신호는 전부 결정론(LLM 0):
        - corr_bracketId_match: 이메일 bracket tdoc# ∈ top-k hit tdocNumber (Tdoc 채널만;
          비-Tdoc 채널 false — 채널 상응 신호는 E-4 정련)
        - corr_meeting_match: 이메일 회의 태그(정규화) vs 타깃 회의 (Tdoc=payload
          meetingId, Resolution=MADE_AT 프리로드, Section=N/A→null)
        - corr_subject_overlap: subject 토큰 vs 타깃 텍스트 토큰 Jaccard (Tdoc=title,
          Resolution=content 토큰셋 프리로드, Section=sectionTitle)
        - corr_bracketId_tdoc_direct: bracket tdoc#가 Tdoc 노드로 실재 (청크 수준)
      Section 채널 entity_URI: KG Section 키는 release-키 형식(스펙-Rel-NN-절)이고 Qdrant
      포인트 키는 spec-절 형식이므로, hit 포인트의 specReleases(이 텍스트-버전이 유효한
      release 목록 — 컬렉션 빌드의 실측 사실)에 열거된 release 변형 노드 전부로 확장해
      앵커한다(추론 0, release-scoped recall 보존; KG 미실재 변형은 스킵 후 계수).
사용: python3 scripts/tsg/RAN/email/RAN1/phase-3/neo4j/01_generate_hard_anchors.py [--limit N] [--page-size 128]
LLM 호출: 없음 (저장 벡터 재사용 — 신규 임베딩 0, 판정 0)
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import json
import math
from contextlib import closing
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client import models as qm

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

EMAIL_COLL = "ran1_email_chunks"
# 채널 → (Qdrant 컬렉션, hit payload 필드) — Spec §1
CHANNELS = {
    "tdoc": ("ran1_tdoc_chunks", ["tdocNumber", "meetingId", "agendaItem", "title"]),
    "resolution": ("ran1_resolution_chunks", ["resolutionId"]),
    # section: entity_URI는 specNumber+specReleases+sectionNumber로 구성 (docstring 참조)
    "section": ("ran1_ts_sections", ["specNumber", "sectionNumber", "specReleases", "sectionTitle"]),
}
TOP_K = 5
SOURCE_TIER = "semi-official"  # Spec §5: mail 유래 앵커는 절대 'official' 아님 (CQ-5.3)
STATE = "candidate"            # Spec §5/§10.1: S3 산출은 전량 candidate
NEO4J_URI = axis.bolt_uri("RAN1")
NEO4J_AUTH = credentials.neo4j_auth()
STATS_PATH = _ROOT / "logs/tsg/RAN/email/RAN1/phase-3/s3_semantic_channel_stats.json"

sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-3"))
from semantic_anchors import (  # noqa: E402
    EmailPointScan, SemanticSettings, SemanticServices, generate_semantic_anchors,
    tokenize, jaccard, norm_meet_key, meet_key_from_id, extract_subject_agendas,
    best_hit_key, preload_references, validate_anchor, EmailAnchorWriter,
    _TOKEN_RE, _MEET_TOK_RE, _AI_RE, _BR_AI_RE, _CY_COMMON_SET, CYPHER as _SHARED_CYPHER,
)

# WG별 수정이 다른 진입점의 설정을 바꾸지 않도록 질의 사전을 별도로 둔다.
CYPHER = dict(_SHARED_CYPHER)
_TDOC_RE = re.compile(r"^R1-(\d+)$", re.IGNORECASE)


def extract_bracket_tdocs(bracket_ids) -> frozenset:
    """bracketIds 중 tdoc 번호만 canonical 'R1-<digits>' 로."""
    out = set()
    for b in bracket_ids or []:
        m = _TDOC_RE.match(str(b).strip())
        if m:
            out.add("R1-" + m.group(1))
    return frozenset(out)


def tiebreak_key(h, ch, br_tdocs, meet_keys, subj_toks, res_meet, res_tokens):
    return best_hit_key(h, ch, br_tdocs, meet_keys, subj_toks, res_meet, res_tokens,
                        meeting_key=meet_key_from_id, tokens=tokenize, similarity=jaccard)


def preload(driver):
    return preload_references(driver, meeting_key=meet_key_from_id, tokens=tokenize)


def validate_row(row: dict):
    return validate_anchor(row, source_tier=SOURCE_TIER, state=STATE)


class AnchorWriter(EmailAnchorWriter):
    """현재 WG의 채널과 검사 함수를 공통 배치 적재기에 연결한다."""

    def __init__(self, driver, run_ts: str, batch: int = 4000):
        super().__init__(driver, run_ts, batch, channels=CHANNELS, cyphers=CYPHER,
                         source_tier=lambda: SOURCE_TIER, state=lambda: STATE,
                         validate=lambda row: validate_row(row))


def run(limit: int | None, page_size: int):
    settings = SemanticSettings(
        email_collection=EMAIL_COLL, channels=CHANNELS, top_k=TOP_K,
        uri=NEO4J_URI, auth=NEO4J_AUTH, output=STATS_PATH, version=__version__,
    )
    services = SemanticServices(
        open_vectors=QdrantClient, open_graph=GraphDatabase.driver, query_request=qm.QueryRequest,
        preload=preload, writer=AnchorWriter, tokens=tokenize,
        bracket_tdocs=extract_bracket_tdocs, meeting_token=norm_meet_key,
        subject_agendas=extract_subject_agendas, tiebreak=tiebreak_key,
        meeting_id=meet_key_from_id, similarity=jaccard, publish=write_json_atomic,
    )
    return generate_semantic_anchors(settings, services, limit=limit, page_size=page_size)


def main():
    ap = argparse.ArgumentParser(description="E-3 hard 앵커 semantic 후보 생성 (S3)")
    ap.add_argument("--limit", type=int, default=None, help="스모크 테스트용 청크 상한")
    ap.add_argument("--page-size", type=int, default=128, help="Qdrant scroll 페이지 크기")
    args = ap.parse_args()
    if args.limit is not None and args.limit <= 0:
        ap.error("--limit 은 1 이상 — 전량은 --limit 을 빼고 실행한다")
    if args.page_size <= 0:
        ap.error("--page-size 는 1 이상이어야 합니다")
    run(args.limit, args.page_size)


if __name__ == "__main__":
    main()
