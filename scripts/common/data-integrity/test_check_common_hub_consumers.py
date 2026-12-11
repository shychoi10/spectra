#!/usr/bin/env python3
"""공용 모듈 호출부 검사의 합성 회귀 사례.

모듈별 외부 호출부 유무, 공개 심볼 census, 정적으로 해석 가능한 동적 참조를 대조한다.
빈 허브와 소스 파싱 실패가 검사 결과에 포함되는지도 확인한다. 제품 모듈을 실행하지 않는다."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_common_hub_consumers.py"


def run_gate(root: Path) -> tuple[int, str]:
    env = dict(os.environ, SPECTRA_HUB_CONSUMERS_ROOT=str(root))
    r = subprocess.run([sys.executable, str(GATE), "--verbose"],
                       capture_output=True, text=True, env=env)
    return r.returncode, r.stdout + r.stderr


def bed(tmp: Path, hub_body: str, consumer_body: str | None,
        extra: dict[str, str] | None = None) -> Path:
    """표면 = 허브 모듈 한 벌 + (선택) 호출부 한 벌."""
    hub = tmp / "scripts" / "common" / "common"
    hub.mkdir(parents=True)
    (hub / "sample_hub.py").write_text(hub_body, encoding="utf-8")
    if consumer_body is not None:
        d = tmp / "scripts" / "common" / "probe"
        d.mkdir(parents=True)
        (d / "reader.py").write_text(consumer_body, encoding="utf-8")
    for rel, body in (extra or {}).items():
        p = tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    return tmp


HUB_TWO = 'BASE = 1\n\n\ndef helper():\n    return BASE\n'

CASES = [
    # (이름, 허브 본문, 호출부 본문, 기대 종료코드, 있어야 할 전언, 없어야 할 전언)
# 조각은 **전언**을 가리킨다 — 표지 글리프(🔴 · 🟡)는 게이트 안에서 여러 뜻에
# 쓰이므로, 글리프로 단언하면 무관한 전언 하나에 이 표의 모든 사례가 실패한다.
    ("바닥 — 허브를 읽는 코드가 있다",
     HUB_TWO, "import sample_hub\n\nprint(sample_hub.helper())\n",
     0, "✅ 소비처 없는 허브 모듈 없음", "소비처가 하나도 없는 허브 모듈"),

    ("① 밖에서 아무도 읽지 않는 허브는 막는다",
     HUB_TWO, None,
     1, "🔴 소비처가 하나도 없는 허브 모듈: 1", None),

    ("① 소비처가 기록물에만 있으면 살아 있는 것이 아니다",
     HUB_TWO, None,
     1, "소비처가 하나도 없는 허브 모듈", None),

    ("② 아무도 안 읽는 공개 심볼은 이름으로 적되 막지 않는다",
     'BASE = 1\n\n\ndef helper():\n    return BASE\n\n\ndef orphan():\n    return 2\n',
     "import sample_hub\n\nprint(sample_hub.helper())\n",
     0, "sample_hub.orphan", None),

    ("③ 제 모듈 안에서만 쓰이는 이름은 죽은 것이 아니다",
     HUB_TWO, "from sample_hub import helper\n\nprint(helper())\n",
     0, "✅ 소비처 없는 허브 모듈 없음", "어디에서도 읽히지 않는 공개 심볼"),

    ("③ 동적 import 만으로도 소비처다",
     HUB_TWO,
     'import importlib\n\nm = importlib.import_module("sample_hub")\nprint(m.helper())\n',
     0, "✅ 소비처 없는 허브 모듈 없음", "소비처가 하나도 없는 허브 모듈"),

    ("③ 문자열로 꺼낸 속성도 읽은 것이다",
     'BASE = 1\n\n\ndef helper():\n    return BASE\n\n\ndef by_name():\n    return 3\n',
     'import sample_hub\n\nprint(sample_hub.helper(), getattr(sample_hub, "by_name")())\n',
     0, "✅ 소비처 없는 허브 모듈 없음", "어디에서도 읽히지 않는 공개 심볼"),

    ("③ `__all__` 이 있으면 그것이 선언 표면이다",
     '__all__ = ["helper"]\n\nSCRATCH = 9\n\n\ndef helper():\n    return SCRATCH\n',
     "import sample_hub\n\nprint(sample_hub.helper())\n",
     0, "공개 심볼 1", "어디에서도 읽히지 않는 공개 심볼"),

    # 시험을 호출부로 세면 "시험만 있는 죽은 허브" 가 호출부 1 로 덮인다. 동시에
    # 허브 옆의 시험 파일이 허브 목록에 포함되면 별도 위반이 발생하므로, 두 자리를 함께 잠근다.
    ("① 시험만 읽는 허브는 살아 있는 것이 아니다 (그리고 시험은 허브가 아니다)",
     HUB_TWO, None,
     1, "기대 1",
     None),
]

EXTRA = {
    2: {"logs/record/old_reader.py": "import sample_hub\n\nprint(sample_hub.helper())\n"},
    8: {"scripts/common/common/test_sample_hub.py":
        "import sample_hub\n\nassert sample_hub.helper() == 1\n"},
}


def dynamic_reader(expression, *, mapping=None, setup="", local="", importer="importlib.import_module",
                   imports="import importlib\n"):
    """The module name must come from the import argument, rather than a string census."""
    if mapping is None:
        mapping = "ENGINES = {'run': 'sample_hub', 'other': 'unrelated'}\n"
    return (imports + mapping + setup + "def load(mode):\n" + local
            + f"    return {importer}({expression}, __package__)\n")


def dynamic_case(name, source, consumed):
    return (name, HUB_TWO, source, 0 if consumed else 1,
            "✅ 소비처 없는 허브 모듈 없음" if consumed else "소비처가 하나도 없는 허브 모듈", None)


DYNAMIC_CASES = [
    dynamic_case("① 모듈의 뒤 import는 앞 호출에 바인딩되지 않는다",
                 "importlib.import_module('sample_hub')\nimport importlib\n", False),
    dynamic_case("① 함수의 뒤 import는 앞 지역 호출에 바인딩되지 않는다",
                 "def f():\n    loader.import_module('sample_hub')\n    import importlib as loader\n", False),
    dynamic_case("③ class 뒤 import 전에는 바깥 importer를 사용한다",
                 "import importlib\nclass C:\n    importlib.import_module('sample_hub')\n    import importlib\n", True),
    dynamic_case("① 동명 사용자 spec factory는 import가 아니다",
                 "def spec_from_file_location(name, path): return name\n"
                 "spec_from_file_location('x', 'sample_hub.py')\n", False),
    dynamic_case("① factory의 표시 이름은 실제 소스 경로가 아니다",
                 "import importlib.util\nimportlib.util.spec_from_file_location('sample_hub', 'other.py')\n", False),
    dynamic_case("③ stdlib factory의 실제 소스 경로를 센다",
                 "import importlib.util\nimportlib.util.spec_from_file_location('x', 'common/sample_hub.py')\n", True),
    dynamic_case("③ util 별명의 location 키워드를 센다",
                 "import importlib.util as loader\nloader.spec_from_file_location(name='x', location='sample_hub.py')\n", True),
    dynamic_case("③ 직접 가져온 factory 별명을 센다",
                 "from importlib.util import spec_from_file_location as factory\nfactory('x', 'sample_hub.py')\n", True),
    dynamic_case("① 교체된 factory는 stdlib 신원을 보증하지 않는다",
                 "import importlib.util\nimportlib.util.spec_from_file_location = fake\n"
                 "importlib.util.spec_from_file_location('x', 'sample_hub.py')\n", False),
    dynamic_case("③ class의 뒤 대입은 앞 호출의 바깥 importer를 가리지 않는다",
                 "import importlib\nclass C:\n    importlib.import_module('sample_hub')\n    importlib = None\n", True),
    dynamic_case("③ comprehension 반복변수는 바깥 importer를 가리지 않는다",
                 "import importlib\n[None for importlib in ()]\n"
                 "importlib.import_module('sample_hub')\n", True),
    dynamic_case("③ comprehension 첫 iterable은 바깥 scope에서 평가한다",
                 "import importlib\n[None for importlib in importlib.import_module('sample_hub')]\n", True),
    dynamic_case("① comprehension 내부 importer 이름은 반복변수에 가린다",
                 "import importlib\n[importlib.import_module('sample_hub') for importlib in loaders]\n", False),
    dynamic_case("① comprehension selector로 유한 dict 전체를 추측하지 않는다",
                 "import importlib\nENGINES={'run':'sample_hub'}\n"
                 "def load(mode):\n    return [importlib.import_module(ENGINES[mode]) for mode in unknown]\n", False),
    dynamic_case("③ 함수 기본값은 인자 scope 밖에서 평가한다",
                 "import importlib\ndef f(importlib=importlib.import_module('sample_hub')):\n    pass\n", True),
    dynamic_case("③ lambda 기본값은 인자 scope 밖에서 평가한다",
                 "import importlib\nf = lambda importlib=importlib.import_module('sample_hub'): None\n", True),
    dynamic_case("① comprehension walrus는 둘러싼 모듈 이름을 변경한다",
                 "MODULE='sample_hub'\n[(MODULE := unknown) for x in values]\n__import__(MODULE)\n", False),
    dynamic_case("③ nested lambda walrus는 바깥 문자열을 변경하지 않는다",
                 "MODULE='sample_hub'\n[lambda: (MODULE := unknown) for x in values]\n__import__(MODULE)\n", True),
    dynamic_case("③ 일반 annotation은 정의 시 평가한다",
                 "import importlib\ndef f(x: importlib.import_module('sample_hub')):\n    pass\n", True),
    dynamic_case("① future annotation은 runtime import 소비가 아니다",
                 "from __future__ import annotations\nimport importlib\n"
                 "def f(x: importlib.import_module('sample_hub')):\n    pass\n", False),
    dynamic_case("③ 실제 모듈 인수의 정적 dict 조회와 상대 경로 덧셈",
                 dynamic_reader("'.' + ENGINES[mode]",
                                local="    if mode not in ENGINES:\n        raise ValueError(mode)\n"), True),
    dynamic_case("③ 정적 key는 선택한 값만 소비한다",
                 dynamic_reader("'.' + ENGINES['run']"), True),
    dynamic_case("① 선택하지 않은 dict 값은 소비처가 아니다",
                 dynamic_reader("'.' + ENGINES['other']"), False),
    dynamic_case("③ 모듈 인수의 단일 문자열 바인딩",
                 "MODULE = 'sample_hub'\n__import__(MODULE)\n", True),
    dynamic_case("③ 함수 지역의 정적 접두사와 dict 조회",
                 dynamic_reader("prefix + ENGINES[mode]", local="    prefix = '.'\n"), True),
    dynamic_case("③ importlib의 별명도 실제 import다",
                 dynamic_reader("'.' + ENGINES[mode]", importer="loader.import_module",
                                imports="import importlib as loader\n"), True),
    dynamic_case("③ 직접 가져온 import_module의 별명",
                 dynamic_reader("'.' + ENGINES[mode]", importer="load_module",
                                imports="from importlib import import_module as load_module\n"), True),
    dynamic_case("③ keyword name의 문자열 덧셈",
                 "import importlib\nPREFIX = 'sample_'\nimportlib.import_module(name=PREFIX + 'hub')\n", True),
    dynamic_case("① 미사용 dict는 소비처가 아니다",
                 dynamic_reader("'unrelated'"), False),
    dynamic_case("① 미정의 모듈 변수는 추측하지 않는다",
                 dynamic_reader("unknown_module"), False),
    dynamic_case("① dict의 여러 대입은 값이 불명확하다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="ENGINES = replacement\n"), False),
    dynamic_case("① dict 항목 쓰기는 기존 값을 무효화한다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="ENGINES['run'] = 'unrelated'\n"), False),
    dynamic_case("① dict 항목 삭제도 기존 값을 무효화한다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="del ENGINES['run']\n"), False),
    dynamic_case("① dict mutator 호출은 정적 값이 아니다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="ENGINES.clear()\n"), False),
    dynamic_case("① dict alias를 통한 변이도 보존값을 소비처로 만들지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="alias = ENGINES\nalias['run'] = 'unrelated'\n"), False),
    dynamic_case("① 다른 함수로 빠져나간 dict는 정적으로 보증하지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="mutate(ENGINES)\n"), False),
    dynamic_case("① 동명 함수 인수는 모듈 dict를 가린다",
                 dynamic_reader("'.' + ENGINES[mode]").replace("def load(mode):", "def load(mode, ENGINES):"), False),
    dynamic_case("① 동명 지역 변수는 모듈 dict를 가린다",
                 dynamic_reader("'.' + ENGINES[mode]", local="    ENGINES = unknown\n"), False),
    dynamic_case("① 미정의 selector의 후보 값을 만들지 않는다",
                 dynamic_reader("'.' + ENGINES[missing]"), False),
    dynamic_case("① 재대입된 selector 인수는 정적으로 추론하지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", local="    mode = unknown\n"), False),
    dynamic_case("① 문자열 외 dict 값은 불명확하다",
                 dynamic_reader("'.' + ENGINES[mode]", mapping="ENGINES = {'run': runtime_module}\n"), False),
    dynamic_case("① 분기 안에서만 정의된 dict는 확정하지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", mapping="if enabled:\n    ENGINES = {'run': 'sample_hub'}\n"), False),
    dynamic_case("① 아직 정의되지 않은 값의 alias는 소비처가 아니다",
                 "import importlib\nMODULE = LATER\nLATER = 'sample_hub'\nimportlib.import_module(MODULE)\n", False),
    dynamic_case("① package 인수는 모듈 이름의 소비가 아니다",
                 "import importlib\nimportlib.import_module('unrelated', 'sample_hub')\n", False),
    dynamic_case("① import_module이라는 사용자 함수는 import가 아니다",
                 dynamic_reader("'.' + ENGINES[mode]", importer="import_module",
                                imports="def import_module(name, package):\n    return name\n"), False),
    dynamic_case("① 상대 importlib의 동명 함수는 stdlib가 아니다",
                 dynamic_reader("'.' + ENGINES[mode]", importer="import_module",
                                imports="from .importlib import import_module\n"), False),
    dynamic_case("① importlib 함수 교체는 stdlib import의 증거가 아니다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="importlib.import_module = fake\n"), False),
    dynamic_case("① importer의 내부 dict 쓰기도 함수 신원을 무효화한다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="importlib.__dict__['import_module'] = fake\n"), False),
    dynamic_case("① importer 함수의 코드 쓰기도 원래 함수가 아니다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="importlib.import_module.__code__ = fake.__code__\n"), False),
    dynamic_case("① importer의 내부 dict를 전달해도 신원을 보증하지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="mutate(importlib.__dict__)\n"), False),
    dynamic_case("① importer 함수를 외부로 전달하면 변이를 배제하지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="mutate(importlib.import_module)\n"), False),
    dynamic_case("① importer 내부 dict의 mutator도 원래 함수를 보증하지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="importlib.__dict__.update({'import_module': fake})\n"), False),
    dynamic_case("① importlib alias escape도 보수적으로 포기한다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="alias = importlib\nalias.import_module = fake\n"), False),
    dynamic_case("① 외부 함수로 전달한 importer도 확정하지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="mutate(importlib)\n"), False),
    dynamic_case("① shadow된 builtin import는 소비처가 아니다",
                 "def load(__import__):\n    return __import__('sample_hub')\n", False),
    dynamic_case("① pattern capture는 모듈 dict를 가린다",
                 "import importlib\nENGINES={'run':'sample_hub'}\n"
                 "def load(mode, subject):\n    match subject:\n        case {'engines': ENGINES}:\n"
                 "            return importlib.import_module('.' + ENGINES[mode])\n", False),
    dynamic_case("① pattern capture는 importer도 가린다",
                 "import importlib\nENGINES={'run':'sample_hub'}\n"
                 "def load(mode, subject):\n    match subject:\n        case {'loader': importlib}:\n"
                 "            return importlib.import_module('.' + ENGINES[mode])\n", False),
    dynamic_case("① wildcard import 이후의 이름은 불명확하다",
                 dynamic_reader("'.' + ENGINES[mode]", setup="from outside import *\n"), False),
    dynamic_case("① 두 가변 조회의 상관없는 곱으로 모듈 이름을 만들지 않는다",
                 "import importlib\nPREFIX={'a':'sample_','b':'other_'}\n"
                 "SUFFIX={'a':'other','b':'hub'}\n"
                 "def load(mode):\n    return importlib.import_module(PREFIX[mode] + SUFFIX[mode])\n", False),
    dynamic_case("③ 소스의 유한 dict 후보를 임의 상한으로 자르지 않는다",
                 dynamic_reader("'.' + ENGINES[mode]", mapping="ENGINES = "
                                + repr({**{str(i): 'unrelated_' + str(i) for i in range(70)},
                                        'last': 'sample_hub'}) + "\n"), True),
]


def _check_hub_observation() -> int:
    failed = 0
    for title, variant in (
        ("빈 허브", "empty"),
        ("꾸러미 머리만 있는 허브", "init_only"),
        ("시험만 있는 허브", "test_only"),
        ("선언 전부 구문 오류", "syntax"),
        ("선언 전부 인코딩 오류", "unicode"),
        ("살아 있는 모듈과 구문 오류 선언", "live_syntax"),
        ("살아 있는 모듈과 인코딩 오류 선언", "live_unicode"),
    ):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            hub = root / "scripts" / "common" / "common"
            if variant.startswith("live_"):
                bed(root, HUB_TWO, "import sample_hub\nprint(sample_hub.helper())\n")
            else:
                hub.mkdir(parents=True)
            if variant == "init_only":
                (hub / "__init__.py").write_text("", encoding="utf-8")
            elif variant == "test_only":
                (hub / "test_sample_hub.py").write_text("assert True\n", encoding="utf-8")
            elif variant.endswith("syntax"):
                (hub / "bad_hub.py").write_text("def broken(\n", encoding="utf-8")
            elif variant.endswith("unicode"):
                (hub / "bad_hub.py").write_bytes(b"\xff")
            code, out = run_gate(root)
        ok = code == 1 and "부재" in out and "✅ 소비처 없는 허브 모듈 없음" not in out
        print(f"  {'✅' if ok else '🔴'} {title} — 허브 판정 거부  (exit={code}, 기대=1)")
        if not ok:
            failed += 1
            for line in out.splitlines():
                print(f"      {line}")
    return failed


def main() -> int:
    failed = 0
    for i, (name, hub_body, consumer, want_code, want_frag, forbid) in enumerate(CASES + DYNAMIC_CASES):
        with tempfile.TemporaryDirectory() as td:
            code, out = run_gate(bed(Path(td), hub_body, consumer, EXTRA.get(i)))
        ok = code == want_code and want_frag in out and (forbid is None or forbid not in out)
        print(f"  {'✅' if ok else '🔴'} {name}  (exit={code}, 기대={want_code})")
        if not ok:
            failed += 1
            print("      ---- 게이트 출력 ----")
            for line in out.splitlines():
                print(f"      {line}")

    # ④ 표면이 통째로 없으면 초록으로 끝나면 안 된다 — 공허 통과 차단.
    with tempfile.TemporaryDirectory() as td:
        code, out = run_gate(Path(td))
    ok = code == 1 and "부재" in out
    print(f"  {'✅' if ok else '🔴'} ④ 표면 부재는 공허 통과가 아니다  (exit={code}, 기대=1)")
    if not ok:
        failed += 1
        for line in out.splitlines():
            print(f"      {line}")

    failed += _check_hub_observation()

    print(f"\n{'✅ 전부 통과' if not failed else f'🔴 실패 {failed}'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
