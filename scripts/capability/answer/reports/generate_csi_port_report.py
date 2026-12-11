#!/usr/bin/env python3
"""
Rel.19 CSI Port 구현 방향 종합 분석 보고서 생성기

데이터 조회 대상 (KG와 VDB 4개 컬렉션; VDB 조회는 옵션으로 생략 가능):
  - Neo4j KG: Agreement, Conclusion, WorkingAssumption, TDoc 메타, CR, Section, TR
  - Qdrant tdoc_chunks (Phase-6): TDoc 원문 시맨틱 검색
  - Qdrant ts_sections (Phase-7): TS 38.214 등 현행 Spec 조문
  - Qdrant cr_chunks  (Phase-8): CR 변경 본문
  - Qdrant tr_sections (Phase-9): TR 연구 내용

보고서 구조 (의사결정 문서, 인사이트 먼저 + 최신성/확정도 라벨):
  §0 임원 요약 (1페이지: 핵심결론 TOP 5 + 확정도 매트릭스)
  §1 구현 시사점 & 권고 (최신성+확정도 라벨 부착)
  §2 표준화 결정사항 요약 (확정률 + 시간 수렴 흐름)
  §3 기술 상세: 코드북 & 보고 메커니즘
  §4 Spec 변경 이력 (CR)
  §5 TR 연구의 구현 시사점 (Agreement 연결)
  §6 구현 로드맵 (WBS + 게이트 조건 + 액션 아이템)
  부록 A: Agreement 전체 목록
  부록 B: CR 변경 상세
  부록 C: TS 조문 원문
  부록 D: CR 변경 본문
  부록 E: TR 원문 발췌
  부록 F: TDoc 원문 발췌
  부록 G: Conclusion/WA 전체 목록

Usage:
    python3 generate_csi_port_report.py
    python3 generate_csi_port_report.py --no-llm
    python3 generate_csi_port_report.py --no-vectordb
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
from report_text import strip_math_markup

# 공통 모듈 경로
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents
                       if (p / ".git").exists()) / "scripts" / "common"
sys.path.insert(0, str(_SCRIPTS_COMMON))
sys.path.insert(0, str(_SCRIPTS_COMMON / "common"))
import axis  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
from common.embedding_registry import embed_query_local  # noqa: E402

from neo4j import GraphDatabase
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

# 자격증명은 common.credentials에서 읽는다.
# 접속 코드에는 평문 기본값을 추가하지 않는다.
from common import credentials  # noqa: E402

# ── 프로젝트 설정 ─────────────────────────────────────────
PROJECT_ROOT = axis.PROJECT_ROOT
load_dotenv(PROJECT_ROOT / ".env")

#: RAN1 접속 URI는 axis 레지스트리에서 조회한다.
#: 포트 번호를 별도로 고정하면 설정 변경 후 다른 WG 인스턴스에 접속할 수 있다.
WG = "RAN1"
NEO4J_URI = axis.bolt_uri(WG)
NEO4J_AUTH = credentials.neo4j_auth()

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "logs" / "capability" / "answer" / "reports"

# ═══════════════════════════════════════════════════════════════
#  CSI Port 관련 검색 패턴
# ═══════════════════════════════════════════════════════════════

# Neo4j regex: CSI port 관련 Agreement/Conclusion 매칭
CSI_PORT_REGEX = (
    r'(?i).*(128|64|48)[-\s]*(CSI[-\s]?RS)?\s*port.*'
    r'|.*port.*(128|64|48).*'
    r'|.*CSI[-\s]?RS.*port.*'
    r'|.*Type[-\s]?(I|II).*codebook.*'
    r'|.*CRI[-\s]based.*CSI.*'
    r'|.*codebook.*refin.*'
    r'|.*CSI.*overhead.*'
)

# VectorDB 시맨틱 검색 쿼리
VDB_QUERIES = {
    "codebook_type1": "CSI-RS port Type-I codebook SP MP 128-port 64-port precoding refinement",
    "codebook_type2": "Type-II codebook Doppler CSI feedback overhead CRI reporting 128 port",
    "cri_reporting": "CRI based CSI reporting PUCCH multiplexing resource indicator overhead",
    "port_config": "CSI-RS port configuration 48 64 128 antenna port mapping resource",
    "implementation": "CSI port implementation complexity modem codebook UE capability",
}

# TS 38.214 CSI 관련 섹션 키워드
TS_CSI_QUERIES = [
    "CSI reporting codebook Type-I Type-II configuration",
    "CSI-RS resource configuration port mapping antenna",
    "PMI codebook selection CRI CSI-RS 128 port",
]

# CR 변경 관련 검색 쿼리
CR_QUERIES = [
    "CSI port codebook Type-I Type-II refinement change",
    "CRI based CSI reporting overhead port extension",
]

# TR 연구 관련 검색 쿼리
TR_QUERIES = [
    "CSI codebook MIMO evaluation port extension performance",
    "MIMO enhancement CSI feedback overhead codebook comparison",
]


# ═══════════════════════════════════════════════════════════════
#  VectorDB 클라이언트 (generate_trend_report.py 패턴 재사용)
# ═══════════════════════════════════════════════════════════════

# 수집기(collect_vdb_data)가 돌려주는 키이자 Qdrant 컬렉션 이름. 수집 · 프롬프트 · 부록이 모두 이 상수로 같은 키를 쓴다.
VDB_KEY_TDOC = "ran1_tdoc_chunks"
VDB_KEY_TS = "ran1_ts_sections"
VDB_KEY_CR = "ran1_cr_chunks"
VDB_KEY_TR = "ran1_tr_sections"


class VectorDBClient:
    """Qdrant 검색 클라이언트. 연결·임베딩·조회 실패를 호출자에게 전달한다."""

    COLLECTIONS = {
        VDB_KEY_TDOC: {"text_key": "content", "phase": 6},
        VDB_KEY_TS:   {"text_key": "text", "phase": 7},
        VDB_KEY_CR:   {"text_key": "text", "phase": 8},
        VDB_KEY_TR:   {"text_key": "text", "phase": 9},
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
            print("  ✅ VectorDB 연결 성공")
        except BaseException:
            if self.client is not None:
                self.client.close()
                self.client = None
            self.available = False
            raise

    def _embed(self, collection: str, text: str) -> list:
        """대상 컬렉션에 등록된 인코더로 질의를 임베딩한다.

        입력 길이 제한은 embed_query_local이 해당 인코더의 토크나이저로 적용한다.
        """
        return embed_query_local(collection, text)

    def search(self, collection: str, query: str,
               limit: int = 5, score_threshold: float = 0.25,
               filters: dict | None = None) -> list[dict]:
        if not self.available:
            raise RuntimeError("VectorDB 연결이 닫혀 있습니다.")
        if collection not in self.COLLECTIONS:
            raise ValueError(f"지원하지 않는 컬렉션: {collection}")
        query_vector = self._embed(collection, query)
        conditions = [
            FieldCondition(key=k, match=MatchValue(value=v))
            for k, v in (filters or {}).items()
        ]
        latest_layer = collection.endswith(("_ts_sections", "_tr_sections"))
        # 현행 TS/TR 조회에서는 별도로 적재한 과거 release 포인트를 제외한다.
        qdrant_filter = Filter(
            must=conditions or None,
            must_not=[FieldCondition(key="releaseAware", match=MatchValue(value=True))]
            if latest_layer else None,
        ) if conditions or latest_layer else None
        results = self.client.query_points(
            collection_name=collection,
            query=query_vector,
            limit=limit,
            query_filter=qdrant_filter,
            score_threshold=score_threshold,
        )
        text_key = self.COLLECTIONS[collection]["text_key"]
        return [{
            "text": r.payload.get(text_key, "")[:1200],
            "score": r.score,
            "metadata": {k: v for k, v in r.payload.items()
                         if k not in (text_key, "embedding")},
        } for r in results.points]


# specNumber 를 가진 결과의 출처 태그는 라벨 문구가 아니라 어느 컬렉션에서 왔는지로 정한다.
_SPEC_TAG_BY_COLLECTION = {VDB_KEY_TS: "TS", VDB_KEY_CR: "CR"}


def _format_vdb_results(results: list[dict], label: str, max_chars: int = 3000, *, collection: str) -> str:
    """VectorDB 검색 결과를 LLM 프롬프트/부록용 텍스트로 포맷. `collection` 은 결과를 가져온 컬렉션 키다."""
    if not results:
        return ""
    lines = [f"### {label}"]
    budget = max_chars
    for r in results:
        r["_source_collection"] = collection
        meta = r.get("metadata", {})
        section = meta.get("sectionNumber", meta.get("sectionTitle", ""))
        # 출처 태그: 컬렉션 종류에 따라 메타데이터 키가 다름
        if meta.get("trNumber"):
            # Phase-9 TR 컬렉션: trNumber 키 사용
            source = meta["trNumber"]
            src_tag = f"[VDB-TR:{source}-{section}]" if section else f"[VDB-TR:{source}]"
        elif meta.get("specNumber"):
            source = meta["specNumber"]
            coll_tag = _SPEC_TAG_BY_COLLECTION.get(collection, "")
            if not coll_tag:
                raise ValueError(f"specNumber 결과의 출처 태그를 정할 수 없는 컬렉션: {collection!r}")
            src_tag = f"[VDB-{coll_tag}:{source}-{section}]" if section else f"[VDB-{coll_tag}:{source}]"
        elif meta.get("tdocNumber"):
            source = meta["tdocNumber"]
            src_tag = f"[VDB-TDoc:{source}]"
        elif meta.get("crId"):
            source = meta["crId"]
            src_tag = f"[VDB-CR:{source}]"
        else:
            source = ""
            src_tag = f"[VDB:{source}]"
        header = f"- {src_tag} (score={r['score']:.2f})"
        text = r["text"].replace("\n", " ").strip()[:600]
        entry = f"{header}\n  {text}"
        if len(entry) > budget:
            entry = entry[:budget] + "..."
        lines.append(entry)
        budget -= len(entry)
        if budget <= 0:
            break
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
#  LLM 호출
# ═══════════════════════════════════════════════════════════════

_SECTION_TITLE_KEYWORDS = ["표준화", "기술 상세", "코드북", "Spec 변경", "CR", "TR 연구", "임원 요약", "구현 시사점", "구현 로드맵"]

def _validate_vdb_tags(text: str, vdb_results: list[dict], allowed_prefixes: list[str]) -> str:
    """LLM 출력에서 VDB 태그를 검증하고, 실제 VDB 결과에 없는 태그를 제거."""
    valid = set()
    for result in vdb_results:
        meta = result.get("metadata") or {}
        collection = result.get("_source_collection", "")
        if "tr_sections" in collection or meta.get("trNumber"):
            prefix, source = "TR", meta.get("trNumber")
        elif "tdoc" in collection or meta.get("tdocNumber") and not meta.get("specNumber"):
            prefix, source = "TDoc", meta.get("tdocNumber")
        elif "cr_" in collection or meta.get("crId"):
            prefix, source = "CR", meta.get("specNumber") or meta.get("crId")
        elif "ts_" in collection:
            prefix, source = "TS", meta.get("specNumber")
        else:
            continue  # A specNumber alone cannot distinguish TS from CR provenance.
        if not source:
            continue
        valid.add((prefix, str(source)))
        section = meta.get("sectionNumber") or meta.get("sectionTitle")
        if section:
            valid.add((prefix, f"{source}-{section}"))
    def check(match):
        prefix, source = match.group(1), match.group(2).strip()
        return match.group(0) if (prefix, source) in valid else ""
    prefixes = "|".join(re.escape(p) for p in allowed_prefixes)
    pattern = rf"[\[(]VDB-({prefixes}):([^\]\)]+)[\])]"
    return re.sub(r"  +", " ", re.sub(pattern, check, text))


def _clean_empty_latex(text: str) -> str:
    """LLM이 생성한 빈 LaTeX 변수(연속 공백)를 정리 + OCPU→O_CPU 통일."""
    # "에 대한  및  보고" → "에 대한 및 보고" (LaTeX 변수 소실 흔적)
    text = re.sub(r'(?<=\S)  +(?=\S)', ' ', text)
    # LLM이 "OCPU"로 축약하는 경우 O_CPU로 통일 (부록 원본 데이터는 별도)
    text = re.sub(r'\bOCPU\b', 'O_CPU', text)
    return text


def _strip_leading_heading(text: str) -> str:
    """LLM 출력의 첫 번째 섹션-레벨 제목만 제거.
    §N 패턴, 섹션 키워드 패턴, 굵은 제목만 제거하고
    소제목(### 3.1 등)은 보존한다."""
    lines = text.strip().split("\n")
    if not lines:
        return text
    first = lines[0]
    # 마크다운 제목 + §N 패턴 (예: ### §2 표준화 결정사항 요약)
    is_section_heading = re.match(r'^#{1,4}\s+.*§\d', first)
    # 마크다운 제목 + 단순 숫자 + 섹션 키워드 (예: ### 5 TR 연구 동향)
    is_numbered_section = (
        re.match(r'^#{1,4}\s+\d+\s+', first) and
        any(kw in first for kw in _SECTION_TITLE_KEYWORDS)
    )
    # 굵은 텍스트 섹션 제목 (예: **§5 TR 연구 동향**)
    is_bold_section = re.match(r'^\*\*[§\d].*\*\*$', first.strip())
    # 마크다운 제목 + 섹션 키워드 (§N/숫자 없이, 예: ## 표준화 결정사항 요약)
    is_keyword_heading = (
        re.match(r'^#{1,4}\s+', first) and
        any(kw in first for kw in _SECTION_TITLE_KEYWORDS)
    )
    # 일반 텍스트 §N 제목 (예: §5 TR 연구의 구현 시사점 — # 없이)
    is_plain_section = re.match(r'^§\d', first.strip())
    if is_section_heading or is_numbered_section or is_bold_section or is_keyword_heading or is_plain_section:
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    return "\n".join(lines)


def _llm_call(prompt: str, max_tokens: int = 8000) -> str:
    """원래 보고서 프롬프트를 승인 CLI로 실행한다."""
    from approved_report_agent import report_call
    evidence_policy = (
        "근거 해석 기준: 최신성은 조회 결과 안의 회의 순서입니다. "
        "Agreement/Conclusion/WA 라벨은 기록 유형과 플래그에 따른 분류입니다. "
        "구현 착수 판단에는 대상 Release의 규격 조문, CR 반영 상태와 후속 결정을 확인하세요. "
        "FFS 플래그는 해당 기록에 FFS가 있었음을 뜻합니다. 현재 해소 여부는 후속 근거로 확인하세요. "
        "담당·기한·KPI·위험도는 입력 근거와 작성자의 제안을 구분해 표기하세요.\n\n"
    )
    return report_call(evidence_policy + prompt, max_tokens=max_tokens)


# ═══════════════════════════════════════════════════════════════
#  최신성 / 확정도 메타 라벨링
# ═══════════════════════════════════════════════════════════════

def compute_recency_tier(meeting_int: int, all_ints: list[int]) -> tuple[str, str]:
    """입력 목록의 서로 다른 회의 번호를 내림차순으로 비교한다.
    T1은 최근 3개, T2는 4~8번째, T3는 9번째 이후이며 목록에 없으면 unknown이다."""
    ranked = sorted(set(all_ints), reverse=True)
    try:
        rank = ranked.index(meeting_int)
    except ValueError:
        return "unknown", "❓미상"
    if rank < 3:
        return "T1", "🔴최신"
    elif rank < 8:
        return "T2", "🟡근래"
    return "T3", "⚪과거"


def compute_confidence_level(item: dict) -> tuple[str, str]:
    """기록 유형과 hasFFS·hasConsensus 플래그에 따라 표시 라벨을 고른다.
    type이 없으면 Agreement로 처리한다. 현재 규격의 적용 여부는 별도 확인 대상이다."""
    item_type = item.get("type", "Agreement")
    if item_type == "Agreement":
        if item.get("hasFFS"):
            return "L2", "⚠️부분확정"
        return "L1", "✅확정"
    elif item_type == "Conclusion":
        if item.get("hasConsensus"):
            return "L3", "🔵방향확정"
        return "L4", "🟡논의중"
    elif item_type == "WorkingAssumption":
        return "L4", "🟠잠정가정"
    return "L5", "❓미분류"


def format_item_with_labels(item: dict, all_ints: list[int]) -> str:
    """데이터 항목에 최신성+확정도 라벨을 부착하여 포맷."""
    _, recency = compute_recency_tier(item.get("meetingInt", 0), all_ints)
    _, conf = compute_confidence_level(item)
    content = item.get("content", "")[:300]
    ffs_mark = " [FFS]" if item.get("hasFFS") else ""
    item_id = item.get("id", item.get("resolutionId", ""))
    meeting = item.get("meeting", "")
    return f"[{item_id}] ({meeting} {recency}, {conf}) {content}{ffs_mark}"


def _summarize_content_for_matrix(content: str) -> str:
    """매트릭스 '핵심 결정' 열용 한국어 1문장 요약 (LLM 호출)."""
    if not content or len(content) < 10:
        return content.replace("|", "\\|").replace("\n", " ")
    prompt = (
        "다음 3GPP Agreement 문구를 **한국어 1문장, 30자 이내**로 요약하세요. "
        "핵심 기술 결정만 담으세요. 설명/배경 제외. 마크다운 기호(|) 금지.\n\n"
        f"원문: {content[:300]}\n\n요약:"
    )
    try:
        summary = _llm_call(prompt, max_tokens=120).strip()
        summary = summary.replace("|", "\\|").replace("\n", " ")
        if len(summary) > 50:
            summary = summary[:50] + "…"
        return summary
    except Exception:
        return content[:60].replace("|", "\\|").replace("\n", " ")


def build_confidence_matrix(agreements: list[dict], conclusions: list[dict],
                            all_ints: list[int]) -> str:
    """이슈별 확정도·최신성 교차 매트릭스 테이블 생성 (§0 임원 요약용)."""
    categories = defaultdict(list)
    for a in agreements:
        cl = a["content"].lower()
        if "doppler" in cl and ("type-ii" in cl or "type ii" in cl):
            categories["Type-II Doppler"].append(a)
        elif "type-ii" in cl or "type ii" in cl:
            categories["Type-II 코드북"].append(a)
        elif "type-i" in cl or "type i" in cl:
            categories["Type-I 코드북"].append(a)
        elif "cri" in cl:
            categories["CRI 기반 보고"].append(a)
        elif "o_cpu" in cl or "ocpu" in cl:
            categories["O_CPU 정의"].append(a)
        elif any(p in cl for p in ("128", "64", "48")):
            categories["포트 수 구성"].append(a)
        elif "port" in cl and ("index" in cl or "number" in cl):
            categories["Port Indexing"].append(a)
        else:
            categories["기타 CSI"].append(a)

    lines = [
        "| 이슈 | 최신 미팅 | 확정도 | 건수 | 핵심 결정 (최신) |",
        "|------|----------|--------|------|----------------|",
    ]
    for cat, items in sorted(categories.items(), key=lambda x: -len(x[1])):
        if len(items) < 2:
            continue
        latest = items[0]  # meetingInt DESC 정렬 상태
        _, recency_label = compute_recency_tier(latest["meetingInt"], all_ints)
        _, conf_label = compute_confidence_level(latest)
        # 핵심결정 열: 영문 원문 대신 한국어 1문장 요약 생성
        content_short = _summarize_content_for_matrix(latest["content"])
        ffs_in_cat = [i for i in items if i.get("hasFFS")]
        ffs_info = f"FFS:{len(ffs_in_cat)}"
        if ffs_in_cat:
            ffs_ids = ", ".join(i["id"] for i in ffs_in_cat)
            ffs_info += f" ({ffs_ids})"
        lines.append(
            f"| {cat} | {latest['meeting']} {recency_label} | {conf_label} "
            f"| {len(items)}건 ({ffs_info}) | {content_short} |"
        )

    # Conclusion/WA 확정도 분포 요약
    con_summary = defaultdict(int)
    for c in conclusions:
        _, label = compute_confidence_level(c)
        con_summary[label] += 1
    if con_summary:
        dist = ", ".join(f"{k}: {v}건" for k, v in con_summary.items())
        lines.append(f"\n**Conclusion/WA 확정도 분포**: {dist}")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
#  Neo4j 데이터 수집
# ═══════════════════════════════════════════════════════════════

def get_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)


