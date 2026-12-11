# RAN1 Phase 6 — Build the TDoc VectorDB

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-6/README.md)

## Overview

Index the text of 3GPP RAN1 TDocs in Qdrant for semantic search. The search can filter results by meeting, company, release, and agenda metadata from the Phase 1–5 knowledge graph.

The figures, validation results, and limitations on this page come from earlier builds and read-only comparisons. References to the “current” collection describe its state when the figures were recorded. Use the [Step 3 checks](step3_validation.md) to confirm the inputs, collection, and search quality on your own machine. See [Step 2](step2_loading.md) for current loader options.

## Goals

- **Core functions** — Semantic search of TDoc text and filters based on knowledge graph metadata.
- **Intended users** — Standards and patent or IP teams.
- **Validation questions (CQs)** — 13 questions. The design Spec is `design-spec/tdoc_vectordb_specs(Tdoc).md` and the dataset is `logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.json`.

## Inputs

| Input | Format | Use |
|-------|--------|-----|
| TDoc files (docx, docm) | Word text | Parse the original text, split into chunks, and embed |
| Neo4j knowledge graph (Phase 1–5) | Graph | Add company, release, and agenda metadata to chunks |

TDoc files are under `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/{meeting}/Docs/{TDoc number}/`.

## Steps

| Step | Work | Details |
|------|------|---------|
| Step 1 | Parse TDocs, extract figures and tables, decode OMML and OLE equations, and chunk by section | [step1_parsing.md](step1_parsing.md) |
| Step 2 | Add knowledge graph metadata, embed with local bge-m3, and load into Qdrant | [step2_loading.md](step2_loading.md) |
| Step 3 | Check integrity, search quality, metadata filters, and agreement with the knowledge graph. Investigate missing documents | [step3_validation.md](step3_validation.md) |

Chunking follows section headings, merges chunks shorter than 100 tokens with the preceding chunk, and splits chunks over 2,000 tokens. See `MIN_TOKENS` and `MAX_TOKENS` in `07_rechunk_all.py`.

## Build figures

<a id="지금-상태"></a>

### Most recent recorded state

| Item | Recorded value | Counted from |
|------|----------------|--------------|
| Original TDoc directories | 126,073 (66 meetings) | Directories under `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/*/Docs/` |
| Parsed TDocs | 119,870 (62 meetings) | TDoc directories under `vectordb/parsed/tdocs/RAN1/`, all with `chunks.json` |
| Distinct parsed TDoc numbers | 119,867 | Count each of the three documents found at both RAN1#100 and RAN1#100-e once |
| TDocs in Qdrant | 119,866 | Unique `tdocNumber` values in `ran1_tdoc_chunks` |
| Qdrant points | 1,052,644 | `ran1_tdoc_chunks`, local bge-m3, 1024 dimensions |
| TDocs with metadata values | source 99.3%, release 71.0%, agendaItem 100% after rounding (one empty), type 100% | Of 119,866 TDocs in `ran1_tdoc_chunks`. See “Add metadata” in [step2_loading.md](step2_loading.md) |

Four meetings existed only in the collected data and had not been parsed.

- RAN1#125 had 1,653 TDoc directories. The Phase 10 record at `logs/tsg/RAN/formal/RAN1/phase-10/update_history.json` shows the meeting as `failed`, then `not_ready`. The record gives no reason for the wait.
- RAN1#126, #126bis, and #127 had only a welcome file (`Welcome_to_RAN_WG1`) in the meeting directory.

All chunks for R1-1805895 at RAN1#93 had empty text, so that TDoc contributed no Qdrant points. This accounts for the difference between the 119,867 distinct parsed numbers and the 119,866 numbers in Qdrant.

The comparison counted chunks from `chunks.json` using the same rules as `qdrant/02_load_qdrant.py`. The resulting point ID set matched the collection. The chunk and point counts reconcile as follows.

| Item | Value |
|------|-------|
| Parsed chunks | 1,052,665 |
| Chunks skipped because their text was empty | 1 |
| Chunks merged under the same point ID | 20 |
| Collection points | 1,052,644 (= 1,052,665 − 1 − 20) |

### Document types (Qdrant `type`)

| Type | TDocs | Chunks |
|------|------:|-------:|
| discussion | 90,891 (75.8%) | 913,550 |
| other | 11,436 (9.5%) | 64,513 |
| draftCR | 6,201 | 20,647 |
| LS out | 4,468 | 5,158 |
| CR | 4,306 | 23,502 |
| LS in | 1,896 | 1,967 |
| draft TR | 261 | 8,567 |
| report | 84 | 11,219 |
| agenda | 82 | 275 |
| draft TS | 80 | 2,177 |
| Work Plan | 80 | 718 |
| pCR | 61 | 293 |
| response | 16 | 37 |
| WID new | 3 | 19 |
| WI summary | 1 | 2 |
| Total | 119,866 | 1,052,644 |

