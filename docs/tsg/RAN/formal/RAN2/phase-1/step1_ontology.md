# Step-1: Ontology 구축

## 개요

3GPP RAN2 TDoc 메타데이터(Excel)를 기반으로 Knowledge Graph의 Ontology를 설계하고 인스턴스를 생성한다.

## Stage 구조

| Stage | 내용 | 산출물 | 상태 |
|-------|------|--------|------|
| 1-1: Ontology 설계 (Spec) | Ontology 101 7단계 | Spec 1,807줄 | ✅ 완료 |
| 1-2: Spec 검증 | 22개 항목 전수 검증 | 수정 9건 | ✅ 완료 |
| 1-3: 인스턴스 생성 (ABox) | 스크립트 01~04 | `*.jsonld` (9개) | ✅ 완료 |
| 1-4: Spec 대비 검증 | 구현 결과 vs Spec | 필수 검증 PASS · Enum WARN | ✅ 완료 |

---

## Stage 1-1: Ontology 설계 ✅

**Spec 문서**: [design-spec/tdoc_ontology_specs(Tdoc_list).md](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)

### Ontology 101 진행 결과

| Step | 내용 | 결과 |
|------|------|------|
| Step 1 | Domain/Scope, CQ 정의 | CQ 25개 확정 |
| Step 2 | 기존 Ontology 재사용 | DC, FOAF 참조 |
| Step 3 | 중요 용어 나열 | Class 11, OP 15, DP 35 |
| Step 4 | 클래스/계층 정의 | 11개 클래스 |
| Step 5 | 속성 정의 | 50개 (OP 15, DP 35) |
| Step 6 | 제약조건 정의 | Cardinality, Enum |
| Step 7 | 인스턴스 생성 명세 | 파이프라인 설계 |

### 클래스 구조

```
Tdoc
├── CR (Change Request)
└── LS (Liaison Statement)

Meeting, Company, Contact, WorkItem, AgendaItem, Release, Spec, WorkingGroup
```

---

## Stage 1-2: Spec 검증 (22개 항목) ✅

Phase-1 구현 전에 Spec을 실데이터와 대조하는 전수 검증 수행.

### 검증 항목

| 축 | 항목 수 | 결과 |
|----|--------|------|
| H (수평 비교) | 4 | PASS (1건 WARN) |
| V (수직 정합 — Step 간 일관성) | 7 | ALL PASS |
| D (실데이터 검증) | 9 | PASS (FAIL 2건 → 수정) |
| X (교차 검증) | 2 | PASS |

### 고친 9건

괄호 안의 수는 지금 JSON-LD 에서 다시 센 값이다.

| # | 고친 내용 |
|---|------|
| 1 | `crCategory` 의 숫자 코드 1, 2, 3 을 뺐다 (실제 데이터에 0건, 지금 값은 A~F) |
| 2 | `crRevision` 수치를 고쳤다 (11,781건, CR 35,953건의 32.8%) |
| 3 | Tdoc 합계를 중복 제거 기준으로 고쳤다 (124,271건) |
| 4 | `modifies` 의 개수 제약을 `1` → `0..*` 로 바꿨다 (pCR 은 Spec 이 비어 하한 0, 여러 Spec 을 함께 적는 경우가 있어 상한 *) |
| 5 | `revisedTo` 의 개수 제약을 `0..1` → `0..*` 로 바꿨다 (값이 여럿인 경우 242건) |
| 6 | `replyTo` 의 개수 제약을 `0..1` → `0..*` 로 바꿨다 (값이 여럿인 경우 197건) |
| 7 | 값이 하나뿐인 속성(Functional Property) 요약을 다시 정리했다 |
| 8 | Release 열 오염 비율을 뺐다 (실측 0%) |
| 9 | TDoc List 중복 파일을 반영해 수치를 중복 제거 기준으로 바꿨다 |

---

## Stage 1-3: 인스턴스 생성 ✅

### 파이프라인 구성

| Stage | 스크립트 | 산출물 |
|-------|---------|--------|
| A | `01_company_normalization.py` | `RAN2/company_aliases_significant.json` (279개) |
| B | `02_reference_classes.py` | 8개 참조 클래스 JSON-LD |
| C | `03_tdoc_instances.py` | Tdoc/CR/LS JSON-LD |
| D | `04_validation.py` | 검증 리포트 |

모든 단계가 규칙 기반이다. LLM 을 부르는 단계는 없다.

### Company 정규화 (Stage A)

- 괄호 안 쉼표를 보호한 뒤 역할 표기(괄호, 역할 접미사)를 떼어 낸다
- 고유 회사명을 뽑는다
- 내장 별칭 사전과 RAN2 입력으로 회사명을 정규화한다. RAN1 의 `company_aliases_significant.json` 이 있으면 보조 사전으로 함께 읽는다(대소문자, 표기 변형 통일). RAN2 만 구축할 때도 실행할 수 있다
- 별칭까지 합친 최소 기고 수는 `--min-company-tdocs`로 지정한다(기본 10). 아래 측정의 Company 279개는 10건 이상 기준이다

### 주요 구현 포인트

