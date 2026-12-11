# 디렉토리 정리·일관성 유지 가이드

> 새 파일과 디렉토리의 위치, 명명 규칙, 중복 파일 정리 방법을 안내합니다. **[directory-structure.md](directory-structure.md)는 디렉토리 구조의 기준 문서이며, 이 문서는 그 구조를 유지하는 운영 절차입니다.**

이 문서의 `src/`, `data/`, `logs/`와 명령의 작업 디렉토리는 수집 하위 프로젝트인 `scripts/common/corpus-collection/`을 기준으로 합니다. SPECTRA 저장소 루트에서 먼저 `cd scripts/common/corpus-collection`을 실행합니다. 저장소 공통 규칙은 루트 `CLAUDE.md`를 따릅니다.

## 1. 새 파일·디렉토리 위치 결정 체크리스트

```
새 파일을 만들기 전:
  1. 어떤 카테고리인가? (emails / meetings / change-requests / specs / 기타)
  2. 어떤 WG의 데이터인가? → WG로부터 TSG 그룹 추출
  3. 데이터 단계는? (data_raw / data_processed — 압축 해제 캐시는 on-demand, §10 참조)
  4. 로그? → logs/{같은 패턴}/
  5. 스크립트? → src/scripts/{category}/...
  6. 문서? → docs/{tsg_group}/ 또는 universal(docs/직속)
```

## 2. 사용하지 않는 경로

| 잘못된 위치 | 올바른 위치 |
|---|---|
| `plenary/data/data_raw/...` | `data/data_raw/{cat}/plenary/{WG}/...` |
| `data/data/data_raw/...` (중복 디렉토리) | `data/data_raw/...` |

## 3. 코드에서 경로 사용 규칙

### Python 스크립트

```python
# 권장: 공통 경로 함수 사용
from common import data_raw_path, log_path
emails_dir = data_raw_path("emails", "RAN1")    # auto: tsg_ran

# 직접 계산할 때도 TSG를 포함한다
from common import get_tsg_group
tsg = get_tsg_group(wg)
path = Path(f"data/data_raw/emails/{tsg}/{wg}/")

# 잘못된 예: TSG를 생략한 경로
path = Path(f"data/data_raw/emails/{wg}/")  # TSG 누락
```

### Shell 스크립트

```bash
# TSG 경로 계산 함수
get_tsg() {
  case "$1" in
    RAN[1-5]) echo "tsg_ran";;
    TSG_*) echo "plenary";;
  esac
}
tsg=$(get_tsg "$wg")
find "data/data_raw/emails/$tsg/$wg/..."
```

## 4. 새 카테고리·WG·TSG 추가 시

### 새 WG 추가
1. `src/scripts/emails/common.py`:
   - `WG_LIST_NAMES`에 추가
   - `RAN_WGS`·`PLENARY_WGS` 또는 새 그룹 집합과 `get_tsg_group()`에 매핑 추가
2. 저장소 공용 `scripts/common/common/email_message_index.py`의 `NR_START_ARCHIVES`에 메일 수집 시작 코드를 추가하고, 해당 WG의 목록 URL·시작 시점을 확인
3. 실행기별 WG 선택 목록·경로 함수·필터를 확인하고, 소량 입력으로 수집부터 사용 코드까지 검증. 디렉토리는 해당 스크립트 실행 시 생성

### 새 카테고리 추가 (예: presentations)
1. `data/data_raw/presentations/{tsg_group}/{WG}/` 패턴 그대로
2. 파이프라인 산출물이 생기면 `data/data_processed/presentations/...`
3. `logs/presentations/{tsg_group}/{WG}/`
4. `src/scripts/presentations/` (스크립트)
5. `docs/`에 가이드 (`docs/{tsg_group}/presentations.md` 또는 universal)

## 5. 정기 점검 (월별 권장)

```bash
# A. 옛 경로 잔재 검사
rg -n "data/data_raw/(emails|meetings|change-requests|specs)/(RAN[1-5]|TSG_)" src/ | rg -v "tsg_|plenary/"
# → 0 결과여야 정상

# B. 분산 루트 잔재
rg -n -F "plenary/data" src/
# 실행 코드의 각 결과를 확인한다. docs/의 과거 기록·금지 예시는 별도로 문맥을 읽는다.

# C. 이중 nesting
ls data/data/ 2>/dev/null  # 없어야 정상

# D. 빈 파일
find docs -size 0 -name "*.md"  # 없어야 정상

# E. WG 전체 위치 확인
python3 -c "
import sys; sys.path.insert(0, 'src/scripts/emails')
from common import data_raw_path, WG_LIST_NAMES
missing = [wg for wg in WG_LIST_NAMES if not data_raw_path('emails', wg).exists()]
print('missing:', missing)
"
```

