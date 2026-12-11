#!/usr/bin/env python3
"""verify_theta_manifest.py — 스크립트 ⑤ 산출 독립 검증(별도 경로 재측정 대조).

검증 경로가 본 스크립트와 다른 지점:
- 분류 카운트 = Cypher sum(CASE) 서버측 집계(파이썬 classify 루프와 독립)
- θ_hold = Cypher min() 서버측(파이썬 min과 독립)
- 분위수 = statistics.quantiles(method='inclusive') stdlib(수제 percentile과 독립)
- θ_drift 분기 = 기록 method 와 따로 TDS basis 에서 valley / Tukey 를 재도출하고,
  등재 절은 writer 와 같은 반올림 전 θ 로 재카운트
- crossing = 기록된 히스토그램에서 평활·우세 suffix 재산술(기록 정합성 검사)
- θ_approve = writer 미반올림 edges[k]=lo+k·h 를 라이브 스코어 fd 재산출로 복원
  (θ_hold min() 재취득과 대칭). round(raw)=기록 θ 로 재구성 정합 확인
- 경계 창(|r-θ|<1e-6) 카운트는 진단용(원시 경계 재구성 후 잔여 모호성 확인)
"""
import json
import math
import statistics
import sys
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

GATE_EXPR = {
    "tdoc": ("(coalesce(a.corr_bracketId_match,false) OR coalesce(a.corr_meeting_match,false)"
             " OR coalesce(a.corr_bracketId_tdoc_direct,false))"),
    "resolution": ("(coalesce(a.corr_meeting_match,false)"
                   " OR coalesce(a.corr_bracketId_tdoc_direct,false))"),
    "section": "coalesce(a.corr_bracketId_tdoc_direct,false)",
}

fails = []


def check(name, got, want):
    ok = got == want and (type(want) not in (bool, int) or type(got) is type(want))
    print(f"  {'PASS' if ok else 'FAIL'} {name}: got={got} want={want}")
    if not ok:
        fails.append(name)


