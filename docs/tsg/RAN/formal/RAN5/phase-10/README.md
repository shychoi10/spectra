# RAN5 Phase-10: New Meeting Update Pipeline

> 과거 점검 기록: 아래 코퍼스·회의별 포인트·Neo4j·보강 상태의 상세 수치는 이전 점검 기록입니다. 당시 설정·상태·실행 이력·기존 검증 결과 파일을 읽고 Qdrant 컬렉션 정보만 조회했습니다. Neo4j와 CQ, FTP 및 운영 파이프라인은 재실행하지 않았습니다. 해당 조회의 전체 포인트는 129,394개, 색인 벡터는 127,744개이며 상태는 green, 1024차원 Cosine이었습니다. 당시 상태·이력 해시는 점검 전후 같았습니다. 각 PC의 현재 구축 상태는 직접 조회해 확인합니다.

## 개요

새로 열린 RAN5 회의 하나를 Neo4j 그래프와 Qdrant 벡터 DB 에 추가하는 단일 진입점이다. 회의가 새로 나올 때마다 Phase-0(수집) → Phase-1(TDoc 그래프) → Phase-2(결의 그래프) → Phase-6(TDoc 벡터 DB)를 사람이 차례로 돌리던 일을, `meeting_pipeline.py` 하나가 정해진 순서로 대신 부른다.

이 Phase 는 새 클래스나 새 컬렉션을 만들지 않는다. 각 Phase 의 스크립트를 회의 하나 범위로 호출할 뿐이다.

## 목표

- 새 회의를 FTP 에서 찾아 받고, 변환하고, 그래프와 벡터 DB 에 넣는 과정을 명령 하나로 묶는다.
- 어느 회의를 이미 처리했는지 상태 파일(`incremental_state.json`)에 남겨, 같은 회의를 두 번 넣지 않는다.
- 처리 뒤에 회의 단위 사후 검증(CQ)을 돌려 적재 결과를 확인한다.

## 처리 단계 (Task 1~4)

