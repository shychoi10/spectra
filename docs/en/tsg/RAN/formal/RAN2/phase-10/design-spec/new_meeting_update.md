# phase-10: New meeting update

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-10/design-spec/new_meeting_update.md)

This document preserves the initial design and its later reviews. The independent execution of Task 4 and the skipped load in §3.0 and §3.4 describe the design and observed behavior at the time. A current full run executes Tasks 1–4 in order. Task 4 parses, enriches, rechunks, and loads the selected meeting. For current procedures, see the [Phase-10 guide](../README.md) and [meeting pipeline](../step4_meeting-pipeline.md). The baseline measurements and implementation reviews below apply to the environments in which they were recorded.

## Step-0 Background

### 0.1 Problem

| Phase | Role | Limitation |
| --- | --- | --- |
| Phase-0 | Collect and convert meeting documents from 3GPP FTP | Run manually, with no link to the next phase |
| Phase-1 | Load TDoc metadata into the KG | Trigger manually after Phase-0 |
| Phase-2 | Load meeting resolutions into the KG | Check Phase-1 completion manually before running |
| Phase-6 | Load TDoc text into the VDB | Check Phase-1 completion manually before running |
| **Phase-10** | **Coordinate the four preceding tasks in a single pipeline** | - |

> Phase-10 coordinates Phases 0, 1, 2, and 6 for the meeting pipeline. Phases 3–5 (TS, CR, and TR ontology) and 7–9 (TS, CR, and TR VDB) have no direct execution dependency on incremental updates for individual meetings. Phase-11 defines their separate workflow.

### 0.2 What Phase-10 addresses

| Before | With Phase-10 |
| --- | --- |
| To add a meeting, operators manually run scripts from Phases 0, 1, 2, and 6 in order. | Run Tasks 1–4 automatically in a single pipeline. |
| Recovery from an intermediate failure has no clear procedure. | Define failure and rerun behavior at the task level. |
| Settings are scattered and hardcoded. | Manage configuration under one scheme. |
| Processing history is not tracked. | Record execution history in state. |
| Reruns can duplicate records. | Idempotent loading makes reruns safe. |

### 0.3 Architecture

```
Original Phase-10 design

Task 1: Collect and parse source data (Phase-0)
   |
   +-------------------------------------------------+
   |                                                 |
   v                                                 v
Task 2: Load TDoc metadata (Phase-1)                 Task 4: Index TDocs for vector search (Phase-6)
   |                                                 |
   v                                                 v
Task 3: Load resolutions (Phase-2)                   Qdrant: ran2_tdoc_chunks
   |
   v
Neo4j (KG)




```

> Historical dependency summary after J-1: Tasks 1, 2, and 3 run in sequence. **Task 4 can run after Task 1, alongside Task 2.** Tasks 3 and 4 are independent. In the earlier RAN2 environment, Task 4 completed via the common Phase-6 pipeline before Task 2. This demonstrated that the Task 1, Task 4, Task 2 order was valid for that workflow. See the historical limitation in §3.4.

> **Reading the diagram**: `WG TDoc VDB` and §0.5's `Neo4j KG URI` are logical configuration names. For the RAN2 configuration shown here, the former resolves to `ran2_tdoc_chunks`. Appendix A lists the measured RAN2 settings.

### 0.4 Prerequisites

