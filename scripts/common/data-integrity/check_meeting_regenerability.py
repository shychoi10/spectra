#!/usr/bin/env python3
"""KG 회의가 현재 Phase-1 입력에서 다시 생성될 수 있는지 검사합니다.

각 WG의 meeting_id.py로 입력 파일명을 해석하고, KG의 meetingNumber 집합과
비교합니다. 적재기가 선택하는 확장자·제외 규칙도 적재기 코드의 문자열 리터럴과
대조합니다. 입력 부재·규칙 불일치·조회 실패가 있으면 baseline을 저장하지 않습니다.

파일명만으로 회의를 판별할 수 없는 입력은 FILENAME_MEETING_BINDINGS로
연결합니다. 등록된 파일이 실제 선택 입력에 존재하는지, 파일명 추출 결과를
덮어쓰지 않는지, 연결된 회의가 KG에 있는지를 별도로 검사합니다.

재생성할 수 없는 회의의 식별자 집합을 baseline과 비교합니다. 개수만 같아도
식별자가 바뀌면 실패하며, --freeze는 현재 측정한 집합을 새 기준으로 저장합니다.
적재기가 읽지 않는 파일과 회의를 판별할 수 없는 입력은 결과에 함께 표시합니다.

사용:
    python3 check_meeting_regenerability.py
    python3 check_meeting_regenerability.py --freeze"""

from __future__ import annotations

import argparse
import ast
from contextlib import closing
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

PROJECT_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / ".git").exists()
)

# 저장소 .env를 읽는 공용 credentials 모듈을 사용한다.
# 호출별 환경변수 읽기 대신 공통 로딩·자격증명 조회 규칙을 적용한다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

#: WG별 Bolt 포트는 레지스트리에서 조회합니다.
COVERED_TSGS = ("RAN",)
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)

# WG별 입력 선택 규칙입니다. 확장자와 파일명 제외 문자열을 적재기 코드와 대조하며,
# 서로 다르면 검사를 실패로 처리해 한쪽만 갱신된 상태를 알립니다.
INPUT_RULE = {
    "RAN1": ({".xlsx", ".xlsm"}, set()),
    "RAN2": ({".xlsx", ".xlsm"}, set()),
    "RAN3": ({".xlsx", ".xlsm"}, set()),
    "RAN4": ({".xlsx", ".xlsm"}, set()),
    "RAN5": ({".xlsx", ".xlsm"}, {".bak"}),
}

BASELINE = (
    PROJECT_ROOT / "docs" / "common" / "baselines" / "meeting_regenerability_baseline.json"
)



def phase1_jsonld(wg: str) -> Path:
    """레지스트리에서 선택 WG의 Phase-1 JSON-LD 디렉토리를 조회합니다."""
    return axis.tree_path("scripts", wg=wg, phase="phase-1") / "jsonld"


def loader_path(wg: str) -> Path:
    return phase1_jsonld(wg) / "03_tdoc_instances.py"


def input_dir(wg: str) -> Path:
    return axis.tree_path("ontology_input", wg=wg, doc_type="meetings") / "TDoc_List"


def loader_input_rule(wg: str) -> tuple[set[str], set[str]] | str:
    """적재기 원문의 `files = ...` 식에 실린 문자열 리터럴로 그 WG 의 입력 규칙을 읽는다.

    적재기마다 표현이 다르다 — `glob("*.xlsx")` 도 있고 `suffix.lower() in (...)` 도 있고
    `'.bak' not in f.name` 도 있다. 그래서 문법이 아니라 그 식이 담은 리터럴을 본다:
    `.xls` 로 시작하면 읽는 확장자, 그 밖의 점으로 시작하는 문자열은 이름에서 걸러 내는 표식.
    """
    src_path = loader_path(wg)
    if not src_path.exists():
        return f"적재기 없음: {src_path.relative_to(PROJECT_ROOT)}"
    try:
        tree = ast.parse(src_path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        return f"적재기를 파싱하지 못함: {e}"

    lits: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "files" for t in node.targets):
            continue
        for sub in ast.walk(node.value):
            if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                lits.append(sub.value)
    if not lits:
        return "적재기에서 `files = ...` 식의 문자열 리터럴을 찾지 못함 (규칙 대조 불가)"

    sfx, exc = set(), set()
    for lit in lits:
        lit = lit.lstrip("*")
        if lit.lower().startswith(".xls"):
            sfx.add(lit.lower())
        elif lit.startswith("."):
            exc.add(lit)
    if not sfx:
        return "`files = ...` 식에 확장자 리터럴이 없음 (규칙 대조 불가)"
    return sfx, exc


