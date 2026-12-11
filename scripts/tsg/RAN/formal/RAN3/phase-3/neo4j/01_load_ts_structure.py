#!/usr/bin/env python3
"""
01_load_ts_structure.py — Load Phase-3 TS structure into Neo4j (release-aware).

Spec: docs/tsg/RAN/formal/RAN3/phase-3/design-spec/tdoc_ontology_specs(TS).md §9
Ontology: TTL v4.1.0 release-aware hybrid Spec model.
  - Creates Section, TSTable, TSFigure nodes (release-keyed sectionIds)
  - Creates release-keyed Spec nodes ((specNumber, release)) linked to the
    pre-existing abstract Spec hub via IN_RELEASE_OF (the hub and its
    release-blind Tdoc/CR/TR edges are NOT modified by this loader)
  - Creates all relationships (forward + inverse)

Order:
  1. Indexes
  2. Release-keyed Spec nodes + IN_RELEASE_OF → hub (BEFORE sections)
  3. Section nodes (BELONGS_TO_SPEC → release-keyed Spec)
  4. Section hierarchy (parentSection, hasSubSection)
  5. TSTable/TSFigure nodes (with tableInSection/figureInSection)
  6. Section cross-references (referencesSection) + Section → Spec hub
     references (referencesSpec, TS-only = release-blind → abstract hub)
  7. Spec extensions (HAS_SECTION on release-keyed Spec)

개발 당시 RAN3 release-aware 입력은 완전한 규격 번호(38.401…38.474)를 사용했고,
  38.300/38.340은 포함하지 않아 SPEC_ABBREV 변환이 필요하지 않았다.
  현재 적재에서도 IN_RELEASE_OF·REFERENCES_SPEC 대상 추상 Spec이 먼저 있어야 하며,
  입력이 요구하는 연결 수와 실제 연결 수를 커밋 전에 대조한다.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from neo4j import GraphDatabase

# Paths
PROJECT_ROOT = Path(__file__).resolve().parents[7]

# Neo4j 비밀번호는 공통 credentials 모듈에서 읽는다.
# 이 파일에 별도의 평문 기본 비밀번호를 두지 않는다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
_FORMAL_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_FORMAL_COMMON) not in sys.path:
    sys.path.append(str(_FORMAL_COMMON))
from ts_structure_reconcile import reconcile_structure  # noqa: E402
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-3" / "RAN3" / "release-aware"

# Neo4j connection
NEO4J_URI = axis.bolt_uri("RAN3")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

BATCH_SIZE = 500

# 입력 범위에서 삭제한 뒤 현재 입력으로 다시 생성하는 구조 관계 유형이다.
OWNED_REL_TYPES = ["BELONGS_TO_SPEC", "HAS_SECTION", "HAS_SUB_SECTION", "PARENT_SECTION",
                   "CONTAINS_TABLE", "TABLE_IN_SECTION", "CONTAINS_FIGURE", "FIGURE_IN_SECTION",
                   "REFERENCES_SECTION", "REFERENCED_BY_SECTION", "REFERENCES_SPEC"]


def load_jsonld(filename: str) -> list[dict]:
    """Load instances from JSON-LD @graph."""
    path = INSTANCES_DIR / filename
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    # @graph 누락·형식 오류를 빈 입력으로 처리하면 reconcile이 기존 노드를 삭제할 수 있다.
    # 정상적인 빈 목록과 구분하여, DB에 연결하기 전에 입력 형식을 검사한다.
    graph = data.get("@graph") if isinstance(data, dict) else None
    if not isinstance(graph, list):
        raise ValueError(f"{path.name}: JSON-LD 최상위 @graph 목록이 없다")
    return graph


def uri_to_id(uri: str) -> str:
    """Extract ID from URI: tdoc:section/38.401-Rel-15-5 → 38.401-Rel-15-5"""
    return uri.rsplit("/", 1)[-1]


_SPEC_REF_RE = re.compile(r"^tdoc:spec/(?P<num>.+)/(?P<rel>Rel-\d+)$")
_SPEC_HUB_REF_RE = re.compile(r"^tdoc:spec/(?P<num>\d{2}_\d{3}(?:-\d+)*)$")


def parse_spec_ref(uri: str) -> tuple[str, str]:
    """Parse a release-keyed Spec URI into (specNumber, release).

    tdoc:spec/38_401/Rel-15 → ("38.401", "Rel-15").
    Hyphen-safe: only the final '/Rel-NN' segment is the release; everything
    between 'tdoc:spec/' and it is the spec number (underscores → dots).
    """
    m = _SPEC_REF_RE.match(uri)
    if not m:
        raise ValueError(f"Not a release-keyed Spec URI: {uri!r}")
    return m.group("num").replace("_", "."), m.group("rel")


def reference_spec_number(uri: str) -> str:
    """TS-only references accept canonical hubs and the existing variant input."""
    hub = _SPEC_HUB_REF_RE.fullmatch(uri)
    return hub.group("num").replace("_", ".") if hub else parse_spec_ref(uri)[0]


# ---------------------------------------------------------------------------
# Step 1: Indexes
# ---------------------------------------------------------------------------
def create_indexes(session):
    """Create indexes for efficient lookups."""
    indexes = [
        "CREATE INDEX IF NOT EXISTS FOR (s:Section) ON (s.sectionId)",
        "CREATE INDEX IF NOT EXISTS FOR (t:TSTable) ON (t.tableId)",
        "CREATE INDEX IF NOT EXISTS FOR (f:TSFigure) ON (f.figureId)",
    ]
    for idx in indexes:
        session.run(idx)
    print(f"  Created {len(indexes)} indexes")


# ---------------------------------------------------------------------------
# Step 2: Section nodes
# ---------------------------------------------------------------------------
def load_section_nodes(session, sections: list[dict]) -> tuple[int, int]:
    """Create Section nodes with data properties + belongsToSpec."""
    nodes = belongs = 0
    for i in range(0, len(sections), BATCH_SIZE):
        batch = sections[i : i + BATCH_SIZE]
        params = []
        for s in batch:
            # belongsToSpec URI (release-keyed): tdoc:spec/38_401/Rel-15
            #   → ("38.401", "Rel-15"). Canonical = 완전형 (RAN3 release-aware).
            spec_num, spec_rel = parse_spec_ref(s["belongsToSpec"])
            params.append({
                "sectionId": s["sectionId"],
                "sectionNumber": s["sectionNumber"],
                "sectionTitle": s["sectionTitle"],
                "level": s["level"],
                "isVoid": s.get("isVoid", False),
                "specNumber": spec_num,
                "specRelease": spec_rel,
            })
        result = session.run(
            """
            UNWIND $batch AS s
            MERGE (sec:Section {sectionId: s.sectionId})
            SET sec.sectionNumber = s.sectionNumber,
                sec.sectionTitle = s.sectionTitle,
                sec.level = s.level,
                sec.isVoid = s.isVoid
            WITH sec, s
            // release-keyed Spec parent (NOT the abstract hub which has no specRelease)
            MATCH (sp:Spec {specNumber: s.specNumber, specRelease: s.specRelease})
            MERGE (sec)-[:BELONGS_TO_SPEC]->(sp)
            // specNumber 는 방금 건 소속 관계의 사본이다 (정의: scripts/common/common/section_spec_number.py)
            SET sec.specNumber = sp.specNumber
            RETURN count(sec) AS cnt
            """,
            batch=params,
        )
        nodes += len(batch)
        belongs += result.single()["cnt"]
    return nodes, belongs


# ---------------------------------------------------------------------------
# Step 3: Section hierarchy
# ---------------------------------------------------------------------------
def load_section_hierarchy(session, sections: list[dict]) -> int:
    """Create parentSection/hasSubSection relationships."""
    # Collect parent-child pairs
    pairs = []
    for s in sections:
        if "parentSection" in s:
            parent_id = uri_to_id(s["parentSection"])
            pairs.append({"childId": s["sectionId"], "parentId": parent_id})

    count = 0
    for i in range(0, len(pairs), BATCH_SIZE):
        batch = pairs[i : i + BATCH_SIZE]
        result = session.run(
            """
            UNWIND $batch AS p
            MATCH (child:Section {sectionId: p.childId})
            MATCH (parent:Section {sectionId: p.parentId})
            MERGE (parent)-[:HAS_SUB_SECTION]->(child)
            MERGE (child)-[:PARENT_SECTION]->(parent)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 4: TSTable + TSFigure nodes
