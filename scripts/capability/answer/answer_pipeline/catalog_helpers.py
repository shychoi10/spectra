#!/usr/bin/env python3
"""
catalog_helpers.py — Filtered catalog enumeration helpers for SPECTRA answer pipeline.

D5 (catalog full-enum 부재) 해결:
  - enumerate_ies_by_prefix():    Qdrant ASN.1 collection에서 ieName이 prefix로
                                  시작하는 IE 목록 회수 (Q1 ❺ 결함 직접 fix)
  - enumerate_sections_by_prefix(): TS section collection에서 sectionNumber가
                                  prefix로 시작하는 Section 목록 회수 (❹ fix)
  - enumerate_capabilities_by_pattern(): capability spec(SoT role=capability)의
                                  text가 pattern을 포함하는 chunk 회수 (❻ fix 보조)

설계:
  - IE/section은 `MatchText` 필터 뒤 client-side prefix를 다시 확인한다.
    capability는 spec/release 필터로 scroll한 뒤 text를 대소문자 없이 대조한다.
  - 기본은 상한 없이 끝까지 scroll 한다. 결과를 「모든 항목」으로 쓰는 자리(답변 Rule 16)가
    있으므로, 상한을 두면 잘린 목록이 전체로 읽힌다. 상한은 호출자가 명시할 때만 건다.
  - scroll 쪽 크기(`_SCROLL_PAGE`)와 결과 상한(`limit`)은 서로 다른 값이다.
  - IE 이름/section 번호/chunkId별 중복 축약과 본문 preview 상한을 적용한다.
    scroll 예외는 RuntimeError로 전파하여 부분 목록이 완료된 열거로 소비되는 것을 막는다.
  - collection은 호출자가 지정한다 (`ran{N}_ts_asn1_chunks`, `ran{N}_ts_sections` 등).
  - 본문은 text 문자열에서 읽고, ASN.1 메타데이터는 객체에서 읽는다.
    구조 값이나 legacy ASN.1 본문 문자열을 IE 메타데이터로 변환하지 않는다.

사용 예 (Q1 ❺ 결함 fix):
    >>> ies = enumerate_ies_by_prefix(qc, "ran2_ts_asn1_chunks", "CodebookConfig")
    >>> [i["ieName"] for i in ies]
    ['CodebookConfig', 'CodebookConfig-r16', 'CodebookConfig-r17',
     'CodebookConfig-r18', 'CodebookConfig-r19', 'CodebookConfig-v1730']
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue, MatchText

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spec_registry  # noqa: E402  (spec → WG/role 매핑 단일 SoT 로더)
_ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / '.git').exists())
sys.path.insert(0, str(_ROOT / 'scripts/common'))
from common.asn1_fragments import fetch_definition
from common.payload_text import first_text_field

_SCROLL_PAGE = 256


def _validate_limit(limit: Optional[int]) -> None:
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("catalog result limit must be a positive integer or None")


def _catalog_points(qc: QdrantClient, collection: str, flt: Filter, operation: str):
    """페이지 오류·offset 반복은 부분 목록을 반환하지 않고 호출자에게 전달한다."""
    offset = None
    seen_offsets = set()
    while True:
        try:
            points, offset = qc.scroll(
                collection_name=collection, scroll_filter=flt, limit=_SCROLL_PAGE,
                offset=offset, with_payload=True)
        except Exception as exc:
            raise RuntimeError(f"{operation}({collection}): incomplete catalog scroll") from exc
        yield from points
        if offset is None:
            return
        key = json.dumps(offset, sort_keys=True)
        if key in seen_offsets:
            raise RuntimeError(f"{operation}({collection}): repeated catalog offset")
        seen_offsets.add(key)


def enumerate_ies_by_prefix(
    qc: QdrantClient,
    collection: str,
    prefix: str,
    spec: Optional[str] = None,
    limit: Optional[int] = None,
    exclude_capability_composites: bool = False,
    include_source_references: bool = False,
) -> list[dict]:
    """
    지정한 ASN.1 collection에서 ieName prefix가 맞는 후보를 이름별로 축약해 회수.
    spec 미지정 시에도 ieName만으로 중복을 축약하며, scroll 예외는 RuntimeError로 전파한다.

    Args:
        qc: QdrantClient instance.
        collection: ASN.1 chunk collection (예: 'ran2_ts_asn1_chunks').
        prefix: IE name prefix (예: 'CodebookConfig', 'BeamFailureRecoveryConfig').
        spec: specNumber filter (예: '38.331'). None이면 모든 spec.
        limit: 최대 반환 건수인 양의 정수. None(기본)이면 상한 없이 전부.
        exclude_capability_composites: True면 capability composite IE
            (이름에 'Combo', 'ParametersAddition', 'Mixed' 포함) 제외.
        include_source_references: True면 다른 규격의 정의를 가리키는 원문 발췌도 회수.
            기본 IE 정의 목록에서는 SOURCE_REFERENCE 개체를 건너뛴다.

    Returns:
        List of dicts with keys: chunkId, ieName, ieKind, specNumber, text (최대 3000자 preview).

    Note:
        서버 `MatchText` 필터를 통과한 후보에 client-side `.startswith()`를 적용한다.
        원문 전체·모든 버전·서버 필터에서 누락된 후보까지 회수했다는 보장은 아니다.
    """
    _validate_limit(limit)
    must = [FieldCondition(key="asn1.ieName", match=MatchText(text=prefix))]
    if spec:
        must.append(FieldCondition(key="specNumber", match=MatchValue(value=spec)))
    flt = Filter(must=must)

    out: list[dict] = []
    seen_ies: set[str] = set()

    for p in _catalog_points(qc, collection, flt, "enumerate_ies_by_prefix"):
        pl = p.payload or {}
        text = first_text_field(pl, ("text",))
        asn1 = pl.get("asn1")
        asn1 = asn1 if isinstance(asn1, dict) else {}
        ie_name = asn1.get("ieName", "")

        if asn1.get("ieKind") == "SOURCE_REFERENCE" and not include_source_references:
            continue

        if not isinstance(ie_name, str) or not ie_name.startswith(prefix):
            continue

        if exclude_capability_composites:
            if any(tok in ie_name for tok in ("Combo", "ParametersAddition", "Mixed")):
                continue

        if ie_name in seen_ies:
            continue
        if pl.get('sourceFragment'):
            pl = fetch_definition(qc, collection, pl)
            text = first_text_field(pl, ("text",))
        seen_ies.add(ie_name)

        out.append({
            "chunkId": pl.get("chunkId"),
            "ieName": ie_name,
            "ieKind": asn1.get("ieKind"),
            "specNumber": pl.get("specNumber"),
            "sourceUnitKind": pl.get("sourceUnitKind"),
            "referenceTargetSpec": pl.get("referenceTargetSpec"),
            "text": text[:3000],
            **({'sourceFragment': pl['sourceFragment'],
                'assembledSourceFragments': pl['assembledSourceFragments'],
                'sourceDefinition': pl.get('sourceDefinition'),
                'definitionText': pl['text']} if pl.get('sourceFragment') else {}),
        })

        if limit is not None and len(out) >= limit:
            return out

    return out


def enumerate_sections_by_prefix(
    qc: QdrantClient,
    collection: str,
    section_prefix: str,
    spec: Optional[str] = None,
    limit: Optional[int] = None,
    release: Optional[str] = None,
) -> list[dict]:
    """
    지정한 collection에서 sectionNumber prefix가 맞는 후보를 번호별로 축약해 회수.
    spec/version을 별도 중복 키로 삼지 않으며, scroll 예외는 RuntimeError로 전파한다.

    Args:
        qc: QdrantClient instance.
        collection: TS section collection (예: 'ran1_ts_sections').
        section_prefix: section number prefix (예: '5.2.2.2', '4.2.7.2').
        spec: specNumber filter (예: '38.214'). None이면 모든 spec.
        limit: 최대 반환 건수인 양의 정수. None(기본)이면 상한 없이 전부.
        release: release-pinned 조회 (예: 'Rel-16') — specReleases에 해당 release를
            포함하는 포인트만 (release-aware 과거본 포함). None(기본)이면 현행 동작
            그대로: release-aware 가산 포인트(releaseAware=true)는 제외하고
            제외되지 않은 후보를 회수한다. 최신 버전 여부를 별도로 검증하지 않는다.

    Returns:
        List of dicts: chunkId, sectionNumber, sectionTitle, specNumber, text_preview (최대 1500자).
        정상·상한 종료 후 sectionNumber로 정렬한다. scroll 예외는 호출자에게 전파한다.

    Use case (Q1 ❹ 결함 fix):
        >>> secs = enumerate_sections_by_prefix(qc, 'ran1_ts_sections', '5.2.2.2', spec='38.214')
        >>> [s['sectionNumber'] for s in secs]
        # 38.214 §5.2.2.2.1, .2, .3, .4, .5, .5a, .6, .7, .8, .9, .9a, .10, .11, .11a, ...
    """
    _validate_limit(limit)
    must = [FieldCondition(key="sectionNumber", match=MatchText(text=section_prefix))]
    must_not = []
    if spec:
        must.append(FieldCondition(key="specNumber", match=MatchValue(value=spec)))
    if release:
        # release-pinned: specReleases 배열에 해당 release 포함 (latest+과거본 모두)
        must.append(FieldCondition(key="specReleases", match=MatchValue(value=release)))
    else:
        # 기본 = 현행 동작 보존: release-aware 가산 포인트 제외 (must_not은
        # 필드 부재 포인트를 통과시키므로 미적재 컬렉션에도 안전)
        must_not.append(FieldCondition(key="releaseAware", match=MatchValue(value=True)))
    flt = Filter(must=must, must_not=must_not or None)

    out: list[dict] = []
    seen_sec: set[str] = set()

    for p in _catalog_points(qc, collection, flt, "enumerate_sections_by_prefix"):
        pl = p.payload or {}
        text = first_text_field(pl, ("text",))
        sn = pl.get("sectionNumber", "")
        if not isinstance(sn, str) or not sn.startswith(section_prefix):
            continue
        # Dedup by sectionNumber (multiple chunks per section possible)
        if sn in seen_sec:
            continue
        seen_sec.add(sn)

        out.append({
            "chunkId": pl.get("chunkId"),
            "sectionNumber": sn,
            "sectionTitle": pl.get("sectionTitle", ""),
            "specNumber": pl.get("specNumber", ""),
            "text_preview": text[:1500],
        })

        if limit is not None and len(out) >= limit:
            break

    # Sort by sectionNumber for deterministic output
    def sort_key(item):
        sn = item["sectionNumber"]
        # Sort like "5.2.2.2.1" < "5.2.2.2.5" < "5.2.2.2.5a" < "5.2.2.2.10"
        parts = []
        for p in sn.split("."):
            m = ""
            n = ""
            for c in p:
                if c.isdigit():
                    n += c
                else:
                    m += c
            parts.append((int(n) if n else 0, m))
        return parts

    out.sort(key=sort_key)
    return out


def enumerate_capabilities_by_pattern(
    qc: QdrantClient,
    collection: str,
    text_pattern: str,
    spec: Optional[str] = None,
    limit: Optional[int] = None,
) -> list[dict]:
    """
    Capability spec에서 text body에 `text_pattern`이 포함된 chunk 회수.
    capability item name이 spec body 토큰과 다른 케이스
    (예: spec body 'typeII' ↔ capability 'codebookParametersAddition') 처리에 사용.
    chunkId별로 축약하고 scroll 예외는 RuntimeError로 전파한다. 각 chunk에서 최대
    8개 일치 줄의 앞 1줄·뒤 2줄을 담고, 본문 preview는 최대 1500자다.
    항목 이름은 release 접미부, camelCase/kebab seed의 정확한 일치 또는 ASN.1
    선언에서 추출한다. 이 목록이 본문의 모든 capability 이름을 파싱하는 것은 아니다.

    Args:
        text_pattern: capability item naming pattern (예: 'codebookParameters',
                      'tci-StateSwitchInd', 'bfd-Indication').
        spec: 필터할 spec number. None이면 SoT(role=capability) 등재 spec 사용.
        limit: 최대 반환 건수인 양의 정수. None이면 상한 없이 전부.

    Use case (Q1 ❻ 결함 fix):
        >>> # spec body 토큰 검색은 0 hit지만, capability item 토큰으로 검색
        >>> caps = enumerate_capabilities_by_pattern(qc, 'ran2_ts_sections', 'codebookParameters')
        >>> # → codebookParameters / codebookParametersAddition-r16 / ...etype2CJT-r18 등 회수
    """
    # spec/release 필터로 scroll하고 아래에서 text를 대소문자 없이 대조한다.
    # 이 함수는 text 전문 색인의 설치 상태를 검사하지 않는다.
    _validate_limit(limit)
    must = []
    spec = spec if spec is not None else spec_registry.capability_spec()
    if spec:
        must.append(FieldCondition(key="specNumber", match=MatchValue(value=spec)))
    pattern_lower = text_pattern.lower()
    # 기본 = 현행 동작 보존: release-aware 가산 포인트(과거 release 본문) 제외.
    # must_not은 필드 부재 포인트를 통과시키므로 미적재 컬렉션에도 안전.
    flt = Filter(must=must, must_not=[
        FieldCondition(key="releaseAware", match=MatchValue(value=True))])
    # 기존 release 접미부 항목은 유지한다. 무접미부 이름은 명시된 seed 또는
    # ASN.1 선언에서만 추가하며, 일반 산문 단어를 항목 이름으로 확장하지 않는다.
    item_re = re.compile(
        rf"\b({re.escape(text_pattern)}[A-Za-z0-9\-]*?-r\d+[a-z]?)\b", re.IGNORECASE)
    exact_item_re = declaration_re = None
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*", text_pattern):
        token = re.escape(text_pattern)
        if "-" in text_pattern or re.search(r"[A-Z]", text_pattern[1:]):
            exact_item_re = re.compile(
                rf"(?<![A-Za-z0-9-])({token})(?![A-Za-z0-9-])", re.IGNORECASE)
        declaration_re = re.compile(
            rf"^[ \t]*({token}[A-Za-z0-9]*(?:-[A-Za-z0-9]+)*)[ \t]+"
            r"(?:::=\s*)?(?:SEQUENCE|CHOICE|ENUMERATED|INTEGER|BOOLEAN|"
            r"BIT[ \t]+STRING|OCTET[ \t]+STRING)\b",
            re.IGNORECASE | re.MULTILINE)

    out: list[dict] = []
    seen_chunks: set[str] = set()

    for p in _catalog_points(qc, collection, flt, "enumerate_capabilities_by_pattern"):
        pl = p.payload or {}
        text = first_text_field(pl, ("text",))
        if pattern_lower not in text.lower():
            continue
        cid = pl.get("chunkId", "")
        if cid in seen_chunks:
            continue
        seen_chunks.add(cid)

        # Extract matching lines with one preceding and two following lines (D15 fix)
        lines = text.split("\n")
        matched_with_ctx = []
        for i, ln in enumerate(lines):
            if pattern_lower in ln.lower():
                # Retain the local excerpt; it does not classify obligations.
                ctx = lines[max(0, i-1):min(len(lines), i+3)]
                matched_with_ctx.append({"line_no": i, "context": "\n".join(ctx).strip()})
                if len(matched_with_ctx) >= 8:
                    break

        item_names = set(item_re.findall(text))
        if exact_item_re is not None:
            item_names.update(exact_item_re.findall(text))
        if declaration_re is not None:
            item_names.update(declaration_re.findall(text))
        items_in_chunk = sorted(item_names)

        out.append({
            "chunkId": cid,
            "sectionNumber": pl.get("sectionNumber", ""),
            "sectionTitle": pl.get("sectionTitle", ""),
            "specNumber": pl.get("specNumber", ""),
            "matched_lines": [m["context"] for m in matched_with_ctx],  # context-rich now
            "matched_lines_with_meta": matched_with_ctx,
            "items_extracted": items_in_chunk,  # Rule 26: verbatim 인용 대상
            "text_preview": text[:1500],  # D15 fix: 300 → 1500c
        })

        if limit is not None and len(out) >= limit:
            return out

    return out


# =============================================================================
# Self-test entrypoint
# =============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("catalog_helpers.py self-test")
    print("=" * 70)

    qc = QdrantClient(host="localhost", port=6333)

    # probe 문자열은 self-test 입력 예시일 뿐이고, spec/collection 은 전부 SoT 에서 해석한다.
    rrc_spec = spec_registry.rrc_spec()
    rrc_asn1 = spec_registry.collection_for_spec(rrc_spec, kind="asn1_chunks")
    cap_spec = spec_registry.capability_spec()
    cap_coll = spec_registry.collection_for_spec(cap_spec)
    ie_probe, cap_probe = "CodebookConfig", "codebookParameters"
    # section enum 대상은 SoT 에 chapters 가 등재된 첫 spec + 그 spec 의 첫 chapter 번호
    sec_spec = sorted(s for s in spec_registry.specs()
                      if spec_registry.spec_entry(s).get("chapters"))[0]
    sec_probe = sorted(spec_registry.spec_entry(sec_spec)["chapters"])[0]
    sec_coll = spec_registry.collection_for_spec(sec_spec)

    # Test 1: IE prefix enumeration
    print(f"\n[1] enumerate_ies_by_prefix('{ie_probe}', spec={rrc_spec} @ {rrc_asn1})")
    ies = enumerate_ies_by_prefix(qc, rrc_asn1, ie_probe, spec=rrc_spec)
    print(f"    회수 IE 수: {len(ies)}")
    for ie in ies[:10]:
        print(f"      - {ie['ieName']:50s} ({ie['ieKind']})")

    # Test 2: with exclude_capability_composites
    print(f"\n[2] enumerate_ies_by_prefix('{ie_probe}', exclude_composites=True)")
    ies_rrc = enumerate_ies_by_prefix(qc, rrc_asn1, ie_probe,
                                       spec=rrc_spec, exclude_capability_composites=True)
    print(f"    RRC IE only: {len(ies_rrc)}")
    for ie in ies_rrc[:10]:
        print(f"      - {ie['ieName']}")

    # Test 3: Section prefix enumeration
    print(f"\n[3] enumerate_sections_by_prefix('{sec_probe}', spec={sec_spec} @ {sec_coll})")
    secs = enumerate_sections_by_prefix(qc, sec_coll, sec_probe, spec=sec_spec)
    print(f"    회수 section 수: {len(secs)}")
    for s in secs[:20]:
        print(f"      - §{s['sectionNumber']:12s} {s['sectionTitle'][:60]}")

    # Test 4: Capability pattern
    print(f"\n[4] enumerate_capabilities_by_pattern('{cap_probe}', spec={cap_spec} @ {cap_coll})")
    caps = enumerate_capabilities_by_pattern(qc, cap_coll, cap_probe, spec=cap_spec)
    print(f"    회수 chunk 수: {len(caps)}")
    for c in caps[:5]:
        print(f"      - §{c['sectionNumber']} chunkId={c['chunkId']}")
        for ln in c['matched_lines'][:3]:
            print(f"          {ln[:120]}")

    print("\n" + "=" * 70)
    print("Self-test 완료")
    print("=" * 70)
