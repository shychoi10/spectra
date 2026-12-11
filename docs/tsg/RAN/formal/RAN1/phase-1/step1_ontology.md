# Step-1: Ontology 구축

## 개요

3GPP TDoc 메타데이터(Excel)를 기반으로 Knowledge Graph의 Ontology를 설계하고 인스턴스를 생성한다.

아래 완료 표시와 수치는 초기 설계·검증 및 후속 JSON-LD 생성 시점의 기록이다. 현행 생성 결과는 입력 범위와 실행 로그를 함께 확인한다.

## Stage 구조

| Stage | 내용 | 산출물 | 상태 |
|----------|------|--------|------|
| 1-1: Turtle 스키마 생성 (TBox) | Ontology 101 7단계 + TTL 생성 | `tdoc-ontology.ttl` | ✅ 완료 |
| 1-2: 데이터 검증 | Spec vs 실제 데이터 비교 | 검증 리포트 | ✅ 완료 |
| 1-3: 인스턴스 생성 (ABox) | 4단계 파이프라인 구현 | `*.jsonld` (9개) | ✅ 완료 |
| 1-4: Spec 대비 검증 | 구현 결과 vs Spec 검증 | 검증 리포트 | ✅ 완료 |

---

## Stage 1-1: Ontology 설계 및 Turtle 스키마 생성 (TBox) ✅

**Spec 문서**: [design-spec/tdoc_ontology_specs(Tdoc_list).md](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)

**출력 파일**: [`ontology/schema/tdoc-ontology.ttl`](../../../../../../ontology/schema/tdoc-ontology.ttl)

### Ontology 101 진행 결과

| Step | 내용 | 결과 |
|------|------|------|
| Step 1 | Domain/Scope, CQ 정의 | CQ 25개 확정 |
| Step 2 | 기존 Ontology 재사용 | DC, FOAF, SKOS 참조 |
| Step 3 | 중요 용어 나열 | 61개 (Class 11, OP 15, DP 35: aliases 포함) |
| Step 4 | 클래스/계층 정의 | 11개 클래스 (Tdoc, CR, LS 등) |
| Step 5 | 속성 정의 | 50개 (OP 15, DP 35: aliases 포함) |
| Step 6 | 제약조건 정의 | Cardinality, Enum 등 |
| Step 7 | 인스턴스 생성 명세 | 4단계 파이프라인 설계 |

### Turtle 스키마 (TBox) 검증 결과

| 항목 | 결과 |
|------|------|
| 구문 검증 | ✅ Valid (rdflib) |
| 트리플 수 | 277 |
| 클래스 수 | 11 |
| Object Property | 15 |
| Data Property | 35 (aliases 포함) |
| 클래스 계층 | ✅ CR, LS rdfs:subClassOf Tdoc |
| 역관계 | ✅ isRevisionOf ↔ revisedTo, replyTo ↔ replyIn |

### 클래스 구조

```
Tdoc
├── CR (Change Request)
└── LS (Liaison Statement)

Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup
```

---

## Stage 1-2: 데이터 검증 ✅

**검증 범위**: RAN1#84 ~ RAN1#122b (59개 미팅, 123,677 TDocs)

### 검증 결과 요약

