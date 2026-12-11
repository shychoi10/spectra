# 프로젝트 구조 & 관리·유지보수 철학 (Single Source of Truth)

> 이 문서는 **이 프로젝트의 유일한 디렉토리 구조 기준이자 관리·유지보수 철학의 정본**이다.
> 모든 스크립트, 도구, 자동화는 여기에 정의된 경로만 사용하고,
> 새로운 데이터/스크립트/문서 추가 시 이 구조와 철학을 반드시 따른다.

여기서 프로젝트 루트는 SPECTRA의 `scripts/common/corpus-collection/`입니다. 아래 `src/`, `data/`, `logs/`는 이 하위 프로젝트를 기준으로 하며, 저장소 전체 규칙은 SPECTRA 루트 `CLAUDE.md`를 따릅니다.

## 한눈에 보기

3GPP NR(Rel-15+) 표준화 활동 데이터를 **4개 카테고리 × WG**로 수집·관리한다.

- **카테고리**: `emails`(ETSI 메일링 리스트) · `meetings`(TDoc+회의록) · `change-requests`(CR) · `specs`(TS/TR release별 최종본)
- **WG**: RAN1-5 · TSG_RAN(plenary)
- **데이터 2계층**: `data_raw`(원본 SoT) + `data_processed`(파이프라인 산출물, **절대 삭제 금지**)
- **자동 실행기**: cron 등록용 스크립트 3종 (등록 여부는 미확인) (매일 ETSI 재크롤, 매주 portal 재크롤, 매주 무결성 audit)

## 구조 핵심 원칙

1. **단일 트리**: 데이터/로그/스크립트는 `workspace/` 한 곳에만. `plenary/` 같은 별도 루트 없음.
2. **3단계 계층**: `{category}/{tsg_group}/{WG}/...`
   - category: 데이터 종류 (`emails`, `meetings`, `change-requests`, `specs`)
   - tsg_group: TSG 그룹 (`tsg_ran`, `plenary`)
   - WG: 워킹 그룹 키
   - category-first 인 이유: WG 횡단 작업(검증·통계·cron)이 glob 한 줄로 가능해야 하기 때문.
3. **NR-only**: 수집 범위는 NR(Rel-15+)이며, 이메일의 WG별 시작 아카이브와 미팅 번호 기준은 아래 데이터 단위 규약을 따른다 (COLLECTION_RULES.md 절대 규칙 1).
4. **수집 완료 판정**: 선택한 범위의 목록을 FTP·포털 원문과 전수 비교해 완료 판정. 소량 설치·기능 검증은 정한 입력 범위와 결과를 별도로 기록 (절대 규칙 2)
5. **Specs는 release별 최종 버전** (절대 규칙 3): spec당 Rel-15 이후 각 release의 최종본 1개씩. `{spec}/Rel-NN/{spec}-{ver}.zip`. release 내부 minor 히스토리는 X.
6. **Meetings는 Docs/와 Report/만** (절대 규칙 4):
   - ✅ `<meeting>/Docs/*.zip` + `<meeting>/Report/*` (정식 보고서 보존, 초안·중간본 분류는 [운영 가이드](cleanup-guide.md) §6c)
   - ❌ `Report/History`, `Report/Archive`, `Report/Reports` (옛 draft 이력 — 받았으면 즉시 삭제)
   - ❌ `Inbox`, `templates`, `invitation`, `agenda`, `LSin`, `LSout`, `Tdoclist`, `Index` 등 비대상

## 관리·유지보수 철학

위 구조를 지탱하는 운영 원칙. 산재한 규칙들이 "왜 그렇게 되어 있는가"에 대한 답이다.

### 1. 원본 데이터의 보존 원칙 — data_raw는 서버 미러

- `data_raw`에는 FTP/포탈에서 받은 원본(ZIP/docx/json/csv truth)만 둔다. 가공물·압축 해제 결과를 raw 트리에 섞지 않는다.
- 파생 계층은 **역할과 재생성 비용**으로 구분한다. `data_processed`는 수집·정제 결과를 사용 코드에게 제공하는 보존 대상이다. 압축 해제본은 원본에서 재생성할 수 있는 캐시로, 필요 시 `src/scripts/extract/`로 `data_extracted`에 만들고 용도가 끝나면 정리한다. 소요 시간은 입력 규모와 실행 환경에서 측정한다.

