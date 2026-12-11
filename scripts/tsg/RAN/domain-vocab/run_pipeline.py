#!/usr/bin/env python3
"""
도메인 매핑 파이프라인 실행기

Usage:
  python run_pipeline.py --wg RAN1           # 01~05 실행
  python run_pipeline.py --wg RAN2           # 01~05 실행
  python run_pipeline.py --wg RAN2 --merge   # 01~05 + 08 통합
  python run_pipeline.py --wg all --merge    # 전 WG + 통합
"""

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = next(_p for _p in Path(__file__).resolve().parents if (_p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

SCRIPT_DIR = Path(__file__).parent
PIPELINE_SCRIPTS = [
    ("01", "01_extract_section_domains.py", "Section 도메인 매핑"),
    ("02", "02_extract_cr_domains.py", "CR 도메인 인덱스"),
    ("03", "03_extract_tr_domains.py", "TR 신규 도메인"),
    ("04", "04_merge_domain_synonyms.py", "사전 통합 병합"),
    ("05", "05_validate_mapping.py", "매핑 검증"),
]
MERGE_SCRIPT = ("08", "08_merge_wg_synonyms.py", "전 WG 통합")


def _run(script: str, wg: str = None) -> bool:
    """스크립트 실행. 성공 시 True."""
    cmd = [sys.executable, str(SCRIPT_DIR / script)]
    if wg:
        cmd += ["--wg", wg]
    result = subprocess.run(cmd, capture_output=False)
    return result.returncode == 0


def _run_wg(wg: str) -> bool:
    """단일 WG 파이프라인 01~05 실행"""
    print(f"\n{'='*60}")
    print(f"  파이프라인 실행: {wg}")
    print(f"{'='*60}")

    for step_id, script, desc in PIPELINE_SCRIPTS:
        print(f"\n--- [{step_id}] {desc} ({wg}) ---")
        if not _run(script, wg):
            print(f"\n❌ [{step_id}] {desc} 실패!")
            return False
    return True


def main():
    parser = argparse.ArgumentParser(description="도메인 매핑 파이프라인 실행기")
    parser.add_argument("--wg", required=True, help="Working Group (RAN1, RAN2, ... 또는 all)")
    parser.add_argument("--merge", action="store_true", help="08 전 WG 통합까지 실행")
    args = parser.parse_args()

    wg = args.wg.upper()

    if wg == "ALL":
        wgs = ["RAN1"]
        for wg_dir in sorted(axis.tree_path("ontology_config", tsg="RAN").iterdir()):
            if not wg_dir.is_dir() or not wg_dir.name.startswith("RAN"):
                continue
            if (wg_dir / "domain_keywords.json").exists() and wg_dir.name not in wgs:
                wgs.append(wg_dir.name)

        print(f"전 WG 파이프라인: {', '.join(wgs)}")
        for w in wgs:
            if not _run_wg(w):
                sys.exit(1)
    else:
        if not _run_wg(wg):
            sys.exit(1)

    if args.merge:
        step_id, script, desc = MERGE_SCRIPT
        print(f"\n--- [{step_id}] {desc} ---")
        if not _run(script):
            print(f"\n❌ [{step_id}] {desc} 실패!")
            sys.exit(1)

    print(f"\n{'='*60}")
    print("  ✅ 파이프라인 완료!")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
