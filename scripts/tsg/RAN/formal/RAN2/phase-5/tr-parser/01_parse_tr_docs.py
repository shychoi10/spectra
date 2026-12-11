#!/usr/bin/env python3
"""
RAN2 Phase-5 Step 1-1: TR 문서 파싱
- TR DOCX 파일에서 메타데이터 추출
- Scope, Conclusions 섹션 텍스트 추출
- 표지의 판본·Release를 우선 사용하고, 해당 값이 없으면 파일명 코드에서 추출
- trStatus 추론

Spec 참조: docs/tsg/RAN/formal/RAN2/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7 §6
"""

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

# Spec §7 §2: 데이터 소스 경로
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402 — 문단 읽기 규칙(변경 표시 · 틀 안의 글까지)
import docx_pick  # noqa: E402 — 표지 파일을 본문 후보에서 빼는 규칙
TR_INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN2"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN2"

# Spec §7 §2.1: Release 코드표 (TS 21.801 규약)
# 파일명 {spec}-{code}{y}{z}.docx → 버전 {release}.{y}.{z}
RELEASE_CODE = {
    'e': 14, 'f': 15, 'g': 16, 'h': 17, 'i': 18, 'j': 19,
}


def extract_tr_number(folder_name: str) -> str:
    """Spec §7 §6.1: 폴더명 → trNumber (dot 삽입)"""
    # 38.744 → 그대로, 38744 → 38.744
    if '.' in folder_name:
        return folder_name
    return f"{folder_name[:2]}.{folder_name[2:]}"


def _hex_digit(c: str) -> int:
    """3GPP version code: '0'-'9'→0-9, 'a'-'z'→10-35."""
    if c.isdigit():
        return int(c)
    return ord(c.lower()) - ord('a') + 10


