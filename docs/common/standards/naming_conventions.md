# Naming Conventions

**적용 대상**: 온톨로지·코드·문서의 새 이름과 기존 이름 검토

아래 클래스·속성·ID 표는 주요 예시입니다. 단계별 전체 목록과 식별 키는 현재 스키마와 해당 WG·Phase의 설계·로더를 함께 확인합니다.

---

## 개요

SPECTRA 프로젝트의 온톨로지, 코드, 문서에서 사용하는 명명 규칙을 정의합니다.

---

## 1. 온톨로지 명명 규칙

### 1.1 클래스명 (Class)

| 규칙 | PascalCase |
|------|------------|
| 형식 | 첫 글자 대문자, 단어 연결 시 대문자 |
| 예시 | `Tdoc`, `Meeting`, `Company`, `TechnicalReport` |

**Phase별 클래스**:

| Phase | 클래스 |
|-------|--------|
| Phase-1 | `Tdoc`, `Meeting`, `Company`, `Contact`, `AgendaItem`, `WorkItem`, `Release`, `Spec` |
| Phase-2 | `Agreement`, `Conclusion`, `WorkingAssumption`, `Summary`, `SessionNotes`, `Figure`, `Table`, `Chart` |
| Phase-3 | `Section`, `TSTable`, `TSFigure` |
| Phase-4 | `CRPack` |
| Phase-5 | `TechnicalReport`, `TRImpact` |
| Phase-6~9 | 온톨로지 클래스 없음. 청크는 Qdrant 포인트로만 있다(`{wg}_tdoc_chunks` · `{wg}_ts_sections` · `{wg}_cr_chunks` · `{wg}_tr_sections` 컬렉션) |

---

### 1.2 속성명 (Property)

| 규칙 | camelCase |
|------|-----------|
| 형식 | 첫 글자 소문자, 단어 연결 시 대문자 |
| 예시 | `tdocNumber`, `meetingNumber`, `specTitle`, `sectionId` |

**주요 속성**:

