#!/usr/bin/env python3
"""
Phase-4 CR의 modifiesSection과 본문을 분석해 WG별 cr_domain_index.json을 생성한다.

CR이 수정하는 Section을 기반으로 도메인 인덱스 생성

Usage:
  python 02_extract_cr_domains.py            # RAN1 (기본)
  python 02_extract_cr_domains.py --wg RAN2  # RAN2
"""

import argparse
import json
import re
import sys
from pathlib import Path
from datetime import date
from collections import defaultdict, Counter

# 경로 설정
PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 「Clauses affected」 필드는 Phase-4 적재기와 같은 규칙으로 해석한다.
sys.path.append(str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
from cr_clause import clause_candidates  # noqa: E402
from domain_utils import keyword_occurs  # noqa: E402
from curated_vocabulary import write_json  # noqa: E402


def _resolve_paths(wg: str):
    """WG에 따른 입출력 경로 해석"""
    wg_upper = wg.upper()
    wg_dir = axis.tree_path("ontology_config", wg=wg_upper)

    # CR→절 참조의 현 정본은 WG 의 Phase-4 생성 코드가 정한다. JSON-LD 생성 단계가 있는 WG 는
    # 그 산출(`cr_extensions.jsonld`)을, 없는 WG(적재기가 파서 출력을 곧장 읽는다)는 파서 출력을 읽는다.
    # 생성 코드가 없는 WG 의 `cr_extensions.jsonld` 는 더 이상 갱신되지 않는 스냅샷이다.
    if (axis.tree_path("scripts", wg=wg_upper, phase=4) / "cr-parser" / "03_generate_cr_jsonld.py").exists():
        cr_input = axis.tree_path("ontology_instances", wg=wg_upper, phase=4) / "cr_extensions.jsonld"
    else:
        cr_input = axis.tree_path("ontology_output", wg=wg_upper, doc_type="parsed_cr") / "cr_documents.json"
    keywords_path = wg_dir / "domain_keywords.json"

    section_map_path = wg_dir / "section_domain_mapping.json"
    output_path = wg_dir / "cr_domain_index.json"

    return cr_input, keywords_path, section_map_path, output_path


def _load_text_keywords(keywords_path: Path) -> dict:
    """외부 키워드 JSON에서 text_domain_keywords 로드"""
    with open(keywords_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get("text_domain_keywords", {})


def _dotted_spec(raw: str) -> str:
    """`38521-1` → `38.521-1` (파서 출력의 spec 번호는 점이 없을 수 있다)."""
    raw = (raw or "").strip().replace(" ", "")
    if "." in raw:
        return raw
    m = re.match(r'^(\d{2})(\d{3})(.*)', raw)
    return f"{m.group(1)}.{m.group(2)}{m.group(3)}" if m else raw


def load_cr_extensions(cr_input: Path, section_domain_map: dict):
    """Phase-4 CR 데이터를 `@graph` 레코드 꼴로 로드한다.

    파서 출력(`cr_documents.json`)이면 「Clauses affected」 칸의 절마다 후보를 차례로 보고 매핑에
    처음 일치한 `<spec>-<절>`을 참조로 저장한다. Phase-4 적재기의 MODIFIES_SECTION 생성 규칙과 같다.
    """
    with open(cr_input, 'r', encoding='utf-8') as f:
        data = json.load(f)
    if cr_input.suffix == ".jsonld":
        return data.get("@graph", [])
    records = []
    for d in data["documents"]:
        spec = _dotted_spec(d.get("spec_number", ""))
        mods = []
        for candidates in clause_candidates(d.get("clauses_affected")):
            for c in candidates:
                key = f"{spec}-{c}"
                if key in section_domain_map:
                    mods.append(key)
                    break
        records.append({
            "@id": f"tdoc:{d['tdoc_number']}",
            "modifiesSection": list(dict.fromkeys(mods)),
            "tdoc:reasonForChange": d.get("reason_for_change") or "",
            "tdoc:summaryOfChange": d.get("summary_of_change") or "",
        })
    return records


def load_section_domain_map(section_map_path: Path):
    """Section 도메인 매핑 로드"""
    with section_map_path.open(encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict) or not isinstance(data.get("section_to_domain"), dict):
        raise ValueError(f"section_to_domain 객체 필요: {section_map_path}")
    return data["section_to_domain"]


def extract_section_id(section_ref: str) -> str:
    """Section 참조에서 도메인 매핑 키(`<spec>-<section>`)를 뽑는다.

    CR 의 modifiesSection 은 release 키 절(`38.202-Rel-15-5.1.1`)을 가리키고, Section 도메인
    매핑은 release를 제외한 키(`38.202-5.1.1`)를 사용하므로 release 부분을 제거해 비교한다.
    """
    if "/" in section_ref:
        section_ref = section_ref.split("/")[-1]
    return re.sub(r'-Rel-\d+-', '-', section_ref, count=1)


def extract_domains_from_text(text: str, text_domain_keywords: dict) -> list:
    """텍스트에서 도메인 키워드 추출 (낱말 판정은 `domain_utils.keyword_occurs`)"""
    if not text:
        return []

    domains = []

    for domain, keywords in text_domain_keywords.items():
        for keyword in keywords:
            if keyword_occurs(keyword, text):
                domains.append(domain)
                break

    return domains


def analyze_crs(crs: list, section_domain_map: dict, text_domain_keywords: dict) -> dict:
    """CR 분석 및 도메인 인덱스 생성"""
    cr_domain_index = {}
    domain_crs = defaultdict(list)
    domain_term_freq = defaultdict(Counter)

    stats = {
        "total_crs": 0,
        "crs_with_sections": 0,
        "crs_with_text_domains": 0,
        "total_section_refs": 0,
        "unique_domains": set()
    }

    for cr in crs:
        cr_id = cr.get("@id", "").replace("tdoc:", "")
        if not cr_id:
            continue

        stats["total_crs"] += 1

        # 1. modifiesSection에서 도메인 추출
        modifies_sections = cr.get("modifiesSection", [])
        if isinstance(modifies_sections, str):
            modifies_sections = [modifies_sections]

        section_domains = []
        for section_ref in modifies_sections:
            stats["total_section_refs"] += 1
            section_id = extract_section_id(section_ref)

            if section_id in section_domain_map:
                domain = section_domain_map[section_id].get("primaryDomain")
                if domain:
                    section_domains.append(domain)

        if section_domains:
            stats["crs_with_sections"] += 1

        # 2. 텍스트에서 도메인 추출
        reason = cr.get("tdoc:reasonForChange", "")
        summary = cr.get("tdoc:summaryOfChange", "")
        text = f"{reason} {summary}"
        text_domains = extract_domains_from_text(text, text_domain_keywords)

        if text_domains:
            stats["crs_with_text_domains"] += 1

        # 3. 도메인 통합 (Section 기반과 본문 기반의 합집합)
        all_domains = sorted(set(section_domains + text_domains))

        # 4. 인덱스 저장
        cr_domain_index[cr_id] = {
            "sectionDomains": sorted(set(section_domains)),
            "textDomains": text_domains,
            "allDomains": all_domains,
            "modifiesSections": [extract_section_id(s) for s in modifies_sections],
            "reasonForChange": reason,
            "summaryOfChange": summary
        }

        # 5. 역인덱스 (도메인 → CR 목록)
        for domain in all_domains:
            stats["unique_domains"].add(domain)
            domain_crs[domain].append(cr_id)

            for keyword in text_domain_keywords.get(domain, []):
                if keyword_occurs(keyword, text):
                    domain_term_freq[domain][keyword] += 1

    stats["unique_domains"] = sorted(stats["unique_domains"])

    return {
        "cr_to_domains": cr_domain_index,
        "domain_to_crs": dict(domain_crs),
        "domain_term_frequency": {k: dict(v) for k, v in domain_term_freq.items()},
        "statistics": stats
    }


def main():
    parser = argparse.ArgumentParser(description="Phase-4 CR 도메인 인덱스 생성")
    parser.add_argument("--wg", default="RAN1", help="Working Group (기본: RAN1)")
    args = parser.parse_args()

    wg = args.wg.upper()
    cr_input, keywords_path, section_map_path, output_path = _resolve_paths(wg)

    print("=" * 60)
    print(f"Phase-4 CR 도메인 인덱스 생성 (WG: {wg})")
    print("=" * 60)

    # 0. 키워드 로드
    print(f"\n[0] 키워드 로드: {keywords_path.name}")
    text_domain_keywords = _load_text_keywords(keywords_path)
    print(f"    텍스트 도메인 키워드: {len(text_domain_keywords)}개 도메인")

    # 1. Section 도메인 매핑 로드
    print(f"\n[1] Section 도메인 매핑 로드: {section_map_path.name}")
    section_domain_map = load_section_domain_map(section_map_path)
    print(f"    로드된 Section 매핑: {len(section_domain_map)}개")

    # 2. CR 확장 데이터 로드
    print(f"\n[2] CR 확장 데이터 로드: {cr_input}")
    crs = load_cr_extensions(cr_input, section_domain_map)
    print(f"    로드된 CR 수: {len(crs)}")

    # 3. 도메인 분석
    print("\n[3] 도메인 분석 중...")
    result = analyze_crs(crs, section_domain_map, text_domain_keywords)

    # 4. 통계 출력
    stats = result["statistics"]
    print("\n[4] 분석 결과:")
    print(f"    - 전체 CR: {stats['total_crs']}")
    print(f"    - Section 기반 매핑된 CR: {stats['crs_with_sections']}")
    print(f"    - 텍스트 기반 매핑된 CR: {stats['crs_with_text_domains']}")
    print(f"    - 총 Section 참조: {stats['total_section_refs']}")
    print(f"    - 발견된 도메인: {len(stats['unique_domains'])}")

    # 5. 도메인별 CR 수
    print("\n[5] 도메인별 CR 수:")
    for domain, cr_list in sorted(result["domain_to_crs"].items(),
                                   key=lambda x: len(x[1]), reverse=True):
        print(f"    - {domain}: {len(cr_list)}개")

    # 6. 도메인별 빈출 용어
    print("\n[6] 도메인별 빈출 용어 (상위 3개):")
    for domain, freq in result["domain_term_frequency"].items():
        top_terms = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:3]
        terms_str = ", ".join([f"{t}({c})" for t, c in top_terms])
        print(f"    - {domain}: {terms_str}")

    # 7. 결과 저장
    print(f"\n[7] 결과 저장: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_data = {
        "metadata": {
            "version": "1.0.0",
            "created": date.today().isoformat(),
            "wg": wg,
            "source": str(cr_input.relative_to(PROJECT_ROOT)),
            "keywords_file": keywords_path.name,
            "description": "CR ID ↔ Domain 인덱스 (Section 기반)"
        },
        "cr_to_domains": result["cr_to_domains"],
        "domain_to_crs": result["domain_to_crs"],
        "domain_term_frequency": result["domain_term_frequency"],
        "statistics": stats
    }

    write_json(output_path, output_data)

    print("\n✅ 완료!")
    return result


if __name__ == "__main__":
    main()
