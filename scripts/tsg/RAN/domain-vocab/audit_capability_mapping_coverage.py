#!/usr/bin/env python3
"""
audit_capability_mapping_coverage.py — domain_synonyms_*.json 사전 풍부도 측정.

배경: Phase α 진단에서 SPECTRA Q1 6 결함 중 4 결함의 root cause가
  "spec body ↔ 38.306 capability item naming layer 매핑 부재"로 식별됨.
  e.g., `eType-II` (spec body) ↔ `codebookParametersAddition-r16` (38.306) 매핑 0건.

본 스크립트는 사전 자체의 빈 구멍을 정량적으로 측정:
  - 등재된 synonym group 수 (RAN별)
  - ts_terms 총 수
  - 38.306 capability item naming layer 매핑 등재 수 (=`capability_aliases` 키)
  - 알려진 Q1~Q3 root cause term들의 등재/누락 여부
  - WG별 사전 완성도 (등재 / 누락)

사용:
  python3 scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py [--strict] [--json] [--ran N]

종료 코드: 기본 모드는 결함을 보고해도 0. --strict는 읽기 오류·alias 0·coverage < 50%면 1.
--json과 --strict를 함께 쓰면 동일한 JSON 응답을 출력한 뒤 같은 종료 정책을 적용한다.
term 등재·alias 개수는 매핑의 의미적 정확성이나 실제 답변 활용의 증명이 아니다.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

# Q1~Q3 standards-engineer feedback에서 도출된 critical term들 (사전 등재 의무 후보).
# 각 term의 표준 location도 함께 기록 (찾아갈 ground truth).
CRITICAL_TERMS = {
    # Q1 (Rel-16 eType-II codebook)
    "eType-II":            {"spec_body": "38.214 §5.2.2.2.5", "capability": "38.306 §4.2.7.2 codebookParametersAddition-r16"},
    "typeII-r16":          {"spec_body": "38.331 ASN.1 (CodebookConfig)", "capability": "38.306 codebookParameters*"},
    "paramCombination":    {"spec_body": "38.214 Table 5.2.2.2.5-X", "capability": "38.306 codebookParametersAddition-r16 fields"},
    "etype2R2-r16":        {"spec_body": "38.214 Rel-16", "capability": "38.306 §4.2.7.2 (optional marker)"},
    "etype2CJT-r18":       {"spec_body": "38.214 Rel-18 CJT", "capability": "38.306 codebookParametersetype2CJT-r18"},
    # Q2 (TCI-State Rel-15→Rel-20)
    "tci-StatePDSCH":      {"spec_body": "38.331 MIMO-ParametersPerBand", "capability": "38.306 maxNumberConfiguredTCI-StatesPerCC"},
    "TCI-State":           {"spec_body": "38.331 ASN.1", "capability": "38.306 various TCI capability"},
    "ControlResourceSet":  {"spec_body": "38.331 ASN.1 IE", "capability": "(IE 자체이므로 spec body alias 없음, 본문 인용 의무)"},
    # Q3 (Beam Failure Detection / Recovery)
    "BeamFailureDetectionSet-r17": {"spec_body": "38.331 ASN.1 IE Rel-17", "capability": "38.306 bfd-Indication*-r17 (정확 등재 여부 확인 필요)"},
    "CandidateBeamRS-r16": {"spec_body": "38.331 ASN.1 IE Rel-16", "capability": "38.306 candidateBeam-r16"},
    "twoLRRcapability":    {"spec_body": "38.213 §6 Rel-17", "capability": "38.306 twoLRRcapability-r17"},
    # Q4 (LTM Rel-18)
    "LTM":                 {"spec_body": "38.331 ASN.1 LTM-*", "capability": "38.306 ltm-*-r18"},
}


def audit_synonym_file(p: Path, ran_label: str) -> dict:
    """단일 domain_synonyms.json 파일 분석.

    Returns: structured audit result
    """
    if not p.exists():
        return {"ran": ran_label, "status": "🔴 FILE NOT FOUND", "path": str(p)}

    try:
        d = json.loads(p.read_text())
    except Exception as e:
        return {"ran": ran_label, "status": f"🔴 LOAD ERROR: {e}", "path": str(p)}

    synonyms = d.get("synonyms", {})
    spec_mappings = d.get("spec_mappings", {})
    work_item_mappings = d.get("work_item_mappings", {})

    # Count metrics
    total_groups = len(synonyms)
    total_ts_terms = sum(len(info.get("ts_terms", [])) for info in synonyms.values() if isinstance(info, dict))

    # capability_aliases 키 등재 여부 (사전 v2 확장 후보 형식)
    capability_alias_count = sum(
        len(info.get("capability_aliases", {}))
        for info in synonyms.values() if isinstance(info, dict)
    )

    # Critical term 등재 여부
    critical_status = {}
    for term, ref in CRITICAL_TERMS.items():
        found_in_groups = []
        for grp, info in synonyms.items():
            if not isinstance(info, dict):
                continue
            ts_terms = info.get("ts_terms", [])
            if any(term.lower() == t.lower() for t in ts_terms):
                found_in_groups.append(grp)
        critical_status[term] = {
            "registered": bool(found_in_groups),
            "in_groups": found_in_groups,
            "expected_capability_alias": ref["capability"],
        }

    registered = sum(1 for s in critical_status.values() if s["registered"])
    total_critical = len(CRITICAL_TERMS)

    try:
        rel_path = str(p.relative_to(PROJECT_ROOT))
    except ValueError:
        rel_path = str(p.resolve().relative_to(PROJECT_ROOT)) if p.resolve().is_relative_to(PROJECT_ROOT) else str(p)
    return {
        "ran": ran_label,
        "path": rel_path,
        "version": d.get("metadata", {}).get("version", "?"),
        "synonym_groups": total_groups,
        "total_ts_terms": total_ts_terms,
        "capability_alias_count": capability_alias_count,
        "spec_mappings_count": len(spec_mappings),
        "work_item_mappings_count": len(work_item_mappings),
        "critical_term_registered": registered,
        "critical_term_total": total_critical,
        "critical_term_status": critical_status,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ran", type=int, choices=[1, 2, 3, 4, 5],
                    help="단일 RAN만 분석. 미지정 시 base + 5 RAN 모두.")
    ap.add_argument("--strict", action="store_true",
                    help="capability_alias_count == 0 또는 critical_term coverage < 50%면 exit 1")
    ap.add_argument("--json", action="store_true", help="JSON 출력 (CI integration용)")
    args = ap.parse_args()

    audits = []
    if args.ran:
        audits.append(audit_synonym_file(
            axis.tree_path("ontology_config", wg=f"RAN{args.ran}") / "domain_synonyms.json",
            f"RAN{args.ran}"
        ))
    else:
        audits.append(audit_synonym_file(
            PROJECT_ROOT / "ontology/config/domain_synonyms_base.json", "BASE"))
        for r in [1, 2, 3, 4, 5]:
            audits.append(audit_synonym_file(
                axis.tree_path("ontology_config", wg=f"RAN{r}") / "domain_synonyms.json",
                f"RAN{r}"))

    # 출력 형식과 무관하게 같은 strict 판정 기준을 적용한다.
    critical_fail = False
    for a in audits:
        if a.get("status", "").startswith("🔴"):
            critical_fail = True
            continue
        if a["capability_alias_count"] == 0:
            critical_fail = True
        cov = a["critical_term_registered"] / max(a["critical_term_total"], 1)
        if cov < 0.5:
            critical_fail = True

    if args.json:
        print(json.dumps(audits, ensure_ascii=False, indent=2))
        if args.strict and critical_fail:
            sys.exit(1)
        return

    # Pretty print
    print("=" * 78)
    print("Domain vocab capability-mapping coverage audit")
    print("=" * 78)
    for a in audits:
        if a.get("status", "").startswith("🔴"):
            print(f"\n[{a['ran']}] {a['status']}")
            continue
        print(f"\n[{a['ran']}] v{a['version']}  ({a['path']})")
        print(f"  synonym groups       : {a['synonym_groups']}")
        print(f"  ts_terms total       : {a['total_ts_terms']}")
        print(f"  capability_aliases   : {a['capability_alias_count']}  {'🔴' if a['capability_alias_count']==0 else ''}")
        print(f"  spec_mappings        : {a['spec_mappings_count']}")
        print(f"  work_item_mappings   : {a['work_item_mappings_count']}")
        print(f"  critical term coverage: {a['critical_term_registered']}/{a['critical_term_total']} "
              f"({100*a['critical_term_registered']/a['critical_term_total']:.0f}%)")
        # Detailed critical term status
        unregistered = [t for t, s in a['critical_term_status'].items() if not s['registered']]
        if unregistered:
            print(f"  🔴 미등재 critical terms ({len(unregistered)}):")
            for t in unregistered:
                exp = a['critical_term_status'][t]['expected_capability_alias']
                print(f"    - {t:30s} → expected alias: {exp}")

    if args.strict and critical_fail:
        print("\n🔴 STRICT mode: critical gap (capability_alias=0 또는 coverage<50%) → exit 1")
        print("   사전 보완 필요.")
        sys.exit(1)
    elif not critical_fail:
        print("\n✅ Coverage OK")

    sys.exit(0)


if __name__ == "__main__":
    main()
