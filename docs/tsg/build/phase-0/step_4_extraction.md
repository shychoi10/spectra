# Step 4: Data Extraction (압축 풀기)

내려받은 회의 문서 · CR 묶음의 ZIP 을 풀어 문서 파일로 만드는 단계다. 원본은 `source` 슬롯에 그대로 두고, 풀어 낸 것은 `derived` 슬롯에 둔다.

TS · TR 은 이 단계에서 풀지 않는다. TS 는 Step 3 다운로더(`download_ts_releases.py`)가, TR 은 `update_tr.py` 가 받은 자리(`source`)에 바로 푼다.

## 처리 순서

부트스트랩 단계표(`scripts/common/bootstrap/stages.yaml`)의 차례다. 묶어서 돌리는 실행기는 따로 두지 않는다 — 단계를 고르고 돌리는 일은 `scripts/common/bootstrap/run_bootstrap.py` 가 한다.

| 단계 | 스크립트 | 대상 WG |
|---|---|---|
| `p0.extract.meetings` | `scripts/tsg/RAN/formal/RAN{N}/phase-0/extract/extract_meetings.py` | RAN1~5 |
| `p0.extract.crs` | `scripts/tsg/RAN/formal/RAN{N}/phase-0/extract/extract_crs.py` | RAN2~5 |
| `p0.extract.crs_ran1` | `scripts/tsg/RAN/formal/RAN1/phase-0/change-requests/06_extract_change_requests.py` | RAN1 |
| `p0.extract.mislabeled` | `scripts/common/data-integrity/recover_mislabeled_archives.py --apply` | 공통 |

WG 하나만 손으로 돌릴 때:

```bash
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_meetings.py
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_meetings.py --meeting TSGR2_100   # 한 회의만
python3 scripts/tsg/RAN/formal/RAN2/phase-0/extract/extract_crs.py
```

두 추출기 모두 이미 풀린(비어 있지 않은) 목적지는 다시 풀지 않고 건너뛴다. 건너뛴 자리에서도 안쪽 zip 은 다시 확인한다.

## 저장 구조

```
data/corpus/tsg/RAN/formal/{type}/{WG}/     # 슬롯은 WG 뒤에 온다
├── source/                            # 원본 ZIP
└── derived/                           # 풀어 낸 문서 (안쪽 zip 은 제 이름 폴더에 풀고 남김)

예시 (RAN2)
  change-requests/RAN2/source/Rel-15/TSG/RP-*.zip
    → change-requests/RAN2/derived/Rel-15/TSG/RP-180440/*.docx
  meetings/RAN2/source/TSGR2_100/{Docs,Report}/**/*.zip
    → meetings/RAN2/derived/TSGR2_100/Docs/R2-1712100/R2-1712100.docx
```

<a id="archive-extraction-contract"></a>

## 추출기 동작

### 회의 (`extract_meetings.py`)
- 대상: 회의 폴더의 `Docs/*.zip`, 그리고 `Report/` 아래 파일 전부(하위 폴더 포함, `Archive/` 제외). `Archive/` 는 같은 회의의 옛 판본 묶음이다.
- `Report/` 의 zip 이 아닌 파일은 `derived` 의 같은 상대 자리로 복사한다.
- 바깥 zip 은 `derived` 의 같은 상대 자리에 제 이름 폴더로 풀고, 안쪽 zip 은 최대 10단계까지 이어서 푼다.
- 원본 폴더가 없거나 고른 회의에 zip도 회의록 파일도 없으면 exit 1이다. 보고서 복사 오류·웹 응답으로 판정한 다운로드 실패·중첩 추출 실패도 exit 1로 끝난다. 일반 `bad_zip`은 실패 목록에 남기며, 최상위 `error`의 종료 처리는 WG별 구현을 따른다(RAN1은 exit 1, RAN2~5는 해당 상태만으로 종료 코드를 올리지 않는다). 종료 코드와 실패 TSV를 함께 확인하고, 재시도 후에도 추출하지 못한 입력은 원본 바이트와 도구 오류로 분류한다.

