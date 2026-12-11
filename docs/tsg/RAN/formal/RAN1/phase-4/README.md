# RAN1 Phase-4: CR Ontology Extension

## 개요

RAN1 Change Request(CR) 문서의 본문 내용(변경 이유, 변경 요약, 승인되지 않을 때의 영향)과 다른 Spec 에 미치는 영향을 뽑아 Knowledge Graph 를 넓힌다. Phase-1~3 데이터와 이어 Resolution → CR → TS 절까지 따라갈 수 있게 한다.

## 목표

- **데이터**: CR 문서 2,795개 + Cover Sheet 650개 (Rel-15 ~ Rel-20, Rel-20 은 팩 1개)
- **핵심 기능**: CR 변경 이유 추적, 다른 Spec 영향 분석, CR Pack 단위 분석, Phase-1~3 연계
- **검증 질문(CQ)**: 15개 (페르소나 시나리오 기반, `logs/tsg/RAN/formal/RAN1/phase-4/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 용도 |
|------|------|------|
| CR 문서 (Word 2,795개) | `data/corpus/tsg/RAN/formal/change-requests/RAN1/derived/Rel-{NN}/TSG/{RP 번호}/` | 변경 이유 · 변경 요약 · 영향 받는 절(clausesAffected) · 다른 Spec 영향 추출 |
| Cover Sheet (Word 650개) | 같은 폴더 | CR Pack 정보와 TSG 회의 추출 |
| Phase-1 KG | Neo4j | CR · Tdoc · Spec · Meeting 연결 |
| Phase-3 KG | Neo4j | 절 연결 (clausesAffected → Section) |

CR 문서 2,795개 가운데 같은 CR 의 중복 615개와 CR 서식이 없는 문서 1개(`no_cr_form`, [step1_cr_parsing.md](step1_cr_parsing.md) 의 주의)를 빼면 서로 다른 CR(tdocNumber 기준)은 2,120개다. 59개 파일은 파일 이름과 본문 모두에서 WG TDoc 번호를 읽지 못했다. 59개 모두 WG 를 거치지 않고 TSG 에 바로 낸 CR(RP 번호만 가진 문서)이고, 기록에서 빠지는 대신 RP 번호마다 하나씩 `tsg_direct_cr` 에 남는다(`ontology/output/tsg/RAN/formal/parsed_cr/RAN1/cr_documents.json` 의 `metadata`).

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | Cover Sheet 파싱 → CR 문서 파싱 → JSON-LD 생성 → JSON-LD 검증 | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | 인덱스 생성 → CRPack · Spec 노드 생성 → CR 속성 추가 → CRPack ↔ CR 관계 → 다른 Spec 영향 관계 → Section ↔ CR 관계 | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 15개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

현재 CQ 검증 근거는 `logs/tsg/RAN/formal/RAN1/phase-4/cq_cypher_results.json`의 Cypher 실행 결과다.

## 주요 수치

이하 집계와 CQ 결과는 기존 구축·검증 실행을 기록한다. 입력 범위와 실행 시점은 연결된 로그에서 대조한다.

아래 수치는 `ontology/output/tsg/RAN/formal/instances/phase-4/RAN1/` 의 JSON-LD 와 `logs/tsg/RAN/formal/RAN1/phase-4/` 의 생성 · 검증 로그에서 센 값이다.

| 항목 | 값 |
|------|-----|
| 처리한 CR 문서 | 2,795개 |
| 서로 다른 CR (tdocNumber) | 2,120개 |
| Cover Sheet | 650개 |
| CR Pack 후보 | 525개 (Rel-15 41 · Rel-16 158 · Rel-17 157 · Rel-18 101 · Rel-19 67 · Rel-20 1). 표지 없는 팩 디렉토리 가운데 R1 CR 이 하나도 없는 59개는 후보로 만들지 않는다 |
| CRPack | 522개. 후보 가운데 소속 CR 이 0개인 3개는 만들지 않는다(CRPack 은 CR 을 하나 이상 가져야 한다, hasCR `1..*`) |
| CR 확장 | 2,120개 (Spec 의 P4-V04 와 같다) |
| Section 확장 | 1,621개 (Spec 의 P4-V06 과 같다) |
| 새로 만든 Spec | 7개 |
| **인스턴스 합계** | **4,270개** (CRPack 522 + CR 확장 2,120 + Section 확장 1,621 + Spec 7) |

CRPack 이 되지 않는 팩 디렉토리는 두 부류다. 59개는 표지 없이 TSG 직접 제출 CR 하나만 든 팩 디렉토리(위 `tsg_direct_cr`)라 WG 번호를 가진 CR 이 없어 표지 단계에서 팩 후보가 되지 않는다. 3개(`RP-251576` · `RP-251587` · `RP-253016`)는 TSG 회의가 같은 CR 파일을 다른 RP 번호(`RP-251836` · `RP-251837` · `RP-253838`)로 다시 낸 팩의 앞 판이다. CR 은 소속 팩을 하나만 가지므로(`belongsToCRPack` 은 값이 하나뿐인 속성) 그 CR 은 TSG 회의 CR 시트의 판정이 앞서는 팩에 속한다. CR 시트는 이 CR 10개를 앞 판에 `reissued`, 다시 낸 팩에 `approved` 로 두므로 CR 은 다시 낸 팩에 속하고, 앞 판은 소속 CR 이 0개가 된다.

### CR 정보가 채워진 비율 (분모 = 서로 다른 CR 2,120)

| 필드 | 채워진 수 |
|------|---------|
| reasonForChange | 2,120 (100.0%) |
| summaryOfChange | 2,118 (99.9%) |
| consequencesIfNotApproved | 2,116 (99.8%) |
| clausesAffected | 2,099 (99.0%) |
| 다른 Spec 영향 | 296 (14.0%) |

### Release 별 CRPack

| Release | CRPack | 소속 CR (hasCR) | TSG 회의를 얻은 CRPack |
|---------|---------|-------|-----------------|
| Rel-15 | 41 | 266 | 41 |
| Rel-16 | 158 | 664 | 158 |
| Rel-17 | 157 | 601 | 157 |
| Rel-18 | 101 | 391 | 101 |
| Rel-19 | 64 | 196 | 64 |
| Rel-20 | 1 | 2 | 1 |
| **합계** | **522** | **2,120** | **522** |

Release 는 Cover Sheet 파싱 결과(`cover_sheets.json`)의 `release` 값이다. CRPack 노드에는 release 속성이 없다. CR 마다 소속 CRPack 은 정확히 하나다(`belongsToCRPack` 은 값이 하나뿐인 속성이다). 그래서 hasCR 합계 2,120 은 CR 확장 2,120 과 같다.

> 주의: 팩 표지에는 실렸으나 원본 팩 ZIP 에 CR 문서가 없는 CR 이 둘 있다. `RP-251576` 의 `R1-2505066`(36.211 CR0577)과 `RP-251587` 의 `R1-2505067`(38.214 CR0689)이다. 원본 `source/Rel-19/TSG/RP-251576.zip` · `RP-251587.zip` 의 목록에 그 CR 의 docx 가 없고, CR 시트의 그 팩 행에도 그 CR 이 없다. 그래서 두 CR 은 어느 팩에도 두지 않으며(hasCR · belongsToCRPack 없음) CR 확장(reasonForChange 등)도 없다. 소속 규칙은 [step1_cr_parsing.md](step1_cr_parsing.md) 의 주의에 있다. 파서 결함이 아니라 원본 자료의 누락이다.

### 관계

| 관계 | 방향 | 수 |
|------|------|------|
| `BELONGS_TO_CR_PACK` | CR → CRPack | 2,120 |
| `HAS_CR` | CRPack → CR | 2,120 (`BELONGS_TO_CR_PACK` 의 역방향) |
| `AFFECTS_CORE_SPEC` | CR → Spec (Core 영향) | 702 |
| `AFFECTS_TEST_SPEC` | CR → Spec (Test 영향) | 3 |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M 영향) | 2 |
| `MODIFIES_SECTION` | CR → Section | 6,141 (CR 1,962개에서 나온다) |
| `MODIFIED_BY_CR` | Section → CR | 6,141 (`MODIFIES_SECTION` 의 역방향) |

수치는 RAN1 Neo4j(7687)에서 센 값이고 JSON-LD 와 같다. 적재기는 소유 범위의 노드·관계·속성을 입력과 맞춘다(reconcile). 다른 단계에서 생성한 관계가 있는 노드는 보존하고 처리 결과를 보고한다.

### CR 이 고치는 절 연결

CR 의 clausesAffected 는 그 CR 의 release 에 맞는 Phase-3 Section(release 키를 가진 ID, 예: `38.201-Rel-16-3.3`)에 잇는다. 찾는 순서는 Phase-3 재적재 스크립트(`neo4j/migrate_to_release_aware.py`)와 같다. 같은 release 의 같은 절 → 그보다 이전 release 가운데 가장 최근 것 → 이후 release → 못 찾으면 버린다. release 를 모르면 최신 release 를 쓴다. 지금 결과는 같은 release 에서 찾은 6,137개 · 이후 release 에서 찾은 4개 · Phase-3 에 없는 Spec 이라 버린 540개 · 절이 없어 버린 16개다(`03_generate_cr_jsonld.log` 의 `Section resolve 통계`). 버린 수는 절 번호 후보마다 센다. Phase-3 가 RAN1 에서 파싱하는 TS 는 38.201 · 38.202 · 38.211~38.215 · 38.291 여덟 개라, 37.213(후보 195) · 38.901(107) · 36.213(60) · 36.212(56) 같은 다른 Spec 을 고치는 CR 의 절은 이을 Section 이 없다.

### 새로 만든 Spec

CR 문서의 Other specs 칸에 나오지만 Phase-1 에 없던 Spec 7개(`spec_dynamic.jsonld`): 28.212 · 38.101-1 · 38.101-3 · 38.133 · 38.304 · 38.321 · 38.473. 이 가운데 5개에 Spec 제목을 붙였다.

이 Spec 노드는 번호(specNumber)만 가진다. 원문이 `TS 38.101-1` 처럼 부분 번호를 적으면 부분 번호까지 읽는다(잘라 읽으면 실재하지 않는 `38.101` 이 된다).

## 기존 CQ 검증 결과

| 분류 | CQ 수 | 결과 |
|----------|--------|------|
| CQ1_CR변경근거 | 3 | 3/3 PASS |
| CQ2_CrossSpec영향 | 4 | 4/4 PASS |
| CQ3_CRPack분석 | 3 | 3/3 PASS |
| CQ4_연계분석 | 5 | 5/5 PASS |
| **합계** | **15** | **15/15 PASS** (`logs/tsg/RAN/formal/RAN1/phase-4/cq_cypher_results.json`) |

## 설계에서 정한 것

### Phase-1 CR 노드에 속성 더하기

CR 노드를 tdocNumber 로 `MERGE` 하고 CR 문서에서 뽑은 속성(reasonForChange, summaryOfChange, consequencesIfNotApproved)을 더한다. Phase-1 노드가 있으면 그 노드에 더하고, 없으면 `_createdBy = 'phase-4-backfill'` 노드를 새로 만든다. 지금 CR 2,120개 가운데 2,107개가 Phase-1 노드와 맞았고 13개는 backfill 노드다(생성 로그의 `Phase-1 매칭: 2107, 미매칭: 13`). 13개는 모두 RAN1#125 의 `R1-2605075` ~ `R1-2605160` 이고(팩 `RP-261339` ~ `RP-261350`), Phase-1 Tdoc List 가 아직 그 회의를 담지 않아서 생긴다. `clausesAffected` 속성은 Phase-1 적재기가 넣는다.

### CRPack

Cover Sheet 의 표에서 CR Pack ID(RP-XXXXXX), TSG 회의, CR 목록을 읽는다. CRPack 과 CR 은 `BELONGS_TO_CR_PACK` · `HAS_CR` 두 방향으로 잇는다.

### 다른 Spec 영향 관계 3종

CR 문서의 "Other specs affected" 칸에서 영향 유형(Core · Test · O&M)을 나눠 관계 3종을 만든다.

- `AFFECTS_CORE_SPEC`: Core specification 영향
- `AFFECTS_TEST_SPEC`: Test specification 영향
- `AFFECTS_OM_SPEC`: O&M specification 영향

### Graph DB 와 Vector DB 의 경계

reasonForChange · summaryOfChange · consequencesIfNotApproved 는 1~5문장의 짧은 정보라서 Graph DB 에 둔다. 변경 추적(Track Changes) 본문과 기술 표의 셀 내용은 Vector DB(Phase-8)가 맡는다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN1/phase-4/
├── README.md                          # 이 문서
├── step1_cr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Spec

scripts/tsg/RAN/formal/RAN1/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # Cover Sheet 파싱
│   ├── 02_parse_cr_documents.py       # CR 문서 파싱
│   ├── 03_generate_cr_jsonld.py       # JSON-LD 생성
│   └── 04_validate_cr_jsonld.py       # JSON-LD 검증
├── neo4j/
│   └── 01_load_cr_ontology.py         # Neo4j 적재
└── validation/
    ├── 01_create_cq_dataset.py        # CQ 데이터셋 생성
    └── 02_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_cr/RAN1/
├── cover_sheets.json                  # Cover Sheet 파싱 결과
└── cr_documents.json                  # CR 문서 파싱 결과

ontology/output/tsg/RAN/formal/instances/phase-4/RAN1/
├── crpacks.jsonld                     # CRPack 522개
├── cr_extensions.jsonld               # CR 확장 2,120개
├── section_extensions.jsonld          # Section 확장 1,621개
└── spec_dynamic.jsonld                # 새로 만든 Spec 7개

logs/tsg/RAN/formal/RAN1/phase-4/
├── 01_parse_cover_sheets.log          # Step-1 실행 로그
├── 02_parse_cr_documents.log
├── 03_generate_cr_jsonld.log
├── 04_validate_cr_jsonld.log
├── cq_test_dataset.json               # CQ 데이터셋 (15개)
└── cq_cypher_results.json             # CQ Cypher 검증 결과
```

## 관련 문서

- [Step-1: CR 파싱](step1_cr_parsing.md)
- [Step-2: Neo4j 적재](step2_neo4j_loading.md)
- [Step-3: CQ 검증](step3_validation.md)
- [CR Ontology Spec](design-spec/tdoc_ontology_specs%28CR%29.md)

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
