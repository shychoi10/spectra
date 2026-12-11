# 프로젝트 디렉토리 구조 가이드

> 모든 영역의 구조 원칙, 네이밍 규칙, 새 WG 추가 절차의 단일 기준 문서

이 문서는 개발 저장소와 로컬 실행 환경의 전체 배치 규칙을 설명한다.
사내 배포본에는 배포 도구가 선택한 소스·설정·가이드를 담고, 원문·파싱 결과·DB·모델 가중치는
사용자 환경에서 준비한다. 처음 설치할 때는 [설치 가이드](../process/internal_install_guide.md),
배포본을 구성할 때는 [배포 가이드](../process/internal_distribution_guide.md)를 따른다.

---

## 핵심 원칙 (절대 규칙)

### 1. WG-first 구조 원칙

**모든 WG 분리 구조는 `{WG}/` 디렉토리 우선 (Phase-0 기준)**

scripts·docs·logs 는 WG 아래에 phase 를 둔다. `ontology/output/…/instances/` 는 phase 가 WG 앞에 오는
명시적 예외이며, 아래 §3과 새 WG 추가 절차의 해당 경로를 따른다.

- **사용 패턴**: `{tree}/tsg/{TSG}/formal/{WG}/phase-{N}/{기능}/` (예: `scripts/tsg/RAN/formal/RAN1/phase-0/meetings/`). WG 아래에 Phase와 기능을 배치한다.
- **사용하지 않는 패턴**: `{상위}/{기능}-{WG}/...` (예: `…/meetings-RAN1/`, 접미사로 WG 구분).
- **사용하지 않는 패턴**: `{상위}/{기능}/` (WG 전용 기능인데 경로에서 WG를 생략).

WG별 기능과 검증 도구를 같은 하위 트리에서 찾기 위한 규칙이다.
새 WG도 같은 경로 규칙을 사용하고, 필요한 단계와 인프라 등록은 아래 추가 절차에 따라 준비한다.

### 2. 네이밍 컨벤션 (절대 규칙)

- **디렉토리/폴더명**: 대문자 WG ID (예: `RAN1/`, `RAN2/`). TSG 층도 대문자 (`RAN/`)
- **파일명 접미사**: WG 디렉토리 밖에 놓인 WG 전용 파일에 소문자 WG ID를 붙인다. 예를 들어 `scripts/common/bootstrap/seeds/meeting_list_ran1.txt`에는 접미사가 필요하다. WG가 경로에 있는 `ontology/config/tsg/RAN/formal/RAN1/cr_domain_index.json`에는 접미사를 붙이지 않는다.
- **Qdrant 컬렉션**: 레지스트리의 `qdrant_prefix` 사용 (예: RAN1의 `ran1_tdoc_chunks`, `TSG_RAN`의 `tsgran_tr_sections`). 조회는 `axis.qdrant_collections()`와 `axis.qdrant_collection()`을 사용한다.
- **Python 변수명**: snake_case (예: `wg`, `tsg`)

**금지**: `_RAN1`, `RAN1_`, `ran1/`, `Ran1` 등 혼재 사용

**🔴 Neo4j 컨테이너·볼륨 이름은 레지스트리 값을 사용한다.** WG ID에서 이름을 추론하지
않고 레지스트리에서 읽는다 — 실측으로 RAN1 은 접미사가 없고(`neo4j-tdoc`) `TSG_RAN` 은 밑줄이 빠지며
(`neo4j-tdoc-tsgran`) 볼륨은 compose 프로젝트명 접두사가 붙은 것과 붙지 않은 것이 섞여 있다. 상세 =
"인프라 네이밍 → Neo4j 인스턴스".

### 3. TSG-first 통일 축 (TSG → corpus → WG → phase)

**모든 코퍼스-종속 트리(scripts·logs·docs·data·ontology)는 TSG → corpus 파티션 축을 공유한다.**
scripts·logs·docs 의 기본 패턴은 `{tree}/tsg/{TSG}/{corpus}/{WG}/phase-{N}/…` 이다. data 의 type·slot 층과
ontology 인스턴스의 phase-first 순서는 각 트리의 `axis.TREE_LAYOUT` 선언과 아래 영역별 구조를 따른다.

**`tsg/`는 TSG별 자료와 구축 코드를 모으는 상위 디렉토리다.**
경로 문법에서는 고정 이름이므로 `axis.TREE_LAYOUT`에 `=tsg`로 선언한다.
각 트리의 경로 구성은 이 선언을 기준으로 확인한다.

- **TSG 층** = `RAN/` 같은 TSG 이름(대문자). **디렉토리는 관련 자산의 생성 시점에 만든다** — 코퍼스를 받은 TSG 에 `data/corpus/tsg/{TSG}/` 를 만들고, phase 에 진입한 TSG 에 `docs/`·`scripts/`·`logs/` 의 해당 디렉토리를 만든다. 어느 트리에 어느 TSG 디렉토리가 있는지는 여기에 옮겨 적지 않는다(별도로 적은 목록은 실제 구성과 달라질 수 있다 — `ls -1 {tree}` 가 정본). 진입하지 않은 자리에 빈 디렉토리를 미리 만들지 않는다("영역별 구조 → 1. scripts/" 의 placeholder 금지 규칙이 TSG 층에도 그대로 걸린다).
- **corpus 층** = `formal/` (정형: TDoc·TS·TR·CR) · `email/` (비정형: exploder 메일). 소문자.
- **WG 층** = `RAN1`~`RAN5` + 평면 단위 `TSG_RAN`(plenary) · `common`(WG 공통 유틸). WG ID 는 대문자이고 공통 유틸의 `common` 은 소문자다.
- **phase 층** = `phase-0`~`phase-11` (WG 아래). 착수한 WG·Phase의 문서·코드와 실제 산출물이 생기는 시점에 디렉토리를 만든다. 완료 여부는 해당 Phase의 실행 결과와 CQ로 판단한다.
- 예 — **경로를 직접 작성하지 않고 `tree_path()` 를 호출한다**(아래는 호출이고 값은 `axis.py` 가 낸다. 리터럴로 적으면 축이 바뀔 때 이 줄의 경로만 갱신되지 않는다):
  `tree_path("scripts", wg="RAN1", phase=1) / "jsonld"` · `tree_path("logs", wg="RAN2", phase=6)` ·
  `tree_path("docs", wg="TSG_RAN", phase=5)` · `tree_path("corpus", tsg="RAN", doc_type="meetings", wg="RAN1", slot="source")` ·
  `tree_path("ontology_instances", wg="RAN1", phase=1)`.

**TSG-도메인 판별 원칙** — 어떤 폴더를 `{tree}/tsg/{TSG}/` 아래 두는지는 "TSG 도메인 종속성"으로 가른다:
- **TSG 도메인 종속**(TSG 마다 병렬본이 생길 자산) → `{tree}/tsg/{TSG}/` 아래. 예: `formal/` · `email/`(§8) · `domain-vocab/`(동의어·표면형 사전) → `tree_path("scripts", tsg="RAN", track="domain-vocab")` 등 트리마다 같은 호출(TSG 층이 `RAN` 인 것은 오늘 그 자산이 RAN 에만 있기 때문이지 규칙이 RAN 으로 고정되어서가 아니다).
- **TSG와 독립적인 제품 역량·공용 인프라·프로세스**는 TSG별 파티션과 구분한다. 파티션 전체를 대상으로 하는 구축 도구는 `tsg/build/`에, 질의응답과 기획 기능은 `capability/`에, 저장소 공통 프로세스·표준·기록물은 `common/`에 둔다.

**다른 TSG와 WG도 같은 경로 문법으로 확장한다.**
각 트리에서 `tree_path(<tree>, wg=<WG>, phase=<N>)`를 사용해 새 경로를 얻는다.
`ontology_instances`는 Phase가 WG 앞에 오는 순서를 유지한다.
새 파티션에는 `axis.py` 레지스트리 등록과 해당 자료를 처리할 코드·설정·검증도 필요하다.
Neo4j의 Bolt·HTTP 포트, 데이터·로그 볼륨 이름, import 기준 경로는 각각 등록하며,
`scripts/common/infra/provision_neo4j_instance.py`로 실제 구성과 대조한다.
기존 RAN1~5 경로는 그대로 유지한다.