| 클래스 | 속성 | 설명 |
|--------|------|------|
| Tdoc | `tdocNumber` | TDoc 식별자 (R1-XXXXXXX) |
| Tdoc | `title` | TDoc 제목 |
| Tdoc | `type` | 유형 (CR/LS/discussion/etc) |
| Tdoc | `status` | 결과 (approved/agreed/noted/etc) |
| Meeting | `meetingNumber` | 회의 번호 (RAN1#XXX) |
| Meeting | `canonicalMeetingNumber` | 정규화된 회의 번호 |
| Company | `companyName` | 회사명 |
| Spec | `specNumber` | 사양서 번호 (38.XXX) |
| Spec | `specTitle` | 사양서 제목 |
| Section | `sectionId` | Phase-3 release별 섹션 ID (`38.214-Rel-15-5.2.1`) |
| Section | `sectionNumber` | 섹션 번호 (X.X.X) |
| Section | `sectionTitle` | 섹션 제목 |
| Resolution | `resolutionId` | 결의 ID (AGR-XXX-X-XXX) |
| Resolution | `content` | 결의 본문 |
| CR | `reasonForChange` | 변경 이유 |
| CR | `summaryOfChange` | 변경 요약 |
| TechnicalReport | `trNumber` | TR 번호 (38.XXX) |
| TechnicalReport | `scope` | 연구 범위 |
| TechnicalReport | `conclusions` | 연구 결론 |

---

### 1.3 관계명 (Relationship)

| 규칙 | UPPER_SNAKE_CASE |
|------|------------------|
| 형식 | 전부 대문자, 단어 연결 시 언더스코어 |
| 예시 | `SUBMITTED_BY`, `PRESENTED_AT`, `MODIFIES` |

**Phase별 관계**:

| Phase | 관계 | 설명 |
|-------|------|------|
| Phase-1 | `SUBMITTED_BY` | Tdoc → Company |
| Phase-1 | `PRESENTED_AT` | Tdoc → Meeting |
| Phase-1 | `RELATED_TO` | Tdoc → WorkItem |
| Phase-1 | `HAS_AGENDA` | Meeting → AgendaItem |
| Phase-1 | `SENT_TO` | Tdoc (LS) → WorkingGroup |
| Phase-2 | `MADE_AT` | Resolution → Meeting |
| Phase-2 | `REFERENCES` | Resolution → Tdoc |
| Phase-2 | `HAS_SUMMARY` | Meeting → Summary |
| Phase-2 | `HAS_SESSION_NOTES` | Meeting → SessionNotes |
| Phase-2 | `HAS_FIGURE` | Resolution → Figure |
| Phase-3 | `HAS_SECTION` | Spec → Section |
| Phase-3 | `PARENT_OF` | Section → Section |
| Phase-3 | `REFERENCES_SECTION` | Section → Section |
| Phase-3 | `HAS_TABLE` | Section → TSTable |
| Phase-3 | `HAS_FIGURE` | Section → TSFigure |
| Phase-4 | `MODIFIES` | CR → Spec |
| Phase-4 | `MODIFIES_SECTION` | CR → Section |
| Phase-4 | `HAS_CR` | CRPack → CR |
| Phase-4 | `AFFECTS_CORE_SPEC` | CR → Spec (Core Spec) |
| Phase-4 | `AFFECTS_TEST_SPEC` | CR → Spec (Test Spec) |
| Phase-4 | `AFFECTS_OM_SPEC` | CR → Spec (O&M Spec) |
| Phase-5 | `DOCUMENTS` | TechnicalReport → Spec |
| Phase-5 | `HAS_TR_IMPACT` | TechnicalReport → TRImpact |
| Phase-5 | `IMPACTS_SPEC` | TRImpact → Spec |
| Phase-5 | `IMPACTS_SECTION` | TRImpact → Section |

---

## 2. ID 형식 규칙

### 2.1 엔티티 ID

| 엔티티 | 형식 | 예시 |
|--------|------|------|
| Tdoc | `R1-XXXXXXX` | `R1-2504855` |
| Meeting | `RAN1#XXX` | `RAN1#121` |
| Spec | `38.XXX` | `38.214` |
| Section | `{spec}-Rel-{release}-{number}` | `38.214-Rel-15-5.2.1` |
| Resolution | `AGR-{meeting}-{agenda}-{seq}` | `AGR-121-7-002` |
| TR | `38.XXX` | `38.843` |

Phase-1의 `Spec`은 `specNumber`로 식별하는 규격 허브다. Phase-3의 release별 `Spec`은
`(specNumber, specRelease)` 복합 키로 식별하며, `Section.sectionId`에도 release를 포함한다.

### 2.2 복합 ID

| 유형 | 형식 | 예시 |
|------|------|------|
| CRPack | `CRPACK-{meeting}-{agenda}` | `CRPACK-121-7.1` |
| TRImpact | `{tr}-impact-{spec}` | `38.843-impact-38.214` |
| TSTable | `{spec}-table-{number}` | `38.214-table-5.2.1-1` |
| TSFigure | `{spec}-figure-{number}` | `38.211-figure-6.3.1-1` |

---

## 3. 파일 명명 규칙

### 3.1 스크립트

| 유형 | 형식 | 예시 |
|------|------|------|
| 순차 실행 | `NN_동작_대상.py` | `01_parse_tr_docs.py` |
| 유틸리티 | `동작_대상.py` | `validate_cache_sync.py` |
| 공통 모듈 | `대상_동작er.py` | `docx_reader.py` |

### 3.2 데이터 파일

| 유형 | 형식 | 예시 |
|------|------|------|
| JSON-LD | `클래스명(복수).jsonld` | `technical_reports.jsonld` |
| 테스트 데이터 | `cq_test_dataset.json` | - |
| 캐시 | `cq_cypher_results.json` | - |
| 리포트 | `cq_validation_report.md` | - |

### 3.3 문서

| 유형 | 형식 | 예시 |
|------|------|------|
| Step 문서 | `stepN_작업명.md` | `step1_ontology.md` |
| Spec 문서 | `tdoc_ontology_specs(대상).md` | `tdoc_ontology_specs(CR).md` |
| 계획 문서 | `작업_improvement_plan.md` | `llm_answer_quality_improvement_plan.md` |

---

## 4. 변수/함수 명명 규칙 (Python)

### 4.1 변수

| 규칙 | snake_case |
|------|------------|
| 형식 | 전부 소문자, 단어 연결 시 언더스코어 |
| 예시 | `tdoc_number`, `meeting_list`, `query_result` |

### 4.2 함수

| 규칙 | snake_case + 동사_대상 |
|------|------------------------|
| 형식 | 동사로 시작, 대상 명시 |
| 예시 | `get_tdoc_source_info()`, `validate_workflow_data()` |

### 4.3 상수

| 규칙 | UPPER_SNAKE_CASE |
|------|------------------|
| 형식 | 전부 대문자, 단어 연결 시 언더스코어 |
| 예시 | `NEO4J_URI`, `PROJECT_ROOT`, `MAX_RETRIES` |

### 4.4 클래스

| 규칙 | PascalCase |
|------|------------|
| 형식 | 첫 글자 대문자, 단어 연결 시 대문자 |
| 예시 | `WorkflowDataValidator`, `SourceExtractor` |

---

## 5. 약어 규칙

### 5.1 표준 약어

| 약어 | 전체 형태 | 사용처 |
|------|----------|--------|
| CQ | Competency Question | 검증 질문 |
| KG | Knowledge Graph | 지식 그래프 |
| TR | Technical Report | 기술 보고서 |
| TS | Technical Specification | 기술 사양서 |
| CR | Change Request | 변경 요청 |
| LS | Liaison Statement | 연락문 |
| WI | Work Item | 작업 항목 |
| AGR | Agreement | 합의 |
| CON | Conclusion | 결론 |
| WA | Working Assumption | 작업 가정 |

### 5.2 약어 처리 규칙

| 상황 | 규칙 | 예시 |
|------|------|------|
| 클래스명 첫 위치 | 대문자 유지 | `CRPack`, `TSTable` |
| 속성명 첫 위치 | 소문자 | `crNumber`, `tsVersion` |
| 속성명 중간 | 대문자 | `reasonForChange` |
| 관계명 | 전부 대문자 | `IMPACTS_TS` |

---

## 6. 일관성 검증

### 6.1 체크리스트

| 항목 | 검증 방법 |
|------|----------|
| 클래스명 | PascalCase 확인 |
| 속성명 | camelCase 확인 |
| 관계명 | UPPER_SNAKE_CASE 확인 |
| ID 형식 | 정규식 패턴 매칭 |
| 파일명 | 명명 규칙 일치 확인 |

### 6.2 TTL 이름의 빠른 탐색

아래 명령은 선언이 한 줄에 있는 경우의 후보를 찾습니다. 결과가 0건이어도 여러 줄 선언이나 전체 스키마의 명명 규칙 준수를 판정한 것은 아닙니다.

```bash
# TTL 파일에서 명명 규칙 위반 검색
rg "^[a-z]+:[a-z][A-Za-z0-9_]* a owl:Class" ontology/schema --glob '*.ttl'  # 클래스명 소문자 시작
rg "^[a-z]+:[A-Z][A-Za-z0-9_]* a owl:(Datatype|Object)Property" ontology/schema --glob '*.ttl'  # 속성명 대문자 시작
```

---

## 7. 파일명 표준

### 7.1 원칙

| 원칙 | 설명 |
|------|------|
| **변경 이력은 git에서 관리** | 일반 문서에는 버전·갱신일 장식을 붙이지 않는다. 판본·측정 시점이 필요한 기록은 [버전 기준](versioning_standard.md)과 아래 예외를 따른다 |
| **`_FINAL` 접미사 금지** | 가장 최신 파일이 자동 final. `_FINAL_FINAL` 같은 불필요한 접미사가 중복된 파일명 방지 |
| **소문자 + snake_case 일관** | `spec_writing_process.md` ✅ vs `RAN1_SPEC_UPDATE.md` ❌ (RAN/약어는 예외) |
| **archive 디렉토리는 가급적 만들지 않음** | git history로 대체. 활성 자료는 `pending-tasks/`, 학술 trace는 `<topic>-trace/` 등 활성 명명 사용 |

### 7.2 허용된 예외

| 예외 | 형식 | 사유 |
|---|---|---|
| **release-notes** | `vX.Y.Z.md` (semver) | 외부 배포 식별자 |
| **이력 명시 lessons** | `lessons_YYYY-MM-DD.md` | 작성일 명시 필요 (frontmatter 보완) |
| **WG/약어 대문자** | `RAN1`, `CR`, `TS` | 공식 표준 약어는 그대로 |
| **신원 이름 디렉토리** | 케이스·팀 식별자 그대로 (`CP_modem_team/` · `LTM_probe/`) | 디렉토리 이름이 곧 식별자다. 개명하면 그 이름을 참조하는 케이스 ID·익명 라벨 매핑·게이트 키가 실제 이름과 불일치하게 된다. 선언 정본은 `scripts/common/common/axis.py` 의 `KINDS_BY_PATH` (케이스 경로별 허용 이름을 값으로 선언한다) |
| **괄호 스코프 접미사** | `<계열>(<대상>).md` (`tdoc_ontology_specs(CR).md` · `email_ontology_specs(Email_thread).md`) | 한 계열이 대상별로 갈라져 나온 형제 묶음에서 괄호 안은 §5.1 표준 약어다. 대문자는 그 약어 예외로 이미 허용되고, 괄호 자체를 금지한 조항은 §7.1·§7.3 어디에도 없다 — **소문자 표준 이탈로 세지 않는다** |
| 실행·기준선 기록 | `baseline_snapshot_*`, 실행 식별자·pending 기록은 [기록물 보존 기준](record_keeping_standard.md) §2·§4의 위치·수명 규칙을 따른다 | 입력과 실행을 구분하는 기록용 식별자 |

### 7.3 금지 패턴 (현 프로젝트 발견 사례 + 정정 방향)

| 발견된 패턴 | 문제 | 권장 |
|---|---|---|
| `V8_FINAL_2026-04-27.md` | V8 + FINAL + 날짜 3중 표기 | 디렉토리 구조로 버전 관리 (예: `validation/v8/`) |
| `FINAL_FINAL_2026-04-25.md` | _FINAL 두 번 (작업 잔재) | 기능을 나타내는 이름 하나로 관리하고 변경은 git에서 추적 |
| `audit_ran1_v3final_*.md` | _v3final + _FINAL 동시 | 기록 시 단일 |
| `_archive_v1_to_v4/v5_v6_outdated/` | 다단 archive + `_archive_` prefix | git history 활용. 실제 원문·최초 실패·고유 측정 근거와 보존계약을 지키고, 현행 소비처에서 완전 대체가 확인된 중복 보조자료만 정리한다 |
| `RAN1_SPEC_UPDATE.md` vs `ran3_ts_expansion.md` | 같은 디렉토리 대소문자 혼용 | 소문자 통일 (RAN1 약어만 대문자) |

이 표는 **과거에 발견된 사례**다. 현재 상태를 점검할 때는 검사 시점의 추적 파일 목록과 적용할 패턴(`_FINAL`·다중 버전 표기·`_YYYYMMDD_HHMM`·`_archive_` prefix)을 먼저 정하고, §7.2의 예외를 함께 확인한다. 실제 검사 범위와 결과를 기록하고, 표 밖의 형태는 규칙의 적용 여부부터 검토한다.

### 7.4 적용

- **새 파일**: 위 표준 따름
- **기존 파일**: rename은 reference 점검 필수 (코드/docs/메모리). 참조를 함께 갱신해 정리하며, 보존 계약에 묶인 기록은 해당 계약을 따른다.
- **archive 안의 옛 명명**: 그대로 유지 (history 보존)

### 7.5 디렉토리 명명

**확정 표준**:
- **일반 디렉토리 = kebab-case** (예: `feature-planning/`, `cq-workflow/`, `cq-data-quality/`, `data-integrity/`, `orphan-recovery/`, `domain-vocab/`, `improvement-plans/`, `known-limitations/`)
- **Python 패키지 = snake_case** (예: `llm_quality/`, `common/`, `ontology_verification/`) — `__init__.py` 또는 import 의존이 있는 디렉토리만 예외
- **3GPP/표준 약어 = 대문자** (`RAN1~5/`, `TR/`, `TS/`, `CR/`)
- **신원 이름** = 식별자 그대로 (`CP_SW_team/` · `CP_modem_team/` · `sr_standards_board/` · `LTM_probe/`) — `axis.py` 의 `KINDS_BY_PATH` 가 케이스 자리의 허용 이름으로 **선언한** 것이며, kebab 로 고치면 그 이름을 인용하는 케이스 ID·게이트 키·익명 라벨 매핑이 어긋난다. 이 갈래는 kebab 규칙의 대상이 아니다

**검증 도구 — 모집단과 예외는 검사기가 아니라 이 표가 정한다**:
- 검사기는 `scripts/common/data-integrity/check_directory_policy.py` 의 검사 4 다.
- **모집단** = `docs/` · `scripts/` · `logs/common/` 아래 **전 깊이**의 디렉토리. `logs/tsg` · `logs/capability` · `logs/publication` 은 밖이다 — 그 아래 이름은 수동으로 정하는 대신 실행기가 회의·에포크·샤드별로 생성하므로(`20260908_RAN4_86bis` · LibreOffice 가 스스로 만드는 `uno_packages`) 명명 규약의 적용 대상이 아니다. 수동으로 정한 이름이 해당 경로에 추가되면 모집단을 넓힌다.
- **예외는 지어내지 않고 선언에서 전사한다** — `axis.ALL_PARTITIONS` · `axis.TSG_REGISTRY[*]["ftp_root"]` · `axis.WG_REGISTRY[*]["meeting_folder_prefixes"]` · `axis.KINDS_BY_PATH` 의 케이스 자리, 그리고 위 확정 표준의 3GPP 약어·`.py` 파일을 포함한 디렉토리(= import 경로로 사용되는 디렉토리). 이 목록 밖의 형태를 면제하려면 **먼저 여기에 적는다**; 검사 조건을 정의하지 않고 집계한 건수는 모집단의 전수 결과로 볼 수 없다(§7.3).
- **잔여**는 `docs/common/baselines/directory_naming_baseline.json` 에 **개별 경로 목록으로** 기록해 고정한다(개수가 아니다). 동결 목록이 없으면 통과가 아니라 **FAIL** 이고, `--freeze`는 수동으로만 실행한다(§5.2 · `docs/common/baselines/README.md`).

**archive 정책**: `_archive/` 프리픽스 디렉토리 신설 금지. git history로 대체. 활성 자료는 `pending-tasks/`, 학술 trace는 `<topic>-trace/` 활성 명명 사용.

**rename 시 필수**: README + 모든 cross-link + scripts 경로 + 메모리 동시 업데이트 + 활성 도구 재실행 검증.
