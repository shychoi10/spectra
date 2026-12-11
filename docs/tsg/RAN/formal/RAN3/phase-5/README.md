# RAN3 Phase-5: TR Ontology Construction

RAN3 TR 원문과 규격 사이의 근거를 `TRImpact` 주장 기록과 검증된 논의·변경 권고·반영 관계로 제공한다. 현행 생성·적재는 원래 행과 원문 발견을 구분하여 23개 주장 기록을 보존하며, 그중 4개를 원문이 지지하는 구체적 범위의 `source_verified` 주장으로 제공한다. 검토 대기 19개는 각 행의 원문 판정과 후속 확인 근거를 함께 보존한다.

공통 의미·생성·활용 규약과 실제 원문 판정은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)을 따른다. 아래는 이전 구축 실행의 수치와 설계를 보존한 기록이며, 현행 상태·`NoChange` 생성·대상 연결에는 공통 계약을 적용한다.

<details>
<summary>이전 구축 실행 기록과 단계 안내</summary>

## 개요

RAN3 TR(Technical Report) 12개의 메타데이터를 파싱해 Knowledge Graph 에 넣고, TR 이 어느 TS 에 영향을 주었는지(TR → TS) 잇는다. Phase-1 ~ 4 와 이어 연구(TR) → 규격(TS) → 변경(CR) 순서로 따라갈 수 있게 한다.

## 목표

