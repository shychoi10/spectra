#!/usr/bin/env python3
"""
audit_docs_consistency.py — 지정 문서·산출물의 키워드 존재 감사.

배경: feedback loop flywheel ⑦ 정합 update 단계의 자동 검증.
시스템 layer 변경 (ontology / 사전 / Feature catalog / KG) 후 지정 파일마다
any_of 키워드가 하나 이상 있는지 검사한다. 갱신 이력·내용 정합·실제 KG 값은
검증하지 않으며, 아래 rationale의 과거 수치를 다시 측정하지 않는다.

cycle ⑦ 단계의 보조 감사다. --strict는 파일·키워드 누락 시 exit 1이다.

검증 대상:
  - v2.0/v2.1 클래스 명시 (Phase-7 README, Phase-3 spec docs)
  - Feature catalog 명시 (관련 phase docs)
  - F-2 사전 (domain_synonyms v2.x.0)
  - F-1.6 Neo4j Feature instances

사용:
  python3 scripts/common/data-integrity/audit_docs_consistency.py
  python3 scripts/common/data-integrity/audit_docs_consistency.py --strict

Spec: docs/common/standards/ — data-integrity 정책 참조.
Cycle: 2026-05-23 — Phase K 헤더 audit fields 보강.
LLM 호출: 0건 (정합 검증 / 데이터 무결성 검사 only).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

#: 이 감사가 단언하는 값이 실측된 TSG. **사유**: 아래 CHECKS 의 근거 수치는 전부 RAN
#: 산출에서 잰 것이라, 다른 TSG 를 이 목록에 더하면 재지 않은 것을 단언하게 된다.
#: 넓히는 방법은 목록 추가가 아니라 그 TSG 에서 같은 값을 재는 것이다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)


def _docs(pattern: str, wgs=WGS) -> list[str]:
    """WG 마다 한 벌인 경로를 편다. TSG 는 WG 가 스스로 알므로 여기에 적지 않는다."""
    return [pattern.format(tsg=axis.tsg_of(w), wg=w) for w in wgs]


PHASE7_README = "docs/tsg/{tsg}/formal/{wg}/phase-7/README.md"

# 시스템 영향 영역과 docs 정합 매트릭스
CHECKS = [
    {
        "name": "v2.0 RRCParameter / CapabilityItem in Phase-7 README",
        "files": _docs(PHASE7_README),
        "any_of": ["RRCParameter", "CapabilityItem", "classType"],
        "rationale": "v2.0 신규 클래스 phase-7 ts_sections에 적용됨. README baseline에 명시.",
    },
    {
        "name": "v2.1 PerformanceRequirement in RAN4 phase-7 README",
        "files": _docs(PHASE7_README, ("RAN4",)),
        "any_of": ["PerformanceRequirement"],
        "rationale": "RAN4 ts_sections에 10,760 PerformanceRequirement (v2.1). README 명시 의무.",
    },
    {
        "name": "v2.1 ConformanceTest in RAN5 phase-7 README",
        "files": _docs(PHASE7_README, ("RAN5",)),
        "any_of": ["ConformanceTest"],
        "rationale": "RAN5 ts_sections에 9,268+ ConformanceTest (v2.1). README 명시 의무.",
    },
    {
        "name": "v2.1 ConformanceTest in RAN4 phase-7 README (BS test)",
        "files": _docs(PHASE7_README, ("RAN4",)),
        "any_of": ["ConformanceTest"],
        "rationale": "RAN4 ts_sections에 1,825 ConformanceTest (BS test, v2.1).",
    },
    {
        "name": "Procedure classType in Phase-7 README (RAN1-3, RAN4/5는 PerfReq/ConfTest 본질)",
        "files": _docs(PHASE7_README, ("RAN1", "RAN2", "RAN3")),
        "any_of": ["Procedure"],
        "rationale": "RAN1-3 ts_sections에 379 Procedure (v2.0+v2 pseudo-code). RAN4/5는 본질이 PerfReq/ConfTest이므로 별도 check (위 행 참조).",
    },
    {
        "name": "Ontology Entity Classes (v2→v3.0) in 운영 rulebook",
        "files": ["docs/common/process/spectra_operations_rulebook.md"],
        "any_of": ["v2.1", "PerformanceRequirement", "ConformanceTest"],
        "rationale": "엔티티 클래스 어휘는 CLAUDE.md §4에서 "
                     "spectra_operations_rulebook.md §4.1로 de-echo 됨(CLAUDE.md §4 헤더 명시). "
                     "신규 클래스/속성 도입 시 그 SoT 정합 update 의무.",
    },
    {
        "name": "Autonomous Self-Improvement Flywheel 표준 docs 존재 (RAN과 동일 위상)",
        "files": [
            "docs/capability/answer/flywheel/README.md",
            "docs/capability/answer/flywheel/process/flywheel-process.md",
            "docs/capability/answer/flywheel/process/audit-tools.md",
            "docs/capability/answer/flywheel/system-architecture/overview.md",
        ],
        "any_of": ["Flywheel", "autonomous", "정합 update", "self improvement"],
        "rationale": "2026-05-15 RAN과 동일 위상의 별도 폴더로 정착. 4 핵심 docs 모두 존재 의무.",
    },
    {
        "name": "⑥a 진화 검증 도구 + 1차 cycle baseline (2026-05-15)",
        "files": [
            "scripts/capability/answer/answer_pipeline/evaluate_evolution.py",
            "docs/capability/answer/flywheel/cycles/cycle-01-q1-q3-2026-05-11/evolution-validation.md",
        ],
        "any_of": ["evaluate_evolution", "Evolution Validation", "회귀", "진화"],
        "rationale": "Flywheel 9단계 중 ⑥a 진화 검증 도구 + 1차 cycle 진화 보고서 baseline.",
    },
    {
        "name": "implementation_process.md 교훈 65-72 누적",
        "files": ["docs/common/process/implementation_process.md"],
        "any_of": ["교훈 72", "교훈 71", "교훈 70", "교훈 69", "교훈 68", "교훈 67", "교훈 66", "교훈 65"],
        "rationale": "본 cycle 교훈 65-72 누적 등재 의무.",
    },
    {
        "name": "F-2.0 사전 BASE.json v1.1.0",
        "files": ["ontology/config/domain_synonyms_base.json"],
        "any_of": ["1.1.0", "codebook_typeII", "capability_aliases"],
        "rationale": "F-2.0 sprint으로 BASE v1.0 → v1.1.0 + 11 신규 group.",
    },
    {
        "name": "F-2.0 사전 RAN1-5 v2.x.0",
        "files": _docs("ontology/config/tsg/{tsg}/formal/{wg}/domain_synonyms.json"),
        "any_of": ["codebook_typeII", "capability_aliases"],
        "rationale": "5 RAN dict v2.x.0 모두 codebook_typeII / capability_aliases 등재.",
    },
    {
        "name": "Feature catalog yaml 존재 (F-1.0)",
        "files": ["ontology/config/feature_catalog.yaml"],
        "any_of": ["Rel-16 Enhanced Type-II Codebook", "self-bias acknowledged", "capability_items_38_306"],
        "rationale": "F-1.0 verified Feature catalog (20 features).",
    },
]


def audit_check(check: dict) -> dict:
    """단일 check 실행."""
    files_passed = []
    files_failed = []
    files_missing = []

    for fp in check["files"]:
        p = PROJECT_ROOT / fp
        if not p.exists():
            files_missing.append(fp)
            continue
        try:
            text = p.read_text()
        except Exception:
            files_missing.append(fp)
            continue
        if any(kw in text for kw in check["any_of"]):
            files_passed.append(fp)
        else:
            files_failed.append(fp)

    total = len(check["files"])
    passed_count = len(files_passed)
    return {
        "name": check["name"],
        "rationale": check["rationale"],
        "passed": passed_count == total and not files_missing,
        "ratio": f"{passed_count}/{total}",
        "files_failed": files_failed,
        "files_missing": files_missing,
        "any_of": check["any_of"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true",
                    help="누락 발견 시 exit 1 (CI gate)")
    args = ap.parse_args()

    print("=" * 78)
    print("Docs ↔ System Consistency Audit (Flywheel ⑦ 정합 update 검증)")
    print("=" * 78)

    results = []
    for check in CHECKS:
        r = audit_check(check)
        results.append(r)
        mark = "✅" if r["passed"] else "🔴"
        print(f"\n{mark} {r['name']} ({r['ratio']})")
        print(f"   Rationale: {r['rationale']}")
        if r["files_failed"]:
            print(f"   🔴 Files missing keyword:")
            for f in r["files_failed"]:
                print(f"     - {f}")
        if r["files_missing"]:
            print(f"   ⚠️  Files not found:")
            for f in r["files_missing"]:
                print(f"     - {f}")

    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    print(f"\n{'=' * 78}")
    print(f"Overall: {passed}/{total} consistency checks passed")
    if passed == total:
        print(f"✅ 모든 점검 파일에서 지정 키워드가 하나 이상 발견됨 (키워드 존재 검사, 내용 정합은 보지 않는다)")
    else:
        print(f"🔴 Inconsistency detected — Flywheel ⑦ 정합 update 미완료")

    if args.strict and passed < total:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
