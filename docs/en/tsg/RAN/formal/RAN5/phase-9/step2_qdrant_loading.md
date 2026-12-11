# RAN5 Phase-9 Step-2: Load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-9/step2_qdrant_loading.md)

`qdrant/01_load_qdrant.py` loads chunks from the latest editions into `ran5_tr_sections`. It uses the local model, vector dimensions, and limits defined in the shared embedding registry. The defaults are 128 points per batch and 4 inputs per GPU microbatch. Check available memory before running.

## Inputs and payload

The main loader excludes the `release-aware` subdirectory. It checks the input, filter results, IDs, and text, and rejects empty or invalid input before writing to the database. Failures in encoder or client initialization, index creation, embedding count checks, or the final read all fail the run.

The payload contains the chunk text, token count, edition, and clause hierarchy. RAN5 uses `sectionId` and `parentSectionId` to identify clauses. It indexes TR number, clause, version, status, level, token count, fragment number, and whether tables are present.

## Resuming, replacing, and loading releases

`--resume` only checks for existing point IDs and skips them. Replace points when their text changes but their IDs stay the same. Use `--chunk-type` when the input contains that field. Default TR output without the field produces an empty selection and fails if this filter is set.

`--recreate` also removes points for earlier releases. Prepare a [backup](../../../../../common/process/internal_backup_guide.md) first. After replacing the latest edition, regenerate the release plan and repeat the supplemental load. Promotion from staging after a vector settings change spans several database operations. Inspect the collection after any failure.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-9/qdrant/02_load_release_points.py --resume
```

The supplemental load populates `specReleases` on current points and sets `releaseAware=true` and `isLatest=false` on earlier-release text. It leaves earlier-release points out of the current payload update. Compare input editions and chunk counts with the load report, then proceed to [search validation](step3_validation.md).
