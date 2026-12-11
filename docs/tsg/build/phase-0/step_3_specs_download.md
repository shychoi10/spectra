# Step 3: Specifications Download

3GPP 공식 archive에서 RAN WG(RAN1~5) 소속 TS를 Release별로 내려받는 단계다.
공통 수집기는 TR도 같은 Release별 배치로 받을 수 있다. WG별 spec 목록과 이전 수집 기록은
각 WG의 `docs/tsg/RAN/formal/RAN{N}/phase-0/step3_specifications-download.md`에 있다.

## 수집 대상

- **spec 목록**: `data/inventory/RAN/wg_spec_mapping.json`의 WG별 `TS` 또는 `TR` 목록. 기본은 매핑 전체이고, `--specs`로 그 안의 일부를 선택한다.
- **판**: 기본은 Rel-15 이상 Release마다 archive에 있는 가장 높은 (minor, patch) 판 하나. 이 도구에서는 이를 Release의 final로 부른다. archive가 갱신되면 이후 실행에서 고르는 판도 달라질 수 있다.
- **FTP 경로**: `https://www.3gpp.org/ftp/Specs/archive/{series}_series/{spec}/`. 시리즈는 spec 번호 앞자리로 정한다(37.324 → `37_series`).

## 판 선택 규칙

파일명 끝 세 글자(`38214-j30.zip` 의 `j30`)는 base-36 으로 읽은 `{major}{minor}{patch}` 다. `f`=15, `g`=16, `h`=17, `i`=18, `j`=19 이다.

1. FTP 목록의 zip 을 major 로 묶는다.
2. 묶음마다 (minor, patch) 가 가장 큰 판을 그 Release 의 final 로 고른다.
3. 기본은 major 15 이상을 고른다. `--min-release`·`--max-release`로 양 끝을 포함하는 구간을 지정하거나, `--releases`로 떨어진 Release를 직접 지정한다.

선택한 구간에 판이 없으면 `no_matching_release`를 기록한다. `--releases`로 직접 지정한 경우에는
각 선택 spec에 요청한 모든 Release가 있어야 하며, 빠진 Release를 기록하고 exit 1로 끝낸다.
공식 상위 목록에서 spec 자체가 없음을 확인한 경우도 명시한 Release 요청은 실패로 처리한다.

## 규격·Release를 골라 원문 수집하기

먼저 필요한 규격 두 개의 Rel-17~19 목록을 확인하는 예다. `--dry-run`도 공식 목록에 HTTP로
접근하고 검증 기록을 남기며, ZIP 다운로드·압축 해제·다운로드 CSV 쓰기는 수행하지 않는다.

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py \
  --wg RAN1 --doc-type TS --specs 38.211 38.214 \
  --min-release 17 --max-release 19 --dry-run
```

출력한 목록을 확인한 다음 같은 명령에서 `--dry-run`을 빼면 선택한 원문을 받는다.
떨어진 Release만 필요하면 다음처럼 지정한다.

```bash
python3 scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py \
  --wg RAN1 --doc-type TS --specs 38.211 --releases 17 19
