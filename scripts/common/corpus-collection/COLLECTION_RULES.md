# 수집 트리 규칙 / Collection Subtree Rules

> **적용 범위는 이 디렉토리 아래뿐이다.** 여기 적힌 디렉토리 모델(`data/data_raw/{category}/{tsg_group}/{WG}/`)·소문자 `tsg_group`·WG 범위는 이 수집 프로젝트 자체의 문법이고, SPECTRA 저장소의 축 문법(`scripts/common/common/axis.py` 의 `TREE_LAYOUT`)과 다르다. 저장소 전체에 걸리는 규칙은 루트 `CLAUDE.md` 가 정본이며, 충돌하면 루트 `CLAUDE.md`의 규칙을 우선 적용한다.
>
> **절대 규칙 + 핵심 포인터만** 담고, 상세는 docs 링크로 위임한다.

## 언어 (필수)

**한국어 + 존댓말**로만 답한다 (반말 `~했어/~할게/~야` 절대 금지). 코드·기술·일반 대화 모두 한국어. **일본어 한자/단어 사용 금지** ("mojibake"는 "글자 깨짐"으로). (사용자 명시 지시)

---

## 절대 규칙 (ABSOLUTE — 위반은 데이터 무결성 손상)

1. **NR-only**: 모든 수집·처리·분석은 **NR(Rel-15) 이후**만. LTE 이전 미수집. 모든 WG 동일 적용.
2. **수집 완료 판정**: 선택한 범위를 완료했다고 기록할 때는 그 범위의 크롤/인덱스 목록을 **FTP/포털 원문과 전수 비교**한다. 소량 설치·기능 검증은 별도로 정한 작은 입력으로 수행하고, 검증한 범위와 결과를 기록한다. 표본 확인 결과는 전체 수집 완료와 구분한다. 누락은 선택 범위 안에서 보강한다.
3. **Specs는 release별 최종본**: 각 spec의 **release별(Rel-15+) 최종 버전을 각각** 보유. 저장 `{spec_number}/Rel-NN/{spec}-{version}.zip`. release 내부 minor 히스토리·pre-NR(letter<f)는 미보유. 버전 인코딩(base-36 letter f=15…)·release-final 계산 상세 → [docs/specs/release-aware-collection.md](docs/specs/release-aware-collection.md). ([[project_release_aware_specs]])
4. **Meetings는 Docs/ + Report/ 최종본만**: 미팅당 `Docs/`(TDoc) + `Report/`(최종 회의록 1개)만 수집. Report/ 분류(FINAL 유지 / DRAFT·INTERIM 삭제)는 `src/scripts/meetings/clean_report_dirs.py`가 **코드로 강제** — 분류 표 상세 → [docs/cleanup-guide.md](docs/cleanup-guide.md) §6c. 절대 규칙 위반 데이터는 archive 격리가 아닌 **삭제**.

---

## 디렉토리 (SoT: [docs/directory-structure.md](docs/directory-structure.md) — 전체 구조 + 관리·유지보수 철학)

**단일 트리**: `data/data_raw/{category}/{tsg_group}/{WG}/...` (logs도 동일 구조)

- **category** ∈ {emails, meetings, change-requests, specs}
- **tsg_group → WG**: `tsg_ran`(RAN1-5) · `plenary`(TSG_RAN)
- **단계**: `data_raw`(원본 SoT) → `data_processed`(파이프라인 산출물, 현재 emails — **절대 삭제 금지**). 둘 다 같은 `{cat}/{tsg}/{WG}/` 구조. `data_extracted`는 폐지됨(재생성 가능한 캐시였음, 삭제됨) — 압축 해제는 필요 시 `src/scripts/extract/`로 on-demand 수행.

**Anti-pattern (절대 금지)** — 전부 `data/data_raw/{cat}/{tsg}/{WG}/`로:
`plenary/data/...`(분산 루트) / `data/data/...`(이중 nesting).

**경로 코드**: `from common import data_raw_path, log_path, get_tsg_group` (위치 `src/scripts/emails/common.py`). 직접 f-string 시 `get_tsg_group(wg)`로 동적 계산.

---

## 파이프라인 (단계별 상세: [docs/tsg/{tsg_group}/{category}.md](docs/) 또는 [docs/{category}.md](docs/))

