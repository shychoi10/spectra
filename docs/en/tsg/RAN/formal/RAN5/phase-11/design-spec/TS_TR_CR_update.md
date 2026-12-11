# Phase 11: TS, TR, and CR Updates

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN5/phase-11/design-spec/TS_TR_CR_update.md)

This design connects new editions of TS and TR documents and CR collection to updates in the KG and VDB. It preserves the initial requirements and historical observations. See the [Phase 11 run guide](../README.md) for current commands, preflight checks, and completion criteria. The CQ tables below define validation goals. The run guide and Step 5 describe which cases are actually recorded as PASS, FAIL, or SKIP.

## Step 0. Background

### 0.1 Problem Definition

| Phase | Purpose | Limitation |
| --- | --- | --- |
| Phase 0 | Collect TS, CR, and TR files (FTP/Portal) | Manually triggered, one-time collection |
| Phase 3 | Load TS document structure into the KG | Manually triggered. A TS version change required a full rebuild. |
| Phase 4 | Load CR text and structure into the KG | Manually triggered. Requires Phase 1 CR nodes. |
| Phase 5 | Load TR metadata and impact relationships into the KG | Manually triggered by the operator. TRImpact inputs and evidence follow §3.8 and the shared contract. |
| Phase 7 | Load TS section text into the vector database | Manually triggered after Phase 3 |
| Phase 8 | Load CR change text into the vector database | Manually triggered after Phase 4 |
| Phase 9 | Load TR section text into the vector database | Manually triggered after Phase 5 |
| **Phase 11** | **Coordinate those seven phases in three separate collection and loading pipelines** | — |

> Phase 11 coordinates **collection and loading into the knowledge graph and vector database** using separate pipelines for TS, CR, and TR. It shares configuration management and idempotent loading with Phase 10 (the meeting pipeline). Different triggers, units of work, and dependencies warrant a separate specification.
>

> A TS version update, approval of a new CR, and publication of a new TR are independent events. Before Phase 11, the project relied on files collected once in Phase 0. Operators ran each phase script manually, tracked dependencies between phases (TS → CR and TS → TR), and managed settings scattered across scripts.
>

### 0.2 Problems addressed

| Before Phase 11 | How Phase 11 handles it |
| --- | --- |
| Depends on one-time Phase 0 collection | Automatic collection for each pipeline (scan FTP and download) |
| TS, CR, and TR updates require manually running scripts from seven phases | Three separate pipelines, each automating collection, KG loading, and vector loading |
| Operators manually manage dependencies | Declare pipeline dependencies and validate prerequisites |
| Settings scattered across scripts | Extend and reuse Phase 10 configuration management |
| A TS change requires a full rebuild | Rebuild only the changed TSs |
| Unclear criteria for incremental CR and TR updates | Define an incremental strategy for each pipeline |

### 0.3 Architecture

Phase 11 defines three independent pipelines. Each has a collection task, a KG task, and a vector database task.

```mermaid
flowchart LR
  TS0["TS-0 Collect"] --> TS1["TS-1 Update KG"] --> TS2["TS-2 Update VDB"]
  CR0["CR-0 Collect"] --> CR1["CR-1 Update KG"] --> CR2["CR-2 Update VDB"]
  TR0["TR-0 Collect"] --> TR1["TR-1 Update KG"] --> TR2["TR-2 Update VDB"]
```

> Each pipeline has a separate entry point and checks its dependencies (§0.4).
>

### 0.4 Pipeline dependencies

```mermaid
flowchart LR
  M2["Phase 10 Task 2: Meeting KG"] -. "Design prerequisite" .-> CR["CR-1"]
  TS["TS-1: Section KG"] -. "Referenced sections" .-> CR
  TS -. "Referenced sections" .-> TR["TR-1"]
```

The diagram shows data dependencies. The current V-4 checks for one TS-1 run record and a Phase 10 processed-meeting record for the CR. The operator checks the input scope and state to confirm that all referenced TSs are current and that Task 2 completed for the meeting (§4.1).

| Pipeline | Prerequisites | Reason |
| --- | --- | --- |
| TS | Phase 1 Spec nodes exist (created by Phase 10 or the initial build). | TS-1 needs a Spec node to create the hasSection relationship from Spec to Section. |
| CR | Phase 10 Task 2 is complete for the meeting and its CR TDoc nodes exist. Task TS-1 is complete and Section nodes exist. | CR-1 requires Section nodes for modifiesSection relationships. Phase 10 Task 2 creates CR TDoc nodes. CR-1 does not need TS-2 (vector database). Completing TS-1 suffices. |
| TR | Task TS-1 is complete and Section nodes exist. | TR-1 needs Section nodes to create impactsSection relationships. It does not need TS-2 (vector database). |

> The CR pipeline has the most prerequisites: Phase 10 (meeting) and TS-1. For a new meeting, run Phase 10, then the TS pipeline, then the CR pipeline. The TR pipeline needs only TS-1 beforehand.
>

### 0.5 Relationship with Phase 10

| Item | Phase 10 | Phase 11 |
| --- | --- | --- |
| Pipelines | One (meeting) | Three (TS, CR, and TR) |
| Tasks | Four | Nine (three per pipeline: collection, KG, and vector database) |
| Collection | Task 1 (FTP download and conversion) | TS-0 (FTP), CR-0 (Portal and FTP), and TR-0 (FTP), reusing Phase 0 collection patterns |
| Trigger | A new meeting concludes. | TS: a new release is published. CR: Phase 10 completes. TR: a new TR is published. |
| Unit of work | One meeting | TS: one document or all. CR: the CRs for one meeting. TR: one document or all. |
| Configuration management | Defined here | Extended and reused |
| Idempotent loading | Defined here | Reused |
| Task terminology | Defined here | Reused, with prefixes for pipelines: TS-0, CR-1, TR-2, and so on |

### 0.6 Prerequisites

> Prepare the inputs, Neo4j, Qdrant, and local encoder required by the chosen pipeline and task. TS, CR, and TR use their respective KG pipelines in Phases 3, 4, and 5 and VDB pipelines in Phases 7, 8, and 9. Build the baseline through the initial setup, then apply changes with Phase 11. The run guide lists each task's prerequisites and the checks actually performed.

---

### 0.7 Terminology

**Terms already defined in Phases 1–9**

| Term | Definition | Reference |
| --- | --- | --- |
| **TS** | Technical Specification, an official 3GPP specification | Phase 3 Spec class |
| **Section** | Unit of hierarchy within a TS | Phase 3 Section class |
| **sectionId** | Unique Section identifier. The original form was `{specNumber}-{sectionNumber}`. The release-aware KG form is `{specNumber}-{Rel-NN}-{sectionNumber}` | Phase 3 Section.sectionId |
| **CR** | Change Request, a document proposing a change to a TS | Phase 1 Tdoc.type = "CR" |
| **CRPack** | Document grouping CRs for one work item for TSG-RAN approval | Phase 4 CRPack class |
| **TR** | Technical Report, a 3GPP study report | Phase 5 TechnicalReport class |
| **trNumber** | Unique TR identifier | Phase 5 TechnicalReport.trNumber |
| **TRImpact** | Assertion that a TR affects a TS, with a record of the evidence adjudication | Phase 5 TRImpact class |
| **Task** | Unit of pipeline execution that can run on its own, defined in Phase 10 | Phase 10 §0.7 |
| **Idempotent loading** | Requirement to update the same identifiers when inputs, parser, chunking, model, and configuration are unchanged (defined in Phase 10) | Phase 10 §3.5 |

**Terms introduced in Phase 11**

| Term | Definition | Example |
| --- | --- | --- |
| **TS pipeline** | Collects inputs and updates the KG and VDB when a TS changes. Includes Tasks TS-0, TS-1, and TS-2 | Update the version of TS 38.508-1 |
| **CR pipeline** | Collects inputs and updates the KG and VDB when a new CR is approved. Includes Tasks CR-0, CR-1, and CR-2 | Process the RAN5#112 CR pack |
| **TR pipeline** | Collects inputs and updates the KG and VDB when a TR is published or changed. Includes Tasks TR-0, TR-1, and TR-2 | Add TR 38.903 |
| **Change detection** | Automatically detects TS and TR version changes on the 3GPP FTP site or Portal. | Detect a change from j10 to j20. |
| **TRImpact CSV** | TR-1 input containing assertions about TR effects on TSs. Initially maintained by hand. Current criteria for validating evidence and promoting relationships follow the [TR source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md) | `tr_impact_mapping.csv` |
| **3GPP FTP** | Official 3GPP FTP archive hosting TS and TR ZIP files. TLS certificate verification is enabled (§2.1). | `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| **3GPP Portal** | Official 3GPP web portal used to look up CR metadata | `https://portal.3gpp.org/ChangeRequests.aspx` |

---

### 0.8 Overview

| Item | Details |
| --- | --- |
| Main goal | Incrementally collect TS, CR, and TR changes and update the KG and vector database in three independent pipelines. |
| Intended users | Pipeline operators, including data engineers and standards staff |
| Existing components | Neo4j (Phase 1–5 KG), Qdrant (Phase 6–9 vector database), and Phase 0 collection scripts |
| New pipelines | TS (TS-0–2), CR (CR-0–2), and TR (TR-0–2) |
| Relationship with Phase 10 | Extends and reuses configuration management and idempotent loading patterns. |

---

### 0.9 Design steps

| Step | Name | Main question | Outcome |
| --- | --- | --- | --- |
| Step 0 | Background | Why is this needed? | Problem, architecture, pipeline dependencies, and terminology |
| Step 1 | Goals and scope | Who runs each pipeline and when? | Operating goals, triggers, scenarios, and scope |
| Step 2 | Configuration management | How does this extend Phase 10? | Additional settings and change detection by pipeline |
| Step-3 | Task details | What are the inputs, outputs, and failure responses for each task? | Inputs, outputs, and failure handling for all nine tasks |
| Step 4 | Execution control requirements | How are pipelines controlled? | Execution control, result monitoring, and error handling |
| Step 5 | Validation | Is the post-run state correct? | Success criteria, CQs, and edge cases for each pipeline |

---

### 0.10 Out of scope

