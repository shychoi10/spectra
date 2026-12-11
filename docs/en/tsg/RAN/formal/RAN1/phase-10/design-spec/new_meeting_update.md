# phase-10: New meeting update

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN1/phase-10/design-spec/new_meeting_update.md)

This document records the original requirements and the later implementation review. For current commands and validation scope, read the [Phase-10 guide](../README.md) alongside the implementation review below.

## Step-0 Background

### 0.1 Problem

| Phase | Role | Limitation |
| --- | --- | --- |
| Phase-0 | Collect and convert meeting documents from 3GPP FTP | Run manually, with no link to the next phase |
| Phase-1 | Load TDoc metadata into the KG | Trigger manually after Phase-0 |
| Phase-2 | Load meeting resolutions into the KG | Check Phase-1 completion manually before running |
| Phase-6 | Load TDoc text into the VDB | Check Phase-1 completion manually before running |
| **Phase-10** | **Coordinate the four preceding tasks in a single pipeline** | - |

> Phase-10 coordinates Phases 0, 1, 2, and 6 for a meeting. Phases 3–5 (TS/CR/TR ontology) and Phases 7–9 (TS/CR/TR vector database) have no direct execution dependency for a per-meeting incremental update. Phase-11 defines the separate pipeline for those phases.
>

> Before Phase-10, adding a new meeting such as RAN1#123 to the graph and vector store required running about ten scripts from Phases 0, 1, 2, and 6 in order. Running them out of order or stopping partway could leave the stores inconsistent, with no clear recovery criteria. Connection settings and input scope were also spread across scripts, so changing a setting could require editing several files.
>

### 0.2 What Phase-10 addresses

| Before | With Phase-10 |
| --- | --- |
| Run about 10 scripts manually in order to add a meeting. | A single pipeline runs Tasks 1–4 automatically. |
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
|  +------------+   +------------+                  |               |
|                        |                          |               |
+------------------------+--------------------------+---------------+
                         |                          |
                Tasks 2 and 3 load              Task 4 loads
                         v                          v
            +------------------+      +------------------------+
            |  Neo4j (KG)      |      |  Qdrant (VDB)          |
            | Phases 1–5       |      | Phases 6–9            |
            +------------------+      +------------------------+
