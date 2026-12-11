# Phase-0, Step-3: Download RAN5 Specifications (TS)

## Objective

3GPP FTP에서 RAN5 소속 TS의 Release별 판을 수집한다. 수집기는 선택 범위의 각 Release에서 minor·patch가 가장 큰 판을 고른다. 기본 범위는 Rel-15 이상이며, 아래 예시는 당시 수집 범위인 Rel-15~19를 명시한다. 판 선택 규칙과 공통 절차는 [`docs/tsg/build/phase-0/step_3_specs_download.md`](../../../../build/phase-0/step_3_specs_download.md)에 있다.

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**FTP 경로**: `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`
- 전부 38-series (38.5xx)
- 서브파트 Spec 다수 포함 (38.508-1/2, 38.521-1~5, 38.523-1~3)

## Download Status

당시 다운로드 메타 `data/corpus/tsg/RAN/formal/TS/RAN5/source/metadata/release_download_metadata.csv`에는 15개 spec의 판 66개가 모두 `Downloaded`로 기록됐다. conformance spec 일부가 `.doc`로 배포되어 10개를 `.docx`로 바꿨다. 이 절의 수량과 상태는 해당 실행 기록이다.

| TS | 비고 |
|----|------|
| 38.508-1 | UE conformance - Common test environments (Part 1) |
| 38.508-2 | UE conformance - Common test environments (Part 2) |
| 38.509 | Special conformance testing functions |
| 38.521-1 | UE conformance; Radio transmission and reception (Part 1) |
| 38.521-2 | UE conformance; Radio transmission and reception (Part 2) |
| 38.521-3 | UE conformance; Radio transmission and reception (Part 3) |
| 38.521-4 | UE conformance; Radio transmission and reception (Part 4) |
| 38.521-5 | UE conformance; Radio transmission and reception (Part 5) |
| 38.522 | UE RF/RRM 적합성 시험 항목 적용성 |
| 38.523-1 | UE conformance; Protocol (Part 1) |
| 38.523-2 | UE conformance; Protocol (Part 2) |
| 38.523-3 | UE conformance; Protocol (Part 3) |
| 38.533 | NR UE conformance; RRM |
| 38.551 | UE MIMO OTA 성능 적합성 (FR1·FR2) |
| 38.561 | UE FR1 TRP/TRS 요구사항·시험법 (NR SA·EN-DC) |

## 실행 방법

```bash
# 매핑의 RAN5 TS 전부, Rel-15~19
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN5 --doc-type TS --max-release 19

# FTP 목록만 보고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN5 --doc-type TS --max-release 19 --dry-run

# 특정 TS만
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN5 --doc-type TS --max-release 19 --specs 38.521-1

# .doc 로만 배포된 판을 derived 디렉토리에 .docx 로 변환
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN5

# 표지의 Release · version 을 파일명과 대조
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN5
```

기존 대상 ZIP은 사용 가능 여부를 확인한 뒤 건너뛰며 원본을 보존한다. ZIP과 해제된 문서의 존재·내용은 각각 확인한다. 수집·추출 오류나 기존 파일 충돌은 exit 1로 알린다. `--dry-run`은 선정 범위·다운로드 계획 기록을 저장한다.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN5/source/
├── {spec}/
│   ├── Rel-15/   # 그 Release에서 선택한 ZIP + 풀어 낸 문서
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

변환한 `.docx` 는 `data/corpus/tsg/RAN/formal/TS/RAN5/derived/{spec}/{Rel-N}/` 에, 표지 대조 결과는 `logs/tsg/RAN/formal/RAN5/phase-0/ts-cover/release_cover_verification.csv` 에 남는다.

## Troubleshooting

### Issue: 서브파트 Spec 다운로드 실패
- **증상**: 예전 다운로더에서 38.508-1/2, 38.521-1~5, 38.523-1~3 등 서브파트 TS의 ZIP 매칭 실패
- **원인**: `doc_id` 생성 시 하이픈(`-`)을 제거하지 않아 FTP의 ZIP 파일명과 불일치
- **현행 처리**: `download_ts_releases.py`의 `fetch_zip_list()`가 공통 `update_tr.inspect_archive()`에 공식 archive 목록의 규격·Release·파일명 검증을 위임한다
- **교훈**: 서브파트 Spec(38.508-1 등)의 FTP ZIP 파일명은 하이픈 없이 연결됨. RAN4와 동일한 이슈

### Issue: 부모 Spec의 FTP 부재
- **증상**: 38.508, 38.521, 38.523 등 부모 Spec 번호로 FTP 접근 시 404
- **당시 관측**: 해당 부모 번호에서 404를 확인했고, 하위 부분(38.508-1/2, 38.521-1~5, 38.523-1~3)을 수집 대상으로 삼았다
- **해결**: `wg_spec_mapping.json`에서 부모 Spec(38.508, 38.521, 38.523) 제거, 서브파트만 유지
- **적용**: 규격별 공식 archive 목록과 WG 매핑을 확인해 실제 배포 단위를 선택한다
