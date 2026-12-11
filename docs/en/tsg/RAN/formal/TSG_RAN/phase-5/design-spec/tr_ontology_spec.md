# Phase 5: TSG_RAN TR ontology and metadata loading

**English** · [한국어](../../../../../../../tsg/RAN/formal/TSG_RAN/phase-5/design-spec/tr_ontology_spec.md)

The counts in this specification describe development inputs and measurements. Build the TR scope you have selected locally using the procedure in the [Phase 5 guide](../README.md).

## Step 1: Domain and scope

### 1.1 Domain

Load release and status metadata for TSG RAN plenary study Technical Reports (TRs in the 38.8xx and 38.9xx series). TSG_RAN is a sixth KG target alongside the five NR working groups, RAN1 through RAN5.

### 1.2 Scope and difference from RAN1–5

Use the shared `TechnicalReport` and `Release` classes and the `TARGET_RELEASE` relation in `ontology/schema/tdoc-ontology.ttl`. This document defines how the shared schema is used, which instances are produced, and how evidence supports candidate `TRImpact` decisions. Phase 9 stores section text in Qdrant.

> The RAN1–5 WG routes run Phases 1–11. The TSG_RAN target covers only TR metadata in Phase 5 and TR body retrieval in Phase 9.

### 1.3 Data sources

