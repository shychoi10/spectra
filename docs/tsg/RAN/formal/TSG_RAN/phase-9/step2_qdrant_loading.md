# TSG_RAN Phase-9 Step-2: Qdrant Loading

## 목적

Step-1의 청크를 임베딩하여 Qdrant 컬렉션 `tsgran_tr_sections`에 적재한다.

## 입력 / 출력

| | 경로 / 값 |
|---|---|
| 입력 | `vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json` (저장된 재파싱 결과: 506 청크) |
| 입력 (TR 제목) | `ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_ontology.jsonld` 의 `TechnicalReport` 노드 `trTitle` (10종) |
| 스크립트 | `scripts/tsg/RAN/formal/TSG_RAN/phase-9/qdrant/01_load_qdrant.py` |
| 컬렉션 | `tsgran_tr_sections` (단일 인스턴스 `localhost:6333`, WG prefix `tsgran_` 소문자) |

## 임베딩

| 항목 | 값 |
|------|-----|
| 모델 | `scripts/common/common/embedding_registry.py`의 컬렉션 선언. 기본값은 `BAAI/bge-m3`이며 로컬 인코더로 실행한다 |
| 차원 | 컬렉션 선언의 차원(기본값 1024) |
| distance | cosine |
| 임베딩 텍스트 | `3GPP TR {trNumber}: {TR 제목}` 한 줄 + `{절 번호} {절 제목}` 한 줄 + 빈 줄 + 본문 |
| payload `text` | 본문 원문 (제목 줄은 넣지 않는다) |

> 주의: 적재기는 임베딩 한 번에 걸린 시간에 쉼 비율을 곱한 만큼 쉬고 다음 배치로 간다(`scripts/common/common/gpu_duty.py`, 쉼 비율은 환경 변수 `SPECTRA_GPU_REST` 로 바꾸고 기본값은 그 파일이 정한다). 대량 임베딩의 연속 가동을 조절하기 위한 대기다. 대기는 임베딩 호출의 경과 시간에 적용되며, 파일 읽기·업서트 등의 시간을 합친 전체 실행 시간과 구분한다. 쉼은 배치 구성을 바꾸지 않으므로 벡터는 같다.

절 본문에는 그 절이 어느 TR 의 어떤 절인지가 적혀 있지 않은 경우가 많다. 예를 들어 `38.848-5.1` 본문은 단말 등급별 전력 목표값만 적고 「Ambient IoT」 를 쓰지 않으며, `38.848-1` 본문에는 「scope」 라는 낱말이 없다. 그래서 TR 제목과 절 제목을 본문 앞에 붙여 임베딩한다. TR 제목은 Phase-5 적재기가 Neo4j 로 올리는 같은 인스턴스 파일에서 읽고, 청크의 `trNumber` 에 해당하는 제목이 없으면 적재를 멈춘다.

> 임베딩은 로컬 모델로 실행한다. LLM 합성·판정 호출은 0건이다. 실행 정책은 [AGENTS.md §1.2](../../../../../../AGENTS.md)를 따른다.

## 적재 결과 (실측)

| 항목 | 값 |
|------|-----|
| 포인트 수 | 507 (재파싱 전 파싱 청크 수) |
| 중복 chunkId | 0 |
| distinct trNumber | 10 |

저장된 관측에서는 재파싱(506 청크)과 기존 적재(507 포인트)가 달랐다. 상세는 [README](README.md#기록된-재파싱-후-상태).

## 다시 적재할 때

- 포인트 ID 는 `chunkId` 에서 만든다. 같은 청크는 같은 포인트를 덮어쓴다.
- `--resume` 은 이미 있는 포인트의 청크를 건너뛴다. 본문이 바뀐 청크도 건너뛰므로, 바뀐 청크의 포인트를 먼저 지우고 돌려야 한다.
- 파싱에서 사라진 청크의 포인트는 지우지 않는다. 적재가 끝나면 지금 파싱에 없는 포인트의 수와 예를 경고로 찍는다. `--recreate`는 새 세대 적재가 완결된 뒤 정리한다. 벡터 설정이 같으면 같은 컬렉션에 업서트한 뒤 이번 실행 밖의 포인트를 제거하고, 다르면 옆 컬렉션 적재 후 승격한다. 같은 컬렉션에서 실패 전 업서트는 남을 수 있으며, 옆 컬렉션 적재 중 실패는 원 컬렉션을 보존한다.
- 적재 뒤 포인트 수와 필수 payload 14필드는 Step-3 검증기의 적재 무결성 검사가 본다. 상세는 [step3_validation.md](step3_validation.md).
