#!/usr/bin/env python3
"""entity_loader_common.py — Phase-3 entity-layer 공통 helper.

Spec: docs/tsg/RAN/formal/RAN{N}/phase-3/design-spec/tdoc_ontology_specs(TS).md §Step 8
Ontology: ontology/schema/tdoc-ontology.ttl v3.0.0

RAN1~RAN5의 entity-loader (01_load_rrc_parameters / 02_load_capability_items /
03_load_procedures / 04_load_performance_requirements / 05_load_conformance_tests /
06_load_features) 가 공유하는 추출/적재 로직.

각 RAN의 phase-3/entity-loader/0X_*.py 스크립트는 본 helper의 함수만 호출하는
thin wrapper다. RAN-specific 차이 (포트, collection 이름, scope on/off)는
RAN_CONFIGS 표에서 lookup.

Cycle: 공통 추출 → 절 식별자 해결 → 검증한 전체 스냅샷의 트랜잭션 적재.
데이터 정합성 정책: docs/common/standards/.
LLM 호출: 0건. Qdrant 조회, 정규식 추출, Neo4j 트랜잭션으로 처리한다.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Iterable, Iterator
from uuid import uuid4

try:
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import Filter, FieldCondition, MatchValue
    from neo4j import GraphDatabase, READ_ACCESS
except ImportError as e:
    print(f"[ERR] missing dependency: {e}. Install with: pip install qdrant-client neo4j PyYAML", file=sys.stderr)
    sys.exit(2)

try:
    import yaml
except ImportError:
    yaml = None  # Feature loader needs YAML; others don't.

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 자격증명은 공통 모듈이 저장소 루트의 `.env`에서 읽는다.
# 각 적재기에 별도 기본값을 두지 않아 동일한 접속 설정을 사용한다.
_SCRIPTS_COMMON = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists()) / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
from common.operation_targets import child_neo4j_uri  # noqa: E402

ROOT = axis.PROJECT_ROOT


# ---------------------------------------------------------------------------
# RAN-specific scope (Spec §Step 8 §2 매트릭스의 코드 형태)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RANConfig:
    ran: str
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    asn1_collection: str | None = None        # None = no ASN.1 collection
    sections_collection: str | None = None     # None = skip section-based extraction
    spec_38306: bool = False                   # Has 38.306 capability spec
    spec_38133: bool = False                   # Has 38.133 perf req spec
    bs_conformance: bool = False               # 38.141/.181 BS test
    ue_conformance: bool = False               # 38.521/.523 UE test
    phy_procedures: bool = False               # 38.213/.214 PHY procedure
    macrcc_procedures: bool = False            # 38.321/.331 MAC/RRC procedure
    nw_procedures: bool = False                # 38.413/.423/.473 NW interface procedure

    @property
    def neo4j_port(self) -> int:
        """해당 WG의 포트를 공통 레지스트리에서 조회한다."""
        return axis.bolt_port(self.ran)


RAN_CONFIGS: dict[str, RANConfig] = {
    "RAN1": RANConfig(
        ran="RAN1",
        asn1_collection=None,                  # No ASN.1 in RAN1
        sections_collection="ran1_ts_sections",
        phy_procedures=True,                   # 38.213/.214 PHY
    ),
    "RAN2": RANConfig(
        ran="RAN2",
        asn1_collection="ran2_ts_asn1_chunks",
        sections_collection="ran2_ts_sections",
        spec_38306=True,
        macrcc_procedures=True,                # 38.321/.331
    ),
    "RAN3": RANConfig(
        ran="RAN3",
        asn1_collection="ran3_ts_asn1_chunks",
        sections_collection="ran3_ts_sections",
        nw_procedures=True,                    # 38.413/.423/.473/.463
    ),
    "RAN4": RANConfig(
        ran="RAN4",
        asn1_collection=None,
        sections_collection="ran4_ts_sections",
        spec_38133=True,
        bs_conformance=True,
    ),
    "RAN5": RANConfig(
        ran="RAN5",
        asn1_collection=None,
        sections_collection="ran5_ts_sections",
        ue_conformance=True,
    ),
}

# Phase-11 자식은 해당 WG의 명시 설정만 사용한다. 단독 실행은 위 기본값을 유지한다.
_update_wg = os.environ.get("SPECTRA_UPDATE_WG")
if _update_wg in RAN_CONFIGS:
    _base_config = RAN_CONFIGS[_update_wg]
    RAN_CONFIGS[_update_wg] = replace(
        _base_config,
        qdrant_host=os.environ["QDRANT_HOST"],
        qdrant_port=int(os.environ["QDRANT_PORT"]),
        sections_collection=os.environ["SPECTRA_TS_COLLECTION"],
    )


# ---------------------------------------------------------------------------
# Connections
# ---------------------------------------------------------------------------

def get_qdrant(cfg: RANConfig) -> QdrantClient:
    return QdrantClient(host=cfg.qdrant_host, port=cfg.qdrant_port)


def get_neo4j(cfg: RANConfig):
    return GraphDatabase.driver(child_neo4j_uri(cfg.ran, axis.bolt_uri(cfg.ran)),
                                auth=credentials.neo4j_auth())


# ---------------------------------------------------------------------------
# Qdrant iteration
# ---------------------------------------------------------------------------

def iter_qdrant_points(client: QdrantClient, collection: str, batch: int = 200,
                       payload_filter: Filter | None = None) -> Iterator[dict]:
    """Yield payloads while checking complete traversal of the selected points.

    Consume this iterator completely before replacing an entity snapshot. The
    final page verifies the observed population against exact counts made before
    and after the scan, using the same collection and filter for every request.
    Empty intermediate pages remain valid when they provide a new offset.
    """
    if type(batch) is not int or batch < 1:
        raise ValueError("scroll batch must be a positive integer")

    def exact_count() -> int:
        count = client.count(collection_name=collection, count_filter=payload_filter,
                             exact=True).count
        if type(count) is not int or count < 0:
            raise ValueError("invalid exact point count")
        return count

    before = exact_count()
    offset = None
    offsets = set()
    point_ids = set()
    while True:
        res = client.scroll(
            collection_name=collection,
            limit=batch,
            offset=offset,
            with_payload=True,
            scroll_filter=payload_filter,
        )
        points, offset = res
        for p in points:
            point_id = p.id
            if (isinstance(point_id, bool) or not isinstance(point_id, (int, str))
                    or (isinstance(point_id, int) and point_id < 0)
                    or (isinstance(point_id, str) and not point_id.strip())):
                raise ValueError("invalid scroll point ID")
            if point_id in point_ids:
                raise ValueError("duplicate scroll point ID")
            point_ids.add(point_id)
            if len(point_ids) > before:
                raise ValueError("scroll population exceeds exact point count")
            payload = dict(p.payload or {})
            payload.setdefault("_pointId", point_id)
            yield payload
        if offset is None:
            after = exact_count()
            if before != after or len(point_ids) != before:
                raise ValueError("incomplete entity point scan or population changed: "
                                 f"before={before}, read={len(point_ids)}, after={after}")
            break
        if (isinstance(offset, bool) or not isinstance(offset, (int, str))
                or (isinstance(offset, int) and offset < 0)
                or (isinstance(offset, str) and not offset.strip()) or offset in offsets):
            raise ValueError("invalid or repeated scroll offset")
        offsets.add(offset)


# ---------------------------------------------------------------------------
# RRCParameter (ASN.1 IE) extraction
# ---------------------------------------------------------------------------

# ASN.1 IE leading definition: "IEName ::= SEQUENCE/CHOICE/ENUMERATED/..."
# `::=` 양옆 공백은 ASN.1 문법에서 선택이고, RAN3 TS 원문에는 `DL-GBR-PRB-usage::= INTEGER` 처럼
# 붙여 쓴 정의가 있다. 생성 코드(apply_p1_to_wg)도 같은 규칙(`\s*::=`)으로 청크를 나눈다.
IE_HEAD_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9-]*)\s*::=\s*([A-Za-z][A-Za-z0-9 ]*)")
RELEASE_SUFFIX_RE = re.compile(r"-r(\d{1,2})[a-z]?$")
V_SUFFIX_RE = re.compile(r"-v(\d{1,2})[0-9a-z][0-9a-z]$")


def extract_release_from_ie_name(ie_name: str) -> str | None:
    """Return the suffix's introduction/revision release, not the source edition.

    TS 38.331 A.3.1.2 defines -rX[b/c...] and -vXYZ. X is the release;
    version components above nine use letters (e.g. -v10b0 is 10.11.0).
    An unversioned name supplies no release evidence.
    """
    m = RELEASE_SUFFIX_RE.search(ie_name)
    if m:
        return f"Rel-{m.group(1)}"
    m = V_SUFFIX_RE.search(ie_name)
    if m:
        return f"Rel-{int(m.group(1))}"
    return None


def looks_like_capability_composite(ie_name: str) -> bool:
    # Per Spec §6.1: Combo / ParametersAddition / Mixed naming = capability-composite IE
    return any(t in ie_name for t in ("Combo", "ParametersAddition", "Mixed"))


@dataclass
class RRCParameterRecord:
    ie_name: str
    ie_kind: str
    release: str | None
    asn1_chunk_id: str
    section_id: str | None
    spec_number: str | None
    is_capability_composite: bool


def extract_rrc_parameters(client: QdrantClient, collection: str) -> Iterator[RRCParameterRecord]:
    """Walk Qdrant ASN.1 collection, regex IE heads, yield records.

    정의가 놓인 절은 payload 의 `tsSectionNumber`(생성 코드가 docx 제목에서 기록한 절 번호)로 정한다.
    `sectionId` 는 `{spec}-asn1-{IE}` 꼴의 의사 id 라 KG 의 어느 Section 과도 맞지 않는다.
    ASN.1 절은 TS 절 컬렉션에서 빠지므로 절 번호를 알 수 있는 자리는 그 필드뿐이다.
    """
    for payload in iter_qdrant_points(client, collection):
        fragment = payload.get('sourceFragment')
        if fragment and (fragment.get('fragmentIndex') != 1
                         or fragment.get('primaryChunkId') != payload.get('chunkId')):
            continue
        # Fragment context is presentation, not a second ASN.1 declaration.
        # Keep the one type-to-primary FK even when continuations arrive first.
        text = payload.get("text", "")
        if fragment:
            text = payload.get('sourceText', '')
        m = IE_HEAD_RE.match(text)
        if not m:
            continue
        ie_name = m.group(1)
        ie_kind = m.group(2).strip().split()[0]   # SEQUENCE / CHOICE / etc.
        yield RRCParameterRecord(
            ie_name=ie_name,
            ie_kind=ie_kind,
            release=extract_release_from_ie_name(ie_name),
            asn1_chunk_id=payload.get("chunkId") or str(payload.get("_pointId")),
            section_id=(f"{payload.get('specNumber')}-{payload['tsSectionNumber']}"
                        if payload.get("tsSectionNumber") else payload.get("sectionId")),
            spec_number=payload.get("specNumber"),
            is_capability_composite=looks_like_capability_composite(ie_name),
        )


# ---------------------------------------------------------------------------
# CapabilityItem extraction (38.306)
# ---------------------------------------------------------------------------

CAPABILITY_PATTERNS = [
    "ltm-",
    "codebookParameters",
    "tci-",
    "bfr-",
    "beam-failure-",
    "csi-",
    "mimo-",
    "harq-",
    "supportedBandCombination",
]

CAP_ITEM_RE = {p: re.compile(rf"\b({re.escape(p)}[A-Za-z][A-Za-z0-9-]*-r\d+)\b") for p in CAPABILITY_PATTERNS}


@dataclass
class CapabilityItemRecord:
    item_name: str
    release: str | None
    section_id: str | None
    spec_number: str | None
    qualifier_chunk_id: str
    granularity_hint: str  # Per-UE / Per-Band / Per-BC / Per-FeatureSet
    section_number: str | None = None


SECTION_TO_GRANULARITY = {
    "4.2.7.2": "Per-Band",         # BandNR parameters
    "4.2.7.3": "Per-Band",
    "4.2.7.4": "Per-BC",            # CA-ParametersNR
    "4.2.7.5": "Per-BC",
    "4.2.7.10": "Per-FeatureSet",
    "4.2.7.11": "Per-FeatureSet",
}


def capability_granularity(section_number: str) -> str:
    """Match a complete clause or its descendants, preserving clause boundaries."""
    matches = ((prefix, value) for prefix, value in SECTION_TO_GRANULARITY.items()
               if section_number == prefix or section_number.startswith(prefix + "."))
    return max(matches, key=lambda item: len(item[0]), default=("", "Per-UE"))[1]


def exact_token_re(name: str) -> re.Pattern:
    """이름이 더 긴 식별자의 일부가 아니라 그 자체로 나온 자리만 잡는다(대소문자 구분)."""
    return re.compile(rf"(?<![A-Za-z0-9-])({re.escape(name)})(?![A-Za-z0-9-])")


def catalog_capability_names(catalog: dict | None = None) -> list[str]:
    catalog = catalog if catalog is not None else load_feature_catalog()
    return sorted({c for f in catalog.get("features", [])
                   for c in (f.get("capability_items_38_306") or [])})


_ORDER_PART = re.compile(r"(\d*)(.*)")


def document_order(payload: dict) -> tuple:
    """TS 절 청크의 문서 안 순서 키(절 번호 · 절 안 청크 순번 · 청크 id).

    절 번호는 마디마다 숫자로 견주고(`4.10` 은 `4.9` 뒤), 숫자로 시작하지 않는 마디(부록 `A`)는 숫자 마디 뒤에 둔다.

    주의: 같은 이름이 여러 절에 나올 때 대표 절을 "처음 나온 곳"으로 고르는 추출기는 이 키로 견준다.
    Qdrant 가 점을 돌려주는 순서는 점 id 순서라 문서 순서가 아니고, 컬렉션을 다시 적재하면 바뀐다.
    그 순서로 고르면 다시 적재할 때마다 대표 절이 바뀐다.
    """
    parts = []
    for part in str(payload.get("specNumber") or "").split(".") + ["|"] + str(payload.get("sectionNumber") or "").split("."):
        digits, rest = _ORDER_PART.fullmatch(part).groups()
        parts.append((0, int(digits), rest) if digits else (1, 0, part))
    return (tuple(parts), int(payload.get("chunkIndex") or 0), str(payload.get("chunkId") or payload.get("_pointId") or ""))


def extract_capability_items(client: QdrantClient, sections_collection: str,
                              spec_number: str = "38.306",
                              declared: Iterable[str] | None = None) -> Iterator[CapabilityItemRecord]:
    """Extract per-pattern capability items from 38.306 §4.x chunks.

    접두 패턴은 일부 이름만 잡는다. Feature 의 hasCapability 는 feature_catalog 에 적힌
    이름으로 정확 일치 MATCH 하므로, 카탈로그가 적은 이름이 §4 본문에 그대로 나오면
    패턴과 상관없이 노드로 만든다(`declared`, 기본은 카탈로그). 철자가 다른 후보를
    같은 항목으로 보지는 않는다.
    """
    flt = Filter(must=[FieldCondition(key="specNumber", match=MatchValue(value=spec_number))])
    regexes = dict(CAP_ITEM_RE)
    names = catalog_capability_names() if declared is None else sorted(set(declared))
    for name in names:
        regexes[f"declared:{name}"] = exact_token_re(name)
    best: dict[tuple[str, str], tuple[tuple, CapabilityItemRecord]] = {}
    definitions = None
    for payload in iter_qdrant_points(client, sections_collection, payload_filter=flt):
        section_number = payload.get("sectionNumber") or ""
        if not section_number.startswith("4."):
            continue
        text = payload.get("text", "")
        chunk_id = payload.get("chunkId") or str(payload.get("_pointId"))
        section_id = payload.get("sectionId")
        order = document_order(payload)
        granularity = capability_granularity(section_number)
        for pattern, regex in regexes.items():
            for m in regex.finditer(text):
                # A mention of an RRC configuration field is not a capability.
                # Reviewed table/subparameter definitions also resolve the sole
                # TS 38.306 perBC / ASN.1 PerBC spelling distinction.
                from feature_grounding import canonical_capability_name, current_capability_definitions
                if definitions is None:
                    definitions = current_capability_definitions()
                name = canonical_capability_name(m.group(1), definitions=definitions)
                if name is None:
                    continue
                if section_number != definitions[name]['section']:
                    continue
                key = (name, spec_number)
                if key in best and best[key][0] <= order:
                    continue
                best[key] = (order, CapabilityItemRecord(
                    item_name=name,
                    release=extract_release_from_ie_name(name),
                    section_id=section_id,
                    spec_number=spec_number,
                    qualifier_chunk_id=chunk_id,
                    granularity_hint=granularity,
                    section_number=section_number,
                ))
    for _, record in sorted(best.values(), key=lambda v: v[0]):
        yield record


# ---------------------------------------------------------------------------
# Procedure extraction
# ---------------------------------------------------------------------------

# Procedure section header patterns: "X.Y Procedure name" / "X.Y.Z ... procedure"
PROCEDURE_SECTION_HINTS = [
    re.compile(r"\bprocedure\b", re.IGNORECASE),
    re.compile(r"\bactivation\s*/\s*deactivation\b", re.IGNORECASE),
    re.compile(r"\brecovery\b", re.IGNORECASE),
    re.compile(r"\binitial\s+access\b", re.IGNORECASE),
    re.compile(r"\bhandover\b", re.IGNORECASE),
]


@dataclass
class ProcedureRecord:
    procedure_name: str
    section_id: str
    section_number: str
    spec_number: str
    release: str | None
    representative_chunk_id: str


PROCEDURE_SPEC_WHITELIST = {
    "RAN1": {"38.213", "38.214"},
    "RAN2": {"38.321", "38.331", "38.300"},
    "RAN3": {"38.401", "38.413", "38.423", "38.473", "38.463"},
    "RAN4": set(),
    "RAN5": set(),
}


def extract_procedures(client: QdrantClient, sections_collection: str,
                        spec_whitelist: set[str]) -> Iterator[ProcedureRecord]:
    """Emit source-reviewed individual plans, with their actual source edition.

    A heading is a discovery hint rather than a Procedure type assertion. The
    assessment binds all chunks for the exact title/clause/edition by text SHA;
    changed or new source units remain Sections until reviewed. A legacy title
    from Rel16 therefore cannot silently attach to the different Rel19 clause.
    """
    from procedure_evidence import load_assessments, assess_source_units, unit_key
    wg = next((name for name, cfg in RAN_CONFIGS.items()
               if cfg.sections_collection == sections_collection), None)
    if wg is None:
        raise ValueError(f'Unknown Procedure collection: {sections_collection}')
    manifest = load_assessments()
    reviewed = {unit_key(e) for e in manifest['assessments'] if e['wg'] == wg}
    if not reviewed:
        return
    payloads = (p for p in iter_qdrant_points(client, sections_collection)
                if unit_key(p) in reviewed and (not spec_whitelist or p.get('specNumber') in spec_whitelist))
    for unit in assess_source_units(payloads, wg):
        if unit['unitKind'] != 'individual_protocol_procedure':
            continue
        entry = unit['assessment']
        source_release = max(entry['sourceReleases'], key=lambda r: int(r.rsplit('-', 1)[-1]))
        yield ProcedureRecord(procedure_name=entry['procedureName'],
            section_id=f"{entry['specNumber']}-{source_release}-{entry['sectionNumber']}",
            section_number=entry['sectionNumber'], spec_number=entry['specNumber'],
            # This is source snapshot provenance, not an asserted introduction release.
            release=None, representative_chunk_id=entry['sourceQuoteLocator']['chunkId'])


def _preserve_unselected_procedure_units(tx, load_token):
    """Retain non-selected source units instead of deleting their source nodes."""
    from procedure_evidence import MANIFEST, load_assessments, normalize_title, unit_key
    entries = {unit_key(e): (i,e) for i,e in enumerate(load_assessments()['assessments'])}
    old = tx.run('''MATCH (n:Procedure) WHERE n.granularity='item' AND NOT n:Section
        AND (n._entityLoadToken IS NULL OR n._entityLoadToken <> $token)
        RETURN elementId(n) AS id, properties(n) AS props''',token=load_token).data()
    for node in old:
        p=node['props']; key=(p.get('specNumber',''),str(p.get('sectionNumber') or ''),normalize_title(p.get('procedureName')))
        index,entry=entries.get(key,(None,{}))
        tx.run('''MATCH (n) WHERE elementId(n)=$id
            SET n:SourceUnit, n.sourceUnitTitle=n.procedureName,
                n.sourceUnitKind=$kind, n.sourceUnitAssessmentPath=$path,
                n.sourceUnitAssessmentLocator=$locator
            REMOVE n:Procedure,n.procedureName
            WITH n OPTIONAL MATCH (n)-[r:definedInSection]->(s)
            FOREACH (_ IN CASE WHEN r IS NULL THEN [] ELSE [1] END |
                MERGE (n)-[:SOURCE_UNIT_IN_SECTION]->(s) DELETE r)''',
            id=node['id'],kind=entry.get('unitKind','pending'),path=str(MANIFEST.relative_to(ROOT)),
            locator=f'assessments[{index}]' if index is not None else 'unreviewed source unit').consume()
    return len(old)


# ---------------------------------------------------------------------------
# PerformanceRequirement (RAN4 38.133 — sub-item extraction; falls back to section-level)
# ---------------------------------------------------------------------------

@dataclass
class PerformanceRequirementRecord:
    perf_req_name: str   # variable name or section title for item-level
    section_id: str
    section_number: str
    spec_number: str
    representative_chunk_id: str


# 후보 모양: T 또는 D 로 시작하는 기호(TEvaluate_*, T_BFD 등). 길이 5 미만이거나 숫자 · 밑줄이 없는
# 이름(DLTM, T1, T2)은 _perf_req_symbols 가 버리므로 item-level 이름이 되지 않는다.
PERF_REQ_VAR_RE = re.compile(r"(?<![A-Za-z0-9_\-])((?:T_?[A-Z]|D_?[A-Z])[A-Za-z0-9_\-]*)(?![A-Za-z0-9_\-])")

# 이름 모양만으로는 요구 변수와 밴드 조합 · 채널 모델 · 보고 값 라벨이 갈리지 않는다(DC_1A_n78A 와
# TEvaluate_BFD_SSB 는 같은 모양이다). 그래서 본문이 그 기호에 값이나 한계를 주는 자리에서만 받는다.
# 뒤 문맥: `= …`, `: is …`, `(ms)`, `is defined/specified/given …`, `can be up to`.
_PERF_REQ_AFTER_DEF = re.compile(
    r"\s*(?:=|:\s*(?:equal|it is|is|the|defined|denotes)\b|\((?:ms|s|slots?|symbols?)\)"
    r"|\s(?:is|are)\s+(?:defined|specified|given|the|equal|as|derived|calculated|determined)\b"
    r"|\s+can be up to\b)")
# 앞 문맥: `within …`, `no later than …`, `measurement period …`, `during …`, `refers to …` 등.
_PERF_REQ_BEFORE_DEF = re.compile(
    r"(?i:\b(?:values? of|within|less than|no later than|not exceed|exceed|no longer than|at most"
    r"|longer than|shorter than|(?:period|delay|time|duration|interval) of|measurement period"
    r"|evaluation period|during|refers to))\s+(?:the\s+)?$")
_PERF_REQ_IS_X = re.compile(r"\s+(?:as shown|as specified|as defined|given)\b")
# 값 표의 머리 칸(`DRX cycle |`, `Configuration |`, `Condition … |`) 바로 다음 칸.
_PERF_REQ_TABLE_HEAD = re.compile(r"(?:^|\n)(?:DRX cycle|Configuration|Condition[^|\n]*)\s*\|\s*$")
_PERF_REQ_EQ_LHS = re.compile(r"([A-Za-z][A-Za-z0-9_\-/∆Δ]*)\s*=([^=]*)$")
_PERF_REQ_MATH_WORDS = {"max", "min", "ceil", "floor", "round", "ms"}


def _perf_req_in_expression(before_line: str) -> bool:
    """기호가 등식의 오른쪽 식 안에 있는가(등식 뒤에 이어진 산문이 아니라)."""
    m = _PERF_REQ_EQ_LHS.search(before_line)
    if not m:
        return False
    words = re.findall(r"(?<![A-Za-z0-9_\-])[a-z]{3,}(?![A-Za-z0-9_\-])", m.group(2))
    return all(w in _PERF_REQ_MATH_WORDS for w in words)


def _perf_req_symbols(text: str) -> Iterator[str]:
    """본문이 값이나 한계를 주는 자리에 나온 T*/D* 기호 이름."""
    for m in PERF_REQ_VAR_RE.finditer(text):
        name = m.group(1)
        # 모양 거르기: 5자 이상, 숫자나 밑줄 포함, 밑줄·하이픈으로 끝나는 잘린 조각은 뺀다
        if len(name) < 5 or not any(c.isdigit() or c == "_" for c in name) or name[-1] in "_-":
            continue
        after = text[m.end():m.end() + 40]
        before = text[max(0, m.start() - 40):m.start()]
        before_line = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
        if (_PERF_REQ_AFTER_DEF.match(after)
                or _PERF_REQ_BEFORE_DEF.search(before)
                or _perf_req_in_expression(before_line)
                or (re.search(r"\bis\s+$", before) and _PERF_REQ_IS_X.match(after))
                or _PERF_REQ_TABLE_HEAD.search(text[max(0, m.start() - 60):m.start()])
                or (re.search(r"[a-z]\s+\(\s*$", before) and re.match(r"\s*\)", after))):
            yield name


def extract_performance_requirements(client: QdrantClient, sections_collection: str,
                                      spec_whitelist: set[str] | None = None) -> Iterator[PerformanceRequirementRecord]:
    """Extract perf-req items from RAN4 sections (38.133 family).

    A T*/D* symbol becomes an item only where the section text states a value or bound for it
    (`_perf_req_symbols`); the representative section is the first such place. Mentions without
    that context (band-combination tables, channel-model names, reported-value labels, bare
    references) are not items.

    "First" is document order (`document_order`), not the order Qdrant returns points in.
    """
    best: dict[tuple[str, str], tuple[tuple, PerformanceRequirementRecord]] = {}
    spec_whitelist = spec_whitelist or {"38.133", "38.101-1", "38.101-2", "38.101-3", "38.101-4", "38.101-5", "38.104"}
    for payload in iter_qdrant_points(client, sections_collection):
        spec_number = payload.get("specNumber") or ""
        if spec_number not in spec_whitelist:
            continue
        text = payload.get("text", "")
        section_id = payload.get("sectionId")
        section_number = payload.get("sectionNumber") or ""
        chunk_id = payload.get("chunkId") or str(payload.get("_pointId"))
        order = document_order(payload)
        for var_name in _perf_req_symbols(text):
            key = (var_name, spec_number)
            if key in best and best[key][0] <= order:
                continue
            best[key] = (order, PerformanceRequirementRecord(
                perf_req_name=var_name,
                section_id=section_id,
                section_number=section_number,
                spec_number=spec_number,
                representative_chunk_id=chunk_id,
            ))
    for _, record in sorted(best.values(), key=lambda v: v[0]):
        yield record


# ---------------------------------------------------------------------------
# ConformanceTest extraction
# ---------------------------------------------------------------------------

@dataclass
class ConformanceTestRecord:
    test_case_id: str       # "38.521-4 §6.3.2.2.6"
    section_id: str
    section_number: str
    spec_number: str
    representative_chunk_id: str


def extract_conformance_tests(client: QdrantClient, sections_collection: str,
                               spec_whitelist: set[str]) -> Iterator[ConformanceTestRecord]:
    """적합성 시험 TS 의 절 중 시험 항목(test case) 하나에 해당하는 절만 낸다.

    시험 항목은 바로 아래에 「Test purpose」 절(38.523-1 은 「Test Purpose (TP)」)을 둔 절이다
    (38.521-x · 38.533 · 38.141-x · 38.181 은 `6.2.1 UE maximum output power` 아래
    `6.2.1.1 Test purpose` 꼴). 절 번호 범위(§6~8)로 고르면 그 아래 Test purpose · Test applicability ·
    Test description 같은 하위 절이 저마다 시험 항목으로 세어지고, §9 이후에 있는 시험 항목
    (38.523-1 · 38.533)은 빠진다. 시험 항목 구조가 없는 TS(38.508-1 공통 시험 환경 · 38.509 특수
    시험 기능)에서는 아무것도 나오지 않는다.

    시험 항목 제목 줄과 그 아래 「x.1 Test purpose」 줄이 한 제목으로 붙어 파싱된 절은 제 번호의
    시험 항목으로 센다. 시험 항목 절 자체는 본문 없는 제목이라 Qdrant 에 점이 없는 경우가 많으므로,
    id 는 Test purpose 절의 `parentSectionId` 로 정하고 KG 절 연결은 `SectionResolver` 가 절 번호로 한다.
    """
    purpose_head = re.compile(r"^test purpose(\s*\(tp\))?\b")
    purpose_tail = re.compile(r"test purpose(\s*\(tp\))?$")
    found: dict[tuple[str, str], ConformanceTestRecord] = {}
    for payload in iter_qdrant_points(client, sections_collection):
        spec_number = payload.get("specNumber") or ""
        if spec_number not in spec_whitelist:
            continue
        section_number = str(payload.get("sectionNumber") or "")
        title = re.sub(r"\s+", " ", (payload.get("sectionTitle") or "").strip()).lower()
        if purpose_head.match(title):
            parent_id = payload.get("parentSectionId") or ""
            if parent_id.startswith(f"{spec_number}-"):
                case_number = parent_id[len(spec_number) + 1:]
            elif "." in section_number:
                case_number = section_number.rsplit(".", 1)[0]
                parent_id = f"{spec_number}-{case_number}"
            else:
                continue
        elif purpose_tail.search(title):
            case_number = section_number
            parent_id = payload.get("sectionId") or f"{spec_number}-{case_number}"
        else:
            continue
        if not case_number or (spec_number, case_number) in found:
            continue
        found[(spec_number, case_number)] = ConformanceTestRecord(
            test_case_id=f"{spec_number} §{case_number}",
            section_id=parent_id,
            section_number=case_number,
            spec_number=spec_number,
            representative_chunk_id=payload.get("chunkId") or str(payload.get("_pointId")),
        )
    yield from found.values()


# ---------------------------------------------------------------------------
# Feature catalog loader
# ---------------------------------------------------------------------------

def load_feature_catalog(yaml_path: Path | None = None) -> dict:
    if yaml is None:
        raise RuntimeError("PyYAML not installed — required for Feature loader. pip install PyYAML")
    if yaml_path is None:
        yaml_path = ROOT / "ontology/config/feature_catalog.yaml"
    return yaml.safe_load(yaml_path.read_text())


# ---------------------------------------------------------------------------
# Neo4j Cypher loaders (5 entity classes) — idempotent MERGE
# ---------------------------------------------------------------------------

CYPHER_LOAD_RRC_PARAMETER = """
UNWIND $batch AS row
MERGE (ie:RRCParameter {ieName: row.ie_name, specNumber: row.spec_number})
SET ie.granularity = 'item',
    ie.ieKind = row.ie_kind,
    ie.release = row.release,
    ie.asn1ChunkId = row.asn1_chunk_id,
    ie.isCapabilityComposite = row.is_capability_composite,
    ie.ontologyVersion = 'v3.0.0',
    ie.updatedAt = $now,
    ie._entityLoadToken = $load_token
