# Step 2: Change Requests Collection

RAN1~5 가 담당하는 TS 의 CR(Change Request)을 3GPP Portal 에서 찾아, CR 이 실린 TSG TDoc ZIP 을 받는 단계다. 이 문서는 다섯 WG 에 공통인 절차만 적는다. WG 별 대상 spec · 수집 현황 · 문제 해결 기록은 각 WG 문서에 있다.

- [RAN1](../../RAN/formal/RAN1/phase-0/step2_change-requests-download.md) · [RAN2](../../RAN/formal/RAN2/phase-0/step2_change-requests-download.md) · [RAN3](../../RAN/formal/RAN3/phase-0/step2_change-requests-download.md) · [RAN4](../../RAN/formal/RAN4/phase-0/step2_change-requests-download.md) · [RAN5](../../RAN/formal/RAN5/phase-0/step2_change-requests-download.md)

## 흐름

| 순서 | 스크립트 | 하는 일 | 실패하면 |
|------|---------|--------|---------|
| 1 | `scripts/common/bootstrap/prepare_inputs.py --kind cr --wg {WG} --accept-verified-first-seed` | 공통 크롤러로 Release별 CR 목록(`cr_list.csv`)을 수집·검증한다 | spec별 총계·키·Release가 다르거나, 최초 두 수집 결과가 다르거나, 기존 키가 빠지면 해당 Release의 CSV를 보존하고 exit 1 |
| 2 | `scripts/tsg/RAN/formal/{WG}/phase-0/change-requests/02_generate_download_list.py` | TSG TDoc 마다 FTP 주소를 찾아 aria2c 입력 파일을 만든다 | FTP 주소를 얻지 못한 TDoc 이 있으면 exit 1 |
| 3 | `.../change-requests/03_download_with_aria2c.py` | 입력 파일의 ZIP 을 받고 온전한지 본다 | 받은 ZIP 이 깨져 있으면 exit 1 |
| 4 | `.../change-requests/04_verify_downloads.py` | 목록의 TSG TDoc 이 모두 받아졌는지 본다 | 하나라도 없으면 exit 1 |

빌드 그래프에서는 `p0.cr.crawl` → `p0.cr.download_list` → `p0.cr.download` → `p0.cr.verify` 차례로 돈다(`scripts/common/bootstrap/stages.yaml`).

## 1. CR 목록: bootstrap과 수동 실행

설치 스크립트의 `p0.cr.crawl`은 `prepare_inputs.py`를 실행하며, 이 도구가
`crawl_by_spec.py`의 수집·쓰기 함수를 호출한다. 새 PC에서는 이 경로로 최초 입력을 만든다.

```bash
python3 scripts/common/bootstrap/prepare_inputs.py \
  --kind cr --wg RAN1 --accept-verified-first-seed
```

회의 폴더를 줄여 구축하더라도 CR은 선택 WG의 매핑 전체 TS와 아래 Release 목록을 대상으로
수집한다. 회의 필터는 CR 검색 조건으로 전달되지 않는다.

- 대상 spec: `data/inventory/RAN/wg_spec_mapping.json` 의 WG 별 TS 목록
- 대상 Release: Rel-N(N ≥ 15), 상한 없음. 기본 실행은 공식 Portal의 Target Release 위젯에서 표시명과 검색 코드를 읽고, 기존 원본 슬롯의 Rel-N 폴더를 합쳐 순서대로 수집한다. 코드에 있는 Rel-15~19 표는 기존 값과의 충돌을 검사하는 기준이며 수집 상한이 아니다. 새 Release의 코드는 번호에서 계산하지 않고 현재 위젯의 값으로 확인한다. 기존 폴더에만 있고 공식 코드를 확인하지 못한 Release는 실패로 보고한다.
- 검색 조건: spec 하나와 Release 하나, `tsgstatus=2`(TSG 에서 approved 된 CR)
- 출력: `data/corpus/tsg/RAN/formal/change-requests/{WG}/source/{Release}/metadata/cr_list.csv`

