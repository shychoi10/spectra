# Task 3 — ChangeDetector

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN2/phase-10/step3_change-detector.md)

This module supports scenario C, the fully automatic run. It scans the RAN2 archive to detect new meetings (Spec §2.3 D-1 through D-5).

## Design (Spec §2.3)

### Processing sequence

```
1. Scan the archive root (WG2_RL2/) over HTTP for TSGR2_* folders (D-1).
2. Normalize folder names, for example TSGR2_131bis to RAN2#131bis (D-3).
3. Keep meetings where 93 ≤ meeting_number ≤ 135.
4. Compare with processed_meetings to find pending meetings (D-2).
5. Inspect Report/ for each pending meeting. A final report qualifies as COMPLETE (D-5).
6. Sort the oldest first (D-4).
```

### Spec §2.3 mapping

| # | Requirement | Implementation |
|---|-------------|----------------|
| D-1 | Reach the remote archive | HTTP scan of the archive root (`PipelineConfig.ftp_base_url` = `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/`) |
| D-2 | Read processing history | `StateManager.get_processed_meetings()` (56 meetings in the prior inspection) |
| D-3 | Normalize meeting IDs | Reuse `normalize_meeting_id(raw, wg="RAN2")` from config_loader.py |
| D-4 | Order pending meetings | Sort ascending using `extract_meeting_number()`, placing bis after the numbered meeting |
| D-5 | Check meeting completion | `decide()` in `core/minutes_recognizer.py` evaluates names in the report folders and their immediate child folders and returns only meetings marked COMPLETE. See Spec §2.3 D-5 for the criteria |

### Recognize meeting folders

The scanner has no separate meeting-name grammar. It first filters by the `TSGR2_` prefix. It accepts a folder if `normalize_meeting_id()` returns a canonical ID, and treats an empty string as a non-meeting folder. This keeps the grammar in one function. A separate scanner pattern could disagree with normalization and quietly miss meeting candidates.

Unlike RAN1, RAN2 spells out the bis suffix, as in `TSGR2_131bis`. Its e-meetings use both `TSGR2_109-e` and `TSGR2_109_e`. Normalization drops the e marker and resolves both to `RAN2#109`.

### Return data

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN2#131bis
    ftp_folder: str        # FTP: TSGR2_131bis
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR | UNCHECKED
    report_file: str | None
```

### Dependencies

| Module | Used for |
|--------|----------|
| `config_loader.py` | `PipelineConfig`, `StateManager`, `normalize_meeting_id()`, and `extract_meeting_number()` |
| `core/minutes_recognizer.py` | Determine publication status from the names of report folders and files |

## Output

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/core/change_detector.py` | `ChangeDetector` scans the archive and finds pending meetings |

## Earlier validation

The review did not query the archive again. The configured range is #93–#135 and the earlier inspection used 56 processing history entries. Candidates and integration results below come from that record. A list copy log cannot establish directly that a final report was published.

### Unit checks

- Import succeeded with all `config_loader.py` dependencies resolved.
- D-3 passed four cases (`TSGR2_131bis`, `TSGR2_131`, `TSGR2_109-e`, and `TSGR2_109_e`).
- D-4 sorted `[RAN2#131, RAN2#131bis, RAN2#132]` correctly, placing bis after the numbered meeting.
- Range filtering included `RAN2#131bis` and excluded `RAN2#85` and `RAN2#200`.

### Remote archive integration record

- D-1 found TSGR2_* folders under the WG2_RL2/ archive root.
- D-2 checked against 56 previously completed meetings.
- D-3 plus the range filter left one pending candidate, RAN2#131bis.
- D-5 was previously marked COMPLETE based on an inference from the list copy log. This differs from directly confirming that the final report was published.
- D-4 had only one candidate, so that run needed no ordering decision.

## Earlier quality improvements

| ID | Severity | Issue | Fix |
|----|----------|-------|-----|
| F-1 | **FAIL** | The archive pattern missed RAN2 e-meeting and bis suffixes | The early change extended the pattern for bis and e-meeting names. The current folder check uses the shared `normalize_meeting_id()` grammar described above |

## Differences from RAN1

| Item | RAN1 | RAN2 |
|------|------|------|
| Archive root | `WG1_RL1/` | `WG2_RL2/` |
| Folder recognition | Shared rules from `normalize_meeting_id()` | Same (no working group-specific regex) |
| bis naming | Single letter (`TSGR1_122b`) | Spelled out (`TSGR2_131bis`) |
| e-meetings | A few, such as `TSGR1_105-e` and `TSGR1_100b_e` | Many, with 14 from `TSGR2_109-e` to `TSGR2_121bis-e` |

## Error handling

| Situation | Handling |
|-----------|----------|
| Cannot list the archive root | Print the failure reason and exit with code 1. A successfully fetched empty list instead means there is no new meeting to process |
| Folder starts with `TSGR2_` but does not match meeting name rules | Exclude it, log the count and first five names at INFO |
| No Report/ | Mark `NOT_READY`, leave it out of this run's candidates, and retry on the next run |
| Only draft minutes | Mark `DRAFT`, skip this run, and reevaluate on the next run |
| `StateManager` cannot load | Corrupt `incremental_state.json` stops the pipeline |

## Example RAN2 scenario C run

The final report for RAN2#131bis is published late, after RAN2#132 has already been processed.

```
1. Scan the archive and find [TSGR2_93, ..., TSGR2_131, TSGR2_131bis, TSGR2_132].
2. D-3 normalizes to [RAN2#93, ..., RAN2#131, RAN2#131bis, RAN2#132].
3. The range filter (93–132) keeps all these meetings.
4. D-2 compares against 56 completed meetings. Only [RAN2#131bis] is pending.
5. D-5 checks Report/ and marks it COMPLETE because the final report exists.
6. D-4 leaves the one candidate [RAN2#131bis] unchanged.
7. Pass RAN2#131bis to MeetingPipeline.
```

## Module boundaries

`ChangeDetector` accesses the archive, normalizes IDs, filters, and sorts. Task 1's `01_download_meeting.py` performs downloads. The detector reads listings for the report folders and their immediate children over HTTP GET and inspects the names. It does not download document text. If several folders share a canonical meeting ID, it picks the one with the most files in `Docs/` and checks that it contains every file from folders to be excluded. A file unique to an excluded folder or a listing error stops the run.


## Listing errors and retries

Automatic detection exits with code 1 if it cannot list the archive root, the report folders or their immediate child folders, or `Docs/` in a duplicate meeting folder. This differs from an empty successful listing or minutes that have not yet been published. Completion checks consider the detailed status of each meeting. The pipeline records a meeting as complete only after full processing and passing CQs. See [the overview](README.md#completion-and-retries) for retry instructions.
