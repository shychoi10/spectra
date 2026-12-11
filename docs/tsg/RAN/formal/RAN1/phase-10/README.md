# RAN1 Phase-10: New Meeting Update Pipeline

## 개요

새로 열린 RAN1 회의 하나를 Neo4j 그래프와 Qdrant 벡터 DB 에 추가하는 단일 진입점이다. 회의가 새로 나올 때마다 Phase-0(수집) → Phase-1(TDoc 그래프) → Phase-2(결의 그래프) → Phase-6(TDoc 벡터 DB)를 사람이 차례로 돌리던 일을, `meeting_pipeline.py` 하나가 정해진 순서로 대신 부른다.

각 Phase의 기존 클래스·컬렉션을 사용하며, 대상 회의의 수집과 적재를 조율한다. Task 2는 전체 입력을, Task 3은 전체 파싱 결과를 다시 생성·적재하므로 아래 Task별 범위를 확인한다.

## 목표

- 새 회의를 FTP 에서 찾아 받고, 변환하고, 그래프와 벡터 DB 에 넣는 과정을 명령 하나로 묶는다.
- 회의별 처리 상태를 `incremental_state.json`에 남기고, 자동 감지에서 완료 회의와 재시도할 회의를 구분한다.
- 처리 뒤에 회의 단위 사후 검증(CQ 13개, Spec §5.3)을 돌려 적재 결과를 확인한다.

## 처리 단계 (Task 1~4)

| Task | 하는 일 | 실제로 부르는 스크립트 | 선행 Task |
|---|---|---|---|
| 1 수집 | FTP 에서 회의 폴더를 받고, 압축을 풀고, 아직 변환하지 않은 DOC 가 남아 있으면 DOCX 로 변환한다. 끝나면 TDoc 목록 엑셀과 회의록을 `ontology/input/tsg/RAN/formal/meetings/RAN1/` 의 `TDoc_List/` · `Final_Report/` 로 복사한다 | `data-collection/01_download_meeting.py` · `02_extract_meeting.py` · `03_transform_meeting.py` | 없음 |
| 2 TDoc 그래프 | 회사명 정규화, 참조 클래스와 TDoc 인스턴스 JSON-LD 생성을 마치고 SHACL 검사 통과 후 Neo4j에 적재한다. 회의 하나만이 아니라 전체를 다시 만들고 MERGE로 넣는다 | Phase-1 `jsonld/01_company_normalization.py` · `02_reference_classes.py` · `03_tdoc_instances.py`, 공통 `validate_formal_shacl.py --wg RAN1 --phase 1`, Phase-1 `neo4j/01_load_kg.py` | 1 |
| 3 결의 그래프 | 회의록을 해당 회의만 파싱하고, 파싱 결과 전체로 JSON-LD 를 다시 만든 뒤 결의(Agreement · Conclusion · Working Assumption)와 그 부속 노드를 Neo4j 에 적재한다 | Phase-2 `report-parser/01_parse_all.py --meetings` · `scripts/tsg/RAN/formal/RAN1/phase-2/ontology/01_generate_jsonld.py` · `neo4j/01_load_decisions.py` · `02_load_roles.py` · `03_load_embedded.py` | 1, 2 |
| 4 TDoc 벡터 DB | 해당 회의 TDoc 을 파싱하고, 그림 · 수식 보강과 청크 갱신 · 재청크를 거쳐 `ran1_tdoc_chunks` 에 적재한다 | Phase-6 `tdoc-parser/03_parse_full_scope.py --meetings {폴더} --resume --wg RAN1` → `04_enhance_figures.py` · `05_enhance_equations.py` · `06_update_chunks.py` 를 차례로 `--meeting {파싱 폴더} --resume --wg RAN1` → `07_rechunk_all.py --meeting {파싱 폴더} --wg RAN1` → `qdrant/02_load_qdrant.py --resume --meetings {파싱 폴더} --collection ran1_tdoc_chunks --wg RAN1` | 1, 2 |

