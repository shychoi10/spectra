#!/usr/bin/env python3
"""회의 폴더 감지·ID 정규화·파라미터 검사의 문법 일치를 검사한다.

각 WG의 진입점이 유효한 회의 폴더를 같은 정규 ID로 변환하고,
`AHs`·`WorkShop…`·`cancelled` 등 회의 대상이 아닌 폴더는 빈 문자열로 제외하는지 본다.
정규화 결과가 `validate_meeting_id`의 실행 파라미터 검사도 통과하는지 확인한다.

기존 오류에서는 RAN5의 개최지 접미사(`_Malta`)와 이중 밑줄(`TSGR5__107_…`) 때문에
104개 폴더가 거절되어 감지 결과가 0건이었다. RAN3의 `121-bis`와 RAN4의 `_eBis`도
누락되었다. 이 표기들을 고정 회귀 사례로 유지한다.

처리 이력의 과거 표기(`RAN2#109-e`·`RAN3#121-bis`)도 같은 ID로 정규화해야
이미 처리한 회의가 신규 회의로 다시 선택되지 않는다.
`canonicalize_meeting_id`의 결과와 반복 적용 시 같은 결과를 반환하는 성질을 검사한다.
`--audit-local`은 기존 처리 이력도 읽어 같은 문법을 통과하는지 추가로 확인한다.
이 모드에서는 다섯 WG의 처리 이력 파일이 필요하다. 빈 처리 목록은 0건으로 표시한다.

같은 회의의 여러 FTP 폴더를 문서 목록으로 비교하는 검사는
`test_duplicate_folder_resolution.py`에서 수행한다. 이 파일은 로컬 base_dir 선택까지 검사한다.

Usage:
    python3 scripts/tsg/RAN/formal/common/phase-10/test_meeting_id_grammar.py
    python3 scripts/tsg/RAN/formal/common/phase-10/test_meeting_id_grammar.py --audit-local

기본 실행은 임시 폴더·고정 사례만 사용한다. 로컬 이력 감사는 명시적으로 선택하며,
이력 누락·손상은 실패로 기록한다. 네트워크·DB 호출과 실제 처리 이력 쓰기는 없다.
"""

import argparse
import importlib
import json
import re
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

WGS = ["RAN1", "RAN2", "RAN3", "RAN4", "RAN5"]

# 3GPP FTP 에 실재하는 폴더명. 빈 문자열 = 회의가 아님.
CASES = {
    "RAN1": [
        ("TSGR1_123", "RAN1#123"),
        ("TSGR1_105-e", "RAN1#105"),      # e-meeting 표시는 지운다
        ("TSGR1_100_e", "RAN1#100"),      # 같은 표시의 밑줄 변형
        ("TSGR1_84b", "RAN1#84b"),        # 소문자 한 글자 접미사
        ("TSGR1_100b_e", "RAN1#100b"),
        ("TSGR1_AH", ""),                 # 애드혹 = 회의 아님
    ],
    "RAN2": [
        ("TSGR2_131bis", "RAN2#131bis"),
        ("TSGR2_109_e", "RAN2#109"),
        ("TSGR2_109bis-e", "RAN2#109bis"),
        ("TSGR2_AHs", ""),
    ],
    "RAN3": [
        ("TSGR3_121-bis", "RAN3#121bis"),  # 하이픈 bis — 옛 정규식이 못 읽던 표기
        ("TSGR3_107bis_e", "RAN3#107bis"),
        ("TSGR3_107-cancelled", ""),       # 취소된 회의
        ("TSGR3_AHGs", ""),
    ],
    "RAN4": [
        ("TSGR4_94_eBis", "RAN4#94bis"),   # e 표시가 bis 앞에 낀 표기
        ("TSGR4_101-bis-e", "RAN4#101bis"),
        ("TSGR4_78Bis", "RAN4#78bis"),     # KG canonical 은 소문자다
        ("TSGR4_AHs", ""),
    ],
    "RAN5": [
        ("TSGR5_27_Bath", "RAN5#27"),                  # 개최지 접미사
        ("TSGR5__107_Malta", "RAN5#107"),              # 100번대 이중 밑줄
        ("TSGR5_39bis_Paris", "RAN5#39bis"),
        ("TSGR5_84_Electronic", "RAN5#84"),
        ("TSGR5_WorkShop_TTCN07_01_Sophia", ""),       # 워크숍 = 회의 아님
        ("TSGR5_WorkShop0904-UELTETest", ""),
        ("TSGR5_AHs", ""),
    ],
}

