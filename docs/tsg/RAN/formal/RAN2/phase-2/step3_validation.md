# Step-3: CQ Validation

## 개요

25개 Competency Question(CQ)의 Cypher를 Neo4j에 직접 실행해 데이터 정합성과 관계 연결을 검증한다.

과거 Text2Cypher 경로는 외부 LLM API를 사용했으며 실행기와 산출물이 남아 있지 않다. 변경 이력의 당시 점수는 검증 근거로 인용하지 않는다. 현재 모델 사용 범위는 AGENTS.md §1.2를 따른다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 3-1 | Cypher 직접 검증 (25개) | ✅ 완료 (25/25 PASS) |

## 기술 스택

| 구성 요소 | 선택 |
|-----------|------|
| Direct Cypher | Neo4j Python Driver |

## 검증 결과

### Cypher 직접 검증

| 지표 | 결과 |
|------|------|
| 성공 (PASS) | 25개 (100%) |
| 데이터 없음 (NO_DATA) | 0개 |
| 실패 (FAIL) | 0개 |
| **쿼리 성공률** | **100% (25/25)** |

> 이전 판의 "24 PASS + 1 NO_DATA(CQ1-4)" 표기는 데이터셋의 `meetingNumber` 포맷 버그가
> 남아 있던 상태다. 현재 실측은 25 PASS 이며, 정본은
> `logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json` 의 metadata 다.

## CQ 카테고리별 결과

| 카테고리 | 쿼리 수 | Cypher PASS | 설명 |
|----------|---------|-------------|------|
| CQ1_Resolution조회 | 10 | 10/10 | 회의별/Agenda별/Release별/유형별 Resolution 조회 |
| CQ2_Tdoc-Resolution추적 | 6 | 6/6 | Tdoc↔Resolution 관계 추적, FFS/Comeback 검색 |
| CQ3_회사기여도 | 5 | 5/5 | 회사별 기여 집계, Spec별 contributor 순위 |
| CQ6_트렌드비교 | 4 | 4/4 | 시계열 Resolution 추이, 유형별/Release별 추이 |
| **총계** | **25** | **25/25** | `cq_cypher_results.json` 실측 |

### RAN2 CQ 구성 (25개)

| 카테고리 | RAN2 CQ 수 | 비고 |
|------|-------------|------|
| CQ1_Resolution조회 | 10 | 유형별 통계 포함 |
| CQ2_Tdoc-Resolution추적 | 6 | FFS 포함 검색 |
| CQ3_회사기여도 | 5 | 회사 랭킹 포함 |
| CQ6_트렌드비교 | 4 | 시계열 추이 |

### 미정의 카테고리

| 카테고리 | 제외 이유 |
|----------|----------|
| CQ4_역할 | Moderator/Chair 데이터 0건 (58개 Report 전수 스캔: 1건만) |
| CQ5_후속조치 | Annex 미파싱 (Action Item, CR/LS 목록은 Annex에 위치) |

## CQ 데이터셋 설계

### 대상 페르소나

| 페르소나 | 핵심 니즈 |
|----------|----------|
| 전략/기획팀 | 회의 결과 파악, 기술 트렌드 분석, 경쟁사 동향 |
| IP/특허팀 | 기고의 표준 반영 여부, 기여 증거 확보 |

### 질문 카테고리 (4종, 25개)

| 카테고리 | 수 | 주요 검증 포인트 |
|----------|-----|-----------------|
| CQ1_Resolution조회 | 10 | 회의별/Agenda별/Release별 Resolution 조회, 타입별 필터링, 유형별 통계 |
| CQ2_Tdoc-Resolution추적 | 6 | Tdoc↔Resolution 관계 추적, Comeback 검색, FFS 포함 검색 |
| CQ3_회사기여도 | 5 | 회사별 기여 집계, Spec별 contributor 순위, 전체 회사 랭킹 |
| CQ6_트렌드비교 | 4 | Rel-18 Resolution 추이, 회사 기여율 변화, Agreement/Conclusion 추이 |

### 질문 예시

| CQ ID | 질문 |
|-------|------|
| CQ1-1 | RAN2#117 회의에서 합의된 Agreement 목록은? |
| CQ1-9 | Resolution 유형별(Agreement/Conclusion/WA) 총 통계는? |
| CQ2-5 | 특정 Tdoc(R2-2600228)이 어떤 Resolution으로 이어졌나? |
| CQ2-6 | FFS(Further For Study) 포함 Agreement 목록은? |
| CQ3-5 | Resolution 참조 Tdoc 기준 회사별 기여 순위 Top 10은? |
| CQ6-3 | 회의별 Agreement 수 추이는? |
| CQ6-4 | 회의별 Conclusion 수 추이는? |

