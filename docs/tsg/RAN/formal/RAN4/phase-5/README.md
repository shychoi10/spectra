# RAN4 Phase-5: TR Ontology Construction

RAN4 TR 원문과 규격 사이의 근거를 `TRImpact` 주장 기록과 검증된 논의·변경 권고·반영 관계로 제공한다. 현행 생성·적재는 원래 행과 원문 발견을 구분하여 108개 주장 기록을 보존하며, 그중 14개를 원문이 지지하는 구체적 범위의 `source_verified` 주장으로 제공한다. 검토 대기 93개는 각 행의 원문 판정과 후속 확인 근거를 함께 보존한다. 원문 변경 기록과 배치되는 1개는 `rejected` 판정과 근거를 제공한다.

공통 의미·생성·활용 규약과 실제 원문 판정은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)을 따른다. 아래는 이전 구축 실행의 수치와 설계를 보존한 기록이며, 현행 상태·`NoChange` 생성·대상 연결에는 공통 계약을 적용한다.

저장된 Release별 TR 적재 검증 기록 tr_kg_report.json (실행 후 생성·배포 제외: `logs/common/RAN4/release-aware-migration/tr_kg_report.json`)은 18개 판에 각각 변형 노드와 두 관계가 하나씩 있음을 기록한다. 변형·관계 수, 규격 번호별 Spec 노드 수 유지, 추가 노드 범위의 5개 게이트가 모두 True이며 실행 전후 집계는 같다. 이는 저장된 실행 관측으로, 아래 이전 기록의 보고서 부재 관측과 구분하며 현재 DB를 다시 측정한 결과가 아니다.

<details>
<summary>이전 구축 실행 기록과 단계 안내</summary>

## 개요

RAN4 TR(Technical Report) 100개의 메타데이터를 파싱해 Knowledge Graph 에 넣고, TR 이 어느 TS 에 영향을 주었는지(TR → TS) 잇는다. Phase-1 ~ 4 와 이어 연구(TR) → 규격(TS) → 변경(CR) 순서로 따라갈 수 있게 한다. 여러 Release 판이 나와 있는 TR 8개는 Release 마다 Spec 노드를 따로 더 만든다.

## 목표

