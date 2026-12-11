#!/usr/bin/env python3
"""
Phase-11 TS 파이프라인 CLI. Spec §1, §4 구현.

사용법:
  python -m pipelines.ts_pipeline 38.521-1             # 특정 TS
  python -m pipelines.ts_pipeline                      # 설정의 TS 범위 전체
  python -m pipelines.ts_pipeline 38.521-1 --task 0    # Task 단독 (TS-0 수집)
  python -m pipelines.ts_pipeline 38.521-1 --task 2    # Task 단독 (TS-2)
  python -m pipelines.ts_pipeline --auto               # 변경 감지 자동 실행
  python -m pipelines.ts_pipeline --auto --dry-run     # 변경 감지만 (다운로드 안 함)
  python -m pipelines.ts_pipeline --dry-run            # 검증 모드
  python -m pipelines.ts_pipeline --validate-only      # V-1~V-7만 실행
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-11"))

from core.config_ext import load_phase11_config  # noqa: E402
from core.state_ext import load_phase11_state  # noqa: E402
from core.logging_ext import (  # noqa: E402
    make_run_dir, setup_file_logging, save_validation_report, summarize_cq,
    append_history, remove_file_handler,
)
from validation.pre_check import run_pre_checks  # noqa: E402
from validation.post_validate import Phase11PostValidator  # noqa: E402
from tasks.ts_collect import run_ts_collect  # noqa: E402
from tasks.ts_kg import run_ts_kg  # noqa: E402
from tasks.ts_vdb import run_ts_vdb
from tasks.ts_entity import run_ts_entity  # noqa: E402 # # noqa: E402

from common.update_finalization import finalize_pipeline  # noqa: E402
from common.update_runtime import (  # noqa: E402
    update_execution_lock, UpdateInProgress,
)

logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Phase-11 TS Pipeline: TS 수집 + KG + VDB 반영",
    )
    parser.add_argument(
        "specs",
        nargs="*",
        help="대상 TS 번호 (예: 38.521-1). 생략 시 phase11.ts.scope_specs 사용. 설정 키를 생략하면 TS 입력 폴더에서 자동 탐색",
    )
    parser.add_argument(
        "--task",
        type=int,
        choices=[0, 1, 2, 3],
        help="Task 단독 실행 (0=TS-0 수집, 1=TS-1 KG, 2=TS-2 VDB, 3=TS-3 엔터티 동기화)",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="자동 감지 모드: FTP 스캔 → 변경 TS만 자동 실행",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="검증 모드: 실제 삭제/적재 없이 수치만 확인",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="V-1~V-7 사전 검증만 실행",
    )
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Phase-10 pipeline_config.json 경로. 생략 시 scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json",
    )
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    from common.update_runtime import validate_auto_arguments
    validate_auto_arguments(parser, args, args.specs)

    config_path = Path(args.config) if args.config else None
    if config_path and not config_path.is_absolute():
        config_path = PROJECT_ROOT / config_path
    config = load_phase11_config(config_path)
    try:
        with update_execution_lock(PROJECT_ROOT, config.wg_name):
            state = load_phase11_state(config.state_file)

            targets = args.specs or None
            task_num = args.task
            if task_num == 3:
                targets = list(targets if targets is not None else config.ts_scope_specs)
                if not targets:
                    parser.error("TS-3 검증 대상을 명시하거나 phase11.ts.scope_specs를 설정하세요")

            # --auto 모드: Task 0부터 전체 실행
            if args.auto:
                task_num = None  # 전체 파이프라인

            # === 사전 검증 ===
            report = run_pre_checks(
                config=config,
                state=state,
                pipeline="ts",
                targets=targets,
                task_num=task_num,
            )
            report.print_report()

            if args.validate_only:
                sys.exit(0 if report.all_passed else 1)

            if not report.all_passed:
                print("\n사전 검증 실패 — 파이프라인 실행 거부.")
                sys.exit(1)

            # === 로깅 설정 (Spec §4.2) ===
            target_id = targets[0] if targets and len(targets) == 1 else "ALL"
            run_dir = None
            file_handler = None
            if not args.dry_run:
                run_dir = make_run_dir("TS", target_id, wg=config.wg_name)
                file_handler = setup_file_logging(run_dir)

            # === 파이프라인 실행 ===
            pipeline_start = datetime.now(timezone.utc)
            task_results = {}
            tasks_run = []

            dry_run = args.dry_run
            _finalized = False
            # 전체 실행이 맡은 대상과 그중 완료로 적지 못한 대상. 종료 코드가 상태 기록과 어긋나지 않게 한다.
            taken: list[str] = []
            unfinished: list[str] = []
            # 완료로 적을 spec. 사후 CQ 를 마친 뒤 _finalize 가 적는다.
            ready: list[str] = []

            try:
                # --auto 모드: FTP 스캔으로 변경 TS 감지
                if args.auto:
                    logger.info("--auto 모드: FTP 스캔으로 변경 TS 감지")
                    ts0_result = run_ts_collect(
                        config, state, targets=None, dry_run=args.dry_run,
                    )
                    task_results["TS-0"] = ts0_result
                    tasks_run.append("TS-0")

                    if _failed(ts0_result):
                        print("\nTask TS-0 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                    # 변경된 TS만 이후 Task 대상으로 설정
                    collected = ts0_result.get("collected", [])
                    if not collected:
                        message = ("수집 범위가 비어 검사한 TS가 없습니다. 대상 설정을 확인하세요."
                                   if ts0_result.get("total_scanned") == 0
                                   else "수집 범위의 TS 판본을 확인했고 변경이 없습니다.")
                        logger.info(message)
                        print("\n" + message)
                        _finalized = True
                        if _finalize(run_dir, file_handler, pipeline_start,
                                     task_results, tasks_run, "SUCCESS", "ALL",
                                     config, dry_run, no_changes=True) != "SUCCESS":
                            sys.exit(1)
                        return

                    targets = [c["spec"] for c in collected if not c.get("dry_run")]
                    # 사후 CQ 대상과 완료 기록은 target_id 로 정해진다. 명시 spec 과 --auto 를 함께 주면
                    # 수집된 다른 spec 이 자기 CQ 없이 완료로 적히므로, 실제 처리 목록으로 다시 정한다.
                    target_id = targets[0] if len(targets) == 1 else "ALL"
                    if args.dry_run:
                        _finalized = True
                        final = _finalize(run_dir, file_handler, pipeline_start,
                                          task_results, tasks_run, ts0_result["status"], target_id,
                                          config, dry_run)
                        if final != "SUCCESS":
                            sys.exit(1)
                        return

                # Task TS-0: 수집 (--auto가 아닌 경우에만)
                elif task_num is None or task_num == 0:
                    ts0_result = run_ts_collect(
                        config, state, targets=targets, dry_run=args.dry_run,
                    )
                    task_results["TS-0"] = ts0_result
                    tasks_run.append("TS-0")

                    if _failed(ts0_result):
                        print("\nTask TS-0 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                    # Task 0 단독 실행이면 여기서 종료
                    if task_num == 0:
                        _finalized = True
                        final = _finalize(run_dir, file_handler, pipeline_start,
                                          task_results, tasks_run, ts0_result["status"], target_id,
                                          config, dry_run)
                        if final != "SUCCESS":
                            sys.exit(1)
                        return

                # Task TS-1: KG 반영
                if task_num is None or task_num == 1:
                    ts1_result = run_ts_kg(config, state, targets, dry_run=args.dry_run)
                    task_results["TS-1"] = ts1_result
                    tasks_run.append("TS-1")

                    if not args.dry_run:
                        _record_unfinished(state.fail_ts_task, 1, ts1_result)
                        for spec in _done_this_run(ts1_result):
                            state.reopen_ts(spec)

                    if _failed(ts1_result):
                        print("\nTask TS-1 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                # 전체 실행에서 TS-2·TS-3 은 TS-1 이 이번에 반영한 spec 만 이어받는다.
                # TS-2 의 선행 확인(tasks_completed)은 앞선 실행이 남긴 표시도 참으로 읽으므로,
                # 그대로 두면 TS-1 이 draft·다운그레이드로 거른 spec 을 그 DOCX 로 다시 임베딩한다.
                stage_targets = targets
                no_ts1_output = False
                if task_num is None:
                    stage_targets = _done_this_run(task_results.get("TS-1"))
                    no_ts1_output = not stage_targets

                # Task TS-2: VDB 반영
                if task_num is None or task_num == 2:
                    if no_ts1_output:
                        ts2_result = {"status": "SKIPPED",
                                      "reason": "TS-1 이 이번 실행에서 반영한 spec 이 없다"}
                    else:
                        ts2_result = run_ts_vdb(config, state, stage_targets, dry_run=args.dry_run)
                    task_results["TS-2"] = ts2_result
                    tasks_run.append("TS-2")

                    if not args.dry_run and not no_ts1_output:
                        _record_unfinished(state.fail_ts_task, 2, ts2_result,
                                           scope=stage_targets if task_num is None else None,
                                           done=_done_ts2(ts2_result))

                    if _failed(ts2_result):
                        print("\nTask TS-2 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                # Task TS-3: Entity Layer — Phase-3 entity-loader trigger
                if task_num is None or task_num == 3:
                    if no_ts1_output:
                        ts3_result = {"status": "SKIPPED",
                                      "reason": "TS-1 이 이번 실행에서 반영한 spec 이 없다"}
                    else:
                        # TS-3 은 TS-2 까지 끝낸 spec 만 이어받는다. TS-2 에서 멈춘 spec 의 실패 기록을
                        # TS-3 결과로 덮어 쓰면 처음 멈춘 단계를 잃는다. 실행기는 대상과 무관하게 돈다.
                        ts3_targets = (list(stage_targets or config.ts_scope_specs) if task_num == 3 else
                                       [s for s in stage_targets
                                        if s in _done_ts2(task_results.get("TS-2"))])
                        ts3_result = run_ts_entity(config, state, ts3_targets, dry_run=args.dry_run)
                        # TS-3 은 필수 단계라 SUCCESS 가 아닌 결과는 무엇이든 맡은 spec 을 끝내지 못한 것이다.
                        if not args.dry_run:
                            ts3_done = set(ts3_targets) if ts3_result.get("status") == "SUCCESS" else set()
                            _record_unfinished(state.fail_ts_task, 3, ts3_result,
                                               scope=ts3_targets, done=ts3_done)
                    task_results["TS-3"] = ts3_result
                    tasks_run.append("TS-3")

                # === 상태 갱신: TS 전체 완료 ===
                # 완료는 이번 실행의 결과로만 판정한다. tasks_completed 는 앞선 실행의 표시가 지워지지 않고
                # 쌓이는 이력이라, 그것을 읽으면 이번 실행의 실패가 지난 성공에 가려진다.
                # 완료 조건: TS-1(KG)·TS-2(VDB)가 그 spec 을 실패 없이 처리하고, TS-2 의 보조 파이프라인과
                # TS-3(entity layer)이 모두 성공할 것.
                if not args.dry_run and task_num is None:
                    ts2_done = _done_ts2(task_results.get("TS-2", {}))
                    ts3_ok = task_results.get("TS-3", {}).get("status") == "SUCCESS"
                    taken = list(stage_targets)
                    for spec in stage_targets:
                        if spec in ts2_done and ts3_ok:
                            ready.append(spec)
                        else:
                            unfinished.append(spec)

            except BaseException as exc:
                if not _finalized:
                    _finalized = True
                    overall_status = "FAILED" if isinstance(exc, Exception) else "CANCELLED"
                    _finalize(run_dir, file_handler, pipeline_start,
                              task_results, tasks_run, overall_status, target_id,
                              config, dry_run)
                raise
            else:
                if not _finalized:
                    _finalized = True
                    overall_status = _overall_status(task_results)
                    # 맡은 spec 중 하나라도 완료로 적히지 않았으면 SUCCESS 로 끝내지 않는다. 앞 단계가 넘긴
                    # spec 를 다음 단계가 실패 목록에 올리지 않고 건너뛰면 task 결과만으로는 드러나지 않는다.
                    if overall_status == "SUCCESS" and unfinished:
                        overall_status = "PARTIAL" if len(unfinished) < len(taken) else "FAILED"

                    overall_status = _finalize(run_dir, file_handler, pipeline_start,
                                               task_results, tasks_run, overall_status, target_id,
                                               config, dry_run, complete=(ready, state.complete_ts))
                    # 이력에 FAILED·PARTIAL 을 적고 0 으로 끝나면 상위 프로세스는 성공으로 읽는다.
                    if overall_status != "SUCCESS":
                        sys.exit(1)
    except UpdateInProgress as exc:
        parser.error(str(exc))


# task 가 돌려주기로 한 상태값. 이 밖의 값은 그 task 가 끝났다고 읽을 근거가 없다.
_TASK_STATUSES = ("SUCCESS", "PARTIAL", "FAILED", "NO_DATA", "SKIPPED")


def _failed(result: dict | None) -> bool:
    """task 가 실패했거나 약속한 값 밖의 상태를 돌려줬는가. 어느 쪽이든 그 task 가 끝낸 대상은 없다."""
    status = (result or {}).get("status")
    return status == "FAILED" or status not in _TASK_STATUSES


def _done_this_run(result: dict | None) -> list[str]:
    """이번 실행에서 그 task 가 실패 없이 처리한 spec. 건너뛴 spec 과 실패한 spec 은 빠진다."""
    if _failed(result):
        return []
    failed = set(result.get("failed_specs") or [])
    return [s for s in result.get("processed_specs") or [] if s not in failed]


def _done_ts2(result: dict | None) -> set[str]:
    """TS-2 가 이번 실행에서 끝낸 spec. 보조 파이프라인은 spec 을 가리지 않으므로 그것이 실패하면 없다."""
    if (result or {}).get("auxiliary_status") in ("PARTIAL", "FAILED"):
        return set()
    return set(_done_this_run(result))


def _record_unfinished(fail, task_no: int, result: dict, scope=None, done=None) -> None:
    """그 task 가 이번 실행에서 맡았으나 끝내지 못한 spec 을 상태 기록에 실패로 남긴다.

    맡은 것 = 처리·실패 목록에 오른 spec, 그리고 전체 실행이면 앞 단계가 넘겨준 spec 전부.
    단독 실행에서 건너뛴 spec 은 맡은 것이 아니다. 초안·다운그레이드처럼 앞 단계가 정당하게
    거른 spec 은 애초에 넘겨지지 않는다.
    """
    if done is None:
        done = set(_done_this_run(result))
    attempted = (list(scope or []) + list(result.get("processed_specs") or [])
                 + list(result.get("failed_specs") or []))
    reason = result.get("reason") or f"TS-{task_no} {result.get('status')}"
    for spec in dict.fromkeys(attempted):
        if spec not in done:
            fail(spec, task_no, reason)


def _overall_status(task_results: dict) -> str:
    """task 결과를 실행 전체의 상태 하나로 접는다.

    상태 칸만 읽지 않고 spec 단위 실패 목록과 보조 파이프라인 결과도 읽는다. 할 일이 없어 건너뛴
    것(NO_DATA · SKIPPED)은 실패가 아니고, 약속한 값 밖의 상태는 실패로 읽는다.
    """
    overall = "SUCCESS"
    for r in task_results.values():
        failed = r.get("failed_specs") or []
        if _failed(r) or (failed and not _done_this_run(r)):
            return "FAILED"
        if (r.get("status") == "PARTIAL" or failed
                or r.get("auxiliary_status") in ("PARTIAL", "FAILED")):
            overall = "PARTIAL"
    return overall


def _resolve_cq_targets(target_id: str, task_results: dict) -> list[str]:
    """CQ 검증 대상 해석. 'ALL'이면 task 결과의 처리 목록에서 개별 대상 도출."""
    if target_id != "ALL":
        return [target_id]
    names: list[str] = []
    for tres in task_results.values():
        if not isinstance(tres, dict):
            continue
        for key in ("processed_specs", "collected"):
            for item in tres.get(key) or []:
                name = item.get("spec") if isinstance(item, dict) else item
                if name and name not in names:
                    names.append(name)
    return names or [target_id]


def _finalize(
    run_dir: Path,
    file_handler: logging.FileHandler,
    pipeline_start: datetime,
    task_results: dict,
    tasks_run: list[str],
    status: str,
    target_id: str,
    config=None,
    dry_run: bool = False,
    complete=None,
    no_changes: bool = False,
) -> str:
    """WG별 검증기·로그 함수를 공통 완료 판정 정책에 연결한다."""
    return finalize_pipeline(
        run_dir, file_handler, pipeline_start, task_results, tasks_run, status,
        target_id, config, dry_run, complete, no_changes,
        pipeline="TS",
        Phase11PostValidator=Phase11PostValidator,
        _resolve_cq_targets=_resolve_cq_targets, summarize_cq=summarize_cq,
        save_validation_report=save_validation_report, _print_metrics=_print_metrics,
        append_history=append_history, remove_file_handler=remove_file_handler,
        logger=logger,
    )


def _print_metrics(
    pipeline_start: datetime,
    task_results: dict,
    status: str,
) -> None:
    """##METRICS## 형식으로 결과 출력. Spec §4.2."""
    pipeline_end = datetime.now(timezone.utc)
    elapsed = (pipeline_end - pipeline_start).total_seconds()

    metrics = {
        "pipeline": "TS",
        "execution_time_sec": round(elapsed, 1),
        "status": status,
        "task_results": task_results,
    }

    print("\n##METRICS## TS_PIPELINE_COMPLETE")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
