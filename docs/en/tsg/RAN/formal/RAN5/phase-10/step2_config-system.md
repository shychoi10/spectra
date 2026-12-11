# Task 2 — Configuration

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-10/step2_config-system.md)

The RAN5 default meeting scope is 76–112. Check the state file at execution time for current processing status.

The configuration system follows §2.1–§2.4 of the design specification. It centralizes settings once spread across or hard-coded in Phase 1–6 scripts.

## Design (design specification §2.1–§2.4)

### Settings (`pipeline_config.json`)

| Category | Setting | Implementation references |
|---|---|---|
| Scope | Meeting range (76–112) | Phase 1 ontology scripts |
| Environment | Graph connection (`bolt://localhost:7691`) | Phase 1, 2, and 6 Neo4j scripts (12+ locations) |
| Environment | Vector database connection (`localhost:6333`) | Phase 6 Qdrant scripts (5+ locations) |
| Environment | 3GPP FTP access | Phase 10 data collection scripts |
| Connection source of truth (outside the configuration) | Embedding encoder and dimensions | Collection declarations in `scripts/common/common/embedding_registry.py` |

> The configuration does not define the embedding model, dimensions, or batch size. `scripts/common/common/embedding_registry.py` selects the encoder for each collection. V-4, the Phase 6–9 loaders, and Phase 11 TS-2 and TR-2 use those declarations. An earlier `embedding` block (`model`, `dimension`, `batch_size`) did not choose the actual encoder and was passed to Phase 11 completion only as a model name, allowing the record to name an unused model. That block was removed. `config_loader` rejects any restored `embedding.model`, `embedding.dimension`, or `embedding.batch_size`. The Phase 11 completion record takes the model name from the actual space used by the loader (`p7_qdrant.Config.embedding_model`).

### State (`incremental_state.json`)

| Category | Data | Design reference |
|---|---|---|
| Processing history | Per-meeting result (complete, failed, or not processed) | §2.2 |
| Per-task metrics | Nodes, points, times, and related counts | §4.2 |

## Custom configuration and WG selection

The `RAN5/phase-10` entry point uses `scope.wg = "RAN5"`. If `scope.wg` is omitted, the entry point’s WG is the default. Within one WG, you can change the meeting scope and input and output paths. To build for a different WG, select both its entry point and its configuration. The loader refuses a configuration for a different WG before reading credentials.

Neo4j loads in Tasks 2 and 3 use the WG’s default URI and database (`neo4j`) and the `NEO4J_USER` and `NEO4J_PASSWORD` sources of truth. The pipeline also sets `NEO4J_URI` for Task 3 to the same WG’s default address. Task 4 loads Qdrant at `localhost:6333`, passing the collection name from the configuration to its loader. V-0 checks that these targets agree before running. Supporting a remote database requires corresponding changes to both pre-validation and the downstream loader’s connection configuration.

The CLI validates meeting IDs before accessing log or state paths. Ordinary collection checks the configured meeting range. `--validate-only` can revalidate an existing meeting outside that range. Revalidation succeeds only if there is at least one CQ result and all results pass. A report with an existing filename is replaced only after its temporary file is fully written. Serialization, write, and replacement failures preserve the older report.

## Outputs

Under the default configuration, state is saved to `logs/tsg/RAN/formal/RAN5/phase-10/incremental_state.json`.
A custom external configuration uses `incremental_state.json` in the same directory as that configuration file. An explicit state path takes precedence.
Reading state does not save or move files. The first write creates the parent directory.

| File | Role |
|---|---|
| `scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json` | Per-WG scope and environment settings under `phase-10/config/` |
| `logs/tsg/RAN/formal/RAN5/phase-10/incremental_state.json` | State and processing history |
| `scripts/tsg/RAN/formal/RAN5/phase-10/core/config_loader.py` | PipelineConfig reads configuration and StateManager reads and writes state |

## Mapping to the design specification

| Design requirement | Implementation |
|---|---|
| §2.1 Configuration categories | `pipeline_config.json` (scope and environment) |
| §2.2 State categories | `incremental_state.json` (processing history) |
| §2.3 D-3 Normalize meeting IDs | `normalize_meeting_id()` maps TSGR5_XXX to RAN5#XXX and removes the -e suffix |
| §4.1 V-2 Validate run parameters | `PipelineConfig.validate_meeting_id()` checks format and range |
| §4.1 V-3 Check prerequisite task completion | `StateManager.is_task_completed()` |
| §4.1 V-4 Check vector-space compatibility | `check_embedding_space()` in `validation/pre_check.py` ([Task 5](step5_orchestrator-validation.md)) |
| §4.2 Update state | `StateManager.complete_task()`, `complete_meeting()`, and `fail_task()` |

## State compatibility

`StateManager` discards the old `embedding_model_version` key on read. The read does not write the file. The next save drops the key and preserves the remaining records. See the test in `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py`.

## Write behavior and contract differences

StateManager writes JSON to a temporary file before replacing the destination atomically. The axis registry supplies the default Neo4j URI, and explicit configuration is preserved. The meeting range follows `scope.meeting_range` in `pipeline_config.json`. Task completion and whole-meeting completion are separate states. A full run records a meeting complete after the post-run CQs pass and results are saved.

The current Phase 10 and 11 CLIs refuse duplicate runs for the same repository, user, and WG with a shared execution lock before reading state. The lock does not cover separate checkouts, direct calls into the state manager, or manual loading commands. Run tasks that change the same database sequentially.
