#!/usr/bin/env python3
"""
Load RAN3 Phase-2 Resolution + Table + Figure data into Neo4j.

Spec: tdoc_ontology_specs(Final_report).md

Phase-1 DB(bolt://localhost:7689)에 확장 적재.

Creates nodes:
- Agreement, Conclusion, WorkingAssumption (with Resolution label)
- Summary (Moderator 기반) — Tdoc 하위. RAN2에는 없음
- Table
- Figure
- AgendaItem (Phase-1 에 없는 유효 의제만 backfill, `_createdBy='phase-2-backfill'`)

Creates relationships:
- RESOLUTION_BELONGS_TO (Resolution -> AgendaItem), BELONGS_TO (Summary -> AgendaItem)
- MADE_AT (Resolution -> Meeting), PRESENTED_AT (Summary -> Meeting)
- REFERENCES (Resolution -> Tdoc)
- HAS_TABLE (Resolution -> Table)
- HAS_FIGURE (Resolution -> Figure)
- CONTAINED_IN (Table/Figure -> Meeting)
- MODERATED_BY (Summary -> Company)

RAN2 대비 추가:
- Summary 노드 + MODERATED_BY 관계 (Spec §4.5)

RAN1 대비 차이:
- contentWithEquations 제거
- Chart 노드 없음 (차트 추출기가 없어 차트는 그림 경로가 Figure 로 가진다)
- chairedBy 없음 (SessionNotes 제외)
- DB 포트: 7689 (RAN3 Phase-1)
"""

import importlib.util
import json
import re
import uuid
from pathlib import Path
from neo4j import GraphDatabase
import os

import sys
# 공통 credentials 모듈에서 저장소 루트 `.env`의 자격증명을 읽는다.
# 이 적재기에 별도의 평문 기본 비밀번호를 두지 않는다.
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
from ontology.jsonld_context import canonical_company_reference  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "common"))
from agenda_number import NUMBER as AGENDA_NUMBER, split_meeting_agenda as _split_meeting_agenda  # noqa: E402


# backfill 해도 되는 의제 번호: "8.4", "9.7.2", "11.4.6a" / "bis-UNKNOWN", "UNKNOWN", "" 는 아니다.
# 파서와 같은 공용 번호 문법으로 backfill 대상 의제인지 검사한다.
VALID_AGENDA_RE = re.compile(rf"^{AGENDA_NUMBER}$")


from attachment_accounting import AttachAccounting as _AttachAccounting


_ATTACHMENT_RELATIONS = ("CONTAINED_IN", "HAS_FIGURE", "HAS_TABLE", "MADE_AT", "PRESENTED_AT", "REFERENCES")
ATTACHMENTS = _AttachAccounting()
ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)


#: 관계 생성 함수가 공유하는 실행 ID. main을 호출할 때마다 새로 생성한다.
RUN = uuid.uuid4().hex

#: 이 적재기가 관리하는 (출발 라벨, 관계). 이전 실행의 관계는 reclaim_stale_edges에서 삭제한다.
OWNED_EDGES = (
    ("Resolution", "MADE_AT"),
    ("Resolution", "RESOLUTION_BELONGS_TO"),
    ("Resolution", "REFERENCES"),
    ("Resolution", "HAS_TABLE"),
    ("Table", "CONTAINED_IN"),
    ("Resolution", "HAS_FIGURE"),
    ("Figure", "CONTAINED_IN"),
    # Retain the historical edge names so reclamation removes their stale declarations.
    ("Summary", "MADE_AT"),
    ("Summary", "RESOLUTION_BELONGS_TO"),
    ("Summary", "PRESENTED_AT"),
    ("Summary", "BELONGS_TO"),
    ("Summary", "MODERATED_BY"),
)




# Paths
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN3"

