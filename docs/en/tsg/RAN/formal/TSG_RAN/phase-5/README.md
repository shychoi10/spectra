# TSG_RAN Phase 5: Build the TR ontology

**English** · [한국어](../../../../../../tsg/RAN/formal/TSG_RAN/phase-5/README.md)

## Overview

Extract document metadata from the ten 38.8xx and 38.9xx study Technical Reports (TRs) issued by the TSG RAN plenary. Load it into the dedicated Neo4j instance, `neo4j-tdoc-tsgran`, on Bolt port **7692**. The instance and scripts serve the TSG_RAN partition.

> This phase processes study TRs. Plenary Work Item Descriptions (RP-WIDs) are a separate type of document.

## Scope

TSG_RAN has two build phases.

- **Phase 5 (this guide):** Load report metadata into Neo4j as `TechnicalReport`, `Release`, `TRImpact`, and related `Spec` nodes.
- **Phase 9:** Store TR section text in Qdrant `tsgran_tr_sections`, validate search, and check the TR sets across Neo4j and Qdrant. See the [Phase 9 guide](../phase-9/README.md).

Key outputs:

- A `TRImpact` search candidate links evidence from a TR section and related TS section. Causal claims with verified editorial evidence are represented separately, as described under candidate assessment below.
- TR section text stays in Qdrant. Join it to Neo4j by `trNumber`.

## Data sources

| Stage | Path | Contents |
|---|---|---|
| Originals | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/source/{trNumber}/` | 10 TRs, 20 files (10 ZIP, 3 DOC, 7 DOCX) |
| Extracted and converted | `data/corpus/tsg/RAN/formal/TR/TSG_RAN/derived/{trNumber}/` | 13 files (3 DOC, 10 DOCX) |
| Parser inputs | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` | One DOCX per TR, ten in total |

The recorded inputs used version codes `e00` for 38.805, `g10` for 38.807, `f40` for 38.811, `h00` for 38.845, `i00` for 38.848, 38.882 and 38.893, `j00` for 38.912 and 38.913, and `k00` for 38.914.

## Build steps

```
TSG_RAN Phase 5: TR ontology
├── Step 1: Parse TRs and generate JSON-LD
│   ├── 1-1: Parse document metadata and infer release from edition if needed
│   └── 1-2: Generate TechnicalReport JSON-LD
│
├── Step 2: Load Neo4j (Bolt 7692)
│   ├── 2-1: TechnicalReport nodes
│   └── 2-2: Release nodes and TARGET_RELEASE relationships
│
└── Step 3: Evaluate TR-related TS candidates (TRImpact)
    ├── A: Find TR impact or conclusion sections, then search TS sections
    ├── B: Decide which candidates meet the rule
    └── C: Write TRImpact and candidate Spec JSON-LD and load Neo4j 7692
```

## File layout

```
docs/tsg/RAN/formal/TSG_RAN/phase-5/
├── README.md                  # Phase overview
├── step1_tr_parsing.md        # Metadata parsing and JSON-LD
├── step2_neo4j_loading.md     # Loading into Neo4j 7692
└── design-spec/
    └── tr_ontology_spec.md    # Shared ontology, scope, and TRImpact rules

scripts/tsg/RAN/formal/TSG_RAN/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py              # TR metadata
│   ├── 02_generate_tr_jsonld.py         # TechnicalReport JSON-LD
│   ├── 03_build_impact_evidence.py      # Stage A: search TS by TR section
│   ├── 04_cluster_impact_candidates.py  # Stage A: group candidates by spec
│   ├── 05_adjudicate_grounded_impact.py # Stage B: apply the candidate rule
│   └── 06_generate_grounded_jsonld.py   # Stage C: TRImpact and Spec JSON-LD
└── neo4j/
    ├── 01_load_tr_ontology.py           # TechnicalReport and Release
    ├── 02_load_grounded_impact.py       # TRImpact and Spec
    └── docker-compose.yml               # Bolt 7692, HTTP 7479

ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/
├── tr_ontology.jsonld          # 10 TechnicalReport instances
└── tr_grounded_impact.jsonld   # TRImpact and candidate Spec instances
```

## Recorded counts

These counts and maintenance events are from a previous execution. Use the loader's validation and the Phase 9 cross-check for the current build.

The recorded TRImpact and Spec sets on disk and in Neo4j 7692 agreed. The verification in `02_load_grounded_impact.py` compares both sets. During that rebuild, 18 obsolete TRImpact entries and three spec-number-only nodes connected solely to them (38.101-2, 38.101-3, and 38.521-3) were removed before reloading. The pre-removal snapshot was saved in `logs/tsg/RAN/formal/TSG_RAN/phase-5/trimpact-reload/neo4j_layer_before_reload.json`.

| Item | Value |
|---|---|
| TechnicalReport | 10 |
| Release | 7 (Rel-14 through Rel-20) |
| TARGET_RELEASE | 10 |
| Draft TRs (`trStatus`) | 0 |
| Section nodes | 0 (section bodies are in Phase 9 Qdrant) |
| TRImpact | 121 across all ten TRs |
| Candidate Specs | 45 (RAN1 4, RAN2 6, RAN3 9, RAN4 17, RAN5 9) |
| TRImpact without a Spec link | 0 |