```

> Dependency summary: Run Tasks 1, 2, and 3 in order. Task 4 can run after Tasks 1 and 2. Tasks 3 and 4 are independent.
>

> Phase-10 defines the TDoc-focused meeting pipeline. Phase-11 defines the TS/CR/TR pipeline and extends and reuses Phase-10 configuration management.
>

### 0.4 Prerequisites

> Phase-10 operates on the outputs of an existing Phase-1 through Phase-9 build.
>
> - The Neo4j KG must contain Phase-1–5 data.
> - The Phase-6 through Phase-9 outputs must be loaded into the Qdrant vector store.
> - Build the initial databases separately. Phase-10 adds new meeting data incrementally.
> - Task 1 of Phase-10 collects a new meeting in place of Phase-0. This design assumes the existing meetings (RAN1#84–#122b) are already in the graph and vector store.

### 0.5 Dependencies

| Dependency | Required? | Purpose |
| --- | --- | --- |
| Neo4j (KG instance shared by Phases 1–5) | At runtime | Task 2 loads Phase-1 nodes and relationships. Task 3 loads Phase-2 nodes and relationships. |
| Qdrant (VDB instance shared by Phases 6–9) | At runtime | Task 4 loads TDoc chunk points. |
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

---

### 0.7 Terms

**Terms already defined in Phases 1–6**

| Term | Definition | Reference |
| --- | --- | --- |
| **TDoc** | Technical Document submitted to a 3GPP meeting | Phase-1 Tdoc class |
| **tdocNumber** | Unique TDoc identifier (e.g., R1-2500001) | Phase-1 Tdoc.tdocNumber |
| **Meeting** | One 3GPP meeting (e.g., RAN1#123) | Phase-1 Meeting class |
| **Meeting identifier** | Normalized value that identifies one meeting (e.g., RAN1#123), with the `-e` suffix removed for the Phase-10 execution-history key | Phase-1 Meeting.canonicalMeetingNumber |
| **Resolution** | Umbrella term for Agreement, Conclusion, and WorkingAssumption | Phase-2 |
| **Chunk** | A piece of a document treated as a search unit. Task 4 loads TDoc chunks into the VDB. | Phase-6 Step-0 |
| **Embedding** | Vector representation of text. Task 4 embeds TDoc chunks. | Phase-6 Step-0 |

**Phase-10 terms**

| Term | Definition | Example |
| --- | --- | --- |
| **Pipeline** | Ordered execution of tasks that add new meeting data to the KG and VDB | Tasks 1 → 2 → 3 and 4 |
| **Task** | Independently executable pipeline unit with defined inputs, outputs, and success criteria. This Phase-10 term is distinct from the Step/Stage hierarchy in the Phase-1–9 Specs. | Task 1: Collect and parse source data |
| **Incremental update** | Add a new meeting while preserving data from existing meetings | Add RAN1#123 after completing RAN1#122b |
| **Idempotent load** | Rerunning the same input yields the same loaded records and no duplicates. | Running a meeting twice leaves node and point counts unchanged. |
| **Configuration setting** | Value needed for execution that varies by environment or operating policy | KG connection details and meeting range |
| **State** | Execution history tracked by the pipeline, including the last processed meeting and results per task | Last completed meeting: RAN1#122b |
| **Operator** | Person who runs, monitors, and recovers the pipeline | Data engineer or standards specialist |
| **Run parameter** | A value chosen by the operator for a run. Unlike a setting, the value may change for every run. | Target meeting: RAN1#123 |

---

### 0.8 Summary

| Item | Details |
| --- | --- |
| Main goal | Add new meeting data to the KG and VDB incrementally through one pipeline. |
| Audience | Pipeline operators, including data engineers and standards specialists |
| Existing assets | Neo4j (Phase-1–5 KG) and Qdrant (Phase-6–9 VDB) |
| New design | Meeting pipeline (Tasks 1–4) and configuration management |
| Unit of work | One meeting (e.g., RAN1#123) |
| Phase-11 relationship | Phase-11 extends and reuses the configuration design. |

---

### 0.9 Spec steps

| Step | Name | Key question | Deliverable |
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
| Concurrent meeting processing | Adds complexity and remains an extension point. |

---

## Step-1 Goals and scope

### 1.1 Operational goals

Phase-10 is for pipeline operators. This audience differs from the engineers and specialists who use search. After a 3GPP meeting closes, the operator adds its data to the KG and VDB. See Step-0 §0.7 for definitions.

| Item | Details |
| --- | --- |
| Main goal | Add new meeting data to the KG and VDB incrementally through one pipeline. |
| Audience | Pipeline operators, such as data engineers and standards specialists |
| Unit of work | One meeting (e.g., RAN1#123) |
| Frequency | After a 3GPP RAN1 meeting (typically once or twice per quarter) |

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

The routine case is to add a 3GPP RAN1 meeting to the graph and vector store after it ends.

| Item | Details |
| --- | --- |
| **Trigger** | The meeting has ended and its documents are confirmed on FTP. |
| **Execution** | Run the entire pipeline with the target meeting identifier. |
| **Dependencies** | Run Tasks 1, 2, and 3 in order. Run Task 4 after Tasks 1 and 2. |
| **Success** | Meets Step-5 §5.2. |

**A-1. New unprocessed meeting**

| Item | Description |
| --- | --- |
| Situation | First processing of the meeting, with no state history |
| Input | Meeting identifier (e.g., RAN1#123) |
| Output | New Meeting, TDoc, and Resolution nodes in the KG and new VDB points |
| Example | Add data from RAN1#123 after completing RAN1#122b |

**A-2. Idempotent rerun of a processed meeting**

| Item | Description |
| --- | --- |
| Situation | Rerun a meeting already marked complete in state. |
| Input | Meeting identifier (e.g., RAN1#122b) |
| Output | KG and VDB unchanged, including node and point counts |
| Example | Rerun a processed meeting to check pipeline behavior. |

> A-1 and A-2 use the same execution flow. Only the state lookup differs (unprocessed versus complete). The idempotent load mechanism in Step-3 §3.5 prevents duplicates.
>

---

### Scenario B. Rerun one task

Use this to recover from a task failure or regenerate one task's outputs.

| Item | Details |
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

| Item | Details |
| --- | --- |
| **Trigger** | Operator starts automatic mode. |
| **Execution** | Compare recorded state against the 3GPP remote directory listing to discover and process unprocessed meetings. |
| **Input** | None (automatic discovery) |
| **Output** | All detected unprocessed meetings are added to the KG and VDB. |
| **Dependencies** | Step-2 §2.3 change detection requirements |
| **Success** | Each detected meeting meets Scenario A-1 success criteria. |
| **Example** | After a gap in operation, add several new meetings (RAN1#123 and #124) in one run |

> Step-4 §4.1 defines control requirements for automatic mode.
>

---

### 1.3 Included and excluded scope

**In scope**

| Item | Notes |
| --- | --- |
| Add RAN1 meeting TDoc metadata to the graph | Phase-1 graph increment |
| Add RAN1 meeting resolutions to the graph | Phase-2 graph increment |
| Add RAN1 meeting TDoc text to the vector store | Phase-6 vector store increment |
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

## Step-2 Configuration management

### 2.1 Configuration categories

The pipeline manages two kinds of values.

| Kind | Definition | Frequency | Set by |
| --- | --- | --- | --- |
| **Configuration setting** | Value that depends on environment or operating policy and is fixed before a run. | Rarely, when the environment changes | Operator before execution |
| **Execution parameter** | Value the operator supplies for a specific run, which can vary each time. | Every run | Operator at launch |

Configuration settings fall into two categories.

| Category | Description | Example |
| --- | --- | --- |
| **Scope setting** | Defines eligible input and limits the valid values of run parameters | Eligible meetings from RAN1#84 onward |
| **Environment settings** | Connection information for systems the pipeline uses | KG and VDB connection details |

> **Settings versus run parameters:** “Process RAN1#123” is a run parameter. “Process only meetings starting with RAN1#84” is a setting. The pipeline rejects a run parameter that falls outside the configured scope.
>

---

### 2.2 State categories

State is execution history that the pipeline records and reads itself. Operators do not edit it directly. It must survive restarts.

| Category | Description | Example |
| --- | --- | --- |
| **Processing history** | Results by meeting, including completed, failed, and unprocessed states | Last completed meeting: RAN1#122b |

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
| D-3 | Normalize the meeting identifier | The pipeline uses `RAN1#XXX` without the hosting-mode marker as its internal comparison key (e.g., `RAN1#123` or `RAN1#122b`). RAN1 is the only WG that writes bis as `b`. Remote FTP directories can use `TSGR1_{n}`, `TSGR1_{n}b`, `TSGR1_{n}-e`, `TSGR1_{n}b-e`, or `TSGR1_{n}b_e`. Normalize both the directory name and the processing-history identifier before comparing them. Remove `-e` or `_e` but keep the bis marker. See `docs/tsg/build/standards/meeting_id_normalization.md` §3.2 and `core/config_loader.normalize_meeting_id`. Comparing raw names can mark an already processed meeting as unprocessed. |
| D-4 | Process unprocessed meetings in order. | For several detected meetings, process oldest first. A new TDoc may reference an earlier one (isRevisionOf, replyTo, etc.). Its target must already be in the KG for the relationship to be valid. |
| D-5 | Determine whether a meeting is complete | `core/minutes_recognizer.py` examines filenames in `Report/` or `Reports/` and their immediate subdirectories. Rank final (final only), then published (neither draft nor final, both markers, or names containing only a TDoc number), then draft (draft only). Files in `History/` or `Archive/` rank below unarchived files only within the same tier, so an archived final alone still marks a meeting complete. The strongest final or published candidate yields COMPLETE, a draft-only result yields DRAFT, no minutes candidates yields NOT_READY, no candidates but an unrecognized filename yields UNRECOGNIZED, and any meeting or report directory listing failure yields ERROR and exit code 1. The next run checks again. When picking the minutes DOCX for processing, consider TDocs submitted under `Docs/` in other meetings as well. Candidates must cover at least 50% of the target meeting's TDocs, including candidates in its own report folder. Submitted candidates with coverage from 33% through 96% are accepted with an INFO log marker `[재측정 신호]` ("remeasurement suggested"). This is not a rejection gate, and no code consumes it. Operators decide whether to remeasure the threshold. |

