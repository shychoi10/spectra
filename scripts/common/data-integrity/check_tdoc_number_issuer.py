#!/usr/bin/env python3
"""WG 의 TDoc 신원이 그 WG 가 발급한 번호인지 검사한다.

TDoc 번호의 머리는 발급한 WG 다(`R2-1813522` 은 RAN2 가 발급했다). 다른 WG 의 번호로 이 WG 의 신원을
세우면 두 가지가 틀어진다.

  * 다른 WG 문서의 사본 폴더(RAN2#103 의 `R1-1810002` 는 RAN1 의 같은 번호 문서와 바이트가 같다)가 이 WG
    의 산출 · VDB · KG 에 서서, 같은 문서가 두 WG 에서 서로 다른 신원으로 검색되고 이 WG 의 회의 계수에 든다.
  * KG 에 꼬리가 붙은 이름(`R3-237153_attach_S2-2311681`)으로 Tdoc 노드가 서면, 그 노드는 이 WG 의 TDoc 목록
    어디에도 없는 신원이다. 첨부 파일은 앞머리 번호의 TDoc zip 에 실려 온 것이고, 그 번호의 노드가 이미 있다.

기존 검사는 이를 보지 못한다. `tdoc_identifier_hygiene` 과 `kg_tdoc_identity` 의 번호 규칙
(`common.tdoc_number.tdoc_number_of`)은 꼴만 정규화하고 꼬리 이름을 일부러 보존하며 머리를 WG 와 견주지
않는다. backfill 노드의 근거로 받는 같은 이름의 파싱 산출은 그 노드가 있어서 생긴 것이라 근거가 순환한다.
이 검사는 파싱 산출에 기대지 않는 사실, 번호의 발급 WG 하나만 본다.

불변식
------
1. KG: WG N 인스턴스에서 `tdocNumber` 가 있는 모든 Tdoc 은 `R{N}-<숫자>` 와 전체 일치한다(꼬리 없음).
2. 파싱 산출: `vectordb/parsed/tdocs/RAN{N}/<회의>/<이름>/` 의 이름이 TDoc 번호 꼴이면 머리가 `R{N}` 이다.
   이 WG 번호 뒤에 꼬리가 붙은 이름(첨부)은 앞머리 번호의 메타데이터로 서는 산출 단위라 허용한다.

Qdrant 의 `tdocNumber` 는 파싱 트리에서 적재되므로 트리와의 신원 집합은 `vdb_tree_parity`(--with-parity)가
본다. 여기서 수백만 포인트를 다시 훑지 않는다.

원인은 파서(`scripts/tsg/RAN/formal/RAN{1..5}/phase-6/tdoc-parser/03_parse_full_scope.py` 의 `meeting_slots`)가
다른 WG 번호 폴더에 자리를 주지 않는 것으로 고친다. 이 검사는 그 수정의 회귀와, 파서 밖에서 KG 에 세운 노드를 잡는다.

판정
----
위반 0 이면 exit 0, 아니면 exit 1. 접속하지 못한 WG, Tdoc 을 하나도 읽지 못한 WG, 파싱 트리가 없는 WG 도
exit 1 이다(검사 대상 0 은 위반 0 이 아니다).

사용:
    python3 scripts/common/data-integrity/check_tdoc_number_issuer.py
    python3 ... --wg RAN2
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from neo4j import GraphDatabase

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import axis, credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

COVERED_TSGS = ("RAN",)
BOLT_PORTS = axis.bolt_ports(COVERED_TSGS)
PARSED_BASE = PROJECT_ROOT / "vectordb" / "parsed" / "tdocs"
#: TDoc 번호 꼴의 머리(`R2` · `RP` · `S2`). 파서의 `_TDOC_ISSUER` 와 같은 판정이다.
ISSUER = re.compile(r"([A-Za-z]+\d*)-\d")


def own_issuer(wg: str) -> str:
    return axis.tdoc_prefix(wg).removesuffix("-")


def check_kg(wg: str) -> tuple[int, list[str]]:
    canon = re.compile(re.escape(axis.tdoc_prefix(wg)) + r"[0-9]+")
    driver = GraphDatabase.driver(f"bolt://localhost:{BOLT_PORTS[wg]}", auth=credentials.neo4j_auth())
    try:
        with driver.session(default_access_mode="READ") as session:
            numbers = [r["n"] for r in session.run(
                "MATCH (t:Tdoc) WHERE t.tdocNumber IS NOT NULL RETURN t.tdocNumber AS n")]
    finally:
        driver.close()
    return len(numbers), sorted(
        n if isinstance(n, str) else repr(n)
        for n in numbers if not isinstance(n, str) or not canon.fullmatch(n))


def check_tree(wg: str) -> tuple[int, list[str]]:
    base = PARSED_BASE / wg
    if not base.is_dir():
        raise FileNotFoundError(f"파싱 산출 트리 부재: {base.relative_to(PROJECT_ROOT)}")
    own = own_issuer(wg)
    n, bad = 0, []
    for meeting in sorted(p for p in base.iterdir() if p.is_dir()):
        for unit in sorted(p for p in meeting.iterdir() if p.is_dir()):
            n += 1
            m = ISSUER.match(unit.name)
            if m and m.group(1).upper() != own:
                bad.append(f"{meeting.name}/{unit.name}")
    return n, bad


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--wg", default="ALL", choices=["ALL", *BOLT_PORTS])
    args = ap.parse_args(argv[1:])

    targets = list(BOLT_PORTS) if args.wg == "ALL" else [args.wg]
    if not targets:
        print("🔴 검사할 WG가 없습니다")
        return 1
    results, blocking = [], 0
    for wg in targets:
        try:
            n_kg, bad_kg = check_kg(wg)
            n_tree, bad_tree = check_tree(wg)
        except Exception as exc:
            print(f"🔴 [{wg}] 검사하지 못함: {exc}")
            results.append({"wg": wg, "error": str(exc)})
            blocking += 1
            continue
        results.append({"wg": wg, "kg_tdocs": n_kg, "kg_violations": bad_kg,
                        "tree_units": n_tree, "tree_violations": bad_tree})
        if n_kg == 0 or n_tree == 0:
            print(f"🔴 [{wg}] 검사 대상 0 — KG Tdoc {n_kg} · 파싱 단위 {n_tree}")
            blocking += 1
            continue
        bad = len(bad_kg) + len(bad_tree)
        blocking += bad
        print(f"{'🔴' if bad else '✅'} [{wg}] KG Tdoc {n_kg:,} 중 `{own_issuer(wg)}-<숫자>` 아님 {len(bad_kg)} · "
              f"파싱 단위 {n_tree:,} 중 다른 WG 번호 {len(bad_tree)}")
        for n in bad_kg:
            print(f"  🔴 KG: {n!r}")
        for n in bad_tree:
            print(f"  🔴 파싱 산출: {n!r}")

    out = PROJECT_ROOT / "logs" / "common" / "data-integrity" / "tdoc_number_issuer_check.json"
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(out, results)
    except (OSError, ValueError) as exc:
        print(f"🔴 검사 결과 저장 실패: {exc}")
        return 1
    print(f"\n기록: {out.relative_to(PROJECT_ROOT)}")
    if blocking:
        print(f"🔴 TDoc 번호 발급 WG 위반 {blocking}건")
        return 1
    print("✅ 모든 WG 에서 KG Tdoc 은 제 WG 의 정규 번호로 서고, 파싱 산출에 다른 WG 번호가 없다")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
