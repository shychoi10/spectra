#!/usr/bin/env python3
"""04_ccr_coverage.py — E-4 CCR(잔여 고립도) 이중 티어 전량 산출 + Section 측정불능 분리 (RAN5)

Spec: docs/tsg/RAN/email/RAN5/phase-4/design-spec/anchor_health_spec.md
      §5(CCR 계약: ① 이중 티어 — CCR_naive = 전 state 앵커 기준(S0 §6 표의 재현) /
      CCR_confirmed = active + provisional을 커버로 인정(candidate 는 승인 전이라
      커버 주장에 넣지 않는 보수 티어). 두 값 모두 클래스별 분자·분모 병기, 단일
      대표값 금지 ② 측정불능 분리 — Section (spec, 절) 쌍 중 미임베딩 쌍(수는 계약 `ccr.pairs`)은
      의미 후보 생성 자체가 불가했던 커버리지 공백이므로 그 isolated 는 "관련 이메일
      없음"이 아니라 측정 불능: 분모에서 분리 집계(측정가능 분모 + 불능 건수 병기).
      AgendaItem 에도 같은 주의 문구(앵커 부재 ≠ 심의 부재)를 계약으로 명시
      ③ KG read-only 집계(결정론) ④ §5-4 CR 7번째 클래스 편입(E-3 결정론 cr 채널
      증설의 하류) + CR/Tdoc 비서로소 집계 원칙) §9(LLM·임베딩 0) §10(읽기 전용)
Ontology: ontology/schema/email-ontology.ttl (E층 분리 — D `ontology/schema/tdoc-ontology.ttl` FROZEN.
      E↔D 연결은 ANCHORS 엣지뿐이며 본 스크립트는 D 7클래스의 incoming ANCHORS
      유무만 읽기 전용으로 집계한다: Neo4j 읽기 + Qdrant payload scroll → JSON 산출,
      어떤 저장소에도 쓰기 0)
Cycle: Email Layer E-4 S3 — Script ④
배경: CCR = isolated / 모집단(S0 §0) — 앵커가 하나도 닿지 않은 D 노드 비율로 커버리지
      공백을 감시한다. naive 티어는 계약치 재현 게이트(불일치 = 코퍼스 변동
      = ABORT, spec 재검증이 먼저)이고, confirmed 티어는 승인된 앵커만 인정하는 보수
      티어다 — E-4 보관 실행에서는 promotion 미실행으로 E-1 easy 채널의 active만 유효 =
      Spec 허브 클래스만 커버 가능하고, 의미·결정론 채널 대상 6클래스는 전건
      candidate 라 confirmed 커버 0 이 정상이다(0 = "승인된 커버 없음"이지 "관련
      이메일 없음" 아님). Section 은 sectionId 인코딩 `{spec}-Rel-{N}-{sectionNumber}`
      에서 (spec, 절) 쌍을 도출해 `ran5_ts_sections` payload (specNumber,
      sectionNumber) 쌍과 대조하고(계약 `ccr.pairs` 재현), anchored ∩ 측정불능 = 0 을
      게이트로 건다(위반 = 인코딩 가정 또는 후보 생성 경로 가정 붕괴).
사용: python3 scripts/tsg/RAN/email/RAN5/phase-4/neo4j/04_ccr_coverage.py
      (Qdrant 6333 + Neo4j RAN5 필요 · 읽기 전용 · 재실행 결정론 동일 산출)
재비준: ... 04_ccr_coverage.py --ratify-ccr --basis "<왜 다시 비준하는가>"
      (READ 세션 + 읽기 전용 payload scroll 로 ccr 절만 다시 재서 비준 계약에 새 기록을 덧붙이고
      끝낸다 — 산출 · 그래프 쓰기 0, 옛 기록은 그대로 남는다)
LLM 호출: 없음 (임베딩 포함 외부 API 호출 0 — Spec §9)

## Changelog
- 1.2.0: `--ratify-ccr --basis` 재비준 경로(scope_contract.ratify 공통 경로)를 추가했다 — 본 실행과
  같은 Cypher · 집계 함수로 잰다. Neo4j 세션을 READ 로 열었다. 주석 · 진행 출력의 계약 수치를 지우고
  계약 절을 가리키게 했다.
- 1.1.0: EXPECTED_* 계약치를 코드 리터럴 대신 docs 의 비준 계약(ratified_scope_contract.json, `ccr` 절)에서 읽는다 — 값은 바꾸지 않았다.
- 1.0.0: 최초 작성.
"""
from __future__ import annotations

