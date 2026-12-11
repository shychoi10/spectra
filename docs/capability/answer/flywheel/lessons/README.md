# 답변 개선 교훈 저장소 (lessons)

이 폴더는 SPECTRA 답변을 반복해서 개선하는 과정(flywheel)의 기록을 관리합니다. 답변에서
찾은 결함의 유형, 수정 방법, 원인 분류와 그 변경 이력을 모아 둡니다.

## 전체 구성

| 구성 요소 | 무엇인가 |
|---|---|
| 시작 절차 | [`../process/flywheel-process.md`](../process/flywheel-process.md)의 단계와 산출물을 따릅니다. Claude Code에서는 `/flywheel-cycle` 스킬(`.claude/skills/flywheel-cycle/`)로 시작합니다 |
| 진행 절차 | [`../process/flywheel-process.md`](../process/flywheel-process.md) 의 9단계 |
| 교훈 저장소 | 이 폴더에 회차별로 확인한 내용을 추가합니다 |
| 회차별 원본 기록 | `../cycles/cycle-{NN}-{슬러그}-{날짜}/`. 기록 당시의 내용을 보존합니다 |

회차마다 확인한 결함 유형, 수정 방법, 원인 분류를 남기면 다음 회차에서 비슷한 결함을
찾고 수정 방법을 선택하는 데 활용할 수 있습니다. 이전에 검증한 방법도 현재 입력과 결함에 맞는지 확인한 뒤 적용합니다.

## 파일 목록

| 파일 | 내용 | 언제 고치는가 |
|---|---|---|
| `README.md` | 사용 방법과 수치별 집계 위치 | 파일 목록·사용 순서·정책이 바뀔 때. 회차별 수치는 각 YAML 파일에서 관리합니다 |
| `taxonomy.yaml` | 결함 원인 분류(R1, R2, …)의 정의와 분류가 바뀐 이력 | 새 원인 분류가 생겼을 때 |
| `patterns.yaml` | 찾아낸 결함 유형 목록(P-001, P-002, …) | 회차에서 새 유형을 찾았을 때 |
| `fix_recipes.yaml` | 결함 유형별로 고친 방법(FR-001, FR-002, …) | 회차에서 고치기를 마쳤을 때 |
| `antipatterns.yaml` | 고쳤다가 다시 나빠졌거나 실패한 수정 사례 | 다시 나빠진 것을 찾았을 때 |
| `stats.yaml` | 회차별 누적 수치 | 회차를 마칠 때 |
| `rule_registry.yaml` | 세 가지 번호를 잇는 대응표 — 원인 분류 `R<N>`, 답변 규칙 `Rule <N>`, 검사 함수 `check_*`. 세 기준(`taxonomy.yaml` · `system_prompt.md` · `audit_answer.py`)에서 만든 표이므로, 서로 어긋나면 세 기준 쪽이 맞다 | 세 기준 중 하나가 바뀔 때 같은 작업에서 |

## 지금 몇 개가 쌓였는지 세는 곳

각 수치는 아래 파일의 해당 목록에서 확인합니다. 이 README에서는 집계 위치를 안내하고,
수치는 해당 파일에서 관리합니다.

| 세려는 것 | 세는 곳 |
|---|---|
| 회차 수 · 누적 수치 | `stats.yaml` 의 `cycles:` 목록과 `cumulative:` |
| 원인 분류(R) | `taxonomy.yaml` 의 `categories:` 목록 |
| 결함 유형(P) | `patterns.yaml` 의 `patterns:` 목록 |
| 고친 방법(FR) | `fix_recipes.yaml` 의 `recipes:` 목록 |
| 다시 나빠진 사례(AP) | `antipatterns.yaml` 의 `antipatterns:` 목록 |
| 감사 도구 | [`../process/audit-tools.md`](../process/audit-tools.md) |

## 쓰는 순서

### 새 회차를 시작할 때

