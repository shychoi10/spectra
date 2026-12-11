# Phase-11: RAN2 TS, TR, and CR Updates

**English** · [한국어](../../../../../../../tsg/RAN/formal/RAN2/phase-11/design-spec/TS_TR_CR_update.md)

## Step-0 Background

### 0.1 Problem Definition

RAN2 Phase-11 has **three independent pipelines for TS, CR, and TR** alongside the Phase-10 meeting pipeline. Phase-10 updates meeting-scoped TDoc, Resolution, and Meeting records. Phase-11 detects changes in official 3GPP TS, CR, and TR documents, collects their files, and updates the knowledge graph and vector database.

> The baseline measurements below refer to Appendix A of the corresponding phase. See [P3-V01] for sections, [P4-V04] for CRs, [P7-V05] for TS section vectors, [P8-V01] for CR vectors, and [P9-V04] for TR section vectors. Check the corresponding appendix for its latest measurements.
>

| Phase | Role | Execution |
| --- | --- | --- |
| Phase-0 RAN2 | Collect TS, CR, and TR files | Manual initial build |
| Phase-3 RAN2 | Load TSs in Phase-3 §2.1 into Neo4j | Manual rerun |
| Phase-4 RAN2 | Load CRs in Phase-4 Appendix A into Neo4j | Manual rerun |
| Phase-5 RAN2 | Load TRs in Phase-5 §2.1 into Neo4j | Manual rerun |
| Phase-7 RAN2 | Load TS sections into Qdrant (WG TS Section VDB, [P7-V05]) | Manual rerun |
| Phase-8 RAN2 | Load CR body text into Qdrant (WG CR Chunk VDB, [P8-V01]) | Manual rerun |
| Phase-9 RAN2 | Load TR sections into Qdrant (WG TR Section VDB, [P9-V04]) | Manual rerun |
| **Phase-11 RAN2** | **Coordinate incremental updates across the preceding graph and vector stages in three independent pipelines** | — |

> Phase-11 RAN2 has three independent pipelines, each with three tasks. Select RAN2 in the shared pipeline with `--config RAN2/pipeline_config.json`.
>

### 0.2 Key RAN2 Phase-11 Settings

| Setting | RAN2 |
| --- | --- |
| TS scope | 37.324, 38.300·304·305·306·314·321·322·323·331·340·351·355·391 |
| TR scope | 38.744·804·822·825·832·835·836·874 |
| CR scope | Explicit release list in `phase11.cr.releases`. When omitted, use Rel-15 and later releases discovered by the crawler. The historical baseline covered Rel-15–19. |
| Neo4j URI | **Neo4j KG URI** |
| Qdrant collections | **WG TS Section VDB / WG CR Chunk VDB / WG TR Section VDB** |
| Meeting FTP base shared with Phase-10 | **`https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/`** (`WG2_RL2/` for short) |
| Specification archive FTP base for Phase-11 | **`https://www.3gpp.org/ftp/Specs/archive/38_series`** (`archive/38_series/` for short. The 37 series uses `archive/37_series/`.) |
| CR Portal crawler | Phase-0 CR crawler |
| Phase-3–9 helper scripts | RAN2 parser and loader scripts in `ts-parser`, `neo4j`, `qdrant`, `cr-parser`, and `tr-parser` |
| TS inputs | TS DOCX input directory |
| TR inputs | TR DOCX input directory |
| Raw CR CSV inputs | Raw CR CSV directory |
| TRImpact CSV | **RAN2/tr_impact_mapping.csv (8 TRs / 16 mappings)** |
| Phase-10 state file | Phase-10 incremental state file |
| Phase-11 state file | Phase-11 state file |
| Log root | RAN2 Phase-11 log directory |

**Schema**. The graph uses the Neo4j labels `Spec`, `Section`, `CR`, `CRPack`, `TechnicalReport`, and `TRImpact`, and the relationships `HAS_SECTION`, `BELONGS_TO_SPEC`, `modifiesSection`, `impactsSection`, `impactsSpec`, and `hasTRImpact`.

### 0.3 Architecture

