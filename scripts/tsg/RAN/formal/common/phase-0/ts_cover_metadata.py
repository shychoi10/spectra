#!/usr/bin/env python3
"""ts_cover_metadata.py — TS DOCX 표지의 Release·판본을 추출하고 폴더명과 비교한다.

문서 앞부분의 비어 있지 않은 문단 30개에서 Release와 판본을 찾는다. 본문 XML을
직접 읽어 표지 문단도 포함하며, 발견한 값과 Release 디렉토리 번호의 불일치를
CSV에 기록한다. 각 추출 함수는 값이 없으면 None을 반환한다.

재사용: Stage 4 Phase-3 파서가 `cover_release()`/`cover_version()`을 import해 사용.

Spec:     docs/tsg/build/improvement-plans/release-aware-redesign-plan.md §4 Stage 2
Ontology: 표지에서 추출한 값은 Spec/Section의 Release·판본 결정에 사용한다.
Cycle:    Release별 수집 경로에서 TS 표지와 디렉토리 번호를 비교한다.
배경:     다운로더는 파일명 코드(f=15..j=19)로 Release 디렉토리를 정한다.
          이 도구는 문서 표지의 명시된 값과 디렉토리 번호를 대조한다.
          구형 DOC는 DOCX로 변환한 뒤 표지를 읽는다.
사용:     python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN1
LLM 호출: 없음
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from ts_release_slots import release_docx

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

_RELEASE_RE = re.compile(r"^\(Release\s+(\d+)\)\s*$")
# 규격 번호와 V 사이의 공백이 없는 표기도 판본 추출에 포함한다.
_VERSION_RE = re.compile(r"^3GPP\s+TS\s+\d{2}\.\d{3}(?:-\d+)*\s*V(\d+\.\d+\.\d+)")


def read_cover_paragraphs(docx_path: Path, n: int = 30) -> list[str]:
    """본문 XML에서 표지를 포함한 첫 n개 비어 있지 않은 문단의 텍스트를 반환한다."""
    paragraphs: list[str] = []
    try:
        with zipfile.ZipFile(str(docx_path)) as zf:
            root = ET.fromstring(docx_text.zip_part(zf, "word/document.xml"))
        for p in root.iter(f"{{{_W_NS}}}p"):
            text = "".join(t.text or "" for t in p.iter(f"{{{_W_NS}}}t")).strip()
            if text:
                paragraphs.append(text)
            if len(paragraphs) >= n:
                break
    except Exception:
        pass
    return paragraphs


def cover_release(docx_path: Path, n: int = 30) -> str | None:
    """표지의 (Release N)을 Rel-N으로 반환한다. 값이 없으면 None을 반환한다."""
    for text in read_cover_paragraphs(docx_path, n):
        m = _RELEASE_RE.match(text)
        if m:
            return f"Rel-{m.group(1)}"
    return None


def cover_version(docx_path: Path, n: int = 30) -> str | None:
    """표지의 TS 판본을 x.y.z로 반환한다. 값이 없으면 None을 반환한다."""
    for text in read_cover_paragraphs(docx_path, n):
        m = _VERSION_RE.match(text)
        if m:
            return m.group(1)
    return None


def _find_doc(rel_dir: Path) -> Path | None:
    """표지를 읽을 문서를 source와 대응하는 derived에서 선택한다.

    release_docx의 후보 중 `_cover` 파일을 우선한다. 없으면 이름에 `_`가 없는
    마지막 파일을, 그런 파일도 없으면 첫 후보를 선택한다. DOCX 후보가 없으면
    source의 마지막 DOC를 반환해 변환 대기 상태로 기록할 수 있게 한다.
    두 형식 모두 없으면 None을 반환한다.
    """
    docx = release_docx(rel_dir)
    if docx:
        covers = [d for d in docx if d.stem.endswith("_cover")]
        if covers:
            return covers[0]
        singles = [d for d in docx if "_" not in d.stem]
        if singles:
            return singles[-1]
        return docx[0]  # 별도 표지나 단일 본문을 찾지 못하면 첫 파트를 선택한다.
    doc = sorted(f for f in rel_dir.iterdir()
                 if f.is_file() and f.suffix.lower() == ".doc") if rel_dir.is_dir() else []
    return doc[-1] if doc else None


def verify_wg(wg: str) -> list[dict]:
    """WG의 규격·Release 폴더별로 표지와 디렉토리 번호의 비교 결과를 반환한다.

    MATCH는 발견한 표지 값에 불일치가 없다는 뜻이다. Release·판본 중 한 값만
    발견한 경우도 포함하므로, 각 필드의 누락 여부는 함께 반환한 값을 확인한다.
    """
    wg_dir = axis.tree_path("corpus", wg=wg, doc_type="TS", slot="source")
    rows: list[dict] = []
    for rel_dir in sorted(wg_dir.glob("*/Rel-*")):
        spec = rel_dir.parent.name
        dir_release = rel_dir.name
        dir_major = int(dir_release.split("-")[1])
        doc = _find_doc(rel_dir)
        if doc is None:
            rows.append({"spec": spec, "dir_release": dir_release, "file": "",
                         "cover_release": "", "cover_version": "", "status": "NO_FILE"})
            continue
        if doc.suffix.lower() == ".doc":
            rows.append({"spec": spec, "dir_release": dir_release, "file": doc.name,
                         "cover_release": "", "cover_version": "",
                "status": "DEFERRED_DOC"})  # DOCX로 변환한 뒤 표지 검사를 진행한다.
            continue
        c_rel = cover_release(doc) or ""
        c_ver = cover_version(doc) or ""
        if not c_rel and not c_ver:
            status = "NO_COVER"
        elif c_rel and c_rel != dir_release:
            status = "MISMATCH_RELEASE"
        elif c_ver and int(c_ver.split(".")[0]) != dir_major:
            status = "MISMATCH_VERSION_MAJOR"
        else:
            status = "MATCH"
        rows.append({"spec": spec, "dir_release": dir_release, "file": doc.name,
                     "cover_release": c_rel, "cover_version": c_ver, "status": status})
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="TS cover release/version 교차검증")
    parser.add_argument("--wg", required=True)
    args = parser.parse_args()

    rows = verify_wg(args.wg)
    counts: dict[str, int] = {}
    print("=" * 72)
    print(f"TS cover release/version 교차검증 — {args.wg}")
    print("=" * 72)
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
        flag = "" if r["status"] in ("MATCH", "DEFERRED_DOC") else "  ← 확인"
        print(f"  {r['spec']:10} {r['dir_release']:7} cover={r['cover_release'] or '-':7} "
              f"V{r['cover_version'] or '-':9} [{r['status']}]{flag}")

    # 비교 결과 CSV는 선택 WG의 phase-0 로그 디렉토리에 저장한다.
    # 이 CSV는 진단용이며 파서가 Release·판본을 읽는 입력 파일은 아니다.
    out_dir = axis.tree_path("logs", wg=args.wg, phase="phase-0") / "ts-cover"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "release_cover_verification.csv"
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["spec", "dir_release", "file",
                                               "cover_release", "cover_version", "status"])
        writer.writeheader()
        writer.writerows(rows)

    print("=" * 72)
    print(f"요약: {counts}")
    print(f"리포트: {out}")
    mismatches = [r for r in rows if r["status"].startswith("MISMATCH") or r["status"] == "NO_COVER"]
    print(f"불일치/무커버(=확인 대상): {len(mismatches)}건")
    print("=" * 72)


if __name__ == "__main__":
    main()