workitem으로 검색하면 그 workitem에 속한 CR만 나오므로 spec으로 검색한다. CR 검색 페이지를
요청하기 전에는 3초를 쉬고, 같은 페이지만 되돌아오면 총계와 받은 행을 비교해 완결 여부를 판정한다.
공식 위젯의 표시명·검색 코드·기존 코드가 충돌하거나 구조가 바뀌면 원인을 확인한 뒤 재실행한다.

Portal의 CR 표는 가장 큰 표에서 칸이 20개인 행을 읽는다. bootstrap은 전체 0건을 수용할 때
HTTP 200 응답의 검색 조건과 표지 총계를 추가로 확인한다. 이 절차는
아래 「빈 Release 확인」과 같다.

RAN CR 목록을 만드는 것은 이 크롤러 하나다. `data/inventory/RAN/portal_data_all_ran.json` 은 옛 수집기(`scripts/common/corpus-collection/src/scripts/change-requests/01_crawl_portal_ran.py`)의 결과이고 더는 갱신하지 않는다.

**완결 판정.** HTTP 200 이어도 다음은 그 spec 의 수집 실패로 보고, 그 Release 의 `cr_list.csv` 를 쓰지 않는다.

- 표가 하나도 없는 응답(오류 화면)
- 데이터 행 표지(`rgRow` · `rgAltRow`)가 붙었는데 20칸으로 읽지 못했거나 spec 번호가 빈 행(표 구조 변경)
- 행을 받았는데 결과 위 표지의 「N items in M pages」 총계를 읽지 못함, 또는 페이지마다 총계가 다름
- 중복 제거 전 받은 행 수가 총계보다 적음(절단), 또는 중복 제거 뒤 CR 수가 총계보다 많음(총계 판독 오류). 총계는 Portal 이 돌려준 행 수라 같은 CR 이 두 번 나온 행도 센다

행이 하나도 없는 spec 은 표지로 가른다. 표지가 총계 0 을 명시하면 확인된 0 으로 받는다. 표지가 없거나 총계를 읽지 못했거나, 총계가 0보다 큰데 행이 없으면(절단) 확인되지 않은 0 이므로 그 Release 를 쓰지 않는다. 기존 CSV 에 행이 있던 spec 이 확인된 0 이 되어도 그 키를 지우는 것은 아래 「쓰기」의 키 손실 거부가 막는다. spec 마다의 판정(`complete` · `confirmed_empty` · `unconfirmed_empty` · `failed`)은 출력과 모듈의 `LAST_SPEC_STATUS` 에 남는다.

**bootstrap의 최초 쓰기.** `--accept-verified-first-seed`는 매핑 전체 spec의 총계와 CR 키·소속·Release를
검사하고, 최초 수집을 독립적으로 한 번 더 실행한다. 두 결과의 내용과 spec별 판정이 같으면
기존 writer로 원자적으로 CSV를 교체한다. 기존 CSV의 CR(spec·CR 번호·revision)이 새 결과에서
빠지면 기존 키 손실 검사가 저장을 보류한다. 이 경로는 제거 승인 키를 자동으로 전달하지 않는다.

**빈 Release 확인.** 현재 공식 Release 코드가 확인된 기본 bootstrap 실행에서 전체 0건이면
모든 spec의 0건 표지를 두 차례 수집한다. 각 회차에는 같은 Portal 클라이언트가 과거 Release의
실제 approved CR을 읽는 양성 대조를 수행한다. 요청 조건의 응답값, CR 표의 열, HTTP 상태·URL과
원문 SHA를 대조하고 두 회차 결과가 일치하면 헤더만 있는 CSV를 만든다. 기존 비어 있지 않은 CSV의
키는 이 절차로 지워지지 않는다. 공식 위젯 수집·CR 페이지 근거·대조 결과는 다음 위치에 남는다.

