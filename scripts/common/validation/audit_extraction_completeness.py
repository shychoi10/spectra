#!/usr/bin/env python3
"""선택한 TS docx의 패턴 출현 수와 Qdrant 청크 수를 보고한다.

이전 발견 기록 (이번 실행의 측정값이 아님):
- 38.331 'field descriptions' 표 721건이 docx에 있으나 우리 ASN.1 컬렉션 0% 적재
- IE description 누락 → 'ltm-CandidateToAddModList의 의미' 같은 쿼리 답변 불가

--wg 또는 --all로 범위를 지정한다. spec 폴더마다 사전순 마지막 docx 한 개를 읽고,
Qdrant에서는 해당 WG의 선언된 TS 컬렉션 전체를 조회한다. --all-collections는
tdoc·cr·tr 컬렉션도 추가한다. 원본 출현 횟수와 패턴을 포함한 청크 수는 단위와
대상이 달라, 두 수의 비율은 추출 커버리지나 누락의 증명이 아니다.

검출 패턴 카테고리:
A. ASN.1 IE field description 표 ('XXX field descriptions')
B. ASN.1 SEQUENCE / CHOICE / ENUMERATED 정의
C. capability 행 단위 description ('Indicates whether the UE supports')
D. 시험 케이스 본문 (RAN5 시험 spec 'Test purpose', 'Procedure', 'Test requirements')
E. 'XXX information element' 헤더
F. RP-숫자 식별자 언급

각 패턴에 대해:
  - docx 원본 카운트
  - Qdrant payload 에서 그 패턴이 나온 청크 수 (컬렉션 전체를 스크롤)
  - 종합 표의 비율 = (ts_main + ts_asn1 청크 수) / docx 카운트

보고만 한다. PASS/FAIL 판정과 실패 종료 코드는 없다. Qdrant 조회가 실패한 컬렉션은
0 이 아니라 「오류」로 찍는다.

사용법:
    python3 audit_extraction_completeness.py --wg RAN2
    python3 audit_extraction_completeness.py --all
    python3 audit_extraction_completeness.py --pattern A --wg RAN2
"""