> **Run mode:** To specify a meeting explicitly, omit `--auto`. The current CLI rejects combining `--auto` with a meeting ID, `--task`, or `--validate-only`.

---

### 2.4 Configuration settings and execution parameters

| Item | Category | Value type | Frequency | Notes |
| --- | --- | --- | --- | --- |
| First eligible meeting | Scope | Setting | Rarely changes | RAN1#84, the first meeting in the original build |
| Last eligible meeting | Scope | Configuration | When adding a meeting | Operator updates it manually. Only meetings in range are allowed, including for Scenario C. |
| KG connection details (host, port, credentials) | Environment configuration | Configuration | When the environment changes | Neo4j instance shared by Phases 1–5 |
| VDB connection details (host, port, credentials) | Environment configuration | Configuration | When the environment changes | Qdrant instance shared by Phases 6–9 |
| 3GPP repository access | Environment | Configuration | Rare | Required for Task 1 in all scenarios and for automatic detection in Scenario C. |
| Target meeting identifier | - | Run parameter | Every run | E.g., RAN1#123 in Scenarios A and B |
| Task to rerun | — | Execution parameter | As needed | One of 1–4 in Scenario B. |
| Execution mode | — | Execution parameter | As needed | Manual selection (default), automatic discovery, or verification. See Step-4 §4.1. |

