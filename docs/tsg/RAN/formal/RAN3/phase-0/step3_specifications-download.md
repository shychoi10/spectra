# Phase-0, Step-3: Download RAN3 Specifications (TS)

## Objective

3GPP FTP에서 RAN3 소속 TS의 Release별 판을 수집한다. 선택 범위의 각 Release에서 minor·patch가 가장 큰 판을 고른다. 기본 범위는 Rel-15 이상이며 상한은 없다. 아래 예시는 당시 범위인 Rel-15~19를 명시한다. 판 선택 규칙과 공통 절차는 [`docs/tsg/build/phase-0/step_3_specs_download.md`](../../../../build/phase-0/step_3_specs_download.md) 에 있다.

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**FTP 경로**: `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`
- 전부 38-series (37-series 없음, RAN2와 다름)

## Download Status

당시 다운로드 메타 `data/corpus/tsg/RAN/formal/TS/RAN3/source/metadata/release_download_metadata.csv` 기준 23개 spec 의 판 115개를 받았고 모두 `Downloaded` 다. 인터페이스 프로토콜 spec 다수가 `.doc` 로 배포되어 41개를 `.docx` 로 바꿨다. 38.475 는 Rel-15 이후 동결된 판이 없어(초안만 있음) 받지 않는다.

| TS | 비고 |
|----|------|
| 38.401 | NG-RAN Architecture description |
| 38.410 | NG-RAN; NG general aspects and principles |
| 38.411 | NG-RAN; NG layer 1 |
| 38.412 | NG-RAN; NG signalling transport |
| 38.413 | NG-RAN; NGAP |
| 38.414 | NG-RAN; NG data transport |
| 38.415 | NG-RAN; PDU session user plane protocol |
| 38.420 | NG-RAN; Xn general aspects and principles |
| 38.421 | NG-RAN; Xn layer 1 |
| 38.422 | NG-RAN; Xn signalling transport |
| 38.423 | NG-RAN; XnAP |
| 38.424 | NG-RAN; Xn data transport |
| 38.425 | NG-RAN; NR user plane protocol |
| 38.455 | NG-RAN; NRPPa |
| 38.460 | NG-RAN; E1 general aspects and principles |
| 38.461 | NG-RAN; E1 layer 1 |
| 38.462 | NG-RAN; E1 signalling transport |
| 38.463 | NG-RAN; E1AP |
| 38.470 | NG-RAN; F1 general aspects and principles |
| 38.471 | NG-RAN; F1 layer 1 |
| 38.472 | NG-RAN; F1 signalling transport |
| 38.473 | NG-RAN; F1AP |
| 38.474 | NG-RAN; F1 data transport |
| 38.475 | NG-RAN; F1 positioning protocol (F1 NRPPa) |

## 실행 방법

```bash
# 매핑의 RAN3 TS 전부
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN3 --doc-type TS --max-release 19

# FTP 목록만 보고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN3 --doc-type TS --max-release 19 --dry-run

# 특정 TS만
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN3 --doc-type TS --max-release 19 --specs 38.423

# .doc 로만 배포된 판을 derived 슬롯에 .docx 로 변환
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN3

# 표지의 Release · version 을 파일명과 대조
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN3
```

기존 대상 ZIP은 사용 가능 여부를 확인한 뒤 재사용하며 원본을 보존한다. 수집·추출 오류나 기존 판과의 충돌은 exit 1로 알린다. `--dry-run`도 선정 범위와 다운로드 계획 기록을 저장한다.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN3/source/
├── {spec}/
│   ├── Rel-15/   # 그 Release 의 final ZIP + 풀어 낸 문서
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

변환한 `.docx` 는 `data/corpus/tsg/RAN/formal/TS/RAN3/derived/{spec}/{Rel-N}/` 에, 표지 대조 결과는 `logs/tsg/RAN/formal/RAN3/phase-0/ts-cover/release_cover_verification.csv` 에 남는다.

## Troubleshooting

### Issue: WG-Spec 매핑 누락 (7개 Spec)
- **증상**: 초기 하드코딩 목록에 7개 Spec이 누락됨
- **누락 Spec**: 38.410, 38.411, 38.412, 38.413, 38.414, 38.415, 38.475
- **원인**: 수동 번호 범위 추정으로 목록 작성
- **해결**: 3GPP 공식 DB(`List_of_Specifications`)의 `Responsible Primary` 필드 기반 매핑 JSON 구축
- **현재**: `data/inventory/RAN/wg_spec_mapping.json`이 Single Source of Truth
- **교훈**: WG-Spec 귀속은 반드시 공식 DB 참조. 번호 범위 기반 추정 금지
