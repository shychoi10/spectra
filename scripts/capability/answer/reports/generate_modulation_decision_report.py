#!/usr/bin/env python3
"""
Modulation Decision Report — 6G Modulation Lock-in 의사결정 지원

BW/SCS Feature Decision Report와 동일한 아키텍처로,
**6G Modulation (PS vs GS)** 의사결정을 지원하는 리포트를 생성한다.

핵심 논점: Probabilistic Shaping (PS) vs Geometric Shaping (GS)
분석 범위: 아래 주요 기법과 하위 유형의 회사별 입장을 함께 정리
  - GS (1D-NUC, 2D-NUC, AI-ML, NP-NUC)
  - PS (PAS+CCDM, ESS, AC)
  - Hybrid (PS+GS)
  - Higher-QAM (4096QAM)
  - Enhanced-MCS

데이터 소스:
- Phase-1 KG  (Neo4j): TDoc 메타데이터, 회사-TDoc 매핑
- Phase-2 KG  (Neo4j): Agreement/Conclusion 원문
- Phase-3 KG  (Neo4j): TS Section 계층 구조 (modulation 관련)
- Phase-6 VDB (Qdrant): TDoc 본문 chunks (tdoc_chunks)
- Phase-7 VDB (Qdrant): TS Section chunks (ts_sections) — 5G NR Baseline
- Phase-8 VDB (Qdrant): CR 변경 본문 chunks (cr_chunks)
- Phase-9 VDB (Qdrant): TR Section chunks (tr_sections)

보고서 구조:
  §0 분석 배경 (시나리오 + 용어 정의 + 회의 커버리지 표)
  §1 Lock-in 권고 (GS vs PS vs Hybrid vs NR-baseline)
  §2 핵심사 심층 분석 (회사별 modulation stance)
  §3 리스크 평가 & 타임라인
  §4 5G NR Modulation Baseline (TS 38.211/214)
  §5 합의 현황 요약
  부록 A: Decision Matrix (기법별 지지 현황 + 정성 수렴도)
  부록 B: Position 목록 (회사 × GS/PS stance + 성능 주장)
  부록 C: Performance Claims 요약
  부록 D: Evidence Chain
  부록 E: TDoc 본문 발췌
  부록 F: Agreement/Conclusion 원문
  부록 G: TR 38.760-1 검색 결과
  부록 H: 5G NR Spec 원문 발췌

Usage:
    python3 generate_modulation_decision_report.py
    python3 generate_modulation_decision_report.py --no-llm
    python3 generate_modulation_decision_report.py --output-dir /path/
    python3 generate_modulation_decision_report.py --meetings 15
"""

import argparse
import json
import os
import re
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# 공통 모듈 경로
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"))
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
from common.embedding_registry import embed_query_local  # noqa: E402
from report_source_metadata import (  # noqa: E402
    new_vdb_observations as _new_vdb_observations,
    observe_vdb_call as _observe_vdb_call,
    vdb_observation_state as _vdb_observation_state,
    vdb_observation_note as _vdb_observation_note,
    observe_vdb_stage_failure as _observe_vdb_stage_failure,
)

from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue, MatchAny

# 자격증명은 공통 credentials 모듈을 통해 읽는다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

# ── 프로젝트 설정 ─────────────────────────────────────────
PROJECT_ROOT = axis.PROJECT_ROOT
load_dotenv(PROJECT_ROOT / ".env")

#: 분석 대상 WG의 Neo4j 주소를 axis 레지스트리에서 조회한다.
WG = "RAN1"
NEO4J_URI = axis.bolt_uri(WG)
NEO4J_AUTH = credentials.neo4j_auth()

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "logs" / "capability" / "answer" / "reports"
REPORT_VERSION = "v1.7"

STANCE_ICON = {"support_study": "✅", "prefer": "✅", "skeptical": "❌",
               "oppose": "❌", "neutral": "➖"}

# ═══════════════════════════════════════════════════════════════
#  상수 정의
# ═══════════════════════════════════════════════════════════════

TARGET_NEVS = {
    "Ericsson":  ["Ericsson"],
    "Nokia":     ["Nokia", "Nokia Bell Labs"],
    "Huawei":    ["Huawei", "HiSilicon"],
    "Samsung":   ["Samsung"],
    "ZTE":       ["ZTE"],
}

CHIPSET_VENDORS = {
    "Qualcomm":  ["Qualcomm"],
    "MediaTek":  ["MediaTek"],
}

ALL_TRACKED = {**TARGET_NEVS, **CHIPSET_VENDORS}

# ── 기법 동의어 사전 (검증·정규화에 공용) ─────────────────
TECHNIQUE_SYNONYMS = {
    "GS": {
        "canonical": "GS",
        "aliases": [
            "geometric shaping", "GS", "constellation shaping",
            "non-uniform constellation", "NUC", "1D-NUC", "2D-NUC",
            "NP-NUC", "non-uniform QAM", "shaped constellation",
            "AI-ML based constellation", "learned constellation",
            "constellation optimization", "constellation design",
        ],
    },
    "PS": {
        "canonical": "PS",
        "aliases": [
            "probabilistic shaping", "PS", "bit-level shaping",
            "PAS", "probabilistic amplitude shaping",
            "CCDM", "constant composition distribution matcher",
            "ESS", "enumerative sphere shaping",
            "arithmetic coding", "distribution matching",
            "Maxwell-Boltzmann", "non-uniform signaling",
        ],
    },
    "Hybrid": {
        "canonical": "Hybrid",
        "aliases": [
            "hybrid shaping", "joint shaping",
            "PS+GS", "GS+PS", "combined shaping",
        ],
    },
    "Higher-QAM": {
        "canonical": "Higher-QAM",
        "aliases": [
            "4096QAM", "4096-QAM", "higher order QAM",
            "higher-order modulation", "4K-QAM",
        ],
    },
    "Enhanced-MCS": {
        "canonical": "Enhanced-MCS",
        "aliases": [
            "enhanced MCS", "MCS table", "MCS design",
            "spectral efficiency table", "new MCS",
        ],
    },
}

# 역방향 인덱스: alias → canonical (소문자 키)
_ALIAS_TO_CANONICAL: dict[str, str] = {}
for _canon, _info in TECHNIQUE_SYNONYMS.items():
    for _alias in _info["aliases"]:
        _ALIAS_TO_CANONICAL[_alias.lower()] = _canon

# Word boundary regex 패턴: 짧은 alias(≤4자)는 \b 사용하여 오탐 방지
# e.g., "PS"가 "BPSK" 안에서 매칭되는 것을 방지
_ALIAS_WB_PATTERNS: dict[str, re.Pattern] = {}
for _canon, _info in TECHNIQUE_SYNONYMS.items():
    for _alias in _info["aliases"]:
        if len(_alias) <= 4:
            _ALIAS_WB_PATTERNS[_alias.lower()] = re.compile(
                r'\b' + re.escape(_alias) + r'\b', re.IGNORECASE
            )
        else:
            _ALIAS_WB_PATTERNS[_alias.lower()] = re.compile(
                re.escape(_alias), re.IGNORECASE
            )

# 화이트리스트: 6G modulation 관련 Agenda만 허용
# 11.4.x: 6G Study Item — 11.4.1 waveform, 11.4.2 modulation (핵심)
# 10.4.x: pi/2-BPSK MCS 확장 (Enhanced-MCS 관련)
_MODULATION_AGENDA_WHITELIST = ("11.4", "10.4")


def _agenda_matches(agenda: str, prefixes: list[str] | tuple[str, ...]) -> bool:
    """같은 의제 또는 점으로 구분한 하위 의제를 선택한다."""
    return any(agenda == prefix.rstrip(".") or agenda.startswith(prefix.rstrip(".") + ".")
               for prefix in prefixes)


def _is_modulation_relevant_agenda(item: dict) -> bool:
    """6G modulation 관련 Agenda인지 화이트리스트로 확인.

    agendaNumber가 whitelist 의제와 같거나 그 하위 의제이면 True.
    agendaNumber가 없거나 'N/A'이면 True (키워드 필터에 위임).
    """
    agenda = item.get("agendaNumber", "")
    if not agenda or agenda == "N/A":
        return True  # AI 미매핑 항목은 키워드 필터에 위임
    return _agenda_matches(agenda, _MODULATION_AGENDA_WHITELIST)


def _normalize_technique(text: str) -> str | None:
    """텍스트/기법명 → canonical 이름 반환 (매칭 실패 시 None)"""
    if not text:
        return None
    t = text.strip()
    # 직접 canonical 매칭
    if t in TECHNIQUE_SYNONYMS:
        return t
    # alias 매칭 (대소문자 무시)
    t_lower = t.lower()
    if t_lower in _ALIAS_TO_CANONICAL:
        return _ALIAS_TO_CANONICAL[t_lower]
    # 긴 복합 이름을 먼저 확인하고, 짧은 약어는 본문 대조와 같은 경계를 쓴다.
    for alias in sorted(_ALIAS_TO_CANONICAL, key=len, reverse=True):
        if _ALIAS_WB_PATTERNS[alias].search(t):
            return _ALIAS_TO_CANONICAL[alias]
    return None


def _technique_aliases(canonical: str) -> list[str]:
    """canonical → 전체 alias 리스트"""
    info = TECHNIQUE_SYNONYMS.get(canonical)
    return info["aliases"] if info else []


def _text_contains_technique(text: str, canonical: str) -> bool:
    """텍스트에 해당 기법의 alias 중 하나라도 존재하는지 확인 (검증용, word boundary 적용)"""
    if not text or not canonical:
        return False
    for alias in _technique_aliases(canonical):
        pattern = _ALIAS_WB_PATTERNS.get(alias.lower())
        if pattern and pattern.search(text):
            return True
    return False


# ── Modulation 검색 쿼리/키워드 ─────────────────
WORKITEM_6G = ["FS_6G_Radio", "FS_6GSpecs"]

# VDB 시맨틱 검색 쿼리
MODULATION_SEARCH_QUERIES = [
    "constellation shaping probabilistic geometric modulation 6G",
    "non-uniform constellation NUC 1D-NUC 2D-NUC modulation",
    "probabilistic shaping CCDM ESS distribution matching",
    "geometric shaping vs probabilistic shaping comparison",
    "modulation scheme evaluation 6G radio interface",
    "higher order QAM 4096QAM modulation design",
    "MCS table design spectral efficiency modulation",
    "PAPR reduction constellation shaping technique",
]

MODULATION_TR_QUERIES = [
    "constellation shaping evaluation methodology 6G",
    "modulation scheme design for 6G radio",
    "probabilistic shaping geometric shaping performance comparison",
]

MODULATION_CR_QUERIES = [
    "constellation modulation modification change",
    "MCS table modulation order update",
    "modulation scheme change request",
]

# Phase-7 VDB: 5G NR Baseline 검색 쿼리 (현행 TS spec에서 modulation 정의)
MODULATION_BASELINE_QUERIES = [
    "modulation scheme QPSK 16QAM 64QAM 256QAM 1024QAM",
    "constellation mapper modulation order definition",
    "MCS index table modulation order spectral efficiency",
    "PDSCH PUSCH modulation order determination",
    "modulation and coding scheme table NR",
]

FILTER_6G_KEYWORDS = [
    "6G radio", "6G study", "6G specification", "6G NR",
    "new radio evolution", "NR evolution",
    "FS_6G", "IMT-2030", "beyond 5G", "6th generation",
]

# Modulation KG 키워드 — 광범위 (KG fetch용, 누락 방지)
MODULATION_KG_KEYWORDS = [
    "modulation", "constellation", "shaping", "QAM", "NUC",
    "PAPR", "MCS table", "spectral efficiency",
]

# Modulation 수렴도/부록 키워드 — 엄격 (convergence + Appendix F 필터링용)
# "QAM" 단독은 모든 PHY Agreement에 매칭되므로 제외
MODULATION_STRICT_KEYWORDS = [
    "constellation shaping", "geometric shaping", "probabilistic shaping",
    "non-uniform constellation", "NUC", "CCDM", "ESS",
    "modulation scheme", "modulation order", "higher order modulation",
    "4096QAM", "4096-QAM", "4K-QAM",
    "MCS table", "MCS design",
    "PAPR", "waveform design",
]

MIN_MEETING_FOR_6G_AGENDA = 116

# ── 회의 자동 감지 + TDoc-Meeting 매핑 ─────────────────────
DEFAULT_N_MEETINGS = 10

# 전역 TDoc-Meeting 매핑 (load_modulation_tdoc_chunks_from_disk() 실행 시 채워짐)
TDOC_MEETING_MAP: dict[str, str] = {}

# ── 디스크 검색 키워드 ─────────────────────
_TITLE_KW_MOD = [
    "modulation", "constellation", "shaping", "NUC", "QAM",
    "PAPR", "waveform", "MCS", "summary", "FL summary", "moderator",
]

_BODY_KW_MOD = [
    "modulation", "constellation", "shaping", "NUC", "non-uniform",
    "probabilistic", "geometric", "QAM", "CCDM", "PAS",
    "PAPR", "MCS table", "spectral efficiency",
]


# ═══════════════════════════════════════════════════════════════
#  공통 유틸리티 (BW/SCS 리포트와 동일)
# ═══════════════════════════════════════════════════════════════

def _meeting_sort_key(meeting_name: str) -> float:
    """Parse meeting name to sortable float. 'RAN1#122b' → 122.5, 'RAN1#122' → 122.0"""
    m = re.search(r'#(\d+)(b)?', meeting_name)
    if not m:
        return 0.0
    num = int(m.group(1))
    is_b = m.group(2) is not None
    return num + (0.5 if is_b else 0.0)


def _format_tdoc(tdoc: str) -> str:
    """TDoc 번호에 회의 정보 부착. 'R1-2507347' → 'R1-2507347 (RAN1#122b)'"""
    meeting = TDOC_MEETING_MAP.get(tdoc, "")
    return f"{tdoc} ({meeting})" if meeting else tdoc


def _enrich_tdoc_refs(text: str) -> str:
    """텍스트 내 R1-XXXXXXX 패턴에 (RAN1#XXX) 자동 부착. 이미 괄호 있으면 건너뜀."""
    if not TDOC_MEETING_MAP:
        return text

    def _replace(m):
        tdoc = m.group(0)
        end_pos = m.end()
        if end_pos < len(text) and text[end_pos:end_pos + 6] == " (RAN1":
            return tdoc
        meeting = TDOC_MEETING_MAP.get(tdoc, "")
        return f"{tdoc} ({meeting})" if meeting else tdoc

    return re.sub(r'R1-\d{7}', _replace, text)


def _temporal_weight(meeting_id: str, latest_key: float) -> float:
    """회의 번호 차이마다 0.15를 감산한다. b 회의는 0.5 차이이며 최솟값은 0.3이다."""
    key = _meeting_sort_key(meeting_id)
    gap = latest_key - key
    return max(0.3, 1.0 - gap * 0.15)


# ═══════════════════════════════════════════════════════════════
#  데이터 구조 (Modulation 전용)
# ═══════════════════════════════════════════════════════════════

@dataclass
class TechniqueStance:
    """기법별 stance"""
    technique: str          # "GS" | "PS" | "Hybrid" | "Higher-QAM" | "Enhanced-MCS"
    subtypes: list[str] = field(default_factory=list)  # ["1D-NUC", "2D-NUC"]
    stance: str = "neutral"  # "support_study" | "prefer" | "skeptical" | "neutral" | "oppose"
    performance_claims: list[str] = field(default_factory=list)  # ["0.4-1.7 dB gain at 256QAM"]
    evidence_quote: str = ""


@dataclass
class ModulationPosition:
    """회사별 Modulation Position (LLM 추출 결과)"""
    company: str
    technique_stances: list[TechniqueStance] = field(default_factory=list)
    primary_preference: str = "neutral"  # "GS" | "PS" | "Hybrid" | "QAM-only" | "neutral"
    overall_stance: str = "neutral"
    confidence: str = "medium"  # high/medium/low
    evidence_tdocs: list[str] = field(default_factory=list)
    llm_reasoning: str = ""
    qam_orders: list[str] = field(default_factory=list)  # ["256QAM", "1024QAM"]
    complexity_note: str = ""
    verified: bool = False


@dataclass
class ModulationEvidence:
    """Agreement/Conclusion에서 추출한 modulation evidence"""
    source_id: str
    technique: str
    content_quote: str
    meeting: str
    source_type: str  # "Agreement" | "Conclusion" | "WA"


# ═══════════════════════════════════════════════════════════════
#  인프라 유틸리티 (BW/SCS 리포트와 동일)
# ═══════════════════════════════════════════════════════════════

def get_neo4j_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)


def get_qdrant_client():
    return QdrantClient(host="localhost", port=6333)


def embed_query(collection: str, query: str) -> list[float]:
    """컬렉션에 등록된 로컬 임베딩 모델로 검색 질의를 변환한다."""
    return embed_query_local(collection, query)


def _llm_call(prompt: str, max_tokens: int = 4000) -> str:
    """원래 보고서 프롬프트를 승인 CLI로 실행한다."""
    from approved_report_agent import report_call
    return report_call(prompt, max_tokens=max_tokens)


