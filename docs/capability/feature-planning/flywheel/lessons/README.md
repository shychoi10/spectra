# feature 기획 교훈 저장소 (lessons)

이 폴더의 YAML 6개는 서로의 번호를 참조한다. 그래서 파일 하나만 고치면 참조가 끊기고, 끊긴 참조는 다음
회차에서 오류 없이 잘못된 결론을 낸다.

## 파일끼리의 참조

```
taxonomy.yaml  (FP-R{n})
   ▲                 ▲
   │ root_cause_category │ rules[].id
   │                 │
patterns.yaml ──────┴── rule_registry.yaml ──▶ scripts/capability/feature-planning/*.py
 (FP-P-{3})                (규칙 ↔ 검사 연결)          ▲
   │ fix_recipe                                       │ enforcement.location
   ▼                                                  │
fix_recipes.yaml (FP-FR-{3}) ─────────────────────────┘
   ▲ related_recipe
   │
antipatterns.yaml (FP-AP-{3} / FP-NM-{3})

stats.yaml — 위 다섯 파일의 개수를 회차별로 모은다
```

- `patterns.yaml` 의 결함 유형(FP-P)은 `root_cause_category` 로 원인 분류(FP-R)를, `fix_recipe` 로 고친 방법(FP-FR)을 가리킨다.
- `rule_registry.yaml` 은 원인 분류의 규칙을 그 규칙을 검사하는 `scripts/capability/feature-planning/` 의 코드와 잇는다.
- `antipatterns.yaml` 의 다시 나빠진 사례(FP-AP)와 거의 놓칠 뻔한 사례(FP-NM)는 `related_recipe` 로 고친 방법을 가리킨다.

## 무엇을 하면 어느 파일을 고치는가

| 상황 | 고칠 파일 |
|---|---|
| 새 결함을 찾았다 | `patterns.yaml`(FP-P 추가) + `stats.yaml`(그 회차의 `defects_found`) |
| 그 결함이 새로운 원인 분류다 | 위 두 파일 + `taxonomy.yaml`(FP-R 추가) |
| 결함을 고쳤다 | 위 파일들 + `fix_recipes.yaml`(FP-FR. 규칙(doctrine)과 그 규칙을 강제하는 검사(enforcement)를 함께 적는다) |
| 검사를 새로 만들었다 | `rule_registry.yaml`(규칙과 연결) + 실행기에 등록됐는지 확인 + `stats.yaml`(`gates_added`) |
| 고친 결함이 다시 났다 | `antipatterns.yaml`(FP-AP) + 그 방법의 `status` 를 `experimental` 로 낮춤 + `times_regressed` 를 1 올림 |
| 회차를 마친다 | `stats.yaml`(`status: closed`) + `../cycles/` 에 기록 확정 |

## 검사가 매번 확인하는 것

1. `taxonomy.total_categories == len(taxonomy.categories)`
2. `patterns.total_patterns == len(patterns.patterns)`
3. `fix_recipes.total_recipes == len(fix_recipes.recipes)`
4. `antipatterns.total_antipatterns == len(antipatterns.antipatterns)`
5. `stats.cumulative.*` 의 각 개수가 해당 파일의 실제 항목 수와 같다
6. 가리키는 번호가 실제로 있다 — `patterns[].root_cause_category` 는 taxonomy 의 id 중 하나, `patterns[].fix_recipe` 는 recipes 의 id 중 하나
7. 강제 규칙의 실행 경로가 연결된다 — `rule_registry.yaml`에서 `status: enforced`인 규칙의 `gate_path`·`enforcement_path` 파일과 실행기 안의 검사 파일명 등재를 확인한다.

FP-FR의 `layers.doctrine`(규칙)·`layers.enforcement`(검사) 짝과 실제 실패 동작은 레시피 및 해당 검사의 시험에서 함께 확인한다. 위 저장소 검사의 실행 경로 확인과 구분해 검토 기록을 남긴다.

## 하지 말 것

- **번호를 다시 쓰거나 옮기지 않는다.** 더 이상 쓰지 않는 항목도 지우지 말고 `status` 를 붙인다. 지우면 그
  번호를 인용한 예전 기록이 다른 항목을 가리키게 된다.
- **답변 트랙의 번호를 빌려 쓰지 않는다.** 이름이 같은 결함이라도 이 트랙의 번호로 새로 등록하고,
  `cross_track_reference` 로 답변 트랙의 항목과 잇는다.
- **표본이 없으면 지표를 만들지 않는다.** 개선율 · 재사용률은 표본이 생긴 뒤에만 숫자로 적는다. 그전에는
  "표본 부족"이라고 적는다.
- **규칙만 있고 검사가 없는 방법을 고친 방법으로 올리지 않는다.** 검사가 없는 것은 고친 방법이 아니라
  메모이고, 메모라고 적어야 한다. 강제되지 않는 규칙을 강제되는 것처럼 적는 것이 바로 이 저장소가 막으려는
  결함이다.
