# Step-3: CQ Validation

## 개요

49개 Competency Question(CQ)으로 RAN2 TS 구조 Knowledge Graph(Phase-3)를 검증한다. Direct Cypher 검증으로 데이터 정합성을 확인한다.

## release-aware 검증 계층

| 검증 계층 | 시점/도구 | 상태 |
|------|------|------|
| **Release Integrity (R1~R6, JSON-LD)** | Stage 4 — `validate_ts_jsonld.py` §10.1b | ✅ PASS |
| ↳ R1 sectionId에 release 토큰 포함 / R2 belongsToSpec release == sectionId release(cross-release 오염 0) / R3 specNumber 일치 / R4 cross-release 참조 누수 0 / R5 Spec `specInRelease`/`specRelease` 정합 + `specVersion` 이 cover 에서 읽힘(못 읽으면 FAIL) / R6 referencesSpec 동일-release Spec 노드 존재(release-aware WG 공통 적용) | | |
| **CQ 49개 Cypher (Neo4j)** | release-키 그래프 재적재 후 재실행 | ✅ 49/49 PASS (`logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json`) |

> R1~R6는 release-aware JSON-LD 산출물 자체의 무결성을 비파괴로 검증한다(통과). CQ는 Neo4j 적재 그래프를 대상으로 하며, release-키 재적재 뒤 TS 구조 CQ 41개와 Step 8 entity layer CQ 8개, 합계 49개를 재실행해 49/49 PASS 였다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 3-1 | CQ Cypher 검증 (49개) | ✅ 완료 (49/49 PASS) |

## 기술 스택

| 구성 요소 | 선택 |
|-----------|------|
| Direct Cypher | Neo4j Python Driver |
| Neo4j | bolt://localhost:7688 (Phase-1 DB 확장) |

## 검증 결과

| 지표 | 결과 |
|------|------|
| 성공 (PASS) | 49개 (100%) |
| 데이터 없음 (NO_DATA) | 0개 (0%) |
| 실패 (FAIL) | 0개 (0%) |
| **쿼리 성공률** | **49/49 (100%)** |

## CQ 카테고리별 결과

| 카테고리 | 설명 | CQ 수 | 결과 |
|----------|------|--------|------|
| CQ1_TS구조탐색 | Section 계층 탐색, breadcrumb, Table/Figure | 16 | 16/16 PASS |
| CQ2_TS간참조 | 교차 TS 참조 분석 | 8 | 8/8 PASS |
| CQ3_CR연결 | CR→Spec, clausesAffected | 8 | 8/8 PASS |
| CQ4_Resolution연결 | Resolution→CR→Spec | 4 | 4/4 PASS |
| CQ5_통합분석 | CR 밀도, Table/Figure 분포, 회사 기여도 | 5 | 5/5 PASS |
| P3-S8 (Step 8) | entity 카운트 · definedInSection 정합 · Feature 관계 · disjointWith · granularity 분포 · 핵심 IE baseline · LTM cap · Feature parity | 8 | 8/8 PASS |
| **합계** | | **49** | **49/49 (100%)** |

### RAN2 TS 구조 CQ 구성 (41개, Step 8 entity layer CQ 8개 제외)

| 카테고리 | RAN2 CQ 수 | 비고 |
|----------|-------------|------|
| TS구조탐색 | **16** | Void, 레벨 분포, 총수, Table/Figure Top 5 |
| TS간참조 | **8** | 전체 건수, 내부 참조 Top 5, 38.331 내부 Top 5 |
| CR연결 | **8** | clausesAffected→Section 매칭, Release별 CR |
| Resolution연결 | **4** | clausesAffected 경유, Resolution→CR→Spec Top 5 |
| 통합분석 | **5** | CR 밀도, Table/Figure 분포 |

## CQ 데이터셋 설계

### 대상 페르소나

| 페르소나 | 핵심 니즈 |
|----------|----------|
| HW/SW 엔지니어 | TS Section 구조 탐색, 관련 Table/Figure 조회 |
| 표준화 엔지니어 | CR→TS 변경 추적, 교차 TS 참조 분석 |
| 전략/기획 | 릴리스별 변경 트렌드, 회사 기여도 |
| IP/특허 | Resolution→CR→TS 의사결정 추적 |

### 질문 설계 원칙

1. **Section 계층 탐색** - breadcrumb, 부모/자식 탐색
2. **교차 참조 분석** - TS 간 참조 관계 추적
3. **Phase-1/2 연계** - CR→TS, Resolution→CR→TS 연계 쿼리
4. **내부 ID 사용 금지** - 자연어 기반 질문

### 질문 유형 예시

| 유형 | 예시 질문 |
|------|----------|
| 구조탐색 | "38.331에서 Section 레벨별 분포는?" |
| 구조탐색 | "TS별 Section 수 Top 5는?" |
| 구조탐색 | "Void Section 목록은?" |
| 참조분석 | "전체 교차 참조(REFERENCES_SECTION) 건수는?" |
| 참조분석 | "38.331 내부에서 가장 많이 참조되는 Section은?" |
| 변경추적 | "clausesAffected로 실제 Section과 매칭되는 CR은?" |
| 의사결정 | "Resolution→CR→Spec 경로에서 가장 많이 수정된 TS는?" |
| 통합분석 | "TS별 CR 밀도(CR수/Section수)는?" |

## 알려진 한계

