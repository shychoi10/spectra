# 작업 1: Data Collection (RAN3)

Phase-0 프로세스를 RAN3 신규 미팅에 적용한다. 다운로드 원본은 `source/`, 압축 해제본과 변환본은 `derived/`에 보관한다. RAN1과 동일한 3단계 파이프라인을 사용하되, FTP 경로(WG3_Iu)와 파일 네이밍(TSGR3_*, R3-\d{6}) 규칙만 RAN3 전용으로 분기한다.

## 단계

| 단계 | 내용 | 참조 | 산출물 |
|------|------|------|--------|
| 1-1 | FTP 다운로드 (Docs/ + Report/) | Phase-0 Step-1 | `data/corpus/tsg/RAN/formal/meetings/RAN3/source/TSGR3_{N}/` |
| 1-2 | ZIP 해제 (안쪽 zip 재귀 해제) + Cleanup | Phase-0 Step-4, 5 | `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/TSGR3_{N}/` |
| 1-3 | DOC→DOCX 변환 (LibreOffice headless) | Phase-0 Step-6 | `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/TSGR3_{N}/` |

## 다운로드 대상

- **소스**: `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/TSGR3_{N}/`
- **폴더**: `Docs/`와 원격 목록에서 찾은 `Report/`·`Reports/`를 처리합니다. 추출과 TDoc 목록 후보 탐색에서도 두 이름을 처리합니다.
- **수집 깊이**: `Docs/`는 바로 아래 파일만 받습니다. 회의록 폴더(`Report/`·`Reports/`)는 바로 아래 파일과 한 단계 하위 폴더의 파일까지 받습니다. 그보다 깊은 폴더는 탐색하지 않습니다.
- **방법**: 목록은 Python requests로 읽고 파일은 aria2c로 받습니다.
- **규모**: RAN3는 회의당 수백 ~ 1천 수준의 TDoc ZIP

## RAN3 고유 사항