- `logs/common/bootstrap/inputs/portal-releases/`: 공식 위젯 HTML과 코드 확인 기록
- `logs/common/bootstrap/inputs/cr-http/`: 검색 응답 원문과 HTTP 기록
- `logs/common/bootstrap/inputs/cr-{WG}-{Release}.json`: 수집 회차, spec 판정과 CSV 인계 기록

**크롤러를 직접 실행할 때.** 수동 CLI에는 별도 옵션이 있다. `--releases Rel-18 Rel-19`로
Release를 지정하면 기본 위젯 탐색을 생략한다. 코드 표에 없는 Release는 공식 Portal에서 확인한
`--release-code Rel-N=숫자코드`를 함께 지정한다. 최초 CSV 쓰기는 `--accept-first-seed`,
확인된 제거 키만 수용하는 쓰기는 `--accept-removed <키 CSV>`를 사용한다
(열 `spec_number`, `cr_number`, `revision`). 수동 CLI의 전체 0건 보호는 유지된다.
`--dry-run`은 실제 CR 검색을 수행하며 CSV를 쓰지 않는다. HTTP 근거 파일은 기록한다.
따라서 호출 없이 계획만 확인하는 옵션과 구분해서 사용한다.

## 2. FTP 주소 찾기 (`02_generate_download_list.py`)

`cr_list.csv` 의 고유한 `tsg_tdoc` 마다 Portal 다운로드 페이지(`DownloadTDoc.aspx?contributionUid={TDoc}`)를 열어, 페이지의 `window.location.href='https://www.3gpp.org/ftp/...'` 에서 FTP 주소를 읽는다. 회의 번호를 추측하지 않는다.

다섯 WG의 `02_generate_download_list.py`와 `04_verify_downloads.py`는
[`cr_download_lists.py`](../../../../scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py)를 호출한다.
WG별 기존 명령은 유지하며, 공용 도구를 직접 실행할 때는 WG를 명시한다.

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py list --wg RAN2
python3 scripts/tsg/RAN/formal/common/phase-0/cr_download_lists.py verify --wg RAN2
```

Portal 요청은 하나씩 보낸다. 앞 요청의 시작부터 다음 요청까지 최소 3초를 유지하며,
Release가 바뀌거나 재시도할 때도 같은 간격을 적용한다. 같은 실행에서 주소를 확인한
TSG TDoc은 다른 Release에서 그 주소를 재사용한다. 실패한 조회는 다시 시도하며,
실행을 마치면 메모리의 주소 목록도 사라진다. 수천 건을 새로 조회하는 범위는 요청 간격을
고려해 실행 시간을 잡는다([Phase-0 README](README.md) 「3GPP Portal 목록의 빈 응답」).

출력: `logs/tsg/RAN/formal/{WG}/phase-0/change-requests/aria2c_input_tsg.txt`

```
{Portal 페이지가 가리키는 FTP 주소}
  dir=data/corpus/tsg/RAN/formal/change-requests/{WG}/source/{Release}/TSG
  out={TSG TDoc}.zip
