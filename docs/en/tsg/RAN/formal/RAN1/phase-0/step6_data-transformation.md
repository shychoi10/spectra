# Phase-0 Step-6: Data Transformation for Parsing

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-0/step6_data-transformation.md)

## Overview

**Historical status**: Stages 6-1 through 6-4 were completed in this record.
**Goal**: Transform documents into unified, parsing-ready format

> **Current script after the April 2026 refactor**. This page records runs from November 2025 through February 2026. The current script, `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py`, processes DOC and DOCX files in the meeting and CR `derived` directories. The TS, PPT, and PPTX conversion and macOS metadata cleanup sections describe past runs. Paths such as `transform/meetings/docs/`, `transform/meetings/copy/`, `transform/TS/`, `transform/change-requests/`, and `cleanup_macosx_metadata.py` describe the former layout. Check the current implementation before reproducing a run involving one of those paths or formats.

**Purpose of the original plan**. The plan prepared files under `derived` for full-text parsing in four ways.
1. Converting legacy formats to modern equivalents (DOC→DOCX, PPT→PPTX)
2. Validating parsing schema against real data
3. Establishing multi-format parsing strategies (PPTX/XLSX handling)
4. Cleaning macOS metadata from transformed data

**Workflow**:
```
Cleaned derived files → Converted formats in the same directory → Inputs for the original parsing plan
```

“Step-7 (Document Parsing)” was the name in the original plan. The current Phase-0 Step-7 is [TR collection](step7_tr-download.md). Phase-1 builds graph metadata from TDoc List spreadsheets. See the documentation for each later phase to locate its current full-text inputs.

**Outputs from the recorded run** under `data/corpus/tsg/RAN/formal/`:
- `meetings/RAN1/derived/` (31 GB, 116,952 DOCX + 4,174 PPTX)
- `TS/RAN1/derived/` (12 MB, 8 DOCX)
- `change-requests/RAN1/derived/` (199 MB, 3,258 DOCX)

---

## Historical Progress for Phase-0 Step-6

### ✅ Stage 6-1: Transform (Complete)
- **Goal**: Convert all files to unified format (DOC→DOCX, PPT→PPTX) for parsing
- **Status**: ✅ Complete (All 3 data types: Meetings, Specs, CRs)
- **Decision**: Full conversion required (direct DOC/PPT parsing not viable)
- **Research**: Investigated python-based direct parsing libraries
  - **DOC**: `antiword` (abandoned 2005), `textract` (breaks tables, no formatting)
  - **PPT**: `oletools` (malware analysis only), `python-pptx` (PPTX only)
  - **Conclusion**: LibreOffice `soffice --headless` conversion is necessary

**Transform Summary**:

| Data Type | Input Size | Output Size | DOC Files | Success Rate |
|-----------|-----------|-------------|-----------|--------------|
| Meetings | 42 GB | 31 GB | 23,305 (18.3%) | 99.99% |
| Specs | 271 KB | 12 MB | 1 (12.5%) | 100% |
| CRs | 238 MB | 199 MB | ~514 | 100% |
| **Total** | **~42 GB** | **~31 GB** | **~23,820** | **99.99%** |

**Performance**:
- Meetings: 70 minutes (DOC 58m + PPT 12.7m)
- Specs: <2 minutes (1 DOC file)
- CRs: 3.9 minutes (514 DOC files, parallel)
- **Total**: ~76 minutes

**Current script**. One entry point covers both the meeting and CR directories.
- `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` accepts `--target {all,change-requests,meetings}`.

> Each conversion sets `-env:UserInstallation=` to an independent temporary LibreOffice profile. Without it, concurrent `soffice` processes share the default profile. In one CR run with three workers and a shared profile, 12 files returned nonzero without stderr and were reported as `Unknown error`. Two of those completed in under a second each when rerun individually with separate profiles.

- The five WG converters process only their meeting and CR directories. The `scripts/common/data-integrity/check_doc_conversion_debt.py` gate checks unconverted `.doc` inputs throughout `data/corpus`, including TS and TR directories that these converters do not process.
- The April 2026 refactor consolidated the former `transform/{meetings/{docs,ppt,copy},TS,change-requests}/` layout.