# 노이즈 필터: CSI port와 무관한 주제의 Agreement 제외
_AGR_NOISE_REGEX = (
    r'(?i).*(HARQ|PRACH|SSB\s+numerology|SSB\s+SCS|RedCap|sidelink|'
    r'WUS|paging|positioning|SRS\s+for\s+positioning|'
    r'dormant\s+BWP|relay|LTE\s+CSI|non-BL\s+UE|BFD\s+RS|'
    r'DMRS\s+port\s+for\s+PUSCH|'
    r'beam\s+sweep|RTT|timing\s+advance|UL-AoA|'
    r'SRS\s+antenna\s+switching|DL\s+PRS|'
    r'RRM\s+measurement|L1-RSRP\s+for\s+BM|SSB\s+based\s+BM).*'
)


def fetch_csi_agreements(tx) -> list[dict]:
    """CSI 검색 정규식과 일치하고 제외 정규식에 해당하지 않는 Agreement를 조회한다."""
    result = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE a.content =~ $regex
          AND NOT a.content =~ $noise_regex
        OPTIONAL MATCH (a)-[:REFERENCES]->(t:Tdoc)
        OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
        RETURN a.resolutionId AS id,
               m.meetingNumber AS meeting,
               m.meetingNumberInt AS meetingInt,
               COALESCE(a.contentWithEquations, a.content) AS content,
               a.content AS searchContent,
               a.hasFFS AS hasFFS,
               a.hasTBD AS hasTBD,
               a.agendaItem AS agendaItem,
               collect(DISTINCT t.tdocNumber) AS tdocs,
               collect(DISTINCT c.companyName) AS companies
        ORDER BY m.meetingNumberInt DESC, a.resolutionId
    """, regex=CSI_PORT_REGEX, noise_regex=_AGR_NOISE_REGEX)
    return [dict(r) for r in result]


def fetch_csi_conclusions(tx) -> list[dict]:
    """CSI 검색·제외 정규식을 적용해 Conclusion과 WorkingAssumption을 조회한다."""
    result = tx.run("""
        MATCH (d)-[:MADE_AT]->(m:Meeting)
        WHERE (d:Conclusion OR d:WorkingAssumption)
          AND d.content =~ $regex
          AND NOT d.content =~ $noise_regex
        RETURN CASE WHEN d:WorkingAssumption THEN 'WorkingAssumption' ELSE 'Conclusion' END AS type,
               d.resolutionId AS id,
               m.meetingNumber AS meeting,
               m.meetingNumberInt AS meetingInt,
               d.content AS content,
               d.hasConsensus AS hasConsensus,
               d.agendaItem AS agendaItem
        ORDER BY m.meetingNumberInt DESC
    """, regex=CSI_PORT_REGEX, noise_regex=_AGR_NOISE_REGEX)
    return [dict(r) for r in result]


def fetch_csi_meeting_trend(tx) -> list[dict]:
    """미팅별 CSI port 관련 합의 건수 추이. 노이즈 필터 적용."""
    result = tx.run("""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        WHERE a.content =~ $regex
          AND NOT a.content =~ $noise_regex
        WITH m, count(a) AS cnt,
             sum(CASE WHEN a.hasFFS THEN 1 ELSE 0 END) AS ffsCnt
        RETURN m.meetingNumber AS meeting,
               m.meetingNumberInt AS meetingInt,
               cnt AS agreementCount,
               ffsCnt AS ffsCount
        ORDER BY m.meetingNumberInt DESC
    """, regex=CSI_PORT_REGEX, noise_regex=_AGR_NOISE_REGEX)
    return [dict(r) for r in result]


def fetch_csi_crs(tx) -> list[dict]:
    """CSI port 관련 CR 목록 + 영향 Section."""
    result = tx.run("""
        MATCH (cr:CR)
        WHERE (cr.reasonForChange =~ '(?i).*CSI.*port.*|.*codebook.*refin.*|.*CRI.*CSI.*|.*Type.*(I|II).*codebook.*'
           OR cr.summaryOfChange =~ '(?i).*CSI.*port.*|.*codebook.*refin.*|.*CRI.*CSI.*')
          AND NOT cr.reasonForChange =~ '(?i).*(HARQ|sidelink|WUS|paging|positioning|sounding|SRS|UCI|beam.sweep|RTT|DL.PRS|RRM).*'
        OPTIONAL MATCH (cr)-[r:AFFECTS_CORE_SPEC|AFFECTS_TEST_SPEC|AFFECTS_OM_SPEC]->(sp:Spec)
        OPTIONAL MATCH (cr)-[:MODIFIES_SECTION]->(sec:Section)-[:BELONGS_TO_SPEC]->(section_spec:Spec)
        WHERE section_spec.specNumber = sp.specNumber
        OPTIONAL MATCH (cr)-[:BELONGS_TO_CR_PACK]->(pack:CRPack)
        RETURN cr.tdocNumber AS crNumber,
               cr.reasonForChange AS reasonForChange,
               cr.summaryOfChange AS summaryOfChange,
               cr.releaseName AS release,
               cr.consequencesIfNotApproved AS consequences,
               sp.specNumber AS specNumber,
               type(r) AS affectsType,
               collect(DISTINCT sec.sectionNumber) AS sections,
               pack.crPackId AS crPackId
        ORDER BY cr.tdocNumber DESC
    """)
    return [dict(r) for r in result]


def fetch_csi_tdoc_stats(tx) -> list[dict]:
    """CSI port 관련 TDoc 제출 회사 통계."""
    result = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting)
        WHERE t.title =~ '(?i).*CSI.*port.*|.*codebook.*|.*CRI.*CSI.*|.*Type.*(I|II).*'
        OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
        RETURN c.companyName AS company,
               count(t) AS tdocCount,
               collect(DISTINCT m.meetingNumber) AS meetings
        ORDER BY tdocCount DESC
        LIMIT 30
    """)
    return [dict(r) for r in result]