- **입력**: TR 문서 100개와 TR → TS 영향 매핑 CSV 105행
- **핵심 기능**: TR 연구 현황 조회, TR 이 TS 에 준 영향 추적, 기술별 영향 범위 파악
- **검증 질문(CQ)**: 18개, 5개 묶음 (`logs/tsg/RAN/formal/RAN4/phase-5/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 쓰는 곳 |
|------|------|------|
| TR 문서 | `ontology/input/tsg/RAN/formal/TR/RAN4/{TR 번호}/` (DOCX, TR 100개, 폴더마다 1개) | 제목 · 범위(Scope) · 결론(Conclusions) · 버전 · 대상 Release · 상태 · RP 번호 · 참조 TR |
| TR → TS 영향 매핑 CSV | `ontology/input/tsg/RAN/formal/TR/RAN4/tr_impact_mapping.csv` (105행) | TRImpact 노드. 영향 유형은 ExtendSection 64 · NoChange 37 · NewTS 4 |
| TR Release 판 목록 | `data/corpus/tsg/RAN/formal/TR/RAN4/source/metadata/release_download_metadata.csv` (18행) | Release 별 TR Spec 노드 |
| Phase-1 KG | RAN4 Neo4j | Spec · Release 노드 |

TR 번호는 38.716-01-01 부터 38.922 까지다. 이 가운데 22개는 번호에 파트가 붙은 TR 이다(38.716 ~ 38.719 밴드 조합 TR 20개와 38.817-01 · 38.817-02). 나머지 78개는 단일 TR 이다.

영향 매핑 CSV 의 열은 `trNumber` · `impactType` · `impactsSpec` · `impactsSection` · `impactDescription` 다. 영향받은 절을 적는 `impactsSection` 열은 105행 모두 비어 있다. 이 CSV 는 사람이 손으로 만든 표다. 사람이 손대지 않는다는 원칙이 생기기 전에 임시로 만든 입력이다. TSG_RAN Phase-5 는 이 표 대신 코퍼스 의미검색 근거로 영향을 판정한다(`scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/03_build_impact_evidence.py` ~ `06_generate_grounded_jsonld.py`).

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | TR 문서 파싱, JSON-LD 생성 | `tr-parser/01_parse_tr_docs.py`, `tr-parser/02_generate_tr_jsonld.py` | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | Neo4j 적재 (인덱스 → TechnicalReport → TRImpact → 관계) | `neo4j/01_load_tr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-2 추가 | Release 별 TR Spec 노드 적재 | `neo4j/02_load_tr_release_specs.py` | 아래 「Release 별 TR Spec 노드」 |
| Step-3 | CQ 18개를 Cypher 로 검증 | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## 주요 수치

`ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/tr_ontology.jsonld` 에서 센 값이다. RAN4 Neo4j(7690)에서 다시 센 노드 수와 속성 수도 같다.

| 항목 | 값 |
|------|-----|
| TechnicalReport | 100개 |
| TRImpact | 68개 (ExtendSection 64 · NewTS 4. CSV 105행 가운데 NoChange 37행은 만들지 않는다) |
| 영향이 있는 TR | 63개 (나머지 37개는 CSV 에서 NoChange 다) |
| TRImpact 가 가리키는 스펙 | 7개 (38.101-1 47 · 38.101-2 10 · 38.104 4 · 38.521-1 3 · 38.101-5 2 · 38.101-3 1 · 38.533 1). 모두 Phase-1 이 만든 규격 번호별 Spec 이다 |
| NewTS | 4개. 모두 38.803 이 38.101-1 · 38.101-2 · 38.101-3 · 38.104 에 준 영향이다 |
| Scope 를 뽑은 TR | 100 / 100 |
| Conclusions 를 뽑은 TR | 14 / 100 |
| studyItemRpNumber 가 있는 TR | 53 / 100 |
| workItemRpNumber 가 있는 TR | 18 / 100 |
| 영향받은 절(`affectedSection`)이 있는 TRImpact | 0 / 68 (CSV 의 `impactsSection` 열이 비어 있다) |

파서는 문서를 1단계 제목(Heading 1) 단위로 나눈다. Scope 는 제목이 「Scope」인 절, Conclusions 는 제목이 「Conclusion」 또는 「Recommendation」으로 시작하는 절에서 첫 10문단을 이어 붙여 800자까지만 담는다. RP 번호는 Scope 와 본문 모든 문단에서 찾고, 역할은 번호가 놓인 문단의 표지로 정한다. SID·Study Item 표지만 있는 문단의 번호는 `studyItemRpNumber` 후보, WID·Work Item 표지만 있는 문단의 번호는 `workItemRpNumber` 후보이고, 한 역할의 후보가 정확히 하나일 때만 값을 넣는다(규칙 전문은 step1_tr_parsing.md).

### 버전 · 대상 Release · 상태

버전은 표지 첫 줄(「3GPP TR XX.YYY VN.x.y」)에서 읽고, 표지에 없으면 파일 이름의 버전 코드(예: `38803-e40.docx` → 14.4.0)를 쓴다. 대상 Release 는 파일 이름의 버전 코드로 정하고(`e` → Rel-14), 파일 이름에 코드가 없으면 표지의 「(Release N)」 줄에서 읽는다.

| 대상 Release | TR 수 |
|------|-----|
| Rel-18 | 28 |
| Rel-19 | 25 |
| Rel-17 | 22 |
| Rel-16 | 19 |
| Rel-15 | 4 |
| Rel-20 | 1 |
| Rel-14 | 1 |

상태는 Completed 79 · Living 20 · Draft 1 이다. 버전의 주 번호가 0 이면 Draft, 파서에 적어 둔 Living TR 목록(`LIVING_TRS`, 38.716 ~ 38.719 밴드 조합 TR 20개)에 있으면 Living, 나머지는 Completed 다(`01_parse_tr_docs.py` 의 `infer_tr_status`). Living 목록은 문서에서 읽지 않고 코드에 고정되어 있다. Draft 1개는 38.763(0.0.1)으로, 입력 파일이 `R4-2520725 Skeleton of 3GPP TR 38.763.docx` 인 뼈대 문서다.

### 관계

RAN4 Neo4j(7690)에서 센 값이다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `HAS_TR_IMPACT` | TechnicalReport → TRImpact | 68 |
| `IMPACT_OF_TR` | TRImpact → TechnicalReport | 68 |
| `IMPACTS_SPEC` | TRImpact → Spec | 68 |
| `SPEC_IMPACTED_BY` | Spec → TRImpact | 68 |
| `TARGET_RELEASE` | TechnicalReport → Release | 100 |
| `REFERENCES_TR` | TechnicalReport → TechnicalReport | 30 |
| `REFERENCED_BY_TR` | TechnicalReport → TechnicalReport | 30 |

`IMPACTS_SPEC` 은 Spec 을 Phase-1 과 같은 `id`(`tdoc:spec/38_101-1` 꼴)로 찾으므로 규격 번호별 Spec(`specRelease` 가 없는 노드)에만 이어진다.

`REFERENCES_TR` 는 TR 의 References 절이 「TR XX.YYY」 꼴로 인용한 번호 가운데 이 코퍼스에 있는 TR 만 잇는다. 파서의 `extract_tr_references` 가 뽑고 적재기의 `create_references_tr` 가 넣는다. JSON-LD 에는 TR 26개가 참조 33개를 적었는데, 그 가운데 자기 자신을 가리키는 3개(38.755 · 38.860 · 38.892)는 적재기가 빼서 30개가 된다.

`IMPACT_OF_TR` · `SPEC_IMPACTED_BY` · `REFERENCED_BY_TR` 는 Spec 이 정한 역관계(`owl:inverseOf`)를 간선으로 저장한 것이다. 적재기 `01_load_tr_ontology.py` 가 정방향 관계를 만드는 같은 쿼리에서 함께 만들므로 수가 정방향과 같다. CQ 는 역관계를 쓰지 않는다(CQ5-2 · CQ5-3 은 `REFERENCES_TR` 을 거꾸로 따라간다).

### Release 별 TR Spec 노드

Phase-5 KG 는 TR 을 문서 단위로만 다룬다(TR 의 절 노드는 없다). 여러 Release 판이 나와 있는 TR 8개는 `neo4j/02_load_tr_release_specs.py` 가 Release 마다 Spec 노드를 하나씩 더 만들어 모두 18개를 넣는다. 판 목록은 `release_download_metadata.csv` 18행에서 읽는다.

| TR | Release : 버전 |
|----|------|
| 38.741 | Rel-18 18.6.0 · Rel-19 19.0.0 |
| 38.761 | Rel-18 18.3.0 · Rel-19 19.0.0 |
| 38.817-01 | Rel-15 15.8.0 · Rel-16 16.4.0 |
| 38.849 | Rel-17 17.1.0 · Rel-18 18.5.0 |
| 38.854 | Rel-17 17.3.0 · Rel-18 18.0.0 |
| 38.863 | Rel-17 17.6.0 · Rel-18 18.7.0 · Rel-19 19.3.0 |
| 38.870 | Rel-18 18.5.0 · Rel-19 19.4.0 |
| 38.921 | Rel-17 17.1.0 · Rel-18 18.0.1 · Rel-19 19.0.0 |

각 노드는 `specNumber` · `specRelease` · `specVersion` · `specInRelease`(Release 노드 IRI, `tdoc:release/Rel_18` 꼴)를 갖고, `IN_RELEASE_OF` 로 같은 번호의 규격 번호별 Spec 에, `SPEC_IN_RELEASE` 로 Release 노드에 이어진다. Neo4j 에는 18개가 모두 있고, 모두 두 관계와 `specVersion` 을 갖고 있다. 다만 지금 Neo4j 에 있는 노드의 `specInRelease` 는 적재기를 고치기 전 값인 자기 Spec IRI(`tdoc:spec/{번호}/Rel-NN`)다. 다시 적재해야 바뀐다. 이 노드는 온톨로지에 이미 있는 `tdoc:Spec` 클래스와 `inReleaseOf` 관계를 그대로 쓴다.

적재기는 적재 뒤의 상태만 점검한다: CSV 행마다 Release 별 노드가 하나이고 `IN_RELEASE_OF` · `SPEC_IN_RELEASE` 가 하나씩인지, 규격 번호별 Spec 수가 그대로인지, 늘어난 노드가 Release 별 노드뿐인지. 그래서 이미 적재된 DB 에서 다시 돌려도 통과하고, 점검 결과는 `logs/common/RAN4/release-aware-migration/tr_kg_report.json` 에 남는다. 이전 구축 기록을 작성할 때는 미실행과 보고서 부재를 기록했다. 저장된 검증 기록의 내용은 이 문서 첫머리에서 별도로 안내한다.

계획 문서는 [tr-release-aware-plan.md](../../../../build/improvement-plans/tr-release-aware-plan.md) 다.

## CQ 검증 결과

`logs/tsg/RAN/formal/RAN4/phase-5/cq_cypher_results.json` (RAN4 Neo4j 7690 에 대해 실행).

| 묶음 | CQ 수 | 결과 |
|------|------|------|
| CQ1 TR 연구 현황 | 4 | 4/4 PASS |
| CQ2 TS 반영 영향 추적 | 5 | 5/5 PASS |
| CQ3 기술별 영향 범위 | 3 | 3/3 PASS |
| CQ4 Release 별 연구 영향 | 3 | 3/3 PASS |
| CQ5 TR 사이 참조 | 3 | 3/3 PASS |
| **합계** | **18** | **18/18 PASS** |

검증기는 결과 행 수가 CQ 마다 정한 최솟값(`expected_min_rows`, CQ2-5 는 10, CQ1-1 · CQ4-1 은 5, CQ5-1 은 3, 나머지는 1) 이상이고 추가 점검(`guard_defects`)에 걸린 것이 없으면 PASS 로 본다. 행 안의 값이 비어 있는지는 보지 않는다(알려진 한계 참고).

## 설계

### TR 과 TS 를 다른 클래스로 둔다

TR 은 Study Item 의 연구 결과이므로 TS(Spec)와 다른 클래스(TechnicalReport)로 둔다. TR 이 TS 에 준 영향은 TRImpact 라는 중간 노드로 표현해, 영향 유형(`impactType`)과 영향받은 절 같은 세부 정보를 함께 담는다.

### Work Item 연결은 설계에만 있다

Spec 은 TR → WorkItem 관계(`relatedToWorkItem`)를 정의하지만, RAN4 Phase-5 파서와 적재기에는 이 관계를 만드는 코드가 없다. 그래서 `RELATED_TO_WORK_ITEM` 은 0개다. Work Item 쪽 정보는 TR 노드의 `workItemRpNumber` 속성으로만 남는다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| 영향받은 절이 비어 있다 | Spec 은 TRImpact 에 영향받은 절(`affectedSection`)을 두지만, 입력 CSV 의 `impactsSection` 열이 105행 모두 비어 있어 TRImpact 68개 모두 이 값이 없다 |
| RP 번호의 역할은 문서 안 표지로만 정한다 | `studyItemRpNumber` · `workItemRpNumber` 는 번호가 놓인 문단의 SID·WID 표지로 정한다. 그 번호가 3GPP 포털에서 실제로 이 TR 의 Study Item · Work Item 인지는 대조하지 않고, 표지가 없거나 후보가 둘 이상인 TR 은 비워 둔다 |
| Scope · Conclusions 를 800자에서 자른다 | 파서는 절의 첫 10문단을 800자까지만 담고, 잘렸다는 표시는 남기지 않는다 |
| 값이 비어도 PASS 인 CQ | CQ 는 행 수만 본다. CQ3-2(38.820 이 TS 에 준 영향)는 38.820 이 NoChange 라 스펙과 영향 유형이 빈 1행을 돌려주고, CQ4-3(38.860 의 결론)은 38.860 에 Conclusions 가 없어 결론이 빈 1행을 돌려주는데 둘 다 PASS 다 |
| Work Item 연결 없음 | 위 「Work Item 연결은 설계에만 있다」 참고 |
| 사람이 만든 영향 매핑 | TR → TS 영향은 손으로 만든 CSV 105행에서만 온다 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN4/phase-5/
├── README.md                          # 이 문서
├── step1_tr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # TR 설계

scripts/tsg/RAN/formal/RAN4/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # TR 문서 파싱
│   └── 02_generate_tr_jsonld.py       # JSON-LD 생성
├── neo4j/
│   ├── 01_load_tr_ontology.py         # Neo4j 적재
│   └── 02_load_tr_release_specs.py    # Release 별 TR Spec 노드 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/
└── tr_ontology.jsonld                 # TechnicalReport 100개 + TRImpact 68개

logs/tsg/RAN/formal/RAN4/phase-5/
├── cq_test_dataset.json               # CQ 데이터셋 (18개)
└── cq_cypher_results.json             # CQ Cypher 검증 결과
```

`logs/tsg/RAN/formal/RAN4/phase-5/cq_test_dataset.dq_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-5

# Step-1: TR 문서 파싱과 JSON-LD 생성
python3 tr-parser/01_parse_tr_docs.py
python3 tr-parser/02_generate_tr_jsonld.py

# Step-2: Neo4j 적재 (RAN4 Neo4j 7690 이 떠 있어야 한다)
python3 neo4j/01_load_tr_ontology.py
python3 neo4j/02_load_tr_release_specs.py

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
