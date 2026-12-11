#!/usr/bin/env python3
"""파싱 품질 전수 감사 — 메인 직접 실행 (Agent 대체).

5 WG 를 병렬로 감사한다. 영역은 여섯 개(1 Coverage · 3 Property · 4 Duplicate · 6 Schema ·
7 Revision · 8 Encoding/Format)이고 쿼리는 19개다. 영역 번호 2 · 5 는 비어 있다.
Neo4j HTTP API 직접 호출.
`summary.json` 은 `coverage_rel_counts` · `property_meeting` · `revision_broken` 세 쿼리를
싣지 않는다. 그 결과는 `full_audit.json` 의 evidence 에만 있다. `duplicates` 의 수는 겹친
키의 개수이고, 쿼리가 `LIMIT 20` 이라 20 에서 멈춘다.
각 수치는 실측 명령 + 결과 증거 저장.
"""
from __future__ import annotations
import sys, json, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib import request as urlrequest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/common/common"))
import axis  # noqa: E402

# 자격증명은 공통 credentials 모듈에서 읽습니다.
# 각 감사 함수에 별도의 평문 기본값을 두지 않습니다.
_SCRIPTS_COMMON = axis.PROJECT_ROOT / "scripts/common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common.atomic_io import publish_text_set, write_text_atomic

#: 이 감사가 도는 TSG. **사유**: 감사 대상 Neo4j 인스턴스가 RAN 에만 배정돼 있다.
COVERED_TSGS = ("RAN",)
WGS = axis.wgs_in(COVERED_TSGS)
PORTS = axis.http_ports(COVERED_TSGS)

AUDIT_BASE = axis.PROJECT_ROOT / "logs/common/validation/parsing_audit"


def neo4j_query(wg: str, cypher: str, timeout: int = 60) -> dict:
    port = PORTS[wg]
    url = f"http://localhost:{port}/db/neo4j/tx/commit"
    body = json.dumps({"statements": [{"statement": cypher}]}).encode()
    req = urlrequest.Request(url, data=body, method="POST",
                             headers={"Authorization": credentials.neo4j_http_authorization(),
                                      "Content-Type": "application/json"})
    try:
        with urlrequest.urlopen(req, timeout=timeout) as resp:
            result = json.loads(resp.read())
            if not isinstance(result, dict):
                raise ValueError("Neo4j 응답은 객체여야 합니다")
            if result.get("errors"):
                return {"error": json.dumps(result["errors"], ensure_ascii=False)}
            rows(result)
            return result
    except Exception as e:
        return {"error": str(e)}


def rows(result: dict) -> list:
    """단일 statement 응답을 읽고 손상된 응답은 오류로 남기게 한다."""
    results = result.get("results") if isinstance(result, dict) else None
    if not isinstance(results, list) or len(results) != 1 or not isinstance(results[0], dict):
        raise ValueError("Neo4j 단일 statement 결과가 없거나 응답 형식이 잘못됐습니다")
    columns = results[0].get("columns")
    data = results[0].get("data")
    if not isinstance(columns, list) or not all(isinstance(column, str) for column in columns):
        raise ValueError("Neo4j columns 응답 형식 오류")
    if not isinstance(data, list) or any(
        not isinstance(item, dict) or not isinstance(item.get("row"), list)
        or len(item["row"]) != len(columns)
        for item in data
    ):
        raise ValueError("Neo4j row 응답 형식 오류")
    return [item["row"] for item in data]