def fetch_csi_tr_connections(tx) -> list[dict]:
    """제목 또는 scope가 CSI 관련 정규식과 일치하는 TR을 조회한다.
    해당 TR의 source_verified TRImpact가 연결한 규격 번호도 수집한다."""
    result = tx.run("""
        MATCH (tr:TechnicalReport)
        WHERE tr.trTitle =~ '(?i).*CSI.*|.*MIMO.*|.*codebook.*|.*beam.*management.*|.*precod.*'
           OR tr.scope =~ '(?i).*CSI.*|.*MIMO.*|.*codebook.*|.*beam.*|.*precod.*|.*antenna.*port.*'
        OPTIONAL MATCH (tr)-[:HAS_TR_IMPACT]->(ti:TRImpact{evidenceStatus: 'source_verified'})-[:IMPACTS_SPEC]->(sp:Spec)
        RETURN tr.trNumber AS trNumber,
               tr.trTitle AS trTitle,
               tr.releaseName AS release,
               collect(DISTINCT sp.specNumber) AS specs
    """)
    return [dict(r) for r in result]


# ═══════════════════════════════════════════════════════════════
#  VectorDB 데이터 수집
# ═══════════════════════════════════════════════════════════════

def collect_vdb_data(vdb: VectorDBClient) -> dict:
    """4개 VDB 컬렉션에서 CSI port 관련 시맨틱 검색."""
    data = {}

    # 1) TDoc 원문 (tdoc_chunks)
    print("  📄 TDoc 원문 검색 중...")
    tdoc_results = []
    for key, query in VDB_QUERIES.items():
        results = vdb.search(VDB_KEY_TDOC, query, limit=5)
        tdoc_results.extend(results)
    # 중복 제거 (tdocNumber 기준)
    seen = set()
    unique_tdoc = []
    for r in sorted(tdoc_results, key=lambda x: x["score"], reverse=True):
        tid = r["metadata"].get("tdocNumber", "")
        if tid not in seen:
            seen.add(tid)
            unique_tdoc.append(r)
    data[VDB_KEY_TDOC] = unique_tdoc[:15]

    # 2) TS 조문 (ts_sections)
    print("  📋 TS Section 검색 중...")
    ts_results = []
    for query in TS_CSI_QUERIES:
        results = vdb.search(VDB_KEY_TS, query, limit=5)
        ts_results.extend(results)
    seen = set()
    unique_ts = []
    for r in sorted(ts_results, key=lambda x: x["score"], reverse=True):
        sid = f"{r['metadata'].get('specNumber', '')}-{r['metadata'].get('sectionNumber', '')}"
        if sid not in seen:
            seen.add(sid)
            unique_ts.append(r)
    data[VDB_KEY_TS] = unique_ts[:10]

    # 3) CR 변경 본문 (cr_chunks)
    print("  📝 CR 변경 본문 검색 중...")
    cr_results = []
    for query in CR_QUERIES:
        results = vdb.search(VDB_KEY_CR, query, limit=5)
        cr_results.extend(results)
    seen = set()
    unique_cr = []
    for r in sorted(cr_results, key=lambda x: x["score"], reverse=True):
        cid = r["metadata"].get("crId", r["metadata"].get("tdocNumber", ""))
        if cid not in seen:
            seen.add(cid)
            unique_cr.append(r)
    data[VDB_KEY_CR] = unique_cr[:10]

    # 4) TR 연구 (tr_sections) — 검색 후 main에서 KG 조회 TR 번호로 제한한다.
    print("  📊 TR Section 검색 중...")
    tr_results = []
    for query in TR_QUERIES:
        results = vdb.search(VDB_KEY_TR, query, limit=5)
        tr_results.extend(results)
    seen = set()
    unique_tr = []
    for r in sorted(tr_results, key=lambda x: x["score"], reverse=True):
        trid = f"{r['metadata'].get('trNumber', '')}-{r['metadata'].get('sectionNumber', '')}"
        if trid not in seen:
            seen.add(trid)
            unique_tr.append(r)
    data[VDB_KEY_TR] = unique_tr[:10]
    # main()에서 kg_data["trs"]에 포함된 TR 번호만 남긴다.

    return data


