# RAN5 Phase-8 Step-2: Load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-8/step2_qdrant_loading.md)

`qdrant/01_load_qdrant.py` loads `vectordb/parsed/cr/RAN5/ran5_cr_chunks.json` into `ran5_cr_chunks`. The model and vector dimensions come from the collection entry in the shared embedding registry. The defaults are 128 points per batch and 4 inputs per GPU microbatch. Check available memory before running.

## Inputs and searchable fields

The loader checks the input, selected chunk types, IDs, and text before preparing the encoder and database. Read errors, empty input or selection, a mismatched embedding count, index creation errors, or a failed final read all fail the run.

The payload keeps the chunk fields and text. The loader indexes type, specification, TDoc and CR numbers, category, work item, meeting, strategy, clause reference, fragment number, and token count. RAN5 also indexes release and `sectionTitle`. Each point ID is a 64-bit integer derived from the first 16 hexadecimal digits of the `chunkId` MD5 hash.

## Resuming and replacing

`--resume` skips existing point IDs. Replace affected points separately if their text changes but their IDs stay the same. `--chunk-type body` selects both `body` and `body_section` and limits replacement to those two types.

With unchanged vector settings, `--recreate` verifies the new load before removing old points. With new settings, it prepares and then promotes a staging collection. If both `--recreate` and `--resume` are set, the loader uses replacement rather than resume. Changing vector settings requires a full replacement, without a chunk-type filter.

Batches already sent may remain after a failed upsert or in-place replacement. Promotion also involves deleting, recreating, and copying collections, so prepare a [backup](../../../../../common/process/internal_backup_guide.md) first. After a failure, compare the report with both the original and staging collections before deciding what to resume.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-8/qdrant/01_load_qdrant.py --resume
```

The collection follows this WG's registry entry. To use a different collection, check the tool's CLI and embedding profile support. The next step is [search and knowledge graph validation](step3_validation.md).
