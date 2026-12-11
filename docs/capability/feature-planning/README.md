# SPECTRA Feature Planning — 기능 기획 트랙 안내

> **입력** 3GPP feature 키워드 1개 (예: LTM, NR-NTN RACHless)
> **출력** 그 feature 를 구현하려면 어느 레이어에서 무엇을 바꿔야 하는지 정리한 기획 자료 1세트. 모든 내용에 표준 근거가 붙습니다.

이 폴더에는 feature 기획 작업에 쓰는 문서만 둡니다. 다른 작업의 문서 위치는
[기능별 문서 안내](../README.md)를, 폴더 축과 하위 종류의 선언은
[`axis.py`](../../../scripts/common/common/axis.py)의 `FUNCTIONAL_AXES["capability"]`와 `KINDS_BY_PATH["capability"]`를 따릅니다.

이 README 는 트랙의 목표·배치 계약·실행 방법·개선 경로를 안내하고, 자세한 내용은 각 기준 문서로 연결합니다.

새 파일을 만들기 전에는 [§2 배치 계약](#2-배치-계약--무엇을-어디에-두는가)을,
결과물에 대한 지적을 받았으면 [§6 개선 경로](#6-개선-경로--지적을-받았을-때)를 먼저 읽으십시오.

**처음 실행할 때는 [사용자 매뉴얼 7절](../../common/process/internal_user_manual.md#7-feature-기획-시작)을
따르세요.** 설치·데이터·승인 에이전트를 확인하고, 자신의 관심 기능과 새 케이스 ID로
작업팩을 준비합니다. TS 한 개로 연결을 확인한 환경에서는 매뉴얼의 PUSCH 예제를 사용하고,
LTM처럼 여러 규격·회의를 함께 보는 기능은 필요한 업무 범위를 먼저 구축합니다.

이 문서의 Step·게이트·배치 계약은 기능 기획을 운영하거나 확장할 때 참고합니다.
스크립트는 근거와 문서의 틀을 모으며, Claude Code·Codex가 실제 원문을 읽어
`synthesis.json`의 판단을 작성합니다. [기능 확장 절차](../../common/process/internal_agent_workflow.md#7-제공된-예시에서-자신의-기능으로-발전시킨다)는
관심 주제에서 새 속성·관계·추출 규칙·분석 기능으로 이어지는 경로를 안내합니다.

---

## 1. 무엇을 만드는 트랙인가

SPECTRA는 같은 KG·VDB를 활용하는 세 가지 기능을 예시로 제공합니다.
이 트랙은 그중 **기능 기획**을 다룹니다.

| 방식 | 입력 | 출력 | 위치 |
|---|---|---|---|
| 질의응답 | 질문 1개 | 근거와 검토 기록을 갖춘 답변 | `docs/capability/answer/cases/` |
| **feature 기획 (이 폴더)** | **feature 키워드 1개** | **전체 레이어 기획 자료 1세트** | `docs/capability/feature-planning/` |
| 보고서 | 회의·기술·규격 범위 | 선택한 유형의 보고서 | `docs/capability/answer/reports/` |

board 답변은 "이미 대상 조항이 정해진 질문"에 답합니다. 이 트랙은 그 앞 단계를 다룹니다. 무엇을 물어야 할지도 모르는 상태에서, 살펴봐야 할 조항이 어떤 것들인지를 찾아내는 것이 목표입니다. 현장에서 "이런 spec 이 있는지도 몰랐다"고 하는 상황을 없애는 것입니다.

현장의 요구는 작업 순서에 따라 세 가지로 나뉘고, 각각 따로 결과물을 냅니다.

- **M1. Radar — 무엇을 볼 것인가.** 회의에서 다루는 주제 가운데 반드시 해야 하는 것과 검토가 필요한 것을 구분합니다. 기준은 Work Item 코드이고, 지표 후보는 기고 수 추이 · 추진 회사 구성 · 관련 WG 수 · 적합성 시험 반영 여부입니다. 결과물은 feature 후보 점수표입니다.
- **M2. Requirements — 표준에 따르면 무엇을 구현해야 하는가.** Design 문서가 아니라 Software Specification 을 쓰는 데 필요한 자료입니다. 레이어별로 흩어진 spec 목록, 레이어 사이의 메시지 흐름(RRC / MAC CE / DCI / F1AP·XnAP), UE capability 항목, RF/RRM 요구값과 적합성 시험 케이스를 표준 근거와 함께 모읍니다. 결과물은 요구사항 지도와 근거 목록입니다.
- **M3. Impact — 우리 구조에 어떤 영향이 있는가.** 영향은 코드를 얼마나 바꿔야 하는가, 검증할 수 있는가, 표준과 맞출 수 있는가로 봅니다. 어느 CR 이 어느 spec 의 어느 절을 바꾸는지까지는 표준 정보로 알 수 있지만, 그 절이 우리 코드의 어느 모듈에 해당하는지는 SPECTRA 가 가진 자료 밖입니다(§5).

지금 파이프라인은 **M2와 M3의 표준 근거를 회수·연결하고 기획 자료의 틀을 생성**합니다. 합성 주체가 회수 원문을 읽어 `synthesis.json`에 요구사항·구현 판단을 기록하면 렌더러가 이를 본문에 반영합니다. M1은 WI 코드로 후보를 연결하는 단계이며, 후보 점수표는 후속 작성 대상입니다.

---

## 2. 배치 계약 — 무엇을 어디에 두는가

이 폴더 최상위에는 **이 README 와 폴더 세 개만** 둡니다.

| 위치 | 내용 | 기준 문서 |
|---|---|---|
| `README.md` | 이 문서. 트랙 전체를 안내하고, 자세한 내용은 각 기준 문서로 연결합니다 | — |
| `steps/` | 파이프라인 단계별 절차와 지켜야 할 규칙 · 전체 절차 문서 · 용어 정의 · 스크립트가 읽는 설정 파일 | [`steps/process.md`](steps/process.md) |
| `cases/` | 결과물. feature 1개 = 케이스 폴더 1개 | `cases/<FEATURE>_probe/README.md` |
| `flywheel/` | 개선 작업 기록 — 받은 지적 · 개선 주기별 기록 · 교훈 · 현황 진단 | [`flywheel/process/improvement_loop.md`](flywheel/process/improvement_loop.md) |

만든 파일을 어디에 둘지는 아래 표로 정합니다. 표에 없는 종류의 파일이 생기면 **위치를 임의로 정하지 말고 이 표부터 고칩니다.**

| 만든 것 | 두는 위치 |
|---|---|
| 케이스 결과물(§4 의 기본 4개 파일과 함께 만들어지는 파일) | `cases/<FEATURE>_probe/` |
| 케이스가 무엇을 조사했고 무엇을 냈는가 | `cases/<FEATURE>_probe/README.md` |
| 케이스를 보는 웹 화면(그 자체로 열리는 HTML) | `cases/<FEATURE>_probe/ui/` — 그 케이스를 보는 화면이므로 케이스와 함께 두고 함께 지웁니다 |
| 여러 케이스를 한 화면에서 고르는 목록 | `cases/index.html` |
| 단계별 절차 · 규칙 문서 | `steps/step_N_*.md` |
| 파이프라인 전체 절차 · 검사 항목 표 | `steps/process.md` |
| 사람이 읽는 용어 정의 | `steps/glossary.md` |
| 스크립트가 읽는 설정(레이어 축 · 컬렉션 규칙 · 근거 기록 규칙 · 독자용 표기) | `steps/layer_axis_map.yaml` |
| 결과물 본문의 한국어 표기마다 그대로 써도 되는 말인지 판정해 둔 단어 목록 | `steps/translation_lexicon.yaml` |
| 받은 지적 원문 · 근본 원인 · 개선 주기 기록 | `flywheel/cycles/fp-cycle-NN/` |
| 교훈(규칙 · 패턴 · 처방 · 통계 · 규칙 목록) | `flywheel/lessons/*.yaml` |
| 개선 절차 | `flywheel/process/improvement_loop.md` |
| 트랙 현황 진단(되는 것 / 부족한 것 / 사내 입력이 필요한 것) | `flywheel/audits/current_state_assessment.md` |
| 다시 만들 수 있는 중간 결과 | `logs/capability/feature-planning/` — 이 폴더 밖이며 git 으로 관리하지 않습니다 |
| 한 번 쓰고 마는 메모 | 두지 않습니다. 남길 내용이면 위 위치 중 하나에 둡니다 |

최상위에 파일이 하나씩 늘어날 때는 눈에 잘 띄지 않지만, 몇 번 개선을 거치고 나면 어느 것이 기준 문서이고 어느 것이 그때의 메모인지 이름만으로 구분할 수 없게 됩니다. 그래서 이 규칙은 문서로만 두지 않고 **스크립트로 검사합니다.** [`check_feature_docs_layout.py`](../../../scripts/capability/feature-planning/check_feature_docs_layout.py) 가 위 첫 번째 표를 읽어 실제 폴더와 양쪽으로 대조합니다. 표에 없는 것이 폴더에 있으면 `layout.root_undeclared`, 표에 있는 것이 폴더에 없으면 `layout.declaration_resolves` 로 FAIL 입니다. 새 위치를 만들려면 표부터 고쳐야 하므로, 파일 위치가 습관이 아니라 결정에 따라 정해집니다.

파이프라인 코드는 이 폴더가 아니라 [`scripts/capability/feature-planning/`](../../../scripts/capability/feature-planning/) 에 있습니다. RAN1~5 데이터를 모두 쓰는 공통 도구이므로 WG 별 폴더 규칙(`{tree}/RAN/formal/RAN{N}/`)을 따르지 않습니다. 이름은 [`naming_conventions.md`](../../common/standards/naming_conventions.md)를 따릅니다. 폴더는 kebab-case, 문서는 snake_case, 3GPP 약어는 대문자입니다. 파일 이름에 날짜 · 버전 · `_FINAL` 을 붙이지 않고, 버전은 `__version__` · docstring 의 Changelog · git history 로 관리합니다.

---

위 표가 다루는 범위는 **이 폴더 안**입니다. 이 트랙은 이 폴더 밖에도 파일을 만듭니다. 단계별 중간 결과는 `logs/capability/feature-planning/` 에, 검사 스크립트와 파이프라인 모듈은 `scripts/capability/feature-planning/` 에 쌓입니다. 그 두 폴더의 규칙은 [§10](#10-부산물-트리-계약--이-폴더-밖에-쌓이는-두-폴더) 에 있습니다.

## 3. 파이프라인 — Step 0~6

케이스 하나는 아래 여덟 단계를 거쳐 만들어집니다. 각 단계는 **따로 실행되는 프로세스**이고, 단계 사이에는 각 단계가 남긴 로그 파일로만 데이터를 넘깁니다. 그래서 중간에 멈춘 단계부터 `--resume-step` 하나로 다시 시작할 수 있습니다.

| Step | 모듈 | 하는 일 |
|---|---|---|
| 0 | `feature_resolve.py` | feature 키워드를 해석하고 Work Item 에 연결해 release 범위를 정합니다 |
| 1 | `layer_sweep.py` | 선언된 레이어·spec 범위에서 건수 조사(census)와 어휘·의미검색 결과를 기록합니다 |
| 2 | `cross_layer_join.py` | 찾은 규정들을 레이어 사이 메시지 흐름으로 연결합니다 |
| 3 | `wi_activity.py` | Work Item 의 기고 · CR 수를 시간 순으로 집계합니다 |
| 4 | `study_web.py` | TR · Tdoc 에서 결정 경위와 미결 사항을 찾고, SPECTRA 자료 밖 근거가 필요한 항목 목록을 냅니다 |
| 5a | `bounds_probe.py` | 본문에 쓸 제약값 · 경계값을 corpus 에서 다시 확인합니다 |
| 5b | `definition_sites.py` | RRC IE · MAC CE 같은 제어 메시지 이름이 정의된 절을 corpus 에서 찾습니다 |
| 6 | `synthesize.py` | 케이스 결과물을 만듭니다(§4) |

아래는 새 케이스를 만드는 예시입니다. `CASE_ID`와 `CASE_DIR`을 자신의 케이스에 맞게 지정하고, 기존 케이스를 사용할 때는 해당 폴더를 지정합니다.

```bash
CASE_ID='my_feature_probe'
CASE_DIR="docs/capability/feature-planning/cases/$CASE_ID"
python3 scripts/capability/feature-planning/run_case.py \
    --feature LTM --case-id "$CASE_ID" \
    --case-dir "$CASE_DIR"
```

- `CASE_ID`는 `retrieval_log.json`의 `case_id` 값으로, 비어 있지 않은 단일 경로 성분입니다. 케이스 디렉토리는 `--case-dir` 또는 유일한 `case_id` 선언으로 찾습니다. 서로 다른 디렉토리의 같은 식별자 선언은 먼저 해소한 뒤 실행합니다.
- `--resume-step N`은 N 단계부터, `--stop-step N`은 N 단계까지 실행합니다. 재개는 저장된 Step 0의 feature를 이어 사용합니다. 새 feature 입력은 Step 0부터 실행합니다. 각 단계의 성공은 이번 실행의 산출물 갱신으로 확인하며, Step 6은 기본 네 파일의 존재와 크기를 확인합니다.
- `--close`는 기본 네 파일과 합성 대기 표시를 확인한 뒤 본문(`01_feature_plan.md`)의 SHA-256을 `retrieval_log.json`에 기록합니다. 원문 의미 판정과 독립 검토는 해당 검사·검토 기록으로 연결합니다.
- **케이스 폴더는 파이프라인이 임의로 정하지 않습니다.** `case_id` 를 선언한 `retrieval_log.json` 이 있는 폴더를 찾고, 찾지 못하면 예전 방식대로 `cases/<case_id>/` 를 쓰면서 그 사실을 `[NOTE]` 로 알립니다. 케이스를 처음 실행할 때는 아직 선언이 없으므로 `--case-dir` 로 폴더를 지정해야 합니다.
- **웹 검색은 파이프라인이 하지 않습니다.** Step 4 가 자료 밖 근거가 필요한 항목 목록을 내면, 작업 세션이 직접 웹에서 찾아 `step4_web_intake.json` 으로 넣고 Step 4 를 다시 실행합니다. 웹 근거를 보충하지 않아도 케이스는 완료되며, 그 항목은 본문에 미결로 남습니다.

단계별 규칙 전체는 [`steps/step_0_feature_resolution.md`](steps/step_0_feature_resolution.md) ~ [`steps/step_5_synthesis.md`](steps/step_5_synthesis.md), 전체 절차는 [`steps/process.md`](steps/process.md) 에 있습니다. 레이어 축 · 컬렉션 규칙 · 근거 기록 규칙 · 독자용 표기는 스크립트가 읽는 [`steps/layer_axis_map.yaml`](steps/layer_axis_map.yaml) 에 있고, 같은 내용을 사람이 읽도록 풀어 쓴 것이 [`steps/glossary.md`](steps/glossary.md) 입니다(둘이 다르면 YAML 이 기준입니다).

---

## 4. 산출물 계약

feature 1개 = 케이스 폴더 1개입니다. 다시 생성할 때마다 케이스 안에 새 폴더를 만들지 않습니다. 폴더 이름에
판 번호 같은 이력이 들어가면, 그 이름을 읽는 모든 코드가 이력에 따라 함께 바뀌어야 하기 때문입니다.

케이스 폴더의 기본 파일은 아래 4개입니다.

```
cases/<FEATURE>_probe/
├── 00_feature_scope.md    ← feature 정의 · 연결된 WI · release 범위 · SPECTRA 자료 범위
├── 01_feature_plan.md     ← 기획 본문 (역할별 장 · 절차 종류 · 레이어별 요구사항 · 레이어 간 메시지 흐름 · 구현 전제 · CR 영향)
├── 02_evidence_ledger.md  ← 주장별 근거 목록 (주장 1건 = chunkId + 원문 인용)
└── retrieval_log.json     ← 실제 파이프라인을 거쳤다는 기록 (형식은 steps/process.md §3.1)
```

같은 폴더에는 다음 파일도 있습니다.

| 파일 | 만드는 주체 | 내용 |
|---|---|---|
| `synthesis.json` | 작업 세션이 작성 | 본문 서술의 입력. `synthesize.py` 가 이 값을 본문의 빈 자리에 채워 넣습니다. 본문을 고칠 때는 이 파일을 고친 뒤 다시 만듭니다 |
| `01_feature_plan/` | `synthesize.py` 가 부르는 `plan_split.py` | `01_feature_plan.md` 를 제목 단위로 잘라 둔 읽기용 파일. 순서대로 이어 붙이면 원본과 같은 텍스트가 되고(두 쪽을 UTF-8 로 읽은 문자열로 비교하므로 CRLF 와 LF 차이는 보지 않습니다), `check_feature_reader_contract.py` 가 이를 검사합니다 |
| `ui/` | `build_feature_ui.py` (따로 실행) | 케이스를 보는 웹 화면. 같은 스크립트가 여러 케이스 목록인 `cases/index.html` 도 만듭니다 |
| `README.md` | 작업 세션이 작성 | 케이스가 무엇을 조사했고 무엇을 냈는가 |

- `01_feature_plan.md` 는 **먼저 역할(단말 / 망)로 장을 나누고**, 장 안에서 레이어 담당자가 자기 부분만 따로 읽을 수 있도록 레이어별 소절로 나눕니다. 검색은 레이어 단위로 하지만 문서는 역할 단위로 먼저 나눕니다. 검색 순서를 그대로 목차로 쓰면 문서가 만드는 쪽 편의대로 구성되어, 독자가 문단마다 자기 담당인지 아닌지 가려내야 하기 때문입니다.
- 각 레이어 소절 첫머리에는 근거 상태를 **독자용 표기**로 적습니다. 표기는 `steps/layer_axis_map.yaml` 의 `audience_vocabulary.verdict_surface` 가 정합니다(찾았으면 `표준 근거 있음`, 못 찾았으면 `근거 못 찾음 — ` 뒤에 못 찾은 사정을 붙이고, 찾은 근거가 대상 표준의 규범 본문 밖에만 있으면 `규범 본문 근거 못 찾음 — …`). 스크립트가 쓰는 판정 값(`recovered` / `absent` / `out_of_corpus` / `inconclusive`)은 `retrieval_log.json` 에만 남습니다.
- `retrieval_log.json` 의 모든 검색 결과에는 `disposition`(`used` / `dropped`)과 그 이유가 붙습니다. 찾아 놓고 이유 없이 버린 결과가 있으면 blocking FAIL 입니다.
- **결과물의 수정은 입력을 고친 뒤 재생성하는 방법으로 반영합니다.** `synthesis.json`의 판단과 해당 Step의 검색 입력을 갱신하고, 본문·범위·원장을 함께 다시 만듭니다. 자신의 케이스·중간 검색 기록은 **재생성 전에 로컬 백업**으로 보존하세요. [백업 안내 1절](../../common/process/internal_backup_guide.md#1-무엇을-함께-보관하는가)에 따라 소스 판본·설정·원문·DB와 같은 시점으로 연결하고, 실행 중인 케이스 폴더에는 현재 결과 한 벌을 둡니다. 개인 산출물은 배포 Git의 코드 이력과 따로 보관합니다.

---

## 5. 답할 수 있는 범위 — corpus 안과 밖

이 트랙에서 답변 범위를 잘못 판단하기 쉬운 부분입니다.

| 구분 | 내용 | SPECTRA 가 답할 수 있는가 |
|---|---|---|
| 표준 정보 | 어느 spec 의 어느 절이 무엇을 규정하는가, 어느 CR 이 무엇을 바꾸는가, 누가 추진하는가 | **가능** — Qdrant · Neo4j 에 적재된 자료 안 |
| 사내 정보 | 그 절이 우리 SW 구조의 어느 모듈에 해당하는가, 담당자가 누구인가, 코드를 얼마나 바꿔야 하는가 | **불가능** — 적재된 자료 밖 |

사내 정보는 **사용자가 따로 제공하는 입력**으로 분리합니다. 표준 정보 결과물을 사내 모듈 목록과 연결해야 M3 영향 분석이 완성되고, 그 목록이 없으면 M3 는 표준 정보까지만 내고 멈춥니다. 이 경계를 흐려 추측으로 채우는 것은 AGENTS.md §0.5 위반입니다.

---

## 6. 개선 경로 — 지적을 받았을 때

지적을 받았을 때 무엇을 고쳐야 제대로 고친 것인지를 정합니다. 절차 전체는 [`flywheel/process/improvement_loop.md`](flywheel/process/improvement_loop.md), 그 절차에서 쓰는 규칙 · 패턴 · 처방은 [`flywheel/lessons/`](flywheel/lessons/) 에 있습니다. 이 트랙에서 항상 지키는 원칙은 세 가지입니다.

1. **규칙을 정하면 그 규칙을 검사하는 스크립트도 함께 만듭니다.** 문서에 "이렇게 한다"고만 적으면 다음 개선 주기에 같은 문제가 다시 생깁니다. 규칙을 하나 정하면, 그 규칙을 어기는 입력에서 실제로 FAIL 을 내는 검사 항목을 같은 주기에 추가합니다.
2. **지적받은 한 곳만 고치지 않고 같은 종류의 문제를 모두 찾습니다.** 지적받은 곳을 고친 뒤 그 문제에 이름을 붙이고, 같은 문제가 있을 수 있는 다른 곳에도 같은 검사를 돌립니다. 한 곳만 고치면 같은 문제가 다른 곳에서 다시 나옵니다.
3. **결과물은 다시 생성하는 방법으로만 고칩니다.** 지적은 새 입력이 되고, 고친 결과는 다시 생성한 결과물입니다(§4).

검사 스크립트의 결과는 검사 항목 단위로 나옵니다. 출력에 `[FAIL] blocking <검사 스크립트>/<검사 항목>` 형식으로 이름이 찍히므로, 지적을 받았을 때 어느 규칙이 깨졌는지 항목 이름으로 바로 찾을 수 있습니다.

**검사 스크립트 목록은 여기에 다시 적지 않습니다**(§7 과 같은 이유입니다). 어떤 검사 스크립트가 몇 개 있고 각각 무엇을 검사하는지는
[`steps/process.md`](steps/process.md) §4 의 표가 기준입니다. 그 표가 코드가 실제로 내는 검사 항목 이름과 일치하는지는
`check_feature_flywheel_store.py` 의 `contract.gate_rows_documented` 가 양쪽으로 검사합니다. 이 문서에 목록을 손으로
옮겨 두면 검사 스크립트가 늘어날 때마다 뒤처지고, 뒤처진 목록이 "이것이 전부"인 것처럼 읽히게 됩니다.

대신 여기에는 **이름 규칙**만 적습니다.

- 케이스 검사 스크립트 파일은 `scripts/capability/feature-planning/check_feature_<이름>.py` 입니다.
- 그 스크립트가 내는 blocking 표시는 `FEATURE-<이름>` 이고, `<이름>` 은 파일 이름 뒷부분을 대문자로 바꾸고
  `_` 를 `-` 로 바꾼 것입니다(`check_feature_span_provenance.py` → `FEATURE-SPAN-PROVENANCE`).
- 케이스 하나를 종합 점검하는 감사 스크립트만 이 규칙에서 벗어납니다. `audit_feature_plan.py` 는 `FEATURE-PLAN-AUDIT` 을 냅니다.
- 검사 스크립트가 제대로 FAIL 을 내는지 시험하는 **시험 스크립트**는 같은 폴더의 `test_*.py` 입니다. 어느 시험
  스크립트가 어느 검사 스크립트를 시험하는지는 그 시험 스크립트가 import 하는 모듈로 알 수 있으므로, 짝 목록을
  여기 두지 않습니다. 검사 스크립트 하나의 시험 스크립트를 찾으려면
  `rg -l -F 'check_feature_<이름>' scripts/capability/feature-planning/ -g 'test_*.py'` 를 실행합니다.

**`test_*.py`는 직접 실행하는 시험 스크립트로 보존합니다.** 다른 모듈의 참조 수만으로 삭제 대상을
정하지 않습니다. 시험 스크립트는 검사 스크립트가 잘못된 입력에서 실제로 FAIL을 내는지 확인하며,
해당 시험을 수행한 기록을 검사 스크립트의 PASS 결과와 함께 확인합니다.

검사 스크립트별 검사 항목과 각 항목의 FAIL 조건 전체는 [`steps/process.md`](steps/process.md) §4.1 에 있습니다. **검사 스크립트를 고칠 때는 그 표도 같은 개선 주기에 함께 고칩니다.** 코드가 내는 항목과 문서에 적힌 항목이 같은지는 `check_feature_flywheel_store.py` 의 `contract.gate_rows_documented` 가 검사합니다.

케이스 검사 스크립트는 기본적으로 `cases/` 아래 케이스 전체를 검사하고, 케이스 하나만 보려면 `--case-dir` 로 폴더를 지정합니다. `cases/` 에는 지난 판을 남겨 두지 않으므로 전체 검사가 PASS 여야 정상이고, FAIL 이 나면 현재 케이스에 문제가 있다는 뜻입니다.

아래 예시의 `CASE_DIR`은 이미 생성한 케이스 폴더로 바꿉니다.

```bash
CASE_DIR='docs/capability/feature-planning/cases/my_feature_probe'
python3 scripts/capability/feature-planning/check_feature_layer_coverage.py \
    --case-dir "$CASE_DIR"
```

---

## 7. 지금 어디까지 왔는가

이 절은 **상태를 확인할 위치**를 안내합니다. 케이스 수와 교훈 수는 아래 실행 기록과 검사 결과에서 확인합니다.

자신의 새 케이스와 로컬 실행 기록에서 현재 진행 상태를 확인합니다.
배포본에 보존한 교훈·측정값은 개발 당시 기록이며, 개발 원본의 업무 케이스와 주기별 본문은 배포에서 제외합니다.

| 알고 싶은 것 | 볼 곳 |
|---|---|
| 어떤 feature 를 어디까지 진행했는가 | `cases/<FEATURE>_probe/README.md` |
| 자신의 개선 주기에서 무엇을 고치고 있는가 | 직접 실행한 `flywheel/cycles/fp-cycle-NN/`의 피드백·원인·수정 기록. 준비 방법은 [운영 도구 안내](../../../scripts/capability/feature-planning/README.md) |
| 규칙 · 패턴 · 처방과 기존 개발 주기의 누적 기록 | `flywheel/lessons/stats.yaml`과 검사 결과. 새 PC의 실행 완료는 해당 케이스의 실제 기록으로 확인합니다 |
| 현재 작업의 자료 범위와 사내 입력 | 케이스의 `00_feature_scope.md`와 이 문서 §5. 설계 배경은 `flywheel/audits/current_state_assessment.md`의 개발 착수 시점 기록 |
| 세션이 끊겼을 때 이어서 할 곳 | 케이스의 `retrieval_log.json`·`synthesis.json`, 해당 `case_id`의 중간 로그와 작업팩. [작업 재개 안내](../../common/process/internal_agent_workflow.md#6-범위-변경실패다음-세션을-연결한다)에서 입력·마지막 성공 단계·다음 작업을 연결합니다 |

개선 주기를 마치면 `defect-fix-log.md` 를 쓰고, 케이스 README 에 이번 주기에 무엇을 반영했는지 한 줄 적고, 그 주기에 바뀐 규칙이 이 문서의 §2 · §6 에 영향을 주는지 확인합니다.

---

## 8. 설계 근거와 조회 범위

[조회 구조와 설계 근거](flywheel/audits/current_state_assessment.md)는 레이어 회수, WI 활동 집계, CR 영향 분석과 사내 입력의 연결을 설명합니다.
현재 케이스의 자료 범위·조회 시점·건수·커버리지는 해당 실행 결과로 확인합니다.

- 축별 회수는 [Step 1](steps/step_1_layer_sweep.md)의 질의·census 절차와 `layer_axis_map.yaml` 설정을 따릅니다.
- WI 활동과 CR 영향은 [Step 3](steps/step_3_wi_activity.md)의 모집단·distinct 키·커버리지 정의를 사용합니다.
- 문서 종류와 규범 근거는 확인한 원문 범위에 맞게 구분합니다.
- 기능 기획 산출물의 검사는 [전체 절차](steps/process.md) §4를 따릅니다.

---

## 9. 관련 기준 문서

- [`spec_chapter_map.yaml`](../../tsg/build/standards/spec_chapter_map.yaml) — spec ↔ WG ↔ 역할 대응표 (레이어 지도의 바탕)
- [`spec_registry.py`](../../../scripts/capability/answer/answer_pipeline/spec_registry.py) — 위 YAML 을 읽는 함수
- [`feature_catalog.yaml`](../../../ontology/config/feature_catalog.yaml) — feature 키워드의 출발점. 현재 검증 상태는 파일의 `curation_metadata.validation_status`와 근거 기록으로 확인하며, Work Item 연결은 Step 0에서 실제 로컬 KG와 다시 대조합니다. 항목 확장은 [카탈로그 안내](../../../ontology/config/FEATURE_CATALOG_README.md)를 따릅니다
- [`system_prompt.md`](../../../scripts/capability/answer/answer_pipeline/system_prompt.md) — 답변 작성 규칙 (근거를 붙이고 과장하지 않는다는 규칙을 이 트랙도 따릅니다)
- [답변 트랙의 개선 기록](../answer/flywheel/) — 결함 → 규칙 → 검사. 번호는 따로 매기며, 이 트랙의 항목에는 `FP-` 를 붙입니다
- CP_SW_team Q&A 케이스 (개발 원본의 역사·참고 자료, 배포 제외: `docs/capability/answer/cases/CP_SW_team`) — LTM 관련 기존 Q&A 케이스(case_010, case_011)와 NTN RACHless 케이스(case_013)

---

## 10. 부산물 트리 계약 — 이 폴더 밖에 쌓이는 두 폴더

§2는 이 문서 폴더의 배치를 정합니다. 파이프라인 코드와 실행 중간 결과는 아래 두 표로 관리하며, [`check_feature_byproduct_layout.py`](../../../scripts/capability/feature-planning/check_feature_byproduct_layout.py)가 선언된 패턴과 실제 폴더를 대조합니다. 이 절은 기능 기획 도구를 운영·확장하는 담당자의 관리 기준입니다.

<details>
<summary>배치 검사를 도입한 기존 사례</summary>

삭제한 케이스 판본의 로그 332 MB가 남아 현재 케이스의 로그와 구분하기 어려웠던 사례를 계기로 검사 범위를 코드·로그 폴더까지 확대했습니다. 당시 기록은 `flywheel/cycles/fp-cycle-07/evolution-validation.md` (개발 원본의 역사·참고 자료, 배포 제외: `docs/capability/feature-planning/flywheel/cycles/fp-cycle-07/evolution-validation.md`) §11에 있습니다.

</details>

아래 두 표는 읽는 방법이 같습니다. **첫 칸의 백틱 = 파일 · 폴더 이름 패턴**(끝의 `/` 는 폴더, `*` 는 fnmatch 와일드카드), **마지막 칸의 백틱 = 검사 스크립트가 그 패턴을 판정할 때 읽는 파일**입니다. 읽을 파일을 검사 스크립트 안에 따로 적어 두면, 둘이 달라졌을 때 "스크립트가 파일을 못 읽었다"와 "그런 것이 없다"를 구분할 수 없게 됩니다. 그래서 이 표에만 적습니다.

### 10.1 로그 트리 — `logs/capability/feature-planning/`

| 이름 패턴 | 내용 | 판정할 때 읽는 파일 |
|---|---|---|
| `<case_id>/` | 케이스 하나가 Step 0~6 에서 남긴 중간 결과. 폴더 이름은 그 케이스가 선언한 이름 그대로입니다 | `cases/<case_id>/retrieval_log.json` 의 `case_id` |
| `fp-span-gate-fixture-*/` | 시험 스크립트가 검사 스크립트를 시험하려고 잠시 만들었다가 끝날 때 지우는 임시 폴더 | [`scripts/capability/feature-planning/test_span_provenance_gate.py`](../../../scripts/capability/feature-planning/test_span_provenance_gate.py) |

이 폴더는 **한 단계뿐입니다.** 파이프라인은 `logs/capability/feature-planning/<case_id>/` 한 단계에만 쓰고 그 위치에서만 읽습니다(`planning_common.py` 의 `log_dir` · `log_dir_ro`). 어떤 이름이 올바른 `case_id` 인지는 이 문서가 따로 정하지 않고, 케이스 폴더의 `retrieval_log.json` 이 정합니다. 이름을 두 곳에서 따로 관리하면 언젠가 서로 달라지므로, 기준은 한 곳에만 둡니다.

검사는 **한 방향만** 합니다. 로그 폴더에 있는 이름을 어느 `retrieval_log.json` 도 선언하지 않았으면 FAIL(`logs.case_id_declared`)입니다. 반대로 선언된 케이스의 로그가 없는 것은 FAIL 이 아닙니다. 로그는 git 으로 관리하지 않고 다시 만들 수 있으므로, 없다고 해서 문제가 되지 않기 때문입니다.

표의 두 번째 행은 **케이스가 아닙니다.** 시험 대상 검사 스크립트가 로그 폴더 위치를 저장소 루트 기준으로 정하기 때문에, 시험 스크립트는 시험용 폴더를 임시 디렉토리에 만들 수 없습니다. 그래서 실제 로그 폴더 안에 잠깐 만들었다가 지웁니다. 이 폴더는 케이스 선언으로 허용할 방법이 없으므로 **이름 패턴 하나를 표에 적어** 허용합니다. 검사를 끄는 것이 아니라 코드 폴더 쪽(§10.2)과 같은 방식으로 선언하는 것이며, 허용 범위도 좁습니다. 이 패턴에 맞지 않는 선언되지 않은 폴더는 여전히 FAIL 이고, 이 행을 표에서 지우면 시험용 폴더도 바로 FAIL 이 됩니다(두 경우 모두 `test_byproduct_layout_gate.py` 가 확인합니다).

같은 이유로 로그 폴더 자체가 없으면 FAIL 이 아니라 **SKIP** 입니다(`artifact.logs_root`). 로그는 Git으로 관리하지 않으므로 새로 받은 저장소에는 없을 수 있습니다. 다만 SKIP 은 통과가 아니라 **이번 실행에서 로그 폴더를 검사하지 않았다**는 뜻입니다. 그 위치에 폴더가 아닌 파일이 있으면 SKIP 이 아니라 FAIL 입니다.

### 10.2 코드 트리 — `scripts/capability/feature-planning/`

| 이름 패턴 | 내용 | 판정할 때 읽는 파일 |
|---|---|---|
| `check_feature_*.py` | 검사 스크립트. 케이스 하나 또는 폴더 전체를 검사하고, blocking FAIL 이 있으면 exit 1 | [`scripts/common/data-integrity/run_all_integrity_checks.py`](../../../scripts/common/data-integrity/run_all_integrity_checks.py) |
| `test_*.py` | 시험 스크립트. 검사 스크립트가 잘못된 입력에서 실제로 FAIL 을 내는지 시험합니다 | — (검사 조건이 없습니다. 아래 설명 참고) |
| `*.py` | 파이프라인 모듈. 검사 스크립트도 시험 스크립트도 아닌 나머지 전부 | — (조건은 `scripts.module_reachable` 이 검사합니다) |
| `README.md` | 역할별 주요 도구와 사용 진입점 안내 | — (따로 검사하지 않습니다. 전체 파일 목록은 `ls -1` 로 확인합니다) |
| `__pycache__/` | 파이썬이 만드는 바이트코드 캐시. git 으로 관리하지 않습니다 | — |

패턴마다 조건이 다릅니다.

**검사 스크립트는 실행 목록에 등록되어 있어야 합니다**(`scripts.gate_registered`). `run_all_integrity_checks.py`에 등록된 검사만 전체 검사 실행에 포함됩니다. 따라서 파일 존재와 별도로 실행 목록 등록 여부를 확인합니다.

**시험 스크립트는 직접 실행하여 검사기의 실패 처리를 확인합니다.** §6의 `test_*.py`는 `scripts.module_reachable` 검사에서 제외하며, 참조가 0건이어도 유지합니다.

**나머지 모듈은 사용 경로가 확인되어야 합니다**(`scripts.module_reachable`). 같은 폴더의 다른 모듈이 import 하거나, 직접 실행할 수 있도록 `__main__` 블록을 갖고 있어야 합니다. 둘 다 없는 모듈은 이 검사에서 FAIL입니다.

**코드 폴더의 [`README.md`](../../../scripts/capability/feature-planning/README.md)는 역할별 주요 도구 안내입니다.** 파이프라인·공용 모듈·웹 뷰·운영 도구·검사의 진입점을 설명하며, 전체 파일 목록은 실제 폴더에서 확인합니다. 이 문서는 트랙의 배치·산출물 계약을, 코드 폴더의 README는 도구의 역할과 사용법을 안내합니다.

**그 밖의 것은 이 폴더에 두지 않습니다**(`scripts.entry_declared`). 위 다섯 패턴에 맞지 않는 것, 즉 `README.md` 이외의 `.md`, 중간 결과 `.json`, 하위 폴더가 맨 위에 있으면 FAIL 입니다. 남길 문서는 §2 의 배치 계약이 정한 위치로, 다시 만들 수 있는 결과는 §10.1 의 로그 폴더로 옮깁니다.

새 패턴이 필요하면 **표부터 고칩니다.** 허용할 이름 패턴과 용도, 검사 조건을 함께 기록합니다.