# ═══════════════════════════════════════════════════════════════
#  LLM 합성: 섹션별 프롬프트
# ═══════════════════════════════════════════════════════════════

def synthesize_one_page_executive(kg_data: dict, vdb_data: dict,
                                   meeting_range: str = "", meeting_count: int = 0) -> str:
    """§0 임원 요약 (1페이지): 핵심결론 TOP 5 + 확정도 매트릭스 + 최대 리스크."""
    agreements = kg_data["agreements"]
    conclusions = kg_data["conclusions"]
    all_ints = [a["meetingInt"] for a in agreements if a.get("meetingInt")]

    agr_count = len(agreements)
    ffs_count = sum(1 for a in agreements if a.get("hasFFS"))
    con_count = len(conclusions)

    # 확정도·최신성 매트릭스 (Python 사전 구성)
    matrix = build_confidence_matrix(agreements, conclusions, all_ints)

    # Tier-1 (최신 3개 미팅) 확정 Agreement만 핵심 샘플로 제공
    tier1_confirmed = []
    for a in agreements:
        tier, _ = compute_recency_tier(a.get("meetingInt", 0), all_ints)
        if tier == "T1" and not a.get("hasFFS"):
            tier1_confirmed.append(a)
    tier1_text = ""
    for a in tier1_confirmed[:10]:
        tier1_text += format_item_with_labels(a, all_ints) + "\n"

    # FFS 항목 (리스크 목록)
    ffs_items = [a for a in agreements if a.get("hasFFS")]
    ffs_text = ""
    for a in ffs_items:
        ffs_text += format_item_with_labels(a, all_ints) + "\n"

    # Conclusion 핵심 (최신 + 미합의)
    con_text = ""
    for c in conclusions[:10]:
        con_text += format_item_with_labels(c, all_ints) + "\n"

    prompt = f"""당신은 3GPP RAN1 표준화 전문가이며, 모뎀기획 Manager에게 1페이지 임원 브리핑을 준비합니다.

아래 데이터를 바탕으로 **핵심 결론 중심의 1페이지 임원 요약**을 작성하세요.

## 데이터 규모
- Agreement: {agr_count}건 (FFS: {ffs_count}건), Conclusion/WA: {con_count}건

## 이슈별 확정도·최신성 매트릭스 (Python 사전 구성)
{matrix}

## 최신 확정 Agreement (🔴최신 + ✅확정, 상위 10건)
{tier1_text}

## FFS 항목 (리스크, {ffs_count}건)
{ffs_text}

## Conclusion/WA 핵심 ({con_count}건 중 상위 10건)
{con_text}

## 작성 지침 (엄수)

다음 4개 섹션을 **정확히 이 순서**로 작성하세요:

### 핵심 결론 TOP 5
- **각 항목 반드시 한국어 1문장, 30단어(어절) 이내**. 2문장 이상이면 실패입니다.
- 반드시 확정도 라벨(✅확정, ⚠️부분확정 등)과 최신 미팅 번호를 포함.
- 가장 중요한 구현 판단에 영향을 주는 결론만 선별.
- 예시 형식: "1. [✅확정, 입력 회의 ID] 입력 Agreement의 코드북 조합을 대상 Release의 규격·CR과 대조하여 구현 범위를 정합니다."

### 이슈별 확정도·최신성 매트릭스
위에서 제공된 매트릭스 테이블을 그대로 포함하되, 각 행에 대한 1줄 해석을 추가하세요.

### 최우선 구현 항목 (2트랙)
- **우선 검토 후보**: ✅확정 + 🔴최신 중 입력에서 구현 복잡도를 비교할 근거가 있는 항목을 고르고 이유를 설명합니다.
- **성능 검토 후보**: 성능 영향의 비교 근거가 있는 항목을 고르고 실험 조건을 함께 설명합니다.
- **후속 확인 항목**: FFS 기록의 후속 해소 여부와 구현 영향에 필요한 확인을 설명합니다.

### 데이터 신뢰 범위
- **분석 범위**: 반드시 다음 사전 계산값을 그대로 사용하세요 — **{meeting_range} ({meeting_count}개 미팅)**, Agreement {agr_count}건, Conclusion/WA {con_count}건. 이 수치를 임의로 변경하거나 축소하지 마세요.
- **구현 판단 근거**: 위 데이터 중 구현 판단에 직접 활용 가능한 범위를 구분 (예: "✅확정 N건이 구현 판단 근거, ⚠️FFS N건은 추가 확인 필요").
- **알려진 한계**: 이 보고서에서 다루지 않는 범위(예: RAN2/RAN4 WG 결정, 시뮬레이션 상세 수치)를 1문장으로 명시.

**금지사항**:
- 10개 이상의 ID를 나열하지 마세요. 핵심 ID만 선별.
- LaTeX 수식($...$) 사용 금지. O_CPU로 표기 통일.
- 합니다/됩니다체 사용.
- 섹션 제목(## 등 대제목)을 출력하지 마세요. 소제목(### 핵심 결론 TOP 5 등)만 포함.
"""
    raw = _llm_call(prompt, max_tokens=4000)
    raw = _clean_empty_latex(raw)
    raw = _strip_leading_heading(raw)
    return raw


