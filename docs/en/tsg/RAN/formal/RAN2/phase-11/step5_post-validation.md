# Task 5 — Post-run CQs

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-11/step5_post-validation.md)

`validation/post_validate.py` supplies 28 CQs: 11 TS, seven CR, and ten TR. The design's five idempotence CQs are separate implementation work. CR-K1 evaluates CRs included in CR packs. CR-K2 reports the number of CRs with the relationship divided by the number of CRs with affected sections. Neo4j lookups collect results into a list inside a read transaction in a READ session, and shutdown closes both Neo4j and Qdrant connections.

| CQ | What it checks |
|---|---|
| TS-C1 | Input DOCX exists |
| TS-C2 | Records a sample of local DOCX filenames and returns SKIP. A comparison needs the FTP edition list recorded during collection |
| TS-K1 | The specification has more than zero sections |
| TS-K2 | Each section outside level 1 has a parent relationship |
| TS-K3 | Zero duplicate sectionId values |
| TS-K4 and K5 | No missing table or figure relationships under the specification prefix |
| TS-V1 | The specification has more than zero points |
| TS-V2 | Every one of the first ten points has sectionId and specNumber |
| TS-V3 | Each sectionId in the first 100 points exists exactly or under some release variant. SKIP if there are no IDs |
| TS-E1 | Required definition links and their target sections and TSs. CapabilityItem and Procedure require definition links and can link to multiple sections. The other three classes have optional links. Section presence is also checked through TS-K1 |
| CR-C1 | The total number of CR input DOC and DOCX files is greater than zero |
| CR-C2 | Records the count of local TSG directories and returns SKIP. A per-meeting coverage comparison needs the list of CRs eligible for collection |
| CR-K1 | PASS if any CR in a CR pack has reasonForChange. SKIP if no CR pack contains the meeting's CRs. Reports CRs with that property divided by CRs in those packs |
| CR-K3 | Reports the CR pack count but always returns SKIP |
| CR-K2 | PASS if no CR has clausesAffected or at least one relationship exists. Reports CRs with MODIFIES_SECTION divided by CRs with clausesAffected |
| CR-V1 and V2 | The full CR collection has points and the first ten have tdocNumber |
| TR-C1 | Input DOCX or DOC exists |
| TR-C2 | Records a sample of local DOCX or DOC filenames and returns SKIP. A comparison needs the FTP edition list recorded during collection |
| TR-C3 | Always SKIP because new detection log checks are not implemented |
| TR-K1 and K4 | Required TR node properties and no more than one node |
| TR-K2 and K3 | Reports the counts of TRImpact and impactsSpec but always returns SKIP |
| TR-V1 and V2 | The TR has points and the first ten have required metadata |
| TR-V3 | FAIL if points exist but the KG lacks the TR node. This is a TR-level check, not a section comparison |

Interpret each CQ within its reported lookup scope. TS point counts use the specification number, and the orphan check accepts a match in any release. For a meeting's CRs, the KG query compares `coalesce(m.canonicalMeetingNumber, m.meetingNumber)` with the supplied meeting string. An empty sample has no missing metadata, so check it alongside the CQ for point presence.

## Execution integration

Only CQs for tasks that ran are selected. Running TS-3 alone checks TS-K1 and TS-E1 for each selected specification. A full TS run adds TS-E1 alongside TS-K1. The runner reconciles entity inputs for the entire WG, but these post-run CQs look at source sections and definition links for the selected specifications. The Feature loader has a separate contract for reviewed evidence and assertions. For TS or TR, the pipeline expands `ALL` to individual numbers from tasks or collection results before checking them. The TS validator returns SKIP if it receives `ALL` directly. CR uses overall execution history and per-meeting collection records, though some CQ checks still cover the full CR scope.

Completion requires at least one non-SKIP post-run result, all non-SKIP results at PASS, a saved report, and successful validator shutdown. A full run records eligible targets as `completed`. A standalone task records task success and its CQ results without changing overall completion. Counts report SKIP separately, and a target with only SKIP stays pending. Automatic TS or TR collection records `NO_CHANGES` if at least one specification was compared and all editions were unchanged, or `NO_TARGETS` when there were no targets. Neither writes new CQ or overall completion records.

TS and TR outcomes are per target, so successful targets keep their completion records in a multi-target run. CR checks run once over the existing whole scope to judge completion for the selected meeting.

If running CQs, saving reports, or closing the validator raises an exception, completion stays pending and the pipeline records `ERROR: ...`. Empty CQ output and explicit FAIL also prevent completion. After successful tasks, the pipeline yields FAILED if CQs hold back every candidate target and PARTIAL if only some complete. Both statuses return exit code 1.

Report summaries use the format `총 N건: X PASS / Y FAIL` (N total). If there are skips, the summary adds ` / Z SKIP`.

## Execution records from an earlier review

The earlier review found seven entries in `update_history.json` and no individual `validation_report.json` files. TS overall 9/10 PASS, TS-2 3/3 PASS, TR overall 10/10 PASS, TR-1 4/4 PASS, and TR-2 3/3 PASS are historical messages. The first full TR entry recorded TR-1 NO_DATA, a list of failures, and a skipped TR-2. Older PASS messages that differ from current fixed SKIP behavior do not establish completion of current CQ validation. CR only had dry-run N/A. No available report or history entry established 227/227 PASS. This review did not rerun the actual CQs.

The review exercised read transactions and result handling, JSON writes, and the dry-run path. A recorded run of prechecks V-1 through V-7 and post-run CQs used Neo4j and Qdrant while blocking state writes and comparing state file hashes before and after. The hashes matched. Post-run CQs covered all TS and TR keys in the KG and the full CR scope. There were zero FAIL across 140 CQs for 14 TSs, 80 CQs for eight TRs (24 SKIP), and seven CR CQs (one SKIP). All CR CQs for RAN2#134 passed, with CR-K1 at 181/181 and CR-K2 at 63/183. The review did not check CQ regressions in other phases or compare two actual loads for idempotence.
