#!/usr/bin/env python3
"""retrieve.py — 어휘·카탈로그 조회·장 맥락·참조 후보 helper (LLM 호출 X).

Spec: docs/tsg/build/standards/spec_chapter_map.yaml + ontology/config/tsg/RAN/formal/RAN*/domain_synonyms.json
Cycle: 2026-05-29 cycle-05 (파일명 v3 suffix 제거 — 본 파일이 정본)
이 모듈은 LLM 호출이나 답변 합성을 수행하지 않는다. 카탈로그 조회는 Qdrant helper에
위임하며, 의미·희소 검색이나 Neo4j 검증을 이 파일에서 실행하지 않는다.

현재 구현 범위:
  1. 질문에서 domain_synonyms 그룹과 feature catalog 항목을 식별하고 vocab 맥락을 만든다.
  2. feature 항목에서 IE·절·capability 조회 seed를 도출하고, 활성 사전 그룹에
     선언된 RRC IE locator를 출처가 있는 조회 후보로 함께 전달한다.
  3. search_with_catalog_enum은 호출자가 넘긴 seed로 catalog_helpers를 호출한다.
     semantic_queries는 호환용 빈 목록이며 question·ran_number·top_k는 이 함수에서 사용하지 않는다.
  4. 장 맥락 주석과 참조 후보 추출은 별도 helper다. 카탈로그 조회가 이를 자동 적용하지 않는다.
  5. 참조 추출은 후속 조회 후보를 제공하며, 실제 후속 조회·인용 검증을 수행하지 않는다.

기존 cycle 설명·측정·카탈로그의 verified 표시는 저장 이력이며, 이 모듈이 그 진위나
전체 코퍼스의 회수 완전성을 새로 인증하는 것은 아니다.

## Changelog (파일명 기반 추적에서 git history + __version__ 변수 추적으로 전환)

- v3.3: 명시 WG 어휘 범위와 사전 IE 후보의 catalog 전달·출처 보존
- v3.2 (cycle-04 audience-separation 2026-05-26~29): feature auto seeds + grounding 분리
- v3.1 (cycle-03 entity-layer 2026-05-22~23): entity-level Neo4j verify + items_extracted
- v3.0 (cycle-01 D16 fix 2026-05-14): cross-WG retrieval seed + 4-layer vocab integration
- v2 (cycle-01 base): catalog enum (search_with_catalog_enum) 통합
- v1 (cycle-01 이전): 초기 q*_search 단순 retrieval
- cycle-05 (2026-05-29): 파일명 v3 suffix 제거. import path `from retrieve import ...` 사용.
"""

from __future__ import annotations

__version__ = "3.3.0"

import json
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Optional

import yaml

if TYPE_CHECKING:
    from qdrant_client import QdrantClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spec_registry  # noqa: E402  (spec → WG/role 매핑 단일 SoT 로더)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
DOMAIN_SYNONYMS_PATH_TEMPLATE = PROJECT_ROOT / "ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json"
FEATURE_CATALOG_VERIFIED_PATH = PROJECT_ROOT / "ontology/config/feature_catalog.yaml"


# -----------------------------------------------------------------------------
# Lazy-loaded global resources
# -----------------------------------------------------------------------------

def infer_chapter_topic(spec_num: str, section_num: str) -> dict:
    """Given spec + sectionNumber, return chapter context info."""
    if not spec_registry.is_registered(spec_num):
        return {"chapter": None, "topic": None, "spec_in_map": False}
    chap = section_num.split(".")[0] if section_num else ""
    chapters = spec_registry.spec_entry(spec_num).get("chapters", {}) or {}
    info = chapters.get(chap)
    if info is None:
        return {"chapter": chap, "topic": None, "spec_in_map": True, "chapter_in_map": False}
    return {
        "chapter": chap,
        "chapter_title": info.get("title"),
        "topic": info.get("topic"),
        "spec_in_map": True,
        "chapter_in_map": True,
    }


def get_collection_for_spec(spec: str, kind: str = "sections") -> str:
    """spec number → Qdrant collection 이름 (cross-WG retrieval scope fix, D16).

    spec → WG 해석은 spec_registry(= spec_chapter_map.yaml SoT)가 단독 담당한다.
    본 모듈에는 spec 리터럴 매핑을 두지 않는다.

    Args:
        spec: spec number (e.g., "38.133", "38.214")
        kind: "sections" | "asn1_chunks" | "cr_chunks" | "tdoc_chunks" | "tr_sections"

    Returns:
        collection name (e.g., "ran4_ts_sections")
    """
    return spec_registry.collection_for_spec(spec, kind=kind)


def load_domain_synonyms(ran_number: int) -> dict:
    """Load RAN-specific domain_synonyms.json."""
    p = Path(str(DOMAIN_SYNONYMS_PATH_TEMPLATE).format(N=ran_number))
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) and isinstance(data.get("synonyms", {}), dict) else {}


