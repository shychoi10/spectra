# RAN2 Phase-10: New Meeting Update Pipeline

## 개요

새로 열린 RAN2 회의 하나를 Neo4j 그래프와 Qdrant 벡터 DB 에 추가하는 단일 진입점이다. 회의가 새로 나올 때마다 Phase-0(수집) → Phase-1(TDoc 그래프) → Phase-2(결의 그래프) → Phase-6(TDoc 벡터 DB)를 사람이 차례로 돌리던 일을, `meeting_pipeline.py` 하나가 정해진 순서로 대신 부른다.

이 Phase는 각 Phase의 기존 클래스와 컬렉션을 사용해 대상 회의의 수집·적재를 조율합니다. Task 2는 전체 Phase-1 입력을 다시 생성해 적재하므로 아래 Task별 범위를 확인하세요.

## 목표

- 새 회의를 FTP 에서 찾아 받고, 변환하고, 그래프와 벡터 DB 에 넣는 과정을 명령 하나로 묶는다.
- 상태 파일(`incremental_state.json`)에 회의별 처리 상태를 남겨, 자동 감지에서 완료 회의와 재시도할 회의를 구분한다.
- 처리 뒤에 회의 단위 사후 검증(CQ)을 돌려 적재 결과를 확인한다.

## 처리 단계 (Task 1~4)

| Task | 하는 일 | 실제로 부르는 스크립트 | 선행 Task |
|---|---|---|---|
| 1 수집 | FTP 에서 회의 폴더를 받고, 압축을 풀고, DOC · PPT 를 DOCX · PPTX 로 변환한 뒤 다음 Task 입력 파일을 준비한다 | `data-collection/01_download_meeting.py` · `02_extract_meeting.py` · `03_transform_meeting.py` | 없음 |
| 2 TDoc 그래프 | 회사명 정규화, 참조 클래스와 TDoc 인스턴스 JSON-LD 생성을 마치고 SHACL 검사 통과 후 Neo4j에 적재한다. 회의 하나만이 아니라 전체를 다시 만들고 MERGE로 넣는다 | Phase-1 `jsonld/01_company_normalization.py` · `02_reference_classes.py` · `03_tdoc_instances.py`, 공통 `validate_formal_shacl.py --wg RAN2 --phase 1`, Phase-1 `neo4j/01_load_kg.py` | 1 |
| 3 결의 그래프 | 의장 보고서를 해당 회의만 파싱하고 결의(Agreement · Conclusion · Working Assumption)를 Neo4j 에 적재한다 | Phase-2 `report-parser/01_parse_all.py --meetings` · `neo4j/01_load_decisions.py` (`ontology/01_generate_jsonld.py` · `02_load_roles.py` · `03_load_embedded.py` 는 있으면 부르는데 RAN2 에는 없다) | 1, 2 |
| 4 TDoc 벡터 DB | 해당 회의 TDoc 을 파싱하고, 그림 · 수식 보강과 청크 갱신 · 재청크를 거쳐 `ran2_tdoc_chunks` 에 적재한다 | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {폴더} --resume` → `04_enhance_figures.py` · `05_enhance_equations.py` · `06_update_chunks.py` 를 차례로 `--meeting {파싱 폴더} --resume` → `07_rechunk_all.py --meeting {파싱 폴더}` → `qdrant/02_load_qdrant.py --resume --meetings {파싱 폴더} --collection ran2_tdoc_chunks` | 1, 2 |

Task 4 는 03 다음, 적재 전에 Phase-6 의 보강 단계(그림 추출 · 수식 추출 · 청크 갱신 · 재청크, `04`~`07`)를 부른다. 04~07 의 `--meeting` 과 적재기의 `--meetings` 에 넘기는 값(`{파싱 폴더}`)은 파싱 결과 트리(`vectordb/parsed/tdocs/RAN2/`)에 실제로 생긴 폴더 이름이고, 04~07 은 그 이름마다 따로 부른다. 그 폴더가 하나도 없으면 Task 4 는 실패로 끝난다. RAN2 의 03 · 04~07 · 적재기에는 `--wg` 인자가 없어 넘기지 않는다. 차례와 까닭은 [파이프라인](./step4_meeting-pipeline.md) 문서에 있다. 보강 단계를 부르기 전에 처리한 회의에는 보강 결과가 없다(아래 "알려진 한계").

## 실행 방식 (시나리오)

| 시나리오 | 명령 | 하는 일 |
|---|---|---|
| A | `meeting_pipeline RAN2#135` | 지정한 회의 하나를 Task 1~4 순서로 처리하고, 사후 검증을 통과하면 완료로 기록한다 |
| B | `meeting_pipeline RAN2#135 --task 3` | 지정한 Task 하나만 다시 실행한다. 선행 Task 가 상태 파일에 완료로 적혀 있어야 한다 |
| C | `meeting_pipeline --auto` | FTP를 훑어 처리 목록과 상세 상태에서 미처리 회의와 재처리할 회의를 찾는다. 회의록이 COMPLETE인 회의를 오래된 순서로 처리하고, 하나가 실패하면 뒤 회의는 처리하지 않는다 |
| 검증만 | `meeting_pipeline RAN2#135 --validate-only` | Task 없이 사후 검증만 돌리고 결과를 `validation_{회의}.json` 으로 남긴다 |
| 미리보기 | `--dry-run` | subprocess와 상태·이력·검증 리포트 쓰기를 생략한다. V-4 또는 검증 전용 모드의 읽기 요청은 수행한다 |

