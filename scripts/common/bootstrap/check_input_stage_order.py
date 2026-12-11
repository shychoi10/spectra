#!/usr/bin/env python3
"""check_input_stage_order.py — bootstrap 파일 준비와 Neo4j import의 선행 순서를 검사한다.

Spec: docs/common/process/internal_deployment_readiness.md 작업 3
Ontology: 기존 Phase-1/5 JSON-LD 및 Neo4j import mount 계약
Cycle: 사내 설치 준비
배경: provision은 비어 있는 import 원본을 거절하므로 JSON-LD 생산 뒤에 호출한다.
사용: python3 scripts/common/bootstrap/check_input_stage_order.py
LLM 호출: 없음. 네트워크·파일 쓰기·서비스 호출 없음.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage_graph as sg


def required_pairs() -> list[tuple[str, str]]:
    pairs = []
    for wg in (f"RAN{n}" for n in range(1, 6)):
        pairs.extend((
            (f"p0.prepare.meetings@{wg}", f"p1.jsonld.company@{wg}"),
            (f"p1.jsonld.company@{wg}", f"p1.prepare.counts@{wg}"),
            (f"p1.prepare.counts@{wg}", f"p1.jsonld.reference@{wg}"),
            (f"p1.prepare.counts@{wg}", f"p1.jsonld.validate@{wg}"),
            ("p0.prepare.titles@common", f"p1.jsonld.reference@{wg}"),
            (f"p1.jsonld.tdoc@{wg}", f"p1.jsonld.validate@{wg}"),
            (f"p1.jsonld.validate@{wg}", f"infra.neo4j@{wg}"),
            (f"infra.neo4j@{wg}", f"p1.load@{wg}"),
            (f"p0.prepare.tr@{wg}", f"p5.parse@{wg}"),
            (f"p0.prepare.tr@{wg}", f"p5.prepare.mappings@{wg}"),
            (f"p1.load@{wg}", f"p5.prepare.mappings@{wg}"),
            (f"p5.prepare.mappings@{wg}", f"p5.parse@{wg}"),
            (f"p3.parse@{wg}", f"p4.domain.sections@{wg}"),
            (f"p4.domain.sections@{wg}", f"p4.domain.crs@{wg}"),
            (f"p4.load@{wg}", f"p4.domain.crs@{wg}"),
            (f"p4.domain.crs@{wg}", f"p5.domain.trs{'_ran5' if wg == 'RAN5' else ''}@{wg}"),
            (f"p5.parse@{wg}", f"p5.domain.trs{'_ran5' if wg == 'RAN5' else ''}@{wg}"),
            (f"p5.domain.trs{'_ran5' if wg == 'RAN5' else ''}@{wg}", f"p5.domain.merge@{wg}"),
            (f"p5.domain.merge@{wg}", f"p5.domain.validate@{wg}"),
            (f"p5.domain.validate@{wg}", "p5.domain.merge_wgs@common"),
            (f"email.p0.verify_normalization@{wg}", f"email.p0.prepare_cq@{wg}"),
            (f"email.p0.prepare_cq@{wg}", f"email.p1.load@{wg}"),
            (f"email.p1.cq@{wg}", f"email.p1.baseline@{wg}"),
            (f"email.p1.baseline@{wg}", f"email.p2.embed@{wg}"),
            (f"email.p3.cr_anchors@{wg}", f"email.p3.coverage@{wg}"),
            (f"email.p3.coverage@{wg}", f"email.p3.cq@{wg}"),
            (f"email.p3.cq@{wg}", f"email.p4.prepare_contract@{wg}"),
            (f"email.p4.prepare_contract@{wg}", f"email.p4.supersession@{wg}"),
            (f"email.p4.supersession@{wg}", f"email.p4.verify_supersession@{wg}"),
            (f"email.p4.verify_supersession@{wg}", f"email.p4.seal_contract@{wg}"),
            (f"email.p4.seal_contract@{wg}", f"email.p4.tds@{wg}"),
            (f"email.p4.seal_contract@{wg}", f"email.p4.sci@{wg}"),
            (f"email.p4.seal_contract@{wg}", f"email.p4.ccr@{wg}"),
            (f"email.p4.tds@{wg}", f"email.p4.theta@{wg}"),
            (f"email.p4.sci@{wg}", f"email.p4.theta@{wg}"),
            (f"email.p4.ccr@{wg}", f"email.p4.cq@{wg}"),
            (f"email.p4.theta@{wg}", f"email.p4.cq@{wg}"),
        ))
    pairs.extend((
        ("p0.prepare.titles@common", "p1.prepare.agendas@RAN1"),
        ("p1.jsonld.company@RAN1", "p1.prepare.agendas@RAN1"),
        ("p1.prepare.agendas@RAN1", "p1.prepare.counts@RAN1"),
        ("email.p2.embed@RAN1", "email.p5.prepare_probes@RAN1"),
        ("email.p5.prepare_probes@RAN1", "email.p5.direct_channel@RAN1"),
        ("email.p5.injection@RAN1", "email.p5.direct_channel@RAN1"),
        ("email.p5.direct_channel@RAN1", "email.p5.direct_channel.cq@RAN1"),
        ("p0.prepare.tr@TSG_RAN", "p5.tsgran.parse@TSG_RAN"),
        ("p5.tsgran.parse@TSG_RAN", "p5.tsgran.jsonld@TSG_RAN"),
        ("p5.tsgran.jsonld@TSG_RAN", "infra.neo4j.tsgran@TSG_RAN"),
        ("infra.neo4j.tsgran@TSG_RAN", "p5.tsgran.load@TSG_RAN"),
    ))
    return pairs


def validate(steps) -> list[str]:
    order = {step.key: index for index, step in enumerate(steps)}
    errors = []
    for before, after in required_pairs():
        if before not in order or after not in order:
            errors.append(f"필수 인계 단계 없음: {before} → {after}")
        elif order[before] >= order[after]:
            errors.append(f"입력/Neo4j 선행 순서 오류: {before} → {after}")
    return errors


def main() -> int:
    graph = sg.load()
    steps = sg.expand(graph)
    errors = validate(steps)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "data-integrity"))
    from check_stage_dataflow_order import check
    dataflow_errors, _usage, _count = check(graph, require_contract=True)
    errors.extend(dataflow_errors)
    for error in errors:
        print(error)
    if errors:
        return 1
    print(f"PASS: 파일 입력·TR·도메인·E-4 최초 계약·Neo4j import 인계 순서 {len(required_pairs())}개")
    print(f"PASS: 전체 {len(graph['stages'])}개 단계의 선행 조건과 Qdrant 자원 인계")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
