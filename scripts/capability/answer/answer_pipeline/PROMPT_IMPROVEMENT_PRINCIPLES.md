# SPECTRA 답변-생성 System Prompt 개선 원칙

> **위치/용도**: 이 문서는 `system_prompt.md`(답변 생성 규칙서) 를 **앞으로 고도화·개선할 때 지켜야 할 메타-원칙**이다. `system_prompt.md` 자체는 답변 LLM이 읽는 실행 규칙서이고, 이 문서는 그 규칙서를 *유지보수하는 사람/세션*이 읽는다.

---

## P0. 규칙과 검증을 함께 설계한다

**행동 규칙을 바꿀 때에는 같은 변경에서 검증 방법도 정한다. 근거·인용·필수 산출물처럼 자동 판정할 수 있는 조건은 blocking 검사나 구조적 산출물로 강제한다. 문체·가독성처럼 의미 판단이 필요한 조건은 수동 검토 절차와 담당을 명시한다.** `system_prompt.md` §0.9의 문체 검토가 후자에 해당한다.

- **왜 (실증)**: 2026-06-06 RAN2_case_002 회귀 — `system_prompt`를 "깔끔하게 / release-lock / honest gap" 방향(soft target)으로만 바꾸자, 강제 구조가 없어 모델이 (a) 케이스 매트릭스를 단일 결론으로 축약(조건부 케이스 ①② 소실 = **recall 붕괴**), (b) traceability 압력을 **출처 날조**로 충족(RAN1_case_002에서 인용 TDoc 3건 중 2건이 corpus 부재)했다. **지시문은 강제 구조가 없으면 흡수·왜곡된다.**
- **2계층 정의**: (1) **Doctrine 계층** = `system_prompt.md` 행동 지시 / (2) **Enforcement 계층** = `audit_answer.py` 검사(blocking) 또는 `generate_answer.py`가 강제하는 구조적 산출물(scaffold). 자동 판정할 수 있는 행동은 두 계층을 함께 갱신하고, 수동 검토 대상은 검토 절차를 규칙서에 연결한다.
- **완성 기준 질문**: 새 doctrine 항목을 넣을 때 *"이게 안 지켜지면 무엇이 그걸 잡아내는가?"*에 답하고, 자동 검사의 판정 범위와 수동 검토가 필요한 부분을 구분한다.
- **advisory ≠ enforcement**: 경고만 찍고 통과시키는 advisory check는 강제가 아니다. 회귀를 막으려면 **blocking gate**여야 한다(예: release-scope·grounding은 advisory→blocking 승격 대상).
- **soft target 함정**: "더 깔끔하게 / 짧게 / 단정적으로" 류의 스타일 지시는 강제 없이 주면 **precision↑ recall↓**(또는 fabrication)로 귀결되기 쉽다. 스타일 지시엔 반드시 "무엇을 빠뜨리면 안 되는가"의 강제(케이스 커버리지 검사·grounding 검사 등)를 짝지어라.
- **P5와의 관계**: P5(Rule↔audit 동기화)는 이 원칙의 한 사례다. P0은 Rule뿐 아니라 모든 행동 변경(질문 분해 게이트·verdict 분류·release lock·생성→검증→재생성 루프·grounding 강제)에 적용되는 상위 원칙.

## P1. 중립화 (Neutralization) — 콘텐츠 최우선 원칙

**규칙서는 도메인-중립적이고 근본적이어야 한다. 특정 평가질문의 정답(worked example)을 인라인으로 인코딩하지 않는다.**

