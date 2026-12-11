# -*- coding: utf-8 -*-
"""check_feature_byproduct_layout의 정상·결함 입력 회귀 검사.

계약을 만족하는 임시 저장소에서 여덟 검사 항목이 모두 PASS인지 확인합니다.
이후 파일·디렉터리·선언을 하나씩 변경하고 해당 항목이 예상한 상태를 반환하는지 확인합니다.

`artifact.logs_root`는 로그 디렉터리가 없으면 SKIP, 같은 경로에 파일이 있으면 FAIL이어야
합니다. 두 경우를 각각 검사하여 검사 생략과 정상 통과가 구분되는지 확인합니다.

모든 파일 변경은 `tempfile` 아래에서 수행합니다. 검사 대상 경로를 지정하는 모듈 전역값
다섯 개(`PROJECT_ROOT`·`DOCS_ROOT`·`GOVERNING_DOC`·`LOGS_ROOT`·`SCRIPTS_ROOT`)는
실행 중에만 임시 경로로 바꾸고 `finally`에서 복원합니다.

실행: python3 scripts/capability/feature-planning/test_byproduct_layout_gate.py
종료 코드 0은 모든 상태가 예상과 일치함을, 1은 불일치가 있음을 뜻합니다.
"""
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_feature_byproduct_layout as G  # noqa: E402

DOC = """# 시험용 관장 문서

## 2. 배치 계약 — 무엇이 어디에 사는가

| 자리 | 무엇이 사는가 |
|---|---|
| `cases/` | 산출물 |

## 10. 부산물 트리 계약 — 이 트리 밖에서 자라는 두 자리

산문에 적힌 `이건 표가 아니다` 는 걷지 않는다.

### 10.1 로그 트리 — `logs/capability/feature-planning/`

| 자리 이름꼴 | 무엇이 사는가 | 판정할 때 읽는 자리 |
|---|---|---|
| `<case_id>/` | 케이스 하나의 중간 산출 | `cases/<FEATURE>_probe/retrieval_log.json` 의 `case_id` |
| `fixture-*/` | 반증 하네스가 심었다 거두는 자리 | `test_alpha_gate.py` |

### 10.2 코드 트리 — `scripts/capability/feature-planning/`

| 자리 이름꼴 | 무엇이 사는가 | 판정할 때 읽는 자리 |
|---|---|---|
| `check_feature_*.py` | 게이트 | `scripts/common/data-integrity/run_all_integrity_checks.py` |
| `test_*.py` | 반증 하네스 | — |
| `*.py` | 파이프라인 모듈 | — |
| `__pycache__/` | 바이트코드 캐시 | — |
"""

CASE_IDS = ("alpha_probe", "beta_probe")

RUNNER = '''"""시험용 러너."""
tools = [
    ("feature_alpha", ["python3", "check_feature_alpha.py"]),
]
'''

MODULES = {
    "check_feature_alpha.py": 'print("gate")\nif __name__ == "__main__":\n    pass\n',
    "test_alpha_gate.py": 'import check_feature_alpha\n',   # 테스트 진입점: 다른 모듈에서 import하지 않아도 정상
    "common.py": 'VALUE = 1\n',                             # 다른 모듈이 import 한다
    "run_case.py": 'import common\nif __name__ == "__main__":\n    pass\n',
}


def build(root: Path) -> None:
    """최소 저장소를 만들고 조회 기록의 case_id와 같은 이름으로 로그 디렉터리를 생성합니다."""
    (root / "docs/capability/feature-planning/cases").mkdir(parents=True)
    (root / "docs/capability/feature-planning/README.md").write_text(DOC, encoding="utf-8")

    for case_id in CASE_IDS:
        cd = root / "docs/capability/feature-planning/cases" / case_id
        cd.mkdir()
        (cd / "retrieval_log.json").write_text(
            json.dumps({"case_id": case_id}, ensure_ascii=False), encoding="utf-8")
        (root / "logs/capability/feature-planning" / case_id).mkdir(parents=True)
    (root / "logs/capability/feature-planning/fixture-run").mkdir()

    sc = root / "scripts/capability/feature-planning"
    sc.mkdir(parents=True)
    for name, src in MODULES.items():
        (sc / name).write_text(src, encoding="utf-8")
    (sc / "__pycache__").mkdir()

    di = root / "scripts/common/data-integrity"
    di.mkdir(parents=True)
    (di / "run_all_integrity_checks.py").write_text(RUNNER, encoding="utf-8")