### 2. 규칙은 문서가 아니라 코드로 강제한다

- 절대 규칙은 사람의 기억이 아니라 스크립트가 지킨다: Report/ 분류는 `meetings/clean_report_dirs.py`, 완전성은 `verify_*` 시리즈, 카테고리 횡단 무결성은 `audit/`.
- 사람이 잊어도 cron(매일 ETSI 06:00, 매주 portal 일 02:00, 매주 audit 일 04:00)이 신규 보충과 검증을 반복한다. 단계별 실패 기록과 재시도 경로가 있지만 쓰기 작업 전체의 원자성이나 멱등성을 보장하지는 않는다. 실제 등록과 시간대는 수집 PC에서 확인한다.

### 3. 완료 판정은 전수 비교로만

- 선택한 범위의 수집 완료는 FTP·포털 원문 목록과 전수 대조한 결과로 판정한다. 소량 설치·기능 검증은 검증한 입력 범위와 결과를 명시한다.
- 수집 완료를 목표로 하는 범위 안에서 누락을 보강한다. CR은 `03b`→`04b`, specs는 `verify_completeness_all`·`sweep_new_specs`·`collect_release_finals`로 연결한다. 현재 meetings 전용 누락 보강기는 이 트리에 없다.

### 4. 검증 도구 자체를 의심한다

- 검증기가 틀리면 "이상 없음"이 가장 위험한 결과다. 검증 오류 사례 10종(인코딩 복구 위장, 비버전 접미사를 release로 오인 등)을 [cleanup-guide.md](cleanup-guide.md)에 축적했고, 새 검증/복구 도구는 그 self-review 체크리스트를 통과해야 한다.
- **비슷해 보여도 의미가 다르면 통합하지 않는다**: 검증 도구의 무리한 일반화는 조용한 false positive를 만든다.

### 5. SoT는 단 하나, 중복 기재 금지

- 같은 정보는 한 곳에만 둔다:
  | 정보 | SoT |
  |---|---|
  | 구조·철학 | 이 문서 |
  | 데이터 현황 수치 | [data-status-report.md — 현재 수집 범위 검증](cleanup-guide.md) |
  | 변경 이력 | [changelog.md — 현재 수집·검증 절차](cleanup-guide.md) |
  | 운영 규칙·검증 도구·false-positive 패턴 | [cleanup-guide.md](cleanup-guide.md) |
  | 경로 계산 코드 | `src/scripts/emails/common.py` |
  | Spec 카탈로그 | `data/data_raw/specs/{spec_master_list,spec_release_index}.csv` |
- 중복은 반드시 stale을 낳는다 (README에 수치를 중복 기재했다가 실제로 stale 사고가 났음 → 이후 수치는 링크로만).

### 6. 파일은 제자리에, 무단 증식 금지

- 루트에는 표준 메타 파일 5종만: `COLLECTION_RULES.md`·`README.md`·`pyproject.toml`·`uv.lock`·`.gitignore`.
- 배치: 재사용 스크립트 → `src/scripts/{cat}/`, **일회성·임시 → `/tmp/`만**, 로그 → WG 단위는 `logs/{cat}/{tsg}/{WG}/`·복수 WG/파이프라인 수준은 `logs/{cat}/` 직하·교차 감사는 `logs/audit/`, 문서 → `docs/`. truth 스냅샷/백업은 data_raw에 두지 않고 `logs/{cat}/`에 gzip.
- 새 `.md`/`.py`는 재사용 가치가 있거나 사용자 요청이 있을 때만 만든다. 상태·이력·세션 연속성을 위한 임시 문서(SESSION_HANDOFF류)는 만들지 않는다.
- 명명: docs는 `lowercase-kebab-case`, 코드·로그·데이터 메타는 `lowercase_snake_case` (3GPP 식별자 `RAN1` 등 대문자는 예외). 시점 산출물 로그·감사(`logs/{cat}/` 직하·`logs/audit/`·`logs/cron/`)는 `{작업}_{범위}_{YYYYMMDD_HHMMSS}.{log|json|jsonl|txt|csv}[.gz]`, WG 디렉토리의 덮어쓰기 현행 상태 파일은 고정명+확장자 (상세 → [cleanup-guide.md](cleanup-guide.md) §6b). 버전 접미사(`_v1`·`_final` 등) 금지 — 이력은 changelog. "마지막 갱신" 날짜 헤더는 현황 스냅샷 문서(data-status-report)만.
- 스크립트 명명: 파이프라인 단계는 `NN[b]_동사구[_tsg].py` (번호=실행 순서·카테고리 내 유일, `b`=보강 변형, TSG 접미사는 `_ran` 단수), 상시 도구는 `동사_목적어.py`(번호 없음), 오케스트레이터는 `run_*`, 공용 모듈은 `*common.py` (상세 → [cleanup-guide.md](cleanup-guide.md) §6b).
- 규약 준수는 코드로 강제: `src/scripts/audit/verify_workspace_conventions.py` (주간 audit cron 편입) — 루트 화이트리스트·배치·명명·접미사를 자동 검사.

