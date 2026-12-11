#!/usr/bin/env python3
"""규칙 파일의 참조 경로·절 번호·로드 조건을 합성 문서로 검증한다.

실제 검사기를 호출해 잘못된 참조를 거절하고 유효한 참조를 허용하는지 확인한다.
§가 있는 절 제목과 번호만 있는 절 제목을 모두 검사하며, 케이스마다 반복되는
출력 파일명은 의도된 참조로 허용하는지도 확인한다. 추적 목록 조회가 실패하면
정상 판정과 구분하고, 실행 중단은 호출자에게 전달해야 한다.

사용:
    python3 scripts/common/data-integrity/test_check_resident_rule_pointers.py

종료 코드: 0은 모두 통과, 1은 실패 사례 있음. LLM 호출은 없다."""
from __future__ import annotations

import ast
from contextlib import redirect_stdout
import importlib.util
import io
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_resident_rule_pointers.py"

SOT = """\
# 규칙서 (CLAUDE.md 상주에서 de-echo)

# §3. 작업 프로세스
데이터-빌드 절차 전문이 여기 산다.

# §4. 온톨로지
온톨로지 전문이 여기 산다.
"""

# 로드할 조건을 참조 경로보다 먼저 설명한 정상 입력이다.
RESIDENT_OK = """\
# 테스트 상주본

> 이 파일 = 불변식만 상주. 데이터-빌드 세션 진입 시 `docs/common/rulebook.md` §3 전문 로드.

---

# §0. 절대 우선

**0.1 조건 선행** — 답변 합성 전 `docs/common/rulebook.md` §4 전문 로드한다.
"""


def build(tree: Path, resident: str, sot: str = SOT, extra: dict | None = None) -> None:
    (tree / "docs" / "common").mkdir(parents=True)
    (tree / "CLAUDE.md").write_text(resident, encoding="utf-8")
    (tree / "docs" / "common" / "rulebook.md").write_text(sot, encoding="utf-8")
    for rel, body in (extra or {}).items():
        dest = tree / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")


def run(tree: Path, resident: str | None = "CLAUDE.md") -> set[str]:
    """실제 검사기의 종료 상태와 검출 코드 집합을 함께 확인한다."""
    command = [sys.executable, str(GATE), "--root", str(tree), "--verbose"]
    if resident is not None:
        command.extend(["--resident", str(tree / resident)])
    proc = subprocess.run(
        command,
        capture_output=True, text=True,
    )
    out = proc.stdout + proc.stderr
    codes = {ln.split("]")[0].lstrip().lstrip("[")
             for ln in out.splitlines() if ln.lstrip().startswith("[")}
    if (proc.returncode == 0) != (not codes):
        raise AssertionError(f"exit={proc.returncode} 인데 코드 {codes}\n{out}")
    return codes


