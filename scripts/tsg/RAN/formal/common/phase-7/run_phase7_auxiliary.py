#!/usr/bin/env python3
"""Phase-7 보조 파이프라인 — P1.2 파생 본문과 보조 컬렉션을 갱신한다.

본 스크립트는 Phase-7 메인 chunker(`scripts/tsg/RAN/formal/RAN{N}/phase-7/ts-parser/01_parse_ts_sections.py`)
적재 후 WG별 P1.2·ASN.1·IE description·Capability 단계를 실행한다.
각 단계의 대상은 docs/tsg/build/standards/extraction_policy.md에 정의되어 있다.

실행 시점:
  - Phase-7 신규 적재 후 (각 WG)
  - Phase-11 incremental update에서 TS docx 변경 감지 후 (해당 WG)

호출 예:
    python3 run_phase7_auxiliary.py --wg RAN2 --apply
    python3 run_phase7_auxiliary.py --wg RAN3 --apply --asn1-only

WG별 적용 패턴:
  - RAN2: ASN.1 (38.331/38.355) + IE descriptions (38.331) + Capability (38.306)
  - RAN3: P1.2 파생 본문 + ASN.1 (38.413/38.423/38.473/38.463)
  - RAN5: P1.2 파생 본문 + IE descriptions (38.523-1/3)
  - RAN1/4: 적용 없음 (PHY/RF — ASN.1 부재, IE descriptions 패턴 부재)

근거: docs/tsg/build/standards/extraction_policy.md §1.3 (별도 컬렉션 적재)
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
SCRIPT_DIR = Path(__file__).resolve().parent

# WG별 적용 단계 정의 (extraction_policy.md §5)
# (script_name, supported_wg) — 모두 --wg 인자 지원하는 WG-aware 버전 사용
AUX_STEPS = [
    ("apply_p1_to_wg.py:p12", {"RAN3", "RAN5"}),  # TS 갱신 후 파생 본문을 재생성·대조한다.
    ("apply_p1_to_wg.py", {"RAN2", "RAN3"}),  # ASN.1 IE 본문 (P7-V13). docx 추출 + 별도 컬렉션 적재
    ("p1_1b_extract_ie_descriptions.py", {"RAN2", "RAN5"}),  # IE descriptions 별도 컬렉션 (P7-V14)
    ("p1_1c_extract_capability_rows.py", {"RAN2"}),  # Capability 행 단위 별도 컬렉션 (P7-V15)
]


def run_step(script: str, wg: str, apply: bool, *, targets: list[str] | None = None) -> int:
    """단일 보조 스크립트 실행. 각 스크립트의 dry-run / apply 인자 차이 흡수."""
    p12 = script.endswith(":p12")
    script = script.removesuffix(":p12")
    cmd = [sys.executable, str(SCRIPT_DIR / script), "--wg", wg]
    if p12:
        cmd += ["--preserve-base", "--skip-p11"]
        for spec in targets or []:
            cmd += ["--spec", spec]
        if not apply:
            cmd.append("--dry-run")
    # apply_p1_to_wg.py: --dry-run flag (default = apply)
    # p1_1b/c: --apply flag (default = dry-run)
    elif script == "apply_p1_to_wg.py":
        # ASN.1 단계는 P1.2와 독립 실행한다. P1.2는 위 분기에서 기본 청크를
        # 보존하는 방식으로 생성하고, RAN2는 P1.2 컬렉션을 사용하지 않는다.
        cmd += ["--skip-p12", "--skip-reindex"]
        if not apply:
            cmd.append("--dry-run")
    else:
        if apply:
            cmd.append("--apply")
    print(f"\n{'=' * 70}")
    print(f"  실행: {' '.join(cmd[1:])}")
    print(f"{'=' * 70}")
    result = subprocess.run(cmd, cwd=PROJECT_ROOT)
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--wg", required=True, choices=["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"])
    parser.add_argument("--apply", action="store_true", help="실제 적재 (없으면 dry-run)")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--asn1-only", action="store_true", help="ASN.1만 실행")
    selection.add_argument("--descriptions-only", action="store_true", help="IE descriptions만 실행")
    selection.add_argument("--capabilities-only", action="store_true", help="Capabilities만 실행")
    parser.add_argument("--spec", action="append", help="P1.2 파생본의 갱신 대상 TS(반복 가능)")
    args = parser.parse_args()
    if args.spec and any(not re.fullmatch(r"\d{2}\.\d+(?:-\d+)?", spec) for spec in args.spec):
        parser.error("--spec에는 TS 규격 번호를 입력합니다")

    # 단계 필터 (apply_p1_to_wg.py = ASN.1 단계, descriptions/capability는 키워드로 식별)
    selected_steps = []
    for script, supported_wg in AUX_STEPS:
        if args.wg not in supported_wg:
            print(f"  skip: {script} ({args.wg} 적용 대상 아님)")
            continue
        is_p12 = script.endswith(":p12")
        is_asn1 = script == "apply_p1_to_wg.py"
        is_desc = "descriptions" in script
        is_cap = "capability" in script
        if is_p12 and (args.asn1_only or args.descriptions_only or args.capabilities_only):
            continue
        if args.asn1_only and not is_asn1:
            continue
        if args.descriptions_only and not is_desc:
            continue
        if args.capabilities_only and not is_cap:
            continue
        selected_steps.append(script)

    if not selected_steps:
        print(f"  {args.wg} 에 적용 가능한 보조 단계 없음.")
        return 0

    print(f"\nPhase-7 보조 파이프라인 — WG={args.wg}")
    print(f"실행 대상 ({len(selected_steps)}건): {', '.join(selected_steps)}")

    failed = []
    for script in selected_steps:
        rc = (run_step(script, args.wg, args.apply, targets=args.spec)
              if script.endswith(":p12") else run_step(script, args.wg, args.apply))
        if rc != 0:
            failed.append(script)

    print(f"\n{'=' * 70}")
    print(f"  종합")
    print(f"{'=' * 70}")
    print(f"  성공: {len(selected_steps) - len(failed)} / 실패: {len(failed)}")
    if failed:
        print(f"  실패 단계: {', '.join(failed)}")
        return 1

    print(f"\n💡 다음 단계 (선택):")
    print(f"  python3 scripts/common/validation/audit_extraction_completeness.py --wg {args.wg} --all-collections")
    return 0


if __name__ == "__main__":
    sys.exit(main())