The loader sets `type` from `metadata.type` in `chunks.json`, which the metadata step takes from the knowledge graph's Tdoc type. Only when that value is absent does the loader use the parser's type. All 119,866 TDocs in the recorded collection have a `Tdoc` node and a type that matches the graph.

- Equations. Of 119,870 TDocs with equation extraction output (`equations.json`), 48,833 (40.7%) held at least one equation, totaling 2,316,147.
- Figures. The parsed `figures/` directories held 373,992 image files.
- Releases. The `release` field was empty on 201,320 chunks (19.1%) and 34,817 TDocs. See “Known limitations” for details.

### Initial Phase 6 build

The first trial used one meeting, RAN1#120 (1,621 TDocs, 1,707 points), then expanded to 59 meetings from RAN1#84 to #122bis. RAN1#123, #124, and #124bis were added later, producing the figures above. Phase 10 added #124 and #124bis.

| Item | Historical value |
|------|------------------|
| TDocs processed by the metadata step | 116,102 (`vectordb/parsed/tdocs/RAN1/metadata_enrich_report.json`) |
| Knowledge graph metadata | 79,157 already complete and 36,919 newly filled. 26 missing from the knowledge graph in the same record |
| Qdrant points | 889,396 after loading and 889,534 after incremental loads (remote 1536-dimensional embeddings) |

The later `metadata_enrich_report.json` records the latest enrichment at the time and therefore differs from the figures above. Of 119,870 TDocs, 35,284 were updated, 84,586 already had complete metadata, and none were missing from the graph. This run read 127,150 TDocs from Neo4j.

<a id="검증"></a>

## Validation

### Validation levels

| Level | Name | Check | Result |
|-------|------|-------|--------|
| 1 | Integrity | Required fields in `chunks.json`, unique chunk IDs, token range, figure and table files | No saved result file |
| 2 | Search Quality | 13 CQ questions, design target Recall@10 ≥ 90% | Below target (see “CQ search results” below) |
| 3 | Metadata Filter | 19 single filters and 5 combined filters | PARTIAL. The `LS in` type returned no hits in the original check. The later collection holds 1,896 matching TDocs, so rerun the test |
| 4 | KG Consistency | Compare Neo4j and Qdrant with a sample of 1,000 and count coverage | FAIL. The earlier sample had 99/985 type mismatches and 93.89% coverage. All 119,866 TDocs in the later collection have types matching the graph, so rerun the test |

Levels 3 and 4 read an earlier collection without saving result files. Both fell short because Qdrant payloads still used old parser types rather than the knowledge graph values. The later collection uses the graph values, so these levels need to be checked again. See [Step 3](step3_validation.md) for the checks and their causes.

Recall@10 ≥ 90% in the table was the original design target. The current script uses match conditions by question type. A question requiring label review is `UNVERIFIED_LABELS`. Recall per question and the percentage of PASS questions are different measures. Use the current [Step 3 procedure](step3_validation.md).

### CQ search results (Recall@10)

| Embedding | PASS | PARTIAL | FAIL | Result file |
|-----------|-----:|--------:|-----:|-------------|
| Remote (before local migration) | 6 | 1 | 6 | `logs/tsg/RAN/formal/RAN1/phase-6/cq_search_results.json` |
| Local bge-m3 (later record) | 7 | 0 | 6 | `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p6.json` |

- The expected TDocs were selected by title from the knowledge graph, while semantic search ranks the document text. The two methods often select different documents, producing low recall. Phase 6 recall was therefore removed from the official measures. See [structural limits of VectorDB search evaluation](../../../../build/known-limitations/vdb_semantic_search_evaluation.md).
- **Historical LLM relevance evaluation** (`logs/tsg/RAN/formal/RAN1/phase-6/cq_ndcg_results.json`, before the local migration). The LLM scored the top 10 hits from 1 to 5. The mean across 13 questions was 3.02, with three at or below 2.5. The lowest was 1.3 for VDB-CQ-006. The same file reports mean nDCG@10 of 0.88, with all 13 above the 0.6 threshold. That score does not establish relevance. The `ndcg_at_k` function in `scripts/common/cq/data-quality/llm_relevance_eval.py` builds its ideal order by resorting the scores of the same ten hits, so nDCG measures only their ordering. Ten hits all scored 1 still yield 1.0.
- Moving to local embeddings did not change thresholds, expected results, or baselines (finding 153 in migration record `ledger.md`). Follow the [technical decision policy](../../../../../reference/CLAUDE.md) for reviews. Compare the original documents, design Spec, observations, and effects of a change, then test normal cases, counterexamples, and regressions. Do not relax criteria to hide failures or refresh baselines automatically.

