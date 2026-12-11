#!/usr/bin/env python3
"""check_axis_grammar의 경로 판정과 입력·게시 오류를 합성 자료로 확인한다.

임시 Git 저장소에 경로와 문서를 만들고 실제 검사기의 종료 코드와 보고 내용을
대조한다. WG·TSG 이름은 레지스트리에서 선택하며, 다음 조건을 각각 검사한다.

- 다른 TSG의 WG도 인식하며, WG-first 디렉터리를 정상 분기로 등록하지 않는다.
- 유효한 TSG 경로와 템플릿을 허용하고, TSG 위치의 WG 자리표를 거절한다.
- 선언에만 있는 분기와 디스크에서 사라진 추적 항목을 구분해 보고한다.
- 파일명에만 적용되는 선언을 그 파일 아래의 경로 면제로 확대하지 않는다.
- 읽기·인코딩·구문 오류와 잘못된 기준 파일을 검사 오류로 처리한다.
- 기준 파일 게시가 실패하거나 중단되면 기존 바이트를 보존하고 다시 실행할 수 있다.

REVERTED_FAIL 계열 상수는 과거에 결함을 재현한 구현의 실패 예상 사례입니다.
현재 실행의 통과 건수와 구분합니다. SPECTRA_AXIS_GRAMMAR_GATE로 다른 구현을
대조할 수 있으며, 저장소 밖 사본에는 PYTHONPATH=scripts/common/common을 지정해
공통 모듈을 찾도록 합니다. 비교할 구현들에는 같은 실행 환경을 사용합니다.

사용:
    python3 scripts/common/data-integrity/test_check_axis_grammar.py

LLM 호출: 0건. 실제 코퍼스와 DB는 사용하지 않는다."""
from __future__ import annotations

import os
import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
# 환경변수로 비교할 검사기 구현을 선택한다. REVERTED_FAIL 계열은 과거 재현 기록이다.
GATE = Path(os.environ.get("SPECTRA_AXIS_GRAMMAR_GATE")
            or (HERE / "check_axis_grammar.py"))

sys.path.insert(0, str(HERE.parent / "common"))
import axis  # noqa: E402

#: 표본의 TSG는 레지스트리에서 고른다. 실제 경로는 각 임시 트리에서 만들므로,
#: 사용자가 아직 실행하지 않은 logs 디렉터리를 시험의 전제로 삼지 않는다.
HOME_TSG = next(iter(sorted(axis.VALID_TSGS)), None)
if HOME_TSG is None:
    raise SystemExit("🔴 레지스트리에 TSG가 없다 — 이 시험대의 전제가 성립하지 않는다.")
#: TSG가 하나뿐이면 다른 TSG의 WG 인식은 검사할 수 없다.
#: 이 경우에도 WG-first 경로 판정은 검사하며, 검사하지 못한 TSG 조합을 결과에 표시한다.
AWAY_TSG = next((t for t in sorted(axis.VALID_TSGS) if t != HOME_TSG), HOME_TSG)
THIRD_TSG = next((t for t in sorted(axis.VALID_TSGS) if t not in (HOME_TSG, AWAY_TSG)),
                 AWAY_TSG)
HOME_WG = axis.wgs_of(HOME_TSG)[0]
AWAY_WG = axis.wgs_of(AWAY_TSG)[0]
THIRD_WG = axis.wgs_of(THIRD_TSG)[0]
#: 어느 트리에도 없는, 그래서 선언으로만 존재할 수 있는 층 이름.
GHOST = "dead" + "-layer"

#: 파일명에만 적용되는 선언이다. 뒤에 경로가 이어지는 경우를 별도로 검사한다.
#: 확장자에 따른 면제와 구분하기 위해 확장자가 없는 이름을 사용한다.
LEAF = "leaf" + "-only"

#: 과거 결함 재현 구현에서 실패한 사례 번호.
REVERTED_FAIL = "①③④⑤⑧⑨⑪"

#: 선언 분기 보고를 이전 구현으로 바꿨을 때의 과거 실패 예상 사례.
GHOST_REVERTED_FAIL = "⑫"

