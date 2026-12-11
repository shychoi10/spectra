#!/usr/bin/env python3
"""
Feature Decision Report — 회의 확장 + 시간 가중치 + 품질 개선

데이터 소스:
- Phase-1 KG  (Neo4j): TDoc 메타데이터, 회사-TDoc 매핑
- Phase-2 KG  (Neo4j): Agreement/Conclusion 원문
- Phase-3 KG  (Neo4j): TS Section 계층 구조 (BW/SCS 관련)
- Phase-6 VDB (Qdrant): TDoc 본문 chunks (tdoc_chunks)
- Phase-7 VDB (Qdrant): TS Section chunks (ts_sections) — 5G NR Baseline
- Phase-9 VDB (Qdrant): TR Section chunks (tr_sections)

보고서 구조:
  §0 분석 배경 (시나리오 + 용어 정의 + 회의 커버리지 표)
  §1 Lock-in 권고 — 선택 회의에서 회수한 대역별 후보와 판단 근거
  §2 핵심사 심층 분석 (산문) — 추적 대상 회사의 입장을 산문으로 정리
  §3 리스크 평가 & 타임라인 (산문) — 근거별 시나리오 + 확인할 설계 영향
  §4 5G NR Baseline (참고)
  §5 합의 현황 요약 (1p)
  부록 A: Decision Matrix + 수렴도
  부록 B: 전체 Position 목록 (시간 가중치 포함)
  부록 C~H: Evidence Chain, TDoc/Agreement/TR/Spec/CR 원문

Usage:
    python3 generate_feature_decision_report.py
    python3 generate_feature_decision_report.py --no-llm
    python3 generate_feature_decision_report.py --output-dir /path/
    python3 generate_feature_decision_report.py --meetings 15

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
from common.atomic_io import write_text_atomic  # noqa: E402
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

# 자격증명은 공통 credentials 모듈에서 읽는다.
# 이 파일에는 별도의 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402

# ── 프로젝트 설정 ─────────────────────────────────────────
PROJECT_ROOT = axis.PROJECT_ROOT
load_dotenv(PROJECT_ROOT / ".env")

#: WG에 해당하는 Bolt 주소를 axis 레지스트리에서 읽는다.
#: 포트를 따로 지정하면 레지스트리와 다른 WG의 그래프에 연결될 수 있다.
WG = "RAN1"
NEO4J_URI = axis.bolt_uri(WG)
NEO4J_AUTH = credentials.neo4j_auth()

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "logs" / "capability" / "answer" / "reports"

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

PARAMETERS = {
    "channel_bandwidth": {
        "label": "Channel Bandwidth",
        "search_queries": [
            "channel bandwidth 200MHz 400MHz for 6G radio interface",
            "maximum channel bandwidth evaluation assumption 6G NR",
            "channel bandwidth selection comparison 200 400 800 MHz",
            "supported channel bandwidth for new radio 6G design",
            "channel BW candidates evaluation methodology",
        ],
        "tr_queries": [
            "channel bandwidth evaluation assumption 6G",
            "supported bandwidth for 6G radio interface design",
        ],
        "value_patterns": [
            r'(\d+)\s*MHz.*?(?:channel\s+)?bandwidth',
            r'(?:channel\s+)?bandwidth.*?(\d+)\s*MHz',
            r'(\d+)\s*MHz\s+(?:BW|bw)',
            r'(?:BW|bw)\s*(?:of\s+)?(\d+)\s*MHz',
            r'(\d+)\s*MHz.*?(?:maximum|max)',
        ],
        "candidate_values": ["100MHz", "200MHz", "400MHz", "800MHz"],
        "cr_queries": [
            "channel bandwidth modification change",
            "maximum channel bandwidth update",
            "supported bandwidth table change",
        ],
    },
    "subcarrier_spacing": {
        "label": "Subcarrier Spacing (SCS)",
        "search_queries": [
            "subcarrier spacing 15kHz 30kHz 60kHz 120kHz for 6G",
            "numerology selection for 6G new radio interface",
            "SCS supported values for 6G radio design",
            "subcarrier spacing evaluation assumption 6G",
            "numerology candidate comparison 6G NR evolution",
        ],
        "tr_queries": [
            "subcarrier spacing numerology design 6G",
            "SCS selection criteria for 6G radio",
        ],
        "value_patterns": [
            r'(\d+)\s*kHz.*?(?:subcarrier|SCS|scs)',
            r'(?:subcarrier|SCS|scs).*?(\d+)\s*kHz',
            r'(?:numerology|μ).*?(\d+)\s*kHz',
            r'(\d+)\s*kHz\s+(?:SCS|subcarrier)',
        ],
        "candidate_values": ["15kHz", "30kHz", "60kHz", "120kHz", "480kHz"],
        "cr_queries": [
            "subcarrier spacing modification change",
            "numerology update SCS table",
            "SCS configuration change",
        ],
    },
}

WORKITEM_6G = ["FS_6G_Radio", "FS_6GSpecs"]

# Phase-7 VDB: 5G NR Baseline 검색 쿼리 (현행 TS spec에서 BW/SCS 정의)
BASELINE_QUERIES = {
    "channel_bandwidth": [
        "channel bandwidth definition NR operating band",
        "maximum channel bandwidth table FR1 FR2",
        "NR channel bandwidth for operating bands",
        "transmission bandwidth configuration NRB table",
        "channel bandwidth and transmission bandwidth configuration",
    ],
    "subcarrier_spacing": [
        "subcarrier spacing supported values NR numerology",
        "OFDM numerology mu parameter subcarrier spacing",
        "frame structure subcarrier spacing definition",
        "resource block definition subcarrier spacing table",
        "supported subcarrier spacing for each channel bandwidth",
    ],
}

FILTER_6G_KEYWORDS = [
    "6G radio", "6G study", "6G specification", "6G NR",
    "new radio evolution", "NR evolution",
    "FS_6G", "IMT-2030", "beyond 5G", "6th generation",
]

MIN_MEETING_FOR_6G_AGENDA = 116

# ── 회의 자동 감지 + TDoc-Meeting 매핑 ─────────────────────
DEFAULT_N_MEETINGS = 10

# 전역 TDoc-Meeting 매핑 (load_6g_tdoc_chunks_from_disk() 실행 시 채워짐)
TDOC_MEETING_MAP: dict[str, str] = {}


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
        # 이미 바로 뒤에 (RAN1#...) 형태가 있으면 건너뜀
        end_pos = m.end()
        if end_pos < len(text) and text[end_pos:end_pos + 6] == " (RAN1":
            return tdoc
        meeting = TDOC_MEETING_MAP.get(tdoc, "")
        return f"{tdoc} ({meeting})" if meeting else tdoc

    return re.sub(r'R1-\d{7}', _replace, text)


def _temporal_weight(meeting_id: str, latest_key: float) -> float:
    """회의 번호 차이 1당 0.15 감소하며, b-세션은 번호에 0.5를 더한다."""
    key = _meeting_sort_key(meeting_id)
    gap = latest_key - key
    return max(0.3, 1.0 - gap * 0.15)


# ═══════════════════════════════════════════════════════════════
#  데이터 구조
# ═══════════════════════════════════════════════════════════════

@dataclass
class Evidence:
    """하나의 근거 항목"""
    tdoc_number: str
    company: str
    meeting: str
    parameter: str         # "channel_bandwidth" | "subcarrier_spacing"
    value: str             # "400MHz", "30kHz" 등
    context_quote: str     # 원문 발췌
    stance: str            # advocate/prefer/support/analyze/neutral/agreement
    confidence: int        # 0~4
    confidence_visual: str # ●●●●
    source_type: str       # "agreement" | "tdoc_body" | "tr_body"
    source_id: str
    verified: bool = False


@dataclass
class BandPosition:
    """대역별 Position"""
    band_context: str       # "around 7GHz", "15GHz", "sub-6GHz", "all bands"
    value: str              # "400 MHz"
    stance: str             # propose/ffs/support/analyze/neutral
    confidence: str         # high/medium/low
    evidence_quote: str = ""


@dataclass
class CompanyPosition:
    """회사별 파라미터 Position (LLM 추출 결과)"""
    company: str
    parameter: str         # "channel_bandwidth" | "subcarrier_spacing"
    preferred_value: str   # "400MHz", "30kHz" 등 (대표값)
    stance: str            # propose/support/analyze/neutral/ffs
    confidence: str        # high/medium/low
    evidence_tdocs: list = field(default_factory=list)
    evidence_quotes: list = field(default_factory=list)
    llm_reasoning: str = ""
    band_positions: list = field(default_factory=list)  # list[BandPosition]
    matched_tdocs: list = field(default_factory=list)  # 현재 수치·단위 출현을 확인한 TDoc


# ═══════════════════════════════════════════════════════════════
#  유틸리티
# ═══════════════════════════════════════════════════════════════

def get_neo4j_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)


def get_qdrant_client():
    return QdrantClient(host="localhost", port=6333)


def embed_query(collection: str, query: str) -> list[float]:
    """컬렉션에 설정된 로컬 인코더로 질의를 임베딩해 벡터를 반환한다.

    질의와 적재 데이터에 같은 인코더를 사용하도록 컬렉션 이름을 전달한다.
    """
    return embed_query_local(collection, query)


def _llm_call(prompt: str, max_tokens: int = 4000) -> str:
    """원래 보고서 프롬프트를 승인 CLI로 실행한다."""
    from approved_report_agent import report_call
    return report_call(prompt, max_tokens=max_tokens)


def _parse_json_with_retry(response: str, prompt: str,
                           company: str, param_key: str, source: str) -> dict:
    """LLM 응답에서 JSON 파싱. 실패 시 1회 재시도."""
    from approved_report_agent import parse_position_response
    for attempt in range(2):
        try:
            return parse_position_response(response, "bw-scs-object")
        except (ValueError, AttributeError) as e:
            if attempt == 0:
                print(f"      [WARN] JSON 파싱 실패 ({company}/{param_key}/{source}): {e}")
                retry_prompt = (prompt + "\n\n중요: 반드시 유효한 JSON만 출력하세요. "
                               "코드블록(```) 없이 { } 만 출력.")
                response = _llm_call(retry_prompt, max_tokens=1200)
                time.sleep(0.5)
            else:
                raise ValueError(f"포지션 JSON 재시도도 실패 ({company}/{param_key}/{source})") from e


def _fix_llm_heading_level(text: str) -> str:
    text = re.sub(
        r'^다음은\s+.*?(보고서|분석|요약)(입니다|을\s+작성)[^.\n]*[.。]?\s*$',
        '', text, flags=re.MULTILINE
    )
    text = re.sub(
        r'^##\s+.*?(미팅|분석|보고서|Summary|제언|Executive|전략|경쟁|동향|Feature|Decision|Parameter).*$',
        '', text, flags=re.MULTILINE
    )
    text = re.sub(
        r'^(#{2,3})\s',
        lambda m: '#' * (len(m.group(1)) + 1) + ' ',
        text, flags=re.MULTILINE
    )
    return text.strip()


def _strip_llm_tables(text: str) -> str:
    """LLM 출력에서 Markdown 테이블을 제거한다.

    LLM이 프롬프트 지시에도 불구하고 비교표를 생성하거나, 테이블 셀이
    수천 자로 길어지는 경우를 처리한다. 코드가 별도 표를 만드는 섹션에서 사용한다.
    """
    lines = text.split("\n")
    out = []
    in_table = False
    for line in lines:
        stripped = line.strip()
        # 테이블 행 감지: |로 시작하거나, 구분선 |---|
        if stripped.startswith("|") or re.match(r'^\|[-:| ]+\|$', stripped):
            in_table = True
            continue
        # 테이블 직후 빈 줄 건너뛰기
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


def _normalize_value(val: str) -> str:
    """값 문자열 정규화: 숫자+단위만 추출하여 정규화 (예: 'at least 200MHz' → '200 MHz')"""
    # 숫자+단위 패턴 추출 (예: "200MHz", "30 kHz", "at least 200 MHz")
    match = re.search(r'(?<![\d.])(\d+(?:\.\d+)?)\s*(MHz|kHz|GHz)\b', val, re.IGNORECASE)
    if match:
        num, unit = match.group(1), match.group(2)
        # 표준 단위 형식 통일: MHz, kHz, GHz
        unit_map = {"mhz": "MHz", "khz": "kHz", "ghz": "GHz"}
        unit = unit_map.get(unit.lower(), unit)
        return f"{num} {unit}"
    # 매칭 실패시 공백만 정리
    stripped = re.sub(r'\s+', '', val)
    return re.sub(r'(\d+)(MHz|kHz|GHz)', r'\1 \2', stripped)


def _is_valid_position(bp_or_pos) -> bool:
    """시뮬레이션 값, 기존 결론, 비-수치 값 등을 필터링"""
    stance = getattr(bp_or_pos, 'stance', '') or ''
    stance_lower = stance.lower().strip()
    # 시뮬레이션/기존결론/stop studying 등은 제외
    if any(kw in stance_lower for kw in ["simulation", "stop", "existing", "used in"]):
        return False
    # 값에 숫자가 없으면 제외 (예: "same as the SCS for...")
    value = getattr(bp_or_pos, 'value', '') or getattr(bp_or_pos, 'preferred_value', '') or ''
    if not re.search(r'\d', value):
        return False
    return True


_BAND_DISPLAY = {
    "sub-6GHz": "sub-6GHz",
    "around 7GHz": "around 7GHz",
    "FR2": "FR2",
    "around 15GHz": "around 15GHz",
    "52GHz+": "52GHz+",
    "all": "all bands",
}


def _normalize_band(band: str) -> str:
    """대역 문자열 정규화 → 표시용 라벨 반환.

    "around 7GHz" 변형 8+가지를 단일 키로 통합하여
    Decision Matrix 지지도 집계 왜곡을 방지한다.
    """
    if not band:
        return "all bands"
    value = band.lower().strip()
    if "fr2" in value or "mmwave" in value or "mm-wave" in value:
        return "FR2"
    if "fr1" in value or "sub-6" in value or "sub 6" in value:
        return "sub-6GHz"
    match = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(ghz|mhz)\b", value)
    if not match:
        return "all bands"
    ghz = float(match.group(1)) / (1000 if match.group(2) == "mhz" else 1)
    if ghz < 6:
        return "sub-6GHz"
    if 6.425 <= ghz <= 8.4:
        return "around 7GHz"
    if 14 <= ghz <= 16:
        return "around 15GHz"
    if 24.25 <= ghz <= 52.6:
        return "FR2"
    if ghz > 52.6:
        return "52GHz+"
    return "all bands"


def _set_representative(cp: CompanyPosition):
    """band_positions에서 대표값 자동 설정 (propose > support > ffs, high > medium > low)"""
    if not cp.band_positions:
        return
    stance_rank = {"propose": 4, "support": 3, "prefer": 3, "ffs": 2, "analyze": 1, "neutral": 0}
    conf_rank = {"high": 3, "medium": 2, "low": 1}
    ranked = sorted(
        cp.band_positions,
        key=lambda bp: (stance_rank.get(bp.stance, 0), conf_rank.get(bp.confidence, 0)),
        reverse=True,
    )
    cp.preferred_value = ranked[0].value
    cp.stance = ranked[0].stance
    cp.confidence = ranked[0].confidence
    if ranked[0].evidence_quote and not cp.evidence_quotes:
        cp.evidence_quotes = [ranked[0].evidence_quote]


def _dedup_positions(positions: list) -> list:
    """같은 (company, parameter, value, band, stance)의 출처를 합친다.
    값 정규화: '100MHz' = '100 MHz' = '100  MHz' 동일 취급.
    band_positions가 있으면 개별 BandPosition을 CompanyPosition으로 풀어서 처리.
    """
    conf_rank = {"high": 3, "medium": 2, "low": 1}

    # band_positions를 개별 CompanyPosition으로 풀기 (비-position stance 필터링)
    expanded = []
    for p in positions:
        if p.band_positions:
            for bp in p.band_positions:
                if not _is_valid_position(bp):
                    continue
                expanded.append(CompanyPosition(
                    company=p.company,
                    parameter=p.parameter,
                    preferred_value=bp.value,
                    stance=bp.stance,
                    confidence=bp.confidence,
                    evidence_tdocs=p.evidence_tdocs,
                    evidence_quotes=[bp.evidence_quote] if bp.evidence_quote else p.evidence_quotes,
                    llm_reasoning=f"[{bp.band_context}] " + p.llm_reasoning if bp.band_context else p.llm_reasoning,
                    band_positions=[bp],
                ))
        else:
            if _is_valid_position(p):
                expanded.append(p)

    best = {}
    for p in expanded:
        norm_val = _normalize_value(p.preferred_value) if p.preferred_value != "N/A" else "N/A"
        p.preferred_value = norm_val
        # band_context 추출: band_positions[0] 또는 llm_reasoning에서
        band_ctx = "all"
        if p.band_positions:
            band_ctx = _normalize_band(p.band_positions[0].band_context)
        elif p.llm_reasoning and p.llm_reasoning.startswith("["):
            bracket_end = p.llm_reasoning.find("]")
            if bracket_end > 0:
                band_ctx = _normalize_band(p.llm_reasoning[1:bracket_end])
        key = (p.company, p.parameter, norm_val, band_ctx, p.stance)
        existing = best.get(key)
        if existing is None:
            best[key] = p
        else:
            references = list(dict.fromkeys(existing.evidence_tdocs + p.evidence_tdocs))
            quotes = list(dict.fromkeys(existing.evidence_quotes + p.evidence_quotes))
            p_rank = conf_rank.get(p.confidence, 0)
            e_rank = conf_rank.get(existing.confidence, 0)
            if p_rank > e_rank or (
                p_rank == e_rank
                and len(p.evidence_tdocs) > len(existing.evidence_tdocs)
            ):
                best[key] = p
            best[key].evidence_tdocs = references
            best[key].evidence_quotes = quotes
    return list(best.values())


def _recalculate_confidence(positions: list) -> list:
    """LLM 반환 confidence를 무시하고 데이터 기반으로 재산출.

    산출 기준:
    - high: 같은 수치·단위를 확인한 TDoc이 2개 이상 회의를 연결
    - medium: 출현 확인을 통과하고 high·low 조건에 해당하지 않는 나머지 항목
    - low: UNVERIFIED 마킹 OR TR에서만 간접 추출

    이 함수는 _dedup_positions() 이후에 호출해야 합니다.
    """
    # 각 Position의 confidence 재산출
    for p in positions:
        if p.preferred_value == "N/A":
            p.confidence = "low"
            continue

        # UNVERIFIED는 무조건 low
        if "[VERIFIED]" not in p.llm_reasoning or "[UNVERIFIED]" in p.llm_reasoning:
            p.confidence = "low"
            continue

        # 합의 항목과 회사별 입장의 원문 대조 결과는 별도로 취급한다.
        # 2) TR에서만 추출 (evidence_tdocs가 TR로만 구성) → low
        if p.evidence_tdocs and all(
            td.startswith("TR") for td in p.evidence_tdocs
        ):
            p.confidence = "low"
            continue

        # 3) 같은 수치·단위가 확인된 TDoc이 2개 이상 회의에 연결되면 high
        unique_meetings = set()
        for td in p.matched_tdocs:
            meeting = TDOC_MEETING_MAP.get(td, "")
            if meeting:
                unique_meetings.add(meeting)
        if len(unique_meetings) >= 2:
            p.confidence = "high"
            continue

        # 4) 기본: medium
        p.confidence = "medium"

    return positions


def _source_to_labels(source_list) -> list[str]:
    """VectorDB source 필드(배열)에서 추적 대상 회사 레이블 추출"""
    if not source_list:
        return []
    if isinstance(source_list, str):
        source_list = [source_list]
    labels = []
    for s in source_list:
        for label, aliases in ALL_TRACKED.items():
            if any(alias.lower() in s.lower() for alias in aliases):
                if label not in labels:
                    labels.append(label)
    return labels


# ═══════════════════════════════════════════════════════════════
#  Phase A: KG 데이터 수집 (Neo4j)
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
    r = tx.run("""
        MATCH (t:Tdoc)-[:BELONGS_TO]->(ai:AgendaItem)
        WHERE ai.agendaNumber STARTS WITH '11.'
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
    r = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        WITH a, m, ai, coalesce(ai.agendaNumber, 'N/A') AS aiNum
        WHERE m.meetingNumber IN $meetings AND ((aiNum STARTS WITH '11.' AND m.meetingNumberInt >= $minMeeting)
           OR ANY(kw IN $keywords WHERE a.content CONTAINS kw))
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
    """, keywords=FILTER_6G_KEYWORDS, minMeeting=MIN_MEETING_FOR_6G_AGENDA, meetings=meetings)
    return [dict(rec) for rec in r]


def fetch_6g_conclusions(tx, meetings: list[str]) -> list[dict]:
    r = tx.run("""
        MATCH (c:Conclusion)-[:MADE_AT]->(m:Meeting)
        OPTIONAL MATCH (c)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        WITH c, m, coalesce(ai.agendaNumber, 'N/A') AS aiNum
        WHERE m.meetingNumber IN $meetings AND ((aiNum STARTS WITH '11.' AND m.meetingNumberInt >= $minMeeting)
           OR ANY(kw IN $keywords WHERE c.content CONTAINS kw))
        RETURN c.resolutionId AS id,
               COALESCE(c.contentWithEquations, c.content) AS content,
               c.content AS searchContent,
               c.hasConsensus AS hasConsensus,
               aiNum AS agendaNumber,
               m.meetingNumber AS meetingNumber,
               m.meetingNumberInt AS meetingNumberInt
        ORDER BY m.meetingNumberInt DESC, aiNum
    """, keywords=FILTER_6G_KEYWORDS, minMeeting=MIN_MEETING_FOR_6G_AGENDA, meetings=meetings)
    return [dict(rec) for rec in r]


def fetch_6g_working_assumptions(tx, meetings: list[str]) -> list[dict]:
    r = tx.run("""
        MATCH (wa:WorkingAssumption)-[:MADE_AT]->(m:Meeting)
        OPTIONAL MATCH (wa)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        WITH wa, m, coalesce(ai.agendaNumber, 'N/A') AS aiNum
        WHERE m.meetingNumber IN $meetings AND ((aiNum STARTS WITH '11.' AND m.meetingNumberInt >= $minMeeting)
           OR ANY(kw IN $keywords WHERE wa.content CONTAINS kw))
        RETURN wa.resolutionId AS id,
               COALESCE(wa.contentWithEquations, wa.content) AS content,
               wa.content AS searchContent,
               wa.hasFFS AS hasFFS,
               wa.hasTBD AS hasTBD,
               aiNum AS agendaNumber,
               m.meetingNumber AS meetingNumber,
               m.meetingNumberInt AS meetingNumberInt
        ORDER BY m.meetingNumberInt DESC
    """, keywords=FILTER_6G_KEYWORDS, minMeeting=MIN_MEETING_FOR_6G_AGENDA, meetings=meetings)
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


def fetch_bw_scs_sections(tx) -> list[dict]:
    """Phase-3 KG: BW/SCS 관련 TS Section 계층 정보 검색"""
    r = tx.run("""
        MATCH (sec:Section)-[:BELONGS_TO_SPEC]->(sp:Spec)
        WHERE sec.sectionTitle =~ '(?i).*(bandwidth|channel BW|subcarrier.?spacing|numerology|frame.?structure|resource.?block|SCS|OFDM).*'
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
    """meetings는 detect_meetings가 선택한 meetingNumber 목록이다. 회의별 질의에 이 목록을 적용한다."""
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
            data["bw_scs_sections"] = session.execute_read(fetch_bw_scs_sections)
    finally:
        driver.close()

    seen = set()
    merged_tdocs = []
    for t in data["tdocs_by_wi"] + data["tdocs_by_agenda"]:
        if t["tdocNumber"] not in seen:
            seen.add(t["tdocNumber"])
            merged_tdocs.append(t)
    data["all_6g_tdocs"] = merged_tdocs

    # 6G TDoc 번호 집합 (VectorDB 필터용)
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
#  Phase A+: VectorDB 시맨틱 검색
# ═══════════════════════════════════════════════════════════════

