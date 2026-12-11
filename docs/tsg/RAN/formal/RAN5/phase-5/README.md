# RAN5 Phase-5: TR Ontology Construction

RAN5 TR 원문과 규격 사이의 근거를 `TRImpact` 주장 기록과 검증된 논의·변경 권고·반영 관계로 제공한다. 현행 생성·적재는 원래 행과 원문 발견을 구분하여 12개 주장 기록을 보존하며, 그중 9개를 원문이 지지하는 구체적 범위의 `source_verified` 주장으로 제공한다. 검토 대기 3개는 각 행의 원문 판정과 후속 확인 근거를 함께 보존한다. TR38.918의 검증 범위는 완료된 Study Item UID910095의 직접 표준화 산출물이다.

공통 의미·생성·활용 규약과 실제 원문 판정은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)을 따른다. 아래는 이전 구축 실행의 수치와 설계를 보존한 기록이며, 현행 상태·`NoChange` 생성·대상 연결에는 공통 계약을 적용한다.

저장된 Release별 TR 적재 검증 기록 tr_kg_report.json (실행 후 생성·배포 제외: `logs/common/RAN5/release-aware-migration/tr_kg_report.json`)은 38.903·38.905의 10개 판에 각각 변형 노드와 두 관계가 하나씩 있음을 기록한다. 변형·관계 수, 규격 번호별 Spec 노드 수 유지, 추가 노드 범위의 5개 게이트가 모두 True이며 실행 전후 집계는 같다. 이는 저장된 실행 관측으로, 아래 이전 기록의 보고서 부재 관측과 구분하며 현재 DB를 다시 측정한 결과가 아니다.

<details>
<summary>이전 구축 실행 기록과 단계 안내</summary>

## 개요

RAN5 TR(Technical Report) 3개(38.903 · 38.905 · 38.918)의 메타데이터와 범위(Scope) · 결론(Conclusions)을 파싱해 Knowledge Graph 에 넣고, TR 이 어느 TS 에 영향을 주었는지(TR → TS) 잇는다. Phase-1 ~ 4 와 이어 연구(TR) → 규격(TS) → 변경(CR) 순서로 따라갈 수 있게 한다. Rel-15 ~ Rel-19 판이 모두 나와 있는 38.903 · 38.905 는 Release 마다 Spec 노드를 따로 더 만든다.

## 목표

