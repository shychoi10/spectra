# Phase-0, Step-1: Download RAN2 Meetings from 3GPP FTP

## Objective

3GPP FTP 서버에서 RAN2 회의 자료 원본 파일들을 다운로드

## Source

**FTP URL**: `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/`

**Structure**:
```
TSGR2_{N}/
├── Docs/           # TDoc 문서 (download)
├── Report/         # Meeting Report (download)
└── (others)        # Agenda, Invitation 등 (skip)
```

**RAN2 데이터 특성**:
- FTP 폴더명: `TSGR2_{N}`
- bis 접미사: 소문자 (`93bis`)
- 전자회의: `-e` 또는 `_e` 접미사 (예: `TSGR2_109_e`, `TSGR2_110-e`)

## Target

**Meeting Range**: TSGR2_93 ~ TSGR2_132
- Rel-15 NR WI 시작: RAN2#97bis
- NR WI 이전 데이터: #93~#97a (4건, 보존)
- **기록된 범위**: 60 meetings

**Download Folders**: `Docs/`, `Report/` only

## 수집 경위

회의 목록 파일(`meeting_list.txt`)에 적힌 회의가 Phase-0 의 범위다. 수집기는 회의 폴더 이름을 짓지 않고 목록에 적힌 FTP 폴더 이름을 그대로 쓴다. 목록보다 뒤에 열린 회의는 Phase-10 의 `scripts/tsg/RAN/formal/RAN2/phase-10/data-collection/01_download_meeting.py` 가 같은 `source/` 폴더에 받는다.

목록의 60개 회의 중 #93~#131bis 는 원격 서버에서 받은 것을 옮겨 왔고, #132 는 FTP 에서 직접 받았다.

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN2/source/
├── TSGR2_93/
│   ├── Docs/
│   └── Report/
├── TSGR2_93bis/
...
├── TSGR2_131bis/
├── TSGR2_132/
└── meeting_list.txt
```

## Report 파일 식별

저장된 RAN2 Report에서 관측한 파일명 패턴은 다음과 같다.

```
패턴: R2-NNNNNNN.zip (TDoc 번호 형태)
후보 식별: Report 폴더의 TDoc ZIP. Skeleton_v*.docx는 Draft 표지.
예시: R2-2506702.zip (#131), R2-2500002.zip (#128)
```

이전 회의 Report를 다음 회의의 TDoc으로 등록하는 제출 이력이 있다. 파일명·ZIP 개수·제목의 Draft 표지는 Report 후보를 찾는 단서이며, 확정 상태는 회의 결정과 원문 버전을 대조해 확인한다.

> 상세: `docs/tsg/build/phase-0/wg_report_naming_patterns.md` 참조

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| URL 수집 | `scripts/tsg/RAN/formal/RAN2/phase-0/meetings/collect_urls.py` | `Docs/` · `Report/` 를 하위 폴더까지 훑어 aria2c 입력 파일을 쓴다. 목록을 읽지 못한 폴더가 있으면 파일을 쓰지 않고 exit 1 |

받기와 CRC 확인은 [Step 1 공통 절차](../../../../build/phase-0/step_1_meetings.md)에 있다.

## Troubleshooting

### Issue: 전자회의 접미사 패턴 혼동
- **증상**: "RAN2는 전자회의 접미사 없음"으로 잘못 판단
- **원인**: 초기 문서 작성 시 FTP 폴더를 전수 확인하지 않음
- **실제**: `-e`, `_e` 접미사가 당시 16개 폴더에 사용됨 (TSGR2_109_e, TSGR2_110-e 등)
- **교훈**: FTP 패턴은 반드시 실데이터로 검증. 가정 금지

### Issue: #132 빈 폴더
- **증상**: `data/corpus/tsg/RAN/formal/meetings/RAN2/source/TSGR2_132/` 폴더는 있지만 파일 0개
- **원인**: workspace-remote 이관 시 폴더 구조만 생성됨 (당시 미발행)
- **해결**: FTP에서 직접 다운로드 (1,389 files)
- **교훈**: 이관 후 빈 폴더 점검 필요

### Issue: TSGR2_125 파일 8건 누락
- **증상**: FTP 전수 대조에서 TSGR2_125 폴더에 8건 파일 누락 발견
- **원인**: workspace-remote 이관 시 불완전 다운로드
- **해결**: FTP에서 보충 다운로드
- **교훈**: 이관 후 FTP 파일명 전수 대조로 완전성 확인 필요

## 회의 목록

- `data/corpus/tsg/RAN/formal/meetings/RAN2/source/meeting_list.txt` — Phase-0 범위의 회의 60개
