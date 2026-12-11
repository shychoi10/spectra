# Record-Keeping Standard (중간 기록물 위치·수명 단일 기준)

> SoT. 작업 중 생기는 **중간 기록물**(audit 결과 / handoff·세션 노트 / root-cause 분석 / review 메모 / 일회성 검증 리포트 / snapshot / 평가 비교)을 **어디에 둘지 · 유지할지 · 버릴지** 결정하는 단일 기준.
>
> 원칙: **중간 기록물은 작업 후 정리하며, 아래 보존 조건을 충족한 기록만 유지한다. Git 추적 파일의 변경 이력은 git history에서 확인한다.**

## 0. 이 문서의 범위 (다른 표준과의 경계 — 중복 금지)

이 문서는 **"방금 만든 중간 산출물을 어디에/얼마나 둘지"** 만 다룬다. 아래는 다른 표준이 SoT 이므로 여기서 재서술하지 않고 **링크만** 한다.

| 주제 | SoT | 이 문서에서의 취급 |
|---|---|---|
| 파일명 규칙 (`_FINAL`/`_vN`/날짜 접미사 금지·허용예외) | [naming_conventions.md §7](naming_conventions.md) | 참조만 (§3) |
| artifact 버전 표기 (코드/TTL/config/lessons) | [versioning_standard.md](versioning_standard.md) | 참조만 |
| 디렉토리 구조 (WG-first, `RAN{N}/` 하위) | [directory_structure_guide.md](directory_structure_guide.md) | 참조만 |
| 정리 작업 검증 게이트 | 본 문서 §1.1·§6·§7 | [AGENTS.md §5.2](../../../AGENTS.md)에 따라 적용 |

본 문서는 중간 기록물의 위치·보존 조건·정리 검증 기준을 정합니다. AGENTS.md §5.2의 정리 작업은 이 기준을 따릅니다.

## 1. "중간 기록물" 정의

작업 과정에서 생기지만 **그 자체가 코드·데이터·spec·답변 같은 1차 산출물이 아닌** 보조 기록:

- audit / 검증 리포트 (일회성)
- handoff / 세션 인계 노트
- root-cause 분석, 결함 추적
- review 메모, 비교·평가 문서
- snapshot (시점 고정 측정)

### 1.1 일회성 스크립트도 중간 기록물이다

PoC·일회성 마이그레이션·단발 검증용 **스크립트**는 코드처럼 보이지만, 적용이 끝난 순간부터는 1차 산출물이 아니라 과정 기록이다. 수명은 §2 결정 트리의 Q4 와 동일: **기본값 = 작업 종료 시 `git rm`** (git history 가 archive). 단, 삭제 전 3중 게이트를 통과해야 한다:

1. **참조 검사** — docs/스크립트의 실행·입력 의존성을 확인한다 (`check_broken_refs.py`). 필요한 내용은 정본으로 옮기고 소비처를 갱신한다. 역할이 끝난 파일을 안내하는 링크·샘플 목록은 함께 삭제한다.
2. **적용 완료 확인** — 그 스크립트가 만든 변경이 정본(데이터/코드/문서)에 이미 반영·검증되었는가.
3. **이력 보존** — commit 메시지에 무엇이었고 왜 지우는지 기록.

재실행 가치가 남아 있으면(회귀 재현·운영 검증 재현성 등) 보존하되, 그 디렉토리 README 에 **보존 사유를 명시**한다 — 사유 없는 보존은 §2 Q4 위반.

### 1.2 일회성 스크립트의 출력 경로는 스크립트가 스스로 정한다

출력 폴더를 지정하지 않고 상대경로로 결과를 쓰면 현재 작업 폴더에 파일이 생깁니다. 실행 위치가 바뀌어도 정해진 기록 폴더에 저장되도록 출력 경로를 명시하고, 인자나 환경변수가 비어 있으면 실행 전에 확인합니다.

1. 출력 경로는 `Path(__file__).resolve().parent` 처럼 **스크립트 자기 위치** 또는 명시 인자로 정한다. 작업 폴더(`.` · `Path.cwd()` · 맨 파일명)에 기대지 않는다.
2. 출력 경로 인자는 `sys.argv` 를 바꾸기 **전에** 받아 둔다. 시험 대상 모듈을 부르려고 `sys.argv` 를 바꾸는 하네스에서 특히 그렇다.
3. 출력 위치용 환경변수에는 기본값을 두지 않는다. 비어 있으면 멈춘다.
4. 저장소 뿌리에 놓일 수 있는 것은 git 이 추적하는 항목과 `check_directory_policy.py` 의 `ROOT_LOCAL_ENTRIES` 에 사유와 함께 선언된 로컬 자리뿐이다. 검사 8 이 이것을 본다. 도구 호출 직후처럼 루트의 파일 배치만 확인할 때는 `--root-only` 로 이 검사를 실행한다.

## 2. 결정 트리 — 중간 기록물이 생기면 4단계로 판정

별도의 보존 계약이 있는 시점 고정 입력·산출물·실패 기록에는 해당 계약을 먼저 적용한다.
바이트·경로가 고정된 자료는 §3·§5의 동일 파일 재작성 규칙보다 해당 보존 계약을 우선한다.
git history는 Git 추적 파일의 이력이며, `.gitignore` 대상 원본의 보존을 대신하지 않는다.

