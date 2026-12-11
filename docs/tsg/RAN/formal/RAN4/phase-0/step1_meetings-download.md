# Phase-0, Step-1: Download RAN4 Meetings from 3GPP FTP

## Objective

3GPP FTP 서버에서 RAN4 회의 자료 원본 파일들을 다운로드

## Source

**FTP URL**: `https://www.3gpp.org/ftp/tsg_ran/WG4_Radio/`

**Structure**:
```
TSGR4_{N}/
├── Docs/           # TDoc 문서 (download)
├── Report/         # Meeting Report (download)
├── Reports/        # 추가 Meeting Report 경로 (download)
└── (others)        # Agenda, Invitation 등 (skip)
```

**RAN4 FTP 특성**:
- FTP 폴더명: `TSGR4_{N}`
- Bis 접미사: 첫 글자 대문자 (`78Bis`, `92Bis`)
- 전자회의: `-e` 또는 `_e` 접미사 (16개 폴더). `-bis-e` 혼합 패턴도 존재

## Target

**Meeting Range**: TSGR4_78 ~ TSGR4_117
- Rel-15 NR WI 시작: RAN4#83
- NR WI 이전 데이터: #78~#82 (5건, 보존)
- **기록된 범위**: 61 meetings

**Download Folders**: `Docs/`, `Report/`, `Reports/`

## 수집 경위

회의 목록 파일(`meeting_list.txt`)에 적힌 회의가 Phase-0 의 범위다. 수집기는 회의 폴더 이름을 짓지 않고 목록에 적힌 FTP 폴더 이름을 그대로 쓴다. 목록보다 뒤에 열린 회의는 Phase-10 의 `scripts/tsg/RAN/formal/RAN4/phase-10/data-collection/01_download_meeting.py` 가 같은 `source/` 폴더에 받는다.

목록의 61개 회의 중 #117 을 뺀 회의는 원격 서버에서 받은 것을 옮겨 왔고, #117 은 FTP 에서 다시 받았다.

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN4/source/
├── TSGR4_78/
│   ├── Docs/
│   └── Report/
├── TSGR4_78Bis/
...
├── TSGR4_117/          # FTP 에서 다시 받음
└── meeting_list.txt
```

## Report 파일 식별

저장된 RAN4 Report에서 관측한 파일명 패턴은 다음과 같다.

```
초기 (#78~#96): R4-NNNNNNN.zip (TDoc ZIP)
COVID (#97~#99): MeetingReport__날짜.zip/.docx ("Draft" 미포함)
Draft 표지: DraftMeetingReport__*, Draft_RAN4*, Skeleton*
```

파일명·제출 이력으로 Report 후보를 찾고, 확정 상태는 회의 결정과 해당 원문 버전을 대조해 확인한다.

> 상세: `docs/tsg/build/phase-0/wg_report_naming_patterns.md` 참조

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| URL 수집 | `scripts/tsg/RAN/formal/RAN4/phase-0/meetings/collect_urls.py` | `Docs/` · `Report/` 를 하위 폴더까지 훑어 aria2c 입력 파일을 쓴다. 회의록 폴더는 `Report/` 와 `Reports/` 를 함께 본다. 목록을 읽지 못한 폴더가 있으면 파일을 쓰지 않고 exit 1 |
| 누락 분석 | `scripts/tsg/RAN/formal/RAN4/phase-0/meetings/analyze_missing.py` | 입력 파일의 항목 중 받지 못했거나 받다 만 파일을 `urls_aria2_missing.txt` 에 쓰고 exit 1 |

받기와 CRC 확인은 [Step 1 공통 절차](../../../../build/phase-0/step_1_meetings.md)에 있다.

## Troubleshooting

### Issue: 전자회의 접미사 패턴 혼재
- **증상**: 전자회의 폴더의 접미사가 `-e`와 `_e`로 혼재, `-bis-e` 혼합도 존재
- **원인**: 3GPP FTP 서버의 폴더 명명 비일관성
- **대응**: 회의 목록 파일에 FTP 폴더 이름을 그대로 적는다. 수집기는 이름을 짓지 않는다
- **교훈**: FTP 패턴은 반드시 실데이터로 검증. 가정 금지

### Issue: Bis 첫 글자 대문자 접미사
- **증상**: 소문자 bis 패턴을 적용하면 Bis 폴더 매칭 실패
- **원인**: RAN4의 관측 폴더는 첫 글자가 대문자인 `Bis` 사용
- **대응**: 회의 목록 파일에 FTP 폴더 이름을 그대로 적는다
- **교훈**: Bis 접미사 규칙은 실데이터로 검증. 하드코딩 금지

### Issue: TSGR4_117 빈 폴더
- **증상**: `TSGR4_117/` 폴더는 있지만 파일 0개
- **원인**: 원격 서버에서 옮겨 올 때 회의 자료가 아직 나오지 않아 빈 `Docs/` · `Report/` 폴더만 생김
- **해결**: FTP 에서 직접 다시 받음
- **교훈**: 옮겨 온 뒤 최신 회의는 FTP 와 파일 목록을 대조한다

## 회의 목록

- `data/corpus/tsg/RAN/formal/meetings/RAN4/source/meeting_list.txt` — Phase-0 범위의 회의 61개
