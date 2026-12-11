# Task 5: Post-run competency questions

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-11/step5_post-validation.md)

`validation/post_validate.py` defines 28 CQs: 11 for TS, seven for CR, and 10 for TR. The five idempotency CQs in the design are separate implementation work. CR-K1 evaluates CRs contained in a CRPack. CR-K2 reports the number of CRs with a relationship divided by the number that list affected clauses. Neo4j results are materialized in a read transaction within a READ session. The validator closes the Neo4j and Qdrant connections at exit.

| CQ | What the check actually verifies |
|---|---|
| TS-C1 | Input DOCX exists |
| TS-C2 | Records a sample of local DOCX filenames and returns SKIP. FTP comparison requires the edition list captured at collection |
| TS-K1 | The specification has more than zero Sections |
| TS-K2 | Zero non-level-1 Sections lack a parent relationship |
| TS-K3 | Zero duplicate `sectionId` values |
| TS-K4 and K5 | Zero missing Table or Figure relationships for the specification prefix |
| TS-V1 | The specification has more than zero vector points |
| TS-V2 | None of the first 10 points lack `sectionId` or `specNumber` |
| TS-V3 | Each `sectionId` among the first 100 points exists exactly or in a release variant. SKIP if there is no ID |
| TS-E1 | Checks required definition links from item entities and the referenced Section and TS. CapabilityItem and Procedure require definition links and allow multiple clauses. Links are optional for the other three classes. Use with TS-K1 to verify Section presence |
| CR-C1 | The full CR input contains more than zero DOC or DOCX files |
| CR-C2 | Records the local TSG folder count and returns SKIP. Per-meeting coverage requires the list of collection targets |
| CR-K1 | PASS if a CR in the target CRPack has `reasonForChange`. SKIP if no CRPack contains the target meeting's CRs. Reports the number of CRs with the property divided by the number of CRs in the CRPacks |
| CR-K3 | Reports the CRPack count but returns a fixed SKIP |
| CR-K2 | PASS if no CR lists `clausesAffected`, or if at least one relationship exists. Reports the number of CRs with `MODIFIES_SECTION` divided by the number with `clausesAffected` |
| CR-V1 and V2 | Points exist in the full CR collection, and the first 10 carry `tdocNumber` |
| TR-C1 | Input DOCX or DOC exists |
| TR-C2 | Records a sample of local DOCX and DOC filenames and returns SKIP. FTP comparison requires the edition list captured at collection |
| TR-C3 | Returns a fixed SKIP because the check for newly detected reports in logs is unimplemented |
| TR-K1 and K4 | Required TR node properties and a node count of at most one |
| TR-K2 and K3 | Report TRImpact and `impactsSpec` counts but return a fixed SKIP |
| TR-V1 and V2 | The TR has points and the first 10 have required metadata |
| TR-V3 | FAIL if the TR has points but no corresponding TR node in the KG. Does not compare individual clauses |

Interpret each result together with its query scope. TS point counts aggregate by specification, and the orphan check accepts matches in any release. Per-meeting CR queries in Neo4j compare `coalesce(m.canonicalMeetingNumber, m.meetingNumber)` with the requested meeting string. An empty point sample yields zero missing metadata, so read that result with the point-existence CQ.

## How the runner applies CQs

Only CQs for executed tasks are selected. Standalone TS-3 runs TS-K1 and TS-E1 for each selected specification. A full TS run adds TS-E1 to TS-K1. The executor rechecks all entity inputs for the WG, but the post-run CQs verify source Sections and definition links for the selected specifications. Evidence and assertion validation for Features follows a separate Feature-loader contract. For TS and TR, the pipeline expands `ALL` into individual specification or report numbers from its processing and collection results. Passing `ALL` directly to the TS validator returns SKIP. The CR runner uses both full-run history and meeting-specific collection records, although some CQs check the full input.

Completion requires at least one result other than SKIP and all such results must be PASS. A full run records targets as `completed` after successfully saving the report and closing the validator. A standalone task records its task and CQ results without changing the full completion status. The runner counts SKIP separately and leaves a target incomplete when all results are SKIP. For automatic TS or TR collection, `NO_CHANGES` means at least one specification was actually checked and all editions were unchanged. `NO_TARGETS` means there were no items to check. Neither case writes new CQ results or a full completion record.

TS and TR are evaluated per target, so successful targets keep their completion records after a mixed run. CR runs the existing full-scope CQs once to determine completion for the meetings assigned to that run.

An exception during the CQs, report save, or validator shutdown withholds completion and records `ERROR: ...`. Empty CQ results or an explicit FAIL also withhold completion. If no candidate passes the CQs after task success, the run ends as FAILED. If only some complete, it ends as PARTIAL. Both return exit code 1.

The summary uses `총 N건: X PASS / Y FAIL` (N total, X PASS, Y FAIL) and appends ` / Z SKIP` when applicable.

## Preserve run results

Check completion by comparing the report with the state and history files from the same machine. Record input scope, editions, collection, and status per CQ. Preserve the original results before repeating the selected scope. Also record the reasons for SKIP and the count of checks actually evaluated.