Claude Code에서는 다음 명령으로 시작합니다. Codex에서는 [단계별 절차](../process/flywheel-process.md)를 읽고 같은 단계와 산출물을 따릅니다.

```
/flywheel-cycle <피드백 자료>
```

작업 세션은 다음 순서로 교훈을 확인하고 기록합니다.

1. `patterns.yaml`에서 비슷한 결함이 앞 회차에 있었는지 찾습니다.
2. 있으면 `fix_recipes.yaml`에서 그 수정 방법이 현재 결함과 입력에 맞는지 검토하고, AGENTS.md §3.1에 따라 작업 세션이 적용 여부를 직접 결정합니다.
3. 없으면 새 원인 분류(R)와 새 결함 유형(P-XXX)을 등록합니다.
4. 새 수정 방법을 검증하면 FR-XXX 항목으로 기록합니다.
5. 회차를 마칠 때 이 폴더의 YAML 파일을 갱신합니다.

### 앞 회차에서 고친 것이 다시 나빠졌을 때

`antipatterns.yaml`에 사례를 추가하고, `fix_recipes.yaml`의 해당 방법에 `times_regressed`를 1 이상으로 기록합니다.

## 쌓은 효과를 어디서 보는가

회차별 변화와 누적 효과는 `stats.yaml`의 다음 항목에서 확인합니다.

| 보려는 것 | 보는 곳 |
|---|---|
| 회차별로 새로 찾거나 넓힌 결함 유형 | `stats.yaml` 의 `cycles[]` 에 있는 `new_patterns` · `refines` · `extends` |
| 처음 다시 쓴 때와 처음 다시 나빠진 때 | `stats.yaml` 의 `cumulative.reuse_metrics` |
| 결함을 찾는 방법이 글로 판단 → 수치 → 기계 검사로 옮겨 간 과정 | `stats.yaml` 의 `compounding_evidence` |

**이전에 확인한 결함 유형을 재사용한 비율**은 교훈이 다음 회차에 활용되는지 확인하는 지표입니다.
처음 재사용한 회차와 처음 다시 결함이 발생한 회차는 `reuse_metrics`에 실제 기록으로 남깁니다.

## 다시 나빠진 수정을 다루는 규칙

수정한 항목은 다음 회차에서 결함이 다시 발생하는지 확인합니다. 재발하면 다음과 같이 처리합니다.

1. `antipatterns.yaml`에 사례를 추가합니다(anti-FR-XXX).
2. `fix_recipes.yaml`의 원래 방법에 `times_regressed: N`을 기록합니다.
3. 한 번이라도 결함이 재발한 방법은 상태를 `experimental`로 변경합니다. 재사용 여부는 재발 원인을 규명하고 반례·회귀 검증을 마친 뒤 작업 세션이 직접 결정합니다(AGENTS.md §3.1).

## 함께 보는 문서

- [`../process/flywheel-process.md`](../process/flywheel-process.md) — 9단계 진행 절차
- [`../process/audit-tools.md`](../process/audit-tools.md) — 감사 도구 목록과 집계 기준
- `../cycles/cycle-{NN}-{슬러그}-{날짜}/` — 회차별 원본 기록
- [`../../../../../CLAUDE.md`](../../../../../CLAUDE.md) — SPECTRA 전체 규칙

## 이 저장소 자체도 바뀔 수 있다

- YAML 형식 버전(`schema_version`)은 현재 1.0이며, 구조 변경이 필요하면 갱신합니다.
- 원인 분류가 늘어 적절한 항목을 찾기 어려워지면 분류 기준과 검색 방법을 정리합니다.
  현재 항목 수는 `taxonomy.yaml`의 `categories:` 목록에서 확인합니다.
- 결함 유형이 늘어 목록을 검토하기 어려워지면 관련 유형을 하위 묶음으로 나눕니다.

저장소 구조를 개편할 때는 회차 수보다 위와 같은 실제 사용상의 어려움을 기준으로 판단합니다.
