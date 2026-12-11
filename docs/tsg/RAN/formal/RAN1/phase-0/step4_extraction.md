# Phase-0, Step-4: Extract Downloaded ZIP Files

## Objective

다운로드된 ZIP 파일들을 압축 해제하여 분석 가능한 형태로 변환

## Overview

Phase-0에서 다운로드한 회의 · CR ZIP 을 각각의 특성에 맞게 푼다. TS 는 Step-3 다운로더가 받으면서 이미 풀어 둔다. 아래 완료 표시는 초기 구축 기록이며, 현행 실행 방법은 각 Usage를 따른다:

```
Phase-0 Step-4 Stages
├── Stage 4-1: Meetings Extraction        [✅ COMPLETE]
├── Stage 4-2: Change Requests Extraction [✅ COMPLETE]
└── Stage 4-3: Specifications            [Step-3 다운로더가 푼다]
```

## Stages

### Stage 4-1: Meetings Extraction

**Source**: `data/corpus/tsg/RAN/formal/meetings/RAN1/source/TSGR1_*/Docs/*.zip`

현행 추출기는 `Docs/` 직속 ZIP과 `Report/` 아래 ZIP을 확장자 대소문자를 접어 고른다. `Report/`는 하위 폴더까지 읽되 `Archive/`를 제외하며, ZIP 이외의 회의록 파일은 같은 상대 경로로 복사한다.

**Strategy**: 중첩 압축 해제 (nested extraction)
- 회의 문서는 ZIP 안에 ZIP이 중첩되어 있음
- 모든 최상위 ZIP 파일을 동일 이름의 폴더로 변환
- 디렉토리 구조 보존
- TDoc zip 안의 zip(대부분 다른 TDoc 이나 초안 CR 을 함께 담은 첨부)도 같은 이름 폴더로 푼다. zip 파일 자체는 곁에 남는다
  - 파서는 TDoc 폴더 직속 문서를 고르고, 직속에 문서가 없을 때만 하위 폴더로 내려간다(Phase-6 Step-1)

**Pattern**:
```
Input:  TSGR1_100_e/Docs/R1-2001479.zip
Output: TSGR1_100_e/Docs/R1-2001479/
        ├── R1-2001479 LS on updated Rel-16 LTE and NR parameter lists.docx   ← 메인 문서 (파싱 대상)
        ├── R1-2001477.zip         ← 안쪽 zip (곁에 남음)
        ├── R1-2001477/            ← 안쪽 zip 을 푼 폴더
        │   └── R1-2001477 Updated consolidated parameter list for Rel-16 LTE.xlsx
        ├── R1-2001478.zip
        └── R1-2001478/
            └── R1-2001478 Updated consolidated parameter list for Rel-16 NR.xlsx
```

**Results** (첫 추출 당시 기록. 후속 점검 기록은 TDoc zip `source/<회의>/Docs/*.zip` 126,086개 · 그 가운데 0바이트 4개, `derived/` 회의 트리의 파일 157,007개다):
- **ZIP Files Processed**: 119,728 / 119,743 (99.9875%)
  - Initial extraction: 119,687 ZIPs (99.953%)
  - First recovery with 7zip: +44 ZIPs (50% recovery)
  - Advanced recovery: +29 ZIPs (65.9% recovery)
  - Extracted file count (after nested unpack): 126,028 files
- **Unrecoverable Failures**: 15 ZIPs (0.0125%)
  - Empty archives: 11 ZIPs
  - Zero byte files: 4 ZIPs
- **Nested ZIP Files**: TDoc 폴더 안 zip 724개, 모두 같은 이름 폴더로 풀림(zip 파일은 곁에 남음)
- **목적지 부재 기록**: 32 ZIPs (원본 검증 보고서의 분류. Report 루트와 Archive 경로를 함께 포함)
- **Output Size**: 42 GB
- **Processing Time**: 130 seconds (initial extraction)
- **Parallel Workers**: 8 threads

**Script**: `scripts/tsg/RAN/formal/RAN1/phase-0/extract/extract_meetings.py`

