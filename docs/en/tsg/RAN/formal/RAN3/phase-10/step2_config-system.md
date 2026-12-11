# Task 2: Configuration System (RAN3)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-10/step2_config-system.md)

Apply the configuration system in spec §§2.1–2.4 to RAN3. `pipeline_config.json` configures the Phase-10 and Phase-11 meeting scope, Neo4j connection, Qdrant collections, and FTP path. Preflight check V-0 confirms that downstream loaders use the same targets.

## Design (based on spec §§2.1–2.4)

### Settings (`pipeline_config.json`)

| Category | Setting | Value (RAN3) |
|----------|---------|--------------|
| Scope | WG | `RAN3` |
| Scope | meeting_range | start=91, end=133 (observed in `config/pipeline_config.json`) |
| Environment | Neo4j URI | `bolt://localhost:7689` (dedicated RAN3 instance) |
| Environment | Neo4j user | `neo4j` |
| Environment | Qdrant | `localhost:6333` (shared instance) |
| Environment | Qdrant collections | `ran3_tdoc_chunks`, `ran3_ts_sections`, `ran3_cr_chunks`, `ran3_tr_sections` |
| Environment | FTP base URL | `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/` |
| Environment | Embedding model | `BAAI/bge-m3` (1,024 dimensions, runs locally) |
| Environment | LLM | None. Phases 10 and 11 do not call an LLM, and `config_loader` rejects an `llm` block. |
| Path | source/derived | `data/corpus/tsg/RAN/formal/meetings/RAN3/{source,derived}/` |
| Path | logs | `logs/tsg/RAN/formal/RAN3/phase-10` |

> Keep model, dimension, and batch settings out of this configuration. `scripts/common/common/embedding_registry.py` defines the encoder for each collection. V-4, the Phase-6/7/8/9 loaders, and Phase-11 TS-2/TR-2 all use that definition. In the past the configuration had an `embedding` block with `model`, `dimension`, and `batch_size`. It did not select the encoder, but a model name could still reach the Phase-11 completion record even when that model was never used. The block was removed, and `config_loader` now rejects `embedding.model`, `embedding.dimension`, and `embedding.batch_size`. Phase-11 completion records read the model name from the actual loaded space (`p7_qdrant.Config.embedding_model`).

### State (`incremental_state.json`)

