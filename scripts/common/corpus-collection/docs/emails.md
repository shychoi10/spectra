# 3GPP 메일링 리스트 수집 (WG universal)

## 개요

ETSI LISTSERV(https://list.etsi.org)에서 3GPP WG(RAN1~5, TSG_RAN plenary)의 이메일 아카이브를 수집한다.
NR(New Radio, 5G) 표준화 논의인 **Rel-15부터** 수집 대상으로 한다.

이 문서의 `src/`, `data/`, `logs/`와 셸 명령은 SPECTRA의 `scripts/common/corpus-collection/`을 기준으로 합니다. 명령은 이 디렉토리에서 실행합니다. 새 PC의 일반 설치·데이터 범위 선택은 [사내 설치 가이드](../../../../docs/common/process/internal_install_guide.md)를 따릅니다.

3GPP 표준화 과정에서 Working Group 엔지니어들이 메일링 리스트를 통해 기술적 논의, CR(Change Request) 리뷰, LS(Liaison Statement) 공유 등을 수행한다. 이 이메일 데이터는 표준 문서만으로는 파악할 수 없는 기술적 논의 맥락과 의사결정 과정을 담고 있다.

---

## 수집 대상

### 메일링 리스트

리스트 이름의 코드 SoT는 `src/scripts/emails/common.py`의 `WG_LIST_NAMES`. 패턴:

| 그룹 | List Name 패턴 | 대상 |
|------|----------------|------|
| RAN WG | `3GPP_TSG_RAN_WG{1..5}` | RAN1~RAN5 |
| Plenary | `3GPP_TSG_RAN` | TSG_RAN |

URL: `https://list.etsi.org/scripts/wa.exe?A0={LIST_NAME}`

### NR 논의 시작 시점 (수집 기준)

시작 아카이브 코드의 정본은 저장소 공용 `scripts/common/common/email_message_index.py`의 `NR_START_ARCHIVES`이며, `02_crawl_messages.py`가 이 값을 가져와 사용합니다.

- **plenary(TSG_RAN)**: `1603A` (2016-03) — NR Study Item 시작, 절대 규칙 1의 컷오프와 동일 기준으로 통일.
- **RAN1~5**: 아래 근거는 과거 아카이브 표본 조사 기록입니다. 현재 코드의 시작 설정과 구분해 참고합니다.

| WG   | 시작 아카이브 코드 | 시작 월      | 근거 |
|------|--------------------|--------------|------|
| RAN1 | `1604A`            | 2016년 4월   | RAN1#84bis에서 5G 채널 모델링 LS 최초 처리. 2016년 5월부터 전체의 99%가 NR 관련 |
| RAN2 | `1605A`            | 2016년 5월   | RAN2#93bis에서 NR TR 스켈레톤 구조 논의 시작. 이전에는 NR 이메일 0개 |
| RAN3 | `1606A`            | 2016년 6월   | RAN#72 NR 상태 보고서가 최초 NR 언급. TR 38.801 논의는 2016년 9월부터 |
| RAN4 | `1612A`            | 2016년 12월  | RAN4 NR AH 회의 공지 등장. 2017년 4월부터 NR 트래픽 1/3 이상 |
| RAN5 | `1709A`            | 2017년 9월   | RAN5#76 이후 5G/NR Work Item 첫 등장. NR 적합성 테스트 본격화는 2018년 3월 |

---

## 수집 파이프라인

### Step 1: 아카이브 목록 수집 (`01_crawl_archives.py`)

A0 페이지를 파싱하여 전체 아카이브 코드 목록을 수집한다.

- **입력**: ETSI LISTSERV A0 URL
- **출력**: `archives.jsonl` (WG와 수집 시점에 따라 목록 수가 달라짐)

```bash
python3 src/scripts/emails/01_crawl_archives.py --wg ALL
```

### Step 2: 메시지 인덱스 수집 (`02_crawl_messages.py`)

각 아카이브의 A1 페이지에서 메시지 ID, 제목, 발신자, 날짜를 파싱한다.
`NR_START_ARCHIVES` 설정으로 NR 시작 시점 이후만 필터링.

- **입력**: `archives.jsonl`
- **출력**: `message_index.jsonl`
- **설정**: 10 workers, 0.5초/요청

```bash
python3 src/scripts/emails/02_crawl_messages.py --wg ALL
```

### Step 3: 메시지 상세 + 본문 수집 (`03_crawl_message_detail.py`)

message_index.jsonl을 읽어 각 메시지의 A2(상세 페이지) → A3(본문) 순차 fetch.

- **입력**: `message_index.jsonl`
- **출력**: `messages/{archive_code}/{msg_id}.json`
- **설정**: Token Bucket rate limiter (6.7 req/s, burst 10), 15 workers
- **본문 추출**: LISTSERV A3 응답은 HTML 래퍼 → `<pre>` 태그에서 실제 텍스트 추출

본문 A3 응답은 HTML로 제공되므로 URL의 `E=base64`·`E=quoted-printable` 값만 보고 응답에 전송 디코딩을 다시 적용하지 않습니다. 현재 수집기의 `decode_body()`처럼 응답의 문자 인코딩을 적용하고 `<pre>`·`<body>`에서 본문을 추출하며, 깨짐이 있으면 원 응답과 추출 결과를 대조합니다.

- **본문 우선순위**: text/plain > iframe > text/html
- **Resume 지원**: 기존 파일의 상태를 읽어 처리 대상을 판정. 손상·알 수 없는 상태는 재수집하고, 수집 실패 상태 재시도는 `--retry-failed`로 요청

```bash
# 한 WG에서 메시지 1개로 연결 확인
python3 src/scripts/emails/03_crawl_message_detail.py --wg RAN1 --workers 1 --limit 1
```

### Step 3-1: 실패 재시도 (`retry_until_done.sh`)

RAN1~5의 실패 메시지를 WG별 순서대로 재시도합니다. 각 WG 안에서는 메시지 워커를 사용하며, 라운드 간 60초 대기·최대 30라운드입니다. 선택한 WG의 소량 확인에는 Step 3의 CLI를 직접 사용합니다.

```bash
bash src/scripts/emails/retry_until_done.sh
```

### Step 4: 검증 (`04_verify.py`)

아카이브 수, 인덱스 수, 파일 수를 비교 검증하고 연도별 커버리지 리포트 생성.

```bash
python3 src/scripts/emails/04_verify.py --wg ALL
```

### 전체 파이프라인 실행 (`run_pipeline.py`)

Step 1~4(목록·인덱스·상세·검증)를 순차 실행합니다. 첨부 다운로드와 정제·스레드 구축은 아래 06~09 도구로 수행합니다.

```bash
python3 src/scripts/emails/run_pipeline.py --wg RAN1 --start-archive 1604A
```

소량 확인은 같은 명령에 `--test --workers2 1 --workers3 1`을 붙입니다. Step 1은 아카이브 목록을 수집하고, Step 2는 아카이브 1개, Step 3은 메시지 1개로 제한합니다. 아카이브 1개의 메시지 목록 전체는 조회하므로, 메시지 본문 1개 제한과 구분합니다. 시간과 처리량은 선택한 입력·환경에서 측정합니다.

새 회차를 반영할 때는 `01_crawl_archives.py --wg RAN1 --force`로 목록을 갱신하고 `02b_refresh_message_index.py --wg RAN1 --recent 2`로 최근 아카이브의 기존 메시지 목록도 갱신합니다. 이어 03→06→07→08→09를 실행합니다. `--recent` 밖에 있는 새 아카이브도 갱신 대상에 포함합니다. 정기 실행은 [운영 가이드](cleanup-guide.md) §9를 참고합니다.

---

## 수집 결과

WG 전체 메시지·첨부의 **과거 관측 수치와 기준 시점은 [data-status-report.md — 현재 수집 범위 검증](cleanup-guide.md)가 단일 출처**입니다. 수집 완료 이력은 [changelog.md — 현재 수집·검증 절차](cleanup-guide.md)를 따르며, 아래 처리·검증 표도 당시 실행 기록입니다.

수집 과정에서 확립된 특이 케이스:

- **인덱스 중복**: message_index.jsonl에 동일 msg_id가 복수 등장할 수 있음 → 파일은 고유 msg_id 기준으로 저장
- **인용문 복원**: `RAN2 | b9ba76b1.2508A` — 당시 직접 수집에 실패해 답장 메시지(`377f00c1.2508A`)의 인용문에서 본문을 복원 (`fetch_status: recovered_from_quote`)

---

## 첨부 파일 다운로드 (07_download_attachments.py)

### 개요

메시지의 `parts` 필드에 기록된 A3 URL에서 비텍스트 첨부(이미지, 문서, ZIP 등)를 다운로드한다.
A3 URL은 이미지/바이너리를 raw로 직접 반환한다 (HTML 래퍼 아님).

### 수집 결과

당시 첨부 수집 수치와 기준 시점은 [data-status-report.md — 현재 수집 범위 검증](cleanup-guide.md)를 참조합니다.

### 에러 응답 검증

ETSI LISTSERV가 HTTP 200 OK를 반환하면서 내용이 에러 HTML인 경우가 있다. 다운로드 스크립트에서 응답 내용을 검증하여 에러 파일을 감지하고 재시도한다.

에러 유형:
- `Error during command authentication` — LISTSERV 내부 통신 오류
- `Error - invalid parameter` — URL 파라미터 파싱 실패
- `Error: No output produced` (errno: 2) — 스풀 파일 삭제됨

### 실패 파일 분석 (RAN2~5 합계 301건)

| 유형 | 건수 | 설명 |
|------|------|------|
| multipart 컨테이너 | 102 | MIME 컨테이너 타입으로 실제 파일 아님. 다운로드 불가능한 파트 |
| ATTxxxxx (자동생성) | 132 | LISTSERV가 인라인 파트를 분리하면서 생성한 파일. 스풀 삭제됨 |
| 서명 이미지 | 26 | 서버 측 스풀 삭제 |
| smime.p7s | 6 | 디지털 서명 파일. 서버 에러 |
| **기술 문서** | **33** | 아래 "미복구 기술 문서" 섹션 참조 |
| **위 분류의 합계** | **299** | 기록된 전체 301건과의 차이 2건은 분류·집계 기준 재확인 대상 |

301건은 당시 전체 집계, 299건은 위 유형별 합계다. 남은 2건의 유형은 원본 집계와 대조한 뒤 확정한다.

### 3GPP FTP에서 복구한 기술 문서 (7건)

ETSI에서 수집 불가한 첨부 중 확정 Tdoc 번호가 있는 파일을 3GPP FTP에서 검색하여 복구하였다.

| Tdoc | WG | 출처 |
|------|----|------|
| RP-230293 | RAN2, RAN3 | 3GPP FTP TSGR_99/Docs/ |
| R4-1711571 | RAN4 | 3GPP FTP TSGR4_84bis/Docs/ |
| R4-1714393 | RAN4 | 3GPP FTP TSGR4_85/Docs/ |
| R4-2220485 | RAN4 | 3GPP FTP TSGR4_105/Docs/ |
| RP-231718 | RAN4 | 3GPP FTP TSGR_101/Docs/ |
| TR 36.788 v1.0.0 | RAN4 | 3GPP Specs archive 36_series/ |

### 미복구 기술 문서 (26건)

ETSI LISTSERV 스풀 파일 삭제 + draft 번호(`R2-170xxxx` 등)로 인해 3GPP FTP 매핑 불가.
대부분 2017~2024년 이메일 토의 중간 draft.

**시도한 모든 복구 방법:**
1. ETSI A3 URL 직접/세션/URL변형 시도 → errno:2 (스풀 삭제)
2. A2 상세 페이지에서 A3 링크 재추출 → 동일 에러
3. 3GPP FTP Docs/Email_Discussions/Inbox 폴더 검색 → xxxx 번호 매핑 불가 또는 403
4. Wayback Machine 캐시 검색 → 캐시 없음
5. 이메일 스레드에서 최종 Tdoc 번호 추적 → 번호 미발견

위 방법으로는 당시 미복구 첨부를 복구하지 못했습니다. 추가로 확인할 수 있는 외부 경로는 다음과 같습니다.
- ETSI 관리자에게 LISTSERV 백업 복원 요청
- 3GPP MCC에 이메일 토의 첨부 아카이브 문의
- 해당 문서 작성 회사(Intel, Nokia 등)에 직접 요청

**참고:** 26건의 논의 맥락(어떤 의견, 어떤 합의)은 이메일 본문에 보존되어 있음. 첨부의 구체적 CR 텍스트/테이블만 누락.

---

## 인용문 제거 (06_strip_quotes.py)

### 개요

이메일 본문에서 인용문(답장 시 복사되는 이전 메시지)과 면책조항을 제거하여, 발신자가 실제로 작성한 원문만 추출한다. 온톨로지 변환 전처리 단계.

- 원본(`data_raw`)은 유지, 정제 결과를 `data_processed`에 저장
- 각 메시지 JSON에 `body_original` (정제된 원문) 필드 추가
- `body_plain` (원본 전문)도 함께 보존하여 대조 가능

### 인용 경계 감지 패턴

| 언어 | 패턴 | 비율 (RAN1 기준) |
|------|------|-----------------|
| 영문 | `From:` + `Sent:/Date:/To:` (5줄 갭 허용) | 89.2% |
| 영문 | `On ... wrote:` | 3.9% |
| 영문 | `--- Original Message ---` | 0.8% |
| 중국어 | `发件人:` / `原始邮件` | 0.8% |
| 프랑스어 | `De:` + `Envoyé/Objet` | 0.1% |
| 일본어 | `送信者:` / `差出人:` | 감지됨 |
| 독일어 | `Von:` + `Gesendet/Betreff` | 감지됨 |
| 한국어 | `보낸 사람:` | 감지됨 |
| 스페인어 | `De:` + `Enviado/Asunto` | [추가·재처리 기록 — 현재 수집·검증 절차](cleanup-guide.md) |
| 이탈리아어 | `Da:` + `Inviato/Oggetto` | 같은 추가·재처리 기록 참조 |
| `>` prefix | 3줄 이상 연속 | 0.3% |

### 정제 결과

| WG   | 처리 | 인용 제거 | 원본 크기 | 정제 후 | 감소율 | 오류 |
|------|------|----------|-----------|---------|--------|------|
| RAN1 | 173,973 | 159,384 (91.6%) | 3,950MB | 159MB | 96.0% | 0 |
| RAN2 | 93,768 | 79,447 (84.7%) | 935MB | 75MB | 92.0% | 0 |
| RAN3 | 42,273 | 35,067 (83.0%) | 345MB | 27MB | 92.3% | 0 |
| RAN4 | 112,134 | 95,893 (85.5%) | 893MB | 69MB | 92.3% | 0 |
| RAN5 | 9,150 | 4,353 (47.6%) | 32MB | 11MB | 66.7% | 0 |

### 검증 결과

| 검증 항목 | RAN1 | RAN2~5 |
|-----------|------|--------|
| 원문 0자 (원본에 원문 없는 정상 케이스) | 86건 (0.05%) | 72건 |
| 의사결정 키워드 손실 | **0건** | **0건** (12건 false alarm) |
| 인용 경계 오탐으로 인한 정보 손실 | **0건** (10,000 샘플) | **0건** (5,000 샘플/WG) |

### 설계 원칙

- **보수적 처리**: 인용 경계를 못 찾으면 전체 본문을 원문으로 유지 (redundancy > 정보 손실)
- **서명 미제거**: `Thanks` / `BR,` 뒤에 기술 내용이 이어지는 케이스(1.6%) 보호
- **면책조항 제거**: 회사 법적 문구만 제거 (`This email is confidential...` 등)

---

### 메시지 볼륨이 큰 이유

COVID-19 기간(2020~2022) 대면 회의가 이메일 회의로 전환되면서 메일 트래픽이 크게 증가했다. 아카이브 코드에 `_1` 접미사(예: `2108D_1`)가 붙은 것은 한 주에 아카이브가 분할될 만큼 메시지가 많았던 시기를 나타낸다.

---

## ETSI LISTSERV URL 구조

```
A0: 아카이브 목록 페이지
  https://list.etsi.org/scripts/wa.exe?A0=3GPP_TSG_RAN_WG1

A1: 특정 아카이브의 메시지 목록
  https://list.etsi.org/scripts/wa.exe?A1=ind{ARCHIVE_CODE}&L=3GPP_TSG_RAN_WG1

A2: 메시지 상세 페이지 (헤더 + 메타데이터)
  https://list.etsi.org/scripts/wa.exe?A2=3GPP_TSG_RAN_WG1;{MSG_ID}&S=

A3: 메시지 본문/첨부 파일 (MIME part)
  https://list.etsi.org/scripts/wa.exe?A3=...
```

### 아카이브 코드 형식

```
YYMM[A-E]
  YY  = 년도 2자리 (예: 16 = 2016)
  MM  = 월 2자리 (예: 04 = 4월)
  A-E = 주차 (A=1주, B=2주, ..., E=5주)

예: 1604A = 2016년 4월 1주차
    2603D = 2026년 3월 4주차
    2108D_1 = 2021년 8월 4주차 (분할 아카이브)
```

---

## 데이터 저장 구조

```
data/data_raw/emails/tsg_ran/
├── RAN1/
│   ├── archives.jsonl         # 전체 아카이브 목록
│   ├── message_index.jsonl    # 메시지 인덱스 (NR 시작 이후)
│   ├── messages/
│   │   └── {YYMM}{A-E}/       # 아카이브 코드별 디렉토리
│   │       └── {msg_id}.json  # 개별 메시지 상세 + 본문
│   └── attachments/
│       └── {YYMM}{A-E}/       # 아카이브 코드별 디렉토리
│           └── {msg_id}/      # 메시지별 디렉토리
│               └── {filename} # 첨부 파일 (이미지, 문서 등)
├── RAN2/ ~ RAN5/ (동일 구조)

data/data_processed/emails/tsg_ran/
├── RAN1/ ~ RAN5/
│   └── messages/
│       └── {YYMM}{A-E}/
│           └── {msg_id}.json  # 인용문 제거된 정제 메시지 (body_original 필드 추가)

logs/emails/tsg_ran/
└── RAN1/ ~ RAN5/
    ├── 03_details.log
    ├── retry.log
    └── failed_messages.jsonl
```

위 예시는 RAN WG 구조입니다. 본회의는 각 경로의 `tsg_ran/{RAN1..5}` 대신 `plenary/TSG_RAN`에 저장합니다.

### 메시지 JSON 스키마

아래 값은 필드 구조를 설명하기 위한 합성 예시입니다.

```json
{
  "wg": "RAN1",
  "archive_code": "1604A",
  "msg_id": "feed0001.1604A",
  "subject": "[Example meeting] Review of a technical liaison",
  "sender_raw": "John Doe <[log in to unmask]>",
  "date_str": "Mon, 4 Apr 2016 10:00:00 +0000",
  "to_raw": "[log in to unmask]",
  "cc_raw": null,
  "reply_to_raw": null,
  "content_type": "multipart/mixed",
  "parts": [
    {"mime_type": "text/plain", "size_kb": 5.0, "encoding": "base64", "url": "https://..."}
  ],
  "body_plain": "Dear all, ...",
  "body_type": "text/plain",
  "body_fetch_url": "https://...",
  "detail_url": "https://...",
  "crawled_at": "2026-03-28T14:00:00",
  "fetch_status": "ok"
}
```

**fetch_status 값**:
- `ok`: 상세 + 본문 모두 성공
- `detail_failed`: 상세 페이지(A2) fetch 실패
- `body_failed`: 상세는 성공했지만 본문(A3) fetch 실패
- `no_body_url`: 본문 URL이 없는 메시지 (첨부만 있는 경우)
- `recovered_from_quote`: 과거 수동 인용문 복원 기록의 상태. 현재 자동 수집기의 상태와 구분해 별도 보존 (아래 "인용문 복원" 참조)

---

## 스크립트 목록

| 파일 | 역할 |
|------|------|
| `common.py` | 공통 상수 (WG_LIST_NAMES, HEADERS, WORKSPACE_ROOT, BASE_URL) |
| `01_crawl_archives.py` | A0 페이지에서 아카이브 목록 수집 |
| `02_crawl_messages.py` | A1 페이지에서 메시지 인덱스 수집 (NR 필터링) |
| `02b_refresh_message_index.py` | 최신 아카이브와 새 아카이브의 메시지 목록 갱신 |
| `03_crawl_message_detail.py` | A2+A3 페이지에서 메시지 상세+본문 수집 (Token Bucket rate limit) |
| `04_verify.py` | 수집 결과 검증 |
| `run_pipeline.py` | 전체 파이프라인 오케스트레이션 |
| `06_strip_quotes.py` | 인용문/면책조항 제거 → 원문 추출 (다국어 인용 헤더 지원) |
| `07_download_attachments.py` | 첨부 파일 다운로드 (에러 응답 검증 포함) |
| `08_build_threads.py` | 정제 메시지의 제목·시간순 스레드 구성 |
| `09_link_thread_attachments.py` | 스레드별 첨부 파일 링크 구성 |
| `retry_until_done.sh` | 실패 메시지 반복 재시도 (최대 30라운드) |
| `retry_attachments.sh` | 실패 첨부 반복 재시도 |

---

## Rate Limiting 전략

### Token Bucket (설정과 과거 처리량 기록)

초기에 글로벌 락(global lock) 기반 rate limiting을 사용했으나, lock이 sleep 중에도 유지되어 15개 worker가 사실상 1개로 직렬화되는 문제 발견. Token Bucket 방식으로 교체해 여러 워커가 요청을 병렬 처리하도록 변경했습니다.

| 항목 | 변경 전 | 변경 후 |
|------|---------|---------|
| 방식 | Global Lock + sleep(0.3) | Token Bucket (6.7 req/s, burst=10) |
| 실제 처리량 | ~110 msg/min/WG | ~500 msg/min/WG |
| 병렬화 | 직렬 (lock 때문) | 15 workers 완전 병렬 |

### HTTP 에러 처리

- **429 Too Many Requests**: 60초 대기 후 재시도
- **503 Service Unavailable**: 30초 × attempt 대기 후 재시도 (최대 3회)
- **ConnectionError**: 지수 백오프 재시도 (2^attempt 초)

---

## 주의사항

- **TLS 인증서**: HTTPS 인증서 검증을 유지합니다. 회사 CA가 필요한 환경은 `REQUESTS_CA_BUNDLE` 또는 `CURL_CA_BUNDLE`에 신뢰할 PEM 파일을 지정합니다.
- **이메일 주소 마스킹**: ETSI LISTSERV 정책상 `sender_raw`에 `[log in to unmask]`로 저장됨 (로그인 없이 실제 주소 수집 불가)
- **Resume 지원**: 기존 파일의 상태를 확인해 처리 대상을 정합니다. 손상되거나 상태를 알 수 없는 파일은 재수집하며, 수집 실패 상태의 재시도는 `--retry-failed`로 요청합니다.
- **IP 차단 위험**: 과도한 요청 시 ETSI 서버가 일시적으로 IP 차단 (수분~수십분 후 자동 해제). 재시도 라운드 간 60초 대기로 완화
- **본문 직접 수집 실패**: 반복 실패 메시지는 수집 상태와 응답 현상을 확인하고, 아래 절에 따라 출처 메시지를 명시한 인용문 복원 결과로 별도 관리합니다.

---

## 인용문 복원 (Quote Recovery)

### 배경과 과거 수동 복원 기록

과거 특정 메시지의 상세 페이지(A2)에서 연결이 끊기는 현상을 여러 클라이언트로 확인했습니다. 아래는 답장 인용문에서 본문을 복원한 수작업 기록입니다. 자동 수집기와 별도의 근거·산출물로 관리하고 원래 실패 기록과 출처 메시지를 함께 보존합니다. 장애 원인은 응답 현상만으로 확정하지 않습니다.

### 복원 방법

메일링 리스트 특성상 답장(reply) 메시지에 원문이 인용되는 경우가 많다. 이를 이용하여:

1. **같은 스레드(subject)의 답장 메시지를 찾는다**
   - message_index.jsonl에서 동일 subject로 검색
   - 실패 메시지보다 이후 날짜의 답장 메시지 확인
2. **답장 본문에서 인용 헤더를 찾는다**
   - `From: {발신자}` / `Sent:` / `To:` / `Cc:` / `Subject:` 패턴
3. **인용문 영역을 추출한다**
   - 인용 헤더 직후 ~ 다음 인용 시작(또는 본문 끝) 사이가 원문
4. **실패 JSON의 별도 사본에 복원 결과를 기록한다**
   - `body_plain`: 추출한 본문
   - `body_type`: `recovered_from_quote`
   - `fetch_status`: `recovered_from_quote`
   - `recovered_from`: 출처 메시지의 msg_id (추적용)
   - 메타데이터(sender_raw, to_raw, cc_raw)도 인용 헤더에서 복원

### 실적용 사례

| 실패 메시지 | 복원 출처 | 내용 |
|-------------|-----------|------|
| `RAN2/b9ba76b1.2508A` (2025-08-05) | `377f00c1.2508A` (2025-08-06) | AI PHY positioning associated ID 기술 논의 (1,952자 복원) |

### 한계

- 답장이 없는 메시지는 복원 불가
- 첨부 파일(이미지 등)은 복원 불가 (텍스트 본문만)
- 인용 시 원문이 잘리거나 편집된 경우 불완전할 수 있음

### 향후 같은 케이스 발생 시 체크리스트

1. 반복 재시도(30라운드)로 해결되는지 먼저 확인
2. 같은 아카이브의 다른 메시지가 정상인지 확인해 오류의 영향 범위를 파악
3. message_index.jsonl에서 같은 subject의 답장 메시지 검색
4. 답장 본문에서 `From: {실패 메시지 발신자}` 인용문 추출
5. 원래 실패 JSON과 별도로 `fetch_status: recovered_from_quote`와 출처 메시지 ID를 기록하고 원본·복원본을 함께 보존