def _parse_json_with_retry(response: str, prompt: str,
                           company: str, context: str, source: str) -> dict:
    """LLM 응답에서 JSON 파싱. 실패 시 1회 재시도."""
    from approved_report_agent import parse_position_response
    for attempt in range(2):
        try:
            return parse_position_response(response, "modulation-object")
        except (ValueError, AttributeError) as e:
            if attempt == 0:
                print(f"      [WARN] JSON 파싱 실패 ({company}/{context}/{source}): {e}")
                retry_prompt = (prompt + "\n\n중요: 반드시 유효한 JSON만 출력하세요. "
                               "코드블록(```) 없이 { } 만 출력.")
                response = _llm_call(retry_prompt, max_tokens=1200)
                time.sleep(0.5)
            else:
                raise ValueError(f"포지션 JSON 재시도도 실패 ({company}/{context}/{source})") from e


def _fix_llm_heading_level(text: str) -> str:
    text = re.sub(
        r'^다음은\s+.*?(보고서|분석|요약)(입니다|을\s+작성)[^.\n]*[.。]?\s*$',
        '', text, flags=re.MULTILINE
    )
    text = re.sub(
        r'^##\s+.*?(미팅|분석|보고서|Summary|제언|Executive|전략|경쟁|동향|Feature|Decision|Modulation|Lock).*$',
        '', text, flags=re.MULTILINE
    )
    text = re.sub(
        r'^(#{2,3})\s',
        lambda m: '#' * (len(m.group(1)) + 1) + ' ',
        text, flags=re.MULTILINE
    )
    # LLM이 H1(#)을 생성하면 H3(###)로 변환
    text = re.sub(r'^#\s+', '### ', text, flags=re.MULTILINE)
    # 중복 헤딩 패턴 정리: "#### ####" → "####"
    text = re.sub(r'^(#{3,5})\s+#{2,5}\s+', r'\1 ', text, flags=re.MULTILINE)
    return text.strip()


def _strip_llm_tables(text: str) -> str:
    """LLM 출력에서 Markdown 테이블을 제거한다."""
    lines = text.split("\n")
    out = []
    in_table = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") or re.match(r'^\|[-:| ]+\|$', stripped):
            in_table = True
            continue
        if in_table and stripped == "":
            in_table = False
            continue
        in_table = False
        out.append(line)
    return "\n".join(out)


def _company_to_label(company_name: str) -> str | None:
    for label, aliases in ALL_TRACKED.items():
        if company_name in aliases:
            return label
    return None


def _source_to_labels(source_list) -> list[str]:
    """VectorDB source 필드(배열)에서 추적 대상 회사 레이블 추출"""
    if not source_list:
        return []
    labels = []
    for s in source_list:
        for label, aliases in ALL_TRACKED.items():
            if any(alias.lower() in s.lower() for alias in aliases):
                if label not in labels:
                    labels.append(label)
    return labels


# ═══════════════════════════════════════════════════════════════
#  Modulation 전용 유틸리티
# ═══════════════════════════════════════════════════════════════

def _dedup_modulation_positions(positions: list[ModulationPosition]) -> list[ModulationPosition]:
    """회사별 출처를 모으고 상충 stance·인용을 함께 보존한다.

    회의 순서를 입증하는 필드가 없으므로 최신 입장으로 단정하지 않는다.
    서로 다른 primary/overall 값은 neutral 요약으로 두고 개별 기법 근거를 유지한다.
    """
    best = {}
    primary_values = {}
    overall_values = {}
    for p in positions:
        key = p.company
        primary_values.setdefault(key, set()).add(p.primary_preference)
        overall_values.setdefault(key, set()).add(p.overall_stance)
        if key not in best:
            best[key] = p
            continue
        existing = best[key]
        existing.technique_stances.extend(p.technique_stances)
        existing.evidence_tdocs = list(dict.fromkeys(existing.evidence_tdocs + p.evidence_tdocs))
        existing.qam_orders = list(dict.fromkeys(existing.qam_orders + p.qam_orders))
        if p.llm_reasoning and p.llm_reasoning not in existing.llm_reasoning:
            existing.llm_reasoning += " | " + p.llm_reasoning
    for key, pos in best.items():
        unique = {}
        for stance in pos.technique_stances:
            identity = (stance.technique, stance.stance, stance.evidence_quote)
            if identity in unique:
                existing = unique[identity]
                existing.subtypes = list(dict.fromkeys(existing.subtypes + stance.subtypes))
                existing.performance_claims = list(dict.fromkeys(
                    existing.performance_claims + stance.performance_claims))
            else:
                unique[identity] = stance
        pos.technique_stances = list(unique.values())
        if len(primary_values[key]) > 1:
            pos.primary_preference = "neutral"
            pos.verified = False
            pos.llm_reasoning = pos.llm_reasoning.replace("[VERIFIED]", "").replace("[UNVERIFIED]", "")
            pos.confidence = "low"
            pos.llm_reasoning += " [multiple recorded primary preferences; chronology unresolved]"
        if len(overall_values[key]) > 1:
            pos.overall_stance = "neutral"
    return list(best.values())


def _recalculate_modulation_confidence(
    positions: list[ModulationPosition],
) -> list[ModulationPosition]:
    """기법명 기반 confidence 재산출.

    산출 기준:
    - high: 기법명 대조를 마친 Position의 근거 TDoc이 2개 이상 회의를 연결
    - medium: 단일 회의에서만 추출
    - low: UNVERIFIED 마킹 OR TR에서만 간접 추출
    """
    for p in positions:
        if p.primary_preference == "neutral":
            p.confidence = "low"
            continue

        if not p.verified or "[UNVERIFIED]" in p.llm_reasoning:
            p.confidence = "low"
            continue

        # Aggregate agreement is distinct from a company-specific position receipt.
        # 2) TR에서만 추출 → low
        if p.evidence_tdocs and all(td.startswith("TR") for td in p.evidence_tdocs):
            p.confidence = "low"
            continue

        # 3) 근거 TDoc이 2개 이상 회의에 걸쳐 있으면 high
        unique_meetings = set()
        for td in p.evidence_tdocs:
            meeting = TDOC_MEETING_MAP.get(td, "")
            if meeting:
                unique_meetings.add(meeting)
        if len(unique_meetings) >= 2:
            p.confidence = "high"
        else:
            p.confidence = "medium"

    return positions


# ═══════════════════════════════════════════════════════════════
#  Phase A: KG 데이터 수집 (Neo4j) — Modulation 키워드
# ═══════════════════════════════════════════════════════════════

def fetch_6g_tdocs_by_workitem(tx, meetings: list[str]) -> list[dict]:
    r = tx.run("""
        MATCH (t:Tdoc)-[:RELATED_TO]->(wi:WorkItem)
        WHERE wi.workItemCode IN $workitems
        MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
        WHERE m.meetingNumber IN $meetings
        OPTIONAL MATCH (t)-[:REVISED_TO*]->(final:Tdoc)
        WHERE NOT (final)-[:REVISED_TO]->()
        WITH COALESCE(final, t) AS doc, t AS original, m, wi,
             CASE WHEN final IS NOT NULL THEN true ELSE false END AS wasRevised
        MATCH (doc)-[:SUBMITTED_BY]->(c:Company)
        OPTIONAL MATCH (doc)-[:BELONGS_TO]->(ai:AgendaItem)
        RETURN DISTINCT
            doc.tdocNumber AS tdocNumber,
            doc.title AS title,
            doc.status AS status,
            original.tdocNumber AS originalTdoc,
            collect(DISTINCT c.companyName) AS companies,
            m.meetingNumber AS meetingNumber,
            m.meetingNumberInt AS meetingNumberInt,
            coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
            wi.workItemCode AS workItemCode,
            wasRevised
        ORDER BY m.meetingNumberInt DESC
    """, workitems=WORKITEM_6G, meetings=meetings)
    return [dict(rec) for rec in r]


def fetch_6g_tdocs_by_agenda(tx, meetings: list[str]) -> list[dict]:
    """Agenda 11.4.x (Waveform & Modulation) 중심 검색"""
    r = tx.run("""
        MATCH (t:Tdoc)-[:BELONGS_TO]->(ai:AgendaItem)
        WHERE ai.agendaNumber = '11.4' OR ai.agendaNumber STARTS WITH '11.4.'
        MATCH (t)-[:PRESENTED_AT]->(m:Meeting)
        WHERE m.meetingNumberInt >= $minMeeting AND m.meetingNumber IN $meetings
        OPTIONAL MATCH (t)-[:REVISED_TO*]->(final:Tdoc)
        WHERE NOT (final)-[:REVISED_TO]->()
        WITH COALESCE(final, t) AS doc, t AS original, m, ai,
             CASE WHEN final IS NOT NULL THEN true ELSE false END AS wasRevised
        MATCH (doc)-[:SUBMITTED_BY]->(c:Company)
        RETURN DISTINCT
            doc.tdocNumber AS tdocNumber,
            doc.title AS title,
            doc.status AS status,
            original.tdocNumber AS originalTdoc,
            collect(DISTINCT c.companyName) AS companies,
            m.meetingNumber AS meetingNumber,
            m.meetingNumberInt AS meetingNumberInt,
            ai.agendaNumber AS agendaNumber,
            wasRevised
        ORDER BY m.meetingNumberInt DESC
    """, minMeeting=MIN_MEETING_FOR_6G_AGENDA, meetings=meetings)
    return [dict(rec) for rec in r]


