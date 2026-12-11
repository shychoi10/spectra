#!/usr/bin/env python3
"""
3GPP RAN1 표준화 추이 분석 보고서 생성기 v4.6

최근 N개 RAN1 회의의 Neo4j 집계와 선택적 VectorDB 원문을 사용합니다.
세 보고서는 전략 동향(strategy), 회의 브리핑(manager), Spec 변경 검토(engineer)를
예시로 제공합니다. 활동량·FFS 비율·회사별 기고 집중도는 선택된 회의 범위의
관측 지표이며, 후속 결정과 변경 원인은 연결된 원문을 바탕으로 검토합니다.

Usage:
    python3 generate_trend_report.py                          # 전체 3종
    python3 generate_trend_report.py --persona strategy       # 전략 보고서만
    python3 generate_trend_report.py --persona manager --no-llm
    python3 generate_trend_report.py --persona all --no-vectordb
"""

import argparse
import json
import logging
import re
import statistics
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"))

# ── 같은 디렉토리의 generate_meeting_report.py에서 재사용 ──
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common.embedding_registry import embed_query_local  # noqa: E402
from common.atomic_io import publish_text_set  # noqa: E402
from generate_meeting_report import (
    # public
    get_driver,
    # private (명시적 import — 정상 동작)
    _llm_call,
    _HARDCODED_ACRONYMS,
    _collect_used_acronyms,
    _check_acronym_hallucination,
    _check_formality_mixing,
    _check_formula_artifacts,
)
import axis  # noqa: E402  (generate_meeting_report 가 sys.path 에 올려 둔 scripts/common/common)

L = logging.getLogger(__name__)


def _findings_has_truncation_critical(findings: list) -> bool:
    """findings 리스트에 절삭 관련 CRITICAL이 있는지 확인.

    재시도가 도움이 되는 경우만 감지: truncation, too_short, stray_jamo.
    약어 환각 등 자동 교정 가능한 CRITICAL은 재시도 대상이 아님.
    findings는 Finding 객체와 (severity_str, type, msg) 튜플이 혼합될 수 있음.
    """
    _RETRY_TYPES = {"truncation", "too_short", "stray_jamo"}
    for f in findings:
        if isinstance(f, tuple) and len(f) >= 2:
            severity, check_type = f[:2]
        else:
            severity = getattr(f, "severity", None)
            severity = getattr(severity, "value", severity)
            check_type = getattr(f, "check_type", None)
        if severity == "CRITICAL" and check_type in _RETRY_TYPES:
            return True
    return False


# ═══════════════════════════════════════════════════════════════
#  VectorDB 클라이언트 (Qdrant + 로컬 임베딩)
# ═══════════════════════════════════════════════════════════════

# 한국어 도메인명 → 영어 3GPP 검색 키워드 매핑
_DOMAIN_EN_KEYWORDS = {
    "MIMO/빔관리": "MIMO beam management SRS CSI reporting precoding codebook layer",
    "AI/ML": "AI ML machine learning CSI feedback neural network inference",
    "NTN": "NTN non-terrestrial network satellite HAPS LEO timing advance",
    "측위": "positioning sidelink ranging NR PRS DL-AoD",
    "Positioning": "positioning sidelink ranging NR PRS DL-AoD",
    "상향링크": "uplink UL coverage PUSCH PUCCH power control",
    "채널코딩": "channel coding LDPC polar UCI coding rate",
    "Duplex/SBFD": "duplex full-duplex SBFD CLI cross-link interference subband",
    "저전력/절전": "power saving DRX PDCCH monitoring RRM relaxation LP-WUS",
    "에너지 절감/LP-WUS": "LP-WUS low power wake-up signal DRX power saving PDCCH monitoring",
    "NR-Lite/RedCap": "RedCap NR-Light reduced capability IoT bandwidth",
    "Coverage/RedCap": "coverage RedCap reduced capability PUSCH repetition",
    "Sidelink": "sidelink SL V2X PC5 resource allocation mode",
    "사이드링크": "sidelink SL V2X PC5 resource allocation",
    "캐리어집성": "carrier aggregation CA PDSCH scheduling multi-carrier",
    "다중TRP": "multi-TRP MTRP NCJT DMRS panel SFN",
    "UAV/드론": "UAV drone aerial vehicle height reporting",
    "주파수 공유": "spectrum sharing DSS dynamic spectrum NR-U",
    "MBS": "multicast broadcast MBS MTCH PTP PTM",
    "Ambient IoT": "ambient IoT backscatter energy harvesting",
    "ISAC": "integrated sensing communication ISAC waveform radar",
    "XR": "XR extended reality AR VR jitter latency",
    "6G": "6G study item next generation NR evolution",
    "NCR/Repeater": "network controlled repeater NCR amplify forward",
    "이전 릴리스 유지보수": "maintenance correction TS update release",
    "기타": "RAN1 physical layer NR procedure",
}


class VectorDBClient:
    """Qdrant VectorDB 검색 클라이언트.

    연결 점검이 성공하면 available=True입니다. 연결·임베딩·조회 실패는
    호출자에게 전달하며, 초기화가 중단되면 생성한 연결을 정리합니다.
    정상적으로 완료한 조회의 빈 결과는 그대로 반환합니다.
    """

    COLLECTIONS = {
        "ran1_tdoc_chunks": {"text_key": "content", "phase": 6},
        "ran1_ts_sections": {"text_key": "text", "phase": 7},
        "ran1_cr_chunks":   {"text_key": "text", "phase": 8},
        "ran1_tr_sections": {"text_key": "text", "phase": 9},
    }

    def __init__(self):
        self.client = None
        self.available = False
        self._init()

    def _init(self):
        try:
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
        """대상 컬렉션의 로컬 모델과 토큰 길이 설정으로 질의를 임베딩합니다."""
        return embed_query_local(collection, text)

    def search(self, collection: str, query: str,
               limit: int = 5, score_threshold: float = 0.3,
               filters: dict | None = None) -> list[dict]:
        """유형별 출처를 검색하고 정상 빈 결과와 조회 실패를 구분합니다."""
        if not self.available:
            raise RuntimeError("VectorDB 연결이 닫혀 있습니다.")
        if collection not in self.COLLECTIONS:
            raise ValueError("등록되지 않은 VectorDB 컬렉션입니다.")
        query_vector = self._embed(collection, query)
        qdrant_filter = None
        if filters:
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
#  시대별(Era-aware) 도메인 분류 — 추이 분석 전용
# ═══════════════════════════════════════════════════════════════
#
# 3GPP RAN1은 릴리스별로 agenda 구조가 바뀜:
#   - Rel-19 WI era (#116b~#121): 9.x = 신규 WI, 8.x = Rel-17/18 유지보수
#   - Rel-20 WI era (#122~#122b):  10.x/11.x = 신규 WI, 8.x = Rel-19 유지보수
# 같은 8.x 번호가 시대별로 다른 기술을 의미 (예: 8.2 = Positioning in #116b, MIMO in #122)
# 따라서 (agendaNumber, meetingNumber) 쌍으로 분류해야 정확한 추이 분석 가능.

# Rel-20 agenda 구조를 사용하는 미팅
_REL20_ERA_MEETINGS = {"RAN1#122", "RAN1#122b"}

# 9.x → 도메인 (Rel-19 WI, 모든 미팅에서 일관됨)
_PREFIX_9X = [
    # AI/ML (9.1.3을 9.1보다 먼저 매칭하기 위해 길이 내림차순 정렬됨)
    ("9.1.3", "AI/ML"),
    ("9.2", "AI/ML"),
    # MIMO (9.1.3 제외한 9.1)
    ("9.1", "MIMO/빔관리"),
    # 기타 Rel-19 WI
    ("9.3", "Duplex/SBFD"),
    ("9.4", "Sidelink"),
    ("9.5", "Positioning"),
    ("9.6", "Coverage/RedCap"),
    ("9.7", "에너지 절감/LP-WUS"),
    ("9.8", "NCR/Repeater"),
    ("9.12", "NTN"),
    ("9.11.4", "NTN"),
    ("9.11.5", "NTN"),
    ("9.13", "에너지 절감/LP-WUS"),
    ("9.14", "Coverage/RedCap"),
    # XR, DSS, Multi-carrier, UE features → 기타
    ("9.9", "기타"),
    ("9.10", "기타"),
    ("9.11", "기타"),   # XR (9.11.4/5는 이미 매칭됨)
    ("9.15", "기타"),
    ("9.16", "기타"),
    ("9.17", "기타"),
    ("9.18", "기타"),
]

# 10.x/11.x → 도메인 (Rel-20 WI, #122 이후)
_PREFIX_10X = [
    ("10.1", "AI/ML"),
    ("10.2", "MIMO/빔관리"),
    ("10.3", "Ambient IoT"),
    ("10.4", "Coverage/RedCap"),
    ("10.5", "ISAC"),
    ("10.6", "NTN"),
    ("11.", "6G"),
]

# 8.11.x → 도메인 (모든 시대에서 일관됨: Sidelink + NTN)
_PREFIX_8_11 = [
    ("8.11.4", "NTN"),
    ("8.11.5", "NTN"),
    ("8.11", "Sidelink"),
]

# 8.x → 도메인 (Rel-20 era에서만 사용: 8.x = Rel-19 유지보수)
_PREFIX_8X_REL20 = [
    ("8.1.", "AI/ML"),      # 8.1.x (dot 포함 → 8.10, 8.11 미매칭)
    ("8.1", "AI/ML"),       # 정확히 "8.1" (sub-item 없는 경우)
    ("8.2", "MIMO/빔관리"),
    ("8.3", "Duplex/SBFD"),
    ("8.4", "MIMO/빔관리"),
    ("8.5", "Positioning"),
    ("8.6", "Coverage/RedCap"),
    ("8.7.1", "NTN"),
    ("8.7.2", "기타"),      # IoT/NB-IoT
    ("8.7", "기타"),        # Channel model
    ("8.8", "Coverage/RedCap"),
    ("8.9", "기타"),        # NB-IoT
    ("8.13", "기타"),       # DSS
    ("8.12", "기타"),       # Multicast
    ("8.10", "기타"),       # IAB
    ("8.14", "기타"),
    ("8.15", "기타"),
]

# 8.x → 도메인 (Rel-19 era에서: 8.x = Rel-17/18 유지보수)
_PREFIX_8X_REL19 = [
    ("8.2", "Positioning"),
    ("8.3", "Coverage/RedCap"),
    ("8.4", "Coverage/RedCap"),
    ("8.5", "Positioning"),
    ("8.6", "Coverage/RedCap"),
    ("8.7", "에너지 절감/LP-WUS"),
    ("8.8", "Coverage/RedCap"),
    ("8.9", "기타"),
    ("8.10", "기타"),
    ("8.12", "기타"),
    ("8.13", "기타"),
    # 8.1 = generic Rel-18 maintenance (TS corrections) → "이전 릴리스 유지보수"
    ("8.1.", "이전 릴리스 유지보수"),
    ("8.1", "이전 릴리스 유지보수"),
    ("8.14", "기타"),
    ("8.15", "기타"),
    ("8.16", "기타"),
    ("8.17", "기타"),
    ("8.18", "기타"),
]


# ── RAN1/domain_synonyms.json 키 → 추이분석 도메인명 매핑 ──
# None = 재분류 대상 제외 (기존 "기타" 유지)
_SYNONYM_TO_TREND = {
    "beam": "MIMO/빔관리",
    "MIMO": "MIMO/빔관리",
    "CSI": "MIMO/빔관리",
    "PDCCH": "MIMO/빔관리",
    "PDSCH": "MIMO/빔관리",
    "PUSCH": "MIMO/빔관리",
    "PUCCH": "MIMO/빔관리",
    "power_control": "MIMO/빔관리",
    "timing": "MIMO/빔관리",
    "HARQ": "MIMO/빔관리",
    "sidelink": "Sidelink",
    "positioning": "Positioning",
    "NTN": "NTN",
    "duplex": "Duplex/SBFD",
    "AI_ML": "AI/ML",
    "wake_up": "에너지 절감/LP-WUS",
    "coverage": "Coverage/RedCap",
    "Reduced_Capability": "Coverage/RedCap",
    "cross_spec": None,
    "XR": None,
    "ISAC": "ISAC",
    "UAV": "NTN",
    "Ambient_IoT": "Ambient IoT",
    "NR-U": None,
    "FR2": "MIMO/빔관리",
    "URLLC": None,
    "RIS": "NCR/Repeater",
}

# 모듈 변수: extract_all() 후 설정됨
_content_synonyms: dict | None = None
_content_index: dict | None = None


