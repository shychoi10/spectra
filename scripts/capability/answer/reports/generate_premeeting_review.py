#!/usr/bin/env python3
"""
3GPP RAN1 Pre-Meeting TDoc 사전 검토 보고서 생성기 v1.7

v1.7 변경 (도메인 분류와 충돌 등급 후처리):
  - R19: _classify_agreement_domain catch-all agenda 도메인 prefix 역검증 (NTN false positive 근본 수정)
  - R20: [A] 등급 충돌유형 교차검증 강화 (Scope-expansion≠[A], 불확실 표현≠[A])
  - R21: 권고 섹션 [A/B/C] 태그 금지 + 모니터링 도메인 차별화 컨텍스트
  - R22: _fix_conflict_grade() 후처리 — [A] 등급 가드레일 위반 자동 교정 (AGR ID 미인용/불확실표현/[B]전용유형)

v1.6 변경 (자체 평가 기반 도메인 정확성 + LLM 출력 품질):
  - R13: _classify_agreement_domain agenda 교차검증 (도메인 false positive 방지)
  - R14: detect_conflicts named domain TDoc 재분류 (content 기반)
  - R15: fuzzy matching 불용어 확대 (8→20) + 임계값 상향 (3→4)
  - R16: [A] 등급 가드레일 (Agreement ID 필수 인용 규칙)
  - R17: 3줄 플레이북 → 삼성 TDoc 유무에 따른 모드 분기
  - R18: Executive Summary TOP-3 리스크 구조 강화

v1.5 변경 (GPT 2차 피드백 — 교차참조 정확성 + 전술 문서화):
  - R8: synthesize_recommendations 도메인별 Samsung TDoc 매핑 (TDoc 오연결 방지)
  - R9: §3 TDoc/Agreement 기간 라벨 명확화 ("이번 미팅" vs "과거 미팅")
  - R10: A/B/C 등급에 충돌 유형 태그 추가 (Spec-text-conflict 등)
  - R11: Hot Section에 관련 TDoc 번호 포함
  - R12: 삼성 3줄 플레이북 (지킬/열어줄/대안) 구조

v1.4 변경 (GPT 피드백 기반 구조 개선):
  - R1: 다차원 리스크 스코어 (5축 가중: agr건수/최근비율/FFS/TDoc활동/VDB증거)
  - R2: 시간축 Agreement 분류 (최근/중기/초기 버킷)
  - R3: LLM 충돌 증거 등급 [A]/[B]/[C] 구분 (직접충돌/해석리스크/주제인접)
  - R4: Samsung TDoc P0-P3 우선순위 분류
  - R5: §4 Hot Section 분석 (최근 3개 미팅 CR 2건+ 고변동 Section)
  - R6: 회사 영향도 스코어 (제출 Tdoc×1.0 + 참조 Agreement×2.0)
  - R7: Executive Summary/권고에 리스크 스코어 + Samsung P0/P1 포커스 반영

v1.3 변경:
  - C1: catch-all 도메인 2단계 재분류 (TDoc 제목 키워드 → agendaDescription fallback)
  - C2: LLM max_tokens 증가 (4000→4500/5000) + 프롬프트 heading 표준화
  - C3: Section 4 CR 이력 LIMIT 200→500 (후순위 Spec 누락 방지)
  - M1: 대응 권고 구체성 향상 (범용 문구 금지, TDoc/AGR 번호 인용 필수)
  - M2: VDB 증거 인용 한도 증가 (TS 3→5, CR 2→3) + 최소 인용 횟수 지시
  - M3: heading 통일 (#### 소제목 4개 고정 구조)
  - M4: LOW 도메인 현황 문장 추가
  - M5: 부록 A Agreement 텍스트 200자+말줄임 (잘림 방지)

회의 전 FTP에 올라온 TDoc들을 기존 Agreement/HW 결정 사항과 대조하여
충돌 가능성이 있는 TDoc을 식별하고, 선택한 회사의 표준팀에 검토 자료를 제공합니다.

데이터 소스:
- Phase-1 KG  (Neo4j): TDoc 메타데이터, 회사-TDoc 매핑
- Phase-2 KG  (Neo4j): Agreement/Conclusion/WA 원문
- Phase-3 KG  (Neo4j): TS Section 계층 구조
- Phase-4 KG  (Neo4j): CR → Section 영향 관계
- Phase-5 KG  (Neo4j): TR → Spec 영향 관계
- Phase-6 VDB (Qdrant): TDoc 본문 chunks (tdoc_chunks)
- Phase-7 VDB (Qdrant): TS Section chunks (ts_sections)
- Phase-8 VDB (Qdrant): CR 변경 chunks (cr_chunks)
- Phase-9 VDB (Qdrant): TR Section chunks (tr_sections)

보고서 구조:
  §1 Executive Summary (LLM 합성)
  §2 대상 TDoc 현황 (건수, 회사별, Agenda별)
  §3 충돌 분석 — 기존 Agreement와의 충돌 후보 (핵심 섹션)
  §4 Spec 영향 분석 — 어떤 TS Section/CR이 영향받는지
  §5 회사별 포지션 분석
  §6 대응 권고 및 Action Items (LLM 합성)
  부록 A: 충돌 후보 TDoc-Agreement 상세
  부록 B: VectorDB 검색 증거
  부록 C: 약어 목록

Usage:
    python3 generate_premeeting_review.py RAN1#122b
    python3 generate_premeeting_review.py RAN1#122b --no-llm
    python3 generate_premeeting_review.py RAN1#122b --no-vectordb
    python3 generate_premeeting_review.py RAN1#122b --focus-company Samsung
"""

import argparse
import re
import sys
import time
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# 공통 모듈 경로
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"))

from neo4j import GraphDatabase

# ── 같은 디렉토리의 generate_meeting_report.py에서 재사용 ──
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.embedding_registry import embed_query_local  # noqa: E402
from generate_meeting_report import (
    get_driver,
    NEO4J_URI,
    NEO4J_AUTH,
    _llm_call,
    _HARDCODED_ACRONYMS,
    _collect_used_acronyms,
    _check_acronym_hallucination,
    _check_formality_mixing,
    _check_formula_artifacts,
    _fix_llm_heading_level,
    latex_to_readable,
    classify_agenda_item,
    DOMAIN_MAP,
)
import axis  # noqa: E402  (generate_meeting_report 가 sys.path 에 올려 둔 scripts/common/common)

# ── 프로젝트 설정 ─────────────────────────────────────────
PROJECT_ROOT = axis.PROJECT_ROOT
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "logs" / "capability" / "answer" / "reports"


# ═══════════════════════════════════════════════════════════════
#  VectorDB 클라이언트 (generate_trend_report.py 패턴 재사용)
# ═══════════════════════════════════════════════════════════════

class VectorDBClient:
    """Qdrant 검색 클라이언트. 연결·임베딩·조회 실패를 호출자에게 전달한다."""

    COLLECTIONS = {
        "ran1_tdoc_chunks":  {"text_key": "content", "phase": 6},
        "ran1_ts_sections":  {"text_key": "text", "phase": 7},
        "ran1_cr_chunks":    {"text_key": "text", "phase": 8},
        "ran1_tr_sections":  {"text_key": "text", "phase": 9},
    }

    def __init__(self):
        self.client = None
        self.available = False
        self._init()

    def _init(self):
        try:
            from qdrant_client import QdrantClient
            self.client = QdrantClient(host="localhost", port=6333, timeout=5)
            self.client.get_collections()
            self.available = True
        except BaseException:
            self.close()
            raise

    def close(self):
        """이 인스턴스가 연 검색 연결을 해제합니다."""
        client, self.client = self.client, None
        self.available = False
        if client is not None:
            client.close()

    def _embed(self, collection: str, text: str) -> list:
        """컬렉션에 설정된 로컬 인코더로 질의를 임베딩해 벡터를 반환한다.

        입력 길이 처리는 공통 인코더의 토크나이저에 맡긴다.
        """
        return embed_query_local(collection, text)

    def search(self, collection: str, query: str,
               limit: int = 5, score_threshold: float = 0.3,
               filters: dict | None = None,
               qdrant_filter=None) -> list[dict]:
        """복합 필터 또는 필드별 일치 조건으로 원문·점수·메타데이터를 검색한다."""
        if not self.available:
            raise RuntimeError("VectorDB 연결이 닫혀 있습니다.")
        if collection not in self.COLLECTIONS:
            raise ValueError("등록되지 않은 VectorDB 컬렉션입니다.")
        from qdrant_client.models import Filter, FieldCondition, MatchValue
        query_vector = self._embed(collection, query)
        # qdrant_filter가 직접 주어지면 우선 사용
        if qdrant_filter is None and filters:
            conditions = [
                FieldCondition(key=k, match=MatchValue(value=v))
                for k, v in filters.items()
            ]
            qdrant_filter = Filter(must=conditions)

        results = self.client.query_points(
            collection_name=collection,
            query=query_vector,
            limit=limit,
            query_filter=qdrant_filter,
            score_threshold=score_threshold,
        )
        text_key = self.COLLECTIONS[collection]["text_key"]
        return [{
            "text": r.payload.get(text_key, "")[:800],
            "score": r.score,
            "metadata": {k: v for k, v in r.payload.items()
                         if k not in (text_key, "embedding")},
        } for r in results.points]


# ═══════════════════════════════════════════════════════════════
#  1. Neo4j 데이터 추출
# ═══════════════════════════════════════════════════════════════

def fetch_meeting_info(tx, mn):
    """대상 미팅 기본 정보."""
    r = tx.run("""
        MATCH (m:Meeting {meetingNumber: $mn})
        RETURN m.meetingNumber AS meetingNumber,
               m.workingGroup AS workingGroup,
               m.meetingNumberInt AS meetingNumberInt
    """, mn=mn)
    rec = r.single()
    return dict(rec) if rec else {}