```
+-----------------------------------------------------------------------+
|                        Phase-11 RAN2 Pipelines                        |
|                                                                       |
| TS pipeline             CR pipeline            TR pipeline            |
|                                                                       |
| TS-0 Collect           CR-0 Collect            TR-0 Collect           |
| TS-1 Load KG           CR-1 Load KG            TR-1 Load KG           |
| TS-2 Load VDB          CR-2 Load VDB           TR-2 Load VDB          |
|                                                                       |
| TS-0 → FTP             CR-0 → Portal + FTP     TR-0 → FTP             |
| TS-1 → Neo4j (P-3)     CR-1 → Neo4j (P-4)      TR-1 → Neo4j (P-5)     |
| TS-2 → Qdrant (P-7)    CR-2 → Qdrant (P-8)     TR-2 → Qdrant (P-9)    |
|                                                                       |
+-----------------------------------------------------------------------+
```

The design invokes the RAN2-specific subprocess script for each task’s corresponding phase.

### 0.4 Pipeline Dependencies

| Pipeline | Prerequisite | Why |
| --- | --- | --- |
| TS | A Spec node created by RAN2 Phase-1 or Phase-3 | TS-1 needs it to create HAS_SECTION relationships |
| CR | RAN2 Phase-10 Task 2 and TS-1 completed | CR-1 needs Section nodes to create modifiesSection relationships. Phase-10 Task 2 creates the CR TDoc nodes. |
| TR | TS-1 completed | TR-1 needs Section nodes to create impactsSection relationships |

### 0.5 Prerequisites

> RAN2 Phase-11 incrementally updates an existing build. Build the initial RAN2 baseline in Phases 0–9. Appendix A records the development baseline in Neo4j and Qdrant.
>

### 0.6 Terminology

This phase introduces no new terms.

### 0.7 Original Scope Exclusions

| Exclusion | Reason |
| --- | --- |
| Meeting pipeline | Covered by RAN2 Phase-10 |
| Initial full build | Covered by RAN2 Phases 0–9 (see Appendix A) |
| TS and TR multi-version management | The initial design updated only the latest copies. See §3.3 for release-aware extensions. |
| Other WGs | Covered in their respective specifications |
| Converting TRImpact mappings into source-supported claims | The [shared evidence contract](../../../../../build/standards/tr_source_evidence_contract.md) governs current CSV claims. Keep the TSG_RAN mappings separate from the five-WG denominator. |
| Parallel pipeline execution | A future extension |

---

## Step-1 Goals and Scope

### 1.1 Operational Goals

Apply the shared operational goals O-1 through O-5.

### 1.2 Operating Scenarios by Pipeline

The scenario families are TS-A/B/C, CR-A/B, and TR-A/B/C/D, with the scopes below.

**TS pipeline**. See the `scope_specs` list in §0.2.

| Item | Description |
| --- | --- |
| Trigger | New 3GPP release or an update to an existing TS in FTP `archive/38_series/` or `archive/37_series/` |
| Work unit | One TS or the full scope_specs list in §0.2 |
| Prerequisite | A `Spec` node for each target TS. Appendix A records their presence in the RAN2 development graph. |

**CR pipeline**. Use the configured release range.

| Item | Description |
| --- | --- |
| Trigger | After RAN2 Phase-10 completes |
| Work unit | One meeting in RAN2#{N} format or an entire release |
| Prerequisite | RAN2 Phase-10 Task 2 and TS-1 completed |
| Baseline | CR [P4-V04] from the RAN2 Phase-4 batch load (see Appendix A) |

**TR pipeline**. See the `scope_trs` list in §0.2.

| Item | Description |
| --- | --- |
| Trigger | A new TR publication or status change |
| Work unit | One TR or the full scope_trs list in §0.2 |
| Prerequisite | TS-1 completed |

### 1.3 Scope Boundaries

This phase covers incremental updates across three pipelines for TS, CR, and TR. Phase-10 covers meetings, and the earlier phases provide the initial build.

---

## Step-2 Configuration Management

Reuse the `phase11` section of the RAN2 Phase-10 pipeline_config.json file. The Phase-11 code in `core/config_ext.py` accepts its path through `--config` and reads both the Phase-10 base configuration and Phase-11 extensions.

### 2.1 Required pipeline_config.json Fields

The example below uses ellipses and descriptions in place of complete values.

