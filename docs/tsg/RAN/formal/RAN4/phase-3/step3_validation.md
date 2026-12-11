# Step-3: CQ Validation

## 개요

Spec §4에 정의된 41개 CQ(CQ1~CQ5)와 Step 8 추가 8개, 합 49개 CQ를 Cypher 쿼리로 변환하여 RAN4 Neo4j(port 7690)에서 실행한다. TS 구조 탐색, TS 간 참조, CR→TS/Resolution→TS 연결을 검증한다.

## 🔴 release-aware 검증 계층

| 검증 계층 | 시점/도구 | 상태 |
|------|------|------|
| **Release Integrity (R1~R6, 파서 JSON)** | Stage 4 — `validate_release_integrity.py` (파서 JSON 직접 검사) | ✅ PASS |
| ↳ R1 sectionId에 release 토큰(`-Rel-NN-`) 포함 / R2 belongsToSpec release == sectionId release(cross-release 오염 0) / R3 specNumber 일치 / R4 cross-release 참조 누수 0 / R5 Spec `specInRelease`/`specRelease` 정합 + `specVersion` 이 cover 에서 읽힘(못 읽으면 FAIL) / R6 referencesSpec 동일-release Spec 노드 존재(RAN4 referencesSpec 보유 → R1~R6 전부 사용) | | |
| **CQ 49개 Cypher (Neo4j)** | release-키 그래프 재적재 후 실행 | ✅ 49/49 PASS (기본 41 + Step 8 추가 8) |

> RAN4는 중간 JSON-LD가 없으므로, R1~R6은 release-aware **파서 JSON**(`ts_{spec}_{release}.json`) 자체의 무결성을 비파괴로 검증한다(106 spec-release / 28 spec 전수 PASS; cross-release 오염 0, 참조 누수 0; 초기 검사에서는 cross-spec 참조 24건을 동일 release 내에서 해소했으며, 후속 재파싱의 다른 TS 절 참조 9,018건은 아래 변경 이력에 기록). CQ 는 Neo4j 적재 그래프를 대상으로 하므로 release-키 재적재(Stage 5) 뒤에 실행한다. 기본 41개와 Step 8 추가 8개, 합 49개다.

## 결과 요약

아래는 저장된 검증 결과다. 각 PC의 입력과 적재 범위는 해당 실행의 검사 결과로 확인한다.

| 상태 | 수 |
|------|-----|
| ✅ PASS | **49** |
| ⚠️ WARN | 0 |
| ❌ FAIL | 0 |
| 💥 ERROR | 0 |
| **합계** | **49 (100%)** |

## CQ 그룹별 결과

| 그룹 | CQ 수 | PASS | 설명 |
|------|-------|------|------|
| **CQ1. TS 구조 탐색** | 16 | 16 | Section 계층, Table/Figure 포함 관계, 키워드 검색, 레벨별 집계 |
| **CQ2. TS 간 참조 분석** | 8 | 8 | REFERENCES_SECTION, REFERENCES_SPEC, Top N 분석 |
| **CQ3. CR → TS 연결** | 8 | 8 | CR→Spec MODIFIES, 회사/WorkItem/Release 필터 |
| **CQ4. Resolution → TS 연결** | 4 | 4 | Resolution→CR→Spec 경로 |
| **CQ5. 통합 분석** | 5 | 5 | 총계, 회사별 기여, Release별 변경 |
| **P3-S8. Step 8** | 8 | 8 | entity 카운트 · definedInSection 정합 · Feature 관계 · disjointWith · granularity 분포 · 핵심 IE baseline · LTM cap · Feature parity |
| **합계** | **49** | **49** | |

## 개별 CQ 결과

### CQ1. TS 구조 탐색 (16/16 PASS)