### CR (`extract_crs.py`)
- 대상: `source/Rel-*/TSG/` 의 zip 전부. CR 목록(`metadata/cr_list.csv`)으로 거르지 않는다 — 목록에는 수집 시점 이후의 묶음과 총회에 바로 올라온 CR 이 포함되지 않는다.
- 바깥 zip 은 `Rel-XX/TSG/RP-XXXXXX/` 폴더에 풀고, 안쪽 zip 은 회의 추출기와 같은 배치로 푼다.
- 바깥 zip 이나 안쪽 zip 이 하나라도 실패하면 exit 1. `--dest` 로 빈 폴더에 같은 배치로 다시 만들어 견줄 수 있다.

### 공통
- `zipfile` 이 열지 못하면(Deflate64 · 두 판이 이어 붙은 zip 등) `7z` 로 다시 열고, 그래도 안 되면 RAR 은 libarchive(`scripts/common/common/rar_archive.py`)로 연다. 이 환경의 p7zip 에는 RAR 해제 코덱이 없다.
- 열지 못한 zip 의 목적지는 부분 산출물째 지운다. 남겨 두면 다음 실행이 처리된 자리로 보고 건너뛴다.
- 풀고 나면 macOS 리소스 포크(`__MACOSX/` · `._*`)와 워드 소유자 파일(`~$*`)을 지운다. 어휘는 `scripts/common/common/os_residue.py` 에 있다.
- 병렬 처리: `ThreadPoolExecutor`, 기본 8 workers(`--workers` 로 바꾼다).
- 비어 있지 않은 목적지를 재사용해도 내부 ZIP은 다시 확인한다. 리소스 포크는 ZIP 확장자여도 열지 않고, 목적지 경로에 파일이 있으면 실패로 센다. 이 재사용 분기는 원본 ZIP의 모든 항목과 기존 산출물을 대조하는 검사는 아니므로, 전체 항목의 대응은 별도로 확인한다.
- Phase-10의 `02_extract_meeting.py`도 같은 중첩 ZIP 배치 규칙을 쓴다. 관련 회귀 검사는 `scripts/tsg/RAN/formal/common/phase-0/test_inner_zip_extraction.py`에 있다.
- `check_unextracted_inputs.py`는 ZIP 목록이 열려도 항목을 끝까지 읽어 CRC를 확인한다. 실패하면 `7z`로 다시 시험하고 두 경로가 모두 실패한 ZIP을 '깨짐'으로 분류한다. RAR는 libarchive로도 확인한다.

> 주의: 안쪽 zip 을 바깥 폴더에 디렉토리 구조를 유지하지 않고 추출하면 변환 단계가 담겨 온 `.docx` 를 옆 `.doc` 의 변환본으로 덮고, 같은 이름 항목을 담은 두 안쪽 zip 이 한 자리에서 서로 덮는다. 그래서 안쪽 zip 은 회의 · CR 추출기가 직접 제 이름 폴더에 푼다. derived 전체를 돌며 안쪽 zip 을 제자리에 다시 푸는 별도 단계를 두지 않는다 — 두면 같은 내용이 두 자리에 놓인다.

안쪽 zip 은 지우지 않으므로 `derived` 에 `.zip` 이 남아 있는 것은 정상이다. 남은 zip 의 수는 추출 누락의 지표가 아니다. 누락은 `scripts/common/data-integrity/check_unextracted_inputs.py` 가 센다.

TS·TR은 바깥 ZIP을 푼다. 안쪽 첨부 ZIP(시험 허용치 묶음·TTCN-3 묶음·절별 첨부)은
기본 후속 파서의 입력과 구분한다. 해당 첨부 내용이 필요한 업무에서는 원본 첨부를 확인하고
그 형식에 맞는 추출·조회 경로를 연결한다.

## 실패한 zip 다시 풀기

