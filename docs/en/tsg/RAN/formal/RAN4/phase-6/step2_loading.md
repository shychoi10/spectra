# RAN4 Phase 6, Step 2 — Enrich metadata and load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-6/step2_loading.md)

Enrich the parsed TDocs with knowledge graph metadata, create embeddings with the local encoder, and load them into `ran4_tdoc_chunks`. The collection declaration in the embedding registry specifies the model, pinned revision, dimensions, and input limit.

## Knowledge graph and local model

`metadata/01_enrich_metadata.py --wg RAN4` takes the Neo4j address from the selected WG’s registry entry. The parser’s `MetadataResolver` chooses the URI from the explicit argument, environment variable, or registry, in that order. It checks the port against the selected WG before connecting. Custom hosts and TLS schemes can be used when they satisfy that address check.

The default load batch holds 128 items, with a GPU microbatch of four. Check that you have enough available memory and only necessary services are running. The loader output shows the input limit and actual truncation count. The pauses between batches in `gpu_duty.py` control resource use independently of what is embedded.

```bash
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/metadata/01_enrich_metadata.py --wg RAN4
python3 -B scripts/tsg/RAN/formal/RAN4/phase-6/qdrant/02_load_qdrant.py --wg RAN4 --collection ran4_tdoc_chunks
```

A first-time load and replacement of a collection are separate operations. Before using a replacement option, check the [backup](../../../../../common/process/internal_backup_guide.md) and the affected scope. For metadata changes only, use `qdrant/03_update_metadata.py --wg RAN4` to keep the existing vectors. Confirm that the knowledge graph has the values first.

## Load selected TDocs and compare re-chunking results

`--tdocs` selects records by the folder’s TDoc number before opening JSON files. If the same number appears at more than one meeting, the existing meeting ownership rule applies. If a requested document or output file is missing, or its JSON is invalid, the command fails before writing to the database. If the selected input has no chunks or all body text is whitespace, it fails before creating model or database objects. If valid body text was read and all input was excluded by the declared meeting ownership rule, the operation is recorded as a normal skip.

A selective load upserts points with the same IDs. It does not remove old points for chunks dropped by re-chunking, so compare the results in a new trial collection. Use `--tdocs` separately from `--recreate`, `--resume`, `--meetings`, and `--chunk-type`.

Follow the [embedding registration guide](../../../../../common/process/internal_embedding_guide.md#3-%EC%B6%94%EA%B0%80-%EB%AA%A8%EB%8D%B8%EA%B3%BC-%EC%BB%AC%EB%A0%89%EC%85%98-%EB%93%B1%EB%A1%9D) to prepare a profile with a new encoder key and the `ran4_tdoc_trial_chunks` collection. When using the same model to compare only the chunking, register the same model name, pinned commit, dimensions, and token limit under the new key. Replace the profile path and TDoc number below with the values you prepared. Confirm that Qdrant is not already using that trial collection name. Set `PY` to the absolute path of the installed Python interpreter.

```bash
SPECTRA_EMBEDDING_CONFIG="$PWD/logs/common/embeddings/tdoc-trial-profile.json" \
  "$PY" -B scripts/tsg/RAN/formal/RAN4/phase-6/qdrant/02_load_qdrant.py \
  --collection ran4_tdoc_trial_chunks --tdocs R4-2500001
```

Compare chunk IDs, body text, search results, and graph links in the trial collection. A collection with only one document helps you compare that document. To switch the active search path, first load and verify the full set of material needed, then make the change while keeping the existing collection and settings. This command neither removes points from the existing collection nor switches the search path automatically.

## Infrastructure

| Service | Ports | Container | Storage |
|---|---|---|---|
| Qdrant | 6333 | qdrant | Named Docker volume (declared in `scripts/common/infra/qdrant/docker-compose.yml`) |
| Neo4j RAN4 | 7690 (bolt), 7477 (http) | neo4j-tdoc-ran4 | Existing persistent path |