def verify_input_rule(wg: str) -> tuple[bool, str]:
    """적재기에서 읽은 입력 규칙을 이 검사의 선언과 대조합니다."""
    got = loader_input_rule(wg)
    if isinstance(got, str):
        return False, got
    want = INPUT_RULE[wg]
    if got != want:
        return False, (
            f"입력 규칙 표류 — 적재기 확장자 {sorted(got[0])} 제외 {sorted(got[1])} ≠ "
            f"이 검사 확장자 {sorted(want[0])} 제외 {sorted(want[1])}"
        )
    return True, ""


def load_meeting_id_module(wg: str):
    p = phase1_jsonld(wg) / "meeting_id.py"
    spec = importlib.util.spec_from_file_location(f"_mid_{wg}", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_bindings(mod, read_names: set[str], held: set[str]) -> list[str]:
    """파일명으로 판별할 수 없는 회의의 명시적 연결 표를 검사합니다.

    파일이 선택 입력에 있고, 연결 표 없이 파일명을 해석한 결과는 None이며,
    등록된 회의가 KG에 존재해야 합니다. 검사 후 원래 연결 표를 복원합니다.
    """
    table = getattr(mod, "FILENAME_MEETING_BINDINGS", None)
    if table is None:
        return []
    if not isinstance(table, dict):
        raise ValueError("FILENAME_MEETING_BINDINGS 가 객체가 아님")
    for fname, mid in table.items():
        if not isinstance(fname, str) or not fname.strip():
            raise ValueError("이름 밖 결합의 파일명이 비어 있거나 문자열이 아님")
        meeting_identity(mid)
    saved = dict(table)
    bad: list[str] = []
    for fname, mid in sorted(saved.items()):
        if fname not in read_names:
            bad.append(f"{fname} — 입력 슬롯에 없거나 적재기가 읽지 않는 파일")
            continue
        try:
            mod.FILENAME_MEETING_BINDINGS = {}
            raw = mod.extract_meeting_from_filename(fname)
        finally:
            mod.FILENAME_MEETING_BINDINGS = table
        if raw is not None:
            bad.append(f"{fname} — 이름이 이미 {raw} 를 말한다(결합이 이름을 덮는다)")
        elif mid not in held:
            bad.append(f"{fname} → {mid} — 그 회의가 KG 에 없다")
    return bad


def meeting_identity(value) -> str:
    """회의 신원은 비어 있지 않은 문자열로 유지한다."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"잘못된 회의 신원: {value!r}")
    return value


def read_baseline() -> dict[str, list[str]]:
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"baseline 중복 키: {key}")
            result[key] = value
        return result

    data = json.loads(BASELINE.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    base = data.get("irreproducible") if isinstance(data, dict) else None
    if not isinstance(base, dict) or set(base) != set(BOLT_PORTS):
        raise ValueError("baseline 의 WG 집합이 검사 범위와 다름")
    for wg, identities in base.items():
        if not isinstance(identities, list):
            raise ValueError(f"baseline [{wg}] 회의 신원 목록이 아님")
        checked = [meeting_identity(value) for value in identities]
        if len(set(checked)) != len(checked):
            raise ValueError(f"baseline [{wg}] 중복 회의 신원")
    return base


def kg_meetings(wg: str) -> set[str]:
    from neo4j import GraphDatabase, READ_ACCESS

    # 자격과 조회 오류는 호출자의 WG 별 관측 실패에 원인을 남긴다.
    auth = credentials.neo4j_auth()
    with closing(GraphDatabase.driver(f"bolt://localhost:{BOLT_PORTS[wg]}", auth=auth)) as drv:
        with drv.session(default_access_mode=READ_ACCESS) as s:
            vals = s.run(
                "MATCH (m:Meeting) WHERE m.meetingNumber IS NOT NULL "
                "RETURN m.meetingNumber AS held"
            ).value()
    if not isinstance(vals, list):
        raise ValueError("KG 회의 신원 조회 결과가 목록이 아님")
    return {meeting_identity(value) for value in vals}


def check_wg(wg: str) -> dict:
    ok, why = verify_input_rule(wg)
    if not ok:
        return {"wg": wg, "fatal": why}

    d = input_dir(wg)
    if not d.is_dir():
        return {"wg": wg, "fatal": f"입력 슬롯 없음: {d.relative_to(PROJECT_ROOT)}"}

    accepted, excluded = INPUT_RULE[wg]

    def is_read(f: Path) -> bool:
        return f.suffix.lower() in accepted and not any(x in f.name for x in excluded)

    files = [f for f in sorted(d.iterdir()) if f.is_file()]
    read_files = [f for f in files if is_read(f)]
    unread = [f.name for f in files if not is_read(f)]
    if not read_files:
        return {"wg": wg, "fatal": f"적재기가 읽을 입력 0건: {d.relative_to(PROJECT_ROOT)}"}

    mod = load_meeting_id_module(wg)
    derivable: set[str] = set()
    nameless: list[str] = []
    for f in read_files:
        mid = mod.extract_meeting_from_filename(f.name)
        if mid is not None:
            derivable.add(meeting_identity(mid))
        else:
            nameless.append(f.name)

    held = kg_meetings(wg)
    if not held:
        return {"wg": wg, "fatal": "KG 회의 0 — 검사 대상이 없다"}

    return {
        "wg": wg,
        "bad_bindings": check_bindings(mod, {f.name for f in read_files}, held),
        "files_read": len(read_files),
        "derivable": len(derivable),
        "kg_meetings": len(held),
        "irreproducible": sorted(held - derivable),
        "nameless_inputs": sorted(nameless),
        "unread_inputs": sorted(unread),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--freeze", action="store_true", help="현 실측을 baseline 으로 동결"
    )
    args = ap.parse_args()

    if not BOLT_PORTS:
        print("🔴 검사할 WG 가 없다")
        return 1
    results = []
    for wg in BOLT_PORTS:
        try:
            results.append(check_wg(wg))
        except Exception as exc:
            results.append({"wg": wg, "fatal": f"관측 실패: {type(exc).__name__}: {exc}"})

    fatal = 0
    for r in results:
        wg = r["wg"]
        if "fatal" in r:
            print(f"🔴 [{wg}] {r['fatal']}")
            fatal += 1
            continue
        head = (
            f"[{wg}] 입력 {r['files_read']} → 회의 id {r['derivable']} · "
            f"KG 회의 {r['kg_meetings']}"
        )
        if r["irreproducible"]:
            print(f"⚠️  {head} · 재생성 불가 {len(r['irreproducible'])}: "
                  f"{', '.join(r['irreproducible'])}")
        else:
            print(f"✅ {head} · 재생성 불가 0")
        if r["nameless_inputs"]:
            print(f"    이름에서 회의를 못 뽑는 입력 {len(r['nameless_inputs'])}: "
                  f"{', '.join(r['nameless_inputs'])}")
        if r["unread_inputs"]:
            print(f"    적재기가 읽지 않는 확장자 {len(r['unread_inputs'])}: "
                  f"{', '.join(r['unread_inputs'])}")
        if r["bad_bindings"]:
            print(f"🔴  [{wg}] 이름 밖 결합이 제 자리를 잃음 {len(r['bad_bindings'])}:")
            for line in r["bad_bindings"]:
                print(f"      {line}")
            fatal += 1

    observed = {
        r["wg"]: r["irreproducible"] for r in results if "fatal" not in r
    }

    if args.freeze:
        if fatal:
            print("\n[FREEZE 거부] 재지 못한 WG 가 있다 — 부분 실측을 얼리지 않는다")
            return 1
        try:
            BASELINE.parent.mkdir(parents=True, exist_ok=True)
            write_json_atomic(
                BASELINE,
                {
                    "irreproducible": observed,
                    "note": (
                        "KG 에 있으나 현 phase-1 입력에서 되만들 수 없는 회의. "
                        "수가 아니라 신원을 얼린다 — 한 회의가 빠지고 다른 회의가 들어와도 "
                        "수는 같기 때문이다. 어느 방향의 차이든 exit 1."
                    ),
                },
            )
        except (OSError, ValueError) as exc:
            print(f"🔴 baseline 저장 실패: {exc}")
            return 1
        print(f"\n[FREEZE] {BASELINE.relative_to(PROJECT_ROOT)} 에 동결")
        return 0

    if fatal:
        print(f"\n🔴 재지 못한 WG {fatal}건")
        return 1

    if not BASELINE.exists():
        print(f"\n🔴 baseline 없음: {BASELINE.relative_to(PROJECT_ROOT)} (--freeze 로 생성)")
        return 1

    try:
        base = read_baseline()
    except (OSError, ValueError) as exc:
        print(f"🔴 baseline 읽기 실패: {exc}")
        return 1
    drift = 0
    for wg in sorted(set(base) | set(observed)):
        b, o = set(base.get(wg, [])), set(observed.get(wg, []))
        added, gone = sorted(o - b), sorted(b - o)
        if added:
            print(f"🔴 [{wg}] baseline 에 없던 재생성 불가 {len(added)}: {', '.join(added)}")
            drift += 1
        if gone:
            print(f"🔴 [{wg}] baseline 에 있던 회의가 사라짐 {len(gone)}: {', '.join(gone)} "
                  f"— 고쳤다면 --freeze 로 다시 얼릴 것")
            drift += 1

    if drift:
        print(f"\n🔴 baseline 대비 표류 {drift}건")
        return 1

    total = sum(len(v) for v in observed.values())
    print(f"\n✅ 재생성 불가 {total}건이 baseline 과 동일 — 새 유실 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
