# Phase-0, Step-1: 3GPP FTP에서 RAN1 회의 자료 받기

## 목표

3GPP FTP 서버에서 RAN1 회의 자료 원본 파일들을 다운로드

**첫 설치와 선택 회의 업무:** [설치 안내 5.1절](../../../../../common/process/internal_install_guide.md#51-대표-자료로-소량-구축을-검증한다)의
`--smoke`로 TS·TR·CR·회의 목록·TDoc·최종 회의록·메일의 대표 입력을 확인한다.
업무용 회의는 [TDoc 본문](../../../../../common/process/internal_install_guide.md#bounded-tdocs)의
`--data-kind tdoc` 또는 [최종 회의록의 결정](../../../../../common/process/internal_install_guide.md#bounded-reports)의
`--data-kind meetings`를 선택하고, `--build-mode bounded --scope RAN1 --meeting RAN1:실제폴더`와
프로필·자원 한도를 정한다. 같은 선택으로 미리보기와 설치 안내 6절의 준비를 마친 뒤 7절의 구축을 실행한다.

완료한 제한 TDoc 환경의 다음 회의는 [전용 추가 실행기](../../../../../common/process/internal_update_guide.md#14-회의tdoc-선택-구축에-다음-회의를-추가하기)로
계획·추가한다. 아래 절차는 원문 수집의 동작과 이전 수집 범위를 설명하며, 전체 업무 구축본의
회의 갱신은 [Phase-10 운영 절차](../../../../../common/process/internal_update_guide.md#2-회의-자료-갱신)를 따른다.

## 출처

**FTP 주소**: `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/`

**구조**:
```
TSGR1_{N}/
├── Docs/           # TDoc 문서 (download)
├── Report/         # Meeting Report (download)
└── (others)        # Agenda, Invitation, LS 등 (skip)
```

**RAN1 데이터 특성**:
- FTP 폴더명: `TSGR1_{N}`
- bis 접미사: `b` (`84b`)
- 전자회의: `-e` 또는 `_e` 접미사 (예: `TSGR1_100_e`, `TSGR1_101-e`, `TSGR1_104b-e`)

## 대상

**당시 회의 범위**: TSGR1_84 ~ TSGR1_123
- 당시에는 접미사와 상관없이 번호 범위 안의 폴더를 모두 받았다
- **당시 대상**: 회의 디렉터리 63개

**다운로드 폴더**: `Docs/`, `Report/` (하위 폴더 포함)

## 수집 경위

회의 목록 파일(`meeting_list.txt`)에 적힌 회의가 Phase-0 의 범위다. 수집기는 목록에 적힌 FTP 폴더 이름을 그대로 쓴다.
최초 범위는 설치 안내의 회의 선택으로 준비한다. 추가 회의는 위의 제한 TDoc 추가 실행기 또는
전체 업무 구축본의 Phase-10 경로로 반영하며, 각 경로의 초기 계약과 처리 이력을 유지한다.

처음 받을 때는 로컬에 있던 파일(약 6만 5천 개)에 더해 빠진 파일 55,559개를 aria2c 로 받았다. 그 뒤 FTP 와 파일 이름을 전수 대조해 TSGR1_98 · TSGR1_122b 의 빠진 파일을 보충했다(아래 Troubleshooting).

## 산출물

```
data/corpus/tsg/RAN/formal/meetings/RAN1/source/
├── TSGR1_84/
│   ├── Docs/
│   └── Report/
├── TSGR1_84b/
...
├── TSGR1_123/
└── meeting_list.txt
```

FTP 에서 비어 있는 회의 폴더 3개(`TSGR1_100b` · `TSGR1_101` · `TSGR1_102`)는 빈 `Docs/` · `Report/` 로 남아 있다. 자료는 같은 번호의 전자회의 폴더(`_e` · `-e`)에 있다. 지금의 수집기는 파일이 있는 자리만 입력 파일에 적으므로, 다시 받으면 빈 폴더는 생기지 않는다.

## 스크립트

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| URL 수집 | `scripts/tsg/RAN/formal/RAN1/phase-0/meetings/collect_urls.py` | `Docs/` · `Report/` 를 하위 폴더까지 훑어 aria2c 입력 파일을 쓴다. 목록을 읽지 못한 폴더가 있으면 파일을 쓰지 않고 exit 1 |

받기와 CRC 확인은 [Step 1 공통 절차](../../../../build/phase-0/step_1_meetings.md)에 있다. RAN1 에는 받은 파일과 입력 파일을 대조하는 스크립트가 없다. RAN4 · RAN5 의 `analyze_missing.py` 가 그 일을 한다.

## 문제 해결 기록

### 파일 수로 완료를 판정하면 빠진 파일을 놓친다
- **증상**: TSGR1_105-e 의 로컬 파일이 1,943개라 완료로 보였다
- **원인**: FTP 에는 2,080개가 있었다. 137개(7%)가 빠져 있었다
- **해결**: 파일 수가 아니라 FTP 의 파일 주소 하나하나를 로컬 경로와 대조한다
- **교훈**: 「파일 수가 충분하면 완료」 같은 기준을 쓰지 않는다

### TSGR1_98, TSGR1_122b 파일 누락
- **증상**: FTP 전수 대조에서 TSGR1_98에 11개, TSGR1_122b에 45개 파일 누락 발견
- **원인**: workspace-remote 이관 시 불완전 다운로드
- **해결**: FTP에서 보충 다운로드
- **교훈**: 이관 후 반드시 FTP 파일명 전수 대조 필요

### TSGR1_100 Report 위치
- **증상**: TSGR1_100/Report/가 비어있어 Final Report 없음으로 판단
- **원인**: RAN1#100은 대면 회의가 취소되고 전자회의로 대체되었다. 취소된 회의의 목록 디렉토리(`TSGR1_100`)와 대체 전자회의 디렉토리(`TSGR1_100_e`)를 구분하며, Report는 전자회의 쪽에서 확인한다. 회의 노드와 철회 TDoc의 처리 기준은 [Phase-1의 회의 신원 설명](../phase-1/README.md#ran1-데이터의-특징)을 따른다.
- **해결**: ontology/input에는 이미 TSGR1_100_e에서 배치됨
- **교훈**: Report 검색 시 _e 변형 폴더도 반드시 탐색

## 회의 목록

- `data/corpus/tsg/RAN/formal/meetings/RAN1/source/meeting_list.txt` — Phase-0 범위의 회의 63개
