# Step 0 — Resolve Work Item codes and release scope for a feature keyword

**English** · [한국어](../../../../capability/feature-planning/steps/step_0_feature_resolution.md)

> See the [full procedure and output contracts](process.md), the [glossary](glossary.md), and the [machine-readable contract](../../../../capability/feature-planning/steps/layer_axis_map.yaml).

## Purpose

Resolve the **set of Work Item codes and release scope** for one feature keyword. Record the binding in `wi_binding`. The activity axis (Step 3) and the impact axis count by Work Item (WI), so they need this binding first.

The lookup uses WIs directly. In the development measurement, the five WGs each had 22 fixed ontology `Feature` nodes and no outgoing edges to `Tdoc`, `CR`, `WorkItem`, or `Spec`. The WI axis provided the extensible path, with 2,054 distinct WIs across the five WGs. See §4.1 and §3.2 of `../flywheel/audits/current_state_assessment.md` for the corresponding graph checks.

If you cannot confirm a WI binding, record `bound:false` and follow the missing-data rules below. Similar names alone do not establish a binding.

## Inputs

| Input | Location | What it provides |
|---|---|---|
| One feature keyword | User | Preserve the original input in `feature_keyword` |
| Feature seeds | [`feature_catalog.yaml`](../../../../../ontology/config/feature_catalog.yaml) | `related_wids`, synonyms, and ASN.1 IE forms. **These are candidates to verify, not evidence** |
| WI matching rules | `wi_matching` in [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) | Entry relationship, code matching, and suffix-to-axis mapping |
| Graph | Neo4j for RAN1–5 (7687–7691) | WorkItem and TDoc evidence. TSG_RAN (7692) is out of scope because the label is absent |

## Procedure

1. **Read catalog seeds.** Record the matching block's `related_wids` as candidates in `catalog_seed.file` and `catalog_seed.wids`. Initialize `catalog_seed.validated` to `false`. The hand-selected seeds are marked `validation_status: uncurated`. See §4.1 of `../flywheel/audits/current_state_assessment.md` for the graph check.
2. **Build the vocabulary.** Put the feature keyword, seed synonyms, and identifiers in `probe_vocabulary`. Rank WI candidates from the title search in the next step.
3. **Find candidates by title.** For each acronym and descriptive term, match all of its words against TDoc titles at word boundaries. Follow each matching TDoc's `RELATED_TO` relationship to the WI. Rank each base code by counts after deduplicating on WG and TDoc identifier. This path also finds candidates for features absent from the catalog.
4. **Verify each candidate.** In each of the five WGs, count TDocs over `(:Tdoc)-[:RELATED_TO]->(:WorkItem)`. A CR has both labels (`Tdoc:CR`), so it uses the same relationship with an additional label condition. This is the sole incoming WorkItem path used here. In the development measurements across all five WGs there were no direct edges to WorkItem from `Spec`, `Section`, `Feature`, or `Release`. See §3.2 of `../flywheel/audits/current_state_assessment.md` for the WI aggregation path.
5. **Normalize case and suffixes.** Match codes with `toLower(w.workItemCode) STARTS WITH toLower($code)`. Query case variants together and preserve the spelling returned by the graph. Strip only the suffixes declared in `wi_matching.suffix_axes` when finding a base code. Verify the code and axis before declaring a new suffix.
6. **Map suffixes to axes.** `-Core` is the feature core (RAN1/2/3), `-Perf` is the `rrm` axis (RAN4), and `-UEConTest` is the `conformance` axis (RAN5). RAN5 has one suffix, so a base code match is equivalent to a suffix match there.
7. **Resolve release scope.** Choose the unique base code with the most title-vocabulary matches. Leave `bound:false` if there is no candidate or a tie at the top. Infer release candidates from the `-rNN` form of anchor identifiers. Apply the same rule in each identified release to connect follow-on WIs and record them in `release_bindings`. `wi_binding.release` and `binding_rule.release_distribution` reflect the primary base code. Per-WG totals are deduplicated across all linked base codes. Record each release binding and its distribution in the scope.
8. **Finish seed validation.** Set `catalog_seed.validated:true` only if Step 4 verified all the seed WIDs from Step 1. Otherwise keep `false` and list the unverified WIDs in `note`.
9. **Write the scope document.** In `00_feature_scope.md`, record the feature definition, evidence for the binding (the per-WG count table), release scope, and corpus boundary.