__version__ = "1.2.0"

import argparse
import importlib.util
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from neo4j import READ_ACCESS, GraphDatabase

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

# 실측 계약치의 정본 = docs 의 비준 계약(scope_contract.contract_path) 한 벌이다 — 아래 EXPECTED_* 는
# 그 계약의 현재 절을 읽을 뿐 수치를 코드에 다시 적지 않는다(리터럴은 두 번째 정본이 되어 갈린다).
# 불일치 = 코퍼스 변동이므로 spec 재검증 후 재비준이 먼저다.
_CONTRACT_SRC = (axis.tree_path("scripts", tsg="RAN", track="email", root=_ROOT)
                 / "common" / "phase-4" / "scope_contract.py")
_spec = importlib.util.spec_from_file_location("email_e4_scope_contract", _CONTRACT_SRC)
scope_contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scope_contract)
WG = "RAN5"
QDRANT = "http://localhost:6333"
TS_COLLECTION = "ran5_ts_sections"
NEO4J_URI = axis.bolt_uri("RAN5")
NEO4J_AUTH = credentials.neo4j_auth()
STATS_PATH = _ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_ccr_stats.json"

if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    _CCR, _CCR_META = scope_contract.current(WG, "ccr")
# naive 계약치(S0 §6 실측 → cr 채널 증설 재계약, Spec §5-4) — 불일치 = 코퍼스 변동이므로
# spec 재검증이 먼저다(ABORT). ccr = isolated / population (S0 §0 정의), 6자리 반올림 대조.
# Tdoc covered 는 cr 앵커가 :CR:Tdoc 이중 라벨 노드에 착지한 cr-귀속분을 포함한다.
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_NAIVE = _CCR["naive"]
# 앵커 state 분해(스크립트 ① 전이 뒤 상태 + E-3 cr 채널 증설분 — 값은 계약 `ccr.states`,
# 전이 면제 여부는 계약 `transition` 절) —
# read-only 실행의 보존 확인용 계약.
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_STATES = _CCR["states"]
# CR/Tdoc 비서로소 계약(Spec §5-4) — 이중 라벨 이동 귀속의 전제 재현.
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_CR_DUAL = _CCR["cr_dual"]
# Section 측정가능성(E-3 S5 known limitation): KG (spec, 절) 쌍 중 TS 컬렉션 임베딩 / 미임베딩 /
# 임베딩-only 쌍 수와 point 수 — 값은 계약 `ccr.pairs` · `ccr.ts_points` 에서 읽는다.
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_TS_POINTS = _CCR["ts_points"]
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_PAIRS = _CCR["pairs"]

CLASS_ORDER = ["Tdoc", "Resolution", "Section", "Meeting", "AgendaItem", "Spec", "CR"]

# 🔴 count(x) 집계와 EXISTS{}/count{} per-row 표현식을 한 RETURN 에 섞으면 후자가
# 암묵 grouping key 가 되어 다중 행이 반환된다(실측 확인). 전부 집계식으로 구성한다.
CY_CLASS = """
MATCH (x:{label})
RETURN count(x) AS pop,
       sum(CASE WHEN EXISTS {{ (x)<-[:ANCHORS]-() }} THEN 1 ELSE 0 END) AS cov_naive,
       sum(CASE WHEN EXISTS {{ (x)<-[a:ANCHORS]-()
                               WHERE a.state IN ['active', 'provisional'] }}
           THEN 1 ELSE 0 END) AS cov_confirmed
"""
CY_STATES = """
MATCH ()-[a:ANCHORS]->()
RETURN a.state AS state, count(*) AS n
"""
CY_SECTION_NODES = """
MATCH (x:Section)
RETURN x.sectionId AS sid,
       EXISTS { (x)<-[:ANCHORS]-() } AS anchored,
       EXISTS { (x)<-[a:ANCHORS]-()
                WHERE a.state IN ['active', 'provisional'] } AS anchored_confirmed
"""
CY_CR_DUAL = """
MATCH (x:CR)
RETURN count(x) AS cr_pop,
       sum(CASE WHEN x:Tdoc THEN 1 ELSE 0 END) AS dual
"""

