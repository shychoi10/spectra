#!/usr/bin/env python3
"""
3GPP RAN1 미팅 종합 분석 보고서 생성기 v3.10

핵심 변경:
- 기술 도메인별 LLM 한국어 합성 (데이터 덤프 → 전문가 분석 보고서)
- Spec §8 준수: contentWithEquations 사용 (LaTeX 수식 포함)
- 개요·현황·기술 분석·회사 동향·전략의 5개 본문과 부록
- Agreement 원문은 부록으로 이동

Usage:
    python3 generate_meeting_report.py RAN1#122
    python3 generate_meeting_report.py RAN1#122 --no-llm
    python3 generate_meeting_report.py RAN1#122 --analysis-json logs/analysis/analysis.json --output-dir logs/revised-report

정상 생성은 출력 폴더의 고유 analysis-* 폴더에 source_data.json과 analysis.json을
저장한다. analysis.json의 분석 본문을 승인 절차에 따라 고친 뒤 --analysis-json으로
새 출력 폴더에 재렌더할 수 있다. 저장한 원본 자료의 SHA256와 회의·도메인 계수를
대조하고 원 검사를 다시 적용한다. 이 모드는 DB 조회와 신규 LLM 호출을 하지 않는다.
"""

import argparse
import hashlib
import json
import os
import re as _re_module
import shutil
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path

from dotenv import load_dotenv

# 공통 모듈 경로
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"))

from neo4j import GraphDatabase

# ── .env 로드 ────────────────────────────────────────────────
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
from approved_report_agent import _strict_json  # noqa: E402

_project_root = axis.PROJECT_ROOT
load_dotenv(_project_root / ".env")

#: 이 호출부가 붙는 파티션. 포트는 레지스트리가 배정한 것을 읽는다 — 번호를
#: 여기 적어 두면 인스턴스가 옮겨질 때 이 자리만 옛 포트를 들고 남고, 그 어긋남은
#: 연결 실패가 아니라 **남의 WG 그래프에 붙어 빈 결과를 내는** 방식으로 드러난다.
WG = "RAN1"
NEO4J_URI = axis.bolt_uri(WG)
NEO4J_AUTH = credentials.neo4j_auth()

# ═══════════════════════════════════════════════════════════════
#  기술 도메인 매핑
# ═══════════════════════════════════════════════════════════════

DOMAIN_MAP = {
    "AI/ML 기반 CSI 압축": {
        "prefixes": ["10.1"],
        "related_maintenance": ["8.1."],
        "description": "AI/ML 기반 CSI 피드백 압축, 데이터 수집/교환, 모델 페어링",
    },
    "SRS/CSI 개선": {
        "prefixes": ["10.2"],
        "related_maintenance": [],
        "description": "SRS 전송 개선, 초기 SRS/CSI 트리거링",
    },
    "Ambient IoT (R2D/D2R)": {
        "prefixes": ["10.3"],
        "related_maintenance": [],
        "description": "Rel-20 R2D/D2R 평가 시나리오, 기능 개선",
    },
    "NR ISAC": {
        "prefixes": ["10.5"],
        "related_maintenance": [],
        "description": "통합 센싱 및 통신 성능 지표, 평가 방법론",
    },
    "NTN 비지상 네트워크": {
        "prefixes": ["10.6", "8.11"],
        "related_maintenance": [],
        "description": "GNSS-resilient operation, NR-NTN/IoT-NTN 유지보수",
    },
    "6G 무선 인터페이스": {
        "prefixes": ["11."],
        "related_maintenance": [],
        "description": "6GR 설계 방향, 파형, SCS, 에너지 효율",
    },
    "MIMO/빔관리": {
        "prefixes": ["8.2", "8.4"],
        "related_maintenance": [],
        "description": "빔 관리, CSI 개선, mTRP, 3TX Codebook",
    },
}


def classify_agenda_item(ai_num: str) -> str:
    """Agenda Item 번호를 기술 도메인으로 분류.
    긴 prefix부터 매칭하여 8.11이 8.1보다 먼저 매칭되도록 함."""
    # 모든 (prefix, domain) 쌍을 수집 후 길이 내림차순 정렬
    all_prefixes = []
    for domain, config in DOMAIN_MAP.items():
        for prefix in config["prefixes"]:
            all_prefixes.append((prefix, domain))
        for prefix in config.get("related_maintenance", []):
            all_prefixes.append((prefix, domain))
    all_prefixes.sort(key=lambda x: len(x[0]), reverse=True)

    for prefix, domain in all_prefixes:
        # 10.1의 하위 의제는 10.1.2이며, 10.10은 별도 의제다.
        if ai_num == prefix.rstrip(".") or ai_num.startswith(prefix.rstrip(".") + "."):
            return domain
    return "Rel-19 Maintenance 및 기타"


def get_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)


# ═══════════════════════════════════════════════════════════════
#  1. 데이터 추출 (Neo4j)
# ═══════════════════════════════════════════════════════════════

def fetch_meeting_info(tx, mn):
    r = tx.run("""
        MATCH (m:Meeting {meetingNumber: $mn})
        RETURN m.meetingNumber AS meetingNumber,
               m.workingGroup AS workingGroup,
               m.meetingNumberInt AS meetingNumberInt
    """, mn=mn)
    rec = r.single()
    return dict(rec) if rec else {}


def fetch_tdoc_stats(tx, mn):
    """Tdoc 상태별/회사별 통계 — 모든 상태 동적 집계"""
    # 총 건수
    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $mn})
        RETURN count(t) AS total
    """, mn=mn)
    total = r.single()["total"]

    # 상태별 동적 집계 (하드코딩 없이 모든 상태 포착)
    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $mn})
        WHERE t.status IS NOT NULL
        RETURN t.status AS status, count(t) AS cnt
        ORDER BY cnt DESC
    """, mn=mn)
    status_counts = [(rec["status"], rec["cnt"]) for rec in r]

    stats = {"total": total, "statusBreakdown": status_counts}

    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $mn}),
              (t)-[:SUBMITTED_BY]->(c:Company)
        RETURN c.companyName AS company, count(t) AS count
        ORDER BY count DESC LIMIT 15
    """, mn=mn)
    stats["topCompanies"] = [dict(rec) for rec in r]
    return stats


def fetch_company_contribution(tx, mn):
    """회사별 제출 Tdoc 수와 그 회사 Tdoc을 참조한 서로 다른 Agreement 수."""
    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $mn}),
              (t)-[:SUBMITTED_BY]->(c:Company)
        WITH c.companyName AS company, count(DISTINCT t) AS submitted
        OPTIONAL MATCH (a:Agreement)-[:MADE_AT]->(m2:Meeting {meetingNumber: $mn}),
                       (a)-[:REFERENCES]->(t2:Tdoc)-[:SUBMITTED_BY]->(c2:Company {companyName: company})
        RETURN company, submitted,
               count(DISTINCT a) AS agrReferenced
        ORDER BY submitted DESC LIMIT 15
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_moderator_analysis(tx, mn):
    """FL/Moderator Summary 담당 회사 분석"""
    r = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $mn})
        WHERE t.summaryType IS NOT NULL
        OPTIONAL MATCH (t)-[:MODERATED_BY]->(c:Company)
        OPTIONAL MATCH (t)-[:BELONGS_TO]->(ai:AgendaItem)
        RETURN t.summaryType AS summaryType,
               t.title AS title,
               t.tdocNumber AS tdocNumber,
               coalesce(c.companyName, 'N/A') AS moderator,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber
        ORDER BY agendaNumber
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_agenda_items(tx, mn):
    """미팅에 연결된 Agenda Item 목록"""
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


def fetch_agreements(tx, mn):
    """Agreement 전량 — Spec §8: contentWithEquations 사용"""
    r = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {meetingNumber: $mn})
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN a.resolutionId AS id,
               COALESCE(a.contentWithEquations, a.content) AS content,
               a.content AS searchContent,
               a.sequence AS seq,
               a.hasFFS AS hasFFS,
               a.hasTBD AS hasTBD,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber
        ORDER BY agendaNumber, a.sequence
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_conclusions(tx, mn):
    """Conclusion 전량 — Spec §8: contentWithEquations 사용"""
    r = tx.run("""
        MATCH (c:Conclusion)-[:MADE_AT]->(m:Meeting {meetingNumber: $mn})
        OPTIONAL MATCH (c)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN c.resolutionId AS id,
               COALESCE(c.contentWithEquations, c.content) AS content,
               c.content AS searchContent,
               c.sequence AS seq,
               c.hasConsensus AS hasConsensus,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber
        ORDER BY agendaNumber, c.sequence
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_working_assumptions(tx, mn):
    """WorkingAssumption 전량 — Spec §8: contentWithEquations 사용"""
    r = tx.run("""
        MATCH (wa:WorkingAssumption)-[:MADE_AT]->(m:Meeting {meetingNumber: $mn})
        OPTIONAL MATCH (wa)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN wa.resolutionId AS id,
               COALESCE(wa.contentWithEquations, wa.content) AS content,
               wa.content AS searchContent,
               wa.sequence AS seq,
               wa.hasFFS AS hasFFS,
               wa.hasTBD AS hasTBD,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber
        ORDER BY agendaNumber, wa.sequence
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_referenced_tdocs(tx, mn):
    """Agreement가 참조하는 Tdoc 상세"""
    r = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {meetingNumber: $mn}),
              (a)-[:REFERENCES]->(t:Tdoc)
        OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
        OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
        RETURN a.resolutionId AS agrId,
               t.tdocNumber AS tdocNumber,
               t.title AS tdocTitle,
               t.status AS tdocStatus,
               coalesce(c.companyName, 'N/A') AS company,
               coalesce(ai.agendaNumber, 'N/A') AS agendaNumber
        ORDER BY agendaNumber, a.sequence
    """, mn=mn)
    return [dict(rec) for rec in r]


def fetch_spec_mentions(tx, mn):
    """Agreement에서 Spec 번호 언급 분석 (검색은 content 사용 — Spec §8)"""
    specs = ["38.211", "38.212", "38.213", "38.214", "38.215", "38.201", "38.202"]
    results = {}
    for spec in specs:
        r = tx.run("""
            MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {meetingNumber: $mn})
            WHERE a.content CONTAINS $spec
            OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
            RETURN count(a) AS cnt,
                   collect(DISTINCT coalesce(ai.agendaNumber, 'N/A')) AS agendaItems
        """, mn=mn, spec=spec)
        rec = r.single()
        if rec["cnt"] > 0:
            results[spec] = {"count": rec["cnt"], "agendaItems": rec["agendaItems"]}
    return results


# ── 전체 추출 ─────────────────────────────────────────────────

def extract_all(mn):
    """Neo4j에서 미팅 데이터 전량 추출"""
    driver = get_driver()
    data = {}
    try:
        with driver.session() as session:
            data["info"] = session.execute_read(fetch_meeting_info, mn)
            if not data["info"]:
                print(f"[ERROR] 미팅 '{mn}'을 찾을 수 없습니다.")
                return {}
            data["tdocStats"] = session.execute_read(fetch_tdoc_stats, mn)
            data["companyContribution"] = session.execute_read(fetch_company_contribution, mn)
            data["moderators"] = session.execute_read(fetch_moderator_analysis, mn)
            data["agendaItems"] = session.execute_read(fetch_agenda_items, mn)
            data["agreements"] = session.execute_read(fetch_agreements, mn)
            data["conclusions"] = session.execute_read(fetch_conclusions, mn)
            data["workingAssumptions"] = session.execute_read(fetch_working_assumptions, mn)
            data["referencedTdocs"] = session.execute_read(fetch_referenced_tdocs, mn)
            data["specMentions"] = session.execute_read(fetch_spec_mentions, mn)
    finally:
        driver.close()
    return data


# ═══════════════════════════════════════════════════════════════
#  2. 유틸리티
# ═══════════════════════════════════════════════════════════════

def group_by_agenda(items):
    grouped = defaultdict(list)
    for item in items:
        grouped[item.get("agendaNumber", "N/A")].append(item)
    return dict(sorted(grouped.items()))


def group_by_domain(items):
    """Resolution 항목들을 기술 도메인별로 그룹핑"""
    grouped = defaultdict(list)
    for item in items:
        domain = classify_agenda_item(item.get("agendaNumber", "N/A"))
        grouped[domain].append(item)
    return dict(sorted(grouped.items()))


# ── 환각 검사 데이터 구조 ───────────────────────────────────

class Severity(Enum):
    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"
    INFO = "INFO"


@dataclass
class Finding:
    severity: Severity
    check_type: str        # "약어 환각", "수치 모순", "수식 아티팩트", "경어체 혼용"
    message: str           # 한국어 설명
    line_hint: str         # 문맥 스니펫
    auto_fixed: bool       # 자동 수정 여부


@dataclass
class ValidationResult:
    findings: list
    fixed_text: str        # 자동 수정 적용 후 텍스트


def _llm_call(prompt, max_tokens=4000):
    """원래 보고서 프롬프트를 승인 CLI로 실행한다."""
    from approved_report_agent import report_call
    return report_call(prompt, max_tokens=max_tokens)


# ═══════════════════════════════════════════════════════════════
#  3. 도메인별 LLM 한국어 합성
# ═══════════════════════════════════════════════════════════════

