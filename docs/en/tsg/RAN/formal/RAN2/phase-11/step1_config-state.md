# Task 1 — Configuration, state, and shared modules

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-11/step1_config-state.md)

`core/config_ext.py` incorporates the Phase 10 configuration as `base` and reads paths, scope, and collections from `phase11`. `--config` accepts a Phase 10 configuration file and defaults to `scripts/tsg/RAN/formal/RAN2/phase-10/config/pipeline_config.json`. `phase10_state_path` follows the configured WG. The configured WG supplies every default path, collection, and state location before explicit overrides are applied. The dataclass defaults to an empty TS scope and reads the scope from the actual configuration. The current implementation does not read the design's TR `scope_trs` or dedicated FTP fields.

| Setting | Default value or path |
|---|---|
| TS scope | 37.324, 38.300, 38.304, 38.305, 38.306, 38.314, 38.321, 38.322, 38.323, 38.331, 38.340, 38.351, 38.355, 38.391 |
| TS input | `ontology/input/tsg/RAN/formal/TS/RAN2/` |
| TR input and mapping | `ontology/input/tsg/RAN/formal/TR/RAN2/` with `tr_impact_mapping.csv` in that directory |
| CR CSV and DOCX | `data/corpus/tsg/RAN/formal/change-requests/RAN2/source/` and `derived/` |
| CR collector | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py` |
| Collections | `ran2_ts_sections`, `ran2_cr_chunks`, and `ran2_tr_sections` |
| State | `logs/tsg/RAN/formal/RAN2/phase-11/phase11_state.json` |

By default, Phase 10 state comes from `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json`.
For a custom Phase 10 configuration, it reads `incremental_state.json` next to that configuration file.
An explicit state path argument or `phase11.state_file` setting takes precedence over defaults. A read does not write or relocate state.

Database addresses and credentials come from Phase 10 configuration and are passed to Phase 11 subprocesses. The Neo4j database name is `neo4j`. Register custom Qdrant collections in the local embedding registry before use. A pipeline cannot reuse defaults assigned to a different WG or material type. See [pre-validation](step3_pre-validation.md) for the precise accepted addresses and collections. The validator compares actual collection dimensions against the encoder declaration, not against dimensions in a state record.

## State management

`Phase11StateManager` tracks TS and TR editions, task completion and failures, and pipeline completion. `complete_*_task` adds the task to the completed list. `fail_*_task` removes the task from that list and records why it failed. `reopen_*` clears the overall completion marker while retaining prior completed tasks. A task clears the overall completion marker before it starts writing. Its earlier results and completion timestamps can remain as history. Verify the latest run against its own results and post-run CQs. Success of a standalone task and completion of the whole pipeline are recorded separately.

State loading validates the pipeline and target-history objects, and verifies that completed tasks form a list of nonnegative integers. A successful overall write through `complete_ts`, `complete_cr`, or `complete_tr` clears the prior `failed_task` and `failure_reason`.

CR-1 and CR-2 record task outcomes for the WG-wide CR inputs under `ALL`. When meeting history exists, a per-meeting or `ALL` task record counts as a completed prerequisite only if it was completed after that meeting's collection. With no meeting history, the pipeline reads the `ALL` completion marker. This lookup also accommodates inputs collected outside Phase 11. It does not verify that prerequisites for all related TSs are current.

`write_json_atomic` serializes JSON to a temporary file in the same directory, flushes and fsyncs it, then replaces the destination. Serialization or replacement failures preserve the earlier file and clean up the temporary file. This preserves existing permissions and avoids overwriting into a shared inode. State writes also compare the SHA recorded when reading as a concurrency check. A stale write yields `StaleStateError`. Read the current state before rerunning.

Phase 10 and 11 CLI runs for the same checkout, user, and WG share `common.update_runtime.update_execution_lock`. The lock covers the state read, loading, CQs, and writes to state and history. Overlapping runs are refused with `UpdateInProgress`. Separate checkouts and manual loaders have independent lock scopes, so serialize workloads that write to the same DB.

## FTP and logging

`FTPScanner.scan_versions` compares the FTP ZIP names for requested documents with stored edition codes. `download_and_extract` validates and extracts the new files in a temporary directory before moving them into place. Missing text, invalid ZIPs, and extraction errors leave the prior input intact. File placement goes through the shared `publish_collected_documents`. It rolls back to the original input if placement errors or stops. If rollback also fails, it preserves the previous input in a recovery folder next to the destination and reports that path.

Edition codes are compared in lowercase while FTP filenames keep their case. The body inside the ZIP uses a filename for the same document and edition. It accepts numeric edition codes, multi-part document numbers, mixed case, and descriptive suffixes.

`logging_ext` prepares per-WG run directories, logs, CQ reports, and cumulative history. Reports and history use `write_json_atomic`. The pipeline does not call these writers in dry-run mode. File handlers close even if recording fails during shutdown. A same-day rerun for the same pipeline and target reuses the run directory and replaces the report. Its cumulative history entry can share the same `run_id`, so check `executed_at` and task results together. Save needed individual reports separately before rerunning.

On errors or interruptions during file logging setup, any newly added handlers are detached and closed. They are detached even if closing fails. When the last handler closes after overlapping runs, the previous global logging level is restored.

See the [overview](README.md) for previous status and history observations and recorded run messages.
