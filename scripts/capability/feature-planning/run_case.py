#!/usr/bin/env python3
"""기능 기획의 Step 0~6을 순서대로 실행한다.

각 단계는 별도 프로세스로 실행한다. Step 1의 본문 사전과 Step 2의 조인 목록이
수십 MB까지 커질 수 있으므로, 단계가 끝나면 해당 프로세스의 메모리를 반환한다.
단계 사이의 입력은 저장된 산출물이며, --resume-step으로 지정 단계부터 재개한다.
이 실행기는 순서·재개·종료 코드·소요 시간을 관리하고 검색과 판정은 각 단계에 위임한다.

Step 4는 추가 웹 자료가 필요한 항목을 step4_web_gaps.json에 기록한다.
에이전트가 웹 자료를 수집해 step4_web_intake.json에 저장한 뒤 Step 4를 다시 실행한다.
웹 보강 전에도 나머지 단계는 실행할 수 있으며, 미해결 항목은 결과에 남는다.

## Changelog
- 1.0.0: 단계별 실행·재개·중단, 산출물 검사, 웹 보강 안내와 --close 위임을 제공한다.
- 1.1.0: 케이스 경로를 결정한 방법을 출력한다. 명시한 --case-dir이나 조회 기록의
  경로 선언이 없으면 기존 배치 규칙을 사용했다는 사실을 안내한다.
  첫 실행에서는 경로 선언이 없을 수 있으므로 사용자가 실제 저장 위치를 확인한다.
"""
from __future__ import annotations

__version__ = "1.1.0"

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import planning_common
from planning_common import PROJECT_ROOT, log_dir, log_dir_ro

import synthesize  # noqa: E402  (CASES_ROOT · 스텝 산출물 이름의 단일 출처)

HERE = Path(__file__).resolve().parent
_HOW = {"given": "--case-dir 로 지목", "declared": "회수 기록에 선언된 경로",
        "fallback": "기본 경로 사용 — 일치하는 경로 선언 없음"}
WEB_GAPS = "step4_web_gaps.json"
WEB_INTAKE = "step4_web_intake.json"

# (번호, 표기, 모듈, 산출물, 설명, 케이스 디렉터리 필요).
# 단계 완료 여부는 산출물로 확인한다. Step 5a와 5b는 앞선 검색 결과를 바탕으로
# 원문 근거를 각각 조회하며, 합성 단계가 두 결과를 모두 사용한다.
# 같은 번호를 부여해 --resume-step 5로 두 조회를 함께 다시 실행한다.
STEPS = [
    (0, "0", "feature_resolve.py", synthesize.STEP_FILES["step0"][0], "기능 해석과 WorkItem 연결", False),
    (1, "1", "layer_sweep.py", synthesize.STEP_FILES["step1"][0], "계층별 자료 검색", False),
    (2, "2", "cross_layer_join.py", synthesize.STEP_FILES["step2"][0], "계층 사이의 관계 조회", False),
    (3, "3", "wi_activity.py", synthesize.STEP_FILES["step3"][0], "WI 활동량 집계", False),
    (4, "4", "study_web.py", synthesize.STEP_FILES["step4"][0], "연구 자료 검색과 미확인 항목 정리", False),
    (5, "5a", "bounds_probe.py", synthesize.STEP_FILES["step5"][0], "제약값의 원문 근거 조회", True),
    (5, "5b", "definition_sites.py", synthesize.STEP_FILES["step5b"][0],
     "제어 메시지·정보 요소의 정의 절 조회", True),
    (6, "6", "synthesize.py", None, "케이스 산출물 합성", True),
]
LAST_STEP = STEPS[-1][0]


def _fmt_bytes(n: int) -> str:
    return f"{n:,} B" if n < 1_000_000 else f"{n / 1_048_576:.1f} MiB"


