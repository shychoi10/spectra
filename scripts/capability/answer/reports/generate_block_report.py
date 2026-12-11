#!/usr/bin/env python3
"""
모뎀 블록별 RAN1 표준화 영향 분석 보고서 생성기

RX/TX 체인의 각 처리 블록(RX-A~F, TX-A~C)에 특화된 보고서를 생성합니다.
블록 설정(block_keyword_mapping.json)의 정규식과 핵심어로 Agreement/Conclusion/WA를
선별하고, 컬렉션별 질의로 원문을 검색합니다. domain_vocab 용어는 진단에 사용합니다.

데이터 소스 (KG + VDB 4개 컬렉션):
  - Neo4j KG: Agreement, Conclusion, WorkingAssumption, TDoc 메타, CR, TR
  - Qdrant tdoc_chunks (Phase-6): TDoc 원문 시맨틱 검색
  - Qdrant ts_sections (Phase-7): TS 현행 Spec 조문
  - Qdrant cr_chunks  (Phase-8): CR 변경 본문
  - Qdrant tr_sections (Phase-9): TR 연구 내용

보고서 구조 (블록별 특화):
  §0 블록 요약 (핵심 결정 + 블록 영향)
  §1 표준화 결정사항 (블록 관련 Agreement/Conclusion)
  §2 기술 상세 (VDB 기반 Spec 조문 + 원문)
  §3 CR 변경 영향 (Spec 변경이 블록에 미치는 영향)
  §4 TR 연구 시사점 (관련 TR 연구 결과)
  §5 구현 권고 (블록 구현 우선순위 + 리스크)
  부록 A: Agreement 전체 목록
  부록 B: Conclusion/WA 전체 목록
  부록 C: VDB 검색 원문

Usage:
    python3 generate_block_report.py --block RX-D --meeting RAN1#122b
    python3 generate_block_report.py --block RX-D --meeting RAN1#122b --no-llm
    python3 generate_block_report.py --block RX-D --meeting RAN1#122b --no-vectordb
    python3 generate_block_report.py --all --meeting RAN1#122b
    python3 generate_block_report.py --chain RX --meeting RAN1#122b
"""

import argparse
import json
import math
import re
import sys
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from report_text import strip_math_markup

# 공통 패키지와 레거시 axis 모듈의 경로.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents
                       if (p / ".git").exists()) / "scripts" / "common"
sys.path.insert(0, str(_SCRIPTS_COMMON))

from neo4j import GraphDatabase, READ_ACCESS
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue

sys.path.insert(0, str(_SCRIPTS_COMMON / "common"))
from common.embedding_registry import embed_query_local  # noqa: E402
import axis  # noqa: E402

# domain_vocab 경로는 공통 트리 설정에서 구한다.
sys.path.insert(0, str(axis.tree_path("scripts", tsg="RAN", track="domain-vocab")))
from domain_utils import get_ts_terms  # noqa: E402

# DB 연결 시 공통 자격증명 로더를 호출한다.
from common import credentials  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402

# ── 프로젝트 설정 ─────────────────────────────────────────
PROJECT_ROOT = axis.PROJECT_ROOT
load_dotenv(PROJECT_ROOT / ".env")

# RAN1 KG의 연결 주소는 공통 레지스트리에서 읽는다.
WG = "RAN1"
NEO4J_URI = axis.bolt_uri(WG)

DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "logs" / "capability" / "answer" / "reports" / "block"
CONFIG_PATH = PROJECT_ROOT / "ontology" / "config" / "block_keyword_mapping.json"


# ═══════════════════════════════════════════════════════════════
#  블록 설정 로더
# ═══════════════════════════════════════════════════════════════

def load_block_config(block_id: str | None = None) -> dict:
    """block_keyword_mapping.json 에서 블록 설정을 로드.
    block_id가 None이면 전체 blocks dict 반환."""
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    blocks = data["blocks"]
    if not isinstance(blocks, dict) or not blocks:
        raise ValueError("blocks에는 하나 이상의 블록 설정이 필요합니다.")
    if block_id is None:
        return blocks
    if block_id not in blocks:
        raise ValueError(f"알 수 없는 블록 ID: {block_id}. 가능한 값: {list(blocks.keys())}")
    return blocks[block_id]


# 설정 파일(`block_report_guide.md` 의 스키마)은 vdb_queries 를 접두 없는 키로 적고, 수집기는 컬렉션 이름으로 찾는다.
# 둘을 잇는 곳은 여기 한 곳이다. 모르는 키는 조용히 버리지 않고 오류로 낸다.
_VDB_QUERY_CONFIG_KEYS = {
    "tdoc_chunks": "ran1_tdoc_chunks",
    "ts_sections": "ran1_ts_sections",
    "cr_chunks": "ran1_cr_chunks",
    "tr_sections": "ran1_tr_sections",
}


def _vdb_queries_by_collection(cfg_queries: dict) -> dict:
    """설정의 vdb_queries(접두 없는 키)를 컬렉션 키로 옮긴다."""
    if not isinstance(cfg_queries, dict):
        raise ValueError("vdb_queries는 컬렉션 키와 질의 목록으로 구성해야 합니다.")
    unknown = sorted(set(cfg_queries) - set(_VDB_QUERY_CONFIG_KEYS))
    if unknown:
        raise ValueError(f"vdb_queries 에 모르는 키: {unknown} (허용: {sorted(_VDB_QUERY_CONFIG_KEYS)})")
    for key, queries in cfg_queries.items():
        if not isinstance(queries, list) or any(
                not isinstance(query, str) or not query.strip() for query in queries):
            raise ValueError(f"vdb_queries.{key}에는 비어 있지 않은 문자열의 목록이 필요합니다.")
    return {_VDB_QUERY_CONFIG_KEYS[k]: list(v) for k, v in cfg_queries.items()}


def expand_block_keywords(block_cfg: dict) -> dict:
    """domain_keys를 런타임에 확장. neo4j_regex는 base 전용, domain 용어는 별도 보관.

    설계 원칙: domain_vocab 확장 용어(slot, symbol 등)는 범용 단어가 많아
    neo4j_regex에 OR로 결합하면 비관련 Agreement가 대량 잡힘.
    → neo4j_regex = base_regex 원본 유지 (block_keyword_mapping.json 정의 그대로)
    → domain_terms = 실행 로그에 개수 · 샘플만 찍는다(검색 · 프롬프트에 쓰지 않음)

    Returns: {
        'neo4j_regex': str,           # block config base_regex 원본 (OR 확장 안 함)
        'noise_regex': str,           # 노이즈 필터 regex
        'vdb_queries': dict,          # VDB 검색 쿼리 (컬렉션 키로 옮긴 것)
        'ts_sections_override': list, # TS section 번호 접두 (의미검색 쿼리 문자열로만 쓴다)
        'domain_terms': list,         # domain_vocab 확장 용어 (로그 전용)
    }"""
    # 1) domain_keys → TS 용어 확장 (별도 리스트로만 보관)
    domain_terms = []
    for dk in block_cfg.get("domain_keys", []):
        terms = get_ts_terms(dk)
        domain_terms.extend(terms)
    # 중복 제거
    domain_terms = list(dict.fromkeys(domain_terms))

    # 2) neo4j_regex는 base 원본 유지 — domain 용어로 OR 확장하지 않음
    return {
        "neo4j_regex": block_cfg["neo4j_regex"],
        "noise_regex": block_cfg.get("noise_regex", ""),
        "vdb_queries": _vdb_queries_by_collection(block_cfg.get("vdb_queries", {})),
        "ts_sections_override": block_cfg.get("ts_sections_override", []),
        "domain_terms": domain_terms,
        "primary_keywords": block_cfg.get("primary_keywords", []),
    }


# ═══════════════════════════════════════════════════════════════
#  VectorDB 클라이언트 (generate_csi_port_report.py 패턴 재사용)
# ═══════════════════════════════════════════════════════════════

class VectorDBClient:
    """컬렉션별 로컬 임베딩으로 검색하며 연결·검색 오류를 호출자에게 전달한다."""

    COLLECTIONS = {
        "ran1_tdoc_chunks": {"text_key": "content", "phase": 6},
        "ran1_ts_sections": {"text_key": "text", "phase": 7},
        "ran1_cr_chunks":   {"text_key": "text", "phase": 8},
        "ran1_tr_sections": {"text_key": "text", "phase": 9},
    }

    def __init__(self):
        self.client = None
        self.available = False
        try:
            self.client = QdrantClient(host="localhost", port=6333, timeout=5)
            self.client.get_collections()
            self.available = True
            print("  ✅ VectorDB 연결 성공")
        except BaseException:
            self.close()
            raise

    def close(self):
        client, self.client = self.client, None
        self.available = False
        if client is not None:
            client.close()

    def _embed(self, collection: str, text: str) -> list:
        """컬렉션에 등록된 로컬 모델과 토크나이저로 질의를 임베딩한다."""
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
        rows = []
        for result in results.points:
            payload, score = result.payload, result.score
            if type(score) not in (int, float) or not math.isfinite(score):
                raise ValueError(f"{collection}: 검색 점수는 유한한 수여야 합니다.")
            if not isinstance(payload, dict) or not isinstance(payload.get(text_key), str) or not payload[text_key].strip():
                raise ValueError(f"{collection}: 검색 결과에 {text_key} 원문이 필요합니다.")
            rows.append({
                "text": payload[text_key][:1200],
                "score": score,
                "metadata": {k: v for k, v in payload.items()
                             if k not in (text_key, "embedding")},
            })
        return rows


# ═══════════════════════════════════════════════════════════════
#  유틸리티 함수 (기존 스크립트 패턴 재사용)
# ═══════════════════════════════════════════════════════════════

# 출처 유형은 메타데이터 필드의 순서가 아니라 검색한 컬렉션으로 정한다.
_SPEC_TAG_BY_COLLECTION = {
    "ran1_ts_sections": "TS", "ran1_cr_chunks": "CR",
    "ran1_tdoc_chunks": "TDoc", "ran1_tr_sections": "TR",
}