#: 추적 목록과 실재 파일의 구분을 이전 구현으로 바꿨을 때의 과거 실패 예상 사례.
#: 당시 대조 결과는 13/14였다.
POPULATION_REVERTED_FAIL = "⑭"

#: 파일명 선언의 면제 범위를 이전 구현으로 바꿨을 때의 과거 실패 예상 사례.
LEAF_REVERTED_FAIL = "⑱"


def ph(kind: str) -> str:
    """검사 대상 리터럴로 오인되지 않도록 경로 자리표를 조립한다."""
    return "{" + kind + "}"


def gw(tree: str) -> str:
    """TREE_LAYOUT에서 첫 변수 세그먼트 앞의 고정 세그먼트를 /로 이어 반환한다.

    검사기의 _partition_slot_gateways와 같은 선언을 사용해 시험 경로를 만든다.
    """
    _, slots = axis.TREE_LAYOUT[tree]
    gateways: list[str] = []
    for seg in slots:
        if seg.startswith("="):
            gateways.append(seg[1:])
            continue
        break
    return "".join(g + "/" for g in gateways)


def run_gate(root: Path, gate: Path = GATE) -> tuple[int, str]:
    env = dict(os.environ, SPECTRA_AXIS_GRAMMAR_ROOT=str(root))
    r = subprocess.run([sys.executable, str(gate), "--strict"],
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def bed(tmp: Path, *, dirs: tuple[str, ...] = (), files: dict[str, str] | None = None,
        staged_gone: dict[str, str] | None = None) -> Path:
    """검사할 파일과 디렉터리를 임시 Git 저장소에 생성한다.

    검사기는 git ls-files로 추적·미추적 파일을 함께 수집하므로, 일반 파일은
    git init만으로 검사할 수 있다. staged_gone 항목만 git add 후 삭제하여
    색인에는 남아 있지만 본문을 읽을 수 없는 입력을 구성한다.
    """
    for d in dirs:
        (tmp / d).mkdir(parents=True, exist_ok=True)
    for rel, body in (files or {}).items():
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True,
                   capture_output=True, text=True)
    for rel, body in (staged_gone or {}).items():
        f = tmp / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body, encoding="utf-8")
        subprocess.run(["git", "add", "--", rel], cwd=tmp, check=True,
                       capture_output=True, text=True)
        f.unlink()
    return tmp


