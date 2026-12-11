# -*- coding: utf-8 -*-
"""문서 배치와 Step 번호 계약의 정상·결함 입력 회귀 검사.

계약을 만족하는 임시 문서 디렉터리에서 다섯 검사 항목이 모두 PASS인지 확인합니다.
이후 선언·파일·링크를 하나씩 변경하고 해당 항목이 예상한 상태를 반환하는지 확인합니다.
Step 번호 검사도 임시 파일에 정상 표와 잘못된 표를 각각 작성하여 종료 코드를 대조합니다.

모든 파일 변경은 `tempfile` 아래에서 수행합니다. 문서 검사 경로를 지정하는 모듈 전역값
`DOCS_ROOT`·`GOVERNING_DOC`는 실행 중에만 임시 경로로 바꾸고 `finally`에서 복원합니다.

실행: python3 scripts/capability/feature-planning/test_docs_layout_gate.py
종료 코드 0은 모든 상태가 예상과 일치함을, 1은 불일치가 있음을 뜻합니다.
"""
import shutil
import contextlib
import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_feature_docs_layout as G  # noqa: E402
import check_step_numbering as S  # noqa: E402

DOC = """# 시험용 관장 문서

## 1. 앞 절

표 밖 백틱 `이건 표가 아니다` 는 걷지 않는다.

## 2. 배치 계약 — 무엇이 어디에 사는가

| 자리 | 무엇이 사는가 | 그 자리의 정본 |
|---|---|---|
| `README.md` | 관장 문서 | — |
| `steps/` | 절차 | [`steps/process.md`](steps/process.md) |
| `cases/` | 산출물 | `cases/X/README.md` |
| `flywheel/` | 개선 루프 | [`flywheel/improvement_loop.md`](flywheel/improvement_loop.md) |

## 3. 뒤 절

바깥 주소 [보기](https://example.invalid/x) 와 같은 지면 안의 닻 [앞 절](#1-앞-절) 은
트리 안을 가리키지 않으므로 링크 실재 대조에서 걷지 않는다 — 걷는다면 기준 트리가 붉어진다.

| 만든 것 | 두는 자리 |
|---|---|
| `여기 이름` | 이 표는 배치 계약 절 밖이라 걷지 않는다 |
"""


