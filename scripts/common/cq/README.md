# scripts/common/cq/ — CQ 생성 · 실행 도구

CQ(검증 질문)를 만들고 실행해 적재된 그래프의 정합성과 기준값 변화를 확인하는 도구다.

하위 폴더는 둘이다. `data-quality/` 는 적재된 그래프가 항상 만족해야 하는 조건을 CQ 로 만들어 회귀를
감지하고, `workflow/` 는 사람이 설계한 워크플로우 CQ 를 실행하고 검증한다.

## A. 실행기 — 어떤 CQ 가 실행되는지의 기준

| 파일 | 하는 일 |
|---|---|
| `data-quality/run_all.py` | 정해진 tier 의 후보 CQ 를 모두 한 번에 실행해 PASS / NO_DATA / FAIL 로 나누고, 결과를 `logs/common/cq-data-quality/last_run_results.json` 에 저장한다. FAIL 이나 NO_DATA 가 하나라도 있거나 실행한 CQ 가 0건이면 **종료 코드 1** 로 끝난다 |

실행할 tier는 `run_all.py`의 `CANDIDATE_TIERS`에서 관리한다. 기준값 변동 검사
`scripts/common/data-integrity/detect_baseline_drift.py` 도 이 목록을 그대로 가져다 쓴다.

## B. 후보 생성기 — 남겨 두는 이유

후보 데이터셋은 Git 추적 대상에서 제외한 `logs/`에 생성한다. 각 tier의 생성기는
문항 정의와 기준선 근거를 보존하며, 로컬 데이터셋을 다시 구성하고 변경 원인을 확인할 때 사용한다.

| 파일 | 만드는 것 · 하는 일 |
|---|---|
| `data-quality/emitted_gates.py` | 네 생성기가 함께 쓰는 대조·쓰기. 문항 배열과 ID 유일성을 먼저 확인하고, 리터럴의 CQ와 디스크 파일을 양방향으로 대조한다. Cypher·typed 평가 선언 변경과 디스크 전용 CQ의 삭제는 `--rebaseline`으로 명시하며, 사람이 남긴 `baseline_note`를 보존한다. 입력 구조가 모호하면 전체 쓰기에 앞서 진단을 반환한다 |
| `data-quality/test_emitted_gates.py` | 임시 후보 파일로 중복 ID·모호한 입력의 쓰기 전 중단과 정상 생성의 근거 보존을 검사한다 |
| `data-quality/generate_candidates.py` | tier 1 회귀 감지 후보. 수치 기준값은 실제 DB와 대조하며, RAN1 orphan은 공유 참조 무결성 평가자로 검증한다. 차단 사유가 없을 때 디스크 대조로 넘어간다. `--verify-only`가 `run_all_integrity_checks.py`의 `dq_baseline_generator` 단계다 |
| `data-quality/generate_tier2.py` | tier 2 schema 활용도 후보. 재고정한 기준선의 근거는 `NOTES` 에 둔다 |
| `data-quality/generate_tier3.py` | tier 3 — Phase-6 보충 적재(backfill)가 임시로 만든, 아무 데도 연결되지 않은 Tdoc 노드가 0건인지 · backfill 표시 Tdoc 수 · recovery 마커가 남아 있는지 확인하는 후보. 재고정 근거는 `NOTES` 에 둔다 |
| `data-quality/generate_tier4.py` | tier 4 — 식별자 필드 누락 · Meeting orphan · Meeting id 결손과 비표준 접두를 검사한다. backfill orphan은 RAN1에서 공유 참조 무결성 계약으로, 다른 WG에서는 기존 0건 gate로 판정한다 |
| `data-quality/reference_integrity.py` | RAN1 두 orphan 문항의 typed 평가 선언과 읽기 전용 참조 무결성 평가자. 원시 건수를 보고하고 실제 source·현재 canonical 생성 세대·소유 속성·예상 연결을 검증해 설명된 참조 노드와 결함을 구분한다 |

RAN1 `CQ-RAN1-P1-DQ-01`과 `CQ-RAN1-P1-DQ-T4-04`는 `evaluation`의
`source_grounded_reference_integrity` 계약으로 판정한다. Cypher는 전체 orphan 및
backfill orphan의 원시 건수를 반환하며, PASS는 설명되지 않는 결함과 source-generation 오류가
모두 0인 경우다. 생성기 사전 검증·실행기·drift 검사는 같은 평가자를 사용한다.
source가 요구하는 모든 AgendaItem·Spec 신원은 현재 그래프에서 정확히 한 개씩 존재하고 선언된 label과 일치해야 한다.
선택한 orphan은 생성자가 소유한 속성과 예상 연결도 정본과 대조한다.
과거 baseline 수치와 후보의 provenance는 보존하고, 다른 WG의 기존 gate를 유지한다.

