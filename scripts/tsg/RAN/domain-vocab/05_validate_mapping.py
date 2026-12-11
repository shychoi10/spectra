#!/usr/bin/env python3
"""
도메인 용어 매핑 시스템 검증

Phase 1-5 통합 결과 검증 및 품질 메트릭 분석

Usage:
  python 05_validate_mapping.py            # RAN1 (기본)
  python 05_validate_mapping.py --wg RAN2  # RAN2
"""

import argparse
import json
import sys
from pathlib import Path
from collections import Counter, defaultdict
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
    wg_lower = wg.lower()
    wg_dir = axis.tree_path("ontology_config", wg=wg_upper)
    logs_dir = PROJECT_ROOT / "logs/tsg/RAN/domain-vocab"

    section_map = wg_dir / "section_domain_mapping.json"
    cr_index = wg_dir / "cr_domain_index.json"
    tr_domains = wg_dir / "tr_new_domains.json"
    report = logs_dir / f"validation_report_{wg_lower}.json"

    enhanced = wg_dir / "domain_synonyms.json"
    original = wg_dir / "domain_synonyms_base.json"

    return enhanced, original, section_map, cr_index, tr_domains, report


def load_json(path: Path) -> dict:
    if path.exists():
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def validate_enhanced_synonyms(enhanced_path: Path, original_path: Path):
    enhanced = load_json(enhanced_path)
    original = load_curated(original_path.parent.name) if original_path.name == "domain_synonyms_base.json" else load_json(original_path)

    synonyms = enhanced.get("synonyms", {})
    original_synonyms = original.get("synonyms", {})

    validation = {
        "total_domains": len(synonyms),
        "original_domains": len(original_synonyms),
        # 병합뿐 아니라 TR 추출과 직접 편집으로 추가한 그룹도 있으므로 source별로 집계한다.
        "domains_by_source": dict(sorted(Counter(v.get("source") or "(없음)" for v in synonyms.values()).items())),
        "new_domains": [],
        "extended_domains": [],
        "issues": [],
        "domains_with_issues": [],
        "quality_scores": {}
    }

    # 같은 파일을 비교하는 호환 경로에서는 마지막 병합(04)이 남긴 확장 기록을 읽는다.
    self_compare = enhanced_path.resolve() == original_path.resolve()
    if self_compare:
        log = enhanced.get("enhancement_log", {})
        sec_ext, term_ext = log.get("sections_extended", {}), log.get("terms_extended", {})
        for domain in sorted(set(sec_ext) | set(term_ext)):
            validation["extended_domains"].append({
                "domain": domain,
                "terms_added": term_ext.get(domain, 0),
                "sections_added": sec_ext.get(domain, 0)
            })

    # 04가 제거하는 자동 절 참조를 같은 규칙으로 확인한다. 남아 있으면 main에서 실패로 처리한다.
    wg = enhanced.get("metadata", {}).get("wg") or enhanced_path.parent.name
    base_sections = base_curated_sections(wg)
    live_sections = all_section_keys("RAN", wgs=[wg])
    validation["dead_auto_sections"] = {}
    validation["unresolved_sections_by_source"] = defaultdict(int)

    for domain, info in synonyms.items():
        previous_issue_count = len(validation["issues"])
        dead = dead_auto_sections(info, base_sections, live_sections)
        if dead:
            validation["dead_auto_sections"][domain] = dead
            validation["issues"].append(f"{domain}: 가리킬 절이 없는 자동 절 참조 {len(dead)}건")
        for sec in info.get("related_sections", []):
            if sec not in live_sections:
                validation["unresolved_sections_by_source"][info.get("source") or "(없음)"] += 1

        source = info.get("source", "original")
        ts_terms = info.get("ts_terms", [])
        sections = info.get("related_sections", [])
        description = info.get("description", "")

        if source == "phase-5-tr":
            validation["new_domains"].append({
                "domain": domain,
                "description": description,
                "terms_count": len(ts_terms),
                "sections_count": len(sections),
                "source_trs": info.get("source_trs", [])
            })
        elif domain in original_synonyms and not self_compare:
            orig = original_synonyms[domain]
            orig_terms = len(orig.get("ts_terms", []))
            orig_sections = len(orig.get("related_sections", []))

            if len(ts_terms) > orig_terms or len(sections) > orig_sections:
                validation["extended_domains"].append({
                    "domain": domain,
                    "terms_added": len(ts_terms) - orig_terms,
                    "sections_added": len(sections) - orig_sections
                })

        quality = {
            "has_description": bool(description),
            "has_terms": len(ts_terms) > 0,
            "has_sections": len(sections) > 0,
            "terms_count": len(ts_terms),
            "sections_count": len(sections)
        }

        score = 0
        if quality["has_description"]:
            score += 25
        if quality["has_terms"]:
            score += 25 + min(25, len(ts_terms) * 5)
        if quality["has_sections"]:
            score += 25 + min(25, len(sections) * 2)

        quality["score"] = min(100, score)
        validation["quality_scores"][domain] = quality

        if not description:
            validation["issues"].append(f"{domain}: 설명 없음")
        if len(ts_terms) == 0:
            validation["issues"].append(f"{domain}: 용어 없음")
        if len(validation["issues"]) > previous_issue_count:
            validation["domains_with_issues"].append(domain)

    return validation