# 영역별 쿼리 정의 (영역 번호 1 · 3 · 4 · 6 · 7 · 8, 쿼리 19개)
AUDIT_QUERIES = {
    # 1. Coverage
    "coverage_node_counts": "MATCH (n) RETURN labels(n)[0] AS lbl, count(*) AS cnt ORDER BY cnt DESC",
    "coverage_rel_counts":  "MATCH ()-[r]->() RETURN type(r) AS rel, count(*) AS cnt ORDER BY cnt DESC",

    # 3. Property Completeness
    "property_tdoc": """
        MATCH (t:Tdoc) RETURN
            count(t) AS total,
            sum(CASE WHEN t.title IS NULL OR t.title='' THEN 1 ELSE 0 END) AS null_title,
            sum(CASE WHEN t.abstract IS NULL OR t.abstract='' THEN 1 ELSE 0 END) AS null_abstract,
            sum(CASE WHEN t.type IS NULL OR t.type='' THEN 1 ELSE 0 END) AS null_type,
            sum(CASE WHEN t.status IS NULL OR t.status='' THEN 1 ELSE 0 END) AS null_status,
            sum(CASE WHEN t.reservationDate IS NULL THEN 1 ELSE 0 END) AS null_resdate
    """,
    "property_cr": """
        MATCH (c:CR) RETURN
            count(c) AS total,
            sum(CASE WHEN c.reasonForChange IS NULL OR c.reasonForChange='' THEN 1 ELSE 0 END) AS null_rfc,
            sum(CASE WHEN c.summaryOfChange IS NULL OR c.summaryOfChange='' THEN 1 ELSE 0 END) AS null_soc,
            sum(CASE WHEN c.clausesAffected IS NULL THEN 1 ELSE 0 END) AS null_clauses,
            sum(CASE WHEN c._createdBy IS NOT NULL THEN 1 ELSE 0 END) AS backfilled
    """,
    "property_resolution": """
        MATCH (r:Resolution) RETURN
            count(r) AS total,
            sum(CASE WHEN r.content IS NULL OR r.content='' THEN 1 ELSE 0 END) AS null_content,
            sum(CASE WHEN r.resolutionId IS NULL OR r.resolutionId='' THEN 1 ELSE 0 END) AS null_id
    """,
    "property_agendaitem": """
        MATCH (a:AgendaItem) RETURN
            count(a) AS total,
            sum(CASE WHEN a.agendaNumber IS NULL OR a.agendaNumber='' THEN 1 ELSE 0 END) AS null_agenda,
            sum(CASE WHEN a.meetingNumber IS NULL OR a.meetingNumber='' THEN 1 ELSE 0 END) AS null_meeting,
            sum(CASE WHEN a.agendaDescription IS NULL OR a.agendaDescription='' THEN 1 ELSE 0 END) AS null_desc,
            sum(CASE WHEN a._createdBy IS NOT NULL THEN 1 ELSE 0 END) AS backfilled
    """,
    "property_meeting": """
        MATCH (m:Meeting) RETURN
            count(m) AS total,
            sum(CASE WHEN m.meetingNumber IS NULL OR m.meetingNumber='' THEN 1 ELSE 0 END) AS null_mn,
            sum(CASE WHEN NOT EXISTS { MATCH (m)-[]-() } THEN 1 ELSE 0 END) AS stale_no_rels
    """,

    # 4. Duplicate
    "duplicate_tdoc": "MATCH (t:Tdoc) WITH t.tdocNumber AS tn, count(*) AS c WHERE c>1 RETURN tn, c ORDER BY c DESC LIMIT 20",
    "duplicate_cr":   "MATCH (c:CR) WITH c.tdocNumber AS tn, count(*) AS c2 WHERE c2>1 RETURN tn, c2 ORDER BY c2 DESC LIMIT 20",
    "duplicate_meeting": "MATCH (m:Meeting) WITH m.canonicalMeetingNumber AS mn, count(*) AS c WHERE c>1 RETURN mn, c ORDER BY c DESC LIMIT 20",
    "duplicate_agenda": """
        MATCH (a:AgendaItem)
        WITH a.agendaNumber AS an, a.meetingNumber AS mn, count(*) AS c
        WHERE c>1
        RETURN an, mn, c ORDER BY c DESC LIMIT 20
    """,

    # 6. Schema Compliance
    "schema_null_id_tdoc": "MATCH (t:Tdoc) WHERE t.tdocNumber IS NULL OR t.tdocNumber='' RETURN count(t) AS null_id",
    "schema_null_id_agenda": "MATCH (a:AgendaItem) WHERE a.id IS NULL OR a.id='' RETURN count(a) AS null_id",
    "schema_orphan_tdoc": "MATCH (t:Tdoc) WHERE NOT (t)-[:BELONGS_TO]->() RETURN count(t) AS orphan_no_agenda",

    # 7. Revision Chain Integrity
    "revision_cycles": """
        MATCH p=(t:Tdoc)-[:IS_REVISION_OF*1..5]->(t)
        RETURN count(p) AS cycles
    """,
    "revision_orphans": """
        MATCH (t:Tdoc)-[:IS_REVISION_OF]->(prev)
        WHERE NOT (prev:Tdoc) OR prev.tdocNumber IS NULL
        RETURN count(*) AS orphans
    """,
    "revision_broken": """
        MATCH (t:Tdoc)
        WHERE t.revisedTo IS NOT NULL AND NOT EXISTS((t)-[:REVISED_TO]->())
        RETURN count(t) AS broken_revisedto_prop
    """,

    # 8. Encoding/Format
    "format_date_bad": """
        MATCH (t:Tdoc) WHERE t.reservationDate IS NOT NULL
            AND NOT toString(t.reservationDate) =~ '^\\\\d{4}-\\\\d{2}-\\\\d{2}.*'
        RETURN count(t) AS bad_date_format
    """,
    "format_ctrl_chars": """
        MATCH (t:Tdoc) WHERE t.title =~ '.*[\\\\x00-\\\\x08\\\\x0B\\\\x0C\\\\x0E-\\\\x1F].*'
        RETURN count(t) AS ctrl_char_titles
    """,
}