def _vdb_source_parts(result: dict, collection: str) -> tuple[str, str, str]:
    """포맷터와 태그 검사기가 같은 컬렉션·식별자 규칙을 사용한다."""
    prefix = _SPEC_TAG_BY_COLLECTION.get(collection)
    if prefix is None:
        raise ValueError(f"출처 유형을 정할 수 없는 컬렉션: {collection!r}")
    fields = {"TS": ("specNumber",), "TDoc": ("tdocNumber",),
              "CR": ("specNumber", "crId", "tdocNumber"), "TR": ("trNumber",)}
    meta = result.get("metadata") or {}
    source = next((meta.get(field) for field in fields[prefix] if meta.get(field)), None)
    if not isinstance(source, str) or not source.strip():
        raise ValueError(f"{collection}: 출처 식별자가 필요합니다.")
    section = "" if prefix == "TDoc" else str(meta.get("sectionNumber") or meta.get("sectionTitle") or "")
    return prefix, source, section


def _format_vdb_results(results: list[dict], label: str, max_chars: int = 3000,
                        per_item_limit: int = 600, *, collection: str) -> str:
    """VectorDB 검색 결과를 LLM 프롬프트/부록용 텍스트로 포맷. `collection` 은 결과를 가져온 컬렉션 키다."""
    if not results:
        return ""
    lines = [f"### {label}"]
    budget = max_chars
    for r in results:
        r["_source_collection"] = collection
        prefix, source, section = _vdb_source_parts(r, collection)
        src_tag = f"[VDB-{prefix}:{source}-{section}]" if section else f"[VDB-{prefix}:{source}]"
        meta = r.get("metadata") or {}
        meeting = meta.get("meetingId") or meta.get("meeting") or meta.get("meetingNumber")
        meeting_tag = f", meeting={meeting}" if meeting else ""
        header = f"- {src_tag} (score={r['score']:.2f}{meeting_tag})"
        text = r["text"].replace("\n", " ").strip()[:per_item_limit]
        entry = f"{header}\n  {text}"
        if len(entry) > budget:
            entry = entry[:budget] + "..."
        lines.append(entry)
        budget -= len(entry)
        if budget <= 0:
            break
    return "\n".join(lines)


_SECTION_TITLE_KEYWORDS = [
    "블록 요약", "표준화 결정", "기술 상세", "CR 변경", "TR 연구", "구현 권고",
    "임원 요약", "구현 시사점", "구현 로드맵", "Spec 변경",
]


def _strip_leading_heading(text: str) -> str:
    """LLM 출력의 첫 번째 섹션-레벨 제목만 제거."""
    lines = text.strip().split("\n")
    if not lines:
        return text
    first = lines[0]
    is_section_heading = re.match(r'^#{1,4}\s+.*§\d', first)
    is_numbered_section = (
        re.match(r'^#{1,4}\s+\d+\s+', first) and
        any(kw in first for kw in _SECTION_TITLE_KEYWORDS)
    )
    is_bold_section = re.match(r'^\*\*[§\d].*\*\*$', first.strip())
    is_keyword_heading = (
        re.match(r'^#{1,4}\s+', first) and
        any(kw in first for kw in _SECTION_TITLE_KEYWORDS)
    )
    is_plain_section = re.match(r'^§\d', first.strip())
    if is_section_heading or is_numbered_section or is_bold_section or is_keyword_heading or is_plain_section:
        lines = lines[1:]
        while lines and not lines[0].strip():
            lines = lines[1:]
    return "\n".join(lines)


def _clean_empty_latex(text: str) -> str:
    """LLM이 생성한 빈 LaTeX 변수(연속 공백)를 정리."""
    text = re.sub(r'(?<=\S)  +(?=\S)', ' ', text)
    return text


def _fix_truncation(text: str) -> str:
    """LLM 출력이 문장 중간에서 잘린 경우 마지막 불완전 문장을 정리."""
    text = text.rstrip()
    if not text:
        return text
    # 정상 종료 패턴: 마침표/괄호/줄바꿈 등
    if text[-1] in ".다요음됨함니):]\n":
        return text
    # 마지막 완전한 문장까지 잘라냄
    lines = text.rsplit("\n", 1)
    if len(lines) == 2:
        last_line = lines[1].rstrip()
        # 마지막 줄이 불완전하면 제거
        if last_line and last_line[-1] not in ".다요음됨함니):]\n":
            return lines[0].rstrip()
    return text


def _fix_repetition_typos(text: str) -> str:
    """LLM 반복 아티팩트 수정 (예: '미 미치' → '미치', '영향을 미 줄' → '영향을 미칠')."""
    text = re.sub(r'미\s+미치', '미치', text)
    text = re.sub(r'미\s+미칩', '미칩', text)
    text = re.sub(r'미\s+줄\s+수', '미칠 수', text)
    return text


def _validate_vdb_tags(text: str, vdb_results: list[dict],
                       allowed_prefixes: list[str]) -> str:
    """검색 결과와 일치하는 VDB 태그를 확인하고, 미확인 출처는 오류로 알린다."""
    valid = set()
    for result in vdb_results:
        collection = result.get("_source_collection", "")
        if not collection:
            # 글자 수 제한 등으로 프롬프트에 포함되지 않은 검색 결과.
            continue
        prefix, source, section = _vdb_source_parts(result, collection)
        valid.add((prefix, source))
        if section:
            valid.add((prefix, f"{source}-{section}"))
    def check(match):
        prefix, source = match.group(1), match.group(2).strip()
        if prefix not in allowed_prefixes or (prefix, source) not in valid:
            raise ValueError(f"검색 결과에서 확인할 수 없는 출처: {match.group(0)}")
        return match.group(0)
    pattern = r"[\[(]VDB-([A-Za-z]+):([^\]\)]+)[\])]"
    return re.sub(r"  +", " ", re.sub(pattern, check, text))


def _llm_call(prompt: str, max_tokens: int = 8000) -> str:
    """원래 보고서 프롬프트를 승인 CLI로 실행한다."""
    from approved_report_agent import report_call
    return report_call(prompt, max_tokens=max_tokens)


# ═══════════════════════════════════════════════════════════════
#  Neo4j 데이터 수집
# ═══════════════════════════════════════════════════════════════

def get_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=credentials.neo4j_auth())


def fetch_block_agreements(tx, neo4j_regex: str, noise_regex: str,
                           meeting_filter: str | None = None) -> list[dict]:
    """블록 관련 Agreement 조회. 노이즈 필터 + 선택적 미팅 필터."""
    # ★ 최신 우선 원칙: 명시적 요청 없으면 항상 DESC
    where_clause = """
        WHERE a.content =~ $regex
          AND NOT a.content =~ $noise_regex
    """
    params = {"regex": neo4j_regex, "noise_regex": noise_regex}
    if meeting_filter:
        where_clause += "  AND m.meetingNumber = $meeting\n"
        params["meeting"] = meeting_filter

    query = f"""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        {where_clause}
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
    """
    result = tx.run(query, **params)
    return [dict(r) for r in result]


def _observed_count(result, label: str) -> int:
    """count 쿼리의 실제 0건과 조회 응답 누락을 구분한다."""
    record = result.single()
    count = record["cnt"] if record is not None else None
    if type(count) is not int or count < 0:
        raise ValueError(f"{label}: 0 이상의 정수 집계값이 필요합니다.")
    return count


def fetch_block_agreement_count_raw(tx, neo4j_regex: str,
                                    meeting_filter: str | None = None) -> int:
    """noise_regex 적용 전 Agreement 건수 (진단용)."""
    where_clause = "WHERE a.content =~ $regex"
    params = {"regex": neo4j_regex}
    if meeting_filter:
        where_clause += " AND m.meetingNumber = $meeting"
        params["meeting"] = meeting_filter
    result = tx.run(f"""
        MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting)
        {where_clause}
        RETURN count(a) AS cnt
    """, **params)
    return _observed_count(result, "Agreement 원본 건수")


def filter_by_primary_keywords(items: list[dict],
                                primary_keywords: list[str]) -> list[dict]:
    """2단계 필터: content에 primary_keywords 1개 이상 포함된 항목만 남김.
    primary_keywords가 비어있으면 원본 그대로 반환 (하위 호환)."""
    if not primary_keywords:
        return items
    filtered = []
    for item in items:
        content = item.get("searchContent", item.get("content", "")).lower()
        if any(kw.lower() in content for kw in primary_keywords):
            filtered.append(item)
    return filtered


def fetch_block_conclusions(tx, neo4j_regex: str, noise_regex: str,
                            meeting_filter: str | None = None) -> list[dict]:
    """블록 관련 Conclusion/WorkingAssumption 조회."""
    where_clause = """
        WHERE (d:Conclusion OR d:WorkingAssumption)
          AND d.content =~ $regex
          AND NOT d.content =~ $noise_regex
    """
    params = {"regex": neo4j_regex, "noise_regex": noise_regex}
    if meeting_filter:
        where_clause += "  AND m.meetingNumber = $meeting\n"
        params["meeting"] = meeting_filter

    query = f"""
        MATCH (d)-[:MADE_AT]->(m:Meeting)
        {where_clause}
        RETURN CASE WHEN d:WorkingAssumption THEN 'WorkingAssumption' ELSE 'Conclusion' END AS type,
               d.resolutionId AS id,
               m.meetingNumber AS meeting,
               m.meetingNumberInt AS meetingInt,
               d.content AS content,
               d.hasConsensus AS hasConsensus,
               d.agendaItem AS agendaItem
        ORDER BY m.meetingNumberInt DESC
    """
    result = tx.run(query, **params)
    return [dict(r) for r in result]


