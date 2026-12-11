# RAN2 Phase-1: Knowledge Graph Construction

## 개요

3GPP RAN2 의 TDoc 목록(TDoc List 엑셀)에 담긴 메타데이터로 Knowledge Graph 를 만든다.

## 목표

- **사용자**: 표준화 엔지니어
- **핵심 기능**: TDoc 검색, 문서 사이 관계 추적, 회사별 기고 분석, 이력 조회
- **검증 질문(Competency Questions, CQ)**: 25개

## 입력 데이터

| 입력 | 형태 | 경로 |
|------|------|------|
| TDoc List (엑셀) | 정형 | `ontology/input/tsg/RAN/formal/meetings/RAN2/TDoc_List/` (파일 64개) |

파일은 64개지만 같은 회의의 목록이 두 벌씩 들어온 경우가 3건(#93-BIS, #95-BIS, #131bis) 있어 회의는 61개가 된다. 두 벌은 행 단위로 합치고, 합친 내역은 출력 폴더의 `duplicate_input_merge.txt` 에 남는다.

> 주의: 한 목록 안에서도 같은 번호가 두 번 나올 수 있고, 그 둘이 한 문서가 아닐 때가 있다. `TDoc_List_Meeting_RAN2#98.xlsm` 은 `R2-1705368` 부터 `R2-1705374` 까지 일곱 번호마다 화웨이 측 행과 퀄컴 행을 하나씩 두며, 두 행은 제목 · 제출처 · 연락처 번호(`Contact ID`)가 모두 다르다. 열네 행 모두 상태가 `withdrawn` 이고, 회의 문서 폴더(`data/corpus/tsg/RAN/formal/meetings/RAN2/` 아래 `TSGR2_98`)에는 이 일곱 번호의 문서가 없다. 두 행을 열 단위로 합치면 빈 칸 채움이 화웨이 행의 빈 초록에 퀄컴 행의 초록을 넣어, 초록이 비어 있던 화웨이 문서 여섯 건(`R2-1705369` 부터 `R2-1705374` 까지)의 `abstract` 가 다른 문서의 글이 된다. `R2-1705368` 의 화웨이 행은 초록 칸이 이미 차 있어 빠진다. 그래서 `03_tdoc_instances.py` 의 `_identity_collision` 은 세 열이 모두 값이 있고 모두 다를 때 두 행을 합치지 않고 먼저 온 행만 남기며, 그 내역을 `duplicate_input_merge.txt` 의 "제목 · 제출처 · 연락처 번호가 모두 달라 합치지 않고 먼저 온 행을 남김" 절에 적는다. 버린 퀄컴 행의 문서는 KG 에 들어가지 않는다. 또 이 짝의 두 행은 `CR` · `CR revision` 열을 똑같이 들고 있는데 `Spec` 열은 대부분 다르므로, 그 CR 번호가 어느 행의 문서 것인지는 목록만으로 가를 수 없다. 남긴 행이 KG 에 들고 간 CR 번호도 그 문서의 번호라고 확인된 값이 아니다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | 온톨로지 설계(Spec) → Spec 검증(22개 항목, 9건 수정) → JSON-LD 인스턴스 생성 → Spec 대비 검증 | [step1_ontology.md](step1_ontology.md) |
| Step-2 | Neo4j 적재(Cypher) → CQ 25개 Cypher 검증 | [step2_database.md](step2_database.md) |

CQ 검증은 Step-2 에서 수행하고, 자연어 질의 응답은 `scripts/capability/answer/answer_pipeline/` 이 맡는다.

### 이전 질의 인터페이스 실행 기록

이전 외부 LLM 기반 Text-to-Cypher 실행(`google/gemini-2.5-flash`)은 25문항 중 23 PASS · 2 NO_DATA 였다.
NO_DATA 두 건은 생성된 Cypher 의 관계 방향 반전과 실데이터에 해당 건이 없는 사례였다.
당시 생성기는 저장소에 등재되지 않았고 실행 로그도 제거된 상태다. 현재 Phase-1 검증 근거는
Step-2 의 `cq_cypher_results.json` 이며, 모델 호출 범위는 [AGENTS.md](../../../../../../AGENTS.md) §1.2 를 따른다.

## RAN2 데이터의 특징

- TDoc 번호: `R2-NNNNNNN`
- bis 회의 표기: `bis`
- TDoc List 중복: 위 「입력 데이터」의 3개 회의는 목록이 두 벌이다. TDoc 번호(`tdocNumber`) 기준으로 중복을 없앤다.
- 열 이름 변형: 초기 .xlsm 3건은 `TDoc #`, `CR #` 처럼 표준과 다른 열 이름을 써서 표준 이름으로 맞춘다.
- `revisedTo` · `replyTo` 는 값이 여러 개일 수 있어 개수 제약(cardinality)을 `0..*` 로 둔다.
- Company 노드의 최소 기고 수는 `01_company_normalization.py --min-company-tdocs`로 지정하며 기본값은 10이다. 아래 기존 개발 환경의 측정에서는 10건 이상인 Company 279개를 만들었고, 그보다 적게 기고한 회사를 가리키는 `submittedBy` 값 1,854개(서로 다른 값 860개)는 가리킬 노드가 없다. 검증 리포트는 이를 오류가 아닌 참고사항으로 세고, Neo4j 적재는 `MATCH` 로 회사를 찾으므로 이 값들은 `SUBMITTED_BY` 관계가 되지 않는다.
- 열 이름과 값이 어긋나면 멈춘다. TDoc List 를 열 이름으로 읽기 때문에, 본문에 열이 하나 더 끼어 값이 한 칸씩 밀려도 오류가 나지 않는다. 그래서 `02_reference_classes.py` 와 `03_tdoc_instances.py` 는 날짜 열(`Reservation date` · `Uploaded`)에 날짜가 아닌 값이, 참조 열(`Is revision of` · `Revised to` · `Reply to` · `Reply in` · `Original LS`)에 날짜가 들어 있으면 멈춘다(`tdoc_list_binding.py`). 빈 문자열과 pandas 결측값은 빈 칸으로 처리하고, 값이 있는 칸의 결속을 확인한다.
- 주의: 날짜 칸은 회의마다 목록 파일을 내보낸 곳의 지역 설정을 따라 글로 적혀 있기도 하다. 12시간 꼴(`9/28/2025 11:21:22 PM`)은 월이 먼저이고 24시간 빗금 꼴(`19/07/2024 09:44:47`)은 일이 먼저이므로, `03_tdoc_instances.py` 의 `safe_datetime` 이 두 꼴을 각각의 순서로 읽어 ISO 로 바꾼다. 날짜 없이 시각만 든 칸(`00:00:00`, 엑셀 값 0)은 날짜가 없으므로 값을 두지 않는다. 글을 그대로 두면 ISO 값과 섞여 날짜 비교와 정렬이 틀린다.
- Neo4j: 컨테이너 `neo4j-tdoc-ran2`, 포트 7475(HTTP) / 7688(Bolt)

## 주요 수치

아래 수치는 기존 개발 환경의 출력 파일과 `logs/tsg/RAN/formal/RAN2/phase-1/VALIDATION_REPORT.md`에서 확인한 관측값이다. 각 PC에서는 선택한 입력으로 생성·적재·검증을 실행하고 해당 결과를 확인한다.

| 항목 | 값 |
|------|-----|
| TDoc List 파일 | 64개 (회의 61개) |
| JSON-LD TDoc | 124,271건 = Tdoc 78,518 + CR 35,953 + LS 9,800 |
| JSON-LD 참조 클래스 | Meeting 61 · Release 15 · Company 279 · Contact 1,817 · WorkItem 779 · AgendaItem 9,192 · Spec 85 · WorkingGroup 142 |
| JSON-LD 검증 | 인스턴스 수(클래스별 · 합계) · 필수 속성 · 내부 참조 PASS, Enum 값 WARN. 합계의 기대값은 클래스별 기대값의 합이다 |
| CQ Cypher 검증 | 25/25 PASS (`cq_cypher_results.json`, dataset_hash `c48dee911442ec9d`) |
| Neo4j TDoc 노드 | 124,292건 (RAN2 Neo4j 에서 센 값, JSON-LD 보다 21건 많다) |
| Neo4j 전체 노드 · 관계 | 305,431 · 1,690,690 (같은 DB 의 모든 Phase 를 합친 값) |

참고:

- Neo4j 의 TDoc 노드가 JSON-LD 보다 21건 많다. 21건 모두 JSON-LD 에는 없고 Phase-6 이 회의 문서에서 복원한 노드다(`_createdBy` 가 `phase-6-backfill`). baseline_snapshot_2026-09-15.md (개발 원본의 역사·참고 자료, 배포 제외: `docs/common/baselines/baseline_snapshot_2026-09-15.md`) 의 `tdoc_absence_accounting` 표는 그 시점 적재본을 124,298건으로 적었는데, 그때 있던 5건은 번호 끝에 마침표나 보이지 않는 문자(U+200E)가 붙은 노드였고 `scripts/tsg/RAN/formal/common/prune_stale_backfill.py` 가 지웠다. 같은 `phase-6-backfill` 노드 가운데 다른 WG 의 번호인 `R1-1810002`(RAN2#103 폴더에 든 RAN1 문서의 사본)도 지웠다. 옛 이름 노드가 다시 생기는지는 `scripts/common/data-integrity/check_kg_tdoc_identity.py` 가, 다른 WG 번호 노드가 다시 생기는지는 `scripts/common/data-integrity/check_tdoc_number_issuer.py` 가 본다.
- Neo4j 의 Company 노드는 279개로 JSON-LD(279개)와 같다.
- Neo4j 의 노드 수와 관계 수는 Phase-1 만의 값이 아니다. Phase-2~5 적재, Phase-10/11 의 증분 적재, 고아 노드 복구가 같은 DB 에 쌓인다. 레이블 · 관계 유형별 수는 [step2_database.md](step2_database.md) 에 있다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN2/phase-1/
├── README.md                                    # 이 문서
├── step1_ontology.md                            # Step-1 상세
├── step2_database.md                            # Step-2 상세
└── design-spec/
    └── tdoc_ontology_specs(Tdoc_list).md        # Spec (1,807줄)

scripts/tsg/RAN/formal/RAN2/phase-1/
├── jsonld/                                      # JSON-LD 생성
│   ├── 01_company_normalization.py
│   ├── 02_reference_classes.py
│   ├── 03_tdoc_instances.py
│   ├── 04_validation.py
│   ├── meeting_id.py                            # 파일 이름에서 회의 id 를 뽑는다
│   ├── submitter_roles.py                       # Source 칸의 역할 표기를 떼어 낸다
│   └── tdoc_list_binding.py                     # 열 이름과 그 아래 값이 제자리에 붙었는지 확인한다
├── neo4j/                                       # Neo4j 적재
│   ├── docker-compose.yml
│   └── 01_load_kg.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/output/tsg/RAN/formal/instances/phase-1/RAN2/   # JSON-LD 9개 + 처리 기록 2개, 약 93 MiB
logs/tsg/RAN/formal/RAN2/phase-1/cq_test_dataset.json     # CQ 데이터셋 (25개)
logs/tsg/RAN/formal/RAN2/phase-1/cq_cypher_results.json   # CQ Cypher 검증 결과
logs/tsg/RAN/formal/RAN2/phase-1/VALIDATION_REPORT.md     # JSON-LD 검증 리포트
```

## 관련 문서

- [Step-1: 온톨로지 구축](step1_ontology.md)
- [Step-2: Database 구축](step2_database.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)
- [착수 전 조사](../phase-0/ran2_pre_research.md)

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
