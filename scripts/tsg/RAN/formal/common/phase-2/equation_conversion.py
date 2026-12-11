#!/usr/bin/env python3
"""회의록의 Word 수식을 Pandoc으로 변환해 LaTeX 본문을 구성한다.

Spec: scripts/tsg/RAN/formal/common/README.md (WG별 진입점과 공통 구현).
Ontology: ontology/schema/tdoc-ontology.ttl; content와 contentWithEquations를 구성한다.
Cycle: 문단별 OMML 수식 수집, 파일 기반 Pandoc 변환, 위치별 대입, 임시 파일 정리.
배경: RAN1·RAN2·RAN4에서 같은 수식 변환 알고리즘을 사용한다.
사용: 해당 WG phase-2/report-parser/equation_converter.py에서 클래스를 가져온다.
LLM 호출: 없음.

content는 [EQUATION] 표시가 포함된 검색용 평문이고,
contentWithEquations는 인라인 $LaTeX$ 수식이 포함된 표시용 본문이다.
문단·수식 위치를 기준으로 대조하며 다음 순서로 사용한다.
    converter = EquationConverter()
    eq_map = converter.preprocess_paragraphs(docx_text.body_paragraphs(doc))  # {para_idx: {eq_pos: latex}}
    text = build_text_with_latex(para._element, eq_map.get(idx, {}))
    converter.cleanup()
"""

import os
import re
import sys
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

from types import SimpleNamespace
from xml.etree import ElementTree

from lxml import etree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import docx_text  # noqa: E402


# Namespace URIs
MATH_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
WORD_NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

# Pandoc temp DOCX template parts
_CONTENT_TYPES_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' \
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' \
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' \
    '<Default Extension="xml" ContentType="application/xml"/>' \
    '<Override PartName="/word/document.xml" ' \
    'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>' \
    '</Types>'

_RELS_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' \
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' \
    '<Relationship Id="rId1" ' \
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" ' \
    'Target="word/document.xml"/>' \
    '</Relationships>'

_DOC_TEMPLATE = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    '            xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
    '<w:body><w:p>{content}</w:p></w:body></w:document>'
)

# LaTeX validation patterns
_LEFT_DELIM = re.compile(r'\\left\s*[\(\[\{|.]')
_LEFT_CMD = re.compile(r'\\left\\[a-zA-Z]+')
_RIGHT_DELIM = re.compile(r'\\right\s*[\)\]\}|.]')
_RIGHT_CMD = re.compile(r'\\right\\[a-zA-Z]+')


