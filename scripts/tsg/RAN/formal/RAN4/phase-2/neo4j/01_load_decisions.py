#!/usr/bin/env python3
"""
Load RAN4 Phase-2 Resolution + Table data into Neo4j.

Spec: docs/tsg/RAN/formal/RAN4/phase-2/design-spec/tdoc_ontology_specs(Final_report).md

Phase-1 DB(bolt://localhost:7690)에 확장 적재.

Creates nodes:
- Agreement, Conclusion, WorkingAssumption (with Resolution label)
- Table, Figure, Chart
- AgendaItem (Phase-1 에 없는 유효 의제만 backfill, `_createdBy='phase-2-backfill'`)

Creates relationships:
- RESOLUTION_BELONGS_TO (Resolution -> AgendaItem)
- MADE_AT (Resolution -> Meeting)
- REFERENCES (Resolution -> Tdoc)
- HAS_TABLE (Resolution -> Table)
- HAS_FIGURE (Resolution -> Figure), HAS_CHART (Resolution -> Chart) — 결정 본문 블록 범위 안에 놓인 객체
  (`report-parser/01_parse_all._embedded_in_decision`)
- CONTAINED_IN (Table/Figure/Chart -> Meeting)

Table.equations(표 셀 수식의 LaTeX 목록, 수식이 있는 표에만 있다)는 RAN1 `03_load_embedded.py` 처럼 노드 속성으로 싣는다.
주의: 이 속성을 빼면 JSON-LD 와 그래프의 표 수식 수가 갈라지는데 노드·간선 수 검증은 이를 못 본다.
표 수식은 JSON-LD tables 의 equations 수와 그래프 `Table.equations` 수를 맞대어 확인한다.

RAN3 대비 차이:
- Summary 없음 (Moderator 0건) → Summary 노드/MODERATED_BY 관계 없음
- Figure/Chart 노드 추가
- DB 포트: 7690 (RAN4 Phase-1)
"""

import json
import re
import uuid
from pathlib import Path
from neo4j import GraphDatabase
import os

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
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
# 문법은 파서와 같은 공용 정의를 쓴다 — 두 벌이면 파서가 읽은 의제를 여기서 버린다.
VALID_AGENDA_RE = re.compile(rf"^{AGENDA_NUMBER}$")


from attachment_accounting import AttachAccounting as _AttachAccounting


_ATTACHMENT_RELATIONS = ("CONTAINED_IN", "HAS_CHART", "HAS_FIGURE", "HAS_TABLE", "MADE_AT", "REFERENCES")
ATTACHMENTS = _AttachAccounting()
ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)


#: 관계 생성 함수가 공유하는 실행 ID. main을 호출할 때마다 새로 생성한다.
RUN = uuid.uuid4().hex

#: 이 적재기만 쓰는 (출발 라벨, 관계). reclaim_stale_edges 가 표식이 다른 간선을 걷는다.
OWNED_EDGES = (
    ("Resolution", "MADE_AT"),
    ("Resolution", "RESOLUTION_BELONGS_TO"),
    ("Resolution", "REFERENCES"),
    ("Resolution", "HAS_TABLE"),
    ("Resolution", "HAS_FIGURE"),
    ("Resolution", "HAS_CHART"),
    ("Table", "CONTAINED_IN"),
    ("Figure", "CONTAINED_IN"),
    ("Chart", "CONTAINED_IN"),
)


# Paths
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN4"

