# Task 4: Control the update pipeline

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-11/step4_pipeline-cli.md)

A full run performs prechecks, collection, KG updates, VDB updates, post-run CQ checks, and completion and history recording, in that order. TS also runs the entity synchronization step (`entity-loader`) after the VDB update. The pipeline records individual task runs separately from completion of the full update.

| Option | Behavior |
|---|---|
| Target numbers or meetings | Selects what to collect or update and what to record in the state. See the scope notes below for CR KG and VDB rebuilds |
| `--task 0/1/2` | Runs collection, the KG update, or the VDB update individually. TS, CR, and TR all support these tasks |
| TS `--task 3` | Runs TS entity synchronization on its own. CR and TR do not support Task 3 |
| `--auto` | TS checks for edition changes within the configured scope, TR checks for edition changes in local input folders, and CR selects differences between Phase-10 and Phase-11 state |
| `--dry-run` | Inspects inputs and shows the plan without collecting or loading materials or writing state, logs, or history. It can make read requests to services such as FTP |
| `--validate-only` | Runs the prechecks only and exits with code 0 or 1 according to the result |

Use `--auto` without explicit targets, `--task`, or `--validate-only`. Ambiguous combinations exit with code 2 before reading configuration or state or opening an external connection. Omit `--auto` for specific targets. Omit targets and `--task` for automatic detection. Use `--auto --dry-run` to inspect the scope automatic detection would select.

## What the tasks process

In a full TS run, TS-2 receives only specifications processed by TS-1 in that run. TS-3 receives the specifications that also succeeded in TS-2 as its targets for state updates and CQ checks. In a full TR run, TR-2 receives the targets TR-1 processed in that run. Check the current run's lists of processed and failed targets so that earlier `tasks_completed` records do not hide current failures.

The TS-3 executor checks all entity inputs for the WG regardless of the number of specifications selected. TS numbers passed to `--task 3` specify the targets for state updates and post-run CQs. If you omit the numbers, the executor uses `phase11.ts.scope_specs`. If that scope is also empty, the command stops before execution. V-3 requires a TS-2 completion record for each target. Check the WG's inputs and its existing KG and VDB builds before running.

The CR-1 and CR-2 subprocesses use all retained CR inputs for the WG. Selecting meetings does not restrict parsing and embedding to those meetings. Use `processing_scope=all_retained_cr_inputs`, `input_root`, and `requested_meetings` in the CR-2 result to distinguish the actual inputs from the meetings requested.

After parsing and generation, CR-1 runs `validate_formal_structure.py --wg WG --phase 4` followed by `validate_formal_shacl.py --wg WG --phase 4`, just as in the initial build. Both checks must pass before the Neo4j load and the task completion record. For RAN1–4, the structure check reads Phase-1 reference inputs and also reads Phase-3 inputs when clause links are present. For RAN5, it checks the direct JSON loader's input and its RDF projection. This SHACL check verifies value constraints within documents. Auditing the complete linked RDF graph is a separate procedure.

A task with `FAILED` or an unknown status stops the run. A `PARTIAL` task can be followed by a later task, but its failures remain in the final result. Tasks that write changes clear the previous full completion marker first, so an interrupted run retains targets to retry.

## Post-run CQs and full completion

The post-run CQs correspond to the tasks executed. For a target to count as complete, at least one check must produce a result other than `SKIP`, all such results must be `PASS`, and the validator must save its report and exit successfully. A full run records only targets meeting these requirements as `completed`. Success of a standalone task records its task and CQ results. It does not count as completion of the entire update.

Standalone TS-3 checks for Section nodes for each selected TS and for links from item entities to their definitions. The ontology defines which links each class requires and which targets are valid. The check verifies the type and owning specification of each recorded target. A selected TS can have zero entities. Even if the executor checks all WG inputs, this CQ checks only the selected TS.

TS and TR are evaluated per target, so successful targets keep their completion records when a grouped run has mixed results. CR runs the existing full-scope CQ once to decide whether the meetings in the run can be marked complete. The report counts `SKIP` separately and withholds completion if every check was skipped. The run ends as `FAILED` if no completion candidate satisfies the CQ rules or `PARTIAL` if only some do. Final `PARTIAL` and `FAILED` statuses exit with code 1.

On automatic TS or TR collection, `NO_CHANGES` means remote versions were checked, none changed, and no collection failed. An empty check scope produces `NO_TARGETS`. Neither status runs post-run CQs or writes a full completion record. `NO_TARGETS` therefore does not mean a version check succeeded or an update completed. Automatic CR detection with zero targets is handled separately from these TS and TR version-check outcomes.

An actual TR `--auto` run asks about newly found TRs and TRs missing from the CSV. A cancellation records `CANCELLED`, exits with code 0, and skips the CQs. It does not count as a completed update.

## Run locks and file writes

Phase-10 and Phase-11 commands share a run lock per repository, user, and WG. They acquire it before reading state and hold it through loading, CQ checks, and state and history writes. A duplicate run stops immediately. State managers also reject writes that would overwrite state changed after it was read. Run updates against the same database from separate checkouts or manual commands one at a time.

A dry run creates no run directory, log handler, or history record. A real run closes the log handler even if saving the report, completion state, or history raises an exception. JSON writes replace the destination with a temporary file. Repeating the same pipeline and target on the same day reuses the run directory and replaces its report. Cumulative history entries may also share a `run_id`, so check `executed_at` and the task results together. Save any report you need to keep before repeating the run.

## Acceptance checks

When changing the CLI, use test doubles for tasks, state, and prechecks to verify that standalone and full dry runs never call the log, history, or state writers. Verify that failed record writes still close the log handler. For real collection and loading, check the post-run CQs and completion records for the selected scope. Treat past runs separately from the current result, using the history in the [README](README.md).

RAN5 TS-1 loads JSON directly without generating JSON-LD. CR-1 comprises parsing, structure validation, SHACL validation, and loading. If TR-1 has no JSON-LD file, it uses the existing skip path. TR-2 reads TR metadata from Neo4j.