### 7. 보존 근거와 역할을 확인한 뒤 단계적으로 정리

- 수집 하위 프로젝트는 SPECTRA 저장소 안에 있으며, 원본 데이터와 로그의 복원 가능 여부는 각 파일의 실제 추적·보관 상태에 달려 있다. 삭제 전에 사용 코드·의존성(cron, 파이프라인, docs 참조)과 보존 근거를 확인하고, 불필요함이 확인된 파일만 삭제한다.
- pre-NR 등 수집 범위 밖의 자료는 사용 코드·보존 근거를 확인한 뒤 수집 규칙에 따라 정리한다. Report는 [cleanup-guide.md](cleanup-guide.md) §6c의 분류를 따른다. 정식 보고서가 없으면 최신 초안을 남기고, 최신 순위를 확정하지 못하면 후보를 보존하며, 중간 기록만 있으면 모두 보존한다. 격리는 보존 가치 판단을 유보한 자료에 사용한다.
- `data_processed`는 어떤 정리 작업에서도 대상이 아니다 (절대 삭제 금지).

### 8. 변경은 changelog에, 문서는 코드와 함께 움직인다

- 구조·정책·대규모 데이터 변경은 [changelog.md — 현재 수집·검증 절차](cleanup-guide.md) 1엔트리 + 영향받는 docs 동기화까지가 하나의 작업 단위다.
- docs가 참조하는 스크립트 경로는 항상 실존해야 한다 — 대규모 정리 후에는 docs 전체의 경로 참조 실존 여부를 전수 검증한다.

## WG 키 → TSG 그룹 매핑

| TSG 그룹 | WG 키 |
|----------|------|
| `tsg_ran` | RAN1, RAN2, RAN3, RAN4, RAN5 |
| `plenary` | TSG_RAN |

## 표준 디렉토리 트리