RESULTS: list[tuple[str, bool, str]] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((label, ok, detail))


def load(wg: str):
    """WG 사본을 패키지로 읽어 들인다. 사본끼리 모듈명이 같아 매번 비워야 한다."""
    for key in [k for k in sys.modules if k == "core" or k.startswith("core.")]:
        del sys.modules[key]
    sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / wg / "phase-10"))
    try:
        return importlib.import_module("core.config_loader")
    finally:
        sys.path.pop(0)


def check_synthetic(mods) -> None:
    all_cases = [(wg, raw, want) for wg in WGS for raw, want in CASES[wg]]

    # 1. 실재 표기 → 기대 ID (회의인 것과 아닌 것 양방향)
    for wg, raw, want in all_cases:
        got = mods[wg].normalize_meeting_id(raw, wg=wg)
        check(f"{wg} {raw} → {want or '(회의 아님)'}", got == want, f"실제 {got!r}")

    # 2. 다섯 사본이 같은 답을 낸다 — 갈라지면 여기서 실패한다
    for wg, raw, want in all_cases:
        answers = {other: mods[other].normalize_meeting_id(raw, wg=wg) for other in WGS}
        check(f"사본 일치 {raw}", len(set(answers.values())) == 1, repr(answers))

    # 3. 정규화 결과가 validate_meeting_id 문법을 통과한다 (세 번째 문법 자리)
    for wg, raw, want in all_cases:
        if not want:
            continue
        config = mods[wg].PipelineConfig(wg=wg, meeting_start=0, meeting_end=999)
        ok, reason = config.validate_meeting_id(want)
        check(f"{want} 실행 파라미터 문법", ok, reason)

    # 4. ID → 폴더 왕복: base_dir 를 주면 실재하는 이름을 되찾는다
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for wg, raw, want in all_cases:
            if not want:
                continue
            (base / raw).mkdir(exist_ok=True)
        for wg, raw, want in all_cases:
            if not want:
                continue
            got = mods[wg].meeting_id_to_ftp_folder(want, base_dir=base)
            # 같은 ID 로 정규화되는 이름이면 어느 쪽이든 옳다 (충돌 표기 존재)
            ok = mods[wg].normalize_meeting_id(got, wg=wg) == want
            check(f"{want} → 실재 폴더", ok, f"실제 {got!r}")

    # 4b. 한 ID 에 폴더가 둘이면 문서를 담은 쪽을 고른다
    #     (취소된 대면 회의의 빈 껍데기가 규범형 이름을 차지하고 있다)
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for stub, real, wg, mid in [("TSGR1_101", "TSGR1_101-e", "RAN1", "RAN1#101"),
                                    ("TSGR4_94Bis", "TSGR4_94_eBis", "RAN4", "RAN4#94bis")]:
            (base / stub).mkdir()
            (base / real).mkdir()
            (base / real / "R1-2000001.zip").write_bytes(b"x")
            got = mods[wg].meeting_id_to_ftp_folder(mid, base_dir=base)
            check(f"{mid} 충돌 시 문서 담은 폴더", got == real, f"실제 {got!r} (껍데기는 {stub})")

    # 5. base_dir 없이도 규범형을 돌려준다 (아직 받지 않은 신규 회의)
    #
    # 기대값은 레지스트리에서 읽는다. WG 이름에서 숫자를 떼어 붙이는 산술
    # (f"TSGR{wg[-1]}_")은 이 다섯 WG 에서만 우연히 맞는 값을 만든다 — 폴더 접두는
    # WG 이름의 함수가 아니라 WG 마다 따로 적힌 사실이고(TSG_RAN 은 `TSGR_`, RAN5 는
    # `TSGR5_` — 다른 표기 `TSGR5__` 가 같은 자리에 함께 적혀 있어 현행은 `[0]` 이다),
    # 그 사실은 레지스트리 한 곳에만 있다. 기대값을 산술로 지으면 시험은
    # 모집단이 그 산술이 맞는 집합이라서 초록이 되므로 아무것도 반증하지 못한다.
    for wg in WGS:
        got = mods[wg].meeting_id_to_ftp_folder(f"{wg}#999")
        want = f"{axis.meeting_folder_prefixes(wg)[0]}999"
        check(f"{wg} 미수집 회의 규범형", got == want, f"실제 {got!r} · 규범 {want!r}")

    # 6. 기록된 ID 를 현행 문법으로 좁힌다 (처리 이력은 적히던 때의 문법을 담는다)
    recorded_cases = [
        ("RAN2", "RAN2#109-e", "RAN2#109"),
        ("RAN2", "RAN2#109bis-e", "RAN2#109bis"),
        ("RAN3", "RAN3#121-bis", "RAN3#121bis"),
        ("RAN3", "RAN3#114bis-e", "RAN3#114bis"),
        ("RAN1", "RAN1#84b", "RAN1#84b"),      # 이미 현행이면 건드리지 않는다
        ("RAN5", "RAN5#107", "RAN5#107"),
    ]
    for wg, recorded, want in recorded_cases:
        canon = mods[wg].canonicalize_meeting_id
        got = canon(recorded)
        check(f"{recorded} → {want}", got == want, f"실제 {got!r}")
        check(f"{recorded} 좁힘 멱등", canon(got) == got, f"두 번 좁히면 {canon(got)!r}")

    # ID 가 제 WG 를 담고 있으므로 어느 사본에 물어도 답이 같아야 한다
    for _, recorded, _ in recorded_cases:
        answers = {wg: mods[wg].canonicalize_meeting_id(recorded) for wg in WGS}
        check(f"사본 일치 {recorded}", len(set(answers.values())) == 1, repr(answers))

