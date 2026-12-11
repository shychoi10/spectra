#!/usr/bin/env python3
"""합성 단계 목록과 실제 stages.yaml 의 차례를 뒤집은 사본으로 순서 판정을 확인한다.

DB · Qdrant · 스크립트를 실행하지 않는다. 실제 stages.yaml 은 메모리에서만 차례를
바꾸고 파일은 건드리지 않는다. 현재 차례는 위반 0, 뒤집은 차례는 위반이어야 한다.
"""
from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

GATE = Path(__file__).with_name("check_stage_dataflow_order.py")


def _load_gate():
    spec = importlib.util.spec_from_file_location("stage_dataflow_order_gate", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _stage(sid, wgs="RAN", produces=None, consumes=None):
    st = {"id": sid, "kind": "gate", "wgs": wgs, "at": {"phase": 6}, "run": "x.py"}
    if produces is not None:
        st["produces"] = produces
    if consumes is not None:
        st["consumes"] = consumes
    return st


def _graph(stages):
    return {"partitions": {"RAN": ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]}, "stages": stages}


def _move(stages, sid, before_sid):
    """sid 단계를 before_sid 단계 바로 앞으로 옮긴 새 목록."""
    rest = [s for s in stages if s["id"] != sid]
    moving = next(s for s in stages if s["id"] == sid)
    i = next(k for k, s in enumerate(rest) if s["id"] == before_sid)
    return rest[:i] + [moving] + rest[i:]


