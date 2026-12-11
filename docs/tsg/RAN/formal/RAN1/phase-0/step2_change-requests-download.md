# Phase-0, Step-2: Download RAN1 Change Requests

## Objective

3GPP Portal 에서 RAN1 TS 의 CR 목록을 수집하고, CR 이 실린 TSG TDoc ZIP 을 FTP 에서 받는다.

## 2단계 구조

### Step 2-1: CR 목록 크롤링

**소스**: 3GPP CR Portal (`portal.3gpp.org/ChangeRequests.aspx`)
**방식**: spec 하나 · Release 하나씩 검색, TSG 에서 approved 된 CR 만

**실행**:
```bash
python3 scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN1
```

RAN CR 목록을 만드는 것은 이 크롤러 하나다. `data/inventory/RAN/portal_data_all_ran.json` 은 옛 수집기의 결과이고 더는 갱신하지 않는다. 완결 판정, 기존 CSV 가 없을 때의 `--accept-first-seed`, 제거 수용 `--accept-removed` 는 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md) 「1. CR 목록」에 있다.

### Step 2-2: TSG TDoc 다운로드

`cr_list.csv` 의 TSG TDoc 마다 Portal 다운로드 페이지에서 FTP 주소를 읽어 aria2c 로 받는다.

**실행**:
```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/02_generate_download_list.py
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/03_download_with_aria2c.py
python3 scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/04_verify_downloads.py
```

각 단계의 동작과 실패 조건은 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md)에 있다.

## WG TDoc 과 TSG TDoc

- WG TDoc: RAN1 회의에 올라온 CR 초안이다(예: `R1-2414467`). WG1_RL1 FTP 의 회의 `Docs/` 에 있다.
- TSG TDoc: RAN 총회에 올라간 CR 묶음이다(예: `RP-243396`). TSG_RAN FTP 의 `TSGR_{N}/Docs/` 에 있고, CR 여러 건이 TDoc 하나에 묶이기도 한다.

이 단계는 TSG TDoc 만 받는다. 크롤러가 TSG 에서 approved 된 CR 만 모으므로, 목록이 가리키는 TSG TDoc 은 승인된 CR 을 담는다. 같은 CR 의 WG TDoc 은 회의 자료(Step 1)에도 들어 있다.

## 대상 Spec

8개 TS (`data/inventory/RAN/wg_spec_mapping.json` 의 `RAN1.TS`):

```
38.201, 38.202, 38.211, 38.212, 38.213, 38.214, 38.215, 38.291
```

## 수집 후 측정 기록

아래 값은 문서 갱신 당시 `data/corpus/tsg/RAN/formal/change-requests/RAN1/source/` 를 대조한 기록이다. 이후 실행의 확보 범위는 현재 CSV와 다운로드 검증 결과로 확인한다.

| Release | `cr_list.csv` 행 | 고유 TSG TDoc | `TSG/` ZIP | 그 가운데 목록에 없는 ZIP |
|---------|-----------------|--------------|-----------|------------------------|
| Rel-15 | 212 | 42 | 57 | 15 |
| Rel-16 | 550 | 183 | 194 | 11 |
| Rel-17 | 576 | 209 | 219 | 10 |
| Rel-18 | 463 | 150 | 157 | 7 |
| Rel-19 | 166 | 56 | 81 | 25 |
| Rel-20 | 3 | 1 | 1 | 0 |

목록이 가리키는 TSG TDoc 은 모두 받아져 있다. Rel-20 폴더와 `wg_docs/` 는 이 흐름이 만들지 않았다(공통 절차 문서 「데이터 위치」).

**목록에 없는 ZIP 68개**: 어느 Release 의 `cr_list.csv` 에도 나오지 않는 TSG TDoc 이다. 이 흐름이 받은 것이 아니고, 옛 수집기가 쓰던 Portal 수집 결과(`data/inventory/RAN/portal_data_all_ran.json`)에는 모두 나온다. 그 수집 결과의 TSG 상태로 나누면 approved 39 · revised 21 · withdrawn 3 · reissued 3 · not pursued 1 · 빈칸 1 이다. 예를 들어 `Rel-15/TSG/RP-181642.zip` 은 38.213 CR 0004 를 담는데, 이 CR 은 TSG 상태가 비어 있어 지금의 목록에는 없다. Step 4 의 압축 해제는 목록으로 거르지 않고 `TSG/` 의 ZIP 을 모두 푼다.

## Output

```
data/corpus/tsg/RAN/formal/change-requests/RAN1/source/
├── Rel-15/
│   ├── metadata/cr_list.csv    # 212 rows
│   └── TSG/                    # 57 ZIPs
├── Rel-16/
│   ├── metadata/cr_list.csv    # 550 rows
│   └── TSG/                    # 194 ZIPs
├── Rel-17/ ...
├── Rel-18/ ...
├── Rel-19/ ...
└── Rel-20/ ...
```

같은 내용의 ZIP 은 파일 하나를 함께 쓴다(하드 링크). 그래서 ZIP 709개가 inode 584개를 쓴다. 03 은 받기 전에 대상 경로의 공유를 끊으므로, 한 이름을 다시 받아도 다른 이름의 내용은 바뀌지 않는다.

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| CR 크롤러 (공통) | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN1` | spec 기반 |
| FTP 주소 찾기 | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/02_generate_download_list.py` | Portal → FTP, 3초 간격 |
| aria2c 다운로드 | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/03_download_with_aria2c.py` | 받은 ZIP 의 CRC 확인 |
| 다운로드 검증 | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/04_verify_downloads.py` | 목록의 TSG TDoc 이 다 있는지 |
| 압축 해제 | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py` | Step 4 |

## Troubleshooting

### Issue: 원본 `TSG/` 폴더에 압축을 푼 폴더가 섞임
- **증상**: `source/Rel-*/TSG/` 에 ZIP 과 그 ZIP 을 푼 폴더 115개가 함께 있었다
- **원인**: 초기 구축 때 원본 폴더 안에서 바로 압축을 풀었다
- **해결**: `derived/` 에 같은 내용이 있는지 확인한 뒤 원본 쪽 폴더 115개를 지웠다
- **교훈**: `source/` 에는 받은 파일만 둔다. 압축은 `derived/` 에 푼다

### Issue: TSG ZIP 105건 미다운로드
- **증상**: `cr_list.csv` 에는 있는데 받지 않은 TSG TDoc 이 105건 있었다
- **원인**: RAN2~5 의 CR 을 보충할 때 RAN1 을 빠뜨렸다
- **해결**: 02 → 03 을 다시 돌려 받았다
- **교훈**: 다섯 WG 에 같은 작업을 할 때는 WG 마다 04 를 돌려 확인한다
