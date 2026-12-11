#!/usr/bin/env python3
"""
Load Phase-2 Embedded Content (Figure, Table, Chart) into Neo4j using direct Cypher.

Spec: Section 4.7 (Figure), 4.8 (Table), 4.9 (Chart), 5.2-5.3 (Object Properties)

Creates nodes:
- Figure, Table, Chart

Creates relationships:
- HAS_FIGURE (Resolution -> Figure)
- HAS_TABLE (Resolution -> Table)
- HAS_CHART (Resolution -> Chart)
- CONTAINED_IN (Figure/Table/Chart -> Meeting)
"""

import json
import uuid
from pathlib import Path
from neo4j import GraphDatabase
import os

import sys
# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
PROJECT_ROOT = Path(__file__).resolve().parents[7]
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials  # noqa: E402
from common import service_endpoints as endpoints  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts/tsg/RAN/formal/common"))


# Paths
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-2" / "RAN1"

# Neo4j connection
NEO4J_URI = endpoints.neo4j_uri("RAN1")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()


from attachment_accounting import AttachAccounting as _AttachAccounting


ATTACHMENTS = _AttachAccounting()
ATTACHMENTS.expect("CONTAINED_IN", "HAS_CHART", "HAS_FIGURE", "HAS_TABLE")


#: 이 적재 한 번의 표식. 아래 관계를 MERGE 할 때마다 간선에 찍는다.
RUN = uuid.uuid4().hex

#: 이 적재기만 쓰는 (출발 라벨, 관계). reclaim_stale_edges 가 표식이 다른 간선을 걷는다.
OWNED_EDGES = (
    ("Resolution", "HAS_FIGURE"),
    ("Resolution", "HAS_TABLE"),
    ("Resolution", "HAS_CHART"),
    ("Figure", "CONTAINED_IN"),
    ("Table", "CONTAINED_IN"),
    ("Chart", "CONTAINED_IN"),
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
    inputs = {name: load_jsonld(name) for name in ('figures.jsonld', 'tables.jsonld', 'charts.jsonld', 'resolutions_agreements.jsonld', 'resolutions_conclusions.jsonld', 'resolutions_working_assumptions.jsonld')}
    properties = {
        'figures.jsonld': ('caption', 'figureNumber', 'filePath'),
        'tables.jsonld': ('caption', 'filePath', 'tableNumber'),
        'charts.jsonld': ('caption', 'chartNumber', 'chartPath', 'chartType'),
    }
    identities = {'figures.jsonld': 'figureId', 'tables.jsonld': 'tableId',
                  'charts.jsonld': 'chartId'}
    seen = {}
    for (name, rows) in inputs.items():
        key = identities.get(name, 'resolutionId')
        declared = seen.setdefault(key, set())
        for row in rows:
            identity = row.get(key)
            _input_text(identity, key)
            if not identity.strip() or identity in declared:
                raise ValueError(f'{name}: blank or duplicate {key}: {identity!r}')
            declared.add(identity)
            for field in properties.get(name, ()):
                _input_property(row.get(field), field)
            if name == 'tables.jsonld':
                _input_refs(row.get('equations'), 'equations', allow_none=True)
            if name == 'figures.jsonld':
                _figure_more_paths(row)
            if name.startswith('resolutions_'):
                for relation in ('hasFigure', 'hasTable', 'hasChart'):
                    _input_refs(row.get(relation, []), relation)
            else:
                if 'containedIn' in row:
                    _input_text(row['containedIn'], 'containedIn', allow_none=True)
    return inputs


def load_jsonld(filename: str) -> list[dict]:
    """Load instances from JSON-LD file."""
    path = INSTANCES_DIR / filename
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return _input_graph(data, filename)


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
            "filePath": f.get("filePath"),
            "moreFilePaths": _figure_more_paths(f),
        }
        for f in figures
    ])


def create_table_nodes(tx, tables: list[dict]):
    """Create Table nodes."""
    for table in tables:
        _input_refs(table.get("equations"), "equations", allow_none=True)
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
            "filePath": t.get("filePath"),
            "equations": t.get("equations"),
        }
        for t in tables
    ])


def create_chart_nodes(tx, charts: list[dict]):
    """Create Chart nodes."""
    tx.run("""
        UNWIND $charts AS c
        MERGE (cht:Chart {chartId: c.chartId})
        SET cht.caption = c.caption,
            cht.chartNumber = c.chartNumber,
            cht.chartType = c.chartType,
            cht.chartPath = c.chartPath
    """, charts=[
        {
            "chartId": c["chartId"],
            "caption": c.get("caption"),
            "chartNumber": c.get("chartNumber"),
            "chartType": c.get("chartType"),
            "chartPath": c.get("chartPath"),
        }
        for c in charts
    ])


