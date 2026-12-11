# Phase-0 Step-6: Data Transformation for Parsing

## Overview

**Status**: ✅ COMPLETE (All stages complete: 6-1, 6-2, 6-3, 6-4)
**Goal**: Transform documents into unified, parsing-ready format

> **현재 스크립트 상태 (2026-04 리팩터 후)**: 본 문서는 2025-11 ~ 2026-02 실행 시점 기록이다. 현행 단일 스크립트 `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py`는 Meetings·CR의 `derived` 슬롯에서 DOC/DOCX를 처리한다. 당시 TS·PPT/PPTX 변환과 macOS 메타데이터 정리는 아래 실행 이력으로 보존한다. 본문의 옛 경로(`transform/meetings/docs/`, `transform/meetings/copy/`, `transform/TS/`, `transform/change-requests/`, `cleanup_macosx_metadata.py` 등)는 당시 구조를 가리키며, 재현할 때는 대상 슬롯·형식을 현행 구현과 대조한다.

**Purpose**: Prepare the `derived` slot for Step-7 (Document Parsing) by:
1. Converting legacy formats to modern equivalents (DOC→DOCX, PPT→PPTX)
2. Validating parsing schema against real data
3. Establishing multi-format parsing strategies (PPTX/XLSX handling)
4. Cleaning macOS metadata from transformed data

**Workflow**:
```
derived (cleaned) → derived (unified formats, 제자리 변환) → Ready for Step-7
```

위 “Step-7 문서 파싱”은 당시 작업 계획의 이름이다. 현재 Phase-0 Step-7은 [TR 수집](step7_tr-download.md)이며, Phase-1은 TDoc List 엑셀의 KG 구축이다. 문서 본문을 읽는 후속 Phase의 입력 경로는 각 Phase 문서를 따른다.

**Output**: Parsing-ready datasets in `data/corpus/tsg/RAN/formal/`:
- `meetings/RAN1/derived/` (31 GB, 116,952 DOCX + 4,174 PPTX)
- `TS/RAN1/derived/` (12 MB, 8 DOCX)
- `change-requests/RAN1/derived/` (199 MB, 3,258 DOCX)

---

## Phase-0 Step-6 Progress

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

**Scripts** (현재 통합 — 단일 스크립트가 Meetings·CRs 두 슬롯을 돈다):
- 단일 스크립트: `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` (`--target {all,change-requests,meetings}`)

> 주의: 변환마다 LibreOffice 사용자 프로필을 임시 폴더에 따로 준다(`-env:UserInstallation=`). 프로필을 주지 않으면 동시에 뜬 soffice 가 기본 프로필 하나를 함께 쓴다. 그렇게 작업자 3개로 CR 슬롯을 돌렸을 때 12건이 stderr 없이 0 이 아닌 값으로 끝났고(로그에는 `Unknown error`), 그 가운데 두 건을 따로 떨어진 프로필로 한 건씩 돌리면 각각 1초 안에 변환됐다.

- TS 슬롯은 이 스크립트가 돌지 않는다. 다섯 WG 변환기가 모두 같은 두 슬롯만 돌며, TS/TR 경로의 미변환 `.doc` 는 게이트 `scripts/common/data-integrity/check_doc_conversion_debt.py` 가 검사한다 — 이 게이트는 `data/corpus` 전체를 검사하므로 변환기가 없는 경로의 미변환 파일도 검사 대상이다.
- 옛 구조 (history): `transform/{meetings/{docs,ppt,copy},TS,change-requests}/` 분리 — 2026-04 리팩터에서 통합

**Logs** (실행 시 생성, .gitignore 대상):
- 통합 출력: `logs/tsg/RAN/formal/RAN1/phase-0/transform/transform_stats.json`

**File Format Distribution** (127,384 total files):
- DOCX: 96,891 (75.9%) - Native format, no conversion needed
- DOC: 23,305 (18.3%) - Requires conversion ⚠️
- PPTX: 3,347 (2.6%) - Way Forward docs, metadata extraction only
- XLSX: 2,569 (2.0%) - Simulation data, conditional parsing
- PPT: 868 (0.7%) - Requires conversion ⚠️