> **Phase-11 extension.** The separate Phase-11 Spec adds processing scope and version tracking for TS, CR, and TR.
>

---

## Step-3 Task definitions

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

| Item | Details |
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
| Parsed TDoc metadata | Structured metadata including tdocNumber, title, company, and status, used by Task 2 | TDoc List Excel (TDoc_List_TSGR1_XXX.xlsx) |

> **File sources.** Task 1 collects TDoc DOCX from FTP Docs/, the final report from FTP Report/, and the TDoc_List Excel file from the FTP root. Tasks 2, 3, and 4 use the resulting local files and do not access FTP again.
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| Remote repository inaccessible | Stop and report the access error to the operator. |
| TDoc_List Excel collection failed | Stop. Task 2 cannot run. |
| Final report collection failed | Stop and inform the operator. Task 3 cannot run. |
| Some TDoc DOCX downloads failed | Record failures, continue, and report missing files on completion. |
| DOC-to-DOCX conversion fails | Log the skipped TDoc and continue |
| TDoc_List Excel parsing failed | Stop and report the parsing error to the operator. |

> Step-4 §4.1 V-2 rejects malformed or out-of-range meeting identifiers before Task 1.
>

---

### 3.2 Task 2. Load TDoc metadata into the KG

| Item | Details |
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