| Exclusion | Reason |
| --- | --- |
| Meeting pipeline | Phase 10 scope |
| Initial full build | Handled by Phases 0–9. Phase 11 handles incremental updates. |
| KG and vector database schema changes | Phase 3–9 design scope |
| Separate update of historical TS releases in the VDB | The automatic path updates the latest body layer and preserves other releases in the release-aware KG. Update the additive VDB layer manually through Phase 7 |
| Separate update of historical TR releases in the VDB | The automatic path updates the latest body layer. Update the additive release-aware layer manually through Phase 9 |
| TSs, CRs, and TRs outside RAN5 | Outside the scope, which covers only the 38.xxx series |
| Transition to source-grounded TRImpact | The [shared contract](../../../../../build/standards/tr_source_evidence_contract.md) covers current CSV claims and source evidence decisions. Separate TSG_RAN mappings from the denominator for the five WGs. |
| Performance optimization | After implementation |
| Pipeline execution code | Written during implementation |

---

## Step 1. Goals and scope

### 1.1 Operating goals

Phase 11 is for the same pipeline operators as Phase 10.

| # | Operating goal | How to check |
| --- | --- | --- |
| O-1 | Collect TS, CR, and TR changes and load them completely into the KG and vector database. | Check node and point counts per pipeline (Step 5 §5.2). |
| O-2 | Rerun only the failed task. | Run at task granularity (Step 4). |
| O-3 | Rerunning the same data leaves KG and vector database state unchanged. | Check idempotence (Step 5 §5.4). |
| O-4 | Report execution results quantitatively. | Report results per task (Step 4 §4.2). |
| O-5 | Automatically validate pipeline dependencies. | Check that prerequisites are complete before running (Step 4 §4.1). |

---

### 1.2 Operating scenarios by pipeline

### TS pipeline

| Item | Details |
| --- | --- |
| **Trigger** | 3GPP publishes a new release or updates an existing TS. Detect version changes in the FTP `archive/38_series/` folder. |
| **Processing unit** | One changed TS document or the full TS scope |
| **Frequency** | At release publication (once or twice a year) or when an individual TS changes |
| **Prerequisite** | Phase 1 Spec node exists. |

**Scenario TS-A. Update selected changed specifications**

| Item | Details |
| --- | --- |
| Scenario | FTP scan detects a version change for a specific TS (e.g., 38.508-1 j10→j20) |
| Input | List of TS numbers that changed (e.g., [38.508-1]) |
| Collection (TS-0) | Download the changed TS ZIP from FTP, extract it, and place the DOCX in the input path. |
| KG (TS-1) | Delete the corresponding TS Section nodes in the KG and reload them. |
| VDB (TS-2) | Load the new TS points first, then delete only older points missing from the new generation. |
| Incremental strategy | The graph deletes and reloads. The vector database loads the new generation before removing stale points. |

**Scenario TS-B. Rebuild all specifications**

| Item | Details |
| --- | --- |
| Situation | A new release updates all TSs, or an ontology schema change requires rebuilding. |
| Input | None (all TSs in scope) |
| Output | TS-0 collects all data. TS-1 and TS-2 rebuild the KG and vector database. |
| Note | Processes every TS in scope. Confirm the time and memory required for the inputs and run settings |

**Scenario TS-C. Rerun one task**

| Item | Details |
| --- | --- |
| Situation | Only TS-2 (vector loading) failed. |
| Input | List of TS numbers and the task to rerun (TS-2) |
| Prerequisite | TS-1 completed successfully. |

---

### CR pipeline

| Item | Details |
| --- | --- |
| **Trigger** | Phase 10 completes and CRs from the new meeting are ready. |
| **Unit of work** | All approved CRs from one meeting |
| **Frequency** | Immediately after Phase 10 completes (once or twice per quarter) |
| **Prerequisite** | Phase 10 Task 2 is complete (CR TDoc nodes exist) and TS-1 is complete (Section nodes exist). |

**Scenario CR-A. Process CRs from a new meeting**

