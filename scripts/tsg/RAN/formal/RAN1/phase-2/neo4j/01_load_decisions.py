#!/usr/bin/env python3
"""
Load Phase-2 Resolution data into Neo4j using direct Cypher.

Spec: Uses "Resolution" terminology per Section 4.1.

Creates nodes:
- Agreement, Conclusion, WorkingAssumption (with Resolution label)
- AgendaItem (Phase-1 에 없는 유효 의제만 backfill, `_createdBy='phase-2-backfill'`)

Creates relationships:
- RESOLUTION_BELONGS_TO (Resolution -> AgendaItem)
- MADE_AT (Resolution -> Meeting)
- REFERENCES (Resolution -> Tdoc)
"""

import json
import re
import uuid
from pathlib import Path
from neo4j import GraphDatabase
import os

import sys
# Neo4j 비밀번호는 common.credentials가 저장소 루트의 `.env`에서 읽는다.
# 적재기마다 별도의 비밀번호 기본값을 두지 않는다.
PROJECT_ROOT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))
from decision_disposition import (prepare_for_wg, load_dispositions,
    prepare_disposition_indexes, finalize_disposition_transaction, record_disposition_commit_failure)
from agenda_retention import guarded_cleanup, load_agenda_retention, sweep_unsupported_agendas
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common import service_endpoints as endpoints  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
from agenda_number import NUMBER as AGENDA_NUMBER, split_meeting_agenda as _split_meeting_agenda  # noqa: E402


# backfill 해도 되는 의제 번호: "8.4", "9.7.2", "11.4.6a" / "bis-UNKNOWN", "UNKNOWN", "" 는 아니다.
# 파서가 인식한 의제를 같은 기준으로 검사하도록 공용 번호 문법을 사용한다.
VALID_AGENDA_RE = re.compile(rf"^{AGENDA_NUMBER}$")


# Paths
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN1"

# Neo4j connection
NEO4J_URI = endpoints.neo4j_uri("RAN1")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()


from attachment_accounting import AttachAccounting as _AttachAccounting


_ATTACHMENT_RELATIONS = ("MADE_AT", "REFERENCES")
ATTACHMENTS = _AttachAccounting()
ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)


#: 관계 생성 함수가 공유하는 실행 ID. main을 호출할 때마다 새로 생성한다.
RUN = uuid.uuid4().hex

#: 이 적재기가 관리하는 (출발 라벨, 관계). 이번 실행에서 갱신하지 않은 관계를 정리한다.
OWNED_EDGES = (
    ("Resolution", "MADE_AT"),
    ("Resolution", "RESOLUTION_BELONGS_TO"),
    ("Resolution", "REFERENCES"),
)


def _input_graph(data, label):
    """빈 목록과 잘못된 JSON-LD 구조를 구분한다."""
    if not isinstance(data, dict) or not isinstance(data.get('@graph'), list):
        raise ValueError(f'{label}: @graph 목록이 필요합니다')
    graph = data['@graph']
    if any((not isinstance(row, dict) for row in graph)):
        raise ValueError(f'{label}: 각 항목은 객체여야 합니다')
    return graph

def _input_text(value, label, allow_none=False):
    if allow_none and value is None:
        return
    if not isinstance(value, str):
        raise ValueError(f'{label}: 문자열이 필요합니다')

def _input_refs(value, label, allow_none=False):
    if allow_none and value is None:
        return
    values = [value] if isinstance(value, str) else value
    if not isinstance(values, list) or any((not isinstance(v, str) for v in values)):
        raise ValueError(f'{label}: 문자열 또는 문자열 목록이 필요합니다')

def _input_property(value, label):
    """기존 nullable/scalar 속성을 보존하고 JSON 객체·중첩 목록을 거부한다."""
    scalar = (str, int, float, bool)
    if value is None or isinstance(value, scalar):
        return
    if isinstance(value, list) and all((isinstance(v, scalar) for v in value)):
        return
    raise ValueError(f'{label}: 스칼라 속성 또는 스칼라 목록이 필요합니다')

