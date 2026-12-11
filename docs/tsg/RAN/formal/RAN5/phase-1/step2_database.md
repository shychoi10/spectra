# Step-2: Database 구축

## 개요

Step-1 에서 만든 RAN5 Phase-1 JSON-LD 인스턴스를 Neo4j 에 적재한다.

## 환경

| 항목 | 값 |
|------|-----|
| Neo4j | 5.26.0 + APOC |
| 컨테이너 | `neo4j-tdoc-ran5` |
| HTTP 포트 | 7478 |
| Bolt 포트 | 7691 (`bolt://localhost:7691`) |
| 인증 | `neo4j` / 저장소 루트 `.env` 의 `NEO4J_PASSWORD` |
| 데이터 볼륨 | `neo4j-ran5_neo4j-ran5-data` (compose 선언 이름 `neo4j-ran5-data`) |

설정의 정본은 `scripts/tsg/RAN/formal/RAN5/phase-1/neo4j/docker-compose.yml` 이다. 힙 메모리는 따로 정하지 않아 Neo4j 기본값을 쓴다.

## 적재 방식

`neo4j/01_load_kg.py` 가 JSON-LD 9개를 Cypher `MERGE` 로 적재한다. 파일은 컨테이너에 읽기 전용으로 마운트한 출력 폴더에서 `apoc.load.json` 으로 읽는다(`JSONLD_BASE`). 노드 레이블은 `Tdoc` · `Meeting` · `AgendaItem` · `WorkItem` · `Contact` · `Spec` · `Company` · `WorkingGroup` · `Release` 이고, JSON-LD 의 `@type` 이 `tdoc:CR` 이면 `CR`, `tdoc:LS` 이면 `LS` 레이블을 함께 단다.

## 적재 결과

