#!/usr/bin/env python3
"""
Annex 범위 — 제목 꼴 `Annex X` 문단부터 다음 부록 머리까지는 Phase-2 파싱 범위 밖이다.

Spec: Phase-2 데이터 소스는 Final Report 본문이며 일반 부록은 제외한다.
제목에 브레이크아웃 세션을 명시한 부록은 같은 회의의 병렬 세션 결과를 담으므로
본문으로 처리한다. 다른 부록(참가자·Tdoc·LS·CR 목록, 회의 후 이메일 논의, 변경 이력)은 제외한다.
부록 시작은 글이 `Annex X` 로 시작하는 첫 제목 문단이다. 제목 문단은 스타일이 Heading 이거나, 스타일은 본문이어도
문단에 개요 수준(`w:outlineLvl` 0~8)이 직접 걸린 문단이다. 뒤쪽은 Word 탐색 창에 제목으로 뜨는 문단이고, 일부
보고서는 부록 제목을 이렇게 단다. 목차 줄(toc 스타일)과 개요 수준 없는 본문 속 `Annex X` 언급은 부록 시작이 아니다.

표 · 그림 추출기가 본문 블록(`w:p` · `w:tbl`)에서 `annex_blocks` 로 범위 밖 블록 번호를 얻어 건너뛴다(블록 번호는
그대로 두어 `paragraph_index` 가 문서 전체의 블록 차례를 가리키게 한다).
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
BREAKOUT_PATTERN = re.compile(r'\bbreak[\s-]?out\b.*\bsession', re.IGNORECASE | re.DOTALL)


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


def annex_is_body(text: str) -> bool:
    """부록 머리 글이 본문으로 읽을 브레이크아웃 세션 부록인가."""
    return bool(BREAKOUT_PATTERN.search(text))


def annex_blocks(docx_path, body_children: list) -> set[int]:
    """본문 블록 목록에서 범위 밖 부록에 든 블록 번호(부록 머리 포함). 부록이 없으면 빈 집합.

    부록 머리를 만날 때마다 범위가 바뀐다 — 브레이크아웃 세션 부록 머리면 본문으로 돌아가고, 그 밖의 부록 머리면
    거기서부터 범위 밖이다.

    스타일 이름은 `docx_path` 의 styles.xml 에서 읽어 python-docx `para.style.name` 과 같게 한다. pStyle 이 없거나
    스타일 표에 없는 id 면 python-docx 처럼 기본 문단 스타일로 읽는다. styles.xml 은 글이 `Annex X` 로 시작하는
    문단을 만났을 때만 연다.
    """
    styles = None
    p_tag = f'{{{W_NS}}}p'
    out: set[int] = set()
    in_annex = False
    for idx, child in enumerate(body_children):
        if child.tag != p_tag:
            if in_annex:
                out.add(idx)
            continue
        text = docx_text.final_text(child).strip()
        if not ANNEX_PATTERN.match(text):
            if in_annex:
                out.add(idx)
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
            in_annex = not annex_is_body(text)
        if in_annex:
            out.add(idx)
    return out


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
