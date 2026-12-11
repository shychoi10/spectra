# Feature planning process — from a feature keyword to a cross-layer implementation plan

**English** · [한국어](../../../../capability/feature-planning/steps/process.md)

> This document defines how the feature-planning track produces and verifies one case.
>
> It covers the **pipeline, deliverable contract, gates, improvement workflow, and feedback rules**.
> The placement contract in [`../README.md`](../README.md) §2 defines which files own those responsibilities and where new files belong.
> For terminology, see [`glossary.md`](glossary.md). For machine-readable rules, see [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml).
> The `step_*.md` files in this directory cover individual steps.
> For the retrieval architecture and supporting checks, see [`../flywheel/audits/current_state_assessment.md`](../flywheel/audits/current_state_assessment.md). Read each case's results for measured counts and coverage.

**Use the live axis list.** Both prose and gates refer to `axes` in [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml). Count entries there when you need the current total.

---

## 1. The pipeline at a glance

A case runs from Step 0 through Step 6. Each step populates its own fields in `retrieval_log.json`, and later steps consume fields recorded by earlier steps.

```
One feature keyword
      │
      ▼
Step 0  feature resolution    Catalog seed, candidate WI codes, Neo4j confirmation
      │                      → wi_binding
      ▼
Step 1  layer sweep           Semantic search in Qdrant for all declared axes
      │                      → axes[] (census accounts for missing evidence)
      ▼
Step 2  cross-layer join      Require the anchor identifier verbatim on both sides
      │                      → cross_layer_joins[]
      ▼
Step 3  WI activity           TDoc and CR counts, meetings, contributors, CR impact
      │                      → activity
      ▼
Step 4  study + web           Sweep study TRs, then check specific gaps on the web
      │                      → study · web_reinforcement
      ▼
Step 5  bounds / def sites    5a revisit bounds, 5b locate control artifact definitions
      │                      → step5_bounds_probe.json · step5_definition_sites.json
      ▼
Step 6  synthesis             Self-contained layer sections, evidence ledger, hash
                             → 00, 01, and 02 documents + provenance
```

If Step 0 cannot confirm a WI binding, Step 3 records SKIP. Steps 1, 2, 4, 5, and 6 proceed using terms only. Report the unresolved binding in the deliverables.

### 1.1 Run prerequisites