- **입력**: TR 문서 12개와 TR → TS 영향 매핑 CSV 19행
- **핵심 기능**: TR 연구 현황 조회, TR 이 TS 에 준 영향 추적, 기술별 영향 범위 파악
- **검증 질문(CQ)**: 18개, 5개 묶음 (`logs/tsg/RAN/formal/RAN3/phase-5/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 쓰는 곳 |
|------|------|------|
| TR 문서 | `ontology/input/tsg/RAN/formal/TR/RAN3/{TR 번호}/` (DOCX, TR 12개) | 제목 · 범위(Scope) · 결론(Conclusions) · 버전 · 대상 Release · 상태 |
| TR → TS 영향 매핑 CSV | `ontology/input/tsg/RAN/formal/TR/RAN3/tr_impact_mapping.csv` (19행) | TRImpact 노드. 영향 유형은 ExtendSection 14 · NewTS 4 · NoChange 1 |
| Phase-1 KG | RAN3 Neo4j | Spec · Release 노드 |

38.760-3 폴더에는 초안 본문(`Draft_38.760-3 V0.5.1.docx`)과 표지 문서(`R3-262009_TR38.760-3 (cover page).docx`) 두 파일이 있다. 파서는 제목을 표지에서 먼저 찾는다.

영향 매핑 CSV 는 사람이 손으로 만든 표다. 사람이 손대지 않는다는 원칙이 생기기 전에 임시로 만든 입력이다. TSG_RAN Phase-5 는 이 표 대신 코퍼스 의미검색 근거로 영향을 판정한다(`scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/03_build_impact_evidence.py` ~ `06_generate_grounded_jsonld.py`).

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | TR 문서 파싱, JSON-LD 생성 | `tr-parser/01_parse_tr_docs.py`, `tr-parser/02_generate_tr_jsonld.py` | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | Neo4j 적재 (인덱스 → TechnicalReport → TRImpact → 관계) | `neo4j/01_load_tr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 18개를 Cypher 로 검증 | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## 주요 수치

`ontology/output/tsg/RAN/formal/instances/phase-5/RAN3/tr_ontology.jsonld` 에서 센 값이다.

| 항목 | 값 |
|------|-----|
| TechnicalReport | 12개 |
| TRImpact | 18개 (CSV 19행 가운데 NoChange 인 38.856 1행은 만들지 않는다) |
| TRImpact 가 가리키는 스펙 | 8개 (38.401, 38.410, 38.413, 38.420, 38.423, 38.455, 38.470, 38.473). 모두 Phase-1 Spec 노드로 이미 있어, 적재 때 새로 생기는 Spec 노드는 없다 |
| Scope 를 뽑은 TR | 12 / 12 |
| Conclusions 를 뽑은 TR | 10 / 12 (38.801 · 38.821 에는 Conclusions 절이 없다. 38.821 의 마지막 본문 절은 「Recommendations on the way forward」다) |

### TR 목록

| TR | 버전 | 대상 Release | 상태 |
|----|------|------|------|
| 38.743 | 19.0.0 | Rel-19 | Completed |
| 38.745 | 20.0.0 | Rel-20 | Completed |
| 38.760-3 | 0.5.1 | Rel-20 | Draft |
| 38.799 | 19.0.0 | Rel-19 | Completed |
| 38.801 | 14.0.0 | Rel-14 | Completed |
| 38.806 | 15.0.0 | Rel-15 | Completed |
| 38.816 | 15.0.0 | Rel-15 | Completed |
| 38.821 | 16.2.0 | Rel-16 | Completed |
| 38.823 | 16.0.0 | Rel-16 | Completed |
| 38.856 | 16.0.0 | Rel-16 | Completed |
| 38.879 | 18.0.0 | Rel-18 | Completed |
| 38.890 | 17.0.0 | Rel-17 | Completed |

현재 파서는 버전의 주 번호가 0이면 `Draft`, 그 밖에는 `Completed`로 분류한다
(`01_parse_tr_docs.py`). [TR 판본별 확장 계획](../../../../build/improvement-plans/tr-release-aware-plan.md)의
조사 범위에서 RAN3 TR 12개는 여러 Release의 최종판을 갖는 선별 대상에 포함되지 않았다.
이에 따라 RAN3에는 `02_load_tr_release_specs.py`와 Phase-9의 판본별 추가 적재 단계가 등록돼
있지 않으며, 기본 TR 메타데이터·영향 관계와 절 벡터를 구축한다.

새 수집 범위에 여러 Release의 TR 판본이 필요하면 공식 배포처에서 받을 수 있는 판본부터 확인하고,
다운로드·판본별 파싱·Spec 변형 적재·절 벡터 적재·검증을 함께 추가한다. 다른 WG의 Living TR
번호 목록을 그대로 복사하거나 RAN3의 향후 모든 TR에 동일한 판본 조건을 가정하지 않는다.

### 관계

RAN3 Neo4j(7689)에서 센 값이다. `IMPACTS_SPEC` 18개는 모두 Release 와 무관한 Spec 노드(`specRelease` 없음)에 붙어 있다. 역방향 관계(`IMPACT_OF_TR` · `SPEC_IMPACTED_BY` · `REFERENCED_BY_TR`)의 수는 정방향과 같다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `HAS_TR_IMPACT` | TechnicalReport → TRImpact | 18 |
| `IMPACTS_SPEC` | TRImpact → Spec | 18 |
| `TARGET_RELEASE` | TechnicalReport → Release | 12 |
| `REFERENCES_TR` | TechnicalReport → TechnicalReport | 2 (38.806 → 38.801, 38.816 → 38.801) |

`REFERENCES_TR` 는 TR 의 References 절이 인용한 TR 가운데 이 코퍼스에 있는 것만 잇는다. 파서의 `extract_tr_references` 가 뽑고 적재기의 `create_references_tr` 가 넣는다.

## CQ 검증 결과

`logs/tsg/RAN/formal/RAN3/phase-5/cq_cypher_results.json` (RAN3 Neo4j 7689 에 대해 실행) 기준이다.

| 묶음 | CQ 수 | 결과 |
|------|------|------|
| CQ1 TR 연구 현황 | 4 | 4/4 PASS |
| CQ2 TS 반영 영향 추적 | 5 | 5/5 PASS |
| CQ3 기술별 영향 범위 | 3 | 3/3 PASS |
| CQ4 Release 별 연구 영향 | 3 | 3/3 PASS |
| CQ5 TR 사이 참조 | 3 | 3/3 PASS |
| **합계** | **18** | **18/18 PASS** |

검증기는 결과 행 수가 CQ 마다 정한 최솟값(`expected_min_rows`, CQ5-1 · CQ5-2 는 2, 나머지는 1) 이상이고 추가 점검(`guard_defects`)에 걸린 것이 없으면 PASS 로 본다.

## 설계

### TR 과 TS 를 다른 클래스로 둔다

TR 은 Study Item 의 연구 결과이므로 TS(Spec)와 다른 클래스(TechnicalReport)로 둔다. TR 이 TS 에 준 영향은 TRImpact 라는 중간 노드로 표현해, 영향 유형(`impactType`)과 설명(`impactDescription`)을 함께 담는다. 영향받은 절(`affectedSection`)을 담을 자리도 있지만, CSV 의 `impactsSection` 열이 19행 모두 비어 있어 지금 KG 에는 없다.

### Work Item 연결은 설계에만 있다

Spec 은 TR → WorkItem 관계(`relatedToWorkItem`)를 정의하지만, RAN3 Phase-5 파서와 적재기에는 이 관계를 만드는 코드가 없다. 그래서 `RELATED_TO_WORK_ITEM` 은 0개다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| Work Item 연결 없음 | 위 「Work Item 연결은 설계에만 있다」 참고 |
| 사람이 만든 영향 매핑 | TR → TS 영향은 손으로 만든 CSV 19행에서만 온다 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN3/phase-5/
├── README.md                          # 이 문서
├── step1_tr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # 초기 설계·측정 기록

scripts/tsg/RAN/formal/RAN3/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # TR 문서 파싱
│   └── 02_generate_tr_jsonld.py       # JSON-LD 생성
├── neo4j/
│   └── 01_load_tr_ontology.py         # Neo4j 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/instances/phase-5/RAN3/
└── tr_ontology.jsonld                 # TechnicalReport 12개 + TRImpact 18개

logs/tsg/RAN/formal/RAN3/phase-5/
├── cq_test_dataset.json               # CQ 데이터셋 (18개)
└── cq_cypher_results.json             # CQ Cypher 검증 결과
```

`logs/tsg/RAN/formal/RAN3/phase-5/cq_test_dataset.dq_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-5

# Step-1: TR 문서 파싱과 JSON-LD 생성
python3 tr-parser/01_parse_tr_docs.py
python3 tr-parser/02_generate_tr_jsonld.py

# Step-2: Neo4j 적재 (RAN3 Neo4j 7689 가 떠 있어야 한다)
python3 neo4j/01_load_tr_ontology.py

# Step-3: CQ 검증
python3 validation/01_validate_cq_cypher.py
```

## 관련 문서

- [Step-1: TR 파싱](step1_tr_parsing.md)
- [Step-2: Neo4j 적재](step2_neo4j_loading.md)
- [Step-3: CQ 검증](step3_validation.md)
- [Phase-5 Spec](design-spec/tdoc_ontology_specs%28TR%29.md)

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)

</details>
