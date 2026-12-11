#!/usr/bin/env python3
"""합성 compose로 bind 경로 판정과 무대상 표시를 확인한다.

임시 폴더의 YAML과 파일만 사용하며 Docker나 실제 저장소 서비스는 실행하지 않는다.
무대상은 SKIP·exit 0이고, 확인한 bind의 부재는 exit 1이어야 한다.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch


GATE = Path(__file__).with_name("check_compose_bind_paths.py")


def _load_gate():
    spec = importlib.util.spec_from_file_location("compose_bind_gate", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fixture(root: Path, variant: str) -> None:
    infra = root / "infra"
    infra.mkdir()
    (infra / "data").mkdir()
    (root / "data").mkdir()
    absolute = root / "actual-input.txt"
    absolute.write_text("fixture\n", encoding="utf-8")
    bodies = {
        "short_live": "services:\n  app:\n    volumes: ['./data:/input:ro']\n",
        "short_absent": "services:\n  app:\n    volumes: ['./missing:/input:ro']\n",
        "long_live": "services:\n  app:\n    volumes:\n      - {type: bind, source: ./data, target: /input}\n      - {type: volume, source: ./missing, target: /ignored}\n",
        "long_absent": "services:\n  app:\n    volumes:\n      - {type: bind, source: ./missing, target: /input}\n",
        "long_relative_absent": "services:\n  app:\n    volumes:\n      - {type: bind, source: missing, target: /input}\n",
        "long_relative_live": "services:\n  app:\n    volumes:\n      - {type: bind, source: data, target: /input}\n",
        "long_variable": "services:\n  app:\n    volumes:\n      - {type: bind, source: '${DATA_DIR}', target: /input}\n",
        "long_number_source": "services:\n  app:\n    volumes:\n      - {type: bind, source: 123, target: /input}\n",
        "long_empty_source": "services:\n  app:\n    volumes:\n      - {type: bind, target: /input}\n",
        "absolute_live": f"services:\n  app:\n    volumes: ['{absolute.as_posix()}:/input:ro']\n",
        "parent_live": "services:\n  app:\n    volumes: ['../data:/input:ro']\n",
        "named_only": "services:\n  app:\n    volumes: ['engine-data:/data']\n",
        "variable_only": "services:\n  app:\n    volumes: ['${DATA_DIR}:/input:ro']\n",
        "empty_yaml": "",
        "nonmapping_services": "services: []\n",
        "nonmapping_yaml": "[]\n",
        "nonmapping_service": "services: {app: []}\n",
        "nonlist_volumes": "services:\n  app:\n    volumes: './missing:/data'\n",
        "nonstring_volume": "services:\n  app:\n    volumes: [123]\n",
        "bad_yaml": "services: [\n",
    }
    if variant == "patterns":
        for name in ("docker-compose-app.yml", "docker-compose-app.yaml", "compose.yml", "compose.yaml"):
            (infra / name).write_text(bodies["short_live"], encoding="utf-8")
        (infra / "compose-extra.yml").write_text(bodies["bad_yaml"], encoding="utf-8")
        (root / "data" / "compose.yaml").write_text(bodies["bad_yaml"], encoding="utf-8")
    elif variant == "excluded_only":
        (root / "data" / "compose.yaml").write_text(bodies["bad_yaml"], encoding="utf-8")
    elif variant in {"nested_project", "nested_worktree", "ordinary_child_absent"}:
        child = root / "delivery"
        child.mkdir()
        (child / "compose.yaml").write_text(bodies["short_absent"], encoding="utf-8")
        if variant == "nested_project":
            (child / ".git").mkdir()
        elif variant == "nested_worktree":
            (child / ".git").write_text("gitdir: ../worktree-metadata\n", encoding="utf-8")
        (infra / "compose.yaml").write_text(bodies["short_live"], encoding="utf-8")
    elif variant == "own_project_absent":
        (root / ".git").mkdir()
        (infra / "compose.yaml").write_text(bodies["short_absent"], encoding="utf-8")
    elif variant == "bad_utf8":
        (infra / "compose.yaml").write_bytes(b"\xff")
    elif variant != "empty_root":
        (infra / "compose.yaml").write_text(bodies[variant], encoding="utf-8")


CASES = (
    ("short_live", 0, "bind 1건 검사", "✅ 모든 bind source 실재"),
    ("short_absent", 1, "bind 1건 검사", "bind source 부재"),
    ("long_live", 0, "bind 1건 검사", "✅ 모든 bind source 실재"),
    ("long_absent", 1, "bind 1건 검사", "bind source 부재"),
    ("long_relative_absent", 1, "bind 1건 검사", "bind source 부재"),
    ("long_relative_live", 0, "bind 1건 검사", "✅ 모든 bind source 실재"),
    ("long_variable", 0, "bind 0건 검사", "SKIP"),
    ("long_number_source", 1, "bind source", "입력 오류"),
    ("long_empty_source", 1, "bind source", "입력 오류"),
    ("absolute_live", 0, "bind 1건 검사", "✅ 모든 bind source 실재"),
    ("patterns", 0, "compose 파일 4개 / bind 4건 검사", "✅ 모든 bind source 실재"),
    ("parent_live", 0, "bind 1건 검사", "✅ 모든 bind source 실재"),
    ("empty_root", 0, "compose 파일 0개 / bind 0건 검사", "SKIP"),
    ("named_only", 0, "compose 파일 1개 / bind 0건 검사", "SKIP"),
    ("variable_only", 0, "compose 파일 1개 / bind 0건 검사", "SKIP"),
    ("empty_yaml", 0, "compose 파일 1개 / bind 0건 검사", "SKIP"),
    ("nonmapping_services", 1, "services는 mapping", "입력 오류"),
    ("nonmapping_yaml", 1, "최상위 선언은 mapping", "입력 오류"),
    ("nonmapping_service", 1, "service는 mapping", "입력 오류"),
    ("nonlist_volumes", 1, "volumes는 list", "입력 오류"),
    ("nonstring_volume", 1, "volume은 문자열", "입력 오류"),
    ("excluded_only", 0, "compose 파일 0개 / bind 0건 검사", "SKIP"),
    ("nested_project", 0, "compose 파일 1개 / bind 1건 검사", "✅ 모든 bind source 실재"),
    ("nested_worktree", 0, "compose 파일 1개 / bind 1건 검사", "✅ 모든 bind source 실재"),
    ("ordinary_child_absent", 1, "compose 파일 2개 / bind 2건 검사", "bind source 부재"),
    ("own_project_absent", 1, "compose 파일 1개 / bind 1건 검사", "bind source 부재"),
    ("bad_yaml", 1, "파싱 실패", "입력 오류"),
    ("bad_utf8", 1, "파싱 실패", "입력 오류"),
)


def _check_input_failures(gate) -> int:
    """Unread traversal cannot become a zero-bind SKIP; interruption stays retryable."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        _fixture(root, "short_live")
        with patch.object(gate, "PROJECT_ROOT", root), patch.object(sys, "argv", [str(GATE)]):
            def run():
                with contextlib.redirect_stdout(io.StringIO()):
                    return gate.main()

            assert run() == 0
            def walk_error(*args, **kwargs):
                kwargs["onerror"](PermissionError("synthetic walk denial"))
                return iter(())
            with patch.object(gate.os, "walk", side_effect=walk_error):
                assert run() == 1
            with patch.object(Path, "read_text", side_effect=OSError("synthetic read failure")):
                assert run() == 1
            with patch.object(Path, "read_text", side_effect=KeyboardInterrupt):
                try:
                    run()
                    raise AssertionError("interruption swallowed")
                except KeyboardInterrupt:
                    pass
            assert run() == 0
            with patch.object(gate, "PROJECT_ROOT", root / "missing"):
                assert run() == 1
    print("✅ 입력 순회·읽기 오류 거절 / 중단 전파 / 재실행 / 부재 root 거절")
    return 0


def main() -> int:
    gate = _load_gate()
    failed = 0
    for variant, want_code, fragment, status in CASES:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            _fixture(root, variant)
            old_root, old_argv = gate.PROJECT_ROOT, sys.argv
            stream = io.StringIO()
            try:
                gate.PROJECT_ROOT = root
                sys.argv = [str(GATE), "--verbose"]
                with contextlib.redirect_stdout(stream):
                    code = gate.main()
            finally:
                gate.PROJECT_ROOT, sys.argv = old_root, old_argv
            out = stream.getvalue()
        ok = code == want_code and fragment in out and status in out
        if status == "SKIP" or want_code == 1:
            ok = ok and "✅ 모든 bind source 실재" not in out
        print(f"{'✅' if ok else '🔴'} {variant} (exit={code}, 기대={want_code})")
        if not ok:
            failed += 1
            print(out)
    failed += _check_input_failures(gate)
    print(f"{'✅ 전부 통과' if not failed else f'🔴 실패 {failed}'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