# Neo4j connection — RAN4 Phase-1 DB
NEO4J_URI = endpoints.neo4j_uri("RAN4")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()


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
    inputs = {name: load_jsonld(name) for name in ('resolutions_agreements.jsonld', 'resolutions_conclusions.jsonld', 'resolutions_working_assumptions.jsonld', 'tables.jsonld', 'figures.jsonld', 'charts.jsonld')}
    for (name, rows) in inputs.items():
        for row in rows:
            for field in {'resolutions_agreements.jsonld': ['content', 'contentWithEquations', 'hasConsensus', 'hasFFS', 'hasTBD', 'note', 'resolutionId', 'sequence', 'sessionContext'], 'resolutions_conclusions.jsonld': ['content', 'contentWithEquations', 'hasConsensus', 'hasFFS', 'hasTBD', 'note', 'resolutionId', 'sequence', 'sessionContext'], 'resolutions_working_assumptions.jsonld': ['content', 'contentWithEquations', 'hasConsensus', 'hasFFS', 'hasTBD', 'note', 'resolutionId', 'sequence', 'sessionContext'], 'tables.jsonld': ['caption', 'filePath', 'tableNumber'], 'figures.jsonld': ['caption', 'figureNumber', 'filePath'], 'charts.jsonld': ['caption', 'chartNumber', 'filePath']}.get(name, ()):
                _input_property(row.get(field), field)
            if name == 'tables.jsonld':
                _input_refs(row.get('equations'), 'equations', allow_none=True)
            if name == 'figures.jsonld':
                _figure_more_paths(row)
            if name.startswith('resolutions_'):
                rid = row.get('resolutionId')
                _input_text(row.get('resolutionId'), 'resolutionId')
                for key in ('resolutionBelongsTo',):
                    if key in row:
                        _input_text(row[key], key)
                if 'madeAt' in row:
                    _input_text(row['madeAt'], 'madeAt', allow_none=True)
                _input_refs(row.get('references', []), 'references')
                if rid:
                    for key in ('hasFigure', 'hasTable', 'hasChart'):
                        _input_refs(row.get(key, []), key)
            else:
                key = {'tables.jsonld': 'tableId', 'figures.jsonld': 'figureId', 'charts.jsonld': 'chartId'}[name]
                _input_text(row.get(key), key)
                if 'containedIn' in row:
                    _input_text(row['containedIn'], 'containedIn', allow_none=True)
    return inputs


def load_jsonld(filename: str) -> list[dict]:
    """Load instances from JSON-LD file."""
    path = INSTANCES_DIR / filename
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return _input_graph(data, filename)


def create_resolution_nodes(tx, resolutions: list[dict], resolution_type: str):
    """Create Resolution nodes (Agreement, Conclusion, or WorkingAssumption).

    content = [EQUATION] 마커 (검색용, phase-2 README 'RAN4 에서 정한 설계'), contentWithEquations = $LaTeX$ (답변/렌더링용, Spec Step 5 §3.1)
    조회 시 WHERE=content, RETURN=contentWithEquations
    RAN4 OMML 580건 실측 → contentWithEquations 속성 적재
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
    else:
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
    tx.run(query, resolutions=resolutions)


def create_resolution_relationships(tx, resolutions: list[dict]):
    """Create MADE_AT and RESOLUTION_BELONGS_TO relationships."""
    # MADE_AT: Resolution -> Meeting
    # JSON-LD format: madeAt = 'tdoc:meeting/RAN4_100' or 'tdoc:meeting/RAN4_101bis-e'
    # DB format: id = 'tdoc:meeting/RAN4_100' (Phase-1 이 지은 Meeting.id)
    # 조회 키는 Phase-1 이 지은 Meeting.id — 여기서 미팅을 만들지 않는다(못 찾으면 미스로 남는다).
    ATTACHMENTS.run(tx, "MADE_AT", """
        UNWIND $resolutions AS r
        MATCH (res:Resolution {resolutionId: r.resolutionId})
        MATCH (m:Meeting {id: r.meetingId})
        MERGE (res)-[e:MADE_AT]->(m)
        SET e._run = $run
        RETURN count(*) AS n
    """, resolutions=[
        {
            "resolutionId": r["resolutionId"],
            "meetingId": r["madeAt"],  # tdoc:meeting/RAN4_xxx (Phase-1 id 패턴과 동일)
        }
        for r in resolutions if "madeAt" in r
    ], run=RUN)

    # RESOLUTION_BELONGS_TO: Resolution -> AgendaItem
    # parent-child fallback + reverse parent_fb + main에서 backfill 재매칭
    match_counts = {"exact": 0, "child_fb": 0, "parent_fb": 0, "miss": 0}
    missing_keys = []
    for r in resolutions:
        if "resolutionBelongsTo" not in r:
            continue

        agenda_ref = r["resolutionBelongsTo"]
        raw = agenda_ref.replace("tdoc:agenda/", "")
        meeting_num, agenda_item = _split_meeting_agenda(raw)
        if meeting_num is None:
            continue

        if agenda_item == "UNKNOWN":
            continue

        result = tx.run("""
            MATCH (res:Resolution {resolutionId: $resolutionId})
            OPTIONAL MATCH (ai_exact:AgendaItem {agendaNumber: $agendaItem, meetingNumber: $meetingNum})
            OPTIONAL MATCH (ai_child:AgendaItem {meetingNumber: $meetingNum})
            WHERE ai_exact IS NULL
              AND ai_child.agendaNumber STARTS WITH ($agendaItem + '.')
            WITH res, ai_exact, ai_child
            ORDER BY size(ai_child.agendaNumber) DESC, ai_child.agendaNumber
            WITH res, ai_exact, collect(ai_child) AS ai_children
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

    print(f"  [Resolution→AgendaItem] exact={match_counts['exact']}  "
          f"child_fb={match_counts['child_fb']}  parent_fb={match_counts['parent_fb']}  "
          f"miss={match_counts['miss']}")
    if missing_keys:
        print(f"  [WARN] Resolution→AgendaItem MATCH 실패 {len(missing_keys)}건. 샘플 5건:")
        for rid, m, a in missing_keys[:5]:
            print(f"    - resolution={rid}, meeting={m}, agenda={a}")

    return missing_keys


