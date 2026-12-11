# Phase-0, Step-3: Download RAN4 Specifications (TS)

## Objective

3GPP FTP에서 RAN4 소속 TS의 Release별 판을 수집한다. 선택 범위의 각 Release에서 minor·patch가 가장 큰 판을 고른다. 기본 범위는 Rel-15 이상이며 상한은 없다. 아래 예시는 당시 범위인 Rel-15~19를 명시한다. 판 선택 규칙과 공통 절차는 [`docs/tsg/build/phase-0/step_3_specs_download.md`](../../../../build/phase-0/step_3_specs_download.md) 에 있다.

## Source

**WG-Spec 매핑**: `data/inventory/RAN/wg_spec_mapping.json` (3GPP 공식 DB 기준)

**FTP 경로**: `https://www.3gpp.org/ftp/Specs/archive/38_series/{spec_number}/`
- 전부 38-series (38.1xx)
- 서브파트 Spec 다수 포함 (38.101-1~5, 38.115-1/2, 38.141-1/2, 38.176-1/2)

## Download Status

당시 다운로드 메타 `data/corpus/tsg/RAN/formal/TS/RAN4/source/metadata/release_download_metadata.csv` 기준 28개 spec 의 판 106개를 받았고 모두 `Downloaded` 다. 전부 `.docx` 로 배포된다. 38.173 은 Rel-15 이후 동결된 판이 없어(초안만 있음) 받지 않는다. 38.101-1/3/4 · 38.133 처럼 큰 RF spec 은 zip 하나에 `_cover` · `_s00-05` · `_s06-XX` · `_sAnnexes` 같이 나뉜 `.docx` 여러 개가 들어 있어, 파서가 이 조각들을 차례로 읽는다.

| TS | 비고 |
|----|------|
| 38.101-1 | UE Tx (Part 1) |
| 38.101-2 | UE Tx (Part 2) |
| 38.101-3 | UE Tx (Part 3: Range 1 and Range 2 Interworking) |
| 38.101-4 | UE Tx (Part 4: Performance) |
| 38.101-5 | UE satellite access RF 및 성능 요구사항 (Part 5) |
| 38.104 | BS radio transmission and reception |
| 38.106 | NR repeater radio transmission and reception |
| 38.108 | NR Satellite Access Node radio transmission and reception |
| 38.113 | NR BS EMC |
| 38.114 | NR 리피터 전자파 적합성(EMC) |
| 38.115-1 | NR repeater conformance (Part 1) |
| 38.115-2 | NR repeater conformance (Part 2) |
| 38.124 | NR 모바일 단말·부속 장비 전자파 적합성(EMC) 요구사항 |
| 38.133 | NR RRM requirements |
| 38.141-1 | NR BS conformance testing (Part 1) |
| 38.141-2 | NR BS conformance testing (Part 2) |
| 38.151 | UE MIMO OTA 성능 요구사항 (FR1·FR2) |
| 38.161 | UE TRP/TRS 요구사항 |
| 38.171 | UE A-GNSS 지원 요구사항 |
| 38.173 | NR UE multi-connectivity conformance |
| 38.174 | IAB 무선 송수신 최소 요구사항 |
| 38.175 | IAB 전자파 적합성(EMC) |
| 38.176-1 | NR IAB radio (Part 1) |
| 38.176-2 | NR IAB radio (Part 2) |
| 38.181 | NR Satellite AN conformance |
| 38.191 | NR Ambient IoT radio |
| 38.194 | Ambient IoT BS·CW node 무선 송수신 최소 요구사항 |
| 38.195 | NR Ambient IoT BS conformance |
| 38.307 | NR Requirements on non-3GPP RAT |

## 실행 방법

```bash
# 매핑의 RAN4 TS 전부
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN4 --doc-type TS --max-release 19

# FTP 목록만 보고 받지는 않음
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN4 --doc-type TS --max-release 19 --dry-run

# 특정 TS만
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py --wg RAN4 --doc-type TS --max-release 19 --specs 38.101-1

# .doc 로만 배포된 판을 derived 슬롯에 .docx 로 변환
python3 scripts/tsg/RAN/formal/common/phase-0/transform_ts_doc_to_docx.py --wg RAN4

# 표지의 Release · version 을 파일명과 대조
python3 scripts/tsg/RAN/formal/common/phase-0/ts_cover_metadata.py --wg RAN4
```

기존 대상 ZIP은 사용 가능 여부를 확인한 뒤 재사용하며 원본을 보존한다. 수집·추출 오류나 기존 판과의 충돌은 exit 1로 알린다. `--dry-run`도 선정 범위와 다운로드 계획 기록을 저장한다.

## Output

```
data/corpus/tsg/RAN/formal/TS/RAN4/source/
├── {spec}/
│   ├── Rel-15/   # 그 Release 의 final ZIP + 풀어 낸 문서
│   ├── ...
│   └── Rel-19/
└── metadata/release_download_metadata.csv
```

변환한 `.docx` 는 `data/corpus/tsg/RAN/formal/TS/RAN4/derived/{spec}/{Rel-N}/` 에, 표지 대조 결과는 `logs/tsg/RAN/formal/RAN4/phase-0/ts-cover/release_cover_verification.csv` 에 남는다.

## Troubleshooting

### Issue: 서브파트 Spec 다운로드 실패
- **증상**: 예전 다운로더에서 38.101-2~5, 38.115-1/2 등 서브파트 TS의 ZIP 매칭 실패
- **원인**: `doc_id` 생성 시 하이픈(`-`)을 제거하지 않아 FTP의 ZIP 파일명과 불일치
- **해결**: `download_ts_releases.py`의 `fetch_zip_list()`가 공통 `update_tr.inspect_archive()`에 공식 archive 목록의 규격·Release·파일명 검증을 위임한다
- **교훈**: 서브파트 Spec(38.101-1 등)의 FTP ZIP 파일명은 하이픈 없이 연결됨. RAN4는 서브파트가 가장 많아 이 이슈의 영향이 큼

### Issue: 부모 Spec의 FTP 부재
- **증상**: 38.101, 38.141 등 부모 Spec 번호로 FTP 접근 시 404
- **원인**: FTP에는 서브파트(38.101-1~5)만 존재. 부모 Spec은 FTP에 없음
- **해결**: `wg_spec_mapping.json`에서 부모 Spec(38.101, 38.141) 제거, 서브파트만 유지
- **적용**: 규격별 공식 archive 목록과 WG 매핑을 대조해 실제 배포 단위를 정한다

### Issue: WG-Spec 귀속 기준
- **배경**: 38.307은 번호 범위만으로는 귀속 WG를 판별하기 어려움
- **해결**: 3GPP 공식 DB `Responsible Primary` 필드 기반 매핑 JSON 사용
- **현재**: `data/inventory/RAN/wg_spec_mapping.json`이 Single Source of Truth