def search_tdoc_vectordb(qdrant: QdrantClient,
                          kg_data: dict, meetings: list[str], *,
                          observations: dict | None = None) -> dict[str, list[dict]]:
    """Phase-6 VectorDB (tdoc_chunks)에서 BW/SCS 관련 TDoc 본문 검색

    Returns: { param_key: [{ score, tdocNumber, source, content, ... }] }
    """
    results = {}

    for param_key, config in PARAMETERS.items():
        param_results = []
        # 중복 제거는 파라미터 안에서만 한다(search_tr_vectordb·search_cr_vectordb 와 같은 범위).
        # 한 청크가 BW 와 SCS 를 함께 다루면 두 파라미터의 증거로 모두 남아야 한다.
        seen_chunks = set()

        for query_text in config["search_queries"]:
            try:
                query_vec = _observe_vdb_call(observations, "ran1_tdoc_chunks", "embedding", embed_query, "ran1_tdoc_chunks", query_text)
            except Exception as e:
                print(f"    [WARN] 임베딩 실패: {query_text[:40]}... → {type(e).__name__}")
                continue

            # 6G agenda item 필터 (11.x) — Phase-6에서 agendaItem 필드 사용
            try:
                hits = _observe_vdb_call(
                    observations, "ran1_tdoc_chunks", "query", qdrant.query_points,
                    collection_name="ran1_tdoc_chunks",
                    query=query_vec,
                    query_filter=Filter(
                        must=[FieldCondition(key="meetingId", match=MatchAny(any=meetings))],
                        should=[
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.1")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.2")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.3")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.3.1")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.3.2")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.4")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.4.1")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.4.2")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.5")),
                            FieldCondition(key="agendaItem",
                                           match=MatchValue(value="11.6")),
                        ]
                    ),
                    limit=20,
                    with_payload=True,
                )
            except Exception as e:
                print(f"    [WARN] Qdrant 검색 실패: {type(e).__name__}")
                # 검색 요청이 실패하면 의제 필터를 제외하고 같은 회의 범위로 재시도한다.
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

                param_results.append({
                    "score": round(hit.score, 4),
                    "tdocNumber": p.get("tdocNumber", ""),
                    "meetingId": p.get("meetingId", ""),
                    "source": p.get("source", []),
                    "agendaItem": p.get("agendaItem", ""),
                    "sectionTitle": p.get("sectionTitle", ""),
                    "content": content,
                    "query": query_text,
                })

            time.sleep(0.3)  # Rate limit

        # 점수 내림차순 정렬, 상위 제한
        param_results.sort(key=lambda x: -x["score"])
        param_results = param_results[:50]

        # ── Stage 2: 미발견 회사 대상 targeted search ──
        tdoc_company_map = kg_data.get("tdoc_company_map", {})
        found_companies = set()
        for chunk in param_results:
            tdoc_num = chunk.get("tdocNumber", "")
            labels = tdoc_company_map.get(tdoc_num, [])
            if not labels:
                labels = _source_to_labels(chunk.get("source", []))
            for lbl in labels:
                if lbl in ALL_TRACKED:
                    found_companies.add(lbl)

        missing_companies = set(ALL_TRACKED.keys()) - found_companies
        if missing_companies:
            param_label = config["label"]
            print(f"    → Stage 2: {', '.join(sorted(missing_companies))} 미발견 → targeted search")
            for company in missing_companies:
                targeted_query = f"{company} {param_label} proposal position 6G radio"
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
                                               match=MatchValue(value=f"11.{i}"))
                                for i in ["1", "2", "3", "3.1", "3.2", "4", "4.1", "4.2", "5", "6"]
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
                        param_results.append({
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

        results[param_key] = param_results

    return results


def search_tr_vectordb(qdrant: QdrantClient, *, observations: dict | None = None) -> dict[str, list[dict]]:
    """Phase-9 VectorDB (tr_sections)에서 TR 38.760-1 BW/SCS 관련 내용 검색"""
    results = {}

    for param_key, config in PARAMETERS.items():
        param_results = []
        seen = set()

        for query_text in config.get("tr_queries", []):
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
                # 이 호출부는 아래 프롬프트와 출처에 TR 38.760-1을 명시한다.
                # 다른 TR로 대체하면 그 본문이 잘못된 문서 식별자를 달고 인용된다.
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

                param_results.append({
                    "score": round(hit.score, 4),
                    "trSectionId": sid,
                    "trNumber": p.get("trNumber", ""),
                    "sectionNumber": p.get("sectionNumber", ""),
                    "sectionTitle": p.get("sectionTitle", ""),
                    "text": text,
                })

            time.sleep(0.3)

        param_results.sort(key=lambda x: -x["score"])
        results[param_key] = param_results[:20]

    return results


def search_cr_vectordb(qdrant: QdrantClient, *, observations: dict | None = None) -> dict[str, list[dict]]:
    """CR VectorDB (cr_chunks)에서 BW/SCS 관련 CR 변경 본문 검색"""
    results = {}

    for param_key, config in PARAMETERS.items():
        param_results = []
        seen = set()

        for query_text in config.get("cr_queries", []):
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
                print(f"    [WARN] 검색 요청 실패: {type(error).__name__}")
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

                param_results.append({
                    "score": round(hit.score, 4),
                    "chunkId": chunk_id,
                    "crNumber": p.get("crNumber", ""),
                    "tdocNumber": p.get("tdocNumber", ""),
                    "specNumber": p.get("specNumber", ""),
                    "sectionTitle": p.get("sectionTitle", ""),
                    "text": text,
                })

            time.sleep(0.3)

        param_results.sort(key=lambda x: -x["score"])
        results[param_key] = param_results[:15]

    return results


def search_ts_baseline(qdrant: QdrantClient, *, observations: dict | None = None) -> dict[str, list[dict]]:
    """TS Section VDB (ts_sections)에서 5G NR BW/SCS 현행 정의 검색"""
    results = {}

    for param_key, queries in BASELINE_QUERIES.items():
        param_results = []
        seen = set()

        for query_text in queries:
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
                print(f"    [WARN] 검색 요청 실패: {type(error).__name__}")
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

                param_results.append({
                    "score": round(hit.score, 4),
                    "sectionId": sid,
                    "specNumber": p.get("specNumber", ""),
                    "sectionNumber": p.get("sectionNumber", ""),
                    "sectionTitle": p.get("sectionTitle", ""),
                    "level": p.get("level", 0),
                    "text": text,
                })

            time.sleep(0.3)

        param_results.sort(key=lambda x: -x["score"])
        results[param_key] = param_results[:15]

    return results


# ═══════════════════════════════════════════════════════════════
#  Phase A++ : 디스크 기반 TDoc 본문 검색 (Phase-6 VDB 대체)
# ═══════════════════════════════════════════════════════════════

TDOC_PARSED_BASE = PROJECT_ROOT / "vectordb" / "parsed" / "tdocs" / "RAN1"

# BW/SCS 관련 TDoc 선별 키워드 (제목 또는 본문)
_TITLE_KW_SCS = [
    "numerology", "frame structure", "subcarrier spacing", "SCS",
    "slot structure",
]
_TITLE_KW_BW = [
    "channel bandwidth", "channel BW", "CBW", "min channel BW",
    "bandwidth part", "spectrum",
]
_BODY_KW_SCS = [
    "subcarrier spacing", "SCS", "15 kHz", "30 kHz", "60 kHz",
    "120 kHz", "480 kHz", "15kHz", "30kHz", "60kHz", "120kHz",
]
_BODY_KW_BW = [
    "channel bandwidth", "200 MHz", "400 MHz", "100 MHz", "800 MHz",
    "200MHz", "400MHz", "100MHz",
]


def _agenda_matches(agenda: str, prefixes: list[str]) -> bool:
    """지정한 번호 또는 점으로 구분되는 하위 의제와 일치한다."""
    return any(agenda == prefix.rstrip(".") or agenda.startswith(prefix.rstrip(".") + ".")
               for prefix in prefixes)


def detect_meetings(n: int = DEFAULT_N_MEETINGS,
                    agenda_prefixes: list[str] = None) -> dict:
    """최근 N개 회의를 탐색하여 6G TDoc 포함 여부로 분류.

    Returns: {
        "included": [{"meeting": str, "tdoc_count": int, "reason": str}],
        "excluded": [{"meeting": str, "tdoc_count": int, "reason": str}],
        "scan_summary": str,
        "n_scanned": int,
    }
    """
    if type(n) is not int or n <= 0:
        raise ValueError("탐색할 회의 수는 양의 정수여야 합니다.")
    if agenda_prefixes is None:
        agenda_prefixes = ["11"]

    base = TDOC_PARSED_BASE
    if not base.is_dir():
        return {"included": [], "excluded": [],
                "scan_summary": f"디렉토리 없음: {base}", "n_scanned": 0}

    # 모든 회의 디렉토리를 meetingNumberInt DESC 정렬
    all_meetings = sorted(
        [d.name for d in base.iterdir() if d.is_dir() and "#" in d.name],
        key=_meeting_sort_key,
        reverse=True,
    )

    # 상위 N개 선택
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
                "reason": f"6G TDoc {six_g_count}건 존재",
            })
        else:
            reason = "6G 관련 TDoc 없음 (Agenda 11.x = 0건)"
            excluded.append({
                "meeting": meeting,
                "tdoc_count": 0,
                "reason": reason,
            })

    # included는 최신 우선 정렬 (이미 됨)
    summary = (f"최근 {len(target)}개 회의 탐색 → "
               f"{len(included)}개 포함, {len(excluded)}개 제외")

    return {
        "included": included,
        "excluded": excluded,
        "scan_summary": summary,
        "n_scanned": len(target),
    }