| Item | Details |
| --- | --- |
| Scenario | Process the CRs for RAN5#112 after Phase 10 has processed the meeting |
| Input | Meeting identifier (e.g., RAN5#112) |
| Collection (CR-0) | Collect CR metadata for the meeting from the 3GPP Portal, download CR DOCX files via TSG FTP, then place them in the input path. |
| KG (CR-1) | Load CRPacks and extended CR properties. |
| VDB (CR-2) | Load CR chunks. |
| Sources | 3GPP Portal (`ChangeRequests.aspx`) and TSG FTP (`tsg_ran/TSG_RAN/`), reusing the Phase 0 Step 2 pattern. |

> CR DOCX files are stored **separately** from the TDoc DOCX files collected by Phase 10 Task 1. Phase 10 gets TDoc files from the FTP Docs/ folder. This pipeline discovers CR files through the 3GPP Portal. A CR can be the same document with a different source path.
>

> **CR collection coverage:** CRs cannot be collected once their older TSG files are removed from FTP. This is the same reason Phase 0 Step 2 had partial coverage for older releases. The collector skips unavailable CRs and logs them.
>

**Scenario CR-B. Rerun one task**

| Item | Details |
| --- | --- |
| Situation | Only CR-2 (vector loading) failed. |
| Input | Meeting identifier and the task to rerun (CR-2) |
| Prerequisite | CR-1 completed successfully. |

---

### TR pipeline

| Item | Details |
| --- | --- |
| **Trigger** | Publication of a new TR or an update to an existing TR’s status |
| **Unit of work** | One TR or all TRs in scope |
| **Frequency** | As TRs are published, without a fixed schedule |
| **Prerequisite** | TS-1 is complete. Section nodes are needed for impactsSection relationships. |

**Scenario TR-A. Add a new TR**

| Item | Details |
| --- | --- |
| Situation | 3GPP publishes a new TR. |
| Input | TR number (e.g., 38.920) |
| Collection (TR-0) | Download the TR ZIP from FTP, extract it, and place the DOCX in the input path. |
| KG (TR-1) | Load TechnicalReport and TRImpact nodes. |
| VDB (TR-2) | Load TR section chunks. |
| Prerequisite | TR metadata can be built without impact assertions. To add assertions, prepare the inputs and source evidence, then validate and load them under the shared contract (§3.8) |

**Scenario TR-B. Update an existing TR version**

| Item | Details |
| --- | --- |
| Situation | An existing TR changes status (Draft to Completed) or its text is updated. |
| Input | TR number (e.g., 38.903) |
| Collection (TR-0) | Download the updated TR ZIP from FTP and replace the DOCX. |
| KG (TR-1) | Update TR node properties. |
| VDB (TR-2) | Load the new TR points first, then delete only earlier points missing from the new generation. |
| Note | Keep the existing assertion records and revalidate evidence against the changed source bytes. Update the CSV and evidence records together if the adjudication or targets change |

**Scenario TR-C. Rebuild all TRs**

| Item | Details |
| --- | --- |
| Situation | Rebuild after an ontology schema change. |
| Input | None (all TRs and separate annex files; see Phase 9 §2.2) |
| Output | TR-0 collects all data. TR-1 and TR-2 rebuild the KG and vector database. |

**Scenario TR-D. Rerun one task**

| Item | Details |
| --- | --- |
| Situation | Only TR-2 (vector loading) failed. |
| Input | TR number and the task to rerun (TR-2) |
| Prerequisite | TR-1 completed successfully. |

---

### 1.3 Included and excluded work

**In scope**

| Item | Pipeline | Notes |
| --- | --- | --- |
| Collect TSs (FTP) | TS | TS-0 downloads FTP ZIP files and places extracted DOCX files. |
| Collect CRs (Portal and FTP) | CR | CR-0 collects metadata from the 3GPP Portal and downloads from TSG FTP. Skip a CR if the FTP file is missing, as in Phase 0 Step 2. |
| Collect TRs (FTP) | TR | TR-0 downloads FTP ZIP files and places extracted DOCX files. |
| Incrementally update TS structure in the KG | TS | Phase 3 KG increment |
| Incrementally update TS section text in the VDB | TS | Phase 7 vector increment |
| Incrementally update CR text and structure in the KG | CR | Phase 4 KG increment |
| Incrementally update CR change text in the VDB | CR | Phase 8 vector increment |
| Incrementally update TR metadata and impact relationships in the KG | TR | Phase 5 KG increment |
| Incrementally update TR section text in the VDB | TR | Phase 9 vector increment |
| Run one task within a pipeline | Shared | Supports Scenarios C and D. |
| Idempotent reruns | Shared | Reuses the Phase 10 pattern. |
| Detect TS and TR changes | TS and TR | Scan versions on FTP. |
| Validation mode | Shared | Reuses the Phase 10 pattern. |

**Out of scope**

| Item | Reason |
| --- | --- |
| Meeting pipeline | Phase 10 scope |
| Transition to source-grounded TRImpact | The [shared contract](../../../../../build/standards/tr_source_evidence_contract.md) covers current CSV claims and source evidence decisions. Separate TSG_RAN mappings from the denominator for the five WGs. |
| Automatic update of historical TS and TR releases in the VDB | The automatic path updates the latest body layer and preserves other releases in the TS KG. Update the additive VDB layers manually through Phases 7 and 9 (§0.10) |
| Concurrent pipelines | Adds complexity and may be added later. |

---

## Step 2. Configuration management

Phase 11 extends Phase 10’s configuration model (persistent settings, runtime parameters, and state). The same categories and structure from Phase 10 Step 2 §2.1–2.2 apply. This section lists only the additions for Phase 11.

---

### 2.1 Additional settings

Phase 11 shares the KG and vector database connections and 3GPP remote repository access settings defined for Phase 10. It adds the following settings.

| Item | Category | Value type | Frequency of change | Notes |
| --- | --- | --- | --- | --- |
| TS scope | Scope configuration | Configuration item | Rarely | See Phase 7 §2.1 for the target TS numbers |
| TS FTP root URL | Environment | Setting | Rarely | `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| TS DOCX input path | Environment | Setting | Rarely | TS DOCX input directory with a subdirectory per specification number |
| CR Portal URL | Environment | Setting | Rarely | `https://portal.3gpp.org/ChangeRequests.aspx` |
| CR TSG FTP URL | Environment | Setting | Rarely | `https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/` |
| CR DOCX input path | Environment configuration | Configuration item | Rarely | Operating environment's CR DOCX input directory |
| TR scope | Scope configuration | Configuration item | When a TR is added | Target TR numbers maintained by the operator |
| TR FTP root URL | Environment | Setting | Rarely | Same as TS: `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| TR DOCX input path | Environment | Setting | Rarely | TR DOCX input directory with a subdirectory per TR number |
| TRImpact CSV path | Environment | Setting | Rarely | tr_impact_mapping.csv in the TR input directory |

> **TS and TR share an FTP root** (`archive/38_series/`). Only the subfolder identified by specNumber or trNumber differs, as in `38_series/38.508-1/` and `38_series/38.903/`.
>

> **TLS settings for the 3GPP FTP archive**: The current configuration loader and FTP scanner apply `require_tls_verification` from the [shared TLS policy](../../../../../../../../scripts/common/common/tls_policy.py) and use `verify_ssl=True`. Specify the corporate CA with `REQUESTS_CA_BUNDLE` or `CURL_CA_BUNDLE`.
>

---

### 2.2 Additional execution parameters

| Item | Pipeline | When set | Notes |
| --- | --- | --- | --- |
| Target TS number list | TS | Each run | Select the changed TSs only. Omit the list to use the full target scope |
| Target meeting identifier | CR | Each run | Same format as Phase 10. Process the CRs for that meeting. |
| List of target TR numbers | TR | Each run | Select only changed or new TRs. If omitted, use all in scope. |
| Task ID to rerun | Shared | When applicable | One of TS-0–2, CR-0–2, or TR-0–2 |
| Mode | Shared | When applicable | Manual selection (default), automatic detection, or validation |

---

### 2.3 Additional state

Each pipeline records its own state independently.

| Category | Pipeline | Description | Example |
| --- | --- | --- | --- |
| **Processing history** | TS | Last processed version and timestamp for each TS | 38.508-1: j10 (`YYYY-MM-DDThh:mm:ssZ`) |
| **Processing history** | CR | CR completion and timestamp per meeting | RAN5#112: complete (`YYYY-MM-DDThh:mm:ssZ`) |
| **Processing history** | TR | Last processed version and timestamp for each TR | 38.903: j00 (`YYYY-MM-DDThh:mm:ssZ`) |

> **Completion time.** Every history entry must record its completion time in ISO 8601. Change detection (§2.4) uses it to determine when processing last occurred, and the operator uses it to check freshness.
>

---

### 2.4 Change detection requirements

Each pipeline detects changes differently.

**TS pipeline: scan FTP versions**

| # | Requirement | Description |
| --- | --- | --- |
| D-TS-1 | Access the FTP directory. | List files at `https://www.3gpp.org/ftp/specs/archive/38_series/{specNumber}/`. Parse the HTML directory listing with BeautifulSoup and extract ZIP names from `<a>` links. |
| D-TS-2 | Parse version from filename | FTP filename pattern: `{specPrefix}-{version}.zip` (e.g., `38508-1-j20.zip`). Remove `.` from specNumber to obtain specPrefix (38.508-1 → 38508-1). Compare version strings alphabetically to find the latest (j20 > j10 > i00), then compare with the last processed version in state to detect a change |
| D-TS-3 | List changed TSs. | Generate the list of TS numbers with new versions and pass it to TS-0. |
| D-TS-4 | Download and place. | Download the changed TS ZIP, extract the DOCX to the TS input directory, and replace the previous DOCX with the new version. |

**CR pipeline: Phase 10 integration and Portal collection**

| # | Requirement | Description |
| --- | --- | --- |
| D-CR-1 | Check whether Phase 10 completed. | Read Phase 10 state to verify the selected meeting was processed. |
| D-CR-2 | Check whether TS-1 completed. | Use TS-1 state to verify that the Section nodes are current. |
| D-CR-3 | Collect from the Portal. | Collect CR metadata for the meeting from the 3GPP Portal (`ChangeRequests.aspx`) using the Phase 0 Step 2 collection pattern. |
| D-CR-4 | Download from TSG FTP. | Get the TSG TDoc URL from CR metadata, download the ZIP from TSG FTP (`tsg_ran/TSG_RAN/`), and extract the CR DOCX. Skip and log CRs whose FTP file is missing. |

> The default CR workflow is a manual run triggered by Phase 10 completion, not automatic detection through an FTP scan.
>

**TR pipeline: scan FTP and check the TRImpact CSV**

| # | Requirement | Description |
| --- | --- | --- |
| D-TR-1 | Access the FTP directory. | List files at `https://www.3gpp.org/ftp/specs/archive/38_series/{trNumber}/`. Use the same FTP root and parsing as TSs (D-TS-1). |
| D-TR-2 | Check the TRImpact CSV. | The TRImpact CSV is expected to include the impact analysis for a new TR. Report a warning when it is absent. |
| D-TR-3 | Parse version from filename | FTP filename pattern: `{trPrefix}-{version}.zip` (example placeholder: `-`). Uses the same parsing mechanism as TS (D-TS-2). Compare the version with the last processed version in state to detect a change |
| D-TR-4 | Detect new TRs | `--auto` looks up FTP versions for TR numbers in the local input directory. If that directory is empty, it uses TRs registered in state. An in-scope TR with no state entry is new. If the impact CSV lacks an entry, collection is followed by a warning and operator confirmation (§4.1) |
| D-TR-5 | Download and place. | Download the changed or new TR ZIP, extract the DOCX to the TR input directory, and replace the previous DOCX with the new version. |

---

## Step 3. Task definitions

### 3.0 Execution order

**TS pipeline:** Task TS-0 (collection), then TS-1 (KG), then TS-2 (VDB).
**CR pipeline:** Task CR-0 (collection), then CR-1 (KG), then CR-2 (VDB).
**TR pipeline:** Task TR-0 (collection), then TR-1 (KG), then TR-2 (VDB).

Each pipeline can run separately. See Step 0 §0.4 for dependencies.

> Task 0 (collection) can also run separately, so operators can collect files first and load the KG and vector database later.
>

---

### 3.1 Task TS-0. Collect TS data

| Item | Details |
| --- | --- |
| **Role** | Download the latest ZIP for each selected TS from 3GPP FTP. Extract the DOCX and place it in the input directory. Reuse the Phase 0 Step 3 collection pattern. |
| **Prerequisite** | FTP access (§2.4 D-TS-1) |

**Inputs**

| Item | Source |
| --- | --- |
| List of target TS numbers | Execution parameter (with --auto, the change detector generates the list) |
| TS FTP root URL | Configuration (`https://www.3gpp.org/ftp/specs/archive/38_series/`) |
| TS DOCX input path | Configuration (TS DOCX input directory with subdirectories by specification number) |

**Processing steps**

| Step | Description |
| --- | --- |
| 1. Scan FTP. | Parse the HTML listing for `{FTP root}/{specNumber}/` to obtain the ZIP file names. |
| 2. Find the latest version. | Extract versions from ZIP names and sort alphabetically (for example, j20 > j10). |
| 3. Detect changes. | Compare with the last processed version recorded in state. Skip an unchanged TS. |
| 4. Download | Download the ZIP with requests. The scope is small enough to proceed without aria2c. Apply TLS verification as described in §2.1 |
| 5. Extract and place. | Extract the DOCX from the ZIP into the input path, replacing the existing file. |

**Outputs**

| Item | Description |
| --- | --- |
| TS DOCX files | Latest DOCX versions in the input paths |
| Collection report | Successfully collected, skipped (unchanged), and failed TSs (FTP access errors and similar issues) |

**Failure handling**

| Failure | Handling |
| --- | --- |
| No FTP access | Stop the pipeline and report the connection error. |
| FTP folder missing for one TS | Skip that TS, report the skipped list, and continue with the rest. |
| ZIP download failure | Retry up to three times. Skip the TS if still unsuccessful. |
| ZIP extraction error | Skip the TS and report the cause. |

---

### 3.2 Task TS-1. Update TS structure in the KG

| Item | Details |
| --- | --- |
| **Role** | Read the release from the cover of the new TS DOCX. Synchronize its source release directory, rerun all Phase 3 release-aware parsing, delete old nodes for that (spec, release), load new-version nodes, and reconnect external edges. Deletion and reloading cover only that (spec, release), preserving other release variants. |
| **Prerequisites** | TS-0 placed the DOCX files, the Phase 1 Spec nodes exist, and the KG connection is configured. |

**Release detection and safeguards before loading**

| Safeguard | Description |
| --- | --- |
| Determine release | Prefer the "(Release N)" marker on the cover. If the marker is inline at the end of the title and cannot be detected, use the major version from that cover. For published specs, the major version is the release number |
| No identifiable version | Skip conservatively if the cover has no recognizable version, since a downgrade check is then impossible. |
| Draft check | Major versions below 15 are in the unpublished draft numbering system (0.x/1.x/2.x). Skip them because the release-aware corpus uses published versions. |
| Downgrade check | Input is stale if `source` already has a newer version in the same release directory, for example, because TS-0 was not run. Skip rather than overwrite with an older version, and tell the operator to rerun TS-0. |
| Remove older versions | During synchronization, remove older .docx, .doc, and ZIP files with a different stem from the new version in the `source` release directory. Also remove the converted `.docx` with the same stem in the paired `derived` directory for each removed `.doc`. The parser reads both `source` and `derived`, so old conversions would mix old and new content within one release |

**Inputs**

| Item | Source |
| --- | --- |
| List of target TS numbers | Successful results from TS-0 or an execution parameter |
| TS DOCX files | Configured TS DOCX input directory, with subdirectories by specification number |
| KG connection | Configuration |

**Output specification**

| Item | Description |
| --- | --- |
| Section nodes | All sections in the target (spec, release). Delete only existing sections joined to that Spec variant (`specNumber` + `specRelease`) through `belongsToSpec`, then create the sections parsed from the new version. Preserve all other release variants. Key: `sectionId` (`{specNumber}-{Rel-NN}-{sectionNumber}`). |
| Section hierarchy | `hasSection` (Spec to top-level Section), `hasSubSection`/`parentSection` (parent and child), and `belongsToSpec` (Section to Spec) |
| Cross-references | `referencesSection`/`referencedBySection` between sections |
| TSTable nodes | Tables in the target TS. Delete existing TSTable nodes and recreate them. Identity: `tableId` (`{specNumber}-T{tableNumber}`) |
| TSTable to Section relationship | `tableInSection`/`containsTable` |
| TSFigure nodes | Figures in the target TS. Delete existing TSFigure nodes and recreate them. Identity: `figureId` (`{specNumber}-F{figureNumber}`) |
| TSFigure to Section relationship | `figureInSection`/`containsFigure` |

> **Why the KG uses delete then reload**: A TS update can add, remove, or renumber sections. MERGE (create or update) would leave nodes that exist only in the old edition. Deleting and reloading the (spec, release) scope removes obsolete nodes and preserves other release variants. The VDB (TS-2) also removes obsolete points, but writes new points first and then removes old points absent from the new generation.
>
>
> **Execution order**: (1) Determine the release, run guards, sync `source`, and capture external relationships for all targets. (2) Reparse the full Phase 3 release-aware corpus in a subprocess and confirm release-keyed parse output for the updated specifications. (3) After that check succeeds, delete the corresponding (spec, release) scopes from the KG. (4) Load. (5) Reconnect external relationships. Existing KG nodes survive a failed or interrupted reparse, but target nodes may briefly be absent during the delete-and-load interval. Reparsing only the updated specification would leave referencesSection links from other specs resolved against the old section set, including sections that no longer exist.
>
> **Failure handling per TS**: Release detection, guards, and relationship capture are independent for each TS. Failure for one TS does not stop the others. The list of failed TSs lets the operator rerun only those targets.
>
> **CR and TR relationships (capture and reconnect).** Deleting a TS Section also detaches external, nonstructural edges such as `modifiesSection` (Phase 4 CR to Section), `impactsSection` (Phase 5 TRImpact to Section), `hasComponentSection`, `definedInSection`, and email Phase 3 `ANCHORS` (EmailMessage to Section). Rerunning CR and TR pipelines does not restore them because Phase 4 JSON-LD uses legacy sectionIds. TS-1 therefore persists a capture before deletion, then reconnects edges to the same sectionNumber in the newly loaded (spec, release), adapting the approach from migrate_to_release_aware.py. Edges to removed or renumbered sections are dropped and their former section numbers are reported. Write the capture to `ts1-edge-capture/{spec}_{release}.pending.json` immediately before deletion and remove it after reconnection. A later run merges a pending capture left by a failure and reconnects its edges. It counts edges with missing or relabeled source nodes without reconnecting them. If the pending file is unreadable, mark the spec as failed and do not delete it. An email message may have parallel `ANCHORS` edges to a section. Reconnect each edge independently using the email loader’s MERGE keys (`context_chunk_id` and `entity_URI`).
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| No KG connection | Stop the pipeline and report the connection error. |
| Cannot delete existing KG nodes | Stop that TS due to the risk of partial deletion. Record the failure and continue with remaining TSs. |
| TS DOCX missing | Skip that TS before deletion and report the skipped list. |
| TS DOCX parsing error | Skip that TS before deletion and report the cause. |
| KG load fails during loading after deletion | Record TS-1 as failed. Restore nodes and relationships for all (spec, release) scopes deleted in this run from their pre-deletion snapshots in one restoration. Record `kg_restored_scopes` and any `kg_absent_scopes` that failed to restore. Use the pending capture to reconnect external relationships on the next run |

---

### 3.3 Task TS-2. Update TS vector search

| Item | Details |
| --- | --- |
| **Role** | Chunk and embed text from target TS sections and load it into the vector database. Load the new points first, then delete earlier points missing from the new generation. |
| **Prerequisites** | TS-1 succeeded and the vector database connection is configured. |

**Inputs**

| Item | Source |
| --- | --- |
| List of target TS numbers | Same as TS-1 |
| TS DOCX files | Same input path as TS-1 |
| Vector database connection | Configuration |
| KG connection | Configuration (required for Section metadata) |

**Output specification**

| Item | Description |
| --- | --- |
| Vector database points | Embedding vectors for each TS section and metadata such as sectionId and specNumber. See Phase 7 §3.3 for the schema. Qdrant collection: `WG TS Section VDB`. |

> **Incremental VDB strategy**: A TS version update can add, remove, or renumber many sections. Load new points for each changed TS first. Point IDs are deterministic functions of chunkId, so the same chunk is overwritten. Then remove old points using the `specNumber` metadata filter, `must_not releaseAware`, and a `must_not` filter for new-generation IDs. Successful cleanup removes points missing from the new generation in the target legacy scope. Any failed embedding prevents all writes and preserves the existing points. The must_not filter protects additive release-aware points for historical divergent sections (`releaseAware=true`) because they are outside TS-2's update scope. To refresh that layer, manually rerun the Phase 7 parser that groups releases and the release point loader, using idempotent upserts based on chunkId.
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| No vector database connection | Stop the pipeline and report the connection error. |
| Cleanup of remaining old points fails | Mark that TS as failed. New and older points coexist until a rerun cleans them up. Continue with other TSs. |
| Embedding generation fails | Prepare all embeddings for the target document before upserting. If embedding fails or the number of responses differs, mark the document failed and preserve existing points |
| Embedding or load fails before cleanup | Do not delete old points. A load may already have overwritten some points, mixing old and new generations. Record the failed TS, continue with the others, and report failed TSs at the end |

> **TS-specific failure handling**: Confirm parsing and embedding for each TS before upserting its new points and cleaning up the remaining legacy points. If one TS fails, continue with the others. A failed upsert can leave some new points, so rerun the failed target.
>

---

### 3.4 Task CR-0. Collect CR data

| Item | Details |
| --- | --- |
| **Role** | Collect CR metadata for the target meeting from the 3GPP Portal, download CR DOCX files from TSG FTP, and place them in the input path. Reuse the Phase 0 Step 2 collection pattern. |
| **Prerequisites** | Phase 10 processed the target meeting, and the Portal and FTP archive are accessible. |

**Inputs**

| Item | Source |
| --- | --- |
| Target meeting identifier | Execution parameter |
| CR Portal URL | Configuration |
| CR TSG FTP URL | Configuration |
| CR DOCX input path | Configuration item (CR DOCX input directory for the operating environment) |

**Processing steps**

| Step | Description |
| --- | --- |
| 1. Collect from the Portal. | Collect CR metadata for the target meeting from the 3GPP Portal and append new records to cr_list.csv. |
| 2. Extract download URLs. | Extract the TSG TDoc URLs from the metadata. |
| 3. Download TSG ZIPs. | Download TSG ZIPs from FTP, skipping files already collected. |
| 4. Extract and place. | Extract CR DOCX files and place them in the input path. |

**Outputs**

| Item | Description |
| --- | --- |
| CR DOCX files | CR documents in the input path |
| Collection report | Number of successful CRs, skipped CRs (missing on FTP), and failures |

**Failure handling**

| Failure | Handling |
| --- | --- |
| Portal inaccessible | Stop the pipeline and report the Portal connection error. |
| TSG FTP inaccessible | Stop the pipeline and report the FTP connection error. |
| A TSG ZIP is missing (removed from FTP) | Skip that CR, report skipped entries, and continue with remaining CRs. |
| ZIP extraction error | Skip the CR and report the cause. |

> **CR collection coverage.** An older CR is unavailable if its TSG file was removed from FTP. The same constraint applies in Phase 0 Step 2. Skip and log unavailable CRs.
>

---

### 3.5 Task CR-1. Update CR text in the KG

| Item | Details |
| --- | --- |
| **Role** | Parse CR DOCX files from the selected meeting and load Phase 4 classes or extended properties incrementally (CRPack and CR). Create CR form header properties (reasonForChange, summaryOfChange, clausesAffected, and others) and modifiesSection relationships. |
| **Prerequisites** | CR-0 placed the files, Phase 10 Task 2 created CR TDoc nodes, TS-1 created Section nodes, and the KG connection is configured. |

**Inputs**

| Item | Source |
| --- | --- |
| Target meeting identifier | Execution parameter |
| CR DOCX files | CR-0 outputs (in the configured CR DOCX input path) |
| KG connection | Configuration |

**Output specification**

| Item | Description |
| --- | --- |
| CRPack nodes | Group CRs by cover sheet. Update existing nodes idempotently. Key: `crPackId` (`RP-XXXXXX` format). |
| Extended CR properties | Add Phase 4 properties such as `reasonForChange`, `summaryOfChange`, `consequencesIfNotApproved`, `clausesAffected`, and `category` to Phase 1 CR TDoc nodes. |
| modifiesSection relationships | CR to Section. Parse `clausesAffected` and link to the Section node (`sectionId`). |
| affectsCoreSpec, affectsTestSpec, and affectsOMSpec relationships | CR to Spec. Parse “Other specs affected” in the CR form. Create a target Spec dynamically if Phase 1 does not have it (see Phase 4 §8). |
| CRPack to CR relationships | CRs included in the CRPack (`hasCR`/`belongsToCRPack`) |

**Failure handling**

| Failure | Handling |
| --- | --- |
| No KG connection | Stop the pipeline and report the connection error. |
| Phase 10 incomplete (no CR TDoc nodes) | Refuse to run and direct the operator to finish Phase 10 first. |
| Section node missing (TS pipeline incomplete) | Skip the modifiesSection relationship, report a warning, and continue loading the rest. |
| CR DOCX missing | Skip that CR and report the skipped list. |
| CR form parsing error | Skip that CR and report the cause. |
| Individual node load fails | Record the failed item, continue, and report failures at the end. |

---

### 3.6 Task CR-2. Update CR vector search

| Item | Details |
| --- | --- |
| **Role** | Chunk and embed CR DOCX files for the meeting and load them into the vector database. |
| **Prerequisites** | CR-1 succeeded and the vector database connection is configured. |

**Inputs**

| Item | Source |
| --- | --- |
| Target meeting identifier | Same as CR-1 |
| CR DOCX files | Same input path as CR-1 |
| Vector database connection | Configuration |
| KG connection | Configuration. Needed to enrich CR chunk metadata with category, workItem, sectionIds from clausesAffected, and other KG values before loading the points. |

**Output specification**

| Item | Description |
| --- | --- |
| Vector database points | Embedding vector and metadata for each CR chunk, including tdocNumber, category, workItem, and clausesAffected. See Phase 8 §3.3 for the schema. Qdrant collection: `WG CR Chunk VDB`. |

> **Incremental VDB strategy**: CR-2 uses chunkId-based upserts from the Phase 8 parser and Qdrant loader. The same IDs are updated. If a parser or chunking change alters the chunk set, compare old and new IDs and decide which scope to rebuild.
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| No vector database connection | Stop the pipeline and report the connection error. |
| Embedding generation fails | Check the Phase 8 loader's failure report and exit code, then rerun that scope |
| Individual point loading fails | Record the failed item, continue, and report failures at the end. |

---

### 3.7 Task TR-0. Collect TR data

| Item | Details |
| --- | --- |
| **Role** | Download the latest ZIP for each selected TR from 3GPP FTP. Extract the DOCX and place it in the input path. |
| **Prerequisite** | FTP access (§2.4 D-TR-1) |

**Inputs**

| Item | Source |
| --- | --- |
| List of target TR numbers | Execution parameter (with --auto, the change detector generates the list) |
| TR FTP root URL | Configuration (same as TS: `https://www.3gpp.org/ftp/specs/archive/38_series/`) |
| TR DOCX input path | Configuration (TR DOCX input directory with subdirectories by TR number) |

**Processing steps**

| Step | Description |
| --- | --- |
| 1. Scan FTP. | Parse the directory listing for `{FTP root}/{trNumber}/` to obtain the ZIP file names, as in TS-0. |
| 2. Find the latest version. | Extract versions from ZIP names and sort them alphabetically. |
| 3. Detect changed or new TRs. | Compare with state. Skip an unchanged TR. Tell the operator to update the TRImpact CSV for a new TR. |
| 4. Download. | Download the ZIP with requests. Follow §2.1 for TLS verification. |
| 5. Extract and place. | Extract the DOCX from the ZIP into the input path, replacing the existing file. |

**Outputs**

| Item | Description |
| --- | --- |
| TR DOCX files | Latest DOCX versions in the input path |
| Collection report | Successfully collected, skipped (unchanged), newly detected, and failed TRs |

**Failure handling**

| Failure | Handling |
| --- | --- |
| No FTP access | Stop the pipeline and report the connection error. |
| FTP folder missing for one TR | Skip that TR, report the skipped list, and continue with the rest. |
| ZIP download failure | Retry up to three times. Skip the TR if still unsuccessful. |
| ZIP extraction error | Skip the TR and report the cause. |
| New TR detected and TRImpact CSV not updated | Finish collection. Warn that TR `{trNumber}` is new and the TRImpact CSV must be updated before running TR-1. |

---

### 3.8 Task TR-1. Update TR metadata in the KG

| Item | Details |
| --- | --- |
| **Role** | Parse the target TR DOCX files and load TechnicalReport and TRImpact nodes from Phase 5 incrementally. Read TR-to-TS impact relationships from the TRImpact CSV and apply them to the KG. |
| **Prerequisites** | TR-0 placed the files, TS-1 created Section nodes required for impactsSection, and the KG connection is configured. |

**Inputs**

| Item | Source |
| --- | --- |
| List of target TR numbers | Successfully collected results from TR-0 or an execution parameter |
| TR DOCX files | Configured TR DOCX input directory, with subdirectories by TR number |
| TRImpact CSV | Configured path (tr_impact_mapping.csv in the TR input directory) |
| KG connection | Configuration |

> **TRImpact inputs and evidence adjudication**: The [TR-1 runner](../../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-11/tasks/tr_kg.py) updates metadata for the selected TRs and calls the Phase 5 loader that reads existing `tr_impacts.json`. The RAN5 path has no `02_generate_tr_jsonld.py` and loads parsed JSON directly. To reflect new CSV assertions in `tr_impacts.json`, use the Phase 5 parser's `load_impact_mapping`. The [shared source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md) preserves assertion IDs, adjudication, and evidence validation records and distinguishes substantiated causal targets from candidates. A build can contain only TR metadata. When the document version changes, verify impact evidence against the updated bytes. For the separate TSG_RAN adjudication path, follow the group's run guide.
>

**Output specification**

| Item | Description |
| --- | --- |
| TechnicalReport nodes | Target TRs. Update an existing node idempotently. Key: `trNumber`. |
| TechnicalReport properties | `trNumber`, `trVersion`, `trTitle`, `trStatus`, `scope`, `conclusions`, `targetRelease`, and others. See Phase 5 Step 5. |
| TRImpact nodes | TR-to-TS impact assertions and evidence status. Update existing nodes. Identity: `trImpactId` (`{trNumber}-{specNumber}[-S{section}]`) |
| TRImpact relationships | The RAN5 loader uses `HAS_TR_IMPACT` and `IMPACT_OF_TR` to link assertions and TRs. Links to TS targets distinguish verified causal relationships, candidate relationships, and NoChange according to the shared evidence contract |
| References between TRs | `referencesTR`/`referencedByTR` (TR to TR) |
| TR to WorkItem relationship | `relatedToWorkItem` (if present) |

**Failure handling**

| Failure | Handling |
| --- | --- |
| No KG connection | Stop the pipeline and report the connection error. |
| TR DOCX missing | Skip that TR and report the skipped list. |
| TR DOCX parsing error | Skip that TR and report the cause. |
| TRImpact CSV missing | Stop the pipeline and report the issue. |
| TR absent from TRImpact CSV | Report a warning. Create the TechnicalReport node without TRImpact relationships. |
| Section node missing for impactsSection | Warn and skip the impactsSection relationship. Continue loading the other data. |
| Individual node loading fails | Record the failed item, continue, and report failures at the end. |

---

### 3.9 Task TR-2. Update TR vector search

| Item | Details |
| --- | --- |
| **Role** | Chunk and embed section text from the target TR DOCXs and load it into the vector database. |
| **Prerequisites** | TR-1 succeeded and the vector database connection is configured. |

**Inputs**

| Item | Source |
| --- | --- |
| List of target TR numbers | Same as TR-1 |
| TR DOCX files | Same input path as TR-1 |
| Vector database connection | Configuration |

> TR-2 reads Phase 5 TR metadata from Neo4j and adds values such as `trVersion` and `trStatus` to chunks. Prepare the Neo4j connection as well. The RAN5 Phase 9 chunk section key is `sectionId`. Chunk creation uses the `(sections, parse_info)` tuple returned by `parse_tr_for_vectordb`.
>

**Output specification**

| Item | Description |
| --- | --- |
| VDB points | TR Section embeddings with trNumber, sectionId, and other metadata. See Phase 9 §3.3 for the metadata schema. Qdrant collection: `WG TR Section VDB` |

> **Incremental vector updates.** Load the new points for the changed TR first. Filter on `trNumber` and use `must_not releaseAware` and `must_not` for new-generation IDs to delete only old points missing from the new generation. If any embedding fails, write nothing. Iterate one TR at a time as in the Phase 9 parser.
>

> **Deterministic chunkIndex rules (audit H-8)**: Apply these rules so that rerunning TR-2 replacement (load, then cleanup) produces stable `chunkIndex` values.
>
> | Rule | Description |
> | --- | --- |
> | Section order | Use the document order returned by Phase 9 `parse_tr_for_vectordb`. |
> | chunkIndex within a section | For an initial estimate of 10,000 or more using `len(text)//4`, split with a target of 2,000 and overlap of 100. The final shared splitter enforces a limit of 6,500 with the actual encoder tokenizer. Each chunk records `chunkIndex` and `totalChunks`; a single chunk has 1 for both. |
> | Reproduction conditions | Compare chunk IDs and order with identical DOCX inputs, parser, chunking settings, and tokenizer. The 309 and 379 values in P9-V06 are historical; measure chunk counts after running with the current configuration. |
> | Large-section observation | P9-V11's 29,572 was observed before a historical split. Current output is subject to the shared 6,500 limit. |
> | Idempotency verification | S-TR-2 (completion criterion) verifies the same point count after a rerun (§5.4, E-9 scenario). Comparing the set of `chunkIndex` values is also recommended. |

**Failure handling**

| Failure | Handling |
| --- | --- |
| No vector database connection | Stop the pipeline and report the connection error. |
| Cleanup of remaining old points fails | Mark that TR as failed. New and older points coexist until a rerun cleans them up. Continue with the other TRs. |
| Embedding generation fails | Prepare all embeddings for the target document before upserting. If embedding fails or the number of responses differs, mark the document failed and preserve existing points |
| Embedding or load fails before cleanup | Do not delete old points. A load may already have overwritten some points, mixing old and new generations. Record the failed TR, continue with the others, and report failed TRs at the end |

> **TR-specific failure handling**: Prepare all embeddings, upsert the new points, and then remove remaining legacy points. Record a failed TR and continue with the others. Rerun the failed target to reconcile any points already updated during the upsert.
>

---

### 3.10 Idempotent loading

Reuse the two patterns defined in Phase 10 §3.5.

**KG loading (CR-1 and TR-1): create or update**

| Rule | Description |
| --- | --- |
| Node identity | CR-1: `crPackId` for CRPack (format `RP-XXXXXX`) and `tdocNumber` for extended CR properties. TR-1: `trNumber` for TechnicalReport and `trImpactId` for TRImpact. |
| Node exists | Update properties without creating a new node. |
| Node absent | Create the node. |
| Relationships | Do not create a duplicate relationship with the same direction, type, and key. |

**KG loading (TS-1): delete and reload**

| Rule | Description |
| --- | --- |
| Target scope | Identify Section, TSTable, and TSFigure nodes belonging to the target TS through `belongsToSpec` |
| Existing nodes | Confirm reparse output and captured external relationships, then delete Section, TSTable, and TSFigure nodes for the target (spec, release) |
| Load new nodes | Load nodes and relationships from the verified parse output, then reconnect the preserved external relationships |

> **Why TS-1 deletes and reloads instead of only using MERGE.** A TS update may add, remove, or renumber sections. MERGE would leave orphan nodes for sections present only in the older version. That problem does not apply to CRs or TRs: CRs are historical records and are kept, and TR sections are not nodes in the KG.
>

> **Automatic inverse relationships.** The KG loader creates both directions. CR-1: `modifiedByCR` for `modifiesSection` and `hasCR` for `belongsToCRPack`. TR-1: `impactOfTR` for `hasTRImpact`, `specImpactedBy` for `impactsSpec`, `sectionImpactedBy` for `impactsSection`, `hasRelatedTR` for `relatedToWorkItem`, and `referencedByTR` for `referencesTR`.
>

**Vector loading (TS-2, CR-2, and TR-2)**

| Rule | Description |
| --- | --- |
| Scope | TS-2 replaces only legacy points by filtering on `specNumber` with `must_not releaseAware`. Additive release-aware points are protected. CR-2 uses chunkId-based upsert as in Phase 10 Task 4. TR-2 replaces only legacy points by filtering on `trNumber` with `must_not releaseAware`. |
| Existing points | TS-2 and TR-2 load new points and then delete only earlier points missing from the new generation in scope. CR-2 updates an existing point with the same chunkId. |
| New points | TS-2 and TR-2 load new points before cleanup (the same chunk is overwritten because its point ID is deterministic). CR-2 creates a point if no matching ID exists. |

> **TS-2 and TR-2 replacement (load then cleanup) versus CR-2 upsert**: A version change can add, remove, or renumber TS or TR sections. Load new points first, then remove legacy points for the target document that are absent from the new generation. When cleanup succeeds, older points in that scope are removed. CR-2 uses chunkId-based upserts. When rebuilding after the set of chunks changes, verify which old IDs also require cleanup.
>

---

## Step 4. Execution control requirements

### 4.1 Execution control

Use the same three modes as Phase 10: manual selection (default), automatic detection, and validation.

**Preflight validation**

| # | Check | When it applies | On failure |
| --- | --- | --- | --- |
| V-1 | KG and vector database connectivity | Always | Refuse to run. |
| V-2 | Valid parameters (TS or TR number in scope and valid meeting identifier) | Always | Refuse to run and show the valid scope. |
| V-3 | Preceding task completed | Single-task run | Refuse to run and identify the unfinished task. |
| V-4 | Pipeline prerequisites | CR requires Phase 10 completion and a Task TS-1 **run history** entry. TR requires a Task TS-1 run history entry | **Refuse to run if Phase 10 is incomplete**. Also refuse when TS-1 has no run history (before its first run). If TS-1 has run but a particular Section is absent, CR-1 skips only that modifiesSection relationship, warns, and continues |
| V-5 | Vector space compatibility | If the run includes TS-2, CR-2, or TR-2. Compare the dimension of the encoder declared for the collection name with the actual dimension reported by the vector database. | Refuse if the declaration is missing, dimensions differ, or the vector database is inaccessible. If the collection does not yet exist, record that there is no comparison to make and pass. |
| V-6 | TRImpact CSV exists | Before running the TR pipeline | Stop the pipeline and report the CSV path. |
| V-7 | FTP or Portal connectivity | Collection tasks (TS-0, CR-0, or TR-0) | Refuse to run and report the connection issue. |

> V-4 is new to Phase 11. Phase 10 has no cross-pipeline dependencies, whereas Phase 11 has dependencies between three pipelines.
>

> **V-5 does not read run history**: The model name in state is updated after the VDB task completes. Using it as a preflight criterion could block the reload needed to correct a mismatch. V-5 compares the encoder dimensions declared for the collection with actual VDB dimensions. It cannot distinguish models with the same dimensions. For model selection, check the collection declaration used by the VDB task.
>

> **V-4 versus CR-1 handling of an absent `Section` node (audit J-11)**:
>
> The V-4 refusal and the CR-1 warning and continuation in §3.5 for an absent Section differ in timing and failure condition:
>
> | Check scope | When checked | Failure condition | Action |
> | --- | --- | --- | --- |
> | V-4 pipeline gate | **Immediately before entering** the CR pipeline | No Phase 10 state entry **or** zero TS-1 runs | Refuse to run the pipeline, so it never enters CR-1 |
> | Within CR-1, per relationship | When processing each CR's `clausesAffected` | A `sectionId` is absent from the KG (e.g., TS-1 ran but the section does not exist in that TS version) | Skip that `modifiesSection` relationship, warn, and continue loading |
>
> V-4 checks only whether TS-1 has run at least once. Some sections in a CR's `clausesAffected` can still be absent from the KG, for example when a CR cites a section of a TS outside the TS-1 scope. The individual relationship failure is reported as a warning, so the rest can be loaded. TS-1 state must record the last run time and list of processed TSs for these checks. V-4 checks only that the record exists.
>

> V-7 is a new check for the collection tasks.
>

> **Validation mode.** Follow Phase 10 §4.1. Report expected results without changing the KG or vector database. Collection tasks TS-0, CR-0, and TR-0 scan FTP or the Portal, without downloading files. Each of the three pipelines can run in validation mode independently.
>
**Details of `--auto` mode**

| Pipeline | Automatic detection |
| --- | --- |
| TS --auto | (1) Scan FTP for the latest versions of the target TSs. (2) Compare state to obtain the list of changed TSs. (3) Run TS-0 (download), TS-1 (KG), and TS-2 (VDB) in order. If there are no changes, report that and exit |
| CR --auto | (1) Check which meetings Phase 10 completed are not in Phase 11 CR state (§2.3). (2) For unprocessed meetings, run CR-0 (collection), CR-1 (KG), and CR-2 (VDB). Report “nothing to process” and exit if all were processed. |
| TR --auto | (1) Look up the latest FTP versions for TRs in local input. (2) Compare with state to list changed and new TRs. (3) If a TR is new, warn that the TRImpact CSV needs updating and wait for operator confirmation. (4) After confirmation, run TR-0 (download), TR-1 (KG), and TR-2 (VDB). If nothing changed, report that and exit |

---

### 4.2 Monitor results

After the pipeline finishes, check the following metrics and records.

**TS pipeline metrics**

| Task | Metric | Description |
| --- | --- | --- |
| TS-0 | TSs collected | Number downloaded from FTP |
| TS-0 | Unchanged TSs | Number skipped because FTP and state report the same version |
| TS-0 | TS collection failures | Number whose collection failed because of FTP access or other errors |
| TS-1 | TSs processed | Number processed in this run |
| TS-1 | KG Sections removed | Number of earlier Section nodes deleted |
| TS-1 | New KG Sections | Number of Section nodes created from the new version |
| TS-1 | KG TSTables and TSFigures | Number of TSTable and TSFigure nodes loaded |
| TS-2 | VDB points removed | Number of old points deleted |
| TS-2 | New VDB points | Number loaded in this run |

**CR pipeline metrics**

| Task | Metric | Description |
| --- | --- | --- |
| CR-0 | CRs collected | Number obtained through the Portal and FTP |
| CR-0 | CRs skipped | Number skipped because files were missing on FTP |
| CR-1 | CRs processed | Number processed in this run |
| CR-1 | KG CRPacks | Number of CRPack nodes loaded |
| CR-1 | KG modifiesSection relationships | Number of CR-to-Section relationships created |
| CR-1 | Missing-section warnings | Number of modifiesSection targets absent from the KG |
| CR-2 | New VDB points | Number of CR chunk points loaded in this run |

**TR pipeline metrics**

| Task | Metric | Description |
| --- | --- | --- |
| TR-0 | TRs collected | Number downloaded from FTP |
| TR-0 | New TRs detected | Number of unlisted TRs detected |
| TR-0 | Unchanged TRs | Number of TRs skipped |
| TR-1 | TRs processed | Number processed in this run |
| TR-1 | New KG TechnicalReports | Number of new TR nodes |
| TR-1 | Updated KG TechnicalReports | Number of existing TR nodes updated |
| TR-1 | KG TRImpacts | Number of TRImpact nodes loaded |
| TR-1 | TRs absent from the TRImpact CSV | Number without a TRImpact because they had no impact analysis in the CSV |
| TR-2 | VDB points removed | Number of old points deleted |
| TR-2 | New VDB points | Number loaded in this run |

**State updates**

The following items are recorded automatically at the end of each pipeline run.

| Item | Details |
| --- | --- |
| Completed targets | Successfully processed in this run. TS: specNumber and version. CR: meeting identifier. TR: trNumber and version. |
| Failure history | For each failure, record the task ID, target (TS or TR number, or meeting identifier), and cause. |
| Task timestamps | Start and end times for each task (ISO 8601). |
| Metrics | All result counts listed above by pipeline. |
| Embedding model | At TS-2 or TR-2 completion, record the name of the model for the embedding space used to load the vectors (the collection declaration in `embedding_registry`). This is a record, not validation evidence. V-5 compares the vector dimension directly against the vector database. |

**Execution logs**

Reuse the Phase 10 §4.2 logging layout. Store logs separately for each pipeline.

| Item | Details |
| --- | --- |
| Directory pattern | `{date}_{pipeline}_{targetID}/` in the Phase 11 logs directory |
| pipeline.log | Full stdout and stderr, including task starts, completions, and errors |
| validation_report.json | CQ validation results and a snapshot of the pipeline metrics above |
| Retention | Indefinite, as in Phase 10 |

**Cumulative update history**

Append each completed run to update_history.json in the Phase 11 logs directory. Maintain it separately from Phase 10.

| Field | Type | Description |
| --- | --- | --- |
| run_id | String | `{date}_{pipeline}_{targetID}` (e.g., "20260320_TS_38.508-1") |
| pipeline | String | "ts" / "cr" / "tr" |
| target | String | Target identifier (e.g., "38.508-1 (j10→j20)", "RAN5#112", "38.903") |
| executed_at | String | Completion time (ISO 8601) |
| duration_seconds | Integer | Pipeline runtime in seconds |
| scenario | String | Execution scenario (A/B/C/D) |
| tasks_run | Array | List of task IDs executed (for example, ["TS-0", "TS-1", "TS-2"]) |
| status | String | "success" / "partial" / "failed" |
| cq_result | String | Summary of CQ validation |
| metrics | Object | Pipeline metrics listed above |

> Phase 10 and Phase 11 use separate history files because their schedules and pipeline structures differ.
>

---

### 4.3 Error handling

Use Phase 10 §4.3 as the basis and add the Phase 11 cases below.

| Error | Detection | Pipeline action | Operator action |
| --- | --- | --- | --- |
| FTP unavailable (TS-0 or TR-0) | V-7 or a connection failure during collection | Stop collection and the pipeline. | Restore FTP access and rerun, or place the DOCX files manually and start at Task 1. |
| Portal unavailable (CR-0) | V-7 or a connection failure during collection | Stop collection and the pipeline. | Restore Portal access and rerun. |
| File missing on FTP (CR-0 TSG ZIP) | HTTP 404 when downloading | Skip that CR and continue with the others. | Check skipped CRs. Removed FTP files cannot be retrieved from that location. |
| Task failure | Task reports a failure. | Stop that pipeline without affecting others. | Check the cause and rerun the task. |
| KG or vector database disconnected | Connection error | Stop the current task and pipeline. | Restore the connection and rerun. |
| Unmet prerequisite pipeline | V-4 | Refuse to run and identify the prerequisite. | Run the prerequisite pipeline first. |
| Missing TRImpact CSV | V-6 | Stop the TR pipeline. | Prepare the CSV and rerun. |
| TS structure changes break CR/TR relationships | Recreate Section nodes after TS-1. | Deleting and recreating Section nodes disconnects external edges such as `modifiesSection` (CR to Section) and `impactsSection` (TRImpact to Section). Rerunning CR/TR cannot restore them because Phase 4 JSON-LD uses legacy sectionId. | TS-1 captures edges before deletion and reconnects them to the same sectionNumber after loading (§3.2). It drops and reports edges for sections removed or renumbered in the new version. |
| Vector space mismatch | V-5 | Refuse to run and report declared and actual dimensions. | Correct the collection declaration or reload the collection with the declared encoder before rerunning. |
| Vector loading or cleanup fails | Exception during load or cleanup | Mark the document as failed. Older points remain when failure occurs before cleanup. | Rerun the pipeline to complete replacement. |
| New TR and TRImpact CSV not updated | TR-0 detects a new TR. | TR-0 finishes collection. TR-1 warns that TRImpact was not created. | Add impact analysis to the CSV and rerun the TR pipeline. |

> **VDB replacement failures**: TS-2 and TR-2 load new points first and remove old points absent from the new generation last. If any embedding fails, no points are written. If loading fails, some existing points may already have been overwritten by new points for the same chunks. If cleanup fails, old and new points can coexist. A document with existing points retains them until cleanup, but a failed first load can leave zero points. Rerunning updates the same chunk IDs and retries cleanup.
>

---

## Step 5. Validation

### 5.1 Goals

| # | Validation goal | Operating goal |
| --- | --- | --- |
| G-1 | Check that collection and loading apply all TS, CR, and TR changes to the KG and vector database. | O-1 |
| G-2 | Verify that rerunning the same data leaves the KG and vector database unchanged. | O-3 |
| G-3 | Verify that single-task execution handles preceding task dependencies. | O-2 |
| G-4 | Verify that the cross-pipeline prerequisite checks work. | O-5 |
| G-5 | Verify that loading new points before replacing older ones leaves no orphan points. | O-1 |
| G-6 | Verify that collection tasks use FTP or the Portal and place the downloaded files correctly. | O-1 |

---

### 5.2 Success criteria

**TS pipeline**

| # | Criterion | Success condition |
| --- | --- | --- |
| S-TS-0 | TS-0 collection completed | Target TS DOCX files are in the input path. Zero TS collection failures, excluding FTP access errors. |
| S-TS-1 | TS-1 KG load completed | Each target TS has > 0 Section nodes. TSTable and TSFigure nodes are loaded. |
| S-TS-2 | TS-2 vector load completed | Each target TS has > 0 points. A TS with only void sections (all isVoid=true) may have zero. Expect zero embedding failures. If any fail, report the skipped list for the operator to decide whether to accept it. |
| S-TS-3 | Section hierarchy integrity | Every non-top-level Section has a parentSection relationship. Every top-level Section has a hasSection relationship from the Spec. |

**CR pipeline**

| # | Criterion | Success condition |
| --- | --- | --- |
| S-CR-0 | CR-0 collection completed | CR DOCX files for the meeting are in the input path. Files missing on FTP may be skipped if logged. |
| S-CR-1 | CR-1 KG load completed | The target meeting has > 0 CRs, with extended properties such as reasonForChange loaded. |
| S-CR-2 | CR-2 vector load completed | The target meeting has > 0 CR points. |
| S-CR-3 | modifiesSection relationship created | A CR with clausesAffected has a modifiesSection relationship if the corresponding Section node exists in the KG. |

**TR pipeline**

| # | Criterion | Success condition |
| --- | --- | --- |
| S-TR-0 | TR-0 collection completed | Target TR DOCX files are in the input path. Zero TR collection failures, excluding FTP access errors. |
| S-TR-1 | TR-1 KG load completed | Each target TR has a TechnicalReport node with trNumber, trVersion, trTitle, and trStatus. |
| S-TR-2 | TR-2 vector load completed | Each target TR has > 0 points. Expect zero embedding failures. If any fail, report the skipped list for the operator to decide whether to accept it. |
| S-TR-3 | Create TRImpact relationships | Verify links between input assertions and TRImpact nodes and distinguish target relationships according to the shared evidence adjudication |

---

### 5.3 Competency questions (CQs)

**TS collection**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-TS-C1 | Verify files exist. | DOCX files for the target TSs exist in the input path. |
| CQ-TS-C2 | Check version matches. | Each DOCX file name gives the latest version on FTP. |

**TS knowledge graph**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-TS-K1 | Count sections in the selected TS. | > 0 Section nodes are connected to the Spec node. |
| CQ-TS-K2 | Check the section hierarchy. | Only top-level sections (level=1) lack parentSection relationships. |
| CQ-TS-K3 | Check for duplicate Sections. | At most one Section node exists for each sectionId. |
| CQ-TS-K4 | Check TSTable-to-Section integrity. | Every TSTable has a tableInSection relationship. |
| CQ-TS-K5 | Check TSFigure-to-Section integrity. | Every TSFigure has a figureInSection relationship. |

**TS vector database**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-TS-V1 | Count points in the selected TS. | Filtering on `specNumber` returns > 0 points for the TS. |
| CQ-TS-V2 | Check required metadata. | Every point for the selected TS has sectionId and specNumber. |
| CQ-TS-V3 | Check for orphan points. | The sectionId of every point for the selected TS matches a Section node in the KG. |

**CR collection**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-CR-C1 | Verify files exist. | The selected meeting’s CR DOCX files exist in the input path. |
| CQ-CR-C2 | Check collection coverage. | Divide CRs collected by total CRs for the meeting. Coverage below 100% is allowed when FTP files are missing. |

**CR knowledge graph**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-CR-K1 | Check the selected meeting’s extended CR properties. | At least one CR in the meeting’s CRPacks has reasonForChange. Report SKIP if there is no CRPack with that meeting’s CRs. Phase 4 reads forms included in TSG packs only, so nodes from a meeting TDoc list alone have no extended properties. |
| CQ-CR-K2 | Check modifiesSection. | CRs with clausesAffected have modifiesSection relationships. |
| CQ-CR-K3 | Check CRPack nodes. | The selected meeting has CRPack nodes where applicable. |

**CR vector database**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-CR-V1 | Count the selected meeting’s CR points. | Filtering on `meetingId` returns > 0 CR points for the meeting. |
| CQ-CR-V2 | Check required metadata. | All CR points for the meeting have tdocNumber and meetingId. |

**TR collection**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-TR-C1 | Verify files exist. | DOCX files for the target TRs exist in the input path. |
| CQ-TR-C2 | Check version matches. | Each DOCX file name gives the latest version on FTP. |
| CQ-TR-C3 | Check the report for new TRs. | With --auto, a newly detected TR triggers a warning. |

**TR knowledge graph**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-TR-K1 | Check the target TechnicalReport node. | A node has trNumber equal to the target TR and all required attributes. |
| CQ-TR-K2 | Verify TRImpact relationships | Target check: the HAS_TR_IMPACT relationship between the input assertion and TR. The current Phase 11 implementation records SKIP for this CQ |
| CQ-TR-K3 | Verify target relationships by evidence status | Target check: target relationships reflect verified causality, candidacy, or NoChange. The current Phase 11 implementation records SKIP for this CQ |
| CQ-TR-K4 | Check for duplicate TRs. | At most one TechnicalReport node exists for each trNumber. |

**TR vector database**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-TR-V1 | Count points in the selected TR. | Filtering on `trNumber` returns > 0 points for the TR. |
| CQ-TR-V2 | Required metadata integrity | All points for the target TR have trNumber and sectionId |
| CQ-TR-V3 | Check for orphan points. | Each point for the selected TR has a trNumber matching a TechnicalReport node in the KG. |

---

### 5.4 Idempotence checks

Check each pipeline by rerunning the same input.

**TS pipeline idempotence**

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Run the TS pipeline (Scenario TS-A). | Meet S-TS-0–3 from §5.2 and record KG node and vector database point counts. |
| 2 | Rerun for the same TS. | TS-0 finds no changes and skips download. TS-1 and TS-2 complete normally. |
| 3 | Compare KG Section counts. | Same as Step 1. |
| 4 | Compare vector database point counts. | Same as Step 1 because matching chunks overwrite with deterministic IDs and only points outside the new generation are removed. |

**CR pipeline idempotence**

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Run the CR pipeline (Scenario CR-A). | Meet S-CR-0–3 from §5.2. |
| 2 | Rerun for the same meeting. | CR-0 skips existing files. CR-1 updates the extended CR properties with the same values. CR-2 reloads vectors, leaving the point count unchanged. |

**TR pipeline idempotence**

| Step | Action | Expected result |
| --- | --- | --- |
| 1 | Run the TR pipeline (Scenario TR-A). | Meet S-TR-0–3 from §5.2. |
| 2 | Rerun for the same TR. | TR-0 finds no changes and skips download. TR-1 updates the KG node with the same values. TR-2 loads and cleans up, leaving the point count unchanged. |

---

### 5.5 Edge cases

| Case | Pipeline | Situation | Expected behavior |
| --- | --- | --- | --- |
| E-0a | TS | FTP unavailable (TS-0) | V-7 refuses to run and directs the operator to restore FTP. Alternatively, place the DOCX manually and start from TS-1. |
| E-0b | CR | Portal unavailable (CR-0) | V-7 refuses to run and directs the operator to restore Portal access. |
| E-0c | CR | TSG ZIP missing (removed from FTP) | Skip and log the CR. Allow collection coverage below 100%. |
| E-0d | TR | FTP unavailable (TR-0) | V-7 refuses to run and directs the operator to restore FTP. Alternatively, place the DOCX manually and start from TR-1. |
| E-0e | TR | New TR detected and TRImpact CSV not updated | TR-0 completes. TR-1 warns that TRImpact was not created. Operator updates the CSV and reruns the TR pipeline. |
| E-1 | TS | TS with only void sections (no body text) | TS-1 creates Void Section nodes (isVoid=true). TS-2 has zero chunks and produces zero points, as expected. |
| E-2 | TS | A new section is added and old ones are removed or renumbered | TS-1 deletes and reloads KG nodes. TS-2 loads and cleans up points. Neither store retains orphan entries. |
| E-2a | TS, CR, and TR | TS-1 breaks CR or TR references to Sections. | TS-1 automatically captures and reconnects them (§3.2). It drops and reports only edges to sections removed or renumbered in the new version. |
| E-3 | CR | Run the CR pipeline before Phase 10 completes. | V-4 refuses to run and directs the operator to complete Phase 10 first. |
| E-4 | CR | The KG lacks a Section referenced by clausesAffected. | Skip the modifiesSection relationship and warn. Process the rest normally. |
| E-5 | TR | New TR without a TRImpact CSV update | TR-1 creates a TechnicalReport node and warns that no TRImpact was created. |
| E-6 | TR | Separate annex files (not applicable to RAN5) | RAN5 target TRs (38.903, 38.905, 38.918) are single DOCX files. Apply the Phase 9 §2.2 pattern if separate annexes are published in the future |
| E-7 | Shared | Actual vector dimension differs from that of the declared encoder. | V-5 refuses to run. |
| E-8 | Shared | Run the TR pipeline before TS-1 completes. | V-4 refuses to run and directs the operator to complete TS-1. |
| E-9 | TS | Failure during TS-2 loading or cleanup | Existing points are retained until cleanup if present. Record affected targets of partial upserts or failed cleanup and rerun them |
| E-9a | TS | TS-1 succeeds in deleting from the KG but fails to load | Restore the nodes and relationships for all affected scopes from the snapshots taken immediately before deletion and mark the task failed. Report results and scopes not restored. Merge pending captures on a subsequent rerun to reconnect external relationships (§3.2) |
| E-10 | Shared | Run validation mode. | KG and vector database state remain unchanged. Collection scans FTP or the Portal without downloading. Report only expected results. |

---

## Appendix A — RAN5 Measurements

Measurements from the RAN5 environment when Phase 11 was implemented, based on Phase 3 and 5 loads and Phase 11 test history.

### A.1 Working Group Environment

| Item | Value |
| --- | --- |
| Working Group | RAN5 (Conformance Testing) |
| Neo4j port | bolt://localhost:7691 |
| Qdrant collection prefix | `ran5_` |
| State file (historical) | `scripts/tsg/RAN/formal/RAN5/phase-11/config/phase11_state.json` |
| History file | `logs/tsg/RAN/formal/RAN5/phase-11/update_history.json` |

The table describes the implementation-time environment. The current default state path is `logs/tsg/RAN/formal/RAN5/phase-11/phase11_state.json`. See the [configuration and state guide](../step1_config-state.md) for how paths depend on configuration.

For current execution, follow the [Phase 11 operations guide](../README.md) and individual steps. The design includes initial requirements and historical measurements. The [comparison between implementation and the original contract](#comparing-the-implementation-with-the-source-contract) distinguishes current behavior from further review for the J11 dependency check, void-only TS handling, TR chunking, relationship reconnection, and rollback.

### A.2 Scope (RAN5 Conformance TSs and TRs)

| Category | Count | List |
| --- | --- | --- |
| TS | 15 | 38.508-1/2, 38.509, 38.521-1~5, 38.522, 38.523-1~3, 38.533, **38.551**, 38.561 |
| TR | 3 | 38.903, 38.905, 38.918 |
| CR | Varies | Based on meetings processed by Phase 10 (e.g., RAN5#112) |

### A.3 KG Measurements (Phase 3 and 5 Loads)

> See Appendix A of each phase. Use the V-ID references so different documents point to the same measurement.

| Label | Total | Reference document |
| --- | --- | --- |
| Spec (RAN5) | See Phase 1 [P1-V10] | docs/tsg/RAN/formal/RAN5/phase-1/design-spec §Appendix A (Phase 3 extends the section tree) |
| Section | See Phase 3 [P3-V01] | docs/tsg/RAN/formal/RAN5/phase-3/design-spec §Appendix A |
| TSTable | See Phase 3 [P3-V02] | docs/tsg/RAN/formal/RAN5/phase-3/design-spec §Appendix A |
| TSFigure | See Phase 3 [P3-V03] | docs/tsg/RAN/formal/RAN5/phase-3/design-spec §Appendix A |
| TechnicalReport | See Phase 5 [P5-V01] | docs/tsg/RAN/formal/RAN5/phase-5/design-spec §Appendix A |
| TRImpact | See Phase 5 [P5-V02] | docs/tsg/RAN/formal/RAN5/phase-5/design-spec §Appendix A |
| CR | See Phase 1 [P1-V02] | docs/tsg/RAN/formal/RAN5/phase-1/design-spec §Appendix A (Phase 4 adds extended CR properties) |

### A.4 VDB Measurements (Phase 6–9 Loads)

> See Appendix A of each phase. This Phase 11 table references the relevant baseline documents.

| Collection | Point count | Reference document |
| --- | --- | --- |
| `ran5_tdoc_chunks` | See Phase 6 [P6-V07] | docs/tsg/RAN/formal/RAN5/phase-6/design-spec §Appendix A |
| `ran5_ts_sections` | See Phase 7 [P7-V10] | docs/tsg/RAN/formal/RAN5/phase-7/design-spec §Appendix A |
| `ran5_cr_chunks` | See Phase 8 [P8-V13] | docs/tsg/RAN/formal/RAN5/phase-8/design-spec §Appendix A |
| `ran5_tr_sections` | See Phase 9 [P9-V06] | docs/tsg/RAN/formal/RAN5/phase-9/design-spec §Appendix A |

### A.5 Phase 11 Test Run History

| run_id | pipeline | target | tasks_run | status | cq_result | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 20260417_TS_38_551 | TS | 38.551 | TS-1 | SUCCESS | 5/5 PASS | Nodes deleted/created: Section 118/118, Table 81/81, Figure 45/45 (counts match on reload) |
| 20260417_TR_38_903 | TR | 38.903 | TR-1 | SUCCESS | 4/4 PASS | Updated TechnicalReport and TRImpact |

> **Historical count check:** For 38.551, the 118 sections, 81 tables, and 45 figures matched the `kg_*_created` counts in the run history. This establishes equal counts for those nodes. Full property and external relationship preservation is a separate check.
>

### A.6 Port and Directory Mapping

| Item | Value |
| --- | --- |
| Neo4j URI | `bolt://localhost:7691` |
| Neo4j user/password | `neo4j` / env `NEO4J_PASSWORD` (canonical `.env`) |
| Qdrant host:port | `localhost:6333` |
| TS DOCX collection path (TS-0) | `ontology/input/tsg/RAN/formal/TS/RAN5/{specNumber}/` |
| TS DOCX input (TS-2) | `data/corpus/tsg/RAN/formal/TS/RAN5/source/{specNumber}/Rel-{N}/` (highest release) |
| TR DOCX input | `ontology/input/tsg/RAN/formal/TR/RAN5/{trNumber}/` |
| TRImpact CSV | `ontology/input/tsg/RAN/formal/TR/RAN5/tr_impact_mapping.csv` |
| CR DOCX input | `data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/` |

---

## Comparing the implementation with the source contract

The following are notes from the implementation review. They preserve mandatory design conditions and historical measurements. Collection verifies and extracts in a temporary location before placing files and preserves existing inputs when extraction fails or a document body is absent. The runner saves state, history, and reports by replacing temporary JSON files. A dry run does not write logs, history, or state. A mismatch between embedding response count and chunk count prevents new loads and cleanup. Default input, collection, and state paths consistently use the configured WG.

RAN5 skips TS-1 JSON-LD generation and loads parsed JSON directly. CR-1 parses and loads inputs only after the shared structural and SHACL checks pass. TR-1 also loads JSON directly, without generating JSON-LD, after structural checks and SHACL validation. TR-2 uses the Phase 9 tuple return and Neo4j metadata. The current implementation has 27 CQs; five idempotency checks remain unimplemented. SKIP does not contribute to PASS totals. Individual CQ decisions, the ontology, and existing SKIP counts retain their behavior. Recording overall completion requires at least one non-SKIP CQ result, all such results passing, successful report saving, and successful validator exit. Mixed TS and TR results record completion only for passing targets. CR retains its existing full-scope decision. The 17 historical runs are separate from the current code and state. This review did not run collection, loading, CQs, or migration.

The §4.1 J11 V-4 readiness check requires only one TS-1 record. Verifying that all relevant TSs are current and that other sections describe matching dependencies requires a separate contract review. Distinguish the design allowance for zero results from void-only TSs from the current TS-2 failure when there is zero usable text. TR chunking in §3.9 distinguishes estimated splitting from the actual token limit. External Section relationships follow the capture and reconnection procedure in §3.2. A standalone TS-3 uses the explicit TS list or, if omitted, `phase11.ts.scope_specs` in the configuration. It refuses to run if neither provides a target. The CLI serializes runs for the same user, checkout path, and WG. Other checkouts and direct calls to tasks or loaders lie outside that lock's scope. Unified rollback of source sync, KG changes, and partial upserts, unique run identifiers per invocation, and migration's actual number resolution and precise graph preservation are separate review items.

Current automatic collection retries downstream tasks by recollecting TSs or TRs that are not marked `completed` in state, even if the remote version is unchanged. Completion requires processing the tasks for each target, evaluating CQs, closing the validation connection, and saving the report. This retry path is separate from a rollback of source synchronization, KG deletion, and vector upsert together.