def validate_section_mapping(section_map_path: Path):
    section_map = load_json(section_map_path)
    stats = section_map.get("statistics", {})
    domain_to_sections = section_map.get("domain_to_sections", {})

    # 01 이 매핑 경로를 mapped_by_* 로 나눠 적는다(override · title · number). 고정된 두 키만 더하면
    # 새 경로가 생길 때마다 매핑된 절이 빠진다 — 경로 전부를 더하고 total - unmapped 와 맞는지 본다.
    mapped = sum(v for k, v in stats.items() if k.startswith("mapped_by_"))
    total, unmapped = stats.get("total_sections", 0), stats.get("unmapped", 0)
    if mapped != total - unmapped:
        raise ValueError(f"section 매핑 통계 불일치: mapped_by_* 합 {mapped} ≠ total {total} - unmapped {unmapped}")

    validation = {
        "total_sections": total,
        "mapped_sections": mapped,
        "unmapped_sections": unmapped,
        "coverage_rate": 0,
        "domains_found": len(domain_to_sections),
        "domain_distribution": {}
    }

    if validation["total_sections"] > 0:
        validation["coverage_rate"] = round(
            validation["mapped_sections"] / validation["total_sections"] * 100, 1
        )

    for domain, sections in domain_to_sections.items():
        validation["domain_distribution"][domain] = len(sections)

    return validation


def validate_cr_index(cr_index_path: Path):
    cr_index = load_json(cr_index_path)
    stats = cr_index.get("statistics", {})
    domain_to_crs = cr_index.get("domain_to_crs", {})
    term_freq = cr_index.get("domain_term_frequency", {})
    cr_to_domains = cr_index.get("cr_to_domains", {})

    # 실매핑 커버리지: cr_to_domains.allDomains 기반 (section+text 통합)
    total_crs = stats.get("total_crs", 0) or len(cr_to_domains)
    crs_with_any_domain = sum(1 for v in cr_to_domains.values() if v.get("allDomains"))
    crs_with_section_only = stats.get("crs_with_sections", 0)
    crs_with_text_only = stats.get("crs_with_text_domains", 0)

    validation = {
        "total_crs": total_crs,
        "crs_with_domain": crs_with_any_domain,
        "crs_with_sections": crs_with_section_only,
        "crs_with_text_domains": crs_with_text_only,
        "coverage_rate": 0,
        "section_only_coverage_rate": 0,
        "unique_domains": len(domain_to_crs),
        "top_domains": [],
        "term_richness": {}
    }

    if validation["total_crs"] > 0:
        validation["coverage_rate"] = round(
            validation["crs_with_domain"] / validation["total_crs"] * 100, 1
        )
        validation["section_only_coverage_rate"] = round(
            validation["crs_with_sections"] / validation["total_crs"] * 100, 1
        )

    sorted_domains = sorted(domain_to_crs.items(), key=lambda x: len(x[1]), reverse=True)
    validation["top_domains"] = [
        {"domain": d, "cr_count": len(crs)}
        for d, crs in sorted_domains[:5]
    ]

    for domain, freq in term_freq.items():
        validation["term_richness"][domain] = {
            "unique_terms": len(freq),
            "total_occurrences": sum(freq.values())
        }

    return validation