```
workspace/
├── COLLECTION_RULES.md                     # 수집 하위 프로젝트 규칙
├── README.md
├── pyproject.toml / uv.lock / .gitignore
│   # 루트는 위 표준 메타 파일 5종만 (카탈로그 CSV는 data/data_raw/specs/ 로)
│   # 별도 프로젝트에는 이 디렉토리 구조와 규칙을 적용하지 않음
│
├── src/                          # 모든 스크립트
│   └── scripts/
│       ├── emails/               # WG 통합 (수집 01-03·07, 검증 04, 처리 06·08·09 — 05는 결번)
│       │   ├── common.py         # 경로 헬퍼 SoT (data_raw_path/data_processed_path/log_path/get_tsg_group)
│       │   ├── 01_crawl_archives.py ~ 09_link_thread_attachments.py
│       │   ├── run_pipeline.py                # 전체 파이프라인 오케스트레이터
│       │   ├── verify_emails_etsi.py          # ETSI listserv archive 정합성 검증
│       │   └── retry_{until_done,attachments}.sh
│       ├── meetings/
│       │   ├── ran_common.py
│       │   ├── ran{2-5}/                      # 각 collect_urls.py (ran4·5는 analyze_missing.py 동반)
│       │   └── clean_report_dirs.py           # Report/ 절대규칙4 코드 강제 (weekly_audit 편입)
│       ├── change-requests/
│       │   ├── 01_crawl_portal_ran.py
│       │   ├── 02_classify_and_distribute_ran.py
│       │   ├── 03_generate_download_list_ran.py
│       │   ├── 03b_generate_missing_download_list.py    # truth 직접 비교 누락 검출
│       │   ├── 04_download_with_aria2c_ran.py
│       │   ├── 04b_download_missing.py                  # 03b 결과 → aria2c
│       │   └── verify_pipeline_integrity.py             # CR 보존·3,000캡·신선도 (weekly recrawl 편입)
│       ├── specs/
│       │   ├── collect_release_finals.py      # 수집기 (release별 최종본, 절대규칙3)
│       │   ├── run_all_release_finals.sh      # 전 WG 연쇄 수집
│       │   ├── verify_release_finals.py       # WG 단위 검증
│       │   ├── verify_completeness_all.py     # FTP 전수 완전성 대조 (절대규칙2)
│       │   ├── sweep_new_specs.py             # 카탈로그 sweep (master 부재 신규 spec 포착)
│       ├── audit/                # 카테고리 횡단 무결성 (cron weekly_audit가 부른다)
│       │   ├── audit_all_files.py             # CR/Meeting/Spec/Email 무결성 전수
│       │   └── verify_workspace_conventions.py  # 배치·명명 규약 코드 강제
│       ├── survey/               # 통독 조사의 잔존 부품 (조사 본체는 docs/survey-report.md)
│       │   └── top_specs.py                   # CR 상위 spec 집계 — CR과 spec 표제·수치 조사 및 JSON 보고서 출력
│       ├── extract/              # ZIP 압축 해제 (on-demand, WG 전체) — 상시 보관은 폐지됨
│       │   ├── extract_common.py              # 공통 로직 (경로·병렬·재귀)
│       │   ├── 01_extract_all_specs.py / 02_extract_all_crs.py / 03_extract_all_meetings.py / run_all.py
│       │   ├── extract_nested_zips.py / delete_extracted_nested_zips.py / retry_failed.py
│       │   └── verify_all.py / verify_nested_zips.py
│       └── cron/                 # 정기 자동화 (daily_etsi·weekly_portal·weekly_audit)
│
├── logs/                         # 모든 로그
│   ├── emails/{tsg_group}/{WG}/
│   ├── meetings/{tsg_group}/{WG}/
│   ├── change-requests/{tsg_group}/{WG}/
│   ├── specs/{tsg_group}/{WG}/
│   ├── audit/                    # 감사 산출물
│   └── cron/runs/                # cron run별 결과 (cleanup-guide.md §9 참조)
│
├── docs/                         # 프로젝트 문서
│   ├── README.md                 # 메인 인덱스
│   ├── directory-structure.md    # ← 이 파일 (구조·철학 SoT)
│   ├── data-status-report.md     # 과거 데이터 현황 기록
│   ├── changelog.md              # 변경 이력
│   ├── cleanup-guide.md          # 운영 규칙 + 검증 도구 + cron 자동화(§9) + 압축 해제(§10)
│   ├── emails.md                 # 이메일 수집 가이드 (universal)
│   ├── survey-report.md          # 과거 데이터 조사 기록
│   ├── tsg_ran/                  # TSG RAN 가이드
│   │   ├── README.md
│   │   ├── meetings.md
│   │   └── change-requests.md
│   ├── plenary/                  # 본회의 가이드
│   └── specs/                    # Specs 수집 가이드
│       ├── README.md
│       ├── release-aware-collection.md   # Specs 수집·검증 가이드 (SoT)
│       └── plenary/  (예약)
│
└── data/                         # 모든 데이터
    ├── data_raw/                 # 원본 (FTP/포탈에서 받은 그대로) — SoT
    │   ├── emails/
    │   │   └── {tsg_group}/{WG}/
    │   │       ├── archives.jsonl
    │   │       ├── message_index.jsonl
    │   │       ├── messages/{archive_code}/{msg_id}.json
    │   │       └── attachments/{archive_code}/{msg_id}/{filename}
    │   ├── meetings/
    │   │   └── {tsg_group}/{WG}/{MEETING_CODE}/
    │   │       ├── Docs/*.zip              # TDoc 파일들 (필수)
    │   │       └── Report/*                # 정식 보고서 보존·초안 분류 (§6c 규칙)
    │   ├── change-requests/
    │   │   ├── portal_data_all_ran.json      # CR truth (release 키; cr_list.csv는 파생)
    │   │   └── {tsg_group}/{WG}/
    │   │       ├── {Release}/{metadata|wg_docs|TSG}/         # 정상 위치
    │   │       └── _legacy_archive_YYYYMMDD/  (옛 분류 잔재 격리, 보존가치만)
    │   └── specs/
    │       ├── spec_master_list.csv       # 전체 NR Spec 마스터 카탈로그 (CR truth와 동일 패턴)
    │       ├── spec_release_index.csv     # release별 spec 최종본 인덱스 (spec×release)
    │       └── {tsg_group}/{WG}/
    │           └── {spec_number}/Rel-NN/{spec}-{version}.zip # release별 최종본 (Rel-15 이후 각 1개)
    │
    └── data_processed/           # 파이프라인 산출물 (절대 삭제 금지)
        └── (같은 구조)
        # 예: data_processed/emails/{tsg_group}/{WG}/threads/...

# data_extracted/ 는 폐지됨 (raw에서 재생성 가능한 캐시였음 → 삭제).
# 압축 해제가 필요하면 src/scripts/extract/ 로 data/data_extracted/에 on-demand 재생성한다.
```