def _argv(step: int, module: str, feature: str, case_id: str, case_dir: Path,
          anchors: list, needs_case_dir: bool) -> list:
    argv = [sys.executable, "-B", str(HERE / module)]
    if step == 0:
        argv += ["--feature", feature, "--case-id", case_id]
        for a in anchors:
            argv += ["--anchor", a]
        return argv
    argv += ["--case-id", case_id]
    if needs_case_dir:
        argv += ["--case-dir", str(case_dir)]
    if step == LAST_STEP and feature:
        argv += ["--feature", feature]
    return argv


def run_step(step: int, label: str, module: str, out_name, desc: str, feature: str,
             case_id: str, case_dir: Path, anchors: list, needs_case_dir: bool) -> dict:
    argv = _argv(step, module, feature, case_id, case_dir, anchors, needs_case_dir)
    print(f"\n=== Step {label} — {desc}\n$ {' '.join(argv)}", flush=True)
    output = log_dir(case_id) / out_name if out_name else None
    def signature(path):
        stat = path.stat()
        return (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns,
                hashlib.sha256(path.read_bytes()).hexdigest())
    before = signature(output) if output is not None and output.is_file() else None
    final_names = (synthesize.SCOPE_NAME, synthesize.PLAN_NAME,
                   synthesize.LEDGER_NAME, synthesize.LOG_NAME) if step == LAST_STEP else ()
    final_before = {name: signature(case_dir / name) if (case_dir / name).is_file() else None
                    for name in final_names}
    t0 = time.time()
    rc = subprocess.call(argv, cwd=str(HERE))
    dt = time.time() - t0
    rec = {"step": step, "label": label, "module": module, "rc": rc, "seconds": round(dt, 1)}
    if out_name:
        p = log_dir(case_id) / out_name
        rec["out"] = str(p)
        rec["bytes"] = p.stat().st_size if p.is_file() else 0
        if rc == 0 and (not p.is_file() or not p.stat().st_size):
            rec["rc"] = 1
            print(f"[FAIL] Step {label} 종료코드는 0인데 산출물 {p} 이 없거나 비었다", flush=True)
        elif rc == 0:
            after = signature(p)
            if before is not None and before == after:
                rec["rc"] = 1
                rec["stale_output"] = True
                print(f"[FAIL] Step {label} 산출물이 이번 실행에서 갱신되지 않았다: {p}", flush=True)
    if step == LAST_STEP and rc == 0:
        missing = [name for name in final_names
                   if not (case_dir / name).is_file() or not (case_dir / name).stat().st_size]
        rec["missing_artifacts"] = missing
        if missing:
            rec["rc"] = 1
            print(f"[FAIL] Step {label} 필수 산출물이 없거나 비었다: {', '.join(missing)}", flush=True)
        elif all(final_before[name] == signature(case_dir / name) for name in final_names):
            rec["rc"] = 1
            rec["stale_output"] = True
            print(f"[FAIL] Step {label} 기존 산출물만 남아 이번 합성 완료를 확인할 수 없다", flush=True)
    print(f"--- Step {label} rc={rec['rc']} {rec['seconds']}s"
          + (f" out={_fmt_bytes(rec['bytes'])}" if out_name else ""), flush=True)
    return rec


def web_gap_notice(case_id: str) -> None:
    d = log_dir_ro(case_id)
    gp, ip = d / WEB_GAPS, d / WEB_INTAKE
    if not gp.is_file():
        return
    gaps = json.loads(gp.read_text(encoding="utf-8"))
    rows = gaps.get("gaps") if isinstance(gaps, dict) else gaps
    open_gaps = [g for g in (rows or []) if str(g.get("status") or "open") == "open"]
    if not open_gaps:
        return
    print(f"\n[NOTE] 웹 자료로 확인할 미해결 항목 {len(open_gaps)}건 — {gp}", flush=True)
    for g in open_gaps[:5]:
        print(f"  · {g.get('gap_id')}: {g.get('what_to_confirm') or g.get('gap')}", flush=True)
    if len(open_gaps) > 5:
        print(f"  · … 외 {len(open_gaps) - 5}건", flush=True)
    print(f"  에이전트 세션에서 웹 자료를 수집해 {ip}에 저장한 뒤 Step 4를 다시 실행합니다."
          f" 추가 자료가 없으면 해당 항목은 본문에 미해결 상태로 남습니다.", flush=True)


