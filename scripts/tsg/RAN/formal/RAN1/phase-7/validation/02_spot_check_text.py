#!/usr/bin/env python3
"""
Phase-7 검증: 본문 텍스트 Spot-Check

파서 출력(chunks.json)과 원본 DOCX를 **독립적으로** 대조하여
텍스트 추출 정확성을 검증한다.

독립 추출과 공통 전처리:
  기준 텍스트는 파서의 문단 읽기 함수 대신 XML의 텍스트 노드를 문서 순서대로 순회해 만든다.
  삭제된 내용·그림·필드 명령 아래의 노드는 제외하고, 본문·표·캡션의 수식을 포함한다.
  python-docx의 Paragraph.text·_Cell.text에 의존하지 않아 변경 표시·smartTag·sdt 내부도 확인한다.
  다음 공통 처리는 파서와 동일하게 적용하되, 문단 내부의 텍스트 순회는 독립적으로 수행한다.
  - 글상자 선택은 docx_text.box_text를 사용한다. AlternateContent는 한 번만 읽고 삭제된 글상자와
    도형 그룹·캔버스의 라벨은 제외한다. 선택된 글상자 내부는 이 검증기의 _reference_text로 읽는다.
  - Symbol 등의 글꼴은 symbol_fonts 대응표로 실제 표시 문자로 변환한다.
  - OMML은 m:t의 문자 순서를 확인한다. 파서의 수식 선형 표기와 비교할 때는 영숫자 문자열도 사용한다.
  - 수식 개체와 수식 그림에는 open_document의 OLE 전처리가 추가한 EQUATION_TEXT를 사용한다.
    이 검사는 해당 텍스트의 본문 내 위치를 확인하며, OLE 판독 자체의 정확성은 ole_equation이 담당한다.

표본은 문서별로 대조하고 열린 DOCX는 한 개만 재사용한다. 표·그림 캡션도 본문과 같은 수식 정책을
따르므로, 캡션 수식의 생략이 원문 손실로 잘못 보고되지 않게 한다.

샘플링: 40건 (Giant split, Table, 소형, 중형, 대형, Spec별 커버리지)

사용법:
    python3 02_spot_check_text.py [--seed 42]
"""

import json
import sys
import re
import random
import difflib
from pathlib import Path
from datetime import datetime

from docx.oxml.ns import qn

# =============================================================================
# 설정
# =============================================================================

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common import axis
from common.atomic_io import write_json_atomic  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"))
import docx_text  # noqa: E402
import symbol_fonts  # noqa: E402 — 기호 글꼴 대응표
CHUNKS_BASE = PROJECT_ROOT / "vectordb" / "parsed" / "ts" / "RAN1"
OUTPUT_PATH = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "formal" / "RAN1" / "phase-7" / "spot_check_results.json"

# 대조할 원문은 청크 파일이 적어 둔 출처(`sourceFiles`)다. 대상 spec 을 따로 적어 두면 파서의 목록과
# 갈리고, 원문을 따로 찾으면 청크를 만든 판과 다른 판을 견줄 수 있다.

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

# Heading style → level (파서와 동일 매핑이지만 검증 독립성을 위해 별도 선언)
HEADING_LEVEL_MAP = {
    "Heading 1": 1, "Heading 2": 2, "Heading 3": 3,
    "Heading 4": 4, "Heading 5": 5,
    "H6": 6, "Heading 6": 6,
    "Heading 8": 1, "Heading 9": 1,
}

OMML_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"

ANNEX_HEADING_RE = re.compile(r'^Annex\s+([A-Z])\s*:?\s*(?:\([^)]*\))?\s*:?\s*(.*)')


# =============================================================================
# 독립 추출: DOCX XML의 문단·표 대조
# =============================================================================

def _parse_heading_number(text: str, style: str) -> str:
    """Heading 텍스트에서 섹션 번호 추출."""
    text = text.strip()

    # 부속서 스타일에는 부속서 머리 말고도 하위 절(`A.1\tTitle`)이 적힌다. 머리 꼴이 아니면 아래 일반 규칙으로 읽는다.
    if style in ("Heading 8", "Heading 9"):
        m = ANNEX_HEADING_RE.match(text)
        if m:
            return m.group(1)

    if '\t' in text:
        # 부록 하위 절은 `A.1:\tTitle` 처럼 번호 뒤에 쌍점을 붙이기도 한다(38.306 A.1 · A.3).
        return text.split('\t', 1)[0].strip().rstrip(':')

    m = re.match(r'^(\d+(?:\.\d+)*[a-zA-Z]?)\s', text)
    if m:
        return m.group(1)

    m = re.match(r'^([A-Z](?:\.\d+)*)\s', text)
    if m:
        return m.group(1)

    return ""


