#!/usr/bin/env python3
"""
Phase-5 Step-1: RAN4 TR 문서 파싱
# step1_tr_parsing.md '추출 속성'(Spec Step 7 §6.1) — trNumber, trVersion, trTitle, trStatus, scope, conclusions 추출

입력: ontology/input/tsg/RAN/formal/TR/RAN4/{38.NNN[-XX[-YY]]}/*.docx
출력: ontology/output/tsg/RAN/formal/parsed_tr/RAN4/tr_documents.json
"""
import os, re, json, sys, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from docx import Document

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402 — 문단 읽기 규칙(변경 표시 · 틀 안의 글까지)
import docx_pick  # noqa: E402 — 표지 파일을 본문 후보에서 빼는 규칙
from tr_source_identity import resolution_for
TR_INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN4"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN4"

# Spec Step 7 §6.1 trVersion 행 — Release 코드 매핑 (TS 21.801)
RELEASE_MAP = {
    "a": ("10.0.0", "Rel-10"), "b": ("11.0.0", "Rel-11"),
    "c": ("12.0.0", "Rel-12"), "d": ("13.0.0", "Rel-13"),
    "e": ("14.0.0", "Rel-14"), "f": ("15.0.0", "Rel-15"),
    "g": ("16.0.0", "Rel-16"), "h": ("17.0.0", "Rel-17"),
    "i": ("18.0.0", "Rel-18"), "j": ("19.0.0", "Rel-19"),
}

# Spec §9.3 — Living TR 목록 (밴드 조합 지속 업데이트 TR)
LIVING_TRS = {
    "38.716-01-01", "38.716-02-00", "38.716-03-01", "38.716-03-02", "38.716-04-01",
    "38.717-01-01", "38.717-02-01", "38.717-03-01", "38.717-03-02",
    "38.717-04-01", "38.717-04-02", "38.717-05-01",
    "38.718-00-02", "38.718-01-01", "38.718-02-01", "38.718-03-01",
    "38.719-00-00", "38.719-01-01", "38.719-02-01", "38.719-03-01",
}


def extract_tr_number(dir_name: str) -> str:
    """Spec §4.2 — 폴더명에서 trNumber 추출.
    단일: '38.803' / 2단 멀티파트: '38.817-01' / 3단 멀티파트: '38.716-01-01'
    """
    # 폴더명이 이미 점(.)을 포함하면 그대로 사용
    if "." in dir_name:
        return dir_name
    # 점 없는 경우 (38803 → 38.803)
    m = re.match(r"(\d{2})(\d{3})(.*)", dir_name)
    if m:
        return f"{m.group(1)}.{m.group(2)}{m.group(3)}"
    return dir_name


def _hex_digit(c: str) -> int:
    """3GPP version code: '0'-'9'→0-9, 'a'-'z'→10-35."""
    if c.isdigit():
        return int(c)
    return ord(c.lower()) - ord('a') + 10


def extract_version_and_release(filename: str) -> tuple:
    """Spec Step 7 §6.1 · §6.2, step1_tr_parsing.md '추출 속성' — 파일명에서 trVersion, releaseName 추출.
    예: 38803-e40.docx → ('14.4.0', 'Rel-14')
        38817-02-fc0.docx → ('15.12.0', 'Rel-15') (REV 9 hex-aware)
    """
    # 3GPP 버전 코드: 한 글자(major) + 두 글자(minor/patch, 각 hex 0-9 a-z)
    m = re.search(r"-([a-z])([0-9a-z])([0-9a-z])\.docx$", filename, re.IGNORECASE)
    if not m:
        return ("0.0.0", "Unknown")
    code = m.group(1).lower()
    minor = _hex_digit(m.group(2))
    patch = _hex_digit(m.group(3))
    if code in RELEASE_MAP:
        base_ver, rel_name = RELEASE_MAP[code]
        major = int(base_ver.split(".")[0])
        return (f"{major}.{minor}.{patch}", rel_name)
    return ("0.0.0", "Unknown")


def _read_cover_paragraphs(docx_path, n: int = 30) -> list:
    """docx의 cover page 포함 첫 n개 paragraph 텍스트 추출 (XML 직접).

    python-docx의 doc.paragraphs는 cover page를 누락하는 경우가 있어
    zipfile + ElementTree로 직접 추출하는 게 더 신뢰성 높음.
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
    """Cover page에서 trVersion + Release 추출 (REV 9 신규, 1차 출처).

    Patterns:
      Line 0: '3GPP TR XX.YYY[-NN[-NN]] VN.x.y (YYYY-MM)' → trVersion
      Cover ~6: '(Release N)' → 'Rel-N'

    Returns: (version_or_None, release_or_None)

    파일명 패턴이 없는 Skeleton/CR 명명(예: 'R4-2520725 Skeleton of 3GPP TR 38.763.docx')도
    cover에 정확한 정보가 있어 표지 우선 추출이 가장 robust.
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