NOTE_CONFIRMED = (
    "confirmed 티어에서 Spec 외 6클래스의 covered=0 은 promotion 미실행 상태의 "
    "구조적 결과(의미·결정론 채널 앵커 전건 candidate)이며 '관련 이메일 없음'이 "
    "아니다. candidate 는 승인 전이므로 커버 주장에 넣지 않는다(Spec §5-1)."
)
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    NOTE_SECTION = (
        f"(spec, 절) {EXPECTED_PAIRS['kg']:,}쌍 중 미임베딩 {EXPECTED_PAIRS['unembedded']:,}쌍은 의미 후보 생성 자체가 불가했던 커버리지 "
        "공백 — 해당 노드의 isolated 는 '관련 이메일 없음'이 아니라 측정 불능이므로 "
        "분모에서 분리 집계한다(Spec §5-2)."
    )
NOTE_AGENDA = (
    "AgendaItem 의 높은 CCR 은 앵커 부재이지 심의 부재가 아니다 — 결정론 채널은 "
    "메일 태그 표면형(회의·AI 표기)이 잡히는 경우만 후보를 만들므로 표기 없이 "
    "논의된 안건은 여기서 보이지 않는다(Spec §5-2)."
)
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    NOTE_CR = (
        f"CR 모집단은 Tdoc 과 비서로소 — {EXPECTED_CR_DUAL['cr_pop']:,} 중 {EXPECTED_CR_DUAL['dual']:,} 가 :CR:Tdoc 이중 라벨(CR-전용 "
        f"{EXPECTED_CR_DUAL['cr_pop'] - EXPECTED_CR_DUAL['dual']:,})이므로 클래스 간 covered/isolated 합산 금지. cr 채널 앵커가 이중 라벨 노드에 "
        "착지하므로 Tdoc naive covered 에도 cr-귀속분이 포함된다(Spec §5-4)."
    )