def _merge_cr_rows(rows: list[dict], canonical_by_name: dict | None = None) -> list[dict]:
    """CR·미팅별로 조회 행을 모으고 Spec별 영향 관계와 연결 메타데이터를 보존한다."""
    grouped = {}
    scalar_fields = ("title", "reasonForChange", "summaryOfChange", "release", "meetingInt")
    for row in rows:
        number = row.get("meetingInt")
        if number is not None and (type(number) is not int or number < 0):
            raise ValueError("CR meetingInt must be a nonnegative integer when present")
        source_meeting = row.get("meeting")
        canonical = source_meeting if canonical_by_name is None else canonical_by_name.get(source_meeting)
        identity = (row.get("crNumber"), canonical)
        if any(not isinstance(value, str) or not value.strip() for value in identity):
            raise ValueError("CR rows require crNumber and a registered meeting identifier")
        if identity not in grouped:
            grouped[identity] = {"row": {**row, "meeting": canonical}, "impacts": {},
                                 "workItems": set(), "crPackIds": set(), "sourceMeetings": set()}
        item = grouped[identity]
        item["sourceMeetings"].add(source_meeting)
        if any(row.get(field) != item["row"].get(field) for field in scalar_fields):
            raise ValueError(f"Conflicting CR metadata: {identity}")
        for field in ("workItems", "sections"):
            values = row.get(field)
            if values is None:
                values = []
            if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                raise ValueError(f"Invalid CR {field}: {identity}")
        item["workItems"].update(value for value in (row.get("workItems") or []) if value)
        pack = row.get("crPackId")
        if pack is not None:
            if not isinstance(pack, str):
                raise ValueError(f"Invalid CR pack identifier: {identity}")
            if pack:
                item["crPackIds"].add(pack)
        spec, relation = row.get("specNumber"), row.get("affectsType")
        if spec is not None or relation is not None:
            if not all(isinstance(value, str) and value.strip() for value in (spec, relation)):
                raise ValueError(f"Invalid CR impact relationship: {identity}")
            item["impacts"].setdefault((spec, relation), set()).update(row.get("sections") or [])
    merged = []
    for item in grouped.values():
        cr = item["row"]
        cr["impacts"] = [{"specNumber": spec, "affectsType": relation, "sections": sorted(sections)}
                         for (spec, relation), sections in sorted(item["impacts"].items())]
        cr["specNumbers"] = sorted({impact["specNumber"] for impact in cr["impacts"]})
        cr["affectsTypes"] = sorted({impact["affectsType"] for impact in cr["impacts"]})
        cr["sections"] = sorted({section for impact in cr["impacts"] for section in impact["sections"]})
        cr["crPackIds"] = sorted(item["crPackIds"])
        cr["workItems"] = sorted(item["workItems"])
        cr["workItem"] = ", ".join(cr["workItems"])
        cr["sourceMeetings"] = sorted(item["sourceMeetings"])
        for scalar, plural in (("specNumber", "specNumbers"), ("affectsType", "affectsTypes"),
                               ("crPackId", "crPackIds")):
            cr[scalar] = ", ".join(cr[plural])
        merged.append(cr)
    return merged


def fetch_block_crs(tx, neo4j_regex: str, noise_regex: str,
                    meeting_filter: str | None = None,
                    context_depth: int = 5) -> dict:
    """블록 관련 CR 목록 + 영향 Section — 시간축 가중 3-Tier.

    Returns:
        {"target": [...], "recent": [...], "history": [...],
         "target_meeting_int": int | None}
    """
    # ★ 최신 우선 원칙: PRESENTED_AT으로 미팅 연결, RELATED_TO로 WI 직접 조인
    result = tx.run("""
        MATCH (cr:CR)-[:PRESENTED_AT]->(m:Meeting)
        WHERE (cr.reasonForChange =~ $regex OR cr.summaryOfChange =~ $regex)
          AND NOT cr.reasonForChange =~ $noise_regex
        OPTIONAL MATCH (cr)-[r:AFFECTS_CORE_SPEC|AFFECTS_TEST_SPEC|AFFECTS_OM_SPEC]->(sp:Spec)
        OPTIONAL MATCH (cr)-[:MODIFIES_SECTION]->(sec:Section)-[:BELONGS_TO_SPEC]->(section_spec:Spec)
        WHERE section_spec.specNumber = sp.specNumber
        OPTIONAL MATCH (cr)-[:BELONGS_TO_CR_PACK]->(pack:CRPack)
        OPTIONAL MATCH (cr)-[:RELATED_TO]->(wi:WorkItem)
        RETURN cr.tdocNumber AS crNumber,
               cr.title AS title,
               cr.reasonForChange AS reasonForChange,
               cr.summaryOfChange AS summaryOfChange,
               cr.releaseName AS release,
               sp.specNumber AS specNumber,
               type(r) AS affectsType,
               collect(DISTINCT sec.sectionNumber) AS sections,
               pack.crPackId AS crPackId,
               m.meetingNumber AS meeting,
               m.meetingNumberInt AS meetingInt,
               collect(DISTINCT wi.workItemCode) AS workItems
        ORDER BY m.meetingNumberInt DESC, cr.tdocNumber DESC
    """, regex=neo4j_regex, noise_regex=noise_regex)
    cr_rows = [dict(r) for r in result]

    # 미팅 필터를 생략하면 조회된 전체 CR을 반환한다.
    if meeting_filter is None:
        return {"target": _merge_cr_rows(cr_rows), "recent": [], "history": [],
                "target_meeting_int": None}

    if not isinstance(meeting_filter, str) or not meeting_filter.strip():
        raise ValueError("A target meeting identifier is required")
    if type(context_depth) is not int or context_depth < 0:
        raise ValueError("context_depth must be a nonnegative integer")

    # CR이 없는 회의도 기간에 포함하고, 숫자가 같은 정규·추가 회의를 구분한다.
    registry = tx.run("""
        MATCH (m:Meeting)
        WHERE m.meetingNumber STARTS WITH 'RAN1#'
        RETURN m.meetingNumber AS meeting,
               coalesce(m.canonicalMeetingNumber, m.meetingNumber) AS canonicalMeeting,
               m.meetingNumberInt AS meetingInt
    """)
    canonical_by_name, ordering = {}, {}
    for record in registry:
        name, canonical, number = record["meeting"], record["canonicalMeeting"], record["meetingInt"]
        if (not all(isinstance(value, str) and value.strip() for value in (name, canonical))
                or type(number) is not int or number < 0):
            raise ValueError("Meeting registry requires identifiers and nonnegative integer ordering")
        if name in canonical_by_name and canonical_by_name[name] != canonical:
            raise ValueError(f"Conflicting canonical meeting identity: {name}")
        if canonical in ordering and ordering[canonical] != number:
            raise ValueError(f"Conflicting meeting ordering: {canonical}")
        canonical_by_name[name] = canonical
        ordering[canonical] = number
    if meeting_filter not in canonical_by_name:
        raise ValueError(f"Target meeting is absent from the Meeting registry: {meeting_filter}")
    target = canonical_by_name[meeting_filter]
    meetings = sorted(ordering, key=lambda name: (ordering[name], name.casefold()), reverse=True)
    target_index = meetings.index(target)
    recent = set(meetings[target_index + 1:target_index + 1 + context_depth])
    rank = {name: index for index, name in enumerate(meetings)}
    tiers = {"target": [], "recent": [], "history": []}
    for cr in _merge_cr_rows(cr_rows, canonical_by_name):
        canonical = cr["meeting"]
        if cr.get("meetingInt") != ordering[canonical] or type(cr.get("meetingInt")) is not int:
            raise ValueError(f"CR meeting ordering disagrees with the registry: {cr['meeting']}")
        if rank[canonical] < target_index:
            continue
        tier = "target" if canonical == target else "recent" if canonical in recent else "history"
        tiers[tier].append(cr)
    for rows in tiers.values():
        rows.sort(key=lambda cr: (-rank[cr["meeting"]], cr["crNumber"]), reverse=True)
    return {**tiers, "target_meeting_int": ordering[target]}


def fetch_block_tdoc_stats(tx, neo4j_regex: str,
                           meeting_filter: str | None = None) -> list[dict]:
    """블록 관련 TDoc 제출 회사 통계."""
    where_clause = "WHERE t.title =~ $regex"
    params = {"regex": neo4j_regex}
    if meeting_filter:
        where_clause += " AND m.meetingNumber = $meeting"
        params["meeting"] = meeting_filter

    query = f"""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting)
        {where_clause}
        OPTIONAL MATCH (t)-[:SUBMITTED_BY]->(c:Company)
        RETURN c.companyName AS company,
               count(t) AS tdocCount,
               collect(DISTINCT m.meetingNumber) AS meetings
        ORDER BY tdocCount DESC
        LIMIT 20
    """
    result = tx.run(query, **params)
    return [dict(r) for r in result]


def fetch_block_tr_connections(tx, neo4j_regex: str) -> list[dict]:
    """블록 관련 TR 연결."""
    result = tx.run("""
        MATCH (tr:TechnicalReport)
        WHERE tr.trTitle =~ $regex OR tr.scope =~ $regex
        OPTIONAL MATCH (tr)-[:HAS_TR_IMPACT]->(ti:TRImpact{evidenceStatus: 'source_verified'})-[:IMPACTS_SPEC]->(sp:Spec)
        RETURN tr.trNumber AS trNumber,
               tr.trTitle AS trTitle,
               tr.releaseName AS release,
               collect(DISTINCT sp.specNumber) AS specs
    """, regex=neo4j_regex)
    return [dict(r) for r in result]


def fetch_meeting_tdoc_count(tx, meeting_filter: str) -> int:
    """미팅의 전체 TDoc 건수 조회 (블록 무관)."""
    result = tx.run("""
        MATCH (t:Tdoc)-[:PRESENTED_AT]->(m:Meeting {meetingNumber: $meeting})
        RETURN count(t) AS cnt
    """, meeting=meeting_filter)
    return _observed_count(result, "미팅 전체 TDoc 건수")


# ═══════════════════════════════════════════════════════════════
#  VectorDB 데이터 수집
# ═══════════════════════════════════════════════════════════════

