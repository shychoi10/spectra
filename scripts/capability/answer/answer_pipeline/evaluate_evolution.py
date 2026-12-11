#!/usr/bin/env python3
"""
evaluate_evolution.py — Flywheel cycle ⑥a의 답변 문자열 지표·문자열 패턴 비교.

배경: 1차 cycle 종료 후 사용자 지적 — "답변 진화의 검증 과정이 필요.
진화된 줄 어떻게 알아?" → cycle ⑥ self-eval과 별도로 ⑥a 진화 검증 단계 신설.

표식 개수와 등록된 문자열 패턴의 변화만 측정한다. 원문 일치·인용의 진위·답변 품질이나
개선의 인과관계는 검사하지 않으며, 표식 증가를 진화 입증으로 판정하지 않는다.

검증 차원:
  1. 정량 메트릭 diff (prev vs curr)
     - lines / ASN.1 verbatim blocks / Verbatim quotes / Rule mentions /
       matched_features / cross-WG cite / vocab gap disclosure /
       defect audit markers
  2. 답변별 메트릭 diff (이전 답변이 없으면 기존 계산상 0을 기준으로 표시)
  3. curr 본문의 등록된 문자열 패턴 검색 (주변 제외 표지 적용)
  4. 비교 보고서 markdown 생성 — 답변·패턴이 없으면 회귀 검사 미실행으로 표시

case 독립성: 질문 목록(q1~q4)·spec 번호·결함 리터럴을 코드에 두지 않는다.
  - 평가 대상 = curr 디렉토리에 실재하는 답변 markdown (prev 와 파일 key 로 짝짓기)
  - cross-WG cite = spec_chapter_map.yaml(SoT) 로 인용 spec → WG 해석 후 주 WG 밖 인용 수
  - 회귀 패턴 = docs/capability/answer/standards/answer_regression_patterns.yaml

사용: 아래 변수는 기존 이전·현재 답변 폴더와 저장할 보고서 경로로 바꾼다.
  PREVIOUS_ANSWERS="/path/to/previous_answers"
  CURRENT_ANSWERS="/path/to/current_answers"
  COMPARISON_REPORT="/path/to/comparison_report.md"
  python3 scripts/capability/answer/answer_pipeline/evaluate_evolution.py \\
      --prev-dir "$PREVIOUS_ANSWERS" \\
      --curr-dir "$CURRENT_ANSWERS" \\
      --output "$COMPARISON_REPORT"
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common"))

import spec_registry  # noqa: E402  (spec → WG 매핑 단일 SoT 로더)
from common.atomic_io import write_text_atomic  # noqa: E402

# 회귀 검출 패턴은 데이터 파일에 둔다 — 결함 리터럴을 검증 코드에 박으면 그 코드가 특정
# 벤치마크 케이스에 over-fit 된다 (lessons P-031 / R18). 코드는 검출 로직만 갖는다.
REGRESSION_PATTERNS_PATH = PROJECT_ROOT / "docs/capability/answer/standards/answer_regression_patterns.yaml"

# 메트릭 key → 보고서에 출력할 의미. 순서가 곧 표의 행 순서.
METRIC_MEANINGS = {
    "lines": "splitlines()로 센 본문 줄 수",
    "asn1_blocks": "```asn1 문자열 출현 수 (본문·문법·원문 일치 미검사)",
    "verbatim_quotes": "줄 첫머리의 인용구 표식 매칭 수 (원문 대조 없음)",
    "rule_mentions": "Rule + 숫자 정규식 매칭 수 (규칙 준수 미검사)",
    "matched_features_kw": "matched_features / Feature catalog 문자열 출현 수",
    "cross_wg_cites": "본문의 spec 번호 매칭 중 최다 WG 밖 출현 수 (인용 진위 미검사)",
    "cited_wg_span": "매칭된 spec 번호에서 해석된 서로 다른 WG 수",
    "vocab_gap_kw": "vocab_gap / vocab gap 문자열 출현 수",
    "defect_markers": "❶❷❸❹❺❻ 문자 출현 수 (결함 내용 미검사)",
    "self_bias_marker": "설정된 self-bias 문자열 중 하나라도 있으면 1",
}
METRIC_KEYS = list(METRIC_MEANINGS)

# spec 번호 참조 정규식은 SoT(spec_chapter_map.yaml)의 series 목록에서 생성된다.
_SPEC_REF_RE = spec_registry.spec_reference_regex(prefix=r"(?<!\d)", suffix=r"(?!\d)")


def validate_regression_patterns(patterns: list) -> list:
    """Validate literal-search inputs before searching or reading answers."""
    if not isinstance(patterns, list):
        raise ValueError("regression patterns must be a list")
    for index, row in enumerate(patterns):
        if not isinstance(row, dict):
            raise ValueError(f"regression pattern {index}: mapping required")
        if not isinstance(row.get("pattern"), str) or not row["pattern"]:
            raise ValueError(f"regression pattern {index}: nonempty literal required")
        if not isinstance(row.get("context"), str):
            raise ValueError(f"regression pattern {index}: context string required")
        markers = row.get("exclude_context_markers")
        if not isinstance(markers, list) or any(not isinstance(m, str) or not m for m in markers):
            raise ValueError(f"regression pattern {index}: nonempty exclusion strings required")
    return patterns


def load_regression_patterns(path: Path | None = None) -> list:
    """회귀 검출 패턴 목록을 데이터 파일에서 로드한다 (없으면 빈 목록)."""
    p = Path(path) if path else REGRESSION_PATTERNS_PATH
    if not p.exists():
        return []
    doc = yaml.safe_load(p.read_text(encoding="utf-8"))
    if doc is None:
        return []
    if not isinstance(doc, dict):
        raise ValueError("regression pattern document must be a mapping")
    return validate_regression_patterns(doc.get("patterns", []))


def cited_wg_distribution(text: str) -> Counter:
    """답변이 인용한 spec 을 소유 WG 로 집계한다 (spec → WG 해석은 SoT 만 사용)."""
    dist: Counter = Counter()
    for m in _SPEC_REF_RE.finditer(text):
        wg = spec_registry.wg_for_spec(m.group(1), default=None)
        if wg:
            dist[wg] += 1
    return dist


def metrics_for_answer(text: str) -> dict:
    """단일 답변 markdown 정량 메트릭."""
    wg_dist = cited_wg_distribution(text)
    # 주 WG(최다 인용) 밖의 인용 = cross-WG 연결의 case-independent proxy.
    dominant = wg_dist.most_common(1)[0][1] if wg_dist else 0
    return {
        "lines": len(text.splitlines()),
        "asn1_blocks": text.count("```asn1"),
        "verbatim_quotes": len(re.findall(r'^>\s+\*"', text, re.MULTILINE)),
        "rule_mentions": len(re.findall(r'Rule\s+\d+', text)),
        "matched_features_kw": text.count("matched_features") + text.count("Feature catalog"),
        "cross_wg_cites": sum(wg_dist.values()) - dominant,
        "cited_wg_span": len(wg_dist),
        "vocab_gap_kw": text.count("vocab_gap") + text.count("vocab gap"),
        "defect_markers": sum(text.count(m) for m in ["❶", "❷", "❸", "❹", "❺", "❻"]),
        "self_bias_marker": int(any(k in text for k in [
            "self-bias acknowledged", "Claude self-curation", "self-bias"
        ])),
    }


def detect_regressions(text: str, patterns: list) -> list:
    """이전 cycle defect pattern 재발 검출."""
    violations = []
    for p in validate_regression_patterns(patterns):
        pattern = p["pattern"]
        idx = 0
        while True:
            i = text.find(pattern, idx)
            if i == -1: break
            context = text[max(0, i-200):i+100]
            # Check exclude markers
            if any(m in context for m in p["exclude_context_markers"]):
                idx = i + len(pattern); continue
            violations.append({
                "pattern": pattern,
                "context_desc": p["context"],
                "snippet": text[max(0, i-50):i+len(pattern)+50].replace("\n", " "),
            })
            break  # 1 violation per pattern enough
    return violations


def compare_pair(prev_path: Path | None, curr_path: Path, patterns: list | None = None) -> dict:
    """단일 prev/curr 답변 쌍 비교."""
    previous_exists = prev_path is not None and prev_path.exists()
    prev_text = prev_path.read_text(encoding="utf-8") if previous_exists else ""
    curr_text = curr_path.read_text(encoding="utf-8")

    prev_m = metrics_for_answer(prev_text) if prev_text else {}
    curr_m = metrics_for_answer(curr_text)

    diff = {}
    for k in curr_m:
        prev_v = prev_m.get(k, 0)
        curr_v = curr_m[k]
        diff[k] = curr_v - prev_v

    regressions = detect_regressions(curr_text, patterns or []) if curr_text else []

    def _rel(p: Path) -> str:
        try:
            return str(p.resolve().relative_to(PROJECT_ROOT))
        except (ValueError, OSError):
            return str(p)

    return {
        "prev_file": _rel(prev_path) if previous_exists else None,
        "curr_file": _rel(curr_path),
        "prev_metrics": prev_m,
        "curr_metrics": curr_m,
        "diff": diff,
        "regressions": regressions,
    }


def aggregate_results(results: list) -> dict:
    """답변별 결과 통합 (쌍 개수는 디렉토리에서 발견된 만큼)."""
    total = {"prev": {}, "curr": {}, "diff": {}, "regression_count": 0}
    for k in METRIC_KEYS:
        total["prev"][k] = sum(r["prev_metrics"].get(k, 0) for r in results)
        total["curr"][k] = sum(r["curr_metrics"].get(k, 0) for r in results)
        total["diff"][k] = total["curr"][k] - total["prev"][k]
    total["regression_count"] = sum(len(r["regressions"]) for r in results)
    return total


def render_report(results: list, total: dict, prev_label: str, curr_label: str,
                  patterns: list | None = None, patterns_path: Path | None = None) -> str:
    """측정 범위와 미실행 검사를 밝히는 Markdown 비교 보고서 생성."""
    md = []
    md.append(f"# Answer Metric Comparison Report — {prev_label} → {curr_label}")
    md.append("")
    md.append(f"**Cycle**: ⑥a 답변 비교 (flywheel)")
    md.append(f"**Method**: 본문 표식 개수 diff + 등록된 문자열 패턴 검색")
    md.append(f"**Note**: 본 보고서는 ground truth 아님 — 외부 표준 엔지니어 검수 (⑧) 의무 유지")
    md.append("")
    md.append("---")
    md.append("")
    md.append(f"## 1. 종합 메트릭 비교 ({len(results)} 답변 합계)")
    md.append("")
    paired = sum(r["prev_file"] is not None for r in results)
    md.append(f"이전 답변 있음: {paired}건 / 이전 답변 없음: {len(results) - paired}건")
    md.append("이전 답변이 없는 항목은 계산상 prev=0이다. 이 차이를 개선 효과로 해석하지 않는다.")
    md.append("")
    md.append("| 메트릭 | prev | curr | diff | 의미 |")
    md.append("|---|---:|---:|---:|---|")
    for k in METRIC_KEYS:
        p = total["prev"][k]; c = total["curr"][k]; d = total["diff"][k]
        sign = "+" if d > 0 else ""
        md.append(f"| `{k}` | {p} | {c} | {sign}{d} | {METRIC_MEANINGS.get(k, '')} |")
    md.append("")
    md.append("---")
    md.append("")
    md.append("## 2. 답변별 메트릭 비교")
    md.append("")
    for r in results:
        curr_name = Path(r["curr_file"]).name
        md.append(f"### {curr_name}")
        md.append("")
        if r["prev_file"]:
            md.append(f"- prev: `{r['prev_file']}`")
        md.append(f"- curr: `{r['curr_file']}`")
        md.append("")
        md.append("| 메트릭 | prev | curr | diff |")
        md.append("|---|---:|---:|---:|")
        for k in METRIC_KEYS:
            p = r["prev_metrics"].get(k, 0); c = r["curr_metrics"][k]; d = r["diff"][k]
            sign = "+" if d > 0 else ""
            md.append(f"| `{k}` | {p} | {c} | {sign}{d} |")
        md.append("")
    md.append("---")
    md.append("")
    md.append("## 3. 등록된 회귀 문자열 패턴 검색")
    md.append("")
    selected_patterns = Path(patterns_path) if patterns_path is not None else REGRESSION_PATTERNS_PATH
    try:
        patterns_label = selected_patterns.resolve().relative_to(PROJECT_ROOT)
    except (ValueError, OSError):
        patterns_label = selected_patterns
    md.append(f"검사 대상 패턴: {len(patterns or [])}건 (`{patterns_label}`)")
    md.append("")
    if not results:
        md.append("**회귀 검사 미실행** — 비교 대상 답변이 없음.")
    elif not patterns:
        md.append("**회귀 검사 미실행** — 설정된 패턴이 없음.")
    elif total["regression_count"] == 0:
        md.append("**등록된 문자열 패턴 일치 0건** — 이 결과는 모든 결함의 부재를 증명하지 않는다.")
    else:
        md.append(f"**문자열 패턴 일치 {total['regression_count']}건** — 원문·문맥 대조가 필요하다.")
        md.append("")
        for r in results:
            for v in r["regressions"]:
                md.append(f"- `{Path(r['curr_file']).name}`:")
                md.append(f"  - Pattern: `{v['pattern']}`")
                md.append(f"  - Context: {v['context_desc']}")
                md.append(f"  - Snippet: `{v['snippet']}`")
    md.append("")
    md.append("---")
    md.append("")
    md.append("## 4. 문자열 지표 변화와 검증 범위")
    md.append("")
    increased = [k for k in METRIC_KEYS if total["diff"][k] > 0]
    if increased:
        md.append("증가한 문자열 지표:")
        for k in increased:
            md.append(f"- `{k}`: +{total['diff'][k]}")
    else:
        md.append("증가한 문자열 지표 없음.")
    md.append("")
    md.append("**품질 개선 판정: 미실행** — 정확성·의미적 지지·원문 일치·인과 효과를 검사하지 않았다.")

    md.append("")
    md.append("---")
    md.append("")
    md.append("## 5. 한계")
    md.append("")
    md.append("- 본 정량 메트릭은 **proxy 지표** — 답변 품질 ground truth 아님.")
    md.append("- 답변 작성자·평가자와 사람 검수의 수행 여부는 이 도구가 확인하지 않는다.")
    md.append("- 외부 표준 엔지니어 spot-check (cycle ⑧) 의무 유지.")
    return "\n".join(md)


def answer_key(path: Path) -> str:
    """답변 파일 → prev/curr 짝짓기 key. 선두 질문 id(`q<N>`)가 있으면 그것, 없으면 stem."""
    m = re.match(r"(q\d+)", path.stem, re.IGNORECASE)
    return m.group(1).lower() if m else path.stem.lower()


def discover_pairs(prev_dir: Path, curr_dir: Path) -> list:
    """curr 디렉토리의 답변 markdown 전부를 prev 의 같은 key 파일과 짝짓는다.

    질문 id 목록을 코드에 박지 않는다 — 디렉토리에 있는 답변이 곧 평가 대상.
    prev 에 짝이 없으면 prev=None (신규 답변).
    """
    def index(directory: Path) -> dict[str, Path]:
        if not directory.is_dir():
            raise ValueError(f"answer directory does not exist: {directory}")
        by_key: dict[str, Path] = {}
        for path in sorted(directory.glob("*.md")):
            if not path.is_file():
                continue
            key = answer_key(path)
            if key in by_key:
                raise ValueError(f"ambiguous answer key {key}: {by_key[key].name}, {path.name}")
            by_key[key] = path
        return by_key

    prev_by_key = index(prev_dir)
    curr_by_key = index(curr_dir)
    return [(prev_by_key.get(key), curr_by_key[key]) for key in sorted(curr_by_key)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prev-dir", required=True, help="이전 cycle 답변 디렉토리")
    ap.add_argument("--curr-dir", required=True, help="현재 cycle 답변 디렉토리")
    ap.add_argument("--output", required=True, help="진화 보고서 markdown 출력 경로")
    ap.add_argument("--regression-patterns", default=None,
                    help=f"회귀 패턴 YAML (기본: {REGRESSION_PATTERNS_PATH.relative_to(PROJECT_ROOT)})")
    ap.add_argument("--strict", action="store_true", help="회귀 발견 시 exit 1")
    args = ap.parse_args()

    prev_dir = Path(args.prev_dir)
    curr_dir = Path(args.curr_dir)
    output = Path(args.output)
    try:
        patterns = load_regression_patterns(args.regression_patterns)
    except (OSError, ValueError, yaml.YAMLError) as exc:
        ap.error(str(exc))

    try:
        pairs = discover_pairs(prev_dir, curr_dir)
        source_paths = {p.resolve() for directory in (prev_dir, curr_dir)
                        for p in directory.glob("*.md") if p.is_file()}
        selected_patterns = Path(args.regression_patterns) if args.regression_patterns else REGRESSION_PATTERNS_PATH
        source_paths.add(selected_patterns.resolve())
        if output.resolve() in source_paths:
            raise ValueError("report output must differ from answer and pattern inputs")
        if output.resolve().parent in {prev_dir.resolve(), curr_dir.resolve()}:
            raise ValueError("save the report outside both answer directories")
        results = [compare_pair(prev, curr, patterns) for prev, curr in pairs]
    except (OSError, ValueError) as exc:
        ap.error(str(exc))

    total = aggregate_results(results)
    report_md = render_report(results, total, prev_dir.name, curr_dir.name,
                              patterns, args.regression_patterns)

    output.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(output, report_md)

    try:
        out_rel = output.resolve().relative_to(PROJECT_ROOT)
    except (ValueError, OSError):
        out_rel = output
    print(f"✅ Evolution validation report → {out_rel}")
    print(f"   Pairs analyzed: {len(results)}")
    print(f"   Regression patterns: {len(patterns)}")
    print(f"   Total regressions: {total['regression_count']}")
    print(f"   Verbatim blocks Δ: {total['diff']['asn1_blocks']}")
    print(f"   Rule mentions Δ: {total['diff']['rule_mentions']}")
    print(f"   cross-WG cite Δ: {total['diff']['cross_wg_cites']}")

    if args.strict and total["regression_count"] > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
