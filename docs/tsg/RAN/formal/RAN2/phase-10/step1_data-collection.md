# 작업 1: Data Collection

Phase-0 프로세스를 RAN2 신규 미팅에 대해 실행하여 source → derived 데이터를 확보한다.

## 단계

| 단계 | 내용 | 참조 | 산출물 |
|------|------|------|--------|
| 1-1 | FTP 다운로드 (Docs/ + Report/) | Phase-0 Step-1 | `data/corpus/tsg/RAN/formal/meetings/RAN2/source/TSGR2_{N}/` |
| 1-2 | ZIP 해제 (안쪽 zip 재귀 해제) + Cleanup | Phase-0 Step-4, 5 | `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/` |
| 1-3 | DOC→DOCX 변환 (LibreOffice headless) | Phase-0 Step-6 | `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/` |

## 다운로드 대상

- **소스**: `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/TSGR2_{N}/`
- **폴더**: `Docs/` (TDoc ZIP), `Report/` 또는 `Reports/` (회의록 이름 판정 모듈이 인식한 폴더)
- **수집 깊이**: `Docs/`는 바로 아래 파일만 받습니다. 회의록 폴더(`Report/`·`Reports/`)는 바로 아래 파일과 한 단계 하위 폴더의 파일까지 받습니다. 그보다 깊은 폴더는 탐색하지 않습니다.
- **방법**: requests로 목록 조회 후 aria2c로 파일 다운로드. URL은 WG 축 레지스트리에서 구성하며 각 요청 함수에 타임아웃을 둡니다
- **범위**: RAN2#93~#135 (현재 config `scope.meeting_range`)
- **Canonical 규칙**: `TSGR2_131bis → RAN2#131bis`, `TSGR2_109_e → RAN2#109`

## 검증 기준

| 항목 | 기준 |
|------|------|
| source | `TSGR2_{N}/Docs/` + `Report/` 폴더 존재, 파일 수 > 0 |
| derived (해제) | ZIP 해제 완료, 안쪽 zip 도 같은 이름 폴더로 해제(zip 파일은 곁에 남음) |
| derived (cleanup) | `__MACOSX/`, `.DS_Store` 없음 |
| derived (변환) | DOC 파일 → DOCX 변환 완료, 1:1 대응 |

## 스크립트

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py` | FTP 스캔 + 다운로드 |
| `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/02_extract_meeting.py` | ZIP 해제 + Cleanup |
| `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/03_transform_meeting.py` | DOC → DOCX · PPT → PPTX 변환 |

### 다운로드 재실행과 파일 검증

 `01_download_meeting.py` 는 이어 받지 않는다(`--continue=false`). 이어 받기는 로컬에 남은 파일을 원격의 앞부분으로 여겨, 원격이 같은 이름으로 다시 만들어진 파일(회의 TDoc 목록 xlsx)이면 옛 판 앞부분과 새 판 나머지를 이어 붙이고 길이는 새 판과 같아진다.

**재다운로드 대상:** 받을 이름(로컬에 없거나 길이가 목록 크기 칸과 다르거나 `.aria2` 제어 파일이 남은 것)의 자리에 남은 바이트와 제어 파일을 실행 전에 지우고, 받은 뒤에는 ZIP 형식 파일(xlsx · docx · zip)을 CRC까지 읽습니다. 깨진 파일은 처음부터 다시 받아 온전하면 교체하고, 원격 판도 같은 바이트로 깨져 있으면 보존하고 경고합니다. 다시 받은 판이 다르고 온전하지 않으면 삭제하고 실패로 기록합니다. `--dry-run`에서는 기존 파일과 제어 파일을 삭제하지 않으며, 실제 실행은 삭제 전에 aria2c 설치를 확인합니다.

**검증 범위:** ZIP 이 아닌 형식(PDF · 옛 Word · HTML)은 담긴 검사값이 없어 이 단계에서 판정하지 못한다.

**검사 도구:** 시험은 `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`, 회의 폴더에 남은 깨진 ZIP 형식 파일은 `scripts/common/data-integrity/check_meeting_archive_crc.py` 가 센다.

### 변환 프로세스와 제한 시간

 `03_transform_meeting.py` 는 DOC 갈래와 PPT 갈래 모두 변환마다 LibreOffice 사용자 프로필을 임시 폴더에 따로 준다(`-env:UserInstallation=`). 주지 않으면 같은 때 도는 다른 soffice 와 기본 프로필 하나를 함께 쓰는데, phase-0 변환기를 그렇게 작업자 여럿으로 돌렸을 때 stderr 없이 실패한 문서가 나왔다.

시간 초과 때는 프로세스 그룹째 끝낸다 — soffice 는 oosplash 아래에 soffice.bin 을 자식 프로세스로 띄우므로, 상위 프로세스만 종료하면 soffice.bin 이 남아 메모리를 계속 점유한다. 변환 제한 시간은 두 경로 모두 `SPECTRA_DOC_CONVERT_TIMEOUT`(기본 600초)이다.

## 파일 준비 (Task 2·3 입력 디렉토리)

Task 1 종료 시점에 `Report/` 또는 `Reports/`에서 선택한 목록·보고서를 Phase-1/2 입력 경로로 복사한다. 아래 표는 `Report/` 경로 예시다.

| 소스 | 대상 |
|------|------|
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/TDoc_List_TSGR2_{N}.xlsx` |
| `data/corpus/tsg/RAN/formal/meetings/RAN2/derived/TSGR2_{N}/Report/*report*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN2/Final_Report/Final_Report_RAN2-{N}.docx` |

