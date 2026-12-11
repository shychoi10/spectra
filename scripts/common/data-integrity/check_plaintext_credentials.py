#!/usr/bin/env python3
"""소스의 평문 자격증명과 환경변수 기본값을 검사한다.

자격증명 값이 소스에 포함되는지 문자열로 대조하고, Python AST에서 환경변수 조회의
비어 있지 않은 기본값을 검사한다. 선언된 재현 아티팩트와 운용 소스를 나눠 집계한다.
재현 아티팩트의 값이 운용 비밀과 같으면 경고하며 strict 모드에서는 실패로 판정한다.
추적된 .env도 실패로 판정한다. 결과에는 자격증명 값 대신 이름과 파일 위치를 표시한다."""

from __future__ import annotations

import ast
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common import credentials  # noqa: E402

#: 자격증명 포함 여부를 검사할 코드·문서 디렉터리.
ROOTS = ("scripts", "docs", "ontology", ".github")

#: 선언 예외 — 제3자 기계에서 도는 재현 아티팩트(위 docstring 의 근거).
ARTIFACT_PREFIXES = ("scripts/publication/paper/", "docs/publication/")

#: 텍스트로 읽어 검사할 확장자.
SUFFIXES = {".py", ".sh", ".md", ".yml", ".yaml", ".json", ".cfg", ".ini", ".toml", ".txt"}

#: 환경변수 기본값 검사는 실행 코드에 적용한다. 문서의 설명용 예시는 제외한다.
CODE_SUFFIXES = {".py", ".sh"}

#: 설치 패키지·캐시·Git 내부 파일은 검사 대상에서 제외한다.
SKIP_DIRS = {"__pycache__", ".venv", "venv", "node_modules", ".git", ".mypy_cache", ".pytest_cache"}

#: 비어 있지 않은 자격증명 기본값을 탐지한다. 빈 문자열은 자격증명 값으로 보지 않는다.
FALLBACK_RE = re.compile(
    r"""os\.(?:environ\.get|getenv)\(\s*["']([A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY|APIKEY)[A-Z0-9_]*)["']\s*,\s*["']([^"']+)["']"""
)

#: 비밀값 대신 사용자 이름을 담는 환경변수는 제외한다.
NOT_SECRET = {"NEO4J_USER", "NEO4J_USERNAME"}


def python_fallbacks(rel: str, text: str) -> list[tuple[str, int, str, str]]:
    """여러 줄 호출도 검사하고, 주석·문자열의 예시는 코드와 구분한다."""
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        raise ValueError(f"Cannot parse Python source: {rel}:{exc.lineno}") from exc
    hits = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_getenv = (isinstance(func, ast.Attribute) and func.attr == "getenv"
                     and isinstance(func.value, ast.Name) and func.value.id == "os")
        is_environ_get = (isinstance(func, ast.Attribute) and func.attr == "get"
                          and isinstance(func.value, ast.Attribute) and func.value.attr == "environ"
                          and isinstance(func.value.value, ast.Name) and func.value.value.id == "os")
        if not (is_getenv or is_environ_get):
            continue
        keywords = {keyword.arg: keyword.value for keyword in node.keywords}
        key = node.args[0] if node.args else keywords.get("key")
        default = node.args[1] if len(node.args) > 1 else keywords.get("default")
        if (isinstance(key, ast.Constant) and isinstance(key.value, str)
                and re.fullmatch(r"[A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY|APIKEY)[A-Z0-9_]*", key.value)
                and isinstance(default, ast.Constant) and isinstance(default.value, str) and default.value):
            hits.append((rel, node.lineno, key.value, default.value))
    return sorted(hits, key=lambda hit: hit[1])


def walk_population() -> list[Path]:
    files: list[Path] = []
    def traversal_failed(error: OSError) -> None:
        raise error

    for root in ROOTS:
        base = PROJECT_ROOT / root
        try:
            mode = base.stat().st_mode
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(mode):
            raise ValueError(f"Population root is not a directory: {root}")
        for directory, dirs, names in os.walk(base, onerror=traversal_failed):
            dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
            for name in sorted(names):
                p = Path(directory) / name
                if p.suffix in SUFFIXES:
                    if not stat.S_ISREG(p.stat().st_mode):
                        raise ValueError(f"Population source is not a regular file: {p.relative_to(PROJECT_ROOT)}")
                    files.append(p)
    return sorted(files)