def _accept_inputs():
    """전체 의존 입력을 읽고 실제 소비 형식을 쓰기 전에 확인한다."""
    inputs = {name: load_jsonld(name) for name in ('resolutions_agreements.jsonld', 'resolutions_conclusions.jsonld', 'resolutions_working_assumptions.jsonld')}
    properties = ('content', 'contentWithEquations', 'hasConsensus', 'hasFFS',
                  'hasTBD', 'note', 'resolutionId', 'sequence', 'sessionContext')
    seen_ids = set()
    for (name, rows) in inputs.items():
        for row in rows:
            for field in properties:
                _input_property(row.get(field), field)
            rid = row.get('resolutionId')
            _input_text(rid, 'resolutionId')
            if not rid.strip() or rid in seen_ids:
                raise ValueError(f'{name}: resolutionId는 비어 있지 않은 고유 신원이어야 합니다: {rid!r}')
            seen_ids.add(rid)
            for key in ('resolutionBelongsTo',):
                if key in row:
                    _input_text(row[key], key)
            if 'madeAt' in row:
                _input_text(row['madeAt'], 'madeAt', allow_none=True)
            _input_refs(row.get('references', []), 'references')
    return inputs


def load_jsonld(filename: str) -> list[dict]:
    """Load instances from JSON-LD file."""
    path = INSTANCES_DIR / filename
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return _input_graph(data, filename)


def create_resolution_nodes(tx, resolutions: list[dict], resolution_type: str):
    """Create Resolution nodes (Agreement, Conclusion, or WorkingAssumption).

    Spec §3.1: content = [EQUATION] 마커 (검색용), contentWithEquations = $LaTeX$ (답변/렌더링용)
    Spec §8: WHERE=content, RETURN=contentWithEquations
    """
    query = f"""
    UNWIND $resolutions AS r
    MERGE (res:Resolution:{resolution_type} {{resolutionId: r.resolutionId}})
    SET res.content = r.content,
        res.contentWithEquations = r.contentWithEquations,
        res.sequence = r.sequence,
        res.hasFFS = COALESCE(r.hasFFS, false),
        res.hasTBD = COALESCE(r.hasTBD, false),
        res.sessionContext = r.sessionContext,
        res.note = r.note
    """

    if resolution_type == "Conclusion":
        query = f"""
        UNWIND $resolutions AS r
        MERGE (res:Resolution:{resolution_type} {{resolutionId: r.resolutionId}})
        SET res.content = r.content,
            res.contentWithEquations = r.contentWithEquations,
            res.sequence = r.sequence,
            res.hasConsensus = r.hasConsensus,
            res.sessionContext = r.sessionContext,
            res.note = r.note
        """

    tx.run(query, resolutions=resolutions)