## 기존 실행 기록 (RAN2#131bis)

아래 1,154개는 `logs/tsg/RAN/formal/RAN2/phase-10/incremental_state.json`의 Task 1 기록과 대조한 기존 변환 수입니다. 다운로드·복사·변환 절차를 이번 검토에서 다시 실행한 결과와 구분합니다.

Phase-0 단계에서 56개 기존 회의(#93~#132 중 처리 완료분)는 이미 `derived/` 아래에 확보되어 있었다. 시나리오 A 실행 시 Task 1은 전체 미팅이 아닌 대상 회의 1건만 증분 수집·변환하고, 기존 변환 결과는 그대로 재사용된다.

| 단계 | 결과 | 상태 |
|------|------|------|
| 1-1 다운로드 | RAN2#131bis Docs/ + Report/ 확보 (기존 분 스킵) | 기록상 성공 |
| 1-2 ZIP 해제 | 안쪽 zip 재귀 해제 + OS 메타파일 제거 | 기록상 성공 |
| 1-3 변환 | 최종 `derived/.../` 집계 1,154 files (`task_results.task_1.transformed_files`) | 기록상 성공 |
| 파일 복사 | `TDoc_List_TSGR2_131bis.xlsx` 배치 완료 | 기록상 성공 |

`incremental_state.json`의 `meeting_details."RAN2#131bis".task_results.task_1 = {"transformed_files": 1154, "completed_at": "2026-04-10T00:49:19..."}` 로 기록됨 (Task 1 PASS).

## RAN1 대비 차이

| 항목 | RAN1 | RAN2 |
|------|------|------|
| FTP 루트 | `tsg_ran/WG1_RL1/` | `tsg_ran/WG2_RL2/` |
| FTP 폴더 접두사 | `TSGR1_` | `TSGR2_` |
| Canonical 접두사 | `RAN1#` | `RAN2#` |
| 처리 범위 | #84~#123 | #93~#132 |
| 회의 규모 | ~1,400 파일/회의 | 회의별 편차, RAN2#131bis 기준 1,154 transformed files |
| bis 표기 | 단일 문자(`TSGR1_122b`) | 풀스펠(`TSGR2_131bis`) |

## 재실행의 한계

추출기는 기존 파일을 ZIP 항목의 내용과 대조하고, 같은 내용은 재사용하며 누락된 항목을 보충합니다. 내용이 다른 기존 파일은 보존한 채 오류로 중단합니다. ZIP에서 제거된 항목이나 별도로 추가한 파일은 자동으로 지우지 않습니다. 변환 실패나 시간 초과는 메트릭에 기록하고, 한 건이라도 있으면 종료 코드 1을 반환합니다. 이 재실행 절차만으로 최종 KG 상태까지 검증한 것은 아닙니다.

## 오류 처리

| 상황 | 대응 |
|------|------|
| FTP 폴더 404 | `check_final_report()` 결과 `NOT_READY` → Task 1 중단, `status=failed` 기록 |
| 회의록 폴더 부재 | `NOT_READY` 결과이지만 다운로더 main은 exit 1로 처리합니다. 초안만 있는 `DRAFT`는 exit 3으로 대기합니다 |
| DOC→DOCX 변환 실패 | 해당 파일 `transform_fail` 누적, 다른 파일은 계속 진행 |
| `__MACOSX/` 잔여 | cleanup 단계에서 자동 제거 (Phase-0 Step-5 재사용) |

## 후속 Task 연결

Task 1은 목록과 보고서를 선택해 다음 Task 입력 경로에 복사하며, 실제 복사 전에 부모 디렉토리를 만듭니다. V-3는 상태 파일의 선행 Task 완료 여부를 검사하므로 입력 내용 전체의 무결성을 보장하지 않습니다.

## RAN2 고유 사항

RAN2는 #109부터 #121bis 구간에 e-meeting(전자 미팅)이 14회 연속 편성되어 폴더명에 `[-_]e` 표시가 붙는다. 정규화는 이 표시를 지우므로 `TSGR2_109-e` 와 `TSGR2_109_e` 는 모두 `RAN2#109` 하나로 좁혀진다.

반면 `incremental_state.json` 의 `processed_meetings[]` 에는 표시를 남기던 시절의 `RAN2#109-e`, `RAN2#109bis-e` 같은 표기가 16건 그대로 적혀 있다. 기록 파일은 적히던 때의 문법을 담으므로 고치지 않고, `StateManager.get_processed_meetings()` 가 읽는 자리에서 현행 문법으로 좁혀 돌려준다. 좁히지 않으면 이미 처리한 회의가 미처리로 다시 분류된다.

Task 1의 FTP 다운로드는 canonical 에서 폴더명을 되짚으므로 `TSGR2_{번호}{bis?}{[-_]e?}` 변형을 모두 탐색할 수 있어야 한다.

## 일반 버그 수정

다운로드 URL은 회의 URL 아래이고 디코딩한 경로가 로컬 회의 폴더 안에 남는지 확인합니다. 추출기는 `Report/`와 `Reports/`를 모두 처리하고, ZIP 목적지가 디렉토리가 아닌 파일이면 실패로 기록합니다. 추출·변환의 회의 인자는 폴더 이름 하나만 받습니다. 이름만 붙이는 복사 대체 경로는 임시 파일 교체로 다른 이름이 공유한 inode를 보존합니다. PPT 변환 성공은 종료코드 0과 비어 있지 않은 파일을 함께 확인합니다. 실제 자료를 변환하지 않고 임시 자료로 검증했습니다.