def infer_tr_status(tr_number: str, version: str) -> str:
    """Spec §9.3 — trStatus 추론.
    v0.x.x → Draft / Living TR set → Living / else → Completed
    """
    major = int(version.split(".")[0])
    if major == 0:
        return "Draft"
    if tr_number in LIVING_TRS:
        return "Living"
    return "Completed"


def extract_heading1_sections(doc: Document) -> dict:
    """Heading 1 기반 섹션 추출 → {heading_text: [paragraphs]}"""
    sections = {}
    current_heading = None
    for p in doc.paragraphs:
        style = p.style.name if p.style else ""
        text = docx_text.final_text(p)
        if style == "Heading 1" and text:
            current_heading = text
            sections[current_heading] = []
        elif current_heading and text:
            # TOC 항목 제외
            if p.style and "toc" in p.style.name.lower():
                continue
            sections[current_heading].append(text)
    return sections


def extract_scope(sections: dict) -> str | None:
    """step1_tr_parsing.md '추출 속성' — Scope 섹션 추출 (최대 800자)"""
    for heading, paragraphs in sections.items():
        if re.match(r"^(\d+\s+)?scope$", heading, re.IGNORECASE):
            text = " ".join(paragraphs[:10])
            return text[:800] if text else None
    return None


def extract_conclusions(sections: dict) -> str | None:
    """step1_tr_parsing.md '추출 속성' — Conclusions/Recommendations 섹션 추출 (최대 800자)"""
    for heading, paragraphs in sections.items():
        if re.match(r"^(\d+\s+)?(conclusion|recommendation)", heading, re.IGNORECASE):
            text = " ".join(paragraphs[:10])
            return text[:800] if text else None
    return None


def extract_title_from_cover(docx_path, n: int = 15) -> str | None:
    """Cover page에서 canonical TR title 추출 (zipfile+ET, REV 9.2c).

    표지 4 패턴 모두 처리:
      A. 'TSG;' / '<TITLE>' / '(Release N)'                (가장 흔함)
      B. 'TSG;' / '<TITLE>' / 'The present document...'    ((Release) 줄 없음)
      C. 'TSG;' / '<TITLE> (Release N)' / 'The present...' (Release 임베드)
      D. '<TITLE>' / '(Release N)' / 'The present...'      (TSG line 자체 부재)

    알고리즘: metadata marker (3GPP TR / Technical Report / 3rd Gen / TSG /
    System context like "Evolved Universal..." / "NR;") 모두 skip,
    STOP marker (The present document / (Release N) 단독 / 3GPP boilerplate)
    까지 남은 line을 title로 수집. 임베드 (Release N) / trailing ';' rstrip.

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


def extract_title(sections: dict, scope_text: str | None, tr_number: str, docx_path=None) -> str:
    """TR 제목 추출 — REV 9.2: cover-page tier 0 추가.
    0. Cover page 표지 (canonical, zipfile+ET)
    1. Scope에서 "Study on/of..." 또는 "Technical Report for..." 패턴
    2. Foreword에서 제목
    3. TR 번호 기반 기본 제목
    """
    # 0순위: Cover page (REV 9.2)
    if docx_path is not None:
        cover_title = extract_title_from_cover(docx_path)
        if cover_title:
            return cover_title
    source = scope_text or ""
    # Pattern 1: "Study on/of ..."
    m = re.search(r"(Study\s+(?:on|of)\s+.{10,120}?)(?:\.|,\s+covering|\s+\[)", source, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # Pattern 2: "technical report for ..."
    m = re.search(r"technical report (?:for|on)\s+(?:the\s+)?(?:work item (?:on|of)\s+)?(.{10,120}?)(?:\.|,\s+covering|\s+\[|\s+The)", source, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # Pattern 3: 첫 문장 사용
    if source:
        first = source.split(".")[0]
        if len(first) > 20:
            return first[:120].strip()
    return f"3GPP TR {tr_number}"


_SI_LABEL = re.compile(r"\bSID\b|[Ss]tudy\s+[Ii]tem")
_WI_LABEL = re.compile(r"\bWID\b|[Ww]ork\s+[Ii]tem")
_LS_LABEL = re.compile(r"\bLS\b|[Ll]iaison")


def extract_rp_numbers(scope_text: str | None, doc=None) -> tuple:
    """Spec Step 7 §6.1 · Appendix A [P5-V07] — RP 번호 추출 (Study Item / Work Item)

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


def extract_tr_references(sections: dict, all_tr_numbers: set) -> list:
    """References entries cite the leading work identifier, not title mentions."""
    from tr_bibliographic_references import direct_tr_references
    return direct_tr_references(sections, all_tr_numbers)


