# Step 3 — Work Item activity, contributors, and CR impact

**English** · [한국어](../../../../capability/feature-planning/steps/step_3_wi_activity.md)

> See [`process.md`](process.md) for the workflow and output contract, [`glossary.md`](glossary.md) for terms, and [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) for the machine-readable contract.

## Purpose

Use the Work Item (WI) codes from Step 0 to count records in the currently loaded graph. This shows when and how often a feature was discussed, which companies submitted contributions, and which specifications and clauses CRs address.

Steps 1 and 2 work with evidence found through vector search, where search misses remain possible. Step 3 counts all documents in the loaded graph that meet the binding, relationship, and query conditions. The scope of a complete count is this population. When a query returns zero rows without an error, check the scope and graph before treating that number as evidence of absence.

This step answers four questions.

- **In which WGs, and how often,** was this feature discussed? Count TDocs and CRs.
- **When was activity concentrated?** Show the distribution over meetings.
- **Which companies contributed?** Show counts by contributing company.
- **What did the CRs change?** Show affected specifications, clauses, and coverage of clause information.

This step reports the counts. Treat conclusions such as high importance from high counts or closed work from low recent counts as inferences, and label them in synthesis.

When `wi_binding.bound` is `false`, **skip all of Step 3** and record the reason. There is no bound WI to count. A similarly named WI is not a substitute. The gate fails if `activity` contains counts in an unbound case.

## Inputs

| Input | Location | Purpose |
|---|---|---|
| `wi_binding.bound_bases` | `step0_feature_resolve.json` | Set of WI base codes to count. Older formats fall back to `base_code`, then `codes` |
| `wi_binding.release` | Same file | Scope for interpretation. It does not filter the counts themselves |
| WI matching contract | [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) `wi_matching` | Starting relationship, code match expression, and suffix interpretation |
| Graph | Neo4j RAN1–5 | Use `axis.bolt_uri(WG)` to find the registered WG endpoint |
| Rationale for graph queries | [`../flywheel/audits/current_state_assessment.md`](../flywheel/audits/current_state_assessment.md) | Checks for relationships, query scope, and coverage |

Read Neo4j connection information from the WG registry in `scripts/common/common/axis.py`. The default ports are 7687 for RAN1 and 7691 for RAN5. To change ports locally, update both the WG registry and the infrastructure configuration for the instance. Then compare the WG and endpoint in the run log.

Authentication uses the shared `credentials.neo4j_auth()`. It checks the process environment for `NEO4J_PASSWORD` first, then the repository root's `.env`. Set the user with `NEO4J_USER`, which defaults to `neo4j`. The configured password is used for each WG connection.

Record the run time and query scope with the relationship counts, company distribution, meeting activity, and CR coverage below. These are measured over the loaded graph and the confirmed WI codes.

The default configuration excludes the TSG_RAN instance, on port 7692 by default. That instance returned zero rows in the development graph because it lacked `WorkItem`, `Tdoc`, and `Meeting` labels. Consider the query result separately from approval at the parent group level. Actual query scope comes from `layer_axis_map.yaml`.

## Procedure

### Connection and code matching

1. **Select the WGs.** Read the WI query targets from `tdoc_chunks.partitions` in `layer_axis_map.yaml`, excluding `wi_matching.out_of_scope_instances`. The default is RAN1–5. Keep WGs with zero results and check their connection and required labels. A zero count is scoped to the loaded graph and the binding conditions.
2. **Match the code.** Use `ANY(b IN $bases WHERE toLower(w.workItemCode) STARTS WITH toLower(b))`. This matches case and suffix variants across the base code set from Step 0. Count a document that matches multiple bases once per WG using `count(DISTINCT t)`. In the breakdown, the same document can appear under multiple codes.
3. **Use the defined starting relationship.** Counts use `(:Tdoc)-[:RELATED_TO]->(:WorkItem)`. For a different path, verify that the schema and relationships support it in the target environment.
4. **Identify CRs.** A CR is a document with both `Tdoc` and `CR` labels (`Tdoc:CR`). Count CRs through the same starting relationship with the extra label. CRs are a subset of the TDocs.

