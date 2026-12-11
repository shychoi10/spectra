#!/usr/bin/env python3
"""Feature 카탈로그의 IE·section·capability 참조를 Qdrant와 대조합니다.

--catalog로 외부 경로도 지정할 수 있습니다.
정본 catalog는 원문 SHA·paragraph와 의미 assertion manifest를 먼저 검증합니다.
--source-only는 이 재현 가능한 원문 검증만 실행합니다. --strict는 모든 정합 오류에 실패합니다.
LLM은 호출하지 않습니다.
"""

from __future__ import annotations

import argparse
import re
import sys
import yaml
from pathlib import Path
from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/capability/answer/answer_pipeline"))

import spec_registry  # noqa: E402  (spec → WG/role 매핑 단일 SoT 로더)

ASN1_COLLECTION = spec_registry.collection_for_spec(spec_registry.rrc_spec(), kind="asn1_chunks")
CAPABILITY_COLLECTION = spec_registry.collection_for_spec(spec_registry.capability_spec(),
                                                          kind="capabilities")


def cross_check_ie(qc: QdrantClient, ie_name: str) -> bool:
    """등록된 RRC 규격의 ASN.1 컬렉션에 IE 이름이 정확히 일치하는지 확인한다."""
    # asn1.ieName nested key
    offset = None
    offsets = set()
    while True:
        batch, offset = qc.scroll(ASN1_COLLECTION, limit=500,
                                   with_payload=True, with_vectors=False, offset=offset)
        for p in batch:
            if p.payload.get("asn1", {}).get("ieName", "") == ie_name:
                return True
        if offset is None:
            return False
        if isinstance(offset, bool) or not isinstance(offset, (int, str)) or offset in offsets:
            raise ValueError('invalid or repeated scroll offset')
        offsets.add(offset)


def cross_check_section(qc: QdrantClient, spec: str, section: str) -> bool:
    """등록된 규격의 해당 절 또는 하위 절을 찾고, 조회 오류는 False로 반환한다."""
    # spec → 소유 WG collection 은 SoT(spec_chapter_map.yaml) 해석만 사용한다.
    # 미등재 spec 은 fallback WG 로 조회하면 오답이 되므로 catalog 결함으로 보고 실패시킨다.
    if not spec_registry.is_registered(spec):
        return False
    coll = spec_registry.collection_for_spec(spec, kind="sections")

    # Filter: spec + section startswith
    flt = Filter(must=[
        FieldCondition(key="specNumber", match=MatchValue(value=spec)),
    ])
    try:
        cnt = qc.count(collection_name=coll, count_filter=flt, exact=True).count
        if cnt == 0:
            return False
        # Now check section
        offset = None
        offsets = set()
        while True:
            batch, offset = qc.scroll(coll, scroll_filter=flt, limit=500,
                                       with_payload=True, with_vectors=False, offset=offset)
            for p in batch:
                sn = str(p.payload.get("sectionNumber", ""))
                if sn == section or sn.startswith(section + "."):
                    return True
            if offset is None:
                return False
            if isinstance(offset, bool) or not isinstance(offset, (int, str)) or offset in offsets:
                raise ValueError('invalid or repeated scroll offset')
            offsets.add(offset)
    except Exception:
        return False