def create_references_relationships(tx, resolutions: list[dict]):
    """Create REFERENCES relationships (Resolution -> Tdoc).

    Spec §4.1: R4-\\d{7} 패턴 — Phase-1 Tdoc 인스턴스에 없으면 스킵
    """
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


def create_table_nodes(tx, tables: list[dict]):
    """Create Table nodes."""
    tx.run("""
        UNWIND $tables AS t
        MERGE (tbl:Table {tableId: t.tableId})
        SET tbl.caption = t.caption,
            tbl.tableNumber = t.tableNumber,
            tbl.filePath = t.filePath,
            tbl.equations = t.equations
    """, tables=[
        {
            "tableId": t["tableId"],
            "caption": t.get("caption"),
            "tableNumber": t.get("tableNumber"),
            "filePath": t.get("filePath", ""),
            "equations": t.get("equations"),
        }
        for t in tables
    ])


def create_table_relationships(tx, tables: list[dict]):
    """Create CONTAINED_IN relationships (Table -> Meeting).

    회의는 Phase-1 이 지은 Meeting.id 로 MATCH 만 한다(회의 노드를 만들지 않는다).
    """
    for t in tables:
        if "containedIn" not in t:
            continue
        ATTACHMENTS.run(tx, "CONTAINED_IN", """
            MATCH (tbl:Table {tableId: $tableId})
            MATCH (m:Meeting {id: $meetingId})
            MERGE (tbl)-[e:CONTAINED_IN]->(m)
            SET e._run = $run
            RETURN count(*) AS n
        """, tableId=t["tableId"], meetingId=t["containedIn"], run=RUN)


def create_has_table_relationships(tx, resolutions: list[dict]):
    """Create HAS_TABLE relationships from Resolution JSON-LD."""
    for r in resolutions:
        rid = r.get("resolutionId")
        if not rid:
            continue
        has_tbl = r.get("hasTable", [])
        if isinstance(has_tbl, str):
            has_tbl = [has_tbl]
        for tbl_uri in has_tbl:
            tbl_id = tbl_uri.replace("tdoc:table/", "")
            ATTACHMENTS.run(tx, "HAS_TABLE", """
                MATCH (res:Resolution {resolutionId: $rid})
                MATCH (tbl:Table {tableId: $tblId})
                MERGE (res)-[e:HAS_TABLE]->(tbl)
                SET e._run = $run
                RETURN count(*) AS n
            """, rid=rid, tblId=tbl_id, run=RUN)


