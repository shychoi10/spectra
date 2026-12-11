#!/usr/bin/env python3
"""02_derive_theta_prune.py — E-3 S4: 채널별 θ 데이터-도출 + sub-θ 후보 절단 + Section stoplist

Spec: docs/tsg/RAN/email/RAN4/phase-3/design-spec/hard_anchor_spec.md §3(θ 도출)·§8(CQ-3-8)·§10
Ontology: ontology/schema/email-ontology.ttl (D 코어 동결 — 본 스크립트는 ANCHORS 후보 엣지 절단만)
Cycle: Email Layer E-3 (hard 앵커) S4
배경: S3(01_generate_hard_anchors.py)는 θ 없이 전량 candidate를 생성했다(스펙 §10
  데이터-도출-θ 원칙). 본 스크립트는 ① 신호 분포 = 라이브 엣지 relevance_score
  히스토그램(Freedman-Diaconis 빈폭, 3-빈 이동평균 평활, persistence 기반 bimodal 판정)
  ② 음성 대조 = 스펙 §3 "회의·주제 셔플": 표본 email 벡터를 "다른 email의 top-1 타깃"
  가운데 회의 키가 겹치지 않는 상대와 짝지어(derangement) cosine을 측정한 잡음 바닥
  을 실측하고, θ_채널 = max(잡음 p95, bimodal valley)로 도출한 뒤 θ 미달 엣지를
  절단한다. Section 채널은 attractor pair(pair-수준 in-degree가 Tukey 상단 울타리
  Q3+1.5·IQR 초과 ∧ pair 중앙값 점수 < θ_section)를 stoplist로 확정하고 해당 pair의
  엣지를 전량(θ 이상 포함) 제거한다. 좌표-순열(의미 제거) 질의 top-1 분포는 참고
  대조로만 기록하며 θ 산식에 쓰지 않는다. 모든 도출 근거는
  logs/tsg/RAN/email/RAN4/phase-3/s4_theta_derivation.json에 기록한다(CQ-3-8 증거).
사용: python3 scripts/tsg/RAN/email/RAN4/phase-3/neo4j/02_derive_theta_prune.py [--dry-run]
LLM 호출: 0 (저장된 임베딩 재사용 + 결정론 연산만)
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import importlib.util
import json
import math
import random
import re
import statistics
import sys
import time
from pathlib import Path

from neo4j import GraphDatabase, READ_ACCESS
from qdrant_client import QdrantClient
from qdrant_client import models as qm

# S3 스크립트를 모듈 로드해 상수·헬퍼를 그대로 재사용(재계산 정합성 — drift 0)
_S3_PATH = Path(__file__).resolve().parent / "01_generate_hard_anchors.py"
_spec = importlib.util.spec_from_file_location("hard_anchor_s3", _S3_PATH)
s3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s3)
from common.atomic_io import write_json_atomic

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
S3_STATS = _ROOT / "logs/tsg/RAN/email/RAN4/phase-3/s3_semantic_channel_stats.json"
OUT_PATH = _ROOT / "logs/tsg/RAN/email/RAN4/phase-3/s4_theta_derivation.json"
RNG_SEED = 1729     # 재현성 고정 seed(판정값 아님 — p95 안정성은 bootstrap CI로 실증)
N_NOISE = 2000      # 음성 대조 표본 수 — 적정성은 bootstrap CI 폭을 기록해 판단
N_BOOT = 1000
N_PERM_REF = 500    # 참고 대조(좌표-순열) 표본 수 — θ 산식 미사용
PRUNE_BATCH = 50000

_SEC_URI_RE = re.compile(r"^(.+?)-Rel-\d+-(.+)$")


sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-3"))
from anchor_statistics import (  # noqa: E402
    percentile, smooth_and_peaks, bimodal_valley, cosine,
    fd_histogram as _fd_histogram, bootstrap_ci as _bootstrap_ci,
)


def fd_histogram(scores):
    return _fd_histogram(scores, percentile=percentile)


def fetch_channel_scores(driver):
    """라이브 candidate 엣지 점수 수집. section은 (cid,uri,score) 원행도 반환
    (release 변형이 동일 점수를 공유하므로 분포는 cid당 1값으로 dedupe)."""
    per = {}
    with driver.session(default_access_mode=READ_ACCESS) as s:
        for ch in ("tdoc", "resolution"):
            per[ch] = [r["s"] for r in s.run(
                "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel=$ch AND r.state='candidate' "
                "RETURN r.relevance_score AS s", ch=ch)]
        sec_rows = [(r["cid"], r["uri"], r["s"]) for r in s.run(
            "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel='section' AND r.state='candidate' "
            "RETURN r.context_chunk_id AS cid, r.entity_URI AS uri, r.relevance_score AS s")]
    by_cid = {}
    for cid, uri, sc in sec_rows:
        if any(not isinstance(x, str) or not x.strip() for x in (cid, uri)):
            raise ValueError("section candidate identities must be nonempty strings")
        if type(sc) not in (int, float) or not math.isfinite(sc):
            raise ValueError("section candidate score must be a finite number")
        if cid in by_cid and by_cid[cid] != sc:
            raise ValueError("section release variants have inconsistent scores")
        by_cid.setdefault(cid, sc)
    per["section"] = list(by_cid.values())
    return per, sec_rows


def scroll_email_meta(qc, *, expected_points=None):
    """전량 포인트의 신원·페이지·건수를 확인하고 회의 키를 반환한다."""
    if expected_points is None:
        expected_points = qc.count(s3.EMAIL_COLL, exact=True).count
    scan = s3.EmailPointScan(expected_points)
    ids, meets = [], []
    offset = None
    while True:
        pts, offset = qc.scroll(s3.EMAIL_COLL, limit=5000, offset=offset,
                                with_payload=["chunkId", "messageId", "meetingAnchors"],
                                with_vectors=False)
        scan.next_offset(offset)
        for p in pts:
            payload = scan.payload(p.id, p.payload)
            anchors = payload.get("meetingAnchors")
            if anchors is None:
                anchors = []
            if (not isinstance(anchors, list)
                    or any(not isinstance(token, str) or not token.strip() for token in anchors)):
                raise ValueError("Email meetingAnchors must be a list of nonempty strings")
            ids.append(p.id)
            mk = {s3.norm_meet_key(token) for token in anchors} - {None}
            meets.append(frozenset(mk))
        if offset is None:
            break
    scan.finish(qc.count(s3.EMAIL_COLL, exact=True).count)
    return ids, meets


def retrieve_vectors(qc, coll, ids):
    out = {}
    uniq = list(dict.fromkeys(ids))
    for i in range(0, len(uniq), 500):
        for p in qc.retrieve(coll, ids=uniq[i:i + 500],
                             with_vectors=True, with_payload=False):
            out[p.id] = p.vector
    return out


def top1_batch(qc, coll, vecs):
    res = []
    for i in range(0, len(vecs), 128):
        reqs = [qm.QueryRequest(query=v, limit=1, with_payload=False)
                for v in vecs[i:i + 128]]
        responses = qc.query_batch_points(coll, requests=reqs)
        if len(responses) != len(reqs):
            raise ValueError("top-1 response count differs from query count")
        for r in responses:
            if r.points and (type(r.points[0].score) not in (int, float)
                             or not math.isfinite(r.points[0].score)):
                raise ValueError("top-1 score must be a finite number")
            res.append((r.points[0].id, r.points[0].score) if r.points else (None, None))
    return res


def build_pairing(rng, meets_sample):
    """회의-불일치 셔플 페어링(derangement). 양쪽 다 회의 키 보유 시 교집합 공집합 강제,
    한쪽이라도 키 없으면 자기-짝만 배제. 강제 불가 시 fallback(카운트 기록).
    카운트는 배정 도중이 아니라 복구까지 마친 최종 sigma 의 짝마다 센다."""
    n = len(meets_sample)
    if n < 2:
        raise ValueError("derangement requires at least two emails")
    pool = list(range(n))
    rng.shuffle(pool)
    sigma = [None] * n

    def ok(i, j):
        if i == j:
            return False
        a, b = meets_sample[i], meets_sample[j]
        return not (a and b and (a & b))

    self_swap = 0
    for i in range(n):
        pick = None
        for j_idx, j in enumerate(pool):
            if ok(i, j):
                pick = j_idx
                break
        if pick is None:
            for j_idx, j in enumerate(pool):
                if j != i:
                    pick = j_idx
                    break
        if pick is None:  # 남은 후보가 자기 자신뿐 — 직전 배정과 교환
            pool.pop(0)
            sigma[i] = sigma[i - 1]
            sigma[i - 1] = i
            self_swap += 1
            continue
        sigma[i] = pool.pop(pick)
    # 탐욕 배정의 fallback 과 마지막 교환은 짝 조건을 다시 보지 않아, 조건을 지킬 수
    # 있는데도 겹친 짝을 남긴다. 어긴 자리마다 두 짝이 함께 조건을 지키게 되는 교환
    # 상대를 찾아 바꾼다. 무작위 수를 쓰지 않으므로 뒤따르는 rng 흐름은 그대로다.
    repaired = 0
    for i in range(n):
        if ok(i, sigma[i]):
            continue
        for k in range(n):
            if k != i and ok(i, sigma[k]) and ok(k, sigma[i]):
                sigma[i], sigma[k] = sigma[k], sigma[i]
                repaired += 1
                break
    cnt = {"meeting_disjoint": 0, "unconstrained": 0, "fallback_overlap": 0,
           "self_pair": 0, "self_swap": self_swap, "repaired_swap": repaired}
    for i, j in enumerate(sigma):
        if i == j:
            cnt["self_pair"] += 1
        elif meets_sample[i] and meets_sample[j]:
            if meets_sample[i] & meets_sample[j]:
                cnt["fallback_overlap"] += 1
            else:
                cnt["meeting_disjoint"] += 1
        else:
            cnt["unconstrained"] += 1
    return sigma, cnt


def bootstrap_ci(vals, rng, n_boot=N_BOOT):
    return _bootstrap_ci(vals, rng, n_boot=n_boot, percentile=percentile)


def derive_stoplist(sec_rows, theta_section, driver):
    """Section attractor stoplist: pair(spec,절번호) 단위 in-degree가 Tukey 상단 울타리
    초과 ∧ pair별 cid 점수 중앙값 < θ_section 인 pair 확정(엣지 전량 제거 대상)."""
    pairs = {}
    unparsed = 0
    for cid, uri, sc in sec_rows:
        m = _SEC_URI_RE.match(uri)
        if not m:
            unparsed += 1
            continue
        d = pairs.setdefault((m.group(1), m.group(2)), {"cids": {}, "uris": set()})
        d["cids"].setdefault(cid, sc)
        d["uris"].add(uri)
    indegs = sorted(len(d["cids"]) for d in pairs.values())
    if not indegs:
        raise ValueError("section stoplist requires at least one parsed pair")
    q1, q3 = percentile(indegs, 0.25), percentile(indegs, 0.75)
    fence = q3 + 1.5 * (q3 - q1)
    stop = []
    for key, d in sorted(pairs.items()):
        indeg = len(d["cids"])
        if indeg <= fence:
            continue
        med = statistics.median(d["cids"].values())
        if med < theta_section:
            stop.append({"spec": key[0], "section": key[1], "in_degree": indeg,
                         "median_score": round(med, 6), "uris": sorted(d["uris"])})
    all_uris = [u for e in stop for u in e["uris"]]
    titles = {}
    if all_uris:
        with driver.session(default_access_mode=READ_ACCESS) as s:
            for r in s.run("MATCH (x:Section) WHERE x.sectionId IN $u "
                           "RETURN x.sectionId AS sid, x.sectionTitle AS t", u=all_uris):
                titles[r["sid"]] = r["t"]
    for e in stop:
        e["title"] = titles.get(e["uris"][0])
    basis = {"n_pairs": len(pairs), "unparsed_uris": unparsed,
             "indegree_q1": q1, "indegree_q3": q3,
             "tukey_fence": round(fence, 2), "rule": "in_degree > Q3+1.5*IQR AND median < theta_section"}
    return stop, basis


def prune(driver, thetas, stop_uris, dry_run):
    """θ 미달 후보 절단(strict <) + stoplist pair 엣지 전량 제거. LIMIT 배치 루프."""
    deleted = {ch: 0 for ch in s3.CHANNELS}
    stop_deleted = 0
    post = {}
    if dry_run:
        return deleted, stop_deleted, post
    with driver.session() as s:
        for ch, th in thetas.items():
            while True:
                n = s.run(
                    "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel=$ch AND r.state='candidate' "
                    "AND r.relevance_score < $th WITH r LIMIT $lim DELETE r "
                    "RETURN count(*) AS n", ch=ch, th=th, lim=PRUNE_BATCH).single()["n"]
                deleted[ch] += n
                if n < PRUNE_BATCH:
                    break
        if stop_uris:
            while True:
                n = s.run(
                    "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel='section' AND r.state='candidate' "
                    "AND r.entity_URI IN $u WITH r LIMIT $lim DELETE r "
                    "RETURN count(*) AS n", u=stop_uris, lim=PRUNE_BATCH).single()["n"]
                stop_deleted += n
                if n < PRUNE_BATCH:
                    break
        for ch in s3.CHANNELS:
            post[ch] = s.run(
                "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel=$ch AND r.state='candidate' "
                "RETURN count(r) AS n", ch=ch).single()["n"]
    return deleted, stop_deleted, post


def run(dry_run: bool):
    t0 = time.time()
    stats = json.loads(S3_STATS.read_text())
    channels = set(s3.CHANNELS)
    if (not isinstance(stats, dict) or type(stats.get("chunks_scanned")) is not int
            or stats["chunks_scanned"] < 0
            or any(not isinstance(stats.get(key), dict) or set(stats[key]) != channels
                   or any(type(value) is not int or value < 0 for value in stats[key].values())
                   for key in ("written", "write_discrepancy"))):
        raise ValueError("S3 statistics require exact channels and nonnegative integer counts")
    qc = QdrantClient(host="localhost", port=6333, timeout=120)
    driver = None

    try:
        driver = GraphDatabase.driver(s3.NEO4J_URI, auth=s3.NEO4J_AUTH)
        # [0] 게이트: S3 전량 런 정합(전량 스캔 + 기록 괴리 0 + 라이브 엣지 수 일치)
        email_total = qc.count(s3.EMAIL_COLL, exact=True).count
        if email_total != stats["chunks_scanned"]:
            sys.exit(f"ABORT: email 포인트 {email_total} != S3 chunks_scanned {stats['chunks_scanned']}")
        if any(v != 0 for v in stats["write_discrepancy"].values()):
            sys.exit("ABORT: S3 write_discrepancy != 0")
        with driver.session(default_access_mode=READ_ACCESS) as s:
            live = {ch: s.run(
                "MATCH (:EmailMessage)-[r:ANCHORS]->() WHERE r.channel=$ch AND r.state='candidate' "
                "RETURN count(r) AS n", ch=ch).single()["n"] for ch in s3.CHANNELS}
        for ch in s3.CHANNELS:
            if live[ch] != stats["written"][ch]:
                sys.exit(f"ABORT: 라이브 {ch} 후보 {live[ch]} != S3 written {stats['written'][ch]}")
        print(f"[gate] email={email_total} live_pre_prune={live}")

        # 표본 추출과 θ 계산 전에 모집단 스캔이 완전하고 건수가 유지되는지 확인한다.
        ids, meets = scroll_email_meta(qc, expected_points=email_total)
        if len(ids) < N_NOISE:
            sys.exit(f"ABORT: email sample population {len(ids)} < required {N_NOISE}")

        # [1] 신호 분포: 라이브 엣지 relevance_score 히스토그램 + bimodal 판정
        per_scores, sec_rows = fetch_channel_scores(driver)
        signal = {}
        for ch, vals in per_scores.items():
            hist = fd_histogram(vals)
            sm, peaks = smooth_and_peaks(hist["counts"])
            valley = bimodal_valley(sm, peaks, hist["bin_edges"]) if len(hist["counts"]) > 2 else None
            signal[ch] = {"hist": hist, "n_local_maxima": len(peaks), "valley": valley}
            print(f"[signal] {ch}: n={hist['stats']['n']} median={hist['stats']['median']} "
                  f"bins={len(hist['counts'])} peaks={len(peaks)} "
                  f"valley={valley['valley_score'] if valley else '-'}")

        # [2] 음성 대조: 회의-불일치 셔플 페어링(스펙 §3 잡음 바닥)
        rng = random.Random(RNG_SEED)
        idxs = rng.sample(range(len(ids)), N_NOISE)
        sample_ids = [ids[i] for i in idxs]
        sample_meets = [meets[i] for i in idxs]
        evecs = retrieve_vectors(qc, s3.EMAIL_COLL, sample_ids)
        if len(evecs) != N_NOISE:
            sys.exit(f"ABORT: email 벡터 회수 {len(evecs)} != {N_NOISE}")
        ordered_vecs = [evecs[pid] for pid in sample_ids]
        top1 = {ch: top1_batch(qc, coll, ordered_vecs)
                for ch, (coll, _f) in s3.CHANNELS.items()}
        sigma, pair_cnt = build_pairing(rng, sample_meets)
        print(f"[pairing] {pair_cnt}")
        noise = {}
        for ch, (coll, _f) in s3.CHANNELS.items():
            hitvecs = retrieve_vectors(qc, coll, [h for h, _ in top1[ch] if h is not None])
            arr = []
            for i in range(N_NOISE):
                hid = top1[ch][sigma[i]][0]
                hv = hitvecs.get(hid)
                if hv is not None:
                    arr.append(cosine(ordered_vecs[i], hv))
            arr.sort()
            rep = sorted(sc for _, sc in top1[ch] if sc is not None)
            noise[ch] = {"n": len(arr), "p95": round(percentile(arr, 0.95), 6),
                         "p95_boot_ci95": bootstrap_ci(arr, random.Random(RNG_SEED + 7)),
                         "scores": [round(x, 5) for x in arr],
                         "replication_top1_p50": round(percentile(rep, 0.5), 6),
                         "replication_scores": [round(x, 5) for x in rep]}
            print(f"[noise] {ch}: n={noise[ch]['n']} p95={noise[ch]['p95']} "
                  f"ci95={noise[ch]['p95_boot_ci95']} rep_p50={noise[ch]['replication_top1_p50']}")

        # [3] 참고 대조: 좌표-순열(의미 제거) 질의 top-1 — 기록만, θ 산식 미사용
        pvecs = []
        for k, v in enumerate(ordered_vecs[:N_PERM_REF]):
            vv = list(v)
            random.Random(RNG_SEED * 1000 + k).shuffle(vv)
            pvecs.append(vv)
        perm = {}
        for ch, (coll, _f) in s3.CHANNELS.items():
            scs = sorted(sc for _, sc in top1_batch(qc, coll, pvecs) if sc is not None)
            perm[ch] = {"n": len(scs), "p95": round(percentile(scs, 0.95), 6),
                        "scores": [round(x, 5) for x in scs],
                        "note": "참고 전용(선택효과 포함 의미-제거 바닥) — θ 산식 미사용"}
            print(f"[perm-ref] {ch}: p95={perm[ch]['p95']}")

        # [4] θ = max(잡음 p95, bimodal valley)
        thetas, theta_basis = {}, {}
        for ch in s3.CHANNELS:
            np95 = noise[ch]["p95"]
            v = signal[ch]["valley"]
            theta = max(np95, v["valley_score"]) if v else np95
            thetas[ch] = theta
            theta_basis[ch] = {"noise_p95": np95,
                               "valley": v["valley_score"] if v else None,
                               "theta": theta, "formula": "max(noise_p95, bimodal_valley)"}
            print(f"[theta] {ch}: noise_p95={np95} valley={v['valley_score'] if v else '-'} -> {theta}")

        # [5] Section stoplist + [6] 절단
        stop, stop_basis = derive_stoplist(sec_rows, thetas["section"], driver)
        stop_uris = sorted({u for e in stop for u in e["uris"]})
        print(f"[stoplist] pairs={len(stop)} uris={len(stop_uris)} basis={stop_basis}")
        deleted, stop_deleted, post = prune(driver, thetas, stop_uris, dry_run)

        out = {"run_ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "dry_run": dry_run,
               "gate": {"email_points": email_total,
                        "s3_chunks_scanned": stats["chunks_scanned"],
                        "live_pre_prune": live},
               "rng_seed": RNG_SEED, "n_noise": N_NOISE, "n_boot": N_BOOT,
               "n_perm_ref": N_PERM_REF,
               "noise_control": {"method": "회의-불일치 셔플 페어링: cosine(email_i, "
                                           "top1_target(email_sigma(i))), sigma=derangement",
                                 "pairing": pair_cnt, "channels": noise},
               "perm_reference": perm,
               "signal": signal,
               "theta": theta_basis,
               "stoplist": {"basis": stop_basis, "entries": stop,
                            "n_pairs_stoplisted": len(stop), "n_uris": len(stop_uris)},
               "prune": {"deleted_below_theta": deleted, "stoplist_deleted": stop_deleted,
                         "post_counts": post},
               "elapsed_sec": round(time.time() - t0, 1)}
        out_path = OUT_PATH.with_name(OUT_PATH.stem + ".dryrun.json") if dry_run else OUT_PATH
        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(out_path, out)
    finally:
        try:
            if driver is not None:
                driver.close()
        finally:
            qc.close()
    print("##METRICS##")
    print(json.dumps({"theta": theta_basis, "deleted_below_theta": deleted,
                      "stoplist_pairs": len(stop), "stoplist_deleted": stop_deleted,
                      "post_counts": post, "dry_run": dry_run,
                      "elapsed_sec": out["elapsed_sec"]}, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description="E-3 S4 θ 도출·절단·stoplist")
    ap.add_argument("--dry-run", action="store_true",
                    help="θ·stoplist 도출을 별도 .dryrun.json에 기록(절단 생략)")
    args = ap.parse_args()
    run(args.dry_run)


if __name__ == "__main__":
    main()
