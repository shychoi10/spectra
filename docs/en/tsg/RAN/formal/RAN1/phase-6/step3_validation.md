# Phase 6 Step 3 — Validation

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-6/step3_validation.md)

## Overview

After loading Qdrant, validate data quality and search behavior with the four scripts under `scripts/tsg/RAN/formal/RAN1/phase-6/validation/`.

| Level | Script | Input | Result file |
|-------|--------|-------|-------------|
| 1 | `01_validate_data_integrity.py` | Parsed `chunks.json` | `level1_integrity_{timestamp}.json` |
| 2 | `04_validate_search.py` | Qdrant semantic search | `cq_search_results.json` |
| 3 | `02_validate_metadata_filters.py` | Qdrant payload filters | `level3_filter_validation_{timestamp}.json` |
| 4 | `03_validate_kg_consistency.py` | Compare Neo4j and Qdrant | `level4_kg_consistency_{timestamp}.json` |

All result files go under `logs/tsg/RAN/formal/RAN1/phase-6/`. This page distinguishes the checks themselves from earlier read-only observations of the collection. For the status of saved results and retesting, see the [overview](README.md#validation).

---

## Level 1 — Data integrity

Walk the TDoc directories by meeting under `vectordb/parsed/tdocs/RAN1/` and read `chunks.json`. Missing files count as read errors. This check does not query Qdrant.

| Check | PASS condition |
|-------|----------------|
| Read | Every document and file was readable and checkable, with at least one document and one chunk validated |
| Required fields | The root has `tdocNumber`, `meetingId`, `metadata`, and `chunks`. Metadata has `tdocNumber`, `meetingId`, `source`, `type`, `agendaItem`, and `title`. Each chunk has `chunkIndex`, `sectionTitle`, `content`, `tokenCount`, and `chunkId` |
| chunkId | Every ID is a nonempty, unique string. `chunkIndex` is an integer of at least 1 and `tokenCount` is a nonnegative integer. Booleans are invalid for both |
| Token range | No chunk has empty text or `tokenCount = 0`. Less than 5% of chunks are below 100 tokens, and less than 5% are above 2,000 |
| File references | The files for at least 95% of the indexed figures and 95% of the indexed tables exist. Every nonempty figure `filePath` and every `moreFilePaths` entry points to a real file inside the extraction directory |

Any failed check returns FAIL and exit code 1. The design Spec does not explain the 95% threshold for figures and tables.

---

## Level 2 — CQ semantic search

The current validator preserves search results for a CQ marked `label_review_required` and reports `UNVERIFIED_LABELS`. It sets `recall_at_k` to null and excludes the question from PASS. Read the numbers and type-specific rules in the context of the labels and search scope of that run. The fraction of expected TDocs retrieved for a question (`recall_at_k`) differs from the overall fraction of questions that passed.

| Validation item | Criteria | Results |
|-----------------|----------|---------|
| 13 CQ questions | Match the expected TDocs according to question type, as described below | See the stored results and decisions under “CQ search results” in the [overview](README.md) |

For each question the script evaluates the first `recall_threshold` results. The existing dataset uses 10, 15, or 20, and the default is 10. A topic_search or comparison question passes if at least one expected TDoc appears. Other types pass if all expected TDocs appear, and report PARTIAL if only some appear. An edge case with no expected TDocs and `expect_empty=true` passes when the results are empty and fails otherwise. The decision is `UNVERIFIED_LABELS` if the expected list is empty without that flag, or the question has `label_review_required`. Any FAIL or `UNVERIFIED_LABELS` returns exit code 1. Recall per question is the fraction of expected TDocs found. The script does not apply a common 90% pass threshold to all CQs. It stores only the top five hits for each question. Search errors are recorded as `ERROR` and counted in the FAIL total. The finished JSON atomically replaces the old file, which remains if writing fails or is interrupted. The script closes the Qdrant connection on exit.

Specify the meeting for expected TDocs, and use a meeting filter together with an agenda filter. The same agenda number can cover different topics across meetings. For example, RAN1 item 9.4.1 covered unlicensed sidelink at #109, Ambient IoT physical channel modulation at #120, #120b, and #121, and coverage enhancement at #124 and #124b. The five expected TDocs for VDB-CQ-008 all belong to 9.4.1 at RAN1#121, so the query includes `meetingId = RAN1#121`. The three expected TDocs for VDB-CQ-012 cover item 9.15.5 at RAN1#120, #120b, and #121, one per meeting. The question lists all three meetings.

---

## Level 3 — Metadata filters

Apply 19 single filters (four source, four meetingId, four type, three release, and four agendaItem) and five combined filters to Qdrant. Check whether results exist and whether sampled payloads, 10 for single filters and five for combined ones, match the filters. Five of the single filters use a nonexistent company, meeting, agenda item, release, or type. They pass only when the search returns nothing. A zero-result response to any other filter is counted separately as EMPTY. The overall result is PASS only if every case passes. Otherwise it is PARTIAL with exit code 1. The check measures field coverage, the proportion of payloads with values, without using it for the verdict.

During an earlier read-only check, the `ran1_tdoc_chunks` collection held 935,623 points. The type case `LS in` returned nothing and was marked EMPTY, so the overall result was PARTIAL. The five cases expected to be empty returned no hits. All other cases returned results.

`LS in` is the test value that matches the design Spec and the Phase 1 `Tdoc.type` which the loader `qdrant/02_load_qdrant.py` reads from the knowledge graph. At the time, RAN1's graph contained 1,906 TDocs with `type = 'LS in'`, but the collection had parser-assigned values such as `LS_in`, `LS_out`, `report`, `discussion`, `CR`, and `draftCR`. For example, `R1-2407454` had the graph value `draftCR` in `chunks.json` under `metadata.type` but the parser value `CR` in its Qdrant payload. The collection still held payloads from the former load method. Reloading with `02_load_qdrant.py` or updating with `qdrant/03_update_metadata.py` were the available corrections. The [overview](README.md#validation) distinguishes the later distribution of types from the status of Level 3 retesting.

---

## Level 4 — Compare Neo4j and Qdrant

Read the first 1,000 points in Qdrant scroll order and check the following.

| Check | PASS condition |
|-------|----------------|
| Presence | Neo4j contains at least 95% of sampled TDocs |
| Metadata match | Zero TDocs with a `type` different from Neo4j and zero TDocs missing `type` in Qdrant. The script counts differences in `source`, `release`, and `agendaItem` without using them to determine the verdict |
| Coverage | Qdrant contains at least 95% of R1- TDocs in Neo4j |

Exit code 0 requires all three checks to pass. The design Spec does not give a rationale for the 95% threshold. The sample is the start of the scroll order, rather than a random selection.

The earlier read-only comparison recorded the following results and returned FAIL. The [overview](README.md#validation) distinguishes later collection state from Level 4 retesting.

| Check | Value |
|-------|-------|
| Presence | 100% |
| `type` differences | 99 of 985 sampled TDocs, because of the parser values discussed in Level 3 |
| `source`, `release`, and `agendaItem` differences | 0–2 |
| Coverage | 93.89% (7,775 TDocs found only in Neo4j) |

See “Documents not loaded” below for the reasons TDocs appeared only in Neo4j.

---

## TDoc number normalization

TDoc folders in the corpus sometimes contain characters outside the number. Using the full folder name as a TDoc number could prevent the document from linking to its `Tdoc` node. Parser 03 derives the number from the folder name using only `tdoc_number_of` in `scripts/common/common/tdoc_number.py`. Its docstring describes what gets normalized or removed, including leading and trailing spaces, `%20`, invisible formatting characters, Unicode dashes, final periods, lowercase prefixes, and underscore separators. It normalizes to a number such as `R1-2408529` only when the whole name fits the prefix-and-number pattern. Names with a revision marker or title suffix stay unchanged. If multiple folders in the same meeting resolve to the same number, the first in sort order (the canonical name) receives the number and script 03 skips the others as duplicates.

The output folder name, `tdocNumber` in `chunks.json`, and chunkId all use the normalized number. There is no separate renaming step after parsing.

| Item | Value |
|------|-------|
| TDoc folders in the RAN1 corpus | 126,073 |
| Folders whose normalized number differs from the name | 25 (23 trailing spaces, one trailing period, one lowercase prefix) |
| Of those, folders with another folder resolving to the same number | 6 |

**Check** — `scripts/common/data-integrity/check_tdoc_identifier_hygiene.py` verifies that the output folder names, `tdocNumber`, and chunkId do not change when processed with the same rule.

---

## Reload Qdrant

A change in the numbering rule changes chunk IDs, so reload the collection.

```bash
PYTHONUNBUFFERED=1 python3 scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py --recreate
```

The collection rebuilt during the move to local embeddings contained 935,623 points. The `ran1_tdoc_chunks` row in the migration record `logs/common/reembedding/local-space-migration/ledger.md` documents the load check. See the [overview](README.md#most-recent-recorded-state) for the later collection totals.

---

## Documents not loaded

An earlier review examined each of the 7,714 RAN1 TDocs absent from Qdrant. Most either used an excluded format (pptx, xlsx, or pdf) or could not be downloaded from the 3GPP server. The loader subsequently added the 21 documents it had missed.

See “Why some documents were not loaded” in the [overview](README.md) for the differences between original and parsed documents.

---

## Commands

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/01_validate_data_integrity.py
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/02_validate_metadata_filters.py
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/03_validate_kg_consistency.py
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/04_validate_search.py
```

Script 02 uses fixed historical RAN1 filter samples and supports `--wg RAN1`. Script 03 uses `--wg` to select the Neo4j address and TDoc prefix from the `axis` registry. It chooses the Qdrant collection from `--collection`, then the `QDRANT_COLLECTION` environment variable, then the selected group's `tdoc_chunks` registry value. Script 04 uses `--wg` for dataset and result paths, and `--collection` for the collection to check.

Scripts 02 and 03 also replace result JSON atomically and close the connections used for validation. These commands inspect the live services. Keep the new results separate from previous observations.

---

## Related pages

- [Overview](README.md)
- [Design Spec](design-spec/tdoc_vectordb_specs(Tdoc).md)
