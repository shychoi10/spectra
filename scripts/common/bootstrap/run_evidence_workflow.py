#!/usr/bin/env python3
"""Run source-bound maintenance or recovery with the current approved conversation.

Spec: docs/common/process/internal_user_manual.md.
Outputs stay below local logs. Final publication uses the normal artifact audits.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(ROOT / "scripts/common"))
from common.evidence_workflow import engine_for, run_workflow, strict_json


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", required=True, choices=("maintain", "recover"))
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--runner-config", type=Path, help="Opt into automatic dispatch through this approved CLI")
    parser.add_argument("--resume", action="store_true", help="Verify and resume the same current-session workflow")
    parser.add_argument("--response", type=Path, help="First result file for the pending current-session stage; requires --resume")
    parser.add_argument("--timeout", type=int, default=3600, help="Per approved process, seconds")
    parser.add_argument("--max-calls", type=int, help="Explicit physical dispatch ceiling; no automatic retries")
    parser.add_argument("--validate-only", action="store_true", help="Validate input only, no writes or calls")
    args = parser.parse_args(argv)
    try:
        engine_for(args.mode).validate_request(strict_json(args.input.read_bytes()))
        if args.validate_only:
            print("VALID INPUT; no workflow or model call executed")
            return 0
        if not args.output:
            parser.error("execution needs --output")
        if args.response and not args.resume:
            parser.error("--response requires --resume")
        receipt = run_workflow(args.mode, args.input, args.output, args.runner_config,
                               timeout=args.timeout, max_calls=args.max_calls,
                               resume=args.resume, response_path=args.response)
        if receipt["state"] == "awaiting_session_result":
            task = args.output / receipt["pending_task"]
            print("AWAITING SESSION RESULT; no CLI dispatched")
            print("TASK: " + str(task))
            print("Save its response_template with the actual stage result as " + str(task.parent / "submission.json"))
            print("Resume with the same --mode, --input and --output, adding --resume --response <submission.json>")
            return 4
        print("CANDIDATE: " + str(args.output / "candidate.md"))
        print("STATUS: " + str(receipt["review_status"]) + "; independent artifact audit required")
        return 0 if receipt["review_status"] == "ready_for_independent_review" else 3
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print("FAIL: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
