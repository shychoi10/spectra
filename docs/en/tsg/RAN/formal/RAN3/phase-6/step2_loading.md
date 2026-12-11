# Phase 6, Step 2: Load into Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-6/step2_loading.md)

## Overview

Enrich parsed chunks with Neo4j metadata, embed them with the local encoder, and load them into Qdrant.

## Attach metadata

Read TDoc metadata from the RAN3 Neo4j service on Bolt port 7689 and add it to `chunks.json`. Use the endpoint in `NEO4J_URI` if set.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-6/metadata/01_enrich_metadata.py
```

Check target files, updates, and unmatched documents in `metadata_enrich_report.json`. Recheck the same scope after updating meetings or the KG.

### Historical enrichment record

These are observations from a previous run, separate from the build on your PC.

| Metric | Recorded value |
|---|---|
| TDocs read from Neo4j | 49,557 |
| Target files | 56,951 |
| Files newly populated | 48,234 |
| Files unmatched in Neo4j | 8,717 |

After updating the KG, rerun enrichment for the same selection and compare the documents still unmatched in the new report with the graph.

---

## Embed and load into Qdrant

This example replaces the collection with `--recreate`. If it already contains data, check the [backup guide](../../../../../common/process/internal_backup_guide.md) and replacement scope first.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-6/qdrant/02_load_qdrant.py --collection ran3_tdoc_chunks --recreate
```

To change only the metadata of existing points, update the payload and keep the vectors.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-6/qdrant/03_update_metadata.py
```

### Settings

| Setting | Value |
|---|---|
| Embedding model | BAAI/bge-m3 (local encoder) |
| Vector dimension | 1024 |
| Load batch | 128 chunks (GPU microbatch size 4) |
| Input limit | 8,192 tokens. The loader truncates oversized inputs and reports how many were truncated |
| Collection | ran3_tdoc_chunks (cosine distance) |

> Check memory and GPU usage before loading. Shared `gpu_duty.py` controls pauses between batches. Adjust them with `SPECTRA_GPU_REST`. When Neo4j, Qdrant, and the encoder run together, monitor usage and reduce batch size or concurrency as needed.

### Indices

Payload filters use keyword indices:
- tdocNumber, meetingId, type, sectionTitle, release, agendaItem, chunkId, source

---

## Load selected TDocs and compare a new chunking strategy

`--tdocs` selects by folder name before opening any JSON, so unselected files remain unread. If the same number occurs in several meetings, the existing owning-meeting rule applies. A corrupt selected JSON file, missing document, or absent output causes failure before database writes. No chunks or only blank bodies causes failure before creating the model or client. If the declared ownership rule excludes all otherwise valid bodies, the loader reports a normal skip.

A selective load upserts matching IDs. Old points can remain after rechunking removes their chunks, so compare results in a new trial collection first. Use `--tdocs` separately from `--recreate`, `--resume`, `--meetings`, and `--chunk-type`.

Follow the [embedding registration guide](../../../../../common/process/internal_embedding_guide.md#3-%EC%B6%94%EA%B0%80-%EB%AA%A8%EB%8D%B8%EA%B3%BC-%EC%BB%AC%EB%A0%89%EC%85%98-%EB%93%B1%EB%A1%9D) to register a new encoder key and `ran3_tdoc_trial_chunks` in a profile. For a chunking-only comparison, set the new key to the current model name, pinned commit, dimension, and token limit. Replace the example profile and TDoc number with your own. Reserve a free collection name and set `PY` to the absolute path of the installed Python interpreter.

```bash
SPECTRA_EMBEDDING_CONFIG="$PWD/logs/common/embeddings/tdoc-trial-profile.json" \
  "$PY" -B scripts/tsg/RAN/formal/RAN3/phase-6/qdrant/02_load_qdrant.py \
  --collection ran3_tdoc_trial_chunks --tdocs R3-2500001
```

Compare IDs, text, search results, and KG links in the trial collection. A one-document index validates a comparison for that document. Before switching query routing, populate and validate the scope you need and keep the old collection and configuration. This command leaves old points and query routing unchanged.

## Infrastructure

| Service | Port | Container | Storage |
|---|---|---|---|
| Qdrant | 6333 | qdrant | Docker named volume declared in `scripts/common/infra/qdrant/docker-compose.yml` |
| RAN3 Neo4j | 7689 (Bolt) | neo4j-tdoc-ran3 | Existing persistent path |
