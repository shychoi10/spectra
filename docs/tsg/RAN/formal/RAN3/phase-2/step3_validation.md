# Step-3: CQ Validation

## 개요

Spec Step 1 §2에 정의한 22개 Competency Question을 Cypher 쿼리로 구현하여 Neo4j RAN3 KG에서 검증.

## 결과 요약

저장된 `cq_cypher_results.json`의 실행 결과다. 현재 DB의 판정은 아래 명령으로 다시 확인한다.

| 지표 | 값 |
|------|-----|
| 총 CQ | 22개 |
| **PASS** | **22** |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |
| **성공률** | **100%** |

## CQ 카테고리별 결과

| 카테고리 | 개수 | 결과 |
|----------|------|------|
| CQ1. Resolution 조회 | 8 | 8 PASS |
| CQ2. Tdoc ↔ Resolution 추적 | 4 | 4 PASS |
| CQ3. 회사별 기여도 | 4 | 4 PASS |
| **CQ4. Moderator 역할** | **3** | **3 PASS** (RAN3 고유) |
| CQ6. 트렌드/비교 | 3 | 3 PASS (CQ6-3 RAN3 고유) |

## 전체 CQ 목록 및 결과

| CQ ID | 질문 | rows | min | 상태 |
|-------|------|------|-----|------|
| CQ1-1 | RAN3#121 회의에서 합의된 Agreement 목록은? | 15 | 10 | ✅ |
| CQ1-2 | RAN3#94 회의에서 도출된 Conclusion 목록은? | 15 | 10 | ✅ |
| CQ1-3 | RAN3#112 회의의 Working Assumption 목록은? | 15 | 1 | ✅ |
| CQ1-4 | Agenda 8.1의 Resolution 목록은? | 15 | 10 | ✅ |
| CQ1-5 | Rel-18 관련 Resolution 목록은? | 15 | 1 | ✅ |
| CQ1-6 | 38.423 Spec을 변경하는 Resolution 목록은? | 13 | 1 | ✅ |
| CQ1-7 | 특정 Work Item의 Resolution 목록은? | 10 | 1 | ✅ |
| CQ1-8 | Resolution이 가장 많은 Agenda Item Top 10은? | 10 | 10 | ✅ |
| CQ2-1 | 특정 Tdoc이 어떤 Resolution으로 이어졌나? (Resolution 이 가장 많이 참조한 Tdoc) | 3 | 1 | ✅ |
| CQ2-2 | 특정 Resolution이 참조한 Tdoc 목록은? (Tdoc 을 가장 많이 참조한 Resolution) | 7 | 1 | ✅ |
| CQ2-3 | content에서 Tdoc 참조 확인 | 5 | 1 | ✅ |
| CQ2-4 | 특정 Tdoc이 어떤 Spec에 반영됐나? | 10 | 1 | ✅ |
| CQ3-1 | ZTE의 Tdoc이 Resolution으로 이어진 비율은? | 1 | 1 | ✅ |
| CQ3-2 | 회사별 Resolution 기여도 Top 10 | 10 | 10 | ✅ |
| CQ3-3 | 38.423 Spec 주요 contributor 순위 | 10 | 1 | ✅ |
| CQ3-4 | ZTE vs Huawei 기여도 비교 | 2 | 2 | ✅ |
| **CQ4-1** | **Agenda 8.1의 Moderator는 누구인가?** | **10** | **1** | **✅** |
| **CQ4-2** | **ZTE가 Moderator를 맡은 Agenda 목록** | **15** | **10** | **✅** |
| **CQ4-3** | **회사별 Moderator 담당 비율 Top 10** | **10** | **10** | **✅** |
| CQ6-1 | Agenda 8.1(New Incoming LSs) Resolution 수 추이 (최신 회의부터) | 23 | 5 | ✅ |
| CQ6-2 | ZTE 기여율 변화 추이 (Tdoc 이 이어진 Resolution 중 ZTE 몫, 최신 회의부터) | 22 | 5 | ✅ |
| **CQ6-3** | **ZTE의 Moderator 담당 추이** (최신 회의부터) | **17** | **3** | **✅** |

## 샘플 CQ 쿼리

### CQ1-1: 특정 회의의 Agreement 목록