def select_main_docx_filename(dir_path: Path, files: list) -> str:
    """REV 9: 본문 docx 선택 (Presentation/cover-page-only 회피).

    1순위: cover line 0이 '3GPP TR XX.YYY VN.x.y' 매치
    표지 파일(docx_pick)은 본문 후보가 남으면 순위를 매기기 전에 뺀다.
    2순위: 'presentation' / 표지 제외 후 가장 짧은 파일명
    """
    if not files:
        return None
    # 넘겨받은 순서는 os.listdir 순서라 OS 에 따라 달라서, 그대로 훑으면 표지가 같은 두 파일 가운데
    # 어느 쪽이 잡힐지 정해지지 않는다. 본문 후보를 앞에 세운다: Redline 판(`_rm.`)과 Annex 파일은 뒤로,
    # 정리판(`_cl.`)은 앞으로, 그 안에서는 이름 역순(최신 판 먼저). Phase-9 discover_tr_files 의 본문 규칙과 같다.
    files = sorted(files, reverse=True)
    files.sort(key=lambda n: ("_rm." in n.lower(), "annex" in n.lower(), "_cl." not in n.lower()))
    # 표지(`… Cover page.docx`)도 이름에 spec 번호가 들어가 후보에 섞인다. 본문 후보가 남으면
    # 표지를 빼고 고른다(docx_pick).
    files = docx_pick.prefer_body(files)
    for fname in files:
        fpath = dir_path / fname
        for text in _read_cover_paragraphs(fpath, 5):
            if re.match(r"^3GPP\s+TR\s+\d{2}\.\d{3}(?:-\d+)*\s*V\d+\.\d+\.\d+", text):
                return fname
            break
    main = [f for f in files
            if 'presentation' not in f.lower()
            and not docx_pick.is_cover(f)]
    if main:
        return min(main, key=len)
    return files[0]


def parse_single_tr(dir_path: Path, dir_name: str, all_tr_numbers: set) -> dict | None:
    """단일 TR 디렉토리 파싱"""
    files = [f for f in os.listdir(dir_path) if f.lower().endswith(".docx") and not f.startswith("~")]
    if not files:
        return None

    selected = select_main_docx_filename(dir_path, files)
    fpath = dir_path / selected
    tr_number = extract_tr_number(dir_name)
    # 1차 시도: 파일명 기반
    version, release = extract_version_and_release(selected)

    try:
        doc = docx_text.open_document(str(fpath))
    except Exception as e:
        print(f"  ERROR: {dir_name} — {e}")
        return None

    # REV 9: Cover page 우선 출처 적용 (filename 누락 보강)
    cover_version, cover_release = extract_version_release_from_cover(fpath)
    if cover_version:
        version = cover_version  # cover가 더 정확 (V15.12.0 등)
    if cover_release:
        release = cover_release

    status = infer_tr_status(tr_number, version)

    sections = extract_heading1_sections(doc)
    scope = extract_scope(sections)
    conclusions = extract_conclusions(sections)
    title = extract_title(sections, scope, tr_number, fpath)
    identity_resolution = resolution_for(PROJECT_ROOT, 'RAN4', tr_number, fpath)
    if identity_resolution:
        title = identity_resolution['canonicalTitle']
    si_rp, wi_rp = extract_rp_numbers(scope, doc=doc)
    tr_refs = extract_tr_references(sections, all_tr_numbers)

    return {
        "trNumber": tr_number,
        "trVersion": version,
        "trTitle": title,
        "trStatus": status,
        "scope": scope,
        "conclusions": conclusions,
        "studyItemRpNumber": si_rp,
        "workItemRpNumber": wi_rp,
        "targetRelease": release,
        "referencesTR": tr_refs,
        "_sourceFile": selected,
    }


def main():
    print("=" * 60)
    print("RAN4 Phase-5 Step-1: TR Document Parsing")
    print("=" * 60)

    # 모든 TR 디렉토리 수집
    dirs = sorted([
        d for d in os.listdir(TR_INPUT_DIR)
        if os.path.isdir(TR_INPUT_DIR / d) and d != ".gitkeep"
    ])
    print(f"TR directories: {len(dirs)}")

    # 전체 TR 번호 집합 (참조 매칭용)
    all_tr_numbers = {extract_tr_number(d) for d in dirs}

    results = []
    errors = []
    for d in dirs:
        result = parse_single_tr(TR_INPUT_DIR / d, d, all_tr_numbers)
        if result:
            results.append(result)
        else:
            errors.append(d)

    if errors or not results:
        raise SystemExit(f"TR parsing incomplete: {len(results)}/{len(dirs)}, failed={errors}")

    # 통계
    status_dist = {}
    scope_count = sum(1 for r in results if r["scope"])
    concl_count = sum(1 for r in results if r["conclusions"])
    for r in results:
        status_dist[r["trStatus"]] = status_dist.get(r["trStatus"], 0) + 1
    ref_count = sum(len(r["referencesTR"]) for r in results)

    print(f"\nParsed: {len(results)} / {len(dirs)} TRs")
    print(f"Errors: {len(errors)} ({errors[:5]})")
    print(f"Status: {status_dist}")
    print(f"Scope: {scope_count}/{len(results)} ({scope_count*100//len(results)}%)")
    print(f"Conclusions: {concl_count}/{len(results)} ({concl_count*100//len(results)}%)")
    print(f"TR References: {ref_count} total")

    # 저장
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUT_DIR / "tr_documents.json"
    write_text_atomic(out_path, json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\nSaved: {out_path}")


if __name__ == "__main__":
    main()