def create_resolution_relationships(tx, resolutions: list[dict]):
    """Create relationships for resolutions."""
    # MADE_AT relationship (Resolution -> Meeting)
    # Phase-1이 생성한 Meeting.id와 JSON-LD의 madeAt을 그대로 대조한다.
    # 개최 형식을 나타내는 표기를 여기서 다시 정규화하면 MATCH 대상이 달라질 수 있다.
    ATTACHMENTS.run(tx, "MADE_AT", """
        UNWIND $resolutions AS r
        MATCH (res:Resolution {resolutionId: r.resolutionId})
        MATCH (m:Meeting {id: r.meetingId})
        MERGE (res)-[e:MADE_AT]->(m)
        SET e._run = $run
        RETURN count(*) AS n
    """, resolutions=[
        {"resolutionId": r["resolutionId"], "meetingId": r["madeAt"]}
        for r in resolutions if "madeAt" in r
    ], run=RUN)

    # RESOLUTION_BELONGS_TO relationship (Resolution -> AgendaItem)
    # 구조 결함 수정: Phase-1이 이미 AgendaItem을 복합키로 생성 → MATCH 재사용.
    # parent-child fallback 추가: Resolution.agenda가 AgendaItem보다
    # 상위(e.g. "8.13" vs 하위 "8.13.1/...") 인 경우 most-specific parent를 STARTS WITH 매칭.
    # 추가:
    #   - parent_fb: Resolution.agenda가 AgendaItem보다 하위인 reverse 케이스
    #   - missing_keys 반환 → main()에서 valid agenda만 backfill MERGE 후 re-match
    match_counts = {"exact": 0, "child_fb": 0, "parent_fb": 0, "miss": 0}
    missing_keys = []
    for r in resolutions:
        if "resolutionBelongsTo" not in r:
            continue

        agenda_ref = r["resolutionBelongsTo"]
        # Parse "tdoc:agenda/112-8.1" -> meeting=112, agenda=8.1
        meeting_num, agenda_item = _split_meeting_agenda(agenda_ref.replace("tdoc:agenda/", ""))
        if meeting_num is None:
            continue

        result = tx.run("""
            MATCH (res:Resolution {resolutionId: $resolutionId})
            // 1단계: exact match (agendaNumber + meetingNumber)
            OPTIONAL MATCH (ai_exact:AgendaItem {agendaNumber: $agendaItem, meetingNumber: $meetingNum})
            // 2단계: child_fb — AgendaItem이 Resolution.agenda 하위 (STARTS WITH "$agendaItem.")
            OPTIONAL MATCH (ai_child:AgendaItem {meetingNumber: $meetingNum})
            WHERE ai_exact IS NULL
              AND ai_child.agendaNumber STARTS WITH ($agendaItem + '.')
            WITH res, ai_exact, ai_child
            ORDER BY size(ai_child.agendaNumber) DESC, ai_child.agendaNumber
            WITH res, ai_exact, collect(ai_child) AS ai_children
            // 3단계: parent_fb — Resolution.agenda가 AgendaItem보다 하위 (reverse STARTS WITH)
            OPTIONAL MATCH (ai_parent:AgendaItem {meetingNumber: $meetingNum})
            WHERE ai_exact IS NULL AND size(ai_children) = 0
              AND $agendaItem STARTS WITH (ai_parent.agendaNumber + '.')
            WITH res, ai_exact, ai_children, ai_parent
            ORDER BY size(ai_parent.agendaNumber) DESC, ai_parent.agendaNumber
            WITH res, ai_exact, ai_children, collect(ai_parent) AS ai_parents
            WITH res,
                 CASE WHEN ai_exact IS NOT NULL THEN ai_exact
                      WHEN size(ai_children) > 0 THEN ai_children[0]
                      WHEN size(ai_parents) > 0 THEN ai_parents[0]
                      ELSE null
                 END AS ai,
                 CASE WHEN ai_exact IS NOT NULL THEN 'exact'
                      WHEN size(ai_children) > 0 THEN 'child_fb'
                      WHEN size(ai_parents) > 0 THEN 'parent_fb'
                      ELSE 'miss'
                 END AS match_type
            FOREACH (_ IN CASE WHEN ai IS NULL THEN [] ELSE [1] END |
                MERGE (res)-[rel:RESOLUTION_BELONGS_TO]->(ai)
                SET rel.matchType = match_type, rel._run = $run
            )
            RETURN match_type
        """, resolutionId=r["resolutionId"], agendaItem=agenda_item, meetingNum=meeting_num, run=RUN)
        record = result.single()
        if record:
            mt = record["match_type"]
            match_counts[mt] = match_counts.get(mt, 0) + 1
            if mt == "miss":
                missing_keys.append((r["resolutionId"], meeting_num, agenda_item))

    print(f"  [RESOLUTION_BELONGS_TO] exact={match_counts['exact']}  "
          f"child_fb={match_counts['child_fb']}  parent_fb={match_counts['parent_fb']}  "
          f"miss={match_counts['miss']}")
    if missing_keys:
        # 샘플 5건만 출력 (전체는 길어질 수 있음)
        print(f"  [WARN] AgendaItem MATCH 실패 {len(missing_keys)}건 "
              f"(Phase-1 AgendaItem 부재). 샘플 5건:")
        for rid, m, a in missing_keys[:5]:
            print(f"    - resolution={rid}, meeting={m}, agenda={a}")

    return missing_keys


