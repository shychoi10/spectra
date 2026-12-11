# Step 4 — Study evidence and external sources

**English** · [한국어](../../../../capability/feature-planning/steps/step_4_study_and_web.md)

> See [`process.md`](process.md) for the workflow and output contract, [`glossary.md`](glossary.md) for terms, and [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) for the machine-readable contract.

## Purpose

Steps 1–3 retrieve and count evidence from the specification text, CRs, and contribution activity. Within that evidence scope they establish which clauses define a requirement, which changes were proposed, and who contributed and how often.

Normative text states the requirements and procedures. Read deliberation records in TRs and TDocs alongside it to understand the alternatives considered and the rationale for the choice.

- **Why this choice was made.** Identify the alternatives and why others were dropped. The set of values considered helps implementers judge their room to optimize and understand what might break if they change a value.
- **Which questions were open and where they stand now.** Check historical FFS items, unresolved issues, and items deferred to later releases against TSs, CRs, and subsequent decisions. This keeps designs from treating an open item as a fixed requirement.

Look for both kinds of evidence in the TR and TDoc layers first. Use the web only when the loaded corpus cannot provide that evidence and the conditions below are met.

### Boundaries of this step

Keep the axis verdicts from Step 1 as they are. A TR can add deliberation context to an axis, but changing a TS verdict to `recovered` based on a TR would treat study evidence as normative evidence.

Continue to use Step 3's `activity` for counts of contributions, participating companies, and work over meetings. Recounting here could leave two inconsistent totals in the same case.

Reuse the three vocabulary groups established in Step 1. Adding probe vocabulary here would make exhaustion mean different things at different steps and blur the distinction between `absent` and `inconclusive`.

## Inputs

| Input | Location | Purpose |
|---|---|---|
| Step 1 axis results | `retrieval_log.json` `axes[]` | Axes without recovered evidence (`absent`, `out_of_corpus`, or `inconclusive`) have first priority |
| Step 0 WI binding | `retrieval_log.json` `wi_binding` | WI code and release scope used to investigate the link from study to work item |
| TR clauses | Qdrant `*_tr_sections` | Text field `text`, specification field `trNumber`, partitions RAN1–5 and TSG_RAN |
| TDoc text | Qdrant `*_tdoc_chunks` | Text field `content`, **no `specNumber` field** |
| Three probe vocabulary groups | [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) `retrieval.probe_vocabulary` | Same vocabulary as Step 1 |
| Axis definitions | [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) `axes` | Authoritative axis IDs and `corpus_membership` declarations |
| Web | Outside the corpus | An approved Claude or Codex session reads the web source directly and records `claude-direct` or `codex-direct` as appropriate. AGENTS.md §1.2 defines model call policy |

Handle the Step 1 verdicts as follows.

| Input verdict | Action | Output |
|---|---|---|
| `recovered` | Add TR context only when the rationale affects the planning decision | Verdict unchanged, with a new `study` entry |
| `absent` | Look for the reason in TRs, such as work still in study or covered by a different axis | Verdict unchanged, with the rationale in the draft |
| `inconclusive` | Complete the remaining vocabulary checks in Step 1 first | Return to Step 1 |
| `out_of_corpus` | Consider external search under condition ① | Verdict unchanged, with a new `web_reinforcement[]` entry |

## Procedure

1. **Select axes that need more evidence.**
   - Review axes marked `absent`, `out_of_corpus`, or `inconclusive` in Step 1. `absent` means the census covered all loaded collections for the target specification using all identity terms in the three vocabulary groups, with zero matches over the loaded source sections. `out_of_corpus` means the target standard lies outside the collection scope. `inconclusive` means terms remain unchecked. Keep these distinctions when reviewing study evidence and external sources.
   - Include a `recovered` axis when the reason for a required value matters to the decision, for example when its magnitude, timing, or conditions determine how much freedom the implementation has.
   - Record why you left out any unselected axis.