**Runtime logs**. Git ignores these files.
- Consolidated output: `logs/tsg/RAN/formal/RAN1/phase-0/transform/transform_stats.json`.

**File Format Distribution** (127,384 total files):
- DOCX: 96,891 (75.9%) - Native format, no conversion needed
- DOC: 23,305 (18.3%) - Requires conversion ⚠️
- PPTX: 3,347 (2.6%) - Way Forward docs, metadata extraction only
- XLSX: 2,569 (2.0%) - Simulation data, conditional parsing
- PPT: 868 (0.7%) - Requires conversion ⚠️

**Why the original build converted these formats**:
1. **DOC**: Convert OLE2 documents into inputs that the existing DOCX parser can read.
2. **PPT**: Convert binary PPT into PPTX for the tools used in that analysis.
3. **Common parser formats**: Standardize the input formats for the target documents.
4. **Quality checks**: Compare original files and conversions to check that the text and structure are preserved.

#### Transform Results: Specifications

**Status**: ✅ Complete (1 DOC → DOCX)

**Directory**: `data/corpus/tsg/RAN/formal/TS/RAN1/derived/`. The recorded conversion read and wrote within the same directory.
**Before**: Eight files, including one 271 KB DOC. **After**: Eight DOCX files, 12 MB.

**File Format Distribution**:
- DOCX: 7 (87.5%) - Already modern format
- DOC: 1 (12.5%) - **38201-j00.doc** (271 KB, Physical Layer General Description)

**Conversion Results**:
- **Total files**: 8
- **DOCX files that needed no conversion**: Seven.
- **DOC converted**: 1 (38201-j00.doc → 38201-j00.docx, 138 KB)
- **Errors**: 0
- **Timeout**: 1 (60s, but conversion succeeded - LibreOffice process hang)
- **Success rate**: 100%

**Performance**:
- Processing time: <2 minutes
- Manual recovery: 1 file (copied from /tmp after timeout)

**Historical scope**: Conversion from TS DOC to DOCX under the former `transform/TS/` directory. The current `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` targets meetings and CRs.
**Log**: `logs/tsg/RAN/formal/RAN1/phase-0/transform/transform_stats.json` for the current script.

**Version identifiers**. The DOC input was `38201-j00.doc`. The current release download metadata maps j00 to 19.0.0 (Rel-19) and f00 to 15.0.0 (Rel-15). The other seven TS inputs were DOCX versions available at the time, including j30 and j20.

#### Transform Results: Change Requests

**Status**: ✅ Complete (514 DOC → DOCX, 19.6%)

**Directory**: `data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/`. Inputs and converted outputs share this directory.
**Before**: 2,622 files, 238 MB. **After**: 3,258 DOCX files, 199 MB, counting additional conversions.

**File Format Distribution** (2,622 total files):
- DOCX: 2,108 (80.4%) - Already modern format
- DOC: 514 (19.6%) - Requires conversion ⚠️
- PPT/PPTX: 0 (0%) - No presentations in CRs

**Distribution by Release**:
| Release | DOC | DOCX | Total | DOC % |
|---------|-----|------|-------|-------|
| Rel-15  | 34  | 129  | 163   | 20.9% |
| Rel-16  | 148 | 643  | 791   | 18.7% |
| Rel-17  | 191 | 763  | 954   | 20.0% |
| Rel-18  | 122 | 506  | 628   | 19.4% |
| Rel-19  | 19  | 67   | 86    | 22.1% |
| **Total** | **514** | **2,108** | **2,622** | **19.6%** |

**Conversion Results**:
- **Total files**: 2,629 (7 files discrepancy due to file discovery)
- **DOCX files that needed no conversion**: 2,115.
- **DOC converted**: 194 (actual conversions, 320 were already DOCX with .doc extension)
- **Already converted**: 0 (fresh run)
- **Errors**: 320 (all dconf warnings, conversion succeeded)
- **Timeouts**: 0
- **Success rate**: 100% (0 DOC files remaining)

**Performance**:
- Processing time: **3.9 minutes**
- Average rate: **11.3 files/s**
- Workers: 8 (parallel processing)
- Method: ProcessPoolExecutor with LibreOffice headless

