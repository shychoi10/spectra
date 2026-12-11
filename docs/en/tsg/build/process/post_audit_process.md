# WG post-build quality audit and release decision

**English** · [한국어](../../../../tsg/build/process/post_audit_process.md)

> Use this guide for the **Level A quality audit and release decision** after passing the five review areas in `rigorous_review_guide.md`.
> The preceding review checks alignment among the specification, implementation, documentation, instances, and CQs. This audit looks for less visible quality issues, cross-check consistency, and well-supported design decisions.

---

## When to run it

- After reviewing all five areas for Phases 0 through 11 in `rigorous_review_guide.md`.
- Before preparing a cross-WG snapshot.
- Before making the release-readiness decision.

## Level A audit checks

### A-1: Consistency across phases

**Objective.** Cross-check each producing phase's output against its consumer's input.

**Checklist**

- [ ] With the same WG, input scope, and version, compare parsed Phase 1 TDoc IDs with the distinct Phase 6 vector `tdocNumber` values.
- [ ] Match Phase 3 sections eligible for text chunking to Phase 7 specification, release, and section IDs. Account for sections split across several chunks.
- [ ] Compare parsed Phase 4 CR IDs with distinct Phase 8 `tdocNumber` values.
- [ ] Match parsed Phase 5 TR and version pairs to Phase 9 `trNumber` and `release` pairs.
- [ ] Check that Phase 2 resolutions use `MADE_AT` and tables and figures use `CONTAINED_IN` to link to the corresponding Phase 1 Meeting.
- [ ] Confirm Phase 10 Task 3 output is contained in Phase 2 JSON-LD for incremental safety (lesson 33).
- [ ] Confirm Phase 11 TS-1 output is contained in Phase 3 `parsed_ts` using the same parser.

**Method.** Use Neo4j Cypher and Qdrant scroll to compare ID sets, versions, and counts directly. Fix each phase's scoped parser inputs and exclusion rules first, and record void sections, unsupported file formats, parse failures, and container sections by reason. Investigate unexplained differences between actual and expected outputs on the same material. Compare KG nodes and vector chunks in their own units.

### A-2: Distinguish design decisions from defects

**Objective.** Determine whether anomalies found during the detailed review are intentional or caused by the parser.

| Situation | Verdict | Example |
|------|------|------|
| Explicitly excluded by specification | Intended | Phase 2 has zero Summary records without Moderator entries. |
| Phase 4 revises Phase 1 classification using content | Intended | 474 CRs marked `type='other'` gain the `:CR` label. |
| Null Neo4j property | Investigate | 14 `Tdoc.status` values are null. |
| CQ `expected_min_rows=0` | Check the specification requirement | Zero NewSection rows for Phase 5 CQ2-4. |
| Empty vector payload value | Check if the parser omitted it | Empty Phase 9 `release` or `status`. |

For each anomaly, read the specification and check the parser. Record the behavior as intended, fix it as a defect, or document it as a known limitation, as the evidence warrants.

### A-3: CQ independence

**Objective.** Make sure CQ `expected_tdocs` and `expected_sections` are independent of the retrieval they evaluate.

**Circular evaluation patterns (lesson 29)**

- Copying expected items from the search output ensures a pass without testing retrieval quality.
- Choosing expected items from the intersection of top-K results and KG titles is partly circular.

**Independent selection criteria**

1. Determine expected items through a **Neo4j KG query** or **manual expert selection**, as appropriate to the existing evaluation contract.
2. Select them before inspecting top-K results.
3. Record the KG query or the selection rationale in `selection_method`.
4. Define the recall threshold in the phase specification and validator's evaluation contract. Record the metric, threshold, and applicable scope together.

### A-4: Parser coverage

**Objective.** Check whether the parser captures all available information within its scope.

**Method.** For each property with missing values, review a sample of the original material to see if those values were actually absent.

**Recorded examples**

- Phase 5 `studyItemRpNumber` increased from zero of 100 to 53 of 100 after scanning full documents.
- Phase 9 `release` and `status` increased from 0% to 100% by consuming Phase 5 metadata.

### A-5: Incremental safety in Phases 10 and 11

**Objective.** Verify end to end that incremental runs preserve existing data that should remain unchanged.

**Method (lesson 33)**

