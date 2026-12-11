# RAN1 Phase 7 — TS section text in VectorDB

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-7/README.md)

The pipeline stores section text from eight RAN1 technical specifications in `ran1_ts_sections`. Earlier releases with text that differs from the latest release use separate points. The stored `release` on a latest-edition disk chunk identifies its release-specific Phase 3 Section.

## Inputs and steps

| Step | Input and processing | Script | Details |
|------|----------------------|--------|---------|
| Step 1 | Select the latest-release text from collected documents and split it into section chunks | `ts-parser/01_parse_ts_sections.py` | [Parsing](step1_ts_parsing.md) |
| | Group texts from different releases by SHA-256 to plan additional embeddings | `ts-parser/05_parse_release_sections.py` | |
| Step 2 | Embed and load the latest-edition chunks | `qdrant/01_load_qdrant.py` | [Loading](step2_qdrant_loading.md) |
| | Update the latest-edition payloads and add earlier-release points | `qdrant/02_load_release_points.py` | |
| Step 3 | Run CQ searches, check sampled text against the original documents, and compare KG section IDs | `validation/01_validate_search.py`, `02_spot_check_text.py`, `03_validate_kg_connection.py` | [Validation](step3_validation.md) |

The shared `ts_release_slots` rules select DOCX files from `data/corpus/tsg/RAN/formal/TS/RAN1/source/{specNumber}/Rel-{N}/` and the corresponding `derived/{specNumber}/Rel-{N}/`. When filenames match, the file under `source` takes precedence. Each `chunks.json` records the edition and files it read in `release` and `sourceFiles`. The parser does not use `ontology/input/tsg/RAN/formal/TS/RAN1/` as an input. It covers TS 38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, and 38.291.

## Recorded comparison of parsing and loading

These figures come from a documented read-only comparison. Disk totals came from `vectordb/parsed/ts/RAN1/parse_summary.json` and each TS's `chunks.json`. The Qdrant comparison inspected the payloads of all points. It ran no parser or database writes. Keep the recorded observations about the saved data separate from the review of current code.

| Item | Value |
|------|-------|
| TS documents parsed | 8 |
| Total sections after excluding metadata sections | 981 |
| Void sections / containers | 9 / 150 |
| Sections selected for chunking | 822 |
| Sections split at an estimated 10,000 tokens or more | 17 |
| Sections below that estimate split at the actual token limit | 28 |
| Latest-edition chunks on disk | 1,169 |
| Duplicate chunk IDs / empty text | 0 / 0 |
| Qdrant latest-edition / earlier-release / total points | 994 / 1,057 / 2,051 |
| Latest-edition chunk IDs found only on disk | 175 |
| Latest-edition chunk IDs found only in Qdrant | 0 |
| Latest-edition chunk IDs with mismatched text | 726 |
| Planned additional embeddings / stored earlier-release points | 1,363 / 1,057 |
| Earlier-release chunk IDs found only in the plan | 306 |
| Earlier-release chunk IDs with mismatched text | 864 |

The point count was 2,051 both before and after the read-only comparison. Disk and database chunk counts and texts differed as shown. The current primary loader uses ID existence to decide where to resume with `--resume`. Updating text for an existing ID calls for a separate update or generation replacement.

### Recorded parsing totals by TS

| TS | Sections | Void | Containers | Selected for chunking | Estimated 10K or more | Split at actual limit | Chunks |
|----|----------|------|------------|-----------------------|----------------------|-----------------------|--------|
| 38.201 | 29 | 0 | 5 | 24 | 0 | 0 | 24 |
| 38.202 | 25 | 0 | 6 | 19 | 0 | 0 | 19 |
| 38.211 | 272 | 1 | 78 | 193 | 2 | 1 | 230 |
| 38.212 | 174 | 2 | 20 | 152 | 6 | 4 | 283 |
| 38.213 | 134 | 0 | 7 | 127 | 5 | 10 | 218 |
| 38.214 | 214 | 4 | 19 | 191 | 4 | 13 | 279 |
| 38.215 | 74 | 2 | 2 | 70 | 0 | 0 | 70 |
| 38.291 | 59 | 0 | 13 | 46 | 0 | 0 | 46 |
| Total | 981 | 9 | 150 | 822 | 17 | 28 | 1,169 |

## Text by release

