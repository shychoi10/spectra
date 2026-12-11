# Step 1: Meeting Documents Collection

RAN1~5 회의의 `Docs/`(TDoc)와 `Report/`(회의록)를 3GPP FTP 에서 받는 단계다. 이 문서는 다섯 WG 에 공통인 절차만 적는다. WG 별 회의 범위 · 폴더 이름 규칙 · 문제 해결 기록은 각 WG 문서에 있다.

처음 설치할 때는 [고정 대표 입력의 소량 검증](../../../common/process/internal_install_guide.md#51-대표-자료로-소량-구축을-검증한다)을 먼저 수행한다.
업무용 선택 회의는 설치 안내의 [TDoc 본문](../../../common/process/internal_install_guide.md#bounded-tdocs) 또는
[최종 회의록의 결정](../../../common/process/internal_install_guide.md#bounded-reports)을 골라
미리보기·준비·구축까지 같은 범위로 진행한다. 완료한 제한 TDoc 환경의 회의 추가는
[전용 추가 절차](../../../common/process/internal_update_guide.md#14-회의tdoc-선택-구축에-다음-회의를-추가하기)를,
전체 업무 구축본의 회의 갱신은 [Phase-10 운영 절차](../../../common/process/internal_update_guide.md#2-회의-자료-갱신)를 따른다.

- [RAN1](../../RAN/formal/RAN1/phase-0/step1_meetings-download.md) · [RAN2](../../RAN/formal/RAN2/phase-0/step1_meetings-download.md) · [RAN3](../../RAN/formal/RAN3/phase-0/step1_meetings-download.md) · [RAN4](../../RAN/formal/RAN4/phase-0/step1_meetings-download.md) · [RAN5](../../RAN/formal/RAN5/phase-0/step1_meetings-download.md)

| WG | FTP 경로 |
|----|----------|
| RAN1 | `https://www.3gpp.org/ftp/tsg_ran/WG1_RL1/` |
| RAN2 | `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/` |
| RAN3 | `https://www.3gpp.org/ftp/tsg_ran/WG3_Iu/` |
| RAN4 | `https://www.3gpp.org/ftp/tsg_ran/WG4_Radio/` |
| RAN5 | `https://www.3gpp.org/ftp/tsg_ran/WG5_Test_ex-T1/` |

FTP 경로는 `scripts/common/common/axis.py` 의 `ftp_url()` 이 WG 이름에서 만든다.

## 흐름

| 순서 | 스크립트 · 명령 | 하는 일 | 실패하면 |
|------|---------------|--------|---------|
| 1 | `scripts/tsg/RAN/formal/{WG}/phase-0/meetings/collect_urls.py` | 회의마다 `Docs/` · `Report/` 를 하위 폴더까지 훑어 aria2c 입력 파일을 쓴다 | 목록을 읽지 못한 폴더가 있거나 모은 파일이 없으면 입력 파일을 쓰지 않고 exit 1 |
| 2 | `scripts/common/bootstrap/download_meetings.py` (`p0.meetings.download`) | 입력 목록·원문 신원·HTTP 길이·압축 무결성·SHA를 확인한 뒤 파일별 원문 SHA·검증 결과 기록과 함께 게시한다 | 완료 파일은 SHA를 다시 확인하고 미완료 원문만 재수신. 불일치는 실패로 기록 |
| 3 | `scripts/common/data-integrity/check_meeting_archive_crc.py` | 받은 ZIP 형식 파일의 CRC 를 읽는다 | 깨진 파일이나 열지 못한 파일이 있으면 exit 1 |
| 4 | `scripts/tsg/RAN/formal/{RAN4,RAN5}/phase-0/meetings/analyze_missing.py` | 입력 파일의 항목 중 받지 못한 파일을 센다 (RAN4 · RAN5 에만 있다) | 빠진 파일이 있으면 exit 1 |

빌드 그래프에서는 `p0.meetings.urls` → `p0.meetings.download` 차례로 돈다(`scripts/common/bootstrap/stages.yaml`). 3 · 4 는 그래프 밖에서 손으로 돌린다.

## 1. URL 수집 (`collect_urls.py`)

다섯 WG의 수집기는 공통 구현인 `meeting_urls.py`를 사용한다. bootstrap이 회의 목록을
준비한 뒤, 저장소 루트에서 WG를 지정해 URL 수집 단계만 실행할 수도 있다.

```bash
python3 -B scripts/tsg/RAN/formal/common/phase-0/meeting_urls.py --wg RAN1
```

기존 WG별 `collect_urls.py` 경로도 같은 구현을 호출한다. 두 진입점 모두 이미 준비된
회의 목록을 사용하며, 원문 다운로드는 아래 2단계에서 수행한다.

- 대상 회의: `data/corpus/tsg/RAN/formal/meetings/{WG}/source/meeting_list.txt`에 적힌 회의. bootstrap의 `prepare_scope.py`가 WG·회의 번호·정확한 포함/제외 폴더를 골라 이 목록을 준비한다. 수집기는 그 목록을 읽는다. 완료 후 추가는 위에서 구분한 제한 TDoc 전용 실행기 또는 전체 업무 구축본의 Phase-10 경로를 사용한다.
- 대상 폴더: `Docs/` · `Report/`. RAN4 는 회의에 따라 회의록 폴더가 `Reports/` 이기도 해서 셋을 함께 본다.
- 하위 폴더(`Report/History/` · `Report/Archive/` 등)까지 5단까지 내려간다. 그보다 깊으면 실패로 센다.
- 공식 목록의 제목·요청 경로·직접 자식 링크·파일/폴더 표시와 전체 항목 수를 대조한다. 외부 주소·상위 경로·불명확한 목록 구조는 검증 실패로 처리한다.
- 목록 요청은 최대 3회 수행하고 재시도 사이에 2초를 쉰다. 폴더 스캔과 회의 처리를 마칠 때는 0.5초를 쉰다.

먼저 회의의 공식 상위 목록을 읽고 거기에 표시된 자료 폴더만 탐색한다. 검증된 상위 목록에
없는 `Docs/`·`Report/`·`Reports/`는 그 목록을 근거로 생략한다. 반대로 목록에 표시된 폴더나
선택한 회의 자체가 403/404를 반환하면 실패다. 하위 폴더가 빠진 목록을 완료 결과로 인계하지
않도록 URL 입력 파일의 갱신을 보류한다.

출력: `logs/tsg/RAN/formal/{WG}/phase-0/urls/urls_aria2.txt`

```
{파일 주소}
  dir=data/corpus/tsg/RAN/formal/meetings/{WG}/source/{회의}/{폴더}[/{하위 폴더}]
  out={파일 이름}
```

`dir=` 는 저장소 루트 기준 상대경로다. aria2c 는 주소의 `#` 을 조각 식별자로 읽으므로 주소의 `#` 은 `%23` 으로 바꿔 적는다.

같은 디렉터리에 `listing_manifest.json`과 `listing-pages/`도 쓴다. manifest는 회의 목록과
URL 입력 파일의 SHA를, `listing-pages/`는 검증한 공식 목록의 압축 HTML을 보존한다.
다운로더는 이 파일들로 선택 회의의 하위 자료 목록 전체가 URL 입력과 일치하는지 다시 확인한다.
원문 이름의 `%`·DEL 문자는 가역적인 로컬 이름으로 보관하며, 원격 이름과의 대응도 기록한다.

## 2. 받기 (`p0.meetings.download`)

```bash
python3 -B scripts/common/bootstrap/download_meetings.py --wg RAN1
```

먼저 bootstrap의 회의 범위와 URL 목록을 준비하고 저장소 루트에서 실행한다. 위 예시는 RAN1이며
`--wg`에 사용할 WG를 명시한다. 동시 파일 수는 `--workers`로 조절한다(기본 20).
수신 중인 내용은 임시 파일에 쓴다. HTTP 200·공식 응답 URL·빈 응답 여부와 압축 무결성을 확인하고,
응답에 `Content-Length`가 있으면 실제 수신 길이와 대조한 뒤 최종 경로에 게시한다.
일반 ZIP은 CRC를 확인하고, RAR·7z는 `7z t`로 검사한다. 부분 바이트를 원문에 이어 붙이지 않는다.

`urls/downloads.json`의 집계와 `urls/file-receipts/`의 파일별 검증 결과에 원문 SHA를 기록한다.
재실행은 기존 파일의 바이트와 검증 기록을 대조해 완료 파일을 재사용하고, 미완료 파일만 다시 받는다.
검증 기록이 없는 기존 원문, SHA가 달라진 원문, 완료 검증 기록에 있으나 사라진 원문은 종료 코드 1로 알린다.
완료 여부는 종료 코드와 `downloads.json`의 `complete`·`failures`를 함께 확인한다.

## 3. CRC 확인 (`check_meeting_archive_crc.py`)

회의 트리에서 ZIP 형식인 파일(zip · xlsx · docx · pptx)을 모두 읽어 CRC 를 확인한다. TDoc zip 은 풀 때(Step 4) CRC 를 읽으므로 이 검사에서 뺀다. 깨진 파일은 원격에서 처음부터 다시 받는다. 다시 받은 판과 바이트가 같으면 원격 판 자체가 깨진 것이다. `--wg RAN3` 처럼 WG 하나만 볼 수 있다.

## 4. 빠진 파일 (`analyze_missing.py`, RAN4 · RAN5)

`urls_aria2.txt` 의 항목마다 `dir=` / `out=` 자리에 파일이 있는지 본다. 파일이 없거나 `.aria2` 제어 파일이 남아 있으면 빠진 것으로 센다. 빠진 항목은 같은 형식으로 `urls/urls_aria2_missing.txt` 에 쓰고, 빠진 것이 없으면 그 파일을 빈 파일로 바꾼다. RAN1~3 에는 이 스크립트가 없다. bootstrap 다운로드를 재개할 때는 원래 URL 목록과 원문 SHA·검증 기록을 유지하고 2의 명령을 다시 실행한다.

## 처음 받을 때 FTP 쪽 문제로 받지 못한 파일

당시 재시도에서도 수신하지 못한 항목은 다음과 같다.

- RAN4 `TSGR4_92Bis/Report/History/`: 두 파일 이름이 구분자 없이 붙은 링크(`R4-2211327...zipR4-2211328...zip`) 1개
- RAN4 `TSGR4_117/Report/History/`: 목록에는 있으나 파일이 없는 `R4-2509547_01.zip` ~ `R4-2509547_16.zip` 16개
- RAN4: 서버가 접근을 거부한 파일 2개
- RAN5 `TSGR5_84_Ljubljana` · `TSGR5_85_Reno`: 문서가 아니라 상태 표시용 이름인 `the_xlsx_list_is_not_up_to_date` 2개

## 데이터 위치

```
data/corpus/tsg/RAN/formal/meetings/{WG}/
├── source/
│   ├── meeting_list.txt            # 1 이 읽는 회의 목록
│   └── {회의}/
│       ├── Docs/                   # TDoc
│       └── Report/                 # 회의록 (하위 폴더 포함)
└── derived/                        # 압축을 푼 문서 (Step 4)
```

## 다음 단계

받은 ZIP 의 압축 해제는 [Step 4: Data Extraction](step_4_extraction.md) 에 있다.

## 참고 자료

- 3GPP FTP: https://www.3gpp.org/ftp/tsg_ran/
- aria2c: https://aria2.github.io/