def scroll_embedded_pairs():
    """ran5_ts_sections payload 전량 scroll → (specNumber, sectionNumber) distinct 쌍."""
    pairs: set[tuple[str, str]] = set()
    points = 0
    offset, offsets, identities = None, set(), set()
    while True:
        body = {
            "limit": 1000,
            "with_payload": ["specNumber", "sectionNumber"],
            "with_vector": False,
        }
        if offset is not None:
            body["offset"] = offset
        req = urllib.request.Request(
            f"{QDRANT}/collections/{TS_COLLECTION}/points/scroll",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            res = json.load(resp)["result"]
        for p in res["points"]:
            pl = p.get("payload", {})
            identity = p.get("id")
            pair = (pl.get("specNumber"), pl.get("sectionNumber"))
            if (type(identity) not in (int, str) or identity == ""
                    or identity in identities):
                raise ValueError("TS point 신원이 없거나 중복입니다")
            if not all(isinstance(v, str) and v.strip() for v in pair):
                raise ValueError("TS specNumber/sectionNumber는 비어 있지 않은 문자열이어야 합니다")
            identities.add(identity)
            pairs.add(pair)
            points += 1
        offset = res.get("next_page_offset")
        if offset is None:
            break
        token = json.dumps(offset, sort_keys=True)
        if token in offsets:
            raise ValueError("TS scroll 페이지 offset 반복")
        offsets.add(token)
    return pairs, points


def sid_pair(sid: str) -> tuple[str, str]:
    """sectionId `{spec}-Rel-{N}-{sectionNumber}` → (spec, sectionNumber)."""
    if not isinstance(sid, str):
        raise ValueError(f"sectionId는 문자열이어야 합니다: {sid!r}")
    spec, sep, tail = sid.partition("-Rel-")
    if not sep or "-" not in tail:
        raise ValueError(f"sectionId 인코딩 가정 위반: {sid!r}")
    release, _, sn = tail.partition("-")
    if not spec.strip() or not re.fullmatch(r"[0-9]+", release) or not sn.strip():
        raise ValueError(f"sectionId 인코딩 가정 위반: {sid!r}")
    return spec, sn


def tier(pop: int, covered: int) -> dict:
    if type(pop) is not int or type(covered) is not int or not 0 <= covered <= pop:
        raise ValueError("CCR 모집단/covered는 0 ≤ covered ≤ population 정수여야 합니다")
    return {
        "population": pop,
        "covered": covered,
        "isolated": pop - covered,
        "ccr": (pop - covered) / pop if pop else None,
    }


def class_tiers(record):
    naive = tier(record["pop"], record["cov_naive"])
    confirmed = tier(record["pop"], record["cov_confirmed"])
    if confirmed["covered"] > naive["covered"]:
        raise ValueError("CCR confirmed covered가 naive covered를 초과합니다")
    return naive, confirmed


def anchor_states(session):
    states = {}
    for row in session.run(CY_STATES):
        state, count = row["state"], row["n"]
        if (not isinstance(state, str) or not state.strip() or state in states
                or type(count) is not int or count <= 0):
            raise ValueError("CCR state 집계 신원/양의 정수 계약 위반")
        states[state] = count
    return states


def section_rows(session):
    rows, identities = [], set()
    for record in session.run(CY_SECTION_NODES):
        sid = record["sid"]
        pair = sid_pair(sid)
        anchored, confirmed = record["anchored"], record["anchored_confirmed"]
        if sid in identities or type(anchored) is not bool or type(confirmed) is not bool:
            raise ValueError("Section 신원 중복 또는 anchored 불리언 계약 위반")
        if confirmed and not anchored:
            raise ValueError("Section confirmed 앵커는 naive 앵커에도 포함되어야 합니다")
        identities.add(sid)
        rows.append((pair, anchored, confirmed))
    return rows


def check_section_counts(rows, naive, confirmed):
    """The row partition and both aggregate tiers describe the same Section nodes."""
    actual = (len(rows), sum(a for _p, a, _c in rows), sum(c for _p, _a, c in rows))
    expected = (naive["population"], naive["covered"], confirmed["covered"])
    if actual != expected:
        raise ValueError(f"Section 행/집계 불일치: {actual} != {expected}")


def cr_dual_counts(record):
    tier(record["cr_pop"], record["dual"])
    return {"cr_pop": record["cr_pop"], "dual": record["dual"]}


def rounded_ccr(value):
    """An empty class has no denominator; retain the contract's null value."""
    return None if value is None else round(value, 6)


def display_ccr(value):
    return "n/a" if value is None else f"{value:.6f}"


def measure_ccr_section():
    """ccr 절을 READ 세션 + 읽기 전용 payload scroll 로 다시 잰다(계약 대조 없음 — 재비준용 측정).

    본 실행과 같은 Cypher(CY_STATES · CY_CLASS · CY_CR_DUAL · CY_SECTION_NODES) · `tier` · `sid_pair` ·
    `scroll_embedded_pairs` 를 쓴다. naive ccr 은 계약 형식대로 6자리 반올림이다.
    """
    drv = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with drv.session(default_access_mode=READ_ACCESS) as ses:
            states = anchor_states(ses)
            naive = {}
            section_tiers = None
            for lb in CLASS_ORDER:
                rec = ses.run(CY_CLASS.format(label=lb)).single(strict=True)
                t, confirmed = class_tiers(rec)
                if lb == "Section":
                    section_tiers = (t, confirmed)
                naive[lb] = {"population": t["population"], "covered": t["covered"],
                             "ccr": None if t["ccr"] is None else round(t["ccr"], 6)}
            dual_rec = ses.run(CY_CR_DUAL).single(strict=True)
            cr_dual = cr_dual_counts(dual_rec)
            rows = section_rows(ses)
            check_section_counts(rows, *section_tiers)
            kg_pairs = {pair for pair, _anchored, _confirmed in rows}
    finally:
        drv.close()
    emb_pairs, ts_points = scroll_embedded_pairs()
    pairs = {"kg": len(kg_pairs), "embedded": len(kg_pairs & emb_pairs),
             "unembedded": len(kg_pairs - emb_pairs), "embedded_only": len(emb_pairs - kg_pairs)}
    value = {"naive": naive, "states": states, "cr_dual": cr_dual, "ts_points": ts_points, "pairs": pairs}
    return value, {"ts_collection": TS_COLLECTION}


def ratify_ccr(basis: str) -> dict:
    value, measure = measure_ccr_section()
    run_ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entry = scope_contract.ratify(
        WG, {"ccr": value}, script=f"{Path(__file__).name} {__version__}",
        kind="재측정 — READ 세션(CY_STATES · CY_CLASS · CY_CR_DUAL · CY_SECTION_NODES) + 읽기 전용 payload scroll",
        basis=basis, ratified_run=run_ts, measure={"ccr": measure})
    print("[ratify] 산출 · 그래프 쓰기 0 — 본 실행은 재비준 뒤 옵션 없이 한다")
    return entry


RATIFY_SECTIONS = {"ccr": "ccr 절(naive 7클래스 · state 분해 · CR/Tdoc 이중 라벨 · TS point · 절 쌍)을 다시 잰다"}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=f"E-4 CCR 이중 티어 산출 ({WG})")
    scope_contract.add_ratify_args(ap, RATIFY_SECTIONS)
    args = ap.parse_args(argv)
    args.ratify = scope_contract.selected_sections(ap, args, RATIFY_SECTIONS)
    return args


