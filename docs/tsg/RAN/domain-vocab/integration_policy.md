# Domain Vocab Integration Policy (4-layer)

아래 상태·수치는 개발 기준선의 기록입니다. 현재 PC에서 ‘vocab 활용’ 완료를 선언할 때는 구축한 WG·사전과 실제 검색 입력을 대상으로 같은 4층 계약을 검증하고 로컬 실행 기록에 결과를 남깁니다.

> SoT — 도메인 용어를 답변 파이프라인에 통합하는 방식. CLAUDE.md·system_prompt Rule 21/22 가 본 문서를 가리킨다.
> 도메인 어휘의 코드 호출·검색 문맥 전달·답변 적용·사전 매핑을 함께 검증하는 운영 계약입니다.

## 네 단계 통합 기준: "vocab 활용" 선언은 L1~L4 모두 PASS일 때 사용

| Layer | 의무 | 상태 | 검증 도구 |
|---|---|---|---|
| **L1 코드** | 사전의 활성 용어·동의어를 실제 스냅샷 생성에 사용 | `generate_answer` → `build_vocab_snapshot` → `_activated_groups`·`_expanded_queries` | `test_retrieve.py`·실제 호출 경로 대조 |
| **L2 LLM context** | retrieval log 에 `_domain_vocab` 필드 첨부 | ✅ `generate_answer.build_v3_retrieval_log` | `test_retrieve.py` |
| **L3 system_prompt** | Rule 21/22 (vocab consultation) | ✅ `system_prompt.md` Rule 21/22 + §0.4 item 1 | grep |
| **L4 사전 데이터** | critical term의 `ts_terms` 등재율 ≥ 50%와 capability alias 등재 여부 | ✅ 기록 당시 **12/12 (100%)** 등재 — base+5 WG; 현재 판본은 audit 재실행으로 확인 | `audit_capability_mapping_coverage.py` |

## 규칙

1. **"vocab 활용" 선언 = 4-layer 모두 PASS.** 한 단계의 수정만으로 전체 흐름에 반영되었다고 판정할 수 없으므로 네 단계의 검사 결과를 함께 확인한다.
2. **새 답변 파이프라인 추가 시**: 네 단계 점검(L1 함수 호출 → L2 컨텍스트 첨부 → L3 프롬프트 지침 반영 → L4 사전 등재 순).
3. **dead code 0건**: 함수 정의와 실제 호출부를 같은 변경에 포함 (`check_dead_code.py --strict`).
4. **통합 테스트 의무**: vocab 관련 코드 변경 시 `test_retrieve.py` 케이스 추가.
5. **부분 문자열 오탐 검사**: 단순 `term.lower() in q_lower`의 오탐 사례('CE'가 'procedure' 안에서, 'AR'이 'parameter' 안에서 일치하는 경우)를 확인하고, 단어 경계 정규식을 적용한다.

## Stage 2 (사전 보완) — 상태 정합화 (실측)

아래 수치는 당시 사전 판본에서 측정한 기록입니다. 현재 사전의 게이트 충족 여부는 `python3 -B scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --strict`로 확인합니다. 이 도구는 critical term의 `ts_terms` 정확 등재율과 alias 개수를 셉니다. 개별 alias의 의미적 정확성은 원문·매핑 계약과 대조하고, 실제 답변 활용은 해당 실행의 컨텍스트와 답변을 함께 확인합니다.

- **critical term 등재와 capability alias 수**: `audit_capability_mapping_coverage.py` 실측 = base v1.1.0 + RAN1~5 v2.2.0 전부 **critical term coverage 12/12 (100%)**, ts_terms 175(base)/729(RAN1)/~400(RAN2~5), capability_aliases 36. 당시 등재 게이트(≥50% critical) 충족.
  - 사전 확장: critical 12 너머의 **수백 IE 전수 등재**도 [AGENTS.md §3.1](../../../../AGENTS.md)에 따라 에이전트가 직접 결정한다. 자동 추출 후보의 원문·매핑 계약·출처를 대조하고 독립 검토와 실제 통합·회귀 검사로 확인한 항목을 반영한다. 검토 주체와 실제 검증 범위를 기록하며, 사람의 검수를 수행했다는 주장은 실제 사람 검수 결과가 있을 때만 남긴다. 게이트 충족과 별개의 보강 작업이다.

## 관련

- 사전 데이터: `ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json`, `ontology/config/domain_synonyms_base.json`
- 사전 재생성·검증: `scripts/tsg/RAN/domain-vocab/README.md`; 설정 파일: `ontology/config/README.md`
- system_prompt: Rule 21/22, §0.4 item 1, §0 audience(alias 미등재 시 도메인 친화 표현, field명 노출 금지)
- 답변 적용 정본: `scripts/capability/answer/answer_pipeline/system_prompt.md`의 Domain vocabulary consultation discipline 및 Rule 21·22
