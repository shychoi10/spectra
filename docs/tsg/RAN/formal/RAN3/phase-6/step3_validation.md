# Phase-6 Step-3: Validation

## 개요

Vector DB (Qdrant) 적재 후 데이터 품질과 검색 기능을 검증한다. 검증기는 `scripts/tsg/RAN/formal/RAN3/phase-6/validation/` 의 네 스크립트다.

| Level | 스크립트 | 보는 대상 | 결과 파일 |
|---|---|---|---|
| 1 | `01_validate_data_integrity.py` | 파싱 산출 `chunks.json` | `level1_integrity_{시각}.json` |
| 2 | `04_validate_search.py` | Qdrant 의미검색 | `cq_search_results.json` |
| 3 | `02_validate_metadata_filters.py` | Qdrant payload 필터 | `level3_filter_validation_{시각}.json` |
| 4 | `03_validate_kg_consistency.py` | Neo4j 와 Qdrant 의 대조 | `level4_kg_consistency_{시각}.json` |

결과 파일은 `logs/tsg/RAN/formal/RAN3/phase-6/`에 저장합니다. 선택한 자료와 실제 실행 결과를 기준으로 네 검사 범위를 각각 확인합니다.

---

## Level 1: 데이터 무결성

`vectordb/parsed/tdocs/RAN3/` 의 `chunks.json` 을 모두 읽어 다음을 본다. Qdrant 는 보지 않는다.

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

검사기는 `cq_test_dataset.json`의 질문·필터·기대 TDoc과 `recall_threshold`를 사용합니다. `topic_search`·`comparison`은 기대 TDoc 하나 이상에 적중하면 PASS이고, 다른 유형은 모든 기대 TDoc을 찾으면 PASS·일부면 PARTIAL입니다. 명시적 `expect_empty`는 빈 반환을 기대하는 조건입니다. FAIL 또는 `UNVERIFIED_LABELS`가 있으면 실행이 실패합니다. PARTIAL은 결과에 별도로 남기므로 완료 조건과 함께 확인합니다.

---

## Level 3: 메타데이터 필터

기본 검증은 선택 컬렉션에서 벡터를 제외한 payload 최대 100건을 읽고, 관측한 회사·회의·의제·release·유형으로 단일 양성 사례를 만든다. 복합 양성은 한 문서에 함께 있는 필드 조합을 사용한다. 음성 사례는 관측값과 겹치지 않는 값으로 구성하고 결과 0건을 확인한다. 반환 표본(단일 10건 · 복합 5건)의 payload 정확성도 대조한다.

관측한 양성 사례가 있고 모든 사례가 PASS 일 때 종합 PASS 이다. 표본이 지원하지 않는 필드는 `sample_support.unsupported_fields`로 기록하며, 양성 사례가 0개이거나 양성 결과가 EMPTY 이거나 양성 count에 대응하는 반환 표본이 비어 있으면 종료 코드 1 이다. 커버리지는 최대 1,000건의 별도 payload 표본으로 보고한다. `--collection`으로 대상을 지정하며 기본값은 WG 정본의 `tdoc_chunks` 컬렉션이다. 과거 단일 19개·복합 5개 고정 사례표는 `--historical-fixtures`로 명시해 실행한다.

---

## Level 4: Neo4j ↔ Qdrant 대조

컬렉션을 scroll 해서 처음 나오는 1,000 포인트를 표본으로 삼아 다음을 본다.

| 검사 | PASS 조건 |
|---|---|
| 존재율 | 표본 TDoc 가운데 Neo4j 에 있는 비율 95% 이상 |
| 메타데이터 일치 | `type` 이 Neo4j 와 다른 TDoc 0, Qdrant 에 `type` 이 없는 TDoc 0. `source` · `release` · `agendaItem` 의 불일치는 세기만 하고 판정에 넣지 않는다 |
| 커버리지 | Neo4j 의 R3- Tdoc 가운데 Qdrant 에 있는 비율 95% 이상 |

셋을 모두 만족해야 종료 코드 0 이다. 95% 기준은 Spec 에 근거가 적혀 있지 않다. 표본은 무작위가 아니라 scroll 순서의 앞부분이다.

### 과거 KG 대조 기록

다음은 이전 검사에서 기록한 표본과 커버리지 값입니다. 현재 PC의 완료 판정에는 새로 실행한 검사 결과를 사용합니다.

| 항목 | 당시 값 |
|---|---|
| 존재율 | 100% |
| `type` 불일치 | 표본 TDoc 953개 가운데 362개 (Level 3 에서 본 파서 값 때문) |
| `source` · `release` · `agendaItem` 불일치 | 0~2 |
| 커버리지 | 97.23% (Neo4j 에만 있는 Tdoc 1,677) |

---

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/01_validate_data_integrity.py
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/02_validate_metadata_filters.py
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/03_validate_kg_consistency.py
python3 scripts/tsg/RAN/formal/RAN3/phase-6/validation/04_validate_search.py
```

`--wg`로 읽을 파싱·데이터셋·결과 경로와 WG를 선택합니다. 메타데이터·KG 검사는 WG 레지스트리의 컬렉션을 기본으로 사용하고 `--collection`으로 대상을 지정할 수 있습니다. KG 접속 주소도 `axis.bolt_uri(wg)`에서 얻습니다. 실행 전 선택 WG·컬렉션·연결 대상이 의도한 범위인지 확인합니다.

---

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/tdoc_vectordb_specs%28Tdoc%29.md)
