# Task 5 — Post-run competency questions

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-11/step5_post-validation.md)

`validation/post_validate.py` provides 28 competency questions (CQs): 11 for TS, seven for CR, and ten for TR. The five idempotency CQs in the design are separate from these checks. CR-K1 uses the set of CRs included in CR Packs. CR-K2 uses the number of CRs with a relationship divided by the number of CRs with affected clauses. The RAN4 validator originally diverged from RAN1: it had no SKIP status and used `TDoc` and `MADE_AT` in CR-K1 and CR-K3 despite those labels and relationships not being loaded. It now follows the RAN1 implementation while retaining WG-specific wording and meeting examples. Neo4j queries turn results into lists in read transactions in a READ session before returning. The validator closes its Neo4j and Qdrant connections when it exits.

| CQ | What it checks |
|---|---|
| TS-C1 | DOCX inputs exist |
| TS-C2 | Records a sample of local DOCX filenames and reports SKIP. Comparison with FTP versions requires the version inventory from the collection time |
| TS-K1 | At least one Section for the specification |
| TS-K2 | No missing parent edges for Sections below level 1 |
| TS-K3 | No duplicate `sectionId` values |
| TS-K4 and TS-K5 | No missing Table and Figure relationships for the specification prefix |
| TS-V1 | At least one point for the specification |
| TS-V2 | No missing `sectionId` or `specNumber` in the first ten points |
| TS-V3 | The `sectionId` values in the first 100 points exist as exact IDs or in any release variant. If there are no IDs to check, reports SKIP |
| TS-E1 | Required definition links for the target TS item entities and their Section and TS targets. CapabilityItem and Procedure require definition links and allow multiple sections. Links are optional for the other three classes. Check Section existence in conjunction with TS-K1 |
| CR-C1 | At least one DOC or DOCX in the complete CR inputs |
| CR-C2 | Records the local TSG directory count and reports SKIP. Coverage comparison by meeting requires the collection target list |
| CR-K1 | PASS when at least one CR in the matching CR Packs has `reasonForChange`. SKIP if the target meeting’s CRs appear in no CR Pack. The value is the count with that property divided by the CR Pack CR count |
| CR-K3 | Displays the CR Pack count and always reports SKIP |
| CR-K2 | PASS if there are no `clausesAffected` targets or at least one corresponding relationship exists. The value counts CRs with `MODIFIES_SECTION` divided by CRs with `clausesAffected` |
| CR-V1 and CR-V2 | Points exist in the whole CR collection, and the first ten have `tdocNumber` |
| TR-C1 | DOCX or DOC inputs exist |
| TR-C2 | Records a sample of local DOCX and DOC filenames and reports SKIP. Comparison with FTP versions requires the version inventory from the collection time |
| TR-C3 | Always SKIP because the new-report detection log check is not implemented |
| TR-K1 and TR-K4 | Required TR node properties and no more than one TR node |
| TR-K2 and TR-K3 | Display TRImpact and `impactsSpec` counts and always report SKIP |
| TR-V1 and TR-V2 | Points exist for the TR and the first ten have the required metadata |
| TR-V3 | FAIL when points exist but the graph has no TR node. This does not compare sections individually |

Interpret the CQs with the scope in the table. TS point counts aggregate by specification, and orphan checks allow a match in any release. For a CR graph query scoped to a meeting, `coalesce(m.canonicalMeetingNumber, m.meetingNumber)` is compared against the meeting string passed in. An empty sample has zero missing metadata values, so read that result together with the check that points exist.

## Running the checks from the pipeline

The pipeline selects only the CQs for tasks that ran. Standalone TS-3 runs TS-K1 and TS-E1 for each selected specification. A full TS run adds TS-E1 to its existing TS-K1 check. The loader reconciles input entities across the whole WG, but these post-run CQs check the original sections and definition links for the selected specifications. The Feature loader has a separate contract for review evidence and assertion validation. For TS and TR, the pipeline expands `ALL` into individual identifiers using the processing and collection results. Passing `ALL` directly to the TS validator returns SKIP. The CR pipeline uses both whole-run history and per-meeting collection records, while some CR CQs still cover the whole corpus.

The post-run checks meet the completion criteria when at least one result is not SKIP and every such result is PASS. A full run records `completed` only for targets whose reports are saved successfully and whose validator closes successfully. Standalone task success records that task’s results and CQs without marking the full pipeline complete. SKIP is counted separately. If all results are SKIP, the run leaves that target incomplete. During automatic TS or TR collection, `NO_CHANGES` means that at least one specification was compared and all matched their previous versions. `NO_TARGETS` means there was nothing to check. Neither case produces new CQ or overall completion records for the run.

TS and TR completion is evaluated per target. When there are several targets, the script keeps the completion records for those that passed. The CR pipeline runs its existing whole-scope CQs once to decide completion for the meetings it handled.

An exception during CQ execution, report saving, or validator shutdown defers completion and records `ERROR: ...`. Empty CQ results and a reported FAIL also defer completion. If all completion candidates are deferred after tasks succeed, the overall result is FAILED. If only some candidates complete, it is PARTIAL. A final PARTIAL or FAILED returns exit code 1.

The report prints `총 N건: X PASS / Y FAIL` (N checks in total), followed by ` / Z SKIP` when applicable.

## Historical run records

The previous review found 30 entries in `update_history.json` and no individual `validation_report.json` files. Records that pair TS-1 NO_DATA with 5/5 PASS, TR-1 NO_DATA with 4/4 PASS, or CR-1 FAILED with 3/3 PASS are historical values, not new measurements of current CQs. The review did not reproduce the previous 89/89 PASS, Neo4j figures, or failure causes. At the time, CR-K1 and CR-K3 used the `TDoc` label and `MADE_AT` relationship, which were absent from the loaded graph. Both CQs reported PASS regardless of the value, so their historical records do not verify the actual target.

The review tested read transactions and result return, JSON saving, and dry-run paths. It ran pre-validation checks V-1 through V-7 and the post-run CQs against Neo4j and Qdrant with state writes disabled. The state file hashes matched before and after the run. Post-run CQs covered every TS and TR key in the graph and the entire CR scope. The seven CR CQs included one SKIP and no failures. Of 290 TS CQs for 29 targets, two failed and one was skipped. Both failures were for 38.173 (TS-K1 and TS-V1). Of 1,000 TR CQs for 100 targets, one failed and 300 were skipped. The failure was TR-V1 for 38.763. Specification 38.173 is absent from `TS_SPECS` and has no `Rel-*` directory among the original documents ([Phase 7](../phase-7/README.md)). Report 38.763 is outside the TR file and collection scopes ([Phase 9](../phase-9/README.md)). In both cases, the graph key inventory and the loading scope differ. They do not indicate a loading defect. All CR CQs for the latest meeting in the review, RAN4#119, passed, with CR-K1 at 379/379 and CR-K2 at 220/411. The run did not perform regressions for other phases’ CQs or compare two real loads to test idempotency.