def load_6g_tdoc_chunks_from_disk(
    meetings: list[str] = None,
    agenda_prefixes: list[str] = None,
    tdoc_company_map: dict[str, list[str]] = None,
) -> dict[str, list[dict]]:
    """디스크에서 6G TDoc 청크를 직접 읽어 회사별·파라미터별로 분류.

    Returns:
        {"channel_bandwidth": [...chunks], "subcarrier_spacing": [...chunks]}
        각 chunk는 {tdocNumber, meetingId, source, agendaItem, title, content,
                    sectionTitle, chunkIndex, tokenCount} 포함.
    """
    if meetings is None:
        meetings = ["RAN1#122", "RAN1#122b"]
    if agenda_prefixes is None:
        agenda_prefixes = ["11"]

    results = {"channel_bandwidth": [], "subcarrier_spacing": []}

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

            # 6G agenda item 필터 (11.x)
            if not _agenda_matches(ai, agenda_prefixes):
                continue

            title = meta.get("title", "")
            source = meta.get("source", [])
            tdoc_num = meta.get("tdocNumber", tdoc_dir.name)

            # TDOC_MEETING_MAP 갱신 (TDoc→Meeting 매핑)
            if tdoc_num and tdoc_num not in TDOC_MEETING_MAP:
                TDOC_MEETING_MAP[tdoc_num] = meeting

            # source가 비어있으면 KG tdoc_company_map으로 보강
            if not source and tdoc_company_map:
                kg_companies = tdoc_company_map.get(tdoc_num, [])
                if kg_companies:
                    source = kg_companies

            # 제목 기반 파라미터 분류
            title_lower = title.lower()
            is_scs_title = any(kw.lower() in title_lower for kw in _TITLE_KW_SCS)
            is_bw_title = any(kw.lower() in title_lower for kw in _TITLE_KW_BW)

            chunks = data.get("chunks", [])
            for ch in chunks:
                content = ch.get("content", "")
                if not content or len(content) < 50:
                    continue

                content_lower = content.lower()
                chunk_info = {
                    "tdocNumber": tdoc_num,
                    "meetingId": meeting,
                    "source": source,
                    "agendaItem": ai,
                    "title": title,
                    "sectionTitle": ch.get("sectionTitle", ""),
                    "content": content,
                    "chunkIndex": ch.get("chunkIndex", 0),
                    "tokenCount": ch.get("tokenCount", 0),
                }

                # SCS 관련 판정
                has_scs_body = any(kw.lower() in content_lower
                                   for kw in _BODY_KW_SCS)
                if is_scs_title or has_scs_body:
                    results["subcarrier_spacing"].append(chunk_info)

                # BW 관련 판정
                has_bw_body = any(kw.lower() in content_lower
                                  for kw in _BODY_KW_BW)
                if is_bw_title or has_bw_body:
                    results["channel_bandwidth"].append(chunk_info)

    return results


def _position_from_response(parsed: dict, company: str, param_key: str,
                            tdoc_refs: list[str]) -> CompanyPosition:
    """디스크·VectorDB 응답을 같은 규칙으로 대역별 입장과 출처에 연결한다."""
    bands = [BandPosition(
        band_context=item.get("band_context", "all bands"),
        value=item["value"], stance=item.get("stance", "analyze"),
        confidence=item.get("confidence", "medium"),
        evidence_quote=item.get("evidence", "")[:300],
    ) for item in parsed.get("positions", []) if item.get("value")]
    position = CompanyPosition(
        company=company, parameter=param_key, preferred_value="N/A",
        stance="neutral", confidence="low",
        evidence_tdocs=list(dict.fromkeys(tdoc_refs)),
        evidence_quotes=[] if bands else ["(명시적 선호 미발견)"],
        llm_reasoning=parsed.get("reasoning", "")[:200] or "(Position 미발견)",
        band_positions=bands,
    )
    if bands:
        _set_representative(position)
    return position


def extract_positions_from_disk_tdocs(
    disk_chunks: dict[str, list[dict]],
) -> list[CompanyPosition]:
    """디스크에서 읽은 TDoc 청크에서 회사별 BW/SCS Position을 LLM으로 추출.

    Qdrant 없이 동작. 회사별로 청크를 그룹핑 후 LLM에 전달.
    """
    positions = []

    for param_key, all_chunks in disk_chunks.items():
        param_label = PARAMETERS[param_key]["label"]
        candidate_values = ", ".join(PARAMETERS[param_key]["candidate_values"])

        if not all_chunks:
            print(f"    → {param_label}: 디스크 청크 없음")
            continue

        # 추적 대상 회사별로 그룹핑
        company_chunks: dict[str, list[dict]] = defaultdict(list)
        for ch in all_chunks:
            labels = _source_to_labels(ch.get("source", []))
            for lbl in labels:
                company_chunks[lbl].append(ch)

        # 추적 대상 회사만 필터 (ALL_TRACKED)
        tracked = {k: v for k, v in company_chunks.items()
                   if k in ALL_TRACKED}

        print(f"    → {param_label}: {len(all_chunks)} 청크, "
              f"{len(tracked)} 추적 회사 ({', '.join(sorted(tracked.keys()))})")

        for company, chunks_list in tracked.items():
            # 파라미터 관련 키워드 밀도 높은 chunk 우선, 최신 회의 우선
            kw_list = (PARAMETERS[param_key].get("candidate_values", [])
                       + PARAMETERS[param_key].get("search_queries", [])[:2])
            def _relevance(c):
                ct = c.get("content", "").lower()
                ct_nospace = ct.replace(" ", "")
                hits = sum(
                    1 for kw in kw_list
                    if kw.lower() in ct or kw.lower().replace(" ", "") in ct_nospace
                )
                return hits
            chunks_sorted = sorted(
                chunks_list,
                key=lambda c: (_relevance(c), _meeting_sort_key(c.get("meetingId", ""))),
                reverse=True,
            )
            top_chunks = chunks_sorted[:8]

            chunks_text = ""
            tdoc_refs = []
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

            prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가입니다.
아래는 **{company}**가 제출한 6G 관련 TDoc 본문 발췌입니다.
이 텍스트에서 **{param_label}**에 대한 {company}의 **모든** Position을 대역(band)별로 추출하세요.

후보 값: {candidate_values}

=== TDoc 본문 ===
{chunks_text}

---

**규칙**:
1. 회사가 **대역별로 다른 값**을 제안하는 경우 각각 별도 항목으로 추출 (예: 7GHz용 200MHz, 15GHz용 400MHz)
2. "Proposal N: ..." 패턴 → stance="propose"
3. "FFS: whether X is feasible" 패턴 → stance="ffs" (propose와 반드시 구분!)
4. 같은 대역에서 propose와 ffs가 모두 있으면 **둘 다** 추출
5. 대역 구분이 없으면 band_context="all bands"

아래 JSON 형식으로만 응답하세요. JSON만 출력하세요.

```json
{{
  "positions": [
    {{"band_context": "around 7GHz", "value": "200MHz", "stance": "propose", "confidence": "high", "evidence": "Proposal 4: For FR3, support maximum channel bandwidth of 200 MHz"}},
    {{"band_context": "15GHz", "value": "400MHz", "stance": "propose", "confidence": "high", "evidence": "Proposal 5: For around 15GHz, support 400 MHz"}},
    {{"band_context": "around 7GHz", "value": "400MHz", "stance": "ffs", "confidence": "medium", "evidence": "FFS: whether 400 MHz channel bandwidth is feasible for around 7 GHz"}}
  ],
  "reasoning": "한국어 요약 (1~2문장)"
}}
```

positions가 빈 배열이면 텍스트에서 명시적 Position이 없는 것입니다.

중요: 반드시 유효한 JSON만 출력하세요. ```json 같은 코드블록 마크업 없이 {{ }} 만 출력."""

            response = _llm_call(prompt, max_tokens=3000)
            time.sleep(0.5)

            parsed = _parse_json_with_retry(
                response, prompt, company, param_key, "disk"
            )

            position = _position_from_response(parsed, company, param_key, tdoc_refs)
            positions.append(position)
            for bp in position.band_positions:
                print(f"      {company}: {bp.value} ({bp.stance}) [{bp.band_context}]")
            if not position.band_positions:
                print(f"      {company}: N/A (Position 미발견)")

    return positions


# ═══════════════════════════════════════════════════════════════
#  Phase B: LLM Position 추출
# ═══════════════════════════════════════════════════════════════

def extract_positions_from_chunks(tdoc_results: dict[str, list[dict]],
                                   kg_data: dict) -> list[CompanyPosition]:
    """VectorDB 검색 결과에서 회사별 BW/SCS Position을 LLM으로 추출"""
    positions = []
    tdoc_company_map = kg_data.get("tdoc_company_map", {})

    for param_key, chunks in tdoc_results.items():
        param_label = PARAMETERS[param_key]["label"]
        candidate_values = ", ".join(PARAMETERS[param_key]["candidate_values"])

        if not chunks:
            print(f"    → {param_label}: 검색 결과 없음")
            continue

        # 회사별로 chunks 그룹핑
        company_chunks = defaultdict(list)
        for chunk in chunks:
            tdoc_num = chunk.get("tdocNumber", "")
            source = chunk.get("source", [])

            # 1차: KG 매핑 (정확)
            labels = tdoc_company_map.get(tdoc_num, [])
            # 2차: VectorDB source 필드
            if not labels:
                labels = _source_to_labels(source)
            # 3차: source 원본
            if not labels and source:
                labels = source if isinstance(source, list) else [source]

            for lbl in labels:
                company_chunks[lbl].append(chunk)

        print(f"    → {param_label}: {len(chunks)} chunks, "
              f"{len(company_chunks)} 회사 그룹")

        # 회사별 LLM Position 추출 (multi-band array)
        for company, chunks_list in company_chunks.items():
            top_chunks = chunks_list[:5]
            chunks_text = ""
            tdoc_refs = []
            for i, ch in enumerate(top_chunks, 1):
                content = ch["content"][:3000]
                chunks_text += f"\n--- Chunk {i} (TDoc: {ch['tdocNumber']}, "
                chunks_text += f"Section: {ch.get('sectionTitle', 'N/A')}) ---\n"
                chunks_text += content + "\n"
                if ch["tdocNumber"] not in tdoc_refs:
                    tdoc_refs.append(ch["tdocNumber"])

            prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가입니다.
아래는 **{company}**가 제출한 6G 관련 TDoc 본문 발췌입니다.
이 텍스트에서 **{param_label}**에 대한 {company}의 **모든** Position을 대역(band)별로 추출하세요.

후보 값: {candidate_values}

{chunks_text}

---

**규칙**:
1. 대역별로 다른 값이면 각각 별도 항목으로 추출
2. "Proposal N: ..." → stance="propose"
3. "FFS: whether X is feasible" → stance="ffs" (propose와 구분!)
4. 같은 대역에서 propose와 ffs가 모두 있으면 둘 다 추출
5. 대역 구분이 없으면 band_context="all bands"
6. 텍스트에 명확한 Position이 없으면 positions를 빈 배열로

아래 JSON 형식으로만 응답하세요. JSON만 출력하세요.

```json
{{
  "positions": [
    {{"band_context": "around 7GHz", "value": "200MHz", "stance": "propose", "confidence": "high", "evidence": "원문 인용"}}
  ],
  "reasoning": "한국어 요약 (1~2문장)"
}}
```

중요: 반드시 유효한 JSON만 출력하세요. ```json 같은 코드블록 마크업 없이 {{ }} 만 출력."""

            response = _llm_call(prompt, max_tokens=3000)
            time.sleep(0.5)

            parsed = _parse_json_with_retry(
                response, prompt, company, param_key, "vdb"
            )

            positions.append(_position_from_response(parsed, company, param_key, tdoc_refs))

    return positions


def extract_positions_from_tr(tr_results: dict[str, list[dict]],
                               agreements: list[dict]) -> list[CompanyPosition]:
    """TR 38.760-1 본문 + Agreement 원문에서 전체 BW/SCS Position을 LLM 추출

    회수한 TR 절과 관련 키워드가 있는 Agreement 본문을 함께 전달한다.
    입력에 명시된 회사 입장과 합의 값을 구분하여 추출하도록 요청한다.
    """
    positions = []

    for param_key, sections in tr_results.items():
        param_label = PARAMETERS[param_key]["label"]
        candidate_values = ", ".join(PARAMETERS[param_key]["candidate_values"])

        if not sections:
            continue

        # TR 38.760-1 관련 섹션 본문 취합
        tr_text = ""
        for i, sec in enumerate(sections[:8], 1):
            text = sec.get("text", "")[:3000]
            tr_text += f"\n--- TR Section {i}: {sec.get('sectionNumber', '')} "
            tr_text += f"{sec.get('sectionTitle', '')} ---\n"
            tr_text += text + "\n"

        # Agreement 원문 중 관련 내용 취합
        agr_text = ""
        keywords = PARAM_CLASSIFY_KEYWORDS.get(
            "bandwidth" if param_key == "channel_bandwidth" else "scs", []
        )
        relevant_agrs = []
        for a in agreements:
            content = a.get("searchContent", "") or a.get("content", "")
            if any(kw.lower() in content.lower() for kw in keywords):
                relevant_agrs.append(a)

        for i, a in enumerate(relevant_agrs[:10], 1):
            content = a.get("content", "")[:500]
            agr_text += f"\n--- Agreement [{a['id']}] ({a.get('meetingNumber', '')}) ---\n"
            agr_text += content + "\n"

        if not tr_text and not agr_text:
            continue

        prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가입니다.

아래는 6G Study Item (TR 38.760-1) 보고서 본문과 RAN1 회의 Agreement 원문입니다.
이 텍스트들에서 **{param_label}**에 대한 **각 회사(NEV)별 구체적 Position**을 추출하세요.

분석 대상 회사: Ericsson, Nokia, Huawei, Samsung, ZTE, Qualcomm, MediaTek
후보 값: {candidate_values}

=== TR 38.760-1 본문 ===
{tr_text}

=== Agreement 원문 ===
{agr_text}

---

아래 JSON 배열 형식으로 응답하세요. JSON만 출력하세요.
텍스트에서 특정 회사의 명시적 선호가 확인되지 않아도,
**합의된 값(agreed values)**이 있으면 "consensus"로 표기하세요.

stance 구분:
- **propose**: "Proposal N: ..." 공식 제안
- **ffs**: "FFS: whether X" 추가 검토 대상. propose와 반드시 구분!
- **support/consensus/analyze/neutral**: 각각 지지/합의/분석/중립

```json
[
  {{
    "company": "Ericsson",
    "preferred_value": "400MHz",
    "band_context": "all bands",
    "stance": "propose|support|consensus|analyze|neutral|ffs",
    "confidence": "high|medium|low",
    "evidence_quote": "원문 핵심 인용 (영어 원문 그대로, 1~2문장)",
    "reasoning": "한국어 설명 (1~2문장)"
  }},
  {{
    "company": "consensus",
    "preferred_value": "30kHz",
    "band_context": "all bands",
    "stance": "agreement",
    "confidence": "high",
    "evidence_quote": "The following subcarrier spacing is at least supported: 15kHz for FDD...",
    "reasoning": "RAN1 Agreement에서 합의된 SCS 값"
  }}
]
```

규칙:
- 텍스트에 명시적으로 언급된 내용만 추출. 추측하지 마세요.
- 회사명이 텍스트에 없으면 해당 회사를 포함하지 마세요.
- 합의된 값(agreed)은 company="consensus"로 표기하세요.
- 복수의 값이 합의되었으면 각 값을 별도 항목으로 추출하세요.
- band_context: 어떤 주파수 대역인지 명시 (예: "around 7GHz", "15GHz", "all bands")
- 같은 회사가 대역별로 다른 값이면 각각 별도 항목으로 추출하세요."""

        response = _llm_call(prompt, max_tokens=3000)
        time.sleep(1)

        from approved_report_agent import parse_position_response
        parsed_list = parse_position_response(response, "bw-scs-array")

        for item in parsed_list:
            company = item.get("company", "")
            pref_val = item.get("preferred_value", "N/A")
            if not company or not pref_val or pref_val == "N/A":
                continue

            band_ctx = item.get("band_context", "")
            reasoning = item.get("reasoning", "")[:200]
            if band_ctx:
                reasoning = f"[{band_ctx}] {reasoning}"

            bp_list = []
            if band_ctx and pref_val:
                bp_list = [BandPosition(
                    band_context=band_ctx,
                    value=pref_val,
                    stance=item.get("stance", "analyze"),
                    confidence=item.get("confidence", "medium"),
                    evidence_quote=item.get("evidence_quote", "")[:300],
                )]

            positions.append(CompanyPosition(
                company=company,
                parameter=param_key,
                preferred_value=pref_val,
                stance=item.get("stance", "analyze"),
                confidence=item.get("confidence", "medium"),
                evidence_tdocs=["TR 38.760-1"],
                evidence_quotes=[item.get("evidence_quote", "")[:300]],
                llm_reasoning=reasoning,
                band_positions=bp_list,
            ))

        print(f"    → {param_label}: {len([p for p in parsed_list if p.get('preferred_value', 'N/A') != 'N/A'])} positions extracted from TR+Agreement")

    return positions