- Task 1 을 다시 돌릴 때, 회의 데이터를 이미 다운로드했고 회의록도 확보한 경우 `01_download_meeting.py` 에 `--skip-report-check` 를 붙여 FTP 에 회의록 발행 여부를 다시 묻지 않는다. 승인된 회의록은 다음 회의의 `Docs/` 에 TDoc 으로 올라오므로, 회의록은 자기 회의 폴더뿐 아니라 RAN1 수집 트리 전체의 `Docs/` 에서도 찾는다.
- Task 3 의 `01_load_decisions.py` 는 JSON-LD 에 없는 결의 노드를 지운다. 그래서 JSON-LD 를 회의 하나가 아니라 파싱 결과 전체로 다시 만든다.
- Task 4 는 03 다음, 적재 전에 Phase-6 의 보강 단계(그림 추출 · 수식 추출 · 청크 갱신 · 재청크, `04`~`07`)를 부른다. 04~07 의 `--meeting` 과 적재기의 `--meetings` 에 넘기는 값(`{파싱 폴더}`)은 파싱 결과 트리(`vectordb/parsed/tdocs/RAN1/`)에 실제로 생긴 폴더 이름이고, 04~07 은 그 이름마다 따로 부른다. 그 폴더가 하나도 없으면 Task 4 는 실패로 끝난다. 차례와 까닭은 [파이프라인](./step4_meeting-pipeline.md) 문서에 있다. 보강 단계를 부르기 전에 처리한 회의에는 보강 결과가 없다(아래 "운영 범위와 후속 확인").

## 실행 방식 (시나리오)

| 시나리오 | 명령 | 하는 일 |
|---|---|---|
| A | `meeting_pipeline RAN1#125` | 지정한 회의 하나를 Task 1~4 순서로 처리하고, 사후 검증을 통과하면 완료로 기록한다 |
| B | `meeting_pipeline RAN1#125 --task 3` | 지정한 Task 하나만 다시 실행한다. 선행 Task 가 상태 파일에 완료로 적혀 있어야 한다. 처리 완료로 기록하지 않고 사후 검증도 돌지 않는다 |
| C | `meeting_pipeline --auto` | FTP를 훑어 처리 목록과 상세 상태에서 재처리할 회의를 찾고, 회의록이 COMPLETE인 회의를 오래된 순서로 처리한다. 회의마다 사전 검사를 다시 거친다. 하나가 실패하면 뒤 회의는 처리하지 않는다 |
| 검증만 | `meeting_pipeline RAN1#125 --validate-only` | Task 없이 사후 검증만 돌리고 결과를 `logs/tsg/RAN/formal/RAN1/phase-10/validation_{회의}.json`(`#` 는 `_` 로 바꿈)으로 남긴다. 사전 검사(V-0~V-4)를 거치지 않는다 |
| 미리보기 | `--dry-run` | 연결 확인(V-1)을 건너뛰고, 스크립트를 실제로 부르지 않고 할 일만 출력한다. 로그 폴더와 실행 기록도 남기지 않는다 |

