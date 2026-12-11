#!/usr/bin/env python3
"""03_generate_deterministic_anchors.py — E-3 S4: 결정론 보조 채널(Meeting·AgendaItem) 앵커 생성

Spec: docs/tsg/RAN/email/RAN3/phase-3/design-spec/hard_anchor_spec.md §1(보조 채널)·§5(엣지 스키마)·§9(EP-1)
Ontology: ontology/schema/email-ontology.ttl (D 코어 동결 — ANCHORS 후보 엣지 가산만)
Cycle: Email Layer E-3 (hard 앵커) S4
배경: Meeting·AgendaItem 은 임베딩 대상이 아닌 결정론 보조 채널이다(스펙 §1).
  이메일 payload의 meetingAnchors → norm_meet_key 정규화 → Meeting.canonicalMeetingNumber
  ('RAN3#'+키) 매칭, subject의 AI 번호(extract_subject_agendas) × 회의 키 →
  AgendaItem 복합 키 {meetingNumber, agendaNumber} 매칭으로 엣지를 만든다.
  relevance_score는 하드코딩이 아니라 S3 전량 런 실측 동의율(의미 top-1과 결정론
  키의 일치율, s3_semantic_channel_stats.json)에서 도출한다: meeting 채널 =
  meeting_agree_tdoc 비율(PRIMARY; meeting_agree_resolution은 참고 기록),
  agenda 채널 = agenda_agree_tdoc 비율. 결정론 문자열 일치가 곧 의미적 관련성은
  아니므로 이 동의율이 곧 후보 신뢰도의 실측 하한 근거다(승격 판정은 E-4).
  canonicalMeetingNumber 충돌(한 키에 노드 둘 이상)은 모호성 드롭+카운트, EP-1 경계는
  Meeting.workingGroup 전수 'RAN3' 단언으로 강제(위반 시 중단).
사용: python3 scripts/tsg/RAN/email/RAN3/phase-3/neo4j/03_generate_deterministic_anchors.py [--limit N]
LLM 호출: 0 (결정론 키 매칭만 — 임베딩·질의 호출도 없음)
"""
from __future__ import annotations

__version__ = "1.0.0"

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from contextlib import closing

from neo4j import GraphDatabase
from qdrant_client import QdrantClient

# S3 스크립트의 정규화 헬퍼를 그대로 재사용(키 정규화 drift 0)
_S3_PATH = Path(__file__).resolve().parent / "01_generate_hard_anchors.py"
_spec = importlib.util.spec_from_file_location("hard_anchor_s3", _S3_PATH)
s3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s3)
from common.atomic_io import write_json_atomic

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
S3_STATS = _ROOT / "logs/tsg/RAN/email/RAN3/phase-3/s3_semantic_channel_stats.json"
OUT_PATH = _ROOT / "logs/tsg/RAN/email/RAN3/phase-3/s4_deterministic_channel_stats.json"
BATCH = 4000

CY_MEETING = (
    "UNWIND $rows AS r "
    "MATCH (t:Meeting {id: r.tid}) "
    "MERGE (m:EmailMessage {id: r.mid}) "
    "MERGE (m)-[a:ANCHORS {context_chunk_id: r.cid, entity_URI: r.uri}]->(t) "
    "SET a.relevance_score=$rel, a.temporal_validity=$ts, a.source_tier=$tier, "
    "a.state=$state, a.channel='meeting', a.match_key=r.mk "
    "RETURN count(*) AS n")

CY_AGENDA = (
    "UNWIND $rows AS r "
    "MATCH (t:AgendaItem {meetingNumber: r.mn, agendaNumber: r.an}) "
    "MERGE (m:EmailMessage {id: r.mid}) "
    "MERGE (m)-[a:ANCHORS {context_chunk_id: r.cid, entity_URI: r.uri}]->(t) "
    "SET a.relevance_score=$rel, a.temporal_validity=$ts, a.source_tier=$tier, "
    "a.state=$state, a.channel='agenda', a.match_key=r.mk "
    "RETURN count(*) AS n")


def preload(driver):
    """Meeting canonical→id 맵(+EP-1 단언) / AgendaItem 복합 키 집합."""
    canon_map, ambiguous = {}, set()
    ai_keys = set()
    with driver.session() as s:
        non_ran3 = s.run(
            "MATCH (m:Meeting) WHERE m.workingGroup <> 'RAN3' OR m.workingGroup IS NULL "
            "RETURN count(m) AS n").single()["n"]
        if non_ran3 != 0:
            sys.exit(f"ABORT(EP-1): RAN3 아닌 Meeting 노드 {non_ran3}건 — 앵커 생성 중단")
        for r in s.run("MATCH (m:Meeting) RETURN m.id AS id, "
                       "m.canonicalMeetingNumber AS canon"):
            canon_map.setdefault(r["canon"], []).append(r["id"])
        for r in s.run("MATCH (a:AgendaItem) RETURN a.meetingNumber AS mn, "
                       "a.agendaNumber AS an"):
            ai_keys.add((r["mn"], r["an"]))
    for canon, ids in canon_map.items():
        if len(ids) > 1:
            ambiguous.add(canon)
    print(f"[preload] meetings={sum(len(v) for v in canon_map.values())} "
          f"canon_keys={len(canon_map)} ambiguous={sorted(ambiguous)} "
          f"agenda_keys={len(ai_keys)}")
    return canon_map, ambiguous, ai_keys


