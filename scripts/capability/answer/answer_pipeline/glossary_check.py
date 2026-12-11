#!/usr/bin/env python3
"""
glossary_check.py — Retrieval label comparison heuristic (D9 check).

D9 (glossary check 부재) 해결:
  - 답변 Markdown의 강조 라벨 (** **), 표 셀, 섹션 제목을 정규식으로 추출.
  - 내장 허용 목록·로그 문자열·단어 겹침 규칙을 통과하지 못한 라벨을 보고.
  - 불일치 플래그는 라벨이 비표준이거나 실제로 새로 만들어졌다는 확정 판정이 아니다.

설계:
  - 로그의 모든 문자열 값(본문·메타데이터 포함)과 내장 COMMON_TERMS를 사용.
  - 라벨 전체 substring, 허용 토큰, 기본 2개 이상의 서로 다른 4자 이상 토큰 substring 겹침을 검사.
  - 의미 paraphrase나 TR 21.905 원문을 검증하지 않는다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path


# 일반 영어·도메인 약어·자체 평가 라벨의 내장 허용 목록
COMMON_TERMS = {
    # 일반 영어
    "evidence", "summary", "motivation", "discussion", "overview", "scope",
    "introduction", "conclusion", "abstract", "references", "appendix",
    "limitations", "coverage", "context", "notes", "results", "findings",
    "well-covered", "weakly covered", "not present", "weak", "strong",
    # 도메인 약어 (내장 목록이며 표준 원문 대조 결과는 아님)
    "PHY", "MAC", "RLC", "PDCP", "RRC", "NAS", "UE", "gNB", "eNB", "NR", "LTE",
    "DL", "UL", "SL", "TDD", "FDD", "FR1", "FR2", "NSA", "SA", "EN-DC", "NR-DC",
    "CSI", "PMI", "RI", "CQI", "PUCCH", "PUSCH", "PDSCH", "PDCCH", "SRS",
    "BFD", "BFR", "RACH", "HARQ", "MIMO", "BWP", "CORESET", "SSB", "RS",
    "TCI", "QCL", "BLER", "RSRP", "RSRQ", "SINR", "LTM", "ASN.1",
    # 자체 라벨링 (rubric 등)
    "A1", "A2", "A3", "A4", "A5", "A6",
}
_COMMON_TERMS_FOLDED = frozenset(term.casefold() for term in COMMON_TERMS)


def is_common_term(term: str) -> bool:
    """공유 허용 목록을 대소문자와 양끝 공백에 관계없이 조회한다."""
    return term.strip().casefold() in _COMMON_TERMS_FOLDED


def extract_labels(answer: str) -> dict[str, list[str]]:
    """답변에서 라벨 추출."""
    out: dict[str, list[str]] = {}

    # 1. 표 헤더 (| **label** |)
    out["table_headers"] = sorted(set(re.findall(r'\|\s*\*\*([^*|]+?)\*\*\s*\|', answer)))

    # 2. 본문 강조 (**text**). IE 이름도 아래의 로그/허용 목록 규칙으로 대조한다.
    bold_all = sorted(set(re.findall(r'\*\*([^*]{3,60})\*\*', answer)))
    out["bold_emphasis"] = bold_all

    # 3. 섹션 제목 (### N.N Title)
    headers = re.findall(r'^#{2,4}\s+(?:[\d.]+\s+)?(.+?)$', answer, re.M)
    out["section_titles"] = [h.strip() for h in headers]

    # 4. Markdown 표의 셀 내용
    md_table_rows = re.findall(r'^\|(.+)\|\s*$', answer, re.M)
    cells = []
    for row in md_table_rows:
        for cell in row.split("|"):
            c = cell.strip().strip("*")
            if 5 <= len(c) <= 60 and not c.startswith("---"):
                cells.append(c)
    out["table_cells"] = sorted(set(cells))

    return out


def get_log_text(retrieval_log: dict) -> str:
    """본문·메타데이터를 구분하지 않고 모든 문자열 값을 합쳐 lowercase로 반환."""
    parts: list[str] = []

    def walk(o):
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for x in o:
                walk(x)
        elif isinstance(o, str):
            parts.append(o)

    walk(retrieval_log)
    return " ".join(parts).lower()


def is_label_grounded(label: str, log_text_lower: str, min_word_match: int = 2) -> bool:
    """라벨이 로그 문자열/내장 목록의 겹침 규칙을 통과하는지 확인.

    1. 라벨 전체가 log에 substring으로 등장 → OK
    2. 라벨 또는 그 단어가 COMMON_TERMS 검사에 통과 → OK
    3. 서로 다른 4자 이상 토큰 중 min_word_match개(기본 2개)가 substring으로 등장 → OK
    의미 동등성이나 표준 적합성은 판정하지 않는다.
    """
    label_lower = label.lower().strip()
    if not label_lower:
        return True

    # 1. 전체 substring 검사
    if label_lower in log_text_lower:
        return True

    # 2. COMMON_TERMS 자동 통과
    if is_common_term(label):
        return True
    # 단어 단위로 common 토큰 포함
    words = re.findall(r"[A-Za-z][A-Za-z0-9_\-]*", label)
    if any(is_common_term(w) for w in words):
        return True

    # 3. 4자 이상 토큰 중 min_word_match개 이상이 substring으로 등장
    meaningful = {w.lower() for w in words
                  if len(w) >= 4 and not is_common_term(w)}
    if len(meaningful) < min_word_match:
        # 단어가 너무 적음 — substring으로만 판정 (이미 false)
        return False
    found = sum(1 for w in meaningful if w.lower() in log_text_lower)
    return found >= min_word_match


def detect_invented_labels(
    answer: str,
    retrieval_log: dict,
    min_word_match: int = 2,
) -> dict:
    """추출 라벨 중 내장 허용/로그 겹침 규칙을 통과하지 못한 항목을 보고.

    Returns:
        {
            "table_headers_issues": [...],
            "bold_issues": [...],
            "section_title_issues": [...],
            "total_issues": int,
        }
    """
    labels = extract_labels(answer)
    log_text = get_log_text(retrieval_log)

    issues = {
        "table_headers_issues": [],
        "table_cells_issues": [],
        "bold_issues": [],
        "section_title_issues": [],
    }

    for label in labels["table_headers"]:
        if not is_label_grounded(label, log_text, min_word_match):
            issues["table_headers_issues"].append(label)

    for cell in labels["table_cells"]:
        if not is_label_grounded(cell, log_text, min_word_match):
            issues["table_cells_issues"].append(cell)

    for label in labels["bold_emphasis"]:
        if not is_label_grounded(label, log_text, min_word_match):
            issues["bold_issues"].append(label)

    for title in labels["section_titles"]:
        if not is_label_grounded(title, log_text, min_word_match):
            issues["section_title_issues"].append(title)

    issues["total_issues"] = sum(
        len(v) for k, v in issues.items() if isinstance(v, list)
    )
    issues["labels_extracted"] = {k: len(v) for k, v in labels.items()}

    return issues


# =============================================================================
# Self-test entrypoint
# =============================================================================

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 3:
        print("Usage: glossary_check.py <answer_md> <retrieval_log>")
        sys.exit(1)

    ans = Path(sys.argv[1]).read_text(encoding="utf-8")
    log = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))

    print(f"Checking: {Path(sys.argv[1]).name}")
    print("=" * 70)
    issues = detect_invented_labels(ans, log)

    print(f"Labels extracted: {issues['labels_extracted']}")
    print(f"Total issues: {issues['total_issues']}")
    print()

    for k in ("table_headers_issues", "bold_issues", "section_title_issues", "table_cells_issues"):
        v = issues[k]
        if not v:
            continue
        print(f"--- {k} ({len(v)}) ---")
        for label in v[:20]:
            print(f"  - {label!r}")
        print()