WITH ie, row
OPTIONAL MATCH (sec:Section {sectionId: row.section_id})
FOREACH (_ IN CASE WHEN sec IS NULL THEN [] ELSE [1] END |
    MERGE (ie)-[:definedInSection]->(sec)
)
RETURN count(*) AS requested, count(sec) AS linked
"""

CYPHER_LOAD_CAPABILITY_ITEM = """
UNWIND $batch AS row
MERGE (cap:CapabilityItem {capabilityItemName: row.item_name, specNumber: row.spec_number})
SET cap.granularity = 'item',
    cap.capabilityGranularity = row.granularity_hint,
    cap.release = row.release,
    cap.qualifierChunkId = row.qualifier_chunk_id,
    cap.ontologyVersion = 'v3.0.0',
    cap.updatedAt = $now,
    cap._entityLoadToken = $load_token
WITH cap, row
OPTIONAL MATCH (sec:Section {sectionId: row.section_id})
FOREACH (_ IN CASE WHEN sec IS NULL THEN [] ELSE [1] END |
    MERGE (cap)-[:definedInSection]->(sec)
)
RETURN count(*) AS requested, count(sec) AS linked
"""

CYPHER_LOAD_PROCEDURE = """
UNWIND $batch AS row
MERGE (proc:Procedure {procedureName: row.procedure_name, specNumber: row.spec_number, sectionNumber: row.section_number})
SET proc.granularity = 'item',
    proc.release = row.release,
    proc.ontologyVersion = 'v7.0.0',
    proc.updatedAt = $now,
    proc._entityLoadToken = $load_token
