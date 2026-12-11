"""RAN4 보고서의 OMML·LaTeX 변환 API를 공통 변환기에서 가져온다.

본문·표의 수식 지원 여부와 실패 처리 정책은 이 모듈의 호출자가 정한다.
"""
from pathlib import Path
import sys

_COMMON = Path(__file__).resolve().parents[3] / "common" / "phase-2"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))

from equation_conversion import (
    EquationConverter, MATH_NS, WORD_NS, _CONTENT_TYPES_XML, _DOC_TEMPLATE,
    _LEFT_CMD, _LEFT_DELIM, _RELS_XML, _RIGHT_CMD, _RIGHT_DELIM,
    _strip_math_delimiters, _trim, _validate_latex,
    build_text_with_latex, table_text_with_latex,
)
