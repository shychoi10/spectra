# Step-2: Database Construction

## 개요

Step-1에서 생성한 RAN1 TDoc Ontology (TBox + ABox)를 Neo4j에 적재하고 CQ 25개를 Cypher 쿼리로 검증한다.

아래 완료 표시·환경·집계·쿼리 시간은 각 구축·검증 시점의 기록이다. 현행 실행은 마지막 실행 방법을 따르고, 입력 범위와 실행 로그를 함께 확인한다.

## Stage 구조

| Stage | 내용 | 산출물 | 상태 |
|----------|------|--------|------|
| 2-1: Neo4j 적재 (n10s) | neosemantics 플러그인 사용 | 결과 A | ✅ 완료 |
| 2-2: Neo4j 적재 (Cypher) | APOC + 직접 Cypher | 결과 B | ✅ 완료 |
| 2-3: 적재 방식 비교/선택 | 두 방식 비교, 최종 선택 | 본문의 비교 결과 | ✅ 완료 |
| 2-4: CQ 25개 검증 | Cypher 쿼리 작성/실행 | `cq_cypher_results.json` | ✅ 완료 |

---

## Stage 2-1: Neo4j 적재 (n10s) ✅

### 환경

- Neo4j 5.26.0 + APOC + n10s (neosemantics)
- Docker Compose로 실행
- 힙 메모리: 4GB

### 결과

| 항목 | 값 |
|------|-----|
| 적재 시간 | 8.70초 |
| 노드 수 | 125,542 |
| 관계 수 | 96 (스키마 관계만) |
| 트리플 로드 | 1,734,449 |

### 문제점

- JSON-LD의 참조(URI 문자열)가 관계로 변환되지 않음
- 모든 속성이 배열로 저장됨 (`["value"]`)
- 실제 그래프 탐색에 부적합

---

## Stage 2-2: Neo4j 적재 (직접 Cypher) ✅

### 환경

- Neo4j 5.26.0 + APOC
- Docker Compose로 실행
- 힙 메모리: 2GB

### 결과

| 항목 | 값 | 비고 |
|------|-----|------|
| 적재 시간 | ~10초 | |
| 노드 수 | 125,478 (Phase-1 시점) | 당시 JSON-LD 125,480에서 참조 클래스 2건 MERGE 중복 병합. 후속 스냅샷은 [README](README.md) 「주요 수치」 |
| 관계 수 | 728,008 (Phase-1 시점) | 후속 스냅샷은 [README](README.md) 「주요 수치」 |

### 관계 통계 (수정 후)

| 관계 타입 | 수 | 비고 |
|----------|------|------|
| SUBMITTED_BY | 152,915 | |
| PRESENTED_AT | 123,677 | |
| BELONGS_TO | 123,677 | |
| HAS_CONTACT | 123,677 | |
| TARGET_RELEASE | 82,626 | |
| RELATED_TO | 78,101 | |
| IS_REVISION_OF | 11,243 | |
| REVISED_TO | 11,092 | **신규** |
| MODIFIES | 10,544 | |
| SENT_TO | 7,598 | |
| ORIGINATED_FROM | 3,316 | **신규** |
| CC_TO | 2,956 | |
| REPLY_TO | 423 | **신규** |
| REPLY_IN | 423 | **신규** (Spec §7 역관계: replyTo ↔ replyIn) |
| **총계** | **728,008** | +15,254 |

위 관계별 수를 합하면 732,268개로, 당시 표의 총계 728,008개와 차이가 있다. 원래 집계값을 보존하며, 현재 총계는 동일 실행에서 관계별 수와 합계를 함께 산출해 대조한다.