def tracked_paths() -> set[str]:
    out = subprocess.run(["git", "-C", str(PROJECT_ROOT), "ls-files", "-z"],
                         capture_output=True, text=True)
    if out.returncode != 0:
        raise ValueError("Cannot observe git-tracked paths")
    return {s for s in out.stdout.split("\0") if s}


def is_artifact(rel: str) -> bool:
    return any(rel.startswith(pre) for pre in ARTIFACT_PREFIXES)


def scan_text(
    rel: str, text: str, suffix: str, secrets: dict[str, str]
) -> tuple[list[tuple[str, int, str]], list[tuple[str, int, str, str]]]:
    """파일 본문에서 자격증명 값 포함 여부와 Python 환경변수 기본값 조건을 각각 검사한다."""
    dups: list[tuple[str, int, str]] = []
    shapes: list[tuple[str, int, str, str]] = []
    code_pop = suffix in CODE_SUFFIXES
    if suffix == ".py":
        shapes = python_fallbacks(rel, text)
    for i, line in enumerate(text.splitlines(), 1):
        for name, value in secrets.items():
            if value in line:
                dups.append((rel, i, name))
        if not code_pop or suffix == ".py":
            continue
        for m in FALLBACK_RE.finditer(line):
            shapes.append((rel, i, m.group(1), m.group(2)))
    return dups, shapes


def selftest() -> int:
    """합성 소스에서 평문 자격증명과 기본값을 검출하고, 허용된 접근자·주석·문자열은 제외하는지 확인한다."""
    secrets = {"NEO4J_PASSWORD": "s3cr3t-selftest"}
    fails = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal fails
        if not ok:
            fails += 1
        print(f"   {'✅' if ok else '🔴'} {name}" + (f" — {detail}" if detail else ""))

    print("── 위반으로 검출할 합성 사례")
    for label, src in [
        ("환경변수 읽기 + 기본값", 'AUTH = ("neo4j", os.environ.get("NEO4J_PASSWORD", "평문"))'),
        ("getenv + 기본값", 'pw = os.getenv("NEO4J_PASSWORD", "평문")'),
        ("이름이 TOKEN 계열", 'x = os.environ.get("SLACK_TOKEN", "평문")'),
        ("여러 줄 호출", 'x = os.getenv(\n "SLACK_TOKEN",\n "평문"\n)'),
        ("키워드 기본값", 'x = os.environ.get(key="SLACK_TOKEN", default="평문")'),
    ]:
        _d, s = scan_text("x.py", src, ".py", secrets)
        check(f"기본값 꼴({label})", s != [], f"{len(s)}건")
    _d, _s = scan_text("x.py", 'PW = "s3cr3t-selftest"', ".py", secrets)
    check("값 복제 — 정본의 값이 문자 그대로", _d != [], f"{len(_d)}건")

    print("── 허용할 접근자·주석·문자열 사례")
    for label, src in [
        ("정본 접근자", 'AUTH = credentials.neo4j_auth()'),
        ("기본값 없는 읽기", 'pw = os.environ.get("NEO4J_PASSWORD")'),
        ("빈 기본값", 'pw = os.environ.get("NEO4J_PASSWORD", "")'),
        ("docstring 이 결함 꼴을 인용", '"""os.environ.get("NEO4J_PASSWORD", "평문") 이 결함이다"""'),
        ("주석이 결함 꼴을 인용", '# os.environ.get("NEO4J_PASSWORD", "평문") 은 두 번째 정본이다'),
        ("테스트 입력에 포함된 실패 예시", 'SAMPLES = [\'pw = os.getenv("NEO4J_PASSWORD", "평문")\']'),
    ]:
        _d, s = scan_text("x.py", src, ".py", secrets)
        check(f"{label}", s == [], f"{len(s)}건")
    _d, s = scan_text("x.md", 'os.environ.get("NEO4J_PASSWORD", "평문")', ".md", secrets)
    check("산문(.md)은 환경변수 기본값 검사의 대상이 아니다", s == [], f"{len(s)}건")

    print(f"\n{'[PASS]' if not fails else '🔴'} 합성 검사 — 실패 {fails}건")
    return 1 if fails else 0


