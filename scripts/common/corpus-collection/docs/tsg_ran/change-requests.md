# RAN Change Request 수집

이 문서는 SPECTRA의 `scripts/common/corpus-collection/`을 기준으로 `src/scripts/change-requests/`의 실행 순서와 코드 범위를 설명합니다. 과거 수치는 [수집 현황 기록 — 현재 수집 범위 검증](../cleanup-guide.md)에 있으며, 현재 환경의 상태는 아래 도구의 실행 결과로 확인합니다.

## 실행 순서

수집 하위 프로젝트 루트에서 실행합니다. 명령은 원본과 파생 파일을 쓰므로 실행 전 대상 PC와 경로를 확인합니다.

| 스크립트 | 입력과 동작 | 출력 |
|---|---|---|
| `01_crawl_portal_ran.py` | `spec_master_list.csv`의 37/38 계열을 Portal POST로 검색합니다. TSG-approved 행을 읽고 `target_release`가 Rel-15 이상인 행을 남깁니다. | `data/data_raw/change-requests/portal_data_all_ran.json` |
| `02_classify_and_distribute_ran.py` | Portal JSON을 WG TDoc 접두사, 명시 spec 매핑, spec 계열 순서로 RAN1~5에 배정합니다. | `data/data_raw/change-requests/tsg_ran/{WG}/{release}/metadata/cr_list.csv`; 미분류 행은 `logs/change-requests/classify_unresolved_*.json` |
| `03_generate_download_list_ran.py` | 분류 CSV의 WG·TSG Portal URL에서 FTP redirect URL을 읽습니다. | `logs/change-requests/tsg_ran/{WG}/aria2c_input_{wg,tsg}.txt` |
| `04_download_with_aria2c_ran.py` | 생성된 목록을 aria2c로 다운로드합니다. | release별 `wg_docs/`와 `TSG/` |
| `03b_generate_missing_download_list.py` | Portal JSON의 TDoc과 디스크의 비어 있지 않은 ZIP stem을 비교하고 누락 URL을 풉니다. | `aria2c_input_missing_{wg,tsg}.txt`; `logs/change-requests/missing_audit_report_*.json` |
| `04b_download_missing.py` | 누락 목록을 aria2c로 다운로드합니다. | 목록에 적힌 release별 저장 경로 |
| `verify_pipeline_integrity.py` | 분류 행 수, 스펙당 3,000행 캡 의심, 원본 파일의 신선도를 검사합니다. | `logs/change-requests/pipeline_integrity_*.json` |

```bash
python3 -B src/scripts/change-requests/01_crawl_portal_ran.py
python3 -B src/scripts/change-requests/02_classify_and_distribute_ran.py
python3 -B src/scripts/change-requests/03_generate_download_list_ran.py
python3 -B src/scripts/change-requests/04_download_with_aria2c_ran.py
python3 -B src/scripts/change-requests/03b_generate_missing_download_list.py
python3 -B src/scripts/change-requests/04b_download_missing.py
python3 -B src/scripts/change-requests/verify_pipeline_integrity.py
```

## 범위와 실패 처리

`01`과 `03b`의 release 필터는 Rel-15 이상을 대상으로 합니다. `03`은 각 WG에서 실제로 존재하는 `Rel-N` 디렉토리 중 N이 15 이상인 이름을 동적으로 찾아 번호순으로 처리합니다. 세 도구 모두 release 상한을 두지 않으며, `03`의 처리 대상은 디스크에 있는 디렉토리와 입력 CSV에 따라 정해집니다.

`01`은 페이지네이션 중 빠진 페이지를 기존 JSON의 행으로 보강할 수 있고, 스펙 요청 실패 시에도 기존 행을 보존합니다. 전체 모드에서 총량이 기존의 95% 미만이면 원본 교체를 거부합니다. 이 비율과 기존 행의 합집합은 현재 Portal의 완전성을 증명하지 않습니다. 개별 요청 실패는 종료 코드 1로 남깁니다.

JSON·CSV·aria2c 목록은 같은 폴더의 임시 파일을 완성한 뒤 교체합니다. 개별 파일 저장은 원자적이지만 여러 WG·release 파일을 함께 교체하는 트랜잭션은 없습니다.

`03`은 URL 해석 실패가 있으면 종료 코드 1을 반환합니다. 입력 CSV가 없는 release는 계속 건너뜁니다. `03b`는 release·자료 종류·TDoc 번호를 각각 구분해 비교합니다. ZIP 항목 목록을 읽을 수 있고 항목이 하나 이상인 파일을 디스크에 있는 것으로 셉니다. 이 단계는 ZIP 내용의 CRC를 검사하지 않습니다. `03b`는 종류별 URL 해석 결과가 비어 있어도 해당 다운로드 목록을 빈 내용으로 원자 교체합니다. URL 해석 실패는 보고서의 `ftp_failed`와 종료 코드 1로 기록하므로 새 실행의 보고서와 종료 상태를 함께 확인합니다.

검증기는 행 수·페이지 상한·파일 갱신 시각을 대조합니다. 개별 CR의 원문과 ZIP 내용 검사는 별도로 수행하며, 수집·분류·다운로드·검증 결과를 각각 기록합니다.

## 원본과 추출

원본 ZIP은 `data/data_raw/change-requests/tsg_ran/{WG}/{release}/{wg_docs,TSG}/`에 보관합니다. 압축 해제는 [../cleanup-guide.md](../cleanup-guide.md) §10과 `src/scripts/extract/`를 따릅니다. 수집 규칙은 [../../COLLECTION_RULES.md](../../COLLECTION_RULES.md)에 있습니다.
