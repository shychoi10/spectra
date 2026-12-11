# 작업 1: Data Collection

Phase-0 수집·해제·변환 과정을 회의 하나 범위에서 실행합니다. 수집 원본은 source, 해제와 변환 산출물은 derived에 둡니다.

## 단계

| 단계 | 내용 | 참조 | 산출물 |
|------|------|------|--------|
| 1-1 | FTP 다운로드 (Docs/ + Report/·Reports/) | Phase-0 Step-1 | `data/corpus/tsg/RAN/formal/meetings/RAN4/source/TSGR4_{N}/` |
| 1-2 | ZIP 해제 (안쪽 zip 재귀 해제) + Cleanup | Phase-0 Step-4, 5 | `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/TSGR4_{N}/` |
| 1-3 | DOC·PPT → DOCX·PPTX 변환 (LibreOffice headless) | Phase-0 Step-6 | `data/corpus/tsg/RAN/formal/meetings/RAN4/derived/TSGR4_{N}/` |

## 다운로드 대상

- **소스**: `https://www.3gpp.org/ftp/tsg_ran/WG4_Radio/TSGR4_{N}/`
- **폴더**: `Docs/`와 원격 목록에서 찾은 `Report/` 또는 `Reports/`입니다.
- **수집 깊이**: `Docs/`는 바로 아래 파일만 받습니다. 회의록 폴더(`Report/`·`Reports/`)는 바로 아래 파일과 한 단계 하위 폴더의 파일까지 받습니다. 그보다 깊은 폴더는 탐색하지 않습니다.
- **방법**: requests로 목록을 읽고 aria2c로 파일을 받습니다.

## 검증 기준

| 항목 | 기준 |
|------|------|
| source | `TSGR4_{N}/Docs/` + `Report/` 또는 `Reports/` 폴더 존재, 파일 수 > 0 |
| derived (해제) | ZIP 해제 완료, 안쪽 zip 도 같은 이름 폴더로 해제(zip 파일은 곁에 남음) |
| derived (cleanup) | `__MACOSX/`, `.DS_Store` 없음 |
| derived (변환) | DOC·PPT 파일 → DOCX·PPTX 변환 완료, 1:1 대응 |

## 스크립트

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/01_download_meeting.py` | FTP 스캔 + aria2c 다운로드 |
| `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/02_extract_meeting.py` | ZIP 해제 + Cleanup |
| `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/03_transform_meeting.py` | DOC → DOCX · PPT → PPTX 변환 |

### 다운로드 재실행과 파일 검증

 `01_download_meeting.py` 는 이어 받지 않는다(`--continue=false`). 이어 받기는 로컬에 남은 파일을 원격의 앞부분으로 여겨, 원격이 같은 이름으로 다시 만들어진 파일(회의 TDoc 목록 xlsx)이면 옛 판 앞부분과 새 판 나머지를 이어 붙이고 길이는 새 판과 같아진다.

**재다운로드 대상:** 받을 이름(로컬에 없거나 길이가 목록 크기 칸과 다르거나 `.aria2` 제어 파일이 남은 것)의 자리에 남은 바이트와 제어 파일을 실제 다운로드 전에만 지웁니다(dry-run에서는 보존). aria2c 실행 파일을 먼저 확인합니다. 받은 ZIP 형식 파일은 CRC를 확인하고, 깨진 판을 다시 받아 온전해지면 교체합니다. 다시 받은 판도 같은 바이트로 깨져 있으면 상류 판의 문제로 남기고, 바이트가 다른 실패 판만 지우고 실패로 끝냅니다.

**검증 범위:** ZIP 이 아닌 형식(PDF · 옛 Word · HTML)은 담긴 검사값이 없어 이 단계에서 판정하지 못한다.

**검사 도구:** 시험은 `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`, 회의 폴더에 남은 깨진 ZIP 형식 파일은 `scripts/common/data-integrity/check_meeting_archive_crc.py` 가 센다.

### 변환 프로세스와 제한 시간

 `03_transform_meeting.py` 는 DOC 갈래와 PPT 갈래 모두 변환마다 LibreOffice 사용자 프로필을 임시 폴더에 따로 준다(`-env:UserInstallation=`). 주지 않으면 같은 때 도는 다른 soffice 와 기본 프로필 하나를 함께 쓰는데, phase-0 변환기를 그렇게 작업자 여럿으로 돌렸을 때 stderr 없이 실패한 문서가 나왔다.

시간 초과 때는 프로세스 그룹째 끝낸다 — soffice 는 oosplash 아래에 soffice.bin 을 자식 프로세스로 띄우므로, 상위 프로세스만 종료하면 soffice.bin 이 남아 메모리를 계속 점유한다. 변환 제한 시간은 두 경로 모두 `SPECTRA_DOC_CONVERT_TIMEOUT`(기본 600초)이다.

## 입력 검사와 실패 처리

다운로드 URL은 해당 회의 URL 아래인지 확인하고, 디코딩한 경로의 상위 이동·절대 경로·개행·역슬래시·심볼릭 링크 외부 이탈을 거절합니다. 해제기는 source 디렉터리와 회의 이름을 확인하고 Report/Reports를 처리합니다. 변환기의 복사 대체 경로는 임시 파일 후 교체하여 기존 목적지와 inode를 공유하는 다른 파일을 보존합니다. PPT 성공은 종료 코드 0과 비어 있지 않은 산출 파일을 함께 요구합니다. 문서 변환 실패나 시간 초과가 한 건이라도 있으면 종료 코드 1을 반환해 다음 파이프라인 단계를 중단합니다.