def _term_in_query(term: str, query: str) -> bool:
    """사전 용어가 질문에 나왔는지 판정한다(대소문자는 가리지 않는다).

    영문(ASCII) 용어는 토큰 경계에서만 맞춘다. 단어 안쪽 부분문자열로 맞추면
    comparison → RI · calendar → CA · reliable → IAB · gapless → gap 처럼 무관한 일반
    단어가 그룹을 활성화하고, 그 그룹의 context · related_sections 가 답변 맥락에 실린다.
    경계로 치는 것은 영문 영숫자가 아닌 문자(공백 · 구두점 · 한글이라 `CA시` · `symbol에서` 처럼
    조사가 붙어도 맞는다), 문자열 끝, 소문자 다음 대문자(camelCase 이음, 예
    codebookParametersAddition 의 codebook), 용어 뒤의 복수 s(SSBs) 다. 용어의 첫 글자나
    끝 글자가 영숫자가 아니면(`(AR)` · `-r16`) 그쪽 경계는 따지지 않는다.

    한국어처럼 ASCII 가 아닌 표면형은 조사가 붙어 쓰이므로 부분문자열로 맞춘다.
    """
    if not term:
        return False
    t = term.lower()
    q = query.lower()
    if not term.isascii():
        return t in q
    # 소문자화로 길이가 바뀌는 문자가 있으면 camelCase 판정에 원문 위치를 쓸 수 없다.
    cased = query if len(query) == len(q) else q
    n = len(q)

    def word(c: str) -> bool:
        return c.isascii() and c.isalnum()

    start = q.find(t)
    while start >= 0:
        end = start + len(t)
        left_ok = (not word(t[0]) or start == 0 or not word(q[start - 1])
                   or (cased[start - 1].islower() and cased[start].isupper()))
        right_ok = (not word(t[-1]) or end == n or not word(q[end])
                    or (cased[end - 1].islower() and cased[end].isupper())
                    or (q[end] == "s" and (end + 1 == n or not word(q[end + 1]))))
        if left_ok and right_ok:
            return True
        start = q.find(t, start + 1)
    return False


def expand_query_with_synonyms(query: str, ran_number: int) -> list[str]:
    """Domain synonyms 기반 query expansion.

    위치: English-canonical retrieval 독트린(system_prompt §0.4 item 0)의
    deterministic FLOOR. PRIMARY 메커니즘은 답변 세션이 비영어 질문을 검색 전에
    영어로 번역해 넣는 것(승인된 Claude/Codex 답변 세션 직접, CLAUDE.md §1.2)이다.
    본 함수의 결과는 vocab 스냅샷(`expanded_queries`)에 맥락으로만 실리고 검색
    질의로 쓰이지 않는다 — 확장어로 따로 검색해 합치면 순위가 나빠진다는 실측은
    docs/capability/answer/standards/english_canonical_retrieval.md §2.1.

    activator = ts_terms + korean. korean 은 도메인 사전의 한국어 표면형
    (예 "비지상 네트워크"·"측위")으로, query-side 트리거에만 쓰이고
    확장 타깃은 항상 영문 ts_terms 로 유지된다(임베딩·검색은 영문 corpus 기준).
    이로써 영문 canonicalization 을 우회한 순한국어 토큰도 영문 ts_terms 확장을
    트리거한다. korean 부재 시 동작 불변(backward-compatible). korean 이
    str(설명문 관례)이면 단일 표면형으로 coerce.

    Returns: list of expanded query strings (original 포함).
    """
    return _expanded_queries(query, identify_activated_groups(query, ran_number))


def _expanded_queries(query: str, activated: list[dict]) -> list[str]:
    """이미 식별한 그룹으로 확장어를 구성해 한 snapshot의 사전 버전을 유지한다."""
    out = [query]
    seen = {query}
    q_lower = query.lower()
    for group in activated:
        for term in group["ts_terms"]:
            if term.lower() != q_lower and term not in seen:
                out.append(term)
                seen.add(term)
    return out


def identify_activated_groups(query: str, ran_number: int) -> list[dict]:
    """질문에 매칭되는 synonym group들을 정확히 식별 (LLM context로 첨부용).

    expand_query_with_synonyms 와 동일하게 korean 표면형을 activator 로 읽는다 —
    English-canonical 독트린의 FLOOR(맥락 첨부용), PRIMARY 아님.

    Returns: list of {group, description, ts_terms, capability_aliases, related_sections,
    context, matched_terms}
    """
    return _activated_groups(query, load_domain_synonyms(ran_number))


