# 5 WG 의사결정 패턴 비교 (Phase-1 status vs Phase-2 Resolution)

**목적**: 5 WG Final_Report의 의사결정 형식 차이를 명시. CQ 작성 시 어느 노드/속성을 쿼리해야 할지 결정.

아래 집계와 미팅 표본은 [7절](#7-사고-이력)에 기록한 개발 당시의 측정입니다.
현재 데이터 범위와 재파싱 결과는 각 WG의 Phase-1·Phase-2 README에서 확인합니다.
CQ를 작성할 때는 TDoc의 처리 상태와 별도 결론 노드를 함께 살펴봅니다.

---

## 1. 핵심 발견

5 WG는 의사결정을 다른 위치에 저장:
- **Phase-1 Tdoc.status**: TDoc별 처리 결과 ("Decision: The document was agreed" 라인)
- **Phase-2 Resolution 노드** (Agreement / Conclusion / WorkingAssumption): 별도 헤더 단락 ("Agreement:\n - ...")

측정한 회의록에서는 WG마다 두 위치에 기록된 의사결정의 비중이 달랐습니다.

## 2. 5 WG 의사결정 분포 실측

| WG | Tdoc 총 | agreed | revised | noted | Phase-2 Resolution | 패턴 분류 |
|---|---|---|---|---|---|---|
| RAN1 | 123,676 | 4,008 (3%) | 8,318 (7%) | 21,551 | 24,710 (Agr 21K + Con 2.7K + WA 949) | **헤더 위주** |
| RAN2 | 117,756 | 9,016 (8%) | 12,786 | 21,986 | 3,773 (Agr 3,413 + Con 171 + WA 189) | 헤더 위주 |
| RAN3 | 49,557 | 5,975 (12%) | 8,988 | 15,367 | 1,869 (Agr 1,192 + Con 537 + WA 140) | **혼합** |
| RAN4 | 163,476 | 16,528 (10%) | 20,471 | 51,568 | 1,985 (Agr 1,905 + Con 77 + WA 3) | **TDoc 위주** |
| **RAN5** | **62,069** | **30,950 (50%)** | 17,785 | 4,880 | **83 (Conclusion only)** | **TDoc 위주 극단** |

## 3. 미팅별 패턴 sample (Final_Report 본문)

| WG | Sample 미팅 | Agreement: 헤더 | Conclusion: 헤더 | Decision: 라인 |
|---|---|---|---|---|
| RAN1 | #99 | 363 | 28 | 135 |
| RAN2 | #99bis | 62 | 0 | 0 |
| RAN3 | #99Bis | 16 | 0 | **919** |
| RAN4 | #100~#103 | **0** | 0 | **982~1,192** |
| RAN5 | #99 | 1 | 0 | **644** |
| RAN5 | #100 | 0 | 0 | **653** |

→ RAN3/4/5는 "Decision: ..." TDoc-level 라인 위주. 헤더 거의 없음.
→ RAN1은 헤더 위주 + Decision 일부 혼재.
→ RAN2는 헤더 위주 + Decision 거의 없음.

## 4. CQ 작성 시 주의사항

### 4.1 RAN1 — 풍부한 Resolution 노드
```cypher
MATCH (a:Agreement)-[:MADE_AT]->(m:Meeting {meetingNumber: 'RAN1#100'})
RETURN count(a)
```

### 4.2 RAN5 — 당시 주로 관찰한 Tdoc.status 조회
```cypher
// Resolution의 유형별 건수를 함께 확인
MATCH (r:Resolution)-[:MADE_AT]->(m:Meeting {meetingNumber: 'RAN5#100'})
RETURN labels(r) AS types, count(r) AS resolutionCount

// TDoc별 처리 상태 조회
MATCH (t:Tdoc {status: 'agreed'})-[:PRESENTED_AT]->(m:Meeting {meetingNumber: 'RAN5#100'})
RETURN count(t)
```

두 쿼리는 서로 다른 단위를 셉니다. 현행 건수와 결정 내용은 실행 결과 및 원문으로 확인합니다.

### 4.3 RAN3/RAN4 — 혼합 (둘 다 사용)
- 일부 미팅: Agreement 헤더로 추출 → Resolution 노드
- 다수 미팅: Decision: 라인 → Tdoc.status 흡수
- CQ는 두 위치 모두 쿼리 권장

## 5. 측정한 회의록의 의사결정 기록 방식

| WG | 도메인 | 운영 방식 |
|---|---|---|
| RAN1 (PHY/L1) | 알고리즘/시그널링 토론 | 회의 중 Agreement 명시 헤더 + 토론 결과 단락 |
| RAN2 (RRC) | 프로토콜 토론 | RAN1과 유사 (Agreement 헤더) |
| RAN3 (NG-RAN signaling) | 인터페이스 절차 | Decision: 라인 위주 (TDoc-level) |
| RAN4 (RF/EMC) | 측정/테스트 | Decision: 라인 위주 + 표 첨부 |
| RAN5 (Test spec) | conformance test | Decision: 라인 위주 (50% TDoc agreed) |

RAN5의 `agreed`는 테스트 규격 관련 TDoc의 처리 상태를 나타냅니다.
`agreed` 비율과 Resolution 노드 수는 집계 단위가 다르므로 각각 조회합니다.
조회한 표준 결정의 내용은 해당 TDoc·회의록 본문과 연결해 확인합니다.

## 6. 당시 Phase-2 문서의 구성과 현행 조회 위치

다음 목록은 비교 당시 Phase-2 문서의 구성을 보존한 기록입니다.
현행 파싱·적재 수치는 각 [RAN1](../../../tsg/RAN/formal/RAN1/phase-2/README.md) ·
[RAN2](../../../tsg/RAN/formal/RAN2/phase-2/README.md) ·
[RAN3](../../../tsg/RAN/formal/RAN3/phase-2/README.md) ·
[RAN4](../../../tsg/RAN/formal/RAN4/phase-2/README.md) ·
[RAN5](../../../tsg/RAN/formal/RAN5/phase-2/README.md)의 결과를 따릅니다.

- RAN1: Agreement 21K + Conclusion 2.7K + WA 949 (헤더 위주)
- RAN2: Agreement 3.4K + Conclusion 171 (정식 헤더 8건 + inline 163)
- RAN3: Agreement 1.2K + Conclusion 537 (3개 미팅 88% 집중) + Summary 클래스 추가
- RAN4: Agreement 1.9K + Conclusion 77 (Agreement 중심 운영)
- RAN5: Conclusion 83 only + Discussion 본문 추출 (Agreement/WA 0건 명시)

본 문서는 5 WG 통합 비교 + CQ 작성 가이드.

## 7. 사고 이력

- 2026-04-29: 사용자 질문 "RAN5 Resolution이 왜 작은가" → 진단 결과 "도메인 본질 + 파서 설계 정확". RAN5 의사결정은 Tdoc.status (62K 중 30K agreed)에 흡수. 본 docs로 5 WG 통합 비교 정리.