def run(root: Path) -> dict:
    """임시 경로에서 검사를 실행하고 검사 항목별 상태를 반환한 뒤 원래 경로를 복원합니다."""
    saved = (G.PROJECT_ROOT, G.DOCS_ROOT, G.GOVERNING_DOC, G.LOGS_ROOT, G.SCRIPTS_ROOT)
    G.PROJECT_ROOT = root
    G.DOCS_ROOT = root / "docs/capability/feature-planning"
    G.GOVERNING_DOC = G.DOCS_ROOT / "README.md"
    G.LOGS_ROOT = root / "logs/capability/feature-planning"
    G.SCRIPTS_ROOT = root / "scripts/capability/feature-planning"
    try:
        return {c: s for c, _, s, _ in G.check_byproduct()}
    finally:
        (G.PROJECT_ROOT, G.DOCS_ROOT, G.GOVERNING_DOC,
         G.LOGS_ROOT, G.SCRIPTS_ROOT) = saved


ROWS = ("contract.byproduct_declared", "artifact.logs_root", "logs.entry_kind",
        "logs.case_id_declared", "artifact.scripts_root", "scripts.entry_declared",
        "scripts.gate_registered", "scripts.module_reachable")

CASES = []


def case(name, check, mut, want="FAIL"):
    CASES.append((name, check, mut, want))


def _doc(root: Path) -> Path:
    return root / "docs/capability/feature-planning/README.md"


def _logs(root: Path) -> Path:
    return root / "logs/capability/feature-planning"


def _scripts(root: Path) -> Path:
    return root / "scripts/capability/feature-planning"


# --- contract.byproduct_declared -------------------------------------------
case("관장 문서가 없다", "contract.byproduct_declared",
     lambda root: _doc(root).unlink())
case("부산물 트리 계약 절 제목이 사라졌다", "contract.byproduct_declared",
     lambda root: _doc(root).write_text(
         DOC.replace("## 10. 부산물 트리 계약 — 이 트리 밖에서 자라는 두 자리",
                     "## 10. 다른 절"), encoding="utf-8"))
case("코드 트리 하위 절이 사라졌다", "contract.byproduct_declared",
     lambda root: _doc(root).write_text(
         DOC.replace("### 10.2 코드 트리 — `scripts/capability/feature-planning/`",
                     "### 10.2 다른 하위 절"), encoding="utf-8"))
case("표는 남았는데 선언 행이 0건", "contract.byproduct_declared",
     lambda root: _doc(root).write_text(
         "\n".join(l for l in DOC.splitlines() if not l.startswith("| `")),
         encoding="utf-8"))

# --- artifact.logs_root -----------------------------------------------------
case("로그 트리 자리를 파일이 차지했다", "artifact.logs_root",
     lambda root: (shutil.rmtree(_logs(root)),
                   _logs(root).write_text("x", encoding="utf-8")))
case("로그 트리가 아예 없다(부재는 SKIP 이지 통과가 아니다)", "artifact.logs_root",
     lambda root: shutil.rmtree(_logs(root)), "SKIP")

# --- logs.entry_kind --------------------------------------------------------
case("로그 최상위에 파일이 앉았다", "logs.entry_kind",
     lambda root: (_logs(root) / "step0.json").write_text("{}", encoding="utf-8"))

# --- logs.case_id_declared --------------------------------------------------
case("어느 케이스도 선언하지 않은 로그 디렉토리가 남았다", "logs.case_id_declared",
     lambda root: (_logs(root) / "UNLISTED_probe").mkdir())
case("선언된 이름꼴 밖으로 벗어난 임시 자리가 남았다", "logs.case_id_declared",
     lambda root: (_logs(root) / "fixture-run").rename(_logs(root) / "leftover-run"))
case("이름꼴 행을 표에서 지우면 심어 둔 자리가 다시 붉어진다", "logs.case_id_declared",
     lambda root: _doc(root).write_text(
         DOC.replace("| `fixture-*/` | 반증 하네스가 심었다 거두는 자리 | `test_alpha_gate.py` |\n",
                     ""), encoding="utf-8"))
case("표가 가리키는 칸을 회수 기록이 선언하지 않는다", "logs.case_id_declared",
     lambda root: _doc(root).write_text(
         DOC.replace("의 `case_id` |", "의 `다른_칸` |"), encoding="utf-8"))
case("표가 가리키는 자리에 회수 기록이 한 건도 없다", "logs.case_id_declared",
     lambda root: shutil.rmtree(root / "docs/capability/feature-planning/cases"))

# --- artifact.scripts_root --------------------------------------------------
case("코드 트리 자체가 없다", "artifact.scripts_root",
     lambda root: shutil.rmtree(_scripts(root)))