def collect_block_vdb_data(vdb: VectorDBClient, block_cfg: dict,
                           expanded: dict, meeting_filter: str | None = None) -> dict:
    """블록별 4개 VDB 컬렉션 시맨틱 검색."""
    data = {}
    vdb_queries = expanded["vdb_queries"]

    # 1) TDoc 원문 (tdoc_chunks) — meetingId 필터, 0건 시 필터 없이 재시도
    print("  📄 TDoc 원문 검색 중...")
    tdoc_results = []
    tdoc_filter = {"meetingId": meeting_filter} if meeting_filter else None
    for query in vdb_queries.get("ran1_tdoc_chunks", []):
        results = vdb.search("ran1_tdoc_chunks", query, limit=8, filters=tdoc_filter)
        tdoc_results.extend(results)
    # 미팅 필터로 0건이면 필터 해제하여 재시도 (과거 미팅 TDoc 참조)
    if not tdoc_results and tdoc_filter:
        print("    → 미팅 필터 0건, 필터 없이 재시도...")
        for query in vdb_queries.get("ran1_tdoc_chunks", []):
            results = vdb.search("ran1_tdoc_chunks", query, limit=8)
            tdoc_results.extend(results)
    seen = set()
    unique_tdoc = []
    for r in sorted(tdoc_results, key=lambda x: x["score"], reverse=True):
        tid = r["metadata"].get("tdocNumber", "")
        if tid not in seen:
            seen.add(tid)
            unique_tdoc.append(r)
    data["ran1_tdoc_chunks"] = unique_tdoc[:20]

    # 2) TS 조문 (ts_sections) — 미팅 필터 없음, ts_sections_override로 보강
    print("  📋 TS Section 검색 중...")
    ts_results = []
    for query in vdb_queries.get("ran1_ts_sections", []):
        results = vdb.search("ran1_ts_sections", query, limit=8)
        ts_results.extend(results)
    # ts_sections_override: prefix 기반 추가 검색
    for sec_prefix in expanded.get("ts_sections_override", []):
        # sectionId prefix 기반 검색은 VDB에서 직접 불가 → 시맨틱 쿼리로 대체
        results = vdb.search("ran1_ts_sections", f"TS {sec_prefix} section specification", limit=3)
        ts_results.extend(results)
    seen = set()
    unique_ts = []
    for r in sorted(ts_results, key=lambda x: x["score"], reverse=True):
        sid = f"{r['metadata'].get('specNumber', '')}-{r['metadata'].get('sectionNumber', '')}"
        if sid not in seen:
            seen.add(sid)
            unique_ts.append(r)
    data["ran1_ts_sections"] = unique_ts[:15]

    # 3) CR 변경 본문 (cr_chunks) — meeting 필터, 0건 시 필터 해제
    print("  📝 CR 변경 본문 검색 중...")
    cr_results = []
    cr_filter = {"meeting": meeting_filter} if meeting_filter else None
    for query in vdb_queries.get("ran1_cr_chunks", []):
        results = vdb.search("ran1_cr_chunks", query, limit=8, filters=cr_filter)
        cr_results.extend(results)
    # 미팅 필터로 0건이면 필터 해제하여 재시도
    if not cr_results and cr_filter:
        print("    → CR 미팅 필터 0건, 필터 없이 재시도...")
        for query in vdb_queries.get("ran1_cr_chunks", []):
            results = vdb.search("ran1_cr_chunks", query, limit=8)
            cr_results.extend(results)
    seen = set()
    unique_cr = []
    for r in sorted(cr_results, key=lambda x: x["score"], reverse=True):
        cid = r["metadata"].get("crId", r["metadata"].get("tdocNumber", ""))
        if cid not in seen:
            seen.add(cid)
            unique_cr.append(r)
    data["ran1_cr_chunks"] = unique_cr[:15]

    # 4) TR 연구 (tr_sections) — 미팅 필터 없음 + KG-guided 보강
    print("  📊 TR Section 검색 중...")
    tr_results = []
    for query in vdb_queries.get("ran1_tr_sections", []):
        results = vdb.search("ran1_tr_sections", query, limit=5)
        tr_results.extend(results)
    # KG TR 제목으로 보강 검색 (시맨틱 쿼리가 KG TR과 불일치하는 경우 대비)
    kg_trs = expanded.get("_kg_trs", [])
    if kg_trs:
        for tr_info in kg_trs[:5]:
            tr_num = tr_info.get("trNumber", "")
            tr_title = tr_info.get("trTitle", "")
            if tr_num:
                results = vdb.search("ran1_tr_sections", f"{tr_num} {tr_title}", limit=3)
                tr_results.extend(results)
    # 시맨틱 + KG-guided 모두 0건이면, 블록 이름 기반 확장 검색
    if not tr_results:
        print("    → TR VDB 0건, 블록 키워드 확장 검색...")
        block_name = block_cfg.get("short_name") or block_cfg["name"]
        results = vdb.search("ran1_tr_sections", block_name, limit=5)
        tr_results.extend(results)
    seen = set()
    unique_tr = []
    for r in sorted(tr_results, key=lambda x: x["score"], reverse=True):
        trid = f"{r['metadata'].get('trNumber', '')}-{r['metadata'].get('sectionNumber', '')}"
        if trid not in seen:
            seen.add(trid)
            unique_tr.append(r)
    data["ran1_tr_sections"] = unique_tr[:10]

    return data


# ═══════════════════════════════════════════════════════════════
#  LLM 합성: 섹션별 프롬프트
# ═══════════════════════════════════════════════════════════════

def synthesize_block_summary(block_cfg: dict, kg_data: dict, vdb_data: dict,
                             meeting: str) -> str:
    """§0 블록 요약: 핵심 결정 + 블록 영향."""
    agr_count = len(kg_data["agreements"])
    ffs_count = sum(1 for a in kg_data["agreements"] if a.get("hasFFS"))
    con_count = len(kg_data["conclusions"])
    if not agr_count and not con_count and not kg_data.get("tdoc_stats"):
        return (f"{meeting}의 블록 필터 조회 결과: Agreement 0건, Conclusion/WA 0건, "
                "회사별 TDoc 통계 0건입니다. 조회 범위와 로컬 적재 상태를 확인하세요.")

    block_name = block_cfg["name"]
    short_name = block_cfg["short_name"]

    # 최신 Agreement (최대 15건) 요약
    agr_sample = ""
    for a in kg_data["agreements"][:15]:
        ffs_mark = " [FFS]" if a.get("hasFFS") else ""
        agr_sample += f"- [{a['id']}] ({a['meeting']}) {a['content'][:200]}{ffs_mark}\n"

    # Conclusion 요약
    con_sample = ""
    for c in kg_data["conclusions"][:10]:
        con_sample += f"- [{c['id']}] ({c['meeting']}, {c['type']}) {c['content'][:200]}\n"

    # 회사 통계
    company_text = ""
    for s in kg_data.get("tdoc_stats", [])[:10]:
        company_text += f"- {s['company']}: {s['tdocCount']}건\n"

    prompt = f"""당신은 3GPP RAN1 표준화 전문가이며, 모뎀 {block_name} 블록 담당 엔지니어에게 브리핑합니다.

## 분석 대상
- **미팅**: {meeting}
- **블록**: {block_cfg.get("chain", "")}-{short_name} ({block_name})
- **데이터**: Agreement {agr_count}건 (FFS: {ffs_count}건), Conclusion/WA {con_count}건

## 블록 관련 Agreement (최신 순)
{agr_sample}

## Conclusion / WorkingAssumption
{con_sample}

## 관련 TDoc 제출 회사
{company_text}

## 작성 지침

**중요**: 첫 문장에 반드시 다음 형식으로 시작하세요:
"{meeting}에서 {short_name} 블록에 관련된 Agreement {agr_count}건(FFS {ffs_count}건), Conclusion/WA {con_count}건을 분석한 결과를 요약합니다."
위 숫자({agr_count}, {ffs_count}, {con_count})를 정확히 사용하세요.

다음 3개 소제목으로 작성하세요:

### 핵심 결정
- 제공된 Agreement/Conclusion에서 {short_name} 블록에 영향을 주는 결정을 최대 5개 요약
- 각 항목은 한국어 1문장, 해당 근거 ID 포함
- FFS 포함 여부 표시

### 블록 영향 요약
- 이 결정들이 {block_name} 모뎀 블록 구현에 미치는 영향을 3~4문장으로
- 즉시 착수 가능 항목 vs 대기 필요 항목 구분

### 주요 기고 회사
- 상위 5개 회사의 기고 건수를 입력 집계로 설명
- 회사별 기술 주제는 해당 회사에 연결된 원문·제목 근거가 입력에 있을 때만 제시
- 건수만 제공된 회사의 기술 영역은 추가로 추론하지 않음

**서술 품질 규칙**:
- 결정·회사 통계 0건인 항목은 조회 0건으로 표시하고, 입력에 없는 결정·수치·일정을 보충하지 마세요.
- "~에 영향을 미칩니다", "~를 시사합니다" 등 동일 종결어를 3회 이상 연속 사용 금지
- 사실(fact)과 구현 영향(impact)만 기술. 일반론적 의의 문장 금지

한국어, 합니다/됩니다체. 3GPP 용어는 영어. LaTeX 금지.
섹션 제목(## 등)을 출력하지 마세요. 소제목(### 등)만 포함.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=4000))
    raw = _clean_empty_latex(raw)
    raw = _strip_latex(raw)
    raw = _fix_truncation(raw)
    raw = _fix_repetition_typos(raw)
    return raw


def synthesize_decisions(block_cfg: dict, kg_data: dict, meeting: str) -> str:
    """§1 표준화 결정사항."""
    agreements = kg_data["agreements"]
    conclusions = kg_data["conclusions"]
    if not agreements and not conclusions:
        return f"{meeting}의 블록 필터 조회 결과: Agreement 0건, Conclusion/WA 0건입니다."

    agr_text = ""
    # AGR 25건 이하: 300자/건, 초과 시 150자로 축약하여 전부 포함
    content_limit = 300 if len(agreements) <= 25 else 150
    for a in agreements:
        ffs_mark = " [FFS]" if a.get("hasFFS") else ""
        tdocs = ", ".join(a.get("tdocs", [])[:3])
        agr_text += f"- [{a['id']}] {a['content'][:content_limit]}{ffs_mark}\n  TDocs: {tdocs}\n"

    con_text = ""
    for c in conclusions[:15]:
        consensus = "합의" if c.get("hasConsensus") else "미합의"
        con_text += f"- [{c['id']}] ({c['type']}, {consensus}) {c['content'][:200]}\n"

    ffs_count = sum(1 for a in agreements if a.get("hasFFS"))
    confirmed_count = len(agreements) - ffs_count

    prompt = f"""당신은 3GPP RAN1 표준화 분석가입니다.

{meeting}에서 **{block_cfg['short_name']}** 블록 관련 표준화 결정사항을 분석하세요.

## 데이터 요약
- Agreement: {len(agreements)}건 (확정: {confirmed_count}건, FFS 포함: {ffs_count}건)
- Conclusion/WA: {len(conclusions)}건

## Agreement 목록 (최신 순)
{agr_text}

## Conclusion / WorkingAssumption
{con_text}

## 작성 지침

다음 소제목으로 구성하세요:

### 확정된 결정사항
- FFS가 없는 Agreement를 기능/주제별로 그룹핑
- 그룹과 항목 수는 제공된 결정의 범위에 맞추고, 각 항목에 ID 인용
- {block_cfg['name']} 구현 관점에서 **무엇이 결정되었는지** 1줄 요약 (구현 상세는 §3/§5에서 다룸)
- **중요**: 위 목록의 모든 Agreement ID를 최소 1회 인용하세요. 유사한 Agreement는 그룹핑하여 효율적으로 서술합니다.
- 블록과 관련성이 낮은 Agreement는 "간접 관련"으로 표기하고 1줄 이내로 축약

