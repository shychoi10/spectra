#!/usr/bin/env python3
"""Spec 허브의 중복, ID와 규격 번호 형식을 검사한다.

검사 항목
---------
1. specRelease가 없는 Spec 허브는 같은 specNumber마다 하나만 있어야 한다.
   Phase-1과 Phase-4/5 적재기의 MERGE 키가 서로 다를 때 중복 노드가 생길 수
   있으므로, id 유무와 관계없이 같은 규격 번호의 노드 수를 함께 확인한다.
2. 비어 있지 않은 id가 있으면 tdoc:spec/<규격 번호의 점을 밑줄로 바꾼 값>과
   같아야 한다. 예를 들어 36.300이 숫자 변환 과정에서 36.3으로 바뀌어
   저장된 경우에는 ID 존재 여부만으로 이 오류를 찾을 수 없다.
3. specNumber는 NN.NNN 또는 그 뒤에 -숫자 구간이 붙은 형식이어야 한다.
   38.101-1과 36.714-00-00을 허용하며, 축약된 번호와 공백·줄바꿈은 거절한다.

검사 범위와 결과
----------------
specRelease가 있는 노드는 Release별 규격 노드이므로 검사에서 제외한다.
ID가 없는 허브도 규격 번호가 유효하고 같은 번호의 허브가 하나이면 허용한다.
검사 대상 허브가 없거나 WG에 접속하지 못하면 검사 실패로 처리한다.

Neo4j는 READ 세션으로 조회한다. WG별 검사 결과는
logs/common/data-integrity/spec_hub_identity_check.json에 저장한다.
모든 대상 WG에서 검사에 통과하면 종료 코드 0, 오류가 있으면 1을 반환한다.

사용:
    python3 scripts/common/data-integrity/check_spec_hub_identity.py
    python3 scripts/common/data-integrity/check_spec_hub_identity.py --wg RAN4
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from neo4j import GraphDatabase

sys.path.insert(0, str(next(p for p in Path(__file__).resolve().parents
                           if (p / ".git").exists()) / "scripts" / "common" / "common"))
import axis  # noqa: E402

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명은 공통 credentials 모듈에서 읽는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import write_json_atomic

#: WG별 포트는 axis 레지스트리에서 조회한다.
COVERED_TSGS = ("RAN",)
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)

# 3GPP spec 번호: 두 자리 시리즈 · 점 · 세 자리 본번, 그 뒤에 `-N` 분절이 몇 개든.
SPEC_NUMBER = re.compile(r"[0-9]{2}\.[0-9]{3}(?:-[0-9]+)*")

Q_HUBS = """
MATCH (s:Spec) WHERE s.specRelease IS NULL
RETURN s.specNumber AS specNumber, s.id AS id, elementId(s) AS eid
"""


def canonical_spec_id(spec_number: str) -> str:
    return "tdoc:spec/" + spec_number.replace(".", "_")


def check_wg(wg: str) -> dict:
    driver = GraphDatabase.driver(
        f"bolt://localhost:{BOLT_PORTS[wg]}", auth=credentials.neo4j_auth()
    )
    try:
        with driver.session(default_access_mode="READ") as session:
            rows = [dict(r) for r in session.run(Q_HUBS)]
    finally:
        driver.close()

    with_id: dict[str, list[str]] = {}
    without_id: dict[str, list[str]] = {}
    truncated, malformed, numberless = [], [], []

    for r in rows:
        sn, sid = r["specNumber"], r["id"]
        if sn is None or sn == "":
            numberless.append(r["eid"])
            continue
        if not isinstance(sn, str) or not SPEC_NUMBER.fullmatch(sn):
            malformed.append({"specNumber": sn, "id": sid})
            continue
        if sid is not None and sid != "":
            with_id.setdefault(sn, []).append(sid)
            if sid != canonical_spec_id(sn):
                truncated.append({"specNumber": sn, "id": sid, "expected": canonical_spec_id(sn)})
        else:
            without_id.setdefault(sn, []).append(r["eid"])

    split = sorted(sn for sn in set(with_id) | set(without_id)
                   if len(with_id.get(sn, [])) + len(without_id.get(sn, [])) > 1)

    return {
        "wg": wg,
        "hubs": len(rows),
        "split": split,
        "truncated": truncated,
        "malformed": malformed,
        "numberless": numberless,
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wg", default="ALL", choices=["ALL", *BOLT_PORTS])
    args = ap.parse_args(argv[1:])

    targets = list(BOLT_PORTS) if args.wg == "ALL" else [args.wg]
    results, blocking = [], 0

    for wg in targets:
        try:
            r = check_wg(wg)
        except Exception as exc:
            print(f"🔴 [{wg}] 닿지 못함: {exc}")
            results.append({"wg": wg, "error": str(exc)})
            blocking += 1
            continue
        results.append(r)

        bad = len(r["split"]) + len(r["truncated"]) + len(r["malformed"]) + len(r["numberless"])
        if r["hubs"] == 0:
            print(f"🔴 [{wg}] 비-release Spec 허브 0 — 위반이 없는 것이 아니라 검사 대상이 없다")
            blocking += 1
            continue
        blocking += bad
        mark = "🔴" if bad else "✅"
        print(f"{mark} [{wg}] 비-release Spec 허브 {r['hubs']}")
        for sn in r["split"]:
            print(f"  🔴 한 spec 이 두 노드로: {sn}")
        for t in r["truncated"]:
            print(f"  🔴 id 가 정본형이 아니다: {t['id']} (기대 {t['expected']})")
        for m in r["malformed"]:
            print(f"  🔴 specNumber 형태 이탈: {m['specNumber']!r} (id={m['id']})")
        for eid in r["numberless"]:
            print(f"  🔴 specNumber 가 없는 허브: {eid}")

    out = PROJECT_ROOT / "logs" / "common" / "data-integrity" / "spec_hub_identity_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out, results)
    print(f"\n기록: {out.relative_to(PROJECT_ROOT)}")

    if not targets:
        print("🔴 검사 대상 WG 없음")
        return 1
    if blocking:
        print(f"🔴 Spec 허브 신원 위반 {blocking}건")
        return 1
    print("✅ 모든 WG 에서 한 spec 은 한 노드이고, id 는 정본형이다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