**Script**: `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` after consolidating the former `transform/change-requests/` directory.
**Log**: `logs/tsg/RAN/formal/RAN1/phase-0/transform/transform_stats.json`, generated by the current script.

**Known Issue**: 320 "errors" reported (dconf-CRITICAL warnings) but all files converted successfully. These are LibreOffice configuration directory permission warnings that don't affect conversion.

**Corrected missing conversions**. The original run missed 11 `.doc` files.
- **Cause**: The run did not check that each LibreOffice input had its own output.
- **Effect**: Phase-4 missed 11 CR instances, including R1-1803551.
- **Initial correction**: Converted those 11 DOC files again and placed copies of the DOCX files under `ontology/input/tsg/RAN/formal/CR/RAN1/`.
- **Follow-up**: Later conversions did not reach the copy tree. Phase-4 and Phase-8 then missed CRs distributed only as `.doc` because they read the copy tree only. Current CR parsers instead use `scripts/tsg/RAN/formal/common/cr_inputs.py` to read `change-requests/RAN1/derived`.
- **Lesson**: Check for DOC inputs without a corresponding converted output.

**Post-conversion verification**:
After conversion, perform these checks.
1. Inspect the `derived` output for DOC sources without their own converted output. The target for eligible inputs is zero. Consult the shared conversion guide below for documented exceptions.
2. Use the corresponding path from the script’s `conversion_target()` function, explained in that guide.
3. Match file extensions case-insensitively, including `.DOC` and `.DOCX`.