def extract_version_and_release(filename: str) -> tuple[str, str]:
    """
    Spec §7 §6.1: 파일명 코드 → (trVersion, releaseName)
    예: 38744-j01 → ('19.0.1', 'Rel-19')
        38xxx-fc0 → ('15.12.0', 'Rel-15') (minor/patch 코드 지원)
    """
    # 버전 코드: minor/patch가 0-9 또는 a-z 가능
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
    """표지 메타데이터: docx의 cover page 포함 첫 n개 paragraph 텍스트 추출 (XML 직접).

    python-docx의 doc.paragraphs는 cover page를 누락하므로
    zipfile + ElementTree로 직접 추출.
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
    """표지 메타데이터: Cover page에서 trVersion + Release 추출 (1차 출처).

    Patterns:
      Line 0: '3GPP TR XX.YYY[-NN[-NN]] VN.x.y (YYYY-MM)' → trVersion
      Cover ~6: '(Release N)' → 'Rel-N'

    Returns: (version_or_None, release_or_None)
    """
    version, release = None, None
    for text in _read_cover_paragraphs(docx_path, n):
        if version is None:
            m = re.match(r"^3GPP\s+TR\s+\d{2}\.\d{3}(?:-\d+)*\s*V(\d+\.\d+\.\d+)", text)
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
    """
    Spec §7 §6.3: trStatus 판단 규칙
    판본이 unknown이면 Completed를 반환한다. 주판본이 0이면 Draft,
    그 외의 38.744는 Living, 나머지는 Completed로 분류한다.
    """
    if version == "unknown":
        return "Completed"

    major = int(version.split('.')[0])
    if major == 0:
        return "Draft"

    # Spec §6.3의 규격별 분류에 따라 38.744만 Living으로 처리한다.
    if tr_number == "38.744":
        return "Living"

    return "Completed"


def extract_heading1_sections(doc: Document) -> dict[str, list[str]]:
    """Heading 1 스타일 기반으로 섹션 추출"""
    sections = {}
    current_section = None
    current_content = []

    for para in doc.paragraphs:
        style = para.style.name if para.style else ''
        text = docx_text.final_text(para)

        # Spec §7 §6.1: Heading 1 스타일 (공백 있음/없음 모두 처리)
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
    """Spec §7 §6.1: Heading 1 'Scope' 이후 텍스트 추출"""
    for name, content in sections.items():
        if 'scope' in name.lower() and name[0].isdigit():
            text = ' '.join(content[:10])
            return text[:800] if len(text) > 800 else text
    return ""


def extract_conclusions(sections: dict) -> str:
    """Conclusion이 포함된 첫 절에서 앞 10문단을 최대 800자로 반환한다.

    해당 절이 없으면 빈 문자열을 반환하며, 최종 JSON에서는 null로 저장한다.
    """
    for name, content in sections.items():
        if 'conclusion' in name.lower():
            text = ' '.join(content[:10])
            return text[:800] if len(text) > 800 else text
    return ""


_SI_LABEL = re.compile(r"\bSID\b|[Ss]tudy\s+[Ii]tem")
_WI_LABEL = re.compile(r"\bWID\b|[Ww]ork\s+[Ii]tem")
_LS_LABEL = re.compile(r"\bLS\b|[Ll]iaison")


def extract_rp_numbers(scope_text: str | None, doc=None) -> tuple:
    """Spec Step 7 §6.1 studyItemRpNumber·workItemRpNumber 행 — RP 번호 추출 (Study Item / Work Item)

    RP 번호가 놓인 문단의 표지로 역할을 정한다. RP 번호가 하나뿐인 문단에 SID·Study Item 표지만
    있으면 그 번호는 Study Item 후보, WID·Work Item 표지만 있으면 Work Item 후보다. 표지가 없거나
    둘 다 있거나 LS 문단이면 후보로 보지 않는다. 한 역할의 후보 번호가 정확히 하나일 때만 그 역할을
    정하고, 둘 이상이면 어느 것이 이 TR 의 것인지 알 수 없으므로 정하지 않는다. 같은 번호가 두 역할의
    후보이면 둘 다 정하지 않는다. 참고문헌에 번호가 몇 번째로 나왔는지는 그 번호의 뜻을 말하지 않는다.
    """
    texts: list[str] = [scope_text] if scope_text else []
    if doc is not None:
        texts.extend(docx_text.final_text(p) for p in doc.paragraphs)
    si: set[str] = set()
    wi: set[str] = set()
    for t in texts:
        found = set(re.findall(r"RP-\d{6}", t))
        if len(found) != 1 or _LS_LABEL.search(t):
            continue
        rp = next(iter(found))
        is_si, is_wi = bool(_SI_LABEL.search(t)), bool(_WI_LABEL.search(t))
        if is_si and not is_wi:
            si.add(rp)
        elif is_wi and not is_si:
            wi.add(rp)
    both = si & wi
    si, wi = si - both, wi - both
    return (next(iter(si)) if len(si) == 1 else None, next(iter(wi)) if len(wi) == 1 else None)


def extract_tr_references(sections: dict, corpus_tr_numbers: set) -> list[str]:
    """References entries cite the leading work identifier, not title mentions."""
    from tr_bibliographic_references import direct_tr_references
    return direct_tr_references(sections, corpus_tr_numbers)


def extract_title_from_cover(docx_path, n: int = 15) -> str | None:
    """Cover page에서 canonical TR title 추출 (zipfile+ET, 표지 메타데이터).

    표지 4 패턴 (A 표준/B Release 없음/C Release 임베드/D TSG 부재) 모두 처리.
    metadata-skip 알고리즘. python-docx는 cover text frame 누락 → zipfile+ET 직접 파싱.
    """
    paras = _read_cover_paragraphs(docx_path, n)
    if not paras:
        return None
    META_SKIP = re.compile(
        r"^(3GPP\s+TR\s+|Technical\s+Report\s*$|"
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
    if not title_lines:
        return None
    return (" ".join(title_lines))[:300]


def extract_title(sections: dict, doc: Document, docx_path=None) -> str:
    """
    TR 제목 추출:
    0순위: Cover page 표지 (canonical, 표지 메타데이터)
    1순위: Scope에서 'Study on/of...' 패턴
    2순위: 문서 첫 50 paragraphs에서 'Study on...' 패턴
    3순위: Scope 첫 문장 (fallback)
    """
    # 0순위: Cover page (표지 메타데이터)
    if docx_path is not None:
        cover_title = extract_title_from_cover(docx_path)
        if cover_title:
            return cover_title
    # 1순위: Scope
    for name, content in sections.items():
        if 'scope' in name.lower() and name[0].isdigit():
            for para in content[:5]:
                match = re.search(r'(Study\s+(?:on|of|item)\s+[^.]+)', para, re.IGNORECASE)
                if match:
                    return match.group(1).strip()[:200]

    # 2순위: 문서 첫 부분
    for para in doc.paragraphs[:50]:
        text = docx_text.final_text(para)
        if 'study on' in text.lower() or 'study of' in text.lower():
            return text[:200]

    # 3순위: Scope 첫 문장
    for name, content in sections.items():
        if 'scope' in name.lower() and content:
            return content[0][:200]

    return "Unknown TR"


def select_main_docx(tr_dir: Path):
    """표지 메타데이터: 본문 docx 선택 (Presentation/cover-page-only 파일 회피).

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
            if re.match(r"^3GPP\s+TR\s+\d{2}\.\d{3}(?:-\d+)*\s*V\d+\.\d+\.\d+", text):
                return f
            break
    main = [f for f in docx_files
            if 'presentation' not in f.name.lower()
            and not docx_pick.is_cover(f)]
    if main:
        return min(main, key=lambda x: len(x.name))
    return docx_files[0]


