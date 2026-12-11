# 작업 3: ChangeDetector

시나리오 C (전체 자동 실행)의 핵심 모듈. FTP 스캔으로 신규 미팅을 자동 감지한다 (Spec §2.3 D-1~D-5).

## 설계 (Spec §2.3 기반)

### 동작 흐름

```
1. FTP 루트 스캔 → TSGR4_* 폴더 목록 (D-1)
2. 폴더명 → canonical 정규화: TSGR4_119 → RAN4#119 (D-3)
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
| D-4 | 미처리 회의 순서 보장 | `(extract_meeting_number(), 정규화 ID)` 기준 정렬 |
| D-5 | 회의 완료 확인 | 회의록 폴더와 한 단계 아래 하위 폴더의 파일 이름을 `core/minutes_recognizer.py` 의 `decide()` 로 판정하고 COMPLETE 인 회의만 돌려준다(판정 규칙은 Spec §2.3 D-5). |

### 반환 데이터 구조

```python
@dataclass
class NewMeeting:
    meeting_id: str        # canonical: RAN4#119
    ftp_folder: str        # FTP: TSGR4_119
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
| `scripts/tsg/RAN/formal/RAN4/phase-10/core/change_detector.py` | `ChangeDetector` 클래스 — FTP 스캔 + 미처리 회의 감지 |

## 조회 오류와 재시도

FTP 루트·회의록 폴더·그 한 단계 하위 폴더·중복 회의 폴더의 `Docs/` 목록 조회에 실패하면 자동 감지는 종료 코드 1로 중단합니다. 정상 조회 결과가 비었거나 회의록이 아직 게시되지 않은 경우와 구분합니다. 처리 완료 목록은 회의별 상세 상태도 함께 반영하며, 전체 처리 후 CQ를 통과한 회의를 완료로 기록합니다. 자세한 재시도 절차는 [README](README.md#완료-판정과-재시도)를 참고하세요.

정규화는 [회의 식별자 정본](../../../../build/standards/meeting_id_normalization.md)의 규칙을 사용합니다. 현재 기본 처리 범위는 #78~#120입니다.
