#!/usr/bin/env python3
"""cq_probe_anchor_health.py — E-4 S4 앵커 lifecycle 건강도 CQ 게이트 (CQ-4-1~4-10).

각 CQ 를 정본 재현 스크립트(01/03/04) + 독립 검증기(verify_theta_manifest.py)의
상수·함수를 재사용해 라이브 Neo4j/Qdrant 상태에서 재계산·대조한다. 비준 계약과 저장 표본을 사용하며,
LLM·임베딩 호출 0(읽기 재현 전용). 결과 = cq_anchor_results.json + stdout 게이트 판정.

재현 원리:
- CQ-4-1/4-3: 라이브 CY_AUDIT + 계약 필드 null/official/stale 완비 서버측 집계
  + 저장 audit(01 시점) 대비 E-3 cr 증설 Δ(두 baked 스냅샷 per-key 차이 파생) 귀속 대조(Spec §5-4).
- CQ-4-2: 01 의 CY_SCOPE→hub_rmax→derive_era_starts→술어(tv < era_utc)를 라이브 재도출,
  저장 state 와 엣지 단위 대조(모든 stale ⟺ 술어 True; scope 밖 stale 0).
- CQ-4-4: SI = stale / decidable_population 재계산 + 판정불능 허브 분리(수는 계약 `scope` 절) + era 기반(now() 없음).
- CQ-4-5: 저장 TDS 쌍의 벡터를 ran4_ts_sections 에서 회수해 1−cos 재계산 + point 수 불변.
- CQ-4-6: 저장 SCI 표본 엔티티의 멤버 청크/스레드 벡터를 ran4_email_chunks 에서 회수,
  m03 의 Gram-항등식·직접-pairwise 두 경로 재계산 + α 를 저장 분포에서 재도출.
- CQ-4-7: m04 상수·tier·scroll 로 7클래스×2티어 CCR + Section 측정불능 분리 재계산.
- CQ-4-8: verify_theta_manifest.py subprocess (returncode 0 + "ALL PASS").
- CQ-4-9: phase-4 소스 LLM/임베딩 엔드포인트 스캔 0 + Qdrant 컬렉션 point 수 불변 + manifest qdrant_writes 0.
- CQ-4-10: manifest.semantic/theta 키가 결정론 채널(meeting/agenda/cr) 미포함 + deterministic match_key 재검증 경로.

사용: python3 scripts/tsg/RAN/email/RAN4/phase-4/verification/cq_probe_anchor_health.py
재비준: ... cq_probe_anchor_health.py --ratify-qdrant --basis "<왜 다시 비준하는가>"
      (qdrant 절만 exact count 로 다시 재서 비준 계약에 새 기록을 덧붙이고 끝낸다 — CQ 실행 · 결과 기록 0)

## Changelog
- 1.2.0: 모든 Neo4j 세션을 READ 로 연다 — 이 probe 의 Cypher 는 전부 읽기라 쓰기 세션이 필요한 경로가 없다.
- 1.1.0: `--ratify-qdrant --basis` 재비준 경로(scope_contract.ratify 공통 경로)를 추가했다. 컬렉션 이름을
  TS_COLLECTION · EMAIL_COLLECTION 한 자리로 모았다. 주석의 계약 수치를 지우고 계약 절을 가리키게 했다.
- 1.0.0: 최초 작성.
"""
from __future__ import annotations

__version__ = "1.2.0"

import argparse
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import traceback
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from neo4j import READ_ACCESS, GraphDatabase

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
if str(ROOT / "scripts/common") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts/common"))
from common.atomic_io import write_json_atomic
P4 = ROOT / "logs/tsg/RAN/email/RAN4/phase-4"
NEO4J_DIR = ROOT / "scripts/tsg/RAN/email/RAN4/phase-4/neo4j"
QDRANT = "http://localhost:6333"
TS_COLLECTION = "ran4_ts_sections"
EMAIL_COLLECTION = "ran4_email_chunks"


# ── 정본 재현 모듈 로드 (실행 경로에서 명시적으로 호출) ───────────────────
def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


m01 = m03 = m04 = None
SCOPE = SCOPE_META = TRANSITION = AUDIT = QDRANT_PTS = None
SI = MAN = SCI = TDS = None
QMETA, SCI_BY = {}, {}


def load_inputs():
    """Load CQ prerequisites before opening the graph connection."""
    global m03, m04, SCOPE, SCOPE_META, TRANSITION, AUDIT, QDRANT_PTS
    global SI, MAN, SCI, TDS, QMETA, SCI_BY, SCI_SAMPLES, SCI_SAMPLE_DETAILS
    m03 = load_module("sci03", NEO4J_DIR / "03_sci_semantic_cohesion.py")
    m04 = load_module("ccr04", NEO4J_DIR / "04_ccr_coverage.py")

    # 계약치의 정본 = docs 의 비준 계약 — 01 이 로드한 scope_contract 로 같은 계약의 현재 절을 읽는다.
    # 아래 CQ 의 기대치는 이 절들에서 오며 수치를 이 파일에 다시 적지 않는다(리터럴은 두 번째 정본이 된다).
    SCOPE, SCOPE_META = m01.scope_contract.current(m01.WG, "scope")
    TRANSITION, _ = m01.scope_contract.current(m01.WG, "transition")
    AUDIT, _ = m01.scope_contract.current(m01.WG, "audit")
    QDRANT_PTS, _ = m01.scope_contract.current(m01.WG, "qdrant")

    SI = json.loads((P4 / "s3_release_supersession_si_stats.json").read_text(encoding="utf-8"))
    MAN = json.loads((P4 / "s3_theta_manifest.json").read_text(encoding="utf-8"))
    SCI = json.loads((P4 / "s3_sci_stats.json").read_text(encoding="utf-8"))
    TDS = json.loads((P4 / "s3_tds_stats.json").read_text(encoding="utf-8"))
    QMETA = {}
    for question in json.loads((P4 / "cq_test_dataset.json").read_text(encoding="utf-8"))["questions"]:
        cid = question["id"]
        if not isinstance(cid, str) or cid in QMETA:
            raise ValueError("CQ question identity is missing or duplicated")
        QMETA[cid] = question
    if set(QMETA) != {cid for cid, _ in ORDER}:
        raise ValueError("CQ dataset must declare exactly the ten gate questions")
    SCI_BY = {}
    for entity in SCI["entities"]:
        channel, uri = entity["channel"], entity["entity_URI"]
        if (channel not in {"tdoc", "resolution", "section", "easy"}
                or not isinstance(uri, str) or not uri.strip() or (channel, uri) in SCI_BY):
            raise ValueError("SCI channel/entity identity is invalid or duplicated")
        SCI_BY[channel, uri] = entity
    SCI_SAMPLE_DETAILS = m01.scope_contract.sci_sample_contract(m01.WG, SCI["entities"])
    SCI_SAMPLES = [(sample["channel"], sample["entity_URI"]) for sample in SCI_SAMPLE_DETAILS]


