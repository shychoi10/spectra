#!/usr/bin/env python3
"""test_check_config_knob_liveness.py — 설정 필드 사용 여부 검사의 합성 시험.

일반 입력에서 검사가 통과하는 것만으로는 미사용 설정의 검출 능력을 확인할 수 없다.
미사용 설정을 포함한 입력은 실패하고, 실제 사용되는 설정을 포함한 입력은 통과하는지 확인한다.

세 번째 경우는 헬퍼를 통한 간접 참조다. 로더 외부에서 필드 이름만 검색하면,
헬퍼 내부에서만 참조하는 필드를 미사용으로 오인할 수 있다. 기록된 실측에서는
ts_docx_input_dir이 외부에서 0회 참조되고 get_ts_docx_dir() 내부에서만 읽혔으며,
이 헬퍼는 8번 호출되었다. 따라서 헬퍼를 통한 필드 참조도 사용으로 판정하는지 확인한다.

Usage:
    python3 scripts/common/data-integrity/test_check_config_knob_liveness.py

Exit: 0 = 전부 통과 / 1 = 하나라도 실패
LLM 호출: 없음
"""
from __future__ import annotations

import json
import contextlib
import importlib.util
import io
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_config_knob_liveness.py"

LOADER_HEAD = '''\
class PipelineConfig:
    @classmethod
    def load(cls, path):
        config = cls()
        data = json.loads(path.read_text())
        config.wg = data["scope"]["wg"]
        emb = data.get("embedding", {})
        config.embedding_model = emb.get("model", "")
'''


def build(tree: Path, *, loader_extra: str, config_extra: dict, consumer: str) -> None:
    wg = tree / "scripts" / "tsg" / "RAN" / "formal" / "RAN9"
    (wg / "phase-10" / "config").mkdir(parents=True)
    (wg / "phase-10" / "core").mkdir(parents=True)
    (wg / "phase-10" / "pipelines").mkdir(parents=True)
    (tree / ".git").mkdir()

    cfg = {"scope": {"wg": "RAN9"}, "embedding": {"model": "m"}}
    cfg.update(config_extra)
    (wg / "phase-10" / "config" / "pipeline_config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    (wg / "phase-10" / "core" / "config_loader.py").write_text(
        LOADER_HEAD + loader_extra, encoding="utf-8")
    # 모든 시나리오에서 공통 필드를 사용한다. 이 참조가 없으면 각 시험의
    # 대상 조건과 무관한 이유로 검사가 실패한다.
    base = "print(config.wg, config.embedding_model)\n"
    (wg / "phase-10" / "pipelines" / "run.py").write_text(base + consumer,
                                                         encoding="utf-8")


def run(tree: Path) -> int:
    r = subprocess.run([sys.executable, str(GATE), str(tree)],
                       capture_output=True, text=True)
    return r.returncode


