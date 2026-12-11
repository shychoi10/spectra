# 작업 3: ChangeDetector

시나리오 C (전체 자동 실행)의 핵심 모듈. RAN2 FTP 스캔으로 신규 미팅을 자동 감지한다 (Spec §2.3 D-1~D-5).

## 설계 (Spec §2.3 기반)

### 동작 흐름

```
1. FTP 루트(WG2_RL2/) HTTP 스캔 → TSGR2_* 폴더 목록 (D-1)
2. 폴더명 → canonical 정규화: TSGR2_131bis → RAN2#131bis (D-3)
3. 범위 필터: 93 ≤ meeting_number ≤ 135
4. processed_meetings 대조 → 미처리 회의 추출 (D-2)
5. 각 미처리 회의의 Report/ 확인 → Final Report 있으면 COMPLETE (D-5)
6. 오래된 회의 우선 정렬 (D-4)
```

### Spec §2.3 요건 대응

| # | 요건 | 구현 |
|---|------|------|
| D-1 | 원격 저장소 접근 가능 | FTP 루트 HTTP 스캔 (`PipelineConfig.ftp_base_url` = `https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/`) |
| D-2 | 처리 이력 조회 가능 | `StateManager.get_processed_meetings()` (기존 점검에서는 56 미팅 반환) |
| D-3 | 회의 식별자 정규화 | `normalize_meeting_id(raw, wg="RAN2")` (config_loader.py 재사용) |
| D-4 | 미처리 회의 순서 보장 | `extract_meeting_number()` 기준 오름차순 정렬 (bis 후순위) |
| D-5 | 회의 완료 확인 | 회의록 폴더와 한 단계 아래 하위 폴더의 파일 이름을 `core/minutes_recognizer.py` 의 `decide()` 로 판정하고 COMPLETE 인 회의만 돌려준다(판정 규칙은 Spec §2.3 D-5). |

### 회의 폴더 판별

스캐너는 폴더명 문법을 별도로 정의하지 않는다. `TSGR2_` 접두사로 1차로 거른 뒤 `normalize_meeting_id()` 가 canonical 을 돌려주면 회의로 받고, 빈 문자열이면 회의가 아니라고 본다. 문법을 정규화 함수 한 곳에만 두기 위해서다 — 스캐너가 별도의 정규식을 사용하면 정규화 함수와 판별 결과가 달라질 수 있고, 그 차이는 회의 후보 누락으로만 드러난다.

RAN2는 RAN1과 달리 bis 폴더명이 `TSGR2_131bis` 형태로 문자가 붙고, e-meeting은 `TSGR2_109-e` / `TSGR2_109_e` 두 변형이 혼재한다. 정규화가 e 표시를 지우므로 두 변형은 `RAN2#109` 하나로 좁혀진다.

### 반환 데이터 구조

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN2#131bis
    ftp_folder: str        # FTP: TSGR2_131bis
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR | UNCHECKED
    report_file: str | None
```

### 의존성

| 모듈 | 사용 항목 |
|------|----------|
| `config_loader.py` | `PipelineConfig`, `StateManager`, `normalize_meeting_id()`, `extract_meeting_number()` |
| `core/minutes_recognizer.py` | 회의록 폴더와 파일 이름으로 게시 상태를 판정한다 |

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN2/phase-10/core/change_detector.py` | `ChangeDetector` 클래스 — FTP 스캔 + 미처리 회의 감지 |

## 기존 검증 기록

이번 직접 검토에서는 FTP를 다시 조회하지 않았습니다. 설정 범위는 #93~#135이며, 아래 기존 점검의 처리 이력은 56개입니다. 아래 후보와 통합 검증 결과는 기존 기록입니다. 목록 복사 로그로 회의록 발행 여부를 역산한 문장은 직접 발행 검증의 근거로 사용하지 않습니다.

### 단위 검증

- import 정상: `config_loader.py` 의존성 전체 해소
- D-3 정규화: RAN2 4개 케이스 PASS (`TSGR2_131bis`, `TSGR2_131`, `TSGR2_109-e`, `TSGR2_109_e`)
- D-4 정렬: `[RAN2#131, RAN2#131bis, RAN2#132]` 정상 (bis 후순위)
- 범위 필터: `RAN2#131bis` IN, `RAN2#85` OUT, `RAN2#200` OUT

### FTP 통합 점검 기록

