# Step 2 — Embed TS chunks and load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-7/step2_qdrant_loading.md)

Load `vectordb/parsed/ts/RAN2/{specNumber}/chunks.json` into `ran2_ts_sections`. The collection declaration in `scripts/common/common/embedding_registry.py` defines the model and dimensions. The loader uses a local encoder, a default batch size of 128, and a GPU microbatch size of 4.

## Inputs and errors

The main loader reads input and applies the chunk type filter before initializing the client and collection. It returns exit code 1 before touching the database if either the input or the filtered selection is empty. Encoder or client initialization, embedding, reconciliation of processing totals, and the final collection lookup can also cause exit code 1.

Before creating points, it checks the number of texts, chunks, and embeddings in the batch. A length mismatch stops the load before upsert.

`--resume` compares point IDs only. It does not compare or update changed text under the same ID. Qdrant send failures are retried within the shared cumulative wait budget of 120 seconds.

## Text and payload

`embed_local` checks the encoder's token limit using its tokenizer and truncates where required. The shared `gpu_duty.py` handles pauses between batches. The payload records chunkId, sectionId, specNumber, section number, title, hierarchy, text, encoder-based tokenCount, chunkIndex, and totalChunks.

Indexes cover specNumber, sectionNumber, parentSectionId, sectionId, and level. There is no isAnnex payload field or index. If the input includes `chunkType`, the same value is retained in the payload. `--chunk-type header/body` selects inputs and limits partial deletion to that type. The current TS parser does not produce this field, so a header or body selection on ordinary outputs is empty and the loader fails. Loading explicit types and then replacing them selectively was checked with isolated synthetic inputs. Existing stored points were not backfilled. The point ID is the 64-bit integer formed from the first 16 hex digits of the chunk ID's MD5.

## Add earlier releases

`02_load_release_points.py` checks for duplicate chunk IDs and point ID collisions in the plan and initializes the encoder before accessing the database. By default it takes a snapshot, completes the latest-layer payload, and adds earlier-release chunks. If the count of embeddings differs from the batch size, it fails before upsert. In the load report, check that the latest-layer count was preserved, totals reconcile, embedding errors and processing totals are accounted for, and the IDs in the historical layer match the plan.

An index creation error fails the run. Resolve the issue, rerun the same scope, and check the result.

Compare your parse plan with the load report to confirm the scope for the latest edition and earlier releases.

## Run

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/01_load_qdrant.py
python3 scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN2/phase-7/qdrant/02_load_release_points.py --resume
```

When vector settings are unchanged, `--recreate` removes the previous points in the replacement scope after successfully loading new points. When settings differ, it loads a separate staging collection and promotes it to the existing name. Promotion involves multiple delete and copy operations, so the entire replacement cannot roll back automatically. Before running, confirm backup and replacement scope. The commands above write to the database, so check the target collection and available resources.

## Related documents

- [Overview](README.md)
- [Parsing](step1_ts_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design](design-spec/tdoc_vectordb_specs(TS).md)