**Key Features**:
- Parallel processing with ThreadPoolExecutor
- Resume: 이미 풀린 zip 은 다시 풀지 않고, 그 자리의 안쪽 zip 은 다시 본다

**중첩 ZIP 재실행 규칙.** 이미 풀린 자리를 건너뛸 때 안쪽 zip 까지 건너뛰면, 바깥만 풀고 안쪽을 남긴 앞선 해제가 어떤 재실행으로도 고쳐지지 않는다. TDoc zip 안에 제 번호 zip 하나만 든 기고는 그 안쪽이 풀려야 TDoc 폴더에 문서가 생긴다. 그래서 `extract_zip_recursive` 는 이미 풀린 zip 을 다시 풀지 않을 뿐, 그 자리의 안쪽 zip 은 다시 본다. 두 추출기의 기본 재귀 깊이는 10이다. 추출 잔재(`__MACOSX/` 아래 · `._*`)는 zip 이름이어도 열지 않고, 목적지 자리가 파일이면 실패로 센다.

**중첩 ZIP 검증 기록.** 이 WG meetings 에서 안쪽 zip 이 풀리지 않은 채 남은 TDoc 폴더 508곳을 이 규칙으로 다시 풀어 폴더 765개가 새로 생겼고, 그중 6 TDoc 이 처음으로 문서를 얻었다. 해당 점검 당시 TDoc 폴더 안 zip 724개는 모두 같은 이름 폴더로 풀려 있었다. phase-10 `02_extract_meeting.py` 도 같은 규칙으로 푼다. 시험은 `scripts/tsg/RAN/formal/common/phase-0/test_inner_zip_extraction.py`.
- 원격 원본의 `bad_zip`은 실패 목록에 기록하고 다음 파일을 처리한다. 다운로드 실패(웹 응답), 로컬 추출 오류, 안쪽 ZIP 해제 실패, 회의록 복사 실패가 있으면 종료값은 1이다.
- Progress tracking with tqdm

**Usage**:
```bash
cd "$(git rev-parse --show-toplevel)"
# source/dest 는 스크립트 상수(SOURCE_DIR·EXTRACT_DIR = data/corpus/tsg/RAN/formal/meetings/RAN1/{source,derived})라 인자로 받지 않는다.
# 실제 인자는 --workers(기본 8) 와 --meeting(반복 지정, 생략 시 전체 회의) 뿐이다.
python3 scripts/tsg/RAN/formal/RAN1/phase-0/extract/extract_meetings.py --workers 8
```

---

### Stage 4-2: Change Requests Extraction

**Source**: `data/corpus/tsg/RAN/formal/change-requests/RAN1/source/Rel-*/TSG/*.zip`

**Strategy**: 안쪽 zip 까지 끝까지 푸는 압축 해제
- 각 TSG 묶음 zip 은 `derived/` 의 같은 상대 자리에 제 이름 폴더로 풀린다
- 묶음 안의 안쪽 zip(CR 마다 담긴 WG 회의 TDoc zip 등)은 zip 옆에 제 이름 폴더로 풀고, zip 은 남긴다

> 주의: 추출 대상은 `source/<Release>/TSG/` 직속 `.zip` 전부다. CR 목록(`metadata/cr_list.csv`)으로 거르지 않으므로, 목록에 없는 묶음도 풀린다. zipfile 이 열지 못한 zip 은 7z 로, 7z 도 풀지 못한 RAR 서명 파일은 `scripts/common/common/rar_archive.py`(libarchive)로 한 번 더 연다. 안쪽 zip 의 내용물을 바깥 폴더에 디렉터리 구분 없이 추출하지 않는 이유는 `extract_zip_recursive` 의 docstring 에 있다(담겨 온 `.docx` 가 옆 `.doc` 의 변환본에 덮이고, 같은 이름의 항목을 담은 두 안쪽 zip 이 서로 덮인다).