`phase11.ts.scope_specs` must be a list of unique, nonblank strings. An explicitly empty list keeps the scope empty. The loader rejects malformed values while reading the configuration.

```text
{
  "scope": { "wg": "RAN2", ... },
  "neo4j": { "uri": "Neo4j KG URI", ... },
  "qdrant": {
    "host": "localhost",
    "port": 6333,
    "collections": {
      "tdoc_chunks": "ran2_tdoc_chunks",
      "ts_sections": "ran2_ts_sections",
      "cr_chunks": "ran2_cr_chunks",
      "tr_sections": "ran2_tr_sections"
    }
  },
  "ftp": { "base_url": "https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/", ... },
  "phase11": {
    "ts": {
      "scope_specs": ["37.324","38.300","38.304","38.305","38.306",
                      "38.314","38.321","38.322","38.323","38.331",
                      "38.340","38.351","38.355","38.391"],
      "docx_input_dir": "(TS DOCX input directory)",
      "ftp_root_url": "https://www.3gpp.org/ftp/Specs/archive/38_series"
    },
    "cr": {
      "csv_dir": "(raw CR CSV directory)",
      "docx_input_dir": "data/corpus/tsg/RAN/formal/change-requests/{WG}/derived",
      "portal_url": "https://portal.3gpp.org/ChangeRequests.aspx",
      "tsg_ftp_url": "https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/",
      "crawler_script": "(Phase-0 CR crawler path)"
    },
    "tr": {
      "scope_trs": ["38.744","38.804","38.822","38.825","38.832","38.835","38.836","38.874"],
      "docx_input_dir": "(TR DOCX input directory)",
      "tr_impact_csv": "(TR Impact CSV path)",
      "ftp_root_url": "https://www.3gpp.org/ftp/Specs/archive/38_series"
    },
    "state_file": "(Phase-11 state file path)"
  }
}
```

> The design specifies `ftp_root_url` for TS and TR, `crawler_script` for CR, `releases` for the CR collection range, and `scope_trs` for the TR scope. Use configuration to select the WG. The modeled default for missing fields comes from `Phase11Config`. When `releases` is omitted, collect all releases at or above Rel-15 that the crawler discovers, without hardcoding a closed list. See the implementation comparison below for differences.
>

### 2.2 Additional Execution Options

| Option | Scope | Description |
| --- | --- | --- |
| `--config PATH` | Shared | Select the RAN2 Phase-10 pipeline_config.json path |

### 2.3 Additional State Fields

The Phase-11 state file retains the RAN2 processing state.

| Category | Pipeline | Key | Example |
| --- | --- | --- | --- |
| Processing history | TS | `ts_state[specNumber]` | `{version: "j00", completed_tasks: [1,2], completed_at: "2026-04-10T..."}` |
| Processing history | CR | `cr_state[meetingId]` | `{completed_tasks: [1,2], cr_count: 123, completed_at: ...}` |
| Processing history | TR | `tr_state[trNumber]` | `{version: "j01", completed_tasks: [1,2], completed_at: ...}` |

### 2.4 Change Detection

Use the mechanisms identified as D-TS-1–4, D-CR-1–4, and D-TR-1–5. The RAN2 configuration sets the FTP roots and TRImpact CSV path.

---

## Step-3 Task Definitions

The nine tasks, TS-0–2, CR-0–2, and TR-0–2, define the responsibilities, inputs, outputs, and failure handling for the RAN2 implementation.

### 3.1 Task Mapping to RAN2 Scripts

| Task | Invocation | RAN2 implementation | Notes |
| --- | --- | --- | --- |
| TS-0 | FTP scan with requests and BeautifulSoup | Shared FTP scanner | Configuration sets the FTP root |
| TS-1 | subprocess | Phase-3 TS parser and Neo4j loader | WG selection (`config.base.wg == "RAN2"`) |
| TS-2 | subprocess | Phase-7 TS section parser and Qdrant loader | `WG TS Section VDB` collection |
| CR-0 | importlib | Phase-0 CR crawler and requests for TSG FTP | `phase11.cr.releases` filters releases. When omitted, use discovered Rel-15 and later releases. |
| CR-1 | subprocess | Phase-4 CR parser and Neo4j loader | |
| CR-2 | subprocess | Phase-8 CR chunk parser and Qdrant loader | `WG CR Chunk VDB` collection |
| TR-0 | FTP scan with requests and BeautifulSoup | Shared FTP scanner | |
| TR-1 | subprocess | Phase-5 TR parser and Neo4j loader | |
| TR-2 | subprocess | Phase-9 TR chunk parser and Qdrant loader | `WG TR Section VDB` collection |

