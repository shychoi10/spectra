# 작업 1: 설정·상태·공유 모듈

`core/config_ext.py`는 Phase-10 설정을 `base`로 합성하고 `phase11` 절의 경로·범위·컬렉션을 읽습니다. `--config`는 Phase-10 설정 파일이며, 기본 파일은 `scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json`입니다. `phase10_state_path`와 입력·컬렉션·상태 기본값은 설정 WG를 따르며, 명시한 경로와 컬렉션을 그 뒤에 적용합니다. TS 범위는 `phase11.ts.scope_specs`로 지정합니다. 이 키를 생략하면 입력 경로 override까지 적용한 디렉토리에서 번호 폴더를 도출하고, 명시한 `[]`는 빈 범위로 유지합니다. 범위는 중복 없는 비공백 문자열 목록으로 검사합니다.

| 설정 | 기본 경로·값 |
|---|---|
| TS 범위 | 기존 기본 입력 검토에서 도출한 15건: 38.508-1~2, 38.509, 38.521-1~5, 38.522, 38.523-1~3, 38.533, 38.551, 38.561 |
| TS 입력 | `ontology/input/tsg/RAN/formal/TS/RAN5/` |
| TR 입력·매핑 | `ontology/input/tsg/RAN/formal/TR/RAN5/`·그 아래 `tr_impact_mapping.csv` |
| CR CSV·DOCX | `data/corpus/tsg/RAN/formal/change-requests/RAN5/source/`·`derived/` |
| CR 수집기 | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py` |
| 컬렉션 | `ran5_ts_sections`·`ran5_cr_chunks`·`ran5_tr_sections` |
| 상태 | `logs/tsg/RAN/formal/RAN5/phase-11/phase11_state.json` |

기본 Phase-10 상태는 `logs/tsg/RAN/formal/RAN5/phase-10/incremental_state.json`에서 읽습니다.
외부 사용자 Phase-10 설정을 쓰면 그 설정 파일과 같은 디렉토리의 `incremental_state.json`을 읽습니다.
명시적 상태 경로 인자와 `phase11.state_file` 설정은 기본값보다 우선하며, 조회만으로 상태를 저장하거나 이동하지 않습니다.

DB 주소·인증은 Phase-10 설정에서 읽고 Phase-11의 하위 프로세스에도 전달합니다. Neo4j 데이터베이스 이름은 `neo4j`를 사용합니다. 사용자 지정 Qdrant 컬렉션은 로컬 임베딩 레지스트리에 먼저 등록하며, 다른 WG·자료 유형의 기본 컬렉션은 해당 파이프라인용으로 재사용할 수 없습니다. 주소·컬렉션의 구체적인 허용 조건은 [사전 검사](step3_pre-validation.md)를 따릅니다. 벡터 차원은 상태 기록 대신 인코더 선언과 실제 컬렉션을 비교합니다.

## 상태 관리

`Phase11StateManager`는 TS·TR 버전, Task 완료·실패, 파이프라인 완료를 관리합니다. `complete_*_task`는 해당 Task를 완료 목록에 넣습니다. `fail_*_task`는 해당 Task를 완료 목록에서 빼고 실패 사유를 남깁니다. `reopen_*`는 전체 완료 표시를 내리되 이전 Task 완료 목록을 유지합니다. 실제 쓰기를 시작하는 Task는 기존 전체 완료 표시를 먼저 내립니다. 이전 Task의 결과·완료 시각은 이력으로 남을 수 있으므로 최신 실행의 성공 근거는 이번 실행 결과와 사후 CQ로 확인합니다. 단독 Task 성공과 전체 파이프라인 완료는 별도로 기록합니다.

CR-1·2는 WG 전체 CR 입력의 Task 결과를 `ALL`에 기록합니다. 회의 이력이 있으면 해당 회의의 수집 시각 이후에 완료한 회의별 또는 `ALL` Task 기록을 선행 완료로 인정합니다. 회의 이력이 없으면 `ALL`의 Task 완료 표시를 읽습니다. 이는 Phase-11 밖에서 수집한 입력에도 대응하는 조회 규칙이며, 관련 TS 전체의 최신 선행 완료를 보증하는 검사는 아닙니다.

`write_json_atomic`은 동일 폴더의 임시 파일에 JSON을 직렬화·flush·fsync한 뒤 교체합니다. 직렬화·교체 실패 시 기존 파일을 보존하고 임시 파일을 정리합니다. 기존 파일의 권한을 유지하고 공유 inode에 직접 덮어쓰지 않습니다. 상태 저장에는 읽을 때의 SHA를 대조하는 충돌 검사도 적용합니다. 읽은 뒤 바뀐 상태를 덮어쓰려 하면 `StaleStateError`로 거절하므로 상태를 다시 읽고 실행해야 합니다.

동일 저장소·사용자·WG의 Phase-10·11 CLI는 `common.update_runtime.update_execution_lock`을 공유합니다. 잠금은 상태 조회 전부터 적재·CQ·상태·이력 저장이 끝날 때까지 유지되며, 겹친 실행은 `UpdateInProgress`로 거절합니다. 별도 체크아웃이나 수동 적재 명령은 이 잠금의 범위에 포함되지 않으므로 같은 DB를 갱신하는 작업은 순차 실행합니다.

## FTP·로그

`FTPScanner.scan_versions`는 지정 문서의 FTP ZIP 이름과 저장된 판 코드를 비교합니다. `download_and_extract`는 새 본문을 임시 폴더에서 검증·해제한 뒤 배치합니다. 본문 부재·ZIP 오류·해제 실패는 기존 입력을 보존합니다. 파일 배치는 공통 `publish_collected_documents`를 사용합니다. 배치 오류·중단 때 기존 입력을 복원하고, 복원까지 실패하면 목적지 옆 복구 폴더에 이전 입력을 보존하며 그 위치를 진단에 남깁니다.

`logging_ext`는 WG별 실행 폴더·로그·CQ 보고서·누적 이력을 만듭니다. 보고서와 이력도 `write_json_atomic`을 사용합니다. 파이프라인은 dry-run에서 이 함수들을 호출하지 않습니다. 종료 처리 중 기록 예외가 나도 파일 핸들러를 닫습니다. 같은 날 같은 파이프라인·대상을 재실행하면 실행 폴더를 재사용하고 보고서를 교체합니다. 누적 이력의 `run_id`도 같을 수 있으므로 `executed_at`과 Task 결과를 함께 확인합니다. 재실행 전에 필요한 개별 보고서는 작업 결과 보관 위치에 보존합니다.

현재 상태·이력의 직접 확인 내용과 과거 실행 문자열은 [README](README.md)에 정리했습니다.

## Spec 허브 정합 검사

Phase-4의 `cr-parser/01_parse_cr_documents.py`에 있는 `classify_spec_ref`가 입력의 규격 참조 형식·허용 시리즈·규격 목록을 확인합니다. 적재한 그래프는 `check_spec_hub_identity.py`로 Release별 Spec을 제외한 허브의 중복, 표준 ID와 규격 번호 형식을 검사합니다. DB를 읽어 검사 결과를 `logs/common/data-integrity/spec_hub_identity_check.json`에 저장합니다.

```bash
python3 scripts/common/data-integrity/check_spec_hub_identity.py --wg RAN5
```

오류가 나오면 보고서에 기록된 규격의 입력과 생성·적재 코드를 먼저 확인합니다. 수정한 입력으로 새 DB를 구축하거나, 기존 구축본을 복구할 때는 [자신이 보관한 백업의 복원 절차](../../../../../common/process/internal_backup_guide.md)를 따릅니다. 배포본의 Git 이력은 배포 코드의 변경을 추적하며, 과거 개발 환경의 일회성 그래프 수정 도구를 복원하는 경로로 사용하지 않습니다.