def audit_wg(wg: str) -> dict:
    print(f"[{wg}] starting...", flush=True)
    result = {"wg": wg, "evidence": {}, "summary": {}}
    for name, cy in AUDIT_QUERIES.items():
        t0 = time.time()
        r = neo4j_query(wg, cy)
        elapsed = time.time() - t0
        if "error" in r:
            result["evidence"][name] = {"error": r["error"], "elapsed": round(elapsed, 2)}
        else:
            result["evidence"][name] = {
                "rows": rows(r),
                "columns": r["results"][0].get("columns", []) if r.get("results") else [],
                "elapsed": round(elapsed, 2),
            }
    print(f"[{wg}] done in {sum(v.get('elapsed',0) for v in result['evidence'].values()):.1f}s", flush=True)
    return result


def summarize(wg_result: dict) -> dict:
    """핵심 수치 요약."""
    ev = wg_result["evidence"]
    summary = {}

    # Node counts
    nc = ev.get("coverage_node_counts", {}).get("rows", [])
    summary["nodes"] = {row[0]: row[1] for row in nc} if nc else {}

    # Property Tdoc
    pt = ev.get("property_tdoc", {}).get("rows", [[]])
    if pt and pt[0]:
        total = pt[0][0]
        summary["tdoc"] = {
            "total": total,
            "null_title_pct": round(100*pt[0][1]/total, 2) if total else 0,
            "null_abstract_pct": round(100*pt[0][2]/total, 2) if total else 0,
            "null_type_pct": round(100*pt[0][3]/total, 2) if total else 0,
            "null_status_pct": round(100*pt[0][4]/total, 2) if total else 0,
            "null_resdate_pct": round(100*pt[0][5]/total, 2) if total else 0,
        }

    # Property CR
    pc = ev.get("property_cr", {}).get("rows", [[]])
    if pc and pc[0]:
        total = pc[0][0]
        summary["cr"] = {
            "total": total,
            "null_reasonForChange_pct": round(100*pc[0][1]/total, 2) if total else 0,
            "null_summaryOfChange_pct": round(100*pc[0][2]/total, 2) if total else 0,
            "null_clausesAffected_pct": round(100*pc[0][3]/total, 2) if total else 0,
            "backfilled": pc[0][4],
        }

    # Property Resolution
    pr = ev.get("property_resolution", {}).get("rows", [[]])
    if pr and pr[0]:
        total = pr[0][0]
        summary["resolution"] = {
            "total": total,
            "null_content_pct": round(100*pr[0][1]/total, 2) if total else 0,
            "null_id_pct": round(100*pr[0][2]/total, 2) if total else 0,
        }

    # AgendaItem
    pa = ev.get("property_agendaitem", {}).get("rows", [[]])
    if pa and pa[0]:
        total = pa[0][0]
        summary["agendaitem"] = {
            "total": total,
            "null_agenda_pct": round(100*pa[0][1]/total, 2) if total else 0,
            "null_meeting_pct": round(100*pa[0][2]/total, 2) if total else 0,
            "null_desc_pct": round(100*pa[0][3]/total, 2) if total else 0,
            "backfilled": pa[0][4],
        }

    # Duplicates
    summary["duplicates"] = {
        "tdoc": len(ev.get("duplicate_tdoc", {}).get("rows", [])),
        "cr": len(ev.get("duplicate_cr", {}).get("rows", [])),
        "meeting": len(ev.get("duplicate_meeting", {}).get("rows", [])),
        "agendaitem": len(ev.get("duplicate_agenda", {}).get("rows", [])),
    }

    # Schema
    summary["schema"] = {
        "null_id_tdoc": ev.get("schema_null_id_tdoc", {}).get("rows", [[0]])[0][0] if ev.get("schema_null_id_tdoc", {}).get("rows") else 0,
        "null_id_agenda": ev.get("schema_null_id_agenda", {}).get("rows", [[0]])[0][0] if ev.get("schema_null_id_agenda", {}).get("rows") else 0,
        "orphan_tdoc_no_agenda": ev.get("schema_orphan_tdoc", {}).get("rows", [[0]])[0][0] if ev.get("schema_orphan_tdoc", {}).get("rows") else 0,
    }

    # Revision
    summary["revision"] = {
        "cycles": ev.get("revision_cycles", {}).get("rows", [[0]])[0][0] if ev.get("revision_cycles", {}).get("rows") else 0,
        "orphans": ev.get("revision_orphans", {}).get("rows", [[0]])[0][0] if ev.get("revision_orphans", {}).get("rows") else 0,
    }

    # Format
    summary["format"] = {
        "bad_date_format": ev.get("format_date_bad", {}).get("rows", [[0]])[0][0] if ev.get("format_date_bad", {}).get("rows") else 0,
        "ctrl_chars_titles": ev.get("format_ctrl_chars", {}).get("rows", [[0]])[0][0] if ev.get("format_ctrl_chars", {}).get("rows") else 0,
    }

    return summary


