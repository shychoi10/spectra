#!/usr/bin/env python3
"""
Phase-3의 절 제목과 계층을 분석해 WG별 section_domain_mapping.json을 생성한다.

Section 제목과 번호를 분석하여 도메인 자동 매핑 생성

Usage:
  python 01_extract_section_domains.py            # RAN1 (기본)
  python 01_extract_section_domains.py --wg RAN2  # RAN2
"""

import argparse
import json
import re
import sys
from pathlib import Path
from collections import defaultdict
from datetime import date

# 경로 설정
PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
from phase3_sections import load_sections  # noqa: E402
from domain_utils import keyword_occurs  # noqa: E402
from curated_vocabulary import write_json  # noqa: E402


def _resolve_paths(wg: str):
    """WG에 따른 입출력 경로 해석"""
    wg_upper = wg.upper()
    wg_dir = axis.tree_path("ontology_config", wg=wg_upper)

    # Phase-3의 release별 파서 출력을 읽는다. 갱신이 끝난 sections.jsonld 대신 이 파일을
    # 사용해야 CR의 release별 절 참조와 연결할 수 있다. 절 키 정규화는 load_sections가 맡는다.
    input_path = axis.tree_path("ontology_output", wg=wg_upper, doc_type="parsed_ts")
    keywords_path = wg_dir / "domain_keywords.json"

    output_path = wg_dir / "section_domain_mapping.json"

    return input_path, keywords_path, output_path


