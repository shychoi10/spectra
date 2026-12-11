# 작업 1: Data Collection

Phase-0 프로세스를 신규 미팅에 적용한다. 다운로드 원본은 `source/`, 압축 해제본과 변환본은 `derived/`에 보관한다.

## 단계

| 단계 | 내용 | 참조 | 산출물 |
|------|------|------|--------|
| 1-1 | FTP 다운로드 (Docs/ + Report/) | Phase-0 Step-1 | `data/corpus/tsg/RAN/formal/meetings/RAN1/source/TSGR1_{N}/` |
| 1-2 | ZIP 해제 (안쪽 zip 재귀 해제) + Cleanup | Phase-0 Step-4, 5 | `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_{N}/` |
| 1-3 | DOC→DOCX 변환 (LibreOffice headless) | Phase-0 Step-6 | `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/TSGR1_{N}/` |

## 다운로드 대상

- **소스**: `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/TSGR1_{N}/`
- **폴더**: `Docs/` (TDoc ZIP), 회의록 판정자가 인정하는 `Report/`·`Reports/` (Final Report)
- **수집 깊이**: `Docs/`는 바로 아래 파일만 받습니다. 회의록 폴더(`Report/`·`Reports/`)는 바로 아래 파일과 한 단계 하위 폴더의 파일까지 받습니다. 그보다 깊은 폴더는 탐색하지 않습니다.
- **방법**: requests로 HTTP 목록 조회, aria2c로 파일 다운로드

## 검증 기준

| 항목 | 기준 |
|------|------|
| source | `TSGR1_{N}/Docs/` + `Report/` 폴더 존재, 파일 수 > 0 |
| derived (해제) | ZIP 해제 완료, 안쪽 zip 도 같은 이름 폴더로 해제(zip 파일은 곁에 남음) |
| derived (cleanup) | `__MACOSX/`, `.DS_Store` 없음 |
| derived (변환) | DOC 파일 → DOCX 변환 완료, 1:1 대응 |

## 스크립트

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/01_download_meeting.py` | FTP 스캔 + aria2c 다운로드 |
| `scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/02_extract_meeting.py` | ZIP 해제 + Cleanup |
| `scripts/tsg/RAN/formal/RAN1/phase-10/data-collection/03_transform_meeting.py` | DOC → DOCX · PPT → PPTX 변환 |

### 다운로드 재실행과 파일 검증

 `01_download_meeting.py` 는 이어 받지 않는다(`--continue=false`). 이어 받기는 로컬에 남은 파일을 원격의 앞부분으로 여겨, 원격이 같은 이름으로 다시 만들어진 파일(회의 TDoc 목록 xlsx)이면 옛 판 앞부분과 새 판 나머지를 이어 붙이고 길이는 새 판과 같아진다.

**재다운로드 대상:** 로컬에 없거나 길이가 목록의 크기와 다르거나 `.aria2` 제어 파일이 남은 파일은 기존 바이트와 제어 파일을 지운 뒤 처음부터 받는다. 다운로드한 ZIP 형식 파일(xlsx · docx · zip)은 `damaged_archives`에서 CRC까지 확인한다. 손상된 파일은 한 번 더 받아 정상이라면 교체한다. 다시 받은 파일의 바이트가 같고 손상도 같으면 파일을 보존하고 경고한다. 내용이 달라졌지만 여전히 손상된 파일은 지우고 실패 처리한다.

**검증 범위:** ZIP 이 아닌 형식(PDF · 옛 Word · HTML)은 담긴 검사값이 없어 이 단계에서 판정하지 못한다.

**검사 도구:** 시험은 `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`, 회의 폴더에 남은 깨진 ZIP 형식 파일은 `scripts/common/data-integrity/check_meeting_archive_crc.py` 가 센다.

### 변환 프로세스와 제한 시간

 `03_transform_meeting.py` 는 DOC 갈래와 PPT 갈래 모두 변환마다 LibreOffice 사용자 프로필을 임시 폴더에 따로 준다(`-env:UserInstallation=`). 주지 않으면 같은 때 도는 다른 soffice 와 기본 프로필 하나를 함께 쓰는데, phase-0 변환기를 그렇게 작업자 여럿으로 돌렸을 때 stderr 없이 실패한 문서가 나왔다.

시간 초과 때는 프로세스 그룹째 끝낸다 — soffice 는 oosplash 아래에 soffice.bin 을 자식 프로세스로 띄우므로, 상위 프로세스만 종료하면 soffice.bin 이 남아 메모리를 계속 점유한다. 변환 제한 시간은 두 경로 모두 `SPECTRA_DOC_CONVERT_TIMEOUT`(기본 600초)이다.

## 기존 실행 기록 (RAN1#123)

아래 수치는 이전 문서에 남아 있던 기록이다. 이번 검토에서는 다운로드·해제·변환을 실행하지 않았고, 원본 실행 로그와 항목별 수치를 새로 대조하지 않았다.

| 단계 | 결과 | 상태 |
|------|------|------|
| 1-1 다운로드 | 1,377/1,377 파일 (Docs 1,376 + Report 1), 648MB, 0 zero-byte | 기록상 성공 |
| 1-2 ZIP 해제 | 1,375/1,375 성공, 0 실패 → 1,471 파일 | 기록상 성공 |
| 1-2 Cleanup | 102 OS 메타파일 삭제 (__MACOSX 등) | 기록상 성공 |
| 1-3 변환 | DOC 23/23 변환, DOCX 1,364 복사, PPTX 1 복사 → 1,388 파일 | 기록상 성공 |

## 오류 처리 검토

다운로더의 `--dry-run`은 aria2c 입력 파일을 만들지만 기존 다운로드 파일이나 제어 파일을 삭제하지 않는다. 실제 다운로드에서는 aria2c 설치를 먼저 확인한 뒤 다시 받을 파일을 지운다. 원격 URL과 디코딩한 저장 경로가 해당 회의 안에 속하는지도 검사한다. 해제기는 다운로드 단계와 같은 회의록 폴더 판정자를 사용하며 목적지가 파일인 경우 경고와 실패 건수를 남긴다. PPT 변환은 프로세스 종료 코드가 0이고 비어 있지 않은 PPTX 파일이 있어야 성공으로 센다. 변환 불필요 파일의 복사 대체 동작은 새 inode로 교체하여 목적지와 하드링크를 공유하던 다른 파일을 보존한다.