## 절대 금지 (Anti-patterns)

| 잘못된 경로 | 올바른 경로 |
|---|---|
| `data/data/data_raw/...` (이중) | `data/data_raw/...` |

## 경로 계산 규약 (Python)

```python
# src/scripts/emails/common.py 의 헬퍼 사용
from common import data_raw_path, data_processed_path, log_path

raw    = data_raw_path("emails", "RAN1")
        # → workspace/data/data_raw/emails/tsg_ran/RAN1

logs   = log_path("meetings", "RAN1")
        # → workspace/logs/meetings/tsg_ran/RAN1
```

f-string 직접 작성 시:
```python
from common import get_tsg_group
tsg = get_tsg_group(wg)  # "tsg_ran" / "plenary"
path = Path(f"data/data_raw/{category}/{tsg}/{wg}/...")
```

## 데이터 단위 규약

### Emails
- `archives.jsonl`: 아카이브 메타
- `message_index.jsonl`: 메시지 메타
- `messages/{archive_code}/{msg_id}.json`: 본문 + fetch_status
- `attachments/{archive_code}/{msg_id}/{filename}`: 원본 첨부
- `02_crawl_messages.py`의 archive 시작 코드입니다. `01`의 월 단위 필터와 ETSI 검증기의 시작 연도는 이 목록과 같지 않습니다:
  - RAN1: 1604A, RAN2: 1605A, RAN3: 1606A, RAN4: 1612A, RAN5: 1709A
  - TSG_RAN: 1603A

### Meetings
- `{MEETING_CODE}/Docs/*.zip`, `{MEETING_CODE}/Report/*` 형태 (FTP 미러)
- 과거 기록의 미팅 시작 번호입니다. 현재 `ran{2-5}/collect_urls.py`는 RAN2 #97, RAN3 #95, RAN4 #82, RAN5 #76을 설정하며 이 트리에 과거 검증기는 없습니다:
  - RAN1 #88, RAN2 #97, RAN3 #95, RAN4 #82, RAN5 #76
  - TSG_RAN #75 이후

### Change Requests
- `{Release}/metadata/cr_list.csv`: 분류 결과
- `{Release}/wg_docs/`: WG TDoc ZIP (R1-/R2-...)
- `{Release}/TSG/`: TSG TDoc ZIP (RP-)
- `01`·`03`·`03b`는 Rel-15 이상을 상한 없이 다룹니다. `03` 다운로드 목록 생성기는 `{WG}/` 아래에 실제로 있는 `Rel-N`(N 15 이상) 폴더를 찾아 순회합니다
- 현재 CR 생성기는 승인본(RP-)도 해당 RAN WG의 `change-requests/tsg_ran/{WG}/{Release}/TSG/`에 저장하도록 목록을 만듭니다

### Specs (TS/TR)
- **release별 최종본**: `{spec_number}/Rel-NN/{spec}-{version}.zip` (Rel-15 이후 각 release당 1개)
- 버전 인코딩: base-36 letter (f=15, g=16, …) — 상세는 [specs/release-aware-collection.md](specs/release-aware-collection.md)
- 마스터 소스: `data/data_raw/specs/spec_master_list.csv` + `spec_release_index.csv`

구조 변천 이력(분산 루트 → 단일 트리 → TSG 그룹 계층 → 철학 통합)은 [changelog.md — 현재 수집·검증 절차](cleanup-guide.md) 참조.
