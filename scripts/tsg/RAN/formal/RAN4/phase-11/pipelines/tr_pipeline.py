#!/usr/bin/env python3
"""
Phase-11 TR 파이프라인 CLI. Spec §1, §4 구현.

사용법:
  python -m pipelines.tr_pipeline 38.716-01-01          # 특정 TR
  python -m pipelines.tr_pipeline                       # TR-0 은 상태 파일의 TR, TR-1 은 TR 입력 폴더의 TR 전체
  python -m pipelines.tr_pipeline 38.716-01-01 --task 0 # Task 단독 (TR-0 수집)
  python -m pipelines.tr_pipeline 38.716-01-01 --task 2 # Task 단독 (TR-2)
  python -m pipelines.tr_pipeline --auto                # 변경 감지 자동 실행
  python -m pipelines.tr_pipeline --auto --dry-run      # 변경 감지만
  python -m pipelines.tr_pipeline --dry-run             # 검증 모드
  python -m pipelines.tr_pipeline --validate-only       # V-1~V-7만 실행
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN4" / "phase-11"))

from core.config_ext import load_phase11_config  # noqa: E402
from core.state_ext import load_phase11_state  # noqa: E402
from core.logging_ext import (  # noqa: E402
    make_run_dir, setup_file_logging, save_validation_report, summarize_cq,
    append_history, remove_file_handler,
)
from validation.pre_check import run_pre_checks  # noqa: E402
from validation.post_validate import Phase11PostValidator  # noqa: E402
from tasks.tr_collect import run_tr_collect  # noqa: E402
from tasks.tr_kg import run_tr_kg  # noqa: E402
from tasks.tr_vdb import run_tr_vdb  # noqa: E402

from common.update_finalization import finalize_pipeline  # noqa: E402
from common.update_runtime import (  # noqa: E402
    update_execution_lock, UpdateInProgress,
)

logger = logging.getLogger(__name__)


def _get_all_tr_numbers(config) -> list[str]:
    """TR 입력 디렉토리에서 모든 TR 번호 추출."""
    trs = []
    if config.tr_docx_input_dir.exists():
        for d in sorted(config.tr_docx_input_dir.iterdir()):
            if d.is_dir() and not d.name.startswith("."):
                trs.append(d.name)
    return trs


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Phase-11 TR Pipeline: TR 수집 + KG + VDB 반영",
    )
    parser.add_argument(
        "trs",
        nargs="*",
        help="대상 TR 번호 (예: 38.716-01-01). 생략 시 TR-0 은 상태 파일에 등록된 TR, TR-1 과 --task 2 는 TR 입력 폴더의 TR 전체",
    )
    parser.add_argument(
        "--task",
        type=int,
        choices=[0, 1, 2],
        help="Task 단독 실행 (0=TR-0 수집, 1=TR-1 KG, 2=TR-2 VDB)",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="자동 감지 모드: FTP 스캔 → 변경/신규 TR 자동 실행",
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


def main():
    parser = build_parser()
    args = parser.parse_args()
    from common.update_runtime import validate_auto_arguments
    validate_auto_arguments(parser, args, args.trs)

    config_path = Path(args.config) if args.config else None
    if config_path and not config_path.is_absolute():
        config_path = PROJECT_ROOT / config_path
    config = load_phase11_config(config_path)
    try:
        with update_execution_lock(PROJECT_ROOT, config.wg_name):
            state = load_phase11_state(config.state_file)

            targets = args.trs or None
            task_num = args.task
            dry_run = args.dry_run

            if args.auto:
                task_num = None

            # === 사전 검증 ===
            report = run_pre_checks(
                config=config,
                state=state,
                pipeline="tr",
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
                run_dir = make_run_dir("TR", target_id, wg=config.wg_name)
                file_handler = setup_file_logging(run_dir)

            # === 파이프라인 실행 ===
            pipeline_start = datetime.now(timezone.utc)
            task_results = {}
            tasks_run = []

            _finalized = False
            # 전체 실행이 맡은 대상과 그중 완료로 적지 못한 대상. 종료 코드가 상태 기록과 어긋나지 않게 한다.
            taken: list[str] = []
            unfinished: list[str] = []
            # 완료로 적을 TR. 사후 CQ 를 마친 뒤 _finalize 가 적는다.
            ready: list[str] = []

            try:
                # --auto 모드: FTP 스캔으로 변경/신규 TR 감지
                if args.auto:
                    logger.info("--auto 모드: FTP 스캔으로 변경/신규 TR 감지")
                    all_trs = _get_all_tr_numbers(config) or None
                    tr0_result = run_tr_collect(
                        config, state, targets=all_trs, dry_run=args.dry_run,
                    )
                    task_results["TR-0"] = tr0_result
                    tasks_run.append("TR-0")

                    if _failed(tr0_result):
                        print("\nTask TR-0 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                    # Spec §2.4 D-TR-4: 신규 TR 경고
                    new_trs = tr0_result.get("new_trs", [])
                    for nt in new_trs:
                        if not nt.get("impact_csv_exists"):
                            print(f"\n⚠ 신규 TR 감지: {nt['tr_number']} (v{nt['version']})")
                            print("  TRImpact CSV 갱신 후 TR-1 실행 필요.")
                            if not args.dry_run:
                                confirm = input("  계속 진행? (y/N): ").strip().lower()
                                if confirm != "y":
                                    logger.info("운영자가 진행을 취소함")
                                    _finalized = True
                                    _finalize(run_dir, file_handler, pipeline_start,
                                              task_results, tasks_run, "CANCELLED", target_id,
                                              config, dry_run)
                                    return

                    collected = tr0_result.get("collected", [])
                    if not collected:
                        message = ("수집 범위가 비어 검사한 TR가 없습니다. 대상 설정을 확인하세요."
                                   if tr0_result.get("total_scanned") == 0
                                   else "수집 범위의 TR 판본을 확인했고 변경이 없습니다.")
                        logger.info(message)
                        print("\n" + message)
                        _finalized = True
                        if _finalize(run_dir, file_handler, pipeline_start,
                                     task_results, tasks_run, "SUCCESS", "ALL",
                                     config, dry_run, no_changes=True) != "SUCCESS":
                            sys.exit(1)
                        return

                    targets = [c["spec"] for c in collected if not c.get("dry_run")]
                    target_id = targets[0] if len(targets) == 1 else "ALL"
                    if args.dry_run:
                        _finalized = True
                        final = _finalize(run_dir, file_handler, pipeline_start,
                                          task_results, tasks_run, tr0_result["status"], target_id,
                                          config, dry_run)
                        if final != "SUCCESS":
                            sys.exit(1)
                        return

                # Task TR-0: 수집 (--auto가 아닌 경우)
                elif task_num is None or task_num == 0:
                    tr0_result = run_tr_collect(
                        config, state, targets=targets, dry_run=args.dry_run,
                    )
                    task_results["TR-0"] = tr0_result
                    tasks_run.append("TR-0")

                    if _failed(tr0_result):
                        print("\nTask TR-0 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                    if task_num == 0:
                        _finalized = True
                        final = _finalize(run_dir, file_handler, pipeline_start,
                                          task_results, tasks_run, tr0_result["status"], target_id,
                                          config, dry_run)
                        if final != "SUCCESS":
                            sys.exit(1)
                        return

                # Task TR-1: KG 반영
                if task_num is None or task_num == 1:
                    tr1_result = run_tr_kg(config, state, targets, dry_run=args.dry_run)
                    task_results["TR-1"] = tr1_result
                    tasks_run.append("TR-1")

                    if not args.dry_run:
                        _record_unfinished(state.fail_tr_task, 1, tr1_result)
                        for tr in _done_this_run(tr1_result):
                            state.reopen_tr(tr)

                    if _failed(tr1_result):
                        print("\nTask TR-1 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                # 전체 실행에서 TR-2 는 TR-1 이 이번에 반영한 TR 만 이어받는다.
                # TR-2 의 선행 확인(tasks_completed)은 앞선 실행이 남긴 표시도 참으로 읽으므로,
                # 그대로 두면 이번 TR-1 이 실패하거나 건너뛴 TR 도 다시 임베딩한다.
                stage_targets = targets
                no_tr1_output = False
                if task_num is None:
                    stage_targets = _done_this_run(task_results.get("TR-1"))
                    no_tr1_output = not stage_targets

                # Task TR-2: VDB 반영
                if task_num is None or task_num == 2:
                    if no_tr1_output:
                        tr2_result = {"status": "SKIPPED",
                                      "reason": "TR-1 이 이번 실행에서 반영한 TR 이 없다"}
                    else:
                        tr2_result = run_tr_vdb(config, state, stage_targets, dry_run=args.dry_run)
                    task_results["TR-2"] = tr2_result
                    tasks_run.append("TR-2")

                    if not args.dry_run and not no_tr1_output:
                        _record_unfinished(state.fail_tr_task, 2, tr2_result,
                                           scope=stage_targets if task_num is None else None,
                                           done=_done_tr2(tr2_result))

                    if _failed(tr2_result):
                        print("\nTask TR-2 실패 — 파이프라인 중단.")
                        _finalized = True
                        _finalize(run_dir, file_handler, pipeline_start,
                                  task_results, tasks_run, "FAILED", target_id,
                                  config, dry_run)
                        sys.exit(1)

                # === 상태 갱신 ===
                # 완료는 이번 실행의 결과로만 판정한다. tasks_completed 는 앞선 실행의 표시가 지워지지 않고
                # 쌓이는 이력이라, 그것을 읽으면 이번 실행의 실패가 지난 성공에 가려진다.
                # 완료 조건: TR-1(KG)과 TR-2(VDB)가 이번 실행에서 그 TR 을 실패 없이 처리할 것.
                if not args.dry_run and task_num is None:
                    tr2_done = _done_tr2(task_results.get("TR-2"))
                    taken = list(stage_targets)
                    for tr in stage_targets:
                        if tr in tr2_done:
                            ready.append(tr)
                        else:
                            unfinished.append(tr)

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
                    # 맡은 TR 중 하나라도 완료로 적히지 않았으면 SUCCESS 로 끝내지 않는다. 앞 단계가 넘긴
                    # TR 를 다음 단계가 실패 목록에 올리지 않고 건너뛰면 task 결과만으로는 드러나지 않는다.
                    if overall_status == "SUCCESS" and unfinished:
                        overall_status = "PARTIAL" if len(unfinished) < len(taken) else "FAILED"

                    overall_status = _finalize(run_dir, file_handler, pipeline_start,
                                               task_results, tasks_run, overall_status, target_id,
                                               config, dry_run, complete=(ready, state.complete_tr))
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
    """이번 실행에서 그 task 가 실패 없이 처리한 TR. 건너뛴 TR 과 실패한 TR 은 빠진다."""
    if _failed(result):
        return []
    failed = set(result.get("failed_trs") or [])
    return [t for t in result.get("processed_trs") or [] if t not in failed]


def _done_tr2(result: dict | None) -> set[str]:
    """TR-2 가 이번 실행에서 끝낸 TR."""
    return set(_done_this_run(result))


def _record_unfinished(fail, task_no: int, result: dict, scope=None, done=None) -> None:
    """그 task 가 이번 실행에서 맡았으나 끝내지 못한 TR 을 상태 기록에 실패로 남긴다.

    맡은 것 = 처리·실패 목록에 오른 TR, 그리고 전체 실행이면 앞 단계가 넘겨준 TR 전부.
    단독 실행에서 건너뛴 TR 은 맡은 것이 아니다. 디렉토리나 파싱 결과가 없어 TR-1 이 건너뛴
    TR 은 애초에 넘겨지지 않는다.
    """
    if done is None:
        done = set(_done_this_run(result))
    attempted = (list(scope or []) + list(result.get("processed_trs") or [])
                 + list(result.get("failed_trs") or []))
    reason = result.get("reason") or f"TR-{task_no} {result.get('status')}"
    for tr in dict.fromkeys(attempted):
        if tr not in done:
            fail(tr, task_no, reason)


def _overall_status(task_results: dict) -> str:
    """task 결과를 실행 전체의 상태 하나로 접는다.

    상태 칸만 읽지 않고 TR 단위 실패 목록도 읽는다. 할 일이 없어 건너뛴 것(NO_DATA · SKIPPED)은
    실패가 아니고, 약속한 값 밖의 상태는 실패로 읽는다.
    """
    overall = "SUCCESS"
    for r in task_results.values():
        failed = r.get("failed_trs") or []
        if _failed(r) or (failed and not _done_this_run(r)):
            return "FAILED"
        if r.get("status") == "PARTIAL" or failed:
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
        for key in ("processed_trs", "collected"):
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
        pipeline="TR",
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
        "pipeline": "TR",
        "execution_time_sec": round(elapsed, 1),
        "status": status,
        "task_results": task_results,
    }

    print("\n##METRICS## TR_PIPELINE_COMPLETE")
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