def main():
    results = {}
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(audit_wg, wg): wg for wg in WGS}
        for f in as_completed(futs):
            wg = futs[f]
            results[wg] = f.result()
            results[wg]["summary"] = summarize(results[wg])
            # 오류 난 쿼리는 summarize 에서 0 으로 채워지므로, 그 0 이 실측값이 아님을 요약에 함께 적는다.
            failed = sorted(n for n, v in results[wg]["evidence"].items() if "error" in v)
            if failed:
                results[wg]["summary"]["query_errors"] = failed

    # 저장
    for wg in WGS:
        wg_dir = AUDIT_BASE / wg / "evidence_direct"
        wg_dir.mkdir(parents=True, exist_ok=True)
        # 같은 WG의 원문 근거와 요약은 함께 준비하고 교체 실패 시 함께 복원한다.
        publish_text_set([
            (wg_dir / "full_audit.json", json.dumps(results[wg], ensure_ascii=False, indent=2)),
            (wg_dir / "summary.json", json.dumps(results[wg]["summary"], ensure_ascii=False, indent=2)),
        ])

    # 통합 매트릭스
    combined = {wg: results[wg]["summary"] for wg in WGS}
    write_text_atomic(AUDIT_BASE / "combined_summary.json", json.dumps(combined, ensure_ascii=False, indent=2))

    # 콘솔 출력
    print("\n=== 감사 요약 매트릭스 ===")
    for wg in WGS:
        s = results[wg]["summary"]
        print(f"\n[{wg}]")
        print(f"  nodes: {s.get('nodes',{})}")
        if "tdoc" in s:
            print(f"  Tdoc: total={s['tdoc']['total']}, null_title={s['tdoc']['null_title_pct']}%, null_abstract={s['tdoc']['null_abstract_pct']}%")
        if "cr" in s:
            print(f"  CR: total={s['cr']['total']}, null_rfc={s['cr']['null_reasonForChange_pct']}%, null_clauses={s['cr']['null_clausesAffected_pct']}%, backfilled={s['cr']['backfilled']}")
        if "agendaitem" in s:
            print(f"  AgendaItem: total={s['agendaitem']['total']}, null_agenda={s['agendaitem']['null_agenda_pct']}%, null_meeting={s['agendaitem']['null_meeting_pct']}%, backfilled={s['agendaitem']['backfilled']}")
        print(f"  Duplicates: {s['duplicates']}")
        print(f"  Schema: {s['schema']}")
        print(f"  Revision: {s['revision']}")
        print(f"  Format: {s['format']}")

    # 쿼리 오류가 하나라도 있으면 결과 파일은 남기되 실패로 끝낸다. 0 으로 채워진 수치를 통과로 읽지 않게 한다.
    errors = {wg: results[wg]["summary"]["query_errors"] for wg in WGS if results[wg]["summary"].get("query_errors")}
    if errors:
        print("\n[FAIL] 쿼리 오류 — 해당 수치는 실측값이 아님")
        for wg, names in errors.items():
            print(f"  {wg}: {', '.join(names)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