def create_contained_in_relationships(tx, items: list[dict], label: str):
    """Create CONTAINED_IN relationships (Figure/Table/Chart -> Meeting).

    미팅 신원의 주인은 Phase-1 이고 산출물의 `containedIn` 이 바로 그 `Meeting.id` 다.
    표기를 옮겨 적지 않고 그 신원을 그대로 견준다.
    """
    id_field = f"{label.lower()}Id"
    for item in items:
        if "containedIn" not in item:
            continue
        ATTACHMENTS.run(tx, "CONTAINED_IN", f"""
            MATCH (n:{label} {{{id_field}: $itemId}})
            MATCH (m:Meeting {{id: $meetingId}})
            MERGE (n)-[e:CONTAINED_IN]->(m)
            SET e._run = $run
            RETURN count(*) AS n
        """, itemId=item[id_field], meetingId=item["containedIn"], run=RUN)


def create_has_embedded_relationships(tx, resolutions: list[dict]):
    """Create HAS_FIGURE, HAS_TABLE, HAS_CHART relationships from Resolution JSON-LD."""
    for r in resolutions:
        rid = r.get("resolutionId")
        if not rid:
            continue

        # HAS_FIGURE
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

        # HAS_TABLE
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

        # HAS_CHART
        has_cht = r.get("hasChart", [])
        if isinstance(has_cht, str):
            has_cht = [has_cht]
        for cht_uri in has_cht:
            cht_id = cht_uri.replace("tdoc:chart/", "")
            ATTACHMENTS.run(tx, "HAS_CHART", """
                MATCH (res:Resolution {resolutionId: $rid})
                MATCH (cht:Chart {chartId: $chtId})
                MERGE (res)-[e:HAS_CHART]->(cht)
                SET e._run = $run
                RETURN count(*) AS n
            """, rid=rid, chtId=cht_id, run=RUN)


def cleanup_stale_nodes(session, label: str, id_field: str, jsonld_ids: set[str]) -> int:
    """JSON-LD 에 없는 Figure · Table · Chart 노드를 지운다.

    MERGE 는 노드도 더하기만 한다. 신원(`TBL-100-001`)은 회의와 순번으로 짓고 회의 신원의
    표기도 바뀐 적이 있어, 파서가 표를 덜 읽거나 회의 신원이 바뀌면 옛 신원의 노드가
    남아 없는 표를 셈에 넣는다. 결정 적재기(01)의 노드 정리와 같은 규칙이다.
    """
    result = session.run(f"MATCH (n:{label}) RETURN n.{id_field} AS nid")
    stale = {r["nid"] for r in result} - jsonld_ids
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
    그 신원의 노드는 새 내용으로 덮이지만 옛 결정이 가리키던 그림 · 표 간선은 곁에 남아,
    그래프가 그 결정에 없는 표를 그 결정의 것이라고 답한다. 노드 정리는 사라진 신원만 보므로
    이것을 못 본다.

    그래서 MERGE 마다 이번 실행의 표식을 찍고, 모두 붙인 뒤 표식이 다른 간선을 지운다.
    무엇을 붙일지의 규칙을 여기서 다시 쓰지 않는다 — 규칙이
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


def create_indexes(tx):
    """Create indexes for embedded content nodes."""
    tx.run("CREATE INDEX IF NOT EXISTS FOR (f:Figure) ON (f.figureId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (t:Table) ON (t.tableId)")
    tx.run("CREATE INDEX IF NOT EXISTS FOR (c:Chart) ON (c.chartId)")