- D-1: FTP 루트에서 TSGR2_* 폴더 감지 (WG2_RL2/ 하위 구조)
- D-2: 56개 기존 처리 완료 미팅과 대조
- D-3+범위: 필터 통과 → 미처리 후보 RAN2#131bis 1건
- D-5: 당시 COMPLETE로 적었으나 근거는 목록 복사 로그의 역산이다. 회의록 발행 상태를 직접 검증한 결과와 구분한다
- D-4: 단일 후보 → 정렬 자명

## 기존 품질 개선 기록

| ID | 심각도 | 내용 | 수정 |
|----|--------|------|------|
| F-1 | **FAIL** | FTP regex가 RAN2 e-meeting/bis 접미사 누락 시 미매칭 | 초기에는 `bis`·e-meeting 변형을 정규식에 반영했다. 현행 폴더 판별은 위 `normalize_meeting_id()` 단일 문법을 사용한다 |

## RAN1 대비 차이

| 항목 | RAN1 | RAN2 |
|------|------|------|
| FTP 루트 | `WG1_RL1/` | `WG2_RL2/` |
| 폴더 판별 | `normalize_meeting_id()` 단일 문법 | 동일 (WG 전용 정규식 없음) |
| bis 표기 | 단일 문자(`TSGR1_122b`) | `bis` 풀스펠(`TSGR2_131bis`) |
| e-meeting 비율 | 소수 (`TSGR1_105-e`, `TSGR1_100b_e` 등) | 다수 (`TSGR2_109-e` ~ `TSGR2_121bis-e`, 14회) |

## 오류 처리

| 상황 | 처리 |
|------|------|
| FTP 루트 목록 접근 실패 | 접근 실패 이유를 출력하고 종료 코드 1로 중단한다. 정상 빈 목록은 신규 대상 없음으로 구분한다 |
| `TSGR2_` 로 시작하나 회의 이름 문법에 맞지 않는 폴더 | 제외하고 개수와 앞 5개 이름을 INFO 로그로 기록 |
| Report/ 부재 | `NOT_READY` 판정 — 신규 감지 대상에서 제외, 다음 실행 시 재시도 |
| 회의록이 초안(draft)만 있음 | `DRAFT` 판정 — 이번 실행에서 제외, 다음 실행 시 재판정 |
| `StateManager` 로드 실패 | `incremental_state.json` 손상 → 파이프라인 중단 |

## RAN2 시나리오 C 실행 흐름 (예시)

 RAN2#132 완료 후 RAN2#131bis가 뒤늦게 Final Report 공개된 상황:

```
1. FTP 스캔 → [TSGR2_93, ..., TSGR2_131, TSGR2_131bis, TSGR2_132]
2. D-3 정규화 → [RAN2#93, ..., RAN2#131, RAN2#131bis, RAN2#132]
3. 범위 필터 (93~132) → 전체 통과
4. D-2 대조 (56 processed) → 미처리: [RAN2#131bis]
5. D-5 Report/ 확인 → COMPLETE (Final Report 존재)
6. D-4 정렬 → [RAN2#131bis] (단일, 자명)
7. → MeetingPipeline에 RAN2#131bis 전달
```

## 모듈 책임 경계

`ChangeDetector`는 FTP 접근·정규화·필터·정렬만 담당하며 실제 다운로드는 수행하지 않는다. 다운로드는 Task 1의 `01_download_meeting.py`가 담당. 회의록 폴더와 한 단계 아래 목록을 HTTP GET으로 읽어 이름을 판정하며 문서 본문은 다운로드하지 않습니다. 같은 정본 회의의 폴더가 여러 개면 `Docs/` 파일 수가 가장 많은 폴더를 고르고, 제외할 폴더의 파일이 모두 선택 폴더에도 있는지 확인합니다. 고유 파일이 남거나 목록 조회에 실패하면 중단합니다.


## 조회 오류와 재시도

FTP 루트·회의록 폴더·그 한 단계 하위 폴더·중복 회의 폴더의 `Docs/` 목록 조회에 실패하면 자동 감지는 종료 코드 1로 중단합니다. 정상 조회 결과가 비었거나 회의록이 아직 게시되지 않은 경우와 구분합니다. 처리 완료 목록은 회의별 상세 상태도 함께 반영하며, 전체 처리 후 CQ를 통과한 회의를 완료로 기록합니다. 자세한 재시도 절차는 [README](README.md#완료-판정과-재시도)를 참고하세요.
