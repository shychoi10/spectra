#!/usr/bin/env python3
"""Phase-11 V-5의 컬렉션 차원 검사와 상태 읽기의 회귀 검사.

V-5는 TS·CR·TR 컬렉션에 등록된 인코더 차원과 Qdrant 응답의 `vectors.size`를
비교한다. 과거 모델 상태 값만으로 실행을 거절하던 동작과, `--auto`의 실행 대상이
사전 검사에 전달되지 않아 VDB 검사를 건너뛰던 동작이 재발하는지 확인한다.

Qdrant 응답을 대체해 차원 일치·불일치, 선언·컬렉션 부재, 연결 실패, 다중 벡터,
HTTP 오류를 확인한다. VDB Task를 포함한 실행에서만 차원을 검사하고,
세 파이프라인의 `--auto`가 전체 실행 대상으로 처리되는지도 확인한다.

합성 상태로는 폐기된 키를 제거하되 상태를 읽기만 할 때 파일에 쓰지 않는지 검사한다.
`--audit-local`은 기존 실제 상태의 사본도 감사하며 상태가 없으면 실패한다.
원래 상태 파일의 바이트 보존을 확인하고, 자격정보와 main의 상태 경로는 시험 안에서 격리한다.
같은 입력과 기대 판정을 RAN1~RAN5의 진입점에 각각 적용한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-11/test_embedding_space_gate.py
    python3 scripts/tsg/RAN/formal/common/phase-11/test_embedding_space_gate.py --audit-local
"""

import argparse
import copy
from contextlib import redirect_stderr
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from update_scope_fixture import full_update_scope

WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]
PIPELINES = ("ts", "cr", "tr")
_PHASE11_PACKAGES = ("core", "validation", "pipelines", "tasks")

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(ok), detail))


def phase11_dir(wg: str) -> Path:
    return PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-11"


def load(wg: str, *names: str):
    """WG 사본을 읽어 들인다. 사본끼리 모듈명이 같아 매번 비워야 한다."""
    for key in [k for k in sys.modules
                if k.split(".")[0] in _PHASE11_PACKAGES]:
        del sys.modules[key]
    sys.path.insert(0, str(phase11_dir(wg)))
    try:
        return tuple(importlib.import_module(n) for n in names)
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