# ═══════════════════════════════════════════════════════════════
#  Phase B+: 2-pass 교차 검증
# ═══════════════════════════════════════════════════════════════

def _find_chunks_by_tdoc(tdoc_number: str, disk_chunks: dict,
                          tdoc_results: dict, param_key: str) -> list[dict]:
    """disk_chunks와 tdoc_results에서 특정 TDoc의 청크를 찾아 반환"""
    found = []
    # disk_chunks에서 찾기
    for pk, chunks in disk_chunks.items():
        if pk != param_key:
            continue
        for ch in chunks:
            if ch.get("tdocNumber", "") == tdoc_number:
                found.append(ch)
    # tdoc_results에서 찾기
    for pk, chunks in tdoc_results.items():
        if pk != param_key:
            continue
        for ch in chunks:
            if ch.get("tdocNumber", "") == tdoc_number:
                found.append(ch)
    return found


def verify_positions(positions: list[CompanyPosition],
                     disk_chunks: dict,
                     tdoc_results: dict) -> list[CompanyPosition]:
    """수치+단위의 원문 출현 확인. 회사·stance·quantity 역할의 의미 검증과 구분한다.
    V/VERIFIED는 원문에서 같은 수치와 단위를 찾았다는 표시이며, 전체 Position 지지 판정이 아니다.
    원문에서 값이 확인되지 않으면 confidence를 low로 하향하고 [UNVERIFIED] 마커 추가.
    """
    verified_count = 0
    unverified_count = 0

    for p in positions:
        p.llm_reasoning = re.sub(r'\[(?:UN)?VERIFIED\]\s*', '', p.llm_reasoning)
        p.matched_tdocs = []
        if p.preferred_value == "N/A":
            continue

        # 값의 숫자 부분 추출 (예: "400 MHz" → "400")
        num_match = re.search(r'(\d+(?:\.\d+)?)\s*(MHz|kHz|GHz)\b', p.preferred_value, re.IGNORECASE)
        if not num_match:
            unverified_count += 1
            p.confidence = 'low'
            p.llm_reasoning = '[UNVERIFIED] numeric quantity/unit absent: ' + p.llm_reasoning
            continue
        val_num, val_unit = num_match.groups()

        # evidence_tdocs의 원문에서 값 존재 확인
        for tdoc in p.evidence_tdocs:
            chunks = _find_chunks_by_tdoc(tdoc, disk_chunks, tdoc_results, p.parameter)
            for ch in chunks:
                content = ch.get("content", "").lower()
                # 숫자+단위 매칭 (예: "400 MHz", "400MHz", "400 mhz")
                if re.search(rf'(?<![\d.]){re.escape(val_num)}\s*{re.escape(val_unit)}\b', content, re.IGNORECASE):
                    p.matched_tdocs.append(tdoc)
                    break

        if p.matched_tdocs:
            verified_count += 1
            p.llm_reasoning = "[VERIFIED] " + p.llm_reasoning
        else:
            unverified_count += 1
            p.confidence = "low"
            p.llm_reasoning = "[UNVERIFIED] " + p.llm_reasoning

    # N/A 포지션은 검증 불필요
    na_count = sum(1 for p in positions if p.preferred_value == "N/A")
    print(f"    → 검증 결과: {verified_count} verified, {unverified_count} unverified, {na_count} N/A (skip)")
    return positions


def _dedup_and_verify_positions(positions: list[CompanyPosition],
                                disk_chunks: dict, tdoc_results: dict) -> list[CompanyPosition]:
    """대역별 항목으로 펼친 뒤 각 수치·단위를 해당 원문에서 따로 확인한다."""
    return verify_positions(_dedup_positions(positions), disk_chunks, tdoc_results)


# ═══════════════════════════════════════════════════════════════
#  Phase C: 수렴도 계산
# ═══════════════════════════════════════════════════════════════

PARAM_CLASSIFY_KEYWORDS = {
    "bandwidth": ["bandwidth", "BW", "channel BW", "channel bandwidth"],
    "scs": ["subcarrier spacing", "SCS", "numerology"],
}


# 수렴도 판정 경계. 보고서의 범례·민감도 문장·LLM 지시문은 모두 이 두 상수에서 만든다.
# 판정 코드의 값이 정본이고, 설계 문서(feature_decision_guide.md)의 수렴도 절은 이 값과 compute_convergence 를 옮겨 적는다.
CONVERGENCE_GREEN_MIN = 0.7
CONVERGENCE_YELLOW_MIN = 0.4


def readiness_of(score: float) -> str:
    if score >= CONVERGENCE_GREEN_MIN:
        return "🟢 Green"
    if score >= CONVERGENCE_YELLOW_MIN:
        return "🟡 Yellow"
    return "🔴 Red"


def compute_convergence(kg_data: dict, param_key: str):
    param_label = PARAMETERS[param_key]["label"]
    keywords = PARAM_CLASSIFY_KEYWORDS.get(
        "bandwidth" if param_key == "channel_bandwidth" else "scs", []
    )

    def _matches(text: str) -> bool:
        if not text:
            return False
        return any(kw.lower() in text.lower() for kw in keywords)

    agr_count = sum(1 for a in kg_data["agreements"]
                    if _matches(a.get("searchContent", "")))
    ffs_count = sum(1 for a in kg_data["agreements"]
                    if _matches(a.get("searchContent", "")) and a.get("hasFFS"))
    con_count = sum(1 for c in kg_data["conclusions"]
                    if _matches(c.get("searchContent", "")))
    wa_count = sum(1 for w in kg_data["working_assumptions"]
                   if _matches(w.get("searchContent", "")))

    total = agr_count + con_count + wa_count
    if total == 0:
        score = 0.0
    else:
        score = (agr_count * 1.0 + wa_count * 0.7 - ffs_count * 0.3) / total
    score = max(0.0, min(1.0, score))

    readiness = readiness_of(score)

    return {
        "parameter": param_label,
        "agreement_count": agr_count,
        "wa_count": wa_count,
        "ffs_count": ffs_count,
        "conclusion_count": con_count,
        "total_resolution": total,
        "score": round(score, 2),
        "readiness": readiness,
    }


# ═══════════════════════════════════════════════════════════════
#  Phase C+: Agreement 원문에서 Evidence 추출
# ═══════════════════════════════════════════════════════════════

def build_evidence_from_agreements(kg_data: dict) -> list[Evidence]:
    """Agreement 원문에서 후보 수치와 주변 문맥을 추출한다."""
    evidences = []
    for agr in kg_data.get("agreements", []):
        text = agr.get("searchContent", "") or agr.get("content", "")
        for param_key, config in PARAMETERS.items():
            for pattern in config["value_patterns"]:
                for m in re.finditer(pattern, text, re.IGNORECASE):
                    value_num = m.group(1)
                    unit = "MHz" if param_key == "channel_bandwidth" else "kHz"
                    value_str = f"{value_num}{unit}"
                    if value_str not in config["candidate_values"]:
                        continue

                    start = max(0, m.start() - 100)
                    end = min(len(text), m.end() + 100)
                    context = text[start:end].strip()

                    companies = agr.get("referencedCompanies", [])
                    company = ", ".join(c for c in companies if c != "N/A") or "N/A"

                    evidences.append(Evidence(
                        tdoc_number=", ".join(agr.get("referencedTdocs", [])) or "N/A",
                        company=company,
                        meeting=agr.get("meetingNumber", ""),
                        parameter=param_key,
                        value=value_str,
                        context_quote=context[:200],
                        stance="agreement",
                        confidence=4,
                        confidence_visual="●●●●",
                        source_type="agreement",
                        source_id=agr.get("id", ""),
                        verified=True,
                    ))
    return evidences


# ═══════════════════════════════════════════════════════════════
#  Phase D: LLM 보고서 섹션 생성
# ═══════════════════════════════════════════════════════════════

def generate_consensus_summary(kg_data: dict, positions: list[CompanyPosition],
                                convergences: dict,
                                risk_text: str = "") -> str:
    """LLM: §5 합의 현황 요약 — 1페이지 이내 간결 요약.

    기존 generate_executive_summary()를 축소 대체. 데이터 나열이 아닌 현황 해석.
    risk_text: §3 리스크 섹션 원문 (시나리오와 조건을 함께 요약)
    """
    conv_lines = []
    for pk, cs in convergences.items():
        conv_lines.append(
            f"- {cs['parameter']}: 수렴도 {cs['score']} ({cs['readiness']}), "
            f"Agreement {cs['agreement_count']}건, FFS {cs['ffs_count']}건"
        )

    nev_participation = defaultdict(int)
    for t in kg_data.get("all_6g_tdocs", []):
        for company_name in t.get("companies", []):
            label = _company_to_label(company_name)
            if label:
                nev_participation[label] += 1

    total_tdocs = len(kg_data.get("all_6g_tdocs", []))
    total_agr = len(kg_data.get("agreements", []))

    # 유효 Position 수
    valid_pos = [p for p in positions if p.preferred_value != "N/A"]

    risk_inject = ""
    if risk_text:
        risk_inject = f"""
## §3 리스크 분석 초안 (근거와 가정의 구분을 유지하여 요약)
{risk_text[:6000]}
"""

    prompt = f"""당신은 3GPP 표준화 현황 요약 전문가입니다.
아래 데이터를 바탕으로 **합의 현황 요약**을 1페이지 이내로 작성하세요.

## 데이터 규모
- 6G 관련 TDoc: {total_tdocs}건, Agreement: {total_agr}건
- 유효 NEV Position: {len(valid_pos)}건 (LLM 추출)

## 합의 수렴도
{chr(10).join(conv_lines)}

## NEV 참여 현황 (TDoc 제출 건수)
{chr(10).join(f"- {lbl}: {cnt}건" for lbl, cnt in sorted(nev_participation.items(), key=lambda x: -x[1])[:8])}
{risk_inject}
---

### 작성 구성 (1페이지 이내):
1. **현재 합의 상태** (2~3문장): 전체적으로 합의가 어디까지 왔는지
2. **수렴도 해석** (2~3문장): 각 파라미터의 수렴도가 의미하는 바
3. **리스크 요약** (1~2문장): §3에서 근거로 확인된 조건과 추가 확인할 항목을 요약. 분석자의 가정은 가정으로 표시
4. **주요 참여사** (2~3문장): 어떤 회사가 가장 적극적인지
5. **데이터 신뢰도 주의** (1~2문장): LLM 추출의 한계

### 규칙:
- 간결하게. 장황한 설명 금지. 산문 중심
- 위 데이터에 명시된 수치/회사명만 사용
- 확률·일정·비용은 연결된 원문 근거가 있는 경우에만 인용. §3 초안의 추정을 확인된 사실로 바꾸지 마세요
- -습니다/-입니다 경어체
- Markdown #### 소제목 사용"""

    return _llm_call(prompt, max_tokens=2000)


def generate_risk_recommendation(kg_data: dict, positions: list[CompanyPosition],
                                  convergences: dict) -> str:
    pos_lines = []
    for pos in positions:
        if pos.preferred_value != "N/A":
            param_label = PARAMETERS[pos.parameter]["label"]
            tdocs = ", ".join(pos.evidence_tdocs[:2])
            pos_lines.append(
                f"- [{tdocs}] {pos.company}: {param_label} → {pos.preferred_value} "
                f"({pos.stance}). 근거: \"{(pos.evidence_quotes[0][:100] if pos.evidence_quotes else pos.llm_reasoning[:100])}...\""
            )

    conv_lines = []
    for pk, cs in convergences.items():
        conv_lines.append(
            f"- {cs['parameter']}: 수렴도 {cs['score']} ({cs['readiness']}), "
            f"Agreement {cs['agreement_count']}건, FFS {cs['ffs_count']}건"
        )

    prompt = f"""당신은 3GPP 표준화 전략 컨설턴트입니다.
아래는 6G 핵심 파라미터에 대한 **본문 기반 Position Analysis** 결과입니다.

## 합의 수렴도
{chr(10).join(conv_lines)}

## NEV Position (TDoc 본문 LLM 추출)
{chr(10).join(pos_lines) if pos_lines else "(명시적 Position 미발견)"}

## 분석 목적
- 선택한 회의의 근거를 바탕으로 BW/SCS 설계 결정에 필요한 조건과 후속 확인 항목을 정리
- 사업 일정과 설계 마감일은 사용자가 별도로 제공하는 조건으로 취급

---

위 데이터를 바탕으로 **리스크 평가 & 타임라인**을 한국어 산문으로 작성하세요.

### 구성:
1. **데이터 신뢰도 계층** (1단락):
   - [KG] Neo4j Agreement 텍스트 = 원문 식별자로 추적하는 구조화 근거
   - [LLM] 승인 에이전트가 작성한 Position = 인용 원문과 판단 근거를 함께 검토
   - 각 계층의 신뢰도가 의사결정에 미치는 영향

2. **합의 타임라인 검토** (1~2단락):
   - 입력에 기록된 회의와 합의의 선후 관계
   - 설계 일정 판단에 추가로 필요한 마감일·후속 회의 일정

3. **조건별 시나리오 분석** (핵심):
   - 현재 후보 유지, 일부 파라미터 변경, 방향 재검토를 조건부 시나리오로 구분
   - 각 시나리오를 검토할 근거와 확인할 설계 블록을 명시
   - 입력의 수렴도는 기록된 합의·FFS 비율 지표로 설명. 발생 확률로 변환하지 마세요
   - 재설계 기간·비용·확률은 연결된 원문 수치가 있을 때만 인용하고, 나머지는 추가 확인 항목으로 표시

4. **리스크 완화 전략** (1~2단락):
   - 설계 유연성 확보 방안 (예: 프로그래머블 SCS)
   - 어떤 파라미터가 변경에 더 취약한지

5. **모니터링 포인트** (간결하게):
   - 입력에서 확인되는 Agenda/TDoc·회사 입장을 기준으로 후속 확인 항목을 명시
   - 새 회의의 변경분을 대조한 뒤 수렴도를 다시 계산하도록 안내
   - 미래 회의명·날짜·수렴도 변화량은 입력에서 확인되는 경우에 사용

### 규칙:
- 위 데이터의 수치/TDoc 번호만 사용. 새로운 수치 생성 금지
- 산문 중심. 글머리 기호는 보조적으로만
- 시나리오의 조건·관측 사실·추가 확인 항목을 구분
- -습니다/-입니다 경어체
- Markdown #### 소제목 사용"""

    return _llm_call(prompt, max_tokens=5000)


