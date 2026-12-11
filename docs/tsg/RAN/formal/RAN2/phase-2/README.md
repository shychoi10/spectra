# RAN2 Phase-2: Resolution Ontology

## 개요

RAN2 회의 보고서(Final Report)에서 결정 사항(Resolution: Agreement · Conclusion · Working Assumption)과 표(Table)를 뽑아 Phase-1 Knowledge Graph 에 더한다.

## 목표

- **사용자**: 전략·기획, IP·특허 담당
- **핵심 기능**: 회의 결과 분석, 기술 채택 추적, 회사별 기여도 파악
- **검증 질문(CQ)**: 설계 CQ 여섯 묶음 가운데 CQ1(Resolution 조회) · CQ2(Tdoc ↔ Resolution 추적) · CQ3(회사별 기여도) · CQ6(트렌드 비교) 네 묶음을 쓰고, CQ4(역할)와 CQ5(후속 조치)는 뺐다. 구현 검증용으로는 이를 25개로 늘렸다(Spec Appendix A.2).

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| 회의 보고서 (Word) | `ontology/input/tsg/RAN/formal/meetings/RAN2/Final_Report/` | 61개 |

Phase 를 처음 만들 때는 보고서가 58개였고, 그 뒤 보고서가 더해져 지금은 #93 부터 #134 까지 61개다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | Spec 작성(14개 항목 검증, 12건 수정) → 파서 구현(7개 모듈) → Spec 대비 검증 | [step1_parsing.md](step1_parsing.md) |
| Step-2 | Phase-1 Neo4j DB 에 Resolution 과 표를 더해 적재 | [step2_neo4j.md](step2_neo4j.md) |
| Step-3 | CQ 25개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

Step-3 에는 자연어 질문을 LLM 이 Cypher 로 바꿔 검증하던 경로(Text2Cypher)도 있었으나, 실행기와 결과물이 저장소에 남아 있지 않아 검증 근거로 쓰지 않는다. 남은 기록은 `step3_validation.md` 에 있다.

## RAN2 에서 정한 설계

착수 전 조사에서 RAN2 보고서를 모두 훑어 본 결과를 바탕으로 정했다.

- **역할 클래스(Summary · SessionNotes)를 두지 않는다**: Moderator 1건, FL Summary 0건, Session Notes 0건이라 CQ4(역할 분석)를 통째로 뺐다.
- **후속 조치(CQ5)를 두지 않는다**: 보고서의 Annex 를 파싱하지 않는다.
- **차트 · 수식 클래스는 두지 않는다**: 차트 0건. 그림은 Final Report 61개 가운데 19개 회의에서 71건이 나와 Figure 로 남긴다. 수식은 따로 클래스를 두지 않고 Table `equations` 와 Resolution `contentWithEquations` 에 넣는다. 표는 보고서마다 14~33개 있다.
- **본문 필드는 `content` 와 `contentWithEquations` 다**: 검색은 `content`(수식 자리 `[EQUATION]`)를 쓰고, 수식이 든 결정 3건(AGR-109bis-e-6.2.3-003 · WA-95-UNKNOWN-001 · WA-95bis-UNKNOWN-002)에만 `contentWithEquations` 를 둔다. RAN1 과 같은 규칙이다.

## 주요 수치

지금 디스크의 JSON-LD 출력(`ontology/output/tsg/RAN/formal/instances/phase-2/RAN2/`)에서 센 값이다.

