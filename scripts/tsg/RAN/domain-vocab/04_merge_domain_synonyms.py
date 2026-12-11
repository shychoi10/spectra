#!/usr/bin/env python3
"""
domain_synonyms.json 통합 확장

Phase-3, Phase-4, Phase-5 분석 결과를 통합하여 domain_synonyms.json 확장

기존 사전은 병합 뒤에도 손으로 더한 그룹·필드(capability_aliases, related_ies_* 등)를 갖는다.
병합은 도메인 항목의 필드와 메타데이터의 변경 이력을 보존하고 related_sections·ts_terms를 확장한다.
source 가 "original" 인 도메인에서는 base 에 없고 현 Phase-3 어느 WG·release 에도 없는 절 참조
(이전 병합이 옛 Section 매핑에서 추가한 것)를 제거한다. 내용이 바뀌지 않으면 파일을 다시 쓰지 않는다.

Usage:
  python 04_merge_domain_synonyms.py --wg RAN2 --fresh  # 수동 설정 + 새 추출 결과
  python 04_merge_domain_synonyms.py --wg RAN2          # 기존 수동 편집도 보존하며 증분 병합

출력 사전이 없는 최초 실행은 수동 설정에서 시작한다. --fresh는 기존 출력의 추출값을 읽지 않는다.
"""

import argparse
import sys
from pathlib import Path
from collections import defaultdict
from copy import deepcopy
from datetime import datetime

# 경로 설정
PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from phase3_sections import all_section_keys, base_curated_sections, dead_auto_sections  # noqa: E402
from curated_vocabulary import load_curated, read_json, write_json  # noqa: E402


def _resolve_paths(wg: str):
    """WG에 따른 입출력 경로 해석"""
    wg_upper = wg.upper()
    wg_dir = axis.tree_path("ontology_config", wg=wg_upper)

    section_map = wg_dir / "section_domain_mapping.json"
    cr_index = wg_dir / "cr_domain_index.json"
    tr_domains = wg_dir / "tr_new_domains.json"

    output_path = wg_dir / "domain_synonyms.json"
    base_path = output_path if output_path.exists() else wg_dir / "domain_synonyms_base.json"

    return base_path, section_map, cr_index, tr_domains, output_path


