#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feature-planning 문서 트리 배치 게이트.

`README.md`의 배치 계약 표와 문서 디렉토리의 실제 최상위 항목을 대조합니다.
표에 없는 항목, 선언했으나 없는 항목, 파일·디렉토리 종류가 다른 항목을 보고합니다.
새 최상위 항목을 추가할 때는 배치 계약 표도 함께 갱신합니다.

실제 항목은 파일 시스템에서 읽고, 기대 항목은 문서의 표에서 별도로 읽습니다(FP-R25).
문서 내부의 상대 Markdown 링크는 코드 블록과 외부 URL을 제외해 경로 존재 여부를
확인합니다. URL 연결 상태와 섹션 앵커의 존재 여부는 이 검사의 대상이 아닙니다.

규약
- exit code 0 = PASS(게이트 공통). blocking FAIL 이 하나라도 있으면 exit 1.
- `--case-dir` 는 러너·감사기와의 호출 호환을 위해 받기만 하고 쓰지 않습니다. 이 게이트의
  대상은 개별 케이스가 아니라 feature-planning 문서 디렉토리 전체입니다.
- 배치 표의 이름 끝에 `/`가 있으면 디렉토리로, 없으면 파일로 해석합니다.

## Changelog
- 1.0.0: 신설. 관장 문서의 배치 계약 표 ↔ 실제 트리 루트 양방향 대조.
- 1.1.0: 링크 실재 행 신설. 자리를 옮기거나 지우면 그 자리를 가리키던 문서의 링크가
  함께 죽는데, 배치만 대조하는 눈에는 그 죽음이 보이지 않았다 — 배치 계약은 트리
  루트만 보고, 링크는 트리 안쪽을 가리키기 때문이다.