> **Design rule**. Tasks select the paths above when `core/config_ext.Phase11Config.base.wg` is "RAN2". The pipelines share a codebase and route by WG.
>

### 3.2 Replacement Scope Per TS or TR

Each TS or TR is replaced independently. The graph deletes and reloads the selected records. The vector database writes the new generation and then removes stale points. This is the intended scope of replacement, not a transaction across the graph, vectors, and source files.

### 3.3 Repeatable Loading

- KG (TS-1) uses release-aware updates. It identifies the release from the cover page, uses the major version as a fallback, and rejects drafts, downgrades, and unknown versions. It synchronizes source files for the release and removes old DOC files together with their corresponding `derived` conversions, since the parser reads both locations. It then reruns full release-aware Phase-3 parsing and replaces Section, TSTable, and TSFigure records only for the selected specification and release, using `BELONGS_TO_SPEC` and `specRelease`. Before deletion, it saves external relationships such as modifiesSection, impactsSection, and email Phase-3 ANCHORS to `ts1-edge-capture/{spec}_{release}.pending.json`, then reconnects them and removes the pending file. A later run also reconnects edges left by a failure after deletion. Rerunning CR-1 and TR-1 alone cannot recover them because Phase-4 JSON-LD uses legacy section IDs. Edges to removed or renumbered clauses are dropped and reported. Missing start nodes and label mismatches are counted as unlinked. If a pending file is unreadable, that specification fails before deletion. Multiple ANCHORS between the same message and clause retain the email loader’s `context_chunk_id` and `entity_URI` MERGE keys.
- KG (CR-1 and TR-1) uses MERGE keys crPackId, tdocNumber, trNumber, and trImpactId.
- VDB (TS-2) filters by `specNumber` and `must_not releaseAware`. It upserts new points first, then deletes only legacy points absent from the new generation. It begins no writes if any embeddings fail. The filter preserves additive release-aware points. To update those points, rerun the Phase-7 release grouping parser and release point loader separately.
- VDB (TR-2) filters by `trNumber` and `must_not releaseAware`. It upserts new points first, then removes legacy points absent from the new generation.
- VDB (CR-2) upserts by chunkId.

---

## Step-4 Execution Controls

### 4.1 Preflight Checks (V-1–V-7)

The design runs seven checks using the configuration selected by `--config`, including the Neo4j URI and RAN2 collection names. The development configuration used port 7688.

| ID | Check | RAN2 behavior |
| --- | --- | --- |
| V-1 | Neo4j and Qdrant connectivity | Check the Neo4j KG URI and the existence of all four RAN2 collections |
| V-2 | TS and TR numbers in the configured RAN2 scope | Validate scope_specs and scope_trs against Phase-3 §2.1 and Phase-5 §2.1, respectively |
| V-3 | Prerequisite tasks complete | Read the RAN2 Phase-11 state_file |
| V-4 | Inter-pipeline prerequisites | Read the RAN2 Phase-10 state when config.base.wg == "RAN2" |
| V-5 | Vector collection dimensions match the declared encoder | When a run includes a vector task, compare the live dimensions of `ran2_ts_sections`, `ran2_cr_chunks`, and `ran2_tr_sections` against `embedding_registry` |
| V-6 | TRImpact CSV exists | Check tr_impact_mapping.csv in the TR input directory |
| V-7 | FTP and Portal access | Use the WG2_RL2 base when selecting the WG URL |

### 4.2 Execution Outputs

Find the execution outputs at the documented paths below.

| Output | Path |
| --- | --- |
| Run directory | `{YYYYMMDD}_{PIPELINE}_{TARGET}/` under RAN2 Phase-11 logs |
| pipeline.log | In the run directory |
| validation_report.json | In the run directory |
| update_history.json (cumulative) | In the RAN2 Phase-11 log directory |

> Store RAN2 logs in the dedicated Phase-11 subdirectory.
>

### 4.3 Failure Handling