| Stage | Path | Recorded artifacts |
|---|---|---|
| Source | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/source` | 20 originals (10 ZIP, 3 DOC, 7 DOCX) |
| Derived | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/derived` | 13 extracted files (3 DOC, 10 DOCX) |
| Parser input | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` | 10 DOCX |

---

## Step 2: Instantiate the shared ontology subset

The `neo4j-tdoc-tsgran` instance on Bolt port 7692 creates the following nodes and relationships. All elements use the shared ontology without a new schema.

| Element | Source class or relation | Instances in the recorded run |
|---|---|---|
| `TechnicalReport` | Shared class | 10 |
| `Release` | Shared class | 7 (Rel-14–20) |
| `TARGET_RELEASE` (TR to Release) | Shared relation | 10 |
| `TRImpact` | Shared class (evidence-linked, §3.2) | 121 |
| `Spec` (abstract hub) | Shared class, number only | 45 |
| `HAS_TR_IMPACT` / `IMPACT_OF_TR` (TR and TRImpact) | Shared relations | 121 / 121 |
| `CANDIDATE_IMPACTS_SPEC` (TRImpact to Spec) | Shared candidate relation | 121 |

- Core properties include `trNumber` (for example, `38.811`), `trTitle`, `trVersion`, `trStatus`, `scope`, and `conclusions`. Release is represented by `TARGET_RELEASE`, not a TR property.
- Use `trNumber` to join the graph and vector index (see §4).

---

## Step 3: Keep section text separate and record evidence for TRImpact

### 3.1 No Section nodes in this target

Phase 9 stores section text in Qdrant collection `tsgran_tr_sections`. Joining by `trNumber` retrieves report-level KG metadata. RAN1–5 create Section nodes for TS documents, while this build stores TR text only in the vector index.

### 3.2 Evidence-linked TRImpact layer with fixed rules

The pipeline derives `HAS_TR_IMPACT`, `CANDIDATE_IMPACTS_SPEC`, and `TRImpact` from corpus evidence using fixed rules. Embedding search yields candidates, `05_adjudicate_grounded_impact.py` checks the manifest and input evidence-pack hashes and applies the rules, and scripts load the result. Adjudication makes no runtime language model calls.

**Two-hop corpus grounding ([AGENTS.md §0.5](../../../../../../reference/AGENTS.md)):**

1. **Stage A (03, with 04 reserved for diagnostics).** Search each TR's own impact and conclusion sections and retain their scores. Use their body text to query the five WG collections `ran{N}_ts_sections` with `isLatest`. Collect TS candidates with cosine scores and `chunkId` deterministically, without a raw-score cutoff.
2. **Stage B (05, fixed rule).** Use the z-score written by 03: the cosine score minus the null mean, divided by the null standard deviation. The null is the distribution of scores against the first 1,000 `isLatest` points by ID for that query and collection. Cosine-score baselines vary by query. For each pair of WG and specification, choose its highest-ranked non-generic section as the anchor. Accept a topical candidate when `(convergence≥2 distinct driving TR impact sections and z≥Φ⁻¹(1−1/√M)) or anchor.z≥Φ⁻¹(1−1/M)`, where M is the count of eligible `isLatest` chunks searched by one query (`method.nullModel.familySize` in the pack). These rules select candidates. Calibration of correlations across sections and the overall error rate is separate. Exclude generic framing sections such as Scope, General, Abbreviations, Definitions, References, Introduction, Foreword, Void, and Editor's note as anchors, while retaining substantive sections. Framing sections do not serve as the null because Scope can summarize the topic and match better than body sections (recorded AUC 0.45). Defer a Draft report if all available target spec editions predate its study release. The ten selected TRs, including 38.914 v20.0.0, have `trStatus` Completed.
3. **Stage C (06 and `neo4j/02`).** Serialize edges in the existing TRImpact schema. Preserve `sourceTrSectionId`, `targetChunkId`, `cosineScore`, and `confidence` in `impactDescription`. Identify the raw mapping row using `evidencePath`, `evidenceSha256`, and `evidenceLocator`. Because 7692 has no Phase 3 specification nodes, merge a `specNumber`-only node for each candidate target, consistent with the v4.1 hybrid hub design.

**`impactType` is `TopicalCandidate`.** The second hop searches existing latest TS sections, so its score signals topical relevance rather than an observed editorial result such as NewTS, NewSection, or ExtendSection. The value is a string rather than a constrained SHACL enumeration. `impactsSection` is unset because there are no Section nodes on 7692 and no proven editing location. Save the anchor's section string in `affectedSection`.

The recorded build produced 121 TRImpact instances across ten TRs, 45 number-only Spec nodes, 121 `CANDIDATE_IMPACTS_SPEC` edges, and zero orphans. The generated local file `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/_adjudication_report.md` records rules, evidence for the thresholds, and relationships by report. The report is generated locally and excluded from distribution.

Review the 185 original RAN1–5 assertions against their document evidence. Use confirmed relations for verified editorial impact, and attach candidate status and rationale to the others. The 121 TSG_RAN hits remain retrieval candidates with `evidenceStatus=pending` and `assessmentMethod=two_hop_topical_candidate_pending_source_disposition`. Hashes and JSON pointers trace the existing scores, targets, and descriptions.

**Reconcile recorded candidates.** `06_generate_grounded_jsonld.py --qualify-archived-candidates` serializes candidates from stored mappings into JSON-LD with the original mapping digest. The normal route verifies the completed manifest and all pack digests for a new retrieval run. `02_load_grounded_impact.py` checks that the complete current mapping and JSON-LD agree, records the pre-change state for recovery, and updates its owned relationships in one transaction. Only causally grounded claims that pass source validation use the core `IMPACTS_SPEC` relation or its inverse. The input digest, pre-change state, and readback results go to `logs/common/TSG_RAN/verification/ontology-system-review/topical_reconciliation.json`.

---

## Step 4: Determine release and status from the cover page

- Prefer cover-page version and release. Retain filename-derived values if the corresponding cover fields are absent.
- Use a positive version major as a release only when neither cover nor filename supplies one. A draft with major zero leaves release undetermined by the version alone.
- Recorded mapping: 38.805 Rel-14 (the only pre-NR report), 38.811 Rel-15, 38.807 Rel-16, 38.845 Rel-17, 38.848/38.882/38.893 Rel-18, 38.912/38.913 Rel-19, and **38.914 Rel-20 (6G)**. All ten input editions were approved, with zero drafts.

---

## Step 5: Validation in Phase 9

- `scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py` checks that the Neo4j `TechnicalReport.trNumber` and distinct Qdrant `trNumber` sets agree. The recorded sets each had ten values and zero symmetric difference.
- The instance counts above came from a direct `cypher-shell` measurement. See the [Phase 5 overview](../README.md) and [Neo4j load guide](../step2_neo4j_loading.md).