def validate_tr_domains(tr_domains_path: Path):
    tr_data = load_json(tr_domains_path)
    new_domains = tr_data.get("new_domains", {})
    stats = tr_data.get("statistics", {})

    validation = {
        "total_trs_analyzed": stats.get("total_trs", 0),
        "trs_with_new_domain": stats.get("trs_with_new_domain", 0),
        "new_domains_found": [],
        "domain_quality": {}
    }

    for domain, info in new_domains.items():
        if info.get("is_new", False):
            validation["new_domains_found"].append({
                "domain": domain,
                "description": info.get("description", ""),
                "source_trs": info.get("source_trs", []),
                "terms_count": len(info.get("ts_terms", [])),
                "sections_count": len(info.get("related_sections", []))
            })

            quality_score = 0
            if info.get("description"):
                quality_score += 30
            if len(info.get("ts_terms", [])) >= 3:
                quality_score += 30
            if len(info.get("related_sections", [])) >= 1:
                quality_score += 20
            if len(info.get("source_trs", [])) >= 1:
                quality_score += 20

            validation["domain_quality"][domain] = quality_score

    return validation


def calculate_overall_metrics(synonyms_val, section_val, cr_val, tr_val):
    metrics = {
        "coverage": {
            "domains_total": synonyms_val["total_domains"],
            "domains_original": synonyms_val["original_domains"],
            "domains_new": len(synonyms_val["new_domains"]),
            "domains_by_source": synonyms_val["domains_by_source"],
            "domains_extended": len(synonyms_val["extended_domains"]),
            "sections_coverage": section_val["coverage_rate"],
            "cr_coverage": cr_val["coverage_rate"]
        },
        "quality": {
            "avg_quality_score": 0,
            "domains_with_high_quality": 0,
            "domains_with_issues": len(synonyms_val["domains_with_issues"])
        },
        "richness": {
            "total_terms": sum(q["terms_count"] for q in synonyms_val["quality_scores"].values()),
            "total_sections": sum(q["sections_count"] for q in synonyms_val["quality_scores"].values()),
            "avg_terms_per_domain": 0,
            "avg_sections_per_domain": 0
        },
        "improvement": {
            "domains_added": len(synonyms_val["new_domains"]),
            "terms_added": sum(d["terms_added"] for d in synonyms_val["extended_domains"]),
            "sections_added": sum(d["sections_added"] for d in synonyms_val["extended_domains"])
        }
    }

    scores = [q["score"] for q in synonyms_val["quality_scores"].values()]
    if scores:
        metrics["quality"]["avg_quality_score"] = round(sum(scores) / len(scores), 1)
        metrics["quality"]["domains_with_high_quality"] = sum(1 for s in scores if s >= 70)

    n_domains = synonyms_val["total_domains"]
    if n_domains > 0:
        metrics["richness"]["avg_terms_per_domain"] = round(
            metrics["richness"]["total_terms"] / n_domains, 1
        )
        metrics["richness"]["avg_sections_per_domain"] = round(
            metrics["richness"]["total_sections"] / n_domains, 1
        )

    return metrics