def _para_has_omml(para) -> bool:
    """paragraph XML에 m:oMath 또는 m:oMathPara가 있는지 확인."""
    elem = para._element
    if elem.findall(qn('m:oMath')) or elem.findall(qn('m:oMathPara')):
        return True
    return False


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{%s}" % OMML_NS
_MC_ALT = "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"
#: 이 아래의 글은 확정본 문단 글이 아니다.
_EXCLUDED_ANCESTORS = {
    _W + "del", _W + "moveFrom", _W + "drawing", _W + "pict", _W + "object",
    _W + "instrText", _W + "delInstrText", _MC_ALT,
}
#: 읽은 수식 글(`docx_text.EQUATION_TEXT`)을 다는 자리 — 수식 개체와 수식 그림 단위.
_EQUATION_HOLDERS = (_W + "object", _W + "drawing", _W + "pict")
_GLYPHS = {_W + "tab": "\t", _W + "ptab": "\t", _W + "br": "\n", _W + "cr": "\n",
           _W + "noBreakHyphen": "-"}


def _excluded(node, p_elem, excluded=_EXCLUDED_ANCESTORS) -> bool:
    anc = node.getparent()
    while anc is not None and anc is not p_elem:
        if anc.tag in excluded:
            return True
        anc = anc.getparent()
    return False


def _reference_text(p_elem) -> str:
    """문단의 텍스트·수식·기호와 탭·줄바꿈을 XML 순서대로 반환한다.

    삭제 표시·그림·필드 명령 내부의 텍스트는 제외한다. 수식 개체와 수식 그림은
    OLE 전처리의 EQUATION_TEXT를 해당 위치에 넣는다. Symbol 등의 기호 글꼴은
    글꼴 대응표로 변환하며, 캡션에도 같은 규칙을 적용한다.
    """
    out = []
    for node in p_elem.iter(_W + "t", _M + "t", _W + "sym", *_EQUATION_HOLDERS, *_GLYPHS):
        if _excluded(node, p_elem):
            continue
        if node.tag in _EQUATION_HOLDERS:
            out.append(" " + (node.get(docx_text.EQUATION_TEXT) or "") + " ")
        elif node.tag == _W + "sym":
            out.append(symbol_fonts.sym_text(node))
        elif node.tag in (_W + "t", _M + "t"):
            text = node.text or ""
            read = symbol_fonts.run_reader(node.getparent()) if text else None
            out.append(read(text) if read else text)
        else:
            out.append(_GLYPHS[node.tag])
    return "".join(out).strip()


def _reference_box(p_elem) -> str:
    """문단에 연결된 부동 글상자의 기준 글. 어느 글상자를 읽는가는 파서와 같은 `docx_text.box_text` 가
    정하고, 글상자 안 문단의 글은 `_reference_text` 로 읽는다."""
    return docx_text.box_text(p_elem, read=_reference_text)


def _reference_boxed(p_elem) -> str:
    """본문 · 표 칸 문단 기준 글 — 문단 글 다음 줄에 그 문단의 글상자 글(파서의 `_chunk_boxed` 와 같은 자리)."""
    own, box = _reference_text(p_elem), _reference_box(p_elem)
    return f"{own}\n{box}" if own and box else (own or box)


def _box_has_math(p_elem) -> bool:
    """문단에 연결된 글상자 안 문단에 수식이 있는가."""
    return any(_para_has_math(q) for box in p_elem.iter(_W + "txbxContent") for q in box.iter(_W + "p"))


def _para_has_math(p_elem) -> bool:
    """문단에 수식(`m:oMath`) 또는 수식 개체 · 수식 그림 단위의 읽은 글이 있는가."""
    return (next(p_elem.iter(_M + "oMath"), None) is not None
            or any(o.get(docx_text.EQUATION_TEXT) for o in p_elem.iter(*_EQUATION_HOLDERS)))


_BLOCK_WRAPPERS = {_W + "sdt", _W + "sdtContent", _W + "customXml"}


def _body_blocks(container):
    """본문 단락·표를 문서 순서대로 낸다. 주 파서처럼 sdt·customXml 래퍼 안으로도 내려간다."""
    for child in container:
        if child.tag in (_W + "p", _W + "tbl"):
            yield child
        elif child.tag in _BLOCK_WRAPPERS:
            yield from _body_blocks(child)


def _extract_cell_text_xml(tc_element) -> str:
    """셀(`w:tc`) 기준 글 — 문단마다 `_reference_boxed`(글상자 글은 칸 안 다음 줄), 빈 문단은 뺀다.

    칸 안 블록 래퍼(sdt · customXml) 속 문단과 칸 안 중첩 표도 칸 글이다. 중첩 표는
    칸을 ` | ` 로, 행을 ` ; ` 로 잇는다. 파서의 `docx_text` 를 쓰지 않고 따로 순회한다.
    """
    parts = []

    def walk(container):
        for child in container:
            if child.tag == _W + "p":
                parts.append(_reference_boxed(child))
            elif child.tag == _W + "tbl":
                rows = []
                for tr in child.findall(_W + "tr"):
                    cells = [c for c in (_extract_cell_text_xml(tc) for tc in tr.findall(_W + "tc")) if c]
                    if cells:
                        rows.append(" | ".join(cells))
                parts.append(" ; ".join(rows))
            elif child.tag in _BLOCK_WRAPPERS:
                walk(child)

    walk(tc_element)
    return ' '.join(t for t in parts if t).strip()


