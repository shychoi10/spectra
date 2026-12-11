# RAN3 Phase 9, Step 2: Load into Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-9/step2_qdrant_loading.md)

`scripts/tsg/RAN/formal/RAN3/phase-9/qdrant/01_load_qdrant.py` reads `vectordb/parsed/tr/RAN3/{TR}/chunks.json` as a list or as `{"chunks": [...]}` and loads it into `ran3_tr_sections`.

## Execution and failure handling

The loader checks the input, chunk selection, and required fields before creating a client or changing the collection. Missing inputs, an empty selection, initialization failures, and failed final reads cause a failed exit. The loader stops if it receives a different number of embeddings than chunks. Blank bodies are excluded.

The shared embedding registry supplies the encoder and its input limit. `gpu_duty` controls pauses between batches. The load batch size is 128, with GPU microbatches of four. Only the `text` body is embedded. Check available memory and other services' usage before running.

| Option | Current behavior |
|---|---|
| `--resume` | Skips matching IDs without checking for body or payload changes |
| `--recreate` | Replaces the collection. Refuses before making changes if a selected report directory has no chunk file |
| `--chunk-type header\|body` | Selects by a field the TR parser does not produce. The resulting empty selection fails |

The point ID is a 64-bit integer derived from the first 16 hexadecimal digits of the MD5 digest of `chunkId`. The payload contains the section and TR identifiers, title, hierarchy, release, status, annex, original file, chunk number, recorded token count, and text. Null parent IDs become empty strings. The loader keeps the input token count rather than recomputing it.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-9/qdrant/01_load_qdrant.py --resume
```

## Related documentation

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design specification](design-spec/tdoc_vectordb_specs(TR).md)
