#!/usr/bin/env python3
"""
Phase-5 Step-1: TR 문서 파싱
- TR DOCX 파일에서 메타데이터 추출
- Scope, Conclusions 섹션 텍스트 추출
- trStatus 추론 (버전 패턴 기반)

Spec 참조: docs/tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md Step 7
"""

import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from docx import Document
from datetime import datetime

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _read_cover_paragraphs(docx_path, n: int = 30) -> list:
    """REV 9: docx의 cover page 포함 첫 n개 paragraph 텍스트 추출 (XML 직접).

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


def extract_release_from_cover(docx_path, n: int = 30) -> str | None:
    """REV 9: Cover page에서 (Release N) 패턴 추출 → 'Rel-N' 또는 None.

    예: 38760-1 cover line 6 '(Release 20)' → 'Rel-20'
    """
    for text in _read_cover_paragraphs(docx_path, n):
        m = re.match(r"^\(Release\s+(\d+)\)\s*$", text)
        if m:
            return f"Rel-{m.group(1)}"
    return None


def extract_version_from_cover(docx_path, n: int = 30) -> str | None:
    """REV 9: Cover page line 0의 'V N.x.y' 추출 → 'N.x.y' 또는 None.

    예: '3GPP TR 38.742 V1.0.0 (2026-03)' → '1.0.0'
    파일명에 버전 코드 패턴이 없는 케이스(예: 'TR 38.742 v100 Study on...')의 보강용.
    """
    for text in _read_cover_paragraphs(docx_path, n):
        m = re.match(r"^3GPP\s+TR\s+\d{2}\.\d{3}(?:-\d+)*\s*V(\d+\.\d+\.\d+)", text)
        if m:
            return m.group(1)
    return None

# 경로 설정
PROJECT_ROOT = Path(__file__).resolve().parents[7]
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.atomic_io import write_json_atomic  # noqa: E402

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402 — 문단 읽기 규칙(변경 표시 · 틀 안의 글까지)
import docx_pick  # noqa: E402 — 표지 파일을 본문 후보에서 빼는 규칙
TR_INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN1"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN1"


def extract_tr_number_from_filename(filename: str) -> str:
    """
    파일명에서 TR 번호 추출
    예: 38769-j00.docx -> 38.769
        38760-1-010_cl.docx -> 38.760-1
        38830.h00.docx -> 38.830
    """
    # 패턴 1: 38760-1-xxx (하이픈 suffix)
    match = re.match(r'(\d{5})-(\d+)-', filename)
    if match:
        num = match.group(1)
        suffix = match.group(2)
        return f"{num[:2]}.{num[2:]}-{suffix}"

    # 패턴 2: 38769-j00 또는 38830.h00
    match = re.match(r'(\d{5})[-.]', filename)
    if match:
        num = match.group(1)
        return f"{num[:2]}.{num[2:]}"

    return None


def extract_tr_version_from_filename(filename: str) -> str:
    """
    파일명에서 TR 버전 추출
    예: 38769-j00.docx -> 19.0.0 (j=19)
        38830.h00.docx -> 17.0.0
        38765-020.docx -> 0.2.0
        38760-1-010_cl.docx -> 0.1.0

    3GPP 버전 규칙:
    - 알파벳: a=10, b=11, ..., j=19, k=20, ...
    - 숫자 3자리: 020 = 0.2.0
    """
    # 패턴 1: -j00 또는 .h00 (알파벳+2자리)
    match = re.search(r'[-.]([a-z])(\d{2})(?:\.docx|[ _]|$)', filename, re.IGNORECASE)
    if match:
        letter = match.group(1).lower()
        minor = match.group(2)
        major = ord(letter) - ord('a') + 10
        minor_major = int(minor[0])
        minor_minor = int(minor[1])
        return f"{major}.{minor_major}.{minor_minor}"

    # 패턴 2: -020 (3자리 숫자)
    match = re.search(r'-(\d{3})(?:\.docx|_|$)', filename)
    if match:
        ver = match.group(1)
        return f"{int(ver[0])}.{int(ver[1])}.{int(ver[2])}"

    # 패턴 3: Draft 버전 (R1-xxxx Draft)
    if 'draft' in filename.lower():
        return "0.0.0"

    return "unknown"


def infer_tr_status(version: str) -> str:
    """
    버전 패턴에서 trStatus 추론

    Spec §3.3 TRStatus 정의:
    - v0.x.x -> Draft
    - vX.0.0 (X>0) -> Completed
    - vX.Y.Z (Y|Z>0) -> Living (지속 업데이트)
    """
    if version == "unknown":
        return "Unknown"

    try:
        parts = version.split('.')
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
        patch = int(parts[2]) if len(parts) > 2 else 0

        if major == 0:
            return "Draft"
        elif minor == 0 and patch == 0:
            return "Completed"
        else:
            return "Living"
    except:
        return "Unknown"


def extract_sections_by_heading(doc: Document) -> dict:
    """
    Heading 1 스타일 기반으로 섹션 추출
    """
    sections = {}
    current_section = None
    current_content = []

    for para in doc.paragraphs:
        style = para.style.name if para.style else ''
        text = docx_text.final_text(para)

        if 'Heading 1' in style and text:
            if current_section:
                sections[current_section] = current_content
            current_section = text
            current_content = []
        elif current_section and text:
            # TOC 항목 제외 (탭+숫자로 끝나는 것)
            if not re.search(r'\t\d+$', text):
                current_content.append(text)

    if current_section:
        sections[current_section] = current_content

    return sections


def extract_scope(sections: dict) -> str:
    """
    Scope 섹션 텍스트 추출 (최대 10문장)
    """
    for name, content in sections.items():
        if 'scope' in name.lower() and name[0].isdigit():
            # 최대 10개 문단, 800자 제한
            text = ' '.join(content[:10])
            return text[:800] if len(text) > 800 else text
    return ""


def extract_conclusions(sections: dict) -> str:
    """
    Conclusions 섹션 텍스트 추출 (최대 10문장)
    """
    for name, content in sections.items():
        if 'conclusion' in name.lower():
            # 최대 10개 문단, 800자 제한
            text = ' '.join(content[:10])
            return text[:800] if len(text) > 800 else text
    return ""


def extract_title_from_cover(docx_path, n: int = 15) -> str | None:
    """Cover page에서 canonical TR title 추출 (zipfile+ET, REV 9.2c).

    표지 4 패턴 (A 표준/B Release 없음/C Release 임베드/D TSG 부재) 모두 처리.
    metadata-skip 알고리즘: 3GPP TR/Technical Report/3rd Gen/TSG line 모두 skip,
    STOP marker(The present document / (Release N) / boilerplate)까지 남은 line이 title.
    임베드 (Release N) / trailing ';' rstrip.

    python-docx는 cover text frame을 누락 → zipfile+ET 직접 파싱.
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
    TR 제목 추출
    0순위: Cover page 표지 (canonical, REV 9.2)
    1순위: Introduction 섹션 첫 문장에서 "Study on..." 패턴
    2순위: Scope에서 "Study on..." 패턴
    3순위: 문서 첫 부분에서 제목 추출
    4순위: Scope 첫 문장에서 핵심 주제 추출 (fallback)

    Spec §6.1: trTitle은 TR의 공식 제목 또는 주제 설명
    """
    # 0순위: Cover page (REV 9.2)
    if docx_path is not None:
        cover_title = extract_title_from_cover(docx_path)
        if cover_title:
            return cover_title
    # 1순위: Introduction에서 찾기
    for name, content in sections.items():
        if 'introduction' in name.lower():
            for para in content[:5]:
                if 'study on' in para.lower() or 'study of' in para.lower():
                    # "Study on..." 부분 추출
                    match = re.search(r'(Study\s+on\s+[^.]+)', para, re.IGNORECASE)
                    if match:
                        return match.group(1)[:150]

    # 2순위: Scope에서 찾기
    for name, content in sections.items():
        if 'scope' in name.lower() and name[0].isdigit():
            for para in content[:3]:
                if 'study' in para.lower():
                    match = re.search(r'(Study\s+(?:on|of|item)\s+[^.]+)', para, re.IGNORECASE)
                    if match:
                        return match.group(1)[:150]

    # 3순위: 문서 첫 50 paragraphs에서 추출
    for para in doc.paragraphs[:50]:
        text = docx_text.final_text(para)
        if 'study on' in text.lower():
            return text[:150]

    # 4순위 (Fallback): Scope 첫 문장에서 핵심 주제 추출
    # "The objective of this SI/TR is to study X" 패턴 또는 첫 문장 핵심어
    for name, content in sections.items():
        if 'scope' in name.lower() and name[0].isdigit() and content:
            first_para = content[0]
            scope_text = ' '.join(content[:5]).lower()

            # 특정 키워드 패턴 먼저 체크 (가장 신뢰성 높음)
            # Ambient IoT 패턴
            if 'ambient iot' in scope_text:
                return "Study on Ambient IoT (A-IoT) for NR"

            # 52.6 GHz 패턴
            if '52.6' in scope_text and 'ghz' in scope_text:
                return "Study on supporting NR from 52.6 GHz to 71 GHz"

            # "objective...to study/investigate X" 패턴
            match = re.search(r'objective[^.]*(?:to\s+)?(?:study|investigate)\s+([^.]{10,80})', first_para, re.IGNORECASE)
            if match:
                topic = match.group(1).strip()
                # 정리: 불필요한 접두어 제거
                topic = re.sub(r'^(?:a\s+|the\s+|an\s+)', '', topic, flags=re.IGNORECASE)
                # 너무 길면 첫 구문까지만
                if ',' in topic:
                    topic = topic.split(',')[0]
                return f"Study on {topic[:100]}"

            # "this TR describes/presents X" 패턴
            match = re.search(r'(?:TR|report)\s+(?:describes|presents|provides|documents)\s+([^.]{10,80})', first_para, re.IGNORECASE)
            if match:
                topic = match.group(1).strip()
                return topic[:150]

    return ""


_SI_LABEL = re.compile(r"\bSID\b|[Ss]tudy\s+[Ii]tem")
_WI_LABEL = re.compile(r"\bWID\b|[Ww]ork\s+[Ii]tem")
_LS_LABEL = re.compile(r"\bLS\b|[Ll]iaison")


def _rp_candidates(lines) -> tuple:
    """문단마다 표지로 RP 번호의 역할 후보를 모은다.

    RP 번호가 하나뿐인 문단에 SID·Study Item 표지만 있으면 Study Item 후보, WID·Work Item 표지만 있으면
    Work Item 후보다. 표지가 없거나 둘 다 있거나 LS 문단이면 후보로 보지 않는다.
    """
    si: set = set()
    wi: set = set()
    for line in lines:
        found = set(re.findall(r'RP-\d{5,6}', line))
        if len(found) != 1 or _LS_LABEL.search(line):
            continue
        rp = next(iter(found))
        is_si, is_wi = bool(_SI_LABEL.search(line)), bool(_WI_LABEL.search(line))
        if is_si and not is_wi:
            si.add(rp)
        elif is_wi and not is_si:
            wi.add(rp)
    return si, wi


def extract_rp_numbers(sections: dict, scope_text: str) -> dict:
    """
    TR 문서에서 RP-xxxxxx 패턴 추출 (Study Item / Work Item RP 번호)
    Spec §3.1 #7~#8: studyItemRpNumber, workItemRpNumber

    References 섹션 문단에서 표지로 후보를 모으고, 한 역할의 후보가 없으면 Scope·Introduction 문단에서
    모은다. 한 역할의 후보 번호가 정확히 하나일 때만 그 역할을 정하고, 둘 이상이면 어느 것이 이 TR 의
    것인지 알 수 없으므로 정하지 않는다. 같은 번호가 두 역할의 후보이면 둘 다 정하지 않는다. 표지 없는
    번호는 참고문헌에 몇 번째로 나왔든 역할을 말하지 않으므로 쓰지 않는다.

    Returns:
        dict with keys: studyItemRpNumber, workItemRpNumber (각각 str or None)
    """
    ref_lines = []
    scope_intro_lines = []
    for name, content in sections.items():
        if 'reference' in name.lower():
            ref_lines.extend(content)
        if ('scope' in name.lower() and name[0].isdigit()) or 'introduction' in name.lower():
            scope_intro_lines.extend(content)

    ref_si, ref_wi = _rp_candidates(ref_lines)
    intro_si, intro_wi = _rp_candidates(scope_intro_lines)
    si = ref_si or intro_si
    wi = ref_wi or intro_wi
    both = si & wi
    si, wi = si - both, wi - both
    return {
        "studyItemRpNumber": next(iter(si)) if len(si) == 1 else None,
        "workItemRpNumber": next(iter(wi)) if len(wi) == 1 else None,
    }


def extract_referenced_trs(sections: dict, own_tr_number: str, all_tr_numbers: set) -> list:
    """References entries cite the leading work identifier, not title mentions."""
    from tr_bibliographic_references import direct_tr_references
    return direct_tr_references(sections, all_tr_numbers - {own_tr_number})


def extract_target_release(sections: dict, scope_text: str, docx_path=None) -> str:
    """
    타겟 릴리스 추출

    REV 9 우선순위:
    1. Cover page '(Release N)' 패턴 (1차 출처, 가장 정확)
    2. Scope/Introduction 'Rel-XX' 패턴 (fallback)

    REV 9 이전: 2번만 사용 → 38.760-1 등 cover에만 명시된 케이스 누락
    """
    # 1순위: Cover page (REV 9)
    if docx_path is not None:
        cover_release = extract_release_from_cover(docx_path)
        if cover_release:
            return cover_release

    # 2순위: Scope/Intro
    text_to_search = scope_text or ""
    for name, content in sections.items():
        if 'introduction' in name.lower():
            text_to_search += ' ' + ' '.join(content[:5])

    match = re.search(r'Rel(?:ease)?[-\s]?(\d{2})', text_to_search, re.IGNORECASE)
    if match:
        return f"Rel-{match.group(1)}"

    return ""


def select_main_docx(tr_folder: Path) -> Path:
    """
    본문 DOCX 파일 선택 (Annex, TDoc 기고문 제외)
    우선순위:
    1. spec 번호(38xxx) 패턴이 파일명에 포함된 것 (본문)
    2. Annex/TDoc 제외 후 가장 짧은 파일명
    3. fallback: 첫 번째 파일

     수정: spec 번호 패턴 매칭 추가.
    ZIP에 TDoc 기고문(R1-xxx.docx)이 포함된 경우 잘못 선택되는 버그 방지.
    """
    # 폴더 나열 순서는 OS 에 따라 달라서, 아래 「가장 짧은 파일명」의 동률이 그 순서로 갈리지 않게 이름순으로 둔다.
    docx_files = sorted(f for f in tr_folder.iterdir()
                        if f.is_file() and f.suffix.lower() == ".docx")
    if not docx_files:
        return None
    # 표지(`… Cover page.docx`)도 이름에 spec 번호가 들어가 아래 모든 순위의 후보가 된다.
    # 본문 후보가 남으면 표지를 빼고 고른다(docx_pick).
    docx_files = docx_pick.prefer_body(docx_files)

    # 1순위: spec 번호(폴더명) 패턴 매칭
    spec_id = tr_folder.name.replace(".", "").replace("-", "").lower()
    spec_matched = [f for f in docx_files
                    if spec_id in f.name.replace("-", "").replace(".", "").lower()
                    and 'annex' not in f.name.lower()]
    # Redline 판(`_rm.`)은 이름순으로 정리판(`_cl.`) 뒤에 와서 마지막 판으로 잡힌다. 다른 후보가
    # 남을 때 빼고, 정리판이 있으면 그것을 고른다(Phase-9 discover_tr_files 와 같은 규칙).
    spec_matched = [f for f in spec_matched if "_rm." not in f.name.lower()] or spec_matched
    spec_matched = [f for f in spec_matched if "_cl." in f.name.lower()] or spec_matched
    if spec_matched:
        return sorted(spec_matched)[-1]  # 최신 버전

    # 2순위: Annex + TDoc(R1-/R2-/...) 제외, 가장 짧은 파일명
    main_files = [f for f in docx_files
                  if 'annex' not in f.name.lower()
                  and not any(f.name.startswith(p) for p in ['R1-','R2-','R3-','R4-','R5-'])]
    if main_files:
        return min(main_files, key=lambda x: len(x.name))

    # 3순위: Annex 제외만
    no_annex = [f for f in docx_files if 'annex' not in f.name.lower()]
    if no_annex:
        return min(no_annex, key=lambda x: len(x.name))

    # fallback
    return docx_files[0]


def parse_single_tr(tr_folder: Path, all_tr_numbers: set = None) -> dict:
    """
    단일 TR 폴더 파싱
    """
    docx_file = select_main_docx(tr_folder)
    if not docx_file:
        return None

    filename = docx_file.name

    try:
        doc = docx_text.open_document(docx_file)
    except Exception as e:
        print(f"  ❌ Error reading {filename}: {e}")
        return None

    # 메타데이터 추출
    tr_number = extract_tr_number_from_filename(filename)
    if not tr_number:
        tr_number = tr_folder.name  # 폴더명 사용

    tr_version = extract_tr_version_from_filename(filename)
    # REV 9: filename 매치 실패 시 cover page에서 trVersion 보강
    if tr_version in ("unknown", "0.0.0"):
        cover_ver = extract_version_from_cover(docx_file)
        if cover_ver:
            tr_version = cover_ver
    tr_status = infer_tr_status(tr_version)

    # 섹션 추출
    sections = extract_sections_by_heading(doc)

    # 파싱 결과 검증: 섹션 수가 너무 적으면 잘못된 파일 선택 가능성 경고
    if len(sections) < 3:
        print(f"  ⚠️ WARNING: {filename} 파싱 결과 섹션 {len(sections)}개 — "
              f"잘못된 파일이 선택되었을 수 있음. 폴더: {tr_folder}")

    scope = extract_scope(sections)
    conclusions = extract_conclusions(sections)
    title = extract_title(sections, doc, docx_file)
    target_release = extract_target_release(sections, scope, docx_file)
    rp_numbers = extract_rp_numbers(sections, scope)

    # TR 간 참조 추출 (TTL: referencesTR / referencedByTR)
    referenced_trs = extract_referenced_trs(
        sections, tr_number, all_tr_numbers or set()
    )

    result = {
        "trNumber": tr_number,
        "trVersion": tr_version,
        "trTitle": title,
        "trStatus": tr_status,
        "scope": scope,
        "conclusions": conclusions,
        "targetRelease": target_release,
        "studyItemRpNumber": rp_numbers.get("studyItemRpNumber"),
        "workItemRpNumber": rp_numbers.get("workItemRpNumber"),
        "referencesTR": referenced_trs,
        "sourceFile": filename,
        "sectionCount": len(sections),
        "paragraphCount": len(doc.paragraphs)
    }

    return result


def parse_all_trs() -> list:
    """
    모든 TR 폴더 파싱
    """
    results = []

    tr_folders = sorted([
        d for d in TR_INPUT_DIR.iterdir()
        if d.is_dir() and d.name.startswith('38.')
    ])

    if not tr_folders:
        raise ValueError("선택한 TR 입력 폴더가 없습니다")
    failed = []

    # 전체 TR 번호 집합 (참조 추출용)
    all_tr_numbers = {f.name for f in tr_folders}

    print(f"📂 Found {len(tr_folders)} TR folders")
    print("=" * 60)

    for tr_folder in tr_folders:
        print(f"  Parsing TR {tr_folder.name}...", end=" ")

        result = parse_single_tr(tr_folder, all_tr_numbers)
        if result:
            results.append(result)
            status_emoji = {
                "Draft": "📝",
                "Completed": "✅",
                "Living": "🔄",
                "Unknown": "❓"
            }.get(result["trStatus"], "❓")

            print(f"{status_emoji} {result['trStatus']} | "
                  f"Scope: {len(result['scope'])}c | "
                  f"Concl: {len(result['conclusions'])}c")
        else:
            print("❌ Failed")
            failed.append(tr_folder.name)

    if failed:
        raise ValueError(f"선택한 TR 파싱 실패: {failed}")
    return results


def generate_statistics(results: list) -> dict:
    """
    파싱 결과 통계 생성
    """
    stats = {
        "totalTRs": len(results),
        "byStatus": {},
        "withScope": 0,
        "withConclusions": 0,
        "withTitle": 0,
        "withRelease": 0,
        "withStudyItemRp": 0,
        "withWorkItemRp": 0,
        "withReferencesTR": 0,
        "totalTRReferences": 0
    }

    for r in results:
        # Status 별 카운트
        status = r["trStatus"]
        stats["byStatus"][status] = stats["byStatus"].get(status, 0) + 1

        # 필드 존재 여부
        if r["scope"]:
            stats["withScope"] += 1
        if r["conclusions"]:
            stats["withConclusions"] += 1
        if r["trTitle"]:
            stats["withTitle"] += 1
        if r["targetRelease"]:
            stats["withRelease"] += 1
        if r.get("studyItemRpNumber"):
            stats["withStudyItemRp"] += 1
        if r.get("workItemRpNumber"):
            stats["withWorkItemRp"] += 1
        if r.get("referencesTR"):
            stats["withReferencesTR"] += 1
            stats["totalTRReferences"] += len(r["referencesTR"])

    return stats


def main():
    print("=" * 60)
    print("Phase-5 Step-1: TR Document Parsing")
    print("=" * 60)
    print(f"Input: {TR_INPUT_DIR}")
    print(f"Output: {OUTPUT_DIR}")
    print()

    # 출력 디렉토리 생성
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # 파싱 실행
    results = parse_all_trs()

    # 통계 생성
    stats = generate_statistics(results)

    print()
    print("=" * 60)
    print("📊 Parsing Statistics")
    print("=" * 60)
    print(f"  Total TRs: {stats['totalTRs']}")
    print("  By Status:")
    for status, count in sorted(stats['byStatus'].items()):
        print(f"    - {status}: {count}")
    print(f"  With Scope: {stats['withScope']} ({stats['withScope']*100//stats['totalTRs']}%)")
    print(f"  With Conclusions: {stats['withConclusions']} ({stats['withConclusions']*100//stats['totalTRs']}%)")
    print(f"  With Title: {stats['withTitle']} ({stats['withTitle']*100//stats['totalTRs']}%)")
    print(f"  With Release: {stats['withRelease']} ({stats['withRelease']*100//stats['totalTRs']}%)")
    print(f"  With Study Item RP: {stats['withStudyItemRp']} ({stats['withStudyItemRp']*100//stats['totalTRs']}%)")
    print(f"  With Work Item RP: {stats['withWorkItemRp']} ({stats['withWorkItemRp']*100//stats['totalTRs']}%)")

    # 결과 저장
    output_file = OUTPUT_DIR / "tr_metadata.json"
    output_data = {
        "generatedAt": datetime.now().isoformat(),
        "statistics": stats,
        "technicalReports": results
    }

    write_json_atomic(output_file, output_data)

    print()
    print(f"✅ Results saved to: {output_file}")
    print(f"   Total: {len(results)} TRs parsed")


if __name__ == "__main__":
    main()