def cross_check_capability(qc: QdrantClient, cap_item: str) -> bool:
    """등록된 Capability 규격의 컬렉션에서 항목 이름을 독립된 토큰으로 찾는다."""
    # Feature 적재기는 이 이름으로 CapabilityItem 을 정확 일치 MATCH 한다. 대소문자를 무시한
    # 부분 문자열로 보면 철자가 다른 이름이나 더 긴 이름의 일부도 있다고 판정해,
    # 적재에서 빠질 연결을 검증됐다고 적게 된다. 그래서 그 이름 자체로 나온 자리만 센다.
    token = re.compile(rf"(?<![A-Za-z0-9-]){re.escape(cap_item)}(?![A-Za-z0-9-])")
    offset = None
    offsets = set()
    while True:
        batch, offset = qc.scroll(CAPABILITY_COLLECTION, limit=500,
                                   with_payload=True, with_vectors=False, offset=offset)
        for p in batch:
            text = str(p.payload.get("text", "") or p.payload.get("capabilityItemName", ""))
            if token.search(text):
                return True
        if offset is None:
            return False
        if isinstance(offset, bool) or not isinstance(offset, (int, str)) or offset in offsets:
            raise ValueError('invalid or repeated scroll offset')
        offsets.add(offset)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", default=str(PROJECT_ROOT / "ontology/config/feature_catalog.yaml"))
    ap.add_argument("--strict", action="store_true",
                    help="실측 미존재 항목 1건이라도 있으면 exit 1")
    ap.add_argument("--source-only", action="store_true", help="검토된 원문 근거와 manifest만 검증")
    args = ap.parse_args()

    catalog_path = Path(args.catalog)
    if not catalog_path.exists():
        print(f"🔴 catalog not found: {catalog_path}")
        sys.exit(1)

    d = yaml.safe_load(catalog_path.read_text())
    features = d.get("features", [])
    print("=== Feature Catalog Validation ===")
    try:
        shown = catalog_path.relative_to(PROJECT_ROOT)
    except ValueError:
        shown = catalog_path
    print(f"  Source: {shown}")
    print(f"  Total features: {len(features)} (declared total_features={d.get('total_features', 'N/A')})")

    # Disjoint feature groups internal consistency check (added for D-A fix)
    disjoint_issues = []
    feature_names = {f["name"] for f in features}
    for grp in d.get("disjoint_feature_groups", []):
        for m in grp.get("members", []):
            if m not in feature_names:
                disjoint_issues.append(
                    f"  disjoint_feature_groups[{grp.get('id')}].members='{m}' "
                    f"not found in features list"
                )
    # Per-feature disjoint_with must reference known features
    for f in features:
        for dw in f.get("disjoint_with", []):
            if dw not in feature_names:
                disjoint_issues.append(
                    f"  feature '{f['name']}'.disjoint_with='{dw}' "
                    f"not found in features list"
                )
    if disjoint_issues:
        print(f"\n🔴 Disjoint feature group issues ({len(disjoint_issues)}):")
        for iss in disjoint_issues:
            print(iss)
    else:
        print("  Disjoint feature groups: internal consistency ✅")

    if disjoint_issues and args.strict:
        sys.exit(1)
    if catalog_path.resolve() == (PROJECT_ROOT / 'ontology/config/feature_catalog.yaml').resolve():
        from load_feature_grounding import load_manifest
        manifest, fragments, _ = load_manifest()
        print(f"  Source assertions: {len(manifest['assertions'])}; validated fragments: {len(fragments)}")
    elif args.source_only:
        raise ValueError('--source-only requires the reviewed current catalog')
    if args.source_only:
        return
    qc = QdrantClient(host="localhost", port=6333)
    try:

        summary = {"ie_total": 0, "ie_found": 0, "section_total": 0, "section_found": 0,
                    "cap_total": 0, "cap_found": 0}
        issues = []

        for feat in features:
            name = feat["name"]
            print(f"\n[{name}]")
            # IE check
            for ie in feat.get("related_ies_38_331", []):
                summary["ie_total"] += 1
                ok = cross_check_ie(qc, ie)
                if ok:
                    summary["ie_found"] += 1
                else:
                    issues.append(f"  IE not in {ASN1_COLLECTION}: {ie} (feature='{name}')")
                print(f"    IE  {ie:50s} {'✅' if ok else '🔴'}")
            # Section check
            for sec_info in feat.get("related_sections", []):
                spec = sec_info["spec"]
                section = sec_info["section"]
                summary["section_total"] += 1
                ok = cross_check_section(qc, spec, section)
                if ok:
                    summary["section_found"] += 1
                else:
                    issues.append(f"  Section not in retrieval: {spec} §{section} (feature='{name}')")
                print(f"    Sec {spec:10s} §{section:15s} {'✅' if ok else '🔴'}")
            # Capability check
            for cap in feat.get("capability_items_38_306", []):
                summary["cap_total"] += 1
                ok = cross_check_capability(qc, cap)
                if ok:
                    summary["cap_found"] += 1
                else:
                    issues.append(f"  Capability not in {CAPABILITY_COLLECTION}: {cap} (feature='{name}')")
                print(f"    Cap {cap:50s} {'✅' if ok else '🔴'}")

        print("\n=== Summary ===")
        print(f"  IE       : {summary['ie_found']}/{summary['ie_total']} verified")
        print(f"  Section  : {summary['section_found']}/{summary['section_total']} verified")
        print(f"  Cap item : {summary['cap_found']}/{summary['cap_total']} verified")
        if issues:
            print("\n[Issues — Claude self-curation 정합 검증 필요]")
            for iss in issues:
                print(iss)
            if args.strict:
                sys.exit(1)
        else:
            print("\n✅ All references verified")

        sys.exit(0)

    finally:
        qc.close()


if __name__ == "__main__":
    main()