2. **Probe the TR layer.** Run semantic search over `*_tr_sections`. Follow the collection contract to avoid silent empty results.
   - The text field is `text`.
   - The specification filter field is **`trNumber`**. A filter on `specNumber` produces zero matches because the field is absent.
   - Avoid filtering on `isLatest=true` alone. Some records remain only on specific version variants.
   - Deduplicate by `chunkId` after retrieving results so release variants do not consume the top-k. See `layer_axis_map.yaml` `collection_contracts.sections.fanout_hazard` for the measured basis of the recommended setting.
   - Split multiword phrases into AND-connected single tokens. Without a phrase index, the original phrase may produce zero results without warning.
   - Include all RAN1–5 and TSG_RAN partitions before drawing a conclusion about study coverage.

3. **Label TR hits by role.** Assign one of the following roles before citing a hit. TRs provide study evidence.

   | Role | Meaning | Use in the plan |
   |---|---|---|
   | `candidate` | Option or alternative under consideration | Evidence that an alternative existed. Check separately whether it was adopted |
   | `evaluation` | Comparison, evaluation, or simulation results | Context for why a value or design was chosen |
   | `agreement` | Agreement or conclusion text | Check the TS axis to see whether it became a requirement |
   | `open_issue` | FFS, unresolved item, or deferral notice at the time of publication | Research input for checking its current status against TSs, CRs, and later decisions |

   `study_web.role_of` uses cues in the text in a fixed priority order. Interpret the label using the actual text and document date. Check separately whether an `open_issue` is now resolved or an `agreement` became normative using TSs, CRs, and subsequent decisions.

4. **Investigate the transition from study to work item.** Check whether a study item (a code with prefix `FS_`) connects to the WI in Step 0.
   - The graph does not provide a lineage edge. Infer the connection from the code naming pattern and the TDoc meeting timeline.
   - Record that it is an inference so a later reader can distinguish it from a fact retrieved from a graph.
   - Split the Step 3 timeline by WG and test whether a candidate precedes the WI only within the same WG. Keep `precedes_bound_wi` as `null` when the WG or meeting number is unknown.
   - Omit release tags such as `Rel19`, `r19`, and `Release19` when comparing code stems. Matching technical stems identifies a candidate connection for review.
   - Include this evidence on the WI lineage axis of the implementation baseline (`glossary.md` §4).

5. **Probe the TDoc layer.** Search `*_tdoc_chunks` for the context of the deliberations.
   - The text field is **`content`** rather than `text`.
   - Available metadata fields are `tdocNumber`, `meetingId`, `agendaItem`, `title`, `source`, `release`, and `type`.
   - **The payload has no `specNumber` field.** A specification filter returns zero results without raising an error. To connect a TDoc to a specification, use the relationship in Neo4j rather than a Qdrant filter.
   - `agendaItem` and `type` can narrow the search by deliberation role. Zero results with such a narrowed search do not establish absence.

6. **Decide whether to use the web.** External search is optional and applies only under one of the following conditions. State the condition in `web_reinforcement[].gap`.

   **Condition ① — Verify an identified specification ID verbatim when the series is outside the corpus.**
   For example, the axis map declares the security specifications in the 33-series as `not_loaded`. If the scope found in this run matches the declaration, mark `security` as `out_of_corpus`. If those specifications have been loaded, update the declaration and its supporting evidence.
   An RRC clause can still cite a real security procedure. Use the web to confirm the cited specification ID verbatim where appropriate, and record that evidence separately from the corpus.

   **Condition ② — The corpus has the resulting values, while the plan needs rationale, timing, or competing options.**
   The corpus may lack context such as the release window, order of discussions, or proponents of a proposal. Search the corpus first.
   A background candidate from `emit_gaps` means this TR/TDoc probe found no candidate or evaluation evidence. An approved agent should check which results actually appear in the recovered evidence and why more context is needed, then document how condition ② applies in `condition_justification`. A `recovered` verdict or a generated background candidate alone does not establish that condition ② applies.

   **Keep corpus retrieval authoritative where the material is available locally.**
   Substituting a web summary for failed probes misstates how the output was produced. Use all three probe vocabulary groups and label unfinished searches `inconclusive`.

7. **Read external sources directly.** For items that meet a condition, use the approved Claude or Codex session to read the web source and log the actual reader.
   - Record a **verbatim string** from the source.
   - A record needs both the URL and verbatim text. A missing value for either field fails the gate (`process.md` §4.1).
   - To confirm a specification ID, check the document that bears it. A related document or parent index provides a pointer rather than confirmation.

