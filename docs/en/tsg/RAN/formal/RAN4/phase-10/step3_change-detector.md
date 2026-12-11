# Task 3 — Detect changes

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN4/phase-10/step3_change-detector.md)

This module drives scenario C, the full automatic run. It scans FTP to discover new meetings (design specification §2.3, D-1 through D-5).

## Design (design specification §2.3)

### Workflow

```
1. Scan the FTP root for TSGR4_* directories (D-1).
2. Normalize the folder name to a canonical ID, such as TSGR4_119 to RAN4#119 (D-3).
3. Filter for meetings whose number is between meeting_start and meeting_end, inclusive.
4. Compare with processed_meetings to find unprocessed meetings (D-2).
5. Check Report/ for each unprocessed meeting and use COMPLETE when a final report is found (D-5).
6. Sort oldest meetings first (D-4).
```

### Mapping to design specification §2.3

| # | Requirement | Implementation |
|---|---|---|
| D-1 | Access the remote repository | Scan the FTP root over HTTP (`PipelineConfig.ftp_base_url`) |
| D-2 | Look up processing history | `StateManager.get_processed_meetings()` |
| D-3 | Normalize meeting IDs | Reuse `normalize_meeting_id()` from config_loader.py |
| D-4 | Order unprocessed meetings | Sort by `(extract_meeting_number(), canonical ID)` |
| D-5 | Check meeting completion | Use `decide()` in `core/minutes_recognizer.py` to check filenames in the meeting report directory and one level below. Return only COMPLETE meetings. See design specification §2.3 (D-5). |

### Return type

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN4#119
    ftp_folder: str        # FTP: TSGR4_119
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR
    report_file: str | None
```

### Dependencies

| Module | Use |
|---|---|
| `config_loader.py` | `PipelineConfig`, `StateManager`, `normalize_meeting_id()`, and `extract_meeting_number()` |
| `core/minutes_recognizer.py` | Determine publication status from the meeting report directory and filenames |

## Output

| File | Role |
|---|---|
| `scripts/tsg/RAN/formal/RAN4/phase-10/core/change_detector.py` | `ChangeDetector` class scans FTP and discovers unprocessed meetings |

## Listing errors and retries

If the lookup fails for the FTP root, a meeting report directory, a subdirectory one level below, or a duplicate meeting folder’s `Docs/` listing, automatic detection stops with exit code 1. A successful empty listing and a report that has not yet been published are separate cases. The processed meeting list also reflects per-meeting detailed state. A full run marks a meeting complete after it passes its CQs. See the [README](README.md#completion-and-retries) for retry steps.
Normalization follows the [canonical meeting ID rules](../../../../build/standards/meeting_id_normalization.md). The current default scope is 78–120.