### Activity counts

5. **Count TDocs.** Count matching TDocs per WG. When there are multiple codes, keep both code-level counts and the total.
6. **Count CRs.** Use the same method for CRs. State the relationship between the totals so a later reader does not add CRs to the TDoc count.
7. **Connect to meetings.** Use the implemented `PRESENTED_AT` path to `Meeting`. Check the actual relationship rather than relying on a relationship name in the schema.
8. **Order meetings.** Use `m.meetingNumberInt`. A nullable `Meeting.startDate` can sort meetings incorrectly without an error. Sort by meeting number in descending order by default. Use ascending order to show development from the start, and record the intended direction.
9. **Keep WG timelines separate.** WGs use different meeting number systems. Comparing their positions on one numeric timeline would suggest concurrency that the numbers cannot establish. Present each WG separately or compare relative position within each WG.
10. **Record the activity distribution.** Preserve the counts and sequence of the meetings returned. Interpret the final portion relative to the time of collection, and check the official WI status separately against its evidence.

### Contributing companies

11. **Connect to companies.** Contributions link to `(:Company)` with `SUBMITTED_BY`. The name property is `companyName`. Restrict the population by the selected WI codes before counting.
12. **Keep observed names.** Company names are not normalized. Count exact names from 3GPP documents, which are public, and document any proposed grouping separately with its evidence. Combining variants can change rankings.
13. **Set the display cutoff.** Choose how many results to show after seeing the distribution. A fixed cutoff can obscure broad participation or make a table too long. Give the reason for the cutoff, such as flattening of cumulative share, and report both the counts and the number of companies beyond it.
14. **Distinguish activity from influence.** Counts indicate activity rather than adoption rate or influence. A claim that a company led standardization needs additional evidence.

### CR impact counts

15. **Count changes by specification.** CRs link to `Spec` with `MODIFIES`. Compare `crs_total` and `crs_with_spec_edge` and report specification-level impact within the confirmed connection coverage.
16. **Count distinct specifications.** `Spec` nodes are split by `(specNumber, specRelease, specVersion)`. Count distinct `s.specNumber` and report version distributions separately.
17. **Count changes by clause.** CRs link to `Section` with `MODIFIES_SECTION`. Report the measured numerator, denominator, and ratio.

    Confirm the specification of a clause through `Section-[:BELONGS_TO_SPEC]->Spec`. When a CR affects multiple specifications, count each clause under its own specification only. The CR rows' `sections_by_spec` preserve this association and `sections` contains a union of clause numbers for older consumers. Show clauses by specification. If an older log contains only the union, say that specification-level assignment was not recorded.
18. **Report coverage with clause claims.** Every clause-level claim needs the coverage ratio. For example, say that the clauses were affected in the N CRs with clause information and that clause information was unavailable for the other M CRs. The gate checks for missing coverage.
19. **Distinguish clause text from a graph edge.** CR nodes can also contain affected clauses in a text property. When you use that property, identify it as text and give the current fill rate. Interpret it separately from `MODIFIES_SECTION`.
20. **Distinguish missing from zero.** A CR without a clause edge lacks clause information in the graph. The missing relationship does not establish that the CR affected no clauses.

### Record the results

21. **Fill `activity`.** Keep the per-WG details along with any totals.
22. **Record skipped and unrun queries.** State when a count was unavailable because of a failed connection, missing label, or absent binding. Empty values need this context.
23. **Separate inferred lineage.** Predecessor and successor relationships inferred from WI code names come from the naming pattern. Label them as inferences and keep them separate from graph evidence.

### Query patterns

These examples show the query structure. Build complete queries for the chosen WGs rather than copying the fragments as standalone queries. The form is common across WGs and the connection port varies.

