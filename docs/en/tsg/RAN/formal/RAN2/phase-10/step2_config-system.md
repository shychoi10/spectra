# Task 2 — Configuration

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-10/step2_config-system.md)

Implement the configuration described in Spec §§2.1–2.4 for RAN2. Bring settings previously spread across RAN2 Phase 1, 2, and 6 scripts into one system, including port 7688, `ran2_*` collections, and the WG2_RL2 archive URL.

## Design (Spec §§2.1–2.4)

### Configuration entries (`scripts/tsg/RAN/formal/RAN2/phase-10/config/pipeline_config.json`)

| Category | Setting | RAN2 value |
|----------|---------|------------|
| Scope | Meeting range to process | `scope.meeting_range = {start: 93, end: 135}` |
| Scope | Working group ID | `scope.wg = "RAN2"` |
| Environment | Neo4j connection | `bolt://localhost:7688` (RAN2 instance) |
| Environment | Qdrant connection | `localhost:6333` (one shared instance) |
| Environment | Qdrant collections | `ran2_tdoc_chunks` / `ran2_ts_sections` / `ran2_cr_chunks` / `ran2_tr_sections` |
| Environment | Archive root | `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/` |
| Shared encoder declaration | Embedding model | `BAAI/bge-m3` (1024 dimensions, local runtime, separate from keys in this file) |
| Environment | LLM | None. Phases 10 and 11 do not call an LLM. `config_loader` rejects a leftover `llm` block so it cannot be mistaken for an authorized call path |

The Phase 11 extension keys `phase11.ts`, `phase11.cr`, and `phase11.tr` are shared by incremental TS, CR, and TR pipelines. Phase 10 leaves them unread in the same file.

> The pipeline configuration does not specify the embedding model, dimensions, or batches. `scripts/common/common/embedding_registry.py` defines the encoder per collection. V-4, the Phase 6–9 loaders, and Phase 11 TS-2 and TR-2 all read that declaration. The old `embedding` block with `model`, `dimension`, and `batch_size` never selected the actual encoder. It passed the configured name only to the Phase 11 completion record, which could then report a model that was never used. The block was removed. `config_loader` rejects `embedding.model`, `embedding.dimension`, and `embedding.batch_size` if supplied. Phase 11 records the model name from the embedding space actually used to load data (`p7_qdrant.Config.embedding_model`).

### State (`logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json`)

| Category | Content | Spec reference |
|----------|---------|----------------|
| Processing history | `processed_meetings[]` (56 existing meetings) plus RAN2#131bis (`status=failed`, Tasks 1–3 completed) | §2.2 |
| Task metrics | `meeting_details.{id}.task_results.task_{N}` | §4.2 |
| Failure tracking | `failed_task` and `failure_reason` for retry diagnosis | §4.2 |

## User configuration and working group selection

The `RAN2/phase-10` entry point expects `scope.wg = "RAN2"`. If `scope.wg` is omitted, the working group for that entry point is the default. You can adjust the meeting range and input and output paths for that group. To build a different group, use its entry point with its own configuration. The loader refuses a different working group before looking up credentials.

Tasks 2 and 3 load Neo4j using the working group's default URI, the default database (`neo4j`), and the canonical `NEO4J_USER` and `NEO4J_PASSWORD` settings. Task 3 sets `NEO4J_URI` to that group's default address. Task 4 loads Qdrant at `localhost:6333` and passes the configured collection name to the loader. V-0 checks these targets before running. Using a remote database requires extending both the preflight check and the loader's connection settings.

The CLI validates the meeting ID format before accessing log or state paths. Normal collection checks the configured meeting range. `--validate-only` can revalidate an existing meeting outside that range. Revalidation succeeds only if at least one CQ result exists and all evaluations pass. When saving a report under an existing name, the script waits until the temporary file is complete before replacing the old report. It retains the old report if serialization, writing, or replacement fails.

## Outputs

With the default configuration, state is stored at `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json`.
A user-supplied configuration uses `incremental_state.json` alongside that configuration file, unless an explicit state path is given.
Reading state does not save or move files. The first save creates the parent directory.

