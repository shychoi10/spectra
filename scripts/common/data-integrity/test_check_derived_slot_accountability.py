#!/usr/bin/env python3
"""test_check_derived_slot_accountability.py — 산출물 출처 게이트의 판정 조건 검증.

게이트의 유효성을 확인하려면 위반 입력에서 실패하고 정상 입력에서 통과하는지
모두 검증해야 한다.

이 게이트에서는 정상 산출물의 오탐도 확인한다. email 계열의 `threads/`·`sig_hashes.json` 은
복사본이 아닌 산출물이므로 `source` 에 같은 이름의 항목이 없다. 이름 대응만 검사하면
정상 코퍼스도 실패한다. 따라서 선언 표에 근거한 정상 산출물의 통과 여부를 시험한다.

Usage:
    python3 scripts/common/data-integrity/test_check_derived_slot_accountability.py

Exit: 0 = 전부 통과 / 1 = 하나라도 실패
LLM 호출: 없음
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE / "check_derived_slot_accountability.py"


def run_json_gate(corpus: Path, floor: int = 1) -> tuple[int, dict]:
    env = dict(os.environ,
               SPECTRA_CORPUS_ROOT=str(corpus),
               SPECTRA_DERIVED_MIN_SLOTS=str(floor),
               PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, "-B", str(GATE), "--json"],
                            capture_output=True, text=True, encoding="utf-8",
                            cwd=corpus.parent, env=env)
    assert result.stderr == "", result.stderr
    report = json.loads(result.stdout)
    assert isinstance(report, dict), report
    assert set(report) == {"슬롯", "최소슬롯", "대상부족", "훑은_최상위_이름", "위반", "목록"}, report
    for key in ("슬롯", "최소슬롯", "훑은_최상위_이름", "위반"):
        assert type(report[key]) is int, (key, report)
    assert all(report[key] >= 0 for key in ("슬롯", "훑은_최상위_이름", "위반")), report
    assert report["최소슬롯"] == floor, report
    assert type(report["대상부족"]) is bool, report
    assert isinstance(report["목록"], list) and len(report["목록"]) == report["위반"], report
    for row in report["목록"]:
        assert isinstance(row, dict) and set(row) == {"경로", "사유"}, row
        assert all(isinstance(value, str) and value for value in row.values()), row
        assert Path(row["경로"]).is_relative_to(corpus), row
    assert result.returncode == int(bool(report["위반"] or report["대상부족"])), report
    return result.returncode, report


def run_gate(corpus: Path, floor: int = 1) -> int:
    env = dict(os.environ,
               SPECTRA_CORPUS_ROOT=str(corpus),
               SPECTRA_DERIVED_MIN_SLOTS=str(floor),
               PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run([sys.executable, "-B", str(GATE)],
                            capture_output=True, text=True, encoding="utf-8",
                            cwd=corpus.parent, env=env)
    assert result.stderr == "", result.stderr
    json_rc, _ = run_json_gate(corpus, floor)
    assert result.returncode == json_rc, (result.stdout, json_rc)
    return result.returncode


def bed(tmp: Path) -> Path:
    """정상 시험 코퍼스: formal 은 이름 대응, email 은 출처 선언으로 설명된다."""
    c = tmp / "corpus"
    ts = c / "RAN" / "formal" / "TS" / "RAN1"
    (ts / "source" / "38.331").mkdir(parents=True)
    (ts / "derived" / "38.331").mkdir(parents=True)
    em = c / "RAN" / "email" / "RAN1"
    (em / "source" / "messages").mkdir(parents=True)
    (em / "source" / "attachments").mkdir(parents=True)
    (em / "source" / "archives.jsonl").write_text("{}\n")
    (em / "derived" / "threads").mkdir(parents=True)
    (em / "derived" / "sig_hashes.json").write_text("[]")
    return c


CASES: list[tuple[str, object]] = []


def case(name):
    def deco(fn):
        CASES.append((name, fn))
        return fn
    return deco


@case("이름 짝과 선언으로 전부 설명되는 트리는 통과한다")
def p_clean(tmp: Path) -> bool:
    return run_gate(bed(tmp)) == 0


@case("이름 대응이 없는 산출물도 선언되어 있으면 통과한다")
def p_declared_output_passes(tmp: Path) -> bool:
    c = bed(tmp)
    # threads/ 는 source 에 같은 이름이 없다. 이름 대응만 검사하면 이 정상 입력도 실패한다.
    assert not (c / "RAN" / "email" / "RAN1" / "source" / "threads").exists()
    return run_gate(c) == 0


@case("선언과 이름 대응이 모두 없는 항목은 실패한다")
def p_undeclared_fails(tmp: Path) -> bool:
    c = bed(tmp)
    (c / "RAN" / "formal" / "TS" / "RAN1" / "derived" / "mystery.json").write_text("{}")
    return run_gate(c) == 1


@case("선언된 입력이 source 에서 사라지면 떨어진다")
def p_declared_input_missing_fails(tmp: Path) -> bool:
    c = bed(tmp)
    (c / "RAN" / "email" / "RAN1" / "source" / "messages").rmdir()
    return run_gate(c) == 1


@case("source 슬롯이 없으면 실패한다")
def p_no_source_slot_fails(tmp: Path) -> bool:
    c = bed(tmp)
    import shutil
    shutil.rmtree(c / "RAN" / "formal" / "TS" / "RAN1" / "source")
    return run_gate(c) == 1


@case("슬롯 수가 최소값에 미달하면 위반이 없어도 실패한다")
def p_vacuous_scan_fails(tmp: Path) -> bool:
    return run_gate(bed(tmp), floor=30) == 1


@case("대상 트리가 없으면 실패한다")
def p_missing_tree_fails(tmp: Path) -> bool:
    return run_gate(tmp / "없는자리") == 1


@case("최소값 0이어도 대상 트리가 없으면 실패한다")
def p_missing_floor_zero_fails(tmp: Path) -> bool:
    return run_gate(tmp / "없는자리", floor=0) == 1


@case("최소값이 음수여도 대상 트리가 없으면 실패한다")
def p_missing_floor_negative_fails(tmp: Path) -> bool:
    return run_gate(tmp / "없는자리", floor=-1) == 1


@case("최소값 0이어도 빈 트리는 실패한다")
def p_empty_floor_zero_fails(tmp: Path) -> bool:
    c = tmp / "corpus"
    c.mkdir()
    return run_gate(c, floor=0) == 1


@case("최소 슬롯 수를 충족해도 최상위 항목이 없으면 실패한다")
def p_empty_slots_fail(tmp: Path) -> bool:
    c = tmp / "corpus"
    for path in (c / "RAN" / "formal" / "TS" / "RAN1",
                 c / "RAN" / "email" / "RAN1"):
        (path / "source").mkdir(parents=True)
        (path / "derived").mkdir()
    return run_gate(c, floor=2) == 1


@case("최소값 0에서 이름이 있는 정상 트리는 통과한다")
def p_clean_floor_zero_passes(tmp: Path) -> bool:
    return run_gate(bed(tmp), floor=0) == 0


@case("음수 최소값에서 이름이 있는 정상 트리는 통과한다")
def p_clean_floor_negative_passes(tmp: Path) -> bool:
    return run_gate(bed(tmp), floor=-1) == 0


@case("JSON 정상 보고서는 실제 슬롯·이름 수와 낮은 최소값을 보존한다")
def p_json_clean_report(tmp: Path) -> bool:
    corpus = bed(tmp)
    for floor in (1, 0, -1):
        rc, report = run_json_gate(corpus, floor)
        assert rc == 0 and report == {
            "슬롯": 2, "최소슬롯": floor, "대상부족": False,
            "훑은_최상위_이름": 3, "위반": 0, "목록": []}, report
    return True


@case("JSON 무관측 보고서는 위반 0과 대상 부족을 구분한다")
def p_json_empty_reports(tmp: Path) -> bool:
    for floor in (1, 0, -1):
        rc, report = run_json_gate(tmp / "missing", floor)
        assert rc == 1 and report == {
            "슬롯": 0, "최소슬롯": floor, "대상부족": True,
            "훑은_최상위_이름": 0, "위반": 0, "목록": []}, report
    corpus = tmp / "corpus"
    corpus.mkdir()
    for count, floor in ((0, 0), (2, 2)):
        if count:
            for branch in ("RAN/formal/TS/RAN1", "RAN/email/RAN1"):
                (corpus / branch / "source").mkdir(parents=True)
                (corpus / branch / "derived").mkdir()
        rc, report = run_json_gate(corpus, floor)
        assert rc == 1 and report == {
            "슬롯": count, "최소슬롯": floor, "대상부족": True,
            "훑은_최상위_이름": 0, "위반": 0, "목록": []}, report
    return True


@case("JSON 최소값 미달 보고서도 실제 관측 수를 보존한다")
def p_json_thin_report(tmp: Path) -> bool:
    rc, report = run_json_gate(bed(tmp), floor=30)
    return rc == 1 and report == {
        "슬롯": 2, "최소슬롯": 30, "대상부족": True,
        "훑은_최상위_이름": 3, "위반": 0, "목록": []}


@case("JSON 미선언 항목 보고서는 정확한 경로·사유를 담는다")
def p_json_undeclared_report(tmp: Path) -> bool:
    corpus = bed(tmp)
    item = corpus / "RAN/formal/TS/RAN1/derived/mystery.json"
    item.write_text("{}")
    rc, report = run_json_gate(corpus)
    return rc == 1 and report == {
        "슬롯": 2, "최소슬롯": 1, "대상부족": False,
        "훑은_최상위_이름": 4, "위반": 1,
        "목록": [{"경로": str(item), "사유": "이름 짝도 없고 선언도 없다"}]}


@case("JSON 입력 누락 보고서는 선언된 입력 이름을 담는다")
def p_json_missing_input_report(tmp: Path) -> bool:
    corpus = bed(tmp)
    (corpus / "RAN/email/RAN1/source/messages").rmdir()
    rc, report = run_json_gate(corpus)
    return rc == 1 and report == {
        "슬롯": 2, "최소슬롯": 1, "대상부족": False,
        "훑은_최상위_이름": 3, "위반": 1,
        "목록": [{"경로": str(corpus / "RAN/email/RAN1/derived/threads"),
                "사유": "선언된 입력이 source 에 없다: messages"}]}


@case("끊어진 source 이름 짝은 출처 존재로 통과하지 않는다")
def p_broken_source_pair(tmp: Path) -> bool:
    corpus = bed(tmp)
    source = corpus / 'RAN/formal/TS/RAN1/source/38.331'
    source.rmdir()
    source.symlink_to('missing')
    return run_gate(corpus) == 1


@case("깊은 순회 오류와 중단을 드러내고 정상 재시도한다")
def p_discovery_failure_retry(tmp: Path) -> bool:
    import contextlib
    import importlib.util
    import io
    from unittest.mock import patch
    spec = importlib.util.spec_from_file_location('derived_gate_fixture', GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    corpus = bed(tmp)
    hidden = corpus / 'RAN/other/blocked'
    extra = hidden / 'next/derived'
    extra.mkdir(parents=True)
    (extra / 'unbound').touch()
    original = gate.os.scandir
    with patch.multiple(gate, CORPUS=corpus, MIN_SLOTS=1):
        for error in (PermissionError, KeyboardInterrupt):
            attempts = []
            def fail(path):
                if Path(path) == hidden:
                    attempts.append(path)
                    raise error('synthetic hidden slot')
                return original(path)
            with patch.object(gate.os, 'scandir', side_effect=fail), \
                    patch.object(sys, 'argv', ['gate', '--json']), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                if error is KeyboardInterrupt:
                    try:
                        gate.main()
                    except KeyboardInterrupt:
                        pass
                    else:
                        raise AssertionError('interruption swallowed')
                else:
                    assert gate.main() == 1
                    report = json.loads(output.getvalue())
                    assert report['위반'] == 1 and report['대상부족'] is True, report
                    assert 'synthetic hidden slot' in report['목록'][0]['사유']
            assert attempts
        assert gate.audit(corpus)[2]
        (extra / 'unbound').unlink()
        extra.rmdir()
        with patch.object(sys, 'argv', ['gate', '--json']), contextlib.redirect_stdout(io.StringIO()) as output:
            assert gate.main() == 0
        assert json.loads(output.getvalue())['슬롯'] == 2
    return True


@case("생산자 선언은 파일을 요구하고 파일 복구 후 통과한다")
def p_producer_file_contract(tmp: Path) -> bool:
    import importlib.util
    from unittest.mock import patch
    spec = importlib.util.spec_from_file_location('derived_producer_fixture', GATE)
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    corpus = tmp / 'corpus'
    base = corpus / 'RAN/email/RAN1'
    (base / 'source').mkdir(parents=True)
    (base / 'source/input').touch()
    (base / 'derived').mkdir()
    (base / 'derived/out').touch()
    producer = tmp / 'producer.py'
    producer.mkdir()
    with patch.multiple(gate, PROJECT_ROOT=tmp, DECLARED={
            'out': {'from': ['input'], 'producer': 'producer.py'}}):
        assert len(gate.audit(corpus)[2]) == 1
        producer.rmdir()
        producer.touch()
        assert gate.audit(corpus) == (1, 1, [])
    return True


def main() -> int:
    bad = 0
    for name, fn in CASES:
        with tempfile.TemporaryDirectory() as td:
            try:
                ok = fn(Path(td))
            except Exception as exc:          # noqa: BLE001 — 시험 실패로 본다
                ok, name = False, f"{name} (예외: {exc})"
        print(f"  {'✅' if ok else '🔴'} {name}")
        bad += not ok
    print(f"[요약] 검사 {len(CASES)}건 — 통과 {len(CASES) - bad}, 실패 {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