**당시 변환 방식의 선택 근거**:
1. **DOC format**: OLE2 문서를 기존 DOCX 파서의 입력으로 변환
2. **PPT format**: 바이너리 PPT를 당시 분석 도구가 읽는 PPTX로 변환
3. **Parser unification**: 대상 문서의 파싱 입력 형식 통일
4. **Quality assurance**: 변환본의 본문·구조 보존 여부를 입력과 산출물로 대조한다

#### Transform Results: Specifications

**Status**: ✅ Complete (1 DOC → DOCX)

**Slot**: `data/corpus/tsg/RAN/formal/TS/RAN1/derived/` — 읽는 자리와 쓰는 자리가 같은 제자리 변환
**Before**: 8 files (271 KB DOC 1건 포함) · **After**: 8 DOCX, 12 MB

**File Format Distribution**:
- DOCX: 7 (87.5%) - Already modern format
- DOC: 1 (12.5%) - **38201-j00.doc** (271 KB, Physical Layer General Description)

**Conversion Results**:
- **Total files**: 8
- **DOCX 그대로(변환 불필요)**: 7
- **DOC converted**: 1 (38201-j00.doc → 38201-j00.docx, 138 KB)
- **Errors**: 0
- **Timeout**: 1 (60s, but conversion succeeded - LibreOffice process hang)
- **Success rate**: 100%

**Performance**:
- Processing time: <2 minutes
- Manual recovery: 1 file (copied from /tmp after timeout)

**당시 실행 범위**: TS DOC→DOCX 변환(옛 구조 `transform/TS/`). 현행 `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py`의 대상은 Meetings·CR 슬롯이다.
**Logs**: `logs/tsg/RAN/formal/RAN1/phase-0/transform/transform_stats.json` (실행 시 생성)

**판본 구분**: 위 단일 DOC 변환 대상은 `38201-j00.doc`이다. 현재 Release 다운로드 메타데이터에서 j00은 19.0.0(Rel-19), f00은 15.0.0(Rel-15)에 대응한다. 다른 7개 TS는 당시 확보한 DOCX 판(j30/j20 등)이었다.

#### Transform Results: Change Requests

**Status**: ✅ Complete (514 DOC → DOCX, 19.6%)

**Slot**: `data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/` — 제자리 변환
**Before**: 2,622 files, 238 MB · **After**: 3,258 DOCX, 199 MB (추가 보충 변환 포함)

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
- **DOCX 그대로(변환 불필요)**: 2,115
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

**Scripts**: `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` (옛 구조 `transform/change-requests/` 통합 후)
**Logs**: `logs/tsg/RAN/formal/RAN1/phase-0/transform/transform_stats.json` (실행 시 생성)

**Known Issue**: 320 "errors" reported (dconf-CRITICAL warnings) but all files converted successfully. These are LibreOffice configuration directory permission warnings that don't affect conversion.

**Bug Fix**: 11개 .doc 파일 변환 누락 발견 및 수정.
- **원인**: LibreOffice 변환 후 입출력 1:1 대응 검증 부재
- **영향**: Phase-4에서 11개 CR 인스턴스 누락 (R1-1803551 등)
- **수정**: 11개 .doc → .docx 재변환 후 `ontology/input/tsg/RAN/formal/CR/RAN1/` 에 배치
- **후속**: 그 사본 트리에는 이후 변환본이 따라 들어가지 않아, 사본만 읽던 Phase-4 · Phase-8 파서가 `.doc` 로만 배포된 CR 을 다시 잃었다. 지금 CR 파서는 사본을 읽지 않고 이 슬롯(`change-requests/RAN1/derived`)을 `scripts/tsg/RAN/formal/common/cr_inputs.py` 로 읽는다
- **교훈**: 변환 후 반드시 자기 변환물이 없는 `.doc` 이 0건인지 검증 필요

