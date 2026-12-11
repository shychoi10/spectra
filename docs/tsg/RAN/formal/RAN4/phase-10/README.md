# RAN4 Phase-10: New Meeting Update Pipeline

## 개요

새로 열린 RAN4 회의 하나를 Neo4j 그래프와 Qdrant 벡터 DB 에 추가하는 단일 진입점이다. 회의가 새로 나올 때마다 Phase-0(수집) → Phase-1(TDoc 그래프) → Phase-2(결의 그래프) → Phase-6(TDoc 벡터 DB)를 사람이 차례로 돌리던 일을, `meeting_pipeline.py` 하나가 정해진 순서로 대신 부른다.

이 Phase 는 새 클래스나 새 컬렉션을 만들지 않는다. 각 Phase 의 스크립트를 회의 하나 범위로 호출할 뿐이다.

## 목표

- 새 회의를 FTP 에서 찾아 받고, 변환하고, 그래프와 벡터 DB 에 넣는 과정을 명령 하나로 묶는다.
- 어느 회의를 이미 처리했는지 상태 파일(`incremental_state.json`)에 남겨, 같은 회의를 두 번 넣지 않는다.
- 처리 뒤에 회의 단위 사후 검증(CQ)을 돌려 적재 결과를 확인한다.

## 처리 단계 (Task 1~4)

| Task | 하는 일 | 실제로 부르는 스크립트 | 선행 Task |
|---|---|---|---|
| 1 수집 | FTP 에서 회의 폴더를 받고, 압축을 풀고, DOC · PPT 를 DOCX · PPTX 로 변환한 뒤 다음 Task 입력 파일을 준비한다 | `data-collection/01_download_meeting.py` · `02_extract_meeting.py` · `03_transform_meeting.py` | 없음 |
| 2 TDoc 그래프 | 회사명 정규화, 참조 클래스와 TDoc 인스턴스 JSON-LD 생성을 마치고 SHACL 검사 통과 후 Neo4j에 적재한다 | Phase-1 `jsonld/01_company_normalization.py` · `02_reference_classes.py` · `03_tdoc_instances.py`, 공통 `validate_formal_shacl.py --wg RAN4 --phase 1`, Phase-1 `neo4j/01_load_kg.py` | 1 |
| 3 결의 그래프 | 의장 보고서를 해당 회의만 파싱하고 결의(Agreement · Conclusion · Working Assumption)와 보고서 안의 표 · 그림 · 차트를 Neo4j 에 적재한다 | Phase-2 `report-parser/01_parse_all.py --meetings` · `neo4j/01_load_decisions.py` | 1, 2 |
| 4 TDoc 벡터 DB | 해당 회의 TDoc 을 파싱하고, 그림 · 수식 보강과 청크 갱신 · 재청크를 거쳐 `ran4_tdoc_chunks` 에 적재한다 | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {폴더} --resume --wg RAN4` → `04_enhance_figures.py` · `05_enhance_equations.py` · `06_update_chunks.py` 를 차례로 `--meeting {파싱 폴더} --resume --wg RAN4` → `07_rechunk_all.py --meeting {파싱 폴더} --wg RAN4` → `qdrant/02_load_qdrant.py --resume --meetings {파싱 폴더} --collection ran4_tdoc_chunks --wg RAN4` | 1, 2 |

Task 3 의 RAN4 사정은 다음과 같다.

- RAN4 파서는 대상 회의만 다시 파싱하고, `ontology/output/tsg/RAN/formal/instances/phase-2/RAN4/` 의 JSON-LD 여섯 개(결의 셋 · `tables.jsonld` · `figures.jsonld` · `charts.jsonld`)에서 그 회의 항목만 바꿔 쓴다. 파이프라인이 있으면 부르는 `ontology/01_generate_jsonld.py` · `02_load_roles.py` · `03_load_embedded.py` 는 RAN4 에 없다.
- 적재기는 JSON-LD 에 없는 결의 · Table · Figure · Chart 노드를 지운다. 다른 회의 항목이 기존 JSON-LD 에 모두 남아 있는 경우에만 비대상 회의 노드 보존을 기대할 수 있다. 현재 DB와 입력 전체가 일치하는지는 여기서 검증하지 않았다.
- 적재기가 만드는 관계: 결의 → 회의(`MADE_AT`), 결의 → 의제(`RESOLUTION_BELONGS_TO`), 결의 → TDoc(`REFERENCES`), 결의 → 표·그림·차트(`HAS_TABLE`·`HAS_FIGURE`·`HAS_CHART`), 표 · 그림 · 차트 → 회의(`CONTAINED_IN`). Moderator 요약(Summary)과 SessionNotes 는 만들지 않는다.

Task 4 는 03 다음, 적재 전에 Phase-6 의 보강 단계(그림 추출 · 수식 추출 · 청크 갱신 · 재청크, `04`~`07`)를 부른다. 04~07 의 `--meeting` 과 적재기의 `--meetings` 에 넘기는 값(`{파싱 폴더}`)은 파싱 결과 트리(`vectordb/parsed/tdocs/RAN4/`)에 실제로 생긴 폴더 이름이고, 04~07 은 그 이름마다 따로 부른다. 그 폴더가 하나도 없으면 Task 4 는 실패로 끝난다. 차례와 까닭은 [파이프라인](./step4_meeting-pipeline.md) 문서에 있다. 보강 단계를 부르기 전에 처리한 회의에는 보강 결과가 없다(아래 "알려진 한계").

## 실행 방식 (시나리오)

| 시나리오 | 명령 | 하는 일 |
|---|---|---|
| A | `meeting_pipeline RAN4#120` | 지정한 회의 하나를 Task 1~4 순서로 처리하고, 사후 검증을 통과하면 완료로 기록한다 |
| B | `meeting_pipeline RAN4#120 --task 3` | 지정한 Task 하나만 다시 실행한다. 선행 Task 가 상태 파일에 완료로 적혀 있어야 한다 |
| C | `meeting_pipeline --auto` | FTP 를 훑어 상태 파일에 없는 회의를 찾고, 오래된 회의부터 시나리오 A 로 처리한다. 하나가 실패하면 뒤 회의는 처리하지 않는다 |
| 검증만 | `meeting_pipeline RAN4#120 --validate-only` | Task 없이 사후 검증만 돌리고 결과를 `validation_{회의}.json` 으로 남긴다 |
| 미리보기 | `--dry-run` | 무엇을 할지만 출력하고 실제로 받거나 쓰지 않는다 |

