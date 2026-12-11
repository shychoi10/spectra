#!/usr/bin/env python3
"""
RAN5 Phase-5 Step-1: TR 문서 파싱
입력: ontology/input/tsg/RAN/formal/TR/RAN5/{38.NNN}/*.docx (3개)
출력: ontology/output/tsg/RAN/formal/parsed_tr/RAN5/tr_documents.json

Spec: docs/common/process/spectra_operations_rulebook.md §3.1, §4.1.
Ontology: TRImpact는 근거 상태를 갖는 주장 기록이며 검증된 주장만 인과 대상으로 연결한다.
Cycle: 원래 매핑/후보 보존 → 출처검증 게이트 → 정식 인과관계.
배경: 절의 존재와 주제 대응만으로 완료 반영을 단정하지 않는다.
사용: 기존 CLI를 사용하며 검증된 주장과 명시적 후보를 함께 생성한다.
LLM 호출: 없음.
"""
import os
import re
import sys
import json
import csv
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from docx import Document

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.atomic_io import write_text_atomic  # noqa: E402

_IMPACT_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_IMPACT_COMMON) not in sys.path:
    sys.path.insert(0, str(_IMPACT_COMMON))
from tr_impact_evidence import assess_impacts, evidence_instance, write_study_assertions_document  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402 — 문단 읽기 규칙(변경 표시 · 틀 안의 글까지)
import docx_pick  # noqa: E402 — 표지 파일을 본문 후보에서 빼는 규칙
TR_INPUT_DIR = PROJECT_ROOT / "ontology" / "input" / "tsg" / "RAN" / "formal" / "TR" / "RAN5"
OUTPUT_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "parsed_tr" / "RAN5"
IMPACT_CSV = TR_INPUT_DIR / "tr_impact_mapping.csv"

RELEASE_MAP = {
    "a": ("10.0.0", "Rel-10"), "b": ("11.0.0", "Rel-11"),
    "c": ("12.0.0", "Rel-12"), "d": ("13.0.0", "Rel-13"),
    "e": ("14.0.0", "Rel-14"), "f": ("15.0.0", "Rel-15"),
    "g": ("16.0.0", "Rel-16"), "h": ("17.0.0", "Rel-17"),
    "i": ("18.0.0", "Rel-18"), "j": ("19.0.0", "Rel-19"),
}


def extract_tr_number(dir_name: str) -> str:
    if "." in dir_name:
        return dir_name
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
    """minor/patch가 0-9 또는 a-z인 3GPP 버전 코드를 읽는다."""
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
    """표지를 포함한 첫 n개 문단을 XML에서 읽는다."""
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
    """표지의 버전과 Release를 우선 출처로 읽는다."""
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


def infer_tr_status(version: str) -> str:
    major = int(version.split(".")[0])
    if major == 0:
        return "Draft"
    return "Completed"


def extract_heading1_sections(doc: Document) -> dict:
    sections = {}
    current_heading = None
    for p in doc.paragraphs:
        style = p.style.name if p.style else ""
        text = docx_text.final_text(p)
        if style == "Heading 1" and text:
            current_heading = text
            sections[current_heading] = []
        elif current_heading and text:
            if p.style and "toc" in p.style.name.lower():
                continue
            sections[current_heading].append(text)
    return sections


def extract_scope(sections: dict) -> str | None:
    for heading, paragraphs in sections.items():
        if re.match(r"^(\d+\s+)?scope$", heading, re.IGNORECASE):
            text = " ".join(paragraphs[:10])
            return text[:800] if text else None
    return None


def extract_conclusions(sections: dict) -> str | None:
    for heading, paragraphs in sections.items():
        if re.match(r"^(\d+\s+)?(conclusion|recommendation)", heading, re.IGNORECASE):
            text = " ".join(paragraphs[:10])
            return text[:800] if text else None
    return None