#: (이름, bed 인자, 기대 종료코드, 기대 근거)
CASES: list[tuple[str, dict, int, str]] = [
    (
        "① 디스크에 없는 타 TSG의 WG-first 경로를 거절한다",
        dict(dirs=("logs/common",),
             files={"docs/note.md": "산출은 logs/" + AWAY_WG + "/extract/ 아래에 놓인다.\n"}),
        1, f"logs/ 에 '{AWAY_WG}' 분기가 실재하지 않음",
    ),
    (
        "② 실재 분기의 타 TSG TSG-first 경로를 허용한다",
        dict(dirs=("logs/common", "logs/" + AWAY_TSG),
             files={"docs/note.md":
                    "산출은 logs/" + AWAY_TSG + "/formal/" + AWAY_WG + "/phase-0/extract/ 아래.\n"}),
        0, "",
    ),
    (
        "③ 코드의 WG-first 경로 합성을 정상 분기로 등록하지 않는다",
        dict(dirs=("logs/common",),
             files={"scripts/probe.py":
                    'from pathlib import Path\n'
                    'ROOT = Path(".")\n'
                    'OUT = ROOT / "logs" / "' + AWAY_WG + '" / "extract"\n'}),
        1, f"logs/ 에 '{AWAY_WG}' 분기가 실재하지 않음",
    ),
    (
        "④ 디스크에 실재해도 WG-first 디렉터리는 거절한다",
        dict(dirs=("logs/common", "logs/" + HOME_WG + "/phase-0")),
        1, f"logs/ 에 '{HOME_WG}' 분기가 실재하지 않음",
    ),
    (
        # phase 세그먼트를 제외해 세 번째 TSG의 WG 인식 여부만 비교한다.
        # phase가 있으면 다른 검사 조건만으로 위반이 검출되어 WG 인식 결함을
        # 구분할 수 없다. 그 입력은 과거 결함 구현에서도 통과했다.
        "⑤ 세 번째 TSG에 속한 WG-first 경로도 거절한다",
        dict(dirs=("docs/common",),
             files={"docs/common/note.md": "옛 자리는 docs/" + THIRD_WG + "/domain-vocab/ 였다.\n"}),
        1, f"docs/ 에 '{THIRD_WG}' 분기가 실재하지 않음",
    ),
    (
        "⑥ 정상 TSG-first (회귀 없음)",
        dict(dirs=("logs/common",
                   "logs/" + HOME_TSG + "/formal/" + HOME_WG + "/phase-0/extract")),
        0, "",
    ),
    (
        "⑦ 축 트리가 없는 루트는 검사 대상 부재로 실패한다",
        dict(dirs=("etc",)),
        1, "축 트리를 하나도 발견 못함",
    ),
    (
        # 레지스트리에 등록됐지만 아직 생성되지 않은 TSG 디렉터리를 구성한다.
        # 디스크에 없다는 이유만으로 유효한 TSG 경로를 위반으로 판정하면 안 된다.
        "⑧ 디스크에 아직 없는 등록 TSG의 TSG-first 경로를 허용한다",
        dict(dirs=("logs/common",),
             files={"docs/note.md":
                    "적재되면 logs/" + gw("logs") + AWAY_TSG + "/formal/" + AWAY_WG
                    + "/phase-0/ 에 놓인다.\n"}),
        0, "",
    ),
    (
        # TSG 위치의 올바른 자리표를 허용하는지 확인한다.
        # 실제 경로를 만들 때는 axis.tsg_of(wg)가 이 위치를 채운다.
        "⑨ TSG 칸이 자리표인 템플릿 (정상)",
        dict(dirs=("scripts/common",),
             files={"docs/note.md":
                    "코드는 scripts/" + gw("scripts") + ph("TSG") + "/formal/" + ph("WG")
                    + "/phase-" + ph("N") + "/ 를 조립한다.\n"}),
        0, "",
    ),
    (
        # ⑧⑨의 허용 조건을 잘못 확대하지 않도록 TSG 위치의 WG 자리표는 거절한다.
        "⑩ TSG 위치에 WG 자리표를 넣은 템플릿을 거절한다",
        dict(dirs=("docs/common",),
             files={"docs/common/note.md":
                    "옛 안은 docs/" + ph("wg") + "/phase-" + ph("phase") + "/specs/ 였다.\n"}),
        1, f"docs/ 에 '{ph('wg')}' 분기가 실재하지 않음",
    ),
    (
        # 코드에서 선언한 분기는 디스크에 없어도 경로 검사에서 허용한다.
        # 이 정책은 유지하면서, 선언에만 있는 분기가 보고서에 표시되는지 확인한다.
        # 이 사례의 종료 코드는 0이다.
        "⑫ 선언만 있고 디렉토리는 부재인 층이 리포트에 이름을 남긴다",
        dict(dirs=("logs/common",),
             files={"scripts/probe.py":
                    'from pathlib import Path\n'
                    'ROOT = Path(".")\n'
                    'OUT = ROOT / "logs" / "' + GHOST + '" / "extract"\n',
                    "docs/note.md":
                    "산출은 logs/" + GHOST + "/" + AWAY_WG + "/phase-0/ 아래에 놓인다.\n"}),
        0, "선언만 있고 디렉토리는 부재",
    ),
    (
        # ⑫와 같은 경로에서 코드 선언만 제거하면 위반으로 판정해야 한다.
        "⑬ 코드 선언을 제거하면 같은 경로가 위반이다",
        dict(dirs=("logs/common",),
             files={"docs/note.md":
                    "산출은 logs/" + GHOST + "/" + AWAY_WG + "/phase-0/ 아래에 놓인다.\n"}),
        1, f"logs/ 에 '{GHOST}' 분기가 실재하지 않음",
    ),
    (
        # git ls-files --cached에는 디스크에서 삭제된 항목도 남는다.
        # 부재 건수와 검사 오류를 함께 보고해야 하며, 읽지 못한 본문은 판정하지 않는다.
        # 과거 구현은 이 읽기 오류를 except OSError에서 무시했다.
        "⑭ 색인에만 남은 파일은 부재 건수와 검사 오류로 보고한다",
        dict(dirs=("logs/common",),
             staged_gone={"docs/note.md":
                          "산출은 logs/" + GHOST + "/" + AWAY_WG + "/phase-0/ 아래에 놓인다.\n"}),
        2, "디스크 부재 1건",
    ),
    (
        # 트리 그림의 들여쓰기와 가지를 전체 경로로 복원한 뒤,
        # 일반 경로와 같은 조건으로 잘못된 분기를 검출하는지 확인한다.
        "⑮ 트리 그림에서 복원한 경로도 검사한다",
        dict(dirs=("logs/common",),
             files={"docs/note.md":
                    "```\n"
                    "logs/\n"
                    "\u2514\u2500\u2500 " + GHOST + "/\n"
                    "    \u2514\u2500\u2500 " + AWAY_WG + "/\n"
                    "        \u2514\u2500\u2500 phase-0/\n"
                    "```\n"}),
        1, f"logs/ 에 '{GHOST}' 분기가 실재하지 않음",
    ),
    (
        # 경로 복원은 휴리스틱이므로 유효한 트리 그림도 함께 검사한다.
        # WG·phase 세그먼트가 있어도 올바른 TSG 경로는 위반으로 보고하면 안 된다.
        "⑯ 성한 트리 그림에 오탐이 없다",
        dict(dirs=("logs/common", "logs/" + HOME_TSG),
             files={"docs/note.md":
                    "```\n"
                    "logs/\n"
                    "\u2514\u2500\u2500 " + HOME_TSG + "/formal/" + HOME_WG + "/\n"
                    "    \u2514\u2500\u2500 phase-0/\n"
                    "```\n"}),
        0, "",
    ),
    (
        # 경로가 아닌 줄을 만난 뒤 더 깊은 줄이 나오면, 앞선 형제 경로를
        # 부모로 재사용하지 않아야 한다. 과거 구현은 한 파일에서 거짓 위반 11건을 냈다.
        # 같은 깊이의 다음 줄만 있는 입력은 그 결함 구현에서도 통과했으므로,
        # 여기서는 반드시 더 깊은 줄을 포함한다.
        "⑰ 거절된 줄이 이웃을 부모로 물려주지 않는다",
        dict(dirs=("logs/common", "logs/" + HOME_TSG),
             files={"docs/note.md":
                    "```\n"
                    "logs/\n"
                    "\u251c\u2500\u2500 README.md\n"
                    "\u251c\u2500\u2500 \uc124\uba85\ub9cc \uc788\ub294 \uc904\uc774\ub77c \uacbd\ub85c\uac00 \uc544\ub2c8\ub2e4\n"
                    "\u2502   \u2514\u2500\u2500 " + AWAY_WG + "/\n"
                    "\u2514\u2500\u2500 " + HOME_TSG + "/formal/" + HOME_WG + "/\n"
                    "```\n"}),
        0, "",
    ),
    (
        # 마지막 경로 세그먼트만 참조한 입력은 분기 선언으로 등록하지 않는다.
        # 중간 세그먼트와 구분해 분기 census에 파일 이름이 포함되는지 확인한다.
        "⑱ 마지막 파일명 선언을 디렉터리 분기로 등록하지 않는다",
        dict(dirs=("logs/common",),
             files={"scripts/probe.py":
                    'from pathlib import Path\n'
                    'ROOT = Path(".")\n'
                    'OUT = ROOT / "logs" / "' + LEAF + '"\n',
                    "docs/note.md":
                    "산출은 logs/" + LEAF + "/" + AWAY_WG + "/phase-0/extract/ 아래에 놓인다.\n"}),
        1, f"logs/ 에 '{LEAF}' 분기가 실재하지 않음",
    ),
    (
        "⑲ 공통 범위의 선언된 WG-first 디렉토리 (정상)",
        dict(dirs=("logs/common/verification", "logs/common/" + HOME_WG + "/verification")),
        0, "",
    ),
    (
        "⑳ 아직 생성하지 않은 공통 범위 WG 경로 (정상)",
        dict(dirs=("logs/common/verification",),
             files={"docs/note.md": "기록은 logs/common/" + AWAY_WG + "/verification/ 아래.\n"}),
        0, "",
    ),
    (
        "㉑ 공통 범위 WG 자리표 (정상)",
        dict(dirs=("logs/common/verification",),
             files={"docs/note.md":
                    "기록은 logs/common/" + ph("WG") + "/phase-" + ph("N") + "/ 아래.\n"}),
        0, "",
    ),
    (
        "㉒ WG 칸에 TSG 자리표를 넣으면 위반",
        dict(dirs=("logs/common/verification",),
             files={"docs/note.md":
                    "잘못된 기록은 logs/common/" + ph("TSG") + "/phase-" + ph("N") + "/ 아래.\n"}),
        1, f"logs/common/ 에 '{ph('TSG')}' 분기가 실재하지 않음",
    ),
    (
        "㉓ WG 칸의 미등록 이름은 위반",
        dict(dirs=("logs/common/verification",),
             files={"docs/note.md":
                    "잘못된 기록은 logs/common/" + "unknown-partition/phase-0/ 아래.\n"}),
        1, "logs/common/ 에 'unknown-partition' 분기가 실재하지 않음",
    ),
    (
        "㉔ 선언된 공통 범위 WG 경로 합성 (정상)",
        dict(dirs=("logs/common/verification",),
             files={"scripts/probe.py":
                    'from pathlib import Path\nROOT = Path(".")\n'
                    'OUT = ROOT / "logs" / "common" / "' + HOME_WG + '" / "verification"\n'}),
        0, "",
    ),
    (
        "㉕ WG 칸의 다른 종류 자리표를 코드로 합성해도 위반",
        dict(dirs=("logs/common/verification",),
             files={"scripts/probe.py":
                    'from pathlib import Path\nROOT = Path(".")\n'
                    'OUT = ROOT / "logs" / "common" / "' + ph("TSG") + '" / "phase-0"\n'}),
        1, f"logs/common/ 에 '{ph('TSG')}' 분기가 실재하지 않음",
    ),
    (
        "㉖ WG 앞에 phase 층을 두면 위반",
        dict(dirs=("logs/common/verification", "logs/common/" + "phase-0/" + HOME_WG)),
        1, "logs/common/ 에 'phase-0' 분기가 실재하지 않음",
    ),
    (
        "㉗ WG 접두 템플릿은 선언된 WG 칸에서만 허용",
        dict(dirs=("logs/common/verification",),
             files={"docs/note.md":
                    "기록은 logs/common/" + HOME_WG.rstrip("0123456789")
                    + ph("N") + "/verification/ 아래.\n"}),
        0, "",
    ),
    (
        "㉚ 일반 분기 없는 WG 전용 트리에서도 phase-first는 위반",
        dict(dirs=("logs/common/" + HOME_WG, "logs/common/" + "phase-0/" + HOME_WG)),
        1, "logs/common/ 에 'phase-0' 분기가 실재하지 않음",
    ),
    (
        "㉛ 일반 분기 없는 WG 전용 트리에서도 잘못된 자리표는 위반",
        dict(dirs=("logs/common/" + HOME_WG,),
             files={"docs/note.md":
                    "잘못된 기록은 logs/common/" + ph("TSG") + "/phase-" + ph("N") + "/ 아래.\n"}),
        1, f"logs/common/ 에 '{ph('TSG')}' 분기가 실재하지 않음",
    ),
    (
        "㉜ 일반 분기 없는 WG 전용 트리의 선언된 WG는 정상",
        dict(dirs=("logs/common/" + HOME_WG,),
             files={"docs/note.md":
                    "기록은 logs/common/" + AWAY_WG + "/verification/ 아래.\n"}),
        0, "",
    ),
    (
        "㉝ 총회 파티션을 잘못된 트리 루트에 두면 위반",
        dict(dirs=("logs/common",),
             files={"docs/note.md":
                    "잘못된 기록은 logs/" + axis.plenary_of(HOME_TSG) + "/extract/ 아래.\n"}),
        1, f"logs/ 에 '{axis.plenary_of(HOME_TSG)}' 분기가 실재하지 않음",
    ),
    (
        "㉞ 총회 파티션의 잘못된 합성은 분기로 학습하지 않는다",
        dict(dirs=("logs/common",),
             files={"scripts/probe.py":
                    'from pathlib import Path\nROOT = Path(".")\n'
                    'OUT = ROOT / "logs" / "' + axis.plenary_of(HOME_TSG) + '" / "extract"\n'}),
        1, f"logs/ 에 '{axis.plenary_of(HOME_TSG)}' 분기가 실재하지 않음",
    ),
    (
        "㉟ 총회 파티션은 선언된 WG 칸에서 정상",
        dict(dirs=("logs/common/" + axis.plenary_of(HOME_TSG),),
             files={"docs/note.md":
                    "기록은 logs/common/" + axis.plenary_of(HOME_TSG) + "/verification/ 아래.\n"}),
        0, "",
    ),
]


