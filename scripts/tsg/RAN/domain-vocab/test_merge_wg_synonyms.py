#!/usr/bin/env python3
"""합성 디렉토리·파일로 입력 부재와 WG 통합 결과를 확인한다."""

import contextlib
from datetime import datetime
import io
import json
import os
from pathlib import Path
import sys
import types
from unittest.mock import patch


class _Node:
    def __init__(self, path, files, children=None, directory=False):
        self.path, self.files, self.children, self.directory = path, files, children or [], directory
        self.name = path.rsplit("/", 1)[-1]

    def is_dir(self):
        return self.directory

    def iterdir(self):
        return iter(self.children)

    def exists(self):
        return self.path in self.files

    def __truediv__(self, name):
        return _Node(self.path + "/" + name, self.files)

    def __lt__(self, other):
        return self.path < other.path

    def __str__(self):
        return self.path


def _load_module():
    source = Path(os.environ.get("SPECTRA_WG_VOCAB_MERGE", Path(__file__).with_name("08_merge_wg_synonyms.py")))
    code = compile(source.read_text(encoding="utf-8"), str(source), "exec")
    module = types.ModuleType("_wg_vocab_merge_fixture")
    module.__file__ = str(source.resolve())
    fake_axis = types.ModuleType("axis")
    fake_axis.tree_path = lambda *a, **k: _Node("fixture", {}, directory=True)
    saved_path = sys.path[:]
    try:
        with patch.dict(sys.modules, {"axis": fake_axis}):
            exec(code, module.__dict__)
    finally:
        sys.path[:] = saved_path
    return module


def _invoke(module, case):
    output = "fixture/merged.json"
    files = {output: "existing merged dictionary bytes\n"}
    original = {"description": "short", "ts_terms": ["A", "B"], "korean": ["가"], "related_sections": ["s1"]}
    other = {"description": "longer description", "ts_terms": ["B", "C"], "korean": ["가", "나"], "related_sections": ["s1", "s2"]}
    directories = []
    if case in ("single", "merge", "malformed", "empty-dictionary", "missing-root"):
        files["fixture/RAN1/domain_synonyms.json"] = "{broken" if case == "malformed" else json.dumps({"synonyms": {} if case == "empty-dictionary" else {"beam": original}}, ensure_ascii=False)
        directories.append("RAN1")
    if case == "merge":
        files["fixture/RAN2/domain_synonyms.json"] = json.dumps({"synonyms": {"beam": other}}, ensure_ascii=False)
        directories.insert(0, "RAN2")
    if case == "no-eligible":
        directories = ["misc", "RAN2"]
        files["fixture/misc/domain_synonyms.json"] = "{}"
    inputs = dict(files)
    children = [_Node("fixture/" + name, files, directory=True) for name in directories]
    children.append(_Node("fixture/README.md", files))
    module.WG_CONFIG_ROOT = _Node("fixture", files, children=children, directory=case != "missing-root")
    module.OUTPUT_FILE = _Node(output, files)
    module.datetime = types.SimpleNamespace(now=lambda: datetime(2000, 1, 2))
    operations = []

    class _Writer(io.StringIO):
        def close(self):
            if not self.closed:
                files[output] = self.getvalue()
                operations.append({"operation": "write", "path": output, "text": self.getvalue()})
            super().close()

    def fake_open(path, mode="r", encoding=None):
        name = str(path)
        assert encoding == "utf-8" and mode in ("r", "w"), (name, mode, encoding)
        operations.append({"operation": "open", "path": name, "mode": mode})
        if mode == "w":
            assert name == output
            return _Writer()
        return io.StringIO(files[name])

    stdout = io.StringIO()
    exit_code, error = 0, None
    def write_json(path, value):
        with fake_open(path, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    with patch("builtins.open", fake_open), patch.object(module, "write_json", write_json), \
         contextlib.redirect_stdout(stdout):
        try:
            module.main()
        except SystemExit as exc:
            exit_code = exc.code
        except json.JSONDecodeError as exc:
            error = {"type": type(exc).__name__, "message": str(exc)}
    return {"case": case, "exit": exit_code, "error": error, "inputs": inputs, "files": files,
            "operations": operations, "stdout": stdout.getvalue()}


def _assert_case(row):
    case, output = row["case"], "fixture/merged.json"
    if case in ("missing-root", "empty-root", "no-eligible"):
        assert row["exit"] == 1 and row["error"] is None, row
        assert row["files"] == row["inputs"] and row["operations"] == [], row
        assert "완료!" not in row["stdout"], row
        return
    if case == "malformed":
        assert row["error"]["type"] == "JSONDecodeError", row
        assert row["files"] == row["inputs"] and len(row["operations"]) == 1, row
        return
    assert row["exit"] == 0 and row["error"] is None, row
    assert all(row["files"][name] == text for name, text in row["inputs"].items() if name != output)
    assert sum(op["operation"] == "write" for op in row["operations"]) == 1
    merged = json.loads(row["files"][output])
    sources = ["RAN1", "RAN2"] if case == "merge" else ["RAN1"]
    expected = {} if case == "empty-dictionary" else {"beam": {
        "description": "longer description" if case == "merge" else "short",
        "ts_terms": ["A", "B", "C"] if case == "merge" else ["A", "B"],
        "korean": ["가", "나"] if case == "merge" else ["가"],
        "related_sections": ["s1", "s2"] if case == "merge" else ["s1"], "wg_sources": sources}}
    assert merged == {"metadata": {"version": "1.0.0", "created": "2000-01-02", "description": "전 WG 통합 도메인 사전",
                                   "source_wgs": sources, "conflicts_resolved": int(case == "merge")},
                      "synonyms": expected, "statistics": {"wg_count": len(sources), "conflicts": int(case == "merge"), "total_domains": len(expected)}}


def main():
    module, failures = _load_module(), 0
    cases = ("missing-root", "empty-root", "no-eligible", "empty-dictionary", "single", "merge", "malformed")
    for case in cases:
        try:
            _assert_case(_invoke(module, case))
        except AssertionError as error:
            failures += 1
            print(f"FAIL {case}: {error}")
    print(f"{len(cases) - failures}/{len(cases)} PASS")
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
