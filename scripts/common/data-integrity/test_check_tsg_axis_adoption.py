#!/usr/bin/env python3
"""TSG 경로 검사기의 합성 입력 회귀 검사.

TemporaryDirectory에 작은 Python 파일을 만들고 실제 검사기를 실행한다.
정상 경로·상류 URL·고정 WG 경로, 위반 경로, 선언에 따른 면제, 이름 결속,
검사 대상의 부재를 종료 코드와 출력으로 구분한다. 실제 데이터와 DB는 사용하지 않는다.

Usage:
    python3 scripts/common/data-integrity/test_check_tsg_axis_adoption.py

Exit: 0 = 전부 통과 / 1 = 실패 사례 있음
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_tsg_axis_adoption.py"

sys.path.insert(0, str(HERE.parent / "common"))
import axis  # noqa: E402

#: 실제 검사기의 SCOPE를 사용해 모든 검사 디렉터리에 합성 파일을 만든다.
#: 빠진 디렉터리가 있으면 입력 부재 오류가 먼저 발생해 경로 판정 자체를 검사할 수 없다.
_spec = importlib.util.spec_from_file_location("_tsg_axis_adoption_gate", GATE)
_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gate)  # 최상위는 선언뿐이다 — main() 은 __main__ 가드 안
GATE_SCOPES = tuple(_gate.SCOPE)

#: 표본 TSG와 WG는 레지스트리에서 얻어 이름 변경을 반영한다.
#: 각 사례는 한 TSG 안의 경로식만 비교하므로 정렬된 첫 TSG를 사용한다.
HOME_TSG = sorted(axis.VALID_TSGS)[0]
HOME_WGS = list(axis.wgs_of(HOME_TSG))
HOME_WG = HOME_WGS[0]
HOME_PLENARY = axis.plenary_of(HOME_TSG)
HOME_FTP = axis.ftp_root(HOME_TSG)

WG_LIST = f"WGS = {HOME_WGS!r}\n"


def run_gate(root: Path) -> tuple[int, str]:
    env = dict(os.environ, SPECTRA_AXIS_ADOPTION_ROOT=str(root))
    r = subprocess.run([sys.executable, str(GATE), "--verbose"],
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def bed(tmp: Path, body: str) -> Path:
    """검사할 코드는 scripts/common에 넣고 다른 검사 디렉터리도 구성한다.

    다른 디렉터리에는 유효한 파일을 넣어 입력 부재 오류와 경로 위반을 구분한다.
    """
    d = tmp / "scripts" / "common" / "probe"
    d.mkdir(parents=True)
    (d / "sample.py").write_text("from pathlib import Path\nROOT = Path('.')\n" + body,
                                 encoding="utf-8")
    for scope in GATE_SCOPES:
        s = tmp / scope
        if s.is_dir():
            continue
        s.mkdir(parents=True)
        (s / "inert.py").write_text("VALUE = 1\n", encoding="utf-8")
    return tmp


CASES = [
    # (이름, 본문, 기대 종료 코드, 해당 판정에서 출력해야 할 문구)
    # 여러 판정이 같은 아이콘을 사용하므로 아이콘만 비교하지 않고 구체적인 문구도 대조한다.
    ("기본 사례: WG 순회가 있으나 TSG 리터럴 없음",
     WG_LIST + 'for wg in WGS:\n    p = ROOT / "data" / "corpus" / wg\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    ("① 공식 FTP URL은 로컬 경로 검사에서 제외",
     WG_LIST + f'FTP = {{"{HOME_PLENARY}": "https://www.3gpp.org/ftp/{HOME_FTP}/{HOME_PLENARY}"}}\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    ("① 상류 FTP URL을 한 식에서 이어 붙여도 제외한다",
     f'url = "https://www.3gpp.org/ftp/{HOME_FTP}/{HOME_PLENARY}/" + meeting\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    ("① 상류 URL의 분리된 경로 조각도 외부 레이아웃이다",
     f'base = "https://www.3gpp.org/ftp/"\nurl = base + "{HOME_PLENARY}/" + meeting\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    ("② 가변 경로 위반에 해당하지 않는 TSG 참조는 참고 항목으로 보고",
     WG_LIST + f'p = ROOT / "plenary" / "{HOME_PLENARY}" / "archive"\n',
     0, "🟡 WG 목록·TSG 리터럴이 있으나 가변 경로 고정으로 분류되지 않은 파일"),

    ("② TSG와 WG가 모두 고정된 경로는 허용",
     WG_LIST + 'for layer in ("formal", "email"):\n'
               f'    p = ROOT / "corpus" / "{HOME_TSG}" / layer / "{HOME_WG}"\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    ("③ 경로 결합에서 TSG가 고정되고 WG가 변하는 경우",
     WG_LIST + f'for wg in WGS:\n    p = ROOT / "data" / "corpus" / "{HOME_TSG}" / wg\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    ("③ f-string에서 TSG가 고정되고 WG가 변하는 경우",
     WG_LIST + f'for wg in WGS:\n    p = f"data/corpus/tsg/{HOME_TSG}/formal/{{wg}}"\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    # 같은 식의 문자열 덧셈도 TSG 고정 경로로 식별해야 한다.
    # 아래의 문장 간 전달 사례와 달리 이 입력은 변수 이름 추적을 거치지 않는다.
    ("③ 문자열 덧셈에서 TSG가 고정되고 WG가 변하는 경우",
     WG_LIST + f'for wg in WGS:\n    p = "data/corpus/tsg/{HOME_TSG}/formal/" + wg\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    # 전역 WG 목록이 없어도 함수 인자를 쓰는 경로식 자체로 위반을 식별해야 한다.
    ("③ WG 목록이 없어도 함수 인자의 경로식을 검사",
     f'def f(wg):\n    return ROOT / "corpus" / "{HOME_TSG}" / "formal" / wg\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    ("⑤ 앞 문장의 고정 TSG 경로에 가변 WG를 결합",
     WG_LIST + f'LOGS = ROOT / "logs" / "{HOME_TSG}" / "formal"\n'
               'for wg in WGS:\n    p = LOGS / wg\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    # 별도 문장에서 정의한 PREFIX의 값을 추적한 뒤 문자열 덧셈을 판정한다.
    # 한 식의 덧셈 처리와 변수 추적을 각각 확인하기 위해 두 사례를 분리한다.
    ("⑤ 앞 문장의 고정 TSG 문자열에 가변 WG를 덧셈",
     WG_LIST + f'PREFIX = "data/corpus/tsg/{HOME_TSG}/formal/"\n'
               'for wg in WGS:\n    p = PREFIX + wg\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    # 문자열 덧셈 자체는 위반이 아니다. 고정된 TSG가 없는 경로는 허용해야 한다.
    ("⑤ TSG를 고정하지 않은 문자열 덧셈은 허용",
     WG_LIST + 'PREFIX = "data/corpus/formal/"\n'
               'for wg in WGS:\n    p = PREFIX + wg\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    # f-string 안에 TSG 리터럴이 없어도 LOGS 변수의 고정 TSG를 추적해야 한다.
    ("⑤ 앞 문장의 고정 TSG 경로를 f-string에서 사용",
     WG_LIST + f'LOGS = ROOT / "logs" / "{HOME_TSG}" / "formal"\n'
               'for wg in WGS:\n    p = f"{LOGS}/{wg}"\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    # 고정 TSG가 없는 f-string은 허용해야 한다.
    ("⑤ TSG를 고정하지 않은 경로의 f-string은 허용",
     WG_LIST + 'LOGS = ROOT / "logs" / "formal"\n'
               'for wg in WGS:\n    p = f"{LOGS}/{wg}"\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    ("⑤ 고정 TSG 디렉터리에서 하위 이름을 수집하는 경우",
     f'LOGS = ROOT / "logs" / "{HOME_TSG}" / "formal"\n'
     'names = [d.name for d in LOGS.iterdir()]\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    ("⑤ argparse의 기본 경로가 단일 TSG로 고정된 경우",
     'import argparse\n'
     f'DEFAULT = "scripts/tsg/{HOME_TSG}/formal"\n'
     'ap = argparse.ArgumentParser()\n'
     'ap.add_argument("--path", default=DEFAULT)\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    ("⑤ 여러 디렉터리를 포함한 경로 상수도 분리해 검사",
     WG_LIST + f'for wg in WGS:\n    p = ROOT / "logs/tsg/{HOME_TSG}/formal" / wg\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    ("⑤ 범위 선언이 있으면 문장 간 전달 검사를 면제하고 보고",
     f'COVERED_TSGS = ("{HOME_TSG}",)\n' + WG_LIST +
     f'LOGS = ROOT / "logs" / "{HOME_TSG}" / "formal"\n'
     'for wg in WGS:\n    p = LOGS / wg\n',
     0, "🔵"),

    ("⑤ 선언이 있어도 한 식 안에 흩어진 리터럴은 면제하지 않는다",
     f'COVERED_TSGS = ("{HOME_TSG}",)\n' + WG_LIST +
     f'for wg in WGS:\n    p = ROOT / "data" / "corpus" / "{HOME_TSG}" / wg\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    ("⑤ 변수에 저장한 TSG 경로 조각도 검사",
     f'WG_KEY = "{HOME_PLENARY}"\n'
     'MTG = ROOT / "data" / "meetings" / WG_KEY\n'
     'names = [d.name for d in MTG.iterdir()]\n',
     1, "🔴 TSG를 고정한 채 가변 경로를 합성하는 파일"),

    # 한 번만 대입한 변수만 상수로 추적한다. 여러 번 대입한 값은 구문만으로 확정하지 않는다.
    ("⑤ 여러 번 대입된 변수는 상수로 추적하지 않음",
     'import os\n'
     f'TSG = "{HOME_TSG}"\n'
     f'TSG = os.environ.get("SPECTRA_TSG", "{HOME_TSG}")\n'
     'p = ROOT / "logs" / TSG\n'
     'names = [d.name for d in p.iterdir()]\n',
     0, "✅ 정적 검사에서 TSG가 고정된 가변 경로식 없음"),

    ("⑤ TSG와 WG가 모두 고정된 경로의 phase 변경은 허용",
     WG_LIST + f'LOGS = ROOT / "logs" / "{HOME_TSG}" / "formal" / "{HOME_WG}"\n'
               'for phase in (0, 1):\n    p = LOGS / f"phase-{phase}"\n',
     0, "🟡 WG 목록·TSG 리터럴이 있으나 가변 경로 고정으로 분류되지 않은 파일"),
]


def main() -> int:
    failed = 0
    for name, body, want_code, want_frag in CASES:
        with tempfile.TemporaryDirectory() as td:
            code, out = run_gate(bed(Path(td), body))
        ok = code == want_code and want_frag in out
        print(f"  {'✅' if ok else '🔴'} {name}  (exit={code}, 기대={want_code})")
        if not ok:
            failed += 1
            print("      ---- 게이트 출력 ----")
            for line in out.splitlines():
                print(f"      {line}")

    # 검사 디렉터리가 하나도 없으면 미검사 상태를 성공으로 처리하지 않는다.
    with tempfile.TemporaryDirectory() as td:
        code, out = run_gate(Path(td))
    ok = code == 1 and "부재" in out
    print(f"  {'✅' if ok else '🔴'} ④ 검사 디렉터리가 없으면 실패  (exit={code}, 기대=1)")
    if not ok:
        failed += 1
        for line in out.splitlines():
            print(f"      {line}")

    # 정상 파일 하나가 있어도 다른 입력을 읽거나 파싱하지 못하면 실패해야 한다.
    for label, content in (("빈 검사 디렉터리", None), ("혼합 구문 오류", b"def broken(:\n"),
                           ("혼합 인코딩 오류", b"\xff")):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for scope in GATE_SCOPES:
                (root / scope).mkdir(parents=True)
            if content is not None:
                bed(root, "VALUE = 1\n")
                (root / "scripts/common/broken.py").write_bytes(content)
            code, out = run_gate(root)
        ok = code == 1 and "입력 관측이 완료되지 않아" in out
        print(f"  {'✅' if ok else '🔴'} {label} (exit={code}, 기대=1)")
        if not ok:
            failed += 1
            print(out)

    print(f"\n{'✅ 전부 통과' if not failed else f'🔴 실패 {failed}'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
