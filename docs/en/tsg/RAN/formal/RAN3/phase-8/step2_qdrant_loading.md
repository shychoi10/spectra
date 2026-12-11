# RAN3 Phase-8 Step-2: Load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-8/step2_qdrant_loading.md)

`qdrant/01_load_qdrant.py` loads `vectordb/parsed/cr/RAN3/ran3_cr_chunks.json` into `ran3_cr_chunks`. The shared `embedding_registry.py` defines the model and dimensions. The default batch holds 128 points and the GPU microbatch holds four. Check free memory before running.

## Inputs and payload

The loader validates inputs, selected types, IDs, and text before preparing the encoder, client, and collection. Read failures, empty inputs or filter results, initialization errors, mismatched embedding counts, and final read errors fail the run.

It stores chunk fields and `text` in the payload. It indexes `chunkType`, specification, TDoc and CR numbers, category, work item, meeting, strategy, clause reference, fragment, and token count. Point IDs are 64-bit integers derived from the first 16 digits of the MD5 hash of `chunkId`.

## Resume and replacement

| Option | Behavior |
|---|---|
| `--resume` | Skips existing point IDs. Changed text under an unchanged ID requires an explicit update |
| `--recreate` | Removes old points after verifying the new load. If vector settings change, loads a staging collection, then promotes it |
| `--chunk-type header` or `body` | Selects one type. Replacements with unchanged vector settings also restrict deletion to that type |

When both `--recreate` and `--resume` are given, replacement takes precedence. Changing vector settings requires full replacement, without a per-type filter.

Regular upserts and replacements in the same collection can leave batches already sent after a failure. Staging promotion also consists of separate delete, recreate, and copy operations, so interruption does not automatically restore the old database. Check the [backup](../../../../../common/process/internal_backup_guide.md) first. After a failure, compare the report and the state of the original and staging collections to choose what to resume.

```bash
python3 -B scripts/tsg/RAN/formal/RAN3/phase-8/qdrant/01_load_qdrant.py --resume
```

Use `--recreate` only with a defined replacement scope. Then proceed to [search and KG validation](step3_validation.md).