| CQ | 질문 | 결과 |
|----|------|------|
| CQ1-1 | 38.133의 Section 목록 | ✅ 25 rows |
| CQ1-2 | 38.133-10.1의 하위 Section | ✅ 25 rows |
| CQ1-3 | 38.133-10.1.1 상위 계층 경로 | ✅ 2 rows (breadcrumb) |
| CQ1-4 | 38.133 레벨 1 Section | ✅ 80 rows |
| CQ1-5 | 38.133-9.2.5.1 포함 Table | ✅ 25 rows |
| CQ1-6 | 38.141-2-J.3 포함 Figure | ✅ 9 rows |
| CQ1-7 | Table 38.101-1-T5.2-1의 Section | ✅ 1 row |
| CQ1-8 | 38.101-1의 Table 목록 | ✅ 25 rows |
| CQ1-9 | 38.133에서 'measurement' 제목 포함 | ✅ 25 rows |
| CQ1-10 | Table 번호 '4.3-1'로 TS/Section 찾기 | ✅ 10 rows |
| CQ1-11 | 38.104의 레벨 2 Section | ✅ 25 rows |
| CQ1-12 | 38.101-1-6의 하위 Section | ✅ 25 rows |
| CQ1-13 | 38.133의 Void Section | ✅ 25 rows |
| CQ1-14 | 38.101-4-A.3.2.2.2 Table 수 | ✅ 1 row (Rel-19, 47 tables) |
| CQ1-15 | 38.133 레벨 3 Section | ✅ 25 rows |
| CQ1-16 | RAN4 Spec별 Section 수 Top 5 | ✅ 5 rows |

### CQ2. TS 간 참조 분석 (8/8 PASS)

| CQ | 질문 | 결과 |
|----|------|------|
| CQ2-1 | 38.101-1-3.2가 참조하는 다른 TS Section | ✅ 4 rows |
| CQ2-2 | 38.133-7.1.2를 참조하는 Section | ✅ 25 rows |
| CQ2-3 | 가장 많이 참조되는 Section Top 10 | ✅ 10 rows |
| CQ2-4 | 가장 많이 참조하는 출발 Section Top 10 | ✅ 10 rows |
| CQ2-5 | TS 간 참조 쌍 Top 10 | ✅ 10 rows |
| CQ2-6 | 38.101-1이 참조하는 Spec Top 5 | ✅ 4 rows |
| CQ2-7 | Spec 간 REFERENCES_SPEC 쌍 Top 10 | ✅ 10 rows |
| CQ2-8 | 38.133 내부 자기 참조 | ✅ 1 row |

### CQ3. CR → TS 연결 (8/8 PASS)

| CQ | 질문 | 결과 |
|----|------|------|
| CQ3-1 | 특정 CR의 수정 TS | ✅ 1 row |
| CQ3-2 | 38.133 수정 CR + Section 구조 | ✅ 1 row |
| CQ3-3 | 38.133 수정 CR 목록 | ✅ 10 rows |
| CQ3-4 | clausesAffected '4.2' 포함 CR | ✅ 10 rows |
| CQ3-5 | WorkItem 'NR_newRAT-Perf' 관련 CR 수정 TS | ✅ 10 rows |
| CQ3-6 | Huawei의 38.133 CR 수 | ✅ 1 row |
| CQ3-7 | 38.133 수정 회사 Top 10 | ✅ 10 rows |
| CQ3-8 | Rel-18 38.133 수정 CR 수 | ✅ 1 row |

### CQ4. Resolution → TS 연결 (4/4 PASS)

| CQ | 질문 | 결과 |
|----|------|------|
| CQ4-1 | Resolution→CR→38.101-1 목록 | ✅ 10 rows |
| CQ4-2 | 38.133 수정 Resolution 수 | ✅ 1 row |
| CQ4-3 | RAN4#111 PRESENTED → 38.133 수정 CR | ✅ 1 row |
| CQ4-4 | WorkItem 'NR_newRAT-Perf' Resolution → TS | ✅ 1 row |

> 주의: CQ4-1 의 Spec 은 Resolution→CR→Spec 쌍이 가장 많은 Spec 으로 고른다(동률이면 specNumber 오름차순). Resolution 본문이 회의 보고서 한 단락으로 바르게 잘린 뒤에는 38.133 쌍이 6개(Resolution 3개)뿐이고, 예전에 10행을 채우던 나머지는 여러 Agreement 가 한 덩어리로 붙은 본문(예: AGR-93-7.5.4.4-001 의 1,029개 참조)에서 나온 것이었다. 38.101-1 은 쌍 10개이고, 당시 검토에서는 10행 각각의 결정 본문에 적힌 CR 번호와 연결 대상의 일치를 확인했다. CQ4-4 는 1행(38.133, Resolution 1개)이다. 이 WorkItem 의 CR 6,348건이 Spec 12개 이상을 수정하지만, CR 번호를 본문에 직접 적은 Resolution 은 AGR-90bis-6.11-003 하나뿐이고 그 본문의 표가 든 CR 4건(R4-1904354 ~ R4-1904357)이 모두 38.133 을 수정한다. 예전 10행이 어느 Resolution 에서 나왔는지는 옛 그래프가 남아 있지 않아 다시 세지 못했다.

