# RAN3 Phase-10: New Meeting Update Pipeline

## 개요

새로 열린 RAN3 회의 하나를 Neo4j 그래프와 Qdrant 벡터 DB 에 추가하는 단일 진입점이다. 회의가 새로 나올 때마다 Phase-0(수집) → Phase-1(TDoc 그래프) → Phase-2(결의 그래프) → Phase-6(TDoc 벡터 DB)를 사람이 차례로 돌리던 일을, `meeting_pipeline.py` 하나가 정해진 순서로 대신 부른다.

이 Phase 는 새 클래스나 새 컬렉션을 만들지 않는다. 각 Phase 의 스크립트를 회의 하나 범위로 호출할 뿐이다.

## 목표

- 새 회의를 FTP 에서 찾아 받고, 변환하고, 그래프와 벡터 DB 에 넣는 과정을 명령 하나로 묶는다.
- 어느 회의를 이미 처리했는지 상태 파일(`incremental_state.json`)에 남겨, 같은 회의를 두 번 넣지 않는다.
- 처리 뒤에 회의 단위 사후 검증(CQ)을 돌려 적재 결과를 확인한다.

## 처리 단계 (Task 1~4)

| Task | 하는 일 | 실제로 부르는 스크립트 | 선행 Task |
|---|---|---|---|
| 1 수집 | FTP 에서 회의 폴더를 받고, 압축을 풀고, DOC · PPT 를 DOCX · PPTX 로 변환한 뒤 다음 Task 입력 파일을 준비한다 | `data-collection/01_download_meeting.py` · `02_extract_meeting.py` · `03_transform_meeting.py` | 없음 |
| 2 TDoc 그래프 | 회사명 정규화, 참조 클래스와 TDoc 인스턴스 JSON-LD 생성을 마치고 SHACL 검사 통과 후 Neo4j에 적재한다 | Phase-1 `jsonld/01_company_normalization.py` · `02_reference_classes.py` · `03_tdoc_instances.py`, 공통 `validate_formal_shacl.py --wg RAN3 --phase 1`, Phase-1 `neo4j/01_load_kg.py` | 1 |
| 3 결의 그래프 | 의장 보고서를 해당 회의만 파싱하고 결의(Agreement · Conclusion · Working Assumption), Moderator 요약(Summary), 표(Table)를 Neo4j 에 적재한다 | Phase-2 `report-parser/01_parse_all.py --meetings` · `neo4j/01_load_decisions.py` | 1, 2 |
| 4 TDoc 벡터 DB | 해당 회의 TDoc 을 파싱하고, 그림 · 수식 보강과 청크 갱신 · 재청크를 거쳐 `ran3_tdoc_chunks` 에 적재한다 | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {폴더} --resume --wg RAN3` → `04_enhance_figures.py` · `05_enhance_equations.py` · `06_update_chunks.py` 를 차례로 `--meeting {파싱 폴더} --resume --wg RAN3` → `07_rechunk_all.py --meeting {파싱 폴더} --wg RAN3` → `qdrant/02_load_qdrant.py --resume --meetings {파싱 폴더} --collection ran3_tdoc_chunks --wg RAN3` | 1, 2 |

Task 3 의 RAN3 사정은 다음과 같다.

- RAN3 파서는 파싱한 뒤 JSON-LD 까지 직접 만든다. 대상 회의만 다시 파싱하지만 JSON-LD 는 `ontology/output/tsg/RAN/formal/parsed_reports/RAN3/` 의 회의별 파일 전부로 다시 만들어 `ontology/output/tsg/RAN/formal/instances/phase-2/RAN3/` 에 쓴다(결의 셋 · `summaries.jsonld` · `tables.jsonld` · `figures.jsonld`). 그래서 파이프라인이 있으면 부르는 `ontology/01_generate_jsonld.py` 는 RAN3 에 없고, `02_load_roles.py` · `03_load_embedded.py` 도 없다.
- 적재기는 JSON-LD 에 없는 결의 · Summary · Table · Figure 노드를 지운다. 다른 회의 노드를 보존하려면 해당 회의의 파싱 결과가 JSON-LD 생성 입력에 모두 남아 있어야 한다.
- 적재기가 만드는 관계: 결의 → 의제(`RESOLUTION_BELONGS_TO`), Summary → 의제(`BELONGS_TO`), 결의 → 회의(`MADE_AT`), Summary → 회의(`PRESENTED_AT`), 결의 → TDoc(`REFERENCES`), 결의 → 표·그림(`HAS_TABLE`·`HAS_FIGURE`), 표·그림 → 회의(`CONTAINED_IN`), Summary → 회사(`MODERATED_BY`). Summary 는 `Tdoc:Summary` 레이블로 `summaryId` 를 키로 만든 별도 노드이고, Phase-1 TDoc 노드와 합쳐지지 않는다.

Task 4 는 03 다음, 적재 전에 Phase-6 의 보강 단계(그림 추출 · 수식 추출 · 청크 갱신 · 재청크, `04`~`07`)를 부른다. 04~07 의 `--meeting` 과 적재기의 `--meetings` 에 넘기는 값(`{파싱 폴더}`)은 파싱 결과 트리(`vectordb/parsed/tdocs/RAN3/`)에 실제로 생긴 폴더 이름이고, 04~07 은 그 이름마다 따로 부른다. 그 폴더가 하나도 없으면 Task 4 는 실패로 끝난다. 차례와 까닭은 [파이프라인](./step4_meeting-pipeline.md) 문서에 있다. 보강 단계를 부르기 전에 처리한 회의에는 보강 결과가 없다(아래 "알려진 한계").

## 실행 방식 (시나리오)

| 시나리오 | 명령 | 하는 일 |
|---|---|---|
| A | `meeting_pipeline RAN3#133` | 지정한 회의 하나를 Task 1~4 순서로 처리하고, 사후 검증을 통과하면 완료로 기록한다 |
| B | `meeting_pipeline RAN3#133 --task 3` | 지정한 Task 하나만 다시 실행한다. 선행 Task 가 상태 파일에 완료로 적혀 있어야 한다 |
| C | `meeting_pipeline --auto` | FTP 를 훑어 상태 파일에 없는 회의를 찾고, 오래된 회의부터 시나리오 A 로 처리한다. 하나가 실패하면 뒤 회의는 처리하지 않는다 |
| 검증만 | `meeting_pipeline RAN3#133 --validate-only` | Task 없이 사후 검증만 실행합니다. `--dry-run`을 함께 주면 결과 파일을 쓰지 않습니다 |
| 미리보기 | `--dry-run` | 무엇을 할지만 출력하고 실제로 받거나 쓰지 않는다 |

