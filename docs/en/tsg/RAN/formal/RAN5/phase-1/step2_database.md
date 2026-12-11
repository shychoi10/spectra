# Step 2: Load the Database

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-1/step2_database.md)

## Overview

Load the RAN5 Phase 1 JSON-LD instances built in Step 1 into Neo4j.

## Environment

| Setting | Value |
|---------|-------|
| Neo4j | 5.26.0 + APOC |
| Container | `neo4j-tdoc-ran5` |
| HTTP port | 7478 |
| Bolt port | 7691 (`bolt://localhost:7691`) |
| Authentication | User `neo4j` with `NEO4J_PASSWORD` from the repository root `.env` |
| Data volume | `neo4j-ran5_neo4j-ran5-data` (Compose name `neo4j-ran5-data`) |

The configuration is defined in `scripts/tsg/RAN/formal/RAN5/phase-1/neo4j/docker-compose.yml`. The configuration uses Neo4j's default heap settings.

## Load Procedure

`neo4j/01_load_kg.py` loads nine JSON-LD files with Cypher `MERGE`. It uses `apoc.load.json` to read the output directory mounted read-only in the container (`JSONLD_BASE`). The node labels are `Tdoc`, `Meeting`, `AgendaItem`, `WorkItem`, `Contact`, `Spec`, `Company`, `WorkingGroup`, and `Release`. JSON-LD instances with `@type` of `tdoc:CR` or `tdoc:LS` also get the corresponding label, `CR` or `LS`.

## Loading Results