추출기 안에서 끝난다. 로그의 실패 줄(`Bad ZIP file`)은 `zipfile` · `7z` · libarchive 가 모두 열지 못하고 부분 산출물까지 지운 뒤에 남으므로, 그 로그를 다시 읽어 같은 `7z` 명령을 한 번 더 돌리는 별도 단계는 두지 않는다. 실패한 목적지는 지워져 있어 추출기를 다시 돌리면 그 zip 만 다시 연다.

첫 전체 추출 때는 `7z` 재시도가 별도 단계였고, Deflate64 17개를 모두, 인코딩 문제 72개 가운데 14개를 복구했다. 지금은 추출기가 같은 재시도를 한다. 이 절차에는 재다운로드 단계를 두지 않는다. 기존 공식 FTP 재조회에서 0-byte ZIP 60건은 모두 빈 본문을 반환했다. 그 조사 범위와 Wayback 5건 표본 조회 결과는 [zero_byte_archive_losses.md](./zero_byte_archive_losses.md)에 있다.

## 확장자와 실제 형식이 다른 아카이브 복구

**발견**: `.zip` 으로 이름 붙었지만 실제 형식이 다른 파일이 있다. 기고자가 RAR·7z 로 압축해 올리면서 확장자만 `.zip` 으로 적은 경우다.

```bash
file data/corpus/tsg/RAN/formal/meetings/RAN4/source/TSGR4_94_e/Docs/R4-2001461.zip
# 출력: RAR archive data, v4, os: Win32
```

**규모**(코퍼스 전수 실측 — source 슬롯 `.zip` 1,289,473건 기준, `7z` 로 판정):

| 판정 | 건수 | 뜻 |
|---|---|---|
| 복구 가능 | 33 | `zipfile` 은 못 열지만 `7z` 가 **실제로 푼다** |
| 코덱 미지원 | 46 | 형식은 읽히는데 그 압축 방식을 p7zip 이 지원하지 않는다 |
| `dead` 분류 | 180 | 0바이트 84 · 현 환경의 `7z` 목록 조회 실패 96 |

`dead`는 조사 스크립트의 분류 이름이다. 0바이트 입력과 현 환경에서 `7z l`이 실패한 입력을 포함하며, 모든 도구에서의 복구 불가능성을 뜻하지 않는다. 기존 조사에는 잘린 ZIP·DRM 포장·HTTP 오류페이지가 `.zip` 이름으로 저장된 사례가 기록돼 있다.

"코덱 미지원"은 목록 조회가 성공하고 p7zip의 테스트 해제가 `Unsupported Method`로 실패한 분류다. 도구별 지원 차이를 추적하기 위해 `dead`와 별도로 센다. 회의 · CR 추출기는 `7z` 가 실패한 RAR 를 libarchive 로 한 번 더 연다(`rar_archive.py` 머리말: RAN 회의 · CR 입력의 RAR 57개를 모두 읽는다). 위 표의 판정은 `7z` 만으로 낸 것이다.

**왜 놓쳤는가**: 추출기는 `zipfile.is_zipfile()` 이 False 면 `failed += 1` 한 줄만 세고 지나갔다. 그 한 줄에 위 원인이 모두 합쳐지므로, **도구 재시도로 복구 가능한 입력과 추가 확인이 필요한 입력이 로그에서 구분되지 않았다.** 재시도 대상을 고르려면 이 분류가 필요하다.

**판정은 목록이 아니라 해제로 내린다**: 처음 센 "복구 가능 79" 는 `7z l` 이 목록을 뽑아내는지로 판정한 수였다. 그런데 p7zip 은 RAR 헤더를 읽어 파일 이름과 크기까지 보여 주면서도 그 압축 방식을 지원하지 않아 `Unsupported Method` 로 해제에 실패한다. 목록이 나오는 것과 내용이 풀리는 것은 다른 일이다. `7z t`(테스트 해제 — 실제로 풀되 쓰지 않는다)로 다시 재니 79 는 33 + 46 으로 갈렸다. 매직바이트도 같은 함정이다 — 잘린 RAR 도 RAR 매직을 그대로 가지므로, 매직은 "어떤 형식으로 표시되는가"만 말하고 "읽히는가"는 말하지 않는다. **판정은 도구가 실제로 성공했을 때만 내린다.**

