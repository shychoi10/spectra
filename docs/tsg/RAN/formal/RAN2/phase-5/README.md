# RAN2 Phase-5: TR Ontology Construction

RAN2 TR 원문과 규격 사이의 근거를 `TRImpact` 주장 기록과 검증된 논의·변경 권고·반영 관계로 제공한다. 현행 생성·적재는 원래 행과 원문 발견을 구분하여 원래 15개 주장과 원문 발견 1개를 합친 16개 주장 기록을 보존하며, 그중 2개를 원문이 지지하는 구체적 범위의 `source_verified` 주장으로 제공한다. 검토 대기 14개는 각 행의 원문 판정과 후속 확인 근거를 함께 보존한다.

공통 의미·생성·활용 규약과 실제 원문 판정은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)을 따른다. 아래는 이전 구축 실행의 수치와 설계를 보존한 기록이며, 현행 상태·`NoChange` 생성·대상 연결에는 공통 계약을 적용한다.

저장된 Release별 TR 적재 검증 기록 tr_kg_report.json (실행 후 생성·배포 제외: `logs/common/RAN2/release-aware-migration/tr_kg_report.json`)은 38.822의 5개 판에 각각 변형 노드와 두 관계가 하나씩 있음을 기록한다. 변형·관계 수, 릴리스 구분 없는 노드 수 유지, 추가 노드 범위의 5개 게이트가 모두 True이며 실행 전후 집계는 같다. 이는 저장된 실행 관측으로, 아래 이전 기록의 보고서 부재 관측과 구분하며 현재 DB를 다시 측정한 결과가 아니다.

<details>
<summary>이전 구축 실행 기록과 단계 안내</summary>

## 개요

RAN2 가 맡은 Technical Report(TR) 8개의 메타데이터를 파싱해 Knowledge Graph 에 넣고, TR 이 어떤 TS 에 영향을 주었는지를 관계로 만든다. Phase-1~4 데이터와 이어 연구(TR) → 규격(TS) → 변경(CR) 을 따라갈 수 있게 한다.

## 목표