- Phase-1 through Phase-5 data must already be loaded into the KG (Neo4j on port 7688).
- Phase-6 through Phase-9 data must already be loaded into the VDB (Qdrant, including the WG TDoc VDB).
- Phase-10 adds new meetings **incrementally** after the **initial full build**.
- The design assumes the existing meeting data (RAN2#93 through #132) is already in the KG and VDB.

### 0.5 Dependencies

| Dependency | Required? | Purpose |
| --- | --- | --- |
| Neo4j (Neo4j KG URI) | At runtime | Task 2 loads Phase-1 nodes and relationships. Task 3 loads Phase-2 nodes and relationships. |
| Qdrant (Qdrant) | At runtime | Task 4 loads TDoc chunk points into the working group's TDoc collection. |
| Phase-1 tdocNumber convention (R2-\d{7}) | By design | Shared KG and VDB key for Tasks 2 and 4. |
| Phases 3–5 and 7–9 | No | No direct Phase-10 dependency. |

### 0.6 Relationship to Phase-11

| Item | Phase-10 (this Spec) | Phase-11 (separate Spec) |
| --- | --- | --- |
| Pipeline scope | Meetings (TDoc-focused) | TS, CR, and TR |
| Task count | Four | Defined separately |
| Configuration management | Defined in this Spec | Extended and reused |
| Idempotent loading | Defined in this Spec | Can be reused |
| KG linking key | tdocNumber (R2-) | sectionId (TS), tdocNumber (CR), trNumber (TR) |

---

### 0.7 Terms

**Terms already defined in Phases 1–6**

| Term | Definition | Reference |
| --- | --- | --- |
| **TDoc** | Technical Document submitted to a 3GPP meeting | Phase-1 Tdoc class |
| **tdocNumber** | Unique TDoc identifier (for example, R2-2500001) | Phase-1 Tdoc.tdocNumber |
| **Meeting** | Individual 3GPP meeting (for example, RAN2#131bis) | Phase-1 Meeting class |
| **Meeting identifier** | Normalized value that uniquely identifies a meeting, such as RAN2#131bis. The canonical form strips the `-e` suffix. | Phase-1 Meeting.canonicalMeetingNumber |
| **Resolution** | Umbrella term for Agreement, Conclusion, and WorkingAssumption | Phase-2 |
| **Chunk** | Segment of a document used as a search unit | Phase-6 |
| **Embedding** | Vector representation of text | Phase-6 |

**Phase-10 terms**

| Term | Definition | Example |
| --- | --- | --- |
| **Pipeline** | Ordered execution of tasks that add new meeting data to the KG and VDB | Tasks 1 → 2 → 3 and 4 |
| **Task** | Independently runnable unit of the Phase-10 pipeline, separate from the Step and Stage hierarchy in Phases 1–9 | Task 1 collects and parses source data. |
| **Incremental update** | Add data for a meeting while preserving existing data. | Add RAN2#131bis after processing RAN2#132. |
| **Idempotent load** | Rerunning the same input yields the same loaded records and no duplicates. | Running a meeting twice leaves node and point counts unchanged. |
| **Configuration setting** | Value needed for execution that varies by environment or operating policy | KG connection details and meeting range |
| **State** | Execution history tracked by the pipeline | Most recently completed meeting: RAN2#132 |
| **Operator** | Person who runs, monitors, and recovers the pipeline | Data engineer |

> **Tasks versus Steps and Stages (B-08)**: Phase-10 uses **Steps 0–5** for the document structure and **Tasks 1–4** for execution in the pipeline.
> - **Step**: Order of information in this design, from the Step-0 overview to the Step-5 summary.
> - **Task**: Pipeline execution unit. Tasks 1 and 2 precede Tasks 3 and 4, as shown in the original design.
>
> Correspondence:
>
> | Spec Step | Task scope | Summary |
> | --- | --- | --- |
> | Step-0 | All tasks | Overview, prerequisites, dependencies (§0.1–§0.7) |
> | Step-1 | Define Tasks 1–4 | §1 Requirements for discovering new meetings |
> | Step-2 | Task configuration inputs | §2 Configuration schema |
> | Step-3 | Individual task definitions | §3.1–§3.4 Inputs, outputs, and success criteria for each task |
> | Step-4 | Execution control | §4 Reruns and partial-failure recovery |
> | Step-5 | Result reporting | §5 State file and report |

---

### 0.8 Summary

| Item | Details |
| --- | --- |
| Main goal | Add data from new RAN2 meetings to the KG and VDB through one pipeline. |
| Intended user | Pipeline operator |
| Existing systems | Neo4j (Phase-1–5 KG, port 7688) and Qdrant (Phase-6–9 VDB) |
| New design | Meeting pipeline (Tasks 1–4) and configuration management |
| Processing unit | One meeting (for example, RAN2#131bis) |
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
| Initial full build | Completed in Phases 0–9. |
| Data deletion and rollback | Design only covers incremental additions. |
| Scheduling and automated triggers | An operator starts each run. |
| Changes to the KG or VDB schema | Defined by the Phase-1–9 specifications. |
| Concurrent meeting processing | Adds complexity and remains an extension point. |

---

## Step-1 Goals and scope

### 1.1 Operational goals

| Item | Details |
| --- | --- |
| Main goal | Add data from new RAN2 meetings to the KG and VDB through one pipeline. |
| Intended user | Pipeline operator |
| Processing unit | One meeting (for example, RAN2#131bis) |
| Frequency | After a 3GPP RAN2 meeting ends, typically once or twice per quarter. |

| # | Operational goal | Verification |
| --- | --- | --- |
| O-1 | Load all data from the new meeting into the KG and VDB. | Verify task-level node and point counts (§5.2). |
| O-2 | Identify the cause of a failure and rerun just the failed task. | Run tasks individually (§4.1 and §5.5). |
| O-3 | Rerun a meeting without changing the KG and VDB state. | Verify an idempotent rerun (§5.4). |
| O-4 | Inspect quantitative execution results. | Read task-level reports (§4.2). |

---

### 1.2 Operating scenarios

---

### Scenario A. Add data from a new meeting

After the 3GPP RAN2 meeting ends, add its data to the KG and VDB.

| Item | Details |
| --- | --- |
| Prerequisite | The selected meeting's Final Report is available on 3GPP FTP. |
| Command | `python -m pipelines.meeting_pipeline RAN2#131bis` |
| Result | Tasks 1–4 run in order and load meeting data into the KG and VDB. |

**A-1 First run**: Run Task 1 (collect), Task 2 (TDocs to KG), Task 3 (resolutions to KG), and Task 4 (TDocs to VDB).

**A-2 Idempotent rerun**: Rerun the same meeting. MERGE and upsert prevent duplicate records.

---

### Scenario B. Rerun one task

Recover from a task failure by rerunning just that task.

| Item | Details |
| --- | --- |
| Prerequisite | Tasks 1 and 2 completed. Task 3 failed. |
| Command | `python -m pipelines.meeting_pipeline RAN2#131bis --task 3` |
| Result | Run only Task 3. State for Tasks 1, 2, and 4 stays the same. |

---

### Scenario C. Run automatically

Discover unprocessed meetings and process them in order.

| Item | Details |
| --- | --- |
| Prerequisite | New meeting data is available on FTP. |
| Command | `python -m pipelines.meeting_pipeline --auto` |
| Result | Check for changes, identify unprocessed meetings, and run Scenario A for each one in order. |

---

### 1.3 Included and excluded scope

| Category | Included | Excluded |
| --- | --- | --- |
| Data source | RAN2 meeting documents from 3GPP FTP | Other working groups |
| Load targets | Neo4j (TDoc and resolution KGs) and Qdrant (TDoc VDB) | TS, CR, and TR pipeline (Phase-11) |
| Execution modes | Single meeting, single task, or automatic discovery | Concurrent meeting processing |
| Meeting range | RAN2#93 onward (meeting_range.start=93) | #92 and earlier |

---

## Step-2 Configuration management

### 2.1 Configuration categories

| Category | Description | Example | Change frequency |
| --- | --- | --- | --- |
| **Scope** | Boundary of the data processed by the pipeline | wg=RAN2, meeting_range | Once or twice a year |
| **Environment** | Infrastructure connection details | Neo4j URI, Qdrant host, FTP URL | When the environment changes |
| **Execution parameters** | Values for an individual run | Meeting identifier or task | On each run |

---

### 2.2 State categories

| Item | Description | Recorded by |
| --- | --- | --- |
| processed_meetings | List of completed meetings (scale reference [P10-V01]) | Pipeline automatically |
| meeting_details | Task outcomes, timings, and errors per meeting | Pipeline automatically |
| last_updated | Time of the most recent state change | Pipeline automatically |

The pipeline publishes state using the shared atomic JSON writer. If a write raises an error or is interrupted, the same
`StateManager` instance rereads the actual state file before the next query or retry.
If an interruption follows file replacement, it reconciles the in-memory state with the published file.

---

### 2.3 Change detection requirements

Scenario C uses these rules to discover unprocessed meetings.

| ID | Requirement | Description |
| --- | --- | --- |
| D-1 | FTP scan | List `TSGR2_*` directories under `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/`. Include candidates classified as directories. If listing or root-entry classification fails, propagate the error and end Scenario C with exit code 1. A successful empty listing means there is no new meeting. |
| D-2 | Unprocessed filter | Subtract processed_meetings from the FTP meeting list. |
| D-3 | Scope filter | Select only meetings within meeting_range. |
| D-4 | Sort | Process the oldest meetings first. |
| D-5 | Readiness | Run `core/minutes_recognizer.py` on names in `Report/` and `Reports/`, including one level below them. When selecting a minutes DOCX during processing, candidates can include minutes submitted as TDocs in another meeting's `Docs/` folder. A candidate from there must cover at least 50% of this meeting's TDocs. A coverage ratio of 33%–96% generates the `[재측정 신호]` INFO message without rejecting the candidate. The operator decides from the log whether to remeasure. |

**RAN2 report filename patterns**:

| Contents of Report/ | Classification | Pipeline |
| --- | --- | --- |
| Final minutes (name contains final only) or a public copy (name contains neither or both of draft and final), including TDoc names such as `R2-\d{7}` | **COMPLETE** | Eligible for processing |
| Only minutes with draft in the name | **DRAFT** | Excluded. Recheck on the next run. |
| No minutes folder, or only files with known non-minutes names such as Skeleton or TDoc_List | **NOT_READY** | Excluded |
| Files with unrecognized names and no minutes candidate | **UNRECOGNIZED** | Excluded |
| Minutes inside `History/` or `Archive/` | Apply the same rules, with archived candidates ranked later only when candidates would otherwise have equal priority. | A meeting can be COMPLETE when its only minutes are archived. |

> RAN2 differs from RAN1. RAN1 normally uses the `Final_Minutes_report_RAN1#*` pattern, while RAN2 also has minutes whose names contain only a TDoc number matching `R2-\d{7}`. Readiness checks use filenames and do not open ZIP archives. Recognized non-minutes patterns such as `TDoc_List_*` do not count.

For local versions, read the Dublin Core terms
`modified` element from `docProps/core.xml`. Match by namespace regardless of the XML prefix.
Pass an archive flag for each remote filename candidate.
Close the HTTP session used for list discovery on success, error, or interruption.

---

### 2.4 Complete configuration list

| Key | Type | Example | Meaning |
| --- | --- | --- | --- |
| scope.wg | String | "RAN2" | Working group |
| scope.meeting_range.start | Integer | 93 | First meeting in scope |
| scope.meeting_range.end | Integer | 135 | Last meeting in scope. The operator updates it manually. |
| neo4j.uri | String | "Neo4j KG URI" | KG connection |
| neo4j.user | String | "neo4j" | KG authentication |
| neo4j.password_env | String | "NEO4J_PASSWORD" | Environment variable name |
| qdrant.host | String | "localhost" | VDB host |
| qdrant.port | Integer | 6333 | VDB port |
| qdrant.collections.tdoc | String | "WG TDoc VDB" | Phase-6 collection. Appendix A gives the RAN2 settings. |
| ftp.base_url | String | "https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/" | FTP path |
| paths.source | String | "(path to downloaded meeting files)" | Downloaded source files |
| paths.derived | String | "(path to derived meeting files)" | Processing outputs |
| paths.logs | String | "(Phase-10 log path)" | Logs |

---

### 2.5 Main RAN2 settings

| Setting | RAN2 |
| --- | --- |
| scope.wg | RAN2 |
| scope.meeting_range | 93~135 |
| neo4j.uri | Neo4j KG URI |
| qdrant.collections.tdoc | WG TDoc VDB (see Appendix A for the configured key and value) |
| ftp.base_url | WG2_RL2/ |
| paths.* | meetings/RAN2 |
| TDoc prefix | R2- |
| Electronic meeting suffix | `-e`, `_e`, `bis-e` |

---

## Step-3 Task definitions

### 3.0 Flow and dependencies

```
Task 1 (collect and parse) ----------+
  ↓                                  |
Task 2 (TDoc KG)                     |
  ↓                                  ↓
Task 3 (Resolution KG)               Task 4 (TDoc VDB)

```

| Rule | Description |
| --- | --- |
| Task 1 → Task 2 | Task 2 can run only after Task 1 succeeds. |
| Task 2 → Task 3 | Task 3 can run only after Task 2 succeeds. |
| Task 1 → Task 4 | **Task 4 can run after Task 1 without waiting for Task 2 in the original design.** Revision for J-1: Task 1 metadata or the TDoc List is sufficient to resolve tdocNumber. The shared Phase-6 pipeline can finish before Task 2. |
| Task 2 ⊥ Task 4 | Tasks 2 and 4 are independent in the design. Either can run first, and they can run in parallel. |
| Task 3 ⊥ Task 4 | Tasks 3 and 4 are independent in the design. One can succeed if the other fails. |

---

### 3.1 Task 1. Collect and parse source data

| Item | Details |
| --- | --- |
| Role | Perform Phase-0 collection for the new meeting. |
| Input | Meeting identifier (for example, RAN2#131bis) |
| Processing | Download Docs and Report from FTP, extract ZIP archives, and convert DOC to DOCX. |
| Output | DOCX files under `TSGR2_{meeting}/` in the directory for converted meeting files. |
| Success criterion | Number of converted files > 0 ([P10-V02]) |
| Failure handling | Stop the run and record the failure in pipeline state. |

**RAN2-specific behavior**:
- FTP path: `WG2_RL2/TSGR2_{number}/`
- FTP directory name forms: `TSGR2_{n}`, `TSGR2_{n}bis`, `TSGR2_{n}-e`, `TSGR2_{n}_e`, and `TSGR2_{n}bis-e`.
- Two meeting identifiers fulfill distinct roles. The **retained form** preserves the event marker (`TSGR2_109_e` → `RAN2#109-e`, `Meeting.meetingNumber`). The **canonical form** strips it (`TSGR2_109_e` → `RAN2#109`, `Meeting.canonicalMeetingNumber`). The pipeline always compares canonical identifiers with its processing history using `core/config_loader.normalize_meeting_id`. For the authoritative rules, see `docs/tsg/build/standards/meeting_id_normalization.md` §3.2.
- The report ZIP can use `R2-\d{7}.zip`, in addition to the `Final_Minutes_*` pattern seen in RAN1.
- Collection writes to a temporary file, flushes and fsyncs it, and atomically replaces the destination. CLI exit paths close the HTTP session. Listing and file publishing errors propagate to the caller.
- Cleanup removes partial outputs if extraction into a new destination fails or is interrupted. On a rerun, extraction restarts from the source archive and preserves any existing successfully extracted directory.
- The converter and Task 1 skip checks validate DOCX and PPTX document parts, XML, and CRCs. PPT conversion is validated in a separate temporary output before publication. Validation failure for an existing file preserves the file and returns the error.
- Promotion of a TDoc_List selects a candidate whose promoted name allows Phase-1 to read its TDocs. A readable candidate becomes the new input. If a run finds no readable candidate, it preserves the existing input and reports a failure.

---

### 3.2 Task 2. Load TDoc metadata into the KG

| Item | Details |
| --- | --- |
| Role | Load Phase-1 data into the KG incrementally. |
| Input | Task 1 outputs and the TDoc_List spreadsheet (XLSX) |
| Processing | Generate JSON-LD and run Neo4j MERGE (Neo4j KG URI). |
| Output | Tdoc, Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, and WorkingGroup nodes |
| Success criterion | TDoc nodes for the selected meeting = rows successfully parsed from the TDoc_List ([P10-V03]) |
| Idempotency | MERGE on tdocNumber updates an existing node on a rerun. |

---

### 3.3 Task 3. Load resolutions into the KG

| Item | Details |
| --- | --- |
| Role | Load Phase-2 data into the KG incrementally. |
| Input | Task 1 output (Final Report DOCX) |
| Processing | Parse the report, extract resolutions, and run Neo4j MERGE (Neo4j KG URI). |
| Output | Agreement, Conclusion, WorkingAssumption, and Table nodes and their relationships |
| Success criterion | Resolution nodes linked to the selected meeting > 0 |
| Idempotency | MERGE on resolutionId updates an existing node on a rerun. |

**RAN2-specific Phase-2 rules**:
- The RAN2 Phase-2 Spec excludes Summary, SessionNotes, Figure, and Chart.
- CQ-K3a and CQ-K3b do not apply.

---

### 3.4 Task 4. Index TDocs for vector search

| Item | Details |
| --- | --- |
| Role | Load Phase-6 data into the VDB incrementally. |
| Input (design) | Task 1 outputs (source DOCX). Task 1 metadata or the TDoc List is sufficient to identify tdocNumber. |
| Input dependency (revised design) | **No hard dependency on Task 2 for tdocNumber.** Task 4 can run from Task 1 and the TDoc List. Tasks 2 and 4 are parallel paths, just as Task 3 ⊥ Task 4. |
| Processing | Parse DOCX, chunk and embed it, then upsert it into Qdrant (WG TDoc VDB). |
| Output | Added points in the WG TDoc VDB collection ([P10-V05]) |
| Success criterion (design) | Number of points for the selected meetingId > 0 |
| Idempotency | Upsert by chunkId updates an existing point with the same ID. |
| **Historical limitation** | The historical RAN2 Phase-10 setup did not provide a separate Task 4 script. The shared Phase-6 pipeline loaded RAN2#131bis before Task 2. A meeting pipeline run skipped the Task 4 load and checked the existing point count. It recorded a historical figure of 25,972, which Appendix A classifies separately from a verified P10-V05 value. The design called for adding a dedicated Task 4 script with the preceding success criterion. |
| **Consistent dependency direction (J-1)** | The old input description, "Task 1 plus Task 2 outputs," implied Task 2 had to run first. In the observed RAN2 environment, Task 4 finished through Phase-6 before Task 2. This revision makes Task 4 a separate branch that depends on Task 1. The dependency summary in §0.3 and the table in §3.0 express this design. |

---

### 3.5 Idempotent loading

| Layer | Mechanism | Effect |
| --- | --- | --- |
| **KG (Tasks 2 and 3)** | Cypher MERGE on a unique key | Update properties of an existing node or create the node. |
| **VDB (Task 4)** | Qdrant upsert by chunkId | Replace an existing point's vector and payload or create the point. |
| **Pipeline** | State file records task results by meeting. | Compare results on rerun. |

---

## Step-4 Execution control requirements

### 4.1 Execution control

| Mode | CLI | Behavior |
| --- | --- | --- |
| Single meeting | `python -m pipelines.meeting_pipeline RAN2#131bis` | Run Tasks 1–4 in order. |
| Single task | `python -m pipelines.meeting_pipeline RAN2#131bis --task 3` | Run only the selected task. |
| Automatic discovery | `python -m pipelines.meeting_pipeline --auto` | Apply D-1–D-5, then process eligible meetings in order. |
| Dry run | `python -m pipelines.meeting_pipeline RAN2#131bis --dry-run` | Preflight checks without data loading. |
| CQ validation only | `python -m pipelines.meeting_pipeline RAN2#131bis --validate-only` | Run only the CQs in §5.3. |

**Preflight checks**:

| ID | Check | On failure |
| --- | --- | --- |
| V-1 | Confirm Neo4j (7688) and Qdrant (6333) connectivity. | Refuse execution. |
| V-2 | Check that the meeting identifier is within meeting_range. | Refuse execution and show the valid range. |
| V-3 | In --task mode, check that prerequisite tasks are complete. | Refuse execution and identify the prerequisite. |
| V-4 | When Task 4 is included, compare the declared encoder dimension for the TDoc collection with the vector dimension of that collection in Qdrant. If the collection does not yet exist, log that and continue. | Refuse execution if no encoder is declared, the dimensions differ, or Qdrant is unreachable. |

The V-4 configuration query closes the response body for both successful and error responses.

> **Revised V-4 check**: V-4 compares the declared dimension for the TDoc collection with its actual vector dimension in the VDB. The previous check compared the embedding model version in state with the version in current configuration. The state version could not prove what produced the vectors. Because state was updated only after Task 4 succeeded, a mismatch could prevent every Task 4 run. Equal dimensions do not prove that two model versions are the same. Consistent model selection relies on Task 4 using the same encoder declaration.

---

### 4.2 Execution results

Operators can inspect the following to review pipeline results.

| Source | Location | What it shows |
| --- | --- | --- |
| Per-task metrics | Console output (`##METRICS##` marker) | Node and point counts and elapsed time |
| Pipeline log | pipeline.log in the Phase-10 log directory | Run history |
| Validation report | validation_report.json in the Phase-10 log directory | CQ results |
| State file | `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json` by default, or a state file beside an external configuration file | Processing history |

**Example metrics by task**:

| Task | Metrics |
| --- | --- |
| Task 1 | transformed_files (number of converted files) |
| Task 2 | total_nodes, total_relationships |
| Task 3 | agreements, conclusions, working_assumptions, tables |
| Task 4 | upserted_points, skipped_points, collection_total |

---

### 4.3 Error handling

| Situation | Handling |
| --- | --- |
| Task failure | Stop the pipeline. Record the failed task and cause, and skip subsequent tasks. Tasks 3 and 4 are logically independent in the design. |
| Network error | The original pipeline-level policy calls for no retry. Record the failure and notify the operator. |
| Embedding API error | Mark Task 4 failed and record any partial load. |
| Insufficient disk space | Fail Task 1 and provide guidance on source-file cleanup. |

---

## Step-5 Validation

### 5.1 Validation goals

Check the resulting KG and VDB state after the pipeline runs.

| Aspect | Details |
| --- | --- |
| Completeness | Does the KG contain all TDocs and resolutions for the selected meeting? |
| Integrity | Are nodes and points free of duplicates? |
| Linkability | Do the KG and VDB use the same tdocNumber keys? |
| Idempotency | Does a rerun leave the state unchanged? |

---

### 5.2 Success criteria

| Item | Criterion |
| --- | --- |
| Task 1 | Converted files > 0 |
| Task 2 | TDoc nodes for the selected meeting = parsed TDoc_List rows |
| Task 3 | Resolution nodes for the selected meeting > 0 |
| Task 4 | Points matching the selected meetingId > 0 |
| CQ | All CQs in §5.3 pass. See [P10-V06] for measurement status. |
| Idempotency | The KG node count and VDB point count are unchanged after a rerun. |
| End-to-end time | Varies with meeting size. See [P10-V07] for the RAN2#131bis measurements. |

---

### 5.3 Validation queries (CQs)

**KG validation**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-K1 | Confirm the Meeting node exists. | Exactly one node has canonicalMeetingNumber equal to the selected meeting. |
| CQ-K2 | Check the target meeting's TDoc count. | Number of TDoc nodes linked to Meeting equals Task 1 parsing successes. |
| CQ-K2a | Confirm other Phase-1 nodes for the selected meeting. | Company, Contact, WorkItem, AgendaItem, Release, Spec, and WorkingGroup nodes are loaded. |
| CQ-K3 | Count resolutions for the selected meeting. | Resolution nodes linked to the Meeting node > 0. See [P10-V04]. |
| CQ-K4 | Check TDoc-to-Meeting relationship integrity. | All TDoc nodes for the meeting have a presentedAt relationship. |
| CQ-K5 | Check duplicate TDocs. | At most one TDoc node per tdocNumber. |
| CQ-K6 | Check duplicate resolutions. | At most one Resolution node per resolutionId. |

**VDB validation**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-V1 | Count points for the selected meeting. | The VDB's `meetingId` is copied from the parsed output directory name and can retain the event marker. Filtering on the KG's normalized `canonicalMeetingNumber` would miss all those points and misreport them as not loaded. Resolve actual names from the parsed output tree with `phase-10/validation/post_validate._vdb_meeting_names`. The resulting point count is > 0. |
| CQ-V2 | Validate required metadata. | Every selected point has tdocNumber and meetingId values that are strings with at least one non-whitespace character. |
| CQ-V3 | Compare KG and VDB keys and account for missing points. | Compare both directions. VDB-only tdocNumber count must be 0. Classify each KG-only document by a measurable cause: not submitted, not converted, outside the parser's scope, copy of another document, unreadable, or empty body. FAIL if any KG-only document remains unexplained or the corpus tree needed for classification is absent. Counts need not be equal. A document not submitted, outside the parser's scope, or copied from another document cannot be expected in the VDB. |
| CQ-V4 | Check duplicate points. | At most one point per chunkId. |

> The original design excludes CQ-K3a and CQ-K3b because RAN2 Phase-2 does not define Summary, SessionNotes, Figure, or Chart. See the KG and VDB validation tables above, and the implementation review below for current behavior.

Post-validation closes both KG and VDB clients. If a query or cleanup fails or is interrupted, it still attempts
to close each client. Client references are reset before closing attempts.
Classifying a KG-only record as having an empty body requires reading a valid chunk list and text body.
Malformed parser output is recorded as an unresolved reason.

---

### 5.4 Verify idempotency

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Run a new meeting for the first time (A-1). | Meet the §5.2 success criteria. Record KG node and VDB point counts. |
| 2 | Rerun the same meeting (A-2). | The pipeline completes successfully. |
| 3 | Compare the new KG node count. | Same as Step 1. |
| 4 | Compare the new VDB point count. | Same as Step 1. |
| 5 | Repeat all §5.3 CQs. | Same results as Step 1. |

---

### 5.5 Test recovery after partial failure

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Reproduce a Task 3 failure. | The pipeline stops at Task 3 and records the failure. |
| 2 | Run Task 4 separately. | Task 4 succeeds. Task 3 state stays unchanged. |
| 3 | Rerun Task 3 separately. | Task 3 succeeds. CQ-K3 passes. |
| 4 | Run all §5.3 CQs. | All CQs pass. |

---

### 5.6 Edge cases

| Case | Situation | Expected behavior |
| --- | --- | --- |
| E-1 | A meeting identifier is outside the configured range. | V-2 refuses the run. |
| E-2 | Some TDoc files cannot be accessed during Task 1. | Skip the affected TDocs and continue processing the rest. |
| E-3 | Automatic discovery finds no unprocessed meetings. | Report no targets and exit normally. |
| E-4 | Actual TDoc collection dimension differs from the declared encoder dimension. | V-4 refuses the run. |
| E-5 | A standalone Task 3 run is attempted before Task 2 finishes. | V-3 refuses the run. |
| E-6 | A dry run finishes. | The KG and VDB state is unchanged. |
| E-7 | Automatic discovery finds multiple unprocessed meetings. | Process them from oldest to newest. |

---

## Appendix A: Baseline measurements

> **Historical measurements (P10-V05 and P10-V06 were not measured)** for RAN2#131bis. The audit revised the descriptions of P10-V05 to P10-V07 for Task 4 and CQ status.

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| P10-V01 | Completed meeting count | 57 (56 existing and 1 incremental) | Added RAN2#131bis. |
| P10-V02 | Files converted by Task 1 | 1,154 | Already converted during Phase-0, so conversion was skipped. |
| P10-V03 | Task 2 TDoc nodes | 1,142 | CQ-K2 check |
| P10-V04 | Task 3 resolutions | 53 (including 3 Table nodes) | CQ-K3 check |
| P10-V05 | Task 4 VDB points | N/A (not measured) | **Task 4 failed on an incorrect path** (`FileNotFoundError: scripts/phase-6/RAN2/tdoc-parser`). The old layout lacked a separate RAN2 Phase-6 TDoc parser directory. The directory was added at `scripts/tsg/RAN/formal/RAN2/phase-6/tdoc-parser/`, and `meeting_pipeline.py:557` was changed to use `scripts/tsg/RAN/formal/{wg}/phase-6/tdoc-parser`. The recorded results predate a `--task 4` rerun with Neo4j (7688) and Qdrant (6333) restored. Both `update_history.json` entries say `status: partial`. |
| P10-V06 | CQ pass rate | N/A (not measured) | The Task 4 failure prevented post-validation. Both `update_history.json` entries say `cq_result: "N/A"`. An older claim of "12/13 PASS, CQ-V3 FAIL (two tdocNumber values had trailing spaces)" was written without executing CQs and is not evidence. A measured result requires restoring infrastructure, rerunning Task 4, and checking Qdrant. |
| P10-V07 | End-to-end time | Run 1: 46 s (Task 1 only). Run 2: 132 s (Tasks 1–3 and a Task 4 failure). | Task 1 took the skip path because Phase-0 had completed. Task 2 took about 65 s and Task 3 about 10 s. Task 4 failed, so its successful duration and a complete end-to-end result remain unmeasured. |


## Implementation review and differences from the baseline

The original design and Appendix validation notes are preserved. This historical implementation review did not run the production pipeline. At the time, the state file contained 56 completion entries and 9 detailed states. All 26 run history entries showed CQ as N/A. Per-meeting logs were unavailable. A Qdrant GET at the time reported 1,138,334 points and a vector dimension of 1024.

Sections 3.0 and 3.4 name only Task 1 as a Task 4 prerequisite, but the implementation requires Tasks 1 and 2. The §3.0 description of independent execution differs from the stop-on-Task-3-failure procedure in §5.5. The historical skipped load in §3.4 differs from the current implementation, which parses, enriches, rechunks, and loads the meeting. The current validator runs CQ-K3a and CQ-K3b and accepts a count of zero when a result row is present. An absent result row fails. CQ-K2 checks for at least one TDoc for the selected meeting rather than matching the parsed row count. Full completion is recorded only after Tasks 1–4 and the CQs pass.

The fixes covered atomic replacement of state and history, preserving files during previews, subprocess error output, path checks, Report/Reports handling and listing discovery, preparing parent directories before copying inputs, refreshing the list cache on content changes, preserving shared inodes, PPT success criteria, READ transactions, and response errors. Using temporary materials and fake clients, 39 regression tests and two listing discovery tests passed. The shared vector-space checks passed 120/120. These tests did not run actual downloads, conversion, KG or VDB loads, or live CQs.


## Completion and retries

Scenarios A and C run Tasks 1–4 and then the CQs. The pipeline records meeting completion when at least one CQ result exists, all results pass, the validation result is saved, and the validator has closed. A failed CQ or error records the run as `partial` and exits with code 1. Existing task completion records are preserved and the meeting stays eligible for the next automatic discovery run.

An FTP listing error exits with code 1, distinct from a successful empty listing. Reprocessing a completed meeting clears its old completion marker and updates its detailed state. Fourteen shared synthetic regression tests cover RAN1–5 (`scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py`). CQ queries and individual pass criteria are unchanged.
