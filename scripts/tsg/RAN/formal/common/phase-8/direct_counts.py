#!/usr/bin/env python3
"""Phase-8 CR 청크 파일·컬렉션·KG 의 직접 집계를 읽기 전용으로 다시 센다.

README · step3_validation 의 수치 가운데 `cq_search_results.json` 에 없는 값(파일 바이트, 파서 기록,
본문 토큰 분포, 필드 누락, 전략별 TDoc, Neo4j 존재, Phase-7 절 ID 대조)의 근거 기록을 만든다.

> 주의: 청크 파일은 수백 MB 라 `json.load` 로 통째로 읽지 않고 `json_stream.iter_array` 로 한 청크씩 읽는다.
> Neo4j 는 읽기 세션만 열고, Qdrant 는 점 수 · `chunkType` 필터 count · `ts_sections` payload 순회만 한다.
> Qdrant `cr_chunks` 의 전체 payload 순회(ID·본문 해시 대조)는 하지 않으므로 그 값은 이 기록에 없다.

사용법:
    python3 direct_counts.py --wg RAN1 [--out PATH]
"""
import argparse
import hashlib
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
for extra in (PROJECT_ROOT / "scripts" / "common", PROJECT_ROOT / "scripts" / "common" / "common",
              Path(__file__).resolve().parents[1]):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))
from common import axis, credentials  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
from json_stream import iter_array  # noqa: E402

HEADER_FIELDS = ("workItem", "meeting", "category", "source", "title", "clausesAffected", "crPackId")
REQUIRED_FIELDS = ("tdocNumber", "specNumber", "crNumber", "text")


def scan_chunks(path: Path) -> dict:
    """청크를 하나씩 읽어 파일 쪽 값을 센다."""
    n = header = body = 0
    seen_ids: set[str] = set()
    dup_ids = 0
    empty_text = 0
    required_missing = Counter()
    header_missing = Counter()
    body_with_pack = body_with_tsg = 0
    body_tokens: list[int] = []
    body_with_section = 0
    tdocs: set[str] = set()
    strategy_chunks = Counter()
    strategy_tdocs: dict[str, set] = defaultdict(set)
    header_strategy: dict[str, set] = defaultdict(set)
    body_per_tdoc = Counter()
    chunks_per_tdoc = Counter()
    section_ids: set[str] = set()
    header_packs: set[str] = set()
    tdoc_meeting: dict[str, set] = defaultdict(set)
    specs: set[str] = set()
    body_tokens_by_tdoc: dict[str, list] = defaultdict(list)
    for c in iter_array(path, "chunks"):
        n += 1
        cid = c.get("chunkId")
        if cid in seen_ids:
            dup_ids += 1
        seen_ids.add(cid)
        if not (c.get("text") or "").strip():
            empty_text += 1
        for k in REQUIRED_FIELDS:
            if not c.get(k):
                required_missing[k] += 1
        t = c.get("tdocNumber") or ""
        if t:
            tdocs.add(t)
            chunks_per_tdoc[t] += 1
            tdoc_meeting[t].add(c.get("meeting") or "")
        if c.get("specNumber"):
            specs.add(c["specNumber"])
        st = c.get("strategy") or ""
        strategy_chunks[st] += 1
        strategy_tdocs[st].add(t)
        for sid in c.get("sectionIds") or []:
            section_ids.add(sid)
        if c.get("chunkType") == "header":
            header += 1
            header_strategy[t].add(st)
            for k in HEADER_FIELDS:
                if not c.get(k):
                    header_missing[k] += 1
            if c.get("crPackId"):
                header_packs.add(c["crPackId"])
        elif c.get("chunkType") == "body":
            body += 1
            body_per_tdoc[t] += 1
            tok = c.get("tokenCount")
            body_tokens.append(tok)
            body_tokens_by_tdoc[t].append(tok)
            if c.get("chunkSectionId"):
                body_with_section += 1
            if c.get("crPackId"):
                body_with_pack += 1
            if c.get("tsgMeeting"):
                body_with_tsg += 1
    del seen_ids
    # 전략별 TDoc 은 header 청크의 strategy 로 정한다(`evaluate_strategy_check` 와 같은 기준).
    tdoc_strategy = {}
    multi_strategy = 0
    for t, sts in header_strategy.items():
        if len(sts) != 1:
            multi_strategy += 1
        tdoc_strategy[t] = sorted(sts)[0]
    by_header_strategy = Counter(tdoc_strategy.values())
    shape_broken = []
    single_body = Counter()
    for t, st in tdoc_strategy.items():
        b = body_per_tdoc.get(t, 0)
        ok = (b == 0) if st == "A" else (b == 1) if st == "B" else (b >= 1)
        if not ok:
            shape_broken.append(t)
        if b == 1:
            single_body[st] += 1
    toks = sorted(x for x in body_tokens if type(x) is int)
    return {
        "_internal": {
            "tdocs": tdocs, "specs": specs, "section_ids": section_ids, "header_packs": header_packs,
            "tdoc_meeting": tdoc_meeting, "chunks_per_tdoc": chunks_per_tdoc,
            "body_tokens_by_tdoc": body_tokens_by_tdoc,
        },
        "chunks": n, "header": header, "body": body, "other_type": n - header - body,
        "distinctTdoc": len(tdocs),
        "duplicateChunkId": dup_ids, "emptyText": empty_text,
        "requiredMissing": {k: required_missing.get(k, 0) for k in REQUIRED_FIELDS},
        "headerMissing": {k: header_missing.get(k, 0) for k in HEADER_FIELDS},
        "bodyWithCrPackId": body_with_pack, "bodyWithTsgMeeting": body_with_tsg,
        "bodyTokenCount": {
            "nonInt": len(body_tokens) - len(toks),
            "min": toks[0] if toks else None, "max": toks[-1] if toks else None,
            "mean": round(sum(toks) / len(toks), 2) if toks else None,
            "median": statistics.median(toks) if toks else None,
            "lt50": sum(1 for x in toks if x < 50), "gt5000": sum(1 for x in toks if x > 5000),
        },
        "bodyWithChunkSectionId": body_with_section,
        "strategyChunks": dict(sorted(strategy_chunks.items())),
        "strategyDistinctTdocAnyChunk": {k: len(v) for k, v in sorted(strategy_tdocs.items())},
        "strategyDistinctTdocByHeader": dict(sorted(by_header_strategy.items())),
        "tdocWithoutHeader": len(tdocs - set(header_strategy)),
        "tdocWithMultipleHeaderStrategies": multi_strategy,
        "shapeBroken": len(shape_broken), "shapeBrokenTdocs": sorted(shape_broken)[:50],
        "singleBodyTdocByStrategy": dict(sorted(single_body.items())),
        "distinctSectionIds": len(section_ids),
    }