def generate_report(wg: str):
    enhanced_path, original_path, section_map_path, cr_index_path, tr_domains_path, report_path = _resolve_paths(wg)
    for required in (enhanced_path, original_path, section_map_path, cr_index_path, tr_domains_path):
        read_json(required)

    print("=" * 60)
    print(f"도메인 용어 매핑 시스템 검증 (WG: {wg})")
    print("=" * 60)

    print(f"\n[1] Enhanced Synonyms 검증: {enhanced_path.name}")
    synonyms_val = validate_enhanced_synonyms(enhanced_path, original_path)
    print(f"    전체 도메인: {synonyms_val['total_domains']}개")
    print(f"    신규 도메인: {len(synonyms_val['new_domains'])}개")
    print(f"    확장된 도메인: {len(synonyms_val['extended_domains'])}개")

    print(f"\n[2] Section 매핑 검증: {section_map_path.name}")
    section_val = validate_section_mapping(section_map_path)
    print(f"    전체 Section: {section_val['total_sections']}개")
    print(f"    매핑된 Section: {section_val['mapped_sections']}개")
    print(f"    커버리지: {section_val['coverage_rate']}%")

    print(f"\n[3] CR 인덱스 검증: {cr_index_path.name}")
    cr_val = validate_cr_index(cr_index_path)
    print(f"    전체 CR: {cr_val['total_crs']}개")
    print(f"    도메인 매핑된 CR: {cr_val['crs_with_domain']}개")
    print(f"    커버리지: {cr_val['coverage_rate']}%")

    print(f"\n[4] TR 신규 도메인 검증: {tr_domains_path.name}")
    tr_val = validate_tr_domains(tr_domains_path)
    print(f"    분석된 TR: {tr_val['total_trs_analyzed']}개")
    print(f"    신규 도메인 발견: {len(tr_val['new_domains_found'])}개")

    print("\n[5] 전체 품질 메트릭 계산 중...")
    overall = calculate_overall_metrics(synonyms_val, section_val, cr_val, tr_val)

    print("\n📊 전체 메트릭:")
    print(f"    - 도메인 수: {overall['coverage']['domains_total']} (source 별 {overall['coverage']['domains_by_source']})")
    print(f"    - Section 커버리지: {overall['coverage']['sections_coverage']}%")
    print(f"    - CR 커버리지: {overall['coverage']['cr_coverage']}%")
    print(f"    - 평균 품질 점수: {overall['quality']['avg_quality_score']}/100")
    print(f"    - 전체 용어: {overall['richness']['total_terms']}개")
    print(f"    - 전체 Section 매핑: {overall['richness']['total_sections']}개")

    if synonyms_val["issues"]:
        print(f"\n⚠️ 발견된 이슈 ({len(synonyms_val['issues'])}개):")
        for issue in synonyms_val["issues"][:5]:
            print(f"    - {issue}")

    unresolved = synonyms_val["unresolved_sections_by_source"]
    print(f"\n🔗 Phase-3 에 없는 절 참조 (source 별): {dict(sorted(unresolved.items())) or '없음'}")

    print(f"\n🆕 신규 도메인 ({len(synonyms_val['new_domains'])}개):")
    for d in synonyms_val["new_domains"]:
        desc = d['description'][:50] if d['description'] else 'N/A'
        print(f"    - {d['domain']}: {desc}...")

    report = {
        "metadata": {
            "generated": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "wg": wg,
            "version": "1.0.0"
        },
        "enhanced_synonyms": synonyms_val,
        "section_mapping": section_val,
        "cr_index": cr_val,
        "tr_domains": tr_val,
        "overall_metrics": overall
    }

    report_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(report_path, report)

    print(f"\n[6] 리포트 저장: {report_path}")
    print("\n✅ 검증 완료!")

    return report


def main():
    parser = argparse.ArgumentParser(description="도메인 용어 매핑 시스템 검증")
    parser.add_argument("--wg", default="RAN1", help="Working Group (기본: RAN1)")
    args = parser.parse_args()

    report = generate_report(args.wg.upper())
    dead = report["enhanced_synonyms"]["dead_auto_sections"]
    if dead:
        print(f"\n❌ 가리킬 절이 없는 자동 절 참조가 남음: {sum(len(v) for v in dead.values())}건 ({len(dead)}개 도메인) — 04 를 다시 돌린다")
        sys.exit(1)


if __name__ == "__main__":
    main()