RAN3 회의 폴더 이름은 bis 표기가 네 가지로 섞여 있다(`TSGR3_105bis` · `TSGR3_107bis_e` · `TSGR3_117bis-e` · `TSGR3_131-bis`). 상태 파일의 `processed_meetings` 와 Qdrant 의 `meetingId` 는 폴더 이름 형태를 그대로 담고, 처리 여부를 비교할 때는 정규화한 이름으로 비교한다.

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
| V-1 | Neo4j(`bolt://localhost:7689`)와 Qdrant(6333) 연결 확인 (`validation/pre_check.py`). `--dry-run` 에서는 건너뛴다 |
| V-2 | 회의 번호가 설정한 범위(#91~#133) 안인지 확인 |
| V-3 | 시나리오 B 에서 선행 Task 가 끝났는지 확인 (`validate_task`) |
| V-4 | 이번 실행에 Task 4 가 들어 있을 때만 잰다. Task 4 가 적재하는 `ran3_tdoc_chunks` 의 실제 벡터 차원(Qdrant)이 그 컬렉션 이름에 선언된 인코더의 차원(`scripts/common/common/embedding_registry.py`)과 같은지 확인 (`validation/pre_check.py` 의 `check_embedding_space`). 선언이 없거나, 차원이 다르거나, Qdrant 에 닿지 못하면 멈춘다. 컬렉션이 아직 없으면 잴 것이 없다고 로그에 남기고 통과 |

**V-4 는 상태 기록이 아니라 컬렉션을 잰다.** 예전 V-4 는 상태 파일의 `embedding_model_version`(`openai/text-embedding-3-small`)과 설정 파일의 임베딩 모델(`BAAI/bge-m3`)을 견주었다. 그 기록은 Task 4 가 성공한 뒤에만 고쳐지는데 Task 4 는 V-4 를 통과해야 돌 수 있어서, 두 값이 한 번 어긋나자 시나리오 A · B · C 가 모두 Task 를 시작하기 전에 멈췄다. 그 기록은 컬렉션에 실제로 무엇이 실렸는지를 증명하지도 못한다. 지금 V-4 는 Qdrant 에 `GET /collections/ran3_tdoc_chunks` 를 한 번 보내 실제 벡터 차원을 읽고, `scripts/common/common/embedding_registry.py` 가 그 컬렉션 이름에 선언한 인코더의 차원과 견준다. 이전 점검의 컬렉션 GET 응답은 1024차원으로, 선언된 차원과 같았습니다. 당시 모델 자체의 동일성은 확인하지 않았습니다. 차원이 같다는 것이 같은 모델이라는 증명은 아니다(아래 "알려진 한계"). 미리보기(`--dry-run`)도 이 GET 하나는 보내므로(읽기만 한다), Qdrant 가 꺼져 있으면 Task 4 가 든 미리보기도 V-4 에서 멈춘다. `RAN3#132 --dry-run`의 종료 코드 0과 상태·이력 불변은 이전 점검 기록이다. `--validate-only` 는 `validate()` 를 거치지 않는다.

- Task 4 의 적재기(Phase-6 `qdrant/02_load_qdrant.py`)도 같은 선언으로 인코더를 고른다. Phase-10 은 적재기에 `--collection ran3_tdoc_chunks`(설정의 `qdrant.collections.tdoc_chunks`)를 넘기므로, V-4 가 재는 컬렉션과 적재기가 싣는 컬렉션이 같다.
- Phase-10 은 상태 파일의 `embedding_model_version` 을 더 이상 읽지도 쓰지도 않는다. 상태를 읽어 들일 때 버리고, 다음에 상태를 저장할 때 파일에서 빠진다. 이전 점검에서 읽은 상태 파일에는 이 필드가 남아 있었다.
- 모델·차원·배치는 중앙 embedding registry의 컬렉션 선언을 사용한다. Phase-10/11 설정에 `embedding` 블록을 추가하면 설정 검증에서 오류로 처리한다.
- Spec §4.1 은 V-4 를 Task 4 가 들 때의 실행 거부로 정의한다(이상 상황 E-4).

## 저장된 상태와 과거 실행 기록

아래 실행 수치는 이전 점검 기록입니다. 당시 상태·이력 파일을 읽고 Qdrant 컬렉션 정보를 GET으로 조회했으며, Neo4j CQ와 운영 파이프라인은 실행하지 않았습니다. 각 PC의 현재 구축 상태는 직접 조회해 확인합니다.

기존 수치의 출처: 당시 상태 파일 `scripts/tsg/RAN/formal/RAN3/phase-10/config/incremental_state.json`, 실행 기록 `logs/tsg/RAN/formal/RAN3/phase-10/update_history.json`(82건), Qdrant `ran3_tdoc_chunks` 의 `meetingId` 필터 개수. RAN3 Neo4j(7689)는 꺼져 있어서 Task 2 · 3 이 그래프에 남긴 결과는 확인하지 못했다.

| 항목 | 값 |
|---|---|
| 처리 완료로 기록된 회의 (`processed_meetings`) | 55개, #91 ~ #130. 이 범위에서 #105bis · #117bis 는 빠져 있다 |
| 회의별 진행 기록 (`meeting_details`) | 22건. #131 은 `failed`, 나머지 21건은 `in_progress` |
| `ran3_tdoc_chunks` 전체 포인트 | 과거 이력은 253,627개이고, 이후 점검의 GET 응답은 348,191개입니다. 해당 GET 응답의 차원은 1024, 거리는 Cosine입니다 |
| 실행 기록 | 82건, 모두 시나리오 B. 성공 81건, 실패 1건. 돌린 Task 는 Task 3 만 31건, Task 1 만 30건, Task 2 만 17건, Task 4 만 4건 |
| 사후 검증(CQ) 실행 | 실행 기록 82건 모두 `cq_result: N/A`. 따로 남은 검증 기록은 `--validate-only` 로 만든 `validation_RAN3_130.json` 하나다(아래 "그 밖의 기록") |

### 과거 새 회의 처리 기록

#131 · #131bis · #132 는 시나리오 B 로 Task 를 하나씩 돌려 Task 1~4 를 모두 마쳤다. 시나리오 A 를 거치지 않았으므로 `processed_meetings` 에 들어가지 않았고, 사후 검증도 돌지 않았다.

| 회의 | Task 1 입력 파일 | Task 4 적재 포인트 | Task 4 소요 | 당시 Qdrant 조회 포인트 | TDoc 수 | TDoc 당 청크 |
|---|---|---|---|---|---|---|
| #131 | 944 | 2,686 | 190초 | 2,686 | 814 | 3.3 |
| #131bis | 696 | 2,538 (입력 2,539, 빈 청크 1개 제외) | 178초 | 2,538 (`meetingId` 는 `RAN3#131-bis`) | 609 | 4.2 |
| #132 | 651 | 2,647 (입력 2,648, 빈 청크 1개 제외) | 207초 | 2,647 | 587 | 4.5 |

Task 2 는 회의마다 약 144~164초, Task 3 은 약 15~25초 걸렸다. TDoc 당 청크 수는 Phase-6 로 넣은 이웃 회의(#124 4.0 · #129 7.1 · #130 4.1)와 같은 범위다.

이 세 회의의 결의 수(지금 디스크의 Phase-2 파싱 결과 `ontology/output/tsg/RAN/formal/parsed_reports/RAN3/`, Phase-2 를 다시 파싱하면 바뀐다):

| 회의 | Agreement | Conclusion | Working Assumption | Summary | 표 |
|---|---|---|---|---|---|
| #131 | 20 | 0 | 0 | 15 | 0 |
| #131bis | 39 | 0 | 0 | 12 | 1 |
| #132 | 41 | 0 | 0 | 12 | 0 |

### 그 밖의 과거 기록

- **#131 의 `failed` 상태**: 첫 Task 1 실행이 0초 만에 "subprocess 실패"로 끝나 상태가 `failed` 가 됐다. 그 뒤 Task 1~4 를 다시 돌려 모두 성공했지만, Task 완료 기록(`complete_task`)은 상태를 바꾸지 않고 `completed` 로 바꾸는 것은 시나리오 A 의 `complete_meeting` 뿐이라 `failed` 가 그대로 남아 있다.
- **#105bis · #117bis**: 시나리오 B 로 Task 1~3 만 돌렸고 `processed_meetings` 에 없다. Qdrant 에는 Phase-6 가 직접 넣은 포인트가 있다(#105bis 5,025개, #117bis 3,422개, `meetingId` 는 `RAN3#117bis-e`).
- **이미 처리 완료로 기록된 회의를 다시 돌린 기록**: #91 · #91bis · #92 · #97 · #98 · #104 · #107 · #121bis · #125 · #125bis · #129 는 Task 1~3, #93 · #93bis · #122 · #123 · #127bis 는 Task 1 만, #124 는 Task 1~4 를 다시 돌렸다. #124 의 Task 4 는 포인트 3,864개를 모두 이미 있는 것으로 건너뛰었다(1초).
- **`validation_RAN3_130.json`**: #130 을 `--validate-only` 로 검사한 기록이다. 13개 중 12개 통과, CQ-K3(결의 수)만 0 으로 실패했다. 기록 안의 메모는 "RAN3 Resolution 은 #124 이후 0"이라고 적었지만, 지금 디스크의 파싱 결과에는 #124~#127bis · #129 · #130 에 Agreement 가 있다(#130 은 Agreement 22, Summary 15). 그 밖의 값: TDoc 885개(K2), 벡터 DB 포인트 3,223개(V1, 지금 Qdrant 는 3,529개), 그래프 885 · 벡터 DB 856 TDoc(V3). 그래프가 꺼져 있어 지금 그래프에 결의가 몇 개 있는지는 확인하지 못했다.
- **#99bis 13/13 통과 주장**: 과거 설명의 전체 실행·CQ 13개 통과 주장은 당시 실행 기록으로 확인하지 못했습니다. `step5_orchestrator-validation.md`의 저장된 검증 기록 절에도 이 확인 범위를 구분해 두었습니다.

## CQ (사후 검증)

`validation/post_validate.py` 가 회의 하나를 대상으로 그래프 검사와 벡터 DB 검사를 돈다. Spec §5.3 도 RAN3 에 13개를 정의한다.

| ID | 확인하는 것 |
|---|---|
| CQ-K1 | Meeting 노드 존재 |
| CQ-K2 | TDoc 수 |
| CQ-K2a | Phase-1 기타 노드 |
| CQ-K3 | Resolution 수 |
| CQ-K3a | Summary · SessionNotes (RAN3 에 SessionNotes 는 없다) |
| CQ-K3b | Embedded Content (RAN3 적재 대상은 Table·Figure) |
| CQ-K4 | TDoc → Meeting 관계 무결성 |
| CQ-K5 | TDoc 중복 없음 |
| CQ-K6 | Resolution 중복 없음 |
| CQ-V1 | 벡터 DB 포인트 수 |
| CQ-V2 | 필수 메타데이터 무결성 |
| CQ-V3 | 그래프와 벡터 DB 를 잇는 키(tdocNumber)의 대응 |
| CQ-V4 | 벡터 DB 중복 포인트 없음 |

- CQ-K2 는 TDoc 이 1개 이상이면 통과한다. Spec §5.3 은 Task 1 이 파싱한 개수와 같아야 한다고 적었다.
- CQ-K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과로 처리하고, 조회 결과가 없으면 실패한다. 값만 기록하며 파서 산출과의 기대 개수 대조는 하지 않는다.
- CQ-K3a는 Summary를 `(Summary)-[:PRESENTED_AT]->(Meeting)`으로 셉니다. 현행 RAN3 적재기도 같은 관계를 생성합니다. 과거 #130 기록의 Summary 0과 당시 파싱 결과 15개는 저장된 서로 다른 단계의 관측이며, 현재 그래프의 적재 수를 뜻하지 않습니다.
- CQ-K3 은 의장 보고서가 아직 초안이면 판정 없이 통과로 둔다.

## 설정

`scripts/tsg/RAN/formal/RAN3/phase-10/config/pipeline_config.json`

| 항목 | 값 |
|---|---|
| 회의 범위 | #91 ~ #133 |
| FTP 폴더 | `WG3_Iu/` |
| Neo4j | `bolt://localhost:7689` |
| Qdrant 컬렉션 | `ran3_tdoc_chunks` (Task 4 대상). `ran3_ts_sections` · `ran3_cr_chunks` · `ran3_tr_sections` 는 Phase-11 이 쓴다 |
| 임베딩 선언 | 중앙 registry가 소유: `BAAI/bge-m3`, 1024차원. 배치는 적재기 계약을 따른다 |
| 원본 · 변환 데이터 | `data/corpus/tsg/RAN/formal/meetings/RAN3/` (`source/` · `derived/`) |
| 로그 | `logs/tsg/RAN/formal/RAN3/phase-10/` |

같은 파일에 Phase-11 설정 블록도 들어 있다.

## 알려진 한계

1. **V-4 는 차원만 견준다** — 같은 차원을 내는 다른 인코더로 적재된 컬렉션도 통과한다. 모델이 같다는 것은 Task 4 의 적재기가 V-4 와 같은 선언으로 인코더를 고른다는 데 기댄다(위 "사전 검사").
2. **Task 3 이 실패하면 Task 4 도 돌지 않는다** — `run_all` 은 Task 1~3 중 하나라도 실패하면 거기서 멈춘다. RAN3 Spec(§3.0 R-T34)도 Task 3 실패 시 Task 4 를 돌리지 않는다고 적어 코드와 같다.
3. **보강 단계를 부르기 전에 처리한 회의는 보강 결과가 없다** — 지금 Task 4 는 03 과 적재 사이에서 04~07 을 부르지만, 그 전의 Task 4 는 03 과 적재만 불렀다. Task 4 실행 기록이 있는 #131 · #131bis · #132 는 `vectordb/parsed/tdocs/RAN3/` 에서 04~07 이 남기는 표시(그림 색인의 `image_count`, `equations.json` 의 `enhanced`, `chunks.json` 의 `enhanced_version` 2.0 · `chunk_version` 3.0)가 모두 0개이고, 그림 파일도 없다. 세 회의의 TDoc 2,010개 중 `figures/index.json` 이 있는 것은 658개(그림 항목 1,614개), `equations.json` 이 있는 것은 13개다. #129 · #130 은 TDoc 1,045개 · 857개 모두 두 파일과 `image_count` · `enhanced` 가 있고, 그림 항목 2,125개 중 1,455개 · 2,094개 중 1,611개에 그림 파일 경로가 있다. 파일이 있는 문서 수만으로는 보강 여부를 판단할 수 없습니다. 현행 03은 그림·수식을 검출한 문서뿐 아니라, 기존 색인이나 수식 파일이 있는 문서에도 새 검출 결과를 저장합니다. 새 결과가 빈 목록이면 기존 파일을 빈 목록으로 교체합니다. 이 회의들을 지금 Task 4 로 다시 돌리면, 03 의 `--resume` 이 `chunks.json` 이 있는 문서를 건너뛰어 예전 그림 색인(그림 파일 경로가 빈 항목)이 그대로 남는다. 04 는 같은 규칙으로 다시 얻은 색인이 03 의 색인과 다르면 그 문서를 `stale_03_index` 오류로 세고, 오류가 하나라도 있으면 exit 1 로 Task 4 를 멈춘다. 또 이미 적재한 회의에 07 을 돌리는 셈이라, 실린 포인트와 `chunks.json` 이 어긋날 수 있다([파이프라인](./step4_meeting-pipeline.md) 문서의 "주의"). 둘 다 코드를 읽고 판단한 것이고 돌려 보지는 않았다.
4. **시나리오 B 로만 처리한 회의는 완료로 기록되지 않는다** — #131 · #131bis · #132 와 #105bis · #117bis 는 `processed_meetings` 에 없어서, 시나리오 C 가 이 다섯 회의(FTP 에 #133 이 올라와 있으면 그것까지)를 다시 새 회의로 잡는다.
5. **개수를 판정하지 않는 검사 셋** — CQ-K2 는 1개 이상만 보고, CQ-K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과한다. Summary의 회의 연결은 적재기와 CQ가 모두 `PRESENTED_AT`를 사용합니다.
6. **Spec 의 일부 내용이 지금 코드와 다르다**
   - §3.0 R-T34 는 Task 지정 옵션을 `--tasks 4` 로 적었지만 코드는 `--task` 다. 실패 상태를 `FAILED_AT_TASK3` 로 적는다고 했지만 코드는 `partial` · `failed` 를 쓰고, 건너뛴 CQ 목록(`skipped_cqs`)은 구현되어 있지 않다.
   - Task 3 적재기는 Figure와 `HAS_FIGURE`를 지원한다. §3.3의 SessionNotes·Chart·`promotedTo`는 이 적재기의 대상에 포함하지 않는다.
   - RAN3 Spec 에는 Appendix A(검증 항목 표)가 없다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-10

# 시나리오 A: 회의 하나를 Task 1~4 로 처리
python3 -m pipelines.meeting_pipeline RAN3#133

# 시나리오 B: Task 하나만 다시 실행
python3 -m pipelines.meeting_pipeline RAN3#133 --task 3

# 시나리오 C: FTP 에서 새 회의를 찾아 차례로 처리
python3 -m pipelines.meeting_pipeline --auto

# 사후 검증만
python3 -m pipelines.meeting_pipeline RAN3#133 --validate-only

# 실제로 받거나 쓰지 않고 할 일만 출력
python3 -m pipelines.meeting_pipeline RAN3#133 --dry-run
```

`--config`를 주지 않으면 이 디렉토리의 `config/`를 사용합니다. 절대 경로를 받으며 상대 경로는 `phase-10/` 기준입니다. 회의를 직접 지정할 때는 `--auto`를 생략합니다. 현행 CLI는 `--auto`와 회의 ID·`--task`·`--validate-only`를 함께 지정하면 인자 오류로 종료합니다.

## 문서와 스크립트의 위치

아래 구조는 기본 설정 기준이다. 이전 측정 출처의 상태 파일 경로는 당시 파일 위치이며,
현재 상태 위치와 외부 설정의 경로 규칙은 [설정·상태 안내](step2_config-system.md)를 따른다.

```
docs/tsg/RAN/formal/RAN3/phase-10/
├── README.md                              # 이 문서
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # 작업 1: 수집 스크립트
├── step2_config-system.md                 # 작업 2: 설정·상태 파일
├── step3_change-detector.md               # 작업 3: 새 회의 감지
├── step4_meeting-pipeline.md              # 작업 4: Task 1~4 파이프라인
└── step5_orchestrator-validation.md       # 작업 5: 실행 흐름과 검증

scripts/tsg/RAN/formal/RAN3/phase-10/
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

logs/tsg/RAN/formal/RAN3/phase-10/
├── incremental_state.json                 # 처리 상태 (Spec §2.2, 직접 수정 금지)
├── update_history.json                    # 실행 기록
└── validation_RAN3_130.json               # #130 사후 검증 결과
```

## 온톨로지 확장과의 관계

이 Phase 는 클래스나 classType 을 새로 붙이지 않는다. 적재 대상 클래스는 Phase-1 · 2 · 6 의 것이다.

- **온톨로지 스키마**: `ontology/schema/tdoc-ontology.ttl` (RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, ConformanceTest 클래스 포함)
- **Feature 카탈로그**: `ontology/config/feature_catalog.yaml` (공통 Feature 22개, `validation_status: source_grounded`; 정의·관계별 원문 SHA·위치·인용은 `ontology/config/feature_grounding_assertions.json`)
- **도메인 동의어 사전**: 공통 사전 `ontology/config/domain_synonyms_base.json` 과 RAN3 사전 `ontology/config/tsg/RAN/formal/RAN3/domain_synonyms.json`. 두 사전 모두 capability 별칭 36개를 두고 핵심 용어 12개를 모두 등록했다(`scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json` 으로 확인)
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

## 과거 점검 기록

이전 점검의 Qdrant GET은 포인트 348,191, 인덱스 벡터 358,613, 상태 `green`을 반환했습니다. 두 개수를 그대로 기록하며, 당시 이 차이의 원인은 확인하지 않았습니다. 당시 상태와 이력은 변경하지 않았습니다.

당시 수정의 임시 데이터 검사는 39개, 보고서 후보 검사는 2개가 통과했고 pyflakes 오류는 없었습니다. CQ 질의 문자열은 수정 전후 같습니다. 현재 실행 결과와 구분합니다.

Task 3 실패 시 Task 4 실행 중단은 RAN3 Spec R-T34의 규칙입니다. 설계의 `FAILED_AT_TASK3`·`skipped_cqs`와 현행 상태·CQ 판정의 차이는 위 「알려진 한계」에 구분했습니다.
