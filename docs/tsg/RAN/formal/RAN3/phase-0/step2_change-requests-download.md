# Phase-0, Step-2: Download RAN3 Change Requests

## Objective

3GPP Portal 에서 RAN3 TS 의 CR 목록을 수집하고, CR 이 실린 TSG TDoc ZIP 을 FTP 에서 받는다.

## 2단계 구조

### Step 2-1: CR 목록 크롤링

**소스**: 3GPP CR Portal (`portal.3gpp.org/ChangeRequests.aspx`)
**방식**: spec 하나 · Release 하나씩 검색, TSG 에서 approved 된 CR 만

**실행**:
```bash
python3 scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN3
```

RAN CR 목록을 만드는 것은 이 크롤러 하나다. `data/inventory/RAN/portal_data_all_ran.json` 은 옛 수집기의 결과이고 더는 갱신하지 않는다. 완결 판정, 기존 CSV 가 없을 때의 `--accept-first-seed`, 제거 수용 `--accept-removed` 는 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md) 「1. CR 목록」에 있다.

### Step 2-2: TSG TDoc 다운로드

`cr_list.csv` 의 TSG TDoc 마다 Portal 다운로드 페이지에서 FTP 주소를 읽어 aria2c 로 받는다.

**실행**:
```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/02_generate_download_list.py
python3 scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/03_download_with_aria2c.py
python3 scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/04_verify_downloads.py
```

각 단계의 동작과 실패 조건은 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md)에 있다.

## 저장된 수집 기록

`data/corpus/tsg/RAN/formal/change-requests/RAN3/source/`의 당시 집계는 다음과 같다.

| Release | `cr_list.csv` 행 | 고유 TSG TDoc | `TSG/` ZIP | 그 가운데 목록에 없는 ZIP |
|---------|-----------------|--------------|-----------|------------------------|
| Rel-15 | 511 | 79 | 91 | 12 |
| Rel-16 | 639 | 179 | 208 | 29 |
| Rel-17 | 585 | 165 | 184 | 19 |
| Rel-18 | 508 | 136 | 143 | 7 |
| Rel-19 | 199 | 45 | 56 | 11 |
| Rel-20 | 93 | 0 | 0 | 0 |

당시 대조에서 목록이 가리키는 TSG TDoc은 모두 존재했다. 현재 파일 존재 여부는 위 검증 명령으로 확인한다. Rel-20 폴더와 `wg_docs/` 는 이 흐름이 만들지 않았다(공통 절차 문서 「데이터 위치」).

**목록에 없는 ZIP 78개**: 어느 Release 의 `cr_list.csv` 에도 나오지 않는 TSG TDoc 이다. 이 흐름이 받은 것이 아니고, 옛 수집기가 쓰던 Portal 수집 결과(`data/inventory/RAN/portal_data_all_ran.json`)에는 모두 나온다. 그 수집 결과에서 approved 된 CR 을 하나 이상 담은 것이 37개, 하나도 담지 않은 것(revised · withdrawn · not pursued · postponed 등)이 41개다. Step 4 의 압축 해제는 목록으로 거르지 않고 `TSG/` 의 ZIP 을 모두 푼다.

## 대상 Spec

24개 TS (`data/inventory/RAN/wg_spec_mapping.json` 의 `RAN3.TS`):

```
38.401, 38.410, 38.411, 38.412, 38.413, 38.414, 38.415,
38.420, 38.421, 38.422, 38.423, 38.424, 38.425, 38.455,
38.460, 38.461, 38.462, 38.463, 38.470, 38.471, 38.472,
38.473, 38.474, 38.475
```

## Output

```
data/corpus/tsg/RAN/formal/change-requests/RAN3/source/
├── Rel-15/
│   ├── metadata/cr_list.csv    # 511 rows
│   └── TSG/                    # 91 ZIPs
├── Rel-16/
│   ├── metadata/cr_list.csv    # 639 rows
│   └── TSG/                    # 208 ZIPs
├── Rel-17/ ...
├── Rel-18/ ...
├── Rel-19/ ...
└── Rel-20/ ...
```

같은 내용의 ZIP 은 파일 하나를 함께 쓴다(하드 링크). 저장된 집계에서 ZIP 682개는 inode 539개를 썼다. 03 은 받기 전에 대상 경로의 공유를 끊으므로, 한 이름을 다시 받아도 다른 이름의 내용은 바뀌지 않는다.

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| CR 크롤러 (공통) | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN3` | spec 기반 |
| FTP 주소 찾기 | `scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/02_generate_download_list.py` | Portal → FTP, 3초 간격 |
| aria2c 다운로드 | `scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/03_download_with_aria2c.py` | 받은 ZIP 의 CRC 확인 |
| 다운로드 검증 | `scripts/tsg/RAN/formal/RAN3/phase-0/change-requests/04_verify_downloads.py` | 목록의 TSG TDoc 이 다 있는지 |
