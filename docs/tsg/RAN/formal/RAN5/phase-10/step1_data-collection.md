# 작업 1: Data Collection

새 회의의 원본을 내려받아 압축을 해제하고 DOC·PPT를 DOCX·PPTX로 변환한다. Phase-0과 같이 다운로드 원본은 `source/`, 압축 해제본과 변환본은 `derived/`에 보관한다.

RAN5의 FTP 경로와 다운로드·해제·변환 스크립트 세 개를 기준으로 절차를 설명한다. 회의별 수집 결과는 해당 실행 산출물로 확인한다.

## 단계

| 단계 | 내용 | 참조 | 산출물 |
|------|------|------|--------|
| 1-1 | FTP 다운로드 (Docs/ + Report/) | Phase-0 Step-1 | `data/corpus/tsg/RAN/formal/meetings/RAN5/source/TSGR5_{N}_{도시}/` |
| 1-2 | ZIP 해제 (안쪽 zip 재귀 해제) + Cleanup | Phase-0 Step-4, 5 | `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/TSGR5_{N}_{도시}/` |
| 1-3 | DOC→DOCX 변환 (LibreOffice headless) | Phase-0 Step-6 | `data/corpus/tsg/RAN/formal/meetings/RAN5/derived/TSGR5_{N}_{도시}/` |

## 다운로드 대상

- **소스**: `https://www.3gpp.org/ftp/tsg_ran/WG5_Test_ex-T1/TSGR5_{N}_{도시}/` (회의 100 이상은 밑줄 둘 — `TSGR5__100_Toulouse`)
- **폴더**: `Docs/`와 목록에서 발견한 `Report/`·`Reports/`를 사용합니다.
- **수집 깊이**: `Docs/`는 바로 아래 파일만 받습니다. 회의록 폴더(`Report/`·`Reports/`)는 바로 아래 파일과 한 단계 하위 폴더의 파일까지 받습니다. 그보다 깊은 폴더는 탐색하지 않습니다.
- **방법**: aria2c 또는 Python requests

## 검증 기준

| 항목 | 기준 |
|------|------|
| source | `TSGR5_{N}_{도시}/Docs/` + `Report/` 폴더 존재, 파일 수 > 0 |
| derived (해제) | ZIP 해제 완료, 안쪽 zip 도 같은 이름 폴더로 해제(zip 파일은 곁에 남음) |
| derived (cleanup) | `__MACOSX/`, `.DS_Store` 없음 |
| derived (변환) | DOC 파일 → DOCX 변환 완료, 1:1 대응 |

## 스크립트

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/01_download_meeting.py` | FTP 스캔 + aria2c 다운로드 |
| `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/02_extract_meeting.py` | ZIP 해제 + Cleanup |
| `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/03_transform_meeting.py` | DOC → DOCX · PPT → PPTX 변환 |

> 주의: `01_download_meeting.py` 는 이어 받지 않는다(`--continue=false`). 이어 받기는 로컬에 남은 파일을 원격의 앞부분으로 여겨, 원격이 같은 이름으로 다시 만들어진 파일(회의 TDoc 목록 xlsx)이면 옛 판 앞부분과 새 판 나머지를 이어 붙이고 길이는 새 판과 같아진다. 그래서 받을 이름(로컬에 없거나 길이가 목록 크기 칸과 다르거나 `.aria2` 제어 파일이 남은 것)의 자리에 남은 바이트와 제어 파일을 실행 전에 지우고, 받은 뒤에는 ZIP 형식 파일을 CRC까지 읽습니다. 깨진 판을 처음부터 다시 받아 온전하면 교체하고, 재수신 판도 깨졌지만 바이트가 같으면 원격 손상으로 남깁니다. 재수신 판이 다르거나 수신 실패이면 해당 이름을 지우고 실패로 둡니다. ZIP 이 아닌 형식(PDF · 옛 Word · HTML)은 담긴 검사값이 없어 이 단계에서 판정하지 못한다. 이 WG 에서는 `TSGR5__109_Dallas/Docs/TDoc_List_Meeting_RAN5#109.xlsx` 가 그렇게 깨진 채 남아 있었고(길이는 원격과 같고 앞 32 KiB 만 달랐다), 원격에서 처음부터 다시 받아 바꿨다. 시험은 `scripts/tsg/RAN/formal/common/phase-10/test_download_completeness.py`, 회의 폴더에 남은 깨진 ZIP 형식 파일은 `scripts/common/data-integrity/check_meeting_archive_crc.py` 가 센다.

> 주의: `03_transform_meeting.py` 는 DOC 갈래와 PPT 갈래 모두 변환마다 LibreOffice 사용자 프로필을 임시 폴더에 따로 준다(`-env:UserInstallation=`). 주지 않으면 동시에 실행 중인 다른 soffice 프로세스와 기본 프로필 하나를 함께 쓰는데, phase-0 변환기를 그렇게 작업자 여럿으로 돌렸을 때 stderr 없이 실패한 문서가 나왔다. 시간 초과 때는 프로세스 그룹째 끝낸다 — soffice 는 oosplash 아래에 soffice.bin 을 자식 프로세스로 띄우므로, 상위 프로세스만 종료하면 soffice.bin 이 남아 메모리를 계속 점유한다. 변환 제한 시간은 DOC·PPT 경로 모두 `SPECTRA_DOC_CONVERT_TIMEOUT`(기본 600초)이다.

## 현재 실행 계약

미리보기는 기존 파일·제어 파일을 지우지 않습니다. 실제 실행은 aria2c 존재를 먼저 확인하고, URL 및 디코딩한 상대 경로가 대상 회의와 목적지 안에 머무는지 검증합니다. 해제기는 축 레지스트리의 경로와 Report·Reports를 사용하며, Docs가 파일인 경우 오류로 종료합니다. 변환기는 공유 inode를 덮지 않고 임시 파일 교체로 복사하며, PPT는 종료 코드 0과 비어 있지 않은 산출물 모두를 요구합니다. 해제기는 Docs·Report·안쪽 ZIP의 실패 합계가 있으면 종료 코드 1을 반환하고, 변환기는 변환 실패나 시간 초과가 있으면 종료 코드 1을 반환합니다.
