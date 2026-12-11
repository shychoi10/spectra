#!/usr/bin/env python3
"""파싱 산출물의 회의 폴더명이 현재 생성 코드의 결과와 일치하는지 검사한다.

배경
----
회의 이름의 정규화 규칙을 수정해도 기존 디렉토리·JSON·벡터 payload의 이름은
자동으로 바뀌지 않는다. 따라서 코드 수정 여부와 기존 산출물의 이름을 각각 확인한다.

이 게이트는 생성 코드 이름과 실제 산출 이름을 글자 그대로 대조한다.
KG↔VDB 대조(`check_meeting_consistency`)의 정규화와 달리, 현재 KG↔파싱본 대조
(`check_kg_parsed_tdoc_parity`)는 `e`와 `bis`를 보존하므로 `RAN5#92`와 `RAN5#92-e`를
서로 다른 회의로 구분한다. 이 검사는 그 비교와 별도로 **생성 코드가 낼 정확한 이름**을 확인한다.

derived 회의 폴더에 현재 생성 코드를 적용한 이름과 파싱 트리의 디렉토리 이름을
추가 정규화 없이 비교하며, 차이를 다음 두 종류로 구분한다.

- **옛 이름 잔존** — 파싱 트리에 있지만 현재 생성 코드가 반환하는 목록에는 없는 이름.
  해당 데이터의 처리 이력을 확인한 뒤 재생성이나 이름 변경 여부를 결정한다.
- **산출 없음** — 현재 생성 코드가 반환하는 목록에는 있지만 파싱 트리에는 없는 이름.
  미파싱 회의인지, 이전 이름으로 저장된 회의인지 두 목록과 처리 이력을 대조한다.

WG별 생성 함수를 별도 프로세스에서 읽는다
----------------------------------------
WG별 `03_parse_full_scope`가 사용하는 `convert_meeting_id` 구현을 직접 읽는다.
파이썬은 모듈을 이름으로 캐시하므로 같은 프로세스에서 WG 모듈을 차례로 불러오면
먼저 읽은 `parse_tdoc_lib`가 재사용될 수 있다. WG마다 자식 프로세스를 사용해
대상 WG의 생성 함수를 불러온다.

baseline
--------
알려진 차이는 건수와 회의 이름을 함께
`docs/common/baselines/producer_artifact_naming_baseline.json`에 저장한다.
기준선에 비해 차이가 늘거나 줄면 종료 코드 1을 반환한다. 변경된 항목을 확인한 뒤
`--freeze`로 기준선을 갱신한다.

사용:
    python3 check_producer_artifact_naming.py            # 측정 + baseline 대조
    python3 check_producer_artifact_naming.py --freeze    # 현재 측정치를 baseline 으로 동결
    python3 check_producer_artifact_naming.py --wg RAN5   # (내부) 한 WG 측정치를 JSON 으로 출력

범위: RAN formal meetings의 TDoc 파싱 트리. LLM 호출 없이 디렉토리 이름을 대조한다.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import stat
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "producer_artifact_naming_baseline.json"
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common import axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

#: 현재 검사 범위는 RAN이다. 다른 TSG를 추가할 때 WG 목록·경로·포트는 axis에서 읽는다.
COVERED_TSGS = ("RAN",)
WGS = list(axis.wgs_in(COVERED_TSGS))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def validate_snapshot(snapshot: dict, wgs=None) -> dict:
    """누락된 WG·신원·집계는 빈 관측으로 대체하지 않는다."""
    expected = set(WGS if wgs is None else wgs)
    if not isinstance(snapshot, dict) or set(snapshot) != expected:
        raise ValueError("Naming observation WG set differs from the declared scope")
    for wg, row in snapshot.items():
        if not isinstance(row, dict) or set(row) != {"producer_names", "tree_names", "stale_in_tree", "no_artifact"}:
            raise ValueError(f"Invalid naming observation fields: {wg}")
        for key in ("producer_names", "tree_names"):
            if type(row[key]) is not int or row[key] < 0:
                raise ValueError(f"Invalid naming count: {wg} {key}")
        if row["producer_names"] == 0:
            raise ValueError(f"No producer meeting names observed: {wg}")
        for key in ("stale_in_tree", "no_artifact"):
            values = row[key]
            if (not isinstance(values, list)
                    or any(not isinstance(value, str) or not value.strip() for value in values)
                    or len(set(values)) != len(values)):
                raise ValueError(f"Invalid naming identity list: {wg} {key}")
        stale, absent = set(row["stale_in_tree"]), set(row["no_artifact"])
        shared = row["producer_names"] - len(absent)
        if stale & absent or shared < 0 or shared != row["tree_names"] - len(stale):
            raise ValueError(f"Naming identity counts disagree: {wg}")
    return snapshot


def measure_one(wg: str) -> dict:
    """이 WG 의 생성 코드 구현을 직접 읽어 이름 두 집합을 만든다. 자식 프로세스 전용."""
    parser_dir = axis.tree_path("scripts", wg=wg) / "phase-6" / "tdoc-parser"
    sys.path.insert(0, str(parser_dir))
    spec = importlib.util.spec_from_file_location("pfs", parser_dir / "03_parse_full_scope.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    data_base = mod.get_data_base(wg)
    tree_base = mod.get_output_base(wg)
    for root in (data_base, tree_base):
        if not stat.S_ISDIR(root.stat().st_mode):
            raise ValueError(f"Naming population root is not a directory: {root}")
    # 생성 코드의 is_dir()가 OS 오류를 생략하기 전에 입력 메타데이터를 확인한다.
    for path in data_base.iterdir():
        path.stat()
    ids = {mod.folder_to_meeting_id(f.name, wg)
           for f in mod.get_all_meeting_folders(data_base, wg)}
    if any(not isinstance(value, str) or not value.strip() for value in ids):
        raise ValueError(f"Producer returned an invalid meeting identity: {wg}")
    tree = {p.name for p in tree_base.iterdir() if stat.S_ISDIR(p.stat().st_mode)}
    result = {
        "producer_names": len(ids),
        "tree_names": len(tree),
        "stale_in_tree": sorted(tree - ids),
        "no_artifact": sorted(ids - tree),
    }
    validate_snapshot({wg: result}, [wg])
    return result


def measure() -> dict:
    out: dict[str, dict] = {}
    for wg in WGS:
        r = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--wg", wg],
            capture_output=True, text=True, cwd=str(PROJECT_ROOT),
        )
        if r.returncode != 0:
            print(f"🔴 [{wg}] 측정 실패 — {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'stderr 없음'}")
            raise ValueError(f"Naming measurement failed: {wg}")
        out[wg] = json.loads(r.stdout, object_pairs_hook=unique_object)
    return validate_snapshot(out)


def report(measured: dict) -> None:
    for wg, m in measured.items():
        mark = "✅" if not m["stale_in_tree"] and not m["no_artifact"] else "🔴"
        print(f"{mark} [{wg}] 생산자 이름 {m['producer_names']} · 트리 이름 {m['tree_names']}"
              f" · 옛 이름 잔존 {len(m['stale_in_tree'])} · 산출 없음 {len(m['no_artifact'])}")
        if m["stale_in_tree"]:
            print(f"     옛 이름 잔존: {', '.join(m['stale_in_tree'][:12])}")
        if m["no_artifact"]:
            print(f"     산출 없음  : {', '.join(m['no_artifact'][:12])}")


def compare(measured: dict, baseline: dict) -> int:
    validate_snapshot(measured)
    validate_snapshot(baseline)
    drift = 0
    for wg in WGS:
        m = measured[wg]
        b = baseline[wg]
        for face, label in (("stale_in_tree", "옛 이름 잔존"), ("no_artifact", "산출 없음")):
            now, was = set(m.get(face, [])), set(b.get(face, []))
            for x in sorted(now - was):
                print(f"🔴 [{wg}] baseline 에 없던 {label} 1: {x}")
                drift += 1
            for x in sorted(was - now):
                print(f"🔴 [{wg}] baseline 에 있던 {label} 가 사라짐: {x}"
                      f" — 수리했다면 --freeze 로 다시 얼릴 것")
                drift += 1
    if drift:
        print(f"🔴 baseline 대비 표류 {drift}건")
        return 1
    total = sum(len(m["stale_in_tree"]) + len(m["no_artifact"]) for m in measured.values())
    print(f"✅ 알려진 이름 어긋남 {total}건이 baseline 과 동일 — 새 표류 없음")
    return 0


def _main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--freeze", action="store_true", help="현재 측정치를 baseline 으로 동결")
    ap.add_argument("--wg", choices=WGS, help="(내부) 한 WG 측정치를 JSON 으로 출력")
    args = ap.parse_args()

    if args.wg:
        print(json.dumps(measure_one(args.wg), ensure_ascii=False))
        return 0

    measured = validate_snapshot(measure())
    report(measured)
    print()

    if args.freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, measured)
        total = sum(len(m["stale_in_tree"]) + len(m["no_artifact"]) for m in measured.values())
        print(f"동결: {BASELINE.relative_to(PROJECT_ROOT)} — 알려진 어긋남 {total}건을 신원으로 기록")
        return 0

    if not BASELINE.exists():
        print(f"🔴 baseline 이 없다: {BASELINE.relative_to(PROJECT_ROOT)}")
        print("   측정치를 확인한 뒤 --freeze 로 의도해서 동결할 것")
        return 1

    return compare(measured, json.loads(BASELINE.read_text(encoding="utf-8"), object_pairs_hook=unique_object))


def main() -> int:
    try:
        return _main()
    except (OSError, UnicodeError, ValueError, ImportError) as exc:
        print(f"🔴 Naming observation failed: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
