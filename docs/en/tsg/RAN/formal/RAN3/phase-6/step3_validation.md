# Phase 6, Step 3: Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-6/step3_validation.md)

## Overview

After loading the Qdrant vector index, validate the data and search. The four validators live under `scripts/tsg/RAN/formal/RAN3/phase-6/validation/`.

| Level | Script | Scope | Result file |
|---|---|---|---|
| 1 | `01_validate_data_integrity.py` | Parsed `chunks.json` inputs | `level1_integrity_{timestamp}.json` |
| 2 | `04_validate_search.py` | Qdrant semantic search | `cq_search_results.json` |
| 3 | `02_validate_metadata_filters.py` | Qdrant payload filters | `level3_filter_validation_{timestamp}.json` |
| 4 | `03_validate_kg_consistency.py` | Neo4j–Qdrant comparison | `level4_kg_consistency_{timestamp}.json` |

Results are saved in `logs/tsg/RAN/formal/RAN3/phase-6/`. Check all four scopes separately against your selected sources and run outputs.

---

## Level 1: Data integrity

The validator reads all `chunks.json` under `vectordb/parsed/tdocs/RAN3/` without querying Qdrant.

| Check | PASS condition |
|---|---|
| Reading | Every document and file is readable and verifiable, and at least one document and one chunk are checked |
| Required fields | Root `tdocNumber`, `meetingId`, `metadata`, `chunks`; metadata `tdocNumber`, `meetingId`, `source`, `type`, `agendaItem`, `title`; chunk `chunkIndex`, `sectionTitle`, `content`, `tokenCount`, `chunkId` |
| chunkId | No duplicate chunk IDs |
| Token range | Chunks below 100 tokens and those above 2,000 each make up less than 5% |
| File references | At least 95% of referenced figure and table files exist, with all additional files present for each multi-part figure |

A failed check yields FAIL and exit code 1. The design specification does not explain the 95% threshold for figure and table files.

---

## Level 2: Competency-question retrieval

When a competency question (CQ) is marked `label_review_required`, the validator preserves its hits, returns `UNVERIFIED_LABELS`, sets `recall_at_k` to null, and excludes it from PASS. Interpret the metrics and type-specific PASS rules against the labels and scope used. Expected TDoc recall per question and the fraction of questions that pass are distinct metrics.

The validator uses questions, filters, expected TDocs, and `recall_threshold` from `cq_test_dataset.json`. `topic_search` and `comparison` pass with one or more expected hits. Other types pass if all expected TDocs are found and report PARTIAL for some matches. `expect_empty` explicitly expects no hits. Any FAIL or `UNVERIFIED_LABELS` fails the run. Review reported PARTIAL outcomes against the completion criteria.

---

## Level 3: Metadata filters

The default check samples up to 100 payloads without vectors. It creates single-field positives from observed organizations, meetings, agenda items, releases, and types. Multi-field positives use combinations observed on one document. Negative cases use unobserved values and expect zero hits. It also checks payloads of up to ten single-field or five multi-field results.

PASS requires at least one observed positive case and every case passing. Unsupported sampled fields are recorded in `sample_support.unsupported_fields`. The process exits with code 1 if there are no positives, a positive returns EMPTY, or a positive count has an empty returned sample. Coverage uses a separate sample of up to 1,000 payloads. Set `--collection` to override the WG's registered `tdoc_chunks` collection. Use `--historical-fixtures` to run the old fixed set of 19 single-field and five multi-field cases.

---

## Level 4: Compare Neo4j and Qdrant

The validator uses the first 1,000 points returned by a collection scroll.

| Check | PASS condition |
|---|---|
| Presence | At least 95% of sampled TDocs exist in Neo4j |
| Metadata agreement | No sampled `type` is different from Neo4j or missing in Qdrant. Discrepancies in `source`, `release`, and `agendaItem` are counted separately |
| Coverage | At least 95% of R3- TDocs in Neo4j exist in Qdrant |

All three must pass for exit code 0. The design specification does not explain the 95% thresholds. The sample uses scroll order rather than random selection.

### Historical KG comparison

These previous sample and coverage results are separate from current runs on your own PC.

| Metric | Recorded value |
|---|---|
| Presence | 100% |
| `type` discrepancies | 362 out of 953 sampled TDocs, attributed to the parser values observed in Level 3 |
| `source`, `release`, and `agendaItem` discrepancies | 0–2 |
| Coverage | 97.23% (1,677 TDocs only in Neo4j) |

---

## Run the checks

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/01_validate_data_integrity.py
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/02_validate_metadata_filters.py
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/03_validate_kg_consistency.py
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/04_validate_search.py
```

`--wg` selects the WG and the parsed input, dataset, and result paths. Metadata and KG checks use the WG registry's collection by default and support overriding it with `--collection`. The KG endpoint comes from `axis.bolt_uri(wg)`. Verify the WG, collection, and connection before running.

---

## Related documentation

- [Phase overview](README.md)
- [Design specification](design-spec/tdoc_vectordb_specs(Tdoc).md)
