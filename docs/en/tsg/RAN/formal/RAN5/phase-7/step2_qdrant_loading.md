# RAN5 Phase-7 Step-2: Load Qdrant

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-7/step2_qdrant_loading.md)

`qdrant/01_load_qdrant.py` loads each specification's `chunks.json` into `ran5_ts_sections`. It takes the model and vector dimensions from the collection entry in the shared `embedding_registry.py`. The defaults are 128 points per load batch and 4 inputs per GPU microbatch. Check available memory before running.

## Inputs and payload

The loader checks the input, selected chunk types, IDs, and text before preparing the encoder and database. Empty input or selection, a mismatched embedding count, index creation errors, or a failed final read all fail the run.

Payloads contain the specification number, clause number, title, hierarchy, text, `tokenCount` recalculated by the encoder, and fragment number. The loader creates keyword indexes on `specNumber`, `sectionNumber`, `parentSectionId`, and `sectionId`, and an integer index on `level`. Input chunks must provide `hasTables`, `hasFigures`, and `isAnnex`. The loader also creates a Boolean index on `isAnnex`.

Use `--chunk-type header/body` to select explicitly typed inputs. The standard TS parser does not assign these types, so omit this filter for its normal output.

## Replacing the latest edition and loading earlier releases

`--resume` skips existing point IDs. Replace the affected points if their text changes but their IDs stay the same. With unchanged vector settings, `--recreate` loads the new points and then removes old points in the replacement scope. With new settings, it loads a staging collection first and promotes it under the original name. Promotion spans multiple database operations, so first check the [backup](../../../../../common/process/internal_backup_guide.md) and the replacement scope.

After the main load, run `02_load_release_points.py` to complete the release metadata on current points and add text from earlier releases. This step checks for duplicate or conflicting planned IDs and verifies the embedding count. The report shows whether it preserved the current points, accounted for all points processed, and matched the earlier-release IDs against the plan. Index creation errors fail the run.

```bash
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/qdrant/01_load_qdrant.py
python3 -B scripts/tsg/RAN/formal/RAN5/phase-7/qdrant/02_load_release_points.py --resume
```

After replacing the latest edition, check the release plan and the additional load again. The next step is [search validation](step3_validation.md).
