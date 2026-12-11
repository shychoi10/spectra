# 답변 개선 사이클 (Flywheel) 표준 절차

답변에 대한 검토 의견을 받았을 때 수행하는 개선 주기의 단계와 산출물, 도구를 설명합니다. `.claude/skills/flywheel-cycle/SKILL.md`의 실행 절차도 이 문서의 단계 번호를 따릅니다.

---

## 1. 목적

검토 의견에서 확인한 결함의 원인을 규칙서, 검사 도구, 검색 코드, 사전, 지식 그래프에서 찾아 수정합니다. 수정 사항은 교훈 저장소(`../lessons/`)에 기록해 이후 답변의 진단과 생성에 활용합니다. 각 개선 주기에 추가된 항목은 `../lessons/stats.yaml`에서 확인할 수 있습니다.

---

## 2. 단계

```
① 결함 목록 확정
      ↓
② 근본 원인 진단
      ↓
③ 시스템 층 수정
      ↓
④ 답변 재생성
      ↓
⑤ 자동 감사
      ↓
⑥ 별도 검토자 재유도 · 자기 평가
      ↓
⑥a 회귀 검증 ── 회귀가 있으면 여기서 멈춘다
      ↓
⑦ 관련 문서 정합
      ↓
⑧ 외부 검수 ── 새 지적이 오면 ① 로
      ↓
⑨ 교훈 저장소 갱신
```

⑤ 와 ⑥ 은 한 시점의 답변만 본다. 직전 답변보다 나빠지지 않았는지는 ⑥a 에서 따로 확인한다.

---

## 3. 단계별 산출물 · 도구 · 확인

### ① 결함 목록 확정
- **입력**: 표준 엔지니어의 검토 문서 또는 메시지.
- **산출**: 결함 목록. 결함마다 어디서 · 무엇이 · 왜 틀렸는지 한 줄.
- **저장**: 사이클 디렉토리 `docs/capability/answer/flywheel/cycles/cycle-{NN}-{슬러그}-{날짜}/defect-fix-log.md`. 사이클 번호는 `stats.yaml` 의 마지막 사이클 다음 번호다.

### ② 근본 원인 진단
결함마다 다섯 단계를 거친다.
- **α 현황 진단** — 무엇이 어디까지 빠져 있는지 전수 스캔으로 잰다. 추정으로 채우지 않는다.
- **β 현상 수정** — 코드 · 데이터 변경 (③ 에서 실행).
- **γ 원인 분석** — 왜 생겼는가, 어느 층의 결함인가.
- **δ 재발 방지 장치** — 검사 도구 · 게이트 · 자가 점검 (③ 에서 실행).
- **ε 기록** — 교훈 저장소와 규칙서 (⑦ · ⑨ 에서 실행).

원인 층은 다음 다섯 중 하나로 정한다.

| 층 | 뜻 |
|---|---|
| L1 | 코드 (호출되지 않는 코드 포함) |
| L2 | 검색 결과가 합성 단계에 넘기는 필드 |
| L3 | 규칙서 (`system_prompt.md`) |
| L4 | 사전 데이터 (domain vocab) |
| L5 | Knowledge Graph (Neo4j label · Feature 인스턴스) |

먼저 `taxonomy.yaml` · `patterns.yaml` 에 같은 부류가 있는지 찾는다. 있으면 이전 수정이 이번 결함을 왜 막지 못했는지가 진단의 출발점이다.

### ③ 시스템 층 수정
고칠 수 있는 영역은 여덟이다.

| # | 영역 | 위치 |
|---|---|---|
| 1 | 온톨로지 TTL | `ontology/schema/tdoc-ontology.ttl` |
| 2 | SHACL 제약 | `ontology/schema/tdoc-ontology-shapes.ttl` |
| 3 | 도메인 어휘 | `ontology/config/domain_synonyms_*.json` 와 WG 별 사전 |
| 4 | Feature 카탈로그 | `ontology/config/feature_catalog.yaml` |
| 5 | 규칙서 | `scripts/capability/answer/answer_pipeline/system_prompt.md` |
| 6 | 검색 코드 | `scripts/capability/answer/answer_pipeline/` 의 `retrieve.py` 등 |
| 7 | 질문별 cross-WG 설정 | 각 질문의 cross-WG seed |
| 8 | Qdrant · Neo4j 데이터 층 | payload `classType` · Section label · Feature 인스턴스 |

- 같은 부류의 수정 레시피가 `fix_recipes.yaml` 에 있으면 먼저 참고한다.
- 현상 수정(β)과 재발 방지 검사(δ)를 함께 적용합니다.
- 의미가 바뀌는 기술적 변경(규칙 · 게이트 · 온톨로지 클래스와 관계 · 검증 절차)은 AGENTS.md §3.1에 따라 작업 세션이 근거와 영향을 대조해 직접 결정하고, 실행·반례·회귀 검사로 검증한다.