def create_has_figure_relationships(tx, resolutions: list[dict]):
    """Create HAS_FIGURE relationships from Resolution JSON-LD."""
    for r in resolutions:
        rid = r.get("resolutionId")
        if not rid:
            continue
        has_fig = r.get("hasFigure", [])
        if isinstance(has_fig, str):
            has_fig = [has_fig]
        for fig_uri in has_fig:
            ATTACHMENTS.run(tx, "HAS_FIGURE", """
                MATCH (res:Resolution {resolutionId: $rid})
                MATCH (fig:Figure {figureId: $figId})
                MERGE (res)-[e:HAS_FIGURE]->(fig)
                SET e._run = $run
                RETURN count(*) AS n
            """, rid=rid, figId=fig_uri.replace("tdoc:figure/", ""), run=RUN)


def create_has_chart_relationships(tx, resolutions: list[dict]):
    """Create HAS_CHART relationships from Resolution JSON-LD."""
    for r in resolutions:
        rid = r.get("resolutionId")
        if not rid:
            continue
        has_cht = r.get("hasChart", [])
        if isinstance(has_cht, str):
            has_cht = [has_cht]
        for cht_uri in has_cht:
            ATTACHMENTS.run(tx, "HAS_CHART", """
                MATCH (res:Resolution {resolutionId: $rid})
                MATCH (cht:Chart {chartId: $chtId})
                MERGE (res)-[e:HAS_CHART]->(cht)
                SET e._run = $run
                RETURN count(*) AS n
            """, rid=rid, chtId=cht_uri.replace("tdoc:chart/", ""), run=RUN)


def _figure_more_paths(figure: dict) -> list[str]:
    """같은 그림의 추가 파일 경로를 문자열 목록으로 확인한다."""
    paths = figure.get("moreFilePaths", [])
    if not isinstance(paths, list) or any(not isinstance(path, str) for path in paths):
        raise ValueError("moreFilePaths: 문자열 목록이 필요합니다")
    return paths


def create_figure_nodes(tx, figures: list[dict]):
    """Create Figure nodes."""
    tx.run("""
        UNWIND $figures AS f
        MERGE (fig:Figure {figureId: f.figureId})
        SET fig.caption = f.caption,
            fig.figureNumber = f.figureNumber,
            fig.filePath = f.filePath,
            fig.moreFilePaths = f.moreFilePaths
    """, figures=[
        {
            "figureId": f["figureId"],
            "caption": f.get("caption"),
            "figureNumber": f.get("figureNumber"),
            "filePath": f.get("filePath", ""),
            "moreFilePaths": _figure_more_paths(f),
        }
        for f in figures
    ])


def create_figure_relationships(tx, figures: list[dict]):
    """Create CONTAINED_IN relationships (Figure -> Meeting).

    회의는 Phase-1 이 지은 Meeting.id 로 MATCH 만 한다(회의 노드를 만들지 않는다).
    """
    for f in figures:
        if "containedIn" not in f:
            continue
        ATTACHMENTS.run(tx, "CONTAINED_IN", """
            MATCH (fig:Figure {figureId: $figureId})
            MATCH (m:Meeting {id: $meetingId})
            MERGE (fig)-[e:CONTAINED_IN]->(m)
            SET e._run = $run
            RETURN count(*) AS n
        """, figureId=f["figureId"], meetingId=f["containedIn"], run=RUN)


def create_chart_nodes(tx, charts: list[dict]):
    """Create Chart nodes."""
    tx.run("""
        UNWIND $charts AS c
        MERGE (cht:Chart {chartId: c.chartId})
        SET cht.caption = c.caption,
            cht.chartNumber = c.chartNumber,
            cht.filePath = c.filePath
    """, charts=[
        {
            "chartId": c["chartId"],
            "caption": c.get("caption"),
            "chartNumber": c.get("chartNumber"),
            "filePath": c.get("filePath", ""),
        }
        for c in charts
    ])


