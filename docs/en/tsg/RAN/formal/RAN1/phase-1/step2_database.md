# Step 2. Build the RAN1 database

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-1/step2_database.md)

## Overview

Load the RAN1 TDoc ontology from Step 1 into Neo4j and validate 25 competency questions (CQs) with Cypher. The ontology includes the schema (TBox) and instances (ABox).

Completion markers, environments, counts, and timings are from earlier builds and checks. To run the current procedure, use the commands below and compare the input scope with your execution logs.

## Stages

| Stage | Task | Output | Recorded status |
|-------|------|--------|-----------------|
| 2-1. Load Neo4j with n10s | Use the neosemantics plugin | Result A | Complete |
| 2-2. Load Neo4j with Cypher | Use APOC and direct Cypher | Result B | Complete |
| 2-3. Compare load methods | Select one of the two approaches | Comparison below | Complete |
| 2-4. Validate 25 CQs | Write and run Cypher queries | `cq_cypher_results.json` | Complete |

---

## Stage 2-1. Load with n10s

### Environment

- Neo4j 5.26.0 with APOC and n10s (neosemantics)
- Docker Compose
- Heap: 4 GB

### Results

| Item | Value |
|------|-------|
| Load time | 8.70 seconds |
| Nodes | 125,542 |
| Relationships | 96 (schema relationships only) |
| Loaded triples | 1,734,449 |

### Observed limitations

- The import left JSON-LD URI strings as values rather than translating them into relationships.
- Properties were all stored as arrays, for example `["value"]`.
- The imported graph did not support the relationship traversal needed here.

---

## Stage 2-2. Load with direct Cypher

### Environment

- Neo4j 5.26.0 with APOC
- Docker Compose
- Heap: 2 GB

### Results

| Item | Value | Notes |
|------|-------|-------|
| Load time | About 10 seconds | |
| Nodes | 125,478 (Phase 1 snapshot) | Two reference class duplicates were merged from the 125,480 JSON-LD instances. See the main counts in the [Phase 1 overview](README.md) for later snapshots |
| Relationships | 728,008 (Phase 1 snapshot) | See the main counts in the [Phase 1 overview](README.md) for later snapshots |

### Relationship counts after corrections

| Relationship | Count | Notes |
|--------------|-------|-------|
| SUBMITTED_BY | 152,915 | |
| PRESENTED_AT | 123,677 | |
| BELONGS_TO | 123,677 | |
| HAS_CONTACT | 123,677 | |
| TARGET_RELEASE | 82,626 | |
| RELATED_TO | 78,101 | |
| IS_REVISION_OF | 11,243 | |
| REVISED_TO | 11,092 | **Added** |
| MODIFIES | 10,544 | |
| SENT_TO | 7,598 | |
| ORIGINATED_FROM | 3,316 | **Added** |
| CC_TO | 2,956 | |
| REPLY_TO | 423 | **Added** |
| REPLY_IN | 423 | **Added**, inverse of replyTo under Spec §7 |
| **Recorded total** | **728,008** | +15,254 |

The relationship rows sum to 732,268, which differs from the historical total of 728,008 reported in the table. Both recorded values are retained. For current counts, compute the per-type and overall totals in the same run and compare them.

**Inverse relationship reconciliation.** JSON-LD frequently declares only one direction of `isRevisionOf` and `revisedTo`, or `replyTo` and `replyIn`. Stage 4.16 of `01_load_kg.py` adds the missing inverse. Stage 4.17 reconciles undeclared edges and, for these four relationship types only, accepts an inverse declaration on the destination as supporting evidence. Before this change, the live graph had 434 REPLY_TO and 39 REPLY_IN links, and 155 IS_REVISION_OF links had no inverse. A post-change check recorded REPLY_TO and REPLY_IN at 466 each and REVISED_TO and IS_REVISION_OF at 11,433 each, with no unmatched links and 25/25 Phase 1 CQs passing. A later snapshot had 503 REPLY_TO and REPLY_IN links each and 11,433 REVISED_TO and IS_REVISION_OF links each, with no unmatched links in any direction. These checks are separate snapshots from the Phase 1 table above.

---

## Stage 2-3. Compare and select a load method

### Comparison

| Metric | n10s | Cypher | Outcome |
|--------|------|--------|---------|
| Load time | 8.70 s | 14.19 s | n10s |
| Nodes | 125,542 | 125,478 | Comparable |
| Relationships | 96 | 712,754 ¹ | **Cypher** |
| CQ support | No | Yes | **Cypher** |

> ¹ This is the initial comparison. Adding REVISED_TO, ORIGINATED_FROM, REPLY_TO, and REPLY_IN brought the later reported Phase 1 total to 728,008.

### Selected method: direct Cypher

**Reasons**

1. All 25 CQs depend on relationship traversal.
2. Queries can be optimized in Cypher.
3. Neo4j retains the intended graph structure.

---

## Stage 2-4. Validate 25 CQs with Cypher

### Validation results