- **Counts:** `MATCH (t:Tdoc)-[:RELATED_TO]->(w:WorkItem) WHERE ANY(b IN $bases WHERE toLower(w.workItemCode) STARTS WITH toLower(b)) RETURN count(DISTINCT t)`. Group code-level detail by `w.workItemCode`. To count only CRs, add the `:CR` label condition to `t`.
- **Meeting distribution:** Extend the match using `-[:PRESENTED_AT]->(m:Meeting)`, then group and sort by `m.meetingNumberInt`.
- **Company distribution:** Extend the match using `-[:SUBMITTED_BY]->(c:Company)` and group by `c.companyName`.
- **Specification impact:** Extend the CR match using `-[:MODIFIES]->(s:Spec)` and count distinct `s.specNumber`.
- **Clause coverage:** On the same CR population, use `OPTIONAL MATCH (cr)-[:MODIFIES_SECTION]->(sec:Section)` and return the counts of all CRs and of CRs with `sec`. A required match silently drops CRs lacking clause information and makes coverage look like 100%.

Pass parameters using `$bases` binding. Appending code strings to queries can lead to silent empty results because of case and quotation handling.

### Scope by WG

Confirm target specifications, layers, WI code variants, and the loaded scope for each WG. Report measured relationship availability and clause coverage for the current graph. WG names alone do not determine counts, activity patterns, or coverage.

### Example record

This synthetic example shows key fields for a zero result in one WG. A coverage ratio with a zero denominator is `null`.

```json
{"tdocs":{"RAN2":0},
 "crs":{"RAN2":0},
 "per_code":{"RAN2":[]},
 "codes_observed":[],"base_code":"<base>",
 "code_match":"ANY(b IN $bases WHERE toLower(w.workItemCode) STARTS WITH toLower(b)) — 연결 base 집합 전체가 모집단",
 "meetings":[],"companies":[],
 "cr_section_coverage":{"crs_total":0,"crs_with_spec_edge":0,"crs_with_section_edge":0,"ratio_spec":null,"ratio_section":null,
   "per_wg":{"RAN2":{"crs_total":0,"crs_with_spec_edge":0,"crs_with_section_edge":0,"crs_with_clauses_text":0,"ratio_section":null}},
   "per_spec":{},"sections":[]}}
```

In `code_match`, the note says the population is the entire bound base set. Keep WG keys so the record can show separate meeting numbering and coverage. `tdocs` and `crs` hold one distinct count per WG, with code details in `per_code`. Separate keys prevent double-counting when a document matches two codes.

### Interpret totals within scope

- **Give a denominator for shares of the whole.** Record the loaded scope, query conditions, and time of observation. Interpret feature counts and WG comparisons within the population defined by the selected WI codes and loaded data.
- The last portion of the timeline can overlap the collection cutoff. A low count at the end can reflect declining activity or incomplete collection. Check which before describing a trend.
- Different counts across WGs can reflect interest or publication practice. Give counts by WG rather than using counts alone to claim one WG was more active.
- Adding separate code counts can double-count a TDoc. Compute any combined total distinctly by TDoc identifier.

## Output fields

This step fills all of `activity` in `retrieval_log.json`.