def generate_baseline_section(ts_baseline_results: dict,
                              bw_scs_sections: list[dict],
                              positions: list[CompanyPosition]) -> str:
    """LLM: Phase-7 TS Spec 검색 결과 + Phase-3 KG 계층 정보로 5G NR Baseline 섹션 생성"""

    # Phase-3 KG 섹션 목록
    kg_lines = []
    for s in bw_scs_sections[:20]:
        tables = ", ".join(s.get("tables", [])[:2]) or "—"
        kg_lines.append(f"- [{s['specNumber']}] §{s['sectionNumber']} \"{s['sectionTitle']}\" "
                        f"(level {s.get('level', '?')}) Tables: {tables}")

    # Phase-7 VDB 검색 결과 (spec 원문 발췌)
    spec_excerpts = []
    for param_key, chunks in ts_baseline_results.items():
        label = PARAMETERS[param_key]["label"]
        for ch in chunks[:5]:
            preview = ch.get("text", "")[:500].replace("\n", " ")
            spec_excerpts.append(
                f"[{label}] {ch['specNumber']} §{ch['sectionNumber']} "
                f"\"{ch['sectionTitle']}\" (score {ch['score']}):\n  {preview}"
            )

    # 6G 후보값 요약
    candidate_lines = []
    for pk, cfg in PARAMETERS.items():
        candidate_lines.append(f"- {cfg['label']}: {', '.join(cfg['candidate_values'])}")

    prompt = f"""당신은 3GPP NR 물리계층 전문가입니다.
아래는 로컬 TS 검색으로 회수한 Channel Bandwidth와 Subcarrier Spacing 관련 절과 본문 발췌입니다.

## Phase-3 KG: BW/SCS 관련 TS Section 계층
{chr(10).join(kg_lines) if kg_lines else "(미발견)"}

## Phase-7 VDB: TS Spec 원문 발췌
{chr(10).join(spec_excerpts) if spec_excerpts else "(미발견)"}

## 6G 후보값
{chr(10).join(candidate_lines)}

---

위 데이터를 바탕으로 **5G NR Baseline** 섹션을 한국어로 작성하세요.

### 구성:
1. **Channel Bandwidth 현행 정의**: 어떤 TS의 어떤 섹션에서 정의되는지, FR1/FR2별 지원 범위
2. **Subcarrier Spacing 현행 정의**: 회수한 TS에 명시된 SCS 값과 적용 조건

### 규칙:
- 위 데이터에 명시된 수치와 섹션 번호만 사용. 새로운 수치 생성 금지
- TS 38.xxx §x.x.x 형식으로 출처 명시
- -습니다/-입니다 경어체
- Markdown #### 소제목 사용
- **비교표(테이블)는 생성하지 마세요** — 비교표는 별도로 프로그래밍적으로 추가됩니다
- 산문 설명만 작성"""

    return _llm_call(prompt, max_tokens=5000)


def generate_lock_in_recommendation(positions: list[CompanyPosition],
                                     convergences: dict,
                                     bw_scs_sections: list[dict],
                                     kg_data: dict) -> str:
    """LLM: §1 Lock-in 권고 — 대역별 BW/SCS 권고값 + 근거 + 신뢰등급.

    선택 회의의 후보와 판단 조건을 대역별로 정리한다.
    """
    # --- 대역별 Position 정리 ---
    band_map: dict[str, list[str]] = {}  # band_label -> lines
    for pos in positions:
        if pos.stance.lower().strip() not in {"propose", "support", "prefer"}:
            continue
        if pos.preferred_value == "N/A":
            continue
        param_label = PARAMETERS[pos.parameter]["label"]
        band = "unspecified"
        if pos.band_positions:
            band = pos.band_positions[0].band_context
        elif pos.llm_reasoning.startswith("[") and "]" in pos.llm_reasoning:
            band = pos.llm_reasoning[1:pos.llm_reasoning.index("]")]
        line = (f"  - {pos.company}: {param_label} = {pos.preferred_value} "
                f"({pos.stance}) [TDoc: {', '.join(pos.evidence_tdocs[:2])}]")
        if pos.evidence_quotes:
            line += f'\n    원문: "{pos.evidence_quotes[0][:150]}..."'
        band_map.setdefault(band, []).append(line)

    band_text = ""
    for band_label, lines in sorted(band_map.items()):
        band_text += f"\n### {band_label}\n" + "\n".join(lines) + "\n"
    if not band_text:
        band_text = "(명시적 Position 미발견)"

    # --- 대역별 최다 지지값 프로그래밍적 산출 (§1 종합 권고 데이터) ---
    # 같은 대역·값을 propose/support로 반복해도 회사당 한 번 집계한다.
    band_group_companies: dict[tuple[str, str, str], set] = {}  # (param, band_group, value) -> {companies}
    for pos in positions:
        if pos.stance.lower().strip() not in {"propose", "support", "prefer"}:
            continue
        if pos.preferred_value == "N/A":
            continue
        param_label = PARAMETERS[pos.parameter]["label"]
        raw_band = "unspecified"
        if pos.band_positions:
            raw_band = pos.band_positions[0].band_context
        elif pos.llm_reasoning.startswith("[") and "]" in pos.llm_reasoning:
            raw_band = pos.llm_reasoning[1:pos.llm_reasoning.index("]")]
        grp = _normalize_band(raw_band)
        if grp == "all bands":
            continue
        co_key = (param_label, grp, pos.preferred_value)
        band_group_companies.setdefault(co_key, set()).add(pos.company)

    # 종합 권고 데이터 생성
    rec_lines = []
    for band_grp in ["sub-6GHz", "around 7GHz", "around 15GHz", "FR2", "52GHz+"]:
        grp_recs = []
        for param_label in [PARAMETERS[pk]["label"] for pk in PARAMETERS]:
            votes = {value: companies for (parameter, band, value), companies
                     in band_group_companies.items() if parameter == param_label and band == band_grp}
            if not votes:
                continue
            top_count = max(len(companies) for companies in votes.values())
            for value, companies in sorted(votes.items()):
                if len(companies) == top_count:
                    grp_recs.append(
                        f"  - {param_label}: **{value}** ({len(companies)}개사, "
                        f"지지사: {', '.join(sorted(companies))}; 동률 후보 모두 표시)"
                    )
        if grp_recs:
            rec_lines.append(f"- **{band_grp}**:")
            rec_lines.extend(grp_recs)

    programmatic_rec = "\n".join(rec_lines) if rec_lines else "(대역별 집계 불가)"

    # --- 수렴도 정리 ---
    conv_lines = []
    for pk, cs in convergences.items():
        formula_detail = (f"(Agreement {cs['agreement_count']}×1.0 + "
                          f"WA {cs['wa_count']}×0.7 - FFS {cs['ffs_count']}×0.3) "
                          f"/ 총 {cs['total_resolution']}건")
        conv_lines.append(
            f"- **{cs['parameter']}**: 수렴도 = **{cs['score']}** ({cs['readiness']})\n"
            f"  산출: {formula_detail}"
        )

    # --- Agreement 통계 ---
    agr_count = len(kg_data.get("agreements", []))
    ffs_count = sum(1 for a in kg_data.get("agreements", []) if a.get("hasFFS"))

    prompt = f"""당신은 3GPP 표준 전략 컨설턴트입니다.
Pre-6G 칩 설계를 위해 feature lock-in 의사결정을 지원합니다.

## ★ 대역별 최다 지지값 (프로그래밍적 산출 — 반드시 종합 권고에 반영)
{programmatic_rec}

## 대역별 NEV Position 종합
{band_text}

## 합의 수렴도 (공식: (agr×1.0 + wa×0.7 - ffs×0.3) / total)
{chr(10).join(conv_lines) if conv_lines else "(수렴도 데이터 없음)"}

## Agreement/FFS 현황
- Agreement 건수: {agr_count}건
- FFS 건수: {ffs_count}건

## 비즈니스 컨텍스트
- 선택 회의에서 회수한 근거를 통해 lock-in 의사결정을 지원하는 동향 분석
- 설계 마감일·비용·후속 회의 일정은 사용자가 제공하는 추가 조건

---

**대역별 BW/SCS Lock-in 권고를 산문 형태로 작성하세요.**

### 필수 포함 항목:

1. **종합 권고 (첫 단락)**:
   - 위 "★ 대역별 최다 지지값"에 실제로 집계된 대역을 포함
   - 각 대역에서 근거를 확보한 파라미터만 요약하고, 추가 근거가 필요한 항목을 구분
   - 1~3문장으로 핵심 결론 선제시

2. **대역별 상세 권고**: 각 대역(sub-6GHz, around 7GHz, FR2 등)에 대해
   - 권고 BW + SCS + 근거 (TDoc 번호 인라인 인용)
   - 원문에 확인된 대안값과 그 판단을 다시 검토할 조건을 명시. 미래 회의명·일정은 제공된 근거에 한정
   - 신뢰 등급:
     * [HIGH] = Agreement 다수 + NEV 수렴
     * [MEDIUM] = NEV Position 수렴이나 Agreement 미달
     * [LOW] = 단일사 제안 또는 데이터 부족

3. **수렴도 해석**:
   - 수렴도 0.XX가 실무적으로 무엇을 의미하는지 (판정 경계는 보고서 범례와 같다: {CONVERGENCE_GREEN_MIN} 이상 = 초기 수렴 양호, {CONVERGENCE_YELLOW_MIN}~{CONVERGENCE_GREEN_MIN} = 논의 진행 중, {CONVERGENCE_YELLOW_MIN} 미만 = 방향 미정)
   - 분석 대상 회의 수와 원문 근거의 범위에 맞춰 판단 수준을 명시
   - 수렴도 공식 설명 포함

5. **Baseline 비교 참조** (마지막에 1문장):
   - "현행 5G NR BW/SCS 값과의 비교는 §4 '5G NR Baseline'을 참조하세요."

4. **주요 제안의 의미**: (해당되는 경우)
   - 입력에 확인되는 회사의 제안과 그 설계 영향을 연결
   - 원문에 명시된 내용과 분석자의 해석을 구분

### 규칙:
- 위 데이터에 명시된 수치/TDoc/회사명만 사용. 새로운 수치 생성 금지
- 산문 중심. 글머리 기호는 보조적으로만 사용
- -습니다/-입니다 경어체
- 데이터 출처 태그 인라인 표기: [KG] = Neo4j Agreement, [LLM] = LLM 추출
- Markdown #### 소제목 사용"""

    return _llm_call(prompt, max_tokens=6000)


def generate_company_deep_analysis(positions: list[CompanyPosition],
                                    kg_data: dict) -> str:
    """LLM: §2 핵심사 심층 분석 — 추적 대상 회사의 BW/SCS 입장을 산문으로 정리.

    테이블이 아닌 산문으로, 회사 간 수렴/발산 포인트를 분석한다.
    """
    # --- 회사별 Position 집계 ---
    company_map: dict[str, list[str]] = {}
    for pos in positions:
        if pos.stance.lower().strip() not in {"propose", "support", "prefer"}:
            continue
        if pos.preferred_value == "N/A":
            continue
        param_label = PARAMETERS[pos.parameter]["label"]
        band = "unspecified"
        if pos.band_positions:
            band = pos.band_positions[0].band_context
        elif pos.llm_reasoning.startswith("[") and "]" in pos.llm_reasoning:
            band = pos.llm_reasoning[1:pos.llm_reasoning.index("]")]
        line = (f"  - {param_label} [{band}]: {pos.preferred_value} ({pos.stance}) "
                f"[{', '.join(pos.evidence_tdocs[:2])}]")
        if pos.llm_reasoning:
            line += f'\n    LLM 근거: "{pos.llm_reasoning[:200]}"'
        company_map.setdefault(pos.company, []).append(line)

    company_text = ""
    for company in sorted(company_map.keys()):
        company_text += f"\n### {company}\n" + "\n".join(company_map[company]) + "\n"
    if not company_text:
        company_text = "(회사별 Position 미발견)"

    # --- 선택 회의의 6G TDoc 제출 활동량; 입장/찬성표와 별도 집계 ---
    company_mentions = kg_data.get("company_tdoc_counts", {})
    mention_lines = [f"- {c}: TDoc {n}건" for c, n in
                     sorted(company_mentions.items(), key=lambda x: -x[1])[:10]]

    prompt = f"""당신은 3GPP 표준 전략 분석가입니다.
아래는 추적 대상 회사의 BW/SCS 입장을 본문에서 추출한 결과입니다.

## 회사별 Position
{company_text}

## 선택 회의의 6G TDoc 제출 활동량 (KG 기반, 회사별 distinct 문서 수)
{chr(10).join(mention_lines) if mention_lines else "(데이터 없음)"}

---

**핵심사 심층 분석을 산문으로 작성하세요.**

### 필수 포함 항목:

1. **개요** (1단락): 전체적으로 어느 회사가 주도하고, 어떤 패턴이 보이는지

2. **회사별 분석** (각 1~2단락):
   - 핵심 주장 + 근거 TDoc 인라인 인용
   - 대역별 세부 입장 (테이블 아닌 산문으로)
   - 다른 회사와의 수렴 포인트 (예: "A사와 B사 모두 around 7GHz에서 400MHz를 제안")
   - 발산 포인트 (예: "SCS에서는 A사 30kHz vs B사 120kHz로 대립")

3. **전략적 시사점** (1단락):
   - "이 회사가 입장을 바꾸면 전체 수렴에 어떤 영향?"
   - 칩 설계사 입장에서 어떤 회사의 움직임을 주시해야 하는지

### 규칙:
- 위 데이터에 명시된 수치/TDoc/회사명만 사용. 새로운 수치 생성 금지
- 산문 중심. 글머리 기호는 보조적으로만 사용
- -습니다/-입니다 경어체
- 데이터 출처 태그: [KG] = Neo4j, [LLM] = LLM 추출
- Markdown #### 소제목 사용"""

    return _llm_call(prompt, max_tokens=5000)


# ═══════════════════════════════════════════════════════════════
#  Phase E: 보고서 조합
# ═══════════════════════════════════════════════════════════════