See the [shared DOC conversion, verification, and source preservation guide](../../../../build/phase-0/README.md#doc-conversion) for input format detection, verification, and tracking unconverted documents. This page retains RAN1-specific run instructions, measurements, and diagnoses.

**RAN1 diagnostic and recovery history**

An earlier cleanup removed old `X.doc.docx` outputs in three TDoc directories in `TSGR1_91`: `R1-1721071`, `R1-1721329`, and `R1-1721341`.

In the recorded comparison of meetings and CRs, every inspected inner archive had an extracted folder, and its members matched the extracted file sizes.

The RAN1 tracking sheet recorded four CFB files without a `WordDocument` stream, three files with NASCA markers, two with TSD markers, and one conversion timeout. Markers are observations, not root-cause determinations. For how to classify unconverted files and audit outstanding conversions, see the shared guide.

No old converted copies were found alongside the five observed meeting documents with NASCA or TSD markers.


**File format distribution**: In that collection, the DOC share by release ranged from 18.7% to 22.1%. It was 19.6% across CRs and 18.3% in meeting documents.

---

### ✅ Stage 6-4: macOS Metadata Cleanup (Complete)

**Status**: ✅ Complete
**Goal**: Remove macOS system metadata from the `derived` slot before Step-7 parsing

**Background**:
- This cleanup should have been done in Step-5 (Data Cleanup) but was missed
- macOS metadata (`__MACOSX` folders) entered the `derived` slot when the distribution ZIPs were
  extracted there, and the conversion step carried them along
- These files are unnecessary for parsing and should be removed

**Cleanup Results**:

| Item | Count | Size | Status |
|------|-------|------|--------|
| `__MACOSX` folders | 4,840 | 2.51 MB | ✅ Removed |
| `.DS_Store` files | 0 | 0 MB | N/A |
| **Total** | **4,840** | **2.51 MB** | **✅ Complete** |

**Execution Time**: ~2 seconds (instant removal)

**Historical action**: The macOS metadata cleanup used `cleanup_macosx_metadata.py`. The current DOC and DOCX conversion script covers the formats described at the start of this page.
**Historical logs**: `logs/tsg/RAN/formal/RAN1/phase-0/transform/cleanup_macosx_*.log`, ignored by Git. The current DOC and DOCX converter writes `transform_stats.json`.

**Verification**:
```bash
# Before cleanup
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type d -name "__MACOSX" | wc -l
# 4,840

# After cleanup
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type d -name "__MACOSX" | wc -l
# 0
```

**Impact**:
- Parsing input is now 100% clean (no system metadata)
- Slightly improved file system performance (fewer directories)
- Reduced confusion during Step-7 parser development

**Note**: Future transformations should include this cleanup step automatically, or Step-5 should clean the `derived` slot.

---

### ✅ Stage 6-2: Schema Validation (Complete)
The coverage figures and MUST or OPTIONAL labels below reflect a design proposal based on 18 documents. For current input requirements, consult the design and implementation of the relevant phase.
- **Goal**: Validate GPT-proposed structural schema against real data
- **Samples**: 25 diverse TDocs (2016-2025)
- **Success**: 18/25 analyzed (72%, 7 files not found in sample list)
- **Output**: `logs/tsg/RAN/formal/RAN1/phase-0/parsing/meetings/docs/schema_validation_report.json`

**Key Findings**:

| Field | Coverage | Status | Notes |
|-------|----------|--------|-------|
| tdoc_id | 100.0% | **MUST HAVE** | Always present (R1-XXXXXX) |
| location | 100.0% | **MUST HAVE** | Always in header |
| source_company | 94.4% | **MUST HAVE** | Rare missing |
| agenda_item | 88.9% | **SHOULD HAVE** | Usually present |
| title | 88.9% | **SHOULD HAVE** | Usually present |
| document_for | 83.3% | **SHOULD HAVE** | Discussion/Decision |
| proposals | 55.6% | **OPTIONAL** | 10/18 docs have proposals |
| release | 50.0% | **OPTIONAL** | Rel-15~19, not always stated |
| observations | 33.3% | **OPTIONAL** | Less common than proposals |
| agreements | 33.3% | **OPTIONAL** | References to previous meetings |
| meeting | 16.7% | **RARE** | Often inferred from path, not explicit |
| date | 16.7% | **RARE** | Date range format inconsistent |
| work_item | 11.1% | **RARE** | Only 2/18 docs (recent trend) |

**Critical Findings**:
1. ❌ `work_item` field is **RARE (11.1%)**, not MUST HAVE
   - Only present in very recent documents (2024+)
   - GPT schema overestimated this field

2. ❌ `meeting` and `date` fields are **RARE (16.7%)**
   - Often not explicitly written in header
   - Can be inferred from file path and context

3. ✅ `proposals`, `observations`, `agreements` are **OPTIONAL**
   - About half of documents have proposals (55.6%)
   - Observations/Agreements less common (33.3%)

4. ✅ `location` is **MUST HAVE (100%)**
   - Contrary to expectation, always present
   - Format: "City, Country"

**Schema Recommendation**: Revise GPT schema to reflect reality
- Move `work_item`, `meeting`, `date` from MUST to OPTIONAL
- Keep `location` as MUST HAVE
- `proposals`/`observations`/`agreements` correctly marked as OPTIONAL

### ✅ Stage 6-3: Multi-Format Strategy Analysis (Complete)
- **Goal**: Establish parsing strategies for PPTX and XLSX files
- **Status**: Complete (research and strategy defined)
- **Output**: Multi-format parsing strategy documented

**Key Decisions**:
1. **PPTX Strategy**: Metadata-only extraction (99.5% standalone, not paired with DOCX)
2. **XLSX Strategy**: 3-tier classification (simulation/rrc_parameter/admin)
3. **Parsing Approach**: Folder-level parsing (single TDoc → single JSON)

**Details**: See "Multi-Format Parsing Strategy" section below

---

## Architecture

### Directory Structure

```
scripts/tsg/RAN/formal/RAN1/phase-0/
├── meetings/                     # Collect TDoc URLs
│   └── collect_urls.py
├── change-requests/              # Discover, download, and extract CRs
│   ├── 02_generate_download_list.py
│   ├── 03_download_with_aria2c.py
│   ├── 04_verify_downloads.py
│   └── 06_extract_change_requests.py
├── extract/                      # Extract meeting ZIPs. Step-3 extracts TS ZIPs.
│   └── extract_meetings.py
└── transform/                    # Convert DOC to DOCX with one entry point
    └── 01_transform_doc_to_docx.py

data/corpus/tsg/RAN/formal/{TS,change-requests,meetings}/RAN1/
├── source/                       # Original downloaded archives
└── derived/                      # Extracted input to Step-6 and converted files for later parsing

data/corpus/tsg/RAN/formal/TR/RAN1/source/   # Step-7 stores each TR ZIP alongside its extracted files

logs/tsg/RAN/formal/RAN1/phase-0/           # Runtime logs such as transform/transform_stats.json
```

### Why Separate Parsers?

**Different document structures**:
- **Docs (TDocs)**: Technical proposals, short (avg 389 paragraphs), custom styles
- **Report (Minutes)**: Meeting summaries, very long (avg 10,191 paragraphs), TOC, standard styles
- **Change Requests**: Specification change proposals, structured format
- **Specifications**: Technical standards, complex hierarchy, many cross-references

Each type requires different parsing strategies.

### Multi-Format Parsing Strategy

**Overview**: A single TDoc folder can contain multiple file formats (DOCX + XLSX + PPTX). Our strategy is **folder-level parsing** rather than file-level parsing.

#### TDoc Folder Composition Analysis

Based on analysis of ~119,565 TDoc folders:

The folder counts by category below add up to 119,626. The difference from the reported denominator, 119,565, is part of the historical record. Before using this as a current corpus-wide distribution, repeat the comparison with the same input and classification rules.

**Single-Format Folders** (99.0%):
- **DOCX only**: 113,517 folders (94.9%) - Standard technical proposals
- **PPTX only**: 4,123 folders (3.45%) - Way Forward documents
- **XLSX only**: 278 folders (0.23%) - Rare standalone simulation results
- **DOC only**: 628 folders (0.53%) - Legacy documents (pre-2018)

**Multi-Format Folders** (1.0%):
- **DOCX + XLSX**: 1,060 folders (0.89%) - Technical proposal with simulation data
- **DOCX + PPTX**: 20 folders (0.02%) - Extremely rare
- **DOCX + XLSX + PPTX**: 0 folders (0.00%) - Never observed

**Key Finding**: Multi-format TDocs are rare (<1%), and when present, follow clear patterns.

#### PPTX Handling Strategy

**Analysis Results**:
- **PPTX standalone**: 4,123 folders (99.5% of all PPTX)
- **PPTX with DOCX**: 20 folders (0.5%)

**PPTX Document Types**:
1. **Way Forward (WF)**: Meeting consensus summary presentations
   - Created after discussion of multiple DOCX proposals
   - Captures agreed technical decisions
   - NOT a presentation version of a single DOCX
2. **Technical Presentations**: Rare alternative to DOCX format

**Parsing Strategy** (Structural):
```python
# PPTX metadata extraction only (no content parsing)
pptx_metadata = {
    "filename": "R1-XXXXXX.pptx",
    "slide_count": 15,
    "type": "Way Forward",  # Inferred from filename pattern
    "related_tdocs": ["R1-123456", "R1-123457"]  # Extracted from references
}
```

**Rationale**:
- **Goal**: Structural extraction, not semantic analysis
- **PPTX content**: Primarily visual (charts, diagrams), less text
- **Coverage**: 99.5% of PPTX are standalone (no paired DOCX to merge with)
- **Future work**: Semantic parsing can extract PPTX content for visual analysis

**Implementation**: Record PPTX presence in `parsing_info.supplementary_files[]`

#### XLSX Handling Strategy

**Analysis Results**:
- **XLSX with DOCX**: 1,060 folders
- **XLSX standalone**: 278 folders

Of the 1,338 folders across the two categories, 79.2% contained XLSX with DOCX and 20.8% contained XLSX alone. The original figures, 87.9% and 12.1%, do not match these counts and are retained only as historical figures.

**XLSX Document Types** (Classification by filename keywords):

1. **Simulation Results** (Priority: HIGH)
   - Keywords: `simulation`, `evaluation`, `performance`, `result`, `link-level`, `system-level`
   - Content: SNR/BLER tables, throughput data, channel model parameters
   - Examples: `R1-1234567_simulation_results.xlsx`, `R1-1234567_performance_evaluation.xlsx`
   - **Parsing**: Extract full data (all sheets, all tables)

2. **RRC Parameters** (Priority: MEDIUM)
   - Keywords: `rrc`, `parameter`, `config`, `ie`, `information-element`
   - Content: Protocol parameter definitions, configuration tables
   - Examples: `R1-1234567_RRC_parameters.xlsx`, `R1-1234567_config.xlsx`
   - **Parsing**: Extract summary (sheet names, column headers, row count)

3. **Meeting Lists** (Priority: SKIP)
   - Keywords: `tdoc_list`, `attendance`, `participants`, `agenda`
   - Content: Administrative data (TDoc lists, attendee lists)
   - Examples: `R1-1234567_tdoc_list.xlsx`
   - **Parsing**: Skip content, record filename only

**Classification Logic**:
```python
def classify_xlsx(filename: str) -> str:
    """Classify XLSX file type by filename keywords"""
    fn_lower = filename.lower()

    # Priority 1: Simulation results
    sim_keywords = ['simulation', 'evaluation', 'performance', 'result',
                    'link-level', 'system-level', 'lls', 'sls']
    if any(kw in fn_lower for kw in sim_keywords):
        return 'simulation'

    # Priority 2: RRC parameters
    rrc_keywords = ['rrc', 'parameter', 'config', 'ie', 'information-element']
    if any(kw in fn_lower for kw in rrc_keywords):
        return 'rrc_parameter'

    # Priority 3: Meeting lists (skip)
    admin_keywords = ['tdoc_list', 'attendance', 'participant', 'agenda']
    if any(kw in fn_lower for kw in admin_keywords):
        return 'admin'

    # Default: Unknown, extract summary
    return 'unknown'
```

**Parsing Strategy** (Structural):
```python
# Example: XLSX integrated into DOCX parsing result
{
  "tdoc_id": "R1-2500995",
  "title": "...",
  # ... other fields ...
  "supplementary_data": {
    "xlsx_files": [
      {
        "filename": "R1-2500995_simulation_results.xlsx",
        "type": "simulation",
        "sheets": [
          {
            "name": "BLER_vs_SNR",
            "rows": 50,
            "columns": ["SNR (dB)", "BLER", "Throughput (Mbps)"],
            "data": [
              {"SNR": -5, "BLER": 0.5, "Throughput": 10.2},
              # ... (full extraction for simulation type)
            ]
          }
        ]
      },
      {
        "filename": "R1-2500995_RRC_config.xlsx",
        "type": "rrc_parameter",
        "sheets": [
          {
            "name": "PDSCH-Config",
            "rows": 25,
            "columns": ["Parameter", "Value", "Notes"]
            # Summary only (no full data for RRC type)
          }
        ]
      }
    ]
  }
}
```

**Rationale**:
- **Keep the relationship between jointly distributed DOCX and XLSX files**. Inspect which files belong to the same TDoc folder.
- **Tiered extraction**: Balance coverage vs. parsing cost
- **Simulation data is critical**: Performance claims must be verifiable
- **Focus**: Structured data extraction, not semantic analysis

---

---

## Historical Execution Results

### Stage 6-1: Transform Execution

#### DOC → DOCX Conversion

**Configuration**:
- Mode: Sequential with robust timeout (60s per file)
- Resume: File-level (skip already converted)
- LibreOffice: `/usr/bin/soffice --headless --convert-to docx`
- Target: 60 meetings (ALL meetings staged into the `derived` slot by ZIP extraction)

**Performance**:
- Start time: 13:50:50
- End time: 14:48:12
- Duration: 57.4 minutes (3,442 seconds)
- Files processed: 106,049 (DOCX copy + DOC convert)
- Success rate: 100% (no failures)

**Results by Type**:

| Type | Count | Action | Success | Notes |
|------|-------|--------|---------|-------|
| DOCX files | 86,630 | Copied | 100% | Already in modern format |
| DOC files | 19,275 | Converted | 100% | LibreOffice + Manual conversion |
| Skipped (resume) | 103,533 | - | - | Already processed |
| Total | 106,049 | Mixed | 100% | - |

**Resolution History**:
- **Initial TIMEOUT**: 13 DOC files (0.067% of 19,275)
  - 6 files in TSGR1_91, 7 files in TSGR1_92
  - Extremely large LTE spec drafts (36.211/36.213 with Track Changes)
- **Retry Attempts**:
  - 1st retry (adaptive timeout): 4/13 recovered (30.8%) in 6.4 minutes
  - 2nd retry (10min fixed): 2/9 recovered (22.2%) in 31.2 minutes
  - **Total LibreOffice recovery**: 6/13 files (46.2%)
- **Manual conversions in that run**:
  - Six of the seven remaining files were manually converted using Word Online in the historical run. That environment is not a dependency of the current local conversion path.
  - 1 file (R1-1721341) already had clean version from initial run
  - **Final result**: 7/7 TIMEOUT files resolved
- **Root cause**: Track Changes in DOC files (LibreOffice limitation)
- **Final status**: ✅ 100% conversion complete (19,275/19,275 DOC files)

**Script**: The former `transform/meetings/docs/` conversion is now part of `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py`.
**Historical log**: DOC conversion run record. The current converter writes the `transform_stats.json` file described above.

---

#### PPT → PPTX Conversion

**Configuration**:
- Mode: Parallel with ProcessPoolExecutor (8 workers)
- LibreOffice: `/usr/bin/soffice --headless --convert-to pptx`
- Target: 60 meetings

**Performance**:
- Duration: 761.2 seconds (12.7 minutes)
- Files converted: 868 PPT files
- Files skipped: 57 (already converted)
- Success rate: 100%

**Results**:

| Type | Count | Action | Success |
|------|-------|--------|---------|
| PPT files | 868 | Converted | 100% |
| Already PPTX | 57 | Skipped | - |
| **Total** | **925** | **Mixed** | **100%** |

**Known Issues - Case Sensitivity Bug (Fixed)**:
- Initial copy script used `rglob("*.pptx")` (lowercase only)
- 8 files had `.PPTX` (uppercase) extension → not matched on Linux
- **Fix applied**: Manual recovery of 8 files + script pattern updated
- **Impact**: 0 remaining issues after fix

**Historical scope**: PPT-to-PPTX conversion and PPTX copying under paths such as `transform/meetings/copy/`. The current `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` processes DOC and DOCX only.
**Historical log**: PPT conversion run record, separate from the current DOC and DOCX converter’s outputs.

---

#### Final Data Statistics

The extracted and converted files now share the same `derived` directory.
Before the refactor, the extracted and converted files were stored in two separate directory trees. The figures below were measured then.

**Before conversion** (immediately after ZIP extraction):
- Size: 42 GB
- Meetings: 60
- DOC/DOCX: ~120,265 files
- PPT/PPTX: ~4,216 files (was 4,208 before recovery)

**After conversion** (inputs to the original full-text parsing plan):
- Size: 31 GB (26% reduction from cleanup + compression)
- Meetings: 60 (100% coverage)
- DOCX: 116,952 files, recorded after conversion completed (100%).
- PPTX: 4,174 files, recorded after conversion and recovery completed (100%).

**Quality Assurance**:
- Remaining DOC files: **0** (100% converted)
- Remaining PPT files: **0** (100% converted)
- Case sensitivity issues: **0** (fixed)
- Ready for Step-7 parsing: ✅ YES

---

## Timeline

### Stage 6-1: Transform
| Task | Duration | Status | Date |
|------|----------|--------|------|
| DOC→DOCX conversion | 58 minutes | ✅ Complete | 2025-11-07 |
| PPT→PPTX conversion | 12.7 minutes | ✅ Complete | 2025-11-07 |
| Case sensitivity bug fix | 5 minutes | ✅ Complete | 2025-11-07 |
| TIMEOUT 1st retry (adaptive) | 6.4 minutes | ✅ 4/13 recovered | 2025-11-10 |
| TIMEOUT 2nd retry (10min) | 31.2 minutes | ✅ 2/9 recovered | 2025-11-10 |
| Manual conversion (6 files) | 10 minutes | ✅ 6/7 completed | 2025-11-11 |
| **Total** | **~123 minutes** | **✅ 100%** | **2025-11-11** |

### Stage 6-2: Schema Validation
| Task | Duration | Status | Date |
|------|----------|--------|------|
| Validate Schema v2.0 on 25 samples | 1 hour | ✅ Complete | 2025-11-06 |

### Stage 6-3: Multi-Format Strategy
| Task | Duration | Status | Date |
|------|----------|--------|------|
| PPTX/XLSX strategy analysis | 2 hours | ✅ Complete | 2025-11-06 |

### Total Step-6 Timeline
- **Total Duration**: ~4 hours (3.2 hours actual)
- **Current Progress**: All stages complete (100%) ✅
- **Completion Date**: 2025-11-07
- **Next Step**: Step-7 (Document Parsing) ready to begin

---

## Dependencies

### Python Libraries (Transformation)

```bash
# LibreOffice (system dependency)
sudo apt install libreoffice

# Python libraries (for analysis only)
pip3 install python-docx python-pptx openpyxl
```

**Library Usage**:
- `libreoffice`: DOC→DOCX, PPT→PPTX conversion via headless mode
- `python-docx`: Schema validation (DOCX structure analysis)
- `python-pptx`: PPTX metadata analysis
- `openpyxl`: XLSX classification research

### System Tools

- **LibreOffice**: DOC→DOCX, PPT→PPTX conversion
  - Path: `/usr/bin/soffice` ✅ Installed
  - Usage: `soffice --headless --convert-to docx --outdir <dir> <file>`

---

## References

- **Step-4**: [ZIP Extraction](step4_extraction.md)
- **Step-5**: [Data Cleanup](step5_data-cleanup.md)
- **Step-7**: [TR Download & Preparation](step7_tr-download.md)
- **Input Data**: `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/`
- **Output Data**: `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/`

---

**Document Version**: 1.6
**Status**: All stages complete (100%) ✅

**Known Post-Cleanup Items**:
- **18 .tmp files** created during LibreOffice conversion (TIMEOUT files)
  - Location: `corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_{91,92}/Docs/`
  - Cause: LibreOffice lock files from TIMEOUT conversions
  - Resolution: Safely removed (Phase-0 cleanup)
  - Impact: None (0-byte files, no data loss)

---

## Bug Fix History

The paths in the history below use the current directory names. The reorganization brought the two former
extracted and converted trees together under `derived`, which now contains both kinds of inputs.

### 2026-01-13: Missing Report Folders Fix

**Issue**: 10 Report folders missing in the `derived` slot (48/58 instead of 58/58)

**Root Cause Analysis**:

| Cause | Affected Meetings | Files |
|-------|-------------------|-------|
| Missing from TARGET_MEETINGS | 7 meetings | - |
| .docm files not supported | 3 meetings | 43 .docm files |

**Missing Meetings** (7):
- `TSGR1_116b`, `TSGR1_118b`, `TSGR1_120b`, `TSGR1_122b`
- `TSGR1_86`, `TSGR1_88b`, `TSGR1_90`

**.docm Affected Meetings** (3):
- `TSGR1_92b`, `TSGR1_93`, `TSGR1_94`
- These had `.docm` (macro-enabled Word) files only in Report folders
- Script only processed `.doc` and `.docx`, not `.docm`

**About .docm Format**:
- Microsoft Office Open XML format with macros (`.docm`)
- Same internal structure as `.docx` (ZIP + XML)
- Can be parsed identically to `.docx` for content extraction
- Total: 43 `.docm` files in the `derived` slot (3 in Report, 40 in Docs)

**Fix Applied** (`01_transform_doc_to_docx.py`):
1. Added 7 missing meetings to `TARGET_MEETINGS` list
2. Added `.docm` file support (copy without conversion, like `.docx`)

**Results**:
- Report folders: 58/58 (✅ 100%)
- .docm files copied: 43/43 (✅ 100%)
- Script execution: 60.3 seconds (file-level resume processed only new files)
- Total files processed: 115,498 (most skipped due to resume logic)

**Verification**:

Before the reorganization, the check compared extracted and converted trees separately.
With both in the same `derived` directory, this command only checks whether the current counts match the historical expectations.

```bash
# Report folders — historical expectation: 58
ls -d data/corpus/tsg/RAN/formal/meetings/RAN1/derived/*/Report | wc -l

# .docm files — historical expectation: 43
find data/corpus/tsg/RAN/formal/meetings/RAN1/derived -name "*.docm" | wc -l
```

---

## Troubleshooting

### Issue: LibreOffice Profile Contention
- **Symptom**: Eight concurrent workers ran at only 40 conversions per minute.
- **Cause**: Multiple `soffice` processes waited for a lock on the same `~/.config/libreoffice/` profile.
- **Resolution**: Use separate profiles with `-env:UserInstallation=file:///tmp/lo_{WG}_{random}/`.
- **Current behavior**: The converter uses a separate temporary profile for each conversion.

---
