#!/usr/bin/env python3
"""audit_multi_hop_coverage.py — 답변의 후속 조회 후보를 정적 검사한다.

Spec: docs/capability/answer/flywheel/lessons/fix_recipes.yaml FR-012
      scripts/capability/answer/answer_pipeline/system_prompt.md Rule 28
Cycle: 답변의 참조 추출, 반복 출현·미조회 설명 확인, 검토용 결과 보고.
LLM 호출: 0건. 저장된 답변 본문을 읽는다.

답변에 등장하는 절 번호, 규격 번호와 식별자에서 후속 조회 후보를 찾는다.
각 참조가 본문에 반복해서 나오거나, 같은 문단에 해당 참조를 조회하지 못했다는
구체적인 설명이 있는지 확인한다.

검사 항목:
  M-01: 답변 본문 references 중 follow-up 인용 또는 honest-gap 명시 비율 ≥ 80%
  M-02: blanket "Honest gap" disclaimer 없이 미인용 reference 잔존 0건

검토 보조 도구:
  출현 횟수 두 번 이상을 후속 인용의 간접 지표로 사용한다. 한 번만 인용하고
  충분히 설명한 답변도 미충족으로 분류할 수 있으므로, 결과는 사람이 답변을
  검토할 때 사용한다. 실제 조회 여부는 조회 기록과 원문을 대조해 확인한다.
  통합 검사에서는 --summary로 호출하며 종료 코드는 항상 0이다.
  개별 답변에 이 정적 기준을 적용하려면 --strict를 명시한다.

사용:
  python3 scripts/common/data-integrity/audit_multi_hop_coverage.py <answer.md>
  python3 scripts/common/data-integrity/audit_multi_hop_coverage.py --all
  python3 scripts/common/data-integrity/audit_multi_hop_coverage.py --all --summary  # 게이트용 (항상 exit 0)
  python3 scripts/common/data-integrity/audit_multi_hop_coverage.py <answer.md> --strict  # 정밀 review
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# 참조 추출 규칙은 retrieve.extract_multi_hop_refs를 가져와 재사용한다.
sys.path.insert(0, str(ROOT / "scripts" / "capability" / "answer" / "answer_pipeline"))


def _get_extract_fn():
    """참조 추출 함수를 가져온다. import 실패 시 None을 반환한다."""
    try:
        from retrieve import extract_multi_hop_refs  # type: ignore
        return extract_multi_hop_refs
    except Exception:
        return None


# 특정 참조를 조회하지 못했다는 구체적인 설명을 찾는 패턴.
_PRECISE_GAP_RE = re.compile(
    r"(referenced but (?:body )?not fetched|not cited but exists|not retrieved|"
    r"본문 (?:미인용|미fetch|미추출)|별도 lookup|follow-up 필요|verbatim 미인용)",
    re.IGNORECASE,
)
# 어떤 참조가 빠졌는지 밝히지 않는 단독 제목 패턴.
_BLANKET_GAP_RE = re.compile(r"(?:^|\n)\s*[-*]?\s*Honest gap\s*$", re.IGNORECASE | re.MULTILINE)


def audit_answer(path: Path, extract_fn) -> dict:
    text = path.read_text(encoding="utf-8")
    result = {"file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
              "violations": [], "checks": []}

    refs = extract_fn(text) if extract_fn else []
    # entity / clause / section / external_spec 중 follow-up 가치 있는 것만
    actionable = [r for r in refs if r["kind"] in ("clause", "entity", "external_spec")]

    if not actionable:
        result["checks"].append({"id": "M-01", "name": "actionable refs", "value": 0,
                                  "note": "follow-up 후보 references 없음 — multi-hop 무관", "ok": True})
        return result

    # 출현 두 번 이상 또는 같은 문단의 구체적인 미조회 설명을 정적 충족 조건으로 쓴다.
    paragraphs = re.split(r'\n\s*\n', text)
    covered = 0
    uncovered = []
    for r in actionable:
        occurrences = text.count(r["ref"])
        has_precise_gap = any(r['ref'] in paragraph and _PRECISE_GAP_RE.search(paragraph)
                              for paragraph in paragraphs)
        if occurrences >= 2 or has_precise_gap:
            covered += 1
        else:
            uncovered.append(r["ref"])

    coverage = covered / len(actionable) * 100
    ok_m01 = coverage >= 80.0
    result["checks"].append({
        "id": "M-01", "name": "reference follow-up coverage",
        "actionable": len(actionable), "covered": covered,
        "coverage_pct": round(coverage, 1), "expected": ">= 80%", "ok": ok_m01,
    })
    if not ok_m01:
        result["violations"].append(
            f"M-01: multi-hop coverage {coverage:.1f}% < 80% — uncovered: {uncovered[:5]}")

    # M-02: blanket disclaimer + 미인용 reference 동시 존재 = 회피
    has_blanket = bool(_BLANKET_GAP_RE.search(text))
    ok_m02 = not (has_blanket and uncovered)
    result["checks"].append({
        "id": "M-02", "name": "no blanket gap with uncovered refs",
        "blanket_disclaimer": has_blanket, "uncovered_count": len(uncovered),
        "ok": ok_m02,
    })
    if not ok_m02:
        result["violations"].append(
            f"M-02: blanket 'Honest gap' + {len(uncovered)} uncovered refs — 정밀 gap disclosure 로 교체")

    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("answer", nargs="?", help="답변 .md 경로")
    parser.add_argument("--all", action="store_true",
                        help="docs/capability/answer/cases/ 하위 모든 답변 검사")
    parser.add_argument("--strict", action="store_true", help="위반 시 exit 1 (정밀 review opt-in)")
    parser.add_argument("--summary", action="store_true",
                        help="aggregate 카운트만 + 항상 exit 0 (run_all 게이트용 advisory)")
    args = parser.parse_args()

    extract_fn = _get_extract_fn()
    if extract_fn is None:
        print("[WARN] retrieve.extract_multi_hop_refs import 실패 — audit 를 건너뜀 (SKIP: 검사하지 않았다. exit 0 은 통과가 아니다)")
        return 1 if args.strict and not args.summary else 0

    targets: list[Path] = []
    if args.all:
        for root in (ROOT / "docs" / "capability" / "answer" / "cases", ROOT / "docs" / "capability" / "answer" / "evaluation"):
            for sub in root.rglob("q*.md"):
                targets.append(sub)
            for sub in root.rglob("*spectra_answer*.md"):
                targets.append(sub)
    elif args.answer:
        targets.append(Path(args.answer).resolve())
    else:
        print("사용: audit_multi_hop_coverage.py <answer.md> 또는 --all")
        return 0

    total_violations = 0
    scanned = 0
    advisory_flags = 0
    input_errors = 0
    for t in sorted(set(targets)):
        try:
            r = audit_answer(t, extract_fn)
        except (OSError, UnicodeError) as exc:
            input_errors += 1
            print(f"[ERROR] 답변을 읽지 못했습니다: {t}: {exc}")
            continue
        scanned += 1
        total_violations += len(r["violations"])
        if r["violations"]:
            advisory_flags += 1
        if not args.summary:
            mark = "✅" if not r["violations"] else "🔴"
            print(f"\n{mark} {r['file']}")
            for c in r["checks"]:
                print(f"    {c}")
            for v in r["violations"]:
                print(f"    ❌ {v}")

    if args.summary:
        # 게이트용 advisory — 항상 exit 0
        print(f"multi_hop_coverage (ADVISORY): scanned {scanned} answers, "
              f"{advisory_flags} flagged for manual multi-hop review, {input_errors} input errors "
              f"(heuristic proxy — false positive 가능, blocking 아님)")
        return 0

    print(f"\n=== TOTAL violations: {total_violations} ===")
    if args.strict and (total_violations > 0 or input_errors):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