# ── Qdrant 헬퍼 (urllib, 읽기 전용) ───────────────────────────────────────────
def _qpost(path: str, body: dict):
    req = urllib.request.Request(
        QDRANT + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def coll_count(coll: str) -> int:
    count = _qpost(f"/collections/{coll}/points/count", {"exact": True})["result"]["count"]
    if type(count) is not int or count < 0:
        raise ValueError("Collection count must be a nonnegative integer")
    return count


def _vec_of(pt: dict):
    v = pt.get("vector")
    if isinstance(v, dict):
        if len(v) != 1:
            raise ValueError("Expected exactly one named dense vector")
        v = next(iter(v.values()))
    return v


def retrieve_vec(coll: str, pid):
    if type(pid) not in (int, str) or isinstance(pid, str) and not pid.strip():
        raise ValueError("Requested point identity must be an integer or nonempty string")
    res = _qpost(f"/collections/{coll}/points", {"ids": [pid], "with_vector": True})["result"]
    if res and (len(res) != 1 or type(res[0].get("id")) is not type(pid)
                or res[0]["id"] != pid):
        raise ValueError("Retrieved point identity differs from the requested point")
    return _vec_of(res[0]) if res else None


def scroll_by(coll: str, key: str, value, limit: int = 512):
    out, offset, offsets, identities = [], None, set(), set()
    while True:
        body = {"filter": {"must": [{"key": key, "match": {"value": value}}]},
                "with_vector": True, "with_payload": True, "limit": limit}
        if offset is not None:
            body["offset"] = offset
        r = _qpost(f"/collections/{coll}/points/scroll", body)["result"]
        pts = r["points"]
        for point in pts:
            pid = point.get("id")
            if (type(pid) not in (int, str) or isinstance(pid, str) and not pid.strip()
                    or pid in identities or point.get("payload", {}).get(key) != value):
                raise ValueError("Filtered point identity/payload is invalid or duplicated")
            identities.add(pid)
        out.extend(pts)
        offset = r.get("next_page_offset")
        if offset is None:
            break
        token = json.dumps(offset, sort_keys=True)
        if token in offsets:
            raise ValueError("Qdrant scroll offset repeated")
        offsets.add(token)
    return out


# ── 벡터 산술 ────────────────────────────────────────────────────────────────
def _norm(v):
    array = np.asarray(v)
    if (array.ndim != 1 or not array.size or array.dtype.kind not in "fiu"
            or not np.isfinite(array).all() or any(isinstance(x, (bool, np.bool_)) for x in v)):
        raise ValueError("Expected a nonempty finite numeric vector")
    norm = math.sqrt(sum(float(x) * float(x) for x in array))
    if not math.isfinite(norm) or norm <= 0:
        raise ValueError("Expected a finite positive vector norm")
    return norm


def _cos(a, b):
    na, nb = _norm(a), _norm(b)
    if len(a) != len(b) or not math.isfinite(na * nb):
        raise ValueError("Cosine vectors must have equal dimensions and finite norm product")
    score = sum(float(x) * float(y) for x, y in zip(a, b)) / (na * nb)
    if not math.isfinite(score):
        raise ValueError("Cosine result must be finite")
    return score


def _unit(v):
    n = _norm(v)
    return [x / n for x in v]



RESULTS: list[dict] = []


def record(cid: str, status: str, actual, expected, detail: str = ""):
    meta = QMETA.get(cid, {})
    RESULTS.append({
        "id": cid, "category": meta.get("category"), "blocking": meta.get("blocking", True),
        "question": meta.get("question"), "status": status,
        "actual": actual, "expected": expected, "detail": detail})
    print(f"  [{cid}] {status} — {detail}", flush=True)


def guard(cid: str, fn):
    try:
        fn()
    except (Exception, SystemExit) as exc:  # noqa: BLE001 — CQ 별 격리, 전량 보고
        record(cid, "FAIL", f"EXCEPTION: {exc}", "no exception",
               "".join(traceback.format_exc().splitlines()[-3:]))


drv = None
FIELDS = ["entity_URI", "context_chunk_id", "relevance_score",
          "temporal_validity", "source_tier", "state"]

# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-1  field-integrity
# ══════════════════════════════════════════════════════════════════════════════
CY_FIELD_NULLS = (
    "MATCH ()-[a:ANCHORS]->() RETURN count(*) AS total, "
    + ", ".join(f"sum(CASE WHEN a.{f} IS NULL THEN 1 ELSE 0 END) AS n_{i}"
                for i, f in enumerate(FIELDS))
    + ", sum(CASE WHEN a.source_tier='official' THEN 1 ELSE 0 END) AS official"
)
CY_STALE_FIELDS = (
    "MATCH ()-[a:ANCHORS]->() WHERE a.state='stale' RETURN count(*) AS n_stale, "
    "sum(CASE WHEN a.stale_basis IS NULL THEN 1 ELSE 0 END) AS null_basis, "
    "sum(CASE WHEN a.stale_evidence IS NULL THEN 1 ELSE 0 END) AS null_evid, "
    "sum(CASE WHEN a.state_changed_run IS NULL THEN 1 ELSE 0 END) AS null_run, "
    "sum(CASE WHEN a.stale_basis <> $basis THEN 1 ELSE 0 END) AS wrong_basis"
)


def cq1():
    with drv.session(default_access_mode=READ_ACCESS) as sess:
        f = m01.q(sess, CY_FIELD_NULLS)[0]
        s = m01.q(sess, CY_STALE_FIELDS, basis=m01.STALE_BASIS)[0]
    nulls = [f[f"n_{i}"] for i in range(len(FIELDS))]
    actual = {"total": f["total"], "field_nulls": dict(zip(FIELDS, nulls)),
              "source_tier_official": f["official"], "stale_total": s["n_stale"],
              "stale_null_basis": s["null_basis"], "stale_null_evidence": s["null_evid"],
              "stale_null_run": s["null_run"], "stale_wrong_basis": s["wrong_basis"],
              "stale_basis_const": m01.STALE_BASIS}
    exp_total, exp_stale = AUDIT["live"]["anchors_total"], TRANSITION["stale_total"]
    expected = {"total": exp_total, "field_nulls_all": 0, "source_tier_official": 0,
                "stale_total": exp_stale, "stale_meta_nulls": 0, "stale_wrong_basis": 0}
    ok = (f["total"] == exp_total and all(n == 0 for n in nulls) and f["official"] == 0
          and s["n_stale"] == exp_stale and s["null_basis"] == 0 and s["null_evid"] == 0
          and s["null_run"] == 0 and s["wrong_basis"] == 0)
    record("CQ-4-1", "PASS" if ok else "FAIL", actual, expected,
           f"6필드 null={nulls} official={f['official']} stale={s['n_stale']} "
           f"stale메타null=({s['null_basis']},{s['null_evid']},{s['null_run']}) "
           f"wrong_basis={s['wrong_basis']}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-2  stale-predicate  (01 main [2]-[5] 읽기 전용 재도출: tv < era_utc)
# ══════════════════════════════════════════════════════════════════════════════
CY_TOTAL_STALE = "MATCH ()-[a:ANCHORS]->() WHERE a.state='stale' RETURN count(*) AS n"


def cq2():
    with drv.session(default_access_mode=READ_ACCESS) as sess:
        rows = m01.q(sess, m01.CY_SCOPE)
        hubs = set()
        for row in rows:
            hub, count, releases = row["hub"], row["n_anchor"], row["variant_releases"]
            if (not isinstance(hub, str) or not hub.strip() or hub in hubs
                    or type(count) is not int or count <= 0 or not isinstance(releases, list)
                    or any(m01.rel_num(value) is None for value in releases)):
                raise ValueError("Spec hub 신원/모집단/release 형식 계약 위반")
            hubs.add(hub)
        decidable = [r for r in rows if r["variant_releases"]]
        undecidable = [r for r in rows if not r["variant_releases"]]
        population = sum(r["n_anchor"] for r in rows)
        pop_decidable = sum(r["n_anchor"] for r in decidable)
        pop_undecidable = population - pop_decidable
        # hub → R_max(h)
        hub_rmax = {}
        for r in decidable:
            nums = [m01.rel_num(x) for x in r["variant_releases"]]
            nums = [n for n in nums if n is not None]
            hub_rmax[r["hub"]] = f"Rel-{max(nums)}"
        boundary_by_rel = {r["rel"]: r["boundary_mtg"] for r in m01.boundary_rows(sess)}
        sanity_rels = {f"Rel-{n}" for n in range(16, 21)} & set(boundary_by_rel)
        needed = set(hub_rmax.values()) | sanity_rels
        eras = m01.derive_era_starts(sess, needed, boundary_by_rel)
        # per-edge 술어 재계산 vs 라이브 저장 state
        recomputed_stale = 0
        pred_violations = 0        # stale인데 술어 False, 또는 active인데 술어 True(비멱등)
        unparsable_stale = 0
        for r in decidable:
            hub, rmax = r["hub"], hub_rmax[r["hub"]]
            era_dt = eras[rmax][0]
            era_utc = era_dt.replace(tzinfo=timezone.utc)
            for e in m01.q(sess, m01.CY_HUB_EDGES, hub=hub):
                tv_dt, _naive = m01.parse_temporal_validity(e["tv"])
                if tv_dt is None:
                    if e["state"] == "stale":
                        unparsable_stale += 1
                    continue
                is_stale = tv_dt < era_utc
                if e["state"] == "stale":
                    recomputed_stale += 1
                    if not is_stale:
                        pred_violations += 1
                elif e["state"] == "active" and is_stale:
                    pred_violations += 1
        total_stale = m01.q(sess, CY_TOTAL_STALE)[0]["n"]
    out_of_scope_stale = total_stale - recomputed_stale
    actual = {"hubs_total": len(rows), "hubs_decidable": len(decidable),
              "hubs_undecidable": len(undecidable), "population": population,
              "pop_decidable": pop_decidable, "pop_undecidable": pop_undecidable,
              "recomputed_stale_in_scope": recomputed_stale, "total_stale": total_stale,
              "out_of_scope_stale": out_of_scope_stale,
              "predicate_violations": pred_violations, "unparsable_stale": unparsable_stale}
    exp_ht, exp_hd = SCOPE["hubs_total"], SCOPE["hubs_decidable"]
    exp_pop, exp_pd = SCOPE["population"], SCOPE["population_decidable"]
    exp_stale = TRANSITION["stale_total"]
    expected = {"hubs_total": exp_ht, "hubs_decidable": exp_hd, "hubs_undecidable": exp_ht - exp_hd,
                "population": exp_pop, "pop_decidable": exp_pd, "pop_undecidable": exp_pop - exp_pd,
                "stale_in_scope": exp_stale, "total_stale": exp_stale, "out_of_scope_stale": 0,
                "predicate_violations": 0, "unparsable_stale": 0}
    ok = (len(rows) == exp_ht and len(decidable) == exp_hd and len(undecidable) == exp_ht - exp_hd
          and population == exp_pop and pop_decidable == exp_pd and pop_undecidable == exp_pop - exp_pd
          and recomputed_stale == exp_stale and total_stale == exp_stale and out_of_scope_stale == 0
          and pred_violations == 0 and unparsable_stale == 0)
    record("CQ-4-2", "PASS" if ok else "FAIL", actual, expected,
           f"허브 {len(decidable)}/{len(rows)}(판정불능 {len(undecidable)}) pop={population} "
           f"술어재계산 stale={recomputed_stale}=총stale={total_stale} scope밖={out_of_scope_stale} "
           f"위반={pred_violations} 미파싱stale={unparsable_stale}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-3  preservation-audit  (저장 before==after + E-3 cr 증설 Δ 귀속)
#   저장 audit = 01 실행 시점(pre-cr) 스냅샷 — 라이브와의 차이는 정확히 cr 채널
#   증설분이 {rels, anchors_total, candidate} 에만 실려야 한다. 그 기대 Δ 는 매직
#   상수가 아니라 baked (stored, live) 두 스냅샷의 per-key 차이에서 파생한다
#   (WG 데이터 구동 — SI audit 이 cr 채널 이전이면 Δ>0, 포함이면 Δ=0).  Spec §5-4
# ══════════════════════════════════════════════════════════════════════════════
def cq3():
    with drv.session(default_access_mode=READ_ACCESS) as sess:
        au = m01.q(sess, m01.CY_AUDIT)[0]
    before = SI.get("audit_before", {})
    after = SI.get("audit_after", {})
    keys = ["nodes", "rels", "anchors_total", "active", "stale", "candidate"]
    stored_preserved = (bool(before) and bool(after)
                        and all(before.get(k) == after.get(k) for k in keys if k not in ("active", "stale"))
                        and all(isinstance(data.get(k), int) for data in (before, after) for k in ("active", "stale"))
                        and before["active"] + before["stale"] == after["active"] + after["stale"])
    live = {k: au[k] for k in keys}
    stored_expected = dict(AUDIT["stored"])
    live_expected = dict(AUDIT["live"])
    # cr 증설 기대 Δ = 두 baked 스냅샷의 per-key 차이(파생 — 매직 상수 없음)
    delta_expected = {k: live_expected[k] - stored_expected[k] for k in keys}
    population = live_expected["active"] + live_expected["stale"]
    stored_ok = all(after.get(k) == v for k, v in stored_expected.items())
    live_ok = live == live_expected and au["active"] + au["stale"] == population
    delta = {k: au[k] - after.get(k, 0) for k in keys}
    delta_ok = delta == delta_expected
    actual = {"live_audit": live, "stored_before": before, "stored_after": after,
              "stored_preserved": stored_preserved, "delta_live_minus_stored": delta}
    expected = {"stored_counts_and_active_plus_stale_preserved": True, "stored_audit": stored_expected,
                "live_audit": live_expected, "delta": delta_expected}
    ok = stored_preserved and stored_ok and live_ok and delta_ok
    record("CQ-4-3", "PASS" if ok else "FAIL", actual, expected,
           f"저장수량/active+stale보존={stored_preserved} 저장==pre-cr계약={stored_ok} "
           f"live active+stale={au['active']+au['stale']} candidate={au['candidate']} "
           f"Δ(rels,anchors,candidate)=({delta['rels']},{delta['anchors_total']},"
           f"{delta['candidate']}) cr귀속={delta_ok}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-4  si-contract  (SI 재계산 + naive now() 흔적 0 + 판정불능 분리)
# ══════════════════════════════════════════════════════════════════════════════
def cq4():
    si = SI["si"]
    stale = si["numerator_stale"]
    dpop = si["denominator_decidable_population"]
    si_stored = si["si_value"]
    si_recomp = round(stale / dpop, 6) if dpop else None
    with drv.session(default_access_mode=READ_ACCESS) as sess:
        rows = m01.q(sess, m01.CY_SCOPE)
        decidable = [r for r in rows if r["variant_releases"]]
        pop_dec_live = sum(r["n_anchor"] for r in decidable)
        live_stale = m01.q(sess, CY_TOTAL_STALE)[0]["n"]
    si_live = round(live_stale / pop_dec_live, 6) if pop_dec_live else None
    undec = si["undecidable_hub_count"]
    undec_anchor = si["undecidable_anchor_count"]
    # 01 소스: naive 시각비교(now()/today) 술어 부재 — era_start 기반만
    src = (NEO4J_DIR / "01_release_supersession_demo.py").read_text(encoding="utf-8")
    now_lines = [ln.strip() for ln in src.splitlines()
                 if "datetime.now(" in ln or ".now()" in ln or "date.today(" in ln]
    naive_leak = [ln for ln in now_lines
                  if any(t in ln for t in ("tv", "era", "temporal", "stale", "is_stale"))]
    predicate_era_based = "tv_dt < era_utc" in src
    cypher_server_now = ("datetime()" in src) or ("date()" in src)
    naive_free = (not naive_leak) and predicate_era_based and (not cypher_server_now)
    actual = {"numerator_stale": stale, "denominator_decidable": dpop,
              "si_stored": si_stored, "si_recomputed": si_recomp, "si_live": si_live,
              "undecidable_hubs": undec, "undecidable_anchors": undec_anchor,
              "now_usage_lines": len(now_lines), "naive_leak_in_predicate": naive_leak,
              "predicate_era_based": predicate_era_based,
              "cypher_server_now": cypher_server_now,
              "tv_naive_assumed_utc": si.get("tv_naive_assumed_utc"),
              "edge_tv_unparsable": si.get("edge_level_undecidable_tv_unparsable")}
    exp_pd = SCOPE["population_decidable"]
    exp_hu = SCOPE["hubs_total"] - SCOPE["hubs_decidable"]
    exp_pu = SCOPE["population"] - SCOPE["population_decidable"]
    exp_stale, exp_si = TRANSITION["stale_total"], TRANSITION["si_value"]
    expected = {"si": exp_si, "numerator_stale": exp_stale, "denominator_decidable": exp_pd,
                "undecidable_hubs": exp_hu, "undecidable_anchors": exp_pu, "naive_free": True}
    ok = (si_recomp == si_stored and si_live == si_stored and si_recomp == exp_si
          and stale == exp_stale and dpop == exp_pd and pop_dec_live == exp_pd and live_stale == exp_stale
          and undec == exp_hu and undec_anchor == exp_pu and naive_free)
    record("CQ-4-4", "PASS" if ok else "FAIL", actual, expected,
           f"SI={si_recomp}(={stale}/{dpop}) live={si_live} 판정불능 {undec}허브/{undec_anchor}앵커 "
           f"now()사용={len(now_lines)}(술어누수={len(naive_leak)}) era기반={predicate_era_based}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-5  tds-reproduction  (저장 쌍 벡터 ran4_ts_sections 회수 → 1−cos 재계산)
# ══════════════════════════════════════════════════════════════════════════════
def cq5():
    coll = TS_COLLECTION
    cnt = coll_count(coll)
    samples = []
    for g in TDS.get("groups", []):
        for p in g.get("pairs", []):
            samples.append(p)
            break
        if len(samples) >= 8:
            break
    checked, maxerr, missing = [], 0.0, 0
    for p in samples:
        vf = retrieve_vec(coll, p["from_point"])
        vt = retrieve_vec(coll, p["to_point"])
        if vf is None or vt is None:
            missing += 1
            checked.append({"from": p["from_point"], "to": p["to_point"], "err": "vec_missing"})
            continue
        recomp = 1.0 - _cos(vf, vt)
        if type(p["tds"]) not in (int, float) or not math.isfinite(p["tds"]):
            raise ValueError("Stored TDS must be a finite number")
        err = abs(recomp - p["tds"])
        if not math.isfinite(err):
            raise ValueError("TDS error must be finite")
        maxerr = max(maxerr, err)
        checked.append({"from": p["from_point"], "to": p["to_point"],
                        "stored": p["tds"], "recomputed": round(recomp, 6), "err": err})
    points_scrolled = TDS.get("points_scrolled")
    actual = {"collection": coll, "point_count": cnt, "points_scrolled": points_scrolled,
              "samples_checked": len(samples), "vec_missing": missing,
              "max_abs_err": maxerr, "detail": checked}
    exp_ts = QDRANT_PTS["ts_sections_points"]
    expected = {"point_count": exp_ts, "points_scrolled": exp_ts, "vec_missing": 0,
                "max_abs_err_lt": 1e-6}
    ok = (cnt == exp_ts and points_scrolled == exp_ts and len(samples) > 0
          and missing == 0 and maxerr < 1e-6)
    record("CQ-4-5", "PASS" if ok else "FAIL", actual, expected,
           f"{coll} count={cnt} scroll={points_scrolled} 표본={len(samples)}쌍 "
           f"미회수={missing} 최대오차={maxerr:.2e}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-6  sci-reproduction
#   현재 범위 계약에서 선택한 SCI 표본 엔티티(n>=2)의 멤버 벡터를 ran4_email_chunks 에서 회수,
#   m03 의 Gram-항등식 ↔ 직접 pairwise 두 경로 재계산 + α 를 저장 μ/σ² 분포에서 재도출.
#   그룹 회수 = m03.fetch_channel_groups(정본 WHERE 절 + 라이브 스코프 계약 재검증).
# ══════════════════════════════════════════════════════════════════════════════
# 현재 범위에서 측정·저장한 채널별 표본은 load_inputs에서 읽습니다.
SCI_SAMPLES, SCI_SAMPLE_DETAILS = [], []


def _semantic_rep(cid):
    pts = scroll_by(m03.COLLECTION, "chunkId", cid)
    if not pts:
        raise RuntimeError(f"의미 청크 벡터 미회수: {cid}")
    if len(pts) != 1:
        raise RuntimeError(f"의미 청크 벡터 중복: {cid}")
    v = _unit(_vec_of(pts[0]))
    if len(v) != m03.VEC_DIM:
        raise ValueError("Semantic vector dimension differs from encoder contract")
    return np.asarray(v, dtype=np.float64)


def _easy_rep(tk):
    pts = scroll_by(m03.COLLECTION, "threadKey", tk)
    if not pts:
        raise RuntimeError(f"easy 스레드 청크 벡터 미회수: {tk}")
    acc = np.zeros(m03.VEC_DIM, dtype=np.float64)
    for p in pts:
        v = _unit(_vec_of(p))
        if len(v) != m03.VEC_DIM:
            raise ValueError("Thread vector dimension differs from encoder contract")
        acc += v
    return np.asarray(_unit(acc / len(pts)), dtype=np.float64)


def cq6():
    try:
        with drv.session(default_access_mode=READ_ACCESS) as sess:
            groups, _easy_states = m03.fetch_channel_groups(sess)
    except SystemExit as exc:
        record("CQ-4-6", "FAIL", f"fetch_channel_groups ABORT: {exc}",
               "정상 그룹 회수(라이브 스코프 계약 통과)", "라이브 스코프 계약 ABORT")
        return
    checks = []
    for ch, uri in SCI_SAMPLES:
        stored = SCI_BY.get((ch, uri))
        if stored is None:
            checks.append({"channel": ch, "entity_URI": uri, "ok": False,
                           "err": "SCI 저장 엔티티 부재"})
            continue
        members = m01.scope_contract.sample_members(SCI_SAMPLE_DETAILS, ch, uri, groups[ch][uri])
        n = len(members)
        V = np.empty((n, m03.VEC_DIM), dtype=np.float64)
        if ch == "easy":
            for i, tk in enumerate(members):
                V[i] = _easy_rep(tk)
            mu_g, var_g = m03.entity_mu_var(V)
            d_mu, d_var = abs(mu_g - stored["mu"]), abs(var_g - stored["var"])
            ok = d_mu < 1e-6 and d_var < 1e-6
            checks.append({"channel": ch, "entity_URI": uri, "n": n, "path": "gram(easy-rep)↔stored",
                           "mu_repro": mu_g, "mu_stored": stored["mu"], "d_mu": d_mu,
                           "var_repro": var_g, "var_stored": stored["var"], "d_var": d_var, "ok": ok})
        else:
            for i, cid in enumerate(members):
                V[i] = _semantic_rep(cid)
            mu_g, var_g = m03.entity_mu_var(V)
            mu_d, var_d = m03.entity_mu_var_direct(V)
            d_ms, d_gd = abs(mu_g - stored["mu"]), abs(mu_g - mu_d)
            d_vgd, d_vs = abs(var_g - var_d), abs(var_g - stored["var"])
            ok = d_ms < 1e-9 and d_gd < 1e-9 and d_vgd < 1e-9 and d_vs < 1e-8
            checks.append({"channel": ch, "entity_URI": uri, "n": n, "path": "gram↔direct↔stored",
                           "mu_gram": mu_g, "mu_direct": mu_d, "mu_stored": stored["mu"],
                           "var_gram": var_g, "var_direct": var_d, "var_stored": stored["var"],
                           "d_mu_stored": d_ms, "d_gram_direct": d_gd,
                           "d_var_gram_direct": d_vgd, "d_var_stored": d_vs, "ok": ok})
    # α 재도출 = 저장 μ/σ² 전량 분포의 산포비 std_pop(μ)/std_pop(σ²) (하드코딩 0)
    mus = np.array([e["mu"] for e in SCI["entities"]], dtype=np.float64)
    sig2 = np.array([e["var"] for e in SCI["entities"]], dtype=np.float64)
    std_mu, std_sig2 = float(mus.std(ddof=0)), float(sig2.std(ddof=0))
    alpha_re = std_mu / std_sig2
    a = SCI["alpha"]
    alpha_ok = (abs(alpha_re - a["value"]) < 1e-9
                and abs(std_mu - a["std_mu"]) < 1e-9
                and abs(std_sig2 - a["std_sigma2"]) < 1e-9
                and len(mus) == a["entities_used"])
    xcheck_ok = SCI.get("identity_crosscheck", {}).get("all_pass") is True
    samples_ok = bool(checks) and all(c.get("ok") is True for c in checks)
    ok = samples_ok and alpha_ok and xcheck_ok
    record("CQ-4-6", "PASS" if ok else "FAIL",
           {"sample_checks": checks, "alpha_recomputed": alpha_re, "alpha_stored": a["value"],
            "std_mu": std_mu, "std_sigma2": std_sig2, "entities_used": len(mus),
            "alpha_ok": alpha_ok, "identity_crosscheck_all_pass": xcheck_ok},
           {"per_sample": "gram==direct==stored(semantic) / gram==stored(easy)",
            "alpha_match": True, "entities_used": a.get("entities_used"),
            "identity_crosscheck_all_pass": True},
           f"표본재현 {sum(1 for c in checks if c.get('ok'))}/{len(checks)}채널 "
           f"α재도출={alpha_re:.9f}(Δ{abs(alpha_re - a['value']):.1e},{alpha_ok}) "
           f"xcheck_all_pass={xcheck_ok}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-7  ccr-consistency  (m04 상수·tier·scroll 로 7클래스×2티어 + Section 측정불능 분리
#   재계산; main() 미실행 = STATS_PATH 쓰기 회피, 로직만 in-probe 재현)
# ══════════════════════════════════════════════════════════════════════════════
def cq7():
    with drv.session(default_access_mode=READ_ACCESS) as ses:
        states = m04.anchor_states(ses)
        classes, naive_fail = {}, []
        for lb in m04.CLASS_ORDER:
            rec = m01.q(ses, m04.CY_CLASS.format(label=lb))[0]
            pop, cn = rec["pop"], rec["cov_naive"]
            naive, conf = m04.class_tiers(rec)
            classes[lb] = {"naive": naive, "confirmed": conf}
            exp = m04.EXPECTED_NAIVE[lb]
            if (pop != exp["population"] or cn != exp["covered"]
                    or m04.rounded_ccr(naive["ccr"]) != m04.rounded_ccr(exp["ccr"])):
                naive_fail.append({"class": lb, "pop": pop, "covered": cn,
                                   "ccr": m04.rounded_ccr(naive["ccr"]), "expected": exp})
        rows = m04.section_rows(ses)
        m04.check_section_counts(rows, classes["Section"]["naive"], classes["Section"]["confirmed"])
        cr_dual = m04.cr_dual_counts(m01.q(ses, m04.CY_CR_DUAL)[0])
    kg_pairs = {p for p, _, _ in rows}
    emb_pairs, ts_points = m04.scroll_embedded_pairs()
    pair_stats = {"kg": len(kg_pairs), "embedded": len(kg_pairs & emb_pairs),
                  "unembedded": len(kg_pairs - emb_pairs), "embedded_only": len(emb_pairs - kg_pairs)}
    measurable = [(a, c) for p, a, c in rows if p in emb_pairs]
    unmeasurable = [(a, c) for p, a, c in rows if p not in emb_pairs]
    anchored_unmeasurable = sum(1 for a, _ in unmeasurable if a)
    m_pop = len(measurable)
    sec_meas = {"naive": m04.tier(m_pop, sum(1 for a, _ in measurable if a)),
                "confirmed": m04.tier(m_pop, sum(1 for _, c in measurable if c))}
    states_ok = states == m04.EXPECTED_STATES
    pairs_ok = pair_stats == m04.EXPECTED_PAIRS
    ts_ok = ts_points == m04.EXPECTED_TS_POINTS
    unmeas_ok = anchored_unmeasurable == 0
    naive_ok = not naive_fail
    dual_ok = cr_dual == m04.EXPECTED_CR_DUAL
    ok = states_ok and pairs_ok and ts_ok and unmeas_ok and naive_ok and dual_ok
    record("CQ-4-7", "PASS" if ok else "FAIL",
           {"states": states, "classes": classes, "naive_failures": naive_fail,
            "pair_stats": pair_stats, "ts_points": ts_points,
            "cr_tdoc_dual_label": cr_dual,
            "section_nodes": {"measurable": m_pop, "unmeasurable": len(unmeasurable),
                              "anchored_unmeasurable": anchored_unmeasurable},
            "section_measurable_denominator": sec_meas},
           {"states": m04.EXPECTED_STATES, "naive_all_match": True,
            "pair_stats": m04.EXPECTED_PAIRS, "ts_points": m04.EXPECTED_TS_POINTS,
            "cr_tdoc_dual_label": m04.EXPECTED_CR_DUAL,
            "anchored_unmeasurable": 0},
           f"states={states_ok} naive7={'PASS' if naive_ok else naive_fail} "
           f"pairs매칭={pairs_ok} ts={ts_points} CR/Tdoc={dual_ok} "
           f"측정불능분리(measurable={m_pop} unmeasurable={len(unmeasurable)} "
           f"anchored∩불능={anchored_unmeasurable})")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-8  theta-derivation  (독립 검증기 subprocess: returncode 0 + "ALL PASS")
# ══════════════════════════════════════════════════════════════════════════════
def cq8():
    script = Path(__file__).resolve().parent / "verify_theta_manifest.py"
    proc = subprocess.run([sys.executable, str(script)],
                          capture_output=True, text=True, env=os.environ.copy())
    out = (proc.stdout or "") + (proc.stderr or "")
    all_pass = "ALL PASS" in out
    ok = proc.returncode == 0 and all_pass
    tail = "\n".join(out.strip().splitlines()[-6:])
    record("CQ-4-8", "PASS" if ok else "FAIL",
           {"script": str(script.relative_to(ROOT)), "returncode": proc.returncode,
            "all_pass_in_output": all_pass, "output_tail": tail},
           {"returncode": 0, "all_pass_in_output": True},
           f"verify_theta_manifest.py rc={proc.returncode} ALL_PASS={all_pass}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-9  llm-embedding-zero
#   파이프라인 소스(neo4j/*.py = 01~05)에 LLM/임베딩 엔드포인트 0 (verification/ 제외 =
#   프로브 자신의 regex 리터럴 자기매칭 회피) + Qdrant 컬렉션 point 수 불변 + manifest 쓰기 0.
# ══════════════════════════════════════════════════════════════════════════════
def cq9():
    pat = re.compile(
        r"openrouter|api\.openai\.com|/v1/embeddings|/v1/chat/completions|"
        r"text-embedding|\bgemini\b|anthropic\.com|generativelanguage", re.I)
    scanned, hits = [], []
    for p in sorted(NEO4J_DIR.glob("*.py")):
        scanned.append(p.name)
        for i, ln in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if pat.search(ln):
                hits.append({"file": p.name, "line": i, "text": ln.strip()[:120]})
    ts_pts = coll_count(TS_COLLECTION)
    em_pts = coll_count(EMAIL_COLLECTION)
    man = MAN["manifest"]
    qw, sw = man.get("qdrant_writes"), man.get("state_writes")
    exp_ts, exp_em = QDRANT_PTS["ts_sections_points"], QDRANT_PTS["email_chunks_points"]
    required_sources = {"01_release_supersession_demo.py", "02_tds_release_drift.py",
                        "03_sci_semantic_cohesion.py", "04_ccr_coverage.py", "05_theta_manifest.py"}
    source_set_ok = required_sources <= set(scanned)
    ok = (source_set_ok and not hits and ts_pts == exp_ts and em_pts == exp_em
          and type(qw) is int and qw == 0 and type(sw) is int and sw == 0)
    record("CQ-4-9", "PASS" if ok else "FAIL",
           {"scanned_sources": scanned, "required_sources_present": source_set_ok, "llm_embedding_hits": hits,
            "ran4_ts_sections_points": ts_pts, "ran4_email_chunks_points": em_pts,
            "manifest_qdrant_writes": qw, "manifest_state_writes": sw},
           {"llm_embedding_hits": 0, "ran4_ts_sections_points": exp_ts,
            "ran4_email_chunks_points": exp_em, "qdrant_writes": 0, "state_writes": 0},
           f"소스스캔 {len(scanned)}파일 LLM/임베딩hit={len(hits)} "
           f"ts={ts_pts} email={em_pts} qwrite={qw} swrite={sw}")


# ══════════════════════════════════════════════════════════════════════════════
# CQ-4-10  channel-awareness
#   결정론 채널(meeting/agenda/cr)에 θ 미적용(θ 키에 부재) · manifest.semantic = 의미 3채널만 ·
#   deterministic match_key 재검증 경로 기록(mismatch 0 + recomputation 식 존재).
# ══════════════════════════════════════════════════════════════════════════════
def cq10():
    man = MAN["manifest"]
    theta = MAN["theta"]
    CANON_DET = {"meeting", "agenda", "cr"}
    sem_keys = set(man["semantic"].keys())
    approve_k = set(theta["approve"].keys())
    hold_k = set(theta["hold"].keys())
    coh_k = set(theta["coherence"].keys())
    # theta 는 결정론 표준어휘 전체(부재 채널 포함)와 항상 disjoint 여야 한다
    theta_no_det = (approve_k.isdisjoint(CANON_DET) and hold_k.isdisjoint(CANON_DET)
                    and coh_k.isdisjoint(CANON_DET))
    sem_channels = {"tdoc", "resolution", "section"}
    sem_ok = sem_keys == sem_channels
    theta_complete = (approve_k == sem_channels and hold_k == sem_channels
                      and coh_k == sem_channels | {"easy"})
    det = man["deterministic"]
    # 결정론 채널 검증은 매니페스트가 실제 선언한 것만 대상으로 한다(05 의 registry-filter 와
    # 동형 — agenda 앵커 0 인 WG 는 05 가 agenda 를 미선언하므로 하드코딩 3종 강제 시 오탐).
    # 선언집합은 비어있지 않고 표준 결정론 어휘의 부분집합이어야 하며, meeting·cr 은 전 WG
    # 필수(3GPP 구조상 모든 WG 가 회의·CR 앵커 보유 — 누락 시 회귀). agenda 만 데이터 가변.
    present = set(det.keys())
    det_set_ok = bool(present) and present <= CANON_DET and {"meeting", "cr"} <= present
    det_ok, det_detail = det_set_ok, {}
    for ck in ("meeting", "agenda", "cr"):
        c = det.get(ck)
        if c is None:
            det_detail[ck] = {"n": None, "match_key_ok": None, "mismatch": None,
                              "has_recomputation": False, "declared": False}
            continue
        n, mk, mm, recomp = c.get("n"), c.get("match_key_ok"), c.get("mismatch"), c.get("recomputation")
        det_detail[ck] = {"n": n, "match_key_ok": mk, "mismatch": mm,
                          "has_recomputation": bool(recomp), "declared": True}
        if not (type(n) is int and n > 0 and type(mk) is int and mk == n and type(mm) is int and mm == 0
                and type(c.get("non_target_label")) is int and c["non_target_label"] == 0
                and isinstance(recomp, str) and recomp.strip()):
            det_ok = False
    ok = sem_ok and theta_no_det and theta_complete and det_ok
    record("CQ-4-10", "PASS" if ok else "FAIL",
           {"semantic_keys": sorted(sem_keys), "theta_approve_keys": sorted(approve_k),
            "theta_hold_keys": sorted(hold_k), "theta_coherence_keys": sorted(coh_k),
            "theta_excludes_deterministic": theta_no_det, "theta_channels_complete": theta_complete,
            "deterministic": det_detail},
           {"semantic_keys": ["resolution", "section", "tdoc"],
            "theta_excludes_deterministic": True, "deterministic_mismatch": 0,
            "deterministic_has_recomputation": True},
           f"semantic={sorted(sem_keys)} θ∩결정론=∅:{theta_no_det} "
           f"det(meeting mm={det_detail['meeting']['mismatch']},"
           f"agenda mm={det_detail['agenda']['mismatch']},"
           f"cr mm={det_detail['cr']['mismatch']})")


# ══════════════════════════════════════════════════════════════════════════════
# finalize + dispatch
# ══════════════════════════════════════════════════════════════════════════════
def finalize():
    passed = [r for r in RESULTS if r["status"] == "PASS"]
    failed = [r for r in RESULTS if r["status"] != "PASS"]
    all_pass = len(RESULTS) == 10 and {r["id"] for r in RESULTS} == {cid for cid, _ in ORDER} and not failed
    summary = {
        "dataset": "ran4_email_anchor_health_cq",
        "run_ts": datetime.now(timezone.utc).isoformat(),
        "probe": "cq_probe_anchor_health.py",
        "total": len(RESULTS), "passed": len(passed), "failed": len(failed),
        "blocking_total": 10, "all_pass": all_pass, "results": RESULTS,
    }
    out = P4 / "cq_anchor_results.json"
    write_json_atomic(out, summary)
    print("\n" + "=" * 64)
    print(f"CQ 게이트: {len(passed)}/{len(RESULTS)} PASS · blocking FAIL {len(failed)}")
    for r in failed:
        print(f"  ✗ {r['id']} — {r['detail']}")
    print(f"기록 → {out}")
    print("=" * 64)
    return all_pass


ORDER = [("CQ-4-1", cq1), ("CQ-4-2", cq2), ("CQ-4-3", cq3), ("CQ-4-4", cq4),
         ("CQ-4-5", cq5), ("CQ-4-6", cq6), ("CQ-4-7", cq7), ("CQ-4-8", cq8),
         ("CQ-4-9", cq9), ("CQ-4-10", cq10)]


RATIFY_SECTIONS = {"qdrant": "qdrant 절(TS 절 · 메일 청크 컬렉션 exact point 수)을 읽기 전용 count 로 다시 잰다"}


def measure_qdrant_section() -> dict:
    """qdrant 절 재측정 — CQ-4-9 와 같은 exact count(읽기 전용)."""
    return {"ts_sections_points": coll_count(TS_COLLECTION),
            "email_chunks_points": coll_count(EMAIL_COLLECTION)}


def ratify_qdrant(basis: str) -> dict:
    value = measure_qdrant_section()
    run_ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entry = m01.scope_contract.ratify(
        m01.WG, {"qdrant": value}, script=f"{Path(__file__).name} {__version__}",
        kind="재측정 — Qdrant exact count(읽기 전용)", basis=basis, ratified_run=run_ts,
        measure={"qdrant": {"ts_collection": TS_COLLECTION, "email_collection": EMAIL_COLLECTION}})
    print("[ratify] CQ 실행 · 결과 기록 쓰기 0 — CQ 게이트는 재비준 뒤 옵션 없이 돌린다")
    return entry


def run(argv=None):
    global m01, drv
    m01 = load_module("demo01", NEO4J_DIR / "01_release_supersession_demo.py")
    ap = argparse.ArgumentParser(description=f"E-4 S4 앵커 건강도 CQ 게이트 ({m01.WG})")
    m01.scope_contract.add_ratify_args(ap, RATIFY_SECTIONS)
    args = ap.parse_args(argv)
    if m01.scope_contract.selected_sections(ap, args, RATIFY_SECTIONS):
        ratify_qdrant(args.basis)
        return
    load_inputs()
    RESULTS.clear()
    drv = GraphDatabase.driver(m01.NEO4J_URI, auth=m01.NEO4J_AUTH)
    print("E-4 S4 앵커 lifecycle 건강도 CQ 게이트 (10 blocking) — 라이브 재계산\n" + "-" * 64)
    try:
        for cid, fn in ORDER:
            guard(cid, fn)
    finally:
        drv.close()
    ok = finalize()
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    run()