> 주의: CQ2-4 와 CQ2-5 는 결정 본문이 끝나는 자리를 고친 뒤 0행이 되어 예시를 바꿨다. 두 CQ 는 결정 본문 뒤에 다음 TDoc 항목이 붙어 있던 앞 파싱에서만 행이 나왔다.
> - CQ2-5는 결정 본문 밖의 수신 문서 목록에서 선택했던 예시를, Agreement 본문이 직접 참조하는 기고문 예시로 바꿨다. 검증할 때는 해당 번호가 실제 결정 본문의 참조인지 원문과 대조한다.
> - CQ2-4 는 RAN2#132 로 회의를 묶어 두었는데, 이 회의의 Agreement 53개가 참조하는 TDoc 5개는 모두 discussion 문서라 `MODIFIES` 가 없다. 회의 조건을 빼고 최신 회의부터 결정 · 참조 TDoc · 고친 Spec 을 보여 주도록 바꿨다(CQ2 정렬 규칙 「Meeting 번호 DESC, Sequence ASC」).
> - 바꾼 정의는 CQ 데이터셋 `logs/tsg/RAN/formal/RAN2/phase-2/cq_test_dataset.json` 에 있다.

## 핵심 설계 결정

### 검증 범위

Direct Cypher는 CQ 데이터셋에 미리 작성된 질의를 실행해 적재 결과와 관계를 확인하며, 전체 CQ 통과를 요구한다. 자연어 답변의 품질은 실제 원문·조회 기록·생성된 답변을 함께 검토해 별도로 평가한다.

### 정렬 기준 (Spec CQ 결과 규칙)

| CQ 그룹 | Primary Sort | Secondary Sort |
|----------|-------------|---------------|
| CQ1_Resolution조회 | Meeting 번호 DESC (최신 먼저) | Agenda ASC, Sequence ASC |
| CQ2_Tdoc-Resolution추적 | Meeting 번호 DESC | Sequence ASC |
| CQ3_회사기여도 | Count DESC (많은 순) | Company 이름 ASC |
| CQ6_트렌드비교 | Meeting 번호 DESC (최신 먼저) | Meeting 이름 DESC |

> 주의: CQ6 의 추이 질문도 최신 회의부터 보인다. 「추이 · 시계열」 이라는 말만으로는 오래된 순(ASC)을 쓰지 않고, 질문에 「처음부터 · 초기 · 오래된 순 · 역사」 가 있을 때만 쓴다(`docs/capability/answer/standards/query_standards.md` §1.3). 같은 회의 번호의 정규 회의와 bis 회의는 회의 이름 DESC 로 bis 를 앞에 둔다.
>
> 주의: CQ6-2 의 기여율은 `shareOfLinked = companyCount / linked` 다. `linked` 는 그 회의의 Resolution 가운데 `REFERENCES` 로 Tdoc 이 하나라도 이어진 것의 수이고, `companyCount` 는 그중 Huawei Tdoc 이 이어진 것의 수(`count(DISTINCT r2)`)다. 전체 Resolution 수(`total`)로 나누면 회사 몫이 아니라 Tdoc 연결 비율이 섞인다. RAN2 전체 Resolution 5,371개 가운데 Tdoc 이 이어진 것은 507개뿐이다. 예를 들어 RAN2#131bis 는 total 73 · linked 11 · Huawei 3 이라 27.3% 다. `total` 은 참고로 함께 돌려준다.
>
> 주의: CQ2-1 은 `{tdocNumber: 'R2-2508373'}` 로 일치시킨다. 예전 쿼리의 `'R2-2508373' IN t.tdocNumber` 는 목록이 아닌 문자열에 `IN` 을 건 것이라 Neo4j 가 형 불일치(expected List)로 거절한다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| Agenda UNKNOWN | 일부 Resolution의 Agenda가 파싱 안 됨 (통계에서 필터링) |
| Conclusion 소수 | Conclusion 23건. 19건은 `Conclusion` 으로 시작하는 본문 표지 줄에서, 4건은 RAN2#109bis-e 의 회사 의견 표(RIL 검토 표) 칸에서 읽었다. 11건이 #109bis-e 한 회의에 몰려 있어 미팅별 트렌드 분석에는 한계가 있다. Spec P2-V02 참조 |
| WorkingAssumption hasFFS | 현행 JSON-LD 생성기는 Agreement에만 FFS/TBD 값을 내보낸다. WorkingAssumption에는 해당 속성을 내보내지 않으며 적재기가 기본값 false를 쓴다. 이 값으로 WA 원문의 FFS 유무를 판단하지 않는다 |

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN2/phase-2/cq_test_dataset.json` | 테스트 데이터셋 (25개 CQ) |
| `logs/tsg/RAN/formal/RAN2/phase-2/cq_cypher_results.json` | Cypher 직접 검증 결과 |

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-31 | CQ 데이터셋 설계 (4개 카테고리, 18개 CQ) |
| 2026-03-31 | Cypher 직접 검증 18/18 PASS (100%) |
| 2026-03-31 | Text2Cypher 검증 8/18 PASS (멀티홉 한계) |
| 2026-03-30 | CQ 보강 18→25개 (7개 추가: 유형별 통계, FFS, 회사 랭킹, 시계열 추이) |
| 2026-03-30 | Cypher 직접 검증 25/25 PASS (100%) |