- **왜**: (a) live 평가질문에서 따온 예시는 그 질문의 답을 미리 흘려(teaching-to-the-test) — 재생성이 "시스템 능력 검증"이 아니라 자기충족 예언이 된다. (b) 특정 문제에 특화된 예시는 일반화되지 않는다 = 근본 해결책이 아니다.
- **금지(leak)**: release suffix가 붙은 특정 IE명(`*-r16`…)을 예시로 사용 / 특정 spec 섹션번호를 worked answer로 제시 / 특정 feature명을 illustration으로 사용 / 평가질문 답과 일치하는 용어 분해 / 평가·cycle 메타코드(Qn, D-x, cycle-NN).
- **허용**: schematic placeholder(`<spec> §<section>`, `<ieName>`, `-rNN`) / 보편 NR 사실(38.211=PHY base 등) / 내부용어를 **금지 대상으로 나열**하는 negative-example 목록 / SoT 파일 포인터 / WG 이름의 일반적 언급 / 일반적으로 표현된 release-scope discipline.
- **구체 사례는 lessons store로**: 결함의 구체 worked example은 `docs/capability/answer/flywheel/lessons/`(patterns/fix_recipes/antipatterns)에 둔다. 규칙서엔 추상 원칙 + lessons 포인터만.
- **테스트 공정성 self-check**: 규칙서 수정 후 `rg`로 평가질문 특화 토큰을 찾고 발견한 항목을 검토한다. 더 엄밀하게는 "이 프롬프트만 보고 어떤 평가질문을 겨냥했는지 추론 가능한가?" — 가능하면 leak.
- **기계 검사 (P0에 대응)**: P1/P3/P7의 알려진 위반 패턴은 `audit_answer.py --doctrine-scan`(BLOCKING, `run_all_integrity_checks.py`의 `doctrine_neutrality`)으로 검사한다 — eval-case ID(`CP_SW_*`/`CP_modem_*`/`RAN*_case_*`)·cycle 코드·구체 IE의 release 접미사·문서 번호·헤더 provenance cruft를 검출. 이 검사는 코드에 정의한 정규식과 예외 문맥을 판정한다. 구체적인 평가 답을 암시하는 내용인지 여부는 규칙서 전문을 읽고 함께 검토한다.

## P2. Single Source of Truth — 인라인 복제 금지

SoT 파일에 사는 데이터(theme×WG matrix → `cross_wg_retrieval.md`, disjoint/feature → `feature_catalog.yaml`, chapter map → `spec_chapter_map.yaml`, 금지어 실행목록 → `audit_answer.py PRIMARY_FORBIDDEN_TERMS`)는 규칙서에 **포인터로** 참조하고 본문 복제하지 않는다 (drift 방지). 규칙서의 매트릭스·목록 인라인 복제는 곧 답지 leak이자 DRY 위반인 경우가 많다.

## P3. Schematic 예시만

예시가 이해를 돕는다면 도메인-중립 placeholder / 구조적(layer/operation) 형태로 쓴다. 실제 spec번호·IE명은 "retrieve된 chunk에서"라고 지시하되 규칙서 본문엔 넣지 않는다.

## P4. Audience separation

답변 본문(primary)에 시스템 내부용어(Cypher/Neo4j/Qdrant/chunkId/granularity/포트/Rule N/cycle/audit tool명) 노출 금지. (단 §0.0가 헤더에 한해 허용한 제품중립 표기 "vector similarity"/"Knowledge Graph"는 예외.) 실행 목록의 SoT는 `audit_answer.py`.

## P5. Rule ↔ audit 동기화 (FR-022)

자동 판정할 수 있는 forcing function/Rule을 추가하면 **같은 변경에서** 대응하는 `audit_answer.py` check를 추가한다. 의미·문체 판단이 필요한 규칙은 P0에 따라 수동 검토 절차를 연결한다. cycle-02→06에서 6개 forcing function이 audit 없이 추가돼 rule↔audit drift가 난 전례를 반복하지 않는다. (P0의 구체 사례.)

## P6. 번호 = stable ID, not 순서

Rule 번호는 `audit_answer.py`(`check_rule_*`)·정책 문서가 **번호로 참조**한다 → 규칙 추가/삭제 시 **재번호 금지**. 토픽별로 그룹화하므로 번호가 순차적이지 않을 수 있고, 일부 번호(예: 27)는 의도적으로 비워둔다. 규칙은 위치가 아니라 번호로 인용한다.

