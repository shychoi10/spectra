# Re-embedding policy

**English** · [한국어](../../../../tsg/build/standards/reembedding_policy.md)

> **Purpose.** Before re-embedding a Qdrant collection, find out whether you can reprocess only the affected chunks. Decide what needs to change and how to recover.
> **Scope.** This policy expands the decision process in the [operations rulebook §3.6](../../../common/process/spectra_operations_rulebook.md#36-choose-the-scope-of-re-embedding-and-plan-recovery). A plan includes affected chunks, whether they can be isolated, the recovery method, and evidence for checking the result. For model changes, follow the [local embedding model guide](../../../common/process/internal_embedding_guide.md) and the `embedding_registry` declarations.

## 1. Principles

### Check first whether the affected chunks can be isolated

Compare original sources, parsed trees, and loaded IDs to identify the chunks affected by a change. Reprocess just those chunks where possible. If re-embedding the entire collection is necessary, follow §2.2 and decide the execution scope separately for each collection.

### When selective processing is possible

| Change | Selective processing | Method |
|---|---|---|
| HARD_MAX policy change | Yes | Retokenize the text to identify violations. Resplit the canonical tree, then remove stale chunks and upsert new ones using the loader's replacement contract. |
| Additional extraction target, such as an ASN.1 description table | Yes | Extract the new material and load it into the declared collection. If boundaries of existing chunks also changed, compare the full affected documents. |
| Embedding model change between approved local encoders | Re-embed the entire affected collection | Re-embed all chunks in collections that will use the new encoder's vector space. |
| Additional metadata field, such as specVersion | Reuse vectors | Update only the Qdrant payload. |
| Additional lookup name for a collection | Reuse vectors | Add a Qdrant alias pointing to the existing collection. |
| Parsing fix limited to certain specifications or sections | Yes | Identify the affected specifications or sections and reprocess their chunks. |
| Additional data category within the [collection scope contract](data_collection_scope.md) | Yes | Load into the declared new collection. Also check for changes to chunks or metadata shared with existing collections. |

Prefer selective reprocessing when you can identify the affected documents. For a model change, re-embed all chunks in collections using the new encoder space. For normalization or chunk-boundary changes applied across the entire input, measure actual impact first.

## 2. Procedure

### 2.1 Determine whether selective re-embedding is possible

From the repository root, select the Python interpreter in the installation virtual environment before running these checks. The two commands inspect the current local Qdrant service and inputs. Token counts require a local tokenizer for the default BGE-M3 model. Check a collection using another encoder separately, with that encoder's own tokenizer and limits.

```bash
PY="$PWD/scripts/common/bootstrap/.venv-cpu/bin/python" # CPU profile
# For a GPU installation, use the GPU virtual environment instead.
# PY="$PWD/scripts/common/bootstrap/.venv/bin/python"
# After changing HARD_MAX, inspect noncompliant chunks and counts by collection.
"$PY" -B scripts/common/validation/validate_chunk_quality.py --all

# After changing an extraction rule, inspect the source and collection counts.
"$PY" -B scripts/common/validation/audit_extraction_completeness.py --all-collections
# Output: pattern occurrences in selected DOCX files and counts of matching chunks.
```

Identify affected chunks by comparing source items for the same version with the canonical parsed tree and the loaded point IDs. The extraction report counts source occurrences and chunks containing the patterns in different units. It does not provide a missing-chunk list or prove completeness. For scope and error categories, see the [extraction policy §3.1](extraction_policy.md).

**Review thresholds.** Use the following percentages to estimate work. Independently verify exactly what needs replacing and whether you can recover it.

- Below 5% of all chunks, prefer selective reprocessing.
- At least 5% but below 50%, compare the work involved in selective and full reprocessing.
- At 50% or more, also consider whether full re-embedding is required under §2.2.

### 2.2 Review a proposed full re-embedding

Follow the [operations rulebook §3.6](../../../common/process/spectra_operations_rulebook.md#36-choose-the-scope-of-re-embedding-and-plan-recovery):

1. Compare current checks against the evidence that motivates the change to establish whether re-embedding is needed.
2. Compare 5–10 samples before and after.
3. Estimate time, memory, and storage from measured throughput. Treat full reprocessing of more than 10,000 chunks as a last resort. Present the evidence and alternatives and get user confirmation before running it.
4. Check whether an alias, payload update, or partial re-embedding meets the goal.
5. Before deleting, preserve snapshots and aliases and prepare the recovery procedure.
6. Verify the input and change impact and decide execution scope separately for each collection.

## 3. Standard selective re-embedding tools for all five WGs

### 3.1 Identify affected chunks

| Tool | When to use it |
|---|---|
| `scripts/common/validation/validate_chunk_quality.py` | Identify chunks over the limit after a HARD_MAX change or change in chunker policy. |
| `scripts/common/validation/audit_extraction_completeness.py` | After changes to extraction patterns such as IE descriptions or capability rows, compare report totals for source occurrences and chunks with each pattern. Identify the affected chunks by comparing same-version source items, parsed trees, and point IDs. |
| `scripts/common/common/chunker.py` (`enforce_hard_max`) | Split over-limit chunks **in the parsed tree**, using counts from the bge-m3 encoder's own tokenizer. Reload with the WG and Phase loader under its replacement contract. |

### 3.1.1 Split chunks in the canonical parsed tree

The loader calculates point IDs from payload identities. The TDoc family uses `md5(f"{tdocNumber}_{chunkIndex}")[:16]`. The TS, CR, and TR families use `md5(chunkId)[:16]`. Reloading a chunk with the same ID overwrites its point. Reload the modified canonical tree to update the body and payload of IDs present in the new input.

An upsert alone leaves existing points whose IDs are absent in the new input. If reparsing reduces the chunk count or removes a document, check those points using the replacement procedure and validation tools below.

| Family | Treatment of existing points |
|---|---|
| tdoc | The loader does not delete points without `--recreate`. That flag selects all chunks for replacement. New generation loading and old point cleanup follow the loader's `create_collection` and `finish_replace` contract. Since tdoc chunks have no chunkType, `--chunk-type header` or `body` returns 1 for an empty selection before deleting anything. After loading, `check_vdb_tree_parity.py` counts orphan points present in the collection but absent in the tree and blocks on them. |
| TS, CR, and TR (Phase-7, Phase-8, and Phase-9 `01_load_qdrant.py`) | `--recreate` loads the new generation before removing old points. It defaults to the entire collection. If vector settings match, upsert in the same collection and remove points missing from the new ID set. If settings differ, complete loading into a temporary collection before replacing the old one. Replacing whole chunk types with `--chunk-type header` or `body` applies to CR (Phase-8) only. For RAN5 CR, `body` selects and deletes both body and body_section as defined in the loader's `CHUNK_TYPES`. For RAN1–4 CR, `body` selects body alone. Default TS and TR outputs lack chunkType, so `header` or `body` returns 1 on an empty selection before deletion. Other reloads leave the old tail when the count shrinks and have no orphan-count gate. |
| Email bodies and Resolution (E2 and E3 loaders) | After upserting, remove any points the current run did not generate for each parent (threadKey or resolutionId). Absent parents' points are only deleted with `--prune-absent`. |

> **Using `--resume` after reparsing.** Phase-7, Phase-8, and Phase-9 loaders skip an existing ID even if its body or payload has changed. After reparsing, compare the embedding input and payload the loader will produce with the existing points. Add new points, re-embed points whose embedding input changed, and update payload-only changes using `set_payload`. Remove obsolete keys with `delete_payload`. For points outside the expected ID set, prepare a recovery copy and use the loader's replacement scope. Do not skip changed points solely because the ID already exists.
>
> The Phase-8 `totalChunks` and `chunkIndex` are corpus-wide ordinals. Adding a CR can therefore change existing payloads. `02_load_release_points.py` separately updates latest-layer flags `isLatest` and `specReleases`. Compare those separately from the base loader's payload. TSG_RAN Phase-9 prepends the TR title to the embedding input and does not store the title in the payload. Its complete embedding inputs cannot be reconstructed from the collection alone, so this collection requires full re-embedding.

Putting split chunks directly into the collection with arbitrary ordinal IDs creates identities that differ from those calculated by the loader. A later load cannot update the arbitrary points and may append the same content with different IDs. Maintain split chunks and IDs through the canonical parsed tree and loader rules.

Compare IDs derived from the canonical tree against collection IDs for duplicates, omissions, and unexpected points. For points to remove, record their IDs and previous payloads and vectors, then follow the loader's replacement contract. For TDoc, use `check_vdb_tree_parity.py` to compare the tree and collection ID sets.

For selective changes to body text or boundaries, update the canonical tree, compare old and new chunks, and reload under the loader's replacement contract. Verify the limit again using the embedding encoder's tokenizer. For payload-only changes, follow §3.4.

### 3.2 Selective reprocessing pattern

The pseudocode shows the sequence. Use the parser and loader for the actual WG and document type.

```python
# 1. Identify the canonical parsed tree and document scope for noncompliant points.
sources = identify_source_documents_with_violation(collection)
# 2. Split the chunks again and update chunkId, sequence, and provenance together.
for source in sources:
    rebuild_parsed_tree(source)
# 3. Use the loader's replacement contract to remove old chunks, reload, and verify.
rerun_loader_for_sources(sources)
assert validate(collection).passes
```

### 3.3 Alias pattern for a name change

```python
from qdrant_client import models

# Preserve the existing collection and attach the new lookup alias.
qdrant.update_collection_aliases(change_aliases_operations=[
    models.CreateAliasOperation(create_alias=models.CreateAlias(
        alias_name="new_name", collection_name="old_name"))
])
```

An alias adds a lookup name. For a model change, create a new collection and its encoder declaration together.

### 3.4 Payload-only metadata updates

```python
# Keep the vector and update only the payload.
for batch in batched(point_ids, 256):
    qdrant.set_payload(collection_name=collection, payload={"specVersion": "V18.6.0"}, points=batch)
# Reuse the existing vector without calling the embedding model.
```

## 4. Required re-embedding decision record

For a re-embedding run, record the following in `logs/common/reembedding/<date>_<reason>.md`.

| Item | Details |
|---|---|
| Reason for the change | For example, a token limit or extraction rule change |
| Step 0 review | Whether selective processing is possible and number of affected chunks |
| Selected procedure | Selective reprocessing, full re-embedding, or an alternative |
| Affected chunks | Counts by collection |
| Resource estimate | Local GPU time, memory, and storage based on affected chunks and measured throughput |
| User confirmation | When the user explicitly agreed to full reprocessing of more than 10,000 chunks |
| Result validation | Evidence that the violations and quality gates passed |

## 5. Pre-execution checklist

Verify that the documents, versions, and collections in the plan match the actual input. Use an alias for a lookup-name change. For a model change, prepare a new encoder declaration and collection. Before cleaning up existing points, prepare a recovery copy and capture the old and new ID lists. After completion, compare expected and actual IDs, bodies, payloads, and validation results.

## 6. References

- [Operations rulebook §3.6](../../../common/process/spectra_operations_rulebook.md#36-choose-the-scope-of-re-embedding-and-plan-recovery) for scope and recovery decisions.
- [Local embedding model guide](../../../common/process/internal_embedding_guide.md) for encoder declarations and new collection validation.
- [Chunking standard](chunking_standards.md) for splitting and token limits.
- `scripts/common/validation/audit_extraction_completeness.py` for reference counts by extraction pattern.
- `scripts/common/validation/validate_chunk_quality.py` for chunk quality checks.
- `scripts/common/common/chunker.py` and `enforce_hard_max` for splitting chunks in a parsed tree.
- `scripts/common/data-integrity/check_vdb_tree_parity.py` for comparing IDs in the tree and the collection.
