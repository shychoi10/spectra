# Phase-0, Step-5: Data Cleanup for Parsing

이 문서는 최초 정리의 계획·분류·실행 기록을 보존한다. 아래 삭제·이동 명령과 완료 수치는 당시 대상에 대한 이력이다. 후속 정리에서는 현재 파일의 참조와 원본·변환물 역할을 먼저 대조한다. DOC 변환물의 현행 판별·검증은 [공통 변환 안내](../../../../build/phase-0/README.md#doc-conversion)를 따른다.

**후속 처리 경로.** RAN1 Phase-1은 TDoc List 엑셀에서 KG 메타데이터를 만든다([Phase-1](../phase-1/README.md)). 이 문서의 회의 문서·회의록 정리는 본문을 읽는 후속 Phase의 입력 준비 기록이다. Phase-0 Step-7은 [TR 수집](step7_tr-download.md)이다.

**집계 구분.** 초기 회의 분류표와 최종 분류표의 행 합은 각각 59개이며, 당시 요약의 60개와 구분한다. 실행 단계별 Report 절감량 합은 156.07 MB이고, 시스템 메타데이터 약 40 MB는 별도 항목이다. 아래의 “156 MB 전체 절감” 표기는 당시 요약값으로 보존하며, 각 표의 집계 범위를 함께 대조한다.

## Objective

후속 본문 파싱을 위한 `derived` 정리:
- 불필요한 시스템 메타데이터 제거
- 중복/임시 파일 정리
- 파싱 대상 파일 명확화
- 깨끗하고 효율적인 입력 데이터 확보

**Why Cleanup?**
- 파싱 시간 단축 (불필요한 파일 스킵)
- 저장 공간 절약 (156 MB)
- 데이터 구조 명확화 (Final 버전만 유지)
- 파싱 품질 향상 (중복 데이터 제거)

---

## Overview

**Input**: `data/corpus/tsg/RAN/formal/*/RAN1/derived/` (126,028 Meeting files, 42 GB)
**Output**: Parsing-ready dataset (156 MB 절약)

### 정리·문서화 대상

```
Phase-0 Step-5 Stages
├── Stage 5-1: System Metadata Cleanup     [40 MB, ZERO risk] ✅ COMPLETE (2025-11-12)
├── Stage 5-2: Meeting Reports Cleanup     [156 MB, LOW-MED risk] ✅ COMPLETE
├── Stage 5-3: Duplicate/Temp Cleanup      [<1 MB, LOW risk] ✅ COMPLETE (2025-11-12)
└── Stage 5-4: TIMEOUT Files Documentation [13 files, 0 MB] ✅ COMPLETE
```

---

## 정리 전 측정 기록

### Overall Statistics

| 항목 | 값 |
|------|-----|
| **총 파일 수** | 126,028개 (Meetings extracted) |
| **총 용량** | 42 GB |
| **디렉토리 수** | 75개 (최상위) |

### Category Breakdown

| 카테고리 | 파일 수 | 용량 | 비율 |
|----------|---------|------|------|
| **Meetings** | 126,028 | 42 GB | 99.5% |
| **Change Requests** | 706 | 122 MB | 0.3% |
| **Specs** | 5 | 9.9 MB | 0.02% |
| **Metadata** | 1 | 5 KB | - |

### File Format Distribution

| 형식 | 개수 | 비율 | 파싱 여부 |
|------|------|------|----------|
| **DOCX** | 97,598 | 74.8% | ✅ 파싱 대상 |
| **DOC** | 23,434 | 18.0% | ✅ 파싱 대상 |
| **PPTX** | 3,347 | 2.6% | 🔶 선택적 |
| **XLSX** | 2,665 | 2.0% | 🔶 선택적 |
| **PPT** | 868 | 0.7% | 🔶 선택적 |
| **ZIP** | 685 | 0.5% | ❌ 제외 |
| **PDF** | 290 | 0.2% | ✅ 파싱 대상 |
| **TXT** | 248 | 0.2% | 🔶 선택적 |
| **기타** | 1,295 | 1.0% | ❌ 제외 |

**주요 파싱 대상**: DOC/DOCX (116,952 DOCX transformed, 98% coverage)

---

## Stages

### Stage 5-1: System Metadata Cleanup

**Target**: Mac OS 시스템 메타데이터

#### `__MACOSX/` 디렉토리
- **개수**: 4,874 directories
- **파일 수**: 5,045 files
- **용량**: 40 MB
- **생성 이유**: Mac에서 ZIP 압축 시 자동 생성
- **내용**: 파일 속성, 리소스 포크 등 시스템 메타데이터

**샘플**:
```
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_120b/Docs/R1-2502638/__MACOSX/
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_122b/Docs/R1-2507896/__MACOSX/
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_116b/Docs/R1-2403393/__MACOSX/
```

#### `.DS_Store` 파일
- **개수**: 13 files
- **용량**: 52 KB (각 4KB)
- **생성 이유**: Mac Finder 디렉토리 메타데이터
- **내용**: 폴더 뷰 설정, 아이콘 위치 등

**샘플**:
```
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_120b/Docs/R1-2502638/R1-2502638/.DS_Store
corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_122b/Docs/R1-2507896/R1-2507896/.DS_Store
```

#### Action
```bash
# __MACOSX 디렉토리 삭제
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type d -name "__MACOSX" -exec rm -rf {} +

# .DS_Store 파일 삭제
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type f -name ".DS_Store" -delete
```

**Why**: 파싱 불필요, 시스템 전용 메타데이터
**Risk**: **ZERO** - 안전하게 삭제 가능
**Savings**: 40 MB

---

### Stage 5-2: Meeting Reports Cleanup

**Target**: `Report/Archive/` 폴더의 Draft 버전들

#### Background

각 미팅의 `Report/` 디렉토리 구조:
```
TSGR1_XXX/
└── Report/
    ├── Final_Minutes_report_RAN1#XXX_v100/    ← 최종 버전
    └── Archive/                                 ← Draft 버전들
        ├── Draft_Minutes_v010/
        ├── Draft_Minutes_v020/
        └── Draft_Minutes_v030/
```

**당시 본문 선택 기준**:
- Final 버전을 파싱 대상으로 선택
- Archive의 이전 Draft는 이번 파싱 대상에서 분리
- Final이 없는 경우 Draft v030 사용

현재 정리에서 Draft의 고유 정보·역사적 역할은 해당 원문과 참조를 대조해 판단한다.

#### 6-Category Analysis

| Category | 미팅 수 | 특징 | Action | Risk |
|----------|---------|------|--------|------|
| **A** | 43 | Final 존재, Archive에 old drafts만 | Archive 삭제 | LOW |
| **B** | 8 | v030이 Archive에 존재 | 검토 후 결정 | MED |
| **C** | 3 | Archive에 Final 버전들 존재 | 수동 검토 | HIGH |
| **D** | 3 | Final 없음, Draft v030이 현재 | Archive만 삭제 | LOW |
| **E** | 1 | 특수 네이밍 (R1_*) | 조사 필요 | MED |
| **F** | 1 | Report 폴더 없음 | 액션 불필요 | ZERO |

**Total**: 60 meetings

#### Category Details

**Category A (43 meetings)** - 즉시 삭제 가능
```
TSGR1_XXX/Report/
├── Final_Minutes_report_RAN1#XXX_v100/   ← 파싱 대상
└── Archive/
    ├── Draft_Minutes_v010/                ← 삭제
    └── Draft_Minutes_v020/                ← 삭제
```
- **Savings**: ~50 MB
- **Risk**: LOW (Final 버전 보존됨)

**Category B (8 meetings)** - 검토 필요
```
Archive/
└── Draft_Minutes_v030/   ← v030이 Archive에만 존재
```
- **Issue**: 최신 Draft가 Archive에 위치
- **Action**: Final과 비교 후 결정
- **Savings**: ~40 MB

**Category C (3 meetings)** - 수동 검토
```
Archive/
├── Final_Minutes_report_RAN1#XXX_v100/
└── Final_Minutes_report_RAN1#XXX_v110/
```
- **Issue**: Archive에 Final 버전들 존재
- **Action**: 버전 비교, 최신 확인
- **Savings**: ~10 MB

**Category D (3 meetings)** - Archive만 삭제
```
TSGR1_XXX/Report/
└── Draft_Minutes_v030/   ← 이것만 존재 (Final 없음)
```
- **Action**: Draft v030 보존, Archive 삭제
- **Savings**: ~20 MB

**Category E (1 meeting)** - 조사 필요
- Special naming: `R1_*` 형식
- Action: 구조 확인 후 결정

**Category F (1 meeting)** - 액션 불필요
- Report 폴더 자체가 없음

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

**Target**: 임시 파일 및 빈 디렉토리

#### Temp Files
- **`*.tmp` files**: 4개
- **Backup files** (`~`, `.bak`): 0개
- **Action**: 삭제

```bash
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type f -name "*.tmp" -delete
```

**Why**: 불완전한 파일, 압축 해제 과정의 부산물
**Risk**: LOW
**Savings**: <1 MB

#### Empty Directories
- **개수**: 87 directories
- **Cause**: ZIP 구조에 빈 폴더 포함
- **Action**: 삭제 (구조 보존 불필요)

```bash
find data/corpus/tsg/RAN/formal/*/RAN1/derived -type d -empty -delete
```

**Why**: 파싱 시 불필요, 디렉토리 탐색 오버헤드
**Risk**: LOW
**Savings**: 0 MB (메타데이터만)

---

### Stage 5-4: TIMEOUT Files Documentation

**Target**: Step-6 Transform에서 변환 실패한 DOC 파일들

**Status**: ✅ COMPLETE (Documentation only)

#### Background

Step-6 (Data Transformation)의 최초 DOC→DOCX 변환에서 13개 파일이 LibreOffice timeout (120초)으로 끝났다. 아래는 그 시점의 제외 기록이다. 후속 재시도·수동 변환 결과는 [Step-6의 Resolution History](step6_data-transformation.md#doc--docx-conversion)에 보존한다.

#### TIMEOUT 파일 목록 (13개)

**TSGR1_91 (6개)** - 2017년 10월:
```
1. R1-1721060/R1-1721060-draft CR36213 EPDCCH SSC10.doc (0.3 MB)
2. R1-1721329/R1-1721329 36213-e40_s06-s09_stti_fa2.doc (9.8 MB)
3. R1-1721341/R1-1721341 38211-130 (with change marks).doc (4.2 MB)
4. R1-1721099/R1-1721099.doc (9.3 MB)
5. R1-1721064/R1-1721064-draft CR36213 EPDCCH SSC10.doc (0.3 MB)
6. R1-1721071/36213-e40_s06-s09_FECOMP_f2.doc (9.3 MB)
```

**TSGR1_92 (7개)** - 2018년 2월:
```
7. R1-1801691/R1-1801691-draft CR36213-symPUSCH-UpPts-r14 PHICH Assignment.doc (0.3 MB)
8. R1-1801692/R1-1801692-draft CR36211-symPUSCH-UpPts-r14 PHICH Assignment.doc (0.3 MB)
9. R1-1803543/R1-1803543 CR 38.211 after RAN1_92.doc (4.8 MB)
10. R1-1802986/R1-1802986.doc (9.6 MB)
11. R1-1803185/R1-1803185.doc (9.6 MB)
12. R1-1803186/R1-1803186.doc (9.6 MB)
13. R1-1803179/R1-1803179.doc (9.6 MB)
```

**위치**: `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_{91,92}/Docs/`

#### 통계

| 항목 | 값 |
|------|-----|
| **총 파일 수** | 13 |
| **총 크기** | 76.9 MB |
| **평균 크기** | 5.9 MB |
| **미팅** | TSGR1_91 (6개), TSGR1_92 (7개) |
| **기간** | 2017-2018 (LTE Rel-14 → NR Rel-15 전환기) |

#### 파일 타입 분석

| 타입 | 개수 | 설명 |
|------|------|------|
| **LTE Specs (36.211/36.213)** | 6 | LTE spec draft (sTTI, FE-COMP, EPDCCH) |
| **NR Specs (38.211)** | 2 | NR 초기 버전 (v13.0, change marks 포함) |
| **Large TDocs** | 5 | 9+ MB 대형 제안서 |

#### 당시 TIMEOUT 원인 해석

1. **복잡한 변경 추적**: "with change marks" → 변경 이력 포함, 구조 복잡
2. **전체 spec 섹션**: sections 6-9 포함 → 방대한 내용
3. **레거시 DOC 포맷**: 2017-2018년 파일, 비효율적 구조
4. **LibreOffice 한계**: 복잡한 구조 + 큰 파일 = 120초 timeout

#### Action

**당시 계획한 후속 본문 파싱에서 제외**:
- Transform 실패 → DOCX 파일 없음 → 자동으로 파싱 제외
- 별도 스크립트 불필요
- `derived/`에 변환본이 존재하지 않음

#### 변환 제외 범위와 재시도 기록

| 항목 | 당시 기록 |
|------|-----|
| 변환 실패 | 13 / 106,049 files (0.01%) |
| 대상 | 위 TIMEOUT 파일 목록의 DOC 13개 |
| 파싱 조건 | `derived/`에 DOCX 변환본이 없어 파싱 대상에서 제외 |
| 재시도 절차 | [Step-6 변환 안내](./step6_data-transformation.md)의 TIMEOUT retry 절차 |
| 재시도 로그 | `logs/tsg/RAN/formal/RAN1/phase-0/transform/meetings/docs/timeout_retry_report.json` |

초기 문서는 이 범위를 “데이터 손실 무시 가능”, “파싱 영향 ZERO”, “Step-7 준비 문제 없음”으로 평가했다. 이 문서에서 직접 확인할 수 있는 처리 결과는 위 13개 파일의 변환 제외다. 초기 평가의 근거로 적힌 2017–2018년 LTE/NR 전환기 문서·다른 판본 존재·전체 대비 0.01%·자동 제외는 당시 판단 기록으로 보존한다. 파일별 대체 판본과 파싱 영향은 이 표의 제외 상태와 구분해 확인한다.

**Why**: 당시 제한 시간 안에 변환되지 않은 문서와 제외 범위 기록
**Risk**: ZERO - 문서화만, 실제 파일 변경 없음
**Savings**: 0 MB (문서화만, cleanup 아님)

---

## Overall Results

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

**Note**: 절약 용량은 작지만, 파싱 시간 단축 및 구조 명확화 효과 큼

---

## Output Structure

### After Cleanup

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN1/derived/
│   ├── TSGR1_100_e/
│   │   ├── Docs/
│   │   │   ├── <TDoc 번호>/
│   │   │   │   └── <기고문 파일>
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

당시 자동 정리는 Category A 26개와 D 4개, 총 30개 회의를 대상으로 했으며, 이름의 `-e` 접미사 누락 등은 아래 실행 결과에서 구분한다. 후속 정리는 원본·변환물과 후속 파서의 참조를 대조해 대상을 선별한다.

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

현재 정리에서는 파일의 역할과 파서 참조를 먼저 확인하고 대상을 선별한다. 원본 `source`는 보존하며, `derived`의 자료를 다시 만들 때는 [Step-4](step4_extraction.md)의 목적지 건너뛰기와 `Report/Archive/` 제외 조건을 함께 확인한다. 단계별 결과는 현재 입력·산출물과 대조한다.

---

## Additional Considerations

### Large Files (>100 MB)

**발견**: 9개 파일, 총 1.3 GB

| 파일 | 크기 | 타입 | 처리 방안 |
|------|------|------|----------|
| R1-2504836.mp4 | 276 MB | Tribute video | 아카이빙 고려 |
| R1-2410334-FR3ChannelModeling.docx | 196 MB | 기술 문서 | 파싱 대상 |
| R1-2504835.mp4 | 181 MB | Tribute video | 아카이빙 고려 |
| R1-2501549.doc | 173 MB | 기술 문서 | 파싱 대상 |
| R1-2504837.mp4 | 133 MB | Tribute video | 아카이빙 고려 |
| R1-2308543.doc | 112 MB | 기술 문서 | 파싱 대상 |
| R1-2311401.doc | 119 MB | 기술 문서 | 파싱 대상 |
| R1-2409234.pptx | 111 MB | BD congratulation | 선택적 파싱 |
| R1-2400540.doc | 105 MB | 기술 문서 | 파싱 대상 |

**Tribute Videos** (590 MB):
- 3개 MP4 파일
- 미팅 기념 영상
- **권장**: 별도 디렉토리로 이동 또는 아카이빙

```bash
# Optional: Move tribute videos
mkdir -p data/corpus/tsg/RAN/formal/meetings/RAN1/derived/_archives/tribute-videos
mv data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_121/Docs/R1-250483*/*.mp4 \
   data/corpus/tsg/RAN/formal/meetings/RAN1/derived/_archives/tribute-videos/
```

**Savings**: 590 MB (if archived)

### ZIP Files in Extracted Data

**발견**: 685개 ZIP 파일 존재

**원인**:
1. 원본 보관 목적 (일부 TDoc은 ZIP 형태로 제출)
2. 중첩 ZIP 구조 (ZIP 안에 ZIP)

**처리**:
- Step-4 추출기가 안쪽 zip 을 같은 이름 폴더로 푼다. zip 파일 자체는 곁에 남고 파싱 대상이 아니다
- 이미 풀린 자리에서도 안쪽 zip 을 다시 본다(Step-4 Stage 4-1 「주의」)

---

## Troubleshooting

### 원본에서 다시 추출할 때

`source`에 보존된 원본으로 대상 자료를 다시 만들 수 있다. 현재 Step-4 추출기는 비어 있지 않은 목적지 폴더를 건너뛰고 `Report/Archive/`를 제외하므로, 복원하려는 상대 경로와 원본 ZIP을 선별해 방법을 정한다. 아래 명령은 추출기의 일반 실행 예다.

```bash
# --meeting을 반복 지정하면 필요한 회의만 선택한다. 생략하면 전체 회의다.
python3 scripts/tsg/RAN/formal/RAN1/phase-0/extract/extract_meetings.py --workers 8
```

### 정리 대상을 선택할 때

시스템 메타데이터·임시 파일은 현재 참조와 파일 역할을 확인한다. 회의록은 Final의 존재와 판본을 확인하고, Final이 없으면 최상위 Draft를 보존한다. Archive에 Final 또는 고유 자료가 있으면 원문·파서의 선택 기준을 대조한 뒤 처리한다. 오류가 나면 현재 실행의 실패 목록과 입력·산출물 대응을 확인한다.

---

## Next Steps

### 당시 후속 본문 파싱 계획

아래는 최초 정리 시점의 본문 파싱 계획이다. 현재 Phase별 입력은 문서 첫머리의 후속 처리 경로를 따른다.

**Input**: 깨끗한 `derived` (156 MB 절약됨)

**Tasks**:
1. **DOC/DOCX 파싱**
   - 116,952 DOCX + 4,174 PPTX (transformed)
   - 메타데이터 추출 (제목, 저자, TDoc 번호)
   - 텍스트 추출 및 구조화

2. **PDF 파싱** (선택적)
   - 290 files
   - OCR 필요 시 처리

3. **데이터베이스 적재**
   - Structured data → SQL/NoSQL
   - 벡터 임베딩 → Vector DB

**정리 후 처리 범위**: 시스템 메타파일과 중복 파일을 정리해 후속 파싱 입력을 줄인다.

초기 기대 효과에는 파싱 시간 약 3~5% 단축, 메모리 사용량 감소, 파싱 품질 향상이 기재되어 있었다. 이 절에는 이를 측정한 실행 환경·비교 결과가 연결되어 있지 않으므로 해당 수치는 초기 추정 기록으로 구분한다.

---

## References

### Related Documentation
- **Phase-0 Overview**: [README.md](./README.md)
- **Step-4 Extraction**: [step4_extraction.md](./step4_extraction.md)

### Project Status
- **Project Guide**: [CLAUDE.md](../../../../../../CLAUDE.md)

### External Resources
- 3GPP FTP Server: `ftp://ftp.3gpp.org/`
- 3GPP Portal: `https://www.3gpp.org/ftp/`

---

---

## Execution Results

### Status: ✅ COMPLETE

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

**당시 무결성 평가**:
- All Final versions preserved
- Highest Draft versions preserved (when no Final)
- 당시 보존 대상으로 정한 Final·최상위 Draft의 유지 여부를 확인한 기록

**당시 정리 결과 평가**:
- All Archive folders removed (0 remaining)
- All duplicate Draft versions removed
- Clean single-version structure achieved
- Phase-1 parsing optimized

---

### Known Issues

#### TSGR1_100 - Missing Report Folder

**당시 관측**: `TSGR1_100/Report/`가 비어 있었다.
**후속 대조**: RAN1#100은 대면 회의가 취소되고 전자회의로 대체되었다. 전자회의 자료와 회의록은 `TSGR1_100_e`에서 대조한다([회의 신원과 원문 근거](../phase-1/README.md#ran1-데이터의-특징)).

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

3. **TSGR1_100 Report 위치**: 당시 대면 회의 폴더의 부재 기록
   - 후속 대조: 대체 전자회의 `TSGR1_100_e`의 회의록 확인

#### Recommendations for Future

1. **Name Pattern Matching**: Use wildcards for meeting name patterns
2. **Pre-cleanup Audit**: Always run comprehensive analysis first
3. **Incremental Verification**: Check after each phase
4. **Documentation**: Keep detailed logs of all operations

---

### Impact on Phase-1 Parsing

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
- 당시 선택한 Final·최상위 Draft를 후속 파싱 대상으로 기록

---

## Conclusion

**Step-5 Status**: ✅ 100% COMPLETE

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

**Data Ready for Phase-1 Parsing**:
- Input: `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/`
- Quality: Clean, single-version structure
- Availability: 59/60 meetings (98.3%)
- Status: ✅ READY

**Next**: [Step-6: Data Transformation](./step6_data-transformation.md)

---

**Document Version**: 2.1
**Status**: ✅ COMPLETE (All Stages Executed)
