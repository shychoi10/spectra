"""이메일 E-5 팬아웃 측정과 질의 시점 주입 매니페스트의 공통 구현.

Spec: 각 WG phase-5/design-spec/anchor_injection_spec.md §3.3·3.4·4.1.
Ontology: EmailThread·EmailMessage에서 D 노드로 향하는 ANCHORS 속성.
Cycle: E-4 θ와 현재 분포 검사, 읽기 전용 측정, 원자적 결과 저장.
배경: hard p99·easy p50과 WG별 경로를 보존하면서 다섯 복사본의 검사를 통합한다.
사용: 각 WG phase-5/neo4j/00_anchor_inventory.py와 01_injection_manifest.py가 호출한다.
LLM 호출: 없음. Neo4j는 읽기 세션으로만 접근한다.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from neo4j import READ_ACCESS

SEM_CHANNELS = ("tdoc", "resolution", "section")


@dataclass(frozen=True)
class InjectionSettings:
    """WG별 입력·출력 경로와 현재 연결 정보."""

    root: Path
    wg: str
    theta: Path
    output: Path
    uri: str
    auth: Any


def _pct(sorted_vals, p):
    """nearest-rank 백분위(numpy-free). 빈 리스트→None."""
    if not sorted_vals:
        return None
    k = max(0, min(len(sorted_vals) - 1, math.ceil(p / 100 * len(sorted_vals)) - 1))
    return sorted_vals[k]


def _fanout_dist(driver, where_clause, params):
    """WHERE 조건을 만족하는 ANCHORS 를 target(t) 별로 집계한 degree 분포."""
    with driver.session(default_access_mode=READ_ACCESS) as s:
        degs = s.run(
            f"MATCH (m)-[a:ANCHORS]->(t) WHERE {where_clause} "
            "WITH t, count(a) AS deg RETURN deg", **params
        ).value()
    if any(type(value) is not int or value <= 0 for value in degs):
        raise ValueError("Fan-out degrees must be positive integers")
    degs = sorted(degs)
    if not degs:
        return {"total_targets": 0, "total_edges": 0, "mean_deg": None, "max_deg": None,
                "min_deg": None, "p50": None, "p90": None, "p99": None, "hist_top": []}
    hist = Counter(degs)                                  # degree → target 수
    top = sorted(hist.keys())[-8:]                        # 최대 degree 8종(오름차순)
    return {
        "total_targets": len(degs),
        "total_edges": sum(degs),
        "mean_deg": round(sum(degs) / len(degs), 3),
        "max_deg": degs[-1],
        "min_deg": degs[0],
        "p50": _pct(degs, 50),
        "p90": _pct(degs, 90),
        "p99": _pct(degs, 99),
        "hist_top": [{"deg": d, "n_targets": hist[d]} for d in top],
    }


def grouped_counts(rows, key):
    counts = {}
    for row in rows:
        identity, count = row[key], row["n"]
        if (identity is not None and (not isinstance(identity, str) or not identity.strip())
                or identity in counts or type(count) is not int or count <= 0):
            raise ValueError("Inventory grouped identity/count is invalid or duplicated")
        counts[identity] = count
    return counts


def _measure_easy_fanout(driver):
    """easy 채널(EmailThread→Spec, active, channel IS NULL) per-Spec fan-out 분포."""
    with driver.session(default_access_mode=READ_ACCESS) as s:
        rows = s.run(
            "MATCH (:EmailThread)-[a:ANCHORS]->(sp:Spec) "
            "WHERE a.state='active' AND a.channel IS NULL "
            "WITH sp.specNumber AS spec, count(a) AS n RETURN spec, n"
        ).data()
    specs = set()
    for row in rows:
        spec, count = row["spec"], row["n"]
        if (not isinstance(spec, str) or not spec.strip() or spec in specs
                or type(count) is not int or count <= 0):
            raise ValueError("Easy fan-out spec identity/count is invalid or duplicated")
        specs.add(spec)
    degs = sorted(r["n"] for r in rows)
    return {
        "source": "live Neo4j (EmailThread-[ANCHORS{state:active, channel:null}]->Spec)",
        "n_specs": len(degs),
        "total_anchors": sum(degs),
        "min": degs[0] if degs else None,
        "p50": _pct(degs, 50),
        "p90": _pct(degs, 90),
        "p99": _pct(degs, 99),
        "max": degs[-1] if degs else None,
        "percentile_method": "nearest-rank (ceil(p/100*N)-1)",
    }


def build_inventory(settings: InjectionSettings, *, open_driver, publish, fanout):
    """현재 θ와 그래프에서 팬아웃을 측정하고 검사한 결과만 원자적으로 저장한다."""
    _ROOT, E4_THETA, OUT_PATH = settings.root, settings.theta, settings.output
    NEO4J_URI, NEO4J_AUTH = settings.uri, settings.auth
    _fanout_dist = fanout
    approve = json.loads(E4_THETA.read_text())["theta"]["approve"]
    theta_approve = {ch: approve[ch]["theta"] for ch in SEM_CHANNELS}
    if any(theta is not None and (type(theta) not in (int, float) or not math.isfinite(theta))
           for theta in theta_approve.values()):
        raise ValueError("E-4 approve thresholds must be finite numbers or null")

    driver = open_driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        with driver.session(default_access_mode=READ_ACCESS) as s:
            states = grouped_counts(s.run(
                "MATCH ()-[a:ANCHORS]->() RETURN a.state AS state, count(*) AS n").data(), "state")
            source_tier = grouped_counts(s.run(
                "MATCH ()-[a:ANCHORS]->() RETURN a.source_tier AS st, count(*) AS n").data(), "st")
            cs_rows = s.run(
                "MATCH ()-[a:ANCHORS]->() RETURN a.channel AS ch, a.state AS state, count(*) AS n, "
                "min(a.relevance_score) AS rmin, max(a.relevance_score) AS rmax").data()
            ek_rows = s.run(
                "MATCH ()-[a:ANCHORS]->() UNWIND keys(a) AS k RETURN k, count(*) AS n").data()
            cid_rows = s.run(
                "MATCH ()-[a:ANCHORS]->() WHERE a.channel IN $chs AND a.context_chunk_id IS NOT NULL "
                "RETURN a.channel AS ch, a.context_chunk_id AS cid ORDER BY cid LIMIT 8",
                chs=list(SEM_CHANNELS)).data()

        channel_state, channel_states = [], set()
        for r in cs_rows:
            identity = r["ch"], r["state"]
            if (identity in channel_states or type(r["n"]) is not int or r["n"] <= 0
                    or any(v is not None and (not isinstance(v, str) or not v.strip()) for v in identity)
                    or any(v is not None and (type(v) not in (int, float) or not math.isfinite(v))
                           for v in (r["rmin"], r["rmax"]))):
                raise ValueError("Inventory channel/state count or score range is invalid")
            if r["rmin"] is not None and r["rmax"] is not None and r["rmin"] > r["rmax"]:
                raise ValueError("Inventory score range is reversed")
            channel_states.add(identity)
            rmin = round(r["rmin"], 6) if r["rmin"] is not None else None
            rmax = round(r["rmax"], 6) if r["rmax"] is not None else None
            channel_state.append({"ch": r["ch"], "state": r["state"], "n": r["n"],
                                  "rmin": rmin, "rmax": rmax, "const_relevance": rmin == rmax})
        channel_state.sort(key=lambda x: (x["ch"] is None, x["ch"] or "", x["state"] or ""))
        edge_property_keys = grouped_counts(ek_rows, "k")
        edge_property_keys = dict(sorted(edge_property_keys.items(), key=lambda item: (item[0] is None, item[0] or "")))
        cid_samples = [{"ch": r["ch"], "cid": r["cid"]} for r in cid_rows]

        fanout_by_channel_theta = {
            ch: _fanout_dist(
                driver,
                "a.channel=$ch AND a.state='candidate' AND a.relevance_score>=$th",
                {"ch": ch, "th": theta_approve[ch]})
            for ch in SEM_CHANNELS
        }
        fanout_semantic_candidate_all = _fanout_dist(
            driver,
            "a.channel IN $chs AND a.state='candidate'",
            {"chs": list(SEM_CHANNELS)})
    finally:
        driver.close()

    approve_counts = {ch: fanout_by_channel_theta[ch]["total_edges"] for ch in SEM_CHANNELS}

    inventory = {
        "neo4j": NEO4J_URI,
        "theta_approve_from_e4_manifest": theta_approve,
        "states": states,
        "channel_state": channel_state,
        "source_tier": source_tier,
        "edge_property_keys": edge_property_keys,
        "fanout_semantic_candidate_all": fanout_semantic_candidate_all,
        "approve_counts": approve_counts,
        "fanout_by_channel_theta": fanout_by_channel_theta,
        "cid_samples": cid_samples,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    publish(OUT_PATH, inventory)
    print("states           :", states)
    print("approve_counts   :", approve_counts)
    for ch in SEM_CHANNELS:
        d = fanout_by_channel_theta[ch]
        print(f"fanout θ[{ch:10s}]: targets={d['total_targets']} edges={d['total_edges']} p99={d['p99']}")
    print("fanout all p99   :", fanout_semantic_candidate_all["p99"])
    print("기록 →", OUT_PATH.relative_to(_ROOT))


def build_manifest(settings: InjectionSettings, inventory_path: Path, *,
                   open_driver, publish, measure_easy):
    """θ·분포 입력의 일치를 확인하고 기존 p99·p50 주입 정책으로 매니페스트를 만든다."""
    _ROOT, E4_THETA, OUT_PATH = settings.root, settings.theta, settings.output
    NEO4J_URI, NEO4J_AUTH, S2_INV = settings.uri, settings.auth, inventory_path
    _measure_easy_fanout = measure_easy
    theta_src = json.loads(E4_THETA.read_text())
    approve = theta_src["theta"]["approve"]
    theta_approve = {ch: approve[ch]["theta"] for ch in SEM_CHANNELS}

    if any(theta is not None and (type(theta) not in (int, float) or not math.isfinite(theta))
           for theta in theta_approve.values()):
        raise ValueError("E-4 approve thresholds must be finite numbers or null")

    inv = json.loads(S2_INV.read_text())
    measured_theta = inv["theta_approve_from_e4_manifest"]
    if (not isinstance(measured_theta, dict)
            or any(theta is not None and (type(theta) not in (int, float) or not math.isfinite(theta))
                   for theta in measured_theta.values())
            or measured_theta != theta_approve):
        raise ValueError("S2 inventory thresholds differ from current E-4 thresholds; rerun inventory")
    hard_channel_cap = {
        ch: inv["fanout_by_channel_theta"][ch]["p99"] for ch in SEM_CHANNELS
    }
    hard_global_topk = inv["fanout_semantic_candidate_all"]["p99"]
    if any(cap is not None and (type(cap) is not int or cap < 1)
           for cap in (*hard_channel_cap.values(), hard_global_topk)):
        raise ValueError("S2 fan-out caps must be positive integers or null")

    driver = open_driver(NEO4J_URI, auth=NEO4J_AUTH)
    try:
        easy_fanout = _measure_easy_fanout(driver)
    finally:
        driver.close()

    manifest = {
        "spec": f"docs/tsg/RAN/email/{settings.wg}/phase-5/design-spec/anchor_injection_spec.md",
        "purpose": "E-5 질의 시점 주입 파라미터(θ·top-k·easy cap) 단일 SoT — "
                   "deliberation_context.py 가 본 매니페스트만 로드(코드 리터럴 0, CQ-5.2).",
        "hard": {
            "note": "hard 의미 3채널(EmailMessage→{Tdoc,Resolution,Section}). "
                    "state=candidate ∧ relevance_score≥θ_approve[ch]. relevance 랭킹 有 "
                    "→ p99 로 고가치 후보 capture(§3.4).",
            "theta_approve": theta_approve,
            "theta_approve_provenance": {
                "source_file": str(E4_THETA.relative_to(_ROOT)),
                "json_path": "theta.approve.<channel>.theta",
                "reuse_only": "E-4 05_theta_manifest.py 산출 재사용 — 재계산 금지(§3.3)",
            },
            "per_channel_topk_p99": hard_channel_cap,
            "global_topk_p99": hard_global_topk,
            "topk_provenance": {
                "source_file": str(S2_INV.relative_to(_ROOT)),
                "json_path": "fanout_by_channel_theta.<channel>.p99 / "
                             "fanout_semantic_candidate_all.p99",
            },
        },
        "easy": {
            "note": "easy 채널(EmailThread→Spec, state=active, channel IS NULL). "
                    "relevance 상수 1.0(§0.2 B4 퇴화) → 고가치 꼬리 부재 → per-Spec cap = "
                    "중심경향(p50). recency(EmailThread.latestDate desc) 랭킹 상위 cap 주입. "
                    "'분리 주입' 결정(§9.3) 하 hard 예산(global_topk_p99)과 물리 분리 → "
                    "crowd-out 0. T1 튜너블(measured record 명시).",
            "per_spec_cap": easy_fanout["p50"],
            "cap_derivation": "per-Spec fan-out 분포의 p50(중심경향) — hard p99(꼬리 capture)와 "
                              "달리 easy 는 relevance 랭킹 부재로 꼬리 근거 없음(§3.4).",
            "fanout_distribution": easy_fanout,
        },
        "invariants": {
            "llm_calls": 0,
            "kg_write": 0,
            "read_only": True,
            "code_literals": "none — 모든 임계·cap 은 본 매니페스트에서 로드(§3.3·CQ-5.2)",
        },
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    publish(OUT_PATH, manifest)
    print("θ_approve       :", theta_approve)
    print("hard per-ch cap :", hard_channel_cap)
    print("hard global topk:", hard_global_topk)
    print("easy fanout     : n_specs=%s total=%s p50=%s p90=%s p99=%s max=%s"
          % (easy_fanout["n_specs"], easy_fanout["total_anchors"], easy_fanout["p50"],
             easy_fanout["p90"], easy_fanout["p99"], easy_fanout["max"]))
    print("easy per_spec_cap:", easy_fanout["p50"])
    print("기록 →", OUT_PATH.relative_to(_ROOT))