def build(root: Path) -> None:
    """배치 계약과 상대 링크를 만족하는 임시 문서 디렉터리를 생성합니다."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "README.md").write_text(DOC, encoding="utf-8")
    for d in ("steps", "cases", "flywheel"):
        (root / d).mkdir()
        (root / d / ".keep").write_text("", encoding="utf-8")
    # 선언된 기준 문서와 하위 문서 사이에 상대 링크를 만듭니다.
    # 하위 문서의 링크도 검사하는지 확인할 수 있도록 두 단계로 연결합니다.
    (root / "steps" / "process.md").write_text(
        "# 절차\n\n[관장 문서](../README.md)\n", encoding="utf-8")
    (root / "flywheel" / "improvement_loop.md").write_text(
        "# 개선 루프\n\n[절차](../steps/process.md)\n", encoding="utf-8")


def run(root: Path) -> dict:
    """임시 경로에서 검사를 실행하고 검사 항목별 상태를 반환한 뒤 원래 경로를 복원합니다."""
    doc_root, gov = G.DOCS_ROOT, G.GOVERNING_DOC
    G.DOCS_ROOT, G.GOVERNING_DOC = root, root / "README.md"
    try:
        return {c: s for c, _, s, _ in G.check_layout()}
    finally:
        G.DOCS_ROOT, G.GOVERNING_DOC = doc_root, gov


ROWS = ("artifact.docs_root", "contract.placement_declared",
        "layout.root_undeclared", "layout.declaration_resolves",
        "layout.links_resolve")

CASES = []


def case(name, check, mut, expected="FAIL"):
    CASES.append((name, check, mut, expected))


# --- artifact.docs_root ----------------------------------------------------
case("문서 트리 자체가 없다", "artifact.docs_root",
     lambda root: shutil.rmtree(root))

# --- contract.placement_declared -------------------------------------------
case("관장 문서가 없다", "contract.placement_declared",
     lambda root: (root / "README.md").unlink())
case("배치 계약 절 제목이 사라졌다", "contract.placement_declared",
     lambda root: (root / "README.md").write_text(
         DOC.replace("## 2. 배치 계약 — 무엇이 어디에 사는가", "## 2. 다른 절"),
         encoding="utf-8"))
case("표는 남았는데 선언 행이 0건", "contract.placement_declared",
     lambda root: (root / "README.md").write_text(
         "\n".join(l for l in DOC.splitlines()
                   if not l.startswith("| `")), encoding="utf-8"))
case("코드 블록 안의 예시 계약은 실제 선언이 아니다", "contract.placement_declared",
     lambda root: (root / "README.md").write_text("```markdown\n" + DOC + "\n```\n", encoding="utf-8"))
case("계약 절 안의 예시 선언도 제외한다", "layout.declaration_resolves",
     lambda root: (root / "README.md").write_text(
         DOC.replace("## 3. 뒤 절", "~~~markdown\n| `example.md` | 예시 | — |\n~~~\n\n## 3. 뒤 절"),
         encoding="utf-8"), expected="PASS")

# --- layout.root_undeclared ------------------------------------------------
case("선언에 없는 파일을 루트에 만들었다", "layout.root_undeclared",
     lambda root: (root / "current_state_assessment.md").write_text("x", encoding="utf-8"))
case("선언에 없는 디렉토리를 루트에 만들었다", "layout.root_undeclared",
     lambda root: (root / "notes").mkdir())

# --- layout.declaration_resolves -------------------------------------------
case("선언한 디렉토리가 실재하지 않는다", "layout.declaration_resolves",
     lambda root: shutil.rmtree(root / "flywheel"))
case("선언은 디렉토리인데 실제는 파일", "layout.declaration_resolves",
     lambda root: (shutil.rmtree(root / "steps"),
                   (root / "steps").write_text("x", encoding="utf-8")))


# --- layout.links_resolve ---------------------------------------------------
case("관장 문서가 가리킨 지면을 지웠다", "layout.links_resolve",
     lambda root: (root / "steps" / "process.md").unlink())
case("링크가 애초에 없는 자리를 가리킨다", "layout.links_resolve",
     lambda root: (root / "README.md").write_text(
         DOC.replace("(steps/process.md)", "(steps/옮긴_뒤의_옛_자리.md)"), encoding="utf-8"))
case("루트가 아니라 아래쪽 지면의 링크가 죽었다", "layout.links_resolve",
     lambda root: (root / "flywheel" / "improvement_loop.md").write_text(
         "# 개선 루프\n\n[절차](../steps/없는_지면.md)\n", encoding="utf-8"))
case("코드 블록의 예시 링크는 실재 대상에서 제외한다", "layout.links_resolve",
     lambda root: (root / "README.md").write_text(
         DOC + "\n````markdown\n```\n[예시](example.md)\n```\n````\n", encoding="utf-8"),
     expected="PASS")
case("트리 안을 가리키는 링크가 한 건도 없다 — 대조 대상 소멸은 통과가 아니다",
     "layout.links_resolve",
     lambda root: [(root / "README.md").write_text(
         DOC.replace("[`steps/process.md`](steps/process.md)", "`steps/process.md`")
            .replace("[`flywheel/improvement_loop.md`](flywheel/improvement_loop.md)",
                     "`flywheel/improvement_loop.md`"), encoding="utf-8"),
                   (root / "steps" / "process.md").write_text("# 절차\n", encoding="utf-8"),
                   (root / "flywheel" / "improvement_loop.md").write_text(
                       "# 개선 루프\n", encoding="utf-8")])


def step_contract_failures() -> list:
    """실제 CLI 진입점에서 예시·다른 절이 계약 표로 섞이는지 확인한다."""
    failures = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        runner, readme, process = (root / name for name in ("run_case.py", "README.md", "process.md"))
        runner.write_text("STEPS = [(0, '0', 'a.py')]\n", encoding="utf-8")
        valid_readme = "## 3. 파이프라인\n| 0 | `a.py` |\n## 4. 다음\n"
        valid_process = "## 2. Step 요약\n| [0 시작](step_0.md) |\n## 3. 다음\n"
        cases = [
            ("정상 표", valid_readme, valid_process, 0),
            ("fenced-only README", "```markdown\n" + valid_readme + "```\n", valid_process, 1),
            ("fenced-only process", valid_readme, "~~~markdown\n" + valid_process + "~~~\n", 1),
            ("다른 절의 README 표", valid_readme.replace("## 3.", "## 1."), valid_process, 1),
            ("다른 절의 process 표", valid_readme, valid_process.replace("## 2.", "## 1."), 1),
            ("다른 모듈 선언", valid_readme.replace("a.py", "b.py"), valid_process, 1),
            ("본문 뒤 예시 표", valid_readme + "```markdown\n| 0 | `a.py` |\n```\n",
             valid_process + "~~~markdown\n| [0 시작](step_0.md) |\n~~~\n", 0),
        ]
        for name, readme_text, process_text, expected in cases:
            readme.write_text(readme_text, encoding="utf-8")
            process.write_text(process_text, encoding="utf-8")
            with patch.object(S, "RUNNER", runner), patch.object(S, "README", readme), \
                    patch.object(S, "PROCESS", process), contextlib.redirect_stdout(io.StringIO()):
                actual = S.main()
            print(f"[{'OK' if actual == expected else 'MISS'}] Step 계약 {name}: exit {actual}")
            if actual != expected:
                failures.append(("Step 계약", name))
    print(f"[Step 요약] 사례 {len(cases)}건 — 불일치 {len(failures)}건")
    return failures


def main() -> int:
    print(f"=== check_feature_docs_layout 반증력 시험 (게이트 v{G.__version__}) ===")
    fails = []

    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "feature-planning"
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
        print(f"  [FAIL] 깨끗한 트리인데 PASS 가 아님: "
              + " · ".join(f"{r}={base.get(r)}" for r in bad))
        fails.append(("기준 트리", "오탐"))
    if not missing and not bad:
        print(f"  [OK] {len(ROWS)}행 전부 PASS — 정상 입력에서 오탐 없음")

    for name, check, mut, expected in CASES:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "feature-planning"
            build(root)
            mut(root)
            got = run(root)
        st = got.get(check, "ABSENT")
        ok = st == expected
        print(f"[{'OK  ' if ok else 'MISS'}] {check:<30s} {name} → {st}")
        if not ok:
            fails.append((check, name))

    fails.extend(step_contract_failures())

    print(f"\n[요약] 배치 사례 {len(CASES)}건 + 기준 1건 · Step 계약 별도 실행 — 불일치 {len(fails)}건")
    for check, name in fails:
        print(f"  · {check}: {name}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