def run_gate(wg: str, pre_check, config, source_state: Path) -> None:
    from common.embedding_registry import encoder_for
    from common.operation_targets import child_environment, phase11_target_errors

    for pipeline in PIPELINES:
        name = getattr(config, f"{pipeline}_collection")
        expected = {"ts": f"{wg.lower()}_ts_sections",
                    "cr": f"{wg.lower()}_cr_chunks",
                    "tr": f"{wg.lower()}_tr_sections"}[pipeline]
        check(f"{wg} {pipeline} 컬렉션이 그 WG 이름을 진다", name == expected, name)
        dim = encoder_for(name).dim
        url = f"http://{config.qdrant_host}:{config.qdrant_port}/collections/{name}"

        def gate(cfg=config, task_num=2):
            return pre_check.check_v5_embedding_space(cfg, pipeline, task_num)

        fake = FakeQdrant("size", dim)
        r = with_fake(fake, gate)
        check(f"{wg} {pipeline} 일치 → 통과", r.passed and str(dim) in r.message, r.message)
        check(f"{wg} {pipeline} 일치 → config 의 host · port · 컬렉션을 묻는다",
              fake.urls == [url], f"{fake.urls}")

        for host, expected_base in (
                ("::1", "http://[::1]:16333"),
                ("[::1]", "http://[::1]:16333"),
                ("2001:db8::1", "http://[2001:db8::1]:16333"),
                ("127.0.0.1", "http://127.0.0.1:16333"),
                ("synthetic.invalid", "http://synthetic.invalid:16333")):
            host_config = copy.deepcopy(config)
            host_config.base.qdrant_host = host
            host_config.base.qdrant_port = 16333
            fake = FakeQdrant("size", dim)
            r = with_fake(fake, lambda: gate(host_config))
            check(f"{wg} {pipeline} {host} 호스트 설정이 사전 검사를 통과한다",
                  not phase11_target_errors(host_config, pipeline, 2) and r.passed,
                  r.message)
            check(f"{wg} {pipeline} {host} V-5 HTTP 주소에 포트·컬렉션이 보존된다",
                  fake.urls == [f"{expected_base}/collections/{name}"], f"{fake.urls}")
            check(f"{wg} {pipeline} {host} 하위 적재기와 V-5가 같은 주소를 사용한다",
                  child_environment(host_config)["QDRANT_URL"] == expected_base)

        for invalid_size in (str(dim), dim + 0.9, True, 0, -1, None):
            fake = FakeQdrant("size", invalid_size)
            r = with_fake(fake, gate)
            check(f"{wg} {pipeline} 잘못된 차원 {invalid_size!r} → 실패",
                  not r.passed, r.message)

        fake = FakeQdrant("size", dim + 512)
        r = with_fake(fake, gate)
        check(f"{wg} {pipeline} 차원 불일치 → 실패",
              not r.passed and str(dim + 512) in r.message and str(dim) in r.message,
              r.message)

        undeclared = copy.copy(config)
        setattr(undeclared, f"{pipeline}_collection", f"{wg.lower()}_undeclared_probe")
        fake = FakeQdrant("size", dim)
        r = with_fake(fake, lambda: gate(undeclared))
        check(f"{wg} {pipeline} 선언 없음 → 실패하고 Qdrant 에 묻지 않는다",
              not r.passed and "선언 없음" in r.message and fake.urls == [],
              f"{r.message} {fake.urls}")

        fake = FakeQdrant("404")
        r = with_fake(fake, gate)
        check(f"{wg} {pipeline} 컬렉션 없음 → 통과하고 그 사실을 남긴다",
              r.passed and "없음" in r.message, r.message)

        fake = FakeQdrant("unreachable")
        r = with_fake(fake, gate)
        check(f"{wg} {pipeline} Qdrant 닿지 못함 → 실패",
              not r.passed and "닿지 못함" in r.message, r.message)

        fake = FakeQdrant("named", dim)
        r = with_fake(fake, gate)
        check(f"{wg} {pipeline} 단일 벡터가 아님 → 실패",
              not r.passed and "단일 벡터" in r.message, r.message)

        fake = FakeQdrant("500")
        r = with_fake(fake, gate)
        check(f"{wg} {pipeline} HTTP 500 → 실패", not r.passed and "500" in r.message, r.message)

        # ── VDB Task 가 든 실행에서만 잰다 ───────────────────────
        for task_num, expect_measure in ((0, False), (1, False), (2, True), (None, True)):
            fake = FakeQdrant("size", dim + 512)
            r = with_fake(fake, lambda: gate(task_num=task_num))
            if expect_measure:
                check(f"{wg} {pipeline} task={task_num} → 재고 불일치로 막힌다",
                      fake.urls == [url] and not r.passed, f"{fake.urls} {r.message}")
            else:
                check(f"{wg} {pipeline} task={task_num} → 재지 않는다",
                      fake.urls == [] and r.passed, f"{fake.urls} {r.message}")

    fake = FakeQdrant("size", 1024)
    r = with_fake(fake, lambda: pre_check.check_v5_embedding_space(config, "xx", None))
    check(f"{wg} 모르는 파이프라인 → 실패하고 Qdrant 에 묻지 않는다",
          not r.passed and fake.urls == [], r.message)

    # ── run_pre_checks 가 새 V-5 를 그 파이프라인과 task 로 부른다 ──
    with tempfile.TemporaryDirectory() as tmp:
        state_copy = Path(tmp) / "phase11_state.json"
        shutil.copyfile(source_state, state_copy)
        from core.state_ext import Phase11StateManager
        state = Phase11StateManager(state_copy)
        stubs = {}
        for fn in ("check_v1_connectivity", "check_v2_params", "check_v3_prerequisite_task",
                   "check_v4_pipeline_dependency", "check_v6_tr_impact_csv",
                   "check_v7_ftp_portal"):
            stubs[fn] = getattr(pre_check, fn)
            setattr(pre_check, fn, lambda *a, _id=fn, **k: pre_check.CheckResult(
                check_id=_id, passed=True, description="stub"))
        calls: list[tuple] = []
        real_v5 = pre_check.check_v5_embedding_space

        def capture(cfg, pipeline, task_num=None):
            calls.append((pipeline, task_num))
            return pre_check.CheckResult(check_id="V-5", passed=False, description="probe")

        pre_check.check_v5_embedding_space = capture
        try:
            for pipeline in PIPELINES:
                for task_num in (None, 0, 2):
                    calls.clear()
                    report = pre_check.run_pre_checks(config, state, pipeline,
                                                      targets=None, task_num=task_num)
                    check(f"{wg} run_pre_checks({pipeline}, task={task_num}) → V-5 를 부르고 그 실패로 막힌다",
                          calls == [(pipeline, task_num)] and not report.all_passed,
                          f"{calls}")
        finally:
            pre_check.check_v5_embedding_space = real_v5
            for fn, real in stubs.items():
                setattr(pre_check, fn, real)
        check(f"{wg} run_pre_checks 는 상태 사본을 쓰지 않는다",
              state_copy.read_bytes() == source_state.read_bytes())


