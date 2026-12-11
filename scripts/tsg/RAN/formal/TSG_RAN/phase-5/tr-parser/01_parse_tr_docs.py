#!/usr/bin/env python3
"""01_parse_tr_docs.py — TSG_RAN TR 문서 파싱 (cover-page-aware).

TSG RAN plenary 소유 study TR(38.8xx/38.9xx)을 DOCX에서 메타데이터 추출.
- Cover page(zipfile+ElementTree)에서 trVersion / targetRelease / title 1차 추출
  (python-docx는 cover text frame을 누락하므로 XML 직접 파싱).
- Scope / Conclusions Heading-1 본문 추출.
- trStatus 추론(major==0 → Draft, 그 외 → Completed).

각 TSG_RAN TR은 단일 release 산출물이므로 base 파서만 사용(release-variant 없음).

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md Step 4 (release/status 도출) · 속성 출처 표는 docs/tsg/RAN/formal/RAN2/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7 §6.1 (trVersion 은 표지를 우선하고 trStatus 는 Step 4 를 따른다)
Ontology: ontology/schema/tdoc-ontology.ttl — TechnicalReport (trNumber/trVersion/trTitle/trStatus/targetRelease/scope/conclusions)
Cycle: TSG_RAN TR ingestion — RAN2 tr-parser 패턴을 TSG_RAN 경로/release 코드표로 적응.
배경: TSG_RAN TR 10종은 수집 원본(`source`)에 받은 뒤 추출 파이프라인 미경유 상태였음. RAN2 파서는
      RELEASE_CODE에 k(Rel-20) 부재 + 38.744 Living 하드코딩(WG 고유) 보유 → TSG_RAN용 일반화.
      META_SKIP에 bare "Technical Specification" 라벨 스킵 추가(38.912 표지가 doc-type을
      "Technical Specification"으로 오기 → title 오염 방지).
LLM 호출: 0건. 순수 텍스트/XML 파싱.

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/01_parse_tr_docs.py
"""
from __future__ import annotations

__version__ = "1.0.0"

import re
import sys
import json
import logging
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from docx import Document

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic  # noqa: E402

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402 — 문단 읽기 규칙(변경 표시 · 틀 안의 글까지)
import docx_pick  # noqa: E402 — 표지 파일을 본문 후보에서 빼는 규칙
TR_INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "TSG_RAN"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "TSG_RAN"

# Release 코드표 (TS 21.801 규약). TSG_RAN 38.914는 Rel-20 → k 포함.
# 파일명 {spec}-{code}{y}{z}.docx → 버전 {release}.{y}.{z}
RELEASE_CODE = {
    'e': 14, 'f': 15, 'g': 16, 'h': 17, 'i': 18, 'j': 19, 'k': 20,
}


def extract_tr_number(folder_name: str) -> str:
    """폴더명 → trNumber (dot 삽입). 38744 → 38.744, 38.744 → 그대로."""
    if '.' in folder_name:
        return folder_name
    return f"{folder_name[:2]}.{folder_name[2:]}"


def _hex_digit(c: str) -> int:
    """3GPP version code: '0'-'9'→0-9, 'a'-'z'→10-35."""
    if c.isdigit():
        return int(c)
    return ord(c.lower()) - ord('a') + 10


def extract_version_and_release(filename: str) -> tuple[str, str]:
    """파일명 코드 → (trVersion, releaseName). 예: 38744-j01 → ('19.0.1', 'Rel-19').

    minor/patch는 hex-aware(0-9 또는 a-z).
    """
    match = re.search(r'-([a-z])([0-9a-z])([0-9a-z])(?:\.docx|[ _]|$)', filename, re.IGNORECASE)
    if match:
        code = match.group(1).lower()
        y = _hex_digit(match.group(2))
        z = _hex_digit(match.group(3))
        rel_num = RELEASE_CODE.get(code)
        if rel_num:
            return f"{rel_num}.{y}.{z}", f"Rel-{rel_num}"
    return "unknown", "unknown"


