# Phase-0, Step-2: Download RAN2 Change Requests

## Objective

3GPP Portal 에서 RAN2 TS 의 CR 목록을 수집하고, CR 이 실린 TSG TDoc ZIP 을 FTP 에서 받는다.

## 2단계 구조

### Step 2-1: CR 목록 크롤링

**소스**: 3GPP CR Portal (`portal.3gpp.org/ChangeRequests.aspx`)
**방식**: spec 하나 · Release 하나씩 검색, TSG 에서 approved 된 CR 만

**실행**:
```bash
python3 scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN2
```

RAN CR 목록을 만드는 것은 이 크롤러 하나다. `data/inventory/RAN/portal_data_all_ran.json` 은 옛 수집기의 결과이고 더는 갱신하지 않는다. 완결 판정, 기존 CSV 가 없을 때의 `--accept-first-seed`, 제거 수용 `--accept-removed` 는 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md) 「1. CR 목록」에 있다.

### Step 2-2: TSG TDoc 다운로드

`cr_list.csv` 의 TSG TDoc 마다 Portal 다운로드 페이지에서 FTP 주소를 읽어 aria2c 로 받는다.

**실행**:
```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/02_generate_download_list.py
python3 scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/03_download_with_aria2c.py
python3 scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/04_verify_downloads.py
```

각 단계의 동작과 실패 조건은 [Step 2 공통 절차](../../../../build/phase-0/step_2_change_requests.md)에 있다.

## 저장된 수집 기록

`data/corpus/tsg/RAN/formal/change-requests/RAN2/source/`의 당시 집계는 다음과 같다.

| Release | `cr_list.csv` 행 | 고유 TSG TDoc | `TSG/` ZIP | 그 가운데 목록에 없는 ZIP |
|---------|-----------------|--------------|-----------|------------------------|
| Rel-15 | 1,055 | 135 | 161 | 26 |
| Rel-16 | 1,103 | 205 | 242 | 37 |
| Rel-17 | 1,085 | 193 | 221 | 28 |
| Rel-18 | 964 | 196 | 212 | 16 |
| Rel-19 | 270 | 68 | 86 | 18 |
| Rel-20 | 5 | 0 | 0 | 0 |

당시 대조에서 목록이 가리키는 TSG TDoc은 모두 존재했다. 현재 파일 존재 여부는 위 검증 명령으로 확인한다. Rel-20 폴더와 `wg_docs/` 는 이 흐름이 만들지 않았다(공통 절차 문서 「데이터 위치」).

**목록에 없는 ZIP 125개**: 어느 Release 의 `cr_list.csv` 에도 나오지 않는 TSG TDoc 이다. 이 흐름이 받은 것이 아니고, 옛 수집기가 쓰던 Portal 수집 결과(`data/inventory/RAN/portal_data_all_ran.json`)에는 모두 나온다. 그 수집 결과에서 approved 된 CR 을 하나 이상 담은 것이 57개, 하나도 담지 않은 것(revised · withdrawn · not pursued · postponed 등)이 68개다. Step 4 의 압축 해제는 목록으로 거르지 않고 `TSG/` 의 ZIP 을 모두 푼다.

## 대상 Spec

14개 TS (`data/inventory/RAN/wg_spec_mapping.json` 의 `RAN2.TS`):

```
37.324, 38.300, 38.304, 38.305, 38.306, 38.314, 38.321,
38.322, 38.323, 38.331, 38.340, 38.351, 38.355, 38.391
```

## Output

```
data/corpus/tsg/RAN/formal/change-requests/RAN2/source/
├── Rel-15/
│   ├── metadata/cr_list.csv    # 1,055 rows
│   └── TSG/                    # 161 ZIPs
├── Rel-16/
│   ├── metadata/cr_list.csv    # 1,103 rows
│   └── TSG/                    # 242 ZIPs
├── Rel-17/ ...
├── Rel-18/ ...
├── Rel-19/ ...
└── Rel-20/ ...
```

같은 내용의 ZIP 은 파일 하나를 함께 쓴다(하드 링크). 저장된 집계에서 ZIP 922개는 inode 720개를 썼다. 03 은 받기 전에 대상 경로의 공유를 끊으므로, 한 이름을 다시 받아도 다른 이름의 내용은 바뀌지 않는다.

## Scripts

| 스크립트 | 경로 | 비고 |
|---------|------|------|
| CR 크롤러 (공통) | `scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN2` | spec 기반 |
| FTP 주소 찾기 | `scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/02_generate_download_list.py` | Portal → FTP, 3초 간격 |
| aria2c 다운로드 | `scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/03_download_with_aria2c.py` | 받은 ZIP 의 CRC 확인 |
| 다운로드 검증 | `scripts/tsg/RAN/formal/RAN2/phase-0/change-requests/04_verify_downloads.py` | 목록의 TSG TDoc 이 다 있는지 |

## Troubleshooting

### Issue: workitem 기반 크롤러로 CR 목록 손실
- **증상**: Rel-16~19 CSV 줄 수가 비정상적으로 적었다(예: Rel-16 이 44줄)
- **원인**: workitem 으로 검색하던 옛 크롤러는 그 workitem 에 속한 CR 만 모았다
- **해결**: `crawl_by_spec.py --wg RAN2`(spec 기반)로 전 Release 를 다시 크롤링했다
- **결과**: Rel-16: 44 → 1,099건 복구

### Issue: 37.324 CR 8건 CSV 누락
- **증상**: CRDB 교차검증에서 RAN2 CSV 가 CRDB 보다 8건 적었다
- **원인**: 크롤링 때 37.324 가 spec 목록에서 빠졌다(매핑 JSON 에는 있었다)
- **해결**: CRDB 에서 37.324 approved CR 8건을 뽑아 CSV 에 더했다. 당시 목록의 37.324 행은 8개였다
- **교훈**: 크롤링 뒤에는 CRDB 와 건수를 대조한다
