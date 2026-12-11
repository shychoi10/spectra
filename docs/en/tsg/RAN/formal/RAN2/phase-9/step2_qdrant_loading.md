# RAN2 Phase 9 Step 2 — Load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-9/step2_qdrant_loading.md)

`scripts/tsg/RAN/formal/RAN2/phase-9/qdrant/01_load_qdrant.py` reads `vectordb/parsed/tr/RAN2/{TR}/chunks.json` as a list or as an object of the form `{"chunks": [...]}`. The collection is `ran2_tr_sections`.

## Execution and errors

The loader reads and selects inputs and verifies required fields before initializing a client or modifying the collection. Missing input, an empty selection, initialization failure, or failure of the final collection lookup causes a nonzero exit. It stops if the embedding count differs from the input chunk count.

It uses batches of 128 and GPU microbatches of 4. The shared embedding registry defines the encoder and input limit, and `gpu_duty` defines the pause policy. The loader still excludes empty text bodies.

| Option | Current behavior |
|---|---|
| `--resume` | Skips an existing chunk ID without detecting new text or payload changes |
| `--recreate` | Replaces points with the latest input and removes the previous historical layer. Run the release loader again after replacement. Missing chunk files in target directories stop the run before changes |
| `--chunk-type header\|body` | Selects by `chunkType`, which the TR parser does not produce, so an ordinary input yields an empty selection and fails |

The latest loader excludes the `release-aware` directory. For other target directories, a directory with no chunk file counts as missing input. The point ID is the 64-bit integer formed from the first 16 hex digits of the `chunkId` MD5. The payload records section ID, TR, title, hierarchy, release, status, Annex, original filename, chunk position, the stored token count, and text. A null parent ID is saved as an empty string. The loader does not retokenize text to verify the file's `tokenCount`.

An earlier development run observed 700 total points: 692 latest and eight historical. Its chunk file contained 696 entries. On your own PC, compare file and database IDs, text, and editions for the latest and historical layers separately.

## Load earlier releases

`02_load_release_points.py` prepares the plan and encoder before taking a snapshot and changing indexes or payloads. The default update excludes points marked `releaseAware=true`, and new points get `isLatest=false`, `releaseAware=true`, and `specReleases`. Index creation errors cause the run to fail. Resume checks IDs only, so review the scope to reload if text under the same ID has changed. When the main loader rewrites a point, fields added by the release loader can disappear.

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-9/qdrant/01_load_qdrant.py --resume
python3 scripts/tsg/RAN/formal/RAN2/phase-9/qdrant/02_load_release_points.py --resume
```

The commands above write to Qdrant. Check the target collection, parse outputs, and release plan before running them.

## Related documents

- [Overview](README.md)
- [Parsing](step1_tr_parsing.md)
- [Loading](step2_qdrant_loading.md)
- [Validation](step3_validation.md)
- [Design requirements](design-spec/tdoc_vectordb_specs(TR).md)
