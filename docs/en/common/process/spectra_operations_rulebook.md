# SPECTRA operations rulebook

**English** · [한국어](../../../common/process/spectra_operations_rulebook.md)

This document gives the operating rules for building data, working with the ontology, and writing answers in SPECTRA. Read sections §3 and §4 before starting those tasks. Also apply §5.1 when writing Cypher and §5.5 when choosing stages. The [shared operating instructions](../../reference/AGENTS.md) are canonical for general principles and safety rules. This rulebook retains the section numbers used by existing references.

**WG** means working group. A **CQ**, or competency question, tests the outcome of a build. A **Spec** is a Phase's design document that defines its implementation contract. The **single source of truth (SSoT or SoT)** is the authoritative place to maintain a rule or value. A **gate** is a check that must pass before the next stage. A **probe** is a semantic search request used to find evidence.

Before writing or auditing answers, read `scripts/capability/answer/answer_pipeline/system_prompt.md` §0.8a–d and R36–R41 in `docs/capability/answer/flywheel/lessons/taxonomy.yaml` together.

## §3. Data builds

### 3.1 Maintain the design and implementation together

For RAN1 through RAN5, the current Spec is the implementation contract. Read it before changing the code. When the Spec, original source, or measured results disagree, establish why, decide which layer to change, and bring the contract and implementation into agreement. The [shared operating instructions §3.1](../../reference/AGENTS.md) define which technical changes the agent can make and how to verify them. The Specs live in `docs/tsg/RAN/formal/RAN{1~5}/*/design-spec/`.

The same authority and verification obligations apply to all five WGs. An agent can make the following changes directly:

- Correct V-ID citations, typos, formatting, measured values and appendices, explanations, file names, READMEs, Step documents, and code.
- Change cardinality (for example, `0..1` to `0..*`), properties, relationships, classes, CQs, gates, and validation procedures.

For a semantic change, compare the original source, Spec, code, and actual measurements. Record the reason and scope of the change, update affected documents and outputs, and run negative and regression checks. Keep check criteria independent of the outcome. Updating a baseline to match a measurement automatically or relaxing criteria to hide a failure undermines those checks. For revised Appendix values, report the script that produced the measured numbers and the measurement time in the commit and report.

### 3.2 Base each Spec on its own WG's evidence

Use the RAN1 Specs as a quality benchmark when writing for RAN2 through RAN5. Commands such as `cp spec.md` and `sed 's/RAN1/RAN3/g'` or domain-term substitutions do not produce a WG-specific Spec. Start with the [pre-writing research checklist](spec_writing_process_checklist.md) and identify the target WG's sources, requirements, and distinguishing characteristics.

After writing, make all four checks:

1. Verify zero residual findings from `wg_defaults_audit.py` and `spec_residue_audit.py --wg RAN{N} --strict` in `scripts/common/validation/`.
2. Compare any key specification numbers and domain abbreviations from another WG with their context.
3. Remeasure all Appendix A values for the target WG and check that RAN1 figures did not carry over.
4. Confirm that example TDoc and CR instances exist in the target WG's actual inputs. Look under `data/corpus/tsg/RAN/formal/{meetings,change-requests}/RAN{N}/derived/`.

Record completion based on the script output and comparisons with actual inputs. If a residual item remains, look for and fix other instances of the same problem.

### 3.3 Follow the same procedure for each Phase

For each Phase in RAN2 through RAN5:

1. Research the WG's materials and identify its distinguishing characteristics.
2. Design the workflow using the Spec format and Step structure for that Phase. Complete Appendix A after measuring the results.
3. Check every applicable item in the [Spec writing and validation process](spec_writing_process.md). Use the KG list for Phases 1–5, the vector database list for Phases 6–9, and the relevant Spec's own validation criteria and CQs for other Phases.
4. Implement the scripts for the processing stages.
5. Write the README and Step documents in that Phase's directory.
6. Compare every result with the inputs and Spec, and run the CQs.
7. Record the measurements in Appendix A.