**Pattern**:
```
Input:  Rel-20/TSG/RP-260581.zip
Output: Rel-20/TSG/RP-260581/
        ├── RP-260581_cover.docx
        ├── 38769_CR0001_(Rel-20)_R1-2601732.docx
        ├── 38769_CR0002_(Rel-20)_R1-2601735.docx
        ├── Clause7.3_R1-2601731.zip
        └── Clause7.3_R1-2601731/      ← 안쪽 zip 을 푼 자리
            ├── Clause7.3.xlsx
            └── R1-2601731.docx
```

**Results** (문서 갱신 당시 `source` · `derived` 측정 기록, 변환 단계 뒤):
- **TSG zip**: 709개 (Rel-15 57 · Rel-16 194 · Rel-17 219 · Rel-18 157 · Rel-19 81 · Rel-20 1)
- **목적지 폴더**: 709 / 709 — 당시 디렉터리 수 대조. 해제 성공과 내용 보존은 입력·출력 및 CRC 검사 결과로 확인한다.
- **Output Files**: 4,069개 (`.docx` 3,433 · `.doc` 619 · `.xlsx` 14 · `.zip` 3)
- **Output Size**: 370 MB

**Script**: `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py`

**Key Features**:
- Parallel processing (`--workers`, 기본 8)
- Resume: 비어 있지 않은 목적지 폴더는 플래그 없이 건너뛰고, 그 자리의 안쪽 zip 은 다시 본다
- 바깥 zip 이나 안쪽 zip 이 하나라도 풀리지 않으면 실패 목록을 남기고 exit 1

**Usage**:
```bash
cd "$(git rev-parse --show-toplevel)"
# source/derived 는 스크립트 상수(SOURCE_DIR·EXTRACT_DIR)다. 인자는 --workers(기본 8) 와 --dest 뿐이다.
# --dest 는 derived 대신 다른 빈 폴더에 같은 배치로 다시 풀어 견줄 때만 쓴다.
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py --workers 8
```

---

### Stage 4-3: Specifications (이 단계에서 풀지 않음)

TS 는 이 단계에서 풀지 않는다. Step-3 의 `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py` 가 Release 별 final 판 zip 을 받으면서 `source/{spec}/Rel-N/` 에 바로 푼다. `.doc` 로만 배포된 판은 Step-6 의 `transform_ts_doc_to_docx.py` 가 `derived/{spec}/Rel-N/` 에 `.docx` 로 바꾼다. 파서는 두 자리를 함께 읽는다(`ts_release_slots.py`, `source` 쪽이 먼저).

`TS/RAN1/derived/{spec}/` 바로 아래에 남은 9개 파일(`38214-j30.docx` 등)은 Release 별 수집 이전에 최신판 한 벌을 풀어 둔 예전 산출이다. 지금 만드는 스크립트는 없다.

---

## Overall Results

**초기 집계와 원본 보고서의 대응.** 아래 성공률·복구 수는 당시 요약 기록이다. 원본 `extraction_verification.json`은 추출 폴더(`extracted_folders`) 119,524 + 목적지 부재 32 + 빈 폴더 88 + 의도적 정리 99 = ZIP 119,743개로 분류했다. 요약의 초기 119,687개에 복구 73개를 더한 값은 최종 119,728개와 다르다. 최종 119,728은 전체 119,743에서 당시 미복구 15를 뺀 계산값이며, 현재 CRC를 통과한 산출 폴더 수와 구분한다. 당시 원본 보고서는 배포본에 포함하지 않는다. 현재 실행의 결과는 아래 Logs의 실행 로그·실패 목록과 입력·산출물 대조로 확인한다.

**Extraction Summary**:

| Type | ZIPs | Success Rate | Recovered | Final Rate | Output Size | Time | Strategy |
|------|------|--------------|-----------|------------|-------------|------|----------|
| Meetings | 119,743 | 99.953% | +73 (2 phases) | **99.9875%** | 42 GB | 130s | Nested (8 workers) |
| Change Requests | 709 | 100% | - | 100% | 370 MB | - | Nested (8 workers) |
| **Total** | **120,452** | **99.953%** | **+73** | **99.9875%** | **~42.4 GB** | **~130s** | - |