def synthesize_implications(kg_data: dict, vdb_data: dict) -> str:
    """§1 구현 시사점 & 권고 — 최신성+확정도 라벨 부착 데이터 기반."""
    agreements = kg_data["agreements"]
    conclusions = kg_data["conclusions"]
    all_ints = [a["meetingInt"] for a in agreements if a.get("meetingInt")]

    agr_count = len(agreements)
    ffs_count = sum(1 for a in agreements if a.get("hasFFS"))
    cr_count = len(kg_data["crs"])
    con_count = len(conclusions)

    # 라벨 부착된 Agreement 샘플 (최신 20건)
    agr_sample = ""
    for a in agreements[:20]:
        agr_sample += format_item_with_labels(a, all_ints) + "\n"

    # 라벨 부착된 Conclusion/WA 샘플
    con_sample = ""
    for c in conclusions[:15]:
        con_sample += format_item_with_labels(c, all_ints) + "\n"

    # VDB 컨텍스트
    vdb_context = ""
    if vdb_data.get(VDB_KEY_TS):
        vdb_context += _format_vdb_results(vdb_data[VDB_KEY_TS][:5], "현행 TS 조문", collection=VDB_KEY_TS) + "\n\n"
    if vdb_data.get(VDB_KEY_TDOC):
        vdb_context += _format_vdb_results(vdb_data[VDB_KEY_TDOC][:5], "TDoc 원문", collection=VDB_KEY_TDOC) + "\n\n"

    # CR 요약
    cr_summary = ""
    for cr in kg_data["crs"][:10]:
        reason = (cr.get('reasonForChange') or cr.get('summaryOfChange') or '')[:100]
        cr_summary += f"- {cr['crNumber']}: {reason} → {cr['specNumber']} §{', '.join(cr['sections'][:3])}\n"

    # hasFFS인 ID 목록을 프롬프트에 제공하고 목록 안의 ID만 FFS로 인용하도록 지시한다.
    ffs_items = [a for a in agreements if a.get("hasFFS")]
    ffs_id_list = ", ".join(a["id"] for a in ffs_items) if ffs_items else "없음"
    ffs_detail_for_prompt = ""
    for a in ffs_items:
        ffs_detail_for_prompt += f"- **{a['id']}** ({a.get('meeting', '')}): {a.get('content', '')[:300]}\n"

    prompt = f"""당신은 3GPP RAN1 표준화 전문가이며, 모뎀기획 Manager에게 구현 시사점을 브리핑합니다.

아래 데이터를 분석하여 **§1 구현 시사점 & 권고**를 작성하세요.

## ⚠️ FFS Agreement 전체 목록 (이 목록이 유일한 FFS입니다)
FFS Agreement ID: {ffs_id_list} ({ffs_count}건)
{ffs_detail_for_prompt}
**절대 금지**: 위 목록에 없는 Agreement ID를 FFS로 언급하지 마세요. FFS가 아닌 Agreement(✅확정)를 FFS로 혼동하면 잘못된 보고서가 됩니다.

## 최신성 라벨 설명
- 🔴최신: 조회 결과에 포함된 최근 3개 미팅
- 🟡근래: 4~8번째 미팅
- ⚪과거: 조회 결과에서 9번째 이하의 미팅

## 확정도 라벨 설명
- ✅확정: Agreement 기록이며 FFS 플래그가 없음. 구현 판단은 대상 규격·CR·후속 결정과 대조.
- ⚠️부분확정: Agreement이나 FFS 포함 (일부 미확정)
- 🔵방향확정: Conclusion 합의 도달 (방향은 확정, 세부 미확정)
- 🟡논의중: Conclusion 합의 미도달
- 🟠잠정가정: Working Assumption

## 데이터 요약
- Agreement: {agr_count}건 (FFS: {ffs_count}건), CR: {cr_count}건, Conclusion/WA: {con_count}건

## Agreement 샘플 (최신 순, 라벨 부착)
{agr_sample}

## Conclusion / WorkingAssumption (라벨 부착)
{con_sample}

## CR 변경 요약
{cr_summary}

## VectorDB 검색 결과
{vdb_context}

## 작성 지침

다음 5가지 소제목으로 구성하세요:

### 구현 우선순위
- 128/64/48-port 중 어떤 순서로 구현할지. **반드시 확정도 라벨과 최신 미팅 번호를 근거로 제시**.
- 최신 기록부터 검토하되, 구현 우선순위는 해당 규격·CR·후속 결정의 근거로 판단.

### 코드북별 구현 복잡도
- Type-I SP/MP, Type-II, Type-II Doppler 중 집중 영역. 각 항목의 확정도를 명시.

### CRI 기반 보고 구현 포인트
- PUCCH 멀티플렉싱, O_CPU, 오버헤드 관련 구현 사항.

### 리스크 (FFS / 미합의 항목)
- FFS 항목({ffs_count}건)과 Conclusion 미합의 항목이 구현에 미치는 영향.
- 각 리스크 항목에 확정도 라벨(⚠️, 🟡)과 해당 ID를 반드시 표시.

### 타임라인
- ✅확정 항목 → 대상 Release 규격·CR 반영 상태와 구현 조건 확인.
- ⚠️부분확정/🟡논의중 → 후속 기록을 조회하여 현재 상태 확인.
- 구현 착수/보류 판단은 실제 확인한 규격·CR·후속 결정으로 뒷받침.

**인용 형식**: 개별 ID만 사용 (예: [AGR-122-8.2.2-002]). 건수 인용 금지.
**최신성 표시**: 최신 항목부터 제시하고, 과거 기록의 적용 여부는 규격·후속 결정으로 확인.
**확정도 라벨 엄수**: 미합의 Conclusion은 반드시 🟡논의중으로 표기. ❓미분류 라벨 사용 금지. WorkingAssumption은 🟠잠정가정으로 표기.
O_CPU 표기 통일. LaTeX 금지. 합니다/됩니다체.
섹션 제목(## 등)을 출력하지 마세요. 소제목(### 등)만 포함.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=6000))
    raw = _clean_empty_latex(raw)
    return raw


def synthesize_decisions(kg_data: dict) -> str:
    """§2 표준화 결정사항 요약 — 확정도+최신성 라벨 강화."""
    agreements = kg_data["agreements"]
    conclusions = kg_data["conclusions"]
    all_ints = [a["meetingInt"] for a in agreements if a.get("meetingInt")]

    # 카테고리별 분류
    categories = defaultdict(list)
    for a in agreements:
        content_lower = a["content"].lower()
        if "doppler" in content_lower and ("type-ii" in content_lower or "type ii" in content_lower):
            categories["Type-II Doppler"].append(a)
        elif "type-ii" in content_lower or "type ii" in content_lower:
            categories["Type-II 코드북"].append(a)
        elif "type-i" in content_lower or "type i" in content_lower:
            categories["Type-I 코드북"].append(a)
        elif "cri" in content_lower:
            categories["CRI 기반 보고"].append(a)
        elif "o_cpu" in content_lower or "ocpu" in content_lower:
            categories["O_CPU 정의"].append(a)
        elif any(p in content_lower for p in ("128", "64", "48")):
            categories["포트 수 구성"].append(a)
        elif "port" in content_lower and ("index" in content_lower or "number" in content_lower):
            categories["Port Indexing"].append(a)
        else:
            categories["기타 CSI 관련"].append(a)

    # 라벨 부착된 카테고리별 텍스트 + 확정률 계산
    cat_summary = ""
    for cat, items in sorted(categories.items(), key=lambda x: len(x[1]), reverse=True):
        confirmed = sum(1 for i in items if not i.get("hasFFS"))
        ratio = confirmed / len(items) * 100 if items else 0
        cat_summary += f"\n### {cat} ({len(items)}건, 확정률 {ratio:.0f}%)\n"
        for a in items[:8]:
            cat_summary += format_item_with_labels(a, all_ints) + "\n"
        if len(items) > 8:
            cat_summary += f"  ... 외 {len(items)-8}건\n"

    # 추이 데이터 (최신성 라벨 추가)
    trend_text = "| 미팅 | 최신성 | Agreement 수 | FFS 포함 |\n|------|--------|-------------|----------|\n"
    for t in kg_data["meeting_trend"]:
        _, rec_label = compute_recency_tier(t["meetingInt"], all_ints)
        trend_text += f"| {t['meeting']} | {rec_label} | {t['agreementCount']} | {t['ffsCount']} |\n"

    # Conclusion/WA (라벨 부착)
    con_text = ""
    for c in conclusions[:15]:
        con_text += format_item_with_labels(c, all_ints) + "\n"

    total_agr = len(agreements)
    total_ffs = sum(1 for a in agreements if a.get("hasFFS"))
    ffs_ids = ", ".join(a["id"] for a in agreements if a.get("hasFFS")) or "없음"

    # FFS Agreement 원문을 ID별로 명확히 분리 전달
    ffs_detail = ""
    for a in agreements:
        if a.get("hasFFS"):
            ffs_detail += f"- **{a['id']}** ({a.get('meeting', '')}): {a.get('content', '')[:400]}\n"

    prompt = f"""당신은 3GPP RAN1 표준화 분석가입니다.

아래 CSI port 관련 표준화 결정사항을 분석하여 **§2 표준화 결정사항 요약**을 작성하세요.

## 최신성/확정도 라벨 참고
- 🔴최신/🟡근래/⚪과거: 조회 결과 안의 미팅 순서
- ✅확정/⚠️부분확정/🔵방향확정/🟡논의중/🟠잠정가정: 확정도

## 핵심 수치 (반드시 이 숫자를 사용하세요)
- **총 Agreement**: {total_agr}건
- **FFS 포함**: {total_ffs}건 (ID: {ffs_ids})
- **Conclusion/WorkingAssumption**: {len(conclusions)}건

## 카테고리별 Agreement (확정률 포함, 라벨 부착)
{cat_summary}

## 미팅별 추이 (최신성 라벨)
{trend_text}

## Conclusion / WorkingAssumption (라벨 부착)
{con_text}

## FFS 원문 상세 (ID별 — 문서 전체에서 이 내용과 일치하게 서술할 것)
{ffs_detail}

## 작성 지침
1. **카테고리별 핵심 결정**: 각 카테고리의 첫 문장은 **🔴최신 + ✅확정** 항목으로 시작. 확정률 명시.
2. **시간별 변화**: 회의별 내용의 변화와 유지되는 사항을 실제 기록에 따라 서술.
3. **FFS 현황**: {total_ffs}건의 FFS ID와 내용 요약. **반드시 위 "FFS 원문 상세"의 내용과 동일한 요지로 설명**. 다른 Agreement의 내용을 FFS로 혼동하지 마세요.
4. **합의 수렴도**: 전체 확정률을 **한 번만** 언급. 카테고리별 확정률은 위 데이터 그대로 인용.

**반드시 준수**: 총 Agreement 수는 정확히 {total_agr}건. Agreement와 Conclusion/WA는 별개 데이터.
모든 주장에 Agreement/Conclusion ID 인용.
한국어, 3GPP 용어 영어. 섹션 제목(##) 출력 금지. 소제목(###) 포함. LaTeX 금지. 합니다/됩니다체.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=5000))
    raw = _clean_empty_latex(raw)
    return raw


def synthesize_technical_detail(kg_data: dict, vdb_data: dict) -> str:
    """§3 기술 상세: 코드북 & 보고 메커니즘."""
    # TS 조문
    ts_context = _format_vdb_results(vdb_data.get(VDB_KEY_TS, []), "현행 TS 조문 (ts_sections)", collection=VDB_KEY_TS)
    # TDoc 원문
    tdoc_context = _format_vdb_results(vdb_data.get(VDB_KEY_TDOC, []), "TDoc 원문 (tdoc_chunks)", collection=VDB_KEY_TDOC)

    prompt = f"""당신은 3GPP Physical Layer 전문가입니다.

아래 데이터를 바탕으로 **§3 기술 상세: 코드북 & 보고 메커니즘** 섹션을 작성하세요.

## 현행 TS Spec 조문 (VectorDB 검색)
{ts_context}

## TDoc 원문 발췌 (VectorDB 검색)
{tdoc_context}

## 작성 지침
다음 소제목으로 구성하세요:

### 3.1 Type-I 코드북 (SP/MP)
- Rel.15→Rel.19 변화 요약
- 128-port에서의 (N1, N2, Ng) 파라미터 현황
- 구현 시 핵심 고려사항

### 3.2 Type-II 코드북 (Doppler 포함)
- Rel.18 Type-II Doppler → Rel.19 확장
- 48/64/128 포트에서의 차이점
- 오버헤드 vs 성능 트레이드오프

### 3.3 CRI 기반 CSI 보고
- 128-port 환경에서의 CRI 메커니즘
- PUCCH 멀티플렉싱, O_CPU 정의
- Resource-specific RI 제한

모든 기술적 주장에 [VDB-*] 출처 태그를 인용하세요.
한국어로 작성하되, 3GPP 기술 용어는 영어로 유지하고 수식의 값·연산자·조건을 보존하세요.
**용어 주의**: O_CPU (Occupied CPU)로 표기를 통일하세요. "OCPU"로 축약하지 마세요. 절대 "Overlapping"으로 풀어쓰지 마세요.
**중요**: 섹션 제목(## 등 마크다운 헤딩)을 출력하지 마세요. 본문만 작성하세요. 소제목(### 3.1 등)은 포함하세요.
각 소제목의 첫 문단은 **구현 시사점**으로 시작하세요 (예: '모뎀 설계에서 X를 지원해야 합니다').
수식이나 정확한 프레임 구조보다 구현 복잡도/우선순위에 초점을 맞추세요.
결론형 문장 위주로 작성하세요.
수식은 값·연산자·조건을 유지한 일반 텍스트로 표기하세요. 변수명은 영문으로 작성하세요 (예: alpha, N1, N2, O_CPU 등).
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=5000))
    raw = _clean_empty_latex(raw)
    return raw


def synthesize_cr_history(kg_data: dict, vdb_data: dict) -> str:
    """§4 Spec 변경 이력 (CR)."""
    cr_text = ""
    for cr in kg_data["crs"]:
        reason = (cr.get('reasonForChange') or '')[:120]
        summary = (cr.get('summaryOfChange') or '')[:120]
        cr_text += (
            f"- **{cr['crNumber']}**: {reason}\n"
            f"  Summary: {summary}\n"
            f"  Spec: {cr['specNumber']}, Release: {cr['release']}, "
            f"Sections: {', '.join(cr['sections'][:5])}\n"
        )

    cr_vdb = _format_vdb_results(vdb_data.get(VDB_KEY_CR, []), "CR 변경 본문 (cr_chunks)", collection=VDB_KEY_CR)

    prompt = f"""당신은 3GPP Spec 변경 이력 분석가입니다.

아래 CSI port 관련 CR 데이터를 분석하여 **§4 Spec 변경 이력** 섹션을 작성하세요.

## CR 목록 ({len(kg_data['crs'])}건)
{cr_text}

## CR 변경 본문 (VectorDB 검색)
{cr_vdb}

## 작성 지침
1. **변경 유형별 분류**: 코드북 관련, 보고 메커니즘 관련, 포트 구성 관련
2. **영향 Spec Section**: 어떤 TS의 어떤 절이 변경되었는지
3. **변경 방향성**: 확장/축소/정교화 중 어떤 방향인지
4. **구현 영향**: 모뎀 설계에 미치는 영향

[VDB-CR:*] 출처 태그를 인용하세요.
한국어로 작성하되, 3GPP 기술 용어는 영어 그대로 사용하세요.
**중요**: 섹션 제목(## 등 마크다운 헤딩)을 출력하지 마세요. 본문만 작성하세요. 소제목(### 등)은 포함하세요.
숫자를 인용할 때 반드시 제공된 데이터와 일치하는지 확인하세요.
**중요**: 모든 bullet point는 반드시 완전한 문장으로 끝내세요. 중간에 잘리지 않도록 하세요.
**중요**: LaTeX 수식($...$)을 사용하지 마세요. 변수명은 영문 텍스트로 작성하세요 (예: alpha, N1, N2 등).
**문체**: 합니다/됩니다체로 작성하세요 (예: "변경되었습니다", "반영됩니다"). "했다/한다"체 사용 금지.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=5000))
    raw = _clean_empty_latex(raw)
    raw = _validate_vdb_tags(raw, vdb_data.get(VDB_KEY_CR, []), ["CR"])
    return raw