def fetch_tdocs_for_meeting(tx, mn):
    """대상 미팅의 전체 TDoc 목록 (회사, Agenda Item, 상태 포함)."""
    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $mn})
        OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
        OPTIONAL MATCH (t)-[:BELONGS_TO]->(ai:AgendaItem)
        RETURN t.tdocNumber AS tdocNumber,
               t.title AS title,
               t.status AS status,
               coalesce(c.companyName, 'N/A') AS company,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               coalesce(ai.agendaDescription, '') AS agendaDescription
        // ★ 최신 우선 원칙: 명시적 요청 없으면 항상 DESC
        ORDER BY t.tdocNumber DESC
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_prior_agreements(tx, mn_int):
    """대상 회의 이전, meetingNumberInt 차이 5 이내의 Agreement.
    v1.2: agendaDescription 추가 (cross-meeting 도메인 매칭용)."""
    r = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE m.meetingNumberInt < $mn_int
          AND m.meetingNumberInt >= $mn_int - 5
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN a.resolutionId AS resolutionId,
               COALESCE(a.contentWithEquations, a.content) AS content,
               a.content AS searchContent,
               a.hasFFS AS hasFFS,
               a.hasTBD AS hasTBD,
               m.meetingNumber AS meetingNumber,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               coalesce(ai.agendaDescription, '') AS agendaDescription
        ORDER BY m.meetingNumberInt DESC, a.sequence
    """, mn_int=mn_int)
    return [dict(rec) for rec in r]


def fetch_company_breakdown(tx, mn):
    """회사별 제출 Tdoc 수와 그 회사 Tdoc을 참조한 서로 다른 Agreement 수."""
    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $mn}),
              (t)-[:SUBMITTED_BY]->(c:Company)
        WITH c.companyName AS company, count(DISTINCT t) AS submitted
        OPTIONAL MATCH (a:Agreement)-[:MADE_AT]->(m2:Meeting {meetingNumber: $mn}),
                       (a)-[:REFERENCES]->(t2:Tdoc)-[:SUBMITTED_BY]->(c2:Company {companyName: company})
        RETURN company, submitted,
               count(DISTINCT a) AS agrReferenced
        ORDER BY submitted DESC LIMIT 20
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_agenda_resolution_counts(tx, mn):
    """Agenda Item별 Resolution 건수 요약."""
    r = tx.run("""
        MATCH (res:Resolution)-[:MADE_AT]->(m:Meeting {meetingNumber: $mn}),
              (res)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        WITH ai.agendaNumber AS agendaNumber, ai.agendaDescription AS description,
             count(CASE WHEN 'Agreement' IN labels(res) THEN 1 END) AS agrCount,
             count(CASE WHEN 'Conclusion' IN labels(res) THEN 1 END) AS conCount,
             count(CASE WHEN 'WorkingAssumption' IN labels(res) THEN 1 END) AS waCount
        RETURN agendaNumber, description, agrCount, conCount, waCount
        ORDER BY agendaNumber
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_section_cr_history(tx, mn_int):
    """최근 미팅들에서 CR이 영향을 준 TS Section 이력.
    경로: CR -[:MODIFIES_SECTION]-> Section -[:BELONGS_TO_SPEC]-> Spec
          CRPack -[:HAS_CR]-> CR, Tdoc -[:BELONGS_TO_CR_PACK]-> CRPack
    v1.3: LIMIT 200→500 — 38.212/214/215 등 후순위 Spec 누락 방지.
    """
    r = tx.run("""
        MATCH (cr:CR)-[:MODIFIES_SECTION]->(s:Section)-[:BELONGS_TO_SPEC]->(spec:Spec)
        MATCH (cp:CRPack)-[:HAS_CR]->(cr)
        MATCH (t:Tdoc)-[:BELONGS_TO_CR_PACK]->(cp)
        MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
        WHERE m.meetingNumberInt >= $mn_int - 5
          AND m.meetingNumberInt < $mn_int
        RETURN DISTINCT spec.specNumber AS specNumber,
               s.sectionNumber AS sectionNumber,
               s.sectionTitle AS sectionTitle,
               cr.crNumber AS crNumber,
               t.tdocNumber AS tdocNumber,
               m.meetingNumber AS meetingNumber
        ORDER BY spec.specNumber, s.sectionNumber
        LIMIT 500
    """, mn_int=mn_int)
    return [dict(rec) for rec in r]


def fetch_open_ffs_items(tx, mn_int):
    """이전 회의의 FFS 플래그가 있는 Agreement, 최신 순 최대 100건.
    기존 함수명은 호환을 위해 유지하며, 후속 해소 여부는 이 조회로 판정하지 않는다.
    v1.2: agendaDescription 추가 (cross-meeting 도메인 매칭용)."""
    r = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE a.hasFFS = true
          AND m.meetingNumberInt < $mn_int
          AND m.meetingNumberInt >= $mn_int - 5
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN a.resolutionId AS resolutionId,
               a.content AS content,
               m.meetingNumber AS meetingNumber,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               coalesce(ai.agendaDescription, '') AS agendaDescription
        ORDER BY m.meetingNumberInt DESC
        LIMIT 100
    """, mn_int=mn_int)
    return [dict(rec) for rec in r]


def fetch_agenda_desc_lookup(tx, mn_int):
    """v1.2: (meetingNumber, agendaNumber) → agendaDescription 매핑 생성.
    TDoc의 AgendaItem에만 description이 있고 Agreement AgendaItem에는 없으므로,
    TDoc 경로를 통해 description을 수집."""
    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting)
        WHERE m.meetingNumberInt < $mn_int
          AND m.meetingNumberInt >= $mn_int - 5
        MATCH (t)-[:BELONGS_TO]->(ai:AgendaItem)
        WHERE ai.agendaDescription IS NOT NULL
        RETURN DISTINCT m.meetingNumber AS meetingNumber,
               ai.agendaNumber AS agendaNumber,
               ai.agendaDescription AS agendaDescription
    """, mn_int=mn_int)
    return {(rec["meetingNumber"], rec["agendaNumber"]): rec["agendaDescription"]
            for rec in r}


