#!/usr/bin/env python3
"""벡터 선언 검사를 모형 HTTP 응답과 모형 인코더 선언으로 확인한다.

실제 Qdrant·인코더·네트워크는 사용하지 않는다. --source로 이전 구현을 같은
시험에 대조한다. 전체 검사 모듈을 불러오고 main을 실행하되 외부 호출은 막는다.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import socket
import subprocess
import sys
import types
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.service_endpoints import QDRANT_URL

SOURCE = Path(__file__).with_name("check_embedding_space_declaration.py")
RESULTS = []
BLOCKED = []


def listing(*names):
    return {"result": {"collections": [{"name": name} for name in names]}}


def configuration(vectors):
    return {"result": {"config": {"params": {"vectors": vectors}}}}


def denied(*args, **kwargs):
    BLOCKED.append("external_call")
    raise AssertionError("합성 시험이 외부 호출을 시도했다")


def load(source):
    package = types.ModuleType("common")
    package.__path__ = []
    registry = types.ModuleType("common.embedding_registry")
    registry.COLLECTION_ENCODER = {"single": "fixture", "named": "fixture"}
    registry.encoder_for = lambda name: types.SimpleNamespace(dim=3, key="fixture")
    endpoints = types.ModuleType("common.service_endpoints")
    endpoints.QDRANT_URL = QDRANT_URL
    with mock.patch.dict(sys.modules, {"common": package,
                                       "common.embedding_registry": registry,
                                       "common.service_endpoints": endpoints}):
        spec = importlib.util.spec_from_file_location("_embedding_fixture_gate", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def exercise(module, label, responses, expected_return, expected_paths,
             required=(), forbidden=()):
    paths = []
    output = io.StringIO()

    def get(base, path, timeout=15.0):
        paths.append(path)
        response = responses[path]
        if isinstance(response, BaseException):
            raise response
        return response

    error = None
    with (mock.patch.object(module, "_get", get),
          mock.patch.object(sys, "argv", ["embedding_fixture"]),
          contextlib.redirect_stdout(output)):
        try:
            rc = module.main()
        except Exception as exc:
            rc, error = None, f"{type(exc).__name__}: {exc}"
    text = output.getvalue()
    ok = (error is None and rc == expected_return and paths == expected_paths
          and all(fragment in text for fragment in required)
          and all(fragment not in text for fragment in forbidden))
    RESULTS.append({"label": label, "pass": ok, "main_return": rc,
                    "expected_return": expected_return, "paths": paths,
                    "expected_paths": expected_paths, "error": error, "output": text})
    print(f"  {'✅' if ok else '🔴'} {label}")
    return ok


def run(module):
    single = configuration({"size": 3})
    named = configuration({"text": {"size": 3}})
    start = ["/collections"]
    checks = []
    checks.append(exercise(module, "목록에 닿지 못하면 미측정 SKIP",
                           {"/collections": OSError("synthetic unreachable")},
                           0, start, required=("[SKIP]",), forbidden=("✅",)))
    checks.append(exercise(module, "빈 컬렉션 목록은 미측정 SKIP",
                           {"/collections": listing()},
                           0, start, required=("[SKIP]",), forbidden=("✅",)))
    checks.append(exercise(module, "선언된 단일 벡터의 일치 차원",
                           {"/collections": listing("single"), "/collections/single": single},
                           0, start + ["/collections/single"],
                           required=("✅", "대조한 컬렉션: 1개"), forbidden=("[SKIP]",)))
    checks.append(exercise(module, "선언된 단일 벡터의 다른 차원은 실패",
                           {"/collections": listing("single"),
                            "/collections/single": configuration({"size": 4})},
                           1, start + ["/collections/single"],
                           required=("실제 4 차원 vs 선언 3 차원",)))
    checks.append(exercise(module, "미선언 단일 벡터는 설정 요청 전에 실패",
                           {"/collections": listing("unknown"), "/collections/unknown": single},
                           1, start, required=("선언 없음",)))
    checks.append(exercise(module, "미선언 다중 벡터도 설정 요청 전에 실패",
                           {"/collections": listing("unknown"), "/collections/unknown": named},
                           1, start, required=("선언 없음",)))
    checks.append(exercise(module, "선언된 다중 벡터만 있으면 차원 미측정 SKIP",
                           {"/collections": listing("named"), "/collections/named": named},
                           0, start + ["/collections/named"],
                           required=("[SKIP]",), forbidden=("✅",)))
    checks.append(exercise(module, "혼합 목록은 대조한 단일 벡터만 일치로 표시",
                           {"/collections": listing("named", "single"),
                            "/collections/named": named, "/collections/single": single},
                           0, start + ["/collections/named", "/collections/single"],
                           required=("대조한 단일 벡터", "대조한 컬렉션: 1개", "대상 밖: named")))
    checks.append(exercise(module, "선언된 컬렉션 설정을 읽지 못하면 실패",
                           {"/collections": listing("single"),
                            "/collections/single": OSError("synthetic unavailable")},
                           1, start + ["/collections/single"], required=("설정을 읽지 못했다",)))
    checks.append(exercise(module, "미선언 컬렉션의 설정 가용성에 의존하지 않는다",
                           {"/collections": listing("unknown"),
                            "/collections/unknown": OSError("synthetic unavailable")},
                           1, start, required=("선언 없음",)))
    checks.append(width_contract(module))
    checks.append(response_contract(module))
    return all(checks)


def response_contract(module):
    """형식 오류를 미측정과 구분하고 같은 main이 복구 뒤 정상 판정하는지 본다."""
    checks = []
    healthy = {"/collections": listing("single"), "/collections/single": configuration({"size": 3})}
    malformed_listings = (
        [], {}, {"result": []}, {"result": {}}, {"result": {"collections": {}}},
        {"result": {"collections": [None]}}, listing(""), listing(" "),
        listing(True), listing("single", "single"),
        json.JSONDecodeError("synthetic invalid JSON", "{", 1),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "synthetic invalid UTF8"),
    )
    for index, value in enumerate(malformed_listings):
        checks.append(exercise(module, f"잘못된 목록 {index}",
            {"/collections": value}, 1, ["/collections"],
            required=("[FAIL]",), forbidden=("[SKIP]", "✅")))
        checks.append(exercise(module, f"목록 복구 {index}", healthy, 0,
            ["/collections", "/collections/single"], required=("✅",)))
    malformed_configs = (
        [], {}, {"result": []}, {"result": {}}, {"result": {"config": None}},
        {"result": {"config": {"params": None}}}, configuration([]),
        configuration(False), configuration("dense"),
        json.JSONDecodeError("synthetic invalid JSON", "{", 1),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "synthetic invalid UTF8"),
    )
    paths = ["/collections", "/collections/single"]
    for index, value in enumerate(malformed_configs):
        checks.append(exercise(module, f"잘못된 설정 {index}",
            {**healthy, "/collections/single": value}, 1, paths,
            forbidden=("[SKIP]", "✅")))
        checks.append(exercise(module, f"설정 복구 {index}", healthy, 0,
            paths, required=("✅",)))
    for vectors in ({}, None):
        checks.append(exercise(module, f"단일 dense 설정 없음 {vectors!r}",
            {**healthy, "/collections/single": configuration(vectors)},
            0, paths, required=("[SKIP]",), forbidden=("✅",)))
    for path in paths:
        responses = dict(healthy)
        responses[path] = KeyboardInterrupt("synthetic response interruption")
        interrupted = False
        try:
            exercise(module, "중단은 전파한다", responses, None, [])
        except KeyboardInterrupt:
            interrupted = True
        checks.append(interrupted)
        RESULTS.append({"label": f"{path} 중단 전파", "pass": interrupted})
        checks.append(exercise(module, f"{path} 중단 뒤 재실행", healthy, 0,
            paths, required=("✅",)))
    for body, exception in ((b'{}', None), (b'{', json.JSONDecodeError),
                            (b'\xff', UnicodeDecodeError)):
        response = io.BytesIO(body)
        with mock.patch.object(urllib.request, "urlopen", return_value=response):
            try:
                value = module._get("fixture", "/collections")
                ok = exception is None and value == {}
            except (ValueError, UnicodeError) as exc:
                ok = exception is not None and isinstance(exc, exception)
        ok = ok and response.closed
        RESULTS.append({"label": f"실제 응답 파싱·handle 회수 {body!r}", "pass": ok})
        checks.append(ok)
    return all(checks)


def width_contract(module):
    """Use matching declarations so coercion cannot hide behind a dimension mismatch."""
    checks = []
    paths = ["/collections", "/collections/single"]
    for size in (1, 3, 1024, 2**64 - 1):
        with mock.patch.object(module, "encoder_for",
                               return_value=types.SimpleNamespace(dim=size, key="fixture")):
            checks.append(exercise(
                module, f"양의 uint64 정수 차원을 보존한다 ({size})",
                {"/collections": listing("single"),
                 "/collections/single": configuration({"size": size})},
                0, paths, required=("✅", "대조한 컬렉션: 1개"),
                forbidden=("[SKIP]", "형식 오류")))
    invalid = (
        ("negative", -1), ("zero", 0), ("true", True), ("false", False),
        ("integral float", 3.0), ("fractional float", 3.75),
        ("numeric string", "3"), ("padded numeric string", " 3 "),
        ("float string", "3.0"), ("null", None), ("array", [3]),
        ("object", {"size": 3}), ("uint64 overflow", 2**64),
        ("nonfinite NaN", float("nan")), ("nonfinite infinity", float("inf")),
    )
    for label, size in invalid:
        # bool/int equality must not make a malformed width appear valid.
        dim = 1 if type(size) is bool else 3
        with mock.patch.object(module, "encoder_for",
                               return_value=types.SimpleNamespace(dim=dim, key="fixture")):
            checks.append(exercise(
                module, "잘못된 차원을 변환하거나 SKIP하지 않는다: " + label,
                {"/collections": listing("single"),
                 "/collections/single": configuration({"size": size})},
                1, paths, required=("단일 벡터 차원 형식 오류", "대조한 컬렉션: 0개"),
                forbidden=("[SKIP]", "✅")))
    checks.append(exercise(
        module, "유효한 형제 컬렉션은 잘못된 차원을 가리지 않는다",
        {"/collections": listing("named", "single"),
         "/collections/named": configuration({"size": "3"}),
         "/collections/single": configuration({"size": 3})},
        1, ["/collections", "/collections/named", "/collections/single"],
        required=("named: 단일 벡터 차원 형식 오류", "대조한 컬렉션: 1개"),
        forbidden=("[SKIP]", "✅")))
    return all(checks)


def coercion_mutant_is_rejected(module):
    """The original int(size) parser must fail the same width-contract assertions."""
    def old_declared_dim(cfg):
        vectors = cfg.get("config", {}).get("params", {}).get("vectors")
        if isinstance(vectors, dict) and "size" in vectors:
            return int(vectors["size"])
        return None

    start = len(RESULTS)
    with (mock.patch.object(module, "_declared_dim", old_declared_dim),
          contextlib.redirect_stdout(io.StringIO())):
        accepted = width_contract(module)
    mutant_results = RESULTS[start:]
    del RESULTS[start:]
    false_green_labels = {
        "잘못된 차원을 변환하거나 SKIP하지 않는다: " + label
        for label in ("true", "integral float", "fractional float", "numeric string")
    }
    false_greens = {row["label"] for row in mutant_results
                    if not row["pass"] and row["main_return"] == 0 and "✅" in row["output"]}
    ok = not accepted and false_green_labels <= false_greens
    RESULTS.append({"label": "int(size) 원래 오류 변이를 같은 시험이 검출한다", "pass": ok})
    print(f"  {'✅' if ok else '🔴'} {RESULTS[-1]['label']}")
    return ok


def main():
    RESULTS.clear()
    BLOCKED.clear()
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    args = parser.parse_args()
    with (mock.patch.object(urllib.request, "urlopen", side_effect=denied),
          mock.patch.object(socket, "socket", side_effect=denied),
          mock.patch.object(socket, "create_connection", side_effect=denied),
          mock.patch.object(subprocess, "Popen", side_effect=denied)):
        module = load(args.source)
        ok = run(module)
        ok = coercion_mutant_is_rejected(module) and ok
    passed = sum(item["pass"] for item in RESULTS)
    print(f"[요약] 검사 {len(RESULTS)}건 — 통과 {passed}, 실패 {len(RESULTS) - passed}")
    return 0 if ok and not BLOCKED else 1


if __name__ == "__main__":
    sys.exit(main())
