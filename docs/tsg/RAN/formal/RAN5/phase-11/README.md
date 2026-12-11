# RAN5 Phase-11: TS / TR / CR Update Pipeline

Phase-11은 TS·TR의 FTP 판 변경과 CR을 수집하고 KG·VDB에 반영합니다. [설계 원문](design-spec/TS_TR_CR_update.md)은 설계 범위를, 아래 단계별 안내는 현재 실행 절차를 설명합니다.

운영 검증은 PASS·FAIL·SKIP을 구분합니다. C2(TS·TR 버전 일치, CR 수집 커버리지)는 수집 시점의 비교 목록과 대조하는 항목입니다. 현재 검증기는 로컬 목록을 기록하고 C2를 SKIP으로 보고합니다. 아래와 Step 5의 실측값은 각 기록 시점의 결과입니다.

## 실행 흐름

| 파이프라인 | Task 0 | Task 1 | Task 2 | 추가 단계 |
|---|---|---|---|---|
| TS | FTP 판 비교·ZIP 수집 | 원본 release 동기화 → Phase-3 전체 재파싱 → 대상 release KG 삭제·재적재 → 외부 관계 재연결 | Phase-7 본문 청킹·임베딩 → 새 포인트 upsert → 남은 legacy 포인트 정리 | TS-3 엔터티 동기화; `--task 3` 단독 실행도 지원 |
| CR | Portal CSV 갱신·TSG ZIP 수집 | Phase-4 파싱 → 구조·SHACL 검사 → Neo4j 적재 | Phase-8 파싱·Qdrant 전체 실행 | 없음 |
| TR | 지정·등록된 TR의 FTP 판 비교·수집 | 대상 TR 파싱·metadata 갱신 → Phase-5 Neo4j 전체 실행; JSON-LD 스크립트 부재 시 생략 | Phase-9 청킹·임베딩 → 새 포인트 upsert → 남은 legacy 포인트 정리 | 없음 |

TS·TR VDB 정리는 `releaseAware=true` 포인트를 제외합니다. 새 임베딩을 모두 만들기 전에 기존 포인트를 삭제하지 않습니다. None·부족·초과 임베딩 응답은 해당 배치를 실패로 기록하고 upsert·정리를 중단합니다. upsert 도중의 실패는 이미 갱신한 포인트를 되돌리지 않으므로 전체 실행이 트랜잭션인 것은 아닙니다. release 별 가산 포인트 갱신은 Phase-7·9의 별도 작업입니다.

## 설정·검사·상태

`--config`는 Phase-10 설정 JSON입니다. `phase11` 절이 입력 경로·범위·상태 경로를 정하고, 컬렉션 이름은 `qdrant.collections`에서 읽습니다. TS 범위는 `phase11.ts.scope_specs`로 지정합니다. 이 키를 생략하면 `phase11.ts.docx_input_dir`까지 적용한 입력 디렉토리의 번호 폴더에서 도출하며, 명시한 빈 목록 `[]`는 빈 범위로 유지합니다. 기존 입력 검토에서는 TS 15건(38.508-1~2, 38.509, 38.521-1~5, 38.522, 38.523-1~3, 38.533, 38.551, 38.561)과 TR 번호 폴더 3개를 기록했습니다. Phase-10 상태 경로는 로드한 설정의 WG를 따릅니다.

V-0는 전체 실행과 DB에 반영하는 단독 Task의 연결 주소·계정·데이터베이스·등록 컬렉션을 연결 전에 검사합니다. Phase-11은 사용자 지정 Neo4j URI·계정·비밀번호와 Qdrant 호스트·포트·컬렉션을 하위 프로세스에도 전달합니다. 기본 Neo4j 주소는 `axis.bolt_uri("RAN5")`, 기본 Qdrant 주소는 `localhost:6333`이며, 데이터베이스 이름은 `neo4j`를 사용합니다. 사용자 지정 컬렉션은 로컬 임베딩 레지스트리에 먼저 등록합니다. 다른 WG의 기본 로컬 Neo4j 포트와 다른 WG·자료 유형의 기본 컬렉션을 재사용하는 설정은 거절합니다. Task 0 수집 전용은 V-0의 DB 대상 검사를 생략합니다. 상세 조건은 [사전 검사](step3_pre-validation.md)를 따릅니다.

V-0~V-7 중 하나라도 실패하면 Task를 시작하지 않습니다. V-3은 단독 Task의 대상별 선행 완료를 검사합니다. TS-3은 TS 번호를 생략해도 설정 범위를 대상으로 확정하여 검사하며, 검증 대상이 비어 있으면 실행 전에 거절합니다. V-4는 CR·TR에 TS-1 완료 기록이 하나라도 있는지 보고, CR에는 Phase-10 처리 회의 기록도 봅니다. 관련 TS 전부의 최신 완료나 해당 회의의 Phase-10 Task 2 완료를 증명하지 않습니다. CR의 Phase-10 상태 조회 오류는 실패 사유와 함께 V-4 FAIL로 보고합니다.