def _activated_groups(query: str, syn: dict) -> list[dict]:
    """읽어 둔 사전에서 활성 그룹과 일치 표면형을 함께 구성한다."""
    synonyms = syn.get("synonyms", {})
    activated = []
    for group, info in synonyms.items():
        if not isinstance(info, dict):
            continue
        ts_terms = info.get("ts_terms", [])
        korean = info.get("korean", [])
        if isinstance(korean, str):
            korean = [korean]
        # 한국어 표면형도 group 활성자 — 매칭되면 영문 ts_terms 컨텍스트 첨부
        matched = [t for t in (ts_terms + korean) if _term_in_query(t, query)]
        if matched:
            activated.append({
                "group": group,
                "description": info.get("description", ""),
                "ts_terms": ts_terms,
                "capability_aliases": info.get("capability_aliases", {}),
                "related_ies_38_331": info.get("related_ies_38_331", []),
                "related_sections": info.get("related_sections", []),
                "context": info.get("context", ""),
                "matched_terms": matched,
            })
    return activated


_feature_catalog: Optional[dict] = None


def load_feature_catalog() -> dict:
    """공통 Feature catalog와 항목별 근거·검토 메타데이터를 로드한다."""
    global _feature_catalog
    if _feature_catalog is None:
        if FEATURE_CATALOG_VERIFIED_PATH.exists():
            catalog = yaml.safe_load(FEATURE_CATALOG_VERIFIED_PATH.read_text(encoding="utf-8"))
            if not isinstance(catalog, dict) or not isinstance(catalog.get("features", []), list):
                raise ValueError(f"{FEATURE_CATALOG_VERIFIED_PATH}: expected an object with a features list")
            _feature_catalog = catalog
        else:
            _feature_catalog = {"features": []}
    return _feature_catalog


def identify_relevant_features(question: str) -> list[dict]:
    """질문 텍스트에 매칭되는 verified Feature 추출 (F-1.0).

    매칭 기준: Feature의 spec_body_terms 또는 name이 question에 나옴(`_term_in_query` 대조).
    Returns: list of Feature dict (전체 metadata 포함).

    Self-bias 명시: Feature catalog 자체가 Claude self-curation이므로 활용 시 표시.
    """
    catalog = load_feature_catalog()
    features = catalog.get("features", [])
    matched = []
    for feat in features:
        terms = feat.get("spec_body_terms", []) + [feat.get("name", "")]
        if any(_term_in_query(t, question) for t in terms if t):
            matched.append(feat)
    return matched


# ASN.1 IE 이름 꼬리의 release/version 데코레이션(-r18, -r17a, -v1610, -v17b0).
# family 식별과 무관하므로 stem 계산 전에 떼어낸다. 안 떼면 `SRS-r16` 류에서 릴리스
# 토큰이 "의미 있는 두 번째 세그먼트" 자리를 차지해 stem 이 그 릴리스에만 묶인다.
_IE_RELEASE_DECORATION_RE = re.compile(r"-[rv]\d+[a-z]?\d*$")


def _ie_family_stem(ie: str) -> str:
    """ASN.1 IE 이름 → catalog enumeration 용 family stem.

    stem 은 `enumerate_ies_by_prefix` 의 ieName prefix 필터로 쓰인다(의미검색 질의 아님).
    따라서 너무 짧으면 무관 family 까지 긁어 scroll limit 안에서 정작 대상이 밀려나고,
    너무 길면 형제 IE 를 놓친다.

    분기 기준은 이 코드의 이름 형태 휴리스틱이다. 하이픈으로 이어진 세그먼트 중
    첫 세그먼트가

      - UpperCamelCase 완결형 타입명(대문자 시작 ∧ 소문자 포함 — CodebookConfig,
        RadioLinkMonitoringRS, CandidateTCI)이면 그 자체로 식별력이 있다 → 단독 stem
      - 그 외(TCI·LTM·CSI·SRS·NZP 같은 전대문자 약어, p0 류 소문자 시작 한정자)면
        family 가 공유하는 한정자일 뿐이라 다음 세그먼트까지 붙어야 식별력이 생긴다
        → 앞 두 세그먼트

    로 갈린다. family 이름 목록은 사용하지 않으며, 새로운 이름도 같은 규칙으로 처리한다.
    이 형태 규칙이 실제 family 경계나 조회 완전성을 보장하는지는 별도 대조가 필요하다.
    """
    stripped = _IE_RELEASE_DECORATION_RE.sub("", ie.strip())
    segments = [s for s in stripped.split("-") if s]
    if not segments:
        return ie.strip()
    head = segments[0]
    if len(segments) == 1:
        return head
    if head[:1].isupper() and any(c.islower() for c in head):
        return head
    return "-".join(segments[:2])