Use the [Markdown document format](spec_writing_process.md#markdown-document-format). Reuse a script or output that already serves the same purpose. Keep analysis in the established outputs rather than adding separate `quality_check` or `pre_analysis` JSON. Maintain documents in their Phase directories. A source or script absent in RAN1 can still be required by another WG.

| Item | Location |
|---|---|
| CQ definitions | `scripts/common/bootstrap/seeds/formal-cq/{WG}/phase-{P}.json` |
| Local CQ execution inputs | `logs/tsg/RAN/formal/{WG}/phase-{P}/cq_test_dataset.json`, prepared from the definitions during setup |
| Relationship and property names | `ontology/schema/tdoc-ontology.ttl` |
| Parsed meeting reports | `ontology/output/tsg/RAN/formal/parsed_reports/RAN{N}/*.json`, separated per WG and maintained without version suffixes |

### 3.4 Review a full WG build before accepting it

Before declaring a full WG build complete, follow the [full review guide](../../tsg/build/process/rigorous_review_guide.md) for these five areas across Phases 0–11. For a bounded build, record acceptance for the scope specified by the execution plan.

1. Read the Specs line by line.
2. Read the code under `scripts/tsg/RAN/formal/{WG}/phase-{N}/` and compare it item by item against the Spec.
3. Verify all documented figures and paths and measure the figures again.
4. Query the actual Neo4j nodes and relationships and the actual Qdrant points and payloads.
5. Read all CQs and their result files, rerun them, and verify that each passes.

String searches, earlier summaries, and previously documented figures are evidence of limited scope. Fix and recheck failures, then record the full review in `logs/common/{WG}/verification/full-review/`.

### 3.5 Verify Phase completion

The [installation guide §5](internal_install_guide.md#5-smoke-testing-and-choosing-a-build-scope) defines completion separately for the small test and for selective builds. For a full Phase build or a change to its implementation, review the following run evidence and checks. The same criteria apply to autonomous runs.

- Enumerate the Phase's scripts and verify that the target WG's entry points, shared modules, and configuration are ready.
- Compare the `figures.json`, `tables.json`, and `equations.json` paths for the reference WG and the target WG. Explain differences based on the target WG's inputs and design.
- Compare documented figures and parsing, loading, and CQ counts with actual results.
- Check that the fixes and lessons from past defects of this type were applied.

In Phase 0, verify that normalized meetings and TDoc listings correspond one to one, the listings are readable, and inputs needing DOC to DOCX conversion or redownload are complete. Between Phases, compare the Spec, TTL, implementation, documentation, Neo4j, and vector database for alignment and counts. Save validation results in its output directory `logs/common/verification/`. Every CQ must pass before moving to the next Phase, with a result file to support each pass. A failed CQ remains blocking.

### 3.6 Choose the scope of re-embedding and plan recovery

Start with the [re-embedding policy](../../tsg/build/standards/reembedding_policy.md).

1. Compare source and loaded identities, find the affected chunks, and consider selective reprocessing first. Refer to the per-type counts from `audit_extraction_completeness.py` and the chunk diagnostics from `validate_chunk_quality.py`.
2. If the current checks pass, first establish the evidence that a change is required.
3. Compare 5–10 examples before and after the change, and estimate the processing cost. Consider a rebuild of more than 10,000 chunks as a last resort. Even if the user requested it, present the evidence and alternatives and confirm before proceeding.
4. Assess each collection separately. A Qdrant alias can handle a name change, a payload update can handle metadata, and partial re-embedding can address local defects.
5. Prepare a snapshot and an alias recovery plan before deleting anything.
6. If a chunker or model change moves chunk boundaries, regenerate the anchors and other outputs that refer to the old `chunkId` values in the same run. Verify that every regenerated reference resolves to a chunk in the actual collection.

## §4. Ontology and answer system

### 4.1 Distinguish entities from Features

The entity layer contains five classes: `RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and `ConformanceTest`. `Feature` is separate. Entities and Sections have a many-to-many `tdoc:definedInSection` relationship, with inverse `tdoc:hasEntity`. `Procedure` is a subclass of `prov:Plan`.

Feature properties `usesIE`, `hasCapability`, `hasProcedure`, `hasPerfRequirement`, and `hasConformanceTest` are subproperties of `hasComponent`. `tdoc:granularity` distinguishes item-level `item` from the existing section-level `section`. `tdoc:disjointWith` is a symmetric relationship for keeping distinct Features' citations separate. It does not declare OWL class disjointness. Additional identifiers are `procedureName`, `perfReqName`, `testCaseId`, and `asn1ChunkId`. `asn1ChunkId` links a Qdrant chunk.

When changing a class or property, update affected Specs, Phase READMEs, shared operating instructions, the [ontology guide](internal_ontology_guide.md), and local change and verification records. Across RAN1 through RAN5, check TTL `subClassOf` inference and how Qdrant `classType` maps to Neo4j labels. Read `curation_metadata` for review status of the shared catalog `ontology/config/feature_catalog.yaml`. The loader input for Feature relationships is a reviewed manifest that identifies current sources, versions, locations, and hashes. Follow the [ontology guide](internal_ontology_guide.md#prepare-review-inputs-from-your-own-sources) to prepare and load it.

Phase 3 structure loading (`p3.load`) runs the WG's `neo4j/01_load_ts_structure.py`. Step 8 (`p3.entities`) runs loaders `01~06` through `entity-loader/99_run_all.py`. It reads the sections produced by `p3.load` and Phase 7 vector collections. Entity loading requires the `stages.yaml` prerequisites `p3.load` and `p7.aux`, plus `p7.p12` in RAN3 and RAN5. Follow the stage registry and plan for overall order and check the same inputs and prerequisites when processing a new Release in Phase 10 or 11. Use checks E-01–07 in `audit_entity_coverage.py` and `audit_script_header.py`. Check integration registration in `run_all_integrity_checks.py`. SHACL is maintained in `tdoc-ontology-shapes.ttl`. The current shapes and core headers reference `7.3.0`.

Entity-layer generation `3.0` and ontology SemVer `7.3.0` version different things. Ontology `3.0.0` introduced the five-class structure. `4.x` added Spec hubs by release. `5.0.0` limited `hasSection` to top-level sections and aligned `Procedure` with `prov:Plan`. `6.0.0` added source identifier domain inference and aligned the Feature component scope. `7.0.0` introduced contracts for source assertions, evidence fragments, decision dispositions by document, and verified TR impact. `7.1.0` separated listed and actually reported agenda items into different relationships. `7.2.0` defined a Section's `specNumber` as a copy of its release-keyed Spec's `specNumber` and checked its presence and equality through SHACL. `7.3.0` added optional `moreFilePaths` to link additional file parts beyond a composite figure's representative file. Maintain current loading status and key IE validation in each local run record. See the ontology guide and `docs/capability/answer/flywheel/lessons/` for design decisions and lessons.

### 4.2 Maintain versions, headers, and file names

Use SemVer for ontology changes.

| Level | Examples |
|---|---|
| MAJOR | Remove a class, change `subClassOf`, narrow a domain or range, change an IRI |
| MINOR | Add a backward-compatible class or property |
| PATCH | Correct comments, labels, or typos |

For TTL changes, update `owl:versionInfo`, `owl:versionIRI`, and `owl:priorVersion` together and use an `(M/m/p)` tag in the commit. See the [version management standard](../standards/versioning_standard.md).

Start new Python scripts with the shebang `#!/usr/bin/env python3`, then a docstring explaining the purpose. Begin the docstring with `<filename> — <목적>` (file name and purpose). Use the fields `Spec:`, `Ontology:`, `Cycle:`, `배경:` (background), `사용:` (usage), and `LLM 호출:` (LLM calls). Checks S-01–06 in `audit_script_header.py` enforce this. New files must pass `--new-only --strict`, and existing files should be corrected when touched. The order is docstring, `from __future__ import annotations`, `__version__`, and imports.

Name files by function. Update the same file instead of making copies with `_v<N>` or `v<N>` suffixes. Track changes in Git and the docstring's `## Changelog`. `audit_filename_versioning.py` and the integration checks verify file names.

### 4.3 Check domain vocabulary across four layers

The [domain vocabulary integration policy](../../tsg/RAN/domain-vocab/integration_policy.md) is canonical. Check code calls (L1), retrieval record handoff (L2), application of Rules 21 and 22 in the answer (L3), and dictionary mappings (L4). Record full coverage only after checking all four.

All 12 critical L4 checks must pass. This threshold comes from `2.2.0` measurements on the base and all five WG dictionaries. Verify coverage on the current PC using the selected dictionary and retrieval inputs. To add IEs, verify the sources and mapping contract under §3.1 and run independent and regression checks. The default dictionary comes from `ontology/config/domain_synonyms_base.json` and the WG-specific dictionaries. For use in an answer, follow Rules 21 and 22 in `system_prompt.md` and the integration policy.

### 4.4 Use feedback to improve the system

The canonical documents are under `docs/capability/answer/flywheel/`. Follow `.claude/skills/flywheel-cycle/SKILL.md` for execution. `lessons/` holds the defect taxonomy (`taxonomy`, R), patterns (`patterns`, P), fixes (`fix_recipes`, FR), recurrence patterns (`antipatterns`, AP), and totals.

The nine steps are ① agree on the defect list, ② diagnose root causes, ③ fix the system layers, ④ regenerate the answer with the approved agent, ⑤ run the automatic audit, ⑥ have a separate reviewer work out the result independently, ⑦ align affected documentation, ⑧ perform external verification, and ⑨ update the lessons. In substep ⑥a, use `evaluate_evolution.py` to confirm zero regressions before continuing to ⑦. The separate reviewer uses the question and the standard itself to check determinations and key figures without consulting the previous answer or feedback. For each changed area, see the table in §3⑦ of the [improvement process](../../capability/answer/flywheel/process/flywheel-process.md). Keep cumulative counts in `stats.yaml`.

Follow [shared operating instructions §1.2](../../reference/AGENTS.md) for model calls. For defect classification and lesson updates within the task and data scope set by the user, apply the technical delegation and verification responsibilities in §3.1 of those instructions. Check with the user about new scope, external review requests, or transferring materials. Assess recurrence using evidence beyond a zero count in the antipattern register.

### 4.5 Separate user answers and internal review records

Write the user answer in terms a standards engineer can apply, with citations to the original source. Keep names of internal stores, checks, and processing stages in the separate review record.

| Area | In the internal review record | Explain in the user answer |
|---|---|---|
| System terminology | `entity-aware`, entity layer, Flywheel | Actual behavior, conditions, and evidence |
| Graph implementation | `Cypher MATCH`, `Neo4j`, `granularity`, `definedInSection`, ports, `asn1ChunkId` | Specification and definition location |
| Vector store | `Qdrant`, `chunkId`, collection names, retrieval payload | TS source text and citation location |
| Auditing | Rule numbers, `audit_answer.py`, `items_extracted`, `domain_vocab_gaps` | Verified domain explanation |
| Run history | Appendix, Phase, cycle, self-assessment tags | What answers the current question |
| Partitions and sites | Database partition aliases and ports | The domain, for example `3GPP RAN1 PHY` or `RAN2 RRC` |

`q*.md` is the user answer. `q*_audit_trail.md` holds claim-level evidence and review. If a new data layer contributes evidence, regenerate the answer using it. Adding an appendix to an unchanged answer does not demonstrate that incorporation.

Use the following regular expression to find internal terminology and replace it with an explanation in domain terms. `PRIMARY_FORBIDDEN_TERMS` in `audit_answer.py` checks for the same problem.

```bash
grep -iE "Cypher|Neo4j|Qdrant|chunkId|granularity|definedInSection|entity.layer|v3\.0|Appendix.V|Rule [0-9]+|audit_|self.bias|Phase [A-Z]|cycle-[0-9]+|결정 ?수량|deciding.quantit|binding.triple|verdict|FQ[0-9]|\bfloor\b|\bcorner\b" answer.md
```

`결정 수량`, `deciding-quantity`, `binding triple`, `verdict`, `FQ` numbers, `floor`, and `corner` are §0.8 review terms. Keep them in the review record. For style, also follow R42, P-046, FR-047, and §0.9 of the answer rules. Exceptions are `case` when used in an H1 copied exactly from the source and the domain term `duplex`. When changing the rule, update the shared instructions, P-011 in `patterns.yaml`, FR-011 in `fix_recipes.yaml`, R11 in `taxonomy.yaml`, and the answer regeneration step in `flywheel-cycle/SKILL.md`.

### 4.6 Search all relevant WGs

The topic-to-WG mapping in the [cross-WG retrieval standard](../../capability/answer/standards/cross_wg_retrieval.md) is canonical. For questions about topics spanning layers, such as BFD, codebooks, TCI, or mobility, search the relevant WGs as well. In particular, consult RAN4's TS 38.133 for RRM performance requirements. Use the `wg` field in `spec_chapter_map.yaml` to map specifications to collections and apply Rule 23 of the answer rules.

### 4.7 Distinguish related Features and cite Capability sources

Use `disjoint_feature_groups` and the per-Feature `disjoint_with` fields in `ontology/config/feature_catalog.yaml` as canonical. Rule 25 requires distinct labels when citing Features defined in the same place, such as LTM and CHO, CPC, or CPAC. Rule 26 checks that 50% or more of a Capability's `items_extracted` have original source citations. Use the source text alongside metadata and apply the Rule 25 and 26 checks in `audit_answer.py`.

### 4.8 Apply the answer rules and their checks together

Follow [shared operating instructions §1.2](../../reference/AGENTS.md) for model calls. Before writing an answer, read §0 and Rules 1–35 in `scripts/capability/answer/answer_pipeline/system_prompt.md`. Rule 27 is reserved, so there are 34 operative rules. The answer rules' Rule numbers are distinct from section numbers in this document. Apply the same rules in a new session.

For §0.8's premature closure problem, use the following documents together.

| Document | When to read it and why | When to update it |
|---|---|---|
| `system_prompt.md` §0.8a–d | Before writing or auditing an answer, for procedural rules and completion criteria | When synthesis rules change |
| Lessons `taxonomy.yaml` R36–R43 | For defect types, causes, and verification evidence | Alongside synthesis rules |
| Shared operating instructions §0.8 | For conditions requiring the detailed rules and for shared principles | When those conditions or principles change |

Use this table to locate checks. Apply the full rules above when making a decision or executing a workflow.

| What to verify | Evidence required | Checker and rules |
|---|---|---|
| Retrieval scope | Semantic search, at least two decomposed term probes, table-of-contents exploration, and verification before claiming a section is absent | `check_rule_29/30`, Rules 29 and 30, R28, blocking |
| Release of introduction | Authoritative 3GPP version history with the exact V-number. A missing marker alone does not establish when a requirement was introduced. | `check_release_provenance`, §0.4 7c, R20, advisory |
| Release scope of the question | Distinguish the requested version from material added in later versions. | `check_release_scope_leak`, §0.2b, R23, advisory |
| External normative citations | Establish the document's authority, give the exact location, and cite the original text. Prefer the local source when it covers the same content. | `check_external_normative_citation`, §0.8a-iii and §0.4 7d and Rule 1(C), R31, blocking |
| Conflict between authoritative sources | Preserve authority precedence and distinguish how the conflict affects certainty. | `check_conflict_adjudication`, §0.8a, R30, blocking |
| Missing decisive evidence | Limit the certainty of a single conclusion when the decisive original evidence is unavailable. | `check_decisive_absence_overclaim`, §0.8a-iv, R32, blocking |
| Disagreement between equally authoritative requirements | Explain unresolved differences between requirements even if a value can be determined. | `check_coequal_normative_demotion`, §0.8a-vii, R36, blocking |
| Overstated scope of a conflict | Verify that both requirements apply under the same transmission conditions. Distinguish a real conflict from different conditions and leave the decision whether a change request is needed to the standards body. | `check_coequal_normative_overescalation`, §0.8a-viii, R37, blocking |
| Feasibility in the worst case | Check the permitted worst case against the actual procedure, delay, and conditions for infeasibility. | `check_worstcase_feasibility_normalization`, §0.8b, R38, blocking |
| Premises from another RAT or specification family | Test the premise against the relevant source family. Absence in the current local corpus is not grounds for dismissing it. | `check_crossrat_premise_dismissal`, §0.8c, R39, blocking |
| Collapse of multiple readings | Separate plausible readings, such as whole-set and per-element readings, and explain their scope with conditions and examples. | `check_reading_collapse_overclaim`, §0.8d, R40, blocking |
| Categorical conclusion on an unchecked issue | Show calculations, conditional branches, or exact clauses and values in that issue's own section. | `check_categorical_corner_overclaim`, §0.8 ROOT, R41, blocking |
| Definition location for each identifier | Use the identifier's own defining text and location, not those of a neighboring entry. | `check_attribution_defining_receipts`, Rule 31, R43, blocking |
| Treatment of returned hits | Explain why each hit was accepted or rejected and record reading of the top hits. | `check_rule_33_hit_disposition`, Rule 33, R44, blocking |
| Independent review | Resolve feedback using independently rechecked evidence instead of the answer itself. | `check_review_independence`, §0.10, R45, blocking |
| Provenance of quotations | Tie each quotation to the source text it came from and the claim it supports. For external quotes, use supporting web or PDF verification records. | `check_answer_quote_provenance`, §0.11, R47, blocking |
| Use of fetched text | For each loaded chunkId, use the decisive normative sentence or record why it was not used. | `check_fetched_body_consumption`, §0.11, R48, blocking |

A `blocking` check prevents progression. An `advisory` check informs review. R41 covers unchecked categorical conclusions regardless of phrasing. Connect decisive quantities to their clauses and prioritize checking the original external specification in depth if it drives the conclusion. For each issue, use the applicable evidence: E1 (name, clause location, and calculation of the decisive value), E2 (condition-specific branches and applicability), or E3 (specification identifier, exact section or table, and value). If an E1 quantity falls outside the local source, retrieve and quote the external text. A calculation for a different issue does not substantiate the current issue. The associated token is `UNWORKED-CORNER`, which is a coarse regex check. In addition to a zero gate exit code, verify the actual evidence connections and independent derivation before marking the work complete. R41 is distinct from R36–R40 and does not indicate an increase in the number of checks.

For R44, the top hits require both read length (`read_chars`, `len`, or equivalent) and a disposition with a reason. Record the reason for other hits. A blanket explanation does not establish that the top hits were read. R48 checks each chunkId's decisive normative text against the fetched body. The corresponding tokens are `UNTRIAGED-HIT` and `UNCONSUMED-DECISIVE`. The R45 and R47 blocking tokens are `REVIEW-INDEPENDENCE` and `QUOTE-PROVENANCE`.

Use one case per question (R46). Open a new case for a follow-up question. A verified earlier result stays closed unless the user asks to revisit it. This is a work-scope procedure rather than a new gate.

This index highlights rules that need explanation. Use `lessons/rule_registry.yaml` as the source of truth for R-numbers, `gate_fn`, `blocking_token`, and tier. Compare its `counts` with measurements and use `unmapped` to record known omissions. A rule can be registered without appearing in this index.

`generate_answer.py` builds retrieval context and checks evidence using local embeddings. It prepares Qdrant and Neo4j evidence in one file. The company-approved agent writes the final answer and makes the judgments used by `score_answers.py` and `verifier_loop.py`, within the call scope in shared instructions §1.2.

## §5.1 / §5.5 Queries and stages

### 5.1 Sort time-based results newest first by default

Sort time-based Cypher results newest first, for example `m.meetingNumberInt DESC` or `tdocNumber DESC`. Use ASC if the user explicitly requests the oldest material first, the history, or results starting at the beginning. The word “chronological” alone does not request ASC. Comments should state the condition, as in `// 최신 우선: 오래된 순서를 요청한 경우에만 ASC 사용` (newest first unless oldest first was requested). For details, see the [Cypher query standard](../../capability/answer/standards/query_standards.md).

### 5.5 Verify inputs, outputs, and completion by Phase

Phases 0–11 cover collection through updates. Check the order and per-stage inputs and outputs in `docs/tsg/RAN/formal/RAN{WG}/phase-{P}/README.md` (WG: 1–5, P: 0–11). Judge the build on the execution results and CQs for the WG, meetings, and document scope the user selected.

| Phase | What it does |
|---|---|
| 0 | Collect and convert source material |
| 1 | Build the meeting and contribution KG |
| 2 | Link meeting decisions and document status |
| 3 | Load TS structure and entities |
| 4 | Load CRs |
| 5 | Load TRs |
| 6 | Build the contribution vector database |
| 7 | Build the TS section vector database |
| 8 | Build the CR vector database |
| 9 | Build the TR section vector database |
| 10 | Collect and apply incremental updates for new meetings |
| 11 | Update versions of TSs, TRs, and CRs |