| Category | Content | Spec reference |
|----------|---------|----------------|
| processed_meetings | List of fully processed meetings. A prior inspection recorded 55 (#91 to #130), with #131 only in the detailed `failed` record ([README](README.md#saved-state-and-earlier-run-history)). | §2.2 |
| Per-task counts | Nodes, points, timestamps, and similar values | §4.2 |

### Differences between RAN1 and RAN3

| Item | RAN1 | RAN3 |
|------|------|------|
| Neo4j port | 7687 | **7689** |
| FTP path | WG1_RL1 | WG3_Iu |
| Qdrant collection prefix | `ran1_` | `ran3_` |
| TDoc ID pattern | R1-\d{7} | R3-\d{6} |
| Meeting folders | TSGR1_* | TSGR3_* |
| bis spellings | TSGR1_122b | TSGR3_99bis / 121-bis / 114bis-e |

## User settings and WG selection

The `RAN3/phase-10` entry point uses `scope.wg = "RAN3"`. When `scope.wg` is omitted, the entry point's WG is the default. You can adjust the meeting range and input or output paths for the same WG. To build another WG, select its entry point and its configuration together. The loader rejects a configuration for another WG before looking up credentials.

Task 2 and Task 3 Neo4j loaders use the WG's default URI and database (`neo4j`), along with `NEO4J_USER` and `NEO4J_PASSWORD`. Task 3 sets its `NEO4J_URI` environment variable to the same WG default. Task 4 writes to Qdrant `localhost:6333` and passes the configured collection names to the downstream loader. V-0 checks all those targets before execution. To use a remote database, update both preflight and downstream connection settings.

The CLI validates the meeting ID format before accessing log or state paths. Standard collection enforces the configured meeting range. `--validate-only` can revalidate an existing meeting outside that range. Revalidation exits successfully only when it runs at least one CQ and all CQs pass. To replace a same-named validation report, the writer completes a temporary file first. Serialization, writing, or replacement failures leave the existing report in place.

## Outputs

With the default configuration, state is saved in `logs/tsg/RAN/formal/RAN3/phase-10/incremental_state.json`.
With an external configuration, `incremental_state.json` lives next to the configuration unless an explicit state-path argument takes precedence.
Reading state writes or moves nothing. The first save creates missing parent directories.

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/config/pipeline_config.json` | Scope and environment settings |
| `logs/tsg/RAN/formal/RAN3/phase-10/incremental_state.json` | Per-meeting status |
| `scripts/tsg/RAN/formal/RAN3/phase-10/core/config_loader.py` | `PipelineConfig` and `StateManager` |

## Implementation against the specification

| Spec item | Implementation |
|-----------|----------------|
| §2.1 Configuration categories | `pipeline_config.json` (scope and environment) |
| §2.2 State categories | `incremental_state.json` (processed_meetings) |
| §2.3 D-3 Meeting ID normalization | `normalize_meeting_id()` handles three variants, including TSGR3_99bis → RAN3#99bis. |
| §4.1 V-2 Argument validity | `PipelineConfig.validate_meeting_id()` |
| §4.1 V-3 Prerequisite task status | `StateManager.is_task_completed()` |
| §4.1 V-4 Vector-space compatibility | `check_embedding_space()` in `validation/pre_check.py` ([Task 5](step5_orchestrator-validation.md)) |
| §4.2 State updates | `StateManager.complete_task()`, `complete_meeting()`, and `fail_task()` |

## Previous verification

- PipelineConfig loaded the full configuration, including Neo4j on port 7689 and the four ran3_* Qdrant collections.
- V-2 accepted RAN3#99bis, refused RAN3#200 as out of range, and refused INVALID for its format.
- D-3 normalized TSGR3_99bis to RAN3#99bis, TSGR3_121-bis to RAN3#121bis, and TSGR3_114bis-e to RAN3#114bis.
- StateManager loaded 55 processed_meetings entries and correctly recorded, read, and handled failed tasks.
- Legacy state retained the pre-migration `embedding_model_version` value (`openai/text-embedding-3-small`). `StateManager` drops the key in memory without writing. The next save removes it while preserving other records. This was checked on a copy of the actual state file with `scripts/tsg/RAN/formal/common/phase-10/test_embedding_space_gate.py`.

## Phase-11 configuration

`pipeline_config.json` includes a `phase11` block for periodic TS, TR, and CR updates that RAN3's Phase-11 reuses. It defines the input paths, output paths, and scope of each document type in one place per WG.

## Configuration loading interface

```python
from pathlib import Path
from core.config_loader import PipelineConfig, StateManager, normalize_meeting_id

cfg = PipelineConfig.load(Path("scripts/tsg/RAN/formal/RAN3/phase-10/config/pipeline_config.json"))
assert cfg.wg == "RAN3"
assert cfg.neo4j_uri == "bolt://localhost:7689"
assert cfg.qdrant_tdoc_collection == "ran3_tdoc_chunks"

state = StateManager(Path("logs/tsg/RAN/formal/RAN3/phase-10/incremental_state.json"))
assert "RAN3#99bis" in state.get_processed_meetings()

assert normalize_meeting_id("TSGR3_99bis") == "RAN3#99bis"
```

## Credential handling

| Item | Handling |
|------|----------|
| Neo4j password | `NEO4J_PASSWORD` environment variable. The configuration stores only the environment variable name. |
| Embedding credentials | Generate vectors using the local `BAAI/bge-m3` model without an API key. `config_loader` rejects an `embedding.api_key_env` setting. |
| `.env` loading | `load_dotenv(PROJECT_ROOT / ".env")` in `config_loader.py` |

The configuration holds environment variable names, not passwords. A missing variable is not necessarily rejected while loading. The WG axis registry supplies the default Neo4j URI. When the configuration has an explicit URI, that value is used.

---

## Related documentation

- [README](README.md)
- [Design specification](design-spec/new_meeting_update.md)
- [Step 1: Data Collection](step1_data-collection.md)
- [Step 3: ChangeDetector](step3_change-detector.md)

## File write verification

State is written to a temporary JSON file in the same directory and then replaced. Tests on temporary files injected serialization and replacement failures and confirmed the original records survived. Operational state and history were not modified. The current Phase-10 and Phase-11 CLIs share an execution lock for the same checkout, user, and WG. They refuse an overlapping run before reading state. This lock does not coordinate other checkouts, direct state-manager calls, or manual loads. Run operations that modify the same database sequentially.