| 항목 | 결과 | 비고 |
|------|------|------|
| 컬럼 구조 | ✅ 일치 | 31/36 컬럼 (#107b-e 기준 분리) |
| Enum 값 | ✅ 업데이트 완료 | Type 6개, Status 5개, Release 7개 추가 |
| Company 정규화 | ⚠️ 필요 | 1,167개 → ~300개 예상 |
| 데이터 무결성 | ✅ 양호 | 필수 컬럼 값 존재 |

### Enum 업데이트 내역

| Enum | 추가된 값 |
|------|-----------|
| Type | draft TS, pCR, response, WID new, SID new, WI summary |
| Status | available (24,881건), reserved, merged, not concluded, conditionally agreed |
| Release | Rel-8 ~ Rel-14 (레거시) |
| CR Category | C (Functional modification), E (Early implementation) |

### 정규화 필요 항목

| 항목 | 정규화 필요 | 이유 |
|------|-------------|------|
| **Company** | ✅ 필수 | 대소문자, 변형, 역할 포함, 괄호 이슈 |
| WorkItem | ❌ | 일관된 코드명 |
| WorkingGroup | ❌ | 표준 약어 (RAN1, SA2 등) |
| Spec | ❌ | 숫자 형식 (38.212) |
| Agenda | ❌ | 번호 체계 (9.1, 9.1.1) |
| Contact | ❌ | Contact ID로 고유 식별 |

### 클래스별 인스턴스 수 (59개 미팅 기준)

| 클래스 | 수 | 비고 |
|--------|-----|------|
| Tdoc (일반) | 105,412 | discussion, other 등 |
| CR | 10,544 | CR, draftCR, pCR |
| LS | 6,301 | LS in, LS out |
| Meeting | 59 | |
| Company | ~300 | 정규화 후 |
| Contact | 993 | |
| WorkItem | 419 | |
| AgendaItem | 6,434 | JSON-LD 단계 meeting+agendaNumber 복합키 dedup |
| Release | 13 | Rel-8 ~ Rel-20 |
| Spec | 85 | |
| WorkingGroup | 118 | |
| **총계** | **~125,000+** | |

---

## Stage 1-3: 인스턴스 생성 ✅

### 구현 결과

#### Stage 구성

| Stage | 목표 | 산출물 | 상태 |
|-------|------|--------|------|
| A | Company 정규화 | `company_aliases_significant.json` (225개) | ✅ 완료 |
| B | Reference 클래스 생성 | 8개 클래스 인스턴스 (JSON-LD) | ✅ 완료 |
| C | Tdoc/CR/LS 생성 | 127,149개 문서 인스턴스 | ✅ 완료 |
| D | 검증 | `logs/tsg/RAN/formal/RAN1/phase-1/VALIDATION_REPORT.md` | ✅ 완료 |

모든 단계가 규칙 기반이다. LLM 을 부르는 단계는 없다. Company 정규화도 정규식 추출과 별칭 규칙으로 한다(`01_company_normalization.py`).

### 스크립트 구조

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN1/TDoc_List/  # 62개 TDoc_List Excel
├── intermediate/tsg/RAN/formal/RAN1/phase-1/
│   ├── company_raw.json                           # 정규식 추출 결과
│   ├── company_aliases.json                       # 별칭 정규화 결과 (규칙 기반)
│   └── company_aliases_significant.json           # 최소 기고 수 필터 결과 (--min-company-tdocs, 기본 10)
└── output/tsg/RAN/formal/instances/phase-1/RAN1/  # JSON-LD 출력

scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/            # 구현 스크립트
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # 파일 이름에서 회의 id 를 뽑는다 (02 · 03 공용)
├── submitter_roles.py      # Source 칸의 역할 표기를 떼어 낸다 (01 · 03 공용)
└── tdoc_list_binding.py    # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다
```

### 구현 체크리스트 ✅

- [x] Stage A: Company 정규화
  - [x] 정규식 기반 역할 분리
  - [x] 고유 회사명 추출 (962개)
  - [x] 규칙 기반 정규화 (692개)
  - [x] 빈도 필터링 (10건+ → 225개)
- [x] Stage B: Reference 클래스
  - [x] Meeting (62)
  - [x] Release (13)
  - [x] Company (225)
  - [x] Contact (1,048)
  - [x] WorkItem (429)
  - [x] AgendaItem (6,562)
  - [x] Spec (76)
  - [x] WorkingGroup (140)
- [x] Stage C: Tdoc/CR/LS
  - [x] Tdoc (109,902)
  - [x] CR (10,820)
  - [x] LS (6,427)
- [x] Stage D: 검증
  - [x] 인스턴스 수 검증 ✅
  - [x] 필수 속성 검증 ✅
  - [x] 참조 무결성 검증 ✅
  - [x] Enum 값 검증 ✅

### 최종 통계

| 항목 | 수 |
|------|-----|
| 총 인스턴스 | 135,704 |
| 총 파일 크기 | 약 86 MiB (90,262,589 바이트, JSON-LD 9개) |
| 검증 결과 | ✅ 모든 검증 통과 |

### specTitle 매핑 시스템

Spec 인스턴스에 `specTitle` 속성을 추가하기 위해 중앙 매핑 파일을 사용한다.

**데이터 소스**: `ontology/input/spec_titles.json`

| 항목 | 설명 |
|------|------|
| 용도 | specNumber → specTitle 조회 (Phase-1/4/5 JSON-LD 생성) |
| 출처 | 로컬 3GPP 원문 아카이브의 표지 제목. 항목별 원문 경로·SHA·판·release 는 `ontology/input/spec_titles.provenance.json` |
| 매핑 수 | 69개 Spec (RAN1~5 공용). 로컬 코퍼스에 원문이 없는 12개는 provenance 파일의 `excluded` 에 이유와 함께 둔다 |
| 키 | 소수점 셋째 자리까지 쓴 정규 번호만 쓴다(예: `38.300`). 약어 키와 별칭 표는 두지 않는다 |

#### Spec 번호의 끝자리 0

TDoc_List 의 Spec 칸이 엑셀 숫자 셀이면 pandas 가 float 로 읽어 끝자리 0 이 빠진다(38.300 → 38.3). `02_reference_classes.py` 의 `normalize_spec_number` 가 숫자 셀을 소수점 셋째 자리로 되돌린 뒤 정규 번호로 사전을 조회하므로, 사전에는 약어 키를 넣지 않는다.

### 출력 파일

| 파일 | 인스턴스 | 크기 |
|------|---------|------|
| tdocs.jsonld | 127,149 | 84.3 MB |
| agenda_items.jsonld | 6,562 | 1.4 MB |
| contacts.jsonld | 1,048 | 0.2 MB |
| work_items.jsonld | 429 | 0.1 MB |
| companies.jsonld | 225 | 0.1 MB |
| working_groups.jsonld | 140 | 0.0 MB |
| specs.jsonld | 76 | 0.0 MB |
| meetings.jsonld | 62 | 0.0 MB |
| releases.jsonld | 13 | 0.0 MB |

> 위 수치는 **JSON-LD 단계**의 당시 디스크 실측(9파일 합계 135,704, README의 JSON-LD 기록과 같음)이다. JSON-LD 단계에는 비-TDoc(참가자 명단) graceful-skip, AgendaItem 복합키(meeting+agendaNumber) dedup, Spec 번호 정규화 등 구조 보정이 반영되어 있다. 이 기록의 `meetings.jsonld`는 `-e` 변종을 구분한 62개다. 현행 Neo4j 적재기는 JSON-LD의 `@id`로 Meeting을 MERGE하므로 일반 회의와 전자 회의의 신원을 각각 유지하며 `canonicalMeetingNumber`는 속성으로 보존한다. 구조 보정 이전의 Neo4j 스냅샷과 이 JSON-LD 기록은 적용 범위가 다르다(예: AgendaItem JSON-LD 6,562 ↔ 스냅샷 1,335). Phase-2~11 보강분을 포함한 DB 집계는 해당 실행 시점과 범위를 함께 확인한다.

---

## 데이터 소스

**입력**: `ontology/input/tsg/RAN/formal/meetings/RAN1/TDoc_List/*.xlsx` (62개 파일)

**출력**:
- **TBox (스키마)**: `ontology/schema/tdoc-ontology.ttl` (Stage 1-1 표의 277 triples · 클래스 11 과 후속 집계 1,138 triples · 클래스 32 는 각 실행 시점의 기록이다. 현행 스키마는 이 정본 파일을 따른다)
- **ABox (인스턴스)**: `ontology/output/tsg/RAN/formal/instances/phase-1/RAN1/*.jsonld` (135,704 instances, 9파일 합계)

---

## Stage 1-4: Spec 대비 검증 ✅

### 검증 요약

| 검증 영역 | 결과 |
|-----------|------|
| 인스턴스 수 (11개 클래스) | ✅ 모두 Spec 범위 내 |
| 클래스 계층 (Tdoc→CR/LS) | ✅ 정확히 일치 |
| Type→클래스 매핑 (16개) | ✅ 모두 정확 |
| 속성 구현 (49개) | ✅ 모두 구현 |
| Enum 값 (45개+) | ✅ 모두 유효 |
| 네임스페이스 (4개) | ✅ 정확히 일치 |
| 4단계 파이프라인 | ✅ 준수 |
| 검증 리포트 형식 | ✅ Spec 형식 |

### 경미한 차이점

| 항목 | Spec | 실제 | 영향 |
|------|------|------|------|
| Contact | 993 | 1,048 | 없음 (graceful-skip 후 참조 contact 포함) |
| Spec | 85 | 76 | 미미 (데이터 누락) |
| 정규화 방식 | 당시 LLM 활용안 | 규칙 기반 구현 | 정규식·별칭 규칙으로 생성; 방식 간 결과 동등성은 별도 비교 대상 |

### 최종 판정

당시 검증 기록에서는 위 항목의 명세 대응을 확인했다. 현행 구현의 지원 범위는 정본 스키마, 생성기·적재기 및 현재 실행 결과를 함께 대조한다.

---

## 관련 문서

- [Phase-1 Overview](README.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)