def fetch_tdoc_references(tx, mn):
    """대상 미팅의 Agreement가 참조하는 TDoc 목록."""
    r = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {meetingNumber: $mn}),
              (a)-[:REFERENCES]->(t:Tdoc)
        OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN a.resolutionId AS agrId,
               t.tdocNumber AS tdocNumber,
               t.title AS tdocTitle,
               coalesce(c.companyName, 'N/A') AS company,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber
        ORDER BY agendaNumber
    """, mn=mn)
    return [dict(rec) for rec in r]


def extract_all_neo4j(mn: str) -> dict:
    """회의 정보와 관련 원문 후보를 각 조회의 기간·건수 한도 안에서 수집한다."""
    driver = get_driver()
    data = {}
    with closing(driver), driver.session() as session:
        data["info"] = session.execute_read(fetch_meeting_info, mn)
        if not data["info"]:
            print(f"[ERROR] 미팅 '{mn}'을 찾을 수 없습니다.")
            return {}
        mn_int = data["info"]["meetingNumberInt"]
        data["tdocs"] = session.execute_read(fetch_tdocs_for_meeting, mn)
        data["priorAgreements"] = session.execute_read(fetch_prior_agreements, mn_int)
        data["companyBreakdown"] = session.execute_read(fetch_company_breakdown, mn)
        data["agendaResolutions"] = session.execute_read(fetch_agenda_resolution_counts, mn)
        data["sectionCrHistory"] = session.execute_read(fetch_section_cr_history, mn_int)
        data["openFFS"] = session.execute_read(fetch_open_ffs_items, mn_int)
        data["tdocReferences"] = session.execute_read(fetch_tdoc_references, mn)

        # Agreement/FFS에 agendaDescription enrichment
        # (Agreement AgendaItem에는 desc 없음, TDoc AgendaItem에서 수집)
        desc_lookup = session.execute_read(fetch_agenda_desc_lookup, mn_int)
        for a in data["priorAgreements"]:
            key = (a["meetingNumber"], a["agendaNumber"])
            if not a.get("agendaDescription"):
                a["agendaDescription"] = desc_lookup.get(key, "")
        for f in data["openFFS"]:
            key = (f["meetingNumber"], f["agendaNumber"])
            if not f.get("agendaDescription"):
                f["agendaDescription"] = desc_lookup.get(key, "")

    # Hot Section 분석
    target_mn_int = data["info"]["meetingNumberInt"]
    data["hotSections"] = _analyze_hot_sections(data["sectionCrHistory"], target_mn_int)

    return data


# ═══════════════════════════════════════════════════════════════
#  2. VectorDB 시맨틱 검색
# ═══════════════════════════════════════════════════════════════

# 도메인별 VDB 검색 키워드 (TDoc 제목 나열 대신 도메인 특화 키워드)
_DOMAIN_TO_VDB_KEYWORDS = {
    "AI/ML 기반 CSI 압축":         "AI ML machine learning CSI feedback neural network inference compression",
    "SRS/CSI 개선":               "SRS CSI reporting capacity coverage enhancement measurement",
    "Ambient IoT (R2D/D2R)":      "ambient IoT backscatter energy harvesting R2D D2R tag reader",
    "NR ISAC":                    "integrated sensing communication ISAC waveform radar target detection",
    "NTN 비지상 네트워크":          "NTN non-terrestrial network satellite HAPS LEO timing advance",
    "6G 무선 인터페이스":           "6G study item next generation NR evolution waveform channel model",
    "MIMO/빔관리":                 "MIMO beam management SRS CSI reporting precoding codebook layer multi-TRP",
    "Rel-19 Maintenance 및 기타":  "RAN1 physical layer NR procedure maintenance correction",
}


def _filter_vdb_noise(results: list[dict]) -> list[dict]:
    """VDB 검색 결과에서 Abbreviations/Definitions/Change History 등 노이즈 제거.
    참조: generate_feature_decision_report.py의 abbreviation 필터 패턴."""
    filtered = []
    for r in results:
        meta = r.get("metadata", {})
        sec_num = str(meta.get("sectionNumber", ""))
        sec_title = str(meta.get("sectionTitle", ""))
        text = r.get("text", "")

        # CR chunk 헤더 건너뛰기: "[CR CR0074 | 38.215]\n본문..." → 본문만 추출
        body_text = re.sub(r'^\[CR [^\]]+\]\n?', '', text.strip())

        # Section numbers alone do not establish an abbreviations/definitions section.
        # 2. 제목에 abbreviation/acronym/definitions 포함
        if re.search(r'(?i)abbreviation|acronym|definition', sec_title):
            continue
        # 3. "For the purposes of the present document" 시작 텍스트
        if body_text.startswith("For the purposes of the present document"):
            continue
        # 3b. 본문이 abbreviation/definition/symbols 섹션으로 시작 (예: "3.3Abbreviations")
        if re.match(r'^[0-9]+\.[0-9]+\s*(?:Abbreviation|Definition|Symbol)', body_text):
            continue
        # 4. Change history 섹션
        if re.search(r'(?i)change\s*history', sec_title):
            continue
        if "Change history" in body_text[:100] and re.search(r'Date\s*\|\s*Meeting', body_text[:300]):
            continue

        filtered.append(r)
    return filtered


def _dedup_cross_domain(vdb_results: dict) -> dict:
    """같은 (spec 또는 TR 번호, 절 또는 CR 번호)가 3개 이상 도메인에 있으면 제거.
    v1.2: 범용 결과(Scope 등)가 모든 도메인에 반복되는 문제 해소."""
    for collection_key in ("ran1_ts_sections", "ran1_cr_chunks", "ran1_tr_sections"):
        domain_results = vdb_results.get(collection_key, {})
        if len(domain_results) < 3:
            continue

        # 각 결과의 식별 키 → 출현 도메인 수 집계
        id_key = "sectionNumber" if collection_key != "ran1_cr_chunks" else "crNumber"
        id_counts = defaultdict(int)
        for domain, results in domain_results.items():
            seen_in_domain = set()
            for r in results:
                meta = r.get("metadata", {})
                item_id = (meta.get("specNumber") or meta.get("trNumber"), meta.get(id_key))
                if not item_id[0] or not item_id[1]:
                    continue
                if item_id and item_id not in seen_in_domain:
                    id_counts[item_id] += 1
                    seen_in_domain.add(item_id)

        # 3+ 도메인에 등장하는 항목 제거
        generic_ids = {k for k, v in id_counts.items() if v >= 3}
        if generic_ids:
            for domain in domain_results:
                domain_results[domain] = [
                    r for r in domain_results[domain]
                    if (r.get("metadata", {}).get("specNumber") or r.get("metadata", {}).get("trNumber"),
                        r.get("metadata", {}).get(id_key)) not in generic_ids
                ]
            # 빈 도메인 제거
            vdb_results[collection_key] = {
                d: rs for d, rs in domain_results.items() if rs
            }

    return vdb_results


def _get_vdb_query(domain: str, tdocs: list[dict]) -> str:
    """도메인에 맞는 VDB 검색 쿼리 생성.
    알려진 도메인 → 특화 키워드, 미지 도메인(sub-agenda) → agendaDescription 활용."""
    # 알려진 도메인 키워드
    if domain in _DOMAIN_TO_VDB_KEYWORDS:
        return _DOMAIN_TO_VDB_KEYWORDS[domain]

    # 미지 도메인 (sub-agenda 분할 결과): agendaDescription 우선
    descriptions = {}
    for t in tdocs[:10]:
        desc = t.get("agendaDescription", "").strip()
        if desc:
            descriptions.setdefault(desc, None)
    if descriptions:
        return " ".join(descriptions)[:2000]

    # 폴백: TDoc 제목 상위 5개
    titles = [t["title"] for t in tdocs[:5] if t.get("title")]
    return " ".join(titles)[:2000] if titles else domain


def run_vdb_searches(vdb: VectorDBClient, data: dict) -> dict:
    """도메인별 VectorDB 시맨틱 검색 수행.
    v1.2: 스코어 임계값 상향, level>=2 필터, cross-domain 중복 제거."""
    vdb_results = {"ran1_ts_sections": {}, "ran1_cr_chunks": {}, "ran1_tr_sections": {}, "tdoc_content": {}}

    if not vdb.available:
        raise RuntimeError("VectorDB 연결이 닫혀 있습니다.")

    from qdrant_client.models import Filter, FieldCondition, Range

    # ts_sections level>=2 필터 (Scope/General 등 level-1 제외)
    ts_level_filter = Filter(must=[
        FieldCondition(key="level", range=Range(gte=2))
    ])

    # TDoc을 도메인별로 그룹핑
    domain_tdocs = defaultdict(list)
    for t in data["tdocs"]:
        domain = classify_agenda_item(t["agendaNumber"])
        domain_tdocs[domain].append(t)

    print(f"  VDB 검색 시작: {len(domain_tdocs)} 도메인...")

    for domain, tdocs in domain_tdocs.items():
        query = _get_vdb_query(domain, tdocs)
        if not query:
            continue

        # S1: TS Section 검색 (threshold 0.25→0.35, level>=2)
        ts_results = _filter_vdb_noise(
            vdb.search("ran1_ts_sections", query, limit=12,
                       score_threshold=0.35,
                       qdrant_filter=ts_level_filter))
        if ts_results:
            vdb_results["ran1_ts_sections"][domain] = ts_results[:8]

        # S2: CR 변경 내용 검색 (threshold 0.3→0.40)
        cr_results = _filter_vdb_noise(
            vdb.search("ran1_cr_chunks", query, limit=8, score_threshold=0.40))
        if cr_results:
            vdb_results["ran1_cr_chunks"][domain] = cr_results[:5]

        # S3: TR 연구 내용 검색 (threshold 0.25→0.35)
        tr_results = _filter_vdb_noise(
            vdb.search("ran1_tr_sections", query, limit=8, score_threshold=0.35))
        if tr_results:
            vdb_results["ran1_tr_sections"][domain] = tr_results[:5]

    # cross-domain 중복 제거
    vdb_results = _dedup_cross_domain(vdb_results)

    def _hits(key: str) -> int:
        return sum(len(v) for v in vdb_results[key].values())

    print(f"  VDB 검색 완료: TS {_hits('ran1_ts_sections')}건, "
          f"CR {_hits('ran1_cr_chunks')}건, TR {_hits('ran1_tr_sections')}건")
    return vdb_results


# ═══════════════════════════════════════════════════════════════
#  3. 충돌 감지 로직
# ═══════════════════════════════════════════════════════════════

CATCH_ALL_DOMAIN = "Rel-19 Maintenance 및 기타"


def _get_agenda_prefix(agenda: str) -> str:
    """Agenda number에서 처음 2레벨 prefix 추출.
    예: "8.7.1" → "8.7", "10.4" → "10.4", "N/A" → "N/A" """
    parts = agenda.split(".")
    return ".".join(parts[:2]) if len(parts) >= 2 else agenda


# Agreement/TDoc content 키워드 → 알려진 도메인 매핑
# 순서 중요: 더 구체적인 도메인을 먼저 체크 (Ambient IoT → ISAC → NTN → MIMO → ...)
_CONTENT_DOMAIN_KEYWORDS = [
    ("Ambient IoT (R2D/D2R)",  ["ambient iot", "a-iot", "r2d", "d2r", "backscatter",
                                 "tr 38.769", "tr 38.848", "energy harvesting"]),
    ("NR ISAC",                ["isac", "integrated sensing", "sensing and communication"]),
    ("NTN 비지상 네트워크",     ["ntn", "non-terrestrial", "satellite", "iot-ntn",
                                 "nr ntn", "haps"]),
    ("AI/ML 기반 CSI 압축",    ["ai/ml", "csi compression", "neural network",
                                 "machine learning", "data collection enhancement"]),
    ("6G 무선 인터페이스",      ["6g ", "6gr"]),
    ("MIMO/빔관리",            ["mimo", "beam management", "multi-trp", "mtrp",
                                 "codebook", "precoding"]),
    ("SRS/CSI 개선",           ["srs enhancement", "csi enhancement", "csi improvement",
                                 "csi-rs port", "srs capacity"]),
]


def _classify_by_content(text: str) -> str | None:
    """텍스트 키워드 매칭으로 알려진 도메인 반환. 매칭 없으면 None."""
    text_lower = text.lower()
    for domain, keywords in _CONTENT_DOMAIN_KEYWORDS:
        for kw in keywords:
            if kw in text_lower:
                return domain
    return None


def _agenda_in_domain(agenda_num: str, domain_name: str) -> bool:
    """v1.7: agenda_num이 named domain의 DOMAIN_MAP prefix에 속하는지 확인.
    catch-all agenda에서 키워드 매칭 결과를 역검증하는 데 사용."""
    config = DOMAIN_MAP.get(domain_name)
    if not config:
        return False
    for prefix in config["prefixes"] + config.get("related_maintenance", []):
        if agenda_num.startswith(prefix):
            return True
    return False


def _get_top_companies(tdocs: list, n: int = 3) -> list[str]:
    """v1.7: TDoc 목록에서 상위 n개 회사명 추출."""
    from collections import Counter
    companies = Counter(
        t.get("company", "Unknown") for t in tdocs if t.get("company"))
    return [name for name, _ in companies.most_common(n)]


def _classify_agreement_domain(agr: dict) -> str:
    """Agreement를 content 키워드 매칭으로 도메인 분류.

    v1.2: 3단계 분류:
    1) Agreement content 키워드 → 알려진 도메인
    2) agendaDescription 키워드 → 알려진 도메인 또는 'AI: {desc}' 그룹
    3) fallback: classify_agenda_item (agenda prefix 기반)

    v1.6: 키워드 매칭 후 agenda 번호 교차검증 — false positive 방지.
    v1.7: catch-all agenda에서도 domain prefix 역검증 추가.
    agenda가 키워드 도메인의 prefix에 속하지 않으면 키워드 불신뢰."""
    agenda_num = agr.get("agendaNumber", "")

    # 1) content 키워드를 먼저 검사하고 agenda 번호와 교차 확인한다.
    content = (agr.get("searchContent") or agr.get("content") or "")[:2000]
    if content:
        domain = _classify_by_content(content)
        if domain:
            if agenda_num:
                agenda_domain = classify_agenda_item(agenda_num)
                # agenda가 다른 named domain → agenda 신뢰
                if agenda_domain != CATCH_ALL_DOMAIN and agenda_domain != domain:
                    return agenda_domain
                # catch-all agenda → 키워드 도메인 prefix 역검증
                if agenda_domain == CATCH_ALL_DOMAIN and not _agenda_in_domain(agenda_num, domain):
                    pass  # 키워드 도메인의 prefix에 안 속함 → 다음 단계로
                else:
                    return domain
            else:
                return domain

    # 2) agendaDescription 키워드 매칭
    desc = agr.get("agendaDescription", "").strip()
    if desc:
        domain = _classify_by_content(desc)
        if domain:
            if agenda_num:
                agenda_domain = classify_agenda_item(agenda_num)
                if agenda_domain != CATCH_ALL_DOMAIN and agenda_domain != domain:
                    return agenda_domain
                # 동일 역검증
                if agenda_domain == CATCH_ALL_DOMAIN and not _agenda_in_domain(agenda_num, domain):
                    pass  # 키워드 불신뢰 → AI: desc로 fallthrough
                else:
                    return domain
            else:
                return domain
        return f"AI: {desc[:60].strip()}"

    # 3) fallback: classify_agenda_item (기존 방식)
    return classify_agenda_item(agenda_num or "N/A")


def _parse_meeting_int(mn_str: str) -> int:
    """'RAN1#122b' → 122, 'RAN1#100' → 100. 매칭 실패 시 0."""
    m = re.search(r'#(\d+)', str(mn_str))
    return int(m.group(1)) if m else 0


def _compute_risk_score(agr_count: int, ffs_count: int, recent_agr_count: int,
                        tdoc_count: int, has_focus_company: bool,
                        vdb_evidence_count: int) -> tuple[str, float]:
    """v1.4: 다차원 리스크 스코어.
    Returns: (level_str, score_float 0.0~1.0)
    축 (가중치):
      W1=0.30 agr_count      — 기존 합의 건수 (정규화: min(count, 30) / 30)
      W2=0.25 recent_ratio   — 회의 정수 번호 차이 2 이내 합의 비율
      W3=0.15 ffs_count      — 과거 FFS 기록 (정규화: min(count, 5) / 5)
      W4=0.15 tdoc_count     — 이번 미팅 TDoc 활동 (정규화: min(count, 20) / 20)
      W5=0.15 vdb_evidence   — VDB 증거 수 (정규화: min(count, 10) / 10)
    보너스: has_focus_company → +0.03 (선택한 회사의 관련 도메인 강조)
    임계값: HIGH ≥ 0.65, MEDIUM ≥ 0.30, LOW < 0.30
    """
    s1 = min(agr_count, 30) / 30
    s2 = recent_agr_count / max(agr_count, 1)
    s3 = min(ffs_count, 5) / 5
    s4 = min(tdoc_count, 20) / 20
    s5 = min(vdb_evidence_count, 10) / 10

    score = 0.30 * s1 + 0.25 * s2 + 0.15 * s3 + 0.15 * s4 + 0.15 * s5
    if has_focus_company:
        score += 0.03
    score = min(score, 1.0)

    if score >= 0.65:
        level = "HIGH"
    elif score >= 0.30:
        level = "MEDIUM"
    else:
        level = "LOW"
    return level, round(score, 3)


def _bucket_agreements_by_recency(agreements: list, target_mn_int: int) -> dict:
    """v1.4: Agreement를 시간 거리별로 분류.
    Returns: {"recent": [...], "mid": [...], "old": [...]}
    - recent: 대상 회의 정수 번호 차이 2 이내
    - mid: 대상 회의 정수 번호 차이 3~4
    - old: 나머지
    """
    buckets = {"recent": [], "mid": [], "old": []}
    for a in agreements:
        mn_int = _parse_meeting_int(a.get("meetingNumber", ""))
        distance = target_mn_int - mn_int
        if distance <= 2:
            buckets["recent"].append(a)
        elif distance <= 4:
            buckets["mid"].append(a)
        else:
            buckets["old"].append(a)
    return buckets


def _classify_tdoc_priority(tdoc: dict) -> str:
    """포커스 회사 TDoc 우선순위 분류.
    P0: status를 소문자로 바꾼 값이 agreed 또는 endorsed
    P1: title에 'moderator'/'chairman'/'summary' 또는 status=reserved
    P2: 소문자 title에 'cr ', 'ls ', 'reply', 'revision', 'response' 중 하나 포함
    P3: 기타
    """
    status = (tdoc.get("status") or "").lower()
    title = (tdoc.get("title") or "").lower()

    if status in ("agreed", "endorsed"):
        return "P0"
    if "moderator" in title or "chairman" in title or "summary" in title or status == "reserved":
        return "P1"
    for kw in ("cr ", "ls ", "reply", "revision", "response"):
        if kw in title:
            return "P2"
    return "P3"


def _analyze_hot_sections(cr_history: list, target_mn_int: int) -> list[dict]:
    """v1.4: 대상 회의와 번호 차이 3 이내인 과거 CR 2건+ Section을 'hot'으로 분류.
    Returns: [{"specNumber", "sectionNumber", "sectionTitle", "crCount",
               "meetings": [meetingNumber, ...]}]
    상위 10건, crCount DESC 정렬.
    """
    # 회의 번호 차이로 필터: 접미사 회의도 같은 정수 번호에 속한다.
    recent = [h for h in cr_history
              if _parse_meeting_int(h.get("meetingNumber", "")) >= target_mn_int - 3]

    # Section별 집계
    section_map = {}  # (specNumber, sectionNumber) → {"crNumbers": set, "meetings": set, ...}
    for h in recent:
        key = (h["specNumber"], h["sectionNumber"])
        if key not in section_map:
            section_map[key] = {
                "specNumber": h["specNumber"],
                "sectionNumber": h["sectionNumber"],
                "sectionTitle": h.get("sectionTitle", "N/A"),
                "crNumbers": set(),
                "tdocNumbers": set(),
                "meetings": set(),
            }
        cr_num = h.get("crNumber", "")
        if isinstance(cr_num, float):
            cr_num = int(cr_num)
        section_map[key]["crNumbers"].add(str(cr_num))
        tdoc_num = h.get("tdocNumber", "")
        if tdoc_num:
            section_map[key]["tdocNumbers"].add(tdoc_num)
        section_map[key]["meetings"].add(h["meetingNumber"])

    # CR 2건+ 필터 + 정렬
    hot = []
    for info in section_map.values():
        cr_count = len(info["crNumbers"])
        if cr_count >= 2:
            hot.append({
                "specNumber": info["specNumber"],
                "sectionNumber": info["sectionNumber"],
                "sectionTitle": info["sectionTitle"],
                "crCount": cr_count,
                "tdocNumbers": sorted(info["tdocNumbers"]),
                "meetings": sorted(info["meetings"]),
            })
    hot.sort(key=lambda x: -x["crCount"])
    return hot[:10]


def _is_focus_company(tdoc: dict, focus_company: str | None) -> bool:
    """Use the same configured company filter for scoring, prompts and rendering."""
    return bool(focus_company and focus_company.strip()
                and focus_company.strip().casefold() in str(tdoc.get("company") or "").casefold())


def detect_conflicts(data: dict, vdb_results: dict,
                     focus_company: str | None = "Samsung") -> list[dict]:
    """TDoc과 기존 Agreement 간 충돌 후보 감지.

    v1.3: catch-all 도메인 2단계 재분류 (content keyword → agendaDescription).
    - TDoc: classify_agenda_item() → catch-all이면 제목 키워드로 알려진 도메인 재분류
    - Agreement/FFS: _classify_agreement_domain() (agendaDescription 키워드 매칭)
    - Agreement 매칭: exact match 실패 시 agendaDescription 기반 fuzzy match
    """
    conflicts = []

    # 대상 회의 TDoc을 agenda 번호에 따라 도메인별로 분류한다.
    # named domain에서도 content 기반 재분류 (A-IoT TDoc이 MIMO에 혼입 방지)
    domain_tdocs = defaultdict(list)
    for t in data["tdocs"]:
        domain = classify_agenda_item(t["agendaNumber"])
        if domain != CATCH_ALL_DOMAIN:
            # named domain TDoc도 title 키워드 체크 → 다른 named domain이면 재분류
            title = t.get("title", "") or ""
            content_domain = _classify_by_content(title)
            if content_domain and content_domain != domain:
                domain_tdocs[content_domain].append(t)
                continue
        domain_tdocs[domain].append(t)

    # catch-all TDocs 2단계 재분류
    # 1단계: TDoc 제목 키워드로 알려진 도메인에 매칭 시도
    # 2단계: 실패 시 agendaDescription 기반 그룹핑
    if CATCH_ALL_DOMAIN in domain_tdocs:
        catch_all_tdocs = domain_tdocs.pop(CATCH_ALL_DOMAIN)
        for t in catch_all_tdocs:
            # 1단계: TDoc 제목 키워드 매칭 → 알려진 도메인으로 이동
            title = t.get("title", "") or ""
            reclassified = _classify_by_content(title)
            if reclassified:
                domain_tdocs[reclassified].append(t)
                continue
            # agendaDescription도 시도
            desc = t.get("agendaDescription", "").strip()
            if desc:
                reclassified = _classify_by_content(desc)
                if reclassified:
                    domain_tdocs[reclassified].append(t)
                    continue
            # 2단계: agendaDescription 기반 그룹핑 (fallback)
            if desc:
                sub_key = f"AI: {desc[:60].strip()}"
            else:
                sub_key = f"AI {_get_agenda_prefix(t['agendaNumber'])}"
            domain_tdocs[sub_key].append(t)

    # Agreement를 agendaDescription 기반으로 그룹핑 (핵심 변경)
    domain_agr = defaultdict(list)
    for a in data["priorAgreements"]:
        domain = _classify_agreement_domain(a)
        domain_agr[domain].append(a)

    # FFS도 agendaDescription 기반으로 그룹핑
    domain_ffs = defaultdict(list)
    for f in data["openFFS"]:
        domain = _classify_agreement_domain(f)
        domain_ffs[domain].append(f)

    # "AI:" 패턴 도메인의 Agreement fuzzy matching
    # 같은 도메인의 기록이 없으면 설명의 불용어를 제외한 공통 단어 4개 이상으로 매칭한다.
    # 불용어 확대 (8→20) + 임계값 상향 (3→4) — false positive 방지
    _FUZZY_STOPWORDS = {
        "on", "for", "the", "of", "and", "nr", "study", "ai:",
        "maintenance", "enhancements", "phase", "corrections",
        "editorial", "discussion", "summary", "issues",
        "remaining", "other", "further", "topics",
    }

    def _find_matching_records(domain_key: str, domain_records: dict) -> list:
        """Shared Agreement/FFS matching: exact domain, then four informative words."""
        exact = domain_records.get(domain_key, [])
        if exact:
            return exact
        if not domain_key.startswith("AI:"):
            return []
        desc_part = domain_key[3:].strip().lower()
        if len(desc_part) < 10:
            return []
        words = set(desc_part.split()) - _FUZZY_STOPWORDS
        matched = []
        for candidate_domain, records in domain_records.items():
            if candidate_domain.startswith("AI:"):
                candidate_words = set(candidate_domain[3:].strip().lower().split()) - _FUZZY_STOPWORDS
                if len(words & candidate_words) >= 4:
                    matched.extend(records)
        return matched

    # target_mn_int for recency bucketing & risk scoring
    target_mn_int = data["info"].get("meetingNumberInt", 0)

    for domain_key, tdocs in domain_tdocs.items():
        prior_agrs = _find_matching_records(domain_key, domain_agr)
        open_ffs = _find_matching_records(domain_key, domain_ffs)

        if not prior_agrs and not open_ffs:
            continue

        # 시간축 분류
        recency_buckets = _bucket_agreements_by_recency(prior_agrs, target_mn_int)
        recent_agr_count = len(recency_buckets["recent"])

        # VDB 증거 수
        vdb_ts = vdb_results.get("ran1_ts_sections", {}).get(domain_key, [])
        vdb_cr = vdb_results.get("ran1_cr_chunks", {}).get(domain_key, [])
        vdb_tr = vdb_results.get("ran1_tr_sections", {}).get(domain_key, [])
        vdb_evidence_count = len(vdb_ts) + len(vdb_cr) + len(vdb_tr)

        # 다차원 리스크 스코어
        focus_company_tdocs = [t for t in tdocs if _is_focus_company(t, focus_company)]
        risk_level, risk_score = _compute_risk_score(
            len(prior_agrs), len(open_ffs), recent_agr_count,
            len(tdocs), bool(focus_company_tdocs), vdb_evidence_count)

        conflict = {
            "domain": domain_key,
            "tdoc_count": len(tdocs),
            "tdocs": tdocs[:20],
            "focus_company_tdocs": focus_company_tdocs,
            "prior_agreement_count": len(prior_agrs),
            "prior_agreements": prior_agrs[:15],
            "open_ffs_count": len(open_ffs),
            "open_ffs": open_ffs[:10],
            "vdb_ts": vdb_ts,
            "vdb_cr": vdb_cr,
            "vdb_tr": vdb_tr,
            "risk_level": risk_level,
            "risk_score": risk_score,                  # v1.4
            "recency_buckets": recency_buckets,        # v1.4
            "recent_agr_count": recent_agr_count,      # v1.4
        }
        conflicts.append(conflict)

    # risk_score DESC 정렬 (동점 시 prior_agreement_count DESC)
    conflicts.sort(key=lambda c: (-c["risk_score"], -c["prior_agreement_count"]))
    return conflicts


# ── LLM 후처리 유틸리티 ──

_META_PATTERNS = [
    r'.*인풋\s*드립니다.*\n?',
    r'.*인풋을\s*드리겠습니다.*\n?',
    r'.*분석\s*결과를\s*제시합니다.*\n?',
    r'.*사전\s*검토\s*보고서를\s*작성합니다.*\n?',
    r'.*다음은.*보고서입니다.*\n?',
    r'.*아래.*보고서입니다.*\n?',
    # broader 패턴 (기존 narrow 패턴 2개 대체)
    r'^[^\n]*미팅\s+AI\s+\d+[^\n]*보고서입니다\.\s*\n?',
    r'^[^\n]*보고서입니다\.\s*\n?',
]

def _remove_meta_statements(text: str) -> str:
    """LLM 출력에서 자기 소개/메타 서술 문장 제거."""
    for pat in _META_PATTERNS:
        text = re.sub(pat, '', text)
    return text.strip()


# ── v1.7 후처리: [A] 등급 자동 교정 ──────────────────────────

# [A/...] 패턴 탐지 regex — 줄 단위로 적용
_GRADE_A_RE = re.compile(r'\[A/([A-Za-z\-]+)\]')
# [B] 전용 충돌유형 — [A]와 결합되면 [B]로 교정
_B_ONLY_TYPES = {"Scope-expansion", "Terminology-ambiguity", "Implicit-override"}
# 불확실 표현 — 현재 줄부터 다음 번호 항목·#### 소제목 전까지의 블록에서 검사한다.
_UNCERTAIN_PHRASES = re.compile(
    r'가능성|잠재적|간접적|미칠\s*수\s*있|변경될\s*수\s*있|이어질\s*수\s*있|'
    r'야기할\s*수\s*있|유발할\s*수\s*있|영향을\s*미칠|않으나|않지만|아니지만|'
    r'불분명|모호|불확실|확인이\s*필요|만약|할\s*수\s*있'
)
# AGR ID 패턴
_AGR_ID_RE = re.compile(r'AGR-\d+-[\d\w\.\-]+')


def _fix_conflict_grade(text: str) -> str:
    """v1.7 후처리: LLM 출력에서 [A] 등급 가드레일 위반을 자동 교정.

    규칙:
    1) [A/Scope-expansion|Terminology-ambiguity|Implicit-override] → [B/...]
    2) [A/...] + 불확실 표현 (같은 번호 항목 내) → [B/...]
    3) [A/...] + AGR ID 없음 (같은 번호 항목 내) → [B/...]
    """
    if '[A/' not in text:
        return text

    lines = text.split('\n')
    result = []
    # 번호 항목(1. 2. 3. ...) 단위로 그룹핑하여 컨텍스트 검사
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _GRADE_A_RE.search(line)
        if not m:
            result.append(line)
            i += 1
            continue

        # [A/...] 발견 — 해당 번호 항목의 전체 텍스트를 수집
        conflict_type = m.group(1)
        # 현재 줄부터 다음 번호 항목(^\d+\.) 또는 #### 소제목까지를 하나의 블록으로
        block_lines = [line]
        j = i + 1
        while j < len(lines):
            next_line = lines[j]
            # 새 번호 항목이나 새 소제목이면 블록 종료
            if re.match(r'^\d+\.\s+', next_line) or next_line.startswith('####'):
                break
            block_lines.append(next_line)
            j += 1
        block_text = '\n'.join(block_lines)

        should_downgrade = False
        reason = ""

        # 규칙 1: [B] 전용 충돌유형
        if conflict_type in _B_ONLY_TYPES:
            should_downgrade = True
            reason = f"충돌유형 {conflict_type}은 [B] 전용"

        # 규칙 2: 불확실 표현
        if not should_downgrade and _UNCERTAIN_PHRASES.search(block_text):
            should_downgrade = True
            reason = "불확실 표현 포함"

        # 규칙 3: AGR ID 없음
        if not should_downgrade and not _AGR_ID_RE.search(block_text):
            should_downgrade = True
            reason = "AGR ID 미인용"

        if should_downgrade:
            # [A/type] → [B/type] 교정 (첫 줄에서만)
            new_type = conflict_type if conflict_type in _B_ONLY_TYPES else conflict_type
            corrected_line = line.replace(f'[A/{conflict_type}]', f'[B/{new_type}]')
            block_lines[0] = corrected_line
            print(f"  [A]→[B] 자동 교정: [{conflict_type}] — 사유: {reason}")

        result.extend(block_lines)
        i = j

    return '\n'.join(result)


# ═══════════════════════════════════════════════════════════════
#  4. LLM 합성
# ═══════════════════════════════════════════════════════════════

def synthesize_conflict_analysis(mn: str, conflict: dict, use_llm: bool,
                                 focus_company: str = "Samsung") -> str:
    """단일 도메인의 충돌 분석을 LLM으로 합성.
    v1.4: A/B/C 증거 등급 + 시간축 Agreement 분류."""
    if not use_llm:
        return ""

    domain = conflict["domain"]

    # 새 TDoc 목록
    tdoc_lines = []
    for t in conflict["tdocs"][:15]:
        tdoc_lines.append(f"- {t['tdocNumber']}: {t.get('title', 'N/A')} "
                          f"[{t.get('company', 'N/A')}] ({t.get('status', 'N/A')})")

    # 기존 Agreement를 시간축별로 분류하여 제공
    buckets = conflict.get("recency_buckets", {"recent": [], "mid": [], "old": []})
    agr_section_lines = []
    for label, bucket_key in [("최근 (회의 정수 번호 차이 2 이내)", "recent"),
                               ("중기 (정수 번호 차이 3~4)", "mid"),
                               ("초기 (정수 번호 차이 5 이상)", "old")]:
        items = buckets[bucket_key]
        if items:
            agr_section_lines.append(f"**[{label}]** ({len(items)}건)")
            for a in items[:5]:
                content = (a.get("content") or "")[:400]
                ffs = " [FFS]" if a.get("hasFFS") else ""
                agr_section_lines.append(f"- [{a['resolutionId']}] ({a['meetingNumber']}) {content}{ffs}")
        else:
            agr_section_lines.append(f"**[{label}]** (해당 없음)")

    # VDB 증거
    vdb_lines = []
    for ts in conflict.get("vdb_ts", [])[:5]:
        meta = ts.get("metadata", {})
        vdb_lines.append(f"[VDB-TS:{meta.get('specNumber','?')}-{meta.get('sectionNumber','?')}] "
                         f"(score={ts['score']:.3f}) {ts['text'][:200]}")
    for cr in conflict.get("vdb_cr", [])[:3]:
        meta = cr.get("metadata", {})
        vdb_lines.append(f"[VDB-CR:{meta.get('crNumber','?')}] "
                         f"(score={cr['score']:.3f}) {cr['text'][:200]}")

    risk_score = conflict.get("risk_score", 0)

    prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가이며, {focus_company} 표준팀 대상 사전 검토 보고서를 작성합니다.

아래는 **{mn}** 미팅의 **{domain}** 도메인 (리스크 스코어: {risk_score:.2f}) 관련 데이터입니다.

### 이번 미팅 제출 TDoc 메타데이터 (총 {conflict['tdoc_count']}건 중 대표 {len(tdoc_lines)}건)
{chr(10).join(tdoc_lines)}
이 목록은 제목·회사·상태입니다. TDoc 본문에만 있는 파라미터 값이나 변경 제안을 제목으로
확정하지 마세요. 본문 확인이 필요한 충돌 후보는 [B] 또는 [C]로 표시하고 확인할 원문을 적으세요.

### 기존 Agreement — 시간축 분류 ({conflict['prior_agreement_count']}건)
{chr(10).join(agr_section_lines)}

### 과거 FFS 기록 ({conflict['open_ffs_count']}건)
{chr(10).join(f"- [{f['resolutionId']}] ({f['meetingNumber']}) {f.get('content','')[:300]}" for f in conflict['open_ffs'][:5]) if conflict['open_ffs'] else '(과거 FFS 기록 없음)'}

FFS 목록은 과거 기록의 플래그 조회입니다(전체 조회 상한 100건). 현재 해소 여부는 후속 결정으로 확인하세요.
리스크 스코어는 검토 우선순위 지표입니다. 충돌 확률이나 실제 피해 규모는 별도 근거로 설명하세요.

### VectorDB 관련 증거
{chr(10).join(vdb_lines) if vdb_lines else '(VDB 증거 없음)'}

---

위 내용을 바탕으로 **충돌 사전 검토 분석**을 한국어로 작성하세요.

### 충돌 증거 등급 기준 (반드시 각 포인트에 등급 + 충돌유형 표시):
- **[A] 직접 충돌** — TDoc이 기존 Agreement를 명시적으로 변경/폐기 제안하거나, 동일 파라미터에 다른 값 제시
  충돌유형 택1: `Spec-text-conflict` | `Procedure-conflict` | `Parameter-range-conflict`
  ⚠️ [A] 필수 조건 (하나라도 미충족 시 [B] 또는 [C] 사용):
     1) 구체적인 Agreement ID (AGR-XXX-...) 인용 필수
     2) 충돌유형은 위 3개만 허용 — Scope-expansion/Terminology-ambiguity/Implicit-override는 [B] 전용
     3) "가능성", "잠재적", "간접적" 등 불확실 표현이 있으면 [A] 불가 → [B] 사용
- **[B] 해석 리스크** — 같은 파라미터/절차를 다른 방식으로 정의하거나, 기존 합의 범위의 경계에 해당
  충돌유형 택1: `Scope-expansion` | `Terminology-ambiguity` | `Implicit-override`
- **[C] 주제 인접** — 같은 기술 영역이나 직접 충돌은 아님. 논의 확장/참고 수준

표기 예시: "[A/Spec-text-conflict] 기존 [AGR-XXX]의 §Y.Z 파라미터를 TDoc R1-XXXXXXX가 변경 제안"
표기 예시: "[B/Scope-expansion] TDoc R1-XXXXXXX가 기존 합의 범위를 확장 제안"

### 작성 구성 (반드시 아래 4개 #### 소제목을 정확히 사용):
#### 도메인 현황
(2-3문장) 이번 미팅에서 이 도메인의 TDoc 현황 요약.
시간축 참고: 최근 합의 {len(buckets['recent'])}건, 중기 {len(buckets['mid'])}건, 초기 {len(buckets['old'])}건.

#### 기존 합의 대비 주의 사항
새 TDoc이 기존 Agreement와 충돌하거나 재논의를 요구할 수 있는 포인트.
- 각 포인트를 번호(1, 2, 3, ...)로 나누고 소제목 부여
- **각 포인트 앞에 반드시 [A], [B], [C] 등급을 표시** (위 기준 참조)
- 각 포인트마다 **관련 TDoc 번호**와 **Agreement ID**를 반드시 괄호 안에 인용
- 제공된 VDB 증거를 사용한 포인트에는 **[VDB-TS:...] 또는 [VDB-CR:...]** 태그로 해당 근거를 인용
- 최근 합의(정수 번호 차이 2 이내)와 충돌하는 포인트를 우선 배치
- 핵심: "어떤 기존 합의가 왜 재논의될 수 있는지" 구체적으로 설명

#### 과거 FFS 기록 연계
FFS 기록에 관련된 이번 회의 입력을 설명하고, 후속 해소 여부를 확인할 원문을 제시합니다.

#### 대응 권고
{focus_company} 표준팀의 **구체적인** 대응 사항:
- "면밀히 검토", "기술 리더십 확보" 같은 범용 문구 금지
- 반드시 "R1-XXXXXXX 문서에서 ...를 주시하고, [AGR-XXX-...] 합의 수정 시 ...를 주장할 것" 형태로 구체적 Action 명시
- [A] 등급 포인트에 대해서는 반드시 구체적 대응 방향 제시
- {focus_company} 제출 TDoc과 경쟁사 TDoc 간 직접적 충돌 포인트가 있으면 명시

### 작성 규칙:
- 3GPP 기술 약어는 영어 유지
- 약어의 풀네임을 모르면 절대 추측하지 마세요
- 모든 문장을 -습니다/-입니다 경어체로 통일
- "다음은 ... 보고서입니다", "인풋 드립니다" 등 자기 소개/메타 서술 금지 — 바로 본론으로
- #### 소제목만 사용. ## 또는 ### 레벨 헤딩 사용 금지
- 충분히 작성하되 문장이 중간에 끊기지 않도록 완결된 형태로 마무리"""

    # FFS 많은 도메인은 max_tokens 증가 (잘림 방지)
    tokens = 5000 if conflict.get("open_ffs_count", 0) > 3 else 4500
    return _llm_call(prompt, max_tokens=tokens)


