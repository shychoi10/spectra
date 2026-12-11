# Task 3 — ChangeDetector

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-10/step3_change-detector.md)

This module supports scenario C, the fully automatic run. It scans the remote archive to detect new meetings (Spec §2.3 D-1 through D-5).

## Design (Spec §2.3)

### Processing sequence

```
1. Scan the archive root for TSGR1_* folders (D-1).
2. Normalize the folder name, for example TSGR1_123 to RAN1#123 (D-3).
3. Keep meetings where meeting_start ≤ number ≤ meeting_end.
4. Compare completed meetings and detailed state to find pending meetings, including retries (D-2).
5. Inspect Report/ or Reports/ and children one level below. Keep meetings classified as COMPLETE by the shared checker (D-5).
6. Sort the oldest first (D-4).
```

### Spec §2.3 mapping

| # | Requirement | Implementation |
|---|-------------|----------------|
| D-1 | Reach the remote archive | HTTP scan of the archive root (`PipelineConfig.ftp_base_url`) |
| D-2 | Read processing history | `StateManager.get_processed_meetings()` |
| D-3 | Normalize meeting IDs | Reuse `normalize_meeting_id()` from config_loader.py |
| D-4 | Order pending meetings | Sort ascending using `extract_meeting_number()` |
| D-5 | Check meeting completion | `decide()` in `core/minutes_recognizer.py` evaluates names in the report folders and their immediate child folders and returns only meetings marked COMPLETE. See Spec §2.3 D-5 for the criteria |

### Return data

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN1#123
    ftp_folder: str        # FTP: TSGR1_123
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR
    report_file: str | None
```

### Dependencies

| Module | Used for |
|--------|----------|
| `config_loader.py` | `PipelineConfig`, `StateManager`, `normalize_meeting_id()`, and `extract_meeting_number()` |
| `minutes_recognizer.py` | `find_report_dirs()`, `archived()`, and `decide()` share minutes recognition with the download step |

## Output

| File | Role |
|------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/core/change_detector.py` | `ChangeDetector` scans the archive and finds pending meetings |

## Earlier validation

The archive counts and ranges below come from prior runs. The configured range was 84–126, and the completion list held 60 meetings in the previous measurement. The review did not query the remote listing again. Under current Spec §4.3 handling, a root listing failure is reported as an automatic detection error and exits with code 1.

### Unit checks

- Import succeeded with all config_loader.py dependencies resolved.
- D-3 normalization passed four cases (TSGR1_123, 122b, 105-e, and 100b_e).
- D-4 sorted [RAN1#121, RAN1#122, RAN1#122b, RAN1#123] correctly, placing bis after the numbered meeting.
- Range filtering included RAN1#123 and excluded RAN1#83 and RAN1#200.

### Remote archive integration checks

- D-1 found 163 TSGR1_* folders at the archive root.
- D-2 checked against 58 previously completed meetings.
- D-3 plus the 84–123 range reduced 163 folders to one pending candidate (RAN1#123).
- D-5 scanned Report/ and marked `Final_Minutes_report_RAN1#123_v100.zip` COMPLETE.
- D-4 had only one candidate, so that run needed no ordering decision. Unit tests covered multiple candidates.
- TSGR1_124 through 127 were correctly excluded by end=123.

## Quality improvements

| ID | Severity | Issue | Fix |
|----|----------|-------|-----|
| F-1 | **FAIL** | Archive pattern did not match e-meeting directories (`TSGR1_105-e`, `TSGR1_100b_e`) | Changed `r'^TSGR1_\d+[a-z]?$'` to `r'^TSGR1_\d+[a-z]?(?:[-_]e)?$'` |


## Listing errors and retries

Automatic detection exits with code 1 if it cannot list the archive root, the report folders or their immediate child folders, or `Docs/` in a duplicate meeting folder. This differs from an empty successful listing or minutes that have not yet been published. Completion checks consider the detailed status of each meeting. The pipeline records a meeting as complete only after full processing and passing CQs. See [the overview](README.md#completion-and-retries) for retry instructions.
