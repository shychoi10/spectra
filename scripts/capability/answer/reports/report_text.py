"""보고서 수식의 표시용 마크업을 정리하고 해석하지 못한 수식은 보존한다."""

import re


def strip_math_markup(text: str) -> str:
    """달러 구분자·단순 서식을 제거하며 수식 연산과 인자는 그대로 둔다.

    분수, 윗줄, 취소선 등의 명령은 의미 변환 없이 원문으로 남긴다.
    알 수 없는 명령이나 중괄호를 일괄 삭제하면 기호와 피연산자가 사라질 수 있다.
    """
    text = text.replace("[EQUATION]", "(수식)")
    # 이스케이프한 달러는 실제 문자이므로 수식 구분자와 구분한다.
    text = re.sub(r"(?<!\\)\$", "", text)
    text = text.replace(r"\$", "$")
    text = text.replace(r"\(", "").replace(r"\)", "")
    text = text.replace(r"\[", "").replace(r"\]", "")
    # 단순 문자 서식만 해제한다. 중첩 인자는 원문을 유지한다.
    text = re.sub(r"\\(?:text|textrm|mathrm|mathit|mathbf|operatorname)\{([^{}]*)\}", r"\1", text)
    text = re.sub(r"([_^])\{([^{}]+)\}", r"\1(\2)", text)
    return text.replace(r"\_", "_")