## 6. 문서 작성 위치

| 종류 | 위치 |
|---|---|
| 전체 프로젝트 개요 | `docs/README.md` |
| 디렉토리 구조 기준 | `docs/directory-structure.md` |
| 현재 데이터 현황 | `docs/data-status-report.md` |
| 운영 규칙 (이 문서) | `docs/cleanup-guide.md` |
| 카테고리 가이드 (WG 통합) | `docs/emails.md` · `docs/specs/release-aware-collection.md` · 이 문서 §10 |
| TSG 그룹 가이드 | `docs/{tsg_ran,plenary}/README.md` 및 하위 |

### 금지
- 새 `.md` 파일을 `docs/` 루트에 자유롭게 만들지 말 것
- 카테고리 가이드와 TSG 가이드 사이에 중복 내용 만들지 말 것 (TSG 가이드는 WG 특이사항만)
- `docs/specs_*` 같은 별도 디렉토리 만들지 말 것 (`docs/specs/` 안으로)

## 6b. 파일 명명·배치 규칙 (전 종류)

> COLLECTION_RULES.md "파일 관리 규칙"의 상세판. 파일을 만들 때 **반드시** 아래를 따른다 (임의 이름·임의 위치 금지).

### 배치 (어디에)
| 종류 | 위치 | 예 |
|---|---|---|
| 표준 메타 파일 | **루트만** | `COLLECTION_RULES.md`, `README.md`, `pyproject.toml`, `uv.lock`, `.gitignore` |
| 문서(.md) | `docs/` 하위 | `docs/specs/release-aware-collection.md` |
| 재사용 스크립트 | `src/scripts/{category}/` | `src/scripts/specs/collect_release_finals.py` |
| 일회성 분석 스크립트 | `/tmp/` (저장소에 안 남김) | `/tmp/check_xxx.py` |
| 파이프라인 실행 로그 (WG 단위) | `logs/{category}/{tsg}/{WG}/` | `logs/emails/tsg_ran/RAN1/...` |
| 파이프라인 산출물 (복수 WG·카테고리 수준) | `logs/{category}/` 직하 | `logs/change-requests/missing_audit_report_*.json`, `aria2c_input_*.txt` |
| 교차·일회성 감사 로그 | `logs/audit/` | `logs/audit/specs_release_RAN1_20260609_115213.log` |
| 기준 카탈로그·인덱스 | `data/data_raw/{category}/` | `specs/spec_master_list.csv`, `change-requests/portal_data_all_*.json` |
| 기준 자료 스냅샷·백업 | `logs/{category}/`에 gzip — **data_raw 금지** | — |
| 삭제 매니페스트 | `logs/audit/` | `logs/audit/deleted_listing_junk_20260602_114727.txt` |
| 임시 작업 파일 | `/tmp/`만 | — |

