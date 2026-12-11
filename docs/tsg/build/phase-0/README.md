# Phase-0 — 3GPP 문서 수집 공통 안내

3GPP 에서 RAN 작업반(WG)의 공식 문서를 내려받아 파싱할 수 있는 상태로 만드는 단계의 공통 안내입니다. 어느 WG 에도
따로 속하지 않는 수집 방법과, 모든 WG 에서 겪은 문제를 여기에 둡니다. WG 마다 다른 내용은 각 WG 의 phase-0 문서
(`docs/tsg/RAN/formal/RAN{N}/phase-0/`)에 있습니다.

- **대상 WG**: RAN1~5
- **대상 Release**: 기본은 Rel-15 이상입니다. TS/TR은 공식 archive의 판본을,
  CR은 Portal의 공식 Release 목록을 확인합니다. 선택 옵션과 TR 최신판 수집은 아래 상세 안내를 따릅니다.
- **문서 종류**: 회의 문서, 변경 요청(CR), 기술 규격(TS), 기술 보고서(TR)

수집한 양(파일 수 · 크기)은 이 문서에 적지 않습니다. 필요하면 `data/` 를 직접 셉니다.

## 수집 단계

| 단계 | 하는 일 | 상세 문서 |
|---|---|---|
| Step 1 | 회의 문서(기고문 · 토론 문서 · 결정 사항)와 회의록을 내려받습니다 | [step_1_meetings.md](./step_1_meetings.md) |
| Step 2 | TSG 에서 승인된 CR 의 ZIP 파일을 내려받습니다 | [step_2_change_requests.md](./step_2_change_requests.md) |
| Step 3 | WG 에 속한 TS 를 Release 별 final 판으로 내려받아 TS 번호 · Release 별 폴더에 바로 풉니다 | [step_3_specs_download.md](./step_3_specs_download.md) |
| Step 4 | 회의 문서와 CR 의 압축 파일을 풀어 문서 파일로 만듭니다 | [step_4_extraction.md](./step_4_extraction.md) |
| Step 6 | DOC/DOCX 변환을 검증하고 배포 원문과 변환물을 구분합니다 | [DOC→DOCX 공통 검증과 원본 보존](#doc-conversion) |
| Step 7 | WG 매핑에 속한 TR 최신판을 받고 검증한 원문으로 교체합니다 | [TR 최신판 수집 공통 동작](#tr-download) |

**Step 2 의 수집 방법**: 예전에는 Release 마다 Work Item 번호를 넣어 CR 을 찾았는데, 그 Work Item 에 속하지 않은
CR 이 많이 빠졌습니다. 그래서 Work Item 조건을 빼고 WG 매핑에 있는 TS 마다 따로 CR 을 찾으며, 내려받을 FTP 주소는
미리 적어 두지 않고 TSG TDoc 마다 Portal 다운로드 페이지에서 읽어 옵니다. 자세한 내용은 Step 2 문서에 있습니다.

<a id="doc-conversion"></a>

## DOC→DOCX 공통 검증과 원본 보존

각 WG의 `phase-0/transform/01_transform_doc_to_docx.py`는 Meetings·CR의 `derived` 디렉토리에서 DOC/DOCX를 처리합니다.
실제 산출명·배포본 판별은 [변환기 구현](../../../../scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py)의
`conversion_target`·`is_own_derivative`·`nested_member_names`를 따릅니다. WG별 재현 명령·측정값·고유 복구 사례는 각 WG의 Step-6 문서에 둡니다.

각 WG의 최초 검증은 자기 변환물이 없는 문서 수를 대조했습니다. 현행 미변환 후보 검사는 아래 원장·이름·머리 표지에 따른 후보 계수이며, 실제 변환·파서 성공은 해당 산출물과 이를 사용하는 파서의 검증으로 확인합니다.

추출과 변환이 같은 디렉토리에 쓰므로 `.doc` 은 변환 뒤에도 제자리에 남는다. 두 트리를 세어
대조하던 옛 표현은 현재 단일 디렉토리 구조와 다르다. 검사할 값("변환물 없는 `.doc` 수 = 0")은
그대로이고 표현만 바뀌었다. 같은 이름의 `.docx` 가 이미 있는데 우리 변환물이 아니면 그것은
배포 ZIP 에 `.doc` 과 함께 들어온 별개의 원본이므로, 변환물은 `X.doc.docx` 로 구분하여 저장한다.
원본의 존재를 변환 완료로 세지 않는다.

### 이전 변환물 정리

이전 규칙으로 생성된 파일은 ZIP 구성원과 바이트를 대조해 정리한다.

- 배포 ZIP에 포함된 `X.docx`가 `X.doc`의 변환물로 덮어써진 경우에는 ZIP에서 배포본을 복원한다.
  복원 후 `X.docx`와 `X.doc.docx`가 함께 남으면 Phase-6 파서의 판본 선택도 다시 확인한다(Phase-6 Step-1의 쌍 판 규칙).
- 배포되지 않은 이전 변환물 `X.docx` 곁에 `X.doc.docx`가 있으면, 현행 변환 대상은 `X.docx`이므로
  이전 생성기 서명 규칙에 따라 별도 이름으로 저장됐던 `X.doc.docx`는 코퍼스에서 지운다.

이전 실행에서는 배포본과 변환물을 같은 이름으로 저장하거나 생성기 서명으로 변환물 이름을 정했다.
현행 이름 판별만으로는 이 두 상태를 구분하지 못하므로 위 원본 대조가 필요하다.

### 중첩 ZIP의 배포본 판별

변환기는 폴더 이름과 짝인 `<폴더>.zip` 구성원을 따라 바깥 ZIP 안의 안쪽 ZIP까지 확인한다
(`nested_member_names`). 짝이 없는 폴더는 ZIP 안의 일반 폴더로 판별한다.

배포 ZIP 안의 `Y.zip`을 `Y/`에 해제한 뒤 중간 ZIP이 산출물 디렉토리에 남지 않으면, 바깥 ZIP의
구성원 목록만으로는 `Y/`의 배포본을 확인할 수 없다. 이전에는 이 조건에서 안쪽 배포본 `X.docx`를
변환물로 판별하여 같은 폴더의 `X.doc` 변환물이 그 파일을 덮어썼다.

### 미변환 후보와 부채 검사

미변환 후보는 `logs/common/data-axis-restructure/unconvertible_doc.tsv`에 증상·기록·경로·바이트를 남깁니다. `scripts/common/data-integrity/record_unconvertible_reasons.py --write`는 읽은 바이트 표지와 기존 변환 기록으로 설명할 수 있는 행을 덧적습니다. `NASCA`·`%TSD-`·CFB 내부 이름과 균등한 바이트 분포는 관측 표지이며, 실제 DRM 원인·암호화 형식·변환 불가능성은 그 표지만으로 확정하지 않습니다. 예산 초과·실패 문구는 당시 변환 기록이며 현재 재시도 결과와 구별합니다.

`scripts/common/data-integrity/check_doc_conversion_debt.py`는 이름·머리 표지로 제외되지 않은 후보를 원장 경로와 대조합니다. 형제 이름의 존재나 `PK` 머리만으로 변환·OOXML 유효성·파서 성공을 확정하지 않으며 원장의 원인 열도 검증하지 않습니다. 기본 실행은 입력을 사용하는 도구의 선언·새 미설명 경로·원장 불일치와 기존 baseline을 확인합니다. `--list`는 목록 출력이므로 기본 차단 검사와 구별합니다. WG 문서의 기존 진단·성공/실패 수치는 해당 실행 시점의 기록으로 보존합니다.

### DRM 래퍼의 이전 변환물과 후속 정리

두 변환기(Phase-0 `01_transform_doc_to_docx.py` · Phase-10 `03_transform_meeting.py`)는 래퍼 곁의
`.docx`가 현행 `is_own_derivative` 판정과 LibreOffice 서명(`is_libreoffice_output`)을 **모두 만족할 때만**
이전 변환물로 삭제한다(`stale_drm_derivatives`). 삭제는 되돌릴 수 없으므로 두 근거를 모두 요구한다.

변환기는 이미 파싱된 산출물을 지우지 않는다. 이전 변환물을 삭제한 자리에서는
`vectordb/parsed/tdocs/`의 해당 TDoc 폴더도 지우고 TDoc 컬렉션의 해당 포인트를 삭제해야 한다.
남은 산출물은 `scripts/common/data-integrity/check_parsed_content_legibility.py`(파싱 트리)와
`scripts/common/data-integrity/check_vdb_tree_parity.py`(트리와 컬렉션)로 검사한다.

`is_drm_wrapped` 도입 전에는 DRM 래퍼(`NASCA` · `%TSD-` 머리)를 LibreOffice에 전달해 래퍼 바이트를
UTF-16 글자로 읽은 `.docx`가 생성됐다(`㰣⌠乁千…`는 `<## NASCA DRM FILE - VER1.00 ##>`이다).
현행 변환기는 래퍼를 변환하지 않지만, 기존 `.docx`가 남아 있으면 독립 배포본처럼 복사되어
Phase-6 파서의 입력이 될 수 있으므로 위 정리가 필요하다.

<a id="tr-download"></a>

## TR 최신판 수집 공통 동작

[update_tr.py](../../../../scripts/tsg/RAN/formal/common/phase-0/update_tr.py)는
`data/inventory/RAN/wg_spec_mapping.json`의 WG별 TR 목록을 읽습니다.
받은 판·첨부 사례·파서 입력 사본의 위치는 각 WG의 `phase-0/step7_tr-download.md`에 둡니다.

- **최신판과 부재 판정**: 성공한 공식 archive 상위 목록에서 규격 디렉터리의 존재를 확인하고,
  해당 디렉터리의 본문 ZIP을 버전 코드로 비교합니다. `_attachments.zip`은 본문 버전 후보와 다운로드에서
  제외합니다. 상위 목록에서 부재를 확인한 경우만 `absent_verified`로 따로 셉니다.
  HTTP 403·404, 로그인 페이지, 절단되거나 구조가 바뀐 목록은 확인 실패이며, 실패가 있으면 종료 코드 1입니다.
- **같은 판 건너뛰기**: 파일명·CRC뿐 아니라 이전 실제 다운로드 검증 기록의 URL·SHA256·크기와
  ZIP의 모든 해제 파일 내용이 맞아야 `unchanged_verified`입니다. 증거가 없거나 해제본이 다르면 다시 받습니다.
- **교체와 원본 보존**: 새 ZIP의 CRC와 `.doc`·`.docx` 본문 파일의 존재를 확인한 뒤 같은 원문 폴더의 임시 위치에
  풀어 배치합니다. 교체 실패 때는 이전 파일을 되돌립니다. 성공 때 옮겨 둔 이전 ZIP·본문 등은
  `source/{TR}/.history/`에 보존합니다. 이 원본 판본은 작업 로그 정리 대상과 구분합니다.
- **`--dry-run`의 쓰기 범위**: 최신판 ZIP을 받거나 원문을 교체하지 않지만 HTTP 조회는 실행합니다.
  실제 목록 HTML과 조회·해시 검증 JSON은 `logs/common/bootstrap/inputs/tr-http/`에,
  선택 목록·규격별 판정은 `logs/common/bootstrap/inputs/tr-download-{WG}.json`에 씁니다.
  이 옵션을 파일 쓰기가 전혀 없는 검사로 해석하지 않습니다.

`download_ts_releases.py --doc-type TR`의 Release별 수집은 최신판 수집과 별도이며,
같은 규격의 `source/{TR}/Rel-N/`을 사용합니다. 위 최신판 수집의 부재 판정·검증 기록 설명을
다른 수집기의 판정 계약으로 대신 적용하지 않습니다.

## 폴더 구성

```
docs/tsg/build/phase-0/
├── README.md                       # 이 문서
├── step_1_meetings.md              # Step 1 상세
├── step_2_change_requests.md       # Step 2 상세
├── step_3_specs_download.md        # Step 3 상세
├── step_4_extraction.md            # Step 4 상세
├── wg_report_naming_patterns.md    # WG 마다 다른 점(이름 표기 · 폴더 이름 끝 · 판본을 부르는 말)
└── zero_byte_archive_losses.md     # 크기 0 ZIP 파일의 분포와 기존 재조회 결과
```

코드와 기록은 다음 위치에 있습니다. 지금 들어 있는 파일은 `ls` 로 확인합니다.

- WG 별 수집 코드: `scripts/tsg/RAN/formal/RAN{N}/phase-0/` (`meetings/` · `change-requests/` · `extract/` · `transform/`, RAN1 은 `TR/` 도 있음)
- 여러 WG 가 함께 쓰는 수집 코드: `scripts/tsg/RAN/formal/common/phase-0/`
- 실행 기록: `logs/tsg/RAN/formal/RAN{N}/phase-0/`
- 내려받은 문서: `data/corpus/tsg/RAN/formal/{문서 종류}/{WG}/` — 내려받은 원본은 `source/`, 풀거나 바꾼 결과는
  `derived/` 에 둡니다
- 다운로드 목록: `data/inventory/`

## 쓰는 도구

- Python 3 — `requests` · `beautifulsoup4`(웹 페이지 읽기), `csv` · `json`(데이터 처리)
- `aria2c` — 많은 파일을 한꺼번에 내려받기
- 저장 위치는 로컬 디스크입니다

---

## 공통 이슈

### 3GPP Portal 목록의 빈 응답

- **증상**: `crawl_by_spec.py` 가 모든 WG 에서 0건을 돌려줍니다. 응답은 HTTP 200 인데 표에 데이터 행이 없습니다.
- **기존 조사**: 모든 WG의 CR을 다시 수집하며 수천 건을 요청한 뒤 빈 응답이 관측됐습니다.
  Specifications 페이지에서도 데이터가 보이지 않아 당시에는 IP 차단 가능성을 고려했습니다.
  새 실행에서는 응답 상태와 목록 내용을 기록하고, 접속 제한·인증·사이트 상태를 확인하세요.
- **대신 쓸 자료**: 3GPP CRDB 파일(FTP `Information/Databases/Change_Request/CRDB_YYYYMMDD.zip`)로 결과를 대조합니다.
- **앞으로 지킬 것**: 요청 사이에 3초 이상 쉬고, WG 는 하나씩 차례로 수집합니다(동시에 여러 WG 를 돌리지 않습니다). `crawl_by_spec.py` 와 CR 의 `02_generate_download_list.py` 는 요청 사이에 3초를 쉬고 요청을 하나씩 보냅니다.

### aria2c 가 주소의 `#` 을 잘못 읽는 문제

- **증상**: 파일 이름에 `#` 이 든 파일(TDoc List 등)을 내려받지 못합니다.
- **원인**: aria2c 가 주소의 `#` 을 주소의 끝(HTTP fragment)으로 읽습니다.
- **해결**: `collect_urls.py` 에서 주소의 `#` 을 `%23` 으로 바꿉니다(RAN1~5 모두).
- **영향을 받는 파일**: 모든 WG 의 TDoc List(`TDoc_List_Meeting_{WG}#{N}.xlsx`)

### 다른 장비에서 옮겨 온 데이터에 빠진 파일

- **증상**: 옮겨 온 데이터에 이름에 `#` 이 든 파일, 최근 회의, 일부 CR ZIP 이 빠져 있었습니다.
- **해결**: FTP 의 파일 이름과 하나하나 대조해 빠진 것을 찾아 다시 내려받았습니다.
- **교훈**: 데이터를 옮긴 뒤에는 반드시 FTP 원본과 파일 이름 단위로 전부 대조합니다.
