# 작업 3: ChangeDetector

RAN5 후보는 설정 범위(#76~#112)와 실행 시 FTP 목록·처리 상태로 정합니다.

시나리오 C (전체 자동 실행)의 핵심 모듈. FTP 스캔으로 신규 미팅을 자동 감지한다 (Spec §2.3 D-1~D-5).

## 설계 (Spec §2.3 기반)

### 동작 흐름

```
1. FTP 루트 스캔 → TSGR5_* 폴더 목록 (D-1)
2. 폴더명 → canonical 정규화: TSGR5__112_Maastricht → RAN5#112 (D-3)
3. 범위 필터: meeting_start ≤ 번호 ≤ meeting_end
4. processed_meetings 대조 → 미처리 회의 추출 (D-2)
5. 각 미처리 회의의 Report/ 확인 → Final Report 있으면 COMPLETE (D-5)
6. 오래된 회의 우선 정렬 (D-4)
```

### Spec §2.3 요건 대응

| # | 요건 | 구현 |
|---|------|------|
| D-1 | 원격 저장소 접근 가능 | FTP 루트 HTTP 스캔 (`PipelineConfig.ftp_base_url`) |
| D-2 | 처리 이력 조회 가능 | `StateManager.get_processed_meetings()` |
| D-3 | 회의 식별자 정규화 | `normalize_meeting_id()` (config_loader.py 재사용) |
| D-4 | 미처리 회의 순서 보장 | `extract_meeting_number()` 기준 오름차순 정렬 |
| D-5 | 회의 완료 확인 | 회의록 폴더와 한 단계 아래 하위 폴더의 파일 이름을 `core/minutes_recognizer.py` 의 `decide()` 로 판정하고 COMPLETE 인 회의만 돌려준다(판정 규칙은 Spec §2.3 D-5). RAN5 는 초안 이름도 COMPLETE(`DRAFT_IS_A_STATE=False`). |

### 반환 데이터 구조

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN5#112
    ftp_folder: str        # FTP: TSGR5__112_Maastricht
    report_status: str     # COMPLETE | DRAFT | NOT_READY | UNRECOGNIZED | ERROR
    report_file: str | None
```

### 의존성

| 모듈 | 사용 항목 |
|------|----------|
| `config_loader.py` | `PipelineConfig`, `StateManager`, `normalize_meeting_id()`, `extract_meeting_number()` |
| `core/minutes_recognizer.py` | 보고서 폴더·파일 판정 함수를 직접 사용합니다 |

## 산출물

| 파일 | 역할 |
|------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-10/core/change_detector.py` | `ChangeDetector` 클래스 — FTP 스캔 + 미처리 회의 감지 |

## 폴더 식별

FTP 스캐너는 `normalize_meeting_id()`로 회의 폴더를 식별합니다. 이 함수가 밑줄 두 개와 개최지 접미사를 처리하며, 번호로 시작하지 않는 워크숍 폴더와 취소 회의는 제외합니다. 식별자 정규화의 기준은 [회의 식별자 정규화](../../../../build/standards/meeting_id_normalization.md)입니다.

## 조회와 중복 후보 선택

FTP 루트 접근 실패는 Spec §4.3에 따라 종료 코드 1로 전달하며, 정상 빈 목록과 구분합니다. 정규화한 회의가 여러 폴더에 있으면 각 `Docs/` 문서 이름 집합을 비교합니다. 가장 큰 집합의 폴더를 후보로 삼고, 나머지 폴더의 이름이 모두 후보에 포함될 때만 선택을 확정합니다. 다른 폴더에만 있는 이름이나 목록 조회 실패가 있으면 중단합니다. 이 비교는 문서 이름 집합을 대상으로 하며, 같은 이름의 파일 내용은 비교하지 않습니다. 회의록 판정에는 RAN5의 `DRAFT_IS_A_STATE=False`와 50% 소속 기준을 사용합니다.


## 조회 오류와 재시도

FTP 루트·회의록 폴더·그 한 단계 하위 폴더·중복 회의 폴더의 `Docs/` 목록 조회에 실패하면 자동 감지는 종료 코드 1로 중단합니다. 정상 조회 결과가 비었거나 회의록이 아직 게시되지 않은 경우와 구분합니다. 처리 완료 목록은 회의별 상세 상태도 함께 반영하며, 전체 처리 후 CQ를 통과한 회의를 완료로 기록합니다. 자세한 재시도 절차는 [README](README.md#완료-판정과-재시도)를 참고하세요.