# ---------------------------------------------------------------------------
def load_table_nodes(session, tables: list[dict]) -> tuple[int, int]:
    """Create TSTable nodes with tableInSection + containsTable. Returns (nodes, section links)."""
    nodes = links = 0
    for i in range(0, len(tables), BATCH_SIZE):
        batch = tables[i : i + BATCH_SIZE]
        params = []
        for t in batch:
            sec_id = uri_to_id(t["tableInSection"]) if "tableInSection" in t else None
            params.append({
                "tableId": t["tableId"],
                "tableNumber": t["tableNumber"],
                "tableCaption": t.get("tableCaption"),
                "sectionId": sec_id,
            })
        result = session.run(
            """
            UNWIND $batch AS t
            MERGE (tbl:TSTable {tableId: t.tableId})
            SET tbl.tableNumber = t.tableNumber,
                tbl.tableCaption = t.tableCaption
            WITH tbl, t
            WHERE t.sectionId IS NOT NULL
            MATCH (sec:Section {sectionId: t.sectionId})
            MERGE (tbl)-[:TABLE_IN_SECTION]->(sec)
            MERGE (sec)-[:CONTAINS_TABLE]->(tbl)
            RETURN count(tbl) AS cnt
            """,
            batch=params,
        )
        nodes += len(batch)
        links += result.single()["cnt"]
    return nodes, links


