# RAN5 Phase-2: Resolution Ontology

## 개요

RAN5 회의의 Final Report(Word) 37건에서 회의 결론(Conclusion), 표(Table), 그림(Figure), TDoc 별 논의 글(`discussionText`)을 뽑아 Phase-1 Knowledge Graph 에 더한다.

## 목표

- **사용자**: 전략·기획 담당, IP·특허 담당 (Spec §1.3)
- **핵심 기능**: 회의 결과 분석, 기고가 결론에 쓰였는지 추적, 회사별 기여도 파악
- **검증 질문(Competency Questions, CQ)**: 16개 = 결론 조회 6 · TDoc–결론 추적 4 · 회사 기여도 4 · 추이 2. Spec 의 CQ4(독립 역할 노드·구조화 Summary 검출 0건)와 CQ5(후속 조치, Annex 에 의존)는 뺐고, Agreement · Working Assumption 을 조회하는 CQ 도 그 결정이 없어서 뺐다.

## 입력 데이터

| 입력 | 형태 | 경로 |
|------|------|------|
| Final Report (Word) | 비정형 | `ontology/input/tsg/RAN/formal/meetings/RAN5/Final_Report/` (파일 37개, RAN5#76 ~ #112) |
| Phase-1 KG | 그래프 | RAN5 Neo4j(7691) 의 Meeting · AgendaItem · Tdoc |

- 회의 번호는 파일 이름에서 읽는다. 37개 회의가 번호 순으로 빠짐없이 이어지고 bis 회의는 없다.
- 안건 번호와 제목은 목차(TOC 1~8 스타일)에서 읽는다. 목차가 없는 문서는 제목(Heading) 문단에서 읽는다. Heading 1 은 문서 제목으로 보고 안건으로 쓰지 않으며, Heading 2~8 이 안건 1~7 단계다(Spec §4.6).

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | Final Report 파싱 → JSON-LD 생성 | [step1_parsing.md](step1_parsing.md) |
| Step-2 | Neo4j 적재 | [step2_neo4j.md](step2_neo4j.md) |
| Step-3 | CQ 16개 Cypher 검증 | [step3_validation.md](step3_validation.md) |

## RAN5 에서 정한 설계

- **결정은 Conclusion 하나만 둔다.** Spec 은 Agreement 를 「사실상 없음」, Working Assumption 을 「없음」으로 보고 클래스에서 뺐다(Spec §6.4). 파서는 Agreement · Working Assumption 표시를 노드로 만들지 않고, Conclusion 본문이 어디서 끝나는지 정할 때만 쓴다(`decision_extractor.py`).
- **결론 id** 는 `CON-{회의 번호}-{안건 번호}-{순번}` 이다(예: `CON-77-6.5.6.5-001`). 순번은 안건 안에서 나온 차례라서, 파서가 결론을 하나 더 읽거나 덜 읽으면 뒤 순번의 id 가 다른 결론을 가리키게 된다. 그래서 적재기는 실행마다 관계에 표식을 찍고, 이번 실행이 다시 만들지 않은 관계를 지운다(`reclaim_stale_edges`). JSON-LD 에 없는 Conclusion · Table 노드도 지운다.
- **결론이 다루는 TDoc(ABOUT_TDOC)** 은 결론 표지 줄(`Conclusion:`)에서 앞쪽으로 가장 가까운 TDoc 머리 줄, 곧 `R5-NNNNNN` 으로 시작하는 문단의 번호로 만든다. RAN5 회의록은 TDoc 마다 머리 줄 → Type/Source → Abstract/Discussion → `Conclusion:` → `Decision:` 차례로 적으므로, 이 머리 줄이 그 결론이 다루는 TDoc 이다. 앞쪽으로 가다 제목 꼴 문단(안건 머리)이나 앞 TDoc 의 `Decision:` 칸을 먼저 만나면 항목 밖이라 만들지 않는다(`decision_extractor.py` 의 `_subject_tdoc`). 결론 하나에 많아야 하나다. Phase-1 KG 에 있는 TDoc 만 잇는다(Spec Step 7 §4.1).
- **결론 → TDoc 참조(REFERENCES)** 는 결론 본문 안의 TDoc 번호(`R5-NNNNNN`)에서 만든다. Phase-1 KG 에 있는 TDoc 만 잇는다(Spec §4.1). 결론 본문(`Not pursued.` · `the proposals are endorsed.` 등)에는 TDoc 번호가 거의 없어서, 결론과 TDoc 을 잇는 CQ 는 두 관계를 함께 따라간다(`[:ABOUT_TDOC|REFERENCES]`, `step3_validation.md` 의 「주의」).
- **hasConsensus** 는 본문에 합의하지 못했다는 표현(`no consensus`, `did not reach consensus`, `lack of consensus` 등)이 있으면 false 다. 본문에 `FFS` · `TBD` 가 있으면 `hasFFS` · `hasTBD` 가 true 다.
- **논의 글(discussionText)**: 문단이 TDoc 번호로 시작하면 그 TDoc 의 논의가 시작된 것으로 보고, 다음 제목 · 다음 TDoc 줄 · 결정 표시가 나올 때까지 모은다. Type · Source · For 줄은 빼고 50자를 넘는 글만 남긴다. 같은 TDoc 이 여러 회의에 나오면 가장 긴 글을 남긴다. 새 노드를 만들지 않고 Phase-1 Tdoc 노드의 속성으로 넣는다.
- **표**: 부록 시작(`annex.block_annex_start`) 뒤의 표는 보지 않는다. 표 바로 앞 세 문단 안에 `Table N` 캡션이 있으면 그대로 뽑는다. 캡션이 없으면 아래 조건을 모두 만족할 때만 기술 표로 남긴다(`table_extractor.py`).
  - 행 4개 이상, 열 2개 이상, 칸 5개 이상
  - 숫자가 들어 있음
  - TDoc 번호 수가 행 수의 절반 미만
  - 일정 · 안건 낱말(요일, SWG, Chairman 등)이 3번 미만
  - 첫 칸이 모두 Tdoc 머리 칸 이름(`Agenda Item:` · `Source:` · `Title:` · `Document for:`)인 표가 아님(`_is_tdoc_header`)
- **그림**: RAN1 · RAN2 · RAN4 와 같은 규칙(캡션 경로 + 공용 `docx_figures.report_units` 의 캡션 없는 그림 단위, 크기 하한 없음, 표지 구간과 부록 제외)으로 뽑는다. 모든 RAN WG 에서 그림 · 표 · 수식을 남기고 추적해야 하기 때문이다. 차트 추출기가 없으므로 차트 단위는 그림으로 남기고, 수식은 없어 클래스를 두지 않는다. 근거와 규칙 전문은 Spec Step 4 §4.3 의 주의와 [step1_parsing.md](step1_parsing.md) 의 그림 주의에 있다(`figure_extractor.py`).

  표 내용은 HTML 파일로 따로 저장하고, 그래프에는 id · 캡션 · 표 번호 · 파일 경로만 둔다.
- **안건 연결(RESOLUTION_BELONGS_TO)**: 같은 회의에서 안건 번호가 같은 AgendaItem 을 먼저 찾는다. 없으면 그 아래 안건(`6.5` 에 대해 `6.5.1`), 그다음 위 안건(`6.5.1` 에 대해 `6.5`) 순으로 찾고, 그래도 없으면 AgendaItem 을 새로 만들어 잇는다. 어느 방식으로 이었는지는 관계의 `matchType` 에 남는다.

## 주요 수치

아래는 기존 파싱·적재 실행 당시의 측정 기록이다. 입력·파싱 산출물·KG가 같은 실행에 대응하는지 확인할 때 참조한다. 파싱 결과 경로는 `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/`, `parsed_reports/RAN5/_summary_report.json`이다.

| 항목 | 값 |
|------|-----|
| Final Report | 37건. 파싱 오류 0건, 37건 모두 안건 번호를 확인했다 |
| Conclusion | 87건. 회의 27개에서 나왔고, 많은 회의는 #81 9건 · #78 8건 · #80 6건이다 |
| 결론의 안건 연결 | 87건 모두 같은 회의 · 같은 번호의 AgendaItem 이 Phase-1 KG 에 있다 |
| 결론이 다루는 TDoc | 87건. 결론 87개가 모두 TDoc 하나씩을 가리키고, 가리킨 TDoc 은 86개다(R5-200241 에 결론 2개) |
| 결론 → TDoc 참조 | 4건. 결론 4개가 TDoc 하나씩을 가리킨다. 이 가운데 2건(`CON-78-5.4.1.2.1-001` → R5-181652 · `CON-79-6.3.15.19-001` → R5-183243)은 그 결론이 다루는 TDoc 과 같다 |
| hasConsensus = false | 1건 (`hasFFS` 1건, `hasTBD` 0건) |
| Table | 0건. 앞 결과의 52건은 모두 부록의 참석자 명단 · WI 목록 · 회의 일정표였고, 부록 뒤 표를 보지 않게 되어 빠졌다. RAN5#111 의 첫 표(회의록 머리 칸)는 Tdoc 머리 칸 판정으로 빠진다 |
| Figure | 0. 표지 뒤 그림 단위가 모두 부록 시작 블록부터 뒤에 있어 남는 그림이 없다(Spec 부록 A [P2-V07]). 그래서 `HAS_FIGURE` 도 0건이다 |
| discussionText | TDoc 11,726개 (회의별로는 11,729개, 같은 TDoc 을 합친 뒤 11,726개). 글 길이 51 ~ 11,462자. 모으기는 `Decision:` 칸에서 끝나며, `Decision:` 줄이 든 논의 글은 0개다 |
| CQ Cypher 검증 | 16/16 PASS (`cq_cypher_results.json`). 위 결과를 다시 적재한 Neo4j 에서 낸 결과다 |

참고:

- 위 결과를 다시 적재한 RAN5 Neo4j(7691)는 Conclusion 87 · MADE_AT 87 · RESOLUTION_BELONGS_TO 87(모두 정확 일치) · ABOUT_TDOC 87 · REFERENCES 4 · Table 0 · discussionText 11,720 이다. 적재기는 이번 결과에 없는 TDoc 의 논의 글을 지운다(앞 파싱의 글 34,227건이 지워졌다, `step2_neo4j.md` 의 「주의」). 지금 결과를 다시 적재했을 때 제거한 옛 간선 · 지운 고아 AgendaItem · 지운 논의 글은 모두 0건이다.
- 앞 파싱 결과는 결론 91 · 참조 360 · 논의 글 45,994(TDoc 45,990)였다. 지금 파서는 결론 본문을 결정 표시(`Decision:` 등)에서 끊는다. 앞 파싱의 결론 본문에는 뒤따르는 TDoc 항목과 `Decision:` 줄까지 이어 붙어 있었고, 참조는 본문 속 TDoc 번호로 만들기 때문에 함께 줄었다. 결론 id 는 앞 파싱에만 있는 것이 7개, 지금 파싱에만 있는 것이 3개다.
- Spec 부록 A 의 값도 지금 결과에서 다시 잰 값이다(Conclusion 87 · Table 0 · REFERENCES 4 · ABOUT_TDOC 87 · discussionText 11,720).

## 검증 조건과 입력 대응

| 항목 | 내용 |
|------|------|
| CQ2-3의 최소 행 수는 0 | comeback 결정을 찾는 CQ로, 당시 결론 본문과 TDoc 글의 관측에 따라 0행을 허용한다(데이터셋의 `note`). 행 수 조건은 0행부터 충족하며, 조회 오류와 공통 가드는 별도로 판정한다 |
| 당시 논의 글 6건은 Phase-1 TDoc과 매칭되지 않았다 | 해당 적재 기록에서 Phase-1 KG에 없는 TDoc 6개를 `MATCH`로 찾지 못했다. 재실행 때는 같은 입력과 Phase-1 적재 범위로 대조한다 |

## Neo4j 관계

| 관계 · 속성 | 방향 | 만드는 방법 |
|------|------|------|
| `MADE_AT` | Conclusion → Meeting | 회의 번호(`canonicalMeetingNumber`, `-e` 를 뗀 값)로 찾는다. 회의 노드를 새로 만들지 않는다 |
| `RESOLUTION_BELONGS_TO` | Conclusion → AgendaItem | 같은 번호 → 아래 안건 → 위 안건 → 새로 만듦 |
| `ABOUT_TDOC` | Conclusion → Tdoc | 결론 표지 줄 앞쪽으로 가장 가까운 TDoc 머리 줄의 번호(결론이 다루는 TDoc) |
| `REFERENCES` | Conclusion → Tdoc | 결론 본문 속 TDoc 번호 |
| `CONTAINED_IN` | Table · Figure → Meeting | 표나 그림이 나온 회의 |
| `HAS_TABLE` | Conclusion → Table | 결론 본문이 차지한 블록 범위 안에 놓인 같은 회의의 표. 결론 글의 `Table N` 번호로는 잇지 않는다(`step1_parsing.md` 의 「주의」) |
| `HAS_FIGURE` | Conclusion → Figure | 결론 본문이 차지한 블록 범위 안에 놓인 같은 회의의 그림. `HAS_TABLE` 과 같은 위치 규칙이다 |
| `discussionText` | Tdoc 속성 | 위 「논의 글」 규칙 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN5/phase-2/
├── README.md                                    # 이 문서
├── step1_parsing.md                             # Step-1 상세
├── step2_neo4j.md                               # Step-2 상세
├── step3_validation.md                          # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec

scripts/tsg/RAN/formal/RAN5/phase-2/
├── report-parser/
│   ├── 01_parse_all.py                          # 실행 진입점. 파싱 → JSON-LD 생성
│   ├── models.py                                # 파싱 결과 자료형
│   ├── report_parser.py                         # 문서 하나를 안건 구획으로 나눈다
│   ├── toc_parser.py                            # 목차에서 안건 번호 · 제목을 읽는다
│   ├── agenda_matcher.py                        # 제목을 안건 번호에 맞춘다(제목 속 번호 → 같은 제목 → 앞부분 → 비슷한 글자)
│   ├── annex.py                                 # 부록 시작 블록 판정 (표 · 결정 · 그림이 같이 쓴다)
│   ├── decision_extractor.py                    # Conclusion · 논의 글을 뽑는다
│   ├── table_extractor.py                       # 표를 골라 HTML 로 저장한다
│   └── figure_extractor.py                      # 그림을 뽑아 파일로 저장한다 (캡션 경로 + 캡션 없는 그림 단위)
├── neo4j/
│   └── 01_load_decisions.py                     # Neo4j 적재
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_reports/RAN5/      # 회의별 파싱 결과 37개 + _summary_report.json
ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/   # JSON-LD 4개 (결론 · 논의 글 · 표 · 그림)
ontology/output/tsg/RAN/formal/tables/RAN5/              # 표 HTML (지금 0개, 회의별 폴더)
ontology/output/tsg/RAN/formal/figures/RAN5/             # 그림 파일 (RAN5_{회의}/FIG-{회의}-{SEQ}.*)
logs/tsg/RAN/formal/RAN5/phase-2/cq_test_dataset.json     # CQ 데이터셋 (16개)
logs/tsg/RAN/formal/RAN5/phase-2/cq_cypher_results.json   # CQ Cypher 검증 결과
```

## 실행

```bash
# Step-1: 파싱 → JSON-LD (--meetings 로 회의를 고르면 그 회의만 다시 파싱하고, JSON-LD 는 늘 전체로 다시 만든다)
python3 scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/01_parse_all.py

# Step-2: Neo4j 적재 (RAN5 Neo4j 7691)
python3 scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py

# Step-3: CQ 검증
python3 scripts/tsg/RAN/formal/RAN5/phase-2/validation/01_validate_cq_cypher.py
```

## 관련 문서

- [Step-1: Report Parsing & JSON-LD Generation](step1_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Step-3: CQ Validation](step3_validation.md)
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