| Task | 하는 일 | 실제로 부르는 스크립트 | 선행 Task |
|---|---|---|---|
| 1 수집 | FTP 에서 회의 폴더를 받고, 압축을 풀고, DOC · PPT 를 DOCX · PPTX 로 변환한 뒤 다음 Task 입력 파일을 준비한다 | `data-collection/01_download_meeting.py` · `02_extract_meeting.py` · `03_transform_meeting.py` | 없음 |
| 2 TDoc 그래프 | 회사명 정규화, 참조 클래스와 TDoc 인스턴스 JSON-LD 생성을 마치고 SHACL 검사 통과 후 Neo4j에 적재한다 | Phase-1 `jsonld/01_company_normalization.py` · `02_reference_classes.py` · `03_tdoc_instances.py`, 공통 `validate_formal_shacl.py --wg RAN5 --phase 1`, Phase-1 `neo4j/01_load_kg.py` | 1 |
| 3 결의 그래프 | 의장 보고서를 해당 회의만 파싱하고, 결의(Conclusion) · 보고서 안의 표와 그림 · TDoc 별 논의 내용을 Neo4j 에 적재한다 | Phase-2 `report-parser/01_parse_all.py --meetings` · `neo4j/01_load_decisions.py` | 1, 2 |
| 4 TDoc 벡터 DB | 해당 회의 TDoc 을 파싱하고, 그림 · 수식 보강과 청크 갱신 · 재청크를 거쳐 `ran5_tdoc_chunks` 에 적재한다 | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {폴더} --resume --wg RAN5` → `04_enhance_figures.py` · `05_enhance_equations.py` · `06_update_chunks.py` 를 차례로 `--meeting {파싱 폴더} --resume --wg RAN5` → `07_rechunk_all.py --meeting {파싱 폴더} --wg RAN5` → `qdrant/02_load_qdrant.py --resume --meetings {파싱 폴더} --collection ran5_tdoc_chunks --wg RAN5` | 1, 2 |

Task 3 의 RAN5 사정은 다음과 같다.

- 파서는 `ontology/input/tsg/RAN/formal/meetings/RAN5/Final_Report/` 의 의장 보고서 가운데 대상 회의 것만 다시 파싱해 `ontology/output/tsg/RAN/formal/parsed_reports/RAN5/RAN5_{번호}.json` 으로 쓴다. 그 다음 이 폴더의 파싱 결과 **전부**를 읽어 `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/` 의 JSON-LD 네 개(`resolutions_conclusions.jsonld` · `discussions.jsonld` · `tables.jsonld` · `figures.jsonld`)를 새로 쓴다. 파이프라인이 있으면 부르는 `ontology/01_generate_jsonld.py` · `02_load_roles.py` · `03_load_embedded.py` 는 RAN5 에 없다.
- 적재기는 결의를 `Resolution:Conclusion` 노드로, 표와 그림을 `Table`·`Figure` 노드로 넣고, 논의 내용은 노드를 만들지 않고 TDoc 노드의 `discussionText` 속성에 적는다. Agreement · Working Assumption · Summary · SessionNotes · Chart는 이 적재기의 대상에 포함하지 않는다.
- 적재기가 만드는 관계: 결의 → 회의(`MADE_AT`), 결의 → 의제(`RESOLUTION_BELONGS_TO`), 결의 → TDoc(`REFERENCES`·`ABOUT_TDOC`), 결의 → 표·그림(`HAS_TABLE`·`HAS_FIGURE`), 표·그림 → 회의(`CONTAINED_IN`).
- 적재기는 JSON-LD에 없는 Conclusion·Table·Figure 노드를 그래프 전체에서 지웁니다. 다른 회의의 노드를 보존하려면 해당 회의의 파싱 결과가 빠짐없이 남아 있어야 합니다. Spec §3.5의 대상 회의 한정 정리 또는 정리 비활성화 요건과의 차이는 판단 대기에 남겼습니다. 아래 그래프·JSON-LD 차이는 이전 점검 기록입니다.

Task 4 는 03 다음, 적재 전에 Phase-6 의 보강 단계(그림 추출 · 수식 추출 · 청크 갱신 · 재청크, `04`~`07`)를 부른다. 04~07 의 `--meeting` 과 적재기의 `--meetings` 에 넘기는 값(`{파싱 폴더}`)은 파싱 결과 트리(`vectordb/parsed/tdocs/RAN5/`)에 실제로 생긴 폴더 이름이고, 04~07 은 그 이름마다 따로 부른다. 그 폴더가 하나도 없으면 Task 4 는 실패로 끝난다. 차례와 까닭은 [파이프라인](./step4_meeting-pipeline.md) 문서에 있다. 보강 단계를 부르기 전에 처리한 회의에는 보강 결과가 없다(아래 "알려진 한계").

## 실행 방식 (시나리오)

| 시나리오 | 명령 | 하는 일 |
|---|---|---|
| A | `meeting_pipeline RAN5#112` | 지정한 회의 하나를 Task 1~4 순서로 처리하고, 사후 검증을 통과하면 완료로 기록한다 |
| B | `meeting_pipeline RAN5#112 --task 3` | 지정한 Task 하나만 다시 돈다. 선행 Task 가 상태 파일에 완료로 적혀 있어야 한다 |
| C | `meeting_pipeline --auto` | FTP 를 훑어 상태 파일에 없는 회의를 찾고, 오래된 회의부터 시나리오 A 로 처리한다. 하나가 실패하면 뒤 회의는 처리하지 않는다 |
| 검증만 | `meeting_pipeline RAN5#112 --validate-only` | Task 없이 사후 검증만 돌리고 결과를 `validation_{회의}.json` 으로 남긴다 |
| 미리보기 | `--dry-run` | 무엇을 할지만 출력하고 실제로 받거나 쓰지 않는다 |

시나리오 C 는 FTP 회의 폴더 가운데 설정 범위 안에 있고 `processed_meetings` 에 없는 회의를 고른 뒤, 회의마다 `Report/` 아래 의장 보고서 파일을 `core/minutes_recognizer.py` 로 판정한다. 의장 보고서로 알아보는 파일이 있으면 `COMPLETE`, 의장 보고서가 없으면(폴더가 비었거나 회의록이 아닌 것으로 분류된 파일만 있으면) `NOT_READY`, 알아보지 못하는 이름의 파일이 있으면 `UNRECOGNIZED`, 회의 폴더나 회의록 폴더의 목록을 읽지 못하면 `ERROR`(그 아래 한 단계 하위 폴더 조회 실패도 포함) 이다. `COMPLETE`인 회의만 처리하며, `ERROR`는 종료 코드 1로 중단하고 나머지는 사유를 기록해 제외한다.

