#!/usr/bin/env python3
"""
Spec 본문 가이드 위반 자동 감사 도구

`spec_improve_guide.md` 핵심 룰 위반을 spec 본문(Step 1~7)에서 자동 검출.
**Appendix A 영역은 점검 외** (Appendix는 §3.3 적용 영역 외 — 자유 기재).
**코드 블록 (```) 내부도 점검 외** (예시 표기).

분포 통계 표는 Appendix A 비고·하위 섹션 또는 운영·연구 문서에 둡니다.
DISTRIBUTION_TABLE 카테고리로 본문에 남은 분포 통계 행을 검출합니다.

검출 카테고리:
  1. MODEL_NAME         — §3.3 유형 9: 모델명 본문 박힘 (text-embedding-3-small 등)
  2. EMBEDDING_PARAM    — §3.3 유형 9: 모델 사양 본문 박힘 (8,192 토큰 / 1,536 차원 / distance Cosine 등)
  3. COLLECTION_NAME    — §3.3 유형 9: Qdrant 컬렉션명 본문 박힘 (ran*_chunks, ts_sections 등)
  4. INTERNAL_PATH      — §10.13: 프로젝트 내부 경로 본문 박힘 (scripts/, logs/, docs/common/ 등)
  5. META_HISTORY       — §10.14: 본문 메타 이력 (신설/정정 날짜, 정정 이력)
  6. OPS_DETAIL         — §10.12: 운영 상세 (명령어, 게이트, 검증 명령)
  7. DECISION_BASIS     — §10.15: 결정 근거 (영향 카운트, 산출 공식, 결함 사례)
  8. DISTRIBUTION_TABLE — §3.3/§10.15: 분포 통계 표 행 (`| \\d+ | \\d+\\.\\d+ % |` 류)
  9. SNAPSHOT_MARKER    — §3.4/§3.5/§8.2.1/§10.10 (v1.4 폐기): 스냅샷 박스 marker 잔존

사용:
    python3 spec_body_audit.py
    python3 spec_body_audit.py --wg RAN1
    python3 spec_body_audit.py --phase 7
    python3 spec_body_audit.py --category MODEL_NAME,EMBEDDING_PARAM
    python3 spec_body_audit.py --strict
    python3 spec_body_audit.py --json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/common/common"))
import axis  # noqa: E402
from embedding_registry import ENCODERS  # noqa: E402
from spec_residue_audit import fenced_code_lines

PROJECT_ROOT = axis.PROJECT_ROOT
DOCS_DIR = PROJECT_ROOT / "docs"

#: 이 감사가 도는 TSG. **사유**: design-spec 이 아직 RAN 트리에만 놓여 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)

# Appendix A 헤더 인식 — 헤더 이후 모든 라인 점검 영역 외
APPENDIX_HEADER_RE = re.compile(
    r"^\s*#{1,6}\s+(Appendix\s+A|부록\s*A|A\.\s|## A\.|## 부록)",
    re.IGNORECASE,
)

# 검출 패턴 — 카테고리별 컴파일된 정규식 + 컨텍스트 키워드
# 모델명은 여기서 **열거하지 않는다**. 열거하면 인코더를 바꿀 때마다 검출기가 뒤처지고,
# 새 모델 이름이 본문에 박혀도 감사는 초록으로 남는다(실제로 그렇게 됐다). 그래서 현재
# 선언은 선언의 주인(`embedding_registry`)에서 받아 오고, 더 이상 선언되지 않는 이름은
# 아래 목록이 계속 붙든다 — 선언에서 빠졌다고 지난 본문의 박힘이 합법이 되지는 않는다.
_RETIRED_MODEL_NAMES = (
    "text-embedding-3-small",
    "text-embedding-3-large",
    "text-embedding-ada-002",
)


def _model_name_patterns() -> list[re.Pattern]:
    names = {enc.model for enc in ENCODERS.values()}
    names.update(_RETIRED_MODEL_NAMES)
    pats = [re.compile(rf"(?<![\w/-]){re.escape(n)}(?![\w-])") for n in sorted(names)]
    # 벤더 접두를 떼고 쓴 자리(`bge-m3` · `text-embedding-3-small`)도 같은 박힘이다.
    pats += [
        re.compile(rf"(?<![\w/-]){re.escape(n.split('/')[-1])}(?![\w-])")
        for n in sorted(names) if "/" in n
    ]
    # 본문에 박히면 안 되는 그 밖의 외부 모델 계열.
    pats += [
        re.compile(r"\bgemini-[\d.]+-?\w*\b"),
        re.compile(r"\bgpt-[345](?:\.[\d]+)?(?:-turbo)?\b"),
        re.compile(r"\bclaude-[\d.]+\w*\b"),
    ]
    return pats


_MODEL_NAME_PATTERNS = _model_name_patterns()

CATEGORIES = {
    "MODEL_NAME": _MODEL_NAME_PATTERNS,
    "EMBEDDING_PARAM": [
        # 모델 한계 / 차원 / 거리함수
        re.compile(r"\b8,?192\s*토큰"),
        re.compile(r"\b1,?536\s*차원"),
        re.compile(r"\bdistance:\s*Cosine\b", re.IGNORECASE),
        re.compile(r"\b\d+\.?\d*\s*차원\s+벡터"),
        re.compile(r"\b입력\s*한계\s*\d"),
    ],
    "COLLECTION_NAME": [
        # Qdrant 컬렉션명 패턴 — 코드/IDE 내부에서만 사용
        # ran#_ prefix 옵션화 (generic 형태 `tdoc_chunks`, `cr_chunks`도 검출)
        re.compile(r"\b(?:ran[1-5]_)?(?:tdoc|ts|cr|tr)_(?:chunks|sections)\b"),
        re.compile(r"\bran[1-5]_ts_asn1_chunks\b"),
        re.compile(r"\bts_asn1_chunks\b"),
        # 일반 컬렉션명 — "컬렉션명: tdoc_chunks" 명시 위반 예시
        re.compile(r"컬렉션명\s*[:=]\s*\w+"),
    ],
    "INTERNAL_PATH": [
        # 프로젝트 내부 경로 (코드/문서 디렉토리)
        re.compile(r"\bscripts/[\w/.-]+"),
        re.compile(r"\blogs/[\w/.-]+"),
        re.compile(r"\bdocs/common/[\w/.-]+"),
        re.compile(r"\bdocs/tsg/build/[\w/.-]+"),
        re.compile(r"\bdocs/capability/answer/[\w/.-]+"),
        re.compile(r"\bontology/[\w/.-]+"),
        re.compile(r"\bvectordb/[\w/.-]+"),
    ],
    "META_HISTORY": [
        # 신설/정정 날짜 표기
        re.compile(r"\(20\d{2}-\d{2}-\d{2}\s*(신설|정정|폐기|갱신|추가)\)"),
        # 정정 이력 표기
        re.compile(r"초기\s+\S+\s*[→로]+\s*\S+\s*(정정|변경)"),
        # 버전 이력
        re.compile(r"\b[Vv][12]\s*(정책|버전)\s*[→로]+\s*[Vv][23]"),
    ],
    "OPS_DETAIL": [
        # 운영 명령어
        re.compile(r"`python3\s+scripts/"),
        re.compile(r"`validate_\w+\.py"),
        # 운영 게이트
        re.compile(r"\b완료\s*게이트"),
        re.compile(r"\bviolations\s*[:=<>]\s*0"),
        # 검증 명령
        re.compile(r"`bash\s"),
    ],
    "DECISION_BASIS": [
        # 영향 분석 카운트 — "X건 한계 초과" 류
        re.compile(r"\b\d+\s*건\s*한계\s*초과"),
        re.compile(r"\b\d+\s*개\s*chunk\s*한계"),
        re.compile(r"5\s*WG\s*(합|통합)\s*\d+\s*건"),
        re.compile(r"영향\s*\d+\s*건"),
        # 추정 카운트 — "~N개", "(~N개)", "약 N개"
        re.compile(r"~\s*\d+\s*개"),
        re.compile(r"\(\s*~\s*\d+\s*개\s*\)"),
        re.compile(r"\(\s*약\s*\d+\s*개\s*\)"),
        # 보강 — "X/Y (NN%)" 형태 분포 카운트 (RAN1 phase-8 §2.6 패턴)
        re.compile(r"\b\d{1,3},?\d{0,3}/\d{1,3},?\d{0,3}건\s*\(\s*\d+\s*%\s*\)"),
        # 보강 — "확정값은 N/M" / "확정값은 N건"
        re.compile(r"확정값은\s*\d{1,3},?\d{0,3}/\d"),
        re.compile(r"확정값은\s*\d{2,}\b"),
        # 보강 — "X+α" 류 추정 카운트
        re.compile(r"\b\d+\+α\b"),
        # 보강 — "(~N,NNN tok)" 추정 카운트 (range "100~2,000"은 제외 — 앞에 숫자 없는 ~만)
        re.compile(r"(?<![0-9])~\s*\d{1,3},\d{3}\s*(tok|토큰)"),
        # 보강 — "~NK" / "~NM" 추정
        re.compile(r"\(\s*~\s*\d+\.?\d*\s*[KkMm]\s*\)"),
        # 산출 공식
        re.compile(r"\d{2,3},?\d{3}\s*[×x]\s*\d+%?\s*[=≈]"),
        re.compile(r"chars/token\s*[≈=]\s*\d"),
        re.compile(r"8,?192의\s*~?\d+%"),
        re.compile(r"tiktoken\s*직접\s*측정"),
        # 외부 모델 사양 하드코딩
        re.compile(r"\b8\s*K\s*이상"),
        re.compile(r"\b8,?192\s*토큰"),
        re.compile(r"\b4,?096\s*토큰"),
        re.compile(r"입력\s*한계\s*\d"),
        # 결함 검출 사례 (대표 예시)
        re.compile(r"BandNR\s*parameters?\s*chunk"),
        re.compile(r"\b\d{2,3},\d{3}\s*토큰\s*단일\s*chunk"),
        re.compile(r"단일\s*chunk로\s*적재"),
    ],
    "SNAPSHOT_MARKER": [
        # 신설 — §3.4/§3.5/§8.2.1/§10.10 폐기됐으나 본문에 잔존하는 마커.
        # "이하 수치는 설계 시점 데이터 기준" 박스 marker
        # 보강 — 중간에 "Phase-7", "빈도", "각 전략의 건수" 같은 한정어 추가 변형 모두 검출
        re.compile(r"이하\s*\S{0,20}\s*수치는\s*설계\s*시점"),
        re.compile(r"이하\s*\S{0,20}\s*\S{0,20}\s*기준은\s*설계\s*시점"),
        # "이하 각 전략의 건수는 설계 시점" 같은 변형
        re.compile(r"이하\s+[\w가-힣]+\s+[\w가-힣]+(?:\s+[\w가-힣]+)*\s+(?:은|는|이|가)?\s*설계\s*시점"),
        # §8.2.1 스냅샷 참조 (구 가이드 §8.2.1 폐기)
        re.compile(r"§\s*8\.2\.1\s*스냅샷"),
        # 가이드 분류 폐기 의미의 "스냅샷" 라벨 (cell tag)
        re.compile(r"\(\s*스냅샷\s*[—\-]\s*§"),
        re.compile(r"§\d+\s*비중\s*스냅샷"),
        re.compile(r"설계\s*시점\s*스냅샷"),
    ],
    "DISTRIBUTION_TABLE": [
        # 신설 — 구 §3.4 "VectorDB Spec 스냅샷 예외" 폐기로
        # 본문 분포 통계 표 모두 검출 대상.
        # (Appendix A 영역 + 코드 블록은 상위 로직에서 이미 제외)

        # 분포 표 행: 카운트 셀 + 백분율 셀 (`| 1,234 | 56.7% |`, `| 47 | 12% |`)
        re.compile(r"\|\s*\d+(?:,\d{3})*\s*\|\s*\d+(?:\.\d+)?\s*%"),
        # 비율 + 분포 명사 ("12.3% 콘텐츠/chunks/섹션/TDoc/CR/TR/TS")
        re.compile(r"\b\d+\.\d+\s*%\s*(?:콘텐츠|chunks?|섹션|문서|TDoc|CR|TR|TS)"),
        # 분포 표 행: 단위 명시된 토큰/문자 구간 컬럼만 (`| 256~512 토큰 |`, `| 5K~10K |`)
        re.compile(r"\|\s*\d+\s*~\s*\d+\s*(?:토큰|chars?|자|chunks?|개|[Kk])\s*\|"),
        re.compile(r"\|\s*~\s*\d+\s*(?:토큰|chars?|자|chunks?|개|[Kk])\s*\|"),
        # 분포 표 비율 단독 (~XX %, ~XX.X %)
        re.compile(r"~\s*\d+(?:\.\d+)?\s*%"),
        # 분포 + 카운트 인라인 ("38.211 (1개), 38.212 (6개)" 류)
        re.compile(r"3[78]\.\d{3}(?:-\d)?\s*\(\s*\d+\s*개\s*\)"),
        # 분포 표 헤더 ("| 토큰 구간 | chunks 수 | 비율 |" 류)
        re.compile(r"\|\s*(?:토큰|문자|길이|크기)\s*구간\s*\|"),
        re.compile(r"\|\s*chunks?\s*수\s*\|\s*비율\s*\|", re.IGNORECASE),
        # 분포 표 행: 카운트 셀이 K 단위 + 비율 (`| 1.2K | 5% |`)
        re.compile(r"\|\s*\d+(?:\.\d+)?\s*[Kk]\s*\|\s*\d+(?:\.\d+)?\s*%"),
        # 보강 — sectionId inventory 표 행 (38.NNN-N.N.N 형태 + ~N,NNN 토큰)
        re.compile(r"\|\s*3[678]\.\d{3}-[\d.]+\s*\|.*?\|\s*~\s*\d{1,3},\d{3}\s*\|"),
        # 보강 — TS spec별 카운트 표 (38.NNN | NNN | N,NNN,NNN)
        re.compile(r"\|\s*3[678]\.\d{3}\s*\|\s*\d{1,3}\s*\|\s*\d{1,3},\d{3}"),
        # 보강 — "Phase-N(...) M개 대비" 계열
        re.compile(r"Phase-\d.*?\s\d{1,3}개\s*대비"),
    ],
}

# 점검 제외 컨텍스트 키워드 (라인 자체가 메타/예시 설명일 때)
# 보강: 단독 §X.X 키워드 제거 — RAN spec 본문에서 자기 §3.3 등을 참조하는 경우 (예: "§3.3에
# crRevision 속성으로 포함")까지 제외해 false negative 발생. "가이드 §X.X" / "유형 N" 같이
# 분명히 가이드 인용을 가리키는 풀 컨텍스트만 남김.
EXEMPT_CONTEXT = (
    "예시", "예:", "예제", "before:", "after:",
    "❌ 본문 금지", "❌ 본문 X", "본문 금지", "본문 X",
    "✅ 본문 OK", "본문 유지 가능",
    "유형 9", "유형 11",
    "가이드 §3.3", "가이드 §10.12", "가이드 §10.13", "가이드 §10.14", "가이드 §10.15",
)


def is_exempt_line(line: str) -> bool:
    """예시/금지 컨텍스트 자동 제외."""
    return any(kw in line for kw in EXEMPT_CONTEXT)


def scan_spec(spec_path: Path) -> list[dict]:
    """단일 spec 파일에서 가이드 위반 검출. Appendix A 영역 + 코드 블록 제외."""
    content = spec_path.read_text(encoding="utf-8")

    violations: list[dict] = []
    in_appendix = False
    lines = content.splitlines()
    code_lines = fenced_code_lines(lines)

    for line_no, line in enumerate(lines, 1):
        if line_no - 1 in code_lines:
            continue
        # Appendix A 영역 진입 감지
        if not in_appendix and APPENDIX_HEADER_RE.match(line):
            in_appendix = True
            continue
        if in_appendix:
            continue  # Appendix 영역은 자유 기재

        # 예시/금지 설명 컨텍스트 제외
        if is_exempt_line(line):
            continue

        # 카테고리별 검출
        for cat, patterns in CATEGORIES.items():
            for pat in patterns:
                m = pat.search(line)
                if m:
                    violations.append({
                        "line": line_no,
                        "category": cat,
                        "match": m.group(0),
                        "snippet": line.strip()[:160],
                    })
                    break  # 같은 라인에서 같은 카테고리 중복 방지

    return violations


def scan_wg(wg: str, phase: int | None = None) -> dict[str, list[dict]]:
    """WG 단위로 phase-1~11 spec 전수 스캔."""
    results: dict[str, list[dict]] = {}
    scanned = 0
    for spec in sorted(axis.tree_path("docs", wg=wg).glob("phase-*/design-spec/**/*.md")):
        if phase is not None:
            phase_match = re.search(r"phase-(\d+)", str(spec))
            if not phase_match or int(phase_match.group(1)) != phase:
                continue
        scanned += 1
        violations = scan_spec(spec)
        if violations:
            try:
                rel = spec.relative_to(PROJECT_ROOT)
            except ValueError:
                rel = spec
            results[str(rel)] = violations
    if not scanned:
        raise ValueError(f"{wg}: 선택 범위에 검사할 design-spec 파일이 없습니다")
    return results


def filter_categories(
    results: dict[str, list[dict]], allowed: set[str]
) -> dict[str, list[dict]]:
    out = {}
    for path, viols in results.items():
        filtered = [v for v in viols if v["category"] in allowed]
        if filtered:
            out[path] = filtered
    return out


def format_text(results: dict[str, list[dict]]) -> str:
    if not results:
        return "✅ 위반 0건"
    total = sum(len(v) for v in results.values())
    by_cat: dict[str, int] = defaultdict(int)
    for viols in results.values():
        for v in viols:
            by_cat[v["category"]] += 1

    lines = [f"🔴 본문 가이드 위반: {total}건"]
    lines.append("")
    lines.append("카테고리별 합계:")
    for cat in sorted(by_cat.keys()):
        lines.append(f"  - {cat}: {by_cat[cat]}건")
    lines.append("")

    for path, viols in sorted(results.items()):
        lines.append(f"📄 {path} ({len(viols)}건)")
        for v in viols:
            lines.append(
                f"  L{v['line']:>4}  [{v['category']:<16}]  '{v['match']}'"
            )
            lines.append(f"          {v['snippet']}")
        lines.append("")

    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Spec 본문 가이드 위반 자동 감사")
    ap.add_argument("--wg", choices=list(WGS))
    ap.add_argument("--phase", type=int)
    ap.add_argument("--category", help="comma-separated category filter")
    ap.add_argument("--json", dest="json_out", action="store_true")
    ap.add_argument("--strict", action="store_true", help="위반 발견 시 exit 1")
    args = ap.parse_args()
    if args.category:
        unknown = set(c.strip() for c in args.category.split(',')) - CATEGORIES.keys()
        if unknown:
            ap.error(f"알 수 없는 category: {sorted(unknown)}")

    wgs = [args.wg] if args.wg else list(WGS)
    all_results: dict[str, dict[str, list[dict]]] = {}
    grand_total = 0

    for wg in wgs:
        try:
            wg_results = scan_wg(wg, phase=args.phase)
        except (OSError, ValueError) as exc:
            print(f"검사 입력 오류: {exc}", file=sys.stderr)
            return 2
        if args.category:
            cats = set(c.strip() for c in args.category.split(","))
            wg_results = filter_categories(wg_results, cats)
        all_results[wg] = wg_results
        grand_total += sum(len(v) for v in wg_results.values())

    if args.json_out:
        print(json.dumps(all_results, ensure_ascii=False, indent=2))
    else:
        print("=" * 78)
        print("Spec 본문 가이드 위반 감사 (spec_improve_guide.md)")
        print("=" * 78)
        print()
        for wg in wgs:
            if not all_results[wg]:
                print(f"### {wg}: ✅ 위반 0건")
                print()
                continue
            print(f"### {wg}")
            print(format_text(all_results[wg]))
        print("=" * 78)
        print(f"총 위반: {grand_total}건")
        print("=" * 78)

    if args.strict and grand_total > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