V-5는 컬렉션의 실제 차원을 인코더 선언과 비교합니다. 같은 차원이 같은 모델을 증명하지는 않습니다. 컬렉션이 없으면 404를 통과시키며 실제 적재기가 생성합니다. CR V-7은 수집기 파일과 TSG FTP 접근을 검사하고, Portal 갱신 결과는 CR-0에서 확인합니다.

전체 완료는 이번 실행의 Task가 처리한 대상에 대해 SKIP 이외의 사후 CQ 결과를 하나 이상 얻고 그 결과가 모두 PASS이며, 검증기 종료와 보고서 저장까지 마친 뒤 기록합니다. SKIP은 별도로 집계하며 FAIL로 세지 않습니다. CQ FAIL·빈 결과·전체 SKIP·예외가 남은 대상은 재시도를 위해 미완료로 두고 최종 상태와 종료 코드에 반영합니다. TS·TR 수집은 원격 판본이 같더라도 전체 상태가 미완료이면 다음 `--auto` 실행에서 다시 수집하여 KG·VDB 갱신을 이어갑니다. Task 0 수집만 마친 상태와 전체 완료는 구분합니다.

상태·이력·CQ 보고서는 임시 파일 직렬화와 `os.replace`로 저장합니다. 동일 저장소·사용자·WG의 Phase-10·11 CLI는 공통 실행 잠금을 사용하며, 중복 실행은 상태를 읽기 전에 거절합니다. 상태 관리자는 읽은 뒤 다른 실행이 변경한 상태를 저장하려 할 때도 거절합니다. 이 잠금은 별도 체크아웃이나 수동 적재 명령까지 조정하지 않으므로 같은 DB를 변경하는 작업은 순차 실행합니다. `--dry-run`은 로그 폴더·파일·이력·상태를 쓰지 않으며, TS·TR FTP 조회 등 읽기 요청은 수행할 수 있습니다.

기본 Phase-11 상태는 `logs/tsg/RAN/formal/RAN5/phase-11/phase11_state.json`에 저장합니다.
Phase-10 상태와 명시 경로 우선순위는 [설정·상태 안내](step1_config-state.md)를 따릅니다.
아래 표의 경로와 집계는 직접 검토한 당시의 자료를 가리킵니다.

## 확인한 저장 자료

| 자료 | 직접 확인한 내용 |
|---|---|
| `config/phase11_state.json` | TS 7건·TR 1건 모두 진행 중이고 CR은 비어 있습니다. 38.551은 Task 0·1·2, 나머지 TS 6건은 Task 1, TR 38.903은 Task 0·1·2 기록입니다. TS-3 기록은 없습니다 |
| `logs/tsg/RAN/formal/RAN5/phase-11/update_history.json` | 17건, run_id 7종. TS 8·TR 9·CR 0. SUCCESS 15·FAILED 1·PARTIAL 1. scenario는 모두 manual입니다 |
| 이력의 CQ 문자열 | N/A 8, 5/5 PASS 1, 4/4 PASS 1, 2/3 PASS 4, 2/2 PASS 1, 3/3 PASS 2 |
| 검토 당시 phase-11 로그 폴더 | `update_history.json`·`cq_test_dataset.json`·`cq_cypher_results.json`만 있습니다. 개별 실행 보고서·로그 폴더는 없습니다 |
| 로컬 입력 | TR 번호 폴더 3개. CR CSV Rel-15~21 합계 22,479행(2,666·6,303·7,240·4,737·1,523·9·1). TRImpact CSV는 직접 읽은 9행입니다(38.903 5·38.905 3·38.918 1) |
| Qdrant 읽기 조회 | TS 38,048·CR 158,525·TR 460포인트. 모두 1024차원 Cosine·green. indexed 수는 각각 35,763·158,464·0입니다 |

이력의 PASS는 과거 실행 문자열이며 이번 수정의 적재 결과가 아닙니다. 첫 TS-1 기록은 Section 118·Table 81·Figure 45 삭제와 생성 0을 SUCCESS로 남겼고, 다음 기록은 같은 수의 삭제·생성과 5/5 PASS를 남겼습니다. TS-2 생성 0의 SUCCESS 뒤 100·99 생성 기록이 있습니다. TR-2는 생성 0의 SUCCESS, Task 목록이 빈 FAILED, 생성 0의 PARTIAL과 2/3 PASS를 함께 남긴 기록을 포함합니다. 마지막 두 기록은 삭제 232·생성 207, 삭제·생성 207과 각각 2/3·3/3 PASS입니다. 개별 보고서가 없어 원인과 CQ별 판정을 확정하지 못합니다.

