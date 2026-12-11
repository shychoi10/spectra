#!/usr/bin/env python3
"""
Annex 범위 — 제목 꼴 `Annex X` 문단부터 문서 끝까지는 Phase-2 파싱 범위 밖이다.

Spec: Phase-2 데이터 소스는 Final Report 본문이고 Annex 는 뺀다.
부록 시작은 글이 `Annex X` 로 시작하는 첫 제목 문단이다. 제목 문단은 스타일이 Heading 이거나, 스타일은 본문이어도
문단에 개요 수준(`w:outlineLvl` 0~8)이 직접 걸린 문단이다. 뒤쪽은 Word 탐색 창에 제목으로 뜨는 문단이고, 일부
보고서는 부록 제목을 이렇게 단다. 목차 줄(toc 스타일)과 개요 수준 없는 본문 속 `Annex X` 언급은 부록 시작이 아니다.

스타일은 이름으로 가린다. RAN4 보고서 일부는 스타일 id 가 이름과 다르다(id `2` 의 이름이 `heading 2`, id `10` 의
이름이 `toc 1` 인 식). python-docx `para.style` 은 문단마다 스타일 표를 뒤져 큰 문서에서 느리므로, styles.xml 에서
id → 이름 표를 한 번 만들어 문단의 pStyle id 를 그 표로 읽는다(`style_names` · `element_style_name`).
결정 추출기는 문단을 읽으며 `is_annex_heading` 으로 부록 시작을 가리고, 표 · 그림 · 차트 추출기는 본문 블록
(`w:p` · `w:tbl`)에서 `block_annex_start` 로 부록 시작 블록 번호를 얻는다.
"""

import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
import docx_text  # noqa: E402

W_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
_P_TAG = f'{{{W_NS}}}p'
_PPR_TAG = f'{{{W_NS}}}pPr'
_PSTYLE_TAG = f'{{{W_NS}}}pStyle'
_OUTLINE_TAG = f'{{{W_NS}}}outlineLvl'
_VAL_ATTR = f'{{{W_NS}}}val'

ANNEX_PATTERN = re.compile(r'^Annex\s+[A-Z]', re.IGNORECASE)


def outline_level(p) -> int | None:
    """`w:p` 요소에 직접 걸린 개요 수준(`w:pPr/w:outlineLvl`). 없거나 읽을 수 없으면 None. 9 는 본문 수준이다."""
    ppr = p.find(_PPR_TAG)
    lvl = ppr.find(_OUTLINE_TAG) if ppr is not None else None
    if lvl is None:
        return None
    try:
        return int(lvl.get(_VAL_ATTR, ''))
    except ValueError:
        return None


def is_annex_heading(text: str, style: str, outline: int | None = None) -> bool:
    """부록 시작 문단인가. `style` 은 소문자 스타일 이름, `outline` 은 문단에 직접 걸린 개요 수준이다."""
    if style.startswith('toc') or not ANNEX_PATTERN.match(text):
        return False
    return style.startswith('heading') or (outline is not None and 0 <= outline < 9)


def style_names(styles_root) -> tuple[dict[str, str], str]:
    """styles.xml 루트(`w:styles`)의 문단 스타일 id → 소문자 이름 표와 기본 문단 스타일 이름."""
    names: dict[str, str] = {}
    default = ""
    for st in styles_root.iter(f'{{{W_NS}}}style'):
        if st.get(f'{{{W_NS}}}type') != 'paragraph':
            continue
        name_el = st.find(f'{{{W_NS}}}name')
        name = (name_el.get(_VAL_ATTR, '') if name_el is not None else '').lower()
        names[st.get(f'{{{W_NS}}}styleId', '')] = name
        if st.get(f'{{{W_NS}}}default') in ('1', 'true', 'on'):
            default = name
    return names, default


def element_style_name(p, styles: tuple[dict[str, str], str]) -> str:
    """`w:p` 요소의 소문자 스타일 이름. pStyle 이 없거나 표에 없는 id 면 python-docx 처럼 기본 문단 스타일 이름이다."""
    names, default = styles
    ppr = p.find(_PPR_TAG)
    pstyle = ppr.find(_PSTYLE_TAG) if ppr is not None else None
    if pstyle is None:
        return default
    return names.get(pstyle.get(_VAL_ATTR, ''), default)


def docx_style_names(docx_path) -> tuple[dict[str, str], str]:
    """`docx_path` 의 styles.xml 에서 읽은 `style_names` 표. styles.xml 이 없으면 빈 표."""
    with zipfile.ZipFile(docx_path, 'r') as zf:
        try:
            root = ET.fromstring(docx_text.zip_part(zf, 'word/styles.xml'))
        except KeyError:
            return {}, ""
    return style_names(root)


def block_annex_start(docx_path, body_children: list) -> int:
    """본문 블록 목록에서 부록 시작 문단의 블록 번호. 부록이 없으면 블록 수.

    styles.xml 은 글이 `Annex X` 로 시작하는 문단을 만났을 때만 연다.
    """
    styles = None
    for idx, child in enumerate(body_children):
        if child.tag != _P_TAG:
            continue
        text = docx_text.final_text(child).strip()
        if not ANNEX_PATTERN.match(text):
            continue
        if styles is None:
            styles = docx_style_names(docx_path)
        if is_annex_heading(text, element_style_name(child, styles), outline_level(child)):
            return idx
    return len(body_children)