def fetch_6g_agreements(tx, meetings: list[str]) -> list[dict]:
    """Modulation 관련 Agreement 검색"""
    r = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        WITH a, m, ai, coalesce(ai.agendaNumber, 'N/A') AS aiNum
        WHERE m.meetingNumber IN $meetings AND (((aiNum = '11.4' OR aiNum STARTS WITH '11.4.') AND m.meetingNumberInt >= $minMeeting)
           OR (m.meetingNumberInt >= $minMeeting AND ANY(kw IN $keywords WHERE a.content CONTAINS kw)))
        OPTIONAL MATCH (a)-[:REFERENCES]->(t:Tdoc)
        OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
        RETURN a.resolutionId AS id,
               COALESCE(a.contentWithEquations, a.content) AS content,
               a.content AS searchContent,
               a.hasFFS AS hasFFS,
               a.hasTBD AS hasTBD,
               a.sequence AS seq,
               aiNum AS agendaNumber,
               m.meetingNumber AS meetingNumber,
               m.meetingNumberInt AS meetingNumberInt,
               collect(DISTINCT t.tdocNumber) AS referencedTdocs,
               collect(DISTINCT c.companyName) AS referencedCompanies
        ORDER BY m.meetingNumberInt DESC, aiNum, a.sequence
    """, keywords=MODULATION_KG_KEYWORDS, minMeeting=MIN_MEETING_FOR_6G_AGENDA, meetings=meetings)
    return [dict(rec) for rec in r]


def fetch_6g_conclusions(tx, meetings: list[str]) -> list[dict]:
    r = tx.run("""
        MATCH (c:Conclusion)-[:MADE_AT]->(m:Meeting)
        OPTIONAL MATCH (c)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        WITH c, m, coalesce(ai.agendaNumber, 'N/A') AS aiNum
        WHERE m.meetingNumber IN $meetings AND (((aiNum = '11.4' OR aiNum STARTS WITH '11.4.') AND m.meetingNumberInt >= $minMeeting)
           OR (m.meetingNumberInt >= $minMeeting AND ANY(kw IN $keywords WHERE c.content CONTAINS kw)))
        RETURN c.resolutionId AS id,
               COALESCE(c.contentWithEquations, c.content) AS content,
               c.content AS searchContent,
               c.hasConsensus AS hasConsensus,
               aiNum AS agendaNumber,
               m.meetingNumber AS meetingNumber,
               m.meetingNumberInt AS meetingNumberInt
        ORDER BY m.meetingNumberInt DESC, aiNum
    """, keywords=MODULATION_KG_KEYWORDS, minMeeting=MIN_MEETING_FOR_6G_AGENDA, meetings=meetings)
    return [dict(rec) for rec in r]


def fetch_6g_working_assumptions(tx, meetings: list[str]) -> list[dict]:
    r = tx.run("""
        MATCH (wa:WorkingAssumption)-[:MADE_AT]->(m:Meeting)
        OPTIONAL MATCH (wa)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        WITH wa, m, coalesce(ai.agendaNumber, 'N/A') AS aiNum
        WHERE m.meetingNumber IN $meetings AND (((aiNum = '11.4' OR aiNum STARTS WITH '11.4.') AND m.meetingNumberInt >= $minMeeting)
           OR (m.meetingNumberInt >= $minMeeting AND ANY(kw IN $keywords WHERE wa.content CONTAINS kw)))
        RETURN wa.resolutionId AS id,
               COALESCE(wa.contentWithEquations, wa.content) AS content,
               wa.content AS searchContent,
               wa.hasFFS AS hasFFS,
               wa.hasTBD AS hasTBD,
               aiNum AS agendaNumber,
               m.meetingNumber AS meetingNumber,
               m.meetingNumberInt AS meetingNumberInt
        ORDER BY m.meetingNumberInt DESC
    """, keywords=MODULATION_KG_KEYWORDS, minMeeting=MIN_MEETING_FOR_6G_AGENDA, meetings=meetings)
    return [dict(rec) for rec in r]


def fetch_tr_6g_status(tx) -> list[dict]:
    r = tx.run("""
        MATCH (tr:TechnicalReport)
        WHERE tr.trNumber CONTAINS '38.760'
           OR tr.trTitle CONTAINS '6G'
        OPTIONAL MATCH (tr)-[:HAS_TR_IMPACT]->(ti:TRImpact{evidenceStatus: 'source_verified'})
        WHERE ti.impactType IN ['NewTS', 'NewSection', 'ExtendSection']
        OPTIONAL MATCH (ti)-[:IMPACTS_SPEC]->(sp:Spec)
        RETURN tr.trNumber AS trNumber,
               tr.trTitle AS trTitle,
               tr.trVersion AS trVersion,
               tr.trStatus AS trStatus,
               tr.scope AS scope,
               tr.conclusions AS conclusions,
               collect(DISTINCT {
                   impactType: ti.impactType,
                   specNumber: sp.specNumber,
                   description: ti.impactDescription
               }) AS impacts
    """)
    return [dict(rec) for rec in r]


def fetch_modulation_sections(tx) -> list[dict]:
    """Phase-3 KG: Modulation 관련 TS Section 계층 정보 검색"""
    r = tx.run("""
        MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
        WHERE sec.sectionTitle =~ '(?i).*(modulation|constellation|mapper|MCS|QAM|OFDM|waveform).*'
        OPTIONAL MATCH (sec)<-[:HAS_SUB_SECTION]-(parent:Section)
        OPTIONAL MATCH (sec)-[:CONTAINS_TABLE]->(t:TSTable)
        RETURN sec.sectionId AS sectionId,
               sec.sectionNumber AS sectionNumber,
               sec.sectionTitle AS sectionTitle,
               sec.level AS level,
               sp.specNumber AS specNumber,
               parent.sectionNumber AS parentSectionNumber,
               parent.sectionTitle AS parentSectionTitle,
               collect(DISTINCT t.tableCaption) AS tables
        ORDER BY sp.specNumber, sec.sectionNumber
    """)
    return [dict(rec) for rec in r]


def extract_kg_data(meetings: list[str]) -> dict:
    """detect_meetings가 선택한 meetingNumber 목록으로 회의별 질의 범위를 제한한다."""
    driver = get_neo4j_driver()
    data = {}
    try:
        with driver.session() as session:
            data["tdocs_by_wi"] = session.execute_read(fetch_6g_tdocs_by_workitem, meetings)
            data["tdocs_by_agenda"] = session.execute_read(fetch_6g_tdocs_by_agenda, meetings)
            data["agreements"] = session.execute_read(fetch_6g_agreements, meetings)
            data["conclusions"] = session.execute_read(fetch_6g_conclusions, meetings)
            data["working_assumptions"] = session.execute_read(fetch_6g_working_assumptions, meetings)
            data["tr_status"] = session.execute_read(fetch_tr_6g_status)
            data["modulation_sections"] = session.execute_read(fetch_modulation_sections)
    finally:
        driver.close()

    seen = set()
    merged_tdocs = []
    for t in data["tdocs_by_wi"] + data["tdocs_by_agenda"]:
        if t["tdocNumber"] not in seen:
            seen.add(t["tdocNumber"])
            merged_tdocs.append(t)
    data["all_6g_tdocs"] = merged_tdocs
    data["6g_tdoc_numbers"] = seen

    # TDoc→회사 매핑
    tdoc_company_map = {}
    for t in merged_tdocs:
        labels = []
        for c in t.get("companies", []):
            lbl = _company_to_label(c)
            if lbl:
                labels.append(lbl)
        tdoc_company_map[t["tdocNumber"]] = labels or [c for c in t.get("companies", [])]
    data["tdoc_company_map"] = tdoc_company_map
    from report_source_metadata import company_tdoc_counts
    data["company_tdoc_counts"] = company_tdoc_counts(
        data["tdocs_by_wi"] + data["tdocs_by_agenda"], _company_to_label)

    return data


# ═══════════════════════════════════════════════════════════════
#  Phase A+: VectorDB 시맨틱 검색 (Modulation 쿼리)
# ═══════════════════════════════════════════════════════════════

def search_tdoc_vectordb(qdrant: QdrantClient,
                          kg_data: dict, meetings: list[str], *,
                          observations: dict | None = None) -> list[dict]:
    """Phase-6 VDB (tdoc_chunks)에서 Modulation 관련 TDoc 본문 검색

    Returns: list[dict] — 단일 리스트 (BW/SCS처럼 param별 분리 없음)
    """
    results = []
    seen_chunks = set()

    for query_text in MODULATION_SEARCH_QUERIES:
        try:
            query_vec = _observe_vdb_call(observations, "ran1_tdoc_chunks", "embedding", embed_query, "ran1_tdoc_chunks", query_text)
        except Exception as e:
            print(f"    [WARN] 임베딩 실패: {query_text[:40]}... → {type(e).__name__}")
            continue

        # Agenda 11.4.x 필터
        try:
            hits = _observe_vdb_call(
                observations, "ran1_tdoc_chunks", "query", qdrant.query_points,
                collection_name="ran1_tdoc_chunks",
                query=query_vec,
                query_filter=Filter(
                    must=[FieldCondition(key="meetingId", match=MatchAny(any=meetings))],
                    should=[
                        FieldCondition(key="agendaItem",
                                       match=MatchValue(value=f"11.4{sfx}"))
                        for sfx in ["", ".1", ".2"]
                    ] + [
                        FieldCondition(key="agendaItem",
                                       match=MatchValue(value=f"11.{i}"))
                        for i in ["1", "2", "3", "3.1", "3.2", "5", "6"]
                    ]
                ),
                limit=20,
                with_payload=True,
            )
        except Exception as e:
            print(f"    [WARN] Qdrant 검색 실패: {type(e).__name__}")
            try:
                hits = _observe_vdb_call(
                    observations, "ran1_tdoc_chunks", "query", qdrant.query_points,
                    collection_name="ran1_tdoc_chunks",
                    query=query_vec,
                    query_filter=Filter(must=[FieldCondition(
                        key="meetingId", match=MatchAny(any=meetings))]),
                    limit=20,
                    with_payload=True,
                )
            except Exception as e2:
                print(f"    [ERROR] Qdrant 완전 실패: {type(e2).__name__}")
                continue

        for hit in hits.points:
            p = hit.payload
            chunk_key = f"{p.get('tdocNumber', '')}_{p.get('chunkId', '')}"
            if chunk_key in seen_chunks:
                continue
            content = p.get("content", "")
            if not content or len(content) < 50:
                continue
            seen_chunks.add(chunk_key)

            results.append({
                "score": round(hit.score, 4),
                "tdocNumber": p.get("tdocNumber", ""),
                "meetingId": p.get("meetingId", ""),
                "source": p.get("source", []),
                "agendaItem": p.get("agendaItem", ""),
                "sectionTitle": p.get("sectionTitle", ""),
                "content": content,
                "query": query_text,
            })

        time.sleep(0.3)

    # 점수 내림차순 정렬, 상위 제한
    results.sort(key=lambda x: -x["score"])
    results = results[:80]

    # ── Stage 2: 미발견 회사 대상 targeted search ──
    tdoc_company_map = kg_data.get("tdoc_company_map", {})
    found_companies = set()
    for chunk in results:
        tdoc_num = chunk.get("tdocNumber", "")
        labels = tdoc_company_map.get(tdoc_num, [])
        if not labels:
            labels = _source_to_labels(chunk.get("source", []))
        for lbl in labels:
            if lbl in ALL_TRACKED:
                found_companies.add(lbl)

    missing_companies = set(ALL_TRACKED.keys()) - found_companies
    if missing_companies:
        print(f"    → Stage 2: {', '.join(sorted(missing_companies))} 미발견 → targeted search")
        for company in missing_companies:
            targeted_query = f"{company} modulation constellation shaping 6G radio"
            try:
                query_vec = _observe_vdb_call(observations, "ran1_tdoc_chunks", "embedding", embed_query, "ran1_tdoc_chunks", targeted_query)
                hits = _observe_vdb_call(
                    observations, "ran1_tdoc_chunks", "query", qdrant.query_points,
                    collection_name="ran1_tdoc_chunks",
                    query=query_vec,
                    query_filter=Filter(
                        must=[FieldCondition(key="meetingId", match=MatchAny(any=meetings))],
                        should=[
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value=f"11.4{sfx}"))
                            for sfx in ["", ".1", ".2"]
                        ]
                    ),
                    limit=10,
                    with_payload=True,
                )
                for hit in hits.points:
                    p = hit.payload
                    chunk_key = f"{p.get('tdocNumber', '')}_{p.get('chunkId', '')}"
                    if chunk_key in seen_chunks:
                        continue
                    content = p.get("content", "")
                    if not content or len(content) < 50:
                        continue
                    seen_chunks.add(chunk_key)
                    results.append({
                        "score": round(hit.score, 4),
                        "tdocNumber": p.get("tdocNumber", ""),
                        "meetingId": p.get("meetingId", ""),
                        "source": p.get("source", []),
                        "agendaItem": p.get("agendaItem", ""),
                        "sectionTitle": p.get("sectionTitle", ""),
                        "content": content,
                        "query": targeted_query,
                    })
                time.sleep(0.3)
            except Exception as e:
                print(f"    [WARN] Stage 2 검색 실패 ({company}): {type(e).__name__}")

    return results


def search_tr_vectordb(qdrant: QdrantClient, *,
                       observations: dict | None = None) -> list[dict]:
    """Phase-9 VDB (tr_sections)에서 TR 38.760-1 Modulation 관련 내용 검색"""
    results = []
    seen = set()

    for query_text in MODULATION_TR_QUERIES:
        try:
            query_vec = _observe_vdb_call(observations, "ran1_tr_sections", "embedding", embed_query, "ran1_tr_sections", query_text)
        except Exception as e:
            print(f"    [WARN] TR 임베딩 실패: {type(e).__name__}")
            continue

        try:
            hits = _observe_vdb_call(
                observations, "ran1_tr_sections", "query", qdrant.query_points,
                collection_name="ran1_tr_sections",
                query=query_vec,
                query_filter=Filter(must=[
                    FieldCondition(key="trNumber",
                                   match=MatchValue(value="38.760-1"))
                ]),
                limit=10,
                with_payload=True,
            )
        except Exception as exc:
            print(f"    [WARN] TR 38.760-1 검색 실패: {type(exc).__name__}")
            continue

        for hit in hits.points:
            p = hit.payload
            if p.get("trNumber") != "38.760-1":
                continue
            sid = p.get("trSectionId", "")
            if sid in seen:
                continue
            text = p.get("text", "")
            if not text or len(text) < 50:
                continue
            seen.add(sid)

            results.append({
                "score": round(hit.score, 4),
                "trSectionId": sid,
                "trNumber": p.get("trNumber", ""),
                "sectionNumber": p.get("sectionNumber", ""),
                "sectionTitle": p.get("sectionTitle", ""),
                "text": text,
            })

        time.sleep(0.3)

    results.sort(key=lambda x: -x["score"])
    return results[:30]


def search_cr_vectordb(qdrant: QdrantClient, *,
                       observations: dict | None = None) -> list[dict]:
    """CR VDB (cr_chunks)에서 Modulation 관련 CR 변경 본문 검색"""
    results = []
    seen = set()

    for query_text in MODULATION_CR_QUERIES:
        try:
            query_vec = _observe_vdb_call(observations, "ran1_cr_chunks", "embedding", embed_query, "ran1_cr_chunks", query_text)
        except Exception as e:
            print(f"    [WARN] CR 임베딩 실패: {type(e).__name__}")
            continue

        try:
            hits = _observe_vdb_call(
                observations, "ran1_cr_chunks", "query", qdrant.query_points,
                collection_name="ran1_cr_chunks",
                query=query_vec,
                limit=10,
                with_payload=True,
            )
        except Exception as error:
            print(f"    [WARN] CR 검색 실패: {type(error).__name__}")
            continue

        for hit in hits.points:
            p = hit.payload
            chunk_id = p.get("chunkId", "")
            if chunk_id in seen:
                continue
            text = p.get("text", "")
            if not text or len(text) < 50:
                continue
            seen.add(chunk_id)

            results.append({
                "score": round(hit.score, 4),
                "chunkId": chunk_id,
                "crNumber": p.get("crNumber", ""),
                "tdocNumber": p.get("tdocNumber", ""),
                "specNumber": p.get("specNumber", ""),
                "sectionTitle": p.get("sectionTitle", ""),
                "text": text,
            })

        time.sleep(0.3)

    results.sort(key=lambda x: -x["score"])
    return results[:20]


def search_ts_baseline(qdrant: QdrantClient, *,
                       observations: dict | None = None) -> list[dict]:
    """TS Section VDB (ts_sections)에서 5G NR Modulation 현행 정의 검색"""
    results = []
    seen = set()

    for query_text in MODULATION_BASELINE_QUERIES:
        try:
            query_vec = _observe_vdb_call(observations, "ran1_ts_sections", "embedding", embed_query, "ran1_ts_sections", query_text)
        except Exception as e:
            print(f"    [WARN] TS Baseline 임베딩 실패: {type(e).__name__}")
            continue

        try:
            hits = _observe_vdb_call(
                observations, "ran1_ts_sections", "query", qdrant.query_points,
                collection_name="ran1_ts_sections",
                query=query_vec,
                limit=10,
                with_payload=True,
            )
        except Exception as error:
            print(f"    [WARN] TS Baseline 검색 실패: {type(error).__name__}")
            continue

        for hit in hits.points:
            p = hit.payload
            sid = p.get("sectionId", "")
            if sid in seen:
                continue
            text = p.get("text", "")
            if not text or len(text) < 50:
                continue
            seen.add(sid)

            results.append({
                "score": round(hit.score, 4),
                "sectionId": sid,
                "specNumber": p.get("specNumber", ""),
                "sectionNumber": p.get("sectionNumber", ""),
                "sectionTitle": p.get("sectionTitle", ""),
                "level": p.get("level", 0),
                "text": text,
            })

        time.sleep(0.3)

    results.sort(key=lambda x: -x["score"])

    # 38.214 §8.x = sidelink MCS → 6G PDSCH/PUSCH baseline과 무관, 제외
    results = [r for r in results
               if not (r.get("specNumber", "") == "38.214"
                       and r.get("sectionNumber", "").startswith("8"))]

    return results[:20]


# ═══════════════════════════════════════════════════════════════
#  Phase A++: 디스크 기반 TDoc 본문 검색 (Modulation 키워드)
# ═══════════════════════════════════════════════════════════════

TDOC_PARSED_BASE = PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / "RAN1"


def detect_meetings(n: int = DEFAULT_N_MEETINGS,
                    agenda_prefixes: list[str] = None) -> dict:
    """최근 N개 회의를 탐색하여 6G TDoc 포함 여부로 분류."""
    if type(n) is not int or n <= 0:
        raise ValueError("탐색 회의 수는 양의 정수여야 합니다")
    if agenda_prefixes is None:
        agenda_prefixes = ["11.4"]

    base = TDOC_PARSED_BASE
    if not base.is_dir():
        return {"included": [], "excluded": [],
                "scan_summary": f"디렉토리 없음: {base}", "n_scanned": 0}

    all_meetings = sorted(
        [d.name for d in base.iterdir() if d.is_dir() and "#" in d.name],
        key=_meeting_sort_key,
        reverse=True,
    )

    target = all_meetings[:n]
    included = []
    excluded = []

    for meeting in target:
        mdir = base / meeting
        six_g_count = 0

        for tdoc_dir in mdir.iterdir():
            cpath = tdoc_dir / "chunks.json"
            if not cpath.is_file():
                continue
            try:
                with open(cpath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                ai = data.get("metadata", {}).get("agendaItem", "")
                if _agenda_matches(ai, agenda_prefixes):
                    six_g_count += 1
            except (json.JSONDecodeError, KeyError):
                continue

        if six_g_count > 0:
            included.append({
                "meeting": meeting,
                "tdoc_count": six_g_count,
                "reason": f"Modulation TDoc {six_g_count}건 존재 (Agenda 11.4.x)",
            })
        else:
            excluded.append({
                "meeting": meeting,
                "tdoc_count": 0,
                "reason": "Modulation 관련 TDoc 없음 (Agenda 11.4.x = 0건)",
            })

    summary = (f"최근 {len(target)}개 회의 탐색 → "
               f"{len(included)}개 포함, {len(excluded)}개 제외")

    return {
        "included": included,
        "excluded": excluded,
        "scan_summary": summary,
        "n_scanned": len(target),
    }


def load_modulation_tdoc_chunks_from_disk(
    meetings: list[str] = None,
    agenda_prefixes: list[str] = None,
    tdoc_company_map: dict[str, list[str]] = None,
) -> list[dict]:
    """디스크에서 modulation 관련 TDoc 청크를 직접 읽어 단일 리스트로 반환.

    BW/SCS와 다른 점:
    - 반환: 단일 list[dict] (2-key dict 아님)
    - 기법별 분류 없음 — LLM이 다기법 stance를 한번에 추출
    - Agenda: ["11.4"] (BW/SCS는 ["11"])
    """
    if meetings is None:
        meetings = ["RAN1#122", "RAN1#122b"]
    if agenda_prefixes is None:
        agenda_prefixes = ["11.4"]

    results = []

    for meeting in meetings:
        mdir = TDOC_PARSED_BASE / meeting
        if not mdir.is_dir():
            print(f"    [WARN] 미팅 디렉토리 없음: {mdir}")
            continue

        for tdoc_dir in sorted(mdir.iterdir()):
            cpath = tdoc_dir / "chunks.json"
            if not cpath.is_file():
                continue

            with open(cpath, "r", encoding="utf-8") as f:
                data = json.load(f)

            meta = data.get("metadata", {})
            ai = meta.get("agendaItem", "")

            # Agenda 11.4.x 필터
            if not _agenda_matches(ai, agenda_prefixes):
                continue

            title = meta.get("title", "")
            source = meta.get("source", [])
            tdoc_num = meta.get("tdocNumber", tdoc_dir.name)

            # TDOC_MEETING_MAP 갱신
            if tdoc_num and tdoc_num not in TDOC_MEETING_MAP:
                TDOC_MEETING_MAP[tdoc_num] = meeting

            # source가 비어있으면 KG tdoc_company_map으로 보강
            if not source and tdoc_company_map:
                kg_companies = tdoc_company_map.get(tdoc_num, [])
                if kg_companies:
                    source = kg_companies

            # 제목 기반 modulation 관련성 판정
            title_lower = title.lower()
            is_mod_title = any(kw.lower() in title_lower for kw in _TITLE_KW_MOD)

            chunks = data.get("chunks", [])
            for ch in chunks:
                content = ch.get("content", "")
                if not content or len(content) < 50:
                    continue

                content_lower = content.lower()

                # 본문 키워드 판정
                has_mod_body = any(kw.lower() in content_lower for kw in _BODY_KW_MOD)

                if is_mod_title or has_mod_body:
                    results.append({
                        "tdocNumber": tdoc_num,
                        "meetingId": meeting,
                        "source": source,
                        "agendaItem": ai,
                        "title": title,
                        "sectionTitle": ch.get("sectionTitle", ""),
                        "content": content,
                        "chunkIndex": ch.get("chunkIndex", 0),
                        "tokenCount": ch.get("tokenCount", 0),
                    })

    return results


# ═══════════════════════════════════════════════════════════════
#  Phase B: LLM Position 추출
# ═══════════════════════════════════════════════════════════════

_MODULATION_EXTRACTION_PROMPT = """당신은 3GPP RAN1 물리계층 표준화 전문가입니다.
아래는 **{company}**가 제출한 6G 관련 TDoc 본문 발췌입니다.
이 텍스트에서 Modulation 관련 기법별 입장(stance)을 추출하세요.

기법 카테고리:
- **GS** (Geometric Shaping): 1D-NUC, 2D-NUC, AI-ML 기반 constellation, NP-NUC
- **PS** (Probabilistic Shaping): PAS+CCDM, PAS+ESS, Arithmetic Coding
- **Hybrid**: GS+PS 조합
- **Higher-QAM**: 4096QAM 등 고차 QAM
- **Enhanced-MCS**: MCS 테이블 재설계

=== TDoc 본문 ===
{chunks_text}

---

**규칙**:
1. 각 기법별로 stance를 추출: "support_study" | "prefer" | "skeptical" | "neutral" | "oppose"
2. 성능 수치는 반드시 **원문 그대로** 인용 (편집/해석 금지)
3. 복잡도 평가는 "low" | "medium" | "high" | "not_mentioned" 중 택1
4. QAM order는 언급된 것만 추출 (예: ["256QAM", "1024QAM"])
5. FL Summary 표가 있으면 표의 회사별 행을 그대로 파싱
6. 텍스트에 명확한 Position이 없으면 technique_stances를 빈 배열로

아래 JSON 형식으로만 응답하세요. JSON만 출력하세요.

```json
{{
  "technique_stances": [
    {{"technique": "GS", "subtypes": ["1D-NUC"], "stance": "support_study", "performance_claims": [], "evidence_quote": "원문 인용"}},
    {{"technique": "PS", "subtypes": ["CCDM"], "stance": "skeptical", "performance_claims": [], "evidence_quote": "원문 인용"}}
  ],
  "primary_preference": "GS",
  "qam_orders": ["256QAM", "1024QAM"],
  "complexity_note": "medium",
  "reasoning": "한국어 요약 (1~2문장)"
}}
```