def extract_title_from_cover(doc: Document) -> str | None:
    """TR 커버 페이지 ZT 스타일 paragraph에서 Title 추출.

    RAN5 TR 구조:
    - ZT: "3rd Generation Partnership Project;"
    - ZT: "Technical Specification Group Radio Access Network;"
    - ZT: "NR;"
    - ZT: "실제 제목"
    - ZT: "(Release NN)"

    "3GPP", "Technical Specification Group", "NR;" 같은 보일러플레이트 제외.
    "(Release ..." 전까지 수집.
    """
    zt_paras = []
    for p in doc.paragraphs[:20]:
        style = p.style.name if p.style else ""
        text = docx_text.final_text(p)
        if style == "ZT" and text:
            zt_paras.append(text)

    if not zt_paras:
        return None

    # 보일러플레이트 필터
    BOILERPLATE = {
        "3rd Generation Partnership Project;",
        "Technical Specification Group Radio Access Network;",
        "NR;",
    }

    title_parts = []
    for t in zt_paras:
        if t in BOILERPLATE:
            continue
        if re.match(r"^\(Release\s+\d+\)$", t):
            break
        title_parts.append(t.rstrip(";").strip())

    if title_parts:
        return " ".join(title_parts).strip()
    return None


def extract_title(sections: dict, scope_text: str | None, tr_number: str, doc: Document = None) -> str:
    # 1차: ZT 커버 페이지 (RAN5 TR 표준 위치)
    if doc is not None:
        cover_title = extract_title_from_cover(doc)
        if cover_title and len(cover_title) > 10:
            return cover_title[:200]

    # 2차: Scope에서 "Study on/of ..." 패턴
    source = scope_text or ""
    m = re.search(r"(Study\s+(?:on|of)\s+.{10,120}?)(?:\.|,\s+covering|\s+\[)", source, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    m = re.search(r"technical report (?:for|on)\s+(?:the\s+)?(?:work item (?:on|of)\s+)?(.{10,120}?)(?:\.|,\s+covering|\s+\[|\s+The)", source, re.IGNORECASE)
    if m:
        return m.group(1).strip()

    # 3차: Scope 첫 문장 (fallback)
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
    """발표 자료와 표지를 구분하여 본문 DOCX를 선택한다."""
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
    files = [f for f in os.listdir(dir_path) if f.lower().endswith(".docx") and not f.startswith("~")]
    if not files:
        return None

    selected = select_main_docx_filename(dir_path, files)
    fpath = dir_path / selected
    tr_number = extract_tr_number(dir_name)
    # 1차: filename
    version, release = extract_version_and_release(selected)

    try:
        doc = docx_text.open_document(str(fpath))
    except Exception as e:
        print(f"  ERROR: {dir_name} — {e}")
        return None

    # 표지에 적힌 버전과 Release를 우선한다.
    cover_version, cover_release = extract_version_release_from_cover(fpath)
    if cover_version:
        version = cover_version
    if cover_release:
        release = cover_release

    status = infer_tr_status(version)

    sections = extract_heading1_sections(doc)
    scope = extract_scope(sections)
    conclusions = extract_conclusions(sections)
    title = extract_title(sections, scope, tr_number, doc)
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


def load_impact_mapping() -> list:
    """tr_impact_mapping.csv 파싱 → TRImpact 인스턴스 목록"""
    impacts = []
    if not IMPACT_CSV.exists():
        # 매핑 CSV 는 Phase-0 이 두는 입력이다. 없을 때 빈 목록으로 계속하면 기존 tr_impacts.json 이
        # 빈 배열로 덮이고 TRImpact 가 사라진 결과가 정상처럼 남으므로 여기서 멈춘다.
        raise SystemExit(f"TRImpact 매핑 CSV 없음: {IMPACT_CSV}")
    with open(IMPACT_CSV, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        seen_ids = set()
        for i, row in enumerate(reader):
            if None in row or any(value is None for value in row.values()):
                raise SystemExit(f"{IMPACT_CSV}: CSV 열 수 불일치 (행 {i + 2})")
            tr_number = row["trNumber"].strip()
            impact_type = row["impactType"].strip()
            impacts_spec = row["impactsSpec"].strip()
            impacts_section = row["impactsSection"].strip()
            description = row["impactDescription"].strip()

            if impacts_spec:
                tr_impact_id = f"{tr_number}-{impacts_spec}"
                if impacts_section:
                    tr_impact_id += f"-S{impacts_section}"
            else:
                tr_impact_id = f"{tr_number}-{impact_type}-{i}"
            if tr_impact_id in seen_ids:
                raise SystemExit(f"trImpactId 가 겹치는 행: {tr_impact_id}")
            seen_ids.add(tr_impact_id)

            impacts.append({
                "trImpactId": tr_impact_id,
                "trNumber": tr_number,
                "impactType": impact_type,
                "impactsSpec": impacts_spec or None,
                "impactsSection": impacts_section or None,
                "impactDescription": description or None,
            })
    assess_impacts(PROJECT_ROOT, "RAN5", impacts)
    return [evidence_instance(PROJECT_ROOT, "RAN5", row) for row in impacts]


def main():
    print("=" * 60)
    print("RAN5 Phase-5 Step-1: TR Document Parsing")
    print("=" * 60)

    dirs = sorted([
        d for d in os.listdir(TR_INPUT_DIR)
        if os.path.isdir(TR_INPUT_DIR / d) and d != ".gitkeep"
    ])
    print(f"TR directories: {len(dirs)}")

    all_tr_numbers = {extract_tr_number(d) for d in dirs}

    results = []
    errors = []
    for d in dirs:
        result = parse_single_tr(TR_INPUT_DIR / d, d, all_tr_numbers)
        if result:
            results.append(result)
            print(f"  ✓ {result['trNumber']} v{result['trVersion']} ({result['trStatus']})")
        else:
            errors.append(d)

    # 읽은 TR 이 0건이면 빈 목록을 쓰지 않는다. 빈 결과가 정상 산출처럼 기존 tr_documents.json 을
    # 덮어쓰므로 저장 전에 멈춘다(입력 디렉토리가 비었거나 모든 TR 파싱이 실패한 경우).
    if not results:
        raise SystemExit(f"TR 파싱 결과 0건 — 입력 {TR_INPUT_DIR} 확인. 기존 출력은 그대로 둔다")
    if errors:
        raise SystemExit(f"TR 파싱 실패 {len(errors)}/{len(dirs)}건: {errors}; 기존 전체 출력을 보존합니다")

    selected = {row["trNumber"] for row in results}
    impacts = [row for row in load_impact_mapping() if row["trNumber"] in selected]
    # Parsing and mapping evidence must succeed before any derived output changes.
    write_study_assertions_document(PROJECT_ROOT, "RAN5")

    status_dist = {}
    scope_count = sum(1 for r in results if r["scope"])
    concl_count = sum(1 for r in results if r["conclusions"])
    for r in results:
        status_dist[r["trStatus"]] = status_dist.get(r["trStatus"], 0) + 1
    ref_count = sum(len(r["referencesTR"]) for r in results)

    impact_dist = {}
    for imp in impacts:
        impact_dist[imp["impactType"]] = impact_dist.get(imp["impactType"], 0) + 1

    print(f"\nParsed: {len(results)} / {len(dirs)} TRs")
    print(f"Errors: {len(errors)}")
    print(f"Status: {status_dist}")
    print(f"Scope coverage: {scope_count}/{len(results)}")
    print(f"Conclusions coverage: {concl_count}/{len(results)}")
    print(f"TR References: {ref_count}")
    print(f"\nTRImpact: {len(impacts)} total")
    print(f"  Distribution: {impact_dist}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUTPUT_DIR / "tr_documents.json"
    write_text_atomic(out_path, json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\nSaved: {out_path}")

    impact_path = OUTPUT_DIR / "tr_impacts.json"
    write_text_atomic(impact_path, json.dumps(impacts, ensure_ascii=False, indent=2))
    print(f"Saved: {impact_path}")


if __name__ == "__main__":
    main()