- **입력**: TR 문서 3개와 TR → TS 영향 매핑 CSV 9행
- **핵심 기능**: TR 연구 현황 조회, TR 이 TS 에 준 영향 추적, 기술별 영향 범위 파악
- **검증 질문(CQ)**: 18개, 5개 묶음 (`logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 쓰는 곳 |
|------|------|------|
| TR 문서 | `ontology/input/tsg/RAN/formal/TR/RAN5/{TR 번호}/` (DOCX, TR 3개, 폴더마다 1개) | 제목 · 범위(Scope) · 결론(Conclusions) · 버전 · 대상 Release · 상태 · RP 번호 · 참조 TR |
| TR → TS 영향 매핑 CSV | `ontology/input/tsg/RAN/formal/TR/RAN5/tr_impact_mapping.csv` (9행) | TRImpact 노드. 영향 유형은 ExtendSection 8 · NoChange 1 |
| TR Release 판 목록 | `data/corpus/tsg/RAN/formal/TR/RAN5/source/metadata/release_download_metadata.csv` (10행) | Release 별 TR Spec 노드 |
| Phase-1 KG | RAN5 Neo4j | Spec · Release 노드 |

입력 파일은 `38903-j20.docx`(3.0 MB) · `38905-j30.docx`(1.9 MB) · `38918-i40.docx`(229 KB)다. 셋 모두 파트 번호가 없는 단일 TR 이고, 폴더마다 파일이 하나다.

영향 매핑 CSV 의 열은 `trNumber` · `impactType` · `impactsSpec` · `impactsSection` · `impactDescription` 다. 영향받은 절을 적는 `impactsSection` 열은 9행 모두 비어 있다. 저장소에는 이 CSV 를 읽는 스크립트만 있고 만드는 스크립트는 없다.

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | TR 문서 파싱과 영향 매핑 CSV 읽기 | `tr-parser/01_parse_tr_docs.py` | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | Neo4j 적재 (인덱스 → TechnicalReport → TRImpact → 관계) | `neo4j/01_load_tr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-2 추가 | Release 별 TR Spec 노드 적재 | `neo4j/02_load_tr_release_specs.py` | 아래 「Release 별 TR Spec 노드」 |
| Step-3 | CQ 18개를 Cypher 로 검증 | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

JSON-LD 는 만들지 않는다. 적재기는 파서가 쓴 `tr_documents.json` · `tr_impacts.json` 을 바로 읽는다.

## 주요 수치

`ontology/output/tsg/RAN/formal/parsed_tr/RAN5/` 의 두 JSON 에서 센 값이다. RAN5 Neo4j(7691)에서 다시 센 노드 수와 속성 값도 같다.

| 항목 | 값 |
|------|-----|
| TechnicalReport | 3개 |
| TRImpact | 9개 (ExtendSection 8 · NoChange 1. NoChange 행도 노드로 만들고, 가리키는 스펙은 없다) |
| TR 별 TRImpact | 38.903 5 · 38.905 3 · 38.918 1(NoChange) |
| TRImpact 가 가리키는 스펙 | 6개 (38.521-1 2 · 38.521-2 2 · 38.521-3 1 · 38.521-4 1 · 38.522 1 · 38.533 1). 모두 규격 번호별 Spec(`specRelease` 가 없는 노드)이다 |
| NewTS · NewSection | 0개 |
| Scope 를 뽑은 TR | 3 / 3 |
| Conclusions 를 뽑은 TR | 1 / 3 (38.918) |
| studyItemRpNumber · workItemRpNumber 가 있는 TR | 0 / 3 |
| 영향받은 절(`affectedSection`)이 있는 TRImpact | 0 / 9 (CSV 의 `impactsSection` 열이 비어 있다) |

파서는 문서를 1단계 제목(Heading 1) 단위로 나눈다. Scope 는 제목이 「Scope」인 절, Conclusions 는 제목이 「Conclusion」 또는 「Recommendation」으로 시작하는 절에서 첫 10문단을 이어 붙여 800자까지만 담는다. 38.903 · 38.905 에는 이런 결론 절이 없다. RP 번호는 Scope 와 본문 모든 문단에서 찾고, 역할은 번호가 놓인 문단의 표지로 정한다(SID·Study Item → `studyItemRpNumber` 후보, WID·Work Item → `workItemRpNumber` 후보, 한 역할의 후보가 정확히 하나일 때만 값을 넣는다. 규칙 전문은 step1_tr_parsing.md). 세 TR 에는 이 규칙을 만족하는 번호가 없다.

제목은 표지의 `ZT` 스타일 문단에서 「3rd Generation Partnership Project;」 같은 머리 문구를 빼고 「(Release N)」 앞까지 이어 붙여 만든다. 38.918 은 표지에 `ZT` 문단이 없어서 Scope 의 「Study on …」 문장에서 제목을 잡는다.

### 버전 · 대상 Release · 상태

버전은 파일 이름의 버전 코드(예: `38903-j20.docx` → 19.2.0)로 먼저 정하고, 표지 첫 줄(「3GPP TR XX.YYY VN.x.y」)이 있으면 그 값으로 바꾼다. 세 TR 모두 표지 값과 파일 이름 값이 같다. 대상 Release는 파일 이름의 버전 코드로 먼저 정하고(`j` → Rel-19), 표지에서 Release를 읽으면 그 값으로 갱신한다(`01_parse_tr_docs.py`의 `parse_single_tr`).

| TR | 버전 | 대상 Release | 상태 |
|----|------|------|------|
| 38.903 | 19.2.0 | Rel-19 | Completed |
| 38.905 | 19.3.0 | Rel-19 | Completed |
| 38.918 | 18.4.0 | Rel-18 | Completed |

상태는 버전의 주 번호가 0 이면 Draft, 나머지는 Completed 다(`01_parse_tr_docs.py` 의 `infer_tr_status`). 그래서 Release 마다 새 판이 나오는 38.903 · 38.905 도 Completed 다. 대상 Release 는 노드 속성으로 두지 않고 `TARGET_RELEASE` 관계로만 남는다.

### 관계

RAN5 Neo4j(7691)에서 센 값이다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `HAS_TR_IMPACT` | TechnicalReport → TRImpact | 9 |
| `IMPACT_OF_TR` | TRImpact → TechnicalReport | 9 |
| `IMPACTS_SPEC` | TRImpact → Spec | 8 |
| `SPEC_IMPACTED_BY` | Spec → TRImpact | 8 |
| `TARGET_RELEASE` | TechnicalReport → Release | 3 |
| `REFERENCES_TR` · `REFERENCED_BY_TR` | TechnicalReport → TechnicalReport | 0 |

TRImpact 의 ID 는 영향받은 스펙이 있으면 `{TR 번호}-{스펙 번호}`(예: `38.903-38.521-1`), 없으면 `{TR 번호}-{영향 유형}-{CSV 행 번호}`(0부터 센다. 예: `38.918-NoChange-8` 은 9번째 행)이다. `IMPACTS_SPEC` 은 NoChange 1건을 빼고 만든다.

온톨로지(`ontology/schema/tdoc-ontology.ttl` 의 `tdoc:Spec` 설명)는 `IMPACTS_SPEC` 이 Release 와 무관한 규격 번호별 Spec 을 가리킨다고 정한다. 당시 그래프의 8개는 모두 규격 번호별 Spec 에 이어져 있다. 적재기는 `specRelease` 가 없는 규격 번호별 Spec만 선택하므로 다시 돌려도 Release 별 노드에는 이어지지 않는다. 규격 번호별 Spec이 없는 번호에는 Phase-1 과 같은 `id`(`tdoc:spec/{번호의 . → _}`)로 규격 번호별 Spec을 만든다.

`REFERENCES_TR` 는 TR 의 References 절이 「TR XX.YYY」 꼴로 인용한 번호 가운데 이 코퍼스에 있는 TR 만 잇는다. 세 TR 은 서로를 인용하지 않아서 0개다. 인용이 생기면 적재기가 `REFERENCES_TR` 과 반대 방향의 `REFERENCED_BY_TR` 을 함께 만든다.

TechnicalReport 노드와 번호가 같은 Spec 노드(Phase-1 이 만든 38.903 · 38.905 · 38.918 규격 번호별 Spec) 사이에는 관계가 없다. Tdoc 이 이 TR 을 고친 기록(`MODIFIES` 등)은 Spec 노드 쪽에만 있다.

### Release 별 TR Spec 노드

Phase-5 KG 는 TR 을 문서 단위로만 다룬다(TR 의 절 노드는 없다). Rel-15 ~ Rel-19 판이 모두 나와 있는 38.903 · 38.905 는 `neo4j/02_load_tr_release_specs.py` 가 Release 마다 Spec 노드를 하나씩 더 만들어 모두 10개를 넣는다. 판 목록은 `release_download_metadata.csv` 10행에서 읽는다. 38.918 은 판이 하나라 만들지 않는다.

| TR | Release : 버전 |
|----|------|
| 38.903 | Rel-15 15.4.0 · Rel-16 16.15.0 · Rel-17 17.4.0 · Rel-18 18.8.0 · Rel-19 19.2.0 |
| 38.905 | Rel-15 15.4.0 · Rel-16 16.8.0 · Rel-17 17.11.0 · Rel-18 18.7.0 · Rel-19 19.3.0 |

각 노드는 `specNumber` · `specRelease` · `specVersion` · `specInRelease`(Release 노드 IRI, `tdoc:release/Rel_18` 꼴)를 갖고, `IN_RELEASE_OF` 로 같은 번호의 규격 번호별 Spec 에, `SPEC_IN_RELEASE` 로 Release 노드에 이어진다. Neo4j 에는 10개가 모두 있고, 모두 두 관계와 `specVersion` 을 갖고 있다. 다만 당시 Neo4j 에 있는 노드의 `specInRelease` 는 적재기를 고치기 전 값인 자기 Spec IRI(`tdoc:spec/{번호}/Rel-NN`)다. 다시 적재해야 바뀐다. 이 노드는 온톨로지에 이미 있는 `tdoc:Spec` 클래스와 `inReleaseOf` 관계를 그대로 쓴다.

적재기는 적재 뒤의 상태만 점검한다: CSV 행마다 Release 별 노드가 하나이고 `IN_RELEASE_OF` · `SPEC_IN_RELEASE` 가 하나씩인지, 규격 번호별 Spec 수가 그대로인지, 늘어난 노드가 Release 별 노드뿐인지. 그래서 이미 적재된 DB 에서 다시 돌려도 통과하고, 점검 결과는 `logs/common/RAN5/release-aware-migration/tr_kg_report.json` 에 남는다. 이전 구축 기록을 작성할 때는 미실행과 보고서 부재를 기록했다. 저장된 검증 기록의 내용은 이 문서 첫머리에서 별도로 안내한다.

계획과 적재 결과는 [tr-release-aware-plan.md](../../../../build/improvement-plans/tr-release-aware-plan.md) §3 · §6 에 있다.

## CQ 검증 결과

`logs/tsg/RAN/formal/RAN5/phase-5/cq_cypher_results.json` (RAN5 Neo4j 7691 에 대해 실행).

| 묶음 | CQ 수 | 결과 |
|------|------|------|
| CQ1 TR 연구 현황 | 4 | 4/4 PASS |
| CQ2 TS 반영 영향 추적 | 5 | 5/5 PASS |
| CQ3 기술별 영향 범위 | 3 | 3/3 PASS |
| CQ4 Release 별 연구 영향 | 3 | 3/3 PASS |
| CQ5 TR 사이 참조 | 3 | 3/3 PASS |
| **합계** | **18** | **18/18 PASS** |

검증기는 결과 행 수가 CQ 마다 정한 최솟값(`expected_min_rows`, CQ2-1 · CQ3-1 은 5, CQ1-1 · CQ1-4 · CQ3-2 는 3, CQ2-3 은 2, CQ5 묶음은 0, 나머지는 1) 이상이고 추가 점검(`guard_defects`)에 걸린 것이 없으면 PASS 로 본다. 행 안의 값이 비어 있는지는 보지 않는다.

CQ5 묶음 3개는 `REFERENCES_TR` 이 0개라 0행을 돌려준다. 이 세 CQ 는 `absent_by_design` 에 `relationship:REFERENCES_TR` 을 적어 두어, 추가 점검이 이 관계가 없음을 결함으로 세지 않는다. 반대로 이 관계가 그래프에 생기면 추가 점검이 그것을 결함으로 잡아 FAIL 이 된다.

당시 그래프에 같은 Cypher를 다시 실행한 기록도 18개 모두 결과 파일과 행 수가 같고 추가 점검에 걸리는 것이 없었다.

## 설계

### TR 과 TS 를 다른 클래스로 둔다

TR 은 Study Item 의 연구 결과이므로 TS(Spec)와 다른 클래스(TechnicalReport)로 둔다. TR 이 TS 에 준 영향은 TRImpact 라는 중간 노드로 표현해, 영향 유형(`impactType`)과 설명(`impactDescription`), 영향받은 절 같은 세부 정보를 함께 담는다.

### Work Item 연결은 설계에만 있다

Spec 은 TR → WorkItem 관계(`relatedToWorkItem`)를 정의하지만, RAN5 Phase-5 파서와 적재기에는 이 관계를 만드는 코드가 없다. 그래서 `RELATED_TO_WORK_ITEM` 은 0개다. Work Item 쪽 정보를 담을 `workItemRpNumber` 속성도 세 TR 모두 비어 있다.

## RAN5 데이터의 특징

| 항목 | 내용 |
|------|------|
| TR 주제 | 단말 적합성 시험. 38.903 은 시험 허용 오차와 측정 불확도, 38.905 는 RF 송수신 시험의 시험 지점 도출, 38.918 은 네트워크 슬라이싱의 단말 전체 스택 시험 연구다 |
| 영향 유형 | ExtendSection 8 · NoChange 1. NewTS · NewSection 은 없다 |
| 영향받은 스펙 | 모두 38.5xx 시험 스펙이다(38.521-1 · 38.521-2 · 38.521-3 · 38.521-4 · 38.522 · 38.533) |
| Release 판 | 38.903 · 38.905 는 Rel-15 ~ Rel-19 판이 모두 있고, 38.918 은 Rel-18 판 하나뿐이다 |

## 알려진 한계

| 항목 | 내용 |
|------|------|
| 영향받은 절이 비어 있다 | Spec 은 TRImpact 에 영향받은 절(`affectedSection`)을 두지만, 입력 CSV 의 `impactsSection` 열이 9행 모두 비어 있어 TRImpact 9개 모두 이 값이 없다 |
| 영향 매핑 CSV 를 만드는 스크립트가 없다 | TR → TS 영향은 이 CSV 9행에서만 오고, 저장소에는 이 CSV 를 만드는 스크립트가 없다 |
| Conclusions 를 10문단 · 800자에서 자른다 | 파서는 절의 첫 10문단을 800자까지만 담고, 잘렸다는 표시는 남기지 않는다. 38.918 의 Conclusions 절은 17문단(1,473자)인데 앞 10문단(751자)만 들어간다 |
| 상태가 버전 주 번호만 본다 | Release 마다 새 판이 나오는 38.903 · 38.905 도 Completed 로 들어간다 |
| TR 과 같은 번호의 Spec 노드가 이어져 있지 않다 | 위 「관계」 참고 |
| Work Item 연결 없음 | 위 「Work Item 연결은 설계에만 있다」 참고 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN5/phase-5/
├── README.md                          # 이 문서
├── step1_tr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # Spec

scripts/tsg/RAN/formal/RAN5/phase-5/
├── tr-parser/
│   └── 01_parse_tr_docs.py            # TR 문서 파싱과 영향 매핑 CSV 읽기
├── neo4j/
│   ├── 01_load_tr_ontology.py         # Neo4j 적재
│   └── 02_load_tr_release_specs.py    # Release 별 TR Spec 노드 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_tr/RAN5/
├── tr_documents.json                  # TechnicalReport 3개
└── tr_impacts.json                    # TRImpact 9개

logs/tsg/RAN/formal/RAN5/phase-5/
├── cq_test_dataset.json               # CQ 데이터셋 (18개)
└── cq_cypher_results.json             # CQ Cypher 검증 결과
```

`logs/tsg/RAN/formal/RAN5/phase-5/cq_test_dataset.dq_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다. TechnicalReport 수가 3개인지 보는 1개이며, 당시 그래프도 3개였다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-5

# Step-1: TR 문서 파싱
python3 tr-parser/01_parse_tr_docs.py

# Step-2: Neo4j 적재 (RAN5 Neo4j 7691 이 떠 있어야 한다)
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
