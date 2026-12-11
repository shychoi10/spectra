# Step-3: CQ Validation

## 개요

페르소나 기반 기본 45개와 Step 8 추가 8개, 합 53개 Competency Question(CQ, 데이터셋 v3.1)으로 RAN1 TS 구조 Knowledge Graph(Phase-3)를 검증한다. Direct Cypher 검증으로 데이터 정합성을 확인한다.

## release-aware 검증 계층

| 검증 계층 | 시점/도구 | 상태 |
|------|------|------|
| **Release Integrity (R1~R5, JSON-LD)** | Stage 4 — `validate_ts_jsonld.py` §10.1b | ✅ PASS |
| ↳ R1 sectionId에 release 토큰 포함 / R2 belongsToSpec release == sectionId release(cross-release 오염 0) / R3 specNumber 일치 / R4 cross-release 참조 누수 0 / R5 Spec `specInRelease`/`specRelease` 정합 + `specVersion` 이 cover 에서 읽힘(못 읽으면 FAIL) | | |
| **CQ 53개 Cypher (Neo4j)** | release-키 그래프 재적재 후 실행 | ✅ 53/53 PASS — 기본 45 + Step 8 추가 8 |

> R1~R5는 release-aware JSON-LD 산출물 자체의 무결성을 비파괴로 검증한다(통과). R6(referencesSpec)은 RAN1 generate가 `referencesSpec`를 산출하지 않아 RAN1 미적용. CQ 는 Neo4j 적재 그래프를 대상으로 하므로 release-키 재적재 뒤에 실행한다.

현행 실행기는 쿼리 결과에 guard 검사를 적용하고 결과 행이 있는 CQ를 PASS로 센다. 데이터셋이 선언한 추가 결과 조건도 guard로 확인한다. 전체 PASS이면 CLI 0, NO_DATA·FAIL·ERROR가 있으면 CLI 1이다. 집계 값의 의미는 질문의 기준과 함께 대조한다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 3-1 | CQ Cypher 검증 (53개, 기본 45 + Step 8 추가 8) | ✅ 완료 (53/53 PASS) |

## 기술 스택

| 구성 요소 | 선택 |
|-----------|------|
| Direct Cypher | Neo4j Python Driver |

## 기존 검증 결과

| 지표 | 결과 |
|------|------|
| 성공 (PASS) | 53개 (100%) |
| 데이터 없음 (NO_DATA) | 0개 (0%) |
| 실패 (FAIL) | 0개 (0%) |
| **쿼리 성공률** | **100%** |

## 기존 CQ 카테고리별 결과

| 카테고리 | 설명 | CQ 수 | 결과 |
|----------|------|--------|------|
| TS_구조탐색 | Section 계층 탐색, breadcrumb | 8 | 8/8 PASS |
| TS_참조분석 | 교차 TS 참조 분석 | 7 | 7/7 PASS |
| CR_TS_변경추적 | CR→Spec, clausesAffected | 8 | 8/8 PASS |
| Resolution_TS_의사결정 | Resolution→CR→Spec (CQ026 은 결정 본문의 TS 번호) | 7 | 7/7 PASS |
| 기술_키워드검색 | Section 제목 키워드 검색 | 7 | 7/7 PASS |
| 통합분석 | 회사 기여도, 릴리스 변경, 트렌드 | 8 | 8/8 PASS |
| CQ_Step8_* | entity 카운트 · definedInSection 정합 · Feature 관계 · disjointWith · granularity 분포 · 핵심 IE baseline · LTM cap · Feature parity | 8 | 8/8 PASS |
| **합계** | | **53** | **53/53 (100%)** |

> 주의: CQ026(38.213 관련 Agreement에서 TBD가 남아 있는 항목)은 결정 본문에 적힌 TS 번호 `38.213`으로 규격을 연결합니다(앞뒤가 숫자·점이 아닌 자리만 셉니다). 이 CQ는 해당 결의 시점의 TBD 표지를 조회하며, 현재 해소 여부는 후속 결정·CR·규격 원문과 대조합니다. CR 생성 전의 기술 결정은 Agreement → CR → Spec 경로만으로 찾기 어렵습니다. 파서가 다음 토론 항목까지 결정 본문에 포함하면 잘못된 번호와 TBD가 함께 섞일 수 있으므로, 결정 경계와 각 항목의 원문을 사용자 PC에서 확인합니다.


