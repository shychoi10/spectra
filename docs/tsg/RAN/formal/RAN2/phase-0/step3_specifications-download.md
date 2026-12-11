# Phase-0, Step-3: Download RAN2 Specifications (TS)

## Objective

3GPP FTP에서 RAN2 소속 TS의 Release별 판을 수집한다. 선택 범위의 각 Release에서 minor·patch가 가장 큰 판을 고른다. 기본 범위는 Rel-15 이상이며 상한은 없다. 아래 예시는 당시 범위인 Rel-15~19를 명시한다. 판 선택 규칙과 공통 절차는 [`docs/tsg/build/phase-0/step_3_specs_download.md`](../../../../build/phase-0/step_3_specs_download.md) 에 있다.

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**FTP 경로**: `https://www.3gpp.org/ftp/Specs/archive/{series}_series/{spec_number}/`
- 38-series: 38.300, 38.304, ..., 38.391
- 37-series: 37.324 (SDAP, 유일한 37-series)

## Download Status

당시 다운로드 메타 `data/corpus/tsg/RAN/formal/TS/RAN2/source/metadata/release_download_metadata.csv` 기준 14개 spec 의 판 59개를 받았고 모두 `Downloaded` 다. `.doc` 로만 배포된 판 1개는 `.docx` 로 바꿨다.

| TS | 비고 |
|----|------|
| 37.324 | 37-series (SDAP) |
| 38.300 | NR Overall description |
| 38.304 | UE procedures in Idle mode |
| 38.305 | Stage 2 positioning |
| 38.306 | UE radio access capabilities |
| 38.314 | L2 measurements |
| 38.321 | MAC protocol |
| 38.322 | RLC protocol |
| 38.323 | PDCP specification |
| 38.331 | RRC Protocol specification |
| 38.340 | BAP specification |
| 38.351 | SRAP Specification |
| 38.355 | SLPP Protocol |
| 38.391 | Ambient IoT MAC |

## 실행 방법

```bash
# 매핑의 RAN2 TS 전부
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN2 --doc-type TS --max-release 19

# FTP 목록만 보고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN2 --doc-type TS --max-release 19 --dry-run

# 특정 TS만
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN2 --doc-type TS --max-release 19 --specs 38.331

# .doc 로만 배포된 판을 derived 슬롯에 .docx 로 변환
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN2

# 표지의 Release · version 을 파일명과 대조
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN2
```

기존 대상 ZIP은 사용 가능 여부를 확인한 뒤 재사용하며 원본을 보존한다. 수집·추출 오류나 기존 판과의 충돌은 exit 1로 알린다. `--dry-run`도 선정 범위와 다운로드 계획 기록을 저장한다.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN2/source/
├── {spec}/
│   ├── Rel-15/   # 그 Release 의 final ZIP + 풀어 낸 문서
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

변환한 `.docx` 는 `data/corpus/tsg/RAN/formal/TS/RAN2/derived/{spec}/{Rel-N}/` 에, 표지 대조 결과는 `logs/tsg/RAN/formal/RAN2/phase-0/ts-cover/release_cover_verification.csv` 에 남는다.

## Troubleshooting

### Issue: 37.324 다운로드 실패
- **증상**: 예전 다운로더에서 37.324만 FTP 접근 실패
- **원인**: FTP 경로가 `38_series`로 고정되어 있었다. 37.324는 `37_series`에 있다
- **해결**: `download_ts_releases.py` 의 `ftp_series()` 가 spec 번호 앞자리로 시리즈를 정한다 (`37.xxx → 37_series`)
- **교훈**: RAN2는 37-series TS(37.324)를 포함. FTP 시리즈 하드코딩 금지

### Issue: WG-Spec 귀속 기준
- **배경**: 프로젝트 초기에는 번호 범위 규칙으로 TS 목록을 수동 선정
- **문제**: 누락(38.314, 38.351) 및 예외(38.307) 발생 가능
- **해결**: 3GPP 공식 DB(`List_of_Specifications`)의 `Responsible Primary` 필드 기반 매핑 JSON 구축
- **현재**: `data/inventory/RAN/wg_spec_mapping.json`이 Single Source of Truth
