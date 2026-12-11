# Phase-6 Step-3: Validation

## 개요

Vector DB (Qdrant) 적재 후 데이터 품질과 검색 기능을 검증한다. 검증기는 `scripts/tsg/RAN/formal/RAN1/phase-6/validation/` 의 네 스크립트다.

| Level | 스크립트 | 보는 대상 | 결과 파일 |
|---|---|---|---|
| 1 | `01_validate_data_integrity.py` | 파싱 산출 `chunks.json` | `level1_integrity_{시각}.json` |
| 2 | `04_validate_search.py` | Qdrant 의미검색 | `cq_search_results.json` |
| 3 | `02_validate_metadata_filters.py` | Qdrant payload 필터 | `level3_filter_validation_{시각}.json` |
| 4 | `03_validate_kg_consistency.py` | Neo4j 와 Qdrant 의 대조 | `level4_kg_consistency_{시각}.json` |

결과 파일은 모두 `logs/tsg/RAN/formal/RAN1/phase-6/` 에 쓰인다. 아래에는 검사 내용과 이전 컬렉션을 읽기만 해서 남긴 조회 기록을 구분해 적는다. 현재 결과 파일의 보존 상태와 재검증 여부는 [README](README.md#검증)를 따른다.

---

## Level 1: 데이터 무결성

`vectordb/parsed/tdocs/RAN1/`의 회의별 TDoc 디렉터리를 돌며 `chunks.json`을 읽는다. 파일 누락도 읽기 오류로 집계하며, Qdrant 조회는 수행하지 않는다.

| 검사 | PASS 조건 |
|---|---|
| 읽기 | 읽거나 검사하지 못한 문서 · 파일이 0, 검증 대상 문서와 청크가 1 이상 |
| 필수 필드 | 루트 `tdocNumber` · `meetingId` · `metadata` · `chunks`, 메타데이터 `tdocNumber` · `meetingId` · `source` · `type` · `agendaItem` · `title`, 청크 `chunkIndex` · `sectionTitle` · `content` · `tokenCount` · `chunkId` 가 모두 있다 |
| chunkId | 비어 있지 않은 문자열이며 중복 0. `chunkIndex`는 1 이상의 정수, `tokenCount`는 0 이상의 정수이며 두 필드 모두 Boolean을 허용하지 않는다 |
| 토큰 범위 | 빈 본문 또는 `tokenCount = 0`인 청크가 0이고, 100 미만과 2,000 초과인 청크가 각각 5% 미만 |
| 파일 참조 | 색인에 오른 그림·표의 파일 존재율이 각각 95% 이상이며, 그림의 비어 있지 않은 `filePath`와 모든 `moreFilePaths`가 추출 디렉터리 안의 실제 파일을 가리킨다 |

검사 하나라도 실패하면 FAIL 이고 종료 코드 1 이다. 그림 · 표 95% 기준은 Spec 에 근거가 적혀 있지 않다.

---

## Level 2: CQ 의미검색

현행 검증기는 `label_review_required`가 표시된 CQ의 검색 결과를 보존하고 `UNVERIFIED_LABELS`로 판정을 보류합니다. 이때 `recall_at_k`는 null이며 PASS로 세지 않습니다. 아래 수치와 유형별 PASS 규칙은 해당 실행의 라벨·검색 범위와 함께 읽습니다. 질문별 기대 TDoc 적중 비율(`recall_at_k`)과 PASS 질문 비율은 서로 다른 지표입니다.

| 검증 항목 | 기준 | 결과 |
|----------|------|------|
| CQ 13개 | 질문 유형별 기대 TDoc 적중 조건(아래 설명) | [README](README.md) 「CQ 검색 결과」의 실행 기록과 판정 참조 |

검사기는 질문마다 데이터셋의 `recall_threshold`개 검색 결과로 판정한다(기존 데이터셋의 값은 10·15·20이며 기본값은 10). topic_search · comparison 은 기대 TDoc 이 1개 이상 나오면 PASS, 다른 유형은 기대 TDoc 이 모두 나와야 PASS 이고 일부만 나오면 PARTIAL 이다. 기대 TDoc이 비어 있고 `expect_empty=true`인 엣지 케이스는 검색 결과도 비었을 때 PASS이고, 결과가 있으면 FAIL이다. 기대 TDoc이 비어 있으면서 이 표시가 없거나 `label_review_required`가 있으면 `UNVERIFIED_LABELS`로 판정을 보류한다. FAIL이나 `UNVERIFIED_LABELS`가 하나라도 있으면 종료 코드 1이다. 질문별 recall은 기대 TDoc 중 검색된 TDoc의 비율이며, 모든 CQ에 공통인 90% 통과 문턱을 적용하지 않는다. 결과 파일에는 질문마다 상위 5개만 저장한다. 질문별 검색 오류는 `ERROR`로 기록하고 FAIL 집계에 포함한다. 결과 JSON은 완성된 파일로 교체하며, 저장 실패·중단 시 이전 파일을 보존한다. 검증에 사용한 Qdrant 연결은 종료 시 정리한다.

「주의」 질문은 기대 TDoc 이 놓인 회의를 밝히고, 의제 필터를 거는 질문은 회의 필터도 함께 건다. 같은 의제 번호가 회의마다 다른 주제다. 예를 들어 RAN1 의 9.4.1 은 #109 에서 비면허 대역 sidelink, #120 · #120b · #121 에서 Ambient IoT 물리 채널 변조, #124 · #124b 에서 coverage enhancement 다. VDB-CQ-008 의 기대 TDoc 5개는 모두 RAN1#121 의 9.4.1 이라 `meetingId = RAN1#121` 을 더했다. VDB-CQ-012 의 기대 TDoc 3개는 9.15.5 의 RAN1#120 · #120b · #121 에 하나씩 있어 질문에 세 회의를 적었다.

---

## Level 3: 메타데이터 필터

단일 필터 19개(source 4 · meetingId 4 · type 4 · release 3 · agendaItem 4)와 복합 필터 5개를 Qdrant 에 걸어, 결과가 있는지와 표본(단일 10건 · 복합 5건)의 payload 가 필터 값과 맞는지를 본다. 단일 필터 가운데 5개(없는 회사 · 회의 · 안건 · release · 유형)는 결과가 비어 있어야 PASS 이고, 결과가 있으면 FAIL 이다. 나머지 사례에서 결과가 0건이면 EMPTY 로 따로 센다. 모든 사례가 PASS 일 때만 종합 PASS 이고, 아니면 PARTIAL · 종료 코드 1 이다. 필드별 커버리지(값이 있는 payload 비율)도 계산하지만 판정에는 넣지 않는다.

이전 조회 당시 컬렉션(`ran1_tdoc_chunks`, 935,623 포인트)에서는 type 사례 `LS in` 이 0건이라 EMPTY 였고, 종합은 PARTIAL 이었다. 비어 있어야 하는 5개는 0건이었고, 나머지 사례는 모두 결과가 있었다.

`LS in` 은 설계 Spec 과 적재기(`qdrant/02_load_qdrant.py`)의 Phase-1 KG `Tdoc.type` 에 맞춘 시험값이다. 이전 조회 당시 RAN1 KG 에는 `type = 'LS in'` 인 Tdoc 이 1,906개 있었지만 컬렉션의 `type` 은 파서가 붙인 값(`LS_in` · `LS_out` · `report` · `discussion` · `CR` · `draftCR`)이었다. 예를 들어 `R1-2407454` 는 `chunks.json` 의 `metadata.type` 이 `draftCR`(KG 값)인데 Qdrant payload 는 `CR`(파서 값)이었다. 당시에는 앞선 적재 방식의 payload 가 남아 있었고, 수정 경로는 `02_load_qdrant.py` 재적재 또는 `qdrant/03_update_metadata.py` 갱신이었다. 이후 컬렉션의 유형 분포와 Level 3 재검증 여부는 [README](README.md#검증)에 구분했다.

---

## Level 4: Neo4j ↔ Qdrant 대조

컬렉션을 scroll 해서 처음 나오는 1,000 포인트를 표본으로 삼아 다음을 본다.

| 검사 | PASS 조건 |
|---|---|
| 존재율 | 표본 TDoc 가운데 Neo4j 에 있는 비율 95% 이상 |
| 메타데이터 일치 | `type` 이 Neo4j 와 다른 TDoc 0, Qdrant 에 `type` 이 없는 TDoc 0. `source` · `release` · `agendaItem` 의 불일치는 세기만 하고 판정에 넣지 않는다 |
| 커버리지 | Neo4j 의 R1- Tdoc 가운데 Qdrant 에 있는 비율 95% 이상 |

셋을 모두 만족해야 종료 코드 0 이다. 95% 기준은 Spec 에 근거가 적혀 있지 않다. 표본은 무작위가 아니라 scroll 순서의 앞부분이다.

이전 조회에서 남긴 값은 다음과 같았고 당시 판정은 FAIL 이었다. 현재 컬렉션의 상태와 Level 4 재검증 여부는 [README](README.md#검증)를 따른다.

| 검사 | 값 |
|---|---|
| 존재율 | 100% |
| `type` 불일치 | 표본 TDoc 985개 가운데 99개 (Level 3 에서 본 파서 값 때문) |
| `source` · `release` · `agendaItem` 불일치 | 0~2 |
| 커버리지 | 93.89% (Neo4j 에만 있는 Tdoc 7,775) |

Neo4j 에만 있는 Tdoc 의 원인은 아래 「적재되지 않은 문서」를 본다.

---

## TDoc 번호 정규화

코퍼스 TDoc 폴더 이름에 번호가 아닌 문자가 섞여 있다. 폴더 이름을 그대로 TDoc 번호로 쓰면 그 문서가 KG 의 Tdoc 노드와 이어지지 않는다. 03 파서는 폴더 이름에서 번호를 얻을 때 한 규칙(`scripts/common/common/tdoc_number.py` 의 `tdoc_number_of`)만 쓴다. 규칙이 제거하거나 정규화하는 꼴(앞뒤 공백, `%20`, 보이지 않는 서식 문자, 유니코드 대시, 끝 마침표, 소문자 머리, 밑줄 구분자)은 그 함수의 docstring 에 있다. 이름이 통째로 `머리-숫자` 꼴에 맞을 때만 정규 번호(`R1-2408529`)로 바꾸고, 개정 표시나 제목 같은 꼬리가 붙은 이름은 그대로 둔다. 같은 회의의 여러 폴더가 같은 번호를 받으면 정렬상 먼저 오는 폴더(정규 이름)가 그 번호를 갖고 나머지는 03 이 중복으로 건너뛴다.

산출 폴더 이름 · `chunks.json` 의 `tdocNumber` · chunkId 가 모두 이 번호를 쓰므로, 파싱 뒤에 폴더 이름을 따로 고치는 단계는 없다.

| 항목 | 값 |
|------|-----|
| RAN1 코퍼스 TDoc 폴더 | 126,073 |
| 규칙이 폴더 이름과 다른 번호를 주는 폴더 | 25 (끝 공백 23 · 끝 마침표 1 · 소문자 머리 1) |
| 그중 같은 번호를 받는 다른 폴더가 있는 것 | 6 |

**검사**: `scripts/common/data-integrity/check_tdoc_identifier_hygiene.py` — 산출 폴더 이름 · `tdocNumber` · chunkId 가 같은 규칙을 자기 자신에 대었을 때 그대로인지 본다.

---

## Qdrant 적재

번호 규칙이 바뀌면 chunkId 가 바뀌므로 컬렉션을 다시 적재한다.

```bash
PYTHONUNBUFFERED=1 python3 scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py --recreate
```

로컬 임베딩으로 옮길 당시 다시 만든 컬렉션의 포인트는 935,623 이었다. 그때의 적재 검증은 이관 기록 `logs/common/reembedding/local-space-migration/ledger.md` 의 `ran1_tdoc_chunks` 행에 있다. 이후 컬렉션의 집계는 [README](README.md#지금-상태)를 따른다.

---

## 적재되지 않은 문서

예전에 Qdrant 에 들어가지 않은 RAN1 TDoc 7,714개의 원인을 하나씩 확인한 적이 있다. 대부분은 파싱 대상에서 뺀 형식(pptx · xlsx · pdf)이거나 3GPP 서버에서 받을 수 없던 문서였고, 실제로 빠뜨린 21개는 추가로 적재했다.

지금 원본과 파싱 결과의 차이는 [README](README.md) 「적재되지 않은 문서 원인 조사」에 있다.

---

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/01_validate_data_integrity.py
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/02_validate_metadata_filters.py
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/03_validate_kg_consistency.py
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/04_validate_search.py
```

02는 RAN1의 고정 과거 필터 표본을 사용하며 `--wg RAN1`을 지원한다. 03은 `--wg`에 따라 `axis` 레지스트리의 Neo4j 주소와 TDoc 접두를 선택한다. 03의 Qdrant 컬렉션은 `--collection`, `QDRANT_COLLECTION` 환경변수, 선택 WG의 `tdoc_chunks` 레지스트리 값 순으로 정한다. 04의 `--wg`는 데이터셋·결과 경로를 바꾸며, 검사할 컬렉션은 `--collection`으로 지정한다.

02·03도 결과 JSON을 원자적으로 교체하고 검증에 사용한 연결을 종료한다. 위 명령은 실제 서비스의 현재 상태를 측정하므로, 저장된 과거 조회값과 실행 결과를 구분해 읽는다.

---

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/tdoc_vectordb_specs%28Tdoc%29.md)
