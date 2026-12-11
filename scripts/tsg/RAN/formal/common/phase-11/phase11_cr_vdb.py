#!/usr/bin/env python3
"""phase11_cr_vdb.py — 보관 중인 CR 입력으로 Vector DB를 갱신한다.

Spec: docs/common/process/internal_update_guide.md §4.
Ontology: CR의 그래프 연결은 ontology/schema/tdoc-ontology.ttl을 따른다.
Cycle: Phase-11 CR-2의 파싱·임베딩·검증 및 완료 기록.
배경: 처리 범위는 WG 전체 보관 입력이며 요청 회의는 완료 이력의 대상이다.
사용: WG tasks/cr_vdb.py에서 경로·하위 실행기·상태 관리자를 전달한다.
LLM 호출: 없음. 임베딩은 하위 실행기의 로컬 모델을 사용한다.
"""
from __future__ import annotations

from datetime import datetime, timezone


def run_cr_vdb(config, state, targets=None, dry_run: bool = False, *,
               project_root, input_root, mismatch_checker, scripts_for,
               step_names, child_environment, run_process, executable) -> dict:
    """Task CR-2 실행.

    subprocess 전체 실행 (chunkId 기반 upsert 멱등).
    """
    start_time = datetime.now(timezone.utc)

    metrics = {
        "status": "SUCCESS",
        "meeting_ids": targets or [],
        "requested_meetings": targets or [],
        "processing_scope": "all_retained_cr_inputs",
        "input_root": str(input_root),
        "steps_completed": [],
        "vdb_points_created": None,  # 하위 적재기의 포인트 수를 측정하지 않음
        "start_time": start_time.isoformat(),
    }

    print(f"\n{'=' * 60}")
    print(f"Task CR-2: CR 벡터 검색 반영 ({'DRY-RUN' if dry_run else 'LIVE'})")
    print("  처리 범위: 보관 중인 WG 전체 CR 입력을 다시 파싱하고 임베딩합니다.")
    print(f"  입력 폴더: {metrics['input_root']}")
    print(f"  요청 회의(이력 기록용): {metrics['requested_meetings']}")
    print(f"{'=' * 60}\n")

    mismatch = mismatch_checker(config)
    if mismatch:
        print(f"  ERROR: {mismatch}")
        metrics["status"] = "FAILED"
        metrics["error"] = mismatch
        return metrics

    if dry_run:
        print("  DRY-RUN: subprocess 실행 건너뜀")
        metrics["end_time"] = datetime.now(timezone.utc).isoformat()
        return metrics

    phase8_scripts = scripts_for(config)
    for i, (script, name) in enumerate(zip(phase8_scripts, step_names), 1):
        print(f"  [{i}/{len(phase8_scripts)}] {name}...")

        if not script.exists():
            print(f"    ERROR: 스크립트 없음 — {script}")
            metrics["status"] = "FAILED"
            metrics["error"] = f"스크립트 없음: {script}"
            return metrics

        if i == 1:
            # 이 하위 경로는 보관 중인 WG 전체 CR 입력을 갱신한다.
            for meeting in state.get_all_cr_completed_meetings():
                state.reopen_cr(meeting)
            state.reopen_cr("ALL")

        result = run_process(
            [executable, str(script)],
            cwd=str(project_root),
            env=child_environment(config),
            capture_output=True,
            text=True,
            timeout=7200,
        )

        if result.returncode != 0:
            print(f"    ERROR: {result.stderr[:500]}")
            metrics["status"] = "FAILED"
            metrics["error"] = f"{name} 종료 코드 {result.returncode}: {result.stderr.strip()[-300:]}"
            return metrics

        metrics["steps_completed"].append(name)
        print("    완료")

    # 상태 기록 — CR은 전체 일괄 처리이므로 항상 "ALL" 키 사용
    state.complete_cr_task("ALL", 2, {
        "steps": metrics["steps_completed"],
    })

    metrics["end_time"] = datetime.now(timezone.utc).isoformat()
    print(f"\n  Task CR-2 완료: {len(metrics['steps_completed'])} steps")
    return metrics