# Neo4j connection — RAN3 Phase-1 DB
NEO4J_URI = endpoints.neo4j_uri("RAN3")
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
    inputs = {name: load_jsonld(name) for name in ('resolutions_agreements.jsonld', 'resolutions_conclusions.jsonld', 'resolutions_working_assumptions.jsonld', 'tables.jsonld', 'figures.jsonld', 'summaries.jsonld')}
    for (name, rows) in inputs.items():
        for row in rows:
            for field in {'resolutions_agreements.jsonld': ['content', 'hasFFS', 'hasTBD', 'note', 'resolutionId', 'sequence', 'sessionContext'], 'resolutions_conclusions.jsonld': ['content', 'hasConsensus', 'note', 'resolutionId', 'sequence', 'sessionContext'], 'resolutions_working_assumptions.jsonld': ['content', 'hasFFS', 'hasTBD', 'note', 'resolutionId', 'sequence', 'sessionContext'], 'tables.jsonld': ['caption', 'filePath', 'tableNumber'], 'figures.jsonld': ['caption', 'figureNumber', 'filePath'], 'summaries.jsonld': ['summaryType']}.get(name, ()):
                _input_property(row.get(field), field)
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
                    for key in ('hasTable', 'hasFigure'):
                        _input_refs(row.get(key, []), key)
            elif name == 'summaries.jsonld':
                _input_text(row.get('@id'), 'summary @id')
                if 'belongsTo' in row:
                    _input_text(row['belongsTo'], 'belongsTo')
                if 'moderatedBy' in row:
                    _input_refs(row['moderatedBy'], 'moderatedBy')
                if 'presentedAt' in row:
                    _input_text(row['presentedAt'], 'presentedAt', allow_none=True)
            else:
                key = {'tables.jsonld': 'tableId', 'figures.jsonld': 'figureId'}[name]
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

    Spec §3.1: content만 사용 (contentWithEquations 제거)
    """
    if resolution_type == "Conclusion":
        query = f"""
        UNWIND $resolutions AS r
        MERGE (res:Resolution:{resolution_type} {{resolutionId: r.resolutionId}})
        SET res.content = r.content,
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
    # JSON-LD format: madeAt = 'tdoc:meeting/RAN3_100' or 'tdoc:meeting/RAN3_114bis-e'
    # DB format: id = 'tdoc:meeting/RAN3_100' (Phase-1에서 생성한 Meeting.id)
    # Phase-1에서 생성한 Meeting.id로 조회하며, 대상이 없으면 미연결 건수로 기록한다.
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
            "meetingId": r["madeAt"],  # tdoc:meeting/RAN3_xxx (Phase-1 id 패턴과 동일)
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
        # Parse "tdoc:agenda/132-8.1" -> meetingNum=132, agenda=8.1
        # Parse "tdoc:agenda/121-bis-8.1" -> meetingNum=121-bis, agenda=8.1
        raw = agenda_ref.replace("tdoc:agenda/", "")
        meeting_num, agenda_item = _split_meeting_agenda(raw)
        if meeting_num is None:
            continue

        # UNKNOWN은 파서가 Agenda를 추출하지 못한 경우 — 관계 생성 스킵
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

    Spec §4.1: R3-\\d{6} 패턴 — Phase-1 Tdoc 인스턴스에 없으면 스킵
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
            tbl.filePath = t.filePath
    """, tables=[
        {
            "tableId": t["tableId"],
            "caption": t.get("caption"),
            "tableNumber": t.get("tableNumber"),
            "filePath": t.get("filePath", ""),
        }
        for t in tables
    ])


def create_table_relationships(tx, tables: list[dict]):
    """Create CONTAINED_IN relationships (Table -> Meeting)."""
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


def _figure_more_paths(figure: dict) -> list[str]:
    """같은 그림의 추가 파일 경로를 문자열 목록으로 확인한다."""
    paths = figure.get("moreFilePaths", [])
    if not isinstance(paths, list) or any(not isinstance(path, str) for path in paths):
        raise ValueError("moreFilePaths: 문자열 목록이 필요합니다")
    return paths


def create_figure_nodes(tx, figures: list[dict]):
    """Create Figure nodes: RAN1 Figure 와 같은 속성(caption · figureNumber · filePath)."""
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
            "filePath": f.get("filePath"),
            "moreFilePaths": _figure_more_paths(f),
        }
        for f in figures
    ])


def create_figure_relationships(tx, figures: list[dict]):
    """Create CONTAINED_IN relationships (Figure -> Meeting)."""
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
            fig_id = fig_uri.replace("tdoc:figure/", "")
            ATTACHMENTS.run(tx, "HAS_FIGURE", """
                MATCH (res:Resolution {resolutionId: $rid})
                MATCH (fig:Figure {figureId: $figId})
                MERGE (res)-[e:HAS_FIGURE]->(fig)
                SET e._run = $run
                RETURN count(*) AS n
            """, rid=rid, figId=fig_id, run=RUN)


def create_indexes(tx):
    """Create indexes for Resolution, Summary, Table, and Figure nodes."""
    tx.run("CREATE INDEX IF NOT EXISTS FOR (r:Resolution) ON (r.resolutionId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (s:Summary) ON (s.summaryId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (t:Table) ON (t.tableId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (f:Figure) ON (f.figureId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (ai:AgendaItem) ON (ai.agendaNumber)")


def create_summary_nodes(tx, summaries: list[dict]):
    """Create Summary nodes (Spec §4.5).

    Summary is Tdoc 하위 클래스 (Step 4 §4.2).
    summaryId is derived from @id (tdoc:summary/SUM-{m}-{a}-{s}).
    """
    tx.run("""
        UNWIND $summaries AS s
        MERGE (sum:Tdoc:Summary {summaryId: s.summaryId})
        SET sum.summaryType = s.summaryType
    """, summaries=[
        {
            "summaryId": s["@id"].replace("tdoc:summary/", ""),
            "summaryType": s.get("summaryType", "Moderator"),
        }
        for s in summaries
    ])


def _phase1_company_rule():
    """Phase-1 회사 정규화 모듈을 불러온다.

    Company 노드의 대표명을 정한 규칙은 phase-1/jsonld/01_company_normalization.py 한 곳이다.
    파일 이름이 숫자로 시작해 import 문으로는 부를 수 없어 경로로 불러온다.
    """
    path = Path(__file__).resolve().parents[2] / "phase-1" / "jsonld" / "01_company_normalization.py"
    spec = importlib.util.spec_from_file_location("ran3_phase1_company_normalization", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def create_summary_relationships(tx, summaries: list[dict]):
    """Create BELONGS_TO, PRESENTED_AT, MODERATED_BY for Summary."""
    # PRESENTED_AT: Summary -> Meeting
    # Phase-1에서 생성한 Meeting.id로 조회하며, 대상이 없으면 미연결 건수로 기록한다.
    ATTACHMENTS.run(tx, "PRESENTED_AT", """
        UNWIND $summaries AS s
        MATCH (sum:Summary {summaryId: s.summaryId})
        MATCH (m:Meeting {id: s.meetingId})
        MERGE (sum)-[e:PRESENTED_AT]->(m)
        SET e._run = $run
        RETURN count(*) AS n
    """, summaries=[
        {
            "summaryId": s["@id"].replace("tdoc:summary/", ""),
            "meetingId": s["presentedAt"],  # tdoc:meeting/RAN3_xxx (Phase-1 id 패턴과 동일)
        }
        for s in summaries if "presentedAt" in s
    ], run=RUN)

    # BELONGS_TO: Summary -> AgendaItem
    # parent-child fallback + reverse parent_fb + backfill (main에서)
    summary_match_counts = {"exact": 0, "child_fb": 0, "parent_fb": 0, "miss": 0}
    missing_summary_keys = []
    for s in summaries:
        if "belongsTo" not in s:
            continue
        agenda_ref = s["belongsTo"]
        raw = agenda_ref.replace("tdoc:agenda/", "")
        meeting_num, agenda_item = _split_meeting_agenda(raw)
        if meeting_num is None:
            continue
        if agenda_item == "UNKNOWN":
            continue
        summary_id = s["@id"].replace("tdoc:summary/", "")
        result = tx.run("""
            MATCH (sum:Summary {summaryId: $summaryId})
            OPTIONAL MATCH (ai_exact:AgendaItem {agendaNumber: $agendaItem, meetingNumber: $meetingNum})
            OPTIONAL MATCH (ai_child:AgendaItem {meetingNumber: $meetingNum})
            WHERE ai_exact IS NULL
              AND ai_child.agendaNumber STARTS WITH ($agendaItem + '.')
            WITH sum, ai_exact, ai_child
            ORDER BY size(ai_child.agendaNumber) DESC, ai_child.agendaNumber
            WITH sum, ai_exact, collect(ai_child) AS ai_children
            OPTIONAL MATCH (ai_parent:AgendaItem {meetingNumber: $meetingNum})
            WHERE ai_exact IS NULL AND size(ai_children) = 0
              AND $agendaItem STARTS WITH (ai_parent.agendaNumber + '.')
            WITH sum, ai_exact, ai_children, ai_parent
            ORDER BY size(ai_parent.agendaNumber) DESC, ai_parent.agendaNumber
            WITH sum, ai_exact, ai_children, collect(ai_parent) AS ai_parents
            WITH sum,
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
                MERGE (sum)-[rel:BELONGS_TO]->(ai)
                SET rel.matchType = match_type, rel._run = $run
            )
            RETURN match_type
        """, summaryId=summary_id, agendaItem=agenda_item, meetingNum=meeting_num, run=RUN)
        record = result.single()
        if record:
            mt = record["match_type"]
            summary_match_counts[mt] = summary_match_counts.get(mt, 0) + 1
            if mt == "miss":
                missing_summary_keys.append((summary_id, meeting_num, agenda_item))

    print(f"  [Summary→AgendaItem] exact={summary_match_counts['exact']}  "
          f"child_fb={summary_match_counts['child_fb']}  parent_fb={summary_match_counts['parent_fb']}  "
          f"miss={summary_match_counts['miss']}")
    if missing_summary_keys:
        print(f"  [WARN] Summary→AgendaItem MATCH 실패 {len(missing_summary_keys)}건. 샘플 5건:")
        for sid, m, a in missing_summary_keys[:5]:
            print(f"    - summary={sid}, meeting={m}, agenda={a}")


    # Company identity is owned by the declared Phase-1 catalog. Joint moderators
    # remain separate companies; the importer never invents a combined company.
    moderator_counts = {"matched": 0, "miss": 0, "ambiguous": 0, "no_summary": 0}
    for summary in summaries:
        references = summary.get("moderatedBy", [])
        references = [references] if isinstance(references, str) else references
        targets = []
        for reference in references:
            canonical = canonical_company_reference(reference, "RAN3", allow_joint=True)
            targets.extend(canonical if isinstance(canonical, list) else [canonical])
        for company_id in dict.fromkeys(targets):
            record = tx.run("""
                MATCH (sum:Summary {summaryId: $summaryId})
                OPTIONAL MATCH (c:Company {id: $companyId})
                WITH sum, collect(DISTINCT c) AS candidates
                FOREACH (target IN CASE WHEN size(candidates) = 1 THEN candidates ELSE [] END |
                    MERGE (sum)-[e:MODERATED_BY]->(target)
                    SET e._run = $run
                )
                RETURN size(candidates) AS candidates
            """, summaryId=summary["@id"].replace("tdoc:summary/", ""),
                companyId=company_id, run=RUN).single()
            status = ("no_summary" if record is None else
                      "matched" if record["candidates"] == 1 else
                      "miss" if record["candidates"] == 0 else "ambiguous")
            moderator_counts[status] += 1
    print(f"  [MODERATED_BY] {moderator_counts}")

    return missing_summary_keys


def backfill_agenda_items_and_rematch(
    session, missing_keys: list, source_label: str, source_id_field: str,
    working_group: str
) -> dict:
    """Phase-2 AgendaItem backfill.

    Resolution/Summary가 참조하는 (meeting, agenda)가 Phase-1 TDoc_List에 없으면
    AgendaItem 미존재 → miss. valid agenda 형식일 때만 backfill.

    Args:
        missing_keys: [(source_id, meeting_num, agenda_item), ...]
        source_label: 'Resolution' | 'Summary'
        source_id_field: 'resolutionId' | 'summaryId'
    """
    if not missing_keys:
        return {"valid_backfill": 0, "invalid_miss": 0, "rematched": 0,
                "invalid_samples": []}

    valid = []
    invalid = []
    for sid, meeting, agenda in missing_keys:
        if VALID_AGENDA_RE.match(agenda or ""):
            valid.append((sid, meeting, agenda))
        else:
            invalid.append((sid, meeting, agenda))

    if not valid:
        print(f"  [backfill {source_label}] valid=0 / invalid={len(invalid)} → backfill 대상 없음")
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

    relationship = "BELONGS_TO" if source_label == "Summary" else "RESOLUTION_BELONGS_TO"
    query = f"""
        UNWIND $batch AS entry
        MATCH (src:{source_label} {{{source_id_field}: entry.sid}})
        MATCH (a:AgendaItem {{agendaNumber: entry.agenda, meetingNumber: entry.meeting}})
        MERGE (src)-[rel:{relationship}]->(a)
        SET rel.matchType = 'backfill', rel._run = $run
        RETURN count(rel) AS rematched
    """
    result = session.run(
        query,
        batch=[{"sid": s, "agenda": a, "meeting": m} for s, m, a in valid],
        run=RUN,
    )
    rematched = result.single()["rematched"]

    print(f"  [backfill {source_label}] valid_agendas={len(valid)}  "
          f"unique_AI={len(unique_ai_keys)}  merged_nodes={merged}  rematched={rematched}")
    if invalid:
        print(f"  [backfill {source_label}] invalid agenda로 miss 잔존: {len(invalid)}건 (샘플 5):")
        for sid, m, a in invalid[:5]:
            print(f"    - {source_id_field}={sid}, meeting={m}, agenda={a!r}")

    return {
        "valid_backfill": len(valid),
        "invalid_miss": len(invalid),
        "rematched": rematched,
        "invalid_samples": invalid[:5],
    }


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


def reclaim_stale_edges(session) -> dict[str, int]:
    """전체 JSON-LD를 적재한 뒤 이번 실행에서 생성·확인하지 않은 관계를 삭제한다.

    결정 ID는 의제와 순번으로 구성하므로 파싱 결과가 바뀌면 같은 ID에 다른 내용이
    저장될 수 있다. MERGE는 기존 관계를 삭제하지 않으므로 노드의 내용만 바꾸면
    이전 결정의 참조 관계가 남을 수 있다.

    관계를 MERGE할 때마다 `_run`에 현재 실행 ID를 기록하고, 적재가 끝나면
    OWNED_EDGES에 정의된 관계 중 `_run`이 다른 관계만 삭제한다. 의제 선택과
    backfill 조건은 관계 생성 함수에서 적용하며 여기서 다시 계산하지 않는다.
    이 적재기는 JSON-LD 전체를 입력으로 사용하므로 삭제 기준도 전체 입력이다.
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
    swept = sweep_unsupported_agendas(session, PROJECT_ROOT, "RAN3", agenda_source)
    print(f"  [sweep] 원본 자료에 없는 고아 backfill AgendaItem: {swept}건 삭제")
    return swept