def run_pipelines(wg: str, source_state: Path) -> None:
    """실제 main의 상태 경로를 fixture로 격리하고 --validate-only 전달값을 잰다."""
    before = source_state.read_bytes()
    phase10_state = source_state.parent / "phase10-fixture.json"
    phase10_state.write_text(json.dumps({"processed_meetings": [f"{wg}#900"],
                                       "meeting_details": {}, "last_updated": "fixture"}),
                             encoding="utf-8")
    phase10_before = phase10_state.read_bytes()
    for pipeline in PIPELINES:
        (mod,) = load(wg, f"pipelines.{pipeline}_pipeline")
        check(f"{wg} {pipeline}_pipeline 사본을 읽었다",
              Path(mod.__file__).resolve().is_relative_to(phase11_dir(wg)), mod.__file__)
        real_run = mod.run_pre_checks
        real_config_loader = mod.load_phase11_config
        seen: list = []

        def isolated_config(path=None):
            config = real_config_loader(path)
            config.state_file = source_state
            config._phase10_state_file = phase10_state
            check(f"{wg} {pipeline} main은 임시 Phase10/11 상태 경로를 받는다",
                  config.state_file == source_state and config.phase10_state_path == phase10_state)
            return config

        stop_after_precheck = False

        def fake_run(**kwargs):
            seen.append((kwargs["pipeline"], kwargs["task_num"]))
            if stop_after_precheck:
                raise SystemExit(0)
            report = real_run.__globals__["PreCheckReport"]()
            report.checks.append(real_run.__globals__["CheckResult"](
                "synthetic-route", True, "합성 사전 검증 경로"))
            return report

        mod.run_pre_checks = fake_run
        mod.load_phase11_config = isolated_config
        real_argv = sys.argv
        try:
            for argv, expect, expected_code in ((["--auto", "--validate-only"], None, 2),
                                                (["--auto"], None, 0),
                                                (["--validate-only"], None, 0),
                                                (["--task", "0", "--validate-only"], 0, 0),
                                                (["--task", "2", "--validate-only"], 2, 0)):
                seen.clear()
                stop_after_precheck = argv == ["--auto"]
                sys.argv = [f"{pipeline}_pipeline", *argv]
                code = None
                try:
                    with redirect_stderr(io.StringIO()):
                        mod.main()
                except SystemExit as e:
                    code = e.code
                expected_seen = [] if expected_code == 2 else [(pipeline, expect)]
                check(f"{wg} {pipeline} {' '.join(argv)} → 사전 검증 {expected_seen}, 종료 {expected_code}",
                      seen == expected_seen and code == expected_code, f"{seen} exit={code}")
        finally:
            sys.argv = real_argv
            mod.run_pre_checks = real_run
            mod.load_phase11_config = real_config_loader
    check(f"{wg} 파이프라인 사전 검증 경로는 합성 상태 파일을 쓰지 않는다",
          source_state.read_bytes() == before and phase10_state.read_bytes() == phase10_before)


