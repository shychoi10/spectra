# RAN1 Phase-2: Resolution Ontology

## 개요

RAN1 회의 보고서(Final Report)에서 세 가지를 뽑아 Phase-1 Knowledge Graph 에 더한다.

- 결정 사항(Resolution: Agreement · Conclusion · Working Assumption)
- 논의를 이끈 사람이 낸 문서(Summary · SessionNotes)와 그 회사
- 결정 본문에 딸린 그림 · 표 · 차트

결정 본문의 수식은 Word 수식(OMML)을 LaTeX 로 바꿔 함께 싣는다. 회의 합의와 Tdoc 참조는 표준화 경로를 추적하는 근거이며, 규격 반영 여부는 해당 규격 본문과 후속 CR을 함께 대조한다.

## 목표

- **사용자**: 전략·기획, IP·특허 담당(Spec §1.3). CQ 데이터셋은 여기에 표준화 엔지니어를 더한 세 사용자의 질문으로 짰다.
- **핵심 기능**: 회의 결과 분석, 기술 채택 추적, 회사별 기여도 파악, 논의를 이끈 회사(Moderator · Ad-hoc Chair) 분석
- **검증 질문(CQ)**: Spec 의 설계 CQ 여섯 묶음 가운데 CQ5(후속 조치)만 뺐다. 보고서 Annex 가 있어야 답할 수 있어서다. 구현 검증용 데이터셋은 34개이고, Resolution 조회 7 · Tdoc ↔ Resolution 추적 5 · 회사별 기여도 6 · 기술 주도권 분석 3 · 기술 트렌드 13 으로 나뉜다.

## 입력 데이터

아래 입력·산출물 수치와 CQ 결과는 기존 구축·검증 시점의 집계다. 현재 코퍼스 상태는 해당 실행의 입력 범위와 산출물로 대조한다.