def _build_section0(meeting_info: dict) -> list[str]:
    """§0 분석 배경: 시나리오 + 용어 정의 + 회의 커버리지 표 (템플릿 기반, LLM 없음)"""
    L = []
    L.append("---")
    L.append("## 0. 분석 배경")
    L.append("")

    # 0.1 시나리오
    L.append("### 0.1 시나리오")
    L.append("")
    L.append("본 보고서는 선택한 회의의 BW/SCS 논의와 원문 근거를 정리하여 "
             "Pre-6G 칩 설계의 lock-in 의사결정을 지원합니다. "
             "설계 마감일과 비용은 사용자의 사업 조건에 맞춰 별도로 검토합니다.")
    L.append("")
    L.append("**분석 대상 파라미터:**")
    L.append("")
    L.append("- **Channel Bandwidth (BW)**: 모뎀 설계의 기본 대역폭")
    L.append("- **Subcarrier Spacing (SCS)**: OFDM Numerology 결정")
    L.append("")

    # 0.2 핵심 용어
    L.append("### 0.2 핵심 용어")
    L.append("")
    L.append("| 용어 | 정의 |")
    L.append("|------|------|")
    L.append("| **Position** | 특정 회사가 특정 파라미터에 대해 TDoc을 통해 제안한 입장. "
             "예: \"A사가 Around 7GHz 대역에서 BW=400MHz를 propose\" |")
    L.append("| **수렴도** | 선택 회의에서 회수한 Agreement·Conclusion·WA·FFS 건수에 "
             "정해진 가중치를 적용한 0~1의 검토 지표 (부록 A.2 참조) |")
    L.append("| **NEV** | Network Equipment Vendor — 통신장비 제조사 "
             "(Ericsson, Nokia, Huawei, Samsung, ZTE 등) |")
    L.append("| **Lock-in** | 칩 설계에 반영할 최종 파라미터 값을 확정하는 행위 |")
    L.append("| **FFS** | For Further Study — 추가 검토가 필요하여 아직 결론 미도출 |")
    L.append("| **WA** | Working Assumption — 회의에서 기록한 작업 가정 |")
    L.append("| **Numerology** | OFDM 파라미터 세트(μ). SCS와 심볼·슬롯 구성을 규정하는 파라미터 세트 |")
    L.append("| **OFDM** | Orthogonal Frequency Division Multiplexing — 5G/6G 핵심 다중화 방식 |")
    L.append("| **FFT** | Fast Fourier Transform — SCS·BW가 결정하는 FFT 크기는 모뎀 HW 설계의 핵심 |")
    L.append("| **FR1 / FR2** | 5G NR의 주파수 범위 구분. 적용 범위는 회수한 TS의 release·대역 조건과 함께 확인 |")
    L.append("| **NTN** | Non-Terrestrial Network — 위성/HAPS 등을 활용하는 통신. 적용 대역은 해당 규격과 함께 확인 |")
    L.append("")

    # 0.3 분석 범위
    n_scanned = meeting_info.get("n_scanned", 0)
    included = meeting_info.get("included", [])
    excluded = meeting_info.get("excluded", [])

    L.append("### 0.3 분석 범위")
    L.append("")
    L.append(f"최근 **{n_scanned}개** 회의를 탐색하여 6G 관련 TDoc(Agenda 11.x)이 "
             f"존재하는 회의만 분석에 포함했습니다.")
    L.append("")
    L.append("| 회의 | 6G TDoc 수 | 포함 여부 | 사유 |")
    L.append("|------|-----------|----------|------|")
    for m in included:
        L.append(f"| {m['meeting']} | {m['tdoc_count']} | **포함** | "
                 f"{m['reason']} |")
    for m in excluded:
        L.append(f"| {m['meeting']} | {m['tdoc_count']} | 제외 | "
                 f"{m['reason']} |")
    L.append("")
    L.append(f"> {meeting_info.get('scan_summary', '')}")
    L.append("")

    # 시간 가중치 설명
    if len(included) > 1:
        L.append("**시간 가중치**: 최신 회의 = 1.0이며, 회의 번호 차이 1당 0.15 감소합니다 "
                 "(최솟값 0.3, b-세션은 번호에 0.5를 더함). "
                 "이는 Position의 Weight 표시와 정렬에 반영됩니다.")
        L.append("")
        weights = [f"{m['meeting']}: {_temporal_weight(m['meeting'], max(_meeting_sort_key(x['meeting']) for x in included)):.2f}"
                   for m in included]
        L.append("> **회의별 가중치**: " + ", ".join(weights))
        L.append("")

    L.append("> **분석 범위**: 선택 회의의 RAN1 Agenda 11.x TDoc과 관련 합의, "
             "현재 로컬 저장소에서 회수한 TS·TR·CR을 사용합니다. "
             "실제 회의 범위와 출처는 위 표와 부록의 문서 식별자로 확인합니다.")
    L.append("")

    # 0.4 신뢰성 검증
    L.append("### 0.4 신뢰성 검증")
    L.append("")
    L.append("본 보고서의 데이터 신뢰성은 3단계 교차 검증 프로세스를 거칩니다.")
    L.append("")
    L.append("1. **LLM Position 추출**: TDoc 본문, TR 38.760-1, Agreement 원문에서 "
             "회사별 Position(선호 값 + 근거)을 LLM으로 추출합니다. "
             "각 Position에는 원문 출처(TDoc 번호)가 함께 기록됩니다.")
    L.append("2. **수치·단위 출현 대조**: 선호 수치와 같은 단위의 값이 원문에 있는지 "
             "프로그래밍적으로 대조합니다. `[VERIFIED]`(V)는 이 출현 대조 결과이며, "
             "회사·대역·stance 및 quantity 역할은 인용 원문과 함께 별도 검토합니다. "
             "출현 미확인은 `[UNVERIFIED]`(U)로 표시합니다.")
    L.append("3. **Confidence 프로그래밍 재산출**: LLM이 할당한 초기 확신도(few-shot 편향 가능)를 "
             "다음 규칙으로 재산출합니다:")
    L.append("   - **high**: 같은 수치·단위를 확인한 근거 TDoc이 2개 이상 회의를 연결하는 경우")
    L.append("   - **medium**: 수치·단위 출현을 확인하고 위 high 또는 아래 low 조건에 해당하지 않는 경우")
    L.append("   - **low**: 교차 검증 미통과(UNVERIFIED) 또는 TR 전용 출처인 경우")
    L.append("")

    return L


def _build_baseline_comparison(ts_results: dict, positions: list[CompanyPosition]) -> list[str]:
    """회수한 TS 절과 추출된 후보만 나란히 표시한다."""
    def cell(value: str) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ").strip()

    lines = ["### 5G NR 근거와 추출 후보 비교", "",
             "| 파라미터 | 회수한 TS 근거 | 추출 후보 (입장) |",
             "| --- | --- | --- |"]
    for key, config in PARAMETERS.items():
        sources = [f"TS {row.get('specNumber', '')} §{row.get('sectionNumber', '')}: "
                   f"{cell(row['text'][:160])}" for row in ts_results.get(key, [])[:3]
                   if str(row.get("text") or "").strip()]
        candidates = sorted({f"{cell(p.preferred_value)} ({cell(p.stance)})"
                             for p in positions if p.parameter == key
                             and p.preferred_value != "N/A"})
        lines.append(f"| {config['label']} | {'<br>'.join(sources) or '회수 근거 없음'} | "
                     f"{'<br>'.join(candidates) or '추출 후보 없음'} |")
    lines.extend(["", "> TS 본문의 적용 조건과 후보의 회사·대역·입장은 부록 G·B의 원문과 함께 확인합니다.", ""])
    return lines


