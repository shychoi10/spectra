# RAN2 Phase-4: CR Ontology Extension

## 개요

RAN2 CR(Change Request) 문서의 본문(변경 이유 · 변경 요약 · 승인되지 않을 때의 영향)과 다른 Spec 에 미치는 영향을 뽑아 Knowledge Graph 에 더한다. Phase-1~3 데이터와 이어 Resolution → CR → TS 절까지 따라갈 수 있게 한다.

## 목표

- **데이터**: Rel-15 ~ Rel-19 CR 문서와 CR 묶음(CR Pack)의 표지(Cover Sheet)
- **핵심 기능**: CR 변경 이유 추적, 다른 Spec 영향 분석, CR Pack 단위 분석, Phase-1~3 과의 연결
- **검증 질문(CQ)**: 15개 (`logs/tsg/RAN/formal/RAN2/phase-4/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 형태 | 용도 |
|------|------|------|
| CR 문서 | 본문(Word) | 변경 이유(`reasonForChange`), 변경 요약(`summaryOfChange`), 승인되지 않을 때의 영향(`consequencesIfNotApproved`), 고치는 절(`clausesAffected`) 추출 |
| CR Pack 표지 | 표(Word) | CR Pack 정보와 TSG 회의 추출 |
| Phase-1 KG | 그래프 | CR · TDoc · Spec · 회의 연결 |
| Phase-3 KG | 그래프 | 절 연결 (`clausesAffected` → Section) |

입력 파일은 `data/corpus/tsg/RAN/formal/change-requests/RAN2/derived/Rel-*/TSG/RP-*/` 아래에 있다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | 표지 파싱 → CR 문서 파싱 | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | JSON-LD 생성 → Neo4j 적재 | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 15개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

## 주요 수치

파싱 수치는 `logs/tsg/RAN/formal/RAN2/phase-4/` 의 파싱 로그, JSON-LD 수치는 `03_generate_cr_jsonld.log` 와 출력 파일에서 확인한 값이다.

### 파싱

| 항목 | 값 |
|------|-----|
| 표지 입력 | 805개 (RAN2 슬롯 803 · RAN2 CR 이 놓인 RAN3 슬롯 팩 2) → CR Pack(RP 번호 기준) 603개, 표지에 적힌 CR 5,992건 |
| CR 문서 입력 | 8,874개 (표지 제외. RAN3 팩에 놓인 RAN2 CR 2개를 더한 수, `cr_other_wg`) |
| 중복 제거 후 CR (tdocNumber 기준) | 5,939개 |
| 중복으로 뺀 문서 | 2,816개 (같은 CR 이 여러 Release 폴더에 들어 있다) |
| tdocNumber 를 읽지 못한 문서 | 119개 (파일 이름과 본문 모두에서 실패. 모두 WG 번호 없이 TSG 에 바로 낸 CR 서식 문서로, 메타데이터 `tsg_direct_cr` 에 남는다) |

### CR 본문 필드를 채운 비율 (CR 5,939건 기준)

| 필드 | 채운 수 |
|------|---------|
| 변경 이유 (`reasonForChange`) | 5,939 (100%) |
| 변경 요약 (`summaryOfChange`) | 5,938 (99.98%) |
| 승인되지 않을 때의 영향 (`consequencesIfNotApproved`) | 5,928 (99.8%) |
| 고치는 절 (`clausesAffected`) | 5,922 (99.7%) |
| 다른 Spec 영향 | 1,199 (20.2%) |

### JSON-LD

| 파일 | 수 |
|------|-----|
| `crpacks.jsonld` (CR Pack) | 602 (속한 CR 이 없는 후보 RP-232569 는 만들지 않음) |
| `cr_extensions.jsonld` (CR 확장) | 5,939 (모두 Phase-1 의 CR 과 맞음, 못 맞춘 것 0) |
| `section_extensions.jsonld` (CR 이 고친 절) | 3,798 |
| `spec_dynamic.jsonld` (Phase-1 에 없던 Spec) | 42 |
| 합계 | 10,381 |

CR 이 고친다고 적은 절은 CR 이 대상으로 한 release 의 Phase-3 절에 잇는다. 같은 release 에 그 절이 있으면 그대로 잇고(12,729), 같은 release 와 더 이른 release 에 모두 없으면 더 늦은 release 의 판에 잇는다(3). 이렇게 이은 12,732개가 `MODIFIES_SECTION` 이다. Phase-3 에 없는 Spec 의 절 3,488개(36.331 1,431 · 37.340 652 · 37.355 444 순)와, Spec 은 있으나 그 절을 찾지 못한 93개(38.331 48 · 38.321 18 · 38.323 11 순)는 잇지 않았다.

## Neo4j 관계

수는 RAN2 Neo4j(7688)에서 센 값이다.

| 관계 | 방향 | 뜻 | 수 |
|------|------|------|-----|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR ↔ CRPack | CR 이 속한 Pack | 5,939 쌍 (CR 쪽 `belongsToCRPack` 과 같다. 표지에만 실리고 CR 시트의 그 팩 행에 없는 `R2-1813223` 은 붙이지 않는다) |
| `AFFECTS_CORE_SPEC` | CR → Spec | Core Spec 영향 | 2,319 |
| `AFFECTS_TEST_SPEC` | CR → Spec | Test Spec 영향 | 110 |
| `AFFECTS_OM_SPEC` | CR → Spec | O&M Spec 영향 | 73 |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR ↔ Section | CR 이 고친 절 | 12,732 |

## CQ 검증 결과

`logs/tsg/RAN/formal/RAN2/phase-4/cq_cypher_results.json` 기준이다.

| 묶음 | CQ 수 | 결과 |
|------|--------|------|
| CQ1 변경 이유 | 3 | 3/3 PASS |
| CQ2 다른 Spec 영향 | 4 | 4/4 PASS |
| CQ3 CR Pack 분석 | 3 | 3/3 PASS |
| CQ4 연계 분석 | 5 | 5/5 PASS |
| **합계** | **15** | **15/15 PASS** |

검증기는 결과 행이 1개 이상이고 CQ 별 추가 점검(`guard_defects`)에 걸린 것이 없으면 PASS 로 본다.

## 설계

### CR 노드 확장

CR 노드를 tdocNumber 로 찾아(`MERGE`) CR 문서에서 뽑은 세 속성(변경 이유 · 변경 요약 · 승인되지 않을 때의 영향)을 쓴다. Phase-1 노드가 있으면 그 노드에 쓰고, 없으면 `_createdBy = 'phase-4-backfill'` 표시가 붙은 노드를 새로 만든다. 지금 JSON-LD 는 모든 CR 이 Phase-1 노드와 맞아 새로 만드는 노드가 0개다. `clausesAffected` 속성은 Phase-1 적재기가 넣는다.

적재기는 적재 뒤에 자기가 만드는 부분(CR Pack 노드와 관계, `AFFECTS_*_SPEC`, CR 이 고친 절 관계, backfill 노드, CR 본문 속성)을 입력 JSON-LD 와 똑같이 맞춘다. 예전 입력이 남긴 노드 · 관계 · 속성이 DB 에 남지 않게 하려는 것이다.

### CR Pack

표지의 표에서 CR Pack 번호(`RP-XXXXXX`), TSG 회의, CR 목록을 뽑는다. CR 과 Pack 은 `BELONGS_TO_CR_PACK` / `HAS_CR` 두 방향 관계로 잇는다.

### 다른 Spec 영향 (관계 세 가지)

CR 문서의 "Other specs affected" 칸에서 영향받는 Spec 을 Core · Test · O&M 으로 나눠 `AFFECTS_CORE_SPEC` · `AFFECTS_TEST_SPEC` · `AFFECTS_OM_SPEC` 을 만든다. 이 관계는 release 와 무관한 Spec 노드(`specRelease IS NULL`)에만 단다. Spec 번호만으로 이으면 같은 번호의 release 별 Spec 노드 모두에 붙어, CR 이 적지 않은 release 까지 고쳤다는 잘못된 관계가 생기기 때문이다.

### CR ↔ 절 관계

`clausesAffected` 를 Phase-3 의 절 ID 로 바꿔 `MODIFIES_SECTION` · `MODIFIED_BY_CR` 두 방향 관계를 만든다.

### Graph DB 와 Vector DB 의 구분

변경 이유 · 변경 요약 · 승인되지 않을 때의 영향은 1~5문장짜리 짧은 정보라 Graph DB 에 둔다. 변경 추적(Track Changes) 본문과 기술 표의 셀 내용은 Vector DB(Phase-8) 에서 다룬다.

## RAN2 데이터의 특징

- **`.doc` 표지**: `derived/` 에는 `.doc` 표지가 698개 있다. 파서는 `_cover.docx` 만 읽으므로 `.doc` 표지는 변환한 `.docx` 로 읽는다.
- **표지를 가르는 기준**: 파일 이름이 `_cover.docx` 로 끝나는 것만 표지로 본다. 이름에 `Recovery` · `Coverage` 가 들어간 CR 문서를 표지로 잘못 빼지 않기 위해서다.
- **Release 사이 중복**: 같은 CR 이 여러 Release 폴더에 들어 있어, CR 문서 8,874개가 tdocNumber 기준 5,939개로 줄어든다(위 「파싱」 표).

## 알려진 한계

| 항목 | 내용 |
|------|------|
| 값이 비어도 PASS 인 CQ | CQ1-1 ~ 1-3 은 Phase-1 이 만든 CR 노드를 번호로 찾아 Phase-4 속성을 돌려준다. 속성이 비어 있어도 값이 null 인 한 행이 나와 PASS 가 된다. 지금 결과의 값은 채워져 있다 |
| RAN3 팩에 든 RAN2 CR | `R2-1902764`(36.300 CR1229, RP-190561) 와 `R2-1908521`(36.300 CR1239 rev 1, RP-191427) 의 팩 디렉토리는 RAN3 CR 디렉토리(`change-requests/RAN3/derived/Rel-15/TSG/`)에만 있다. 표지 파서와 문서 파서가 `cr_other_wg` 로 그 팩을 함께 읽으므로 RAN2 KG 의 두 노드는 `BELONGS_TO_CR_PACK` 과 변경 이유 · 요약 · 영향을 가진다. 그러나 RAN2 KG 에는 36.300 의 Section 노드가 없어서 두 노드에는 `MODIFIES_SECTION` 이 없고 `MODIFIES` 로 Spec 에만 이어진다. RAN3 Phase-4 는 두 문서를 R3 번호 규칙에 걸리지 않는 문서로 남기고 RAN3 KG 에 R2 노드를 만들지 않는다(WG 마다 자기 WG 의 CR 만 둔다) |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN2/phase-4/
├── README.md                          # 이 문서
├── step1_cr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Spec

scripts/tsg/RAN/formal/RAN2/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # 표지 파싱
│   ├── 02_parse_cr_documents.py       # CR 문서 파싱
│   └── 03_generate_cr_jsonld.py       # JSON-LD 생성
├── neo4j/
│   └── 01_load_cr_ontology.py         # Neo4j 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_cr/RAN2/
├── cover_sheets.json                  # 표지 파싱 결과
└── cr_documents.json                  # CR 문서 파싱 결과

ontology/output/tsg/RAN/formal/instances/phase-4/RAN2/
├── crpacks.jsonld
├── cr_extensions.jsonld
├── section_extensions.jsonld
└── spec_dynamic.jsonld

logs/tsg/RAN/formal/RAN2/phase-4/cq_test_dataset.json    # CQ 데이터셋 (15개)
logs/tsg/RAN/formal/RAN2/phase-4/cq_cypher_results.json  # CQ Cypher 검증 결과
```

## 관련 문서

- [Step-1: CR 파싱](step1_cr_parsing.md)
- [Step-2: JSON-LD 생성과 Neo4j 적재](step2_neo4j_loading.md)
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