def create_references_relationships(tx, resolutions: list[dict]):
    """Create REFERENCES relationships (Resolution -> Tdoc)."""
    for r in resolutions:
        refs = r.get("references", [])
        if isinstance(refs, str):
            refs = [refs]

        for ref in refs:
            tdoc_num = ref.replace("tdoc:", "")
            ATTACHMENTS.run(tx, "REFERENCES", """
                MATCH (res:Resolution {resolutionId: $resolutionId})
                MATCH (t:Tdoc {tdocNumber: $tdocNum})
                MERGE (res)-[e:REFERENCES]->(t)
                SET e._run = $run
                RETURN count(*) AS n
            """, resolutionId=r["resolutionId"], tdocNum=tdoc_num, run=RUN)


def create_indexes(tx):
    """Create indexes for Resolution nodes."""
    tx.run("CREATE INDEX IF NOT EXISTS FOR (r:Resolution) ON (r.resolutionId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (ai:AgendaItem) ON (ai.agendaNumber, ai.meetingNumber)")


def backfill_agenda_items_and_rematch(session, missing_keys: list, working_group: str) -> dict:
    """Phase-2 AgendaItem backfill.

    Resolution이 참조하는 (meeting, agenda)가 Phase-1 TDoc_List에 없으면
    AgendaItem 미존재 → miss. Resolution이 실재하면 AgendaItem도 실재해야 하므로
    의제 번호 문법이 유효한 경우에만 Phase-2에서 누락 노드를 생성한다.

    Args:
        missing_keys: [(resolution_id, meeting_num, agenda_item), ...]
        working_group: 'RAN1' | 'RAN2' | ... (Meeting.workingGroup 마킹용)

    Returns:
        {"valid_backfill": int, "invalid_miss": int, "rematched": int,
         "invalid_samples": list[tuple]}
    """
    if not missing_keys:
        return {"valid_backfill": 0, "invalid_miss": 0, "rematched": 0,
                "invalid_samples": []}

    valid = []
    invalid = []
    for rid, meeting, agenda in missing_keys:
        if VALID_AGENDA_RE.match(agenda or ""):
            valid.append((rid, meeting, agenda))
        else:
            invalid.append((rid, meeting, agenda))

    if not valid:
        print(f"  [backfill] valid=0 / invalid={len(invalid)} → backfill 대상 없음")
        return {"valid_backfill": 0, "invalid_miss": len(invalid), "rematched": 0,
                "invalid_samples": invalid[:5]}

    # unique (meeting, agenda) 집합
    unique_ai_keys = list({(m, a) for _, m, a in valid})

    # Step 1: AgendaItem MERGE (marker = 'phase-2-backfill')
    result = session.run("""
        UNWIND $batch AS entry
        MERGE (a:AgendaItem {agendaNumber: entry.agenda, meetingNumber: entry.meeting})
        ON CREATE SET a._createdBy = 'phase-2-backfill',
                      a.agendaDescription = null
        RETURN count(a) AS merged
    """, batch=[{"agenda": a, "meeting": m} for m, a in unique_ai_keys])
    merged = result.single()["merged"]

    # Step 2: RESOLUTION_BELONGS_TO re-match (backfilled만)
    result = session.run("""
        UNWIND $batch AS entry
        MATCH (res:Resolution {resolutionId: entry.rid})
        MATCH (a:AgendaItem {agendaNumber: entry.agenda, meetingNumber: entry.meeting})
        MERGE (res)-[rel:RESOLUTION_BELONGS_TO]->(a)
        SET rel.matchType = 'backfill', rel._run = $run
        RETURN count(rel) AS rematched
    """, batch=[{"rid": r, "agenda": a, "meeting": m} for r, m, a in valid], run=RUN)
    rematched = result.single()["rematched"]

    print(f"  [backfill] valid_agendas={len(valid)}  unique_AI={len(unique_ai_keys)}  "
          f"merged_nodes={merged}  rematched={rematched}")
    if invalid:
        print(f"  [backfill] invalid agenda로 miss 잔존: {len(invalid)}건 (샘플 5):")
        for rid, m, a in invalid[:5]:
            print(f"    - resolution={rid}, meeting={m}, agenda={a!r}")

    return {
        "valid_backfill": len(valid),
        "invalid_miss": len(invalid),
        "rematched": rematched,
        "invalid_samples": invalid[:5],
    }