def synthesize_executive_summary(mn: str, data: dict, conflicts: list, use_llm: bool,
                                  focus_company: str = "Samsung") -> str:
    """전체 Executive Summary LLM 합성.
    v1.4: 리스크 스코어 + 시간축 정보 포함."""
    if not use_llm:
        return ""

    total_tdocs = len(data["tdocs"])
    top_companies = defaultdict(int)
    for t in data["tdocs"]:
        top_companies[t["company"]] += 1
    top5 = sorted(top_companies.items(), key=lambda x: -x[1])[:5]

    # 리스크 스코어 포함
    conflict_summary = []
    for c in conflicts[:7]:
        buckets = c.get("recency_buckets", {"recent": [], "mid": [], "old": []})
        conflict_summary.append(
            f"- {c['domain']}: TDoc {c['tdoc_count']}건 vs "
            f"Agreement {c['prior_agreement_count']}건 "
            f"(최근 {len(buckets['recent'])}건/중기 {len(buckets['mid'])}건/초기 {len(buckets['old'])}건) "
            f"— 스코어 {c.get('risk_score', 0):.2f} ({c['risk_level']}), "
            f"{focus_company} TDoc {len(c.get('focus_company_tdocs', []))}건")

    prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가이며, {focus_company} 표준팀 대상 사전 검토 보고서를 작성합니다.