「역관계 보완 기록」 역관계 쌍(isRevisionOf ↔ revisedTo, replyTo ↔ replyIn)은 JSON-LD 가 한쪽만 선언한 경우가 많다. 적재기 `01_load_kg.py` 의 4.16 단계가 빠진 쪽 간선을 만들고, 4.17 의 선언 밖 간선 되찾기는 이 네 쌍에 한해 도착 노드의 역선언도 근거로 인정한다. 이 단계가 없던 동안 라이브 DB 는 REPLY_TO 434 · REPLY_IN 39, IS_REVISION_OF 중 짝 없는 155 건으로 어긋나 있었다. 보완 뒤 실측은 REPLY_TO = REPLY_IN = 466, REVISED_TO = IS_REVISION_OF = 11,433 이고 짝 없는 간선은 0 이었다(phase-1 CQ 25/25 PASS). 후속 기록은 REPLY_TO = REPLY_IN = 503, REVISED_TO = IS_REVISION_OF = 11,433 이며 네 방향의 짝 없는 간선은 0이었다. 각 수치는 해당 점검 당시 스냅샷이고, 위 표는 Phase-1 시점 값이다.

---

## Stage 2-3: 적재 방식 비교/선택 ✅

### 비교 결과

| 항목 | n10s | Cypher | 승자 |
|------|------|--------|------|
| 적재 시간 | 8.70s | 14.19s | n10s |
| 노드 수 | 125,542 | 125,478 | 동등 |
| 관계 수 | 96 | 712,754 ¹ | **Cypher** |
| CQ 지원 | ❌ | ✅ | **Cypher** |

> ¹ 초기 비교 시점 수치. 그 뒤 REVISED_TO, ORIGINATED_FROM, REPLY_TO, REPLY_IN 을 더해 Phase-1 시점에 728,008개가 됐다.

### 최종 선택: **직접 Cypher**

**이유**:
1. CQ 25개가 관계 탐색 기반
2. 쿼리 성능 최적화 가능
3. Neo4j의 그래프 의미론 활용

---

## Stage 2-4: CQ 25개 Cypher 쿼리 검증 ✅

### 검증 결과

| 구분 | 개수 |
|------|------|
| ✅ Passed | 25 |
| ⚠️ Warning | 0 |
| ❌ Failed | 0 |

**평균 쿼리 시간**: 143.0ms

「주의」 의제 번호로 기고문을 고르는 CQ1-2 · CQ3-2 · CQ4-3 은 두 가지를 지킨다.

- 의제 번호의 뜻은 회의마다 다르므로 질문의 괄호 설명은 그 회의의 `agendaDescription` 에서 옮긴다. RAN1#121 에서 AI/ML 은 9.1 이고 9.2 는 NR MIMO Phase 5 다. RAN1#120 의 8.1 은 Rel-18 유지보수(Maintenance on Rel-18 work items)이고 coverage 의제가 아니다. 예전 데이터셋은 이 두 자리의 설명을 실제 의제와 다르게 적어 질문과 결과가 어긋났다.
- 의제 일치는 `a.agendaNumber = 'X' OR a.agendaNumber STARTS WITH 'X.'` 로 쓴다(그 번호와 하위 번호). 접두 일치 `STARTS WITH 'X'` 만 쓰면 RAN1#121 의 9.1 이 9.10 ~ 9.15.x(XR · NTN · 다중 반송파 · UE features 등)까지 끌어온다.

### CQ별 결과 요약

아래 결과는 당시 검증 쿼리의 반환값·집계값이다. 질문에 특정 회의·회사 등의 조건을 적용한 사용자 조회 건수는 실제 쿼리 매개변수와 함께 해석한다.