| File | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/config/pipeline_config.json` | RAN2 scope, environment, and Phase 11 extension settings |
| `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json` | RAN2 processing state and history |
| `scripts/tsg/RAN/formal/RAN2/phase-10/core/config_loader.py` | `PipelineConfig`, `StateManager`, and working group-aware `normalize_meeting_id()` |

## Spec mapping

| Spec item | Implementation |
|-----------|----------------|
| §2.1 Configuration categories | `pipeline_config.json` stores scope, neo4j, qdrant, ftp, and paths. The loader rejects the llm block and embedding model, dimensions, or batch keys |
| §2.2 State categories | `incremental_state.json` (processed_meetings and meeting_details) |
| §2.3 D-3 Meeting ID normalization | `normalize_meeting_id(raw, wg="RAN2")` converts `TSGR2_131bis` to `RAN2#131bis` and `TSGR2_109_e` to `RAN2#109` |
| §2.4 Working group selection | Select the group's entry point and default connections. The loader checks that `scope.wg` matches the group |
| §4.1 V-2 Run parameter validation | `PipelineConfig.validate_meeting_id()` checks format (`RAN2#\d+[a-z]{0,3}`) and range (93–135) |
| §4.1 V-3 Prerequisite tasks | `StateManager.is_task_completed()` |
| §4.1 V-4 Embedding space compatibility | `check_embedding_space()` in `validation/pre_check.py` ([Task 5](step5_orchestrator-validation.md)) |
| §4.2 State updates | `StateManager.complete_task()`, `complete_meeting()`, and `fail_task()` |

## Previous validation records

- PipelineConfig loaded all RAN2 settings and confirmed Neo4j URI `bolt://localhost:7688`.
- V-2 passed `RAN2#131bis` and rejected `RAN2#200` (out of range) and `INVALID` (wrong format).
- D-3 passed four cases, mapping `TSGR2_131bis` to `RAN2#131bis`, `TSGR2_109-e` and `TSGR2_109_e` to `RAN2#109`, and `TSGR2_131` to `RAN2#131`.
- StateManager loaded 56 existing meetings and correctly wrote and read the failed state of `RAN2#131bis` (`failed_task=4`).
- The state file retains the old pre-migration `embedding_model_version` entry (`openai/text-embedding-3-small`). `StateManager` drops it in memory when loading, leaves the file unchanged when reading, and omits it from the next save while preserving the rest of the records. This was checked with a copy of the actual state file in `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py`.

## Differences from RAN1

| Item | RAN1 | RAN2 |
|------|------|------|
| Configuration path | `scripts/tsg/RAN/formal/RAN1/phase-10/config/` | `scripts/tsg/RAN/formal/RAN2/phase-10/config/` |
| Neo4j port | 7687 | **7688** |
| Qdrant collection prefix | `ran1_*` | `ran2_*` |
| Configured meeting range | 84–126 | 93–135 |
| Prior processing history (earlier inspection) | 58 meetings | 56 meetings plus RAN2#131bis (failed) |
| Canonical normalization | `wg_num = "1"` | `wg_num = "2"` (argument to `normalize_meeting_id`) |

## Configuration example

The following are the main keys in `pipeline_config.json`. Keep HTTPS certificate verification enabled and register company certificates in the shared CA settings. Compare the example meeting range and connection values against your configuration.

```json
{
  "scope": {"wg": "RAN2", "meeting_range": {"start": 93, "end": 135}},
  "neo4j": {"uri": "bolt://localhost:7688", "user": "neo4j", "database": "neo4j"},
  "qdrant": {"host": "localhost", "port": 6333,
             "collections": {"tdoc_chunks": "ran2_tdoc_chunks",
                             "ts_sections": "ran2_ts_sections",
                             "cr_chunks":   "ran2_cr_chunks",
                             "tr_sections": "ran2_tr_sections"}},
  "ftp": {"base_url": "https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/", "verify_ssl": true, "timeout": 60}
}
```

This abridged `incremental_state.json` example comes from the earlier inspection.

```text
{
  "processed_meetings": ["RAN2#93", "RAN2#93bis", ..., "RAN2#132"],
  "meeting_details": {
    "RAN2#131bis": {
      "status": "failed",
      "tasks_completed": [1, 2, 3],
      "task_results": {"task_1": {"transformed_files": 1154, "completed_at": "..."}},
      "failed_task": 4,
      "failure_reason": "[Errno 2] No such file or directory: '.../tdoc-parser-RAN2'"
    }
  }
}
```

Tasks 1–3 succeeded, but Task 4 failed and recorded `status=failed`. Retry with `--task 4` to continue.

## Load configuration by working group

`load(config_path)` in `config_loader.py` loads the RAN2 settings and keeps the database, archive, and path defaults for the working group. By default, the CLI reads that group's `phase-10/config/`. Pass an absolute directory or one relative to `phase-10/` to `--config`. `--config RAN2` looks for `phase-10/RAN2/`, rather than selecting the working group configuration.

## State file and save behavior

The state inspected earlier had 56 history entries and nine detailed states (one failed, eight in progress). The review left overlapping records in the completion list and detailed state unchanged. Saving serializes, flushes, and fsyncs a temporary file before replacing the old state. A test verified that serialization or replacement errors leave the old file in place. The Phase 10 and 11 CLIs lock runs within the same checkout, user, and working group before reading state. They do not coordinate with other checkouts, direct calls to the state manager, or manual loads. Run jobs that modify the same DB sequentially.