```

| 옵션 | 의미 |
|---|---|
| `--doc-type TS` 또는 `TR` | 선택 WG 매핑의 해당 문서 유형을 사용한다. 기본값은 `TS`다. |
| `--specs 번호 ...` | 해당 WG·문서 유형 매핑에 있는 서로 다른 규격 번호를 선택한다. 생략하면 매핑 전체다. |
| `--min-release N` | 구간의 최소 major. 생략하면 15다. |
| `--max-release N` | 구간의 최대 major. 생략하면 상한이 없다. |
| `--releases N ...` | 명시한 major만 수집한다. `--min-release`·`--max-release`와 별도로 사용한다. |
| `--dry-run` | 공식 목록과 선택 결과를 확인하고 별도 실행 기록을 쓴다. |

Release 인자는 `Rel-17`이 아닌 정수 `17`이며, 현재 3글자 base-36 파일명으로 표현하는
major 1~35를 받는다. 이 파일명 형식의 범위는 CR Portal의 Release 코드 체계와 별개다.
잘못된 WG·규격·중복 조건·역전된 구간은 HTTP 접근 전에 거절한다.

이 옵션은 **독립 원문 수집기의 선택 조건**이다. RAN1~5의 선택 TS/TR 원문부터 KG·Vector DB까지
연결하려면 설치기의 `--build-mode bounded`를 사용한다. 각 WG를 `--scope`로 명시하고
`--document WG:종류:규격:Release`로 자료를 선택하면 여러 WG의 TS·TR과 규격별 Release를
함께 지정할 수 있다. WG·자료 종류·규격마다 Release 한 개를 고르며, 원문 변환·KG·VDB까지의
부분 실행은 해당 자료의 `--until` 단계를 따른다
([설치 안내 5.2절](../../../common/process/internal_install_guide.md#52-실제-업무용-구축-범위를-선택한다)).

전체 bootstrap은 `--build-mode full`로 고른 WG의 매핑 전체 입력을 수집·검증한다. 독립 수집기로
받은 일부 원문과 전체 구축의 입력 계약을 구분한다. 새 WG·자료 유형을 연결할 때는 입력 매핑,
파서·적재기와 CQ 범위를 함께 설계한다
([온톨로지 확장 가이드](../../../common/process/internal_ontology_guide.md)).

## 처리 순서

| 순서 | 스크립트 (`scripts/tsg/RAN/formal/common/phase-0/`) | 하는 일 |
|---|---|---|
| 1 | `download_ts_releases.py --wg RAN{N} --doc-type TS` | Release 별 final zip 을 받아 같은 자리에 푼다. 이미 받은 판은 건너뛰고 아무것도 지우지 않는다. 다만 이미 있는 zip 이 비었거나 zip 이 아니거나 `.doc` · `.docx` 본문이 없으면 `ExistsUnusable`, 같은 release 폴더에 다른 판의 final zip 이 이미 있으면 `OtherFinalPresent` 로 적고 받지 않은 채 실패로 센다. 실패 행은 이미 받은 파일을 설명하는 메타데이터 행을 덮어쓰지 않는다. 받거나 풀지 못한 spec 이 있으면 exit 1 |
| 2 | `transform_ts_doc_to_docx.py --wg RAN{N}` | `.doc` 로만 배포된 판을 LibreOffice 로 `.docx` 로 바꿔 `derived` 슬롯에 둔다. 변환에 실패한 판이 있으면 exit 1 |
| 3 | `ts_cover_metadata.py --wg RAN{N}` | 표지의 `(Release N)` 과 `3GPP TS … V x.y.z` 를 읽어 디렉토리의 Release 와 대조한다. 분할 배포된 spec 은 `_cover.docx` 를 읽는다 |

`.doc` 변환물은 3GPP 배포본이 아니므로 `source` 가 아니라 `derived` 에 쓴다. 뒤 단계 파서는 `ts_release_slots.release_docx()` 로 두 슬롯을 함께 읽고, 같은 이름이 두 곳에 있으면 `source` 를 쓴다.

부트스트랩 단계표(`scripts/common/bootstrap/stages.yaml`)의 `p0.ts.download` → `p0.ts.transform` → `p0.ts.cover_metadata` 가 이 순서다.

## 저장 구조

```
data/corpus/tsg/RAN/formal/TS/{WG}/
├── source/
│   ├── {spec}/
│   │   ├── Rel-15/   # final zip + 풀어 낸 .docx 또는 .doc
│   │   ├── ...
│   │   └── Rel-19/
│   └── metadata/release_download_metadata.csv
└── derived/
    └── {spec}/{Rel-N}/   # .doc 를 바꾼 .docx
