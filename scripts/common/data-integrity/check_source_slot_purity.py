#!/usr/bin/env python3
"""check_source_slot_purity.py — source 폴더에 자체 변환본이 포함됐는지 후보를 검사한다.

`source` 에는 배포 원본 바이트를 보존하며 자체 산출물을 쓰지 않는다. `derived` 에는
원본에서 다시 생성할 수 있는 산출물을 저장한다. 이 구분은 원본 추적에 필요하다.

입력 디렉터리를 `--outdir` 로 지정하는 제자리 변환이나 디렉터리 통합 과정에서
파생물이 source 에 포함될 수 있다. 파일명만으로는 이를 구분할 수 없다.

후보 판정에는 다음 두 조건을 **함께** 사용한다.

1. 생성기 서명 — OOXML 의 `docProps/app.xml` 에 있는 `<Application>` 은 생성 도구를
   기록한다. 이 프로젝트의 변환 도구는 LibreOffice 다.
2. 같은 stem 의 `.doc` 파일 — `.doc` 을 `.docx` 로 변환하면 두 파일이 함께 있을 수 있다.
   해당 `.doc` 파일이 없으면 이 검사의 후보에서 제외한다.

생성기 서명만으로는 구분할 수 없다. **3GPP 기고자도 LibreOffice 로 문서를 작성할 수
있기 때문**이다. 서명만 검사하면 배포 원본을 자체 변환본으로 오인할 수 있다.
버전 대신 **구조**로 후보를 판정한다. 특정 버전에 고정하면 변환기 업그레이드 이후의
산출물이 검사에서 누락될 수 있다. 이 두 조건만으로 실제 변환 주체를 증명할 수는 없다.
기고자가 `X.doc` 과 LibreOffice 로 작성한 `X.docx` 를 함께 배포해도 같은 판정이 나온다.
사람이 배포 원본과 대조할 수 있도록 생성기 버전을 보고서에 기록한다.

검사 대상이 없으면 통과하지 않는다. "위반 0"과 "대상 0"은 출력만으로 혼동할 수 있으므로,
대상이 0이거나 최소값에 미달하면 실패한다. 시험용 최소값을 0 이하로 지정해도
대상 0은 통과하지 않는다.

Usage:
    python3 scripts/common/data-integrity/check_source_slot_purity.py [--json]
    # 시험용: SPECTRA_CORPUS_ROOT / SPECTRA_PURITY_MIN 으로 대상 트리와 최소값을 바꾼다

Exit: 0 = 위반 없음 / 1 = 위반 또는 대상 부족
LLM 호출: 없음
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
#: 순회 시작 경로. 바로 아래 계층은 파티션이며, 저장 루트 `data/corpus` 와 구분한다.
#: 선언은 `axis.TREE_LAYOUT` 한 곳에만 있고 여기서 다시 적지 않는다.
CORPUS = Path(os.environ.get("SPECTRA_CORPUS_ROOT",
                            axis.tree_root("corpus", root=PROJECT_ROOT)))

# 후보로 보는 생성기 서명. 이것만으로 배포본과 가공본을 구분하지 않는다.
OUR_CONVERTER = "LibreOffice"

# 기본 최소 대상 수. 미달은 검사 범위 부족이며, 원인이 경로 오류인지는 따로 확인한다.
MIN_SCANNED = int(os.environ.get("SPECTRA_PURITY_MIN", "9000"))


def generator(path: Path) -> str | None:
    """생성 도구를 읽는다. 선택 메타데이터의 부재와 읽기 실패를 구분한다."""
    try:
        with zipfile.ZipFile(path) as zf:
            try:
                app = zf.read("docProps/app.xml")
            except KeyError:
                return None
        root = ET.fromstring(app)
    except (OSError, zipfile.BadZipFile, RuntimeError, ET.ParseError) as exc:
        raise RuntimeError(f"생성기 정보를 읽지 못했습니다: {path}: {exc}") from exc
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] == "Application":
            return element.text or ""
    return None


def scan(root: Path) -> tuple[int, list[dict], list[dict]]:
    """(검사한 파일 수, 형제 .doc이 있는 LO 후보, 형제 .doc이 없는 LO 파일).

    생성기 정보와 형제 파일 조건만 대조한다. 작성자나 실제 변환 이력은 증명하지 않는다.
    """
    scanned: int = 0
    ours: list[dict] = []
    theirs: list[dict] = []
    if not root.exists():
        return scanned, ours, theirs

    def walk_failed(error):
        raise RuntimeError(f"source 경로를 순회하지 못했습니다: {error}") from error

    for directory, _dirs, names in os.walk(root, onerror=walk_failed):
        parent = Path(directory)
        if "source" not in parent.relative_to(root).parts[2:]:
            continue
        for name in names:
            path = parent / name
            if path.suffix.lower() != ".docx":
                continue
            scanned += 1
            gen = generator(path)
            if gen is None or OUR_CONVERTER not in gen:
                continue
            row = {"path": str(path), "생성기": gen}
            (ours if path.with_suffix(".doc").exists() else theirs).append(row)
    return scanned, ours, theirs


def main() -> int:
    ap = argparse.ArgumentParser(description="source 폴더의 자체 변환본 후보 검사")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        scanned, ours, theirs = scan(CORPUS)
    except (OSError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({"읽기실패": str(exc)}, ensure_ascii=False))
        else:
            print(f"🔴 {exc}")
        return 1
    thin = scanned == 0 or scanned < MIN_SCANNED
    # 기존 JSON 키는 유지한다. 기고자_LibreOffice_배포본은 형제 .doc이 없는 파일 수다.
    report = {"훑음": scanned, "최소대상": MIN_SCANNED, "대상부족": thin,
              "위반": len(ours), "기고자_LibreOffice_배포본": len(theirs),
              "목록": ours}

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[source 변환본 후보] 검사한 .docx {scanned:,}건")
        if scanned == 0:
            print("  🔴 대상이 0건이다 — 검사할 .docx가 없다")
        elif thin:
            print(f"  🔴 대상이 {MIN_SCANNED:,}건에 못 미친다 — 최소 대상 조건 미달")
        for h in ours[:20]:
            print(f"  🔴 의심 변환물({h['생성기'].split('$')[0]}): {h['path']}")
        if len(ours) > 20:
            print(f"  … 외 {len(ours) - 20}건")
        if theirs:
            print(f"  · LibreOffice 서명·형제 .doc 없음 {len(theirs)}건 — 이 검사의 후보에서 제외")
        if not ours and not thin:
            print("  ✅ 서명·형제 조건에 해당하는 후보 없음")

    return 1 if (ours or thin) else 0


if __name__ == "__main__":
    sys.exit(main())
