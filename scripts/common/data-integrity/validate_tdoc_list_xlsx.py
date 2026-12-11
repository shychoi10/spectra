#!/usr/bin/env python3
"""Phase-0 수집 xlsx 자동 분류 검증 — Participant List 등 잘못된 파일 검출.

사용법:
    python3 scripts/common/data-integrity/validate_tdoc_list_xlsx.py [--wg RAN3] [--strict]

--strict: 참가자 목록을 TDoc 목록으로 잘못 수집한 파일 발견 시 exit code 1 (CI 통합용)
입력 디렉토리·파일 부재와 파일 읽기 실패는 모드에 관계없이 exit 1로 보고한다.

Spec: docs/common/standards/ — data-integrity 정책 참조.
Cycle: Phase-0 수집 결과의 목록 분류를 검사한다.
LLM 호출: 0건. 로컬 목록 파일의 분류만 검사한다.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

import openpyxl

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402
from atomic_io import write_text_atomic  # noqa: E402

#: RAN의 Phase-0 목록을 검사한다. 다른 TSG로 확장하면 해당 TSG를 여기에 등록한다.
#: WG 목록과 경로는 axis 레지스트리에서 조회한다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))

PARTICIPANT_PATTERNS = {
    "Family Name", "Given Name", "Role", "Employer Organization",
    "Mobile Phone", "Email", "Family\nName", "TITLE", "Attended",
    "Organization Represented", "Employer Category Code",
}
TDOC_PATTERNS = {"TDoc", "Tdoc", "TDoc #", "TDoc#"}


def classify(xlsx: Path) -> tuple[str, dict]:
    """반환: (category, details)
    category ∈ {'TDoc_List', 'Participant_List', 'TDoc_in_other_sheet', 'Unknown', 'Error'}
    """
    wb = None
    try:
        wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
        sheets = wb.sheetnames
        details = {"sheets": sheets}

        # 1. 첫 sheet 헤더
        ws = wb[sheets[0]]
        first_row = next(ws.iter_rows(values_only=True, max_row=1), None)
        cols = set(c for c in (first_row or []) if c)
        details["first_sheet_cols"] = list(cols)[:8]

        if cols & TDOC_PATTERNS:
            return "TDoc_List", details

        # 2. 다른 sheet에 TDoc_List 있는지
        for s in sheets[1:]:
            ws2 = wb[s]
            row2 = next(ws2.iter_rows(values_only=True, max_row=1), None)
            cols2 = set(c for c in (row2 or []) if c)
            if cols2 & TDOC_PATTERNS:
                details["tdoc_sheet"] = s
                details["tdoc_sheet_cols"] = list(cols2)[:8]
                return "TDoc_in_other_sheet", details

        if cols & PARTICIPANT_PATTERNS:
            return "Participant_List", details
        return "Unknown", details
    except Exception as exc:
        return "Error", {"error": str(exc)[:120]}
    finally:
        if wb is not None:
            wb.close()


def audit_wg(wg: str) -> dict:
    xlsx_dir = axis.tree_path("ontology_input", wg=wg, doc_type="meetings") / "TDoc_List"
    if not xlsx_dir.exists():
        return {"wg": wg, "status": "missing_dir"}

    files = sorted(xlsx_dir.glob("*.xls*"))
    if not files:
        return {"wg": wg, "status": "empty_dir"}
    bad = []
    good = 0
    other_sheet = 0
    unknown = []
    error = []

    for f in files:
        cat, details = classify(f)
        if cat == "TDoc_List":
            good += 1
        elif cat == "TDoc_in_other_sheet":
            other_sheet += 1
        elif cat == "Participant_List":
            bad.append({"file": f.name, **details})
        elif cat == "Unknown":
            unknown.append({"file": f.name, **details})
        else:
            error.append({"file": f.name, **details})

    return {
        "wg": wg, "total": len(files), "good": good, "other_sheet": other_sheet,
        "bad_participant_list": bad, "unknown": unknown, "error": error,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wg", choices=WGS + ["ALL"], default="ALL")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args(argv[1:])

    targets = WGS if args.wg == "ALL" else [args.wg]
    results = []
    bad_total = 0
    error_total = 0

    for wg in targets:
        r = audit_wg(wg)
        results.append(r)
        if r.get("status") in {"missing_dir", "empty_dir"}:
            print(f"[{wg}] INPUT {r['status']}")
            error_total += 1
            continue
        bad_count = len(r.get("bad_participant_list", []))
        unk_count = len(r.get("unknown", []))
        bad_total += bad_count
        error_total += len(r.get("error", []))

        print(f"\n[{wg}] total={r['total']} good={r['good']} other_sheet={r['other_sheet']} BAD={bad_count} unknown={unk_count}")
        for b in r.get("bad_participant_list", []):
            print(f"  🔴 BAD: {b['file']}")
            print(f"        cols={b.get('first_sheet_cols')}")
        for u in r.get("unknown", []):
            print(f"  🟡 UNKNOWN: {u['file']}")
            print(f"             cols={u.get('first_sheet_cols')}")
        for error in r.get("error", []):
            print(f"  🔴 ERROR: {error['file']}: {error['error']}")

    out = PROJECT_ROOT / "logs" / "common" / "data-integrity" / "tdoc_list_xlsx_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(out, json.dumps(results, ensure_ascii=False, indent=2) + "\n")
    print(f"\nResults: {out}")
    print(f"\n=== TOTAL BAD (Participant_List as TDoc_List): {bad_total} ===")
    if error_total:
        print(f"=== 입력 부재·읽기 실패 {error_total}건: 분류를 완료하지 못했다 ===")
        return 1

    if args.strict and bad_total > 0:
        print("STRICT mode: BAD detected → exit 1")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
