# RAN1 Phase 9 Step 2 — Load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-9/step2_qdrant_loading.md)

`scripts/tsg/RAN/formal/RAN1/phase-9/qdrant/01_load_qdrant.py` reads `vectordb/parsed/tr/RAN1/{TR}/chunks.json` into `ran1_tr_sections`. It accepts a chunk list or an object of the form `{"chunks": [...]}`. Other formats raise an exception.

## Initialization and errors

The loader reads and selects chunks and verifies required fields before creating the client or changing the collection. Missing inputs, empty selection, initialization errors, and final collection lookup errors cause a failing exit. The main loader excludes `release-aware`, a separate release plan directory, from its document list. If another target directory lacks `chunks.json`, `--recreate` stops before changing the collection.

A default run requires accepted chunks with nonempty text. It closes any clients it owns on success, error, or interruption. A secondary error during cleanup does not replace the original error.

The embedding registry selects the local encoder for the collection. The loader uses a batch size of 128 and a GPU microbatch of 4. The shared embedding registry and `gpu_duty` define the input limit, tokenizer, and pauses. A mismatch between vector and chunk counts stops the loader instead of silently losing items through `zip`. It retains the empty-text exclusion and skips unchanged IDs in resume mode.

## Options and point IDs

| Option | Current behavior |
|---|---|
| `--resume` | Skips existing chunk IDs without checking whether the text or payload has changed |
| `--recreate` | Replaces the collection and includes historical release points in the removal scope |
| `--chunk-type header\|body` | Selects by `chunkType`, which the TR parser does not emit, so the selection is empty and execution fails |

The point ID is the 64-bit integer from the first 16 hex digits of the `chunkId` MD5. The payload contains `chunkId`, `trSectionId`, `trNumber`, `sectionNumber`, `sectionTitle`, `level`, `parentTrSectionId`, `release`, `status`, `isAnnex`, `sourceFile`, `chunkIndex`, `totalChunks`, `tokenCount`, and `text`. Null `parentTrSectionId` becomes an empty string. The loader uses the stored `tokenCount` without retokenizing the text.

The observed Qdrant collection held 3,242 total points: 3,143 latest and 99 historical. See the [overview](README.md) for differences in IDs and text across the 3,323 file chunks and the measurement scope. Compare IDs and text directly when assessing parity.

## Load earlier releases

`02_load_release_points.py` reads the plan and initializes the encoder before taking a Qdrant snapshot and updating indexes and payloads. The default payload update excludes `releaseAware=true`, while new points receive `isLatest=false`, `releaseAware=true`, and `specReleases`. Index creation errors reach the caller. See the [overview](README.md) for differences between the saved gate results and the current plan.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-9/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-9/qdrant/02_load_release_points.py --resume
```

These commands update data in the selected collection.

## Related documents

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Validation](step3_validation.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
