#!/usr/bin/env python3
"""
Spec 본문 sed-copy 잔존 감사 도구

문제: RAN1 spec을 베이스로 sed로 복사 후, 도메인 본문(핵심 Spec 번호, 도메인 용어,
      TDoc prefix, 미팅 폴더, 포트, Qdrant 컬렉션)이 해당 WG 것으로 교체되지 않은 채
      "spec 작성 완료" 보고가 발생한 사례 다수 (Phase-6/7/8/10/11 RAN3, Phase-1 RAN4 등)

검사 대상: docs/tsg/RAN/formal/RAN{N}/phase-*/design-spec/*.md
검출 카테고리:
  1. CORE_SPEC      — 다른 WG의 핵심 Spec 번호 (예: RAN3 spec에 38.331/38.321/38.323)
  2. DOMAIN_TERM    — 다른 WG의 도메인 용어 (예: RAN3 spec에 "RRC signaling", "MAC CE")
  3. TDOC_PREFIX    — 다른 WG의 TDoc prefix (예: RAN3 spec에 R2-/R1-)
  4. TSGR_FOLDER    — 다른 WG의 미팅 폴더 (예: RAN3 spec에 TSGR2_)
  5. NEO4J_PORT     — 다른 WG 포트
  6. QDRANT_COLL    — 다른 WG Qdrant 컬렉션 (예: RAN3 spec에 ran2_*)

비교/참고 컨텍스트는 자동 제외 (RAN1과 비교, before/BEFORE, 예시 등 키워드).
완전 자동 판정은 어려우므로 사람이 후속 검토 필요.

사용:
  python3 spec_residue_audit.py
  python3 spec_residue_audit.py --wg RAN3
  python3 spec_residue_audit.py --phase 7
  python3 spec_residue_audit.py --json
  python3 spec_residue_audit.py --strict   # 위반 시 exit 1
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from bisect import bisect_right
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/common/common"))
import axis  # noqa: E402

PROJECT_ROOT = axis.PROJECT_ROOT
DOCS_DIR = PROJECT_ROOT / "docs"

# WG → 핵심 Spec 번호 (해당 WG가 주로 다루는 TS)
WG_CORE_SPECS = {
    "RAN1": ["38.211", "38.212", "38.213", "38.214", "38.215", "38.291"],
    "RAN2": ["38.300", "38.321", "38.322", "38.323", "38.331", "37.324"],
    "RAN3": ["38.401", "38.410", "38.413", "38.420", "38.422", "38.423",
             "38.455", "38.470", "38.471", "38.472", "38.473", "38.474", "38.475"],
    "RAN4": ["38.101", "38.104", "38.108", "38.113", "38.124", "38.133",
             "38.141", "38.151", "38.181", "38.521", "38.531"],
    "RAN5": ["38.508", "38.509", "38.521", "38.522", "38.523", "38.533",
             "38.551", "38.554"],
}

# WG → 도메인 용어 (정확도 높은 패턴만 — 약어 단독은 false positive 위험)
WG_DOMAIN_TERMS = {
    "RAN1": [
        r"polar code", r"LDPC code", r"\bPUSCH\b", r"\bPUCCH\b", r"\bPDSCH\b",
        r"\bPDCCH\b", r"\bSRS\b", r"\bDMRS\b", r"\bCSI-RS\b",
    ],
    "RAN2": [
        r"RRC signaling", r"RRC\s*reconfiguration", r"MAC\s*CE", r"MAC\s*PDU",
        r"PDCP\s*SDU", r"PDCP\s*PDU", r"RLC\s*AM\b", r"RLC\s*UM\b", r"\bSDAP\b",
        r"UEAssistanceInformation",
    ],
    "RAN3": [
        r"\bNGAP\b", r"\bXnAP\b", r"\bF1AP\b", r"\bE1AP\b",
        r"gNB-CU", r"gNB-DU", r"\bNG-U\b", r"\bNG-C\b",
        r"\bSCTP\b association",
    ],
    "RAN4": [
        r"\bEIRP\b", r"\bACLR\b", r"\bEVM\b", r"\bOTA\s+(?:test|measurement)",
        r"EMC\s+(?:test|requirement)", r"\bTRP\s+(?:measurement|requirement)",
        r"RF\s+requirement", r"spurious emission",
    ],
    "RAN5": [
        r"conformance test", r"UE conformance", r"test case\s*\d",
        r"\bTTCN(?:-3)?\b", r"\bICS\b\s+proforma", r"applicability statement",
    ],
}

#: 이 감사가 도는 TSG. **사유**: design-spec 이 아직 RAN 트리에만 놓여 있다.
#: 포트·접두는 레지스트리가 안다 — 사본을 두면 새 인스턴스가 한 곳만 갱신된다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
WG_PORTS = axis.bolt_ports(COVERED_TSGS)
WG_TDOC_PREFIXES = {w: axis.tdoc_prefix(w) for w in WGS}


def _prefix_alternation(prefixes: dict[str, tuple[str, ...]]) -> tuple[re.Pattern[str], dict[str, str]]:
    """선언된 접두 집합에서 탐지기를 짓는다. (정규식 조각, 접두 → WG)

    접두를 자릿수로 파생하면(`\bTSGR(\d)_`) 세 가지가 한꺼번에 깨진다. ① 한 자리
    숫자가 아닌 접두(`TSGR_`)는 아예 안 잡히고 ② 한 WG 이 접두를 둘 이상 쓰는 자리
    (`TSGR5_` 와 `TSGR5__`)는 둘째 방언이 통째로 안 보이며 ③ 다른 TSG 로 넓히면
    그 TSG 의 접두는 못 잡는 대신 숫자가 같은 남의 `TSGR2_` 를 제 것이라 부른다. 셋 다 "0건"으로
    나타나므로 리포트에서는 준수와 구별되지 않는다.

    긴 접두부터 늘어놓는 이유: `TSGR5_` 가 `TSGR5__` 의 진부분접두라, 짧은 쪽이
    먼저 오면 `TSGR5__110` 이 `TSGR5_` + `_110` 으로 갈려 뒤의 숫자 규칙에 걸린다.
    """
    to_wg = {pre: wg for wg, pres in prefixes.items() for pre in pres}
    ordered = sorted(to_wg, key=len, reverse=True)
    return re.compile("|".join(re.escape(pre) for pre in ordered)), to_wg


WG_TSGR_PREFIXES = {w: axis.meeting_folder_prefixes(w) for w in WGS}
TSGR_ALTERNATION, TSGR_PREFIX_TO_WG = _prefix_alternation(WG_TSGR_PREFIXES)
TDOC_ALTERNATION, TDOC_PREFIX_TO_WG = _prefix_alternation(
    {w: (WG_TDOC_PREFIXES[w],) for w in WGS}
)
TSGR_FOLDER_RE = re.compile(rf"\b(?:{TSGR_ALTERNATION.pattern})\d+")
TDOC_NUMBER_RE = re.compile(rf"\b(?:{TDOC_ALTERNATION.pattern})\d{{6,7}}\b")

# 비교/참고 문맥 키워드 (이 키워드 포함 시 라인 제외)
COMPARISON_KEYWORDS = [
    "RAN1과", "RAN1을 참고", "RAN1 대비", "RAN1 기준", "RAN1과 비교",
    "RAN1과 동일", "RAN1에서는", "RAN1의 경우",
    "비교표", "비교 컬럼", "differences", "diff:", "before:", "Before:", "BEFORE:",
    "이전:", "변경 전:", "(예", "예시:", "예:", "참고:",
    "vs.", " vs ", "→",  # 변경 전→후 표기
]


def is_comparison_line(line: str) -> bool:
    """비교/참고 문맥 라인 여부"""
    return any(kw in line for kw in COMPARISON_KEYWORDS)


def fenced_code_lines(lines: list[str]) -> set[int]:
    """문서당 한 번 순회해 Markdown fenced code 영역을 찾습니다."""
    code = set()
    fence = None
    for index, line in enumerate(lines):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence is None:
            if marker:
                fence = marker.group(1)
                code.add(index)
        else:
            code.add(index)
            if (marker and marker.group(1)[0] == fence[0]
                    and len(marker.group(1)) >= len(fence) and not marker.group(2).strip()):
                fence = None
    return code


def check_file(fp: Path, expected_wg: str) -> list[dict]:
    """단일 spec 파일 검사"""
    if not fp.exists() or fp.suffix != ".md":
        return []
    text = fp.read_text(encoding="utf-8")

    lines = text.splitlines()
    starts = [0]
    starts.extend(match.end() for match in re.finditer("\n", text))
    code_lines = fenced_code_lines(lines)
    issues = []
    rel = fp.relative_to(PROJECT_ROOT)
    other_wgs = [w for w in WG_PORTS if w != expected_wg]

    # 1. CORE_SPEC — 다른 WG 핵심 Spec 번호
    expected_specs = set(WG_CORE_SPECS[expected_wg])
    for other_wg in other_wgs:
        for spec_num in WG_CORE_SPECS[other_wg]:
            # expected_wg 자체에도 등장하는 번호는 제외 (예: 38.521 RAN4/5 양쪽)
            if spec_num in expected_specs:
                continue
            pattern = re.compile(rf"\b{re.escape(spec_num)}\b")
            for m in pattern.finditer(text):
                line_idx = bisect_right(starts, m.start()) - 1
                if line_idx >= len(lines):
                    continue
                line_text = lines[line_idx]
                if is_comparison_line(line_text):
                    continue
                if line_idx in code_lines:
                    continue
                issues.append({
                    "file": str(rel), "line": line_idx + 1,
                    "category": "CORE_SPEC", "found": spec_num,
                    "found_wg": other_wg, "expected_wg": expected_wg,
                    "snippet": line_text[:140],
                })

    # 2. DOMAIN_TERM — 다른 WG 도메인 용어
    for other_wg in other_wgs:
        for pattern_str in WG_DOMAIN_TERMS[other_wg]:
            for m in re.finditer(pattern_str, text, re.IGNORECASE):
                line_idx = bisect_right(starts, m.start()) - 1
                if line_idx >= len(lines):
                    continue
                line_text = lines[line_idx]
                if is_comparison_line(line_text):
                    continue
                if line_idx in code_lines:
                    continue
                issues.append({
                    "file": str(rel), "line": line_idx + 1,
                    "category": "DOMAIN_TERM", "found": m.group(0),
                    "found_wg": other_wg, "expected_wg": expected_wg,
                    "snippet": line_text[:140],
                })

    # 3. TDOC_PREFIX — 다른 WG TDoc prefix
    expected_tdoc = WG_TDOC_PREFIXES[expected_wg]
    for m in TDOC_NUMBER_RE.finditer(text):
        prefix = TDOC_ALTERNATION.match(m.group(0)).group(0)
        if prefix == expected_tdoc:
            continue
        line_idx = bisect_right(starts, m.start()) - 1
        if line_idx >= len(lines):
            continue
        line_text = lines[line_idx]
        if is_comparison_line(line_text):
            continue
        if line_idx in code_lines:
            continue
        issues.append({
            "file": str(rel), "line": line_idx + 1,
            "category": "TDOC_PREFIX", "found": m.group(0),
            "found_wg": TDOC_PREFIX_TO_WG[prefix], "expected_wg": expected_wg,
            "snippet": line_text[:140],
        })

    # 4. TSGR_FOLDER — 다른 WG 미팅 폴더
    expected_tsgr = WG_TSGR_PREFIXES[expected_wg]
    for m in TSGR_FOLDER_RE.finditer(text):
        prefix = TSGR_ALTERNATION.match(m.group(0)).group(0)
        if prefix in expected_tsgr:      # 한 WG 이 방언을 여럿 쓴다 — 집합으로 묻는다
            continue
        line_idx = bisect_right(starts, m.start()) - 1
        if line_idx >= len(lines):
            continue
        line_text = lines[line_idx]
        if is_comparison_line(line_text):
            continue
        if line_idx in code_lines:
            continue
        issues.append({
            "file": str(rel), "line": line_idx + 1,
            "category": "TSGR_FOLDER", "found": m.group(0),
            "found_wg": TSGR_PREFIX_TO_WG[prefix], "expected_wg": expected_wg,
            "snippet": line_text[:140],
        })

    # 5. NEO4J_PORT — 다른 WG 포트 (bolt://localhost:7XXX 또는 단독 포트 번호)
    expected_port = WG_PORTS[expected_wg]
    for m in re.finditer(r"\b(76(?:87|88|89|90|91))\b", text):
        port = int(m.group(1))
        if port == expected_port:
            continue
        line_idx = bisect_right(starts, m.start()) - 1
        if line_idx >= len(lines):
            continue
        line_text = lines[line_idx]
        if is_comparison_line(line_text):
            continue
        if line_idx in code_lines:
            continue
        # WG 포트 매핑 표는 제외
        if "포트" in line_text and "RAN1" in line_text and "RAN5" in line_text:
            continue
        found_wg = next((w for w, p in WG_PORTS.items() if p == port), "?")
        issues.append({
            "file": str(rel), "line": line_idx + 1,
            "category": "NEO4J_PORT", "found": str(port),
            "found_wg": found_wg, "expected_wg": expected_wg,
            "snippet": line_text[:140],
        })

    # 6. QDRANT_COLL — 다른 WG Qdrant 컬렉션
    for m in re.finditer(r"\bran(\d)_(tdoc_chunks|ts_sections|cr_chunks|tr_sections)\b", text):
        wg_n = int(m.group(1))
        coll_wg = f"RAN{wg_n}"
        if coll_wg == expected_wg:
            continue
        line_idx = bisect_right(starts, m.start()) - 1
        if line_idx >= len(lines):
            continue
        line_text = lines[line_idx]
        if is_comparison_line(line_text):
            continue
        if line_idx in code_lines:
            continue
        issues.append({
            "file": str(rel), "line": line_idx + 1,
            "category": "QDRANT_COLL", "found": m.group(0),
            "found_wg": coll_wg, "expected_wg": expected_wg,
            "snippet": line_text[:140],
        })

    return issues


def walk_wg_specs(wg: str, phase_filter: str | None = None) -> list[dict]:
    """WG 디렉토리의 spec 파일 순회"""
    all_issues = []
    wg_dir = axis.tree_path("docs", wg=wg)
    if not wg_dir.is_dir():
        raise ValueError(f"{wg}: 문서 디렉토리가 없습니다: {wg_dir}")
    scanned = 0
    for phase_dir in sorted(wg_dir.glob("phase-*/")):
        if phase_filter and phase_dir.name != f"phase-{phase_filter}":
            continue
        specs_dir = phase_dir / "design-spec"
        if not specs_dir.is_dir():
            continue
        for fp in sorted(specs_dir.rglob("*.md")):
            scanned += 1
            all_issues.extend(check_file(fp, wg))
    if not scanned:
        raise ValueError(f"{wg}: 선택 범위에 검사할 design-spec 파일이 없습니다")
    return all_issues


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--wg", choices=list(WG_PORTS), help="특정 WG만 검사")
    parser.add_argument("--phase", help="특정 phase만 (예: 7)")
    parser.add_argument("--category", choices=["CORE_SPEC", "DOMAIN_TERM", "TDOC_PREFIX",
                                                "TSGR_FOLDER", "NEO4J_PORT", "QDRANT_COLL"],
                        help="특정 카테고리만 표시")
    parser.add_argument("--json", action="store_true", help="JSON 출력")
    parser.add_argument("--strict", action="store_true", help="위반 시 exit 1")
    parser.add_argument("--max-snippet", type=int, default=5, help="카테고리당 최대 표시 건수")
    args = parser.parse_args()

    target_wgs = [args.wg] if args.wg else list(WG_PORTS)
    all_results = {}
    total_issues = 0

    for wg in target_wgs:
        try:
            issues = walk_wg_specs(wg, args.phase)
        except (OSError, ValueError) as exc:
            print(f"검사 입력 오류: {exc}", file=sys.stderr)
            return 2
        if args.category:
            issues = [i for i in issues if i["category"] == args.category]
        all_results[wg] = issues
        total_issues += len(issues)

    if args.json:
        print(json.dumps(all_results, ensure_ascii=False, indent=2))
    else:
        for wg, issues in all_results.items():
            if not issues:
                print(f"{wg}: ✅ 잔존 0건")
                continue
            print(f"\n{wg}: ⚠️  {len(issues)}건 (수동 검토 필요)")
            by_file = defaultdict(lambda: defaultdict(list))
            for i in issues:
                by_file[i["file"]][i["category"]].append(i)
            for fname, cats in sorted(by_file.items()):
                total_in_file = sum(len(v) for v in cats.values())
                print(f"  📄 {fname} ({total_in_file}건)")
                for cat, items in sorted(cats.items()):
                    print(f"    [{cat}] {len(items)}건")
                    for item in items[: args.max_snippet]:
                        print(f"      L{item['line']:>4}  {item['found']:<20}  "
                              f"({item['found_wg']} → {item['expected_wg']})")
                        print(f"            | {item['snippet']}")
                    if len(items) > args.max_snippet:
                        print(f"      ... +{len(items) - args.max_snippet}")

        print(f"\n총 의심 건수: {total_issues}건 (수동 검토 후 판정 필요)")
        print("주의: 비교/참고 문맥은 자동 제외했으나 완전 자동 판정은 불가.")

    if args.strict and total_issues > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
