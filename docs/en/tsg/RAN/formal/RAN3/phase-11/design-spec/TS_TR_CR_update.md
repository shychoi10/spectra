# Phase 11. Updating TSs, TRs, and CRs

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN3/phase-11/design-spec/TS_TR_CR_update.md)

> **About this document.** This document records the initial design requirements and later implementation changes. For the current execution sequence, follow the [operating overview](../README.md) and the step-by-step guides. See §3.2, §3.3, §3.9, and the final comparison for differences between the design and implementation. Policies marked as historical describe the original design, not current commands or completed functionality.

## Step 0. Background

### 0.1 Why Phase 11 was introduced

| Phase | Role | Operation before Phase 11 |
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

> A TS update, approval of new CRs, and publication of a new TR are independent events. Before Phase 11, scripts in each phase ran manually against files collected once in Phase 0. Operators managed the dependencies between phases (TS before CR or TR) and settings were hard-coded across scripts.
>

### 0.2 Problems addressed

| Before Phase 11 | Phase 11 design goal |
| --- | --- |
| Depends on one-time Phase 0 collection | Automatic collection for each pipeline (scan FTP and download) |
| TS, CR, and TR updates require manually running scripts from seven phases | Three separate pipelines, each automating collection, KG loading, and vector loading |
| Operators manually manage dependencies | Declare pipeline dependencies and validate prerequisites |
| Settings scattered across scripts | Extend and reuse Phase 10 configuration management |
| A TS change requires a full rebuild | Rebuild only the changed TSs |
| Unclear criteria for incremental CR and TR updates | Define an incremental strategy for each pipeline |

### 0.3 Architecture

Phase 11 defines three independent pipelines. Each has a collection task, a KG task, and a vector database task.

```
+----------------------------------------------------------------------------------------------------------+
|                                            Phase-11 pipelines                                            |
|                                                                                                          |
|          [TS pipeline]                       [CR pipeline]                       [TR pipeline]           |
|   +--------+--------+--------+        +--------+--------+--------+        +--------+--------+--------+   |
|   |  TS-0  |  TS-1  |  TS-2  |        |  CR-0  |  CR-1  |  CR-2  |        |  TR-0  |  TR-1  |  TR-2  |   |
|   |Collect |   KG   |  VDB   |        |Collect |   KG   |  VDB   |        |Collect |   KG   |  VDB   |   |
|   |        | (P-3)  | (P-7)  |        |        | (P-4)  | (P-8)  |        |        | (P-5)  | (P-9)  |   |
|   +---+----+---+----+---+----+        +---+----+---+----+---+----+        +---+----+---+----+---+----+   |
|       |        |        |                 |        |        |                 |        |        |        |
+-------+--------+--------+-----------------+--------+--------+-----------------+--------+--------+--------+
        |        |        |                 |        |        |                 |        |        |
        v        v        v                 v        v        v                 v        v        v
      [FTP]   [Neo4j]  [Qdrant]          [Portal] [Neo4j]  [Qdrant]           [FTP]   [Neo4j]  [Qdrant]
                P-3      P-7               +FTP     P-4      P-8                        P-5      P-9
```

> Each pipeline has a separate entry point and checks its dependencies (§0.4).
>

### 0.4 Pipeline dependencies

```
Phase-10 (Meeting) -----+--> CR pipeline
                        |
TS pipeline (standalone)+--> CR pipeline
                        |
                        +--> TR pipeline
```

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

> Phase 11 starts from an existing Phase 1–9 build.
>
> - The Phase 1–5 data is loaded into the knowledge graph (Neo4j).
> - The Phase 6–9 data is loaded into the vector database (Qdrant).
> - The initial full build is separate. Phase 11 performs **incremental updates** for changed data.

---

### 0.7 Terminology

**Terms already defined in Phases 1–9**