def resolve_feature(case_id: str, given: str) -> str:
    if given:
        if not isinstance(given, str) or not given.strip():
            raise ValueError("feature 키워드는 비어 있지 않은 문자열이어야 합니다")
        return given
    p = log_dir_ro(case_id) / synthesize.STEP_FILES["step0"][0]
    if p.is_file():
        saved = json.loads(p.read_text(encoding="utf-8"))
        feature = saved.get("feature_keyword") if isinstance(saved, dict) else None
        if not isinstance(feature, str) or not feature.strip():
            raise ValueError(f"Step 0 로그의 feature_keyword는 비어 있지 않은 문자열이어야 합니다: {p}")
        return feature
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description="feature 기획 파이프라인 Step 0~6")
    ap.add_argument("--feature", default="", help="feature 키워드 (Step 0 부터 돌 때 필수)")
    ap.add_argument("--case-id", default="", help="로그 디렉토리 이름 (기본: feature 키워드)")
    ap.add_argument("--case-dir", default="", help="산출물 디렉토리 (기본: 회수 기록이 그 case-id 를 선언한 케이스 디렉토리)")
    ap.add_argument("--anchor", action="append", default=[], help="Step 0 추가 앵커 (반복 지정)")
    ap.add_argument("--resume-step", type=int, choices=range(LAST_STEP + 1), default=0, help="이 스텝부터 (기본 0)")
    ap.add_argument("--stop-step", type=int, choices=range(LAST_STEP + 1), default=LAST_STEP, help=f"이 스텝까지 (기본 {LAST_STEP})")
    ap.add_argument("--close", action="store_true",
                    help="단계를 실행하지 않고 본문 해시 저장 (synthesize.py --close 위임)")
    ap.add_argument("--evidence-mode", choices=("maintain", "recover"), help="근거 기반 기획 검토 후보 생성")
    ap.add_argument("--evidence-input", type=Path)
    ap.add_argument("--evidence-output", type=Path)
    ap.add_argument("--runner-config", type=Path)
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--agent-timeout", type=int, default=3600)
    ap.add_argument("--evidence-workflow", type=Path, action="append", default=[], help="--close 시 검토 후보 결속")
    args = ap.parse_args()

    if args.evidence_mode:
        if (args.close or args.evidence_workflow or args.feature or args.case_id or args.case_dir
                or args.anchor or args.resume_step != 0 or args.stop_step != LAST_STEP
                or not args.evidence_input or not args.evidence_output):
            ap.error("evidence mode needs input/output and is separate from retrieval/close options")
        sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/bootstrap"))
        from run_evidence_workflow import main as run_evidence
        command = ["--mode", args.evidence_mode, "--input", str(args.evidence_input),
                   "--output", str(args.evidence_output), "--timeout", str(args.agent_timeout)]
        if args.runner_config:
            command += ["--runner-config", str(args.runner_config)]
        if args.max_calls is not None:
            command += ["--max-calls", str(args.max_calls)]
        return run_evidence(command)
    if any((args.evidence_input, args.evidence_output, args.runner_config, args.max_calls is not None)):
        ap.error("evidence arguments require --evidence-mode")
    if args.evidence_workflow and not args.close:
        ap.error("--evidence-workflow requires --close")

    case_id = args.case_id or args.feature
    if not case_id:
        print("[FAIL] --feature 또는 --case-id 중 하나는 있어야 한다")
        return 2
    try:
        planning_common.validate_case_id(case_id)
        if args.case_dir:
            case_dir, how = Path(args.case_dir), "given"
        else:
            case_dir, how = planning_common.case_dir_resolution(case_id)
    except ValueError as exc:
        print(f"[FAIL] {exc}")
        return 2
    if not case_dir.is_absolute():
        case_dir = (PROJECT_ROOT / case_dir).resolve()
    if how == "fallback":
        print(f"[NOTE] 기본 케이스 경로 {case_dir}를 사용합니다. 회수 기록에서 이 case_id를 "
              f"선언한 경로를 찾지 못했습니다. 첫 실행일 수 있습니다. 버전별 하위 디렉토리를 "
              f"사용한다면 실제 케이스 경로를 `--case-dir`로 지정하세요.", flush=True)

    if args.close:
        argv = [sys.executable, "-B", str(HERE / "synthesize.py"), "--case-id", case_id,
                "--case-dir", str(case_dir), "--close"]
        for directory in args.evidence_workflow:
            argv += ["--evidence-workflow", str(directory.resolve())]
        print(f"$ {' '.join(argv)}", flush=True)
        return subprocess.call(argv, cwd=str(HERE))

    if args.resume_step == 0 and not args.feature:
        print("[FAIL] Step 0 부터 돌려면 --feature 가 필요하다 "
              "(이미 Step 0 로그가 있으면 --resume-step 1 이상)")
        return 2
    if args.resume_step > args.stop_step:
        print(f"[FAIL] --resume-step {args.resume_step} > --stop-step {args.stop_step}")
        return 2

    feature = args.feature
    if args.resume_step > 0:
        try:
            saved_feature = resolve_feature(case_id, "")
        except (OSError, ValueError) as exc:
            print(f"[FAIL] Step 0 입력을 읽을 수 없습니다: {exc}")
            return 2
        if not saved_feature:
            print(f"[FAIL] Step 0 로그가 없어 feature 키워드를 모른다 — {log_dir_ro(case_id)}")
            return 2
        if feature and feature != saved_feature:
            print("[FAIL] --feature가 저장된 Step 0 입력과 다르다. 새 입력은 Step 0부터 실행한다")
            return 2
        feature = saved_feature

    print(f"case_id  : {case_id}")
    print(f"feature  : {feature}")
    print(f"log dir  : {log_dir(case_id)}")
    print(f"case dir : {case_dir} ({_HOW[how]})")
    print(f"steps    : {args.resume_step}~{args.stop_step}")

    done = []
    t0 = time.time()
    for step, label, module, out_name, desc, needs_dir in STEPS:
        if step < args.resume_step or step > args.stop_step:
            continue
        rec = run_step(step, label, module, out_name, desc, feature, case_id, case_dir,
                       args.anchor, needs_dir)
        done.append(rec)
        if rec["rc"] != 0:
            print(f"\n[FAIL] Step {step} rc={rec['rc']} — 여기서 멈춘다. "
                  f"수정한 뒤 --resume-step {step}으로 해당 단계부터 재개합니다")
            return rec["rc"]
        if step == 0 and not feature:
            feature = resolve_feature(case_id, "")
        if step == 4:
            web_gap_notice(case_id)

    print(f"\n=== 완료 {round(time.time() - t0, 1)}s")
    for r in done:
        line = f"  Step {r['step']} {r['module']:<22} {r['seconds']:>8.1f}s"
        if "bytes" in r:
            line += f"  {_fmt_bytes(r['bytes'])}"
        print(line)
    if args.stop_step >= LAST_STEP:
        for name in (synthesize.SCOPE_NAME, synthesize.PLAN_NAME,
                     synthesize.LEDGER_NAME, synthesize.LOG_NAME):
            p = case_dir / name
            print(f"  {name:<22} {_fmt_bytes(p.stat().st_size) if p.is_file() else '없음'}")
        print("\n합성 대기 표시를 채운 뒤 `--close`로 본문 SHA-256을 조회 기록에 저장합니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