def feature_to_retrieval_seeds(matched_features: list[dict]) -> dict:
    """F-1.6 enhancement — matched Features를 retrieval seed (IE prefixes / section_prefixes /
    capability_patterns)로 자동 변환. 질문별 seed 상수 없이 Feature catalog 본문만으로 도출한다.

    예: `Rel-16 Enhanced Type-II Codebook` Feature → ie_prefixes 'CodebookConfig' +
        section_prefixes [('38.214', '5.2.2'), ('38.133', '9')] + capability_patterns
        [('38.306', 'CodebookParametersAddition'), ('38.306', 'CodebookParametersAdditionPerBC')]
        (capability item 자체에서 release suffix 제거해 도출 — family 화이트리스트 없음)

    Returns:
        {
            "ie_prefixes": [...],
            "section_prefixes": [(spec, prefix), ...],
            "capability_patterns": [(spec, pattern), ...],
            "source_features": [feature names],
        }
    """
    ie_prefixes_set = set()
    section_prefixes_set = set()
    capability_patterns_set = set()
    source = []

    for feat in matched_features:
        source.append(feat["name"])
        # IE prefixes — related_ies_38_331 각 항목에서 명명규약 기반 family stem 도출.
        # 빈 문자열 항목은 제외한다(빈 prefix = 전체 collection 매칭이라 enumeration 이 무의미).
        ies = feat.get("related_ies_38_331", [])
        prefixes = {_ie_family_stem(ie) for ie in ies if ie and ie.strip()}
        ie_prefixes_set.update(prefixes)

        # Section prefixes from related_sections
        for sec_info in feat.get("related_sections", []):
            spec = sec_info.get("spec")
            section = sec_info.get("section", "")
            # Take first 3 levels (e.g., "5.2.2.2.5" → "5.2.2")
            if section:
                parts = section.split(".")
                if len(parts) >= 3:
                    prefix = ".".join(parts[:3])  # First 3 levels
                else:
                    prefix = section
                section_prefixes_set.add((spec, prefix))

        # Capability patterns from capability_items_38_306 — 데이터구동.
        # 이전엔 ["codebookparameters","tci","bfr","spcell-bfr","mtrp-bfr","ltm"] family
        # 화이트리스트로 게이팅(=4 벤치마크 feature에 teaching-to-the-test; 게다가
        # cap.split("-")[0] 때문에 "spcell-bfr"/"mtrp-bfr" 항목은 영원히 미매칭=사문화 항목).
        # 일반화: 각 capability item 자체에서 release suffix(-rNN)만 제거해 capability spec
        # body의 해당 필드명을 substring 검색. 임의 feature의 임의 item에 동작.
        # 대상 spec 번호는 SoT(role=capability)에서 조회 — 리터럴 금지.
        cap_spec = spec_registry.capability_spec()
        for cap in feat.get("capability_items_38_306", []):
            pattern = re.sub(r"-r\d+$", "", cap).strip()
            if len(pattern) >= 3:
                capability_patterns_set.add((cap_spec, pattern))

    return {
        "ie_prefixes": sorted(ie_prefixes_set),
        "section_prefixes": sorted(section_prefixes_set),
        "capability_patterns": sorted(capability_patterns_set),
        "source_features": source,
    }


def vocab_to_retrieval_seeds(snapshot: dict) -> dict:
    """Carry active vocabulary's declared IE candidates into catalog lookup.

    Source prefixes identify candidate definitions. They do not establish a
    feature relation, satisfy a question, or select an answer. Feature seeds
    retain their existing scope; vocabulary candidates retain their group and
    triggering terms so downstream inspection can distinguish the two paths.
    """
    seeds = feature_to_retrieval_seeds(snapshot.get("matched_features", []))
    prefixes = set(seeds["ie_prefixes"])
    groups = []
    rrc_spec = spec_registry.rrc_spec()
    for group in snapshot.get("activated_synonym_groups", []):
        candidates = []
        # Generated dictionaries also place unnumbered IE locators (for example
        # 38.331-ExampleConfig) beside numeric clauses in related_sections.
        # Interpret the locator's shape and spec, retaining its original field.
        declared = [(field, raw) for field in ("related_ies_38_331", "related_sections")
                    for raw in (group.get(field, []) or [])]
        for source_field, raw in declared:
            if not isinstance(raw, str):
                continue
            name = raw.strip()
            qualified = re.match(r"^(\d+\.\d+(?:-\d+)?)-(.+)$", name)
            if qualified:
                if qualified.group(1) != rrc_spec:
                    continue
                name = qualified.group(2)
            elif source_field == "related_sections":
                continue
            if source_field == "related_sections" and re.fullmatch(r"[A-Z]", name):
                continue  # A named annex is a clause locator, not an IE candidate.
            if not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]*", name):
                continue
            prefix = _ie_family_stem(name)
            if prefix:
                prefixes.add(prefix)
                candidates.append({"declaredIE": raw, "sourceField": source_field, "prefix": prefix})
        if candidates:
            groups.append({"group": group["group"], "matched_terms": group.get("matched_terms", []),
                           "ieCandidates": candidates})
    return {**seeds, "ie_prefixes": sorted(prefixes), "source_synonym_groups": groups,
            "semantics": "retrieval candidates; no asserted feature relation or answer selection"}


