#!/usr/bin/env python3
"""`check_archive_format_mismatch.py`의 경로 집합 비교를 확인하는 합성 시험.

게이트는 복구할 수 없는 손실의 기준선을 경로 집합으로 저장한다. 건수만 같아도
경로가 바뀐 경우를 검출하는지 확인한다. 기존 손실 한 건이 복구되고 새 손실 한 건이
발생하면 총건수는 같으므로 건수 비교만으로는 이 변화를 검출할 수 없다.
합성 입력과 임시 baseline은 main() 실행 시에만 생성하며 import 시에는 시험하지 않는다.

Usage:
    python3 scripts/common/data-integrity/test_archive_format_mismatch_gate.py
"""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
GATE = (PROJECT_ROOT / "scripts" / "common" / "data-integrity"
        / "check_archive_format_mismatch.py")

gate = None


def _load_gate():
    spec = importlib.util.spec_from_file_location("_arch_gate", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stub(scanned, dead, undec, rec=(), missing=(), drop=()):
    """survey()/unrecovered()를 지정한 고정 응답을 반환하는 함수로 대체한다.

    응답 필드는 `recover_mislabeled_archives.SURVEY_BUCKETS`에서 참조한다.
    필드 목록을 중복 정의하면 생성 코드가 필드를 추가할 때 시험용 응답이 이를 반영하지 못한다.
    실제로 `빈목록` 필드 추가 시 이 불일치로 `KeyError`가 발생했다.
    값을 지정하지 않은 필드는 빈 목록으로 채운다. `drop`은 선언된 필드 누락을
    게이트가 검출하는지 확인하기 위한 인자다.
    """
    named = {"dead": dead, "undecodable": undec, "recoverable": rec}
    assert set(named) <= set(gate.SURVEY_BUCKETS), "시험용 응답에 선언되지 않은 필드가 포함되어 있다"
    gate.survey = lambda: {
        "scanned": scanned,
        **{k: [{"path": p} for p in named.get(k, ())]
           for k in gate.SURVEY_BUCKETS if k not in drop},
    }
    gate.unrecovered = lambda r: [{"path": p} for p in missing]


def run(argv=()):
    buf = io.StringIO()
    with patch.object(sys, "argv", ["check_archive_format_mismatch", *argv]), \
            contextlib.redirect_stdout(buf):
        rc = gate.main()
    return rc, buf.getvalue()


def case(label, setup, want_rc, needle, freeze_first=None):
    with tempfile.TemporaryDirectory() as tmp:
        gate.BASELINE = Path(tmp) / "base.json"
        gate.PROJECT_ROOT = Path(tmp)
        if freeze_first is not None:
            stub(*freeze_first)
            run(["--freeze"])
        stub(*setup)
        rc, out = run()
    ok = rc == want_rc and needle in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, want_rc, needle in out


def old_format_case(label):
    with tempfile.TemporaryDirectory() as tmp:
        gate.BASELINE = Path(tmp) / "base.json"
        gate.PROJECT_ROOT = Path(tmp)
        gate.BASELINE.write_text(json.dumps(
            {"dead": 2, "undecodable": 1, "recoverable": 0, "scanned": 9}),
            encoding="utf-8")
        stub(9, ["a.zip", "b.zip"], ["c.zip"])
        rc, out = run()
    needle = "경로 목록이 아니다"
    ok = rc == 1 and needle in out
    if not ok:
        print(f"--- {label} 실제 출력 ---\n{out}")
    return ok, label, rc, 1, needle in out


BASE = (9, ["a.zip", "b.zip"], ["c.zip"])


def atomic_freeze_cases():
    """실제 main과 공통 writer의 게시 전 실패·중단 후 이전 기준선과 재시도를 확인한다."""
    atomic = sys.modules[gate.write_json_atomic.__module__]
    results = []
    for stage in ("write", "fsync", "replace"):
        for error in (OSError, KeyboardInterrupt):
            with tempfile.TemporaryDirectory() as tmp:
                gate.PROJECT_ROOT = Path(tmp)
                gate.BASELINE = Path(tmp) / "base.json"
                previous = b'{"dead": ["previous.zip"], "undecodable": []}\n'
                gate.BASELINE.write_bytes(previous)
                stub(*BASE)
                streams = []
                factory = atomic.tempfile.NamedTemporaryFile

                class PartialWrite:
                    def __init__(self, stream):
                        self.stream = stream

                    def __enter__(self):
                        self.stream.__enter__()
                        return self

                    def __exit__(self, *args):
                        return self.stream.__exit__(*args)

                    def __getattr__(self, name):
                        return getattr(self.stream, name)

                    def write(self, text):
                        self.stream.write(text[:3])
                        self.stream.flush()
                        raise error("synthetic partial freeze")

                def temporary(*args, **kwargs):
                    stream = factory(*args, **kwargs)
                    streams.append(stream)
                    return PartialWrite(stream)

                target = (patch.object(atomic.tempfile, "NamedTemporaryFile", side_effect=temporary)
                          if stage == "write" else
                          patch.object(atomic.os, stage, side_effect=error("synthetic freeze")))
                interrupted = False
                with target:
                    try:
                        run(["--freeze"])
                    except error:
                        interrupted = True
                preserved = gate.BASELINE.read_bytes() == previous
                clean = list(Path(tmp).iterdir()) == [gate.BASELINE]
                closed = all(stream.closed for stream in streams)
                retry, _ = run(["--freeze"])
                valid = json.loads(gate.BASELINE.read_text(encoding="utf-8"))["dead"] == list(BASE[1])
                check, _ = run()
                ok = interrupted and preserved and clean and closed and retry == check == 0 and valid
                label = f"freeze {stage}/{error.__name__}: 원본·handle·tmp 보존 후 재실행"
                results.append((ok, label, retry, 0, ok))
    return results


def malformed_baseline_cases():
    results = []
    for raw in (b'{', b'\xff', b'[]', b'{"dead": [{}], "undecodable": []}'):
        with tempfile.TemporaryDirectory() as tmp:
            gate.PROJECT_ROOT = Path(tmp)
            gate.BASELINE = Path(tmp) / "base.json"
            gate.BASELINE.write_bytes(raw)
            stub(*BASE)
            rc, output = run()
            preserved = gate.BASELINE.read_bytes() == raw
            retry, _ = run(["--freeze"])
            check, _ = run()
            ok = rc == 1 and "[FAIL]" in output and preserved and retry == check == 0
            results.append((ok, f"손상·형식 오류 baseline {raw!r}: 거절 후 명시 재동결", rc, 1, ok))
    return results


def run_cases():
    return [
        case("같은 경로 집합이면 통과한다", BASE, 0, "[PASS]", freeze_first=BASE),
        case("수가 같아도 치환은 걸린다",
             (9, ["a.zip", "z.zip"], ["c.zip"]), 1, "들어옴 1 · 빠짐 1", freeze_first=BASE),
        case("새 손실은 걸린다",
             (9, ["a.zip", "b.zip", "z.zip"], ["c.zip"]), 1, "+ 새 손실: z.zip",
             freeze_first=BASE),
        case("손실이 줄어도 걸린다",
             (9, ["a.zip"], ["c.zip"]), 1, "- 더는 손실 아님: b.zip", freeze_first=BASE),
        case("코덱 미지원도 같은 방식으로 본다",
             (9, ["a.zip", "b.zip"], ["z.zip"]), 1, "코덱 미지원 집합", freeze_first=BASE),
        case("검사 대상이 없으면 실패한다", (0, [], []), 1, "검사한 .zip이 0개"),
        case("회수 가능한데 안 가져온 게 있으면 실패한다",
             (9, ["a.zip", "b.zip"], ["c.zip"], ["r.zip"], ["r.zip"]),
             1, "가져오지 않은 아카이브 1건", freeze_first=BASE),
        old_format_case("건수만 저장한 기준선은 통과하지 않는다"),
        case("필수 응답 필드가 빠지면 실패한다",
             (9, ["a.zip", "b.zip"], ["c.zip"], (), (), ("empty",)),
             1, "survey() 응답에 필수 필드", freeze_first=BASE),
    ] + atomic_freeze_cases() + malformed_baseline_cases()


def main() -> int:
    global gate
    gate = _load_gate()
    results = run_cases()
    for ok, label, rc, want, hit in results:
        print(f"  {'✅' if ok else '❌'} {label}  (exit={rc} 기대={want} 문구={hit})")
    passed = sum(1 for r in results if r[0])
    print(f"\n{passed}/{len(results)} 통과")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
