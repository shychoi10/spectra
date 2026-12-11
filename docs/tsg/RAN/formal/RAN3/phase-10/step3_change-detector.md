# 작업 3: ChangeDetector (RAN3)

시나리오 C (전체 자동 실행)의 핵심 모듈. FTP 스캔으로 신규 RAN3 미팅을 자동 감지한다 (Spec §2.3 D-1~D-5). RAN1 ChangeDetector의 구조를 그대로 쓴다. RAN3 고유의 `bis` 3변종(`bis`, `-bis`, `bis-e`)은 `normalize_meeting_id()` 가 모두 같은 canonical 로 좁힌다.

## 설계 (Spec §2.3 기반)

### 동작 흐름

```
1. FTP 루트(WG3_Iu) 스캔 → TSGR3_* 폴더 목록 (D-1)
2. 폴더명 → canonical 정규화 (D-3)
   TSGR3_99bis      → RAN3#99bis
   TSGR3_121-bis    → RAN3#121bis
   TSGR3_114bis-e   → RAN3#114bis
3. 범위 필터: meeting_start(91) ≤ 번호 ≤ meeting_end(133)
4. processed_meetings 대조 → 미처리 회의 추출 (D-2)
5. 각 미처리 회의의 Report/ 확인 → Final Report 있으면 COMPLETE (D-5)
6. 오래된 회의 우선 정렬 (D-4)
```

### Spec §2.3 요건 대응

| # | 요건 | 구현 |
|---|------|------|
| D-1 | 원격 저장소 접근 가능 | FTP 루트(WG3_Iu) HTTP 스캔 (`PipelineConfig.ftp_base_url`) |
| D-2 | 처리 이력 조회 가능 | `StateManager.get_processed_meetings()` |
| D-3 | 회의 식별자 정규화 | `normalize_meeting_id()` — RAN3 bis 3변종 수용 |
| D-4 | 미처리 회의 순서 보장 | `extract_meeting_number()` 기준 오름차순 정렬 (bis 후순위) |
| D-5 | 회의 완료 확인 | 회의록 폴더와 한 단계 아래 하위 폴더의 파일 이름을 `core/minutes_recognizer.py` 의 `decide()` 로 판정하고 COMPLETE 인 회의만 돌려준다(판정 규칙은 Spec §2.3 D-5). |

### 회의 폴더 판별

스캐너는 폴더명 문법을 별도로 정의하지 않는다. `TSGR3_` 접두사로 1차로 거른 뒤 `normalize_meeting_id()` 가 canonical 을 돌려주면 회의로 받고, 빈 문자열이면 회의가 아니라고 본다. 문법을 정규화 함수 한 곳에만 두기 위해서다 — 스캐너가 별도 정규식을 정의하면 두 규칙이 어긋나고, 그 불일치는 회의가 후보 목록에서 누락되는 결과로만 드러난다.

RAN3는 bis 표기가 여러 벌이지만 모두 같은 canonical 로 좁혀진다:

| FTP 폴더 | canonical |
|---------|-----------|
| `TSGR3_99bis` | `RAN3#99bis` |
| `TSGR3_121-bis` | `RAN3#121bis` |
| `TSGR3_114bis-e` | `RAN3#114bis` |
| `TSGR3_127-bis` | `RAN3#127bis` |
| `TSGR3_130` | `RAN3#130` |

### 반환 데이터 구조

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN3#99bis
    ftp_folder: str        # FTP: TSGR3_99bis
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR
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
| `scripts/tsg/RAN/formal/RAN3/phase-10/core/change_detector.py` | `ChangeDetector` — FTP 스캔 + 미처리 회의 감지 |

## 과거 검증 기록 (이번 검토에서 FTP 실행 없음)

### 단위 검증

- import 정상: config_loader.py 의존성 전체 해소
- D-3 정규화: bis 3변종(99bis, 121-bis, 114bis-e) 및 기본 숫자 케이스 PASS
- D-4 정렬: 숫자 오름차순 + bis 후순위 정상
- 범위 필터: RAN3#130 IN, RAN3#90 OUT (start=91), RAN3#200 OUT (end=133)

### FTP 통합 검증

- D-1: FTP WG3_Iu 루트에서 TSGR3_* 폴더 감지
- D-2: 55개 기존 processed_meetings와 대조
- D-3+범위: 범위(91~133) 필터 적용 → 미처리 후보 추출
- D-5: Report/ 스캔 → Final Report 존재 시 COMPLETE 판정
- 시나리오 C의 #99bis 성공은 기존 문서의 주장입니다. 현재 이력과 CQ 파일에서는 해당 실행의 증거를 확인하지 못했습니다.

## 품질 개선 이력

| ID | 심각도 | 내용 | 수정 |
|----|--------|------|------|
| F-1 | FAIL | 초기 regex가 `TSGR3_99bis`(접미사 `bis` 직접 붙음)를 미매칭 | regex를 bis 3변종 수용으로 확장 |
| W-1 | WARN | `normalize_meeting_id()`가 `-bis`와 `bis`를 서로 다른 canonical로 변환하면 processed 대조 실패 | 처리 목록과 후보 모두 정규화한 canonical 이름으로 비교합니다. 원본 표기를 그대로 비교한다는 설명은 현재 구현과 다릅니다. |
| W-2 | WARN | D-5 Report/ 탐지가 대소문자 구분 | `suffix.lower()` 적용 |

## 정렬·우선순위 세부

D-4 요건은 "오래된 회의 우선"으로, `extract_meeting_number()`는 다음 규칙을 따른다:

1. 숫자 부분 추출 (예: RAN3#99bis → 99)
2. 같은 번호에서는 canonical 문자열을 두 번째 키로 사용합니다.
3. 최종 정렬 키는 `(숫자, canonical)`이며 +0.5 가중치는 사용하지 않습니다.

예: [RAN3#99, RAN3#99bis, RAN3#100, RAN3#101, RAN3#101bis] 순.

---

## 관련 문서

- [README](README.md)
- [Spec 정의](design-spec/new_meeting_update.md)
- [Step-2: Config System](step2_config-system.md)
- [Step-4: Meeting Pipeline](step4_meeting-pipeline.md)

## 중복 FTP 폴더 선택

canonical 이름이 같은 여러 FTP 폴더에서는 Docs 목록이 가장 큰 폴더 하나를 고릅니다. 다른 폴더에만 있는 파일은 경고로 남기고 제외하므로, 선택된 폴더의 파일 범위를 확인합니다.


## 조회 오류와 재시도

FTP 루트·회의록 폴더·그 한 단계 하위 폴더·중복 회의 폴더의 `Docs/` 목록 조회에 실패하면 자동 감지는 종료 코드 1로 중단합니다. 정상 조회 결과가 비었거나 회의록이 아직 게시되지 않은 경우와 구분합니다. 처리 완료 목록은 회의별 상세 상태도 함께 반영하며, 전체 처리 후 CQ를 통과한 회의를 완료로 기록합니다. 자세한 재시도 절차는 [README](README.md#완료-판정과-재시도)를 참고하세요.