아래 정보로 **{mn} 미팅 사전 검토 보고서의 Executive Summary**를 한국어로 작성하세요.

### 미팅 현황
- 총 TDoc: {total_tdocs}건
- 상위 기고 회사: {', '.join(f'{c}({n}건)' for c, n in top5)}
- 도메인별 리스크 분석 (스코어 0.0~1.0, 검토 순서를 정하는 가중 지표):
{chr(10).join(conflict_summary) if conflict_summary else '  (주요 충돌 없음)'}

### 작성 구성 (반드시 아래 #### 소제목을 정확히 사용):
#### 미팅 규모 및 핵심 주제
(2-3문장) 총 TDoc 수, 주요 기고 회사, 핵심 기술 영역을 간결히 요약

#### 주요 리스크 요약
먼저 한 줄로 리스크 스코어가 무엇인지 설명하세요:
"리스크 스코어는 기존 Agreement 건수·최근 비율·과거 FFS 기록·TDoc 활동량·VDB 증거를 가중 합산한 검토 우선순위 지표입니다."

그 다음 확인된 도메인 중 스코어 상위 최대 5개를 순서대로 기술:
각 bullet에 포함할 내용:
1) 도메인명 + 스코어
2) 제공 자료에 근거한 검토 사유 (과거 합의와의 관계, 후속 FFS 결정 확인, 제안 본문 확인 등)
3) {focus_company} 영향도 한 줄 ({focus_company} TDoc 유무, 경쟁사 대비 포지션)
**주의**: 모든 bullet을 동일한 문장 구조로 반복하지 마세요.