def merge_lists(list1: list, list2: list) -> list:
    """두 리스트 병합 (중복 제거)"""
    seen = set()
    result = []
    for item in list1 + list2:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="domain_synonyms.json 통합 확장")
    parser.add_argument("--wg", default="RAN1", help="Working Group (기본: RAN1)")
    parser.add_argument("--fresh", action="store_true", help="WG 수동 설정에서 새로 구성하고 이전 추출 결과를 입력으로 읽지 않는다")
    args = parser.parse_args(argv)

    wg = args.wg.upper()
    base_path, section_map_path, cr_index_path, tr_domains_path, output_path = _resolve_paths(wg)

    print("=" * 60)
    print(f"domain_synonyms 통합 확장 (WG: {wg})")
    print("=" * 60)

    # 1. 기존 domain_synonyms 로드
    print(f"\n[1] 기존 domain_synonyms 로드: {base_path.name}")
    fresh = args.fresh or not output_path.exists()
    original = load_curated(wg) if fresh else read_json(base_path)
    synonyms = original.get("synonyms", {})
    if not synonyms:
        raise ValueError(f"도메인 원본 자료가 비어 있음: {base_path}")
    print(f"    기존 도메인 수: {len(synonyms)}")

    # 2. Section 도메인 매핑 로드
    print(f"\n[2] Section 도메인 매핑 로드: {section_map_path.name}")
    section_map = read_json(section_map_path)
    domain_to_sections = section_map["domain_to_sections"]
    print(f"    Section 매핑 도메인 수: {len(domain_to_sections)}")

    # 3. CR 도메인 인덱스 로드
    print(f"\n[3] CR 도메인 인덱스 로드: {cr_index_path.name}")
    cr_index = read_json(cr_index_path)
    domain_term_freq = cr_index["domain_term_frequency"]
    print(f"    CR 인덱스 도메인 수: {len(domain_term_freq)}")

    # 4. TR 신규 도메인 로드
    print(f"\n[4] TR 신규 도메인 로드: {tr_domains_path.name}")
    tr_domains = read_json(tr_domains_path)
    new_domains = tr_domains["new_domains"]
    print(f"    TR 신규 도메인 수: {len(new_domains)}")

    # 자동 추가한 절 참조가 현재 입력에 있는지 확인한다. 같은 규칙을 05 검증에서도 사용한다.
    base_sections = base_curated_sections(wg)
    live_sections = all_section_keys("RAN", wgs=[wg])
    print(f"\n    현 Phase-3 Section 키({wg}): {len(live_sections)}")

    # 5. 기존 도메인 확장 — 항목의 모든 필드를 보존하고 병합 대상 필드만 갱신한다
    print("\n[5] 기존 도메인 확장 중...")
    enhanced_synonyms = {}
    changes = {
        "new_domains": [],
        "extended_sections": defaultdict(list),
        "extended_terms": defaultdict(list),
        "pruned_sections": defaultdict(list),
    }

    first_build = fresh
    for domain, info in synonyms.items():
        enhanced = deepcopy(info)
        if first_build:
            enhanced.setdefault("source", "original")
        original_sections = info.get("related_sections", [])

        dead = dead_auto_sections(info, base_sections, live_sections)
        if dead:
            enhanced["related_sections"] = [sec for sec in original_sections if sec not in dead]
            changes["pruned_sections"][domain] = sorted(set(dead))

        # Section 매핑에서 추가
        if domain in domain_to_sections:
            new_sections = [sec["sectionId"] for sec in domain_to_sections[domain]]
            enhanced["related_sections"] = merge_lists(enhanced.get("related_sections", []), new_sections)

            added = set(enhanced["related_sections"]) - set(original_sections)
            if added:
                changes["extended_sections"][domain] = sorted(added)

        # CR 빈출 용어에서 추가
        if domain in domain_term_freq:
            freq_terms = list(domain_term_freq[domain].keys())
            original_terms = info.get("ts_terms", [])
            enhanced["ts_terms"] = merge_lists(original_terms, freq_terms)

            added = set(enhanced["ts_terms"]) - set(original_terms)
            if added:
                changes["extended_terms"][domain] = sorted(added)

        enhanced_synonyms[domain] = enhanced

    # 6. 신규 도메인 추가
    print("\n[6] 신규 도메인 추가 중...")
    for domain, info in new_domains.items():
        if info.get("is_new", False) and domain not in enhanced_synonyms:
            enhanced_synonyms[domain] = {
                "description": info.get("description", ""),
                "ts_terms": info.get("ts_terms", []),
                "related_sections": info.get("related_sections", []),
                "context": f"Phase-5 TR {', '.join(info.get('source_trs', [])[:3])}에서 발굴",
                "source": "phase-5-tr",
                "source_trs": info.get("source_trs", [])
            }
            changes["new_domains"].append(domain)

    # 7. 통계 출력
    print("\n[7] 변경 사항:")
    print(f"    - 신규 도메인 추가: {len(changes['new_domains'])}개")
    for d in changes["new_domains"]:
        print(f"        + {d}")

    print(f"    - Section 확장된 도메인: {len(changes['extended_sections'])}개")
    for domain, sections in changes["extended_sections"].items():
        print(f"        {domain}: +{len(sections)} sections")

    print(f"    - 죽은 절 참조를 걷어낸 도메인: {len(changes['pruned_sections'])}개")
    for domain, sections in changes["pruned_sections"].items():
        print(f"        {domain}: -{len(sections)} ({', '.join(sections[:3])}...)")

    print(f"    - 용어 확장된 도메인: {len(changes['extended_terms'])}개")
    for domain, terms in changes["extended_terms"].items():
        print(f"        {domain}: +{len(terms)} terms ({', '.join(terms[:3])}...)")

    # 8. 결과 저장 — 메타데이터와 판 이력은 이어받고, 내용이 바뀐 경우에만 minor 를 올려 이력에 한 줄 더한다
    today = datetime.now().strftime("%Y-%m-%d")
    content_changed = enhanced_synonyms != synonyms
    metadata = deepcopy(original.get("metadata", {}))
    metadata.setdefault("wg", wg)
    if first_build:
        metadata = {
            "version": "2.0.0",
            "original_version": original.get("metadata", {}).get("version", "1.0.0"),
            "created": today,
            "wg": wg,
            "description": f"{wg} Phase 1-5 통합 도메인 용어 매핑 시스템",
            "sources": [
                f"Phase-3 {wg} Section 계층",
                f"Phase-4 {wg} CR modifiesSection",
                f"Phase-5 {wg} TR scope/conclusions"
            ],
            "source_boundary": "curated-v1",
            "curated_sources": original.get("metadata", {}).get("curated_sources", []),
        }
    elif content_changed:
        major, minor, _ = metadata.get("version", "2.0.0").split(".")
        metadata["version"] = f"{major}.{int(minor) + 1}.0"
        metadata["updated"] = today
        metadata.setdefault("enhancement_log", []).append({
            "version": metadata["version"],
            "date": today,
            "what": "04 병합 재실행 — Phase-3 release 별 파서 출력 기준 Section 매핑·CR 빈출 용어 병합, 사라진 자동 절 참조 제거",
            "added_groups": changes["new_domains"],
        })

    output_data = {
        **{k: v for k, v in original.items() if k not in ("metadata", "synonyms", "enhancement_log")},
        "metadata": metadata,
        "synonyms": enhanced_synonyms,
        "enhancement_log": {
            "new_domains_added": changes["new_domains"],
            "sections_extended": {k: len(v) for k, v in changes["extended_sections"].items()},
            "sections_pruned": {k: v for k, v in changes["pruned_sections"].items()},
            "terms_extended": {k: len(v) for k, v in changes["extended_terms"].items()},
            "total_domains": len(enhanced_synonyms),
            "total_sections": sum(len(v.get("related_sections", [])) for v in enhanced_synonyms.values()),
            "total_terms": sum(len(v.get("ts_terms", [])) for v in enhanced_synonyms.values())
        }
    }

    if not content_changed and not first_build:
        print("    내용 변화 없음 — 파일을 다시 쓰지 않는다")
        return output_data

    print(f"\n[8] 결과 저장: {output_path}")
    write_json(output_path, output_data)

    # 9. 최종 통계
    log = output_data["enhancement_log"]
    print("\n[9] 최종 통계:")
    print(f"    - 전체 도메인: {log['total_domains']}개")
    print(f"    - 전체 Section 매핑: {log['total_sections']}개")
    print(f"    - 전체 용어: {log['total_terms']}개")

    print("\n✅ 완료!")
    return output_data


if __name__ == "__main__":
    main()