## 완료 판정과 재시도

시나리오 A·C는 Task 1~4와 CQ를 차례로 실행합니다. CQ 결과가 한 개 이상이고 모두 통과하며 결과 파일 저장과 검증기 종료까지 마치면 회의를 완료로 기록합니다. CQ 실패나 오류는 실행 이력에 `partial`로 남기고 종료 코드 1을 반환합니다. Task 완료 내역은 보존하며, 해당 회의는 다음 자동 감지에서 다시 처리할 수 있습니다.

재처리를 시작할 때 해당 회의의 이전 전체 완료 표시를 해제합니다. 이력을 읽을 때 `in_progress`·`failed`·`not_ready` 상세 상태도 반영하며, 같은 회의의 옛 별칭과 정본 ID 기록이 함께 있으면 정본 ID의 기록을 우선합니다. Task 단독 실행은 전체 완료를 새로 기록하지 않습니다.

자동 감지에서 FTP 루트·회의록·회의록 하위 폴더 또는 중복 회의 폴더의 `Docs/` 목록 조회에 실패하면 원인을 출력하고 종료 코드 1로 중단합니다. 정상 조회 결과가 비었거나 회의록이 아직 게시되지 않은 경우는 신규 대상 없음으로 처리합니다. 연결을 복구한 뒤 같은 명령으로 다시 확인하세요.

이 완료·오류·재시도 절차는 `scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py`의 합성 회귀 검사 14개에서 RAN1~5 각각을 확인했습니다. 검사는 임시 파일과 가짜 Task·검증기를 사용합니다.

## 사전 검사 (V-0~V-4)

시나리오 A · B · C 는 Task 를 시작하기 전에 `validate()` 를 거친다(`pipelines/meeting_pipeline.py` 의 `validate`).