완료 기록과 재시도는 아래 [완료 판정과 재시도](#완료-판정과-재시도)를 따릅니다.

하위 스크립트가 종료 코드 3을 반환하면 수집 대상 자료가 아직 게시되지 않은 대기 상태로 처리한다. 이때 회의 상태는 `not_ready` 가 되고 이유가 함께 적힌다.

## 완료 판정과 재시도

시나리오 A·C는 Task 1~4와 CQ를 차례로 실행합니다. CQ 결과가 한 개 이상이고 모두 통과하며 결과 파일 저장과 검증기 종료까지 마치면 회의를 완료로 기록합니다. CQ 실패나 오류는 실행 이력에 `partial`로 남기고 종료 코드 1을 반환합니다. Task 완료 내역은 보존하며, 해당 회의는 다음 자동 감지에서 다시 처리할 수 있습니다.

재처리를 시작할 때 해당 회의의 이전 전체 완료 표시를 해제합니다. 이력을 읽을 때 `in_progress`·`failed`·`not_ready` 상세 상태도 반영하며, 같은 회의의 옛 별칭과 정본 ID 기록이 함께 있으면 정본 ID의 기록을 우선합니다. Task 단독 실행은 전체 완료를 새로 기록하지 않습니다.

자동 감지에서 FTP 루트·회의록·회의록 하위 폴더 또는 중복 회의 폴더의 `Docs/` 목록 조회에 실패하면 원인을 출력하고 종료 코드 1로 중단합니다. 정상 조회 결과가 비었거나 회의록이 아직 게시되지 않은 경우는 신규 대상 없음으로 처리합니다. 연결을 복구한 뒤 같은 명령으로 다시 확인하세요.

이 완료·오류·재시도 절차는 `scripts/tsg/RAN/formal/common/phase-10/test_meeting_completion_gate.py`의 합성 회귀 검사 14개에서 RAN1~5 각각을 확인했습니다. 검사는 임시 파일과 가짜 Task·검증기를 사용합니다.

## 사전 검사 (V-0~V-4)

시나리오 A · B · C 는 Task 를 시작하기 전에 `validate()` 를 거친다(`pipelines/meeting_pipeline.py`).

| 검사 | 내용 |
|---|---|
| V-0 | 설정한 DB 대상이 하위 적재기의 실제 대상과 같은지 확인한다. Task 2·3은 WG 기본 Neo4j, Task 4는 Qdrant localhost:6333을 사용한다. [설정·상태 안내](step2_config-system.md) 참조 |
| V-1 | Neo4j(`bolt://localhost:7687`)와 Qdrant(6333) 연결 확인 (`validation/pre_check.py`). 미리보기에서는 건너뛴다 |
| V-2 | 회의 번호 형식(`RAN1#123`, `RAN1#122b`)과 설정한 범위(#84~#126) 확인 |
| V-3 | 시나리오 B 에서 선행 Task 가 끝났는지 확인 (`validate_task`) |
| V-4 | 이번 실행에 Task 4 가 들어 있을 때만 잰다. Task 4 가 적재하는 `ran1_tdoc_chunks` 의 실제 벡터 차원(Qdrant)이 그 컬렉션 이름에 선언된 인코더의 차원(`scripts/common/common/embedding_registry.py`)과 같은지 확인 (`validation/pre_check.py` 의 `check_embedding_space`). 선언이 없거나, 차원이 다르거나, Qdrant 에 닿지 못하면 멈춘다. 컬렉션이 아직 없으면 잴 것이 없다고 로그에 남기고 통과 |

**V-4 는 상태 기록이 아니라 컬렉션을 잰다.** 예전 V-4 는 상태 파일의 `embedding_model_version`(`openai/text-embedding-3-small`)과 설정 파일의 임베딩 모델(`BAAI/bge-m3`)을 견주었다. 그 기록은 Task 4 가 성공한 뒤에만 고쳐지는데 Task 4 는 V-4 를 통과해야 돌 수 있어서, 두 값이 한 번 어긋나자 시나리오 A · B · C 가 모두 Task 를 시작하기 전에 멈췄다. 그 기록은 컬렉션에 실제로 무엇이 실렸는지를 증명하지도 못한다. 지금 V-4 는 Qdrant 에 `GET /collections/ran1_tdoc_chunks` 를 한 번 보내 실제 벡터 차원을 읽고, `scripts/common/common/embedding_registry.py` 가 그 컬렉션 이름에 선언한 인코더의 차원과 견준다. 기존 측정의 두 값은 1024 = 1024(`bge-m3`)였다. 차원이 같다는 것이 같은 모델이라는 증명은 아니다(아래 "운영 범위와 후속 확인"). 미리보기(`--dry-run`)도 이 GET 하나는 보내므로(읽기만 한다), Qdrant 가 꺼져 있으면 Task 4 가 든 미리보기도 V-4 에서 멈춘다. `RAN1#124b --dry-run`의 종료 코드 0과 상태·이력 불변은 이전 점검 기록이다. `--validate-only` 는 `validate()` 를 거치지 않는다.

- Task 4 의 적재기(Phase-6 `qdrant/02_load_qdrant.py`)도 같은 선언으로 인코더를 고른다. Phase-10 은 적재기에 `--collection ran1_tdoc_chunks`(설정의 `qdrant.collections.tdoc_chunks`)를 넘기므로, V-4 가 재는 컬렉션과 적재기가 싣는 컬렉션이 같다.
- Phase-10 은 상태 파일의 `embedding_model_version` 을 더 이상 읽지도 쓰지도 않는다. 상태를 읽어 들일 때 버리고, 다음에 상태를 저장할 때 파일에서 빠진다. 기존 측정 당시 상태 파일에는 이 키가 남아 있었다.
- 모델·차원·배치는 중앙 embedding registry의 컬렉션 선언을 사용한다. Phase-10/11 설정에 `embedding` 블록을 추가하면 설정 검증에서 오류로 처리한다.
- Spec §4.1 은 V-4 를 Task 4 가 들 때의 실행 거부로 정의한다(이상 상황 E-4).

## 기존 상태 측정 기록

어디서 센 값인가: 당시 상태 파일 `scripts/tsg/RAN/formal/RAN1/phase-10/config/incremental_state.json`, 실행 기록 `logs/tsg/RAN/formal/RAN1/phase-10/update_history.json`(48건), Qdrant `ran1_tdoc_chunks` 의 `meetingId` 필터 개수, 로컬 원본 폴더 `data/corpus/tsg/RAN/formal/meetings/RAN1/source/`. 기존 측정에서는 RAN1 Neo4j(7687)에 연결하지 못했다. 이번 검토에서도 Neo4j 사후 CQ를 재실행하지 않았으며, 아래 그래프·CQ 수치를 현재 값으로 새로 확인한 것은 아니다.

| 항목 | 값 |
|---|---|
| 처리 완료로 기록된 회의 (`processed_meetings`) | 60개, #84 ~ #124b. 이 중 #84 ~ #122b 58개는 Phase-0 에서 모은 회의이고, #123 · #124b 는 이 파이프라인으로 처리했다 |
| `ran1_tdoc_chunks` 전체 포인트 | 935,623 (1024차원, Cosine). 마지막 실행 기록의 `collection_total` 과 같다 |
| 사후 검증(CQ) 실행 | 1회 (#124b 시나리오 A, `13/13 PASS`). 나머지 47건은 `cq_result: N/A` |
| 당시 실행 기록 | `update_history.json`의 실행별 요약. 항목별 CQ 값의 출처 범위는 아래 CQ 절에 구분 |

### 새 회의 처리 기록

| 회의 | 상태 파일 | 실행 기록 | `ran1_tdoc_chunks` 포인트 | 로컬 `Report/` | 로컬 `Docs/` 파일 수 |
|---|---|---|---:|---|---:|
| #123 | `completed` | 없음 | 17,274 | `Final_Minutes_report_RAN1#123_v100.zip` | 1,376 |
| #124 | `in_progress`, Task 1~4 완료 | 시나리오 B 5건 (Task 1 · 2 · 3 · 3 · 4) | 21,512 | `Draft_Minutes_report_RAN1#124_v020.zip` | 1,717 |
| #124b | `completed` | 시나리오 B 4건 (Task 1 · 2 · 3 · 4) + 시나리오 A 1건 | 24,699 | `Final_Minutes_report_RAN1#124b_v100.zip` | 1,707 |
| #125 | `not_ready`, Task 1 에서 멈춤 | 시나리오 A 2건 (`failed` 4초, `not_ready` 8초) | 0 | 폴더 없음 | 1,653 |

- **#124b** 는 시나리오 A 로 Task 1~4 를 1,277초에 마치고 사후 검증 13/13 을 통과했다. 그 앞에 시나리오 B 로 Task 를 하나씩 돌린 기록이 있다(Task 1 70초 · Task 2 129초 · Task 3 1,240초 · Task 4 1,570초). Task 4 는 B 실행에서 24,699 포인트를 넣었고, A 실행에서는 같은 24,699 포인트를 모두 건너뛰었다(이미 있는 포인트).
- **#124** 는 시나리오 B 로만 Task 1~4 를 모두 마쳤다. 그래서 처리 완료로 기록되지 않았고(`processed_meetings` 에 없음), 사후 검증도 돌지 않았다. Task 4 는 입력 청크 21,514개 가운데 빈 청크 2개를 버리고 21,512 포인트를 넣었다.
- **#125** 는 상태 파일에 `not_ready`, 이유 `final_report_draft: Draft_Minutes_report_RAN1#125_v090.docx` 로 적혀 있다. 회의록이 초안뿐이라 Task 1 에서 멈춘 것이다. 지금 로컬 원본에는 `Report/` 폴더가 없다. 처음 `failed` 로 끝난 실행은 기록에 사유가 없다.
- **#123** 은 상태 파일에 완료로 적혀 있지만 실행 기록에는 없다. 상태 파일의 Task 4 결과는 `upserted_points` 883,263, `collection_total` 883,164 로, 넣은 수가 컬렉션 전체보다 크다. 기록에 사유가 없다.

`Docs/` 파일 수는 폴더 바로 아래 파일만 센 값입니다. 다운로드는 `Docs/` 바로 아래 파일과 회의록 폴더(`Report/`·`Reports/`)의 한 단계 하위 파일까지 처리합니다. 더 깊은 폴더는 탐색하지 않습니다([다운로드 대상](step1_data-collection.md)).

### 그 밖의 기록

처리 완료 목록에 있는 옛 회의 11개를 시나리오 B 로 다시 돌린 기록이 40건 있다(#124 의 Task 1~3 실행 포함). 다시 돌린 이유는 기록에 없다.

| 회의 | 다시 돈 Task | 상태 파일 |
|---|---|---|
| #92b · #93 · #94 · #109 · #114 · #117 · #119 | Task 1 · 2 · 3 | `in_progress`, Task 1~3 완료 |
| #84b · #94b · #100 · #122b | Task 1 | `in_progress`, Task 1 완료 |

이전 구현은 `processed_meetings` 원본 목록만 보고 이 회의들을 시나리오 C에서 제외했다. 현재는 상세 상태가 `in_progress`이면 자동 감지의 재처리 후보로 포함한다. 걸린 시간은 Task 1 이 7~68초, Task 2 가 174~181초, Task 3 이 956~1,177초였다.

## CQ (사후 검증)

`validation/post_validate.py` 가 회의 하나를 대상으로 그래프 검사 9개와 벡터 DB 검사 4개를 돈다. 아래 값은 #124b 시나리오 A 실행에서 잰 값으로, [step5](step5_orchestrator-validation.md) 의 결과표에 남아 있다. 항목별 값은 이 문서와 step5의 기존 결과표이며, 현재 보존된 실행 기록은 `13/13 PASS` 요약을 제공한다. V1의 24,699는 기존 측정 당시 Qdrant의 #124b 포인트 수와 같았다.

| ID | 확인하는 것 | 통과 조건 | #124b 값 |
|---|---|---|---|
| CQ-K1 | Meeting 노드 존재 | 해당 회의의 Meeting 노드가 정확히 1개 | 1 |
| CQ-K2 | TDoc 수 | 1개 이상 | 1,729 |
| CQ-K2a | Phase-1 기타 노드 | Company · Contact · WorkItem · AgendaItem · Release · Spec 의 합이 1개 이상 | Company 96 · Contact 269 · WorkItem 52 · AgendaItem 64 · Release 5 · Spec 7 |
| CQ-K3 | Resolution 수 | 1개 이상. 회의록이 초안(`draft`)으로 표시된 회의는 해당 없음으로 통과 | 329 |
| CQ-K3a | Summary · SessionNotes 수 | 조회 결과가 있으면 통과 (개수만 기록) | Summary 123 · SessionNotes 23 |
| CQ-K3b | Figure · Table · Chart 수 | 조회 결과가 있으면 통과 (개수만 기록) | Figure 1 · Table 35 · Chart 0 |
| CQ-K4 | TDoc → Meeting 관계 | 이 회의에서 발표된 TDoc 가운데 Meeting 에 연결되지 않은 것이 0 | 1,729 중 미연결 0 |
| CQ-K5 | TDoc 중복 | 중복된 `tdocNumber`가 0 | 0 |
| CQ-K6 | Resolution 중복 | 중복된 `resolutionId`가 0 | 0 |
| CQ-V1 | 벡터 DB 포인트 수 | 이 회의 포인트가 1개 이상 | 24,699 |
| CQ-V2 | 필수 메타데이터 | `tdocNumber` · `meetingId` 가 빠진 포인트가 0 | 빠진 것 0 |
| CQ-V3 | 그래프와 벡터 DB 의 TDoc 대응 | 아래 설명 | 그래프 1,729 · 벡터 DB 1,661 · 그래프에만 있음 68 |
| CQ-V4 | 벡터 DB 중복 포인트 | 중복된 `chunkId`가 0 | 0 |

- **CQ-V3** 는 두 수가 같은지 보는 검사가 아니다. 벡터 DB 에만 있는 TDoc 이 0 이어야 하고, 그래프에만 있는 TDoc 마다 벡터 DB 에 들어가지 못한 이유가 붙어야 한다. 이유는 미제출(원본에 TDoc 폴더가 없음) · 변환 미완 · 파서범위밖(파서가 고를 DOCX 가 없음) · 읽기불가(파서가 고른 파일이 ZIP 이 아님 — 0바이트 · IRM 암호화 · 그 밖의 바이트) · 남의문서사본(같은 회의 다른 번호의 문서와 바이트가 같아 파서가 그 번호의 것으로 가려 뺌) · 빈본문 여섯 가지다. 이름만 `.docx` 인 Word 97-2003 문서는 변환하면 읽히므로 변환 미완으로 센다. 파서는 문단 · 표 수로 문서를 미리 거르지 않으므로, 파서가 고른 DOCX 가 ZIP 인데 파싱 산출이 없으면 이유가 붙지 않는다. 이유가 붙지 않는 TDoc 이 하나라도 있거나 분류에 쓸 원본 트리를 찾지 못하면 실패다. #124b 의 68건은 미제출 23 · 파서범위밖 43 · 빈본문 2 였다.
- **개수를 판정하지 않는 검사 셋**: CQ-K2 는 TDoc 이 1개 이상이면 통과하고 0개일 때만 실패한다(Spec §5.3 은 Task 1 이 파싱한 개수와 같아야 한다고 적었다). CQ-K3a · K3b 는 조회 결과가 있으면 개수와 상관없이 통과로 처리하고, 조회 결과가 없으면 실패한다.

## 회의가 끝났는지 판단하는 기준

회의록 파일로 회의가 끝났는지 판단한다(Spec §2.3 D-5). 파일 이름 판정은 `core/minutes_recognizer.py` 한 곳에서 하고, `core/change_detector.py` · `data-collection/01_download_meeting.py` · `pipelines/meeting_pipeline.py` 가 함께 쓴다. 회의록 폴더(`Report/`)는 바로 아래 파일과 한 단계 아래 폴더(`Archive/` 등)의 파일까지 보되, 보관 폴더(`History/`·`Archive/`) 아래 파일에는 보관 표지를 붙여 같은 순위 안에서 보관 폴더 밖 파일보다 뒤에 둔다. 깊이로 낮추지는 않으며(ZIP 이름 폴더나 RAN4 의 `Reports/` 는 보관 폴더가 아니다), 보관 표지는 순위를 바꾸지 않으므로 보관 폴더에만 있는 확정본도 COMPLETE 다.

| 판정 | 뜻 | 시나리오 C |
|---|---|---|
| **COMPLETE** | 확정본(FINAL) 또는 공개본(PUBLISHED)이 있다 | 처리 |
| **DRAFT** | 초안만 있다 | 제외 |
| **NOT_READY** | 회의록이 아직 없다(회의록 폴더가 없거나 비었음) | 제외 |
| **UNRECOGNIZED** | 회의록인지 알아보지 못한 이름이 있다. "아직 없음"과 구별해 이유를 남긴다 | 제외 |
| **ERROR** | 회의 폴더·회의록 폴더 또는 그 아래 한 단계 하위 폴더의 FTP 목록을 읽지 못했다 | 종료 코드 1로 중단 |

판본의 순위는 확정(FINAL) > 공개(PUBLISHED) > 초안(DRAFT) 이다. 같은 회의를 가리키는 FTP 폴더가 여러 개면 `Docs/` 문서가 가장 많은 쪽을 우선 검토한다. 제외할 폴더에만 있는 문서가 있거나 어느 한 폴더라도 `Docs/` 목록 조회에 실패하면 종료 코드 1로 중단한다. 고유 문서가 남으면 목록을 확인하고 사용할 원본 폴더를 지정한다.

로컬 원본 69개 회의 폴더의 `Report/` 에서 본 회의록 이름은 다음과 같다.

```
Final_Minutes_report_RAN1#123_v100.zip        ← 확정본
Draft_Minutes_report_RAN1#124_v020.zip        ← 초안
R1_25XXXXX_Minutes_report_RAN1#122bis_v100.zip ← TDoc 번호가 앞에 붙은 이름 (TSGR1_122b 에만 있음)
```

회의 번호 부분에는 `#124b` · `#122bis` · `#122-bis` 처럼 bis 회의 표시가 여러 꼴로 붙고, 온라인 회의는 `#104-e` · `#104bis-e` · `#106b-e` 처럼 `-e` 가 붙는다. `#` 가 `%23` 으로 인코딩된 이름의 파일도 114개 있다. `Report/` 아래에 `Archive/` 폴더를 둔 회의는 34개다.

## 설정

`scripts/tsg/RAN/formal/RAN1/phase-10/config/pipeline_config.json`

| 항목 | 값 |
|---|---|
| 회의 범위 | #84 ~ #126 |
| FTP 폴더 | `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/` |
| Neo4j | `bolt://localhost:7687` (비밀번호는 환경변수 `NEO4J_PASSWORD`) |
| Qdrant 컬렉션 | `ran1_tdoc_chunks` (Task 4 대상). `ran1_ts_sections` · `ran1_cr_chunks` · `ran1_tr_sections` 는 Phase-11 이 쓴다 |
| 임베딩 선언 | 중앙 registry가 소유: `BAAI/bge-m3`, 1024차원. 배치는 적재기 계약을 따른다 |
| 원본 · 변환 데이터 | `data/corpus/tsg/RAN/formal/meetings/RAN1/source/` · `derived/` |
| 로그 | `logs/tsg/RAN/formal/RAN1/phase-10/` |

같은 파일에 Phase-11 설정 블록도 들어 있다.

## 운영 범위와 후속 확인

1. **V-4 는 차원만 견준다** — 같은 차원을 내는 다른 인코더로 적재된 컬렉션도 통과한다. 모델이 같다는 판단은 Task 4 의 적재기가 V-4 와 같은 선언으로 인코더를 고른다는 데 근거한다(위 "사전 검사").
2. **전체 실행은 Task 3 실패에서도 중단한다** — Task 4의 입력 의존성은 Task 1·2이지만, Spec §3.0은 시나리오 A의 실행 순서를 1→2→3→4로 정하고 Task 3 실패 시에도 중단하도록 명시한다. `run_all`도 이 순서로 중단한다. Task 4 단독 실행의 선행 조건과 전체 실행의 중단 규칙은 서로 다르다.
3. **보강 단계를 부르기 전에 처리한 회의는 보강 결과가 없다** — 지금 Task 4 는 03 과 적재 사이에서 04~07 을 부르지만, 그 전의 Task 4 는 03 과 적재만 불렀다. Task 4 실행 기록이 있는 #124 · #124b 는 `vectordb/parsed/tdocs/RAN1/` 에서 04~07 이 남기는 표시(그림 색인의 `image_count`, `equations.json` 의 `enhanced`, `chunks.json` 의 `enhanced_version` 2.0 · `chunk_version` 3.0)가 모두 0개이고, 그림 파일도 없다. #124 는 TDoc 1,678개 중 672개에만 `figures/index.json`(그림 항목 4,596개), 838개에만 `equations.json` 이 있고, #124b 는 1,663개 중 722개(그림 항목 5,729개) · 845개다. #122b 와 #123 은 모든 TDoc 에 `image_count` 와 `enhanced` 가 있다(#123 은 `enhanced_version` 2.0 · `chunk_version` 3.0 이 0개다). 파일이 있는 문서 수만으로는 보강 여부를 판단할 수 없습니다. 현행 03은 그림·수식을 검출한 문서뿐 아니라, 기존 색인이나 수식 파일이 있는 문서에도 새 검출 결과를 저장합니다. 새 결과가 빈 목록이면 기존 파일을 빈 목록으로 교체합니다. 이 회의들을 지금 Task 4 로 다시 돌리면, 03 의 `--resume` 이 `chunks.json` 이 있는 문서를 건너뛰어 예전 그림 색인(그림 파일 경로가 빈 항목)이 그대로 남는다. 04 는 같은 규칙으로 다시 얻은 색인이 03 의 색인과 다르면 그 문서를 `stale_03_index` 오류로 세고, 오류가 하나라도 있으면 exit 1 로 Task 4 를 멈춘다. 또 이미 적재한 회의에 07 을 돌리는 셈이라, 실린 포인트와 `chunks.json` 이 어긋날 수 있다([파이프라인](./step4_meeting-pipeline.md) 문서의 "주의"). 둘 다 코드를 읽고 판단한 것이고 돌려 보지는 않았다.
4. **시나리오 B 로만 처리한 회의는 완료로 기록되지 않는다** — #124 는 Task 4 까지 끝났지만 `processed_meetings` 에 없어서, 시나리오 C 가 다시 새 회의로 잡는다.
5. **현재 구축 결과 확인** — `--validate-only`로 사후 검증을 실행해 해당 시점의 결과를 확인한다. 기존 실행 요약과 step5의 과거 결과표는 새 측정과 구분한다.
6. **하위 스크립트의 실패 종류를 나누지 않는다** — 하위 스크립트를 subprocess 로 부르므로 종료 코드만 본다. 종료 코드 3(대기)만 따로 읽고, 그 밖의 0 이 아닌 코드는 모두 실패로 처리한다.
7. **CQ-K2a 에 WorkingGroup 이 없다** — `post_validate.py` 의 설명에는 WorkingGroup 이 있지만 실제 쿼리에는 없다. WorkingGroup 노드는 Phase-1 을 처음 구축할 때 만드는 전역 노드라 회의마다 늘거나 줄지 않는다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN1/phase-10

# 시나리오 A: 회의 하나를 Task 1~4 로 처리
python3 -m pipelines.meeting_pipeline RAN1#125

# 시나리오 B: Task 하나만 다시 실행
python3 -m pipelines.meeting_pipeline RAN1#125 --task 3

# 시나리오 C: FTP 에서 새 회의를 찾아 차례로 처리
python3 -m pipelines.meeting_pipeline --auto

# 사후 검증만
python3 -m pipelines.meeting_pipeline RAN1#124b --validate-only

# 실제로 받거나 쓰지 않고 할 일만 출력
python3 -m pipelines.meeting_pipeline RAN1#125 --dry-run
```

`--config`를 주지 않으면 이 디렉토리의 `config/`를 쓴다. 상대 경로는 `phase-10/`를 기준으로 해석하고 절대 경로도 지원한다. 없는 폴더를 주면 "Config 디렉토리 없음"으로 끝난다. 회의를 직접 지정할 때는 `--auto`를 생략한다. 현행 CLI는 `--auto`와 회의 ID·`--task`·`--validate-only`를 함께 지정하면 인자 오류로 종료한다. 자동 처리 중 실패하면 종료 코드 1, 원본 자료 미발행 대기이면 3으로 끝난다. `--validate-only --dry-run`은 CQ를 읽기만 수행하고 결과 파일은 쓰지 않는다.

## 문서와 스크립트의 위치

아래 구조는 기본 설정 기준이다. 이전 측정 출처의 상태 파일 경로는 당시 파일 위치이며,
현재 상태 위치와 외부 설정의 경로 규칙은 [설정·상태 안내](step2_config-system.md)를 따른다.

```
docs/tsg/RAN/formal/RAN1/phase-10/
├── README.md                              # 이 문서
├── design-spec/
│   └── new_meeting_update.md              # Phase-10 Spec
├── step1_data-collection.md               # 작업 1: 수집 스크립트
├── step2_config-system.md                 # 작업 2: 설정·상태 파일
├── step3_change-detector.md               # 작업 3: 새 회의 감지
├── step4_meeting-pipeline.md              # 작업 4: Task 1~4 파이프라인
└── step5_orchestrator-validation.md       # 작업 5: 실행 흐름과 검증

scripts/tsg/RAN/formal/RAN1/phase-10/
├── config/
│   └── pipeline_config.json               # 설정 (Spec §2.1)
├── core/
│   ├── __init__.py
│   ├── config_loader.py                   # 설정·상태 읽기와 쓰기
│   ├── change_detector.py                 # FTP 를 훑어 새 회의 찾기 (Spec §2.3)
│   └── minutes_recognizer.py              # 회의록 파일 판정을 한 곳에 모은 모듈
├── data-collection/
│   ├── 01_download_meeting.py             # FTP 다운로드
│   ├── 02_extract_meeting.py              # 압축 풀기
│   └── 03_transform_meeting.py            # DOC → DOCX 변환
├── pipelines/
│   ├── __init__.py
│   └── meeting_pipeline.py                # 진입점, Task 1~4 (Spec §3)
└── validation/
    ├── __init__.py
    ├── pre_check.py                       # V-1 연결 확인 (Spec §4.1)
    └── post_validate.py                   # 사후 검증 CQ (Spec §5.3)

logs/tsg/RAN/formal/RAN1/phase-10/
├── incremental_state.json                 # 처리 상태 (Spec §2.2, 직접 수정 금지)
└── update_history.json                    # 실행 기록
```

공용 `scripts/tsg/RAN/formal/common/phase-10/`의 `test_meeting_id_grammar.py`와
`test_minutes_recognizer.py`는 기본 실행에서 고정 이름·임시 폴더·합성 DOCX로 문법과
회의록 판정을 검사한다. 원문이나 처리 이력 없이 실행할 수 있다. 기존 다섯 WG의 처리
이력·source·derived 코퍼스까지 감사하려면 각 명령에 `--audit-local`을 붙인다.
감사에 필요한 로컬 파일이 없으면 실패하며, 기본 합성 회귀와 실제 코퍼스 감사의
검사 범위는 출력 첫 줄에 구분해 표시한다.

## 온톨로지 확장과의 관계

이 Phase 는 클래스나 classType 을 새로 붙이지 않는다. 적재 대상 클래스는 Phase-1 · 2 · 6 의 것이다.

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
