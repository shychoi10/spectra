# Task 1: Configuration, state, and shared modules

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-11/step1_config-state.md)

`core/config_ext.py` includes the Phase-10 configuration as `base` and reads paths, scope, and collections from `phase11`. Pass the Phase-10 file to `--config`. The default is `scripts/tsg/RAN/formal/RAN3/phase-10/config/pipeline_config.json`. `phase10_state_path` follows the WG specified in configuration. Defaults for paths, collections, and state apply to each configured WG before explicit overrides. The dataclass defaults to an empty TS scope. A previous inspection of input files recorded 12 TR-number directories and a 19-row mapping CSV covering 10 TRs.

| Setting | Default path or value |
|---|---|
| TS scope | 38.401, 38.410–38.415, 38.420–38.425, 38.455, 38.460–38.463, 38.470–38.475 (24 documents; the published Phase-7 scope excludes 38.475 and has 23) |
| TS input | `ontology/input/tsg/RAN/formal/TS/RAN3/` |
| TR input and mapping | `ontology/input/tsg/RAN/formal/TR/RAN3/` and its `tr_impact_mapping.csv` |
| CR CSV and DOCX | `data/corpus/tsg/RAN/formal/change-requests/RAN3/source/` and `derived/` |
| CR collector | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py` |
| Collections | `ran3_ts_sections`, `ran3_cr_chunks`, and `ran3_tr_sections` |
| State | `logs/tsg/RAN/formal/RAN3/phase-11/phase11_state.json` |

The default Phase-10 state comes from `logs/tsg/RAN/formal/RAN3/phase-10/incremental_state.json`. With a custom Phase-10 configuration, the default is the `incremental_state.json` in that file's directory. An explicit state path argument and `phase11.state_file` take precedence over the defaults. Inspection does not write or relocate state.

The database addresses and credentials come from the Phase-10 configuration and pass through to the Phase-11 subprocesses. Use `neo4j` as the Neo4j database name. Register custom Qdrant collections in the local embedding registry first. The pipeline does not accept default collections for other WGs or source types. For the detailed address and collection rules, see [prechecks](step3_pre-validation.md). The pipeline compares vector dimensions from the actual collection with the encoder declaration, rather than reading dimensions from state.

## State management

`Phase11StateManager` tracks TS and TR editions, task completion and failure, and pipeline completion. `complete_*_task` adds a task to the completion list. `fail_*_task` removes it from that list and records the reason. `reopen_*` clears the full completion marker but keeps the previous completed task list. Tasks that write to the system clear the full completion marker before writing. Prior task results and completion times may remain as history. Use the current result and post-run CQs as evidence of success. A successful standalone task and a completed full pipeline have separate records.

CR-1 and CR-2 record task results for all WG inputs under `ALL`. When a meeting has collection history, a per-meeting or `ALL` record counts as prerequisite completion only if its completion is after that meeting's collection time. If there is no meeting history, the check reads the `ALL` task marker. This rule supports inputs collected outside Phase-11. It does not verify that all related latest TS prerequisites completed.

`write_json_atomic` serializes, flushes, and syncs JSON in a temporary file in the same directory, then replaces the destination. A serialization or replacement failure retains the original and removes the temporary file. The writer preserves permissions and never overwrites a shared inode in place. State writes also check for conflicts using the SHA read earlier. If state has changed, `StaleStateError` prevents the overwrite. Reload state before retrying.

Phase-10 and Phase-11 commands share `common.update_runtime.update_execution_lock` for a repository, user, and WG. The lock covers state reads, loads, CQ checks, and state and history writes. An overlapping command raises `UpdateInProgress`. Separate checkouts and manual load commands fall outside this lock. Run changes to the same database sequentially.

## FTP and logging

`FTPScanner.scan_versions` compares FTP ZIP names for selected documents with stored edition codes. `download_and_extract` validates and extracts new documents in a temporary directory before placing them. A missing body, invalid ZIP, or failed extraction leaves the existing input untouched. Placement uses shared `publish_collected_documents`. An error or interruption restores the existing inputs. If restoration also fails, it leaves the previous files in a recovery directory next to the destination and includes its location in the diagnostics.

`logging_ext` creates per-WG run folders, logs, CQ reports, and accumulated history. Reports and history also use `write_json_atomic`. Dry runs do not call these functions. File handlers close even if an exception occurs when saving results. Repeating the same pipeline and target on the same day reuses the run directory and replaces the report. History entries can share a `run_id`, so check `executed_at` and the task results together. Before a retry, save any individual report you need to retain.

The [README](README.md) separates direct observations of state and history from strings recorded by past runs.