CASES = [
    ("주석의 필드 이름은 소비가 아니다",
     '        config.dead = data["embedding"]["model"]\n', {}, '# config.dead\n', 1),
    ("문자열의 필드 이름은 소비가 아니다",
     '        config.dead = data["embedding"]["model"]\n', {}, 'label = "config.dead"\n', 1),
    ("필드 쓰기는 읽기 소비가 아니다",
     '        config.dead = data["embedding"]["model"]\n', {}, 'config.dead = 1\n', 1),
    ("주석의 설정 키는 lookup이 아니다", '        # "ghost"\n', {"ghost": 1}, '', 1),
    ("미사용 문자열의 설정 키는 lookup이 아니다", '        label = "ghost"\n', {"ghost": 1}, '', 1),
    ("깨진 로더 AST는 빈 그래프로 통과하지 않는다", '        broken(\n', {}, '', 1),
    ("깨진 소비자 AST는 참조 증거가 아니다", '', {}, 'broken(\n', 1),
    ("annotation 대입도 로더가 만드는 필드다",
     '        config.dead: str = data["embedding"]["model"]\n', {}, '', 1),
    ("nested 함수의 읽기는 바깥 헬퍼의 직접 읽기가 아니다",
     '        config.dead = data["embedding"]["model"]\n\n'
     '    def helper(self):\n        def unused():\n            return self.dead\n        return None\n',
     {}, 'config.helper()\n', 1),
    ("다른 receiver의 필드는 self 필드 간선이 아니다",
     '        config.dead = data["embedding"]["model"]\n\n'
     '    def helper(self):\n        return other.dead\n', {}, 'config.helper()\n', 1),
    (
        "직접 참조하는 설정 필드",
        "        config.wg_label = data['scope']['wg']\n",
        {},
        "print(config.wg_label)\n",
        0,
    ),
    (
        "참조하지 않는 설정 필드",
        "        config.llm_model = data['llm']['model']\n",
        {"llm": {"model": "google/gemini-2.5-flash"}},
        "",
        1,
    ),
    (
        "로더가 모르는 설정 키",
        "",
        {"mystery": {"knob": 1}},
        "",
        1,
    ),
    (
        "헬퍼를 통해 참조하는 설정 필드",
        "        config.docx_dir = data['ts']['docx_input_dir']\n"
        "\n"
        "    def get_docx_dir(self, spec):\n"
        "        return self.docx_dir / spec\n",
        {"ts": {"docx_input_dir": "x"}},
        "print(config.get_docx_dir('38.331'))\n",
        0,
    ),
    (
        "기본값 되쓰기는 소비가 아니다",
        "        config.batch = data.get('embedding', {}).get('batch_size', config.batch)\n",
        {},
        "",
        1,
    ),
]

NO_CONFIG_CASES = [
    ("빈 트리", []),
    ("판정 TSG의 빈 설정 폴더",
     ["scripts/tsg/RAN/formal/RAN9/phase-10/config/"]),
    ("판정 밖 TSG에만 있는 설정",
     ["scripts/tsg/CT/formal/CT9/phase-10/config/pipeline_config.json"]),
    ("Phase-11에만 있는 설정",
     ["scripts/tsg/RAN/formal/RAN9/phase-11/config/pipeline_config.json"]),
]