## CQ 데이터셋 설계

### 버전

v3.1 (기본 45개 + Step 8 추가 8개, 페르소나 중심 설계)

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
4. **키워드 검색** - Section 제목 기반 기술 키워드 검색
5. **내부 ID 사용 금지** - 자연어 기반 질문

### 질문 유형 예시

| 유형 | 예시 질문 |
|------|----------|
| 구조탐색 | "38.214의 Section 5.1.3은 어떤 하위 Section을 가지나?" |
| 참조분석 | "38.213이 가장 많이 참조하는 다른 TS Section은?" |
| 변경추적 | "38.211 Section 6.3.1을 수정하는 CR 목록은?" |
| 의사결정 | "MIMO 관련 Resolution이 참조하는 TS Section은?" |
| 키워드 | "positioning 키워드가 포함된 Section 목록은?" |

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN1/phase-3/validation/01_validate_cq_cypher.py` | CQ Cypher 검증 | 1번째 |

현행 검증은 위 Direct Cypher 실행기를 사용한다. 모델 실행 범위는 [AGENTS.md](../../../../../../AGENTS.md) §1.2를 따른다.

## 실행 방법

```bash
# 1. CQ Cypher 검증
python3 scripts/tsg/RAN/formal/RAN1/phase-3/validation/01_validate_cq_cypher.py

```

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN1/phase-3/cq_test_dataset.json` | 테스트 데이터셋 v3.1 (기본 45개 + Step 8 추가 8개, 53개 CQ. 파일의 `metadata.total_cqs` 는 기본 45 그대로) |
| `logs/tsg/RAN/formal/RAN1/phase-3/cq_cypher_results.json` | Cypher 직접 검증 결과 |

## 관련 문서

- [Phase-3 README](README.md)
- [Step-1: TS Parsing](step1_ts_parsing.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [TS Structure Ontology Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-01-31 | CQ 데이터셋 v3.0 설계 (6개 카테고리, 45개 CQ) |
| 2026-01-31 | Direct Cypher 검증 45/45 PASS (100%) |
| 2026-06-10 | release-aware Release Integrity R1~R5(JSON-LD 계층) PASS. R6는 RAN1 미적용(referencesSpec 미산출). → Stage 5 Neo4j 파괴적 재적재 완료(release-키 Section 3,942, 게이트 5/5), CQ 53/53 PASS 재검증 완료. Qdrant 재적재는 §3.6 보류 |
| 2026-09-23 | R5 강화: `specVersion` 을 cover 에서 못 읽은 Spec 노드를 FAIL 로 판정(이전엔 검사 없음 또는 경고). 원인이던 cover 파일 선택(`ts_cover_metadata._find_doc` 가 `source` 슬롯만 보아 `.doc` 배포본의 `derived` 변환물을 놓침)을 본문 파서와 같은 두 슬롯 규칙으로 수정 |
| 2026-10-14 | CQ013(TS별 참조 밀도) 교정: OPTIONAL MATCH 뒤 `count(*)` 가 참조 0건인 TS 에서도 null 행을 세어 1 을 돌려주던 것을 `count(src)` 로 바꿈(38.201 1 → 0), sectionId 문자열 접두 비교를 `BELONGS_TO_SPEC` 관계로 바꿈(접두는 `38.101` 이 `38.101-1` 의 절까지 잡을 수 있다; 현재 RAN1 결과는 그대로). CQ012(38.213 상호 참조 쌍)도 같은 접두 비교를 관계로 바꾸고, 다섯 release 의 같은 쌍이 겹쳐 106행(서로 다른 쌍 29개) 중 정렬 없는 20행을 돌려주던 것을 다른 release-키 CQ 처럼 최신 release 하나로 좁히고 절 번호로 정렬함. 53/53 PASS 재검증 |