# (이름, 상주본, 곁들일 파일, 기대 코드 집합)
CASES: list[tuple[str, str, dict, set[str]]] = [
    (
        "정상 — 접힌 조항 둘, 조건절 선행",
        RESIDENT_OK, {}, set(),
    ),
    (
        "DANGLING — 실재하지 않는 경로",
        RESIDENT_OK.replace("`docs/common/rulebook.md` §4",
                            "`docs/common/없는파일.md` §4"),
        {}, {"DANGLING"},
    ),
    (
        "AMBIGUOUS — 맨이름이 두 곳으로 풀림",
        RESIDENT_OK.replace("`docs/common/rulebook.md` §4", "`taxonomy.yaml` §4"),
        {"docs/a/taxonomy.yaml": "x: 1\n# §4\n# CLAUDE.md\n",
         "docs/b/taxonomy.yaml": "x: 2\n"},
        {"AMBIGUOUS"},
    ),
    (
        "MISSING_DEST — 지목한 절이 목적지에 없음",
        RESIDENT_OK.replace("`docs/common/rulebook.md` §4",
                            "`docs/common/rulebook.md` §9"),
        {}, {"MISSING_DEST"},
    ),
    (
        "COND_AFTER_PATH — 조건절이 경로 뒤",
        RESIDENT_OK.replace(
            "답변 합성 전 `docs/common/rulebook.md` §4 전문 로드한다.",
            "정본은 `docs/common/rulebook.md` §4 이다(답변 합성 전 로드).",
        ),
        {}, {"COND_AFTER_PATH"},
    ),
    (
        "COND_AFTER_PATH — 등재된 조건 표지가 아예 없음",
        RESIDENT_OK.replace("답변 합성 전 ", "언젠가 "),
        {}, {"COND_AFTER_PATH"},
    ),
    (
        "VERBATIM_DUP — 같은 문장이 두 벌",
        RESIDENT_OK + "\n데이터-빌드 절차 전문이 여기 산다.\n",
        {}, {"VERBATIM_DUP"},
    ),
    (
        "NO_BACKREF — SoT 가 상주본을 되가리키지 않음",
        RESIDENT_OK, {"docs/common/rulebook.md": SOT.replace(
            " (CLAUDE.md 상주에서 de-echo)", "")},
        {"NO_BACKREF"},
    ),
    (
        "ORPHAN_TRIGGER — 로드 지시에 목적지가 없음",
        RESIDENT_OK + "\n**0.2 떠도는 트리거** — 필요 시 로드한다.\n",
        {}, {"ORPHAN_TRIGGER"},
    ),
    (
        "회귀 — 다운로드·업로드 안내는 문서 로드 지시가 아님",
        RESIDENT_OK + "\n**0.2 전송** — 공개 자료 다운로드와 코드 업로드 상태를 기록한다.\n",
        {}, set(),
    ),
    (
        "회귀 — 다운로드 안내와 별도 로드 지시가 함께 있으면 누락을 검출",
        RESIDENT_OK + "\n**0.2 전송** — 다운로드 뒤 필요 시 로드한다.\n",
        {}, {"ORPHAN_TRIGGER"},
    ),
    (
        "NO_FOLDED_CLAUSE — 접힌 조항 0건은 통과가 아니다",
        "# 테스트 상주본\n\n가리키는 곳도 여는 지시도 없다.\n",
        {}, {"NO_FOLDED_CLAUSE"},
    ),
    (
        "회귀 — 번호만 단 표제(`## 5.`)도 절 실재로 인정",
        RESIDENT_OK.replace("`docs/common/rulebook.md` §4",
                            "`docs/common/naming.md` §5"),
        {"docs/common/naming.md": "# 명명\n\n## 5. 약어 규칙\n본문. CLAUDE.md 참조.\n"},
        set(),
    ),
    (
        "회귀 — 부류 이름은 여러 벌이어도 모호성 아님",
        RESIDENT_OK.replace("`docs/common/rulebook.md` §4",
                            "`docs/common/rulebook.md` §4(산출 `01_spectra_answer.md`)"),
        {"docs/x/01_spectra_answer.md": "a\n", "docs/y/01_spectra_answer.md": "b\n"},
        set(),
    ),
]


for separator, columns in (("|---|---|", 2), ("| :--- | ---: |", 2),
                           (":---: | ---", 2), ("|---|", 1)):
    resident_header = "| " + " | ".join(("상주 항목", "상주 기준")[:columns]) + " |\n"
    sot_header = "| " + " | ".join(("정본 항목", "정본 기준")[:columns]) + " |\n"
    resident_values = "| " + " | ".join(("상주 설명", "상주 근거")[:columns]) + " |\n"
    sot_values = "| " + " | ".join(("정본 설명", "정본 근거")[:columns]) + " |\n"
    CASES.append((
        f"회귀 — 표 구분선은 산문 중복이 아님: {separator}",
        RESIDENT_OK + "\n" + resident_header + separator + "\n" + resident_values,
        {"docs/common/rulebook.md": SOT + "\n" + sot_header + separator + "\n" + sot_values},
        set(),
    ))

