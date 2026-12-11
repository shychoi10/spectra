# Phase 6 Step 3 — Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-6/step3_validation.md)

## Overview

Four scripts under `scripts/tsg/RAN/formal/RAN2/phase-6/validation/` verify data quality and retrieval after loading Qdrant.

| Level | Script | Checks | Report |
|---|---|---|---|
| 1 | `01_validate_data_integrity.py` | Parsed `chunks.json` files | `level1_integrity.json` |
| 2 | `04_validate_search.py` | Semantic search in Qdrant | `cq_search_results.json` |
| 3 | `02_validate_metadata_filters.py` | Qdrant payload filters | `level3_filter_validation.json` |
| 4 | `03_validate_kg_consistency.py` | Neo4j and Qdrant consistency | `level4_kg_consistency.json` |

The reports are written under `logs/tsg/RAN/formal/RAN2/phase-6/`. Levels 1, 3, and 4 replace the same file when rerun and record a run timestamp in the JSON. Replacement is atomic after writing, so a failed write preserves the previous report. Level 3 and 4 figures below are historical read-only observations. Run the [commands below](#run) for your current PC and check the timestamp and judgment in its JSON.

---

## Level 1 — Data integrity

The validator reads every `chunks.json` under `vectordb/parsed/tdocs/RAN2/`. It does not use Qdrant.

| Check | PASS condition |
|---|---|
| Readability | At least one document and one chunk were checked, and no files or documents were unreadable or could not be checked |
| Required fields | Root fields `tdocNumber`, `meetingId`, `metadata`, `chunks`. Metadata fields `tdocNumber`, `meetingId`, `source`, `type`, `agendaItem`, `title`. Chunk fields `chunkIndex`, `sectionTitle`, `content`, `tokenCount`, `chunkId` |
| chunkId | Zero duplicates |
| Token range | Chunks below 100 or above 2,000 tokens account for less than 5% each |
| File references | At least 95% of files referenced by figures and tables exist, and no second or subsequent file of a figure is missing |

Any failed check yields FAIL and exit code 1. The design specification does not explain the 95% threshold for figure and table references.

---

## Level 2 — Semantic search CQs

The current validator preserves results for CQs marked `label_review_required` and records `UNVERIFIED_LABELS` instead of judging them. In that case `recall_at_k` is null and the CQ does not count as PASS. Interpret the figures and rules below alongside the labels and scope used for that run. The proportion of expected TDocs found for each question (`recall_at_k`) is distinct from the proportion of questions that pass.

The default scoped dataset is `cq_test_dataset.json`. The full-scope dataset is `cq_test_dataset_full.json`. Each contains six CQs.

| Dataset | Search scope | Expected TDocs |
|---|---|---|
| Scoped | `meetingId = RAN2#130` filter | Five per CQ |
| Full-scope | No filter | Five per CQ |

Both datasets omit `cq_type` and `recall_threshold`, so the validator defaults to `topic_search` and the top 10 results. Finding one or more reviewed expected TDocs yields PASS. Finding none yields FAIL. An empty expected TDoc list or a `label_review_required` flag yields `UNVERIFIED_LABELS` with null `recall_at_k` and does not count as PASS.

For your run, check `metadata.validation_date`, `metadata.collection`, `summary`, and per-question `results` in `cq_search_results.json`. The default command below uses the scoped dataset. Review both the search scope and the review status of the expected labels.

---

## Level 3 — Metadata filters

Qdrant runs 19 single filters (4 source, 4 meetingId, 4 type, 3 release, and 4 agendaItem) and five combined filters. The validator checks whether results exist and whether sampled payloads match each filter, using 10 for single and five for combined filters. Five single-filter negative cases use nonexistent company, meeting, agenda, release, and type values. These pass when they return no results. For other cases, zero results are reported separately as EMPTY. The summary is PASS only when every case passes. Otherwise, it is PARTIAL and exits with code 1. Field coverage, meaning the share of payloads with a value, is reported separately.

During the earlier lookup, `ran2_tdoc_chunks` had 1,138,334 points and returned zero for the `LS in` type, which yielded EMPTY and an overall PARTIAL. All five negative cases returned zero and the other cases returned results.

`LS in` follows the design specification and the Phase 1 KG `Tdoc.type` read by `qdrant/02_load_qdrant.py`. The earlier RAN2 KG had 4,813 TDocs with `type = 'LS in'`, while the collection contained the parser's values `LS_in`, `LS_out`, `report`, `discussion`, `CR`, and `draftCR`. Payloads from the previous loading method remained at that point. The available updates were reloading with `02_load_qdrant.py` or running `qdrant/03_update_metadata.py`. After an update, rerun Level 3 and check the timestamp and result in `level3_filter_validation.json`.

---

## Level 4 — Compare Neo4j and Qdrant

The first 1,000 points in collection scroll order make up the sample.

| Check | PASS condition |
|---|---|
| Presence | At least 95% of sampled TDocs appear in Neo4j |
| Metadata match | Zero TDocs with a different `type` than Neo4j and zero TDocs without `type` in Qdrant. `source`, `release`, and `agendaItem` mismatches are counted but do not affect the judgment |
| Coverage | At least 95% of Neo4j R2- TDocs appear in Qdrant |

Exit code 0 requires all three conditions. The design specification does not explain the 95% threshold. The sample comes from the start of scroll order and is not random.

The previous read-only run recorded the following results and yielded FAIL. To check the current collection, rerun Level 4 and read the timestamp and status in `level4_kg_consistency.json`.

| Check | Result |
|---|---|
| Presence | 100% |
| `type` mismatch | 152 of 845 sample TDocs due to the parser values described in Level 3 |
| `source`, `release`, and `agendaItem` mismatches | 0–2 |
| Coverage | 96.60%, with 4,232 TDocs found in Neo4j only |

---

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/01_validate_data_integrity.py
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/02_validate_metadata_filters.py
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/03_validate_kg_consistency.py
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/04_validate_search.py
```

All four scripts fix their WG through a module constant and accept no `--wg` flag. The collection is `ran2_tdoc_chunks`. Script 03 connects to RAN2 Neo4j on Bolt port 7688 unless `NEO4J_URI` specifies an address.

---

## Related documents

- [Overview](README.md)
- [Design specification](design-spec/tdoc_vectordb_specs(Tdoc).md)
