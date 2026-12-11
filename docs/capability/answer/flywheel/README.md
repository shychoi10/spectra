# 질의응답 개선 주기 (Self-Improvement Flywheel)

답변에 대한 피드백을 검색·온톨로지·작성 규칙·검사 개선으로 연결하는 절차입니다.
한 답변을 다시 만드는 데서 나아가, 같은 종류의 문제를 다음 질문에서도 찾아낼 수 있도록
규칙과 검사를 함께 보완합니다.

처음 사용한다면 [작업 시작 안내](../../../common/process/internal_agent_workflow.md)와
[질의응답 안내](../README.md)에서 자신의 질문을 먼저 실행하세요.
그 결과를 개선할 때 이 문서의 [4절](#4-새-주기를-시작할-때)과
[단계별 개선 절차](process/flywheel-process.md)를 사용합니다.

[`lessons/stats.yaml`](lessons/stats.yaml)은 기존 교훈과 개발 주기의 누적 기록을 담습니다.
이 파일과 아래 1~3차 기록의 수치는 새 PC의 실행 실적과 구분합니다.
새 PC에서는 자신의 입력·원문·결과·검토를 실제 로컬 실행 기록으로 연결합니다.

---

## 1. 이 폴더가 하는 일

SPECTRA 답변을 **스스로 개선하는 주기**를 관리합니다. `docs/tsg/` 아래가 5 WG 의 데이터 · KG · VDB 작업이라면, 이
폴더는 그 위에서 답변을 만들고 평가하고 고치는 주기를 다룹니다.

**저장소 최상위가 아니라 `answer/` 안에 두는 이유**:
- 답변을 만들고 검색하는 일에 쓰이는 문서는 모두 질의응답 기능 폴더에 둡니다. 이 개선 주기도 그런 문서입니다.
  `answer/` 아래에 둘 수 있는 하위 폴더 이름은 `scripts/common/common/axis.py` 의 `KINDS_BY_PATH` 에서
  `capability/answer` 항목에 적혀 있습니다.
- 예전에는 저장소 최상위에 따로 있었습니다. "기능보다 한 단계 위에서 도는 주기"라는 이름 때문에 그렇게 두었던
  것이고, 실제로 하는 일을 따진 결과는 아니었습니다. 이 주기가 입력으로 받는 것은 모두 답변 결과물입니다 —
  `cases/` 의 감사 기록, `evaluation/` 의 점수, `reports/`.
- 고치는 **대상**이 질의응답 기능이므로, 대상과 떼어 두면 같은 기능의 기록이 두 곳으로 나뉩니다.

작업 세션의 Claude Code 또는 Codex가 근거를 읽고 개선안을 작성합니다. 수집·검색·감사
스크립트는 이 판단을 지원하고, 임베딩은 현재 모델 프로필의 로컬 인코더로 생성합니다.
승인 에이전트의 연결은 [연결 안내](../../../common/process/internal_agent_guide.md),
모델 선택과 교체는 [임베딩 안내](../../../common/process/internal_embedding_guide.md)를 따릅니다.
개선 결과는 해당 검사와 독립 검토로 확인하고, 결과를 다시 생성해 연결합니다.

---

## 2. 폴더 구조

```
docs/capability/answer/flywheel/
├── README.md                     # 이 문서
├── process/                      # 개선 주기의 절차 — 무엇을 어떤 순서로 하는가
│   ├── flywheel-process.md       # 단계별 표준 절차
│   └── audit-tools.md            # 감사 도구 목록
├── system-architecture/          # 개선 대상인 답변 시스템의 구조
│   └── overview.md               # 검색 / Feature 카탈로그 / Q_CONFIG / Rule 등
├── lessons/                      # 주기마다 남긴 교훈 (결함 종류 · 규칙 · 통계)
└── cycles/                       # 자신의 개선 주기를 실행할 때 생성하는 로컬 기록
    └── cycle-{NN}-{슬러그}-{날짜}/   # defect-fix-log.md · v{N}-evaluation.md · evolution-validation.md
```

배포본은 절차·교훈·구조 설명을 제공합니다. 개발 원본의 `cycles/` 기록과 업무 케이스는
별도로 보존되며 배포에서 제외합니다. 자신의 새 주기 기록은 [4절](#4-새-주기를-시작할-때)의
규칙으로 만들고, [백업 안내](../../../common/process/internal_backup_guide.md)에 따라 로컬에 보관합니다.

하위 폴더는 네 가지로 나뉩니다: 개선 주기의 절차(`process/`), 고치는 대상인 답변 시스템의 구조
(`system-architecture/`), 교훈(`lessons/`), 주기별 기록(`cycles/`). 폴더 바로 아래에는 이 README 말고 다른 문서를
두지 않습니다. 어디에도 속하지 않는 문서를 바로 아래에 두기 시작하면, 다음 문서도 "일단 여기"에 쌓이게 되어 네
가지 구분이 무너지기 때문입니다.

---

## 3. 1~3차 주기 기록 (3차 주기 종료 당시)

이 절은 개발 당시의 설계 변화와 측정 결과를 보존합니다. 이후 개발 주기의 누적 기록은
[`lessons/stats.yaml`](lessons/stats.yaml)의 `cycles`·`cumulative` 항목에서 확인합니다.

<details>
<summary>1~3차 개선 주기의 측정값과 당시 시스템 구성</summary>

### 1차 주기 — 종료
- **입력**: 표준 엔지니어가 Q1/Q2/Q3 답변에서 지적한 결함 14건
- **결과**: v4.1 에서 14/14 모두 해결. 시스템 층 6개 추가 (Ontology v2.0+v2.1 + SHACL + 사전 + Feature 카탈로그 + KG + 감사 도구 10개)
- **그다음 할 일(당시)**: 표준 엔지니어에게 v4.1 확인 요청 (외부 입력이라 Claude 가 직접 할 수 없음)
- 상세: cycles/cycle-01-q1-q3-2026-05-11/ (개발 원본의 역사·참고 자료, 배포 제외: `docs/capability/answer/flywheel/cycles/cycle-01-q1-q3-2026-05-11`)

### 3차 주기 종료 당시의 시스템 상태
- Ontology TTL: **v3.0** (엔티티 클래스 5개를 Section 의 하위 클래스에서 떼어 독립 클래스로 만듦. v2.0/v2.1 클래스는 그대로 둠)
- SHACL shape: 6개 (pyshacl Conforms: True) — v3.0 에 맞추는 작업은 그 뒤로 미룸
- 도메인 사전: BASE + 5 RAN v2.x.0 (capability_aliases 216개, 핵심 12/12 100%)
- Feature 카탈로그: **22개 feature** (cycle-02 에서 LTM/CPC/CPAC 추가) × 5 RAN = Feature 노드 **110개**
- system_prompt 규칙: **26개** (cycle-01 의 Rule 1-24 + cycle-02 의 Rule 25 disjoint · Rule 26 items_extracted 원문 인용)
- Qdrant classType 이 붙은 chunk: 48,374개 (RRCParameter 5,973 + CapabilityItem 1,926 + PerfReq 10,760 + ConfTest 29,361 + Procedure 354)
- Neo4j v3.0 항목 단위 노드(cycle-03 에서 추가): **엔티티 노드 30,307개** (RRCParameter 5,231 + CapabilityItem 86 + Procedure 220 + PerfReq 20,449 + ConfTest 4,211) + v2.x 의 절 단위 노드 유지 + Feature 110개 + disjointWith 관계 30개
- 감사 도구: **12개** — 목록의 기준은 [audit-tools.md](process/audit-tools.md) §1 (cycle-03 에서 `audit_entity_coverage` · `audit_script_header` 2개 추가)
- 통합 테스트: 16/16 PASS
- audit_entity_coverage (cycle-03): 5 RAN 위반 **0건** (E-01~E-07)
- 도메인 어휘 4층 감사: 4/4 PASS
- 문서 정합성 감사: 11/11 PASS

### 1~3차 주기 이력

| 주기 | 기간 | 입력 | 결함 수 | 결과 |
|---|---|---|---|---|
| cycle-01 | 2026-05-11~15 | 표준 엔지니어의 Q1/Q2/Q3 지적 14건 | 14 (Q1 6/Q2 5/Q3 3) | Ontology v2.0+v2.1 + Rule 1-24 + 감사 도구 10개. v4.1 에서 14/14 해결 |
| cycle-02 | 2026-05-19 | Q4 LTM Rel-18 지적 2건 (D-A/D-B) | 2 (서로 배타적인 feature 구분 + capability 원문 인용) | feature_catalog v1.2 (22개 feature + disjoint_feature_groups) + Rule 25/26 + items_extracted 집계. v5 답변 회귀 0건 |
| cycle-03 | 2026-05-22~23 | 사용자 내부 질문 (엔티티 층을 1:1 로 강제하는 문제) | 시스템 수준 결함 1건 | Ontology v3.0 MAJOR (엔티티 독립) + 엔티티 노드 30,307개 + Phase J 결과 (v3 엔티티 층이 v2 산문의 할루시네이션을 자동으로 찾아냄, Q4 LTM 항목 28→25) |

</details>

---

## 4. 새 주기를 시작할 때

자신의 답변에 대한 검토 의견이 생기면 다음 순서로 진행합니다.

1. **[flywheel-process.md](process/flywheel-process.md) §2 의 단계를 그대로 따릅니다.** 진행 도구는
   [공용 flywheel 스킬](../../../../.claude/skills/flywheel-cycle/SKILL.md)이며, Claude Code용 안내는
   `.claude/skills/flywheel-cycle/SKILL.md`에 있습니다.
2. 자신의 케이스·실행 ID와 피드백을 연결합니다. 주기 기록 폴더가 필요하면
   `cycles/cycle-{NN}-{슬러그}-{날짜}/`로 만듭니다. 기존 교훈의 ID·통계와 새 로컬 실행을 구분합니다.
3. ⑦ 단계에서는 `flywheel-process.md` 의 ⑦ 표대로, 바꾼 영역마다 관련 문서를 함께 갱신하고
   `python3 scripts/common/data-integrity/audit_docs_consistency.py --strict` 를 통과시킵니다.
4. 주기가 끝나면 절차에 따라 `stats.yaml`의 `cycles` 항목을 갱신하고,
   실제 재생성·검사·독립 검토 결과를 연결합니다. 이 README의 §3은 개발 당시 기록으로 보존합니다.

---

## 5. 관련 문서

**이 폴더 안**:
- [flywheel-process.md](process/flywheel-process.md) — 개선 주기 표준 절차 (반드시 따름)
- [audit-tools.md](process/audit-tools.md) — 감사 도구 목록
- [system-architecture/overview.md](system-architecture/overview.md) — 답변 시스템 구조

**현재 배포본의 실행 안내**:
- [작업 시작 안내](../../../common/process/internal_agent_workflow.md) — 설치·범위·기능·확장 선택
- [사용자 매뉴얼](../../../common/process/internal_user_manual.md) — 작업팩·승인 에이전트·기능 완료 확인
- [온톨로지 확장 안내](../../../common/process/internal_ontology_guide.md) — 속성·관계·검사와 재생성

<details>
<summary>개발 원본의 운영 문서와 메모리 참조 기록</summary>

다음 문서명과 메모리 키는 개발 당시 연결을 보존한 기록입니다. 새 PC의 작업 지시는 위 실행 안내를 따릅니다.

**다른 폴더**:
- `docs/common/process/spectra_operations_rulebook.md` §4.4 — Self-Improvement Flywheel 운영 규칙
- `docs/common/process/spectra_operations_rulebook.md` §4.4와 `docs/capability/answer/flywheel/lessons/` — 배포 운영 규칙과 교훈 정본. 개발 공정의 과거 실측 기록은 각 PC의 구축 결과와 구분합니다
- 이 폴더는 예전에 `docs/common/` 아래에 있다가 지금 위치로 옮겼습니다 (git 이력 참고).

**계속 적용되는 운영 규칙**:
- `AGENTS.md` §1.2 — 회사 승인 에이전트가 LLM 작업을 수행하고 임베딩은 로컬 모델을 사용합니다
- `scripts/capability/answer/answer_pipeline/system_prompt.md` Rule 21·22와 `docs/common/process/spectra_operations_rulebook.md` §4.3 — 도메인 어휘 4층 사용 의무
- `docs/capability/answer/flywheel/lessons/taxonomy.yaml`과 `process/flywheel-process.md` — 자기 평가는 정답 기준이 아니며 LLM 한 번의 판정을 정답으로 가정하지 않습니다

</details>