## Output fields

This step populates `wi_binding` in `retrieval_log.json`.

| Field | Content |
|---|---|
| `wi_binding.bound` | `true` for a unique candidate with the most title-vocabulary matches. `false` if there is no candidate or a tie at the top |
| `wi_binding.base_code` | The highest-ranked base code with its suffix stripped. This is the input to Step 3's `STARTS WITH` match. The field is in the Step 0 log. In the final log the same value appears as `activity.base_code` |
| `wi_binding.codes` | All confirmed WI codes, including variants as they appeared in the query results |
| `wi_binding.release` | Dominant release code in the form `Rel-18` |
| `wi_binding.evidence[]` | `{wg, tdoc_count, cr_count}`, the verified counts per WG. Step 0 counts remain in its log. **Step 3 replaces the values in the final log**, as described in [Step 5](step_5_synthesis.md). `activity.crosscheck` checks the two values per WG |
| `wi_binding.binding_rule` | `{rule, title_match_total, runner_up, tdocs, crs, release_distribution, ranked, title_evidence}`. The match actually used and its resulting ranking. Compare the winner and runner-up here |
| `wi_binding.catalog_seed` | `{file, wids, validated, resolved, note}`. The seed origin and validation status. `resolved` maps a seed WID to the list of resolved codes. An empty list records that the WID was not verified |

This step also sets `feature_keyword` and `case_id`. Use `--case-dir` to select a case directory, or locate it by the single `retrieval_log.json` declaring that `case_id`. On the first run, set `--case-dir` to the intended creation location.

## Failure and missing-data rules

- **No WI binding.** If there are no title matches or a tie at the top, set `bound:false` and say so in `00_feature_scope.md`. The renderer and gate use the same disclosure text at `wi_matching.disclosure.unbound` in `layer_axis_map.yaml`. Skip Step 3 in full and record why. Steps 1, 2, 4, and 5 continue with vocabulary-based evidence.
- **Do not assign a substitute WI.** A similar name or nearby parent WI is not evidence. Confirm a binding only with measured counts.
- **Distinguish a seed from a verified binding.** When `catalog_seed.validated:false`, say which WID the seed listed and that you could not verify it.
- **Binding verified in only some WGs.** Keep every WG in the record and set `tdoc_count:0` where none was verified. Zero means this corpus, selected WI, and matching rule did not retrieve linked contributions for that WG. Assess applicability separately from normative evidence.
- **TSG_RAN.** Do not attempt the WI query on this instance. The missing label does not show whether the feature has higher-level approval.

## Verification

1. **Run the gate.** Run `check_feature_wi_binding.py`. See §4.1 of the [full procedure](process.md) for the FAIL verdicts.
2. **Check for exact-match queries.** Search the execution log for exact `w.workItemCode = ...` matches. If found, rerun with the `STARTS WITH toLower()` match to include case variants.
3. **Compare totals.** Check that the sum of `tdoc_count` across WGs matches the Step 3 recount. A mismatch indicates the steps use different code sets.
4. **Trace seeds to resolved codes.** Check `resolved[WID]` for each entry in `catalog_seed.wids`. For an empty list, compare the reason with `note`. A WID identifies a contribution. `codes` lists WI codes, so the two lists should not be compared as literal strings.

## Next step

[Step 1: Sweep the layers](step_1_layer_sweep.md) — Query every axis in the map using the confirmed WIs and the feature keyword.