def _read_cover_paragraphs(docx_path, n: int = 30) -> list:
    """docx cover page 포함 첫 n개 paragraph 텍스트 추출 (zipfile + ElementTree).

    python-docx의 doc.paragraphs는 cover page를 누락하므로 XML 직접 추출.
    """
    paragraphs = []
    try:
        with zipfile.ZipFile(str(docx_path)) as zf:
            xml_data = docx_text.zip_part(zf, 'word/document.xml')
        root = ET.fromstring(xml_data)
        for p in root.iter(f"{{{_W_NS}}}p"):
            text = "".join(t.text or "" for t in p.iter(f"{{{_W_NS}}}t")).strip()
            if text:
                paragraphs.append(text)
            if len(paragraphs) >= n:
                break
    except Exception:
        pass
    return paragraphs


def extract_version_release_from_cover(docx_path, n: int = 30) -> tuple:
    """Cover page에서 trVersion + Release 추출 (1차 출처).

    Patterns:
      Line 0: '3GPP TR XX.YYY[-NN[-NN]] VN.x.y (YYYY-MM)' → trVersion
      Cover ~6: '(Release N)' → 'Rel-N'

    Returns: (version_or_None, release_or_None)
    """
    version, release = None, None
    for text in _read_cover_paragraphs(docx_path, n):
        if version is None:
            m = re.match(r"^3GPP\s+TR\s+\d{2}\.\d{3}(?:-\d+)*\s+V(\d+\.\d+\.\d+)", text)
            if m:
                version = m.group(1)
        if release is None:
            m = re.match(r"^\(Release\s+(\d+)\)\s*$", text)
            if m:
                release = f"Rel-{m.group(1)}"
        if version and release:
            break
    return version, release


def infer_tr_status(version: str, release: str, tr_number: str) -> str:
    """trStatus 판단: major==0 → Draft, 그 외 → Completed.

    TSG_RAN study TR은 Living 예외가 문서화돼 있지 않으므로 WG 고유 하드코딩 없이
    버전 major만으로 판단. Draft(v0.x.y)는 미완료 study, 그 외는 완료 study report.
    """
    if version == "unknown":
        return "Completed"
    major = int(version.split('.')[0])
    if major == 0:
        return "Draft"
    return "Completed"


def extract_heading1_sections(doc: Document) -> dict[str, list[str]]:
    """Heading 1 스타일 기반으로 섹션 추출."""
    sections = {}
    current_section = None
    current_content = []

    for para in doc.paragraphs:
        style = para.style.name if para.style else ''
        text = docx_text.final_text(para)

        if ('Heading 1' in style or 'Heading1' in style) and text:
            if current_section:
                sections[current_section] = current_content
            current_section = text
            current_content = []
        elif current_section and text:
            # TOC 항목 제외
            if not re.search(r'\t\d+$', text):
                current_content.append(text)

    if current_section:
        sections[current_section] = current_content

    return sections


def extract_scope(sections: dict) -> str:
    """Heading 1 'Scope' 이후 텍스트 추출."""
    for name, content in sections.items():
        if 'scope' in name.lower() and name[0].isdigit():
            text = ' '.join(content[:10])
            return text[:800] if len(text) > 800 else text
    return ""


def extract_conclusions(sections: dict) -> str:
    """Heading 1 'Conclusion(s)' 이후 텍스트 추출 (없으면 빈 문자열)."""
    for name, content in sections.items():
        if 'conclusion' in name.lower():
            text = ' '.join(content[:10])
            return text[:800] if len(text) > 800 else text
    return ""