중요: 반드시 유효한 JSON만 출력하세요. ```json 같은 코드블록 마크업 없이 {{ }} 만 출력."""


def _process_modulation_llm_response(
    parsed: dict,
    company: str,
    tdoc_refs: list[str],
    positions: list[ModulationPosition],
    source_label: str,
) -> None:
    """LLM 응답을 Position으로 변환하고 입력 근거 문서 ID를 중복 없이 보존한다."""
    tdoc_refs = list(dict.fromkeys(tdoc_refs))
    stances_raw = parsed.get("technique_stances", [])
    primary = parsed.get("primary_preference", "neutral")
    qam_orders = parsed.get("qam_orders", [])
    complexity = parsed.get("complexity_note", "not_mentioned")
    reasoning = parsed.get("reasoning", "")[:200]

    if stances_raw:
        technique_stances = []
        for item in stances_raw:
            tech = item.get("technique", "")
            if not tech:
                continue
            technique_stances.append(TechniqueStance(
                technique=tech,
                subtypes=item.get("subtypes", []),
                stance=item.get("stance", "neutral"),
                performance_claims=item.get("performance_claims", []),
                evidence_quote=item.get("evidence_quote", "")[:300],
            ))

        if technique_stances:
            pos = ModulationPosition(
                company=company,
                technique_stances=technique_stances,
                primary_preference=primary,
                overall_stance="",
                confidence="medium",
                evidence_tdocs=tdoc_refs,
                llm_reasoning=reasoning,
                qam_orders=qam_orders,
                complexity_note=complexity,
            )
            positions.append(pos)
            for ts in technique_stances:
                claims_str = "; ".join(ts.performance_claims[:2]) if ts.performance_claims else "-"
                print(f"      {company}: {ts.technique} ({ts.stance}) [{claims_str}]")
        else:
            positions.append(ModulationPosition(
                company=company, technique_stances=[], primary_preference="neutral",
                overall_stance="neutral", confidence="low",
                evidence_tdocs=tdoc_refs,
                llm_reasoning=reasoning or "(Position 미발견)",
            ))
            print(f"      {company}: neutral (stances 파싱 실패)")
    else:
        positions.append(ModulationPosition(
            company=company, technique_stances=[], primary_preference="neutral",
            overall_stance="neutral", confidence="low",
            evidence_tdocs=tdoc_refs,
            llm_reasoning=reasoning or "(Position 미발견)",
        ))
        print(f"      {company}: neutral ({source_label} 기법 stance 미발견)")


def extract_modulation_positions_from_disk_tdocs(
    disk_chunks: list[dict],
    kg_data: dict,
) -> list[ModulationPosition]:
    """디스크 TDoc 본문에서 회사별 Modulation Position을 LLM으로 추출.

    BW/SCS와 다른 점:
    - 입력: 단일 list[dict] (파라미터 key별 dict가 아님)
    - 출력: ModulationPosition (기법별 다중 stance)
    - Agenda: 11.4.x (BW/SCS는 11.x 전체)
    """
    positions: list[ModulationPosition] = []
    tdoc_company_map = kg_data.get("tdoc_company_map", {})

    if not disk_chunks:
        print("    → 디스크 청크 없음")
        return positions

    # 회사별로 chunks 그룹핑
    company_chunks: dict[str, list[dict]] = defaultdict(list)
    for ch in disk_chunks:
        tdoc_num = ch.get("tdocNumber", "")
        source = ch.get("source", [])

        labels = tdoc_company_map.get(tdoc_num, [])
        if not labels:
            labels = _source_to_labels(source)
        if not labels and source:
            labels = source if isinstance(source, list) else [source]

        for lbl in labels:
            company_chunks[lbl].append(ch)

    tracked = {c: chs for c, chs in company_chunks.items()
               if _company_to_label(c) in ALL_TRACKED}

    print(f"    → {len(disk_chunks)} 디스크 청크, "
          f"{len(tracked)} 추적 회사 ({', '.join(sorted(tracked.keys()))})")

    for company, chunks_list in tracked.items():
        # modulation 키워드 밀도 높은 chunk 우선 + 최신 회의 우선
        def _relevance(c):
            ct = c.get("content", "").lower()
            hits = sum(1 for kw in _BODY_KW_MOD if kw.lower() in ct)
            return hits

        chunks_sorted = sorted(
            chunks_list,
            key=lambda c: (_relevance(c), _meeting_sort_key(c.get("meetingId", ""))),
            reverse=True,
        )
        top_chunks = chunks_sorted[:8]

        chunks_text = ""
        tdoc_refs: list[str] = []
        for i, ch in enumerate(top_chunks, 1):
            content = ch["content"][:4000]
            chunks_text += (
                f"\n--- Chunk {i} (TDoc: {ch['tdocNumber']}, "
                f"Meeting: {ch['meetingId']}, "
                f"Section: {ch.get('sectionTitle', 'N/A')}) ---\n"
            )
            chunks_text += content + "\n"
            if ch["tdocNumber"] not in tdoc_refs:
                tdoc_refs.append(ch["tdocNumber"])

        prompt = _MODULATION_EXTRACTION_PROMPT.format(
            company=company, chunks_text=chunks_text,
        )

        response = _llm_call(prompt, max_tokens=3000)
        time.sleep(0.5)

        parsed = _parse_json_with_retry(
            response, prompt, company, "modulation", "disk"
        )

        _process_modulation_llm_response(
            parsed, company, tdoc_refs, positions, "disk"
        )

    return positions


def extract_modulation_positions_from_chunks(
    tdoc_results: list[dict],
    kg_data: dict,
) -> list[ModulationPosition]:
    """VectorDB 검색 결과에서 회사별 Modulation Position을 LLM으로 추출."""
    positions: list[ModulationPosition] = []
    tdoc_company_map = kg_data.get("tdoc_company_map", {})

    if not tdoc_results:
        print("    → VDB 검색 결과 없음")
        return positions

    company_chunks: dict[str, list[dict]] = defaultdict(list)
    for chunk in tdoc_results:
        tdoc_num = chunk.get("tdocNumber", "")
        source = chunk.get("source", [])

        labels = tdoc_company_map.get(tdoc_num, [])
        if not labels:
            labels = _source_to_labels(source)
        if not labels and source:
            labels = source if isinstance(source, list) else [source]

        for lbl in labels:
            company_chunks[lbl].append(chunk)

    print(f"    → {len(tdoc_results)} VDB chunks, {len(company_chunks)} 회사 그룹")

    for company, chunks_list in company_chunks.items():
        if _company_to_label(company) not in ALL_TRACKED:
            continue

        top_chunks = chunks_list[:5]
        chunks_text = ""
        tdoc_refs: list[str] = []
        for i, ch in enumerate(top_chunks, 1):
            content = ch["content"][:3000]
            chunks_text += (
                f"\n--- Chunk {i} (TDoc: {ch['tdocNumber']}, "
                f"Section: {ch.get('sectionTitle', 'N/A')}) ---\n"
            )
            chunks_text += content + "\n"
            if ch["tdocNumber"] not in tdoc_refs:
                tdoc_refs.append(ch["tdocNumber"])

        prompt = _MODULATION_EXTRACTION_PROMPT.format(
            company=company, chunks_text=chunks_text,
        )

        response = _llm_call(prompt, max_tokens=3000)
        time.sleep(0.5)

        parsed = _parse_json_with_retry(
            response, prompt, company, "modulation", "vdb"
        )

        _process_modulation_llm_response(
            parsed, company, tdoc_refs, positions, "vdb"
        )

    return positions


def extract_modulation_positions_from_tr(
    tr_results: list[dict],
    agreements: list[dict],
) -> list[ModulationPosition]:
    """TR 38.760-1 본문 + Agreement 원문에서 Modulation Position을 LLM 추출."""
    positions: list[ModulationPosition] = []

    if not tr_results and not agreements:
        return positions

    # TR 섹션 본문 취합
    tr_text = ""
    for i, sec in enumerate(tr_results[:8], 1):
        text = sec.get("text", "")[:3000]
        tr_text += f"\n--- TR Section {i}: {sec.get('sectionNumber', '')} "
        tr_text += f"{sec.get('sectionTitle', '')} ---\n"
        tr_text += text + "\n"

    # Agreement 원문 중 modulation 관련 (Ambient IoT 제외)
    agr_text = ""
    relevant_agrs = []
    for a in agreements:
        if not _is_modulation_relevant_agenda(a):
            continue
        content = a.get("searchContent", "") or a.get("content", "")
        if any(kw.lower() in content.lower() for kw in MODULATION_KG_KEYWORDS):
            relevant_agrs.append(a)

    for i, a in enumerate(relevant_agrs[:10], 1):
        content = a.get("content", "")[:500]
        agr_text += f"\n--- Agreement [{a['id']}] ({a.get('meetingNumber', '')}) ---\n"
        agr_text += content + "\n"

    if not tr_text and not agr_text:
        return positions

    prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가입니다.

아래는 6G Study Item (TR 38.760-1) 보고서 본문과 RAN1 회의 Agreement 원문입니다.
이 텍스트들에서 **Modulation 기법에 대한 각 회사(NEV)별 Position**을 추출하세요.

분석 대상 회사: Ericsson, Nokia, Huawei, Samsung, ZTE, Qualcomm, MediaTek

기법 카테고리:
- GS (Geometric Shaping): 1D-NUC, 2D-NUC, AI-ML constellation, NP-NUC
- PS (Probabilistic Shaping): CCDM, ESS, AC
- Hybrid: GS+PS 조합
- Higher-QAM: 4096QAM 등
- Enhanced-MCS: MCS 테이블 재설계

=== TR 38.760-1 본문 ===
{tr_text}

=== Agreement 원문 ===
{agr_text}

---

아래 JSON 배열 형식으로 응답하세요. JSON만 출력하세요.

```json
[
  {{
    "company": "Ericsson",
    "technique_stances": [
      {{"technique": "GS", "subtypes": ["1D-NUC"], "stance": "support_study", "performance_claims": [], "evidence_quote": "원문 인용"}}
    ],
    "primary_preference": "GS",
    "qam_orders": ["256QAM"],
    "complexity_note": "medium",
    "reasoning": "한국어 설명"
  }},
  {{
    "company": "consensus",
    "technique_stances": [
      {{"technique": "GS", "subtypes": [], "stance": "agreement", "performance_claims": [], "evidence_quote": "합의 원문"}}
    ],
    "primary_preference": "GS",
    "reasoning": "RAN1 Agreement에서 합의된 내용"
  }}
]
```

규칙:
- 텍스트에 명시적으로 언급된 내용만 추출. 추측하지 마세요.
- 회사명이 텍스트에 없으면 포함하지 마세요.
- 합의된 내용은 company="consensus"로 표기하세요.
- 성능 수치는 원문 그대로 인용."""

    response = _llm_call(prompt, max_tokens=3000)
    time.sleep(1)

    from approved_report_agent import parse_position_response
    parsed_list = parse_position_response(response, "modulation-array")

    for item in parsed_list:
        company = item.get("company", "")
        if not company:
            continue

        stances_raw = item.get("technique_stances", [])
        technique_stances = []
        for s in stances_raw:
            tech = s.get("technique", "")
            if not tech:
                continue
            technique_stances.append(TechniqueStance(
                technique=tech,
                subtypes=s.get("subtypes", []),
                stance=s.get("stance", "neutral"),
                performance_claims=s.get("performance_claims", []),
                evidence_quote=s.get("evidence_quote", "")[:300],
            ))

        positions.append(ModulationPosition(
            company=company,
            technique_stances=technique_stances,
            primary_preference=item.get("primary_preference", "neutral"),
            overall_stance=item.get("primary_preference", "neutral"),
            confidence=item.get("confidence", "medium"),
            evidence_tdocs=["TR 38.760-1"],
            llm_reasoning=item.get("reasoning", "")[:200],
            qam_orders=item.get("qam_orders", []),
            complexity_note=item.get("complexity_note", "not_mentioned"),
        ))

    print(f"    → TR+Agreement: {len(positions)} positions extracted")
    return positions


# ═══════════════════════════════════════════════════════════════
#  Phase B+: 교차 검증 (동의어 사전 기반)
# ═══════════════════════════════════════════════════════════════

def _find_chunks_by_tdoc(tdoc_number: str, disk_chunks: list[dict],
                          tdoc_results: list[dict]) -> list[dict]:
    """disk_chunks와 tdoc_results에서 특정 TDoc의 청크를 찾아 반환.

    BW/SCS와 다른 점: param_key 파라미터 없음 (단일 리스트).
    """
    found = []
    for ch in disk_chunks:
        if ch.get("tdocNumber", "") == tdoc_number:
            found.append(ch)
    for ch in tdoc_results:
        if ch.get("tdocNumber", "") == tdoc_number:
            found.append(ch)
    return found


def verify_modulation_positions(
    positions: list[ModulationPosition],
    disk_chunks: list[dict],
    tdoc_results: list[dict],
) -> list[ModulationPosition]:
    """동의어 사전 기반 교차 검증.

    BW/SCS와 다른 점:
    - 숫자+단위 regex → TECHNIQUE_SYNONYMS 기반 alias 매칭
    - "NUC"뿐 아니라 "non-uniform constellation"도 매칭
    """
    verified_count = 0
    unverified_count = 0

    for p in positions:
        # 이전 실행의 대조 표식은 현재 원문 확인 결과로 갱신한다.
        p.verified = False
        p.llm_reasoning = p.llm_reasoning.replace("[VERIFIED]", "").replace("[UNVERIFIED]", "").strip()
        if p.primary_preference == "neutral":
            continue

        canonical = _normalize_technique(p.primary_preference)
        if not canonical:
            p.llm_reasoning = "[UNVERIFIED] " + p.llm_reasoning
            p.confidence = "low"
            unverified_count += 1
            continue

        # evidence_tdocs 원문에서 기법 alias 존재 확인
        value_found = False
        for tdoc in p.evidence_tdocs:
            chunks = _find_chunks_by_tdoc(tdoc, disk_chunks, tdoc_results)
            for ch in chunks:
                if _text_contains_technique(ch.get("content", ""), canonical):
                    value_found = True
                    break
            if value_found:
                break

        if value_found:
            verified_count += 1
            p.verified = True
            if "[VERIFIED]" not in p.llm_reasoning and "[UNVERIFIED]" not in p.llm_reasoning:
                p.llm_reasoning = "[VERIFIED] " + p.llm_reasoning
        else:
            unverified_count += 1
            p.verified = False
            p.confidence = "low"
            if "[UNVERIFIED]" not in p.llm_reasoning:
                p.llm_reasoning = "[UNVERIFIED] " + p.llm_reasoning

    na_count = sum(1 for p in positions if p.primary_preference == "neutral")
    print(f"    → 검증 결과: {verified_count} verified, {unverified_count} unverified, {na_count} neutral (skip)")
    return positions


# ═══════════════════════════════════════════════════════════════
#  Phase C: 수렴도 계산 (정성 평가)
# ═══════════════════════════════════════════════════════════════

def compute_modulation_convergence(kg_data: dict) -> dict:
    """Modulation 주제 전체에 대한 정성 수렴도 판정.

    BW/SCS와 다른 점:
    - 파라미터별이 아닌 단일 주제 전체 판정
    - Agreement 소수이므로 정량 스칼라 대신 정성 Green/Yellow/Red
    - STRICT 키워드 사용: "QAM" 단독 매칭 방지 (모든 PHY 문서에 존재)
    """
    keywords = MODULATION_STRICT_KEYWORDS

    def _matches(text: str) -> bool:
        if not text:
            return False
        return any(kw.lower() in text.lower() for kw in keywords)

    agr_count = sum(1 for a in kg_data.get("agreements", [])
                    if _is_modulation_relevant_agenda(a)
                    and _matches(a.get("searchContent", "") or a.get("content", "")))
    ffs_count = sum(1 for a in kg_data.get("agreements", [])
                    if _is_modulation_relevant_agenda(a)
                    and _matches(a.get("searchContent", "") or a.get("content", ""))
                    and a.get("hasFFS"))
    con_count = sum(1 for c in kg_data.get("conclusions", [])
                    if _is_modulation_relevant_agenda(c)
                    and _matches(c.get("searchContent", "") or c.get("content", "")))
    wa_count = sum(1 for w in kg_data.get("working_assumptions", [])
                   if _is_modulation_relevant_agenda(w)
                   and _matches(w.get("searchContent", "") or w.get("content", "")))

    total = agr_count + con_count + wa_count

    # 정성 판정
    if agr_count >= 3 and ffs_count == 0:
        readiness = "🟢 Green"
        score = 0.85
    elif agr_count >= 1:
        readiness = "🟡 Yellow"
        score = 0.50
    else:
        readiness = "🔴 Red"
        score = 0.20

    # FFS가 있으면 점수 하향
    if ffs_count > 0:
        score = max(0.1, score - ffs_count * 0.1)
        if readiness == "🟢 Green":
            readiness = "🟡 Yellow"

    narrative = (
        f"선택한 회의의 조회 결과에서 Modulation 관련 Agreement {agr_count}건"
        f"(FFS {ffs_count}건 포함), Conclusion {con_count}건, "
        f"WA {wa_count}건이 존재합니다. "
    )
    if readiness.startswith("🟢"):
        narrative += "관련 Agreement 3건 이상·FFS 0건이라는 집계 기준에 따라 Green으로 분류합니다."
    elif readiness.startswith("🟡"):
        narrative += "관련 Agreement가 1건 이상인 집계 기준에 따라 Yellow로 분류합니다."
    else:
        narrative += "이 조회 범위에서 관련 Agreement가 0건인 집계 기준에 따라 Red로 분류합니다."

    return {
        "parameter": "Modulation (GS vs PS)",
        "agreement_count": agr_count,
        "wa_count": wa_count,
        "ffs_count": ffs_count,
        "conclusion_count": con_count,
        "total_resolution": total,
        "score": round(score, 2),
        "readiness": readiness,
        "narrative": narrative,
    }


# ═══════════════════════════════════════════════════════════════
#  Phase C+: Evidence 추출 (동의어 사전 기반)
# ═══════════════════════════════════════════════════════════════

def build_modulation_evidence(kg_data: dict) -> list[ModulationEvidence]:
    """Agreement/Conclusion/WA 원문에서 Modulation 기법 키워드 매칭으로 Evidence 추출.

    Word boundary 적용: 짧은 alias(≤4자)는 \\b 매칭 사용하여 오탐 방지.
    Ambient IoT(Agenda 9.4.x) 제외: D2R/R2D/OOK 변조는 6G constellation shaping과 무관.
    """
    evidences: list[ModulationEvidence] = []

    for source_type, source_key in [
        ("Agreement", "agreements"),
        ("Conclusion", "conclusions"),
        ("WA", "working_assumptions"),
    ]:
        for item in kg_data.get(source_key, []):
            content = item.get("content", "") or item.get("searchContent", "")
            if not content:
                continue

            # 화이트리스트 필터: 11.4.x/10.4.x Agenda만 포함
            if not _is_modulation_relevant_agenda(item):
                continue

            for canonical, info in TECHNIQUE_SYNONYMS.items():
                aliases = info["aliases"]
                matched_alias = ""
                for alias in aliases:
                    pattern = _ALIAS_WB_PATTERNS.get(alias.lower())
                    if pattern and pattern.search(content):
                        matched_alias = alias
                        break

                if matched_alias:
                    # 매칭 위치 근처 컨텍스트 추출
                    m = _ALIAS_WB_PATTERNS[matched_alias.lower()].search(content)
                    if m:
                        idx = m.start()
                    else:
                        idx = 0
                    start = max(0, idx - 100)
                    end = min(len(content), idx + len(matched_alias) + 100)
                    context = content[start:end].strip()

                    evidences.append(ModulationEvidence(
                        source_id=item.get("id", ""),
                        technique=canonical,
                        content_quote=context[:200],
                        meeting=item.get("meetingNumber", ""),
                        source_type=source_type,
                    ))

    tech_summary = ", ".join(
        f"{t}: {sum(1 for e in evidences if e.technique == t)}"
        for t in TECHNIQUE_SYNONYMS
        if any(e.technique == t for e in evidences)
    )
    print(f"    → Modulation Evidence: {len(evidences)}건 ({tech_summary})")
    return evidences


# ═══════════════════════════════════════════════════════════════
#  Phase D: LLM 보고서 섹션 생성
# ═══════════════════════════════════════════════════════════════

def generate_modulation_lock_in_recommendation(
    positions: list[ModulationPosition],
    convergence: dict,
    kg_data: dict,
) -> str:
    """LLM: §1 Lock-in 권고 — GS vs PS vs Hybrid 권고 + 기법별 회사 수 + 성능 트레이드오프."""

    # --- 기법별 지지 회사 집계 ---
    technique_supporters: dict[str, list[str]] = defaultdict(list)
    technique_skeptics: dict[str, list[str]] = defaultdict(list)
    performance_claims_all: list[str] = []
    # V/U 매핑: 회사명 → "V" or "U"
    company_verified: dict[str, str] = {}

    for pos in positions:
        if pos.primary_preference == "neutral" and not pos.technique_stances:
            continue
        company_verified[pos.company] = "V" if pos.verified else "U"
        for ts in pos.technique_stances:
            if ts.stance in ("support_study", "prefer"):
                if pos.company not in technique_supporters[ts.technique]:
                    technique_supporters[ts.technique].append(pos.company)
            elif ts.stance in ("skeptical", "oppose"):
                if pos.company not in technique_skeptics[ts.technique]:
                    technique_skeptics[ts.technique].append(pos.company)
            for claim in ts.performance_claims:
                performance_claims_all.append(
                    f"  - [{ts.technique}] {pos.company}: {claim}")

    def _tag_companies(companies: list[str]) -> str:
        """회사명에 V/U 태그를 붙여 반환."""
        shown = ", ".join(f"{c}({company_verified.get(c, 'U')})" for c in companies[:7])
        if len(companies) > 7:
            shown += f" 외 {len(companies) - 7}사"
        return shown

    tech_lines = []
    for tech in ["GS", "PS", "Hybrid", "Higher-QAM", "Enhanced-MCS"]:
        sups = technique_supporters.get(tech, [])
        skeps = technique_skeptics.get(tech, [])
        tech_lines.append(
            f"- **{tech}**: 지지 {len(sups)}사 ({_tag_companies(sups)}) / "
            f"회의적 {len(skeps)}사 ({_tag_companies(skeps)})")

    # 기법별 대표 주장 1건씩만 (§2에서 상세 분석)
    claims_by_tech: dict[str, str] = {}
    for claim_line in performance_claims_all:
        tech_key = claim_line.split("]")[0].replace("  - [", "")
        if tech_key not in claims_by_tech:
            claims_by_tech[tech_key] = claim_line
    claims_text = "\n".join(claims_by_tech.values()) if claims_by_tech else "(성능 주장 미발견)"

    # --- 수렴도 ---
    conv_line = (f"- {convergence['parameter']}: 수렴도 {convergence['score']} "
                 f"({convergence['readiness']}), "
                 f"Agreement {convergence['agreement_count']}건, "
                 f"FFS {convergence['ffs_count']}건")

    prompt = f"""당신은 3GPP 표준 전략 컨설턴트입니다.
Pre-6G 칩 설계를 위해 Modulation feature lock-in 의사결정을 지원합니다.

## 기법 약어 정의 (반드시 아래 의미로 사용)
- GS = Geometric Shaping (Constellation 점 배치 최적화, 예: 1D-NUC, 2D-NUC)
- PS = Probabilistic Shaping (전송 확률 분포 최적화, 예: PAS+CCDM, ESS)
- Hybrid = GS+PS 결합

## 기법별 지지 현황 (프로그래밍적 산출)
{chr(10).join(tech_lines)}

## 성능 주장 (기법별 대표 1건 — 상세는 §2에서 분석)
{claims_text}

## 합의 수렴도
{conv_line}

## 비즈니스 컨텍스트
- 선택 회의에서 확인한 근거를 바탕으로 모뎀 Tx/Rx 설계의 검토 조건을 정리
- 적용 기법의 복잡도와 현행 규격은 회수한 원문·설계 조건과 함께 확인
- 설계 마감일과 사업 일정은 사용자가 별도로 제공하는 조건

---

**Modulation Lock-in 권고를 산문 형태로 작성하세요.**

### 필수 포함 항목:
1. **종합 권고 (첫 단락)**: "표준화 전망"과 "칩 설계 권고"를 분리하세요.
   - **표준화 전망**: 데이터 기반으로 향후 어떤 방향(GS/PS/Hybrid)으로 수렴할 가능성이 높은지
     - 중요: Agreement 원문이 "study/evaluation framework 합의"인지 "방향성 확정"인지 구분하세요.
     - "~에 대한 연구가 합의되었다"(팩트)와 "~로 수렴할 가능성이 높다"(Position 기반 추정)를 문장 레벨에서 분리하세요.
   - **칩 설계 권고**: 현 시점에서 칩 아키텍처에 반영할 구체적 방향
     - 아래 Lock-in 레벨 중 어느 단계를 권고하는지 명시하세요:
       - **Hard lock-in**: Demapper/LUT 구조를 특정 기법에 맞춰 고정
       - **Soft lock-in**: Constellation/labeling을 SW 테이블로 교체 가능한 유연 구조
       - **No lock-in**: Baseline(uniform QAM)만 구현, 추후 업데이트 대비
   - 이 두 가지가 논리적으로 연결되어야 합니다.
2. **기법별 상세 분석**: 각 기법의 장단점 + 지지 회사 + 성능 수치
   - **톤 한정**: 지지/회의적 현황은 "입력에 명시된 분석 대상 회의에서 추출된 Position 기준" 관측 결과임을 명시하세요. 단정형("X사가 회의적이다") 대신 한정형("현재 데이터에서 X사는 회의적 입장으로 관측됩니다")을 사용하세요.
   - **출현 대조 표시**: V/U는 Primary 기법명의 원문 출현 확인/미확인입니다. 회사별 입장·성능 수치 검증과 구분하여 표기하고, 모든 성능 주장은 인용 원문의 조건을 함께 확인하도록 안내하세요.
   - **Hybrid 서술 주의**: 부록 B의 실제 Primary와 technique stance를 각각 확인하고, 명시된 회사와 기법만 서술하세요.
     "Primary preference(전략 선호)"와 "technique stance(기법별 기술 입장)"를 구분하여 서술하세요.
   - **성능 수치 caveat**: 회사별 성능 주장은 서로 다른 시뮬레이션 조건(채널/MIMO/HARQ)에서 측정된 것이므로, 직접 비교가 아닌 개별 참고 수치로 제시하세요.
   - **주장 귀속**: 특정 회사의 성능 주장(예: "복잡도 없이 성능 향상")을 서술할 때는 반드시 "X사에 따르면" 또는 "X사는 ~주장"으로 출처를 밝히세요. 다수 회사가 동일 주장을 하는 경우에만 일반화("다수 회사가 ~주장")를 허용합니다.
   - **조건부 지지 표현**: 특정 기법의 하위 유형(예: GS의 1D-NUC vs 2D-NUC)에 대해 stance가 다른 경우, "X사는 A에 긍정적이나 B의 복잡도를 지적" 등 뉘앙스를 반영하세요. 단순히 "지지 N사"로만 서술하지 마세요.
3. **수렴도 해석**: 아래 두 지표를 구분하세요.
   - **표준화 수렴도**: 전체 방향(GS vs PS vs Hybrid)에 대한 합의 수준
   - **기술 성숙도**: 개별 기술(GS, PS)의 벤더 지지도·성능 evidence 축적 수준
   (예: 표준화 수렴도=낮음, GS 기술 성숙도=높음 → 둘 다 맞는 말)
   ⚠ 수렴도 해석에서도 **주장 귀속** 규칙을 적용하세요. "복잡도 증가 없이 성능 향상"처럼 특정 기법의 장점을 기술할 때 반드시 "X사에 따르면"으로 출처를 명시하세요.
4. **신뢰 등급**: [HIGH] = 다수 회사 수렴 + Agreement / [MEDIUM] = Position 존재하나 발산 / [LOW] = 데이터 부족

### 규칙:
- 위 데이터의 수치/회사명만 사용
- 산문 중심, -습니다/-입니다 경어체
- Markdown #### 소제목 사용 (H2, H3 사용 금지 — 본문 구조와 충돌)"""

    return _llm_call(prompt, max_tokens=5000)


def generate_modulation_company_analysis(
    positions: list[ModulationPosition],
    kg_data: dict,
) -> str:
    """LLM: §2 핵심사 심층 분석 — 회사별 GS/PS 입장 서사."""

    company_map: dict[str, list[str]] = {}
    for pos in positions:
        if (pos.primary_preference == "neutral" and not pos.technique_stances) or pos.company == "consensus":
            continue
        v_tag = "V" if pos.verified else "U"
        lines = [f"  - Primary: {pos.primary_preference} (confidence: {pos.confidence}, 검증: {v_tag})"]
        for ts in pos.technique_stances:
            claims = "; ".join(ts.performance_claims[:2]) if ts.performance_claims else "-"
            icon = STANCE_ICON.get(ts.stance, "➖")
            lines.append(f"  - {ts.technique}: {ts.stance} ({icon}) [claims: {claims}]")
        if pos.qam_orders:
            lines.append(f"  - QAM orders: {', '.join(pos.qam_orders)}")
        if pos.complexity_note and pos.complexity_note != "not_mentioned":
            lines.append(f"  - Complexity: {pos.complexity_note}")
        lines.append(f"  - TDocs: {', '.join(pos.evidence_tdocs[:3])}")
        if pos.llm_reasoning:
            clean_reason = pos.llm_reasoning.replace("[VERIFIED] ", "").replace("[UNVERIFIED] ", "")
            lines.append(f"  - 근거: \"{clean_reason[:200]}\"")
        company_map.setdefault(pos.company, []).extend(lines)

    company_text = ""
    for company in sorted(company_map.keys()):
        company_text += f"\n### {company}\n" + "\n".join(company_map[company]) + "\n"
    if not company_text:
        company_text = "(회사별 Position 미발견)"

    # 회사별 TDoc 활동량
    company_mentions = kg_data.get("company_tdoc_counts", {})
    mention_lines = [f"- {c}: TDoc {n}건" for c, n in
                     sorted(company_mentions.items(), key=lambda x: -x[1])[:10]]

    prompt = f"""당신은 3GPP 표준 전략 분석가입니다.
아래는 핵심사의 Modulation Position을 본문에서 추출한 결과입니다.

## 기법 정의 (반드시 아래 약어를 사용하세요)
- **GS** = Geometric Shaping (Constellation 점 배치를 비균등하게 최적화하는 기법)
- **PS** = Probabilistic Shaping (전송 확률 분포를 최적화하는 기법, PAS/CCDM/ESS 등)
- **Hybrid** = GS + PS 결합
- **Higher-QAM** = 4096QAM 등 고차 균등 QAM
- **Enhanced-MCS** = MCS 테이블 재설계
주의: GS는 "Generalized Spatial"이 아닙니다. PS는 "Precoding-based Spatial"이나 "Permutation"이 아닙니다.

## 회사별 Position
{company_text}

## 선택 회의의 6G TDoc 제출 활동량 (KG 기반, 회사별 distinct 문서 수)
{chr(10).join(mention_lines) if mention_lines else "(데이터 없음)"}

---

**핵심사 심층 분석을 산문(narrative) 형태로 작성하세요.**

### 필수 포함 항목:
1. **개요** (1단락): GS vs PS 진영 구도
1-1. **회사×기법 Stance 요약 테이블**: 개요 바로 뒤에 아래 형식으로 회사별 stance를 테이블로 정리하세요.
     | 회사 | GS | PS | Higher-QAM | Enhanced-MCS | Primary |
     각 셀의 stance→아이콘 매핑: support_study/prefer → ✅, skeptical/oppose → ❌, neutral 또는 해당 기법이 Position 데이터에 없으면 → ➖. 위 Position 데이터의 technique_stances를 1:1로 매핑하세요. 데이터에 있는 stance를 ➖로 바꾸거나, 없는 stance를 ✅/❌로 채우지 마세요.
2. **회사별 분석** (각 1~2단락): GS/PS stance + 성능 주장 + TDoc 인라인 인용
3. **수렴/발산 포인트**: 어떤 기법에서 의견이 모이고 갈리는지
4. **전략적 시사점** (1단락): 어떤 회사의 움직임을 주시해야 하는지

### 규칙:
- 위 데이터에 명시된 수치/TDoc/회사명만 사용
- 지지/회의적 서술은 입력 Position과 분석 대상 회의 범위를 명시. 향후 변동 가능성 언급.
- U(Unverified) Position 회사 인용 시 "(Position: Unverified)" 표시.
- 산문 중심, -습니다/-입니다 경어체
- Markdown #### 소제목 사용 (H2, H3 사용 금지 — 본문 구조와 충돌)"""

    return _llm_call(prompt, max_tokens=5000)


def generate_modulation_risk_assessment(
    kg_data: dict,
    positions: list[ModulationPosition],
    convergence: dict,
) -> str:
    """LLM: §3 리스크 평가 & 타임라인."""

    pos_lines = []
    for pos in positions:
        if pos.primary_preference == "neutral" and not pos.technique_stances:
            continue
        tdocs = ", ".join(pos.evidence_tdocs[:2])
        tech_str = "/".join(ts.technique for ts in pos.technique_stances[:3])
        pos_lines.append(
            f"- [{tdocs}] {pos.company}: {pos.primary_preference} ({tech_str})")

    conv_line = (f"- {convergence['parameter']}: 수렴도 {convergence['score']} "
                 f"({convergence['readiness']})")

    # 기법별 stance 요약표 (LLM 환각 방지용 — 데이터 기반 사실만 전달)
    from collections import defaultdict as _defaultdict
    _tech_sup: dict[str, list[str]] = _defaultdict(list)
    _tech_skep: dict[str, list[str]] = _defaultdict(list)
    for pos in positions:
        if pos.primary_preference == "neutral" and not pos.technique_stances:
            continue
        for ts in pos.technique_stances:
            if ts.stance in ("support_study", "prefer"):
                if pos.company not in _tech_sup[ts.technique]:
                    _tech_sup[ts.technique].append(pos.company)
            elif ts.stance in ("skeptical", "oppose"):
                if pos.company not in _tech_skep[ts.technique]:
                    _tech_skep[ts.technique].append(pos.company)
    stance_lines = []
    for tech in ["GS", "PS", "Hybrid", "Higher-QAM", "Enhanced-MCS"]:
        sups = _tech_sup.get(tech, [])
        skeps = _tech_skep.get(tech, [])
        stance_lines.append(
            f"| {tech} | {', '.join(sups) if sups else '없음'} ({len(sups)}사) "
            f"| {', '.join(skeps) if skeps else '없음'} ({len(skeps)}사) |")
    stance_table = ("| 기법 | 지지 회사 | 회의적 회사 |\n"
                    "|------|----------|------------|\n"
                    + "\n".join(stance_lines))

    prompt = f"""당신은 3GPP 표준화 전략 컨설턴트입니다.
아래는 6G Modulation에 대한 Position Analysis 결과입니다.

## 기법 정의 (반드시 아래 약어를 사용하세요)
- **GS** = Geometric Shaping (Constellation 점 배치를 비균등하게 최적화하는 기법)
- **PS** = Probabilistic Shaping (전송 확률 분포를 최적화하는 기법, PAS/CCDM/ESS 등)
- **Hybrid** = GS + PS 결합
- **Higher-QAM** = 4096QAM 등 고차 균등 QAM
- **Enhanced-MCS** = MCS 테이블 재설계
주의: GS는 "Generalized Spatial"이 아닙니다. PS는 "Precoding-based Spatial"이나 "Permutation"이 아닙니다.

## 합의 수렴도
{conv_line}

## 기법별 Stance 요약 (프로그래밍적 산출 — 사실)
{stance_table}

## NEV Position (TDoc 본문 LLM 추출)
{chr(10).join(pos_lines) if pos_lines else "(명시적 Position 미발견)"}

## 배경
- 선택한 회의의 기법별 입장과 합의를 바탕으로 설계 검토 조건을 정리
- 설계 마감일·미래 회의 일정·복잡도 수치는 제공된 근거와 사용자 조건에 한정

---

위 데이터를 바탕으로 **리스크 평가 & 타임라인**을 한국어 산문으로 작성하세요.

### 구성:
1. **데이터 신뢰도 계층** (1단락): KG 원문 근거와 에이전트의 해석을 구분
2. **합의 타임라인 리스크** (1~2단락): 초기 단계 + lock-in 갭
3. **시나리오 분석** (Best/Base/Worst):
   - 각 시나리오에서 언급하는 회사별 입장은 위 'Stance 요약' 테이블에 근거해야 합니다.
   - 위 테이블에서 **지지/회의적 회사가 0사인 기법**을 "X사가 제안/지지"로 서술하면 안 됩니다.
   - 각 시나리오가 성립할 조건과 이를 확인할 원문을 명시하세요. 수렴도 점수를 시나리오 확률로 변환하지 마세요.
   - 조건별 검토 근거를 아래 프레임으로 간략히 제시하되, 3개 시나리오의 근거를 **테이블 1개**로 요약하세요:
     | 근거 | Best | Base | Worst |
     |------|------|------|-------|
     | (a) 벤더 지지 분포 | ... | ... | ... |
     | (b) FFS 비율 | ... | ... | ... |
     | (c) 구현 복잡도 | ... | ... | ... |
     | (d) NR 호환성 | ... | ... | ... |
     시나리오 본문에서는 핵심 서사만 기술하고, (a)~(d)를 bullet으로 반복하지 마세요.
   - **3GPP 맥락 제약**: 3GPP는 단일 표준 기구이므로 "시장 파편화"(각 벤더가 독자 기술 추진)는 비현실적입니다. Worst case는 "합의 지연으로 인한 표준화 미확정 및 칩 설계 불확실성 장기화"로 프레이밍하세요. "파편화" 대신 "지연/미확정/보류" 용어를 사용하세요.
4. **리스크 완화 전략**: 설계 유연성 확보 방안
5. **모니터링 포인트**: 다음 회의에서 주시할 사항
6. **후속 확인 항목**: 원문으로 확인한 사실과 설계 가정, 추가 확인할 복잡도·호환성 조건을 구분하세요.

### 규칙:
- 위 데이터의 수치/TDoc 번호만 사용. **데이터에 없는 사실을 추가하지 마세요.**
- 산문 중심, -습니다/-입니다 경어체
- Markdown #### 소제목 사용 (H2, H3 사용 금지 — 본문 구조와 충돌)"""

    return _llm_call(prompt, max_tokens=5000)


def generate_modulation_baseline_section(
    ts_baseline_results: list[dict],
    modulation_sections: list[dict],
) -> str:
    """LLM: §4 현행 NR Modulation Baseline (TS 38.211/214)."""

    # Phase-3 KG 섹션 목록
    kg_lines = []
    for s in modulation_sections[:15]:
        tables = ", ".join(s.get("tables", [])[:2]) or "—"
        kg_lines.append(
            f"- [{s.get('specNumber', '')}] §{s.get('sectionNumber', '')} "
            f"\"{s.get('sectionTitle', '')}\" Tables: {tables}")

    # Phase-7 VDB 검색 결과 (spec 원문 발췌)
    spec_excerpts = []
    for ch in ts_baseline_results[:8]:
        preview = ch.get("text", "")[:500].replace("\n", " ")
        spec_excerpts.append(
            f"[{ch.get('specNumber', '')}] §{ch.get('sectionNumber', '')} "
            f"\"{ch.get('sectionTitle', '')}\" (score {ch.get('score', 0)}):\n  {preview}")

    prompt = f"""당신은 3GPP NR 물리계층 전문가입니다.
아래는 현행 5G NR 규격(TS 38.211~215)에서 Modulation을 정의하는 섹션 정보입니다.

## 기법 정의 (반드시 아래 약어를 사용하세요)
- **GS** = Geometric Shaping (Constellation 점 배치를 비균등하게 최적화하는 기법)
- **PS** = Probabilistic Shaping (전송 확률 분포를 최적화하는 기법, PAS/CCDM/ESS 등)
- **Hybrid** = GS + PS 결합
- **Higher-QAM** = 4096QAM 등 고차 균등 QAM
- **Enhanced-MCS** = MCS 테이블 재설계
주의: GS는 "Generalized Spatial"이 아닙니다. PS는 "Precoding-based Spatial"이나 "Permutation"이 아닙니다.

## Phase-3 KG: Modulation 관련 TS Section 계층
{chr(10).join(kg_lines) if kg_lines else "(미발견)"}

## Phase-7 VDB: TS Spec 원문 발췌
{chr(10).join(spec_excerpts) if spec_excerpts else "(미발견)"}

---

위 데이터를 바탕으로 **5G NR Modulation Baseline** 섹션을 한국어로 작성하세요.

### 구성:
1. **Constellation Mapping 현행 정의**: 회수한 TS의 절·release와 실제 본문을 인용
2. **MCS 테이블 현행 정의**: TS 38.214 MCS Table 구성 (PDSCH/PUSCH 위주)
3. **6G 확장 포인트**: 현행 NR 구조에서 GS/PS/Enhanced-MCS가 어느 부분을 변경하는지
   - 이 부분은 간결하게 3~5줄로 작성. 각 기법이 NR의 어떤 모듈에 영향을 미치는지만.
   - **반드시 완전한 문장으로 끝내세요. 문장이 잘리면 안 됩니다.**

### 규칙:
- 위 데이터에 명시된 수치와 섹션 번호만 사용
- TS 38.xxx §x.x.x 형식 출처 명시
- -습니다/-입니다 경어체
- **PDSCH/PUSCH MCS 테이블에 집중하세요.**
- **다음 키워드는 절대 언급하지 마세요: sl-Additional-MCS-Table, sl-MCS-Table, sidelink MCS, §8.1.3.1, §8.1.3, Table 8.1.3.1. 이것들은 sidelink 전용이며 본 분석과 무관합니다.**
- **존재하지 않는 섹션 번호 생성 금지**: 위 Phase-3 KG와 Phase-7 VDB에 나온 섹션 번호만 인용하세요. 특히 §8.x.x 번호는 sidelink 전용이므로 PDSCH/PUSCH 맥락에서 절대 사용하지 마세요. Constellation Mapping의 정의 위치도 실제 회수한 원문에서 확인하세요.
- **비교표(테이블)는 생성하지 마세요** — 비교표는 별도로 추가됩니다
- **해석적 표현 금지**: "일반적", "주로", "보통" 같은 해석 형용사를 사용하지 마세요. Spec에 명시된 사실만 기술하세요. 표의 지원 값과 조건은 회수한 원문에서 확인하여 인용하세요.
- Markdown #### 소제목 사용 (H2, H3 사용 금지 — 본문 구조와 충돌)"""

    text = _llm_call(prompt, max_tokens=5000)
    # Sidelink 참조 후처리 제거
    text = re.sub(r'[^.]*\bsl-Additional-MCS-Table\b[^.]*\.?\s*', '', text)
    text = re.sub(r'[^.]*\bsl-MCS-Table\b[^.]*\.?\s*', '', text)
    text = re.sub(r'\s*\(TS 38\.214 §8\.1\.3\.1\)', '', text)
    text = re.sub(r'\bTable 8\.1\.3\.1-[12]\b\s*(또는\s*Table 8\.1\.3\.1-[12])?\s*(에 따라)?', '', text)
    return text


def generate_modulation_consensus_summary(
    kg_data: dict,
    positions: list[ModulationPosition],
    convergence: dict,
    risk_text: str = "",
) -> str:
    """LLM: §5 합의 현황 요약 — 1페이지 이내 간결 요약."""

    nev_participation = defaultdict(int)
    for t in kg_data.get("all_6g_tdocs", []):
        for company_name in t.get("companies", []):
            label = _company_to_label(company_name)
            if label:
                nev_participation[label] += 1

    total_tdocs = len(kg_data.get("all_6g_tdocs", []))
    # F6: STRICT 키워드 기반 Modulation 관련 Agreement 수 (KG 전체가 아닌 convergence 수치)
    total_agr = convergence['agreement_count']
    valid_pos = [p for p in positions if (p.primary_preference != "neutral" or p.technique_stances)]

    # §3 리스크 섹션에서 시나리오 설명을 발췌한다.
    risk_scenario_summary = ""
    if risk_text:
        scenarios = []
        for label in ("Best", "Base", "Worst"):
            m = re.search(rf'{label}[^:：]*[:：]\s*([^\n]{{0,200}})', risk_text, re.IGNORECASE)
            if m:
                scenarios.append(f"- {label}: {m.group(1).strip()[:150]}")
        if scenarios:
            risk_scenario_summary = "\n".join(scenarios)

    risk_inject = ""
    if risk_scenario_summary:
        risk_inject = f"""
## §3 리스크 시나리오 초안 (관측 근거와 조건부 해석을 구분하여 요약)
{risk_scenario_summary}
"""

    prompt = f"""당신은 3GPP 표준화 현황 요약 전문가입니다.
아래 데이터를 바탕으로 **Modulation 합의 현황 요약**을 1페이지 이내로 작성하세요.

## 기법 정의 (반드시 아래 약어를 사용하세요)
- **GS** = Geometric Shaping (Constellation 점 배치를 비균등하게 최적화하는 기법)
- **PS** = Probabilistic Shaping (전송 확률 분포를 최적화하는 기법, PAS/CCDM/ESS 등)
- **Hybrid** = GS + PS 결합
- **Higher-QAM** = 4096QAM 등 고차 균등 QAM
- **Enhanced-MCS** = MCS 테이블 재설계
주의: GS는 "Generalized Spatial"이 아닙니다. PS는 "Precoding-based Spatial"이 아닙니다.

## 데이터 규모
- 6G 관련 TDoc: {total_tdocs}건, Modulation 관련 Agreement: {total_agr}건
- 유효 NEV Position: {len(valid_pos)}건 (LLM 추출)

## 합의 수렴도
- {convergence['parameter']}: {convergence['score']} ({convergence['readiness']})
- {convergence['narrative']}

## NEV 참여 현황 (TDoc 제출 건수)
{chr(10).join(f"- {lbl}: {cnt}건" for lbl, cnt in sorted(nev_participation.items(), key=lambda x: -x[1])[:8])}
{risk_inject}
---

### 작성 구성 (1페이지 이내):
1. **현재 합의 상태** (2~3문장)
2. **수렴도 해석** (2~3문장): "표준화 수렴도"(전체 방향 합의)와 "기술 성숙도"(개별 기술 지지도)를 구분해서 해석하세요. 각 Agreement 원문이 study/evaluation framework 합의인지 방향성 확정인지 확인하여 구분하세요.
3. **리스크 요약** (1~2문장): §3의 관측 근거와 조건부 해석을 구분하여 요약. 확률은 연결된 근거가 있는 경우만 인용
4. **주요 참여사** (2~3문장)
5. **데이터 신뢰도 주의** (1~2문장)

### 규칙:
- 간결하게. 산문 중심
- -습니다/-입니다 경어체
- Markdown #### 소제목 사용 (H2, H3 사용 금지 — 본문 구조와 충돌)"""

    return _llm_call(prompt, max_tokens=2000)


# ═══════════════════════════════════════════════════════════════
#  Phase E: 보고서 조합
# ═══════════════════════════════════════════════════════════════

def _build_section0(meeting_info: dict) -> list[str]:
    """§0 분석 배경: 시나리오 + 용어 정의 + 회의 커버리지 표 (템플릿 기반, LLM 없음)"""
    L: list[str] = []
    L.append("---")
    L.append("## 0. 분석 배경")
    L.append("")

    # 0.1 시나리오
    L.append("### 0.1 시나리오")
    L.append("")
    L.append("본 보고서는 선택한 회의의 Modulation 기법 (GS vs PS vs Hybrid) "
             "논의와 원문 근거를 정리하여 lock-in 의사결정을 지원합니다. "
             "설계 마감일과 비용은 사용자의 사업 조건에 맞춰 검토합니다.")
    L.append("")
    L.append("**분석 대상 기법:**")
    L.append("")
    L.append("- **GS (Geometric Shaping)**: Constellation 점 배치를 비균등하게 최적화 (1D-NUC, 2D-NUC, AI-ML)")
    L.append("- **PS (Probabilistic Shaping)**: 전송 확률 분포를 최적화 (PAS+CCDM, ESS)")
    L.append("- **Hybrid**: GS+PS 결합")
    L.append("- **Higher-QAM**: 4096QAM 등 고차 균등 QAM")
    L.append("- **Enhanced-MCS**: MCS 테이블 재설계")
    L.append("")

    # 0.2 핵심 용어
    L.append("### 0.2 핵심 용어")
    L.append("")
    L.append("| 용어 | 정의 |")
    L.append("|------|------|")
    L.append("| **GS** | Geometric Shaping — constellation 점을 비균등 배치하여 AWGN 성능 최적화 |")
    L.append("| **PS** | Probabilistic Shaping — 낮은 에너지 심볼을 더 자주 전송하여 평균 전력 절감 |")
    L.append("| **NUC** | Non-Uniform Constellation — GS의 대표적 구현 (1D/2D/NP) |")
    L.append("| **CCDM** | Constant Composition Distribution Matcher — PS의 핵심 알고리즘 |")
    L.append("| **PAPR** | Peak-to-Average Power Ratio — shaping 기법이 영향을 미치는 핵심 지표 |")
    L.append("| **MCS** | Modulation and Coding Scheme — QAM order + Code rate 조합 테이블 |")
    L.append("| **Position** | 특정 회사가 TDoc을 통해 제안한 기법별 입장 |")
    L.append("| **수렴도** | 선택 회의의 관련 Agreement·FFS 건수로 계산하는 검토 지표 (Green/Yellow/Red) |")
    L.append("| **NEV** | Network Equipment Vendor — 통신장비 제조사 |")
    L.append("| **Lock-in** | 칩 설계에 반영할 최종 modulation 방식을 확정하는 행위 |")
    L.append("")

    # 0.3 분석 범위
    n_scanned = meeting_info.get("n_scanned", 0)
    included = meeting_info.get("included", [])
    excluded = meeting_info.get("excluded", [])

    L.append("### 0.3 분석 범위")
    L.append("")
    L.append(f"최근 **{n_scanned}개** 회의를 탐색하여 6G 관련 TDoc(Agenda 11.4.x)이 "
             f"존재하는 **{len(included)}개** 회의를 분석에 포함했습니다.")
    L.append("")
    L.append("| 회의 | 6G TDoc 수 | 포함 여부 | 사유 |")
    L.append("|------|-----------|----------|------|")
    for m in included:
        L.append(f"| {m['meeting']} | {m['tdoc_count']} | **포함** | {m['reason']} |")
    for m in excluded[:5]:
        L.append(f"| {m['meeting']} | {m['tdoc_count']} | 제외 | {m['reason']} |")
    L.append("")

    # 시간 가중치 설명
    if len(included) > 1:
        L.append("**시간 가중치**: Position의 Weight 표시와 정렬에 사용합니다. "
                 "근거 TDoc 중 가장 최근 회의를 기준으로 최신 = 1.0이며, "
                 "회의 번호 차이에 따라 0.15씩 감소합니다(최솟값 0.3).")
        L.append("")

    L.append("> **커버리지 한계**: 본 분석은 RAN1 Physical Layer TDoc 및 관련 TR을 대상으로 합니다. "
             "RF spec(TS 38.101/38.104), RAN2/RAN4 논의, SA-level 요구사항은 포함되지 않습니다.")
    L.append("")

    # 0.4 신뢰성 검증
    L.append("### 0.4 신뢰성 검증")
    L.append("")
    L.append("본 보고서의 데이터 신뢰성은 3단계 교차 검증 프로세스를 거칩니다.")
    L.append("")
    L.append("1. **LLM Position 추출**: TDoc 본문, TR, Agreement 원문에서 "
             "회사별 기법 stance를 LLM으로 추출합니다.")
    L.append("2. **동의어 사전 기반 교차 검증**: 추출된 기법명이 원문 텍스트에 "
             "실제로 존재하는지 TECHNIQUE_SYNONYMS 사전으로 대조합니다. "
             "기법명 출현 확인은 `[VERIFIED]`, 미확인은 `[UNVERIFIED]`로 표시하며, 회사·stance 의미는 원문과 별도 검토합니다.")
    L.append("3. **Confidence 재산출**: 해당 Position의 회사별 근거 TDoc이 2+ 회의를 연결 → high, "
             "단일 회의 → medium, UNVERIFIED or TR 전용 → low")
    L.append("")

    return L


def build_report(
    kg_data: dict,
    positions: list[ModulationPosition],
    convergence: dict,
    evidences: list[ModulationEvidence],
    tdoc_results: list[dict],
    tr_results: list[dict],
    cr_results: list[dict],
    ts_baseline_results: list[dict],
    llm_sections: dict,
    meeting_info: dict = None, *,
    vdb_observations: dict | None = None,
) -> str:
    f"""Modulation Decision Report {REPORT_VERSION} 조합.

    구조: §0 배경 → §1~3 프로즈 → §4 Baseline → §5 합의요약 → 부록 A~H 데이터
    """
    if meeting_info is None:
        meeting_info = {"included": [], "excluded": [], "n_scanned": 0,
                        "scan_summary": ""}

    included_meetings = [m["meeting"] for m in meeting_info.get("included", [])]
    n_included = len(included_meetings)
    meeting_range = ""
    if included_meetings:
        meeting_range = f"{included_meetings[-1]}~{included_meetings[0]}"

    L: list[str] = []

    # ━━━ 표지 ━━━
    L.append(f"# Modulation Decision Report {REPORT_VERSION}")
    L.append("## 6G Modulation Lock-in 권고")
    L.append("")
    L.append(f"> **생성일시**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append("> **데이터 소스**: Neo4j KG + 로컬 TDoc 청크")
    source_rows = {"ran1_tdoc_chunks": tdoc_results, "ran1_tr_sections": tr_results,
                   "ran1_cr_chunks": cr_results, "ran1_ts_sections": ts_baseline_results}
    used = [name for name, rows in source_rows.items() if rows]
    L.append("> **VectorDB 근거 입력**: " + (", ".join(used) if used else "없음; 검색 상태는 아래 기록 참조"))
    L.append("> **분석 방법**: KG·로컬 TDoc 및 회수된 VectorDB 근거 + LLM Position 추출")
    L.append("")
    L.append("### VectorDB 검색 상태")
    L.append("")
    L.append("| 컬렉션 | 실행 상태 | 보고서 입력 청크 |")
    L.append("| --- | --- | --- |")
    for collection, rows in source_rows.items():
        L.append(f"| `{collection}` | {_vdb_observation_note(vdb_observations, collection)} | {len(rows)}건 |")
    L.append("> 정상 조회는 빈 응답도 포함합니다. 실패·미실행은 자료 부재를 뜻하지 않습니다. "
             "검색 단계가 중단되면 그전에 회수한 VectorDB 근거를 유지하고 KG와 로컬 TDoc으로 계속합니다.")
    L.append(f"> **분석 회의**: {meeting_range} ({n_included}개 회의)")
    L.append(f"> **버전**: {REPORT_VERSION} (동의어 사전 검증 + 정성 수렴도 + Performance Claims)")
    L.append("")
    L.append("> ### 데이터 신뢰도 계층")
    L.append(">")
    L.append("> | 태그 | 출처 | 확인 방법 | 설명 |")
    L.append("> |------|------|--------|------|")
    L.append("> | `[KG]` | Neo4j Agreement/Conclusion | 원문 식별자 대조 | 구조화된 합의 텍스트 |")
    L.append("> | `[VDB]` | Qdrant 시맨틱 검색 | 회수 본문 확인 | 원문 기반 검색 |")
    L.append("> | `[LLM]` | 승인 에이전트의 해석 | 인용·판단 근거 검토 | 작업별로 검토하는 서술 |")
    L.append(">")
    L.append("> Position은 실제 원문 인용과 판단 근거를 연결하여 검토합니다.")
    L.append("")

    # ━━━ 목차 ━━━
    L.append("---")
    L.append("## 목차")
    L.append("")
    L.append("**본문**")
    L.append("0. [분석 배경](#0-분석-배경)")
    L.append("1. [Lock-in 권고](#1-lock-in-권고)")
    L.append("2. [핵심사 심층 분석](#2-핵심사-심층-분석)")
    L.append("3. [리스크 평가 & 타임라인](#3-리스크-평가--타임라인)")
    L.append("4. [5G NR Modulation Baseline](#4-5g-nr-modulation-baseline)")
    L.append("5. [합의 현황 요약](#5-합의-현황-요약)")
    L.append("")
    L.append("**부록 (데이터)**")
    L.append("- [부록 A: Decision Matrix](#부록-a-decision-matrix)")
    L.append("- [부록 B: 전체 Position 목록](#부록-b-전체-position-목록)")
    L.append("- [부록 C: Performance Claims](#부록-c-performance-claims)")
    L.append("- [부록 D: Evidence Chain](#부록-d-evidence-chain)")
    L.append("- [부록 E: TDoc 본문 발췌](#부록-e-tdoc-본문-발췌)")
    L.append("- [부록 F: Agreement/Conclusion 원문](#부록-f-agreementconclusion-원문)")
    L.append("- [부록 G: TR 검색 결과](#부록-g-tr-검색-결과)")
    L.append("- [부록 H: 5G NR Spec 원문 발췌](#부록-h-5g-nr-spec-원문-발췌)")
    L.append("")

    # §0 분석 배경
    L.extend(_build_section0(meeting_info))

    # §1 Lock-in 권고
    L.append("---")
    L.append("## 1. Lock-in 권고")
    L.append("")
    if llm_sections.get("lock_in"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["lock_in"])))
    else:
        L.append("*(LLM 분석 미생성 — `--no-llm` 모드)*")
    L.append("")
    L.append("> **데이터 근거**: 기법별 지지 현황(부록 A.1), "
             "전체 Position 목록(부록 B), Performance Claims(부록 C) 참조")
    L.append("")

    # §2 핵심사 심층 분석
    L.append("---")
    L.append("## 2. 핵심사 심층 분석")
    L.append("")
    if llm_sections.get("company_analysis"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["company_analysis"])))
    else:
        L.append("*(LLM 분석 미생성 — `--no-llm` 모드)*")
    L.append("")
    L.append("> **데이터 근거**: 회사별 Position 전체(부록 B), "
             "Agreement 원문(부록 F) 참조")
    L.append("")

    # §3 리스크 평가 & 타임라인
    L.append("---")
    L.append("## 3. 리스크 평가 & 타임라인")
    L.append("")
    if llm_sections.get("risk"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["risk"])))
    else:
        L.append("*(LLM 분석 미생성 — `--no-llm` 모드)*")
    L.append("")
    L.append("> **데이터 근거**: 수렴도(부록 A.2), Evidence Chain(부록 D) 참조")
    L.append("")

    # §4 5G NR Modulation Baseline
    L.append("---")
    L.append("## 4. 5G NR Modulation Baseline")
    L.append("")
    L.append("> 현행 5G NR 규격의 Modulation 정의입니다. 6G 후보 기법과의 비교 기준선을 제공합니다.")
    L.append("")

    if llm_sections.get("baseline"):
        baseline_text = _strip_llm_tables(_fix_llm_heading_level(llm_sections["baseline"]))
        L.append(baseline_text)
        L.append("")

    # 실제 회수한 TS와 추출한 기법만 나란히 표시한다.
    L.append("### 회수한 NR 근거와 Modulation 후보")
    L.append("")
    L.append("| 구분 | 근거·후보 |")
    L.append("| --- | --- |")
    for section in ts_baseline_results[:5]:
        preview = str(section.get("text") or "")[:160].replace("|", "\\|").replace("\n", " ")
        if preview:
            L.append(f"| TS {section.get('specNumber', '')} §{section.get('sectionNumber', '')} | {preview} |")
    candidate_techniques = sorted({ts.technique for pos in positions for ts in pos.technique_stances})
    L.append(f"| 추출된 후보 기법 | {', '.join(candidate_techniques) or '추출 후보 없음'} |")
    L.append("> 각 후보의 회사·입장·성능 주장과 TS의 적용 조건은 부록 B·C·H에서 확인합니다.")
    L.append("")

    # §5 합의 현황 요약
    L.append("---")
    L.append("## 5. 합의 현황 요약")
    L.append("")
    if llm_sections.get("consensus"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["consensus"])))
    else:
        L.append("*(LLM 분석 미생성 — `--no-llm` 모드)*")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 A: Decision Matrix
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 A: Decision Matrix")
    L.append("")

    # A.1 기법별 지지 현황
    L.append("### A.1 기법별 지지 현황")
    L.append("")
    L.append("| 기법 | Subtype | 지지 회사 | 회의적 회사 | 주요 성능 주장 |")
    L.append("|------|---------|----------|-----------|---------------|")

    for tech in ["GS", "PS", "Hybrid", "Higher-QAM", "Enhanced-MCS"]:
        supporters: list[str] = []
        skeptics: list[str] = []
        claims: list[str] = []
        subtypes_all: set[str] = set()

        for pos in positions:
            for ts in pos.technique_stances:
                if ts.technique != tech:
                    continue
                subtypes_all.update(ts.subtypes)
                if ts.stance in ("support_study", "prefer"):
                    if pos.company not in supporters:
                        supporters.append(pos.company)
                elif ts.stance in ("skeptical", "oppose"):
                    if pos.company not in skeptics:
                        skeptics.append(pos.company)
                claims.extend(ts.performance_claims[:2])

        subtypes_str = ", ".join(sorted(subtypes_all)) if subtypes_all else "—"
        sups_str = ", ".join(supporters[:5]) if supporters else "—"
        skeps_str = ", ".join(skeptics[:5]) if skeptics else "—"
        claims_str = "; ".join(claims[:3]) if claims else "—"

        L.append(f"| {tech} | {subtypes_str} | {sups_str} | {skeps_str} | {claims_str} |")
    L.append("")

    # A.2 합의 수렴도
    L.append("### A.2 합의 수렴도")
    L.append("")
    L.append("| 주제 | Agreement | WA | FFS | Conclusion | 수렴도 | Readiness |")
    L.append("|------|-----------|-----|-----|-----------|--------|-----------|")
    L.append(f"| {convergence['parameter']} | {convergence['agreement_count']} | "
             f"{convergence['wa_count']} | {convergence['ffs_count']} | "
             f"{convergence['conclusion_count']} | {convergence['score']} | "
             f"{convergence['readiness']} |")
    L.append("")
    L.append(f"> {convergence.get('narrative', '')}")
    L.append("> 점수는 Green 0.85, Yellow 0.50, Red 0.20에서 시작해 FFS 건당 0.10을 빼고 "
             "최솟값 0.10을 적용합니다. 합의 대상·조건은 연결 원문과 함께 해석합니다.")
    L.append("")

    # A.3 Agreement Timeline
    L.append("### A.3 Agreement Timeline")
    L.append("")
    meeting_timeline: dict[str, dict] = defaultdict(lambda: {"agr": 0, "con": 0, "wa": 0, "ffs": 0})
    mod_kw = MODULATION_STRICT_KEYWORDS
    for a in kg_data.get("agreements", []):
        if not _is_modulation_relevant_agenda(a):
            continue
        content = a.get("searchContent", "") or a.get("content", "")
        if any(kw.lower() in content.lower() for kw in mod_kw):
            mn = a.get("meetingNumber", "")
            meeting_timeline[mn]["agr"] += 1
            if a.get("hasFFS"):
                meeting_timeline[mn]["ffs"] += 1
    for c in kg_data.get("conclusions", []):
        if not _is_modulation_relevant_agenda(c):
            continue
        content = c.get("searchContent", "") or c.get("content", "")
        if any(kw.lower() in content.lower() for kw in mod_kw):
            meeting_timeline[c.get("meetingNumber", "")]["con"] += 1
    for w in kg_data.get("working_assumptions", []):
        if not _is_modulation_relevant_agenda(w):
            continue
        content = w.get("searchContent", "") or w.get("content", "")
        if any(kw.lower() in content.lower() for kw in mod_kw):
            meeting_timeline[w.get("meetingNumber", "")]["wa"] += 1

    if meeting_timeline:
        L.append("| 회의 | Agreement | FFS | Conclusion | WA | 합계 |")
        L.append("|------|-----------|-----|-----------|-----|------|")
        for mn in sorted(meeting_timeline.keys()):
            d = meeting_timeline[mn]
            total = d["agr"] + d["con"] + d["wa"]
            L.append(f"| {mn} | {d['agr']} | {d['ffs']} | {d['con']} | {d['wa']} | {total} |")
    else:
        L.append("*(Modulation 관련 Agreement/Conclusion 미발견)*")
    L.append("")

    # A.4 NEV Engagement
    L.append("### A.4 NEV Engagement Overview")
    L.append("")
    nev_tdoc_count: dict[str, int] = defaultdict(int)
    nev_meetings: dict[str, set] = defaultdict(set)
    for t in kg_data.get("all_6g_tdocs", []):
        for company_name in t.get("companies", []):
            label = _company_to_label(company_name)
            if label:
                nev_tdoc_count[label] += 1
                nev_meetings[label].add(t.get("meetingNumber", ""))

    if nev_tdoc_count:
        L.append("| 회사 | 6G TDoc 수 | 참여 회의 |")
        L.append("|------|-----------|----------|")
        for label in sorted(nev_tdoc_count.keys(), key=lambda x: -nev_tdoc_count[x]):
            meetings_str = ", ".join(sorted(nev_meetings[label]))
            L.append(f"| {label} | {nev_tdoc_count[label]} | {meetings_str} |")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 B: 전체 Position 목록
    # ═══════════════════════════════════════════════════════════
    # F4: A.1에 등장한 회사 vs Appendix B의 회사 비교 경고
    a1_companies: set[str] = set()
    for pos in positions:
        for ts in pos.technique_stances:
            if ts.stance in ("support_study", "prefer", "skeptical", "oppose"):
                a1_companies.add(pos.company)
    b_companies = {p.company for p in positions if (p.primary_preference != "neutral" or p.technique_stances)}
    missing_in_b = a1_companies - b_companies
    if missing_in_b:
        print(f"  ⚠️ A.1에 등장하나 부록 B에 누락된 회사: {', '.join(sorted(missing_in_b))}")

    L.append("---")
    L.append("## 부록 B: 전체 Position 목록")
    L.append("")
    L.append("> TDoc 본문 + TR에서 LLM으로 추출한 회사별 Modulation Position 전체 목록입니다. `[LLM]`")
    L.append("")
    L.append("> **검증 범례**: V = Primary 기법명 원문 출현 확인, U = 출현 미확인, - = 대조 미대상; 회사·stance·성능 수치는 원문과 별도 검토")
    L.append("> **확신도 산출**: 해당 Position의 회사별 근거 TDoc이 2+ 회의를 연결 → high, 단일 회의 → medium, UNVERIFIED → low")
    L.append("")

    valid_positions = [p for p in positions if (p.primary_preference != "neutral" or p.technique_stances) and p.company != "consensus"]
    consensus_positions = [p for p in positions if p.company == "consensus"]
    L.append(f"> **총 Position**: {len(valid_positions)}건")
    L.append("")

    # 최신 회의 키 (시간 가중치용)
    all_meeting_keys = []
    for m in meeting_info.get("included", []):
        all_meeting_keys.append(_meeting_sort_key(m["meeting"]))
    latest_key = max(all_meeting_keys) if all_meeting_keys else 0.0

    L.append("| 회사 | GS Stance | PS Stance | Primary | QAM Orders | 복잡도 | Weight | 검증 | 근거 TDoc |")
    L.append("|------|-----------|-----------|---------|------------|--------|--------|------|----------|")

    def _pos_weight(pos: ModulationPosition) -> float:
        weights = [_temporal_weight(TDOC_MEETING_MAP[td], latest_key)
                   for td in pos.evidence_tdocs if TDOC_MEETING_MAP.get(td)]
        return max(weights) if weights else 0.5

    for pos in sorted(valid_positions, key=lambda p: (-_pos_weight(p), p.company)):
        w = _pos_weight(pos)

        gs_stance = " / ".join(dict.fromkeys(STANCE_ICON.get(ts.stance, ts.stance)
                                  for ts in pos.technique_stances if ts.technique == "GS")) or "-"
        ps_stance = " / ".join(dict.fromkeys(STANCE_ICON.get(ts.stance, ts.stance)
                                  for ts in pos.technique_stances if ts.technique == "PS")) or "-"

        qam_str = ", ".join(pos.qam_orders[:3]) if pos.qam_orders else "-"
        complexity = pos.complexity_note if pos.complexity_note != "not_mentioned" else "-"
        tdocs_str = ", ".join(_format_tdoc(t) for t in pos.evidence_tdocs[:2])

        if "[VERIFIED]" in pos.llm_reasoning:
            verified_tag = "V"
        elif "[UNVERIFIED]" in pos.llm_reasoning:
            verified_tag = "U"
        else:
            verified_tag = "-"

        L.append(f"| {pos.company} | {gs_stance} | {ps_stance} | {pos.primary_preference} | "
                 f"{qam_str} | {complexity} | {w:.2f} | {verified_tag} | {tdocs_str} |")

    # consensus 별도 표기
    if consensus_positions:
        L.append("")
        L.append("> **합의(Consensus) 항목**: 회사가 아닌 전체 합의 사항입니다.")
        for cp in consensus_positions:
            stances = ", ".join(f"{ts.technique}={ts.stance}" for ts in cp.technique_stances)
            tdocs = ", ".join(_format_tdoc(t) for t in cp.evidence_tdocs[:3])
            L.append(f"> - {stances} | 근거: {tdocs}")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 C: Performance Claims
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 C: Performance Claims")
    L.append("")
    L.append("> LLM이 추출한 성능 주장입니다. **원문 인용(`evidence_quote`)이 없는 주장에는 `[UNQUOTED]` 태그가 붙습니다.** `[LLM]`")
    L.append(">")
    L.append("> 이 부록의 수치는 참고용이며, 정확한 값은 원문 TDoc을 직접 확인해야 합니다.")
    L.append("")
    L.append("| 기법 | 회사 | 성능 주장 | 원문 인용 | 출처 TDoc |")
    L.append("|------|------|---------|----------|----------|")

    for pos in positions:
        for ts in pos.technique_stances:
            if not ts.performance_claims:
                continue
            for claim in ts.performance_claims:
                quote = ts.evidence_quote.replace("|", "\\|") if ts.evidence_quote else "[UNQUOTED]"
                tdocs = ", ".join(pos.evidence_tdocs[:2])
                L.append(f"| {ts.technique} | {pos.company} | {claim} | {quote} | {tdocs} |")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 D: Evidence Chain
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 D: Evidence Chain")
    L.append("")
    L.append("> Agreement/Conclusion/WA 원문에서 기법 키워드 매칭으로 추출한 근거입니다. `[KG]`")
    L.append("")

    if evidences:
        for tech in ["GS", "PS", "Hybrid", "Higher-QAM", "Enhanced-MCS"]:
            tech_evs = [ev for ev in evidences if ev.technique == tech]
            if not tech_evs:
                continue
            L.append(f"### {tech} Evidence ({len(tech_evs)}건)")
            L.append("")
            L.append("| # | 소스 유형 | 소스 ID | 회의 | 맥락 |")
            L.append("|---|----------|--------|------|------|")
            for i, ev in enumerate(tech_evs, 1):
                ctx = ev.content_quote[:80].replace("|", "\\|").replace("\n", " ")
                L.append(f"| {i} | {ev.source_type} | {ev.source_id} | "
                         f"{ev.meeting} | {ctx}... |")
            L.append("")
    else:
        L.append("*(Modulation 관련 Evidence 미발견)*")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 E: TDoc 본문 발췌
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 E: TDoc 본문 발췌")
    L.append("> **검색 상태**: " + _vdb_observation_note(vdb_observations, "ran1_tdoc_chunks"))
    L.append("")
    L.append("> TDoc 본문 VectorDB(`tdoc_chunks`) 시맨틱 검색 상위 청크입니다. `[VDB]`")
    L.append("")

    if tdoc_results:
        for ch in tdoc_results[:15]:
            source = ch.get("source", [])
            src_str = ", ".join(source) if isinstance(source, list) else str(source)
            L.append(f"**[{_format_tdoc(ch.get('tdocNumber', ''))}]** (score: {ch.get('score', 0)}, "
                     f"source: {src_str})")
            L.append(f"- Section: {ch.get('sectionTitle', 'N/A')}")
            preview = ch.get("content", "")[:300].replace("\n", " ")
            L.append(f"> {preview}...")
            L.append("")
    else:
        L.append("*(보고서 입력에 TDoc 청크가 없습니다. 위 검색 상태에서 정상 빈 응답·실패·미실행을 구분합니다.)*")
        L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 F: Agreement/Conclusion 원문
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 F: Agreement/Conclusion 원문")
    L.append("")
    L.append("> Modulation 관련 Agreement/Conclusion 원문입니다. `[KG]`")
    L.append("")

    _mod_keywords = re.compile(
        r'constellation\s*shaping|geometric\s*shaping|probabilistic\s*shaping'
        r'|non-uniform\s*constellation|NUC|CCDM|ESS'
        r'|modulation\s*scheme|modulation\s*order|higher\s*order\s*modulation'
        r'|4096\s*-?\s*QAM|4K-QAM'
        r'|MCS\s*table|MCS\s*design'
        r'|PAPR|waveform\s*design',
        re.IGNORECASE
    )

    if kg_data.get("agreements"):
        filtered_agr = [a for a in kg_data["agreements"]
                        if _is_modulation_relevant_agenda(a)
                        and _mod_keywords.search(a.get("content", ""))]
        if filtered_agr:
            L.append(f"### Agreement (Modulation 관련 {len(filtered_agr)}건)")
            L.append("")
            for a in filtered_agr:
                ffs = " `[FFS]`" if a.get("hasFFS") else ""
                L.append(f"**[{a['id']}]** ({a.get('meetingNumber', '')} / "
                         f"AI {a.get('agendaNumber', 'N/A')}){ffs}")
                L.append(f"> {a['content'][:400]}")
                if a.get("referencedTdocs"):
                    refs = [t for t in a["referencedTdocs"] if t]
                    if refs:
                        L.append(f"> 📎 {', '.join(refs[:5])}")
                L.append("")

    if kg_data.get("conclusions"):
        filtered_con = [c for c in kg_data["conclusions"]
                        if _is_modulation_relevant_agenda(c)
                        and _mod_keywords.search(c.get("content", ""))]
        if filtered_con:
            L.append(f"### Conclusion (Modulation 관련 {len(filtered_con)}건)")
            L.append("")
            for c in filtered_con:
                L.append(f"**[{c['id']}]** ({c.get('meetingNumber', '')} / "
                         f"AI {c.get('agendaNumber', 'N/A')})")
                L.append(f"> {c['content'][:400]}")
                L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 G: TR 검색 결과
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 G: TR 검색 결과")
    L.append("> **검색 상태**: " + _vdb_observation_note(vdb_observations, "ran1_tr_sections"))
    L.append("")
    L.append("> TR 38.760-1 등에서 constellation shaping 관련 섹션을 검색한 결과입니다. `[VDB]`")
    L.append("")

    for tr in kg_data.get("tr_status", []):
        L.append(f"### {tr.get('trNumber', '')} — {tr.get('trTitle', '')}")
        L.append(f"- **버전**: {tr.get('trVersion', 'N/A')}")
        L.append(f"- **상태**: {tr.get('trStatus', 'N/A')}")
        L.append("")

    if tr_results:
        for ch in tr_results[:8]:
            L.append(f"- **{ch.get('sectionNumber', '')} "
                     f"{ch.get('sectionTitle', '')}** (score: {ch.get('score', 0)})")
            preview = ch.get("text", "")[:200].replace("\n", " ")
            L.append(f"  > {preview}...")
            L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 H: 5G NR Spec 원문 발췌
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 H: 5G NR Spec 원문 발췌")
    L.append("> **검색 상태**: " + _vdb_observation_note(vdb_observations, "ran1_ts_sections"))
    L.append("")
    L.append("> TS Section VectorDB(`ts_sections`) 시맨틱 검색 결과입니다. `[VDB]`")
    L.append("")

    if ts_baseline_results:
        for ch in ts_baseline_results[:8]:
            L.append(f"**[{ch.get('specNumber', '')}/{ch.get('sectionNumber', '')}] "
                     f"{ch.get('sectionTitle', '')}** (score: {ch.get('score', 0)})")
            text = ch.get("text", "")
            preview = text[:500].replace("\n", " ").strip()
            if preview:
                L.append(f"> {preview}...")
            L.append("")
    else:
        L.append("*(보고서 입력에 TS Section 검색 결과 없음)*")
        L.append("")

    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════
#  main
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description=f"Modulation Decision Report {REPORT_VERSION} — GS vs PS Lock-in 분석"
    )
    parser.add_argument("--no-llm", action="store_true",
                        help="LLM 없이 데이터 테이블만 생성")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--meetings", type=int, default=DEFAULT_N_MEETINGS,
                        help=f"탐색할 최근 회의 수 (기본: {DEFAULT_N_MEETINGS})")
    args = parser.parse_args()
    if args.meetings <= 0:
        parser.error("--meetings는 양의 정수여야 합니다")
    TDOC_MEETING_MAP.clear()

    os.makedirs(args.output_dir, exist_ok=True)

    print("=" * 60)
    print(f"  Modulation Decision Report {REPORT_VERSION}")
    print("  GS vs PS Lock-in 분석")
    print("=" * 60)
    print()

    # ── [1/8] 회의 자동 감지 ──
    print(f"[1/8] 최근 {args.meetings}개 회의 자동 감지...")
    meeting_info = detect_meetings(n=args.meetings)
    included_meetings = [m["meeting"] for m in meeting_info["included"]]
    print(f"  → {meeting_info['scan_summary']}")
    for m in meeting_info["included"]:
        print(f"    ✅ {m['meeting']}: {m['reason']}")
    for m in meeting_info["excluded"][:3]:
        print(f"    ❌ {m['meeting']}: {m['reason']}")
    print()

    if not included_meetings:
        print("[ERROR] 6G TDoc이 포함된 회의가 없습니다.")
        sys.exit(1)

    # ── [2/8] KG 데이터 수집 ──
    print("[2/8] KG 데이터 수집 (Neo4j)...")
    try:
        kg_data = extract_kg_data(included_meetings)
    except Exception as e:
        print(f"[ERROR] Neo4j 연결 실패: {e}")
        sys.exit(1)

    total_tdocs = len(kg_data.get("all_6g_tdocs", []))
    total_agr = len(kg_data.get("agreements", []))
    total_con = len(kg_data.get("conclusions", []))
    total_wa = len(kg_data.get("working_assumptions", []))
    print(f"  → 6G Tdoc {total_tdocs}건, Agreement {total_agr}건, "
          f"Conclusion {total_con}건, WA {total_wa}건")

    # ── [3/8] VectorDB 시맨틱 검색 ──
    print("[3/8] VectorDB 시맨틱 검색...")
    tdoc_results: list[dict] = []
    tr_results: list[dict] = []
    cr_results: list[dict] = []
    ts_baseline_results: list[dict] = []

    vdb_observations = _new_vdb_observations()
    active_collection = None
    qdrant = None
    try:
        qdrant = get_qdrant_client()

        print("  → TDoc 본문 검색 중...")
        active_collection = "ran1_tdoc_chunks"
        tdoc_results = search_tdoc_vectordb(qdrant, kg_data, included_meetings, observations=vdb_observations)
        print(f"    → {len(tdoc_results)} chunks")

        print("  → TR Section 검색 중...")
        active_collection = "ran1_tr_sections"
        tr_results = search_tr_vectordb(qdrant, observations=vdb_observations)
        print(f"    → {len(tr_results)} TR sections")

        print("  → CR 변경 본문 검색 중...")
        active_collection = "ran1_cr_chunks"
        cr_results = search_cr_vectordb(qdrant, observations=vdb_observations)
        print(f"    → {len(cr_results)} CR chunks")

        print("  → TS Section Baseline 검색 중...")
        active_collection = "ran1_ts_sections"
        ts_baseline_results = search_ts_baseline(qdrant, observations=vdb_observations)
        print(f"    → {len(ts_baseline_results)} TS sections")

    except Exception as e:
        _observe_vdb_stage_failure(vdb_observations, active_collection, e)
        print(f"  [WARN] VectorDB 검색 단계 중단: {type(e).__name__}")
        print("  → 이미 회수한 VectorDB 근거를 유지하고 KG와 로컬 TDoc으로 계속...")
    finally:
        if qdrant is not None:
            qdrant.close()

    # ── [4/8] 디스크 기반 TDoc 본문 검색 ──
    print(f"[4/8] 디스크 기반 TDoc 본문 검색 ({len(included_meetings)}개 회의)...")
    disk_chunks = load_modulation_tdoc_chunks_from_disk(
        meetings=included_meetings,
        tdoc_company_map=kg_data.get("tdoc_company_map", {})
    )
    print(f"    → {len(disk_chunks)} 디스크 청크")
    print(f"  → TDoc-Meeting 매핑: {len(TDOC_MEETING_MAP)}건 구축 완료")

    # ── [5/8] LLM Position 추출 ──
    positions: list[ModulationPosition] = []
    if not args.no_llm:
        print("[5/8] LLM Position 추출...")

        # C-1: VDB TDoc 본문
        if tdoc_results:
            print("  → C-1: TDoc 본문 (Qdrant)에서 회사별 Position 추출...")
            tdoc_positions = extract_modulation_positions_from_chunks(tdoc_results, kg_data)
            positions.extend(tdoc_positions)

        # C-2: TR + Agreement
        if tr_results or kg_data.get("agreements"):
            print("  → C-2: TR + Agreement 원문에서 Position 추출...")
            tr_positions = extract_modulation_positions_from_tr(
                tr_results, kg_data.get("agreements", [])
            )
            positions.extend(tr_positions)

        # C-3: 디스크 TDoc 본문 (핵심)
        if disk_chunks:
            print("  → C-3: 디스크 TDoc 본문에서 회사별 Position 추출 (핵심)...")
            disk_positions = extract_modulation_positions_from_disk_tdocs(disk_chunks, kg_data)
            positions.extend(disk_positions)

        # 회사별 근거를 먼저 모은 뒤 현재 원문에서 기법명을 대조한다.
        positions = _dedup_modulation_positions(positions)
        print("  → C+: 동의어 사전 기반 교차 검증...")
        positions = verify_modulation_positions(positions, disk_chunks, tdoc_results)

        # Confidence 재산출
        positions = _recalculate_modulation_confidence(positions)

        valid_positions = [p for p in positions if (p.primary_preference != "neutral" or p.technique_stances)]
        print(f"  → 총 {len(valid_positions)}/{len(positions)} 유효 Position (중복 제거 후)")
    else:
        print("[5/8] Position 추출 건너뜀")

    # ── [6/8] 수렴도 + Evidence ──
    print("[6/8] 수렴도 계산 + Evidence Chain...")
    convergence = compute_modulation_convergence(kg_data)
    print(f"  → {convergence['parameter']}: {convergence['readiness']} (수렴도 {convergence['score']})")

    evidences = build_modulation_evidence(kg_data)
    print(f"  → Evidence: {len(evidences)}건")

    # ── [7/8] LLM 보고서 섹션 생성 ──
    llm_sections: dict[str, str] = {}
    if not args.no_llm:
        print("[7/8] LLM 보고서 섹션 생성...")

        print("  → E-1: Lock-in 권고 (§1)...")
        llm_sections["lock_in"] = generate_modulation_lock_in_recommendation(
            positions, convergence, kg_data
        )
        time.sleep(1)

        print("  → E-2: 핵심사 심층 분석 (§2)...")
        llm_sections["company_analysis"] = generate_modulation_company_analysis(
            positions, kg_data
        )
        time.sleep(1)

        print("  → E-3: 리스크 평가 & 타임라인 (§3)...")
        llm_sections["risk"] = generate_modulation_risk_assessment(
            kg_data, positions, convergence
        )
        time.sleep(1)

        print("  → E-4: 5G NR Modulation Baseline (§4)...")
        llm_sections["baseline"] = generate_modulation_baseline_section(
            ts_baseline_results,
            kg_data.get("modulation_sections", []),
        )
        time.sleep(1)

        print("  → E-5: 합의 현황 요약 (§5)...")
        llm_sections["consensus"] = generate_modulation_consensus_summary(
            kg_data, positions, convergence,
            risk_text=llm_sections.get("risk", "")
        )
    else:
        print("[7/8] LLM 분석 건너뜀 (--no-llm)")

    # ── [8/8] 보고서 조합 ──
    print("[8/8] 보고서 조합...")
    report = build_report(
        kg_data, positions, convergence, evidences,
        tdoc_results, tr_results, cr_results,
        ts_baseline_results, llm_sections, meeting_info,
        vdb_observations=vdb_observations,
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filepath = os.path.join(args.output_dir,
                            f"modulation_decision_6g_v1_{timestamp}.md")
    write_text_atomic(Path(filepath), report)

    size_kb = os.path.getsize(filepath) / 1024
    print()
    print("=" * 60)
    print(f"  [DONE] {filepath}")
    print(f"  파일 크기: {size_kb:.1f} KB")
    print(f"  분석 회의: {', '.join(included_meetings)} ({len(included_meetings)}개)")
    print(f"  Position: {len([p for p in positions if p.primary_preference != 'neutral' or p.technique_stances])} 유효")
    print(f"  TDoc-Meeting 매핑: {len(TDOC_MEETING_MAP)}건")
    print(f"  Evidence: {len(evidences)}건")
    print(f"  수렴도: {convergence['readiness']} ({convergence['score']})")
    print("=" * 60)


if __name__ == "__main__":
    main()
