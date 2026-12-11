#!/usr/bin/env python3
"""
WG 식별자를 키로 쓰는 조회 테이블의 중복 키와 번호 불일치를 검사한다.

AST에서 WG 키가 둘 이상인 dict 리터럴을 찾아, 같은 키의 중복 선언과
키·값의 WG 번호를 대조한다. 예를 들어 중복된 "RAN4" 키와
"RAN1": "TSGR4_" 항목을 보고한다. Python이 dict를 생성하기 전의 AST를
검사하므로, 중복 키로 덮어써진 항목도 확인할 수 있다.

wg_defaults_audit.py의 기본 WG·포트·컬렉션 검사와 함께 사용한다.
이 검사는 값에 포함된 WG 번호 표기를 비교하며 테이블 이름에 의존하지 않는다.

기본 검사 범위는 축 레지스트리에 선언된 TSG의 실제 스크립트 디렉터리다.
`--path`는 지정한 디렉터리만 검사하고, `--wg`는 해당 WG 경로만 선택한다.
기본 디렉터리나 WG 선택 결과가 비면 종료 코드 2를 반환한다.

사용:
  python3 check_wg_table_integrity.py
  python3 check_wg_table_integrity.py --wg RAN3
  python3 check_wg_table_integrity.py --path scripts/tsg/RAN/email
  python3 check_wg_table_integrity.py --json
  python3 check_wg_table_integrity.py --strict     # 위반 시 exit 1
"""

import argparse
import ast
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

# 3GPP WG 식별자 형태: 계열(RAN/SA/CT) + 번호. 번호만 비교하므로 계열은 확장에 열려 있다.
WG_KEY_RE = re.compile(r"^(RAN|SA|CT)([1-9]\d?)$")

# 값 안에서 WG 번호를 지목하는 토큰. 계열별 관용 표기를 모두 본다.
#   TSGR4_ / RAN4 / ran4 / R4- / WG4_ / S2_ / C1_
#
# 번호 뒤 경계는 \b 가 아니라 (?!\d) 로 본다. `_` 는 word 문자라 \b 가 성립하지
# 않으므로 \bran([1-9]\d?)\b 는 "ran4_tdoc_chunks" 를 통째로 놓친다. 놓치면 값에서
# WG 번호가 하나도 안 나와 check_file() 의 값-오염 검사가 그 항목을 건너뛰므로,
# {"RAN1": "ran4_tdoc_chunks"} 류의 컬렉션 맵 오염이 검출되지 않는다.
# (?!\d) 는 "RAN1" 이 "RAN12" 안에서 잘못 잡히는 것도 그대로 막는다.
VALUE_WG_TOKENS = [
    re.compile(r"TSGR([1-9]\d?)_"),
    re.compile(r"\bRAN([1-9]\d?)(?!\d)"),
    re.compile(r"\bran([1-9]\d?)(?!\d)"),
    re.compile(r"\bR([1-9]\d?)-"),
    re.compile(r"\bWG([1-9]\d?)_"),
    re.compile(r"\b[SC]([1-9]\d?)[_-]"),
]


def wg_number(key: str) -> str | None:
    m = WG_KEY_RE.match(key)
    return m.group(2) if m else None


def value_wg_numbers(value: str) -> set[str]:
    found = set()
    for pat in VALUE_WG_TOKENS:
        found.update(pat.findall(value))
    return found


def wg_keyed_tables(tree: ast.Module):
    """WG 식별자를 키로 쓰는 dict 리터럴을 발견해 (이름, 노드, 리터럴키) 로 낸다."""
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Assign, ast.AnnAssign)) or not isinstance(node.value, ast.Dict):
            continue
        target = node.targets[0] if isinstance(node, ast.Assign) else node.target
        name = getattr(target, "id", None)
        if not name:
            continue
        # ** 언팩이 섞인 dict 는 리터럴 키 수와 항목 수가 어긋나므로 대상에서 제외한다.
        if any(k is None for k in node.value.keys):
            continue
        literal_keys = [k.value for k in node.value.keys
                        if isinstance(k, ast.Constant) and isinstance(k.value, str)]
        if len(literal_keys) != len(node.value.keys):
            continue
        wg_keys = [k for k in literal_keys if wg_number(k)]
        # WG 키가 2개 미만이면 다중 WG 테이블이 아니다(자기 WG 단일 항목 = 정상 패턴).
        if len(wg_keys) < 2:
            continue
        yield name, node, literal_keys


def self_consistent_value_lines(tree: ast.Module) -> set[int]:
    """값에 키와 같은 WG 번호가 포함된 항목의 줄 번호를 반환한다.

    기본 WG 감사에서 다중 WG 테이블의 정상 항목을 제외할 때 사용한다.
    중복 키와 번호 불일치 검사는 check_file()이 수행한다.
    """
    lines = set()
    for _name, node, _keys in wg_keyed_tables(tree):
        for k, v in zip(node.value.keys, node.value.values):
            if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
                continue
            if not (isinstance(v, ast.Constant) and isinstance(v.value, str)):
                continue
            num = wg_number(k.value)
            if num and num in value_wg_numbers(v.value):
                lines.add(v.lineno)
    return lines