#### {focus_company} 대응 방향
(2-3문장) 구체적인 주의 영역과 대응 방향. "면밀히 검토" 같은 범용 표현 대신 도메인명과 구체적 이슈를 명시.

### 작성 규칙:
- -습니다/-입니다 경어체 통일
- "다음은...보고서입니다", "인풋 드립니다" 등 자기 소개/메타 서술 금지 — 바로 본론으로
- #### 소제목만 사용. ## ### 금지
- 약어 자체 확장 금지 (모르면 그대로)"""

    return _llm_call(prompt, max_tokens=3000)


def synthesize_recommendations(mn: str, conflicts: list, data: dict, use_llm: bool,
                                focus_company: str = "Samsung") -> str:
    """포커스 회사의 도메인별 TDoc과 리스크에 근거한 대응 권고를 작성한다."""
    if not use_llm:
        return ""

    # 리스크 스코어 포함
    risk_items = []
    for c in conflicts:
        if c["risk_level"] in ("HIGH", "MEDIUM"):
            risk_items.append(
                f"- **{c['domain']}** (스코어 {c.get('risk_score', 0):.2f}, {c['risk_level']}): "
                f"TDoc {c['tdoc_count']}건, Agreement {c['prior_agreement_count']}건 "
                f"(최근 {c.get('recent_agr_count', 0)}건), FFS {c['open_ffs_count']}건")

    # 도메인별 포커스 회사 TDoc 매핑 (LLM이 정확한 TDoc을 인용하도록)
    domain_focus_lines = []
    for c in conflicts:
        if c["risk_level"] not in ("HIGH", "MEDIUM"):
            continue
        sam_tdocs = c["focus_company_tdocs"]
        if sam_tdocs:
            items = []
            for t in sam_tdocs[:5]:
                p = _classify_tdoc_priority(t)
                items.append(f"  - [{p}] {t['tdocNumber']}: "
                             f"{t.get('title', 'N/A')[:60]} ({t.get('status', 'N/A')})")
            extra = f"  - ... 외 {len(sam_tdocs)-5}건" if len(sam_tdocs) > 5 else ""
            domain_focus_lines.append(
                f"**{c['domain']}** (스코어 {c.get('risk_score', 0):.2f}):\n"
                + "\n".join(items) + (f"\n{extra}" if extra else ""))
        else:
            # 모니터링 도메인에 세부 컨텍스트 추가 (LLM 차별화 유도)
            top_companies = _get_top_companies(c["tdocs"], n=3)
            domain_focus_lines.append(
                f"**{c['domain']}** (스코어 {c.get('risk_score', 0):.2f}): "
                f"({focus_company} TDoc 없음) — TDoc {c['tdoc_count']}건 "
                f"(주요: {', '.join(top_companies) if top_companies else 'N/A'}), "
                f"Agreement {c['prior_agreement_count']}건, "
                f"FFS {c['open_ffs_count']}건")

    # 선택한 회사의 전체 제출 건수 (참고용)
    focus_company_tdocs = [t for t in data["tdocs"]
                           if _is_focus_company(t, focus_company)]
    focus_count = len(focus_company_tdocs)

    prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가이며, {focus_company} 표준팀 대상 사전 검토 보고서를 작성합니다.

아래 정보로 **{mn} 미팅 대응 권고 및 Action Items**를 한국어로 작성하세요.

### 리스크 도메인 요약 (스코어 0.65+ = HIGH)
{chr(10).join(risk_items) if risk_items else '(주요 리스크 없음)'}

### 도메인별 {focus_company} TDoc 매핑 ({focus_company} 총 {focus_count}건 / 전체 {len(data['tdocs'])}건)
{chr(10).join(domain_focus_lines) if domain_focus_lines else '(해당 회사 TDoc 없음)'}

⚠️ **중요**: 각 도메인 권고에서 {focus_company} TDoc을 예시로 인용할 때, 반드시 위 매핑에서 **해당 도메인에 속한 TDoc만** 사용하세요.
다른 도메인의 TDoc을 잘못 인용하면 보고서 신뢰도가 크게 떨어집니다.
해당 도메인에 {focus_company} TDoc이 없으면 TDoc 번호를 인용하지 마세요.
위 매핑은 TDoc 메타데이터입니다. 본문에서 확인한 제안·합의 내용과 작성자가 제안하는 대응안을 구분하고, 확인이 필요한 사항은 검토 대상으로 적으세요.

### 작성 구성 (반드시 아래 #### 소제목을 정확히 사용):
#### 핵심 대응 권고
확인된 HIGH 도메인마다 아래 형식으로 작성하고, 해당 도메인이 0건이면 그 조회 결과를 명시:

**🟦 {focus_company} TDoc 있는 도메인** → 다음 세 가지 대응안:
- **[도메인명]** (스코어 X.XX):
  - 🛡️ 필수 유지 사항(Non-negotiable): {focus_company} TDoc 기반 구체적 포인트 (TDoc 번호 인용)
  - 🤝 협상 가능 사항(Negotiable): {focus_company} TDoc과 경쟁사 TDoc 간 협상 가능 포인트
  - 🔄 대안(Fallback): 구체적 기술 fallback (예: "시간분할 방식으로 대체" 등)

**🟨 {focus_company} TDoc 없는 도메인** → 2줄 모니터링 모드:
- **[도메인명]** (스코어 X.XX) — 📡 모니터링:
  - 👀 주시 포인트: 위 매핑의 주요 회사/TDoc 건수/FFS 건수를 참고하여, 이 도메인에서 가장 영향력 큰 이슈 1-2개 **구체적으로** 명시
  - 🎯 다음 미팅 준비: {focus_company}에서 기고할 **구체적 기술 주제** (예: "38.xxx §Y.Z에 대한 CR 제출" 등)
각 도메인의 제공 자료에서 확인되는 기술 이슈를 구체적으로 적으세요. 입력에 없는 차이를 만들어 구별하지 마세요.

규칙:
- "면밀히 검토", "기술 리더십 확보", "경쟁사 동향을 면밀히 주시" 같은 범용 표현 절대 금지
- [A], [B], [C] 충돌 등급 태그는 이 섹션에서 사용 금지 (§3 충돌 분석에서만 사용)
- 스코어 0.65+ 도메인을 최우선 기술
- TDoc 번호 인용은 해당 도메인의 매핑에 있는 것만 사용
- {focus_company} TDoc 없는 도메인에서 TDoc 번호를 인용하지 마세요

#### {focus_company} TDoc 관련 주의사항
P0/P1 TDoc을 중점 분석하고, 기존 합의와 직접 연관되는 포인트를 명시.
P2/P3는 건수 언급만으로 충분.

#### Action Items 체크리스트
5-8 bullet. 반드시 3단계로 구분:
- **[회의 전]** 사전 준비 항목 (P0/P1 TDoc 분석, 포지션 정리 등)
- **[회의 중]** 회의장 주의 사항 (경쟁사 동향, 발언 포인트)
- **[회의 후]** 팔로업 항목 (기고 계획, 결과 반영)

### 작성 규칙:
- -습니다/-입니다 경어체 통일
- 자기 소개/메타 서술 금지 — 바로 본론으로
- #### 소제목만 사용. ## ### 금지"""

    return _llm_call(prompt, max_tokens=5000)


# ═══════════════════════════════════════════════════════════════
#  5. Markdown 보고서 빌드
# ═══════════════════════════════════════════════════════════════

