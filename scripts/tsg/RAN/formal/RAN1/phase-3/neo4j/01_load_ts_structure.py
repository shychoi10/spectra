#!/usr/bin/env python3
"""
01_load_ts_structure.py — Load Phase-3 TS structure into Neo4j (release-aware hybrid).

Spec: docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md §9
Ontology: tdoc-ontology.ttl v4.1.0 (release-aware hybrid Spec model)
배경: release-aware redesign — Spec exists in two roles (TTL v4.1.0 §Spec):
  (1) ABSTRACT HUB: one node per specNumber (no specRelease), the stable target
      of release-blind document refs (Tdoc/CR MODIFIES & AFFECTS_CORE_SPEC,
      TRImpact IMPACTS_SPEC) — pre-existing (Phase-1/2/4/5), NOT touched here.
  (2) RELEASE-KEYED: one node per (specNumber, release) carrying specInRelease +
      specRelease + that release's specVersion; the parent of release-keyed
      Sections (BELONGS_TO_SPEC/HAS_SECTION); linked to its hub via IN_RELEASE_OF.
  This loader creates role (2) + Sections/Tables/Figures from the release-aware
  JSON-LD, leaving role (1)'s release-blind edges intact (no re-keying).
사용: python3 01_load_ts_structure.py  (전제: 추상 허브 Spec 선존재;
  구 latest-only Section 정리는 migrate_to_release_aware.py가 선행)
LLM 호출: 없음

Order (Spec §9.2, release-aware):
  1. Indexes
  2. Release-keyed Spec nodes (+ IN_RELEASE_OF → abstract hub)
  3. Section nodes (BELONGS_TO_SPEC → release-keyed Spec)
  4. Section hierarchy (parentSection, hasSubSection)
  5. TSTable/TSFigure nodes (tableInSection/figureInSection)
  6. Section cross-references (referencesSection, referencedBySection)
  7. Spec extensions (HAS_SECTION on release-keyed Spec, level-1 only)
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

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
_FORMAL_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_FORMAL_COMMON) not in sys.path:
    sys.path.append(str(_FORMAL_COMMON))
from ts_structure_reconcile import reconcile_structure  # noqa: E402
# release-aware JSON-LD (sectionId = {specNumber}-{release}-{sectionNumber})
INSTANCES_DIR = PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal" / "instances" / "phase-3" / "RAN1" / "release-aware"

# tdoc:spec/38_201/Rel-15 → ("38.201", "Rel-15"); release = final path segment.
_SPEC_REF_RE = re.compile(r"^tdoc:spec/(?P<num>.+)/(?P<rel>Rel-\d+)$")


def parse_spec_ref(uri: str) -> tuple[str, str]:
    """Parse a release-keyed Spec URI into (specNumber, release).

    tdoc:spec/38_201/Rel-15 → ("38.201", "Rel-15").
    Hyphen-safe: only the final '/Rel-NN' segment is the release; everything
    between 'tdoc:spec/' and it is the spec number (underscores → dots).
    """
    m = _SPEC_REF_RE.match(uri)
    if not m:
        raise ValueError(f"Not a release-keyed Spec URI: {uri!r}")
    return m.group("num").replace("_", "."), m.group("rel")

# Neo4j connection
NEO4J_URI = axis.bolt_uri("RAN1")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = credentials.neo4j_password()

BATCH_SIZE = 500

# 이 적재기가 MERGE 하는 구조 간선 — 적재 전에 입력 범위에서 걷고 다시 세운다.
OWNED_REL_TYPES = ["BELONGS_TO_SPEC", "HAS_SECTION", "HAS_SUB_SECTION", "PARENT_SECTION",
                   "CONTAINS_TABLE", "TABLE_IN_SECTION", "CONTAINS_FIGURE", "FIGURE_IN_SECTION",
                   "REFERENCES_SECTION", "REFERENCED_BY_SECTION"]


def load_jsonld(filename: str) -> list[dict]:
    """Load instances from JSON-LD @graph."""
    path = INSTANCES_DIR / filename
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    # @graph 가 없거나 목록이 아닌 입력을 빈 목록으로 접으면, 진짜 빈 입력과 구별되지 않은 채
    # reconcile 이 그 라벨의 범위 안 노드를 모두 입력 밖으로 보고 지운다. 연결 전에 멈춘다.
    graph = data.get("@graph") if isinstance(data, dict) else None
    if not isinstance(graph, list):
        raise ValueError(f"{path.name}: JSON-LD 최상위 @graph 목록이 없다")
    return graph


def uri_to_id(uri: str) -> str:
    """Extract ID from URI: tdoc:section/38.214-5 → 38.214-5"""
    return uri.rsplit("/", 1)[-1]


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
    """Create Section nodes with data properties + BELONGS_TO_SPEC → release-keyed Spec."""
    nodes = belongs = 0
    for i in range(0, len(sections), BATCH_SIZE):
        batch = sections[i : i + BATCH_SIZE]
        params = []
        for s in batch:
            # belongsToSpec URI: tdoc:spec/38_201/Rel-15 → ("38.201","Rel-15")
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
# Step 2 (pre-sections): Release-keyed Spec nodes + IN_RELEASE_OF → hub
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
def load_spec_has_section(session, extensions: list[dict]) -> int:
    """Add HAS_SECTION from each release-keyed Spec to its level-1 Sections."""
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
    ap = argparse.ArgumentParser(description="RAN1 Phase-3 TS structure loader")
    ap.add_argument("--dry-run", action="store_true", help="쓰지 않고 reconcile 로 바꿀 수만 센다")
    ap.add_argument("--neo4j-uri", default=NEO4J_URI, help="적재 대상 URI; migration과 같은 대상을 명시한다")
    args = ap.parse_args()
    NEO4J_URI = args.neo4j_uri

    print("=" * 70)
    print("RAN1 Phase-3: Load TS Structure into Neo4j (release-aware)")
    print("  Spec: docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md §9")
    print("=" * 70)
    print()

    # Load JSON-LD files (release-aware)
    print("[setup] Loading release-aware JSON-LD files...")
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
    print(f"[setup] Connecting to Neo4j ({NEO4J_URI})...")
    driver = None
    try:
        driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD))
        driver.verify_connectivity()
        print("  Connected successfully")
    except BaseException as e:
        if driver is not None:
            active_error = sys.exc_info()[0] is not None
            try:
                driver.close()
            except BaseException:
                if not active_error:
                    raise
        if isinstance(e, Exception):
            print(f"  ERROR: Failed to connect: {e}")
            sys.exit(1)
        raise
    print()

    try:
        with driver.session() as session:
            # Indexes
            print("[1/7] Creating indexes...")
            # dry-run 은 쓰지 않는다는 계약이라 인덱스 DDL 도 보내지 않는다(빈 DB 에서는 스키마가 바뀐다).
            if args.dry_run:
                print("  dry-run: 인덱스 생성 요청을 보내지 않음")
            else:
                create_indexes(session)
            print()

            # 인덱스 DDL 은 데이터 쓰기와 한 트랜잭션에 둘 수 없어 위에서 따로 보냈다.
            # reconcile 은 입력 범위의 소유 구조 간선과 입력 밖 노드를 걷고 이어지는 적재가 다시 세운다.
            # 둘을 한 트랜잭션에 두어, 적재가 중간에 끊기면 걷은 것까지 함께 되돌린다
            # (커밋하지 않은 트랜잭션은 세션이 닫힐 때 롤백된다). dry-run 은 쓰지 않으므로 세션에서 읽는다.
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
            print("[2/7] Loading release-keyed Spec nodes + IN_RELEASE_OF → hub...")
            rspec_count, inrel_count, sir_count = load_release_spec_nodes(db, extensions)
            print(f"  Created/merged {rspec_count} release-keyed Spec nodes")
            print(f"  Linked {inrel_count} IN_RELEASE_OF → abstract hub")
            print(f"  Linked {sir_count} SPEC_IN_RELEASE → Release")
            print()

            # Section nodes
            print("[3/7] Loading Section nodes + BELONGS_TO_SPEC → release-keyed Spec...")
            sec_count, belong_count = load_section_nodes(db, sections)
            print(f"  Section={sec_count}, BELONGS_TO_SPEC={belong_count}")

            print("[4/7] Loading hierarchy (parentSection/hasSubSection)...")
            hier_count = load_section_hierarchy(db, sections)
            print(f"  Created {hier_count} hierarchy edges")
            print()

            # TSTable / TSFigure
            print("[5/7] Loading TSTable/TSFigure nodes...")
            tbl_count, tbl_link = load_table_nodes(db, tables)
            print(f"  TSTable={tbl_count}, CONTAINS_TABLE={tbl_link}")
            fig_count, fig_link = load_figure_nodes(db, figures)
            print(f"  TSFigure={fig_count}, CONTAINS_FIGURE={fig_link}")
            print()

            # References
            print("[6/7] Loading cross-references...")
            ref_count = load_references(db, sections)
            print(f"  Created {ref_count} reference edges")
            print()

            # Spec HAS_SECTION (level-1)
            print("[7/7] Loading Spec HAS_SECTION (level-1)...")
            ext_count = load_spec_has_section(db, extensions)
            print(f"  Created {ext_count} hasSection edges")
            print()
            # Required MATCH links must cover the selected source before committing.
            # Release nodes are optional for TS releases outside selected TDoc meetings.
            def target_count(items, key):
                return sum(1 if isinstance(item.get(key), str) else len(item.get(key, []))
                           for item in items)
            expected = {
                "IN_RELEASE_OF": (inrel_count, len(extensions)),
                "BELONGS_TO_SPEC": (belong_count, len(sections)),
                "PARENT_SECTION": (hier_count, sum("parentSection" in sec for sec in sections)),
                "TABLE_IN_SECTION": (tbl_link, sum("tableInSection" in table for table in tables)),
                "FIGURE_IN_SECTION": (fig_link, sum("figureInSection" in figure for figure in figures)),
                "REFERENCES_SECTION": (ref_count, target_count(sections, "referencesSection")),
                "HAS_SECTION": (ext_count, target_count(extensions, "hasSection")),
            }
            missing = {name: pair for name, pair in expected.items() if pair[0] != pair[1]}
            if missing:
                raise RuntimeError(f"TS structure required relationships differ from input: {missing}")
            db.commit()

    finally:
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
    print("=" * 70)


if __name__ == "__main__":
    main()