| Outcome | Count |
|---------|-------|
| Passed | 25 |
| Warning | 0 |
| Failed | 0 |

**Recorded average query time.** 143.0 ms.

CQ1-2, CQ3-2, and CQ4-3 filter contributions by agenda number. Apply these two rules.

- Agenda numbers mean different things in different meetings. Use that meeting's `agendaDescription` to supply the text in parentheses. At RAN1 #121, 9.1 is AI/ML and 9.2 is NR MIMO Phase 5. At RAN1 #120, 8.1 is maintenance on Rel-18 work items, not coverage. An older dataset used different descriptions at these positions, which made its questions mismatch the returned data.
- Match `a.agendaNumber = 'X' OR a.agendaNumber STARTS WITH 'X.'` to include the agenda number and its descendants. Using only `STARTS WITH 'X'` would make agenda 9.1 in RAN1 #121 match 9.10 through 9.15.x, including XR, NTN, multicarrier, and UE features.

### Results by CQ

These are rows or aggregates from the recorded validation queries. When a user filters by meeting, company, or another value, interpret returned counts using the actual query parameters.

| CQ | Description | Result | Time |
|----|-------------|--------|------|
| CQ1 | Tdocs associated with a work item in a meeting | 78,101 | 113 ms |
| CQ2 | Tdocs associated with an agenda item in a meeting | 123,677 | 107 ms |
| CQ3 | Tdocs submitted by a company | 121,295 | 94 ms |
| CQ4 | Tdocs discussed for a release | 82,626 | 28 ms |
| CQ5 | Approved or agreed Tdocs | 5,447 | 54 ms |
| CQ6 | Tdoc status | 123,677 | 33 ms |
| CQ7 | Purpose of the Tdoc (`For`) | 98,885 | 33 ms |
| CQ8 | Contact for a Tdoc | 982 | 33 ms |
| CQ9 | Agenda list | 1,335 | 30 ms |
| CQ10 | Tdoc revision chain | 11,243 | 44 ms |
| CQ11 | LS senders and recipients | 7,598 | 19 ms |
| CQ12 | LS replies | 3,236 | 43 ms |
| CQ13 | Specifications modified by a CR | 10,544 | 18 ms |
| CQ14 | CR category and impact | 9,396 | 42 ms |
| CQ15 | Deferred Tdocs | 318 | 37 ms |
| CQ16 | Incoming LS list | 1,844 | 78 ms |
| CQ17 | Work item contributions by company | 92,687 | 70 ms |
| CQ18 | Company contributions by agenda | 216 | 95 ms |
| CQ19 | Company contribution counts by work item | 5 rows | 102 ms |
| CQ20 | Adoption rate by company | 5 rows | 147 ms |
| CQ21 | Other companies' contributions to the same agenda | 69M+ | 1,863 ms |
| CQ22 | Leading technology areas by company | 10 rows | 120 ms |
| CQ23 | Contributions across meetings | 10 rows | 146 ms |
| CQ24 | Contribution outcome summary by meeting | 10 rows | 165 ms |
| CQ25 | Tdocs with status `not treated` | 53,884 | 63 ms |

---

## Environment setup

### Docker Compose

The canonical file is `scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/docker-compose.yml`. It uses container `neo4j-tdoc`, Bolt port 7687, and HTTP port 7474. Compose reads `NEO4J_PASSWORD` from the repository root `.env` through `--env-file` and refuses to start when it is empty.

### Run the loader

Stop only the container started for this work. Leave any existing shared instance in its original state.

```bash
# Start the container
cd scripts/tsg/RAN/formal/RAN1/phase-1/neo4j
docker compose --env-file ../../../../../../../.env up -d

# Load the graph
python3 01_load_kg.py

# Validate the CQs. The script resolves the repository root itself.
python3 ../validation/01_validate_cq_cypher.py

# Stop the instance started for this task and allow up to 60 seconds for shutdown
docker compose --env-file ../../../../../../../.env stop -t 60
docker inspect --format '{{json .State}}' neo4j-tdoc
```

After stopping, review shutdown logs and container state. With exit code 137, compare `OOMKilled` and the shutdown logs to distinguish a memory failure from a shutdown timeout. Keep the container and volumes for the next run.

---

## File layout

```
scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/
├── docker-compose.yml          # Neo4j setup
└── 01_load_kg.py             # Selected direct Cypher loader

scripts/tsg/RAN/formal/RAN1/phase-1/validation/
└── 01_validate_cq_cypher.py   # Reference Cypher CQ validator

logs/tsg/RAN/formal/RAN1/phase-1
├── VALIDATION_REPORT.md       # JSON-LD validation output from jsonld/04_validation.py
├── cq_test_dataset.json       # CQ dataset
└── cq_cypher_results.json     # Cypher results for Stage 2-4
```

---

## Related documents

- [Phase 1 overview](README.md)
- [Step 1. Build the ontology](step1_ontology.md)
- [TDoc ontology specification](design-spec/tdoc_ontology_specs(Tdoc_list).md)