def _ie_like_tokens(text: str) -> list[str]:
    """query에서 IE/ASN.1-유사 토큰 추출 — morphology(camelCase 또는 -rNN 릴리스 접미사) 기반,
    도메인-중립. 특정 IE 리터럴 하드코딩 없음.

    이전 known_gap_terms 7개(Q1 root-cause) 하드코딩을 대체. 그 7개는
    전부 camelCase/-rNN morphology에 해당하므로 기존 동작의 superset(보존 + 임의 미매핑 IE 확장).
    '하이픈+대문자'(예: "Rel-16"/"Type-II" 릴리스 태그)는 IE가 아니므로 신호에서 제외.
    """
    out: list[str] = []
    seen: set[str] = set()
    for m in re.finditer(r"[A-Za-z][A-Za-z0-9\-]*", text):
        tok = m.group(0).strip("-")
        if len(tok) < 4:
            continue
        is_camel = re.search(r"[a-z][A-Z]", tok) is not None  # paramCombination 류
        is_rel = re.search(r"-r\d+\b", tok) is not None        # typeII-r16 류 릴리스 접미사
        if is_camel or is_rel:
            key = tok.lower()
            if key not in seen:
                seen.add(key)
                out.append(tok)
    return out


def build_vocab_snapshot(question: str, ran_number: int) -> dict:
    """답변 생성용 domain vocab snapshot 빌더 (Rule 21/22 fulfillment).

    LLM context에 첨부될 vocab snapshot. Q-specific activated groups + 전역 spec/WI mapping.

    Returns:
        {
            "ran_number": int,
            "synonyms_version": str,           # domain_synonyms.json metadata.version
            "activated_synonym_groups": [...], # query에서 활성화된 그룹만 (toked context)
            "spec_mappings": {...},            # 전체 spec 매핑 (LLM이 §1 Motivation 작성 시 활용)
            "work_item_mappings": {...},       # 전체 WI 매핑 (LLM이 §1 Motivation 작성 시 활용)
            "expanded_queries": [...],         # synonym-expanded query 변형들
            "capability_alias_map": {...},     # spec body ↔ 38.306 capability item naming alias (있으면)
            "vocab_gaps": [...],               # 답변 작성자에게 disclose해야 할 missing mapping
        }
    """
    syn = load_domain_synonyms(ran_number)
    if not syn:
        return {
            "ran_number": ran_number,
            "synonyms_version": None,
            "activated_synonym_groups": [],
            "spec_mappings": {},
            "work_item_mappings": {},
            "expanded_queries": [question],
            "capability_alias_map": {},
            "vocab_gaps": [f"domain_synonyms.json 부재 또는 로드 실패 (RAN{ran_number})"],
        }

    activated = _activated_groups(question, syn)
    expanded = _expanded_queries(question, activated)

    # Capability alias map — 사전 그룹의 capability_aliases(spec 본문 이름 → capability item 이름 목록)를 옮긴다.
    # 활성화된 그룹은 별칭 전부를 싣는다. 별칭 키가 그 그룹의 ts_terms 에 없으면 질문에 키가 나와도
    # 그룹이 활성화되지 않으므로, 질문에 나온 키는 그룹 활성과 상관없이 싣는다(그룹 활성 규칙은 바꾸지 않는다).
    capability_alias_map: dict[str, list[str]] = {}
    activated_names = {g["group"] for g in activated}

    def _add_aliases(aliases: dict, only_in_query: bool) -> None:
        for key, targets in aliases.items():
            if only_in_query and not _term_in_query(key, question):
                continue
            if isinstance(targets, str):
                targets = [targets]
            merged = capability_alias_map.setdefault(key, [])
            merged.extend(t for t in targets if t not in merged)

    for grp_info in activated:
        _add_aliases(grp_info.get("capability_aliases", {}), only_in_query=False)
    for group, info in syn.get("synonyms", {}).items():
        if group in activated_names or not isinstance(info, dict):
            continue
        _add_aliases(info.get("capability_aliases", {}), only_in_query=True)

    # Vocab gap disclosure — query의 IE-유사 토큰 중 domain_synonyms/feature catalog 미등재분 일반 검출.
    # 이전: Q1 root-cause 7개 용어만 하드코딩(teaching-to-the-test) → 그 외 미매핑 IE 영원히 미검출.
    # 현재: morphology(_ie_like_tokens) 기반 도메인-중립 검출 + 등재 여부는 활성 synonyms와
    #       feature catalog(spec_body_terms/related IE/capability item)로 데이터구동 판정.
    vocab_gaps = []

    def _strip_rel(s: str) -> str:
        return re.sub(r"-r\d+$", "", s.lower())

    registered: set[str] = set()
    for grp_info in activated:
        registered.update(t.lower() for t in grp_info.get("ts_terms", []))
    for key, targets in capability_alias_map.items():
        registered.add(key.lower())
        registered.update(t.lower() for t in targets)
    for feat in load_feature_catalog().get("features", []):
        for key in ("spec_body_terms", "related_ies_38_331", "capability_items_38_306"):
            registered.update(s.lower() for s in feat.get(key, []) if s)
        if feat.get("name"):
            registered.add(feat["name"].lower())
    # release-agnostic 등재 집합 (typeII ↔ typeII-r16 변형 흡수, substring 과잉억제 회피)
    registered_norm = registered | {_strip_rel(r) for r in registered}
    for tok in _ie_like_tokens(question):
        tl = tok.lower()
        if tl in registered or _strip_rel(tl) in registered_norm:
            continue
        vocab_gaps.append(
            f"'{tok}' 용어가 query에 있지만 domain_synonyms/feature catalog에 alias 미등재. "
            f"답변에서 spec body ↔ {spec_registry.capability_spec()} capability item naming "
            f"cross-reference 시 honest disclosure 필수."
        )

    # F-1.0 Feature catalog 통합 — verified features (Claude self-curation)
    relevant_features = identify_relevant_features(question)
    feature_summary = [
        {
            "name": f["name"],
            "introduced_in_release": f.get("introduced_in_release"),
            "spec_body_terms": f.get("spec_body_terms", []),
            "related_ies_38_331": f.get("related_ies_38_331", []),
            "related_sections": f.get("related_sections", []),
            "capability_items_38_306": f.get("capability_items_38_306", []),
            "non_supported_contexts": f.get("non_supported_contexts", []),
            "_curator": "Claude (self-bias acknowledged)",
        }
        for f in relevant_features
    ]

    return {
        "ran_number": ran_number,
        "synonyms_version": syn.get("metadata", {}).get("version"),
        "synonyms_created": syn.get("metadata", {}).get("created"),
        "activated_synonym_groups": activated,
        "spec_mappings": syn.get("spec_mappings", {}),
        "work_item_mappings": syn.get("work_item_mappings", {}),
        "expanded_queries": expanded,
        "capability_alias_map": capability_alias_map,
        "vocab_gaps": vocab_gaps,
        "matched_features": feature_summary,  # F-1.0 verified Feature 매칭 (cross-RAN)
    }