`05_parse_release_sections.py` groups identical text across releases for each section number. Groups that include the latest edition extend `specReleases` on existing points. Other groups become chunks to embed. If a section number recurs in a document split across several files, the parser preserves the `-dupN` identifier. It refuses to save a plan with duplicate chunk IDs.

The stored `vectordb/parsed/ts/RAN1/release-aware/release_groups.json` records 822 latest-edition groups, 861 additional groups, and 1,363 additional chunks. Default searches exclude `releaseAware=true`. A release-specific search requires a separate `specReleases` filter.

The four passing checks recorded in `logs/common/RAN1/release-aware-migration/vdb_report.json` apply to a load with a 1,057-chunk plan. The current code adds a fifth check that compares the number of distinct point IDs in the plan with the number of stored release-aware points. The read-only comparison above found 1,363 planned and 1,057 stored. This code review did not run the formal loading check.

## Validation results and scope of this review

| Check | Observed result |
|-------|-----------------|
| Stored CQ results in the former embedding space | 29/29 PASS |
| Stored CQ results in the local embedding space | 25/29 PASS, 4 FAIL |
| Stored text sample check | 40 PASS, 0 WARN, FAIL, or SKIP. All 45 split-section links were OK |
| Direct matches between section IDs on disk and Phase 3 JSON-LD at the time | 0/822, with 3,949 unique Phase 3 section IDs |
| Direct matches between Qdrant section IDs and Phase 3 JSON-LD at the time | 0/825 |

The CQ and text sample figures summarize stored results, rather than new evaluations. The sample check predates the current parsing totals and cannot establish consistency for every current chunk. The review left the expected search results, pass criteria, and baseline unchanged. The [validation page](step3_validation.md) gives the inputs and decision rules.

## How current code differs from the design

The current parser measures actual encoder tokens with the shared `count_tokens` function. It counts sections with at least 10,000 tokens as `giantSections`, and sections below 10,000 tokens but above the shared HARD_MAX as `hardMaxSections`. The table above reflects the estimates in the prior parsing record, rather than a rerun of the current parser. The review did not remeasure the Qdrant text against the actual token limit.

The “single chunk below 10K” rule in Spec §3.2 and the fixed totals in Appendix A differ from current behavior and disk totals. The current processing rules also enforce the shared HARD_MAX. The rule number for HARD_MAX differs between the shared chunking standards (P7-V11) and this Spec (P7-V15).

The VectorDB section ID is `{specNumber}-{sectionNumber}`, and the Phase 3 release-aware section ID is `{specNumber}-Rel-{N}-{sectionNumber}`. The validator constructs a KG ID from `specNumber` and `release` in the latest-edition `chunks.json` on disk plus the section component of the original `sectionId`. It then looks for an exact match. IDs that already include a release stay unchanged, as do the underlying chunk IDs and Phase 3 identity rules. A missing edition source or contradictory metadata fails the check. The validator cannot infer edition provenance from `specReleases`. The historical 0/822 and 0/825 figures compare the original IDs directly. The review did not measure the whole corpus with the release-aware join. This check covers neither the loaded Qdrant payloads nor alignment with the plan for additional earlier-release points.

A separate procedure classifier adds `classType` metadata. At the time of the comparison, no point in the collection had that field. The review did not run the classifier in write mode.

The [procedure classifier](../../../../../../../scripts/tsg/RAN/formal/common/classification/classify_procedures.py) assigns `Procedure` search metadata to reviewed procedures whose original text chunks, title, and release match. The default mode reads only, and `--apply` updates the payloads.

## Commands and outputs

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/01_parse_ts_sections.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/ts-parser/05_parse_release_sections.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/02_load_release_points.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/01_validate_search.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/02_spot_check_text.py --seed 42
python3 scripts/tsg/RAN/formal/RAN1/phase-7/validation/03_validate_kg_connection.py
```

These commands write outputs or database records, so the review left them unrun. The primary loader's `--recreate` loads a new generation and then removes old points or moves a temporary collection to the original name. See the step pages for what gets replaced, how failures are handled, and where outputs go.

## Related pages

- [TS VectorDB design](design-spec/tdoc_vectordb_specs(TS).md)
- [Shared chunking standards](../../../../build/standards/chunking_standards.md)
- [Phase 3 TS structure](../phase-3/README.md)
- [Phase 6 TDoc VectorDB](../phase-6/README.md)
- [Phase 8 CR VectorDB](../phase-8/README.md)
- [Phase 9 TR VectorDB](../phase-9/README.md)
- [Phase 11 updates](../phase-11/README.md)