WITH proc, row
OPTIONAL MATCH (sec:Section {sectionId: row.section_id})
FOREACH (_ IN CASE WHEN sec IS NULL THEN [] ELSE [1] END |
    MERGE (proc)-[:definedInSection]->(sec)
)
RETURN count(*) AS requested, count(sec) AS linked
"""

CYPHER_LOAD_PERF_REQ = """
UNWIND $batch AS row
MERGE (pr:PerformanceRequirement {perfReqName: row.perf_req_name, specNumber: row.spec_number})
SET pr.granularity = 'item',
    pr.ontologyVersion = 'v3.0.0',
    pr.updatedAt = $now,
    pr._entityLoadToken = $load_token
WITH pr, row
OPTIONAL MATCH (sec:Section {sectionId: row.section_id})
FOREACH (_ IN CASE WHEN sec IS NULL THEN [] ELSE [1] END |
    MERGE (pr)-[:definedInSection]->(sec)
)
RETURN count(*) AS requested, count(sec) AS linked
"""

CYPHER_LOAD_CONF_TEST = """
UNWIND $batch AS row
MERGE (ct:ConformanceTest {testCaseId: row.test_case_id})
SET ct.granularity = 'item',
    ct.specNumber = row.spec_number,
    ct.sectionNumber = row.section_number,
    ct.ontologyVersion = 'v3.0.0',
    ct.updatedAt = $now,
    ct._entityLoadToken = $load_token