def annotate_chunk_with_chapter(chunk_payload: dict) -> dict:
    """Add chapter context meta to a chunk payload."""
    spec = chunk_payload.get("specNumber", "")
    sn = chunk_payload.get("sectionNumber", "")
    if not spec or not sn:
        return chunk_payload
    ctx = infer_chapter_topic(spec, sn)
    return {**chunk_payload, "_chapter_context": ctx}


def search_with_catalog_enum(
    qc: QdrantClient,
    ran_number: int,
    question: str,
    ie_prefixes: list[str] = None,
    section_prefixes: list[tuple] = None,
    capability_patterns: list[tuple] = None,
    top_k: int = 25,
) -> dict:
    """넘겨받은 seed의 카탈로그 조회를 실행한다. 의미 검색·장 주석은 여기서 수행하지 않는다.

    question·ran_number·top_k는 호출 호환을 위한 인자다. semantic_queries는 빈 목록이며,
    IE·절은 식별 메타데이터를, capability는 전체 집계와 최대20개 chunk 상세를 반환한다.
    전체 회수 범위·상한·오류 처리의 계약은 catalog_helpers에도 의존한다.

    Returns:
        {
            "semantic_queries": [...],
            "ie_enums": [...],
            "section_enums": [...],
            "capability_enums": [...],
        }
    """
    # 카탈로그 helper와 Qdrant 의존성은 실제 조회 경로에서 불러온다.
    from catalog_helpers import (
        enumerate_ies_by_prefix,
        enumerate_sections_by_prefix,
        enumerate_capabilities_by_pattern,
    )

    result = {
        "semantic_queries": [],
        "ie_enums": [],
        "section_enums": [],
        "capability_enums": [],
    }

    # 1. Catalog enum
    if ie_prefixes:
        # ASN.1 IE 정의 원본 = SoT role=rrc spec (그 spec 소유 WG의 asn1 collection).
        # RAN1 파티션에는 asn1 collection이 없어 registry가 rrc spec 소유 WG로 넘긴다.
        asn1_coll = get_collection_for_spec(spec_registry.rrc_spec(), kind="asn1_chunks")
        for prefix in ie_prefixes:
            ies = enumerate_ies_by_prefix(qc, asn1_coll, prefix)
            if ies is not None:
                result["ie_enums"].append({"prefix": prefix, "status": "completed", "count": len(ies),
                                            "ies": [{"ieName": i["ieName"],
                                                     "ieKind": i["ieKind"],
                                                     "chunkId": i["chunkId"]} for i in ies]})

    if section_prefixes:
        for spec, prefix in section_prefixes:
            # spec → 정확한 WG collection (D16 fix — cross-WG retrieval)
            coll = get_collection_for_spec(spec, kind="sections")
            secs = enumerate_sections_by_prefix(qc, coll, prefix, spec=spec)
            if secs is not None:
                result["section_enums"].append({
                    "spec": spec, "section_prefix": prefix, "status": "completed",
                    "collection": coll,  # 디버깅용: 어느 collection에서 hit 했는지
                    "count": len(secs),
                    "sections": [{"sectionNumber": s["sectionNumber"],
                                  "sectionTitle": s["sectionTitle"],
                                  "chunkId": s["chunkId"]} for s in secs],
                })

    if capability_patterns:
        for spec, pattern in capability_patterns:
            # capability item이 어느 spec에 있든 그 spec 소유 WG collection으로 dispatch
            # (SoT 기반 — capability spec 이외의 spec도 동일 경로로 처리)
            coll = get_collection_for_spec(spec, kind="sections")
            caps = enumerate_capabilities_by_pattern(qc, coll, pattern, spec=spec)
            if caps is not None:
                # Aggregate items_extracted across all chunks (Rule 26 verbatim 인용 대상)
                aggregated_items: set = set()
                for c in caps:
                    aggregated_items.update(c.get("items_extracted", []))
                result["capability_enums"].append({
                    "spec": spec, "pattern": pattern, "status": "completed",
                    "collection": coll,
                    "count": len(caps),
                    "items_extracted": sorted(aggregated_items),  # Rule 26 직접 인용 가능 리스트
                    "items_extracted_count": len(aggregated_items),
                    "items": caps[:20],  # per-chunk detail (truncate for log size)
                })

    return result