## P7. Provenance는 헤더가 아니라 lessons store로

규칙 섹션 헤더에 결함-cycle 코드/날짜(`(D16 — added 2026-05-14)` 류) cruft를 남기지 않는다. 그 추적정보는 lessons store + git history가 정본. 헤더는 깔끔한 토픽명만.

## P8. 일반 메커니즘은 per-question 금지

release-scope(§0.2b), Operation×Layer grid(§0.2a), multi-hop 등은 **일반 메커니즘**으로 기술한다. 특정 케이스 프롬프트(`00_prompt_for_new_session.md`)에서 "이 질문엔 이 기법을 써라"고 기법을 사전선택하면 그것도 답지-shaping이다 — 케이스 프롬프트는 질문 + "doctrine 로드·준수"만, 무엇이 쟁점인지·어느 기법인지는 SPECTRA가 §0.1부터 스스로 판단.

---

## 변경 시 체크리스트
0. **자동 판정할 행동 조건은 blocking 검사·구조적 산출물과 함께 바꾸었는가? 문체·의미 판단에는 수동 검토 절차를 연결했는가? (P0)**
1. 평가질문 특화 토큰 검색 결과와 문맥을 검토했는가? (P1)
2. SoT 데이터를 인라인 복제하지 않고 포인터? (P2)
3. 예시가 schematic? (P3)
4. 새 Rule의 자동 판정 조건에는 audit 검사를, 수동 판단에는 검토 절차를 연결했는가? (P5)
5. 번호 재배정 안 함? cross-ref(번호/§) 유효? (P6)
6. 설치한 Python으로 `scripts/capability/answer/answer_pipeline/audit_answer.py --doctrine-scan`을 실행했는가? 답변을 재생성했다면 해당 답변과 원장을 지정한 `--answer <primary> --retrieval-log <log> --strict` 검사, 문체 수동 검토, 관련 경로 검사도 수행한다. 전체 무결성 검사는 `scripts/common/data-integrity/run_all_integrity_checks.py`의 실행 범위와 필요한 서비스를 확인한 뒤 수행한다.

## 정본 위치
이 원칙들의 운영 SoT 분산: 2계층 강제(P0) ↔ 진단 `02_regen_regression_diagnosis.md` + lessons store(antipattern/pattern) / 중립화·audience(P1/P4) ↔ `system_prompt.md §0.5` 및 `OUTPUT AUDIENCE & ARTIFACT SEPARATION` + `lessons/`(P-011 등) / rule↔audit(P5) ↔ `system_prompt.md` "Rule↔audit sync policy (FR-022)" / 번호(P6) ↔ `system_prompt.md` "## Critical rules" 노트. 본 문서는 그 메타-원칙의 모음·진입점.

## 부록: 원칙을 정한 배경

> **신설 배경 (2026-06-06)**: RAN2_case_002 피드백 대응 중, 규칙서에 특정 평가질문의 정답(worked example)이 포함되어 있어 재생성 평가의 공정성에 영향을 주는 문제를 확인했다. 해당 사례를 별도 교훈 기록으로 옮기고 규칙서는 일반 원칙으로 정리했다.
> **P0 추가 배경 (2026-06-06)**: 같은 날 RAN2_case_002에서, soft-target 프롬프트 변경("깔끔하게")만으로 답변 품질이 **회귀**(조건부 케이스 소실=recall 붕괴 + 출처 날조=fabrication)하는 것을 관측 → "모든 행동 변경은 enforcement 게이트와 짝지어야 한다"를 **P0(가장 근본)**으로 승격. 진단 정본: `docs/capability/answer/cases/sr_standards_board/RAN2_case/case_002_rrm_pbch_decode_intra_inter_ssb_csirs/02_regen_regression_diagnosis.md`.