def create_chart_relationships(tx, charts: list[dict]):
    """Create CONTAINED_IN relationships (Chart -> Meeting).

    회의는 Phase-1 이 지은 Meeting.id 로 MATCH 만 한다(회의 노드를 만들지 않는다).
    """
    for c in charts:
        if "containedIn" not in c:
            continue
        ATTACHMENTS.run(tx, "CONTAINED_IN", """
            MATCH (cht:Chart {chartId: $chartId})
            MATCH (m:Meeting {id: $meetingId})
            MERGE (cht)-[e:CONTAINED_IN]->(m)
            SET e._run = $run
            RETURN count(*) AS n
        """, chartId=c["chartId"], meetingId=c["containedIn"], run=RUN)


def create_indexes(tx):
    """Create indexes for Resolution and Table/Figure/Chart nodes."""
    tx.run("CREATE INDEX IF NOT EXISTS FOR (r:Resolution) ON (r.resolutionId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (t:Table) ON (t.tableId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (f:Figure) ON (f.figureId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (c:Chart) ON (c.chartId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (ai:AgendaItem) ON (ai.agendaNumber)")


def cleanup_stale_nodes(session, label: str, id_field: str, jsonld_ids: set[str]) -> int:
    """Clean up stale nodes not in JSON-LD."""
    result = session.run(f"MATCH (n:{label}) RETURN n.{id_field} AS nid")
    neo4j_ids = {r["nid"] for r in result}
    stale = neo4j_ids - jsonld_ids
    if not stale:
        return 0
    session.run(
        f"MATCH (n:{label}) WHERE n.{id_field} IN $ids DETACH DELETE n",
        ids=list(stale),
    )
    print(f"  [cleanup] {label}: {len(stale)} stale nodes deleted")
    return len(stale)


def backfill_agenda_items_and_rematch(session, missing_keys: list, working_group: str) -> dict:
    """Phase-2 AgendaItem backfill. Valid agenda만 MERGE + re-match."""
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

    unique_ai_keys = list({(m, a) for _, m, a in valid})

    result = session.run("""
        UNWIND $batch AS entry
        MERGE (a:AgendaItem {agendaNumber: entry.agenda, meetingNumber: entry.meeting})
        ON CREATE SET a._createdBy = 'phase-2-backfill',
                      a.agendaDescription = null
        RETURN count(a) AS merged
    """, batch=[{"agenda": a, "meeting": m} for m, a in unique_ai_keys])
    merged = result.single()["merged"]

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


