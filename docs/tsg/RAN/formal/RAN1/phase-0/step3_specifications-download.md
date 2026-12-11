# Phase-0, Step-3: Download RAN1 Specifications (TS)

## Objective

3GPP FTP 에서 RAN1 소속 TS 의 Release 별 final 판을 내려받는다. 수집기의 기본 범위는 Rel-15 이상이며 상한은 없다. 아래 예시는 기존 수집 기록과 같은 Rel-15~19 범위를 `--max-release 19`로 지정한다. 판 선택 규칙과 공통 절차는 [`docs/tsg/build/phase-0/step_3_specs_download.md`](../../../../build/phase-0/step_3_specs_download.md) 에 있다.

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**FTP 경로**: `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`
- 전부 38-series (38.2xx)

## 수집 결과 기록

문서 갱신 당시 다운로드 메타 `data/corpus/tsg/RAN/formal/TS/RAN1/source/metadata/release_download_metadata.csv` 기준 8개 spec 의 판 36개를 받았고 모두 `Downloaded` 였다. 38.291 은 Rel-19 에서 새로 생긴 spec 이라 Rel-19 판 하나만 있다. 38.201 은 `.doc` 로 배포되어 5개 판을 `.docx` 로 바꿨다. 이후 실행 결과는 해당 실행의 메타데이터와 표지 대조 결과로 확인한다.

| TS | 비고 |
|----|------|
| 38.201 | NR Physical layer - General description |
| 38.202 | NR Services provided by the physical layer |
| 38.211 | Physical channels and modulation |
| 38.212 | Multiplexing and channel coding |
| 38.213 | Physical layer procedures for control |
| 38.214 | Physical layer procedures for data |
| 38.215 | Physical layer measurements |
| 38.291 | NR Ambient IoT Physical layer |

## 실행 방법

```bash
# 매핑의 RAN1 TS 전부
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN1 --doc-type TS --max-release 19

# FTP 목록만 보고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN1 --doc-type TS --max-release 19 --dry-run

# 특정 TS만
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN1 --doc-type TS --max-release 19 --specs 38.214

# .doc 로만 배포된 판을 derived 슬롯에 .docx 로 변환
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN1

# 표지의 Release · version 을 파일명과 대조
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN1
```

이미 받은 판은 건너뛰고 아무 파일도 지우지 않는다. 받거나 풀지 못한 spec 이 하나라도 있으면 exit 1 로 끝난다.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN1/source/
├── {spec}/
│   ├── Rel-15/   # 그 Release 의 final ZIP + 풀어 낸 문서
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

변환한 `.docx` 는 `data/corpus/tsg/RAN/formal/TS/RAN1/derived/{spec}/{Rel-N}/` 에, 표지 대조 결과는 `logs/tsg/RAN/formal/RAN1/phase-0/ts-cover/release_cover_verification.csv` 에 남는다.

## Related Documentation

- **Phase-0 Overview**: [`README.md`](README.md)
- **Step 2 (CRs)**: [`step2_change-requests-download.md`](step2_change-requests-download.md)
- **Step 4 (Extraction)**: [`step4_extraction.md`](step4_extraction.md)