# =============================================================================
# Multi-hop reference extraction (cycle-05, P-012 / FR-012 / R12)
# =============================================================================
# 답변 합성 세션 (이 스크립트의 모델 호출 0건) 가 첫 retrieve 결과 본문 안
# 인접 references (Clause N / §N.M / <entity>-rNN / TS 38.XXX) 를 놓치고 follow-up
# 안 하던 결함 (P-012). 본 함수가 retrieval log 에 follow-up 후보를 surface 하여
# system_prompt Rule 28 (multi-hop 의무) 을 데이터로 뒷받침한다.

def _self_reference_specs(text: str) -> set:
    """답변이 *자기 근거*로 절-단위 반복 인용하는 home spec(들)을 도출한다.

    bare 전체-spec 언급("as in TS 38.214")은 multi-hop follow-up 가치가 낮다 — 이미 읽고 있는
    self-spec이라서. 이전엔 `{"38.211"~"38.215"}` PHY 시리즈를 하드코딩(WG-centric over-fit:
    RRC 답변이면 self-spec은 38.331인데 PHY를 noise로 봄) → 텍스트의 인용 밀도에서 도출해
    임의 WG에 일반화한다.

    home spec = section/clause/chunkId 마커와 함께 인용된 횟수가 최대인 spec(들), 단 ≥2회.
    이 횟수와 최대 빈도는 bare spec 후보를 줄이는 휴리스틱이며 실제 주 근거를 인증하지 않는다.
    인용 마커가 없으면(빈약 답변) noise set 비움 = 모든 bare 언급을 후보로(과억제 방지).
    """
    base = spec_registry.spec_number_pattern(with_part=False)
    cited = re.findall(rf"\b({base})(?:-\d+)?\s*(?:§|[Ss]ection\s|,?\s*chunkId)", text)
    if not cited:
        return set()
    counts: dict = {}
    for s in cited:
        counts[s] = counts.get(s, 0) + 1
    top = max(counts.values())
    if top < 2:
        return set()
    return {s for s, n in counts.items() if n == top}