### FFS 미확정 항목
- FFS 포함 Agreement {ffs_count}건을 나열
- 각 항목의 미확정 사항과 구현 대기 사유
- 0건이면 "FFS 포함 항목 없음"으로 한 줄 기술. 추측적 해석 붙이지 말 것

### Conclusion/WA 동향
- 주요 Conclusion의 합의/미합의 상태와 블록 영향
- 0건이면 "해당 없음"으로 한 줄 기술. 0건인 이유를 추측하지 말 것

**서술 품질 규칙**:
- "~에 영향을 미칩니다", "~를 시사합니다" 등 동일 종결어를 3회 이상 연속 사용 금지
- 사실(fact)과 구현 영향(impact)만 기술. 일반론적 의의 문장 금지
- **Agreement ID 형식**: 반드시 데이터에 나온 원래 ID를 그대로 사용 (예: AGR-122b-11.3.1-003). ID를 임의로 축약하거나 접두사를 생략하지 말 것

모든 주장에 Agreement/Conclusion ID 인용. 한국어, 합니다/됩니다체. LaTeX 금지.
섹션 제목(## 등) 출력 금지. 소제목(### 등)만 포함.
"""
    max_tok = 5000 if len(agreements) <= 25 else 7000
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=max_tok))
    raw = _clean_empty_latex(raw)
    raw = _strip_latex(raw)
    raw = _fix_truncation(raw)
    raw = _fix_repetition_typos(raw)
    return raw


def synthesize_technical_detail(block_cfg: dict, vdb_data: dict, meeting: str,
                                all_vdb_results: list[dict] | None = None) -> str:
    """§2 기술 상세: VDB 기반 Spec 조문 + 원문."""
    if not vdb_data.get("ran1_ts_sections") and not vdb_data.get("ran1_tdoc_chunks"):
        return ("이번 보고서의 기술 상세 입력은 TS 조문 0건, TDoc 원문 0건입니다. "
                "해당 원문을 로컬에 적재하고 VectorDB 검색을 실행하면 근거 기반 분석을 추가할 수 있습니다.")
    ts_context = _format_vdb_results(vdb_data.get("ran1_ts_sections", []), "현행 TS 조문 (ts_sections)", max_chars=8000, per_item_limit=1000, collection="ran1_ts_sections")
    tdoc_context = _format_vdb_results(vdb_data.get("ran1_tdoc_chunks", []), "TDoc 원문 (tdoc_chunks)", max_chars=8000, per_item_limit=1000, collection="ran1_tdoc_chunks")

    glossary = block_cfg.get("block_glossary", {})
    glossary_text = "\n".join(f"- **{k}**: {v}" for k, v in glossary.items())

    prompt = f"""당신은 3GPP Physical Layer 전문가입니다.

**{block_cfg['short_name']}** ({block_cfg['name']}) 블록 관련 기술 상세를 작성하세요.

## 블록 용어집
{glossary_text}

## 현행 TS Spec 조문 (VectorDB 검색)
{ts_context}

## TDoc 원문 발췌 (VectorDB 검색)
{tdoc_context}

## 작성 지침

다음 소제목으로 구성하세요:

### Spec 현행 규정
- 검색 원문에서 확인한 {block_cfg['name']} 블록 관련 TS 규정만 서술
- 각 항목에 [VDB-TS:*] 출처 태그 인용

### TDoc 기술 동향
- 검색된 TDoc의 미팅 정보를 확인하고 블록 관련 기술 제안/논의를 서술
- {meeting} 외 미팅의 문서를 인용할 때는 해당 미팅을 명시하고 [VDB-TDoc:*] 출처 태그 인용

### 구현 기술 포인트
- 검색 원문이 뒷받침하는 모뎀 구현 고려사항을 서술
- 각 항목에 관련 VDB 출처 태그 인용

**근거 범위**: 항목 수와 분량은 입력 원문의 범위에 맞추세요. 빈 자료는 조회 0건으로 표시하고,
입력에 없는 규정·제안·수치·미팅·결정 이유를 보충하지 마세요.
**마무리 필수**: 반드시 마지막 문장을 완성하고 마침표로 종료하세요.

**서술 품질 규칙**:
- "~에 영향을 미칩니다", "~를 시사합니다", "~에 기여합니다" 등 동일 종결어를 3회 이상 연속 사용 금지
- 사실(fact)과 구현 영향(impact)만 기술. "이는 ~에 기여합니다" 류의 일반론적 의의 문장 금지
- 구현 기술 포인트는 **제공된 Spec·TDoc 원문이 함께 뒷받침하는 해석**으로 작성. 근거가 한 유형에만 있으면 해당 출처의 범위를 명시

[VDB-*] 출처 태그 인용. 한국어, 합니다/됩니다체. 3GPP 용어 영어. LaTeX 금지.
섹션 제목(## 등) 출력 금지. 소제목(### 등)만 포함.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=9000))
    raw = _clean_empty_latex(raw)
    raw = _strip_latex(raw)
    # 실제 검색 결과와 출처 태그가 일치해야 보고서를 저장한다.
    if all_vdb_results is None:
        all_vdb_results = vdb_data.get("ran1_ts_sections", []) + vdb_data.get("ran1_tdoc_chunks", [])
    raw = _validate_vdb_tags(raw, all_vdb_results, ["TS", "TDoc", "CR", "TR"])
    raw = _fix_truncation(raw)
    raw = _fix_repetition_typos(raw)
    return raw


def _build_tiered_cr_text(crs_tiered: dict) -> tuple[str, int]:
    """시간축 3-Tier CR 목록을 LLM 프롬프트용 텍스트로 변환.

    Returns:
        (cr_text, total_count)
    """
    target = crs_tiered.get("target", [])
    recent = crs_tiered.get("recent", [])
    history = crs_tiered.get("history", [])
    total = len(target) + len(recent) + len(history)

    parts = []

    # Tier 1: 타겟 미팅 — 상세 (상위 20건, title + reason + release + workItem)
    if target:
        lines = []
        for cr in target[:20]:
            title = (cr.get("title") or "")[:100]
            reason = (cr.get("reasonForChange") or cr.get("summaryOfChange") or "")[:120]
            sections = ", ".join(cr.get("sections", [])[:5])
            release = cr.get("release") or "(미표기)"
            spec = cr.get("specNumber") or "(미표기)"
            wi = cr.get("workItem") or ""
            meeting = cr.get("meeting") or ""
            wi_tag = f", WI: {wi}" if wi else ""
            lines.append(
                f"- **{cr['crNumber']}** [{meeting}]: {title}\n"
                f"  Reason: {reason}\n"
                f"  Spec: {spec}, Release: {release}{wi_tag}, Sections: {sections}")
            for impact in cr.get("impacts", []):
                impact_sections = ", ".join(impact["sections"]) or "(미표기)"
                lines.append(f"  - {impact['specNumber']} ({impact['affectsType']}): {impact_sections}")
        extra = f" (상위 20/{len(target)}건 표시)" if len(target) > 20 else ""
        parts.append(f"### 이번 미팅 CR ({len(target)}건){extra} — 최우선 분석 대상\n" + "\n".join(lines))

    # Tier 2: 최근 미팅 — 요약 (상위 15건, title + release + workItem)
    if recent:
        lines = []
        for cr in recent[:15]:
            title = (cr.get("title") or "")[:80]
            release = cr.get("release") or ""
            spec = cr.get("specNumber") or ""
            wi = cr.get("workItem") or ""
            meeting = cr.get("meeting") or ""
            wi_tag = f", WI: {wi}" if wi else ""
            lines.append(f"- {cr['crNumber']} [{meeting}] {release}{wi_tag}: {title} (Spec: {spec})")
        extra = f" (상위 {min(15, len(recent))}/{len(recent)}건 표시)" if len(recent) > 15 else ""
        parts.append(f"### 최근 미팅 CR ({len(recent)}건){extra} — 맥락 참조\n" + "\n".join(lines))

    # Tier 3: 이력 — 간략 목록 (상위 10건, release + workItem 요약)
    if history:
        lines = []
        for cr in history[:10]:
            release = cr.get("release") or ""
            spec = cr.get("specNumber") or ""
            wi = cr.get("workItem") or ""
            meeting = cr.get("meeting") or ""
            wi_tag = f" WI:{wi}" if wi else ""
            lines.append(f"- {cr['crNumber']} [{meeting}] {release}{wi_tag} (Spec: {spec})")
        extra = f" (상위 10/{len(history)}건 표시)" if len(history) > 10 else ""
        parts.append(f"### 과거 이력 CR ({len(history)}건){extra} — 배경 참조\n" + "\n".join(lines))

    # Fallback: 전체 0건이면 빈 텍스트
    if not parts:
        return "", 0

    # Fallback: 타겟 0건이면 최근을 주분석 대상으로 승격 안내
    if not target and recent:
        parts.insert(0, "> ⚠️ 이번 미팅 관련 CR이 없으므로, 최근 미팅 CR을 주 분석 대상으로 사용합니다.\n")

    return "\n\n".join(parts), total


def synthesize_cr_impact(block_cfg: dict, kg_data: dict, vdb_data: dict,
                         all_vdb_results: list[dict] | None = None) -> str:
    """§3 CR 변경 영향 — 시간축 가중 분석."""
    crs_tiered = kg_data.get("crs_tiered", {})
    target = crs_tiered.get("target", [])
    recent = crs_tiered.get("recent", [])
    history = crs_tiered.get("history", [])
    total = len(target) + len(recent) + len(history)

    if total == 0:
        return "(블록 관련 CR 없음)"

    cr_text, _ = _build_tiered_cr_text(crs_tiered)
    cr_vdb = _format_vdb_results(vdb_data.get("ran1_cr_chunks", []), "CR 변경 본문 (cr_chunks)", collection="ran1_cr_chunks")

    # 시간축 분석 지시 구성
    if target:
        time_instruction = (
            "**시간축 분석 원칙**: 이번 미팅 CR을 최우선으로 상세 분석하세요. "
            "최근 미팅 CR은 변경 흐름의 맥락으로 참조하고, "
            "과거 이력은 필요시 배경으로만 언급합니다."
        )
    elif recent:
        time_instruction = (
            "**시간축 분석 원칙**: 이번 미팅 관련 CR 조회는 0건입니다. "
            "최근 미팅 CR을 분석하고 해당 미팅을 명시하세요. "
            "과거 이력은 배경으로 참조합니다."
        )
    else:
        time_instruction = (
            "**시간축 분석 원칙**: 이번 미팅과 최근 미팅 CR 조회는 각각 0건입니다. "
            "제공된 과거 이력만 해당 미팅을 명시해 분석하세요."
        )

    prompt = f"""당신은 3GPP Spec 변경 이력 분석가입니다.

**{block_cfg['short_name']}** ({block_cfg['name']}) 블록 관련 CR 변경이 구현에 미치는 영향을 분석하세요.

{time_instruction}

## CR 목록 (총 {total}건, 시간축 구분)
{cr_text}

## CR 변경 본문 (VectorDB 검색)
{cr_vdb}

## 작성 지침

다음 소제목으로 구성하세요:

### Release / Work Item별 분류
- CR을 **Release(Rel-18/19/20 등) → Work Item(WI 코드) → 세부 Feature** 계층으로 그룹핑
- 각 그룹 내에서 변경 방향성을 1~2줄로 요약 ("정교화"라는 단어 반복 사용 금지)
- WI 코드가 있으면 반드시 표기 (예: NR_MIMO_Ph5-Core)
- **TEI도 정식 Work Item 코드임**: TEI17, TEI18, TEI19 등은 "WI 코드 없음"이 아니라 해당 WI 그룹으로 분류할 것
- WI 코드의 정식 명칭을 모르면 코드만 표기. 임의로 약어를 풀어쓰지 말 것 (예: "TEI19 (Technical...)" ❌ → "TEI19" ✅)
- WI 코드가 정말 없는 CR만 "WI 미지정" 그룹으로 분류

### 시간축 변경 흐름
- 이번 미팅 CR과 최근 미팅 CR 간의 연속성/변화 추이
- 동일 WI 내에서 미팅별로 어떤 진전이 있었는지
- **데이터에 기반하지 않은 추측("~일 것으로 예상", "~로 해석됩니다") 금지. 실제 CR 번호와 내용을 인용할 것**
- 이번 미팅 CR이 0건이면 "이번 미팅에서 이 블록 관련 CR은 없습니다"라고 사실만 기술하고, 최근 미팅 CR을 "이번 미팅 CR"로 오분류하지 말 것

**[필수 인용 규칙]**: CR 변경 본문(VDB 검색) 참조 시 반드시 [VDB-CR:specNumber-sectionNumber] 태그를 붙이세요.
예: "PDSCH 스케줄링 절차가 수정됩니다 [VDB-CR:38.214-5.1.2]."
검색 결과에 있는 출처 태그만 인용하세요. CR 원문 검색 결과가 비어 있으면 KG의 CR 메타데이터를
근거로 분석하고, 원문 확인이 필요한 항목을 구분하세요. 인용 개수를 채우기 위한 출처 생성은 금지합니다.

### 구현 영향 분석
- 블록과 **직접 관련 있는** CR을 최대 5개 상세 분석. 블록과 관련 없는 CR은 분석하지 말 것
- 변경이 필요한 모듈/기능 식별
- 각 분석 항목에 CR 변경 본문(VDB 검색)의 구체적 내용을 [VDB-CR:*] 태그와 함께 인용

**근거 범위**: 항목 수와 분량은 제공된 CR 메타데이터와 원문에 맞추세요.
입력에 없는 변경 내용·수치·일정·구현 요구를 보충하지 마세요.
**마무리 필수**: 반드시 마지막 문장을 완성하고 마침표로 종료하세요.

**서술 품질 규칙**:
- "~에 영향을 미칩니다", "~를 시사합니다", "~에 기여합니다" 등 동일 종결어를 3회 이상 연속 사용 금지
- 사실(fact)과 구현 영향(impact)만 기술. "이는 ~에 기여합니다" 류의 일반론적 의의 문장 금지

한국어, 합니다/됩니다체. LaTeX 금지.
섹션 제목(## 등) 출력 금지. 소제목(### 등)만 포함.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=5000))
    raw = _clean_empty_latex(raw)
    raw = _strip_latex(raw)
    raw = _fix_truncation(raw)
    raw = _fix_repetition_typos(raw)
    # VDB 태그 검증
    if all_vdb_results is None:
        all_vdb_results = vdb_data.get("ran1_cr_chunks", [])
    raw = _validate_vdb_tags(raw, all_vdb_results, ["CR", "TS", "TDoc", "TR"])
    return raw


def synthesize_tr_research(block_cfg: dict, kg_data: dict, vdb_data: dict,
                           all_vdb_results: list[dict] | None = None) -> str:
    """§4 TR 연구 시사점."""
    trs = kg_data.get("trs", [])
    if not trs:
        return "(블록 관련 TR 없음)"

    tr_text = ""
    for tr in trs:
        tr_text += f"- **{tr['trNumber']}**: {tr['trTitle']} (Release: {tr.get('release', 'N/A')})\n"
        if tr.get("specs"):
            tr_text += f"  관련 Spec: {', '.join(tr['specs'])}\n"

    if not vdb_data.get("ran1_tr_sections"):
        return (tr_text + "\n이번 보고서의 TR 원문 입력은 0건입니다. "
                "위 목록은 KG의 TR 메타데이터이며, 원문을 적재·검색하면 연구 내용 분석을 추가할 수 있습니다.")

    tr_vdb_chars = 6000 if len(trs) <= 3 else 4000
    tr_vdb = _format_vdb_results(vdb_data.get("ran1_tr_sections", []), "TR 연구 원문 (tr_sections)", max_chars=tr_vdb_chars, per_item_limit=1000, collection="ran1_tr_sections")

    prompt = f"""당신은 3GPP 기술 보고서(TR) 분석 전문가입니다.

**{block_cfg['short_name']}** ({block_cfg['name']}) 블록 관련 TR 연구 결과의 구현 시사점을 분석하세요.

## 관련 TR ({len(trs)}건)
{tr_text}

## TR 원문 검색 결과 (VectorDB)
{tr_vdb}

## 작성 지침

다음 소제목으로 구성하세요:

### TR별 연구 결과
- **VDB 검색 결과([VDB-TR:*] 태그)가 있는 TR만 분석** (원문에서 확인한 블록과의 구체적 연관 포함)
- VDB 검색 결과가 없는 TR은 **TR 번호와 제목만 1줄로 나열** (일반론적 배경 설명 금지)
- 검색 원문에서 확인한 연구 배경·방법·조건·결론을 자료 범위에 맞추어 서술
- 반드시 [VDB-TR:*] 출처 태그 인용. 데이터에 없는 TR 번호 추측 금지

### 구현 시사점
- 검색 원문이 뒷받침하는 {block_cfg['name']} 모뎀 블록 구현 고려사항을 서술
- 각 항목에 관련 TR 번호와 [VDB-TR:*] 태그를 함께 인용
- 추측("~할 수 있을 것입니다", "~일 가능성이 있습니다") 금지. VDB 원문에 기반한 사실만 기술

**서술 품질 규칙**:
- "~에 영향을 미칩니다", "~를 시사합니다" 등 동일 종결어를 3회 이상 연속 사용 금지
- 사실(fact)과 구현 영향(impact)만 기술. 일반론적 의의 문장 금지

**근거 범위**: 항목 수와 분량은 입력 원문의 범위에 맞추고, 원문에 없는 조건·결과·수치를 보충하지 마세요.
**마무리 필수**: 반드시 마지막 문장을 완성하고 마침표로 종료하세요.

한국어, 합니다/됩니다체. LaTeX 금지. 섹션 제목(## 등) 출력 금지. 소제목(### 등)만 포함.
"""
    tr_max_tokens = 7000 if len(trs) <= 2 else 5500
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=tr_max_tokens))
    raw = _clean_empty_latex(raw)
    raw = _strip_latex(raw)
    # VDB 태그 검증
    if all_vdb_results is None:
        all_vdb_results = vdb_data.get("ran1_tr_sections", [])
    raw = _validate_vdb_tags(raw, all_vdb_results, ["TR", "TS", "TDoc", "CR"])
    raw = _fix_truncation(raw)
    raw = _fix_repetition_typos(raw)
    return raw


def synthesize_implementation_rec(block_cfg: dict, kg_data: dict, meeting: str) -> str:
    """§5 구현 권고: 블록 구현 우선순위 + 리스크."""
    agreements = kg_data["agreements"]
    pending = [c for c in kg_data["conclusions"] if not c.get("hasConsensus")]
    if not agreements and not pending:
        return (f"{meeting}의 구현 권고 입력은 Agreement 0건, 미합의 Conclusion 0건입니다. "
                "해당 결정을 로컬에 적재하면 결정 근거와 연결된 구현 권고를 작성할 수 있습니다.")
    ffs_items = [a for a in agreements if a.get("hasFFS")]
    confirmed = [a for a in agreements if not a.get("hasFFS")]

    confirmed_text = ""
    for a in confirmed[:10]:
        confirmed_text += f"- [{a['id']}] {a['content'][:200]}\n"

    ffs_text = ""
    for a in ffs_items:
        ffs_text += f"- [{a['id']}] {a['content'][:200]}\n"

    # 미합의 Conclusion
    pending_text = ""
    for c in pending[:5]:
        pending_text += f"- [{c['id']}] ({c['type']}) {c['content'][:200]}\n"

    prompt = f"""당신은 반도체 모뎀기획 전문가이며, {block_cfg['name']} 블록의 구현 권고를 수립합니다.

## {meeting} 블록 관련 데이터
- 확정 Agreement: {len(confirmed)}건
- FFS Agreement: {len(ffs_items)}건
- 미합의 Conclusion: {len(pending)}건

## 확정 Agreement (구현 착수 가능)
{confirmed_text}

## FFS Agreement (대기 필요)
{ffs_text}

## 미합의 Conclusion
{pending_text}

## 작성 지침

다음 소제목으로 구성하세요:

### 구현 우선순위
- {block_cfg['short_name']} 블록에서 즉시 착수 가능한 구현 항목 (확정 기반)
- 우선순위 높음/중간/낮음 분류, 각 항목에 **근거 ID + 핵심 요약 1줄**만 기술 (상세 분석은 §1/§3에서 이미 수행됨)

### 대기 항목
- FFS 해소 또는 다음 미팅 결과를 기다려야 하는 항목
- 임시 구현 방안이 있으면 제안

### 리스크
- FFS 항목({len(ffs_items)}건)과 미합의 Conclusion이 구현에 미치는 리스크
- 각 리스크의 영향도(높음/중간/낮음)와 대응 전략

### 액션 아이템
- 입력 결정에서 도출되는 **구체적 행동**을 작성 (구현 우선순위와 내용 중복 금지)
- 형식: "~을 검토/구현/테스트하라" 식의 명령형 + 관련 ID
- 구현 우선순위 섹션에서 이미 다룬 항목을 반복하지 말 것

**서술 품질 규칙**:
- "~에 영향을 미칩니다", "~를 시사합니다" 등 동일 종결어를 3회 이상 연속 사용 금지
- 사실(fact)과 구현 영향(impact)만 기술. 일반론적 의의 문장 금지
- **Agreement ID 형식**: 반드시 데이터에 나온 원래 ID를 그대로 사용 (예: AGR-122b-11.3.1-003). ID를 임의로 축약하거나 접두사를 생략하지 말 것
- 항목 수는 제공된 결정의 범위에 맞추고, 입력에 없는 결정·수치·일정·요구사항을 보충하지 마세요.

한국어, 합니다/됩니다체. LaTeX 금지. 섹션 제목(## 등) 출력 금지. 소제목(### 등)만 포함.
"""
    raw = _strip_leading_heading(_llm_call(prompt, max_tokens=5000))
    raw = _clean_empty_latex(raw)
    raw = _strip_latex(raw)
    raw = _fix_truncation(raw)
    raw = _fix_repetition_typos(raw)
    return raw


# ═══════════════════════════════════════════════════════════════
#  부록 생성
# ═══════════════════════════════════════════════════════════════

def _strip_latex(text: str) -> str:
    """표시용 수식 마크업을 정리하고 해석하지 못한 명령은 원문으로 남긴다."""
    return strip_math_markup(text)


def build_appendix_agreements(agreements: list[dict]) -> str:
    """부록 A: Agreement 전체 목록."""
    lines = ["## 부록 A: 블록 관련 Agreement 전체 목록\n"]
    lines.append(f"총 {len(agreements)}건\n")
    lines.append("> **FFS 열 범례**: ✅ 확정 (FFS 없음) | ⚠️ 미확정 사항 포함 (For Further Study)\n")
    lines.append("| # | ID | 미팅 | FFS | 내용 (200자) |")
    lines.append("|---|-----|------|-----|-------------|")
    for i, a in enumerate(agreements, 1):
        ffs = "⚠️" if a.get("hasFFS") else "✅"
        content = _strip_latex(a["content"][:200]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {i} | {a['id']} | {a['meeting']} | {ffs} | {content} |")
    return "\n".join(lines)


def build_appendix_conclusions(conclusions: list[dict]) -> str:
    """부록 B: Conclusion/WA 전체 목록."""
    lines = ["## 부록 B: 블록 관련 Conclusion / WorkingAssumption 전체 목록\n"]
    lines.append(f"총 {len(conclusions)}건\n")
    lines.append("> **합의 열 범례**: ✅ 참여사 간 합의 완료 | ⬜ 미합의 (향후 재논의 가능)\n")
    lines.append("| # | ID | 미팅 | 유형 | 합의 | 내용 (200자) |")
    lines.append("|---|-----|------|------|------|-------------|")
    for i, c in enumerate(conclusions, 1):
        consensus = "✅" if c.get("hasConsensus") else "⬜"
        content = _strip_latex(c["content"][:200]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {i} | {c['id']} | {c['meeting']} | {c['type']} | {consensus} | {content} |")
    return "\n".join(lines)


_VDB_LABEL_MAP = {
    "ran1_ts_sections": "TS Section 검색 결과",
    "ran1_cr_chunks": "CR 변경 본문 검색 결과",
    "ran1_tr_sections": "TR Section 검색 결과",
    "ran1_tdoc_chunks": "TDoc 원문 검색 결과",
}


def build_appendix_vdb(vdb_data: dict) -> str:
    """부록 C: VDB 검색 결과 원문."""
    lines = ["## 부록 C: VectorDB 검색 원문\n"]
    for key in ["ran1_tdoc_chunks", "ran1_ts_sections", "ran1_cr_chunks", "ran1_tr_sections"]:
        results = vdb_data.get(key, [])
        if results:
            label = _VDB_LABEL_MAP[key]
            lines.append(_format_vdb_results(results, label, max_chars=8000, collection=key))
            lines.append("")
    if len(lines) == 1:
        lines.append("(VDB 검색 결과 없음)")
    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════
#  보고서 조립
# ═══════════════════════════════════════════════════════════════

def _demote_headings(text: str) -> str:
    """LLM 출력에서 ## 수준 헤딩을 ### 로 강등 (보고서 구조 보호)."""
    lines = text.split("\n")
    result = []
    for line in lines:
        if line.startswith("## ") and not line.startswith("### "):
            result.append("#" + line)  # ## → ###
        else:
            result.append(line)
    return "\n".join(result)


def _repair_agreement_ids(text: str, agreement_ids) -> str:
    """Expand a shortened ID only when the supplied sources identify one match."""
    candidates: dict[str, set[str]] = {}
    for identifier in agreement_ids:
        parts = identifier.split("-", 2)
        if len(parts) == 3:
            candidates.setdefault(parts[2], set()).add(identifier)

    def replace(match):
        matches = candidates.get(match.group(1), set())
        return next(iter(matches)) if len(matches) == 1 else match.group(0)

    return re.sub(r'(?<![\w-])AGR-(\d+\.\d+[\.\d]*-\d+)(?![\w.-])', replace, text)


def assemble_block_report(block_id: str, block_cfg: dict, meeting: str,
                          kg_data: dict, vdb_data: dict, sections: dict,
                          expanded: dict, now: datetime, *, vdb_skipped: bool = False) -> str:
    """최종 보고서 마크다운 조립."""
    # LLM 출력의 ## 헤딩을 ### 로 강등 (보고서 §N 구조와 충돌 방지)
    sections = {k: _demote_headings(v) for k, v in sections.items()}

    agr_count = len(kg_data["agreements"])
    ffs_count = sum(1 for a in kg_data["agreements"] if a.get("hasFFS"))
    con_count = len(kg_data["conclusions"])
    _ct = kg_data.get("crs_tiered", {})
    cr_target = len(_ct.get("target", []))
    cr_recent = len(_ct.get("recent", []))
    cr_history = len(_ct.get("history", []))
    cr_total = cr_target + cr_recent + cr_history
    tr_count = len(kg_data.get("trs", []))
    total_tdoc = kg_data.get("total_tdoc_count", 0)
    used_collections = [name for name, rows in vdb_data.items() if rows]
    if vdb_skipped:
        data_sources = "Neo4j KG / VectorDB 검색 건너뜀 (--no-vectordb)"
    elif used_collections:
        data_sources = "Neo4j KG + Qdrant VectorDB: " + ", ".join(used_collections)
    else:
        data_sources = "Neo4j KG / VectorDB 검색 결과 0건"

    # 블록 용어집
    glossary = block_cfg.get("block_glossary", {})
    glossary_table = "| 약어 | 정의 |\n|------|------|\n"
    for k, v in glossary.items():
        glossary_table += f"| {k} | {v} |\n"

    # 핵심 키워드
    primary_keywords = block_cfg.get("primary_keywords", [])

    report = f"""# {meeting} {block_cfg['short_name']} 블록 표준화 영향 분석 보고서

> **생성일시**: {now.strftime("%Y-%m-%d %H:%M")}
> **블록**: {block_id} — {block_cfg['name']}
> **체인**: {block_cfg.get('chain', '')} Chain
> **미팅**: {meeting}
> **데이터 소스**: {data_sources}

> ### 데이터 규모
>
> | 항목 | 건수 |
> |------|------|
> | 블록 관련 Agreement | {agr_count}건 (FFS: {ffs_count}건) |
> | Conclusion/WA | {con_count}건 |
> | 관련 CR | 총 {cr_total}건 (이번 미팅 {cr_target} / 최근 {cr_recent} / 이력 {cr_history}) |
> | 관련 TR | {tr_count}건 |
> | 미팅 전체 TDoc | {total_tdoc}건 |
> | TDoc 원문 검색 | {len(vdb_data.get('ran1_tdoc_chunks', []))}건 |
> | TS 조문 검색 | {len(vdb_data.get('ran1_ts_sections', []))}건 |
> | CR 변경 본문 검색 | {len(vdb_data.get('ran1_cr_chunks', []))}건 |
> | TR 연구 검색 | {len(vdb_data.get('ran1_tr_sections', []))}건 |

> ### 키워드 매핑
> - **핵심 키워드**: {', '.join(primary_keywords)}
> - **ts_sections_override**: {', '.join(expanded.get('ts_sections_override', [])[:5])}{'...' if len(expanded.get('ts_sections_override', [])) > 5 else ''}
>
> ### CR 시간축 분석 기준
> - **이번 미팅** ({cr_target}건): {meeting} — 최우선 상세 분석
> - **최근 미팅** ({cr_recent}건): Meeting 목록의 직전 5개 회의 (정본 ID 기준) — 맥락 참조
> - **과거 이력** ({cr_history}건): 그 이전 전체 — 배경 참조
> - CR의 Work Item(WI) 정보는 KG 관계 (CR)-[:RELATED_TO]->(WorkItem) 기반

---

## 용어 정의

{glossary_table}

---

## §0 블록 요약

{sections['block_summary']}

---

## §1 표준화 결정사항

{sections['decisions']}

---

## §2 기술 상세

{sections['technical']}

---

## §3 CR 변경 영향

{sections['cr_impact']}

---

## §4 TR 연구 시사점

{sections['tr_research']}

---

## §5 구현 권고

{sections['implementation']}

---

{build_appendix_agreements(kg_data['agreements'])}

---

{build_appendix_conclusions(kg_data['conclusions'])}

---

{build_appendix_vdb(vdb_data)}

---

> **생성 스크립트**: `scripts/capability/answer/reports/generate_block_report.py`
> **블록 설정**: `ontology/config/block_keyword_mapping.json` → `{block_id}`
"""
    return _repair_agreement_ids(report, {a["id"] for a in kg_data.get("agreements", [])})


# ═══════════════════════════════════════════════════════════════
#  메인
# ═══════════════════════════════════════════════════════════════

def generate_one_block(block_id: str, meeting: str, args) -> str:
    """단일 블록 보고서 생성. 파일 경로 반환."""
    now = datetime.now()
    block_cfg = load_block_config(block_id)

    print(f"\n{'='*60}")
    print(f"  {block_id}: {block_cfg['short_name']} ({block_cfg['name']})")
    print(f"  미팅: {meeting}")
    print(f"{'='*60}")

    # ── 키워드 확장 ──
    print("\n🔑 키워드 확장 중...")
    expanded = expand_block_keywords(block_cfg)
    print(f"  domain_keys: {block_cfg.get('domain_keys', [])}")
    print(f"  domain_vocab 확장 용어: {len(expanded['domain_terms'])}개")
    if expanded['domain_terms'][:5]:
        print(f"  샘플: {expanded['domain_terms'][:5]}")
    print(f"  neo4j_regex (base only): {expanded['neo4j_regex'][:80]}...")
    if expanded['noise_regex']:
        print(f"  noise_regex: {expanded['noise_regex'][:80]}...")
    else:
        print(f"  noise_regex: (없음)")

    # ── 1. Neo4j 데이터 수집 ──
    print("\n📊 Neo4j 데이터 수집 중...")
    driver = get_driver()
    kg_data = {}
    neo4j_regex = expanded["neo4j_regex"]
    noise_regex = expanded["noise_regex"]

    with closing(driver), driver.session(default_access_mode=READ_ACCESS) as session:
        # noise_regex 적용 전 건수 (진단용)
        raw_agr_count = session.execute_read(
            fetch_block_agreement_count_raw, neo4j_regex, meeting)

        print("  → Agreement 조회...")
        raw_agreements = session.execute_read(
            fetch_block_agreements, neo4j_regex, noise_regex, meeting)
        noise_filtered = raw_agr_count - len(raw_agreements)
        primary_kw = expanded.get("primary_keywords", [])
        kg_data["agreements"] = filter_by_primary_keywords(raw_agreements, primary_kw)
        primary_filtered = len(raw_agreements) - len(kg_data["agreements"])
        print(f"    {len(kg_data['agreements'])}건 (noise: {noise_filtered}건, primary: {primary_filtered}건 제외 / 원본: {raw_agr_count}건)")

        print("  → Conclusion/WA 조회...")
        raw_conclusions = session.execute_read(
            fetch_block_conclusions, neo4j_regex, noise_regex, meeting)
        kg_data["conclusions"] = filter_by_primary_keywords(raw_conclusions, primary_kw)
        con_primary_filtered = len(raw_conclusions) - len(kg_data["conclusions"])
        print(f"    {len(kg_data['conclusions'])}건 (primary 제외: {con_primary_filtered}건)")

        print("  → CR 조회 (시간축 3-Tier)...")
        kg_data["crs_tiered"] = session.execute_read(
            fetch_block_crs, neo4j_regex, noise_regex, meeting)
        _t = kg_data["crs_tiered"]
        print(f"    이번 미팅: {len(_t['target'])}건 | 최근: {len(_t['recent'])}건 | 이력: {len(_t['history'])}건")

        print("  → TDoc 통계 조회...")
        kg_data["tdoc_stats"] = session.execute_read(
            fetch_block_tdoc_stats, neo4j_regex, meeting)
        print(f"    {len(kg_data['tdoc_stats'])}개 회사")

        print("  → TR 연결 조회...")
        kg_data["trs"] = session.execute_read(
            fetch_block_tr_connections, neo4j_regex)
        print(f"    {len(kg_data['trs'])}건")

        print("  → 미팅 전체 TDoc 수 조회...")
        kg_data["total_tdoc_count"] = session.execute_read(
            fetch_meeting_tdoc_count, meeting)
        print(f"    {kg_data['total_tdoc_count']}건")

    # ── 2. VectorDB 데이터 수집 ──
    # KG TR 정보를 VDB 검색에 전달 (KG-guided TR 보강 검색용)
    expanded["_kg_trs"] = kg_data.get("trs", [])
    vdb_data = {}
    if not args.no_vectordb:
        print("\n🔍 VectorDB 시맨틱 검색 중...")
        with closing(VectorDBClient()) as vdb:
            vdb_data = collect_block_vdb_data(vdb, block_cfg, expanded, meeting)
            for k, v in vdb_data.items():
                if v:
                    avg_score = sum(r["score"] for r in v) / len(v)
                    top_score = max(r["score"] for r in v)
                    print(f"    {k}: {len(v)}건 (avg={avg_score:.3f}, top={top_score:.3f})")
                else:
                    print(f"    {k}: 0건")
    else:
        print("\n⏭️ VectorDB 검색 건너뜀 (--no-vectordb)")

    # ── 2-1. TR VDB 결과를 KG whitelist로 필터링 ──
    if vdb_data.get("ran1_tr_sections") and "trs" in kg_data:
        kg_tr_numbers = {tr["trNumber"] for tr in kg_data["trs"]}
        before = len(vdb_data["ran1_tr_sections"])
        filtered = [
            r for r in vdb_data["ran1_tr_sections"]
            if r["metadata"].get("trNumber", "") in kg_tr_numbers
        ]
        vdb_data["ran1_tr_sections"] = filtered
        after = len(vdb_data["ran1_tr_sections"])
        if before != after:
            print(f"    TR VDB 필터링: {before}→{after}건 (KG whitelist)")

    # ── 3. LLM 합성 ──
    # 전체 VDB 결과 통합 (태그 검증용)
    all_vdb_results = []
    for coll_results in vdb_data.values():
        all_vdb_results.extend(coll_results)

    sections = {}
    if not args.no_llm:
        print("\n🤖 LLM 합성 중...")

        print("  → §0 블록 요약...")
        t0 = time.time()
        sections["block_summary"] = synthesize_block_summary(block_cfg, kg_data, vdb_data, meeting)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §1 표준화 결정사항...")
        t0 = time.time()
        sections["decisions"] = synthesize_decisions(block_cfg, kg_data, meeting)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §2 기술 상세...")
        t0 = time.time()
        sections["technical"] = synthesize_technical_detail(
            block_cfg, vdb_data, meeting, all_vdb_results=all_vdb_results)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §3 CR 변경 영향...")
        t0 = time.time()
        sections["cr_impact"] = synthesize_cr_impact(
            block_cfg, kg_data, vdb_data, all_vdb_results=all_vdb_results)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §4 TR 연구 시사점...")
        t0 = time.time()
        sections["tr_research"] = synthesize_tr_research(
            block_cfg, kg_data, vdb_data, all_vdb_results=all_vdb_results)
        print(f"    완료 ({time.time()-t0:.1f}s)")

        print("  → §5 구현 권고...")
        t0 = time.time()
        sections["implementation"] = synthesize_implementation_rec(block_cfg, kg_data, meeting)
        print(f"    완료 ({time.time()-t0:.1f}s)")
    else:
        print("\n⏭️ LLM 합성 건너뜀 (--no-llm)")
        sections = {k: "(--no-llm 모드)" for k in
                    ["block_summary", "decisions", "technical",
                     "cr_impact", "tr_research", "implementation"]}

    # ── 4. 보고서 조립 ──
    print("\n📝 보고서 조립 중...")
    report = assemble_block_report(
        block_id, block_cfg, meeting, kg_data, vdb_data, sections, expanded, now,
        vdb_skipped=args.no_vectordb)

    # ── 5. 파일 저장 ──
    output_dir = Path(args.output_dir) if args.output_dir else DEFAULT_OUTPUT_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    meeting_safe = meeting.replace("#", "").replace(" ", "_")
    block_safe = block_id.replace("-", "_")
    filename = f"{meeting_safe}_{block_safe}_{block_cfg['short_name'].replace(' ', '_').replace('&', 'n').replace('/', '_')}.md"
    output_path = output_dir / filename
    write_text_atomic(output_path, report)
    print(f"\n✅ 보고서 저장: {output_path}")
    _ct = kg_data.get("crs_tiered", {})
    _cr_total = len(_ct.get("target", [])) + len(_ct.get("recent", [])) + len(_ct.get("history", []))
    print(f"   Agreement {len(kg_data['agreements'])}건 | Conclusion/WA {len(kg_data['conclusions'])}건 | CR {_cr_total}건 (타겟 {len(_ct.get('target', []))} / 최근 {len(_ct.get('recent', []))} / 이력 {len(_ct.get('history', []))})")

    return str(output_path)


def main():
    parser = argparse.ArgumentParser(
        description="모뎀 블록별 RAN1 표준화 영향 분석 보고서 생성기")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--block", type=str, help="블록 ID (예: RX-D, TX-A)")
    parser.add_argument("--meeting", type=str, required=True, help="미팅 번호 (예: RAN1#122b)")
    parser.add_argument("--no-llm", action="store_true", help="LLM 합성 건너뛰기 (데이터만)")
    parser.add_argument("--no-vectordb", action="store_true", help="VectorDB 검색 건너뛰기")
    scope.add_argument("--all", action="store_true", help="설정된 블록 전체 생성")
    scope.add_argument("--chain", type=str, choices=["RX", "TX"], help="특정 체인만 생성")
    parser.add_argument("--output-dir", type=str, default=None)
    args = parser.parse_args()

    # 블록 선택
    if args.all:
        all_blocks = load_block_config()
        block_ids = list(all_blocks.keys())
    elif args.chain:
        all_blocks = load_block_config()
        block_ids = [bid for bid, cfg in all_blocks.items() if cfg["chain"] == args.chain]
    else:
        block_ids = [args.block]

    if not block_ids:
        print("❌ 선택한 범위에 해당하는 블록 설정이 없습니다.")
        return 1

    print(f"🚀 블록 보고서 생성 시작")
    print(f"   미팅: {args.meeting}")
    print(f"   블록: {', '.join(block_ids)} ({len(block_ids)}개)")
    print(f"   LLM: {'OFF' if args.no_llm else 'ON'}")
    print(f"   VDB: {'OFF' if args.no_vectordb else 'ON'}")

    results = []
    for bid in block_ids:
        try:
            path = generate_one_block(bid, args.meeting, args)
            results.append((bid, path, "✅"))
        except Exception as e:
            print(f"\n❌ {bid} 생성 실패: {e}")
            results.append((bid, str(e), "❌"))

    # 결과 요약
    print(f"\n{'='*60}")
    print("  생성 결과 요약")
    print(f"{'='*60}")
    for bid, path, status in results:
        print(f"  {status} {bid}: {path}")
    return 1 if any(status == "❌" for _, _, status in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
