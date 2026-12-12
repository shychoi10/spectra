# SPECTRA 운영 규칙서 — 작업별 필수 참조

이 문서는 SPECTRA의 데이터 구축·온톨로지·답변 작성에 적용하는 상세 운영 규칙입니다.
해당 작업을 시작할 때 §3·§4를 읽고, Cypher 작성과 단계 선택에는 §5.1·§5.5를 함께 적용합니다.
공통 원칙과 안전 기준은 [공통 실행 지침](../../../AGENTS.md)이 정본이며, 기존 참조에서
사용하는 이 문서의 §번호를 유지합니다.

이 문서에서 **WG는 워킹그룹**, **CQ는 구축 결과를 확인하는 검증 질문**,
**Spec은 각 Phase의 구현 계약을 정한 설계 문서**를 뜻합니다.
**정본(SSoT·SoT)**은 같은 규칙이나 수치를 중복 관리하지 않고 기준으로 삼는 한 곳입니다.
**게이트(gate)**는 다음 단계로 진행하기 전에 통과해야 하는 검사이고,
**probe**는 근거를 찾기 위한 의미검색 요청입니다.

답변 작성·감사에서는 `scripts/capability/answer/answer_pipeline/system_prompt.md` §0.8a~d와
`docs/capability/answer/flywheel/lessons/taxonomy.yaml` R36~R41을 함께 읽습니다.

## §3. 데이터 구축 작업

### 3.1 설계 문서와 구현을 함께 관리한다

RAN1~RAN5 모두 현행 Spec을 구현 계약으로 삼고, 코드를 고치기 전에 해당 문서를 읽습니다.
Spec·원문·실측 결과가 다르면 원인을 추적하고, 수정할 계층을 결정해 계약과 구현을 함께 맞춥니다.
기술적 판단의 위임 범위와 검증 의무는 [공통 실행 지침 §3.1](../../../AGENTS.md)을 따릅니다.
설계 문서의 위치는 `docs/tsg/RAN/formal/RAN{1~5}/*/design-spec/`입니다.

이 권한과 검증 의무는 RAN1~RAN5에 동일하게 적용합니다.

에이전트가 직접 수행할 수 있는 변경은 다음과 같습니다.

- V-ID 인용, 오탈자, 형식, 측정값·Appendix, 설명, 파일명·README·Step 문서와 코드의 정정
- cardinality(예: `0..1`에서 `0..*`로 변경), 속성·관계·클래스, CQ와 게이트·검증 절차의 변경

의미를 바꾸는 변경은 원문·Spec·코드·실측을 대조해 결정합니다. 변경 이유와 영향 범위를 기록하고,
관련 문서·산출물을 갱신한 뒤 반례·회귀 검사를 실행합니다. 실패를 숨기기 위한 기준 완화나
실측에 맞춘 기준값의 자동 갱신은 허용하지 않습니다.
Appendix 수치를 갱신할 때는 산출 스크립트와 측정 시점을 커밋·보고에 적고 실제 결과를 사용합니다.

### 3.2 WG별 근거로 설계 문서를 작성한다

RAN2~RAN5의 Spec을 작성할 때 RAN1은 품질 비교의 기준으로 사용합니다.
`cp spec.md`, `sed 's/RAN1/RAN3/g'` 같은 복사·일괄 치환이나 도메인 단어만 바꾸는 방식으로
설계 문서를 만들지 않습니다. 먼저 [사전 조사 체크리스트](spec_writing_process_checklist.md)를
기록하고 해당 WG의 자료·요구사항·고유 특성을 확인합니다.

작성 후에는 다음 항목을 모두 확인합니다.

1. `scripts/common/validation/`의 `wg_defaults_audit.py`와
   `spec_residue_audit.py --wg RAN{N} --strict`에서 잔존 항목이 0건인지 확인합니다.
2. 다른 WG의 핵심 규격 번호나 도메인 약어가 잘못 남아 있는지 문맥과 대조합니다.
3. Appendix A의 모든 수치를 해당 WG에서 다시 측정하고, RAN1의 수치가 남아 있지 않은지 확인합니다.
4. 예시의 TDoc·CR 인스턴스가 해당 WG의 실제 입력에 존재하는지 확인합니다.
   입력 위치는 `data/corpus/tsg/RAN/formal/{meetings,change-requests}/RAN{N}/derived/`입니다.

