# Step-3: CQ Validation

## 개요

Phase-3 Spec §4에 정의한 기본 41개와 Step 8 의 8개, 모두 49개 Competency Question(CQ)을 Cypher 쿼리로 구현하여 **RAN5 TS 구조 KG(Neo4j 7691)** 에서 검증한다. 이 WG의 Phase-2 파서·모델은 Conclusion을 Resolution 타입으로 구성하므로, 이 CQ 집합의 Resolution 질의도 Conclusion을 대상으로 한다. 아래 통과 수치와 결과 행은 기록된 KG 실행 결과다.

## 결과 요약

| 지표 | 값 |
|------|-----|
| 총 CQ | 49 |
| **PASS** | **49** |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |
| **성공률** | **100%** |

## CQ 카테고리별 결과

| 카테고리 | 개수 | 결과 |
|----------|------|------|
| CQ1. TS 구조 탐색 | 16 | 16/16 PASS |
| CQ2. TS 간 참조 분석 | 8 | 8/8 PASS |
| CQ3. CR → TS 연결 | 6 | 6/6 PASS |
| CQ4. Resolution(Conclusion) → TS 연결 | 4 | 4/4 PASS |
| CQ5. 통합 분석 | 7 | 7/7 PASS |
| P3-S8 (Step 8 · README) | 8 | 8/8 PASS |
| **합계** | **49** | **49/49 (100%)** |

## 카테고리별 설명

### CQ1. TS 구조 탐색 (16개)

RAN5 TS 15개의 목차 탐색과 Section/Table/Figure 하위 구조 질의. 주 경로:

```
Spec -[HAS_SECTION]-> Section -[HAS_SUB_SECTION*]-> Section
Section -[CONTAINS_TABLE]-> TSTable
Section -[CONTAINS_FIGURE]-> TSFigure
```

페르소나: **HW/SW 엔지니어** — 특정 Spec의 목차, 하위 Section, Table/Figure 목록을 탐색.

### CQ2. TS 간 참조 분석 (8개)

Section 본문에서 추출한 교차 참조를 통해 TS 간 의존성과 영향 범위를 파악한다. 주 경로:

```
Section -[REFERENCES_SECTION]-> Section -[BELONGS_TO_SPEC]-> Spec
Section -[REFERENCES_SPEC]-> Spec
```

페르소나: **표준화 엔지니어** — 특정 TS가 가장 많이 참조하는 TS, Section 간 영향 전파 경로 분석.

### CQ3. CR → TS 연결 (6개)

Phase-1의 CR 노드를 Phase-3 Section/Spec과 연결하여 변경 추적을 수행한다. 주 경로:

```
CR -[MODIFIES]-> Spec(추상 hub, specRelease 없음)
Spec(release-키) -[IN_RELEASE_OF]-> Spec(추상 hub)
Section -[BELONGS_TO_SPEC]-> Spec(release-키)
```

페르소나: **표준화/구현 엔지니어** — 특정 Section을 수정한 CR 목록, CR이 영향을 주는 Section 파악.

### CQ4. Resolution(Conclusion) → TS 연결 (4개)

이 WG의 Phase-2 모델에서 Resolution 질의 대상은 **Conclusion**이다. 이 CQ 집합의 Resolution → CR → TS 경로는 **Conclusion → CR → Spec** 경로를 따른다. 주 경로:

```
Conclusion -[ABOUT_TDOC|REFERENCES]-> Tdoc(CR) -[MODIFIES]-> Spec(추상 hub)
Conclusion -[MADE_AT]-> Meeting
```

결론과 CR 은 `ABOUT_TDOC`(결론이 다루는 Tdoc)과 `REFERENCES`(결론 본문에 적힌 Tdoc)를 함께 따라 잇는다. 두 관계의 차이와 함께 따르는 까닭은 [Phase-2 Step-3](../phase-2/step3_validation.md) 의 「주의」에 있다. 이 경로로 CR 에 닿는 결론은 18건, CR 은 19건이다(CQ4-4). `ABOUT_TDOC` 으로 결론 17건이 CR 17건에, `REFERENCES` 로 결론 3건이 CR 3건에 닿는다.

- CQ4-1: 결론이 다루거나 참조한 CR 이 수정한 38.5 계열 TS 를 결론 ID 역순으로 낸다. 9행이고 모두 `ABOUT_TDOC` 경로다.
- CQ4-2: 기준 Spec 의 이름을 고정값으로 지정하지 않는다. 결론이 가장 많이 닿은 Spec(같으면 `specNumber` 역순)을 데이터에서 고르고, 그 Spec 을 수정한 CR 과 결론을 낸다. 기준 Spec 은 38.523-1(결론 5건)이고 다음 Spec 은 36.523-1(3건)이라 동률은 없다. 5행이다.
- CQ4-3: 회의 · Spec 별로 결론이 다루거나 참조한 CR 수를 센다. 6행이다.
- CQ4-4: 결론 → CR 커버리지를 한 행(`resCount` 18 · `crCount` 19)으로 낸다.