def main(argv=None) -> int:
    scope_contract.require_execution(globals())
    args = parse_args(argv)
    if args.ratify:
        ratify_ccr(args.basis)
        return 0
    failures: list[str] = []
    drv = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)

    try:
        with drv.session(default_access_mode=READ_ACCESS) as ses:
            # [1/4] 앵커 state 분해 — read-only 실행의 보존 확인(계약 대조).
            print("[1/4] ANCHORS state 분해 + 보존 계약 대조")
            states = anchor_states(ses)
            print(f"  states = {states}")
            if states != EXPECTED_STATES:
                failures.append(f"state 분해 불일치: {states} != {EXPECTED_STATES}")

            # [2/4] 7클래스 × 이중 티어 (naive = 계약치 재현 게이트, Spec §5-4).
            print("[2/4] 7클래스 이중 티어 CCR (naive = 계약치 재현, Spec §5-4)")
            classes: dict[str, dict] = {}
            for lb in CLASS_ORDER:
                rec = ses.run(CY_CLASS.format(label=lb)).single(strict=True)
                pop, cn = rec["pop"], rec["cov_naive"]
                naive, conf = class_tiers(rec)
                exp = EXPECTED_NAIVE[lb]
                if (
                    pop != exp["population"]
                    or cn != exp["covered"]
                    or rounded_ccr(naive["ccr"]) != rounded_ccr(exp["ccr"])
                ):
                    failures.append(
                        f"{lb} naive 불일치: pop={pop} cov={cn} "
                        f"ccr={rounded_ccr(naive['ccr'])} != {exp}"
                    )
                classes[lb] = {"naive": naive, "confirmed": conf}
                print(
                    f"  {lb:11s} naive {naive['isolated']:>7,}/{pop:>7,}"
                    f" = {display_ccr(naive['ccr'])} | confirmed {conf['isolated']:>7,}/{pop:>7,}"
                    f" = {display_ccr(conf['ccr'])}"
                )
            classes["AgendaItem"]["note"] = NOTE_AGENDA

            # CR/Tdoc 이중 라벨 게이트(Spec §5-4) — 비서로소 전제의 재현 확인.
            dual_rec = ses.run(CY_CR_DUAL).single(strict=True)
            cr_dual = cr_dual_counts(dual_rec)
            print(f"  CR/Tdoc 이중 라벨 = {cr_dual}")
            if cr_dual != EXPECTED_CR_DUAL:
                failures.append(f"CR/Tdoc 이중 라벨 불일치: {cr_dual} != {EXPECTED_CR_DUAL}")
            classes["CR"]["note"] = NOTE_CR
            classes["CR"]["tdoc_dual_label"] = cr_dual

            # [3/4] Section 측정불능 분리 — 쌍 재현(계약 `ccr.pairs`) + 노드 분할 + 게이트.
            print(f"[3/4] Section 측정가능성 분리 (계약 pairs {EXPECTED_PAIRS['kg']:,}/{EXPECTED_PAIRS['embedded']:,}/{EXPECTED_PAIRS['unembedded']:,} 재현 + anchored∩불능=0)")
            rows = section_rows(ses)
            check_section_counts(rows, classes["Section"]["naive"], classes["Section"]["confirmed"])
    finally:
        drv.close()


    kg_pairs = {p for p, _, _ in rows}
    emb_pairs, ts_points = scroll_embedded_pairs()
    pair_stats = {
        "kg": len(kg_pairs),
        "embedded": len(kg_pairs & emb_pairs),
        "unembedded": len(kg_pairs - emb_pairs),
        "embedded_only": len(emb_pairs - kg_pairs),
    }
    print(f"  ts_points={ts_points:,} · pairs={pair_stats}")
    if ts_points != EXPECTED_TS_POINTS:
        failures.append(f"ran5_ts_sections point 수 불일치: {ts_points} != {EXPECTED_TS_POINTS}")
    if pair_stats != EXPECTED_PAIRS:
        failures.append(f"쌍 대조 불일치: {pair_stats} != {EXPECTED_PAIRS}")

    measurable = [(a, c) for p, a, c in rows if p in emb_pairs]
    unmeasurable = [(a, c) for p, a, c in rows if p not in emb_pairs]
    anchored_unmeasurable = sum(1 for a, _ in unmeasurable if a)
    if anchored_unmeasurable != 0:
        failures.append(f"anchored ∩ 측정불능 노드 = {anchored_unmeasurable} (0 이어야 함)")

    m_pop = len(measurable)
    sec = classes["Section"]
    sec["measurability"] = {
        "pairs": pair_stats,
        "nodes": {"measurable": m_pop, "unmeasurable": len(unmeasurable)},
        "anchored_unmeasurable_nodes": anchored_unmeasurable,
        "measurable_denominator": {
            "naive": tier(m_pop, sum(1 for a, _ in measurable if a)),
            "confirmed": tier(m_pop, sum(1 for _, c in measurable if c)),
        },
        "note": NOTE_SECTION,
    }
    mn = sec["measurability"]["measurable_denominator"]["naive"]
    print(
        f"  nodes measurable={m_pop:,} unmeasurable={len(unmeasurable):,}"
        f" anchored∩불능={anchored_unmeasurable}"
        f" | 측정가능 분모 naive {mn['isolated']:,}/{m_pop:,} = {display_ccr(mn['ccr'])}"
    )

    # [4/4] JSON 기록 (read-only 집계 산출물).
    print("[4/4] JSON 기록")
    out = {
        "run_ts": datetime.now(timezone.utc).isoformat(),
        "script": Path(__file__).name,
        "version": __version__,
        "definition": "ccr = isolated / population (S0 §0); 티어별 분자·분모 병기 (Spec §5-1)",
        "anchor_states": states,
        "classes": classes,
        "confirmed_tier_note": NOTE_CONFIRMED,
        "gates": {
            "naive_reproduction_s0_6": "PASS" if not any("naive 불일치" in f for f in failures) else "FAIL",
            "state_preservation": "PASS" if states == EXPECTED_STATES else "FAIL",
            "section_pairs_reproduction": "PASS" if pair_stats == EXPECTED_PAIRS else "FAIL",
            "anchored_unmeasurable_zero": "PASS" if anchored_unmeasurable == 0 else "FAIL",
            "cr_tdoc_dual_label": "PASS" if cr_dual == EXPECTED_CR_DUAL else "FAIL",
            "read_only": True,
        },
    }
    write_json_atomic(STATS_PATH, out)
    print(f"  기록 → {STATS_PATH.relative_to(_ROOT)}")

    if failures:
        print("ABORT — 계약 게이트 불일치 (코퍼스 변동 여부 스펙 재검증이 먼저):")
        for f in failures:
            print(f"  ✗ {f}")
        return 1
    print("S3_SCRIPT4_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