def run_state(wg: str, state_ext, source_state: Path, label: str = "합성") -> None:
    with tempfile.TemporaryDirectory() as tmp:
        copy_path = Path(tmp) / "phase11_state.json"
        shutil.copyfile(source_state, copy_path)
        copy_bytes = copy_path.read_bytes()
        original = json.loads(copy_bytes)
        had_key = "embedding_model_version" in original
        state = state_ext.Phase11StateManager(copy_path)
        check(f"{wg} {label} 로드한 상태에 embedding_model_version 이 없다",
              "embedding_model_version" not in state._data,
              f"원본에 키 {'있음' if had_key else '없음'}")
        check(f"{wg} {label} 로드만으로는 파일을 쓰지 않는다", copy_path.read_bytes() == copy_bytes)
        state._save()
        saved = json.loads(copy_path.read_text(encoding="utf-8"))
        kept = all(saved.get(k) == value for k, value in original.items()
                   if k not in ("embedding_model_version", "last_updated"))
        check(f"{wg} {label} 다음 저장에서 키가 빠지고 세 파이프라인 기록은 남는다",
              "embedding_model_version" not in saved and kept)

    with tempfile.TemporaryDirectory() as tmp:
        fresh = state_ext.Phase11StateManager(Path(tmp) / "none.json")
        check(f"{wg} {label} 새 상태 틀에 embedding_model_version 이 없다",
              "embedding_model_version" not in fresh._data)
        check(f"{wg} {label} 새 상태 틀은 파일을 만들지 않는다", not (Path(tmp) / "none.json").exists())

    gone = [m for m in ("get_embedding_model_version", "check_embedding_version",
                        "update_embedding_version")
            if hasattr(state_ext.Phase11StateManager, m)]
    check(f"{wg} {label} 상태 관리자의 임베딩 버전 메서드 셋이 없다", gone == [], f"{gone}")


def run_wg(wg: str, audit_local: bool = False) -> None:
    config_ext, state_ext, pre_check = load(
        wg, "core.config_ext", "core.state_ext", "validation.pre_check")
    real_state = state_ext.DEFAULT_STATE_PATH
    before = real_state.read_bytes() if audit_local and real_state.exists() else None
    origin = phase11_dir(wg)
    check(f"{wg} 사본을 읽었다",
          all(Path(m.__file__).resolve().is_relative_to(origin)
              for m in (config_ext, state_ext, pre_check)),
          f"{[m.__file__ for m in (config_ext, state_ext, pre_check)]}")
    check(f"{wg} 옛 V-5 함수가 없다", not hasattr(pre_check, "check_v5_embedding_version"))

    config = config_ext.load_phase11_config()
    with tempfile.TemporaryDirectory() as tmp:
        fixture = Path(tmp) / "phase11-fixture.json"
        fixture.write_text(json.dumps({
            "embedding_model_version": "legacy-fixture",
            "ts_pipeline": {"38.999": {"status": "completed", "tasks_completed": [0, 1, 2]}},
            "cr_pipeline": {f"{wg}#900": {"status": "completed", "tasks_completed": [0, 1, 2]}},
            "tr_pipeline": {"38.998": {"status": "in_progress", "tasks_completed": [0]}},
            "last_updated": "fixture", "fixture_marker": {"preserve": True},
        }), encoding="utf-8")
        config.state_file = fixture
        config._phase10_state_file = Path(tmp) / "phase10-fixture.json"
        run_gate(wg, pre_check, config, fixture)
        run_state(wg, state_ext, fixture)
        run_pipelines(wg, fixture)
    if audit_local:
        check(f"{wg} --audit-local 실제 상태가 있다", before is not None, str(real_state))
        if before is not None:
            run_state(wg, state_ext, real_state, "실제 사본")
        check(f"{wg} 실제 phase11_state.json 은 그대로다",
              (real_state.read_bytes() if real_state.exists() else None) == before)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-local", action="store_true",
                        help="합성 회귀에 더해 기존 실제 상태 사본을 감사한다. 파일이 없으면 실패한다.")
    args = parser.parse_args()
    RESULTS.clear()
    with full_update_scope(), \
            patch.dict(os.environ, {"NEO4J_PASSWORD": "synthetic-fixture", "NEO4J_USER": "neo4j"}):
        os.environ.pop("NEO4J_URI", None)
        for wg in WGS:
            run_wg(wg, args.audit_local)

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
