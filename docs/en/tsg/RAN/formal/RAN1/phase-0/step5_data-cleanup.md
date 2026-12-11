# Phase-0, Step-5: Data Cleanup for Parsing

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/step5_data-cleanup.md)

This page records the plan, categories, and results of the first cleanup. The removal and move commands and the completion figures below describe that run. Before a new cleanup, compare current file references and identify which files are originals and which are converted copies. See the [shared conversion guide](../../../../build/phase-0/README.md#doc-conversion) for current DOC conversion and verification.

**What uses these files.** RAN1 Phase-1 creates graph metadata from TDoc List spreadsheets ([Phase-1](../phase-1/README.md)). The meeting document and report cleanup on this page prepared inputs for later phases that parse the full text. Phase-0 Step-7 is [TR collection](step7_tr-download.md).

**Comparison of historical counts.** The first and final meeting category tables each add up to 59, compared with the 60 recorded in the summary. The stage-by-stage report savings total 156.07 MB. Roughly 40 MB of system metadata was counted separately. The original “156 MB overall” figure appears below as recorded. Read it alongside the scope of each table.

## Historical Objective

Cleanup under `derived` prepared inputs for later full-text parsing.
- Remove system metadata that the parsers do not use.
- Clean up duplicates and temporary files.
- Identify which files the parsers should read.
- Prepare a smaller, clearly organized input set.

**Why Cleanup?**
- Shorter parsing runs by skipping files outside the target set.
- More free disk space, estimated at 156 MB for the recorded scope.
- Clearer directory structure by retaining the final version when present.
- Less duplicated content going into the parsers.

---

## Historical Overview

**Input**: `data/corpus/tsg/RAN/formal/*/RAN1/derived/` (126,028 Meeting files, 42 GB)
**Output**: Files prepared for parsing (156 MB saved in the recorded run).

### Cleanup and Documentation Scope

```
Phase-0 Step-5 Stages
├── Stage 5-1: System Metadata Cleanup     [40 MB, ZERO risk] COMPLETE (2025-11-12)
├── Stage 5-2: Meeting Reports Cleanup     [156 MB, LOW-MED risk] COMPLETE
├── Stage 5-3: Duplicate/Temp Cleanup      [<1 MB, LOW risk] COMPLETE (2025-11-12)
└── Stage 5-4: TIMEOUT Files Documentation [13 files, 0 MB] COMPLETE
```

---

## Measurements Before Cleanup

### Overall Statistics

| Metric | Value |
|------|-----|
| **Total files** | 126,028 extracted meeting files |
| **Total size** | 42 GB |
| **Direct directories** | 75 at the top level |

### Category Breakdown

| Category | Files | Size | Share |
|----------|---------|------|------|
| **Meetings** | 126,028 | 42 GB | 99.5% |
| **Change Requests** | 706 | 122 MB | 0.3% |
| **Specs** | 5 | 9.9 MB | 0.02% |
| **Metadata** | 1 | 5 KB | - |

### File Format Distribution

| Format | Count | Share | Planned parsing |
|------|------|------|----------|
| **DOCX** | 97,598 | 74.8% | Included |
| **DOC** | 23,434 | 18.0% | Included |
| **PPTX** | 3,347 | 2.6% | Optional |
| **XLSX** | 2,665 | 2.0% | Optional |
| **PPT** | 868 | 0.7% | Optional |
| **ZIP** | 685 | 0.5% | Excluded |
| **PDF** | 290 | 0.2% | Included |
| **TXT** | 248 | 0.2% | Optional |
| **Other** | 1,295 | 1.0% | Excluded |

**Main parsing formats**: DOC and DOCX. The record lists 116,952 converted DOCX files and 98% coverage.

---

## Stages

### Stage 5-1: System Metadata Cleanup

**Target**: macOS system metadata.

#### `__MACOSX/` Directories
- **Count**: 4,874 directories.
- **Files**: 5,045.
- **Size**: 40 MB.
- **Created by**: ZIP compression on a Mac.
- **Contents**: System metadata such as file attributes and resource forks.

**Examples**:
```
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_120b/Docs/R1-2502638/__MACOSX/
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_122b/Docs/R1-2507896/__MACOSX/
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_116b/Docs/R1-2403393/__MACOSX/
```

#### `.DS_Store` Files
- **Count**: 13 files.
- **Size**: 52 KB, 4 KB each.
- **Created by**: The Finder's directory metadata.
- **Contents**: Folder view settings, icon positions, and similar information.

**Examples**:
```
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_120b/Docs/R1-2502638/R1-2502638/.DS_Store
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_122b/Docs/R1-2507896/R1-2507896/.DS_Store
```

#### Commands Used for the Original Cleanup
```bash
# Remove extracted __MACOSX directories in the recorded cleanup scope
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type d -name "__MACOSX" -exec rm -rf {} +

# Remove .DS_Store files from the same derived scope
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type f -name ".DS_Store" -delete
```

**Why**: The parsers do not use these system metadata files.
**Risk**: The original cleanup classified this as zero risk for its selected inputs.
**Savings**: 40 MB

---

### Stage 5-2: Meeting Reports Cleanup

**Target**: Draft versions under `Report/Archive/`.

#### Background

The `Report/` directory structure for each meeting in this example:
```
TSGR1_XXX/
└── Report/
    ├── Final_Minutes_report_RAN1#XXX_v100/    ← Final version
    └── Archive/                             ← Draft versions
        ├── Draft_Minutes_v010/
        ├── Draft_Minutes_v020/
        └── Draft_Minutes_v030/
```

**How that run selected text for parsing**:
- Parse the final version.
- Keep older drafts in `Archive` out of that run’s parsing set.
- Use Draft v030 if there is no final version.

For a current cleanup, compare the original files and their references to decide whether a draft contains unique information or has historical value.

#### 6-Category Analysis

| Category | Meetings | Description | Action in that plan | Risk |
|----------|---------|------|--------|------|
| **A** | 43 | Final present, with only older drafts in Archive | Remove Archive | LOW |
| **B** | 8 | v030 present in Archive | Review first | MED |
| **C** | 3 | Final versions in Archive | Review manually | HIGH |
| **D** | 3 | Draft v030 is current, no Final present | Remove only Archive | LOW |
| **E** | 1 | Nonstandard name (R1_*) | Investigate | MED |
| **F** | 1 | No Report folder | No action | ZERO |

**Historical summary total**: 60 meetings. The rows above add up to 59.

#### Category Details

**Category A (43 meetings)** — marked for direct removal in that run.
```
TSGR1_XXX/Report/
├── Final_Minutes_report_RAN1#XXX_v100/   ← Parser input
└── Archive/
    ├── Draft_Minutes_v010/             ← Removed in that run
    └── Draft_Minutes_v020/             ← Removed in that run
```
- **Savings**: ~50 MB
- **Risk**: Low because the final version was retained.

**Category B (8 meetings)** — review before choosing.
```
Archive/
└── Draft_Minutes_v030/   ← v030 appears only in Archive
```
- **Issue**: The latest draft was in Archive.
- **Action**: Compare it with the final version before choosing.
- **Savings**: ~40 MB

**Category C (3 meetings)** — manual review.
```
Archive/
├── Final_Minutes_report_RAN1#XXX_v100/
└── Final_Minutes_report_RAN1#XXX_v110/
```
- **Issue**: The Archive directory contains final versions.
- **Action**: Compare versions and identify the latest one.
- **Savings**: ~10 MB

**Category D (3 meetings)** — remove only Archive in that run.
```
TSGR1_XXX/Report/
└── Draft_Minutes_v030/   ← The only version, with no Final present
```
- **Action**: Keep Draft v030 and remove Archive.
- **Savings**: ~20 MB

**Category E (1 meeting)** — investigate.
- Nonstandard naming uses the `R1_*` pattern.
- Inspect the files and directory structure before choosing what to do.

**Category F (1 meeting)** — no action.
- No Report directory.

#### Execution Strategy

**Round 1: Safe Cleanup** (Category A + D)
- **Target**: 46 meetings
- **Savings**: 70 MB
- **Risk**: LOW
- **Time**: ~2 minutes

**Round 2: Conditional Cleanup** (Category B)
- **Target**: 8 meetings
- **Savings**: 40 MB
- **Risk**: MEDIUM
- **Requires**: Manual review

**Round 3: Manual Cleanup** (Category C + E)
- **Target**: 4 meetings
- **Savings**: 10-20 MB
- **Risk**: HIGH
- **Requires**: Version comparison

**Conservative Total**: 70 MB (Round 1 only)
**Aggressive Total**: 100 MB (Round 1+2+3)

---

### Stage 5-3: Duplicate/Temp Cleanup

**Target**: Temporary files and empty directories.

#### Temp Files
- **`*.tmp` files**: Four.
- **Backup files** (`~`, `.bak`): None.
- **Action in that run**: Remove them.

```bash
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type f -name "*.tmp" -delete
```

**Why**: The identified files were incomplete extraction by-products.
**Risk**: LOW
**Savings**: <1 MB

#### Empty Directories
- **Count**: 87 directories.
- **Cause**: The ZIPs contained empty directory entries.
- **Action in that run**: Remove them. The structure did not need to be retained.

```bash
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type d -empty -delete
```

**Why**: The parsers did not need these directories but would still have to visit them.
**Risk**: LOW
**Savings**: 0 MB, apart from filesystem metadata.

---

### Stage 5-4: TIMEOUT Files Documentation

**Target**: DOC files that did not convert in Step-6.

**Status**: ✅ COMPLETE (Documentation only)

#### Background

The first DOC-to-DOCX conversion in Step-6 reached the 120-second LibreOffice timeout for 13 files. The list below records the files excluded at that point. See the [Step-6 resolution history](step6_data-transformation.md#doc--docx-conversion) for later retries and manual conversions.

#### Files That Reached the Timeout (13)

**TSGR1_91 (six files)** — October 2017:
```
1. R1-1721060/R1-1721060-draft CR36213 EPDCCH SSC10.doc (0.3 MB)
2. R1-1721329/R1-1721329 36213-e40_s06-s09_stti_fa2.doc (9.8 MB)
3. R1-1721341/R1-1721341 38211-130 (with change marks).doc (4.2 MB)
4. R1-1721099/R1-1721099.doc (9.3 MB)
5. R1-1721064/R1-1721064-draft CR36213 EPDCCH SSC10.doc (0.3 MB)
6. R1-1721071/36213-e40_s06-s09_FECOMP_f2.doc (9.3 MB)
```

**TSGR1_92 (seven files)** — February 2018:
```
7. R1-1801691/R1-1801691-draft CR36213-symPUSCH-UpPts-r14 PHICH Assignment.doc (0.3 MB)
8. R1-1801692/R1-1801692-draft CR36211-symPUSCH-UpPts-r14 PHICH Assignment.doc (0.3 MB)
9. R1-1803543/R1-1803543 CR 38.211 after RAN1_92.doc (4.8 MB)
10. R1-1802986/R1-1802986.doc (9.6 MB)
11. R1-1803185/R1-1803185.doc (9.6 MB)
12. R1-1803186/R1-1803186.doc (9.6 MB)
13. R1-1803179/R1-1803179.doc (9.6 MB)
```

**Location**: `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_{91,92}/Docs/`

#### Counts and File Sizes

| Metric | Value |
|------|-----|
| **Total files** | 13 |
| **Total size** | 76.9 MB |
| **Average size** | 5.9 MB |
| **Meetings** | TSGR1_91 (6 files), TSGR1_92 (7 files) |
| **Period** | 2017–2018, from LTE Rel-14 to NR Rel-15 |

#### File Type Breakdown

| Type | Count | Description |
|------|------|------|
| **LTE Specs (36.211/36.213)** | 6 | LTE spec draft (sTTI, FE-COMP, EPDCCH) |
| **NR Specs (38.211)** | 2 | Early NR versions (v13.0, with change marks) |
| **Large TDocs** | 5 | Large contributions of 9 MB or more |

#### Original Explanations for Timeouts

1. **Detailed change tracking**: Files marked “with change marks” contained a revision history that made their structure more complex.
2. **Full specification sections**: The documents included Sections 6–9 and contained substantial text.
3. **Legacy DOC format**: The 2017–2018 files had an older internal structure.
4. **LibreOffice timeout**: The combination of file size and structure was reported to exceed the 120-second limit.

#### Action

**Excluded from the planned full-text parsing in that run**:
- With no DOCX output after the failed conversion, the parser skipped those files automatically.
- No separate exclusion script was needed.
- There was no converted copy in `derived/` at that point.

#### Excluded Files and Retry Record

| Item | Historical record |
|------|-----|
| Conversion failures | 13 / 106,049 files (0.01%) |
| Affected files | The 13 DOC files in the timeout list above |
| Parsing status | Excluded because there were no DOCX copies in `derived/` |
| Retry procedure | TIMEOUT retry in the [Step-6 conversion guide](step6_data-transformation.md) |
| Retry log | `logs/tsg/RAN/formal/RAN1/phase-0/transform/meetings/docs/timeout_retry_report.json` |

The initial notes described data loss as negligible, reported no parsing impact, and anticipated no issue preparing for Step-7. What this page directly records is the exclusion of the 13 files. The historical assessment cited the 2017–2018 LTE/NR transition, the possible availability of other versions, the 0.01% failure rate, and automatic exclusion. Verify other versions and downstream parsing impact separately from the exclusion status above.

**Why**: Record each document that did not convert within the time limit and the affected scope.
**Risk**: This documentation step made no file changes.
**Savings**: 0 MB. It only recorded outcomes.

---

## Historical Cleanup Results

### Cleanup Summary

| Cleanup Type | Target | Savings | Risk | Priority |
|--------------|--------|---------|------|----------|
| **__MACOSX** | 4,874 dirs | 40 MB | ZERO | 1 |
| **.DS_Store** | 13 files | 52 KB | ZERO | 1 |
| **Report Archives (A+D)** | 46 meetings | 70 MB | LOW | 2 |
| **Report Archives (B)** | 8 meetings | 40 MB | MED | 3 |
| **Report Archives (C+E)** | 4 meetings | 10-20 MB | HIGH | 4 |
| **Temp files** | 4 files | <1 MB | LOW | 2 |
| **Empty dirs** | 87 dirs | 0 MB | LOW | 2 |
| **Total** | **~5,000+** | **156 MB** | **LOW** | - |

### Before/After Comparison

| Metric | Before | After (Conservative) | After (Aggressive) |
|--------|--------|---------------------|-------------------|
| **Files** | 126,028 | 121,000 (-4.0%) | 121,000 (-4.0%) |
| **Size** | 42.00 GB | 41.89 GB (-0.26%) | 41.86 GB (-0.33%) |
| **Cleanup Focus** | - | Metadata + Safe | Metadata + All Reports |

**Note**: The original report focused on clearer parsing inputs and expected time savings as well as disk space.

---

## Output Structure

### After Cleanup

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN1/derived/
│   ├── TSGR1_100_e/
│   │   ├── Docs/
│   │   │   ├── <TDoc number>/
│   │   │   │   └── <contribution file>
│   │   │   └── ...
│   │   └── Report/
│   │       └── Final_Minutes_report_RAN1#100_v100/   ← Only Final
│   │           └── R1-2003234.doc
│   └── ...
├── change-requests/RAN1/derived/
│   ├── Rel-17/TSG/
│   │   ├── RP-212966/
│   │   │   ├── 38211_CR0080_(Rel-17)_R1-2112919.docx
│   │   │   └── ...
│   │   └── ...
│   └── ...
└── TS/RAN1/derived/
    ├── 38.211/
    │   └── 38211-j30.docx
    └── ...
```

**Clean**: No `__MACOSX/`, no `.DS_Store`, no Archive drafts

---

## Scripts

The original cleanup selected 30 meetings, 26 in Category A and four in Category D. The Execution Results section identifies the missed `-e` suffixes separately. For new runs, select targets after checking the originals, converted copies, and references used by subsequent parsers.

**Actual Execution Results**:
- Total meetings processed: 30 (Category A+D)
- Archives found: 29
- Successfully cleaned: 29
- Total savings: 83.82 MB
- Status: ✅ COMPLETE

---

## Performance Notes

### Execution Time

| Operation | Time | I/O |
|-----------|------|-----|
| System metadata cleanup | <1 min | Low |
| Temp files cleanup | <30 sec | Low |
| Report archives (Stage 0) | ~2 min | Medium |
| Verification | <1 min | Low |
| **Total (Conservative)** | **~5 min** | **Low-Med** |

### Best Practices

For a current cleanup, first identify how the parsers use each file. Preserve originals under `source`. When rebuilding `derived` files, follow [Step-4](step4_extraction.md), including the rule for nonempty destinations and the exclusion of `Report/Archive/`. Compare each run with its own inputs and outputs.

---

## Additional Considerations

### Large Files (>100 MB)

**Historical count**: Nine files totaling 1.3 GB.

| File | Size | Type | Recorded handling |
|------|------|------|----------|
| R1-2504836.mp4 | 276 MB | Tribute video | Consider archiving |
| R1-2410334-FR3ChannelModeling.docx | 196 MB | Technical document | Include for parsing |
| R1-2504835.mp4 | 181 MB | Tribute video | Consider archiving |
| R1-2501549.doc | 173 MB | Technical document | Include for parsing |
| R1-2504837.mp4 | 133 MB | Tribute video | Consider archiving |
| R1-2308543.doc | 112 MB | Technical document | Include for parsing |
| R1-2311401.doc | 119 MB | Technical document | Include for parsing |
| R1-2409234.pptx | 111 MB | BD congratulation | Optional parsing |
| R1-2400540.doc | 105 MB | Technical document | Include for parsing |

**Tribute Videos** (590 MB):
- Three MP4 files.
- Videos that commemorate the meeting.
- **Original recommendation**: Move them to a separate directory or archive them.

```bash
# Optional: Move tribute videos
mkdir -p data/corpus/tsg/RAN/formal/meetings/RAN1/derived/_archives/tribute-videos
mv data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_121/Docs/R1-250483*/*.mp4 \
   data/corpus/tsg/RAN/formal/meetings/RAN1/derived/_archives/tribute-videos/
```

**Savings**: 590 MB (if archived)

### ZIP Files in Extracted Data

**Historical count**: 685 ZIP files.

**Why they were there**:
1. Some TDocs were submitted as ZIPs, and the ZIP copies were preserved.
2. Some of the input ZIPs contained inner ZIP files.

**Current behavior**:
- Step-4 unpacks each inner ZIP into its own namesake folder. The ZIP remains beside that folder and is not parsed.
- The extractor checks for inner ZIPs even if the outer folder already exists. See Step-4, Stage 4-1.

---

## Troubleshooting

### Extract Again from the Original Archives

Re-create the files from the originals retained in `source`. The current Step-4 extractor skips nonempty output folders and excludes `Report/Archive/`. Identify the matching relative path and original ZIP before rerunning it. The command below shows the normal entry point.

```bash
# Repeat --meeting to select specific meetings. With no --meeting option, the extractor selects all meetings.
python3 scripts/tsg/RAN/formal/RAN1/phase-0/extract/extract_meetings.py --workers 8
```

### Select Cleanup Targets

For system metadata and temporary files, verify what each file does and whether another step references it. Before changing meeting report files, check which final version exists. If there is no final version, retain the highest draft. If Archive contains final versions or unique material, check the originals and the parser’s selection rules. Use the current run’s failure list and compare its input and output paths if an error occurs.

---

## Next Steps

### Historical Full-Text Parsing Plan

This plan dates from the first cleanup. The introduction to this page explains which inputs the current phases use.

**Input**: Cleaned `derived` files (156 MB saved in that cleanup record).

**Tasks**:
1. **Parse DOC and DOCX**
   - 116,952 DOCX + 4,174 PPTX (transformed)
   - Extract metadata such as title, author, and TDoc number.
   - Extract and structure the text.

2. **Parse PDF** (optional)
   - 290 files
   - Use OCR when needed.

3. **Database loading**
   - Structured data → SQL/NoSQL
   - Load embeddings into a vector database.

**Cleanup scope**: Removing system metadata and duplicates reduces the set of files for later parsing.

The original plan estimated a 3–5% reduction in parsing time, lower memory use, and better parsing quality. The original notes provide no linked benchmark or comparison environment for these estimates.

---

## References

### Related Documentation
- **Phase-0 Overview**: [README.md](README.md)
- **Step-4 Extraction**: [step4_extraction.md](step4_extraction.md)

### Project Status
- **Project Guide**: [CLAUDE.md](../../../../../reference/CLAUDE.md)

### External Resources
- 3GPP FTP Server: `ftp://ftp.3gpp.org/`
- 3GPP Portal: `https://www.3gpp.org/ftp/`

---

---

## Historical Execution Results

### Original Status: Complete

**Execution Date**: 2025-10-31
**Total Time**: ~10 minutes
**Total Savings**: 156 MB

---

### Stage-by-Stage Execution

#### Stage 0: Archive Cleanup (Category A + D)

**Target**: 29 meetings
**Action**: Delete Archive folders containing only old Draft versions

**Results**:
- Successfully cleaned: 29 meetings
- Savings: 83.82 MB
- Risk: ZERO
- Status: ✅ COMPLETE

**Affected Meetings**:
- Category A (25): TSGR1_100b_e ~ 122 (Final + Archive with drafts)
- Category D (4): TSGR1_109-e, 114, 117, 119 (Draft v030 + Archive)

**Verification**: All Archive folders removed, Final versions preserved

---

#### Stage 1: Archive Cleanup (Category C)

**Target**: 3 meetings
**Action**: Delete Archive folders

**Results**:
- Successfully cleaned: 3 meetings
- Savings: 11.30 MB
- Risk: LOW
- Status: ✅ COMPLETE

**Affected Meetings**:
- TSGR1_100_e (Archive deleted)
- TSGR1_106-e (Archive deleted)
- TSGR1_108_e (Archive deleted)

---

#### Stage 2 (Planned): Draft Version Cleanup

**Original Target**: 4 meetings (TSGR1_84, 96, 98, 98b)
**Actual Status**: Already clean (only Final_v200 present)

**Results**:
- Cleanup not needed: 4 meetings already had Final_v200 only
- Additional cleanup: 0 MB
- Status: ✅ VERIFIED

---

#### Additional Cleanup: Bug Fixes and Category B

**Priority 1: Stage 0 Bug Fix**
- Target: 2 meetings (TSGR1_110b-e, 112b-e)
- Issue: Script name mismatch (missing `-e` suffix)
- Action: Manual Archive deletion
- Savings: 4.40 MB
- Status: ✅ COMPLETE

**Priority 2: TSGR1_122b Consolidation**
- Target: 1 meeting
- Action: Delete Archive + duplicate PartList file
- Savings: 0.45 MB
- Status: ✅ COMPLETE

**Priority 3: Final Archive Cleanup**
- Target: 2 meetings (TSGR1_106b-e, 107b-e)
- Risk Analysis: ZERO (Archive contains only older drafts)
- Action: Archive deletion
- Savings: 4.90 MB
- Status: ✅ COMPLETE

**Priority 4: Stage 2 Draft Cleanup**
- Target: 2 meetings (TSGR1_116, 118)
- Action: Delete Draft versions (Final v100 present)
- Savings: 1.10 MB
- Status: ✅ COMPLETE

---

#### Category B: Final + Draft Cleanup

**Target**: 20 meetings (TSGR1_84b ~ 99)
**Issue**: Final_Minutes present but Draft_Minutes folders remained
**Action**: Delete all Draft folders, keep Final_v100

**Results**:
- Successfully cleaned: 20 meetings
- Draft folders removed: 43 folders
- Savings: 50.10 MB
- Risk: ZERO
- Status: ✅ COMPLETE

**Affected Meetings**:
TSGR1_84b, 85, 86, 86b, 87, 88, 88b, 89, 90, 90b, 91, 92, 92b, 93, 94, 94b, 95, 96b, 97, 99

---

### Final Statistics

#### Cleanup Summary

| Stage | Meetings | Savings | Status |
|-------|----------|---------|--------|
| Stage 0 (A+D) | 29 | 83.82 MB | ✅ COMPLETE |
| Stage 1 (C) | 3 | 11.30 MB | ✅ COMPLETE |
| Stage 2 | 0 | 0.00 MB | ✅ VERIFIED |
| Priority 1-4 | 7 | 10.85 MB | ✅ COMPLETE |
| Category B | 20 | 50.10 MB | ✅ COMPLETE |
| **Total** | **60** | **156 MB** | ✅ COMPLETE |

#### Meeting Category Distribution (After Cleanup)

| Category | Count | Percentage | Description |
|----------|-------|------------|-------------|
| **A** (Final only) | 53 | 89.8% | Clean structure, Final_Minutes only |
| **B** (Final+Draft) | 0 | 0% | All cleaned |
| **C** (Draft only) | 4 | 6.8% | No Final issued (TSGR1_109-e, 114, 117, 119) |
| **D** (Non-standard) | 1 | 1.7% | TSGR1_122b (R1_XXXXX format) |
| **E** (No Report) | 1 | 1.7% | TSGR1_100 (Report folder missing) |

#### Data Integrity

- ✅ **Total Meetings**: 60
- ✅ **Minutes Available**: 59 (98.3%)
- ✅ **Clean Structure**: 59 (98.3%)
- ✅ **Archive Folders**: 0 (100% removed)
- ✅ **Duplicate Drafts**: 0 (100% removed)

#### Quality Metrics

**Integrity checks recorded at the time**:
- All Final versions preserved
- Highest Draft versions preserved (when no Final)
- The check verified retention of the final versions and highest drafts that the cleanup plan selected.

**Cleanup results recorded at the time**:
- All Archive folders removed (0 remaining)
- All duplicate Draft versions removed
- Clean single-version structure achieved
- Phase-1 parsing optimized

---

### Known Issues

#### TSGR1_100 - Missing Report Folder

**Original observation**: `TSGR1_100/Report/` was empty.
**Follow-up verification**: The in-person RAN1#100 meeting was canceled and replaced by an electronic meeting. Find its records and minutes under `TSGR1_100_e`. See [meeting identity and supporting original documents](../phase-1/README.md#ran1-data-characteristics).

---

### Performance Analysis

#### Execution Timeline

| Task | Duration | I/O |
|------|----------|-----|
| Stage 0 cleanup | 2 min | Medium |
| Stage 1 cleanup | 1 min | Low |
| Additional cleanup | 2 min | Low |
| Category B cleanup | 3 min | Medium |
| Verification | 2 min | Low |
| **Total** | **~10 min** | **Low-Medium** |

#### Space Efficiency

**Before Cleanup**:
- Total size: 42.00 GB
- Report folders: ~266 MB
- Structure: Mixed (Final + Draft + Archive)

**After Cleanup**:
- Total size: 41.84 GB
- Report folders: ~110 MB (after cleanup)
- Structure: Clean (Final only, or highest Draft)

**Savings**: 156 MB (0.37% of total)

**Benefit**: Clean structure, faster parsing, clear versioning

---

### Verification Results

#### Archive Folder Check

```bash
# Check remaining Archive folders
find data/corpus/tsg/RAN/formal/meetings/RAN1/derived -type d -name "Archive"
# Result: 0 folders found ✅
```

#### Draft Folder Check

```bash
# Check meetings with both Final and Draft
for meeting in data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_*; do
  has_final=$(ls "$meeting/Report" | grep -c "Final" || true)
  has_draft=$(ls "$meeting/Report" | grep -c "Draft" || true)
  if [ $has_final -gt 0 ] && [ $has_draft -gt 0 ]; then
    echo "$meeting"
  fi
done
# Result: 0 meetings found ✅
```

#### Category Distribution

- Category A (Final only): 53 meetings ✅
- Category B (Final+Draft): 0 meetings ✅
- Category C (Draft only): 4 meetings ✅
- Category D (Non-standard): 1 meeting ✅
- Category E (No Report): 1 meeting ⚠️

**Overall**: 98.3% success rate

---

### Lessons Learned

#### What Worked Well

1. **Staged Approach**: Risk-based cleanup prevented data loss
2. **Deep Analysis**: Comprehensive audit revealed hidden issues (Category B)
3. **Version Preservation**: Final versions always preserved, highest Draft when no Final
4. **Verification**: Multiple verification steps ensured data integrity

#### Issues Encountered

1. **Script Name Mismatch**: Stage 0 script missed 2 meetings due to `-e` suffix
   - Fixed: Manual cleanup for TSGR1_110b-e, 112b-e

2. **Category B Discovery**: 20 meetings had unclean structure
   - Fixed: Comprehensive Draft folder cleanup

3. **TSGR1_100 report location**: The initial run reported the in-person meeting folder without a report.
   - The follow-up check found the minutes in the replacement meeting directory, `TSGR1_100_e`.

#### Recommendations for Future

1. **Name Pattern Matching**: Use wildcards for meeting name patterns
2. **Pre-cleanup Audit**: Always run comprehensive analysis first
3. **Incremental Verification**: Check after each phase
4. **Documentation**: Keep detailed logs of all operations

---

### Expected Impact on Later Full-Text Parsing

#### Benefits

**Performance**:
- Faster file scanning (fewer files to check)
- Reduced memory overhead (cleaner directory trees)
- Clear version identification (no duplicate confusion)

**Data Quality**:
- Unambiguous parsing target (Final version or highest Draft)
- No duplicate content processing
- Clean metadata extraction

**Maintenance**:
- Easier debugging (simpler structure)
- Clear data provenance (version history preserved in logs)
- Reproducible results

#### Parsing Strategy

**For each meeting**:
1. Check for Final_Minutes_*_v100 (or v200/v300) → Parse this
2. If no Final, check for Draft_Minutes_*_v030 → Parse this
3. If neither, check the meeting identity and replacement electronic-meeting directory before recording availability

**Expected Parsing Rate**:
- Parseable meetings: 59/60 (98.3%)
- Target documents: ~121,000 DOC/DOCX files
- The original plan retained the selected final versions and highest drafts as inputs for later parsing.

---

## Historical Summary

**Step-5 status in that run**: Complete.

**Achievements**:
- ✅ 60 meetings processed
- ✅ 156 MB storage saved (cleanup Reports + metadata + temp)
- ✅ 0 Archive folders remaining
- ✅ 0 duplicate Draft versions
- ✅ 0 __MACOSX folders (4,875 removed)
- ✅ 0 .DS_Store files (13 removed)
- ✅ 0 .tmp files (18 removed)
- ✅ 0 unnecessary empty directories (27 removed)
- ✅ 98.3% clean structure rate
- ✅ 98.3% data availability

**Cleanup Breakdown**:
- **Stage 5-1**: System Metadata (40 MB, 4,888 items)
- **Stage 5-2**: Meeting Reports (156 MB)
- **Stage 5-3**: Temporary Files + Empty Dirs (1 MB, 45 items)

**Meeting Document Inputs for Later Full-Text Parsing**:
- Input: `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/`
- Quality: Clean, single-version structure
- Availability: 59/60 meetings (98.3%)
- Status: ✅ READY

**Next**: [Step-6: Data Transformation](step6_data-transformation.md)

---

**Document Version**: 2.1
**Status**: ✅ COMPLETE (All Stages Executed)