def extract_section_text_independent(docx_path: Path, spec_number: str,
                                      target_section_number: str, *, document=None) -> dict:
    """섹션 텍스트를 파서와 독립으로 추출(`_reference_text`).

    Returns:
        {
            "text": str,              # 전체 텍스트 (수식은 수식 글 노드 · 수식 개체 글)
            "omml_para_count": int,   # OMML 포함 paragraph 수
            "has_math": bool,         # 문단 · 표에 수식(`m:oMath`) 또는 수식 개체 글이 있는가
            "total_para_count": int,  # 전체 paragraph 수
            "table_count": int,       # 섹션 내 테이블 수
        }

    """
    # 실행 중 재사용할 원문이 주어지면 같은 DOCX를 다시 열지 않는다.
    doc = document if document is not None else docx_text.open_document(str(docx_path))

    body = doc.element.body
    target_sec_id = f"{spec_number}-{target_section_number}"

    found = False
    target_level = None
    paragraphs_text = []
    omml_count = 0
    has_math = False
    total_paras = 0
    table_count = 0
    in_foreword = False

    for child in _body_blocks(body):
        tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag

        if tag == 'p':
            from docx.text.paragraph import Paragraph as DocxParagraph
            para = DocxParagraph(child, doc)
            style_name = para.style.name if para.style else ""
            text = _reference_text(child)

            # 스타일이 아니라 문단 자신이 개요 수준을 선언한 제목(38.104 A.14 · 38.509 A.1 같은 직접 서식 제목).
            ol = child.find(f"{{{W}}}pPr/{{{W}}}outlineLvl")
            direct = (style_name not in HEADING_LEVEL_MAP and ol is not None
                      and (ol.get(f"{{{W}}}val") or "").isdigit() and int(ol.get(f"{{{W}}}val")) < 9)

            if style_name in HEADING_LEVEL_MAP or direct:
                if not text:
                    continue

                if not _parse_heading_number(text, style_name):
                    if "foreword" in text.lower():
                        in_foreword = True
                    continue

                in_foreword = False
                level = int(ol.get(f"{{{W}}}val")) + 1 if direct else HEADING_LEVEL_MAP[style_name]
                sec_num = _parse_heading_number(text, style_name)

                if found:
                    # 다음 동급/상위 Heading → 섹션 종료
                    if level <= target_level:
                        break
                    # 하위 Heading → 파서에서 별도 SectionChunk로 분리됨
                    break

                sec_id = f"{spec_number}-{sec_num}"
                if sec_id == target_sec_id:
                    found = True
                    target_level = level
                    # 절 제목 문단에 연결된 글상자 글은 파서가 그 절 본문 첫머리에 넣는다(`_put_box`).
                    box = _reference_box(child)
                    if box:
                        has_math = has_math or _box_has_math(child)
                        paragraphs_text.append(box)
                        total_paras += 1
                    continue

            elif found and not in_foreword:
                if style_name in ("TH", "TF"):
                    # 검색 본문과 같이 캡션의 수식 글을 읽고 연결된 글상자는 다음 블록에 넣는다.
                    caption, box = _reference_text(child), _reference_box(child)
                    has_math = has_math or _para_has_math(child) or _box_has_math(child)
                    if _para_has_omml(para):
                        omml_count += 1
                    for piece in (caption, box):
                        if piece:
                            paragraphs_text.append(piece)
                            total_paras += 1
                else:
                    # 모든 paragraph를 포함 (OMML 여부 무관). 글상자 글은 문단 글 다음 줄(파서의 `_chunk_boxed`)
                    has_math = has_math or _para_has_math(child)
                    text = _reference_boxed(child)
                    if text:
                        paragraphs_text.append(text)
                        total_paras += 1
                        if _para_has_omml(para):
                            omml_count += 1

        elif tag == 'tbl' and found:
            from docx.table import Table as DocxTable
            tbl = DocxTable(child, doc)
            table_count += 1
            has_math = has_math or any(_para_has_math(p) for p in child.iter(_W + "p"))
            rows_text = []
            for row in tbl.rows:
                # merged cell 중복 제거: cell._tc의 id로 per-row dedup
                seen_tcs = set()
                cells_text = []
                for cell in row.cells:
                    tc_id = id(cell._tc)
                    if tc_id in seen_tcs:
                        continue
                    seen_tcs.add(tc_id)
                    cell_text = _extract_cell_text_xml(cell._tc)
                    if cell_text:
                        cells_text.append(cell_text)
                if cells_text:
                    rows_text.append(" | ".join(cells_text))
            if rows_text:
                table_text = "\n".join(rows_text)
                paragraphs_text.append(table_text)
    return {
        "text": "\n".join(paragraphs_text),
        "omml_para_count": omml_count,
        "total_para_count": total_paras + table_count,
        "table_count": table_count,
        "has_math": has_math,
        "found": found,
    }