def load_figure_nodes(session, figures: list[dict]) -> tuple[int, int]:
    """Create TSFigure nodes with figureInSection + containsFigure. Returns (nodes, section links)."""
    nodes = links = 0
    for i in range(0, len(figures), BATCH_SIZE):
        batch = figures[i : i + BATCH_SIZE]
        params = []
        for f in batch:
            sec_id = uri_to_id(f["figureInSection"]) if "figureInSection" in f else None
            params.append({
                "figureId": f["figureId"],
                "figureNumber": f["figureNumber"],
                "figureCaption": f.get("figureCaption"),
                "sectionId": sec_id,
            })
        result = session.run(
            """
            UNWIND $batch AS f
            MERGE (fig:TSFigure {figureId: f.figureId})
            SET fig.figureNumber = f.figureNumber,
                fig.figureCaption = f.figureCaption
            WITH fig, f
            WHERE f.sectionId IS NOT NULL
            MATCH (sec:Section {sectionId: f.sectionId})
            MERGE (fig)-[:FIGURE_IN_SECTION]->(sec)
            MERGE (sec)-[:CONTAINS_FIGURE]->(fig)
            RETURN count(fig) AS cnt
            """,
            batch=params,
        )
        nodes += len(batch)
        links += result.single()["cnt"]
    return nodes, links