네 생성기 모두 `--verify-only`(쓰기 없이 대조만)와 `--rebaseline`(gate 변경 · CQ 삭제를 명시적으로 승인)을
받는다. 실측치로 리터럴을 자동으로 맞추지 않는다. 기준선의 회귀 감지 능력이 사라지기 때문이다.

## C. 검색 관련성 평가

검색 결과를 승인된 에이전트 세션에서 판정하고, 그 판정으로 관련성 지표를 계산한다.

| 파일 | 하는 일 |
|---|---|
| `data-quality/llm_relevance_eval.py` | 5개 WG × Phase-6/7/8/9 CQ 의 검색 결과 관련성 평가(NDCG@10). 1~5점 판정은 외부 LLM 이 아니라 **Claude 세션이 직접** 하고, 이 스크립트는 검색 · 판정 요청문 생성 · NDCG 계산만 한다. CQ 데이터셋마다 다르게 쓰인 키 이름(`questions`/`cqs`, `question`/`query`, `search_query`/`query`, `filters`/`filter`)과 payload 본문 키를 하나로 맞춰 읽는다. 검색이 한 건이라도 실패하면 품질 판정을 내지 않고, 기존 `cq_ndcg_results.json` 을 덮어쓰지 않으며, 종료 코드 1 로 끝난다(판정 요청문만 만드는 모드도 같다). 판정표의 판정은 순위가 아니라 판정 프롬프트 전문의 sha256(`fingerprint`)에 묶는다. 두 실행 사이에 순위만 바뀌면 판정이 결과를 따라가고, 판정한 적 없는 결과(새 문서 · 바뀐 본문)가 오면 멈춘다 |

질의 임베딩은 `embed_query_local`로 로컬에서 생성한다. 판정 요청문과 판정표를
함께 보존하면 어떤 검색 결과에 어떤 점수를 부여했는지 다시 확인할 수 있다.

## D. 워크플로우 사전 검증

| 파일 | 하는 일 |
|---|---|
| `workflow/workflow_cypher_queries.py` | 워크플로우 CQ(WF-NA-01~10, 43 Step)의 Step 별 Cypher. 질문 문장은 `logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json` 에 있고, 두 자리의 (워크플로우, Step) 키는 일대일이어야 한다 |
| `workflow/validate_workflow_cq.py` | 워크플로우 CQ 를 **설계하는 단계에서** 검사한다 — 위 Cypher 를 RAN1 KG 에 미리 실행해 결과가 0건이면 FAIL · 1~2건이면 WARN, 도메인 동의어로 질의를 넓히는 방법 제안, 정렬이 ASC 면 경고(AGENTS.md §5.1 은 시간 정렬의 기본을 최신 우선 DESC 로 정했고, ASC 는 질문에 "오래된 순 · 역사 · 처음부터"가 명시됐을 때만 쓴다). 질문과 Cypher 의 키가 어긋나면 KG 에 접속하기 전에 종료 코드 2 로 멈춘다. 결과는 `logs/common/cq-workflow/cq_validation_report.md` 에 덮어쓰고, FAIL · ERROR 가 있으면 종료 코드 1. 설계할 때만 의미가 있는 검사라서 `run_all.py` 는 이 파일을 실행하지 않는다 |

## 회귀 시험

| 파일 | 시험 대상 |
|---|---|
| `data-quality/test_candidate_scope.py` | 필수 후보 파일 누락과 생성기 선언과 다른 Cypher·typed 평가 선언을 서비스 질의 전에 거부하는지, RAN1 두 문항만 같은 평가 계약을 쓰는지 검사한다. |
| `data-quality/test_reference_integrity.py` | 실제 원문·정본·소유 속성·예상 마지막 관계와 현재 생성 세대의 결속을 검증하고, 변조·누락·질의 실패를 차단하면서 원시 orphan 건수를 보존하는지 검사한다. |
| `data-quality/test_relevance_summary.py` | 실제 평가 함수에 오프라인 검색·판정을 연결해 NDCG 순위 점수와 절대 관련성 판정·모델 교체 근거를 구분하는지 검사한다. |
| `workflow/test_workflow_queries.py` | 질의 보완 제안의 실행 절 보존, 약어 경계, 회의 결정에 연결된 CR과 Section의 release 신원 출력을 검사한다. |

## 사용

```bash
# 회귀 감지 일괄 실행 (종료 코드 1 이면 FAIL 또는 NO_DATA 가 있다)
python3 scripts/common/cq/data-quality/run_all.py

# 후보 생성기 리터럴 ↔ 디스크 대조 (쓰기 없음, tier 별)
python3 scripts/common/cq/data-quality/generate_candidates.py --verify-only
python3 scripts/common/cq/data-quality/generate_tier4.py --verify-only

# 워크플로우 CQ 설계 검증
python3 scripts/common/cq/workflow/validate_workflow_cq.py --help
```
