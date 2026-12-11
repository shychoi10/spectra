# Step-2: Embed and load TS chunks into Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-7/step2_qdrant_loading.md)

Load `vectordb/parsed/ts/RAN3/{specNumber}/chunks.json` into `ran3_ts_sections`. The collection takes its model and dimensions from `scripts/common/common/embedding_registry.py`. It uses a local encoder, a default batch size of 128, and a GPU microbatch size of four. Check free memory and memory in use by other services before running.

## Inputs and payload

The loader rejects empty inputs or empty `chunkType` selections before accessing the DB. It checks that the batch text, chunks, and embeddings have matching counts before creating points. Failures initializing the encoder or client, embedding, checking accounting, or reading the final collection fail the run.

The payload stores `chunkId`, `sectionId`, `specNumber`, clause number, title, hierarchy, text, encoder-measured `tokenCount`, `chunkIndex`, and `totalChunks`. The loader indexes `specNumber`, `sectionNumber`, `parentSectionId`, `sectionId`, and `level`. The default parser does not generate `isAnnex`, so the payload and indexes omit it.

The loader preserves `chunkType` when present. `--chunk-type header/body` selects that type for input and partial replacement. The normal TS parser does not generate this field, so only set it for separate inputs with explicit types.

## Resume and load releases

`--resume` checks for existing point IDs. Select changed text behind the same ID for a separate update. Qdrant transfers follow shared retry rules. The shared encoder and `gpu_duty.py` control input limits and delays between batches.

`02_load_release_points.py` checks the plan for duplicate `chunkId` values and point ID collisions, prepares the encoder, and then accesses the DB. It takes a snapshot, fills in payloads for current points, and adds earlier-release text. Index creation errors fail the run.

At completion, check that the count of current points was preserved, totals and accounting reconcile, there were no embedding failures, and earlier-release point IDs match the plan. Compare the run report with the actual collection.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN3/phase-7/qdrant/02_load_release_points.py --resume
```

With the same vector settings, `--recreate` removes old points in the replacement scope after successfully loading new ones. With changed settings, it loads a staging collection and promotes it under the original name. There is no rollback covering these database operations as a group, so check the [backup](../../../../../common/process/internal_backup_guide.md) and replacement scope before running. Rerun the release load after replacing the latest edition.

Next, [validate retrieval](step3_validation.md).