def parse_single_tr(tr_dir: Path, corpus_tr_numbers: set) -> dict | None:
    """단일 TR 디렉토리 파싱"""
    docx_path = select_main_docx(tr_dir)
    if not docx_path:
        logger.warning(f"  .docx 없음: {tr_dir.name}")
        return None
    tr_number = extract_tr_number(tr_dir.name)
    # 1차: filename
    version, release = extract_version_and_release(docx_path.stem)

    # 표지 메타데이터: Cover page 우선 출처 (filename 누락/부정확 보강)
    cover_version, cover_release = extract_version_release_from_cover(docx_path)
    if cover_version:
        version = cover_version
    if cover_release:
        release = cover_release

    status = infer_tr_status(version, release, tr_number)

    doc = docx_text.open_document(docx_path)
    sections = extract_heading1_sections(doc)
    scope = extract_scope(sections)
    conclusions = extract_conclusions(sections)
    title = extract_title(sections, doc, docx_path)
    si_rp, wi_rp = extract_rp_numbers(scope, doc=doc)

    result = {
        "trNumber": tr_number,
        "trVersion": version,
        "trTitle": title,
        "trStatus": status,
        "scope": scope if scope else None,
        "conclusions": conclusions if conclusions else None,
        "studyItemRpNumber": si_rp,
        "workItemRpNumber": wi_rp,
        "targetRelease": release,
        "fileName": docx_path.name,
        "headings": list(sections.keys()),
        "referencesTR": extract_tr_references(sections, corpus_tr_numbers - {tr_number}),
    }

    logger.info(f"  {tr_number}: {status}, {release}, Scope={'✅' if scope else '❌'}, "
                f"Conclusions={'✅' if conclusions else '❌'}")
    return result


def main():
    logger.info("=" * 60)
    logger.info("RAN2 Phase-5 Step 1-1: TR 문서 파싱 시작")
    logger.info("=" * 60)

    # TR 디렉토리 탐색
    tr_dirs = sorted([d for d in TR_INPUT_DIR.iterdir()
                      if d.is_dir() and re.match(r'38\.\d{3}', d.name)])

    logger.info(f"  TR 디렉토리: {len(tr_dirs)}개")

    corpus_tr_numbers = {extract_tr_number(d.name) for d in tr_dirs}
    results = []
    for tr_dir in tr_dirs:
        tr = parse_single_tr(tr_dir, corpus_tr_numbers)
        if tr is None:
            raise SystemExit(f"선택한 TR 문서를 읽지 못했습니다: {tr_dir.name}. 기존 출력은 유지합니다.")
        results.append(tr)

    # 읽은 TR 이 0건이면 빈 목록을 쓰지 않는다. 빈 결과가 정상 산출처럼 기존 tr_documents.json 을
    # 덮어쓰므로 저장 전에 멈춘다(입력 디렉토리가 비었거나 모든 TR 파싱이 실패한 경우).
    if not results:
        raise SystemExit(f"TR 파싱 결과 0건 — 입력 {TR_INPUT_DIR} 확인. 기존 출력은 그대로 둔다")

    # 저장
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / "tr_documents.json"
    write_text_atomic(output_path, json.dumps({"documents": results}, ensure_ascii=False, indent=2))

    # 통계
    logger.info("")
    logger.info(f"  파싱 완료: {len(results)}개 TR")
    logger.info(f"  Status 분포: "
                f"Completed {sum(1 for r in results if r['trStatus']=='Completed')}, "
                f"Living {sum(1 for r in results if r['trStatus']=='Living')}, "
                f"Draft {sum(1 for r in results if r['trStatus']=='Draft')}")
    logger.info(f"  Scope 있음: {sum(1 for r in results if r['scope'])}/"
                f"{len(results)}")
    logger.info(f"  Conclusions 있음: {sum(1 for r in results if r['conclusions'])}/"
                f"{len(results)}")
    logger.info(f"  referencesTR: {sum(len(r['referencesTR']) for r in results)}건")
    logger.info(f"  저장: {output_path}")


if __name__ == "__main__":
    main()