def check_file(path: Path) -> list[dict]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError) as e:
        return [{"kind": "PARSE_ERROR", "file": str(path.relative_to(PROJECT_ROOT)),
                 "line": 0, "table": "", "detail": str(e)}]

    issues = []
    rel = str(path.relative_to(PROJECT_ROOT))
    for name, node, literal_keys in wg_keyed_tables(tree):
        # A. 중복 키 — dict 가 조용히 앞 항목을 버린다.
        for key in dict.fromkeys(literal_keys):
            count = literal_keys.count(key)
            if count > 1:
                issues.append({
                    "kind": "DUPLICATE_KEY", "file": rel, "line": node.lineno, "table": name,
                    "detail": f'"{key}" {count}회 — 중복 키가 앞 항목을 삭제 (리터럴 {len(literal_keys)}개 → dict {len(set(literal_keys))}개)',
                })

        # B. 값 오염 — 키가 지목한 WG 와 값이 담은 WG 가 불일치.
        try:
            table = ast.literal_eval(node.value)
        except (ValueError, TypeError):
            continue
        for key, value in table.items():
            num = wg_number(key) if isinstance(key, str) else None
            if not num or not isinstance(value, str):
                continue
            nums = value_wg_numbers(value)
            if nums and num not in nums:
                issues.append({
                    "kind": "VALUE_CONTAMINATION", "file": rel, "line": node.lineno, "table": name,
                    "detail": f'"{key}" -> "{value}" — 값이 WG {"/".join(sorted(nums))} 를 지목 (키는 WG {num})',
                })
    return issues


def population(roots: list[Path]) -> str:
    """보고서에 표시할 검사 디렉터리의 저장소 상대 경로를 반환한다."""
    return " · ".join(str(r.relative_to(PROJECT_ROOT)) for r in roots)


def default_roots() -> list[Path]:
    """축 레지스트리의 TSG 중 스크립트 디렉터리가 존재하는 경로를 반환한다."""
    return [d for d in (axis.tree_path("scripts", tsg=t, track=None, root=PROJECT_ROOT)
                        for t in axis.VALID_TSGS) if d.is_dir()]


def main() -> int:
    parser = argparse.ArgumentParser(description="WG-키 룩업 테이블 무결성 검사")
    parser.add_argument("--path", help="검사 대상 트리 하나만 보도록 좁힌다 "
                                       "(기본: 축이 선언한 TSG 별 스크립트 트리 전부)")
    parser.add_argument("--wg", help="특정 WG 의 자리만 (예: RAN3)")
    parser.add_argument("--json", action="store_true", help="JSON 출력")
    parser.add_argument("--strict", action="store_true", help="위반 시 exit 1")
    args = parser.parse_args()

    if args.path:
        roots = [PROJECT_ROOT / args.path]
        if not roots[0].is_dir():
            print(f"[ERROR] 대상 디렉토리 없음: {roots[0]}")
            return 2
    else:
        roots = default_roots()
        if not roots:
            print("[ERROR] 검사 대상 트리 0건 — 축이 선언한 TSG "
                  f"({', '.join(axis.VALID_TSGS)}) 중 스크립트 트리를 가진 것이 없습니다.")
            return 2

    files = sorted(f for root in roots for f in root.rglob("*.py")
                   if "__pycache__" not in f.parts)
    if args.wg:
        files = [f for f in files if args.wg in f.relative_to(PROJECT_ROOT).parts]
        if not files:
            # 선택한 WG에 검사할 파일이 없으면 종료 코드 2를 반환한다.
            print(f"[ERROR] --wg {args.wg} 에 해당하는 파일 0건 — 모집단: {population(roots)}")
            return 2

    issues = []
    for f in files:
        issues.extend(check_file(f))

    if args.json:
        print(json.dumps({"roots": [str(r.relative_to(PROJECT_ROOT)) for r in roots],
                          "scanned": len(files), "issues": issues},
                         ensure_ascii=False, indent=2))
    else:
        print(f"\n대상: {population(roots)} — 파일 {len(files)}개 스캔")
        if not issues:
            print("  위반 없음")
        else:
            by_kind: dict[str, list[dict]] = {}
            for i in issues:
                by_kind.setdefault(i["kind"], []).append(i)
            for kind, items in sorted(by_kind.items()):
                print(f"\n  [{kind}] {len(items)}건")
                for i in items:
                    print(f"    {i['file']}:{i['line']}  {i['table']}")
                    print(f"      | {i['detail']}")
        print(f"\n총 위반: {len(issues)}건")

    if args.strict and issues:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
