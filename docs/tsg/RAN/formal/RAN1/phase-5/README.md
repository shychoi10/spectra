# RAN1 Phase-5: TR Ontology Construction

RAN1 TR 원문과 규격 사이의 근거를 `TRImpact` 주장 기록과 검증된 논의·변경 권고·반영 관계로 제공한다. 현행 생성·적재는 원래 행과 원문 발견을 구분하여 37개 주장 기록을 보존하며, 그중 0개를 원문이 지지하는 구체적 범위의 `source_verified` 주장으로 제공한다. 검토 대기 37개는 각 행의 원문 판정과 후속 확인 근거를 함께 보존한다.

공통 의미·생성·활용 규약과 실제 원문 판정은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)을 따른다. 아래는 이전 구축 실행의 수치와 설계를 보존한 기록이며, 현행 상태·`NoChange` 생성·대상 연결에는 공통 계약을 적용한다.

<details>
<summary>이전 구축 실행 기록과 단계 안내</summary>

## 개요

RAN1 Technical Report(TR) 문서에서 메타데이터(Scope, Conclusions)와 TR 이 TS 에 미치는 영향(TRImpact)을 뽑아 Knowledge Graph 를 넓힌다. Phase-1~4 데이터와 이어 연구(TR) → 규격(TS) → 변경(CR) → 결정(Resolution) 순서로 따라갈 수 있게 한다.

## 목표