A failed task remains incomplete in state_file. The next run resumes from the failed task.

---

## Step-5 Validation

### 5.1 Validation Goals

Apply validation goals G-1 through G-6.

### 5.2 Success Criteria

Apply S-TS-0–3, S-CR-0–3, and S-TR-0–3 to the RAN2 scopes.

### 5.3 Validation Queries (CQs)

The design lists TS, CR, TR, and idempotency CQs. Collection names come from the configuration. See the implementation comparison below for coverage.

**TS Pipeline CQs**

| CQ | Purpose | Cypher / Qdrant |
| --- | --- | --- |
| CQ-TS-C1 | Downloaded files exist | `{spec}/*.docx` exists under the TS input directory |
| CQ-TS-C2 | Version matches the latest one | The version in the DOCX filename matches the latest FTP version |
| CQ-TS-K1 | Section count | `MATCH (s:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: $spec}) RETURN count(s)` > 0 |
| CQ-TS-K2 | Hierarchy integrity | Each section has a parentSection except when level=1 |
| CQ-TS-K3 | Unique sections | No sectionId group has more than one row |
| CQ-TS-K4 | TSTable to Section relationship | Every TSTable has tableInSection |
| CQ-TS-K5 | TSFigure to Section relationship | Every TSFigure has figureInSection |
| CQ-TS-V1 | Point count | `WG TS Section VDB` filtered by `specNumber == $spec` has count > 0 |
| CQ-TS-V2 | Required metadata | The payload includes sectionId and specNumber |
| CQ-TS-V3 | No orphan points | VDB sectionId ⊆ KG Section.sectionId |

**CR Pipeline CQs**

| CQ | Purpose | Cypher / Qdrant |
| --- | --- | --- |
| CQ-CR-C1 | DOCX files exist | `{tdoc}.docx` exists in the CR DOCX input directory in §2.1 |
| CQ-CR-C2 | Collection coverage | Compare successful downloads with cr_list.csv, accounting for files absent from FTP |
| CQ-CR-K1 | Extended CR properties | At least one CR from the target meeting included in a CRPack has reasonForChange. Return SKIP if no CRPack includes a CR from that meeting. Phase-4 parses CR forms from the TSG packs, so CR nodes from meeting TDoc lists alone are outside the denominator. |
| CQ-CR-K2 | modifiesSection | CRs with clausesAffected have a modifiesSection relationship |
| CQ-CR-K3 | CRPack nodes | Check for the target meeting's CRPack nodes when applicable |
| CQ-CR-V1 | CR point count | `WG CR Chunk VDB` collection count > 0. This design allows a collection-wide count when payloads cannot be filtered by meetingId, as in the RAN2 Phase-10 V3 failure case. |
| CQ-CR-V2 | Required metadata | The payload includes tdocNumber |

**TR Pipeline CQs**

| CQ | Purpose | Cypher / Qdrant |
| --- | --- | --- |
| CQ-TR-C1 | DOCX exists | `{tr}/*.docx` under the TR input directory |
| CQ-TR-C2 | Version matches the latest one | DOCX version matches the latest FTP version |
| CQ-TR-C3 | Detection of new TRs | In --auto mode, report a warning |
| CQ-TR-K1 | TechnicalReport node | Match trNumber and load the required properties |
| CQ-TR-K2 | hasTRImpact relationship | A related record exists for a TR in the CSV |
| CQ-TR-K3 | impactsSpec relationship | TRImpact nodes have impactsSpec relationships |
| CQ-TR-K4 | Unique TRs | No trNumber group contains more than one record |
| CQ-TR-V1 | Point count | `WG TR Section VDB` filtered by `trNumber == $tr` has count > 0 |
| CQ-TR-V2 | Required metadata | The payload includes trNumber and trSectionId |
| CQ-TR-V3 | No orphan points | VDB trNumber ⊆ KG TechnicalReport.trNumber |

**Idempotency CQs in the Design**

| CQ | Purpose |
| --- | --- |
| CQ-IDEM-1 | Section count remains the same after rerunning TS |
| CQ-IDEM-2 | Vector point count remains the same after rerunning TS |
| CQ-IDEM-3 | CR node count remains the same after rerunning CR |
| CQ-IDEM-4 | TechnicalReport count remains the same after rerunning TR |
| CQ-IDEM-5 | Vector point count remains the same after rerunning TR |

