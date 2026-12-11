# Phase-0, Step-1: Download RAN5 Meetings from 3GPP FTP

## Objective

3GPP FTP 서버에서 RAN5 회의 자료 원본 파일들을 다운로드

## Source

**FTP URL**: `https://www.3gpp.org/ftp/tsg_ran/WG5_Test_ex-T1/`

**Structure**:
```
TSGR5__{N}_{City}/
├── Docs/           # TDoc 문서 (download)
├── Report/         # Meeting Report (download)
└── (others)        # Agenda, Invitation 등 (skip)
```

**RAN5 FTP/파일명 규칙**:
- FTP 폴더명: `TSGR5__{N}_{City}` (도시명 포함)
- Double underscore: #100 이상은 `__` 사용 (예: `TSGR5__110_Gothenburg`). #99 이하는 단일 `_` (예: `TSGR5_76_Berlin`)
- 전자회의: `_Electronic` 접미사 (11개 폴더)
- 저장된 TDoc 번호 예: 6자리 (`R5-NNNNNN`); 신원은 공식 목록과 대조

## Target

**Meeting Range**: TSGR5_76_Berlin ~ TSGR5__110_Gothenburg
- Rel-15 NR WI 시작: RAN5#76
- NR WI 이전 데이터: 없음
- **기록된 범위**: 35 meetings

**Download Folders**: `Docs/`, `Report/` only

## 수집 경위

회의 목록 파일(`meeting_list.txt`)에 적힌 회의가 Phase-0 의 범위다. 수집기는 회의 폴더 이름을 짓지 않고 목록에 적힌 FTP 폴더 이름을 그대로 쓴다. 목록보다 뒤에 열린 회의는 Phase-10 의 `scripts/tsg/RAN/formal/RAN5/phase-10/data-collection/01_download_meeting.py` 가 같은 `source/` 폴더에 받는다.

목록의 35개 회의 중 #110 을 뺀 회의는 원격 서버에서 받은 것을 옮겨 왔고, #110 은 FTP 에서 다시 받았다.

## Output

```
data/corpus/tsg/RAN/formal/meetings/RAN5/source/
├── TSGR5_76_Berlin/
│   ├── Docs/
│   └── Report/
├── TSGR5_77_Reno/
...
├── TSGR5__110_Gothenburg/     # double underscore (#100+)
└── meeting_list.txt
```

## Report 파일 식별

저장된 RAN5 Report에서 관측한 파일명·재제출 패턴은 다음과 같다.

```
패턴: draft_R5-NNNNNN_RAN5#{N}_meeting_report_*.docx
저장된 관측: 34회의 중 33건이 draft_ 형태
연결 근거: draft_ Report가 다음 회의에 TDoc으로 재제출됨
          예: #108 draft_R5-255106 → #109 R5-255505_exR5-255106_meeting_report
          exR5- 접두사 = 이전 TDoc 이관 등록 단서
보조 자료: TdocList_master_local_R5#{N}_*.xlsx의 TDoc 목록
```

파일명·제출 이력으로 Report 후보를 찾고, 확정 상태는 회의 결정과 해당 원문 버전을 대조해 확인한다.

> 상세: `docs/tsg/build/phase-0/wg_report_naming_patterns.md` 참조

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| URL 수집 | `scripts/tsg/RAN/formal/RAN5/phase-0/meetings/collect_urls.py` | `Docs/` · `Report/` 를 하위 폴더까지 훑어 aria2c 입력 파일을 쓴다. 목록을 읽지 못한 폴더가 있으면 파일을 쓰지 않고 exit 1 |
| 누락 분석 | `scripts/tsg/RAN/formal/RAN5/phase-0/meetings/analyze_missing.py` | 입력 파일의 항목 중 받지 못했거나 받다 만 파일을 `urls_aria2_missing.txt` 에 쓰고 exit 1 |

받기와 CRC 확인은 [Step 1 공통 절차](../../../../build/phase-0/step_1_meetings.md)에 있다.

## Troubleshooting

### Issue: 폴더명에 도시 이름 포함 (RAN5 고유)
- **증상**: 다른 WG의 `TSGR{N}_{meeting_number}` 패턴으로 매칭 실패
- **원인**: RAN5는 폴더명에 도시명 포함 (예: `TSGR5_76_Berlin`, `TSGR5__110_Gothenburg`)
- **대응**: 회의 목록 파일에 도시명까지 포함한 FTP 폴더 이름을 그대로 적는다
- **교훈**: WG별 FTP 폴더 명명 규칙이 다름. 실데이터 기반 패턴 확인 필수

### Issue: Double underscore (#100 이상)
- **증상**: `TSGR5_100` 패턴으로 검색 시 폴더 찾을 수 없음
- **원인**: #100 이상은 `__` (double underscore) 사용 (예: `TSGR5__100`, `TSGR5__110_Gothenburg`)
- **대응**: 회의 목록 파일에 FTP 폴더 이름을 그대로 적는다
- **교훈**: 3GPP FTP 서버의 특이 패턴은 반드시 실데이터로 검증

### Issue: 전자회의 접미사 `_Electronic`
- **증상**: 일반적 `-e`/`_e` 패턴으로 전자회의 폴더 매칭 실패
- **원인**: RAN5는 `_Electronic` 접미사 사용 (11개 폴더)
- **대응**: 회의 목록 파일에 FTP 폴더 이름을 그대로 적는다
- **교훈**: 전자회의 폴더 패턴은 반드시 FTP 실데이터로 검증

### Issue: draft_ Report의 판본 확인
- **증상**: Report 파일 중 "Final" 키워드가 포함된 파일이 없어 완료 판정 불가
- **원인**: 저장된 34회의 중 33건이 draft_ 형태였다
- **확인**: `exR5-` 접두사의 재제출 문서와 원문 버전·회의 결정 대조
- **교훈**: Report 파일명만으로 Final 판정 불가. TDoc 재제출 패턴 확인 필요

### Issue: #110 빈 폴더
- **증상**: workspace-remote 이관 후 `TSGR5__110_Gothenburg/` 파일 0개
- **원인**: 이관 시점에 미발행 상태로 빈 디렉토리만 생성됨
- **해결**: FTP 에서 직접 다시 받음
- **교훈**: 이관 후 빈 폴더 점검 필요

### Issue: Meeting Report가 Docs/ 폴더에 존재 (Report/ 아님)
- **증상**: Report/ 폴더에 .htm(TdocList/Agenda)만 있고 Meeting Report .docx 없음
- **원인**: RAN5는 이전 미팅 Report를 다음 미팅의 TDoc으로 제출하는 관측 패턴. 예: #108 Report가 #109 Docs/에 `R5-255505_exR5-255106` 형태로 존재
- **해결**: Report 후보는 `Report/`와 `Docs/` 양쪽에서 찾고, 파일명과 보고서 본문의 회의 번호를 대조한다. 이름에 회의 번호가 없는 보고서는 본문·재제출 이력으로 식별한다.
- **교훈**: 보고서를 제출한 회의와 보고서가 다루는 회의를 구분하고, 원문과 재제출 근거로 대상을 정한다.

## 회의 목록

- `data/corpus/tsg/RAN/formal/meetings/RAN5/source/meeting_list.txt` — Phase-0 범위의 회의 35개