**방지 프로세스 (Post-Conversion Validation)**:
변환 완료 후 반드시 다음 검증을 수행:
1. 처리 산출물 슬롯(`derived`)의 모든 `.doc` 이 자기 변환물을 가지는지 확인 — 변환물 없는 `.doc` 0건
2. 변환물의 이름은 스크립트의 `conversion_target()` 이 정한다 (아래 참조)
3. 대소문자 확장자 (`.DOC`, `.DOCX`) 포함 카운트

변환 검증·원본 형식 판별·미변환 원장 관리는 [DOC→DOCX 공통 검증과 원본 보존](../../../../build/phase-0/README.md#doc-conversion)을 따릅니다. 재현 명령과 이 WG의 당시 측정·고유 진단은 이 문서에 둡니다.

**WG별 진단·복구 기록**

이 WG meetings 에서는 `TSGR1_91` 의 3 곳(`R1-1721071` · `R1-1721329` · `R1-1721341`)에서 옛 `X.doc.docx` 를 지웠다.

당시 이 WG의 meetings · change-requests 대조에서는 안쪽 ZIP 구성원과 풀린 파일의 크기가 어긋나거나 풀린 폴더가 없는 자리가 없었다.

당시 이 WG의 원장 행은 `WordDocument` 표지 없는 CFB 4 · NASCA 표지 3 · TSD 표지 2 · 변환 제한 시간 초과 1이었다. 표지는 관측값이며, 원인 판정은 공통 변환 안내의 미변환 후보·부채 검사 범위에 따른다.

당시 이 WG의 NASCA·TSD 표지 파일 5건(meetings) 곁에는 옛 변환물이 없었다.


**파일 형식 분포**: 위 수집본에서 Release별 DOC 비율은 18.7~22.1%, CR 전체는 19.6%, 회의 자료는 18.3%였다.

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

**당시 작업**: `cleanup_macosx_metadata.py`로 기록된 macOS 메타데이터 정리 이력. 현행 DOC/DOCX 통합기의 처리 범위는 위 현재 스크립트 상태를 참조한다.
**당시 로그 안내**: `logs/tsg/RAN/formal/RAN1/phase-0/transform/cleanup_macosx_*.log` (.gitignore 대상). 현행 DOC/DOCX 통합기의 고정 출력은 `transform_stats.json`이다.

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
아래 비율과 MUST/OPTIONAL 표시는 당시 분석된 18개 문서에 근거한 설계 제안이다. 현행 파서의 필수 입력 계약은 해당 Phase의 설계와 구현을 따른다.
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
├── meetings/                     # TDoc URL 수집
│   └── collect_urls.py
├── change-requests/              # CR 수집·다운로드·추출 파이프라인
│   ├── 02_generate_download_list.py
│   ├── 03_download_with_aria2c.py
│   ├── 04_verify_downloads.py
│   └── 06_extract_change_requests.py
├── extract/                      # 회의 ZIP 추출 (TS 는 Step-3 다운로더가 푼다)
│   └── extract_meetings.py
└── transform/                    # DOC→DOCX 변환 (통합 단일 스크립트)
    └── 01_transform_doc_to_docx.py

data/corpus/tsg/RAN/formal/{TS,change-requests,meetings}/RAN1/
├── source/                       # 다운로드 원본
└── derived/                      # ZIP 추출본 = Step-6 입력, DOC→DOCX 변환본 = Step-7 파싱 입력

data/corpus/tsg/RAN/formal/TR/RAN1/source/   # TR zip 과 푼 파일이 같은 폴더에 있다 (Step-7)

logs/tsg/RAN/formal/RAN1/phase-0/     # 실행 로그 (예: transform/transform_stats.json)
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

아래 분류별 폴더 수를 더하면 119,626개다. 분모 119,565와의 차이는 당시 집계 기록으로 남겨 두며, 이 표를 현재 전수 분포로 사용하려면 같은 입력·분류 조건으로 다시 대조한다.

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

위 두 분류 합 1,338개를 분모로 하면 각각 79.2%와 20.8%다. 초기 문서의 87.9%·12.1%는 이 개수와 산술적으로 일치하지 않아 당시 표기 이력으로 구분한다.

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
- **함께 배포된 DOCX와 XLSX의 관계 보존**: 폴더별로 실제 구성 파일을 대조한다
- **Tiered extraction**: Balance coverage vs. parsing cost
- **Simulation data is critical**: Performance claims must be verifiable
- **Focus**: Structured data extraction, not semantic analysis

---

---

## Execution Results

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
- **Manual Conversion**:
  - 6/7 remaining files manually converted (MS Word online)
  - 1 file (R1-1721341) already had clean version from initial run
  - **Final result**: 7/7 TIMEOUT files resolved
- **Root cause**: Track Changes in DOC files (LibreOffice limitation)
- **Final status**: ✅ 100% conversion complete (19,275/19,275 DOC files)

**Script**: `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` (옛 구조 `transform/meetings/docs/` 통합 후)
**당시 로그**: DOC 변환 실행 기록. 현행 통합기는 위 `transform_stats.json`을 생성한다.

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

**당시 실행 범위**: PPT→PPTX 변환과 PPTX 복사(옛 구조 `transform/meetings/copy/` 등). 현행 `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py`는 DOC/DOCX를 처리한다.
**당시 로그**: PPT 변환 실행 기록. 현행 DOC/DOCX 통합기의 처리 형식과 구분한다.

---

#### Final Data Statistics

두 벌은 지금 같은 `derived` 슬롯 안에 있다. 재편 전에는 추출 트리와 변환 트리가 갈려 있어
이 두 줄이 서로 다른 디렉토리를 가리켰고, 아래 수치는 그때 잰 것이다.

**Before conversion** (ZIP 추출 직후):
- Size: 42 GB
- Meetings: 60
- DOC/DOCX: ~120,265 files
- PPT/PPTX: ~4,216 files (was 4,208 before recovery)

**After conversion** (Step-7 파싱 입력):
- Size: 31 GB (26% reduction from cleanup + compression)
- Meetings: 60 (100% coverage)
- DOCX: 116,952 files (100% conversion, 실측)
- PPTX: 4,174 files (100% conversion + recovery, 실측)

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

- **Step-4**: [ZIP Extraction](./step4_extraction.md)
- **Step-5**: [Data Cleanup](./step5_data-cleanup.md)
- **Step-7**: [TR Download & Preparation](./step7_tr-download.md)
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

아래 기록의 경로는 현행 이름으로 적는다 — 재편으로 트리 이름만 바뀌었고
가리키는 자리는 같다(추출본·변환본 두 트리 → `derived` 슬롯 한 벌).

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

재편 전에는 추출 트리와 변환 트리를 나란히 세어 두 수가 같은지 보았다. 두 트리가 `derived`
한 벌로 합쳐진 뒤로 그 대조는 성립하지 않으므로, 남는 것은 기대값과의 일치뿐이다.

```bash
# Report folders — 기대 58
ls -d data/corpus/tsg/RAN/formal/meetings/RAN1/derived/*/Report | wc -l

# All .docm files copied — 기대 43
find data/corpus/tsg/RAN/formal/meetings/RAN1/derived -name "*.docm" | wc -l
```

---

## Troubleshooting

### Issue: LibreOffice 프로파일 충돌
- **증상**: 8 workers 동시 실행 시 변환 속도 매우 느림 (40/min)
- **원인**: 여러 soffice 프로세스가 ~/.config/libreoffice/ 프로파일 lock을 대기
- **해결**: `-env:UserInstallation=file:///tmp/lo_{WG}_{random}/` 로 프로파일 분리
- **교훈**: LibreOffice 병렬 실행 시 반드시 프로파일 분리 필요

---