def synthesize_tr_research(kg_data: dict, vdb_data: dict) -> str:
    """§5 TR 연구의 구현 시사점 — 표준화 결정과 연결."""
    agreements = kg_data["agreements"]
    all_ints = [a["meetingInt"] for a in agreements if a.get("meetingInt")]

    tr_text = ""
    for tr in kg_data["trs"]:
        tr_text += f"- **{tr['trNumber']}**: {tr['trTitle']} (Release: {tr['release']})\n"
        if tr['specs']:
            tr_text += f"  관련 Spec: {', '.join(tr['specs'])}\n"

    tr_vdb = _format_vdb_results(vdb_data.get(VDB_KEY_TR, []), "TR 연구 원문 (tr_sections)", max_chars=2000, collection=VDB_KEY_TR)

    # 핵심 Agreement (확정 + Tier 1~2, 최대 10건) — TR과 연결할 근거
    key_agrs = ""
    count = 0
    for a in agreements:
        tier, _ = compute_recency_tier(a.get("meetingInt", 0), all_ints)
        if tier in ("T1", "T2") and not a.get("hasFFS") and count < 10:
            key_agrs += format_item_with_labels(a, all_ints) + "\n"
            count += 1

    prompt = f"""당신은 3GPP 기술 보고서(TR) 분석 전문가입니다.

아래 데이터를 분석하여 **§5 TR 연구의 구현 시사점** 섹션을 작성하세요.
이 섹션의 목적은 TR 연구 결과가 **어떤 표준화 결정(Agreement)을 뒷받침**하는지 연결하는 것입니다.

## 관련 TR ({len(kg_data['trs'])}건)
{tr_text}

## TR 원문 검색 결과 (VectorDB)
{tr_vdb}

## 핵심 확정 Agreement (TR 연결 대상)
{key_agrs}

## 작성 지침 (엄수)

**3~5개 bullet point**로 작성하세요. 각 bullet은 다음 구조를 따릅니다:

**[TR 번호]의 [연구 결과 1줄 요약]** → **[관련 Agreement ID]의 결정을 뒷받침합니다.**
- 구현 시사점: [모뎀 설계에 주는 의미 1~2문장]

표현 형식:
- **[입력에 있는 TR 번호]의 [원문에서 확인한 연구 결과]** → **[연결 근거가 확인된 Agreement ID]**의 결정을 뒷받침합니다.
  - 구현 시사점: [원문에서 확인한 실험 조건과 결과에 근거한 구현 판단].

**금지**:
- TR 연구 내용을 그대로 나열하지 마세요 (기존 "연구 동향" 스타일 금지).
- 5개 초과 bullet point 금지.
- 데이터에 없는 TR 번호/결과 추측 금지.
- **인과관계가 불분명한 연결 금지**: TR 결과와 Agreement 사이에 직접적 인과관계(TR이 해당 결정의 근거 데이터를 제공, 또는 TR의 시뮬레이션 수치가 결정을 정당화)가 확인되는 경우만 "→" 연결하세요. 단순히 동일 주제라는 이유만으로 연결하지 마세요.
- Agreement와 인과 연결이 불가능한 TR은 **별도 "참고" 항목**으로 분리하여 1줄만 언급하세요.

입력에서 확인되는 항목 수에 맞춰 작성하세요. TR이 없으면 조회된 관련 TR이 0건임을 적고,
TR 원문이 없으면 제목과 메타데이터 범위만 안내하세요. 각 bullet은 완결된 문장으로 끝내세요.

[VDB-TR:*] 출처 태그 인용. 한국어, 3GPP 용어 영어. 섹션 제목(##) 금지. LaTeX 금지. 합니다/됩니다체.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=4500))
    raw = _clean_empty_latex(raw)
    raw = _validate_vdb_tags(raw, vdb_data.get(VDB_KEY_TR, []), ["TR"])
    return raw


def synthesize_implementation_roadmap(kg_data: dict) -> str:
    """§6 구현 로드맵: WBS + 게이트 조건 + 액션 아이템 + 리스크."""
    agreements = kg_data["agreements"]
    conclusions = kg_data["conclusions"]
    all_ints = [a["meetingInt"] for a in agreements if a.get("meetingInt")]

    # FFS Agreement (리스크 목록)
    ffs_text = ""
    ffs_items = [a for a in agreements if a.get("hasFFS")]
    for a in ffs_items:
        ffs_text += format_item_with_labels(a, all_ints) + "\n"

    # 확정 Agreement 핵심 (Tier 1~2, 게이트 조건 후보)
    confirmed_text = ""
    count = 0
    for a in agreements:
        tier, _ = compute_recency_tier(a.get("meetingInt", 0), all_ints)
        if tier in ("T1", "T2") and not a.get("hasFFS") and count < 15:
            confirmed_text += format_item_with_labels(a, all_ints) + "\n"
            count += 1

    # 미합의 Conclusion (대기 항목)
    pending_con = ""
    for c in conclusions:
        _, conf = compute_confidence_level(c)
        if "논의중" in conf or "잠정" in conf:
            pending_con += format_item_with_labels(c, all_ints) + "\n"

    # 미팅 추이 (타임라인 근거)
    meetings = kg_data["meeting_trend"]
    timeline = ""
    for t in meetings[:5]:
        _, rec = compute_recency_tier(t["meetingInt"], all_ints)
        timeline += f"- {t['meeting']} {rec}: Agreement {t['agreementCount']}건, FFS {t['ffsCount']}건\n"

    prompt = f"""당신은 반도체 모뎀기획 전문가이며, 3GPP Rel.19 CSI port 기능의 구현 로드맵을 수립합니다.

아래 데이터를 바탕으로 **§6 구현 로드맵**을 작성하세요.

## 확정 Agreement (게이트 조건 후보, 최신 Tier 1~2)
{confirmed_text}

## FFS Agreement (리스크 항목, {len(ffs_items)}건)
{ffs_text}

## 미합의 Conclusion/WA (대기 항목)
{pending_con}

## 미팅 추이 (타임라인)
{timeline}

## 작성 지침 (엄수, 4개 소제목)

### 6.1 WBS (Work Breakdown Structure)
마크다운 테이블로 구현 단계를 작성하세요:

| 단계 | 항목 | 확정도 | 착수 가능 여부 | 완료 기준(DoD) | 근거 Agreement |
|------|------|--------|--------------|---------------|---------------|
| 1 | ... | ✅확정 | 즉시 착수 | (규격 테이블/기능 검증 기준 1줄) | [AGR-xxx] |
| 2 | ... | ⚠️부분확정 | FFS 해소 후 | (검증 기준 1줄) | [AGR-xxx] |

- 128-port 구현에 필요한 주요 기능 단위로 분해 (Type-I, Type-II, CRI 등)
- 5~8행으로 작성
- **완료 기준(DoD)**: 각 항목이 "완료"로 간주되려면 어떤 검증을 통과해야 하는지 1줄로 기술 (예: "TS 38.212 테이블 기반 UCI packing bit-accurate 검증 통과")

### 6.2 128-port 구현 착수 게이트 조건
"다음 조건이 모두 충족되면 128-port 구현에 착수합니다" 형식으로 작성:
- [✅ 충족] 또는 [⚠️ 미충족] 라벨 + 구체적 조건 + 근거 ID
- 3~5개 조건
- **판정 근거**: FFS를 포함한 과거 Agreement가 {len(ffs_items)}건입니다. 후속 결정으로 현재 해소 여부를 확인하고, 입력만으로 확인할 수 없는 게이트는 **[확인 필요]**로 표시하세요. 충족·미충족은 해당 기능의 현재 근거가 있을 때 판정합니다.