| Term | Definition | Reference |
| --- | --- | --- |
| **TS** | Technical Specification, an official 3GPP specification | Phase 3 Spec class |
| **Section** | Unit of hierarchy within a TS | Phase 3 Section class |
| **sectionId** | Legacy section identifiers use `{specNumber}-{sectionNumber}`. See §3.2 for the current release-aware identifiers. | Phase 3 Section.sectionId |
| **CR** | Change Request, a document proposing a change to a TS | Phase 1 Tdoc.type = "CR" |
| **CRPack** | Document grouping CRs for one work item for TSG-RAN approval | Phase 4 CRPack class |
| **TR** | Technical Report, a 3GPP study report | Phase 5 TechnicalReport class |
| **trNumber** | Unique TR identifier | Phase 5 TechnicalReport.trNumber |
| **TRImpact** | Impact relationship from a TR to a TS | Phase 5 TRImpact class |
| **Task** | Unit of pipeline execution that can run on its own, defined in Phase 10 | Phase 10 §0.7 |
| **Idempotent loading** | Rerunning the same input produces the same result without duplicates, as defined in Phase 10. | Phase 10 §3.5 |

**Terms introduced in Phase 11**

| Term | Definition | Example |
| --- | --- | --- |
| **TS pipeline** | Collects changed TS documents and updates the KG and vector database using TS-0, TS-1, and TS-2. | Update TS 38.473 to a new version. |
| **CR pipeline** | Collects newly approved CRs and updates the KG and vector database using CR-0, CR-1, and CR-2. | Process the CRs for RAN3#123. |
| **TR pipeline** | Collects newly published or changed TRs and updates the KG and vector database using TR-0, TR-1, and TR-2. | Add TR 38.743. |
| **Change detection** | Automatically detects TS and TR version changes on the 3GPP FTP site or Portal. | Detect a change from j10 to j20. |
| **TRImpact CSV** | List of proposed TR-to-TS claims passed from TR-1 to the Phase 5 generator. Current evidence decisions and relationship creation follow the shared TR source evidence contract. | `tr_impact_mapping.csv` |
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
| Step 3 | Task definitions | What does each task read, do, and produce? | Inputs, outputs, and failures for all nine tasks |
| Step 4 | Execution control requirements | How are pipelines controlled? | Execution control, result monitoring, and error handling |
| Step 5 | Validation | Is the post-run state correct? | Success criteria, CQs, and edge cases for each pipeline |

---

### 0.10 Out of scope

| Exclusion | Reason |
| --- | --- |
| Meeting pipeline | Phase 10 scope |
| Initial full build | Handled by Phases 0–9. Phase 11 handles incremental updates. |
| KG and vector database schema changes | Phase 3–9 design scope |
| Multiple TS versions | Added complexity. The original design covers only the latest version. |
| Multiple TR versions | Likewise, the original design covers only the latest version. |
| TSs, CRs, and TRs outside RAN3 | Limited to the 38.xxx series in scope |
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
| **Unit of work** | One changed TS or all TSs in Phase 3 scope |
| **Frequency** | At release publication (once or twice a year) or when an individual TS changes |
| **Prerequisite** | Phase 1 Spec node exists. |

**Scenario TS-A. Update selected changed specifications**

| Item | Details |
| --- | --- |
| Situation | Detect a version change for a specific TS on FTP (for example, 38.473 `j10` to `j20`). The 3GPP version code `j` denotes Rel-19, so `j10` to `j20` changes the version within the same release. |
| Input | List of changed TS numbers (for example, [38.473]) |
| Collection (TS-0) | Download the changed TS ZIP from FTP, extract it, and place the DOCX in the input path. |
| KG (TS-1) | Delete the corresponding TS Section nodes in the KG and reload them. |
| VDB (TS-2) | Load the new TS points first, then delete only older points missing from the new generation. |
| Incremental strategy | The graph deletes and reloads. The vector database loads the new generation before removing stale points. |

**Scenario TS-B. Rebuild all specifications**

