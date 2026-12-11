#!/usr/bin/env python3
"""
Annex 범위 — `Annex X` 형식의 제목 문단부터 문서 끝까지는 Phase-2 파싱 대상에서 제외한다.

Spec: Phase-2 데이터 소스는 Final Report 본문이고 Annex 는 뺀다.
부록 시작은 글이 `Annex X` 로 시작하는 첫 제목 문단이다. 제목 문단은 스타일이 Heading 이거나, 스타일은 본문이어도
문단에 개요 수준(`w:outlineLvl` 0~8)이 직접 걸린 문단이다. 뒤쪽은 Word 탐색 창에 제목으로 뜨는 문단이고, 일부
보고서는 부록 제목을 이렇게 단다. 목차 줄(toc 스타일)과 개요 수준 없는 본문 속 `Annex X` 언급은 부록 시작이 아니다.

결정 · 요약 추출기는 python-docx 문단 목록을, 표 추출기는 본문 블록(`w:p` · `w:tbl`)을 읽는다.
문단 목록과 본문 블록 목록에 같은 제목 판정 조건을 적용해 각각의 부록 시작 인덱스를 반환한다.
"""

import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import docx_text  # noqa: E402

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

ANNEX_PATTERN = re.compile(r'^Annex\s+[A-Z]', re.IGNORECASE)


def outline_level(p) -> int | None:
    """`w:p` 요소에 직접 걸린 개요 수준(`w:pPr/w:outlineLvl`). 없거나 읽을 수 없으면 None. 9 는 본문 수준이다."""
    ppr = p.find(f'{{{W_NS}}}pPr')
    lvl = ppr.find(f'{{{W_NS}}}outlineLvl') if ppr is not None else None
    if lvl is None:
        return None
    try:
        return int(lvl.get(f'{{{W_NS}}}val', ''))
    except ValueError:
        return None


def is_annex_heading(text: str, style: str, outline: int | None = None) -> bool:
    """부록 시작 문단인가. `style` 은 소문자 스타일 이름, `outline` 은 문단에 직접 걸린 개요 수준이다."""
    if style.startswith('toc') or not ANNEX_PATTERN.match(text):
        return False
    return style.startswith('heading') or (outline is not None and 0 <= outline < 9)


def paragraph_annex_start(paragraphs: list) -> int:
    """python-docx 문단 목록에서 부록 시작 문단의 번호. 부록이 없으면 문단 수."""
    for idx, para in enumerate(paragraphs):
        text = docx_text.final_text(para).strip()
        if not ANNEX_PATTERN.match(text):
            continue
        style = para.style.name.lower() if para.style else ""
        if is_annex_heading(text, style, outline_level(para._element)):
            return idx
    return len(paragraphs)


def block_annex_start(docx_path, body_children: list) -> int:
    """본문 블록 목록에서 부록 시작 문단의 블록 번호. 부록이 없으면 블록 수.

    스타일 이름은 `docx_path` 의 styles.xml 에서 읽어 python-docx `para.style.name` 과 같게 한다. pStyle 이 없거나
    스타일 표에 없는 id 면 python-docx 처럼 기본 문단 스타일로 읽는다. styles.xml 은 글이 `Annex X` 로 시작하는
    문단을 만났을 때만 연다.
    """
    styles = None
    p_tag = f'{{{W_NS}}}p'
    for idx, child in enumerate(body_children):
        if child.tag != p_tag:
            continue
        text = docx_text.final_text(child).strip()
        if not ANNEX_PATTERN.match(text):
            continue
        if styles is None:
            with zipfile.ZipFile(docx_path, 'r') as zf:
                styles = _paragraph_style_names(zf)
        names, default = styles
        ppr = child.find(f'{{{W_NS}}}pPr')
        pstyle = ppr.find(f'{{{W_NS}}}pStyle') if ppr is not None else None
        sid = pstyle.get(f'{{{W_NS}}}val') if pstyle is not None else None
        style = names.get(sid, default) if sid is not None else default
        if is_annex_heading(text, style, outline_level(child)):
            return idx
    return len(body_children)


def _paragraph_style_names(zf) -> tuple[dict[str, str], str]:
    """styles.xml 의 문단 스타일 id → 소문자 이름 표와 기본 문단 스타일 이름."""
    try:
        root = ET.fromstring(docx_text.zip_part(zf, 'word/styles.xml'))
    except KeyError:
        return {}, ""
    names: dict[str, str] = {}
    default = ""
    for st in root.iter(f'{{{W_NS}}}style'):
        if st.get(f'{{{W_NS}}}type') != 'paragraph':
            continue
        name_el = st.find(f'{{{W_NS}}}name')
        name = (name_el.get(f'{{{W_NS}}}val', '') if name_el is not None else '').lower()
        names[st.get(f'{{{W_NS}}}styleId', '')] = name
        if st.get(f'{{{W_NS}}}default') in ('1', 'true', 'on'):
            default = name
    return names, default