def _check_input_failures() -> None:
    spec = importlib.util.spec_from_file_location("knob_gate", GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        build(root, loader_extra="", config_extra={}, consumer="")
        cfg = root / "scripts/tsg/RAN/formal/RAN9/phase-10/config/pipeline_config.json"
        loader = cfg.parent.parent / "core/config_loader.py"
        consumer = cfg.parent.parent / "pipelines/run.py"
        originals = {p: p.read_bytes() for p in (cfg, loader, consumer)}
        with patch.object(sys, "argv", [str(GATE), str(root)]):
            def run_main():
                with contextlib.redirect_stdout(io.StringIO()):
                    return gate.main()
            assert run_main() == 0
            for path in (cfg, loader, consumer):
                path.write_bytes(b"\xff")
                assert run_main() == 1
                path.write_bytes(originals[path])
                assert run_main() == 0
            cfg.write_text("[]", encoding="utf-8")
            assert run_main() == 1
            cfg.write_text("{", encoding="utf-8")
            assert run_main() == 1
            cfg.write_bytes(originals[cfg])
            with patch.object(Path, "iterdir", side_effect=PermissionError("synthetic discovery denial")):
                assert run_main() == 1
            with patch.object(Path, "read_text", side_effect=OSError("synthetic read failure")):
                assert run_main() == 1
            def walk_error(*args, **kwargs):
                kwargs["onerror"](PermissionError("synthetic traversal denial"))
                return iter(())
            with patch.object(gate.os, "walk", side_effect=walk_error):
                assert run_main() == 1
            with patch.object(Path, "read_text", side_effect=KeyboardInterrupt):
                try:
                    run_main()
                    raise AssertionError("interruption swallowed")
                except KeyboardInterrupt:
                    pass
            assert run_main() == 0
        with patch.object(sys, "argv", [str(GATE), str(root / "missing")]):
            with contextlib.redirect_stdout(io.StringIO()):
                assert gate.main() == 1
    print("  ✅ UTF8/구조/읽기/순회 오류 거절·중단 전파·정상 재실행")


def _check_shared_consumers() -> None:
    """공유 엔진으로 이동한 소비자는 포함하고 연결되지 않은 참조는 제외한다."""
    spec = importlib.util.spec_from_file_location("knob_gate_shared", GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        build(root, loader_extra='        config.shared_value = data["embedding"]["model"]\n',
              config_extra={}, consumer="from shared_engine import run as execute\nexecute(config)\n")
        shared = root / "scripts/tsg/RAN/formal/common/phase-11"
        shared.mkdir(parents=True)
        engine = shared / "shared_engine.py"
        helper = shared / "shared_helper.py"
        engine.write_text("from shared_helper import consume\ndef run(config):\n    return consume(config)\n",
                          encoding="utf-8")
        helper.write_text("from shared_engine import run\ndef consume(config):\n    return config.shared_value\n",
                          encoding="utf-8")
        assert run(root) == 0  # 명시적 import 두 단계와 순환 참조를 처리한다.
        helper.write_text("def consume(config):\n    return None\n", encoding="utf-8")
        (shared / "unrelated.py").write_text("value = config.shared_value\n", encoding="utf-8")
        assert run(root) == 1  # 연결되지 않은 공유 모듈의 참조는 소비가 아니다.
        (shared / "test_shared_helper.py").write_text("value = config.shared_value\n", encoding="utf-8")
        engine.write_text("import test_shared_helper\ndef run(config):\n    return None\n",
                          encoding="utf-8")
        assert run(root) == 1  # 테스트의 참조는 운영 소비 근거가 아니다.
        engine.write_text("from shared_helper import consume\ndef run(config):\n    return consume(config)\n",
                          encoding="utf-8")
        helper.write_text("broken(\n", encoding="utf-8")
        assert run(root) == 1  # 연결된 공유 모듈의 파싱 오류를 숨기지 않는다.
        helper.write_text("def consume(config):\n    return config.shared_value\n", encoding="utf-8")
        (shared / "unrelated.py").write_text("broken(\n", encoding="utf-8")
        assert run(root) == 0  # 무관한 파일을 전체 검색해 판정을 바꾸지 않는다.

    for wg in ("RAN1", "RAN2", "RAN3", "RAN4", "RAN5"):
        wg_root = gate.ROOT / "scripts/tsg/RAN/formal" / wg
        names = gate._consumer_names(wg_root, gate.ROOT)
        assert {"cr_releases", "ts_pinned_archives"} <= names, wg
    print("  ✅ 명시적 공유 import·미사용·무관 파일·실제 5WG 수집기 참조")


def main() -> int:
    failed = 0
    with tempfile.TemporaryDirectory() as td:
        for i, (name, loader_extra, config_extra, consumer, expect) in enumerate(CASES):
            tree = Path(td) / f"case{i}"
            tree.mkdir()
            build(tree, loader_extra=loader_extra, config_extra=config_extra,
                  consumer=consumer)
            got = run(tree)
            ok = got == expect
            failed += not ok
            print(f"  {'✅' if ok else '❌'} {name}: 기대 {expect} / 실제 {got}")

        for i, (name, paths) in enumerate(NO_CONFIG_CASES):
            tree = Path(td) / f"empty{i}"
            tree.mkdir()
            for relative in paths:
                p = tree / relative
                if relative.endswith("/"):
                    p.mkdir(parents=True)
                else:
                    p.parent.mkdir(parents=True)
                    p.write_text("{}", encoding="utf-8")
            got = run(tree)
            ok = got == 1
            failed += not ok
            print(f"  {'✅' if ok else '❌'} {name}: 기대 1 / 실제 {got}")

    _check_input_failures()
    _check_shared_consumers()
    print("전부 통과" if not failed else f"실패 {failed}건")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