```cypher
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {canonicalMeetingNumber: 'RAN3#121'})
OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN a.resolutionId, a.content, ai.agendaNumber
ORDER BY ai.agendaNumber, a.sequence
LIMIT 15
```

### CQ4-1: Agenda 8.1의 Moderator (RAN3 고유)

```cypher
MATCH (s:Summary)-[:BELONGS_TO]->(ai:AgendaItem {agendaNumber: '8.1'})
MATCH (s)-[:MODERATED_BY]->(c:Company)
MATCH (s)-[:PRESENTED_AT]->(m:Meeting)
RETURN c.companyName, m.canonicalMeetingNumber, count(s) AS cnt
ORDER BY cnt DESC, c.companyName ASC
LIMIT 10
```

### CQ6-3: ZTE의 Moderator 담당 추이 (RAN3 고유)

```cypher
MATCH (s:Summary)-[:MODERATED_BY]->(c:Company {companyName: 'ZTE'})
MATCH (s)-[:PRESENTED_AT]->(m:Meeting)
RETURN m.canonicalMeetingNumber AS meeting, m.meetingNumberInt AS mNum, count(s) AS cnt
ORDER BY mNum DESC, meeting DESC
```

## 정렬 규칙 (Spec §2)

| CQ 그룹 | Primary Sort | 구현 속성 |
|---------|--------------|----------|
| CQ1. Resolution 조회 | Meeting 번호 DESC | `meetingNumberInt DESC` |
| CQ2. Tdoc ↔ Resolution | Meeting 번호 DESC | `meetingNumberInt DESC` |
| CQ3. 회사별 기여도 | Count DESC | `count DESC` |
| CQ4. 역할 | Count DESC | `count DESC` |
| CQ6. 트렌드/비교 | Meeting 번호 DESC (최신 먼저) | `meetingNumberInt DESC` |

> 주의: CQ6 의 추이 질문도 최신 회의부터 보인다. 「추이 · 시계열」 이라는 말만으로는 오래된 순(ASC)을 쓰지 않는다(`docs/capability/answer/standards/query_standards.md` §1.3). 같은 회의 번호의 정규 회의와 bis 회의는 회의 이름 DESC 로 가른다.
>
> 주의: 「특정 Tdoc · 특정 Resolution」 을 묻는 CQ2-1 · CQ2-2 는 기준 하나를 데이터에서 정한 뒤 그 하나에 대해 답한다. CQ2-1 은 Resolution 이 가장 많이 참조한 Tdoc(지금 `R3-173338`, Conclusion 3개), CQ2-2 는 Tdoc 을 가장 많이 참조한 Resolution(지금 `AGR-123-9.1.7.1-001`, Tdoc 7개)이고 동률은 번호로 가른다. 예전 쿼리는 「참조 3회 이상인 Tdoc 목록」 · 「Tdoc 5개 이상을 참조한 Resolution 목록」 이라 질문과 다른 것을 셌다.
>
> 주의: CQ3-1 은 분자와 분모를 모두 Tdoc 으로 센다. `resolutionLinkedTdocs` 는 Resolution 이 하나라도 참조한 ZTE Tdoc 수(64)이고, 그 Tdoc 들을 참조한 Resolution 수(39)는 `linkingResolutions` 로 따로 돌려준다. 예전 쿼리는 Resolution 수를 `resolutionLinkedTdocs` 라는 이름으로 돌려주었다.
>
> 주의: CQ6-2 의 기여율은 `shareOfLinked = companyCount / linked` 다. `linked` 는 그 회의에서 Tdoc 이 하나라도 이어진 Resolution 수, `companyCount` 는 그중 ZTE Tdoc 이 이어진 수다. RAN3 전체 Resolution 2,922개 가운데 Tdoc 이 이어진 것은 199개라, 전체 수(`total`)로 나누면 회사 몫보다 연결 비율이 결과를 좌우한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-2/validation/01_validate_cq_cypher.py` | 22개 CQ 실행 |
| `logs/tsg/RAN/formal/RAN3/phase-2/cq_test_dataset.json` | CQ 데이터셋 |
| `logs/tsg/RAN/formal/RAN3/phase-2/cq_cypher_results.json` | 실행 결과 |

## 실행 방법

```bash
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN3/phase-2/validation/01_validate_cq_cypher.py
```

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | 22개 CQ 작성 및 22/22 PASS 검증 완료 |