현재 경로 문법은 `scripts/common/common/axis.py`의 `TREE_LAYOUT`을 기준으로 확인한다.

---

## 영역별 구조

### 1. scripts/

**목표 구조** (TSG → corpus → WG → phase, §3):

```
scripts/
├── tsg/                                      # TSG별 자료 처리·구축 코드
│   │                                         #   (axis.TREE_LAYOUT["scripts"] 의 `=tsg` 고정 세그먼트)
│   ├── RAN/                                  # TSG-RAN 도메인 종속 트리 (§3)
│   │   ├── formal/                           # 정형 corpus (TDoc·TS·TR·CR)
│   │   │   ├── RAN1/
│   │   │   │   ├── phase-0/{TR, change-requests, extract, meetings, transform}/
│   │   │   │   ├── phase-1/{jsonld, neo4j, validation}/  # 하위 기능 자리는 진입한 WG 에만 생긴다
│   │   │   │   ├── phase-2/ ~ phase-9/{기능}/           # 완료·진입한 phase만
│   │   │   │   ├── phase-10/{config, core, data-collection, pipelines, validation}/
│   │   │   │   └── phase-11/{core, ... validation}/
│   │   │   ├── RAN2/ ... RAN5/               # 착수한 Phase와 기능을 같은 규칙으로 배치
│   │   │   ├── TSG_RAN/phase-{N}/            # plenary (phase-5·9 실재)
│   │   │   └── common/                       # WG 공용 모듈·운영 도구·단계별 도구 (아래 README 안내)
│   │   │       ├── README.md                 # 역할별 주요 도구 안내
│   │   │       └── phase-{N}/                # 단계별 공용 도구
│   │   ├── email/                            # E층 전용 스크립트 트리 (§8)
│   │   │   ├── common/phase-0/               # 수집·추출기 (flat 6단위 공유) + survey/
│   │   │   └── RAN{N}/phase-{1~7}/           # WG-first: KG·VDB·anchor·맥락 주입·분석 (단계별 범위는 §8)
│   │   └── domain-vocab/                     # 도메인 동의어·표면형 파이프라인 (RAN 도메인 종속)
│   └── {TSG}/formal/{WG}/                    # 다른 TSG 는 관련 자산 생성 시 디렉토리를 만든다 — 현재 TSG 목록은
│                                             #   여기 옮겨 적지 않는다(`ls -1 scripts/tsg` 가 정본)
│
├── capability/                               # 기능별 코드 (문서·로그도 같은 기능 아래 배치)
│   ├── README.md                             # 포함하는 기능과 하위 구성 안내
│   ├── answer/                               # 역량 B 생산자 — 합성·검증·평가
│   │   └── README.md                         # 🔴 전수 등재부
│   └── feature-planning/                     # 역량 C 생산자 — feature 1건 → 전 레이어 기획 1세트
│       └── README.md                         # 역할별 주요 도구 안내 (평면 트리 · 종류는 파일명 접두어로 표시)
│
└── common/                                   # 저장소 전체에서 공유하는 도구 (§3)
    └── README.md                             # 실제 구성 요소 목록과 진입점
                                              # 이 가이드는 분류·배치 규칙을 설명한다.
```

TSG 정형 공용 도구는 [`scripts/tsg/RAN/formal/common/README.md`](../../../scripts/tsg/RAN/formal/common/README.md)에서 공용 모듈·운영 도구·단계별 도구의 역할과 진입점을 확인한다.

**`common/infra/`**는 컨테이너·볼륨·마운트를 구성하고 검증하는 도구 모음이다.
`axis.py`의 `WG_REGISTRY`에 등록된 설정과 실제 실행 환경을 대조한다.
잘못된 마운트는 빈 입력이나 빈 그래프로 보일 수 있으므로 입력 경로와 권한부터 확인한다.
검사 항목은 아래 "인프라 네이밍 → Neo4j 인스턴스"에서 설명한다.

**🔴 E층 배치 절대 규칙**: E층 스크립트를 정형 트리(`scripts/tsg/RAN/formal/…`) 안에 두는 것을 금지한다. E층 아티팩트는 전부 `scripts/tsg/RAN/email/` 전용 트리에 배치한다 (근거·상세 = §8).

**WG-first 절대 원칙 (Option A)**:

| Phase | 패턴 |
|-------|------|
| **phase-0 ~ phase-11** | `scripts/tsg/RAN/formal/{WG}/phase-{P}/{기능}/` (WG-first) — WG별 진입점과 해석·설정을 유지. 진입한 WG·Phase의 디렉토리만 생성 |

phase-6/10/11도 같은 패턴을 따른다. WG별 원문 형식·의미·검증 조건은 해당 WG에서 정의한다.
입력·분기·출력 계약을 대조해 같은 처리임을 확인한 부분은 파티션 공용 디렉토리에 모으고,
WG별 진입점에서 명시적 WG 인자로 호출한다. 공통화 전후의 정상·실패 동작을 회귀 검사로 대조한다.
디렉토리는 해당 WG가 그 Phase에 진입할 때 생성한다.

**새 WG 추가 시 (예: RAN6) — Phase 진행 순서대로만 생성**:
1. `scripts/tsg/RAN/formal/RAN6/phase-0/` 생성 (Phase-0 시작 시점)
2. `scripts/tsg/RAN/formal/RAN6/phase-1/{jsonld, neo4j, ...}/` (Phase-1 시작 시점)
3. ... Phase가 실제로 시작될 때마다 해당 디렉토리 생성
4. **구현 선택** — 사전 스캔으로 WG 특성을 확인하고, 같은 절차는 공용 구현을 재사용하며 다른 해석은 WG별로 구현한다.
5. **다른 TSG 추가 시**: `scripts/tsg/{TSG}/formal/{WG}/phase-0/`처럼 TSG 층을 먼저 두고 그 아래 동일 `formal/{WG}/phase-{N}/` 구조를 복제한다 (§3).

---

### 2. docs/

