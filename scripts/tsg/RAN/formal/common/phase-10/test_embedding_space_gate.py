#!/usr/bin/env python3
"""Phase-10 임베딩 공간 사전 검사(V-4)와 상태 읽기의 회귀 검사.

V-4는 `embedding_registry`에 선언된 TDoc 컬렉션의 인코더 차원을 Qdrant 응답의
`vectors.size`와 비교한다. 상태 파일의 과거 모델 기록만으로 현재 컬렉션을 판정하면
Task 4에서 모델 기록을 갱신하기 전에 사전 검사가 실행을 막을 수 있다.

Qdrant 응답을 합성 값으로 대체해 차원 일치·불일치, 선언·컬렉션 부재, 연결 실패,
다중 벡터, HTTP 오류를 확인한다. V-4가 Task 4를 포함한 실행에만 적용되는지,
StateManager가 상태를 읽을 때 폐기된 키를 제거하되 파일에는 쓰지 않는지도 검사한다.
기본 실행은 과거 모델 키와 비어 있지 않은 이력을 넣은 임시 합성 상태를 사용한다.
`--audit-local`은 기존 실제 상태가 있을 때 그 사본도 감사하며, 상태가 없으면 실패한다.
실제 상태 파일은 바이트 보존을 확인하고 읽기만 한다. 자격정보는 시험 안에서만 주입한다.

같은 합성 입력과 기대 판정을 다섯 WG의 진입점에 각각 적용한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py
    python3 scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py --audit-local
"""

import argparse
import contextlib
import dataclasses
import importlib
import io
import json
import logging
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_scope_fixture import full_update_scope

WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]
_PHASE10_PACKAGES = ("core", "validation", "pipelines")

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def phase10_dir(wg: str) -> Path:
    return PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-10"


def load(wg: str):
    """WG 사본을 읽어 들인다. 사본끼리 모듈명이 같아 매번 비워야 한다."""
    for key in [k for k in sys.modules
                if k.split(".")[0] in _PHASE10_PACKAGES]:
        del sys.modules[key]
    sys.path.insert(0, str(phase10_dir(wg)))
    try:
        return (importlib.import_module("core.config_loader"),
                importlib.import_module("validation.pre_check"),
                importlib.import_module("pipelines.meeting_pipeline"))
    finally:
        sys.path.pop(0)


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def _collection_body(vectors) -> bytes:
    return json.dumps({"result": {"config": {"params": {"vectors": vectors}}},
                       "status": "ok"}).encode()


class FakeQdrant:
    """urllib.request.urlopen 자리에 끼우는 가짜. 부른 URL 을 적어 둔다."""

    def __init__(self, mode: str, size: int = 0):
        self.mode = mode
        self.size = size
        self.urls: list[str] = []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        if self.mode == "size":
            return _FakeResponse(_collection_body({"size": self.size, "distance": "Cosine"}))
        if self.mode == "named":
            return _FakeResponse(_collection_body(
                {"dense": {"size": self.size, "distance": "Cosine"}}))
        if self.mode == "404":
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if self.mode == "500":
            raise urllib.error.HTTPError(url, 500, "Internal Server Error", {}, None)
        if self.mode == "unreachable":
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        raise AssertionError(self.mode)


def with_fake(fake: FakeQdrant, fn):
    real = urllib.request.urlopen
    urllib.request.urlopen = fake
    try:
        return fn()
    finally:
        urllib.request.urlopen = real