| 항목 | 내용 |
|------|------|
| TSFigure | 재적재 이전 latest-only 그래프에서 545 vs 사전 스캔 702 (캡션 패턴 차이로 157건 미인식). release-키 그래프에서는 다시 재지 않았다 |
| 38.331 warnings | release 별 12~15건 (Rel-15 12 · Rel-16 14 · Rel-17 15 · Rel-18 15 · Rel-19 14, Heading 스타일 인식 이슈, 다섯 release 합 70건). RAN2 파싱 경고 전체는 106건 |
| ASN.1 | 9,681줄 감지됨, 섹션에 포함되나 본문 미저장 |
| 교차 TS 참조 | REFERENCES_SECTION 4,471건 중 다른 TS 를 가리키는 것은 532건(같은 release-키 Spec 안 3,939건, release 가 다른 간선 0). 많은 방향은 38.331→38.321 242 · 38.331→38.304 50 · 38.331→37.324 45 · 38.331→38.322 24 |
| Agenda UNKNOWN | 일부 Resolution의 Agenda가 파싱 안 되어 Resolution→CR→Section 경로에 영향 |

## 주요 데이터 수치

release-키 그래프(bolt://localhost:7688) 실측이다. Section · TSTable · TSFigure 는 release-키 Spec 59개(TS 14종)의 합이며 Spec Appendix A.1.3 의 release-aware baseline 과 같다.

| 항목 | 수량 |
|------|------|
| 전체 Section | 14,420 |
| 전체 TSTable | 900 |
| 전체 TSFigure | 1,969 |
| REFERENCES_SECTION | 4,471 |
| REFERENCES_SPEC | 2,539 |
| 계층 edges (HAS_SUB_SECTION) | 13,797 |
| HAS_SECTION | 623 |
| Void Section | 170 |
| release-키 Spec 별 최대 Section | 38.331 Rel-19 (1,499) |
| TS별 최대 CR | 38.331 (10,997) |
| 최대 CR 밀도 (CQ5-3) | 38.306 (2,883 CR / 절 번호 128 = 22.52) |

> 위 그래프 측정 기록의 Void Section 170개는 현행 Spec Appendix A.1.3 P3-R06의 기준값과 같다. 각 PC의 구축 결과는 해당 실행의 파서 요약과 대조한다.

> **주의** CQ5-3 의 분자(hub 에 MODIFIES 로 걸린 CR 수)는 모든 release 의 CR 을 센다. 그래서 분모도 hub 의 모든 release-키 Spec 에 걸린 Section 의 **서로 다른 절 번호 수**로 센다. 최신 release 의 Section 수만 쓰면 최신판 내용이 다른 TS 로 이관된 TS 가 밀도 1위가 된다(RAN3 38.463 Rel-17 이후 = 'See TS 37.483', Section 4개 → 868/4 = 217). RAN2 는 두 정의의 상위 5개가 같다. MODIFIES 로 CR 이 걸린 hub 중 release-키 Spec 이 없어 Section 이 0개인 hub 는 결과에서 빠진다.

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN2/phase-3/cq_test_dataset.json` | 테스트 데이터셋 (49개 CQ) |
| `logs/tsg/RAN/formal/RAN2/phase-3/cq_cypher_results.json` | Cypher 직접 검증 결과 |

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-1: TS Parsing](step1_ts_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [TS Structure Ontology Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-03-31 | CQ 데이터셋 설계 (5개 카테고리, 25개 CQ) |
| 2026-03-31 | Cypher 직접 검증 24/25 PASS |
| 2026-03-30 | CQ 보강 25→41개 (16개 추가: 구조탐색 6, 참조 3, CR 2, Resolution 2, 통합 3) |
| 2026-03-30 | CQ2-5 수정: 38.321→38.331 교차참조(0건)를 38.3→38.331(1건)으로 변경 |
| 2026-03-30 | Cypher 직접 검증 41/41 PASS (100%) |
| 2026-06-10 | release-aware Release Integrity R1~R6 (JSON-LD 계층) PASS. → Stage 5 Neo4j 파괴적 재적재 완료(release-키 Section 14,397, 게이트 6/6), CQ 49/49 PASS 재검증 완료. Qdrant 재적재는 §3.6 보류 |
| 2026-09-23 | R5 강화: `specVersion` 을 cover 에서 못 읽은 Spec 노드를 FAIL 로 판정(이전엔 검사 없음 또는 경고). 원인이던 cover 파일 선택(`ts_cover_metadata._find_doc` 가 `source` 슬롯만 보아 `.doc` 배포본의 `derived` 변환물을 놓침)을 본문 파서와 같은 두 슬롯 규칙으로 수정 |
| 2026-10-14 | CQ5-3 분모를 최신 release Section 수에서 모든 release 의 서로 다른 절 번호 수로 바꿈(분자가 모든 release 의 CR 이라 범위를 맞춤, 상위 5개는 같음). 49/49 PASS 재검증. 「주요 데이터 수치」 · 「알려진 한계」를 release-키 그래프 실측으로 갱신 |
| 2026-10-17 | 다른 문서 인용 읽기 규칙(`ts_citation`, [Step 1](step1_ts_parsing.md) 「교차 참조」 주의) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 3,799→4,471 · REFERENCES_SPEC 1,868→2,539, Section · 표 · 그림 · 계층은 그대로(구조 파일 60개 차이 0). 다른 TS 를 가리키는 절 간선 260→532. CQ 49/49 PASS |
