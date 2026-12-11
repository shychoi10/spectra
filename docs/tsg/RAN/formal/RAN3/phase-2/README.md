# RAN3 Phase-2: Resolution + Moderator Ontology

## 개요

RAN3 회의 보고서(Final Report)에서 결정 사항(Resolution: Agreement · Conclusion · Working Assumption), 안건별 사회자 기록(Summary), 표(Table), 그림(Figure)을 뽑아 Phase-1 Knowledge Graph 에 더한다.

## 목표

- **사용자**: 전략·기획, IP·특허 담당
- **핵심 기능**: 회의 결과 분석, 기술 채택 추적, 회사별 기여도 파악, 사회자(Moderator) 역할 분석
- **검증 질문(CQ)**: 22개. 설계 CQ 묶음 가운데 CQ1(Resolution 조회) 8개 · CQ2(Tdoc ↔ Resolution 추적) 4개 · CQ3(회사별 기여도) 4개 · CQ4(사회자 역할) 3개 · CQ6(트렌드 비교) 3개를 쓰고, CQ5(후속 조치)는 뺐다.

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| 회의 보고서 (Word) | `ontology/input/tsg/RAN/formal/meetings/RAN3/Final_Report/` | 60개 (#91 ~ #132) |

Phase 를 처음 만들 때는 보고서가 51개였고(#91 ~ #130), 그 뒤 보고서가 더해져 지금은 60개다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | Spec 작성 → 파서 구현(10개 모듈) → 보고서 파싱과 JSON-LD 생성 | [step1_parsing.md](step1_parsing.md) |
| Step-2 | Phase-1 Neo4j DB 에 Resolution · Summary · Table · Figure 를 더해 적재 | [step2_neo4j.md](step2_neo4j.md) |
| Step-3 | CQ 22개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

## RAN3 에서 정한 설계

착수 전 조사에서 RAN3 보고서를 모두 훑어 본 결과를 바탕으로 정했다.

- **사회자 기록(Summary) 클래스를 둔다**: RAN3 보고서에는 안건마다 `(ZTE - moderator)` 처럼 사회자 회사를 적는 줄이 많다(착수 전 조사 1,703건). 그래서 CQ4(역할 분석)를 넣었다. `(COMPANY - moderator)` 와 `(moderator - COMPANY)` 두 꼴을 읽는다.
- **SessionNotes 클래스와 후속 조치(CQ5)는 두지 않는다.**
- **표와 그림을 남기고 차트 · 수식 클래스는 두지 않는다**: 그림은 RAN1 · RAN2 · RAN4 와 같은 규칙(캡션 경로 + 공용 `docx_figures.report_units` 의 캡션 없는 그림 단위, 크기 하한 없음, 표지 구간과 부록 제외)으로 뽑는다. 모든 RAN WG 에서 그림 · 표 · 수식을 남기고 추적해야 하기 때문이다. 차트 추출기가 없으므로 차트 단위는 그림으로 남긴다. 수식이 없으므로 본문 필드도 `content` 하나만 쓴다. 근거와 규칙 전문은 Spec Step 4 §4.3 의 주의와 [step1_parsing.md](step1_parsing.md) 의 그림 주의에 있다.
- **라운드 번호(`roundNumber`)를 두지 않는다**: RAN3 보고서는 논의를 라운드로 나누지 않는다.
- **TDoc 참조는 `R3-` 뒤 6자리** 패턴으로 찾는다.
- **bis 표기**: 보고서 파일 이름에 `91bis` · `95Bis` · `107bis-e` · `121-bis` 가 섞여 있어 모두 소문자 `bis` 로 맞춘다.
- **제목 스타일이 없는 보고서**: 착수 전 조사 때 #121-bis 보고서에는 제목 스타일이 하나도 없어, 목차가 없으면 본문 텍스트의 `N.N 제목` 꼴과 굵은 글씨로 안건을 찾는 대체 경로를 만들었다(`report_parser.py`). 지금 디스크의 이 보고서에는 제목 스타일 문단이 103개 있다.

## 주요 수치

지금 디스크의 JSON-LD 출력(`ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/`)에서 센 값이다. Neo4j 수치는 이 문서 작성 당시의 읽기 전용 조회 기록이며, 사회자 연결은 해당 행에 구분했다.

| 항목 | 값 |
|------|-----|
| Agreement | 2,028 |
| Conclusion | 537 |
| WorkingAssumption | 357 |
| Resolution 합계 | 2,922 |
| Summary (사회자 기록) | 309 (23개 회의). 사회자 회사(`moderatedBy`)가 있는 것 269, 이 가운데 Neo4j 에서 Phase-1 Company 에 이어진 것(`MODERATED_BY`) 261 |
| Table | 24 (14개 회의). 결정 본문 범위 안에 놓여 결정에 이어진 것(`HAS_TABLE`) 13 |
| Figure | 2 (2개 회의: #93 `FIG-93-001` · #126 `FIG-126-001`, 둘 다 캡션 없는 그림 단위). 결정 본문 범위 안에 놓여 결정에 이어진 것(`HAS_FIGURE`) 1(`AGR-126-12.3-001` → `FIG-126-001`) |
| Resolution 이 참조하는 TDoc (`references`) | 329 (Agreement 210 · Conclusion 114 · Working Assumption 5). 참조가 있는 결정은 199개이고, 참조한 번호(서로 다른 TDoc 307개)는 모두 Phase-1 TDoc 에 있어 Neo4j `REFERENCES` 도 329건이다 |
| 결정이 나온 회의 | 60개 가운데 59개 |
| CQ Cypher 검증 | 22/22 PASS (`logs/tsg/RAN/formal/RAN3/phase-2/cq_cypher_results.json`). 저장된 검증 결과다 |

참고:

- Spec 부록 A 와 `step1_parsing.md` · `step2_neo4j.md` 는 위 표와 같은 지금 값으로 맞췄다. 보고서 51개로 처음 파싱했을 때는 Agreement 1,192 · Conclusion 537 · Working Assumption 140 · Summary 242 · Table 36 · `MODERATED_BY` 211 · `REFERENCES` 7,353 이었다.
- 이 문서를 쓰는 동안 보고서 60개를 다시 파싱해 JSON-LD 를 새로 만들었다. 바로 앞 파싱의 값은 Agreement 2,003 · Conclusion 539 · Working Assumption 172 · `references` 10,722 였다. 새 파서는 결정 본문을 다음 `Decision:` 줄이나 다음 TDoc 항목 앞에서 끊는다(예외 조건까지 `scripts/tsg/RAN/formal/common/decision_marks.py` 머리말에 있다). 앞 파싱에서는 결정 본문에 그 뒤의 `Decision: The document was revised to R3-…` 줄과 다음 TDoc 항목들이 붙어 있었고, `references` 는 본문에 적힌 TDoc 번호에서 뽑기 때문에 본문이 짧아지면서 크게 줄었다.
- 사회자를 많이 맡은 회사는 대소문자를 무시하고 세면 ZTE 57 · Huawei 49 · Ericsson 32 · CATT 24 · Nokia 23 이다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| 결정이 없는 회의 | #91 보고서에서는 Resolution 이 하나도 나오지 않는다 |
| Conclusion 쏠림 | Conclusion 537건 가운데 468건(87.2%)이 #94 · #97 · #93bis 세 회의에서 나온다 |
| 사회자 회사 표기 | 원문 표기는 JSON-LD에 보존한다. 적재기는 선언된 Phase-1 별칭으로 회사 URI를 정규화하고 같은 `Company.id`에 연결한다. 공동 사회자는 개별 회사로 연결한다. 당시 조회의 미매칭 8건에는 공동 사회자 한 칸 표기, 두 글자 이하 약칭, 별칭 없는 줄임말, 사람 이름이 포함됐다. 현행 매칭 결과는 적재기의 `[MODERATED_BY]` 집계로 확인한다 |
| 사회자 회사가 없는 Summary | 309개 가운데 40개다. 파서는 `Company Owner` 같은 서식 문구를 회사 이름으로 받지 않는다(`summary_extractor.py`) |

## Neo4j 관계

| 관계 | 방향 | 뜻 |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | 결정이 나온 회의 |
| `PRESENTED_AT` | Summary → Meeting | 사회자 기록이 나온 회의 |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | 결정이 속한 안건. 정확히 맞지 않으면 같은 회의의 하위·상위 안건을 찾습니다 |
| `BELONGS_TO` | Summary → AgendaItem | 사회자 기록이 속한 안건. Resolution과 같은 안건 대조 규칙을 사용합니다 |
| `REFERENCES` | Resolution → Tdoc | 결정이 참조한 TDoc |
| `MODERATED_BY` | Summary → Company | 안건의 사회자 회사 |
| `CONTAINED_IN` | Table · Figure → Meeting | 표나 그림이 실린 회의 |
| `HAS_TABLE` | Resolution → Table | 결정 본문이 차지한 블록 범위 안에 놓인 같은 회의의 표. 결정 글의 `Table N` 번호로는 잇지 않는다(`step1_parsing.md` 의 「주의」) |
| `HAS_FIGURE` | Resolution → Figure | 결정 본문이 차지한 블록 범위 안에 놓인 같은 회의의 그림. `HAS_TABLE` 과 같은 위치 규칙이다 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN3/phase-2/
├── README.md                                    # 이 문서
├── step1_parsing.md                             # Step-1 상세
├── step2_neo4j.md                               # Step-2 상세
├── step3_validation.md                          # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN3/phase-2/
├── report-parser/                               # 파서 (10개 모듈)
│   ├── 01_parse_all.py
│   ├── models.py
│   ├── report_parser.py
│   ├── toc_parser.py
│   ├── agenda_matcher.py
│   ├── annex.py                                 # 부록 시작 블록 판정 (표 · 결정 · 그림이 같이 쓴다)
│   ├── decision_extractor.py
│   ├── summary_extractor.py                     # 사회자 기록 추출 (RAN3 에만 있다)
│   ├── table_extractor.py
│   └── figure_extractor.py                      # 그림 추출 (캡션 경로 + 캡션 없는 그림 단위)
├── neo4j/                                       # Neo4j 적재
│   └── 01_load_decisions.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/       # JSON-LD 6개 (figures.jsonld 포함)
ontology/output/tsg/RAN/formal/tables/RAN3/                  # 표 HTML
ontology/output/tsg/RAN/formal/figures/RAN3/                 # 그림 파일 (RAN3_{회의}/FIG-{회의}-{SEQ}.*)
logs/tsg/RAN/formal/RAN3/phase-2/cq_test_dataset.json         # CQ 데이터셋 (22개)
logs/tsg/RAN/formal/RAN3/phase-2/cq_cypher_results.json       # CQ Cypher 검증 결과
```

`logs/tsg/RAN/formal/RAN3/phase-2/cq_test_dataset.dq_tier2_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-2

# Step-1: 보고서 파싱과 JSON-LD 생성 (--meetings RAN3#132 처럼 회의를 주면 그 회의만)
python3 report-parser/01_parse_all.py

# Step-2: Neo4j 적재 (RAN3 Neo4j 7689 가 떠 있어야 한다)
python3 neo4j/01_load_decisions.py

# Step-3: CQ 검증
python3 validation/01_validate_cq_cypher.py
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
