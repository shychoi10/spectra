# Phase-0, Step-1: Download RAN3 Meetings from 3GPP FTP

## Objective

3GPP FTP 서버에서 RAN3 회의 자료 원본 파일들을 다운로드

## Source

**FTP URL**: `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/`

**Structure**:
```
TSGR3_{N}/
├── Docs/           # TDoc 문서 (download)
├── Report/         # Meeting Report (download)
└── (others)        # Agenda, Invitation 등 (skip)
```

**RAN3 데이터 특성**:
- FTP 폴더명: `TSGR3_{N}`
- bis 접미사: 소문자 (`91bis`)
- 전자회의: `-e` 또는 `_e` 접미사 (예: `TSGR3_107_e`, `TSGR3_107bis_e`, `TSGR3_108-e`). 15개 폴더
- 취소 회의: `#107-cancelled` (당시 폴더에 TDoc List 파일 1개 관측)

## Target

**Meeting Range**: TSGR3_91 ~ TSGR3_130
- Rel-15 NR WI 시작: RAN3#95bis
- NR WI 이전 데이터: #91~#95a (5건, 보존)
- **기록된 범위**: 61 meetings

**Download Folders**: `Docs/`, `Report/` only

## 수집 경위

회의 목록 파일(`meeting_list.txt`)에 적힌 회의가 Phase-0 의 범위다. 수집기는 회의 폴더 이름을 짓지 않고 목록에 적힌 FTP 폴더 이름을 그대로 쓴다. 목록보다 뒤에 열린 회의는 Phase-10 의 `scripts/tsg/RAN/formal/RAN3/phase-10/data-collection/01_download_meeting.py` 가 같은 `source/` 폴더에 받는다.

목록의 61개 회의는 원격 서버에서 받은 것을 옮겨 왔다.

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN3/source/
├── TSGR3_91/
│   ├── Docs/
│   └── Report/
├── TSGR3_91bis/
...
├── TSGR3_130/
└── meeting_list.txt
```

## Report 파일 식별

저장된 RAN3 Report에서 관측한 파일명 패턴은 다음과 같다.

```
초기 (#91~#99): R3-NNNNNN.zip (TDoc 번호 형태)
후기 관측 (#127~): draft_ 접두사 없는 Meeting Report ZIP
Draft 표지: draft_MeetingReport_* 또는 draft_RAN3*Meeting_Report*
```

파일명·제출 이력으로 Report 후보를 찾고, 확정 상태는 회의 결정과 해당 원문 버전을 대조해 확인한다.

> 상세: `docs/tsg/build/phase-0/wg_report_naming_patterns.md` 참조

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| URL 수집 | `scripts/tsg/RAN/formal/RAN3/phase-0/meetings/collect_urls.py` | `Docs/` · `Report/` 를 하위 폴더까지 훑어 aria2c 입력 파일을 쓴다. 목록을 읽지 못한 폴더가 있으면 파일을 쓰지 않고 exit 1 |

받기와 CRC 확인은 [Step 1 공통 절차](../../../../build/phase-0/step_1_meetings.md)에 있다.

## Troubleshooting

### Issue: 전자회의 접미사 패턴 혼재
- **증상**: 전자회의 폴더의 접미사가 `-e`와 `_e`로 혼재
- **예시**: `TSGR3_107_e`, `TSGR3_107bis_e`, `TSGR3_108-e`
- **원인**: 3GPP FTP 서버의 폴더 명명 비일관성
- **대응**: 회의 목록 파일에 FTP 폴더 이름을 그대로 적는다. 수집기는 이름을 짓지 않는다
- **교훈**: FTP 패턴은 반드시 실데이터로 검증. 가정 금지

### Issue: TSGR3_107-cancelled
- **증상**: 취소된 회의의 FTP 폴더가 남아 있어 회의 수에 포함됨
- **원인**: 회의가 취소되어 자료가 나오지 않았지만 FTP 폴더는 남아 있음
- **해결**: 실질 회의에서 제외한다. 폴더에는 TDoc List 파일 1개만 있다
- **교훈**: 미팅 폴더 존재 ≠ 유효한 미팅. cancelled 키워드 체크 필요

## 회의 목록

- `data/corpus/tsg/RAN/formal/meetings/RAN3/source/meeting_list.txt` — Phase-0 범위의 회의 61개(취소된 #107 포함)
