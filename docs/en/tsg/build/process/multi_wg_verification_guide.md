# Verify build results across WGs

**English** · [한국어](../../../../tsg/build/process/multi_wg_verification_guide.md)

Use this guide for cumulative checks at the end of a phase in one WG and for comparing several WGs. WG stands for Working Group, and a CQ is a competency question the built data must answer. Choose the WGs, phases, meetings, and specification releases first, and record the scope you actually checked.

The material and volume vary by WG. Apply the same tests to shared contracts and verify WG-specific differences against each build specification and source.

## A. Verify one WG at the end of a phase

Before proceeding to the next phase, check the completed phases together for that WG. Choose any reference WG from the scope you actually built.

### A.1 Compare the build specification with the database

1. In the completed phase's Appendix A, confirm the `P{N}-V{NN}` checks and where they apply.
2. Query the WG's Neo4j with matching conditions. Confirm the endpoint against the `axis.py` registry and actual run settings.
3. Record expected and observed results side by side. Determine whether differences come from later ingestion, changed inputs, or a processing error. Keep expected values independent of the measurements.

Later phases can add nodes to earlier phases. If Phase 2 adds `AgendaItem` nodes, for example, compare the new IDs and generation rules along with the changed total.

### A.2 Check graph connections and CQs

Query counts by label and relationship, and run the phase's CQs. For a node with no relationships, check the source and generation rules to distinguish a legitimate reference node from a missing link. Counts show overall state. Pair them with CQ checks for relationships and properties.

When verifying links between Phases 2 and 1, compare these relationships and target IDs.

| Target | Check |
|---|---|
| `Resolution` via `MADE_AT` | Links to the `Meeting` identified by the source. |
| `Resolution` via `RESOLUTION_BELONGS_TO` | Distinguishes the relevant meeting and agenda item correctly. |
| `Resolution` via `REFERENCES` | Resolves each `Tdoc` reference from the source within the build scope. |
| Nodes shared by phases | IDs, MERGE keys, and property semantics agree. |

Agenda items can use meeting-independent and meeting-specific IDs. Judge them against the WG's generation and linking rules and CQs, not just node counts. Distinguish references outside the build scope from unresolved references inside it.

### A.3 Compare with a reference WG

| Comparison | Check |
|---|---|
| Labels and relationships on one side only | Is the difference specific to WG material or documented scope, or is it an omission? |
| Shared labels and relationships | Compare property semantics and formats, source and target nodes, and identity rules. |
| CQs on one side only | Check whether they cover WG-specific conditions and whether any exclusion agrees with the data. |
| Shared CQs | Verify that they test the same contract and have comparable input, meeting, and version scopes. |

Confirm exclusions against both the specification and the material. Record absence in a bounded sample as a sample observation rather than assuming it applies to the whole WG.

### A.4 Record validation results

Write local results to `logs/common/RAN{X}/verification/phase-{start}-{end}/summary.md`. Include the following.

- Run date, code and input identities, WG, phase, meetings, specification versions, and actual database endpoint.
- Expected and observed results, CQ PASS, FAIL, WARN, and SKIP outcomes, and checks not run.
- Differences from the reference WG, links across phases, causes, fixes, and retest results.
- The final verdict and what it covers.

Mark the phase complete only after all required gates and checks pass. Record recommendations and out-of-scope items separately from required failures. Check the [release decision criteria](post_audit_process.md#release-decision-criteria) as well.

## B. Compare the current state of several WGs

After updating several WGs or during a release review, gather the current state in a table. Use one column per built WG and label unselected WGs and phases as not built or not checked. This summarizes WG-level completion checks.

### B.1 What to compare

| Category | What to record |
|---|---|
| Build scope | Completed phases, meeting range, specification versions, and material types by WG |
| Connections | Agreement between registry and run settings and the actual Neo4j endpoints and Qdrant collections |
| Data volume | Counts of `Tdoc`, CR, LS, Meeting, Section, and TR, plus Qdrant points by collection |
| Validation | Applicable CQ totals per phase and PASS, FAIL, WARN, SKIP, and not-run counts |
| Structure and payload | Shared field semantics and formats, WG extensions, and required labels and relationships |
| Update settings | WGs, inputs, endpoints, collections, and run histories for Phases 10 and 11 |

### B.2 Query and aggregate

1. Confirm each WG's actual connection settings and query Neo4j counts by label and relationship.
2. List Qdrant collections and their point counts. Focus on the collections needed for the selected phases and materials.
3. Read the conditions and verdict from each WG's CQ result JSON and enter them in the table.
4. Mark differences in input scope, code, and run date before comparing results.

Keep these local outputs under `logs/common/snapshot/`. For example, use `snapshot_YYYY-MM-DD.md` for the comparison table, matching JSON for the aggregate values, and `anomalies_YYYY-MM-DD.md` for differences to investigate and actions taken.

### B.3 Explain differences and confirm completion

| Observation | How to judge it |
|---|---|
| Different CQ pass rates by WG | Compare CQ definitions, applicability, and checks not run, then investigate each required failure. |
| Different data totals or proportions | Check meeting volume, document types, assigned specifications, and gaps in collection. WG ratios alone do not identify defects. |
| Missing required labels, relationships, or payloads | Compare with the source, build specification, and CQs, then fix and retest against the required contract. |
| Different connection settings | Check the WG, live database, and collection before correcting the run configuration. |
| Different phase status | Distinguish complete, incomplete, not built, and not checked, then identify the next task per WG. |

Use the applicable build specification, CQs, and release contract as the criteria. Observed proportions do not justify inventing a completion threshold.

## Related documentation

- [Phase validation and release decisions](post_audit_process.md)
- [Onboarding a new WG](new_wg_onboarding_guide.md)
- [Small validation builds and scoped work installs](../../../common/process/internal_install_guide.md)