**Corrupted Files**:
- Initial failures: 88 ZIPs (empty folders after extraction)
- First recovery: 44 ZIPs restored using 7zip (50% recovery rate)
- Advanced recovery: 29 ZIPs restored (65.9% recovery rate)
- **Total recovered**: 73 ZIPs (82.9% of initially failed files)
- **Final unrecoverable**: 15 ZIPs (0.0125% of total)
  - Empty archives: 11 ZIPs
  - Zero byte files: 4 ZIPs
- 목적지 부재 기록: 32 ZIPs (Report 루트와 Archive 경로를 포함한 당시 검사기 분류)
- 당시 실패 목록은 `advanced_recovery_report.json`에 기록했다(초기 개발 실행 기록이며 배포본에 포함하지 않는다. 아래 Stage 2 「당시 복구 기록」 참조).
- Zero corruption in CRs

---

## Output Structure

```
data/corpus/tsg/RAN/formal/
├── meetings/RAN1/derived/
│   ├── TSGR1_84/
│   │   ├── Docs/
│   │   │   ├── R1-xxxx/         (extracted; 원본 zip 은 source/ 에만 있다)
│   │   │   │   └── ...
│   │   │   └── ...
│   │   └── Report/
│   │       └── ...
│   └── ...
│
├── change-requests/RAN1/derived/
│   ├── Rel-15/TSG/
│   │   ├── RP-xxxxxx/           (extracted; 원본 zip 은 source/ 에만 있다)
│   │   │   ├── *.docx · *.doc
│   │   │   ├── <안쪽>.zip       (안쪽 zip, 곁에 남음)
│   │   │   └── <안쪽>/          (안쪽 zip 을 푼 폴더)
│   │   └── ...
│   ├── Rel-16/TSG/...
│   ├── Rel-17/TSG/...
│   ├── Rel-18/TSG/...
│   ├── Rel-19/TSG/...
│   └── Rel-20/TSG/...
│
└── TS/RAN1/                     (이 단계가 만들지 않는다, Stage 4-3)
    ├── source/38.214/Rel-19/38214-j30.zip · 38214-j30.docx
    └── derived/38.201/Rel-15/38201-f00.docx   (.doc 만 배포된 판의 변환본, Step-6)
```

**Note**:
- Meetings & CRs: 원본 zip 은 `source/` 에만 있고 `derived/` 에는 푼 폴더만 있다. 안쪽 zip 은 푼 폴더 곁에 남는다

---

## Logs

**Location** (추출기가 실행마다 시각을 붙인 `extraction_<시각>.log` 를 새로 쓴다. 폴더는 처음 실행할 때 만든다):
- 회의: `logs/tsg/RAN/formal/RAN1/phase-0/extract/meetings/`
- CR: `logs/tsg/RAN/formal/RAN1/phase-0/change-requests/`

`logs/` 는 `.gitignore` 대상이라 이 로그들은 추적되지 않는다. 첫 추출 때의 검증·복구 보고서는 개발 환경의 실행 기록이며 배포본과 배포 저장소 이력에 포함하지 않는다. 각 PC에서는 현재 실행이 만든 `extraction_<시각>.log`와 `failures_<시각>.tsv`를 확인한다. 실패 목록은 실패 항목이 있을 때만 생성된다.

입력 ZIP과 산출 경로의 대응은 `python3 scripts/common/data-integrity/check_unextracted_inputs.py`로 추가 진단할 수 있다. 이 도구는 로컬 RAN1~5를 함께 검사하며, `--strict`·회의 선택 옵션은 없다. 출력한 입력 수·부분 잔여·열 수 없음·미변환 회의를 먼저 확인한다. baseline이 없는 첫 실행은 진단 집계를 출력한 뒤 종료값 1을 반환하며, 입력이 0건일 때도 1을 반환한다.

`--freeze`는 현재 잔여의 신원과 사유를 로컬 baseline으로 저장하는 옵션이다. 잔여 원인과 선택 범위를 검토한 뒤 사용할 수 있으며, 미해제 입력을 고치거나 추출 완료를 보증하는 명령은 아니다. 이후 기본 실행의 통과는 저장한 잔여와 현재 잔여가 같다는 뜻이다. 미변환 회의는 별도 backlog로 출력하고 종료값에 포함하지 않으므로, 해당 목록의 처리 여부도 함께 확인한다.


