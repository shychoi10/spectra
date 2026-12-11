# Update meetings and specifications on your PC

**English** · [한국어](../../../common/process/internal_update_guide.md)

Use this guide after the [initial installation](internal_install_guide.md) when you need to bring new
material into your local environment. A **bounded meeting TDoc build** can grow by explicitly adding
the next meeting. In a **full working build**, Phase-10 updates meeting material and Phase-11 updates
Technical Specifications (TS), Change Requests (CR), and Technical Reports (TR). To add a specification
or release to a **bounded TS/TR build**, or to select other **bounded meeting reports, CRs, or email**,
start with a new source and data workspace and an independent, empty database environment.

Choose the path that matches your existing build. Run the commands from the repository root in WSL2
Bash on Windows.

| What you want to do | Where to start |
|---|---|
| Add one meeting or an inclusive meeting number range to a bounded TDoc build | [Add selected meetings](#14-add-meetings-to-a-bounded-meeting-tdoc-build) |
| Add a specification or release to your selection of TS/TR | [Check the bounded-build contract](#1-confirm-the-target-and-prerequisites), then [build the new selection separately](internal_install_guide.md#52-select-the-data-for-your-work) |
| Select a new meeting report, CR pack, or email message | [Check the bounded-build contract](#1-confirm-the-target-and-prerequisites), then [build the source type separately](internal_install_guide.md#52-select-the-data-for-your-work) |
| Run the first update after initial setup | [Prerequisites](#1-confirm-the-target-and-prerequisites) and [initial incremental history](#13-create-incremental-history-after-bootstrap) |
| Add one new meeting | [Workflow](#11-workflow-when-a-new-meeting-is-published) and [meeting commands](#2-update-meeting-materials) |
| Add a TS edition or CR/TR to a full working build | [TS](#3-update-ts-versions) or [CR/TR](#4-update-crs-and-trs) |
| Collect new email and incorporate it into the build | [Refresh and rebuild email](#6-recheck-email-and-the-features-you-use) |
| Resume or recover a failed run | [Read results and recovery records](#5-read-results-and-recovery-records) |
| Update the distribution while retaining personal changes | [Update the source code](#7-keep-local-changes-when-updating-the-release-source) |

```mermaid
flowchart TD
    A["Check the backup and update target"] --> B{"Which source type?"}
    B -->|Add to a bounded meeting TDoc build| H["Add the selected meetings<br/>Validate the cumulative TDoc KG and VDB"]
    B -->|New meeting in a full build| C["Phase-10: collect and parse<br/>TDoc KG, decision KG, then VDB"]
    B -->|TS, CR, or TR in a full build| D["Phase-11: check earlier tasks<br/>Update the selected material"]
    B -->|New specification or release for bounded TS/TR| I["Build the selection in<br/>a new independent environment"]
    B -->|Select a meeting report, CR pack, or email message| I
    C --> E["Check post-update CQs and completion history<br/>Rerun with validate-only if needed"]
    D --> F["Read the post-update report<br/>in the run folder"]
    E --> G["Run real KG queries and vector search<br/>Verify the features you use"]
    F --> G
    H --> G
    I --> G
```

A **Task** is an individual operation in the pipeline. The **state file** holds its processing history.
A **competency question (CQ)** checks that the ontology supports the required questions and constraints.
For an initial build from original documents in a new environment, follow **bootstrap** in the installation guide.

## 1. Confirm the target and prerequisites

Use the dedicated addition runner in [§1.4](#14-add-meetings-to-a-bounded-meeting-tdoc-build) for a
meeting TDoc build made with `--build-mode bounded --data-kind tdoc`. The Phase-10 and Phase-11
configuration and Task history in §§1.1–1.3 apply to **full working builds**.

An RAN1–RAN5 TS/TR build made with `--build-mode bounded` keeps the initial SHA contract for the
original documents and their bodies and checks identity and content in the knowledge graph (KG)
and vector database (VDB). Selections across multiple WGs and TS/TR types using `--document` keep
the same contract. The preflight rejects Phase-10 meeting updates and the existing Phase-11
`--task` and `--dry-run` paths for this scope. Query the current edition, or build a new specification
or release in a new source and data workspace and an independent database environment. See
[the installation guide, §5.2](internal_install_guide.md#52-select-the-data-for-your-work) for the selection options.

Final meeting reports (`--data-kind meetings`), CR packs (`--cr-pack WG:Release:HTTPS_URL`), and email
messages (`--mail-message WG:archive_code:msg_id`) also build independently by type in RAN1–RAN5.
To select more material, prepare a new source and data workspace and an independent, empty database
environment and follow §5.2 of the installation guide. A meeting report build includes the document,
meeting, and agenda metadata from the official TDoc list, the final decision graph, and the decision
text VDB. A CR build uses verified cover information from the selected pack for the document KG and
its text for the VDB. Check relationships to changed or affected TS clauses, WorkItems, and final
dispositions in a full build with the prerequisite evidence. An email build creates an email-only
(E-only) KG and VDB for the selected messages and leaves the TDoc graph (D) empty. The selected
messages also define the threads, so check preceding and following context within that scope.

CQs for selected sources compare the chosen originals and their body hashes against the actual KG
and vectors. A full working build continues to use the existing gates and CQs that require all inputs
and prior relationships. Review the plan for any new material and resource limits, keeping the
existing `scope.json` and `state.json`. Distinguish an initial build from source through KG and VDB,
resuming the same run, and adding material after a build has completed.

Before updating, prepare the databases, original documents, local model, and installation virtual
environment used on this PC. Select the working group (WG) and the meeting or specification number.
When writes have finished, make a [backup from a single point in time](internal_backup_guide.md).
Preserve any local changes to code or configuration made after installation so the same environment
can be restored.

The examples use RAN1. For another working group, change `WG` and verify the paths and settings
reported. Set `PY` to the absolute path to Python in the installation virtual environment.
The smoke test's `source_only_work_root` does not contain a virtual environment, so keep the `PY` from
the installation guide. For the CPU profile, use the absolute path to
`scripts/common/bootstrap/.venv-cpu/bin/python`. The `.venv` default below is for the GPU profile.
Set the right value in a new terminal before running the examples.

```bash
cd "$(git rev-parse --show-toplevel)"
PY="${PY:-$PWD/scripts/common/bootstrap/.venv/bin/python}"
if [[ "$PY" != /* || ! -x "$PY" ]]; then
  printf 'Stopped: Set PY to the absolute path to Python in the installed release virtual environment.\n' >&2
  exit 1
fi
export PY
WG=RAN1
P10="scripts/tsg/RAN/formal/$WG/phase-10"
P11="scripts/tsg/RAN/formal/$WG/phase-11"
P10_CONFIG_DIR="$PWD/$P10/config"
P11_CONFIG_FILE="$P10_CONFIG_DIR/pipeline_config.json"
"$PY" -m pip check
"$PY" -B scripts/common/bootstrap/doctor.py --no-network
"$PY" -B "$P10/pipelines/meeting_pipeline.py" --help
"$PY" -B "$P11/pipelines/ts_pipeline.py" --help
```

After `--help` prints successfully, open `phase-10/config/pipeline_config.json` and check `scope.wg`,
`meeting_range`, the database addresses, and the `phase11` specification scope. In RAN5, the TS
configuration uses subdirectory names from the actual TS input directory as its specification list
**only when the `scope_specs` key is omitted**. An explicit `[]` is an empty scope. Complete the
initial build and prepare the TS inputs before relying on discovery.

The WG in the command's path must agree with `scope.wg` in the configuration. Change the `WG`
and configuration paths together for another working group. The update also checks that the actual
load destinations match those used in preflight. Phase-11 passes the configured Neo4j URI,
account, and password and Qdrant host, port, and source-specific collection to the loaders.
Register the collections in the local embedding registry and use `neo4j` as the database name.
Configuration pointing to another WG's default database or collection is rejected before execution.
Phase-10 uses its existing WG-default Neo4j endpoint and `localhost:6333`. Changing these requires
updating the downstream loaders as well. When connecting a custom destination for the first time,
verify the target by loading and querying a small sample.

| Operation | Prerequisites | History and checks |
|---|---|---|
| Meeting update | In-scope meeting, official material, and the WG's KG and VDB | Phase-10 status by Task and meeting CQs |
| TS update | In-scope TS, access to the archive, and the WG's KG and VDB | Collection, KG, VDB, entity synchronization, and TS CQs |
| CR update | Phase-10 Task 2 history for the meeting, TS-1 history, and CR inputs | Collection, CR KG, CR VDB, and CR CQs |
| TR update | TS-1 history, original TR, and reviewed TR impact CSV | Collection, TR KG, TR VDB, and TR CQs |

The pipelines use their own execution history to check prerequisites. Phase-10 and Phase-11 history
may still be empty even if the initial build loaded nodes. For the first update, run the required
Tasks as described in [§1.3](#13-create-incremental-history-after-bootstrap).

**What `--dry-run` checks:** Before writing actual results, state, or logs, this option queries the
configured vector space, access to the intended downloads, and other prerequisites. The checks
need network access and the KG and VDB. Confirm completion by actually running the update and
checking its results afterward.

`--auto` selects targets automatically. Do not combine it with a positional meeting ID, TS/TR
number, or an individual `--task`. The runner rejects mixed selection modes before starting.
Some stages still read all retained inputs to keep cross-references intact, even with a narrow
meeting or specification selection. In particular, the CR VDB reparses and embeds all retained CR
inputs for the WG. Review `processing_scope` and `input_root` in the plan and results to determine
the actual workload.

### 1.1 Workflow when a new meeting is published

1. Check the meeting ID and whether the material is available in the official listing and the
   WG's folder. Keep the initial `scope.json` and download records as evidence of that run.
2. Extend `scope.meeting_range.end` in your active `pipeline_config.json` to include the meeting.
   Keep the existing incremental start number, state file, and settings for other WGs. For your first
   update, set the operating scope as described in [§1.3](#13-create-incremental-history-after-bootstrap).
   Narrowing the range does not delete existing database material. Review the intended deletions and
   references separately when clearing data.
3. Check actual collection and processing scope and the resources available. Start by specifying one
   meeting and running `--dry-run`, then perform the real execution and post-update CQs in §2.
   Update any TS edition required for the meeting as in §3, then CRs as in §4.
4. Check new originals, new and changed identities, failures, pending inputs, and the CQ results.
   Try a search and answer that use the material to verify the user workflow. Confirm completion
   before moving to the next meeting.
5. For recurring updates, inspect the detected targets with `--auto --dry-run` and then run
   `--auto` using the same configuration and state. Because selection depends on scope and processing
   history, start with explicit targets.

Run long updates in Bash in a regular terminal. Give the agent the summary and only the relevant
error excerpt. `run_bootstrap.py --status` reports the initial build. Use the execution history and
post-update report in the relevant section here for Phase-10 or Phase-11 status.

After integrating a new meeting, **preserve the previous original documents, parsing inputs, and
processing history together.** Task 2 rebuilds the JSON-LD and KG from retained Phase-1 inputs.
Task 3 builds decision instances from all retained reports. Those inputs let you check the source
of earlier relationships and the scope affected by cleanup.

### 1.2 Keep custom configuration and state together

| Runner | Value expected by `--config` | Example |
|---|---|---|
| Phase-10 meeting | Directory containing `pipeline_config.json` | `--config "$PWD/$P10/config"` |
| Phase-11 TS, CR, and TR | The `pipeline_config.json` file | `--config "$PWD/$P10/config/pipeline_config.json"` |

The remaining commands use `P10_CONFIG_DIR` and `P11_CONFIG_FILE`. If you use custom settings,
point the two variables to **the directory and file for the same configuration**. Use absolute
paths to avoid differences in how the runners resolve them.

Even if you specify the default configuration file explicitly, Phase-10 reads the existing
`logs/tsg/RAN/formal/<WG>/phase-10/incremental_state.json`. Follow these steps when moving to a
custom configuration directory for the first time.

1. Let any existing run finish, then back up its configuration and state.
2. Copy the existing Phase-10 state file alongside the new configuration file.
3. Keep the existing `state_file` path for Phase-11 or set it to the matching new location.
4. Use the same configuration for preflight, execution, and recovery.

Compare state history with the actual databases before running. Connecting to an existing database
with empty history can make a completed meeting look new.

### 1.3 Create incremental history after bootstrap

It is normal for Phase-10 and Phase-11 to have no state file immediately after the initial build.
The state manager starts with empty history and creates the file when a Task actually runs.
Bootstrap completion and database nodes are not substitutes for incremental history.

Create a history during your first update.

- **Meeting:** Explicitly select one meeting and run the full command in
  [§2](#2-update-meeting-materials). Check Tasks 1 through 4 and the post-update CQs.
- **TS:** First run the full update in [§3](#3-update-ts-versions) to create TS-1 history.
- **CR and TR:** Continue after TS-1 finishes. CR also requires a real completed meeting record
  from Phase-10.

Before starting from Task 2, 3, or 4, or using the TS runner's `--task 2`, make sure the required
earlier history exists.

> **Check the meeting range and incremental history before using `--auto`.** With empty Phase-10
> history, **all existing meetings within the configured operating range** can be selected.
> Incremental history alone cannot identify meetings already built by bootstrap.

For the first update, set the meeting start and end in your personal operational settings to the
actual range of new meetings to update. Confirm that one explicitly selected meeting completes.
Keep the same settings and state and extend the end number when needed. If you intend to reprocess
older meetings, explicitly include that range and record what ran. Preserve the initial bootstrap's
scope and evidence as records of that build.

To check state path and resume behavior in isolation, run the command below. The test uses synthetic
state and temporary sources only and covers empty state, prerequisites, resume after failure, and
default and custom paths for all five WGs. Verify actual downloads, KG/VDB loading, and CQ success
separately with an explicitly selected target.

```bash
"$PY" -B scripts/tsg/RAN/formal/common/phase-11/test_runtime_state_paths.py -v
```

Shared regression tests for meeting IDs, report classification, and the embedding space also use
synthetic inputs by default. To audit real local state or the local corpus, use the relevant test's
`--audit-local` option. That mode reports failure when required real material is missing. Record
synthetic regressions separately from local-data audits. See the
[bootstrap testing guide](../../reference/scripts/common/bootstrap/README.md#checks) for commands and conditions.

### 1.4 Add meetings to a bounded meeting TDoc build

After completing a `bounded` TDoc build for RAN1–RAN5, you can add **one new meeting or an inclusive
number range from the same WG**. For example, after building RAN1 meetings 115–116 you could add 117
and later 118–119. Keep the initial `scope.json`, bootstrap state, originals, and expected-count
contract and record each addition separately. This command does not replace a meeting's edition or
remove existing material.

Back up the existing build and point `PY` from §1 to Python in the actual installation virtual
environment. The example adds meetings 117–118 to an environment that **already contains 115–116**.
Replace the numbers with the meetings you need.

```bash
"$PY" -B scripts/common/bootstrap/bounded_meeting_update.py --scope RAN1:117-118 --plan
```

Planning only reads local files. It does not write, download, or connect to a database. Verify the exact
folders in `selection.meetings` and the `processing_scope`. **Only newly selected meetings are
downloaded and embedded**, but the metadata KG processes the entire cumulative TDoc list.
Organization name normalization and links to shared reference entities can be reapplied to earlier
meetings, so make a backup. A meeting can contain thousands of documents. Do not estimate download
volume or time from the number of meetings alone. The completion check compares document and chunk
identities and stored vector values across both initial and added meetings. It re-encodes a
representative chunk from each TDoc, so the number of existing documents also affects verification
time. It checks stored vectors in batches of at most 256.

After reviewing selection and available disk and memory, use `--execute`. The installer's
`RESOURCE_ARGS` are not transferred automatically to this Python command. To set a budget for an
addition, use the environment variables below. The values retain 10 GiB of available disk, allow
5 GiB of new usage, and retain 2 GiB of available memory. They are examples, not estimates of total
required capacity.

```bash
export SPECTRA_MIN_FREE_BYTES=10737418240
export SPECTRA_MAX_NEW_BYTES=5368709120
export SPECTRA_MIN_AVAILABLE_MEMORY_BYTES=2147483648
```

If no memory threshold is given, the runner uses 2 GiB. It reads the installation profile from
the virtual environment used by `PY` and passes it to child processes. Each addition generation
records the disk baseline and resource policy in `resources.json`. **Use the same budget when first
running a generation and when using `--retry`.**

```bash
"$PY" -B scripts/common/bootstrap/bounded_meeting_update.py --scope RAN1:117-118 --execute
```

To use an exact electronic, bis, or venue-suffixed folder, or add a meeting after the end of the
bundled list, look up its official 3GPP folder name and pass it explicitly. The folder below
illustrates the format. Verify and substitute a folder that has actually been published.
Repeat `--meeting` to add multiple meetings.

```bash
"$PY" -B scripts/common/bootstrap/bounded_meeting_update.py \
  --scope RAN1 --meeting RAN1:TSGR1_127-e --plan
"$PY" -B scripts/common/bootstrap/bounded_meeting_update.py \
  --scope RAN1 --meeting RAN1:TSGR1_127-e --execute
```

Number ranges select from the bundled meeting list. An exact new folder can be specified without
changing that list. The original Phase-10 collector verifies the official path and remote file
listing at runtime. Do not guess electronic or venue suffixes from the meeting ID. The runner
rejects folders that normalize to the same meeting or a meeting already in the build.

The addition reuses Phase-10 collection, TDoc KG, and TDoc VDB handlers. It uses one parsing worker
and monitors subprocess memory and disk usage throughout. Before KG loading, it checks linked
SHACL on the cumulative Phase-1 JSON-LD. After loading, the same checks as in the initial build
compare TDoc list identities, meeting links, actual bodies, the entire vector chunk set, and
retrieval results. **These checks are specific to TDocs. They are separate from extracting meeting
report decisions and running the full TS, CR, TR, or email CQs.**

If a normalization change makes the contributor organization (`source`) in an existing chunk
disagree with the current KG, the runner reports the document numbers and withholds completion.
Check the organization filters in the older vectors too. Review what changed in the KG using the
backup and stage records, then restore the backup or rebuild in a separate environment.

Run records are under `logs/common/bootstrap/bounded/<namespace>/updates/`. Its `state.json`
keeps completed meetings, the current stage, file checkpoints, and database checkpoints.
Each `<generation>/result.json` records that addition's scope and actual validation results.
During a long run, read the saved progress from another terminal with this command.

```bash
"$PY" -B scripts/common/bootstrap/run_bootstrap.py --status
```

If the checkpoint records a stage failure, resolve its cause and add `--retry` to the
**same selection**. Completed stages are skipped and work continues from the failed stage.
The runner rejects resumption when code, existing originals, the initial contract, or database
identity has changed. It also refuses to accept unrecorded partial output automatically, such as
after a forced shutdown. Compare the saved state with the partial material and consider restoring
from backup first.

```bash
"$PY" -B scripts/common/bootstrap/bounded_meeting_update.py \
  --scope RAN1:117-118 --execute --retry
```

Use the same dedicated runner for later additions. Do not run the original bootstrap again with a
different scope or widen the original build by manually editing `scope.json`, the state file, or hashes.

### Test the update path on a small input before collecting a full scope

The initial `install.sh --smoke --allow-cpu` checks Phase-10 with a specific meeting listing, a final meeting report, and one TDoc. It checks Phase-11 TS-0 through TS-3 with one pinned TS. It records the update tasks' exit codes, completion states, and post-update CQs separately. The representative CR and TR parsing and loading checks are separate from the Phase-11 incremental CR and TR updates. For the first run, follow [section 5.1 of the installation guide](internal_install_guide.md#51-%EA%B3%B5%EC%8B%9D-ts-%ED%95%9C-%EA%B0%9C%EB%A1%9C-%EC%B2%98%EC%9D%8C-%EA%B2%80%EC%A6%9D%ED%95%9C%EB%8B%A4).

To run Phase-10 with a small selection of your own, set `collection.source_manifest` in your personal `pipeline_config.json` to a path relative to the repository root. Use the following JSON format. Fill in each URL, file size, and SHA-256 after checking the official source.

```json
{
  "schema": 1,
  "wg": "RAN1",
  "meeting": "TSGR1_115",
  "scope": "selected_files",
  "files": [
    {"path": "Docs/selected_original.zip", "url": "https://www.3gpp.org/ftp/…/Docs/selected_original.zip",
     "bytes": 1, "sha256": "64-digit SHA256 verified against the official original"}
  ]
}
```

This block illustrates the format. For a pinned input you can run, see `formal_samples.inputs` in `scripts/common/bootstrap/config/smoke_manifest.json`. Include the meeting listing and final meeting report, which the Phase-10 collection completion check expects. Limits are 64 MiB per file, 256 MiB total, and 256 files. The collector checks the specified meeting and file identities and downloads only the selected files. It reuses existing files if their size and SHA-256 match. With no manifest, it uses the standard full-meeting collection path.

Extraction checks existing nonempty folders against the source ZIP. If an existing file at the same path has different contents, it preserves the extracted files and stops before conversion and loading. Find out whether the archive changed or the files were edited locally, save any files you need separately, and decide how to handle the existing extraction. Rerun to fill in missing files from the same archive. Extraction does not synchronize by deleting extra files from an existing folder.

**The CQ requirements still apply to a smaller selection.** If the selection does not satisfy a CQ's prerequisites, inspect the failure and add the required material.

For Phase-11, pin a TS version with `phase11.ts.pinned_archives`. For example, with `scope_specs: ["38.211"]`, place the following in the same `ts` configuration.

```json
"pinned_archives": {
  "38.211": {
    "filename": "38211-j50.zip",
    "bytes": 1249041,
    "sha256": "9884e06d1991484ae295f1b9073870c6c2b1c82de32af3b2d9e0d974fcc1e0d7"
  }
}
```

Version pinning is available in the RAN1 through RAN5 TS collectors. In pinned mode, supply a pin for every selected specification. The collector verifies the downloaded bytes before proceeding with the normal TS workflow. Omit the pins to use the latest-version workflow. Keep the input and configuration of an in-progress run unchanged. Plan a new scope or version as a separate run. Completion of a meeting with selected files is distinct from full collection. To collect the same meeting in full, create a new personal configuration directory without `source_manifest` and run with separate state.

## 2. Update meeting materials

Phase-10 uses the same default Neo4j endpoint, account, and database for the WG as the loaders in Tasks 2 and 3. Point Task 3's `NEO4J_URI` environment variable at that same endpoint. Task 4 loads to `localhost:6333` and passes your configured TDoc collection name to the loader. The V-0 preflight stops the run if the targets differ. This database check does not apply to the collection-only Task 1.

The following example targets RAN1#115. Select the meeting you actually want to update on your PC and verify that it is inside the configured meeting scope. Selecting the same meeting uses its reprocessing path.

For electronic meeting folder suffixes (`_e`, `-e`, and `_Electronic`) and location suffixes, check the [meeting naming table in the installation guide](internal_install_guide.md#select-exact-regular-bis-and-electronic-meeting-folders). Pass the normalized meeting ID as the positional argument and the original folder name from the official listing to `--ftp-folder`. The ID of a bis meeting follows the suffix of its actual source folder. In RAN1, `TSGR1_122bis` is `RAN1#122bis`, whereas `TSGR1_122b` is `RAN1#122b`. The IDs are not interchangeable. Use the actual source listing and existing meeting identity to fill in `MEETING`. If the number is outside the current `scope.meeting_range.start` and `end`, back up the configuration and run history, then expand the active Phase-10 configuration. Keep the completed bootstrap scope.

For personal settings, pass the absolute configuration directory to `--config`. The pipeline reads its `pipeline_config.json`. The default configuration keeps state with operational logs, whereas a personal configuration keeps state in the configuration directory. Preserve the location of the existing history and use the same configuration for preflight, processing, and post-update checks.

```bash
MEETING='RAN1#115'
FTP_FOLDER='TSGR1_115'
"$PY" -B "$P10/pipelines/meeting_pipeline.py" "$MEETING" --ftp-folder "$FTP_FOLDER" --config "$P10_CONFIG_DIR" --dry-run
```

After the selected meeting passes preflight, run the full update as follows.

```bash
"$PY" -B "$P10/pipelines/meeting_pipeline.py" "$MEETING" --ftp-folder "$FTP_FOLDER" --config "$P10_CONFIG_DIR"
"$PY" -B "$P10/pipelines/meeting_pipeline.py" "$MEETING" --config "$P10_CONFIG_DIR" --validate-only
```

**Check the outcome.** A full run collects and parses the input, loads the TDoc and decision graphs, updates the TDoc vector database, and runs the post-update CQs. It records the meeting as complete after saving a report with one or more evaluated checks, all passing. A CQ failure, an empty result, or a validation exception records `partial` in the execution history and exits with code 1. The meeting stays `in_progress`. Check this run's exit code, execution history, meeting state, and CQ report together.

Task 2 generates TDoc JSON-LD, checks within-document property constraints with `validate_formal_shacl.py --wg <WG> --phase 1`, and then runs the KG loader. A failed check prevents loading and stops the task from being recorded as complete. See the [ontology guide](internal_ontology_guide.md) for the scope of that check and the complete cross-document relationship audit. The incremental check does not establish a new initial-build expected-count contract or replace full-build checks.

`--validate-only` reruns the CQs against the current database and saves a new report. To update the completion history of a failed full run, fix the cause and rerun the full command for that meeting. A standalone validation or a successful single task does not replace the full completion record.

To recover one task, resolve the failure and run that task by number.

```bash
"$PY" -B "$P10/pipelines/meeting_pipeline.py" "$MEETING" --config "$P10_CONFIG_DIR" --task 3
"$PY" -B "$P10/pipelines/meeting_pipeline.py" "$MEETING" --config "$P10_CONFIG_DIR" --validate-only
```

Tasks 2, 3, and 4 have prerequisite checks. Read the preceding tasks' failure or pending records and inspect the actual inputs before recovering the necessary task. Automatic detection, `meeting_pipeline.py --auto`, finds targets from the configured scope and current processing history. Start with explicitly selected meetings so you can verify the targets and results.

## 3. Update TS versions

Select a TS in the scope configured for the WG. Replace the example number as needed.

```bash
TS=38.211
"$PY" -B "$P11/pipelines/ts_pipeline.py" "$TS" --config "$P11_CONFIG_FILE" --dry-run
"$PY" -B "$P11/pipelines/ts_pipeline.py" "$TS" --config "$P11_CONFIG_FILE"
```

A full run applies the collected version to the KG and vector database, synchronizes entities, runs post-update CQs, and saves execution records. Run collection, KG, vector database loading, and entity synchronization separately with `--task 0`, `--task 1`, `--task 2`, and `--task 3`, respectively. The entity synchronization runner rechecks all entity input for the WG. A specified TS number identifies the status and post-update CQ target. When omitted, the target comes from `phase11.ts.scope_specs`. Check the WG's input and existing KG and vector database before running. The TS-3 post-update CQs verify that source sections exist for each target TS, and that each entity has its required definition link to a section of the right specification. The source sections are required even when there are zero entities. An individual task's success does not stand in for full update completion.

Separate multiple specification numbers with spaces. Use `--auto` to detect changes. When adding a new TS, check `phase11.ts.scope_specs`, the WG specification mapping, and the inputs. With no `phase11.ts.pinned_archives`, the Phase-11 collector selects the latest ZIP in the specification folder. To pin a version, set its file name, size, and SHA-256 using the [small update configuration](#test-the-update-path-on-a-small-input-before-collecting-a-full-scope). Keep the selected version with its source evidence record.

TS-1 reparses the WG's TS structure, runs the same structure and SHACL checks as the initial build, and replaces the target scope in the existing KG. RAN1 through RAN3 validate the generated JSON-LD. RAN4 and RAN5 validate the parsed results used by their direct loaders. If either check fails or is interrupted, the task neither deletes nor reloads the existing graph and does not record completion. See the [ontology guide](internal_ontology_guide.md#where-ontology-definitions-live-and-what-they-mean) for validation coverage.

References for a new Release come from the reparsed TS. The original Phase-1 reference files and identity checks stay in place. Additional references go to `ontology/output/tsg/RAN/formal/instances/phase-1/<WG>/ts-update-references/`. The run loads only references that pass structure and SHACL checks. Find their paths and SHA-256 values in the TS-1 `reference_inputs` record. The specification's abstract Spec hub must already have been validated. When introducing a new specification, prepare its Phase-1 specification input and hub as well.

A TS vector database update uses the same final chunks split by sourceContext for validation, saving, embedding, and loading. RAN3 and RAN5 also update the corresponding TS P1.2 derived text and collection. A failed supplementary stage leaves the TS vector task `PARTIAL` without a completion record. If existing derived points do not identify their owning specification with `specNumber`, the task stops because it cannot verify a selective replacement. Back up that derived collection and its inputs and identify the scope of a full rebuild. Preserving other specifications during a selective update requires derived points with the new specification number recorded.

If a TS or TR is collected successfully but its KG or vector database update is interrupted, the next full automatic run reprocesses the incomplete target even if its remote version is unchanged. Collection version and full completion history are kept separately. If some external relationships cannot be reattached to the new TS sections, the task reports failure and preserves a `pending` retry record. Check the material and relationship targets, then rerun TS-1 on the same target. The record marks sections removed in the new version as `dropped`.

## 4. Update CRs and TRs

For CRs, verify the prerequisite run history for the selected meeting and TS structure.

```bash
"$PY" -B "$P11/pipelines/cr_pipeline.py" "$MEETING" --config "$P11_CONFIG_FILE" --dry-run
"$PY" -B "$P11/pipelines/cr_pipeline.py" "$MEETING" --config "$P11_CONFIG_FILE"
```

CR-1 (KG) reparses all stored CR inputs for the WG, generates loader inputs, and loads those that pass the same structure and SHACL checks used for the initial build. A CR-1 rerun preserves the CR-0 collection history and resets previous KG and vector completion marks. After the new CR-1 finishes, CR-2 (vector database) can run on its own. A failed check prevents loading and the task completion record. See [the ontology guide's validation coverage](internal_ontology_guide.md#where-ontology-definitions-live-and-what-they-mean) for the distinction between the SHACL gate and the full relationship audit.

For TRs, select a specification with the actual WG source and impact CSV ready.

```bash
TR=38.901
"$PY" -B "$P11/pipelines/tr_pipeline.py" "$TR" --config "$P11_CONFIG_FILE" --dry-run
"$PY" -B "$P11/pipelines/tr_pipeline.py" "$TR" --config "$P11_CONFIG_FILE"
```

For a TR graph update, the run loads the inputs after the same structure and SHACL checks as the initial build. The structure check compares the TR number, version, title, status, and impact relationships with the current parsed inputs, CSV, and evidence. RAN1 through RAN4 validate the generated JSON-LD. RAN5 validates a projection of the JSON used by its direct loader. If either check fails, the run skips loading and does not record task completion.

A live TR-2 run first checks for the selected TR's Phase-5 metadata entry. If the entry is missing, it stops before parsing, replacing files, or loading vectors. Complete the WG's Phase-5 parsing and loading for that target, then retry. TR-2 with `--dry-run` reads the existing vector point count without creating an embedding model. Chunking the source and generating new vectors takes place in the live run.

The current parsed text determines the RP numbers for Study Items and Work Items. If the new source contains no number or several candidates for the same role, that property is cleared so that the previous version's number does not carry forward. Properties maintained by other code are preserved.

`tr_impact_mapping.csv` contains reviewed source excerpts and editorial judgments. To prepare the impact assessment for a new TR, follow [TR impact inputs and evidence review](internal_ontology_guide.md#update-tr-impact-inputs-and-evidence). Run automatic detection and explicit target selection separately.

**Check the outcome.** For Phase-11, read the post-update validation report in the run directory. The same option checks different things in the two phases.

| Option | When and what it checks |
|---|---|
| Phase-10 `--validate-only` | Meeting CQs after loading |
| Phase-11 `--validate-only` | Prerequisites before running |

In Phase-11, TS and TR updates evaluate CQs per target. A CR update uses one CQ run across the full scope to determine the result for this run's meetings. **Recording an applied change as complete requires actual CQ evaluation**, as in Phase-10. One or more checks, excluding `SKIP`, must be evaluated and pass. The run records a target as complete after saving the report and finishing the validator. Failed CQs, empty results, all-`SKIP` results, and validation or save exceptions leave the target incomplete.

For TS or TR, `--auto` can finish after the collection check alone. Distinguish the following outcomes.

| Run outcome | What to find in the history | What completion means |
|---|---|---|
| Changes applied | `SUCCESS` and actual CQ evaluation results | The run applied and validated the targets it processed. |
| Changes checked, no update | `SUCCESS`, `cq_result: NO_CHANGES`, and matching positive values for `total_scanned` and `unchanged_count` in `metrics` | The versions in scope were unchanged. Existing completion records remain in place, and this run did not reevaluate CQs. |
| No target to check | `SUCCESS`, `cq_result: NO_TARGETS`, and `total_scanned: 0` | The run found an empty scope. Check the settings and tracked specification list. This is distinct from comparing versions or evaluating CQs. |

A TS or TR whose KG or vector update is incomplete stays eligible for the next full run, even if its remote version is unchanged. When processing several targets, a run preserves the completion records of targets that met the CQ conditions. If some or all targets fall short of the completion conditions, the final status is `PARTIAL` or `FAILED` and the exit code is 1. **Check the final status, exit code, per-target history, and CQ outcomes together.**

For `PARTIAL` or `FAILED`, fix the actual problem and rerun the necessary task. Read any `SKIP` or undetermined item against the original conditions for that check and record what you verified.

## 5. Read results and recovery records

| Location | What to check |
|---|---|
| `logs/tsg/RAN/formal/<WG>/phase-10/` | Meeting run logs, history, and validation reports |
| `logs/tsg/RAN/formal/<WG>/phase-11/` | TS, CR, and TR run logs, history, and validation reports |
| `logs/tsg/RAN/formal/<WG>/phase-10/incremental_state.json` (default configuration) | Actual per-task meeting history |
| Configured `phase11.state_file` (default `logs/tsg/RAN/formal/<WG>/phase-11/phase11_state.json`) | Actual per-task TS, CR, and TR history |

When using a personal Phase-10 configuration, check for `incremental_state.json` beside that configuration file. An explicit state path and the `phase11.state_file` setting take precedence over defaults. Reading state does not save or move it.

Check the number processed in this run, failed and pending targets, CQ counts and outcomes, source versions, actual collections, and output files. Distinguish earlier completions in the state file from this run's results. Also check that rerunning the same material preserves the identity and counts of nodes, relationships, and points. This property is called **idempotence**.

A rerun moves a completed target to `in_progress` immediately before writing. A run interrupted during writes therefore stays incomplete. A successful standalone task rerun describes that task only. The full completion record follows the full run and its post-update CQs. A `--dry-run` or a `NO_DATA` outcome without writes preserves previous completion state.

Choose recovery based on what changed.

- **Resume a failed task with the same input.** Read the last logs and check the inputs and the database changes. Rerun the task with the same source and configuration, then run the complete post-update validation.
- **Restore an earlier generation of inputs, schemas, and models.** Use a [point-in-time backup](internal_backup_guide.md) that matches the sources, settings, state, and databases. A single database transaction cannot roll back an entire run of multiple tasks.

Update one run at a time for a given repository and WG. Phases 10 and 11 use the same WG execution lock from before reading state until the run finishes. If a run already holds the lock, the next run stops before starting. Retry when the first finishes. State writers also check whether the state changed after they read it and reject overwriting it with an older state. Separate code copies do not share this lock even if they use the same database. In that case, the operators must coordinate the runs. For changes to the embedding model or chunker, follow the [re-embedding policy](../../tsg/build/standards/reembedding_policy.md) and check anchors and chunk identities that refer to existing points.

## 6. Recheck email and the features you use

The initial E0–E5 workflow for all email stages, including TDoc anchors, is part of bootstrap. It covers collection, normalization, loading, anchor generation, and validation. The resulting contracts are tied to the source SHA-256 values, normalization output, and database checkpoint identities. To handle new email, choose either **rebuild the working deployment** or **refresh only the source collection**.

### 6.1 Add new email to a working deployment

If you need only specific messages, use `--mail-message` from [section 5.2 of the installation guide](internal_install_guide.md#52-select-the-data-for-your-work) to build an email-only (E-only) KG and vector database with new source and data directories and empty, isolated databases. This path checks selected messages and partial threads with dedicated CQs. It is separate from the full E0–E5 email procedure below.

To rebuild a **full working deployment** with TDoc anchors and E0–E5:

1. Make and keep a [point-in-time backup](internal_backup_guide.md) of the existing deployment. Prepare a new source folder and an **independent Docker daemon with empty databases**, and choose a working scope using [section 5.2 of the installation guide](internal_install_guide.md#52-select-the-data-for-your-work). A new folder connected to your existing databases is not an independent build.
2. Follow [section 5.3 of the installation guide](internal_install_guide.md#53-inputs-that-require-reading-the-original-documents) to prepare E0 sources and normalization for the new build. Review your E5 questions and evidence again. Fix these inputs for the run, then [start the build](internal_install_guide.md#7-start-the-build).
3. Verify the E0–E5 gates, graph queries, search, and the features you will use for the selected scope. Switch your connections to the new deployment after verification and keep the existing deployment until then. Check the installer's data-type scope and plan for the size of the collection.

This procedure rebuilds email with a new set of contracts. **Incrementally updating email in an existing database** is a development task. It needs to connect collection contracts and CQs, E5 review, and the generation, loading, and validation of changed chunks and anchors. Preserve the initial bootstrap state and contracts. Deleting the state or editing its SHA-256 values to resume the initial build does not implement incremental updates. See the [ontology guide](internal_ontology_guide.md) for connecting input creation and validation.

The first E4 measurement contract for a new build records the graph and anchor state, counts by channel, and reproducible SCI samples for the chosen scope. Later checks compare the actual data with these measurements and samples. Older contracts that lack the required fields are preserved. Keep your existing deployment and follow the new build's first-measurement procedure. An SCI sample needs groups with at least two eligible members in each channel. Check that your selection satisfies that condition.

Eligibility for the SCI exemption for empty threads comes from the actual body and its length in the normalized emails. Validation stops if a nonempty thread has no chunks or an empty thread has chunks.

### 6.2 Refresh the source collection only

Use an E0 collection workspace separate from the working database and preserve the existing `source` directory and index. `01 --force` downloads the archive listing again. `02b --codes` also finds new messages for already-indexed codes. Rerunning ordinary `run_pipeline.py` does not perform those two refresh operations. Select the codes from `archive_code` in the new `source/archives.jsonl`. The subsequent `03` command handles pending and failed bodies across the selected WG's **entire existing index**, so check the download scope first.

```bash
E0=scripts/tsg/RAN/email/common/phase-0
"$PY" -B "$E0/01_crawl_archives.py" --wg "$WG" --force || exit 1
read -r -p 'Archive codes to update (comma-separated): ' EMAIL_ARCHIVE_CODES
test -n "$EMAIL_ARCHIVE_CODES" || exit 1
"$PY" -B "$E0/02b_refresh_message_index.py" --wg "$WG" \
  --codes "$EMAIL_ARCHIVE_CODES" --workers 2 || exit 1
"$PY" -B "$E0/03_crawl_message_detail.py" --wg "$WG" \
  --retry-failed --workers 2 || exit 1
"$PY" -B "$E0/04_verify.py" --wg "$WG" --require-complete || exit 1
```

On failure, retry the affected codes and incomplete bodies against the same index, then check collection validation. `--require-complete` checks that every row in the local message index has a body or an explicit no-body status. Check the coverage of the remote archive separately, based on the selected scope and the refreshed index. A standalone validation without this flag can check bodies in a partial collection, whereas bootstrap uses the completion flag.

This result completes **source collection only**. Verify service availability of normalization, the KG, the vector database, and anchors by doing the new build and checks from [section 6.1](#61-add-new-email-to-a-working-deployment).

After updating, use the [user manual](internal_user_manual.md) to repeat graph queries, semantic search, and full-text lookups. Audit and independently review the answers, plans, or reports that you will use. Record the source checks, service connections, task runs, original CQs, and evidence checks for the resulting feature separately.

Passing only selected threads to the email KG loader with `--jsonl` removes automatic Spec anchors only for those threads. Check the scope passed explicitly to `--prune-absent` before removing all entries absent from the input. The email vector loader's `--recreate` behavior depends on the existing collection's vector settings.

| Existing collection | What the loader does | What to check after a failure |
|---|---|---|
| No collection | Creates and loads the collection under the specified name. | Points written before the failure may remain. Rerun with the same input. |
| Matching dimension and distance | Upserts into the existing collection and removes old chunks for processed threads. After loading the full input, it also removes points no longer present in the input. | Changes made before the failure are preserved. Inspect the run results and points, then rerun with the same input. |
| Different dimension or distance | Loads into a separate staging collection, checks its point count, and copies it to the existing name. | If the copy fails, the completed staging collection is kept for recovery. The collection under the existing name may be only partially copied. Compare it against staging, recover it, and then resume search. |

### 6.3 Review answers and plans after updating sources

Phase-10 and Phase-11 completion means the sources, KG, and vector database have been updated. Existing answers and plans remain tied to the versions and evidence used at the time. Create a new case to review work that should reflect the updated material.

1. Preserve previous results, retrieval records, retrieved text, and the versions used. Use the changed documents and sections and the work question to decide which conditions, parameters, or cross-layer relationships to review.
2. Prepare the same work question and applicability scope with a new case ID. Record the question and scope in the new case's initial question file. Repeat search, graph lookup, and full-text lookup for the intended version. Follow the answers or planning workflow in the [user manual](internal_user_manual.md).
3. To write an independent new answer, search and write from the new source without reading the earlier answer. To maintain an existing answer for a new version, provide the OLD and NEW sources and the existing answer to `maintain` from [section 6.1 of the user manual](internal_user_manual.md#evidence-workflows). Establish the requirements from the sources first, then compare what remains valid with claims that need revision. Save the inputs, decisions, and candidates for each step in the new run directory.
4. Audit citations, text, and retrieval records for answers. Audit conditions, scope, and versions for plans. After an independent review, record the new text's hash and verify the final audit. Preserve the earlier result as a record for the version it covered.

For changes to structured planning input, use [`promote_case.py`](../../../../scripts/capability/feature-planning/promote_case.py) to apply the changes to a new `synthesis.json`. The tool creates new synthesis input. Continue with the updated full-text lookup, document regeneration, and audit in the workflow above.

To check whether conditions or exceptions carried through, use `recover` from the same manual. Compare the parent source, the context actually provided, and the result. The next action can be keeping the current result, recording why the question remains unresolved, rereading the existing context and writing again, or bringing in source text from the prepared source list within the character budget for additional context. If more material needs lookup, create a new evidence packet for the next run.

For planning, apply the changes to the new case's `synthesis.json` and rerun the necessary Step 5a or 5b and Step 6. Review the rerendered final document and link it with `--close --evidence-workflow`. Check the hashes of the candidates, final text, source packets, and call records, then repeat the original audit. Use a fresh case, retrieval record, and workflow folder for each revision. Keep the previous final hash record.

## 7. Keep local changes when updating the release source

Phases 10 and 11 update **the materials**. Git updates **the build and search code**. Maintain personal schema, input generators, loaders, and skills in a local branch so you can review them against later release changes. Create a branch as shown here when you start customizing. If you already use a personal branch, keep using it.

```bash
git status --short
git switch -c personal/my-workflow
```

Review changed files with the approved AI and stage only **the exact paths of code, schemas, tests, or documentation**. The following example stages changes to two schemas. Save changes containing source quotations, personal inputs, endpoints, or credentials in a protected local backup. Avoid staging the entire working directory using `git add .`, `git add -A`, forced addition, or a stash that includes ignored files. Committing locally and pushing to a remote are separate actions. Decide separately whether to share a personal branch.

```bash
git add -- ontology/schema/tdoc-ontology.ttl ontology/schema/tdoc-ontology-shapes.ttl
git diff --cached --stat
git diff --cached --check
"$PY" -B scripts/common/bootstrap/check_source_only_git.py --staged
git commit -m "Add personal ontology extension"
```

When the release repository publishes new code, first finish active runs and collections and create a [point-in-time backup](internal_backup_guide.md). Commit tracked personal code changes as above, then fetch the new source and review the differences. Use `git remote -v` to verify that `origin` points to the original release repository. The following reads and fetch do not change the databases, source materials, or vectors.

```bash
git remote -v
git status --short
SPECTRA_UPDATE_REF='' # New branch or tag provided by the release maintainer
: "${SPECTRA_UPDATE_REF:?Enter the release branch or tag to update to}"
SPECTRA_UPDATE_COMMIT=''
git fetch origin "$SPECTRA_UPDATE_REF" && \
  SPECTRA_UPDATE_COMMIT="$(git rev-parse --verify 'FETCH_HEAD^{commit}')"
: "${SPECTRA_UPDATE_COMMIT:?Check whether git fetch succeeded}"
git log --oneline "HEAD..$SPECTRA_UPDATE_COMMIT"
git diff --stat "HEAD...$SPECTRA_UPDATE_COMMIT"
```

Merge the exact commit inspected above. Continue from the same Bash shell. To look up a different target, rerun the preceding block from the beginning. For a small test of the official release before applying personal changes, [verify the release in a fresh directory](internal_install_guide.md#release-source-check) and run the test there. If the release has no shared Git history, start from the verified new checkout and review and transfer the personal changes you need.

Ask the approved AI to compare the changed code, dependencies, schemas, and configuration formats with your personal changes. Preserve the paths and hashes of the existing source material, `.env`, scope, run state, local review JSON, and model profile. If you edited a tracked default directly, such as `phase-10/config/pipeline_config.json`, save the diff first and keep your local settings using the configuration and state migration rules in section 1.2. Review the changes to apply and clean up any uncommitted source changes in the worktree before merging on your personal branch.

```bash
git merge --no-ff "$SPECTRA_UPDATE_COMMIT"
```

Resolve conflicts by comparing your properties, relationships, and generation rules with the new contracts. If a conflict changes the meaning of schema properties or relationships, follow the [ontology extension procedure](internal_ontology_guide.md#extend-properties-and-relationships) and verify the extraction, loading, search, validation, and update paths together. For schema version or import conflicts, see [ontology version management](internal_ontology_guide.md#schema-version-management). To cancel a merge blocked by conflicts, use `git merge --abort` and keep the existing databases and material intact.

After applying the changes, run `pip check` in the installation environment, a small regression check for the changes, the relevant WG's CQs, and one actual question. For dependency changes, inspect the read-only plan from `"$PY" -B scripts/common/bootstrap/install_python_packages.py` first. Add `--execute` to the same command to update packages only, then run `"$PY" -m pip check`. If the embedding model or chunker changed, also require the separate collection validation and a successful switch of both search and new-material ingestion, as described in the [embedding guide](internal_embedding_guide.md).

### Code changes and recovery during the initial build

On resume, bootstrap checks the identities of the code, configuration, scope, initial inputs, reviewed inputs, model, and database checkpoint, which represents the verified database state. **Finish an in-progress initial build with the same code version** before updating its sources. If you already fetched new code and a resume check finds an identity mismatch, preserve the existing `state.json` rather than deleting or editing it to pass the check. Resume from a backup that has the same revision, inputs, and database, or begin a small build in a separate directory with empty databases for the new version. When migrating data or schemas, prepare a deployment-specific plan covering the application, validation, and recovery of the changed generation code and loading tasks.

Reverting code in Git is distinct from rolling back database changes. To recover from a change that reached loading, inspect the run records in section 5 and restore a backup whose source materials, settings, state, model, and databases all match. Keep the selected commit, personal changes, applied tasks, and CQ results in maintenance records. After verifying ownership, clean up temporary comparison files and failed test materials.
