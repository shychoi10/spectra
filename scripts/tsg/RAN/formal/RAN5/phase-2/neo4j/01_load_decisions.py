#!/usr/bin/env python3
"""
Load RAN5 Phase-2 Resolution + Table + Figure + Discussion data into Neo4j.

Spec: docs/tsg/RAN/formal/RAN5/phase-2/design-spec/tdoc_ontology_specs(Final_report).md

Phase-1 DB(bolt://localhost:7691)에 확장 적재.

Creates nodes:
- Conclusion (with Resolution label) — Agreement/WA 없음
- Table
- Figure
- AgendaItem (Phase-1 에 없는 유효 의제만 backfill, `_createdBy='phase-2-backfill'`)

Creates relationships:
- RESOLUTION_BELONGS_TO (Resolution -> AgendaItem)
- MADE_AT (Resolution -> Meeting)
- REFERENCES (Resolution -> Tdoc)
- ABOUT_TDOC (Conclusion -> Tdoc, 결론이 놓인 Tdoc 항목)
- HAS_TABLE (Resolution -> Table)
- HAS_FIGURE (Resolution -> Figure)
- CONTAINED_IN (Table/Figure -> Meeting)

Updates properties:
- Tdoc.discussionText (RAN5 고유)

RAN4 대비 차이:
- Conclusion만 (Agreement/WA 없음)
- hasFFS/hasTBD/hasConsensus 모두 Conclusion에 통합
- discussionText Tdoc 속성 추가 (RAN5 고유)
- DB 포트: 7691 (RAN5 Phase-1)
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
# 문법은 파서와 같은 공용 정의를 쓴다: 두 벌이면 파서가 읽은 의제를 여기서 버린다.
VALID_AGENDA_RE = re.compile(rf"^{AGENDA_NUMBER}$")


from attachment_accounting import AttachAccounting as _AttachAccounting


_ATTACHMENT_RELATIONS = ("ABOUT_TDOC", "CONTAINED_IN", "HAS_FIGURE", "HAS_TABLE", "MADE_AT", "REFERENCES")
ATTACHMENTS = _AttachAccounting()
ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)


#: 관계 생성 함수가 공유하는 실행 ID. main을 호출할 때마다 새로 생성한다.
RUN = uuid.uuid4().hex

#: 이 적재기만 쓰는 (출발 라벨, 관계). reclaim_stale_edges 가 표식이 다른 간선을 걷는다.
OWNED_EDGES = (
    ("Resolution", "MADE_AT"),
    ("Resolution", "RESOLUTION_BELONGS_TO"),
    ("Resolution", "REFERENCES"),
    ("Resolution", "ABOUT_TDOC"),
    ("Resolution", "HAS_TABLE"),
    ("Table", "CONTAINED_IN"),
    ("Resolution", "HAS_FIGURE"),
    ("Figure", "CONTAINED_IN"),
)


def _normalize_canonical_meeting(canonical: str) -> str:
    """Phase-1 generate_meetings()의 canonical 정규화와 동일 (Phase-1 Spec Step 7 §6.1 · Phase-2 Spec Step 5 §3.1 정규화 일관성 주: -e/_Electronic suffix 처리).

    Phase-1 `scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/02_reference_classes.py`의 canonical 생성 로직과
    동일 결과 보장. NULL id Meeting 재발 방지.

    RAN5 특성: e-meeting 폴더가 `_Electronic` suffix 사용하나, canonical 자체에는
    `-e`/`_e` suffix가 없을 수 있음. 안전을 위해 `-e`/`_e` 제거 로직 동일 적용.
    """
    if canonical.endswith('-e') or canonical.endswith('_e'):
        return canonical[:-2]
    return canonical


# Paths
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN5"

# Neo4j connection — RAN5 Phase-1 DB
NEO4J_URI = endpoints.neo4j_uri("RAN5")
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
    inputs = {name: load_jsonld(name) for name in ('resolutions_conclusions.jsonld', 'discussions.jsonld', 'tables.jsonld', 'figures.jsonld')}
    for (name, rows) in inputs.items():
        for row in rows:
            for field in {'resolutions_conclusions.jsonld': ['content', 'hasConsensus', 'hasFFS', 'hasTBD', 'note', 'resolutionId', 'sequence', 'sessionContext'], 'tables.jsonld': ['caption', 'filePath', 'tableNumber'], 'figures.jsonld': ['caption', 'figureNumber', 'filePath']}.get(name, ()):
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
                    _input_text(row['madeAt'], 'madeAt')
                _input_refs(row.get('references', []), 'references')
                if row.get('aboutTdoc'):
                    _input_text(row['aboutTdoc'], 'aboutTdoc')
                if rid:
                    for key in ('hasTable', 'hasFigure'):
                        _input_refs(row.get(key, []), key)
            elif name == 'discussions.jsonld':
                _input_text(row.get('@id'), 'discussion @id')
                if 'discussionText' not in row:
                    raise ValueError('discussionText 속성이 필요합니다')
                _input_property(row['discussionText'], 'discussionText')
            else:
                key = 'figureId' if name == 'figures.jsonld' else 'tableId'
                _input_text(row.get(key), key)
                if 'containedIn' in row:
                    _input_text(row['containedIn'], 'containedIn')
    return inputs


def load_jsonld(filename: str) -> list[dict]:
    """Load instances from JSON-LD file."""
    path = INSTANCES_DIR / filename
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return _input_graph(data, filename)


def create_conclusion_nodes(tx, conclusions: list[dict]):
    """Create Conclusion nodes (with Resolution label).

    Spec Step 5 §3.2: hasFFS/hasTBD/hasConsensus 모두 Conclusion에 통합
    """
    tx.run("""
        UNWIND $conclusions AS r
        MERGE (res:Resolution:Conclusion {resolutionId: r.resolutionId})
        SET res.content = r.content,
            res.sequence = r.sequence,
            res.hasConsensus = r.hasConsensus,
            res.hasFFS = COALESCE(r.hasFFS, false),
            res.hasTBD = COALESCE(r.hasTBD, false),
            res.sessionContext = r.sessionContext,
            res.note = r.note
    """, conclusions=conclusions)


def create_resolution_relationships(tx, resolutions: list[dict]):
    """Create MADE_AT and RESOLUTION_BELONGS_TO relationships."""
    # MADE_AT: Resolution -> Meeting
    # JSON-LD format: madeAt = 'tdoc:meeting/RAN5_100' or 'tdoc:meeting/RAN5_101bis-e'
    # DB format: canonicalMeetingNumber = 'RAN5#100' (Phase-1 정규화: -e/_e 제거)
    # 조회 키는 정규화 canonical — 여기서 미팅을 만들지 않는다. RAN5 는 생성 코드 표기가
    # 갈라져 있어(phase-1 `RAN5_86-e` · phase-2 `RAN5_86`) id 로는 견줄 수 없다.
    ATTACHMENTS.run(tx, "MADE_AT", """
        UNWIND $resolutions AS r
        MATCH (res:Resolution {resolutionId: r.resolutionId})
        MATCH (m:Meeting {canonicalMeetingNumber: r.normalizedCanonical})
        MERGE (res)-[e:MADE_AT]->(m)
        SET e._run = $run
        RETURN count(*) AS n
    """, resolutions=[
        {
            "resolutionId": r["resolutionId"],
            "originalCanonical": r["madeAt"].replace("tdoc:meeting/", "").replace("_", "#"),
            "normalizedCanonical": _normalize_canonical_meeting(r["madeAt"].replace("tdoc:meeting/", "").replace("_", "#")),
            "meetingId": r["madeAt"],  # tdoc:meeting/RAN5_xxx (Phase-1 id 패턴과 동일)
            "meetingNumInt": ''.join(c for c in r["madeAt"].replace("tdoc:meeting/", "").split("_")[-1] if c.isdigit()) or "0",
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

    Spec Step 7 §4.1: R5-\\d{6} 패턴: Phase-1 Tdoc 인스턴스에 없으면 스킵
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


def create_about_tdoc_relationships(tx, resolutions: list[dict]):
    """Create ABOUT_TDOC relationships (Conclusion -> 그 결론이 놓인 Tdoc 항목).

    본문 속 번호를 잇는 REFERENCES 와 따로 둔다. Phase-1 Tdoc 인스턴스에 없으면 스킵(짝 없음으로 센다).
    """
    for r in resolutions:
        about = r.get("aboutTdoc")
        if not about:
            continue
        ATTACHMENTS.run(tx, "ABOUT_TDOC", """
            MATCH (res:Resolution {resolutionId: $resolutionId})
            MATCH (t:Tdoc {tdocNumber: $tdocNum})
            MERGE (res)-[e:ABOUT_TDOC]->(t)
            SET e._run = $run
            RETURN count(*) AS n
        """, resolutionId=r["resolutionId"], tdocNum=about.replace("tdoc:", ""), run=RUN)


def update_discussion_text(tx, discussions: list[dict]):
    """Update Tdoc.discussionText property (RAN5 고유).

    Spec Step 7 §4.3: 50자 초과 텍스트만 저장.
    """
    for d in discussions:
        tdoc_num = d["@id"].replace("tdoc:", "")
        tx.run("""
            MATCH (t:Tdoc {tdocNumber: $tdocNum})
            SET t.discussionText = $text
        """, tdocNum=tdoc_num, text=d["discussionText"])


def remove_stale_discussion_text(session, tdoc_nums: set[str]) -> int:
    """이번 JSON-LD 에 논의 글이 없는 TDoc 의 `discussionText` 를 지운다.

    `update_discussion_text` 는 덮어쓰기만 하므로, 파서가 더는 논의 글로 읽지 않는 TDoc 의 값은
    앞 파싱의 글을 그대로 갖는다. 앞 파싱은 `Decision:` 줄까지 논의 글에 넣어, 논의 칸이 비어 있는
    TDoc 도 처분 문장 하나로 50자를 넘겨 실렸다. 이 속성을 쓰는 것은 이 적재기뿐이라 JSON-LD 가
    전체 선언이다.
    """
    return session.run("""
        MATCH (t:Tdoc) WHERE t.discussionText IS NOT NULL AND NOT t.tdocNumber IN $nums
        REMOVE t.discussionText
        RETURN count(t) AS c
    """, nums=list(tdoc_nums)).single()["c"]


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
        original_canonical = t["containedIn"].replace("tdoc:meeting/", "").replace("_", "#")
        normalized_canonical = _normalize_canonical_meeting(original_canonical)
        num_int = ''.join(c for c in original_canonical.split("#")[-1] if c.isdigit()) if "#" in original_canonical else "0"
        ATTACHMENTS.run(tx, "CONTAINED_IN", """
            MATCH (tbl:Table {tableId: $tableId})
            MATCH (m:Meeting {canonicalMeetingNumber: $normalizedCanonical})
            MERGE (tbl)-[e:CONTAINED_IN]->(m)
            SET e._run = $run
            RETURN count(*) AS n
        """, tableId=t["tableId"], normalizedCanonical=normalized_canonical,
             originalCanonical=original_canonical, meetingId=t["containedIn"], numInt=num_int, run=RUN)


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
    """Create CONTAINED_IN relationships (Figure -> Meeting): 회의 맞춤은 표와 같은 canonical 정규화다."""
    for f in figures:
        if "containedIn" not in f:
            continue
        original_canonical = f["containedIn"].replace("tdoc:meeting/", "").replace("_", "#")
        normalized_canonical = _normalize_canonical_meeting(original_canonical)
        ATTACHMENTS.run(tx, "CONTAINED_IN", """
            MATCH (fig:Figure {figureId: $figureId})
            MATCH (m:Meeting {canonicalMeetingNumber: $normalizedCanonical})
            MERGE (fig)-[e:CONTAINED_IN]->(m)
            SET e._run = $run
            RETURN count(*) AS n
        """, figureId=f["figureId"], normalizedCanonical=normalized_canonical, run=RUN)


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
    """Create indexes for Resolution, Table and Figure nodes."""
    tx.run("CREATE INDEX IF NOT EXISTS FOR (r:Resolution) ON (r.resolutionId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (t:Table) ON (t.tableId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (f:Figure) ON (f.figureId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (ai:AgendaItem) ON (ai.agendaNumber)")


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
    """이번 적재가 다시 선언하지 않은 간선을 걷는다.

    MERGE 는 더하기만 한다. 결정 신원(`AGR-112-7.2-001`)은 의제와 순번으로 짓기 때문에
    파서가 결정을 하나 더 읽거나 덜 읽으면 뒤따르는 순번의 신원이 다른 결정으로 넘어간다.
    그 신원의 노드는 새 내용으로 덮이지만 옛 결정이 가리키던 간선은 곁에 남아, 그래프가
    그 결정이 읽지도 않은 문서를 참조한다고 답한다. 노드 정리는 사라진 신원만 보므로
    이것을 못 본다.

    그래서 MERGE 마다 이번 실행의 표식을 찍고, 모두 붙인 뒤 표식이 다른 간선을 지운다.
    무엇을 붙일지의 규칙(의제 fallback · backfill)을 여기서 다시 쓰지 않는다: 규칙이
    두 벌이면 둘이 어긋나는 자리에서 옳은 간선이 지워진다. 이 적재기는 인자 없이
    JSON-LD 전체를 싣으므로 한 번의 실행이 선언 전체다.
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
    swept = sweep_unsupported_agendas(session, PROJECT_ROOT, "RAN5", agenda_source)
    print(f"  [sweep] 원본 자료에 없는 고아 backfill AgendaItem: {swept}건 삭제")
    return swept


