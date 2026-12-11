# Phase-10. New meeting update

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN4/phase-10/design-spec/new_meeting_update.md)

## Step-0. Background

### 0.1 Problem statement

| Phase | Purpose | Limitation |
| --- | --- | --- |
| Phase-0 | Collect and convert meeting documents from 3GPP FTP | Run manually, with no link to the next phase |
| Phase-1 | Load TDoc metadata into the KG | Trigger manually after Phase-0 |
| Phase-2 | Load meeting resolutions into the KG | Check Phase-1 completion manually before running |
| Phase-6 | Load TDoc text into the VDB | Check Phase-1 completion manually before running |
| **Phase-10** | **Coordinate those four phases through one pipeline** | — |

> Phase-10 coordinates Phases 0, 1, 2, and 6 for a meeting. Phases 3–5 (TS/CR/TR ontology) and Phases 7–9 (TS/CR/TR vector database) have no direct execution dependency for a per-meeting incremental update. Phase-11 defines the separate pipeline for those phases.
>

> Before Phase 10, adding a meeting such as RAN4#117 to the KG and VDB required manually running the Phase 0, 1, 2 and 6 scripts in order. A mistake in order or an intermediate failure could leave the databases out of sync without clear recovery criteria. Connection details, processing ranges and other settings were hardcoded across scripts, so a setting change required editing several places.
>

### 0.2 Problems addressed

| Before | With Phase-10 |
| --- | --- |
| Run the Phase 0, 1, 2 and 6 scripts manually in order for a new meeting | A single pipeline runs Tasks 1–4 in order |
| Recovery from an intermediate failure has no clear procedure. | Define failure and rerun behavior at the task level. |
| Settings are scattered and hardcoded. | Manage configuration under one scheme. |
| Processing history is not tracked. | Record execution history in state. |
| Reruns can duplicate records. | Idempotent loading makes reruns safe. |

### 0.3 Architecture

Phase-10 coordinates the existing Phase-0, 1, 2, and 6 scripts in order. Those scripts produce the data.

```
+------------------------------------------------------------------+
|                         Phase-10 pipeline                        |
|                                                                   |
|  +------------+   +------------+                                  |
|  | Task 1     |-->| Task 2     |--> Task 3 (Resolutions in KG)     |
|  | Collect    |   | Load TDoc  |        |                          |
|  | and parse  |   | metadata   |--> Task 4 (TDoc vector search)   |
|  | (Phase-0)  |   | (Phase-1)  |                   |              |
|  +------------+   +------------+                   |              |
|                        |                           |              |
+------------------------+---------------------------+--------------+
                         |                           |
                Tasks 2 and 3 load              Task 4 loads
                         v                           v
            +------------------+      +------------------------+
            | Neo4j (KG)       |      | Qdrant (VDB)          |
            | Phases 1–5       |      | Phases 6–9            |
            +------------------+      +------------------------+
```

> Dependency summary: Run Tasks 1, 2, and 3 in order. Task 4 can run after Tasks 1 and 2. Tasks 3 and 4 are independent.
>

> Phase-10 defines the TDoc-focused meeting pipeline. Phase-11 defines the TS/CR/TR pipeline and extends and reuses Phase-10 configuration management.
>

### 0.4 Prerequisites

> Phase 10 assumes the outputs from Phases 1–6 already exist.
>
> - The Neo4j KG must contain Phase-1–5 data.
> - Qdrant (VDB) must contain **Phase 6 data (WG TDoc VDB)**. Phase 10 is for meeting updates. Phase 11 handles Phases 7–9.
> - Build the initial databases separately. Phase-10 adds new meeting data incrementally.
> - Phase 10 Task 1 collects the new meeting in place of Phase 0. Existing meeting data (RAN4#78–#116bis, 58 meetings in Phase 1 [P1-V04] and 58 in Phase 6 [P6-V01]) is assumed to be present in the KG and VDB.

### 0.5 Dependencies

| Dependency | Required | Purpose |
| --- | --- | --- |
| Neo4j (KG instance shared by Phases 1–5) | Required at runtime | Task 2 loads Phase 1 nodes and relationships. Task 3 loads Phase 2 nodes and relationships. The RAN4 instance uses Bolt port **7690** and is separate from RAN1 (7687), RAN2 (7688), RAN3 (7689) and RAN5 (7691). |
| Qdrant (Phase 6 VDB instance) | Required at runtime | Task 4 loads TDoc chunk points into the RAN4 collection **`WG TDoc VDB`**. RAN1–5 share one Qdrant instance on port 6333, with collection prefix `ran{N}_`. **Phase 10 is for meeting updates and has no direct dependency on the Phase 7, 8 or 9 TS/CR/TR collections**. Phase 11 handles TS/CR/TR updates. |
| Phase-1 tdocNumber identifiers | By design | KG–VDB join key for Tasks 2 and 4 |
| Phases 3–5 and 7–9 | No | No direct Phase-10 dependency. |

### 0.6 Relationship to Phase-11

Phase-10 and Phase-11 share the same configuration scheme.

| Item | Phase-10 (this Spec) | Phase-11 (separate Spec) |
| --- | --- | --- |
| Pipeline scope | Meetings (TDoc-focused) | TS, CR, and TR |
| Task count | Four | Defined separately |
| Configuration management | Defined in this Spec | Extended and reused |
| Idempotent loading | Defined in this Spec | Can be reused |
| KG join key | tdocNumber | sectionId (TS), tdocNumber (CR), trNumber (TR) |

**R-J9: Execution order between Phases 10 and 11**

- Phase 10 **can run independently**. It can add meeting data without Phase 11.
- The Phase 11 CR pipeline (CR-1, CR-2 and CR-3) must run **after Phase 10 Task 2**. With the CR-to-TS dependency described in Phase 11 §0.4, the pipeline requires Task 2 to have already loaded the meeting's TDoc numbers into the KG.
- Recommended execution order:
  1) Complete Phase 10 Tasks 1–4 (meeting and TDoc updates).
  2) Complete the Phase 11 TS pipeline (TS-1 and TS-2).
  3) Run the Phase 11 CR pipeline (CR-1, CR-2 and CR-3).
  4) Run the Phase 11 TR pipeline (TR-1 and TR-2).