def flush(sess, cypher, rows, rel, run_ts):
    if not rows:
        return 0
    return sess.run(cypher, rows=rows, rel=rel, ts=run_ts,
                    tier=s3.SOURCE_TIER, state=s3.STATE).single()["n"]


def run(limit: int | None):
    if limit is not None and (type(limit) is not int or limit <= 0):
        raise ValueError("--limit 은 1 이상 — 전량은 --limit 을 빼고 실행한다")
    t0 = time.time()
    stats = json.loads(S3_STATS.read_text())
    if (not isinstance(stats, dict)
            or type(stats.get("chunks_scanned")) is not int or stats["chunks_scanned"] < 0
            or ("complete" in stats and type(stats["complete"]) is not bool)):
        raise ValueError("S3 통계의 스캔 수와 완전성 기록이 올바르지 않음")
    for key in ("meeting_agree_tdoc", "agenda_agree_tdoc", "meeting_agree_resolution"):
        stat = stats.get(key)
        if (not isinstance(stat, dict) or type(stat.get("agree")) is not int
                or type(stat.get("total")) is not int
                or not 0 <= stat["agree"] <= stat["total"]):
            raise ValueError(f"S3 {key}: 정수 동의 수 0 <= agree <= total 필요")

    with closing(QdrantClient(host="localhost", port=6333, timeout=120)) as qc:
        # relevance 와 지원 여부는 S3 전량 통계에서만 도출한다. 02 와 같은 수락 조건:
        # S3 스캔 수가 현재 email 포인트 수와 같아야 하고, 완전성 기록이 있으면 참이어야 한다.
        email_total = qc.count(s3.EMAIL_COLL, exact=True).count
        scan = s3.EmailPointScan(email_total)
        if ("complete" in stats and stats["complete"] is not True) or stats["chunks_scanned"] != email_total:
            sys.exit(f"ABORT: S3 통계가 전량이 아님 (chunks_scanned {stats['chunks_scanned']} "
                     f"vs email 포인트 {email_total}, complete={stats.get('complete')})")

        def derive_rel(stat):
            """실측 동의율로 후보 점수를 도출한다. agree 또는 total이 0이면
            해당 채널을 미지원으로 기록하고 후보를 생성하지 않는다. 비율이 1이면
            candidate 점수의 상한을 지키도록 0.9999로 제한한다."""
            agree, total = stat["agree"], stat["total"]
            if total == 0 or agree == 0:
                return None
            return round(min(agree / total, 0.9999), 6)

        rel_meeting = derive_rel(stats["meeting_agree_tdoc"])
        rel_agenda = derive_rel(stats["agenda_agree_tdoc"])
        _mr = stats["meeting_agree_resolution"]
        rate_meet_res = round(_mr["agree"] / _mr["total"], 6) if _mr["total"] else None
        sup = {"meeting": rel_meeting is not None, "agenda": rel_agenda is not None}
        unsupported = sorted(ch for ch, ok in sup.items() if not ok)
        print(f"[rates] meeting={rel_meeting} (basis {stats['meeting_agree_tdoc']}) "
              f"agenda={rel_agenda} (basis {stats['agenda_agree_tdoc']}) "
              f"aux meeting_agree_resolution={rate_meet_res} · 미지원 채널={unsupported}")

        run_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        driver = GraphDatabase.driver(s3.NEO4J_URI, auth=s3.NEO4J_AUTH)
        try:
            canon_map, ambiguous, ai_keys = preload(driver)

            cnt = {"chunks_scanned": 0, "chunks_with_meeting_key": 0,
                   "submitted": {"meeting": 0, "agenda": 0},
                   "written": {"meeting": 0, "agenda": 0},
                   "ambiguous_canonical_dropped": 0, "meeting_key_no_node": 0,
                   "agenda_pair_no_node": 0}
            rows_m, rows_a = [], []
            offset = None
            with driver.session() as sess:
                while True:
                    pts, offset = qc.scroll(
                        s3.EMAIL_COLL,
                        limit=min(2000, limit - cnt["chunks_scanned"]) if limit is not None else 2000,
                        offset=offset,
                        with_payload=["chunkId", "messageId", "subject", "meetingAnchors"],
                        with_vectors=False)
                    scan.next_offset(offset)
                    for p in pts:
                        if limit is not None and cnt["chunks_scanned"] >= limit:
                            break
                        pl = scan.payload(p.id, p.payload)
                        cid, mid = pl["chunkId"], pl["messageId"]
                        meeting_anchors = pl.get("meetingAnchors")
                        subject = pl.get("subject")
                        meeting_anchors = [] if meeting_anchors is None else meeting_anchors
                        subject = "" if subject is None else subject
                        if (not isinstance(meeting_anchors, list)
                                or any(not isinstance(token, str) for token in meeting_anchors)
                                or not isinstance(subject, str)):
                            raise ValueError("meetingAnchors 문자열 목록과 subject 문자열 필요")
                        cnt["chunks_scanned"] += 1
                        meet_keys = sorted({s3.norm_meet_key(t)
                                            for t in meeting_anchors} - {None})
                        if meet_keys:
                            cnt["chunks_with_meeting_key"] += 1
                        subj_agendas = sorted(s3.extract_subject_agendas(subject))
                        seen_m, seen_a = set(), set()
                        for mk in meet_keys:
                            canon = f"RAN3#{mk}"
                            if canon in ambiguous:
                                cnt["ambiguous_canonical_dropped"] += 1
                                continue
                            ids = canon_map.get(canon)
                            if not ids:
                                cnt["meeting_key_no_node"] += 1
                                continue
                            tid = ids[0]
                            if sup["meeting"] and (cid, tid) not in seen_m:
                                seen_m.add((cid, tid))
                                rows_m.append({"mid": mid, "cid": cid, "uri": tid,
                                               "tid": tid, "mk": canon})
                            if sup["agenda"]:
                                for ag in subj_agendas:
                                    if (mk, ag) not in ai_keys:
                                        cnt["agenda_pair_no_node"] += 1
                                        continue
                                    uri = f"AI::{mk}::{ag}"
                                    if (cid, uri) not in seen_a:
                                        seen_a.add((cid, uri))
                                        rows_a.append({"mid": mid, "cid": cid, "uri": uri,
                                                       "mn": mk, "an": ag, "mk": f"{canon}/AI {ag}"})
                        if len(rows_m) >= BATCH:
                            cnt["submitted"]["meeting"] += len(rows_m)
                            cnt["written"]["meeting"] += flush(sess, CY_MEETING, rows_m,
                                                               rel_meeting, run_ts)
                            rows_m = []
                        if len(rows_a) >= BATCH:
                            cnt["submitted"]["agenda"] += len(rows_a)
                            cnt["written"]["agenda"] += flush(sess, CY_AGENDA, rows_a,
                                                              rel_agenda, run_ts)
                            rows_a = []
                    if cnt["chunks_scanned"] and cnt["chunks_scanned"] % 50000 < 2000:
                        print(f"  progress: chunks={cnt['chunks_scanned']} "
                              f"submitted={cnt['submitted']} ({round(time.time() - t0)}s)")
                    if offset is None or (limit is not None and cnt["chunks_scanned"] >= limit):
                        break
                scan.finish(qc.count(s3.EMAIL_COLL, exact=True).count, limit=limit)
                cnt["submitted"]["meeting"] += len(rows_m)
                if rows_m:
                    cnt["written"]["meeting"] += flush(sess, CY_MEETING, rows_m, rel_meeting, run_ts)
                cnt["submitted"]["agenda"] += len(rows_a)
                if rows_a:
                    cnt["written"]["agenda"] += flush(sess, CY_AGENDA, rows_a, rel_agenda, run_ts)
                live = {ch: sess.run(
                    "MATCH ()-[r:ANCHORS]->() WHERE r.channel=$ch AND r.state='candidate' "
                    "RETURN count(r) AS n", ch=ch).single()["n"] for ch in ("meeting", "agenda")}
        finally:
            driver.close()

        if limit is None and cnt["chunks_scanned"] != email_total:
            raise ValueError("email scan count differs from full-run population")
        out = {"run_ts": run_ts,
               "supported_channels": [ch for ch, ok in sup.items() if ok],
               "unsupported_channels": unsupported,
               "relevance_basis": {
                   "meeting": {"rate": rel_meeting, "primary": "meeting_agree_tdoc",
                               "supported": sup["meeting"], **stats["meeting_agree_tdoc"],
                               "aux_meeting_agree_resolution": rate_meet_res},
                   "agenda": {"rate": rel_agenda, "primary": "agenda_agree_tdoc",
                              "supported": sup["agenda"], **stats["agenda_agree_tdoc"]}},
               **cnt, "live_candidate_counts": live,
               "write_discrepancy": {ch: cnt["submitted"][ch] - cnt["written"][ch]
                                     for ch in ("meeting", "agenda")},
               "elapsed_sec": round(time.time() - t0, 1)}
        # 스모크(--limit)는 정본 전량-런 기록을 덮지 않도록 별도 파일에 기록
        out_path = (OUT_PATH.with_name(OUT_PATH.stem + ".smoke.json")
                    if limit is not None else OUT_PATH)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(out_path, out)
        print("##METRICS##")
        print(json.dumps(out, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser(description="E-3 S4 결정론 보조 채널 앵커 생성")
    ap.add_argument("--limit", type=int, default=None,
                    help="스캔 청크 수 상한(스모크 전용)")
    args = ap.parse_args()
    if args.limit is not None and args.limit <= 0:
        ap.error("--limit 은 1 이상 — 전량은 --limit 을 빼고 실행한다")
    run(args.limit)


if __name__ == "__main__":
    main()
