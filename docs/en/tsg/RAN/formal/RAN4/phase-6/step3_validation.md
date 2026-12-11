# RAN4 Phase 6, Step 3 — Validate TDocs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-6/step3_validation.md)

The four scripts in `validation/` check parse outputs, search, payload filters, and graph links. They save reports under `logs/tsg/RAN/formal/RAN4/phase-6/`. Use the report that matches your input scope and run time.

| Check | Script | What to verify |
|---|---|---|
| Parse integrity | `01_validate_data_integrity.py` | Documents, chunks, required fields, token distribution, and references to figure and table files |
| Search CQs | `04_validate_search.py` | Queries, filters, expected TDocs, reviewed labels, and actual results |
| Payload filters | `02_validate_metadata_filters.py` | Positive, negative, and combined cases built from real payloads |
| Graph links | `03_validate_kg_consistency.py` | Identifiers, types, and coverage across Neo4j and Qdrant for the selected WG |

## Decision criteria and scope

The parse check requires at least one document and at least one chunk, with no read errors or defects in required values. `chunkIndex` and `tokenCount` are checked for integer ranges. Boolean values are not accepted as integers. The check covers the proportion of figure and table files that exist and the paths to additional files. The stored `tokenCount` distribution is separate from a fresh count using the encoder.

For query types with ordinary expected result lists, the check reports PASS for a hit rate of at least 0.5, PARTIAL for a lower nonzero rate, and FAIL when there are no hits. Mark intentionally empty results as `expect_empty`. An empty expected list or `label_review_required` yields `UNVERIFIED_LABELS`, which does not count as PASS. Distinguish the hit rate against each question’s expected set from the proportion of questions that pass.

The filter check builds cases using supported fields in the actual collection payload. It fails if positive results or the accuracy sample are empty, or if there is no positive case to check. `--historical-fixtures` uses a separately preserved list of fixed cases. Sample coverage figures and pass criteria are distinct.

The graph check uses the WG registry to find the address and refuses configurations that point to another WG’s port. The results record the checked sample and the link status for each field. Checking existence and types is not a full validation of the underlying source meaning.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/validation/01_validate_data_integrity.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/validation/04_validate_search.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/validation/02_validate_metadata_filters.py
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/validation/03_validate_kg_consistency.py
```

Run the checks sequentially. For a failure, compare the original document, chunks, metadata, filters, and expected values, then rerun the same scope. See [Step 1](step1_parsing.md) and [Step 2](step2_loading.md) for parsing and loading.