def extract_title_from_cover(docx_path, n: int = 15) -> str | None:
    """Cover page에서 canonical TR title 추출 (zipfile+ET).

    표지 패턴(표준/Release 없음/Release 임베드/TSG 부재) metadata-skip 알고리즘.
    bare "Technical Specification"(doc-type 라벨; 38.912 표지가 이 형태)도 스킵하여
    title 오염 방지. python-docx는 cover text frame 누락 → zipfile+ET 직접 파싱.
    """
    paras = _read_cover_paragraphs(docx_path, n)
    if not paras:
        return None
    META_SKIP = re.compile(
        r"^(3GPP\s+TR\s+|Technical\s+Report\s*$|"
        r"Technical\s+Specification\s*$|"
        r"3rd\s+Generation\s+Partnership\s+Project;?\s*$|"
        r"Technical\s+Specification\s+Group\s+.+;?\s*$)",
        re.IGNORECASE,
    )
    STOP = re.compile(
        r"^(The\s+present\s+document\s+has\s+been|"
        r"\(Release\s+\d+\)\s*$|"
        r"3GPP\s*$|Postal\s+address|Internet|Copyright|Keywords)",
        re.IGNORECASE,
    )
    title_lines = []
    for t in paras:
        ts = t.strip()
        if not ts:
            continue
        if META_SKIP.match(ts):
            continue
        if STOP.match(ts):
            break
        ts = re.sub(r"\s*\(Release\s+\d+\)\s*$", "", ts)
        ts = ts.rstrip(";").strip()
        if ts:
            title_lines.append(ts)
    # 표지가 title 블록을 중복 게재(text frame + body)하는 경우 동일 라인 dedup.
    seen = set()
    deduped = []
    for ln in title_lines:
        if ln not in seen:
            seen.add(ln)
            deduped.append(ln)
    title_lines = deduped
    if not title_lines:
        return None
    return (" ".join(title_lines))[:300]


def extract_title(sections: dict, doc: Document, docx_path=None) -> str:
    """TR 제목 추출.

    0순위: Cover page 표지 (canonical)
    1순위: Scope에서 'Study on/of...' 패턴
    2순위: 문서 첫 50 paragraphs에서 'Study on...' 패턴
    3순위: Scope 첫 문장 (fallback)
    """
    if docx_path is not None:
        cover_title = extract_title_from_cover(docx_path)
        if cover_title:
            return cover_title
    for name, content in sections.items():
        if 'scope' in name.lower() and name[0].isdigit():
            for para in content[:5]:
                match = re.search(r'(Study\s+(?:on|of|item)\s+[^.]+)', para, re.IGNORECASE)
                if match:
                    return match.group(1).strip()[:200]

    for para in doc.paragraphs[:50]:
        text = docx_text.final_text(para)
        if 'study on' in text.lower() or 'study of' in text.lower():
            return text[:200]

    for name, content in sections.items():
        if 'scope' in name.lower() and content:
            return content[0][:200]

    return "Unknown TR"


def select_main_docx(tr_dir: Path):
    """본문 docx 선택 (Presentation/cover-page-only 파일 회피).

    1순위: cover line 0이 '3GPP TR XX.YYY VN.x.y' 매치 → 정식 본문
    표지 파일(docx_pick)은 본문 후보가 남으면 순위를 매기기 전에 뺀다.
    2순위: 'presentation' / 표지 제외 후 가장 짧은 파일명
    Fallback: docx_files[0]
    """
    # 폴더 나열 순서는 OS 에 따라 달라서, 그대로 훑으면 표지가 같은 두 파일 가운데 어느 쪽이 잡힐지
    # 정해지지 않는다. 본문 후보를 앞에 세운다: Redline 판(`_rm.`)과 Annex 파일은 뒤로, 정리판(`_cl.`)은
    # 앞으로, 그 안에서는 이름 역순(최신 판 먼저). Phase-9 discover_tr_files 의 본문 규칙과 같다.
    docx_files = sorted((f for f in tr_dir.iterdir()
                         if f.is_file() and f.suffix.lower() == ".docx"
                         and not f.name.startswith("~")),
                        key=lambda f: f.name, reverse=True)
    docx_files.sort(key=lambda f: ("_rm." in f.name.lower(), "annex" in f.name.lower(),
                                   "_cl." not in f.name.lower()))
    if not docx_files:
        return None
    # 표지(`… Cover page.docx`)도 이름에 spec 번호가 들어가 후보에 섞인다. 본문 후보가 남으면
    # 표지를 빼고 고른다(docx_pick).
    docx_files = docx_pick.prefer_body(docx_files)
    for f in docx_files:
        for text in _read_cover_paragraphs(f, 5):
            if re.match(r"^3GPP\s+TR\s+\d{2}\.\d{3}(?:-\d+)*\s+V\d+\.\d+\.\d+", text):
                return f
            break
    main = [f for f in docx_files
            if 'presentation' not in f.name.lower()
            and not docx_pick.is_cover(f)]
    if main:
        return min(main, key=lambda x: len(x.name))
    return docx_files[0]


