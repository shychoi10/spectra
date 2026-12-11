# RAN4 Phase-2: Resolution Ontology

## 개요

RAN4 회의 보고서(Final Report)에서 결정 사항(Resolution: Agreement · Conclusion · Working Assumption)과 표(Table) · 그림(Figure) · 차트(Chart)를 뽑아 Phase-1 Knowledge Graph 에 더한다. 결정 본문에 수식이 있으면 LaTeX 로 바꾼 본문을 따로 둔다.

## 목표

- **사용자**: 전략·기획, IP·특허 담당
- **핵심 기능**: 회의 결과 분석, 기술 채택 추적, 회사별 기여도 파악
- **검증 질문(CQ)**: 18개. 설계 CQ 묶음 가운데 CQ1(Resolution 조회) 8개 · CQ2(Tdoc ↔ Resolution 추적) 4개 · CQ3(회사별 기여도) 4개 · CQ6(트렌드 비교) 2개를 쓴다. 사회자 기록을 다루는 CQ4(역할 분석)와 CQ6-3(사회자 추이)은 사회자 클래스를 두지 않아 뺐고, CQ5(후속 조치)는 Spec 에서 뺐다.

## 입력 데이터

| 입력 | 경로 | 수 |
|------|------|-----|
| 회의 보고서 (Word) | `ontology/input/tsg/RAN/formal/meetings/RAN4/Final_Report/` | 61개 (#78 ~ #119). 61개를 모두 파싱한다(#99-e 를 건너뛰지 않는 까닭은 [step1_parsing.md](step1_parsing.md) 「RAN4-99-e 를 건너뛰지 않는다」) |

- **bis 표기**: 파일 이름에 대문자 `Bis` 8개(#78 ~ #92 의 짝수 회의)와 소문자 `bis` 11개(#94bis-e ~ #118bis)가 섞여 있어 모두 소문자 `bis` 로 맞춘다. Phase-1 의 회의 번호와 같은 꼴이다.
- **다음 회의 번호가 찍힌 표지**: #99-e · #100-e · #101-e 세 파일은 다음 회의에 승인받으려고 올린 회의록 TDoc(R4-2111700 · R4-2116999 · R4-2200001)이라 표지 머리글은 다음 회의를 가리키지만, 본문은 파일 이름의 회의를 기록한다(「DRAFT Meeting Report for TSG RAN WG4 meeting: 99-e」 등). 세 파일 모두 파싱하고, 결정은 차례로 46 · 168 · 174개다. 예전에는 이 자리에 다음 회의의 부록 문서(Annex A 기고 목록)가 놓여 #99-e 를 「빈 파일」로 건너뛰었으나, 회의록 승격 판정이 부록 문서를 후보에서 빼면서 회의록으로 바뀌었다(`01_parse_all.py` 의 `get_all_reports` 주석).

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | Spec 작성 → 파서 구현(11개 모듈) → 보고서 파싱과 JSON-LD 생성 | [step1_parsing.md](step1_parsing.md) |
| Step-2 | Phase-1 Neo4j DB 에 Resolution · Table · Figure · Chart 를 더해 적재 | [step2_neo4j.md](step2_neo4j.md) |
| Step-3 | CQ 18개를 Cypher 로 직접 검증 | [step3_validation.md](step3_validation.md) |

## RAN4 에서 정한 설계

- **사회자 기록(Summary) · SessionNotes 클래스를 두지 않는다**: 안건 제목 옆에 `(회사 - moderator)` 를 적는 줄은 RAN4 보고서에 하나도 없다. RAN4 의 사회자 기록은 다른 꼴로 남는다. #94-e 이후 보고서에는 사회자가 낸 `Email discussion summary for [...]` · `Topic summary for [...]` 문서가 출처 `Moderator (회사)` 로 실리고, #104-e 이후 24개 보고서에는 안건마다 `Moderator summary and conclusions (for Agenda N)` 절이 있다. 이 요약 문서들은 Phase-1 그래프에 일반 TDoc 으로 들어가 제출 회사와 이어진다(제목이 `Email discussion summary` · `Topic summary` 로 시작하는 TDoc 4,223개, 이 가운데 제출 회사가 없는 것 127개). Phase-2 는 이를 사회자 클래스로 따로 묶지 않는다.
- **그림 · 차트 · 수식을 다룬다**: 그림은 `Figure X:` 캡션이 붙은 이미지와, 캡션이 없어도 본문에 있는 그림 단위(`docx_figures.report_units` 가 고르는 DrawingML · VML · 수식이 아닌 OLE 개체)를 크기와 상관없이 함께 잡는다. 표지(`cover_end` 앞)와 부록 시작 블록부터 뒤는 뺀다. 차트는 Word 에 그려 넣은 차트 객체(`c:chart`)를 잡는다. 수식(OMML)은 pandoc 으로 LaTeX 로 바꿔 `contentWithEquations` 에 두고, `content` 에는 수식 자리에 `[EQUATION]` 표시만 남긴다.
- **라운드 번호(`roundNumber`)를 두지 않는다.**
- **TDoc 참조는 `R4-` 뒤 7자리** 패턴으로 찾는다.
- **목차 스타일**: 목차는 `toc 1` ~ `toc 7` 과 대문자 `TOC 1` ~ `TOC 3` 스타일에서 읽는다. 목차 밖 본문에서 이 스타일로 적힌 줄은 글 머리에 의제 번호가 있으면 Heading N 과 같은 수준의 절을 연다. 목차 필드 · 목차 블록 안의 줄과 끝에 쪽 번호가 붙은 줄은 절을 열지 않는다(Spec §4.7). 스타일은 id 가 아니라 이름으로 가린다. 보고서 16개는 이름이 `toc N` 인 스타일의 id 가 `Contents1` ~ `Contents6` 이나 숫자이고, 목차 항목의 수준은 이름의 N 이다. `R4_Topic` · `FP` · `TH` 스타일 문단은 안건 제목이 아니라 본문으로 읽는다(`toc_parser.py` · `report_parser.py`).
- **안건 연결**: 결정이 속한 안건 번호가 Phase-1 안건과 정확히 맞지 않으면 같은 회의의 하위 안건, 그다음 상위 안건으로 찾는다.

## 주요 수치

아래 표는 기존 검토에서 JSON-LD 출력(`ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/`)과 RAN4 Neo4j(7690)를 대조한 스냅샷이다. 두 값이 다른 곳은 표에 까닭을 적었다. 이번 문서 정리에서는 서비스를 다시 조회하지 않았다.

| 항목 | 디스크 JSON-LD | Neo4j |
|------|-----|-----|
| Agreement | 4,361 | 4,361 |
| Conclusion | 98 (`hasConsensus` 참 86 · 거짓 12) | 98 (참 86 · 거짓 12) |
| WorkingAssumption | 4 | 4 |
| Resolution 합계 | 4,463 (49개 회의) | 4,463 (49개 회의) |
| Table | 1,487 (캡션 없는 것 856) | 1,487 |
| Figure | 403 (35개 회의, 캡션 있는 것 6) | 403 |
| Chart | 16 (14개 회의, 제목 13 · 제목 없이 `Chart N` 차례 이름 3) | 16 |
| Resolution 이 참조하는 TDoc (`references` · `REFERENCES`) | 140쌍 (결정 108개 · TDoc 136개) | 139개 (결정 107개 · TDoc 135개). Phase-1 TDoc 에 없는 R4-1801202 하나는 관계를 만들지 못한다 |
| 수식이 들어간 결정 (`contentWithEquations`) | 33 | 33 |
| 표 칸 안 수식 (Table `equations`) | 60식 (표 15개, 8개 회의) | 60식 (표 15개, `Table.equations`) |
| FFS · TBD 표시가 있는 결정 | `hasFFS` 587 · `hasTBD` 45 | 587 · 45 |
| 안건 연결 | 안건 번호가 빈 결정 없음 | 4,463개 모두 연결 (정확히 맞음 4,249 · 하위 안건 172 · 상위 안건 42 · 새로 만든 안건 0) |
| 보고서 안 수식 태그 | 618개 (`m:oMath` 540 · `m:oMathPara` 78), 25개 보고서 | — |
| CQ Cypher 검증 | — | 18/18 PASS (`logs/tsg/RAN/formal/RAN4/phase-2/cq_cypher_results.json`) |

디스크에서 결정이 많은 회의는 #108bis 309 · #107 307 · #97-e 233 · #102-e 231 · #104-e 193 이다.

파서는 결정 문단이 끝나는 곳에서 본문을 끊는다(결정 표지와 본문 끝은 `scripts/tsg/RAN/formal/common/decision_marks.py` 가 정한다). 결정 뒤에 이어지는 `Decision:` 줄과 다음 TDoc 목록은 본문에 넣지 않는다. 참조는 본문에서 `R4-` 번호를 찾아 만들므로, 본문에 TDoc 번호를 적은 결정만 참조를 가진다. RAN4 결정은 대부분 TDoc 번호 없이 합의 내용만 적어서 참조가 있는 결정은 4,463개 가운데 108개이고, 한 결정이 참조하는 TDoc 은 많아야 4개다(1개 86 · 2개 12 · 3개 7 · 4개 2, Neo4j).

수식 태그 수는 보고서 압축을 풀어 `word/document.xml` 에서 센 값이다.

```bash
python3 -c "
import zipfile, glob, re
n = 0
for f in glob.glob('ontology/input/tsg/RAN/formal/meetings/RAN4/Final_Report/*.docx'):
    x = zipfile.ZipFile(f).read('word/document.xml').decode('utf-8', 'ignore')
    n += len(re.findall(r'<m:oMath[ >]', x)) + len(re.findall(r'<m:oMathPara[ >]', x))
print(n)"
```

참고:

- Spec 부록 A 는 위 표와 같은 지금 값(보고서 61개)으로 맞췄다. 보고서 55개로 처음 파싱했을 때는 Agreement 1,905 · Conclusion 77 · Working Assumption 3 · Table 1,388 · Resolution 합계 1,985 · `REFERENCES` 8,111 이었다. 예전 수식 태그 580은 #96 까지 19개 회의에서 센 값이고, 지금 보고서에서는 25개 보고서에서 618개다.
- CQ 결과 파일은 지금 JSON-LD 를 적재한 Neo4j 에서 낸 것이다. 18개 CQ 가운데 12개는 결과가 1행만 나와도 PASS 다. 결정 본문을 결정 문단에서 끊은 뒤 CQ2-2 와 CQ6-2 의 기준을 바꿨다(까닭은 [step3_validation.md](step3_validation.md)).
- 지금은 결정 4,463개가 모두 Phase-1 안건에 이어지고(정확히 맞음 4,249 · 하위 안건 172 · 상위 안건 42), 적재기가 안건 노드를 새로 만들어 이은 결정(`backfill_agenda_items_and_rematch`, 관계의 `matchType` 은 `backfill`)은 0개다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| 결정이 나오지 않는 회의 | 61개 보고서 가운데 12개(#106 · #108 · #110 · #113 · #114 · #114bis · #115 · #116bis · #117 · #118 · #118bis · #119)에서 Resolution 이 하나도 나오지 않는다. 이 12개는 결정을 TDoc 마다 `Decision:` 줄로만 적고, 파서가 읽는 `Agreement` · `Conclusion` · `Working assumption` 으로 시작하는 결정 문단이 없다(#114 에는 1개 있지만 결정으로 뽑히지 않는다). 파서는 `Decision:` 줄을 결정으로 읽지 않는다 |
| 결정이 적은 회의 | 디스크 기준 #116 1 · #112bis 2 · #98bis-e 5 · #94-e 6 |
| 부록 표 | Spec 은 부록을 Phase-2 대상에서 뺀다. 파서는 부록 시작(글이 `Annex X` 로 시작하고 Heading 스타일이거나 문단에 개요 수준이 걸린 첫 문단) 뒤의 표 · 그림 · 차트를 읽지 않는다(`annex.py`). 지금 JSON-LD 와 Neo4j 의 Table 은 모두 1,487개다 |
| 차트의 내용 | 차트 16개 가운데 12개는 #108bis ~ #116 회의의 「Figure 1: Breakdown of contributions type areas」(회의 전 기고 분야별 분포)이고, #108 하나는 CR 분포, #109 · #110 의 「Chart 2」 둘은 Release 별 CR 수다. 기술 내용을 담은 차트는 #102-e 의 CHT-102-e-001(PC3 의 「1CC fallback MPR Vs Allocation Size」) 하나다 |
| 수식 변환 | pandoc 이 없으면 `equation_converter.py` 가 예외를 내고, 전체 실행기(`01_parse_all.py`)는 해당 보고서를 `status: error` 로 기록한다 |

## Neo4j 관계

| 관계 | 방향 | 뜻 |
|------|------|------|
| `MADE_AT` | Resolution → Meeting | 결정이 나온 회의 |
| `RESOLUTION_BELONGS_TO` | Resolution → AgendaItem | 속한 안건. 정확히 맞지 않으면 같은 회의의 하위 · 상위 안건으로 찾는다 |
| `REFERENCES` | Resolution → Tdoc | 결정이 참조한 TDoc |
| `HAS_TABLE` | Resolution → Table | 결정 본문이 차지한 블록 범위 안에 놓인 같은 회의의 표. 결정 글의 `Table N` · `Figure N` 번호로는 잇지 않는다(`step1_parsing.md` 의 「주의」) |
| `HAS_FIGURE` | Resolution → Figure | 표와 같은 규칙으로 잇는 그림 (관계 73개, 그림 63개, 결정 24개) |
| `HAS_CHART` | Resolution → Chart | 표와 같은 규칙으로 잇는 차트 (결정 본문 범위 안에 차트가 없어 0개) |
| `CONTAINED_IN` | Table · Figure · Chart → Meeting | 표 · 그림 · 차트가 실린 회의 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN4/phase-2/
├── README.md                                    # 이 문서
├── step1_parsing.md                             # Step-1 상세
├── step2_neo4j.md                               # Step-2 상세
├── step3_validation.md                          # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(Final_report).md     # Spec (1,401줄)

scripts/tsg/RAN/formal/RAN4/phase-2/
├── report-parser/                               # 파서 (11개 모듈)
│   ├── 01_parse_all.py
│   ├── models.py
│   ├── report_parser.py
│   ├── toc_parser.py
│   ├── agenda_matcher.py
│   ├── annex.py                                 # 부록 시작 블록 찾기
│   ├── decision_extractor.py
│   ├── table_extractor.py
│   ├── figure_extractor.py                      # 그림 추출
│   ├── chart_extractor.py                       # 차트 추출
│   └── equation_converter.py                    # 수식 → LaTeX (pandoc)
├── neo4j/                                       # Neo4j 적재
│   └── 01_load_decisions.py
└── validation/
    └── 01_validate_cq_cypher.py                 # CQ Cypher 검증

scripts/tsg/RAN/formal/common/decision_marks.py  # 결정 문단 판별 규칙 (WG 공용)

ontology/output/tsg/RAN/formal/parsed_reports/RAN4/          # 회의별 파싱 결과 61개 + _summary_report.json
ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/       # JSON-LD 6개
ontology/output/tsg/RAN/formal/tables/RAN4/                  # 표 HTML
ontology/output/tsg/RAN/formal/figures/RAN4/                 # 그림 파일
ontology/output/tsg/RAN/formal/charts/RAN4/                  # 차트 XML
logs/tsg/RAN/formal/RAN4/phase-2/cq_test_dataset.json         # CQ 데이터셋 (18개)
logs/tsg/RAN/formal/RAN4/phase-2/cq_cypher_results.json       # CQ Cypher 검증 결과
```

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-2

# Step-1: 보고서 파싱과 JSON-LD 생성 (--meetings RAN4#119 처럼 회의를 주면 그 회의만)
#         수식 변환에 pandoc 이 필요하다
python3 report-parser/01_parse_all.py

# Step-2: Neo4j 적재 (RAN4 Neo4j 7690 이 떠 있어야 한다)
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