```
docs/
├── README.md                           # 뿌리 인덱스 — 두 축 선언 · 판별 질문 라우팅 · 동결 구역
│
├── tsg/                                # TSG별 자료 처리·구축 문서
│   │                                   #   (axis.TREE_LAYOUT["docs"] 의 `=tsg` 고정 세그먼트)
│   ├── RAN/                            # TSG-RAN 도메인 종속 트리 (§3)
│   │   ├── formal/                     # 정형 corpus 문서
│   │   │   ├── RAN1/phase-{0~11}/      # WG-first
│   │   │   ├── RAN2/phase-{0~11}/
│   │   │   ├── RAN3/phase-{0~11}/
│   │   │   ├── RAN4/phase-{0~N}/       # 착수한 Phase의 문서
│   │   │   ├── RAN5/phase-{0~N}/       # 착수한 Phase의 문서
│   │   │   └── TSG_RAN/phase-{N}/      # plenary
│   │   ├── email/                      # E층(email reflector) 전용 문서 트리 (§8)
│   │   └── domain-vocab/               # 도메인 용어 매핑 (RAN 도메인 종속)
│   └── build/                          # 여러 TSG에 적용하는 구축 규약·공정
│       │                               #   TSG별 문서와 같은 상위 디렉토리에 배치한다.
│       │                               #   문법 선언 = axis.TSG_HEADS (VALID_TSGS 에 넣지 않는다)
│       ├── standards/         # chunking · extraction_policy · reembedding_policy
│       │                      #   · meeting_id_normalization · data_collection_scope
│       │                      #   · cq_validation_workflow · spec_chapter_map.yaml
│       ├── process/           # 일의 순서·방법 — new_wg_onboarding · multi_wg_verification
│       │                      #   · rigorous_review · post_audit(감사·릴리스 판정)
│       │                      #   · spec_improve · orphan_detection
│       ├── improvement-plans/ # 앞으로 바꿀 것 — release-aware 재설계 · TR release-aware
│       ├── known-limitations/ # 넘지 못한다고 확인해 **바꾸지 않기로** 한 것 — external_data_defects
│       │                      #   · p6_p8_scope_boundary · reranker_decision
│       │                      #   · vdb_semantic_search_evaluation (README 가 등재 기준)
│       └── phase-0/           # WG 공통 수집 절차 — step_1_meetings · step_2_change_requests
│                              #   · step_3_specs_download · step_4_extraction
│                              #   · wg_report_naming_patterns (WG별 상세는 파티션 축)
│
├── capability/                         # 질의응답·기획 등 기능별 문서
│   │                                   #   기능별 표준·산출물·검증·개선 절차를 함께 배치한다.
│   ├── answer/                         # 역량 B — SPECTRA 전문가 에이전트 질의응답
│   │   ├── standards/         # query_standards(Cypher) · cross_wg_retrieval
│   │   │                      #   · english_canonical_retrieval · wg_decision_pattern_comparison
│   │   │                      #   · answer_regression_patterns.yaml
│   │   ├── reports/           # 보고서 생성 가이드 (report_catalog.md = 인덱스)
│   │   ├── cases/             # 산출물 — 사내 표준 게시판 use case (팀/케이스 단위)
│   │   ├── evaluation/        # 답변 품질 평가 (answers · evaluations · questions · feedback)
│   │   └── flywheel/          # 답변 축 자기개선 루프 — process/(절차·도구)
│   │                          #   · system-architecture/ · lessons/(규칙·패턴·처방) · cycles/
│   └── feature-planning/               # 역량 C — feature 키워드 → 전 레이어 구현 기획
│       ├── README.md          # 트랙 관장 문서 — 배치 계약 · 파이프라인 · 산출물 계약 · 게이트 목록
│       ├── steps/             # 파이프라인이 무엇을 하고 무엇을 지키는가
│       │   ├── process.md              #   프로세스 SoT (산출물 계약 · 게이트 판정 행 표)
│       │   ├── glossary.md             #   축·조인·전제 용어 정의 (사람용 해설, coined 용어 마킹)
│       │   ├── layer_axis_map.yaml     #   레이어 축 지도 — 기계 소비 정본 (glossary 와 충돌 시 우선)
│       │   ├── step_*.md               #   Step 별 실행 절차 상세
│       │   └── translation_lexicon.yaml #  과번역·생산자 어휘 단어집 (게이트가 대조하는 정본)
│       ├── cases/<FEATURE>_probe/         # 현재 산출물 한 세트 (feature 1건 = 케이스 1개, 옛 판은 git 이력)
│       └── flywheel/          # 개선 루프 — process/(승격 경로) · audits/(현황 진단)
│                              #   · lessons/(규칙·패턴·처방) · cycles/(회전 기록)
│
└── common/                             # 범위 축 — 전역. 소비처가 두 일 이상에 걸치는 것
    │                                   #   🔴 뿌리에는 README.md 만 — 종류별로 분류하지 않은 문서를
    │                                   #   루트에 직접 배치하면 그 위치가 무표기 기본값이 된다(§5.3 과 동형).
    │                                   #   예외는 axis.FLAT_EXEMPT_BY_PATH 에 사유와 함께 선언.
    ├── process/               # 일의 **순서** — spec_writing_process(+checklist)
    │                          #   · implementation_process · docs_writing_process
    │                          #   · internal_deployment_readiness · spectra_operations_rulebook
    │                          #   · lessons_learned (그 교훈 — 시간순 누적)
    ├── standards/             # 산출물의 **형태** — naming_conventions · versioning_standard
    │                          #   · path_standard · record_keeping_standard
    │                          #   · directory_structure_guide (본 문서)
    ├── baselines/             # 현재 **기준선** — baseline snapshot + drift 기준
    └── improvement-plans/     # **앞으로 바꿀 것** — 소비처가 두 일 이상에 걸치는 계획
                               #   (현행 TSG 축 설계 계약). 적재 일 하나면 tsg/build/

```

이 배포본은 제품 사용·구축·운영 문서를 포함한다. 논문·특허와 관련 자료는 배포 범위에서 제외한다.

**docs/ 최상위 분류 축 (두 질문 — 순서가 있다)**:

