# 질의응답 문서 (SPECTRA 전문가 에이전트)

질문과 관련된 표준·회의·이메일 근거를 자신의 KG·VDB에서 찾고, 승인 에이전트가
그 근거를 읽어 답변을 작성하는 기능입니다. 답변과 함께 검색 기록·근거 원장·검토 결과를
남겨, 어떤 자료와 판본을 바탕으로 답했는지 확인할 수 있습니다.

처음 시작한다면 [작업 시작 안내](../../common/process/internal_agent_workflow.md)에서
설치와 데이터 범위를 정한 뒤, [사용자 매뉴얼 4~6절](../../common/process/internal_user_manual.md#4-첫-질문-파일과-작업팩-만들기)의
질문 파일 → 작업팩 → 승인 에이전트 → 완료 확인 순서를 따르세요.
자신의 질문에는 새 ID를 사용하고, 결과는 [로컬 케이스](cases/README.md)로 보관합니다.

SPECTRA가 제공하는 세 가지 활용 예시는 **질의응답·기능 기획·보고서**입니다.
아래 문서에서 검색과 검토 방법을 익힌 뒤, [개인 기능 확장 절차](../../common/process/internal_agent_workflow.md#7-제공된-예시에서-자신의-기능으로-발전시킨다)에
따라 새로운 질문 유형·분석 기능·스킬을 연결할 수 있습니다.

| 문서 종류 | 위치 | 내용 |
|---|---|---|
| 표준 | [`standards/`](standards/) | 검색 · 품질 표준 (아래 표) |
| 보고서 가이드 | [`reports/`](reports/report_catalog.md) | 보고서 종류별 작성 가이드와 생성 코드 안내 |
| 로컬 질문 케이스 | [`cases/`](cases/README.md) | 자신의 질문·답변·감사 원장·검색 기록을 연결하는 시작 안내. 실제 케이스는 각 PC에서 생성합니다 |
| 개선 주기 | [`flywheel/`](flywheel/README.md) | 피드백을 검색·규칙·검사 개선에 반영하는 절차와 기존 교훈 |

다른 작업과의 배치 기준은 [`기능별 문서 안내`](../README.md)를 따릅니다.
개인 질문·답변·원문·검색 증거는 로컬에 보관하며, 보존과 복구는
[백업 안내](../../common/process/internal_backup_guide.md)를 따릅니다.

답변을 만들 때 지켜야 할 규칙은
[`system_prompt.md`](../../../scripts/capability/answer/answer_pipeline/system_prompt.md) §0 과
[`flywheel/lessons/taxonomy.yaml`](flywheel/lessons/taxonomy.yaml) 입니다.

기존 답변의 유지보수와 조건 진단은
[사용자 매뉴얼 6.1절](../../common/process/internal_user_manual.md#evidence-workflows)의
원문 연결·검토·개정 절차를 따릅니다.

<details>
<summary>개발 원본의 케이스·평가 구성 기록</summary>

개발 환경에서는 `sr_standards_board/`(`RAN1_case/`·`RAN2_case/`), `CP_modem_team/`,
`CP_SW_team/`에 실제 질문 케이스를, `evaluation/`에 여러 WG의 답변·판별·피드백
(`answers/`·`evaluations/`·`questions/`·`feedback/`)을 나누어 보관했습니다.
배포본에는 새 케이스를 만드는 안내를 제공하며, 이 개발 질문·답변·평가 파일은 배포에서 제외합니다.

</details>

## standards/ — 질의응답 표준

| 파일 | 내용 |
|---|---|
| [`query_standards.md`](standards/query_standards.md) | Cypher 쿼리 표준 (정렬은 최신 우선 DESC 등) |
| [`cross_wg_retrieval.md`](standards/cross_wg_retrieval.md) | 여러 WG에 걸친 검색 정책 (주제 × WG 표, 규격 → 컬렉션 `wg` 필드) |
| [`english_canonical_retrieval.md`](standards/english_canonical_retrieval.md) | 검색어를 영어 기준 용어로 만드는 정책 |
| [`wg_decision_pattern_comparison.md`](standards/wg_decision_pattern_comparison.md) | 5 WG의 의사결정 방식 비교 |
| [`answer_regression_patterns.yaml`](standards/answer_regression_patterns.yaml) | 답변 회귀를 찾는 패턴 |

## reports/ — 보고서 작성 가이드

종류별 가이드와 생성 범위는 [`보고서 카탈로그`](reports/report_catalog.md)에서 확인합니다.
생성 코드는 [`scripts/capability/answer/reports/`](../../../scripts/capability/answer/reports/),
결과물은 실행 시 생성되는 `logs/capability/answer/reports/`에 저장합니다.

## 다른 기능 — feature 기획

기능 키워드에서 관련 조항과 구현 기획을 찾는 절차는 [`기능 기획 안내`](../feature-planning/README.md)에 있습니다.

## 관련 문서 (다른 폴더)

- [`spec_chapter_map.yaml`](../../tsg/build/standards/spec_chapter_map.yaml) — 여러 WG에 걸친 검색을 시작할 때 쓰는 규격 목록
- [`known-limitations/`](../../tsg/build/known-limitations/) — 데이터 적재 작업에서 확인한 한계 목록