def input_and_publication_probes():
    """Actual entrypoint rejects unread input and preserves a failed freeze."""
    spec = importlib.util.spec_from_file_location("axis_gate_boundary_probe", GATE)
    gate = importlib.util.module_from_spec(spec)
    with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, stdout="", stderr="")):
        spec.loader.exec_module(gate)
    import atomic_io

    with tempfile.TemporaryDirectory() as td:
        root = bed(Path(td), dirs=("logs/common",), files={"docs/good.md": "Valid text.\n"})
        baseline = root / "baseline.json"

        def run(*args):
            output = io.StringIO()
            with patch.object(gate, "SCAN_ROOT", root), patch.object(gate, "BASELINE", baseline), \
                    patch.object(gate, "_NESTED", []), patch.object(sys, "argv", ["gate", *args]), \
                    contextlib.redirect_stdout(output):
                code = gate.main()
            return code, output.getvalue()

        for rel in ("scripts/bad.py", "docs/bad.md"):
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"invalid\xff")
            before = path.read_bytes()
            code, out = run("--strict")
            yield "invalid UTF8 rejects " + rel, code == 2 and "검사 오류" in out and path.read_bytes() == before, out
            path.write_bytes(b"\xef\xbb\xbf# valid UTF8 BOM\n")
            code, out = run("--strict")
            yield "valid BOM repair " + rel, code == 0, out
            original = Path.read_text

            def fail(selected, *args, **kwargs):
                if selected == path:
                    raise OSError("synthetic read failure")
                return original(selected, *args, **kwargs)

            with patch.object(Path, "read_text", fail):
                code, out = run("--strict")
            yield "read OSError rejects " + rel, code == 2 and "검사 오류" in out, out
            try:
                with patch.object(Path, "read_text", side_effect=KeyboardInterrupt):
                    run("--strict")
            except KeyboardInterrupt:
                interrupted = True
            else:
                interrupted = False
            code, out = run("--strict")
            yield "read interruption and retry " + rel, interrupted and code == 0, out
            path.unlink()

        path = root / "scripts/bad.py"
        path.write_text("def broken(:\n")
        code, out = run("--strict")
        yield "Python syntax rejects", code == 2 and "scripts/bad.py" in out, out
        path.write_text("# repaired\n")
        code, out = run("--strict")
        yield "Python syntax repaired retry", code == 0, out
        with patch.object(gate, "source_files", wraps=gate.source_files) as inventory, \
                patch.object(gate.ast, "parse", wraps=gate.ast.parse) as parser:
            code, out = run("--strict")
        yield "single inventory and Python AST snapshot", code == 0 and inventory.call_count == 1 and parser.call_count == 1, out
        for raw in ("[]", '{"frozen":false}', '{"frozen":[1]}', "{"):
            baseline.write_text(raw)
            code, out = run("--strict")
            yield "invalid baseline rejects " + raw, code == 2 and baseline.read_text() == raw, out
        baseline.write_text('{"frozen":[]}\n')
        old = baseline.read_bytes()
        for operation in ("fsync", "replace"):
            for failure in (OSError, KeyboardInterrupt):
                with patch.object(atomic_io.os, operation, side_effect=failure("synthetic freeze failure")):
                    try:
                        code, out = run("--freeze")
                    except KeyboardInterrupt:
                        code, out = 130, "interrupted"
                good = code in (2, 130) and baseline.read_bytes() == old and not list(root.glob(".baseline.json.*.tmp"))
                yield "freeze preservation " + operation + failure.__name__, good, out
                code, out = run("--freeze")
                yield "freeze repaired retry " + operation + failure.__name__, code == 0 and not list(root.glob(".baseline.json.*.tmp")), out
                baseline.write_bytes(old)