def cleanup_stale_resolutions(session, resolution_type: str, jsonld_ids: set[str]) -> int:
    """JSON-LD에 없지만 Neo4j에 남아있는 stale Resolution 노드를 삭제.

    근본 원인 개선: MERGE는 삭제하지 않으므로, 파서 수정 후 JSON-LD가 줄어들면
    Neo4j에 stale 노드가 잔존함. 로드 전에 정리하여 SSoT(Single Source of Truth) 유지.
    """
    result = session.run(
        f"MATCH (n:{resolution_type}) RETURN n.resolutionId AS rid")
    neo4j_ids = {r["rid"] for r in result}

    stale = neo4j_ids - jsonld_ids
    if not stale:
        return 0

    session.run(
        f"MATCH (n:{resolution_type}) WHERE n.resolutionId IN $ids DETACH DELETE n",
        ids=list(stale))
    print(f"  [cleanup] {resolution_type}: {len(stale)}개 stale 노드 삭제 "
          f"(JSON-LD={len(jsonld_ids)}, Neo4j 기존={len(neo4j_ids)})")
    return len(stale)


def reclaim_stale_edges(session) -> dict[str, int]:
    """이 적재기가 관리하는 관계 중 이번 실행에서 갱신하지 않은 관계를 삭제한다.

    결정 신원은 의제와 순번으로 생성하므로 파서 결과가 달라지면 같은 신원에 다른
    결정 내용이 저장될 수 있다. MERGE만으로는 그 노드의 과거 관계가 제거되지 않는다.
    관계 생성 시 이번 RUN을 기록하고, 전체 JSON-LD 적재 후 RUN이 다른 관계를 정리한다.
    의제 대체 조회와 누락 노드 생성 규칙은 관계 생성 함수에서만 적용한다.
    이 적재기는 입력 JSON-LD 전체를 처리하므로 정리 범위도 전체 적재 결과를 기준으로 한다.
    """
    removed = {}
    for label, rel in OWNED_EDGES:
        removed[f"{label}-{rel}"] = session.run(f"""
            MATCH (:{label})-[r:{rel}]->()
            WHERE coalesce(r._run, '') <> $run
            DELETE r
            RETURN count(r) AS c
        """, run=RUN).single()["c"]
    print(f"  [reclaim] 이번 적재가 선언하지 않은 간선: {removed}")
    return removed


def sweep_orphan_backfill_agenda_items(session, agenda_source=None) -> int:
    """Sweep unsupported Phase-2 backfills while retaining canonical Phase-1 agendas."""
    swept = sweep_unsupported_agendas(session, PROJECT_ROOT, "RAN1", agenda_source)
    print(f"  [sweep] 원본 자료에 없는 고아 backfill AgendaItem: {swept}건 삭제")
    return swept