### CQ5. 통합 분석 (5/5 PASS)

| CQ | 질문 | 결과 |
|----|------|------|
| CQ5-1 | 38.133 전체 변경 CR 수 | ✅ 1 row |
| CQ5-2 | Huawei TS별 CR 기여 Top 5 | ✅ 5 rows |
| CQ5-3 | Rel-18 변경 TS 목록 Top 10 | ✅ 10 rows |
| CQ5-4 | RAN4 TS별 CR 수 Top 10 (Section 수 포함) | ✅ 10 rows |
| CQ5-5 | Rel-18 38.133 Resolution 연결 CR | ✅ 1 row |

## 실행 환경

- Neo4j: `bolt://localhost:7690` (컨테이너 `neo4j-tdoc-ran4`)
- 인증: `neo4j` / `.env` 의 `NEO4J_PASSWORD`
- 데이터: Section 22,374 + TSTable 13,190 + TSFigure 854 + 기존 Phase-1~2 KG (⏸️ **재적재 이전 latest-only historical 기록**; release-aware 재적재 완료, release-키 Section 77,895)

## PASS 판정 규칙

| 상태 | 조건 |
|------|------|
| ✅ PASS | `row_count >= expected_min_rows`이고 `guard_defects`가 비어 있음 |
| ⚠️ WARN | `0 < row_count < expected_min_rows` |
| ❌ FAIL | 행 수 기준을 충족하지 못하고 결과가 없거나, `guard_defects`가 있음 |
| 💥 ERROR | Cypher 실행 오류 |

guard는 식별자·스키마·규격 신원 및 CQ에 선언된 `nonzero_columns`·`nonnull_columns`를 검사한다. 집계값 0의 해석은 [Phase-3 안내의 CQ 설명](README.md#cq-검증-결과)을 따른다.

## 스크립트 & 실행

```bash
python scripts/tsg/RAN/formal/RAN4/phase-3/validation/01_validate_cq_cypher.py
```

## 입출력 경로

```
입력:  logs/tsg/RAN/formal/RAN4/phase-3/cq_test_dataset.json (49 CQ)
출력:  logs/tsg/RAN/formal/RAN4/phase-3/cq_cypher_results.json
```

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-1: TS Parsing](step1_ts_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [TS Structure Ontology Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-06-10 | release-aware 전환: release별 final 버전 파싱(파서 JSON 직접 SSoT), sectionId에 release 토큰 포함, Spec 노드 spec×release 분리, specInRelease/specRelease 추가, validate_release_integrity.py 도입. Neo4j 재적재는 보류 |
| 2026-09-23 | R5 강화: `specVersion` 을 cover 에서 못 읽은 Spec 노드를 FAIL 로 판정(이전엔 검사 없음 또는 경고). 원인이던 cover 파일 선택(`ts_cover_metadata._find_doc` 가 `source` 슬롯만 보아 `.doc` 배포본의 `derived` 변환물을 놓침)을 본문 파서와 같은 두 슬롯 규칙으로 수정 |
| 2026-10-17 | 다른 문서 인용 읽기(`ts_citation`: 머리말과 문서 사이 괄호 · 절 번호 뒤 참고문헌 번호 · 끝 마디 글자 · 나열과 범위) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 40,164→61,629(더한 간선 21,650 · 뺀 간선 185, 뺀 간선은 참고문헌 번호가 가리키는 다른 문서의 절을 자기 TS 의 절로 잘못 이은 것) · REFERENCES_SPEC 6,482→8,864, Section · 표 · 그림 · 계층은 그대로(구조 파일 107개 차이 0). 다른 TS 를 가리키는 절 간선 6,418→9,018, release 가 다른 간선 0. CQ 49/49 PASS |
