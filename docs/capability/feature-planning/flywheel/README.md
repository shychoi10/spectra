# feature-planning flywheel

feature 기획 기능을 스스로 개선하는 주기(cycle)의 기록을 두는 폴더입니다. 개선 주기의 **절차**는
[`improvement_loop.md`](process/improvement_loop.md) 에 있고, 이 폴더에는 각 주기가 남기는 **기록**을 둡니다.

## 질의응답 flywheel 과 따로 두는 이유

질의응답 기능(`docs/capability/answer/flywheel/`)과 이 기능은 결과물의 형태가 다릅니다. 질의응답은 질문 1건 → 답변
1건이고, 이 기능은 feature 키워드 1건 → 모든 레이어에 걸친 기획 1세트입니다. 결과물의 형태가 다르면 결함의 형태도
다르고, 결함을 막는 방법도 다릅니다. 질의응답은 `audit_answer.py` 가 답변을 통과시키지 않는 검사 항목(blocking
token)으로 막고, 이 기능은 `scripts/capability/feature-planning/` 검사 스크립트들이 실패 코드(exit code)를 내는 것으로
막습니다. 어느 검사 스크립트가 실제로 강제되는지는
[`lessons/rule_registry.yaml`](lessons/rule_registry.yaml) 의 연결 정보와 `run_all_integrity_checks.py` 의 등록 목록
두 곳이 기준입니다. 검사 스크립트 수를 여기에 적지 않는 이유는, 스크립트가 늘어도 여기 적은 수는 함께 바뀌지 않아
결국 틀리게 되기 때문입니다.

두 기능의 번호를 섞으면 한쪽의 회귀가 다른 쪽 통계에 묻혀 **어느 레이어가 나빠졌는지 알 수 없게 됩니다**. 그래서
개선 주기의 진행 방식만 같이 쓰고, 결함 종류 · 감사 도구 · 주기 기록 · 통계는 따로 둡니다.

| | 질의응답 | feature 기획 |
|---|---|---|
| 결함 종류 | `R{n}` | `FP-R{n}` |
| 패턴 | `P-{3자리}` | `FP-P-{3자리}` |
| 수정 방법 | `FR-{3자리}` | `FP-FR-{3자리}` |
| 안티패턴 | `AP-{3자리}` | `FP-AP-{3자리}` |
| 개선 주기 | `cycle-{2자리}` | `fp-cycle-{2자리}` |
| 강제 방법 | `audit_answer.py` blocking token | 검사 스크립트 전체의 exit code |

같은 이름의 결함이 양쪽에서 발견되어도 상대 쪽 번호를 가져다 쓰지 않습니다. 각자 자기 번호로 등록하고,
`cross_track_reference` 항목으로만 서로 연결합니다.

## 구성

