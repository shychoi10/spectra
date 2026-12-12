# Writing build documentation

**English** · [한국어](../../../common/process/docs_writing_process.md)

Use this process to keep a canonical document for each topic, maintain references, and substantiate numerical claims with measured results. For the shared style rules, see the [standards README](../standards/README.md#writing-standards).

The rules on working group (WG) independence, Phase layout, README and Step templates, design-spec comparisons, and vector database validation apply to build notes under `docs/tsg/{TSG}/formal/{WG}/phase-{N}/`. Place shared, capability, and publication documents according to the [directory structure guide](../standards/directory_structure_guide.md) and the relevant writing and retention rules. The WG Phase template is specific to WG Phase documents.

## Principles

1. **Use other WGs' documents as a guide to structure and depth.** Review the RAN1 table of contents, sequence, rationale, and explanations of exceptions, then write against the target WG's sources and requirements. Judge completeness by whether the document gives implementers and operators what they need, backed by the WG's actual evidence.
2. **Keep WG documents self-contained.** Each WG's README, Step 1–3 documents, and design specification must stand on its own with that WG's data.
   - Keep other WGs' measured counts out of the target WG's narrative. For example, a comparison such as “RAN1 has 993 and RAN4 has 22,374” belongs elsewhere.
   - Explain the rationale for the target WG rather than listing differences from RAN1 or comparing RAN4 with RAN5.
   - Verify counts against the target WG's Neo4j database.
   - If a cross-WG comparison is useful, write it separately under `logs/common/verification/`.
   - This lets a reader understand, implement, and verify the target WG using just its documents. Carrying another WG's counts forward creates a synchronization burden and makes the document harder to follow.
3. **Choose one home for detailed technical explanations.** Keep it under `docs/` and use the README for a summary and link.
4. **Link to shared explanations.** Refer to the canonical document for a rule that applies in more than one place.
5. **Keep Phase-specific documentation in its WG's Phase directory.** Use `docs/tsg/{TSG}/formal/{WG}/phase-{N}/`. Use `docs/tsg/build/` for build procedures shared across WGs and follow the placement rules for `docs/common/` for procedures that span multiple work areas.

---

## Documentation directory structure

```
docs/tsg/RAN/formal/{WG}/phase-{N}/
├── README.md                    # Phase overview, step tree, status, and script commands
├── design-spec/
│   └── {spec_name}.md          # Design specification as a regular Markdown file
├── step1_{name}.md             # Detailed guide to Step 1
├── step2_{name}.md             # Detailed guide to Step 2
└── step3_{name}.md             # Detailed guide to Step 3
```

## Standard README.md structure

```markdown
# Phase-N: {Phase name}

## Overview
Explain the purpose of the Phase in a sentence.

## Objectives
- Core functionality, intended users, and references to competency questions (CQs)

## Data sources
| Source | Format | Purpose |

## Working group specifics
Describe patterns in TDoc identifiers, meeting structure, and schema exceptions for this WG.
Explain the target WG on its own rather than comparing it with others.

## Step structure
Use a tree with stages and status icons.

## Validation levels (Phases 6–9)
| Level | Name | What it checks | Status |

## Current status
| Metric | Value |

## Open items (if applicable)
| Item | Impact | Next step |

## Scripts
Commands to run, including environment variables.

## Document layout
Directory tree.
```

## Standard structure for Step documents

```markdown
# Phase-N Step-M: {Step name}

## Overview
One sentence.

## Stage structure
Tree.

## Data flow
List the input, processing, and output in order.

## Stage M-1: {Name}
### Input
### Processing
### Output
### Validation

(Repeat for each stage.)

## Results
Table of measured values.
```

## Reporting measurements

- **Report measured values only.** Distinguish them from estimates and figures not yet measured.
- **Name the results file and JSON key.** Use a path relative to the project root, followed by the JSON key path. See the [path standard](../standards/path_standard.md) for results stored outside the repository and historical runs.
   - Example: `logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json:summary.passed`
   - Example: `ontology/output/tsg/RAN/formal/parsed_ts/RAN3/parse_summary.json:total_sections`
   - Phrases such as “from the parser logs,” “from Neo4j,” or “measured” alone do not identify the result.
- **If the result file is missing**, say that the result is unverified or the file is unavailable. Leave out the number.
- **Compare with Appendix A.** Show how the measured result compares with the baseline in the design specification.
- **Give the time of measurement** next to any figure that has changed significantly.

> Lesson 28 recorded 13 reports of a CQ PASS without a result file. Naming the file makes the claim verifiable and prevents an assumption from becoming a reported result.

---

## Required design specification and documentation comparison

Check the items below after writing. Update the documentation if any item differs. When the design specification itself contains a wrong value carried over by a text substitution from another WG, correct the specification first and repeat the comparison.

| Area | Check |
|---|---|
| Appendix A values | Compare every value in Appendix A with the figures in the README and Step 3. If Appendix A still says “not measured,” update it with measured results after implementation and then write the documentation. |
| Class and relationship counts | Compare the definitions in Steps 4 and 5 of the design specification with the class and relationship tables. |
| CQ counts | The number of defined CQs must equal the total of PASS, FAIL, WARN, and DEFER in the documentation. |
| Automated check for material from another WG | Run `python3 scripts/common/validation/spec_residue_audit.py --wg RAN{N} --phase {P} --strict`. The command scans `docs/tsg/RAN/formal/RAN{N}/phase-{P}/design-spec/**/*.md` for six categories: CORE_SPEC, DOMAIN_TERM, TDOC_PREFIX, TSGR_FOLDER, NEO4J_PORT, and QDRANT_COLL. Review the corresponding English design documents separately. The CLI accepts a WG and Phase. |
| Read the documents after the automated check | The tool excludes comparisons, reference contexts, and code blocks. Read the README and Step documents separately, including bare numeric statistics and comparative prose, and compare them with the sources and current implementation. Record zero automated findings separately from completion of the full read-through. |

> Finding F5 is an example. The RAN2 value `EXPECTED_TOTAL=116614` remained in both the RAN3 Phase-1 design specification and its documentation. That discrepancy required an explicit comparison between the two.

> Treat the design specification as canonical. If it contains a wrong value from a text substitution, correct it, compare both documents again, then update the documentation. Each updated value needs evidence.

---

## Implementation checks for vector database Phases 6–9

> Phases 6–9 use Qdrant. Complete the following checks after implementation and before reporting results in the documentation.

### Required three-way count comparison

Compare parsed outputs, Qdrant, and the corresponding figures in the documentation.

| Check | Source A | Source B | Allowed difference |
|----------|--------|--------|----------|
| Parsed count | Count from chunks.json / parse_summary.json | Figure in the Step 1 documentation | 0 |
| Loaded count | Qdrant collection point_count | Figure in the Step 2 documentation | 0 |
| CQ results | cq_search_results.json | Figure in the Step 3 documentation | 0 |
| Parsed versus loaded count | Chunk count minus Qdrant point count | Explanation in the documentation | Identify the embedding failures. |

### Four levels of Qdrant validation

| Level | Name | What it checks | Passing threshold |
|-------|------|----------|----------|
| L1 | Integrity | Percentage of empty chunks (0 tokens), undersize chunks (1–99 tokens), and oversize chunks (2K+ tokens) | Empty chunks < 1% |
| L2 | Retrieval quality | Top-10 semantic search relevance and noise-query scores for each CQ | Apply the model- and CQ-specific criteria. For `UNVERIFIED_LABELS`, report the results of comparison with the source text. |
| L3 | Metadata filters | Accuracy of all fields used in filters, such as specNumber and category | 100% |
| L4 | KG alignment | Match tdocNumber to Neo4j and sectionId to Phase-3 or Phase-7 outputs | 100% of matchable records |

### Two tiers of CQ validation from Phase 6 onward

| Tier | Scope | Purpose | Example |
|------|------|------|------|
| Scoped | Filter to one meeting | Proof-of-concept regression checks | meetingId=RAN2#130 |
| Full-scope | All meetings | Check quality for routine use | No filter |

### Required results in the documentation

Include these items in `step3_validation.md`:

1. **CQ test count and counts by PASS, FAIL, and DEFER.** Use exact counts.
2. **Analysis of each failure.** State the reason for each, for example a cross-language limitation observed for Korean.
3. **Metadata filter results.** Record 100% or the failure count for each filter.
4. **Reason for any parsed-versus-loaded difference.** For example, record the actual number of embedding failures.

---

## Updating reported figures

### Canonical sources

- **Current statistics** come from the run on that PC. Record the target WG, meetings and specifications in scope, source revision, and input versions.
- **Automated validation baselines** come from the conditions in the CQ JSON or the baseline JSON the tool actually reads. See the [baseline guide](../baselines/README.md) for each file's purpose and update procedure.
- **Historical snapshots** named `baseline_snapshot_YYYY-MM-DD.md` record the measurements and baseline changes at that time. To reuse a figure as a current statistic, first verify its scope, versions, and date. Historical snapshots from development machines and personal baseline JSON are kept out of the source distribution. Each PC maintains measurements and baselines for its own data scope.
- **Baseline drift detection** uses `scripts/common/data-integrity/detect_baseline_drift.py` to compare CQ JSON conditions against actual KG measurements and validation results.

### Which values to update or preserve

| Location | Policy |
|---|---|
| README key statistics table or a figure marked “current” | Update from a current run for the same scope and versions. |
| Snapshot at Phase completion (for example, “X when Phase N completed”) | Preserve the measurement date and value. |
| Difference between baseline and measured counts (for example, 10,349 to 33,948 RAN5 sections) | Preserve the historical date and value. Link the current measurement, explanation of the difference, and supporting evidence separately. |
| Output counts regenerated on rerun | Leave the recorded values to the next rerun. |

### Examples of past updates (22 RAN1 documentation entries)

- 122,257 to 123,677 TDocs in Phase-1 Step 1 and Step 2.
- 113,436 to 115,984 unique Qdrant records in Phase-6 Step 1 and Step 2 and the Phase-7, Phase-8, and Phase-9 READMEs.
- 866,000 to 889,396 TDoc chunks in Phase-6, Phase-7, and Phase-9.

### Required update checks

1. Use a current measured result for the same target scope, source revision, and input versions. Keep historical snapshots distinct, and compare automated baseline conditions with the CQ JSON or baseline JSON actually read by the checker.
2. Check each figure's meaning and measurement date in the WG's documentation. Update current statistics and preserve the values captured at Phase completion.
3. For all five WGs, follow the technical delegation, documentation consistency, and verification rules in [AGENTS.md §3.1](../../reference/AGENTS.md) for both semantic design specification changes (cardinality, relationships and classes, CQs and gates) and edits to formatting, prose, measurements, or file names.
4. For all five WGs' complete operational data, run `detect_baseline_drift.py` and `scripts/common/cq/data-quality/run_all.py`. Verify that drift, FAIL, and NO_DATA are zero. For a selective build, confirm the figures through the data-specific checks in the [installation guide](internal_install_guide.md) and the CQs for the selected scope.

### When to update Appendix A or a baseline

- **Appendix A for all five WGs, including RAN1.** The agent determines when and what to update by comparing the sources, current contracts, and actual WG measurements. Preserve the numbers at Phase completion. Link current numbers to the input versions, sources, and run results.
- **Baselines after re-embedding all five WGs.** The agent determines when to update by comparing the input and chunk identities, KG and vector database measurements, and prior regression baselines. Establish the cause and impact of the drift and complete revalidation first.
- **RAN5 section drift.** The documentation already preserves the historical measurement and identifies the drift.

Update Appendix A and baselines to reflect substantiated changes, not to make a check pass. When the source evidence, run results, or input identity is insufficient, record what evidence is needed and when work can resume.