| Step | 스크립트 | 출력 |
|---|---|---|
| 1 RAN 회의 (SPECTRA 구축) | [SPECTRA RAN 회의 수집 안내](docs/tsg_ran/meetings.md) | `data/corpus/tsg/RAN/formal/meetings/{WG}/source/{MEETING}/` |
| 2 CR | `src/scripts/change-requests/` (01 크롤→02 분류→03 목록→04 aria2c, 보강 03b·04b, 검증 `verify_pipeline_integrity.py`) | `change-requests/{tsg}/{WG}/{Rel}/{wg_docs\|TSG}/*.zip` |
| 3 Specs | `src/scripts/specs/collect_release_finals.py` (검증 `verify_release_finals.py`) | `specs/{tsg}/{WG}/{spec}/Rel-NN/*.zip` |
| 4 Emails | `src/scripts/emails/` (01→02→03→06→07→08→09) | `emails/{tsg}/{WG}/{archives.jsonl, messages/, attachments/}` |
| (on-demand) Extract | `src/scripts/extract/` | 필요 시 `data/data_extracted/{cat}/{tsg}/{WG}/...` 재생성 (상시 보관 안 함) |

- Specs 카탈로그/인덱스: `data/data_raw/specs/{spec_master_list.csv, spec_release_index.csv}` (truth는 카테고리 루트에).
- Extract 절대 규칙: `data/data_raw/`엔 원본 ZIP/docx만 — 압축 해제 결과를 raw 트리에 두지 않는다 (필요 시 `data/data_extracted/`에 재생성 후 용도 끝나면 삭제 가능).

---

## 파일 관리 (상세: [docs/cleanup-guide.md](docs/cleanup-guide.md) §6b)

- **이 트리 뿌리엔 표준 메타 파일만**: `COLLECTION_RULES.md`·`README.md`·`pyproject.toml`·`uv.lock`·`.gitignore`. 그 외 금지.
- **배치**: 문서→`docs/`, 재사용 스크립트→`src/scripts/{cat}/`, **일회성·임시→`/tmp/`만**, 로그→WG 단위는 `logs/{cat}/{tsg}/{WG}/`·복수 WG/파이프라인 수준은 `logs/{cat}/` 직하·교차 감사는 `logs/audit/`, 카탈로그 truth→`data/data_raw/{cat}/` (truth 스냅샷/백업은 data_raw 금지 — `logs/{cat}/`에 gzip).
- **명명**: ALL-CAPS는 `COLLECTION_RULES.md`·`README.md`에만 (단 3GPP 식별자 `RAN1`·`TSGR4_118` 대문자는 정상). docs는 `lowercase-kebab-case`, 코드·로그는 `lowercase_snake_case`. 시점 산출물 로그/감사는 `{작업}_{범위}_{YYYYMMDD_HHMMSS}.{log|json|jsonl|txt|csv}[.gz]` (타임스탬프+확장자 필수; WG 디렉토리의 덮어쓰기 상태 파일만 고정명+확장자). **버전 접미사(`_v1`·`_final`·`_old` 등) 금지** — 이력은 changelog. "마지막 갱신" 헤더는 현황 스냅샷 문서(data-status-report)만.
- **스크립트 명명**: 파이프라인 단계는 `NN[b]_동사구[_tsg].py` (번호=실행 순서·카테고리 내 유일, `b`=보강 변형, TSG 접미사 `_ran` 단수). 상시 도구는 `동사_목적어.py`(번호 없음), 오케스트레이터는 `run_*`, 공용 모듈은 `*common.py`. 위반은 `verify_workspace_conventions.py`가 주간 검출.
- **무단 증식 금지**: 상태→`docs/data-status-report.md`, 이력→`docs/changelog.md`, 세션 연속성→메모리(SESSION_HANDOFF 등 인계 문서 생성 금지 [[feedback_no_meta_docs]]). 새 `.md`/`.py`는 재사용·요청 시만, 아니면 기존 파일 반영 또는 `/tmp`.

---

## 운영 참조

- **정기 점검·정리·검증 도구·false-positive 패턴** → [docs/cleanup-guide.md](docs/cleanup-guide.md)
- **최신 데이터 현황 수치** → [docs/data-status-report.md — 현재 수집 범위 검증](docs/cleanup-guide.md)
- **문서 인덱스** → [docs/README.md](docs/README.md)