def main() -> int:
    gate = _load_gate()
    failures = []

    def expect(label, graph, want_violations, contains=None):
        errors, _usage, n = gate.check(graph)
        got = len(errors)
        ok = (got > 0) == want_violations and (contains is None or any(contains in e for e in errors))
        print(f"{'PASS' if ok else 'FAIL'} {label}: 위반 {got} · 소비 {n}")
        if not ok:
            failures.append(label)
            for e in errors[:5]:
                print(f"    {e}")

    p = _stage("p.embed", produces=["qdrant:{wg}_c"])
    c = _stage("c.check", consumes=["qdrant:{wg}_c"])
    expect("생산 뒤 소비", _graph([p, c]), False)
    expect("소비 뒤 생산", _graph([c, p]), True, "뒤에 생산")
    expect("생산자 없음", _graph([c]), True, "생산자 없음")
    expect("자기 자신은 생산자가 아님",
           _graph([_stage("u", consumes=["qdrant:{wg}_c"], produces=["qdrant:{wg}_c"])]), True, "생산자 없음")
    part = _stage("p.part", produces=[{"resource": "qdrant:{wg}_a", "wgs": ["RAN2"]}])
    expect("일부 WG 생산 · 같은 WG 소비",
           _graph([part, _stage("c.a", wgs=["RAN2"], consumes=["qdrant:{wg}_a"])]), False)
    expect("일부 WG 생산 · 다른 WG 소비",
           _graph([part, _stage("c.a", wgs=["RAN3"], consumes=["qdrant:{wg}_a"])]), True, "생산자 없음")
    expect("매핑 wgs 가 단계 밖",
           _graph([_stage("p.out", wgs=["RAN1"], produces=[{"resource": "qdrant:{wg}_a", "wgs": ["RAN2"]}])]),
           True, "단계 wgs 밖")
    expect("모르는 이름공간", _graph([_stage("p.bad", produces=["unknown:Section"])]), True, "이름공간")
    expect("남은 자리표시", _graph([_stage("p.bad", produces=["qdrant:{WGX}_a"])]), True, "자리표시")

    real = gate.sg.load()
    if not any("consumes" in s for s in real["stages"]):
        print("FAIL 실제 stages.yaml 에 consumes 선언이 없다")
        return 1
    expect("실제 stages.yaml 현재 차례", real, False)
    assert real.get("dataflow_contract_version") == 1
    no_version = copy.deepcopy(real)
    no_version.pop("dataflow_contract_version")
    errors, _, _ = gate.check(no_version, require_contract=True)
    if not any("dataflow_contract_version" in e for e in errors):
        failures.append("실행 시 버전 선언 필수")
    for original in real["stages"]:
        missing = copy.deepcopy(real)
        stage = next(s for s in missing["stages"] if s["id"] == original["id"])
        stage.pop("requires", None)
        stage.pop("dependency_root", None)
        errors, _, _ = gate.check(missing)
        if not any(original["id"] in e and "선행 조건 선언 없음" in e for e in errors):
            failures.append(f"누락 검사: {original['id']}")
    print(f"PASS 전체 단계 {len(real['stages'])}개의 선행 선언 삭제 반례" if not failures else "FAIL 누락 검사")
    base = _graph([_stage("producer"), _stage("consumer")])
    base["dataflow_contract_version"] = 1
    base["stages"][0]["dependency_root"] = "외부 테스트 입력"
    base["stages"][1]["requires"] = ["producer"]
    expect("전체 단계 선행 계약", base, False)
    wrong = copy.deepcopy(base)
    wrong["stages"][1]["wgs"] = []
    expect("빈 WG로 게이트 생략 거절", wrong, True, "WG 목록")
    wrong = copy.deepcopy(base)
    wrong["stages"][1]["requires"] = ["absent"]
    expect("없는 선행 단계", wrong, True, "선행 단계 없음")
    wrong = copy.deepcopy(base)
    wrong["stages"].reverse()
    expect("소비 앞 생산자 순서", wrong, True, "선행 순서 오류")
    wrong = copy.deepcopy(base)
    wrong["stages"][1]["requires"] = [{"stage": "producer", "wgs": ["RAN1"]}]
    expect("일부 WG 조건 누락", wrong, True, "적용되는 선행 조건 없음")
    wrong = copy.deepcopy(base)
    wrong["stages"][0]["dependency_root"] = " "
    expect("빈 외부 입력 이유", wrong, True, "dependency_root")
    wrong = copy.deepcopy(base)
    wrong["stages"][1]["requires"] = ["producer", "producer"]
    expect("중복 선행 조건", wrong, True, "중복 선행")
    stages = real["stages"]
    late_ts = copy.deepcopy(real)
    moved_ids = {"p0.ts.download", "p0.ts.transform", "p0.ts.cover_metadata"}
    moved = [s for s in late_ts["stages"] if s["id"] in moved_ids]
    late_ts["stages"] = [s for s in late_ts["stages"] if s["id"] not in moved_ids]
    insertion = next(i for i, s in enumerate(late_ts["stages"])
                     if s["id"] == "p0.prepare.titles") + 1
    late_ts["stages"][insertion:insertion] = moved
    expect("TS 표지 준비 전에 제목 생성", late_ts, True, "p0.ts.cover_metadata")
    expect("뒤집기: email.p3.embed 를 hard_anchors 뒤로",
           {**real, "stages": _move(stages, "email.p3.embed", "email.p3.cq")}, True, "resolution_chunks")
    expect("뒤집기: p3.entities 를 p7.parse 앞으로",
           {**real, "stages": _move(stages, "p3.entities", "p7.parse")}, True, "ts_sections")
    expect("뒤집기: p6.embed 를 p6.check.search 뒤로",
           {**real, "stages": _move(stages, "p6.embed", "p7.parse")}, True, "tdoc_chunks")
    no_decl = copy.deepcopy(real)
    for s in no_decl["stages"]:
        s.pop("produces", None)
        s.pop("consumes", None)
    # Removing old collection declarations cannot silently disable the central
    # I/O contract. Embed stages without an actual write must now fail.
    errors, _u, n = gate.check(no_decl)
    ok = bool(errors) and n > 0 and any('쓰는 자원' in error for error in errors)
    print(f"{'PASS' if ok else 'FAIL'} 컬렉션 선언 삭제는 중앙 I/O 계약을 끄지 않음: 위반 {len(errors)} · 소비 {n}")
    if not ok:
        failures.append("컬렉션 선언 삭제")

    legacy = _graph([_stage('legacy')])
    expect('legacy 합성 그래프의 명시적 무계약 허용', legacy, False)
    errors, _, _ = gate.check(legacy, require_contract=True)
    if not any('resource_contract_version' in error for error in errors):
        failures.append('실행 경로는 무계약 그래프 거절')

    for stage in real['stages']:
        sid = stage['id']
        removed = copy.deepcopy(real)
        del removed['stage_io'][sid]
        errors = []
        gate.io_declarations(removed, errors)
        if not any(sid in error and 'stage_io' in error for error in errors):
            failures.append(f'I/O 선언 삭제: {sid}')
        for field, old, snapshot, message in [('reads', 'consumes', 'inputs', '읽는 자원'),
                                               ('writes', 'produces', 'outputs', '쓰는 자원')]:
            removed = copy.deepcopy(real)
            removed['stage_io'][sid][field] = []
            removed['stage_io'][sid].pop('no_output', None)
            removed['stage_io'][sid].pop('snapshot_reads', None)
            changed = next(s for s in removed['stages'] if s['id'] == sid)
            changed.pop(old, None)
            changed.pop(snapshot, None)
            errors = []
            gate.io_declarations(removed, errors)
            if not any(sid in error and message in error for error in errors):
                failures.append(f'{field} 전체 삭제: {sid}')
    print(f'PASS 전체 {len(real["stages"])}개 단계의 I/O·read·write 삭제 반례' if not failures else 'FAIL I/O 삭제 반례')

    # Real file and graph handoffs must fail even while requires remains valid.
    for label, producer, catalog in [('TS 파서 쓰기 삭제', 'p3.parse', 'parsed_ts'),
                                     ('CR JSON-LD 쓰기 삭제', 'p4.jsonld', 'phase4_jsonld'),
                                     ('Neo4j Section 쓰기 삭제', 'p3.load', 'kg_section')]:
        broken = copy.deepcopy(real)
        broken['stage_io'][producer]['writes'].remove(catalog)
        expect(label, broken, True, '생산자 없음')

    for label, sid, before in [('TS 파일 소비자 먼저', 'p3.jsonld', 'p3.parse'),
                               ('CR 파일 소비자 먼저', 'p4.jsonld', 'p4.parse'),
                               ('KG Section 소비자 먼저', 'p4.load', 'p3.load')]:
        broken = {**real, 'stages': _move(real['stages'], sid, before)}
        expect(label, broken, True, '뒤에 생산')

    broken = copy.deepcopy(real)
    broken['resource_catalog']['parsed_ts']['external'] = '이미 존재한다고 가정'
    expect('생성 파일을 외부 입력으로 우회 거절', broken, True, '구축 산출물')
    broken = copy.deepcopy(real)
    broken['resource_catalog']['kg_section']['external'] = '기존 DB'
    expect('KG를 외부 입력으로 우회 거절', broken, True, '외부 입력으로 우회')
    broken = copy.deepcopy(real)
    broken['stage_io']['p3.parse']['reads'].append('absent_alias')
    expect('없는 자원 별칭', broken, True, '자원 별칭')
    broken = copy.deepcopy(real)
    broken['resource_catalog']['parsed_ts']['resource'] = 'file:../outside'
    expect('파일 경로 이탈', broken, True, '저장소 상대경로')
    broken = copy.deepcopy(real)
    broken['stage_io']['p0.prepare.titles']['snapshot_reads'] = {
        next(iter(broken['stage_io']['p0.prepare.titles']['snapshot_reads'])): ['absent_alias']}
    expect('집계 snapshot을 미선언 읽기로 대체 거절', broken, True, 'snapshot_reads')

    for value in (None, [], 'invalid'):
        broken = copy.deepcopy(real)
        broken['stage_io']['p0.prepare.titles']['snapshot_reads'] = value
        expect('snapshot_reads 매핑 형식 거절', broken, True, 'snapshot_reads')
    broken = copy.deepcopy(real)
    broken['stage_io']['p0.prepare.titles']['snapshot_reads']['file:not/a/runtime/input'] = ['titles']
    expect('snapshot_reads 허구 입력 경로 거절', broken, True, '실제 inputs')

    # The existing IDs must actually run the shared gate for every RAN WG.
    for sid, phase, parser in [('p4.jsonld.validate', 4, 'p4.parse_ran5'),
                               ('p5.jsonld.validate', 5, 'p5.parse')]:
        stage = next(s for s in real['stages'] if s['id'] == sid)
        all_ran = real['partitions']['RAN']
        ok = (gate.sg.resolve_wgs(stage['wgs'], real['partitions']) == all_ran
              and stage['at'] == {'common': 'bootstrap'}
              and stage['run'] == 'validate_formal_structure.py'
              and stage['args'] == ['--wg', '{WG}', '--phase', str(phase)]
              and {'stage': parser, 'wgs': ['RAN5']} in stage['requires'])
        shacl = next(s for s in real['stages'] if s['id'] == f'p{phase}.shacl')
        ok = ok and sid in shacl['requires']
        print(f"{'PASS' if ok else 'FAIL'} {sid}: 5 WG 실제 구조 gate 연결")
        if not ok:
            failures.append(f'{sid}: 5 WG 연결')

    print("ALL_PASS" if not failures else f"FAILED {len(failures)}: {failures}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
