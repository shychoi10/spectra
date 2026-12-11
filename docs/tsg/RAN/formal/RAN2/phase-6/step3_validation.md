# Phase-6 Step-3: Validation

## 개요

Vector DB (Qdrant) 적재 후 데이터 품질과 검색 기능을 검증한다. 검증기는 `scripts/tsg/RAN/formal/RAN2/phase-6/validation/` 의 네 스크립트다.

| Level | 스크립트 | 보는 대상 | 결과 파일 |
|---|---|---|---|
| 1 | `01_validate_data_integrity.py` | 파싱 산출 `chunks.json` | `level1_integrity.json` |
| 2 | `04_validate_search.py` | Qdrant 의미검색 | `cq_search_results.json` |
| 3 | `02_validate_metadata_filters.py` | Qdrant payload 필터 | `level3_filter_validation.json` |
| 4 | `03_validate_kg_consistency.py` | Neo4j 와 Qdrant 의 대조 | `level4_kg_consistency.json` |

결과 파일은 모두 `logs/tsg/RAN/formal/RAN2/phase-6/` 에 쓰인다. Level 1 · 3 · 4 는 같은 검사를 다시 실행하면 같은 파일을 교체하며, 실행 시각은 JSON 본문에 남긴다. 저장을 완료한 뒤 원자적으로 교체하므로 저장 실패 시 이전 보고서를 유지한다. 아래 Level 3 · 4 값은 이전 컬렉션을 읽기만 해서 남긴 조회 기록이다. 각 PC의 현재 상태는 [아래 명령](#실행)으로 검증한 뒤 해당 JSON의 실행 시각과 판정을 확인하며, 이 문서의 과거 수치와 구분한다.

---

## Level 1: 데이터 무결성

`vectordb/parsed/tdocs/RAN2/` 의 `chunks.json` 을 모두 읽어 다음을 본다. Qdrant 는 보지 않는다.

| 검사 | PASS 조건 |
|---|---|
| 읽기 | 읽거나 검사하지 못한 문서 · 파일이 0, 검증 대상 문서와 청크가 1 이상 |
| 필수 필드 | 루트 `tdocNumber` · `meetingId` · `metadata` · `chunks`, 메타데이터 `tdocNumber` · `meetingId` · `source` · `type` · `agendaItem` · `title`, 청크 `chunkIndex` · `sectionTitle` · `content` · `tokenCount` · `chunkId` 가 모두 있다 |
| chunkId | 중복 0 |
| 토큰 범위 | `tokenCount` 가 100 미만인 청크와 2,000 초과인 청크가 각각 5% 미만 |
| 파일 참조 | 그림 · 표가 가리키는 파일의 95% 이상이 실재하고, 한 그림의 둘째 이후 파일은 하나도 빠지지 않았다 |

검사 하나라도 실패하면 FAIL 이고 종료 코드 1 이다. 그림 · 표 95% 기준은 Spec 에 근거가 적혀 있지 않다.

---

## Level 2: CQ 의미검색

현행 검증기는 `label_review_required`가 표시된 CQ의 검색 결과를 보존하고 `UNVERIFIED_LABELS`로 판정을 보류합니다. 이때 `recall_at_k`는 null이며 PASS로 세지 않습니다. 아래 수치와 유형별 PASS 규칙은 해당 실행의 라벨·검색 범위와 함께 읽습니다. 질문별 기대 TDoc 적중 비율(`recall_at_k`)과 PASS 질문 비율은 서로 다른 지표입니다.

검사기는 scoped 데이터셋인 `cq_test_dataset.json` 을 읽는다. full-scope 데이터셋은 `cq_test_dataset_full.json` 이며 CQ 는 각각 6개다.

| 데이터셋 | 검색 범위 | 정답 TDoc |
|---|---|---|
| scoped | `meetingId = RAN2#130` 필터 | CQ 마다 5개 |
| full-scope | 필터 없음 | CQ 마다 5개 |

두 데이터셋 모두 CQ에 `cq_type`과 `recall_threshold`가 없어 검사기는 기본값인 `topic_search`와 상위 10개 결과를 사용합니다. 검토가 끝난 정답 TDoc이 하나라도 검색되면 PASS, 하나도 없으면 FAIL입니다. 정답 TDoc 목록이 비었거나 `label_review_required`가 있으면 `UNVERIFIED_LABELS`로 분류하고, `recall_at_k`를 null로 남기며 PASS로 세지 않습니다.

자신의 실행 결과는 `cq_search_results.json`의 `metadata.validation_date`·`metadata.collection`, `summary`와 질문별 `results`에서 확인한다. 아래 기본 CLI는 scoped 데이터셋을 사용하므로 결과를 해석할 때 검색 범위와 정답 라벨의 검토 상태를 함께 확인한다.

---

## Level 3: 메타데이터 필터

단일 필터 19개(source 4 · meetingId 4 · type 4 · release 3 · agendaItem 4)와 복합 필터 5개를 Qdrant 에 걸어, 결과가 있는지와 표본(단일 10건 · 복합 5건)의 payload 가 필터 값과 맞는지를 본다. 단일 필터 가운데 5개(없는 회사 · 회의 · 안건 · release · 유형)는 결과가 비어 있어야 PASS 이고, 결과가 있으면 FAIL 이다. 나머지 사례에서 결과가 0건이면 EMPTY 로 따로 센다. 모든 사례가 PASS 일 때만 종합 PASS 이고, 아니면 PARTIAL · 종료 코드 1 이다. 필드별 커버리지(값이 있는 payload 비율)도 계산하지만 판정에는 넣지 않는다.

이전 조회 당시 컬렉션(`ran2_tdoc_chunks`, 1,138,334 포인트)에서는 type 사례 `LS in` 이 0건이라 EMPTY 였고, 종합은 PARTIAL 이었다. 비어 있어야 하는 5개는 0건이었고, 나머지 사례는 모두 결과가 있었다.

`LS in` 은 설계 Spec 과 적재기(`qdrant/02_load_qdrant.py`)의 Phase-1 KG `Tdoc.type` 에 맞춘 시험값이다. 이전 조회 당시 RAN2 KG 에는 `type = 'LS in'` 인 Tdoc 이 4,813개 있었지만 컬렉션의 `type` 은 파서가 붙인 값(`LS_in` · `LS_out` · `report` · `discussion` · `CR` · `draftCR`)이었다. 당시에는 앞선 적재 방식의 payload 가 남아 있었고, 수정 경로는 `02_load_qdrant.py` 재적재 또는 `qdrant/03_update_metadata.py` 갱신이었다. 갱신 후의 필터 판정은 Level 3 검사를 다시 실행하고 `level3_filter_validation.json`의 실행 시각과 결과를 확인한다.

---

## Level 4: Neo4j ↔ Qdrant 대조

컬렉션을 scroll 해서 처음 나오는 1,000 포인트를 표본으로 삼아 다음을 본다.

| 검사 | PASS 조건 |
|---|---|
| 존재율 | 표본 TDoc 가운데 Neo4j 에 있는 비율 95% 이상 |
| 메타데이터 일치 | `type` 이 Neo4j 와 다른 TDoc 0, Qdrant 에 `type` 이 없는 TDoc 0. `source` · `release` · `agendaItem` 의 불일치는 세기만 하고 판정에 넣지 않는다 |
| 커버리지 | Neo4j 의 R2- Tdoc 가운데 Qdrant 에 있는 비율 95% 이상 |

셋을 모두 만족해야 종료 코드 0 이다. 95% 기준은 Spec 에 근거가 적혀 있지 않다. 표본은 무작위가 아니라 scroll 순서의 앞부분이다.

이전 조회에서 남긴 값은 다음과 같았고 당시 판정은 FAIL 이었다. 현재 컬렉션은 Level 4 검사를 다시 실행한 뒤 `level4_kg_consistency.json`의 실행 시각과 판정으로 확인한다.

| 검사 | 값 |
|---|---|
| 존재율 | 100% |
| `type` 불일치 | 표본 TDoc 845개 가운데 152개 (Level 3 에서 본 파서 값 때문) |
| `source` · `release` · `agendaItem` 불일치 | 0~2 |
| 커버리지 | 96.60% (Neo4j 에만 있는 Tdoc 4,232) |

---

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/01_validate_data_integrity.py
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/02_validate_metadata_filters.py
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/03_validate_kg_consistency.py
python3 scripts/tsg/RAN/formal/RAN2/phase-6/validation/04_validate_search.py
```

네 스크립트는 WG 를 모듈 상수로 고정하고 `--wg` 를 받지 않는다. 컬렉션은 `ran2_tdoc_chunks` 로 고정돼 있다. 03 은 RAN2 Neo4j(bolt 7688)에 붙고, `NEO4J_URI` 가 설정돼 있으면 그 주소를 쓴다.

---

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/tdoc_vectordb_specs%28Tdoc%29.md)