def _main() -> int:
    strict = "--strict" in sys.argv
    if "--selftest" in sys.argv:
        return selftest()

    secrets = {k: v for k, v in credentials.env_file_values().items()
               if v and k not in NOT_SECRET}
    if not secrets:
        print("🔴 정본 `.env` 에서 비밀값을 하나도 읽지 못했다 — 이 검사는 판정할 수 없다.")
        print("   값이 없는 것을 「위반 0」 으로 읽으면 분모가 0 인 통과가 된다.")
        return 1

    # `.env` 가 추적되면 이 검사가 지키려는 것이 이미 없다.
    tracked = tracked_paths()
    env_tracked = ".env" in tracked

    dup_ops: list[tuple[str, int, str]] = []
    dup_artifact: list[tuple[str, int, str]] = []
    shape_ops: list[tuple[str, int, str, str]] = []
    shape_artifact: list[tuple[str, int, str, str]] = []
    files = walk_population()
    if not files:
        raise ValueError("No source files observed in the declared population")
    for p in files:
        rel = str(p.relative_to(PROJECT_ROOT))
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ValueError(f"Cannot read source: {rel}") from exc
        if not text:
            continue
        dups, shapes = scan_text(rel, text, p.suffix, secrets)
        if is_artifact(rel):
            dup_artifact.extend(dups)
            shape_artifact.extend(shapes)
        else:
            dup_ops.extend(dups)
            shape_ops.extend(shapes)

    hit_files = {r for r, _, _ in dup_ops} | {r for r, _, _, _ in shape_ops}
    n_tracked_ops = len(hit_files & tracked)

    print(f"[plaintext_credentials] 검사 파일 {len(files)}개 "
          f"(추적 {len([p for p in files if str(p.relative_to(PROJECT_ROOT)) in tracked])}) · "
          f"정본 비밀 {len(secrets)}종")
    print(f"  운용 코드 — 값 복제 {len(dup_ops)}건 · 기본값 꼴 {len(shape_ops)}건 "
          f"(파일 {n_tracked_ops}개이 추적 대상)")
    print(f"  선언 예외(재현 아티팩트) — 값 복제 {len(dup_artifact)}건 · "
          f"기본값 꼴 {len(shape_artifact)}건")

    failed = False

    if env_tracked:
        print("\n🔴 `.env` 가 git 에 추적된다 — 정본을 저장소 밖에 두는 전제가 깨졌다.")
        failed = True

    if dup_ops:
        print("\n🔴 값 복제 — 정본의 비밀값이 운용 코드에 문자 그대로 적혀 있다")
        for rel, ln, name in dup_ops[:40]:
            print(f"   {rel}:{ln}  ({name})")
        if len(dup_ops) > 40:
            print(f"   … 외 {len(dup_ops) - 40}건")
        failed = True

    if shape_ops:
        print("\n🔴 기본값 꼴 — 소스에 비어 있지 않은 자격증명 기본값이 있다. "
              "`from common import credentials` 의 접근자로 옮긴다")
        for rel, ln, name, _val in shape_ops[:40]:
            print(f"   {rel}:{ln}  os.environ.get(\"{name}\", …)")
        if len(shape_ops) > 40:
            print(f"   … 외 {len(shape_ops) - 40}건")
        failed = True

    if dup_artifact:
        print("\n⚠️  선언 예외의 전제가 깨졌다 — 재현 아티팩트가 든 값이 "
              "**이 호스트의 운용 비밀과 같다**.")
        print("   아티팩트는 제3자 기계에서 도는 것이 존재 이유라 값을 적는 것 자체는 "
              "결함이 아니다.")
        print("   운영 자격증명과 재현 예시의 중복을 확인하고 운영 자격증명의 교체 절차를 따른다.")
        names = sorted({n for _, _, n in dup_artifact})
        rels = sorted({r for r, _, _ in dup_artifact})
        print(f"   걸린 비밀 {names} · 파일 {len(rels)}개")
        if strict:
            failed = True

    if not failed:
        print("\n[PASS] 운용 코드에 비밀값 평문·기본값 꼴 0건")
    return 1 if failed else 0


def main() -> int:
    try:
        return _main()
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"[FAIL] Credential observation failed: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