# --- scripts.entry_declared -------------------------------------------------
case("선언에 없는 파일을 코드 트리에 두었다", "scripts.entry_declared",
     lambda root: (_scripts(root) / "notes.md").write_text("x", encoding="utf-8"))
case("선언에 없는 하위 디렉토리를 만들었다", "scripts.entry_declared",
     lambda root: (_scripts(root) / "tmp").mkdir())

# --- scripts.gate_registered ------------------------------------------------
case("러너가 게이트를 부르지 않는다", "scripts.gate_registered",
     lambda root: (root / "scripts/common/data-integrity"
                        / "run_all_integrity_checks.py").write_text(
         RUNNER.replace("check_feature_alpha.py", "check_other.py"), encoding="utf-8"))
case("선언한 등록부가 실재하지 않는다", "scripts.gate_registered",
     lambda root: (root / "scripts/common/data-integrity"
                        / "run_all_integrity_checks.py").unlink())
case("코드 트리에 게이트가 한 건도 없다", "scripts.gate_registered",
     lambda root: (_scripts(root) / "check_feature_alpha.py").unlink())

# --- scripts.module_reachable -----------------------------------------------
case("부르는 곳도 진입점도 없는 모듈이 남았다", "scripts.module_reachable",
     lambda root: (_scripts(root) / "bounds_probe.py").write_text(
         "VALUE = 2\n", encoding="utf-8"))
case("주석의 main 비교는 진입점이 아니다", "scripts.module_reachable",
     lambda root: (_scripts(root) / "bounds_probe.py").write_text(
         '# __name__ == "__main__"\nVALUE = 2\n', encoding="utf-8"))
case("문서 문자열의 main 비교는 진입점이 아니다", "scripts.module_reachable",
     lambda root: (_scripts(root) / "bounds_probe.py").write_text(
         '\'\'\'__name__ == "__main__"\'\'\'\nVALUE = 2\n', encoding="utf-8"))
case("부르지 않는 함수 안 main 비교는 진입점이 아니다", "scripts.module_reachable",
     lambda root: (_scripts(root) / "bounds_probe.py").write_text(
         'def unused():\n    if __name__ == "__main__":\n        pass\n', encoding="utf-8"))
case("문법이 깨진 main 조건문은 진입점이 아니다", "scripts.module_reachable",
     lambda root: (_scripts(root) / "bounds_probe.py").write_text(
         'if __name__ == "__main__":\n', encoding="utf-8"))
case("공백과 괄호가 있는 실제 main 조건문", "scripts.module_reachable",
     lambda root: (_scripts(root) / "bounds_probe.py").write_text(
         'if (__name__  ==  "__main__"):\n    pass\n', encoding="utf-8"), "PASS")
case("순서를 바꾼 실제 main 조건문", "scripts.module_reachable",
     lambda root: (_scripts(root) / "bounds_probe.py").write_text(
         'if "__main__" == __name__:\n    pass\n', encoding="utf-8"), "PASS")


def main() -> int:
    print(f"=== check_feature_byproduct_layout 반증력 시험 (게이트 v{G.__version__}) ===")
    fails = []

    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "repo"
        root.mkdir()
        build(root)
        base = run(root)
    missing = [r for r in ROWS if r not in base]
    bad = [r for r in ROWS if base.get(r) != "PASS"]
    print(f"[기준] 계약을 지키는 트리 — 판정 행 {len(base)}건, "
          f"PASS {sum(1 for s in base.values() if s == 'PASS')}건")
    if missing:
        print(f"  [FAIL] 판정 행 자체가 나오지 않음: {missing}")
        fails.append(("기준 트리", "행 부재"))
    if bad:
        print("  [FAIL] 깨끗한 트리인데 PASS 가 아님: "
              + " · ".join(f"{r}={base.get(r)}" for r in bad))
        fails.append(("기준 트리", "오탐"))
    if not missing and not bad:
        print(f"  [OK] {len(ROWS)}행 전부 PASS — 정상 입력에서 오탐 없음")

    for name, check, mut, want in CASES:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "repo"
            root.mkdir()
            build(root)
            mut(root)
            got = run(root)
        st = got.get(check, "ABSENT")
        ok = st == want
        print(f"[{'OK  ' if ok else 'MISS'}] {check:<28s} {name} → {st} (기대 {want})")
        if not ok:
            fails.append((check, name))

    print(f"\n[요약] 변이 {len(CASES)}건 + 기준 1건 — 놓친 것 {len(fails)}건")
    for check, name in fails:
        print(f"  · {check}: {name}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