TS 전체 dry-run은 15건이고 TR 전체 dry-run은 38.903 한 건입니다. CR·TS-3 실행 이력은 없습니다. TS 상태의 Task 1 기록 7건 가운데 6건은 실행 이력에 없습니다. 전체 15 TS·3 TR의 실제 실행·멱등성 검증을 완료했다고 처리하지 않습니다. 현재 CR-2 미측정 포인트 수는 null로 남깁니다. Neo4j·실제 CQ·보조 컬렉션은 이번에 재측정하지 않았습니다.

## CQ 구현

구현은 TS 11·CR 7·TR 10, 합계 28개입니다. TS-3에는 선택한 TS의 Section 존재와 엔터티 정의 연결을 확인하는 CQ를 적용합니다. 클래스별 필수 연결과 허용 대상은 온톨로지 정의를 따르며, 엔터티 0건은 허용합니다. 이 검사는 선택한 TS를 대상으로 하므로 WG 전체 무결성 검사와 구분합니다. 멱등성 CQ 5개는 미구현입니다. TS-C2·CR-C2·TR-C2·CR-K3·TR-C3·TR-K2·TR-K3은 고정 SKIP입니다. CR-K1은 CRPack에 실린 CR 가운데 reasonForChange가 있는 CR이 있어야 PASS이고, 대상 회의 CR이 실린 CRPack이 없을 때만 SKIP입니다. 메타데이터 CQ는 처음 10포인트, TS orphan CQ는 처음 100포인트만 봅니다. CR 파일·포인트 CQ 일부는 회의 범위가 아니라 전체 입력·컬렉션을 봅니다. 세부 판정과 한계는 [step5](step5_post-validation.md)에 있습니다.

## 사용법

`scripts/tsg/RAN/formal/RAN5/phase-11/`에서 실행합니다.

```bash
python -m pipelines.ts_pipeline 38.551 --validate-only
python -m pipelines.ts_pipeline --auto --dry-run
python -m pipelines.tr_pipeline 38.903 --task 0 --dry-run
python -m pipelines.cr_pipeline 'RAN5#110' --task 0 --dry-run
```

TS의 `--task`는 0·1·2·3이며, CR·TR은 0·1·2입니다. `--auto`는 명시 대상·`--task`·`--validate-only`와 각각 함께 사용할 수 없습니다. TS-3 실행 범위와 Task 성공·전체 완료의 차이는 [실행 제어](step4_pipeline-cli.md)를 따릅니다. TR `--auto`는 로컬 입력 폴더의 TR만 스캔하며 FTP 전체의 새 번호를 발견하지 않습니다. TRImpact CSV 미등록 신규 TR은 `--auto` 실제 실행에서 기존 운영자 확인 절차를 거칩니다. CR 자동 대상은 Phase-10 완료 회의에서 Phase-11 회의별 완료를 뺀 목록입니다. 기존 상태 검토에서는 CR 기록과 Phase-10 처리 완료 회의가 모두 비어 있어 CR 선행 검사 FAIL과 자동 대상 0건을 기록했습니다. 실행 시에는 해당 설정의 현재 상태를 다시 확인합니다.

## 문서와 검증 범위

- [step1: 설정·상태·공유 모듈](step1_config-state.md)
- [step2: 수집](step2_collect-tasks.md)
- [step3: 사전 검사](step3_pre-validation.md)
- [step4: 실행 제어](step4_pipeline-cli.md)
- [step5: 사후 CQ](step5_post-validation.md)

검토 중 임시 파일·가짜 ZIP·가짜 Task·가짜 Qdrant 응답으로 실패 경로를 시험했습니다. 상태·실행 이력의 원본 바이트는 보존했습니다. Neo4j·Qdrant 적재, 실제 FTP 수집, GPU 임베딩, 재실행 멱등성은 이번 검토에서 측정하지 않았습니다.

## RAN5 실행 경로의 차이

TS-1은 JSON-LD 생성 없이 Phase-3 파싱 JSON을 직접 적재합니다. CR-1은 단일 파서의 JSON을 구조·SHACL 검사한 뒤 Neo4j에 적재합니다. TR-2는 Phase-9 `parse_tr_for_vectordb`의 `(sections, parse_info)` 반환값을 사용하고 TR 메타데이터를 Neo4j에서 읽습니다. TS-2는 기존 classType을 보존하고 hasTables·hasFigures·isAnnex는 새 파싱 결과로 반영합니다. TS-2는 본문 적재 뒤 필수 보조 파이프라인을 실행하며, 보조 단계의 부재·실패도 결과에 반영합니다. 실제 쓰기를 시작하기 전에 전체 완료 표시를 내려 중단된 실행이 이전 완료로 남지 않도록 합니다.