| 항목 | 값 |
|------|-----|
| Agreement | 5,026 |
| Conclusion | 23 |
| WorkingAssumption | 322 |
| Resolution 합계 | 5,371 |
| Table | 57 (범위 밖 부록의 표는 뺀다. 브레이크아웃 세션 부록은 본문으로 읽는다. 칸 안 수식이 든 표 2개, `equations` 18식) |
| Figure | 71 (19개 회의. 캡션 기반 6 · 구조 기반 65) |
| Resolution 이 참조하는 TDoc (`references`) | 1,024 (Agreement 1,008 · Conclusion 4 · Working Assumption 12). 참조가 있는 결정 508개 · 서로 다른 TDoc 988개. Phase-1 TDoc 에 없는 번호 1개(R2-1801646)는 적재할 때 관계를 만들지 못해 Neo4j 의 `REFERENCES` 는 1,023개다 |
| 안건 번호를 읽지 못한 Resolution (`resolutionBelongsTo` 가 `UNKNOWN`) | 15 (#95bis 5 · #95 4 · #94 3 · #96 2 · #93bis 1). 15개 모두 브레이크아웃 세션 부록 안의 안건 번호 없는 요약 절("Summary of the LTE Break-Out session …", "Summary of Agreements from RAN2#95" 따위)에 놓인 결정이다. 결정 문단은 바로 앞 절의 안건을 받는데(`decision_extractor.py` 의 `_get_agenda_for_index`), 그 절에 안건 번호가 없어 `UNKNOWN` 이 된다. 번호 없는 절에 앞 안건을 주는 `agenda_matcher.inherit_unnumbered` 는 앞뒤 번호가 한 안건 안에서 이어질 때만 주는데, 이 요약 절들은 번호가 거꾸로 가는 자리(18 다음 8.3, 8.6.3 다음 7.14 따위)이거나 뒤에 번호가 없는 자리라 그대로 `UNKNOWN` 으로 남는다(`parsed_reports/RAN2` 의 절 차례로 확인). 적재기는 `UNKNOWN` 을 안건 번호로 받지 않으므로, 적재하면 이 15개는 `RESOLUTION_BELONGS_TO` 없이 들어간다 |
| 결정이 나온 회의 | 61 |
| CQ Cypher 검증 | 25/25 PASS (`logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json`). 지금의 JSON-LD 를 적재한 DB 에서 잰 결과다 |

참고:

- Spec Appendix A.1 · A.2 와 `step1_parsing.md` · `step2_neo4j.md` 는 위 표와 같은 지금 값으로 맞췄다. 보고서 58개로 처음 파싱했을 때는 Agreement 3,413 · Conclusion 171 · Working Assumption 189 · Table 138 이었다. 지금은 범위 밖 부록을 빼고 브레이크아웃 세션 부록만 본문으로 읽는다(`report-parser/annex.py`).
- CQ 결과 파일은 25/25 PASS 다.
- 이 문서를 쓰는 동안 보고서 61개를 다시 파싱해 JSON-LD 를 새로 만들었다. 바로 앞 파싱의 값은 Agreement 3,578 · Conclusion 201 · Working Assumption 199 · `references` 13,556 · 안건을 찾지 못한 Resolution 28 이었다. 새 파서는 결정 표지로 읽는 꼴과 결정 본문이 끝나는 자리를 다시 정했다(`scripts/tsg/RAN/formal/common/decision_marks.py` 머리말). 본문은 다음 `Decision:` 줄이나 다음 TDoc 항목 앞에서 끊는다. `references` 는 본문에 적힌 TDoc 번호에서 뽑기 때문에, 앞 파싱에서 본문에 붙어 있던 뒤쪽 TDoc 항목들이 빠지면서 크게 줄었다.
- 그 뒤 부록 규칙(범위 밖 부록은 빼고 브레이크아웃 세션 부록은 본문으로 읽는다, `report-parser/annex.py`)을 넣어 다시 파싱하고 RAN2 Neo4j 에 다시 적재했다. Resolution 5,371 · Table 57 · 안건 없는 Resolution 15 · 결정이 나온 회의 61 이 위 표와 같다. 줄어든 Conclusion 은 대부분 부록 F(회의 뒤 처리)의 이메일 논의 결과였다(`step1_parsing.md` 의 「주의」). 그 뒤 그림 규칙을 바꿔(크기 하한 없이 본문의 그림 단위를 모두 잡는다, `step1_parsing.md` 의 「주의」) 다시 적재해 Figure 가 14 에서 71 이 되었다.
- 다시 적재한 뒤 CQ2-4 와 CQ2-5 가 0행이 되어 두 CQ 의 예시를 바꿨다. 두 CQ 는 결정 본문 뒤에 다음 TDoc 항목이 붙어 있던 앞 파싱에서만 행이 나왔다. 바꾼 내용과 근거는 `step3_validation.md` 에 있다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| Conclusion 표기 | Conclusion 23개 가운데 11개가 #109bis-e 에서 나왔고, 나머지 12개는 10개 회의(#95 · #106 · #107 · #109-e · #116bis-e · #121 · #124 · #125bis · #130 · #131bis)에 1 ~ 2개씩 있다. 초기 회의(#93 ~ #95bis)의 Conclusion 은 대부분 부록 F(회의 뒤 처리)에 적힌 이메일 논의 결과여서 부록 규칙으로 빠졌다 (Spec P2-V02) |
| 요약 절의 되풀이 | 안건 없는 요약 절(위 `UNKNOWN` 15개)의 결정은 같은 회의 본문의 결정을 다시 실은 것이 많다. 예를 들어 AGR-95-UNKNOWN-001 은 66줄 중 55줄이 같은 회의 본문 결정에도 있다. AGR-95bis-UNKNOWN-002 는 앞 회의의 AGR-95-UNKNOWN-001 과 83줄이 모두 같은, 회의를 건너 실린 복사본이다. 파서는 원문에 결정으로 표시된 문단을 그대로 읽으므로 이 되풀이를 걸러 내지 않는다 |
| 표지 없는 `=>` 결과 줄 | 회의 요약에는 합의로 실렸지만 본문에는 Agreement 표지 없이 `=>` 로만 적힌 결과 줄은 RAN2 결정 표지 규칙(`decision_marks.py`)에서 결정이 아니다. 예: #96 블록 6335 의 "=> For UEs supporting Uu broadcast…" |

## Neo4j 관계

| 관계 | 방향 | 뜻 |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | 결정이 나온 회의. JSON-LD `madeAt`을 Phase-1 `Meeting.id`와 그대로 매칭하며, 회의 노드를 새로 만들지 않는다. 당시 DB에서 회의 둘 이상에 이어진 결정은 0개였다(`MADE_AT` 5,371 = Resolution 5,371) |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | 결정이 속한 안건 |
| `REFERENCES` | Resolution → Tdoc | 결정이 참조한 TDoc |
| `HAS_TABLE` | Resolution → Table | 결정 본문이 차지한 블록 범위 안에 놓인 같은 회의의 표. 결정 글의 `Table N` 번호로는 잇지 않는다(`step1_parsing.md` 의 「주의」) |
| `HAS_FIGURE` | Resolution → Figure | 표와 같은 규칙으로 잇는 그림. 그림 15개가 결정 7개(5개 회의)에 이어진다. 나머지 그림 56개는 결정 본문의 블록 범위 밖에 있다 |
| `CONTAINED_IN` | Table · Figure → Meeting | 표 · 그림이 실린 회의 (Table 57 · Figure 71) |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN2/phase-2/
├── README.md                                    # 이 문서
├── step1_parsing.md                             # Step-1 상세
├── step2_neo4j.md                               # Step-2 상세
├── step3_validation.md                          # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN2/phase-2/
├── report-parser/                               # 보고서 파서
│   ├── 01_parse_all.py
│   ├── models.py
│   ├── report_parser.py
│   ├── toc_parser.py
│   ├── agenda_matcher.py
│   ├── decision_extractor.py
│   ├── equation_converter.py                    # 본문·표 칸 OMML → LaTeX
│   ├── table_extractor.py
│   ├── figure_extractor.py
│   └── annex.py
├── neo4j/                                       # Neo4j 적재
│   └── 01_load_decisions.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/output/tsg/RAN/formal/instances/phase-2/RAN2/       # JSON-LD 5개
logs/tsg/RAN/formal/RAN2/phase-2/cq_test_dataset.json         # CQ 데이터셋
logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json       # CQ Cypher 검증 결과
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