```

같은 TSG TDoc 이 여러 Release 의 목록에 나오면 Release 마다 한 줄씩 들어가, 각 Release 의 `TSG/` 에 따로 받는다.

HTTP 조회 전에 모든 대상 CSV의 필수 열과 TDoc 식별자 형식을 확인한다. 형식 오류나
조회 결과 0건이면 다운로드 입력 파일을 빈 목록으로 교체하고 exit 1로 끝낸다.
주소 일부만 확인되면 확인한 항목을 기록하고 exit 1로 끝낸다. 파일은 임시 파일에서
원자적으로 교체하므로 쓰기 실패로 입력 목록이 중간에서 잘리지 않는다.

## 3. 받기 (`03_download_with_aria2c.py`)

받기 전에 입력 파일의 항목을 거른다. 목적지에 온전한 ZIP 이 있고 `.aria2` 제어 파일이 없으면 건너뛰고, 받다 만 파일과 깨진 파일은 지운 뒤 처음부터 다시 받는다. 이어 받지 않는 까닭은 원격에 같은 이름으로 새 판이 올라왔을 때 옛 판 앞부분과 새 판 뒷부분이 이어 붙기 때문이다.

aria2c 주요 옵션:

| 옵션 | 값 |
|------|----|
| `--max-concurrent-downloads` | 20 |
| `--max-connection-per-server` | 16 |
| `--split` / `--min-split-size` | 5 / 1M |
| `--continue` | false |
| `--max-tries` / `--retry-wait` | 5 / 3초 |
| `--timeout` / `--connect-timeout` | 60 / 30초 |

받은 ZIP 은 CRC 까지 읽는다(파이썬 `zipfile` 이 거부하면 `7z t` 로 한 번 더 본다). 깨진 ZIP 은 연결 하나로 한 번 더 받는다. 다시 받은 판이 온전하면 그것으로 바꾸고, 다시 받은 판도 깨져 있으면서 바이트가 첫 판과 같으면 원격 판이 깨진 것으로 보고 경고만 남긴다. 그 밖의 경우는 지우고 exit 1 로 끝난다.

로그: `logs/tsg/RAN/formal/{WG}/phase-0/change-requests/aria2c_download_tsg.log`

## 4. 검증 (`04_verify_downloads.py`)

Release 마다 `cr_list.csv` 의 고유한 `tsg_tdoc` 에 대해 `TSG/{tsg_tdoc}.zip` 이 있는지 본다. 파일이 없거나 `.aria2` 제어 파일이 남아 있으면 없는 것으로 센다. 없는 TDoc 은 그 TDoc 에 묶인 spec · CR 번호와 함께 출력한다. 하나라도 없거나 `cr_list.csv` 가 없는 Release 가 있으면 exit 1 이다. 2 → 3 을 다시 돌리면 3 이 온전한 파일은 건너뛰고 없는 것만 받는다.

이 검증은 파일 존재와 다운로드 진행 상태를 확인한다. 압축물의 형식·CRC 검사는
앞의 다운로드 단계에서 수행한다. 회귀 시험은 임시 CSV와 모형 HTTP 응답으로
WG·Release별 경로, 중복 조회 제거, 재시도 간격, 부분 실패와 파일 교체 실패를 검사한다.

```bash
python3 -B scripts/tsg/RAN/formal/common/phase-0/test_cr_download_lists.py
```

## 데이터 위치

```
data/corpus/tsg/RAN/formal/change-requests/{WG}/
├── source/
│   └── {Release}/
│       ├── metadata/cr_list.csv    # 1 의 출력
│       └── TSG/{TSG TDoc}.zip      # 3 의 출력
└── derived/                        # 압축을 푼 CR (Step 4)
```

`TSG/` 에는 `cr_list.csv` 가 가리키지 않는 ZIP 도 있다. 옛 수집기가 넓은 CR 목록으로 받은 것이고, 그 가운데에는 TSG 에서 approved 되지 않은 CR(revised · withdrawn · not pursued 등)의 묶음도 있다. WG 별 수는 각 WG 문서에 있다. Step 4 의 압축 해제는 목록으로 거르지 않고 `TSG/` 의 ZIP 을 모두 푼다.

기존 작업 디렉터리에는 별도 수집기로 받은 `source/{Release}/wg_docs/`(WG TDoc ZIP)가
남아 있을 수 있다. 이 문서의 다운로드 경로는 `metadata/cr_list.csv`와 `TSG/`다.
현재 기본 수집은 공식 위젯에서 확인된 Rel-20·Rel-21 등 새 Release도 대상으로 삼는다.
이전 작업의 폴더가 있다는 사실만으로 현재 수집의 완료 여부를 판단하지 않고,
해당 실행의 CSV와 원본 자료 검증 기록을 확인한다.

## 다음 단계

받은 ZIP 의 압축 해제는 [Step 4: Data Extraction](step_4_extraction.md) 에 있다.

## 참고 자료

- 3GPP Portal CR 검색: https://portal.3gpp.org/ChangeRequests.aspx
- 3GPP FTP: https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/
- aria2c: https://aria2.github.io/
