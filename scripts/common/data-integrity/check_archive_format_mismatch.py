#!/usr/bin/env python3
"""check_archive_format_mismatch.py — 확장자와 실제 형식이 다른 아카이브를 검사한다.

검사 조건:
  1. 다른 압축 도구로 열 수 있는 .zip 파일은 derived/에 추출되어 있어야 한다.
     바이트가 같은 사본이 이미 추출된 경우도 충족으로 본다(`filled_twin`).
  2. 0바이트·현재 도구의 열람 실패·코덱 미지원 파일의 경로 집합은 저장한
     기준선(baseline)과 같아야 한다. 건수가 같아도 경로가 바뀌면 실패한다.

빈 아카이브는 경로를 기록하되 위반으로 분류하지 않는다. 현재 열지 못하는 파일의
원인은 원본·다운로드 상태·사용 도구를 확인해 판단한다. 검사는 실패 경로의 추가와
해소를 모두 보고하며, 원인을 확인한 뒤 기준선을 갱신한다.

형식 판정은 recover_mislabeled_archives.py와 같은 구현을 사용한다. 일반 실행은
검사 대상이 하나 이상이고 위 조건을 충족하면 0, 나머지는 1로 종료한다.
--freeze는 현재 경로 목록을 기준선에 저장하는 별도 작업이다. 저장 성공은
회수 작업까지 완료했다는 뜻이 아니므로, 저장 후 일반 검사를 다시 실행한다.

Spec: docs/common/standards/ — 압축 파일 검사와 기준선 정책.
Cycle: 압축 형식 조사, 회수 여부 확인, 저장한 경로 집합과 비교.
LLM 호출: 0건. 로컬 아카이브와 기준선만 읽는다. --freeze는 기준선을 저장한다.

사용:
    python3 scripts/common/data-integrity/check_archive_format_mismatch.py
    python3 scripts/common/data-integrity/check_archive_format_mismatch.py --freeze
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recover_mislabeled_archives import (  # noqa: E402
    PROJECT_ROOT,
    SURVEY_BUCKETS,
    survey,
    derived_dir_for,
    filled_twin,
    slot_filled,
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common.atomic_io import write_json_atomic  # noqa: E402

BASELINE = PROJECT_ROOT / "docs" / "common" / "baselines" / "archive_format_mismatch_baseline.json"


def _paths(items: list[dict]) -> list[str]:
    """검출 항목의 경로를 비교 가능한 형태로 정렬한다."""
    return sorted(str(it["path"]).replace("\\", "/") for it in items)


def unrecovered(recoverable: list[dict]) -> list[dict]:
    """열 수 있는데 derived 슬롯에 내용이 없고, 같은 바이트의 사본도 풀려 있지 않은 것.

    사본 판정(`filled_twin`)은 수리 쪽과 같은 구현이다 — 수리가 「사본이풀려있음」으로
    건너뛰는 것을 검사가 미수행으로 세면 두 쪽이 다른 기준으로 판정하게 된다.
    """
    out = []
    for rec in recoverable:
        if slot_filled(derived_dir_for(PROJECT_ROOT / rec["path"])):
            continue
        if filled_twin(rec, recoverable):
            continue
        out.append(rec)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="확장자와 실제 압축 형식이 다른 파일 검사")
    ap.add_argument("--freeze", action="store_true", help="현재 열람 실패·코덱 미지원 경로를 기준선에 저장한다")
    ap.add_argument("--list", action="store_true", help="검출 항목 전부 출력")
    args = ap.parse_args()

    s = survey()
    absent = [k for k in SURVEY_BUCKETS if k not in s]
    if absent:
        print(f"[FAIL] survey() 응답에 필수 필드 {absent} 이 없다.")
        print("       필드 목록은 recover_mislabeled_archives.SURVEY_BUCKETS에서 정의한다.")
        print("       불완전한 조사 결과로 검사를 진행할 수 없다.")
        return 1
    if s["scanned"] == 0:
        print("[FAIL] source 디렉토리에서 검사한 .zip이 0개다.")
        print("       수집 경로와 입력 자료를 확인한 뒤 다시 검사한다.")
        return 1
    if s['unverified']:
        print(f"[FAIL] 도구 실행·압축 테스트 원인 미검증 {len(s['unverified'])}건; 기준선 동결 전 원인을 확인한다")
        return 1

    rec, dead, undec = s["recoverable"], s["dead"], s["undecodable"]
    empty = s["empty"]
    miss = unrecovered(rec)
    print(f"훑은 source .zip: {s['scanned']:,}")
    print(f"  회수 가능(7z 가 푼다) : {len(rec)}  그중 derived 에 없음: {len(miss)}")
    print(f"  코덱 미지원           : {len(undec)}")
    print(f"  빈 목록(항목 0)       : {len(empty)}  (기록 전용 — 막지 않는다)")
    print(f"  0바이트·현 환경 열람 실패             : {len(dead)}")

    if args.freeze:
        BASELINE.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(BASELINE, {
            "dead": _paths(dead), "undecodable": _paths(undec),
            "empty": _paths(empty),
            "recoverable_count": len(rec), "scanned": s["scanned"],
        })
        print(f"\n[FREEZE] {BASELINE.relative_to(PROJECT_ROOT)} 에 "
              f"0바이트·현 환경 열람 실패 {len(dead)} · 코덱 미지원 {len(undec)} 경로를 저장했다.")
        return 0

    fail = False
    if miss:
        fail = True
        print(f"\n[FAIL] 열 수 있는데 가져오지 않은 아카이브 {len(miss)}건")
        for r in (miss if args.list else miss[:20]):
            print(f"      {r['path']}")
        if not args.list and len(miss) > 20:
            print(f"      … 외 {len(miss) - 20}건 (--list 로 전부)")
        print("  회수: python3 scripts/common/data-integrity/"
              "recover_mislabeled_archives.py --apply")

    if not BASELINE.exists():
        print(f"\n[FAIL] baseline 없음: {BASELINE.relative_to(PROJECT_ROOT)}")
        print("       원인을 확인한 뒤 --freeze로 현재 실패 경로 목록을 저장한다.")
        return 1

    try:
        with BASELINE.open(encoding="utf-8") as stream:
            base = json.load(stream)
    except (OSError, ValueError) as exc:
        print(f"\n[FAIL] baseline 읽기 실패: {exc}")
        return 1
    if not isinstance(base, dict):
        print("\n[FAIL] baseline 은 경로 목록을 담은 JSON 객체여야 한다.")
        return 1
    for key, now, label in (("dead", _paths(dead), "0바이트·현 환경 열람 실패"),
                            ("undecodable", _paths(undec), "코덱 미지원")):
        frozen = base.get(key)
        if not isinstance(frozen, list) or not all(isinstance(path, str) for path in frozen):
            fail = True
            print(f"\n[FAIL] baseline 의 `{key}` 가 경로 목록이 아니다 (지금: "
                  f"{type(frozen).__name__}). 경로의 추가·해소를 비교할 수 없다.")
            print("       내용을 확인한 뒤 --freeze로 경로 목록을 다시 저장한다.")
            continue
        added = sorted(set(now) - set(frozen))
        gone = sorted(set(frozen) - set(now))
        if not added and not gone:
            continue
        fail = True
        print(f"\n[FAIL] {label} 집합이 baseline 과 다르다 "
              f"({len(frozen)} -> {len(now)} · 들어옴 {len(added)} · 빠짐 {len(gone)})")
        for tag, group in (("+ 새 손실", added), ("- 더는 손실 아님", gone)):
            for path in (group if args.list else group[:10]):
                print(f"       {tag}: {path}")
            if not args.list and len(group) > 10:
                print(f"       … {tag} 외 {len(group) - 10}건 (--list 로 전부)")
        print("       추가된 실패 경로와 해소된 실패 경로를 각각 확인한다.")
        print("       원인을 확인한 뒤에만 --freeze로 기준선을 갱신한다.")

    if fail:
        return 1
    print("\n[PASS] 회수 미수행 0 · 0바이트·현 환경 열람 실패/코덱 미지원 경로 집합 baseline 일치")
    return 0


if __name__ == "__main__":
    sys.exit(main())