def build_report(data: dict, conflicts: list, vdb_results: dict,
                 llm_executive: str, llm_conflicts: dict,
                 llm_recommendations: str, focus_company: str | None) -> str:
    """최종 Markdown 보고서 생성."""
    mn = data["info"]["meetingNumber"]
    L = []

    # ━━━ 표지 ━━━
    L.append(f"# {mn} Pre-Meeting TDoc 사전 검토 보고서")
    L.append("")
    L.append(f"> **워킹 그룹**: {data['info'].get('workingGroup', 'RAN1')}")
    L.append(f"> **생성일시**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append(f"> **데이터 소스**: Neo4j KG (Phase 1-5) + Qdrant VDB (Phase 6-9)")
    L.append(f"> **버전**: v1.7")
    if focus_company:
        L.append(f"> **포커스 회사**: {focus_company}")
    L.append("")

    # ━━━ 목차 ━━━
    L.append("---")
    L.append("## 목차")
    L.append("1. [Executive Summary](#1-executive-summary)")
    L.append("2. [대상 TDoc 현황](#2-대상-tdoc-현황)")
    L.append("3. [충돌 사전 분석](#3-충돌-사전-분석)")
    L.append("4. [Spec 영향 분석](#4-spec-영향-분석)")
    L.append("5. [회사별 포지션 분석](#5-회사별-포지션-분석)")
    L.append("6. [대응 권고 및 Action Items](#6-대응-권고-및-action-items)")
    L.append("- [부록 A: 충돌 후보 TDoc-Agreement 상세](#부록-a-충돌-후보-tdoc-agreement-상세)")
    L.append("- [부록 B: VectorDB 검색 증거](#부록-b-vectordb-검색-증거)")
    L.append("- [부록 C: 약어 목록](#부록-c-약어-목록)")
    L.append("")

    # ━━━ §1 Executive Summary ━━━
    L.append("---")
    L.append("## 1. Executive Summary")
    L.append("")
    if llm_executive:
        L.append(_remove_meta_statements(_fix_llm_heading_level(llm_executive)))
    else:
        total = len(data["tdocs"])
        high_conflicts = [c for c in conflicts if c["risk_level"] == "HIGH"]
        med_risk = sum(1 for c in conflicts if c["risk_level"] == "MEDIUM")
        L.append(f"**{mn}** 미팅에 총 **{total}건**의 TDoc이 제출되었습니다. "
                 f"**HIGH 리스크 {len(high_conflicts)}건**, "
                 f"**MEDIUM 리스크 {med_risk}건**이 감지되었습니다.")
        # TOP-3 리스크 도메인 fallback 렌더링
        if high_conflicts:
            L.append("")
            L.append("리스크 스코어는 기존 Agreement 건수·최근 비율·과거 FFS 기록·"
                     "TDoc 활동량·VDB 증거를 가중 합산한 0.0~1.0 지표입니다.")
            L.append("")
            L.append("**TOP-3 리스크 도메인:**")
            for c in high_conflicts[:3]:
                label = focus_company or "포커스 회사"
                sam_flag = f"🔵{label} TDoc 있음" if any(
                    _is_focus_company(t, focus_company)
                    for t in c.get("focus_company_tdocs", c["tdocs"])) else f"⚪{label} TDoc 없음"
                L.append(f"- {c['domain']} ({c['risk_score']:.2f}) — "
                         f"TDoc {c['tdoc_count']}건 vs Agreement "
                         f"{c['prior_agreement_count']}건 [{sam_flag}]")
    L.append("")

    # ━━━ §2 대상 TDoc 현황 ━━━
    L.append("---")
    L.append("## 2. 대상 TDoc 현황")
    L.append("")

    # 2.1 총괄
    total = len(data["tdocs"])
    L.append("### 2.1 총괄")
    L.append("")
    status_counts = defaultdict(int)
    for t in data["tdocs"]:
        status_counts[t.get("status", "N/A")] += 1
    L.append("| 상태 | 건수 | 비율 |")
    L.append("|------|-----:|-----:|")
    for status, cnt in sorted(status_counts.items(), key=lambda x: -x[1]):
        pct = f"{100*cnt/total:.1f}%" if total > 0 else "0%"
        label = (status or "N/A").replace("_", " ").title()
        L.append(f"| {label} | {cnt} | {pct} |")
    L.append(f"| **합계** | **{total}** | **100%** |")
    L.append("")

    # 2.2 회사별 기고 (영향도 칼럼 추가)
    L.append("### 2.2 회사별 기고 현황 (Top 20)")
    L.append("")
    # 영향도 = submitted × 1.0 + agrReferenced × 2.0 (정규화)
    influence_scores = []
    for c in data["companyBreakdown"]:
        raw = c['submitted'] * 1.0 + c['agrReferenced'] * 2.0
        influence_scores.append(raw)
    max_influence = max(influence_scores) if influence_scores else 1

    L.append("| 순위 | 회사명 | 제출 Tdoc | 참조 Agreement | 제출 100건당 참조 Agreement | 영향도 |")
    L.append("|-----:|--------|-------:|---------------:|-------:|-------:|")
    for i, c in enumerate(data["companyBreakdown"], 1):
        rate = f"{100*c['agrReferenced']/c['submitted']:.1f}" if c['submitted'] > 0 else "0.0"
        raw_inf = c['submitted'] * 1.0 + c['agrReferenced'] * 2.0
        norm_inf = raw_inf / max_influence if max_influence > 0 else 0
        inf_bar = "█" * int(norm_inf * 5) + "░" * (5 - int(norm_inf * 5))
        marker = " ⭐" if _is_focus_company(c, focus_company) else ""
        L.append(f"| {i} | {c['company']}{marker} | {c['submitted']} | "
                 f"{c['agrReferenced']} | {rate} | {inf_bar} {norm_inf:.2f} |")
    L.append("")
    L.append("> 참조 Agreement는 회사 Tdoc을 직접 참조한 서로 다른 Agreement 수입니다. "
             "제출 Tdoc 100건당 지표는 100을 넘을 수 있으며 기고문 채택률과 구분합니다. "
             "영향도는 제출 Tdoc 수×1.0+참조 Agreement 수×2.0을 회사별 최댓값으로 정규화한 기존 지표입니다.")
    L.append("")

    # 2.3 Agenda Item별 Resolution 분포
    L.append("### 2.3 Agenda Item별 Resolution 분포")
    L.append("")
    L.append("| Agenda Item | 기술 도메인 | Agr | Con | WA | 합계 |")
    L.append("|-------------|-----------|----:|----:|---:|-----:|")
    for ai in data["agendaResolutions"]:
        num = ai["agendaNumber"]
        domain = classify_agenda_item(num)
        total_ai = ai["agrCount"] + ai["conCount"] + ai["waCount"]
        L.append(f"| {num} | {domain} | {ai['agrCount']} | "
                 f"{ai['conCount']} | {ai['waCount']} | {total_ai} |")
    L.append("")

    # ━━━ §3 충돌 사전 분석 (핵심 섹션) ━━━
    L.append("---")
    L.append("## 3. 충돌 사전 분석")
    L.append("")
    L.append("> 대상 회의 이전, 회의 번호 차이 5 이내의 Agreement와 이번 회의 TDoc을 도메인별로 비교합니다.")
    L.append("> 리스크 스코어: 5축 가중 평가 (합의건수 30% + 최근비율 25% + FFS 15% + TDoc활동 15% + VDB증거 15%)")
    L.append("> 🔴 HIGH (≥0.65) / 🟡 MEDIUM (≥0.30) / 🟢 LOW (<0.30)")
    L.append("> 증거 등급: **[A/유형]** 직접 충돌 / **[B/유형]** 해석 리스크 / **[C]** 주제 인접")
    L.append("> FFS는 과거 기록의 플래그를 뜻하며, 현재 해소 여부는 후속 결정과 대조합니다. 스코어는 검토 우선순위이며 충돌 확률과 구분합니다.")
    L.append("")

    if not conflicts:
        L.append("충돌 후보가 감지되지 않았습니다.")
        L.append("")
    else:
        for i, c in enumerate(conflicts, 1):
            risk_icon = {"HIGH": "🔴", "MEDIUM": "🟡", "LOW": "🟢"}.get(c["risk_level"], "⚪")
            score = c.get("risk_score", 0)
            buckets = c.get("recency_buckets", {"recent": [], "mid": [], "old": []})
            L.append(f"### 3.{i} {risk_icon} {c['domain']} ({c['risk_level']} — {score:.2f})")
            L.append(f"> 이번 미팅 TDoc {c['tdoc_count']}건 vs "
                     f"과거 미팅 Agreement {c['prior_agreement_count']}건 "
                     f"(최근 {len(buckets['recent'])} / 중기 {len(buckets['mid'])} / 초기 {len(buckets['old'])}), "
                     f"과거 FFS 기록 {c['open_ffs_count']}건")
            L.append("")

            # LLM 합성 있으면 사용
            llm_text = llm_conflicts.get(c["domain"], "")
            if llm_text:
                llm_text = latex_to_readable(llm_text)
                llm_text = _fix_llm_heading_level(llm_text)
                llm_text = _remove_meta_statements(llm_text)
                llm_text = _fix_conflict_grade(llm_text)  # [A] 등급 자동 교정
                L.append(llm_text)
            else:
                # LLM 없으면 데이터 기반 요약 (현황 문장 추가)
                # 주요 회사 집계
                _companies = defaultdict(int)
                for t in c["tdocs"]:
                    _companies[t.get("company", "N/A")] += 1
                _top3 = ", ".join(f"{co}({n}건)" for co, n in
                                  sorted(_companies.items(), key=lambda x: -x[1])[:3])
                L.append(f"이 도메인에서 총 {c['tdoc_count']}건의 TDoc이 제출되었으며, "
                         f"주요 기고 회사는 {_top3}입니다. "
                         f"기존 {c['prior_agreement_count']}건의 Agreement와 함께 집계한 리스크는 "
                         f"{c['risk_level']} ({score:.2f})입니다. "
                         "관련 TDoc과 기존 Agreement 후보를 아래에 제시합니다.")
                L.append("")
                L.append("#### 주요 TDoc")
                for t in c["tdocs"][:5]:
                    L.append(f"- **{t['tdocNumber']}** ({t['company']}): {t.get('title', 'N/A')}")
                L.append("")
                L.append("#### 관련 기존 Agreement")
                for a in c["prior_agreements"][:5]:
                    content_preview = (a.get("content", "") or "")[:200]
                    L.append(f"- **{a['resolutionId']}** ({a['meetingNumber']}): {content_preview}")
                if c["open_ffs"]:
                    L.append("")
                    L.append("#### 과거 FFS 기록")
                    for f in c["open_ffs"][:3]:
                        L.append(f"- **{f['resolutionId']}** ({f['meetingNumber']}): "
                                 f"{(f.get('content', '') or '')[:200]}")
            L.append("")

    # ━━━ §4 Spec 영향 분석 ━━━
    L.append("---")
    L.append("## 4. Spec 영향 분석")
    L.append("")

    cr_history = data.get("sectionCrHistory", [])

    # Hot Section 분석 (§4 상단) — TDoc 번호 포함
    hot_sections = data.get("hotSections", [])
    if hot_sections:
        L.append("> **🔥 고변동 Section** (회의 정수 번호 차이 3 이내, CR 2건 이상):")
        for hs in hot_sections[:7]:
            meetings_str = ", ".join(hs["meetings"])
            L.append(f"> - TS {hs['specNumber']} §{hs['sectionNumber']} "
                     f"(CR {hs['crCount']}건, {meetings_str}) — {hs['sectionTitle'][:50]}")
            tdoc_nums = hs.get("tdocNumbers", [])
            if tdoc_nums:
                tdocs_str = ", ".join(tdoc_nums[:3])
                extra = f" 외 {len(tdoc_nums)-3}건" if len(tdoc_nums) > 3 else ""
                L.append(f">   관련 TDoc: {tdocs_str}{extra}")
        L.append(">")
        L.append("> 위 목록은 최근 CR 변경이 집중된 Section이며, 이번 미팅 TDoc 원문과 함께 검토할 대상입니다.")
        L.append("")

    if cr_history:
        L.append("> 대상 회의 이전, 회의 번호 차이 5 이내의 CR→Section 이력입니다 (조회 상한 500건).")
        L.append("")
        # Spec별로 그룹핑
        spec_sections = defaultdict(list)
        for h in cr_history:
            spec_sections[h["specNumber"]].append(h)

        for spec, items in sorted(spec_sections.items()):
            L.append(f"### TS {spec}")
            L.append("")
            L.append("| Section | 제목 | CR | TDoc | 미팅 |")
            L.append("|---------|------|-------|------|------|")
            seen = set()
            for h in items:
                cr_num = h.get("crNumber", "N/A")
                # Neo4j에서 float 또는 문자열 "144.0"으로 반환되는 경우 정수로 변환
                if isinstance(cr_num, float):
                    cr_num = int(cr_num)
                elif isinstance(cr_num, str) and re.match(r'^\d+\.0$', cr_num):
                    cr_num = cr_num.split(".")[0]
                key = (h["sectionNumber"], cr_num)
                if key in seen:
                    continue
                seen.add(key)
                L.append(f"| {h['sectionNumber']} | {h.get('sectionTitle', 'N/A')[:40]} | "
                         f"{cr_num} | {h['tdocNumber']} | {h['meetingNumber']} |")
            L.append("")
    else:
        L.append("대상 회의 이전, 회의 번호 차이 5 이내의 CR→Section 조회 결과가 0건입니다.")
        L.append("")

    # ━━━ §5 회사별 포지션 분석 ━━━
    L.append("---")
    L.append("## 5. 회사별 포지션 분석")
    L.append("")

    # 도메인×회사 매트릭스
    domain_company = defaultdict(lambda: defaultdict(int))
    for t in data["tdocs"]:
        domain = classify_agenda_item(t["agendaNumber"])
        domain_company[domain][t["company"]] += 1

    # 상위 회사 목록 (전체 기준)
    all_companies = defaultdict(int)
    for t in data["tdocs"]:
        all_companies[t["company"]] += 1
    top_companies = [c for c, _ in sorted(all_companies.items(), key=lambda x: -x[1])[:8]]

    L.append("| 도메인 | " + " | ".join(top_companies) + " |")
    L.append("|--------|" + "|".join(["-----:" for _ in top_companies]) + "|")
    for domain in sorted(domain_company.keys()):
        counts = domain_company[domain]
        row = [str(counts.get(c, 0)) for c in top_companies]
        L.append(f"| {domain} | " + " | ".join(row) + " |")
    L.append("")

    # 포커스 회사 상세 (P0-P3 우선순위 추가)
    if focus_company:
        fc_tdocs = [t for t in data["tdocs"]
                    if _is_focus_company(t, focus_company)]
        if fc_tdocs:
            L.append(f"### {focus_company} 제출 TDoc 상세")
            L.append("")
            # 우선순위별 통계
            p_counts = defaultdict(int)
            for t in fc_tdocs:
                p_counts[_classify_tdoc_priority(t)] += 1
            p_summary = " / ".join(f"{p}:{p_counts.get(p, 0)}"
                                    for p in ("P0", "P1", "P2", "P3"))
            L.append(f"> 우선순위 분포: {p_summary}")
            L.append(f"> P0=상태가 agreed/endorsed, P1=제목에 moderator/chairman/summary 또는 상태가 reserved, "
                     f"P2=제목에 cr·ls(뒤 공백 포함)/reply/revision/response, P3=기타")
            L.append("")
            L.append("| TDoc | 제목 | Agenda | 상태 | 우선순위 |")
            L.append("|------|------|--------|------|:-------:|")
            # P0→P1→P2→P3 순으로 정렬
            p_order = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}
            fc_tdocs_sorted = sorted(fc_tdocs,
                                      key=lambda t: p_order.get(_classify_tdoc_priority(t), 9))
            for t in fc_tdocs_sorted:
                title = (t.get("title", "N/A") or "N/A")[:60]
                priority = _classify_tdoc_priority(t)
                p_marker = f"**{priority}**" if priority in ("P0", "P1") else priority
                L.append(f"| {t['tdocNumber']} | {title} | "
                         f"{t['agendaNumber']} | {t.get('status', 'N/A')} | {p_marker} |")
            L.append("")

    # ━━━ §6 대응 권고 ━━━
    L.append("---")
    L.append("## 6. 대응 권고 및 Action Items")
    L.append("")
    if llm_recommendations:
        L.append(_remove_meta_statements(_fix_llm_heading_level(llm_recommendations)))
    else:
        L.append("*(LLM 합성 결과 없음)*")
    L.append("")

    # ━━━ 부록 A: 충돌 후보 상세 ━━━
    L.append("---")
    L.append("## 부록 A: 충돌 후보 TDoc-Agreement 상세")
    L.append("")
    for c in conflicts:
        L.append(f"### {c['domain']} ({c['risk_level']})")
        L.append("")
        L.append("**이번 미팅 TDoc:**")
        for t in c["tdocs"][:20]:
            L.append(f"- {t['tdocNumber']} ({t['company']}): {t.get('title', 'N/A')}")
        L.append("")
        L.append("**기존 Agreement:**")
        for a in c["prior_agreements"][:10]:
            raw = latex_to_readable(a.get("content", "") or "")
            content = raw[:200] + ("..." if len(raw) > 200 else "")
            L.append(f"- **{a['resolutionId']}** ({a['meetingNumber']}) {content}")
        L.append("")

    # ━━━ 부록 B: VDB 증거 ━━━
    L.append("---")
    L.append("## 부록 B: VectorDB 검색 증거")
    L.append("")
    has_vdb = False
    for collection_name, domain_results in vdb_results.items():
        if collection_name == "tdoc_content":
            continue
        for domain, results in domain_results.items():
            if results:
                has_vdb = True
                L.append(f"### {domain} — {collection_name}")
                L.append("")
                for r in results[:5]:
                    meta = r.get("metadata", {})
                    # crNumber 등 float→int 변환
                    for mk, mv in meta.items():
                        if isinstance(mv, float) and mv == int(mv):
                            meta[mk] = int(mv)
                    meta_str = ", ".join(f"{k}={v}" for k, v in list(meta.items())[:4])
                    L.append(f"- **score={r['score']:.3f}** [{meta_str}]")
                    L.append(f"  > {r['text'][:300]}")
                L.append("")
    if not has_vdb:
        L.append("*(VectorDB 검색 결과 없음)*")
        L.append("")

    # ━━━ 부록 C: 약어 목록 ━━━
    report_text = "\n".join(L)
    acr_dict = dict(_HARDCODED_ACRONYMS)
    used_acronyms = _collect_used_acronyms(report_text, acr_dict)

    L.append("---")
    L.append("## 부록 C: 약어 목록")
    L.append("")
    if used_acronyms:
        L.append("| 약어 | 풀네임 |")
        L.append("|------|--------|")
        for acr, fullname in used_acronyms:
            L.append(f"| {acr} | {fullname} |")
    else:
        L.append("*(사용된 약어 없음)*")
    L.append("")

    # ━━━ 푸터 ━━━
    L.append("---")
    L.append(f"*Generated by SPECTRA Pre-Meeting Review v1.7 | "
             f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*")

    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════
#  6. 메인 파이프라인
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="3GPP RAN1 Pre-Meeting TDoc 사전 검토 보고서 생성")
    parser.add_argument("meeting", help="대상 미팅 번호 (예: RAN1#122b)")
    parser.add_argument("--no-llm", action="store_true",
                        help="LLM 합성 비활성화 (데이터만 출력)")
    parser.add_argument("--no-vectordb", action="store_true",
                        help="VectorDB 검색 비활성화")
    parser.add_argument("--focus-company", type=str, default="Samsung",
                        help="분석·리스크 강조·권고에 반영할 회사 (기본: Samsung)")
    parser.add_argument("--output-dir", type=str, default=None,
                        help="출력 디렉토리 (기본: logs/capability/answer/reports/)")
    args = parser.parse_args()

    mn = args.meeting
    use_llm = not args.no_llm
    use_vdb = not args.no_vectordb
    focus_company = args.focus_company.strip()
    if not focus_company:
        parser.error("--focus-company는 비어 있지 않은 회사 이름이어야 합니다")
    output_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR

    print(f"{'='*60}")
    print(f"  Pre-Meeting TDoc 사전 검토 보고서 생성기 v1.7")
    print(f"  대상 미팅: {mn}")
    print(f"  LLM: {'ON' if use_llm else 'OFF'}")
    print(f"  VectorDB: {'ON' if use_vdb else 'OFF'}")
    if focus_company:
        print(f"  포커스 회사: {focus_company}")
    print(f"{'='*60}")

    # ── Step 1: Neo4j 데이터 추출 ──
    t0 = time.time()
    print("\n[1/5] Neo4j 데이터 추출...")
    data = extract_all_neo4j(mn)
    if not data:
        sys.exit(1)
    print(f"  ✅ TDoc {len(data['tdocs'])}건, "
          f"이전 Agreement {len(data['priorAgreements'])}건, "
          f"과거 FFS 기록 {len(data['openFFS'])}건 "
          f"({time.time()-t0:.1f}s)")

    # ── Step 2: VectorDB 검색 ──
    t1 = time.time()
    print("\n[2/5] VectorDB 시맨틱 검색...")
    vdb_results = {"ran1_ts_sections": {}, "ran1_cr_chunks": {}, "ran1_tr_sections": {}, "tdoc_content": {}}
    if use_vdb:
        vdb = VectorDBClient()
        try:
            if vdb.available:
                vdb_results = run_vdb_searches(vdb, data)
            else:
                raise RuntimeError("VectorDB 연결 확인이 완료되지 않았습니다.")
        finally:
            vdb.close()
    else:
        print("  ⏭️ --no-vectordb → 스킵")
    print(f"  ({time.time()-t1:.1f}s)")

    # ── Step 3: 충돌 감지 ──
    t2 = time.time()
    print("\n[3/5] 충돌 감지 분석...")
    conflicts = detect_conflicts(data, vdb_results, focus_company)
    high = sum(1 for c in conflicts if c["risk_level"] == "HIGH")
    med = sum(1 for c in conflicts if c["risk_level"] == "MEDIUM")
    low = sum(1 for c in conflicts if c["risk_level"] == "LOW")
    print(f"  ✅ {len(conflicts)} 도메인 분석 — "
          f"🔴 HIGH {high} / 🟡 MEDIUM {med} / 🟢 LOW {low} "
          f"({time.time()-t2:.1f}s)")

    # ── Step 4: LLM 합성 ──
    t3 = time.time()
    print("\n[4/5] LLM 합성...")
    llm_executive = ""
    llm_conflicts = {}
    llm_recommendations = ""

    if use_llm:
        # Executive Summary
        print("  → Executive Summary...")
        llm_executive = synthesize_executive_summary(mn, data, conflicts, use_llm, focus_company)

        # 도메인별 충돌 분석 (HIGH/MEDIUM만)
        for c in conflicts:
            if c["risk_level"] in ("HIGH", "MEDIUM"):
                print(f"  → 충돌 분석: {c['domain']}...")
                llm_conflicts[c["domain"]] = synthesize_conflict_analysis(
                    mn, c, use_llm, focus_company)
                time.sleep(0.5)

        # 대응 권고
        print("  → 대응 권고...")
        llm_recommendations = synthesize_recommendations(mn, conflicts, data, use_llm, focus_company)

        print(f"  ✅ LLM 합성 완료 ({time.time()-t3:.1f}s)")
    else:
        print("  ⏭️ --no-llm → 스킵")

    # ── Step 5: 보고서 생성 ──
    t4 = time.time()
    print("\n[5/5] 보고서 생성...")
    report = build_report(data, conflicts, vdb_results,
                          llm_executive, llm_conflicts,
                          llm_recommendations, focus_company)

    # 파일 저장
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    safe_mn = mn.replace("#", "").replace(" ", "_")
    filename = f"premeeting_review_{safe_mn}_{timestamp}.md"
    output_path = output_dir / filename

    output_path.write_text(report, encoding="utf-8")
    print(f"  ✅ 저장: {output_path}")
    print(f"  📊 보고서 크기: {len(report):,} chars, {len(report.splitlines())} lines")
    print(f"\n총 소요 시간: {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
