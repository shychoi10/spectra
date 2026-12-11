#!/usr/bin/env python3
"""check_derived_slot_accountability.py — derived 산출물의 출처 조건 검사.

`source` 는 배포 원본 바이트를 보존하고 `derived` 는 프로젝트에서 생성한 산출물을 저장한다.
`check_source_slot_purity.py` 는 일부 source 가공본 후보를 찾는다. 모든 쓰기의
무해성이나 원본성을 보증하는 검사는 아니다.
이 검사는 `derived` 최상위 이름에 대해 **이름 대응 또는 선언된 입력의 존재**를 확인한다.

출처 조건은 다음 두 가지다.

1. **이름 대응** — 같은 상위 디렉터리의 `source` 슬롯에 같은 최상위 이름이 있다.
2. **선언된 파생** — 이름 대응이 없는 산출물은 아래 표에 입력을 선언해야 하며,
   해당 입력이 같은 상위 디렉터리의 `source` 에 **실제로 있어야** 한다. 선언에 생성 코드
   경로가 있으면 그 경로도 확인한다. `threads/`·`sig_hashes.json` 을 이렇게 검사한다.

두 조건에 모두 해당하지 않는 이름은 위반이다. 이름·경로 존재만으로 실제 변환 이력,
내용의 일치, 생성 코드의 실행이나 재현 가능성을 증명하지는 않는다.

슬롯 또는 검사한 이름의 총수가 0이면 시험용 최소값이 0 이하라도 실패한다.
최소 슬롯 수는 전체 대상에 적용되며, 모든 파티션의 내용이나 입력 가독성을 보증하지 않는다.

Usage:
    python3 scripts/common/data-integrity/check_derived_slot_accountability.py [--json]
    # 시험용: SPECTRA_CORPUS_ROOT / SPECTRA_DERIVED_MIN_SLOTS 로 트리와 최소값을 바꾼다

Exit: 0 = 위반 없음 / 1 = 위반 또는 대상 부족
LLM 호출: 없음
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402
#: 순회 시작 경로. 바로 아래 계층은 파티션이며, 저장 루트 `data/corpus` 와 구분한다.
#: 선언은 `axis.TREE_LAYOUT` 한 곳에만 있고 여기서 다시 적지 않는다.
CORPUS = Path(os.environ.get("SPECTRA_CORPUS_ROOT",
                            axis.tree_root("corpus", root=PROJECT_ROOT)))

# 최소 슬롯 수의 기본값. 현재 슬롯 수의 측정값이나 파티션별 완전성 판정은 아니다.
MIN_SLOTS = int(os.environ.get("SPECTRA_DERIVED_MIN_SLOTS", "19"))

# 이름 짝이 없는 산출물의 출처 선언.
#   from     — 형제 `source` 안에 실재해야 하는 입력 이름들
#   producer — 생성기 경로. 저장소 밖(수집 서브시스템 상류)이면 None 으로 두고 사유를 적는다.
DECLARED: dict[str, dict] = {
    "threads": {
        "from": ["messages", "archives.jsonl"],
        "producer": "scripts/common/corpus-collection/src/scripts/emails/08_build_threads.py",
        "note": "메시지 본문과 아카이브 색인을 스레드로 묶은 것",
    },
    "sig_hashes.json": {
        "from": ["attachments"],
        "producer": None,
        "note": "첨부 이미지의 MD5 목록(서명·로고 걸러내기용). "
                "계산은 수집 서브시스템 상류에서 일어나고 리포 안에 생산자가 없다.",
    },
}


def slots(root: Path) -> list[Path]:
    """`derived` 디렉토리 전량."""
    if not root.is_dir():
        return []
    def fail(error):
        raise error
    found = []
    for directory, dirs, _files in os.walk(root, onerror=fail):
        dirs.sort()
        path = Path(directory)
        if path.name == "derived" and len(path.relative_to(root).parts) >= 3:
            found.append(path)
    return sorted(found)


def audit(root: Path) -> tuple[int, int, list[dict]]:
    """(슬롯 수, 검사한 최상위 이름 수, 위반)"""
    found = slots(root)
    names = 0
    bad: list[dict] = []
    for d in found:
        src = d.parent / "source"
        paired = {p.name for p in src.iterdir() if p.exists()} if src.is_dir() else set()
        for entry in sorted(d.iterdir()):
            names += 1
            if entry.name in paired:
                continue
            decl = DECLARED.get(entry.name)
            if decl is None:
                bad.append({"경로": str(entry), "사유": "이름 짝도 없고 선언도 없다"})
                continue
            missing = [i for i in decl["from"] if not (src / i).exists()]
            if missing:
                bad.append({"경로": str(entry),
                            "사유": f"선언된 입력이 source 에 없다: {', '.join(missing)}"})
                continue
            prod = decl.get("producer")
            if prod and not (PROJECT_ROOT / prod).is_file():
                bad.append({"경로": str(entry),
                            "사유": f"선언된 생산자가 없다: {prod}"})
    return len(found), names, bad


def main() -> int:
    ap = argparse.ArgumentParser(description="derived 슬롯 이름·선언 입력 조건 검사")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        n_slots, n_names, bad = audit(CORPUS)
    except OSError as exc:
        n_slots, n_names = 0, 0
        bad = [{"경로": str(CORPUS), "사유": f"출처 조건을 끝까지 읽지 못했다: {exc}"}]
    thin = n_slots == 0 or n_names == 0 or n_slots < MIN_SLOTS
    report = {"슬롯": n_slots, "최소슬롯": MIN_SLOTS, "대상부족": thin,
              "훑은_최상위_이름": n_names, "위반": len(bad), "목록": bad}

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[derived 슬롯 출처] 슬롯 {n_slots}개 · 최상위 이름 {n_names:,}건")
        if n_slots == 0:
            print("  🔴 검사할 derived 슬롯이 없다")
        elif n_names == 0:
            print("  🔴 derived 슬롯에 검사할 최상위 이름이 없다")
        elif thin:
            print(f"  🔴 슬롯이 {MIN_SLOTS}개에 못 미친다 — 최소 대상 조건 미충족")
        for h in bad[:20]:
            print(f"  🔴 {h['경로']} — {h['사유']}")
        if len(bad) > 20:
            print(f"  … 외 {len(bad) - 20}건")
        if not bad and not thin:
            print(f"  ✅ 이름 짝·선언 입력 조건 위반 없음 (선언 {len(DECLARED)}종)")

    return 1 if (bad or thin) else 0


if __name__ == "__main__":
    sys.exit(main())