### 명명
- **ALL-CAPS**: `COLLECTION_RULES.md`·`README.md`에만(외부 도구 요구). **새 ALL-CAPS 서술형 문서 생성 금지**(SESSION_HANDOFF/NOTES/TODO 등).
- **케이스**: 문서(`docs/`)는 `lowercase-kebab-case`(예: `data-status-report.md`), 코드·로그·데이터 메타는 `lowercase_snake_case`. 혼용 금지.
- **단, 3GPP 식별자의 대문자는 정상**: WG코드(`RAN1`,`RAN4`), 미팅코드(`TSGR4_118`), spec/tdoc 번호(`38331-i90`). 즉 `docs/specs/tsg_ran/RAN1.md`, `logs/.../urls_TSGR4_118.txt`는 정상 — lowercase 규칙은 **우리가 붙이는 서술형 토큰**에만 적용.
- **버전·상태 접미사 금지**: `_v1`/`-v1`/`_final`/`_old`/`_new`/`_backup`/`_copy` 등 판번호·상태 토큰을 파일명에 붙이지 않는다. 변경 이력은 `docs/changelog.md`에 기록하고, 갱신할 때는 기존 파일을 수정합니다.
- **스크립트 명명 체계** (`src/scripts/{cat}/`):
  - **파이프라인 단계**: `NN[b]_동사구[_tsg].py` — 번호는 실행 순서와 일치하고 **카테고리 내 유일**(같은 번호에 다른 동사구 금지; TSG 변형 `_ran`만 허용 — 복수형 `_rans` 금지). `b` 접미사는 보강(gap-fill) 변형(예: `03b_generate_missing_download_list.py`). 결번 허용(emails 05는 결번 — 구 오케스트레이터 번호).
  - **상시 도구**(파이프라인 밖 검증·수집·정리): `동사_목적어.py` — 번호 없음 (`verify_*`, `collect_*`, `sweep_*`, `clean_*`, `download_missing_*`, `analyze_*`).
  - **오케스트레이터**: `run_*.py|sh` — 번호 없음 (예: `run_pipeline.py`, `run_all.py`).
  - **공용 모듈**: `common.py` 또는 `{scope}_common.py`.
  - 번호 유일성·복수형 접미사는 `verify_workspace_conventions.py`가 코드로 검출.
- **"마지막 갱신" 류 날짜 헤더**: 현황 스냅샷 문서(`data-status-report.md` — 날짜가 곧 내용)에만 1곳. 규칙·가이드 문서에는 두지 않는다(스테일의 근원 — 이력은 changelog).
- **로그/감사 — 시점 산출물 vs 현행 상태 구분**:
  - **시점 산출물**(감사 리포트·실행 기록 — `logs/{cat}/` 직하, `logs/audit/`, `logs/cron/`): `{작업}_{범위}_{YYYYMMDD_HHMMSS}.{log|json|jsonl|txt|csv}` (+압축 시 `.gz`) — **타임스탬프+확장자 필수**.
  - **현행 상태 파일**(WG 단위 `logs/{cat}/{tsg}/{WG}/`의 파이프라인 매니페스트·step 상태 — 매 실행 덮어쓰기 갱신, 예: `meeting_list.txt`, `aria2c_input_missing_wg.txt`, `08_build_threads.json`): 타임스탬프 **없이 고정명** (붙이면 회차마다 무한 누적). 확장자는 필수.
  - 예외: append 전용 누적 파일(`logs/cron/changes_summary.txt`)과 타임스탬프 디렉토리(`logs/cron/runs/portal_weekly_{ts}/`) 내부 파일.
- **삭제 매니페스트**: `deleted_{대상}_{YYYYMMDD_HHMMSS}.txt`.

### 무단 증식 금지 (가장 중요)
- 상태/현황은 **새 파일이 아니라** `docs/data-status-report.md`에 갱신.
- 변경 이력은 `docs/changelog.md`에 항목 추가.
- 세션 연속성은 메모리 시스템 (handoff 문서 만들지 않음).
- 새 `.md`/`.py`는 **재사용 가능하거나 사용자가 요청한 경우만**. 아니면 기존 파일 반영 또는 `/tmp`.

### logs/audit/ 위생
- 명명은 위 규칙. 확장자 없는 옛 파일은 발견 시 `.log` 부여.
- 일회성 작업 파일(`/tmp/*.py`, `/tmp/*.json`)은 임시 디렉토리에 보관합니다.

### 임시/캐시 파일 정기 정리 (재발 방지)
```bash
# Python 바이트코드 캐시 (실행/컴파일 시 재생성됨)
find src -type d -name __pycache__ -prune -exec rm -rf {} +
# macOS 메타 (압축 해제 시 유입)
find data -name '.DS_Store' -type f -delete
```
- `py_compile`은 `-B`를 줘도 바이트코드를 씁니다. 캐시 없이 구문만 확인할 때는 파일을 읽어 `ast.parse()` 또는 메모리의 `compile()`로 검사합니다.
- 실행별 로그에는 `..._{datetime.now().strftime("%Y%m%d_%H%M%S")}...` 형식의 시각을 붙입니다. 현행 상태 파일과 append 전용 누적 파일은 위의 예외 규칙에 따라 고정명을 사용합니다.

## 6c. 미팅 Report/ 분류 (절대 규칙 4 상세)