TRImpact count by report:

| TR | TRImpact |
|---|---|
| 38.805 | 12 |
| 38.807 | 12 |
| 38.811 | 32 |
| 38.845 | 15 |
| 38.848 | 10 |
| 38.882 | 8 |
| 38.893 | 7 |
| 38.912 | 9 |
| 38.913 | 5 |
| 38.914 | 11 |

### TR inventory

| TR | Version | Release | Status | Topic |
|---|---|---|---|---|
| 38.805 | 14.0.0 | Rel-14 | Completed | NR in unlicensed 60 GHz spectrum |
| 38.811 | 15.4.0 | Rel-15 | Completed | Non-terrestrial network support for NR |
| 38.807 | 16.1.0 | Rel-16 | Completed | NR requirements above 52.6 GHz |
| 38.845 | 17.0.0 | Rel-17 | Completed | NR positioning use cases in full, partial, and no coverage |
| 38.848 | 18.0.0 | Rel-18 | Completed | Ambient IoT in the RAN |
| 38.882 | 18.0.0 | Rel-18 | Completed | Network-verified device location in NR NTN |
| 38.893 | 18.0.0 | Rel-18 | Completed | Devices using regional sub-bands within NR bands |
| 38.912 | 19.0.0 | Rel-19 | Completed | NR access technology |
| 38.913 | 19.0.0 | Rel-19 | Completed | Scenarios and requirements for next-generation access |
| 38.914 | 20.0.0 | Rel-20 | Completed | 6G scenarios and requirements |

## Main design decisions

### Assessing TR-related TS candidates (TRImpact)

This build generates TRImpact without hand-authoring edges. It uses the evidence sections and scores from corpus retrieval to determine which specifications and sections are candidates. Scripts search using embeddings, `05_adjudicate_grounded_impact.py` applies the rules, and loader scripts write the results.

1. **Stage A.** Retrieve each TR's impact and conclusion sections with their scores. Use the sections to retrieve current editions (`isLatest`) from five `ran{N}_ts_sections` collections, retaining cosine scores and chunk IDs.
2. **Stage B.** Calculate z-scores against the cosine mean and standard deviation from the first 1,000 current-edition chunks by ID for each query and collection. Recorded cosine baselines ranged from 0.48 to 0.53 across queries. A fixed cosine cutoff would disadvantage TRs with lower baselines.
   - Select the highest-scoring substantive section per spec after excluding framing such as Scope, General, and References.
   - Accept either condition below. M is the count of current-edition chunks searched per query, 53,523 in the recorded run.
     - At least two distinct TR sections retrieve candidates for the spec, with z at or above Φ⁻¹(1−1/√M). The recorded cutoff was 2.6258.
     - The representative section's z is at or above Φ⁻¹(1−1/M). The recorded cutoff was 4.1232.
   - Defer a Draft TR if every available edition of the candidate spec precedes the TR's release. All ten recorded inputs were Completed, so this condition excluded none.
3. **Stage C.** Serialize selected candidates in the existing TRImpact schema. `impactDescription` stores the TR–TS section evidence, cosine score, z-score, and convergence count. With no Phase 3 Spec nodes on 7692, first MERGE number-only Spec nodes for the candidate targets.

`impactType` is **`TopicalCandidate`**. The method measures relevance to existing latest-edition TS sections. It does not determine whether a TR caused a new specification or section, so it does not create `impactsSection`. Rebuilding writes a local adjudication record at `logs/tsg/RAN/formal/TSG_RAN/phase-5/impact-evidence/_adjudication_report.md`, outside the distributed sources.

### Join Neo4j and Qdrant by trNumber

The Phase 9 Qdrant collection `tsgran_tr_sections` stores section text, while Neo4j stores report-level `TechnicalReport` nodes. Compare their `trNumber` sets with `scripts/tsg/RAN/formal/TSG_RAN/phase-9/validation/02_kg_vdb_crosscheck.py`. The recorded sets matched and contained ten reports.

### Determine release from the edition when needed

When neither an explicit cover release nor a filename release code is available, use the positive major version as the release. A zero major is Draft and a positive major is Completed. All ten recorded inputs have positive major versions.

### trTitle spacing in 38.882 and 38.893

The title spacing irregularities come from source DOCX text-run boundaries. The Phase 9 embedding prefix includes `trTitle`, so the irregularities appear in search inputs. Measuring their impact on retrieval is separate. Guessing at missing spaces can damage identifiers such as NR, 5G, or camelCase names, so the parser preserves the original spacing.

## Related documentation

- [TR ontology design](design-spec/tr_ontology_spec.md)
- [Step 1: Parse TRs](step1_tr_parsing.md)
- [Step 2: Load Neo4j](step2_neo4j_loading.md)
- [Phase 9: TR search and validation](../phase-9/README.md)

The recorded 121 `TopicalCandidate` instances connect to 45 Spec nodes with `CANDIDATE_IMPACTS_SPEC`. They include `evidenceStatus=pending` and the raw mapping hash and JSON pointer. Preserve original retrieval scores and provenance. The seven core impact claims use confirmed causal relationships backed by verified editorial evidence. The local reconciliation record covering candidates, source hashes, and load results is `logs/common/TSG_RAN/verification/ontology-system-review/topical_reconciliation.json`.
