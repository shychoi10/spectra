# Step 3 — CQ Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-3/step3_validation.md)

## Overview

Validate the RAN1 technical specification structure graph (Phase 3) by running direct Cypher queries for 53 competency questions (CQs, dataset v3.1). Of these, 45 are based on engineering personas and eight cover the Step 8 Entity Layer.

## Release-aware validation layers

| Validation layer | Stage and tool | Recorded status |
|------|------|------|
| **Release Integrity (R1–R5, JSON-LD)** | Stage 4 — `validate_ts_jsonld.py` §10.1b | PASS |
| R1 requires the release token in sectionId; R2 matches the release of belongsToSpec to sectionId without cross-release contamination; R3 checks specNumber; R4 checks for cross-release reference leakage; R5 compares `specInRelease` and `specRelease` and requires `specVersion` from the cover | | |
| **Cypher for 53 CQs (Neo4j)** | After reloading the release-keyed graph | 53/53 PASS: 45 base and eight Step 8 questions |

> R1–R5 validate release-aware JSON-LD without writing to it. R6 (`referencesSpec`) is not applicable because RAN1's generator does not emit `referencesSpec`. Run CQs against Neo4j after loading the release-keyed graph.

The runner applies guard checks and counts a question as PASS when it returns a result row and meets additional result conditions declared by the dataset. It exits with code 0 if every CQ passes and code 1 on NO_DATA, FAIL, or ERROR. Interpret aggregate values against the question's criteria.

## Stage

| Stage | Work performed | Recorded status |
|-------|------|------|
| 3-1 | Direct Cypher for 53 CQs (45 base plus eight Step 8) | 53/53 PASS |

## Tooling

| Component | Tool |
|-----------|------|
| Direct Cypher | Neo4j Python driver |

## Recorded results

| Metric | Result |
|------|------|
| PASS | 53 (100%) |
| NO_DATA | 0 (0%) |
| FAIL | 0 (0%) |
| **Query success rate** | **100%** |

## Recorded results by category

| Category | Description | CQs | Result |
|----------|------|--------|------|
| TS structure navigation | Section hierarchy and breadcrumbs | 8 | 8/8 PASS |
| TS references | References between specifications | 7 | 7/7 PASS |
| CR–TS change tracking | CR to Spec and `clausesAffected` | 8 | 8/8 PASS |
| Resolution–TS decisions | Resolution to CR to Spec; CQ026 matches the TS number in the decision body | 7 | 7/7 PASS |
| Technical keyword search | Search section headings | 7 | 7/7 PASS |
| Integrated analysis | Company contributions, release changes, and trends | 8 | 8/8 PASS |
| CQ_Step8_* | Entity counts, `definedInSection`, Feature relationships, `disjointWith`, granularity, key IE reference values, LTM capability, and Feature parity | 8 | 8/8 PASS |
| **Total** | | **53** | **53/53 (100%)** |

> CQ026 asks which agreements related to 38.213 still had TBD markers at the time of the decision. It matches `38.213` in the decision text only when neither neighboring character is a digit or period. Check later decisions, CRs, and specification documents to see whether each issue was resolved. Decisions predating a CR can be missed by traversing Agreement → CR → Spec alone. If the parser includes the next discussion item in the decision body, unrelated references and TBD markers can leak into the result. Confirm the decision boundary and the relevant body text using your local source documents.

## CQ dataset design

### Version

v3.1, with 45 base questions and eight Step 8 questions designed around user personas.

### Personas

| Persona | Needs |
|----------|----------|
| Hardware or software engineer | Navigate TS sections and retrieve related tables and figures |
| Standards engineer | Trace changes from CRs to TS and analyze cross-TS references |
| Strategy or planning specialist | Examine release trends and company contributions |
| Intellectual property specialist | Follow decisions from resolutions through CRs to the TS |

### Design principles

1. **Section hierarchy.** Support breadcrumbs and parent or child navigation.
2. **Cross-references.** Trace references between TS documents.
3. **Phases 1 and 2.** Link CRs to TS and follow Resolution-to-CR-to-TS paths.
4. **Keyword search.** Use technical keywords in section titles.
5. **Public terminology.** Phrase questions as natural language rather than internal IDs.

### Sample question types

| Type | Example question |
|------|----------|
| Navigation | Which subsections belong to Section 5.1.3 of TS 38.214? |
| Reference analysis | Which sections in other TS documents are referenced most often by TS 38.213? |
| Change tracking | Which CRs modify Section 6.3.1 of TS 38.211? |
| Decisions | Which TS sections are referenced by MIMO resolutions? |
| Keywords | Which section titles include positioning? |

## Script

| Script | Purpose | Order |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN1/phase-3/validation/01_validate_cq_cypher.py` | Run direct Cypher validation | First |

The direct Cypher runner is the current validation path. See [AGENTS.md](../../../../../reference/AGENTS.md) §1.2 for the scope of model use.

## Run

```bash
# 1. Validate the CQs with Cypher
python3 scripts/tsg/RAN/formal/RAN1/phase-3/validation/01_validate_cq_cypher.py

```

## Runtime records

| File | Description |
|------|------|
| `logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json` | v3.1 dataset (45 base plus eight Step 8 CQs). `metadata.total_cqs` still gives the base count of 45. |
| `logs/tsg/RAN/formal/RAN1/phase-3/cq_cypher_results.json` | Direct Cypher results |

## Related documents

- [Phase 3 overview](README.md)
- [Step 1 — TS parsing](step1_ts_parsing.md)
- [Step 2 — Neo4j loading](step2_neo4j_loading.md)
- [TS Structure Ontology specification and deployment guide](../../../../../common/process/internal_ontology_guide.md) ([formal schema](../../../../../../../ontology/schema/tdoc-ontology.ttl))

## Change history

| Date | Change |
|------|----------|
| 2026-01-31 | Designed v3.0 with 45 CQs in six categories. |
| 2026-01-31 | Direct Cypher 45/45 PASS (100%). |
| 2026-06-10 | Release Integrity R1–R5 passed at the JSON-LD layer. R6 was outside RAN1 because it emits no `referencesSpec`. Stage 5 replaced the Neo4j data, yielding 3,942 release-keyed Sections and five passing gates, then reran the 53 CQs (53/53 PASS). Qdrant reload was deferred under §3.6. |
| 2026-09-23 | Strengthened R5 so a Spec node fails when `specVersion` cannot be read from the cover, replacing unverified or warning-only behavior. Fixed `ts_cover_metadata._find_doc` to use both slots like the body parser. It had looked only in `source` and missed derived conversions of `.doc` source documents. |
| 2026-10-14 | Corrected CQ013 (reference density by TS): after OPTIONAL MATCH, `count(*)` counted null rows for TS with zero references, so it was replaced by `count(src)` (38.201 changed from one to zero). Replaced the section ID prefix test with `BELONGS_TO_SPEC` so a prefix such as `38.101` cannot include `38.101-1` sections, without changing current RAN1 results. CQ012 (cross-reference pairs for 38.213) received the same relationship-based match and now selects the latest release and sorts by section number. Previously five releases produced 106 rows for 29 unique pairs and returned an unordered first 20. Rerun: 53/53 PASS. |