def parse_stats(path: Path, internal: dict) -> dict:
    d = json.loads(path.read_text(encoding="utf-8"))
    omitted = d.get("unchangedSectionsOmitted") or []
    omitted_tdocs = {e.get("tdocNumber") for e in omitted}
    cpt = internal["chunks_per_tdoc"]
    tdocs = internal["tdocs"]
    return {
        "total_cr_files": d.get("total_cr_files"),
        "errors": len(d.get("errors") or []),
        "notCr": {k: len(v) for k, v in (d.get("notCr") or {}).items()},
        "strategy_distribution": d.get("strategy_distribution"),
        "unchangedSectionsOmitted": {
            "entries": len(omitted),
            "distinctTdoc": len(omitted_tdocs),
            "sections": sum(len(e.get("sections") or []) for e in omitted),
            "chunksOfOmittedTdocs": sum(cpt.get(t, 0) for t in omitted_tdocs),
            "otherTdocs": len(tdocs - omitted_tdocs),
            "chunksOfOtherTdocs": sum(v for t, v in cpt.items() if t not in omitted_tdocs),
            "omittedTdocsWithoutChunks": len(omitted_tdocs - tdocs),
        },
    }


def neo4j_counts(wg: str, internal: dict) -> dict:
    from neo4j import GraphDatabase
    tdocs = sorted(internal["tdocs"])
    specs = sorted(internal["specs"])
    packs = sorted(internal["header_packs"])
    out = {}
    with GraphDatabase.driver(axis.bolt_uri(wg), auth=credentials.neo4j_auth()) as driver:
        with driver.session(default_access_mode="READ") as s:
            def read(q, **p):
                return s.execute_read(lambda tx: [r.data() for r in tx.run(q, **p)])
            rows = read("UNWIND $tdocs AS t OPTIONAL MATCH (n {tdocNumber: t}) WHERE n:CR OR n:Tdoc "
                        "RETURN t AS t, count(n) > 0 AS found", tdocs=tdocs)
            found = {r["t"] for r in rows if r["found"]}
            out["tdocFoundCrOrTdoc"] = len(found)
            out["tdocTotal"] = len(tdocs)
            prefix = wg + "#"
            mrows = read("MATCH (m:Meeting) WHERE m.canonicalMeetingNumber STARTS WITH $p "
                         "RETURN collect(m.canonicalMeetingNumber) AS meetings", p=prefix)
            kg_meetings = set(mrows[0]["meetings"]) if mrows else set()
            in_meeting = {t for t in tdocs if internal["tdoc_meeting"][t] & kg_meetings}
            out["tdocInRegisteredMeeting"] = len(in_meeting)
            out["tdocInRegisteredMeetingFound"] = len(in_meeting & found)
            out["tdocOutsideRegisteredMeeting"] = len(tdocs) - len(in_meeting)
            rows = read("UNWIND $specs AS s OPTIONAL MATCH (sp:Spec {specNumber: s}) "
                        "RETURN s AS s, count(sp) AS nodes", specs=specs)
            out["specTotal"] = len(specs)
            out["specFound"] = sum(1 for r in rows if r["nodes"] > 0)
            out["specNodes"] = sum(r["nodes"] for r in rows)
            rows = read("UNWIND $packs AS p OPTIONAL MATCH (cp:CRPack {crPackId: p}) "
                        "RETURN p AS p, count(cp) > 0 AS found", packs=packs)
            out["crPackTotal"] = len(packs)
            out["crPackFound"] = sum(1 for r in rows if r["found"])
    return out