| Item | Details |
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
| WorkingAssumption → Agreement relationship | Link to the promoted Agreement (`promotedTo`, when present) |
| Summary and SessionNotes nodes | Phase-2 Tdoc subclasses. Update existing nodes by `tdocNumber` to keep reruns idempotent. |
| Summary → Meeting relationship | Link a Summary to the meeting where it was presented (`presentedAt`) |
| SessionNotes → Meeting relationship | Link SessionNotes to the corresponding meeting (`presentedAt`) |
| Summary → Company relationship | Moderator's company (`moderatedBy`) |
| SessionNotes → Company relationship | Ad-hoc Chair's company (`chairedBy`) |
| Figure, Table, and Chart nodes | Phase-2 embedded content. Update existing nodes by `figureId`, `tableId`, or `chartId` to keep reruns idempotent. |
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

| Item | Details |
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
> **Incremental processing:** Phase-6 can filter on a specific meeting identifier. Task 4 uses that filter to parse and chunk TDocs from the target meeting only.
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
| Node identity | Find nodes by unique identifier. Task 2 uses the Phase-1 keys `tdocNumber` (TDoc, CR, LS), `meetingNumber` (Meeting), `companyName` (Company), `contactId` (Contact), `workItemCode` (WorkItem), `id` with meeting and agenda number (AgendaItem, e.g., `tdoc:agenda/120-9.1`), `specNumber` (Spec), `releaseName` (Release), and `wgName` (WorkingGroup). See Phase-1 Step 7. Task 3 uses `resolutionId` (Resolution, pattern `{TYPE}-{meeting}-{agenda}-{seq}`), `tdocNumber` (Summary and SessionNotes), and `figureId`, `tableId`, or `chartId` (embedded content). |
| Existing node | Overwrite properties without creating a node. |
| Missing node | Create it. |
| Relationships | Do not create a relationship when one with the same direction, type, and key already exists. |

> With this pattern, loading the same meeting twice does not increase KG node or relationship counts.
>

**Stale cleanup constraint on incremental updates**

> Phase-2 removes stale Resolution nodes absent from the current input. If an incremental run supplies only resolutions for the new meeting, cleanup must not mistake earlier meetings' nodes for stale records.
>
>
> **Requirement:** For Task 3, stale cleanup must affect only the meeting selected by the run parameter. Do not delete existing nodes for other meetings. Implement this by constraining stale cleanup to the target meeting or disabling it in incremental mode.
>
> **Cleanup scope:** Remove stale nodes only within the target meeting scope. The resolutionId includes the meeting number, so implementations can filter by meeting and verify this behavior. See the maintenance analysis for defect details.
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

## Step-4 Execution control requirements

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
| V-4 | Vector space check | When Task 4 is selected, compare the encoder dimension declared for the TDoc collection ([P10-V01]) with the actual dimension Qdrant reports. | Stop if the declaration is missing, dimensions differ, or Qdrant is inaccessible. If the collection is absent, record that there is no existing collection to compare and proceed (see §4.3). |

> **Revised meaning of V-4:** Comparing the model version in run state with the configured model cannot establish what vectors are in the store. Because Task 4 updates the state only after success, a mismatch would also block every run able to update it. Instead, V-4 compares the encoder dimension declared for this TDoc collection with the actual stored dimension. Equal dimensions alone do not prove model identity. Task 4 selects the encoder from the same declaration.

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

### 4.2 Execution results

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
| Directory | `{date}_{meetingID}` (e.g., `20260317_RAN1_123`) |
| pipeline.log | Overall stdout and stderr, including start, completion, and error messages by task |
| validation_report.json | CQ results and a snapshot of the metrics above |
| Retention | Indefinite, without yearly rotation because runs are infrequent |

**Cumulative update history**

Append a record to `update_history.json` after each completed run.

| Field | Type | Description |
| --- | --- | --- |
| run_id | String | `{date}_{meetingID}` (e.g., "20260317_RAN1_123") |
| pipeline | String | "meeting" |
| target | String | Meeting identifier (e.g., "RAN1#123") |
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

