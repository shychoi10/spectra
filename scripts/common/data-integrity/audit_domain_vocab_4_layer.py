#!/usr/bin/env python3
"""
audit_domain_vocab_4_layer.py — 도메인 어휘의 코드·프롬프트·사전 정적 검사.

도메인 어휘를 사용하는 코드, 답변 입력, 프롬프트 규칙과 사전을 각각 검사한다.
아래 조건은 소스 문자열과 사전 데이터로 판정한다. 실제 함수 호출, 모델에 전달된
입력, 답변의 규칙 준수와 capability alias의 정확성은 별도로 검증한다.

검사하는 네 계층:
  L1 코드: 함수 이름 문자열 출현 수에서 정의 문자열 출현 수를 뺀 값 ≥ 1
  L2 LLM context: generate_answer.py에 _domain_vocab·domain_vocab_snapshot 문자열 존재
  L3 system_prompt: Rule 21/22/23/24 번호와 지정 키워드 중 하나 존재
  L4 사전 데이터: 읽기 오류 없음, 각 critical term coverage ≥ 50%, 전체 alias 수 > 0

사용:
  python3 scripts/common/data-integrity/audit_domain_vocab_4_layer.py [--strict]

Spec: docs/common/standards/ — data-integrity 정책 참조.
Cycle: 코드·답변 입력·프롬프트·사전의 정적 검사 결과를 모아 보고한다.
LLM 호출: 0건. 로컬 소스와 사전 검사 결과를 읽는다.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())


def check_l1_code() -> dict:
    """L1: 함수 이름의 출현 수에서 정의 수를 빼 호출 문자열이 있는지 확인한다."""
    target = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline/retrieve.py"
    text = target.read_text()
    # 문자열 출현 수를 세는 검사이며 실제 실행 횟수를 뜻하지 않는다.
    defs = text.count("def expand_query_with_synonyms(")
    calls = text.count("expand_query_with_synonyms(") - defs
    return {
        "layer": "L1 code",
        "passed": calls >= 1,
        "metric": f"function definition: {defs}, callee: {calls}",
        "violation": "callee = 0 (dead code)" if calls == 0 else None,
    }


def check_l2_llm_context() -> dict:
    """L2: 답변 생성 코드에 어휘 입력 필드와 스냅샷 이름이 있는지 확인한다."""
    target = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline/generate_answer.py"
    text = target.read_text()
    has_field = '"_domain_vocab"' in text or "_domain_vocab" in text
    has_augmentation = "domain_vocab_snapshot" in text
    return {
        "layer": "L2 LLM context",
        "passed": has_field and has_augmentation,
        "metric": f"_domain_vocab field: {has_field}, augmentation label: {has_augmentation}",
        "violation": None if (has_field and has_augmentation) else "field 또는 augmentation 누락",
    }


def check_l3_system_prompt() -> dict:
    """L3: system_prompt.md에 Rule 21/22/23/24 numbered list 등재.

    Rule format: `21. **...**` (numbered) — not "Rule 21" prefix.
    """
    import re
    target = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline/system_prompt.md"
    text = target.read_text()
    # Match `^21. **...**` numbered list format
    required_nums = [21, 22, 23, 24]
    found = {}
    for n in required_nums:
        pattern = rf"^{n}\.\s+\*\*"
        found[n] = bool(re.search(pattern, text, re.MULTILINE))
    keyword_check = any(k in text.lower() for k in [
        "domain synonym", "vocab consultation", "capability alias", "feature catalog"
    ])
    all_found = all(found.values()) and keyword_check
    return {
        "layer": "L3 system_prompt",
        "passed": all_found,
        "metric": f"Rules 21-24 registered: {found}, keyword present: {keyword_check}",
        "violation": None if all_found else f"Missing: {[n for n,v in found.items() if not v]}",
    }


def check_l4_dictionary() -> dict:
    """L4: 사전 capability_aliases count + critical term coverage ≥ 50%."""
    # Run audit_capability_mapping_coverage
    audit_script = PROJECT_ROOT / "scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py"
    result = subprocess.run(
        [sys.executable, str(audit_script), "--json"],
        capture_output=True, text=True, cwd=PROJECT_ROOT
    )
    if result.returncode not in (0, 1):  # 0 = pass, 1 = strict fail (still has data)
        return {"layer": "L4 dictionary", "passed": False, "metric": "audit script error",
                "violation": result.stderr[:200]}
    try:
        audits = json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"layer": "L4 dictionary", "passed": False, "metric": "JSON parse error",
                "violation": "audit script output not JSON"}
    if not isinstance(audits, list):
        return {"layer": "L4 dictionary", "passed": False, "metric": "JSON shape error",
                "violation": "audit script output must be an array"}

    summary = []
    violations = []
    all_50plus = True
    total_cap_alias = 0
    for a in audits:
        if not isinstance(a, dict) or not isinstance(a.get("status", ""), str):
            violations.append("invalid dictionary audit record")
            continue
        if a.get("status", "").startswith("🔴"):
            error = f"{a.get('ran', '?')}: {a['status']}"
            summary.append(error)
            violations.append(error)
            continue
        registered = a.get("critical_term_registered")
        total = a.get("critical_term_total")
        aliases = a.get("capability_alias_count", 0)
        if (any(type(value) is not int or value < 0 for value in (registered, total, aliases))
                or total == 0 or registered > total):
            violations.append(f"{a.get('ran', '?')}: invalid dictionary counts")
            continue
        cov = registered / total
        total_cap_alias += aliases
        summary.append(f"{a['ran']}={a['critical_term_registered']}/{a['critical_term_total']} ({100*cov:.0f}%)")
        if cov < 0.5:
            all_50plus = False

    if not all_50plus:
        violations.append("Some dict < 50% critical coverage")
    if total_cap_alias == 0:
        violations.append("capability_aliases total = 0")

    return {
        "layer": "L4 dictionary",
        "passed": not violations and all_50plus and total_cap_alias > 0,
        "metric": f"capability_aliases total: {total_cap_alias} | critical coverage: {summary}",
        "violation": "; ".join(violations) or None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="L1-L4 중 어느 layer fail 시 exit 1")
    args = ap.parse_args()

    print("=" * 78)
    print("Domain Vocab Integration 4-Layer Audit")
    print("=" * 78)
    print("Per memory `feedback_domain_vocab_mandatory` + 교훈 67")

    checks = [
        check_l1_code(),
        check_l2_llm_context(),
        check_l3_system_prompt(),
        check_l4_dictionary(),
    ]
    passed = sum(1 for c in checks if c["passed"])
    total = len(checks)

    for c in checks:
        mark = "✅" if c["passed"] else "🔴"
        print(f"\n{mark} {c['layer']}")
        print(f"   {c['metric']}")
        if c["violation"]:
            print(f"   ↳ {c['violation']}")

    print(f"\n{'=' * 78}")
    print(f"4-layer audit: {passed}/{total} layers passed")
    if passed == total:
        print(f"✅ 4 layer 정적 존재 검사 통과 (호출·필드·규칙 문구·사전 커버리지의 존재만 확인, 답변에 실제로 적용되는지는 보지 않는다)")
    else:
        print(f"🔴 Domain vocab integration partial — see violations above")

    if args.strict and passed < total:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