### Why some documents were not loaded

An earlier review examined each of 7,714 RAN1 TDocs absent from Qdrant. Most used a format excluded from parsing by the design Spec (pptx, xlsx, or pdf) or could not be received from the 3GPP server. The team subsequently loaded the 21 documents the pipeline had missed and removed 23 duplicate directories with `%20` in the name. This count dates from the point when there were 116,099 parsed results.

The later comparison found 6,195 TDoc numbers in collected documents but absent from parsed results. Each TDoc was counted once, first as Word, unconverted `.doc`, PowerPoint, PDF, or Excel, as applicable. Totals were 4,157 PowerPoint, 1,641 Word, 211 PDF, 163 Excel, 11 empty directories, 10 other, and 2 unconverted `.doc`. Of the 1,641 Word files, 1,629 belonged to the unparsed RAN1#125 meeting.

## RAN1 data and parser behavior

- **Discussion documents dominate.** Documents with the knowledge graph type discussion account for 75.8% of TDocs and 86.8% of chunks. CRs account for 3.6% of TDocs and 2.2% of chunks. Search quality therefore depends heavily on how well the parser splits discussion documents by section.
- **Equations.** In the earlier build, 40.7% of TDocs had equations. `05_enhance_equations.py` records OMML and OLE equations in `equations.json` and adds LaTeX only for flat OMML symbol sequences. Structured equations retain the original OMML. `06_update_chunks.py` records figure and equation counts in `chunks.json`. The chunk's body includes the linear text read by `03_parse_full_scope.py` at the corresponding location. See the [Step 1 format breakdown](step1_parsing.md#text-tables-figures-and-equations).
- **Very large documents.** Documents over 10,000 paragraphs use direct XML reading instead of python-docx (`_FAST_PATH_THRESHOLD` in `parse_tdoc_lib.py`).
- **Damaged files.** If python-docx cannot open a file, the parser retries with zipfile and lxml's `recover=True`.
- **docm and uppercase extensions.** `find_docx_file()` finds `.docm` and `.DOCX` as TDoc files.

Historical changes that reduced missed parses are below.

| Item | Change |
|------|--------|
| Find files | `find_docx_file()` became case-insensitive for extensions and supports `.docm` |
| Damaged files | Added a retry with zipfile and lxml recovery |
| Additional parses | The two changes enabled parsing 972 more documents, including uppercase `.DOCX`, 40 `.docm`, and lxml recovery cases |

### Issuing working group and parsing scope

Script 03 (`meeting_slots` in `03_parse_full_scope.py`) checks whether a folder matching the TDoc number pattern uses the active group's prefix, `R1`. It excludes TDoc numbers issued by another group and records `foreign_wg`. The rule does not apply to folders outside the TDoc number pattern or to attachment folders with the active group's number and a suffix. The regression check is `scripts/common/data-integrity/check_tdoc_number_issuer.py`.

In the validation example, `R1-1810002` at RAN2#103 was byte-identical to the same-number document at RAN1#94. When it was processed under RAN2, the RAN1 document identity appeared in RAN2's parsing output, VectorDB, and knowledge graph.

## Known limitations

