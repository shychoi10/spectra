# Task 2: Collection tasks

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-11/step2_collect-tasks.md)

| Task | Input and behavior | Output |
|---|---|---|
| TS-0 `ts_collect.py` | Compares the latest FTP ZIP for an explicit TS or the configured scope with the edition in state | `ontology/input/tsg/RAN/formal/TS/RAN5/{spec}/` |
| TR-0 `tr_collect.py` | Checks edition changes for explicit TRs or those in state, and flags entries new to state or absent from the CSV | `ontology/input/tsg/RAN/formal/TR/RAN5/{tr}/` |
| CR-0 `cr_collect.py` | Refreshes the portal CSV, normalizes and compares meeting IDs (for example, `RAN5#111` without the venue), and collects unique TSG ZIPs | `Rel-*/TSG/{pack}/` under the derived CR directory |

TS and TR share `FTPScanner`. It selects the latest edition by comparing the codes in ZIP names as strings. It does not look for maintenance editions of older releases or scan the entire FTP tree for new TR numbers. On success it saves Task 0 completion and the edition code, and marks the full update in progress. If the remote edition is unchanged but the full update did not finish, the next collection downloads it again so that KG and VDB updates can continue. A completed update for the same edition is skipped as unchanged. Listing failures appear in the result's failure list, although not every branch records a failure in state.

## Preserve existing inputs

Downloads go into a temporary directory outside the final input folder. The collector checks ZIP integrity, verifies that a DOCX matching the document number exists, checks that files with the same name agree, and extracts all document bodies. Collection failures at this point leave the existing inputs intact. The shared placement function moves previous DOCX and DOC files to a recovery directory before putting new files into place. An error or interruption during placement triggers restoration. If restoration fails, the recovery directory and diagnostic information are kept outside automatic cleanup. Successful placement or restoration removes the recovery directory.

TS-1 stops if there is no input DOCX and preserves the existing source. Uppercase `.DOCX` files are valid input. The synchronization step copies all new files to a temporary location before placing them. If moving or placing files fails or is interrupted, it restores the preceding edition. Failed restoration keeps the copies in the `.sync-` directory. Outdated derived conversions are removed only after placement.

## Collect CRs

With an empty release setting, the portal crawler refreshes the supported releases. It can reject a CSV with fewer rows than the previous one or with zero results. On failure it stops instead of continuing with the old CSV. The reader uses all local `Rel-*` CSVs, which can include releases the crawler did not refresh.

The collector obtains the TSG URL from the CSV's `tsg_ftp_url` first, then from the FTP address linked by the portal page. If neither source provides a URL, it checks the meeting folder named by `tsg_meeting`. Variations in the electronic meeting’s `e` suffix are treated as candidates for the same meeting. An invalid or missing explicit meeting is recorded as URL resolution failure. The older heuristic that estimates a meeting range from the TDoc number is used only for older CSVs without meeting metadata.

Only an FTP 404 is skipped as missing. Failure to resolve a URL and other download errors count as failures. ZIP verification and extraction take place in a temporary location outside `TSG/` before files go into the pack folder. A pack is reused as `SKIPPED` only when the original URL and each DOC and DOCX SHA-256 in `.collection.json` match the current files. With a missing or mismatched record, the collector downloads the ZIP again and adds only missing documents, retaining distinct existing files. Name collisions with different contents, and symlinks at the pack, completion record, or destination document, fail the operation and preserve existing files. A placement failure rolls back the files added by that operation.

## Dry-run and validation

For TS and TR, a dry run only checks FTP editions. For CR, it only reads local CSVs. It does not refresh a CSV, download a file, or write state, logs, or history.

Existing synthetic tests cover ZIPs without document bodies, corrupt archives, filename collisions, failed extraction or placement, and cleanup of prior editions. The shared `test_collection_retry.py` checks incomplete and complete updates for the same edition, collection of a new edition, and preservation of state during dry runs. Verify real FTP and portal collection separately in an operational run.