def main():
    global RUN, ATTACHMENTS
    RUN = uuid.uuid4().hex
    ATTACHMENTS = _AttachAccounting()
    ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)
    dispositions = prepare_for_wg("RAN1")
    inputs = _accept_inputs()
    agenda_source = load_agenda_retention(PROJECT_ROOT, "RAN1")
    """Main function to load all resolutions into Neo4j."""
    print("Connecting to Neo4j...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    try:
        with driver.session() as session:
            # §4.2: 적재 전 Resolution 수 스냅샷 (신규/갱신 구분용)
            result = session.run("""
                OPTIONAL MATCH (a:Agreement) WITH count(a) AS agr
                OPTIONAL MATCH (c:Conclusion) WITH agr, count(c) AS con
                OPTIONAL MATCH (w:WorkingAssumption)
                RETURN agr, con, count(w) AS wa
            """)
            snap = result.single()
            before_counts = {
                "Agreement": snap["agr"],
                "Conclusion": snap["con"],
                "WorkingAssumption": snap["wa"],
            }
            print(f"[Snapshot] 적재 전: Agreement={before_counts['Agreement']}, "
                  f"Conclusion={before_counts['Conclusion']}, "
                  f"WorkingAssumption={before_counts['WorkingAssumption']}")

            # Create indexes
            print("Creating indexes...")
            session.execute_write(create_indexes)
            prepare_disposition_indexes(session)

            # 입력 세대 교체는 마지막까지 성공한 경우에 한 번 커밋한다.
            with session.begin_transaction() as tx:
                # Load Agreements
                print("\nLoading Agreements...")
                agreements = inputs['resolutions_agreements.jsonld']
                print(f"  Loaded {len(agreements)} agreements from JSON-LD")

                # Stale 노드 정리 (근본 원인 개선: MERGE 잔존 방지)
                agr_ids = {a["resolutionId"] for a in agreements}
                cleanup_stale_resolutions(tx, "Agreement", agr_ids)

                # Batch insert agreements
                batch_size = 1000
                for i in range(0, len(agreements), batch_size):
                    batch = agreements[i:i+batch_size]
                    create_resolution_nodes(tx, batch, "Agreement")
                    print(f"  Created nodes: {i+len(batch)}/{len(agreements)}")

                # Create relationships
                print("  Creating relationships...")
                missing_agr = create_resolution_relationships(tx, agreements)
                backfill_agr = backfill_agenda_items_and_rematch(tx, missing_agr, "RAN1")
                create_references_relationships(tx, agreements)

                # Load Conclusions
                print("\nLoading Conclusions...")
                conclusions = inputs['resolutions_conclusions.jsonld']
                print(f"  Loaded {len(conclusions)} conclusions from JSON-LD")

                # Stale 노드 정리
                con_ids = {c["resolutionId"] for c in conclusions}
                cleanup_stale_resolutions(tx, "Conclusion", con_ids)

                for i in range(0, len(conclusions), batch_size):
                    batch = conclusions[i:i+batch_size]
                    create_resolution_nodes(tx, batch, "Conclusion")
                    print(f"  Created nodes: {i+len(batch)}/{len(conclusions)}")

                missing_con = create_resolution_relationships(tx, conclusions)
                backfill_con = backfill_agenda_items_and_rematch(tx, missing_con, "RAN1")
                create_references_relationships(tx, conclusions)

                # Load Working Assumptions
                print("\nLoading Working Assumptions...")
                was = inputs['resolutions_working_assumptions.jsonld']
                print(f"  Loaded {len(was)} working assumptions from JSON-LD")

                # Stale 노드 정리
                wa_ids = {w["resolutionId"] for w in was}
                cleanup_stale_resolutions(tx, "WorkingAssumption", wa_ids)

                for i in range(0, len(was), batch_size):
                    batch = was[i:i+batch_size]
                    create_resolution_nodes(tx, batch, "WorkingAssumption")
                    print(f"  Created nodes: {i+len(batch)}/{len(was)}")

                missing_wa = create_resolution_relationships(tx, was)
                backfill_wa = backfill_agenda_items_and_rematch(tx, missing_wa, "RAN1")
                create_references_relationships(tx, was)

                # Backfill 요약
                total_backfill = (backfill_agr["valid_backfill"] + backfill_con["valid_backfill"]
                                  + backfill_wa["valid_backfill"])
                total_invalid = (backfill_agr["invalid_miss"] + backfill_con["invalid_miss"]
                                 + backfill_wa["invalid_miss"])
                print(f"\n[Backfill 총계] valid_backfilled={total_backfill}  "
                      f"invalid_miss_remaining={total_invalid}")

                # 관계 회수·고아 정리도 이번 Resolution 세대와 함께 반영한다.
                guarded_cleanup(tx, PROJECT_ROOT, "RAN1",
                                reclaim_stale_edges, sweep_orphan_backfill_agenda_items,
                                source=agenda_source)

                # Summary
                result = tx.run("""
                    MATCH (r:Resolution)
                    RETURN labels(r) AS labels, count(*) AS count
                """)

                print("\n" + "="*60)
                print("SUMMARY")
                print("="*60)
                for record in result:
                    labels = [l for l in record["labels"] if l != "Resolution"]
                    print(f"  {labels[0] if labels else 'Resolution'}: {record['count']}")

                # Count relationships
                result = tx.run("""
                    MATCH ()-[r:MADE_AT]->() WHERE startNode(r):Resolution
                    RETURN 'MADE_AT' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:RESOLUTION_BELONGS_TO]->() RETURN 'RESOLUTION_BELONGS_TO' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:REFERENCES]->(:Tdoc) WHERE startNode(r):Resolution
                    RETURN 'REFERENCES' AS type, count(r) AS count
                """)

                print("\nRelationships:")
                for record in result:
                    print(f"  {record['type']}: {record['count']}")

                # §4.2: 적재 후 Resolution 수 — 신규/갱신 산출
                result = tx.run("""
                    OPTIONAL MATCH (a:Agreement) WITH count(a) AS agr
                    OPTIONAL MATCH (c:Conclusion) WITH agr, count(c) AS con
                    OPTIONAL MATCH (w:WorkingAssumption)
                    RETURN agr, con, count(w) AS wa
                """)
                snap_after = result.single()
                after_counts = {
                    "Agreement": snap_after["agr"],
                    "Conclusion": snap_after["con"],
                    "WorkingAssumption": snap_after["wa"],
                }
                disposition_stats = load_dispositions(session, dispositions, transaction=tx)
                try:
                    tx.commit()
                except Exception as error:
                    record_disposition_commit_failure(disposition_stats, error)
                    raise
            print("Decision dispositions:", finalize_disposition_transaction(session, disposition_stats))

    finally:
        driver.close()

    # §4.2: 신규/갱신 계산
    new_resolutions = sum(
        max(0, after_counts[k] - before_counts[k]) for k in after_counts
    )
    total_after = sum(after_counts.values())
    # 적재 전부터 있던 Resolution 수다. 이번 실행이 실제로 값을 바꾼 수가 아니다.
    # 키 이름 updated_resolutions 는 Phase-10 지표가 읽으므로 그대로 둔다.
    updated_resolutions = total_after - new_resolutions

    ATTACHMENTS.report()
    print("\nDone!")
    print(f"  New resolutions: {new_resolutions}")
    print(f"  Pre-existing resolutions (updated_resolutions): {updated_resolutions}")
    return {
        "agreements": len(agreements),
        "conclusions": len(conclusions),
        "working_assumptions": len(was),
        "new_resolutions": new_resolutions,
        "updated_resolutions": updated_resolutions,
    }


if __name__ == "__main__":
    import json as _json
    stats = main()
    # Phase-10 §4.2: 파이프라인 메트릭 수집용
    print("##METRICS##" + _json.dumps(stats))