1. Separate the target meeting from meetings to preserve. Record IDs, properties, relationships, and file hashes in Phase 2 JSON-LD.
2. Run the WG's Phase 10 `pipelines/meeting_pipeline.py` with `{existing_meeting}` as the positional argument and a local configuration selected by `--config`.
3. Compare actual and expected changes to the target meeting, then verify that JSON-LD for other meetings was preserved.
4. Compare Neo4j IDs, properties, and relationships before and after. Verify approved corrections or deduplication separately. Check for unintended deletes or overwrites in material marked for preservation. Record counts by label as a secondary signal.

**Apply the same scope checks to Phase 6 vector output in Task 4.** Confirm point IDs, payloads, model and version information, and preservation of points outside the target scope.

---

## Outputs

```
logs/common/{WG}/verification/full-review/
├── level_a_audit.md          # findings from A-1 through A-5
├── known_limitations.md      # intended behavior and accepted constraints
└── release_readiness.md      # release decision
```

## Assess release readiness

Use the audit results and checklist below to decide whether the WG can be handed over for operational use. Every required item R-1 through R-9 must pass. Track recommended and optional items separately.

<a id="졸업-기준"></a>
## Release decision criteria

### Required — all must pass

| # | Check | Verification | Notes |
|------|------|-----------|------|
| R-1 | All Phase 0–9 CQs pass | Rerun the full CQ set | Record the metric and threshold from the applicable specification and validator. |
| R-2 | Phase 0–9 documentation counts match Neo4j and Qdrant | Detailed review areas 3 and 4 | Zero mismatches. |
| R-3 | Appendix A measurements are current | Review area 1 | No stale counts. |
| R-4 | Zero accidentally copied domains from another WG | Locate candidates with `rg`, then read each in context | Distinguish valid cross-WG references in scripts, docs, and configuration. |
| R-5 | Zero path defects | Check `PROJECT_ROOT` throughout | `parents[N]` and `resolve()` should resolve to the SPECTRA root. |
| R-6 | Phases 10 and 11 pass dry runs | Verify pipeline structure | V-1 through V-7 PASS. |
| R-7 | Lesson 33 regression passes | Check that incremental JSON-LD preserves existing data | `generate_jsonld_incremental` |
| R-8 | Final summary is complete | `logs/common/{WG}/verification/full-review/summary.md` | |
| R-9 | Zero unresolved critical action items | Check `action_items.md` | Evaluate impact, rationale, and follow-up separately for each other item. |

### Recommended — pass as many as applicable

| # | Check | Verification | Notes |
|------|------|-----------|------|
| O-1 | Real Phases 10 and 11 runs with at least one meeting, TS, TR, or CR | End-to-end execution | Separate from a dry run. |
| O-2 | Complete the Level A post-build audit | Five items in `post_audit_process.md` | |
| O-3 | Cross-WG snapshot reveals no anomalies | `multi_wg_verification_guide.md` §B | Verify structural consistency with other WGs. |
| O-4 | Record known limitations | `known_limitations.md` | Document accepted constraints. |
| O-5 | The intended query interface works | Trace input, query, evidence, and response for the target question | Check approved-agent connections under the call policy in AGENTS.md §1.2. |

### Optional — when the work needs additional analysis

| # | Item | Notes |
|------|------|------|
| P-1 | Domain analysis report | WG-specific cross-phase statistics |
| P-2 | Embedding cache | Reduce work on reparse. |
| P-3 | Incremental ingestion (delta upsert) | Additional to Phase 6 `--meetings`. |

---

<a id="졸업-선언-양식"></a>
## Release declaration template

```markdown
# {WG} release declaration

- **Date**: YYYY-MM-DD
- **Reviewers**: Claude / user
- **Review evidence**: `logs/common/{WG}/verification/full-review/`

## Required (R-1 through R-9)
| # | Result | Notes |
|---|------|------|
| R-1 | {observed result} | {items run and counts by outcome} |
| R-2 | {observed result} | {scope compared and mismatch count} |
| ... | | |

## Recommended (O-1 through O-5)
| # | Result | Notes |
|---|------|------|
| O-1 | {observed result} | {meetings, TS, TR, and CRs covered in the run} |
| ... | | |

## Known limitations
1. ...
2. ...

## Decision: RELEASE / CONDITIONAL / NOT READY
```

---

## Related documentation

- `rigorous_review_guide.md` — the five preceding review areas
- [Implementation and lessons in the operating rulebook](../../../common/process/spectra_operations_rulebook.md) — lesson 29 on circular evaluation, and lesson 33 on incremental overwrites
- `multi_wg_verification_guide.md` §B — follow-up cross-WG snapshots
- [Release decision criteria](#release-decision-criteria) — required, recommended, and optional items plus the declaration template