def main() -> int:
    ok = 0
    for name, kw, want_code, want_text in CASES:
        with tempfile.TemporaryDirectory() as td:
            root = bed(Path(td), **kw)
            code, out = run_gate(root)
        good = code == want_code and (not want_text or want_text in out)
        ok += good
        print(f"{'✅' if good else '🔴'} {name}")
        print(f"     기대 exit={want_code} 근거={want_text!r} · 실제 exit={code}")
        if not good:
            print("     --- 게이트 출력 ---")
            for ln in out.strip().splitlines():
                print(f"     {ln}")

    # 종료 코드뿐 아니라 WG-first 디렉터리가 정상 분기로 등록되지 않았는지도 확인한다.
    # 잘못 등록하면 해당 분기의 다른 경로까지 위반 검사에서 제외될 수 있다.
    with tempfile.TemporaryDirectory() as td:
        root = bed(Path(td), dirs=("logs/common",),
                   files={"scripts/probe.py":
                          'from pathlib import Path\n'
                          'ROOT = Path(".")\n'
                          'OUT = ROOT / "logs" / "' + AWAY_WG + '" / "extract"\n'})
        _, out = run_gate(root)
    line = next((ln for ln in out.splitlines() if ln.startswith("발견된 분기 logs/")), "")
    good = bool(line) and f"'{AWAY_WG}'" not in line
    ok += good
    print(f"{'✅' if good else '🔴'} ⑪ 옛-축 합성이 분기 목록에 등재되지 않는다")
    print(f"     {line or '(분기 목록 줄 없음)'}")

    # WG 이름은 경로 API와 그 역방향 읽기 양쪽에서 동일한 자리로 돌아와야 한다.
    root = Path(".").resolve()
    good = axis.tree_root("logs_common", root=root) == root / "logs" / "common"
    for wg in axis.ALL_PARTITIONS:
        path = axis.tree_path("logs_common", wg=wg, root=root)
        good = good and path == root / "logs" / "common" / wg
        good = good and axis.tree_parse("logs_common", path / "receipt.json", root=root) == {
            "wg": wg, "rest": ("receipt.json",),
        }
    ok += good
    print(f"{'✅' if good else '🔴'} ㉘ 공통 범위 모든 WG 경로 API 왕복")

    # TSG 머리를 WG 칸에도 허용하면 같은 문자열이 전혀 다른 역할로 놓인다.
    good = True
    for head in axis.TSG_HEADS:
        try:
            axis.tree_path("logs_common", head=head, root=root)
        except axis.TreeGrammarError:
            pass
        else:
            good = False
        good = good and axis.tree_parse(
            "docs", axis.tree_path("docs", head=head, root=root), root=root,
        ) == {"head": head, "rest": ()}
    ok += good
    print(f"{'✅' if good else '🔴'} ㉙ TSG 머리는 기존 TSG 칸에만 허용")

    additional = 0
    for name, good, detail in input_and_publication_probes():
        additional += 1
        ok += good
        print(f"{'✅' if good else '🔴'} {name}")
        if not good:
            print(detail)
    total = len(CASES) + 3 + additional
    print(f"\n{ok}/{total} {'✅' if ok == total else '🔴'}")
    if len({HOME_TSG, AWAY_TSG, THIRD_TSG}) < 3:
        print(f"레지스트리 TSG {len(axis.VALID_TSGS)}개 — ①⑤ 는 다른 TSG 의 WG 인식을 가르지 않았다")
    print(f"되돌린 사본에서 떨어져야 하는 자리: {REVERTED_FAIL}")
    print(f"선언 분기 보고를 이전 구현으로 바꿨을 때의 실패 예상 사례: {GHOST_REVERTED_FAIL}")
    print(f"추적 파일 분류를 이전 구현으로 바꿨을 때의 실패 예상 사례: {POPULATION_REVERTED_FAIL}")
    print(f"파일명 선언의 허용 범위를 이전 구현으로 바꿨을 때의 실패 예상 사례: {LEAF_REVERTED_FAIL}")
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