WITH ct, row
OPTIONAL MATCH (sec:Section {sectionId: row.section_id})
FOREACH (_ IN CASE WHEN sec IS NULL THEN [] ELSE [1] END |
    MERGE (ct)-[:definedInSection]->(sec)
)
RETURN count(*) AS requested, count(sec) AS linked
"""

_REL_KEYED_PREFIX = re.compile(r"^(?P<spec>.+)-Rel-(?P<rel>\d+)$")


class SectionResolver:
    """추출기가 낸 절 id 를 KG 의 `Section.sectionId` 로 바꾼다.

    Qdrant payload 의 sectionId 는 `{spec}-{sectionNumber}` 꼴이고, release-aware 이관 뒤의 Section 은
    `{spec}-Rel-{NN}-{sectionNumber}` 꼴이다. payload 의 id 로 그대로 MATCH 하면 하나도 맞지 않아
    definedInSection 이 오류 없이 빠진다. 그래서 이관(`RAN4/phase-3/neo4j/migrate_to_release_aware.py` 의
    `SectionIndex.resolve`, release 를 정하지 않은 경우)과 같은 규칙으로 그 절 번호를 가진 가장 높은
    release 의 Section 에 잇는다. KG 에 같은 id 가 그대로 있으면 그것을 먼저 쓴다.

    ASN.1 덩어리의 의사 id(`38.331-asn1-<IE>`)는 절 번호가 아니어서 이 규칙으로 풀리지 않는다.
    그래서 `extract_rrc_parameters` 는 payload 에 절 번호가 있으면 의사 id 대신 그것으로 id 를 만든다.
    """

    def __init__(self, driver):
        self.exact: set[str] = set()
        self.latest: dict[tuple[str, str], tuple[int, str]] = {}
        with driver.session(default_access_mode=READ_ACCESS) as sess:
            records = sess.execute_read(lambda tx: list(tx.run(
                "MATCH (s:Section) RETURN s.sectionId AS sid, s.sectionNumber AS num")))
            for r in records:
                sid, num = r["sid"], r["num"]
                if not sid:
                    continue
                self.exact.add(sid)
                num = str(num) if num is not None else ""
                if not num or not sid.endswith(f"-{num}"):
                    continue
                m = _REL_KEYED_PREFIX.match(sid[: -len(num) - 1])
                if not m:
                    continue
                key = (m.group("spec"), num)
                rel = int(m.group("rel"))
                if key not in self.latest or rel > self.latest[key][0]:
                    self.latest[key] = (rel, sid)

    def resolve(self, section_id: str | None, spec_number: str | None,
                section_number: str | None = None) -> str | None:
        if not section_id:
            return None
        if section_id in self.exact:
            return section_id
        if not section_number and spec_number and section_id.startswith(f"{spec_number}-"):
            section_number = section_id[len(spec_number) + 1:]
        if not spec_number or not section_number:
            return None
        hit = self.latest.get((spec_number, str(section_number)))
        return hit[1] if hit else None


# 적재 Cypher → 그 Cypher 가 MERGE 하는 entity 라벨. 낡은 노드 정리(load_entities)가 이 표로 대상을 정한다.
_ENTITY_LABEL_OF = {
    CYPHER_LOAD_RRC_PARAMETER: "RRCParameter",
    CYPHER_LOAD_CAPABILITY_ITEM: "CapabilityItem",
    CYPHER_LOAD_PROCEDURE: "Procedure",
    CYPHER_LOAD_PERF_REQ: "PerformanceRequirement",
    CYPHER_LOAD_CONF_TEST: "ConformanceTest",
}


def load_entities(driver, cypher: str, rows: list[dict], chunk_size: int = 500,
                  resolver: SectionResolver | None = None) -> dict:
    """entity 행을 적재하고 definedInSection 이 실제로 이어진 수를 함께 돌려준다.

    `cypher` 는 `RETURN count(*) AS requested, count(sec) AS linked` 로 끝나는 entity 적재 Cypher 다.
    행의 `section_id` 는 `SectionResolver` 로 KG id 로 바꿔 보내고, 원래 값은 `source_section_id` 로 남긴다.
    보낸 행 수를 이은 수로 적지 않는다(Section 이 없으면 OPTIONAL MATCH 가 오류 없이 넘어간다).

    이 함수의 rows는 해당 entity 라벨의 전체 추출 스냅샷이어야 한다. 적재가 끝나면 이번 실행이 건드리지
    않은 같은 라벨의 item 노드(내부 `_entityLoadToken` 이 이번 실행의 고유 표식과 다른 것)를
    정리한다. Procedure는 미선정 항목을 근거 단위인 SourceUnit으로 보존하고, 다른 라벨은 낡은 item을
    지운다. MERGE 만으로는 추출기가 더는 내지 않는 노드가 그래프에 계속 남기 때문이다(옛 추출기의 오탐이
    그대로 남는 식). 절 단위 옛 다중 라벨 노드(`:Section`)는 대상이 아니다. 빈 입력은 쓰기 없이 반환하며, 보낸 행 수와
    적재된 행 수가 다르면 트랜잭션을 거부한다. 미해결 절이 있으면 쓰기 전에 거부한다.
    지운 수는 `pruned` 로 돌려준다. `updatedAt` 은 기존과 같이 초 단위 시각을 유지한다.

    주의: 남는 노드의 `definedInSection` 도 이번 실행이 정한 절로 바꿔야 한다. MERGE 는 관계를 더하기만 하므로
    대표 절이 바뀐 노드(TS 를 다시 파싱해 절이 바뀌었거나, 같은 이름이 여러 절에 나와 대표 절을 다시 고른 경우)는
    옛 절과 새 절에 함께 이어진 채 남는다. 그래서 이번 실행의 교체 대상(Procedure는 입력에 해당하는 항목,
    다른 라벨은 전체 item)의 `definedInSection` 을 지운 뒤 다시
    잇고, 지우기 · 적재 · 낡은 노드 정리를 한 트랜잭션으로 묶어 중간에 실패하면 앞 상태로 돌아가게 한다.
    지운 관계 수는 `edges_replaced` 로 돌려준다.
    """
    out = {"requested": 0, "resolved": 0, "linked": 0, "unresolved": 0, "unresolved_samples": [],
           "pruned": 0, "edges_replaced": 0}
    if type(chunk_size) is not int or chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    if not rows:
        return out
    resolver = resolver or SectionResolver(driver)
    sent = []
    for row in rows:
        r = dict(row)
        r["source_section_id"] = row.get("section_id")
        r["section_id"] = resolver.resolve(row.get("section_id"), row.get("spec_number"),
                                           row.get("section_number"))
        if r["section_id"] is None:
            out["unresolved"] += 1
            if len(out["unresolved_samples"]) < 20:
                out["unresolved_samples"].append(r["source_section_id"])
        else:
            out["resolved"] += 1
        sent.append(r)
    if out["unresolved"]:
        raise ValueError(f"Refusing full entity replacement: {out['unresolved']} unresolved sections; "
                         f"samples={out['unresolved_samples']}")
    now = int(time.time())
    load_token = uuid4().hex
    label = _ENTITY_LABEL_OF.get(cypher)
    with driver.session() as sess, sess.begin_transaction() as tx:
        if label:
            out["edges_replaced"] = tx.run(f"""
                MATCH (n:{label})-[r:definedInSection]->()
                WHERE n.granularity = 'item' AND NOT n:Section
                {"AND any(row IN $batch WHERE n.procedureName=row.procedure_name AND n.specNumber=row.spec_number AND n.sectionNumber=row.section_number)" if label == "Procedure" else ""}
                DELETE r
                RETURN count(r) AS deleted
            """,batch=sent).single()["deleted"]
        for i in range(0, len(sent), chunk_size):
            rec = tx.run(cypher, batch=sent[i : i + chunk_size], now=now,
                         load_token=load_token).single()
            out["requested"] += rec["requested"]
            out["linked"] += rec["linked"]
        if out["requested"] != len(sent) or out["linked"] != len(sent):
            raise ValueError("Entity replacement count mismatch; transaction rolled back: "
                             f"sent={len(sent)}, requested={out['requested']}, linked={out['linked']}")
        if label == 'Procedure' and out['requested'] == len(sent):
            out['reclassified_source_units'] = _preserve_unselected_procedure_units(tx,load_token)
        elif label and out["requested"] == len(sent):
            out["pruned"] = tx.run(f"""
                MATCH (n:{label})
                WHERE n.granularity = 'item' AND NOT n:Section
                  AND (n._entityLoadToken IS NULL OR n._entityLoadToken <> $load_token)
                DETACH DELETE n
                RETURN count(*) AS pruned
            """, load_token=load_token).single()["pruned"]
        if label:
            # The marker is transaction-local bookkeeping, not ontology data.
            tx.run(f"""
                MATCH (n:{label})
                WHERE n._entityLoadToken = $load_token
                REMOVE n._entityLoadToken
            """, load_token=load_token).consume()
        tx.commit()
    return out


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

@dataclass
class LoaderReport:
    ran: str
    entity_class: str
    in_scope: bool
    extracted: int = 0
    loaded: int = 0
    skipped_reason: str = ""
    started_at: str = ""
    ended_at: str = ""
    links: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "ran": self.ran,
            "entity_class": self.entity_class,
            "in_scope": self.in_scope,
            "extracted": self.extracted,
            "loaded": self.loaded,
            "skipped_reason": self.skipped_reason,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "links": self.links,
        }


def write_report(report: LoaderReport, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or (
        axis.tree_path("logs", wg=report.ran, phase="phase-3") / "entity-loader"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{report.entity_class}_load_report.json"
    write_text_atomic(path, json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    return path


def iso_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())