The counts below preserve an earlier RAN5 Neo4j baseline before the seven source supplements. For those supplements and the current reconciliation procedure, see [Source Supplements and Identity Checks](README.md#source-supplements-and-identity-validation). The same database also contains data loaded by Phases 2–5 and incremental updates from Phases 10 and 11. See [Step 1](step1_ontology.md) and “Spreadsheet Baseline Counts” in the README for the Phase 1 JSON-LD counts.

| Metric | Count |
|--------|-------|
| Nodes | 247,121 |
| Relationships | 1,488,988 |

### Phase 1 Node Counts by Label

| Label | Count | Notes |
|-------|-------|-------|
| Tdoc | 65,375 | Same as JSON-LD |
| AgendaItem | 9,248 | 9,246 from JSON-LD and two from `phase-2-backfill` |
| Contact | 327 | |
| WorkItem | 407 | |
| Company | 188 | |
| WorkingGroup | 152 | |
| Spec | 169 | 93 hubs (77 from JSON-LD and 16 created dynamically by Phase 4) and 76 release-keyed variants |
| Meeting | 37 | |
| Release | 13 | |

The 65,375 Tdoc nodes match the JSON-LD, with no `phase-6-backfill` nodes. A further 3,585 `phase-4-backfill` nodes carry the `CR` label without the `Tdoc` label. Phase 4 produced these from change requests absent from the Phase 1 TDoc List. See the [Phase 4 README](../phase-4/README.md). An older load had three pairs of nodes in which a backfill CR shared its number with a Phase 1 Tdoc of type `discussion` (R5-192448, R5-198137, and R5-200241). The current loading procedure reconciles those pairs, leaving no `:Tdoc` node with the same number as a backfill node. See §7 of [Phase 4 Step 2](../phase-4/step2_neo4j_loading.md). Later phases account for the other labels with more nodes than the Phase 1 JSON-LD.

### Phase 1 Relationship Counts by Type

| Relationship type | Count | Notes |
|-------------------|-------|-------|
| SUBMITTED_BY | 87,869 | |
| RELATED_TO | 76,128 | |
| PRESENTED_AT | 65,375 | One per Tdoc |
| BELONGS_TO | 63,396 | |
| TARGET_RELEASE | 61,224 | |
| HAS_CONTACT | 60,519 | |
| MODIFIES | 59,672 | One per CR node (56,087 from JSON-LD and 3,585 from `phase-4-backfill`) |
| IS_REVISION_OF | 18,359 | |
| REVISED_TO | 18,359 | |
| SENT_TO | 432 | |
| CC_TO | 243 | |
| ORIGINATED_FROM | 191 | |
| REPLY_TO | 69 | |
| REPLY_IN | 69 | |
| ORIGINAL_LS | 0 | The 279 `originalLS` references pointed to 211 other WG documents and 68 non-3GPP documents. |

Of the 155 `replyTo` and 24 `replyIn` entries, only those with a target in the RAN5 graph become relationships. The others refer to LS documents in other WGs.

### Multivalued Relationships

The loader handles multiple values for `revisedTo` and `replyTo` with `CASE WHEN ... IS :: LIST<ANY>` and `UNWIND`.

| Relationship | TDocs with multiple targets |
|--------------|-----------------------------|
| REVISED_TO | 6 |
| REPLY_TO | 0 |

In the JSON-LD, 29 TDocs have two or more `replyTo` values, but none have two or more targets in the RAN5 graph.

### Required Relationship Checks

| Relationship | Missing | Explanation |
|--------------|---------|-------------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 1,979 | 1,979 TDocs without `belongsTo` in JSON-LD (1,739 CR, 225 Tdoc, and 15 LS). |
| HAS_CONTACT | 4,856 | 4,856 TDocs without `hasContact` in JSON-LD (4,400 CR, 413 Tdoc, and 43 LS). |
| MODIFIES (CR) | 0 | All 56,087 JSON-LD CR instances and all 3,585 `phase-4-backfill` CR nodes have `MODIFIES`. |

## Run the Loader

Run the commands below from the repository root. The parentheses limit the directory change to the subshell, so you can follow with the CQ check in the same terminal.

```bash
(
# Start Neo4j
cd scripts/tsg/RAN/formal/RAN5/phase-1/neo4j || exit 1
docker compose --env-file ../../../../../../../.env up -d || exit 1

# Load the graph from neo4j/ in the subshell.
python3 01_load_kg.py
)
```

## CQ Validation

RAN5 runs the CQ checks in Step 2, as do RAN1 and RAN2. The script executes the 25 Cypher queries in the CQ dataset directly against RAN5's Neo4j instance (`bolt://localhost:7691`).

### File Locations

- Question dataset: `logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json`
- Results: `logs/tsg/RAN/formal/RAN5/phase-1/cq_cypher_results.json`
- Validator: `scripts/tsg/RAN/formal/RAN5/phase-1/validation/01_validate_cq_cypher.py`
- Query reference checks: `scripts/tsg/RAN/formal/common/cq_anchor_guard.py`

### Result Criteria

The validator runs each CQ and counts rows. The minimum count is `expected_min_rows` in the dataset, or 1 if the field is omitted.

| Result | Condition |
|--------|-----------|
| PASS | The row count meets the threshold and the query contract and returned column checks pass. A minimum of zero permits zero rows. |
| WARN | At least one row is returned but the row count is below the minimum. |
| FAIL | The minimum is at least one and no rows are returned, or the query contract or declared column check finds an issue. |
| ERROR | The query raises an exception. |

The reference check (`cq_anchor_guard`) verifies that the graph contains each identifier referenced in the query, such as meeting numbers, TDoc numbers, and release names, and that the labels, relationships, and properties exist in the graph schema. It also applies the common query contract for purposes including specification identity, document roles, and approval evidence. If `nonnull_columns` is declared, every returned row must contain those columns with non-null values. If `nonzero_columns` is declared, the columns must be present and have a truthy value in at least one row. An issue fails the query regardless of its row count. The exit code is 0 only when all 25 checks pass. A WARN also makes the exit code nonzero.

### Recorded Results

| Result | Count |
|--------|-------|
| Total CQs | 25 |
| PASS | 25 |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |

The result file contains only `summary`, `total`, and `results`, without an execution timestamp, Neo4j address, or dataset hash. An earlier review recorded 25 passes when rerunning the tests without writing results. Rerun the same inputs against the selected connection to check the current graph.

### Dataset Structure

The questions fall into seven groups: CQ1-1–1-5, CQ2-1–2-3, CQ3-1–3-3, CQ4-1–4-2, CQ5-1–5-5, CQ6-1–6-5, and CQ7-1–7-2. Individual questions have no `category` field.

The dataset uses different question numbers and wording from the 25 CQs in Step 1 §3 of the [design specification](design-spec/tdoc_ontology_specs(Tdoc_list).md) (CQ1-1–1-9, CQ2-1–2-7, CQ3-1–3-6, and CQ4-1–4-3). The 25/25 result means that the dataset queries met their minimum row counts on the graph at the time. It does not verify the CQs in the design specification.

CQ1-3 asks for details of a particular CR, and CQ4-1 asks for the revision chain of a particular TDoc. Both choose a document from the available data: the highest `tdocNumber` among CRs that modify a specification or among TDocs with revisions. A hardcoded number prefix such as `R5-255` gives an empty result when that number range is absent. A `LIMIT` without sorting can return a different document on another run.

Keep these details in mind when interpreting the results.

- CQ2-1, CQ5-3, CQ6-1, CQ6-2, CQ6-4, CQ6-5, CQ7-1, and CQ7-2 return only `count()` without a grouping key. They return a row even for an aggregate of zero, so a row-count rule alone cannot fail them. Declare conditions such as `nonzero_columns` when the intent is to check aggregate values. Identifier and schema reference checks still apply independently.
- CQ5-1 counts graph nodes by label. CQ6-3 counts all nodes labeled `CR` (59,672). Both include nodes loaded by other phases in the same database, such as the 3,585 CRs from `phase-4-backfill`.

### Run the Validator

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-1/validation/01_validate_cq_cypher.py
```

The script writes the JSON to a temporary file and then atomically replaces the result. Queries run in a READ session, and the driver closes on success, error, or interruption. The validator uses `axis.bolt_uri("RAN5")` and the shared credentials. For a different connection, confirm the selected URI and follow the shared target configuration contract.