| Field | Contents |
|---|---|
| `activity.skipped` | Whether Step 3 was skipped because Step 0 could not bind a WI. If `true`, empty counts indicate that the activity was not counted |
| `activity.skip_reason` and `binding_reason` | Reason for skipping and Step 0's reason for failing to bind. Filled only when `skipped:true` |
| `activity.tdocs` | Distinct TDoc counts by WG |
| `activity.crs` | Distinct CR counts by WG |
| `activity.per_code` | Exact code breakdown `{code, tdocs, crs}` by WG. Totals across codes may double-count |
| `activity.codes_observed`, `base_code`, and `code_match` | Observed code forms, base code, and matching expression actually used |
| `activity.meetings` | Distribution `{wg, meeting, meetingNumberInt, canonical, tdocs, crs}`, with WGs kept separate |
| `activity.companies` | Contributions by company as `{company, tdocs, crs, per_wg}`, using observed names |
| `activity.cr_section_coverage` | Clause-level coverage. Overall fields are `{crs_total, crs_with_spec_edge, crs_with_section_edge, ratio_spec, ratio_section}`. `clauses_affected_text{filled, of, note}` gives the text-property fill rate, separately from `MODIFIES_SECTION`. `spec_count_distinct_specnumber` gives the distinct specification count. Breakdowns are `per_wg{WG: {crs_total, crs_with_spec_edge, crs_with_section_edge, crs_with_clauses_text, ratio_section}}`, `per_spec{spec: {spec, crs, wgs}}`, and `sections[{wg, spec, section, title, crs}]`. `note` explains the interpretation of the ratios |
| `activity.cr_catalog` | CR list restricted to the WI binding and title identity terms. `rows` has one row per TDoc, specifications in `spec` and `spec_extra`, clauses by specification in `sections_by_spec`, and the union of clause numbers in `sections`. Records pre- and post-selection counts, status distribution, specification counts by release, and clause link coverage. Counts of coexisting statuses for the same `(spec, crNumber)` include every specification in the row |
| `activity.entry_relation`, `endpoints`, and `release` | Starting relationship, Bolt endpoint by WG, and binding release |
| `activity.count_semantics`, `denominator_caveat`, and `tail_caveat` | What the count measures, and limits on interpreting ratios and recent activity |
| `activity.crosscheck` | Comparison with Step 0 binding evidence counts `{step0_tdocs, step3_tdocs, step0_crs, step3_crs, match, note}` |
| `activity.errors` | WG query errors. Counts with errors remain unconfirmed and fail synthesis input checks. Treat a default zero as unmeasured |
| `activity.zero_wg_check` | Label checks for each WG with zero results, `{labels_present, missing_labels, verdict}`. A successful check distinguishes zero matches from missing required labels. On failure or malformed responses, the two label fields are `null`, the verdict is `미확정 — 라벨 조회 실패` (unconfirmed: label query failed), and `activity.errors` contains details. These results remain in the final log |

Step 4 handles `study.trs` and is its only writer.

Keep the `wi_binding` code set unchanged. If counting reveals a wrong binding, correct the code set in Step 0 and rerun Step 3 against it. Expanding the set here would disconnect the counts from Step 0's evidence.

Synthesis fills the final `wi_binding.evidence[]` with this step's counts from `tdocs` and `crs`. Step 0's counts remain in its own log. Synthesis stops without producing measured evidence if a query fails or a WG count is missing. When no WI is bound and Step 3 is skipped, `evidence[]` stays empty, which differs from zero activity. `activity.crosscheck` compares those two sets of values.

### How later steps use these results

- Synthesis uses `meetings` for the course of discussion, `companies` for participation, and `crs` and coverage for change activity.
- Clause-level claims need the coverage value stated with them.
- A zero under `tdocs` can be reported alongside a separate WG gap from vector search. State both observations if both are empty.
- The recent end of the timeline can inform interpretation of project status after comparing it with Step 4 study documents and external evidence. This step provides the timeline shape only.
- Compare the specifications in `crs` with Step 1 search. Record discrepancies where a specification appears on only one side.

## Failures and boundaries

- **Hard-coded ports.** A query meant for one WG can use a different WG's instance and silently return zero rows. Use the registered endpoints.
- **Exact code matches.** Matching with `=` can miss case variants and reduce counts without raising an error.
- **Unsupported starting paths.** Development queries from `Spec`, `Section`, `Feature`, or `Release` to WorkItem returned zero rows. Check the active schema and its relationship paths before interpreting the scope.
- **`MADE_AT`.** Development data had the relationship name but zero matching meeting links. Check actual connections and use `PRESENTED_AT`.
- **Ordering by `startDate`.** NULL values can misorder otherwise successful queries.
- **Merging WG meeting numbers.** Separate numbering systems cannot establish concurrency.
- **Clause claims without coverage.** A clause list alone can suggest complete coverage. This is a gate failure.
- **Counting `Spec` nodes as different specifications.** Multiple versions can create multiple nodes for a single specification.
- **Treating missing edges as zero.** Keep missing clause information separate from confirmed absence of clause changes.
- **Populating `activity` with `bound:false`.** Counts without a WI binding fail the gate.
- **Querying TSG_RAN.** The default WI population excludes this instance. Distinguish zero rows caused by missing local labels from approval at the parent group level.
- **Arbitrary company name merges.** Record any merger with its justification separately.
- **Arbitrary top-N cutoffs.** State the reason and report the omitted tail.
- **Inferred closure from the tail.** Low counts near the cutoff do not establish that discussion has ended.
- **Shares with no defined denominator.** State loaded scope, query conditions, and when the observations were made.
- **Presenting inferred lineage as a graph fact.** State when the relationship comes from naming conventions.
- **Changing the Step 0 code set.** A different set invalidates comparisons between steps.
- **Mixing vector and graph evidence.** Use `activity` for graph counts and keep Step 1–2 search results separate.
- **Reporting failed connections as zero results.** An unavailable instance does not provide a measured count.
- **Joining clause edges without `OPTIONAL`.** Filtering the CR population by its clause relationships before counting makes coverage appear to be 1.0. The denominator must include all CRs in the initial population.
- **Losing suffix details after aggregation.** Keep both code-level breakdowns and distinct totals so the variants remain traceable.
- **Inferring CR approval.** This step counts submitted CRs. Claims about approval or incorporation into the specification require status evidence.
- **Adding code counts directly.** A TDoc may be counted for multiple WIs. A sum is an upper bound. For a total, recalculate distinct documents and record any difference.