8. **Record external evidence separately.** Use `web_reinforcement[]` for web evidence, leaving `axes[]` and `study` for corpus evidence. This separation lets the plan present statements supported by each evidence source distinctly.

9. **Label remaining gaps.** Assign one of the three labels below.
   - `out_of_corpus`: The specification series is outside the loaded corpus. Note any web evidence used.
   - `absent`: The series is in scope, but a complete census and all three vocabulary groups found no evidence.
   - `inconclusive`: Some vocabulary checks are outstanding. Identify the remaining group or groups.

10. **Confirm verdicts stayed the same.** Compare `axes[].verdict` with the Step 1 output. Send any needed change back to Step 1.

## Output fields

This step fills `study` and `web_reinforcement[]` in `retrieval_log.json`. The schema in [`process.md`](process.md) §3.1 is authoritative for the top-level names. The fields below define the elements that schema leaves open.

| Field | Contents |
|---|---|
| `study.trs[]` | Elements from TR search |
| `study.trs[].tr` | Exact TR number observed in `trNumber` |
| `study.trs[].collection` | Queried collection (`*_tr_sections` or `*_tdoc_chunks`) |
| `study.trs[].chunkId` | Nonempty string ID exactly as supplied by the source payload |
| `study.trs[].section` | Clause number |
| `study.trs[].role` | `candidate`, `evaluation`, `agreement`, or `open_issue` |
| `study.trs[].role_cue` | Exact clue in the text that supports the assigned role |
| `study.trs[].score` | Semantic search score |
| `study.trs[].disposition` | `used` or `dropped` |
| `study.trs[].reason` | Nonempty reason when `dropped` |
| `study.trs[].related_axes[]` | Axis entries `{axis_id, via, basis}` to which the clause provides background. Include every axis with its own independent verbatim evidence, or an empty list when none match |
| `study.trs[].related_axes[].via` | Attribution path. `spec_number` means the axis's specification number appears verbatim, while `join_anchor` means a feature anchor already confirmed with a pair of chunk IDs in Step 2 appears verbatim |
| `study.trs[].related_axes[].basis` | Evidence establishing the path, such as a verbatim string or corresponding `chunkId` |
| `study.trs[].related_axes_note` | Reason for attributing the entry or leaving the list empty. Record a reason even for an empty list |
| `study.trs[].query` | Exact query used to find the element |
| `study.trs[].release`, `meeting`, and `agenda_item` | Provenance copied from `release`, `meetingId`, and `agendaItem` in the result payload. Release is preserved for TRs, and fields absent from the original stay empty |
| `study.scanned` | Scan totals `{elements, used, dropped, drop_reasons, rule}`. As `trs[]` only includes `used` entries, total retrieval volume is visible here alone. `rule` is the `truncation` entry name that tracks the exclusions |
| `study.summary` | Summary `{elements, used, roles, axis_attributed, attribution_by_via, gaps_open}`. Counts include elements by role, elements attributed to axes, attributions by path, and open gaps. Zero attribution means the attribution path failed to match. Check the attribution counts before reading background gaps |
| `study.selection` | Per-axis decision on adding background, `{axis_id, verdict, used_hits, role, reason, return_to_step1}` |
| `study.term_selection` | Scan vocabulary selection evidence `{rule, identity_terms, selected, skipped, selected_by_kind, tr_census, tdoc_census}`. `selected` and `skipped` refer to the TR census. `selected_by_kind.tr_sections` lists TR terms selected there, while `selected_by_kind.tdoc_chunks` keeps all Step 1 identity terms. Zero TR results do not remove a TDoc search term |
| `study.gaps[]` | Web candidates and returned Step 1 entries `{gap_id, condition, axis_id, gap, what_to_confirm, status}`. Background candidates also use `requires_gap_review: true`. `gap_id` takes the form `{axis_id}.{kind}`, with `out_of_corpus` for condition ①, `background` for candidates for condition ②, and `inconclusive` for returning to Step 1. A background candidate records no evidence in this probe and makes no claim about the rest of the corpus |
| `study.checks` | Self-checks `{filter_key_selfcheck, verdict_invariance, isolation, agreement_crosscheck, zero_results, collections, anchor_attribution, web_intake_rejected}`. Keep them in the final log. `anchor_attribution` counts the join anchors from Step 2 retained as feature identity terms (`feature_anchors`), showing how much of the second attribution path was available |
| `web_reinforcement[].gap` | Reason for searching externally, labeled as condition ① or ② from procedure item 6 |
| `web_reinforcement[].gap_id`, `condition`, and `axis_id` | Keys pointing to the `study.gaps[]` entry that led to this evidence |
| `web_reinforcement[].url` | HTTP(S) source URL with a hostname |
| `web_reinforcement[].verbatim` | Nonempty string exactly as read in the source |
| `web_reinforcement[].retrieved_by` | `"claude-direct"` or `"codex-direct"`, based on the session that read the source |
| `web_reinforcement[].condition_justification` | Justification for condition ② on a candidate with `requires_gap_review: true`, tied to the result values actually found and the necessary background check |