- **TDocs with the same number.** The point ID is `md5("{tdocNumber}_{chunkIndex}")` and does not include the meeting ID. Two meetings with the same TDoc number share point IDs for matching chunk indices. This merged 20 chunks for R1-2000506, R1-2000793, and R1-2000807 from RAN1#100 and RAN1#100-e. None of the merged chunks differed in text.
- **Meetings added by Phase 10.** RAN1#124 and #124bis first went through only Step 1 document parsing (`03_parse_full_scope.py`). Task 4 of the earlier Phase 10 incremental pipeline (`scripts/tsg/RAN/formal/RAN1/phase-10/pipelines/meeting_pipeline.py`) then called only parsing and loading. Task 4 now runs scripts 04 through 07 after 03 and before loading. In the recorded parse outputs, all documents in #124 (1,707) and #124bis (1,691) have `equations.json` and the processing markers from scripts 04 through 07. The markers are `enhanced` in `equations.json` and `enhanced_version` 2.0 and `chunk_version` 3.0 in `chunks.json`. Among documents containing figures (1,013 and 1,056 respectively), `figures/index.json` has `image_count`. There are 9,194 and 10,503 image files respectively. All 1,369 documents at the preceding RAN1#123 have the same markers, with 6,302 image files. See the “Known limitations” section of the [Phase 10 overview](../phase-10/README.md) for rerunning these meetings with current Task 4.
- **Missing metadata.** Of the 119,866 TDocs in Qdrant, 873 (0.7%) have no company (`source`) and 34,817 (29.0%) have no release. Of the 873 missing a company, 763 have a `submittedBy` value in the recorded Phase 1 JSON-LD (`tdocs.jsonld`). All 34,817 missing a release also lack `targetRelease` in JSON-LD. The enrichment step (`metadata/01_enrich_metadata.py`) reads from RAN1 Neo4j, rather than JSON-LD. In the recorded graph, 361 of the TDocs with a missing company have a `SUBMITTED_BY` company relationship. The TDocs missing a release or agenda item lack `TARGET_RELEASE` or `BELONGS_TO` relationships respectively. Rerunning enrichment and `qdrant/03_update_metadata.py` can populate the company field on those 361 payloads without changing vectors. The remaining 402 of the 763 point to 177 distinct companies absent as Company nodes from Neo4j, so rerunning would leave them empty. At the time, Phase 1 created Company nodes for contributors with at least ten TDocs. Use `--min-company-tdocs` to select the current threshold, which defaults to 10. See the [Phase 1 overview](../phase-1/README.md).

## Run the pipeline

The RAN1 Phase 6 scripts accept `--wg`, defaulting to RAN1. The full sequence is in `scripts/tsg/RAN/formal/RAN1/phase-6/run_pipeline.sh`. It waits for parsing and then runs the remaining tasks from figure and equation enhancement through validation in order.

### Add or update one meeting

This example selects RAN1#121 for parsing, enhancement, and vector loading. The parser `03_parse_full_scope.py` accepts the source folder name (`TSGR1_121`) in `--meetings`. Scripts 04 through 07 use `--meeting`, and the loader uses `--meetings`, with the parsed output folder name (`RAN1#121`).

```bash
# Step 1: Parse the selected meeting
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR1_121 --workers 1 --resume

# Step 1: Enhance figures and equations and update chunks for the same meeting
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/04_enhance_figures.py --meeting "RAN1#121" --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/05_enhance_equations.py --meeting "RAN1#121" --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/06_update_chunks.py --meeting "RAN1#121" --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/07_rechunk_all.py --meeting "RAN1#121"
```

The metadata step has no meeting filter. The first command below applies Neo4j metadata to all local parsed RAN1 output. The loader then processes only the selected meeting from that output.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/metadata/01_enrich_metadata.py --wg RAN1
python3 scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py --wg RAN1 --collection ran1_tdoc_chunks --meetings "RAN1#121"
```

A meeting-scoped load updates points with matching IDs and adds new points without deleting points not in the input set. Since TDoc point IDs do not include the meeting ID, a number and chunk index shared by a different meeting can overwrite an existing point. See “Known limitations” above. If reparsing reduces the chunk count, old points for removed chunks remain. When changing chunk boundaries, use the [re-embedding policy](../../../../build/standards/reembedding_policy.md#311-split-chunks-in-the-canonical-parsed-tree) to compare old and new IDs and decide what to clean up.

The loader's `--resume` skips any chunk whose ID already exists. When an existing chunk's text or payload changes, omit the loader's `--resume`, as above. Parsing and enhancement also reuse existing outputs when run with `--resume`. When the original documents or parsing rules change, identify what to reprocess before rerunning either step.

### Replace the entire collection

`--recreate` uses all local RAN1 parsing outputs as the new expected set. Before replacing the collection, confirm that you have outputs for all meetings to keep and prepare a collection backup. The loader rejects `--meetings` with `--recreate` before changing existing points.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py --wg RAN1 --collection ran1_tdoc_chunks --recreate
```

A full replacement still leaves the existing points in place at the start. If the vector settings match, the loader upserts the new points and removes the old points outside the new ID set after loading succeeds. If the vector settings differ, it loads a temporary collection before replacing the old one. When a later batch fails with matching settings, completed upserts stay and cleanup of old points does not run. Compare the input and collection to identify what needs to be rerun.

### Validate inputs and search results