---

## 당시 성능 기록

### Meetings Extraction (Bottleneck)
- **Bottleneck**: I/O bound (reading/writing ZIPs)
- **Optimization**: 8 parallel workers
- **Throughput**: ~920 ZIPs/second
- **Memory**: Low (each worker extracts one ZIP at a time)

### Corrupted ZIP Handling
- **Strategy**: Skip and log, don't stop
- **Rate**: 15/119,743 = 0.0125% (very low)
- **Impact**: Minimal (most are small files)

### Resume Capability
- 회의 추출기는 별도 플래그 없이 이어서 푼다: 목적지 폴더가 있고 비어 있지 않으면 그 zip 은 다시 풀지 않는다
- 이미 풀린 자리에서도 안쪽 zip 은 다시 본다(Stage 4-1 「주의」)
- CR 추출기(`06_extract_change_requests.py`)도 플래그 없이 비어 있지 않은 목적지 폴더를 건너뛰고, 그 자리의 안쪽 zip 은 다시 본다(`--resume` 옵션은 없다)
- Useful for interrupted extractions

---

## Recovery Process

### Stage 4-4: Failed ZIP Recovery

After initial extraction, verification revealed extraction failures requiring recovery.

**손상 ZIP 처리.** 기존 점검에서 확인한 손상 TDoc zip은 원격 판도 크기와 끝 64바이트까지 같았다. 해당 원격 판을 다시 받아도 같은 손상이 남는 대상이었다. 회의 추출기는 zipfile 이 멈추면 7z 로 한 번 더 풀고, 7z 도 종료코드 0 이 아니면 부분 산출을 지운다.

**과거 부분 복구 산출 정리.** 이 WG meetings 에는 Stage 4-4 의 일회성 복구(7z 종료코드 2 허용)가 남긴 잘린 문서가 8곳(TSGR1_90 R1-1715052 · R1-1715243, TSGR1_90b R1-1718798 · R1-1718898, TSGR1_91 R1-1721430, TSGR1_104b-e R1-2103795, TSGR1_111 R1-2212591, TSGR1_113 R1-2305977)에 있었다. 지금 추출기로 같은 입력에서 다시 만들 수 없는 산출이라 지웠다. R1-2103795 는 잘린 zip 안에 같은 zip 의 앞부분이 한 벌 더 들어 있어 zipfile 이 목록은 내놓지만 항목을 읽지 못한다.

**7z 대체 해제 검증.** zipfile 이 거부하고 7z 가 종료코드 0 으로 푸는 zip 38개(Deflate64 35 · 온전한 한 벌 뒤에 다른 판 꼬리가 남은 것 3)는 지금 추출기로 빈 자리에 다시 풀어 산출과 바이트를 견주었다. 35개는 같았고, 꼬리가 남은 R1-1702344 · R1-1903591 · R1-1908937 의 산출은 잘린 문서였다(R1-1908937 은 둘째 항목도 빠져 있었다). 이 셋은 새로 푼 산출로 바꿨다.

**무결성 검사.** 지운 자리는 `scripts/common/data-integrity/check_unextracted_inputs.py` 가 '깨짐' 으로 센다. 검사기는 목록이 열려도 항목을 끝까지 읽어(CRC) 보고, 안 되면 7z 로 한 번 더 시험해 둘 다 실패해야 '깨짐' 으로 적는다.

#### Stage 0: Verification

Compared `source` ZIPs against `derived` folders:
- **Total ZIPs**: 119,743
- **Empty folders**: 88 (folders created but no files extracted)
- **Missing folders**: 32 (원본 검증 보고서의 목적지 부재 분류; Report 루트와 Archive 경로가 함께 포함됨)
- **Intentional cleanup**: 99 folders (Step-5 Archive removal)
- **보고서 `true_failures`**: 120 ZIPs (88 empty + 32 missing; 당시 검사기의 분류명)

**당시 검증 기록**: 초기 개발 실행의 보고서이며 배포본에 포함하지 않는다. 현재 입력·산출물의 대응 검사는 위 Logs에 안내한 검사 도구를 사용한다.