def synthesize_domain(mn, domain_name, agreements, conclusions, working_assumptions):
    """하나의 기술 도메인에 대해 LLM 한국어 합성"""
    # Agreement 원문 준비 — ID 포함하여 LLM이 인용할 수 있도록
    agr_texts = []
    for a in agreements:
        ffs_mark = " [FFS 포함]" if a.get("hasFFS") else ""
        tbd_mark = " [TBD 포함]" if a.get("hasTBD") else ""
        agr_texts.append(f"[{a['id']}] {a['content']}{ffs_mark}{tbd_mark}")

    # Conclusion 원문 준비 — ID 포함
    con_texts = []
    for c in conclusions:
        consensus = " [합의 도달]" if c.get("hasConsensus") else ""
        con_texts.append(f"[{c['id']}] {c['content']}{consensus}")

    # WA 원문 준비 — ID 포함
    wa_texts = []
    for wa in working_assumptions:
        wa_texts.append(f"[{wa['id']}] {wa['content']}")

    # 입력 데이터 조합
    input_parts = []
    if agr_texts:
        input_parts.append(f"### Agreement ({len(agr_texts)}건)\n" + "\n\n".join(agr_texts))
    if con_texts:
        input_parts.append(f"### Conclusion ({len(con_texts)}건)\n" + "\n\n".join(con_texts))
    if wa_texts:
        input_parts.append(f"### Working Assumption ({len(wa_texts)}건)\n" + "\n\n".join(wa_texts))

    input_text = "\n\n".join(input_parts)

    # 검토 입력이 너무 크면 길이를 제한한다. 최종 서술은 승인 에이전트가 작성한다.
    if len(input_text) > 25000:
        input_text = input_text[:25000] + "\n\n...(이하 생략, 총 원문 길이 초과)"

    prompt = f"""당신은 3GPP RAN1 물리계층 표준화 전문가입니다.
아래는 {mn} 미팅의 **{domain_name}** 관련 합의/결론/잠정가정 원문입니다.

{input_text}

---

위 내용을 바탕으로 기술 분석 보고서 섹션을 **한국어**로 작성하세요.

### 작성 구성:
1. **기술 배경 및 맥락** (3-5문장): 이 주제가 5G-Advanced/6G에서 왜 중요한지
2. **핵심 합의사항**: 각 Agreement의 기술적 내용을 한국어로 서술
   - Agenda Item별로 그룹핑하여 서술
   - 기술적 의의와 맥락 설명 포함
   - **각 합의사항을 서술할 때 반드시 해당 Resolution ID를 괄호 안에 인용하세요**
     예: "PDCCH 모니터링 간격을 최소 4슬롯으로 결정하였다 (AGR-122-8.2.1-003)."
   - 하나의 문단에서 여러 Agreement를 묶어 서술할 경우, 관련 ID를 모두 나열하세요
     예: "... 으로 합의하였다 (AGR-122-10.1.1.1-001, AGR-122-10.1.1.1-002)."
3. **미결 사항 (FFS/TBD)**: FFS/TBD 항목을 한국어로 정리, 해당 ID 인용, 향후 논의 방향 언급
4. **시사점** (2-3문장): 이 결정이 향후 표준화/구현에 미치는 영향

### 작성 규칙:
- 3GPP 기술 약어는 영어 유지 (CSI, MIMO, SRS, DCI, SGCS, NMSE 등)
- **약어의 풀네임을 모르면 절대 추측하지 마세요** — 약어를 그대로 두세요
- 확실히 아는 약어만 풀어쓰세요:
  (RMa=Rural Macrocell, UMi=Urban Microcell, UMa=Urban Macrocell, InH=Indoor Hotspot,
   PDCCH=Physical Downlink Control Channel, SRS=Sounding Reference Signal,
   CSI=Channel State Information, BWP=Bandwidth Part, DCI=Downlink Control Information,
   NMSE=Normalized Mean Squared Error, SGCS=Squared Generalized Cosine Similarity)
- **원본에 없는 복합 약어를 만들지 마세요**:
  예를 들어 원문에 "UMa"만 있다면 "UMa-AV(Urban Macrocell for Autonomous Vehicle)"처럼
  자체 확장하지 마세요. 원문 그대로 "UMa" 또는 "UMa(Urban Macrocell)"로만 쓰세요.
- 수식이 포함된 경우 한국어 문장으로 의미를 풀어서 설명하세요
- 변수/파라미터는 영문 그대로 유지 (예: d_z, Q, L, ν)
- 복잡한 수식은 "페이로드 크기 = d_z × Q" 처럼 간결한 텍스트로 표현
- 원문 LaTeX ($...$)는 절대 사용하지 마세요
- **Resolution ID 인용 필수**: 본문에서 합의/결론/잠정가정을 언급할 때 반드시 괄호 안에 ID를 인용하세요 (부록 원문 색인과 교차 참조용)
- 모든 문장을 -습니다/-입니다 경어체로 통일하세요 (비경어 -다/-한다 금지)
- "다음은 ... 보고서입니다" 같은 메타 서술로 시작하지 마세요 — 바로 본론으로
- 전문적이고 분석적인 보고서 톤 (장황하지 않게)
- Markdown 형식: #### 소제목 사용 (### 아님 — 보고서 구조 보존)
- 절대로 ## 또는 ### 레벨의 헤딩을 사용하지 마세요
- **소제목에 번호를 붙이지 마세요** — "#### 기술 배경 및 맥락" (O) / "#### 1. 기술 배경 및 맥락" (X)
- 소제목은 정확히 다음 4개만 사용: "기술 배경 및 맥락", "핵심 합의사항", "미결 사항 (FFS/TBD)", "시사점"
- 보고서 제목(## ...)을 직접 생성하지 마세요"""

    return _llm_call(prompt, max_tokens=8000)


# ═══════════════════════════════════════════════════════════════
#  3.5 LaTeX → 가독성 텍스트 변환 (부록용)
# ═══════════════════════════════════════════════════════════════

import re