- **Infrastructure.** Each WG has a separate Neo4j instance. RAN1–5 use ports 7687–7691 respectively. A single Qdrant instance on 6333 holds WG-prefixed collections. The TSG_RAN Neo4j instance on 7692 lacks `WorkItem`, `Tdoc`, and `Meeting` labels and is outside WI lookup scope (`wi_matching.out_of_scope_instances` in `layer_axis_map.yaml`).
- **Language model calls.** The active Claude or Codex session handles classification, mapping, evaluation, and synthesis under AGENTS.md §1.2. The pipeline under `scripts/capability/feature-planning/` calls no LLM API. A local encoder creates embeddings on the host GPU as described in AGENTS.md §1.2.
- **Collection names.** Resolve `(spec, kind)` through `spec_registry.collection_for_spec()` rather than hardcoding names.
- **Intermediate outputs.** Keep reproducible probe dumps and census data in the gitignored `logs/capability/feature-planning/`. Section 3 defines the core case files. See [`../README.md` §4](../README.md#4-case-artifacts) for persisted synthesis inputs and reading views.

## 2. Steps, inputs, outputs, and failure conditions

| Step | Input | Output (`retrieval_log.json` key) | Conditions that fail the step |
|---|---|---|---|
| [0 feature resolution](step_0_feature_resolution.md) | Feature keyword, `feature_catalog.yaml` seed, Neo4j RAN1–5 | `wi_binding` | Binding without Neo4j lookup evidence, assertion of unverified catalog `related_wids`, or exact-match lookup that misses case variants |
| [1 layer sweep](step_1_layer_sweep.md) | `wi_binding`, `axes` in `layer_axis_map.yaml` | `axes[]` | Missing axis verdict, absence without a census, retrieval claimed from lexical evidence alone, or a hit without `disposition` |
| [2 cross-layer join](step_2_cross_layer_join.md) | Chunk bodies from Step 1 hits | `cross_layer_joins[]` | Join claimed with an anchor on only one side, span taken from payload metadata, or a relationship inferred from prose alone |
| [3 WI activity](step_3_wi_activity.md) | `wi_binding.codes`, Neo4j RAN1–5 | `activity` | WI query against TSG_RAN, specification counts that ignore duplicate `Spec` nodes, or clause-level claim without `MODIFIES_SECTION` coverage |
| [4 study + web](step_4_study_and_web.md) | Axes not recovered in Step 1 and `tr_sections` | `study`, `web_reinforcement` | Reporting a corpus absence as unknown or making a web claim without a URL and verbatim evidence |
| [5a bounds probe](step_5_synthesis.md) | Identifiers in tables (`constraint_bounds.identifier_form`), every partition actually queried in the sweep | `bounds_probes` | Attributing a neighboring field's range to this item, hardcoding partitions and treating unsearched zeros as missing corpus, or having the probe produce verdicts instead of records |
| [5b definition sites](step_5_synthesis.md) | Step 2 join anchors and backticked identifiers in synthesis input prose | `definition_sites` | Broadening exact title matches to partial ones, inferring kind from name shape, or accepting a candidate without a definition clause |
| [6 synthesis](step_5_synthesis.md) | All of the above and chunk bodies | 00, 01, and 02 documents, plus `provenance` | Sections that cannot be read on their own, claims without evidence, hidden gaps, guesses about internal engineering, or hand edits to generated outputs |

[`step_5_synthesis.md`](step_5_synthesis.md) covers the contracts for both follow-up probes (5a and 5b). Both modules' `Spec:` entries point there because the probes investigate inputs needed for the plan. The **canonical module-to-step mapping is `STEPS` in `run_case.py`**. A reader-facing table is in [`../README.md`](../README.md) §3.

## 3. Case deliverable contract

Use one case directory per feature.

```
docs/capability/feature-planning/cases/<FEATURE>_<slug>/
├── 00_feature_scope.md    ← feature definition, WI binding, releases, corpus boundary
├── 01_feature_plan.md     ← self-contained chapters by layer (Step 6)
├── 02_evidence_ledger.md  ← claims and evidence (chunkId, span, separate external URL)
└── retrieval_log.json     ← pipeline records
```

Use the confirmed WI base code, such as `NR_Mob_enh2`, for `<FEATURE>`. Use the uppercase feature keyword only when the WI binding remains unconfirmed. Use a short readable identifier for `<slug>`. Keep dates, versions, and `_FINAL` out of filenames.

> This section defines the core files and retrieval-log schema. See [`../README.md` §4](../README.md#4-case-artifacts) for synthesis inputs, split reading views, web views, and case descriptions. Keep regeneration in the case folder rather than adding a version subdirectory.

### 3.1 `retrieval_log.json` schema

Use the field names below verbatim when referring to them in step documents. This is a schema illustration, not a run record. The current producer emits schema version 4. See `synthesize.py` and each gate for required fields and supported versions.

```json
{"schema_version":4,"case_id":"","feature_keyword":"",
 "wi_binding":{"bound":true,"codes":[],"release":"","binding_rule":{"rule":"","title_match_total":0,"ranked":[],"runner_up":[],"tdocs":0,"crs":0,"release_distribution":[],"title_evidence":[]},"evidence":[{"wg":"","tdoc_count":0,"cr_count":0}],"catalog_seed":{"file":"","wids":[],"validated":false,"resolved":{},"note":""}},
 "axes":[{"axis_id":"","specs":[],"standard_concept":"","verdict":"recovered|absent|out_of_corpus|inconclusive","verdict_reason":"","lanes_exhausted":{},"identity_term_count":0,"serialized":{"used_hits":0,"omitted_duplicate":0,"omitted_over_top":0,"dropped_hits":0,"census_rows":0,"census_omitted":0},"probes":[{"kind":"semantic|lexical","lexical_class":"abbreviation|descriptive|anchor_identifier","lane":"","round":0,"method":"","query":"","collection":"","spec":"","top":16,"hits":[{"chunkId":"","score":0.0,"spec":"","sectionNumber":"","disposition":"used|dropped","reason":""}],"omitted":{"used_duplicate_chunkid":0,"used_over_effective_top":0,"dropped":0,"rule":""}}],"census":[{"collection":"","spec":"","matched":0,"total":0,"term":"","tokens":[],"identity":true,"lane":"","round":0,"method":"","text_field":"","latest_filter_applied":false}]}],
 "cross_layer_joins":[{"anchor":"","kind":"asn1_ie|mac_ce|dci_field|clause_citation|inter_node_message","pairs":[{"axis":"","chunkId":"","verbatim":"","pairs_in_axis":0}]}],
 "activity":{"skipped":false,"tdocs":{"RAN1":0},"crs":{"RAN1":0},"meetings":[{"wg":"","meeting":"","meetingNumberInt":0,"canonical":"","tdocs":0,"crs":0}],"companies":[{"company":"","tdocs":0,"crs":0,"per_wg":{}}],"cr_section_coverage":{"crs_total":0,"crs_with_spec_edge":0,"crs_with_section_edge":0,"ratio_spec":0.0,"ratio_section":0.0,"clauses_affected_text":{"filled":0,"of":0,"note":""},"spec_count_distinct_specnumber":0,"per_wg":{},"per_spec":{},"sections":[{"wg":"","spec":"","section":"","title":"","crs":0}],"note":""},"per_code":{},"codes_observed":[],"base_code":"","code_match":"","entry_relation":"","endpoints":{},"release":"","count_semantics":"","denominator_caveat":"","tail_caveat":"","crosscheck":{}},
 "study":{"trs":[{"tr":"","collection":"","chunkId":"","section":"","role":"","role_cue":"","score":0.0,"disposition":"used|dropped","reason":"","related_axes":[{"axis_id":"","via":"spec_number|join_anchor","basis":""}],"related_axes_note":"","query":"","release":"","meeting":"","agenda_item":""}],"scanned":{"elements":0,"used":0,"dropped":0,"drop_reasons":{},"rule":""},"selection":[],"term_selection":{},"summary":{},"gaps":[{"gap_id":"","condition":"","axis_id":"","gap":"","what_to_confirm":"","status":""}],"checks":{}},
 "web_reinforcement":[{"gap":"","gap_id":"","condition":"","axis_id":"","url":"","verbatim":"","retrieved_by":"claude-direct"}],
 "truncation":{"effective_top":0,"effective_top_source":"","hits":"","census":"","joins":"","study":"","totals":{"used_hits":0,"omitted_duplicate":0,"omitted_over_top":0,"dropped_hits":0,"census_omitted":0},"join_triage":{"generic_anchor_joins":{},"rejected_anchors":{}},"sources":[{"path":"","bytes":0,"sha256":""}]},
 "provenance":{"pipeline":"scripts/capability/feature-planning/run_case.py","answer_sha256":null,"regenerated":false}}
```

The log follows six invariants.

- **Each hit needs a `disposition`.** Dropping a top-ranked hit without a reason is blocking. To drop one, record `disposition:"dropped"` with a `reason`.
- **Use `absent` only after counting identity terms.** Each `census` row on the axis has an `identity` flag and at least one has `identity:true`. All-zero `total` fails the absence evidence form. A positive `matched` means the corpus contains a match. Neighboring terms (`identity:false`) cannot overturn an absence for identity terms. Use the corpus boundary check in §4.1 for an unloaded or out-of-scope partition. Retrieval failure alone does not establish absence.
- **An incomplete term search with zero results is `inconclusive`.** An `absent` axis's `probes[]` covers `abbreviation`, `descriptive`, and `anchor_identifier`. A zero in just one branch cannot close an axis.
- **Treat catalog seeds as candidates.** `wi_binding.catalog_seed.validated: false` is a valid declaration. It is a violation to confirm a binding from a seed without independent `evidence`, cite an unverified seed WID without qualification, or remove the block to evade the comparison.
- **Count what you omit.** Caps per probe and join keep all-axis hits, census rows, and joins from producing logs too large for gates to open. Record omissions in `truncation` and each probe's `omitted` count. Uncounted truncation is an unrecorded drop. `truncation.sources` records byte size and SHA-256 for each intermediate file so someone with the final log can check it against the original.
- `provenance.pipeline` records the entry-point path. Verify actual execution with the hashes of inputs and intermediate outputs plus the execution record. `provenance.regenerated` records the regeneration declaration.

The values in the block are placeholders. Three groups appear conditionally or at a later phase. When Step 3 is skipped, `activity` contains only `skipped:true` and empty count keys. `truncation.join_triage` has shape `{generic_anchor_joins:{count, by_kind, reason, sample}, rejected_anchors:{count, by_reason}}` and records only counts and examples for excluded joins. `axes[].serialized` and `probes[].omitted` account for Step 6 truncation and do not appear in the Step 1 intermediate log.

These fields document the reasoning: `binding_rule`, `verdict_reason`, `lanes_exhausted`, `identity_term_count`, `serialized`, `lane`, `round`, `method`, `omitted`, `scanned`, `selection`, `term_selection`, `role_cue`, `related_axes_note`, `condition`, `effective_top_source`, `per_code`, `crosscheck`, and `checks`. The invariants above describe required keys. Carry the additional fields into the final log so reasoning and checks remain visible without the intermediate logs.

### 3.2 What each file owns

- `00_feature_scope.md` defines what's covered, with measured WG counts for WI binding, releases, and questions outside the corpus such as internal modules, ownership, and effort. The other documents follow this scope.
- `01_feature_plan.md` is the plan itself. **Organize chapters by role** (UE, network, verification) and layers within them. Chapter list and order come from `document_skeleton` in `layer_axis_map.yaml`. Actor tags place action items in their chapters by `normative_actors[].side`. A layer can appear in UE and network chapters because the same specification gives both sides obligations. A layer engineer should be able to read their own subsection alone. Express cross-layer procedures as **lanes**, declared under `procedure_lanes` in `layer_axis_map.yaml`. Step-table columns are under `procedure_order`. See [`step_5_synthesis.md`](step_5_synthesis.md) for rendering details.
- `02_evidence_ledger.md` traces plan citations to evidence. One item can support several claims, and a claim can cite multiple rows. Check identifiers, body spans, and count criteria in their evidence sections. Keep sources outside the corpus in the web section with URLs and verbatim blocks.
- `retrieval_log.json` is the gates' main input for retrieval, verdicts, and provenance. Verify passage through the pipeline against input and intermediate hashes and the run record.

## 4. Gates

The grounding checks and overclaim patterns from `audit_answer.py` apply across deliverables. For this track, use the gates below as well. The existing gates alone did not cover its specific failures: a standards README passed 31 of 32 checks in the diagnostic documented in `../flywheel/audits/current_state_assessment.md` §7.2.

| Gate | What it checks | Main input |
|---|---|---|
| `check_feature_layer_coverage.py` | Each axis records retrieval evidence (chunkId and score) or a census-backed gap. Unrecorded axes and hit drops fail | `axes[]` in `retrieval_log.json` |
| `check_feature_corpus_boundary.py` | Blocks unsupported claims and guesses about internal modules, ownership, or effort. Web-backed claims need URLs and verbatim evidence | `01_feature_plan.md`, `02_evidence_ledger.md`, `web_reinforcement[]` |
| `check_feature_wi_binding.py` | Evidence for WI codes and releases. Looks for claims from `validated:false` seed WIDs and evidence of exact-match queries | `wi_binding` in `retrieval_log.json` and `00_feature_scope.md` |
| `check_feature_reader_contract.py` | Structure fits the reader's work. Blocks internal jargon in prose, missing role chapters, procedures merged across distinct triggers, and mixed-release sections | `01_feature_plan.md`, `layer_axis_map.yaml` |
| `check_feature_translation_lexicon.py` | Korean stems have been adjudicated. Blocks unadjudicated stems, internal terms and overtranslations, affixed variants of forbidden terms, forbidden words in declared renderer labels, and stale lexicon counts | `01_feature_plan.md`, `layer_axis_map.yaml`, `translation_lexicon.yaml` |
| `check_feature_absence_vocabulary.py` | Consistent wording for missing or unverified items, checking ambiguous or retired labels, missing evidence for a label, and missing definitions for readers | `cases/**/*.md`, `absence_vocabulary` in `layer_axis_map.yaml` |
| `check_feature_decidability.py` | Engineers can judge what to implement and when it is complete. Checks missing or wrong actors, incomplete bounds, and missing completion criteria | `01_feature_plan.md`, `retrieval_log.json`, `layer_axis_map.yaml` |
| `check_feature_flywheel_store.py` | Checks ID format and collisions, references, namespace isolation, taxonomy and registry parity, counters, gates for `enforced` rules, and parity between documented and implemented checks | `flywheel/lessons/*.yaml`, gate scripts, runner |
| `check_feature_span_provenance.py` | Compares the ledger and verdicts with the corpus. Checks collection resolution, existing chunkIds, exact body spans, and matching identity terms for recovered axes | `02_evidence_ledger.md`, `retrieval_log.json`, Qdrant corpus |
| `check_feature_docs_layout.py` | Compares the documentation tree with its placement contract. Flags undeclared root entries, missing or wrong-type entries, and broken local links. Checks the tree rather than an individual case | Placement table in `README.md`, `docs/capability/feature-planning/` |
| `check_feature_byproduct_layout.py` | Checks external log and script directories against declared names, runner registration, and module reachability | Byproduct table in `README.md`, case retrieval logs, `logs/capability/feature-planning/`, `scripts/capability/feature-planning/`, runner |
| `check_feature_judgment_output.py` | Checks that outputs make judgments. Flags missing or incomplete rows, undeclared labels, undisclosed counts, missing anchor entries, reversed dependencies, broken navigation, misrouted layers, and inconsistent actor tags by item kind | `01_feature_plan.md`, `retrieval_log.json`, `synthesis.json`, and `judgments`, `document_skeleton`, and `owner_groups` in `layer_axis_map.yaml` |
| `check_feature_constant_column.py` | Finds constant columns, including ineffective verdict columns and columns still present after being marked folded. Fold a contract column only if its value is preserved above the table and the shared parser can reconstruct it unambiguously. Remaining constant contract columns are advisory | Case `*.md` files and `table_rendering`, `evidence_ledger.tables`, and `judgments` in `layer_axis_map.yaml` |
| `check_feature_ui_view.py` | Checks current web content, declared names and section payloads, matching order and counts, resolved owners, source and search links, and valid types. An actually absent `ui/` is SKIP | `retrieval_log.json`, `ui/`, and `01_feature_plan.md` in the case directory |

Common rules:

- Exit code 0 means no blocking FAIL. Read output for each PASS, FAIL, and SKIP and what it covered. BLOCKING and ADVISORY are distinguished by whether `--strict` is passed to the underlying tool.
- Register a gate as a `(name, argv)` tuple in the `tools` list of `main()` in `scripts/common/data-integrity/run_all_integrity_checks.py`. It can live outside `data-integrity/` (`../flywheel/audits/current_state_assessment.md` §7.4).
- Place these gates in `scripts/capability/feature-planning/`. They span phases and consume all five WG partitions, so the WG-first layout does not apply (`../README.md` §2).

### 4.1 What each gate fails

Check names appear verbatim in the output, in a line such as `[FAIL] blocking <게이트>/<검사>`. Use the name to identify which contract failed.

**`check_feature_layer_coverage.py`** — verifies the complete axis set and the evidence appropriate to each verdict

| Check | Blocking FAIL condition |
|---|---|
| `artifact.retrieval_log` | Missing, unreadable, or invalid `retrieval_log.json`, unsupported integer `schema_version`, invalid root object, axis list, string `axis_id`, or nested probes, hits, or census entries. Census counts accept integers or numeric strings satisfying `0 ≤ matched ≤ total`; `identity` is boolean |
| `axis.universe` | Missing or duplicate `axis_id` in `axes[]` compared with `layer_axis_map.yaml`. The boundary gate tracks added foreign axes |
| `axis.verdict_vocabulary` | `verdict` is outside `recovered`, `absent`, `out_of_corpus`, or `inconclusive` |
| `axis.evidence_form` | `recovered` with no `used` hit with `chunkId` and `score`; `absent` with no identity-term census, undeclared term branches, all identity-term `total` counts zero (unloaded corpus), or identity-term `matched>0`; or `inconclusive` with no probes. Judge absence from identity terms only. Neighboring terms such as `handover` and `mobility` do not establish feature attribution by co-occurrence |
| `axis.semantic_evidence` | A `recovered` axis lacks a scored hit with `kind:"semantic"`, so retrieval is supported only by lexical evidence |
| `axis.vocabulary_exhaustion` | An `absent` axis has not exhausted `abbreviation`, `descriptive`, and `anchor_identifier`. Use `inconclusive` instead |
| `axis.hit_disposition` | A hit is neither `used` nor `dropped`, or a dropped hit has a blank `reason` |
| `contract.spec_field_declared` | A kind in `collection_contracts` omits `spec_field`. Use explicit `null` when the payload has no such field so readers can distinguish intentional absence |
| `probe.spec_discrimination` | A `used` hit identifies a different spec from the spec declared in the query for that collection kind. Hits without an identifiable spec are counted as undecidable, not passed |
| `census.spec_discrimination` (advisory) | For `total>0` checks pairs with identical collection, token, `matched`, and `total` but different specs. Matching counts can be valid, so collisions yield SKIP. Compare real hit/spec evidence or filter checks. Comparable rows with no collisions yield PASS, and no comparable rows yield SKIP |
| `plan.axis_chapters` (advisory) | The plan identifies an axis by none of its ID, standards concept, or specification number |
| `axis.absence_stated` | Outside code examples, a subsection fails to state an evidence-gap verdict for a recovered axis. Axes without recovered evidence are out of scope for this check. Zero applicable axes yields SKIP |
| `axis.cross_axis_only_disclosed` | Outside code examples, prose fails to disclose that evidence for a loaded spec comes entirely from cross-axis contributions, CRs, or TRs rather than the layer's own normative prose |
| `axis.declared_spec_cited` | A subsection cites none of its declared target specs |
| `axis.reason_machine_echo` | Reader prose repeats the machine verdict reason from the log |
| `axis.zero_recovery_disclosed` | Outside code examples, a subsection fails to name a target spec with zero evidence records |
| `census.body_claim_form` | Outside code examples, the body is missing some census-backed absence claims in the declared form |
| `overview.count_column_matches_log` | A summary value disagrees with `overview_table.count_columns[].log_path`, columns differ from the declaration, or the table is missing. A display cap cannot stand in for the full retrieval count |
| `axis.state_matches_evidence` | Evidence status in a section opening or the summary disagrees with what the layer cites. When retrieved evidence lacks the target standard's normative body, use `axis_title_correspondence.no_own_body_state` rather than copying the retrieval verdict. No status entries is FAIL |
| `scope.state_reason_paired` | A nondefault status in the scope table lacks a reason, including placeholder blanks. The default `scope_table.reason_optional_state` is exempt. No applicable rows is FAIL |

**`check_feature_corpus_boundary.py`** — checks that scope labels reflect loaded data and recorded evidence

| Check | Blocking FAIL condition |
|---|---|
| `artifact.body_readable` | `OSError` or `UnicodeDecodeError` when reading the target UTF-8 body |
| `boundary.absent_requires_in_corpus` | All target specs on an `absent` axis are outside the corpus, or the census has no `total>0` row. Distinguish an unpopulated corpus from absence in populated data |
| `boundary.out_of_corpus_justified` | A loaded spec is labeled `out_of_corpus` without a census record establishing `total=0` |
| `boundary.out_of_corpus_no_receipt` | An `out_of_corpus` axis has a `used` chunkId |
| `boundary.foreign_axis_declared` | A foreign axis, such as internal software modules, is neither `out_of_corpus` nor `inconclusive`, has a corpus source record, or is mentioned without saying its evidence is outside the corpus |
| `boundary.web_reinforcement_form` | A blank `gap`, `url`, `verbatim`, or `retrieved_by` in `web_reinforcement[]`, or a URL outside the `http(s)://` form |
| `boundary.web_marked_in_body` | No body location for a web-backed claim, or no out-of-corpus marker at its citation |
| `boundary.foreign_spec_marked` | The body refers to an unloaded spec without a nearby scope or web-source marker |
| `census.partitions_exhausted` | The denominator omits some collections containing that spec. Derive the complete denominator from the corpus, not a hand-maintained list |
| `boundary.declared_marker_recognized` | The gate does not recognize a declared out-of-corpus marker or no marker is declared. This case-independent check deliberately uses vocabulary independent of the declaration |

**`check_feature_wi_binding.py`** — verifies WI and release evidence and disclosure of unresolved bindings

| Check | Blocking FAIL condition |
|---|---|
| `artifact.scope_doc` | Missing or blank `00_feature_scope.md` |
| `wi.binding_declared` | Missing `wi_binding` or nonboolean `bound` |
| `wi.codes_present` | `bound:true` with no `codes`, or `bound:false` with approximate WI codes attached |
| `wi.evidence_counts` | `bound:true` without `evidence[]`, undeclared WG labels, noninteger counts, or a zero sum of `tdoc_count+cr_count` |
| `wi.codes_in_scope_doc` | The WI code in the log is missing from `00_feature_scope.md` |
| `wi.unbound_disclosure` | `bound:false` without the `disclosure.unbound` text in the scope document |
| `wi.release_scope` | Blank `wi_binding.release` or no matching release in the scope document |
| `wi.catalog_seed_validated` | Missing seed file; a feature with a declared seed but no `catalog_seed` or seed WID in `wids`; or unverified seed used to confirm a binding without independent `evidence` or cited without the declared `unvalidated_disclosure_markers` |
| `wi.release_consistency` (advisory) | An out-of-scope release token in the body without an explanation |
| `wi.suffix_axis_coverage` (advisory) | A measured WG's corresponding suffix axis (`-Core`, `-Perf`, or `-UEConTest`) is missing from `codes` |
| `cr.harvested_value_repaired` | A harvested identifier in a step record violates its declared repair rule (`harvested_value_repair.seats`), such as a CR number still written as a floating-point value. Looks at stored values without rerunning the pipeline. No occurrences of the declared field yields SKIP |
| `wi.release_bindings_grounded` | Insufficient evidence for release-specific bindings, including the connection between the search identifier for that release and the WI code found |

**`check_feature_reader_contract.py`** — checks the structure and vocabulary from the reader's perspective

| Check | Blocking FAIL condition |
|---|---|
| `artifact.plan_doc` | Cannot open `01_feature_plan.md`, or wrong file type, read permissions, or UTF-8 error in the scope or an additional declared body. Actual absence is allowed for optional bodies |
| `vocab.coined_term_in_body` | A term from `audience_vocabulary.coined_terms[].term` occurs in non-exempt prose |
| `vocab.verdict_surface` | A verdict token such as `recovered` occurs in non-exempt prose. Use `verdict_surface` wording |
| `vocab.glossary_sync` | The terms marked `[SPECTRA-coined]` in `glossary.md` and the `coined_terms` declarations disagree in either direction |
| `skeleton.role_chapters` | Missing or reordered `document_skeleton.chapters` |
| `skeleton.actor_chapter_placement` | An action's actor tag `side` differs from that of its chapter |
| `skeleton.name_slot_form` | A question appears where the declaration requires a name (`title`, `columns`, or `*_column`). Questions belong in the axis `question` slot. A terminology check will not catch this structural problem |
| `lane.declared` | Procedure steps appear without lanes, merging procedures with different triggers |
| `lane.trigger_grounded` | A lane has no trigger prose or the trigger has no supporting chunkId |
| `lane.step_assignment` | The procedure table has no data rows or a step row belongs to no lane |
| `release.split_required` | A narrative unit cites two or more release infixes but has no release-specific subsections |
| `release.base_then_delta` | Sibling release sections are not in ascending release order |
| `release.untagged_claim` | A release claim lacks matching evidence from an infix, identifier, or source edition, or the retrieval record or body cache has read, UTF-8, JSON, or binding errors |
| `lane.step_means_declared` | A step table has no data rows, an undeclared exchange-method label, or a step with a peer labeled as local-only handling |
| `vocab.machine_token` | A machine token from the declarations survives in prose |
| `vocab.protected_keep_source` | A standards term marked `keep_source` is translated into Korean, including forms with attached particles or inflections |
| `vocab.protected_unify` | A concept uses a label other than its `unify` declaration |
| `vocab.protected_pair_first_mention` | The first use of a `pair_first_mention` label lacks its standards term |
| `vocab.protected_declaration` | The protection declaration itself is invalid, such as an unknown action. The three checks above cannot apply it |
| `vocab.protected_candidates_adjudicated` | A terminology candidate extracted by comparing the plan and cited source does not have a declared decision. Reviewers' lists are samples, not exhaustive lists. Ledger read failure is also FAIL, and examples in code blocks are excluded |
| `vocab.match_rule_declared` | The declared matching rule differs from its implementation, or `prefix_min_term_length` is not a positive integer. Length uses actual syllable counts, with booleans, floats, and strings excluded |
| `release.row_own_evidence` | A section has evidence for its own release, but an individual row cites only another release |
| `release.row_identifier_release` | An identifier is placed under an earlier release than its corpus name (`-rNN`) requires |
| `release.inline_label_identifier` | A release manually written in prose or a cell conflicts with the identifier on that line |
| `release.row_unadjudicated` (advisory) | A release-claim row is covered by neither infix evidence nor identifier-registry checks. Report that no rows were applicable when there are zero rather than SKIP. This remains advisory until the row-level evidence contract is defined. The working session reviews evidence and impact and verifies any change under AGENTS.md §3.1 |
| `artifact.unmapped_stated` | An unmapped cell in the control artifact table is blank. Use the declared wording in `control_artifact_map.unmapped_axes` to distinguish inapplicable from not found |
| `artifact.unmapped_axis_grounded` | A missing-value label contradicts the underlying state. Check whether the cell uses the declared status, whether a claimed missing value names an artifact present in the definition-site register, and whether a step marked inapplicable nevertheless mentions an artifact of that kind. The latter check is one-way. Register read, UTF-8, or JSON errors fail. Actual absence of the register yields SKIP |
| `artifact.coverage_stated` | No data rows, no per-lane count of mapped steps beneath the table, or a count that does not match the table. Ignore count examples in code blocks |
| `parts.present` | Split-view files do not match the declaration |
| `parts.byte_identical` | Concatenating the split text fails to reproduce the full UTF-8 text. This comparison normalizes CRLF and LF |
| `parts.index_current` | The split-view index does not point to the current plan |

**`check_feature_translation_lexicon.py`** — verifies that Korean terms in the body have been adjudicated

| Check | Blocking FAIL condition |
|---|---|
| `lexicon.present` | Missing or unreadable `translation_lexicon.yaml` |
| `body.readable` | Missing `01_feature_plan.md` |
| `lexicon.every_stem_adjudicated` | A mechanically extracted stem is in neither the lexicon nor the declaration. Treat the unlisted stem as unadjudicated, not accepted. Both lexicon generation and the checker use `plan_doc.body_stems` |
| `lexicon.no_flagged_term_in_body` | Body prose still uses a form labeled `생산자어휘` (producer jargon) or `과번역` (overtranslation) |
| `lexicon.coined_term_boundary` | A forbidden coinage survives with a prefix or ending. The `eojeol_affix` rule is declared in `audience_vocabulary.match_rule`. Before prefix matching, `미결박` appeared 60 times across six versions. Prefix matching applies only to forms at least `prefix_min_term_length` syllables long. A morpheme before a one-syllable stem may form another Sino-Korean word rather than an inflection, as with `비축` and `압축` |
| `lexicon.declared_surface_clean` | A renderer declaration (`*_surface`, `*_column`) contains a forbidden coinage that would otherwise bypass the body check |
| `lexicon.self_description_current` | The lexicon's section counts, `source.terms_recorded`, or contract output list disagree with its contents |
| `lexicon.self_description_stem_count` | `source.stems_in_body` disagrees with the body stem count for its declared version. If the declaration points to another version, report SKIP instead of passing an unmade comparison |

**`check_feature_absence_vocabulary.py`** — checks consistent wording for missing values

| Check | Blocking FAIL condition |
|---|---|
| `absence.declared` | No declaration of axes or retired wording in `absence_vocabulary`. An empty declaration is SKIP, not PASS |
| `artifact.pages` | No case Markdown bodies (`*.md`) to inspect. Report SKIP instead of passing |
| `absence.axis_surface_distinct` | Labels overlap or one is a prefix of another, giving one cell multiple meanings |
| `absence.retired_surface_gone` | Retired wording reappears as a whole table cell. Substrings in prose and exempt labels in `absence_vocabulary.exempt` are not checked |
| `absence.retired_surface_not_prescribed` | A declaration still instructs the renderer to use retired wording. The historical record in `absence_vocabulary` is exempt |
| `absence.no_local_minting` | A declaration elsewhere repeats an axis label as a literal. Use the source vocabulary or `surface_from` rather than letting copies drift. The vocabulary and blocks citing `surface_from` are exempt. Missing axis or `binding.no_local_minting` declarations yield SKIP |
| `absence.axis_keyed` | A used status axis is missing from the terminology table defined by `absence_vocabulary.key_block.columns`. Missing column declarations or zero labeled cells yield SKIP |
| `absence.cited_axis_grounded` | A row using an axis with `requires_citation` in `absence_vocabulary.axis_evidence_rule.licenses[]` has no citation or repeats missing-value wording in its place. Zero term matches under the tested wording cannot establish that a standard leaves an implementation choice open. No applicable rows yields SKIP |
| `absence.reader_key_present` | No body contains the terminology explanation distinguishing the three axes under `absence_vocabulary.key_block.heading` |

**`check_feature_decidability.py`** — checks that engineers can act on the claims and judge outcomes

| Check | Blocking FAIL condition |
|---|---|
| `artifact.plan_doc` | Missing `01_feature_plan.md` or UTF-8 read error (`OSError` or `UnicodeError`) |
| `artifact.case_inputs` | Retrieval log or body cache is a directory, broken link, or another unreadable non-file, has read or JSON errors, or has invalid field shapes. Actual absence of optional inputs follows each check's existing SKIP rules |
| `actor.tag_present` | An action is missing its actor tag |
| `actor.tag_vocabulary` | An actor tag is outside `normative_actors[].surface` |
| `actor.axis_correspondence` | An actor is outside the union of its declared `normative_actors[].axes` and the axes where retrieved prose establishes it as a normative subject. Restricting checks to a hand-maintained declaration would reject valid tags: 5 of 10 actors with finite axes were observed as normative subjects outside their default axes |
| `bounds.table_form` | Bounds table columns differ from `constraint_bounds.table.columns` |
| `bounds.cell_domain` | A `최소` or `최대` cell is blank, a dash, or outside `cell_domain`: a number, `규정 없음`, or `근거 못 찾음` |
| `bounds.unrecovered_requires_probe` | An item labeled `근거 못 찾음` lacks a corresponding lookup in `retrieval_log.json` |
| `completion.recovered_axis_block` | A layer with target normative evidence confirmed by `own_body_specs` lacks the completion table under the declared heading |
| `completion.entry_form` | No judgment rows, an empty observable, or missing chunkId evidence for a row not labeled `근거 못 찾음` |
| `completion.failure_paired` | A success criterion lacks its paired failure criterion |
| `completion.both_readings` | The table omits one of the two readings (`절차` procedure or `구현` implementation), so runtime and development completion are not distinguished |
| `completion.cell_vocabulary` | A `판정 대상` or `판정` cell is outside `reading_surface` or `outcome_surface` under `completion_criteria.table` |
| `actor.cue_in_evidence_body` | The tagged actor is not a subject in the cited body. Check both a named layer entity and the generic UE when used as normative subjects |
| `actor.uncontrasted_subject_absent` (advisory) | Body evidence for an unconfirmed actor contains a normative subject matching the open form (`cue_form`, `open_subject`). This distinguishes a subject outside declared vocabulary from evidence lacking any subject. The open form cannot distinguish actors from mechanisms, so it does not establish attribution. Consider making it blocking when `normative_actors` defines the relevant subject |
| `completion.table_header` | The completion table header differs from the declaration, preventing its downstream checks from finding the table |
| `completion.anchored_to_lane_step` | A completion row does not link to a procedure and step |
| `completion.anchor_lane_discriminated` (advisory) | A completion row cites no chunkId unique to the linked lane. The previous check verifies lane/step existence. Procedures may share normative evidence, but `completion_criteria.table` has no field for that, and the same author produces both compared tables. Consider making this blocking when shared evidence can be represented |
| `completion.rows_distinguishable` | Repeated completion wording across or within axes |
| `artifact.linked_in_step_evidence` | A control-artifact name is not in the body evidence for the same-numbered step, or that step is missing. Compare the name without its release suffix and recognize suffixed body forms. Missing body records yield SKIP |

**`check_feature_span_provenance.py`** — verifies the ledger against live source text

| Check | Blocking FAIL condition |
|---|---|
| `artifact.ledger_tables` (advisory) | `02_evidence_ledger.md` lacks a table kind declared in `layer_axis_map.yaml` |
| `ledger.receipt_resolvable` | No logged collection resolves an evidence record |
| `ledger.chunk_present` | The collection lacks the cited chunkId |
| `ledger.span_in_body` | The cited span is absent from the exact chunk **body**, including metadata such as a title or IE name used as body text |
| `ledger.destination_earned` | A location uses `evidence_ledger.destination.absent` even though the payload contains a destination. Check every declared lookup in order. A missing absence label declaration yields SKIP. With zero marked rows, report that count as the PASS reason |
| `ledger.condition_in_tree` | A cited body contains an indented normative condition tree (`N>`), but the ledger's condition omits the tree, drops an ancestor condition, or fails to match a contiguous source range. If no cited source has a tree, report SKIP |
| `span.body_cache_receipted` | Body cache read, JSON, or entry shape error; absent or empty cached body for a cited chunkId; or disagreement between the saved body or collection and its source record. Compare live text by collection and chunkId, distinguishing a saved prefix from different text. Missing or empty cache or no applicable citations yields SKIP with the reason. Corpus lookup failures are tracked separately by `corpus.retrieval_complete` |
| `axis.verdict_grounded` | A `recovered` axis's chunk contains no Step 0 identity terms, or an existing Step 0 record cannot be read or parsed. No Step 0 record or no identity terms yields SKIP with the reason |
| `corpus.retrieval_complete` | A corpus lookup fails while adjudicating the case. This invalidates the run rather than the output and leaves its other PASS/FAIL decisions pending |
| `corpus.chunk_id_unique` (advisory) | Multiple points in a collection share a chunkId. This is an ingestion observation rather than a case defect |
| `span.body_citations_in_ledger` | A plan citation has no ledger row, or the plan has no detectable citations |
| `span.body_citations_recorded` | A cited chunkId is not in the retrieval record, even if the ledger omitted it |
| `bounds.numeric_in_cited_evidence` | A numeric endpoint falls outside the range at the row's own citation. A field can have different ranges under different parent IEs, so use the cited context rather than a name-wide range |
| `bounds.not_recovered_absent` | A field labeled `근거 못 찾음` does have a retrievable value |
| `bounds.symbolic_out_of_corpus` | A cell names a symbolic constant whose definition can still be retrieved in the corpus |
| `artifact.name_at_definition_site` | The artifact name is missing from its own cited definition site. The kind's `resolution` declaration defines where to look, such as the section title, the name field (`capability.feature`), or a parent IE body. F1AP message bodies, for example, need not repeat the section's name |
| `artifact.kind_from_definition_site` | The definition site is not in the declared specification and clause group for its artifact kind. For example, TS 38.473 defines messages in §9.2 and IEs in §9.3 |

This gate queries the corpus directly. An unavailable vector database produces FAIL rather than SKIP. That identifies an incomplete validation run, not a product defect.

The tables give the contract for each check. Triggering a blocking FAIL exits 1. Advisory results and SKIP for no applicable input are separate states. See each counterexample test record for its conditions and output. Update the corresponding table in the same change as a gate.

This track uses different vocabulary constraints from board-facing reports. The board's `check_audience_leak_primary` disallows `Qdrant`, `Neo4j`, and `chunkId`, but a plan for implementers needs chunkIds in the evidence column (`../flywheel/audits/current_state_assessment.md` §7.2). The first external review showed how production-side jargon made a plan difficult to read in the development team's terms.

Keep pipeline-only words such as `축`, `회수`, `결손`, `조인`, `전제선`, `probe`, `census`, and `verdict` out of the reader's prose. Terms from 3GPP architecture such as `gNB-CU`, MAC entity, `F1AP`, and DCI remain appropriate. The list comes from `audience_vocabulary` in `layer_axis_map.yaml` and is cross-checked in both directions with `[SPECTRA-coined]` in `glossary.md`. Exempt areas include evidence-column chunkIds, code blocks, the ledger, and the terminology appendix.

**`check_feature_flywheel_store.py`** — checks the lessons store rather than a specific case

| Check | Blocking FAIL condition |
|---|---|
| `artifact.store_files` | Missing or unparseable declared store file |
| `store.id_format` | ID does not follow the track's declared prefix |
| `store.id_unique` | Duplicate ID within one list or across kinds |
| `store.fk_integrity` | A reference field points to a nonexistent record |
| `store.number_space_isolation` | IDs or references use the answer track's namespace and can be confused with its rules |
| `store.taxonomy_registry_parity` | A rule exists only in the taxonomy or only in the registry |
| `store.counters` | Reported counts disagree with measured counts |
| `store.doctrine_enforcement_pair` | An `enforced` rule has no gate file, or the runner AST lacks its basename in a string literal other than a comment or docstring. Static registration is separate from observed invocation and blocking behavior, which belong in regression results |
| `store.cycle_records` | A `closed` cycle lacks its record directory |
| `store.cycle_registered` | An existing record directory is not listed in `stats.cycles`. Start the comparison from both sides so unregistered cycles are visible |
| `store.evidence_paths` | A pattern's `affected_components` or recipe `location` is nonexistent, or a path marked `(삭제됨)` (removed) still exists. Zero path-like citations also fails. This bidirectional check covers YAML references beyond the Markdown link gate |
| `contract.gate_rows_documented` | A blocking row emitted by a gate is missing from these tables or the docs name a row it no longer emits |
| `contract.figures_current` | A measured gate-row count differs from `stats.cumulative.gate_rows`, a measured name is missing, the declaration includes an unknown name, or the declaration is missing |
| `contract.gate_version_current` | A module's `__version__` and its docstring's latest `## Changelog` entry disagree, a versioned module lacks a changelog entry, or no versioned module is found. Keeping both values unchanged while editing code is outside this check. `contract.gate_rows_documented` identifies a resulting row-count change |
| `store.nothing_adjudicated` | No check rows were adjudicated |

**`check_feature_docs_layout.py`** — verifies placement for the documentation tree rather than a case

| Check | Blocking FAIL condition |
|---|---|
| `artifact.docs_root` | The documentation root directory is missing |
| `contract.placement_declared` | The governing document, placement section, or declarations read from its table are missing |
| `layout.root_undeclared` | A root file or directory has no declared place. Update the placement table before adding a new kind |
| `layout.declaration_resolves` | A declared item is missing or its file/directory type disagrees with the declaration |
| `layout.links_resolve` | An in-tree link between documents is broken. This gate excludes external `http` and `mailto:` links. Zero local links to test also fails |

**`check_feature_byproduct_layout.py`** — verifies placement in the related log and script directories

| Check | Blocking FAIL condition |
|---|---|
| `contract.byproduct_declared` | Missing governing document, byproduct contract or one of its two subsections, or declarations parsed from the tables. If the contract cannot be read, the two trees cannot be checked in that run |
| `artifact.logs_root` | The log path is not a directory. Actual absence yields SKIP because logs are regenerated and are not tracked in a fresh clone. The code checks still run |
| `logs.entry_kind` | A top-level log entry is not a directory. These names identify case versions |
| `logs.case_id_declared` | A log folder matches neither a `case_id` from the case retrieval records at `cases/<case_id>/retrieval_log.json` nor a documented naming pattern. Also fails when the table does not give the lookup path, no records are found, or a record lacks `case_id`. A declared case need not have a log folder. Declare any exceptions, such as a counterexample harness's temporary directory |
| `artifact.scripts_root` | The code tree directory is missing |
| `scripts.entry_declared` | Top-level item matches none of the declared names. This prevents notes, intermediate JSON, and nested directories from arriving there without a placement rule |
| `scripts.gate_registered` | A gate name is absent from the runner, the declared registration file is missing, or no gate can be found |
| `scripts.module_reachable` | A module other than a gate or counterexample harness is neither imported within the tree nor an entry point. Standalone counterexample harnesses are exempt (see the warning in `../README.md` §6) |

**`check_feature_judgment_output.py`** — checks that outputs draw conclusions rather than simply reproducing evidence

| Check | Blocking FAIL condition |
|---|---|
| `judgment.declared` | The axis map declares no judgment kinds |
| `judgment.kinds_present` | A required judgment heading is missing, its table lacks both data and an absence marker, or a declared judgment kind appears nowhere. Ignore code examples and header-only tables. No chapters declaring judgments also fails |
| `judgment.rows_adjudicated` | Empty cell among the two evidence cells, derivation rule, and verdict; undeclared verdict or reason; rule absent from both table and prose below it; or unadjudicated rows without a reported count and denominator. Also fails when there are no judgment data rows outside code blocks |
| `judgment.anchor_recorded` | A cross-layer anchor is missing from the name index or the table itself is absent. Retrieval-record read or JSON errors, nonobject root or join, nonlist `cross_layer_joins`, and nonstring or blank anchors also fail. This distinguishes evidence not shown from evidence never searched |
| `judgment.order_consistency` | A prerequisite is satisfied by the same or later step, the verdict disagrees with that calculation, or no satisfying step is named without an undecidable marker. Missing order table also fails |
| `navigation.entry_points` | Missing contents table, chapter set or order not as declared, a broken section reference, or skipped heading depth |
| `owner.self_sufficiency` | The emitted routing table differs from the owner distribution recalculated from declarations, routing table missing, or a layer owned by a recipient is missing under that owner's chapter. Also fails synthesis read or JSON errors, nonobject root, `axes`, or axis, and declared item kinds that are not lists of objects. The check recalculates routing without invoking synthesis |
| `routing.kind_tag_parity` | Within an axis, some item kinds have actor tags while others lack them. Also fails the synthesis input errors listed under `owner.self_sufficiency`. Declared fallback and axis-based routing are valid. No axis with at least two kinds also fails |

**`check_feature_constant_column.py`** — checks that columns distinguish their rows

| Check | Blocking FAIL condition |
|---|---|
| `table.declared` | `table_rendering.constant_column` missing in the axis map. The remaining checks do not run if this entry-point check fails |
| `table.constant_column` | A table with at least two data rows has a column constant across rows. Put the shared value above the table where it can still be read and remove the repeated cells at rendering time. Zero tables yields SKIP, but a case with no adjudicated blocking rows fails `case.nothing_adjudicated` |
| `table.constant_verdict` | A declared verdict column is constant. Describe the common verdict, count, and actual decision rule above the table and fold the column. Preserve per-row evidence and rules and ensure the common parser restores rows unambiguously. A shared verdict in this sample is not a general invariant. Zero declared verdict kinds yields SKIP |
| `table.fold_note_consistent` | A folded-column note refers to a header still present in the following table. Zero fold notes yields SKIP |

| Check | Advisory FAIL condition |
|---|---|
| `table.contract_constant_column` | A table under `evidence_ledger.tables` retains a constant column. Fold it only when the value is preserved above the table and the shared parser reconstructs rows unambiguously. Otherwise keep the column and the advisory |

**`check_feature_ui_view.py`** — checks that the web view's content, navigation, and search reflect the current case

| Check | Blocking FAIL condition |
|---|---|
| `artifact.delivery_resolved` | Missing case retrieval record, nonobject or invalid JSON, or `case_id` that is not a nonempty string. Read the identity from `retrieval_log.json`, not version directory names or ancestry tables. Case-specific checks do not run if resolution fails |
| `artifact.ui_present` | The `ui/` path is a file or broken link, the view set (`index.html`, `view.css`, `view.js`, `data.js`) is incomplete, the JSON or nested arrays are invalid, or `view.js` cannot be read. True absence yields SKIP to mark what was not checked |
| `view.not_stale` | The view's answer hash differs from the current body, or its declared case name differs from the directory. A stale view can look plausible while presenting outdated content |
| `view.fields_backed` | A name read by `view.js` is missing from top-level data. Exclude local assignments. Zero detected reads fails because the code may have changed shape |
| `view.payloads_complete` | Invalid payload reads, JSON, or nested types; a referenced chapter (in contents, items, or judgments) has no payload; a chapter payload has no reference; a cross-cutting payload named by the UI is missing or unused; a payload name has no declared chapter or cross-cutting slot. Compare chapter payloads with their outline and cross-cutting payloads with the UI references separately. Zero referenced chapters or payload calls fails |
| `view.part_shape_matches_kind` | A chapter payload lacks its required `items`, `judgments`, or `blocks`; or a cross-cutting payload is empty or contains the chapter shape. Zero payloads fails. A presence-only test would miss a payload overwritten by a producer using the same name |
| `view.outline_matches_page` | The split body cannot be read, the view's chapter number, title, or section order differs from the current body, or a section anchor differs. Zero comparable chapters fails |
| `view.counts_agree` | Counts are not nonnegative integers excluding `bool`, `agree` is not `true`, owner/chapter rows are duplicated, the body declaration, view count, and actual payload count disagree, or items use an owner absent from the count table. No comparable rows fails |
| `view.owner_resolved` | A name's owner is blank or outside the owner list. Missing owners list or names index fails, and zero names yields SKIP |
| `view.links_resolve` | A source or chapter payload is nonexistent, or a search result points to an unloaded item. Paths reconstructed from stale split naming can fail without warning. Search rows with zero resolvable destinations fail |
| `view.search_reads_body` | The body search code is missing, not called for each chapter, a split body is empty, or a heading lacks an HTML result anchor. Searching only item, name, and step indexes misses prose and tables. Zero searchable chapters or headings fails |
| `view.index_hands_over_query` | Case index absent or unreadable, missing query input or case links, or query not handed to the case view. The index contains names and counts while full-text search runs in each case view. This check runs once across cases |
| `view.reader_words` | A declared screen file is unreadable or reader-facing wording includes `audience_vocabulary.coined_terms`. Use the same vocabulary as the Markdown gate. `audience_vocabulary.screen_surfaces` names the surfaces and exempts comments and strings without Korean characters. A surface with zero extracted reader lines fails. This check runs once across cases |

**Common entry-point checks**

The checks below run at every gate entry point. The generic rules apply unless the gate's table provides a narrower requirement.

| Check | Blocking FAIL condition |
|---|---|
| `artifact.case_dir` | The requested case directory does not exist |
| `artifact.plan_doc`, `artifact.ledger`, `artifact.scope_doc`, and `artifact.retrieval_log` | The primary input is missing or unreadable. For the span gate, `artifact.ledger` also covers invalid retrieval-log reads, object shape, and retrieval-channel format. `artifact.plan_doc` includes body read and UTF-8 errors |
| `case.nothing_adjudicated` | Zero adjudicated rows. A renderer change can produce zero parsable rows, so treating that as PASS would hide a broken gate |
| `artifact.name_resolves` | No `case_id` in the retrieval log or resolving the ID points elsewhere. Assuming the path `cases/<case_id>/` breaks when versions are grouped under folders. If no record exists or a run names a directory outside the case tree, report SKIP instead of passing a lookup that could not run |

## 5. Improvements pair doctrine and enforcement

When an output defect appears, update **the rule and its check** together. Changing prose alone does not prevent recurrence.

- **Where to update the rule:** this document, [`glossary.md`](glossary.md), [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml), or the relevant step.
- **Where to add enforcement:** a gate in §4 or a new `check_*` function.

<a id="51-flywheel-에-태우는-절차"></a>
### 5.1 Run the improvement cycle

Use the eight steps in feature planning's [`../flywheel/process/improvement_loop.md`](../flywheel/process/improvement_loop.md). Standards Q&A answers one question, while feature planning turns one feature keyword into a multilayer plan. They keep separate improvement cycles because they produce and check different outputs. See [`../flywheel/README.md`](../flywheel/README.md) for the rationale and the linked process for the steps.

This document defines the following boundaries for the cycle.

- **Register defect classes, patterns, recipes, and rules in this track's store** [`../flywheel/lessons/`](../flywheel/lessons/README.md). Use a new `FP-` ID, not the answer track's `R`, `P-`, `FR-`, or `AP-`. Link recurring cross-track defects with `cross_track_reference` so retiring a rule on one side cannot remove the other side's identity.
- **Apply doctrine and enforcement in the places listed at the start of §5.** Those are what the rule and gate steps change.
- **Regenerate cases following §6.** Final output hand edits are not part of the cycle.
- **Evaluate individual case quality using the verification in [`step_5_synthesis.md`](step_5_synthesis.md).** The improvement cycle addresses whether the defect recurs.

### 5.2 When a fix is complete

A fix generalizes when a blind run in a separate session no longer reproduces the defect. Passing only the original case is insufficient. Use the next `FP-R` number in [`../flywheel/lessons/rule_registry.yaml`](../../../../capability/feature-planning/flywheel/lessons/rule_registry.yaml). An early design question was whether the answer registry should gain fields for tree and artifact kinds (`../flywheel/audits/current_state_assessment.md` §7.4). The decision was to keep a feature-planning registry instead. See the relationship with the answer flywheel in [`../flywheel/process/improvement_loop.md`](../flywheel/process/improvement_loop.md).

## 6. Accept feedback by regenerating

A direct edit to a verified plan leaves its saved hashes and execution records describing a different body. Put the correction into inputs and generation, then rebuild the plan and evidence records together.

- **Treat feedback as new input.** Update the probe, axis, or query to reflect the finding and regenerate the case.
- **Keep one current output set** per case. The [backup guide](../../../common/process/internal_backup_guide.md#1-what-belongs-in-the-backup) covers saving personal cases and intermediate records with the corresponding source version, configuration, source evidence, and DB. Keep older copies outside the active case and separate personal outputs from deployment Git history ([`../README.md` §4](../README.md#4-case-artifacts)).
- **Record the body hash.** Save the SHA-256 of `01_feature_plan.md` in `provenance.answer_sha256`. The audit recomputes it and a mismatch is a blocking FAIL, regardless of `provenance.regenerated`. On regeneration, update the actual body hash and the run record. Regenerate `00_feature_scope.md` and `02_evidence_ledger.md` with the plan even though the plan body is the one hashed.
- For the corresponding rule and board use, see [`../../../../scripts/capability/answer/answer_pipeline/system_prompt.md`](../../../reference/scripts/capability/answer/answer_pipeline/system_prompt.md).

<a id="7-미확정--사용자-결정이-필요한-항목"></a>

## 7. Open design and verification items

Use AGENTS.md §3.1 for technical design decisions. The items below still need supporting evidence and execution checks.

- `_ruleset_fingerprint()` in `board_write_retrieval_log.py` uses hashes of three answer-pipeline files (`../flywheel/audits/current_state_assessment.md` §7.1). Determine how to define the fingerprint for this track's own rules and gates.
- Check whether axis coverage behaves the same way for a feature other than LTM. Only one case was examined (`../flywheel/audits/current_state_assessment.md` §8).

## 8. Related authoritative references

- [`../../../../scripts/capability/feature-planning/README.md`](../../../reference/scripts/capability/feature-planning/README.md) — entry modules, shared helpers, and counterexample checks
- `../cases/LTM_probe/README.md` — historical development case, outputs, and regeneration (excluded from deployment: `docs/capability/feature-planning/cases/LTM_probe/README.md`)
- [`../../../tsg/build/standards/spec_chapter_map.yaml`](../../../../tsg/build/standards/spec_chapter_map.yaml) — spec, WG, and role mapping shared by axis-to-collection resolution
- [`../../../../scripts/capability/answer/answer_pipeline/spec_registry.py`](../../../../../scripts/capability/answer/answer_pipeline/spec_registry.py) — loader for the map
- [`../../../../ontology/config/feature_catalog.yaml`](../../../../../ontology/config/feature_catalog.yaml) — feature keyword seeds to verify against independent evidence
- [`../../answer/standards/query_standards.md`](../../answer/standards/query_standards.md) — Cypher sorting and commenting standards
- [`../../../common/standards/record_keeping_standard.md`](../../../common/standards/record_keeping_standard.md) — intermediate output location and retention