### 4.3 Error handling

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

## Step-5 Validation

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

### 5.3 Validation queries (CQs)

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
| CQ-V1 | Count points for the selected meeting. | The VDB's `meetingId` is copied from the parsed output directory name and can retain the event marker. Filtering on the KG's normalized `canonicalMeetingNumber` would miss all those points and misreport them as not loaded. Resolve actual names from the parsed output tree with `phase-10/validation/post_validate._vdb_meeting_names`. The resulting point count is > 0. |
| CQ-V2 | Check required metadata. | Every point for the meeting has tdocNumber and meetingId. See Phase-6 §3.3 for the full schema. |
| CQ-V3 | Compare KG and VDB keys and account for missing points. | Compare both directions. VDB-only tdocNumber count must be 0. Classify each KG-only document by a measurable cause: not submitted, not converted, outside the parser's scope, copy of another document, unreadable, or empty body. FAIL if any KG-only document remains unexplained or the corpus tree needed for classification is absent. Counts need not be equal. A document not submitted, outside the parser's scope, or copied from another document cannot be expected in the VDB. |
| CQ-V4 | Check duplicate points. | No two points share a chunkId. |

---

### 5.4 Verify idempotency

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

## Appendix A: Baseline measurements

> This table holds the design's baseline figures. Update it when the baseline changes.

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P10-V01 | Embedding model | BAAI/bge-m3 (1,024 dimensions) | Model used to index Phases 6–9. Use the same model for new meetings to keep the vector space compatible. V-4 rejects a mismatch between the existing collection dimension and the declared encoder dimension (§4 E-4). It cannot distinguish two models with the same dimension. |

## Implementation review

Before execution, V-0 checks that query configuration agrees with the actual load destinations ([configuration and state guide](../step2_config-system.md)). Tasks 2 and 3 use the WG's default Neo4j, and Task 4 uses Qdrant at localhost:6333. `updated_nodes` and `updated_resolutions` count existing nodes from before-and-after totals. Compare properties separately to count actual property changes. Task 3 regenerates JSON-LD from the full set of current parsed results, so retain the parsed results of other meetings that must remain in the database.

The original requirements and baseline figures remain. The implementation review found the following.

- Combining `--auto` with a manual meeting ID, `--task`, or `--validate-only` is rejected (§2.3). Failure and waiting states in automatic mode are also reflected in the exit code.
- State and history JSON are replaced with fully serialized temporary files. A dry run creates no log directory. A combined dry run and validation-only run creates no CQ result file.
- Neo4j connection checks and post-run queries use READ sessions. The Cypher queries and CQ acceptance criteria were unchanged.
- An FTP listing error returns exit code 1 (§4.3). `run_all()` records completion after CQs pass, results are written, and the validator closes. CQ failures or errors remain in `partial` state.
- This review preserved the policies for ignoring already indexed points on retry after Task 4 enrichment and rechunking, counting partial failures, transitioning state, and invalidating downstream completion markers. These policies affect validation and state semantics.

This review did not run the live meeting pipeline. It passed 39 isolated error-handling checks and 120 existing vector-space checks. The state snapshot records 60 completed meetings and 15 detailed states, and only one of the 48 history records contains a CQ summary. The per-meeting CQ reports are unavailable, so the design's historical figures are distinct from new end-to-end results.


## Completion and retries

Scenarios A and C run Tasks 1–4 and then the CQs. The pipeline records meeting completion when at least one CQ result exists, all results pass, the validation result is saved, and the validator has closed. A failed CQ or error records the run as `partial` and exits with code 1. Existing task completion records are preserved and the meeting stays eligible for the next automatic discovery run.

An FTP listing error exits with code 1, distinct from a successful empty listing. Reprocessing a completed meeting clears its old completion marker and updates its detailed state. Fourteen shared synthetic regression tests cover RAN1–5 (`scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py`). CQ queries and individual pass criteria are unchanged.