### 6.3 액션 아이템
모뎀기획 Manager가 취해야 할 행동 3~5개:
- 각 항목에 우선순위(높음/중간/낮음) + 담당(모뎀SW팀/표준팀/기획팀) + 기한(즉시/다음 미팅 후/Q2 등)
- **필수**: 각 액션 아이템에 **측정 가능한 완료 기준(KPI)**을 반드시 명시. 예: "설계 문서 v1.0 완성", "bit-accurate 시뮬레이션 PASS", "코드북 테이블 구현율 100%". 완료 여부를 객관적으로 판단할 수 없는 모호한 기준(예: "검토 완료", "분석 진행") 금지.

### 6.4 리스크 레지스터
FFS Agreement **및 미합의 Conclusion** 기반 리스크 테이블:

| 리스크 | 확정도 | 영향 범위 | 영향도 | 임시 가정 | 확정 시 변경 비용 | 대응 전략 | 근거 |
|--------|--------|----------|--------|----------|-----------------|----------|------|

각 행을 다음과 같이 채우세요:
- **영향 범위**: 이 리스크가 구현의 어떤 레이어/동작을 깨는지 (예: "PMI 해석 일관성 / 코드북 계산 / 호환성")
- **임시 가정**: 리스크 해소 전까지 적용할 대체 구현 방안 (예: "time-first로 구현, 옵션 플래그로 전환 가능하게 설계")
- **확정 시 변경 비용**: 표준 확정 후 임시 가정이 틀렸을 때의 코드/테스트/캘리브레이션 영향 (예: "PMI lookup table 교체 + 회귀 테스트 1주")

- FFS {len(ffs_items)}건을 각각 분석 (확정도: ⚠️부분확정)
- 미합의 Conclusion도 리스크로 포함 (확정도: 🟡논의중). 구현에 영향을 줄 수 있는 항목 최대 3건 추가.
- 영향도: 높음/중간/낮음
- 리스크 레지스터는 입력 근거에서 확인되는 건수만 작성하고, 0건이면 그 조회 결과를 명시