페르소나: **IP/특허, 표준화 리드** — 기술 Conclusion이 다루거나 참조한 CR과 그 수정 대상 TS를 추적.

### CQ5. 통합 분석 (7개)

CQ1~CQ4를 조합한 종합 분석. 회사 기여도, 릴리스별 변경 트렌드, 특정 주제(Section 제목 키워드 기반)의 교차 Spec 분포 등. Phase-1(Meeting/TDoc/CR) · Phase-2(Conclusion) · Phase-3(Section)의 전체 그래프를 횡단한다.

페르소나: **전략/기획, 리서치** — 릴리스별 Section 변경량, 키워드 기반 TS 분포, 회사별 TS 기여 트렌드.

## 기본 41 CQ 목록 (간략 · Step 8 추가 8개는 README)

| ID | 카테고리 | 요지 |
|----|----------|------|
| CQ1-1 ~ CQ1-16 | TS 구조 탐색 | 목차/하위 Section/Table/Figure/void Section/level별 통계 등 16건 |
| CQ2-1 ~ CQ2-8 | TS 참조 분석 | Top 참조 TS / 쌍방 참조 / 참조 깊이 / 특정 Section 참조자 등 8건 |
| CQ3-1 ~ CQ3-6 | CR → TS | CR이 수정한 TS / TS를 수정한 CR 목록 / clausesAffected 있는 CR 수 / Work Item · 회사별 수정 TS 등 6건 |
| CQ4-1 ~ CQ4-4 | Conclusion → TS | Conclusion 이 다루거나 참조한 CR → Spec 경로 / 가장 많이 다룬 TS 의 CR 과 Conclusion / 회의별 CR 이 수정한 TS / Conclusion → CR 커버리지 4건 |
| CQ5-1 ~ CQ5-7 | 통합 분석 | 키워드 기반 분포 / 회사 기여 / 릴리스 트렌드 등 7건 |

## CQ 실행 예시

### CQ1-1: 38.533의 Section 목록

```cypher
MATCH (s:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: '38.533'})
RETURN s.sectionId, s.sectionNumber, s.sectionTitle, s.level
ORDER BY s.sectionNumber
LIMIT 25
```

### CQ2-1: 38.521-1 의 6.5D.3.3.5 가 참조하는 다른 Section (최신 release)

```cypher
MATCH (rk:Spec {specNumber:'38.521-1'})<-[:BELONGS_TO_SPEC]-(a:Section {sectionNumber:'6.5D.3.3.5'})
WHERE rk.specRelease IS NOT NULL
WITH a, rk ORDER BY toInteger(replace(rk.specRelease,'Rel-','')) DESC LIMIT 1
MATCH (a)-[:REFERENCES_SECTION]->(b:Section)
RETURN b.sectionId, b.sectionTitle
ORDER BY b.sectionNumber
LIMIT 25
```

### CQ4-1: Conclusion이 다루거나 참조한 CR이 수정한 TS (Resolution→TS)

```cypher
// 이 WG Phase-2 모델의 Resolution 질의 대상: Conclusion
MATCH (res:Conclusion)-[:ABOUT_TDOC|REFERENCES]->(t:Tdoc)-[:MODIFIES]->(sp:Spec)
WHERE sp.specNumber STARTS WITH '38.5'
RETURN res.resolutionId, t.tdocNumber, sp.specNumber
ORDER BY res.resolutionId DESC
LIMIT 10
```

결과 9행 가운데 앞 세 행(JSONL):

```jsonl
{"res.resolutionId": "CON-96-4.5.1-001", "t.tdocNumber": "R5-225170", "sp.specNumber": "38.522"}
{"res.resolutionId": "CON-93-5.3.32.2.1-001", "t.tdocNumber": "R5-217175", "sp.specNumber": "38.521-3"}
{"res.resolutionId": "CON-87-6.3.2.4.3.1.2-002", "t.tdocNumber": "R5-201444", "sp.specNumber": "38.523-1"}
```

## 정렬 규칙

| 정렬 대상 | 표준 | 비고 |
|----------|------|------|
| 회의 번호 | DESC | 최신 회의 우선 |
| 문서 번호 (TDoc/CR) | DESC | 최신 문서 우선 |
| Section 번호 | ASC | 문자열 오름차순. 번호 마디별 자연 정렬이 필요하면 별도 정렬 키를 사용 |
| level / 깊이 | ASC | 루트부터 |

