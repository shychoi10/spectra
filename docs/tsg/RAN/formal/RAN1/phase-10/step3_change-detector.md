# 작업 3: ChangeDetector

시나리오 C (전체 자동 실행)의 핵심 모듈. FTP 스캔으로 신규 미팅을 자동 감지한다 (Spec §2.3 D-1~D-5).

## 설계 (Spec §2.3 기반)

### 동작 흐름

```
1. FTP 루트 스캔 → TSGR1_* 폴더 목록 (D-1)
2. 폴더명 → canonical 정규화: TSGR1_123 → RAN1#123 (D-3)
3. 범위 필터: meeting_start ≤ 번호 ≤ meeting_end
4. 처리 완료 목록과 회의별 상세 상태 대조 → 재처리 대상 포함 미처리 회의 추출 (D-2)
5. 각 미처리 회의의 Report/·Reports/와 한 단계 하위 폴더 확인 → 공통 판정자가 COMPLETE로 분류한 회의 선택 (D-5)
6. 오래된 회의 우선 정렬 (D-4)
```

### Spec §2.3 요건 대응

| # | 요건 | 구현 |
|---|------|------|
| D-1 | 원격 저장소 접근 가능 | FTP 루트 HTTP 스캔 (`PipelineConfig.ftp_base_url`) |
| D-2 | 처리 이력 조회 가능 | `StateManager.get_processed_meetings()` |
| D-3 | 회의 식별자 정규화 | `normalize_meeting_id()` (config_loader.py 재사용) |
| D-4 | 미처리 회의 순서 보장 | `extract_meeting_number()` 기준 오름차순 정렬 |
| D-5 | 회의 완료 확인 | 회의록 폴더와 한 단계 아래 하위 폴더의 파일 이름을 `core/minutes_recognizer.py` 의 `decide()` 로 판정하고 COMPLETE 인 회의만 돌려준다(판정 규칙은 Spec §2.3 D-5). |

### 반환 데이터 구조

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN1#123
    ftp_folder: str        # FTP: TSGR1_123
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR
    report_file: str | None
```

### 의존성

| 모듈 | 사용 항목 |
|------|----------|
| `config_loader.py` | `PipelineConfig`, `StateManager`, `normalize_meeting_id()`, `extract_meeting_number()` |
| `minutes_recognizer.py` | `find_report_dirs()`·`archived()`·`decide()`로 다운로드 단계와 같은 회의록 판정 규칙 사용 |

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-10/core/change_detector.py` | `ChangeDetector` 클래스 — FTP 스캔 + 미처리 회의 감지 |

## 기존 검증 기록

아래 FTP 건수와 범위는 기존 실행에서 기록한 값이다. 설정 범위는 84~126이고, 기존 측정 당시 처리 완료 목록은 60개였다. 이번 검토에서는 FTP 목록을 다시 조회하지 않았다. 현재 루트 목록 조회 실패는 Spec §4.3에 따라 자동 감지 오류로 전달하며 종료 코드 1로 중단한다.

### 단위 검증

- import 정상: config_loader.py 의존성 전체 해소
- D-3 정규화: 4개 케이스 PASS (TSGR1_123, 122b, 105-e, 100b_e)
- D-4 정렬: [RAN1#121, RAN1#122, RAN1#122b, RAN1#123] 정상 (bis 후순위)
- 범위 필터: RAN1#123 IN, RAN1#83 OUT, RAN1#200 OUT

### FTP 통합 검증

- D-1: FTP 루트에서 163개 TSGR1_* 폴더 감지
- D-2: 58개 기존 처리 완료 미팅과 대조
- D-3+범위: 163개 → 범위(84~123) 필터 → 미처리 후보 1개 (RAN1#123)
- D-5: Report/ 스캔 → `Final_Minutes_report_RAN1#123_v100.zip` COMPLETE 판정
- D-4: 1개 → 정렬 자명 (복수 정렬은 단위 검증에서 확인)
- TSGR1_124~127: 범위(end=123) 밖 → 정상 제외

## 품질 개선

| ID | 심각도 | 내용 | 수정 |
|----|--------|------|------|
| F-1 | **FAIL** | FTP regex가 e-meeting 폴더(`TSGR1_105-e`, `TSGR1_100b_e`) 미매칭 | `r'^TSGR1_\d+[a-z]?$'` → `r'^TSGR1_\d+[a-z]?(?:[-_]e)?$'` |


## 조회 오류와 재시도

FTP 루트·회의록 폴더·그 한 단계 하위 폴더·중복 회의 폴더의 `Docs/` 목록 조회에 실패하면 자동 감지는 종료 코드 1로 중단합니다. 정상 조회 결과가 비었거나 회의록이 아직 게시되지 않은 경우와 구분합니다. 처리 완료 목록은 회의별 상세 상태도 함께 반영하며, 전체 처리 후 CQ를 통과한 회의를 완료로 기록합니다. 자세한 재시도 절차는 [README](README.md#완료-판정과-재시도)를 참고하세요.