### ④ 답변 재생성
- **케이스 답변** (`docs/capability/answer/cases/…`): `/spectra-answer` 의 "재생성" 절차로 다시 만든다. 기존 답변을 손으로 고치지 않는다 (규칙서 Rule 35). 지적 항목은 새 probe 로 넣는다.
- **로컬 케이스 회귀 비교**: 직전 답변은 케이스 밖의 `logs/capability/answer/flywheel/<사이클ID>/previous/`에 보존하고 재생성 동안 열지 않는다. 재생성·검토를 마친 답변은 같은 실행의 `current/`에 비교용으로 둔다. 케이스의 원장·감사·최종 해시 기록 절차는 그대로 수행한다.
- **벤치마크 답변**: 개발 평가자료를 별도로 운영하는 경우에만 이 분기를 선택하고 `docs/capability/answer/evaluation/answers/spectra_v{N}_{라벨}/` 에 새로 만든다. 기본 경로는 위 로컬 케이스 회귀 비교이며, 벤치마크를 선택하면 직전 디렉토리는 ⑥a 의 비교 기준으로 그대로 둔다.
- 답변 합성은 AGENTS.md §1.2의 승인된 모델 호출 정책을 따르고, 임베딩은 `scripts/common/common/embedding_registry.py`에 등록된 로컬 모델로 만든다. 기본은 고정 `BAAI/bge-m3`이며, 모델 변경은 [임베딩 안내](../../../../common/process/internal_embedding_guide.md)의 프로필·파일 검증·별도 컬렉션 이전을 따른다. 본문과 질문에 같은 모델·판본과 해당 프로필의 처리 규칙을 적용한다.

### ⑤ 자동 감사
- 정합성 검사 전체: `python3 scripts/common/data-integrity/run_all_integrity_checks.py --strict`. 어떤 검사가 도는지의 정본은 이 실행기가 부르는 집합이다.
- 답변 감사: `audit_answer.py --all` 과 `test_retrieve.py`. 재생성한 케이스 답변은 `/spectra-answer` Stage 7 의 명령도 돌린다.
- 도구별 설명은 [audit-tools.md](audit-tools.md) 에 있다.
- 실행 명령이 종료 코드 0으로 끝나고, 개별 검사 결과도 모두 통과했는지 확인합니다. 실제 출력은 사이클 디렉토리에 남깁니다. 자동 검사는 등록된 규칙에 대한 판정이며, 답변의 기술적 의미는 다음 단계의 독립 검토에서 확인합니다.

### ⑥ 별도 검토자 재유도 · 자기 평가
- **재유도**: 새 Agent 가 재생성한 답변과 지적 원문을 보지 않은 채, 질문과 표준 본문만으로 판정과 판정을 정하는 수치를 다시 유도한다 (system_prompt §0.8 완료 기준). 일치하면 유지, 어긋나면 반증으로 보고 ② 로 돌아간다. 판정을 정하는 수치를 찾지 못하면 결정 불가로 적는다.
- **6축 채점**: A1 정확도 · A2 범위 · A3 인용 무결성 · A4 할루시네이션 · A5 문서 간 연결 · A6 생애 주기 (0~5).
- **결함별 해소 등급**: 완전 해소 · 부분 해소 · 한계로 공개 · 미해소.
- 이 평가는 같은 시스템이 한 자기 평가이므로 정답 데이터가 아니다. 평가 문서 머리에 그 점을 밝힌다. 답변 본문에는 적지 않고, 답변 쪽 표지는 audit trail 에만 둔다 (규칙서 Rule 24).
- **저장**: 사이클 디렉토리의 `v{X}-evaluation.md`.

### ⑥a 회귀 검증
```
python3 scripts/capability/answer/answer_pipeline/evaluate_evolution.py \
    --prev-dir <직전 답변 디렉토리> --curr-dir <이번 답변 디렉토리> \
    --output <사이클 디렉토리>/evolution-validation.md --strict
```
- 직전 답변과 이번 답변의 정량 지표를 비교하고, 이전 사이클의 결함 패턴이 다시 나왔는지 검사한다. 지표 목록은 도구의 `METRIC_MEANINGS` 가 정본이다.
- 회귀 패턴의 기본값은 `docs/capability/answer/standards/answer_regression_patterns.yaml` 이다.
- 로컬 케이스의 `--prev-dir`·`--curr-dir`에는 ④의 로컬 비교 폴더를 지정한다. 비교 폴더에는 답변 본문만 두고 같은 질문의 파일명을 맞추며, 여러 케이스는 케이스 ID 등으로 구분한다. 도구는 같은 `q<N>` 접두어 또는 파일명으로 짝을 찾으므로 실제 비교 쌍 수를 확인한다.
- 회귀가 한 건이라도 나오면 사이클을 멈추고 ⑦ 로 가지 않는다.
- 지표는 대리 지표라 답변 품질을 증명하지 않는다. ⑧ 외부 검수를 생략하는 근거가 되지 않는다.

