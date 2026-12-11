"""VDB 적재 함수의 청크 제외 기록과 입력·처리 건수 비교를 검사한다.

## 무엇을 막는가

적재 함수의 `continue` 전에 집계나 기록이 없으면 제외된 항목을 처리 결과에서
확인하기 어렵다. 이 검사는 같은 실행 범위의 AST를 읽어 제외 기록과 건수 비교가
있는지 확인한다. 실제 입력과 컬렉션의 일치 여부는 별도의 실행 검증에서 확인한다.

그래서 두 가지를 요구한다.

1. **제외 전에 기록 문장이 있다** — 적재 함수 안의 `continue` 앞에는 같은
   블록의 `+=`, `append`/`add`, 출력 또는 로그 호출이 하나 이상 있어야 한다.
2. **입력 수와 처리 결과의 합을 비교한다** — 적재기는 "입력 청크 수"와
   "적재 수 + 제외 수"를 비교해야 합니다. 각 수를 집계하기만 하면 처리 결과에서
   빠진 항목을 검출할 수 없습니다.

## 왜 정적 검사인가

적재 경로를 직접 실행하면 Qdrant와 임베딩 모델이 필요하다. 정적 검사는 이 자원을
호출하지 않고 소스의 제외·기록·비교 조건을 확인한다. AST 패턴 검사이므로 실제
실행 경로의 모든 집계 오류를 판정하는 것은 아니다.

## 반증 가능성

`--selfcheck`는 실제 적재기 소스를 메모리에서 수정해 집계·비교 문장이 없는
경우를 검출하는지 확인한다. 기대한 결함을 검출하지 못하면 종료 코드 1을 반환한다.
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
LOADER_GLOB = "scripts/tsg/RAN/*/*/phase-*/qdrant/*.py"

# 제외 기록으로 인정하는 목록 추가·출력·로그 호출 이름.
_TELL_CALLS = ("append", "add", "print", "info", "warning", "error", "debug")


def _scope_nodes(tree: ast.AST):
    """Walk one executable scope; nested functions and classes have their own."""
    yield tree
    for child in ast.iter_child_nodes(tree):
        if not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            yield from _scope_nodes(child)


def _loader_files(root: Path) -> list[Path]:
    return sorted(p for p in root.glob(LOADER_GLOB) if "load" in p.name)


def _upserting_functions(tree: ast.AST) -> list[ast.FunctionDef]:
    """포인트를 실제로 컬렉션에 넣는 함수. 이 안이 검사 범위다.

    파일을 선택하는 함수의 `continue`는 이 검사의 대상이 아니다. 선택 파일의
    완전성과 포인트 적재 건수는 서로 다른 검사이므로 구분한다.
    """
    out = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for c in _scope_nodes(fn):
            if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) \
                    and "upsert" in c.func.attr.lower():
                out.append(fn)
                break
    return out


def _is_named(block: list[ast.stmt]) -> bool:
    """블록에 집계 증가, 목록 추가 또는 출력·로그 호출이 있는지 반환한다."""
    for st in block:
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(st, ast.AugAssign) and isinstance(st.op, ast.Add):
            return True
        for c in _scope_nodes(st):
            if isinstance(c, ast.Call):
                name = c.func.attr if isinstance(c.func, ast.Attribute) else \
                       getattr(c.func, "id", "")
                if name in _TELL_CALLS:
                    return True
    return False


def _unnamed_drops(tree: ast.AST) -> list[int]:
    """적재 함수에서 앞선 기록문이 없는 continue의 행 번호를 반환한다."""
    out: list[int] = []
    for fn in _upserting_functions(tree):
        for owner in _scope_nodes(fn):
            for field in ("body", "orelse", "finalbody"):
                block = getattr(owner, field, None)
                if not isinstance(block, list):
                    continue
                if not any(isinstance(st, ast.Continue) for st in block):
                    continue
                drop = next(i for i, st in enumerate(block) if isinstance(st, ast.Continue))
                if _is_named(block[:drop]):
                    continue
                out.append(block[drop].lineno)
    return sorted(set(out))


def _drops_at_all(tree: ast.AST) -> bool:
    """제외 경로가 있는 적재 함수에 입력·처리 건수 대조를 요구합니다."""
    for fn in _upserting_functions(tree):
        if any(isinstance(n, ast.Continue) for n in _scope_nodes(fn)):
            return True
    return False


def _has_balance_check(tree: ast.AST) -> bool:
    """적재·제외 건수의 합과 입력 건수를 비교하는 식이 있는지 반환한다.

    합을 변수에 저장한 형태도 실제 대입식을 확인해 인정한다.

    합에는 제외 건수를 `+=`로 집계하는 변수가 하나 이상 포함돼야 합니다.
    제외 사유가 한 종류인 적재기는 `적재 + 실패` 두 항만 필요하므로, 항의 최소
    개수로는 판정하지 않습니다. 제외 집계 변수를 확인해
    `i + BATCH >= len(todo)` 같은 진행 표시를 건수 대조로 잘못 인정하지 않습니다.
    """
    # `continue`가 있는 블록의 증가 변수는 제외 건수 후보로, 나머지는 입력 건수
    # 후보로 구분합니다. 두 종류를 대조해야 하므로, 관련 없는
    # `n_after == n_before + n_ra` 같은 비교는 입력·처리 건수 대조로 인정하지 않습니다.
    drop_counters: set[str] = set()
    counters: set[str] = set()
    for owner in _scope_nodes(tree):
        for field in ("body", "orelse", "finalbody"):
            block = getattr(owner, field, None)
            if not isinstance(block, list):
                continue
            dropping = any(isinstance(st, ast.Continue) for st in block)
            for st in block:
                if isinstance(st, ast.AugAssign) and isinstance(st.op, ast.Add) \
                        and isinstance(st.target, ast.Name):
                    (drop_counters if dropping else counters).add(st.target.id)
    counters -= drop_counters

    def terms(n: ast.AST) -> list[ast.AST]:
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            return terms(n.left) + terms(n.right)
        return [n]

    def is_counter_sum(n: ast.AST) -> bool:
        ts = terms(n)
        if len(ts) < 2:
            return False
        return any(isinstance(t, ast.Name) and t.id in drop_counters for t in ts)

    def is_input_size(n: ast.AST, sum_node: ast.AST) -> bool:
        """비교 대상이 입력 건수를 나타내는 식인지 반환한다.

        목록의 `len(...)`뿐 아니라 스트리밍 적재기의 입력 집계 변수도 인정한다.
        제외 블록 밖에서 증가하는 변수는 입력 집계 후보로 취급한다.
        합의 항으로 이미 쓰인 변수는 입력 건수 후보에서 제외합니다.
        같은 수를 양쪽에서 비교하는 식으로 검사를 통과시키지 않도록 합니다.
        """
        if any(isinstance(c, ast.Call) and isinstance(c.func, ast.Name)
               and c.func.id == "len" for c in ast.walk(n)):
            return True
        if isinstance(n, ast.Name) and n.id in size_aliases:
            return True
        if isinstance(n, ast.Name) and n.id in counters:
            in_sum = {t.id for t in terms(sum_node) if isinstance(t, ast.Name)}
            return n.id not in in_sum
        return False

    # 제외 집계를 포함하는 합과 해당 대입식을 보관해 입력 집계와 구별한다.
    size_aliases = {
        target.id
        for assignment in _scope_nodes(tree)
        if isinstance(assignment, ast.Assign)
        and isinstance(assignment.value, ast.Call)
        and isinstance(assignment.value.func, ast.Name)
        and assignment.value.func.id == "len"
        for target in assignment.targets if isinstance(target, ast.Name)
    }
    sums: set[str] = set()
    sum_bodies: dict[str, ast.AST] = {}
    for a in _scope_nodes(tree):
        if isinstance(a, ast.Assign) and is_counter_sum(a.value):
            for t in a.targets:
                if isinstance(t, ast.Name):
                    sums.add(t.id)
                    sum_bodies[t.id] = a.value

    def is_sum_side(n: ast.AST) -> bool:
        if is_counter_sum(n):
            return True
        return isinstance(n, ast.Name) and n.id in sums

    for cmp_node in _scope_nodes(tree):
        if not isinstance(cmp_node, ast.Compare) or len(cmp_node.comparators) != 1:
            continue
        a, b = cmp_node.left, cmp_node.comparators[0]
        for lhs, rhs in ((a, b), (b, a)):
            if not is_sum_side(lhs):
                continue
            expanded = sum_bodies.get(lhs.id, lhs) if isinstance(lhs, ast.Name) else lhs
            if is_input_size(rhs, expanded):
                return True
    return False


def audit_source(src: str) -> tuple[list[int], bool, bool]:
    tree = ast.parse(src)
    dropping = [fn for fn in _upserting_functions(tree)
                if any(isinstance(node, ast.Continue) for node in _scope_nodes(fn))]
    # Each loader must account for its own drops. An unrelated helper or another
    # loader's comparison cannot certify this function's accounting.
    balanced = bool(dropping) and all(_has_balance_check(fn) for fn in dropping)
    return _unnamed_drops(tree), balanced, bool(dropping)


def run(root: Path, verbose: bool) -> int:
    files = _loader_files(root)
    if not files:
        print(f"[FAIL] 검사 대상이 0벌입니다 — 경로 규약이 바뀌었습니다: {LOADER_GLOB}")
        print("       (대상 0 을 '위반 0' 으로 읽으면 이 검사는 조용히 무의미해집니다)")
        return 1

    bad = 0
    for f in files:
        rel = f.relative_to(root)
        drops, balanced, drops_at_all = audit_source(f.read_text(encoding="utf-8"))
        # 제외 경로가 없는 적재 함수에는 제외 건수 대조를 요구하지 않습니다.
        needs_balance = drops_at_all
        issues = []
        if drops:
            issues.append("세지 않고 버리는 자리 " + ", ".join(f"{d}행" for d in drops))
        if needs_balance and not balanced:
            issues.append("수지 검사 없음")
        if issues:
            bad += 1
            print(f"[FAIL] {rel}: " + " · ".join(issues))
        elif verbose:
            print(f"[ OK ] {rel}")

    print(f"\n적재기 {len(files)}벌 · 위반 {bad}벌")
    return 1 if bad else 0


def selfcheck(root: Path) -> int:
    """집계·비교 문장을 제거한 소스에서 예상한 결함이 검출되는지 확인한다."""
    files = _loader_files(root)
    if not files:
        print("[FAIL] 자기검사할 적재기가 없습니다")
        return 1
    # 제외 집계와 입력·처리 건수 대조가 있는 적재기를 선택한 뒤,
    # 해당 검사를 제거한 사본에서 결함이 검출되는지 확인합니다.
    sample = None
    for f in files:
        d, b, any_drop = audit_source(f.read_text(encoding="utf-8"))
        if not d and b and any_drop:
            sample = f
            break
    if sample is None:
        print("[FAIL] 깨끗한 표본이 없어 반증력을 잴 수 없습니다")
        return 1
    src = sample.read_text(encoding="utf-8")

    # ① 제외 집계 문장을 제거하면 미기록 continue가 검출돼야 한다.
    lines = src.split("\n")
    hurt = [ln for ln in lines if ln.strip() not in
            ("failed += 1", "empty_dropped += 1", "embed_failed += 1")]
    d2, _, _ = audit_source("\n".join(hurt))
    # ② 입력·처리 건수 비교문을 제거한 사본은 비교 누락으로 판정해야 합니다.
    hurt2 = [re.sub(r"(\baccounted\s*=\s*).*", r"\g<1>0", ln) for ln in lines]
    _, b2, _ = audit_source("\n".join(hurt2))

    ok = bool(d2) and not b2
    print(f"표본 {sample.relative_to(root)}")
    print(f"  세는 문장 제거 → 무명 드롭 {len(d2)}건 검출 ({'통과' if d2 else '실패'})")
    print(f"  수지 비교 제거 → 수지 {'없음으로 판정' if not b2 else '여전히 있음으로 판정'}"
          f" ({'통과' if not b2 else '실패'})")
    print("자기검사: " + ("PASS" if ok else "FAIL — 이 검사는 위반을 잡지 못합니다"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--selfcheck", action="store_true",
                    help="검사가 실제로 위반을 잡는지 먼저 확인한다")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    if a.selfcheck:
        return selfcheck(PROJECT_ROOT)
    return run(PROJECT_ROOT, a.verbose)


if __name__ == "__main__":
    sys.exit(main())