## Verification

1. **Compare with Step 0.** Check TDoc and CR counts by WG against Step 0's `wi_binding.evidence[]`. If they disagree, check the code set, matching expression, query errors, and whether the graph changed between runs. Reproduce the mismatch using the same input and graph state, then correct the input or implementation.
2. **Check endpoint selection.** The run log should show distinct ports for different WGs. Investigate repeated ports for hard-coding.
3. **Check zero counts.** For every WG with a zero count, query the required labels. If they are all present and the query succeeds, report zero matches under the current conditions. If labels are absent, classify the instance as missing the labels for this count. If the label query fails, leave the result unconfirmed and inspect `errors`. The CLI saves diagnostics in the result JSON and returns exit code 1 for query errors, and 0 for a successful count or justified SKIP.
4. **Check reported coverage.** Confirm `cr_section_coverage` by WG and that each clause-level claim cites its ratio.
5. **Recalculate distinct specifications.** Confirm the count used distinct `s.specNumber`. A node count can coincide with the right answer, so verify the key itself.
6. **Check meeting order.** Verify the sort key `meetingNumberInt` and direction.
7. **Compare company counts.** Joint contributions count under multiple companies, so the sum of company counts may exceed the distinct TDoc count by WG. Confirm the attribution and company relationship scope before comparing expected values using the same unit.
8. **Run the gate.** Use `check_feature_wi_binding.py`. See [`process.md`](process.md) §4.1 for failures. Exit code 0 means there were no blocking failures. Review the PASS, FAIL, and SKIP lines for the actual scope of each check.
9. **Check reasons for skips.** Every skipped count should have a reason next to its empty value.
10. **Check coverage denominators.** Compare `cr_section_coverage.per_wg[WG].crs_total` against the WG CR total and compare top-level `cr_section_coverage.crs_total` against the sum of WG totals. If a WG denominator is smaller than its CR total, check whether the clause join restricted the population.
11. **Check lineage wording.** Confirm that inferred ordering from WI names is kept separate from graph evidence.
12. **Check parameter binding.** Verify the executed queries passed codes as parameters. String concatenation can produce silent zero rows.

### Reproduce the counts

Run the same inputs again and compare six items.

- TDoc and CR counts by WG for the same code set.
- Meeting counts and order.
- Company names and counts.
- Coverage ratios, including numerators and denominators.
- Specification count by distinct `specNumber`.
- WGs showing zero and the underlying reason, such as a missing label or zero matches.

For the same graph, WI codes, and query conditions, compare distinct counts and the numerators and denominators of coverage. Check row order separately. Ties and explicitly unordered lists can differ. The CR list selects a representative meeting when several are available, so check the linked meetings too. If the graph has been updated, record the time and scope. Reproduction means comparing against a separate run with the same input.

## Next step

[`step_4_study_and_web.md`](step_4_study_and_web.md) addresses remaining gaps with study documents and evidence outside the corpus.