### ⑦ 관련 문서 정합
③ 에서 바꾼 영역마다 아래 대상을 모두 갱신한다. 이 단계를 빠뜨리면 수정이 단발로 끝난다.

| 바꾼 영역 | 함께 갱신할 대상 |
|---|---|
| 온톨로지 TTL | 영향받는 spec 문서 · phase README 의 baseline · 관련 검사 도구 · `docs/capability/answer/flywheel/lessons/` 교훈과 로컬 변경·검증 기록 |
| 도메인 어휘 | `audit_capability_mapping_coverage.py` baseline 확인 · 4-layer 감사 통과 |
| Feature 카탈로그 | `validate_feature_catalog.py` 통과 · 검색 통합 검증 · Neo4j 적재 동기화 |
| Qdrant payload | phase-6~9 README 의 baseline · `audit_classtype_coverage.py` 회귀 0 |
| Neo4j label | phase-3 spec · `audit_classtype_coverage.py` 회귀 0 · WG 별 Neo4j 동기화 확인 |
| 규칙서 Rule 추가 | `audit_answer.py` 에 집행 검사 추가 · self-check 항목 추가 · `rule_registry.yaml` 대응 |
| 규칙서 변경 (게이트 신설 없음) | 교훈 저장소 항목 · `stats.yaml` 사이클 항목 · 영향받는 규칙 문서(system_prompt · CLAUDE.md) 동기화 |
| 답변 재생성 | 결함별 해소 표 · 직전 답변과의 차이 |
| 검사 도구 추가 | `run_all_integrity_checks.py` 에 연결 · [audit-tools.md](audit-tools.md) 갱신 |

> 🔴 규칙서(doctrine)를 바꿨으면 게이트를 새로 걸지 않았더라도 교훈 저장소에 항목이 남아야 한다. 게이트 수를 늘리지 않는 것은 옳지만(특정 답변에 맞춘 게이트 방지), 그것이 기록 생략으로 번지면 해당 변경이 교훈 저장소에 남지 않아 다음 사이클의 진단에 쓰이지 않는다. 새 결함 부류는 새 id, 기존 부류를 다듬은 것은 기존 항목에 `refined_in` 을 단다. 두 경우 모두 ⑨ 에서 기록한다.

### ⑧ 외부 검수
- 재생성한 답변과 사이클 결과(결함별 해소 표 · 남은 한계)를 표준 엔지니어에게 보내는 일은 사용자가 한다.
- 새 지적이 오면 ① 부터 다음 사이클을 시작한다.

### ⑨ 교훈 저장소 갱신
- `taxonomy.yaml` — 새 부류에 R id 를 붙이거나 기존 부류에 `refined_in` 을 단다.
- `patterns.yaml` · `fix_recipes.yaml` — 증상 패턴과 수정 레시피. 효과가 없었던 수정은 `antipatterns.yaml`.
- `rule_registry.yaml` — Rule 을 추가·변경했으면 R 번호와의 대응.
- `stats.yaml` — 이번 사이클 항목.

---

## 4. 사이클 기록

- 사이클 목록 · 계기 · 새 R/P/FR id · 누적 수치의 정본은 [`../lessons/stats.yaml`](../lessons/stats.yaml) 의 `cycles:` 항목이다.
- 사이클 디렉토리는 `cycles/cycle-{NN}-{슬러그}-{날짜}/` 이고, 표준 파일은 `defect-fix-log.md` · `v{N}-evaluation.md` · `evolution-validation.md` 다.
- 디렉토리를 둔 사이클은 01~08 과 32 다. 나머지 사이클은 `stats.yaml` 에만 기록돼 있다.
- 각 사이클 디렉토리의 문서는 그 시점의 기록이므로 고치지 않는다.

---

## 5. 관련 운영 문서

- [README.md](../README.md) — flywheel 폴더 안내
- [audit-tools.md](audit-tools.md) — 검사 도구 목록
- [`../lessons/`](../lessons/) — 교훈 저장소
- [운영 규칙서](../../../../common/process/spectra_operations_rulebook.md) — 구축·답변 공정 규칙
- `AGENTS.md` §1.2와 `scripts/capability/answer/answer_pipeline/system_prompt.md` Rule 21·22: 회사 승인 에이전트·로컬 임베딩·도메인 어휘 활용. 자기 평가와 LLM 한 번의 판정은 정답 기준으로 두지 않으며 독립 검토·회귀 근거는 `docs/capability/answer/flywheel/lessons/taxonomy.yaml` 및 이 공정의 검증 단계에 연결합니다