| 항목 | 값 |
|------|-----|
| FTP base_url | `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/` |
| 회의 폴더 판별 | `TSGR3_` 접두사 + `normalize_meeting_id()` 수용 (bis 3변종 `bis`, `Bis`, `-bis` 모두 통과) |
| TDoc 번호 패턴 | `R3-\d{6}` (6자리 숫자, RAN1은 R1-\d{7}) |
| canonical meetingId | `RAN3#{숫자}[bis]` (예: RAN3#99bis, RAN3#127bis) |

### canonical 정규화 (Spec §2.3 D-3 확장)

RAN3는 bis 표기가 과거 회의마다 상이하여 ChangeDetector에서 3변종 모두 canonical로 통일:

| FTP 폴더 | canonical |
|---------|-----------|
| TSGR3_99bis | RAN3#99bis |
| TSGR3_121-bis | RAN3#121bis |
| TSGR3_114bis-e | RAN3#114bis |

## 검증 기준

| 항목 | 기준 |
|------|------|
| source | `TSGR3_{N}/Docs/` + `Report/` 폴더 존재, 파일 수 > 0 |
| derived (해제) | ZIP 해제 완료, 안쪽 zip 도 같은 이름 폴더로 해제(zip 파일은 곁에 남음) |
| derived (cleanup) | `__MACOSX/`, `.DS_Store` 없음 |
| derived (변환) | DOC 파일 → DOCX 변환 완료, 1:1 대응 |

## 스크립트

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/01_download_meeting.py` | FTP 스캔 + aria2c 다운로드 |
| `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/02_extract_meeting.py` | ZIP 해제 + Cleanup |
| `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/03_transform_meeting.py` | DOC → DOCX · PPT → PPTX 변환 |

### 다운로드 재실행과 파일 검증

 `01_download_meeting.py` 는 이어 받지 않는다(`--continue=false`). 이어 받기는 로컬에 남은 파일을 원격의 앞부분으로 여겨, 원격이 같은 이름으로 다시 만들어진 파일(회의 TDoc 목록 xlsx)이면 옛 판 앞부분과 새 판 나머지를 이어 붙이고 길이는 새 판과 같아진다.

**재다운로드 대상:** 받을 이름(로컬에 없거나 길이가 목록 크기 칸과 다르거나 `.aria2` 제어 파일이 남은 것)의 자리에 남은 바이트와 제어 파일을 실행 전에 지우고, 받은 뒤에는 ZIP 형식 파일(xlsx · docx · zip)을 `damaged_archives` 로 CRC 까지 읽어 깨진 것을 지우고 실패로 끝낸다.

**검증 범위:** ZIP 이 아닌 형식(PDF · 옛 Word · HTML)은 담긴 검사값이 없어 이 단계에서 판정하지 못한다. 이 WG 에서는 `TSGR3_130/Docs/TDoc_List_Meeting_RAN3#130.xlsx` 가 그렇게 깨진 채 남아 있었고(원격보다 132 바이트 짧고 `xl/worksheets/sheet1.xml` 의 CRC 가 맞지 않음), 원격에서 처음부터 다시 받아 바꿨다.

**검사 도구:** 시험은 `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`, 회의 폴더에 남은 깨진 ZIP 형식 파일은 `scripts/common/data-integrity/check_meeting_archive_crc.py` 가 센다.

### 변환 프로세스와 제한 시간

 `03_transform_meeting.py` 는 DOC 갈래와 PPT 갈래 모두 변환마다 LibreOffice 사용자 프로필을 임시 폴더에 따로 준다(`-env:UserInstallation=`). 주지 않으면 같은 때 도는 다른 soffice 와 기본 프로필 하나를 함께 쓰는데, phase-0 변환기를 그렇게 작업자 여럿으로 돌렸을 때 stderr 없이 실패한 문서가 나왔다.

시간 초과 때는 프로세스 그룹째 끝낸다 — soffice 는 oosplash 아래에 soffice.bin 을 자식 프로세스로 띄우므로, 상위 프로세스만 종료하면 soffice.bin 이 남아 메모리를 계속 점유한다. 변환 제한 시간은 두 경로 모두 `SPECTRA_DOC_CONVERT_TIMEOUT`(기본 600초)이다.

## 파일 이동·정규화 규칙

Task 1 완료 시점에 `data/corpus/tsg/RAN/formal/meetings/RAN3/derived/TSGR3_{N}/Report/` 내의 핵심 산출물 2개를 Phase-1/2 RAN3 입력 디렉토리로 복사한다. 이 단계는 Meeting Pipeline(`meeting_pipeline.py`)이 수행하지만, 원본 파일 확보 자체는 Task 1 책임.

| 소스 | 대상 | 네이밍 규칙 |
|------|------|------------|
| `Report/TDoc_List_Meeting_*.xlsx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/TDoc_List/` | `TDoc_List_TSGR3_{N}.xlsx` |
| `Report/Final_*report_*.docx` | `ontology/input/tsg/RAN/formal/meetings/RAN3/Final_Report/` | `Final_Report_RAN3-{N}.docx` |

TDoc_List는 동일 회의에 대해 interim/final 여러 버전이 있을 수 있으며, Meeting Pipeline의 `_find_tdoc_list()`가 `(final)` 접미사를 우선 탐지. Final Report는 `.docx`·`.DOCX` 대소문자 모두 `suffix.lower()`로 매칭.

## 오류 처리

| 오류 유형 | 감지 지점 | 복구 전략 |
|----------|----------|----------|
| FTP 404 / 접속 실패 | 1-1 download | 재시도 + 사용자 보고 |
| ZIP corrupt | 1-2 extract | 개별 파일 실패 기록, 나머지 계속 진행 |
| LibreOffice 변환 실패 | 1-3 transform | `transform_fail` 카운터 증가, DOCX 사본 경로는 skip |
| 받다 만 파일(0바이트 포함) | 1-1 download 시작 전 · 종료 후 | 시작 전: 길이가 FTP 목록 크기 칸과 어긋나면 지우고 다시 받음. 종료 후: 목록 길이대로 없는 파일이 남으면 실패로 끝냄 |

## 멱등성

동일 회의를 재실행하면 `source/` 에 이미 있는 파일 가운데 `.aria2` 제어 파일이 없고 길이가 FTP 목록의 크기 칸과 맞는 것은 다시 받지 않는다(HEAD 요청은 하지 않는다. 크기 칸을 읽지 못한 파일은 제어 파일 유무로만 판정한다). 그 밖의 이름은 남은 바이트를 지우고 처음부터 받는다. `derived/`는 이미 풀린 zip 을 다시 풀지 않되 그 자리의 안쪽 zip 은 다시 보고, 기존 DOCX 존재 시 변환을 스킵한다. 폴더나 산출물의 존재만으로 부분 실패 복구를 보장할 수는 없습니다. 이번 검토에서는 실제 수집·해제·변환을 재실행하지 않았습니다.

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/new_meeting_update.md)
- [Step-2: Config System](step2_config-system.md)

## 수정 후 검증 범위

다운로드 `--dry-run`은 부족한 파일과 `.aria2` 제어 파일을 지우지 않습니다. 실제 다운로드는 aria2c가 있는지 먼저 확인하고 기존 파일을 제거합니다. URL을 디코딩한 상대 경로와 심볼릭 링크 목적지가 해당 회의 폴더 안인지 확인합니다. 추출·변환 CLI는 회의 폴더 이름 하나만 받으며, 파일을 디렉토리로 순회하지 않도록 확인합니다. PPT 변환 성공은 종료 코드 0과 비어 있지 않은 산출 파일을 모두 요구합니다. 운영 입력과 코퍼스를 변경하는 main은 실행하지 않았습니다.