def reclaim_stale_edges(session) -> dict[str, int]:
    """현재 JSON-LD 전체가 선언하지 않은, 이 적재기 소유의 관계를 삭제한다.

    결정 ID는 의제와 순번으로 정한다. 재파싱으로 순번에 대응하는 결정이 바뀌면
    같은 ID의 노드를 갱신해도 이전 관계가 남을 수 있다. 관계 생성 함수에서
    기록한 실행 ID와 비교해 이번에 다시 생성한 관계만 유지한다.
    의제 대체 매칭과 보완 생성 규칙은 기존 관계 생성 함수를 그대로 따른다.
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
    swept = sweep_unsupported_agendas(session, PROJECT_ROOT, "RAN4", agenda_source)
    print(f"  [sweep] 원본 자료에 없는 고아 backfill AgendaItem: {swept}건 삭제")
    return swept


def main():
    global RUN, ATTACHMENTS
    RUN = uuid.uuid4().hex
    ATTACHMENTS = _AttachAccounting()
    ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)
    dispositions = prepare_for_wg("RAN4")
    inputs = _accept_inputs()
    agenda_source = load_agenda_retention(PROJECT_ROOT, "RAN4")
    print(f"Connecting to Neo4j at {NEO4J_URI}...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    try:
        with driver.session() as session:
            # Snapshot before
            result = session.run("""
                OPTIONAL MATCH (a:Agreement) WITH count(a) AS agr
                OPTIONAL MATCH (c:Conclusion) WITH agr, count(c) AS con
                OPTIONAL MATCH (w:WorkingAssumption) WITH agr, con, count(w) AS wa
                OPTIONAL MATCH (t:Table) RETURN agr, con, wa, count(t) AS tbl
            """)
            snap = result.single()
            print(f"[Before] Agreement={snap['agr']}, Conclusion={snap['con']}, "
                  f"WA={snap['wa']}, Table={snap['tbl']}")

            # Create indexes
            print("\nCreating indexes...")
            session.execute_write(create_indexes)
            prepare_disposition_indexes(session)

            # 데이터 교체와 관계 회수는 모두 성공한 뒤 한 번에 확정한다.
            with session.begin_transaction() as tx:
                # Load Agreements
                print("\nLoading Agreements...")
                agreements = inputs['resolutions_agreements.jsonld']
                print(f"  JSON-LD: {len(agreements)}")
                agr_ids = {a["resolutionId"] for a in agreements}
                cleanup_stale_nodes(tx, "Agreement", "resolutionId", agr_ids)

                batch_size = 500
                for i in range(0, len(agreements), batch_size):
                    batch = agreements[i:i+batch_size]
                    (create_resolution_nodes)(tx, batch, "Agreement")
                print(f"  Nodes created: {len(agreements)}")

                print("  Creating relationships...")
                missing_agr = (create_resolution_relationships)(tx, agreements)
                backfill_agr = backfill_agenda_items_and_rematch(tx, missing_agr, "RAN4")
                (create_references_relationships)(tx, agreements)

                # Load Conclusions
                print("\nLoading Conclusions...")
                conclusions = inputs['resolutions_conclusions.jsonld']
                print(f"  JSON-LD: {len(conclusions)}")
                con_ids = {c["resolutionId"] for c in conclusions}
                cleanup_stale_nodes(tx, "Conclusion", "resolutionId", con_ids)

                for i in range(0, len(conclusions), batch_size):
                    batch = conclusions[i:i+batch_size]
                    (create_resolution_nodes)(tx, batch, "Conclusion")
                print(f"  Nodes created: {len(conclusions)}")

                missing_con = (create_resolution_relationships)(tx, conclusions)
                backfill_con = backfill_agenda_items_and_rematch(tx, missing_con, "RAN4")
                (create_references_relationships)(tx, conclusions)

                # Load Working Assumptions
                print("\nLoading Working Assumptions...")
                was = inputs['resolutions_working_assumptions.jsonld']
                print(f"  JSON-LD: {len(was)}")
                wa_ids = {w["resolutionId"] for w in was}
                cleanup_stale_nodes(tx, "WorkingAssumption", "resolutionId", wa_ids)

                for i in range(0, len(was), batch_size):
                    batch = was[i:i+batch_size]
                    (create_resolution_nodes)(tx, batch, "WorkingAssumption")
                print(f"  Nodes created: {len(was)}")

                missing_wa = (create_resolution_relationships)(tx, was)
                backfill_wa = backfill_agenda_items_and_rematch(tx, missing_wa, "RAN4")
                (create_references_relationships)(tx, was)

                total_backfill = (backfill_agr["valid_backfill"] + backfill_con["valid_backfill"]
                                  + backfill_wa["valid_backfill"])
                total_invalid = (backfill_agr["invalid_miss"] + backfill_con["invalid_miss"]
                                 + backfill_wa["invalid_miss"])
                print(f"\n[Backfill 총계] valid_backfilled={total_backfill}  "
                      f"invalid_miss_remaining={total_invalid}")

                # Load Tables
                print("\nLoading Tables...")
                tables = inputs['tables.jsonld']
                print(f"  JSON-LD: {len(tables)}")
                tbl_ids = {t["tableId"] for t in tables}
                cleanup_stale_nodes(tx, "Table", "tableId", tbl_ids)

                (create_table_nodes)(tx, tables)
                print(f"  Nodes created: {len(tables)}")

                print("  Creating Table relationships...")
                (create_table_relationships)(tx, tables)

                # Create HAS_TABLE from Resolution data
                all_resolutions = agreements + conclusions + was
                (create_has_table_relationships)(tx, all_resolutions)

                # Load Figures
                print("\nLoading Figures...")
                figures = inputs['figures.jsonld']
                print(f"  JSON-LD: {len(figures)}")
                fig_ids = {f["figureId"] for f in figures}
                cleanup_stale_nodes(tx, "Figure", "figureId", fig_ids)

                if figures:
                    (create_figure_nodes)(tx, figures)
                    print(f"  Nodes created: {len(figures)}")
                    print("  Creating Figure relationships...")
                    (create_figure_relationships)(tx, figures)
                    (create_has_figure_relationships)(tx, all_resolutions)

                # Load Charts
                print("\nLoading Charts...")
                charts = inputs['charts.jsonld']
                print(f"  JSON-LD: {len(charts)}")
                cht_ids = {c["chartId"] for c in charts}
                cleanup_stale_nodes(tx, "Chart", "chartId", cht_ids)

                if charts:
                    (create_chart_nodes)(tx, charts)
                    print(f"  Nodes created: {len(charts)}")
                    print("  Creating Chart relationships...")
                    (create_chart_relationships)(tx, charts)
                    (create_has_chart_relationships)(tx, all_resolutions)

                # RAN4: Summary 없음 (Moderator 0건)

                # 관계 적재와 오래된 관계·고아 의제 삭제를 같은 트랜잭션으로 확정한다.
                # 완료 전 예외나 중단이 발생하면 이번 트랜잭션을 취소한다.
                # 이 명시적 트랜잭션에는 execute_write의 자동 재시도가 적용되지 않는다.
                (lambda tx: guarded_cleanup(tx, PROJECT_ROOT, "RAN4",
                                               reclaim_stale_edges, sweep_orphan_backfill_agenda_items,
                                               source=agenda_source))(tx)

                # Summary
                result = tx.run("""
                    MATCH (r:Resolution)
                    RETURN labels(r) AS labels, count(*) AS count
                """)

                print("\n" + "="*60)
                print("SUMMARY — Nodes")
                print("="*60)
                for record in result:
                    labels = [l for l in record["labels"] if l != "Resolution"]
                    print(f"  {labels[0] if labels else 'Resolution'}: {record['count']}")

                result = tx.run("MATCH (t:Table) RETURN count(t) AS cnt")
                print(f"  Table: {result.single()['cnt']}")
                result = tx.run("MATCH (f:Figure) RETURN count(f) AS cnt")
                print(f"  Figure: {result.single()['cnt']}")
                result = tx.run("MATCH (c:Chart) RETURN count(c) AS cnt")
                print(f"  Chart: {result.single()['cnt']}")

                # Count relationships
                result = tx.run("""
                    MATCH ()-[r:MADE_AT]->() WHERE startNode(r):Resolution
                    RETURN 'MADE_AT' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:RESOLUTION_BELONGS_TO]->() RETURN 'RESOLUTION_BELONGS_TO' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:REFERENCES]->(:Tdoc) WHERE startNode(r):Resolution
                    RETURN 'REFERENCES' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:CONTAINED_IN]->() WHERE startNode(r):Table
                    RETURN 'Table CONTAINED_IN' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:HAS_TABLE]->() RETURN 'HAS_TABLE' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:HAS_FIGURE]->() RETURN 'HAS_FIGURE' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:HAS_CHART]->() RETURN 'HAS_CHART' AS type, count(r) AS count
                """)

                print("\nRelationships:")
                for record in result:
                    print(f"  {record['type']}: {record['count']}")
                disposition_stats = load_dispositions(session, dispositions, transaction=tx)

                try:
                    tx.commit()
                except Exception as error:
                    record_disposition_commit_failure(disposition_stats, error)
                    raise
            print("Decision dispositions:", finalize_disposition_transaction(session, disposition_stats))

    finally:
        driver.close()

    ATTACHMENTS.report()
    print("\nDone!")


if __name__ == "__main__":
    main()
