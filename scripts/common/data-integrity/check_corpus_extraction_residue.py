#!/usr/bin/env python3
"""check_corpus_extraction_residue.py — derived 슬롯에 남은 비문서 추출 잔재 검출.

판정
----
아카이브에 문서와 함께 OS·워드 부속 파일이 들어올 수 있다. 이 검사는 내용을
열어 판별하지 않고 `os_residue.py` 의 이름 규칙을 공유한다. 예를 들어 `._`·`~$`
접두와 `.DS_Store`·`Thumbs.db`·`desktop.ini` 를 잔재 후보로 센다.
실제 문서 내용·원본성이나 추출 이력은 확인하지 않는다.

무엇을 세는가
-------------
코퍼스 아래 경로에 `derived` 세그먼트가 있는 폴더의 이름 규칙상 잔재.
`__MACOSX` 디렉토리는 전체를 한 건으로 기록하고 하위를 탐색하지 않는다.
다른 하위 폴더는 계속 훑으며, 이 검사는 읽기만 하고 제거하지 않는다.

성공 기준
---------
derived 슬롯 잔재 0 → exit 0. 1건이라도 → exit 1.
코퍼스를 하나도 훑지 못했으면(경로 오타·트리 이동) 0 이 아니라 실패다 —
"위반 0" 과 "대상 0" 은 리포트에서 같아 보인다.

사용:
    python3 scripts/common/data-integrity/check_corpus_extraction_residue.py
    python3 ... --list      # 검출 항목 전부 출력
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
#: 탐색 시작 경로. 바로 아래 디렉터리가 파티션이며 저장 경로 `data/corpus`와 구분된다.
#: 경로 선언은 `axis.TREE_LAYOUT`을 참조하며 여기서 중복 정의하지 않는다.
CORPUS = axis.tree_root("corpus", root=PROJECT_ROOT)

# 파일명 규칙으로 추출 잔재 후보를 분류한다. 대규모 코퍼스에서 실행할 수 있도록
# 파일 내용을 읽지 않고 판정한다. 추출 시 정리 과정과 같은 `os_residue` 모듈의
# 이름 규칙과 분류 함수를 사용하여, 정리와 검사 사이의 판정 불일치를 방지한다.
# 관련 설명은 `scripts/common/common/os_residue.py`를 참조한다.
import os_residue  # noqa: E402

RESIDUE_DIRS = {os_residue.FORK_DIR}
classify = os_residue.classify


def scan() -> tuple[list[tuple[str, str]], int]:
    """(잔재 목록, 훑은 derived 폴더 수)."""
    found: list[tuple[str, str]] = []
    walked = 0
    def walk_error(error: OSError) -> None:
        raise error
    for dirpath, dirnames, filenames in os.walk(CORPUS, onerror=walk_error):
        p = Path(dirpath)
        if "derived" not in p.relative_to(CORPUS).parts:
            continue
        walked += 1
        for d in dirnames:
            if d in RESIDUE_DIRS:
                found.append((str((p / d).relative_to(PROJECT_ROOT)), f"{d}/"))
        dirnames[:] = sorted(d for d in dirnames if d not in RESIDUE_DIRS)
        for f in sorted(filenames):
            kind = classify(f)
            if kind:
                found.append((str((p / f).relative_to(PROJECT_ROOT)), kind))
    return found, walked


def main() -> int:
    ap = argparse.ArgumentParser(description="derived 슬롯 추출 잔재 검출")
    ap.add_argument("--list", action="store_true", help="검출 항목 전부 출력")
    args = ap.parse_args()
    try:
        return _run(args)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"[FAIL] 추출 잔재 입력·순회 오류: {error}")
        return 1


def _run(args: argparse.Namespace) -> int:

    if not CORPUS.is_dir():
        print(f"[FAIL] 코퍼스 경로 없음: {CORPUS}")
        return 1

    found, walked = scan()

    if walked == 0:
        print(f"[FAIL] derived 슬롯을 하나도 훑지 못했다 ({CORPUS}).")
        print("       잔재 0 이 아니라 검사 대상 0 이다 — 게이트가 공허하게 통과할 뻔했다.")
        return 1

    print(f"훑은 derived 폴더: {walked:,}")
    if not found:
        print("[PASS] 추출 잔재 0")
        return 0

    kinds: dict[str, int] = {}
    for _, k in found:
        kinds[k] = kinds.get(k, 0) + 1
    print(f"[FAIL] 추출 잔재 {len(found)}건")
    for k, v in sorted(kinds.items(), key=lambda kv: -kv[1]):
        print(f"    {k:16s} {v:5d}")
    shown = found if args.list else found[:20]
    for path, k in shown:
        print(f"      {k:16s} {path}")
    if not args.list and len(found) > len(shown):
        print(f"      … 외 {len(found) - len(shown)}건 (--list 로 전부)")
    print("\n  이름 규칙에 해당하는 잔재가 남았다. 해당 파티션의 추출 후 cleanup 과정과")
    print("  os_residue.purge() 호출·제거 실패를 확인한다. 이 검사는 원인을 확정하지 않는다.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