각 미팅 `Report/` 폴더는 FTP에서 통째로 받으면 정식 보고서와 초안·작업 노트가 함께 들어옵니다. 아래 보존 분기에 따라 정식 보고서, 정식본이 없는 최신 초안, 유일한 중간 기록을 남깁니다. `src/scripts/meetings/clean_report_dirs.py`는 이 표의 분류·보류 규칙을 적용합니다(dry-run 기본, `--apply`; weekly_audit cron 포함). 정리 전 dry-run 결과와 파일의 역할·사용 코드·보존 근거를 확인하며, 판정이 끝나지 않은 파일은 보존합니다.

| 분류 | 패턴(파일명) | 처리 |
|---|---|---|
| **FINAL (보존)** | `*Approved*`, `*_v1xx/_v2xx*`(x는 숫자), `*Auto(Generated)?Report*`, 그 외 `report`/`minutes` 포함하며 draft/interim/list 아닌 것 | **유지** (서로 다른 정식 보고서 여러 개면 모두 유지) |
| **DRAFT (삭제)** | `*draft*`, `*skeleton*` | 최종본 있으면 삭제. 없으면 **최신 1개만** 유지(파일명 날짜/버전 기준, mtime 금지) |
| **INTERIM (삭제)** | `*ChairmansNotes*`/`*ChairsNotes*`, `Notes of ...CC#N`(컨퍼런스콜 노트), `*conf call*`, `*Email_Approval*notes*` | 최종본 있으면 삭제 (미팅 중 작업 노트, 최종 보고서로 통합됨) |
| **LIST (삭제)** | `*PartList*`/`*ParticipantList*`, `*TDoc_List*`, `*DocList*` 등 부수 목록 | 기본 삭제 (절대규칙4의 Tdoclist 비대상과 일치; `--keep-lists`로 보존 가능) |
| **OTHER (보존)** | 위 패턴으로 분류되지 않은 파일 | 내용을 확인할 수 있도록 보존하며, 실행기는 정식 보고서와 같은 보존 분기로 처리 |
| **예외 보존** | FINAL·OTHER·DRAFT 없이 INTERIM·LIST만 있는 미팅(긴급 e-meeting 등) | 유일 기록이므로 모두 보존. DRAFT가 있으면 위 최신본 판정 적용 |
| 하위폴더 | `Report/History`, `Report/Archive`, `Report/Reports` | 즉시 삭제 |
| 그 외 폴더 | `Inbox/`, `templates/`, `agenda/`, `LSin/`, `LSout/`, `Tdoclist/`, `Index/` 등 | 수집 안 함 |

- **날짜-리비전 충돌**(최신 날짜 후보보다 높은 리비전이 다른 후보에 있음)이나 **최신 순위 동률**(날짜·버전 정보 부재 포함)은 모든 초안을 보존하고 보류로 표시한다. 최신본을 확정할 근거가 갖춰진 경우에만 초안을 줄인다.
- 분류 대상은 `Report/` 내 **모든 파일** (zip뿐 아니라 docx 등 — 종전 `*.zip` 한정이라 docx skeleton이 사각지대였음).
- 같은 회의록의 옛 초안·수정본은 위 규칙으로 정리합니다. 서로 다른 정식 보고서는 각각 보존하며, 미팅에는 release 하위 계층을 두지 않습니다.
- 수집 범위(NR-only/최신만)를 벗어난 데이터는 역할·사용 코드·보존 근거를 확인한 뒤 정리합니다. 보존 판정이 끝나지 않은 파일은 그대로 둡니다. 미팅 디렉토리에 직접 놓인 ZIP(`<meeting>/*.zip`)은 소비 경로와 이름 충돌을 확인한 뒤 `Docs/`로 옮깁니다.

## 7. 검증 도구 (Phase 1-3 무결성 + 누락 검출)

