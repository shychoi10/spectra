# Step 2 — Embed TS chunks and load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-7/step2_qdrant_loading.md)

Read `vectordb/parsed/ts/RAN1/{specNumber}/chunks.json` and load `ran1_ts_sections`. The collection declaration in `scripts/common/common/embedding_registry.py` defines the model and dimensions. The loader allows local encoders and uses a default load batch of 128 and a GPU microbatch of 4.

## Check inputs and handle errors

The main loader reads chunks and applies chunkType filters and identity checks before preparing its client and collection. Empty inputs, an empty selection, or no usable text cause exit code 1 before DB access. Replacement requires text in every chunk. Encoder or client initialization failures, missing embeddings, mismatched input and processed counts, and failure of the final collection lookup also fail the run. The loader closes the Qdrant client at exit, on an exception, or on interruption.

The loader checks the number of texts, chunks, and embeddings in a batch before creating PointStruct objects. It constructs points only when counts agree. The offline regressions in `test_selected_plan_contracts.py` call the actual load functions to test text acceptance, errors, cleanup on interruption, and retries. The boundary to the DB and encoder uses test doubles. Live loading is separate.

`--resume` checks for the point ID derived from chunkId. It does not compare existing text or payload, so it skips text changes under the same ID. Qdrant send failures are retried within the shared cumulative wait limit of 120 seconds.

## Chunk text and payload

`embed_local` checks and truncates inputs using the encoder's tokenizer and limit. `scripts/common/common/gpu_duty.py` controls pauses between batches.

| Field | Description |
|------|------|
| chunkId / sectionId | Chunk and section identifiers |
| specNumber / sectionNumber / sectionTitle | TS number, section number, and title |
| level / parentSectionId | Section hierarchy |
| chunkIndex / totalChunks | Chunk position and total in its section |
| text | Chunk text |
| tokenCount | Token count for the stored text, recomputed using shared count_tokens |

Indexes cover specNumber, sectionNumber, parentSectionId, sectionId, and level. isAnnex is absent from the payload and indexes. If `chunkType` is present in the input, the payload retains the same value. `--chunk-type header/body` limits input selection and partial deletion to that type. The current TS parser does not emit the field. A header or body filter on normal output therefore selects nothing and fails. Loading an explicit type and then replacing it selectively was verified with isolated synthetic inputs, without modifying the types of existing points.

The point ID is a 64-bit integer from the first 16 hex digits of the chunk ID's MD5. See the [overview](README.md) for the difference between `sectionId` and Phase 3 release-aware IDs.

## Add earlier releases

`02_load_release_points.py` checks duplicate chunk IDs and point ID collisions in the plan and initializes the encoder before touching the database. By default, it takes a snapshot, completes the latest-layer payload, and adds earlier release chunks. It filters out existing releaseAware points from latest-payload updates. Embedding count mismatches fail before upsert.

The current checks require preservation of the latest-layer count, consistent totals, no embedding failures, reconciled input and success, failure and exclusion counts, and as many releaseAware points as there are distinct point IDs in the plan. The report is `logs/common/RAN1/release-aware-migration/vdb_report.json`. A failed index creation raises an exception and stops the run.

## Stored comparison records

In a historical read-only comparison, the latest files held 1,169 chunks and the latest layer in Qdrant 994 points. The additional release plan had 1,363 chunks and the historical layer had 1,057 points. Compare input IDs, text, payloads, and load results for your own scope to assess synchronization. See the [overview](README.md) for details.

The older initial-load estimate of 940 points in about two minutes is not a current measurement. Do not reuse it as a current figure without a verifiable load report.

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/02_load_release_points.py --resume
```

The main loader's `--recreate` replaces a generation. If vector settings match, it writes new points into the same collection, then prunes earlier points outside this run's input scope after success. If settings differ, it loads a staging collection and promotes it to the original name. Replacement with `--chunk-type header/body` applies just to that type, and changed vector settings require full replacement. A failed in-place load can keep points already upserted. These commands write to the database. This review did not run them.

## Related documents

- [Overview](README.md)
- [Parsing](step1_ts_parsing.md)
- [Validation](step3_validation.md)