아래 수는 원문 보완 전 RAN5 Neo4j 측정값을 보존한 기준선이다. 원문 7건 보완과 현행 정합화 범위는 [README의 원문 보완과 신원 검증](README.md#원문-보완과-신원-검증)을 따른다. 같은 DB 에 Phase-2~5 적재와 Phase-10/11 증분 적재가 쌓이므로 Phase-1 만의 값이 아니다. Phase-1 JSON-LD 의 수는 [step1_ontology.md](step1_ontology.md) 와 README 「엑셀 기준선 수치」에 있다.

| 항목 | 값 |
|------|-----|
| 노드 수 | 247,121 |
| 관계 수 | 1,488,988 |

### Phase-1 노드 수 by label

| Label | 수 | 비고 |
|-------|-----|------|
| Tdoc | 65,375 | JSON-LD 와 같다 |
| AgendaItem | 9,248 | JSON-LD 9,246 + `phase-2-backfill` 2 |
| Contact | 327 | |
| WorkItem | 407 | |
| Company | 188 | |
| WorkingGroup | 152 | |
| Spec | 169 | 허브 93 = JSON-LD 77 + Phase-4 동적 16, release 키 변형 76 |
| Meeting | 37 | |
| Release | 13 | |

Tdoc 은 JSON-LD 와 같은 65,375개이고, `phase-6-backfill` 노드는 없다. 이 밖에 `Tdoc` 레이블 없이 `CR` 레이블만 단 `phase-4-backfill` 노드가 3,585개 있다. Phase-1 TDoc List 에 없는 CR 이라 Phase-4 가 만든 것이다([Phase-4 README](../phase-4/README.md)). 예전 적재에는 그 가운데 3개(`R5-192448` · `R5-198137` · `R5-200241`)가 TDoc List 에서 type 이 `discussion` 인 Phase-1 Tdoc 과 번호가 같아 같은 번호의 노드가 두 개였다. 지금 적재는 이 셋을 흡수해, backfill 노드와 번호가 같은 `:Tdoc` 노드는 없다([Phase-4 step2_neo4j_loading.md](../phase-4/step2_neo4j_loading.md) 7절). JSON-LD 보다 많은 다른 레이블의 수도 뒤 Phase 의 적재가 더한 것이다.

### Phase-1 관계 수 by type

| 관계 타입 | 수 | 비고 |
|----------|------|------|
| SUBMITTED_BY | 87,869 | |
| RELATED_TO | 76,128 | |
| PRESENTED_AT | 65,375 | Tdoc 마다 하나 |
| BELONGS_TO | 63,396 | |
| TARGET_RELEASE | 61,224 | |
| HAS_CONTACT | 60,519 | |
| MODIFIES | 59,672 | CR 노드마다 하나 (JSON-LD 의 CR 56,087 + `phase-4-backfill` 3,585) |
| IS_REVISION_OF | 18,359 | |
| REVISED_TO | 18,359 | |
| SENT_TO | 432 | |
| CC_TO | 243 | |
| ORIGINATED_FROM | 191 | |
| REPLY_TO | 69 | |
| REPLY_IN | 69 | |
| ORIGINAL_LS | 0 | 당시 `originalLS` 279개는 다른 WG 문서 211개와 3GPP 밖 문서 68개를 가리킴 |

`replyTo` 155개 · `replyIn` 24개 가운데 대상이 RAN5 KG 에 있는 것만 관계가 된다. 나머지는 다른 WG 의 LS 를 가리킨다.

### 다중값 관계 처리

적재기는 `revisedTo` · `replyTo` 를 다중값으로 처리한다(`CASE WHEN ... IS :: LIST<ANY>` + `UNWIND`).

| 관계 | 다중 관계 TDoc 수 |
|------|-----------------|
| REVISED_TO | 6건 |
| REPLY_TO | 0건 |

JSON-LD 에서 `replyTo` 가 둘 이상인 TDoc 은 29건이지만, 대상이 둘 이상 RAN5 KG 에 있는 TDoc 은 없다.

### 필수 관계 검증

| 관계 | 누락 | 까닭 |
|------|------|------|
| PRESENTED_AT | 0 | |
| BELONGS_TO | 1,979 | JSON-LD 에서 `belongsTo` 가 빈 TDoc 1,979건(CR 1,739 · Tdoc 225 · LS 15) |
| HAS_CONTACT | 4,856 | JSON-LD 에서 `hasContact` 가 빈 TDoc 4,856건(CR 4,400 · Tdoc 413 · LS 43) |
| MODIFIES (CR) | 0 | JSON-LD 의 CR 56,087건과 `phase-4-backfill` CR 노드 3,585개 모두 `MODIFIES` 가 있다 |

## 실행 방법

아래 명령은 저장소 루트에서 실행합니다. 괄호 안에서만 디렉터리를 바꾸므로,
뒤의 CQ 검증 명령도 같은 터미널에서 이어 실행할 수 있습니다.

```bash
(
# Neo4j 기동
cd scripts/tsg/RAN/formal/RAN5/phase-1/neo4j || exit 1
docker compose --env-file ../../../../../../../.env up -d || exit 1

# KG 적재 (하위 셸의 neo4j/ 디렉터리에서 실행)
python3 01_load_kg.py
)
```

## CQ 검증

RAN5 는 RAN1 · RAN2 처럼 CQ 검증을 Step-2 에서 한다. CQ 데이터셋의 Cypher 25개를 RAN5 Neo4j(`bolt://localhost:7691`)에 직접 실행한다.

### 파일 경로

- 질문 데이터셋: `logs/tsg/RAN/formal/RAN5/phase-1/cq_test_dataset.json`
- 실행 결과: `logs/tsg/RAN/formal/RAN5/phase-1/cq_cypher_results.json`
- 실행 스크립트: `scripts/tsg/RAN/formal/RAN5/phase-1/validation/01_validate_cq_cypher.py`
- 질의 참조 검사: `scripts/tsg/RAN/formal/common/cq_anchor_guard.py`

### 판정 기준

CQ 마다 질의를 실행해 행 수를 센다. 기준 행 수는 데이터셋의 `expected_min_rows` 이고, 없으면 1 이다.

| 판정 | 조건 |
|------|------|
| PASS | 행 수가 기준 이상이며 공통 질의 계약·반환 열 검사를 통과한다(기준이 0이면 행 수 0개도 허용) |
| WARN | 행이 1개 이상이지만 기준보다 적다 |
| FAIL | 기준이 1 이상인데 행이 0개다, 또는 공통 질의 계약·선언한 반환 열 검사에 결함이 있다 |
| ERROR | 질의가 예외를 낸다 |

질의 참조 검사(`cq_anchor_guard`)는 질의에 명시된 식별자(회의 번호, TDoc 번호, 릴리스 이름 등)가 KG에 있는지,
사용한 레이블·관계·속성 이름이 KG 스키마에 있는지 확인하며, Spec 신원·문서 역할·승인 근거 등 공통 질의 계약도 적용한다. `nonnull_columns`를 선언하면 모든 반환 행에서 해당 열이 있고 값이 null이 아닌지 확인한다. `nonzero_columns`를 선언하면 해당 열이 결과에 있고 적어도 한 행에서 참으로 평가되는 값이 있는지 확인한다. 결함이 있으면 행 수와 관계없이 FAIL이다.
25개가 모두 PASS일 때만 종료 코드가 0이다(WARN도 0이 아니다).

### 검증 결과

| 구분 | 값 |
|------|-----|
| 총 CQ | 25 |
| PASS | 25 |
| WARN | 0 |
| FAIL | 0 |
| ERROR | 0 |

결과 파일에는 `summary` · `total` · `results` 만 있고 실행 시각 · Neo4j 주소 · 데이터셋 해시는 없다. 당시 결과 파일을 쓰지 않은 재실행에서도 25개가 모두 PASS였다는 관측이 기록돼 있다. 현재 상태는 같은 입력과 선택된 연결로 다시 검증해 확인한다.

### 데이터셋의 구성

데이터셋의 질문은 7개 묶음이다: CQ1-1~1-5, CQ2-1~2-3, CQ3-1~3-3, CQ4-1~4-2, CQ5-1~5-5, CQ6-1~6-5, CQ7-1~7-2. 질문마다 `category` 칸은 없다.

이 데이터셋은 [Spec](design-spec/tdoc_ontology_specs%28Tdoc_list%29.md) Step 1 §3 의 CQ 25개(CQ1-1~1-9, CQ2-1~2-7, CQ3-1~3-6, CQ4-1~4-3)와 번호도 질문도 다르다. 그래서 25/25 PASS 는 Spec 의 CQ 가 아니라 당시 데이터셋의 질의가 당시 KG에서 기준 행 수를 채웠다는 뜻이다.

CQ1-3(특정 CR 의 상세)과 CQ4-1(특정 Tdoc 의 revision 체인)의 「특정」은 데이터에서 하나를 고른다: Spec 을 고치는 CR, revision 을 가진 Tdoc 중 `tdocNumber` 가 가장 큰 것. 번호 접두(`R5-255`)로 고르면 해당 번호대가 바뀔 때 결과가 비고, 정렬 없는 `LIMIT` 은 실행마다 다른 문서를 돌려준다.

데이터셋의 질의에는 다음 한계가 있다.

- CQ2-1 · CQ5-3 · CQ6-1 · CQ6-2 · CQ6-4 · CQ6-5 · CQ7-1 · CQ7-2 는 그룹 키 없이 `count()` 만 돌려준다. 이런 질의는 세는 대상이 0개여도 한 행을 돌려주므로 행 수 판정으로는 FAIL 이 될 수 없다. 집계값을 판정하려면 질문의 의도에 맞는 `nonzero_columns` 등 반환 열 조건을 선언한다. 식별자·스키마 닻 검사도 독립적으로 적용된다.
- CQ5-1 은 레이블별 노드 수를 세고, CQ6-3 은 `CR` 레이블 노드를 모두 센다(59,672개). 둘 다 같은 DB 에 쌓인 다른 Phase 의 노드(`phase-4-backfill` CR 3,585개 등)를 함께 센다.

### 실행

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-1/validation/01_validate_cq_cypher.py
```

실행하면 결과 JSON을 임시 파일에 쓴 뒤 원자적으로 교체한다. 질의는 READ 세션에서 수행하며, 정상·오류·중단 모두 driver를 닫는다. 이 검증기의 연결은 `axis.bolt_uri("RAN5")`와 공통 자격증명으로 정해진다. 다른 연결을 검증할 때는 실제 선택된 URI를 먼저 확인하고 공통 축 설정 계약을 따른다.
