# Step 3. ChangeDetector (RAN3)

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN3/phase-10/step3_change-detector.md)

ChangeDetector is the core module for Scenario C, the fully automatic run. It scans the remote FTP directory to detect new RAN3 meetings (Spec §2.3 D-1–D-5). It uses the RAN1 ChangeDetector structure. For RAN3, `normalize_meeting_id()` maps all three suffix variants (`bis`, `-bis`, and `bis-e`) to the same canonical form.

## Design (Spec §2.3)

### Execution flow

```
1. Scan the FTP root (WG3_Iu) → list TSGR3_* folders (D-1)
2. Normalize folder names to canonical IDs (D-3)
   TSGR3_99bis      → RAN3#99bis
   TSGR3_121-bis    → RAN3#121bis
   TSGR3_114bis-e   → RAN3#114bis
3. Filter the range: meeting_start(91) ≤ number ≤ meeting_end(133)
4. Compare against processed_meetings → find unprocessed meetings (D-2)
5. Check Report/ for each unprocessed meeting → COMPLETE if a final report exists (D-5)
6. Sort by oldest meeting first (D-4)
```

### Spec §2.3 requirements

| # | Requirement | Implementation |
|---|-------------|----------------|
| D-1 | Access the remote repository | HTTP scan of the FTP root (WG3_Iu), using `PipelineConfig.ftp_base_url` |
| D-2 | Query processing history | `StateManager.get_processed_meetings()` |
| D-3 | Normalize meeting identifiers | `normalize_meeting_id()` accepts the three RAN3 bis variants |
| D-4 | Order unprocessed meetings | Sort by `extract_meeting_number()` in ascending order, with bis after the base meeting |
| D-5 | Determine whether a meeting is complete | Use `decide()` in `core/minutes_recognizer.py` to assess filenames in the report folder and its immediate subfolders. Return only COMPLETE meetings (see Spec §2.3 D-5 for the rules). |

### Identify meeting folders

The scanner first filters by the `TSGR3_` prefix. It accepts a folder when `normalize_meeting_id()` returns a canonical ID, and rejects it when the function returns an empty string. The normalization function defines the folder-name grammar in one place. A separate scanner regex could diverge and silently omit meetings from the candidate list.

Different RAN3 bis spellings map to the same canonical form.

| FTP folder | Canonical ID |
|------------|--------------|
| `TSGR3_99bis` | `RAN3#99bis` |
| `TSGR3_121-bis` | `RAN3#121bis` |
| `TSGR3_114bis-e` | `RAN3#114bis` |
| `TSGR3_127-bis` | `RAN3#127bis` |
| `TSGR3_130` | `RAN3#130` |

### Return data structure

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN3#99bis
    ftp_folder: str        # FTP: TSGR3_99bis
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR
    report_file: str | None
```

### Dependencies

| Module | Items used |
|--------|------------|
| `config_loader.py` | `PipelineConfig`, `StateManager`, `normalize_meeting_id()`, `extract_meeting_number()` |
| `core/minutes_recognizer.py` | Determines publication status from the report folder and filenames |

## Artifacts

| File | Purpose |
|------|---------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/core/change_detector.py` | `ChangeDetector` scans FTP and detects unprocessed meetings |

## Previous verification records (no FTP run in this review)

### Unit checks

- Imports succeeded. All `config_loader.py` dependencies resolved.
- D-3 normalization passed for the three bis variants (99bis, 121-bis, 114bis-e) and the plain numeric form.
- D-4 sorting used ascending meeting numbers, with bis after the base meeting.
- Range filter: RAN3#130 IN, RAN3#90 OUT (start=91), and RAN3#200 OUT (end=133).

### FTP integration checks

- D-1 detected TSGR3_* folders in the FTP WG3_Iu root.
- D-2 compared candidates with 55 existing `processed_meetings` entries.
- D-3 and the range filter (91–133) identified unprocessed candidates.
- D-5 scanned `Report/` and returned COMPLETE when it found a final report.
- Earlier documentation claims Scenario C succeeded for #99bis. The current history and CQ files do not substantiate that run.

## Quality improvement history

| ID | Severity | Issue | Fix |
|----|----------|-------|-----|
| F-1 | FAIL | The initial regex did not match `TSGR3_99bis`, where `bis` touches the meeting number. | Extended the regex to accept all three bis variants. |
| W-1 | WARN | The processed-meeting lookup can fail if `normalize_meeting_id()` maps `-bis` and `bis` to different canonical IDs. | Compare normalized canonical IDs on both sides. The earlier description of comparing source spellings directly does not match the implementation. |
| W-2 | WARN | D-5 discovery in `Report/` was case sensitive. | Applied `suffix.lower()`. |

## Sorting and priority

D-4 puts the oldest meetings first. `extract_meeting_number()` is used as follows.

1. Extract the numeric portion (for example, RAN3#99bis → 99).
2. For the same number, use the canonical string as the second key.
3. The final sort key is `(number, canonical)`. There is no +0.5 weighting.

Example order: [RAN3#99, RAN3#99bis, RAN3#100, RAN3#101, RAN3#101bis].

---

## Related documents

- [README](README.md)
- [Design specification](design-spec/new_meeting_update.md)
- [Step 2. Configuration system](step2_config-system.md)
- [Step 4. Meeting pipeline](step4_meeting-pipeline.md)

## Choose among duplicate FTP folders

When multiple FTP folders map to the same canonical ID, choose the folder with the largest Docs listing. Files found only in the other folders are reported in a warning and left out. Check the file scope of the selected folder.

## Listing failures and retries

Automatic discovery exits with code 1 if it cannot list the FTP root, the report folder, an immediate report subfolder, or `Docs/` in a duplicate meeting folder. An empty result or a report that has not been published is a separate outcome. The processing history also tracks details for each meeting. A meeting is recorded as complete after full processing and a passing CQ result. See the [README](README.md#completion-and-retries) for retry instructions.