def _load_content_synonyms() -> dict | None:
    """RAN1/domain_synonyms.json 로드 (한 번만)."""
    syn_path = axis.PROJECT_ROOT / "ontology" / "config" / "tsg" / "RAN" / "formal" / "RAN1/domain_synonyms.json"
    if not syn_path.exists():
        return None
    with open(syn_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data.get("synonyms", {})


def _build_content_index(agreement_details: list[dict]) -> dict:
    """Q12 Agreement 내용을 (agendaNumber, meetingNumber) → 결합 content로 인덱싱."""
    index = defaultdict(list)
    for row in agreement_details:
        key = (row.get("agendaNumber", ""), row.get("mn", ""))
        content = row.get("content") or ""
        if content:
            index[key].append(content[:500])
    return {k: " ".join(v) for k, v in index.items()}


def _classify_by_content(content: str, synonyms: dict) -> str | None:
    """Agreement content를 domain_synonyms ts_terms로 매칭하여 도메인 판별.

    각 도메인의 ts_terms 중 content에 등장하는 횟수를 세고,
    가장 많이 매칭되는 trend 도메인을 반환.
    최고 점수 < 2이면 None (false positive 방지).
    """
    if not content or len(content) < 20:
        return None

    content_lower = content.lower()
    scores = defaultdict(int)
    for syn_key, syn_data in synonyms.items():
        trend_domain = _SYNONYM_TO_TREND.get(syn_key)
        if trend_domain is None:
            continue
        ts_terms = syn_data.get("ts_terms", [])
        count = sum(1 for term in ts_terms if term.lower() in content_lower)
        if count > 0:
            scores[trend_domain] += count

    if not scores:
        return None
    best_domain = max(scores, key=scores.get)
    if scores[best_domain] < 2:
        return None
    return best_domain


def _classify_with_fallback(ai_num: str, meeting: str) -> str:
    """classify_agenda_trend() + 콘텐츠 재분류 fallback (중앙화).

    "기타"로 분류된 경우 _content_index의 Agreement 내용으로 재분류 시도.
    모든 도메인 집계 함수에서 이 함수를 사용하여 일관성을 보장.
    """
    domain = classify_agenda_trend(ai_num, meeting)
    if domain == "기타" and _content_synonyms is not None and _content_index is not None:
        content = _content_index.get((ai_num, meeting), "")
        reclassified = _classify_by_content(content, _content_synonyms)
        if reclassified:
            return reclassified
    return domain


def _build_prefix_table(meeting: str) -> list:
    """미팅 시대에 맞는 prefix→domain 테이블 구축 (길이 내림차순)."""
    number = re.search(r"#(\d+)", meeting)
    unknown_era = number is None or int(number.group(1)) > 122
    is_rel20 = meeting in _REL20_ERA_MEETINGS
    table = []
    table.extend(_PREFIX_9X)
    table.extend(_PREFIX_10X)
    table.extend(_PREFIX_8_11)  # 8.11.x는 모든 시대에서 일관
    if is_rel20:
        table.extend(_PREFIX_8X_REL20)
    elif not unknown_era:
        table.extend(_PREFIX_8X_REL19)
    # 길이 내림차순 정렬 → 긴 prefix 우선 매칭
    table.sort(key=lambda x: len(x[0]), reverse=True)
    return table


def classify_agenda_trend(ai_num: str, meeting: str) -> str:
    """Agenda Item을 기술 도메인으로 분류 (추이 분석 전용, 시대 인식).

    Args:
        ai_num: agenda 번호 (예: "9.2.2", "10.3.1")
        meeting: 미팅 번호 (예: "RAN1#122b")
    Returns:
        기술 도메인 이름
    """
    table = _build_prefix_table(meeting)
    for prefix, domain in table:
        if ai_num == prefix.rstrip(".") or ai_num.startswith(prefix if prefix.endswith(".") else prefix + "."):
            return domain
    # 어디에도 매칭 안 된 8.x
    if ai_num.startswith("8."):
        return "기타" if meeting in _REL20_ERA_MEETINGS else ("시대 매핑 확인 필요" if not re.search(r"#(?:1[01]\d|120|121)(?:[^\d]|$)", meeting) else "이전 릴리스 유지보수")
    # 7 = General, UNKNOWN 등
    return "기타"


# ═══════════════════════════════════════════════════════════════
#  1. Neo4j 쿼리 함수 (Q0 ~ Q8)
# ═══════════════════════════════════════════════════════════════

def fetch_target_meetings(tx, count):
    """Q0: 최근 N개 미팅 식별."""
    # ★ 최신 우선 원칙 + 보조 정렬키 (122/122b 동일 int 구분)
    result = tx.run("""
        MATCH (m:Meeting)
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni
        ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
        LIMIT $count
    """, count=count)
    return [{"meetingNumber": r["mn"], "meetingNumberInt": r["mni"]}
            for r in result]


def fetch_meeting_overview(tx, meetings):
    """Q1: 미팅별 Tdoc/Agreement/Conclusion/WA/FFS 개요."""
    result = tx.run("""
        MATCH (m:Meeting) WHERE m.meetingNumber IN $meetings
        WITH m ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
        OPTIONAL MATCH (t:Tdoc)-[:PRESENTED_AT]->(m)
        WITH m, count(DISTINCT t) AS tdocTotal
        OPTIONAL MATCH (a:Agreement)-[:MADE_AT]->(m)
        WITH m, tdocTotal, count(DISTINCT a) AS agrCount
        OPTIONAL MATCH (c:Conclusion)-[:MADE_AT]->(m)
        WITH m, tdocTotal, agrCount, count(DISTINCT c) AS conCount
        OPTIONAL MATCH (wa:WorkingAssumption)-[:MADE_AT]->(m)
        WITH m, tdocTotal, agrCount, conCount, count(DISTINCT wa) AS waCount
        OPTIONAL MATCH (aFFS:Agreement {hasFFS: true})-[:MADE_AT]->(m)
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               tdocTotal, agrCount, conCount, waCount,
               count(DISTINCT aFFS) AS ffsCount
        ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_domain_resolutions(tx, meetings):
    """Q2: AgendaItem별 Agreement/Conclusion 건수 (Resolution 이중레이블 활용)."""
    result = tx.run("""
        MATCH (res:Resolution)-[:MADE_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        OPTIONAL MATCH (res)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               sum(CASE WHEN 'Agreement' IN labels(res) THEN 1 ELSE 0 END) AS agrCount,
               sum(CASE WHEN 'Conclusion' IN labels(res) THEN 1 ELSE 0 END) AS conCount
        ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC, agendaNumber
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_company_tdocs(tx, meetings):
    """Q3: 회사별 Tdoc 건수."""
    result = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting),
              (t)-[:SUBMITTED_BY]->(c:Company)
        WHERE m.meetingNumber IN $meetings
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               c.companyName AS company, count(DISTINCT t) AS tdocCount
        ORDER BY m.meetingNumberInt DESC, tdocCount DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_company_reflections(tx, meetings):
    """Q4: 회사별 제출 Tdoc 수와 해당 회의 Agreement가 참조한 서로 다른 회사 Tdoc 수."""
    result = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting),
              (t)-[:SUBMITTED_BY]->(c:Company)
        WHERE m.meetingNumber IN $meetings
        WITH m, c, count(DISTINCT t) AS totalTdocs
        OPTIONAL MATCH (a:Agreement)-[:MADE_AT]->(m),
                       (a)-[:REFERENCES]->(ref:Tdoc)-[:SUBMITTED_BY]->(c)
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               c.companyName AS company, totalTdocs,
               count(DISTINCT ref) AS reflectedTdocs
        ORDER BY m.meetingNumberInt DESC, totalTdocs DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_moderator_trend(tx, meetings):
    """Q5: FL/Moderator 점유율 (Summary 레이블 + MODERATED_BY 관계)."""
    result = tx.run("""
        MATCH (s:Summary)-[:PRESENTED_AT]->(m:Meeting),
              (s)-[:MODERATED_BY]->(c:Company)
        WHERE m.meetingNumber IN $meetings
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               c.companyName AS company, s.summaryType AS role,
               count(DISTINCT s) AS cnt
        ORDER BY m.meetingNumberInt DESC, cnt DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_spec_mentions(tx, meetings):
    """Q6: Agreement content에서 Spec 번호 추출용 원시 데이터."""
    result = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               a.resolutionId AS resolutionId, a.content AS content
        ORDER BY m.meetingNumberInt DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_ffs_trend(tx, meetings):
    """Q7: FFS 수렴 추이 (Agreement 전용 hasFFS 속성)."""
    result = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               count(DISTINCT a) AS totalAgr,
               sum(CASE WHEN a.hasFFS = true THEN 1 ELSE 0 END) AS ffsCount
        ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_release_trend(tx, meetings):
    """Q8: Release별 Agreement 분류 (TARGET_RELEASE 관계 활용)."""
    result = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting),
              (a)-[:REFERENCES]->(t:Tdoc)-[:TARGET_RELEASE]->(r:Release)
        WHERE m.meetingNumber IN $meetings
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               r.releaseName AS release, count(DISTINCT a) AS agrCount
        ORDER BY m.meetingNumberInt DESC, release
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_company_domain(tx, meetings):
    """Q9: 회사×AgendaItem별 Tdoc 건수 (회사-도메인 교차 분석용)."""
    result = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting),
              (t)-[:SUBMITTED_BY]->(c:Company)
        WHERE m.meetingNumber IN $meetings
        OPTIONAL MATCH (t)-[:BELONGS_TO]->(ai:AgendaItem)
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               c.companyName AS company,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               count(DISTINCT t) AS tdocCount
        ORDER BY m.meetingNumberInt DESC, tdocCount DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_tdoc_types(tx, meetings):
    """Q10: Tdoc 유형별 분포 추이."""
    result = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               coalesce(t.type, 'unknown') AS tdocType,
               count(DISTINCT t) AS cnt
        ORDER BY m.meetingNumberInt DESC, cnt DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_ffs_by_domain(tx, meetings):
    """Q11: FFS Agreement의 도메인별 분포."""
    result = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings AND a.hasFFS = true
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               count(DISTINCT a) AS ffsCount
        ORDER BY m.meetingNumberInt DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_agreement_details(tx, meetings):
    """Q12: Agreement 상세 내용 (Manager/Engineer 보고서용)."""
    result = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        OPTIONAL MATCH (a)-[:REFERENCES]->(ref:Tdoc)
        WITH m, a, ai, collect(DISTINCT ref.tdocNumber) AS refTdocs
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               a.resolutionId AS resolutionId,
               a.content AS content,
               a.hasFFS AS hasFFS,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               refTdocs
        ORDER BY m.meetingNumberInt DESC, agendaNumber, a.resolutionId
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_cr_section_mapping(tx, meetings):
    """Q13: CR→Section 변경 매핑 (Engineer 보고서용)."""
    result = tx.run("""
        MATCH (cr:Tdoc)-[:MODIFIES_SECTION]->(sec:Section),
              (cr)-[:PRESENTED_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               cr.tdocNumber AS crNumber,
               cr.title AS crTitle,
               sec.sectionId AS sectionId,
               sec.sectionTitle AS sectionTitle
        ORDER BY sec.sectionId, m.meetingNumberInt DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_agreement_section_chain(tx, meetings):
    """Q14: Agreement→CR→Section 3-hop 체인 (Engineer 보고서용)."""
    result = tx.run("""
        MATCH (a:Agreement)-[:HAS_DISPOSITION]->(:DecisionDisposition {dispositionCode: 'agreed', evidenceStatus: 'source_verified'})-[:DISPOSITION_TARGET]->(cr:Tdoc)-[:MODIFIES_SECTION]->(sec:Section),
              (a)-[:MADE_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
               a.resolutionId AS resolutionId,
               a.content AS content,
               a.hasFFS AS hasFFS,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
               cr.tdocNumber AS crNumber,
               sec.sectionId AS sectionId,
               sec.sectionTitle AS sectionTitle
        ORDER BY sec.sectionId, m.meetingNumberInt DESC
    """, meetings=meetings)
    return [dict(r) for r in result]


def fetch_tr_impact_summary(tx):
    """Q15: Phase-5 TR→Spec 연구 영향 요약 (Engineer/Strategy용)."""
    result = tx.run("""
        MATCH (tr:TechnicalReport)-[:HAS_TR_IMPACT]->(ti:TRImpact{evidenceStatus: 'source_verified'})-[:IMPACTS_SPEC]->(s:Spec)
        WHERE s.specNumber IN ['38.211','38.212','38.213','38.214','38.215',
                                '38.201','38.202','38.291']
        RETURN tr.trNumber AS trNumber, tr.trTitle AS trTitle,
               tr.trStatus AS trStatus,
               ti.impactType AS impactType,
               ti.impactDescription AS impactDescription,
               s.specNumber AS specNumber
        ORDER BY s.specNumber, tr.trNumber
    """)
    return [dict(r) for r in result]


# ═══════════════════════════════════════════════════════════════
#  2. 데이터 추출 (extract_all)
# ═══════════════════════════════════════════════════════════════

def extract_all(count=10, persona="strategy"):
    """Neo4j에서 모든 데이터 추출.

    Args:
        count: 분석 대상 미팅 수
        persona: "strategy"|"manager"|"engineer"|"all"
    """
    if type(count) is not int or count <= 0:
        raise ValueError("분석 대상 미팅 수는 양의 정수여야 합니다.")
    if persona not in {"strategy", "manager", "engineer", "all"}:
        raise ValueError("지원하는 보고서 유형을 선택하세요.")
    needs_cr = persona in ("engineer", "all")
    needs_tr = persona in ("strategy", "engineer", "all")

    driver = get_driver()
    data = {}
    try:
        with driver.session() as session:
            # Q0: 대상 미팅
            meetings_info = session.execute_read(fetch_target_meetings, count)
            meeting_numbers = [m["meetingNumber"] for m in meetings_info]
            if not meeting_numbers:
                raise ValueError("분석할 RAN1 회의가 없습니다. 데이터 구축 범위를 확인하세요.")
            data["meetings"] = meetings_info
            data["meetingNumbers"] = meeting_numbers
            print(f"  대상 미팅 {len(meeting_numbers)}개: {', '.join(meeting_numbers)}")

            # Q1~Q11: 공통 데이터 (모든 페르소나 공유)
            print("  Q1: 미팅별 개요...", end=" ", flush=True)
            data["overview"] = session.execute_read(fetch_meeting_overview, meeting_numbers)
            print(f"{len(data['overview'])}건")

            print("  Q2: 도메인별 Resolution...", end=" ", flush=True)
            data["domainRaw"] = session.execute_read(fetch_domain_resolutions, meeting_numbers)
            print(f"{len(data['domainRaw'])}건")

            print("  Q3: 회사별 Tdoc...", end=" ", flush=True)
            data["companyTdocs"] = session.execute_read(fetch_company_tdocs, meeting_numbers)
            print(f"{len(data['companyTdocs'])}건")

            print("  Q4: 회사별 참조 Tdoc 지표...", end=" ", flush=True)
            data["companyReflections"] = session.execute_read(fetch_company_reflections, meeting_numbers)
            print(f"{len(data['companyReflections'])}건")

            print("  Q5: FL/Moderator...", end=" ", flush=True)
            data["moderator"] = session.execute_read(fetch_moderator_trend, meeting_numbers)
            print(f"{len(data['moderator'])}건")

            print("  Q6: Spec 언급...", end=" ", flush=True)
            data["specMentionsRaw"] = session.execute_read(fetch_spec_mentions, meeting_numbers)
            print(f"{len(data['specMentionsRaw'])}건")

            print("  Q7: FFS 수렴...", end=" ", flush=True)
            data["ffsTrend"] = session.execute_read(fetch_ffs_trend, meeting_numbers)
            print(f"{len(data['ffsTrend'])}건")

            print("  Q8: Release 분류...", end=" ", flush=True)
            data["releaseTrend"] = session.execute_read(fetch_release_trend, meeting_numbers)
            print(f"{len(data['releaseTrend'])}건")

            print("  Q9: 회사×도메인...", end=" ", flush=True)
            data["companyDomainRaw"] = session.execute_read(fetch_company_domain, meeting_numbers)
            print(f"{len(data['companyDomainRaw'])}건")

            print("  Q10: Tdoc 유형...", end=" ", flush=True)
            data["tdocTypeRaw"] = session.execute_read(fetch_tdoc_types, meeting_numbers)
            print(f"{len(data['tdocTypeRaw'])}건")

            print("  Q11: FFS 도메인별...", end=" ", flush=True)
            data["ffsDomainRaw"] = session.execute_read(fetch_ffs_by_domain, meeting_numbers)
            print(f"{len(data['ffsDomainRaw'])}건")

            # Q12: Agreement 상세 (전 페르소나 공통 — 콘텐츠 재분류용)
            print("  Q12: Agreement 상세...", end=" ", flush=True)
            data["agreementDetails"] = session.execute_read(
                fetch_agreement_details, meeting_numbers)
            print(f"{len(data['agreementDetails'])}건")

            if needs_cr:
                print("  Q13: CR→Section 매핑...", end=" ", flush=True)
                data["crSectionRaw"] = session.execute_read(
                    fetch_cr_section_mapping, meeting_numbers)
                print(f"{len(data['crSectionRaw'])}건")

                print("  Q14: Agreement→Section 체인...", end=" ", flush=True)
                data["agrSectionChain"] = session.execute_read(
                    fetch_agreement_section_chain, meeting_numbers)
                print(f"{len(data['agrSectionChain'])}건")

            # Q15: Phase-5 TR→Spec 영향 (Strategy/Engineer용)
            if needs_tr:
                print("  Q15: TR→Spec 영향...", end=" ", flush=True)
                data["trImpactSummary"] = session.execute_read(
                    fetch_tr_impact_summary)
                print(f"{len(data['trImpactSummary'])}건")

    finally:
        driver.close()
    return data


# ═══════════════════════════════════════════════════════════════
#  3. Python 집계 함수
# ═══════════════════════════════════════════════════════════════

def aggregate_domain_matrix(domain_raw, meeting_numbers):
    """도메인x미팅 매트릭스 생성.
    v4.5: "기타" → content 기반 재분류 fallback (domain_synonyms ts_terms).
    Returns: {domain: {mn: {"agr": N, "con": N}}}
    """
    matrix = defaultdict(lambda: defaultdict(lambda: {"agr": 0, "con": 0}))
    for row in domain_raw:
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        mn = row["mn"]
        matrix[domain][mn]["agr"] += row["agrCount"]
        matrix[domain][mn]["con"] += row["conCount"]
    return dict(matrix)


def aggregate_release_matrix(release_trend, meeting_numbers):
    """Release x 미팅 매트릭스.
    Returns: {release: {mn: agrCount}}
    """
    matrix = defaultdict(lambda: defaultdict(int))
    for row in release_trend:
        matrix[row["release"]][row["mn"]] += row["agrCount"]
    return dict(matrix)


def aggregate_top_companies(company_tdocs, meeting_numbers, top_n=10):
    """Top N 회사별 미팅별 Tdoc 건수.
    Returns: [(company, {mn: tdocCount}, total)]
    """
    # 회사별 합계
    company_totals = defaultdict(int)
    company_by_meeting = defaultdict(lambda: defaultdict(int))
    for row in company_tdocs:
        company_totals[row["company"]] += row["tdocCount"]
        company_by_meeting[row["company"]][row["mn"]] += row["tdocCount"]

    # Top N 선택
    top = sorted(company_totals.items(), key=lambda x: x[1], reverse=True)[:top_n]
    return [(c, dict(company_by_meeting[c]), total) for c, total in top]


def aggregate_company_reflections(company_reflections, meeting_numbers, top_n=10):
    """Top N 회사별 제출 100건당 Agreement 참조 Tdoc 수 집계.
    Returns: [(company, {mn: {"total": N, "reflected": N, "rate": F}}, avg_rate)]
    """
    # 회사별 전체 합산
    agg = defaultdict(lambda: defaultdict(lambda: {"total": 0, "reflected": 0}))
    for row in company_reflections:
        c = row["company"]
        mn = row["mn"]
        agg[c][mn]["total"] += row["totalTdocs"]
        agg[c][mn]["reflected"] += row["reflectedTdocs"]

    # 합계 기준 Top N
    totals = {}
    for c, meetings in agg.items():
        t = sum(v["total"] for v in meetings.values())
        r = sum(v["reflected"] for v in meetings.values())
        totals[c] = (t, r, r / t * 100 if t > 0 else 0)

    top = sorted(totals.items(), key=lambda x: x[1][0], reverse=True)[:top_n]

    result = []
    for c, (t, r, rate) in top:
        by_mn = {}
        for mn, v in agg[c].items():
            rt = v["reflected"] / v["total"] * 100 if v["total"] > 0 else 0
            by_mn[mn] = {"total": v["total"], "reflected": v["reflected"], "rate": rt}
        result.append((c, by_mn, rate))
    return result


def aggregate_moderator(moderator_data, meeting_numbers, top_n=10):
    """FL/Moderator 점유율 집계.
    Returns: [(company, {mn: cnt}, total)]
    """
    company_totals = defaultdict(int)
    company_by_meeting = defaultdict(lambda: defaultdict(int))
    for row in moderator_data:
        company_totals[row["company"]] += row["cnt"]
        company_by_meeting[row["company"]][row["mn"]] += row["cnt"]

    top = sorted(company_totals.items(), key=lambda x: x[1], reverse=True)[:top_n]
    return [(c, dict(company_by_meeting[c]), total) for c, total in top]


def aggregate_spec_mentions(spec_raw, meeting_numbers):
    """Agreement content에서 spec 번호 추출 후 미팅별 집계.
    Returns: {specNumber: {mn: count}}
    """
    spec_re = re.compile(r'(?<![\w.])38\.\d{3}(?:-\d+)?(?![\w.]|-\d)')
    matrix = defaultdict(lambda: defaultdict(int))
    for row in spec_raw:
        content = row.get("content") or ""
        mn = row["mn"]
        specs = set(spec_re.findall(content))  # 동일 Agreement 내 중복 제거
        for spec in specs:
            matrix[spec][mn] += 1
    return dict(matrix)


def compute_growth_rate(values_by_meeting, meeting_numbers):
    """미팅 순서대로 (oldest→latest) 성장률 계산.
    meeting_numbers는 DESC 정렬 (최신 우선) → 역순으로 oldest/latest 결정.
    Returns: (rate_str, oldest_val, latest_val, peak_mn, peak_val)
    """
    # oldest = 마지막 미팅, latest = 첫 미팅
    oldest_mn = meeting_numbers[-1]
    latest_mn = meeting_numbers[0]
    oldest_val = values_by_meeting.get(oldest_mn, 0)
    latest_val = values_by_meeting.get(latest_mn, 0)

    # 피크 미팅 + 피크 값
    non_zero = {mn: v for mn, v in values_by_meeting.items() if v > 0}
    if non_zero:
        peak_mn = max(non_zero, key=non_zero.get)
        peak_val = non_zero[peak_mn]
    else:
        peak_mn, peak_val = None, 0

    if oldest_val == 0:
        if latest_val > 0:
            return ("신규", oldest_val, latest_val, peak_mn, peak_val)
        return ("-", oldest_val, latest_val, peak_mn, peak_val)

    rate = (latest_val - oldest_val) / oldest_val * 100
    if rate > 0:
        return (f"+{rate:.0f}%", oldest_val, latest_val, peak_mn, peak_val)
    elif rate < 0:
        return (f"{rate:.0f}%", oldest_val, latest_val, peak_mn, peak_val)
    return ("0%", oldest_val, latest_val, peak_mn, peak_val)


def compute_ffs_ratio(ffs_trend):
    """FFS 비율 추이 계산.
    Returns: [{mn, totalAgr, ffsCount, ffsRatio}]
    """
    result = []
    for row in ffs_trend:
        total = row["totalAgr"]
        ffs = row["ffsCount"]
        ratio = ffs / total * 100 if total > 0 else None
        result.append({
            "mn": row["mn"],
            "totalAgr": total,
            "ffsCount": ffs,
            "ffsRatio": ratio,
        })
    return result


def aggregate_company_domain(company_domain_raw, meeting_numbers, top_n=5):
    """회사×도메인 교차 매트릭스 생성.
    Returns: [(company, {domain: tdocCount}, total)]  — Top N 회사
    """
    # 회사별 도메인별 합산 (전 미팅 통합)
    company_domain = defaultdict(lambda: defaultdict(int))
    company_totals = defaultdict(int)
    for row in company_domain_raw:
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        c = row["company"]
        company_domain[c][domain] += row["tdocCount"]
        company_totals[c] += row["tdocCount"]

    top = sorted(company_totals.items(), key=lambda x: x[1], reverse=True)[:top_n]
    return [(c, dict(company_domain[c]), total) for c, total in top]


def aggregate_tdoc_types(tdoc_type_raw, meeting_numbers):
    """Tdoc 유형별 미팅별 분포.
    Returns: {tdocType: {mn: count}}
    """
    matrix = defaultdict(lambda: defaultdict(int))
    for row in tdoc_type_raw:
        ttype = row["tdocType"] or "unknown"
        matrix[ttype][row["mn"]] += row["cnt"]
    return dict(matrix)


def aggregate_ffs_domain(ffs_domain_raw, meeting_numbers):
    """도메인별 FFS Agreement 분포.
    Returns: {domain: {mn: ffsCount}}
    """
    matrix = defaultdict(lambda: defaultdict(int))
    for row in ffs_domain_raw:
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        matrix[domain][row["mn"]] += row["ffsCount"]
    return dict(matrix)


def compute_ffs_convergence(domain_matrix, ffs_domain_matrix, meeting_numbers):
    """도메인별 FFS/Agreement 비율 추이 (수렴 속도 지표).
    Returns: {domain: {"by_meeting": {mn: ratio%}, "avg": float, "trend": str}}
    """
    result = {}
    for domain in domain_matrix:
        ratios = {}
        for mn in meeting_numbers:
            agr = domain_matrix[domain].get(mn, {}).get("agr", 0)
            ffs = ffs_domain_matrix.get(domain, {}).get(mn, 0)
            ratios[mn] = round(ffs / agr * 100, 1) if agr > 0 else None
        observed = [ratio for ratio in ratios.values() if ratio is not None]
        avg = sum(observed) / len(observed) if observed else None
        # 추이 계산 (oldest → latest)
        oldest_ratio = ratios.get(meeting_numbers[-1], 0)
        latest_ratio = ratios.get(meeting_numbers[0], 0)
        if oldest_ratio is None or latest_ratio is None:
            trend = "판정자료없음"
        elif oldest_ratio > 0 and latest_ratio < oldest_ratio:
            trend = "수렴"
        elif latest_ratio > oldest_ratio:
            trend = "발산"
        else:
            trend = "유지"
        result[domain] = {"by_meeting": ratios, "avg": round(avg, 1) if avg is not None else None, "trend": trend}
    return result


def compute_domain_volatility(domain_matrix, meeting_numbers):
    """도메인별 변동성 (변동계수 CV%) 계산.
    Returns: {domain: {"stdev": float, "mean": float, "cv": float}}
    """
    result = {}
    for domain in domain_matrix:
        vals = [domain_matrix[domain].get(mn, {}).get("agr", 0) for mn in meeting_numbers]
        mean = statistics.mean(vals) if vals else 0
        stdev = statistics.stdev(vals) if len(vals) > 1 else 0
        cv = stdev / mean * 100 if mean > 0 else 0
        result[domain] = {"stdev": round(stdev, 1), "mean": round(mean, 1), "cv": round(cv, 1)}
    return result


def classify_maturity(domain, growth_rate_str, cv, ffs_avg, ffs_trend):
    """성장률·활동 변동·FFS 비율에 규칙을 적용한 단계 분류.
    Returns: ("성장기"|"안정기"|"전환기", reason_str)
    """
    # 성장률 파싱
    is_new = growth_rate_str == "신규"
    rate_pct = 0
    if not is_new and growth_rate_str not in ("-", "0%"):
        try:
            rate_pct = float(growth_rate_str.replace("%", "").replace("+", ""))
        except ValueError:
            pass

    # 전환기: -100% 또는 최근 0건
    if growth_rate_str == "-100%" or (rate_pct <= -80):
        return ("전환기", "선택 범위의 활동 급감")

    # 성장기: 신규 도메인 OR 높은 성장률 + 높은 변동성
    if is_new or (rate_pct > 50 and cv > 80):
        return ("성장기", "신규/고성장+고변동")

    # 성장기: 높은 성장률
    if rate_pct > 100:
        return ("성장기", f"+{rate_pct:.0f}% 급성장")

    # 안정기: FFS 수렴 + 중간 변동성
    if ffs_trend == "수렴" and cv < 60:
        return ("안정기", "FFS 수렴+안정적 활동")

    # 안정기: 성장률 ±50% 이내 + 중간 변동성
    if -50 <= rate_pct <= 50 and cv < 80:
        return ("안정기", "안정적 활동량")

    # 전환기: 감소 추세
    if rate_pct < -50:
        return ("전환기", "활동 감소 추세")

    # 성장기: 고변동성 (나머지)
    if cv > 100:
        return ("성장기", "초기 탐색/고변동")

    return ("안정기", "해당 없음")


def compute_maturity_table(domain_matrix, meeting_numbers, volatility,
                           ffs_convergence):
    """모든 도메인의 성숙도를 자동 분류하여 테이블 데이터 생성.
    Returns: [{"domain", "phase", "reason", "total", "growth", "cv", "ffs_avg", "ffs_trend"}]
    """
    rows = []
    for domain in domain_matrix:
        vals = {mn: domain_matrix[domain].get(mn, {}).get("agr", 0)
                for mn in meeting_numbers}
        rate_str, oldest, latest, peak_mn, peak_val = compute_growth_rate(
            vals, meeting_numbers)
        total = sum(vals.values())

        cv = volatility[domain]["cv"] if domain in volatility else 0
        fc = ffs_convergence.get(domain, {})
        ffs_avg = fc.get("avg", 0)
        ffs_trend = fc.get("trend", "?")

        phase, reason = classify_maturity(domain, rate_str, cv, ffs_avg, ffs_trend)
        rows.append({
            "domain": domain,
            "phase": phase,
            "reason": reason,
            "total": total,
            "growth": rate_str,
            "cv": cv,
            "ffs_avg": ffs_avg,
            "ffs_trend": ffs_trend,
        })
    rows.sort(key=lambda x: x["total"], reverse=True)
    return rows


def compute_domain_correlation(domain_matrix, meeting_numbers, min_total=20,
                               min_nonzero=5):
    """도메인 간 시계열 상관관계 (피어슨) 계산.
    건수가 min_total 이상이고, 0이 아닌 데이터 포인트가 min_nonzero 이상인 도메인만 대상.

    v4.1: min_nonzero 필터 추가 — 신규 도메인(데이터 포인트 2~3개)의
    통계적으로 무의미한 r=1.00 상관관계 방지.
    Returns: [{"d1", "d2", "corr"}] — |corr|>0.5 인 쌍만, 절대값 내림차순
    """
    # 대상 도메인 필터
    domains = []
    series = {}
    for domain in domain_matrix:
        vals = [domain_matrix[domain].get(mn, {}).get("agr", 0)
                for mn in meeting_numbers]
        total = sum(vals)
        nonzero = sum(1 for v in vals if v > 0)
        if total >= min_total and nonzero >= min_nonzero:
            domains.append(domain)
            series[domain] = vals

    if len(domains) < 2:
        return []

    results = []
    for i in range(len(domains)):
        for j in range(i + 1, len(domains)):
            d1, d2 = domains[i], domains[j]
            x, y = series[d1], series[d2]
            # 피어슨 상관계수 수동 계산 (statistics 모듈에 correlation 없을 수 있음)
            n = len(x)
            mean_x = sum(x) / n
            mean_y = sum(y) / n
            cov = sum((x[k] - mean_x) * (y[k] - mean_y) for k in range(n))
            var_x = sum((x[k] - mean_x) ** 2 for k in range(n))
            var_y = sum((y[k] - mean_y) ** 2 for k in range(n))
            denom = (var_x * var_y) ** 0.5
            if denom == 0:
                continue
            corr = cov / denom
            if abs(corr) > 0.5:
                results.append({"d1": d1, "d2": d2, "corr": round(corr, 2)})

    results.sort(key=lambda x: abs(x["corr"]), reverse=True)
    return results


def compute_company_hhi(company_domain_raw, domain_matrix, meeting_numbers):
    """도메인별 회사 집중도 (HHI: Herfindahl-Hirschman Index) 계산.
    HHI = Σ(회사별 Tdoc 집계 비중²) × 10000. 10000은 한 회사에 집중된 상태입니다.
    전체 회사를 대상으로 계산 (Top N 필터 미적용).
    Returns: [{"domain", "hhi", "top_company", "top_share", "n_companies"}]
    """
    # Q9 raw 데이터에서 도메인별 전체 회사 합산
    domain_company_counts = defaultdict(lambda: defaultdict(int))
    for row in company_domain_raw:
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        domain_company_counts[domain][row["company"]] += row["tdocCount"]

    results = []
    for domain in sorted(domain_matrix.keys()):
        # domain_matrix에서 Agreement 0건인 도메인은 HHI 무의미 → 건너뜀
        dm = domain_matrix.get(domain, {})
        agr_total = sum(v["agr"] for v in dm.values() if isinstance(v, dict))
        if agr_total == 0:
            continue
        companies = domain_company_counts.get(domain, {})
        total = sum(companies.values())
        if total < 10:
            continue

        shares = [(c, cnt / total) for c, cnt in companies.items()]
        hhi = sum(s ** 2 for _, s in shares) * 10000
        top_c, top_share = max(shares, key=lambda x: x[1]) if shares else ("", 0)

        results.append({
            "domain": domain,
            "hhi": round(hhi),
            "top_company": top_c,
            "top_share": round(top_share * 100, 1),
            "n_companies": len(companies),
        })
    results.sort(key=lambda x: x["hhi"], reverse=True)
    return results


def aggregate_misc_breakdown(domain_raw, meeting_numbers):
    """'기타'로 분류되는 Agenda Item의 세부 항목별 실제 Agreement 건수.
    v4.5: content 기반 재분류와 일관된 "기타" 판별.
    Returns: [(label, agr_count)]
    """
    # 서브 항목별 라벨 매핑
    _MISC_LABELS = {
        "XR (Extended Reality)": lambda ai: (
            ai.startswith("9.11") and not ai.startswith("9.11.4") and not ai.startswith("9.11.5")
        ),
        "IAB": lambda ai: ai.startswith("8.10"),
        "DSS": lambda ai: ai.startswith("8.13"),
        "Multicast/Broadcast": lambda ai: ai.startswith("8.12"),
        "IoT / NB-IoT": lambda ai: ai.startswith("8.7.2") or ai.startswith("8.9"),
        "Channel Model": lambda ai: ai.startswith("8.7") and not ai.startswith("8.7.2"),
        "UE Features": lambda ai: ai.startswith("9.9"),
        "Multi-carrier": lambda ai: ai.startswith("9.10"),
    }

    sub_counts = defaultdict(int)
    for row in domain_raw:
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        if domain != "기타":
            continue
        ai = row["agendaNumber"]
        matched = False
        for label, matcher in _MISC_LABELS.items():
            if matcher(ai):
                sub_counts[label] += row["agrCount"]
                matched = True
                break
        if not matched:
            sub_counts["기타(미분류)"] += row["agrCount"]
    return sorted(sub_counts.items(), key=lambda x: x[1], reverse=True)


# ── Manager/Engineer 전용 집계 함수 ──

def aggregate_agreements_by_domain(agreement_details, meeting_numbers):
    """도메인별 주요 Agreement 그룹핑.
    Returns: {domain: [{mn, resolutionId, snippet, hasFFS, refTdocs, agendaNumber}]}
    """
    result = defaultdict(list)
    for row in agreement_details:
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        content = row.get("content") or ""
        snippet = content[:500] + "..." if len(content) > 500 else content
        result[domain].append({
            "mn": row["mn"],
            "resolutionId": row["resolutionId"],
            "snippet": snippet,
            "hasFFS": row.get("hasFFS") or bool(re.search(r'\bFFS\b', content)),
            "refTdocs": row.get("refTdocs", []),
            "agendaNumber": row["agendaNumber"],
        })
    return dict(result)


def aggregate_ffs_details(agreement_details, meeting_numbers):
    """FFS Agreement 상세 목록 (Manager용).
    Returns: {domain: [{mn, resolutionId, snippet}]}
    """
    all_mns = set(meeting_numbers)
    result = defaultdict(list)
    for row in agreement_details:
        if row["mn"] not in all_mns:
            continue
        content = row.get("content") or ""
        is_ffs = row.get("hasFFS") or bool(re.search(r'\bFFS\b', content))
        if not is_ffs:
            continue
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        snippet = content[:500] + "..." if len(content) > 500 else content
        result[domain].append({
            "mn": row["mn"],
            "resolutionId": row["resolutionId"],
            "snippet": snippet,
        })
    return dict(result)


def aggregate_spec_section_changes(cr_section_data, agr_section_chain,
                                   meeting_numbers):
    """Spec별 Section별 변경 사항 집계 (Engineer용).
    Returns: {specNumber: {sectionId: {
        "sectionTitle": str,
        "agreements": [{mn, resolutionId, snippet, hasFFS, crNumber}],
        "crs": [{mn, crNumber, crTitle}]
    }}}
    """
    all_mns = set(meeting_numbers)
    result = defaultdict(lambda: defaultdict(lambda: {
        "sectionTitle": "",
        "agreements": [],
        "crs": [],
    }))

    # Q14: Agreement→CR→Section
    for row in agr_section_chain:
        if row["mn"] not in all_mns:
            continue
        sid = row.get("sectionId") or ""
        spec = sid.split("-")[0] if "-" in sid else ""
        if not spec:
            continue
        entry = result[spec][sid]
        entry["sectionTitle"] = row.get("sectionTitle") or ""
        content = row.get("content") or ""
        snippet = content[:500] + "..." if len(content) > 500 else content
        entry["agreements"].append({
            "mn": row["mn"],
            "resolutionId": row["resolutionId"],
            "snippet": snippet,
            "hasFFS": row.get("hasFFS") or bool(re.search(r'\bFFS\b', content)),
            "crNumber": row.get("crNumber", ""),
        })

    # Q13: CR→Section (Agreement 없는 CR도 포함)
    for row in cr_section_data:
        if row["mn"] not in all_mns:
            continue
        sid = row.get("sectionId") or ""
        spec = sid.split("-")[0] if "-" in sid else ""
        if not spec:
            continue
        entry = result[spec][sid]
        entry["sectionTitle"] = row.get("sectionTitle") or ""
        entry["crs"].append({
            "mn": row["mn"],
            "crNumber": row["crNumber"],
            "crTitle": row.get("crTitle") or "",
        })

    # 중복 제거
    for spec in result:
        for sid in result[spec]:
            seen = set()
            unique = []
            for a in result[spec][sid]["agreements"]:
                if a["resolutionId"] not in seen:
                    seen.add(a["resolutionId"])
                    unique.append(a)
            result[spec][sid]["agreements"] = unique

            seen_cr = set()
            unique_cr = []
            for c in result[spec][sid]["crs"]:
                if c["crNumber"] not in seen_cr:
                    seen_cr.add(c["crNumber"])
                    unique_cr.append(c)
            result[spec][sid]["crs"] = unique_cr

    return dict(result)


def compute_spec_domain_matrix(agreement_details, meeting_numbers):
    """Spec별 도메인별 Agreement 건수 매트릭스 (Engineer용).
    Returns: {specNumber: {domain: count}}
    """
    spec_re = re.compile(r'(?<![\w.])38\.\d{3}(?:-\d+)?(?![\w.]|-\d)')
    result = defaultdict(lambda: defaultdict(int))
    for row in agreement_details:
        content = row.get("content") or ""
        domain = _classify_with_fallback(row["agendaNumber"], row["mn"])
        specs = set(spec_re.findall(content))
        for spec in specs:
            result[spec][domain] += 1
    return dict(result)


# ───────────────────────────────────────────────────────────────
#  3-b. LLM 입력용 샘플링 함수
# ───────────────────────────────────────────────────────────────

def _sample_domain_agreements(agr_by_domain, domain, n=10):
    """도메인별 대표 Agreement 샘플 추출 (LLM 입력용).

    선택 기준: 최신 미팅 우선 3건 + FFS 포함 2건 + 나머지 랜덤.
    Returns: [{mn, resolutionId, snippet, hasFFS, agendaNumber}]
    """
    items = agr_by_domain.get(domain, [])
    if not items or n <= 0:
        return []
    if len(items) <= n:
        return items

    selected = []
    selected_ids = set()

    # 최신 미팅 우선 3건
    def meeting_key(item):
        match = re.search(r"#(\d+)([A-Za-z]*)", item["mn"])
        return (int(match[1]), match[2].casefold()) if match else (-1, item["mn"])

    sorted_by_mn = sorted(items, key=meeting_key, reverse=True)
    for item in sorted_by_mn:
        if item["resolutionId"] not in selected_ids:
            selected.append(item)
            selected_ids.add(item["resolutionId"])
        if len(selected) >= min(3, n):
            break

    # FFS 포함 우선 2건
    ffs_items = [x for x in items if x.get("hasFFS") and x["resolutionId"] not in selected_ids]
    for item in ffs_items[:min(2, n - len(selected))]:
        selected.append(item)
        selected_ids.add(item["resolutionId"])

    # 나머지 랜덤 채우기
    remaining = [x for x in items if x["resolutionId"] not in selected_ids]
    import random
    random.Random(42).shuffle(remaining)
    for item in remaining:
        if len(selected) >= n:
            break
        selected.append(item)

    return selected


def _sample_spec_changes(spec_section_data, spec, n=10):
    """Spec별 주요 변경사항 샘플 추출 (LLM 입력용).

    변경이 집중된 섹션 우선 + Agreement 원문 포함.
    Returns: [{sectionId, sectionTitle, agreements: [...], crs: [...]}]
    """
    sections = spec_section_data.get(spec, {})
    if not sections:
        return []

    # 활성 섹션만 (Agreement 또는 CR이 있는)
    active = []
    for sid, sdata in sections.items():
        total = len(sdata.get("agreements", [])) + len(sdata.get("crs", []))
        if total > 0:
            active.append((sid, sdata, total))

    # 변경량 내림차순 정렬
    active.sort(key=lambda x: x[2], reverse=True)

    result = []
    for sid, sdata, _ in active[:n]:
        result.append({
            "sectionId": sid,
            "sectionTitle": sdata.get("sectionTitle", ""),
            "agreements": sdata.get("agreements", [])[:5],  # 섹션당 최대 5건
            "crs": sdata.get("crs", [])[:5],
        })

    return result


# ───────────────────────────────────────────────────────────────
#  3-c. VectorDB 컨텍스트 수집 함수
# ───────────────────────────────────────────────────────────────

def _get_domain_query(domain: str) -> str:
    """도메인명 → VectorDB 검색 쿼리 (영어 키워드)."""
    return _DOMAIN_EN_KEYWORDS.get(domain, domain)


#: 결과를 가져온 컬렉션 → specNumber 결과의 출처 태그 종류. 라벨 문구로 정하면 "다중TRP" 같은 도메인명이 TR 로 찍힌다.
_SPEC_TAG_BY_COLLECTION = {"ran1_ts_sections": "TS", "ran1_cr_chunks": "CR", "ran1_tr_sections": "TR"}


def _format_vdb_results(results: list[dict], label: str, max_chars: int = 3000, *, collection: str) -> str:
    """VectorDB 검색 결과를 LLM 프롬프트용 텍스트로 포맷. `collection` 은 결과를 가져온 컬렉션 키다.

    v4.1: 출처 태그를 [VDB-TS:38.214-5.1] 형태로 명확화하여
    LLM이 보고서에서 인용 시 출처를 그대로 사용할 수 있도록 함.
    """
    if not results:
        return ""
    lines = [f"  [{label}]"]
    budget = max_chars
    for r in results:
        meta = r.get("metadata", {})
        source = meta.get("specNumber", meta.get("tdocNumber", ""))
        section = meta.get("sectionNumber", meta.get("sectionTitle", ""))
        # 출처 태그: [VDB-TS:38.214-5.1] / [VDB-TDoc:R1-2505213] 등
        if meta.get("trNumber"):
            source = meta["trNumber"]
            src_tag = f"[VDB-TR:{source}-{section}]" if section else f"[VDB-TR:{source}]"
        elif meta.get("specNumber"):
            coll_tag = _SPEC_TAG_BY_COLLECTION.get(collection, "")
            if not coll_tag:
                raise ValueError(f"specNumber 결과의 출처 태그를 정할 수 없는 컬렉션: {collection!r}")
            src_tag = f"[VDB-{coll_tag}:{source}-{section}]" if section else f"[VDB-{coll_tag}:{source}]"
        elif meta.get("tdocNumber"):
            src_tag = f"[VDB-TDoc:{source}]"
        else:
            # 메타데이터 부재 시에도 정규 형식 유지 시도
            if section:
                src_tag = f"[VDB-TDoc:{source}-{section}]" if source else f"[VDB-TDoc:{section}]"
            elif source:
                src_tag = f"[VDB-TDoc:{source}]"
            else:
                src_tag = "[VDB-TDoc:unknown]"
        header = f"    {src_tag} (score={r['score']:.2f})"
        text = r["text"].replace("\n", " ").strip()
        entry = f"{header}\n    {text}"
        if len(entry) > budget:
            entry = entry[:budget] + "..."
        lines.append(entry)
        budget -= len(entry)
        if budget <= 0:
            break
    return "\n".join(lines)


def _fetch_vdb_parallel(vdb: VectorDBClient, queries: list[dict],
                        max_workers: int = 5) -> dict[str, list[dict]]:
    """VDB 검색을 병렬 실행.

    Args:
        queries: [{"key": str, "collection": str, "query": str,
                   "limit": int, "filters": dict|None}]
    Returns:
        {key: [results]}
    """
    if not queries:
        return {}

    results = {}

    def _search(q):
        return q["key"], vdb.search(
            q["collection"], q["query"],
            limit=q.get("limit", 2),
            filters=q.get("filters"),
        )

    with ThreadPoolExecutor(max_workers=min(max_workers, len(queries))) as executor:
        futures = {}
        for q in queries:
            futures[executor.submit(_search, q)] = q["key"]
        for future in as_completed(futures):
            key, res = future.result()
            results[key] = res

    return results


def _fetch_vdb_strategy(vdb: VectorDBClient, aggregated: dict,
                        meeting_numbers: list[str]) -> str:
    """Strategy 보고서용 VectorDB 컨텍스트 수집 (병렬).

    - 성장 도메인 Top5 → ts_sections (Spec 조문)
    - 하락 도메인 Top3 → tr_sections (TR 연구결과)
    - Rel-20 전환 맥락 → tdoc_chunks
    출력: ~12,000 chars (~3,000 tokens)
    """
    maturity_rows = aggregated.get("maturityTable", [])
    if not maturity_rows:
        return ""

    queries = []
    labels = {}  # key → label

    # 성장 도메인 → TS Spec 조문
    growth_domains = [r for r in maturity_rows if "성장" in r.get("phase", "")]
    for row in growth_domains[:5]:
        domain = row["domain"]
        key = f"ts_{domain}"
        queries.append({"key": key, "collection": "ran1_ts_sections",
                        "query": _get_domain_query(domain), "limit": 3})
        labels[key] = f"TS 조문: {domain}"

    # 하락 도메인 → TR 연구결과
    decline_domains = [r for r in maturity_rows
                       if r.get("growth", "").startswith("-") and r["total"] > 0]
    decline_domains.sort(key=lambda r: r["total"], reverse=True)
    for row in decline_domains[:3]:
        domain = row["domain"]
        key = f"tr_{domain}"
        queries.append({"key": key, "collection": "ran1_tr_sections",
                        "query": _get_domain_query(domain), "limit": 3})
        labels[key] = f"TR 연구: {domain}"

    # Rel-20 전환 맥락 → TDoc 원문
    queries.append({"key": "rel20", "collection": "ran1_tdoc_chunks",
                    "query": "Release 20 new work item scope physical layer", "limit": 5})
    labels["rel20"] = "Rel-20 WI 맥락"

    # 병렬 실행
    parallel_results = _fetch_vdb_parallel(vdb, queries)

    # 결과 조합 (쿼리 순서 유지)
    blocks = []
    for q in queries:
        results = parallel_results.get(q["key"], [])
        block = _format_vdb_results(results, labels[q["key"]], collection=q["collection"])
        if block:
            blocks.append(block)

    return "\n\n".join(blocks) if blocks else ""


def _fetch_vdb_manager(vdb: VectorDBClient, aggregated: dict,
                       meeting_numbers: list[str]) -> str:
    """Manager 보고서용 VectorDB 컨텍스트 수집 (병렬).

    - 활성 도메인 Top8 → tdoc_chunks (최근 미팅 TDoc 원문)
    - FFS 도메인 Top5 → cr_chunks (CR 변경 상세)
    출력: ~10,000 chars (~2,500 tokens)
    """
    agr_by_domain = aggregated.get("agrByDomain", {})
    ffs_details = aggregated.get("ffsDetails", {})
    if not agr_by_domain:
        return ""

    queries = []
    labels = {}
    recent_mn = meeting_numbers[0] if meeting_numbers else None

    # 활성 도메인 Top8 → TDoc 원문
    sorted_domains = sorted(agr_by_domain, key=lambda d: len(agr_by_domain[d]), reverse=True)
    for domain in sorted_domains[:8]:
        key = f"tdoc_{domain}"
        filters = {"meetingId": recent_mn} if recent_mn else None
        queries.append({"key": key, "collection": "ran1_tdoc_chunks",
                        "query": _get_domain_query(domain), "limit": 3, "filters": filters})
        labels[key] = f"TDoc 원문: {domain}"

    # FFS 도메인 Top5 → CR 변경 상세
    ffs_sorted = sorted(ffs_details, key=lambda d: len(ffs_details[d]), reverse=True)
    for domain in ffs_sorted[:5]:
        key = f"cr_{domain}"
        queries.append({"key": key, "collection": "ran1_cr_chunks",
                        "query": _get_domain_query(domain) + " FFS further study", "limit": 3})
        labels[key] = f"CR 변경: {domain}"

    # 병렬 실행
    parallel_results = _fetch_vdb_parallel(vdb, queries)

    blocks = []
    for q in queries:
        results = parallel_results.get(q["key"], [])
        block = _format_vdb_results(results, labels[q["key"]], collection=q["collection"])
        if block:
            blocks.append(block)

    return "\n\n".join(blocks) if blocks else ""


def _fetch_vdb_engineer(vdb: VectorDBClient, aggregated: dict,
                        meeting_numbers: list[str],
                        tr_impact_data: list[dict] | None = None) -> str:
    """Engineer 보고서용 VectorDB 컨텍스트 수집 (병렬).

    - 변경 Spec Top5 → ts_sections (Spec 조문 원문, specNumber 필터)
    - 관련 CR → cr_chunks (CR 변경 상세, specNumber 필터)
    - 구현 영향 → tr_sections
    - Phase-5 KG: TR→Spec 영향 정보 (Neo4j 직접)
    출력: ~15,000 chars (~3,800 tokens)
    """
    spec_section_data = aggregated.get("specSectionChanges", {})
    if not spec_section_data:
        return ""

    queries = []
    labels = {}

    # 변경량 기준 상위 5개 Spec
    spec_scores = {}
    for spec, sections in spec_section_data.items():
        total = sum(
            len(s.get("agreements", [])) + len(s.get("crs", []))
            for s in sections.values()
        )
        spec_scores[spec] = total
    top_specs = sorted(spec_scores, key=spec_scores.get, reverse=True)[:5]

    for spec in top_specs:
        sections = spec_section_data[spec]
        active = [(sid, s, len(s.get("agreements", [])) + len(s.get("crs", [])))
                  for sid, s in sections.items()
                  if s.get("agreements") or s.get("crs")]
        active.sort(key=lambda x: x[2], reverse=True)

        for sid, sdata, _ in active[:3]:
            sec_title = sdata.get("sectionTitle", "")
            key = f"ts_{spec}_{sid}"
            queries.append({"key": key, "collection": "ran1_ts_sections",
                            "query": f"{spec} {sec_title}", "limit": 2,
                            "filters": {"specNumber": spec}})
            labels[key] = f"TS {spec} §{sec_title}"

        key = f"cr_{spec}"
        queries.append({"key": key, "collection": "ran1_cr_chunks",
                        "query": f"{spec} change modification", "limit": 3,
                        "filters": {"specNumber": spec}})
        labels[key] = f"CR 변경: {spec}"

    # 구현 영향 TR
    queries.append({"key": "tr_impl", "collection": "ran1_tr_sections",
                    "query": "implementation impact physical layer modem", "limit": 3})
    labels["tr_impl"] = "TR 구현 영향"

    # 병렬 실행
    parallel_results = _fetch_vdb_parallel(vdb, queries)

    blocks = []
    for q in queries:
        results = parallel_results.get(q["key"], [])
        block = _format_vdb_results(results, labels[q["key"]], collection=q["collection"])
        if block:
            blocks.append(block)

    # Phase-5 KG: TR→Spec 연구 영향 (Neo4j 직접, 병렬 대상 아님)
    if tr_impact_data:
        tr_lines = ["### Phase-5 KG: TR→Spec 연구 영향"]
        for row in tr_impact_data:
            desc = (row.get("impactDescription") or "")[:200]
            tr_lines.append(
                f"- {row['trNumber']} ({row['trStatus']}): "
                f"{desc} → {row['specNumber']} [{row['impactType']}]")
        blocks.append("\n".join(tr_lines))

    return "\n\n".join(blocks) if blocks else ""


# ═══════════════════════════════════════════════════════════════
#  4. LLM 합성 함수
# ═══════════════════════════════════════════════════════════════

def _strip_llm_self_titles(text):
    """LLM이 자체 생성한 ##/### 최상위 제목 및 메타 서술 제거.
    v4.6: 메타 서술 정규식 보완 — 더 다양한 패턴 커버."""
    if not text:
        return text
    lines = text.strip().split('\n')
    # 선두의 ## / ### 제목 제거 (이미 부모 섹션 제목이 있으므로)
    while lines and (lines[0].startswith('## ') or lines[0].startswith('### ')):
        lines.pop(0)
    # 선두 빈 줄 정리
    while lines and not lines[0].strip():
        lines.pop(0)
    # 메타 서술 패턴 (LLM이 자기소개/서론 문장을 생성하는 경우)
    _META_RE = re.compile(
        r'^(제공된|아래|다음|본 |이하|위 |해당|주어진).{3,80}'
        r'(분석|작성|정리|요약|살펴|제시|보고|검토|서술|기술)'
        r'(합니다|하겠습니다|드립니다|드리겠습니다|입니다)',
    )
    while lines and _META_RE.match(lines[0]):
        lines.pop(0)
        while lines and not lines[0].strip():
            lines.pop(0)
    return '\n'.join(lines)


def _validate_llm(text, acronym_dict):
    """약어·문체·형식·일부 수치 모순을 점검하고 형식을 정리합니다."""
    if not text or not isinstance(text, str):
        return text or "", []

    findings = []
    fixed = text

    # 0. 토큰 한도 절삭 감지 (_llm_call의 [TRUNCATED] 마커)
    if fixed.startswith("[TRUNCATED]"):
        fixed = fixed[len("[TRUNCATED]"):]
        findings.append(("CRITICAL", "truncation",
                         "LLM 응답이 토큰 한도에 의해 절삭됨 (finish_reason='length'). "
                         "보고서가 불완전할 수 있습니다."))

    # 0-1. 잔여 한글 자모 오염 감지 (UTF-8 절삭 부산물)
    stray_jamo = re.findall(r'[\u3131-\u3163\u314F-\u3163]', fixed)
    if stray_jamo:
        findings.append(("WARN", "stray_jamo",
                         f"잔여 한글 자모 {len(stray_jamo)}건 감지: "
                         f"{''.join(set(stray_jamo))} — UTF-8 절삭 부산물 가능성"))

    # 1. 약어 환각 검사 → returns (findings, fixed_text)
    acr_findings, fixed = _check_acronym_hallucination(fixed, acronym_dict)
    findings.extend(acr_findings)

    # 2. 경어체 혼용 검사 → returns findings (수정 없음)
    form_findings = _check_formality_mixing(fixed)
    findings.extend(form_findings)

    # 3. 수식 아티팩트 검사 → returns (findings, fixed_text)
    art_findings, fixed = _check_formula_artifacts(fixed)
    findings.extend(art_findings)

    # 4. LLM 자체 # 제목 제거 (## 이상의 최상위 제목만 — v4.1에서 ## 허용)
    if re.search(r'^#\s', fixed, re.MULTILINE):
        fixed = re.sub(r'^#\s[^\n]*\n*', '', fixed, flags=re.MULTILINE).strip()
        findings.append(("WARN", "heading_hierarchy", "LLM-generated # heading removed"))

    # 반복은 문체 검사로 알립니다. 자동 치환으로 관측 상태의 뜻을 바꾸지 않습니다.
    repetitive_endings = [
        '을 의미합니다', '을 나타냅니다', '을 보여줍니다',
        '임을 시사합니다', '을 시사합니다',
        'FFS로 남아있습니다', 'FFS가 남아있습니다',
    ]
    for ending in repetitive_endings:
        count = fixed.count(ending)
        if count >= 4:
            findings.append(("WARN", "repetition", f"'{ending}' {count}회 반복"))

    # 5c. "다음 미팅에서는" 패턴 검출 (WARN only)
    action_patterns = [
        '다음 미팅에서는 이 FFS',
        '다음 미팅에서 이 FFS',
    ]
    for pat in action_patterns:
        cnt = fixed.count(pat)
        if cnt >= 3:
            findings.append(("WARN", "domain_repetition",
                             f"'{pat[:30]}...' {cnt}회 반복 감지"))

    # 6. 극단적으로 긴 라인 수정 (LLM 마크다운 테이블 오류 방지)
    MAX_LINE_LEN = 1000
    lines = fixed.split('\n')
    truncated_any = False
    for i, line in enumerate(lines):
        if len(line) > MAX_LINE_LEN:
            if re.match(r'^\|\s*:?-', line):
                # 마크다운 테이블 separator — header에서 컬럼 수 추정하여 재구축
                if i > 0 and lines[i - 1].startswith('|'):
                    col_count = lines[i - 1].count('|') - 1
                    lines[i] = '| ' + ' | '.join([':-----'] * max(col_count, 1)) + ' |'
                else:
                    lines[i] = line[:200] + ' |'
                truncated_any = True
            elif line.startswith('|'):
                # 일반 테이블 행 — 각 셀 200자로 절삭
                cells = line.split('|')
                lines[i] = '|'.join(
                    c[:200] if len(c) > 200 else c for c in cells[:20]
                )
                if not lines[i].rstrip().endswith('|'):
                    lines[i] += ' |'
                truncated_any = True
            else:
                lines[i] = line[:MAX_LINE_LEN]
                truncated_any = True
    if truncated_any:
        fixed = '\n'.join(lines)
        findings.append(("FIX", "long_line", "극단적으로 긴 라인 절삭/정규화"))

    # 7. VDB 태그 포맷 검증 + 자동 교정 (콜론 형식도 감지)
    vdb_valid_re = re.compile(r'\[VDB-(TS|TR|CR|TDoc):[A-Za-z0-9.\-_]+\]')
    # [VDB-...] 뿐 아니라 [VDB:...], [VDB ...] 등 모든 VDB 태그 감지
    malformed_candidates = re.findall(r'\[VDB[:\-\s][^\]]*\]', fixed)
    for tag in malformed_candidates:
        if not vdb_valid_re.match(tag):
            # 쉼표/공백 → 하이픈 자동 교정 시도
            corrected = re.sub(r'[,\s]+', '-', tag)
            if vdb_valid_re.match(corrected):
                fixed = fixed.replace(tag, corrected)
                findings.append(("FIX", "vdb_format", f"VDB 태그 교정: {tag} → {corrected}"))
            else:
                findings.append(("WARN", "vdb_format", f"비정상 VDB 태그 (컬렉션 접두사 누락): {tag}"))

    # 8. maturity-growth 모순 감지
    growth_claims = re.findall(r'(성장기|안정기|전환기|쇠퇴기).*?([+-]?\d+)%', fixed)
    for phase_label, pct_str in growth_claims:
        try:
            pct_val = int(pct_str)
        except ValueError:
            continue
        if phase_label == '성장기' and pct_val < -30:
            findings.append(("WARN", "contradiction",
                             f"'{phase_label}'인데 {pct_val}% 하락 주장"))
        if phase_label in ('전환기', '쇠퇴기') and pct_val > 100:
            findings.append(("WARN", "contradiction",
                             f"'{phase_label}'인데 {pct_val}% 성장 주장"))

    # 9. 테이블마다 헤더를 따로 추적합니다. 서로 다른 표의 열 수는 달라도 됩니다.
    header_cols = None
    for line_number, line in enumerate(fixed.split('\n'), 1):
        if not line.strip().startswith('|'):
            header_cols = None
            continue
        cells = line.strip().strip('|').split('|')
        if all(re.fullmatch(r'\s*:?-+:?\s*', cell) for cell in cells):
            continue
        cols = len(cells)
        if header_cols is None:
            header_cols = cols
        elif cols != header_cols:
            findings.append(("WARN", "table_mismatch",
                             f"테이블 행 {line_number}: 헤더 {header_cols}열 vs 데이터 {cols}열"))

    # 10. 최소 길이 검증 (극단적으로 짧은 LLM 응답 감지)
    if len(fixed) < 500:
        findings.append(("CRITICAL", "too_short",
                         f"LLM 응답이 극단적으로 짧음 ({len(fixed)} chars). 절삭 또는 오류 가능성."))

    return fixed, findings


def _format_tr_impact_table(tr_impact_data):
    """TR 영향 데이터를 LLM 프롬프트용 마크다운 테이블로 변환."""
    if not tr_impact_data:
        return "  (TR 영향 데이터 없음)"
    lines = [
        "  | TR번호 | 제목 | 상태 | 대상 Spec | 영향 유형 |",
        "  |:-------|:-----|:-----|:---------|:---------|",
    ]
    for row in tr_impact_data:
        title = (row.get("trTitle") or "")[:50]
        lines.append(
            f"  | {row['trNumber']} | {title} | {row['trStatus']} | "
            f"{row['specNumber']} | {row['impactType']} |")
    return "\n".join(lines)


def generate_llm_strategy_report(data, aggregated, meeting_numbers, acronym_dict,
                                 vdb_context="", tr_impact_data=None):
    """LLM 통합: Strategy 보고서 전체 (§1~§4).

    v4.1: VectorDB 원문 참조 추가 (TS 조문, TR 연구결과, TDoc 원문).
    v4.3: Phase-5 TR 상태 + maturity 분류 기준 추가.
    """
    domain_matrix = aggregated["domainMatrix"]
    agr_by_domain = aggregated.get("agrByDomain", {})

    # ── 입력 1: 미팅 개요 ──
    overview_lines = []
    for row in data["overview"]:
        ffs_ratio = f"{row['ffsCount'] / row['agrCount'] * 100:.1f}%" if row["agrCount"] > 0 else "자료없음"
        overview_lines.append(
            f"  {row['mn']}: Tdoc {row['tdocTotal']:,}, "
            f"Agreement {row['agrCount']}, FFS {row['ffsCount']} ({ffs_ratio})")

    # ── 입력 2: 도메인별 성장률 + 대표 Agreement 샘플 ──
    maturity_rows = aggregated.get("maturityTable", [])
    ffs_convergence = aggregated.get("ffsConvergence", {})
    correlations = aggregated.get("correlations", [])
    hhi_data = aggregated.get("hhiData", [])

    domain_insight_blocks = []
    for row in sorted(maturity_rows, key=lambda r: r["total"], reverse=True):
        domain = row["domain"]
        samples = _sample_domain_agreements(agr_by_domain, domain, n=5)
        sample_text = ""
        if samples:
            sample_lines = []
            for s in samples:
                ffs_tag = " [FFS]" if s.get("hasFFS") else ""
                snippet = s["snippet"].replace("\n", " ")[:300]
                sample_lines.append(f"    - [{s['resolutionId']}]{ffs_tag}: {snippet}")
            sample_text = "\n" + "\n".join(sample_lines)
        ffs_info = ffs_convergence.get(domain, {})
        ffs_str = (f"FFS평균 {ffs_info['avg']:.0f}%, 추세 {ffs_info.get('trend', 'N/A')}"
                   if ffs_info.get("avg") is not None else "FFS 비율 판정자료없음")
        domain_insight_blocks.append(
            f"  {domain} [{row['phase']}]: 합계 {row['total']}, {row['growth']}, {ffs_str}{sample_text}")

    # ── 입력 3: 경쟁구도 ──
    hhi_lines = []
    for row in hhi_data[:8]:
        hhi_lines.append(
            f"  {row['domain']}: HHI={row['hhi']}, 1위 {row['top_company']}({row['top_share']:.0f}%)")

    company_domain_data = aggregated.get("companyDomain", [])
    portfolio_lines = []
    for c, domain_counts, total in (company_domain_data or [])[:5]:
        # "기타" 도메인은 LLM 분석 대상에서 제외 (Q9 데이터 범위 차이)
        filtered = {d: cnt for d, cnt in domain_counts.items() if d != "기타"}
        top3 = sorted(filtered.items(), key=lambda x: x[1], reverse=True)[:3]
        portfolio_lines.append(f"  {c}(총 {total}건): " + ", ".join(f"{d}({cnt})" for d, cnt in top3))

    # ── 입력 4: 상관관계 ──
    corr_lines = [f"  {c['d1']} ↔ {c['d2']}: r={c['corr']:.2f}" for c in correlations[:8]]

    # ── 입력 5: Company 참조 Tdoc 지표 Top3/Bottom3 ──
    reflection_data = aggregated.get("reflectionData", [])
    adoption_lines = []
    if reflection_data:
        sorted_by_rate = sorted(reflection_data, key=lambda x: x[2], reverse=True)
        top3 = sorted_by_rate[:3]
        bottom3 = sorted_by_rate[-3:]
        adoption_lines.append("  최고 참조 Tdoc 지표:")
        for c, _, rate in top3:
            adoption_lines.append(f"    {c}: 제출 100건당 {rate:.1f}건")
        adoption_lines.append("  최저 참조 Tdoc 지표:")
        for c, _, rate in bottom3:
            adoption_lines.append(f"    {c}: 제출 100건당 {rate:.1f}건")

    prompt = f"""당신은 3GPP RAN1 물리계층 표준화를 10년 이상 추적해온 전략 분석 전문가입니다.
아래 데이터를 바탕으로 심층적인 전략 분석 보고서를 작성하세요.
단순한 수치 나열이 아니라, 각 데이터가 **왜 중요하고, 어떤 전략적 의미를 갖는지** 해석해야 합니다.
원문에 확인된 사실, 분석적 해석, 제안하는 조치를 구분하세요. 입력에 없는 수치·일정·결정 이유·원문 인용을 보충하지 마세요.
FFS 표시는 각 회의 기록의 상태이며, 후속 해결 여부는 연결된 후속 결정으로 확인한 경우에만 판단하세요.
현재 TS 발췌만으로 변경 전후를 확정하지 마세요. 변경 내용은 실제 CR 또는 비교 근거가 있을 때 서술하세요.

**반드시 아래 4개 섹션을 순서대로 작성하세요.** 각 섹션은 마크다운 ## 제목으로 시작합니다.

## 1. 핵심 발견
- 가장 중요한 3~4가지 변화를 서술하세요.
- **각 발견의 구조**: 볼드 1줄 핵심 요약 + 4~6문장 상세 설명.
  - 핵심 요약 뒤에 실제 집계 수치와 해당 Agreement 근거를 연결하세요.
- "이런 추세가 있다"가 아니라 "이 추세가 의미하는 것은 X이다"를 쓰세요.
- 각 발견에서 **비즈니스 또는 기술 전략 관점의 시사점**을 포함하세요.
- VDB 원문을 인용하여 기술적 근거를 뒷받침하세요.

## 2. 기술 동향
- **모든 활성 도메인**을 빠짐없이 서술하세요. 주요 도메인은 4~6문장, 소규모 도메인도 2~3문장.
- FFS 수렴 현황을 3~5문장으로 분석하세요: 어떤 도메인의 FFS가 빠르게 수렴하는지, 왜인지.
- Rel-19→Rel-20 전환 맥락을 상세히 설명: 릴리스 전환이 각 도메인에 미치는 구체적 영향.
- 하락 도메인은 "Agenda 이동" vs "WI 범위 축소" vs "합의 완료"를 각각 구분하세요.
- 신규 도메인(6G, ISAC, Ambient IoT 등)의 초기 논의 동향과 향후 전망.
- **인라인 미니 테이블** (8~12행, 모든 활성 도메인): | 도메인 | 단계 | 추이 | 주요 변화 |

## 3. 경쟁 구도
- 주요 플레이어(Top 5~7) 포지셔닝을 각 2~3문장으로 서술: 전략적 특징, 강점, 약점.
- 도메인별 경쟁 패턴을 HHI 기반으로 심층 해석: 집중 도메인 vs 분산 도메인의 전략적 의미.
- 제출 Tdoc 수와 Agreement 참조 Tdoc 지표의 관계 분석: 제출 규모와 직접 참조 활동을 구분.
- **인라인 미니 테이블** (5~7행): | 회사 | 기고량 | 제출 100건당 참조 Tdoc | 집중 도메인 | 전략적 특징 |

## 4. 전략적 시사점
- 향후 3~4개 미팅 전망을 **도메인별로 구체적**으로 예측 (4~6개 항목).
- 주의 필요 영역: FFS 리스크, HHI 집중, 신규 도메인 진입 장벽.
- 도메인 간 활동량의 상관을 기술하세요. 인과관계나 연쇄 효과는 별도 원문 근거가 있을 때 설명하세요.
- **각 전망/주의사항에 대응하는 구체적 액션 아이템 1개**를 포함하세요.
  - 예: "→ 조치: 6G WI 초기 단계에서 채널 모델링 기고 준비 필요"
  - 조치는 실제 집계와 해당 근거에서 도출하고 제안임을 표시하세요.
- Rel-20 이후 중장기 기술 로드맵 관점의 시사점 2~3문장.

### 배경 맥락:
- 분석 대상: {meeting_numbers[-1]} ~ {meeting_numbers[0]} ({len(meeting_numbers)}개 미팅)
- 릴리스 전환과 Agenda 이동은 입력에 실제 확인된 경우 설명하세요.
- 활동량 감소의 원인은 연결된 원문과 회의 간 비교 근거로 판단하세요. 원인이 확인되지 않으면 관측된 감소와 가능한 해석을 구분하세요.

### 미팅 개요:
{chr(10).join(overview_lines)}

### 도메인별 현황 + 대표 Agreement 원문:
{chr(10).join(domain_insight_blocks)}

### 경쟁 집중도:
{chr(10).join(hhi_lines)}

### 회사 포트폴리오:
{chr(10).join(portfolio_lines)}

### 도메인 상관관계:
{chr(10).join(corr_lines) if corr_lines else "  설정한 활동량·상관계수 기준을 충족하는 쌍 없음"}

### Company 참조 Tdoc 지표:
{chr(10).join(adoption_lines) if adoption_lines else "  (참조 Tdoc 지표 데이터 없음)"}
이 데이터를 §3 경쟁 구도 분석에 활용하세요. 분자는 해당 회의 Agreement가 직접 참조한 서로 다른 회사 Tdoc 수이며, 분모는 그 회사의 해당 회의 제출 Tdoc 수입니다. 미팅별 분자와 분모를 각각 합산해 계산합니다. 참조 Tdoc의 제출 회의를 제한하지 않는 집계이므로 100건당 지표가 100을 넘을 수 있습니다. 참조 관계를 기고문 채택이나 기술적 우수성 판정으로 해석하지 마세요.

### TR 연구 현황 (Phase-5 KG):
{_format_tr_impact_table(tr_impact_data) if tr_impact_data else "  (TR 영향 데이터 없음)"}

위 TR 연구 현황을 §2 기술 동향 또는 §4 전략적 시사점에 활용하세요.
- TR의 Completed/Living/Draft는 버전 기반 기록 상태입니다. Spec 반영은 별도 TRImpact/TS 근거가 있을 때만 기술하세요.

### 활동 단계 분류 기준:
단계와 근거는 classify_maturity의 규칙 산출값입니다. 활동량 감소·FFS 비율 변화는 관측 지표로 설명하고, WI 종료나 개별 FFS 해결은 연결된 원문으로 확인하세요.
HHI는 회사별 기고 집계 비중의 집중도이며 시장점유율과 구분합니다. 상관계수는 선택한 회의의 활동량 관계를 나타내며 유의성 검정을 수행한 값은 아닙니다.

### VectorDB 원문 참조 (Spec 조문, TR 연구결과, TDoc 원문):
{vdb_context if vdb_context else "  (제공된 VectorDB 발췌 없음 — 이 입력에 있는 구조적 데이터만 사용)"}

위 VectorDB 원문을 적극 활용하여 "왜" 이런 변화가 발생하는지 기술적 근거를 보고서에 반영하세요.
**VDB 원문 인용 규칙 (필수):**
- VDB 원문을 참조할 때는 반드시 [VDB-TS:...], [VDB-TR:...], [VDB-TDoc:...] 태그를 보고서에 포함하세요.
- 입력에 실제 제공된 출처 태그와 해당 원문만 인용하세요. 인용 수는 근거의 양에 맞추세요.
- §2 기술 동향과 §4 전략적 시사점에서 해당 주장을 뒷받침하는 원문이 있을 때 연결하세요.
- 예: "38.214 §5.1에 따르면 ... [VDB-TS:38.214-5.1]"
- VDB 원문이 없는 경우에도 Agreement ID (AGR-xxx)는 인용 유지

### 절대 금지:
- # 제목 (## 만 사용, ### 이하 소제목은 허용)
- 테이블만으로 구성된 섹션 (서술이 먼저, 테이블은 뒷받침)
- "제공된 데이터를 바탕으로" 같은 메타 서술
- 약어 자체 확장 (원문에 없는 복합 약어 금지)
- 모호한 수식어 ("다양한", "전반적으로", "중요한")
- 수치만 나열하는 문장 ("X는 Y건, Z는 W건")

### 형식:
- 경어체, 약어 영문 유지, 총 2000~3000단어
- 인사이트로 시작 → 수치는 근거로만 인용
- 구체적 도메인명/미팅 번호/Agreement ID 인용
- **각 섹션이 충분한 분량과 깊이를 갖추도록 작성 (섹션당 최소 500단어)**"""

    result = _llm_call(prompt, max_tokens=16000)
    fixed, findings = _validate_llm(result, acronym_dict)

    # 절삭 감지 시 토큰 한도를 높여 1회 재시도
    has_critical = _findings_has_truncation_critical(findings)
    if has_critical:
        L.warning("Strategy report CRITICAL 감지 — max_tokens=24000으로 재시도")
        result2 = _llm_call(prompt, max_tokens=24000)
        fixed2, findings2 = _validate_llm(result2, acronym_dict)
        if not _findings_has_truncation_critical(findings2) and len(fixed2) > len(fixed):
            return fixed2, findings2
        findings.append(("WARN", "retry_failed", "재시도(24000 tokens)에도 절삭/오류 미해소"))

    return fixed, findings


def generate_llm_manager_report(data, aggregated, meeting_numbers, acronym_dict,
                                vdb_context=""):
    """LLM 통합: Manager 보고서 핵심부 (§1 핵심, §2 도메인 브리핑, §4 후속 조치).

    v4.1: VectorDB 원문 참조 추가 (TDoc 원문, CR 변경 상세).
    """
    agr_by_domain = aggregated.get("agrByDomain", {})
    ffs_details = aggregated.get("ffsDetails", {})
    ffs_convergence = aggregated.get("ffsConvergence", {})

    # ── 입력 1: 미팅 개요 ──
    overview_lines = []
    for row in data["overview"]:
        overview_lines.append(
            f"  {row['mn']}: Agreement {row['agrCount']}, "
            f"Conclusion {row['conCount']}, FFS {row['ffsCount']}")

    # ── 입력 2: 도메인별 Agreement 대표 샘플 (모든 활성 도메인) ──
    # 상위 8개 → 전체 활성 도메인 (도메인 누락 방지)
    sorted_domains = sorted(agr_by_domain, key=lambda d: len(agr_by_domain[d]), reverse=True)
    domain_blocks = []
    for domain in sorted_domains:
        agrs = agr_by_domain[domain]
        ffs_count = sum(1 for a in agrs if a.get("hasFFS"))
        # 상위 도메인은 상세 샘플, 하위 도메인은 축약
        n_samples = 5 if len(domain_blocks) < 8 else 2
        samples = _sample_domain_agreements(agr_by_domain, domain, n=n_samples)
        sample_lines = []
        for s in samples:
            ffs_tag = " [FFS]" if s.get("hasFFS") else ""
            snippet = s["snippet"].replace("\n", " ")[:400]
            sample_lines.append(f"    - [{s['resolutionId']}] ({s['mn']}){ffs_tag}: {snippet}")
        domain_blocks.append(
            f"  **{domain}** ({len(agrs)}건, FFS {ffs_count}건):\n" + "\n".join(sample_lines))

    # ── 입력 3: FFS 상세 (도메인별 상위 3건) ──
    ffs_blocks = []
    for domain in sorted(ffs_details, key=lambda d: len(ffs_details[d]), reverse=True)[:5]:
        items = ffs_details[domain]
        ffs_lines = []
        for item in items[:3]:
            snippet = item["snippet"].replace("\n", " ")[:300]
            ffs_lines.append(f"    - [{item['resolutionId']}] ({item['mn']}): {snippet}")
        ffs_blocks.append(f"  **{domain}** ({len(items)}건):\n" + "\n".join(ffs_lines))

    prompt = f"""당신은 3GPP RAN1 표준화 관리자를 위한 미팅 브리핑 전문가입니다.
아래 원문 Agreement 샘플을 읽고, 표준화 관리자가 각 도메인의 진행 상황과 기술적 쟁점을 상세히 파악할 수 있는 심층 브리핑을 작성하세요.
각 도메인에서 **무엇이 결정되었고, 왜 그렇게 결정되었으며, 아직 미해결인 사항은 무엇이고, 다음에 무엇을 해야 하는지**를 명확히 서술하세요.
원문에 확인된 사실, 분석적 해석, 제안하는 조치를 구분하세요. 입력에 없는 수치·일정·결정 이유·원문 인용을 보충하지 마세요.
FFS 표시는 각 회의 기록의 상태이며, 후속 해결 여부는 연결된 후속 결정으로 확인한 경우에만 판단하세요.
현재 TS 발췌만으로 변경 전후를 확정하지 마세요. 변경 내용은 실제 CR 또는 비교 근거가 있을 때 서술하세요.

**반드시 아래 3개 섹션을 정확히 이 순서와 번호로 작성하세요.** ## 제목으로 시작합니다.

## 1. 최근 미팅 핵심
- **섹션 서두에 반드시 다음 안내문을 이탤릭으로 삽입**: "*이 섹션은 가장 최근 2개 미팅에 집중하여 빠른 현황 파악을 돕습니다. 전체 분석 범위({meeting_numbers[-1]} ~ {meeting_numbers[0]}, {len(meeting_numbers)}개 미팅)의 누적 현황은 §2 이후에서 다룹니다.*"
- 최근 2개 미팅의 핵심 결정 5~7가지를 각 2~3문장으로 상세 요약하세요.
- Agreement 원문을 **의미 요약**으로 변환하세요. 절대 원문 복사 금지.
- 각 결정의 **기술적 배경과 의미**를 포함: 왜 이 결정이 중요한지, 이전 미팅과 어떻게 연결되는지.
- 입력의 실제 결정 내용과 확인된 배경을 요약하고, 후속 조치는 제안으로 구분하세요.
- 각 결정에 [AGR-xxx-xxx] ID를 인라인으로 포함하세요.

## 2. 도메인별 브리핑
- **모든 활성 도메인을 빠짐없이** 서술하세요 (주요 도메인 6~10문장, 소규모 도메인 3~5문장).
- 각 도메인: 무엇이 결정됨 → 왜 그 결정이 나왔는지 배경 → 미해결(FFS)이 있으면 구체적 기술 쟁점과 대립 관점 서술
- **FFS 건수 표기 규칙**: "**도메인명 (분석 범위 FFS 기록 X건)**"처럼 실제 집계 범위를 표시하세요. 후속 해결 여부를 확인한 별도 추적 근거가 있을 때만 현재 미해결 건수를 기술하세요.
  - FFS 0건인 도메인은 "(FFS 없음)" 으로 간결히 표기하고 1~2문장만.
- Agreement ID 나열이 아닌 주제별 그룹핑 요약
- **❌ 금지 패턴 — 반복 결론구**: 매 도메인 끝을 동일한 문구로 마무리하지 마세요.
  각 도메인의 마무리는 해당 도메인 고유의 기술적 포인트(예: 특정 파라미터, 시나리오, 기고 동향)로 차별화하세요.
  - ❌ "다음 미팅에서는 이 FFS 항목들을 해결해야 합니다" (액션 반복)
  - ❌ "~는 FFS로 남아있습니다" / "~도 FFS로 남아있습니다" (상태 반복 — 3회 이상 사용 금지)
  - ❌ "~에 대한 세부 논의가 필요합니다" (동일 결론)
  - 각 도메인의 실제 입력에 있는 쟁점과 파라미터를 사용하세요.
  - **팁**: FFS가 남아있는 도메인은 "어떤 기술적 결정이 걸려있는지"를 마무리로 서술하세요.

## 4. 후속 조치 체크리스트
- "다음 미팅까지 필요한 조치" 8~15항목으로 상세히 작성
- 각 항목에 **구체적 기술 사항**, 관련 도메인/Spec, 우선순위를 명시
- 예: "☐ [높음] MIMO/빔관리: SRS 호핑 CR 최종화 — 교차 슬롯 시나리오 S2 지원 결정 필요 (38.211 §6.4)"
- 예: "☐ [중간] AI/ML: CSI 피드백 FFS 3건(양측 모델 채널 행렬, 페어링 ID 공통성, 양자화 방식) 해소 방안 준비"
- 도메인별로 그룹핑하여 관리자가 팀별 할당에 활용할 수 있도록 구성
- **주의: 이 섹션은 반드시 "## 4."로 시작하세요 (§3은 별도 생성됨)**

### 미팅 개요:
{chr(10).join(overview_lines)}

### 도메인별 Agreement 원문 샘플:
{chr(10).join(domain_blocks)}

### FFS 주요 항목 원문:
{chr(10).join(ffs_blocks) if ffs_blocks else "  FFS 해당 없음"}

### VectorDB 원문 참조 (TDoc 토론 원문, CR 변경 상세):
{vdb_context if vdb_context else "  (제공된 VectorDB 발췌 없음 — 이 입력에 있는 구조적 데이터만 사용)"}

위 VectorDB 원문을 적극 활용하여 도메인별 브리핑에 기술적 배경을 추가하세요.
**VDB 원문 인용 규칙 (필수):**
- VDB 원문 참조 시 반드시 [VDB-TDoc:...], [VDB-CR:...] 태그를 보고서에 포함하세요.
- 실제 제공된 원문이 주장을 뒷받침하는 위치에 해당 입력의 출처 태그를 인용하세요. 인용 수는 근거의 양에 맞추세요.
- §2 도메인별 브리핑의 결정 근거나 CR 내용 인용에 [VDB-CR:...] 사용.
- 예: "... 관련 CR에서 PDSCH 수신 절차가 변경됨 [VDB-CR:38.214-CR0692]"
- TDoc/CR 원문의 기술적 내용을 요약하여 도메인 브리핑에 녹이세요.
- **도메인 경계 준수 (필수):** VDB 원문은 검색 쿼리의 도메인에 맞는 내용만 인용하세요.
  다른 도메인의 기술 용어가 VDB 결과에 포함되더라도 해당 도메인 브리핑에서는 사용하지 마세요.
  예: "에너지 절감/LP-WUS" 도메인에서 PMCH/MBMS(멀티캐스트) 관련 내용이 나오면 무시하세요.

### 절대 금지:
- # 제목 (## 만 사용, ### 이하 소제목은 허용)
- Agreement 원문을 그대로 복사/붙여넣기
- "제공된 데이터를 바탕으로" 같은 메타 서술
- Agreement 목록 전체 나열 (대표 5~7건의 의미 요약만)
- 도메인별 전체 건수만 나열하는 문장
- 약어 자체 확장 (원문에 없는 복합 약어 금지: 부록에 약어 목록이 별도 생성됨)

### 형식:
- 경어체, 약어 영문 유지, 총 1500~2500단어
- 의사결정과 후속 조치에 집중하되, **기술적 배경과 맥락**도 충분히 서술
- 구체적 Agreement ID, 도메인명 인용
- **각 도메인 브리핑이 충분한 깊이를 갖추도록 작성 (주요 도메인 최소 150단어)**"""

    result = _llm_call(prompt, max_tokens=14000)
    fixed, findings = _validate_llm(result, acronym_dict)

    # 절삭 감지 시 토큰 한도를 높여 1회 재시도
    has_critical = _findings_has_truncation_critical(findings)
    if has_critical:
        L.warning("Manager report CRITICAL 감지 — max_tokens=20000으로 재시도")
        result2 = _llm_call(prompt, max_tokens=20000)
        fixed2, findings2 = _validate_llm(result2, acronym_dict)
        if not _findings_has_truncation_critical(findings2) and len(fixed2) > len(fixed):
            return fixed2, findings2
        findings.append(("WARN", "retry_failed", "재시도(20000 tokens)에도 절삭/오류 미해소"))

    return fixed, findings


def _summarize_spec_changes(sections):
    """여러 섹션에 연결된 동일 Agreement·CR은 Spec 합계에서 한 번 셉니다."""
    agreement_ids, ffs_ids, cr_ids = set(), set(), set()
    active_sections = 0
    for section in sections.values():
        agreements, crs = section.get("agreements", []), section.get("crs", [])
        active_sections += bool(agreements or crs)
        for agreement in agreements:
            identity = agreement["resolutionId"]
            agreement_ids.add(identity)
            if agreement.get("hasFFS"):
                ffs_ids.add(identity)
        cr_ids.update(cr["crNumber"] for cr in crs)
    return active_sections, len(agreement_ids), len(cr_ids), len(ffs_ids)


def generate_llm_engineer_report(data, aggregated, meeting_numbers, acronym_dict,
                                 vdb_context=""):
    """LLM 통합: Engineer 보고서 전체 (§1~§4).

    v4.1: VectorDB 원문 참조 추가 (TS 조문, CR 변경 상세, TR 연구결과).
    v4.4: TR 근거를 Spec별 블록에 직접 힌트 삽입.
    """
    spec_section_data = aggregated.get("specSectionChanges", {})
    spec_domain_matrix = aggregated.get("specDomainMatrix", {})
    ffs_details = aggregated.get("ffsDetails", {})

    # TR→Spec 영향 매핑 (Spec별 TR 근거 힌트 삽입용)
    tr_impact_by_spec = defaultdict(list)
    for row in data.get("trImpactSummary", []):
        tr_impact_by_spec[row["specNumber"]].append(row)

    # ── 입력 1: Spec별 변경 요약 + 대표 샘플 ──
    spec_blocks = []
    for spec in sorted(spec_section_data.keys()):
        samples = _sample_spec_changes(spec_section_data, spec, n=8)
        if not samples:
            continue
        # 전체 수치 (LLM 환각 방지)
        all_sections = spec_section_data[spec]
        real_sec_count, real_total_agr, real_total_cr, real_ffs = _summarize_spec_changes(all_sections)

        # TR 근거 힌트 (Spec별)
        tr_hint = ""
        if spec in tr_impact_by_spec:
            tr_refs = [f"TR {r['trNumber']} ({r['impactType']})" for r in tr_impact_by_spec[spec]]
            tr_hint = f" ▶ TR 근거: {', '.join(tr_refs)}"
        lines = [f"  **{spec}** (전체: 변경섹션 {real_sec_count}, Agr {real_total_agr}, CR {real_total_cr}, FFS {real_ffs} / 아래는 상위 {len(samples)}개 섹션 샘플):{tr_hint}"]
        for s in samples:
            sid = s["sectionId"]
            sec_label = sid.split("-", 1)[1] if "-" in sid else sid
            agr_snippets = []
            for a in s.get("agreements", [])[:3]:
                ffs_tag = " [FFS]" if a.get("hasFFS") else ""
                snippet = a["snippet"].replace("\n", " ")[:250]
                agr_snippets.append(f"      [{a['resolutionId']}]{ffs_tag}: {snippet}")
            cr_snippets = []
            for c in s.get("crs", [])[:2]:
                cr_snippets.append(f"      CR [{c['crNumber']}]: {c.get('crTitle', '')}")
            content = "\n".join(agr_snippets + cr_snippets)
            lines.append(f"    Section {sec_label} ({s.get('sectionTitle', '')}):\n{content}")
        spec_blocks.append("\n".join(lines))

    # ── 입력 2: Spec×도메인 교차 ──
    cross_lines = []
    for spec in sorted(spec_domain_matrix.keys()):
        domains = spec_domain_matrix[spec]
        top3 = sorted(domains.items(), key=lambda x: x[1], reverse=True)[:3]
        cross_lines.append(f"  {spec}: " + ", ".join(f"{d}({c})" for d, c in top3))

    # ── 입력 3: FFS 상세 데이터 (도메인별, v4.1) ──
    # ffsDetails는 Agreement 단위의 FFS 데이터를 도메인별로 가지고 있음.
    # spec_section_data의 3-hop 경로에서 FFS가 누락되는 문제를 보완.
    ffs_blocks = []
    total_ffs_count = 0
    # domain→관련 Spec 매핑 (spec_domain_matrix 역변환)
    domain_to_specs = defaultdict(set)
    for spec, dom_map in spec_domain_matrix.items():
        for d in dom_map:
            domain_to_specs[d].add(spec)
    for domain in sorted(ffs_details.keys()):
        items = ffs_details[domain]
        total_ffs_count += len(items)
        related_specs = sorted(domain_to_specs.get(domain, set()))
        spec_tag = f" (관련 Spec: {', '.join(related_specs)})" if related_specs else ""
        lines_ffs = [f"  **{domain}** — FFS {len(items)}건{spec_tag}:"]
        for it in items[:5]:  # 도메인당 최대 5개 샘플
            snippet = it["snippet"].replace("\n", " ")[:300]
            lines_ffs.append(f"    [{it['resolutionId']}] ({it['mn']}): {snippet}")
        if len(items) > 5:
            lines_ffs.append(f"    ... 외 {len(items) - 5}건")
        ffs_blocks.append("\n".join(lines_ffs))

    prompt = f"""당신은 3GPP RAN1 물리계층 Spec 변경을 분석하는 셀룰러 모뎀 엔지니어 자문관입니다.
아래 실제 Agreement/CR 원문을 읽고, 엔지니어가 **각 Spec의 구체적인 변경 내용, 변경 이유, 구현 영향**을 상세히 파악할 수 있는 심층 보고서를 작성하세요.
단순 요약이 아닌, **구현 관점에서 무엇을 변경해야 하는지** 구체적으로 서술하세요.
원문에 확인된 사실, 분석적 해석, 제안하는 조치를 구분하세요. 입력에 없는 수치·일정·결정 이유·원문 인용을 보충하지 마세요.
FFS 표시는 각 회의 기록의 상태이며, 후속 해결 여부는 연결된 후속 결정으로 확인한 경우에만 판단하세요.
현재 TS 발췌만으로 변경 전후를 확정하지 마세요. 변경 내용은 실제 CR 또는 비교 근거가 있을 때 서술하세요.

**반드시 아래 4개 섹션을 순서대로 작성하세요.** ## 제목으로 시작합니다.

## 1. 변경 요약 (★ 500단어 이내로 간결하게)
- 각 Spec별 2~3문장: 주요 변경 내용, 변경 이유, 구현 영향 수준 (간결하게!)
- **인라인 테이블**: | Spec | 주요 변경 영역 | CR 수 | 영향도 |
- **중요: CR 수는 반드시 위의 "전체:" 수치를 그대로 사용하세요. 추정하지 마세요.**
- ★ §1은 개요입니다. 상세 분석은 §2에서 하므로 §1을 길게 쓰지 마세요.

## 2. Spec별 변경 상세
- **모든 Spec**을 빠짐없이 다루세요. 각 Spec에 대해:
  - 관련 섹션을 **변경 주제별 그룹**으로 묶어 4~8문장으로 상세 서술.
  - 각 그룹에서 **구체적으로 무엇이 어떻게 바뀌었는지**: 파라미터 추가, 조건 변경, 새 모드, 기존 제약 제거 등.
  - 변경의 기술적 배경: 어떤 WI/TR 연구에서 기인하는지.
  - 변경 배경과 연결된 WI/TR은 실제 연결 근거가 있을 때 설명하세요.
- AGR/CR ID는 그룹당 핵심 1~2개만 인용
- VDB 원문을 활용하여 Spec 조문의 실제 변경 내용을 구체적으로 서술

## 3. 구현 영향 체크리스트
- 우선순위별 구현 변경 항목 (8~12개)
- 각 항목에 **구체적인 구현 변경 내용**을 2문장으로 서술
- 실제 입력의 Spec·섹션과 변경 근거를 연결하고, 구현 영향은 확인된 사실과 검토 제안을 구분하세요.

## 4. FFS 주의 항목
- 아직 확정되지 않아 구현 보류할 항목
- **미니 테이블**: | 도메인(관련 Spec) | FFS 내용 1줄 요약 | 예상 영향 |
- 아래 "FFS 상세 데이터"를 반드시 참조하여 **실제 FFS 기술 쟁점과 대립 관점**을 서술하세요.
- 각 FFS 항목이 **구현에 미치는 구체적 영향**(보류 범위, 대안 전략)을 서술하세요.
- 총 FFS {total_ffs_count}건이 존재합니다. 0건이면 "해당 없음"으로 간결히 처리.

### 분석 기간: {meeting_numbers[-1]} ~ {meeting_numbers[0]} ({len(meeting_numbers)}개 미팅)

### Spec별 변경 데이터 + Agreement/CR 원문:
{chr(10).join(spec_blocks) if spec_blocks else "  변경 데이터 없음"}

### Spec×도메인 매핑:
{chr(10).join(cross_lines) if cross_lines else "  데이터 없음"}

### FFS 상세 데이터 (도메인별, Agreement 원문):
{chr(10).join(ffs_blocks) if ffs_blocks else "  FFS 해당 없음 (0건)"}

### VectorDB 원문 참조 (TS 조문, CR 변경 상세, TR 연구):
{vdb_context if vdb_context else "  (제공된 VectorDB 발췌 없음 — 이 입력에 있는 구조적 데이터만 사용)"}

위 VectorDB 원문을 적극 활용하여 Spec 변경의 구체적 내용과 구현 영향을 상세히 분석하세요.
**VDB 원문 인용 규칙 (필수):**
- VDB 원문 참조 시 반드시 [VDB-TS:...], [VDB-CR:...], [VDB-TR:...] 태그를 보고서에 포함하세요.
- §2에서 실제 제공된 Spec별 변경 근거에 해당 입력의 [VDB-TS:...] 또는 [VDB-CR:...] 태그를 인용하세요. 인용 수는 근거의 양에 맞추세요.
- §3 체크리스트의 🔴 항목에 [VDB-TS:...] 태그를 연결하면 구현 근거가 강화됩니다.
- 예: "38.214 §5.2.2.2.9a에서 typeII-FePortSelection-r19 코드북이 추가됨 [VDB-TS:38.214-5.2.2.2.9a]"
- TS 조문 원문을 통해 "무엇이 어떻게 바뀌었는지" 구체적으로 서술하세요.
- **TR 연구 근거 인용 (필수):** Phase-5 KG에 TR→Spec 영향 정보가 있으면 §2에서 해당 Spec 변경을 서술할 때 반드시 "TR 38.xxx 연구에 따르면 ..." 형태로 1회 이상 인용하세요.
  TR→Spec 관계만으로 특정 성능 향상이나 변경 원인을 확정하지 마세요. 해당 주장은 연결된 원문에서 확인한 범위로 작성하세요.

### 절대 금지:
- # 제목 (## 만 사용, ### 이하 소제목은 허용)
- CR 번호만 나열하는 목록 ("CR R1-xxx, R1-yyy, R1-zzz")
- "제공된 데이터를 바탕으로" 같은 메타 서술
- 섹션별 "Agr 0, CR 1" 같은 건수만 나열
- "수정 사항을 포함합니다" 같은 반복 패턴 (구체적 변경 내용 서술)
- CR 수를 임의로 추정하지 마세요 — 반드시 입력의 "전체:" 수치 사용
- 약어 자체 확장 (원문에 없는 복합 약어 금지: 부록에 약어 목록이 별도 생성됨)

### 형식:
- 경어체, 약어 영문 유지, 총 2000~3000단어
- 변경 그룹별 주제 요약 (개별 나열 금지)
- Spec 번호, 섹션 번호 정확히 인용
- **각 Spec의 변경 상세가 충분한 깊이를 갖추도록 작성 (주요 Spec 최소 200단어)**
- ★★ 토큰 예산 배분: §1(15%), §2(45%), §3(25%), §4(15%). §1에 토큰을 과다 사용하지 마세요."""

    result = _llm_call(prompt, max_tokens=16000)
    fixed, findings = _validate_llm(result, acronym_dict)

    # 절삭 감지 시 토큰 한도를 높여 1회 재시도
    has_critical = _findings_has_truncation_critical(findings)
    if has_critical:
        L.warning("Engineer report CRITICAL 감지 — max_tokens=24000으로 재시도")
        result2 = _llm_call(prompt, max_tokens=24000)
        fixed2, findings2 = _validate_llm(result2, acronym_dict)
        has_critical2 = _findings_has_truncation_critical(findings2)
        if not has_critical2 and len(fixed2) > len(fixed):
            L.info("재시도 성공: %d → %d chars", len(fixed), len(fixed2))
            return fixed2, findings2
        else:
            L.warning("재시도에도 CRITICAL 유지 — 원본 반환")
            findings.append(("WARN", "retry_failed",
                             "재시도(24000 tokens)에도 절삭/오류 미해소"))

    return fixed, findings


# ═══════════════════════════════════════════════════════════════
#  5. 보고서 조립 (build_report)
# ═══════════════════════════════════════════════════════════════

def _fmt_num(n):
    """숫자 천 단위 콤마 포맷."""
    return f"{n:,}" if isinstance(n, int) else str(n)


def _meeting_short(mn):
    """RAN1#122b → #122b"""
    return mn.replace("RAN1", "")


def build_report_strategy(data, aggregated, llm_sections, acronym_dict, use_llm=True):
    """경영 전략팀용 Markdown 보고서 v4.6 — 심층 분석 + VDB 확대."""
    meeting_numbers = data["meetingNumbers"]
    display_mns = list(reversed(meeting_numbers))  # 시간순 (과거→현재)
    L = []

    # ── 헤더 + 메타데이터 ──
    first_mn = meeting_numbers[0]
    last_mn = meeting_numbers[-1]
    L.append(f"# 3GPP RAN1 표준화 추이 분석 보고서")
    L.append("")
    L.append(f"> **분석 범위**: {last_mn} ~ {first_mn} ({len(meeting_numbers)}개 미팅)")
    L.append(f"> **생성일**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append("> **데이터 소스**: Neo4j 집계, 본문에 출처가 표시된 경우 해당 VectorDB 발췌 (SPECTRA)")
    L.append("")

    # ── 목차 ──
    L.append("## 목차")
    L.append("- [1. 핵심 발견](#1-핵심-발견)")
    L.append("- [2. 기술 동향](#2-기술-동향)")
    L.append("- [3. 경쟁 구도](#3-경쟁-구도)")
    L.append("- [4. 전략적 시사점](#4-전략적-시사점)")
    L.append("- [부록 A: 상세 데이터 테이블](#부록-a-상세-데이터-테이블)")
    L.append("- [부록 B: 약어 목록](#부록-b-약어-목록)")
    L.append("- [부록 C: \"기타\" 도메인 구성](#부록-c-기타-도메인-구성)")
    L.append("- [부록 D: TR 연구 현황](#부록-d-tr-연구-현황)")
    L.append("- [부록 E: Company 참조 Tdoc 지표](#부록-e-company-참조-tdoc-지표)")
    L.append("")
    L.append("---")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # §1~§4. LLM 통합 보고서 본문 (인사이트 중심)
    # ══════════════════════════════════════════════════════════
    if use_llm and llm_sections.get("strategy_report"):
        L.append(llm_sections["strategy_report"])
    else:
        L.append("## 1. 핵심 발견")
        L.append("")
        L.append("*(LLM 비활성 — `--no-llm` 옵션. 부록 데이터 테이블을 참조하세요.)*")
        L.append("")
        L.append("## 2. 기술 동향")
        L.append("")
        L.append("*(LLM 비활성)*")
        L.append("")
        L.append("## 3. 경쟁 구도")
        L.append("")
        L.append("*(LLM 비활성)*")
        L.append("")
        L.append("## 4. 전략적 시사점")
        L.append("")
        L.append("*(LLM 비활성)*")
    L.append("")
    L.append("---")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 A: 상세 데이터 테이블 (기존 본문 테이블들을 부록으로 이동)
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 A: 상세 데이터 테이블")
    L.append("")

    domain_matrix = aggregated["domainMatrix"]

    # A.1 미팅별 활동
    L.append("### A.1 Tdoc / Resolution 추이")
    L.append("")
    L.append("| 미팅 | Tdoc | Agreement | Conclusion | WA | FFS | FFS비율 |")
    L.append("|:-----|-----:|----------:|-----------:|---:|----:|--------:|")
    for row in data["overview"]:
        ffs_ratio = f"{row['ffsCount'] / row['agrCount'] * 100:.1f}%" if row["agrCount"] > 0 else "자료없음"
        L.append(
            f"| {row['mn']} | {_fmt_num(row['tdocTotal'])} | {row['agrCount']} | "
            f"{row['conCount']} | {row['waCount']} | {row['ffsCount']} | {ffs_ratio} |")
    L.append("")

    # A.2 도메인별 Agreement 분포
    L.append("### A.2 도메인별 Agreement 분포")
    L.append("")
    header = "| 기술 도메인 | " + " | ".join(_meeting_short(mn) for mn in display_mns) + " | 합계 | 추이 |"
    sep = "|:-----------|" + "|".join("----:" for _ in display_mns) + "|-----:|-----:|"
    L.append(header)
    L.append(sep)
    domain_totals = {d: sum(domain_matrix[d].get(mn, {}).get("agr", 0) for mn in display_mns)
                     for d in domain_matrix}
    for domain in sorted(domain_totals, key=domain_totals.get, reverse=True):
        vals = [str(domain_matrix[domain].get(mn, {}).get("agr", 0)) for mn in display_mns]
        vals_dict = {mn: domain_matrix[domain].get(mn, {}).get("agr", 0) for mn in display_mns}
        rate_str, *_ = compute_growth_rate(vals_dict, meeting_numbers)
        L.append(f"| {domain} | " + " | ".join(vals) + f" | {domain_totals[domain]} | {rate_str} |")
    L.append("")

    # A.3 성숙도 분류
    maturity_rows = aggregated.get("maturityTable", [])
    if maturity_rows:
        L.append("### A.3 활동 지표에 따른 단계 분류")
        L.append("")
        L.append("| 도메인 | 단계 | 근거 | 합계 | 추이 | CV% | FFS평균 | FFS추세 |")
        L.append("|:-------|:-----|:-----|-----:|-----:|----:|-------:|:--------|")
        for row in maturity_rows:
            L.append(
                f"| {row['domain']} | **{row['phase']}** | {row['reason']} | "
                f"{row['total']} | {row['growth']} | {row['cv']:.0f}% | "
                f"{str(round(row['ffs_avg'])) + '%' if row['ffs_avg'] is not None else '자료없음'} | {row['ffs_trend']} |")
        L.append("")

    # A.4 회사별 기고 추이
    L.append("### A.4 회사별 Tdoc 기고 추이")
    L.append("")
    top_companies = aggregated["topCompanies"]
    header = "| 순위 | 회사 | " + " | ".join(_meeting_short(mn) for mn in display_mns) + " | 합계 | 추이 |"
    sep = "|-----:|:-----|" + "|".join("----:" for _ in display_mns) + "|-----:|-----:|"
    L.append(header)
    L.append(sep)
    for rank, (c, by_mn, total) in enumerate(top_companies, 1):
        vals = [str(by_mn.get(mn, 0)) for mn in display_mns]
        rate_str, *_ = compute_growth_rate(by_mn, meeting_numbers)
        L.append(f"| {rank} | {c} | " + " | ".join(vals) + f" | {_fmt_num(total)} | {rate_str} |")
    L.append("")

    # A.5 HHI
    hhi_data = aggregated.get("hhiData", [])
    if hhi_data:
        L.append("### A.5 도메인별 기고 활동 집중도 (HHI)")
        L.append("")
        L.append("| 도메인 | HHI | 집중 수준 | 1위 회사 | 기고 집계 비중 | 참여사 |")
        L.append("|:-------|----:|:-----|:---------|------:|-------:|")
        for row in hhi_data:
            label = "매우 높음" if row["hhi"] > 3000 else \
                    "높음" if row["hhi"] > 2000 else \
                    "분산" if row["hhi"] < 1500 else "중간"
            L.append(
                f"| {row['domain']} | {row['hhi']:,} | {label} | "
                f"{row['top_company']} | {row['top_share']:.0f}% | {row['n_companies']} |")
        L.append("")

    # A.6 상관관계
    correlations = aggregated.get("correlations", [])
    if correlations:
        L.append("### A.6 도메인 간 상관관계")
        L.append("")
        L.append("| 도메인 A | 도메인 B | 상관계수 | 해석 |")
        L.append("|:---------|:---------|--------:|:-----|")
        for c in correlations[:10]:
            label = "강한 양의 상관" if c["corr"] > 0.7 else \
                    "양의 상관" if c["corr"] > 0.5 else \
                    "강한 음의 상관" if c["corr"] < -0.7 else "음의 상관"
            L.append(f"| {c['d1']} | {c['d2']} | {c['corr']:.2f} | {label} |")
        L.append("")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 B: 약어 목록
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 B: 약어 목록")
    L.append("")
    report_text = "\n".join(L)
    used_acronyms = _collect_used_acronyms(report_text, acronym_dict)
    if used_acronyms:
        L.append("| 약어 | 의미 |")
        L.append("|:-----|:-----|")
        for acr, fullname in used_acronyms:
            L.append(f"| {acr} | {fullname} |")
    else:
        L.append("*(약어 없음)*")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 C: "기타" 도메인 구성
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 C: \"기타\" 도메인 구성")
    L.append("")
    misc_breakdown = aggregated.get("miscBreakdown", [])
    if misc_breakdown:
        misc_total = sum(cnt for _, cnt in misc_breakdown)
        L.append("| 기술 영역 | Agreement 건수 | 비율 |")
        L.append("|:---------|-------------:|-----:|")
        for label, cnt in misc_breakdown:
            pct = cnt / misc_total * 100 if misc_total > 0 else 0
            L.append(f"| {label} | {cnt} | {pct:.1f}% |")
        L.append(f"| **합계** | **{misc_total}** | **100%** |")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 D: TR 연구 현황 (Phase-5 KG)
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 D: TR 연구 현황")
    L.append("")
    tr_impact = data.get("trImpactSummary", [])
    if tr_impact:
        L.append("| TR | 제목 | 상태 | 대상 Spec | 영향 유형 |")
        L.append("|:---|:-----|:-----|:---------|:---------|")
        for row in tr_impact:
            title = (row.get("trTitle") or "")[:60]
            L.append(
                f"| {row['trNumber']} | {title} | {row['trStatus']} | "
                f"{row['specNumber']} | {row['impactType']} |")
    else:
        L.append("*(Phase-5 TR 데이터 없음)*")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 E: Company 참조 Tdoc 지표
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 E: Company 참조 Tdoc 지표")
    L.append("")
    L.append("> 분자는 해당 회의 Agreement가 직접 참조한 서로 다른 회사 Tdoc 수, 분모는 해당 회사의 회의 제출 Tdoc 수입니다. "
             "미팅별 분자와 분모를 각각 합산해 계산합니다. 참조 Tdoc의 제출 회의를 제한하지 않는 집계이므로 제출 100건당 지표가 100을 넘을 수 있으며, 기고문 채택률과 구분합니다.")
    L.append("")
    reflection_data = aggregated.get("reflectionData", [])
    if reflection_data:
        L.append("| 회사 | 회의 제출 Tdoc | Agreement 참조 Tdoc | 제출 100건당 참조 Tdoc |")
        L.append("|:-----|-------:|-----:|------:|")
        for company, by_mn, avg_rate in reflection_data:
            total = sum(v["total"] for v in by_mn.values())
            reflected = sum(v["reflected"] for v in by_mn.values())
            L.append(f"| {company} | {total:,} | {reflected:,} | {avg_rate:.1f} |")
    else:
        L.append("*(Company 참조 Tdoc 지표 데이터 없음)*")
    L.append("")

    # ── 푸터 ──
    L.append("---")
    L.append("")
    L.append(f"*이 보고서는 SPECTRA `generate_trend_report.py` v4.6에 의해 자동 생성되었습니다.*")

    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════
#  5-B. 표준화 관리자용 보고서 (Manager: 미팅 브리핑)
# ═══════════════════════════════════════════════════════════════

def build_report_manager(data, aggregated, llm_sections, acronym_dict, use_llm=True):
    """표준화 관리자용 미팅 브리핑 보고서 (심층 분석 + VDB 확대)."""
    meeting_numbers = data["meetingNumbers"]
    display_mns = list(reversed(meeting_numbers))
    L = []

    first_mn = meeting_numbers[0]
    last_mn = meeting_numbers[-1]

    # ── 헤더 ──
    L.append("# RAN1 미팅 브리핑")
    L.append("")
    L.append(f"> **분석 범위**: {last_mn} ~ {first_mn} ({len(meeting_numbers)}개 미팅)")
    L.append(f"> **생성일**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append(f"> **대상 독자**: 표준화 관리자 / 프로젝트 리드")
    L.append(f"> **보고서 유형**: 미팅 브리핑 (결정 사항 요약 + FFS 추적)")
    L.append("")

    # ── 목차 ──
    L.append("## 목차")
    L.append("- [1. 최근 미팅 핵심](#1-최근-미팅-핵심)")
    L.append("- [2. 도메인별 브리핑](#2-도메인별-브리핑)")
    L.append("- [3. FFS 추적 대시보드](#3-ffs-추적-대시보드)")
    L.append("- [4. 후속 조치 체크리스트](#4-후속-조치-체크리스트)")
    L.append("- [부록 A: 미팅 활동 테이블](#부록-a-미팅-활동-테이블)")
    L.append("- [부록 B: 도메인별 Agreement 건수표](#부록-b-도메인별-agreement-건수표)")
    L.append("- [부록 C: Company 참조 Tdoc 지표](#부록-c-company-참조-tdoc-지표)")
    L.append("- [부록 D: 약어 목록](#부록-d-약어-목록)")
    L.append("")
    L.append("---")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # §1-§2: LLM 합성 본문 (전반부), §3: Python FFS, §4: LLM (후반부)
    # ══════════════════════════════════════════════════════════
    if use_llm and llm_sections.get("manager_report"):
        llm_text = llm_sections["manager_report"]
        # heading 정규화 — LLM이 ### 사용 시 ## 로 변환 (§1,§2,§4 분리 보장)
        llm_text = re.sub(r'^###\s*([\d]+\.)', r'## \1', llm_text, flags=re.MULTILINE)
        # §4 분리: "## 4." 패턴으로 분할 (### 도 매칭)
        split_marker = re.split(r'(?=^#{2,3}\s*4\.)', llm_text, maxsplit=1, flags=re.MULTILINE)
        llm_before_s4 = split_marker[0].rstrip()  # §1 + §2
        llm_s4 = split_marker[1].strip() if len(split_marker) > 1 else ""  # §4

        L.append(llm_before_s4)
        L.append("")
        L.append("---")
        L.append("")
    else:
        llm_s4 = ""
        L.append("## 1. 최근 미팅 핵심")
        L.append("")
        L.append("*(LLM 비활성 — `--no-llm` 모드에서는 부록 테이블만 제공됩니다)*")
        L.append("")
        L.append("---")
        L.append("")

    # ══════════════════════════════════════════════════════════
    # §3. FFS 추적 대시보드 (Python 생성 — 미니 테이블)
    # ══════════════════════════════════════════════════════════
    L.append("## 3. FFS 추적 대시보드")
    L.append("")

    # FFS 추이 미니 테이블
    ffs_ratios = aggregated.get("ffsRatios", [])
    if ffs_ratios:
        L.append("### FFS 추이")
        L.append("")
        L.append("| 미팅 | Agreement | FFS | 비율 |")
        L.append("|:-----|----------:|----:|-----:|")
        for r in ffs_ratios:
            ratio = f"{r['ffsRatio']:.1f}%" if r["ffsRatio"] is not None else "자료없음"
            L.append(f"| {_meeting_short(r['mn'])} | {r['totalAgr']} | "
                     f"{r['ffsCount']} | {ratio} |")
        L.append("")

    # 도메인별 FFS 요약 (간결)
    ffs_details = aggregated.get("ffsDetails", {})
    if ffs_details:
        L.append("### 도메인별 FFS 현황")
        L.append("")
        L.append("| 도메인 | FFS건수 | 추세 |")
        L.append("|:-------|-------:|:-----|")
        ffs_domain_matrix = aggregated.get("ffsDomainMatrix", {})
        for domain in sorted(ffs_details, key=lambda d: len(ffs_details[d]), reverse=True):
            count = len(ffs_details[domain])
            # 추세 계산
            if ffs_domain_matrix and domain in ffs_domain_matrix:
                domain_ffs_by_mn = ffs_domain_matrix[domain]
                trend_str, *_ = compute_growth_rate(domain_ffs_by_mn, meeting_numbers)
            else:
                trend_str = "—"
            L.append(f"| {domain} | {count} | {trend_str} |")
        L.append("")
    L.append("---")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # §4. 후속 조치 체크리스트 (LLM 생성 — §3 뒤에 삽입)
    # ══════════════════════════════════════════════════════════
    if llm_s4:
        L.append(llm_s4)
        L.append("")
        L.append("---")
        L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 A: 미팅 활동 테이블
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 A: 미팅 활동 테이블")
    L.append("")
    L.append("| 미팅 | Tdoc | Agreement | Conclusion | WA | FFS | FFS비율 |")
    L.append("|:-----|-----:|----------:|-----------:|---:|----:|--------:|")
    for row in data["overview"]:
        ffs_ratio = f"{row['ffsCount'] / row['agrCount'] * 100:.1f}%" if row["agrCount"] > 0 else "자료없음"
        L.append(
            f"| {row['mn']} | {_fmt_num(row['tdocTotal'])} | {row['agrCount']} | "
            f"{row['conCount']} | {row['waCount']} | {row['ffsCount']} | {ffs_ratio} |")
    L.append("")

    # 도메인 성장률
    L.append("### 도메인별 성장률")
    L.append("")
    L.append("| 도메인 | 합계 | 추이 | 단계 |")
    L.append("|:-------|-----:|-----:|:-----|")
    maturity_rows = aggregated.get("maturityTable", [])
    for row in maturity_rows:
        L.append(f"| {row['domain']} | {row['total']} | {row['growth']} | {row['phase']} |")
    L.append("")

    # Top 5 회사
    L.append("### 주요 회사 활동")
    L.append("")
    top_companies = aggregated.get("topCompanies", [])
    if top_companies:
        L.append("| 순위 | 회사 | 합계 | 추이 |")
        L.append("|-----:|:-----|-----:|-----:|")
        for rank, (c, by_mn, total) in enumerate(top_companies[:5], 1):
            rate_str, *_ = compute_growth_rate(by_mn, meeting_numbers)
            L.append(f"| {rank} | {c} | {_fmt_num(total)} | {rate_str} |")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 B: 도메인별 Agreement 건수표
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 B: 도메인별 Agreement 건수표")
    L.append("")
    domain_matrix = aggregated["domainMatrix"]
    header = "| 도메인 | " + " | ".join(_meeting_short(mn) for mn in display_mns) + " | 합계 |"
    sep = "|:-------|" + "|".join("----:" for _ in display_mns) + "|-----:|"
    L.append(header)
    L.append(sep)
    domain_totals = {d: sum(domain_matrix[d].get(mn, {}).get("agr", 0) for mn in display_mns)
                     for d in domain_matrix}
    for domain in sorted(domain_totals, key=domain_totals.get, reverse=True):
        vals = [str(domain_matrix[domain].get(mn, {}).get("agr", 0)) for mn in display_mns]
        L.append(f"| {domain} | " + " | ".join(vals) + f" | {domain_totals[domain]} |")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 C: Company 참조 Tdoc 지표
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 C: Company 참조 Tdoc 지표")
    L.append("")
    L.append("> 분자는 해당 회의 Agreement가 직접 참조한 서로 다른 회사 Tdoc 수, 분모는 해당 회사의 회의 제출 Tdoc 수입니다. "
             "미팅별 분자와 분모를 각각 합산해 계산합니다. 참조 Tdoc의 제출 회의를 제한하지 않는 집계이므로 제출 100건당 지표가 100을 넘을 수 있으며, 기고문 채택률과 구분합니다.")
    L.append("")
    reflection_data = aggregated.get("reflectionData", [])
    if reflection_data:
        L.append("| 회사 | 회의 제출 Tdoc | Agreement 참조 Tdoc | 제출 100건당 참조 Tdoc |")
        L.append("|:-----|-------:|-----:|------:|")
        for company, by_mn, avg_rate in reflection_data:
            total = sum(v["total"] for v in by_mn.values())
            reflected = sum(v["reflected"] for v in by_mn.values())
            L.append(f"| {company} | {total:,} | {reflected:,} | {avg_rate:.1f} |")
    else:
        L.append("*(Company 참조 Tdoc 지표 데이터 없음)*")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 D: 약어 목록
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 D: 약어 목록")
    L.append("")
    report_text = "\n".join(L)
    used_acronyms = _collect_used_acronyms(report_text, acronym_dict)
    if used_acronyms:
        L.append("| 약어 | 의미 |")
        L.append("|:-----|:-----|")
        for acr, fullname in used_acronyms:
            L.append(f"| {acr} | {fullname} |")
    L.append("")

    # ── 푸터 ──
    L.append("---")
    L.append("")
    L.append(f"*이 보고서는 SPECTRA `generate_trend_report.py` v4.6 (Manager 페르소나)에 의해 "
             f"자동 생성되었습니다.*")

    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════
#  5-C. 엔지니어용 보고서 (Engineer: Spec 변경 영향)
# ═══════════════════════════════════════════════════════════════

def build_report_engineer(data, aggregated, llm_sections, acronym_dict, use_llm=True):
    """셀룰러 모뎀 엔지니어용 Spec 변경 영향 보고서 (심층 분석 + VDB 확대)."""
    meeting_numbers = data["meetingNumbers"]
    display_mns = list(reversed(meeting_numbers))
    L = []

    first_mn = meeting_numbers[0]
    last_mn = meeting_numbers[-1]

    # ── 헤더 ──
    L.append("# RAN1 Spec 변경 영향 보고서")
    L.append("")
    L.append(f"> **분석 범위**: {last_mn} ~ {first_mn} ({len(meeting_numbers)}개 미팅)")
    L.append(f"> **생성일**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append(f"> **대상 독자**: 셀룰러 모뎀 엔지니어 / PHY 구현 담당자")
    L.append(f"> **보고서 유형**: Spec 변경 그룹별 요약 + 구현 영향 분석")
    L.append("")

    # ── 목차 ──
    L.append("## 목차")
    L.append("- [1. 변경 요약](#1-변경-요약)")
    L.append("- [2. Spec별 변경 상세](#2-spec별-변경-상세)")
    L.append("- [3. 구현 영향 체크리스트](#3-구현-영향-체크리스트)")
    L.append("- [4. FFS 주의 항목](#4-ffs-주의-항목)")
    L.append("- [부록 A: CR 섹션 참조 목록](#부록-a-cr-섹션-참조-목록)")
    L.append("- [부록 B: TR 연구 영향](#부록-b-tr-연구-영향)")
    L.append("- [부록 C: 약어 목록](#부록-c-약어-목록)")
    L.append("")
    L.append("---")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # §1-§4: LLM 합성 본문
    # ══════════════════════════════════════════════════════════
    if use_llm and llm_sections.get("engineer_report"):
        L.append(llm_sections["engineer_report"])
        L.append("")
        L.append("---")
        L.append("")
    else:
        L.append("## 1. 변경 요약")
        L.append("")
        L.append("*(LLM 비활성 — `--no-llm` 모드에서는 부록 테이블만 제공됩니다)*")
        L.append("")

        # --no-llm 폴백: Spec별 변경 요약 테이블
        spec_section_data = aggregated.get("specSectionChanges", {})
        if spec_section_data:
            L.append("| Spec | 변경 섹션 수 | Agreement | CR | FFS |")
            L.append("|:-----|----------:|----------:|---:|----:|")
            for spec in sorted(spec_section_data.keys()):
                sections = spec_section_data[spec]
                sec_count, total_agr, total_cr, ffs_count = _summarize_spec_changes(sections)
                L.append(f"| {spec} | {sec_count} | {total_agr} | {total_cr} | {ffs_count} |")
            L.append("")
        L.append("---")
        L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 A: CR 전체 목록 (참조용)
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 A: CR 섹션 참조 목록")
    L.append("")
    spec_section_data = aggregated.get("specSectionChanges", {})
    if spec_section_data:
        # Spec별 CR 요약 테이블
        L.append("| Spec | 변경 섹션 | Agreement | CR | FFS |")
        L.append("|:-----|----------:|----------:|---:|----:|")
        for spec in sorted(spec_section_data.keys()):
            sections = spec_section_data[spec]
            sec_count, total_agr, total_cr, ffs_count = _summarize_spec_changes(sections)
            L.append(f"| {spec} | {sec_count} | {total_agr} | {total_cr} | {ffs_count} |")
        L.append("")

        # Spec별 CR 상세 (간결 목록)
        for spec in sorted(spec_section_data.keys()):
            sections = spec_section_data[spec]
            all_crs = []
            for sid, sdata in sorted(sections.items()):
                for c in sdata.get("crs", []):
                    section_label = sid.split("-", 1)[1] if "-" in sid else sid
                    all_crs.append((section_label, c))
            if not all_crs:
                continue
            L.append(f"### {spec} ({len(all_crs)}개 섹션 참조, 최대 15행 표시)")
            L.append("")
            L.append("| Section | CR 번호 | 미팅 | 제목 |")
            L.append("|:--------|:--------|:-----|:-----|")
            for section_label, c in all_crs[:15]:
                title = (c.get("crTitle") or "")[:80]
                L.append(f"| {section_label} | {c['crNumber']} | "
                         f"{_meeting_short(c['mn'])} | {title} |")
            if len(all_crs) > 15:
                L.append(f"| ... | | | *외 {len(all_crs) - 15}건* |")
            L.append("")
    else:
        L.append("*(CR 데이터 없음 — Q13/Q14 미실행)*")
    L.append("")

    # Spec×도메인 매트릭스
    spec_domain_matrix = aggregated.get("specDomainMatrix", {})
    if spec_domain_matrix:
        L.append("### Spec×도메인 영향 매트릭스")
        L.append("")
        all_domains = defaultdict(int)
        for spec_data in spec_domain_matrix.values():
            for d, cnt in spec_data.items():
                all_domains[d] += cnt
        top_domains = sorted(all_domains, key=all_domains.get, reverse=True)[:8]

        header = "| Spec | " + " | ".join(top_domains) + " | 합계 |"
        sep = "|:-----|" + "|".join("----:" for _ in top_domains) + "|-----:|"
        L.append(header)
        L.append(sep)
        for spec in sorted(spec_domain_matrix.keys()):
            vals = [spec_domain_matrix[spec].get(d, 0) for d in top_domains]
            shown_total = sum(vals)  # 표시된 도메인의 합계만
            if shown_total == 0:
                continue  # zero-sum 행 제외 (TR 번호 등 CR 미연관 Spec)
            L.append(f"| {spec} | " + " | ".join(str(v) for v in vals) + f" | {shown_total} |")
        L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 B: TR 연구 영향 (Phase-5 KG)
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 B: TR 연구 영향")
    L.append("")
    tr_impact = data.get("trImpactSummary", [])
    if tr_impact:
        L.append("| TR | 제목 | 상태 | 대상 Spec | 영향 유형 | 설명 |")
        L.append("|:---|:-----|:-----|:---------|:---------|:-----|")
        for row in tr_impact:
            title = (row.get("trTitle") or "")[:60]
            desc = (row.get("impactDescription") or "")[:80]
            L.append(
                f"| {row['trNumber']} | {title} | {row['trStatus']} | "
                f"{row['specNumber']} | {row['impactType']} | {desc} |")
    else:
        L.append("*(Phase-5 TR 데이터 없음)*")
    L.append("")

    # ══════════════════════════════════════════════════════════
    # 부록 C: 약어 목록
    # ══════════════════════════════════════════════════════════
    L.append("## 부록 C: 약어 목록")
    L.append("")
    report_text = "\n".join(L)
    used_acronyms = _collect_used_acronyms(report_text, acronym_dict)
    if used_acronyms:
        L.append("| 약어 | 의미 |")
        L.append("|:-----|:-----|")
        for acr, fullname in used_acronyms:
            L.append(f"| {acr} | {fullname} |")
    L.append("")

    # ── 푸터 ──
    L.append("---")
    L.append("")
    L.append(f"*이 보고서는 SPECTRA `generate_trend_report.py` v4.6 (Engineer 페르소나)에 의해 "
             f"자동 생성되었습니다.*")

    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════
#  6. CLI + main
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="3GPP RAN1 표준화 추이 분석 보고서 생성 v4.6"
    )
    parser.add_argument("-n", "--count", type=int, default=10,
                        help="분석 대상 미팅 수 (기본: 10)")
    parser.add_argument("--no-llm", action="store_true",
                        help="LLM 없이 데이터만 생성 (부록 테이블만 출력)")
    parser.add_argument("--no-vectordb", action="store_true",
                        help="VectorDB 없이 실행")
    parser.add_argument("--output-dir", type=str,
                        default=str(axis.PROJECT_ROOT / "logs" / "capability" / "answer" / "reports"),
                        help="출력 디렉토리")
    parser.add_argument("--top-companies", type=int, default=10,
                        help="회사 추이 Top N (기본: 10)")
    parser.add_argument("--persona", type=str, default="all",
                        choices=["strategy", "manager", "engineer", "all"],
                        help="보고서 유형: strategy(경영전략), manager(관리자), "
                             "engineer(엔지니어), all(전체) (기본: all)")
    args = parser.parse_args()
    if args.count <= 0 or args.top_companies <= 0:
        parser.error("--count와 --top-companies는 양의 정수여야 합니다.")

    persona = args.persona
    use_llm = not args.no_llm
    use_vdb = not args.no_vectordb
    t0 = time.time()

    persona_label = {"strategy": "경영 전략팀",
                     "manager": "표준화 관리자",
                     "engineer": "셀룰러 모뎀 엔지니어",
                     "all": "전체 (3종)"}

    print(f"\n{'='*60}")
    print(f" 3GPP RAN1 표준화 보고서 생성기 v4.6")
    print(f" 페르소나: {persona_label[persona]}")
    print(f" 대상: 최근 {args.count}개 미팅 | LLM: {'ON' if use_llm else 'OFF'}"
          f" | VectorDB: {'ON' if use_vdb else 'OFF'}")
    print(f"{'='*60}\n")

    # ── 1. 데이터 추출 ──
    print("[1/5] Neo4j 데이터 추출...")
    data = extract_all(count=args.count, persona=persona)

    # ── 1.5. Content 기반 재분류 초기화 ──
    global _content_synonyms, _content_index
    _content_synonyms = _load_content_synonyms()
    if _content_synonyms and "agreementDetails" in data:
        _content_index = _build_content_index(data["agreementDetails"])
        print(f"  ✓ 콘텐츠 재분류 초기화: {len(_content_synonyms)}개 도메인, "
              f"{len(_content_index)}개 Agenda×Meeting 인덱스")
    elif _content_synonyms:
        # Strategy-only 모드: Q12 없으면 Q2 domainRaw에서 간접 빌드 불가
        _content_index = None
        print("  ⚠️ 콘텐츠 재분류: Q12 데이터 없음 (Strategy-only 모드)")
    else:
        _content_index = None
        print("  ⚠️ 콘텐츠 재분류: RAN1/domain_synonyms.json 없음")

    # ── 2. 집계 ──
    print("\n[2/5] 데이터 집계...")
    meeting_numbers = data["meetingNumbers"]

    # 공통 집계 (모든 페르소나 공유)
    aggregated = {
        "domainMatrix": aggregate_domain_matrix(data["domainRaw"], meeting_numbers),
        "releaseMatrix": aggregate_release_matrix(data["releaseTrend"], meeting_numbers),
        "topCompanies": aggregate_top_companies(data["companyTdocs"], meeting_numbers, args.top_companies),
        "reflectionData": aggregate_company_reflections(data["companyReflections"], meeting_numbers, args.top_companies),
        "moderatorTop": aggregate_moderator(data["moderator"], meeting_numbers, args.top_companies),
        "specMatrix": aggregate_spec_mentions(data["specMentionsRaw"], meeting_numbers),
        "ffsRatios": compute_ffs_ratio(data["ffsTrend"]),
        "companyDomain": aggregate_company_domain(data["companyDomainRaw"], meeting_numbers, top_n=5),
        "tdocTypeMatrix": aggregate_tdoc_types(data["tdocTypeRaw"], meeting_numbers),
        "ffsDomainMatrix": aggregate_ffs_domain(data["ffsDomainRaw"], meeting_numbers),
    }

    # 파생 지표 계산
    aggregated["volatility"] = compute_domain_volatility(
        aggregated["domainMatrix"], meeting_numbers)
    aggregated["ffsConvergence"] = compute_ffs_convergence(
        aggregated["domainMatrix"], aggregated["ffsDomainMatrix"], meeting_numbers)
    aggregated["miscBreakdown"] = aggregate_misc_breakdown(
        data["domainRaw"], meeting_numbers)
    aggregated["maturityTable"] = compute_maturity_table(
        aggregated["domainMatrix"], meeting_numbers,
        aggregated["volatility"], aggregated["ffsConvergence"])
    aggregated["correlations"] = compute_domain_correlation(
        aggregated["domainMatrix"], meeting_numbers)
    aggregated["hhiData"] = compute_company_hhi(
        data["companyDomainRaw"], aggregated["domainMatrix"], meeting_numbers)

    print(f"  도메인: {len(aggregated['domainMatrix'])}개")
    print(f"  성숙도 분류: {len(aggregated['maturityTable'])}개 도메인")
    print(f"  도메인 상관: {len(aggregated['correlations'])}개 기준 충족 쌍")

    # Manager/Engineer 전용 집계
    if "agreementDetails" in data:
        print("  Agreement 상세 집계...", end=" ", flush=True)
        aggregated["agrByDomain"] = aggregate_agreements_by_domain(
            data["agreementDetails"], meeting_numbers)
        aggregated["ffsDetails"] = aggregate_ffs_details(
            data["agreementDetails"], meeting_numbers)
        agr_count = sum(len(v) for v in aggregated["agrByDomain"].values())
        ffs_count = sum(len(v) for v in aggregated["ffsDetails"].values())
        print(f"Agreement {agr_count}건, FFS {ffs_count}건")

    if "crSectionRaw" in data and "agrSectionChain" in data:
        print("  Spec Section 변경 집계...", end=" ", flush=True)
        aggregated["specSectionChanges"] = aggregate_spec_section_changes(
            data["crSectionRaw"], data["agrSectionChain"],
            meeting_numbers)
        sec_count = sum(
            len([s for s in secs.values() if s["agreements"] or s["crs"]])
            for secs in aggregated["specSectionChanges"].values()
        )
        print(f"{len(aggregated['specSectionChanges'])}개 Spec, {sec_count}개 섹션")

    if "agreementDetails" in data:
        aggregated["specDomainMatrix"] = compute_spec_domain_matrix(
            data["agreementDetails"], meeting_numbers)

    # ── 3. VectorDB 컨텍스트 수집 ──
    vdb_contexts = {}
    if use_llm and use_vdb:
        print(f"\n[3/5] VectorDB 컨텍스트 수집...")
        vdb = VectorDBClient()
        try:
            if vdb.available:
                if persona in ("strategy", "all"):
                    print("  [Strategy] VectorDB 검색...", end=" ", flush=True)
                    vdb_contexts["strategy"] = _fetch_vdb_strategy(
                        vdb, aggregated, meeting_numbers)
                    print(f"완료 ({len(vdb_contexts['strategy'])} chars)")

                if persona in ("manager", "all") and "agrByDomain" in aggregated:
                    print("  [Manager] VectorDB 검색...", end=" ", flush=True)
                    vdb_contexts["manager"] = _fetch_vdb_manager(
                        vdb, aggregated, meeting_numbers)
                    print(f"완료 ({len(vdb_contexts['manager'])} chars)")

                if persona in ("engineer", "all") and "specSectionChanges" in aggregated:
                    print("  [Engineer] VectorDB 검색...", end=" ", flush=True)
                    vdb_contexts["engineer"] = _fetch_vdb_engineer(
                        vdb, aggregated, meeting_numbers,
                        tr_impact_data=data.get("trImpactSummary", []))
                    print(f"완료 ({len(vdb_contexts['engineer'])} chars)")
            else:
                raise RuntimeError("VectorDB 연결 확인이 완료되지 않았습니다.")
        finally:
            vdb.close()
    else:
        reason = "--no-llm" if not use_llm else "--no-vectordb"
        print(f"\n[3/5] VectorDB 컨텍스트... 스킵 ({reason})")

    # ── 4. LLM 합성 ──
    llm_sections = {}
    all_findings = []
    acronym_dict = dict(_HARDCODED_ACRONYMS)

    personas_to_build = [persona] if persona != "all" else ["strategy", "manager", "engineer"]

    if use_llm:
        vdb_label = f"+VDB {sum(len(v) for v in vdb_contexts.values())} chars" if vdb_contexts else "no VDB"
        print(f"\n[4/5] LLM 합성 (v4.6: {', '.join(personas_to_build)}, {vdb_label})...")

        # Strategy LLM (1회 통합 호출)
        if persona in ("strategy", "all"):
            print("  [Strategy] LLM 통합 호출...", end=" ", flush=True)
            text, findings = generate_llm_strategy_report(
                data, aggregated, meeting_numbers, acronym_dict,
                vdb_context=vdb_contexts.get("strategy", ""),
                tr_impact_data=data.get("trImpactSummary", []))
            llm_sections["strategy_report"] = text
            all_findings.extend(findings)
            print(f"완료 ({len(findings)} findings)")

        # Manager LLM (1회 통합 호출)
        if persona in ("manager", "all") and "agrByDomain" in aggregated:
            print("  [Manager] LLM 통합 호출...", end=" ", flush=True)
            text, findings = generate_llm_manager_report(
                data, aggregated, meeting_numbers, acronym_dict,
                vdb_context=vdb_contexts.get("manager", ""))
            llm_sections["manager_report"] = text
            all_findings.extend(findings)
            print(f"완료 ({len(findings)} findings)")

        # Engineer LLM (1회 통합 호출)
        if persona in ("engineer", "all") and "specSectionChanges" in aggregated:
            print("  [Engineer] LLM 통합 호출...", end=" ", flush=True)
            text, findings = generate_llm_engineer_report(
                data, aggregated, meeting_numbers, acronym_dict,
                vdb_context=vdb_contexts.get("engineer", ""))
            llm_sections["engineer_report"] = text
            all_findings.extend(findings)
            print(f"완료 ({len(findings)} findings)")

        critical_cnt = sum(1 for f in all_findings if "CRITICAL" in str(f))
        warn_cnt = sum(1 for f in all_findings if "WARN" in str(f))
        fix_cnt = sum(1 for f in all_findings
                       if ("FIX" in str(f)) and ("CRITICAL" not in str(f)))
        print(f"\n  자동 출력 검사: CRITICAL {critical_cnt}, WARN {warn_cnt}, FIX {fix_cnt}")
        for f in all_findings:
            if hasattr(f, 'severity'):
                print(f"    [{f.severity.value}] {f.check_type}: {f.message[:120]}")
            else:
                print(f"    [{f[0]}] {f[1]}: {f[2][:120]}")
    else:
        print("\n[4/5] LLM 합성... 스킵 (--no-llm, 부록 테이블만 생성)")

    # ── 5. 보고서 생성 ──
    print("\n[5/5] 보고서 조립...")
    out_dir = Path(args.output_dir)
    first_mn = re.sub(r"[^A-Za-z0-9_.-]", "_", meeting_numbers[0])
    last_mn = re.sub(r"[^A-Za-z0-9_.-]", "_", meeting_numbers[-1])
    generated = []
    publications = []

    if persona in ("strategy", "all"):
        report = build_report_strategy(data, aggregated, llm_sections, acronym_dict, use_llm)
        path = out_dir / f"trend_report_{last_mn}_{first_mn}.md"
        publications.append((path, report))
        generated.append(("Strategy", path, len(report.encode("utf-8"))))

    if persona in ("manager", "all"):
        report = build_report_manager(data, aggregated, llm_sections, acronym_dict, use_llm)
        path = out_dir / f"meeting_brief_{last_mn}_{first_mn}.md"
        publications.append((path, report))
        generated.append(("Manager", path, len(report.encode("utf-8"))))

    if persona in ("engineer", "all"):
        report = build_report_engineer(data, aggregated, llm_sections, acronym_dict, use_llm)
        path = out_dir / f"spec_impact_{last_mn}_{first_mn}.md"
        publications.append((path, report))
        generated.append(("Engineer", path, len(report.encode("utf-8"))))

    publish_text_set(publications)

    elapsed = time.time() - t0
    print(f"\n{'='*60}")
    for label, path, size in generated:
        print(f" [{label}] {path.name} ({size:,} bytes)")
    print(f" 소요: {elapsed:.1f}초")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