CASES.extend([
    (
        "회귀 — 표와 함께 있는 실제 산문 중복은 계속 검출",
        RESIDENT_OK + "\n| 상주 항목 |\n|---|\n| 상주 설명 |\n"
        "데이터-빌드 절차 전문이 여기 산다.\n",
        {"docs/common/rulebook.md": SOT + "\n| 정본 항목 |\n|---|\n| 정본 설명 |\n"},
        {"VERBATIM_DUP"},
    ),
    (
        "회귀 — 텍스트가 든 표 행은 구분선으로 제외하지 않음",
        RESIDENT_OK + "\n|---|실제 중복 규칙|\n",
        {"docs/common/rulebook.md": SOT + "\n|---|실제 중복 규칙|\n"},
        {"VERBATIM_DUP"},
    ),
])


def observation_cases() -> int:
    """추적 상태를 읽지 못한 저장소는 명시적인 조회 실패로 판정한다."""
    spec = importlib.util.spec_from_file_location("resident_pointer_gate_fixture", GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    failed = 0
    with tempfile.TemporaryDirectory() as td:
        tree = Path(td)
        build(tree, RESIDENT_OK)
        (tree / ".git").mkdir()
        errors = (
            ("git 실행 실패", OSError("fixture git unavailable")),
            ("추적 조회 실패", subprocess.CalledProcessError(128, ["git"])),
            ("ignore 조회 실패", [
                subprocess.CompletedProcess([], 0, stdout=b"CLAUDE.md\0"),
                subprocess.CompletedProcess([], 128, stdout=b""),
            ]),
            ("추적 응답 인코딩 오류", [subprocess.CompletedProcess([], 0, stdout=b"\xff\0")]),
        )
        for name, side_effect in errors:
            output = io.StringIO()
            with patch.object(gate.subprocess, "run", side_effect=side_effect), \
                    patch.object(sys, "argv", [str(GATE), "--root", str(tree), "--verbose"]), \
                    redirect_stdout(output):
                code = gate.main()
            ok = code == 1 and "[GIT_OBSERVATION_FAILED]" in output.getvalue() \
                and "✅ 포인터" not in output.getvalue()
            failed += not ok
            print(f"  {'✅' if ok else '❌'} {name}: exit={code}")
        with patch.object(gate.subprocess, "run", side_effect=KeyboardInterrupt()):
            try:
                gate.audit(tree / "CLAUDE.md", tree)
            except KeyboardInterrupt:
                print("  ✅ git 조회 중단 전파")
            else:
                failed += 1
                print("  ❌ git 조회 중단이 전파되지 않음")
    return failed


def deployment_entrypoint_cases() -> int:
    """실제 배포 템플릿과 합성 참조 문서로 정본 선택·import 경계를 검사한다."""
    spec = importlib.util.spec_from_file_location("resident_entrypoint_gate_fixture", GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    project_root = next(p for p in HERE.parents if (p / ".git").exists())
    source = project_root / "scripts/common/bootstrap/prepare_internal_release.py"
    module = ast.parse(source.read_text(encoding="utf-8"))
    generator = next(node for node in module.body
                     if isinstance(node, ast.FunctionDef) and node.name == "generated_files")
    agent = next(ast.literal_eval(node.value) for node in generator.body
                 if isinstance(node, ast.Assign)
                 and any(isinstance(target, ast.Name) and target.id == "agent"
                         for target in node.targets))
    outputs = next(node.value for node in generator.body if isinstance(node, ast.Return))
    wrapper = next(ast.literal_eval(value) for key, value in zip(outputs.keys, outputs.values)
                   if isinstance(key, ast.Constant) and key.value == "CLAUDE.md")

    # 원본 문서·실행 기록 대신 각 참조의 파일·절·역참조만 합성한다.
    dependencies = {}
    names = gate.PATH_TOKEN.findall(agent)
    qualified = {}
    for name in names:
        if "/" in name and not gate.is_template(name):
            qualified.setdefault(Path(name).name, set()).add(name)
    for name in names:
        if name in ("AGENTS.md", "CLAUDE.md") or gate.is_template(name):
            continue
        if gate.is_exempt_name(Path(name).name)[0]:
            continue
        numbers = {gate.section_number(section) for target, section
                   in gate.DEST_PAIR.findall(agent) if target == name}
        matches = qualified.get(name, set()) if "/" not in name else set()
        destination = next(iter(matches)) if len(matches) == 1 else name
        dependencies[destination] = "AGENTS.md\n" + "\n".join(
            f"# §{number}. 합성 절" for number in sorted(numbers))

    failed = 0
    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        cases = (
            ("실제 배포 AGENTS 기본 선택", None, wrapper, {"AGENTS.md": agent}, set()),
            ("실제 CLAUDE 시작 파일의 import", "CLAUDE.md", wrapper,
             {"AGENTS.md": agent}, set()),
            ("기본 선택은 잘못된 CLAUDE보다 AGENTS 우선", None, "@missing.md\n",
             {"AGENTS.md": agent}, set()),
            ("import 대상 누락", "CLAUDE.md", "@AGENTS.md\n", {},
             {"RESIDENT_INPUT_FAILED"}),
            ("순환 import", "CLAUDE.md", "@AGENTS.md\n",
             {"AGENTS.md": "@CLAUDE.md\n"}, {"RESIDENT_INPUT_FAILED"}),
            ("자기 자신 import", "CLAUDE.md", "@CLAUDE.md\n", {},
             {"RESIDENT_INPUT_FAILED"}),
            ("루트 밖 상대 import", "CLAUDE.md", "@../outside.md\n", {},
             {"RESIDENT_INPUT_FAILED"}),
            ("여러 import 거절", "CLAUDE.md", "@AGENTS.md\n" "@other.md\n",
             {"AGENTS.md": agent, "other.md": agent}, {"RESIDENT_INPUT_FAILED"}),
            ("import한 빈 규칙은 통과하지 않음", "CLAUDE.md", wrapper,
             {"AGENTS.md": "# 제목만 있는 규칙\n"}, {"NO_FOLDED_CLAUSE"}),
            ("기존 본문은 import 문자열과 함께 있어도 유지", "CLAUDE.md",
             RESIDENT_OK + "\n" + "@missing.md\n", {}, set()),
            ("AGENTS 읽기 조건의 일반 줄바꿈", "CLAUDE.md", wrapper,
             {"AGENTS.md": agent.replace("답변 작업 시", "답변 작업\n시")}, set()),
        )
        (base / "outside.md").write_text(agent, encoding="utf-8")
        for index, (name, selected, entry, extra, expected) in enumerate(cases):
            tree = base / f"entry{index}"
            tree.mkdir()
            files = dict(dependencies)
            files.update(extra)
            build(tree, entry, extra=files)
            got = run(tree, selected)
            ok = got == expected
            failed += not ok
            print(f"  {'✅' if ok else '❌'} {name}: 기대 {expected or '{}'} / 실제 {got or '{}'}")

        tree = base / "nested"
        tree.mkdir()
        files = dict(dependencies)
        files.update({"AGENTS.md": "# 루트의 다른 규칙\n",
                      "config/CLAUDE.md": wrapper, "config/AGENTS.md": agent})
        build(tree, RESIDENT_OK, extra=files)
        got = run(tree, "config/CLAUDE.md")
        ok = not got
        failed += not ok
        print(f"  {'✅' if ok else '❌'} import는 시작 파일 디렉터리 기준: 실제 {got or '{}'}")

        tree = base / "symlink"
        tree.mkdir()
        build(tree, wrapper, extra=dependencies)
        (tree / "AGENTS.md").symlink_to(base / "outside.md")
        got = run(tree)
        ok = got == {"RESIDENT_INPUT_FAILED"}
        failed += not ok
        print(f"  {'✅' if ok else '❌'} 루트 밖 심볼릭 링크 import 거절: 실제 {got}")
    return failed


def main() -> int:
    failed = 0
    with tempfile.TemporaryDirectory() as td:
        for i, (name, resident, extra, expect) in enumerate(CASES):
            tree = Path(td) / f"case{i}"
            tree.mkdir()
            extra_files = dict(extra)
            sot = extra_files.pop("docs/common/rulebook.md", SOT)
            build(tree, resident, sot=sot, extra=extra_files)
            got = run(tree)
            ok = got == expect
            failed += not ok
            print(f"  {'✅' if ok else '❌'} {name}: 기대 {expect or '{}'} / 실제 {got or '{}'}")

    failed += observation_cases()
    failed += deployment_entrypoint_cases()
    print("전부 통과" if not failed else f"실패 {failed}건")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