def _pctl(sorted_vals, q):
    # writer(05_theta_manifest.py) percentile 과 산술 동일 — 동일 lo·h·edges 복원 보장.
    k = (len(sorted_vals) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def finite_values(values):
    if not values or any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
        raise ValueError("Expected nonempty finite numeric observations")
    return values


def quartiles(values):
    finite_values(values)
    if len(values) == 1:
        return values[0], values[0], values[0]
    return statistics.quantiles(values, n=4, method="inclusive")


def source_values():
    """Validate source identities and numeric observations before connecting."""
    def finite_json(value):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Source JSON contains a nonfinite number")
        if isinstance(value, dict):
            for item in value.values():
                finite_json(item)
        elif isinstance(value, list):
            for item in value:
                finite_json(item)
    for value in (MAN, TDS, SCI):
        finite_json(value)
    basis = []
    for group in TDS["groups"]:
        for pair in group["pairs"]:
            reasons = pair.get("excluded_reasons", [])
            if not isinstance(reasons, list) or any(not isinstance(x, str) or not x.strip() for x in reasons):
                raise ValueError("TDS exclusion reasons must be a list of nonempty strings")
            if not reasons:
                basis.append(pair["tds"])
    finite_values(basis)
    ordered = sorted(basis)
    if _pctl(ordered, .75) <= _pctl(ordered, .25) or ordered[-1] <= ordered[0]:
        raise ValueError("TDS basis must have positive IQR and range, as required by the producer")
    by_channel = {ch: [] for ch in ("tdoc", "resolution", "section", "easy")}
    identities = set()
    for entity in SCI["entities"]:
        channel, uri = entity["channel"], entity["entity_URI"]
        if (channel not in by_channel or not isinstance(uri, str) or not uri.strip()
                or (channel, uri) in identities or type(entity["n"]) is not int or entity["n"] < 2):
            raise ValueError("SCI entity identity/member count is invalid or duplicated")
        identities.add((channel, uri))
        by_channel[channel].append(entity["sci"])
    for values in by_channel.values():
        finite_values(values)
    return basis, by_channel


def raw_theta_approve(sess, ch):
    # θ_approve 판정 경계 = writer 가 실제로 쓴 미반올림 값. rel_score 는 6자리라 반올림
    # θ_approve 를 재사용하면 score==round(θ_a) ∧ raw θ_a>round(θ_a) 인 crossing 엣지가
    # 경계 위/아래로 뒤집혀 ±1 오분류가 난다(θ_hold min() 을 반올림 재사용할 때와 동형의
    # 프로브 아티팩트). 그래서 crossing 채택 채널은 라이브 candidate 스코어에서 fd_params
    # 를 writer 와 동일 산술로 재산출해 edges[k]=lo+k·h 를 복원한다. valley 채택 시엔
    # valley_score 가 이미 6자리(raw==round)라 기록값을 그대로 쓴다.
    ap = MAN["theta"]["approve"][ch]
    if ap["formula"].endswith("valley"):
        finite_values([ap["theta"]])
        return ap["theta"]
    xs = sorted(finite_values([rec["r"] for rec in sess.run(
        "MATCH ()-[a:ANCHORS]->() WHERE a.state='candidate' AND a.channel=$ch "
        "RETURN a.relevance_score AS r", ch=ch)]))
    n = len(xs)
    q1, q3 = _pctl(xs, 0.25), _pctl(xs, 0.75)
    iqr = q3 - q1
    h = 2 * iqr / (n ** (1 / 3)) if iqr > 0 else 0.0
    return xs[0] + ap["crossing"]["bin"] * h


# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402


def main():
    global MAN, TDS, SCI
    fails.clear()
    MAN = json.loads((ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_theta_manifest.json").read_text())
    TDS = json.loads((ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_tds_stats.json").read_text())
    SCI = json.loads((ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_sci_stats.json").read_text())

    basis, sci_by_channel = source_values()

    driver = GraphDatabase.driver(axis.bolt_uri("RAN5"),
                                  auth=credentials.neo4j_auth())
    try:
        with driver.session(default_access_mode=READ_ACCESS) as s:
            print("[1] 분류 카운트 — Cypher 서버측 집계 재측정")
            print("    (θ_hold=Cypher min(), θ_approve=라이브 스코어 fd 재산출 edges[k]=lo+k·h —")
            print("     둘 다 writer 의 미반올림 경계를 독립 재구성. 반올림 θ 재사용은 경계 엣지를")
            print("     뒤집는 프로브 아티팩트라 배제)")
            for ch in ("tdoc", "resolution", "section"):
                th_a = raw_theta_approve(s, ch)
                check(f"[{ch}] round(raw θ_approve)=기록 θ_approve",
                      round(th_a, 6), MAN["theta"]["approve"][ch]["theta"])
                th_h_rounded = MAN["theta"]["hold"][ch]["theta"]
                g = GATE_EXPR[ch]
                th_h_raw = s.run(
                    f"""MATCH ()-[a:ANCHORS]->()
                        WHERE a.state='candidate' AND a.channel=$ch AND {g}
                        RETURN min(a.relevance_score) AS m""",
                    ch=ch).single(strict=True)["m"]
                finite_values([th_h_raw])
                check(f"[{ch}] round(raw θ_hold)=기록 θ_hold", round(th_h_raw, 6), th_h_rounded)
                q = f"""
                MATCH ()-[a:ANCHORS]->() WHERE a.state='candidate' AND a.channel=$ch
                RETURN count(*) AS total,
                       sum(CASE WHEN a.relevance_score < $th THEN 1 ELSE 0 END) AS retire,
                       sum(CASE WHEN a.relevance_score >= $th AND a.relevance_score < $ta
                           THEN 1 ELSE 0 END) AS band,
                       sum(CASE WHEN a.relevance_score >= $ta AND {g} THEN 1 ELSE 0 END) AS promote,
                       sum(CASE WHEN a.relevance_score >= $ta AND NOT {g} THEN 1 ELSE 0 END) AS gfail,
                       sum(CASE WHEN abs(a.relevance_score - $ta) < 1e-6
                           THEN 1 ELSE 0 END) AS near_ta,
                       sum(CASE WHEN a.relevance_score >= $th AND a.relevance_score < $thr
                           THEN 1 ELSE 0 END) AS in_round_gap
                """
                rec = s.run(q, ch=ch, th=th_h_raw, ta=th_a, thr=th_h_rounded).single(strict=True)
                if any(type(rec[key]) is not int or rec[key] < 0 for key in
                       ("total", "retire", "band", "promote", "gfail", "near_ta", "in_round_gap")):
                    raise ValueError("Classification counts must be nonnegative integers")
                m = MAN["manifest"]["semantic"][ch]
                check(f"[{ch}] total", rec["total"], m["total"])
                check(f"[{ch}] promote", rec["promote"], m["promote_candidates"])
                check(f"[{ch}] hold_band", rec["band"], m["hold_band"])
                check(f"[{ch}] hold_gate_fail", rec["gfail"], m["hold_gate_fail"])
                check(f"[{ch}] retire", rec["retire"], m["retire_candidates"])
                print(f"       θ_approve 근방(|r-θ_a|<1e-6)={rec['near_ta']} · "
                      f"[raw θ_hold, 반올림 θ_hold) 갭 엣지={rec['in_round_gap']}")
                # θ_approve·θ_hold 둘 다 writer 와 동일한 미반올림 경계로 재측정 — round(raw)=기록
                # 정합 검사가 재구성 일치를 보증. near_ta/in_round_gap 은 경계 밀도 진단용.

    finally:
        driver.close()

    print("[2] θ_drift — TDS basis 에서 분기(valley / Tukey) 재도출")
    # writer(derive_theta_drift)는 유의 이봉이면 valley, 아니면 Tukey 상단 울타리를 쓴다.
    # 기록 method 를 믿지 않고 basis 에서 FD 히스토그램 · 3-빈 평활 · 상위 2봉 persistence 를
    # 다시 계산해 어느 분기가 맞는지부터 정한다. Tukey 만 대조하면 valley 런은 거짓 FAIL 이 된다.
    d = MAN["theta"]["drift"]
    check("TDS basis n", len(basis), d["basis_n"])
    q1, _, q3 = quartiles(basis)
    upper = q3 + 1.5 * (q3 - q1)
    check("tukey upper_fence", round(upper, 6), d["tukey"]["upper_fence"])
    xs = sorted(basis)
    n = len(xs)
    iqr = _pctl(xs, 0.75) - _pctl(xs, 0.25)
    h = 2 * iqr / (n ** (1 / 3)) if iqr > 0 else 0.0
    valley_score = None
    if h > 0 and xs[-1] > xs[0]:
        lo = xs[0]
        nb = max(1, math.ceil((xs[-1] - lo) / h))
        edges = [lo + i * h for i in range(nb + 1)]
        cnt = [0] * nb
        for x in xs:
            cnt[min(int((x - lo) / h), nb - 1)] += 1
        check("drift hist counts", cnt, d["hist"]["counts"])
        sm = [sum(cnt[max(0, i - 1):i + 2]) / len(cnt[max(0, i - 1):i + 2]) for i in range(nb)]
        pk = [i for i in range(nb)
              if sm[i] > (sm[i - 1] if i > 0 else -1.0)
              and sm[i] >= (sm[i + 1] if i + 1 < nb else -1.0)]
        if len(pk) >= 2:
            a, b = sorted(sorted(pk, key=lambda i: sm[i], reverse=True)[:2])
            if b - a >= 2:
                v = min(range(a + 1, b), key=lambda i: sm[i])
                p2 = min(sm[a], sm[b])
                if p2 - sm[v] > 3 * math.sqrt(max(p2, 1.0)):
                    valley_score = round((edges[v] + edges[v + 1]) / 2, 6)
    branch = "valley" if valley_score is not None else "tukey"
    rec_branch = ("valley" if d["method"].startswith("bimodal_valley")
                  else "tukey" if d["method"].startswith("tukey_upper_fence") else d["method"])
    check("θ_drift 분기(재도출=기록 method)", branch, rec_branch)
    check("θ_drift valley 기록 유무", branch == "valley", d["valley"] is not None)
    # 등재 판정에 writer 가 쓴 반올림 전 값. valley_score 는 writer 에서도 이미 6자리다.
    theta_drift_raw = valley_score if branch == "valley" else upper
    check(f"θ_drift({branch})", round(theta_drift_raw, 6), d["theta"])

    print("[3] drift 등재 절 — 반올림 전 θ_drift 로 TDS JSON 독립 재카운트")
    # writer 는 반올림 전 θ 로 `>=` 판정하고 기록에는 6자리로 남긴다. 기록값으로 다시 세면
    # 반올림 틈에 걸린 절이 거짓 FAIL 이 되거나, 잘못 들어간 절이 통과한다.
    check("θ_drift 표시값=manifest", MAN["manifest"]["drift_review_sections"]["theta_drift"], d["theta"])
    flagged = [x["sectionId"] for x in TDS["anchored_intersection"]["detail"]
               if max((t for g in x["groups"] for t in g["pair_tds"]), default=-1) >= theta_drift_raw]
    check("drift n_flagged", len(flagged),
          MAN["manifest"]["drift_review_sections"]["n_flagged"])
    check("drift 섹션 집합 일치", sorted(flagged),
          sorted(x["sectionId"] for x in MAN["manifest"]["drift_review_sections"]["sections"]))

    print("[4] θ_coherence — stdlib quantiles 재측정 + 위반 재카운트")
    for ch in ("tdoc", "resolution", "section", "easy"):
        vals = sci_by_channel[ch]
        q1, _, q3 = quartiles(vals)
        lower = q1 - 1.5 * (q3 - q1)
        check(f"[{ch}] θ_coherence", round(lower, 6),
              MAN["theta"]["coherence"][ch]["theta_coherence"])
        check(f"[{ch}] 위반 수", sum(1 for v in vals if v < lower),
              MAN["theta"]["coherence"][ch]["violations_n"])

    print("[5] crossing — 기록 히스토그램에서 우세 suffix 재산술")
    for ch in ("tdoc", "resolution", "section"):
        ap = MAN["theta"]["approve"][ch]
        h = ap["hist"]
        ct, cr = h["counts_true"], h["counts_rest"]
        nt, nr = ap["subsets"]["n_true"], ap["subsets"]["n_rest"]
        check(f"[{ch}] counts_true 합=n_true", sum(ct), nt)
        check(f"[{ch}] counts_rest 합=n_rest", sum(cr), nr)

        def smooth(c):
            return [sum(c[max(0, i - 1):i + 2]) / len(c[max(0, i - 1):i + 2])
                    for i in range(len(c))]
        smt = smooth([c / nt for c in ct])
        smr = smooth([c / nr for c in cr])
        nb = h["nbins"]
        k = nb
        # 우세 경합은 두 분포가 모두 원시 지지(ct>0 ∧ cr>0)를 갖는 빈에서만 정의된다.
        # 한쪽 원시 카운트가 0 인 빈의 smt/smr 은 3-빈 평활이 이웃에서 옮겨 온 잔상이라
        # native 밀도가 아니므로 투과시키고, 양쪽 원시>0 인 진짜 경합 빈의 smt<smr 에서만
        # 경계를 확정한다 — writer(05_theta_manifest.py derive_theta_approve)의 dominant-suffix
        # 정의를 독립 재유도로 그대로 반영.
        for i in range(nb - 1, -1, -1):
            if ct[i] == 0 or cr[i] == 0 or smt[i] >= smr[i]:
                k = i
            else:
                break
        check(f"[{ch}] crossing bin", k, ap["crossing"]["bin"])
        check(f"[{ch}] crossing 값=edges[k]", h["bin_edges"][k], ap["crossing"]["value"])

    print("[6] 산출 JSON 위생 — audit identical · _theta_raw 잔존 0 · 쓰기 0 선언")
    check("audit.identical", MAN["audit"]["identical"], True)
    raw_leak = "_theta_raw" in (ROOT / "logs/tsg/RAN/email/RAN5/phase-4/s3_theta_manifest.json").read_text()
    check("_theta_raw 잔존 0", raw_leak, False)
    check("state_writes", MAN["manifest"]["state_writes"], 0)
    check("qdrant_writes", MAN["manifest"]["qdrant_writes"], 0)

    print(f"\n독립 검증 결과: {'ALL PASS' if not fails else 'FAIL ' + str(fails)}")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