```

- 다운로드 메타 컬럼: `spec, release, version, version_code, filename, status, size_kb, timestamp`. (spec, release) 를 키로 기존 행과 합쳐 쓴다.
- 표지 대조 결과: `logs/tsg/RAN/formal/{WG}/phase-0/ts-cover/release_cover_verification.csv`. 상태는 `MATCH` · `MISMATCH_RELEASE` · `MISMATCH_VERSION_MAJOR` · `NO_COVER` · `NO_FILE` · `DEFERRED_DOC` 중 하나다.

## 실행 결과와 기록

수집 건수는 각 PC에서 선택한 매핑·Release와 공식 archive의 상태에 따라 정해진다.
콘솔의 다운로드·기존 파일·공식 archive 부재·실패 건수와 다음 파일을 확인한다.

- 기본 전체 LIVE 실행: `logs/common/bootstrap/inputs/spec-archive-{TS|TR}-{WG}.json`
- 규격·Release를 줄인 실행과 모든 dry-run: 같은 디렉터리의 `spec-archive-{TS|TR}-{WG}-selection-{SHA256}.json`
- HTTP 근거: `logs/common/bootstrap/inputs/tr-http/`의 archive HTML과 요청 기록
- 받은 판의 메타데이터: 앞 절의 `release_download_metadata.csv`

선택 기록의 SHA256은 정렬한 규격 번호·Release 조건·dry-run 여부로 계산한다.
동일 조건은 같은 경로를 사용하며, 부분 실행과 dry-run은 기존 전체 실행 기록을 보존한다.
실제 경로는 콘솔과 JSON의 `receipt_path`에 표시한다. CSV는 기존 (spec, release) 행과
병합하고, 쓰기가 끝난 파일을 원자적으로 교체한다.

JSON의 `complete`는 해당 실행의 수집 조건이 완료되었다는 뜻이다. 온톨로지·Vector DB의
완료 여부는 이후 파싱·적재·CQ 단계 결과로 확인한다. 표지의 실제 spec·판·Release 대조는
`release_cover_verification.csv`에서 해당 실행의 결과를 확인한다.

### TR의 Release별 배치와 최신판 배치

`download_ts_releases.py --doc-type TR`은 `TR/{WG}/source/{spec}/Rel-N/`에 판을 보존한다.
전체 bootstrap은 별도로 `update_tr.py --wg {WG}`를 실행해 최신 flat 판을
`TR/{WG}/source/{spec}/`에 두며, TR 입력 승격은 이 최신판의 전체 매핑 기록을 검증한다.

`update_tr.py --specs 번호 ...`와 `--dry-run`도 사용할 수 있다. 기본 전체 LIVE 기록은
`tr-download-{WG}.json`, 부분 실행·dry-run 기록은 `tr-download-{WG}-selection-{SHA256}.json`이다.
실제 경로를 콘솔과 `receipt_path`에서 확인한다. 부분 수집 기록은 전체 TR 입력 승격을
대신하지 않으며, 기존 전체 수집 기록의 바이트를 보존한다.

## 주요 이슈

### 서브파트 spec 의 파일명
- **증상**: 38.101-1 처럼 하이픈이 붙은 spec 의 zip 을 찾지 못했다.
- **원인**: FTP 파일명(`38101-1-j31.zip`)과 spec 번호를 비교할 때 하이픈 처리가 한쪽에만 적용됐다.
- **현행**: 공통 archive 검사기 `update_tr.inspect_archive()`가 spec 번호와 FTP 파일명 양쪽에서 `.`과 `-`를 빼고 비교한다. `fetch_zip_list()`는 그 검증 결과를 사용하며, 버전 코드는 파일명의 마지막 `-` 뒤에서 읽는다.

### 부모 번호가 FTP 에 없는 spec
- 매핑에는 필요한 서브파트의 정확한 번호를 둔다. 공통 검사기는 HTTP 200으로 받은 공식 상위 목록에서 정확한 `{spec}/`을 먼저 고르고, 부모 번호만 지정했으며 목록에 `{spec}-1/`이 실제로 있으면 기존 호환 경로로 사용한다. 다른 part만 있으면 정확한 매핑을 확인하도록 실패한다. 접근 시 403/404가 나오면 현재 부재로 추정하지 않고 오류를 보고하며, 공식 상위 목록을 근거로 확인한 부재만 `absent_verified`로 기록한다.

## 다음 단계

Phase-3 TS 파서(`scripts/tsg/RAN/formal/RAN{N}/phase-3/ts-parser/parse_ts_docx.py`)가 `ts_release_slots.release_scope()` 로 본문 `.docx` 가 있는 (spec, Release) 를 골라 읽는다.

## 참고 자료

- 3GPP Specifications: https://www.3gpp.org/specifications-technologies/specifications-by-series
- 3GPP FTP: https://www.3gpp.org/ftp/Specs/
