#!/usr/bin/env python3
"""보관 중인 CR 입력을 구축과 같은 검사 뒤에 그래프로 적재한다.

Spec: docs/common/process/internal_update_guide.md §4.
Ontology: ontology/schema/tdoc-ontology.ttl의 CR·CRPack 관계를 유지한다.
Cycle: WG별 파싱·생성 → 공통 구조·SHACL 검사 → 적재 → Task 완료 기록.
배경: 갱신 경로에서도 초기 구축의 Phase-4 입력 검사를 실행한다.
사용: WG tasks/cr_kg.py가 처리 단계·시간 한도·하위 실행기를 전달한다.
LLM 호출: 없음. 두 검사기는 로컬 적재 입력과 스키마를 확인한다.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


def run_cr_kg(config, state, targets=None, dry_run: bool = False, *,
              project_root, mismatch_checker, script_steps, child_environment,
              run_process, executable, timeout: int) -> dict:
    """WG의 기존 파싱 순서와 상태 기록을 유지하며 적재 직전에 검사한다."""
    metrics = {
        "status": "SUCCESS",
        "meeting_ids": targets or [],
        "steps_completed": [],
        "start_time": datetime.now(timezone.utc).isoformat(),
    }
    print(f"\n{'=' * 60}")
    print(f"Task CR-1: CR 본문 KG 반영 ({'DRY-RUN' if dry_run else 'LIVE'})")
    print("  처리 범위: 보관 중인 WG 전체 CR 입력")
    print(f"{'=' * 60}\n")

    mismatch = mismatch_checker(config)
    if mismatch:
        print(f"  ERROR: {mismatch}")
        metrics.update(status="FAILED", error=mismatch)
        return metrics
    if dry_run:
        print("  DRY-RUN: subprocess 실행 건너뜀")
        metrics["end_time"] = datetime.now(timezone.utc).isoformat()
        return metrics

    steps = list(script_steps(config))
    if not steps or steps[-1][0].name != "01_load_cr_ontology.py":
        metrics.update(status="FAILED", error="CR 처리 단계의 마지막에 Phase-4 적재기가 필요합니다")
        return metrics
    bootstrap = Path(project_root) / "scripts/common/bootstrap"
    commands = [(path, name, []) for path, name in steps[:-1]]
    for filename, name in (("validate_formal_structure.py", "CR 적재 입력 구조 검사"),
                           ("validate_formal_shacl.py", "CR 적재 입력 SHACL 검사")):
        commands.append((bootstrap / filename, name,
                         ["--wg", config.wg_name, "--phase", "4"]))
    commands.append((*steps[-1], []))

    for index, (script, name, arguments) in enumerate(commands, 1):
        print(f"  [{index}/{len(commands)}] {name} ({script.name})...")
        if not script.is_file():
            metrics.update(status="FAILED", error=f"스크립트 없음: {script}")
            print(f"    ERROR: {metrics['error']}")
            return metrics
        environment = child_environment(config)
        if index == 1:
            state.invalidate_cr_build_tasks()
        result = run_process(
            [executable, str(script), *arguments],
            cwd=str(project_root), env=environment,
            capture_output=True, text=True, timeout=timeout,
        )
        if result.returncode != 0:
            print(f"    ERROR: {result.stderr[:500]}")
            metrics.update(status="FAILED",
                           error=f"{name} 종료 코드 {result.returncode}: {result.stderr.strip()[-300:]}")
            return metrics
        metrics["steps_completed"].append(name)
        print("    완료")

    state.complete_cr_task("ALL", 1, {"steps": metrics["steps_completed"]})
    metrics["end_time"] = datetime.now(timezone.utc).isoformat()
    print(f"\n  Task CR-1 완료: {len(metrics['steps_completed'])} steps")
    return metrics
