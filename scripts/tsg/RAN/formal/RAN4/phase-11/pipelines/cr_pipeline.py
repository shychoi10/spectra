#!/usr/bin/env python3
"""
Phase-11 CR 파이프라인 CLI. Spec §1, §4 구현.

사용법:
  python -m pipelines.cr_pipeline RAN4#120             # 회의 단위
  python -m pipelines.cr_pipeline --task 0 RAN4#120    # Task 단독 (CR-0 수집)
  python -m pipelines.cr_pipeline --task 2             # Task 단독 (CR-2)
  python -m pipelines.cr_pipeline --auto               # 미처리 회의 자동 감지
  python -m pipelines.cr_pipeline --auto --dry-run     # 미처리 회의 감지만
  python -m pipelines.cr_pipeline --dry-run            # 검증 모드
  python -m pipelines.cr_pipeline --validate-only      # V-1~V-7만 실행
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
_WG = next(_p.name for _p in Path(__file__).resolve().parents if _p.parent.name == "formal")  # WG = RAN/formal/{WG} 세그먼트
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / _WG / "phase-11"))

from core.config_ext import load_phase11_config  # noqa: E402
from core.state_ext import load_phase11_state  # noqa: E402
from core.logging_ext import (  # noqa: E402
    make_run_dir, setup_file_logging, save_validation_report, summarize_cq,
    append_history, remove_file_handler,
)
from validation.pre_check import run_pre_checks  # noqa: E402
from validation.post_validate import Phase11PostValidator  # noqa: E402
from tasks.cr_collect import run_cr_collect  # noqa: E402
from tasks.cr_kg import run_cr_kg  # noqa: E402
from tasks.cr_vdb import run_cr_vdb  # noqa: E402

from common.update_runtime import (  # noqa: E402
    update_execution_lock, UpdateInProgress,
)

logger = logging.getLogger(__name__)

# Phase-10 StateManager (--auto 모드에서 처리 완료 회의 조회용)
_p10_loader_path = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / _WG / "phase-10" / "core" / "config_loader.py"
_spec_mod = importlib.util.spec_from_file_location("p10_config_loader_cr", _p10_loader_path)
_p10_mod = importlib.util.module_from_spec(_spec_mod)
_spec_mod.loader.exec_module(_p10_mod)
Phase10StateManager = _p10_mod.StateManager


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Phase-11 CR Pipeline: CR 수집 + KG + VDB 반영",
    )
    parser.add_argument(
        "meetings",
        nargs="*",
        help="대상 회의 ID (예: RAN4#120). 생략하면 --auto 로 미처리 회의를 찾아야 한다 (둘 다 없으면 CR-0 이 대상 회의 미지정으로 실패). --task 1 · 2 단독은 회의 없이 돈다",
    )
    parser.add_argument(
        "--task",
        type=int,
        choices=[0, 1, 2],
        help="Task 단독 실행 (0=CR-0 수집, 1=CR-1 KG, 2=CR-2 VDB)",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="자동 감지 모드: Phase-10 완료 회의 중 미처리 회의 자동 실행",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="검증 모드",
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
        help="Phase-10 pipeline_config.json 경로. 생략 시 scripts/tsg/RAN/formal/RAN4/phase-10/config/pipeline_config.json",
    )
    return parser


# CR task 가 돌려주기로 한 상태값. 이 밖의 값은 그 task 가 끝났다고 읽을 근거가 없다.
_TASK_STATUSES = ("SUCCESS", "PARTIAL", "FAILED")


def _failed(result: dict | None) -> bool:
    """task 가 실패했거나 약속한 값 밖의 상태를 돌려줬는가. 어느 쪽이든 파이프라인을 멈춘다."""
    status = (result or {}).get("status")
    return status == "FAILED" or status not in _TASK_STATUSES


def _fail_taken(state, task_results: dict, targets, task_no: int, result: dict) -> None:
    """전체 실행이 맡은 회의 중 CR-0 을 통과한 회의에 CR-{task_no} 실패를 기록한다.

    CR-0 에서 실패한 회의는 CR-0 이 이미 그 실패를 적었다.
    """
    cr0_failed = {x.get("meeting") for x in (task_results.get("CR-0", {}).get("failed") or [])}
    reason = f"CR-{task_no} {result.get('status')}: {result.get('error', '')}"
    for meeting in targets or []:
        if meeting not in cr0_failed:
            state.fail_cr_task(meeting, task_no, reason)


def _detect_unprocessed_meetings(state, config=None) -> list[str] | None:
    """Spec §4.1 CR --auto: Phase-10 완료 회의 중 Phase-11 미처리 회의 검출.

    Phase-10 상태 파일을 읽지 못하면 None 을 돌려준다. 빈 목록으로 접으면
    "처리 대상 없음"과 구별되지 않아 읽기 실패가 성공으로 기록된다.
    """
    try:
        if config is not None:
            p10_state = Phase10StateManager(state_path=config.phase10_state_path)
        else:
            p10_state = Phase10StateManager()
        p10_completed = set(p10_state.get_processed_meetings())
    except Exception as e:
        logger.error("Phase-10 상태 파일 접근 실패: %s", e)
        return None

    # 두 이력은 각자 적히던 때의 문법을 담는다. 한쪽만 좁히면 차집합에 이미
    # 처리한 회의가 떠올라 재처리로 이어지므로 양쪽을 같은 문법으로 좁힌다.
    _canon = _p10_mod.canonicalize_meeting_id
    p10_completed = {_canon(m) for m in p10_completed}
    p11_completed = {_canon(m) for m in state.get_all_cr_completed_meetings()}
    unprocessed = sorted(p10_completed - p11_completed)

    if unprocessed:
        logger.info("CR --auto: 미처리 회의 %d건 감지: %s",
                     len(unprocessed), ", ".join(unprocessed))
    else:
        logger.info("CR --auto: 미처리 회의 없음")

    return unprocessed


def main():
    parser = build_parser()
    args = parser.parse_args()
    from common.update_runtime import validate_auto_arguments
    validate_auto_arguments(parser, args, args.meetings)

    config_path = Path(args.config) if args.config else None
    if config_path and not config_path.is_absolute():
        config_path = PROJECT_ROOT / config_path
    config = load_phase11_config(config_path)
    try:
        with update_execution_lock(PROJECT_ROOT, config.wg_name):
            state = load_phase11_state(config.state_file)

            targets = args.meetings or None
            task_num = args.task
            dry_run = args.dry_run

            if args.auto:
                task_num = None

            # === 사전 검증 ===
            report = run_pre_checks(
                config=config,
                state=state,
                pipeline="cr",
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
                run_dir = make_run_dir("CR", target_id, wg=config.wg_name)
                file_handler = setup_file_logging(run_dir)

            # === 파이프라인 실행 ===
            pipeline_start = datetime.now(timezone.utc)
            task_results = {}
            tasks_run = []

            _finalized = False
            # 전체 실행이 맡은 회의와 그중 완료로 적지 못한 회의. 종료 코드가 상태 기록과 어긋나지 않게 한다.
            taken: list[str] = []
            unfinished: list[str] = []
            # 완료로 적을 회의. 사후 CQ 를 마친 뒤 _finalize 가 적는다.
            ready: list[str] = []

            try:
                # --auto 모드: Phase-10 완료 회의 중 미처리 회의 감지
                if args.auto:
                    logger.info("--auto 모드: 미처리 회의 감지")
                    unprocessed = _detect_unprocessed_meetings(state, config)

                    if unprocessed is None:
                        print("\nPhase-10 상태 파일을 읽지 못해 미처리 회의를 판정할 수 없음 — 파이프라인 중단.")
                        task_results["CR-auto"] = {
                            "status": "FAILED",
                            "error": "Phase-10 상태 파일 접근 실패",
                        }
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                    if not unprocessed:
                        print("\n처리 대상 회의 없음. 파이프라인 종료.")
                        _finalized = True
                        if _finalize(run_dir, file_handler, pipeline_start,
                                     task_results, tasks_run, "SUCCESS", target_id,
                                     config, dry_run) != "SUCCESS":
                            sys.exit(1)
                        return

                    targets = unprocessed
                    print(f"\n미처리 회의 {len(unprocessed)}건 발견: {', '.join(unprocessed)}")

                    # CR-0: 수집
                    cr0_result = run_cr_collect(
                        config, state, meetings=targets, dry_run=args.dry_run,
                    )
                    task_results["CR-0"] = cr0_result
                    tasks_run.append("CR-0")

                    if _failed(cr0_result):
                        print("\nTask CR-0 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                    if args.dry_run:
                        _finalized = True
                        final = _finalize(run_dir, file_handler, pipeline_start,
                                          task_results, tasks_run, cr0_result["status"], target_id,
                                          config, dry_run)
                        if final != "SUCCESS":
                            sys.exit(1)
                        return

                # Task CR-0: 수집 (--auto가 아닌 경우)
                elif task_num is None or task_num == 0:
                    cr0_result = run_cr_collect(
                        config, state, meetings=targets, dry_run=args.dry_run,
                    )
                    task_results["CR-0"] = cr0_result
                    tasks_run.append("CR-0")

                    if _failed(cr0_result):
                        print("\nTask CR-0 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                    if task_num == 0:
                        _finalized = True
                        final = _finalize(run_dir, file_handler, pipeline_start,
                                          task_results, tasks_run, cr0_result["status"], target_id,
                                          config, dry_run)
                        if final != "SUCCESS":
                            sys.exit(1)
                        return

                # Task CR-1: KG 반영
                if task_num is None or task_num == 1:
                    cr1_result = run_cr_kg(config, state, targets, dry_run=args.dry_run)
                    task_results["CR-1"] = cr1_result
                    tasks_run.append("CR-1")

                    if _failed(cr1_result):
                        print("\nTask CR-1 실패 — 파이프라인 중단.")
                        if task_num is None and not args.dry_run:
                            _fail_taken(state, task_results, targets, 1, cr1_result)
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                # Task CR-2: VDB 반영
                if task_num is None or task_num == 2:
                    cr2_result = run_cr_vdb(config, state, targets, dry_run=args.dry_run)
                    task_results["CR-2"] = cr2_result
                    tasks_run.append("CR-2")

                    if _failed(cr2_result):
                        print("\nTask CR-2 실패 — 파이프라인 중단.")
                        if task_num is None and not args.dry_run:
                            _fail_taken(state, task_results, targets, 2, cr2_result)
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                # === 상태 갱신: 회의별 ===
                # CR-1·CR-2 는 회의를 가리지 않고 디스크의 CR 전체를 한 번에 적재하고 그 성공을 "ALL" 키에
                # 시각과 함께 적는다. 회의의 완료는 이번 실행에서 CR-0 이 그 회의를 완료로 적고 CR-1·CR-2 가 모두
                # 성공했으며, 그 일괄 기록이 회의의 수집 시각보다 뒤일 때(is_cr_task_completed) 회의 키에 적는다.
                # FTP 미존재(404)로 건너뛴 TDoc 은 Spec 이 허용하는 건너뜀이라 완료를 막지 않는다.
                if not args.dry_run and task_num is None and targets:
                    cr0_failed = {x.get("meeting")
                                  for x in (task_results.get("CR-0", {}).get("failed") or [])}
                    not_ok = next((k for k in ("CR-1", "CR-2")
                                   if task_results.get(k, {}).get("status") != "SUCCESS"), None)
                    taken = list(targets)
                    for meeting in targets:
                        if meeting in cr0_failed:
                            unfinished.append(meeting)  # CR-0 이 실패를 기록했다
                        elif not_ok:
                            r = task_results.get(not_ok, {})
                            state.fail_cr_task(meeting, int(not_ok[-1]),
                                               f"{not_ok} {r.get('status')}: {r.get('error', '')}")
                            unfinished.append(meeting)
                        elif state.is_cr_task_completed(meeting, 1) and state.is_cr_task_completed(meeting, 2):
                            ready.append(meeting)
                        else:
                            state.fail_cr_task(meeting, 1, "CR-1·CR-2 완료 기록이 이 회의의 수집 시각보다 앞선다")
                            unfinished.append(meeting)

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
                    overall_status = "SUCCESS"
                    for r in task_results.values():
                        if _failed(r):
                            overall_status = "FAILED"
                            break
                        if r["status"] == "PARTIAL":
                            overall_status = "PARTIAL"
                    # 맡은 회의 중 하나라도 완료로 적히지 않았으면 SUCCESS 로 끝내지 않는다.
                    if overall_status == "SUCCESS" and unfinished:
                        overall_status = "PARTIAL" if len(unfinished) < len(taken) else "FAILED"

                    overall_status = _finalize(run_dir, file_handler, pipeline_start,
                                               task_results, tasks_run, overall_status, target_id,
                                               config, dry_run, complete=(ready, state.complete_cr))
                    # 이력에 FAILED·PARTIAL 을 적고 0 으로 끝나면 상위 프로세스는 성공으로 읽는다.
                    if overall_status != "SUCCESS":
                        sys.exit(1)
    except UpdateInProgress as exc:
        parser.error(str(exc))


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
) -> str:
    """파이프라인 종료: CQ 검증 + 완료 기록 + 로그 저장 + 이력 기록 + 결과 출력.

    complete 는 (완료로 적을 회의 목록, 기록 함수)다. 완료는 그 회의의 사후 CQ 가 예외 없이
    끝나고, 결과가 하나 이상이며 SKIP 을 제외한 FAIL 이 없을 때만 적는다.
    보고서 저장과 검증기 종료도 완료되어야 한다. 검증을 통과한 대상별로 완료를 기록하고,
    이력에 적은 상태를 돌려준다. 호출자는 그 값으로 종료 코드를 정한다.
    """
    try:
        pipeline_end = datetime.now(timezone.utc)
        elapsed = int((pipeline_end - pipeline_start).total_seconds())

        # CQ 사후 검증 (Spec §5.3)
        cq_result_str = "N/A"
        cq_results_list = []
        cq_targets: list[str] = []
        verified: set[str] = set()
        errors: list[str] = []
        if config and tasks_run and not dry_run and status != "CANCELLED":
            cq_targets = [target_id]
            try:
                with Phase11PostValidator(config) as validator:
                    vr = validator.run_all("CR", target_id, tasks_run)
                    print(f"\n{vr.summary()}")
                    cq_results_list = vr.to_list()
                    cq_result_str = summarize_cq(cq_results_list)
                    save_validation_report(
                        run_dir, "CR", target_id, cq_results_list, task_results,
                    )
                if any(row.get("status") != "SKIP" for row in cq_results_list) and not any(
                    not row.get("passed", False) and row.get("status") != "SKIP"
                    for row in cq_results_list
                ):
                    verified.add(target_id)
            except Exception as e:
                # 검증기를 열거나 닫지 못했거나 보고서를 남기지 못했다. 어느 대상도 검증을 마쳤다고 읽지 않는다.
                logger.warning("CQ 사후 검증 실패: %s", e)
                errors.append(str(e))
                verified.clear()
            if errors:
                cq_result_str = "ERROR: " + "; ".join(errors)

        # CQ FAIL 을 실행 상태에도 반영한다. 아래에서 통과한 대상의 완료만 기록하고,
        # 완료된 대상이 하나도 없으면 FAILED 로 낮춘다. SKIP 은 FAIL 로 세지 않는다.
        cq_failed = [str(r.get("cq_id")) for r in cq_results_list
                     if not r.get("passed", False) and r.get("status") != "SKIP"]
        if cq_failed and status == "SUCCESS":
            logger.warning("사후 CQ FAIL %d건: %s", len(cq_failed), ", ".join(cq_failed))
            status = "PARTIAL"

        # 완료 기록: 비어 있지 않은 사후 CQ 를 통과한 대상만 적는다. 나머지는 이번 실행이 내린 in_progress 로 남는다.
        held: list[str] = []
        recorded = 0
        if complete is not None:
            ready, record = complete
            # CR 사후 CQ 는 회의를 가리지 않고 한 번 돈다. 그 한 번이 맡은 회의 전부의 검증이다.
            whole = target_id in verified
            for t in ready:
                if whole or t in verified:
                    record(t)
                    recorded += 1
                else:
                    held.append(t)
            if held:
                logger.warning("사후 CQ 완료 조건을 충족하지 못해 완료로 적지 않은 회의: %s", ", ".join(held))
        unverified = [t for t in cq_targets if t not in verified]
        if held or unverified:
            if complete is not None and complete[0]:
                done_any = recorded > 0
            else:
                done_any = bool(verified)
            if status == "SUCCESS":
                status = "PARTIAL" if done_any else "FAILED"
            elif status == "PARTIAL" and not done_any:
                status = "FAILED"

        _print_metrics(pipeline_start, task_results, status)

        scenario = "auto" if "--auto" in sys.argv else "manual"
        if not dry_run:
            append_history(
                pipeline="CR",
                target_id=target_id,
                duration_seconds=elapsed,
                scenario=scenario,
                tasks_run=tasks_run,
                status=status,
                cq_result=cq_result_str,
                metrics=task_results,
                wg=config.wg_name if config else None,
            )

        return status
    finally:
        if file_handler is not None:
            remove_file_handler(file_handler)


def _print_metrics(
    pipeline_start: datetime,
    task_results: dict,
    status: str,
) -> None:
    """##METRICS## 형식으로 결과 출력. Spec §4.2."""
    pipeline_end = datetime.now(timezone.utc)
    elapsed = (pipeline_end - pipeline_start).total_seconds()

    metrics = {
        "pipeline": "CR",
        "execution_time_sec": round(elapsed, 1),
        "status": status,
        "task_results": task_results,
    }

    print("\n##METRICS## CR_PIPELINE_COMPLETE")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