🔴 **최상위를 가르는 첫 질문은 "기능인가"가 아니라 「그 실질이 파티션(TSG·WG)으로 갈라지는가」다.**
갈라지는 것만 파티션 축으로 가고, 갈라지지 않는 것만 두 번째 질문("규범·산출이 미치는 **범위**가
어디인가")으로 간다. 두 질문을 한 층에 섞으면 같은 문서가 두 답을 갖고, 실제로 둘 다 쓰이게 된다.
종류(표준·프로세스·계획·기록)로는 어느 층에서도 가르지 않는다.

| 폴더 | 축 | 판별 질문 |
|---|---|---|
| `tsg/RAN/` 같은 `tsg/{TSG}/` | 파티션 | 그 실질이 TSG corpus 로 **갈라지는가** (§3) |
| `tsg/build/` | TSG 공통 구축 | 여러 파티션에 적용하는 구축 규약·공정인가 (Phase-0 공통 가이드 포함) |
| `capability/` | 기능 — 역량 | 범위가 SPECTRA 가 사용자에게 **하는 일 하나**인가 — `answer/`(역량 B 질의응답) · `feature-planning/`(역량 C 기획) |
| `common/` | 기능 — 전역 | 범위가 **저장소 전체**인가 — 소비처가 두 일 이상에 걸치는가 (프로세스·명명·기록물·baseline·한계) |

**`tsg/build/`는 여러 TSG에 적용하는 구축 규약과 공정의 위치다.**
`axis.TSG_HEADS`에 선언하며, 실제 TSG 목록인 `VALID_TSGS`와 구분한다.
검사기와 레지스트리 순회 코드가 `build`를 하나의 TSG로 집계하지 않도록 이 구분을 유지한다.

**`answer/`와 `feature-planning/`은 제품 역량별로 구분한다.** 질의응답과 기획 기능을
각각 `capability/` 아래에 배치하고, 각 기능의 부품과 운영 문서는 해당 하위 경로에서 관리한다.

**디렉토리 검사 선언은 `scripts/common/common/axis.py`에서 관리한다.**
`FUNCTIONAL_AXES`·`TSG_HEADS`·`KINDS_BY_PATH`·`FLAT_EXEMPT_BY_PATH`가 허용하는
최상위 경로, 경로별 하위 종류, 평면 문서 예외를 정의한다. `check_directory_policy.py`의
「7. 기능 축 선언 대조」는 실제 디렉토리와 이 선언을 비교한다.

**디렉토리 그림은 별도로 대조한다.** 검사기는 실제 디렉토리와 선언을 비교한다.
이 문서의 ASCII 트리까지 분석하지는 않으므로, 구조를 바꿀 때는 `ls -1 docs`·
`ls -1 scripts`·`ls -1 logs`의 결과와 그림의 이름·계층을 직접 비교한다.

🔴 **역량은 자기 부품을 자기 안에 갖는다.** 한 역량의 표준·산출물(케이스)·평가·자기개선
회전 기록은 그 역량 트리 **하위**에 둔다 — 최상위로 끌어올리지 않는다. 최상위에 올리는
순간 그 구성 요소의 배치 위치가 둘(역량 안 / 최상위)로 나뉘고, 네 번째 역량이 생기면 같은 갈림이 반복된다.
`answer/` 는 `standards/ reports/ cases/ evaluation/ flywheel/`, `feature-planning/` 은
`steps/ cases/ flywheel/` 로 같은 골격을 쓴다. 역량마다 flywheel 을 따로 두는 것은 중복이
아니라 의도다 — 출력 계약이 달라 결함 부류와 집행 경로가 다르고, 번호 공간을 섞으면 어느
레이어가 회귀했는지 가려진다(근거 = `docs/capability/feature-planning/flywheel/README.md`).

🔴 **문서 종류(프로세스/표준/기록/계획)로 최상위를 가르지 말 것.** 종류는 축 **안쪽**
하위 디렉토리(`standards/`·`improvement-plans/`·`known-limitations/`)로만 표현한다. 종류 축을
최상위에 두면 "어디에 두는가"의 답이 둘이 되고, 실제로 둘 다 쓰이게 된다 — 옛
`cross-phase/`(축 A·B·전역이 뒤섞임)가 그 결과였고, 그래서 해체했다.

🔴 **역으로, 종류를 가졌는데 디렉토리가 없으면 그 문서들은 해당 축의 루트에 직접 배치된다** —
그 자리가 곧 무표기 기본값이 되어 §5.3 이 파티션에서 금지한 것과 같은 결함이 된다(실측:
`common/` 이 "핵심 프로세스"라는 이름은 가졌으나 `process/` 디렉토리가 없어 6벌이 평면에
있었다). 축 뿌리에는 `README.md` 만 둔다 — 어느 종류에도 못 넣는 문서는 숨기지 말고
`axis.FLAT_EXEMPT_BY_PATH` 에 **사유와 함께 선언**한다(`path_standard.md` §3 의 면제 선언 관용구).

**두 곳 다 해당하면**: 전역(`common/`)이 아니라 **소비자가 하나뿐인 축**에 둔다.
`common/` 은 소비처가 실제로 두 일 이상에 걸칠 때만 쓴다(위 표의 `common/` 판별 질문).

**Phase 내부 구조 (RAN1 기준 필수 파일)**:
```
docs/tsg/RAN/formal/{RAN}/phase-{N}/
├── README.md                  # 필수
├── design-spec/               # phase-1~11 필수
│   └── {ontology_spec}.md
├── step1_*.md                 # 필수
├── step2_*.md                 # 필수
└── step3_*.md                 # 별도 Step이 있는 경우 (phase-10~11은 step1~5)
```

**Phase-0만 예외**: design-spec/ 없음, step1~7 (7개)

Phase-1 에서 CQ 검증을 Step-2 에 포함한 WG 는 `step2_database.md` 에 실행 절차와 결과를 둔다.
별도 질의 인터페이스가 없는 WG 에는 폐기 안내용 Step-3 문서를 만들지 않는다.

**파일명 규칙**:
- step 번호: 1~9 (0 패딩 없음)
- 소문자 + 하이픈 + 언더스코어: `step1_ts_parsing.md`
- WG 무관한 기능명: `step1_parsing.md` 같은 일반화된 이름 금지 (RAN1 기준명 사용)

---

### 3. data/

```
data/
├── corpus/                                             # 문서 본체 — 슬롯(source|derived)은 WG 뒤에 온다
│   ├── tsg/{TSG}/formal/{type}/{WG}/{source,derived}/  # D층 정형 corpus
│   └── tsg/{TSG}/email/{단위}/{source,derived}/        # E층 비정형 (정규 레코드는 단위 루트)
└── inventory/                                          # 다운로드 대장 (specs.csv · downloads.csv · {TSG}/)

TSG: RAN
type (formal): meetings, change-requests, TS, TR
단위: type 별 WG·plenary 자리 (formal) · RAN1~5 + TSG_RAN (email)
```

**구조 원칙**: 정형 자료는 `corpus/tsg/{TSG}/formal/{type}/{WG}/{source|derived}/`, 이메일은
`corpus/tsg/{TSG}/email/{단위}/{source|derived}/`에 둔다.
TSG와 자료 종류를 먼저 구분하고, 원본(`source`)과 가공 자료(`derived`)는 WG 아래에서 구분한다.
정형 자료에는 `meetings`·`TS`·`TR`·`change-requests`를 구분하는 `type` 디렉토리가 추가된다.

**type 명칭 방언 (`change-requests` ↔ `CR`)**: 같은 CR 코퍼스가 파이프라인 단계별로 다른 이름을 쓴다 — data·logs(수집/추출 단계)는 `change-requests`(3GPP 배포 폴더명 그대로), ontology·온톨로지 스키마(파싱/모델 단계)는 `CR`(엔티티 클래스명). 의도된 단계 방언이며 잔재가 아니다 — 수집 단계는 원본 폴더 구조를, 모델 단계는 온톨로지 어휘를 각각 권위로 삼는다. logs의 로그 카테고리명(`specs`/`change-requests`/`meetings`)도 extract 스크립트명을 따르며 data의 TS/TR 분리와 독립이다.

**`email`(E층) 예외**: WG 자리는 **flat 6단위** (RAN1~5 + `TSG_RAN`)이며, 정형 D층의 type 층을 두지 않는다. 단위 사이 `tsg_group` 중간층 없음. 경로 SoT = `scripts/tsg/RAN/email/common/phase-0/common.py`. `email`은 정형(`{TSG}/formal/…`)과 평행한 별도 면이므로 data에서는 `corpus/tsg/{TSG}/email/{단위}` 로 TSG 아래 formal 과 나란히 둔다 (scripts·logs·docs 서브시스템은 모두 `{tree}/tsg/RAN/email/` 전용 트리 — `tsg/RAN/domain-vocab/`와 동형, §8). 전체 구성은 아래 [8. Email Layer (E층)](#8-email-layer-e층) 참조.

**Git 관리 범위**: `data/`는 `.gitignore` 대상이며, 사용자가 선택한 범위의 원문과 가공 자료를 로컬에 저장한다. 배포본에는 수집·구축에 필요한 소스와 설정을 담는다.

---

### 4. ontology/

```
ontology/
├── config/                            # 도메인 용어 사전 (상세: ontology/config/README.md)
│   ├── README.md                      # ─┐
│   ├── FEATURE_CATALOG_README.md      #  │
│   ├── domain_synonyms_base.json      #  ├ 루트 유지 (공용 seed·WG 비종속)
│   ├── domain_synonyms_merged.json    #  │ 전 WG 통합
│   ├── block_keyword_mapping.json     #  │ 공용 블록 매핑
│   ├── feature_catalog.yaml           #  │
│   ├── feature_catalog_schema.yaml    # ─┘
│   └── tsg/RAN/formal/{WG}/           # WG별 설정 (아래는 주요 파일)
│       ├── domain_keywords.json
│       ├── domain_synonyms.json
│       ├── cr_domain_index.json
│       ├── section_domain_mapping.json
│       └── tr_new_domains.json
│
├── input/tsg/RAN/formal/{type}/{WG}/  # 파싱 입력 (DOCX, xlsx 등)
│   type: meetings, TS, TR, CR  (CR = data·logs의 change-requests와 동일 코퍼스, stage 방언 — §3 data 참조)
│
├── intermediate/tsg/RAN/formal/       # 중간 산출물
│   ├── RAN{1~5}/phase-1/
│   │   ├── company_aliases.json
│   │   ├── company_aliases_significant.json
│   │   └── company_raw.json
│   └── common/phase-1/                # cross-WG 공통
│       └── README.md
│
├── output/tsg/RAN/formal/             # 파싱 산출물 (상세: ontology/output/README.md)
│   ├── instances/phase-{P}/{WG}/      # JSON-LD 인스턴스 (Phase-1~5)
│   ├── parsed_reports/RAN{N}/         # Phase-2 Final Report 파싱
│   ├── parsed_ts/RAN{N}/              # Phase-3 TS 파싱
│   ├── parsed_cr/RAN{N}/              # Phase-4 CR 파싱
│   ├── parsed_tr/RAN{N}/              # Phase-5 TR 파싱 (tr_documents, tr_metadata, tr_impacts)
│   ├── tables/RAN{N}/RAN{N}_{num}/    # 미팅별 테이블 HTML
│   ├── figures/RAN{N}/                # 추출한 문서 내 그림
│   └── charts/RAN{N}/                 # 추출한 차트
│
└── schema/                            # 온톨로지 스키마 정본 (파티션 공용 — 축 밖)
    ├── tdoc-ontology.ttl              # TDoc 계열 스키마
    ├── tdoc-ontology-shapes.ttl       # TDoc 계열 SHACL shapes
    ├── email-ontology.ttl             # Email 계열 스키마
    └── email-ontology-shapes.ttl      # Email 계열 SHACL shapes
```

**산출 범위**: `figures/`, `charts/`는 입력 문서와 추출 결과에 따라 생성된다. 형식과 처리 조건은 ontology/output/README.md (실행 후 생성·배포 제외: `ontology/output/README.md`)를 참조한다.

**미팅 폴더명 규칙 (ontology/output/tsg/RAN/formal/*/RAN{N}/)**:
- 형식: `RAN{N}_{번호}` 또는 `RAN{N}_{번호}bis` (bis는 소문자, 붙여서)
- ✅ `RAN1_122b`, `RAN2_131bis`, `RAN3_91bis`
- ❌ `RAN3_121-bis` (하이픈 금지), `RAN4_78Bis` (대문자 금지)
- 파서는 `Bis → bis 소문자 정규화` 필수

---

### 5. vectordb/

```
vectordb/parsed/{type}/RAN{N}/         # 청크 JSON (임베딩 전)
type: tdocs, ts, tr, cr
```

**Git 관리 범위**: `vectordb/`의 런타임 자료는 로컬에서 생성한다. 안내용 README (실행 후 생성·배포 제외: `vectordb/README.md`)는 명시 예외로 Git 관리한다.

---

### 6. (결번 — 옛 `qdrant_data/`)

Qdrant 저장소는 리포 안 디렉토리가 아니라 Docker named volume 이다. 선언의 정본은
`scripts/common/infra/qdrant/docker-compose.yml`, 인스턴스 규약은 "인프라 네이밍 → Qdrant
인스턴스", 컬렉션 규약은 §2 와 "금지 사항", 커버리지는 "Qdrant 컬렉션 커버리지" 에서 각각 다룬다.

**절 번호 유지**: 아래 §7·§8을 가리키는 기존 참조를 유지한다. 변경 과정은 Git 이력에서 확인한다.

---

### 7. logs/

```
logs/
├── tsg/                            # TSG별 실행 기록
│   │                              #   (axis.TREE_LAYOUT["logs"] 의 `=tsg` 고정 세그먼트)
│   ├── RAN/                        # TSG-RAN 도메인 종속 트리 (§3)
│   │   ├── formal/                 # 정형 corpus 실행 로그
│   │   │   ├── RAN{N}/
│   │   │   │   ├── phase-0/        #   WG-first
│   │   │   │   │   ├── meetings/             # aria2c 다운로드 로그
│   │   │   │   │   ├── change-requests/      # CR 수집 로그
│   │   │   │   │   ├── remote-change-requests/  # 원격 CR (RAN2~5)
│   │   │   │   │   └── transform/            # DOC→DOCX 변환 통계 (RAN2~5)
│   │   │   │   └── phase-{1~11}/   #   WG-first 필수, {로그 파일}
│   │   │   ├── TSG_RAN/phase-{N}/  # plenary
│   │   │   └── common/             # 모든 WG 공통 유틸의 출력
│   │   ├── email/                  # E층 로그 (RAN/email 전용 트리 — §8)
│   │   │   ├── {단위}/             #   crawl·추출 로그 (RAN1~5 + TSG_RAN, flat 6단위)
│   │   │   │   └── phase-{1~7}/    #     WG별 Phase 실행 실측 산출 (착수한 WG만)
│   │   │   ├── audit/              #   survey·ETSI 전수검증 산출 (JSON)
│   │   │   └── cron/               #   일일 ETSI 수집 실행 기록
│   │   └── domain-vocab/           # 도메인 vocab 진화 로그 (RAN 도메인 종속)
│   └── {TSG}/formal/{WG}/          # 다른 TSG 는 관련 자산 생성 시 디렉토리를 만든다 — 현재 TSG 목록은
│                                   #   여기 옮겨 적지 않는다(`ls -1 logs/tsg` 가 정본)
│
├── capability/                     # 기능별 실행 기록 (문서·코드와 같은 기능 아래 배치)
│   ├── answer/                     # 역량 B 의 실행 기록
│   │   └── {역할별 출력}/           #   갈래·생성기·보존사유는 logs/capability/answer/README.md에서 관리
│   └── feature-planning/           # 역량 C 의 실행 기록 (케이스별 probe 산출)
│
├── common/                         # 공용 도구의 실행 기록 (구성 안내는 해당 README.md)
│   ├── README.md                 # 🔴 **전부**를 갈래·보존사유와 함께 등재. 여기 없는 이름이
│   │                             #    디스크에 있으면 그것이 결함이다
│   ├── {WG}/                     # WG 전용 — axis.WG_REGISTRY에 선언한 신원
│   │   ├── release-aware-migration/  # 실행한 WG의 release 정보 적재 산출
│   │   └── verification/ontology-system-review/{역할}/  # WG별 검수 근거 기록
│   ├── {반복 실행 도구의 출력}/   # scripts/common/ 의 같은 이름과 짝. 다시 돌면 덮어씀
│   │                             #   생산자가 다시 만드는 자리라, 쌓인 옛 산출은 지운다
│   │                             #   cq-data-quality · cq-workflow · data-integrity ·
│   │                             #   validation
│   ├── {한 번 일어난 회전의 기록}/ # 🔴 보존이 기본 처분이 아니다 — **인용되는 결론만** 남기고
│   │                             #   중간 산출 · 저널 · 되돌림 백업은 역할이 끝나면 지운다
│   │                             #   (되돌림 백업의 역할은 「복원했거나, 뒤 단계가 그 위에
│   │                             #   쌓였으면」 끝났다). archive 는 git history 다
│   │                             #   audit ·
│   │                             #   data-axis-restructure · reembedding
│   └── verification/             # 작업별 검사·정합화 근거 —
│       └── {작업}/               #   작업 요약·근거 기록이 입력·변경·검증 범위를 연결
│
└── publication/                    # 배포 산출물과 전달 검증 기록
    └── internal-release/           # 내부 배포용 확정 산출
        ├── source/                 # 검증한 배포 소스의 바이트·개별 경로 계약 보존
        └── delivery/               # 전달 아카이브·검증 근거 기록
```

**규칙**:
- WG별 Phase 기록은 `tsg/{TSG}/formal/{WG}/phase-{P}/` 하위에 둔다.
- `_RAN{N}` 접미사로 파일 구분 금지 (하위 폴더로 분리)
- `logs/common/`의 WG 전용 파일은 `logs/common/{WG}/` 하위에 배치한다. WG 신원은 `axis.WG_REGISTRY`를 따른다.
- `logs/common/`의 재실행 출력과 검증 원기록은 생산자·소비자 계약을 따른다. `verification/`은 작업별 하위 폴더에서 실제 입력·변경·검증 근거를 관리하며, 고정 경로와 해시로 식별하는 자료는 해당 계약에 따라 보존한다.
- **`logs/common/` 트리는 `logs/common/README.md`에 등재한다.** 이 가이드는 분류 규칙을, 해당 README는 실제 구성 요소와 보존 사유를 관리한다. 새 하위 트리를 만들 때 해당 안내도 함께 갱신한다.
- 자기기술(`README.md`)은 트리 루트에 두는 것이 정상이다 — 해당 디렉토리를 안내하는 문서이므로 그 디렉토리의 루트에 배치해야 한다. "루트에 파일을 두지 않음"의 대상은 기록물이지 자기기술이 아니다.
- logs의 런타임 자료는 `.gitignore` 대상이며, 명시한 안내 README는 Git으로 관리한다(logs README (실행 후 생성·배포 제외: `logs/README.md`)).
- **logs 최상위에는 docs와 같은 작업 분류 체계를 적용한다.** 역량이 개명·재편되면 대응하는 logs 트리와 참조도 함께 갱신한다. 작업 범위가 전역이면 `common/`, 특정 역량에 속하면 `capability/{역량}/`에 배치한다.
- 🔴 **동형이 성립하는지의 정본은 `ls -1 docs`·`ls -1 scripts`·`ls -1 logs` 를 나란히 놓는 것이다.** 세 트리가 공유하는 작업 축은 `tsg/` · `capability/` · `common/` · `publication/` 넷이다. 각 트리의 자기기술 `README.md` 와 아래 규칙의 `pending-tasks/` 는 이 작업 축 목록과 구분한다.
  - 배포 입력과 전달 산출물은 각 manifest에 기록한 경로·크기·해시로 확인한다.
  - 파일을 이동할 때는 import·문서 링크와 `Path(__file__).resolve().parents[N]`의 기준 경로를 확인하고, 생산자·소비자 연결을 다시 검사한다.
  - `build/` 가 scripts·logs 최상위에 없는 것은 갈림이 아니라 **디렉토리를 관련 자산의 생성 위치에 맞춰 배치한다**는 규칙의 결과다(구축 생산자는 파티션 축 `tsg/` 아래에 있다).
- 향후 사용자 작업 예정 자료(`pending-tasks/`)는 보관분이 생길 때 만든다 — 빈 디렉토리를 선언만 해 두지 않는다(logs 는 gitignore 대상이라 빈 자리는 어차피 남지 않는다).

---

### 8. Email Layer (E층)

비정형 심의 코퍼스(3GPP 메일링 리스트) 레이어. 정형 D층(TS/TR/CR/TDoc = *무엇*을 결정했나)과 같은 위상에서 *왜/어떻게*를 담는다. 위상·Phase 골격 SoT = [`docs/tsg/RAN/email/email_layer_plan.md`](../../tsg/RAN/email/email_layer_plan.md).

**🔴 분리 원칙 (절대 규칙)** — E층은 D층과 **파일시스템·온톨로지 양쪽에서 완전 분리**하고, 연결은 **ANCHOR 관계만** 허용한다:

1. **scripts/logs/docs = `RAN/email` 전용 트리.** E층 스크립트·로그·문서를 D층 정형 트리(`scripts/tsg/RAN/formal/…`, `logs/tsg/RAN/formal/…`, `docs/tsg/RAN/formal/…`) 안에 두는 것을 금지한다. 세 트리 모두 `{tree}/tsg/RAN/email/`(`scripts/tsg/RAN/email/`·`logs/tsg/RAN/email/`·`docs/tsg/RAN/email/`) 전용 트리에 배치한다 — `tsg/RAN/domain-vocab/`와 동형의 WG-first 서브시스템 트리. 과거에 E층 KG/VDB 빌더가 정형 phase 트리 하위(`…/RAN1/*/emails/`)에 배치된 적이 있으나 이는 **잘못된 배치**였고 전량 이설됐다.
2. **온톨로지 분리.** E층 스키마 = `ontology/schema/email-ontology.ttl` (+ `ontology/schema/email-ontology-shapes.ttl`), 별도 파일로 독립 관리. D층 `ontology/schema/tdoc-ontology.ttl`은 E층 작업에서 FROZEN — 증축·`owl:imports` 연결 금지.
3. **E↔D 연결 = ANCHORS 엣지만.** Neo4j에서 E층 노드(EmailThread/EmailMessage)와 D층 노드의 관계는 `ANCHORS` 관계 하나로만 이어지고, 이 앵커는 상태(state)·건강도 모니터링 대상이다. 그 밖의 어떤 E→D 직접 관계도 만들지 않는다.

**배치 축 구분** (코퍼스 면과 서브시스템 자리):

| 축 | 이름 | 평행 대상 |
|---|---|---|
| data 코퍼스 면 | `email` (`data/corpus/tsg/{TSG}/email/{단위}/`) | `formal` (`data/corpus/tsg/{TSG}/formal/{type}/{WG}/`) |
| scripts · logs · docs 서브시스템 | `email` (`{tree}/tsg/RAN/email/`) | domain-vocab (`{tree}/tsg/RAN/domain-vocab/`) |

data에서 `email`은 `data/corpus/tsg/{TSG}/` 아래 `formal`과 나란히 있는 **별도 코퍼스 면**이다.
원본·추출물의 처리 단계는 각 단위 안쪽의 `source/`·`derived/` 슬롯으로 표현하고, 정규화 레코드는
단위 루트에 둔다. 스크립트·로그·문서는 **서브시스템 아티팩트**이므로 세 트리 모두
`{tree}/tsg/{TSG}/email/` 전용 트리에 둔다(§3·아래 경로 예시).

**단위**: flat **6단위** = RAN1, RAN2, RAN3, RAN4, RAN5, TSG_RAN. 단위 사이 `tsg_group` 중간층 없음. 정형 D층은 type 별로 WG·plenary 자리를 두므로 단위 목록은 해당 type 디렉토리에서 확인한다. 경로 계약 단일 출처 = `scripts/tsg/RAN/email/common/phase-0/common.py` (`unit_path`/`source_path`/`derived_path`/`log_path`).

```
scripts/tsg/RAN/email/                  # E층 전용 스크립트 트리 (WG-first, docs/tsg/RAN/email와 동형)
├── common/
│   └── phase-0/                      # 수집·추출기 — flat 6단위 공유 (RAN 구분 없음)
│       ├── common.py                 # 경로·6단위 매핑 SoT
│       ├── 01_crawl_archives.py ~ 10_normalize_threads.py   # crawl → 추출 → 정규화 (run_pipeline.py)
│       ├── verify_emails_etsi.py     # ETSI archive 전수 대조 검증
│       ├── daily_etsi_archives.sh    # 일일 수집 (cron 등록 대상)
│       └── survey/                   # read-only 코퍼스 survey
└── RAN{N}/                           # WG별 빌드·분석 (RAN1~5에 단계별 코드 배치)
    ├── phase-1/{neo4j, validation}/  # E층 KG 적재 + CQ
    ├── phase-2/{qdrant, validation}/ # E층 VDB 적재 + CQ
    ├── phase-3/{neo4j, qdrant, validation}/  # anchor 생성(hard·deterministic) + resolution 청크
    ├── phase-4/neo4j/                # anchor health (만료·drift·응집도)
    ├── phase-5/{neo4j, validation}/   # 질의 시점 맥락 주입 manifest·검증
    ├── phase-6/{neo4j, qdrant, validation}/ # 심의 특징 분석
    └── phase-7/{neo4j, model, validation}/  # 특징→결과 분석

data/corpus/tsg/RAN/email/{단위}/source/  # 원본 crawl 산출 (archives.jsonl, message_index.jsonl, messages/, attachments/)
data/corpus/tsg/RAN/email/{단위}/derived/    # 정제 산출 (quote 제거·threads·attachments, sig_hashes.json)
data/corpus/tsg/RAN/email/{단위}/         # Phase-0 정규화 산출 (normalized threads — 단위 루트)

logs/tsg/RAN/email/{단위}/              # crawl·추출 로그 (flat 6단위)
logs/tsg/RAN/email/{단위}/phase-{1~7}/  # WG별 Phase 실행 실측 산출 (JSON stats)
logs/tsg/RAN/email/audit/               # survey·ETSI 검증 산출 (JSON)
logs/tsg/RAN/email/cron/                # 일일 ETSI 수집 실행 기록

docs/tsg/RAN/email/                     # 서브시스템 docs home
├── email_layer_plan.md               # 위상·Phase 골격 SoT
├── email_layer_process.md            # 구현 프로세스·교훈
├── RAN{N}/phase-*/                   # WG별 Phase 문서 (RAN1=벤치마크)
├── collection/                       # 상류 수집 출처 메모 (provenance)
└── references/                       # 설계 근거 문헌 (온톨로지 구축 방법론 원본)

ontology/schema/email-ontology.ttl           # E층 스키마 (D층 tdoc-ontology.ttl과 분리, schema/ 안 형제)
ontology/schema/email-ontology-shapes.ttl    # E층 SHACL shapes
```

**빌드 분담**: 수집기(collector/crawler)·추출기는 **공유 배치** (`scripts/tsg/RAN/email/common/phase-0/`, flat 6단위 공유)다. KG(phase-1)·VDB(phase-2)·anchor(phase-3)·anchor health(phase-4)·맥락 주입(phase-5)은 WG별로 배치한다. 답변 소비자는 phase-5의 주입 manifest를 읽으며, phase-6·7은 심의 특징·결과 분석을 담당한다. 단계별 설계와 실행 상태는 [E층 구축 플랜](../../tsg/RAN/email/email_layer_plan.md) §4에서 확인한다. 새 WG는 해당 TSG의 WG 경로에 필요한 단계와 인프라 레지스트리 항목을 준비한다.

**인프라 네이밍**: E층 KG 노드는 해당 WG의 기존 Neo4j 인스턴스에 적재 (별도 인스턴스 없음; D층과의 관계는 ANCHORS만). Qdrant 컬렉션 = `ran{N}_email_*` (예: `ran1_email_chunks`).

**규칙**:
- `data/`·`logs/`의 런타임 자료는 `.gitignore` 대상이다. 로그 안내 README의 명시 예외를 포함해, 이메일 작업의 소스·계약은 `docs/tsg/RAN/email/`·`scripts/tsg/RAN/email/`·`ontology/schema/email-ontology*.ttl`에서 관리한다.
- `docs/tsg/RAN/email/collection/` = 상류 수집 단계의 provenance 기록일 뿐, in-project 디렉토리 기준 아님. 프로젝트 디렉토리 정본 = 본 가이드.
- `logs/tsg/RAN/email/` 내부 런타임 기록 파일에 남은 옛 경로 문자열(개명 전 `logs/emails/` 등)은 **역사 기록**이므로 수정하지 않는다.

---

## 인프라 네이밍

### Neo4j 인스턴스

컨테이너·포트·데이터/로그 볼륨·import 뿌리는 **`scripts/common/common/axis.py` 의 `WG_REGISTRY` 가
정본**이다. 아래 명령으로 현재 선언을 조회한다.

선언은 레지스트리에서 직접 읽는다:

```bash
python3 -c "
import sys; sys.path.insert(0, 'scripts/common/common'); import axis
for wg in axis.ALL_PARTITIONS:
    try: print(wg, axis.neo4j_instance(wg))
    except axis.UnassignedInstance: pass
"
```

인스턴스가 배정되지 않은 파티션은 `UnassignedInstance` 예외를 발생시킨다. 접속 전 이 선언을 확인해
선택한 파티션의 그래프를 조회한다.

**인스턴스 이름과 볼륨은 레지스트리 값을 사용한다.** 예를 들어 RAN1은 `neo4j-tdoc`,
`TSG_RAN`은 `neo4j-tdoc-tsgran`이다. Compose 프로젝트명 접두사 등도 레지스트리 선언을 따른다.

**실행 환경 대조**: 프로비저닝 도구가 컨테이너 상태·이미지·실행 사용자·바인드의 읽기 권한·
볼륨·포트 매핑을 확인하고, 마운트한 파일을 `apoc.load.json`으로 읽어 적재 경로를 점검한다.

```bash
python3 scripts/common/infra/provision_neo4j_instance.py --wg RAN1 --phase 1 --verify-only
```

### Qdrant 인스턴스
- **단일 인스턴스**: 포트 6333 (REST), 6334 (gRPC)
- 컨테이너 이름: `qdrant`
- 파티션은 `axis.WG_REGISTRY`의 **`qdrant_prefix`**로 구분한다. 새 WG의 컬렉션은 해당 레지스트리와 `embedding_registry`에 함께 등록한다.

---

## Qdrant 컬렉션 커버리지

커버리지와 point 수는 **실행 중인 인스턴스에서 조회한다.** 사용자가 선택한 범위와 적재 상태에 따라
컬렉션 목록과 수량이 달라진다.

현재 상태는 인스턴스에서 직접 얻는다:

```bash
# 컬렉션 목록
curl -s http://localhost:6333/collections \
  | python3 -c "import json,sys;[print(c['name']) for c in sorted(json.load(sys.stdin)['result']['collections'], key=lambda c: c['name'])]"

# 개별 컬렉션 point 수
collection=ran1_ts_sections  # 위 목록에서 조회할 컬렉션 이름을 선택
curl -s "http://localhost:6333/collections/${collection}" \
  | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['points_count'])"
```

WG별 컬렉션 목록과 point 수를 선택한 구축 범위 및 해당 Phase의 검증 결과와 대조한다.

---

## 주요 경로 (빠른 참조)

**이 표는 "무엇이 어느 트리의 어떤 파일명으로 배치되는가"를 적는다 — 경로를 조립하지 않는다.**
`{TSG}`·`{WG}`·`{P}`는 실행할 값으로 바꾸는 표기이며, 실제 경로는 `axis.tree_path()`로 얻는다
("새 WG 추가 절차 → Step 1"). 여기 적힌 파티션 이름은 오늘 그 자산을 가진 파티션일 뿐 규칙의 일부가
아니다.

런타임 자산은 해당 작업을 실행한 파티션에 생성된다. 아래 표는 배치 위치를 설명하며, 생성 여부는
각 실행 환경에서 확인한다.

| 구성 요소 | 자리 |
|:---------|:-----|
| CQ 데이터셋 | `logs/tsg/{TSG}/formal/{WG}/phase-{P}/cq_test_dataset.json` |
| CQ 결과 | `logs/tsg/{TSG}/formal/{WG}/phase-{P}/cq_cypher_results.json` |
| TTL 스키마 | `ontology/schema/tdoc-ontology.ttl` (파티션 공용 — 축 밖) |
| 도메인 동의어 (base) | `ontology/config/domain_synonyms_base.json` (축 밖) |
| Company aliases | `ontology/intermediate/tsg/{TSG}/formal/{WG}/phase-1/company_aliases.json` |
| Phase-10 pipeline config | `scripts/tsg/{TSG}/formal/{WG}/phase-10/config/pipeline_config.json` |
| Phase-10 state (기본 설정) | `logs/tsg/{TSG}/formal/{WG}/phase-10/incremental_state.json` |
| Phase-11 state (기본값) | `logs/tsg/{TSG}/formal/{WG}/phase-11/phase11_state.json` |
| Qdrant 적재 로그 | `logs/tsg/{TSG}/formal/{WG}/phase-{P}/qdrant_load.log` — 적재를 실행한 WG×Phase에 생성 |
| E층 경로 계약 SoT | `scripts/tsg/RAN/email/common/phase-0/common.py` (§8) |
| E층 온톨로지 스키마 | `ontology/schema/email-ontology.ttl` (+ `email-ontology-shapes.ttl`) |
| E층 Phase 실행 실측 | `logs/tsg/{TSG}/email/{WG}/phase-{P}/` |
| feature planning 트리 진입점 | `docs/capability/feature-planning/README.md` (TSG 공통 기능) |
| feature planning 레이어 축 SoT (기계 소비) | `docs/capability/feature-planning/steps/layer_axis_map.yaml` |
| feature planning 용어 정의 (사람용) | `docs/capability/feature-planning/steps/glossary.md` |

저장소의 기본 설정을 명시해서 읽어도 위 표의 `logs` 상태 경로를 사용한다.
Phase-10은 외부 사용자 설정을 지정하면 그 설정 파일과 같은 디렉토리의 `incremental_state.json`을 사용한다.
명시적 상태 경로 인자와 `phase11.state_file` 설정은 기본 경로보다 우선하며, 상태 조회는 파일을 이동하거나 저장하지 않는다.

---

## 새 WG 추가 절차 (체크리스트)

새 파티션(새 WG 이든 새 TSG 산하 WG 이든)을 프로젝트에 추가할 때 아래 순서로 진행:

### Step 1: 디렉토리 생성

**코드에서 경로를 조립할 때는 `axis.tree_path()`를 사용한다.** 문법은 `axis.py`의 `TREE_LAYOUT`이
정의하며, 아래 목록은 생성 시점과 배치 위치를 보여 주는 예시다.

- [ ] `data/corpus/tsg/{TSG}/formal/{meetings,change-requests,TS,TR}/{WG}/{source,derived}/` — 자료를 받는 시점
- [ ] `ontology/input/tsg/{TSG}/formal/{meetings,TS,TR,CR}/{WG}/`
- [ ] `ontology/output/tsg/{TSG}/formal/{parsed_reports,parsed_ts,parsed_tr,parsed_cr,tables,figures,charts}/{WG}/` (phase별)
- [ ] `ontology/output/tsg/{TSG}/formal/instances/phase-{N}/{WG}/` (phase별 — **이 트리만 phase 가 WG 앞**)
- [ ] `scripts/tsg/{TSG}/formal/{WG}/phase-0/{meetings, change-requests, TS, TR, transform}/`
- [ ] `scripts/tsg/{TSG}/formal/{WG}/phase-{1~11}/{기능}/` — Phase 진행 순서대로 (placeholder 금지)
- [ ] `scripts/tsg/{TSG}/formal/{WG}/phase-10/config/pipeline_config.json` (Phase-10 시작 시점)
- [ ] `logs/tsg/{TSG}/formal/{WG}/phase-10/incremental_state.json` (기본 설정의 첫 상태 저장 시점)
- [ ] `logs/tsg/{TSG}/formal/{WG}/phase-11/phase11_state.json` (기본 경로의 첫 상태 저장 시점)
- [ ] `docs/tsg/{TSG}/formal/{WG}/phase-{0~N}/` (진행에 따라)
- [ ] `logs/tsg/{TSG}/formal/{WG}/phase-{0~N}/` (산출이 실제로 생기는 시점)

### Step 2: Docker 인프라

- [ ] `axis.py`의 `WG_REGISTRY`에 Neo4j 레코드 추가 — bolt·http 포트, 데이터·로그 볼륨 이름, import 뿌리.
  레지스트리와 호스트의 포트 사용 상태를 함께 확인해 새 인스턴스의 포트를 배정한다("인프라 네이밍 → Neo4j 인스턴스").
- [ ] `python3 scripts/common/infra/provision_neo4j_instance.py --wg {WG} --phase {N}` 으로 기동.
  마운트 원본이 없거나 비어 있으면 **거절**하므로 이 단계는 그 phase 의 산출이 생긴 뒤에 온다.
  기동 뒤 같은 도구의 `--verify-only` 가 선언↔실물을 대조한다(마운트한 파일을 실제로 한 번 읽는다).
- [ ] (VDB Phase 진입 시) 사용할 컬렉션 계열과 임베딩 모델을 레지스트리에 등록하고, `axis.qdrant_collections({WG})`로 이름 확인. RAN1의 예: `ran1_{tdoc_chunks,ts_sections,cr_chunks,tr_sections}`.

### Step 3: Config 파일 네이밍
- [ ] `ontology/config/tsg/{TSG}/formal/{WG}/domain_keywords.json` 생성
- [ ] `ontology/config/tsg/{TSG}/formal/{WG}/cr_domain_index.json` 생성
- [ ] `ontology/config/tsg/{TSG}/formal/{WG}/section_domain_mapping.json` 생성
- [ ] `ontology/config/tsg/{TSG}/formal/{WG}/tr_new_domains.json` 생성
- [ ] `ontology/config/tsg/{TSG}/formal/{WG}/domain_synonyms.json` 생성
- [ ] `ontology/intermediate/tsg/{TSG}/formal/{WG}/phase-1/company_aliases.json` 등 생성

### Step 4: Spec 작성 (사전 스캔 게이트 포함)

각 phase 진입 시 아래 순서를 반드시 지킨다. 위반 시 spec 작성 자체를 중단한다.

- [ ] Phase-0 사전 조사 (`docs/tsg/{TSG}/formal/{WG}/phase-0/{wg소문자}_pre_research.md`)
- [ ] **사전 스캔 실행** — `python3 scripts/common/validation/prescan_corpus_shape.py --wg {WG} --phase {P} --reference {기준 WG}`
   - Phase 3·4·5·6에는 `--consumer {이식 대상 파이프라인 WG}`를 함께 지정한다. `--wg`는 조사할 자료의 WG, `--consumer`는 적용할 읽기 규칙을 정의한 WG, `--reference`는 같은 규칙으로 비교할 WG이다.
   - 산출물은 스캐너가 축 문법에 따라 저장한다: `logs/tsg/{TSG}/formal/{WG}/phase-{P}/prescan_corpus_shape.json`.
   - 발견 항목, 기준 WG 와의 차이, 권고 클래스/관계 명시
- [ ] **`docs/common/process/spec_writing_process_checklist.md`에 {WG}×phase-{P} 행 추가**
   - 사전 스캔 결과(발견 항목, 기준 WG 와 차이, 반영 Step) 행에 기록
- [ ] **위 3개 완료 후에만** spec 본문 작성 착수 (`docs/tsg/{TSG}/formal/{WG}/phase-{N}/design-spec/`)
- [ ] spec 작성 후 `spec_writing_process.md` "검증 항목" 표 전부 + `spec_residue_audit.py --strict` + `wg_defaults_audit.py --strict` 0건 통과
- [ ] **위 검증 통과 후에만** 구현 착수

**구현 원칙**: 사전 스캔으로 WG별 데이터 구조와 해석을 확인한 뒤 공용 구현의 적용 범위를 정한다.
입력·분기·출력 계약이 같은 부분은 공용 모듈을 재사용하고, 차이가 있는 부분은 WG별 어댑터와 검증으로 분리한다.
기존 WG의 수치·도메인 가정·경로를 새 WG에 그대로 옮기는 일을 방지한다.

> **작성 전 필수 조건**: 사전 스캔을 실행하고 `spec_writing_process_checklist.md`에 해당 WG·Phase의 근거를 기록한 뒤 설계 문서를 작성한다. 과거 기록이 불충분한 항목은 체크리스트의 재검토 절차를 따른다.

---

## 금지 사항 (과거 잘못된 패턴)

### ❌ type-first 접미사 패턴 금지
```
# 금지 (과거 잘못된 방식)
scripts/phase-1/jsonld-RAN1/
scripts/phase-1/jsonld-RAN2/
scripts/phase-1/jsonld-RAN3/

# 정답 (WG-first)
scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/
scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/
scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/
```

**왜 금지?**
- 한 WG 의 기능을 파악하려면 여러 디렉토리를 옆으로 훑어야 함 → 시각적 혼란
- 한 WG 에만 있는 기능(예: `validation-RAN1`)이 외톨이로 보임
- 새 파티션 추가 시 기능 수만큼 디렉토리 추가 필요 (WG-first 는 1개만)

### ❌ 기본 파티션 암묵적 전제 금지

**WG 전용 경로와 컬렉션 이름에는 해당 WG를 명시한다.**
어느 WG에 속하는 자료인지 경로와 이름으로 확인할 수 있어야 한다.

```
# 금지
scripts/phase-1/jsonld/               # (한 WG 전용이지만 이름에 안 보임)
ontology/config/cr_domain_index.json  # (한 WG 전용이지만 축 위에 놓임)
Qdrant 컬렉션: tdoc_chunks            # (한 WG 전용이지만 무접두)

# 정답 — 경로에 파티션을 명시한다
scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/
ontology/config/tsg/RAN/formal/RAN1/cr_domain_index.json
Qdrant 컬렉션: ran1_tdoc_chunks
```

정답 줄의 `cr_domain_index.json` 에 `_ran1` 이 없는 것에 유의 — **경로에 해당 파티션의 디렉토리가 이미 포함되어 있으면
접미사를 붙이지 않는다**(§2). 여기서 고쳐진 것은 접미사가 아니라 **자리**다.

**왜 금지?**
- 한 파티션만 무표기로 두면 "그 파티션은 기본, 나머지는 예외"라는 암묵적 계층이 생긴다
- 모든 파티션에 동일한 경로 규칙을 적용하므로 새 TSG를 추가할 때도 기존 경로를 유지할 수 있다
- Phase-0 는 처음부터 일관되게 `{WG}/` 를 썼다 → 이것이 정답

### ❌ 대소문자 혼재 금지

규칙 본문은 §2("네이밍 컨벤션")에 있다 — 여기에 다시 적지 않는다. 금지되는 모양만 든다:
`_{WG대문자}.json` 처럼 **대문자 접미사**, `{wg소문자}/` 처럼 **소문자 디렉토리**, `Ran1` 처럼 혼합.

---

## 관련 문서

- WG별 데이터 특성 (FTP 구조, TDoc 번호 체계): [wg_report_naming_patterns.md](../../tsg/build/phase-0/wg_report_naming_patterns.md)
- Phase-0 공통 가이드: [README.md](../../tsg/build/phase-0/README.md)
- Spec 작성 프로세스: [spec_writing_process.md](../process/spec_writing_process.md)
- 구현 프로세스/교훈: [implementation_process.md — 배포 운영 규칙](../process/spectra_operations_rulebook.md)
- docs 작성 프로세스: [docs_writing_process.md](../process/docs_writing_process.md)
- Query 표준: [query_standards.md](../../capability/answer/standards/query_standards.md)
- 명명 규칙: [naming_conventions.md](naming_conventions.md)
- Feature 기획 배치·산출물 계약: [README.md](../../capability/feature-planning/README.md)

---

## 변경 이력

완료된 구조 변경 내역은 이 파일의 Git 이력에서 확인한다:
`git log --follow -- docs/common/standards/directory_structure_guide.md`.