def check_local_state(mods) -> None:
    # 7. 실제 처리 이력이 좁힘 뒤 실행 파라미터 문법을 통과한다
    #    (좁히지 않으면 옛 표기가 미처리로 되살아나 재수집으로 이어진다)
    for wg in WGS:
        state_path = mods[wg].STATE_PATH
        if not state_path.exists():
            check(f"{wg} 처리 이력 파일", False, f"없음: {state_path}")
            continue
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            recorded_ids = data.get("processed_meetings") if isinstance(data, dict) else None
            if not isinstance(recorded_ids, list) or not all(
                    isinstance(mid, str) for mid in recorded_ids):
                raise ValueError("processed_meetings는 문자열 목록이어야 합니다")
        except (OSError, ValueError) as exc:
            check(f"{wg} 처리 이력 읽기", False, str(exc))
            continue
        canon = mods[wg].canonicalize_meeting_id
        bad = [m for m in recorded_ids
               if not re.fullmatch(rf'{re.escape(wg)}#\d+[a-z]{{0,3}}', canon(m))]
        check(f"{wg} 처리 이력 {len(recorded_ids)}건 좁힘", not bad, f"통과 못 한 값 {bad[:4]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--audit-local", action="store_true",
                        help="합성 회귀에 더해 기존 다섯 WG의 처리 이력을 감사한다. 파일 누락·손상은 실패한다")
    args = parser.parse_args()
    RESULTS.clear()
    mods = {wg: load(wg) for wg in WGS}
    check_synthetic(mods)
    if args.audit_local:
        check_local_state(mods)
    print("검사 범위: 합성 회귀 + 기존 로컬 이력 감사" if args.audit_local
          else "검사 범위: 합성 회귀 (로컬 이력 감사는 --audit-local로 별도 실행)")
    print()
    for label, ok, detail in RESULTS:
        print(f"  {'✅' if ok else '❌'} {label}" + (f" — {detail}" if not ok else ""))

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 통과")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