| 도구 | 목적 | 출력 |
|---|---|---|
| `src/scripts/audit/audit_all_files.py` | CR/Meeting/Spec/Email 카운트·magic 무결성 | `logs/audit/audit_full_*.json` |
| `src/scripts/audit/verify_workspace_conventions.py` | 배치·명명 규약 자동 감사 (§6b 코드 강제, weekly_audit 편입) | `logs/audit/workspace_conventions_*.json` |
| `src/scripts/change-requests/verify_pipeline_integrity.py` | CR 파이프라인 보존·3,000캡·신선도 (weekly recrawl 편입) | `logs/change-requests/pipeline_integrity_*.json` |
| `src/scripts/change-requests/03b_generate_missing_download_list.py` | portal_data 직접 비교 누락 검출 + FTP resolve | `logs/change-requests/{tsg}/{WG}/aria2c_input_missing_*.txt` |
| `src/scripts/specs/verify_completeness_all.py` | Spec FTP 전수 완전성 대조 (절대규칙2, release-aware) | stdout |
| `src/scripts/specs/verify_release_finals.py` | WG 단위 release 수집 검증 (구조·zip 무결성·cover page·완전성 샘플) | stdout |
| `src/scripts/emails/verify_emails_etsi.py` | ETSI listserv archive_code 정합 | `logs/audit/emails_etsi_verify_*.json` |

(배치 원칙: 검증 도구는 카테고리 디렉토리에, 카테고리 횡단은 `src/scripts/audit/`에. 출력 경로의 기준(`BASE`)은 이 수집 디렉토리이지 저장소 루트가 아니다)

### 검증 도구 작성 시 알려진 false positive 패턴 (필수 회피)