The tables count the TS, CR, TR, and idempotency checks separately.

### 5.4 Idempotency Verification

The design compares the graph node and edge counts and vector point counts before and after running the same task twice.

### 5.5 Edge Cases

Apply edge cases E-0a through E-10 to RAN2.

---

## Appendix A — Historical Measurements

> Populate execution measurements after running the implementation. Before a run, record only the RAN2 baseline loaded by Phases 0–9.
>

### A.1 Baseline After RAN2 Phases 0–10

> See Appendix A of each contributing phase for its latest recorded measurements. Referencing those measurements here keeps the phases in sync.

| Item | Value | Evidence |
| --- | --- | --- |
| Meeting nodes | See [P10-V01] | RAN2 Phase-10 |
| Tdoc nodes | See [P1-V01] | RAN2 Phase-1 after the Phase-10 incremental update |
| Spec nodes (14 RAN2 specs plus references to other WGs) | 129 | Spec nodes created by RAN2 Phases 3 and 4. No separate measurement ID was issued by either phase. |
| Section nodes | See [P3-V01] | RAN2 Phase-3 (14 TSs) |
| CR nodes | 34,515 | RAN2 Phase-1 CR type total, without a dedicated Phase-1 measurement ID |
| TechnicalReport nodes | See [P5-V01] | RAN2 Phase-5 |
| Resolution nodes | See [P10-V04] | RAN2 Phase-10 |
| Qdrant `ran2_tdoc_chunks` | See [P6-V11] | RAN2 Phase-6 |
| Qdrant `ran2_ts_sections` | See [P7-V05] | RAN2 Phase-7 |
| Qdrant `ran2_cr_chunks` | See [P8-V01] | RAN2 Phase-8 |
| Qdrant `ran2_tr_sections` | See [P9-V04] | RAN2 Phase-9 |
| TS inputs | 14 DOCX files | TS DOCX input directory with a subdirectory per spec |
| TR inputs | 8 DOCX files | TR DOCX input directory with a subdirectory per TR |
| CR cr_list.csv total | 4,477 rows | Rel-15 1,055 + Rel-16 1,103 + Rel-17 1,085 + Rel-18 964 + Rel-19 270 |
| Extracted CR DOCX files | 7,480 | CR DOCX input path (see §2.1) |
| TRImpact CSV entries | 16 | 8 TRs |

### A.2 Section per TS (Baseline, Phase-3 RAN2)

| specNumber | Section count |
| --- | --- |
| 37.324 | 53 |
| 38.300 | 603 |
| 38.304 | 90 |
| 38.305 | 546 |
| 38.306 | 126 |
| 38.314 | 73 |
| 38.321 | 326 |
| 38.322 | 103 |
| 38.323 | 135 |
| 38.331 | 1,470 |
| 38.340 | 66 |
| 38.351 | 61 |
| 38.355 | 137 |
| 38.391 | 45 |

> See Phase-3 Appendix A [P3-V01] for the section total, according to the aggregation rule in §3.3 #1.

### A.3 Recorded RAN2 Phase-11 Runs

> The audit compared three run IDs in `logs/tsg/RAN/formal/RAN2/phase-11/update_history.json` and the reports in `logs/tsg/RAN/formal/RAN2/phase-11/20260410_TS_38_391/validation_report.json` and `logs/tsg/RAN/formal/RAN2/phase-11/20260410_TR_38_744/validation_report.json`. A subsequent `20260612_TR_38_744` entry brought the historical total to four. The CR dry run generated no validation report.

**TS Pipeline (38.391, End-to-End Run of One TS)**

| Task | Status | Measurement |
| --- | --- | --- |
| TS-0 | SUCCESS | Downloaded and placed 1/1 files |
| TS-1 | SUCCESS | Section 45→46, TSTable 3→3, TSFigure 10→10 |
| TS-2 | SUCCESS (separate rerun) | VDB 30→31 points (`ran2_ts_sections`) |
| CQ (full run) | **9/10 PASS** (`update_history.json`) | The audit could not identify the one failing check because the separate TS-2 rerun replaced the validation report |
| CQ (separate TS-2 rerun) | **3/3 PASS** | `validation_report.json` records V1=31, V2 no missing metadata in the sample, and V3 no orphans |