스크립트 출력과 실제 입력의 대조 결과로 완료를 기록합니다. 잔존 문제가 발견되면
같은 유형의 항목도 함께 검사해 수정합니다.

### 3.3 각 Phase를 같은 절차로 진행한다

RAN2~RAN5의 각 Phase는 다음 순서로 진행합니다.

1. 해당 WG의 자료를 조사하고 고유 특성을 정리합니다.
2. 해당 Phase의 Spec 형식과 Step 구조에 맞춰 설계합니다. Appendix A는 실측 후 완성합니다.
3. [Spec 작성·검증 절차](spec_writing_process.md)에서 자료 유형에 해당하는 검증표의 모든 항목을 검사합니다.
   KG Phase(1~5)는 KG 검증 항목을, VDB Phase(6~9)는 전용 검증 항목을 적용하고,
   그 밖의 Phase는 해당 Spec의 검증 조건과 CQ를 함께 확인합니다.
4. 해당 처리 단계의 스크립트를 구현합니다.
5. 해당 Phase 폴더의 README·Step 문서를 작성합니다.
6. 결과를 입력·Spec과 전부 대조하고 CQ를 실행합니다.
7. 실측 결과를 Appendix A에 반영합니다.

Spec 형식은 같은 문서의 [Markdown 문서 형식](spec_writing_process.md#markdown-문서-형식)을 따릅니다.
같은 목적의 스크립트·결과를 중복 생성하거나 별도 분석 JSON(`quality_check`·`pre_analysis`)을
추가하지 않습니다. 문서는 해당 Phase 폴더에서 관리하며, RAN1의 파일 유무만으로 필요한
처리를 생략하지 않습니다.

| 항목 | 위치 |
|---|---|
| CQ 정의 | `scripts/common/bootstrap/seeds/formal-cq/{WG}/phase-{P}.json` |
| 로컬 CQ 실행 입력 | `logs/tsg/RAN/formal/{WG}/phase-{P}/cq_test_dataset.json`, 설치 준비 단계에서 CQ 정의로 생성 |
| 관계·속성 이름 | `ontology/schema/tdoc-ontology.ttl` |
| 회의 보고서 파싱 결과 | `ontology/output/tsg/RAN/formal/parsed_reports/RAN{N}/*.json` — WG별로 구분하며 버전 접미사 없이 관리 |

### 3.4 WG 전체 구축의 완료를 검수한다

WG 전체 구축의 완료를 선언하기 전에는 [엄밀 검수 안내](../../tsg/build/process/rigorous_review_guide.md)에
따라 Phase 0~11의 다음 다섯 영역을 확인합니다. 선택한 일부 범위의 인수 결과는 실행 계획에
명시한 범위로 기록합니다.

1. Spec을 줄 단위로 읽습니다.
2. `scripts/tsg/RAN/formal/{WG}/phase-{N}/`의 코드를 읽고 Spec과 항목별로 대조합니다.
3. 문서의 수치·경로를 모두 확인하고 수치는 다시 측정합니다.
4. Neo4j의 노드·관계와 Qdrant의 포인트·payload를 실제 조회합니다.
5. CQ 전체와 결과 파일을 읽고, 재실행에서 모든 문항이 통과하는지 확인합니다.

일부 문자열 검색이나 이전의 요약·문서 수치만으로 전체 검수를 대신하지 않습니다.
실패 항목은 원인을 수정한 뒤 재검증합니다. 검수 결과의 위치는
`logs/common/{WG}/verification/full-review/`입니다.

### 3.5 Phase 완료 조건을 확인한다

소량 검증과 선택 범위 구축은 [설치 안내 5절](internal_install_guide.md#5-소량-통합-검증과-실제-구축-범위)의 경로별 완료 기준을 따릅니다.
전체 Phase를 구축하거나 Phase 구현을 변경할 때는 다음 기준으로 실행 증거와 검사 결과를 확인합니다.
자율 실행에도 같은 기준을 적용합니다.

- 해당 Phase의 전체 스크립트를 열거하고, 대상 WG의 진입점과 그 진입점이 호출하는 공통 구현·설정이 준비됐는지 확인합니다.
- 비교 기준 WG와 대상 WG의 `figures.json`·`tables.json`·`equations.json` 처리 경로를 항목별로 대조합니다. 서로 다른 처리에는 해당 WG의 입력 특성과 설계 근거가 있는지 확인합니다.
- 파싱·적재·CQ의 수치와 문서의 수치를 실제 결과에 대조합니다.
- 같은 유형의 과거 결함과 교훈을 적용했는지 확인합니다.

Phase 0에서는 회의와 TDoc 목록이 정규화 후 일대일로 대응하고, 목록을 읽을 수 있으며,
DOC→DOCX 변환과 재다운로드가 필요한 입력의 처리가 완료됐는지 확인합니다.
Phase 사이에서는 Spec·TTL·구현·문서·Neo4j·Vector DB의 대응과 수치를 대조하고,
검증 실행이 생성하는 `logs/common/verification/`에 결과를 남깁니다.
CQ는 전 문항이 통과해야 다음 Phase로 진행합니다. 결과 파일 없는 PASS나 실패의 임의 면제는 인정하지 않습니다.

### 3.6 재임베딩의 범위와 복구 방법을 정한다

재임베딩 작업은 [재임베딩 정책](../../tsg/build/standards/reembedding_policy.md)을 먼저 읽고 진행합니다.

1. 원본·적재 식별자를 대조해 영향을 받은 청크를 찾고, 선별 재처리를 먼저 검토합니다.
   `audit_extraction_completeness.py`의 유형별 집계와 `validate_chunk_quality.py`의 청크 품질 진단을 참고합니다.
2. 현재 검사가 통과한다면 변경이 필요한 근거부터 확인합니다.
3. 5~10개 예제로 변경 전후를 비교하고 처리 비용을 산정합니다. 1만 청크를 넘는 전체 재처리는
   마지막 수단으로 검토하며, 사용자가 요청한 경우에도 근거·대안을 제시해 확인받습니다.
4. 이름 변경은 Qdrant alias, 메타데이터 변경은 payload 갱신, 일부 오류는 부분 재임베딩으로
   처리할 수 있는지 검토합니다. 컬렉션별로 판단합니다.
5. 삭제 전에 snapshot과 alias 복구 계획을 준비합니다.
6. 청커·모델 교체로 청크 경계가 바뀐다면 기존 `chunkId`를 참조하는 앵커·산출물도 같은 실행에서
   재생성합니다. 재생성한 모든 참조가 실제 컬렉션의 청크를 가리키는지 확인합니다.

## §4. 온톨로지와 답변 시스템

### 4.1 엔티티와 Feature를 구분한다

엔티티 레이어는 `RRCParameter`·`CapabilityItem`·`Procedure`·`PerformanceRequirement`·
`ConformanceTest`의 다섯 클래스로 구성되며, `Feature`는 별도로 관리합니다.
엔티티는 `tdoc:definedInSection`으로 Section과 다대다로 연결하고, 역방향은 `tdoc:hasEntity`입니다.
`Procedure`는 `prov:Plan`의 하위 클래스입니다.

Feature의 `usesIE`·`hasCapability`·`hasProcedure`·`hasPerfRequirement`·`hasConformanceTest`는
모두 `hasComponent`의 하위 속성입니다. `tdoc:granularity`는 항목 단위의 `item`과 기존 절 단위의
`section`을 구분합니다. `tdoc:disjointWith`는 서로 다른 Feature의 인용을 구분하는 대칭 관계이며,
OWL 클래스의 배타성 선언과 구별합니다. 보조 식별자는 `procedureName`·`perfReqName`·`testCaseId`·
`asn1ChunkId`이며, `asn1ChunkId`는 Qdrant 청크를 연결합니다.

클래스·속성을 변경하면 영향을 받는 Spec·Phase README·공통 실행 지침·
[온톨로지 안내](internal_ontology_guide.md)와 로컬 변경·검증 기록을 함께 갱신합니다.
RAN1~RAN5에서 TTL의 `subClassOf` 추론과 Qdrant `classType`·Neo4j label의 대응을 확인합니다.
공통 카탈로그 `ontology/config/feature_catalog.yaml`의 검수 상태는 `curation_metadata`로 확인합니다.
Feature 관계의 적재 입력은 현재 원문·판본·위치·SHA를 연결한 검토 manifest입니다.
준비와 적재 절차는 [온톨로지 안내](internal_ontology_guide.md#개인-원문에서-검토-입력-만들기)를 따릅니다.

Phase 3의 구조 적재 단계 `p3.load`는 WG별 `neo4j/01_load_ts_structure.py`를 실행합니다.
Step 8의 `p3.entities`는 `entity-loader/99_run_all.py`를 통해 `01~06`의 여섯 적재기를
차례로 실행하며, `p3.load`가 만든 절과 Phase 7의 벡터 컬렉션을 읽습니다.
entity 적재는 `stages.yaml`의 선행 조건인 `p3.load`·`p7.aux`와,
RAN3·RAN5에서는 `p7.p12`까지 완료한 상태에서 실행합니다.
전체 실행 순서는 단계 레지스트리와 실행 계획을 따르며, Phase 10·11의 신규 Release
처리에서도 같은 입력·선행 조건을 확인합니다.
`audit_entity_coverage.py`의 E-01~07과 `audit_script_header.py`를 사용하고,
통합 검사 등록은 `run_all_integrity_checks.py`에서 확인합니다.
SHACL은 `tdoc-ontology-shapes.ttl`로 관리하며 현재 shapes·core 헤더는 `7.3.0`을 참조합니다.

엔티티 레이어 세대 `3.0`과 온톨로지 SemVer `7.3.0`은 서로 다른 버전 축입니다.
다섯 클래스 구조는 온톨로지 `3.0.0`에 도입됐습니다. `4.x`는 release별 Spec 허브,
`5.0.0`은 최상위 절에 한정한 `hasSection`과 `Procedure`의 `prov:Plan` 정렬,
`6.0.0`은 출처 식별자의 domain 추론·Feature 구성 범위 정렬,
`7.0.0`은 출처 단언·근거 조각·문서별 결정 처분·검증된 TR 영향의 계약을 추가한 버전입니다.
`7.1.0`은 등록 의제와 실제 보고 의제를 서로 다른 관계로 나누었고,
`7.2.0`은 Section의 `specNumber`를 소속 release-키 Spec의 `specNumber` 사본으로 정의하고 그 존재와 일치를 SHACL로 검사합니다.
`7.3.0`은 복합 그림의 대표 파일 외에 추가 부품 파일을 연결하는 선택 속성 `moreFilePaths`를 추가합니다.
현재 PC의 적재 현황·핵심 IE 검증 결과는 해당 실행의 로컬 기록으로 관리합니다.
설계·교훈은 온톨로지 안내와 `docs/capability/answer/flywheel/lessons/`를 따릅니다.

### 4.2 버전·헤더·파일 이름을 관리한다

온톨로지 변경은 SemVer로 구분합니다.

| 구분 | 변경 예 |
|---|---|
| MAJOR | 클래스 삭제, `subClassOf` 변경, domain·range 축소, IRI 변경 |
| MINOR | 기존 사용과 호환되는 클래스·속성 추가 |
| PATCH | 주석·label·오탈자 정정 |

TTL을 변경할 때 `owl:versionInfo`·`owl:versionIRI`·`owl:priorVersion`을 함께 갱신하고,
커밋에 `(M/m/p)` 태그를 사용합니다. 상세 기준은 [버전 관리 기준](../standards/versioning_standard.md)을 따릅니다.

신규 Python 스크립트는 shebang `#!/usr/bin/env python3` 다음에 목적을 설명하는 docstring을 둡니다.
첫 줄은 `<filename> — <목적>`으로 적고 `Spec:`·`Ontology:`·`Cycle:`·`배경:`·`사용:`·`LLM 호출:`
필드를 사용합니다. `audit_script_header.py`의 S-01~06으로 확인하며, 신규 파일은
`--new-only --strict`를 모두 통과하고 기존 파일도 수정할 때 정정합니다.
Python의 선언 순서는 docstring→`from __future__ import annotations`→`__version__`→import입니다.

파일 이름은 기능으로 정하고 `_v<N>`·`v<N>` 접미사를 붙여 복사본을 늘리지 않습니다.
변경은 같은 파일에 반영하고 Git 이력·docstring의 `## Changelog`로 추적합니다.
파일명 검사는 `audit_filename_versioning.py`와 통합 검사에서 수행합니다.

### 4.3 도메인 어휘를 네 계층에서 확인한다

[도메인 어휘 통합 정책](../../tsg/RAN/domain-vocab/integration_policy.md)이 정본입니다.
어휘 활용은 코드 호출(L1), 조회 기록 전달(L2), 답변의 Rule 21·22 적용(L3), 사전 매핑(L4)을
함께 확인합니다. 한 계층만 수정한 상태를 전체 적용 완료로 기록하지 않습니다.

L4의 critical 12개 검사는 전부 통과해야 합니다. 이 기준은 base와 다섯 WG의 `2.2.0` 실측을
바탕으로 하며, 현재 PC의 적용 상태는 선택한 사전·검색 입력으로 다시 확인합니다.
더 많은 IE를 추가할 때도 §3.1에 따라 원문·매핑 계약을 대조하고 독립 검토·회귀 검사를 수행합니다.
기본 사전은 `ontology/config/domain_synonyms_base.json`과 WG별 사전입니다.
답변 적용 규칙은 `system_prompt.md` Rule 21·22와 위 통합 정책을 따릅니다.

### 4.4 피드백으로 시스템을 개선한다

정본은 `docs/capability/answer/flywheel/`이며, 실행 절차는
`.claude/skills/flywheel-cycle/SKILL.md`에 있습니다. `lessons/`는 결함 분류(`taxonomy`, R),
패턴(`patterns`, P), 수정 절차(`fix_recipes`, FR), 재발 패턴(`antipatterns`, AP)과 집계를 관리합니다.

기본 절차는 ① 결함 목록 확정, ② 근본 원인 진단, ③ 시스템 층 수정,
④ 승인 에이전트의 답변 재생성, ⑤ 자동 감사, ⑥ 별도 검토자 재유도,
⑦ 관련 문서 정합, ⑧ 외부 검수, ⑨ 교훈 저장소 갱신입니다.
⑥ 뒤의 추가 단계 ⑥a에서는 `evaluate_evolution.py`로 회귀가 0건인지 확인한 뒤
⑦로 진행합니다. 별도 검토자는 기존 답변·지적을 보지 않고 질문과 표준 본문으로
판정과 핵심 수치를 다시 확인합니다.
정합성 갱신 대상은 [개선 절차](../../capability/answer/flywheel/process/flywheel-process.md)
§3⑦의 표에서 바꾼 영역별로 확인합니다. 누적 수치는 `stats.yaml` 한 곳에서 관리합니다.

모델 호출은 [공통 실행 지침 §1.2](../../../AGENTS.md)를 따릅니다. 사용자가 정한 업무·데이터
범위 안의 결함 분류·교훈 갱신은 같은 지침 §3.1의 기술적 판단·검증 의무를 적용합니다.
새 업무 범위나 외부 검토 요청·자료 전달은 사용자와 확인합니다.
재발 패턴의 등록 건수가 0이라는 사실만으로 안전성을 판단하지 않습니다.

### 4.5 사용자 답변과 내부 검토 기록을 구분한다

사용자에게 전달하는 답변은 표준 엔지니어가 이해할 수 있는 도메인 설명과 원문 인용으로 작성합니다.
시스템의 저장소·검사·처리 단계 이름은 별도의 검토 기록에 둡니다.

| 구분 | 내부 검토 기록에 두는 표현 | 사용자 답변에서 설명할 내용 |
|---|---|---|
| 시스템 명명 | `entity-aware`·엔티티 레이어·Flywheel | 실제 동작·조건·근거 |
| 그래프 내부 | `Cypher MATCH`·`Neo4j`·`granularity`·`definedInSection`·포트·`asn1ChunkId` | 규격과 정의 위치 |
| 벡터 저장소 | `Qdrant`·`chunkId`·컬렉션 이름·검색 payload | TS 원문과 인용 위치 |
| 감사 | Rule 번호·`audit_answer.py`·`items_extracted`·`domain_vocab_gaps` | 검증된 도메인 설명 |
| 작업 이력 | Appendix·Phase·cycle·자체 평가 표기 | 현재 질문에 대한 설명 |
| 파티션·사이트 | DB 파티션 별명·포트 | `3GPP RAN1 PHY`·`RAN2 RRC`처럼 분야를 나타내는 표기 |

`q*.md`는 사용자 답변, `q*_audit_trail.md`는 주장별 근거·검토 기록입니다.
새 데이터 계층을 반영했다면 그 근거로 본문을 재생성합니다. 기존 본문에 부록만 추가한 결과로
데이터 활용을 입증하지 않습니다.

본문에서 다음 정규식으로 내부 용어를 점검하고, 해당 표현이 발견되면 도메인 설명으로 고칩니다.
`audit_answer.py`의 `PRIMARY_FORBIDDEN_TERMS`도 같은 목적의 검사를 수행합니다.

```bash
grep -iE "Cypher|Neo4j|Qdrant|chunkId|granularity|definedInSection|entity.layer|v3\.0|Appendix.V|Rule [0-9]+|audit_|self.bias|Phase [A-Z]|cycle-[0-9]+|결정 ?수량|deciding.quantit|binding.triple|verdict|FQ[0-9]|\bfloor\b|\bcorner\b" answer.md
```

`결정 수량`·`deciding-quantity`·`binding triple`·`verdict`·`FQ` 번호·`floor`·`corner`는
§0.8의 검토용 표현이므로 검토 기록에 둡니다. 문체 기준은 R42·P-046·FR-047과
답변 규칙서 §0.9를 함께 따릅니다. `case`(원문과 동일한 H1)와 도메인 용어 `duplex`는 이 규칙의 예외입니다.
규칙 변경 시 공통 실행 지침, `patterns.yaml` P-011, `fix_recipes.yaml` FR-011,
`taxonomy.yaml` R11, `flywheel-cycle/SKILL.md`의 답변 재생성 단계를 함께 갱신합니다.

### 4.6 관련 WG를 함께 검색한다

정본은 [WG 간 검색 기준](../../capability/answer/standards/cross_wg_retrieval.md)의 주제·WG 매핑입니다.
BFD·codebook·TCI·mobility처럼 여러 계층에 걸친 질문은 관련 WG를 함께 검색합니다.
특히 RRM 성능 요구사항의 RAN4 TS 38.133을 확인합니다.
규격에서 컬렉션으로 가는 매핑은 `spec_chapter_map.yaml`의 `wg` 필드를 사용하며,
답변 규칙서 Rule 23을 적용합니다.

### 4.7 다른 Feature와 Capability 원문을 구분한다

정본은 `ontology/config/feature_catalog.yaml`의 `disjoint_feature_groups`와
Feature별 `disjoint_with`입니다. Rule 25는 LTM과 CHO·CPC·CPAC처럼 같은 위치에 정의된
별개 Feature를 인용할 때 구분 표기를 요구합니다.
Rule 26은 Capability의 `items_extracted` 중 원문 인용이 50% 이상인지 확인합니다.
메타데이터만으로 내용을 대신하지 않으며 `audit_answer.py`의 Rule 25·26 검사를 적용합니다.

### 4.8 답변 규칙과 검사를 함께 적용한다

모델 호출은 [공통 실행 지침 §1.2](../../../AGENTS.md)를 따릅니다. 답변 작성 전에는
`scripts/capability/answer/answer_pipeline/system_prompt.md`의 §0과 Rule 1~35를 읽습니다.
Rule 27은 결번이므로 실제 규칙은 34개입니다. 여기의 Rule 번호는 답변 규칙서 내부 번호이며,
이 운영 규칙서의 절 번호와 구별합니다. 새 세션에도 같은 기준을 적용합니다.

§0.8에서 다루는, 답변을 서둘러 확정하는 오류(closing pressure)는 다음 역할로 관리합니다.

| 문서 | 읽는 시점과 역할 | 갱신 기준 |
|---|---|---|
| `system_prompt.md` §0.8a~d | 답변 작성·감사 전에 읽는 실행 규칙과 완료 조건 | 합성 규칙이 바뀔 때 |
| lessons `taxonomy.yaml` R36~R43 | 오류 유형·원인·검증 근거 | 합성 규칙과 함께 |
| 공통 실행 지침 §0.8 | 해당 전문을 읽는 조건과 공통 원칙 | 참조 조건·공통 원칙이 바뀔 때 |

아래는 규칙과 검사 함수를 찾기 위한 색인입니다. 판단·실행에는 위 전문을 적용합니다.

| 검사 대상 | 확인하는 내용 | 검사 함수·관련 규칙 |
|---|---|---|
| 검색 범위 | 의미검색, 어휘 분해 probe 2개 이상, 목차 기반 탐색, 절 부재 주장 전 확인 | `check_rule_29/30`; Rule 29·30, R28; blocking |
| 도입 Release의 근거 | 권위 있는 3GPP 판본 기록의 원문·정확한 V-number. 표식 부재로 도입 시점을 추정하지 않음 | `check_release_provenance`; §0.4 7c, R20; advisory |
| 질문의 Release 범위 | 요청 판본의 내용과 이후 판본의 추가 내용을 구분 | `check_release_scope_leak`; §0.2b, R23; advisory |
| 외부 규범 문서 인용 | 해당 문서의 권위·정확한 위치·원문 인용. 같은 내용은 로컬 원문 우선 | `check_external_normative_citation`; §0.8a-iii·§0.4 7d·Rule 1(C), R31; blocking |
| 권위 있는 출처 간 충돌 | 원문 내용의 우선순위를 유지하고 충돌이 확실성에 미치는 영향을 구분 | `check_conflict_adjudication`; §0.8a, R30; blocking |
| 결정 근거의 부재 | 결론을 가르는 원문 근거가 없을 때 단일 결론의 확실성을 제한 | `check_decisive_absence_overclaim`; §0.8a-iv, R32; blocking |
| 동등한 규범의 불일치 | 수치가 정해져도 남아 있는 규칙 간 불일치를 함께 설명 | `check_coequal_normative_demotion`; §0.8a-vii, R36; blocking |
| 충돌 범위의 과장 | 같은 전송 조건에 함께 적용되는지 확인하고, 서로 다른 전송 조건을 충돌로 확대하지 않음. 변경 요청의 필요 여부는 표준화 조직의 판단과 구분 | `check_coequal_normative_overescalation`; §0.8a-viii, R37; blocking |
| 최악 조건의 실현 가능성 | 표준이 허용하는 최악 조건의 실행 방법·지연·불가능 조건을 구체적으로 대조 | `check_worstcase_feasibility_normalization`; §0.8b, R38; blocking |
| 다른 RAT·규격 계열의 전제 | 질문의 전제를 관련 계열 원문에서 검토하고, 현재 로컬 자료에 없다는 이유로 기각하지 않음 | `check_crossrat_premise_dismissal`; §0.8c, R39; blocking |
| 복수 해석의 축소 | 전체·개별 요소 등 복수 해석을 구분하고 조건·예제로 판단 범위를 설명 | `check_reading_collapse_overclaim`; §0.8d, R40; blocking |
| 검토하지 않은 쟁점의 단정 | 각 쟁점의 절에서 계산·조건 분기·정확한 조항과 값으로 판단 근거를 제시 | `check_categorical_corner_overclaim`; §0.8 ROOT, R41; blocking |
| 식별자별 정의 위치 | 해당 식별자 자신의 정의 구절·위치를 사용하고 이웃 항목의 위치를 그대로 적용하지 않음 | `check_attribution_defining_receipts`; Rule 31, R43; blocking |
| 반환 hit의 처리 | 모든 hit의 채택·기각 사유와 최상위 hit의 열람 기록을 확인 | `check_rule_33_hit_disposition`; Rule 33, R44; blocking |
| 독립 검토 | 지적 사항을 답변 자체가 아닌 다시 확인한 근거로 판정 | `check_review_independence`; §0.10, R45; blocking |
| 원문 인용의 출처 | 본문의 인용을 가져온 본문과 주장별 근거에 연결. 외부 인용은 지원하는 웹·PDF 검증 기록 사용 | `check_answer_quote_provenance`; §0.11, R47; blocking |
| 가져온 본문의 사용 | 적재한 chunkId별로 검사 대상 규범 문장을 사용하거나 미사용 사유를 기록 | `check_fetched_body_consumption`; §0.11, R48; blocking |

`blocking`은 진행을 차단하는 검사이고 `advisory`는 검토 참고용 검사입니다.
R41은 특정 표현에 한정하지 않고 검토하지 않은 쟁점의 단정을 다룹니다. 결정에 필요한 수치와
그 수치의 조항을 연결하고, 무게중심이 외부 규격에 있으면 해당 원문을 우선해 깊이 확인합니다.
각 쟁점은 E1(결론을 가르는 수치의 이름·조항 위치·계산), E2(조건별 분기와 적용 범위),
E3(규격 식별자·정확한 절 또는 표·값의 연결) 중 해당하는 근거로 검토합니다.
E1의 수치가 로컬 원문 밖에 있다면 외부 원문을 조회해 그대로 인용합니다.
다른 쟁점에서 수행한 계산으로 현재 쟁점의 검토를 대신하지 않습니다.
관련 토큰은 `UNWORKED-CORNER`이며, 정규식 검사는 거친 탐지 수단입니다.
게이트 종료 코드 0과 함께 실제 근거 연결·독립 재유도 결과를 확인해야 완료로 판단합니다.
기존 R36~R40과는 별개의 관점이며, 검사 개수 증가로 해석하지 않습니다.

R44에서 최상위 hit는 열람 길이(`read_chars`·`len` 등)와 처리 사유가 모두 필요합니다.
다른 hit는 사유로 처리 이력을 남깁니다. 일괄 사유만으로 최상위 hit의 열람 확인을 대신하지 않습니다.
R48은 chunkId 단위로 가져온 본문 안의 검사 대상 규범 문장을 대조합니다.
관련 토큰은 각각 `UNTRIAGED-HIT`와 `UNCONSUMED-DECISIVE`입니다.
R45·R47의 차단 토큰은 `REVIEW-INDEPENDENCE`·`QUOTE-PROVENANCE`입니다.

질문 한 건은 케이스 한 개로 관리합니다(R46). 추가 질문은 새 케이스로 만들고,
검증을 통과한 기존 결과를 요청 없이 다시 열어 변경하지 않습니다.
이 규칙은 별도의 신규 게이트가 아닌 작업 범위의 절차입니다.

이 색인은 산문 설명이 필요한 일부 규칙을 다룹니다. 모든 R번호와 `gate_fn`·`blocking_token`·tier의
대조표는 `lessons/rule_registry.yaml`이 정본이며, `counts`는 실측과 대조하고 `unmapped`에는
선언된 공백을 기록합니다. 이 색인에 없다는 이유만으로 미등록으로 판단하지 않습니다.

`generate_answer.py`는 로컬 임베딩을 사용하는 검색 문맥 생성기·근거 검증기이며,
Qdrant·Neo4j의 근거를 단일 파일로 준비합니다. 최종 작성과 `score_answers.py`·`verifier_loop.py`의
판정은 회사 승인 에이전트가 수행하며 공통 실행 지침 §1.2의 호출 범위를 적용합니다.

## §5.1 / §5.5 조회와 단계 구성

### 5.1 시간 순서는 기본적으로 최신 자료부터 정렬한다

Cypher의 시간 기반 정렬은 `m.meetingNumberInt DESC`·`tdocNumber DESC`처럼 최신 우선으로 작성합니다.
사용자가 오래된 순·역사·처음부터·초기를 명시한 경우에 ASC를 사용합니다.
“시간순”이라는 말만으로 ASC를 선택하지 않습니다. 주석은
`// 최신 우선: 오래된 순서를 요청한 경우에만 ASC 사용`처럼 조건을 설명합니다.
상세 규칙은 [Cypher 조회 기준](../../capability/answer/standards/query_standards.md)을 따릅니다.

### 5.5 Phase별 입력·출력과 완료 결과를 확인한다

Phase 0~11은 수집부터 갱신까지의 처리 단계입니다. 실행 순서와 단계별 입력·출력은
각 `docs/tsg/RAN/formal/RAN{WG}/phase-{P}/README.md`에서 확인합니다(WG: 1~5, P: 0~11).
사용자가 선택한 WG·회의·문서 범위의 실행 결과와 CQ 결과로 구축 상태를 판단합니다.

| Phase | 처리 내용 |
|---|---|
| 0 | 원문 수집·변환 |
| 1 | 회의·기고문 KG 구축 |
| 2 | 회의 결정·문서 상태 연결 |
| 3 | TS 구조·엔티티 적재 |
| 4 | CR 적재 |
| 5 | TR 적재 |
| 6 | 기고문 Vector DB 구축 |
| 7 | TS 절 Vector DB 구축 |
| 8 | CR Vector DB 구축 |
| 9 | TR 절 Vector DB 구축 |
| 10 | 새 회의 수집·증분 반영 |
| 11 | TS·TR·CR 판본 갱신 |