def build_report(kg_data: dict, positions: list[CompanyPosition],
                 convergences: dict, evidences: list[Evidence],
                 tdoc_results: dict, tr_results: dict,
                 cr_results: dict,
                 ts_baseline_results: dict,
                 llm_sections: dict,
                 meeting_info: dict = None, *,
                 vdb_observations: dict | None = None) -> str:
    """v6.3 보고서 조합.

    구조: §0 배경 → §1~3 산문 → §4 Baseline(참고) → §5 합의요약 → 부록 A~H 데이터
    """
    if meeting_info is None:
        meeting_info = {"included": [], "excluded": [], "n_scanned": 0,
                        "scan_summary": ""}

    included_meetings = [m["meeting"] for m in meeting_info.get("included", [])]
    n_included = len(included_meetings)
    meeting_range = ""
    if included_meetings:
        meeting_range = f"{included_meetings[-1]}~{included_meetings[0]}"

    L = []

    # ━━━ 표지 ━━━
    L.append("# Feature Decision Report v6.3")
    L.append("## 6G Channel BW & SCS Lock-in 권고")
    L.append("")
    L.append(f"> **생성일시**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append("> **데이터 소스**: Neo4j KG (TDoc 메타·Resolution·TS 구조·CR·TR) + 로컬 TDoc 청크")
    source_rows = {"ran1_tdoc_chunks": tdoc_results, "ran1_tr_sections": tr_results,
                   "ran1_cr_chunks": cr_results, "ran1_ts_sections": ts_baseline_results}
    used = [name for name, rows in source_rows.items() if any(rows.values())]
    L.append("> **VectorDB 근거 입력**: " + (", ".join(used) if used else "없음; 검색 상태는 아래 기록 참조"))
    L.append("> **분석 방법**: KG·로컬 TDoc 및 회수된 VectorDB 근거 + LLM Position 추출")
    L.append("")
    L.append("### VectorDB 검색 상태")
    L.append("")
    L.append("| 컬렉션 | 실행 상태 | 보고서 입력 청크 |")
    L.append("| --- | --- | --- |")
    for collection, rows in source_rows.items():
        kept = sum(len(items) for items in rows.values())
        L.append(f"| `{collection}` | {_vdb_observation_note(vdb_observations, collection)} | {kept}건 |")
    L.append("> 정상 조회는 빈 응답도 포함합니다. 실패·미실행은 자료 부재를 뜻하지 않습니다. "
             "검색 단계가 중단되면 KG와 로컬 TDoc으로 계속하며 VectorDB 근거 입력은 비웁니다.")
    L.append(f"> **분석 회의**: {meeting_range} ({n_included}개 회의, "
             f"최근 {meeting_info.get('n_scanned', 0)}개 중 6G TDoc 보유)")
    L.append("> **버전**: v6.3 (항목별 수치 대조 + Confidence 재산출 + 원문 역참조)")
    L.append("")
    L.append("> ### 데이터 신뢰도 계층")
    L.append(">")
    L.append("> | 태그 | 출처 | 확인 방법 | 설명 |")
    L.append("> |------|------|--------|------|")
    L.append("> | `[KG]` | Neo4j Agreement/Conclusion | 원문 식별자 대조 | 구조화된 합의 텍스트 |")
    L.append("> | `[VDB]` | Qdrant 시맨틱 검색 | 회수 본문 확인 | 원문 기반 검색 |")
    L.append("> | `[LLM]` | 승인 에이전트의 해석 | 인용·판단 근거 검토 | 작업별로 검토하는 서술 |")
    L.append(">")
    L.append("> Position은 실제 원문 인용과 판단 근거를 연결하여 검토합니다. "
             "추출된 Position은 선택 회의에 기록된 입장으로 해석하며, "
             "합의 여부는 해당 Agreement 원문과 함께 확인합니다.")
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
    L.append("4. [5G NR Baseline](#4-5g-nr-baseline)")
    L.append("5. [합의 현황 요약](#5-합의-현황-요약)")
    L.append("")
    L.append("**부록 (데이터)**")
    L.append("- [부록 A: Decision Matrix](#부록-a-decision-matrix)")
    L.append("- [부록 B: 전체 Position 목록](#부록-b-전체-position-목록)")
    L.append("- [부록 C: Evidence Chain](#부록-c-evidence-chain)")
    L.append("- [부록 D: TDoc 본문 발췌](#부록-d-tdoc-본문-발췌)")
    L.append("- [부록 E: Agreement/Conclusion 원문](#부록-e-agreementconclusion-원문)")
    L.append("- [부록 F: TR 38.760-1 검색 결과](#부록-f-tr-38760-1-검색-결과)")
    L.append("- [부록 G: 5G NR Spec 원문 발췌](#부록-g-5g-nr-spec-원문-발췌)")
    L.append("- [부록 H: CR 변경 본문 발췌](#부록-h-cr-변경-본문-발췌)")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # §0 분석 배경 (시나리오 + 용어 + 커버리지 표)
    # ═══════════════════════════════════════════════════════════
    L.extend(_build_section0(meeting_info))

    # ═══════════════════════════════════════════════════════════
    # §1 Lock-in 권고 — 보고서의 핵심 (산문)
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 1. Lock-in 권고")
    L.append("")
    if llm_sections.get("lock_in"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["lock_in"])))
    else:
        L.append("*(이 섹션에 전달된 LLM 분석 결과가 없습니다.)*")
    L.append("")
    # §1 → 부록 역참조
    L.append("> **데이터 근거**: 대역별 지지 현황(부록 A.1), "
             "전체 Position 목록(부록 B), TDoc 본문 발췌(부록 D) 참조")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # §2 핵심사 심층 분석 (산문)
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 2. 핵심사 심층 분석")
    L.append("")
    if llm_sections.get("company_analysis"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["company_analysis"])))
    else:
        L.append("*(이 섹션에 전달된 LLM 분석 결과가 없습니다.)*")
    L.append("")
    # §2 → 부록 역참조
    L.append("> **데이터 근거**: 회사별 Position 전체(부록 B), "
             "NEV 참여 현황(부록 A.4), Agreement 원문(부록 E) 참조")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # §3 리스크 평가 & 타임라인 (산문)
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 3. 리스크 평가 & 타임라인")
    L.append("")
    if llm_sections.get("risk"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["risk"])))
    else:
        L.append("*(이 섹션에 전달된 LLM 분석 결과가 없습니다.)*")
    L.append("")
    # §3 → 부록 역참조
    L.append("> **데이터 근거**: 수렴도 민감도(부록 A.2), "
             "Agreement Timeline(부록 A.3), Evidence Chain(부록 C) 참조")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # §4 5G NR Baseline (참고)
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 4. 5G NR Baseline")
    L.append("")
    L.append("> 현행 5G NR 규격의 BW/SCS 정의입니다. 6G 후보값과의 비교 기준선을 제공합니다.")
    L.append("")

    if llm_sections.get("baseline"):
        # LLM이 비교표를 생성하더라도 제거 (프로그래밍적 비교표가 아래에 있음)
        baseline_text = _strip_llm_tables(_fix_llm_heading_level(llm_sections["baseline"]))
        L.append(baseline_text)
        L.append("")

    # 실제 검색 근거와 추출 후보를 나란히 제시한다.
    L.extend(_build_baseline_comparison(ts_baseline_results, positions))

    # ═══════════════════════════════════════════════════════════
    # §5 합의 현황 요약 (1p)
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 5. 합의 현황 요약")
    L.append("")
    if llm_sections.get("consensus"):
        L.append(_enrich_tdoc_refs(_fix_llm_heading_level(llm_sections["consensus"])))
    else:
        L.append("*(이 섹션에 전달된 LLM 분석 결과가 없습니다.)*")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 A: Decision Matrix (기존 §1 → 부록)
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 A: Decision Matrix")
    L.append("")

    # A.1 파라미터별 지지 현황
    L.append("### A.1 파라미터별 지지 현황")
    L.append("")
    L.append("| 파라미터 | 값 | Band | 제안·지지 회사 (입장) | 회사 수 |")
    L.append("|----------|-----|------|----------|------|")

    for param_key in PARAMETERS:
        label = PARAMETERS[param_key]["label"]
        valid_pos = [p for p in positions
                     if p.parameter == param_key and p.preferred_value != "N/A"
                     and p.company in ALL_TRACKED
                     and p.stance.lower().strip() in {"propose", "support", "prefer"}]
        if valid_pos:
            value_band_info = defaultdict(dict)
            for pos in valid_pos:
                band_ctx = "all bands"
                if pos.band_positions:
                    band_ctx = _normalize_band(pos.band_positions[0].band_context)
                elif pos.llm_reasoning.startswith("[") and "]" in pos.llm_reasoning:
                    bracket_end = pos.llm_reasoning.index("]")
                    band_ctx = _normalize_band(pos.llm_reasoning[1:bracket_end])
                value_band_info[(pos.preferred_value, band_ctx)].setdefault(pos.company, set()).add(pos.stance)
            for (v, band), companies in sorted(value_band_info.items(),
                                                 key=lambda x: -len(x[1])):
                supporters = [f"{company} ({'/'.join(sorted(stances))})"
                              for company, stances in sorted(companies.items())]
                L.append(f"| {label} | {v} | {band} | {', '.join(supporters)} | "
                         f"{len(companies)}개사 |")
        else:
            L.append(f"| {label} | — | — | *(미발견)* | — |")
    L.append("")
    # A10: BW/SCS Position 수 불균형 설명
    bw_cnt = sum(1 for p in positions
                 if p.parameter == "channel_bandwidth" and p.preferred_value != "N/A")
    scs_cnt = sum(1 for p in positions
                  if p.parameter == "subcarrier_spacing" and p.preferred_value != "N/A")
    if bw_cnt != scs_cnt:
        L.append(f"> **추출 현황**: BW Position {bw_cnt}건, SCS Position {scs_cnt}건입니다. "
                 "개별 입장과 출처는 부록 B에서 확인합니다.")
        L.append("")
    L.append("> 같은 회사의 반복 제안·지지는 값·대역별로 한 번 집계합니다. "
             "FFS·분석·합의 항목은 부록 B의 전체 목록에서 확인합니다. "
             "수치 출현 대조와 회사·입장의 해석은 부록 B의 검증 범례에 따라 검토합니다.")
    L.append("")

    # A.2 합의 수렴도
    L.append("### A.2 합의 수렴도")
    L.append("")
    L.append("**수렴도 공식**:")
    L.append("")
    L.append("> 수렴도 = (Agreement × 1.0 + WA × 0.7 − FFS × 0.3) / (Agreement + Conclusion + WA)")
    L.append("")
    L.append("- **분모**: Agreement + Conclusion + WA 건수. FFS는 이 중 hasFFS인 Agreement 건수로, 별도 항으로 더하지 않습니다.")
    L.append("- **분자**: Agreement(가중치 1.0) + WA(0.7) − FFS(0.3) — FFS는 감산 요인으로만 작용")
    L.append(f"- {CONVERGENCE_GREEN_MIN:.2f} 이상: 🟢 Green / "
             f"{CONVERGENCE_YELLOW_MIN:.2f} 이상 {CONVERGENCE_GREEN_MIN:.2f} 미만: 🟡 Yellow / "
             f"{CONVERGENCE_YELLOW_MIN:.2f} 미만: 🔴 Red. 선택한 규칙에 따른 검토 구분입니다.")
    L.append("")
    L.append("**시간 가중치**:")
    L.append("")
    L.append("> 시간가중치 = max(0.3, 1.0 − gap × 0.15)")
    L.append(">")
    L.append("> - gap: 회의 번호에 b-세션 0.5를 더한 값과 최신 회의 값의 차이")
    L.append("> - 같은 Position의 근거가 여럿이면 가장 최신 회의의 값을 표시합니다.")
    L.append(">")
    L.append("> 시간 가중치는 Position의 Weight 표시와 정렬에 반영됩니다.")
    L.append("")
    L.append("| 파라미터 | Agreement | WA | FFS | Conclusion | 수렴도 | Readiness |")
    L.append("|----------|-----------|-----|-----|-----------|--------|-----------|")
    for param_key in PARAMETERS:
        cs = convergences[param_key]
        L.append(f"| {cs['parameter']} | {cs['agreement_count']} | "
                 f"{cs['wa_count']} | {cs['ffs_count']} | "
                 f"{cs['conclusion_count']} | {cs['score']} | {cs['readiness']} |")
    L.append("")

    # A8: 수렴도 민감도 분석
    L.append("**수렴도 민감도** (FFS 변동 시):")
    L.append("")
    L.append("| 시나리오 | BW FFS | BW 수렴도 | SCS FFS | SCS 수렴도 |")
    L.append("|----------|--------|-----------|---------|-----------|")
    for delta in range(-1, 4):
        label = "현재" if delta == 0 else f"FFS{'+' if delta > 0 else ''}{delta}"
        row_parts = [f"| {label}"]
        for pk in ("channel_bandwidth", "subcarrier_spacing"):
            cs = convergences[pk]
            new_ffs = max(0, cs["ffs_count"] + delta)
            total = cs["agreement_count"] + cs["conclusion_count"] + cs["wa_count"]
            if total > 0:
                s = (cs["agreement_count"] * 1.0 + cs["wa_count"] * 0.7
                     - new_ffs * 0.3) / total
                s = max(0.0, min(1.0, s))
            else:
                s = 0.0
            row_parts.append(f" {new_ffs} | {s:.2f}")
        L.append(" | ".join(row_parts) + " |")
    L.append("")
    sens_notes = []
    for pk in ("channel_bandwidth", "subcarrier_spacing"):
        cs = convergences[pk]
        total = cs["agreement_count"] + cs["conclusion_count"] + cs["wa_count"]
        if total == 0:
            sens_notes.append(f"{cs['parameter']}: Resolution 0건이라 산출 불가")
            continue
        base = (cs["agreement_count"] * 1.0 + cs["wa_count"] * 0.7
                - cs["ffs_count"] * 0.3) / total
        keep = None
        for delta in range(0, 4):
            s = max(0.0, min(1.0, base - delta * 0.3 / total))
            if s < CONVERGENCE_GREEN_MIN:
                break
            keep = delta
        if keep is None:
            state = f"현재 🟢 Green(≥{CONVERGENCE_GREEN_MIN}) 아님"
        else:
            state = f"FFS+{keep}건까지 🟢 Green(≥{CONVERGENCE_GREEN_MIN}) 유지"
        sens_notes.append(f"{cs['parameter']}: FFS 1건당 {0.3 / total:.3f} 하락, {state}")
    L.append("> " + " / ".join(sens_notes) + ".")
    L.append("")

    # A7: 시간 가중치 기본값 설명
    L.append("> **시간 가중치 기본값**: TDoc-회의 매핑이 존재하지 않는 Position "
             "(예: TR 출처)의 경우, 기본값 0.50이 적용됩니다.")
    L.append("")

    # A.3 Agreement Timeline + NEV Engagement
    L.append("### A.3 Agreement Timeline")
    L.append("")
    meeting_timeline = defaultdict(lambda: {"agr": 0, "con": 0, "wa": 0, "ffs": 0})
    for a in kg_data.get("agreements", []):
        mn = a.get("meetingNumber", "")
        meeting_timeline[mn]["agr"] += 1
        if a.get("hasFFS"):
            meeting_timeline[mn]["ffs"] += 1
    for c in kg_data.get("conclusions", []):
        meeting_timeline[c.get("meetingNumber", "")]["con"] += 1
    for w in kg_data.get("working_assumptions", []):
        meeting_timeline[w.get("meetingNumber", "")]["wa"] += 1

    if meeting_timeline:
        L.append("| 회의 | Agreement | FFS | Conclusion | WA | 합계 |")
        L.append("|------|-----------|-----|-----------|-----|------|")
        for mn in sorted(meeting_timeline.keys()):
            d = meeting_timeline[mn]
            total = d["agr"] + d["con"] + d["wa"]
            L.append(f"| {mn} | {d['agr']} | {d['ffs']} | {d['con']} | "
                     f"{d['wa']} | {total} |")
    L.append("")

    L.append("### A.4 NEV Engagement Overview")
    L.append("")

    nev_tdoc_count = defaultdict(int)
    nev_meetings = defaultdict(set)
    nev_sample_tdocs = defaultdict(list)

    for t in kg_data.get("all_6g_tdocs", []):
        for company_name in t.get("companies", []):
            label = _company_to_label(company_name)
            if label:
                nev_tdoc_count[label] += 1
                nev_meetings[label].add(t.get("meetingNumber", ""))
                if len(nev_sample_tdocs[label]) < 3:
                    nev_sample_tdocs[label].append(t["tdocNumber"])

    if nev_tdoc_count:
        L.append("| 회사 | 6G TDoc 수 | 참여 회의 | 샘플 TDoc |")
        L.append("|------|-----------|----------|-----------|")
        for label in sorted(nev_tdoc_count.keys(), key=lambda x: -nev_tdoc_count[x]):
            meetings = ", ".join(sorted(nev_meetings[label]))
            samples = ", ".join(nev_sample_tdocs[label][:2])
            L.append(f"| {label} | {nev_tdoc_count[label]} | {meetings} | {samples} |")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 B: 전체 Position 목록 (시간 가중치 포함)
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 B: 전체 Position 목록")
    L.append("")
    L.append("> TDoc 본문 + TR 38.760-1에서 LLM으로 추출한 회사별 Position 전체 목록입니다. `[LLM]`")
    L.append("> 시간 가중치(Weight): 최신 회의 = 1.00, 이전 회의 = 감소")
    L.append(">")
    L.append("> **검증 범례**: V = 수치·단위 출현 확인, U = 출현 미확인, - = 검증 미대상(N/A); 회사·대역·stance·quantity 역할은 원문과 별도 검토")
    L.append(">")
    L.append("> **확신도 산출**: 같은 수치·단위를 확인한 TDoc이 2+ 회의를 연결 → high, "
             "출현 확인 후 high·low 조건에 해당하지 않으면 medium, UNVERIFIED 또는 TR 전용 → low")
    L.append("")
    # S9: Position 총수 요약
    total_valid = sum(1 for p in positions if p.preferred_value != "N/A")
    bw_valid = sum(1 for p in positions if p.parameter == "channel_bandwidth" and p.preferred_value != "N/A")
    scs_valid = sum(1 for p in positions if p.parameter == "subcarrier_spacing" and p.preferred_value != "N/A")
    L.append(f"> **총 Position**: {total_valid}건 (BW {bw_valid}건 + SCS {scs_valid}건)")
    L.append("")

    # 최신 회의 키 계산 (시간 가중치용)
    all_meeting_keys = []
    for m in meeting_info.get("included", []):
        all_meeting_keys.append(_meeting_sort_key(m["meeting"]))
    latest_key = max(all_meeting_keys) if all_meeting_keys else 0.0

    for param_key in PARAMETERS:
        param_label = PARAMETERS[param_key]["label"]
        valid_positions = [p for p in positions
                           if p.parameter == param_key and p.preferred_value != "N/A"]

        L.append(f"### B.{1 if param_key == 'channel_bandwidth' else 2} "
                 f"{param_label}")
        L.append("")

        if valid_positions:
            L.append("| 회사 | Band | 선호 값 | 입장 | 확신도 | 검증 | Weight | 근거 TDoc | 근거 요약 |")
            L.append("|------|------|---------|------|--------|------|--------|----------|----------|")
            # 시간 가중치 기준 정렬 (최신 우선), 동일 가중치면 회사명순
            def _pos_weight(pos):
                return max((_temporal_weight(TDOC_MEETING_MAP[td], latest_key)
                            for td in pos.evidence_tdocs if TDOC_MEETING_MAP.get(td)), default=0.5)

            for pos in sorted(valid_positions,
                              key=lambda p: (-_pos_weight(p), p.company, p.preferred_value)):
                w = _pos_weight(pos)
                tdocs_str = ", ".join(_format_tdoc(t) for t in pos.evidence_tdocs[:2])
                band_ctx = "all bands"
                if pos.band_positions:
                    band_ctx = _normalize_band(pos.band_positions[0].band_context)
                elif pos.llm_reasoning.startswith("[") and "]" in pos.llm_reasoning:
                    bracket_end = pos.llm_reasoning.index("]")
                    band_ctx = _normalize_band(pos.llm_reasoning[1:bracket_end])
                # 검증 상태 + 근거 요약 (band 태그 + 검증 마커 제거)
                reasoning = pos.llm_reasoning
                # band 태그 ([around 7GHz] 등)가 앞에 붙어 startswith 실패 → in 연산 사용
                if "[VERIFIED]" in reasoning:
                    verified_tag = "V"
                    reasoning = reasoning.replace("[VERIFIED] ", "").replace("[VERIFIED]", "")
                elif "[UNVERIFIED]" in reasoning:
                    verified_tag = "U"
                    reasoning = reasoning.replace("[UNVERIFIED] ", "").replace("[UNVERIFIED]", "")
                else:
                    verified_tag = "-"
                # band 태그도 제거 (예: [around 7GHz])
                reasoning = re.sub(r'\[[^\]]*(?:GHz|ghz|FR\d|sub-6|band)[^\]]*\]\s*', '', reasoning, flags=re.IGNORECASE)
                reason_short = reasoning.strip()[:80].replace("|", "\\|").replace("\n", " ")
                L.append(f"| {pos.company} | {band_ctx} | {pos.preferred_value} | "
                         f"{pos.stance} | {pos.confidence} | {verified_tag} | {w:.2f} | "
                         f"{tdocs_str} | {reason_short}... |")
            L.append("")
        else:
            L.append("*(본문에서 명시적 Position 미발견)*")
            L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 C: Evidence Chain
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 C: Evidence Chain")
    L.append("")
    L.append("> Agreement 원문에서 프로그래밍적으로 추출한 근거입니다. `[KG]`")
    L.append("")

    if evidences:
        # B4: BW/SCS별 소제목 분리
        for param_key in PARAMETERS:
            param_label = PARAMETERS[param_key]["label"]
            param_evs = [ev for ev in evidences if ev.parameter == param_key]
            L.append(f"### {param_label} Evidence ({len(param_evs)}건)")
            L.append("")
            if param_evs:
                L.append("| # | 값 | 회사 | 소스 | 맥락 |")
                L.append("|---|-----|------|------|------|")
                for i, ev in enumerate(param_evs, 1):
                    ctx = ev.context_quote[:80].replace("|", "\\|").replace("\n", " ")
                    L.append(f"| {i} | {ev.value} | {ev.company} | "
                             f"{ev.source_id} | {ctx}... |")
            else:
                L.append(f"> {param_label} 관련 Agreement 원문에서 직접 수치 Evidence가 "
                         f"추출되지 않았습니다. §1 권고의 {param_label} 근거는 "
                         f"LLM 추출 Position(부록 B) 및 TDoc 본문(부록 D)에 의존합니다.")
            L.append("")
    else:
        L.append("*(Agreement 원문에서 BW/SCS 수치 미발견)*")
    L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 D: TDoc 본문 발췌
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 D: TDoc 본문 발췌")
    L.append("")
    L.append("> 보고서 입력에 포함된 TDoc 검색 청크입니다. `[VDB]`")
    L.append("> **검색 상태**: " + _vdb_observation_note(vdb_observations, "ran1_tdoc_chunks"))
    L.append("")

    for param_key in PARAMETERS:
        param_label = PARAMETERS[param_key]["label"]
        chunks = tdoc_results.get(param_key, [])
        if chunks:
            L.append(f"### {param_label} 관련 TDoc")
            L.append("")
            for ch in chunks[:10]:
                source = ch.get("source", [])
                src_str = ", ".join(source) if isinstance(source, list) else str(source)
                L.append(f"**[{_format_tdoc(ch['tdocNumber'])}]** (score: {ch['score']}, "
                         f"source: {src_str})")
                L.append(f"- Section: {ch.get('sectionTitle', 'N/A')}")
                preview = ch["content"][:300].replace("\n", " ")
                L.append(f"> {preview}...")
                L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 E: Agreement/Conclusion 원문
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 E: Agreement/Conclusion 원문")
    L.append("")
    L.append("> BW/SCS 관련 Agreement/Conclusion 원문입니다. `[KG]`")
    L.append("")

    _bw_scs_keywords = re.compile(
        r'bandwidth|BW|MHz|channel\s*bandwidth|SCS|subcarrier|spacing|kHz|numerology',
        re.IGNORECASE
    )
    # B5: BW/SCS 관련성 분류 함수
    _bw_kw = re.compile(r'bandwidth|BW(?!\s*SCS)|channel\s*bandwidth|MHz', re.IGNORECASE)
    _scs_kw = re.compile(r'SCS|subcarrier|spacing|kHz|numerology', re.IGNORECASE)

    def _relevance_tag(content: str) -> str:
        has_bw = bool(_bw_kw.search(content))
        has_scs = bool(_scs_kw.search(content))
        if has_bw and has_scs:
            return "`[BW+SCS]`"
        elif has_bw:
            return "`[BW관련]`"
        elif has_scs:
            return "`[SCS관련]`"
        return "`[간접]`"

    if kg_data.get("agreements"):
        filtered_agr = [a for a in kg_data["agreements"]
                        if _bw_scs_keywords.search(a.get("content", ""))]
        if filtered_agr:
            L.append(f"### Agreement (BW/SCS 관련 {len(filtered_agr)}건, 고유 기준)")
            L.append("")
            L.append("> **참고**: 하나의 Agreement가 BW·SCS 양쪽 키워드를 포함할 경우 `[BW+SCS]` 태그가 붙으며, "
                     "§A.2 파라미터별 집계에서는 BW와 SCS 양쪽에 중복 집계됩니다. "
                     "따라서 §A.2의 BW건수+SCS건수 합계가 이 부록의 고유 건수보다 클 수 있습니다.")
            L.append("")
            for a in filtered_agr:
                ffs = " `[FFS]`" if a.get("hasFFS") else ""
                tbd = " `[TBD]`" if a.get("hasTBD") else ""
                tag = _relevance_tag(a.get("content", ""))
                L.append(f"**[{a['id']}]** ({a.get('meetingNumber', '')} / "
                         f"AI {a.get('agendaNumber', 'N/A')}){ffs}{tbd} {tag}")
                L.append(f"> {a['content'][:400]}")
                if a.get("referencedTdocs"):
                    refs = [t for t in a["referencedTdocs"] if t]
                    if refs:
                        L.append(f"> 📎 {', '.join(refs[:5])}")
                L.append("")
        else:
            L.append("*(BW/SCS 관련 Agreement 미발견)*")
            L.append("")

    if kg_data.get("conclusions"):
        filtered_con = [c for c in kg_data["conclusions"]
                        if _bw_scs_keywords.search(c.get("content", ""))]
        if filtered_con:
            L.append(f"### Conclusion (BW/SCS 관련 {len(filtered_con)}건)")
            L.append("")
            for c in filtered_con:
                tag = _relevance_tag(c.get("content", ""))
                L.append(f"**[{c['id']}]** ({c.get('meetingNumber', '')} / "
                         f"AI {c.get('agendaNumber', 'N/A')}) {tag}")
                L.append(f"> {c['content'][:400]}")
                L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 F: TR 38.760-1 검색 결과
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 F: TR 38.760-1 검색 결과")
    L.append("> **검색 상태**: " + _vdb_observation_note(vdb_observations, "ran1_tr_sections"))
    L.append("")
    L.append("> 회수한 TR의 버전·상태와 관련 절을 아래에 제시합니다. "
             "결론의 적용 범위는 해당 버전의 원문에서 확인합니다.")
    L.append("")

    for tr in kg_data.get("tr_status", []):
        L.append(f"### {tr.get('trNumber', '')} — {tr.get('trTitle', '')}")
        L.append(f"- **버전**: {tr.get('trVersion', 'N/A')}")
        L.append(f"- **상태**: {tr.get('trStatus', 'N/A')}")
        if tr.get("scope"):
            L.append(f"- **범위**: {tr['scope'][:500]}")
        L.append("")

    for param_key in PARAMETERS:
        tr_chunks = tr_results.get(param_key, [])
        if tr_chunks:
            param_label = PARAMETERS[param_key]["label"]
            L.append(f"#### TR 38.760-1: {param_label} 관련 섹션")
            L.append("")
            for ch in tr_chunks[:5]:
                L.append(f"- **{ch.get('sectionNumber', '')} "
                         f"{ch.get('sectionTitle', '')}** "
                         f"(score: {ch['score']})")
                preview = ch.get("text", "")[:200].replace("\n", " ")
                L.append(f"  > {preview}...")
                L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 G: 5G NR Spec 원문 발췌
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 G: 5G NR Spec 원문 발췌")
    L.append("")
    L.append("> 보고서 입력에 포함된 TS 검색 청크입니다. `[VDB]`")
    L.append("> **검색 상태**: " + _vdb_observation_note(vdb_observations, "ran1_ts_sections"))
    L.append("")

    if ts_baseline_results:
        for param_key in ["channel_bandwidth", "subcarrier_spacing"]:
            sections = ts_baseline_results.get(param_key, [])
            if not sections:
                continue
            param_label = {"channel_bandwidth": "Channel Bandwidth",
                           "subcarrier_spacing": "Subcarrier Spacing"}.get(param_key, param_key)
            L.append(f"### {param_label} 관련 TS 섹션")
            L.append("")
            for sec in sections[:8]:
                L.append(f"**[{sec.get('specNumber', '')}/{sec.get('sectionNumber', '')}] "
                         f"{sec.get('sectionTitle', '')}** (score: {sec.get('score', 0)})")
                text = sec.get("text", "")
                preview = text[:500].replace("\n", " ").strip()
                if preview:
                    L.append(f"> {preview}...")
                L.append("")
    else:
        L.append("*(보고서 입력에 TS Section 검색 결과 없음)*")
        L.append("")

    # ═══════════════════════════════════════════════════════════
    # 부록 H: CR 변경 본문 발췌
    # ═══════════════════════════════════════════════════════════
    L.append("---")
    L.append("## 부록 H: CR 변경 본문 발췌")
    L.append("")
    L.append("> 보고서 입력에 포함된 BW/SCS 관련 CR 검색 청크입니다. `[VDB]`")
    L.append("> **검색 상태**: " + _vdb_observation_note(vdb_observations, "ran1_cr_chunks"))
    L.append("")

    L.append("> 로컬 CR 컬렉션에서 회수한 변경 본문입니다. "
             "각 CR의 규격·release·문서 식별자를 확인하여 변경 이력을 검토합니다.")
    L.append("")

    if cr_results and any(cr_results.values()):
        for param_key in PARAMETERS:
            param_label = PARAMETERS[param_key]["label"]
            chunks = cr_results.get(param_key, [])
            # 스코어 0.50 이상만 표시 (낮은 관련성 필터링)
            chunks = [c for c in chunks if c.get("score", 0) >= 0.50]
            # 약어 정의 전용 CR 제외 (sectionTitle이 "Abbreviations" 등)
            chunks = [c for c in chunks
                      if not re.search(r'(?i)abbreviation|acronym', c.get("sectionTitle", ""))]
            if chunks:
                L.append(f"### {param_label} 관련 CR")
                L.append("")
                for ch in chunks[:10]:
                    tdoc = ch.get("tdocNumber", "")
                    tdoc_display = _format_tdoc(tdoc) if tdoc else ""
                    spec = ch.get("specNumber", "")
                    cr_num = ch.get("crNumber", "")
                    title = ch.get("sectionTitle", "")
                    score = ch.get("score", 0)
                    header = f"**CR {cr_num}** ({spec})"
                    if tdoc_display:
                        header += f" — {tdoc_display}"
                    if title:
                        header += f" / {title}"
                    L.append(f"{header} (score: {score})")
                    text = ch.get("text", "")
                    preview = text[:400].replace("\n", " ").strip()
                    if preview:
                        L.append(f"> {preview}...")
                    L.append("")
    else:
        L.append("*(보고서 입력에 표시할 CR 검색 결과 없음)*")
        L.append("")

    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════