def parse_single_tr(tr_dir: Path) -> dict | None:
    """단일 TR 디렉토리 파싱."""
    docx_path = select_main_docx(tr_dir)
    if not docx_path:
        logger.warning(f"  .docx 없음: {tr_dir.name}")
        return None
    tr_number = extract_tr_number(tr_dir.name)
    # 1차: filename
    version, release = extract_version_and_release(docx_path.stem)

    # Cover page 우선 출처 (filename 누락/부정확 보강)
    cover_version, cover_release = extract_version_release_from_cover(docx_path)
    if cover_version:
        version = cover_version
    if cover_release:
        release = cover_release

    # 표지 Release와 파일명 Release를 모두 찾지 못한 경우에만 버전의 major로 보완합니다.
    # major가 0인 초안은 버전만으로 Release를 정하지 않습니다.
    if release in ("unknown", None, "Unknown") and version not in ("unknown", None):
        major = int(version.split('.')[0])
        if major > 0:
            release = f"Rel-{major}"

    status = infer_tr_status(version, release, tr_number)

    doc = docx_text.open_document(docx_path)
    sections = extract_heading1_sections(doc)
    scope = extract_scope(sections)
    conclusions = extract_conclusions(sections)
    title = extract_title(sections, doc, docx_path)

    result = {
        "trNumber": tr_number,
        "trVersion": version,
        "trTitle": title,
        "trStatus": status,
        "scope": scope if scope else None,
        "conclusions": conclusions if conclusions else None,
        "targetRelease": release,
        "fileName": docx_path.name,
        "headings": list(sections.keys()),
    }

    logger.info(f"  {tr_number}: {status}, {release}, Scope={'✅' if scope else '❌'}, "
                f"Conclusions={'✅' if conclusions else '❌'}")
    return result


def main():
    logger.info("=" * 60)
    logger.info("TSG_RAN Phase-5 Step 1-1: TR 문서 파싱 시작")
    logger.info("=" * 60)

    tr_dirs = sorted([d for d in TR_INPUT_DIR.iterdir()
                      if d.is_dir() and re.match(r'38\.\d{3}', d.name)])

    logger.info(f"  TR 디렉토리: {len(tr_dirs)}개")

    results = []
    failed = []
    for tr_dir in tr_dirs:
        tr = parse_single_tr(tr_dir)
        if tr:
            results.append(tr)
        else:
            failed.append(tr_dir.name)

    # 선택한 TR이 빠진 부분 목록이나 빈 목록으로 기존 결과를 교체하지 않습니다.
    if failed:
        raise SystemExit(f"선택한 TR 파싱 실패: {failed}. 기존 출력은 그대로 둔다")
    if not results:
        raise SystemExit(f"TR 파싱 결과 0건 — 입력 {TR_INPUT_DIR} 확인. 기존 출력은 그대로 둔다")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / "tr_documents.json"
    write_text_atomic(output_path, json.dumps({"documents": results}, ensure_ascii=False, indent=2))

    logger.info("")
    logger.info(f"  파싱 완료: {len(results)}개 TR")
    logger.info(f"  Status 분포: "
                f"Completed {sum(1 for r in results if r['trStatus']=='Completed')}, "
                f"Living {sum(1 for r in results if r['trStatus']=='Living')}, "
                f"Draft {sum(1 for r in results if r['trStatus']=='Draft')}")
    logger.info(f"  Scope 있음: {sum(1 for r in results if r['scope'])}/{len(results)}")
    logger.info(f"  Conclusions 있음: {sum(1 for r in results if r['conclusions'])}/{len(results)}")
    logger.info(f"  저장: {output_path}")


if __name__ == "__main__":
    main()