| Item | Details |
| --- | --- |
| Situation | A new release updates all TSs, or an ontology schema change requires rebuilding. |
| Input | None (all TSs in Phase 3 scope). |
| Output | TS-0 collects all data. TS-1 and TS-2 rebuild the KG and vector database. |
| Notes | A full rebuild uses every TS in the configured scope. |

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
| Situation | Process the CRs from RAN3#123 after Phase 10 processes that meeting. |
| Input | Meeting identifier (for example, RAN3#123) |
| Collection (CR-0) | Collect CR metadata for the meeting from the 3GPP Portal, download CR DOCX files via TSG FTP, then place them in the input path. |
| KG (CR-1) | Load CRPacks and extended CR properties. |
| VDB (CR-2) | Load CR chunks. |
| Sources | 3GPP Portal (`ChangeRequests.aspx`) and TSG FTP (`tsg_ran/TSG_RAN/`), reusing the Phase 0 Step 2 pattern. |

> CR DOCX files are stored **separately** from the TDoc DOCX files collected by Phase 10 Task 1. Phase 10 gets TDoc files from the FTP Docs/ folder. This pipeline discovers CR files through the 3GPP Portal. A CR can be the same document with a different source path.
>

> **CR collection coverage.** An older CR is unavailable if its TSG file was removed from FTP. This matches the coverage constraint observed for older releases in Phase 0 Step 2. Skip an unavailable CR and record it in the log.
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
| Input | TR number (for example, 38.770) |
| Collection (TR-0) | Download the TR ZIP from FTP, extract it, and place the DOCX in the input path. |
| KG (TR-1) | Load TechnicalReport and TRImpact nodes. |
| VDB (TR-2) | Load TR section chunks. |
| Prerequisite | Inputs include the TR-to-TS impact mapping. See §3.8 for CSV claims and current evidence checks. |

**Scenario TR-B. Update an existing TR version**

| Item | Details |
| --- | --- |
| Situation | An existing TR changes status (Draft to Completed) or its text is updated. |
| Input | TR number (for example, 38.743) |
| Collection (TR-0) | Download the updated TR ZIP from FTP and replace the DOCX. |
| KG (TR-1) | Update TR node properties. |
| VDB (TR-2) | Load the new TR points first, then delete only earlier points missing from the new generation. |
| Notes | The TRImpact CSV needs no changes if existing impact relationships still apply. |

**Scenario TR-C. Rebuild all TRs**

| Item | Details |
| --- | --- |
| Situation | Rebuild after an ontology schema change. |
| Input | None (all Phase 5 TRs in scope). RAN3 has no split annex files. See Phase 9 §2.2. |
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
| Multiple TS and TR versions | The original design covers only the latest version. |
| Concurrent pipelines | Adds complexity and may be added later. |

---

## Step 2. Configuration management

Phase 11 extends Phase 10’s configuration model (persistent settings, runtime parameters, and state). The same categories and structure from Phase 10 Step 2 §2.1–2.2 apply. This section lists only the additions for Phase 11.

---

### 2.1 Additional settings

Phase 11 shares the KG and vector database connections and 3GPP remote repository access settings defined for Phase 10. It adds the following settings.

| Item | Category | Value type | Frequency of change | Notes |
| --- | --- | --- | --- | --- |
| TS scope | Scope | Setting | Rarely | Same 24 TS numbers as Phase 3 §2.1: 38.401, 38.410–38.415, 38.420–38.425, 38.455, 38.460–38.463, and 38.470–38.475. “38.4xx” is shorthand for this scope. |
| TS FTP root URL | Environment | Setting | Rarely | `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| TS DOCX input path | Environment | Setting | Rarely | TS DOCX input directory with a subdirectory per specification number |
| CR Portal URL | Environment | Setting | Rarely | `https://portal.3gpp.org/ChangeRequests.aspx` |
| CR TSG FTP URL | Environment | Setting | Rarely | `https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/` |
| CR DOCX input path | Environment | Setting | Rarely | Configured by the operator |
| TR scope | Scope | Setting | When a TR is added | List of TR numbers (all TRs in Phase 5 scope) |
| TR FTP root URL | Environment | Setting | Rarely | Same as TS: `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| TR DOCX input path | Environment | Setting | Rarely | TR DOCX input directory with a subdirectory per TR number |
| TRImpact CSV path | Environment | Setting | Rarely | tr_impact_mapping.csv in the TR input directory |

> **TSs and TRs use the same FTP root** (`archive/38_series/`). The subdirectory differs by specNumber or trNumber (for example, `38_series/38.473/` versus `38_series/38.743/`).
>

> **3GPP FTP TLS settings.** The current configuration loader and FTP scanner call `require_tls_verification` from the [shared TLS policy](../../../../../../../../scripts/common/common/tls_policy.py) and use `verify_ssl=True`. Set an organization-issued CA through `REQUESTS_CA_BUNDLE` or `CURL_CA_BUNDLE`. The historical `verify=False` proposal for a certificate-chain problem is retained only as a past design note.
>

---

### 2.2 Additional execution parameters

| Item | Pipeline | When set | Notes |
| --- | --- | --- | --- |
| List of target TS numbers | TS | Each run | Select only changed TSs. If omitted, use all TSs in Phase 3 §2.1 (see the Phase 3 design for the list). |
| Target meeting identifier | CR | Each run | Same format as Phase 10. Process the CRs for that meeting. |
| List of target TR numbers | TR | Each run | Select only changed or new TRs. If omitted, use all in scope. |
| Task ID to rerun | Shared | When applicable | One of TS-0–2, CR-0–2, or TR-0–2 |
| Mode | Shared | When applicable | Manual selection (default), automatic detection, or validation |

---

### 2.3 Additional state

Each pipeline records its own state independently.

| Category | Pipeline | Description | Example |
| --- | --- | --- | --- |
| **Processing history** | TS | Record the latest processed version and completion time for each TS. | 38.473: j10 (`YYYY-MM-DDThh:mm:ssZ`) |
| **Processing history** | CR | Record completion and time for each meeting’s CRs. | RAN3#123: complete (`YYYY-MM-DDThh:mm:ssZ`) |
| **Processing history** | TR | Record the latest processed version and completion time for each TR. | 38.743: j00 (`YYYY-MM-DDThh:mm:ssZ`) |

> **Completion time.** Every history entry must record its completion time in ISO 8601. Change detection (§2.4) uses it to determine when processing last occurred, and the operator uses it to check freshness.
>

---

### 2.4 Change detection requirements

Each pipeline detects changes differently.

**TS pipeline: scan FTP versions**

| # | Requirement | Description |
| --- | --- | --- |
| D-TS-1 | Access the FTP directory. | List files at `https://www.3gpp.org/ftp/specs/archive/38_series/{specNumber}/`. Parse the HTML directory listing with BeautifulSoup and extract ZIP names from `<a>` links. |
| D-TS-2 | Parse the version from each file name. | FTP file names follow `{specPrefix}-{version}.zip` (for example, `38473-j20.zip`). Remove `.` from specNumber to get specPrefix (38.473 becomes 38473). Find the latest version by alphabetical ordering (j20 > j10 > i00). Compare it with the latest processed version in state. |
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
| D-TR-3 | Parse the version from each file name. | FTP file names follow `{trPrefix}-{version}.zip` (for example, `38821-g20.zip`). Use the same parsing as TSs (D-TS-2). Compare with the latest processed version in state. |
| D-TR-4 | Detect new TRs. | Compare the configured TR numbers with a scan of all `archive/38_series/` directories. Treat unlisted TRs as new. The TRImpact CSV must be updated before processing a new TR (D-TR-2). |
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
| 4. Download. | Download the ZIP with requests. The scope is small and does not require aria2c. Follow §2.1 for TLS verification. |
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
| Determine release | The authoritative release is the cover-page “(Release N)” marker. If the marker is inline at the end of the title and cannot be found, fall back to the major version on the same cover. The major version of a published spec equals the release number. |
| No identifiable version | Skip conservatively if the cover has no recognizable version, since a downgrade check is then impossible. |
| Draft check | Major versions below 15 are in the unpublished draft numbering system (0.x/1.x/2.x). Skip them because the release-aware corpus uses published versions. |
| Downgrade check | Input is stale if `source` already has a newer version in the same release directory, for example, because TS-0 was not run. Skip rather than overwrite with an older version, and tell the operator to rerun TS-0. |
| Remove older files | During synchronization, remove old DOCX and DOC files and ZIP files whose stems differ from the new version in the `source` release directory. For each removed `.doc`, also remove its converted `.docx` with the same stem in the paired `derived` directory. The parser reads both locations, so an older conversion would mix old and new text in one release. |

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
| TSTable nodes | Tables for the selected TS. Delete existing TSTable nodes before recreating them. Key: `tableId` (`{specNumber}-{Rel-NN}-T{tableNumber}`). |
| TSTable to Section relationship | `tableInSection`/`containsTable` |
| TSFigure nodes | Figures for the selected TS. Delete existing TSFigure nodes before recreating them. Key: `figureId` (`{specNumber}-{Rel-NN}-F{figureNumber}`). |
| TSFigure to Section relationship | `figureInSection`/`containsFigure` |

> **Why delete and reload the graph.** A new TS version can add, remove, or renumber sections. MERGE alone would leave nodes from removed sections behind. Delete the old nodes for the target (spec, release) before loading the new structure. Preserve other release variants. TS-2 instead loads new points and then deletes only earlier points missing from the new generation.
>
>
> **Execution order.** (1) Detect releases, apply safeguards, synchronize `source`, and capture external edges for all selected targets. (2) Run the full Phase 3 release-aware parser in a subprocess, then verify that there is a release-keyed parse output for the updated spec. (3) Delete from the KG in the target (spec, release) scope. (4) Load. (5) Reconnect the external edges. Deletion starts only after the parser succeeds and target output contains Section data. Save a snapshot of the scope in the deletion transaction and try to restore it on failure before loading completes. Check both the restore result and the failure cause. The source synchronization remains in place. Parsing only the updated TS would resolve references from other specifications against an old section set and could point to sections removed in the update.
>
> **Independent processing per TS.** Release detection, safeguards, and capture operate one TS at a time. If one fails, continue with the others and list the failed TSs for targeted reruns.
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
| Individual node fails to load after deletion | Try to restore the scope from the pre-deletion snapshot. Record `kg_restored_scopes`, `kg_absent_scopes`, and the failure cause. Source synchronization remains in place. Rerun the failed task. |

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

> **Incremental vector updates.** A TS update may add, delete, or renumber sections. Load the new points first. A point ID is a deterministic function of chunkId, so the same chunk ID overwrites the existing point. Remove remaining older points by filtering on `specNumber` and adding `must_not releaseAware` and `must_not` for the new point IDs. The old points that are absent in the new generation disappear where cleanup succeeds. If any embedding fails, write nothing and keep existing points intact. Additive release-aware points (sections that differ in an earlier release, `releaseAware=true`) are outside TS-2’s scope and protected by the exclusion filter. To update those points, rerun the Phase 7 releases-grouping parser and release point loader manually. Those tools use idempotent upsert by chunkId.
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| No vector database connection | Stop the pipeline and report the connection error. |
| Cleanup of remaining old points fails | Mark that TS as failed. New and older points coexist until a rerun cleans them up. Continue with other TSs. |
| Embedding generation fails | Do not load new points or delete older points for that TS. Record the failure and continue with other TSs. |
| Embedding or loading fails before cleanup | Older points are not deleted, so the earlier generation remains. If loading was already in progress, some existing chunks may have been overwritten with newer points. Record the failure, continue with other TSs, and report failed TSs at the end. |

> **Independent processing per TS.** Prepare embeddings for each TS, load its new points, and then clean up its older points. A failure for one TS does not stop work on the remaining TSs.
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
| CR DOCX input path | Configuration (§2.1 CR DOCX input path) |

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

> **Incremental vector updates.** CRs are processed by meeting. As in Phase 10 Task 4, upsert by chunkId. Phase 8 §3.5 defines the CR chunkId schema (for example, `{tdocNumber}-header` or `{tdocNumber}-body-{NNN}`). CR-2 creates a new point or updates a point with the same ID. This description of upsert does not cover removing IDs absent from new parse results or the cost of regenerating everything.
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| No vector database connection | Stop the pipeline and report the connection error. |
| Embedding generation fails | Retry. If it still fails, skip the chunk and record it in the skipped list. |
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

> **Current TRImpact inputs and evidence decisions.** The [TR-1 runner](../../../../../../../../scripts/tsg/RAN/formal/RAN3/phase-11/tasks/tr_kg.py) invokes the Phase 5 generator that reads the original CSV claims. Following the [shared source evidence contract](../../../../../build/standards/tr_source_evidence_contract.md), the generator retains claim identities, decisions, and validation records and distinguishes verified causal impacts from candidates. The separate TSG_RAN [source evidence adjudicator](../../../../../../../../scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/05_adjudicate_grounded_impact.py) applies fixed rules to saved retrieval evidence without a runtime LLM call. The original design recorded these input and migration decisions: a new TR needs an impact entry to produce TRImpact relationships, otherwise it produces only a TechnicalReport node. An existing TR’s version or status change (Draft to Completed) does not require editing that input. The five-WG evaluation retains the CSV relationships while comparing and measuring evidence decisions. The grounded TopicalCandidate results did not reproduce every meaning of the CSV relationships, so the input migration was deferred. Current decisions follow the shared evidence contract.
>

**Output specification**

| Item | Description |
| --- | --- |
| TechnicalReport nodes | Target TRs. Update an existing node idempotently. Key: `trNumber`. |
| TechnicalReport properties | `trNumber`, `trVersion`, `trTitle`, `trStatus`, `scope`, `conclusions`, `targetRelease`, and others. See Phase 5 Step 5. |
| TRImpact nodes | TR-to-TS impacts. Update an existing node idempotently. Key: `trImpactId` (`{trNumber}-{specNumber}[-S{section}]`). |
| TRImpact relationships | `impactOfTR` (TRImpact to TR), `impactsSpec` (TRImpact to Spec), and `impactsSection` (TRImpact to Section, if present) |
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

> Since Phase 9 has no TR section nodes in the KG, it joins to the KG on trNumber and tracks sections in the vector database with `trSectionId`. Unlike TS-2 and CR-2, TR-2 does not need the KG connection.
>

**Output specification**

| Item | Description |
| --- | --- |
| Vector database points | Embedding vectors for each TR section plus metadata including trNumber and trSectionId. See Phase 9 §3.3 for the schema. Qdrant collection: `WG TR Section VDB`. |

> **Incremental vector updates.** Load the new points for the changed TR first. Filter on `trNumber` and use `must_not releaseAware` and `must_not` for new-generation IDs to delete only old points missing from the new generation. If any embedding fails, write nothing. Iterate one TR at a time as in the Phase 9 parser.
>

**Failure handling**

| Failure | Handling |
| --- | --- |
| No vector database connection | Stop the pipeline and report the connection error. |
| Cleanup of remaining old points fails | Mark that TR as failed. New and older points coexist until a rerun cleans them up. Continue with the other TRs. |
| Embedding generation fails | Do not load new points or delete older points for that TR. Record the failure and continue with the others. |
| Embedding or loading fails before cleanup | Older points are not deleted, so the earlier generation remains. If loading was already in progress, some existing chunks may have been overwritten with newer points. Record the failure, continue with other TRs, and report failed TRs at the end. |

> **Independent processing per TR.** Prepare embeddings for each TR, load new points, and then remove its stale ones. Loading and cleanup are separate requests, not a transaction that rolls back a partial load. A failure for one TR does not stop work on the others.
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
| Scope | Identify Section, TSTable, and TSFigure nodes in the target (spec, release) through `belongsToSpec`. |
| Existing nodes | Delete Section, TSTable, and TSFigure nodes and their relationships in the target scope prepared in §3.2. |
| New nodes | Load nodes and relationships from parse outputs created and checked before deletion. |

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

> **Replacement in TS-2/TR-2 and upsert in CR-2.** A TS or TR version update may add, remove, or renumber sections. Load the new points first, then remove the old points absent from the new generation within the target scope. Successful cleanup removes points present only in the older version. CR-2 uses the same chunkId-based upsert as Phase 10 Task 4.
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
| V-4 | Cross-pipeline prerequisites | CR requires completed Phase 10 and TS-1. TR requires completed TS-1. | Refuse to run and identify the prerequisite pipeline. |
| V-5 | Vector space compatibility | If the run includes TS-2, CR-2, or TR-2. Compare the dimension of the encoder declared for the collection name with the actual dimension reported by the vector database. | Refuse if the declaration is missing, dimensions differ, or the vector database is inaccessible. If the collection does not yet exist, record that there is no comparison to make and pass. |
| V-6 | TRImpact CSV exists | Before running the TR pipeline | Stop the pipeline and report the CSV path. |
| V-7 | FTP or Portal connectivity | Collection tasks (TS-0, CR-0, or TR-0) | Refuse to run and report the connection issue. |

> V-4 is new to Phase 11. Phase 10 has no cross-pipeline dependencies, whereas Phase 11 has dependencies between three pipelines.
>

> **V-5 does not read state records.** A model name in state does not prove which vectors are stored. State changes only after the vector task completes. Relying on stale state could leave all vector tasks blocked by V-5. Instead, V-5 compares the declared encoder for the collection name with the collection in the vector database. Identical dimensions alone do not prove the models match. The vector loading task selects its encoder from the same collection declaration.
>

#### Boundary between V-4 blocking and CR-1/TR-1 missing-section warnings

Audit round 3 identified the apparently conflicting hard and soft dependencies. They apply **at different stages**.

| Stage | Rule | Reference |
| --- | --- | --- |
| Pipeline preflight (V-4) | **Refuse to run** when there is no evidence that TS-1 completed. A hard failure means `ts_pipeline.state` has no `task_ts1.status==COMPLETED` entry for at least one TS in scope. | §0.4 requires completed TS-1 for CR/TR pipelines. |
| Individual task during CR/TR execution (§3.5 and §3.8) | TS-1 has completed globally (V-4 passed), but one `sectionId` is absent from the KG. **Skip the relationship and warn.** | §3.5 skips modifiesSection if its Section node is missing. |

**Rule R-V4-SOFT**

1. V-4 passes when `ts_pipeline.state` contains **at least one** `task_ts1.status==COMPLETED` entry. Otherwise, refuse to run.
2. After V-4 passes, a missing individual `sectionId` during CR-1 or TR-1 produces a warning and count, and skips that relationship. Valid causes include a CR referring to a specNumber outside the TS scope checked at V-4 (such as a TS outside Phase 3) or an old section number no longer present after TS-1 renumbering.
3. Record the total number of such warnings and top-K examples (`sectionId` and `tdocNumber`) in `missing_section_warnings` in `validation_report.json`. If the count exceeds the threshold (5% by default), mark the final status `PARTIAL`.
4. The `--strict-section-binding` option lets an operator turn a missing-relationship warning into a hard failure. It defaults to off.

This distinction explains why §0.4 blocks execution while §3.5 can issue a warning.


> V-7 is a new check for the collection tasks.
>

> **Validation mode.** Follow Phase 10 §4.1. Report expected results without changing the KG or vector database. Collection tasks TS-0, CR-0, and TR-0 scan FTP or the Portal, without downloading files. Each of the three pipelines can run in validation mode independently.
>
- **Details for --auto**

| Pipeline | Automatic detection |
| --- | --- |
| TS --auto | (1) Scan FTP for the latest versions of all Phase 3 TSs in scope. (2) Compare against state to list changed TSs. (3) Run TS-0 (download), TS-1 (KG), and TS-2 (VDB). Report “no changes” and exit if none are found. |
| CR --auto | (1) Check which meetings Phase 10 completed are not in Phase 11 CR state (§2.3). (2) For unprocessed meetings, run CR-0 (collection), CR-1 (KG), and CR-2 (VDB). Report “nothing to process” and exit if all were processed. |
| TR --auto | (1) Scan FTP for the latest TR versions and new TRs. (2) Compare against state to list updates and additions. (3) Warn that a new TR requires an update to the TRImpact CSV and wait for the operator. (4) After confirmation, run TR-0 (download), TR-1 (KG), and TR-2 (VDB). Report “no changes” and exit if none are found. |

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
| run_id | String | `{date}_{pipeline}_{targetID}` (for example, "20260320_TS_38.401") |
| pipeline | String | "ts" / "cr" / "tr" |
| target | String | Target identifier (for example, "38.401 (j10→j20)", "RAN3#123", or "38.743") |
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

> **Failure during vector replacement.** TS-2 and TR-2 load new points first. Cleanup removes earlier points absent from the new generation. An embedding failure writes nothing. A failure during loading may leave some existing chunks overwritten with new points, and a cleanup failure may leave old and new points together. Existing points are not purged before loading new ones. A rerun overwrites matching chunks with deterministic IDs and runs cleanup again.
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
| S-TR-3 | TRImpact relationships created | TRs listed in the TRImpact CSV have TRImpact nodes and relationships. |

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
| CQ-TR-K2 | Check TRImpact relationships. | TRs listed in the TRImpact CSV have hasTRImpact relationships. |
| CQ-TR-K3 | Check impactsSpec relationships. | TRImpact nodes have impactsSpec relationships. |
| CQ-TR-K4 | Check for duplicate TRs. | At most one TechnicalReport node exists for each trNumber. |

**TR vector database**

| CQ | Purpose | Expected result |
| --- | --- | --- |
| CQ-TR-V1 | Count points in the selected TR. | Filtering on `trNumber` returns > 0 points for the TR. |
| CQ-TR-V2 | Check required metadata. | All points for the selected TR have trNumber and trSectionId. |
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
| E-6 | TR | Process split annex files. | Not applicable in RAN3 (Phase 9 §2.2). If a future TR has split annexes, parse the main document and annex files and combine the results. |
| E-7 | Shared | Actual vector dimension differs from that of the declared encoder. | V-5 refuses to run. |
| E-8 | Shared | Run the TR pipeline before TS-1 completes. | V-4 refuses to run and directs the operator to complete TS-1. |
| E-9 | TS | TS-2 fails during loading or cleanup. | Existing points remain and the TS result is not empty. Rerun to complete replacement. |
| E-9a | TS | TS-1 deletes KG nodes successfully but fails to load. | Try to restore from the pre-deletion snapshot (§3.2) and check the actual outcome. The next TS-1 run merges and reconnects pending external edges. Rerunning CR or TR alone does not restore legacy section references. |
| E-10 | Shared | Run validation mode. | KG and vector database state remain unchanged. Collection scans FTP or the Portal without downloading. Report only expected results. |

---

## Comparing the implementation with the source contract

The notes below distinguish the initial design from the current implementation. Descriptions of the execution sequence and failure handling follow current code. Collection validates and extracts files in a temporary location before replacing inputs. It keeps previous inputs if the document body is missing or extraction fails. State, history, and reports are written by replacing temporary JSON files. A dry run does not write logs, history, or state. Loading and cleanup do not start if the number of embedding responses differs from the number of chunks. WG-specific path, collection, and state defaults are applied before explicit overrides.

The current implementation has 27 CQs. Five idempotence CQs are not implemented. Individual CQ decisions and ontology rules remain in effect, as does the existing SKIP aggregation policy. Full completion requires at least one actual non-SKIP result, zero non-SKIP FAIL results, a saved report, and a successful checker exit. When TSs or TRs return mixed results, record completion only for the targets that passed. Keep the existing aggregate CR check. The state baseline, 15 historical records, separate TR verification file, and current Qdrant read checks are distinct. This review did not rerun live collection, loading, or CQs.

The implementation matches the R-V4-SOFT design requirement of at least one complete TS-1 entry. It does not implement missing_section_warnings, the 5% PARTIAL threshold, or strict-section-binding. The proposed TR scope_trs and dedicated FTP field, the contrast between single-version scope and later release-aware support, and the ordering of deletion and new-generation loading remain review topics. The configuration has 24 TSs and Phase 7 has 23 published versions because 38.475 is a draft. Run the current TS validation separately with `--task 3`, using explicitly supplied TS numbers or the configured TS scope. A CLI lock serializes runs for the same user, checkout path, and WG. Other checkouts and direct task or loader calls are outside that lock. Source synchronization rollback, partial upsert rollback, and a unique run identifier per invocation are separate review topics.

The current TR collection targets explicitly supplied TR numbers, or numbers already registered in state if none are supplied. This is distinct from the D-TR-4 design, which would discover unlisted TRs across FTP. An empty target list and empty state yield zero retrieval targets, so they do not count as collecting a new TR or passing a CQ.

Current automatic collection retries downstream tasks by recollecting TSs or TRs that are not marked `completed` in state, even if the remote version is unchanged. Completion requires processing the tasks for each target, evaluating CQs, closing the validation connection, and saving the report. This retry path is separate from a rollback of source synchronization, KG deletion, and vector upsert together.