위 목차 탐색 예시는 Section 번호 문자열을 ASC로 정렬한다. 회의·문서의 시간 순서는 최신 우선 DESC를 기본으로 하며, release 선택은 각 질문의 범위 조건을 따른다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-3/validation/01_validate_cq_cypher.py` | 49개 CQ 실행 및 결과 집계 |
| `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.json` | CQ 데이터셋 (Single Source of Truth) |
| `logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json` | 실행 결과 (49/49 PASS) |

## 실행 방법

```bash
set -a; . ./.env; set +a
  python3 scripts/tsg/RAN/formal/RAN5/phase-3/validation/01_validate_cq_cypher.py
```

결과 확인:

```bash
jq '.summary' logs/tsg/RAN/formal/RAN5/phase-3/cq_cypher_results.json
```

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-1: TS Parsing](step1_ts_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-14 | 41개 CQ 작성 및 41/41 PASS 검증 완료 (RAN5 Conclusion-only Resolution 반영) |
| 2026-10-17 | 다른 문서 인용 읽기(`ts_citation`: 머리말과 문서 사이 괄호 · 절 번호 뒤 참고문헌 번호 · 끝 마디 글자 · 나열과 범위) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 52,600→79,042(더한 간선 26,634 · 뺀 간선 192, 뺀 간선은 참고문헌 번호가 가리키는 다른 문서의 절을 자기 TS 의 절로 잘못 이은 것) · REFERENCES_SPEC 14,679→22,409, Section · 표 · 그림 · 계층은 그대로(구조 파일 67개 차이 0). 다른 TS 를 가리키는 절 간선 20,530→32,173, release 가 다른 간선 0. CQ 49/49 PASS |


## 참조 정정 후 검증 범위

본문의 P3 CQ 49/49와 통계는 종전 실행 기록으로 보존합니다. 별도 입력 목록 대조에서 새 정본의 66개 spec-release, 입력 없음으로 건너뛴 117개와 제외 규격 0개를 확인했고, native release validator는 종료 코드 0으로 완료됐습니다. 절 참조 78,912개와 규격 참조 22,409개는 파싱 산출물 집계이며 그 자체로 CQ 통과를 뜻하지 않습니다. 파싱 요약 (실행 후 생성·배포 제외: `ontology/output/tsg/RAN/formal/parsed_ts/RAN5/parse_summary_release.json`)과 [native release 검증기](../../../../../../scripts/tsg/RAN/formal/RAN5/phase-3/ts-parser/validate_release_integrity.py).

참조 전용 DB 반영과 별도 사후 native dry run에서 정본의 절 참조 쌍이 실제 DB와 일치했습니다. 원래 Tier2 생성기 질의의 별도 집계는 절 참조 78,912개와 TS 38.533 대상 20,476개입니다. 이 실측에 따라 `CQ-RAN5-P3-DQ-T2-02`와 `CQ-RAN5-P3-DQ-T2-03` 두 항목의 기준 수치 및 NOTES를 채택했습니다. 기존 날짜 메타데이터와 허용 비율, 과거 NOTES를 보존했고 다른 WG나 전역 기준선을 갱신하지 않았습니다. DB 집계 보고서 (실행 후 생성·배포 제외: `logs/common/data-integrity/baseline_drift_report.json`) 및 [기준선 생성기](../../../../../../scripts/common/cq/data-quality/generate_tier2.py)와 RAN5 P3 Tier2 입력 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/RAN5/phase-3/cq_test_dataset.dq_tier2_candidates.json`).

후속 native 검사 네 개는 모두 종료 코드 0으로 완료됐습니다. 기준선 드리프트 검사는 85개를 평가해 모두 범위 안이며 drift 0개와 skip 0개입니다. Tier1과 Tier2 생성기의 verify-only 검사도 각각 종료 코드 0이고, 공통 데이터 품질 CQ는 PASS 85개, NO_DATA 0개, FAIL 0개입니다. 기준선 드리프트 결과 (실행 후 생성·배포 제외: `logs/common/data-integrity/baseline_drift_report.json`)와 공통 데이터 품질 CQ 결과 (실행 후 생성·배포 제외: `logs/common/cq-data-quality/last_run_results.json`). 과거 CQ 결과를 새 결과로 제시하지 않으며, P3 CQ와 공통 CQ 및 P8 검색 CQ는 각각의 모집단을 따릅니다.

전체 무결성 검사는 이번 정본 및 기준선 채택 이후 다시 실행하지 않았습니다. 종전 기본 모드 12개 실패와 엄격 모드 13개 실패는 이전 실행 결과로 보존합니다. 이후 개별 검사에서 확인한 변화가 전체 게이트의 재통과를 뜻하지 않습니다.