#### Stage 1: 7zip Recovery

Attempted recovery of 88 empty ZIP folders using 7zip:
- **Recovery attempts**: 88 ZIPs
- **Success**: 44 ZIPs (50% recovery rate)
- **Failed**: 44 ZIPs (unrecoverable)
- **Recovered files**: All in `Docs/` folders (TDoc documents)

현행 추출기는 zipfile 해제 실패 시 7z·RAR용 libarchive 경로를 자동으로 시도한다. 현재 처리는 실패 원인을 확인한 뒤 원본 재수집 또는 추출기 재실행으로 진행한다. `--meeting`으로 필요한 회의만 선택할 수 있으며, 재추출 전에는 아래 Troubleshooting의 기존 목적지 처리 조건을 확인한다.

#### Stage 2: Advanced Multi-tool Recovery

Attempted recovery of remaining 44 failed ZIPs using advanced techniques:
- **Tool**: 7z (tolerant mode - return code 2 허용)
- **Recovery attempts**: 44 ZIPs
- **Success**: 29 ZIPs (65.9% recovery rate)
- **Failed**: 15 ZIPs (final unrecoverable)
- **Recovered files**: 35 files (including R1, R2, R4 TDocs)

**Recovery Breakdown**:
- Unexpected end of archive: 17/18 recovered (7z partial extraction)
- Unsupported compression (RAR): 9/9 recovered (7z handles RAR)
- Other: 3/3 recovered

**RAR 복구 기록 대조.** 위 RAR 9/9 는 당시 기록이고 지금 산출과 맞지 않는다. 이 WG meetings 의 RAR 기고 9개(RAR5 2 · RAR 4.x 7) 가운데 산출이 있던 것은 RAR5 두 개(R1-2209510 · R1-2303340)뿐이었다. 이 저장소의 p7zip(16.02+dfsg)은 RAR 압축 해제 코덱이 빠진 배포판이라 `7z t` 가 9개 모두 `Unsupported Method` 로 끝난다.

나머지 7개(TSGR1_92b R1-1804963, TSGR1_93 R1-1807179, TSGR1_94b R1-1811092 · R1-1811093 · R1-1811094, TSGR1_95 R1-1813387 · R1-1813388)는 `scripts/common/common/rar_archive.py`(libarchive)로 풀고 `.doc` 를 `.docx` 로 바꿨다. 이미 있던 두 산출은 libarchive 로 다시 푼 것과 바이트가 같았다.

**입력 형식 선택.** Docs 에는 `.rar` 확장자로 따로 올라온 파일도 2개(TSGR1_90 R1-1714838.rar · TSGR1_110 R1-2208165.rar) 있다. 둘 다 같은 번호의 `.zip` 이 함께 올라와 있고 추출기는 `.zip` 만 TDoc 입력으로 받는다. R1-2208165 는 두 파일의 문서가 바이트가 같고, R1-1714838 은 `.rar` 쪽이 다른 판이다(슬라이드 세 장의 XML 이 다르다). 산출은 `.zip` 쪽과 바이트가 같다.

현재 추출기는 7z 종료코드 0을 성공 조건으로 사용하며, RAR 파일은 libarchive 대체 경로도 확인한다. 현재 결과는 각 실행의 추출 로그·실패 목록을 따른다.

#### Stage 4: Final Results

**Final Success Rate**: **99.9875%** (119,728 / 119,743)

**Total Recovery Summary**:
- Initial failures: 88 ZIPs
- Stage 1 recovered: 44 ZIPs (50%)
- Stage 2 recovered: 29 ZIPs (65.9%)
- **Total recovered**: 73 ZIPs (82.9%)

**Final Unrecoverable Files** (15 ZIPs, 0.0125%):
- **Empty archives**: 11 files (ZIP structure valid, no content)
- **Zero byte files**: 4 files (download failures)

**Impact**: Negligible (0.0125% of total documents)

---

## Troubleshooting

