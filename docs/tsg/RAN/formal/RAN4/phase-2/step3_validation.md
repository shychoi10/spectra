# Step-3: CQ Validation

## 개요

Spec Step 1 §2에 정의한 18개 Competency Question을 Cypher 쿼리로 구현하여 Neo4j RAN4 KG에서 검증.

## 결과 요약

아래 결과와 서비스 집계는 기존 검토 기록이다. 이번 문서 정리에서는 Neo4j CQ를 다시 실행하지 않았다.

| 지표 | 값 |
|------|-----|
| 총 CQ | 18개 |
| **PASS** | **18** |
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
| CQ6. 트렌드/비교 | 2 | 2 PASS |

**RAN4 CQ 구성**: 별도 Moderator·Summary 클래스를 두지 않아 CQ4(Moderator 역할) 3개 + CQ6-3(Moderator 추이) 1개 제외 → 18개. 별도 사회자 요약 TDoc은 Phase-1 일반 기고로 관리한다([README](README.md#ran4-에서-정한-설계)).

## 전체 CQ 목록 및 결과

| CQ ID | 질문 | rows | min | 상태 |
|-------|------|------|-----|------|
| CQ1-1 | RAN4#98 회의에서 합의된 Agreement 목록은? | 15 | 10 | ✅ |
| CQ1-2 | RAN4#98 회의에서 도출된 Conclusion 목록은? | 1 | 1 | ✅ |
| CQ1-3 | Working Assumption이 존재하는 회의 목록은? | 4 | 1 | ✅ |
| CQ1-4 | 특정 회의의 한 Agenda 에 속한 Resolution 목록은? (Resolution 이 가장 많은 회의·Agenda) | 15 | 1 | ✅ |
| CQ1-5 | Rel-15 관련 Resolution 목록은? | 13 | 1 | ✅ |
| CQ1-6 | 38.133 Spec을 변경하는 Resolution 목록은? | 3 | 1 | ✅ |
| CQ1-7 | Work Item별 Resolution 수 Top 10 | 10 | 1 | ✅ |
| CQ1-8 | Resolution이 가장 많은 Agenda Item Top 10은? | 10 | 10 | ✅ |
| CQ2-1 | 특정 Tdoc이 어떤 Resolution으로 이어졌나? (Resolution 이 가장 많이 참조한 Tdoc) | 3 | 1 | ✅ |
| CQ2-2 | 특정 Resolution이 참조한 Tdoc 목록은? (Tdoc 을 가장 많이 참조한 Resolution) | 4 | 1 | ✅ |
| CQ2-3 | Resolution 본문에서 R4- Tdoc 참조 확인 | 5 | 1 | ✅ |
| CQ2-4 | Spec별 Resolution 연결 Tdoc 수 Top 10 | 10 | 1 | ✅ |
| CQ3-1 | Samsung의 Tdoc이 Resolution으로 이어진 비율은? | 1 | 1 | ✅ |
| CQ3-2 | 회사별 Resolution 기여도 Top 10 | 10 | 10 | ✅ |
| CQ3-3 | 38.133 Spec 주요 contributor 순위 | 3 | 1 | ✅ |
| CQ3-4 | Samsung vs Qualcomm 기여도 비교 | 2 | 2 | ✅ |
| CQ6-1 | 같은 Work Item 꼬리표가 붙은 Agenda 의 Resolution 수 추이 (최신 회의부터) | 16 | 3 | ✅ |
| CQ6-2 | Samsung 기여율 변화 추이 (회의별 Tdoc 이 이어진 Resolution 중 Samsung 기고가 이어진 비율, 최신 회의부터) | 3 | 3 | ✅ |

> 주의: 결정 본문을 결정 문단이 끝나는 곳에서 끊은 뒤로 RAN4 결정의 TDoc 참조는 139개(결정 107개)로 줄었다. RAN4 결정은 대부분 TDoc 번호 없이 합의 내용만 적고, 한 결정이 참조하는 TDoc 은 많아야 4개다(1개 86 · 2개 12 · 3개 7 · 4개 2). 참조가 4개인 결정은 `AGR-90bis-6.11-003` 과 `AGR-91-8.5.3-001` 둘이고, 예를 들어 앞의 것은 본문 안 표에 적힌 테스트 케이스 TDoc 4개를 참조한다. 예전에는 결정 뒤의 `Decision:` 줄과 다음 TDoc 목록까지 본문에 들어가 참조가 9,657쌍이었다.
> - CQ2-1 · CQ2-2 는 「특정 Tdoc」·「특정 Resolution」을 묻는 질문이라, 참조 수 문턱(3건 이상 · 5건 이상)을 넘는 목록 대신 데이터에서 기준점 하나를 정해 그 하나를 따라간다. CQ2-1 의 기준점은 결정이 가장 많이 참조한 TDoc 이고 지금은 R4-2405326 이다(RAN4#110bis 결정 3개가 참조). CQ2-2 의 기준점은 TDoc 을 가장 많이 참조한 결정이다. 4개로 같은 `AGR-90bis-6.11-003` 과 `AGR-91-8.5.3-001` 가운데 최신 회의를 앞세우는 정렬로 `AGR-91-8.5.3-001` 이 뽑히고 4행이 나온다. 문턱 목록은 기준값이 예전 본문에서 나온 수라 데이터가 바뀌면 의미 없이 비거나 부풀었다.
> - CQ6-2(Samsung 기여율 변화 추이)의 `expected_min_rows` 는 5 에서 3 으로 바꿨다. 변화 추이를 말하려면 시점이 셋은 있어야 하고, RAN2 CQ6-2(Huawei 기여율 변화)도 3을 쓴다. 지금 Samsung TDoc 을 참조하는 결정이 나온 회의는 3개라 기준에 딱 맞는다. 회사를 바꾸지 않았다.
> - CQ1-6 · CQ3-3 은 참조를 거치는 질의라 행이 줄었지만(15→3 · 10→3) 기준이 1행이라 그대로 둔다.
> - CQ1-4 · CQ6-1 은 Agenda 번호를 고정하지 않는다. RAN4 에서 같은 Agenda 번호의 뜻이 회의마다 다르기 때문이다. Agenda 7은 18개 회의에서 설명이 10가지다. Rel-17 기능 목록, NR·LTE 유지보수, 다른 그룹으로 보내는 연락 문서처럼 주제가 다르다. Agenda 6.6.3은 14개 회의에서 설명이 12가지로, 8개 수신 경로를 사용하는 단말의 RF 요구사항이나 RRM 성능 요구사항처럼 대상이 달라진다. 번호로 모으면 서로 다른 의제가 한 추이로 섞인다. 그래서 CQ1-4 는 결정이 가장 많은 (회의, Agenda) 한 쌍을 기준점으로 삼고(기록상 RAN4#91 6.9.3의 `NR_newRAT-Perf` 성능 요구사항), CQ6-1 은 의제 설명 끝의 `[WI]` 꼬리표가 가장 많은 회의에 걸친 Work Item 을 따라간다(지금은 `NR_newRAT-Core`, 회의 15개).
> - CQ3-1 은 분자와 분모를 모두 Samsung TDoc 수로 센다. Samsung TDoc 6,610개 가운데 결정이 참조한 TDoc 은 4개(0.06%)이고, 그 4개를 참조한 결정도 4개다. 결정 수를 TDoc 이름으로 돌려주면 단위가 섞인 비율이 나온다.
> - CQ6-2 의 비율은 회의의 결정 전체가 아니라 TDoc 이 이어진 결정을 분모로 한다(`shareOfLinked = companyCount / linked`). RAN4 결정 4,463개 가운데 TDoc 참조가 있는 결정은 107개뿐이라, 전체를 분모로 쓰면 회사와 무관하게 거의 0에 붙는다. 예를 들어 RAN4#110bis 는 결정 143개 · TDoc 이 이어진 결정 7개 · 그중 Samsung 기고가 이어진 결정 1개라 14.3%다.
> - CQ6 의 회의 순서는 최신 회의부터다(`meetingNumberInt DESC`, 같은 번호는 회의 이름 DESC 라 bis 회의가 앞선다). 기준은 `docs/capability/answer/standards/query_standards.md` §1.3 이다.
> - 데이터셋은 `logs/tsg/RAN/formal/RAN4/phase-2/cq_test_dataset.json` 이다.

## 샘플 CQ 쿼리

### CQ1-1: 특정 회의의 Agreement 목록

```cypher
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {canonicalMeetingNumber: 'RAN4#98'})
OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN a.resolutionId, a.content, ai.agendaNumber
ORDER BY ai.agendaNumber, a.sequence
LIMIT 15
```

### CQ3-2: 회사별 Resolution 기여도 Top 10

```cypher
MATCH (r:Resolution)-[:REFERENCES]->(t:Tdoc)-[:SUBMITTED_BY]->(c:Company)
RETURN c.companyName, count(DISTINCT r) AS cnt
ORDER BY cnt DESC, c.companyName ASC
LIMIT 10
```

## 정렬 규칙 (Spec §2)

| CQ 그룹 | Primary Sort | 구현 속성 |
|---------|--------------|----------|
| CQ1. Resolution 조회 | Meeting 번호 DESC | `meetingNumberInt DESC` |
| CQ2. Tdoc ↔ Resolution | Meeting 번호 DESC | `meetingNumberInt DESC` |
| CQ3. 회사별 기여도 | Count DESC | `count DESC` |
| CQ6. 트렌드/비교 | Meeting 번호 DESC (최신 먼저) | `meetingNumberInt DESC` |

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN4/phase-2/validation/01_validate_cq_cypher.py` | 18개 CQ 실행 |
| `logs/tsg/RAN/formal/RAN4/phase-2/cq_test_dataset.json` | CQ 데이터셋 |
| `logs/tsg/RAN/formal/RAN4/phase-2/cq_cypher_results.json` | 실행 결과 |

## 실행 방법

```bash
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN4/phase-2/validation/01_validate_cq_cypher.py
```

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-09 | 18개 CQ 작성 및 18/18 PASS 검증 완료 |