**복구 도구**: `7z`. `unrar` 는 이 환경에 설치돼 있지 않다.

**복구 스크립트**: `scripts/common/data-integrity/recover_mislabeled_archives.py`
- 목록을 손으로 관리하지 않는다 — 코퍼스를 훑어 **실제로 열리는가**로 판정한다
- 코퍼스에 놓인 전 TSG 를 본다 (`meetings/` 뿐 아니라 `change-requests/` 도)
- `source/` 는 읽기만 하고 산출물은 `derived/` 로만 간다
- `--apply` 없이는 조사만 한다

**게이트**: `scripts/common/data-integrity/check_archive_format_mismatch.py`
- 불변식 (1) 실제로 풀리는데 `derived/` 에 없는 아카이브 = 0
- 불변식 (2) `dead`·코덱 미지원 수는 baseline에 묶인다(늘어도 줄어도 exit 1)
- 판정 로직은 복구 스크립트에서 그대로 가져다 쓴다 — 검사와 수리가 갈라지지 않게

## 로그 파일

```
logs/tsg/RAN/formal/RAN{N}/phase-0/extract/
├── meetings/extraction_YYYYMMDD_HHMMSS.log
└── change-requests/extraction_YYYYMMDD_HHMMSS.log      # RAN2~5
```

RAN1 의 CR 추출 로그 자리는 RAN1 문서(`docs/tsg/RAN/formal/RAN1/phase-0/step4_extraction.md`)에 있다.

## 알려진 이슈

### 1. Deflate64 압축
`zipfile` 이 Deflate64(압축 방식 9)를 지원하지 않는다. 추출기가 `7z` 로 다시 열어 푼다.

### 2. 인코딩 불일치
ZIP 헤더와 디렉토리의 이름 인코딩이 다르다(UTF-8 · Latin-1). 플래그 없이 UTF-8 로 담긴 이름은 `scripts/common/common/zip_names.py` 가 되찾아 푼다. 첫 전체 추출에서 `7z` 재시도로 72개 가운데 14개가 복구됐다.

이미 추출한 폴더는 재사용하므로 이름 해석 규칙을 바꿔도 기존의 깨진 파일명이 자동으로 바뀌지는 않는다.
규칙을 변경할 때는 바깥·안쪽 ZIP에서 이전 규칙과 새 규칙이 다르게 읽는 항목을 찾고,
기존 파일의 바이트가 원본 항목과 같은지 대조한 뒤 원래 이름으로 옮긴다.
UTF-8 비트와 `0x7075`·`0xE57A` 확장 필드가 모두 없는 비-UTF-8 이름은 코드 페이지를 추정하지 않고 CP437로 읽는다.

### 3. 원본이 손상된 ZIP
0바이트이거나 끝이 잘린 입력을 원본 상태별로 기록한다. 기존 공식 FTP 재조회에서는 0-byte ZIP 60건 모두 빈 본문을 반환했다([조사 범위와 처리 방법](./zero_byte_archive_losses.md)).

### 4. __MACOSX 메타데이터
macOS 가 zip 에 끼워 넣는 리소스 포크다. 문서가 아니면서 문서 확장자를 달고 있어, 추출기가 풀고 나서 지운다. 코퍼스 형태를 세는 검사(`scripts/common/validation/prescan_corpus_shape.py`)는 형식 집합에 넣지 않고 따로 센다.

## 관련 문서
- [Step 1: Meetings Download](step_1_meetings.md)
- [Step 2: Change Requests Download](step_2_change_requests.md)
- [Step 3: Specifications Download](step_3_specs_download.md)
- [zero_byte_archive_losses.md](zero_byte_archive_losses.md)