# =============================================================================
# 비교 로직
# =============================================================================

def normalize_text(text: str) -> str:
    """Whitespace 정규화."""
    return re.sub(r'\s+', ' ', text).strip()


def skeleton(text: str) -> str:
    """영숫자만 남겨 수식 선형 표기와 원문 텍스트 노드의 문자 순서를 비교한다."""
    return "".join(ch for ch in text if ch.isalnum())


def compare_texts(chunk_text: str, ref_text: str,
                  omml_ratio: float = 0.0,
                  table_ratio: float = 0.0,
                  has_math: bool = False) -> dict:
    """두 텍스트를 비교하여 결과 반환.

    omml_ratio: 전체 paragraph 대비 OMML 포함 비율 (0~1).
    table_ratio: 전체 paragraph 대비 테이블 비율 (0~1).
    has_math: 섹션에 수식이 있으면 뼈대(`skeleton`)끼리도 견준다 — 파서의 선형 표기와 기준 글의 수식 글 노드는
    글자 · 숫자의 차례만 같다.

    주의: `SequenceMatcher` 는 `autojunk=False` 로 쓴다. 기본값은 비교 대상이 200자 이상일 때 1%를 넘게 나오는
    글자(빈칸 · `e` 같은)를 군더더기로 빼고 일치 구간을 찾아서, 긴 섹션에서는 거의 같은 두 글의 비율이 크게
    떨어진다. 38.212-5.3.1.1 은 청크 2,264자 · 기준 2,282자로 사실상 같은 글인데 기본값으로는 0.262(FAIL),
    `autojunk=False` 로는 0.996 이었다.

    OMML/테이블 비율이 높으면 임계값을 낮춰서 false fail 방지.
    - 파서와 검증기의 테이블 처리 차이: 셀 안 문단을 잇는 구분자와 행 · 셀 구분자가 다르다.
    """
    norm_chunk = normalize_text(chunk_text)
    norm_ref = normalize_text(ref_text)

    if not norm_ref and not norm_chunk:
        return {"ratio": 1.0, "verdict": "PASS", "detail": "Both empty"}

    if not norm_ref:
        return {"ratio": 0.0, "verdict": "FAIL", "detail": "Reference empty but chunk has text"}

    if not norm_chunk:
        return {"ratio": 0.0, "verdict": "FAIL", "detail": "Chunk empty but reference has text"}

    ratio = difflib.SequenceMatcher(None, norm_chunk, norm_ref, autojunk=False).ratio()

    # 테이블 비중 높은 섹션: whitespace-stripped 비교 추가
    # 파서와 검증기의 셀 · 행 구분자 차이 보상
    # threshold를 낮추는 것이 아니라 비교 방법을 정교화 → 검증 엄밀성 유지
    if table_ratio > 0.2:
        stripped_chunk = re.sub(r'\s+', '', norm_chunk)
        stripped_ref = re.sub(r'\s+', '', norm_ref)
        if stripped_chunk and stripped_ref:
            ws_ratio = difflib.SequenceMatcher(None, stripped_chunk, stripped_ref, autojunk=False).ratio()
            ratio = max(ratio, ws_ratio)

    if has_math:
        bone_chunk, bone_ref = skeleton(norm_chunk), skeleton(norm_ref)
        if bone_chunk and bone_ref:
            ratio = max(ratio, difflib.SequenceMatcher(None, bone_chunk, bone_ref, autojunk=False).ratio())

    # OMML + 테이블 비율에 따른 동적 임계값
    # 기본: PASS>=0.95, WARN>=0.80
    # OMML 50%: PASS>=0.85, WARN>=0.70
    # 테이블 50%: PASS>=0.80, WARN>=0.60
    # 둘 다 높으면 누적 완화
    adjustment = omml_ratio * 0.20 + table_ratio * 0.30
    pass_threshold = max(0.35, 0.95 - adjustment)
    warn_threshold = max(0.25, 0.80 - adjustment)

    if ratio >= pass_threshold:
        verdict = "PASS"
    elif ratio >= warn_threshold:
        verdict = "WARN"
    else:
        verdict = "FAIL"

    # 차이점 요약
    detail = ""
    if verdict != "PASS":
        if norm_chunk[:100] != norm_ref[:100]:
            detail = f"START differs (ratio={ratio:.3f})"
        elif norm_chunk[-100:] != norm_ref[-100:]:
            detail = f"END differs (ratio={ratio:.3f})"
        else:
            detail = f"MIDDLE differs (ratio={ratio:.3f})"

    return {"ratio": ratio, "verdict": verdict, "detail": detail,
            "pass_threshold": pass_threshold}


