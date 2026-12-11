#!/usr/bin/env python3
"""게이트 소스에서 판정 이름과 blocking·advisory 분류를 추출한다.

rule_registry의 known_gaps에 설명된 다섯 경우를 처리한다.
  ① 판정 튜플에 이름 문자열을 직접 적은 경우
  ② 지역 변수에 저장한 이름을 판정 튜플에 사용한 경우
  ③ 공용 함수의 인자로 이름을 전달해 판정 튜플을 만드는 경우
  ④ 진입점에서 판정 이름을 print로만 출력하는 경우
  ⑤ 공용 모듈이 만든 판정 행을 게이트 결과에 추가하는 경우
이름을 해석하지 못한 튜플은 unresolved에, 어느 판정에도 연결되지 않은 이름 형식의
문자열은 missed에 기록한다. 둘 다 0건일 때 종료 코드 0을 반환한다.

판정 이름을 문자열 연결이나 포맷으로 조립하면 추출하지 못할 수 있다. 이 계수기는
판정 이름을 문자열 리터럴로 선언한다는 규약을 전제로 사용한다.
"""
import ast, re, sys
from pathlib import Path

ROW = re.compile(r'^[a-z][a-z_0-9]*\.[a-z_0-9]+$')
# ROW 패턴과 일치할 수 있는 파일 확장자는 판정 이름 집계에서 제외한다.
# 출력 문자열 추출과 전체 리터럴 대조가 같은 확장자 목록을 사용한다.
FILE_SUFFIX = ('.py', '.json', '.yaml', '.md', '.js', '.css', '.html')
HERE = Path(__file__).resolve().parent
GATES = sorted(HERE.glob('check_feature_*.py'))
# 게이트가 제 파일 안에서만 행을 만든다고 가정하면, 공용 모듈로 옮긴 행이 계수에서 사라진다.
# planning_common.py도 검사 대상에 포함해 공용 함수가 반환하는 판정 행을 같은 규칙으로 센다.
SHARED = [p for p in (HERE / 'planning_common.py',) if p.is_file()]
SOURCES = GATES + SHARED


def const_strs(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.JoinedStr):
        return set()
    if isinstance(node, ast.IfExp):
        return const_strs(node.body) | const_strs(node.orelse)
    return set()


def analyse(path):
    tree = ast.parse(path.read_text(encoding='utf-8'))
    funcs = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    # 함수별 지역 배정: 변수명 → 문자열 후보
    assigns = {}
    for fname, fn in funcs.items():
        d = {}
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        d.setdefault(t.id, set()).update(const_strs(n.value))
            if isinstance(n, ast.For) and isinstance(n.target, ast.Name) and \
               isinstance(n.iter, (ast.Tuple, ast.List, ast.Set)):
                for e in n.iter.elts:
                    d.setdefault(n.target.id, set()).update(const_strs(e))
        assigns[fname] = d
    # 모듈 상수
    modconst = {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    modconst.setdefault(t.id, set()).update(const_strs(n.value))
    # 호출부 인자 리터럴: 함수명 → 인자 위치/키워드 → 문자열 후보
    callargs = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            d = callargs.setdefault(n.func.id, {})
            for i, a in enumerate(n.args):
                d.setdefault(i, set()).update(const_strs(a))
            for kw in n.keywords:
                if kw.arg:
                    d.setdefault(kw.arg, set()).update(const_strs(kw.value))

    rows, unresolved = {}, []
    for fname, fn in funcs.items():
        params = [a.arg for a in fn.args.args]
        for n in ast.walk(fn):
            if not (isinstance(n, ast.Tuple) and len(n.elts) in (3, 4)):
                continue
            if len(n.elts) == 3 and not isinstance(n.elts[2], ast.Starred):
                continue
            tiers = const_strs(n.elts[1])
            if isinstance(n.elts[1], ast.Name):
                tiers = assigns[fname].get(n.elts[1].id, set()) or modconst.get(n.elts[1].id, set())
                if n.elts[1].id in params:
                    tiers |= callargs.get(fname, {}).get(params.index(n.elts[1].id), set())
                    tiers |= callargs.get(fname, {}).get(n.elts[1].id, set())
            tiers = {t for t in tiers if t in ("blocking", "advisory")}
            if not tiers:
                continue
            e = n.elts[0]
            names = const_strs(e)                                   # ①
            if not names and isinstance(e, ast.Name):
                names = assigns[fname].get(e.id, set()) or modconst.get(e.id, set())   # ②
                if e.id in params:                                                     # ③
                    names |= callargs.get(fname, {}).get(params.index(e.id), set())
                    names |= callargs.get(fname, {}).get(e.id, set())
            names = {x for x in names if ROW.match(x)}
            if not names:
                unresolved.append(f"{path.name}:{n.lineno} {ast.dump(e)[:80]}")
                continue
            for nm in names:
                rows.setdefault(nm, set()).update(tiers)
    # ④ 판정 이름을 print로만 출력하는 진입점 검사
    printed = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == 'print':
            for a in ast.walk(n):
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    printed.update(x for x in re.findall(r'[a-z][a-z_0-9]*\.[a-z_0-9]+', a.value)
                                   if not x.endswith(FILE_SUFFIX))
    for nm in printed - set(rows):
        rows.setdefault(nm, set()).add('blocking')   # print 전용 판정은 blocking으로 분류한다
    # 판정 이름 형식의 문자열 중 위 추출에서 확인하지 못한 항목
    alllit = {s for n in ast.walk(tree) for s in const_strs(n)
              if ROW.match(s) and not s.endswith(FILE_SUFFIX)}
    missed = alllit - set(rows)
    return rows, unresolved, missed


def census() -> dict:
    """소스 파일별 blocking·advisory 이름과 미해석·미포착 항목을 반환한다.

    CLI와 flywheel 게이트가 같은 추출 결과를 사용하도록 제공하는 공용 진입점이다.
    """
    out = {}
    for g in SOURCES:
        rows, unres, missed = analyse(g)
        out[g.name] = {
            "blocking": sorted(k for k, v in rows.items() if "blocking" in v),
            "advisory": sorted(k for k, v in rows.items() if v == {"advisory"}),
            "unresolved": list(unres), "missed": sorted(missed)}
    return out


def main() -> int:
    allrows, allunres, allmissed = {}, [], {}
    for g in SOURCES:
        rows, unres, missed = analyse(g)
        b = sorted(k for k, v in rows.items() if 'blocking' in v)
        a = sorted(k for k, v in rows.items() if v == {'advisory'})
        print(f"{g.name}: blocking {len(b)} · advisory {len(a)} · 잔여 {len(unres)} · 미포착리터럴 {len(missed)}")
        if missed: print("    미포착:", ' '.join(sorted(missed)))
        if unres: print("    잔여:", *unres, sep='\n      ')
        for k, v in rows.items():
            allrows.setdefault(k, set()).update(v)
        allunres += unres
        if missed: allmissed[g.name] = missed
    B = sorted(k for k, v in allrows.items() if 'blocking' in v)
    A = sorted(k for k, v in allrows.items() if v == {'advisory'})
    print(f"\n[합계] 게이트 {len(GATES)}종(+공용 {len(SHARED)}종) · blocking 판정 행 {len(B)}종 · advisory 전용 {len(A)}종 "
          f"· 잔여 {len(allunres)}건 · 미포착 리터럴 {sum(len(v) for v in allmissed.values())}건")
    print("blocking:", ' '.join(B))
    print("advisory:", ' '.join(A))

    return 1 if (allunres or allmissed) else 0


if __name__ == '__main__':
    sys.exit(main())