- **데이터**: RAN1 TR 26개 (38.742 ~ 38.901)
- **핵심 기능**: TR 연구 현황, TR 이 TS 에 준 영향, 기술별 영향 범위, release 별 연구 영향, TR 사이 참조
- **검증 질문(CQ)**: 18개 (`logs/tsg/RAN/formal/RAN1/phase-5/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| TR 원문 (Word) | `ontology/input/tsg/RAN/formal/TR/RAN1/{TR 번호}/` | TR 26개 |
| TR → TS 영향 표 | `ontology/input/tsg/RAN/formal/TR/RAN1/tr_impact_mapping.csv` | 37행 (NewSection 15 · ExtendSection 13 · NewTS 1 · NoChange 8) |
| TR → Work Item 표 | `ontology/input/tsg/RAN/formal/TR/RAN1/tr_workitem_mapping.csv` | 26행 (Neo4j 적재 때 읽는다) |
| Phase-1 · Phase-3 KG | Neo4j | Spec · Release · WorkItem · Section 연결 |

영향 표에서 `NoChange` 행 8개는 TRImpact 를 만들지 않는다. 나머지 29행이 TRImpact 29개가 된다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TR 문서 파싱(메타데이터 추출) → 영향 표 읽기 → JSON-LD 생성 → JSON-LD 검증 | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | 인덱스 생성 → TechnicalReport · TRImpact 노드 생성 → 동적 Spec · Release 노드 생성 → 관계 생성 | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 18개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

## 주요 수치

| 항목 | 값 |
|------|-----|
| TR 문서 | 26개 |
| TechnicalReport | 26개 |
| TRImpact | 29개 |
| 동적 Spec | 0개 |
| **인스턴스 합계** | **55개** |
| JSON-LD 검증 | 55개, 오류 0 · 경고 0 |

출처는 `ontology/output/tsg/RAN/formal/instances/phase-5/RAN1/generation_metadata.json` 과 `logs/tsg/RAN/formal/RAN1/phase-5/jsonld_validation_report.json` 이다.

**동적 인스턴스**: 영향 표의 TS 가 Phase-1 Spec 목록에 없으면 생성기가 그 Spec 의 최소 인스턴스를 `spec_section_dynamic.jsonld` 에 싣고, 적재기가 대표 Spec 노드(Phase-1 과 같은 `id`)로 만든다. 지금은 영향 표의 TS 가 모두 Phase-1 에 있어 0개이고 파일도 만들지 않는다. TS 절은 (spec, release) 별로만 있으므로 동적 Section 은 만들지 않는다. TRImpact 의 절 연결(`IMPACTS_SECTION`)은 최신 release 의 기존 Section 에서 찾아지는 경우에만 만든다(29개 중 21개). 설계 Spec §5.2 는 아직 동적 Section 생성을 적고 있다.

## 여러 release 에 걸쳐 갱신되는 TR 의 release 별 노드

Phase-5 KG 는 TR 을 문서 단위로만 다룬다(TR 의 절 노드는 만들지 않는다. TR 절은 Phase-9 의 Vector DB 가 다룬다). 여러 release 에 걸쳐 계속 갱신되는 TR 에 한해, release 마다 **문서 단위 Spec 노드**를 하나씩 더했다. 온톨로지(`ontology/schema/tdoc-ontology.ttl` 4.1.0)의 `tdoc:Spec`(TS 와 TR 공용)과 `inReleaseOf` 정의 안에서 한 일이라 온톨로지는 바꾸지 않았다.

- RAN1 에서 더한 노드는 **9개**다(38.769 Rel-19/20 · 38.843 Rel-18/19 · 38.901 Rel-15~19).
- 각 노드는 `specRelease` · `specVersion`(다운로드 메타데이터에서 읽은 값) · `id` 속성을 갖는다. `IN_RELEASE_OF` 로 release 와 무관한 기존 Spec 노드에, `SPEC_IN_RELEASE` 로 Release 노드에 이어진다.
- 기존 Spec 노드와 기존 관계는 그대로 두고 새 노드와 관계만 더한다. 점검은 적재 뒤의 상태만 본다: CSV 행마다 release 별 노드가 하나이고 `IN_RELEASE_OF` · `SPEC_IN_RELEASE` 가 하나씩인지, release 와 무관한 Spec 노드 수가 그대로인지, 늘어난 노드가 release 별 노드뿐인지. 그래서 이미 적재된 KG 에서 다시 돌려도 통과한다. 현재 KG 에서 9개 모두 노드 1 · 관계 1 · 1 이다.
- 적재 스크립트: `scripts/tsg/RAN/formal/RAN1/phase-5/neo4j/02_load_tr_release_specs.py`
- 계획과 실행 결과: `docs/tsg/build/improvement-plans/tr-release-aware-plan.md` §6

## CQ 검증 결과

| 분류 | CQ 수 | 결과 |
|----------|--------|------|
| CQ1_TR연구현황분석 | 4 | 4/4 PASS |
| CQ2_TS반영영향추적 | 5 | NO_DATA 5 |
| CQ3_기술별영향범위 | 3 | NO_DATA 3 |
| CQ4_릴리스별연구영향 | 3 | 3/3 PASS |
| CQ5_TR간참조관계 | 3 | 3/3 PASS |
| **합계** | **18** | **PASS 10 · NO_DATA 8 · FAIL 0** (`logs/tsg/RAN/formal/RAN1/phase-5/cq_cypher_results.json`) |

CQ2·CQ3의 8개는 `evidenceStatus='source_verified'`인 `TRImpact`의 `IMPACTS_SPEC`만 조회한다. 위 기존 실행에서 RAN1의 TR 영향 주장 37개는 모두 `pending`이었다. CR 반영 근거를 연결해 확인할 필요가 있었고, 원래 CSV의 일부 행은 당시 파싱한 TS 판본에 없는 절을 가리켰다.

당시 RAN1·RAN2 CR 원문 docx 13,120개에서 이 CQ들이 묻는 TR 번호를 찾은 결과, RAN1에서는 TR 38.769 자체를 고치는 문서만 발견했고 TS를 바꾸면서 해당 TR을 인용한 CR은 발견하지 못했다. 같은 8개 CQ는 통합 이전의 재실행에서도 0행이었다. 이는 해당 입력·판본에서의 개발 시점 관측값이다.

각 PC에서는 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)에 따라 원문을 대조하고, 로컬에서 생성한 `tr_impact_evidence.json`과 CQ 결과를 함께 확인한다. 위 표의 `logs/tsg/RAN/formal/RAN1/phase-5/cq_cypher_results.json`도 각 PC의 실행 결과이며, 과거 개발 실행 기록은 배포본에 포함하지 않는다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN1/phase-5/
├── README.md                          # 이 문서
├── step1_tr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # Spec

scripts/tsg/RAN/formal/RAN1/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # TR 문서 파싱
│   ├── 02_generate_tr_jsonld.py       # JSON-LD 생성
│   └── 03_validate_jsonld.py          # JSON-LD 검증
├── neo4j/
│   ├── 01_load_tr_ontology.py         # Neo4j 적재
│   └── 02_load_tr_release_specs.py    # TR 의 release 별 Spec 노드 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_tr/RAN1/tr_metadata.json   # TR 파싱 결과

ontology/output/tsg/RAN/formal/instances/phase-5/RAN1/
├── technical_reports.jsonld           # TechnicalReport 26개
├── tr_impacts.jsonld                  # TRImpact 29개
└── generation_metadata.json           # 생성 수치

logs/tsg/RAN/formal/RAN1/phase-5/
├── cq_test_dataset.json               # CQ 데이터셋 (18개)
├── cq_cypher_results.json             # CQ Cypher 검증 결과
└── jsonld_validation_report.json      # JSON-LD 검증 결과
```

## 관련 문서

- [Step-1: TR 파싱](step1_tr_parsing.md)
- [Step-2: Neo4j 적재](step2_neo4j_loading.md)
- [Step-3: CQ 검증](step3_validation.md)
- [TR Ontology Spec](design-spec/tdoc_ontology_specs%28TR%29.md)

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