- **revisedTo/replyTo/replyIn 다중값**: 칸이 TDoc 번호와 구분 부호(`,` · `/` · 괄호 · `=` 등)로만 이루어지면 번호마다 참조 하나로 나눠 list 로 둔다. 문서 제목 같은 글이 섞이면 칸 전체를 참조 하나로 둔다
- **컬럼명 정규화**: `.xlsm` 파일의 `TDoc #` → `TDoc` 등 5개 매핑
- **tdocNumber dedup**: 같은 회의의 목록이 두 벌인 파일(#93-BIS · #95-BIS · #131bis)에서 겹친 3,524행(입력 127,795행 → 고유 124,271건)을 앞 행에 열 단위로 합친다. 빈 칸 채움과 값이 달라 먼저 온 값을 남긴 기록은 출력 폴더의 `duplicate_input_merge.txt` 에 있다
- **bis 정규화**: BIS/Bis/bis → 소문자 `bis` 통일
- **Release 방어 필터**: `Rel-` 접두사만 허용

### 출력 파일

| 파일 | 인스턴스 | 크기 (MiB) |
|------|---------|------|
| tdocs.jsonld | 124,271 | 90.7 |
| agenda_items.jsonld | 9,192 | 1.9 |
| contacts.jsonld | 1,817 | 0.3 |
| work_items.jsonld | 779 | 0.1 |
| companies.jsonld | 279 | 0.1 |
| working_groups.jsonld | 142 | 0.0 |
| specs.jsonld | 85 | 0.0 |
| meetings.jsonld | 61 | 0.0 |
| releases.jsonld | 15 | 0.0 |
| **총계** | **136,641** | **~93.2 MB** |

크기는 MiB 이고, 9개 파일 합계는 약 93.2 MiB 다. 출력 폴더에는 이 밖에 처리 기록 `duplicate_input_merge.txt` · `skipped_non_tdoc_files.txt` 가 있다. Neo4j 의 수치는 Phase-2~11 적재가 같은 DB 에 쌓여 이 표보다 크다([step2_database.md](step2_database.md)).

### specTitle 매핑 시스템

Spec 인스턴스에 `specTitle` 속성을 추가하기 위해 중앙 매핑 파일을 사용한다.

**데이터 소스**: `ontology/input/spec_titles.json`

| 항목 | 설명 |
|------|------|
| 용도 | specNumber → specTitle 조회 |
| 출처 | 로컬 3GPP 원문 아카이브의 표지 제목. 항목별 원문 경로·SHA·판·release 는 `ontology/input/spec_titles.provenance.json` |
| 매핑 수 | 69개 Spec (RAN1~5 공용). 로컬 코퍼스에 원문이 없는 12개는 provenance 파일의 `excluded` 에 이유와 함께 둔다 |
| 키 | 소수점 셋째 자리까지 쓴 정규 번호만 쓴다(예: `38.300`). 약어 키와 별칭 표는 두지 않는다 |

#### Spec 번호의 끝자리 0

TDoc_List 의 Spec 칸이 엑셀 숫자 셀이면 pandas 가 float 로 읽어 끝자리 0 이 빠진다(38.300 → 38.3, 38.340 → 38.34). `02_reference_classes.py` 의 `normalize_spec_number` 는 숫자 셀을 소수점 셋째 자리로 되돌리고, `TS` · `TR` 접두사와 `NN NNN` 공백 표기를 고치며, spec 번호 꼴이 아닌 값은 버린다.

### 스크립트 구조

```
ontology/
├── input/tsg/RAN/formal/meetings/RAN2/TDoc_List/  # TDoc_List Excel 64개
├── intermediate/tsg/RAN/formal/
│   ├── RAN2/phase-1/company_raw.json              # 정규식 추출 결과
│   └── RAN2/phase-1/company_aliases.json          # 별칭 정규화 결과 (규칙 기반)
└── output/tsg/RAN/formal/instances/phase-1/RAN2/  # JSON-LD 출력

scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/
├── 01_company_normalization.py
├── 02_reference_classes.py
├── 03_tdoc_instances.py
├── 04_validation.py
├── meeting_id.py           # 파일 이름에서 회의 id 를 뽑는다 (02 · 03 공용)
├── submitter_roles.py      # Source 칸의 역할 표기를 떼어 낸다 (01 · 03 공용)
└── tdoc_list_binding.py    # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다
```

---

## 데이터 소스

**입력**: `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/*.xlsx` / `*.xlsm` (64개 파일, 회의 61개)

**출력**:
- **TBox (스키마)**: `ontology/schema/tdoc-ontology.ttl` (RAN1과 공유)
- **ABox (인스턴스)**: `ontology/output/tsg/RAN/formal/instances/phase-1/RAN2/*.jsonld` (136,641 instances, 9파일 합계)

---

## Stage 1-4: Spec 대비 검증 ✅

| 검증 항목 | 결과 |
|----------|------|
| Tdoc 분류 (Tdoc 78,518 / CR 35,953 / LS 9,800) | ✅ Spec 일치 |
| 필수 속성 null | ✅ 0건 |
| Enum 값 | WARN — releaseName `Rel-21` 1건(`04_validation.py` 의 `KNOWN_WARN_AXES` 에 선언돼 종료 코드 0) |
| 내부 참조 | ✅ (외부 참조는 정상 미매칭) |

---

## 관련 문서

- [Phase-1 Overview](README.md)
- [Step-2: Database 구축](step2_database.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)
