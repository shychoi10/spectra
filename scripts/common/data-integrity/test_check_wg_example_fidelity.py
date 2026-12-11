#!/usr/bin/env python3
"""check_wg_example_fidelity 의 정상·오류 입력 판정을 확인한다.

검출 대상에 해당하는 오류 입력에서 실패하고 정상 산문에서는 통과하는지 확인한다.
두 방향을 모두 시험해야 하며, 통과만 확인해서는 검사의 유효성을 검증할 수 없다.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

GATE = Path(__file__).resolve().with_name("check_wg_example_fidelity.py")


def run(tree: Path) -> int:
    r = subprocess.run([sys.executable, str(GATE), "--scripts", str(tree)],
                       capture_output=True, text=True)
    return r.returncode


def make(tmp: Path, wg: str, name: str, body: str) -> Path:
    d = tmp / "formal" / wg / "phase-6"
    d.mkdir(parents=True, exist_ok=True)
    f = d / name
    f.write_text(body, encoding="utf-8")
    return f


CASES = []


def case(title, expect):
    def deco(fn):
        CASES.append((title, expect, fn))
        return fn
    return deco


@case("다른 WG 회의 식별자를 실행 예시로 사용 → 검출", 1)
def _(tmp):
    make(tmp, "RAN4", "a.py", '"""사용법:\n  python a.py RAN1#123\n"""\n')


@case("다른 WG --wg 인자를 실행 예시로 사용 → 검출", 1)
def _(tmp):
    make(tmp, "RAN4", "b.py", '"""사용법:\n  python b.py [--wg RAN1]\n"""\n')


@case("다른 WG 컬렉션 접두사를 실행 예시로 사용 → 검출", 1)
def _(tmp):
    make(tmp, "RAN4", "c.py", '"""사용법:\n  python c.py --collection ran1_tdoc_chunks\n"""\n')


@case("argparse help 안의 다른 WG 회의 식별자 → 검출", 1)
def _(tmp):
    make(tmp, "RAN2", "d.py",
         'import argparse\n'
         'p = argparse.ArgumentParser()\n'
         'p.add_argument("--meeting", help="대상 회의 (예: RAN1#123)")\n')


@case("자기 WG 를 가리키는 예시 → 통과", 0)
def _(tmp):
    make(tmp, "RAN4", "e.py",
         '"""사용법:\n  python e.py RAN4#118 [--wg RAN4] --collection ran4_tdoc_chunks\n"""\n')


@case("다른 WG 를 산문으로 언급 → 통과(정당한 교차 언급)", 0)
def _(tmp):
    make(tmp, "RAN2", "f.py",
         '"""RAN1 Phase-7 파서의 구조를 참고하되 RAN2 독립 구현.\n'
         'Conformance test 적재 (RAN4 BS test + RAN5 UE test).\n"""\n')


@case("코드 주석 속 다른 WG 경로(이력 기록) → 통과", 0)
def _(tmp):
    make(tmp, "RAN4", "g.py",
         '"""사용법:\n  python g.py RAN4#118\n"""\n'
         '# 과거 사고 기록: data_transformed/RAN1 을 덮어썼다. ran1_tdoc_chunks 가 지워졌다.\n')


@case("WG 디렉토리 밖의 파일 → 대상 아님", 0)
def _(tmp):
    d = tmp / "common"
    d.mkdir(parents=True, exist_ok=True)
    (d / "h.py").write_text('"""python h.py RAN1#123 --wg RAN2"""\n', encoding="utf-8")


@case("검사기를 WG 트리에 복사해도 정상 통과(검출 패턴을 메타변수로 설명)", 0)
def _(tmp):
    d = tmp / "formal" / "RAN3" / "phase-6"
    d.mkdir(parents=True, exist_ok=True)
    (d / "copied_gate.py").write_text(GATE.read_text(encoding="utf-8"), encoding="utf-8")


@case("검사기 설명을 복사해도 실제 위반은 검출된다(문구에 따른 면제 없음)", 1)
def _(tmp):
    make(tmp, "RAN3", "i.py",
         '"""면제 목록은 없다. 금지할 무늬를 메타변수(RANm#NNN)로 적었기 때문이다.\n'
         '사용법:\n  python i.py RAN1#123\n"""\n')


@case("탭으로 구분한 다른 WG 선택 인자 → 검출", 1)
def _(tmp):
    make(tmp, "RAN4", "tab.py", '"""python tab.py --wg\tRAN1"""\n')


@case("정상 파일과 구문 오류가 섞이면 관측 실패", 1)
def _(tmp):
    make(tmp, "RAN4", "normal.py", '"""python normal.py --wg RAN4"""\n')
    make(tmp, "RAN4", "broken.py", 'def broken(:\n')


@case("WG 파일의 인코딩 오류는 SKIP 대신 실패", 1)
def _(tmp):
    make(tmp, "RAN4", "invalid.py", "").write_bytes(b"\xff")


def check_observation_status():
    failed = []
    for title, kind, expect in (
        ("빈 트리 → SKIP", "empty", 0),
        ("WG 밖 파일만 있는 트리 → SKIP", "common", 0),
        ("일반 파일은 검사 트리가 아니다 → 실패", "file", 1),
        ("없는 경로 → 실패", "missing", 1),
    ):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            if kind == "common":
                (root / "h.py").write_text('"""RAN1#123"""\n', encoding="utf-8")
            elif kind == "file":
                root = root / "script.py"
                root.write_text('"""RAN1#123"""\n', encoding="utf-8")
            elif kind == "missing":
                root = root / "missing"
            r = subprocess.run([sys.executable, str(GATE), "--scripts", str(root)],
                               capture_output=True, text=True)
        ok = r.returncode == expect
        if expect == 0:
            ok = ok and "SKIP" in r.stdout and "✅ 사용 예시" not in r.stdout
        else:
            ok = ok and "❌ 검사 대상 트리" in r.stdout
        print(f"  {'✅' if ok else '❌'} {title}  (기대 {expect} · 실제 {r.returncode})")
        if not ok:
            failed.append(title)
    return failed


def main() -> int:
    failed = []
    for title, expect, build in CASES:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            build(tmp)
            got = run(tmp)
        mark = "✅" if got == expect else "❌"
        print(f"  {mark} {title}  (기대 {expect} · 실제 {got})")
        if got != expect:
            failed.append(title)

    failed.extend(check_observation_status())

    # data-integrity 트리에는 WG 디렉토리가 없으므로 SKIP이어야 한다.
    r = subprocess.run([sys.executable, str(GATE), "--scripts", str(GATE.parent)],
                       capture_output=True, text=True)
    ok = r.returncode == 0 and "SKIP" in r.stdout and "✅ 사용 예시" not in r.stdout
    mark = "✅" if ok else "❌"
    print(f"  {mark} 제자리 실행은 대상 없음 SKIP  (기대 0 · 실제 {r.returncode})")
    if not ok:
        failed.append("제자리 실행")

    print(f"\n{'❌ 실패 ' + str(len(failed)) if failed else '✅ 전부 통과'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