def run_wg(wg: str, audit_local: bool = False) -> None:
    config_loader, pre_check, meeting_pipeline = load(wg)
    origin = phase10_dir(wg)
    check(f"{wg} 사본을 읽었다",
          all(Path(m.__file__).resolve().is_relative_to(origin)
              for m in (config_loader, pre_check, meeting_pipeline)),
          f"{[m.__file__ for m in (config_loader, pre_check, meeting_pipeline)]}")

    config = config_loader.load_config()
    name = config.qdrant_tdoc_collection
    from common.embedding_registry import encoder_for
    dim = encoder_for(name).dim
    check(f"{wg} config 의 tdoc 컬렉션이 그 WG 이름을 진다",
          name == f"{wg.lower()}_tdoc_chunks", name)

    # ── V-4 판정 ───────────────────────────────────────────────
    fake = FakeQdrant("size", dim)
    ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(config))
    check(f"{wg} 일치 → 통과", ok and reason == "", reason)
    check(f"{wg} 일치 → config 의 host · port · 컬렉션을 묻는다",
          fake.urls == [f"http://{config.qdrant_host}:{config.qdrant_port}"
                        f"/collections/{name}"], f"{fake.urls}")

    fake = FakeQdrant("size", dim + 512)
    ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(config))
    check(f"{wg} 차원 불일치 → 실패",
          not ok and str(dim + 512) in reason and str(dim) in reason, reason)

    for invalid in (dim + 0.9, str(dim), True, 0, -1, None):
        fake = FakeQdrant("size", invalid)
        ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(config))
        check(f"{wg} 잘못된 차원 {invalid!r} → 실패", not ok, reason)

    undeclared = dataclasses.replace(config, qdrant_tdoc_collection=f"{wg.lower()}_undeclared_probe")
    fake = FakeQdrant("size", dim)
    ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(undeclared))
    check(f"{wg} 선언 없음 → 실패하고 Qdrant 에 묻지 않는다",
          not ok and "선언 없음" in reason and fake.urls == [], f"{reason} {fake.urls}")

    fake = FakeQdrant("404")
    ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(config))
    check(f"{wg} 컬렉션 없음 → 통과", ok and reason == "", reason)

    fake = FakeQdrant("unreachable")
    ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(config))
    check(f"{wg} Qdrant 닿지 못함 → 실패", not ok and "닿지 못함" in reason, reason)

    fake = FakeQdrant("named", dim)
    ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(config))
    check(f"{wg} 단일 벡터가 아님 → 실패", not ok and "단일 벡터" in reason, reason)

    fake = FakeQdrant("500")
    ok, reason = with_fake(fake, lambda: pre_check.check_embedding_space(config))
    check(f"{wg} HTTP 500 → 실패", not ok and "500" in reason, reason)

    # ── V-4 는 Task 4 가 든 실행에서만 ──────────────────────────
    with tempfile.TemporaryDirectory() as tmp:
        state = config_loader.StateManager(Path(tmp) / "state.json")
        meeting_id = f"{wg}#{config.meeting_end}"
        pipeline = meeting_pipeline.MeetingPipeline(
            config, state, meeting_id, dry_run=True, ftp_folder="probe")
        calls: list[str] = []
        real_gate = meeting_pipeline.check_embedding_space

        def counting_gate(cfg):
            calls.append(cfg.qdrant_tdoc_collection)
            return False, "V-4 실패: 시험용"

        meeting_pipeline.check_embedding_space = counting_gate
        try:
            for tasks, expect_called in (((1,), False), ((2,), False), ((3,), False),
                                         ((1, 2, 3), False), ((4,), True),
                                         ((1, 2, 3, 4), True)):
                calls.clear()
                ok, reason = pipeline.validate(skip_connections=True, tasks=tasks)
                if expect_called:
                    check(f"{wg} tasks={tasks} → V-4 를 재고 그 실패로 막힌다",
                          calls == [name] and not ok and reason == "V-4 실패: 시험용",
                          f"{calls} {ok} {reason}")
                else:
                    check(f"{wg} tasks={tasks} → V-4 를 재지 않는다",
                          calls == [] and ok, f"{calls} {ok} {reason}")
            calls.clear()
            ok, _ = pipeline.validate(skip_connections=True)
            check(f"{wg} tasks 생략(전체 실행) → V-4 를 잰다", calls == [name], f"{calls}")
        finally:
            meeting_pipeline.check_embedding_space = real_gate
        check(f"{wg} validate 는 상태 파일을 만들지 않는다",
              not (Path(tmp) / "state.json").exists())

    # 합성 상태로 항상 migration을 검증한다. 로컬 운영 이력의 유무와 독립적이다.
    real_state = config_loader.STATE_PATH
    before = real_state.read_bytes() if audit_local and real_state.exists() else None
    with tempfile.TemporaryDirectory() as tmp:
        fixture = Path(tmp) / "legacy-state.json"
        fixture.write_text(json.dumps({
            "embedding_model_version": "legacy-fixture",
            "processed_meetings": [f"{wg}#900"],
            "meeting_details": {f"{wg}#900": {"status": "completed", "tasks_completed": [1, 2, 3, 4]}},
            "last_updated": "fixture", "fixture_marker": {"preserve": True},
        }), encoding="utf-8")
        run_state(wg, config_loader, fixture, "합성")
    if audit_local:
        check(f"{wg} --audit-local 실제 상태가 있다", before is not None, str(real_state))
        if before is not None:
            run_state(wg, config_loader, real_state, "실제 사본")
        check(f"{wg} 실제 incremental_state.json 은 그대로다",
              (real_state.read_bytes() if real_state.exists() else None) == before)

    with tempfile.TemporaryDirectory() as tmp:
        fresh = config_loader.StateManager(Path(tmp) / "none.json")
        check(f"{wg} 새 상태 틀에 embedding_model_version 이 없다",
              "embedding_model_version" not in fresh._data)

    gone = [m for m in ("get_embedding_model_version", "check_embedding_version",
                        "update_embedding_version")
            if hasattr(config_loader.StateManager, m)]
    check(f"{wg} StateManager 의 임베딩 버전 메서드 셋이 없다", gone == [], f"{gone}")