class EquationConverter:
    """
    Batch OMML → LaTeX converter using Pandoc file-based I/O.

    - ThreadPoolExecutor(4 workers) for parallel Pandoc calls
    - Timeout 10s per equation to prevent Pandoc hangs
    - File-based I/O (temp DOCX → Pandoc → LaTeX) to avoid pipe deadlocks
    - Pandoc 이 없으면 멈춘다 — 수식을 조용히 건너뛰면 산출이 달라진다(bootstrap doctor 가 필수로 둔다)
    """

    def __init__(self, max_workers: int = 4, timeout: int = 10):
        self.max_workers = max_workers
        self.timeout = timeout
        self._temp_base: Optional[Path] = None
        self._pandoc_available: Optional[bool] = None

    @property
    def pandoc_available(self) -> bool:
        """Check if Pandoc is installed."""
        if self._pandoc_available is None:
            self._pandoc_available = shutil.which('pandoc') is not None
        return self._pandoc_available

    def preprocess_paragraphs(self, paragraphs) -> dict[int, dict[int, str]]:
        """
        Extract all OMML from paragraphs and batch-convert to LaTeX.

        Uses position-based matching (not id()) because lxml creates new
        proxy objects on each access, making id() unstable across calls.

        수식은 `docx_text.paragraph_text` 가 글을 읽는 순서대로 번호를 받는다 — 변경 표시 · 틀
        (`w:hyperlink` · `w:sdt` · `w:smartTag` …) 안의 수식도 같은 번호 체계에 든다.

        Args:
            paragraphs: python-docx paragraphs (`docx_text.body_paragraphs(doc)`)

        Returns:
            {para_index: {eq_position: latex_string}}
            eq_position is 0-based sequential index matching build_text_with_latex.
            Only includes paragraphs containing valid LaTeX conversions.
        """
        if not self.pandoc_available:
            raise RuntimeError("pandoc 이 PATH 에 없다 — 수식을 LaTeX 로 바꿀 수 없다")

        # build_text_with_latex와 같은 문단 탐색 순서로 수식을 모은다.
        all_omml: list[tuple[int, int, str]] = []  # (para_idx, eq_position, xml_string)

        for idx, para in enumerate(paragraphs):
            found: list = []
            docx_text.paragraph_text(
                para._element, math=lambda m: found.append(m) or "")
            for eq_pos, omath in enumerate(found):
                # Pandoc 은 기호 글꼴을 보지 않는다 — 그려지는 글자로 바꾼 복사본을 넘긴다
                all_omml.append((idx, eq_pos, etree.tostring(docx_text.drawn_math(omath), encoding='unicode')))

        if not all_omml:
            return {}

        # Batch convert via Pandoc
        pending = [(i, item[2]) for i, item in enumerate(all_omml)]
        # 병렬 변환이 같은 임시 디렉터리를 사용하므로 스레드 실행 전에 한 번 생성한다
        self._setup_temp_dir()
        results = self._convert_batch(pending)

        # Build mapping para_idx → {eq_position → latex}
        eq_map: dict[int, dict[int, str]] = {}
        for i, (para_idx, eq_pos, _) in enumerate(all_omml):
            r = results.get(i)
            if r and r[0] and r[1]:  # is_valid=True and has latex
                eq_map.setdefault(para_idx, {})[eq_pos] = r[1]

        return eq_map

    def _convert_batch(
        self, equations: list[tuple[int, str]]
    ) -> dict[int, tuple[bool, str]]:
        """Batch convert. Returns {index: (is_valid, latex)}."""
        if not equations:
            return {}
        results = {}
        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            for idx, latex, valid in pool.map(self._convert_single, equations):
                results[idx] = (valid, latex)
        return results

    def _convert_single(self, args: tuple[int, str]) -> tuple[int, str, bool]:
        """Convert single OMML XML → LaTeX via Pandoc temp DOCX."""
        index, omml_xml = args
        temp_docx = self._create_temp_docx(omml_xml, index)
        try:
            result = subprocess.run(
                ['pandoc', str(temp_docx), '-t', 'latex', '--wrap=none'],
                capture_output=True, text=True, timeout=self.timeout
            )
            if result.returncode == 0:
                latex = _strip_math_delimiters(result.stdout.strip())
                return (index, latex, _validate_latex(latex))
            return (index, '', False)
        except (subprocess.TimeoutExpired, Exception):
            return (index, '', False)
        finally:
            try:
                os.unlink(temp_docx)
            except OSError:
                pass

    def _create_temp_docx(self, omml_xml: str, index: int) -> Path:
        """Create temp DOCX containing a single OMML equation for Pandoc."""
        temp_dir = self._setup_temp_dir()
        temp_path = temp_dir / f"eq_{index}.docx"
        with zipfile.ZipFile(temp_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('[Content_Types].xml', _CONTENT_TYPES_XML)
            zf.writestr('_rels/.rels', _RELS_XML)
            zf.writestr(
                'word/document.xml',
                _DOC_TEMPLATE.format(content=omml_xml)
            )
        return temp_path

    def _setup_temp_dir(self) -> Path:
        if self._temp_base is None:
            self._temp_base = Path(tempfile.mkdtemp(prefix='eq_conv_'))
        return self._temp_base

    def cleanup(self):
        """Remove temporary directory and all files."""
        if self._temp_base and self._temp_base.exists():
            shutil.rmtree(self._temp_base, ignore_errors=True)
        self._temp_base = None


def _trim(text: str) -> str:
    """앞뒤 공백을 지운다. 끝에 남은 제어 공백 `\\ ` 은 역슬래시째 지운다.

    주의: Pandoc 은 수식 끝 공백을 `\\ ` 로 적는다(`\\(2 \\bullet N\\ \\)`). 공백만 지우면 홀로 남은
    `\\` 가 감싸는 `$` 를 이스케이프해 수식이 닫히지 않는다(RAN1#124b `$\\mathbf{H}\\$is`).
    """
    text = text.strip()
    while (len(text) - len(text.rstrip('\\'))) % 2:
        text = text[:-1].rstrip()
    return text


def _strip_math_delimiters(text: str) -> str:
    """Strip Pandoc math delimiters, returning raw LaTeX content.

    Pandoc v2.9 outputs inline math as ``\\(...\\)`` and display math
    as ``\\[...\\]`` or ``$$...$$``.  We store *bare* LaTeX in eq_map
    so that ``build_text_with_latex`` can wrap it with ``$...$``.
    """
    # \(...\)  inline
    if text.startswith('\\(') and text.endswith('\\)'):
        return _trim(text[2:-2])
    # \[...\]  display
    if text.startswith('\\[') and text.endswith('\\]'):
        return _trim(text[2:-2])
    # $$...$$  display (check before single $)
    if text.startswith('$$') and text.endswith('$$') and len(text) > 4:
        return _trim(text[2:-2])
    # $...$  inline
    if text.startswith('$') and text.endswith('$') and len(text) > 2:
        return _trim(text[1:-1])
    return _trim(text)


def _validate_latex(latex: str) -> bool:
    """
    Validate LaTeX bracket balance.

    Tolerant of OMML boundary artifacts where brackets may be split
    between regular text (w:r) and math zones (m:oMath):
    - Parentheses: ≤5 imbalance allowed (OMML boundary effect)
    - Braces: ≤1 imbalance (LaTeX syntax requirement)
    - Brackets: ≤1 imbalance
    """
    # Neutralize \left/\right delimiters (they are matched pairs)
    cleaned = _LEFT_DELIM.sub(' ', latex)
    cleaned = _LEFT_CMD.sub(' ', cleaned)
    cleaned = _RIGHT_DELIM.sub(' ', cleaned)
    cleaned = _RIGHT_CMD.sub(' ', cleaned)

    p_diff = abs(cleaned.count('(') - cleaned.count(')'))
    b_diff = abs(cleaned.count('{') - cleaned.count('}'))
    k_diff = abs(cleaned.count('[') - cleaned.count(']'))

    if p_diff > 5 or b_diff > 1 or k_diff > 1:
        return False
    if '[ERROR' in latex or latex.startswith('['):
        return False
    return True


def build_text_with_latex(para_element, latex_map: dict[int, str], is_equation_image=None) -> str:
    """
    Build paragraph text with OMML replaced by inline $LaTeX$.

    문단 글은 `docx_text.marked_text` 로 읽고(변경 표시로 빠진 글은 빼고 그림 · OLE 개체 자리는 표지로,
    글상자 안 글은 넣는다), 수식은 읽는 순서의 번호(`preprocess_paragraphs` 와 같은 번호)로 `latex_map`
    에서 찾는다. 변환이 없는 수식은 OMML 글로 남긴다. 글상자 안 수식은 `preprocess_paragraphs` 가 세지
    않으므로 `[EQUATION]` 이고 번호를 밀지 않는다. 수식 OLE 개체(수식 편집기 3.0 · MathType)와 OLE 없이 둔
    MathType 수식 그림(`w:drawing` · `w:pict`)은 문서를 열 때 읽은
    선형 글(`ole_equation` 의 `EQUATION_TEXT`)을 넣고, 읽지 못한 개체만 `[EQUATION]` 으로 남긴다(`objects=True`).
    > 주의: 개체 글은 `docx_text.open_document` 로 연 문서에만 달린다. 그 밖의 방법으로 연 문서는 모두 `[EQUATION]` 이다.

    Args:
        para_element: lxml paragraph element (para._element)
        latex_map: {eq_position: latex_string} (position-based, not id-based)
        is_equation_image: 관계 id → MathType 수식 그림인가 (`docx_text.equation_images`)

    Returns:
        Text with $LaTeX$ replacing OMML equations.
    """
    eq_pos = 0

    def latex(omath) -> str:
        nonlocal eq_pos
        found = latex_map.get(eq_pos)
        eq_pos += 1
        return f'${found}$' if found else docx_text.math_text(omath)

    return docx_text.marked_text(para_element, math=latex, is_equation_image=is_equation_image, objects=True)


def table_text_with_latex(tbl_element, converter, is_equation_image=None) -> str:
    """표를 결정 본문의 표 글과 같은 꼴(`docx_text.table_line_rows`, 행마다 `| 칸 | 칸 |`)로 읽되, 칸 문단은
    `build_text_with_latex` 로 읽는다 — OMML 은 $LaTeX$(바꾸지 못하면 OMML 글), 글을 읽은 수식 OLE 개체 · 수식 그림은 그 글.

    칸 문단은 본문 문단 번호가 없어 본문 수식 표(`preprocess_paragraphs(본문 문단)`)에 들지 않는다. 그래서 먼저
    `table_line_rows` 가 칸 문단을 읽는 차례대로 문단을 모아 한 묶음으로 바꾸고, 같은 차례로 다시 읽으며 번호를 맞춘다.
    읽는 차례는 칸 글이 아니라 표 구조(행 · 칸 · 합침 · 지운 행)만 따르므로 두 번 읽어도 같다.
    > 주의: 수식이 없는 표는 바꾸지 않고 읽는다 — 그때 글은 본문의 표 글(`marked_text` 로 읽은 칸)과 같다.
    > 주의: 결정 추출기의 본문 블록은 표준 라이브러리 `xml.etree` 로 읽은 요소다. Pandoc 에 넘길 수식 복사본은 lxml 로
    > 적으므로(`preprocess_paragraphs`), 수식이 있는 표는 lxml 요소로 다시 읽어 쓴다. 수식 개체의 읽은 글은 부품
    > 바이트에 이미 달려 있어(`docx_text.zip_part`) 다시 읽어도 남는다.

    Args:
        tbl_element: lxml `w:tbl` 요소
        converter: `EquationConverter` (None 이면 OMML 은 모두 OMML 글이다)
        is_equation_image: 관계 id → MathType 수식 그림인가 (`docx_text.equation_images`)
    """
    eq_map: dict[int, dict[int, str]] = {}
    if converter is not None and docx_text.has_math(tbl_element):
        if not isinstance(tbl_element, etree._Element):
            tbl_element = etree.fromstring(ElementTree.tostring(tbl_element))
        found: list = []
        docx_text.table_line_rows(tbl_element, para=lambda p: found.append(p) or "")
        eq_map = converter.preprocess_paragraphs([SimpleNamespace(_element=p) for p in found])
    k = 0

    def read(p) -> str:
        nonlocal k
        latex_map = eq_map.get(k, {})
        k += 1
        return build_text_with_latex(p, latex_map, is_equation_image=is_equation_image)

    return '\n'.join(docx_text.table_line_rows(tbl_element, para=read))