### Q: "Bad ZIP file" errors
**A**: 회의 추출기의 원격 원본 `bad_zip`은 기록 후 다음 파일을 처리한다. CR 추출기는 바깥 ZIP이나 안쪽 ZIP의 해제 실패가 있으면 종료값 1을 반환한다. 각 실행의 `extraction_<시각>.log`와 실패 TSV에서 해당 경로를 확인한다.

### Q: Out of disk space
**A**: Need ~42 GB free space for meetings extraction. Check with `df -h` first.

### Q: Extraction taking too long
**A**: Both meetings and CR extractors accept `--workers` (default: 8). Adjust it to available CPU and I/O capacity.

### Q: Want to re-extract certain files
**A**: Delete the extracted folder and re-run the script. `extract_meetings.py` extracts only missing or empty folders without any flag (it has no `--resume` option and exits with an argparse error if given one). `06_extract_change_requests.py` works the same way: it skips non-empty destination folders without any flag and has no `--resume` option.

---

## Troubleshooting (추가)

### Issue: RAR 압축 파일 추출 불가
- **증상**: `.zip` 이름의 TDoc 9개(R1-2209510 · R1-2303340 등)가 zipfile 모듈로 열리지 않음 ("File is not a zip file")
- **원인**: .zip 확장자이지만 실제로는 RAR 형식(RAR5 2 · RAR 4.x 7). 이 저장소의 p7zip(16.02+dfsg)은 RAR 형식을 알아보아 항목 이름은 보여 주지만 RAR 압축 해제 코덱이 빠진 배포판이라(`7z i` 코덱 목록에 Rar 없음) RAR 4.x 도 RAR5 도 `Unsupported Method` 로 풀지 못한다.
- **해결**: 추출기(`extract_meetings.py` · `06_extract_change_requests.py` · phase-10 `02_extract_meeting.py`)는 7z 가 실패한 RAR 를 `scripts/common/common/rar_archive.py` 로 한 번 더 연다. 이 모듈은 OS 의 libarchive 를 `libarchive-c` 바인딩으로 불러 쓴다(`scripts/common/bootstrap/requirements.txt`, 점검은 `doctor.py`). 예전에 소스 빌드한 unrar 로 푼 RAR5 두 개의 산출은 libarchive 산출과 바이트가 같다. 그 unrar 는 이 환경에 남아 있지 않다.
- **교훈**: .zip 확장자를 신뢰하지 말고 매직 바이트로 파일 형식 확인. 7z 가 RAR 목록을 보여 준다고 풀 수 있는 것은 아니다 — 해제 코덱 유무는 `7z t` 로 확인한다.

### 과거 처리 기록: 암호화 ZIP (R1-1903457)
- **증상**: zipfile.ZipFile로 열리지만 read 시 "password required" 에러
- **원인**: 3GPP 제출자가 암호 설정한 ZIP
- **해결**: 복구 불가 (비밀번호 모름). 0-byte로 기록
- **교훈**: 암호화 ZIP은 flag_bits & 0x1로 감지 가능

### 과거 처리 기록: á 인코딩 ZIP (RP-202771 내 파일)
- **증상**: ZIP 디렉토리와 파일 헤더의 이름이 불일치 (á vs \xc2\xa0)
- **원인**: 3GPP 제출자가 파일명에 특수문자(á) 사용. ZIP 내부 인코딩 불일치
- **해결**: ZIP 바이너리에서 local file header를 직접 파싱하여 zlib.decompress로 추출
- **현행 처리와의 대응**: 위 바이너리 직접 파싱은 당시 복구 기록이다. 현재 추출기는 zipfile, 7z, RAR용 libarchive 경로를 사용한다.

---

## Next Steps

현재 실행의 압축 해제 결과는 실행 로그·실패 목록과 입력·산출물 대조로 확인한다. 이어서 [Step-5](step5_data-cleanup.md)의 파싱 전 정리와 [Step-6](step6_data-transformation.md)의 형식 변환을 수행하고, [Phase-1](../phase-1/README.md)에서 KG 메타데이터를 만든다.

---

## References

- **Project Overview**: [docs/tsg/RAN/formal/RAN1/phase-0/README.md](README.md)