Store web evidence input as a list in `step4_web_intake.json`. The `gap_id` in each entry must reference an open web candidate (`status: open`) emitted for this run, with matching `condition` and `axis_id`. An `inconclusive` entry returned to Step 1 is ineligible as a web intake key. A candidate with `requires_gap_review: true` needs a nonempty `condition_justification` string, which is retained in the validation result. Intake validation checks the format and presence of this justification, while the approved agent checks its substance against the source. Invalid formats or references are recorded with the original input and a reason under `study.checks.web_intake_rejected`. Whether the source was accessed and the record matches it is checked by the round-trip review below.

The probe log (`probes`) and axis-to-WI comparison (`study_to_wi`) remain in intermediate logs. Only `disposition:"used"` entries appear in the final log's `trs[]`. Dropped hits contribute counts in `study.scanned`, with source comparisons in `truncation.sources`.

`study_to_wi.bound_timeline.by_wg` has the form `{WG: {first_meeting, last_meeting}}`. Top-level `first_meeting` and `last_meeting` are filled only for a single WG. Keep meeting ranges for different WGs separate. A candidate with `precedes_bound_wi: true` is still an inference from naming and the WG timeline. Verify the lineage against the documents.

TDoc hits used as deliberation context use the same structure in `study.trs[]`, with `tdocNumber` in `tr` and a distinct `collection`. They do not get a new top-level key.

For TR and TDoc hits, fetch all pages of original payloads by the search hits' `chunkId`. Request duplicate IDs once. The run refuses when an ID is missing or has conflicting payloads. Check the identifier, text, document number, clause, and destination of the hit against the original. Then use that one payload for the element's document identity and provenance coordinates.

### Unit of record

Use one `web_reinforcement[]` record **per claim**, even when the same page supports two different claims.

- Repeating a URL across records is expected. Separate entries make the support for each individual claim traceable.
- Use `gap` to state what prompted the search, rather than what it found.
- If you cannot confirm a fact, record the unresolved question in the plan. An attempt without a recovered `verbatim` string does not yield a web evidence record.

## Failures and boundaries

- **Distinguish loaded scope from what is knowable.** If the corpus lacks material, either confirm the fact externally under procedures 6–7 or use `out_of_corpus` and explain that the label refers to loaded scope.
- **Keep study evidence and requirements distinct.** When citing TR evidence, name the TR, clause, and role. An `agreement` in a TR supports a normative claim only after comparing it with the TS.
- **Separate corpus and external support in the draft.** Where a claim relies on external evidence alone, identify that source in the sentence.
- **Complete the corpus probes first.** Failed probes are not a reason to replace them with web search. Exhaust all three vocabulary groups first.
- **Record both the URL and verbatim text.** A vague reference to web confirmation cannot be checked. Blank fields fail the gate.
- **Interpret TDoc filter zeros correctly.** A zero from a specification filter on `*_tdoc_chunks` reflects the missing field. A census is an unfiltered count over the entire collection scroll.
- **Include the TSG_RAN TR partition.** Search `tsgran_tr_sections` with the other TR collections. The TSG_RAN Neo4j instance has no WorkItem, Tdoc, or Meeting labels, so its TR hits cannot be joined to WI activity there.
- **Cite roles.** A TR clause could be a candidate or a conclusion. Its role makes the distinction visible.
- **Record each drop reason.** For an unused hit, store `disposition:"dropped"` and the `reason`. A missing reason is a blocking violation.
- **Keep one activity count.** Use Step 3's `activity` for contributions, companies, and meeting timelines.
- **Keep `verbatim` exact.** Put edited wording in the plan. The gate can see a filled field, so verify exact correspondence to the source separately.
- **Check TR release windows.** A TR outside the linked WI's release window can provide background, while evidence for a current requirement must come from the appropriate release. State the TR's study window when citing it.
- **Identify the kind of external source.** Distinguish standards-body material from secondary commentary using the `verbatim` text and URL, and make the source type clear in the plan.
- **Return incomplete vocabularies to Step 1.** A TR can add context, but does not resolve an `inconclusive` axis.

