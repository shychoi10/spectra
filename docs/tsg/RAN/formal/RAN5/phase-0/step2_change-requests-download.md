# Phase-0, Step-2: Download RAN5 Change Requests

## Objective

3GPP Portal 에서 RAN5 TS 의 CR 목록을 수집하고, CR 이 실린 TSG TDoc ZIP 을 FTP 에서 받는다.

## 2단계 구조

### Step 2-1: CR 목록 크롤링

**소스**: 3GPP CR Portal (`portal.3gpp.org/ChangeRequests.aspx`)
**방식**: spec 하나 · Release 하나씩 검색, TSG 에서 approved 된 CR 만

**실행**:
```bash
python3 scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN5
```

RAN CR 목록을 만드는 것은 이 크롤러 하나다. `data/inventory/RAN/portal_data_all_ran.json` 은 옛 수집기의 결과이고 더는 갱신하지 않는다. 완결 판정, 기존 CSV 가 없을 때의 `--accept-first-seed`, 제거 수용 `--accept-removed` 는 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md) 「1. CR 목록」에 있다.

### Step 2-2: TSG TDoc 다운로드

`cr_list.csv` 의 TSG TDoc 마다 Portal 다운로드 페이지에서 FTP 주소를 읽어 aria2c 로 받는다.

**실행**:
```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-0/change-requests/02_generate_download_list.py
python3 scripts/tsg/RAN/formal/RAN5/phase-0/change-requests/03_download_with_aria2c.py
python3 scripts/tsg/RAN/formal/RAN5/phase-0/change-requests/04_verify_downloads.py
```

각 단계의 동작과 실패 조건은 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md)에 있다.

## 저장된 수집 기록

`data/corpus/tsg/RAN/formal/change-requests/RAN5/source/`의 당시 집계는 다음과 같다.

| Release | `cr_list.csv` 행 | 고유 TSG TDoc | `TSG/` ZIP | 그 가운데 목록에 없는 ZIP |
|---------|-----------------|--------------|-----------|------------------------|
| Rel-15 | 2,666 | 52 | 96 | 44 |
| Rel-16 | 6,303 | 226 | 299 | 73 |
| Rel-17 | 7,240 | 546 | 601 | 55 |
| Rel-18 | 4,737 | 498 | 540 | 42 |
| Rel-19 | 1,523 | 200 | 266 | 66 |
| Rel-20 | 9 | 0 | 0 | 0 |
| Rel-21 | 1 | 0 | 0 | 0 |

당시 대조에서 목록이 가리키는 TSG TDoc은 모두 존재했다. 현재 파일 존재 여부는 위 검증 명령으로 확인한다. Rel-20 · Rel-21 폴더와 `wg_docs/` 는 이 흐름이 만들지 않았다(공통 절차 문서 「데이터 위치」).

**목록에 없는 ZIP 280개**: 어느 Release 의 `cr_list.csv` 에도 나오지 않는 TSG TDoc 이다. 이 흐름이 받은 것이 아니고, 옛 수집기가 쓰던 Portal 수집 결과(`data/inventory/RAN/portal_data_all_ran.json`)에는 모두 나온다. 그 수집 결과에서 approved 된 CR 을 하나 이상 담은 것이 278개, 하나도 담지 않은 것(revised · withdrawn · not pursued · postponed 등)이 2개다. Step 4 의 압축 해제는 목록으로 거르지 않고 `TSG/` 의 ZIP 을 모두 푼다.

## 대상 Spec

15개 TS (`data/inventory/RAN/wg_spec_mapping.json` 의 `RAN5.TS`, 서브파트 포함):

```
38.508-1, 38.508-2, 38.509, 38.521-1, 38.521-2, 38.521-3, 38.521-4,
38.521-5, 38.522, 38.523-1, 38.523-2, 38.523-3, 38.533, 38.551,
38.561
```

## Output

```
data/corpus/tsg/RAN/formal/change-requests/RAN5/source/
├── Rel-15/
│   ├── metadata/cr_list.csv    # 2,666 rows
│   └── TSG/                    # 96 ZIPs
├── Rel-16/
│   ├── metadata/cr_list.csv    # 6,303 rows
│   └── TSG/                    # 299 ZIPs
├── Rel-17/ ...
├── Rel-18/ ...
├── Rel-19/ ...
├── Rel-20/ ...
└── Rel-21/ ...
```

같은 내용의 ZIP 은 파일 하나를 함께 쓴다(하드 링크). 저장된 집계에서 ZIP 1,802개는 inode 1,442개를 썼다. 03 은 받기 전에 대상 경로의 공유를 끊으므로, 한 이름을 다시 받아도 다른 이름의 내용은 바뀌지 않는다.

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| CR 크롤러 (공통) | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN5` | spec 기반 |
| FTP 주소 찾기 | `scripts/tsg/RAN/formal/RAN5/phase-0/change-requests/02_generate_download_list.py` | Portal → FTP, 3초 간격 |
| aria2c 다운로드 | `scripts/tsg/RAN/formal/RAN5/phase-0/change-requests/03_download_with_aria2c.py` | 받은 ZIP 의 CRC 확인 |
| 다운로드 검증 | `scripts/tsg/RAN/formal/RAN5/phase-0/change-requests/04_verify_downloads.py` | 목록의 TSG TDoc 이 다 있는지 |