def main():
    global RUN, ATTACHMENTS
    RUN = uuid.uuid4().hex
    ATTACHMENTS = _AttachAccounting()
    ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)
    dispositions = prepare_for_wg("RAN3")
    inputs = _accept_inputs()
    agenda_source = load_agenda_retention(PROJECT_ROOT, "RAN3")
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
                    create_resolution_nodes(tx, batch, "Agreement")
                print(f"  Nodes created: {len(agreements)}")

                print("  Creating relationships...")
                missing_agr = create_resolution_relationships(tx, agreements)
                backfill_agr = backfill_agenda_items_and_rematch(
                    tx, missing_agr, "Resolution", "resolutionId", "RAN3")
                create_references_relationships(tx, agreements)

                # Load Conclusions
                print("\nLoading Conclusions...")
                conclusions = inputs['resolutions_conclusions.jsonld']
                print(f"  JSON-LD: {len(conclusions)}")
                con_ids = {c["resolutionId"] for c in conclusions}
                cleanup_stale_nodes(tx, "Conclusion", "resolutionId", con_ids)

                for i in range(0, len(conclusions), batch_size):
                    batch = conclusions[i:i+batch_size]
                    create_resolution_nodes(tx, batch, "Conclusion")
                print(f"  Nodes created: {len(conclusions)}")

                missing_con = create_resolution_relationships(tx, conclusions)
                backfill_con = backfill_agenda_items_and_rematch(
                    tx, missing_con, "Resolution", "resolutionId", "RAN3")
                create_references_relationships(tx, conclusions)

                # Load Working Assumptions
                print("\nLoading Working Assumptions...")
                was = inputs['resolutions_working_assumptions.jsonld']
                print(f"  JSON-LD: {len(was)}")
                wa_ids = {w["resolutionId"] for w in was}
                cleanup_stale_nodes(tx, "WorkingAssumption", "resolutionId", wa_ids)

                for i in range(0, len(was), batch_size):
                    batch = was[i:i+batch_size]
                    create_resolution_nodes(tx, batch, "WorkingAssumption")
                print(f"  Nodes created: {len(was)}")

                missing_wa = create_resolution_relationships(tx, was)
                backfill_wa = backfill_agenda_items_and_rematch(
                    tx, missing_wa, "Resolution", "resolutionId", "RAN3")
                create_references_relationships(tx, was)

                # Load Tables
                print("\nLoading Tables...")
                tables = inputs['tables.jsonld']
                print(f"  JSON-LD: {len(tables)}")
                tbl_ids = {t["tableId"] for t in tables}
                cleanup_stale_nodes(tx, "Table", "tableId", tbl_ids)

                create_table_nodes(tx, tables)
                print(f"  Nodes created: {len(tables)}")

                print("  Creating Table relationships...")
                create_table_relationships(tx, tables)

                # Create HAS_TABLE from Resolution data
                all_resolutions = agreements + conclusions + was
                create_has_table_relationships(tx, all_resolutions)

                # Load Figures
                print("\nLoading Figures...")
                figures = inputs['figures.jsonld']
                print(f"  JSON-LD: {len(figures)}")
                cleanup_stale_nodes(tx, "Figure", "figureId", {f["figureId"] for f in figures})
                create_figure_nodes(tx, figures)
                print(f"  Nodes created: {len(figures)}")
                create_figure_relationships(tx, figures)
                create_has_figure_relationships(tx, all_resolutions)

                # Load Summaries (Moderator) — Spec §4.5
                print("\nLoading Summaries (Moderator)...")
                summaries = inputs['summaries.jsonld']
                print(f"  JSON-LD: {len(summaries)}")
                sum_ids = {s["@id"].replace("tdoc:summary/", "") for s in summaries}
                cleanup_stale_nodes(tx, "Summary", "summaryId", sum_ids)

                create_summary_nodes(tx, summaries)
                print(f"  Nodes created: {len(summaries)}")

                print("  Creating Summary relationships...")
                missing_sum = create_summary_relationships(tx, summaries)
                backfill_sum = backfill_agenda_items_and_rematch(
                    tx, missing_sum, "Summary", "summaryId", "RAN3")

                # Backfill 총계
                total_backfill = (backfill_agr["valid_backfill"] + backfill_con["valid_backfill"]
                                  + backfill_wa["valid_backfill"] + backfill_sum["valid_backfill"])
                total_invalid = (backfill_agr["invalid_miss"] + backfill_con["invalid_miss"]
                                 + backfill_wa["invalid_miss"] + backfill_sum["invalid_miss"])
                print(f"\n[Backfill 총계] valid_backfilled={total_backfill}  "
                      f"invalid_miss_remaining={total_invalid}")

                # 모든 적재·cleanup 뒤 원본 근거가 없는 Phase-2 backfill 의제를 정리한다.
                # 노드 교체·이전 관계 삭제·backfill 정리를 같은 트랜잭션에서 수행해 중간 실패 시 이전 그래프를 보존한다.
                (lambda tx: guarded_cleanup(tx, PROJECT_ROOT, "RAN3",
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

                result = tx.run("MATCH (s:Summary) RETURN count(s) AS cnt")
                print(f"  Summary: {result.single()['cnt']}")

                result = tx.run("MATCH (t:Table) RETURN count(t) AS cnt")
                print(f"  Table: {result.single()['cnt']}")

                result = tx.run("MATCH (f:Figure) RETURN count(f) AS cnt")
                print(f"  Figure: {result.single()['cnt']}")

                # Count relationships
                result = tx.run("""
                    MATCH ()-[r:MADE_AT]->() WHERE startNode(r):Resolution
                    RETURN 'MADE_AT (Resolution)' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:PRESENTED_AT]->() WHERE startNode(r):Summary
                    RETURN 'PRESENTED_AT (Summary)' AS type, count(r) AS count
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
                    MATCH ()-[r:CONTAINED_IN]->() WHERE startNode(r):Figure
                    RETURN 'Figure CONTAINED_IN' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:HAS_FIGURE]->() RETURN 'HAS_FIGURE' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:MODERATED_BY]->() RETURN 'MODERATED_BY' AS type, count(r) AS count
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