| 파일 | 내용 | 갱신 시점 |
|---|---|---|
| [`lessons/README.md`](lessons/README.md) | 아래 YAML 6개가 서로 어떻게 참조하는지, 갱신 규칙, 항상 지켜야 할 조건 | 그 조건이나 갱신 규칙이 바뀔 때 |
| [`lessons/taxonomy.yaml`](lessons/taxonomy.yaml) | 결함 **종류**(FP-R) — 무엇을 결함으로 보는가 | 새 종류가 확인될 때 |
| [`lessons/patterns.yaml`](lessons/patterns.yaml) | 결함 종류가 실제로 나타난 **사례**(FP-P) | 결함을 발견하면 바로 |
| [`lessons/fix_recipes.yaml`](lessons/fix_recipes.yaml) | 결함 종류를 막는 **수정 방법**(FP-FR) — 규칙과 그 규칙을 강제하는 검사의 짝 | 패턴을 고칠 때 |
| [`lessons/antipatterns.yaml`](lessons/antipatterns.yaml) | 효과가 없어진 수정(FP-AP)과 결함이 산출물로 나가기 직전에 발견된 사례(FP-NM) | 회귀를 확인하면 바로 |
| [`lessons/rule_registry.yaml`](lessons/rule_registry.yaml) | FP-R ↔ 검사 스크립트 ↔ blocking token 세 가지의 연결 | 검사 스크립트를 새로 만들거나 없앨 때 |
| [`lessons/stats.yaml`](lessons/stats.yaml) | 개선 주기 기록과 누적 개수 | 주기를 시작하거나 닫을 때 |
| [`process/improvement_loop.md`](process/improvement_loop.md) | 지적을 규칙과 검사 스크립트로 바꾸는 **절차** | 그 절차가 바뀔 때 |
| [`audits/current_state_assessment.md`](audits/current_state_assessment.md) | 레이어 회수·WI 활동·CR 영향·사내 입력을 연결하는 설계 근거와 확인 항목 | 조회 구조나 입력 계약이 바뀔 때 관련 Step 문서와 함께 대조합니다. 케이스별 건수와 커버리지는 해당 실행 결과에 기록합니다 |
| [`cycles/`](cycles/) | 주기별 기록 (나중에 바꾸지 않음). 무엇을 담아야 하는지는 [`process/improvement_loop.md`](process/improvement_loop.md) 의 「사이클 기록 형식」 절이 기준입니다. 주기마다 남기는 파일 종류가 다르므로 파일 이름을 여기에 나열하지 않습니다 | 주기를 **시작할 때** 폴더를 만들고, 닫을 때 확정 |

배포본의 과거 주기 기록은 ID·상태·원본 기록 SHA와 필수 숫자 계수로 구성합니다.
`stats.yaml`과 각 `historical-provenance.json`에는 과거 사례·검토 본문을 복사하지 않습니다.
이 메타데이터는 과거 기록의 출처를 확인하는 용도입니다. 새 개선 주기는 실제 feedback을
`prepare_flywheel_distribution.py --append-cycle`로 등록하여 열린 상태로 시작합니다.
실행 완료와 품질 인수는 해당 주기의 실제 검증 결과로 별도 확인합니다.
배포 manifest의 제외 인용 목록에는 자료의 분류·SHA·가용 여부·필요 개수만 기록합니다.

## 작업별로 할 일

- **결함을 발견했을 때** → `patterns.yaml` 에 FP-P 로 적습니다 → 그 결함 종류가 `taxonomy.yaml` 에 있는지 확인합니다
  (없으면 FP-R 을 새로 만듭니다) → `fix_recipes.yaml` 에 FP-FR 을 규칙과 검사의 짝으로 적습니다.
- **검사 스크립트를 만들었을 때** → `rule_registry.yaml` 에 연결을 적고, `run_all_integrity_checks.py` 에 등록했는지
  확인합니다. 등록하지 않은 검사 스크립트는 강제되지 않습니다.
- **개선 주기를 시작할 때** → `stats.yaml` 의 `cycles` 에 적고, **같은 이름의 `cycles/{id}/` 폴더를 그때 만듭니다**.
  폴더가 없으면 `check_feature_flywheel_store.py` 가 `store.open_cycle_records` 를 advisory FAIL 로 보고합니다(닫힌
  주기가 기록 없이 적혀 있으면 blocking FAIL).
- **개선 주기를 닫을 때** → `stats.yaml` 의 `closure_condition` 을 모두 충족했는지 확인합니다. 검사 스크립트가 모두
  통과했다는 것만으로는 닫힌 것이 아닙니다.

## 이 폴더의 기록이 충족해야 하는 조건

누적 개수(`total_*`)는 실제 목록의 길이와 같아야 합니다. 질의응답 쪽 기록에서 누적 개수와 실제 길이가 다른 채로
여러 주기가 지나간 적이 있어서, 이 기능은 그 불일치를 검사 스크립트로 잡습니다. 자세한 조건은
[`lessons/stats.yaml`](lessons/stats.yaml) 첫머리에 있습니다.

지표는 측정할 표본이 생기기 전까지 문장으로만 적습니다. 칸을 채우려고 개선율 · 재사용률 같은 숫자를 만들지 않습니다.