def main():
    global RUN, ATTACHMENTS
    RUN = uuid.uuid4().hex
    ATTACHMENTS = _AttachAccounting()
    ATTACHMENTS.expect(*_ATTACHMENT_RELATIONS)
    dispositions = prepare_for_wg("RAN5")
    inputs = _accept_inputs()
    agenda_source = load_agenda_retention(PROJECT_ROOT, "RAN5")
    print(f"Connecting to Neo4j at {NEO4J_URI}...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    try:
        with driver.session() as session:
            # Snapshot before
            result = session.run("""
                OPTIONAL MATCH (c:Conclusion) WITH count(c) AS con
                OPTIONAL MATCH (t:Table) WITH con, count(t) AS tbl
                OPTIONAL MATCH (f:Figure) WITH con, tbl, count(f) AS fig
                OPTIONAL MATCH (td:Tdoc) WHERE td.discussionText IS NOT NULL
                RETURN con, tbl, fig, count(td) AS disc
            """)
            snap = result.single()
            print(f"[Before] Conclusion={snap['con']}, Table={snap['tbl']}, Figure={snap['fig']}, "
                  f"discussionText={snap['disc']}")

            # Create indexes
            print("\nCreating indexes...")
            session.execute_write(create_indexes)
            prepare_disposition_indexes(session)

            # 데이터 교체와 정합화가 모두 성공한 뒤 한 번에 확정한다.
            with session.begin_transaction() as tx:
                # Load Conclusions (Spec: Conclusion만)
                print("\nLoading Conclusions...")
                conclusions = inputs['resolutions_conclusions.jsonld']
                print(f"  JSON-LD: {len(conclusions)}")
                con_ids = {c["resolutionId"] for c in conclusions}
                cleanup_stale_nodes(tx, "Conclusion", "resolutionId", con_ids)

                batch_size = 500
                for i in range(0, len(conclusions), batch_size):
                    batch = conclusions[i:i+batch_size]
                    create_conclusion_nodes(tx, batch)
                print(f"  Nodes created: {len(conclusions)}")

                print("  Creating relationships...")
                missing_con = create_resolution_relationships(tx, conclusions)
                backfill_con = backfill_agenda_items_and_rematch(tx, missing_con, "RAN5")
                create_references_relationships(tx, conclusions)
                create_about_tdoc_relationships(tx, conclusions)

                print(f"\n[Backfill 총계] valid_backfilled={backfill_con['valid_backfill']}  "
                      f"invalid_miss_remaining={backfill_con['invalid_miss']}")

                # Load Discussion texts (RAN5 고유)
                print("\nLoading Discussion texts (RAN5 고유)...")
                discussions = inputs['discussions.jsonld']
                print(f"  JSON-LD: {len(discussions)}")
                update_discussion_text(tx, discussions)
                print(f"  Tdoc properties updated: {len(discussions)}")
                stale_disc = remove_stale_discussion_text(
                    tx, {x["@id"].replace("tdoc:", "") for x in discussions})
                print(f"  [cleanup] discussionText: {stale_disc} stale values removed")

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

                # HAS_TABLE from Conclusion data
                create_has_table_relationships(tx, conclusions)

                # Load Figures
                print("\nLoading Figures...")
                figures = inputs['figures.jsonld']
                print(f"  JSON-LD: {len(figures)}")
                cleanup_stale_nodes(tx, "Figure", "figureId", {f["figureId"] for f in figures})
                create_figure_nodes(tx, figures)
                print(f"  Nodes created: {len(figures)}")
                create_figure_relationships(tx, figures)
                create_has_figure_relationships(tx, conclusions)

                # 고아 backfill 노드 쓸기 (모든 적재·cleanup 뒤)
                # 적재·관계 회수·고아 쓸기를 함께 확정해 실패 시 기존 그래프를 보존한다.
                guarded_cleanup(tx, PROJECT_ROOT, "RAN5",
                                reclaim_stale_edges, sweep_orphan_backfill_agenda_items,
                                source=agenda_source)

                # Summary
                result = tx.run("""
                    OPTIONAL MATCH (c:Conclusion) WITH count(c) AS con
                    OPTIONAL MATCH (t:Table) WITH con, count(t) AS tbl
                    OPTIONAL MATCH (f:Figure) WITH con, tbl, count(f) AS fig
                    OPTIONAL MATCH (td:Tdoc) WHERE td.discussionText IS NOT NULL
                    RETURN con, tbl, fig, count(td) AS disc
                """)
                snap = result.single()

                print("\n" + "="*60)
                print("SUMMARY — Nodes")
                print("="*60)
                print(f"  Conclusion: {snap['con']}")
                print(f"  Table: {snap['tbl']}")
                print(f"  Figure: {snap['fig']}")
                print(f"  Tdoc w/ discussionText: {snap['disc']}")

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
                    MATCH ()-[r:ABOUT_TDOC]->(:Tdoc) WHERE startNode(r):Resolution
                    RETURN 'ABOUT_TDOC' AS type, count(r) AS count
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