**TR Pipeline (38.744, AI/ML Mobility)**

| Task | Status | Measurement |
| --- | --- | --- |
| TR-0 | SUCCESS | Downloaded and placed the input |
| TR-1 | SUCCESS (separate rerun, after `NO_DATA` in the initial full run) | TechnicalReport MERGE and 2 TRImpact records (38.331 and 38.300) |
| TR-2 | SUCCESS (baseline) | No points added. `ran2_tr_sections` retained the Phase-9 load. |
| CQ (full run) | **10/10 PASS** (`update_history.json`) | |
| CQ (separate TR-1 rerun) | **4/4 PASS** | `validation_report.json` records K1 complete, K2=2, K3=2, and K4=1 |

**CR Pipeline (RAN2#131, Dry Run)**

| Item | Value |
| --- | --- |
| CR-0 dry run | Detected 155 CRs by filtering cr_list.csv for RAN2#131. All had `dry_run: true`. |
| CR-1 / CR-2 | `steps_completed=[]`, with no actual loading |
| CR baseline (RAN2 Phases 4 and 8) | See Appendix A.1 for CR [P4-V04] and `ran2_cr_chunks` [P8-V01] |
| CQ | **N/A** (`update_history.json.cq_result="N/A"`, with no `validation_report.json`). A write run and its CQ evaluation were not part of this result. |

### A.4 Fixed Trailing-Zero Handling in RAN2 Phase-3

The earlier RAN2 Phase-3 parser dropped trailing zeros in specNumber and stored `38.300` as `38.3`, `38.340` as `38.34`, and `37.320` as `37.32`. CQ-TS-K1 reported zero sections for those three specifications.

The migration applied the `SPEC_ABBREV` mapping and corrected the loader. See the Phase-11 README for follow-up. The audit verified one end-to-end run for TS 38.391 (cq_result `9/10 PASS`, plus TS-2 rerun `3/3 PASS`), one for TR 38.744 (cq_result `10/10 PASS`, plus TR-1 rerun `4/4 PASS`), and a RAN2#131 CR dry run (cq_result `N/A`). Three run IDs in `logs/tsg/RAN/formal/RAN2/phase-11/update_history.json` and two `validation_report.json` files support those results. An earlier statement of 227/227 checks passing across all 14 TSs did not match this evidence and was withdrawn. The migration combined duplicate Spec nodes. The audit did not record complete runs across 14 TSs × 10 CQs (140) or 8 TRs × 10 CQs (80).


## Comparison of Current Implementation with Original Design

The sections above preserve the original design. TS and TR collection validates and extracts to a staging directory before publishing inputs. If the archive has no required content or extraction fails, existing inputs remain. State, history, and reports are saved through atomic replacement of temporary JSON files. A dry run writes no logs, history, or state. If the number of returned embeddings does not match the number of chunks, loading and cleanup do not start. Configuration applies WG-specific path, collection, and state defaults before explicit overrides.

The implementation has 28 CQs: 11 TS checks, 7 CR checks, and 10 TR checks. The five idempotency CQs in the design are not implemented. Individual CQ decisions, ontology, and SKIP aggregation rules are unchanged. Recording a completed write requires nonempty CQ results with no FAIL outside SKIP, successful validation connection shutdown, and a saved report. For mixed TS or TR results, only passing targets are completed. CR retains its existing scope-wide decision. The documentation distinguishes the seven historical CR checks from fixed SKIP results in current code and notes when a per-check report is absent. This review did not rerun collection, loading, or CQs.

The implementation differs from §2.1 for TR scope_trs and the dedicated FTP field. Other differences under review include latest-only scope in §0.7 compared with the release-aware extension in §3.3, and per-TS atomicity compared with separate source synchronization, graph deletion, and upserts. This record does not assert implementation of the TS and meeting dependencies, concurrent execution, run identification, or rollback described in the design.

Automatic collection now retries TS and TR targets whose state is not `completed`, even when their upstream versions are unchanged. A target is marked complete after its tasks and CQ checks succeed, the validator closes its connections, and the report is saved. Retry is distinct from rolling back source synchronization, graph deletion, and vector upserts together.
