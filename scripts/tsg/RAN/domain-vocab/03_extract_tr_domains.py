#!/usr/bin/env python3
"""
Phase-5 TR과 TRImpact를 분석해 WG별 tr_new_domains.json을 생성한다.

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: 인과 impact_types/related_sections는 현재 원문 근거가 검증된 주장만 사용한다.
TR 본문과 반영 근거의 검증 기록을 사용해 용어·도메인 사전을 구성한다.
배경: 검증 대기 impact를 사전의 확정된 절 연결로 등록하지 않도록 검사한다.
사용: 기존 --wg CLI; 게이트 실패는 기존 결과를 보존한다.
LLM 호출: 없음.

TR의 scope, conclusions, impactDescription에서 신규 도메인 발굴

Usage:
  python 03_extract_tr_domains.py            # RAN1 (기본)
  python 03_extract_tr_domains.py --wg RAN2  # RAN2
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from datetime import date
from collections import defaultdict

# 경로 설정
PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
from ontology.jsonld_context import reference_identifier  # noqa: E402
from tr_impact_evidence import assess_impacts, require_verified_impacts, claim_of  # noqa: E402
from domain_utils import keyword_occurs  # noqa: E402
from curated_vocabulary import write_json  # noqa: E402


def _resolve_paths(wg: str):
    """WG에 따른 입출력 경로 해석"""
    wg_upper = wg.upper()
    wg_dir = axis.tree_path("ontology_config", wg=wg_upper)
    phase5_dir = axis.tree_path("ontology_instances", wg=wg_upper, phase=5)
    keywords_path = wg_dir / "domain_keywords.json"

    # RAN1: 분리 파일, RAN2+: 통합 파일(tr_ontology.jsonld)
    tr_input = phase5_dir / "technical_reports.jsonld"
    impacts_input = phase5_dir / "tr_impacts.jsonld"
    unified_input = phase5_dir / "tr_ontology.jsonld"

    output_path = wg_dir / "tr_new_domains.json"

    # Phase-5 JSON-LD 생성 단계가 없는 WG는 파서 출력을 입력으로 사용한다.
    # 생성 단계가 있는 WG에서 JSON-LD 산출물이 없으면 FileNotFoundError를 발생시킨다.
    has_jsonld_stage = (axis.tree_path("scripts", wg=wg_upper, phase=5)
                        / "tr-parser" / "02_generate_tr_jsonld.py").exists()
    parsed_dir = None if has_jsonld_stage else axis.tree_path("ontology_output", wg=wg_upper, doc_type="parsed_tr")

    return tr_input, impacts_input, unified_input, parsed_dir, keywords_path, output_path


def _load_keywords(keywords_path: Path):
    """외부 키워드 JSON에서 new_domain_keywords + existing_domains 로드"""
    with open(keywords_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    new_domain_keywords = data.get("new_domain_keywords", {})
    existing_domains = set(data.get("existing_domains", []))
    return new_domain_keywords, existing_domains


def _load_parsed_list(parsed_dir: Path, filename: str) -> list:
    with open(parsed_dir / filename, 'r', encoding='utf-8') as f:
        return json.load(f)


def _normalize_jsonld(records: list, fields: tuple[str, ...]) -> list:
    """RAN1의 @vocab 필드와 RAN2~4 생성 코드의 tdoc: 필드를 같은 분석 형태로 읽는다."""
    return [{"@id": record.get("@id", ""),
             **{field: record.get(field, record.get(f"tdoc:{field}", "")) or "" for field in fields}}
            for record in records]


def load_technical_reports(tr_input: Path, unified_input: Path, parsed_dir: Path | None):
    """Phase-5 TR 데이터 로드. 파서 출력이 정본인 WG 는 그것을, 아니면 분리 파일 우선·통합 파일 @type 필터."""
    if parsed_dir is not None:
        return [{"@id": f"tr:{d['trNumber']}", "trTitle": d.get("trTitle") or "",
                 "scope": d.get("scope") or "", "conclusions": d.get("conclusions") or ""}
                for d in _load_parsed_list(parsed_dir, "tr_documents.json")]
    if tr_input.exists():
        with open(tr_input, 'r', encoding='utf-8') as f:
            records = json.load(f)["@graph"]
        return _normalize_jsonld(records, ("trTitle", "scope", "conclusions"))
    if unified_input.exists():
        with open(unified_input, 'r', encoding='utf-8') as f:
            graph = json.load(f).get("@graph", [])
        return _normalize_jsonld([item for item in graph if item.get("@type") == "TechnicalReport"],
                                 ("trTitle", "scope", "conclusions"))
    raise FileNotFoundError(f"Phase-5 TR JSON-LD 없음: {tr_input} · {unified_input}")


def load_tr_impacts(impacts_input: Path, unified_input: Path, parsed_dir: Path | None):
    """Phase-5 TRImpact 데이터 로드. 파서 출력이 정본인 WG 는 그것을, 아니면 분리 파일 우선·통합 파일 @type 필터."""
    if parsed_dir is not None:
        return [{"impactType": d.get("impactType") or "",
                 "impactOfTR": {"@id": f"tr:{d['trNumber']}"},
                 "impactDescription": d.get("impactDescription") or "",
                 "affectedSection": d.get("impactsSection") or "",
                 "impactsSpec": {"@id": f"spec:{d['impactsSpec']}"} if d.get("impactsSpec") else ""}
                for d in _load_parsed_list(parsed_dir, "tr_impacts.json")]
    if impacts_input.exists():
        with open(impacts_input, 'r', encoding='utf-8') as f:
            records = json.load(f)["@graph"]
        return _normalize_jsonld(records, IMPACT_FIELDS)
    if unified_input.exists():
        with open(unified_input, 'r', encoding='utf-8') as f:
            graph = json.load(f).get("@graph", [])
        return _normalize_jsonld([item for item in graph if item.get("@type") == "TRImpact"],
                                 IMPACT_FIELDS)
    raise FileNotFoundError(f"Phase-5 TRImpact JSON-LD 없음: {impacts_input} · {unified_input}")


IMPACT_FIELDS = ("impactType", "impactOfTR", "impactDescription", "affectedSection",
                 "impactsSpec", "impactsSection", "candidateImpactsSpec", "candidateImpactsSection")


def extract_tr_number(tr_id) -> str:
    """TR ID에서 번호 추출. dict({"@id": "tr:X"})와 str 모두 지원."""
    if not isinstance(tr_id, (str, dict)):
        return ""
    return reference_identifier(tr_id)


def detect_new_domains(text: str, new_domain_keywords: dict) -> dict:
    """텍스트에서 신규 도메인 후보 탐지"""
    if not text:
        return {}

    detected = {}

    for domain, info in new_domain_keywords.items():
        for keyword in info["keywords"]:
            if keyword_occurs(keyword, text):
                if domain not in detected:
                    detected[domain] = {
                        "matched_keywords": [],
                        "description": info["description"]
                    }
                detected[domain]["matched_keywords"].append(keyword)

    return detected


def analyze_trs(trs: list, impacts: list, new_domain_keywords: dict,
                existing_domains: set) -> dict:
    """TR 분석 및 신규 도메인 발굴"""
    new_domains = defaultdict(lambda: {
        "description": "",
        "source_trs": [],
        "matched_keywords": set(),
        "related_sections": [],
        "impact_types": set(),
        "ts_terms": set()
    })

    tr_domain_map = {}

    stats = {
        "total_trs": 0,
        "trs_with_new_domain": 0,
        "total_impacts": 0,
        "new_section_impacts": 0
    }

    # 1. TR scope/conclusions 분석
    for tr in trs:
        tr_id = tr.get("@id", "")
        tr_number = extract_tr_number(tr_id)
        tr_title = tr.get("trTitle", "")
        scope = tr.get("scope", "")
        conclusions = tr.get("conclusions", "")

        stats["total_trs"] += 1

        full_text = f"{tr_title} {scope} {conclusions}"
        detected = detect_new_domains(full_text, new_domain_keywords)

        if detected:
            stats["trs_with_new_domain"] += 1
            tr_domain_map[tr_number] = list(detected.keys())

            for domain, info in detected.items():
                new_domains[domain]["description"] = info["description"]
                new_domains[domain]["source_trs"].append(tr_number)
                new_domains[domain]["matched_keywords"].update(info["matched_keywords"])
                new_domains[domain]["ts_terms"].update(info["matched_keywords"])

    # 2. TRImpact 분석 (Section 영향)
    for impact in impacts:
        stats["total_impacts"] += 1
        # Candidate descriptions remain source records, not established TS changes.
        if impact.get('evidenceStatus') != 'source_verified':
            continue

        impact_type = impact.get("impactType", "")
        tr_ref = impact.get("impactOfTR", "")
        tr_number = extract_tr_number(tr_ref)
        description = impact.get("impactDescription", "")
        claim = claim_of(impact)
        affected_section = claim["impactsSection"]
        impacts_spec = claim["impactsSpec"]

        if impact_type == "NewSection":
            stats["new_section_impacts"] += 1

        if tr_number in tr_domain_map:
            for domain in tr_domain_map[tr_number]:
                new_domains[domain]["impact_types"].add(impact_type)

                if affected_section:
                    spec_num = extract_tr_number(impacts_spec) if impacts_spec else ""
                    section_id = f"{spec_num}-{affected_section}" if spec_num else affected_section
                    new_domains[domain]["related_sections"].append(section_id)

                detected = detect_new_domains(description, new_domain_keywords)
                for d, info in detected.items():
                    if d == domain:
                        new_domains[domain]["ts_terms"].update(info["matched_keywords"])

    # 3. 결과 정리
    result = {}
    for domain, info in new_domains.items():
        result[domain] = {
            "description": info["description"],
            "source_trs": sorted(set(info["source_trs"])),
            "matched_keywords": sorted(info["matched_keywords"]),
            "related_sections": sorted(set(info["related_sections"])),
            "impact_types": sorted(info["impact_types"]),
            "ts_terms": sorted(info["ts_terms"]),
            "is_new": domain not in existing_domains
        }

    return {
        "new_domains": result,
        "tr_to_domains": tr_domain_map,
        "statistics": stats
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Phase-5 TR 신규 도메인 발굴")
    parser.add_argument("--wg", default="RAN1", help="Working Group (기본: RAN1)")
    args = parser.parse_args(argv)

    wg = args.wg.upper()
    tr_input, impacts_input, unified_input, parsed_dir, keywords_path, output_path = _resolve_paths(wg)

    print("=" * 60)
    print(f"Phase-5 TR 신규 도메인 발굴 (WG: {wg})")
    print("=" * 60)

    # 0. 키워드 로드
    print(f"\n[0] 키워드 로드: {keywords_path.name}")
    new_domain_keywords, existing_domains = _load_keywords(keywords_path)
    print(f"    신규 도메인 키워드: {len(new_domain_keywords)}개")
    print(f"    기존 도메인: {len(existing_domains)}개")

    # 1. TR 데이터 로드
    src = parsed_dir / "tr_documents.json" if parsed_dir else (tr_input if tr_input.exists() else unified_input)
    print(f"\n[1] TR 데이터 로드: {src}")
    trs = load_technical_reports(tr_input, unified_input, parsed_dir)
    print(f"    로드된 TR 수: {len(trs)}")

    # 2. TRImpact 데이터 로드
    src2 = parsed_dir / "tr_impacts.json" if parsed_dir else (impacts_input if impacts_input.exists() else unified_input)
    print(f"\n[2] TRImpact 데이터 로드: {src2}")
    impacts = load_tr_impacts(impacts_input, unified_input, parsed_dir)
    require_verified_impacts(PROJECT_ROOT, wg, impacts)
    # Re-assess current source bytes after normalization, rather than trusting a
    # serialized status or dropping a verified claim's status with JSON-LD keys.
    assess_impacts(PROJECT_ROOT, wg, impacts)
    print(f"    로드된 TRImpact 수: {len(impacts)}")

    # 3. 도메인 분석
    print("\n[3] 신규 도메인 분석 중...")
    result = analyze_trs(trs, impacts, new_domain_keywords, existing_domains)

    # 4. 통계 출력
    stats = result["statistics"]
    print("\n[4] 분석 결과:")
    print(f"    - 전체 TR: {stats['total_trs']}")
    print(f"    - 신규 도메인 감지 TR: {stats['trs_with_new_domain']}")
    print(f"    - 전체 TRImpact: {stats['total_impacts']}")
    print(f"    - NewSection Impact: {stats['new_section_impacts']}")

    # 5. 발견된 신규 도메인
    print("\n[5] 발견된 도메인:")
    new_count = 0
    existing_count = 0

    for domain, info in sorted(result["new_domains"].items()):
        status = "🆕 NEW" if info["is_new"] else "✅ EXISTS"
        if info["is_new"]:
            new_count += 1
        else:
            existing_count += 1

        print(f"\n    [{status}] {domain}")
        print(f"        설명: {info['description']}")
        print(f"        소스 TR: {', '.join(info['source_trs'][:3])}")
        print(f"        용어: {', '.join(info['ts_terms'][:5])}")
        if info["related_sections"]:
            print(f"        관련 Section: {', '.join(info['related_sections'][:3])}")

    print(f"\n    요약: 신규 {new_count}개, 기존 확장 {existing_count}개")

    # 6. 결과 저장
    print(f"\n[6] 결과 저장: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    output_data = {
        "metadata": {
            "version": "1.0.0",
            "created": date.today().isoformat(),
            "wg": wg,
            "source": f"{src.relative_to(PROJECT_ROOT)}, {src2.relative_to(PROJECT_ROOT)}",
            "keywords_file": keywords_path.name,
            "description": "TR 기반 신규 도메인 발굴 결과",
            "inputs": [{"path": str(path.relative_to(PROJECT_ROOT)),
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                        for path in dict.fromkeys((src, src2, keywords_path))]
        },
        "new_domains": result["new_domains"],
        "tr_to_domains": result["tr_to_domains"],
        "statistics": stats
    }

    write_json(output_path, output_data)

    print("\n✅ 완료!")
    return result


if __name__ == "__main__":
    main()
