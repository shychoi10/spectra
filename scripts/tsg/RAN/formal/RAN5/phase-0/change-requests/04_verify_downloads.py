#!/usr/bin/env python3
"""RAN5 CR TSG TDoc 다운로드 파일 존재 검증 진입점.

Spec: docs/tsg/build/phase-0/step_2_change_requests.md.
Ontology: CR 목록의 TSG TDoc와 Release별 원문 경로.
Cycle: CR 목록 → 다운로드 → 파일 존재 검증.
배경: WG별 명령을 유지하고 공용 구현에 파티션을 명시한다.
사용: python3 scripts/tsg/RAN/formal/RAN5/phase-0/change-requests/04_verify_downloads.py
LLM 호출: 없음. 동작은 공용 cr_download_lists.py의 verify 계약을 따른다.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(ROOT / "scripts/common/common"))
import axis  # noqa: E402
sys.path.insert(0, str(axis.tree_path("scripts", tsg="RAN", wg="common", phase=0)))
from cr_download_lists import main as shared_main  # noqa: E402


def main():
    return shared_main(action="verify", wg="RAN5")


if __name__ == "__main__":
    raise SystemExit(main())