def run_state(wg: str, config_loader, source_state: Path, label: str) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "incremental_state.json"
        shutil.copyfile(source_state, copy)
        copy_bytes = copy.read_bytes()
        had_key = "embedding_model_version" in json.loads(copy_bytes)
        state = config_loader.StateManager(copy)
        check(f"{wg} {label} 로드한 상태에 embedding_model_version 이 없다",
              "embedding_model_version" not in state._data,
              f"원본에 키 {'있음' if had_key else '없음'}")
        check(f"{wg} {label} 로드만으로는 파일을 쓰지 않는다", copy.read_bytes() == copy_bytes)
        state._save()
        saved = json.loads(copy.read_text(encoding="utf-8"))
        check(f"{wg} {label} 다음 저장에서 키가 빠지고 나머지는 남는다",
              "embedding_model_version" not in saved
              and all(saved.get(k) == v for k, v in json.loads(copy_bytes).items()
                      if k not in ("embedding_model_version", "last_updated")))


def precheck_lifecycle(wg: str = "RAN1") -> None:
    """실제 사전 검사 함수의 소유 자원 종료와 재시도를 작은 대역으로 확인한다."""
    config_loader, pre, _ = load(wg)
    config = config_loader.load_config()
    from common.embedding_registry import encoder_for
    dimension = encoder_for(config.qdrant_tdoc_collection).dim

    for code in (404, 500):
        body = io.BytesIO(b"synthetic HTTP error")
        error = urllib.error.HTTPError("http://fixture", code, "injected", {}, body)
        with patch.object(urllib.request, "urlopen", side_effect=error):
            ok, _ = pre.check_embedding_space(config)
        check(f"{wg} HTTP {code} 응답을 닫고 기존 판정을 유지", body.closed and ok == (code == 404))

    for payload in (_collection_body({"size": dimension}), b"not JSON", b"\xff", b"[]"):
        body = _FakeResponse(payload)
        with patch.object(urllib.request, "urlopen", return_value=body):
            ok, _ = pre.check_embedding_space(config)
        check(f"{wg} 응답 {payload[:16]!r} 닫기", body.closed and ok == payload.startswith(b'{"result"'))

    for fault in (None, OSError("query failed"), KeyboardInterrupt()):
        for retry in range(2):
            current = fault if retry == 0 else None
            calls = []
            def query(text):
                calls.append(("query", text))
                if current is not None:
                    raise current
                return SimpleNamespace(single=lambda: {"n": 1})
            @contextlib.contextmanager
            def session(**kwargs):
                calls.append(("session", kwargs))
                try:
                    yield SimpleNamespace(execute_read=lambda function: function(SimpleNamespace(run=query)))
                finally:
                    calls.append(("session_closed",))
            driver = SimpleNamespace(session=session, close=lambda: calls.append(("driver_closed",)))
            with patch.object(pre.GraphDatabase, "driver", return_value=driver):
                try:
                    ok, _ = pre.check_neo4j(config)
                    interrupted = False
                except KeyboardInterrupt:
                    ok, interrupted = False, True
            check(f"{wg} Neo4j {type(current).__name__} 재시도{retry} READ 질의·세션·드라이버 종료",
                  ok == (current is None) and interrupted == isinstance(current, KeyboardInterrupt)
                  and calls == [("session", {"database": config.neo4j_database, "default_access_mode": "READ"}),
                                ("query", "RETURN 1 AS n"), ("session_closed",), ("driver_closed",)])

            calls = []
            def get_collections():
                calls.append("get_collections")
                if current is not None:
                    raise current
            client = SimpleNamespace(get_collections=get_collections, close=lambda: calls.append("closed"))
            with patch.object(pre, "QdrantClient", return_value=client):
                try:
                    ok, _ = pre.check_qdrant(config)
                    interrupted = False
                except KeyboardInterrupt:
                    ok, interrupted = False, True
            check(f"{wg} Qdrant {type(current).__name__} 재시도{retry} 조회·종료",
                  ok == (current is None) and interrupted == isinstance(current, KeyboardInterrupt)
                  and calls == ["get_collections", "closed"])

    with patch.object(pre, "check_neo4j", side_effect=AssertionError("dry-run must skip connection")), \
            patch.object(pre, "check_qdrant", side_effect=AssertionError("dry-run must skip connection")):
        check(f"{wg} skip_connections는 두 transport를 부르지 않는다", pre.run_pre_check(config, skip_connections=True).all_ok)
    with patch.object(pre, "check_neo4j", return_value=(False, "neo4j fixture")), \
            patch.object(pre, "check_qdrant", return_value=(True, "")):
        result = pre.run_pre_check(config)
    check(f"{wg} 사전 검사 오류를 성공으로 접지 않는다",
          not result.all_ok and result.neo4j_error == "neo4j fixture" and result.qdrant_ok)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-local", action="store_true",
                        help="합성 회귀에 더해 기존 실제 상태 사본을 감사한다. 파일이 없으면 실패한다.")
    args = parser.parse_args()
    RESULTS.clear()
    logging.basicConfig(level=logging.WARNING)
    with full_update_scope(), \
            patch.dict(os.environ, {"NEO4J_PASSWORD": "synthetic-fixture", "NEO4J_USER": "neo4j"}):
        os.environ.pop("NEO4J_URI", None)
        for wg in WGS:
            run_wg(wg, args.audit_local)
        precheck_lifecycle()
        precheck_lifecycle("RAN2")

    print("검사 범위: 합성 회귀 + 기존 로컬 상태 감사" if args.audit_local
          else "검사 범위: 합성 회귀 (로컬 상태 감사는 --audit-local로 별도 실행)")
    print()
    for label, ok, detail in RESULTS:
        print(f"  {'✅' if ok else '❌'} {label}" + (f" — {detail}" if not ok else ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과")
    return 1 if failed or not RESULTS else 0


if __name__ == "__main__":
    sys.exit(main())