- This is an execution dependency, not merely an extension. The detailed Phase 11 CR prerequisites are defined in Phase 11 §0.4.

---

### 0.7 Terms

**Terms already defined in Phases 1–6**

| Term | Definition | Reference |
| --- | --- | --- |
| **TDoc** | Technical Document submitted for a 3GPP meeting. **TDoc** in general prose or column labels and **Tdoc** as the Phase 1 ontology class (`:Tdoc` and JSON-LD `@type`) denote the same concept. Use `Tdoc` when referring to the class and `TDoc` otherwise. | Phase 1 Tdoc class |
| **tdocNumber** | Unique TDoc identifier (e.g. R4-NNNNNNN, seven digits) | Phase 1 Tdoc.tdocNumber |
| **Meeting** | A 3GPP meeting (e.g. RAN4#117) | Phase 1 Meeting class |
| **Meeting identifier** | Normalized value identifying a specific meeting (e.g. RAN4#117). Normalize suffixes such as `bis` and `-e` according to the Phase 1 `canonicalMeetingNumber` rules. | Phase 1 Meeting.canonicalMeetingNumber |
| **Resolution** | Umbrella term for Agreement, Conclusion, and WorkingAssumption | Phase-2 |
| **Chunk** | A piece of a document treated as a search unit. Task 4 loads TDoc chunks into the VDB. | Phase-6 Step-0 |
| **Embedding** | Vector representation of text. Task 4 embeds TDoc chunks. | Phase-6 Step-0 |

**Phase-10 terms**

| Term | Definition | Example |
| --- | --- | --- |
| **Pipeline** | Ordered execution of tasks that add new meeting data to the KG and VDB | Tasks 1 → 2 → 3 and 4 |
| **Task** | Independently executable pipeline unit with defined inputs, outputs, and success criteria. This Phase-10 term is distinct from the Step/Stage hierarchy in the Phase-1–9 Specs. | Task 1: Collect and parse source data |
| **Incremental update** | Add the new meeting while preserving existing data | Add RAN4#117 after completing RAN4#116bis |
| **Idempotent loading** | Load the same data again with the same result and no duplicate writes. | Rerun a meeting twice and get unchanged node and point counts. |
| **Configuration setting** | Value needed for execution that varies by environment or operating policy | KG connection details and meeting range |
| **State** | Pipeline execution history, including the latest processed meeting and each task's result | Latest completed meeting: RAN4#116bis |
| **Operator** | Person who runs, monitors, and recovers the pipeline | Data engineer or standards specialist |
| **Run parameter** | A value selected for one run, which may change from run to run unlike configuration | Meeting selected for this run: RAN4#117 |

---

### 0.8 Summary

| Item | Description |
| --- | --- |
| Main goal | Add new meeting data to the KG and VDB incrementally through one pipeline. |
| Audience | Pipeline operators, including data engineers and standards specialists |
| Existing assets | Neo4j (Phase-1–5 KG) and Qdrant (Phase-6–9 VDB) |
| New design | Meeting pipeline (Tasks 1–4) and configuration management |
| Processing unit | One meeting (e.g. RAN4#117) |
| Phase-11 relationship | Phase-11 extends and reuses the configuration design. |

---

### 0.9 Spec steps

| Step | Name | Main question | Outputs |
| --- | --- | --- | --- |
| Step-0 | Background | Why is this needed? | Problem, architecture, dependencies, terms |
| Step-1 | Goals and scope | Who runs it and when? | Operational goals, scenarios, included and excluded scope |
| Step-2 | Configuration management | What should be configurable? | Setting types, state, change detection requirements |
| Step-3 | Task definitions | What does each task guarantee? | Task inputs and outputs, failure behavior, and idempotency |
| Step-4 | Execution control | How is the pipeline controlled? | Execution, observability, and error handling |
| Step-5 | Validation | Is the resulting state correct? | Success criteria, CQs, edge cases |

---

### 0.10 Out of scope

| Item | Reason |
| --- | --- |
| TS/CR/TR pipeline | Phase-11 scope |
| Initial full build | Phases 0–9 handle the initial build. Phase-10 adds meetings incrementally. |
| Data deletion and rollback | The Phase-10 design adds data. Separate operational procedures remove incorrectly loaded data or restore it. |
| Scheduling and automation triggers | Decided during implementation. This Spec assumes the operator runs the pipeline manually. |
| Executable pipeline code | Written during implementation |
| KG and VDB schema changes | Phase-1–9 scope. Phase-10 adds data to existing schemas. |
| Performance optimization (speed and parallelism) | To be considered after implementation |

**Incremental parsing and load scope**

Task 2 normalizes and extracts all Phase 1 metadata and loads it with MERGE. Task 3 parses only the target meeting, replaces its entries in the six existing JSON-LD files and loads all JSON-LD. Stale cleanup inspects the entire database, so existing nodes for non-target meetings are preserved only if they remain in the input JSON-LD. Separately verify that the input and current database scopes fully match. See the [Task 3 description in Step 4](../step4_meeting-pipeline.md#safe-incremental-parsing-in-task-3) for actual execution and scope.

Simultaneous processing of multiple meetings is outside this design's scope. Run changes to the same database one at a time.

---

## Step-1. Goals and scope

### 1.1 Operational goals

Phase-10 is for pipeline operators. This audience differs from the engineers and specialists who use search. After a 3GPP meeting closes, the operator adds its data to the KG and VDB. See Step-0 §0.7 for definitions.

| Item | Description |
| --- | --- |
| Main goal | Add new meeting data to the KG and VDB incrementally through one pipeline. |
| Audience | Pipeline operators, such as data engineers and standards specialists |
| Processing unit | One meeting (e.g. RAN4#117) |
| Frequency | After a 3GPP RAN4 meeting, usually once or twice per quarter |

The operator should be able to use the pipeline to meet four goals.

| # | Operational goal | Verification |
| --- | --- | --- |
| O-1 | Add all new meeting data to the KG and VDB. | Verify per-task node and point counts (Step-5 §5.2). |
| O-2 | Identify a failure and rerun just the affected task. | Independent task execution (Step-4 §4.1 and Step-5 §5.5) |
| O-3 | Preserve KG and VDB state when rerunning the same meeting. | Verify rerun idempotency (Step-5 §5.4). |
| O-4 | Inspect numeric execution results. | Per-task result report (Step-4 §4.2) |

---

### 1.2 Operating scenarios

The operator runs this pipeline in three scenarios.

---

### Scenario A. Add data from a new meeting

This is the most common scenario. When a 3GPP RAN4 meeting concludes, add its data to the KG and VDB.

| Item | Description |
| --- | --- |
| **Trigger** | The meeting has ended and its documents are confirmed on FTP. |
| **Execution** | Run the entire pipeline with the target meeting identifier. |
| **Dependencies** | Run Tasks 1, 2, and 3 in order. Run Task 4 after Tasks 1 and 2. |
| **Success** | Meets Step-5 §5.2. |

**A-1. New unprocessed meeting**

| Item | Description |
| --- | --- |
| Situation | First processing of the meeting, with no state history |
| Input | Meeting identifier (e.g. RAN4#117) |
| Output | New Meeting, TDoc, and Resolution nodes in the KG and new VDB points |
| Example | Add the new RAN4#117 data after completing RAN4#116bis |

**A-2. Idempotent rerun of a processed meeting**

| Item | Description |
| --- | --- |
| Situation | Rerun a meeting already marked complete in state. |
| Input | Meeting identifier (e.g. RAN4#116bis) |
| Output | KG and VDB unchanged, including node and point counts |
| Example | Rerun a processed meeting to check pipeline behavior. |

> A-1 and A-2 use the same execution flow. Only the state lookup differs (unprocessed versus complete). The idempotent load mechanism in Step-3 §3.5 prevents duplicates.
>

---

### Scenario B. Rerun one task

Use this to recover from a task failure or regenerate one task's outputs.

| Item | Description |
| --- | --- |
| **Trigger** | A task failed or its outputs must be generated again. |
| **Execution** | Supply the meeting identifier and the task number. |
| **Dependencies** | Prerequisite tasks must already have succeeded. |
| **Success** | Meets the designated task's output specification (Step-3 §3.1–3.4). |

| Example | Rerun scope | Prerequisite |
| --- | --- | --- |
| Only Task 4 (VDB loading) failed. | Task 4 alone | Tasks 1 and 2 completed successfully. |
| Task 3 resolutions were missing. | Task 3 alone | Task 2 completed successfully. |
| Everything from Task 2 needs a rerun. | Task 2, then Tasks 3 and 4 independently | Task 1 completed successfully. |

> **Operator note.** The pipeline stops if Task 3 fails. Task 4 does not continue automatically. The operator can explicitly run Task 4 on its own after a Task 3 failure because Tasks 3 and 4 are independent. See Step-3 §3.0.
>

---

### Scenario C. Run automatically

The pipeline discovers and processes unprocessed meetings without the operator specifying a target meeting.

| Item | Description |
| --- | --- |
| **Trigger** | Operator starts automatic mode. |
| **Execution** | Compare recorded state against the 3GPP remote directory listing to discover and process unprocessed meetings. |
| **Input** | None (automatic discovery) |
| **Output** | All detected unprocessed meetings are added to the KG and VDB. |
| **Dependencies** | Step-2 §2.3 change detection requirements |
| **Success** | Each detected meeting meets Scenario A-1 success criteria. |
| **Example** | Add multiple new meetings at once (RAN4#117 and #118) after an extended gap |

> Step-4 §4.1 defines control requirements for automatic mode.
>

---

### 1.3 Included and excluded scope

**In scope**

| Item | Notes |
| --- | --- |
| Load RAN4 meeting TDoc metadata into the KG | Incremental Phase 1 KG update |
| Load RAN4 meeting Resolutions into the KG | Incremental Phase 2 KG update |
| Load original RAN4 meeting TDoc content into the VDB | Incremental Phase 6 VDB update |
| Run one task independently. | Supports Scenario B. |
| Rerun idempotently. | Supports Scenario A-2. |
| Discover changes and run automatically. | Supports Scenario C. |
| Report numeric results. | Operational goal O-4 |
| Verification mode (precheck without loading) | Step-4 §4.1 |

**Out of scope**

| Item | Reason |
| --- | --- |
| TS/CR/TR pipeline | Phase-11 scope |
| Modify or delete existing meeting data. | Incremental-addition design |
| Process multiple meetings in parallel. | Added complexity, possible future extension |
| Scheduling and automation triggers | Decided during implementation. |
| KG and VDB retrieval | Phase-1–9 scope |

## Step-2. Configuration management

### 2.1 Configuration categories

The pipeline manages two kinds of values.

| Kind | Definition | Frequency | Set by |
| --- | --- | --- | --- |
| **Configuration setting** | Value that depends on environment or operating policy and is fixed before a run. | Rarely, when the environment changes | Operator before execution |
| **Execution parameter** | Value the operator supplies for a specific run, which can vary each time. | Every run | Operator at launch |

Configuration settings fall into two categories.

| Category | Description | Example |
| --- | --- | --- |
| **Scope configuration** | Bound the pipeline's coverage and restrict valid run parameters | Target meeting range (current default RAN4#78–#120) |
| **Environment settings** | Connection information for systems the pipeline uses | KG and VDB connection details |

> **Configuration versus run parameters:** “Process meeting RAN4#117” is a run parameter. “Process meetings starting at RAN4#78” is configuration. The pipeline rejects any run parameter outside the configured scope.
>

---

### 2.2 State categories

State is execution history that the pipeline records and reads itself. Operators do not edit it directly. It must survive restarts.

| Category | Description | Example |
| --- | --- | --- |
| **Run history** | Record results by meeting as completed, failed or unprocessed | Latest completed meeting: RAN4#116bis |

> **Uses of state**
>
> - Scenario A distinguishes a new meeting from a processed one (A-1 versus A-2).
> - Scenario B checks whether prerequisites have already succeeded.
> - Scenario C finds the meetings to process automatically.

---

### 2.3 Change detection requirements

The pipeline has two ways to identify new data to process.

| Method | Description | Scenario |
| --- | --- | --- |
| **Manual selection** | Operator passes a meeting identifier as an execution parameter. | Scenarios A and B |
| **Automatic discovery** | Pipeline compares the 3GPP directory with processing history to find unprocessed meetings. | Scenario C |

Automatic discovery requires the following.

| # | Requirement | Description |
| --- | --- | --- |
| D-1 | Access the remote repository. | The 3GPP meeting list must be available. A root-listing failure propagates from `core/change_detector.py` and stops Scenario C with exit code 1. A successful empty result means no new meetings. If there are no child folders in the root listing, consider file entries as meeting candidates. |
| D-2 | Read processing history. | The list of completed meetings must be readable from state. |
| D-3 | Normalize meeting identifiers | The pipeline uses **normalized IDs**, without meeting-format markers, in the form `RAN4#XXX` (e.g. `RAN4#117` and `RAN4#116bis`). RAN4 FTP folders use six observed bis variants: `{n}Bis`, `{n}bis`, `{n}bis-e`, `{n}bis_e`, `{n}-bis-e` and `{n}_eBis`, in addition to the e-meeting forms `TSGR4_{n}-e` and `TSGR4_{n}_e`. Normalize **both** folder names and historical IDs before comparing them. Retain lowercase bis and remove format markers. See `docs/tsg/build/standards/meeting_id_normalization.md` §3.2 for the canonical rules and `core/config_loader.normalize_meeting_id` for the shared implementation. Comparing folder names verbatim can misclassify processed meetings as pending. |
| D-4 | Process unprocessed meetings in order. | For several detected meetings, process oldest first. A new TDoc may reference an earlier one (isRevisionOf, replyTo, etc.). Its target must already be in the KG for the relationship to be valid. |
| D-5 | Determine whether a meeting is complete | `core/minutes_recognizer.py` examines filenames in `Report/` or `Reports/` and their immediate subdirectories. Rank final (final only), then published (neither draft nor final, both markers, or names containing only a TDoc number), then draft (draft only). Files in `History/` or `Archive/` rank below unarchived files only within the same tier, so an archived final alone still marks a meeting complete. The strongest final or published candidate yields COMPLETE, a draft-only result yields DRAFT, no minutes candidates yields NOT_READY, no candidates but an unrecognized filename yields UNRECOGNIZED, and any meeting or report directory listing failure yields ERROR and exit code 1. The next run checks again. When picking the minutes DOCX for processing, consider TDocs submitted under `Docs/` in other meetings as well. Candidates must cover at least 50% of the target meeting's TDocs, including candidates in its own report folder. Submitted candidates with coverage from 33% through 96% are accepted with an INFO log marker `[재측정 신호]` ("remeasurement suggested"). This is not a rejection gate, and no code consumes it. Operators decide whether to remeasure the threshold. |

> The CLI rejects `--auto` combined with an explicit meeting ID, `--task` or `--validate-only` as an argument error.
>

---

### 2.4 Configuration settings and execution parameters

| Item | Category | Value type | Frequency | Notes |
| --- | --- | --- | --- | --- |
| Start of target meeting range | Scope configuration | Configuration | Rarely changes | Current default: RAN4#78 (TSGR4_78). The supported range follows `meeting_range` in `pipeline_config.json`. |
| Last eligible meeting | Scope | Configuration | When adding a meeting | Operator updates it manually. Only meetings in range are allowed, including for Scenario C. |
| KG connection details (host, port, credentials) | Environment configuration | Configuration | When the environment changes | Neo4j shared by Phases 1–5. RAN4 Bolt port is **7690**, separate from RAN1 (7687), RAN2 (7688), RAN3 (7689) and RAN5 (7691). |
| VDB connection details (host, port, credentials) | Environment configuration | Configuration | When the environment changes | Qdrant shared by Phases 6–9. One instance on port 6333 with WG-prefixed collections. Phase 10 Task 4 loads into **`WG TDoc VDB`**. |
| 3GPP repository access | Environment | Configuration | Rare | Required for Task 1 in all scenarios and for automatic detection in Scenario C. |
| Target meeting identifier | - | Run parameter | Every run | E.g. RAN4#117. Scenarios A and B. |
| Task to rerun | — | Execution parameter | As needed | One of 1–4 in Scenario B. |
| Execution mode | — | Execution parameter | As needed | Manual selection (default), automatic discovery, or verification. See Step-4 §4.1. |

> **Phase-11 extension.** The separate Phase-11 Spec adds processing scope and version tracking for TS, CR, and TR.
>

---

## Step-3. Task definitions

### 3.0 Flow and dependencies

| Task | Name | Purpose | Prerequisites |
| --- | --- | --- | --- |
| Task 1 | Collect and parse source data | Collect and convert the meeting's files (TDoc DOCX, TDoc_List Excel, and Final Report) from the 3GPP repository. Parse TDoc metadata. | None |
| Task 2 | Load TDoc metadata into the KG | Load parsed TDoc metadata incrementally into the KG, covering all Phase-1 nodes and relationships. | Task 1 completed. |
| Task 3 | Load resolutions into the KG | Parse the final report from Task 1 and add all Phase-2 classes to the KG. | Task 2 completed. |
| Task 4 | Index TDocs for vector search | Parse, chunk, and embed Task 1's TDoc DOCX files. Retrieve metadata for filtering from the KG and load new points into the VDB. | Tasks 1 and 2 completed. |

Dependency rules:

- Run Tasks 1, 2, and 3 in order.
- Task 4 can run independently after Tasks 1 and 2. It does not require Task 3.
- Tasks 3 and 4 are independent and can run in either order.

> **Design decision — stop the pipeline if Task 3 fails.** Task 4 does not start automatically. Since Task 4 does not depend on Task 3, the operator can explicitly run it separately after a Task 3 failure (see Step 1 §1.2, scenario B).
>
>
> Continuing automatically would let the KG remain without Resolution data without the operator's knowledge. Stopping makes the failure visible and requires an explicit choice.
>

---

### 3.1 Task 1. Collect and parse source data

| Item | Description |
| --- | --- |
| **Purpose** | Collect and convert the target meeting's files from the 3GPP remote repository, parse TDoc metadata for later tasks, and obtain the final report and TDoc DOCX files used by Tasks 3 and 4. Download ZIP files from FTP, extract nested ZIPs recursively, and convert DOC to DOCX with headless LibreOffice. See Phase-0 Steps 1, 4, 5, and 6. |
| **Prerequisite** | Configure 3GPP remote repository access. |
| **Trigger** | Operator runs the pipeline with a meeting identifier. |

**Inputs**

| Item | Source |
| --- | --- |
| Target meeting identifier | Execution parameter |
| 3GPP repository access details | Configuration setting |

**Outputs**

| Item | Description | Source |
| --- | --- | --- |
| Collected TDoc DOCX files | Local paths for all TDoc DOCX files from the meeting, used by Task 4. | FTP Docs/ folder |
| Collected final report | Local path for the meeting's final report Word file, used by Task 3. | FTP Report/ folder |
| Parsed TDoc metadata | Structured metadata such as tdocNumber, title, company and status. Input for Task 2. | TDoc_List Excel (TDoc_List_TSGR4_XXX.xlsx) |

> **File sources.** Task 1 collects TDoc DOCX from FTP Docs/, the final report from FTP Report/, and the TDoc_List Excel file from the FTP root. Tasks 2, 3, and 4 use the resulting local files and do not access FTP again.
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| Remote repository inaccessible | Stop and report the access error to the operator. |
| TDoc_List Excel collection failed | Stop. Task 2 cannot run. |
| Final report collection failed | Stop and inform the operator. Task 3 cannot run. |
| Some TDoc DOCX downloads failed | Record failures, continue, and report missing files on completion. |
| DOC/PPT conversion fails or times out | Record the failure list. The converter returns exit code 1, stopping subsequent tasks. |
| TDoc_List Excel parsing failed | Stop and report the parsing error to the operator. |

> Step-4 §4.1 V-2 rejects malformed or out-of-range meeting identifiers before Task 1.
>

---

### 3.2 Task 2. Load TDoc metadata into the KG

| Item | Description |
| --- | --- |
| **Purpose** | Load the TDoc metadata output of Task 1 into the KG incrementally, creating all nodes and relationships defined by Phase-1. |
| **Prerequisite** | Task 1 completed and KG access configured. |

**Inputs**

| Item | Source |
| --- | --- |
| Parsed TDoc metadata | Task 1 output |
| KG connection details | Configuration setting |

**Outputs**

| Item | Description |
| --- | --- |
| All Phase-1 KG nodes | Meeting, TDoc (including CR and LS), Company, Contact, WorkItem, AgendaItem, Release, Spec, and WorkingGroup. Update existing nodes idempotently. See the Phase-1 Step 4 class hierarchy. |
| All Phase-1 KG relationships | presentedAt, submittedBy, belongsTo, hasContact, targetRelease, relatedTo, isRevisionOf, revisedTo, modifies, sentTo, ccTo, originalLS, originatedFrom, replyTo, and replyIn. Do not recreate existing relationships. See Phase-1 Step 5 property definitions. |

**Failure handling**

| Failure | Handling |
| --- | --- |
| KG inaccessible | Stop the pipeline and report the connection error. |
| Node failed to load | Record the failed item and continue, then report failed items at the end. |

---

### 3.3 Task 3. Load resolutions into the KG

| Item | Description |
| --- | --- |
| **Purpose** | Parse Task 1's final report and incrementally load all Phase-2 classes (Resolution hierarchy, Tdoc extensions, and Embedded Content) into the KG. |
| **Prerequisite** | Task 2 completed and KG access configured. |

**Inputs**

> Task 3 parses the final report (Word document) collected by Task 1, not the collected TDoc files or Task 1's TDoc parser output. It runs after Task 2 because the KG must contain the Meeting node for linking Resolution, Summary, SessionNotes, Figure, Table, and Chart nodes.
>

| Item | Source |
| --- | --- |
| Collected final report | Local file path from Task 1 |
| KG connection details | Configuration setting |

**Outputs**

| Item | Description |
| --- | --- |
| Resolution nodes | Agreement, Conclusion, and WorkingAssumption. Update existing nodes idempotently. Phase-2 uses `resolutionId` (pattern `{TYPE}-{meeting}-{agenda}-{seq}`). |
| Resolution to Meeting | Links a resolution to the meeting where it was made (`madeAt`). |
| Resolution to TDoc | Links a resolution to any TDoc it cites (`references`). |
| Resolution to AgendaItem | Links a resolution to its agenda item (`resolutionBelongsTo`). |
| Resolution → embedded content relationships | The current loader creates `HAS_TABLE`, `HAS_FIGURE` and `HAS_CHART`. |
| Summary and SessionNotes nodes | **Not included in current RAN4 Phase 2 outputs.** The parser detected zero structured Moderator patterns adjacent to headings. Moderator and Topic Summary roles in the Phase 1 TDoc list are preserved separately. The design identifies these nodes by `tdocNumber`. |
| Summary → Meeting relationship | **Not applicable in RAN4** (no Summary nodes). Defined as `presentedAt`. |
| SessionNotes → Meeting relationship | **Not applicable in RAN4**. Defined as `presentedAt`. |
| Summary → Company relationship | **Not applicable in RAN4**. Defined as the Moderator's company (`moderatedBy`). |
| SessionNotes → Company relationship | **Not applicable in RAN4**. Defined as the Ad-hoc Chair's company (`chairedBy`). |
| Figure, Table and Chart nodes | Phase 2 embedded content. Update existing nodes idempotently. IDs: `figureId`, `tableId` and `chartId`. **RAN4 measurements: 28 figures, 13 charts and 1,388 tables (Phase 2 v2).** |
| Figure, Table, or Chart to Meeting | Links the content to its meeting (`containedIn`). |
| Resolution to Figure, Table, or Chart | Links referenced embedded content, when present (`hasFigure`, `hasTable`, or `hasChart`). |

**Failure handling**

| Failure | Handling |
| --- | --- |
| KG inaccessible | Stop the pipeline, report the connection error, and record Task 3 as failed. |
| Final report parsing error | Stop and report the parsing error. |
| Node failed to load | Record the failed item and continue, then report failed items at the end. |

> Step-4 §4.1 V-3 blocks Task 3 if Task 2 is incomplete and the Meeting node is absent.
>

---

### 3.4 Task 4. Index TDocs for vector search

| Item | Description |
| --- | --- |
| **Purpose** | Parse, chunk, and embed TDoc DOCX files from Task 1, then incrementally load the VDB. |
| **Prerequisite** | Tasks 1 and 2 completed and VDB access configured. |

**Inputs**

| Item | Source |
| --- | --- |
| Collected TDoc DOCX files | Local paths from Task 1 |
| VDB connection details | Configuration setting |
| KG connection details | Configuration setting |

> Task 4 depends on Task 2 for two reasons.
>
> 1. VDB point metadata must include tdocNumber to link to the KG. Task 1 derives the number by parsing the Excel file, but the link is only valid once Task 2 loads the matching TDoc node.
> 2. The Phase-6 §3.3 metadata schema requires filtering metadata such as source, type, release, agendaItem, and title for each chunk. Look it up in the KG from the TDoc node using tdocNumber.
>
> Task 4 therefore needs Neo4j access to obtain metadata.
>
> **Incremental processing.** The Phase-6 parser (03_parse_full_scope.py) supports `--meetings` to select meetings. Task 4 uses it to parse and chunk only the target meeting's TDocs.
>

**Outputs**

| Item | Description |
| --- | --- |
| VDB points | An embedding vector for each TDoc chunk plus metadata including tdocNumber and meeting identifier (see Phase-6 §3.3). Update existing points idempotently. |

**Failure handling**

| Failure | Handling |
| --- | --- |
| VDB inaccessible | Stop and report the connection error. |
| Local encoder embedding failure | Use the retry and failure counting rules of the central registry and the Phase-6 loader. Record the failure count and IDs. |
| Point failed to load | Record the failed point and continue, then report failed points at the end. |

---

### 3.5 Idempotent loading

All load operations must be idempotent. Repeated runs for the same meeting must leave the KG and VDB in the same state.

**KG loading (Tasks 2 and 3) — create or update**

| Principle | Description |
| --- | --- |
| Node identity | Look up nodes by their unique IDs. Task 2 uses the Phase-1 keys: `tdocNumber` (TDoc, CR, LS), `meetingNumber` (Meeting), `companyName` (Company), `contactId` (Contact), `workItemCode` (WorkItem), `agendaNumber` (AgendaItem), `specNumber` (Spec), `releaseName` (Release), and `wgName` (WorkingGroup). See Phase-1 Step 7. Task 3 uses `resolutionId` (Resolution, pattern `{TYPE}-{meeting}-{agenda}-{seq}`), `tdocNumber` (Summary and SessionNotes), and `figureId`/`tableId`/`chartId` (Embedded Content). |
| Existing node | Overwrite properties without creating a node. |
| Missing node | Create it. |
| Relationships | Do not create a relationship when one with the same direction, type, and key already exists. |

> With this pattern, loading the same meeting twice does not increase KG node or relationship counts.
>

**Stale cleanup constraint on incremental updates**

> Phase 2 has a stale cleanup routine (`cleanup_stale_resolutions()`) that deletes existing Resolution nodes absent from the current input. If the input to an incremental update contains only new meeting Resolutions, older meeting Resolutions could be mistaken for stale data and deleted.
>
>
> **Requirement:** For Task 3, stale cleanup must affect only the meeting selected by the run parameter. Do not delete existing nodes for other meetings. Implement this by constraining stale cleanup to the target meeting or disabling it in incremental mode.
>
> **Implementation warning:** The Phase 2 cleanup scans the entire database and deletes nodes absent from the input JSON-LD. Using it unchanged with a meeting-only input would delete every other meeting's Resolutions. A resolutionId includes a meeting number (e.g. AGR-123-8.1-001), so filtering by meeting is possible. Verify the constraint during implementation.
>
> **E-8 required preflight safeguards to prevent recurrence of the RAN4 deletion incident**
> 1. **Require explicit scope:** The proposed `cleanup_stale_resolutions(target_meeting_ids: list[str])` signature accepts an explicit scope. Refuse execution if it is missing rather than implicitly scanning the full database.
> 2. **Run a dry run first:** Before updating, use `--dry-run` to report the number of deletion candidates. Abort if it exceeds the number of input Resolutions for the target meeting, indicating candidates outside that meeting.
> 3. **Delta threshold:** If one run would delete **more than 50%** of the input Resolution count, abort and ask the user to review.
> 4. **Backup snapshot:** Immediately before the update, export nodes and relationships for the target meeting to the operational backup directory so they can be recovered.
> 5. **Post-check invariant:** Query the number of Resolutions before and after for meetings **outside the target scope** and ensure it is unchanged. Abort and recover immediately if the counts differ.
> 6. **Incident reference:** Any one of safeguards 1, 2 or 5 would have blocked the deletion of Agreement, Table and Figure nodes during the Phase 10→2 incident. See the operations lessons for the postmortem and prevention checklist.
>

**VDB loading (Task 4) — create or overwrite**

| Principle | Description |
| --- | --- |
| Point identity | Per-TDoc-chunk chunkId (Phase-6 §3.3 format: {tdocNumber}-{chunkIndex:03d}) |
| Existing point | Overwrite vector and metadata without creating a point. |
| Missing point | Create it. |

> With this pattern, embedding and loading the same TDoc twice does not increase the VDB point count.
>

**Phase-11 reuse.** The TS/CR/TR pipeline can use both patterns from Phase-10 unless its own Spec defines a different one.

---

## Step-4. Execution control requirements

### 4.1 Execution control

The operator can start the pipeline in three modes.

| Mode | Description | Scenario |
| --- | --- | --- |
| **Manual selection** (default) | Run with an explicitly named meeting. | Scenarios A and B |
| **Automatic discovery** | Detect and process unprocessed meetings automatically. | Scenario C |
| **Verification** | Check inputs and readiness without loading the KG or VDB. | All scenarios |

**Preflight validation**

The pipeline runs the following checks at launch for every mode. Any failed check refuses the run and reports the reason.

| # | Check | Applies to | On failure |
| --- | --- | --- | --- |
| V-1 | KG and VDB connectivity | Always, with a verification-mode option to skip connections and check parameters only. | Refuse the run and report the connection error. |
| V-2 | Parameter validity, including meeting ID syntax and configured range | Always | Refuse the run and show the valid scope. |
| V-3 | Prerequisite task completion | Single-task runs (Scenario B) only. Full runs (A and C) run in order from Task 1. | Refuse the run and report incomplete tasks. |
| V-4 | Vector space compatibility | Runs that include Task 4. Compare the declared encoder dimension for the TDoc collection name against the actual dimension reported by the VDB. | Refuse the run if the declaration is missing, dimensions differ, or the VDB is inaccessible. If the collection does not yet exist, log that there is nothing to compare and pass. See §4.3. |

> **Change in V-4 semantics.** V-4 no longer compares a model version in state with the current setting. That record does not establish which vectors were actually loaded into the VDB. It was only updated after Task 4 succeeded, so one mismatch blocked every run that included Task 4. V-4 now compares the declared encoder dimension against the actual dimension of that collection. Equal dimensions do not establish model identity. The assumption that the model is shared relies on Task 4 selecting its encoder from the same declaration.

**Verification mode**

Run V-1–V-4 without loading either database. Estimate output by task, such as node and chunk counts, and report to the operator. KG and VDB state remain unchanged.

> Use verification mode before processing a new meeting or after changing configuration.
>

**Single-task execution**

These rules apply when the operator selects one task in Scenario B.

| Rule | Description |
| --- | --- |
| Prerequisite checks | Prerequisite tasks for the selected task must be successful in state. |
| Pipeline scope | Run only the selected task. Do not start downstream tasks automatically. |
| State update | Update state with the selected task's result. |

---

### 4.2 Observability

These metrics and records let the operator inspect the result after a run.

**Per-task metrics**

| Task | Metric | Description |
| --- | --- | --- |
| Task 1 | TDocs collected | TDoc files collected from the remote repository |
| Task 1 | Collection failures | Number of TDocs that could not be fetched, with the missing list |
| Task 1 | Parsing successes and failures | Counts and a list of parsing failures |
| Task 2 | New KG nodes | Phase-1 nodes created by the run |
| Task 2 | Updated KG nodes | Existing nodes whose properties were updated |
| Task 2 | New companies | Company nodes not in the alias mapping. Check whether they duplicate an existing company. |
| Task 3 | New KG Resolutions | New Agreement, Conclusion, and WorkingAssumption nodes |
| Task 3 | Updated KG Resolutions | Existing Resolution nodes whose properties changed |
| Task 3 | New Summary and SessionNotes | New Summary and SessionNotes nodes |
| Task 3 | New Embedded Content | New Figure, Table, and Chart nodes |
| Task 4 | New VDB points | Points created in this run |
| Task 4 | Updated VDB points | Existing points updated by this run |

> In an idempotent rerun (Scenario A-2), the new count is zero and the updated count is the total.
>
>
> **KG TDoc and VDB point counts may differ.** Task 2 counts KG TDocs based on TDoc_List Excel, while Task 4 counts VDB points parsed from DOCX. A TDoc can be listed even when no DOCX was uploaded, as can occur for not treated or reserved entries. Those TDocs have no VDB points.
>

**State updates**

The pipeline records these items after a run.

| Item | Description |
| --- | --- |
| Completed meeting | Identifier of a meeting completed successfully in this run |
| Failure history | Failed task number and cause, written only on failure |
| Per-task times | Start and completion time for each task |
| Metrics | All the per-task metrics above |

**Run logs**

Each pipeline run saves logs automatically.

| Item | Description |
| --- | --- |
| Storage path | `{date}_{meetingID}/` under the Phase 10 log directory |
| pipeline.log | Overall stdout and stderr, including start, completion, and error messages by task |
| validation_report.json | CQ results and a snapshot of the metrics above |
| Retention | Indefinite, without yearly rotation because runs are infrequent |

**Cumulative update history**

On completion, append a record to update_history.json in the Phase-10 logs directory.

| Field | Type | Description |
| --- | --- | --- |
| run_id | String | `{date}_{meetingID}` (e.g. "20260317_RAN4_117") |
| pipeline | String | "meeting" |
| target | String | Meeting identifier (e.g. "RAN4#117") |
| executed_at | String | Run completion time (ISO 8601) |
| duration_seconds | Integer | Entire pipeline duration in seconds |
| scenario | String | Execution scenario (A/B/C) |
| tasks_run | Array | Task numbers executed, e.g. [1, 2, 3, 4] |
| status | String | "success" / "partial" / "failed" |
| cq_result | String | CQ result summary, e.g. "13/13 PASS" |
| metrics | Object | Per-task metrics above |

> incremental_state.json records current state. update_history.json accumulates past runs for later lookup. The two files serve different purposes.
>

---

### 4.3 Exception handling

The pipeline takes these actions when a run deviates from the normal flow.

| Situation | Detection | Pipeline action | Operator action |
| --- | --- | --- | --- |
| Task fails during a run | Task failure | Stop and record the task and cause (Step-3 §3.1–3.4). | Diagnose and rerun in Scenario B. |
| KG or VDB disconnects during a run | Connection error | Stop current task and pipeline. | Restore connectivity and rerun. |
| Vector space mismatch | V-4 preflight | Refuse the run and report the declared and actual dimensions. | Correct the collection declaration or reload with the declared encoder, then rerun. |
| Meeting outside processing range | V-2 preflight | Refuse the run and show the valid range. | Update the configured range or change the parameter. |
| Remote repository inaccessible during automatic discovery | Remote lookup failure | Stop and report the error. | Check access settings and rerun. |

> **Vector space mismatches.** Mixing existing and new points from different vector spaces degrades retrieval. The pipeline does not accept this automatically or offer an operator override. If V-4 detects a mismatch, align the declaration and collection before rerunning.
>

---

## Step-5. Validation

### 5.1 Validation goals

| # | Validation goal | Operational goal |
| --- | --- | --- |
| G-1 | Verify that all new meeting data was added to KG and VDB. | O-1 |
| G-2 | Verify that KG and VDB are unchanged after an idempotent rerun. | O-3 |
| G-3 | Verify that single-task execution respects prerequisites. | O-2 |
| G-4 | Verify that rerunning only the relevant task recovers from a partial failure. | O-2 |
| G-5 | Verify that the pipeline stops, refuses, or warns as specified in unusual situations. | — |

---

### 5.2 Success criteria

A successful pipeline run meets all the following criteria.

| # | Criterion | Success condition |
| --- | --- | --- |
| S-1 | Task 1 collection and parsing complete | TDocs collected > 0. Collection failures must be 0. If nonzero, report missing items and have the operator decide whether to continue. |
| S-2 | Task 2 KG loading complete | Exactly one new or updated Meeting node. New or updated TDoc nodes = successfully parsed TDocs. All other Phase-1 nodes loaded (Company, Contact, WorkItem, AgendaItem, Release, Spec, and WorkingGroup). |
| S-3 | Task 3 KG loading complete | New or updated Resolution nodes > 0. Summary and SessionNotes nodes >= 0 if present in the meeting. Figure, Table, and Chart nodes >= 0 if present. |
| S-4 | Task 4 VDB loading complete | New or updated points > 0. Embedding failures must be 0. If nonzero, report skipped items and let the operator decide whether to accept the result. |
| S-5 | State update complete | Completed meeting identifier and per-task completion times are recorded. |

> **S-1 exception.** A zero TDoc count may be correct for some meetings, such as one canceled before a rapporteur meeting. The operator must explicitly approve the exception.
>
>
> **S-3 allowance.** Zero resolutions can mean the final report is not yet available. The operator checks and reruns Task 3 when appropriate.
>

---

### 5.3 Competency questions (CQs)

These queries check KG and VDB state after a run.

**KG validation**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-K1 | Check that the target Meeting node exists. | Exactly one node with canonicalMeetingNumber equal to the target ID. |
| CQ-K2 | Check the target meeting's TDoc count. | Number of TDoc nodes linked to Meeting equals Task 1 parsing successes. |
| CQ-K2a | Check other Phase-1 nodes for the target meeting. | Company, Contact, WorkItem, AgendaItem, Release, Spec, and WorkingGroup nodes derived from the meeting's TDocs are loaded. |
| CQ-K3 | Check Resolution count. | More than zero Resolution nodes are linked to Meeting. |
| CQ-K3a | Check Summary and SessionNotes. | Summary and SessionNotes nodes for the meeting are linked to Meeting, if present. |
| CQ-K3b | Check embedded content. | Figure, Table, and Chart nodes are linked to Meeting by containedIn, if present. |
| CQ-K4 | Check TDoc-to-Meeting relationship integrity. | All TDoc nodes for the meeting have a presentedAt relationship. |
| CQ-K5 | Check for duplicate nodes. | No two TDoc nodes share a tdocNumber. |
| CQ-K6 | Check for duplicate Resolutions. | No two Resolution nodes share a resolutionId. |

**VDB validation**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-V1 | Check point count for the target meeting. | VDB `meetingId` preserves the parsed output directory's name and may retain the meeting format suffix. Filtering by the KG `canonicalMeetingNumber` alone would drop suffix-bearing meetings and report those zero results as unloaded. Use actual directory names from the parsed output tree (`phase-10/validation/post_validate._vdb_meeting_names`), and expect a point count > 0. |
| CQ-V2 | Check required metadata. | Every point for the meeting has tdocNumber and meetingId. See Phase-6 §3.3 for the full schema. |
| CQ-V3 | Check KG–VDB join keys and count reasons for missing points. | Check in both directions. Zero tdocNumbers should appear only in the VDB. Assign measurable reasons to KG-only TDocs and count them by document: not submitted, not converted, outside parser scope, a copy of a different document, unreadable, or no text. Fail if any are unexplained or the corpus tree is absent. The counts need not be identical. Unsubmitted documents, documents outside parser scope, and copies of other documents are not eligible for VDB loading. |
| CQ-V4 | Check duplicate points. | No two points share a chunkId. |

---

### 5.4 Idempotency test

Check that an idempotent rerun (Scenario A-2) behaves as intended.

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Run a new meeting (Scenario A-1). | Meet §5.2 success criteria. Record KG node count and VDB point count. |
| 2 | Rerun the same meeting (Scenario A-2). | Pipeline completes. |
| 3 | Compare KG node count after rerun. | Same as Step 1. New nodes = 0, updated nodes = total. |
| 4 | Compare VDB point count after rerun. | Same as Step 1. New points = 0, updated points = total. |
| 5 | Repeat all §5.3 CQs. | Same results as Step 1. |

---

### 5.5 Test recovery after partial failure

Use Scenario B to verify recovery after one task fails.

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Reproduce a Task 3 failure by blocking the KG connection, then run the pipeline. | Pipeline stops at Task 3 and records the failure. |
| 2 | Run Task 4 by itself despite the Task 3 failure. | Task 4 completes. Task 3 state is unchanged. |
| 3 | Restore KG connectivity and rerun only Task 3. | Task 3 completes and meets CQ-K3 expectations. |
| 4 | Run all §5.3 CQs. | All CQs meet expectations. |

---

### 5.6 Edge cases

| Case | Situation | Expected behavior |
| --- | --- | --- |
| E-1 | Meeting ID outside the configured range | V-2 refuses the run and shows the valid range. |
| E-2 | Some TDocs are inaccessible during Task 1. | Skip affected TDocs, report missing items, and continue. |
| E-3 | Automatic discovery finds no unprocessed meetings. | Report no targets and exit normally. |
| E-4 | Actual TDoc collection dimension differs from the declared encoder dimension. | V-4 refuses the run. |
| E-5 | Operator requests Task 3 before Task 2 completes. | V-3 refuses the run and reports the Task 2 prerequisite. |
| E-6 | Verification mode leaves KG and VDB unchanged. | Node and point counts match their pre-verification values. |
| E-7 | Automatic discovery finds several unprocessed meetings. | Process them oldest first and log the order. |

---
## Current execution scope

Task 4 depends on Tasks 1 and 2, and the full pipeline stops if Task 3 fails. The meeting-specific cleanup and preflight checks in §3.5 are design requirements. The current implementation combines the existing JSON-LD files and then cleans stale nodes across the entire database. See [Step 4](../step4_meeting-pipeline.md#safe-incremental-parsing-in-task-3) for the input preservation requirements and actual implementation scope.

## Completion and retries

Scenarios A and C run Tasks 1–4 and the CQs. They record a meeting as complete when there is at least one CQ result, all checks pass, results are saved, and the validators close. A CQ failure or error is written as `partial` in history and returns exit code 1. Completed tasks remain recorded, and automatic discovery can select the meeting again.

An FTP listing failure exits with code 1, distinct from a successful empty listing. Reprocessing a completed meeting clears its previous completion flag and uses its detailed state. Fourteen shared synthetic regression checks were applied for RAN1–5 (`scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py`). CQ strings and criteria remain unchanged.
