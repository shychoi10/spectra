"""TDoc List의 Source 칸에서 역할 표기를 구분하고 회사 이름을 추출한다.

Spec: scripts/tsg/RAN/formal/common/README.md (WG별 진입점과 공통 구현).
Ontology: ontology/schema/tdoc-ontology.ttl; 제출자 역할과 회사 이름을 구분한다.
Cycle: Source 값 분리, 역할 접두사 검사, 회사명 추출, 후속 처리용 값 반환.
배경: WG별 회사 별칭 처리에 앞서 동일한 역할·회사 판정 규칙을 적용한다.
사용: 각 WG phase-1/jsonld/submitter_roles.py에서 공개 함수를 가져온다.
LLM 호출: 없음.

역할 뒤의 괄호·대시로 구분한 값은 소속 회사로 읽는다. 역할만 적힌 값은
회사로 생성하지 않는다. 모든 WG의 회사 별칭 처리와 TDoc 제출자 생성에
같은 규칙을 적용하며, 해석할 수 없는 값은 호출자의 후속 처리를 위해 보존한다.
"""
import re
from typing import List

_ROLE = (r"(?:rapporteurs?|moderators?|editors?|coordinators?|conven[eo]rs?"
         r"|feature\s+leads?|chair(?:man|men|person|persons|s)?)")

# 회사 이름 안에 이 낱말이 있으면 그 칸은 역할 표기다(01 의 회사 이름 거르기도 이것을 쓴다).
ROLE_WORD = re.compile(rf"\b{_ROLE}\b", re.IGNORECASE)

# 역할 앞에 붙는 수식어. 역할 낱말을 뺀 뒤 이것만 남은 칸은 회사가 아니다.
_QUALIFIERS = {
    "vice", "co", "session", "ad", "hoc", "adhoc", "wi", "si", "swi", "tr", "ts", "cr",
    "document", "summary", "email", "discussion", "disc", "offline", "online",
    "wg", "tsg", "ran", "the", "of", "for",
}
_WG_TOKEN = re.compile(r"(?:ran|wg|r)\d", re.IGNORECASE)

_PAREN_TRAILING = re.compile(r"(?P<c>[^()]+?)\s*\((?P<r>[^()]*)\)?")
_PAREN_LEADING = re.compile(r"(?P<r>[^()]*?)\s*\((?P<c>[^()]*)\)?")
_CLOSE_ONLY = re.compile(rf"(?P<r>[^()]*?\b{_ROLE})\s+(?P<c>[^()]+?)\s*\)", re.IGNORECASE)
_DASH_TRAILING = re.compile(rf"(?P<c>.+?)\s*[-–:]\s*(?P<r>[^-–:()]*\b{_ROLE})", re.IGNORECASE)
_DASH_LEADING = re.compile(rf"(?P<r>[^-–:()]*\b{_ROLE})\s*[-–:]\s*(?P<c>.+)", re.IGNORECASE)
_SPACE_TRAILING = re.compile(rf"(?P<c>.+?)\s+(?P<r>(?:(?:vice|co)\s*-?\s*)?{_ROLE})", re.IGNORECASE)
# 구분 부호 없이 `X Chair` 로 붙은 칸의 X 는 대개 그 자리를 둔 기구 · 회의 이름이다(`RAN1 Chair` ·
# `ETSI TC ITS Chair` · `Main Session Chair`). 회사(`<회사> Session Chair`)와 가를 수 없으므로 의장
# 꼴은 빈칸 붙임에서 벗기지 않는다. 괄호 · 대시로 딸린 의장(`Session chair (Huawei)`)은 벗긴다.
_CHAIR = re.compile(r"\bchair", re.IGNORECASE)


def _tidy(text: str) -> str:
    """괄호 꼴을 둥근 괄호로 맞추고, 끝에 남은 밑줄 · 공백과 겹쳐 닫힌 괄호를 걷는다
    (`Moderator (ZTE}` · `Huawei (rapporteur))`). 여는 괄호가 아예 없는 `Moderator ZTE)` 의
    닫는 괄호는 남긴다. 그 괄호가 역할 뒤에 회사가 온다는 표지다."""
    text = text.translate(str.maketrans("[{]}", "(())")).strip().rstrip("_").strip()
    while "(" in text and text.endswith(")") and text.count(")") > text.count("("):
        text = text[:-1].rstrip()
    return text


def split_source_parts(text: str) -> List[str]:
    """괄호 밖 쉼표에서만 Source를 나누고 이름 안의 문자는 그대로 둡니다."""
    parts, start, depth = [], 0, 0
    for index, char in enumerate(text):
        if char == '(':
            depth += 1
        elif char == ')':
            depth = max(0, depth - 1)
        elif char == ',' and depth == 0:
            if part := text[start:index].strip():
                parts.append(part)
            start = index + 1
    if part := text[start:].strip():
        parts.append(part)
    return parts


def is_role_only(text: str) -> bool:
    """역할 낱말과 수식어만 있고 회사로 읽을 낱말이 없는가."""
    rest = ROLE_WORD.sub(" ", text)
    tokens = re.findall(r"[^\W_]+", rest)
    return all(t.lower() in _QUALIFIERS or _WG_TOKEN.fullmatch(t) for t in tokens)


def _company(text: str) -> List[str]:
    text = text.strip()
    if not text or is_role_only(text):
        return []
    return [text]


def unwrap_roles(part: str) -> List[str]:
    """쉼표로 나눈 Source 조각 하나에서 회사 이름 목록을 돌려준다.

    역할 표기가 없으면 `[part]`, 역할만 있으면 `[]`. 역할 괄호 안의 회사 목록
    (`Moderators (ZTE, Apple)`)은 쉼표로 다시 나눠 하나씩 같은 규칙을 건다.
    """
    text = _tidy(part)
    if not ROLE_WORD.search(text):
        return [part.strip()] if part.strip() else []
    if is_role_only(text):
        return []

    m = _PAREN_TRAILING.fullmatch(text)
    if m and ROLE_WORD.search(m["r"]) and not ROLE_WORD.search(m["c"]):
        return _company(m["c"])

    m = _PAREN_LEADING.fullmatch(text)
    if m and ROLE_WORD.search(m["r"]):
        found = []
        for piece in m["c"].split(","):
            for name in unwrap_roles(piece):
                if name not in found:
                    found.append(name)
        return found

    m = _CLOSE_ONLY.fullmatch(text)
    if m and not ROLE_WORD.search(m["c"]):
        return _company(m["c"])

    m = _DASH_TRAILING.fullmatch(text)
    if m and not ROLE_WORD.search(m["c"]):
        return _company(m["c"])

    m = _DASH_LEADING.fullmatch(text)
    if m and not ROLE_WORD.search(m["c"]):
        return _company(m["c"])

    m = _SPACE_TRAILING.fullmatch(text)
    if m and not ROLE_WORD.search(m["c"]) and not _CHAIR.search(m["r"]):
        return _company(m["c"])

    return [part.strip()]
