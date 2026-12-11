# TSG_RAN Phase 9, Step 2: Load into Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/TSG_RAN/phase-9/step2_qdrant_loading.md)

## Purpose

Embed the chunks generated in Step 1 and load them into `tsgran_tr_sections`.

## Inputs and outputs

| Item | Path or value |
|---|---|
| Input chunks | `vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json` (506 chunks in the recorded reparse) |
| Input TR titles | The ten `TechnicalReport` nodes' `trTitle` values in `ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_ontology.jsonld` |
| Script | `scripts/tsg/RAN/formal/TSG_RAN/phase-9/qdrant/01_load_qdrant.py` |
| Collection | `tsgran_tr_sections` (one Qdrant instance at `localhost:6333`, lowercase `tsgran_` prefix) |

## Embedding

| Setting | Value |
|---|---|
| Model | The collection's entry in `scripts/common/common/embedding_registry.py`. The default local encoder is `BAAI/bge-m3` |
| Dimension | Configured per collection, 1024 by default |
| Distance | Cosine |
| Embedding text | `3GPP TR {trNumber}: {TR title}` line, then `{section number} {section title}`, a blank line, and the section body |
| Payload `text` | Original body text without the title lines |

> Between embedding batches, the loader pauses for the embedding call's elapsed time multiplied by the rest ratio. Set `SPECTRA_GPU_REST` to override the default in `scripts/common/common/gpu_duty.py`. The time excludes reading files and upserting points. Pauses leave batches and vectors unchanged.

A section body may omit the TR or section topic. The body of `38.848-5.1`, for example, gives power targets by device grade without naming Ambient IoT. Section `38.848-1` does not repeat the word “scope” in its body. The loader prepends the TR and section titles to make such information searchable. It reads TR titles from the same instance file loaded into Neo4j in Phase 5 and stops if a chunk's `trNumber` has no title.

> The encoder runs locally. The load makes no LLM generation or judgment calls. See [AGENTS.md §1.2](../../../../../reference/AGENTS.md) for execution policy.

## Recorded load results

| Metric | Recorded value |
|---|---|
| Points | 507 (chunk count before reparsing) |
| Duplicate chunk IDs | 0 |
| Distinct `trNumber` values | 10 |

The reparse produced 506 chunks while the existing index held 507 points. See [recorded state after reparsing](README.md#recorded-state-after-reparsing).

## Reloading

- Point IDs are derived from `chunkId`. Loading the same chunk ID updates the same point.
- `--resume` skips existing points even when body text has changed. To use it when reloading changed chunks, remove the affected points first.
- Normal loading leaves points whose chunks no longer exist in the parse. The loader then warns with counts and examples. With `--recreate`, cleanup follows a successful load of the new generation. For matching vector settings, the loader upserts the same collection and removes points outside the run. If vector settings change, it loads and promotes a sibling collection. A partial upsert into the same collection can persist on failure, while failing to load a sibling collection keeps the original.
- Step 3 checks the point count and 14 required payload fields. See [the validation guide](step3_validation.md).