```
새 중간 기록물 생성
 ├─ Q1. 활성 도구가 재실행하면 자동 재생성되는 출력인가?
 │       예 → logs/<도구>/  (런타임 출력은 gitignore 대상, 날짜=run id 허용)  → 끝
 │
 ├─ Q2. 시점 고정 baseline/snapshot 인가? (회귀 비교에 두고두고 인용)
 │       예 → docs/common/baselines/baseline_snapshot_YYYY-MM-DD.md  → 끝
 │
 ├─ Q3. 향후 실행이 예정된 작업 자료인가? (대기 중인 TODO 묶음)
 │       예 → logs/pending-tasks/<task>-YYYY-MM-DD/  → 끝
 │
 └─ Q4. 그 외 일회성 (audit/handoff/review/root-cause 등)
         기본값 = 휘발: 작업 종료 시 삭제. 추적은 git history + commit 메시지.
         아래 §4 격상 기준을 "명시적으로" 충족할 때만 보존 위치로 격상.
```

핵심: **Q4 가 대부분이며, Q4 의 기본값은 "삭제"다.** "나중에 볼지도 모르니 일단 둔다"는 금지 — 그게 docs/ 난잡화의 원인.

`logs/`의 안내 README 중 `.gitignore`에 명시한 예외는 Git으로 관리한다.
런타임 자료의 위치·수명 안내는 logs README (실행 후 생성·배포 제외: `logs/README.md`)를 따른다.

## 3. 명명 (naming_conventions §7 참조 — 여기서 재정의하지 않음)

판정 후 파일/폴더를 만들 때 이름은 [naming_conventions.md §7](naming_conventions.md)를 따른다. 본 문서 맥락에서 가장 자주 어기는 두 가지만 재확인:

1. **같은 산출물 재작성 = 같은 파일 수정.** `_FINAL` / `_FINAL_FINAL` / `_vN` / `_YYYY-MM-DD` 를 붙여 **새 파일로 쌓지 않는다** (§7.1, §7.3). 최신 파일이 자동으로 final.
2. **날짜 접미사는 §7.2 허용 예외(baseline snapshot / lessons / pending-task 묶음 / `<task>_YYYYMMDD/` run 묶음)에서만.** 그 외 중간 기록물은 파일명에 날짜를 붙여 버전을 구분하지 않는다.

## 4. 격상 기준 (Q4 휘발 기본값을 깨고 보존하려면)

아래 중 하나를 **명시적으로** 충족할 때만 보존. 충족 사유를 commit 메시지(또는 격상 위치 README)에 적는다.

| 가치 | 격상 위치 | 형식 |
|---|---|---|
| 정본 baseline (회귀 비교 인용) | `docs/common/baselines/` | `baseline_snapshot_YYYY-MM-DD.md` |
| 정책·의사결정 기록 (두고두고 근거) | 해당 축 아래 `<area>/` — 전역 `docs/common/`, 구축 `docs/tsg/build/`, 답변 `docs/capability/answer/` | 단일 파일, §7 명명 |
| 자율 개선 cycle 기록 | `docs/capability/answer/flywheel/cycles/cycle-NN-<topic>-YYYY-MM-DD/` | flywheel 규약 |
| 이력만 의미 (인용 X) | (격상 안 함) | git history 에 맡기고 활성 위치 비움 |

"애매하면 보존"이 아니라 **"애매하면 휘발"**. 격상은 위 표에 정확히 들어맞을 때만.

## 5. 수명 (lifecycle)

- **기본 휘발**: Q4 산출물은 작업 종료 시점에 삭제하거나, 처음부터 `logs/`(gitignore)에 둔다. docs/ 로 새 파일을 만들지 않는다.
- **중복 iteration 금지**: 같은 audit/리포트를 다시 돌리면 같은 파일을 덮어쓴다. `v2`/`재검토`/`final` 별도 파일 금지.
- **격상물도 단일화**: 같은 주제 격상 기록은 한 파일에 누적(append/갱신), 날짜별 새 파일 양산 금지 (cycle 기록·baseline snapshot 같이 §4 가 명시한 시점-고정 예외 제외).

## 6. 정리 결과 확인

현재 파일 집합과 §2·§4의 보존 조건을 대조해 정리 대상을 판단한다.
필요한 규칙·수치·근거가 중간 기록에만 있으면 해당 정본에 반영하고,
그 기록을 읽는 문서·도구의 참조를 갱신한 뒤 역할이 끝난 파일을 삭제한다.
특정 원본·경로·해시에 묶인 보존 계약은 §2에 따라 먼저 확인한다.

삭제한 파일에만 적용되던 검사 면제도 함께 정리한다. 정리 후에는 실제 파일과
연결된 검사 결과로 현재 상태를 확인하며, 과거 집계나 삭제 완료 목록을 현황표로 누적하지 않는다.

## 7. 강제 (enforcement) 범위

- [audit_filename_versioning.py](../../../scripts/common/data-integrity/audit_filename_versioning.py)는 `scripts/`의 Python 파일명 끝 `_vN`을 검사한다. 보존 대상으로 등록된 파일은 경로·크기·SHA-256을 함께 대조한다.
- [check_directory_policy.py](../../../scripts/common/data-integrity/check_directory_policy.py) 검사 3은 파일명 끝 `_vN`·`_FINAL` 계열과 `_old`·`_bak`·`.bak`·`~`를 검사한다. 표준 용어와 등록된 예외를 구분하며, 보존 파일의 바이트 대조와 실행 역할 확인은 출력에서 구분한다. 파일명 규칙 준수와 내용·실행 결과는 각각의 검사 근거로 확인한다.
- 같은 도구의 검사 8은 §1.2의 저장소 루트 미등록 파일을 검사한다. `--root-only`로 이 검사만 실행할 수 있다. 다른 검사의 실패와 구분하려면 출력의 검사 8 결과를 확인한다.
- 두 도구는 [통합 실행기](../../../scripts/common/data-integrity/run_all_integrity_checks.py)에 연결되어 있다. 정리 후에는 통합 검사와 기존 baseline 대조를 수행한다. 현재 판정은 실제 파일과 해당 실행 결과를 기준으로 한다.
