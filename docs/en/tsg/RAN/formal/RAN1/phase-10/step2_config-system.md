# Task 2 — Configuration

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-10/step2_config-system.md)

Implement the configuration described in Spec §§2.1–2.4. Bring settings previously hardcoded across Phase 1–6 scripts into a single system.

## Design (Spec §§2.1–2.4)

### Configuration entries (`pipeline_config.json`)

| Category | Setting | Earlier locations |
|----------|---------|-------------------|
| Scope | Meeting range to process (starting at RAN1#84 and ending at the configured meeting) | Phase 1 ontology scripts |
| Environment | Knowledge graph connection (bolt://localhost:7687) | Phase 1, 2, and 6 Neo4j scripts (12+ places) |
| Environment | VectorDB connection (localhost:6333) | Phase 6 Qdrant scripts (5+ places) |
| Environment | 3GPP archive access | Phase 10 collection scripts |

> The pipeline configuration does not specify the embedding model, dimensions, or batches. `scripts/common/common/embedding_registry.py` defines the encoder per collection. V-4, the Phase 6–9 loaders, and Phase 11 TS-2 and TR-2 all read that declaration. The old `embedding` block with `model`, `dimension`, and `batch_size` never selected the actual encoder. It passed the configured name only to the Phase 11 completion record, which could then report a model that was never used. The block was removed. `config_loader` rejects `embedding.model`, `embedding.dimension`, and `embedding.batch_size` if supplied. Phase 11 records the model name from the embedding space actually used to load data (`p7_qdrant.Config.embedding_model`).

### State (`incremental_state.json`)

| Category | Content | Spec reference |
|----------|---------|----------------|
| Processing history | Result by meeting (success, failure, or pending) | §2.2 |
| Task metrics | Node counts, point counts, timestamps, and other measures | §4.2 |

## User configuration and working group selection

The `RAN1/phase-10` entry point expects `scope.wg = "RAN1"`. If `scope.wg` is omitted, the working group for that entry point is the default. You can adjust the meeting range and input and output paths for that group. To build a different group, use its entry point with its configuration. The loader refuses a different working group before looking up credentials.

Tasks 2 and 3 load Neo4j using the working group's default URI, the default database (`neo4j`), and the canonical `NEO4J_USER` and `NEO4J_PASSWORD` settings. Task 3 sets `NEO4J_URI` to that group's default address. Task 4 loads Qdrant at `localhost:6333` and passes the configured collection name to the loader. V-0 checks these targets before running. Using a remote database requires extending both the preflight check and the loader's connection settings.

The CLI validates the meeting ID format before accessing log or state paths. Normal collection checks the configured meeting range. `--validate-only` can revalidate an existing meeting outside that range. Revalidation succeeds only if at least one CQ result exists and all evaluations pass. When saving a report under an existing name, the script waits until the temporary file is complete before replacing the old report. It retains the old report if serialization, writing, or replacement fails.

## Outputs

With the default configuration, state is stored at `logs/tsg/RAN/formal/RAN1/phase-10/incremental_state.json`.
A user-supplied configuration uses `incremental_state.json` alongside that configuration file, unless an explicit state path is given.
Reading state does not save or move files. The first save creates the parent directory.

| File | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/config/pipeline_config.json` | Scope and environment settings. RAN2–5 use their own `phase-10/config/` |
| `logs/tsg/RAN/formal/RAN1/phase-10/incremental_state.json` | Processing state and history |
| `scripts/tsg/RAN/formal/RAN1/phase-10/core/config_loader.py` | PipelineConfig reads settings and StateManager reads and writes state |

## Spec mapping

| Spec item | Implementation |
|-----------|----------------|
| §2.1 Configuration categories | `pipeline_config.json` (scope and environment) |
| §2.2 State categories | `incremental_state.json` (processing history) |
| §2.3 D-3 Meeting identifier normalization | `normalize_meeting_id()` converts TSGR1_XXX to RAN1#XXX and removes the -e suffix |
| §4.1 V-2 Run parameter validation | `PipelineConfig.validate_meeting_id()` checks format and range |
| §4.1 V-3 Prerequisite tasks | `StateManager.is_task_completed()` |
| §4.1 V-4 Embedding space compatibility | `check_embedding_space()` in `validation/pre_check.py` ([Task 5](step5_orchestrator-validation.md)) |
| §4.2 State updates | `StateManager.complete_task()`, `complete_meeting()`, and `fail_task()` |

## Previous validation records

- PipelineConfig loaded all settings.
- V-2 checks passed RAN1#123 and rejected RAN1#200 (out of range) and INVALID (wrong format).
- D-3 normalized TSGR1_105-e to RAN1#105 and TSGR1_100b_e to RAN1#100b.
- The recorded state file showed 60 entries in the completion list and 15 in detailed state (two completed, 12 in_progress, one not_ready). These are separate counts.
- The state file retains the old pre-migration `embedding_model_version` entry (`openai/text-embedding-3-small`). `StateManager` drops it in memory when loading, leaves the file unchanged when reading, and omits it from the next save while preserving the rest of the records. This was checked with a copy of the actual state file in `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py`.

For state and history writes, the program finishes serializing a temporary file in the same directory and then replaces the previous file. Isolated file tests checked that serialization or replacement errors leave the old JSON intact. The Phase 10 and 11 CLIs use a lock to refuse overlapping runs in the same checkout, under the same user, and for the same working group before reading state. This does not coordinate with other checkouts, direct state manager calls, or manual loads. Run jobs that modify the same DB sequentially.