| CQ# | 설명 | 결과 | 시간 |
|-----|------|------|------|
| CQ1 | 특정 회의에서 특정 Work Item 관련 Tdoc | 78,101 | 113ms |
| CQ2 | 특정 회의에서 특정 Agenda Item 관련 Tdoc | 123,677 | 107ms |
| CQ3 | 특정 회사가 제출한 Tdoc | 121,295 | 94ms |
| CQ4 | 특정 Release에서 논의된 Tdoc | 82,626 | 28ms |
| CQ5 | 승인/합의된 Tdoc | 5,447 | 54ms |
| CQ6 | Tdoc의 Status | 123,677 | 33ms |
| CQ7 | Tdoc의 목적(For) | 98,885 | 33ms |
| CQ8 | Tdoc의 담당자(Contact) | 982 | 33ms |
| CQ9 | Agenda 목록 | 1,335 | 30ms |
| CQ10 | Tdoc의 revision 체인 | 11,243 | 44ms |
| CQ11 | LS 발신/수신 정보 | 7,598 | 19ms |
| CQ12 | LS Reply 관계 | 3,236 | 43ms |
| CQ13 | CR이 수정하는 Spec | 10,544 | 18ms |
| CQ14 | CR 카테고리/영향 범위 | 9,396 | 42ms |
| CQ15 | 연기된 Tdoc | 318 | 37ms |
| CQ16 | 들어온 LS 목록 | 1,844 | 78ms |
| CQ17 | 회사별 Work Item 기고 | 92,687 | 70ms |
| CQ18 | Agenda별 회사 기고 | 216 | 95ms |
| CQ19 | Work Item별 회사 기고 수 | 5 rows | 102ms |
| CQ20 | 회사별 채택율 | 5 rows | 147ms |
| CQ21 | 같은 Agenda의 다른 회사 기고 | 69M+ | 1,863ms |
| CQ22 | 회사별 주력 기술 영역 | 10 rows | 120ms |
| CQ23 | 여러 회의에 걸친 기고 | 10 rows | 146ms |
| CQ24 | 회의별 기고 결과 요약 | 10 rows | 165ms |
| CQ25 | 미결(not treated) Tdoc | 53,884 | 63ms |

---

## 환경 설정

### Docker Compose

정본 = `scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/docker-compose.yml`(컨테이너 `neo4j-tdoc` · Bolt 7687 · HTTP 7474). 비밀번호는 저장소 루트 `.env` 의 `NEO4J_PASSWORD` 를 `--env-file` 로 받아 쓰고, 비어 있으면 compose 가 띄우지 않고 멈춘다.

### 실행 방법

아래 정지 명령은 이번 작업에서 시작한 컨테이너에만 적용한다. 기존 공유 인스턴스는 사용 전의 실행 상태를 유지한다.

```bash
# 시작
cd scripts/tsg/RAN/formal/RAN1/phase-1/neo4j
docker compose --env-file ../../../../../../../.env up -d

# 데이터 적재
python3 01_load_kg.py

# CQ 검증 (스크립트가 리포 루트를 스스로 찾으므로 cwd 무관)
python3 ../validation/01_validate_cq_cypher.py

# 이번 작업에서 시작한 Neo4j 정지: 최대 60초 동안 정상 종료를 기다린다
docker compose --env-file ../../../../../../../.env stop -t 60
docker inspect --format '{{json .State}}' neo4j-tdoc
```

정지 후 종료 로그와 위 상태를 함께 확인한다. 종료 코드 137이면 `OOMKilled` 값과 종료 로그를 대조해 메모리 부족인지 정지 유예 초과인지 구분한다. 컨테이너와 데이터 볼륨은 다음 실행에 재사용한다.

---

## 파일 구조

```
scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/
├── docker-compose.yml          # Neo4j 환경
└── 01_load_kg.py             # Cypher 적재 스크립트 (최종 선택)

scripts/tsg/RAN/formal/RAN1/phase-1/validation/
└── 01_validate_cq_cypher.py   # 참조 CQ Cypher 검증

logs/tsg/RAN/formal/RAN1/phase-1
├── VALIDATION_REPORT.md       # JSON-LD 검증 리포트 (jsonld/04_validation.py)
├── cq_test_dataset.json       # CQ 데이터셋
└── cq_cypher_results.json     # Cypher 실행 결과 (Stage 2-4 근거)
```

---

## 관련 문서

- [Phase-1 Overview](README.md)
- [Step-1: Ontology 구축](step1_ontology.md)
- [TDoc Ontology Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md)