1. **디스크 경로 가정의 오류**: 현행 저장 위치는 `{meeting}/Docs/`입니다. 과거 수집본에는 미팅 디렉토리에 직접 둔 ZIP도 있었으므로 마이그레이션·누락 검사에서는 두 위치를 대조합니다.
2. **URL 인코딩 차이**: aria2c input의 `%23` (#), `%20` (space) 등을 디스크 매칭 시 `urllib.parse.unquote` 적용해야 함
3. **확장자와 실제 형식이 다른 파일**: `.zip` 확장자를 사용하는 7z(`7z\xbc\xaf\x27\x1c`), RAR(`Rar!`), MS Office(D0 CF 11 E0), NASCA-DRM(`<## NASCA DRM`) 파일이 있습니다. `bad_magic`은 예상한 ZIP 형식과 다르다는 뜻이므로 실제 형식을 확인한 뒤 손상 여부를 판단합니다.
4. **서버 응답과 로컬 손상 구분**: portal redirect → FTP 404 / 0bytes / HTML placeholder는 원인을 추가로 대조해야 합니다. HTTP 상태나 크기만으로 손상 원인과 책임을 확정하지 않습니다
5. **NR 컷오프 보수성**: 미팅 코드 → 시작 시점 매핑은 ZIP 파일명 yy(예: `R1-1700001`의 `17` = 2017) 로 검증. 하드코딩 컷오프는 ±1 미팅 오차 가능
6. **regex 매칭의 한계**: `R[1-5P]-\d+` 같은 패턴은 `R5S-` 변종 미매칭. 디스크 stem 기준 set 차집합이 더 정확
7. **multi-part TR 파싱**: hyphenated TR의 FTP 경로/디스크 경로 일관성 확인
8. **기준 자료의 완전성**: CR의 기준 자료는 `portal_data_all_ran.json`이며, release별 `cr_list.csv`는 이 자료에서 생성합니다. 비교할 때 기준 자료의 전체 항목을 매핑에 포함하세요. 빠진 항목이 있으면 해당 CR을 실제로 보관하고 있어도 `extra`로 잘못 분류할 수 있습니다.
9. **zero-byte 파일 ≠ 우리 측 다운로드 실패**: 3GPP FTP에 **서버 원본 자체가 0바이트**인 파일이 존재 (전수 확인: meetings 68 + CR 4 = 72건 전부 HTTP 200 + Content-Length: 0). zero-byte를 손상으로 단정하지 말고 FTP HEAD로 서버측 크기 확인 후 분류할 것
10. **스펙당 CR 수가 정확히 3,000건 = 서버 페이지 캡 절단 의심**: 포탈 검색의 페이지 크기는 서버가 3,000으로 캡 (SelectPageSize=10000 요청해도 무시). truth에서 한 스펙이 정확히 3,000건이면 페이지네이션 누락 절단일 가능성이 높음. 또한 **포탈 폼 필드에 텍스트 POST가 통하는지 실측 검증 필수** — Telerik RadComboBox+RadTreeView ClientState 구조 필드(예: Release 콤보)는 텍스트 값을 서버가 조용히 무시해 "필터가 걸린 척" 동일 결과를 반환함

### 검증 도구 실행 권장 순서

```
1. audit_all_files.py              (전체 카운트·magic 빠른 측정)
2. verify_completeness_all.py      (spec FTP 전수 대조, multi-part TR 처리 주의)
3. verify_emails_etsi.py           (ETSI URL: list.etsi.org/scripts/wa.exe?A1=ind{YYMM[A-E]}&L={LIST})
4. verify_pipeline_integrity.py    (CR 보존·3,000캡·신선도)
5. verify_workspace_conventions.py (배치·명명 규약)
```

결과 위치는 위 도구 표를 따릅니다. 검증기별 JSON 출력과 종료 코드 지원 범위를 확인하고, 빈 범위·표본·제외 조건도 결과와 함께 기록합니다. 보관 수명은 저장소 루트의 [기록 보관 표준](../../../../docs/common/standards/record_keeping_standard.md)을 따릅니다.

## 8. 마이그레이션 발생 시

기존 데이터를 새 구조로 옮길 때:
1. **이동 범위 확인** — 파일 목록·사용 코드·심볼릭 링크·원본 보존 조건을 확인하고, 이동 대응과 목적지 충돌을 검토합니다.
2. **확인한 대응으로 데이터 이동** — 같은 파일시스템에서는 `mv`로 위치를 바꿉니다.
3. **사용 경로 갱신** — 코드·문서·현행 상태 파일을 맞추고, 경로 자리표시자의 순서와 실제 소비 경로를 대조합니다.
4. **이동 결과 검증** — 파일 신원·내용 해시·심볼릭 링크 대상을 이동 전 목록과 대조하고, 건수도 함께 확인합니다.
5. **실행 경로 검증** — 수정한 스크립트의 구문·import와 해당 검증기를 확인합니다.
6. **정본 문서 갱신** — README·directory-structure·data-status-report를 맞추고, 필요한 변경 이유는 기존 changelog에 기록합니다.

마이그레이션을 완료하면 이 문서의 경로와 절차도 갱신합니다.

## 9. 정기 자동화 (cron)

수집 PC에서 등록할 수 있는 자동 실행기입니다. 일일 메일 작업은 `02b_refresh_message_index.py --recent 2`로 최근 2개 archive의 기존 메시지 목록도 갱신하고, 첨부 상세 재시도를 수행합니다. 주간 감사에는 Report 삭제와 84일 초과 실행 로그 삭제가 들어 있으므로 읽기 전용 감사가 아닙니다.

| 스크립트 (`src/scripts/cron/`) | 주기 | 동작 |
|---|---|---|
| `daily_etsi_archives.sh` | 매일 06:00 KST | ETSI listserv WG archives 재크롤 + 최근 2개 archive 메시지 목록 갱신 + 첨부 상세 재시도 + 새 msg/att 다운로드 |
| `weekly_portal_recrawl.sh` | 매주 일요일 02:00 KST | RAN portal 재크롤 + 분류기 + 신규 CR diff + 일괄 다운로드 |
| `weekly_audit.sh` | 매주 일요일 04:00 KST | audit_all_files + 9K ZIP sample unzip test + 전주 diff + Report/ 규칙4 정리 + 규약 검증(verify_workspace_conventions) + 12주 초과 run 로그 삭제 |

등록 예시입니다. 실제 crontab 등록과 수집 PC의 시간대는 이 디렉토리에서 확인하지 않았습니다. 실행 시각은 해당 PC의 cron 시간대 설정을 따릅니다.

cron은 등록한 명령을 기준으로 실행하므로 `{COLLECTION_ROOT}`를 수집 하위 프로젝트의 실제 절대경로(예: `/path/to/spectra/scripts/common/corpus-collection`)로 치환해 등록합니다. 셸 스크립트는 자기 위치에서 수집 루트를 계산하며, 프로젝트를 옮길 때는 아래 등록 경로도 함께 갱신합니다.

```cron
0 6 * * * {COLLECTION_ROOT}/src/scripts/cron/daily_etsi_archives.sh
0 2 * * 0 {COLLECTION_ROOT}/src/scripts/cron/weekly_portal_recrawl.sh
0 4 * * 0 {COLLECTION_ROOT}/src/scripts/cron/weekly_audit.sh
```

실행별 결과는 `logs/cron/runs/{etsi_daily|portal_weekly|audit_weekly}_YYYYMMDD_HHMMSSZ/{run.log, diff.txt, ...}`에 보관합니다. `logs/cron/changes_summary.txt`에는 각 실행의 한 줄 요약과 실패 여부를 누적 기록합니다.

빠른 확인:

```bash
tail logs/cron/changes_summary.txt
tail logs/cron/runs/$(ls -t logs/cron/runs/ | head -1)/run.log
```

운영 메모:
- 각 스크립트는 `set -u`를 사용합니다. 실패한 자식과 요약 단계의 종료 코드를 전달하지만 여러 단계의 쓰기를 일괄 되돌리지는 않습니다. ETSI나 포털이 요청을 거절하면 응답을 확인하고 서비스의 재시도 안내를 따릅니다.
- 수동 실행: `bash src/scripts/cron/{스크립트}` (각 30분-2시간, nohup 백그라운드 권장).
- 비활성화: `crontab -e`에서 해당 수집 스크립트의 등록 줄을 주석 처리합니다.

## 10. 압축 해제 (on-demand extraction)

> **정책**: `data/data_extracted/`는 필요할 때 `src/scripts/extract/`로 만드는 임시 추출 캐시입니다. 용도가 끝나면 사용 코드·보존 조건을 확인하고 정리합니다.

절대 규칙:
- `data/data_raw/`에는 원본 ZIP/docx만 — **압축 해제 결과를 raw 트리에 두지 않는다.**
- 추출 결과는 `data/data_extracted/{cat}/{tsg_group}/{WG}/...` (raw와 같은 3단 구조). 일회성 소량 확인은 `/tmp/`도 가능.
- `data/data_processed/`(파이프라인 산출물, 현재 emails)는 추출 캐시가 아니다 — **절대 삭제 금지**.

| 스크립트 (`src/scripts/extract/`) | 역할 |
|---|---|
| `01_extract_all_specs.py` / `02_extract_all_crs.py` / `03_extract_all_meetings.py` | 카테고리별 추출 드라이버 — WG 전체, `--wg`·`--glob`·`--dir-glob`로 범위 제한 |
| `run_all.py` | 전 카테고리 일괄 추출 (`--wg` 지원) |
| `extract_common.py` | 공통 로직 (경로 계산, 병렬, 중첩 ZIP 재귀) — release-aware 레이아웃 기본 |
| `extract_nested_zips.py` / `delete_extracted_nested_zips.py` | 중첩 ZIP 재귀 추출 / 전체 멤버의 추출 바이트를 대조하고 삭제 직전에 재검증한 내부 ZIP 정리 |
| `retry_failed.py` | 실패 로그 파싱 → 7z fallback 재추출 (Deflate64·인코딩) |
| `verify_all.py` / `verify_nested_zips.py` | RAN2~RAN5의 raw 대비 추출·로그 통계 / 중첩 ZIP 전체 멤버의 크기·CRC·SHA 대조 |
| `nested_zip_verification.py` / `test_nested_zip_verification.py` | 검증기·삭제기가 공유하는 멤버 바이트 대조 / 빈 폴더·부분 추출·변조·안전하지 않은 멤버 경로의 보존 경계 회귀 |

로그: `logs/extract/{cat}/{tsg_group}/{WG}/`.

알려진 이슈·교훈:
1. **중첩 ZIP**: TDoc ZIP 내부에 ZIP이 또 있는 경우가 많습니다. 재귀 추출 성공과 내부 ZIP 삭제 여부를 각각 기록하며, 검증기와 삭제기는 한 추출 배치에서 전체 멤버의 크기·CRC·SHA가 일치하는지 대조합니다. 삭제기는 삭제 직전에 같은 검증을 반복합니다.
2. **Deflate64**: Python `zipfile` 미지원 → 7z fallback.
3. **RAR 위장**: 확장자 .zip이지만 실제 RAR(v4)인 파일 존재 → `file`로 판별 후 unrar.
4. **파일명 인코딩**: cp437 강제 해석으로 CJK 파일명 깨짐 가능 — ZIP 원본 이름과 디코딩 결과를 대조합니다.
5. **`__MACOSX/`**: 무시(스킵) 대상.
6. **손상 ZIP**: 손상을 확인한 파일은 원본 URL을 확인하고 aria2c 등으로 다시 받습니다.

이력(초기 추출 라운드 통계, `data_extracted/` 폐지 경위)은 [changelog.md — 현재 수집·검증 절차](cleanup-guide.md) 참조.