import argparse
import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/common/common"))
import axis  # noqa: E402
import docx_reader
sys.path.insert(0, str(axis.PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic
from lxml import etree  # noqa: E402

sys.path.insert(0, str(axis.PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402

_W_P = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"

PROJECT_ROOT = axis.PROJECT_ROOT

#: --all로 부를 때의 범위. 넓히는 것은 검증 절차의 변경이므로 여기서 하지 않는다.
DEFAULT_SCOPE = axis.wgs_of("RAN")

# 패턴 정의 (정규식)
PATTERNS = {
    "A_field_desc": (
        r"[A-Z][A-Za-z0-9\-]+\s+field\s+descriptions?",
        "ASN.1 IE field descriptions 표 (각 field의 의미)",
    ),
    "B_asn1_def": (
        r"[A-Z][A-Za-z0-9\-]+\s*::=\s*(SEQUENCE|CHOICE|ENUMERATED)",
        "ASN.1 SEQUENCE/CHOICE/ENUMERATED 정의",
    ),
    "C_capability_indicates": (
        r"Indicates\s+whether\s+the\s+UE\s+supports",
        "Capability '...UE supports...' 패턴",
    ),
    "D_test_purpose": (
        r"Test\s+purpose|Procedure\s+\(test\s+execution\)|Test\s+requirements?",
        "시험 케이스 본문 (RAN5)",
    ),
    "E_information_element": (
        r"[A-Z][A-Za-z0-9\-]+\s+information\s+element",
        "IE 정의 헤더 ('XXX information element')",
    ),
    "F_rp_wid_ref": (
        r"\bRP-\d{6}\b",
        "RP-WID reference 등장",
    ),
}


def extract_docx_text(docx_path: Path) -> str:
    """docx 의 문단 글을 문서 순서대로 한 줄씩(표 칸 · 글상자 문단 포함).

    추출기(`apply_p1_to_wg.py` · `p1_1b_extract_ie_descriptions.py`)와 같은 공용
    `docx_text.final_text` 로 읽는다. 태그를 공백으로 바꾸면 지운 글(`w:delText`)까지 세고
    run 이 갈라진 이름을 둘로 끊어, 추출기가 같은 방식으로 잃은 것을 이 감사가 보지 못한다.
    """
    with zipfile.ZipFile(docx_path) as z:
        root = etree.fromstring(docx_reader.read_zip_part(z, "word/document.xml"), etree.XMLParser(huge_tree=True))
    text = "\n".join(docx_text.final_text(p) for p in root.iter(_W_P))
    return re.sub(r"[ \t]+", " ", text)


def count_pattern_docx(docx_path: Path, patterns: dict) -> dict:
    """docx에서 각 패턴 출현 횟수."""
    text = extract_docx_text(docx_path)
    counts = {}
    for key, (pat, _) in patterns.items():
        counts[key] = len(re.findall(pat, text))
    return counts


def count_pattern_chunks(qdrant_collection: str, patterns: dict, spec_filter: str | None = None) -> dict:
    """Qdrant 컬렉션의 모든 chunk text에서 패턴 출현 (chunk 내 1회 이상이면 1로 카운트)."""
    # 한 번의 scroll 은 limit 까지만 돌려준다. next_page_offset 을 따라가야 컬렉션 전체를 센다
    # (tdoc 컬렉션은 수십만 포인트라 한 번에 끊으면 앞부분만 센 값이 전체 값처럼 찍힌다).
    body = {"limit": 10000, "with_payload": True, "with_vector": False}
    if spec_filter:
        body["filter"] = {"must": [{"key": "specNumber", "match": {"value": spec_filter}}]}
    chunks_with_pattern = {key: 0 for key in patterns}
    total = 0
    seen_offsets = set()
    while True:
        r = requests.post(
            f"http://localhost:6333/collections/{qdrant_collection}/points/scroll", json=body, timeout=120
        )
        r.raise_for_status()
        data = r.json()
        if (not isinstance(data, dict) or data.get("error")
                or data.get("status") not in (None, "ok")):
            raise ValueError(f"{qdrant_collection} scroll 응답 status/error 형식 오류")
        result = data.get("result")
        if not isinstance(result, dict) or not isinstance(result.get("points"), list):
            raise ValueError(f"{qdrant_collection} scroll result/points 형식 오류")
        for p in result["points"]:
            if not isinstance(p, dict) or not isinstance(p.get("payload"), dict):
                raise ValueError(f"{qdrant_collection} scroll point/payload 형식 오류")
            total += 1
            text = p["payload"].get("text") or p["payload"].get("content", "") or ""
            for key, (pat, _) in patterns.items():
                if re.search(pat, text):
                    chunks_with_pattern[key] += 1
        offset = result.get("next_page_offset")
        if offset is None:
            break
        offset_key = json.dumps(offset, sort_keys=True)
        if offset_key in seen_offsets:
            raise RuntimeError(f"{qdrant_collection} scroll offset 반복")
        seen_offsets.add(offset_key)
        body["offset"] = offset
    return chunks_with_pattern, total


def audit_wg(wg: str, patterns_filter: list[str] | None = None, all_collections: bool = False) -> dict:
    """단일 WG audit — 모든 spec docx와 적재본 비교.

    all_collections=True 면 선언된 TS 컬렉션에 tdoc·cr·tr 컬렉션도 추가한다.
    """
    base = axis.tree_path("corpus", wg=wg, doc_type="TS", slot="derived")
    if not base.exists():
        return {"wg": wg, "error": f"{base} 없음"}

    active_patterns = (
        {k: v for k, v in PATTERNS.items() if k in patterns_filter}
        if patterns_filter
        else PATTERNS
    )

    print(f"\n{'='*80}\n  {wg} audit\n{'='*80}")

    # 1. docx 측정
    docx_total = defaultdict(int)
    docx_per_spec = {}
    docx_errors = []
    for spec_dir in sorted(base.iterdir()):
        if not spec_dir.is_dir():
            continue
        docxs = sorted(spec_dir.rglob("*.docx"))
        if not docxs:
            continue
        try:
            counts = count_pattern_docx(docxs[-1], active_patterns)
            if any(counts.values()):
                docx_per_spec[spec_dir.name] = counts
            for k, v in counts.items():
                docx_total[k] += v
        except Exception as e:
            docx_errors.append({"spec": spec_dir.name, "file": str(docxs[-1].relative_to(PROJECT_ROOT)),
                                "error": f"{type(e).__name__}: {e}"})
            print(f"  [docx 오류] {spec_dir.name}: {e}")

    # 2. 컬렉션 측정 — 이름은 선언에서 고른다. 그 WG 에 지어지지 않은 가족(ASN.1 은
    # RAN2/3 만)은 열에서 빠진다: 이름을 지어 물으면 404 가 아래 except 에 삼켜져
    # 「0건」으로 찍히고, 그 0 은 「적재 안 됨」과 구별되지 않는다.
    built = axis.qdrant_collections(wg)
    families = {
        "ts_main": "ts_sections",       # phase-7
        "ts_asn1": "ts_asn1_chunks",    # phase-7
    }
    if all_collections:
        families.update({
            "tdoc": "tdoc_chunks",       # phase-6
            "cr": "cr_chunks",            # phase-8
            "tr": "tr_sections",          # phase-9
        })
    coll_names = {label: built[fam] for label, fam in families.items() if fam in built}

    coll_results = {}
    coll_totals = {}
    for label, coll in coll_names.items():
        try:
            res, total = count_pattern_chunks(coll, active_patterns)
            coll_results[label] = res
            coll_totals[label] = total
        except Exception as e:
            # 조회 실패를 0 으로 두면 「적재 안 됨」과 구별되지 않는다. None 으로 남겨 「오류」로 찍는다.
            print(f"  [오류] {coll}: {type(e).__name__}: {e}")
            coll_results[label] = None
            coll_totals[label] = None

    # 3. 결과 출력
    print(f"  {'패턴':<25s} {'docx':>8s}", end="")
    for label in coll_names:
        print(f"{label:>10s}", end="")
    print("  설명")
    for key, (_, desc) in active_patterns.items():
        d = docx_total[key]
        print(f"  {key:<25s} {d:>8d}", end="")
        for label in coll_names:
            if coll_results.get(label) is None:
                print(f"{'오류':>10s}", end="")
                continue
            print(f"{coll_results[label].get(key, 0):>10d}", end="")
        print(f"  {desc[:40]}")
    print(f"  {'(컬렉션 chunks 수)':<25s} {'—':>8s}", end="")
    for label in coll_names:
        n = coll_totals.get(label)
        print(f"{'오류':>10s}" if n is None else f"{n:>10d}", end="")
    print()

    main_with = coll_results.get("ts_main") or {}
    asn1_with = coll_results.get("ts_asn1") or {}
    main_total = coll_totals.get("ts_main", 0)
    asn1_total = coll_totals.get("ts_asn1", 0)
    failed = [label for label in coll_names if coll_results.get(label) is None]

    # 4. 누락 spec별 상위
    print("\n  spec별 docx 등장 (top 5):")
    for key, _ in active_patterns.items():
        spec_top = sorted(((s, c.get(key, 0)) for s, c in docx_per_spec.items()), key=lambda x: -x[1])[:5]
        spec_top = [(s, c) for s, c in spec_top if c > 0]
        if spec_top:
            top_str = ", ".join(f"{s}:{c}" for s, c in spec_top)
            print(f"    {key}: {top_str}")

    return {
        "wg": wg,
        "docx_total": dict(docx_total),
        "main_with": main_with,
        "asn1_with": asn1_with,
        "main_total": main_total,
        "asn1_total": asn1_total,
        "coll_results": coll_results,
        "coll_totals": coll_totals,
        "failed_collections": failed,
        "docx_per_spec": docx_per_spec,
        "docx_errors": docx_errors,
    }


def main():
    parser = argparse.ArgumentParser()
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--wg", choices=axis.ALL_PARTITIONS, help="단일 WG 검수")
    scope.add_argument("--all", action="store_true", help="5 WG 모두")
    parser.add_argument("--pattern", choices=list("ABCDEF"), help="특정 패턴만 (A/B/C/D/E/F)")
    parser.add_argument("--all-collections", action="store_true", help="phase-6/7/8/9 4 컬렉션 모두 측정")
    parser.add_argument("--out", default=None, help="결과 JSON 저장")
    args = parser.parse_args()

    patterns_filter = None
    if args.pattern:
        patterns_filter = [k for k in PATTERNS if k.startswith(args.pattern + "_") or k == args.pattern]

    targets = list(DEFAULT_SCOPE) if args.all else [args.wg]
    results = {}
    for wg in targets:
        results[wg] = audit_wg(wg, patterns_filter, all_collections=args.all_collections)

    # 종합
    print(f"\n{'='*80}\n  종합 (docx 합계 vs main+asn1 chunks 등장 수)\n{'='*80}")
    print(f"  {'WG':6s} ", end="")
    for key in (patterns_filter or PATTERNS):
        print(f"{key:>22s}", end="")
    print()
    for wg in targets:
        r = results[wg]
        if "error" in r:
            print(f"  {wg:6s}  {r['error']}")
            continue
        print(f"  {wg:6s} ", end="")
        main_failed = {"ts_main", "ts_asn1"} & set(r.get("failed_collections", []))
        for key in (patterns_filter or PATTERNS):
            d = r["docx_total"].get(key, 0)
            if main_failed:
                print(f"  d={d:>5} c=  오류 ({'오류':>4})  ", end="")
                continue
            m = r["main_with"].get(key, 0) if r["main_with"] else 0
            a = r["asn1_with"].get(key, 0) if r["asn1_with"] else 0
            covered = m + a
            ratio = (covered / d * 100) if d > 0 else (None)
            ratio_str = f"{ratio:.0f}%" if ratio is not None else "—"
            print(f"  d={d:>5} c={covered:>5} ({ratio_str:>4})  ", end="")
        print()

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(out, json.dumps(results, ensure_ascii=False, indent=2))
        print(f"\n저장: {args.out}")


if __name__ == "__main__":
    main()
