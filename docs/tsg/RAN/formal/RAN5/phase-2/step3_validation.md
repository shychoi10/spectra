# Step-3: CQ Validation

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

## 개요

Phase-2 Spec Step 1 §2에 정의한 **16개 Competency Question**을 Cypher 쿼리로 구현하여 RAN5 KG(Neo4j bolt://localhost:7691)를 검증한다. RAN5는 Resolution 하위 타입이 Conclusion 하나뿐이므로(Agreement/WorkingAssumption 0건), CQ는 Conclusion 중심 16개로 설계되었다.

## 결과 요약

아래 16/16과 행 수·샘플은 기존 실행 결과다. 현재 검증은 같은 데이터셋과 KG 범위로 다시 실행해 새 로그에서 확인한다.

| 지표 | 값 |
|------|-----|
| 총 CQ | 16개 |
| **PASS** | **16** |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |
| **성공률** | **100%** |

검증 로그: `logs/tsg/RAN/formal/RAN5/phase-2/cq_cypher_results.json`

## CQ 카테고리별 결과

| 카테고리 | 개수 | 결과 |
|----------|------|------|
| CQ1. Resolution 조회 | 6 | 6 PASS |
| CQ2. Tdoc ↔ Resolution 추적 | 4 | 4 PASS |
| CQ3. 회사별 기여도 | 4 | 4 PASS |
| CQ6. 트렌드/비교 | 2 | 2 PASS |

## CQ 카테고리별 설명

### CQ1. Resolution 조회 (6개)

회의/Agenda/Release/Spec/Work Item 단위로 Conclusion 본문을 조회하는 질의군이다. "RAN5#81에서 무슨 결론이 났나?" 같은 질문에 필요한 그래프 경로를 확인한다.

- **주 경로**: `(Conclusion)-[:MADE_AT]->(Meeting)`, `(Conclusion)-[:RESOLUTION_BELONGS_TO]->(AgendaItem)`. CQ1-3 ~ CQ1-5 는 `(Conclusion)-[:ABOUT_TDOC|REFERENCES]->(Tdoc)` 를 거쳐 Release · Spec · Work Item 에 닿는다.
- **정렬**: `meetingNumberInt DESC` (최신 우선 원칙)
- **Spec 참조**: §2 CQ1-1 ~ CQ1-6

### CQ2. Tdoc ↔ Resolution 추적 (4개)

한 Tdoc이 어떤 결론에 인용됐는지, 역으로 한 결론이 어떤 Tdoc들을 참조했는지 양방향 추적. Comeback 결정 여부도 포함.

- **주 경로**: `(Conclusion)-[:ABOUT_TDOC|REFERENCES]->(Tdoc)` (결론이 다루는 Tdoc 과 결론 본문이 적은 Tdoc 을 함께 따른다. 아래 「주의」)
- **교차 경로**: `(Tdoc)-[:MODIFIES]->(Spec)` (Phase-1 관계 재활용)

### CQ3. 회사별 기여도 (4개)

특정 Work Item / Spec / 회사 쌍에 대해 Conclusion 참조 Tdoc의 제출 회사를 집계. IP/특허팀 페르소나가 주 사용자.

- **주 경로**: `(Conclusion)-[:ABOUT_TDOC|REFERENCES]->(Tdoc)-[:SUBMITTED_BY]->(Company)`
- **정렬**: `count DESC`

### CQ6. 트렌드/비교 (2개)

Work Item의 Conclusion 수 시계열, 특정 회사 기여율 변화. 다른 그룹과 같이 최신 회의부터 낸다(`meetingNumberInt DESC`). 질문에 오래된 순을 뜻하는 말이 없기 때문이다(`docs/capability/answer/standards/query_standards.md` §1.3 · §3.2).

## CQ 설계 근거 — 일부 카테고리가 비어있는 이유

RAN5 KG에는 다음 노드가 0건이므로, 이를 의존하는 CQ 카테고리는 정의하지 않았다:

| 부재 노드 / 개념 | RAN5 실측 | 영향 |
|-----------------|----------|------|
| Agreement 노드 | 0 | "회의에서 Agreement된 내용" 류 CQ 정의 불가 |
| WorkingAssumption 노드 | 0 | "WA 목록" 류 CQ 정의 불가 |
| Summary / Moderator 노드 | 0 | "Moderator 역할" 류 CQ 정의 불가 |
| Annex 기반 분류 | 0 | Annex 파싱은 Spec §5에서 scope out |

위 부재 사유는 RAN5 Final Report 37건 전수 측정으로 확인했다. RAN1 회의록처럼 `Agreement:` · `Working assumption` 머리말 아래에 결정을 모아 적는 블록이 없다. `Agreement:` 단락은 RAN5#77 의 빈 머리말 1건뿐이고, `working assumption` 61회(23건)와 `agreement` 는 모두 Tdoc 항목의 결정 문장 · 수신 LS 본문 · `For: Agreement` 문서 머리 칸 안에 있다. `Moderator` 단락 516개(22건)도 Tdoc 항목 아래 이메일 토론 요약이라 그 Tdoc 의 결론으로 들어가고, Chairman Summary 절 제목은 0건이다. 따라서 Phase-2 Spec의 16개 CQ는 **데이터 현실에 부합하는 설계**이며, 16/16 PASS는 정의한 16개 질문이 각각의 기대 최소 행 수를 충족했다는 결과다(CQ2-3은 최소 0행을 허용한다. 조회 오류와 공통 가드는 별도로 판정하며, README 「검증 조건과 입력 대응」을 참조한다).

## 전체 CQ 목록 및 결과

| CQ ID | 질문 | rows | min | 상태 |
|-------|------|------|-----|------|
| CQ1-1 | RAN5#81 회의에서 도출된 Conclusion 목록은? | 9 | 1 | ✅ |
| CQ1-2 | 특정 Agenda Item에서의 Resolution(Conclusion) 목록은? | 5 | 1 | ✅ |
| CQ1-3 | 특정 Release 관련 Resolution 목록은? | 8 | 1 | ✅ |
| CQ1-4 | 특정 Spec을 변경하는 Resolution 목록은? | 10 | 1 | ✅ |
| CQ1-5 | 특정 Work Item의 Resolution 목록은? | 10 | 1 | ✅ |
| CQ1-6 | Resolution이 가장 많은 Agenda Item Top 10은? | 10 | 1 | ✅ |
| CQ2-1 | 특정 Tdoc이 어떤 Resolution으로 이어졌나? | 10 | 1 | ✅ |
| CQ2-2 | 특정 Resolution이 참조한 Tdoc 목록은? | 10 | 1 | ✅ |
| CQ2-3 | Comeback 결정된 Tdoc 목록은? | 0 | 0 | ✅ |
| CQ2-4 | 특정 Tdoc이 어떤 Spec에 반영됐나? | 10 | 1 | ✅ |
| CQ3-1 | Resolution에 참조된 Tdoc을 가장 많이 제출한 회사 Top 10은? | 10 | 1 | ✅ |
| CQ3-2 | 특정 기술(Work Item)에서 회사별 Resolution 기여도는? | 10 | 1 | ✅ |
| CQ3-3 | 특정 Spec의 주요 contributor 순위는? | 10 | 1 | ✅ |
| CQ3-4 | 두 회사 간 기여도 비교는? | 2 | 1 | ✅ |
| CQ6-1 | 특정 기술(Work Item)의 Resolution 수 추이는? (Resolution 이 가장 많이 이어진 Work Item, 최신 회의부터) | 13 | 1 | ✅ |
| CQ6-2 | 특정 회사의 기여율 변화는? (Resolution 이 가장 많이 이어진 회사, 회의별 Tdoc 이 이어진 Resolution 중 그 회사 비율, 최신 회의부터) | 7 | 1 | ✅ |

> 주의: 결론 → Tdoc 참조(`REFERENCES`)는 결론 본문에 적힌 Tdoc 번호로만 만든다(Spec `references`). 결론 본문을 결정 표시(`Decision:` 등)에서 끊은 뒤 참조는 결론 87개 가운데 4개에서 하나씩, 모두 4건이다(`CON-77-6.5.6.5-001` → R5-176584 · `CON-78-5.4.1.2.1-001` → R5-181652 · `CON-79-6.3.15.19-001` → R5-183243 · `CON-94-6.6.8.2-001` → R5-221411). 앞 파싱에서는 결론 본문에 뒤따르는 Tdoc 항목까지 이어 붙어 참조가 358건이었다. RAN5 회의록은 `[Tdoc]` 항목 아래에 그 Tdoc 의 결론을 적으므로(Spec §1.7) 결론이 본문에 다른 Tdoc 을 적는 일이 드물다. 그래서 결론과 Tdoc 을 잇는 CQ 는 `REFERENCES` 와 함께 `ABOUT_TDOC` 도 따른다(아래 「주의」). 질문과 다른 것을 세던 두 CQ 는 질문에 맞췄다.
> - CQ2-1: 데이터셋 질문이 Spec 의 CQ2-1(「특정 Tdoc이 어떤 Resolution으로 이어졌나?」)과 달리 「2개 이상 Resolution에서 참조된 Tdoc」을 물었다. 결론 둘 이상이 참조한 Tdoc 이 없어 0행이었다. 질문을 Spec 문장으로 되돌리고 Tdoc 마다 참조한 결론 목록을 낸다.
> - CQ3-4 · CQ6-2: 회사 이름을 Cypher 에 고정값으로 넣지 않는다. 질문(「두 회사」 · 「특정 회사」)은 Spec 그대로 두고, 회사를 이어진 결론 수가 많은 차례(같으면 회사 이름 차례)로 데이터에서 고른다. CQ3-4 는 맨 위 두 회사(Ericsson 13건 · Rohde & Schwarz 11건), CQ6-2 는 맨 위 한 회사(Ericsson)다.
> - CQ1-2: 질문은 한 안건의 결론 목록인데 Cypher 는 결론이 많은 안건 10개의 개수를 세어 CQ1-6 과 같았다. 결론이 가장 많은 안건 노드(회의마다 따로인 노드라 회의가 섞이지 않는다)를 데이터에서 골라 그 결론 목록을 낸다(RAN5#81 6.3.9.19, 5건).
> - CQ6-1: 질문은 Work Item 별 추이다. 결론 → Tdoc → WorkItem 경로로 Work Item 을 잇고, 이어진 결론이 가장 많은 Work Item(같으면 코드 차례)의 회의별 결론 수를 낸다.
> - 바뀐 Cypher 는 `logs/tsg/RAN/formal/RAN5/phase-2/cq_test_dataset.json` 에 있다.

> 주의: 결론과 Tdoc 사이 관계는 두 가지다. `ABOUT_TDOC` 은 결론이 다루는 Tdoc 이다. 결론 표지 줄(`Conclusion:`)에서 앞쪽으로 가장 가까운 Tdoc 머리 줄(`R5-NNNNNN`)의 번호로 잇고(Spec Step 7 §4.1), 결론 87건마다 하나씩, 모두 87건이다. `REFERENCES` 는 결론 본문에 적힌 Tdoc 번호로 잇고 4건이다. 두 관계는 같은 Tdoc 을 가리키기도 하고 다른 Tdoc 을 가리키기도 한다. `CON-77-6.5.6.5-001` 은 R5-176583 을 다루면서 본문에 관련 CR R5-176584 를 적고, `CON-94-6.6.8.2-001` 은 R5-220428 을 다루면서 본문에 R5-221411 을 적는다. `CON-78-5.4.1.2.1-001`(R5-181652) · `CON-79-6.3.15.19-001`(R5-183243) 은 두 관계가 같은 Tdoc 을 가리킨다.
> - 결론과 Tdoc 을 잇는 CQ(CQ1-3 ~ CQ1-5 · CQ2-1 · CQ2-2 · CQ2-4 · CQ3 · CQ6)는 `[:ABOUT_TDOC|REFERENCES]` 로 두 관계를 함께 따른다. `REFERENCES` 만 따르면 결론 87건 가운데 4건만 Tdoc 에 닿고, `ABOUT_TDOC` 만 따르면 본문이 따로 적은 Tdoc(R5-176584 · R5-221411)을 놓친다. 결론 수는 `count(DISTINCT r)` 로 세므로 두 관계가 같은 Tdoc 을 가리켜도 결론은 한 번만 센다.
> - 두 관계를 함께 따르면 한 결론이 같은 Tdoc 에 두 번 닿을 수 있다(`CON-78-5.4.1.2.1-001` → R5-181652 · `CON-79-6.3.15.19-001` → R5-183243 는 두 관계가 같은 Tdoc 을 가리킨다). 그래서 Tdoc 이나 결론을 모으는 자리는 모두 `DISTINCT` 로 센다. CQ2-2 는 `count(DISTINCT t)` · `collect(DISTINCT t.tdocNumber)` 로 세고, 개수가 같은 결론은 결론 ID 차례로 놓는다. `DISTINCT` 가 없으면 위 두 결론이 `cnt` 2 로 잡히고 같은 번호가 두 번 나온다. CQ2-1 의 결론 목록도 `collect(DISTINCT rid)` 로 모은다.
> - CQ6-1: 결론이 가장 많이 이어진 Work Item 은 5GS_NR_LTE-UEConTest(결론 28건)이고, 그 회의별 결론 수 13행을 최신 회의부터 낸다(`ORDER BY mNum DESC`).
> - CQ6-2: 회의마다 `shareOfLinked = round(100 × companyCount / linked, 1)` 을 낸다. `companyCount` 는 그 회의에서 고른 회사의 Tdoc 에 이어진 결론 수, `linked` 는 그 회의 결론 가운데 `ABOUT_TDOC` 이나 `REFERENCES` 로 Tdoc 에 이어진 결론 수다. 결론마다 `ABOUT_TDOC` 이 있으므로 `linked` 는 그 회의 결론 수(`total`)와 같다. 결과는 Ericsson 의 7개 회의이고 최신 회의부터 낸다. 맨 위 행은 RAN5#111(결론 5건 중 2건, 40.0)이다.

**CQ2-3 (Comeback)**: 당시 실측은 0행이며 `expected_min=0` 조건으로 PASS를 기록했다. 이는 당시 보고서의 관측을 반영한 최소 행 수 설정이다. 재실행에서도 조회 오류와 공통 가드 조건은 별도로 확인한다.

## CQ 실행 예시

### CQ1-1: 특정 회의의 Conclusion 목록

```cypher
MATCH (c:Conclusion)-[:MADE_AT]->(m:Meeting {canonicalMeetingNumber: 'RAN5#81'})
RETURN c.resolutionId AS id, c.content AS content, c.hasConsensus AS consensus
ORDER BY c.sequence
LIMIT 10
```

반환 필드 구조를 보여주는 합성 예시입니다. 실제 행과 건수는 각 PC의 선택 데이터로 확인합니다.
```jsonl
{"id": "CON-EXAMPLE-001", "content": "<설명용 결론 본문>", "consensus": true}
{"id": "CON-EXAMPLE-002", "content": "<설명용 결론 본문>", "consensus": true}
{"id": "CON-EXAMPLE-003", "content": "<설명용 결론 본문>", "consensus": true}
```

### CQ3-1: 회사별 Resolution 기여도 Top 10

```cypher
MATCH (r:Resolution)-[:ABOUT_TDOC|REFERENCES]->(t:Tdoc)-[:SUBMITTED_BY]->(c:Company)
WITH c.companyName AS company, count(DISTINCT r) AS resolution_count
ORDER BY resolution_count DESC LIMIT 10
RETURN company, resolution_count
```

- Conclusion만 존재하므로 `Resolution` 라벨 MATCH는 사실상 `Conclusion` MATCH와 동치.
- 결론이 다루거나 본문에 적은 Tdoc의 제출 회사별로 결론 수를 셉니다. 반환 필드는 `company`, `resolution_count`이며, 회사 목록과 건수는 선택 데이터에 따라 달라집니다.

### CQ6-1: Work Item별 Conclusion 수 시계열

```cypher
MATCH (r:Resolution)-[:ABOUT_TDOC|REFERENCES]->(:Tdoc)-[:RELATED_TO]->(wi:WorkItem)
WITH wi, count(DISTINCT r) AS total ORDER BY total DESC, wi.workItemCode ASC LIMIT 1
MATCH (r:Resolution)-[:ABOUT_TDOC|REFERENCES]->(:Tdoc)-[:RELATED_TO]->(wi)
MATCH (r)-[:MADE_AT]->(m:Meeting)
RETURN wi.workItemCode AS wi_id, m.canonicalMeetingNumber AS meeting, m.meetingNumberInt AS mNum, count(DISTINCT r) AS cnt
// ★ 최신 우선 원칙
ORDER BY mNum DESC, meeting DESC
```

- 질문에 오래된 순을 뜻하는 말이 없으므로 최신 회의부터 낸다.
- 반환 필드는 `wi_id`, `meeting`, `mNum`, `cnt`입니다. 선택된 Work Item의 회의별 결론 수를 최신 회의부터 확인합니다.

## 정렬 규칙 (Spec §2)

| CQ 그룹 | Primary Sort | 구현 속성 |
|---------|--------------|----------|
| CQ1. Resolution 조회 | Meeting 번호 DESC | `meetingNumberInt DESC` |
| CQ2. Tdoc ↔ Resolution | Meeting 번호 DESC | `meetingNumberInt DESC` |
| CQ3. 회사별 기여도 | Count DESC | `cnt DESC` |
| CQ6. 트렌드/비교 | Meeting 번호 DESC | `meetingNumberInt DESC` |

CQ1/CQ2/CQ6은 프로젝트 공통 "최신 우선 원칙"(`docs/capability/answer/standards/query_standards.md` §1)을 따른다. ASC 는 질문에 오래된 순을 뜻하는 말이 있을 때만 쓰는데(같은 문서 §3.2), CQ6 두 질문에는 그런 말이 없다. Spec §2 정렬 표도 같은 규칙(`meetingNumberInt DESC`, 같은 번호는 회의 이름 DESC)을 적는다.

## 스크립트

| 경로 | 용도 |
|------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-2/validation/01_validate_cq_cypher.py` | 16개 CQ 실행기 |
| `logs/tsg/RAN/formal/RAN5/phase-2/cq_test_dataset.json` | CQ 데이터셋 (Cypher + expected_min) |
| `logs/tsg/RAN/formal/RAN5/phase-2/cq_cypher_results.json` | 실행 결과 (status, row_count, sample) |

## 실행 방법

```bash
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN5/phase-2/validation/01_validate_cq_cypher.py
```

출력 예:
```
[CQ1-1] <상태>  rows=<이 PC에서 측정한 행 수>  (min=<기준>)
[CQ1-2] <상태>  rows=<이 PC에서 측정한 행 수>  (min=<기준>)
...
[CQ6-2] <상태>  rows=<이 PC에서 측정한 행 수>  (min=<기준>)

SUMMARY: <통과 수>/<실행 수> PASS
```

## 관련 문서

- [Phase-2 Overview](README.md)
- [Step-1: Report Parsing](step1_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j.md)
- [Phase-2 Spec](design-spec/tdoc_ontology_specs%28Final_report%29.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-13 | 16개 CQ 작성 및 16/16 PASS 검증 완료 |