RAN5 는 게시한 의장 보고서에도 파일 이름에 draft 를 붙인다(예: #112 `draft_R5-264797_RAN5#112_meeting_report_1509.docx`). 그래서 RAN5 판정기는 이름에 draft 가 있어도 `COMPLETE` 로 보고(`DRAFT_IS_A_STATE = False`), RAN5 에서는 `DRAFT` 가 나오지 않는다. 변환 폴더(`derived/`)의 37개 회의를 이 판정기로 돌리면 `COMPLETE` 26개(이름에 draft 가 있는 것 21개, 없는 것 5개: #84 · #88 · #108 · #110 · #111), `NOT_READY` 11개(#92 · #94~#97 · #99 · #100 · #102 · #106 · #107 · #109)다.

RAN5 회의 폴더 이름은 개최지를 붙인다(`TSGR5_76_Berlin` … `TSGR5_99_Incheon`). #100 부터는 밑줄이 두 개다(`TSGR5__100_Toulouse` … `TSGR5__112_Maastricht`). e-meeting 인 #86~#96 은 `TSGR5_86_Electronic` 꼴이다. bis 회의는 없고, 원본 폴더(`source/`)와 변환 폴더(`derived/`)의 회의 폴더는 같은 37개다. Qdrant 의 `meetingId` 는 #86~#96 만 `RAN5#86-e` 꼴이고 나머지는 `RAN5#112` 꼴이다. 그래프의 Meeting 노드도 `meetingNumber` 는 `RAN5#86-e` 꼴이고 `canonicalMeetingNumber` 는 `RAN5#86` 이다. 처리 여부를 비교할 때는 정규화한 이름(`RAN5#86`)을 쓴다.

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
| V-1 | Neo4j(`bolt://localhost:7691`)와 Qdrant(6333) 연결 확인 (`validation/pre_check.py`). `--dry-run` 에서는 건너뛴다 |
| V-2 | 회의 번호 형식(`RAN5#` 뒤 숫자)과 설정한 범위(#76~#112) 안인지 확인 |
| V-3 | 시나리오 B 에서 선행 Task 가 끝났는지 확인 (`validate_task`) |
| V-4 | 이번 실행에 Task 4 가 들어 있을 때만 잰다. Task 4 가 적재하는 `ran5_tdoc_chunks` 의 실제 벡터 차원(Qdrant)이 그 컬렉션 이름에 선언된 인코더의 차원(`scripts/common/common/embedding_registry.py`)과 같은지 확인 (`validation/pre_check.py` 의 `check_embedding_space`). 선언이 없거나, 차원이 다르거나, Qdrant 에 닿지 못하면 멈춘다. 컬렉션이 아직 없으면 잴 것이 없다고 로그에 남기고 통과 |

**V-4 는 상태 기록이 아니라 컬렉션을 잰다.** 예전 V-4 는 상태 파일의 `embedding_model_version`(`openai/text-embedding-3-small`)과 설정 파일의 임베딩 모델(`BAAI/bge-m3`)을 견주었다. 그 기록은 Task 4 가 성공한 뒤에만 고쳐지는데 Task 4 는 V-4 를 통과해야 돌 수 있어서, 두 값이 한 번 어긋나자 시나리오 A · B · C 가 모두 Task 를 시작하기 전에 멈췄다. 그 기록은 컬렉션에 실제로 무엇이 실렸는지를 증명하지도 못한다. 지금 V-4 는 Qdrant 에 `GET /collections/ran5_tdoc_chunks` 를 한 번 보내 실제 벡터 차원을 읽고, `scripts/common/common/embedding_registry.py` 가 그 컬렉션 이름에 선언한 인코더의 차원과 견준다. 이전 점검의 컬렉션 조회 결과는 1024차원으로, 선언된 `bge-m3`의 차원과 같았습니다. 차원이 같다는 것이 같은 모델이라는 증명은 아니다(아래 "알려진 한계"). 미리보기(`--dry-run`)도 이 GET 하나는 보내므로(읽기만 한다), Qdrant 가 꺼져 있으면 Task 4 가 든 미리보기도 V-4 에서 멈춘다. `RAN5#111 --dry-run`의 종료 코드 0은 이전 점검 기록이며, 이번에는 운영 CLI를 돌리지 않았습니다. `--validate-only` 는 `validate()` 를 거치지 않는다.

- Task 4 의 적재기(Phase-6 `qdrant/02_load_qdrant.py`)도 같은 선언으로 인코더를 고른다. Phase-10 은 적재기에 `--collection ran5_tdoc_chunks`(설정의 `qdrant.collections.tdoc_chunks`)를 넘기므로, V-4 가 재는 컬렉션과 적재기가 싣는 컬렉션이 같다.
- Phase-10 은 상태 파일의 `embedding_model_version` 을 더 이상 읽지도 쓰지도 않는다. 상태를 읽어 들일 때 버리고, 다음에 상태를 저장할 때 파일에서 빠진다. 이전 점검에서 읽은 상태 파일에는 이 필드가 남아 있었다.
- 모델·차원·배치는 중앙 embedding registry의 컬렉션 선언을 사용한다. Phase-10/11 설정에 `embedding` 블록을 추가하면 설정 검증에서 오류로 처리한다.
- Spec §4.1 은 V-4 를 Task 4 가 들 때의 실행 거부로 정의한다(이상 상황 E-4).

## 상태 파일·실행 이력 및 이전 점검 기록

이 점검 기록의 자료 출처는 당시 상태 파일 `scripts/tsg/RAN/formal/RAN5/phase-10/config/incremental_state.json`, 실행 기록 `logs/tsg/RAN/formal/RAN5/phase-10/update_history.json`(98건), Qdrant 컬렉션 정보입니다. `meetingId`별 값, RAN5 Neo4j(7691), Phase-6 파싱 결과 `vectordb/parsed/tdocs/RAN5/`의 상세 값은 이전 점검에서 왔습니다.

| 항목 | 값 |
|---|---|
| 처리 완료로 기록된 회의 (`processed_meetings`) | 0개 |
| 회의별 진행 기록 (`meeting_details`) | 25건. `in_progress` 24건, `failed` 1건(#98) |
| `ran5_tdoc_chunks` 전체 포인트 | 129,394, 색인 벡터 127,744, green, 1024차원 Cosine. `meetingId` 37개(#76~#112)는 이전 점검 값입니다 |
| 실행 기록 | 98건, 모두 시나리오 B. 성공 97건, 실패 1건. 돌린 Task 는 Task 3 만 45건, Task 1 만 26건, Task 2 만 25건, Task 4 만 2건 |
| 사후 검증(CQ) 실행 | 실행 기록 98건 모두 `cq_result: N/A`. 로그 디렉토리의 검증 결과는 `validation_RAN5_110.json` 하나다(아래 "그 밖의 기록") |

### 새 회의 처리 기록

#111 · #112 는 시나리오 B 로 Task 를 하나씩 돌렸다. 시나리오 A 를 거치지 않았으므로 `processed_meetings` 에 들어가지 않았고(상태는 `in_progress`), 사후 검증도 돌지 않았다.

| 회의 | Task 1 파일 | Task 2 · 3 소요 | Task 4 | Qdrant 지금 포인트 | 파싱된 TDoc 수 | 그래프 TDoc (`PRESENTED_AT`) | 그래프 결의 · 표 |
|---|---|---|---|---|---|---|---|
| #111 | 수집 2,263 → 변환 뒤 2,295 (새로 변환 32, 이미 변환된 것 1,657) | 95초 · 52초 | 668초, 5,142 포인트 적재(입력 청크 5,142) | 5,142 | 1,559 | 1,660 | 결의 5 · 표 2 |
| #112 | 변환 뒤 1,873 (9초) | 102초 · 59초 | 실행 기록 없음 | 5,693 | 1,517 | 1,642 | 결의 2 · 표 1 |

#112 는 실행 기록과 상태 파일 모두 Task 1~3 까지만 적혀 있다. 그런데 Qdrant 에 #112 포인트 5,693개가 있고, 파싱 결과 폴더(`vectordb/parsed/tdocs/RAN5/RAN5#112`, 항목 1,517개)는 Task 3 기록보다 약 13분 뒤에 만들어졌다. 누가 넣었는지는 기록에 없다.

### 그 밖의 기록

- **#98**: 상태 파일에서는 `failed`(실패 Task 2, "subprocess 실패")이고 완료 Task 목록은 1~4 다. 실행 기록에는 Task 2 실패 1건과 그 뒤 재실행 성공이 있다. Task 완료 기록(`complete_task`)은 상태를 바꾸지 않고 `completed` 로 바꾸는 것은 시나리오 A 의 `complete_meeting` 뿐이라 `failed` 가 그대로 남아 있다. #98 의 Task 4 는 포인트 438개를 새로 넣고 3,922개를 이미 있는 것으로 건너뛰었다(입력 청크 4,363, 빈 청크 3개 제외).
- **이전 회의를 다시 돌린 기록**: 실행 기록의 대상 회의는 25개(#76~#83 · #85~#91 · #93 · #98 · #101 · #103~#105 · #108 · #110 · #111 · #112)다. 이 25개는 판정기가 `COMPLETE` 로 보는 26개에서 #84 를 뺀 것과 같다. #84 가 빠진 이유는 기록에 없다. 상태 파일에서 #88 은 Task 1 만, #98 · #111 은 Task 1~4, 나머지 22개는 Task 1~3 을 마쳤다. 오래된 회의는 대체로 Task 1 → Task 2 → Task 3 을 두 번 돌렸다. Task 1 은 #76~#89 에서 1,171~8,417초, #90 부터는 7~10초 걸렸다.
- **Phase-10 기록으로 설명되지 않는 포인트**: 마지막 Task 4(#98)가 기록한 컬렉션 전체 포인트는 118,457 이고 지금은 129,394 다. 차이 10,937개 가운데 #112 의 5,693개를 포함해 어느 것도 Phase-10 실행 기록에 없다. 예를 들어 #110 은 지금 4,960 포인트인데, 아래 검증 결과 파일에는 4,928 로 적혀 있다.
- **이전 점검에서 그래프와 Phase-2 JSON-LD가 달랐습니다**: 그래프의 Conclusion 은 91개, `resolutions_conclusions.jsonld` 의 결의는 87개다. 그래프에만 있는 것이 7개(#79 · #80 · #84 · #104 · #105 · #109 · #112 각 1개), JSON-LD 에만 있는 것이 3개(#78 2개, #87 1개)다. 표는 둘 다 52개다. 이 차이가 그대로 유지되어 있다면 다음 Task 3 적재가 그래프에만 있는 노드를 삭제할 수 있습니다. 이번에는 그래프 차이를 다시 측정하지 않았습니다.
- **#110 검증 결과(`validation_RAN5_110.json`)**: 13개 모두 통과. 실행 기록의 #110 재실행(Task 1~3)보다 앞선 값이다. 주요 값은 TDoc 1,540, Company 53 · Contact 74 · WorkItem 142 · AgendaItem 325 · Release 4 · Spec 41, 결의 1, 표 1, 포인트 4,928(필수 메타데이터 빠진 것 0, 중복 0)이다. CQ-V3 은 그래프 TDoc 1,540 · 벡터 DB TDoc 1,417 · 벡터 DB 에만 있는 것 0 · 그래프에만 있는 것 123 이고, 123건의 사유는 회의 `Docs/` 에 파일 없음 40, 읽을 수 있는 형식(docx · docm)이 올라온 적 없음 78, 파싱은 됐으나 본문 0 4, 너무 커서 파서가 시간 안에 못 끝냄 1(R5-260010, 24,808 문단 · 4,308 표)이다. 처음 이 검사를 고쳐 돌렸을 때는 그래프에만 있는 130건 중 8건에 사유가 없어 실패했다. 그중 7건(R5-260359 · R5-260360 · R5-260968 · R5-260982 · R5-261588 · R5-261613 · R5-261614)은 DOCX 가 있는데 파싱 결과만 없던 것이라 다시 파싱해 적재했고, 포인트가 3,159 에서 4,928 로 늘었다(지금 Qdrant 에서 이 7건의 포인트 합은 1,769 로 증가분과 같다). 남은 1건이 R5-260010 이다.
- **실행별 로그**: 실행마다 만드는 `{날짜}_{회의}/pipeline.log` 디렉토리는 하나도 남아 있지 않다. 로그 디렉토리는 git 추적 대상이 아니다.
- **`aria2c_download_TSGR5_80_Gothenburg.notfound.txt` · `aria2c_download_TSGR5_82_Athens.notfound.txt`**: #80 · #82 를 받을 때 FTP 목록에는 있는데 서버가 내주지 않은 파일의 주소다. 둘 다 `Docs/the_xlsx_list_is_not_up_to_date` 한 줄이다. `01_download_meeting.py` 가 남긴다.

## CQ (사후 검증)

`validation/post_validate.py` 가 회의 하나를 대상으로 그래프 검사와 벡터 DB 검사를 돈다. Spec §5.3 도 RAN5 에 13개를 정의한다.

| ID | 확인하는 것 |
|---|---|
| CQ-K1 | Meeting 노드 존재 |
| CQ-K2 | TDoc 수 |
| CQ-K2a | Phase-1 기타 노드 (Company · Contact · WorkItem · AgendaItem · Release · Spec) |
| CQ-K3 | 결의(Resolution) 수 |
| CQ-K3a | Summary · SessionNotes (RAN5 에는 둘 다 없다) |
| CQ-K3b | 보고서 안의 내용물 (RAN5 적재 대상은 Table·Figure) |
| CQ-K4 | TDoc → Meeting 관계 무결성 |
| CQ-K5 | TDoc 중복 없음 |
| CQ-K6 | 결의 중복 없음 |
| CQ-V1 | 벡터 DB 포인트 수 |
| CQ-V2 | 필수 메타데이터 무결성 |
| CQ-V3 | 그래프와 벡터 DB 를 잇는 키(tdocNumber)의 대응. 벡터 DB 에만 있는 TDoc 은 0 이어야 하고, 그래프에만 있는 TDoc 은 사유가 설명돼야 한다 |
| CQ-V4 | 벡터 DB 중복 포인트 없음 |

- CQ-K2 는 TDoc 이 1개 이상이면 통과한다. Spec §5.3 은 Task 1 이 파싱한 개수와 같아야 한다고 적었다.
- CQ-K2a 는 WorkingGroup 을 세지 않는다. 코드 설명문과 Spec §5.3 은 WorkingGroup 도 포함한다고 적었다.
- CQ-K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과로 처리하고, 조회 결과가 없으면 실패한다. 값만 기록하며 파서 산출과의 기대 개수 대조는 하지 않는다.
- CQ-V3 은 두 방향을 모두 잰다. 예전 검사는 벡터 DB 에만 있는 TDoc 만 보았기 때문에, 그래프 1,540 · 벡터 DB 1,410 으로 130건이 비어 있는데도 통과로 나왔다(Spec Appendix A). 지금은 그래프에만 있는 TDoc 마다 사유를 붙이고, 사유가 없는 것이 1건이라도 남으면 실패한다. 사유는 원장이 아니라 회의 폴더의 실제 파일을 보고 정한다. `.doc` 은 있는데 변환본이 없으면 `미변환(DRM 포장)` · `미변환(변환 실패)` · `미변환(0바이트)` 로 나눠 세고, 읽을 수 있는 형식이 애초에 올라오지 않은 것만 `파서범위밖`(Spec §1.3 범위 밖)으로 센다. 같은 회의 다른 번호의 문서와 바이트가 같아 파서가 그 번호의 문서로 판별하여 제외한 번호는 `남의문서사본` 으로 센다. #110 의 78건은 모두 `파서범위밖` 이었다.
- CQ-K3 은 Meeting 노드에 의장 보고서가 초안이라는 표시(`_chairman_report_status = "draft"`)가 있으면 판정 없이 통과로 둔다. 지금 RAN5 그래프에는 이 표시가 있는 Meeting 이 없다. 결의가 0개인 회의는 #91 · #92 · #95 · #97 · #98 · #99 · #100 이라, 이 회의들을 검사하면 CQ-K3 이 실패한다. 이 가운데 Phase-10 실행 기록에 있는 것은 #91 · #98 이다.

## 설정

`scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json`

| 항목 | 값 |
|---|---|
| 회의 범위 | #76 ~ #112 |
| FTP 폴더 | `WG5_Test_ex-T1/` |
| Neo4j | `bolt://localhost:7691` |
| Qdrant 컬렉션 | `ran5_tdoc_chunks` (Task 4 대상). `ran5_ts_sections` · `ran5_cr_chunks` · `ran5_tr_sections` 는 Phase-11 이 쓴다 |
| 임베딩 선언 | 중앙 registry가 소유: `BAAI/bge-m3`, 1024차원. 배치는 적재기 계약을 따른다 |
| 원본 · 변환 데이터 | `data/corpus/tsg/RAN/formal/meetings/RAN5/` (`source/` · `derived/`) |
| 로그 | `logs/tsg/RAN/formal/RAN5/phase-10/` |

같은 파일에 Phase-11 설정 블록도 들어 있다. 처리 범위를 확장할 때는 설정과 해당 회의의 원본·변환 입력을 함께 확인한다.

## 알려진 한계

1. **V-4 는 차원만 견준다** — 같은 차원을 내는 다른 인코더로 적재된 컬렉션도 통과한다. 모델이 같다는 것은 Task 4 의 적재기가 V-4 와 같은 선언으로 인코더를 고른다는 데 기댄다(위 "사전 검사").
2. **Task 3 이 실패하면 Task 4 도 돌지 않는다** — `run_all` 은 Task 1~3 중 하나라도 실패하면 거기서 멈춘다. Spec(§3.0 설계 결정)도 Task 3 실패 시 파이프라인을 멈춘다고 적어 코드와 같다.
3. **보강 단계를 부르기 전에 처리한 회의는 보강 결과가 없다** — 지금 Task 4 는 03 과 적재 사이에서 04~07 을 부르지만, 그 전의 Task 4 는 03 과 적재만 불렀다. `vectordb/parsed/tdocs/RAN5/` 에서 #111 · #112 는 04~07 이 남기는 표시(그림 색인의 `image_count`, `equations.json` 의 `enhanced`, `chunks.json` 의 `enhanced_version` 2.0 · `chunk_version` 3.0)가 모두 0개이고, 그림 파일도 없다. `figures/index.json` 이 있는 TDoc 은 #111 1,559개 중 56개, #112 1,517개 중 53개이고(그림 항목 각 128개), `equations.json` 이 있는 것은 각각 163개 · 136개다. Phase-10 기록에 Task 4 가 남은 회의는 #111 과 #98 이고, #112 는 Task 1~3 까지만 있다. #98 은 Task 4 기록이 있어도 TDoc 1,883개 중 1,822개에 `chunk_version` 3.0 이 있다. #109 는 Phase-10 기록이 없는데도 `image_count` 와 `enhanced` 가 1,287개 중 7개 문서에만 있고 `enhanced_version` 2.0 · `chunk_version` 3.0 은 0개라, 이 상태를 모두 Task 4 때문이라고는 말할 수 없다. 파일이 있는 문서 수만으로는 보강 여부를 판단할 수 없습니다. 현행 03은 그림·수식을 검출한 문서뿐 아니라, 기존 색인이나 수식 파일이 있는 문서에도 새 검출 결과를 저장합니다. 새 결과가 빈 목록이면 기존 파일을 빈 목록으로 교체합니다. 이 회의들을 지금 Task 4 로 다시 돌리면, 03 의 `--resume` 이 `chunks.json` 이 있는 문서를 건너뛰어 예전 그림 색인(그림 파일 경로가 빈 항목)이 그대로 남는다. 04 는 같은 규칙으로 다시 얻은 색인이 03 의 색인과 다르면 그 문서를 `stale_03_index` 오류로 세고, 오류가 하나라도 있으면 exit 1 로 Task 4 를 멈춘다. 또 이미 적재한 회의에 07 을 돌리는 셈이라, 실린 포인트와 `chunks.json` 이 어긋날 수 있다([파이프라인](./step4_meeting-pipeline.md) 문서의 "주의"). 둘 다 코드를 읽고 판단한 것이고 돌려 보지는 않았다.
4. **시나리오 A 로 처리하지 않은 회의는 완료로 기록되지 않는다** — `processed_meetings` 가 비어 있어서, 시나리오 C 는 범위(#76~#112) 안 FTP 회의 전부를 새 회의 후보로 잡고, 그중 의장 보고서가 `COMPLETE` 인 회의를 오래된 것부터 다시 처리한다.
5. **개수를 판정하지 않는 검사 셋** — CQ-K2 는 1개 이상만 보고, CQ-K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과한다. RAN5 적재기는 Summary·SessionNotes를 만들지 않으므로 CQ-K3a의 값은 늘 0이다. Table·Figure는 CQ-K3b의 조회 대상이다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-10

# 시나리오 A: 회의 하나를 Task 1~4 로 처리
python3 -m pipelines.meeting_pipeline RAN5#112

# 시나리오 B: Task 하나만 다시 실행
python3 -m pipelines.meeting_pipeline RAN5#112 --task 3

# 시나리오 C: FTP 에서 새 회의를 찾아 차례로 처리
python3 -m pipelines.meeting_pipeline --auto

# 사후 검증만
python3 -m pipelines.meeting_pipeline RAN5#112 --validate-only

# 실제로 받거나 쓰지 않고 할 일만 출력
python3 -m pipelines.meeting_pipeline RAN5#112 --dry-run
```

`--config` 를 주지 않으면 이 디렉토리의 `config/` 를 쓴다. `--config` 값은 `phase-10/` 기준 상대 경로로 해석되므로, 다른 설정 폴더를 쓸 때는 `--config config` 처럼 폴더 이름을 준다. 도움말의 예처럼 WG 이름을 주면 `phase-10/` 아래에서 그 이름의 폴더를 찾다가 "Config 디렉토리 없음"으로 끝난다.

## 문서와 스크립트의 위치

아래 구조는 기본 설정 기준이다. 이전 측정 출처의 상태 파일 경로는 당시 파일 위치이며,
현재 상태 위치와 외부 설정의 경로 규칙은 [설정·상태 안내](step2_config-system.md)를 따른다.

```
docs/tsg/RAN/formal/RAN5/phase-10/
├── README.md                              # 이 문서
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # 작업 1: 수집 스크립트
├── step2_config-system.md                 # 작업 2: 설정·상태 파일
├── step3_change-detector.md               # 작업 3: 새 회의 감지
├── step4_meeting-pipeline.md              # 작업 4: Task 1~4 파이프라인
└── step5_orchestrator-validation.md       # 작업 5: 실행 흐름과 검증

scripts/tsg/RAN/formal/RAN5/phase-10/
├── config/
│   └── pipeline_config.json               # 설정 (Spec §2.1)
├── core/
│   ├── __init__.py
│   ├── config_loader.py                   # 설정·상태 읽기와 쓰기
│   ├── change_detector.py                 # FTP 를 훑어 새 회의 찾기 (Spec §2.3)
│   └── minutes_recognizer.py              # 회의록(의장 보고서) 파일 판정 (git 추적 대상 아님)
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

logs/tsg/RAN/formal/RAN5/phase-10/
├── incremental_state.json                 # 처리 상태 (Spec §2.2, 직접 수정 금지)
├── update_history.json                                  # 실행 기록
├── validation_RAN5_110.json                             # #110 사후 검증 결과
├── aria2c_download_TSGR5_80_Gothenburg.notfound.txt     # #80 수집 때 서버가 내주지 않은 파일
└── aria2c_download_TSGR5_82_Athens.notfound.txt         # #82 수집 때 서버가 내주지 않은 파일
```

## 온톨로지 확장과의 관계

이 Phase 는 클래스나 classType 을 새로 붙이지 않는다. 적재 대상 클래스는 Phase-1 · 2 · 6 의 것이다.

- **온톨로지 스키마**: `ontology/schema/tdoc-ontology.ttl` (RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, ConformanceTest 클래스 포함)
- **Feature 카탈로그**: `ontology/config/feature_catalog.yaml` (공통 Feature 22개, `validation_status: source_grounded`; 정의·관계별 원문 SHA·위치·인용은 `ontology/config/feature_grounding_assertions.json`)
- **도메인 동의어 사전**: 공통 사전 `ontology/config/domain_synonyms_base.json` 과 RAN5 사전 `ontology/config/tsg/RAN/formal/RAN5/domain_synonyms.json`. 두 사전 모두 capability 별칭 36개를 두고 핵심 용어 12개를 모두 등록했다(`scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json` 으로 확인)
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

## 직접 검토에서 수정한 동작

상태·이력은 임시 파일에 쓴 뒤 원자적으로 교체합니다. 회의를 직접 지정할 때는 `--auto`를 생략합니다. 현행 CLI는 `--auto`와 회의 ID·`--task`·`--validate-only`를 함께 지정하면 인자 오류로 종료합니다. 자동 실행 실패·대기는 각각 종료 코드 1·3으로 전파합니다. 미리보기는 로그 디렉토리를 만들지 않습니다. 목록 판독 캐시는 파일 지문을 포함하며, 입력 복사에 필요한 부모 디렉토리를 먼저 만듭니다. 다운로더 미리보기는 받다 만 파일을 지우지 않고, 실제 다운로드는 aria2c 설치 여부를 먼저 확인합니다. 다운로드 상대 경로는 회의 범위와 로컬 목적지 안인지 검증합니다. 해제기는 Report·Reports를 처리하며, 변환기는 복사 시 공유 inode를 보존하고 PPT 성공에 종료 코드와 비어 있지 않은 산출물 모두를 요구합니다.

사전·사후 Neo4j 쿼리는 READ 세션의 읽기 트랜잭션 안에서 결과를 끝까지 읽습니다. Cypher와 CQ 판정 기준은 유지했습니다. 격리 검증 39건·후보 폴더 검증 2건·공통 임베딩 공간 검증 120건과 pyflakes가 통과했습니다. 실제 입력·산출물과 DB를 쓰는 검증은 실행하지 않았습니다.