# ---------------------------------------------------------------------------
# Step 5: Cross-references
# ---------------------------------------------------------------------------
def load_references(session, sections: list[dict]) -> int:
    """Create referencesSection + referencedBySection relationships."""
    pairs = []
    for s in sections:
        refs = s.get("referencesSection", [])
        if isinstance(refs, str):
            refs = [refs]
        src = s["sectionId"]
        for r in refs:
            tgt = uri_to_id(r)
            pairs.append({"srcId": src, "tgtId": tgt})

    count = 0
    for i in range(0, len(pairs), BATCH_SIZE):
        batch = pairs[i : i + BATCH_SIZE]
        result = session.run(
            """
            UNWIND $batch AS p
            MATCH (src:Section {sectionId: p.srcId})
            MATCH (tgt:Section {sectionId: p.tgtId})
            MERGE (src)-[:REFERENCES_SECTION]->(tgt)
            MERGE (tgt)-[:REFERENCED_BY_SECTION]->(src)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 6: REFERENCES_SPEC (Section → Spec, TS-only references)
# ---------------------------------------------------------------------------
def load_references_spec(session, sections: list[dict]) -> int:
    """Create REFERENCES_SPEC relationships (Section → Spec).

    Spec Step 7 §4.4: TS-only 참조 (clause 없이 TS 번호만 언급).
    """
    # 절 번호가 없는 TS 참조는 특정 release를 지정하지 않는 추상 Spec에 연결한다.
    # release-aware JSON-LD의 referencesSpec URI에서 release 부분을 제거해 조회하며,
    # 실제 생성한 연결 수는 입력의 참조 수와 커밋 전에 대조한다.
    pairs = []
    for s in sections:
        refs = s.get("referencesSpec", [])
        if isinstance(refs, str):
            refs = [refs]
        src = s["sectionId"]
        for r in refs:
            # TS-only 참조만 hub IRI를 허용하고 다른 Release 필수 입력은 유지한다.
            spec_num = reference_spec_number(r)
            pairs.append({"srcId": src, "specNum": spec_num})

    if not pairs:
        return 0

    count = 0
    for i in range(0, len(pairs), BATCH_SIZE):
        batch = pairs[i : i + BATCH_SIZE]
        result = session.run(
            """
            UNWIND $batch AS p
            MATCH (src:Section {sectionId: p.srcId})
            // 추상 hub (specRelease 없음) — release-키 Spec과 충돌 방지
            MATCH (sp:Spec {specNumber: p.specNum}) WHERE sp.specRelease IS NULL
            MERGE (src)-[:REFERENCES_SPEC]->(sp)
            RETURN count(*) AS cnt
            """,
            batch=batch,
        )
        count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Step 0 (pre-sections): Release-keyed Spec nodes + IN_RELEASE_OF → hub
# ---------------------------------------------------------------------------
def load_release_spec_nodes(session, extensions: list[dict]) -> tuple[int, int, int]:
    """Create release-keyed Spec nodes linked to their abstract hub.

    Per TTL v4.1.0 (release-aware hybrid): one Spec node per (specNumber, release)
    carrying specRelease + specVersion + SPEC_IN_RELEASE → Release, linked via
    IN_RELEASE_OF to the pre-existing abstract hub (specNumber only, specRelease
    IS NULL). The hub and its release-blind reference edges are NOT modified.
    Runs BEFORE sections so BELONGS_TO_SPEC can MATCH the release-keyed parent.
    Returns (spec_nodes, in_release_of_links, spec_in_release_links).
    """
    spec_count = 0
    link_count = 0
    rel_link_count = 0
    for ext in extensions:
        spec_num, spec_rel = parse_spec_ref(ext["@id"])
        result = session.run(
            """
            // release-keyed Spec — distinct from the hub (hub has no specRelease,
            // so a 2-property MERGE never collapses onto it)
            MERGE (rsp:Spec {specNumber: $specNumber, specRelease: $specRelease})
            SET rsp.id = $specId,
                rsp.specVersion = $specVersion
            WITH rsp
            // SPEC_IN_RELEASE → Release (Release nodes pre-exist; best-effort)
            OPTIONAL MATCH (rel:Release {id: $releaseId})
            FOREACH (_ IN CASE WHEN rel IS NULL THEN [] ELSE [1] END |
                MERGE (rsp)-[:SPEC_IN_RELEASE]->(rel))
            WITH rsp, rel
            // IN_RELEASE_OF → abstract hub (specNumber only, no specRelease)
            MATCH (hub:Spec {specNumber: $specNumber}) WHERE hub.specRelease IS NULL
            MERGE (rsp)-[:IN_RELEASE_OF]->(hub)
            RETURN count(hub) AS linked, count(rel) AS rel_linked
            """,
            specId=ext["@id"],
            specNumber=spec_num,
            specRelease=spec_rel,
            specVersion=ext.get("specVersion"),
            releaseId=ext.get("specInRelease"),  # e.g. tdoc:release/Rel_15
        )
        rec = result.single()
        spec_count += 1
        if rec and rec["linked"]:
            link_count += 1
        if rec and rec["rel_linked"]:
            rel_link_count += 1
    return spec_count, link_count, rel_link_count


# ---------------------------------------------------------------------------
# Step 7: Spec extensions (HAS_SECTION — level 1 only, on release-keyed Spec)
# ---------------------------------------------------------------------------
def load_spec_extensions(session, extensions: list[dict]) -> int:
    """Add HAS_SECTION from each release-keyed Spec to its level-1 Sections.

    specVersion is set on the release-keyed Spec node in load_release_spec_nodes;
    here we only attach HAS_SECTION (the release-keyed Spec already exists).
    """
    count = 0
    for ext in extensions:
        spec_num, spec_rel = parse_spec_ref(ext["@id"])
        section_ids = [uri_to_id(u) for u in ext.get("hasSection", [])]
        if section_ids:
            result = session.run(
                """
                MATCH (sp:Spec {specNumber: $specNum, specRelease: $specRel})
                UNWIND $sectionIds AS sid
                MATCH (sec:Section {sectionId: sid})
                MERGE (sp)-[:HAS_SECTION]->(sec)
                RETURN count(*) AS cnt
                """,
                specNum=spec_num,
                specRel=spec_rel,
                sectionIds=section_ids,
            )
            count += result.single()["cnt"]
    return count


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    global NEO4J_URI
    ap = argparse.ArgumentParser(description="RAN3 Phase-3 TS structure loader")
    ap.add_argument("--dry-run", action="store_true", help="쓰지 않고 reconcile 로 바꿀 수만 센다")
    ap.add_argument("--neo4j-uri", default=NEO4J_URI, help="적재 대상 URI; migration과 같은 대상을 명시한다")
    args = ap.parse_args()
    NEO4J_URI = args.neo4j_uri

    print("=" * 70)
    print("RAN3 Phase-3: Load TS Structure into Neo4j (release-aware)")
    print("  Spec: docs/tsg/RAN/formal/RAN3/phase-3/design-spec/tdoc_ontology_specs(TS).md §9")
    print("=" * 70)
    print()

    # Load JSON-LD files (release-aware)
    print("[1/8] Loading release-aware JSON-LD files...")
    sections = load_jsonld("sections.jsonld")
    tables = load_jsonld("ts_tables.jsonld")
    figures = load_jsonld("ts_figures.jsonld")
    extensions = load_jsonld("spec_extensions.jsonld")
    print(f"  Sections:   {len(sections)}")
    print(f"  TSTable:    {len(tables)}")
    print(f"  TSFigure:   {len(figures)}")
    print(f"  Spec exts:  {len(extensions)}")
    print()

    # Connect to Neo4j
    print(f"[2/8] Connecting to Neo4j ({NEO4J_URI})...")
    driver = None
    try:
        try:
            driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
            driver.verify_connectivity()
            print("  Connected successfully")
        except Exception as e:
            print(f"  ERROR: Failed to connect: {e}")
            sys.exit(1)
        print()

        with driver.session() as session:
            # Indexes
            print("[3/8] Creating indexes...")
            # dry-run 은 쓰지 않는다는 계약이라 인덱스 DDL 도 보내지 않는다(빈 DB 에서는 스키마가 바뀐다).
            if args.dry_run:
                print("  dry-run: 인덱스 생성 요청을 보내지 않음")
            else:
                create_indexes(session)
            print()

            # 인덱스 DDL 은 데이터 쓰기와 한 트랜잭션에 둘 수 없어 위에서 따로 보냈다.
            # reconcile은 선택한 규격 범위의 소유 관계와 입력에서 빠진 노드를 삭제한다.
            # 이후 적재도 같은 트랜잭션에서 수행해 실패 시 삭제와 적재를 함께 롤백한다.
            # 미커밋 트랜잭션은 세션 종료 시 롤백되며, dry-run은 세션에서 조회만 한다.
            db = session if args.dry_run else session.begin_transaction()

            print("[reconcile] 입력 범위의 소유 구조를 입력과 맞춤" + (" (dry-run)" if args.dry_run else ""))
            desired = {
                "Section": {s["sectionId"] for s in sections},
                "TSTable": {t["tableId"] for t in tables},
                "TSFigure": {f["figureId"] for f in figures},
            }
            specs = {parse_spec_ref(e["@id"])[0] for e in extensions}
            counts, kept = reconcile_structure(db, specs, desired, OWNED_REL_TYPES,
                                               args.dry_run, BATCH_SIZE)
            for k, v in counts.items():
                print(f"  {k}: {v}")
            for label, ids in kept.items():
                print(f"  {label} kept 예시: {', '.join(ids[:5])}")
            print()
            if args.dry_run:
                return

            # Release-keyed Spec nodes (BEFORE sections — BELONGS_TO_SPEC needs them)
            print("[4/8] Loading release-keyed Spec nodes + IN_RELEASE_OF → hub...")
            rspec_count, inrel_count, sir_count = load_release_spec_nodes(db, extensions)
            print(f"  Created/merged {rspec_count} release-keyed Spec nodes")
            print(f"  Linked {inrel_count} IN_RELEASE_OF → abstract hub")
            print(f"  Linked {sir_count} SPEC_IN_RELEASE → Release")
            print()

            # Section nodes
            print("[5/8] Loading Section nodes + BELONGS_TO_SPEC → release-keyed Spec...")
            sec_count, belong_count = load_section_nodes(db, sections)
            print(f"  Section={sec_count}, BELONGS_TO_SPEC={belong_count}")

            print("  Loading hierarchy (parentSection/hasSubSection)...")
            hier_count = load_section_hierarchy(db, sections)
            print(f"  Created {hier_count} hierarchy edges")
            print()

            # TSTable / TSFigure
            print("[6/8] Loading TSTable/TSFigure nodes...")
            tbl_count, tbl_link = load_table_nodes(db, tables)
            print(f"  TSTable={tbl_count}, CONTAINS_TABLE={tbl_link}")
            fig_count, fig_link = load_figure_nodes(db, figures)
            print(f"  TSFigure={fig_count}, CONTAINS_FIGURE={fig_link}")
            print()

            # References
            print("[7/8] Loading cross-references (referencesSection)...")
            ref_count = load_references(db, sections)
            print(f"  Created {ref_count} referencesSection edges")

            print("[8/8] Loading referencesSpec (→ hub) + Spec HAS_SECTION...")
            ref_spec_count = load_references_spec(db, sections)
            print(f"  Created {ref_spec_count} REFERENCES_SPEC edges")
            ext_count = load_spec_extensions(db, extensions)
            print(f"  Created {ext_count} hasSection edges")
            print()
            # MATCH 누락은 Cypher 오류가 아니므로 실제 필수 연결 수를 커밋 전에 대조한다.
            # Release linkage is best-effort: selected TDoc lists may omit older TS releases.
            expected_hierarchy = sum("parentSection" in sec for sec in sections)
            expected_tables = sum("tableInSection" in table for table in tables)
            expected_figures = sum("figureInSection" in figure for figure in figures)
            def target_count(items, key):
                return sum(1 if isinstance(item.get(key), str) else len(item.get(key, []))
                           for item in items)
            counts = {
                "IN_RELEASE_OF": (inrel_count, len(extensions)),
                "BELONGS_TO_SPEC": (belong_count, len(sections)),
                "PARENT_SECTION": (hier_count, expected_hierarchy),
                "TABLE_IN_SECTION": (tbl_link, expected_tables),
                "FIGURE_IN_SECTION": (fig_link, expected_figures),
                "REFERENCES_SECTION": (ref_count, target_count(sections, "referencesSection")),
                "REFERENCES_SPEC": (ref_spec_count, target_count(sections, "referencesSpec")),
                "HAS_SECTION": (ext_count, target_count(extensions, "hasSection")),
            }
            missing = {name: pair for name, pair in counts.items() if pair[0] != pair[1]}
            if missing:
                raise RuntimeError(f"TS structure required relationships differ from input: {missing}")
            db.commit()
    finally:
        if driver is not None:
            active_error = sys.exc_info()[0] is not None
            try:
                driver.close()
            except BaseException:
                if not active_error:
                    raise

    print("=" * 70)
    print("Summary")
    print("=" * 70)
    print(f"  Nodes:   release-keyed Spec={rspec_count}, Section={sec_count}, "
          f"TSTable={tbl_count}, TSFigure={fig_count}")
    print(f"  Edges:   IN_RELEASE_OF={inrel_count}, SPEC_IN_RELEASE={sir_count}, HAS_SECTION={ext_count}")
    print(f"           BELONGS_TO_SPEC={belong_count}")
    print(f"           HAS_SUB_SECTION+PARENT_SECTION={hier_count * 2} (forward+inverse)")
    print(f"           CONTAINS_TABLE+TABLE_IN_SECTION={tbl_link * 2}")
    print(f"           CONTAINS_FIGURE+FIGURE_IN_SECTION={fig_link * 2}")
    print(f"           REFERENCES_SECTION+REFERENCED_BY_SECTION={ref_count * 2}")
    print(f"           REFERENCES_SPEC={ref_spec_count}")
    print("=" * 70)



if __name__ == "__main__":
    main()