#  main
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="Feature Decision Report v6.3 — 회의 확장 + 시간 가중치 + 품질 개선"
    )
    parser.add_argument("--no-llm", action="store_true",
                        help="LLM 없이 데이터 테이블만 생성")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--meetings", type=int, default=DEFAULT_N_MEETINGS,
                        help=f"탐색할 최근 회의 수 (기본: {DEFAULT_N_MEETINGS})")
    args = parser.parse_args()
    if args.meetings <= 0:
        parser.error("--meetings는 양의 정수여야 합니다.")
    TDOC_MEETING_MAP.clear()

    os.makedirs(args.output_dir, exist_ok=True)

    print("=" * 60)
    print("  Feature Decision Report v6.3")
    print("  회의 확장 + 시간 가중치 + 품질 개선")
    print("=" * 60)
    print()

    # ── Phase A: 회의 자동 감지 ──
    print(f"[1/8] Phase A: 최근 {args.meetings}개 회의 자동 감지...")
    meeting_info = detect_meetings(n=args.meetings)
    included_meetings = [m["meeting"] for m in meeting_info["included"]]
    print(f"  → {meeting_info['scan_summary']}")
    for m in meeting_info["included"]:
        print(f"    ✅ {m['meeting']}: {m['reason']}")
    for m in meeting_info["excluded"][:3]:  # 처음 3개만 표시
        print(f"    ❌ {m['meeting']}: {m['reason']}")
    if len(meeting_info["excluded"]) > 3:
        print(f"    ... 외 {len(meeting_info['excluded']) - 3}개 제외")
    print()

    if not included_meetings:
        print("[ERROR] 6G TDoc이 포함된 회의가 없습니다.")
        sys.exit(1)

    # ── Phase B: KG 데이터 수집 ──
    print("[2/8] Phase B: KG 데이터 수집 (Neo4j)...")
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
    print(f"  → TDoc→회사 매핑: {len(kg_data['tdoc_company_map'])}건")

    # ── Phase B+: VectorDB 시맨틱 검색 ──
    print("[3/8] Phase B+: VectorDB 시맨틱 검색...")
    qdrant = None
    vdb_observations = _new_vdb_observations()
    active_collection = None
    try:
        qdrant = get_qdrant_client()

        print("  → TDoc 본문 검색 중...")
        active_collection = "ran1_tdoc_chunks"
        tdoc_results = search_tdoc_vectordb(qdrant, kg_data, included_meetings, observations=vdb_observations)
        for pk, chunks in tdoc_results.items():
            print(f"    → {PARAMETERS[pk]['label']}: {len(chunks)} chunks")

        print("  → TR Section 검색 중 (TR 38.760-1)...")
        active_collection = "ran1_tr_sections"
        tr_results = search_tr_vectordb(qdrant, observations=vdb_observations)
        for pk, chunks in tr_results.items():
            print(f"    → {PARAMETERS[pk]['label']}: {len(chunks)} TR sections")

        print("  → CR 변경 본문 검색 중...")
        active_collection = "ran1_cr_chunks"
        cr_results = search_cr_vectordb(qdrant, observations=vdb_observations)
        for pk, chunks in cr_results.items():
            print(f"    → {PARAMETERS[pk]['label']}: {len(chunks)} CR chunks")

        print("  → TS Section Baseline 검색 중...")
        active_collection = "ran1_ts_sections"
        ts_baseline_results = search_ts_baseline(qdrant, observations=vdb_observations)
        for pk, chunks in ts_baseline_results.items():
            print(f"    → {PARAMETERS[pk]['label']}: {len(chunks)} TS sections")

    except Exception as e:
        kind = type(e).__name__
        _observe_vdb_stage_failure(vdb_observations, active_collection, e)
        print(f"  [WARN] VectorDB 검색 단계 중단: {kind}")
        print("  → KG와 로컬 TDoc 모드로 계속...")
        tdoc_results = {}
        tr_results = {}
        cr_results = {}
        ts_baseline_results = {}
    finally:
        if qdrant is not None:
            qdrant.close()

    # ── Phase B++: 디스크 기반 TDoc 본문 검색 (감지된 회의만) ──
    print(f"[4/8] Phase B++: 디스크 기반 TDoc 본문 검색 ({len(included_meetings)}개 회의)...")
    disk_chunks = load_6g_tdoc_chunks_from_disk(
        meetings=included_meetings,
        tdoc_company_map=kg_data.get("tdoc_company_map", {})
    )
    for pk, chunks in disk_chunks.items():
        print(f"    → {PARAMETERS[pk]['label']}: {len(chunks)} 디스크 청크")
    print(f"  → TDoc-Meeting 매핑: {len(TDOC_MEETING_MAP)}건 구축 완료")

    # ── Phase C: LLM Position 추출 ──
    positions = []
    if not args.no_llm:
        print("[5/8] Phase C: LLM Position 추출...")

        # C-1: TDoc 본문에서 회사별 Position (Phase-6 VDB 있을 때만)
        if tdoc_results and any(tdoc_results.values()):
            print("  → C-1: TDoc 본문 (Qdrant)에서 회사별 Position 추출...")
            tdoc_positions = extract_positions_from_chunks(tdoc_results, kg_data)
            positions.extend(tdoc_positions)

        # C-2: TR 38.760-1 + Agreement 원문에서 Position 추출
        if tr_results and any(tr_results.values()):
            print("  → C-2: TR 38.760-1 + Agreement 원문에서 Position 추출...")
            tr_positions = extract_positions_from_tr(
                tr_results, kg_data.get("agreements", [])
            )
            positions.extend(tr_positions)

        # C-3: 디스크 TDoc 본문에서 회사별 Position 추출 (핵심)
        if disk_chunks and any(disk_chunks.values()):
            print("  → C-3: 디스크 TDoc 본문에서 회사별 Position 추출 (핵심)...")
            disk_positions = extract_positions_from_disk_tdocs(disk_chunks)
            positions.extend(disk_positions)

        # 대역별 값을 먼저 펼쳐 각 값에 독립적인 원문 대조 표시를 붙인다.
        print("  → C+: 2-pass 교차 검증...")
        positions = _dedup_and_verify_positions(positions, disk_chunks, tdoc_results)
        valid_positions = [p for p in positions if p.preferred_value != "N/A"]
        print(f"  → 총 {len(valid_positions)}/{len(positions)} 유효 Position (중복 제거 후)")
    else:
        print("[5/8] Phase C: Position 추출 건너뜀")

    # ── Phase D: 수렴도 + Evidence ──
    print("[6/8] Phase D: 수렴도 계산 + Evidence Chain...")
    convergences = {}
    for pk in PARAMETERS:
        convergences[pk] = compute_convergence(kg_data, pk)
        cs = convergences[pk]
        print(f"  → {cs['parameter']}: 수렴도 {cs['score']} ({cs['readiness']})")

    evidences = build_evidence_from_agreements(kg_data)
    print(f"  → Agreement Evidence: {len(evidences)}건")

    # Confidence 프로그래밍적 재산출 (LLM few-shot 편중 보정)
    if positions:
        old_dist = {}
        for p in positions:
            old_dist[p.confidence] = old_dist.get(p.confidence, 0) + 1
        positions = _recalculate_confidence(positions)
        new_dist = {}
        for p in positions:
            new_dist[p.confidence] = new_dist.get(p.confidence, 0) + 1
        print(f"  → Confidence 재산출: {old_dist} → {new_dist}")

    # ── Phase E: LLM 보고서 섹션 생성 (인사이트 중심 5개 섹션) ──
    llm_sections = {}
    if not args.no_llm:
        print("[7/8] Phase E: LLM 보고서 섹션 생성 (v6 인사이트)...")

        print("  → E-1: Lock-in 권고 (§1 핵심)...")
        llm_sections["lock_in"] = generate_lock_in_recommendation(
            positions, convergences,
            kg_data.get("bw_scs_sections", []), kg_data
        )
        time.sleep(1)

        print("  → E-2: 핵심사 심층 분석 (§2)...")
        llm_sections["company_analysis"] = generate_company_deep_analysis(
            positions, kg_data
        )
        time.sleep(1)

        print("  → E-3: 리스크 평가 & 타임라인 (§3)...")
        llm_sections["risk"] = generate_risk_recommendation(
            kg_data, positions, convergences
        )
        time.sleep(1)

        print("  → E-4: 5G NR Baseline (§4)...")
        llm_sections["baseline"] = generate_baseline_section(
            ts_baseline_results, kg_data.get("bw_scs_sections", []), positions
        )
        time.sleep(1)

        print("  → E-5: 합의 현황 요약 (§5)...")
        llm_sections["consensus"] = generate_consensus_summary(
            kg_data, positions, convergences,
            risk_text=llm_sections.get("risk", "")
        )
    else:
        print("[7/8] Phase E: LLM 분석 건너뜀 (--no-llm)")

    # ── Phase F: 보고서 조합 ──
    print("[8/8] Phase F: 보고서 조합...")
    report = build_report(
        kg_data, positions, convergences, evidences,
        tdoc_results, tr_results, cr_results,
        ts_baseline_results, llm_sections, meeting_info,
        vdb_observations=vdb_observations
    )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    filepath = os.path.join(args.output_dir,
                            f"feature_decision_6g_v6_{timestamp}.md")
    write_text_atomic(Path(filepath), report)

    size_kb = os.path.getsize(filepath) / 1024
    print()
    print("=" * 60)
    print(f"  [DONE] {filepath}")
    print(f"  파일 크기: {size_kb:.1f} KB")
    print(f"  분석 회의: {', '.join(included_meetings)} ({len(included_meetings)}개)")
    print(f"  Position: {len([p for p in positions if p.preferred_value != 'N/A'])} 유효")
    print(f"  TDoc-Meeting 매핑: {len(TDOC_MEETING_MAP)}건")
    print(f"  Evidence: {len(evidences)}건 (Agreement 원문)")
    for pk, cs in convergences.items():
        print(f"  {cs['parameter']}: {cs['readiness']} (수렴도 {cs['score']})")
    print("=" * 60)


if __name__ == "__main__":
    main()