| 검사 | 내용 |
|---|---|
| V-0 | 설정한 DB 대상이 하위 적재기의 실제 대상과 같은지 확인한다. 대상 규칙과 설정 방법은 [설정·상태 안내](step2_config-system.md)를 따른다 |
| V-1 | Neo4j(`bolt://localhost:7688`)와 Qdrant(6333) 연결 확인 (`validation/pre_check.py`) |
| V-2 | 회의 번호가 설정한 범위(#93~#135) 안인지 확인 |
| V-3 | 시나리오 B 에서 선행 Task 가 끝났는지 확인 (`validate_task`) |
| V-4 | 이번 실행에 Task 4 가 들어 있을 때만 잰다. Task 4 가 적재하는 `ran2_tdoc_chunks` 의 실제 벡터 차원(Qdrant)이 그 컬렉션 이름에 선언된 인코더의 차원(`scripts/common/common/embedding_registry.py`)과 같은지 확인 (`validation/pre_check.py` 의 `check_embedding_space`). 선언이 없거나, 차원이 다르거나, Qdrant 에 닿지 못하면 멈춘다. 컬렉션이 아직 없으면 잴 것이 없다고 로그에 남기고 통과 |

**V-4 는 상태 기록이 아니라 컬렉션을 잰다.** 예전 V-4 는 상태 파일의 `embedding_model_version`(`openai/text-embedding-3-small`)과 설정 파일의 임베딩 모델(`BAAI/bge-m3`)을 견주었다. 그 기록은 Task 4 가 성공한 뒤에만 고쳐지는데 Task 4 는 V-4 를 통과해야 돌 수 있어서, 두 값이 한 번 어긋나자 시나리오 A · B · C 가 모두 Task 를 시작하기 전에 멈췄다. 그 기록은 컬렉션에 실제로 무엇이 실렸는지를 증명하지도 못한다. 지금 V-4 는 Qdrant 에 `GET /collections/ran2_tdoc_chunks` 를 한 번 보내 실제 벡터 차원을 읽고, `scripts/common/common/embedding_registry.py` 가 그 컬렉션 이름에 선언한 인코더의 차원과 견준다. 이전 점검에서 조회한 두 값은 1024 = 1024(`bge-m3`)였다. 차원이 같다는 것이 같은 모델이라는 증명은 아니다(아래 "알려진 한계"). 미리보기(`--dry-run`)도 이 GET 하나는 보내므로(읽기만 한다), Qdrant 가 꺼져 있으면 Task 4 가 든 미리보기도 V-4 에서 멈춘다. `RAN2#134 --dry-run`의 종료 코드 0과 상태·이력 불변은 이전 점검 기록이다. `--validate-only` 는 `validate()` 를 거치지 않는다.

- Task 4 의 적재기(Phase-6 `qdrant/02_load_qdrant.py`)도 같은 선언으로 인코더를 고른다. Phase-10 은 적재기에 `--collection ran2_tdoc_chunks`(설정의 `qdrant.collections.tdoc_chunks`)를 넘기므로, V-4 가 재는 컬렉션과 적재기가 싣는 컬렉션이 같다.
- Phase-10 은 상태 파일의 `embedding_model_version` 을 더 이상 읽지도 쓰지도 않는다. 상태를 읽어 들일 때 버리고, 다음에 상태를 저장할 때 파일에서 빠진다. 이전 점검에서 읽은 상태 파일에는 이 필드가 남아 있었다.
- 모델·차원·배치는 중앙 embedding registry의 컬렉션 선언을 사용한다. Phase-10/11 설정에 `embedding` 블록을 추가하면 설정 검증에서 오류로 처리한다.
- Spec §4.1 은 V-4 를 Task 4 가 들 때의 실행 거부로 정의한다(이상 상황 E-4).

## 과거 상태와 실행 기록

아래는 이전 점검에서 확인한 상태·이력과 Qdrant 조회 기록입니다. 당시 전체 포인트는 1,138,334개, 1024차원, Cosine이었으며, 회의별 포인트·노드·CQ는 재측정하지 않았습니다. 각 PC의 현재 구축 상태는 직접 조회해 확인합니다.

기존 회의별 측정의 출처: 당시 상태 파일 `scripts/tsg/RAN/formal/RAN2/phase-10/config/incremental_state.json`, 실행 기록 `logs/tsg/RAN/formal/RAN2/phase-10/update_history.json`(26건), Qdrant `ran2_tdoc_chunks` 의 `meetingId` 필터 개수. 기존 측정에서는 RAN2 Neo4j에 연결하지 못했다고 기록했습니다. 이번 검토에서는 Neo4j 연결 상태와 Task 2·3의 그래프 결과를 다시 측정하지 않았습니다.

| 항목 | 값 |
|---|---|
| 처리 완료로 기록된 회의 (`processed_meetings`) | 56개, #93 ~ #132 |
| `ran2_tdoc_chunks` 전체 포인트 | 1,138,334 (1024차원, Cosine) |
| 사후 검증(CQ) 실행 | 0회. 실행 기록 26건 모두 `cq_result: N/A` |
| 로그 디렉토리 | `update_history.json` 하나뿐. 회의별 실행 로그·검증 리포트 폴더는 없다 |

### 새 회의 처리 기록

아래 회의별 수치와 소요 시간은 기존 실행 기록입니다. 수정한 코드로 재실행한 결과가 아닙니다.

#133 · #133bis · #134 는 시나리오 B 로 Task 를 하나씩 돌려 Task 1~4 를 모두 마쳤다. 시나리오 A 를 거치지 않았으므로 상태가 `in_progress` 로 남아 있고, `processed_meetings` 에 들어가지 않았으며, 사후 검증도 돌지 않았다.

| 회의 | Task 1 입력 파일 | Task 4 적재 포인트 | Task 4 소요 | Qdrant 당시 조회 포인트 | TDoc 당 청크 |
|---|---|---|---|---|---|
| #133 | 1,480 | 9,021 (입력 9,022, 빈 청크 1개 제외) | 625초 | 9,021 | 7.0 |
| #133bis | 1,406 | 8,066 | 557초 | 8,066 | 6.2 |
| #134 | 1,570 | 8,419 | 579초 | 8,419 | 5.8 |

Task 2 는 회의마다 약 210초, Task 3 은 약 27초 걸렸다.

이 세 회의의 결의 수(당시 디스크의 Phase-2 파싱 결과 `ontology/output/tsg/RAN/formal/parsed_reports/RAN2/`, Phase-2 를 다시 파싱하면 바뀐다):

| 회의 | Agreement | Conclusion | Working Assumption | 표 |
|---|---|---|---|---|
| #133 | 45 | 0 | 1 | 2 |
| #133bis | 33 | 0 | 1 | 1 |
| #134 | 36 | 0 | 1 | 1 |

### 그 밖의 기록

- **#131bis (기록)**: 시나리오 A 로 두 번 돌렸고 둘 다 `partial` 이다. Task 1~3 은 끝났고(Task 1 변환 1,154개) Task 4 에서 실패했다. 실패 사유는 저장소를 옮기기 전의 옛 경로(`spec-trace/scripts/phase-6/tdoc-parser-RAN2`)를 찾지 못한 것이다. 지금 코드는 `scripts/tsg/RAN/formal/{WG}/phase-6/` 아래를 부르고, 같은 Task 4 로 #133~#134 를 적재했다. #131bis 는 상태 파일에 `failed` 로 남아 있고 `processed_meetings` 에 없다. Qdrant 에는 Phase-6 가 직접 넣은 #131bis 포인트 28,608개가 있다.
- **#93 · #93bis · #95bis · #96 · #99**: 이미 처리 완료로 기록된 회의를 시나리오 B 로 다시 돌린 기록이다(#93~#96 은 Task 1 만, #99 는 Task 1~3). 상태 파일에는 이 다섯 회의가 `in_progress` 로도 함께 남아 있다.

## CQ (사후 검증)

`validation/post_validate.py` 가 회의 하나를 대상으로 그래프 검사와 벡터 DB 검사를 돈다.

| ID | 확인하는 것 |
|---|---|
| CQ-K1 | Meeting 노드 존재 |
| CQ-K2 | TDoc 수 |
| CQ-K2a | Phase-1 기타 노드 |
| CQ-K3 | Resolution 수 |
| CQ-K3a | Summary · SessionNotes (RAN2 에는 이 클래스가 없다) |
| CQ-K3b | Figure·Table·Chart 수 기록 (조회 결과가 있으면 개수로 합격 여부를 가르지 않음) |
| CQ-K4 | TDoc → Meeting 관계 무결성 |
| CQ-K5 | TDoc 중복 없음 |
| CQ-K6 | Resolution 중복 없음 |
| CQ-V1 | 벡터 DB 포인트 수 |
| CQ-V2 | 필수 메타데이터 무결성 |
| CQ-V3 | 그래프와 벡터 DB 를 잇는 키(tdocNumber)의 대응 |
| CQ-V4 | 벡터 DB 중복 포인트 없음 |

Spec §5.3 은 RAN2 에 11개를 정의하고 K3a · K3b 를 뺀다. 코드는 13개를 모두 돌리는데, K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과로 처리한다. 조회 결과가 없으면 실패로 처리하며, 파서 산출과의 기대 개수 대조는 하지 않는다. CQ-K2 는 TDoc 이 1개 이상이면 통과한다(Spec §5.3 은 Task 1 이 파싱한 개수와 같아야 한다고 적었다). 위에 확인한 실행 기록 26건에는 CQ 실행 결과가 없다.

## 설정

`scripts/tsg/RAN/formal/RAN2/phase-10/config/pipeline_config.json`

| 항목 | 값 |
|---|---|
| 회의 범위 | #93 ~ #135 |
| FTP 폴더 | `WG2_RL2/` |
| Neo4j | `bolt://localhost:7688` |
| Qdrant 컬렉션 | `ran2_tdoc_chunks` (Task 4 대상). `ran2_ts_sections` · `ran2_cr_chunks` · `ran2_tr_sections` 는 Phase-11 이 쓴다 |
| 임베딩 선언 | 중앙 registry가 소유: `BAAI/bge-m3`, 1024차원. 배치는 적재기 계약을 따른다 |
| 원본 · 변환 데이터 | `data/corpus/tsg/RAN/formal/meetings/RAN2/` |
| 로그 | `logs/tsg/RAN/formal/RAN2/phase-10/` |

같은 파일에 Phase-11 설정 블록도 들어 있다.

## 알려진 한계

1. **V-4 는 차원만 견준다** — 같은 차원을 내는 다른 인코더로 적재된 컬렉션도 통과한다. Task 4 의 적재기가 V-4 와 같은 선언으로 인코더를 고른다는 점을 모델 동일성의 판단 근거로 삼는다(위 "사전 검사").
2. **Task 3 이 실패하면 Task 4 도 돌지 않는다** — Spec(§3.0 · §4.3)은 Task 3 과 Task 4 가 서로 독립이라고 하지만, `run_all` 은 Task 1~3 중 하나라도 실패하면 Task 4 를 건너뛴다.
3. **보강 단계를 부르기 전에 처리한 회의는 보강 결과가 없다** — 지금 Task 4 는 03 과 적재 사이에서 04~07 을 부르지만, 그 전의 Task 4 는 03 과 적재만 불렀다. Task 4 실행 기록이 있는 #133 · #133bis · #134 는 `vectordb/parsed/tdocs/RAN2/` 에서 04~07 이 남기는 표시(그림 색인의 `image_count`, `equations.json` 의 `enhanced`, `chunks.json` 의 `enhanced_version` 2.0 · `chunk_version` 3.0)가 모두 0개이고, 그림 파일도 없다. 세 회의의 TDoc 4,044개 중 `figures/index.json` 이 있는 것은 1,053개(그림 항목 2,651개, 모두 그림 파일 경로가 비어 있음), `equations.json` 이 있는 것은 140개다. #132 는 TDoc 1,365개 모두 두 파일이 있고, `image_count` 는 1,363개, `enhanced` 는 1,364개 문서에 있다. 파일이 있는 문서 수만으로는 보강 여부를 판단할 수 없습니다. 현행 03은 그림·수식을 검출한 문서뿐 아니라, 기존 색인이나 수식 파일이 있는 문서에도 새 검출 결과를 저장합니다. 새 결과가 빈 목록이면 기존 파일을 빈 목록으로 교체합니다. 이 회의들을 지금 Task 4 로 다시 돌리면, 03 의 `--resume` 이 `chunks.json` 이 있는 문서를 건너뛰어 예전 그림 색인(그림 파일 경로가 빈 항목)이 그대로 남는다. 04 는 같은 규칙으로 다시 얻은 색인이 03 의 색인과 다르면 그 문서를 `stale_03_index` 오류로 세고, 오류가 하나라도 있으면 exit 1 로 Task 4 를 멈춘다. 또 이미 적재한 회의에 07 을 돌리는 셈이라, 실린 포인트와 `chunks.json` 이 어긋날 수 있다([파이프라인](./step4_meeting-pipeline.md) 문서의 "주의"). 둘 다 코드를 읽고 판단한 것이고 돌려 보지는 않았다.
4. **TDoc 당 청크 수가 #132 의 약 1/3 이다** — #131bis 25.6 · #132 18.1 에 비해 #133~#134 는 5.8~7.0 이다. TDoc 당 토큰 수의 중앙값은 회의마다 비슷하다(2,316~2,613). #132 에는 TS 한 권 크기의 TDoc 18개(합계 17,535청크, 회의 전체의 71%)가 들어 있고, #133 에서 가장 큰 TDoc 은 264 청크다. 원인은 따로 확인하지 않았다.
5. **시나리오 B 로만 처리한 회의는 완료로 기록되지 않는다** — #133~#134 는 Task 4 까지 끝났지만 `in_progress` 로 남아 있어서, 시나리오 C 가 다시 새 회의로 잡는다.
6. **Spec 의 일부 내용이 지금 코드와 다르다** — §3.4 는 Task 4 를 건너뛰고 검증만 한다고 적었지만 지금은 Task 4 가 돈다. Appendix A 의 P10-V05~V07 은 `N/A` 로 남아 있고 `meeting_pipeline.py:557` 을 가리키는데, Task 4 코드는 지금 `_task_4_vdb_tdoc` 메서드에 있다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN2/phase-10

# 시나리오 A: 회의 하나를 Task 1~4 로 처리
python3 -m pipelines.meeting_pipeline RAN2#135

# 시나리오 B: Task 하나만 다시 실행
python3 -m pipelines.meeting_pipeline RAN2#135 --task 3

# 시나리오 C: FTP 에서 새 회의를 찾아 차례로 처리
python3 -m pipelines.meeting_pipeline --auto

# 사후 검증만
python3 -m pipelines.meeting_pipeline RAN2#135 --validate-only

# 실제로 받거나 쓰지 않고 할 일만 출력
python3 -m pipelines.meeting_pipeline RAN2#135 --dry-run
```

`--config` 를 주지 않으면 이 디렉토리의 `config/` 를 쓴다. `--config` 값은 절대 경로나 `phase-10/` 기준 상대 경로로 해석되므로, 다른 설정 폴더를 쓸 때는 `--config config` 처럼 폴더 이름을 준다. 도움말의 예처럼 `--config RAN2` 를 주면 `phase-10/RAN2` 를 찾다가 "Config 디렉토리 없음"으로 끝난다.

## 문서와 스크립트의 위치

아래 구조는 기본 설정 기준이다. 이전 측정 출처의 상태 파일 경로는 당시 파일 위치이며,
현재 상태 위치와 외부 설정의 경로 규칙은 [설정·상태 안내](step2_config-system.md)를 따른다.

```
docs/tsg/RAN/formal/RAN2/phase-10/
├── README.md                              # 이 문서
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # 작업 1: 수집 스크립트
├── step2_config-system.md                 # 작업 2: 설정·상태 파일
├── step3_change-detector.md               # 작업 3: 새 회의 감지
├── step4_meeting-pipeline.md              # 작업 4: Task 1~4 파이프라인
└── step5_orchestrator-validation.md       # 작업 5: 실행 흐름과 검증

scripts/tsg/RAN/formal/RAN2/phase-10/
├── config/
│   └── pipeline_config.json               # 설정 (Spec §2.1)
├── core/
│   ├── config_loader.py                   # 설정·상태 읽기와 쓰기
│   ├── change_detector.py                 # FTP 를 훑어 새 회의 찾기 (Spec §2.3)
│   └── minutes_recognizer.py              # 회의록(의장 보고서) 파일 판정을 한 곳에 모은 모듈
├── data-collection/
│   ├── 01_download_meeting.py             # FTP 다운로드
│   ├── 02_extract_meeting.py              # 압축 풀기
│   └── 03_transform_meeting.py            # DOC · PPT → DOCX · PPTX 변환 (LibreOffice)
├── pipelines/
│   └── meeting_pipeline.py                # 진입점, Task 1~4 (Spec §3)
└── validation/
    ├── pre_check.py                       # V-1 연결 확인 (Spec §4.1)
    └── post_validate.py                   # 사후 검증 CQ (Spec §5.3)

logs/tsg/RAN/formal/RAN2/phase-10/
├── incremental_state.json                 # 처리 상태 (Spec §2.2, 직접 수정 금지)
└── update_history.json                    # 실행 기록
```

## 온톨로지 확장과의 관계

이 Phase 는 클래스나 classType 을 새로 붙이지 않는다. 적재 대상 클래스는 Phase-1 · 2 · 6 의 것이다.

- **온톨로지 스키마**: `ontology/schema/tdoc-ontology.ttl` (RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, ConformanceTest 클래스 포함)
- **Feature 카탈로그**: `ontology/config/feature_catalog.yaml` (공통 Feature 22개, `validation_status: source_grounded`; 정의·관계별 원문 SHA·위치·인용은 `ontology/config/feature_grounding_assertions.json`)
- **도메인 동의어 사전**: 공통 사전 `ontology/config/domain_synonyms_base.json` 과 RAN2 사전 `ontology/config/tsg/RAN/formal/RAN2/domain_synonyms.json`. 두 사전 모두 capability 별칭 36개를 두고 핵심 용어 12개를 모두 등록했다(`scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json` 으로 확인)
- **Flywheel 절차**: `docs/capability/answer/flywheel/process/flywheel-process.md`
- **점검 도구**: `scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py`, `scripts/common/data-integrity/audit_docs_consistency.py`, `scripts/common/data-integrity/audit_domain_vocab_4_layer.py`

## 관련 문서

- [Phase-10 Spec](./design-spec/new_meeting_update.md)
- 작업별 문서: [수집](./step1_data-collection.md) · [설정](./step2_config-system.md) · [새 회의 감지](./step3_change-detector.md) · [파이프라인](./step4_meeting-pipeline.md) · [실행 흐름과 검증](./step5_orchestrator-validation.md)

### 다른 Phase
- [Phase-0: Data Collection & Preparation](../phase-0/README.md) — Task 1 이 같은 일을 회의 하나 범위로 한다
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md) — Task 2 가 부른다
- [Phase-2: Resolution Ontology](../phase-2/README.md) — Task 3 이 부른다
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md) — Task 4 가 부른다
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)

## 직접 검토에서 확인한 실행 동작

시나리오 A·C는 Task와 CQ가 모두 통과한 뒤 완료와 성공 이력을 기록합니다. CQ 실패나 오류는 `partial`과 종료 코드 1로 전달합니다. 시나리오 C는 처리 실패 시 exit 1, 상류 미발행으로 대기할 때 exit 3으로 종료하도록 수정했습니다. `--validate-only --dry-run`은 읽기 검증을 수행하지만 리포트와 로그 디렉토리를 만들지 않습니다.

상태와 이력은 임시 파일에 직렬화를 마친 뒤 교체합니다. TDoc 목록 캐시는 파일 내용이 바뀌면 다시 읽고, 입력 복사 목적지의 부모 디렉토리를 준비합니다. `Report/`와 `Reports/`에서 목록을 같은 자리 순위로 찾습니다.

Spec의 Task 4 선행 조건은 Task 1만이지만 구현은 Task 1·2를 요구합니다. Spec §3.0의 독립 실행 설명과 §5.5의 Task 3 실패 시 중단 절차도 서로 다릅니다. 이 기준은 바꾸지 않았습니다. 회의를 직접 지정할 때는 `--auto`를 생략합니다. 현행 CLI는 `--auto`와 회의 ID·`--task`·`--validate-only`를 함께 지정하면 인자 오류로 종료합니다.

임시 자료와 가짜 클라이언트로 39개 회귀 검사 및 목록 탐색 2개 검사를 통과했습니다. 공통 벡터 공간 검사 120/120도 통과했습니다. 실제 다운로드·변환·KG/VDB 적재·라이브 CQ는 실행하지 않았습니다.