**금지**: 데이터에 없는 Agreement/Conclusion ID 사용 금지. LaTeX 금지. 합니다/됩니다체.
섹션 제목(## 등)을 출력하지 마세요. 소제목(### 6.1 등)만 포함.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=6000))
    raw = _clean_empty_latex(raw)
    return raw


# ═══════════════════════════════════════════════════════════════
#  부록 생성
# ═══════════════════════════════════════════════════════════════

def _strip_latex(text: str) -> str:
    """표시용 수식 마크업을 정리하고 해석하지 못한 명령은 원문으로 남긴다."""
    return strip_math_markup(text)


def build_appendix_a(agreements: list[dict]) -> str:
    """부록 A: Agreement 전체 목록."""
    lines = ["## 부록 A: Agreement 전체 목록\n"]
    lines.append(f"총 {len(agreements)}건\n")
    lines.append("| # | ID | 미팅 | 확정도 | 내용 (200자) |")
    lines.append("|---|-----|------|--------|-------------|")
    for i, a in enumerate(agreements, 1):
        if a.get("hasFFS"):
            conf = "⚠️부분확정"
        else:
            conf = "✅확정"
        content = _strip_latex(a["content"][:200]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {i} | {a['id']} | {a['meeting']} | {conf} | {content} |")
    return "\n".join(lines)


def build_appendix_b(crs: list[dict]) -> str:
    """부록 B: CR 변경 상세."""
    lines = ["## 부록 B: CR 변경 상세\n"]
    lines.append(f"총 {len(crs)}건\n")
    # 메타데이터 설명
    none_count = sum(1 for cr in crs if not cr.get("release"))
    if none_count > 0:
        pct = none_count / len(crs) * 100 if crs else 0
        lines.append(f"> **참고**: Release 열의 \"(미표기)\"는 조회된 CR 메타데이터에서 Release 값을 확인하지 못한 항목입니다 ({none_count}건, {pct:.0f}%).\n")
    lines.append("| CR 번호 | 변경 사유 | Spec | Release | Sections |")
    lines.append("|---------|----------|------|---------|----------|")
    for cr in crs:
        reason = (cr.get("reasonForChange") or cr.get("summaryOfChange") or "")[:80].replace("|", "\\|").replace("\n", " ")
        sections = ", ".join(cr["sections"][:5])
        release = cr["release"] if cr["release"] else "(미표기)"
        spec = cr["specNumber"] if cr["specNumber"] else "(미표기)"
        lines.append(f"| {cr['crNumber']} | {reason} | {spec} | {release} | {sections} |")
    return "\n".join(lines)


# 기능 방향은 부정 표현을 먼저 검사한다.
_NEG_DIR_RE = re.compile(
    r'(?i)(?:'
    r'not\s+(?:to\s+)?support'    # "not support", "not to support"
    r'|no\s+\w*\s*consensus'      # "no consensus", "no RAN1 consensus"
    r'|not\s+agree'               # "not agree"
    r'|not\s+(?:to\s+)?confirm'   # "not confirm"
    r'|not\s+(?:to\s+)?introduce' # "not to introduce"
    r'|not\s+(?:to\s+)?pursue'    # "not to pursue"
    r'|not\s+(?:to\s+)?adopt'     # "not to adopt"
    r'|reject(?:ed)?'             # "rejected"
    r')'
)
_POS_DIR_RE = re.compile(
    r'(?i)\b(?:'
    r'support(?:s|ed|ing)?'  # 부정은 _NEG_DIR_RE에서 먼저 검사한다.
    r'|agree(?:s|d)?'
    r'|confirm(?:s|ed|ing)?'
    r'|adopt(?:s|ed|ing)?'
    r'|introduc(?:e|es|ed|ing)'
    r'|approved'
    r')\b'
)

def _detect_direction(content_lower: str) -> str:
    """기능 방향 감지. 부정 우선 체크 → 긍정 → 미정."""
    if _NEG_DIR_RE.search(content_lower):
        return "미지원/미합의"
    if _POS_DIR_RE.search(content_lower):
        return "지원"
    return "미정"


def build_appendix_g(conclusions: list[dict]) -> str:
    """부록 G: Conclusion / WorkingAssumption 전체 목록."""
    lines = ["## 부록 G: Conclusion / WorkingAssumption 전체 목록\n"]
    lines.append(f"총 {len(conclusions)}건\n")
    lines.append("> **확정도 설명**: ✅합의=문구 합의 도달(내용이 지원/미지원 여부는 별개), ⬜미합의=합의 미도달\n")
    lines.append("| # | ID | 미팅 | 유형 | 확정도 | 기능 방향 | 내용 (200자) |")
    lines.append("|---|-----|------|------|--------|----------|-------------|")
    for i, c in enumerate(conclusions, 1):
        # 확정도: compute_confidence_level 재사용
        _, conf_label = compute_confidence_level(c)
        # 기능 방향: content에서 부정 표현을 먼저 감지한다.
        content_lower = c.get("content", "").lower()
        direction = _detect_direction(content_lower)
        content = _strip_latex(c["content"][:200]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {i} | {c['id']} | {c['meeting']} | {c['type']} | {conf_label} | {direction} | {content} |")
    return "\n".join(lines)


_VDB_LABEL_MAP = {
    VDB_KEY_TS: "TS Section 검색 결과",
    VDB_KEY_CR: "CR 변경 본문 검색 결과",
    VDB_KEY_TR: "TR Section 검색 결과",
    VDB_KEY_TDOC: "TDoc 원문 검색 결과",
}

def build_appendix_vdb(vdb_data: dict, key: str, title: str) -> str:
    """부록 C~F의 검색 결과를 표시한다. 본문은 결과당 600자, 전체는 10,000자 상한을 적용한다."""
    if key not in _VDB_LABEL_MAP:
        raise KeyError(f"부록 키가 수집기 키가 아님: {key!r}")
    results = vdb_data.get(key, [])
    if not results:
        return f"## {title}\n\n(검색 결과 없음)\n"
    label = _VDB_LABEL_MAP[key]
    return f"## {title}\n\n{_format_vdb_results(results, label, max_chars=10000, collection=key)}\n"


# ═══════════════════════════════════════════════════════════════
#  메인: 보고서 조립
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="CSI Port 구현 방향 종합 분석 보고서")
    parser.add_argument("--no-llm", action="store_true", help="LLM 합성 건너뛰기 (데이터만)")
    parser.add_argument("--no-vectordb", action="store_true", help="VectorDB 검색 건너뛰기")
    parser.add_argument("--output-dir", type=str, default=None)
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now()
    timestamp = now.strftime("%Y%m%d_%H%M")

    print("=" * 60)
    print("  Rel.19 CSI Port 구현 방향 종합 분석 보고서 생성")
    print("=" * 60)

    # ── 1. Neo4j 데이터 수집 ──────────────────────────────
    print("\n📊 Neo4j 데이터 수집 중...")
    driver = get_driver()
    kg_data = {}
    with closing(driver), driver.session() as session:
        print("  → Agreement 조회...")
        kg_data["agreements"] = session.execute_read(fetch_csi_agreements)
        print(f"    {len(kg_data['agreements'])}건")

        print("  → Conclusion/WA 조회...")
        kg_data["conclusions"] = session.execute_read(fetch_csi_conclusions)
        print(f"    {len(kg_data['conclusions'])}건")

        print("  → 미팅별 추이 조회...")
        kg_data["meeting_trend"] = session.execute_read(fetch_csi_meeting_trend)
        print(f"    {len(kg_data['meeting_trend'])}개 미팅")

        print("  → CR 조회...")
        kg_data["crs"] = session.execute_read(fetch_csi_crs)
        print(f"    {len(kg_data['crs'])}건")

        print("  → TDoc 회사 통계 조회...")
        kg_data["tdoc_stats"] = session.execute_read(fetch_csi_tdoc_stats)
        print(f"    {len(kg_data['tdoc_stats'])}개 회사")

        print("  → TR 연결 조회...")
        kg_data["trs"] = session.execute_read(fetch_csi_tr_connections)
        print(f"    {len(kg_data['trs'])}건")

    # ── 2. VectorDB 데이터 수집 ───────────────────────────
    vdb_data = {}
    if not args.no_vectordb:
        print("\n🔍 VectorDB 시맨틱 검색 중...")
        vdb = VectorDBClient()
        try:
            if not vdb.available:
                raise RuntimeError("VectorDB 연결 상태를 확인할 수 없습니다.")
            vdb_data = collect_vdb_data(vdb)
            for k, v in vdb_data.items():
                print(f"    {k}: {len(v)}건")
        finally:
            if vdb.client is not None:
                vdb.client.close()
    else:
        print("\n⏭️ VectorDB 검색 건너뜀 (--no-vectordb)")

    # ── 2-1. KG에서 조회한 TR 번호에 해당하는 VDB 결과만 유지 ──
    if vdb_data.get(VDB_KEY_TR) and "trs" in kg_data:
        kg_tr_numbers = {tr["trNumber"] for tr in kg_data["trs"]}
        before = len(vdb_data[VDB_KEY_TR])
        vdb_data[VDB_KEY_TR] = [
            r for r in vdb_data[VDB_KEY_TR]
            if r["metadata"].get("trNumber", "") in kg_tr_numbers
        ]
        after = len(vdb_data[VDB_KEY_TR])
        if before != after:
            print(f"    TR VDB 필터링: {before}→{after}건 (KG whitelist {len(kg_tr_numbers)}개 TR)")

    # ── 3. LLM 합성 ──────────────────────────────────────
    sections = {}
    if not args.no_llm:
        print("\n🤖 LLM 합성 중...")

        # §0에 전달할 미팅 범위 사전 계산
        _meetings = [t["meeting"] for t in kg_data["meeting_trend"]]
        _meeting_range = f"{_meetings[-1]} ~ {_meetings[0]}" if _meetings else "N/A"
        _meeting_count = len(_meetings)

        print("  → §0 임원 요약 (1페이지)...")
        t0 = time.time()
        sections["one_page"] = synthesize_one_page_executive(
            kg_data, vdb_data,
            meeting_range=_meeting_range, meeting_count=_meeting_count)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §1 구현 시사점 & 권고...")
        t0 = time.time()
        sections["implications"] = synthesize_implications(kg_data, vdb_data)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §2 표준화 결정사항 요약...")
        t0 = time.time()
        sections["decisions"] = synthesize_decisions(kg_data)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §3 기술 상세...")
        t0 = time.time()
        sections["technical"] = synthesize_technical_detail(kg_data, vdb_data)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §4 Spec 변경 이력...")
        t0 = time.time()
        sections["cr_history"] = synthesize_cr_history(kg_data, vdb_data)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §5 TR 연구의 구현 시사점...")
        t0 = time.time()
        sections["tr_research"] = synthesize_tr_research(kg_data, vdb_data)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §6 구현 로드맵...")
        t0 = time.time()
        sections["roadmap"] = synthesize_implementation_roadmap(kg_data)
        print(f"    완료 ({time.time()-t0:.1f}s)")
    else:
        print("\n⏭️ LLM 합성 건너뜀 (--no-llm)")
        sections = {k: "(--no-llm 모드)" for k in
                    ["one_page", "implications", "decisions", "technical",
                     "cr_history", "tr_research", "roadmap"]}

    # ── 4. 보고서 조립 ────────────────────────────────────
    print("\n📝 보고서 조립 중...")

    # 통계 요약
    agr_count = len(kg_data["agreements"])
    ffs_count = sum(1 for a in kg_data["agreements"] if a.get("hasFFS"))
    cr_count = len(kg_data["crs"])
    tr_count = len(kg_data["trs"])
    meetings = [t["meeting"] for t in kg_data["meeting_trend"]]
    meeting_range = f"{meetings[-1]} ~ {meetings[0]}" if meetings else "N/A"
    used_collections = sorted(key for key, rows in vdb_data.items() if rows)
    if used_collections:
        source_summary = "Neo4j KG + Qdrant VectorDB (결과 컬렉션: " + ", ".join(used_collections) + ")"
    else:
        vdb_status = "VectorDB 검색 건너뜀" if args.no_vectordb else "VectorDB 검색 결과 0건"
        source_summary = f"Neo4j KG ({vdb_status})"

    report = f"""# Rel.19 CSI Port 구현 방향 종합 분석 보고서

> **생성일시**: {now.strftime("%Y-%m-%d %H:%M")}
> **페르소나**: 모뎀기획 Manager
> **데이터 소스**: {source_summary}
> **분석 범위**: {meeting_range} ({len(meetings)}개 미팅)

> ### 최신성 표시
> 조회 결과의 회의 순서를 표시합니다. 상충하는 기록은 적용 Release의 규격·CR 반영 상태와 후속 결정을 대조하여 해석합니다.
> - 🔴 **최신** — 조회 결과의 최근 3개 미팅
> - 🟡 **근래** — 조회 결과의 4~8번째 미팅
> - ⚪ **과거** — 조회 결과의 9번째 이하 미팅

> ### 확정도 라벨
> | 라벨 | 의미 | 구현 판단 |
> |------|------|----------|
> | ✅확정 | Agreement 기록 (FFS 플래그 없음) | 대상 규격·CR·후속 결정과 대조 |
> | ⚠️부분확정 | Agreement 기록에 FFS 포함 | 후속 기록에서 해소 여부 확인 |
> | 🔵방향확정 | Conclusion 합의 도달 | 방향은 확정, 세부 대기 |
> | 🟡논의중 | Conclusion 합의 미도달 | 다음 미팅 결과 대기 |
> | 🟠잠정가정 | Working Assumption | 변경 가능성 있음 |
>
> **주의**: ✅확정은 **Resolution 문구(결론)가 확정**되었음을 뜻하며, 기능 지원/미지원 여부와 별개입니다. 예를 들어 "X는 지원하지 않는다"가 ✅확정이면 **미지원이 확정**된 것입니다.

> ### 데이터 규모
>
> | 항목 | 건수 |
> |------|------|
> | CSI port 관련 Agreement | {agr_count}건 (FFS: {ffs_count}건) |
> | Conclusion/WorkingAssumption | {len(kg_data['conclusions'])}건 |
> | 관련 CR | {cr_count}건 |
> | 관련 TR (KG) | {tr_count}건 |
> | TDoc 원문 검색 | {len(vdb_data.get(VDB_KEY_TDOC, []))}건 |
> | TS 조문 검색 | {len(vdb_data.get(VDB_KEY_TS, []))}건 |
> | CR 변경 본문 검색 | {len(vdb_data.get(VDB_KEY_CR, []))}건 |
> | TR 연구 검색 | {len(vdb_data.get(VDB_KEY_TR, []))}건 |

---

## 용어 정의

| 약어 | 정의 |
|------|------|
| CSI | Channel State Information — 채널 상태 정보 |
| CSI-RS | CSI Reference Signal — CSI 측정용 기준 신호 |
| CRI | CSI-RS Resource Indicator — CSI-RS 리소스 지시자 |
| O_CPU | Occupied CSI Processing Unit — 점유 CSI 처리 유닛 (UE의 동시 CSI 연산 자원 한도) |
| CQI/PMI/RI | Channel Quality / Precoding Matrix / Rank Indicator — 채널 품질/프리코딩/랭크 지시자 |
| FFS | For Further Study — 추후 연구 예정 (미확정 항목) |
| FD/SD | Frequency Domain / Spatial Domain — 주파수/공간 도메인 |
| NZP | Non-Zero Power — 비영전력 (CSI-RS 유형) |
| CMR/IMR | Channel Measurement Resource / Interference Measurement Resource |
| SP/MP/AP | Semi-Persistent / Multi-Panel / Aperiodic — 반영속/다중패널/비주기적 |
| mTRP/CJT | multi-TRP / Coherent Joint Transmission — 다중 송수신점/코히런트 결합 전송 |
| PUCCH/PUSCH | Physical Uplink Control/Shared Channel — 물리 상향 제어/공유 채널 |
| UCI | Uplink Control Information — 상향 제어 정보 |
| DCI | Downlink Control Information — 하향 제어 정보 |
| DMRS | Demodulation Reference Signal — 복조 기준 신호 |
| SRS | Sounding Reference Signal — 사운딩 기준 신호 |
| CBSR | CodeBook Subset Restriction — 코드북 부분집합 제한 |
| RRC | Radio Resource Control — 무선 자원 제어 (상위 계층 시그널링) |

---

## §0 임원 요약

{sections['one_page']}

---

## §1 구현 시사점 & 권고

{sections['implications']}

---

## §2 표준화 결정사항 요약

{sections['decisions']}

---

## §3 기술 상세: 코드북 & 보고 메커니즘

{sections['technical']}

---

## §4 Spec 변경 이력

{sections['cr_history']}

---

## §5 TR 연구의 구현 시사점

{sections['tr_research']}

---

## §6 구현 로드맵

{sections['roadmap']}

---

# 부록

{build_appendix_a(kg_data['agreements'])}

---

{build_appendix_b(kg_data['crs'])}

---

{build_appendix_vdb(vdb_data, VDB_KEY_TS, '부록 C: TS 조문 원문')}

---

{build_appendix_vdb(vdb_data, VDB_KEY_CR, '부록 D: CR 변경 본문')}

---

{build_appendix_vdb(vdb_data, VDB_KEY_TR, '부록 E: TR 원문 발췌')}

---

{build_appendix_vdb(vdb_data, VDB_KEY_TDOC, '부록 F: TDoc 원문 발췌')}

---

{build_appendix_g(kg_data['conclusions'])}
"""

    # ── 5. 저장 ───────────────────────────────────────────
    filename = f"csi_port_implementation_{timestamp}.md"
    output_path = output_dir / filename
    write_text_atomic(output_path, report)

    print(f"\n✅ 보고서 생성 완료: {output_path}")
    print(f"   크기: {len(report):,} chars ({len(report)//1024} KB)")

    return str(output_path)


if __name__ == "__main__":
    main()
