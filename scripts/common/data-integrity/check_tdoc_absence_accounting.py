#!/usr/bin/env python3
"""입력 목록·파싱 결과의 대조에서 빠지는 TDoc을 조건별로 집계한다.

입력 워크북을 기준으로 하는 게이트 51과 파싱 결과를 기준으로 하는 게이트 55는
각 기준 집합에 포함된 식별자를 검사한다. 이 검사는 다음 두 방향을 추가로 대조한다.

(a) derived에 문서 폴더가 있으나 해당 WG의 입력 워크북 전체에서 찾지 못한 번호.
    같은 회의 폴더의 번호가 목록과 하나도 겹치지 않으면 no_list, 일부만 빠지면
    unlisted로 분류한다. no_list만으로 그 회의 목록의 미수집을 확정하지 않는다.
(b) KG에 있으나 파싱 결과에 없는 번호. derived 문서 폴더가 있으면 parse_gap,
    폴더가 없지만 입력 목록에 있으면 no_physical, 양쪽 모두 없으면 phantom이다.
    이 분류는 현재 로컬 입력의 상태이며, 공식 서버의 업로드 여부를 증명하지 않는다.

워크북은 게이트 51의 읽기 함수, KG·파싱 결과는 게이트 55의 읽기 함수를 재사용한다.
회의 이름의 bis·전자회의·도시 접미사 차이와 무관하게, 같은 WG 안의 TDoc 번호 집합을
비교한다. 번호는 앞뒤 공백을 제거하고 대문자로 변환한다. 회의 이름은 결과 위치와
분류에 사용하며 회의 간 문서 이동 자체를 검증하지는 않는다.

baseline은 알려진 부재의 건수가 아닌 식별자 집합을 저장한다. 측정 집합에 추가되거나
사라진 항목이 있으면 종료 코드 1을 반환한다. 읽기 실패나 전체 검사 대상 0건도 실패다.
전체 워크북의 시트·derived 폴더·KG·파싱 결과를 읽으므로 입력 규모에 따라 시간이 걸린다.

사용:
    python3 check_tdoc_absence_accounting.py
    python3 check_tdoc_absence_accounting.py --freeze  # 현재 측정값을 검토한 뒤 저장
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

PROJECT_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / ".git").exists()
)

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import axis  # noqa: E402
import check_kg_parsed_tdoc_parity as parity  # noqa: E402
import check_tdoc_input_coverage as coverage  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

#: 이 게이트가 판정하는 TSG. **사유**: Phase 산출이 아직 RAN 에만 놓여 있다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))

BASELINE = (
    PROJECT_ROOT / "docs" / "common" / "baselines" / "tdoc_absence_accounting_baseline.json"
)

CLASSES = ("no_list", "unlisted", "phantom", "no_physical", "parse_gap")
LABEL = {
    "no_list": "문서 폴더에 있으나 해당 회의 폴더의 번호가 WG 입력 목록과 전혀 겹치지 않음",
    "unlisted": "문서 폴더에 있으나 WG 입력 목록에서 이 번호를 찾지 못함",
    "phantom": "KG에 있으나 입력 목록·문서 폴더·파싱 결과에서 찾지 못함",
    "no_physical": "KG·입력 목록에 있으나 derived 문서 폴더·파싱 결과가 없음",
    "parse_gap": "KG·derived 문서 폴더에 있으나 파싱 결과가 없음",
}


def fold_id(value: str) -> str:
    """TDoc 번호의 앞뒤 공백을 제거하고 대문자로 변환한다."""
    return (value or "").strip().upper()


def physical_tdocs(wg: str) -> tuple[dict[str, str], dict[str, set[str]], int]:
    """derived 문서 폴더를 (번호→회의 폴더, 회의 폴더→번호 집합, 규칙 밖 이름 수)로 반환한다."""
    # 게이트 51과 같은 레지스트리의 TDoc 번호 규칙을 사용한다.
    grammar = axis.tdoc_pattern(wg)
    root = axis.tree_path("corpus", wg=wg, doc_type="meetings", slot="derived")
    owner: dict[str, str] = {}
    by_meeting: dict[str, set[str]] = {}
    nonstandard = 0
    if not root.is_dir():
        return owner, by_meeting, nonstandard
    for meeting in sorted(p for p in root.iterdir() if p.is_dir()):
        docs = meeting / "Docs"
        if not docs.is_dir():
            continue
        with os.scandir(docs) as entries:
            for entry in entries:
                if not entry.is_dir():
                    continue
                name = entry.name.strip()
                if not grammar.match(name):
                    nonstandard += 1
                    continue
                key = fold_id(name)
                owner.setdefault(key, meeting.name)
                by_meeting.setdefault(meeting.name, set()).add(key)
    return owner, by_meeting, nonstandard


def survey_wg(wg: str) -> tuple[dict[str, list[str]], dict[str, int]]:
    found: dict[str, list[str]] = {cls: [] for cls in CLASSES}

    owner, by_meeting, nonstandard = physical_tdocs(wg)
    per_file, unreadable, _ = coverage.per_file_tdocs(wg)
    if unreadable:
        raise RuntimeError(f"{wg}: unreadable workbooks prevent absence classification: {unreadable}")
    listed = {fold_id(v) for values in per_file.values() for v in values}

    # (a) 게이트 51의 입력 목록에 없는 derived 문서 폴더 번호를 분류한다.
    for meeting in sorted(by_meeting):
        ids = by_meeting[meeting]
        gap = ids - listed
        if not gap:
            continue
        cls = "unlisted" if ids & listed else "no_list"
        found[cls].extend(f"{meeting}/{t}" for t in sorted(gap))

    # (b) 게이트 55의 파싱 결과에 없는 KG 번호를 분류한다.
    kg, _ = parity.kg_meetings(wg)
    kg_owner: dict[str, str] = {}
    for meeting, tdocs in kg.items():
        for tdoc in tdocs:
            key = fold_id(tdoc)
            if key:
                kg_owner.setdefault(key, meeting)
    tree, _ = parity.parsed_meetings(wg)
    parsed = {fold_id(t) for tdocs in tree.values() for t in tdocs}
    for key in sorted(set(kg_owner) - parsed):
        if key in owner:
            cls = "parse_gap"
        elif key in listed:
            cls = "no_physical"
        else:
            cls = "phantom"
        found[cls].append(f"{kg_owner[key]}/{key}")

    scale = {
        "physical": len(owner),
        "listed": len(listed),
        "kg": len(kg_owner),
        "parsed": len(parsed),
        "nonstandard": nonstandard,
        "unreadable": len(unreadable),
    }
    return found, scale


def survey() -> dict[str, dict[str, list[str]]]:
    observed: dict[str, dict[str, list[str]]] = {}
    observed_tdocs = 0
    for wg in WGS:
        found, scale = survey_wg(wg)
        observed_tdocs += sum(scale[key] for key in ("physical", "listed", "kg", "parsed"))
        total = sum(len(v) for v in found.values())
        mark = "✅" if total == 0 else "🔴"
        print(
            f"{mark} [{wg}] 실물 {scale['physical']:,} · 목록 {scale['listed']:,} · "
            f"적재본 {scale['kg']:,} · 파싱 {scale['parsed']:,} · "
            + " · ".join(f"{c} {len(found[c]):,}" for c in CLASSES)
        )
        if scale["nonstandard"]:
            print(f"     문법 밖 디렉토리 이름 {scale['nonstandard']:,} (신원 비교에서 제외)")
        if scale["unreadable"]:
            print(f"     열지 못한 워크북 {scale['unreadable']:,}")
        for cls in CLASSES:
            if found[cls]:
                head = ", ".join(found[cls][:5])
                print(f"     {LABEL[cls]}: {head}" + (" …" if len(found[cls]) > 5 else ""))
        observed[wg] = {c: found[c] for c in CLASSES if found[c]}
    if not observed_tdocs:
        raise RuntimeError("검사한 실물·목록·적재본·파싱 TDoc 신원이 모두 0건입니다")
    return observed


def load_baseline() -> dict[str, dict[str, list[str]]]:
    if not BASELINE.exists():
        return {}
    return coverage.read_identity_baseline(
        BASELINE, "known", wgs=WGS, classes=CLASSES, require_all_wgs=True)


def _run(freeze: bool) -> int:
    print("=== 입력 목록·파싱 결과에 없는 TDoc 식별자 대조")
    observed = survey()

    if freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, {"known": observed})
        total = sum(len(v) for wg in observed.values() for v in wg.values())
        print(f"\n동결: {BASELINE.relative_to(PROJECT_ROOT)} — 신원 {total:,}")
        return 0

    known = load_baseline()
    drift = 0
    for wg in WGS:
        for cls in CLASSES:
            now = set(observed.get(wg, {}).get(cls, []))
            was = set(known.get(wg, {}).get(cls, []))
            added, gone = sorted(now - was), sorted(was - now)
            if not added and not gone:
                continue
            drift += 1
            print(f"\n🔴 [{wg}] {LABEL[cls]} — 동결 집합과 다릅니다")
            if added:
                print(f"     새로 생김 {len(added):,}: {', '.join(added[:5])}"
                      + (" …" if len(added) > 5 else ""))
            if gone:
                print(f"     사라짐 {len(gone):,}: {', '.join(gone[:5])}"
                      + (" …" if len(gone) > 5 else ""))

    if not known:
        print("\n🔴 baseline 이 없습니다. 실측을 검토한 뒤 --freeze 로 동결하십시오.")
        return 1
    if drift:
        print(f"\n🔴 WG·분류 조합 {drift}개가 baseline과 다릅니다. 원인을 확인한 뒤 정당한 변경만 --freeze로 저장하십시오.")
        return 1
    print("\n✅ 대조한 식별자 집합이 baseline과 일치합니다.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true", help="현 실측을 baseline 으로 동결")
    args = parser.parse_args()
    try:
        return _run(args.freeze)
    except (OSError, UnicodeError, ValueError, RuntimeError) as exc:
        print(f"🔴 검사 또는 baseline 저장 실패: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