# Unicode 위첨자/아래첨자 매핑 (단일 문자용)
_SUPERSCRIPTS = str.maketrans("0123456789+-=()nilab", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱˡᵃᵇ")
_SUBSCRIPTS = str.maketrans("0123456789+-=()aeiou", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢₒᵤ")

_GREEK_MAP = {
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\zeta": "ζ", r"\eta": "η", r"\theta": "θ",
    r"\iota": "ι", r"\kappa": "κ", r"\lambda": "λ", r"\mu": "μ",
    r"\nu": "ν", r"\xi": "ξ", r"\pi": "π", r"\rho": "ρ",
    r"\sigma": "σ", r"\tau": "τ", r"\upsilon": "υ", r"\phi": "φ",
    r"\chi": "χ", r"\psi": "ψ", r"\omega": "ω",
    r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Sigma": "Σ", r"\Phi": "Φ", r"\Psi": "Ψ", r"\Omega": "Ω",
    r"\Pi": "Π",
    # \var* 변종
    r"\varphi": "φ", r"\varepsilon": "ε", r"\vartheta": "θ", r"\varnothing": "∅",
}

_OPERATOR_MAP = {
    r"\times": "×", r"\cdot": "·", r"\cdots": "⋯", r"\ldots": "…",
    r"\leq": "≤", r"\geq": "≥", r"\neq": "≠", r"\approx": "≈",
    r"\infty": "∞", r"\pm": "±", r"\mp": "∓",
    r"\circ": "°", r"\degree": "°",
    r"\in": "∈", r"\notin": "∉", r"\subset": "⊂", r"\cup": "∪", r"\cap": "∩",
    r"\forall": "∀", r"\exists": "∃",
    r"\left\lbrack": "[", r"\right\rbrack": "]",
    r"\left\lbrace": "{", r"\right\rbrace": "}",
    r"\left(": "(", r"\right)": ")",
    r"\left[": "[", r"\right]": "]",
    r"\left": "", r"\right": "",
    r"\lbrack": "[", r"\rbrack": "]",
    # 올림·내림 기호
    r"\lceil": "⌈", r"\rceil": "⌉",
    r"\lfloor": "⌊", r"\rfloor": "⌋",
    # 화살표
    r"\rightarrow": "→", r"\leftarrow": "←", r"\leftrightarrow": "↔",
    r"\Rightarrow": "⇒", r"\Leftarrow": "⇐",
    # 추가 연산자
    r"\sim": "~", r"\propto": "∝",
    r"\partial": "∂", r"\nabla": "∇",
}


def _match_brace(s: str, start: int) -> int:
    """start 위치의 '{' 에 대응하는 '}' 인덱스. 중첩 고려. 못 찾으면 -1."""
    if start >= len(s) or s[start] != '{':
        return -1
    depth = 0
    for i in range(start, len(s)):
        if s[i] == '{':
            depth += 1
        elif s[i] == '}':
            depth -= 1
            if depth == 0:
                return i
    return -1


def _process_frac(s: str) -> str:
    r"""\frac{...}{...}의 분자·분모를 각각 괄호로 묶어 연산 순서를 보존한다."""
    prefix = '\\frac'
    result = []
    i = 0
    while i < len(s):
        if s[i:i + len(prefix)] == prefix:
            j = i + len(prefix)
            while j < len(s) and s[j] == ' ':
                j += 1
            if j < len(s) and s[j] == '{':
                end_num = _match_brace(s, j)
                if end_num != -1:
                    k = end_num + 1
                    while k < len(s) and s[k] == ' ':
                        k += 1
                    if k < len(s) and s[k] == '{':
                        end_den = _match_brace(s, k)
                        if end_den != -1:
                            num = _process_frac(s[j + 1:end_num])
                            den = _process_frac(s[k + 1:end_den])
                            result.append(f'(({num})/({den}))')
                            i = end_den + 1
                            continue
        result.append(s[i])
        i += 1
    return ''.join(result)


def _process_subscripts(s: str) -> str:
    """_{...} 패턴을 중첩 중괄호 고려하여 처리"""
    result = []
    i = 0
    while i < len(s):
        if s[i] == '_' and i + 1 < len(s) and s[i + 1] == '{':
            end = _match_brace(s, i + 1)
            if end != -1:
                inner = _process_subscripts(s[i + 2:end])
                if len(inner) == 1 and inner in "0123456789+-=()aeiou":
                    result.append(inner.translate(_SUBSCRIPTS))
                else:
                    result.append(f'_({inner})')
                i = end + 1
                continue
        result.append(s[i])
        i += 1
    return ''.join(result)


def _process_superscripts(s: str) -> str:
    """^{...} 패턴을 중첩 중괄호 고려하여 처리"""
    result = []
    i = 0
    while i < len(s):
        if s[i] == '^' and i + 1 < len(s) and s[i + 1] == '{':
            end = _match_brace(s, i + 1)
            if end != -1:
                inner = _process_superscripts(s[i + 2:end])
                if len(inner) == 1 and inner in "0123456789+-=()nilab":
                    result.append(inner.translate(_SUPERSCRIPTS))
                else:
                    result.append(f'^({inner})')
                i = end + 1
                continue
        result.append(s[i])
        i += 1
    return ''.join(result)


def _latex_inner_convert(tex: str) -> str:
    """지원하는 수식을 표시용 텍스트로 바꾸고, 해석하지 못한 수식은 그대로 둔다."""
    math_functions = ('log', 'sin', 'cos', 'tan', 'ln', 'exp', 'max', 'min',
                      'lim', 'sup', 'inf', 'arg', 'det', 'dim', 'gcd', 'mod', 'Pr')
    command_pattern = r'\\[a-zA-Z]+'
    supported = set(re.findall(command_pattern, ' '.join((*_GREEK_MAP, *_OPERATOR_MAP))))
    supported.update('\\' + name for name in (
        'begin', 'end', 'text', 'sout', 'mathbf', 'mathrm', 'mathit', 'overline',
        'sqrt', 'frac', 'sum', 'prod', 'quad', 'qquad', *math_functions))
    if any(command not in supported for command in re.findall(command_pattern, tex)):
        return tex.strip()
    # 아래 단순 서식 치환은 중첩 인자를 해석하지 않는다. 괄호 구조를 훼손하는 대신
    # 해당 수식 전체를 유지한다. 분수·위첨자·아래첨자는 별도 중괄호 파서가 처리한다.
    for match in re.finditer(r'\\(?:text|sout|mathbf|mathrm|mathit|overline|sqrt)\{', tex):
        start = match.end() - 1
        end = _match_brace(tex, start)
        if end == -1 or '{' in tex[start + 1:end]:
            return tex.strip()
    s = tex

    # 0) 매트릭스/케이스 환경 제거 (렌더링 불가 → 텍스트로 대체)
    s = re.sub(r'\\begin\{(matrix|pmatrix|bmatrix|cases|array)\}', '', s)
    s = re.sub(r'\\end\{(matrix|pmatrix|bmatrix|cases|array)\}', '', s)
    s = re.sub(r'\{(matrix|pmatrix|bmatrix|cases|array)\}', '', s)
    # 0.5) LaTeX 줄바꿈 → 세미콜론 구분
    s = s.replace('\\\\', ' ; ')
    # 0.7) 이스케이프 문자 처리
    s = s.replace('\\{', '{').replace('\\}', '}')
    s = s.replace('\\_', '_')
    s = s.replace('\\|', '‖')       # LaTeX norm 기호
    # 0.75) LaTeX 공백 명령 → 일반 공백 (\ , \,, \;, \!, \quad, \qquad)
    s = s.replace('\\ ', ' ')       # 강제 공백 (한국어 환경에서 ₩로 표시됨)
    s = re.sub(r'\\[,;!]', ' ', s)  # thin/medium/negative space
    s = s.replace('\\quad', '  ').replace('\\qquad', '   ')
    # 0.8) 행렬 열 구분자 ($ 블록 내부 전용이므로 AT&T 등 부작용 없음)
    s = s.replace(' & ', ', ')
    # 분수 인자의 중괄호를 먼저 해석한다. 아래 단순 서식 정리가 분모의
    # 중괄호를 지워 버리기 전에 분자·분모의 묶음과 중첩 관계를 보존한다.
    s = _process_frac(s)
    # 0.9) 행렬/tracked-changes 잔여 중괄호 정리
    # LaTeX 명령 뒤(\text{}, \frac{}, _{}, ^{})가 아닌 독립 {알파벳/공백} 제거
    s = re.sub(r'(?<![_^\\a-zA-Z])\{([a-zA-Z\s,]+)\}', r' \1 ', s)

    # 1) \text{...} → 내부 텍스트
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    # 1.5) 취소선의 삭제 의미를 표시한다.
    s = re.sub(r"\\sout\{([^}]*)\}", r"[삭제: \1]", s)
    # 2) \mathbf{...} → 내부 텍스트 (bold 제거)
    s = re.sub(r"\\mathbf\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\mathrm\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\mathit\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\overline\{([^}]*)\}", r"overline(\1)", s)
    # 3) \sqrt{...} → √(...)
    s = re.sub(r"\\sqrt\{([^}]*)\}", r"√(\1)", s)
    # 5-6) \sum → Σ, \prod → Π (기호만 치환, 첨자는 step 9/10이 처리)
    s = s.replace('\\sum', 'Σ')
    s = s.replace('\\prod', 'Π')

    # 7) Greek letters (긴 것부터)
    for latex_cmd, uni in sorted(_GREEK_MAP.items(), key=lambda x: -len(x[0])):
        s = s.replace(latex_cmd, uni)

    # 7.5) 지원하는 수학 함수의 이름을 텍스트로 보존한다.
    for fn in math_functions:
        s = s.replace(f'\\{fn}', fn)

    # 8) Operators & brackets (긴 것부터)
    for latex_cmd, uni in sorted(_OPERATOR_MAP.items(), key=lambda x: -len(x[0])):
        s = s.replace(latex_cmd, uni)

    # 9) 위첨자: ^{...} → 스택 기반 중첩 안전 처리
    s = _process_superscripts(s)
    s = re.sub(r"\^([0-9a-z])", lambda m: m.group(1).translate(_SUPERSCRIPTS), s)

    # 10) 아래첨자: _{...} → 스택 기반 중첩 안전 처리
    s = _process_subscripts(s)
    s = re.sub(r"_([0-9])", lambda m: m.group(1).translate(_SUBSCRIPTS), s)

    # 11) 미처리 명령·이스케이프가 남으면 원문을 유지한다. 삭제해서 표시하면
    # 연산이나 적용 범위가 달라질 수 있으므로 부분 변환 결과를 사용하지 않는다.
    if '\\' in s:
        return tex.strip()
    # 12) 중복 공백 정리
    s = re.sub(r"\s+", " ", s).strip()

    return s


def latex_to_readable(text: str) -> str:
    """텍스트 내의 모든 $...$ LaTeX 블록을 가독성 텍스트로 변환"""
    # TDoc 번호 내부의 탭만 복원한다. 숫자 셀 사이의 일반 탭까지 지우면
    # '1\t2'가 '12'로 바뀌므로 나머지 탭은 공백으로 보존한다.
    def restore_tdoc_number(match):
        original = match.group(0)
        first_digits = original.split('-', 1)[1].split('\t', 1)[0]
        if len(first_digits) >= 6:
            return original
        restored = original.replace('\t', '')
        digits = restored.split('-', 1)[1]
        return restored if len(digits) in (6, 7) else original

    text = re.sub(r'(?<![A-Za-z0-9])(?:R[1-5]|RP)-\d+(?:\t+\d+)+(?!\d)',
                  restore_tdoc_number, text)
    text = text.replace('\t', ' ').replace('\r', '')
    # Tdoc 번호 직후 대문자 연결 분리: R1-2506497FL... → R1-2506497 — FL...
    text = re.sub(r'(R1-\d{7})([A-Z])', r'\1 — \2', text)
    # <omitted text> 변형들을 깔끔한 마커로 통일
    text = re.sub(r'<\s*[Oo]mitted\s+text\s*>', '[...]', text)
    text = re.sub(r'<\s*[Uu]nchanged\s+(parts?\s+)?(are\s+)?omitted\s*>', '[...]', text)
    if "$" not in text:
        return text
    # $...$ 패턴 치환 ($$...$$ 블록도 처리)
    # 미지원 명령이나 불완전한 수식은 _latex_inner_convert가 원문으로 유지한다.
    result = re.sub(
        r"\$\$([^$]+)\$\$",
        lambda m: _latex_inner_convert(m.group(1)),
        text,
    )
    result = re.sub(
        r"\$([^$]+)\$",
        lambda m: _latex_inner_convert(m.group(1)),
        result,
    )
    # 수식 끝 ')' 직후 알파벳/한글이 바로 이어지면 공백 삽입
    result = re.sub(r'\)([a-zA-Z가-힣])', r') \1', result)
    return result


_FORMULA_INDICATORS = _re_module.compile(
    r'[φθψΣΠ∏√∫∂∇∞≈≤≥±∓⌈⌉⌊⌋→←↔⇒⇐'
    r'₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹'
    r'αβγδεζηικλμνξπρστυωΓΔΘΛΞΦΨΩ]'
    r'|_\(|^\('
    r'|\$[^$]+\$'
    r'|\\[a-zA-Z]+'
)


def _has_formula(text: str) -> bool:
    """수식 포함 여부 판정 (Greek letters, subscript/superscript, LaTeX 등)."""
    return bool(_FORMULA_INDICATORS.search(text))


def _fix_llm_heading_level(text: str, target_level: int = 4) -> str:
    """LLM 출력의 헤딩 계층을 보고서 구조에 맞게 조정.
    - 포뮬러 메타 서술 제거 ("다음은...보고서입니다" 등)
    - LLM이 삽입한 최상위 ## 타이틀 제거 (보고서 구조와 충돌)
    - Bold-only 줄을 헤딩으로 승격 (LLM이 #### 대신 **bold** 사용하는 케이스)
    - 소제목 앞 번호 제거 ("#### 1. 기술 배경" → "#### 기술 배경")
    - 남은 헤딩을 target_level로 조정 (기본 ####)

    Args:
        target_level: 최종 소제목 헤딩 레벨 (3=###, 4=####)
    """
    # 0) 포뮬러 메타 서술 제거 (LLM이 프롬프트 무시하고 생성하는 도입 문구)
    text = re.sub(
        r'^다음은\s+.*?(보고서|분석|요약)(입니다|을\s+작성)[^.\n]*[.。]?\s*$',
        '', text, flags=re.MULTILINE
    )
    # 1) LLM이 삽입한 ## 타이틀 제거
    text = re.sub(
        r'^##\s+.*?(미팅|분석|보고서|Summary|제언|Executive|전략|경쟁|동향).*$',
        '', text, flags=re.MULTILINE
    )
    # 2) Bold-only 줄을 헤딩으로 승격
    #    LLM이 "#### 소제목" 대신 "**소제목**"으로 출력하는 케이스 대응
    target_hashes = '#' * target_level
    text = re.sub(
        r'^\*\*([^*\n]{2,60})\*\*\s*$',
        rf'{target_hashes} \1',
        text, flags=re.MULTILINE
    )
    # 3) 소제목 앞 번호 제거: "#### 1. 기술 배경" → "#### 기술 배경"
    text = re.sub(
        r'^(#{2,4})\s+\d+\.\s*',
        r'\1 ',
        text, flags=re.MULTILINE
    )
    # 4) 헤딩 레벨을 target_level로 조정
    #    target_level=4: ## → ###, ### → #### (기존 동작)
    #    target_level=3: ## → ###, ### 유지
    if target_level == 4:
        text = re.sub(
            r'^(#{2,3})\s',
            lambda m: '#' * (len(m.group(1)) + 1) + ' ',
            text, flags=re.MULTILINE
        )
    elif target_level == 3:
        # ## → ###, ### 유지, #### → ###
        text = re.sub(
            r'^(#{2,4})\s',
            lambda m: '### ',
            text, flags=re.MULTILINE
        )
    return text.strip()


# ═══════════════════════════════════════════════════════════════
#  4. 보고서 생성
# ═══════════════════════════════════════════════════════════════

def _collect_used_acronyms(report_text: str, acronym_dict: dict) -> list:
    """보고서 본문에서 실제 사용된 약어를 추출하여 (약어, 풀네임) 리스트 반환."""
    used = set(_re_module.findall(r'\b([A-Z][A-Z0-9/\-]{1,15})\b', report_text))
    result = []
    for acronym in sorted(used):
        fullname = acronym_dict.get(acronym)
        if fullname and fullname != acronym:  # 풀네임이 있고, 키≠값인 것만
            result.append((acronym, fullname))
    return result


def build_report(data, domain_syntheses, llm_sections, acronym_dict=None):
    """개요·현황·기술 분석·회사 동향·전략의 5개 본문과 부록."""
    mn = data["info"]["meetingNumber"]
    stats = data["tdocStats"]
    L = []

    # ━━━ 표지 ━━━
    L.append(f"# 3GPP {mn} 미팅 기술 분석 보고서")
    L.append(f"\n> **워킹 그룹**: {data['info'].get('workingGroup', 'RAN1')}")
    L.append(f"> **생성일시**: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    L.append(f"> **데이터 소스**: Neo4j Knowledge Graph (Phase 1-4)")
    L.append(f"> **버전**: v3.10 (Bold→Heading 변환, 헤딩 레벨 정규화, 회사별 집계 단위 주석)")
    L.append("")

    # ━━━ 목차 ━━━
    L.append("---")
    L.append("## 목차")
    L.append("1. [개요 (Executive Summary)](#1-개요)")
    L.append("2. [미팅 현황](#2-미팅-현황)")
    L.append("3. [기술 주제별 상세 분석](#3-기술-주제별-상세-분석)")
    L.append("4. [회사 동향 분석](#4-회사-동향-분석)")
    L.append("5. [기술 동향 및 전략적 제언](#5-기술-동향-및-전략적-제언)")
    L.append("- [부록 A: Agreement 원문 색인](#부록-a-agreement-원문-색인)")
    L.append("- [부록 B: Conclusion/WA 원문 색인](#부록-b-conclusionwa-원문-색인)")
    L.append("- [부록 C: 수식 색인](#부록-c-수식-색인)")
    L.append("- [부록 D: 약어 목록](#부록-d-약어-목록)")
    L.append("")

    # ━━━ 1. 개요 ━━━
    L.append("---")
    L.append("## 1. 개요")
    L.append("")
    if llm_sections and llm_sections.get("executive"):
        L.append(_fix_llm_heading_level(llm_sections["executive"], target_level=3))
    else:
        L.append("*(LLM 요약 미생성)*")
    L.append("")

    # ━━━ 2. 미팅 현황 ━━━
    L.append("---")
    L.append("## 2. 미팅 현황")
    L.append("")

    # 2.1 Tdoc 통계
    L.append("### 2.1 Tdoc 통계")
    L.append("")
    total = stats["total"]
    L.append("| 상태 | 건수 | 비율 |")
    L.append("|------|-----:|-----:|")
    row_sum = 0
    for status_val, cnt in stats["statusBreakdown"]:
        label = status_val.replace("_", " ").title()
        pct = f"{100*cnt/total:.1f}%" if total > 0 else "0%"
        L.append(f"| {label} | {cnt} | {pct} |")
        row_sum += cnt
    # status가 NULL인 Tdoc이 있을 수 있음
    null_cnt = total - row_sum
    if null_cnt > 0:
        pct = f"{100*null_cnt/total:.1f}%" if total > 0 else "0%"
        L.append(f"| *(상태 미지정)* | {null_cnt} | {pct} |")
    total_pct = "100%" if total > 0 else "—"
    L.append(f"| **합계** | **{total}** | **{total_pct}** |")
    L.append("")

    # 회사별 기고 Top 15
    L.append("### 2.2 회사별 기고 현황 (Top 15)")
    L.append("")
    L.append("| 순위 | 회사명 | 기고 수 | 점유율 |")
    L.append("|-----:|--------|-------:|------:|")
    for i, c in enumerate(stats["topCompanies"], 1):
        pct = f"{100*c['count']/total:.1f}%" if total > 0 else "0%"
        L.append(f"| {i} | {c['company']} | {c['count']} | {pct} |")
    L.append("")

    # 2.3 Resolution 총괄
    L.append("### 2.3 Resolution 총괄")
    L.append("")
    agr_cnt = len(data["agreements"])
    con_cnt = len(data["conclusions"])
    wa_cnt = len(data["workingAssumptions"])
    ffs_cnt = sum(1 for a in data["agreements"] if a.get("hasFFS"))
    tbd_cnt = sum(1 for a in data["agreements"] if a.get("hasTBD"))
    consensus_cnt = sum(1 for c in data["conclusions"] if c.get("hasConsensus"))

    L.append("| 유형 | 건수 | 비고 |")
    L.append("|------|-----:|------|")
    L.append(f"| Agreement (합의) | {agr_cnt} | FFS {ffs_cnt}건, TBD {tbd_cnt}건 포함 |")
    L.append(f"| Conclusion (결론) | {con_cnt} | 합의 도달 {consensus_cnt}건 |")
    L.append(f"| Working Assumption | {wa_cnt} | |")
    L.append(f"| **합계** | **{agr_cnt + con_cnt + wa_cnt}** | |")
    L.append("")

    # 2.4 Agenda Item별 Resolution 분포
    L.append("### 2.4 Agenda Item별 Resolution 분포")
    L.append("")
    L.append("| Agenda Item | 기술 도메인 | Agr | Con | WA | 합계 |")
    L.append("|-------------|-----------|----:|----:|---:|-----:|")
    for ai in data["agendaItems"]:
        num = ai["agendaNumber"]
        domain = classify_agenda_item(num)
        total_ai = ai["agrCount"] + ai["conCount"] + ai["waCount"]
        L.append(f"| {num} | {domain} | {ai['agrCount']} | {ai['conCount']} | {ai['waCount']} | {total_ai} |")
    L.append("")

    # Spec 영향 분석
    if data["specMentions"]:
        L.append("### 2.5 Spec 영향 분석")
        L.append("")
        L.append("| Spec | 언급 건수 | 관련 Agenda Items |")
        L.append("|------|--------:|-------------------|")
        for spec, info in sorted(data["specMentions"].items()):
            ais = ", ".join(sorted(info["agendaItems"]))
            L.append(f"| TS {spec} | {info['count']} | {ais} |")
        L.append("")

    # 2.6 Release별 Resolution 분포
    release_stats = {"Rel-19": [0, 0, 0], "Rel-20": [0, 0, 0], "6G (Rel-21+)": [0, 0, 0]}
    for a in data["agreements"]:
        ai = a.get("agendaNumber", "")
        if ai.startswith("11."):
            release_stats["6G (Rel-21+)"][0] += 1
        elif ai.startswith("10."):
            release_stats["Rel-20"][0] += 1
        else:
            release_stats["Rel-19"][0] += 1
    for c in data["conclusions"]:
        ai = c.get("agendaNumber", "")
        if ai.startswith("11."):
            release_stats["6G (Rel-21+)"][1] += 1
        elif ai.startswith("10."):
            release_stats["Rel-20"][1] += 1
        else:
            release_stats["Rel-19"][1] += 1
    for wa in data["workingAssumptions"]:
        ai = wa.get("agendaNumber", "")
        if ai.startswith("11."):
            release_stats["6G (Rel-21+)"][2] += 1
        elif ai.startswith("10."):
            release_stats["Rel-20"][2] += 1
        else:
            release_stats["Rel-19"][2] += 1

    L.append("### 2.6 의제 기반 보고서 분류별 Resolution 분포")
    L.append("")
    L.append("> 의제 번호 11.*는 6G (Rel-21+), 10.*는 Rel-20, 나머지는 Rel-19로 묶는 보고서 분류입니다. "
             "개별 기고문의 표준 버전 분포와 구분합니다.")
    L.append("")
    L.append("| 의제 기반 보고서 분류 | Agreement | Conclusion | WA | 합계 |")
    L.append("|---------|----------:|-----------:|---:|-----:|")
    for rel_name in ["Rel-19", "Rel-20", "6G (Rel-21+)"]:
        agr, con, wa = release_stats[rel_name]
        L.append(f"| {rel_name} | {agr} | {con} | {wa} | {agr + con + wa} |")
    grand = sum(sum(v) for v in release_stats.values())
    L.append(f"| **합계** | **{sum(v[0] for v in release_stats.values())}** | "
             f"**{sum(v[1] for v in release_stats.values())}** | "
             f"**{sum(v[2] for v in release_stats.values())}** | **{grand}** |")
    L.append("")

    # ━━━ 3. 기술 주제별 상세 분석 (본문 — LLM 합성) ━━━
    L.append("---")
    L.append("## 3. 기술 주제별 상세 분석")
    L.append("")

    # 도메인 순서 고정
    domain_order = [
        "AI/ML 기반 CSI 압축",
        "SRS/CSI 개선",
        "Ambient IoT (R2D/D2R)",
        "NR ISAC",
        "NTN 비지상 네트워크",
        "6G 무선 인터페이스",
        "MIMO/빔관리",
        "Rel-19 Maintenance 및 기타",
    ]

    section_num = 1
    for domain in domain_order:
        if domain not in domain_syntheses:
            continue
        synthesis = domain_syntheses[domain]
        agr_count = synthesis.get("agr_count", 0)
        con_count = synthesis.get("con_count", 0)
        wa_count = synthesis.get("wa_count", 0)
        ai_list = synthesis.get("agenda_items", [])

        L.append(f"### 3.{section_num} {domain}")
        L.append(f"> Agenda Items: {', '.join(ai_list)} | "
                 f"Agreement {agr_count}건, Conclusion {con_count}건, WA {wa_count}건")
        L.append("")

        if synthesis.get("llm_text"):
            # LLM이 프롬프트 지시를 무시하고 LaTeX를 사용할 수 있으므로 후처리
            llm_text = latex_to_readable(synthesis["llm_text"])
            # LLM 헤딩 계층 보정 (##→###, ###→####)
            llm_text = _fix_llm_heading_level(llm_text)
            L.append(llm_text)
        else:
            L.append("*(LLM 합성 미생성)*")
        L.append("")
        section_num += 1

    # ━━━ 4. 회사 동향 분석 ━━━
    L.append("---")
    L.append("## 4. 회사 동향 분석")
    L.append("")

    # 4.1 기여도 분석
    L.append("### 4.1 기여도 분석 (제출 Tdoc 100건당 참조 Agreement 수)")
    L.append("")
    L.append("| 순위 | 회사명 | 제출 Tdoc | 참조 Agreement | 제출 100건당 참조 Agreement |")
    L.append("|-----:|--------|----:|-----:|-------:|")
    for i, c in enumerate(data["companyContribution"], 1):
        rate = f"{100*c['agrReferenced']/c['submitted']:.1f}" if c['submitted'] > 0 else "0.0"
        L.append(f"| {i} | {c['company']} | {c['submitted']} | {c['agrReferenced']} | {rate} |")
    L.append("")
    L.append("> **집계 단위**: 참조 Agreement는 해당 회사의 Tdoc을 직접 참조(REFERENCES)한 서로 다른 "
             "Agreement 수입니다. 같은 Agreement가 해당 회사의 Tdoc 여러 건을 참조해도 한 건으로 셉니다. "
             "제출 100건당 지표는 이 수를 제출 Tdoc 수로 나누어 100을 곱하므로 100을 넘을 수 있으며, "
             "기고문 채택률이 아닙니다. 0은 이 회의의 직접 참조 Agreement가 0건이라는 뜻입니다.")
    L.append("")

    # 4.2 FL/Moderator 활동
    if data["moderators"]:
        L.append("### 4.2 FL/Moderator 활동")
        L.append("")
        mod_by_company = defaultdict(int)
        for m in data["moderators"]:
            mod_by_company[m["moderator"]] += 1

        L.append("| 회사명 | 담당 건수 |")
        L.append("|--------|--------:|")
        for co, cnt in sorted(mod_by_company.items(), key=lambda x: -x[1]):
            L.append(f"| {co} | {cnt} |")
        L.append("")

    # 4.3 LLM 회사 분석
    if llm_sections and llm_sections.get("competitor"):
        L.append("### 4.3 경쟁 구도 분석")
        L.append("")
        L.append(_fix_llm_heading_level(llm_sections["competitor"]))
        L.append("")

    # ━━━ 5. 기술 동향 및 전략적 제언 ━━━
    L.append("---")
    L.append("## 5. 기술 동향 및 전략적 제언")
    L.append("")

    if llm_sections and llm_sections.get("strategy"):
        L.append(_fix_llm_heading_level(llm_sections["strategy"]))
    else:
        L.append("*(LLM 분석 미생성)*")
    L.append("")

    # ━━━ 부록 A: Agreement 원문 색인 ━━━
    L.append("---")
    L.append("## 부록 A: Agreement 원문 색인")
    L.append("")
    L.append(f"> 총 {len(data['agreements'])}건 | 수식은 Unicode 변환 표기 (Spec §8 contentWithEquations 기반)")
    L.append("")

    # Tdoc 참조 인덱스 구축: agrId → [tdoc list]
    tdoc_by_agr = defaultdict(list)
    for ref in data.get("referencedTdocs", []):
        tdoc_by_agr[ref["agrId"]].append(ref)

    agr_by_ai = group_by_agenda(data["agreements"])
    seen_contents = {}  # content_key → first_agr_id (content 기반 dedup)
    for ai_num, agreements in agr_by_ai.items():
        L.append(f"### AI {ai_num} ({len(agreements)}건)")
        L.append("")
        for idx, a in enumerate(agreements, 1):
            content = latex_to_readable(a["content"])
            # Content 기반 중복 검출 (동일 내용의 AGR은 첫 출현만 본문 표시)
            content_key = a["content"].strip()
            if content_key in seen_contents:
                L.append(f"**{a['id']}** *(= {seen_contents[content_key]} 와 동일)*")
                L.append("")
                continue
            seen_contents[content_key] = a["id"]

            markers = []
            if a.get("hasFFS"):
                markers.append("FFS")
            if a.get("hasTBD"):
                markers.append("TBD")
            marker_str = f" [{'/'.join(markers)}]" if markers else ""
            L.append(f"**{a['id']}**{marker_str}")
            L.append(f"{content}")
            # Tdoc 참조 표시
            refs = tdoc_by_agr.get(a["id"], [])
            if refs:
                ref_strs = []
                for ref in refs:
                    status = f" [{ref['tdocStatus']}]" if ref.get("tdocStatus") else ""
                    tdoc_num = ref['tdocNumber'].replace('\t', '').replace('\n', '')
                    ref_strs.append(f"{tdoc_num} ({ref.get('company', 'N/A')}){status}")
                L.append(f"> 참조: {'; '.join(ref_strs)}")
            L.append("")

    # ━━━ 부록 B: Conclusion/WA 원문 색인 ━━━
    L.append("---")
    L.append("## 부록 B: Conclusion/WA 원문 색인")
    L.append("")

    if data["conclusions"]:
        L.append(f"### Conclusion ({len(data['conclusions'])}건)")
        L.append("")
        for c in data["conclusions"]:
            consensus = " [합의 도달]" if c.get("hasConsensus") else ""
            L.append(f"**{c['id']}** (AI {c['agendaNumber']}){consensus}")
            L.append(f"{latex_to_readable(c['content'])}")
            L.append("")

    if data["workingAssumptions"]:
        L.append(f"### Working Assumption ({len(data['workingAssumptions'])}건)")
        L.append("")
        for wa in data["workingAssumptions"]:
            markers = []
            if wa.get("hasFFS"):
                markers.append("FFS")
            if wa.get("hasTBD"):
                markers.append("TBD")
            marker_str = f" [{'/'.join(markers)}]" if markers else ""
            L.append(f"**{wa['id']}** (AI {wa['agendaNumber']}){marker_str}")
            L.append(f"{latex_to_readable(wa['content'])}")
            L.append("")

    # ━━━ 부록 C: 수식 색인 ━━━
    formula_items = []  # (id, agendaNumber, readable_content)
    for a in data["agreements"]:
        readable = latex_to_readable(a.get("contentWithEquations") or a["content"])
        if _has_formula(readable):
            formula_items.append((a["id"], a["agendaNumber"], readable))
    for c in data["conclusions"]:
        readable = latex_to_readable(c.get("contentWithEquations") or c["content"])
        if _has_formula(readable):
            formula_items.append((c["id"], c["agendaNumber"], readable))
    for wa in data["workingAssumptions"]:
        readable = latex_to_readable(wa.get("contentWithEquations") or wa["content"])
        if _has_formula(readable):
            formula_items.append((wa["id"], wa["agendaNumber"], readable))

    if formula_items:
        L.append("---")
        L.append("## 부록 C: 수식 색인")
        L.append("")
        L.append(f"> 수식을 포함한 Resolution {len(formula_items)}건")
        L.append("")
        for fid, ai, content in formula_items:
            L.append(f"**{fid}** (AI {ai})")
            L.append(content)
            L.append("")

    # ━━━ 부록 D: 약어 목록 ━━━
    if acronym_dict:
        glossary = _collect_used_acronyms("\n".join(L), acronym_dict)
        if glossary:
            L.append("---")
            L.append("## 부록 D: 약어 목록")
            L.append("")
            L.append(f"> 본 보고서에서 사용된 약어 {len(glossary)}개")
            L.append("")
            L.append("| 약어 | 풀네임 |")
            L.append("|------|--------|")
            for acronym, fullname in glossary:
                L.append(f"| {acronym} | {fullname} |")
            L.append("")

    L.append("---")
    L.append(f"*본 보고서는 3GPP {mn} 미팅의 Neo4j Knowledge Graph 데이터를 기반으로 자동 생성되었습니다. (v3.10)*")

    # 선택 부록은 실제 생성한 경우에만 목차에서 연결한다.
    for appendix, heading, anchor in (
        ("C", "수식 색인", "수식-색인"),
        ("D", "약어 목록", "약어-목록"),
    ):
        if f"## 부록 {appendix}: {heading}" not in L:
            L.remove(f"- [부록 {appendix}: {heading}](#부록-{appendix.lower()}-{anchor})")
    return "\n".join(L)


# ═══════════════════════════════════════════════════════════════
#  5. LLM 호출 관리
# ═══════════════════════════════════════════════════════════════

def _analysis_ground_truth(data, context_type, resolutions=()):
    """새 보고서와 저장된 분석에 적용할 공통 검증 기준값을 구성한다."""
    agr_cnt = len(data["agreements"])
    ffs_cnt = sum(1 for a in data["agreements"] if a.get("hasFFS"))
    if context_type == "domain_synthesis":
        return {"resolution_ids": {r["id"] for r in resolutions if r.get("id")}}
    if context_type == "executive":
        con_cnt, wa_cnt = len(data["conclusions"]), len(data["workingAssumptions"])
        return {"agr_cnt": agr_cnt, "con_cnt": con_cnt, "wa_cnt": wa_cnt,
                "ffs_cnt": ffs_cnt, "tdoc_total": data["tdocStats"]["total"],
                "total_resolutions": agr_cnt + con_cnt + wa_cnt}
    if context_type == "competitor":
        mod_by_co = defaultdict(int)
        for m in data["moderators"]:
            mod_by_co[m["moderator"]] += 1
        return {"mod_data": dict(mod_by_co), "company_data": data["companyContribution"]}
    if context_type == "strategy":
        return {"spec_mentions": data.get("specMentions", {}), "ffs_cnt": ffs_cnt}
    raise ValueError(f"지원하지 않는 분석 검사: {context_type}")


def _read_saved_analysis(path, meeting):
    """원본 파일의 SHA256이 일치하는 저장 분석을 DB·에이전트 호출 없이 읽는다."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("analysis-json은 실제 일반 파일이어야 합니다")
    path = path.resolve()
    if not path.is_relative_to(_project_root.resolve()):
        raise ValueError("analysis-json은 저장소 안에 있어야 합니다")
    raw = path.read_bytes()
    analysis = _strict_json(raw)
    keys = {"source_data_path", "source_data_sha256", "meeting", "domain_syntheses", "llm_sections"}
    if not isinstance(analysis, dict) or set(analysis) != keys:
        raise ValueError("분석 입력의 필수 키가 누락됐거나 선언 밖 키가 있습니다")
    relative = analysis["source_data_path"]
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError("source_data_path는 분석 JSON 기준 상대경로여야 합니다")
    source = path.parent / relative
    if source.is_symlink() or not source.is_file():
        raise ValueError("source_data_path는 실제 일반 파일이어야 합니다")
    source = source.resolve()
    if not source.is_relative_to(_project_root.resolve()):
        raise ValueError("원본 데이터 경로가 저장소를 벗어났습니다")
    source_raw = source.read_bytes()
    digest = hashlib.sha256(source_raw).hexdigest()
    if analysis["source_data_sha256"] != digest:
        raise ValueError("원본 데이터 SHA256 불일치")
    data = _strict_json(source_raw)
    if (analysis["meeting"] != meeting
            or not isinstance(data, dict) or not isinstance(data.get("info"), dict)
            or data["info"].get("meetingNumber") != meeting):
        raise ValueError("CLI·분석·원본 데이터의 meeting이 일치하지 않습니다")
    groups = [group_by_domain(data[k]) for k in ("agreements", "conclusions", "workingAssumptions")]
    expected = set().union(*(set(g) for g in groups))
    domains, sections = analysis["domain_syntheses"], analysis["llm_sections"]
    if not isinstance(domains, dict) or set(domains) != expected:
        raise ValueError("원본 데이터의 도메인 집합과 분석 입력이 다릅니다")
    if not isinstance(sections, dict) or set(sections) != {"executive", "competitor", "strategy"}:
        raise ValueError("전역 분석은 executive·competitor·strategy 세 개여야 합니다")
    for domain, entry in domains.items():
        if not isinstance(entry, dict) or set(entry) != {"llm_text", "agr_count", "con_count", "wa_count", "agenda_items"}:
            raise ValueError(f"도메인 분석 키 불일치: {domain}")
        items = [g.get(domain, []) for g in groups]
        for key, rows in zip(("agr_count", "con_count", "wa_count"), items):
            if type(entry[key]) is not int or entry[key] != len(rows):
                raise ValueError(f"도메인 원본 자료의 집계값 불일치: {domain}/{key}")
        agendas = sorted({r.get("agendaNumber", "N/A") for rows in items for r in rows})
        if entry["agenda_items"] != agendas:
            raise ValueError(f"도메인 의제 목록 불일치: {domain}")
    texts = [entry["llm_text"] for entry in domains.values()] + list(sections.values())
    if any(not isinstance(text, str) or not text.strip()
           or text.lstrip().startswith(_LLM_FAILURE_PREFIXES) for text in texts):
        raise ValueError("비어 있거나 실패 응답인 분석 본문은 재렌더할 수 없습니다")
    return data, analysis, {path: hashlib.sha256(raw).hexdigest(), source: digest}


def _validate_saved_analysis(data, analysis, acronym_dict):
    """저장된 분석에 생성 시와 같은 항목별 검사를 적용한다."""
    groups = [group_by_domain(data[k]) for k in ("agreements", "conclusions", "workingAssumptions")]
    domains, sections, findings = {}, {}, []
    for domain, entry in analysis["domain_syntheses"].items():
        resolutions = [r for g in groups for r in g.get(domain, [])]
        vr = validate_llm_output(entry["llm_text"], "domain_synthesis",
                                 _analysis_ground_truth(data, "domain_synthesis", resolutions), acronym_dict)
        domains[domain] = {**entry, "llm_text": vr.fixed_text}
        findings.extend(vr.findings)
    for key in ("executive", "competitor", "strategy"):
        vr = validate_llm_output(analysis["llm_sections"][key], key,
                                 _analysis_ground_truth(data, key), acronym_dict)
        sections[key] = vr.fixed_text
        findings.extend(vr.findings)
    return domains, sections, findings


def _save_analysis_inputs(output_dir, meeting, data, domains, sections):
    """정상 생성의 원본 자료와 검사 후 분석을 새 고유 폴더에 보존한다."""
    source_text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    source_raw = source_text.encode("utf-8")
    analysis = {"source_data_path": "source_data.json", "source_data_sha256": hashlib.sha256(source_raw).hexdigest(),
                "meeting": meeting, "domain_syntheses": domains, "llm_sections": sections}
    analysis_text = json.dumps(analysis, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    saved = Path(tempfile.mkdtemp(prefix="analysis-", dir=output_dir))
    target = saved / "analysis.json"
    try:
        write_text_atomic(saved / "source_data.json", source_text)
        write_text_atomic(target, analysis_text)
    except BaseException:
        shutil.rmtree(saved)
        raise
    return target


def generate_domain_syntheses(data, acronym_dict=None):
    """도메인별 LLM 한국어 합성 + per-call 환각 검사.
    Returns: tuple[dict, list[Finding]]
    """
    mn = data["info"]["meetingNumber"]

    # 도메인별로 그룹핑
    agr_by_domain = group_by_domain(data["agreements"])
    con_by_domain = group_by_domain(data["conclusions"])
    wa_by_domain = group_by_domain(data["workingAssumptions"])

    all_domains = set(agr_by_domain.keys()) | set(con_by_domain.keys()) | set(wa_by_domain.keys())

    syntheses = {}
    all_findings = []
    domain_idx = 0
    total_domains = len(all_domains)

    for domain in sorted(all_domains):
        domain_idx += 1
        agrs = agr_by_domain.get(domain, [])
        cons = con_by_domain.get(domain, [])
        was = wa_by_domain.get(domain, [])

        # 관련 AI 목록
        ai_set = set()
        for item in agrs + cons + was:
            ai_set.add(item.get("agendaNumber", "N/A"))

        print(f"  [{domain_idx}/{total_domains}] {domain} (Agr {len(agrs)}, Con {len(cons)}, WA {len(was)})...")

        llm_text = synthesize_domain(mn, domain, agrs, cons, was)
        time.sleep(1)  # rate limit 방지

        # per-call 환각 검사
        if acronym_dict is not None:
            ground_truth = _analysis_ground_truth(data, "domain_synthesis", agrs + cons + was)
            vr = validate_llm_output(llm_text, "domain_synthesis", ground_truth, acronym_dict)
            llm_text = vr.fixed_text
            all_findings.extend(vr.findings)

        syntheses[domain] = {
            "llm_text": llm_text,
            "agr_count": len(agrs),
            "con_count": len(cons),
            "wa_count": len(was),
            "agenda_items": sorted(ai_set),
        }

    return syntheses, all_findings


def generate_llm_sections(data, acronym_dict=None):
    """Executive Summary, 경쟁사 분석, 전략적 제언 — LLM 호출 + per-call 환각 검사.
    Returns: tuple[dict, list[Finding]]
    """
    mn = data["info"]["meetingNumber"]
    stats = data["tdocStats"]
    agr_cnt = len(data["agreements"])
    con_cnt = len(data["conclusions"])
    wa_cnt = len(data["workingAssumptions"])
    ffs_cnt = sum(1 for a in data["agreements"] if a.get("hasFFS"))

    # ── 요약 데이터 준비 ──
    agr_by_ai = group_by_agenda(data["agreements"])
    ai_summary_lines = []
    for ai_num, agrs in agr_by_ai.items():
        items = [a["content"][:250] for a in agrs[:6]]
        ffs_in_ai = sum(1 for a in agrs if a.get("hasFFS"))
        ai_summary_lines.append(
            f"[AI {ai_num}] Agreement {len(agrs)}건 (FFS {ffs_in_ai}건): "
            + " | ".join(items[:3])
        )
    ai_summary_text = "\n".join(ai_summary_lines[:25])

    mod_by_co = defaultdict(int)
    for m in data["moderators"]:
        mod_by_co[m["moderator"]] += 1

    company_lines = []
    for c in data["companyContribution"][:15]:
        fl_cnt = mod_by_co.get(c['company'], 0)
        fl_str = f", FL/Moderator {fl_cnt}건" if fl_cnt > 0 else ""
        index = 100 * c['agrReferenced'] / c['submitted'] if c['submitted'] > 0 else 0
        company_lines.append(f"- {c['company']}: 제출 Tdoc {c['submitted']}건, "
                             f"참조 Agreement {c['agrReferenced']}건, 제출 100건당 {index:.1f}건{fl_str}")
    company_text = "\n".join(company_lines)
    mod_lines = [f"- {co}: {cnt}건" for co, cnt in sorted(mod_by_co.items(), key=lambda x: -x[1])[:10]]
    mod_text = "\n".join(mod_lines)

    spec_lines = [f"- TS {s}: {info['count']}건 (AI: {', '.join(info['agendaItems'])})"
                  for s, info in data["specMentions"].items()]
    spec_text = "\n".join(spec_lines) if spec_lines else "없음"

    # ════════════════════════════════════════
    #  LLM Call 1: Executive Summary
    # ════════════════════════════════════════
    print("[LLM] Executive Summary 생성 중...")
    exec_prompt = f"""당신은 3GPP RAN1 표준화 회의 분석 전문가입니다.
아래는 {mn} 미팅의 핵심 데이터입니다.

## 기본 통계
- 총 Tdoc: {stats['total']}건 ({', '.join(f'{s} {c}' for s, c in stats['statusBreakdown'][:5])})
- Agreement: {agr_cnt}건 (FFS {ffs_cnt}건), Conclusion: {con_cnt}건, Working Assumption: {wa_cnt}건

## Agenda Item별 주요 Agreement
{ai_summary_text}

## 제공 범위
위 의제 요약은 정렬된 의제 중 앞 25개에서 의제별 앞 6건 중 최대 3건의 앞 250자를 제공한 부분 자료입니다.
이 요약 제공 범위 안에서 분석하고, 일정이 기재되지 않았다는 이유로 회의 전체에 일정이 없다고 단정하지 마세요.

위 데이터를 바탕으로 {mn} 미팅의 **Executive Summary**를 한국어로 작성하세요.

### 작성 구성:
1. **핵심 성과 요약** (4-6문장): 주요 성과, 핵심 기술 결정사항, 전체적인 방향성
2. **주요 기술 분야 하이라이트** (5-7개): 각 기술 분야에서 가장 중요한 결정 1-2줄
3. **미결 사항 현황**: FFS/TBD 항목의 핵심 주제와 다음 미팅 전망
4. **주목할 변화**: 주목할 만한 새로운 방향

### 작성 규칙:
- 3GPP 기술 약어는 영어 유지 (CSI, MIMO, SRS, DCI, SGCS, NMSE 등)
- **약어의 풀네임을 모르면 절대 추측하지 마세요** — 약어를 그대로 두세요
- **원본에 없는 복합 약어를 만들지 마세요**:
  예를 들어 원문에 "UMa"만 있다면 "UMa-AV(Urban Macrocell for Autonomous Vehicle)"처럼
  자체 확장하지 마세요. 원문 그대로 "UMa" 또는 "UMa(Urban Macrocell)"로만 쓰세요.
- 모든 문장을 -습니다/-입니다 경어체로 통일하세요 (비경어 -다/-한다 금지)
- "다음은 ... 보고서입니다" 같은 메타 서술로 시작하지 마세요 — 바로 본론으로

### 형식 규칙:
- Markdown 형식: #### 소제목 사용 (## 또는 ### 사용 금지)
- 보고서 제목(## ...)을 직접 생성하지 마세요"""

    exec_result = _llm_call(exec_prompt, max_tokens=4000)
    all_findings = []

    # per-call 환각 검사: Executive
    if acronym_dict is not None:
        gt_exec = _analysis_ground_truth(data, "executive")
        vr = validate_llm_output(exec_result, "executive", gt_exec, acronym_dict)
        exec_result = vr.fixed_text
        all_findings.extend(vr.findings)

    time.sleep(1)

    # ════════════════════════════════════════
    #  LLM Call 2: 경쟁사 동향 분석
    # ════════════════════════════════════════
    print("[LLM] 경쟁사 동향 분석 생성 중...")
    comp_prompt = f"""당신은 3GPP 표준화 경쟁 분석 전문가입니다.
아래는 {mn} 미팅의 회사별 활동 데이터입니다.

## 회사별 Tdoc 기고 현황 (Top 15)
{chr(10).join(f"- {c['company']}: {c['count']}건" for c in stats['topCompanies'])}

## 회사별 Agreement 기여도
{company_text}

## FL/Moderator 담당 현황
{mod_text}

위 데이터를 바탕으로 **경쟁사 동향 분석**을 한국어로 간결하게 작성하세요.

### 작성 구성:
1. **주요 기업별 활동** (Top 5-7): 기고 규모, 참조 Agreement 수, FL/Moderator 역할
2. **기술 주도권**: FL/Moderator 및 직접 참조 활동을 구분한 분석
3. **전략 패턴**: 대량 기고 vs 선택적 집중
4. **경쟁 구도**: 주요 경쟁 축, 신흥 세력

### 작성 규칙:
- **데이터 정확성 필수**: 위 데이터에 명시된 수치만 사용하세요
- FL/Moderator 건수가 0이 아닌 회사를 "활동 없음"으로 서술하지 마세요
- 약어의 풀네임을 모르면 절대 추측하지 마세요 — 약어를 그대로 두세요
- **원본에 없는 복합 약어를 만들지 마세요**:
  예를 들어 원문에 "UMa"만 있다면 "UMa-AV(Urban Macrocell for Autonomous Vehicle)"처럼
  자체 확장하지 마세요. 원문 그대로 "UMa" 또는 "UMa(Urban Macrocell)"로만 쓰세요.
- 모든 문장을 -습니다/-입니다 경어체로 통일하세요 (비경어 -다/-한다 금지)
- "다음은 ... 보고서입니다" 같은 메타 서술로 시작하지 마세요 — 바로 본론으로
- 참조 Agreement는 해당 회사의 Tdoc을 참조한 서로 다른 Agreement 수입니다. 제출 Tdoc 수와 단위가 다르므로 제출 100건당 지표는 100을 넘을 수 있으며 기고문 채택률이 아닙니다.
- 참조 Agreement 0건은 직접 참조가 0건이라는 뜻입니다. 이를 기술적 기여가 없었다는 뜻으로 확대하지 마세요.

### 형식 규칙:
- Markdown 형식: #### 소제목 사용 (## 또는 ### 사용 금지)
- 보고서 제목(## ...)을 직접 생성하지 마세요"""

    comp_result = _llm_call(comp_prompt, max_tokens=4000)

    # per-call 환각 검사: Competitor
    if acronym_dict is not None:
        gt_comp = _analysis_ground_truth(data, "competitor")
        vr = validate_llm_output(comp_result, "competitor", gt_comp, acronym_dict)
        comp_result = vr.fixed_text
        all_findings.extend(vr.findings)

    time.sleep(1)

    # ════════════════════════════════════════
    #  LLM Call 3: 기술 동향 + 전략적 제언 (통합)
    # ════════════════════════════════════════
    print("[LLM] 기술 동향 및 전략적 제언 생성 중...")
    strategy_prompt = f"""당신은 3GPP 표준화 전략 컨설턴트입니다.
아래는 {mn} 미팅의 종합 분석 데이터입니다.

## 통계
- 총 Tdoc {stats['total']}건, Agreement {agr_cnt}건 (FFS {ffs_cnt}건)

## 핵심 기술 결정
{ai_summary_text[:4000]}

## 제공 범위
위 핵심 결정은 의제별 일부 Agreement를 줄인 요약의 앞 4,000자입니다. 제공된 범위 안에서 분석하고,
일정 미기재를 회의 전체의 일정 부재로 단정하지 마세요.

## 회사별 기여도
{company_text}

## FL/Moderator 현황
{mod_text}

## Spec 영향
{spec_text}

위 데이터를 바탕으로 **기술 동향 분석 + 전략적 제언**을 한국어로 작성하세요.

### 작성 구성:
1. **핵심 기술 트렌드** (3-5개): 배경, 현황, 전망
2. **기술 성숙도 평가**: 확정 단계 / 진행 중(FFS多) / 초기 단계
3. **Spec 영향**: 어떤 Spec이 어떤 기술의 영향을 받는지
4. **전략적 시사점**: 기술 투자 우선순위, 경쟁 우위 확보 영역
5. **리스크 요인**: FFS 불확실성, 경쟁사 동향
6. **다음 미팅 대비 제언**: 주력 AI, FL/Moderator 확보, 기고 방향

구체적이고 실질적인 제언을 작성하세요.

### 작성 규칙:
- 약어의 풀네임을 모르면 절대 추측하지 마세요 — 약어를 그대로 두세요
- **원본에 없는 복합 약어를 만들지 마세요**:
  예를 들어 원문에 "UMa"만 있다면 "UMa-AV(Urban Macrocell for Autonomous Vehicle)"처럼
  자체 확장하지 마세요. 원문 그대로 "UMa" 또는 "UMa(Urban Macrocell)"로만 쓰세요.
- 모든 문장을 -습니다/-입니다 경어체로 통일하세요 (비경어 -다/-한다 금지)
- "다음은 ... 보고서입니다" 같은 메타 서술로 시작하지 마세요 — 바로 본론으로

### 형식 규칙:
- Markdown 형식: #### 소제목 사용 (## 또는 ### 사용 금지)
- 보고서 제목(## ...)을 직접 생성하지 마세요"""

    strategy_result = _llm_call(strategy_prompt, max_tokens=6000)

    # per-call 환각 검사: Strategy
    if acronym_dict is not None:
        gt_strat = _analysis_ground_truth(data, "strategy")
        vr = validate_llm_output(strategy_result, "strategy", gt_strat, acronym_dict)
        strategy_result = vr.fixed_text
        all_findings.extend(vr.findings)

    return {
        "executive": exec_result,
        "competitor": comp_result,
        "strategy": strategy_result,
    }, all_findings


# ═══════════════════════════════════════════════════════════════
#  5.5 환각 검사 후처리
# ═══════════════════════════════════════════════════════════════

# 하드코딩 약어 사전 — 프롬프트 화이트리스트 + 표준 3GPP
_HARDCODED_ACRONYMS = {
    # 프롬프트 화이트리스트
    "RMa": "Rural Macrocell", "UMi": "Urban Microcell",
    "UMa": "Urban Macrocell", "InH": "Indoor Hotspot",
    "PDCCH": "Physical Downlink Control Channel",
    "SRS": "Sounding Reference Signal",
    "CSI": "Channel State Information",
    "BWP": "Bandwidth Part",
    "DCI": "Downlink Control Information",
    "NMSE": "Normalized Mean Squared Error",
    "SGCS": "Squared Generalized Cosine Similarity",
    # 표준 3GPP 약어
    "MIMO": "Multiple Input Multiple Output",
    "OFDM": "Orthogonal Frequency Division Multiplexing",
    "NR": "New Radio", "LTE": "Long Term Evolution",
    "UE": "User Equipment", "gNB": "Next Generation Node B",
    "HARQ": "Hybrid Automatic Repeat Request",
    "PDSCH": "Physical Downlink Shared Channel",
    "PUSCH": "Physical Uplink Shared Channel",
    "PUCCH": "Physical Uplink Control Channel",
    "SSB": "Synchronization Signal Block",
    "TCI": "Transmission Configuration Indicator",
    "QCL": "Quasi Co-Location",
    "DMRS": "Demodulation Reference Signal",
    "PTRS": "Phase Tracking Reference Signal",
    "CRI": "CSI-RS Resource Indicator",
    "RI": "Rank Indicator", "PMI": "Precoding Matrix Indicator",
    "CQI": "Channel Quality Indicator",
    "FFS": "For Further Study", "TBD": "To Be Determined",
    "NTN": "Non-Terrestrial Network",
    "ISAC": "Integrated Sensing and Communication",
    "IoT": "Internet of Things",
    "FL": "Feature Lead", "AI": "Agenda Item",
    "CR": "Change Request",
    "TS": "Technical Specification", "TR": "Technical Report",
    "WI": "Work Item", "SI": "Study Item",
    "LS": "Liaison Statement",
    "RAN": "Radio Access Network", "WG": "Working Group",
    "3GPP": "3rd Generation Partnership Project",
    "R2D": "Reader to Device", "D2R": "Device to Reader",
    "SCS": "Subcarrier Spacing",
    "GNSS": "Global Navigation Satellite System",
    "mTRP": "Multi Transmission Reception Point",
    # Tier 1: 핵심 L1/RAN1 용어 (TS 38.211/212/213/214)
    "PRACH": "Physical Random Access Channel",
    "PBCH": "Physical Broadcast Channel",
    "PRB": "Physical Resource Block",
    "TBS": "Transport Block Size",
    "MCS": "Modulation and Coding Scheme",
    "RE": "Resource Element",
    "RB": "Resource Block",
    "CRC": "Cyclic Redundancy Check",
    "FEC": "Forward Error Correction",
    "LDPC": "Low Density Parity Check",
    "TRS": "Tracking Reference Signal",
    "RSRP": "Reference Signal Received Power",
    "RSRQ": "Reference Signal Received Quality",
    "SINR": "Signal to Interference plus Noise Ratio",
    "RAR": "Random Access Response",
    "CBRA": "Contention Based Random Access",
    "CFRA": "Contention Free Random Access",
    "UCI": "Uplink Control Information",
    "RRC": "Radio Resource Control",
    "PAPR": "Peak to Average Power Ratio",
    "FDM": "Frequency Division Multiplexing",
    "TDM": "Time Division Multiplexing",
    "CP": "Cyclic Prefix",
    # Tier 2: 빈출 RAN1 용어
    "SPS": "Semi Persistent Scheduling",
    "C-DRX": "Connected Mode Discontinuous Reception",
    "DRX": "Discontinuous Reception",
    "TRP": "Transmitting and Receiving Point",
    "NR-NTN": "New Radio Non-Terrestrial Network",
    "RTT": "Round Trip Time",
    "NLOS": "Non Line of Sight",
    "LOS": "Line of Sight",
    "TP": "Text Proposal",
    # Tier 3: 신호처리/RF 용어
    "CFO": "Carrier Frequency Offset",
    "SFO": "Sampling Frequency Offset",
    "LLS": "Link Level Simulation",
    "SLS": "System Level Simulation",
    # Tier 4: RAN1#122/122b 환각 로그에서 확인된 정당한 3GPP 약어
    "SP": "Semi-Persistent",
    "BLER": "Block Error Rate",
    "TA": "Timing Advance",
    "RS": "Reference Signal",
    "CA": "Carrier Aggregation",
    "HO": "Handover",
    "CDM": "Code Division Multiplexing",
    "IE": "Information Element",
    "OCC": "Orthogonal Cover Code",
    "RV": "Redundancy Version",
    "RA": "Resource Allocation",
    "BFR": "Beam Failure Recovery",
    "NZP": "Non Zero Power",
    "SR": "Scheduling Request",
    "SS": "Search Space",
    "BD": "Blind Decoding",
    "BS": "Base Station",
    "UL": "Uplink",
    "DL": "Downlink",
    "SCell": "Secondary Cell",
    "PFL": "Positioning Frequency Layer",
    "LMF": "Location Management Function",
    "SBFD": "Sub-Band Full Duplex",
    "TBoMS": "Transport Block over Multiple Slots",
    "CJT": "Coherent Joint Transmission",
    "CMR": "Channel Measurement Resource",
    "DSS": "Dynamic Spectrum Sharing",
    "DC": "Dual Connectivity",
    "TN": "Terrestrial Network",
    "EE": "Energy Efficiency",
    "CNR": "Carrier to Noise Ratio",
    "LRR": "Link Recovery Request",
    "ADC": "Analog to Digital Converter",
    "MCH": "Multicast Channel",
    "PMCH": "Physical Multicast Channel",
    "MCCH": "Multicast Control Channel",
    "MSI": "MBMS Scheduling Information",
    "SIP": "Start Indication Pattern",
    "PDB": "Packet Delay Budget",
    "DO": "Device Originated",
    "AV": "Aerial Vehicle",
    "TDL": "Tapped Delay Line",
    "AS": "Access Stratum",
    "IDLE": "RRC Idle State",
    # Tier 5: LLM 환각 로그에서 추가 확인된 정당한 3GPP 약어
    "PRS": "Positioning Reference Signal",
    "SFN": "Single Frequency Network",
    "CORESET": "Control Resource Set",
    "RedCap": "Reduced Capability",
    "LP-WUS": "Low Power Wake-Up Signal",
    "CLI": "Cross-Link Interference",
    "RRM": "Radio Resource Management",
    "NCR": "Network Controlled Repeater",
    "PCell": "Primary Cell",
    "SpCell": "Special Cell",
    "PSCell": "Primary Secondary Cell",
    "MTCH": "Multicast Traffic Channel",
    "PTP": "Point To Point",
    "PTM": "Point To Multipoint",
    "RSTD": "Reference Signal Time Difference",
    "PCI": "Physical Cell ID",
    "ARFCN": "Absolute Radio Frequency Channel Number",
    "DFT": "Discrete Fourier Transform",
    "DFT-s-OFDM": "DFT-spread-OFDM",
    "L1": "Layer 1 (Physical Layer)",
    "L2": "Layer 2 (Data Link Layer)",
    "MAC": "Medium Access Control",
    "RLC": "Radio Link Control",
    "PDCP": "Packet Data Convergence Protocol",
    "SDAP": "Service Data Adaptation Protocol",
    "BWP": "Bandwidth Part",
    "CG": "Configured Grant",
    "SRI": "SRS Resource Indicator",
    "SFI": "Slot Format Indicator",
    "TPMI": "Transmitted Precoding Matrix Indicator",
    "RBG": "Resource Block Group",
    "SCH": "Shared Channel",
    "RNTI": "Radio Network Temporary Identifier",
    "CSIRS": "CSI Reference Signal",
    "CSI-RS": "CSI Reference Signal",
    "TB": "Transport Block",
    "LBRM": "Limited Buffer Rate Matching",
    "CBG": "Code Block Group",
    "AGC": "Automatic Gain Control",
    "RF": "Radio Frequency",
    "RU": "Resource Unit",
    "SIB": "System Information Block",
    "MIB": "Master Information Block",
    "BWP": "Bandwidth Part",
    "HAPS": "High Altitude Platform Station",
    "LEO": "Low Earth Orbit",
    "GEO": "Geostationary Earth Orbit",
    "MEO": "Medium Earth Orbit",
    "PPP": "Precise Point Positioning",
    "GNBID": "gNB Identifier",
    "MBMS": "Multimedia Broadcast Multicast Service",
    "MBS": "Multicast Broadcast Services",
    "SC-FDMA": "Single Carrier FDMA",
    "RACH": "Random Access Channel",
    "MSG": "Message",
    "Msg1": "RACH Message 1 (Preamble)",
    "Msg3": "RACH Message 3",
    "MsgA": "2-step RACH Message A",
    "SL": "Sidelink",
    "V2X": "Vehicle to Everything",
    "PC5": "ProSe Communication Interface 5",
    "NF": "Noise Figure",
    "SNR": "Signal to Noise Ratio",
    "TA": "Timing Advance",
    "FR1": "Frequency Range 1 (sub-6 GHz)",
    "FR2": "Frequency Range 2 (mmWave)",
    "SUL": "Supplementary Uplink",
    "SDL": "Supplementary Downlink",
    "NCD-SSB": "Non-Cell-Defining SSB",
    "CCA": "Clear Channel Assessment",
    "LBT": "Listen Before Talk",
    "NR-U": "NR Unlicensed",
    "Rel-15": "Release 15", "Rel-16": "Release 16",
    "Rel-17": "Release 17", "Rel-18": "Release 18",
    "Rel-19": "Release 19", "Rel-20": "Release 20",
    # Tier 6: LLM 환각 로그 실측 누락 (CRITICAL→0 목표)
    "RO": "Random Access Occasion",
    "RPFS": "Repetition Pattern Frequency Shift",
    "SNS": "Spatial Non-Stationarity",
    "CB": "Code Block",
    "LTM": "L1/L2-Triggered Mobility",
    "NES": "Network Energy Savings",
    "PHR": "Power Headroom Report",
    "WUR": "Wake-Up Receiver",
    "BB": "Baseband",
    "PF": "Partial Frequency",
    "QoS": "Quality of Service",
    "KPI": "Key Performance Indicator",
    "OOK": "On-Off Keying",
    "ED": "Energy Detection",
    "IF-ED": "IF Envelope Detection",
    "R-TAS": "Reader Timing Acquisition Signal",
    "OD-SSB": "On-Demand SSB",
    "RAN1": "Radio Access Network WG1",
    "RAN2": "Radio Access Network WG2",
    "RAN4": "Radio Access Network WG4",
    "RSCPD": "Reference Signal Code Power Difference",
    "FR2-NTN": "FR2 Non-Terrestrial Network",
    "XR": "Extended Reality",
    "MSI": "MBMS Scheduling Information",
    "TEI": "Technical Error/Enhancement Item",
}

# 약어 검사용 정규식 패턴
_ACRONYM_EN_RE = _re_module.compile(
    r'([A-Z][A-Za-z0-9/\-]{1,15})\s*\(([A-Z][A-Za-z\s\-,]{5,80})\)'
)
_ACRONYM_KR_RE = _re_module.compile(
    r'([A-Z][A-Za-z0-9/\-]{1,15})\s*\(([가-힣][가-힣\s]{2,40})\)'
)

# 수식 아티팩트 패턴: _()^(), _()_()^(), 빈 첨자
_FORMULA_ARTIFACT_RE = _re_module.compile(
    r'[_^]\(\s*\)(?:[_^]\(\s*\))*'
)

# 비경어 종결 패턴
_INFORMAL_ENDING_RE = _re_module.compile(
    r'(?<=[가-힣])(?:한다|된다|있다|없다|이다|하였다|되었다|하겠다|였다)[.。]'
)

# LLM 실패 응답 패턴
_LLM_FAILURE_PREFIXES = ("(LLM 호출 실패:", "(LLM 합성 비활성화:")


def _build_acronym_dict(data):
    """3가지 소스에서 약어→풀네임 매핑 구축.
    소스 1: 하드코딩 (최우선, override 불가)
    소스 2: Resolution 원문에서 ACRONYM(Full Name) 패턴 추출
    소스 3: 이 회의를 연 WG 의 domain_synonyms.json 대문자 키
    """
    acr_dict = dict(_HARDCODED_ACRONYMS)

    # 소스 2: 원문에서 추출 (searchContent 사용 — LaTeX 미포함)
    all_resolutions = (
        data.get("agreements", []) +
        data.get("conclusions", []) +
        data.get("workingAssumptions", [])
    )
    for res in all_resolutions:
        text = res.get("searchContent") or res.get("content") or ""
        for m in _ACRONYM_EN_RE.finditer(text):
            acronym, fullname = m.group(1), m.group(2).strip()
            if _re_module.match(r'^(AGR|CON|WA|DOC)-', acronym):
                continue
            if acronym not in acr_dict:
                acr_dict[acronym] = fullname

    # 소스 3: 보고서 데이터의 WG에 해당하는 domain_synonyms.json.
    # 대문자 키를 추가하며, 풀네임이 없는 항목은 약어 자체를 유지한다.
    try:
        wg = data.get("info", {}).get("workingGroup") or "RAN1"
        syn_path = axis.tree_path("ontology_config", wg=wg) / "domain_synonyms.json"
        if syn_path.exists():
            with open(syn_path, encoding="utf-8") as f:
                syn_data = json.load(f)
            for key, val in syn_data.get("synonyms", {}).items():
                if key.isupper() and key not in acr_dict and isinstance(val, dict):
                    acr_dict[key] = key  # 풀네임 미지 → 키=키
    except Exception:
        pass

    return acr_dict


def _normalize_expansion(s: str) -> str:
    """약어 확장 비교용 정규화: 하이픈→공백, 소문자, 다중공백 정리"""
    return _re_module.sub(r'\s+', ' ', s.lower().replace('-', ' ')).strip()


def _check_acronym_hallucination(text, acronym_dict):
    """약어 환각 검사 + 자동 수정.
    영문 확장: 사전 대조 후 불일치 시 교체
    한국어 확장: 미지 약어만 확장 제거
    """
    findings = []
    fixed = text

    # Pass 1: 영문 확장 검사
    for m in list(_ACRONYM_EN_RE.finditer(fixed)):
        acronym = m.group(1)
        expansion = m.group(2).strip()
        if _re_module.match(r'^(AGR|CON|WA|DOC)-', acronym):
            continue

        if acronym in {"AI", "SFN"}:
            continue  # Polysemous terms require clause context, not a global rewrite.
        known = acronym_dict.get(acronym)
        if known is None:
            # 미지 약어 → 확장 제거 (약어만 남김)
            old = m.group(0)
            findings.append(Finding(
                severity=Severity.CRITICAL,
                check_type="약어 환각",
                message=f"미지 약어 확장 제거: {old} → {acronym}",
                line_hint=fixed[max(0, m.start() - 20):m.end() + 20],
                auto_fixed=True,
            ))
            fixed = fixed.replace(old, acronym, 1)
        elif known != acronym:
            # 사전에 풀네임 있음 → 확장과 대조 (하이픈/대소문자 정규화)
            if _normalize_expansion(expansion) != _normalize_expansion(known):
                old = m.group(0)
                new_text = f"{acronym}({known})"
                findings.append(Finding(
                    severity=Severity.CRITICAL,
                    check_type="약어 환각",
                    message=f"오류 풀네임 교체: {old} → {new_text}",
                    line_hint=fixed[max(0, m.start() - 20):m.end() + 20],
                    auto_fixed=True,
                ))
                fixed = fixed.replace(old, new_text, 1)

    # Pass 2: 한국어 확장 검사
    for m in list(_ACRONYM_KR_RE.finditer(fixed)):
        acronym = m.group(1)
        if _re_module.match(r'^(AGR|CON|WA|DOC)-', acronym):
            continue
        if acronym in {"AI", "SFN"}:
            continue  # Polysemous terms require clause context, not a global rewrite.
        known = acronym_dict.get(acronym)
        if known is None:
            # 미지 약어 → 한국어 확장 제거
            old = m.group(0)
            findings.append(Finding(
                severity=Severity.CRITICAL,
                check_type="약어 환각",
                message=f"미지 약어 한국어 확장 제거: {old} → {acronym}",
                line_hint=fixed[max(0, m.start() - 20):m.end() + 20],
                auto_fixed=True,
            ))
            fixed = fixed.replace(old, acronym, 1)
        # 사전에 있는 약어의 한국어 확장 → 유효한 번역으로 간주, 스킵

    return findings, fixed


def _check_formula_artifacts(text):
    """수식 아티팩트 검사 + 자동 제거.
    _()^(), _()_()^() 등 빈 첨자 패턴 제거.
    """
    findings = []
    matches = list(_FORMULA_ARTIFACT_RE.finditer(text))
    if not matches:
        return findings, text

    fixed = text
    for m in reversed(matches):  # 뒤에서부터 제거하여 인덱스 보존
        findings.append(Finding(
            severity=Severity.MAJOR,
            check_type="수식 아티팩트",
            message=f"빈 첨자 제거: '{m.group()}'",
            line_hint=fixed[max(0, m.start() - 15):m.end() + 15],
            auto_fixed=True,
        ))
    fixed = _FORMULA_ARTIFACT_RE.sub('', fixed)
    # 연속 공백 정리
    fixed = _re_module.sub(r'  +', ' ', fixed)
    return findings, fixed


def _check_formality_mixing(text):
    """비경어 종결 검사 (경고만, 자동 수정 안 함)."""
    findings = []
    for m in _INFORMAL_ENDING_RE.finditer(text):
        findings.append(Finding(
            severity=Severity.MINOR,
            check_type="경어체 혼용",
            message=f"비경어 종결 감지: '...{m.group()}'",
            line_hint=text[max(0, m.start() - 15):m.end() + 5],
            auto_fixed=False,
        ))
    return findings


def _check_numerical_accuracy(text, context_type, ground_truth):
    """수치 정확도 검사 (경고만, 자동 수정 안 함).
    context_type별 다른 검증 수행.
    """
    findings = []

    if context_type == "executive":
        # "Agreement N건", "Conclusion N건" 등 글로벌 수치 대조
        checks = [
            (r'Agreement\s*(\d[\d,]*)\s*건', 'agr_cnt', 'Agreement'),
            (r'Conclusion\s*(\d[\d,]*)\s*건', 'con_cnt', 'Conclusion'),
            (r'Working\s*Assumption\s*(\d[\d,]*)\s*건', 'wa_cnt', 'WA'),
            (r'FFS\s*(\d[\d,]*)\s*건', 'ffs_cnt', 'FFS'),
            (r'Tdoc\s*(\d[\d,]*)\s*건', 'tdoc_total', 'Tdoc'),
        ]
        for pattern, key, label in checks:
            for m in _re_module.finditer(pattern, text, _re_module.IGNORECASE):
                if key in ground_truth:
                    mentioned = int(m.group(1).replace(',', ''))
                    actual = ground_truth[key]
                    if mentioned != actual:
                        findings.append(Finding(
                            severity=Severity.CRITICAL,
                            check_type="수치 모순",
                            message=f"{label} 수치 불일치: LLM '{mentioned}건' vs 실제 {actual}건",
                            line_hint=text[max(0, m.start() - 30):m.end() + 30],
                            auto_fixed=False,
                        ))

    elif context_type == "competitor":
        # FL/Moderator 활동이 있는 회사를 "없음"으로 서술하는지 검사
        mod_data = ground_truth.get("mod_data", {})
        for company, cnt in mod_data.items():
            if cnt > 0:
                pattern = _re_module.compile(
                    rf'{_re_module.escape(company)}[^.]*?(?:없었|없음|활동\s*없|담당하지)',
                    _re_module.DOTALL,
                )
                m = pattern.search(text)
                if m:
                    findings.append(Finding(
                        severity=Severity.CRITICAL,
                        check_type="수치 모순",
                        message=f"{company} FL/Moderator '없음' 주장 vs 실제 {cnt}건",
                        line_hint=text[max(0, m.start() - 10):m.end() + 10],
                        auto_fixed=False,
                    ))

    elif context_type == "domain_synthesis":
        # 인용된 Resolution ID가 해당 도메인 데이터에 있는지
        valid_ids = ground_truth.get("resolution_ids", set())
        mentioned_ids = set(_re_module.findall(
            r'((?:AGR|CON|WA)-[\w.#]+-[\d.]+-\d+|DOC-[A-Za-z0-9-]+-R[1-5]-\d{6,8}-(?:b\d+|t\d+-r\d+))', text
        ))
        for mid in mentioned_ids:
            if mid not in valid_ids:
                findings.append(Finding(
                    severity=Severity.MINOR,
                    check_type="수치 모순",
                    message=f"도메인 외 Resolution ID 인용: {mid}",
                    line_hint=mid,
                    auto_fixed=False,
                ))

    elif context_type == "strategy":
        # Spec 영향 수치 대조
        spec_data = ground_truth.get("spec_mentions", {})
        for spec, info in spec_data.items():
            pattern = _re_module.compile(
                rf'(?:TS\s*)?{_re_module.escape(spec)}[^.]*?(\d+)\s*건'
            )
            m = pattern.search(text)
            if m:
                mentioned = int(m.group(1))
                actual = info["count"]
                if mentioned != actual:
                    findings.append(Finding(
                        severity=Severity.CRITICAL,
                        check_type="수치 모순",
                        message=f"TS {spec} 언급 건수 불일치: LLM '{mentioned}건' vs 실제 {actual}건",
                        line_hint=text[max(0, m.start() - 20):m.end() + 20],
                        auto_fixed=False,
                    ))

    return findings


def validate_llm_output(text, context_type, ground_truth, acronym_dict):
    """LLM 출력 per-call 검사 오케스트레이터.
    4가지 검사를 순차 적용, 자동 수정 가능한 항목은 적용 후 반환.
    """
    # LLM 실패 응답은 검사 건너뜀
    if text.startswith(_LLM_FAILURE_PREFIXES):
        return ValidationResult(findings=[], fixed_text=text)

    all_findings = []
    fixed = text

    # 1) 약어 환각 (CRITICAL, 자동 수정)
    acr_findings, fixed = _check_acronym_hallucination(fixed, acronym_dict)
    all_findings.extend(acr_findings)

    # 2) 수치 정확도 (CRITICAL, 경고만)
    num_findings = _check_numerical_accuracy(fixed, context_type, ground_truth)
    all_findings.extend(num_findings)

    # 3) 수식 아티팩트 (MAJOR, 자동 수정)
    form_findings, fixed = _check_formula_artifacts(fixed)
    all_findings.extend(form_findings)

    # 4) 경어체 혼용 (MINOR, 경고만)
    mix_findings = _check_formality_mixing(fixed)
    all_findings.extend(mix_findings)

    return ValidationResult(findings=all_findings, fixed_text=fixed)


def validate_final_report(report_text, data, acronym_dict):
    """보고서 조립 후 최종 검사.
    - 수식 아티팩트 (전체): 자동 수정
    - 잔여 LaTeX (LLM 섹션): 경고
    - 약어 일관성 (LLM 섹션): 경고
    - 헤딩 구조 (도메인 섹션): 경고
    """
    findings = []
    fixed = report_text

    # 1) 수식 아티팩트 최종 sweep (부록 포함 전체)
    art_findings, fixed = _check_formula_artifacts(fixed)
    for f in art_findings:
        f.check_type = "수식 아티팩트 (최종)"
    findings.extend(art_findings)

    # 2) 잔여 LaTeX 경고 — LLM 섹션 영역만 (## 1. 개요 ~ ## 부록 A 사이)
    llm_start = fixed.find("## 1. 개요")
    llm_end = fixed.find("## 부록 A:")
    if llm_start != -1 and llm_end != -1:
        llm_section = fixed[llm_start:llm_end]
        latex_remnants = _re_module.findall(r'\$[^$]{2,60}\$', llm_section)
        for remnant in latex_remnants:
            findings.append(Finding(
                severity=Severity.MAJOR,
                check_type="잔여 LaTeX",
                message=f"LLM 섹션에 LaTeX 잔존: {remnant[:50]}",
                line_hint=remnant[:60],
                auto_fixed=False,
            ))

    # 3) 약어 일관성 — 동일 약어가 다른 풀네임으로 사용
    if llm_start != -1 and llm_end != -1:
        llm_section = fixed[llm_start:llm_end]
        seen_expansions = {}  # acronym → first expansion
        for m in _ACRONYM_EN_RE.finditer(llm_section):
            acronym = m.group(1)
            expansion = m.group(2).strip()
            if _re_module.match(r'^(AGR|CON|WA|DOC)-', acronym):
                continue
            if acronym in seen_expansions:
                if seen_expansions[acronym].lower() != expansion.lower():
                    findings.append(Finding(
                        severity=Severity.MAJOR,
                        check_type="약어 불일치",
                        message=f"{acronym}: '{seen_expansions[acronym]}' vs '{expansion}'",
                        line_hint=m.group(0),
                        auto_fixed=False,
                    ))
            else:
                seen_expansions[acronym] = expansion

    # 4) 헤딩 구조 — 도메인 섹션(### 3.N) 안에 ## 또는 ### 잔존
    domain_start = fixed.find("## 3. 기술 주제별 상세 분석")
    domain_end = fixed.find("## 4. 회사 동향 분석")
    if domain_start != -1 and domain_end != -1:
        domain_section = fixed[domain_start:domain_end]
        # ### 3.N은 정상이므로 제외
        for heading_text in _re_module.findall(r'^(##\s+(?!3\.).+)$', domain_section, _re_module.MULTILINE):
            findings.append(Finding(
                severity=Severity.MINOR,
                check_type="헤딩 구조",
                message=f"도메인 섹션 내 부적절 헤딩: {heading_text[:50]}",
                line_hint=heading_text[:60],
                auto_fixed=False,
            ))

    return fixed, findings


def _print_validation_summary(findings):
    """환각 검사 결과 콘솔 출력."""
    if not findings:
        print("  → 자동 검사: 발견 항목 0건")
        return

    print("\n=== 환각 검사 결과 ===")
    counts = {s: 0 for s in Severity}
    auto_fixed_count = 0

    for f in findings:
        severity_str = f.severity.value
        fix_str = " → 자동 수정" if f.auto_fixed else ""
        print(f"  [{severity_str}] {f.check_type}: {f.message}{fix_str}")
        counts[f.severity] += 1
        if f.auto_fixed:
            auto_fixed_count += 1

    summary_parts = []
    for sev in Severity:
        if counts[sev] > 0:
            summary_parts.append(f"{sev.value} {counts[sev]}")
    print(f"  총 {', '.join(summary_parts)} — 자동 수정 {auto_fixed_count}건")


# ═══════════════════════════════════════════════════════════════
#  6. 메인
# ═══════════════════════════════════════════════════════════════

def main(argv=None):
    parser = argparse.ArgumentParser(description="3GPP 미팅 기술 분석 보고서 생성기 v3.10")
    parser.add_argument("meeting", help="미팅 번호 (예: RAN1#122)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--no-llm", action="store_true", help="LLM 분석 없이 데이터만")
    modes.add_argument("--analysis-json", help="원본 파일의 SHA256을 확인한 저장 분석으로 보고서 재생성 (DB·LLM 호출 0)")
    parser.add_argument(
        "--output-dir",
        default=None,
        help="보고서 출력 디렉토리",
    )
    args = parser.parse_args(argv)
    output_dir = Path(args.output_dir) if args.output_dir else _project_root / "logs" / "capability" / "answer" / "reports"
    bindings = {}
    saved_analysis = None
    if args.analysis_json:
        if not args.output_dir or output_dir.exists():
            parser.error("--analysis-json 사용 시 --output-dir로 새로 만들 디렉터리를 지정해야 합니다")
        try:
            data, saved_analysis, bindings = _read_saved_analysis(args.analysis_json, args.meeting)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            parser.error(str(exc))
        print("[MODE] 저장 분석으로 보고서 재생성: 저장된 원본 데이터 사용, DB 재조회 0, 승인 CLI 호출 0")
        print(f"[1/5] 원본 데이터 SHA256 검증 완료: {saved_analysis['source_data_sha256']}")
    else:
        output_dir.mkdir(parents=True, exist_ok=True)

        # 1. 정상 모드는 기존 원본 자료 추출과 호출 경로를 유지한다.
        print(f"[1/5] {args.meeting} 데이터 추출 중...")
        data = extract_all(args.meeting)
        if not data:
            sys.exit(1)

    print(f"  → Agreement {len(data['agreements'])}건, "
          f"Conclusion {len(data['conclusions'])}건, "
          f"WA {len(data['workingAssumptions'])}건, "
          f"참조Tdoc {len(data['referencedTdocs'])}건")

    # 약어 사전 구축 (LLM 모드 여부와 무관하게 구축)
    acronym_dict = _build_acronym_dict(data)
    print(f"  → 약어 사전: {len(acronym_dict)}개 항목")

    # 2. 도메인별 LLM 합성
    domain_syntheses = {}
    llm_sections = None
    all_findings = []

    if saved_analysis is not None:
        print("[2/5] 저장된 도메인 분석에 생성 시와 같은 항목별 검사 적용 중...")
        domain_syntheses, llm_sections, all_findings = _validate_saved_analysis(data, saved_analysis, acronym_dict)
        print("[3/5] 저장된 executive·competitor·strategy 검사 완료 (새 LLM 호출 0)")
    elif not args.no_llm:
        print(f"[2/5] 도메인별 LLM 한국어 합성 중...")
        domain_syntheses, ds_findings = generate_domain_syntheses(data, acronym_dict)
        all_findings.extend(ds_findings)

        # 3. LLM 분석 섹션 (Executive, 경쟁사, 전략)
        print(f"[3/5] LLM 분석 섹션 생성 중 (3회 호출)...")
        llm_sections, ls_findings = generate_llm_sections(data, acronym_dict)
        all_findings.extend(ls_findings)
    else:
        print(f"[2/5] LLM 분석 생략 (--no-llm)")
        print(f"[3/5] LLM 분석 생략 (--no-llm)")

    # 4. 보고서 조합
    print(f"[4/5] 보고서 생성 중...")
    report = build_report(data, domain_syntheses, llm_sections, acronym_dict)
    if saved_analysis is not None:
        title, rest = report.split("\n", 1)
        report = (title + "\n\n> **작성 모드**: 저장한 원본 자료 스냅샷과 분석 입력으로 다시 생성 "
                  "(DB 재조회 0, 신규 LLM 호출 0).\n" + rest)

    # 5. 환각 검사 (최종 sweep)
    if not args.no_llm:
        print(f"[5/5] 환각 검사 (최종 sweep)...")
        report, final_findings = validate_final_report(report, data, acronym_dict)
        all_findings.extend(final_findings)
        _print_validation_summary(all_findings)
    else:
        print(f"[5/5] 환각 검사 생략 (--no-llm)")

    # 파일 저장 (validate_final_report의 자동 수정이 반영된 report 사용)
    safe_name = _re_module.sub(r"[^A-Za-z0-9_.-]", "_", args.meeting)
    filename = f"meeting_report_{safe_name}.md"
    filepath = output_dir / filename

    if saved_analysis is not None:
        if any(hashlib.sha256(path.read_bytes()).hexdigest() != digest for path, digest in bindings.items()):
            raise ValueError("재렌더 중 분석 또는 원본 데이터가 변경됐습니다")
        output_dir.mkdir(parents=True, exist_ok=False)
    elif not args.no_llm:
        saved = _save_analysis_inputs(output_dir, args.meeting, data, domain_syntheses, llm_sections)
        print(f"  → 재사용할 분석 입력 저장: {saved}")

    write_text_atomic(filepath, report, overwrite=saved_analysis is None)

    if saved_analysis is not None:
        provenance = {"mode": "saved_analysis_rerender", "meeting": args.meeting,
                      "database_queries": 0, "approved_cli_calls": 0,
                      "per_call_validations": len(domain_syntheses) + 3,
                      "inputs": {str(path.relative_to(_project_root.resolve())): digest for path, digest in bindings.items()},
                      "generator_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                      "report_sha256": hashlib.sha256(filepath.read_bytes()).hexdigest()}
        write_text_atomic(output_dir / "render_provenance.json",
                          json.dumps(provenance, ensure_ascii=False, indent=2) + "\n",
                          overwrite=False)

    print(f"[DONE] 보고서 생성 완료: {filepath}")
    print(f"  → 파일 크기: {os.path.getsize(filepath):,} bytes")


if __name__ == "__main__":
    main()
