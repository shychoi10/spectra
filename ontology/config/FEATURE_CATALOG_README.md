# Feature 카탈로그를 자신의 업무에 맞게 확장하기

`feature_catalog.yaml`은 공통 Feature 정의·동의어·규격 매핑·혼동을 구분할 그룹을 선언합니다.
항목 필드는 `feature_catalog_schema.yaml`에 설명되어 있습니다. 실제 검사는
`scripts/common/ontology/validate_feature_catalog.py`에 구현된 조건을 사용합니다.
답변 검색 `retrieve.py`, 답변 감사 `audit_answer.py`와 기능 기획 도구가 이 카탈로그를 사용합니다.

## 새 항목과 근거를 반영하는 순서

1. 원하는 기능의 의미·별칭·관련 규격·판본을 정하고 기존 항목과의 중복을 대조합니다.
2. 자신의 원문에서 정의·구성 관계와 위치를 검토하고 현재 YAML 양식으로 항목을 작성합니다.
3. 실제 로컬 원문·검토 manifest를 준비하고 `validate_feature_catalog.py`의 현재 `--help`와 원래 검사를 사용해 정의·관계 계약을 확인합니다. `--source-only --strict`는 이 원문 입력을 검사하고, 일반 `--strict`는 실제 Qdrant 참조도 확인합니다.
4. 그래프에 확정할 관계는 [개인 원문에서 검토 입력 만들기](../../docs/common/process/internal_ontology_guide.md#개인-원문에서-검토-입력-만들기)에 따라 실제 엔드포인트·판본·위치·SHA·인용을 가진 로컬 단언으로 준비합니다.
5. 해당 Feature 생성·적재·CQ와 실제 검색·기획 결과를 대조합니다. 이후 판본 갱신에서도 같은 근거 계약을 확인합니다.

카탈로그의 `curation_metadata`는 수동 정의의 상태를 기록합니다. 각 PC에서 확정하는 그래프
관계는 그 PC의 검토 입력과 원문 검증 결과로 확인합니다. 원문 인용이 담긴
`feature_catalog_evidence.json`과 `feature_grounding_assertions.json`은 로컬 Git 제외 입력입니다.

검토 manifest가 없거나 빈 양식의 `reviewStatus`가 `awaiting_local_review`이면,
`--source-only --strict`가 단언·근거 0건으로 종료할 수 있습니다. 이는 검토 대기 상태이며,
정의·관계의 검증을 마쳤다는 뜻은 아닙니다. 원문 검토 입력을 채운 뒤 다시 검사합니다.

선택한 WG에 적용할 때는 다음처럼 계획을 확인한 뒤 `--apply`를 붙입니다.

```bash
python3 scripts/common/ontology/load_feature_grounding.py --wg RAN1
python3 scripts/common/ontology/load_feature_grounding.py --wg RAN1 --apply
```

계획은 DB에 쓰지 않으며, 준비된 manifest가 있으면 원문과 대상 노드를 조회합니다.
검토 대기 상태에서는 `--apply`도 `mode: not_applied`로 반환합니다. 검토를 마친 실행은
`sourceValidatedAssertions`·`sourceFragmentsValidated`·`scopeExcludedAssertions`로
실제 검증·적용 범위를 확인합니다. 예시의 WG는 자신이 구축한 대상으로 바꿉니다.

공통 `build_feature_grounding.py`는 미리 지정된 자료·판본과 항목 순서를 사용하는 생성 도구입니다.
새 항목도 자동으로 생성하려면 이 도구의 자료·항목 매핑과 검증을 함께 확장합니다.
개인 단언은 위 빈 양식에서 준비하고 온톨로지 안내의 선택 WG 적재·처리 기록·CQ로 확인합니다.

용어만 조정할 때는 [수동 편집 설정](README.md), 새 클래스·속성·관계가 필요하면
[온톨로지 확장 예시](../../docs/common/process/internal_ontology_guide.md#사용자-속성관계-확장하기),
새 분석·스킬로 연결할 때는 [에이전트 작업 안내](../../docs/common/process/internal_agent_workflow.md#7-제공된-예시에서-자신의-기능으로-발전시킨다)를 따릅니다.
