# Task 1 — Configuration, state, and shared modules

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-11/step1_config-state.md)

`core/config_ext.py` loads the Phase 10 configuration as `base` and reads paths, scope, and collections from the `phase11` section. The `--config` option takes the Phase 10 configuration file, which defaults to `scripts/tsg/RAN/formal/RAN4/phase-10/config/pipeline_config.json`. The `phase10_state_path` value follows the WG of the loaded configuration. The default paths, collections, and state are for RAN4. For a configuration targeting another WG, the loader applies that WG’s defaults before reading explicit overrides. It does not currently read the TR scope or dedicated FTP fields.

| Setting | Default path or value |
|---|---|
| TS scope | 38.101-1~5, 38.104, 38.106, 38.108, 38.113, 38.114, 38.115-1~2, 38.124, 38.133, 38.141-1~2, 38.151, 38.161, 38.171, 38.174, 38.175, 38.176-1~2, 38.181, 38.191, 38.194, 38.195, 38.307 |
| TS inputs | `ontology/input/tsg/RAN/formal/TS/RAN4/` |
| TR inputs and mapping | `ontology/input/tsg/RAN/formal/TR/RAN4/` and its `tr_impact_mapping.csv` |
| CR CSV and DOCX | `data/corpus/tsg/RAN/formal/change-requests/RAN4/source/` and `derived/` |
| CR collector | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py` |
| Collections | `ran4_ts_sections`, `ran4_cr_chunks`, and `ran4_tr_sections` |
| State | `logs/tsg/RAN/formal/RAN4/phase-11/phase11_state.json` |

The default Phase 10 state is read from `logs/tsg/RAN/formal/RAN4/phase-10/incremental_state.json`.
For a user-supplied external Phase 10 configuration, the loader instead reads `incremental_state.json` alongside that configuration file.
An explicit state path and `phase11.state_file` take precedence over defaults. Reading state does not save or move it.

The pipeline reads database addresses and authentication from Phase 10 and passes them to its Phase 11 subprocesses. It uses `neo4j` as the Neo4j database name. Register custom Qdrant collections in the local embedding registry before use. The pipeline does not reuse another WG’s or document type’s default collection. See [pre-validation](step3_pre-validation.md) for the specific address and collection rules. The vector dimension check compares the encoder declaration with the actual collection, not with state records.

## State management

`Phase11StateManager` manages TS and TR versions, task completion and failure, and whole-pipeline completion. `complete_*_task` adds a task to the completed list. `fail_*_task` removes it from that list and records the failure reason. `reopen_*` clears the overall completion flag while keeping the previous completed task list. A task about to write changes first clears the previous overall completion flag. Prior task results and timestamps may remain as history. Use the current run result and post-run CQs to determine whether the latest run succeeded. Standalone task successes and overall completion are recorded separately.

CR-1 and CR-2 write task results for the whole WG’s CR inputs under `ALL`. When there is a meeting collection record, a meeting-specific or `ALL` task completed after that meeting’s collection time counts as a completed prerequisite. Without such a meeting record, the pipeline checks the task completion flag under `ALL`. This lookup can accommodate inputs collected outside Phase 11. It does not guarantee that every related TS prerequisite is up to date.

`write_json_atomic` serializes JSON into a temporary file in the same directory, flushes and syncs it, then replaces the destination. If serialization or replacement fails, it preserves the previous file and removes the temporary file. It preserves existing permissions and does not overwrite a shared inode in place. State writes also compare the SHA recorded at read time to detect conflicts. If the state changed after it was read, the write fails with `StaleStateError`. Read the state again before rerunning.

Phase 10 and Phase 11 CLIs for the same repository, user, and WG share `common.update_runtime.update_execution_lock`. The lock is held from before the state read through the load, CQs, and saved state and history. It refuses an overlapping run with `UpdateInProgress`. The lock does not cover separate checkouts or manual loading commands, so run those sequentially if they update the same database.

## FTP and logging

`FTPScanner.scan_versions` compares the FTP ZIP filename for the specified document with the saved version code. `download_and_extract` validates and extracts new body files in a temporary directory before placing them. Missing body text, invalid ZIPs, and extraction failures leave the existing inputs intact. File placement uses the shared `publish_collected_documents` function. It restores existing inputs when placement fails or is interrupted. If restoration also fails, it preserves them in a recovery directory next to the destination and reports its location in diagnostics.

`logging_ext` manages per-WG run directories, logs, CQ reports, and cumulative history. Reports and history use `write_json_atomic` as well. Dry-run does not call these functions. A recording exception during shutdown does not prevent the file handler from closing. Rerunning the same pipeline and target on the same day reuses the run directory and replaces the report. The cumulative history may contain the same `run_id`, so compare `executed_at` and the task results. Save individual reports you need in your run archive before rerunning.

See the [README](README.md) for direct checks of state and history and for historical run messages.

## Spec hub identity checks

`check_spec_hub_identity.py` checks for duplicate hubs, standard IDs, and specification number formats. It excludes release-specific Spec variants. It reads the database and saves its results to `logs/common/data-integrity/spec_hub_identity_check.json`.

```bash
python3 scripts/common/data-integrity/check_spec_hub_identity.py --wg RAN4
```

If the check reports a problem, start by inspecting the inputs and the generation and load code for the specifications it lists. Build a new database with corrected inputs, or follow your [backup restoration procedure](../../../../../common/process/internal_backup_guide.md) to recover an existing build. Git history in the distribution tracks release code changes. It is not a source for one-time graph modification tools from an earlier development environment.
