# RAN1 Phase-0: Data Collection & Preparation

## 목표

RAN1 자료를 3GPP 에서 내려받아 파싱할 수 있는 상태로 만든다.

- 원본 내려받기: 회의 자료, CR, TS, TR
- ZIP 압축 풀기
- 파싱 전에 불필요한 파일을 지우고, 오래된 형식(DOC 등)을 DOCX 로 바꾸기

## 자료 출처

- **회의 자료**: 3GPP FTP. Phase-0 에서는 TSGR1_84 ~ TSGR1_123 을 받았다(전자회의·bis 변형까지 63개 디렉토리). Phase-1 KG 에는 Meeting 노드 60개로 들어갔다.
- **CR**: 3GPP Portal 과 FTP (Rel-15 ~ Rel-19)
- **TS**: 3GPP FTP. 38.211~214·38.291 은 j30, 38.215 는 j20, 38.201·38.202 는 j00 판
- **TR**: 3GPP FTP. 26개 (38.7xx ~ 38.9xx)

---

## Step

아래 결과는 Phase-0 을 실행했을 때의 기록이다. 그 뒤 Phase-10 이 새 회의를 받으면서 디스크의 파일 수가 늘었다. Step-3 은 지금 방식(Release 별 final 판)으로 받은 수다. 추가 수집 당시의 수량은 [디스크 측정 기록](#지금-디스크-현황)에 있으며, 현행 입력은 다시 대조한다.

| Step | 내용 | 당시 결과 |
|------|------|----------|
| **[Step-1](./step1_meetings-download.md)** | 회의 자료 내려받기 | 회의 63개, 파일 121,284개 |
| **[Step-2](./step2_change-requests-download.md)** | CR 내려받기 | CR 1,845건, 파일 640개, 대상 대비 81.9% |
| **[Step-3](./step3_specifications-download.md)** | TS 내려받기 | TS 8개, Release 별 판 36개 |
| **[Step-4](./step4_extraction.md)** | ZIP 압축 풀기 | ZIP 119,743개 대상 → 파일 126,028개 |
| **[Step-5](./step5_data-cleanup.md)** | 파싱 전 정리 | 회의 60개에서 156 MB 를 지움 |
| **[Step-6](./step6_data-transformation.md)** | 형식 변환 (DOC → DOCX 등) | 모든 단계 수행과 정리까지 끝냄 |
| **[Step-7](./step7_tr-download.md)** | TR 내려받기와 준비 | TR 26개, 104 MB, DOCX 45개 |

---

## 당시 결과 상세

### 내려받기 (Step 1~3)

**회의 자료** (Step-1)
- 회의 디렉토리 63개 (TSGR1_84 ~ TSGR1_123, 전자회의·bis 변형 포함)
- 파일 121,284개
- aria2c 로 약 2시간

**CR** (Step-2)
- CR 1,845건 수집 (Rel-15 ~ Rel-19, release 5개)
- TSG TDoc ZIP 640개 내려받음. Tier-1 기준 대상 1,803건 중 1,476건(81.9%)을 확보했다.
- 대상 spec 8개 전부 (38.201~202, 38.211~215, 38.291)
- URL 추출 병렬화와 aria2c 로 약 6분

**TS** (Step-3)
- 8개 (Tier 1: 38.211~215, Tier 2: 38.201~202, Tier 4: 38.291)
- 9.2 MB
- 판: j30 (38.211~214, 38.291), j20 (38.215), j00 (38.201, 38.202)
- Python requests 로 약 2분

**TR** (Step-7)
- 26개 (38.7xx ~ 38.9xx)
- ZIP 104 MB, 변환 뒤 DOCX 45개
- FTP 에서 가장 최신 판을 골라 받음
- Python requests 사용

### 압축 풀기 (Step-4)

- 회의 수집 파일 121,284개 가운데 회의 ZIP 119,743개를 대상으로 했으며, CR ZIP 640개와 TS ZIP 8개는 당시 각 수집 단계의 별도 기록이다. TS 압축 해제는 현행 Step-3 다운로더가 담당한다.
- 회의 자료는 파일 126,028개, 42 GB 로 풀렸다.
- 당시 최종 요약은 ZIP 119,743개 대비 119,728개(99.9875%)로 기록했다. 원본 검증 보고서의 분류와 현재 해제 성공 기준은 [Step-4의 집계 대조](step4_extraction.md#overall-results)에서 구분한다.

| 자료 | 처리 |
|------|------|
| 회의 자료 | ZIP 119,743개 → 파일 126,028개 (42 GB) |
| CR | ZIP 640개 → 변환까지 마친 DOCX 약 3,258개 |
| TS | ZIP 8개 → 파일 8개 (9.2 MB) |

### 파싱 전 정리 (Step-5)

| 지운 것 | 크기 |
|--------|------|
| 시스템 메타데이터 (`__MACOSX`, `.DS_Store`) | 40 MB |
| 회의록 보관본 (Archive 폴더와 Draft 판) | 106 MB |
| 임시 파일 (`.tmp`, 빈 디렉토리) | 1 MB 미만 |
| **합계** | **156 MB** |

정리 결과 회의 60개에서 Archive 폴더와 중복 Draft 가 0개가 됐고, 60개 중 59개(98.3%)가 정해진 구조를 따랐다.

---

<a id="지금-디스크-현황"></a>

## 추가 수집 후 디스크 측정 기록

`data/corpus/tsg/RAN/formal/` 아래를 문서 갱신 당시 다시 센 값이다(`find -type f`, `du -sh`). 현재 실행의 입력 범위와 수량은 같은 명령으로 다시 확인한다.

| 자료 | 원본 (`source/`) | 가공본 (`derived/`) |
|------|-----------------|--------------------|
| 회의 자료 (`meetings/RAN1/`) | 회의 디렉토리 69개 (TSGR1_84 ~ TSGR1_127) + `meeting_list.txt`, 파일 126,463개, 34G | 회의 디렉토리 66개, 파일 155,930개, 50G |
| CR (`change-requests/RAN1/`) | 파일 3,057개, 457M | 파일 3,861개, 331M |
| TS (`TS/RAN1/`) | spec 디렉토리 15개(대상 8개 + 36.201·36.211~214·36.216·37.213) + `metadata/`, 파일 124개 | spec 디렉토리 8개, 파일 14개 |
| TR (`TR/RAN1/`) | 파일 112개 | TR 디렉토리 26개, 파일 88개 |

TS 원본의 spec 디렉토리에는 최신 판 ZIP 과 함께 `Rel-15` ~ `Rel-19` 하위 디렉토리가 있다. release 별 판은 `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py` 가 받는다.

회의 가공본(`meetings/RAN1/derived/`)의 파일 형식은 다음과 같다.

| 형식 | 개수 | 비율 | 파싱 |
|------|------|------|------|
| DOCX | 122,947 | 78.8% | 주 대상 |
| DOC | 23,371 | 15.0% | 주 대상 |
| PPTX / PPT | 4,204 / 871 | 3.3% | 선택 |
| XLSX | 2,920 | 1.9% | 선택 |
| ZIP | 716 | 0.5% | 건너뜀 |
| PDF | 284 | 0.2% | 보조 |
| 기타 (TXT · XLS · CSV · XLSM · DOCM 등) | 617 | 0.4% | 건너뜀 |

---

## 디렉토리 구조

```
data/corpus/tsg/RAN/formal/         # source / derived 는 WG 디렉토리 아래에 온다
├── meetings/RAN1/
│   ├── source/                # Step 1: 내려받은 원본
│   │   └── TSGR1_XXX/
│   │       ├── Docs/          (ZIP)
│   │       └── Report/        (ZIP)
│   └── derived/               # Step 4: 압축을 푼 결과 (Step 5 에서 정리)
│       └── TSGR1_XXX/
│           ├── Docs/
│           │   └── R1-XXXXXXX/
│           │       └── *.doc(x)
│           └── Report/
│               └── Final_Minutes_*/
├── change-requests/RAN1/
│   ├── source/                # Rel-XX/TSG/ (ZIP)
│   └── derived/
│       └── Rel-XX/TSG/
│           └── RP-XXXXXX/
│               └── 38.21X_CR*.doc(x)
├── TS/RAN1/
│   ├── source/                # 38.21X/ (최신 판 ZIP + Rel-XX/)
│   └── derived/
│       └── 38.21X/
│           └── 382XX-j30.docx  # 38.211~214·291 은 j30, 38.215 는 j20, 38.201·202 는 j00
└── TR/RAN1/                   # Step 7
    ├── source/                # 38.XXX/ (ZIP)
    └── derived/
        └── 38.XXX/
            └── 38XXX-*.docx
```

---

## 문서와 스크립트의 위치

Step 마다 아래 세 가지가 짝을 이룬다.

1. **Step 문서** (이 디렉토리의 `stepN_*.md`) — 내려받기·압축 풀기·정리 절차, 성능, 문제 해결을 담은 정본
2. **실행 스크립트** (`scripts/tsg/RAN/formal/RAN1/phase-0/` 아래 `meetings/` · `change-requests/` · `extract/` · `transform/` · `TR/`) — 여러 단계로 나뉜 작업은 파일 이름 앞에 01~06 번호를 붙였다
3. **작업 로그** (`logs/tsg/RAN/formal/RAN1/phase-0/`) — 지금은 `transform/` 과 `ts-cover/` 만 남아 있다

---

## 작업 흐름

### 내려받기 (Step 1~3)

```
1. 목록 만들기   → 2. 내려받기          → 3. 확인
   (FTP/Portal)     (aria2c/requests)      (체크섬)
```

### 압축 풀기 (Step 4)

```
1. ZIP 찾기 → 2. 풀기  → 3. 개수 확인 → 4. 메타데이터 정리
   (find)      (unzip)    (count)        (metadata)
```

### 정리 (Step 5)

```
1. 분석  → 2. 분류          → 3. 삭제   → 4. 확인
   (find)   (지워도 되는지)    (rm -rf)    (check)
```

---

## 필요한 도구

```bash
sudo apt install -y aria2 python3-requests python3-bs4
pip3 install requests beautifulsoup4
```

- **aria2c**: 많은 파일을 한꺼번에 내려받기 (Step 1~2)
- **Python requests**: 적은 파일 내려받기 (Step 3)
- **BeautifulSoup4**: 3GPP Portal 의 HTML 읽기 (Step 2)
- **Python zipfile**: ZIP 압축 풀기 (Step 4). 지원하지 않는 압축 방식은 7z로, RAR 서명 파일은 libarchive로 이어서 연다. 보조 도구의 설치·점검은 공통 bootstrap과 `doctor.py`를 따른다.

---

## 당시 소요 시간

| Step | 작업 | 처리량 | 시간 | 방법 | 성공률 |
|------|------|--------|------|------|--------|
| 1 | 회의 자료 내려받기 | 파일 121,284개 | 2시간 | aria2c | 100% |
| 2 | CR 내려받기 | 파일 640개 | 1~2시간 | Portal + aria2c | 100% |
| 3 | TS 내려받기 | 8개 | 1.5분 | requests | 100% |
| 4 | 압축 풀기 | 회의 ZIP 119,743개 | 2~3분 | unzip (스레드 8개) | 99.9875% |
| 5 | 정리 | 5,000개 이상 | 약 10분 | rm + find | 100% |
| 6 | 형식 변환 | DOCX 116,952개 + PPTX 4,174개 | 1~2시간 | LibreOffice (작업자 8개) | 약 99% |
| 7 | TR 내려받기·풀기·변환 | 26개 | 5분 미만 | requests + LibreOffice | 100% |

Step 1~7 을 합쳐 약 5~6시간 걸렸다.

---

## 참고 문서

### 프로젝트 문서
- **프로젝트 규칙**: [CLAUDE.md](../../../../../../CLAUDE.md)
- **docs 색인**: [README.md](../../../../../README.md)

### Phase-0 Step 문서
- [Step-1: 회의 자료 내려받기](./step1_meetings-download.md)
- [Step-2: CR 내려받기](./step2_change-requests-download.md)
- [Step-3: TS 내려받기](./step3_specifications-download.md)
- [Step-4: ZIP 압축 풀기](./step4_extraction.md)
- [Step-5: 파싱 전 정리](./step5_data-cleanup.md)
- [Step-6: 형식 변환](./step6_data-transformation.md)
- [Step-7: TR 내려받기와 준비](./step7_tr-download.md)

### 다른 Phase
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology Extension](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: TDoc VectorDB](../phase-6/README.md)
- [Phase-7: TS Section VectorDB](../phase-7/README.md)
- [Phase-8: CR VectorDB](../phase-8/README.md)
- [Phase-9: TR Section VectorDB](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)

## 여러 Step 에 걸친 문제

### aria2c 가 `#` 이 든 URL 을 못 받던 문제
- **증상**: URL 에 `#` 이 들어 있는 파일을 내려받지 못했다.
- **원인**: aria2c 가 `#` 을 HTTP fragment(주소의 `#` 뒷부분)로 읽어서, 파일 이름에 든 `%23` 을 처리하지 못했다.
- **해결 기록**: 당시 RAN1 URL 수집기에서 파일 이름의 `#` 을 퍼센트 인코딩했다. 현행 `collect_urls.py` 는 공통 `scripts/tsg/RAN/formal/common/phase-0/meeting_urls.py` 에 URL 수집·목록 검증을 위임한다.
- **교훈**: aria2c 에 넘기는 URL 의 `#` 은 반드시 퍼센트 인코딩한다.

### 다른 작업 공간으로 옮길 때 `#` 이 든 파일이 빠진 문제
- **증상**: `TDoc_List_Meeting_RAN1#100.xlsx` 처럼 이름에 `#` 이 든 파일이 옮겨지지 않았다.
- **원인**: 옮기는 도구가 `#` 을 특수문자로 처리해서 전송에 실패했다.
- **해결**: FTP 의 파일 이름 전체와 하나씩 대조해 빠진 파일을 찾고 다시 내려받았다.
- **교훈**: 옮긴 뒤에는 FTP 원본과 전부 대조한다. 이름에 `#` 이 든 파일을 특히 조심한다.

### 원본 폴더에 압축 푼 결과가 섞인 문제
- **증상**: `data/corpus/tsg/RAN/formal/meetings/RAN1/source/` 의 TSG 폴더에 압축을 푼 디렉토리 115개가 섞여 있었다.
- **원인**: 압축 풀기 스크립트가 원본 폴더에 바로 풀었다.
- **해결**: 섞인 디렉토리 115개를 지우고 원본 폴더에는 ZIP 만 남겼다.
- **교훈**: 원본 폴더(`source/`)에는 원본만 둔다. 압축은 반드시 `derived/` 에 푼다.

### Portal 이 막혔을 때 CRDB 로 확인하기
- **증상**: 3GPP Portal 이 IP 를 막아 CR 을 크롤링하지 못했다.
- **원인**: 3GPP Portal 의 접속 제한
- **해결**: FTP 의 `Information/Databases/Change_Request/CRDB_YYYYMMDD.zip` 으로 CR CSV 를 교차 확인할 수 있다.
- **교훈**: Portal 에만 기대지 않도록 CRDB ZIP 을 보조 출처로 쓴다.

---

### 외부 자료
- 3GPP FTP: `ftp://ftp.3gpp.org/` (HTTP 로는 `https://www.3gpp.org/ftp/`)
- 3GPP Portal CR 검색: `https://portal.3gpp.org/ChangeRequests.aspx`