# =============================================================================
# 샘플링
# =============================================================================

def load_all_chunks() -> list[dict]:
    """모든 chunks.json에서 청크 로드."""
    all_chunks = []
    for spec_dir in sorted(CHUNKS_BASE.iterdir()):
        if not spec_dir.is_dir():
            continue
        chunks_file = spec_dir / "chunks.json"
        if not chunks_file.exists():
            continue
        with open(chunks_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # Phase-7 01 과 Phase-11 ts_vdb 가 같은 `save_chunks` 로 쓴다(specNumber · release · sourceFiles · chunks).
        chunks, spec_number = data["chunks"], data["specNumber"]
        for chunk in chunks:
            chunk["specNumber"] = spec_number
            all_chunks.append(chunk)
    return all_chunks


def select_samples(chunks: list[dict], seed: int = 42) -> list[dict]:
    """카테고리별 샘플링 (40건)."""
    rng = random.Random(seed)
    samples = []
    used_ids = set()

    def pick(candidates, n, label):
        rng.shuffle(candidates)
        count = 0
        for c in candidates:
            if c["chunkId"] not in used_ids and count < n:
                c["_sample_category"] = label
                samples.append(c)
                used_ids.add(c["chunkId"])
                count += 1

    # 1) Giant section split chunks (totalChunks > 1): 첫/마지막
    giant_chunks = [c for c in chunks if c["totalChunks"] > 1]
    giant_first = [c for c in giant_chunks if c["chunkIndex"] == 1]
    giant_last = [c for c in giant_chunks
                  if c["chunkIndex"] == c["totalChunks"]]
    pick(giant_first, 3, "giant_first")
    pick(giant_last, 3, "giant_last")

    # 2) Table 포함 섹션: 텍스트에 " | " 포함
    table_chunks = [c for c in chunks
                    if " | " in c.get("text", "") and c["totalChunks"] == 1]
    pick(table_chunks, 6, "table_section")

    # 3) 소형 (0-100 tokens)
    small = [c for c in chunks
             if c.get("tokenCount", 0) <= 100 and c["totalChunks"] == 1]
    pick(small, 6, "small_0_100")

    # 4) 중형 (500-2K tokens)
    medium = [c for c in chunks
              if 500 <= c.get("tokenCount", 0) <= 2000 and c["totalChunks"] == 1]
    pick(medium, 6, "medium_500_2k")

    # 5) 대형 (2K-10K tokens)
    large = [c for c in chunks
             if 2000 < c.get("tokenCount", 0) <= 10000 and c["totalChunks"] == 1]
    pick(large, 6, "large_2k_10k")

    # 6) Spec별 커버리지: 아직 없는 spec에서 추가
    covered_specs = {s["specNumber"] for s in samples}
    for spec in sorted({c["specNumber"] for c in chunks}):
        if spec not in covered_specs:
            spec_chunks = [c for c in chunks
                           if c["specNumber"] == spec and c["totalChunks"] == 1
                           and c["chunkId"] not in used_ids]
            pick(spec_chunks, 2, f"spec_coverage_{spec}")
        elif len([s for s in samples if s["specNumber"] == spec]) < 2:
            spec_chunks = [c for c in chunks
                           if c["specNumber"] == spec and c["totalChunks"] == 1
                           and c["chunkId"] not in used_ids]
            pick(spec_chunks, 1, f"spec_coverage_{spec}")

    # 부족하면 랜덤 채우기
    remaining = [c for c in chunks if c["chunkId"] not in used_ids]
    if len(samples) < 40:
        pick(remaining, 40 - len(samples), "random_fill")

    return samples[:40]


# =============================================================================
# Giant Section 연결성 검증
# =============================================================================

def exact_overlap(prev: str, nxt: str) -> int:
    """뒤 청크 머리가 앞 청크 꼬리와 글자 그대로 겹친 길이. 겹침이 없으면 0.

    분할기(`split_giant_section_v2`)는 앞 청크 끝 문단들(문단 하나가 오버랩 한도보다 길면 그 끝 글자)을 뒤 청크
    맨 앞에 다시 싣고 줄바꿈 뒤에 다음 문단을 잇는다. 그래서 겹침은 뒤 청크의 줄바꿈 바로 앞에서 끝나는 머리
    가운데 앞 청크가 그것으로 끝나는 가장 긴 것이다.

    주의: 앞 꼬리 200자와 뒤 머리 400자의 `SequenceMatcher` 비율로 겹침을 가늠하면 겹친 글의 길이와 자리가
    창과 어긋날 때 비율이 0.3 밑으로 떨어진다. RAN1 표본(giant 45섹션 · 연속 쌍 347)에서 그 방식은 33섹션을
    WARN 으로 냈지만, 글자 그대로 재면 347쌍 모두 분할기가 넣은 겹침이 그대로 있었다(가장 짧은 것은 7자 문단
    `K_1=6` 하나, 38.213-7.2.1 2→3).
    """
    best = 0
    k = nxt.find("\n", 1)
    while 0 < k <= len(prev):
        if prev.endswith(nxt[:k]):
            best = k
        k = nxt.find("\n", k + 1)
    return best


def validate_giant_section_connectivity(chunks: list[dict]) -> list[dict]:
    """Giant section의 chunk 순서/overlap/커버리지 검증."""
    # sectionId별 그룹화
    from collections import defaultdict
    giant_groups = defaultdict(list)
    for c in chunks:
        if c["totalChunks"] > 1:
            giant_groups[c["sectionId"]].append(c)

    results = []
    for sec_id, group in sorted(giant_groups.items()):
        group.sort(key=lambda x: x["chunkIndex"])
        r = {
            "sectionId": sec_id,
            "totalChunks": group[0]["totalChunks"],
            "actualChunks": len(group),
            "indices_correct": True,
            "overlap_checks": [],
        }

        # 선언된 개수를 펼치지 않고 실제 청크 개수와 1부터 시작하는 연속 번호를 확인한다.
        if (len(group) != group[0]["totalChunks"]
                or any(c["chunkIndex"] != index for index, c in enumerate(group, 1))
                or any(c["totalChunks"] != group[0]["totalChunks"] for c in group)):
            r["indices_correct"] = False

        # 연속 chunk 간 overlap 확인 — 글자 그대로 겹친 길이(`exact_overlap`)
        for i in range(len(group) - 1):
            overlap_chars = exact_overlap(group[i]["text"], group[i + 1]["text"])
            r["overlap_checks"].append({
                "from_chunk": group[i]["chunkIndex"],
                "to_chunk": group[i + 1]["chunkIndex"],
                "has_overlap": overlap_chars > 0,
                "overlap_chars": overlap_chars,
            })

        results.append(r)
    return results


# =============================================================================
# 메인
# =============================================================================

def find_docx_paths(spec_number: str) -> list[Path]:
    """Read precisely the producer's source files, including multipart TS."""
    data = json.loads((CHUNKS_BASE / spec_number / "chunks.json").read_text(encoding="utf-8"))
    sources = data.get("sourceFiles")
    if not isinstance(sources, list) or not sources or any(not isinstance(p, str) for p in sources):
        raise RuntimeError(f"{spec_number}: nonempty sourceFiles list required")
    paths = [(PROJECT_ROOT / name).resolve() for name in sources]
    for path in paths:
        if not path.is_relative_to(PROJECT_ROOT.resolve()) or not path.is_file():
            raise RuntimeError(f"{spec_number}: source DOCX missing or outside project: {path}")
    if len(set(paths)) != len(paths):
        raise RuntimeError(f"{spec_number}: duplicate sourceFiles")
    return paths


def extract_sources_independent(paths, spec, section, section_id=None, *, open_document=None):
    """Choose the source occurrence identified by the producer's -dupN suffix.

    Each source part retains its own same-numbered section. Selection follows
    sourceFiles order and identity, without selecting by similarity to a chunk.
    """
    duplicate = re.search(r"-dup([2-9]|[1-9][0-9]+)$", section_id or "")
    occurrence = int(duplicate.group(1)) if duplicate else 1
    found = 0
    for path in paths:
        if open_document is None:
            ref = extract_section_text_independent(path, spec, section)
        else:
            ref = extract_section_text_independent(path, spec, section,
                                                   document=open_document(str(path)))
        if ref["found"]:
            found += 1
            if found == occurrence:
                return ref
    return {"found": False, "text": "", "has_math": False,
            "omml_para_count": 0, "total_para_count": 0, "table_count": 0}


def main():
    import argparse
    global CHUNKS_BASE, OUTPUT_PATH
    parser = argparse.ArgumentParser(description="Phase-7 본문 텍스트 Spot-Check")
    parser.add_argument("--wg", choices=[f"RAN{i}" for i in range(1, 6)], default=None)
    parser.add_argument("--seed", type=int, default=42, help="랜덤 시드")
    args = parser.parse_args()
    if args.wg is not None:
        CHUNKS_BASE = PROJECT_ROOT / "vectordb/parsed/ts" / args.wg
        OUTPUT_PATH = axis.tree_path("logs", wg=args.wg, phase=7) / "spot_check_results.json"

    print("=" * 60)
    print("Phase-7 검증: 본문 텍스트 Spot-Check (독립 추출)")
    print("=" * 60)

    # 1. 청크 로드
    print("\n[1] 청크 로드")
    chunks = load_all_chunks()
    print(f"  총 청크: {len(chunks)}")
    if not chunks:
        print("  [FAIL] 검사할 청크가 없습니다. 기존 결과는 유지합니다.")
        return 1

    # 2. 샘플링
    print(f"\n[2] 샘플링 (seed={args.seed})")
    samples = select_samples(chunks, seed=args.seed)
    # 표본 구성은 그대로 두고 문서별로 대조한다. DOM은 현재 원문 한 개만 보관한다.
    samples.sort(key=lambda sample: sample["specNumber"])
    print(f"  선정: {len(samples)}건")

    # 카테고리별 통계
    from collections import Counter
    cats = Counter(s.get("_sample_category", "unknown") for s in samples)
    for cat, count in sorted(cats.items()):
        print(f"    {cat}: {count}")

    # 3. Spot-check 실행
    print("\n[3] Spot-check 실행")
    results = []
    docx_cache = {}
    current_source = {}

    def open_source(path):
        if current_source.get("path") != path:
            # 새 DOM을 읽기 전에 이전 문서를 해제해 여러 원문이 누적되지 않게 한다.
            current_source.clear()
            current_source.update(path=path, document=docx_text.open_document(path))
        return current_source["document"]

    pass_count = 0
    warn_count = 0
    fail_count = 0

    for i, sample in enumerate(samples):
        spec = sample["specNumber"]
        sec_num = sample["sectionNumber"]
        chunk_id = sample["chunkId"]
        category = sample.get("_sample_category", "unknown")

        # 규격별 출처 경로를 확인하고 실제 DOCX는 open_source가 한 개씩 보관한다.
        if spec not in docx_cache:
            docx_path = find_docx_paths(spec)
            if docx_path:
                docx_cache[spec] = docx_path
            else:
                print(f"  [{i+1:2d}/40] SKIP {chunk_id} - DOCX not found for {spec}")
                results.append({
                    "chunkId": chunk_id,
                    "sectionId": sample["sectionId"],
                    "category": category,
                    "verdict": "SKIP",
                    "detail": f"DOCX not found for {spec}",
                })
                continue

        docx_path = docx_cache[spec]

        # Giant split chunk인 경우: 전체 섹션 텍스트와 비교 불가
        # → 섹션 전체 텍스트 추출 후 chunk text가 substring인지 확인
        is_giant = sample["totalChunks"] > 1

        # 독립 추출
        ref = extract_sources_independent(docx_path, spec, sec_num, sample["sectionId"],
                                          open_document=open_source)

        if not ref["found"]:
            print(f"  [{i+1:2d}/40] FAIL {chunk_id} - Section not found in DOCX")
            results.append({
                "chunkId": chunk_id,
                "sectionId": sample["sectionId"],
                "category": category,
                "verdict": "FAIL",
                "detail": "Section not found in DOCX by independent extraction",
            })
            fail_count += 1
            continue

        chunk_text = sample.get("text", "")

        if is_giant:
            # Giant chunk: 해당 chunk text가 독립 추출 텍스트의 일부인지 확인
            norm_chunk = normalize_text(chunk_text)
            norm_ref = normalize_text(ref["text"])
            if ref["has_math"]:
                # 선형 표기의 묶음 기호가 조각마다 끼어 글자 그대로는 찾을 수 없다 — 뼈대끼리 찾는다.
                norm_chunk, norm_ref = skeleton(norm_chunk), skeleton(norm_ref)

            # Giant chunk: 여러 전략으로 확인
            if norm_chunk and norm_ref:
                # 전략 1: chunk 중간 부분이 ref에 포함되는지 (substring)
                mid_start = len(norm_chunk) // 4
                mid_end = 3 * len(norm_chunk) // 4
                mid_section = norm_chunk[mid_start:mid_end]

                # 전략 2: chunk의 여러 구간(200자 단위)이 ref에 있는지
                snippet_hits = 0
                snippet_total = 0
                for offset in range(0, len(norm_chunk) - 150, 200):
                    snippet = norm_chunk[offset:offset + 150]
                    snippet_total += 1
                    if snippet in norm_ref:
                        snippet_hits += 1

                hit_rate = snippet_hits / snippet_total if snippet_total > 0 else 0

                if len(mid_section) > 50 and mid_section in norm_ref:
                    verdict = "PASS"
                    detail = (f"Giant chunk ({sample['chunkIndex']}/{sample['totalChunks']}): "
                              f"mid-section found (snippet {snippet_hits}/{snippet_total})")
                elif hit_rate >= 0.5:
                    verdict = "PASS"
                    detail = (f"Giant chunk ({sample['chunkIndex']}/{sample['totalChunks']}): "
                              f"snippet hit rate={hit_rate:.0%} ({snippet_hits}/{snippet_total})")
                elif hit_rate >= 0.2:
                    verdict = "WARN"
                    detail = (f"Giant chunk: low snippet hit rate={hit_rate:.0%} "
                              f"({snippet_hits}/{snippet_total})")
                else:
                    verdict = "FAIL"
                    detail = (f"Giant chunk: snippet hit rate={hit_rate:.0%} "
                              f"({snippet_hits}/{snippet_total})")
            elif not norm_chunk:
                verdict = "FAIL"
                detail = "Giant chunk: chunk text is empty"
            else:
                verdict = "WARN"
                detail = "Giant chunk: ref text is empty (possible OMML-only section)"
        else:
            # 일반 chunk: OMML + 테이블 비율 반영 비교
            omml_r = ref["omml_para_count"] / ref["total_para_count"] if ref["total_para_count"] > 0 else 0
            table_r = ref["table_count"] / ref["total_para_count"] if ref["total_para_count"] > 0 else 0
            cmp = compare_texts(chunk_text, ref["text"], omml_ratio=omml_r, table_ratio=table_r,
                                has_math=ref["has_math"])
            verdict = cmp["verdict"]
            detail = cmp["detail"]

        # OMML 정보 추가
        omml_info = f"OMML={ref['omml_para_count']}/{ref['total_para_count']}"

        if verdict == "PASS":
            pass_count += 1
            marker = "PASS"
        elif verdict == "WARN":
            warn_count += 1
            marker = "WARN"
        else:
            fail_count += 1
            marker = "FAIL"

        print(f"  [{i+1:2d}/40] {marker} {chunk_id} ({category}) {omml_info}"
              + (f" — {detail[:80]}" if detail else ""))

        results.append({
            "chunkId": chunk_id,
            "sectionId": sample["sectionId"],
            "specNumber": spec,
            "sectionNumber": sec_num,
            "category": category,
            "verdict": verdict,
            "detail": detail,
            "omml_para_count": ref["omml_para_count"],
            "total_para_count": ref["total_para_count"],
            "table_count": ref["table_count"],
            "is_giant": is_giant,
            "chunkIndex": sample.get("chunkIndex"),
            "totalChunks": sample.get("totalChunks"),
        })

    current_source.clear()

    # 4. Giant section 연결성 검증
    print("\n[4] Giant Section 연결성 검증")
    giant_results = validate_giant_section_connectivity(chunks)
    giant_pass = 0
    giant_warn = 0
    for gr in giant_results:
        idx_ok = gr["indices_correct"]
        overlap_ok = all(oc["has_overlap"] for oc in gr["overlap_checks"])
        if idx_ok and overlap_ok:
            giant_pass += 1
            status = "OK"
        else:
            giant_warn += 1
            status = "WARN"
            issues = []
            if not idx_ok:
                issues.append("index gap")
            fails = [oc for oc in gr["overlap_checks"] if not oc["has_overlap"]]
            if fails:
                issues.append(f"overlap miss: {len(fails)}/{len(gr['overlap_checks'])}")
            gr["issues"] = issues
        print(f"  {status} {gr['sectionId']}: {gr['actualChunks']} chunks"
              + (f" — {', '.join(gr.get('issues', []))}" if status == "WARN" else ""))

    # 5. 결과 요약
    print(f"\n{'=' * 60}")
    print("결과 요약")
    print(f"{'=' * 60}")
    skip_count = sum(1 for r in results if r.get("verdict") == "SKIP")
    print(f"  Spot-check: {pass_count} PASS / {warn_count} WARN / {fail_count} FAIL"
          f" / {skip_count} SKIP (total {len(results)})")
    if skip_count:
        # SKIP 은 판정이 아니라 미측정이다 — 요약이 초록으로 읽히지 않게 드러낸다.
        print(f"  주의: {skip_count}건이 미측정(SKIP)이라 PASS 수가 전수를 뜻하지 않는다.")
    print(f"  Giant 연결성: {giant_pass} OK / {giant_warn} WARN (total {len(giant_results)})")

    # 6. JSON 출력
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    output = {
        "checkDate": datetime.now().isoformat(),
        "seed": args.seed,
        "totalSamples": len(results),
        "summary": {
            "pass": pass_count,
            "warn": warn_count,
            "fail": fail_count,
            "skip": skip_count,
        },
        "giantConnectivity": {
            "total": len(giant_results),
            "ok": giant_pass,
            "warn": giant_warn,
        },
        "results": results,
        "giantResults": giant_results,
    }
    write_json_atomic(OUTPUT_PATH, output)
    print(f"\n  결과 저장: {OUTPUT_PATH}")

    # 부트스트랩의 p7.check.text 게이트는 종료 코드만 본다. FAIL 이 있는데 0 을 돌려주면 게이트가 통과로 기록된다.
    index_failures = sum(not result["indices_correct"] for result in giant_results)
    if fail_count or skip_count or index_failures:
        print(f"  [FAIL] Spot-check FAIL {fail_count}건 / 미검사 {skip_count}건 / 인덱스 오류 {index_failures}건 — 종료 코드 1")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