def _load_keywords(keywords_path: Path):
    """외부 키워드 JSON 로드"""
    with open(keywords_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    domain_keywords = data.get("section_domain_keywords", {})
    section_number_patterns = data.get("section_number_patterns", {})
    section_id_overrides = data.get("section_id_overrides", {})
    return domain_keywords, section_number_patterns, section_id_overrides


def infer_domain_from_title(title: str, domain_keywords: dict) -> list:
    """Section 제목에서 도메인 추론 (word-boundary 기반)"""
    if not title:
        return []

    matched_domains = []

    for domain, keywords in domain_keywords.items():
        for keyword in keywords:
            if keyword_occurs(keyword, title):
                matched_domains.append(domain)
                break

    return matched_domains


def infer_domain_from_number(section_id: str, section_number_patterns: dict) -> str:
    """Section 번호에서 도메인 추론 (계층적 매칭)

    sectionId 형태:
      - 단순: '38.331-5.2.3'        → spec='38.331',   sec='5.2.3'
      - sub있음: '38.101-1-6.2.1.1' → spec='38.101-1', sec='6.2.1.1'
      - annex: '38.133-A.4.7.9'     → spec='38.133',   sec='A.4.7.9'

    매칭 우선순위 (긴 것부터):
      1. '{spec}-{sec_depth_N}' (예: '38.101-1-6.2.1.1', '38.101-1-6.2.1', ..., '38.101-1-6')
      2. '{spec}' (전체 spec)
    """
    if not section_number_patterns:
        return None

    # 3GPP spec 패턴: 38.XXX 또는 38.XXX-N (N은 숫자 sub-spec)
    m = re.match(r'^(\d{2}\.\d{3}(?:-\d+)?)(?:-(.+))?$', section_id)
    if not m:
        # 후방호환: 기존 로직 fallback
        parts = section_id.split("-")
        if len(parts) >= 2:
            spec_num = parts[0]
            section_num = parts[1]
            section_parts = section_num.split(".")
            for depth in range(len(section_parts), 0, -1):
                test_pattern = f"{spec_num}-{'.'.join(section_parts[:depth])}"
                if test_pattern in section_number_patterns:
                    return section_number_patterns[test_pattern]
        return None

    spec_num = m.group(1)
    section_num = m.group(2)  # None 가능 (sectionId == spec_num 자체)

    if section_num:
        section_parts = section_num.split(".")
        # 가장 구체적인 것부터 매칭
        for depth in range(len(section_parts), 0, -1):
            test_pattern = f"{spec_num}-{'.'.join(section_parts[:depth])}"
            if test_pattern in section_number_patterns:
                return section_number_patterns[test_pattern]

    # spec 전체 fallback
    if spec_num in section_number_patterns:
        return section_number_patterns[spec_num]

    return None


def _match_override_prefix(section_id: str, overrides: dict) -> str:
    """section_id_overrides에서 가장 구체적인 절 번호에 해당하는 도메인을 반환한다.

    overrides 키는 section_id 또는 prefix (예: '38.113', '38.113-8.2.2').
    일치하는 키가 여러 개면 가장 긴 키에 등록된 값을 반환한다.
    """
    if not overrides:
        return None
    # 긴 prefix 부터 정렬
    candidates = sorted(overrides.keys(), key=len, reverse=True)
    for cand in candidates:
        if section_id == cand or section_id.startswith(cand + ".") or section_id.startswith(cand + "-"):
            return overrides[cand]
    return None


def analyze_sections(sections: list, domain_keywords: dict, section_number_patterns: dict, section_id_overrides: dict = None) -> dict:
    """Section 분석 및 도메인 매핑 생성"""
    section_domain_map = {}
    domain_sections = defaultdict(list)
    stats = {
        "total_sections": 0,
        "mapped_by_override": 0,
        "mapped_by_title": 0,
        "mapped_by_number": 0,
        "unmapped": 0,
        "domains_found": set()
    }
    section_id_overrides = section_id_overrides or {}

    for section in sections:
        section_id = section.get("sectionId", "")
        section_title = section.get("sectionTitle", "")
        level = section.get("level", 0)

        if not section_id:
            continue

        stats["total_sections"] += 1

        # 0. Explicit override (cross-validation patches) — 최우선
        #    값이 "__NONE__" 이면 의도적으로 매핑 없음 (35-domain 어디에도 적합 없는 case)
        override_domain = _match_override_prefix(section_id, section_id_overrides)

        # 1. 제목 기반 도메인 추론
        title_domains = infer_domain_from_title(section_title, domain_keywords)

        # 2. 번호 기반 도메인 추론
        number_domain = infer_domain_from_number(section_id, section_number_patterns)

        # 3. 도메인 결정 (override > 제목 > 번호)
        if override_domain == "__NONE__":
            # 명시적 "no applicable domain" 오버라이드: primary_domain=None (unmapped 카운트)
            primary_domain = None
            stats["unmapped"] += 1
        elif override_domain:
            primary_domain = override_domain
            stats["mapped_by_override"] += 1
        elif title_domains:
            primary_domain = title_domains[0]
            stats["mapped_by_title"] += 1
        elif number_domain:
            primary_domain = number_domain
            stats["mapped_by_number"] += 1
        else:
            primary_domain = None
            stats["unmapped"] += 1

        # 매핑 저장
        section_domain_map[section_id] = {
            "sectionTitle": section_title,
            "level": level,
            "primaryDomain": primary_domain,
            "titleDomains": title_domains,
            "numberDomain": number_domain
        }

        if primary_domain:
            stats["domains_found"].add(primary_domain)
            domain_sections[primary_domain].append({
                "sectionId": section_id,
                "sectionTitle": section_title,
                "level": level
            })

    stats["domains_found"] = sorted(stats["domains_found"])

    return {
        "section_to_domain": section_domain_map,
        "domain_to_sections": dict(domain_sections),
        "statistics": stats
    }


def main():
    parser = argparse.ArgumentParser(description="Phase-3 Section 도메인 매핑 생성")
    parser.add_argument("--wg", default="RAN1", help="Working Group (기본: RAN1)")
    args = parser.parse_args()

    wg = args.wg.upper()
    input_path, keywords_path, output_path = _resolve_paths(wg)

    print("=" * 60)
    print(f"Phase-3 Section 도메인 매핑 생성 (WG: {wg})")
    print("=" * 60)

    # 0. 키워드 로드
    print(f"\n[0] 키워드 로드: {keywords_path.name}")
    domain_keywords, section_number_patterns, section_id_overrides = _load_keywords(keywords_path)
    print(f"    도메인 키워드: {len(domain_keywords)}개 도메인")
    print(f"    섹션 번호 패턴: {len(section_number_patterns)}개")
    print(f"    sectionId override: {len(section_id_overrides)}개")

    # 1. Section 데이터 로드
    print(f"\n[1] Section 데이터 로드: {input_path}")
    sections, n_files = load_sections(wg)
    print(f"    파서 출력 {n_files}개 → release 무관 Section 수: {len(sections)}")

    # 2. 도메인 분석
    print("\n[2] 도메인 분석 중...")
    result = analyze_sections(sections, domain_keywords, section_number_patterns, section_id_overrides)

    # 3. 통계 출력
    stats = result["statistics"]
    print("\n[3] 분석 결과:")
    print(f"    - 전체 Section: {stats['total_sections']}")
    print(f"    - override 매핑: {stats.get('mapped_by_override', 0)}")
    print(f"    - 제목 기반 매핑: {stats['mapped_by_title']}")
    print(f"    - 번호 기반 매핑: {stats['mapped_by_number']}")
    print(f"    - 미매핑: {stats['unmapped']}")
    print(f"    - 발견된 도메인: {len(stats['domains_found'])}")

    # 4. 도메인별 Section 수
    print("\n[4] 도메인별 Section 수:")
    for domain, sections_list in sorted(result["domain_to_sections"].items(),
                                        key=lambda x: len(x[1]), reverse=True):
        print(f"    - {domain}: {len(sections_list)}개")

    # 5. 결과 저장
    print(f"\n[5] 결과 저장: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_data = {
        "metadata": {
            "version": "1.0.0",
            "created": date.today().isoformat(),
            "wg": wg,
            "source": f"Phase-3 parsed_ts/{wg}/ts_*_Rel-*.json (release 무관 키로 접음)",
            "keywords_file": keywords_path.name,
            "description": "Section ID ↔ Domain 자동 매핑"
        },
        "section_to_domain": result["section_to_domain"],
        "domain_to_sections": result["domain_to_sections"],
        "statistics": stats
    }

    write_json(output_path, output_data)

    print("\n✅ 완료!")
    return result


if __name__ == "__main__":
    main()
