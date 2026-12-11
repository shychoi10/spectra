#!/usr/bin/env python3
"""check_wg_example_fidelity.py — WG 스크립트의 실행 예시를 검사한다.

WG별 진입점은 공통 구현과 해당 WG의 설정·처리 규칙을 조합한다.
이를 수정할 때 docstring의 실행 예시에 다른 WG 이름이 남을 수 있다.
예를 들어 "RAN4 스크립트를 RAN1 데이터에 실행"하는 안내가 남을 수 있다.
기본값과 예시의 WG 가 다르면 예시대로 실행할 때 다른 WG 의 데이터를 처리하게 된다.

검출 기준은 **명령줄 인자 값**이다. 다른 WG 를 산문으로 언급하는 것은 정상이다
(예: "RAN4 BS test + RAN5 UE test", "RAN1 Phase-7 파서의 구조를 참고").
명령줄에 사용되는 다음 세 형태만 검사한다.

  · 회의 식별자   RANm#NNN
  · WG 선택 인자  --wg RANm
  · 컬렉션 접두사 ranm_

검사 범위는 모듈 docstring과 argparse의 help/epilog/description이다.
모듈 docstring 과 description/epilog 는 명시적 실행 명령과 이어쓰기 줄만 검사한다.
개별 인자 help 는 인자 값 자체를 안내하므로 회의 번호 등 단독 예시도 검사한다.
원본 자료의 회의 번호와 파일명을 설명하는 산문, 코드 주석은 실행 예시로 보지 않는다.

면제 목록은 없다. 이 파일은 검출 패턴을 메타변수(RANm#NNN)로 설명하므로 스스로
위반에 해당하지 않는다. 파일명에 따른 면제를 추가하면 같은 파일명을 이용해
검사를 우회할 수 있다.
"""
import argparse
import ast
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

#: 이 게이트가 판정하는 TSG. **사유**: WG 스크립트 트리가 아직 RAN 에만 놓여 있다.
#: 다른 TSG 의 스크립트 트리가 생기면 이름을 추가한다. WG 목록과 패턴은 다시 정의하지 않는다.
COVERED_TSGS = ("RAN",)
_WGS = list(axis.wgs_in(COVERED_TSGS))
#: 패턴은 레지스트리로부터 생성한다. WG 이름을 하드코딩하면 목록 확장 후
#: 새 WG 의 예시가 검사 대상에서 누락될 수 있다.
_ALT = "|".join(re.escape(w) for w in _WGS)
_ALT_LOWER = "|".join(re.escape(w.lower()) for w in _WGS)

WG_DIR = re.compile(rf"({_ALT})$")
PATTERNS = [
    ("회의 식별자", re.compile(rf"\b({_ALT})#[0-9]")),
    ("--wg 인자", re.compile(rf"--wg[= \t]+({_ALT})\b")),
    ("컬렉션 접두사", re.compile(rf"\b({_ALT_LOWER})_")),
]
OPERATOR_KWARGS = ("help", "epilog", "description")

# Python/shell invocation, executable script, argument fragment, or shell prompt
# establishes command context. A meeting number alone does not.
_INTERPRETER_COMMAND = re.compile(
    r"(?<![\w./-])(?:[^\s`]+/)?(?:python(?:[0-9]+(?:\.[0-9]+)*)?|sh|bash|dash|zsh|ksh|fish)\s+"
    r"(?:(?:-[^\s`]+)\s+)*(?:-m\s+[^\s`]+|[^\s`]+\.(?:py|sh)(?=\s|`|$)|\\\s*$)"
)
_SCRIPT_COMMAND = re.compile(
    rf"^\s*(?:(?:Usage|사용법)\s*:\s*)?`?(?:"
    rf"(?:\./|/)[^\s`]+\.(?:py|sh)(?=\s|`|$)|"
    rf"[\w.-]+\.(?:py|sh)\s+(?=\[?-{{1,2}}|(?:{_ALT})#))",
    re.IGNORECASE,
)
_SHELL_COMMAND = re.compile(r"^\s*(?:\([^\n)]+\)\s*)?\$\s*\S")
_ARGUMENT_FRAGMENT = re.compile(r"^\s*`?\[?--[A-Za-z][\w-]*(?:[=\s]|$)")


def _command_lines(text: str):
    """Yield command and explicit continuation lines, preserving source offsets."""
    continued = False
    for offset, line in enumerate(text.splitlines()):
        interpreter = _INTERPRETER_COMMAND.search(line)
        explicit = (_SCRIPT_COMMAND.search(line) or _SHELL_COMMAND.search(line)
                    or _ARGUMENT_FRAGMENT.search(line))
        command = continued or interpreter is not None or explicit
        if command:
            start = interpreter.start() if interpreter is not None and not continued and not explicit else 0
            yield offset, line[start:]
        continued = bool(command and line.rstrip().endswith("\\"))


def _where(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(p)


def _own_wg(path: Path):
    for part in path.parts:
        m = WG_DIR.fullmatch(part)
        if m:
            return m.group(1)
    return None


def _operator_spans(tree: ast.AST):
    """운영자 문자열의 (시작줄, 원문, 명령문만 검사 여부) 목록."""
    spans = []
    body = getattr(tree, "body", [])
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        spans.append((body[0].lineno, body[0].value.value, True))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg in OPERATOR_KWARGS and isinstance(kw.value, ast.Constant) \
                    and isinstance(kw.value.value, str):
                spans.append((kw.value.lineno, kw.value.value, kw.arg != "help"))
    return spans


def scan(scripts_root: Path):
    violations = []
    files = 0
    for path in sorted(scripts_root.rglob("*.py")):
        own = _own_wg(path)
        if own is None:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError) as exc:
            raise ValueError(f"WG 스크립트 읽기·파싱 실패: {_where(path)}: {exc}") from exc
        files += 1
        for lineno, text, command_only in _operator_spans(tree):
            lines = _command_lines(text) if command_only else enumerate(text.splitlines())
            for offset, line in lines:
                for label, pattern in PATTERNS:
                    for m in pattern.finditer(line):
                        if m.group(1).upper() != own:
                            violations.append((
                                _where(path), lineno + offset, own, label,
                                m.group(0), line.strip()[:100],
                            ))
    return files, violations


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scripts", default=str(PROJECT_ROOT / "scripts"),
                    help="검사할 트리 (기본: 저장소의 스크립트 트리 — WG는 "
                         "경로에서 식별하므로 TSG를 이름으로 지정하지 않는다)")
    args = ap.parse_args()

    root = Path(args.scripts)
    if not root.is_dir():
        print(f"❌ 검사 대상 트리가 없거나 디렉토리가 아닙니다: {root}")
        return 1

    try:
        files, violations = scan(root)
    except (OSError, ValueError) as exc:
        print(f"❌ 검사 입력을 확인할 수 없습니다: {exc}")
        return 1
    print(f"검사: WG 스크립트 {files}개 (레지스트리 WG {len(_WGS)}: {', '.join(_WGS)})")
    if files == 0:
        print("SKIP: 읽은 WG 스크립트가 0개이므로 사용 예시는 무판정이다")
        return 0
    if not violations:
        print("✅ 사용 예시가 모두 자기 WG 를 가리킨다")
        return 0

    print(f"❌ 다른 WG 를 인자 값으로 사용하는 예시 {len(violations)}건 "
          f"(파일 {len({v[0] for v in violations})}개)")
    for where, lineno, own, label, token, line in violations:
        print(f"  {where}:{lineno} [{own} 스크립트 · {label}] {token}")
        print(f"      {line}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