- **데이터**: TR 문서 8개, TR → TS 영향 매핑 CSV 15행
- **핵심 기능**: TR 연구 현황 분석, TS 반영 추적, 기술별 영향 범위 파악
- **검증 질문(CQ)**: 18개, 다섯 묶음 (`logs/tsg/RAN/formal/RAN2/phase-5/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 용도 |
|------|------|------|
| TR 문서 (Word, TR 마다 1개) | `ontology/input/tsg/RAN/formal/TR/RAN2/` | 범위(scope), 결론(conclusions), 버전, 상태 추출 |
| TR → TS 영향 매핑 CSV (15행) | `ontology/input/tsg/RAN/formal/TR/RAN2/tr_impact_mapping.csv` | TRImpact 생성 (NoChange 1행은 만들지 않음) |
| Phase-1 KG | Neo4j | Spec · Release 연결 |

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TR 문서 파싱 → JSON-LD 생성 | [step1_tr_parsing.md](step1_tr_parsing.md) |
| Step-2 | 인덱스 → TechnicalReport · TRImpact 노드 → 관계 → Spec 연결 | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 18개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

## 주요 수치

`ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/tr_ontology.jsonld` 에서 센 값이다.

| 항목 | 값 |
|------|-----|
| TechnicalReport | 8 |
| TRImpact | 14 (CSV 15행 중 NoChange 1행 제외) |
| 인스턴스 합계 | 22 |
| TRImpact 가 가리키는 Spec | 6개 (36.323, 36.331, 38.300, 38.306, 38.321, 38.331) |

적재기는 이 Spec 6개를 Release 와 무관한 Spec 노드(`specRelease` 가 없는 노드)에서 찾고, 없으면 Phase-1 과 같은 id(`tdoc:spec/{번호}`)로 만든다. 지금 KG 에서 6개 모두 Phase-1 의 Spec 노드에 붙어 있다.

### TR 목록

제목 · 버전 · 상태는 JSON-LD 의 값이고, 크기는 파서가 읽는 입력 DOCX(`ontology/input/tsg/RAN/formal/TR/RAN2/{TR}/`) 한 개의 파일 크기다(1 MB = 1,000,000 바이트).

| TR | 제목 | 버전 | 대상 Release | 상태 | 크기 |
|----|------|------|-------------|------|------|
| 38.744 | Study on AI/ML for Mobility in NR | 19.0.1 | Rel-19 | Living | 1.33 MB |
| 38.804 | Study on New Radio Access Technology Radio Interface Protocol Aspects | 14.0.0 | Rel-14 | Completed | 2.96 MB |
| 38.822 | NR User Equipment (UE) feature list | 19.0.0 | Rel-19 | Completed | 1.12 MB |
| 38.825 | Study on NR Industrial Internet of Things (IoT) | 16.0.0 | Rel-16 | Completed | 0.67 MB |
| 38.832 | Study on enhancement of RAN slicing | 17.0.0 | Rel-17 | Completed | 1.23 MB |
| 38.835 | Study on XR enhancements for NR | 18.0.1 | Rel-18 | Completed | 0.72 MB |
| 38.836 | Study on NR sidelink relay | 17.0.0 | Rel-17 | Completed | 0.97 MB |
| 38.874 | Study on Integrated Access and Backhaul | 16.0.0 | Rel-16 | Completed | 9.04 MB |

### Neo4j 관계

RAN2 Neo4j(7688)에서 센 값이다. Release 별 Spec 노드에 붙은 `IMPACTS_SPEC` 은 0건이다. 역방향 관계(`IMPACT_OF_TR` · `SPEC_IMPACTED_BY` · `REFERENCED_BY_TR`)의 수는 정방향과 같다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `HAS_TR_IMPACT` | TechnicalReport → TRImpact | 14 |
| `IMPACTS_SPEC` | TRImpact → Spec | 14 |
| `TARGET_RELEASE` | TechnicalReport → Release | 8 |
| `REFERENCES_TR` | TechnicalReport → TechnicalReport | 0 |

## CQ 검증 결과

저장된 `logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json`의 2026-11-14 실행 기준이다. 이전 문서의 PASS 13 · NO_DATA 5 기록과 구분한다.

| 묶음 | CQ 수 | 결과 |
|------|-------|------|
| CQ1 TR 연구 현황 | 4 | 4/4 PASS |
| CQ2 TS 반영 추적 | 5 | 5/5 PASS |
| CQ3 기술별 영향 범위 | 3 | PASS 1 · NO_DATA 2 (TR-CQ-3-2, 3-3) |
| CQ4 Release 별 연구 영향 | 3 | 3/3 PASS |
| CQ5 TR 사이의 참조 | 3 | 3/3 PASS (결과 0행이 기대값) |
| **합계** | **18** | **PASS 16 · NO_DATA 2 · FAIL 0** |

CQ5 는 `REFERENCES_TR` 이 0건이라 결과가 항상 0행이다. 데이터셋에서 이 세 CQ 에 `allow_zero: true` 를 달아, 검증 스크립트가 0행을 PASS 로 본다. 반대로 KG 에 `REFERENCES_TR` 이 생기면 이 선언과 어긋난 것으로 센다.

NO_DATA 2개는 `evidenceStatus='source_verified'`인 `TRImpact`의 `IMPACTS_SPEC`만 조회하며 TR 38.836·38.874를 묻는다. tr_impact_evidence.json (실행 후 생성·배포 제외: `ontology/input/tsg/RAN/formal/TR/RAN2/tr_impact_evidence.json`)은 원래 15개 주장과 원문에서 발견한 1개 주장을 구분한다. 검증된 범위는 38.822 → 38.331의 기존 절 변경과 38.825 → 38.300 §16.1.6의 새 절 반영이며, 나머지 14개는 `pending`이다. 판정 기준은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)을 따른다. 통합 이전 재실행 기록의 0행 결과는 해당 실행 당시 관측이다.

TR과 TS 사이의 새 연결은 각 PC에서 받은 TR·CR·발행 TS와 해당 회의 보고서를 대조해 검토합니다. 원문에서 추가로 발견한 주장은 `source_discovery`로 구분하고, 원문 위치·SHA256·판정 범위를 검토 입력에 기록합니다. 승인된 CR을 근거로 삼을 때는 해당 문서의 실제 처분 기록도 함께 확인합니다. 검토 입력을 준비한 뒤 해당 WG의 생성·적재·CQ 검사를 다시 실행하며, 검사 결과는 그 PC의 원문과 구축 범위에 대한 실행 기록으로 보관합니다. 세부 조건은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)의 생성·적재 계약과 재현 절차를 따릅니다.

Phase-2~4 의 CQ 결과 파일 89개(25 + 49 + 15)는 모두 PASS 이다.

## 설계

### TechnicalReport 와 Spec 을 나눈다

TR 은 Study Item 의 연구 결과라서 TS 와 다른 클래스(TechnicalReport)로 둔다. TR 이 TS 에 준 영향은 중간 노드 TRImpact 로 만들어 영향 유형(`impactType`)과 설명을 함께 담는다.

### 상태(`trStatus`) 정하는 방법

파서는 버전 번호의 맨 앞 숫자가 0 이면 Draft, 38.744 는 Living, 나머지는 Completed 로 정한다. 38.744 를 Living 으로 보는 것은 파서 코드에 TR 번호로 직접 적혀 있다. 결론(Conclusions) 절이 없는 TR 은 38.804 와 38.822 두 개다.

### TR → TS 영향 매핑 CSV

입력 CSV 15행은 사람이 직접 적은 것이다. SPECTRA 에 수작업을 두지 않는다는 원칙이 생기기 전에 임시로 쓴 방법이다. TR 의 영향 절(Impact)이 일부 TR 에만 있어서 그때는 TR 본문에서 자동으로 뽑을 수 없었다.

TSG_RAN 에서는 corpus 의미검색 근거를 고정 점수·수렴 규칙으로 판정하는 방식을 쓴다 ([TSG_RAN Phase-5](../../TSG_RAN/phase-5/README.md)). 이 방식을 RAN2 TR 에 적용했을 때 CSV 의 짝을 얼마나 다시 얻는지 측정하는 감사 스크립트가 따로 있다. `--wg RAN2` 로 RAN2 만 돌린다.

- 감사 스크립트: `scripts/common/validation/audit_tr_impact_grounding.py`
- 리포트를 쓰는 곳: `logs/common/tr-impact-grounding-audit/`

NoChange 1행(38.832, RAN2 규격에는 영향이 없다고 적힌 행)은 TRImpact 를 만들지 않는다.

### `REFERENCES_TR` 이 0건인 이유

파서는 TR 8개 모두에서 References 절을 찾았다. 그런데 여기서 인용한 TR 가운데 이 코퍼스 안에 있는 것은 0건이라 `REFERENCES_TR` 이 생기지 않는다(`01_parse_tr_docs.py` 의 `extract_tr_references`). TR 과 Work Item 을 잇는 관계는 이 Phase 의 스크립트가 만들지 않는다.

## Release 별 TR 노드 (release-aware)

이 Phase 의 KG 는 TR 을 문서 단위로만 다룬다(TR 절 노드는 두지 않는다). Release 마다 새 판이 나오는 TR 은 Release 별 Spec 노드를 따로 더했다. TS 와 같은 방식이고, 온톨로지(TTL)의 `tdoc:Spec` 이 TS 와 TR 을 함께 다루므로 온톨로지는 바꾸지 않았다.

- RAN2 대상: 38.822 의 Rel-15 ~ Rel-19, 5개
- 각 노드의 속성: `specNumber`, `specRelease`, `specVersion`(다운로드 메타데이터의 값), `id`
- 연결: `IN_RELEASE_OF` 로 release 와 무관한 TR Spec 노드에, `SPEC_IN_RELEASE` 로 Release 노드에
- 기존 노드와 관계는 바꾸지 않고 더하기만 했다. 검사 6가지가 PASS 였다는 기록이 [TR release-aware 계획](../../../../build/improvement-plans/tr-release-aware-plan.md) §6 에 있다.
- 적재기: `scripts/tsg/RAN/formal/RAN2/phase-5/neo4j/02_load_tr_release_specs.py`. 적재 후 검사 결과를 `logs/common/RAN2/release-aware-migration/tr_kg_report.json` 에 쓴다. 이전 구축 기록을 작성할 때는 이 파일의 부재를 관측했다. 저장된 적재 검증 기록의 내용은 이 문서 첫머리에서 별도로 안내한다.
- 지금 KG 의 끝 상태: 38.822 의 Release 별 노드 5개가 있고, 각각 `IN_RELEASE_OF` 1개 · `SPEC_IN_RELEASE` 1개를 가진다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| 사람이 만든 영향 매핑 | 위 「TR → TS 영향 매핑 CSV」 참고 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN2/phase-5/
├── README.md                          # 이 문서
├── step1_tr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(TR).md     # Spec

scripts/tsg/RAN/formal/RAN2/phase-5/
├── tr-parser/
│   ├── 01_parse_tr_docs.py            # TR 문서 파싱
│   └── 02_generate_tr_jsonld.py       # JSON-LD 생성
├── neo4j/
│   ├── 01_load_tr_ontology.py         # TR 온톨로지 적재
│   └── 02_load_tr_release_specs.py    # Release 별 TR Spec 노드 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/
└── tr_ontology.jsonld                 # TechnicalReport · TRImpact

logs/tsg/RAN/formal/RAN2/phase-5/cq_test_dataset.json    # CQ 데이터셋 (18개)
logs/tsg/RAN/formal/RAN2/phase-5/cq_cypher_results.json  # CQ Cypher 검증 결과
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