"""
from __future__ import annotations

__version__ = "1.1.0"

import argparse
import re
from pathlib import Path

from markdown_structure import fence_mask

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
DOCS_ROOT = PROJECT_ROOT / "docs/capability/feature-planning"
GOVERNING_DOC = DOCS_ROOT / "README.md"
PLACEMENT_SECTION = "배치 계약"

BLOCKING_TOKEN = "FEATURE-DOCS-LAYOUT"
PRECONDITION_FAMILY = "artifact"


def _rel(p: Path) -> str:
    """저장소 내부 경로는 상대 경로로, 외부 경로는 전달받은 형태로 표시한다."""
    try:
        return str(Path(p).relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def declared_entries(doc: Path) -> tuple:
    """배치 계약 표에서 항목 이름과 디렉토리 여부를 읽는다.

    문서나 절이 없으면 None, 절에 선언이 없으면 빈 사전을 반환해 원인을 구분한다.
    """
    if not doc.is_file():
        return (None, f"관장 문서 부재: {_rel(doc)}")
    lines = doc.read_text(encoding="utf-8").splitlines()
    lines = ["" if fenced else line for line, fenced in zip(lines, fence_mask(lines))]
    start = next((i for i, l in enumerate(lines)
                  if l.startswith("#") and PLACEMENT_SECTION in l), None)
    if start is None:
        return (None, f"배치 계약 절('{PLACEMENT_SECTION}')을 찾지 못함 — {_rel(doc)}")
    level = len(lines[start]) - len(lines[start].lstrip("#"))
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("#")
                and (len(lines[i]) - len(lines[i].lstrip("#"))) <= level), len(lines))
    out: dict = {}
    for l in lines[start:end]:
        s = l.strip()
        if not s.startswith("|") or set(s) <= set("|- :"):
            continue
        cell = s.split("|")[1]
        for name in re.findall(r"`([^`]+)`", cell):
            out[name.rstrip("/")] = name.endswith("/")
    return (out, f"{PLACEMENT_SECTION} 절 {end - start}행에서 {len(out)}건")


MD_LINK_RE = re.compile(r"(?<!!)\[[^\]]*\]\(([^)\s]+)\)")


def check_links() -> tuple:
    """코드 블록 밖의 상대 마크다운 링크가 가리키는 경로의 존재 여부를 검사한다.

    앵커 부분을 제외한 경로를 문서 디렉토리 기준으로 확인한다. HTTP·HTTPS·mailto
    링크와 경로가 없는 링크는 제외하며, 검사할 링크가 0건이면 FAIL이다."""
    dead, seen = [], 0
    for md in sorted(DOCS_ROOT.rglob("*.md")):
        lines = md.read_text(encoding="utf-8").splitlines()
        for i, (ln, fenced) in enumerate(zip(lines, fence_mask(lines)), 1):
            if fenced:
                continue
            for href in MD_LINK_RE.findall(ln):
                target = href.split("#", 1)[0].strip()
                if not target or target.startswith(("http://", "https://", "mailto:")):
                    continue
                seen += 1
                if not (md.parent / target).exists():
                    dead.append(f"{_rel(md)}:{i} → {target}")
    if not seen:
        return ("layout.links_resolve", "blocking", "FAIL",
                "트리 안의 문서가 트리 안을 가리키는 링크가 한 건도 없다 — "
                "검사 대상이 사라지는 것은 통과가 아니다")
    if dead:
        return ("layout.links_resolve", "blocking", "FAIL",
                f"열리지 않는 링크 {len(dead)}건: " + " · ".join(dead[:5])
                + (" …" if len(dead) > 5 else "")
                + " — 누르기 전까지는 근거가 달린 것처럼 읽힌다")
    return ("layout.links_resolve", "blocking", "PASS",
            f"트리 안을 가리키는 링크 {seen}건 전부 열린다")


def check_layout() -> list:
    """선언과 실제 최상위 항목의 이름·종류를 대조하고 문서 링크를 검사한다."""
    rows: list = []
    if not DOCS_ROOT.is_dir():
        return [("artifact.docs_root", "blocking", "FAIL",
                 f"문서 트리 부재: {_rel(DOCS_ROOT)} — 대조 대상이 없으면 통과가 아니다")]
    rows.append(("artifact.docs_root", "blocking", "PASS", f"{_rel(DOCS_ROOT)}"))

    declared, how = declared_entries(GOVERNING_DOC)
    if declared is None:
        rows.append(("contract.placement_declared", "blocking", "FAIL",
                     f"{how} — 선언이 없으면 트리를 대조할 근거가 없다"))
        return rows
    if not declared:
        rows.append(("contract.placement_declared", "blocking", "FAIL",
                     f"{how} — 선언 0건. 대조 대상이 사라지는 것으로 이 검사를 끌 수 없다"))
        return rows
    rows.append(("contract.placement_declared", "blocking", "PASS",
                 f"{_rel(GOVERNING_DOC)} {how}"))

    actual = {p.name: p.is_dir() for p in sorted(DOCS_ROOT.iterdir())}

    undeclared = sorted(n for n in actual if n not in declared)
    if undeclared:
        rows.append(("layout.root_undeclared", "blocking", "FAIL",
                     f"배치 계약에 없는 최상위 항목 {len(undeclared)}건: "
                     + " · ".join(f"{n}{'/' if actual[n] else ''}" for n in undeclared)
                     + f" — 자리를 정하지 않고 루트에 두었다. {_rel(GOVERNING_DOC)} 의 "
                       f"{PLACEMENT_SECTION} 표가 정한 자리로 옮기거나, 새 자리라면 표를 먼저 고친다"))
    else:
        rows.append(("layout.root_undeclared", "blocking", "PASS",
                     f"최상위 {len(actual)}건 전부 배치 계약에 선언돼 있다"))

    bad = []
    for name, is_dir in sorted(declared.items()):
        if name not in actual:
            bad.append(f"{name}{'/' if is_dir else ''}(선언했으나 실재하지 않음)")
        elif actual[name] != is_dir:
            bad.append(f"{name}(선언은 {'디렉토리' if is_dir else '파일'}, 실제는 "
                       f"{'디렉토리' if actual[name] else '파일'})")
    if bad:
        rows.append(("layout.declaration_resolves", "blocking", "FAIL",
                     f"실재하지 않거나 종류가 다른 선언 {len(bad)}건: " + " · ".join(bad)
                     + " — 없는 자리를 가리키는 선언은 독자를 빈 곳으로 보낸다"))
    else:
        rows.append(("layout.declaration_resolves", "blocking", "PASS",
                     f"선언 {len(declared)}건 전부 실재하고 종류도 같다"))

    rows.append(check_links())
    return rows


def report(rows: list) -> int:
    for check, tier, status, detail in rows:
        print(f"[{status}] {tier:<8s} docs/{check} — {detail}")
    bf = sum(1 for _, t, s, _ in rows if t == "blocking" and s == "FAIL")
    af = sum(1 for _, t, s, _ in rows if t == "advisory" and s == "FAIL")
    print(f"\n[요약] 트리 1벌 / 검사 {len(rows)}건 — "
          f"PASS {sum(1 for _, _, s, _ in rows if s == 'PASS')}, FAIL {bf + af} "
          f"(blocking {bf} / advisory {af}), SKIP {sum(1 for _, _, s, _ in rows if s == 'SKIP')}")
    if bf:
        print(f"[BLOCKING] {BLOCKING_TOKEN} — blocking FAIL {bf}건, exit 1")
    return 1 if bf else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="feature-planning 문서 트리 배치 게이트")
    ap.add_argument("--case-dir", help="호출 호환용 — 이 게이트는 쓰지 않는다")
    ap.parse_args()

    print(f"=== check_feature_docs_layout v{__version__} ===")
    print(f"관장 문서 : {_rel(GOVERNING_DOC)}")
    print(f"트리     : {_rel(DOCS_ROOT)}")
    return report(check_layout())


if __name__ == "__main__":
    raise SystemExit(main())