def main():
    """Main function to load all embedded content into Neo4j."""
    global RUN
    RUN = uuid.uuid4().hex
    inputs = _accept_inputs()
    print("Connecting to Neo4j...")
    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))

    try:
        with driver.session() as session:
            # §4.2: 적재 전 Figure·Table·Chart 수 스냅샷
            result = session.run("""
                OPTIONAL MATCH (f:Figure) WITH count(f) AS fig_cnt
                OPTIONAL MATCH (t:Table) WITH fig_cnt, count(t) AS tbl_cnt
                OPTIONAL MATCH (c:Chart)
                RETURN fig_cnt, tbl_cnt, count(c) AS cht_cnt
            """)
            snap = result.single()
            before_figures = snap["fig_cnt"]
            before_tables = snap["tbl_cnt"]
            before_charts = snap["cht_cnt"]
            print(f"[Snapshot] 적재 전: Figure={before_figures}, "
                  f"Table={before_tables}, Chart={before_charts}")

            # Create indexes
            print("Creating indexes...")
            session.execute_write(create_indexes)

            # 새 노드·간선과 이전 세대 정리를 한 번에 반영한다.
            with session.begin_transaction() as tx:
                # Load Figures
                print("\nLoading Figures...")
                figures = inputs['figures.jsonld']
                print(f"  Loaded {len(figures)} figures from JSON-LD")
                cleanup_stale_nodes(tx, "Figure", "figureId", {x["figureId"] for x in figures})
                create_figure_nodes(tx, figures)
                print("  Created Figure nodes")
                create_contained_in_relationships(tx, figures, "Figure")
                print("  Created CONTAINED_IN relationships")

                # Load Tables
                print("\nLoading Tables...")
                tables = inputs['tables.jsonld']
                print(f"  Loaded {len(tables)} tables from JSON-LD")
                cleanup_stale_nodes(tx, "Table", "tableId", {x["tableId"] for x in tables})
                create_table_nodes(tx, tables)
                print("  Created Table nodes")
                create_contained_in_relationships(tx, tables, "Table")
                print("  Created CONTAINED_IN relationships")

                # Load Charts
                print("\nLoading Charts...")
                charts = inputs['charts.jsonld']
                print(f"  Loaded {len(charts)} charts from JSON-LD")
                cleanup_stale_nodes(tx, "Chart", "chartId", {x["chartId"] for x in charts})
                create_chart_nodes(tx, charts)
                print("  Created Chart nodes")
                create_contained_in_relationships(tx, charts, "Chart")
                print("  Created CONTAINED_IN relationships")

                # Create HAS_FIGURE/HAS_TABLE/HAS_CHART relationships from Resolution data
                print("\nCreating embedded content relationships...")
                resolutions = inputs['resolutions_agreements.jsonld'] + inputs['resolutions_conclusions.jsonld'] + inputs['resolutions_working_assumptions.jsonld']
                print(f"  Loaded {len(resolutions)} resolutions for relationship extraction")
                create_has_embedded_relationships(tx, resolutions)
                print("  Created HAS_FIGURE/HAS_TABLE/HAS_CHART relationships")
                # 간선 회수도 현재 내장 콘텐츠 세대와 함께 반영한다.
                reclaim_stale_edges(tx)

                # Summary
                result = tx.run("""
                    MATCH (f:Figure) RETURN 'Figure' AS type, count(f) AS count
                    UNION ALL
                    MATCH (t:Table) RETURN 'Table' AS type, count(t) AS count
                    UNION ALL
                    MATCH (c:Chart) RETURN 'Chart' AS type, count(c) AS count
                """)

                print("\n" + "="*60)
                print("SUMMARY")
                print("="*60)
                for record in result:
                    print(f"  {record['type']}: {record['count']}")

                # Count relationships
                result = tx.run("""
                    MATCH ()-[r:HAS_FIGURE]->() RETURN 'HAS_FIGURE' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:HAS_TABLE]->() RETURN 'HAS_TABLE' AS type, count(r) AS count
                    UNION ALL
                    MATCH ()-[r:HAS_CHART]->() RETURN 'HAS_CHART' AS type, count(r) AS count
                    UNION ALL
                    MATCH (:Figure)-[r:CONTAINED_IN]->() RETURN 'Figure CONTAINED_IN' AS type, count(r) AS count
                    UNION ALL
                    MATCH (:Table)-[r:CONTAINED_IN]->() RETURN 'Table CONTAINED_IN' AS type, count(r) AS count
                    UNION ALL
                    MATCH (:Chart)-[r:CONTAINED_IN]->() RETURN 'Chart CONTAINED_IN' AS type, count(r) AS count
                """)

                print("\nRelationships:")
                for record in result:
                    print(f"  {record['type']}: {record['count']}")

                # §4.2: 적재 후 Figure·Table·Chart 수
                result = tx.run("""
                    OPTIONAL MATCH (f:Figure) WITH count(f) AS fig_cnt
                    OPTIONAL MATCH (t:Table) WITH fig_cnt, count(t) AS tbl_cnt
                    OPTIONAL MATCH (c:Chart)
                    RETURN fig_cnt, tbl_cnt, count(c) AS cht_cnt
                """)
                snap_after = result.single()
                after_figures = snap_after["fig_cnt"]
                after_tables = snap_after["tbl_cnt"]
                after_charts = snap_after["cht_cnt"]
                tx.commit()

    finally:
        driver.close()

    new_figures = max(0, after_figures - before_figures)
    new_tables = max(0, after_tables - before_tables)
    new_charts = max(0, after_charts - before_charts)

    ATTACHMENTS.report()
    print("\nDone!")
    print(f"  New: Figure={new_figures}, Table={new_tables}, Chart={new_charts}")
    return {
        "figures": len(figures),
        "tables": len(tables),
        "charts": len(charts),
        "new_figures": new_figures,
        "new_tables": new_tables,
        "new_charts": new_charts,
    }


if __name__ == "__main__":
    import json as _json
    stats = main()
    # Phase-10 §4.2: 파이프라인 메트릭 수집용
    print("##METRICS##" + _json.dumps(stats))