시나리오 C 는 FTP 회의 폴더 가운데 설정 범위 안에 있고 `processed_meetings` 에 없는 회의를 고른 뒤, 회의마다 `Report/` 아래 의장 보고서 파일을 `core/minutes_recognizer.py` 로 판정한다. 최종본이나 Tdoc 번호 형태의 게시본이 있으면 `COMPLETE`, 초안만 있으면 `DRAFT`, 의장 보고서가 없으면(폴더가 비었거나 회의록이 아닌 것으로 분류된 파일만 있으면) `NOT_READY`, 알아보지 못하는 이름의 파일이 있으면 `UNRECOGNIZED`, 회의 폴더나 회의록 폴더의 목록을 읽지 못하면 `ERROR`(그 아래 한 단계 하위 폴더 조회 실패도 포함) 이다. `COMPLETE`인 회의만 처리하며, `ERROR`는 종료 코드 1로 중단하고 나머지는 사유를 기록해 제외한다.

RAN4 회의 폴더 이름은 bis 와 e-meeting 표기가 여러 가지로 섞여 있다(`TSGR4_78Bis` · `TSGR4_94_eBis` · `TSGR4_98bis_e` · `TSGR4_101-bis-e` · `TSGR4_104bis-e` · `TSGR4_108bis`, e-meeting 은 `TSGR4_94_e` · `TSGR4_99-e`). 원본 폴더(`source/`)에는 같은 회의의 폴더가 두 개씩 남은 경우가 셋 있다(`TSGR4_94` 와 `TSGR4_94_e`, `TSGR4_94Bis` 와 `TSGR4_94_eBis`, `TSGR4_95` 와 `TSGR4_95_e`). 변환 폴더(`derived/`)에는 `_e` 쪽만 있다. 시나리오 C 는 같은 회의로 정규화되는 폴더가 둘 이상이면 `Docs/` 에 있는 문서 이름 수가 많은 쪽을 고르고, 버리는 쪽에만 있는 문서 이름을 로그에 남긴다. 어느 한 폴더라도 `Docs/` 목록 조회에 실패하면 종료 코드 1로 중단한다. Qdrant 의 `meetingId` 도 `RAN4#78Bis` · `RAN4#94bis-e` · `RAN4#101-bis-e` · `RAN4#108bis` 처럼 표기가 섞여 있다. 처리 여부를 비교할 때는 정규화한 이름(`RAN4#117`)을 쓴다.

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
| V-1 | Neo4j(`bolt://localhost:7690`)와 Qdrant(6333) 연결 확인 (`validation/pre_check.py`). `--dry-run` 에서는 건너뛴다 |
| V-2 | 회의 번호가 설정한 범위(#78~#120) 안인지 확인 |
| V-3 | 시나리오 B 에서 선행 Task 가 끝났는지 확인 (`validate_task`) |
| V-4 | 이번 실행에 Task 4 가 들어 있을 때만 잰다. Task 4 가 적재하는 `ran4_tdoc_chunks` 의 실제 벡터 차원(Qdrant)이 그 컬렉션 이름에 선언된 인코더의 차원(`scripts/common/common/embedding_registry.py`)과 같은지 확인 (`validation/pre_check.py` 의 `check_embedding_space`). 선언이 없거나, 차원이 다르거나, Qdrant 에 닿지 못하면 멈춘다. 컬렉션이 아직 없으면 잴 것이 없다고 로그에 남기고 통과 |

**V-4 는 상태 기록이 아니라 컬렉션을 잰다.** 예전 V-4 는 상태 파일의 `embedding_model_version`(`openai/text-embedding-3-small`)과 설정 파일의 임베딩 모델(`BAAI/bge-m3`)을 견주었다. 그 기록은 Task 4 가 성공한 뒤에만 고쳐지는데 Task 4 는 V-4 를 통과해야 돌 수 있어서, 두 값이 한 번 어긋나자 시나리오 A · B · C 가 모두 Task 를 시작하기 전에 멈췄다. 그 기록은 컬렉션에 실제로 무엇이 실렸는지를 증명하지도 못한다. 지금 V-4 는 Qdrant 에 `GET /collections/ran4_tdoc_chunks` 를 한 번 보내 실제 벡터 차원을 읽고, `scripts/common/common/embedding_registry.py` 가 그 컬렉션 이름에 선언한 인코더의 차원과 견준다. 이전 점검에서 조회한 두 값은 1024 = 1024(`bge-m3`)였다. 차원이 같다는 것이 같은 모델이라는 증명은 아니다(아래 "알려진 한계"). 미리보기(`--dry-run`)도 이 GET 하나는 보내므로(읽기만 한다), Qdrant 가 꺼져 있으면 Task 4 가 든 미리보기도 V-4 에서 멈춘다. `RAN4#119 --dry-run`의 종료 코드 0과 상태·이력 불변은 이전 점검 기록이다. `--validate-only` 는 `validate()` 를 거치지 않는다.

- Task 4 의 적재기(Phase-6 `qdrant/02_load_qdrant.py`)도 같은 선언으로 인코더를 고른다. Phase-10 은 적재기에 `--collection ran4_tdoc_chunks`(설정의 `qdrant.collections.tdoc_chunks`)를 넘기므로, V-4 가 재는 컬렉션과 적재기가 싣는 컬렉션이 같다.
- Phase-10 은 상태 파일의 `embedding_model_version` 을 더 이상 읽지도 쓰지도 않는다. 상태를 읽어 들일 때 버리고, 다음에 상태를 저장할 때 파일에서 빠진다. 이전 점검에서 읽은 상태 파일에는 이 필드가 남아 있었다.
- 모델·차원·배치는 중앙 embedding registry의 컬렉션 선언을 사용한다. Phase-10/11 설정에 `embedding` 블록을 추가하면 설정 검증에서 오류로 처리한다.
- Spec §4.1 은 V-4 를 Task 4 가 포함된 경우의 실행 거부로 정의한다(이상 상황 E-4).

## 기록 상태와 이전 실측

아래 그래프·회의별 포인트·파싱 트리 수치는 이전 문서에 기록된 실측이며 이번 직접 검토에서 재측정하지 않았습니다. 상태 파일과 실행 이력 집계, 컬렉션 전체 포인트·차원은 다시 확인했습니다. 이전 측정 출처: 당시 상태 파일 `scripts/tsg/RAN/formal/RAN4/phase-10/config/incremental_state.json`, 실행 기록 `logs/tsg/RAN/formal/RAN4/phase-10/update_history.json`(136건), Qdrant `ran4_tdoc_chunks` 의 `meetingId` 값, RAN4 Neo4j(7690) 직접 조회, Phase-6 파싱 결과 `vectordb/parsed/tdocs/RAN4/`.

| 항목 | 값 |
|---|---|
| 처리 완료로 기록된 회의 (`processed_meetings`) | 1개, #117. 시나리오 A 로 끝낸 회의가 아니라 상태 파일의 메모(`_reset_note`)대로 손으로 넣은 것이다(아래 "그 밖의 기록") |
| 회의별 진행 기록 (`meeting_details`) | 42건. `in_progress` 30건, `failed` 12건 |
| `ran4_tdoc_chunks` 전체 포인트 | 681,378 (1024차원, Cosine). `meetingId` 61개(#78~#119) |
| 실행 기록 | 136건. 시나리오 B 135건, 시나리오 A 1건. 성공 122건, 실패 13건, 일부 실패(`partial`) 1건. 돌린 Task 는 Task 1 만 63건, Task 3 만 35건, Task 2 만 23건, Task 4 만 14건, Task 1~3 1건 |
| 사후 검증(CQ) 실행 | 실행 기록 136건 모두 `cq_result: N/A`. 로그 디렉토리에 `validation_*.json` 은 없다 |

### 새 회의 처리 기록

#118 · #118bis · #119 는 시나리오 B 로 Task 를 하나씩 돌려 Task 1~4 를 모두 마쳤다. 시나리오 A 를 거치지 않았으므로 `processed_meetings` 에 들어가지 않았고(상태는 `in_progress`), 사후 검증도 돌지 않았다.

| 회의 | Task 1 파일 (수집 → 변환 뒤) | Task 4 적재 포인트 | Task 4 소요 | Qdrant 지금 포인트 | 파싱된 TDoc 수 | TDoc 당 청크 |
|---|---|---|---|---|---|---|
| #118 | 3,685 → 3,693 | 12,213 (입력 12,215, 빈 청크 2개 제외) | 598초 | 12,213 | 2,511 | 4.9 |
| #118bis | 4,690 → 4,698 | 8,791 (입력 8,793, 빈 청크 2개 제외) | 227초 | 8,791 | 1,615 | 5.4 |
| #119 | 60,062 → 60,086 | 11,339 (입력 11,340, 빈 청크 1개 제외) | 417초 | 11,339 | 2,338 | 4.8 |

Task 2 는 회의마다 약 243~251초, Task 3 은 약 19~30초 걸렸다. #119 의 파일 수가 큰 것은 `Docs/` 에 JSON 파일이 많아서다(변환 폴더에 JSON 57,527개, DOCX 2,368개). TDoc 당 청크 수는 이웃 회의(#116 4.5 · #116bis 5.5 · #117 5.3)와 같은 범위다. 그래프에서 이 회의에 `PRESENTED_AT` 으로 이어진 TDoc 은 #118 2,699개, #118bis 1,952개, #119 2,463개다.

세 회의 모두 그래프에 결의 · 표 · 그림 · 차트가 0개다. Phase-2 README 가 적은 대로 이 세 회의의 의장 보고서는 결정을 `Decision:` 줄로만 적고, RAN4 파서는 이 줄을 읽지 않는다. 의장 보고서 파일은 있다(#118 `R4-2603201_MeetingReport_RAN4#118.docx`, #118bis `R4-2605201_Meeting Report_RAN4#118-bis.docx`, #119 `R4-2610001_Meeting Report_RAN4#119.docx`).

### 그 밖의 기록

- **#117**: 상태 파일에서는 `failed`(실패 Task 4, "subprocess 실패")이고 완료 Task 목록은 1~4 다. `_reset_note` 는 #117 을 `--validate-only` 로 검사해 13개 중 11개 통과(K3 결의 0, V3 3건)했고, Phase-11 의 V-4 선행 조건을 맞추려고 완료로 표시했다고 적었다. 그 검증 결과 파일은 없다. 실행 기록에는 시나리오 A(Task 1~3) 일부 실패 1건(Task 1 수치만 남음), Task 4 실패 1건(0초), Task 4 성공 2건(각 1초, 적재 수치 없음), Task 1 재실행 1건이 있다. Qdrant 의 #117 포인트 14,163개를 Phase-10 이 넣었다는 기록은 없고, 누가 넣었는지는 기록에 사유가 없다.
- **`failed` 로 남은 11개 회의**: #108 · #109 · #110 · #110bis · #111 · #112 · #112bis · #113 · #114 · #114bis · #116 은 Task 1 이 한 번 실패해 상태가 `failed` 가 됐다. 그 뒤 Task 1 을 다시 돌려 성공했지만(#116 은 실패 2번), Task 완료 기록(`complete_task`)은 상태를 바꾸지 않고 `completed` 로 바꾸는 것은 시나리오 A 의 `complete_meeting` 뿐이라 `failed` 가 그대로 남아 있다.
- **이전 회의를 다시 돌린 기록**: 상태 파일에 기록된 42개 회의 가운데 22개는 Task 1 만, 8개(#94 · #100 · #101 · #101bis · #102 · #106 · #107 · #108bis)는 Task 1~3 을 돌렸다. #86 · #88 · #90 · #91 · #103 · #104 · #104bis · #105 는 Task 1~4 를 돌렸고, Task 4 는 대부분의 포인트를 이미 있는 것으로 건너뛰었다(#86 · #103 · #104 · #104bis · #105 는 새로 넣은 포인트 0개, #88 66개, #90 101개, #91 233개).
- **실행별 로그**: 실행마다 만드는 `{날짜}_{회의}/pipeline.log` 디렉토리는 하나도 남아 있지 않다. 로그 디렉토리는 git 추적 대상이 아니다.
- **`aria2c_download_TSGR4_116.notfound.txt`**: #116 을 받을 때 FTP 목록에는 있는데 서버가 내주지 않은(404) 파일 16개의 주소다. `01_download_meeting.py` 가 남긴다.

아래 이전 그래프 값과 그 값에 기초한 CQ 예측은 현재 재검증 결과가 아닙니다.

## CQ (사후 검증)

`validation/post_validate.py` 가 회의 하나를 대상으로 그래프 검사와 벡터 DB 검사를 돈다. Spec §5.3 도 RAN4 에 13개를 정의한다.

| ID | 확인하는 것 |
|---|---|
| CQ-K1 | Meeting 노드 존재 |
| CQ-K2 | TDoc 수 |
| CQ-K2a | Phase-1 기타 노드 (Company · Contact · WorkItem · AgendaItem · Release · Spec) |
| CQ-K3 | Resolution 수 |
| CQ-K3a | Summary · SessionNotes (RAN4 에는 둘 다 없다) |
| CQ-K3b | Embedded Content (Figure · Table · Chart) |
| CQ-K4 | TDoc → Meeting 관계 무결성 |
| CQ-K5 | TDoc 중복 없음 |
| CQ-K6 | Resolution 중복 없음 |
| CQ-V1 | 벡터 DB 포인트 수 |
| CQ-V2 | 필수 메타데이터 무결성 |
| CQ-V3 | 그래프와 벡터 DB 를 잇는 키(tdocNumber)의 대응. 벡터 DB 에만 있는 TDoc 은 0 이어야 하고, 그래프에만 있는 TDoc 은 사유가 설명돼야 한다 |
| CQ-V4 | 벡터 DB 중복 포인트 없음 |

- CQ-K2 는 TDoc 이 1개 이상이면 통과한다. Spec §5.3 은 Task 1 이 파싱한 개수와 같아야 한다고 적었다.
- CQ-K2a 는 WorkingGroup 을 세지 않는다. Spec §5.3 은 WorkingGroup 도 포함한다.
- CQ-K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과로 처리하고, 조회 결과가 없으면 실패한다. 값만 기록하며 파서 산출과의 기대 개수 대조는 하지 않는다.
- CQ-K3 은 Meeting 노드에 의장 보고서가 초안이라는 표시(`_chairman_report_status = "draft"`)가 있으면 판정 없이 통과로 둔다. 지금 그래프에서 이 표시가 있는 것은 #115 · #116 · #116bis · #117 이고, #118 · #118bis · #119 에는 없다. 그래서 이 세 회의를 지금 검사하면 결의 0 으로 CQ-K3 이 실패한다.

## 설정

`scripts/tsg/RAN/formal/RAN4/phase-10/config/pipeline_config.json`

| 항목 | 값 |
|---|---|
| 회의 범위 | #78 ~ #120 |
| FTP 폴더 | `WG4_Radio/` |
| Neo4j | `bolt://localhost:7690` |
| Qdrant 컬렉션 | `ran4_tdoc_chunks` (Task 4 대상). `ran4_ts_sections` · `ran4_cr_chunks` · `ran4_tr_sections` 는 Phase-11 이 쓴다 |
| 임베딩 선언 | 중앙 registry가 소유: `BAAI/bge-m3`, 1024차원. 배치는 적재기 계약을 따른다 |
| 원본 · 변환 데이터 | `data/corpus/tsg/RAN/formal/meetings/RAN4/` (`source/` · `derived/`) |
| 로그 | `logs/tsg/RAN/formal/RAN4/phase-10/` |

같은 파일에 Phase-11 설정 블록도 들어 있다. 원본과 변환 폴더에 #120 폴더는 아직 없다.

## 알려진 한계

1. **V-4 는 차원만 견준다** — 같은 차원을 내는 다른 인코더로 적재된 컬렉션도 통과한다. 모델이 같다는 것은 Task 4 의 적재기가 V-4 와 같은 선언으로 인코더를 고른다는 데 기댄다(위 "사전 검사").
2. **Task 3 이 실패하면 Task 4 도 돌지 않는다** — `run_all` 은 Task 1~3 중 하나라도 실패하면 거기서 멈춘다. RAN4 Spec(§3.0 설계 결정)도 Task 3 실패 시 파이프라인을 멈춘다고 적어 코드와 같다.
3. **보강 단계를 부르기 전에 처리한 회의는 보강 결과가 없다** — 지금 Task 4 는 03 과 적재 사이에서 04~07 을 부르지만, 그 전의 Task 4 는 03 과 적재만 불렀다. Task 4 실행 기록이 있는 #118 · #118bis · #119 는 `vectordb/parsed/tdocs/RAN4/` 에서 04~07 이 남기는 표시(그림 색인의 `image_count`, `equations.json` 의 `enhanced`, `chunks.json` 의 `enhanced_version` 2.0 · `chunk_version` 3.0)가 모두 0개이고, 그림 파일도 없다. 세 회의의 TDoc 6,464개 중 `figures/index.json` 이 있는 것은 1,262개(그림 항목 4,176개), `equations.json` 이 있는 것은 1,229개다. Phase-10 이 Task 4 를 돌린 적 없는 #116 · #116bis 는 TDoc 3,119개 · 1,795개 모두 두 파일과 `image_count` · `enhanced` 가 있고(`enhanced_version` 2.0 · `chunk_version` 3.0 은 두 회의에도 0개다), 그림 항목 6,230개 중 6,049개 · 2,737개 중 2,658개에 그림 파일 경로가 있다. 파일이 있는 문서 수만으로는 보강 여부를 판단할 수 없습니다. 현행 03은 그림·수식을 검출한 문서뿐 아니라, 기존 색인이나 수식 파일이 있는 문서에도 새 검출 결과를 저장합니다. 새 결과가 빈 목록이면 기존 파일을 빈 목록으로 교체합니다. 이 회의들을 지금 Task 4 로 다시 돌리면, 03 의 `--resume` 이 `chunks.json` 이 있는 문서를 건너뛰어 예전 그림 색인(그림 파일 경로가 빈 항목)이 그대로 남는다. 04 는 같은 규칙으로 다시 얻은 색인이 03 의 색인과 다르면 그 문서를 `stale_03_index` 오류로 세고, 오류가 하나라도 있으면 exit 1 로 Task 4 를 멈춘다. 또 이미 적재한 회의에 07 을 돌리는 셈이라, 실린 포인트와 `chunks.json` 이 어긋날 수 있다([파이프라인](./step4_meeting-pipeline.md) 문서의 "주의"). 둘 다 코드를 읽고 판단한 것이고 돌려 보지는 않았다.
4. **시나리오 A 로 처리하지 않은 회의는 완료로 기록되지 않는다** — 위 과거 기록에서 #117은 완료 목록과 실패 상세 상태가 함께 있다. 현재 시나리오 C는 실패 상세 상태를 반영해 #117도 재처리 후보에 포함하고, 그중 의장 보고서가 `COMPLETE` 인 회의를 오래된 것부터 다시 처리한다.
5. **개수를 판정하지 않는 검사 셋** — CQ-K2 는 1개 이상만 보고, CQ-K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과한다. RAN4 적재기는 Summary 와 SessionNotes 를 만들지 않으므로 CQ-K3a 의 값은 늘 0 이다.
6. **Spec 의 일부 내용이 지금 코드 · 설정과 다르다**
   - §3.3의 Phase-2 v2 수치(Figure 28, Chart 13, Table 1,388)와 Phase-2 README의 수치(Table 1,481·Figure 32·Chart 13)는 서로 다른 시점의 점검 기록이다.
   - §5.3 의 CQ-K2 · K2a 는 위 "CQ" 참고.
   - RAN4 Spec 에는 Appendix A(검증 항목 표)가 없다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-10

# 시나리오 A: 회의 하나를 Task 1~4 로 처리
python3 -m pipelines.meeting_pipeline RAN4#120

# 시나리오 B: Task 하나만 다시 실행
python3 -m pipelines.meeting_pipeline RAN4#120 --task 3

# 시나리오 C: FTP 에서 새 회의를 찾아 차례로 처리
python3 -m pipelines.meeting_pipeline --auto

# 사후 검증만
python3 -m pipelines.meeting_pipeline RAN4#120 --validate-only

# 실제로 받거나 쓰지 않고 할 일만 출력
python3 -m pipelines.meeting_pipeline RAN4#120 --dry-run
```

`--config` 를 주지 않으면 이 디렉토리의 `config/` 를 쓴다. `--config` 값은 `phase-10/` 기준 상대 경로로 해석되므로, 다른 설정 폴더를 쓸 때는 `--config config` 처럼 폴더 이름을 준다. 도움말의 예처럼 WG 이름을 주면 `phase-10/` 아래에서 그 이름의 폴더를 찾다가 "Config 디렉토리 없음"으로 끝난다.

## 문서와 스크립트의 위치

아래 구조는 기본 설정 기준이다. 이전 측정 출처의 상태 파일 경로는 당시 파일 위치이며,
현재 상태 위치와 외부 설정의 경로 규칙은 [설정·상태 안내](step2_config-system.md)를 따른다.

```
docs/tsg/RAN/formal/RAN4/phase-10/
├── README.md                              # 이 문서
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # 작업 1: 수집 스크립트
├── step2_config-system.md                 # 작업 2: 설정·상태 파일
├── step3_change-detector.md               # 작업 3: 새 회의 감지
├── step4_meeting-pipeline.md              # 작업 4: Task 1~4 파이프라인
└── step5_orchestrator-validation.md       # 작업 5: 실행 흐름과 검증

scripts/tsg/RAN/formal/RAN4/phase-10/
├── config/
│   └── pipeline_config.json               # 설정 (Spec §2.1)
├── core/
│   ├── __init__.py
│   ├── config_loader.py                   # 설정·상태 읽기와 쓰기
│   ├── change_detector.py                 # FTP 를 훑어 새 회의 찾기 (Spec §2.3)
│   └── minutes_recognizer.py              # 회의록(의장 보고서) 파일 판정을 한 곳에 모은 모듈
├── data-collection/
│   ├── 01_download_meeting.py             # FTP 다운로드
│   ├── 02_extract_meeting.py              # 압축 풀기
│   └── 03_transform_meeting.py            # DOC · PPT → DOCX · PPTX 변환 (LibreOffice)
├── pipelines/
│   ├── __init__.py
│   └── meeting_pipeline.py                # 진입점, Task 1~4 (Spec §3)
└── validation/
    ├── __init__.py
    ├── pre_check.py                       # V-1 연결 확인 (Spec §4.1)
    └── post_validate.py                   # 사후 검증 CQ (Spec §5.3)

logs/tsg/RAN/formal/RAN4/phase-10/
├── incremental_state.json                 # 처리 상태 (Spec §2.2, 직접 수정 금지)
├── update_history.json                    # 실행 기록
└── aria2c_download_TSGR4_116.notfound.txt # #116 수집 때 서버가 내주지 않은 파일 목록
```

## 온톨로지 확장과의 관계

이 Phase 는 클래스나 classType 을 새로 붙이지 않는다. 적재 대상 클래스는 Phase-1 · 2 · 6 의 것이다.

- **온톨로지 스키마**: `ontology/schema/tdoc-ontology.ttl` (RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, ConformanceTest 클래스 포함)
- **Feature 카탈로그**: `ontology/config/feature_catalog.yaml` (공통 Feature 22개, `validation_status: source_grounded`; 정의·관계별 원문 SHA·위치·인용은 `ontology/config/feature_grounding_assertions.json`)
- **도메인 동의어 사전**: 공통 사전 `ontology/config/domain_synonyms_base.json` 과 RAN4 사전 `ontology/config/tsg/RAN/formal/RAN4/domain_synonyms.json`. 두 사전 모두 capability 별칭 36개를 두고 핵심 용어 12개를 모두 등록했다(`scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json` 으로 확인)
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

## 직접 검토 메모

원본 상태 파일과 실행 기록은 변경하지 않았습니다. 임시 파일을 이용한 실행·저장 검사 39개와 Report/Reports 목록 후보 검사 2개가 통과했고, phase-10 pyflakes 진단은 없었습니다. 운영 파이프라인과 Neo4j CQ는 실행하지 않았습니다.

다시 읽은 상태 파일은 processed 1개, meeting_details 42개(실패 12개·진행 30개)입니다. 실행 이력 136건은 성공 122건·실패 13건·partial 1건이며, CQ는 모두 N/A입니다. 현재 컬렉션 GET은 681,378포인트·indexed 680,704·green·1024차원 Cosine을 반환했습니다. 회의별 포인트 및 Neo4j 노드 수는 재조회하지 않았습니다.

회의를 직접 지정할 때는 `--auto`를 생략합니다. 현행 CLI는 `--auto`와 회의 ID·`--task`·`--validate-only`를 함께 지정하면 인자 오류로 종료합니다. dry-run은 로그 기반 디렉터리와 검증 결과 파일을 만들지 않습니다. 자동 실행 실패는 종료 코드 1, 원본 자료 미발행 대기는 3으로 전달합니다. 상태·실행 이력은 임시 파일을 완성한 뒤 교체하며, 입력 승격 전에 목적지 부모를 만듭니다. 검증용 Cypher는 READ 세션과 execute_read 안에서 결과를 읽습니다. CQ 판정식은 바꾸지 않았습니다.