def extract_multi_hop_refs(text: str) -> list[dict]:
    """텍스트에서 follow-up 후보 references를 추출한다. Qdrant 조회는 수행하지 않는다.

    spec 표현은 spec_registry 선언을 사용한다. 후보의 실제 존재·release·인용 내용이나
    원문 문맥을 검증하는 함수는 아니며, clause/section 후보에는 spec 귀속이 붙지 않는다.

    Returns: [{"kind": "clause|section|entity|external_spec", "ref": str, "raw_match": str}]
    각 (kind, ref) 1회만 (dedupe). system_prompt Rule 28 의 follow-up 대상 목록.
    """
    refs: list[dict] = []
    noise_specs = _self_reference_specs(text)  # 답변별 home spec(데이터구동 self-ref noise)

    # 1. "Clause N[.M...]" / "clause N"
    for m in re.finditer(r"\b[Cc]lause\s+(\d+(?:\.\d+)*)", text):
        refs.append({"kind": "clause", "ref": m.group(1), "raw_match": m.group(0)})

    # 2. "§N.M[.K]" 또는 "section N.M" (단일 정수 §N 은 너무 광범위 → N.M 이상만)
    for m in re.finditer(r"(?:§|\b[Ss]ection\s+)(\d+\.\d+(?:\.\d+)*)", text):
        refs.append({"kind": "section", "ref": m.group(1), "raw_match": m.group(0)})

    # 3. "<entity>-r<NN>" (release suffix IE / capability) — backtick 유무 무관
    for m in re.finditer(r"\b([A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*-r\d+[a-z]?)\b", text):
        refs.append({"kind": "entity", "ref": m.group(1), "raw_match": m.group(0)})

    # 4. 외부 spec 참조 "TS <series>.XXX[-Y]" — 답변의 home spec(self-reference)은 follow-up 제외.
    #    인식 series 목록은 SoT(spec_series)에서 생성 — NR(38) 외 LTE(36)/공통(37) 참조도 포착.
    for m in spec_registry.spec_reference_regex(prefix=r"\bTS\s+").finditer(text):
        spec = m.group(1)
        if spec.split("-")[0] not in noise_specs:
            refs.append({"kind": "external_spec", "ref": spec, "raw_match": m.group(0)})

    # Dedupe by (kind, ref), preserve order
    seen: set = set()
    deduped: list[dict] = []
    for r in refs:
        key = (r["kind"], r["ref"])
        if key not in seen:
            seen.add(key)
            deduped.append(r)
    return deduped


# =============================================================================
# Self-test
# =============================================================================

def main() -> int:
    from contextlib import closing
    from qdrant_client import QdrantClient

    with closing(QdrantClient(host="localhost", port=6333)) as qc:
        print("=" * 70)
        print("retrieve.py self-test — Feature catalog 유래 seed 로 retrieval 점검")
        print("=" * 70)

        # probe 대상은 catalog 본문에서 고른다 (질문·spec 리터럴을 코드에 두지 않는다).
        _feats = load_feature_catalog().get("features", [])
        _probe = next((f for f in _feats if f.get("related_sections")), _feats[0] if _feats else None)
        if _probe is None:
            raise SystemExit("Feature catalog 가 비어 있어 self-test 불가")
        _question = _probe.get("name", "")
        _seeds = feature_to_retrieval_seeds([_probe])
        _seed_specs = [s for s, _ in _seeds["section_prefixes"]]
        _ran = spec_registry.wg_number_for_spec(_seed_specs[0]) if _seed_specs else 1
        print(f"probe feature: {_question}  → RAN{_ran}")

        out = search_with_catalog_enum(
            qc, ran_number=_ran, question=_question,
            ie_prefixes=_seeds["ie_prefixes"],
            section_prefixes=_seeds["section_prefixes"],
            capability_patterns=_seeds["capability_patterns"],
            top_k=25,
        )

        print(f"\n[IE enums] {len(out['ie_enums'])} prefix")
        for ie in out["ie_enums"]:
            print(f"  {ie['prefix']:25s} → {ie['count']} IE")
            for i in ie["ies"][:3]:
                print(f"    - {i['ieName']:50s} ({i['ieKind']})")

        print(f"\n[Section enums] {len(out['section_enums'])} prefix")
        for se in out["section_enums"]:
            print(f"  {se['spec']} §{se['section_prefix']:8s} → {se['count']} sections")
            for s in se["sections"][:5]:
                print(f"    - §{s['sectionNumber']:12s} {s['sectionTitle'][:60]}")

        print(f"\n[Capability enums] {len(out['capability_enums'])} pattern")
        for ce in out["capability_enums"]:
            print(f"  {ce['spec']} '{ce['pattern']:25s}' → {ce['count']} chunks")

        # Chapter context — chapter 를 가진 SoT spec 전수로 topic 주석이 붙는지 점검
        # (인용 컨텍스트 오분류 검출용. probe 는 SoT 에서 열거하며 코드에 chunk 리터럴을 두지 않는다.)
        print("\n[Chapter context — spec_chapter_map SoT 유래 probe]")
        for _spec in spec_registry.specs():
            _chapters = spec_registry.spec_entry(_spec).get("chapters") or {}
            for _ch in sorted(_chapters):
                _ctx = annotate_chunk_with_chapter(
                    {"specNumber": _spec, "sectionNumber": f"{_ch}.1"}
                )["_chapter_context"]
                print(f"  {_spec} §{_ch:4s} → topic={str(_ctx['topic']):12s} {_ctx.get('chapter_title')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