def qdrant_counts(wg: str, internal: dict) -> dict:
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import FieldCondition, Filter, MatchValue
    q = QdrantClient(host="localhost", port=6333, timeout=120)
    try:
        cr = axis.qdrant_collection(wg, "cr_chunks")
        ts = axis.qdrant_collection(wg, "ts_sections")
        out = {"crCollection": cr, "tsCollection": ts}
        out["crPoints"] = q.get_collection(cr).points_count
        for typ in ("header", "body"):
            out[f"crPoints_{typ}"] = q.count(cr, count_filter=Filter(must=[
                FieldCondition(key="chunkType", match=MatchValue(value=typ))]), exact=True).count
        # Phase-7: ts_sections payload 의 sectionId · specNumber 만 끝까지 넘겨 읽는다.
        ts_ids: set[str] = set()
        ts_specs: set[str] = set()
        offset = None
        seen_offsets = set()
        pts = 0
        while True:
            res, offset = q.scroll(ts, limit=2000, with_payload=["sectionId", "specNumber"],
                                   with_vectors=False, offset=offset)
            for p in res:
                pts += 1
                if p.payload.get("sectionId"):
                    ts_ids.add(p.payload["sectionId"])
                if p.payload.get("specNumber"):
                    ts_specs.add(p.payload["specNumber"])
            if offset is None:
                break
            if offset in seen_offsets:
                raise RuntimeError(f"Repeated Qdrant scroll offset: {offset!r}")
            seen_offsets.add(offset)
        out["tsPoints"] = pts
        out["tsDistinctSectionId"] = len(ts_ids)
        out["tsDistinctSpec"] = len(ts_specs)
        # 하위 절 prefix 판정: Phase-7 ID 의 모든 앞머리 "a.b" 를 모아 둔다.
        ts_prefixes: set[str] = set()
        for i in ts_ids:
            parts = i.split(".")
            for k in range(1, len(parts)):
                ts_prefixes.add(".".join(parts[:k]))
        exact = prefix = neither = in_scope = 0
        for sid in internal["section_ids"]:
            spec = max((s for s in ts_specs if sid.startswith(s + "-")), key=len, default="")
            if spec:
                in_scope += 1
            if sid in ts_ids:
                exact += 1
            elif sid in ts_prefixes:
                prefix += 1
            else:
                neither += 1
        out["sectionIds"] = {"total": len(internal["section_ids"]), "exact": exact, "prefixOnly": prefix,
                             "neither": neither, "inScope": in_scope,
                             "outOfScope": len(internal["section_ids"]) - in_scope}
        return out
    finally:
        q.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wg", required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--skip-neo4j", action="store_true")
    ap.add_argument("--skip-qdrant", action="store_true")
    a = ap.parse_args()
    parsed = axis.tree_path("vectordb_parsed", doc_type="cr", wg=a.wg)
    chunks_path = parsed / f"{a.wg.lower()}_cr_chunks.json"
    stats_path = parsed / "parse_stats.json"
    rec = {"wg": a.wg,
           "chunksFile": str(chunks_path.relative_to(PROJECT_ROOT)),
           "chunksFileBytes": chunks_path.stat().st_size}
    h = hashlib.sha256()
    with open(chunks_path, "rb") as f:
        for blk in iter(lambda: f.read(1 << 22), b""):
            h.update(blk)
    rec["chunksFileSha256"] = h.hexdigest()
    rec["file"] = scan_chunks(chunks_path)
    internal = rec["file"].pop("_internal")
    rec["parseStats"] = parse_stats(stats_path, internal)
    if a.wg == "RAN2":
        bt = internal["body_tokens_by_tdoc"].get("R2-1817386")
        rec["file"]["R2-1817386_bodyTokens"] = bt
    if not a.skip_neo4j:
        rec["neo4j"] = neo4j_counts(a.wg, internal)
    if not a.skip_qdrant:
        rec["qdrant"] = qdrant_counts(a.wg, internal)
    out = a.out or axis.tree_path("logs", wg=a.wg, phase=8) / "direct_counts.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(out, rec)
    print(json.dumps(rec, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