| 입력 | 경로 | 수 |
|------|------|-----|
| 회의 보고서 (Word) | `ontology/input/tsg/RAN/formal/meetings/RAN1/Final_Report/` | 61개 (#84 ~ #124bis) |
| Phase-1 Knowledge Graph | RAN1 Neo4j | 결정 · 문서를 이어 붙일 Tdoc · Meeting · Company · AgendaItem |

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | 보고서를 파싱해 결정 · 역할 문서 · 그림 · 표 · 차트 · 수식을 뽑고 JSON-LD 를 만든다 | [step1_parsing.md](step1_parsing.md) |
| Step-2 | Phase-1 Neo4j DB 에 결정 · 역할 문서 · 그림 · 표 · 차트를 더해 적재 | [step2_neo4j.md](step2_neo4j.md) |
| Step-3 | CQ 34개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

Step-3 에는 자연어 질문을 LLM 이 Cypher 로 바꿔 검증하던 경로(Text2Cypher)와 LLM 답변 리포트를 만들던 경로도 있었으나, 실행기가 저장소에 남아 있지 않아 검증 근거로 쓰지 않는다. 남은 기록은 `step3_validation.md` 에 있다.

## RAN1 에서 정한 설계

- **역할 문서를 Tdoc 의 하위 클래스로 둔다**: Summary(FL Summary · Moderator Summary)와 SessionNotes 는 그 자체가 TDoc 번호를 가진 문서라 Tdoc 의 속성을 물려받고, 여기에 `moderatedBy` · `chairedBy` 관계를 더한다(Spec Step 4 §4.2).
- **그림 · 표 · 차트는 메타데이터만 그래프에 싣는다**: 그래프에는 ID · 캡션 · 파일 경로만 두고, 원본은 그림 PNG · 표 HTML · 차트 XML 파일로 따로 저장한다. 표의 수식만 그래프에 함께 싣는다(Spec Step 1 §3.2).
- **수식은 클래스로 두지 않는다**: 수식은 결정 본문의 일부라서 LaTeX 문자열로 본문 안에 넣는다.
- **보고서 본문만 파싱한다**: Annex 는 읽지 않는다. 본문의 `Decision:` 표기는 기술 결정(Agreement · Conclusion · WorkingAssumption)으로 뽑지 않는다. 문서 한 건의 처분을 적은 `Decision:` 문단은 문서 처분 사건으로 따로 읽으며, 그 규칙은 [처분 계약](../../../../build/standards/decision_disposition_contract.md#문서별-결정과-부록-표-처리)에 있다. RAN1 의장은 고정된 역할이라 역할 문서로 두지 않는다.

## 본문 필드 두 개의 쓰임

결정 노드에는 본문 필드가 둘 있다. 수식이 있는 결정만 `contentWithEquations` 를 갖는다.

| 쓰는 곳 | 필드 | 이유 |
|------|------|------|
| 검색 조건 (`WHERE`) | `content` | 수식 자리를 `[EQUATION]` 표지로 바꿔 두어 수식이 글자 비교에 영향을 주지 않는다 |
| 답변 · 화면 표시 (`RETURN`) | `COALESCE(contentWithEquations, content)` | 수식이 있으면 LaTeX 본문, 그 외에는 기본 본문을 쓴다 |

```cypher
// Spec §8 예시: 검색은 content, 반환은 contentWithEquations (없으면 content)
MATCH (r:Agreement)
WHERE r.content CONTAINS 'processing time'
RETURN r.resolutionId, COALESCE(r.contentWithEquations, r.content)
```

## 주요 수치

기존 검증에서 디스크의 JSON-LD 출력(`ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/`)과 그것을 적재한 RAN1 Neo4j 에서 센 값이다.

| 항목 | 값 |
|------|-----|
| Agreement | 22,094 |
| Conclusion | 2,824 |
| WorkingAssumption | 938 |
| Resolution 합계 | 25,856 |
| 수식이 있는 Resolution (`contentWithEquations`) | 1,749 |
| Resolution 이 참조하는 TDoc (`references`) | JSON-LD 4,405건 (참조가 있는 Resolution 2,978건 · 서로 다른 TDoc 3,592개), 이 가운데 Phase-1 TDoc 에 있어 간선이 된 것 4,344건 (결정 2,962개 · TDoc 3,540개) |
| 결정이 나온 회의 | 61 |
| Summary | 3,710 (FL Summary 2,964 · Moderator Summary 746), 모두 `MODERATED_BY` 가 있다 |
| SessionNotes | 721, 모두 `CHAIRED_BY` 가 있다 |
| Summary · SessionNotes 가 나온 회의 | 36 (#100bis-e ~ #124bis) |
| Figure / Table / Chart | 1,411 / 1,518 / 1 (Figure 는 61개 회의 모두에서 나오고 캡션이 붙은 것은 15개다. 파일 경로는 저장소 기준 상대경로이고 모두 실재한다) |
| 결정에 이어진 Figure / Table / Chart | 1,297 / 1,281 / 1 (그림 1,297개는 결정 392개에 이어진다. 나머지는 나온 회의에만 이어진다) |
| CQ Cypher 검증 | 34/34 PASS (`logs/tsg/RAN/formal/RAN1/phase-2/cq_cypher_results.json`) |

참고:

- 이 README 의 예전 판은 `MADE_AT` 가 Resolution 수보다 246건 많다고 적었다(RAN1#100 결정을 #100 과 #100-e 두 회의에 모두 이었다는 설명). 지금 적재기(`01_load_decisions.py`)는 JSON-LD 의 `madeAt` 회의 id 를 옮겨 적지 않고 그대로 찾고, 이번 실행이 쓰지 않은 옛 관계는 지우므로 결정 하나는 회의 하나에만 이어진다.

## 참조번호 판독 범위

| 항목 | 내용 |
|------|------|
| 띄어 쓴 TDoc 번호 | 초기 파서에서는 띄어 쓴 번호 등 16건이 참조에서 빠졌다([당시 기록](step2_neo4j.md)). 현재 파서는 `decision_marks.tdoc_ids`로 `R1- 2004871`, `R1 - 2102245`, `R12211014`와 여러 하이픈 문자를 정규형으로 읽는다. 간선 생성에는 Phase-1 Tdoc 존재도 필요하다 |

moderator 회사가 빠진 Summary 를 세는 쿼리(기존 검증 결과 0):

```cypher
MATCH (sm:Summary) WHERE NOT (sm)-[:MODERATED_BY]->() RETURN count(sm);
```

## Neo4j 관계

| 관계 | 방향 | 뜻 |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | 결정이 나온 회의 |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | 결정이 속한 안건. Phase-1 에 같은 번호의 안건이 없으면 그 아래 안건, 그다음 위 안건에 잇고, 그래도 없으면 형식이 바른 번호에 한해 안건 노드를 새로 만들어 잇는다 |
| `REFERENCES` | Resolution → Tdoc | 결정이 참조한 TDoc. Phase-1 에 있는 TDoc 만 이어진다 |
| `MODERATED_BY` | Summary → Company | Summary 를 낸 moderator 의 회사 |
| `CHAIRED_BY` | SessionNotes → Company | SessionNotes 를 낸 Ad-hoc Chair 의 회사 |
| `PRESENTED_AT` | Summary/SessionNotes → Meeting | 문서가 나온 회의 |
| `HAS_FIGURE` · `HAS_TABLE` · `HAS_CHART` | Resolution → Figure/Table/Chart | 결정에 딸린 그림 · 표 · 차트 |
| `CONTAINED_IN` | Figure/Table/Chart → Meeting | 그림 · 표 · 차트가 나온 회의 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN1/phase-2/
├── README.md                                    # 이 문서
├── step1_parsing.md                             # Step-1 상세
├── step2_neo4j.md                               # Step-2 상세
├── step3_validation.md                          # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN1/phase-2/
├── report-parser/                               # 파서와 안건 정합화 CLI
│   ├── 01_parse_all.py                          # 보고서 전체 파싱 실행
│   ├── report_parser.py                         # 보고서 한 개 파싱
│   ├── toc_parser.py                            # 목차에서 안건 번호 → 제목 표 만들기
│   ├── agenda_matcher.py                        # 본문 제목에 안건 번호 붙이기
│   ├── annex.py                                 # 결정·역할·표·그림·차트의 부록 범위 판정
│   ├── reconcile_agendas.py                     # 원문 제목 대조·안건 배치 제안과 파일 적용 (별도 CLI)
│   ├── decision_extractor.py                    # 결정 사항 추출
│   ├── role_extractor.py                        # Summary · SessionNotes 추출
│   ├── figure_extractor.py                      # 그림 추출
│   ├── table_extractor.py                       # 표 추출
│   ├── chart_extractor.py                       # 차트 추출
│   ├── equation_converter.py                    # Word 수식 → LaTeX
│   └── models.py                                # 파서가 쓰는 데이터 구조
├── ontology/
│   └── 01_generate_jsonld.py                    # JSON-LD 생성
├── neo4j/
│   ├── 01_load_decisions.py                     # 결정 사항 적재
│   ├── 02_load_roles.py                         # Summary · SessionNotes 적재
│   └── 03_load_embedded.py                      # 그림 · 표 · 차트 적재
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_reports/RAN1/          # 파싱 결과 (회의별 JSON)
ontology/output/tsg/RAN/formal/instances/phase-2/RAN1/       # 파서·역할 근거 JSON-LD 9개 + 별도 처분 계층
ontology/output/tsg/RAN/formal/figures/RAN1/                 # 그림 PNG
ontology/output/tsg/RAN/formal/tables/RAN1/                  # 표 HTML
ontology/output/tsg/RAN/formal/charts/RAN1/                  # 차트 XML
logs/tsg/RAN/formal/RAN1/phase-2/cq_test_dataset.json         # CQ 데이터셋
logs/tsg/RAN/formal/RAN1/phase-2/cq_cypher_results.json       # CQ Cypher 검증 결과
logs/tsg/RAN/formal/RAN1/phase-2/cq_test_dataset.dq_tier2_candidates.json  # 데이터 회귀 감지용 별도 CQ 후보 2개 (정본 cq_test_dataset.json과 구분)
```

## 관련 문서

- [Step-1: 보고서 파싱](step1_parsing.md)
- [Step-2: Neo4j 적재](step2_neo4j.md)
- [Step-3: CQ 검증](step3_validation.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