## Verification

1. **Gate.** Run `check_feature_corpus_boundary.py`. It checks missing URLs or `verbatim` values and mixing of evidence types. An exit code of 0 means there were no blocking failures. Review each PASS, FAIL, and SKIP for the scope of the actual checks.
2. **Filter keys.** The TR contract uses `trNumber` as the specification field and the TDoc contract has no such field. Current feature vocabulary probes run with no specification filter for either family. Confirm `spec_filter: null` in the log. If `specNumber` appears in a query for either family, invalidate those results and rerun.
3. **Zero results.** Distinguish incorrect filter use from searches that found nothing. Classify all zero results before confirming a gap label.
4. **Unchanged verdicts.** Compare `axes[].verdict` at the end of Step 1 and this step. A mismatch means study or web evidence altered the verdict.
5. **Evidence separation.** Check that `axes[]` and `study` contain no URL strings and that `web_reinforcement[]` contains no chunk IDs.
6. **Role checks.** For `agreement` hits compare the relevant TS text, CRs, and later decisions to see if the agreement was implemented as a requirement. `agreement_crosscheck` counts `used` TS candidates (`collection_kind: sections`) in `ts_used_hits`, deduplicated by `(collection, chunkId)`. The count excludes CRs and TRs. `ts_evidence_available` and `ts_candidate_axes` identify candidate comparisons rather than confirming their content. The automated result remains `ts_corroborated: null`, `corroborated_axes: []`, and `requires_source_comparison: true`. Record the comparison of the Agreement, TS, and later CRs separately.
7. **Reason for using the web.** Confirm that every `web_reinforcement[].gap` meets condition ① or ②. Discard an entry that meets neither and return to corpus probes.
8. **Round-trip source check.** Find the recorded `verbatim` string in the source version at the URL. If it is missing, check for version changes, access issues, or text differences and keep the quotation unverified until it matches.
9. **Scope checks.** Verify that an axis declared `corpus_membership: not_loaded` in `layer_axis_map.yaml` was not marked `absent`. The two labels distinguish collection scope from evidence absence.

The `study_web.py` CLI saves diagnostics and gaps before exiting with code 1 when verdicts change, source separation fails, or web intake is rejected. Intermediate failures such as missing or conflicting original payloads also prevent successful completion.

### Recalculate open gaps using saved retrieval results

When the retrieval results are unchanged and only the gap derivation rules have improved, run
`study_web.py --case-id <id> --refresh-gaps --expected-sha256 <검토한 step4_study_web.json의 SHA256>`, using the SHA-256 of the reviewed `step4_study_web.json`.
This reads saved Step 1 axis verdicts and Step 4 selected axes and TR/TDoc evidence, without calling the databases, web, or model. Source text, probes, hits, scores, and verdicts remain unchanged. Only `gaps`, the open count, and the derivation input hash are updated.
A changed axis verdict, earlier intake error, web evidence outside the new conditions, or input edits during execution cause the refresh to be refused.
Then use Step 6 to regenerate and verify the draft, scope, and claim ledger together. The refresh performs no new retrieval and cannot establish that a standard is absent.

## Next step

[`step_5_synthesis.md`](step_5_synthesis.md) combines retrieval from Steps 0–4 into a self-contained plan organized by layer.