The validators below do not limit results to one meeting. Data integrity checks the local RAN1 parsing output. Search evaluation uses the selected collection and the RAN1 CQ dataset (`logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.json`). For a small build, prepare evaluation questions that match the chosen scope.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/01_validate_data_integrity.py --wg RAN1
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/04_validate_search.py --wg RAN1 --collection ran1_tdoc_chunks
```

Metadata enrichment and knowledge graph consistency validation read the Neo4j address for the working group selected with `--wg` from the `axis` registry. The RAN1 default is `bolt://localhost:7687`. When changing how you connect, check the registry and running database configuration together.

## Document and script locations

```
docs/tsg/RAN/formal/RAN1/phase-6/
├── README.md                           # This page
├── design-spec/
│   └── tdoc_vectordb_specs(Tdoc).md     # Spec
├── step1_parsing.md                    # Step 1 details
├── step2_loading.md                    # Step 2 details
└── step3_validation.md                 # Step 3 details

scripts/tsg/RAN/formal/RAN1/phase-6/
├── run_pipeline.sh                    # In order, from post-parsing processing to validation
├── tdoc-parser/
│   ├── parse_tdoc_lib.py               # Parser class and shared functions
│   ├── 03_parse_full_scope.py          # Parse TDocs
│   ├── 04_enhance_figures.py           # Extract figures
│   ├── 05_enhance_equations.py         # Extract equations
│   ├── 06_update_chunks.py             # Write figure and equation counts to chunks.json
│   └── 07_rechunk_all.py               # Rechunk
├── metadata/
│   └── 01_enrich_metadata.py           # Add knowledge graph metadata
├── qdrant/
│   ├── 02_load_qdrant.py               # Embed and load Qdrant
│   └── 03_update_metadata.py           # Update metadata on loaded points
└── validation/
    ├── 01_validate_data_integrity.py   # Level 1
    ├── 02_validate_metadata_filters.py # Level 3
    ├── 03_validate_kg_consistency.py   # Level 4
    └── 04_validate_search.py           # Level 2 (CQ search)

vectordb/parsed/tdocs/RAN1/{meeting}/{TDoc number}/
├── chunks.json                         # Chunks
├── equations.json                      # Equations
├── figures/                            # Figures
└── tables/                             # Tables
```

## Relation to ontology extensions

The ontology extension classes RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, and ConformanceTest classify TS text. TDoc chunks, including discussions, LS, and meeting reports, are outside that classification. Their payloads were left unchanged.

The answer workflow combines TDoc chunks with these resources.

- **Ontology schema** — `ontology/schema/tdoc-ontology.ttl`, including the six extension classes.
- **Feature catalog** — `ontology/config/feature_catalog.yaml` defines 22 shared Feature concepts. The prior development machine's catalog records `validation_status: source_grounded` after reviewing the original documents. Confirm local relationships and acceptance using `ontology/config/feature_grounding_assertions.json` built from your own originals and editions, plus the load verification records. The distributed [review input template](../../../../../../../ontology/config/feature_grounding_assertions.example.json) starts empty.
- **Domain synonym dictionaries** — Common `ontology/config/domain_synonyms_base.json` and RAN1-specific `ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json`. Both register 36 capability aliases and all 12 core terms, as checked with `scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json`.
- **Flywheel workflow** — `docs/capability/answer/flywheel/process/flywheel-process.md`.
- **Audit utilities** — `scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py`, `scripts/common/data-integrity/audit_docs_consistency.py`, and `scripts/common/data-integrity/audit_domain_vocab_4_layer.py`.

## Related pages

- [Step 1 — Parsing](step1_parsing.md)
- [Step 2 — Qdrant loading](step2_loading.md)
- [Step 3 — Validation](step3_validation.md)
- [TDoc VectorDB design Spec](design-spec/tdoc_vectordb_specs(Tdoc).md)
- [Build standards and audit guides](../../../../build/README.md)

### Other phases

- [Phase 0 — Data collection and preparation](../phase-0/README.md)
- [Phase 1 — Knowledge graph construction](../phase-1/README.md)
- [Phase 2 — Resolution ontology](../phase-2/README.md)
- [Phase 3 — TS structure ontology](../phase-3/README.md)
- [Phase 4 — CR ontology extension](../phase-4/README.md)
- [Phase 5 — TR ontology construction](../phase-5/README.md)
- [Phase 7 — TS section VectorDB](../phase-7/README.md)
- [Phase 8 — CR VectorDB](../phase-8/README.md)
- [Phase 9 — TR section VectorDB](../phase-9/README.md)
- [Phase 10 — New meeting updates](../phase-10/README.md)
- [Phase 11 — TS, TR, and CR updates](../phase-11/README.md)
