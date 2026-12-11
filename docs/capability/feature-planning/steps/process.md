# Feature Planning 프로세스 정본 — feature 키워드에서 전 레이어 기획서까지

> **이 문서의 지위**: feature planning 트랙이 케이스 1건을 어떻게 만들고 어떻게 검사하는지에 대한 프로세스 SoT 입니다.
>
> 이 문서가 맡는 것은 **파이프라인 · 산출물 계약 · 게이트 · 개선 경로 · 피드백 수용 규칙** 입니다.
> 어느 문서가 무엇을 맡는지, 새로 만든 것을 어디에 두는지는 트랙을 관장하는
> [`../README.md`](../README.md) §2 배치 계약 한 자리에서만 선언합니다 — 같은 표를 두 곳에 두면 갈립니다.
> 바로 옆 문서만 여기 적어 둡니다: 용어의 사람용 정의는 [`glossary.md`](glossary.md),
> 코드가 읽는 기준 파일은 [`layer_axis_map.yaml`](layer_axis_map.yaml),
> Step 별 실행 절차 상세는 같은 디렉토리의 `step_*.md`,
> 조회 구조의 설계 근거와 확인 항목은 [`../flywheel/audits/current_state_assessment.md`](../flywheel/audits/current_state_assessment.md)에 있습니다. 건수와 커버리지는 각 케이스의 실행 결과로 확인합니다.

**축 개수를 문서에 고정해서 적지 않습니다.** 축 집합의 정본은 [`layer_axis_map.yaml`](layer_axis_map.yaml) 의 `axes` 이며, 게이트도 문서 상수가 아니라 그 YAML 을 읽습니다. 산문에 숫자를 적으면 축이 늘 때마다 문서가 어긋나므로, 개수가 필요하면 YAML 을 세십시오.

---

## 1. 파이프라인 전체 그림

케이스 1건은 Step 0 부터 Step 6 까지 한 방향으로 흐릅니다. 각 Step 은 `retrieval_log.json` 의 자기 몫 필드를 채우며, 뒤 Step 은 앞 Step 이 남긴 필드만 입력으로 씁니다.

```
feature 키워드 1건
      │
      ▼
Step 0  feature resolution    카탈로그 시드 → WI 코드 후보 → Neo4j 조회로 대응 확인
      │                      → wi_binding
      ▼
Step 1  layer sweep           축 SoT 전 축 × Qdrant 의미검색 · 결손은 census 로 근거화
      │                      → axes[]
      ▼
Step 2  cross-layer join      앵커 식별자 verbatim 양방 발견 시에만 조인 성립
      │                      → cross_layer_joins[]
      ▼
Step 3  WI activity           Tdoc·CR 건수 · 회의 · 추진사 · CR 임팩트
      │                      → activity
      ▼
Step 4  study + web           TR(study) 스윕 + 결손 지점만 웹 보강
      │                      → study · web_reinforcement
      ▼
Step 5  bounds / def sites    5a 제약값 되짚기 · 5b 제어 아티팩트 정의 자리 되짚기
      │                      → step5_bounds_probe.json · step5_definition_sites.json
      ▼
Step 6  synthesis             레이어별 자기완결 챕터 합성 · 원장 · 지문 기록
                             → 00·01·02 문서 + provenance
```

Step 0 에서 WI와의 대응을 확정하지 못하면 Step 3 은 SKIP 되고 Step 1·2·4·5·6 은 어휘 기반으로만 진행합니다. 대응 미확정은 파이프라인 중단 사유가 아니라 산출물에 명시할 사실입니다.

### 1.1 실행 전제

- **인프라**: Neo4j 는 WG 별로 물리 분리되어 RAN1~5 가 각각 7687~7691 포트를 씁니다. Qdrant 는 단일 인스턴스(6333)에 WG prefix 컬렉션을 둡니다. TSG_RAN Neo4j 인스턴스(7692)에는 `WorkItem`·`Tdoc`·`Meeting` 라벨 자체가 없으므로 WI 축 질의 대상이 아닙니다(`layer_axis_map.yaml` `wi_matching.out_of_scope_instances`).
- **LLM 호출**: 분류·매핑·평가·합성은 작업 세션(Claude 또는 Codex)이 직접 수행하며, 허용 범위는 AGENTS.md §1.2 가 정합니다. `scripts/capability/feature-planning/` 의 파이프라인 코드는 LLM API 를 호출하지 않습니다 — 임베딩도 이 호스트의 GPU 에서 로컬 인코더로 직접 만듭니다(AGENTS.md §1.2).
- **컬렉션 이름**: 코드가 컬렉션 이름 리터럴을 하드코딩하지 않습니다. `(spec, kind)` 를 `spec_registry.collection_for_spec()` 으로 해석합니다.
- **중간 산출물**: 재생성 가능한 probe 덤프·census 원자료는 `logs/capability/feature-planning/` 에 둡니다(gitignored). 케이스 디렉토리의 기본 파일은 §3 이 정하며, 합성 입력과 읽기 뷰 등 추가 구성은 [`../README.md` §4](../README.md#4-산출물-계약)를 따릅니다.

## 2. Step 요약 — 입력 / 출력 / 실패 조건

| Step | 입력 | 출력 (`retrieval_log.json` 키) | 실패 조건 (하나라도 해당하면 그 Step 은 실패) |
|---|---|---|---|
| [0 feature resolution](step_0_feature_resolution.md) | feature 키워드 · `feature_catalog.yaml` 시드 · Neo4j RAN1~5 | `wi_binding` | Neo4j 조회 근거 없이 대응 확정 · 카탈로그 `related_wids` 를 무검증으로 단정 · 정확 매치 질의로 대소문자 변종 누락 |
| [1 layer sweep](step_1_layer_sweep.md) | `wi_binding` · `layer_axis_map.yaml` axes | `axes[]` | 축 하나라도 verdict 무기록 · census 없이 부재 선언 · 의미검색 증거 없이 lexical-only 회수 주장 · hit 에 `disposition` 누락 |
| [2 cross-layer join](step_2_cross_layer_join.md) | Step 1 hits 의 chunk 본문 | `cross_layer_joins[]` | 앵커가 한쪽 축에만 있는데 조인 선언 · span 을 payload 메타데이터에서 취함 · 산문 추론으로 연결(false-join) |
| [3 WI activity](step_3_wi_activity.md) | `wi_binding.codes` · Neo4j RAN1~5 | `activity` | TSG_RAN 인스턴스에 WI 질의 · `Spec` 노드 중복을 무시한 spec 종수 집계 · `MODIFIES_SECTION` 커버리지 미명시 절 입도 주장 |
| [4 study + web](step_4_study_and_web.md) | Step 1 의 비-회수 축 · `tr_sections` | `study` · `web_reinforcement` | corpus 부재를 "알 수 없음"으로 위조 · url 또는 verbatim 없는 웹 주장 |
| [5a bounds probe](step_5_synthesis.md) | 표에 오른 식별자(`constraint_bounds.identifier_form`) · 축 스윕이 실제로 뒤진 파티션 전량 | `bounds_probes` | 창 안 이웃 필드의 범위 선언을 이 항목의 범위로 기록 · 조회 파티션을 코드에 고정해 뒤지지 않은 자리의 0 을 "corpus 없음"으로 굳힘 · 되짚기가 기록을 넘어 판정까지 함 |
| [5b definition sites](step_5_synthesis.md) | Step 2 조인의 앵커 · 합성 입력 본문이 백틱으로 감싼 식별자 | `definition_sites` | 절 제목 일치를 부분 일치로 넓힘 · 이름의 생김새로 종류를 정함 · 합성 입력이 제시한 후보를 정의 절 없이 인정 |
| [6 synthesis](step_5_synthesis.md) | 위 전부 + chunk 본문 | 00·01·02 문서 · `provenance` | 챕터가 자기완결이 아님 · 출처 없는 주장 · 결손 은폐 · 사내 축을 추정으로 채움 · 생성 후 손보수 |

되짚기 5a·5b 는 계약 문서를 따로 두지 않고 [`step_5_synthesis.md`](step_5_synthesis.md) 에 붙습니다 — 두 모듈의 `Spec:` 이 그 문서를 가리키고, 되짚는 대상이 그 문서가 본문에 요구하는 값이기 때문입니다. **모듈과 번호의 대응 정본은 `run_case.py` 의 `STEPS`** 이며, 사람이 읽는 같은 표가 [`../README.md`](../README.md) §3 에 있습니다.

## 3. 케이스 산출물 계약

feature 1건 = 케이스 디렉토리 1개입니다. 확정 계약은 다음과 같습니다.

```
docs/capability/feature-planning/cases/<FEATURE>_<slug>/
├── 00_feature_scope.md    ← feature 정의 · WI 코드와의 대응 근거 · release 범위 · corpus 안/밖 경계 선언
├── 01_feature_plan.md     ← 본체. 레이어별 자기완결 챕터 (Step 6 산출)
├── 02_evidence_ledger.md  ← 주장 ↔ 근거 원장 (chunkId · verbatim span · 외부 URL 구분 표기)
└── retrieval_log.json     ← 파이프라인 경유 증거
```

디렉토리 이름의 `<FEATURE>` 는 대응을 확정한 WI base 코드(예: `NR_Mob_enh2`)를 쓰고, 대응을 확정하지 못한 경우에만 feature 키워드를 대문자로 씁니다. `<slug>` 는 사람이 읽는 짧은 식별자입니다. 파일명에 날짜·버전·`_FINAL` 접미사를 붙이지 않습니다.

> 기본 파일의 책임과 회수 기록 스키마는 이 절이 정본입니다. 합성 입력·분할 읽기 뷰·웹 뷰·케이스 설명의 배치는 [`../README.md` §4](../README.md#4-산출물-계약)를 따릅니다. 재생성할 때도 같은 케이스 폴더를 쓰며 판본 하위 폴더를 만들지 않습니다.

### 3.1 `retrieval_log.json` 스키마

Step 문서가 필드를 지칭할 때는 아래 키 이름을 그대로 씁니다. 아래 블록은 필드 구조를 설명하는 예시입니다. 현행 producer는 schema_version 4를 생성하며, 필수 필드와 지원 버전은 `synthesize.py`와 각 게이트의 실행 계약을 따릅니다. 이 예시는 실행 기록이 아닙니다.

```json
{"schema_version":4,"case_id":"","feature_keyword":"",
 "wi_binding":{"bound":true,"codes":[],"release":"","binding_rule":{"rule":"","title_match_total":0,"ranked":[],"runner_up":[],"tdocs":0,"crs":0,"release_distribution":[],"title_evidence":[]},"evidence":[{"wg":"","tdoc_count":0,"cr_count":0}],"catalog_seed":{"file":"","wids":[],"validated":false,"resolved":{},"note":""}},
 "axes":[{"axis_id":"","specs":[],"standard_concept":"","verdict":"recovered|absent|out_of_corpus|inconclusive","verdict_reason":"","lanes_exhausted":{},"identity_term_count":0,"serialized":{"used_hits":0,"omitted_duplicate":0,"omitted_over_top":0,"dropped_hits":0,"census_rows":0,"census_omitted":0},"probes":[{"kind":"semantic|lexical","lexical_class":"abbreviation|descriptive|anchor_identifier","lane":"","round":0,"method":"","query":"","collection":"","spec":"","top":16,"hits":[{"chunkId":"","score":0.0,"spec":"","sectionNumber":"","disposition":"used|dropped","reason":""}],"omitted":{"used_duplicate_chunkid":0,"used_over_effective_top":0,"dropped":0,"rule":""}}],"census":[{"collection":"","spec":"","matched":0,"total":0,"term":"","tokens":[],"identity":true,"lane":"","round":0,"method":"","text_field":"","latest_filter_applied":false}]}],
 "cross_layer_joins":[{"anchor":"","kind":"asn1_ie|mac_ce|dci_field|clause_citation|inter_node_message","pairs":[{"axis":"","chunkId":"","verbatim":"","pairs_in_axis":0}]}],
 "activity":{"skipped":false,"tdocs":{"RAN1":0},"crs":{"RAN1":0},"meetings":[{"wg":"","meeting":"","meetingNumberInt":0,"canonical":"","tdocs":0,"crs":0}],"companies":[{"company":"","tdocs":0,"crs":0,"per_wg":{}}],"cr_section_coverage":{"crs_total":0,"crs_with_spec_edge":0,"crs_with_section_edge":0,"ratio_spec":0.0,"ratio_section":0.0,"clauses_affected_text":{"filled":0,"of":0,"note":""},"spec_count_distinct_specnumber":0,"per_wg":{},"per_spec":{},"sections":[{"wg":"","spec":"","section":"","title":"","crs":0}],"note":""},"per_code":{},"codes_observed":[],"base_code":"","code_match":"","entry_relation":"","endpoints":{},"release":"","count_semantics":"","denominator_caveat":"","tail_caveat":"","crosscheck":{}},
 "study":{"trs":[{"tr":"","collection":"","chunkId":"","section":"","role":"","role_cue":"","score":0.0,"disposition":"used|dropped","reason":"","related_axes":[{"axis_id":"","via":"spec_number|join_anchor","basis":""}],"related_axes_note":"","query":"","release":"","meeting":"","agenda_item":""}],"scanned":{"elements":0,"used":0,"dropped":0,"drop_reasons":{},"rule":""},"selection":[],"term_selection":{},"summary":{},"gaps":[{"gap_id":"","condition":"","axis_id":"","gap":"","what_to_confirm":"","status":""}],"checks":{}},
 "web_reinforcement":[{"gap":"","gap_id":"","condition":"","axis_id":"","url":"","verbatim":"","retrieved_by":"claude-direct"}],
 "truncation":{"effective_top":0,"effective_top_source":"","hits":"","census":"","joins":"","study":"","totals":{"used_hits":0,"omitted_duplicate":0,"omitted_over_top":0,"dropped_hits":0,"census_omitted":0},"join_triage":{"generic_anchor_joins":{},"rejected_anchors":{}},"sources":[{"path":"","bytes":0,"sha256":""}]},
 "provenance":{"pipeline":"scripts/capability/feature-planning/run_case.py","answer_sha256":null,"regenerated":false}}
```

불변 규약 여섯 가지입니다.

- **모든 hit 에 `disposition` 이 필수입니다.** 회수된 rank-1 을 사유 없이 드롭하면 blocking 위반입니다(`disposition:"dropped"` + `reason` 기재로만 드롭 가능).
- **`absent` 는 식별 어휘를 세어 본 뒤에만 씁니다.** 같은 축의 `census` 행마다 `identity` 표시가 있고 `identity:true` 행이 하나 이상이어야 합니다. 그 식별 어휘 행들의 `total` 이 전부 0이면 `absent` 의 근거 형식을 충족하지 못하며, `matched` 가 하나라도 0보다 크면 전수에 있는 것을 부재라 한 것입니다. 이웃 어휘(`identity:false`)의 일치 건수로 부재를 뒤집지 않습니다. 미적재와 범위 밖 여부는 §4.1의 corpus 경계 검사로 대조하고, 회수 실패 그 자체는 부재의 근거로 쓰지 않습니다.
- **어휘 3갈래를 소진하지 않은 0건은 `inconclusive` 입니다.** `absent` 축의 `probes[]` 는 `abbreviation`·`descriptive`·`anchor_identifier` 를 전부 갖습니다. 한 갈래만 돌린 0건으로 축을 닫으면 blocking 위반입니다.
- **카탈로그 시드는 후보이지 근거가 아닙니다.** `wi_binding.catalog_seed.validated: false` 를 그대로 적는 것은 정상이며 위반이 아닙니다. 위반은 그 후보가 근거로 승격되는 경로입니다 — 독립 `evidence` 없이 시드만으로 대응을 확정하거나, 미검증 시드 WID 를 스코프 문서에 자격 표기 없이 인용하거나, 블록을 지워 대조를 비껴가는 것입니다.
- **잘라낸 것은 세어서 남깁니다.** 전 축의 hit·census·join 을 그대로 직렬화하면 로그가 수십 MB 로 불어나 게이트가 열지 못하므로 프로브·조인 단위로 상한을 둡니다. 상한을 넘겨 빠진 분량은 `truncation` 과 프로브별 `omitted` 에 건수로 남기며, 세지 않은 절삭은 무기록 드롭과 같은 위반입니다. `truncation.sources` 는 각 Step 중간 산출물의 바이트·sha256 이라 최종 로그만 받은 쪽도 원본 대조가 됩니다.
- `provenance.pipeline` 은 실행 진입점의 경로입니다. 이 경로만으로 실행 여부가 증명되지는 않습니다. 실제 실행은 입력·중간 산출물의 해시와 실행 기록으로 대조하며, `provenance.regenerated`는 재생성 선언값입니다.

블록의 값은 자리와 형태를 보이는 자리표시자이며, 조건부로만 나타나는 자리가 셋 있습니다. `activity` 는 Step 3 이 SKIP 되면 `skipped:true` 와 빈 집계 키만 남고 나머지 자리는 아예 없습니다. `truncation.join_triage` 는 `{generic_anchor_joins:{count, by_kind, reason, sample}, rejected_anchors:{count, by_reason}}` 형태로, 등재되지 않은 조인을 건수와 표본으로만 남기는 자리입니다. `axes[].serialized` 와 `probes[].omitted` 는 Step 6 직렬화가 붙이는 절삭 회계이며 Step 1 중간 로그에는 없습니다.

위 블록의 키 중 `binding_rule`·`verdict_reason`·`lanes_exhausted`·`identity_term_count`·`serialized`·`lane`·`round`·`method`·`omitted`·`scanned`·`selection`·`term_selection`·`role_cue`·`related_axes_note`·`condition`·`effective_top_source`·`per_code`·`crosscheck`·`checks` 는 판단을 되짚기 위한 기록용 필드입니다. 게이트가 요구하는 필수 키는 앞의 규약이 지목한 것들이고, 기록용 필드는 그 판단이 무엇을 근거로 내려졌는지를 산출물 안에 남기려고 덧붙였습니다. 중간 로그에만 두면 검사했다는 사실이 최종 산출물에서 사라지므로 최종 로그까지 올립니다.

### 3.2 각 파일의 책임

- `00_feature_scope.md` — 무엇을 다루고 무엇을 다루지 않는지의 선언입니다. WI와의 대응 근거(WG별 실증 건수), release 범위, 그리고 corpus 밖으로 남기는 항목(사내 모듈·담당·공수)을 명시합니다. 이 파일이 뒤 문서들의 범위 계약입니다.
- `01_feature_plan.md` — 본체입니다. **역할 챕터**(단말 / 망 / 검증)로 조직하고 레이어는 챕터 안의 소절로 내립니다. 챕터 목록·순서의 정본은 `layer_axis_map.yaml` `document_skeleton` 이며, 행위 항목은 주체 태그의 소속(`normative_actors[].side`)으로 챕터에 배정됩니다. 같은 레이어가 단말 챕터와 망 챕터에 나뉘어 나타나는 것은 정상입니다 — 같은 spec 이 양쪽 의무를 함께 규정하기 때문입니다. 각 소절은 그 레이어 담당자가 자기 소절만 읽어도 자기완결이어야 합니다. 레이어를 가로지르는 절차 순서는 어느 소절에도 속하지 않으므로 **절차 갈래(lane)** 단위로 모읍니다 — 갈래 계약은 `layer_axis_map.yaml` `procedure_lanes`, 단계 표의 열은 `procedure_order` 가 선언하고, 상세 렌더 계약은 [`step_5_synthesis.md`](step_5_synthesis.md) 에 있습니다.
- `02_evidence_ledger.md` — 본문 인용을 원장의 근거 행으로 되짚는 문서입니다. 하나의 근거가 여러 주장을 지지할 수 있으며, 한 주장이 여러 근거를 들면 각 인용을 원장에서 찾을 수 있어야 합니다. 근거 종류별 절에서 식별자·본문 span·집계 조건을 확인하고, corpus 밖 근거는 별도 웹 절의 URL과 verbatim 블록으로 구분합니다.
- `retrieval_log.json` — 회수·판정·출처를 담는 기록이며 게이트의 주 입력입니다. 실제 파이프라인 경유 여부는 입력·중간 산출물 해시와 실행 기록으로 함께 확인합니다.

## 4. 게이트

기존 `audit_answer.py` 의 grounding 계열과 over-claim 아키타입은 산출물 종류와 무관하게 필요하므로 그대로 재사용합니다. 다만 board 밖 문서에 기존 게이트를 돌리면 관련 결함이 검사되지 않아도 PASS 가 나온다는 실측이 있으므로(`../flywheel/audits/current_state_assessment.md` §7.2 — 표준 README 1건에 31/32 통과), 이 트랙 고유의 실패 양식을 잡는 게이트를 신설합니다.

| 게이트 | 잡는 것 | 주 입력 |
|---|---|---|
| `check_feature_layer_coverage.py` | 축별로 회수(chunkId+score) 또는 census 근거 결손 중 하나를 반드시 달게 강제. 무기록 누락과 무기록 hit 드롭을 FAIL | `retrieval_log.json` `axes[]` |
| `check_feature_corpus_boundary.py` | 사내 축(모듈·담당·공수) 침범과 근거 없는 단정을 차단. 웹 보강 주장에 url·verbatim 이 붙었는지 검사 | `01_feature_plan.md` · `02_evidence_ledger.md` · `web_reinforcement[]` |
| `check_feature_wi_binding.py` | WI 코드·release 범위와의 대응 여부. 카탈로그 시드 WID 를 `validated:false` 상태로 단정했는지, 정확 매치 질의 흔적이 있는지 검사 | `retrieval_log.json` `wi_binding` · `00_feature_scope.md` |
| `check_feature_reader_contract.py` | 산출물이 **독자의 축**으로 조직됐는지. 생산 장치 조어의 본문 유출, 역할 챕터 부재, 개시 조건이 다른 절차의 단일 시퀀스 병합, release 혼재 서술을 FAIL | `01_feature_plan.md` · `layer_axis_map.yaml` |
| `check_feature_translation_lexicon.py` | 본문에 쓴 한국어 표기가 **단어집의 판정을 얻었는지**. 판정 없는 어간 잔존, 생산자 어휘·과번역으로 판정된 표기의 본문 잔존, 접두사가 붙어 대조를 빠져나간 조어, 렌더러가 쓰는 선언 표기 자체의 조어 혼입, 단어집이 스스로에 대해 적어 둔 계수의 낡음을 FAIL | `01_feature_plan.md` · `layer_axis_map.yaml` · `translation_lexicon.yaml` |
| `check_feature_absence_vocabulary.py` | 부재·미확인 항목의 표기가 일관되는지 검사. 표기의 중복, 폐기한 표기의 재사용·사용 지시, 인용이 필요한 축의 근거 누락, 독자용 용어 설명 누락을 FAIL | `cases/**/*.md` · `layer_axis_map.yaml` `absence_vocabulary` |
| `check_feature_decidability.py` | 문장이 **구현자가 판정할 수 있는 형태**인지. 주체 미표기·주체와 축 불일치, 한쪽 끝만 적힌 규정 값, 종결 조건 부재를 FAIL | `01_feature_plan.md` · `retrieval_log.json` · `layer_axis_map.yaml` |
| `check_feature_flywheel_store.py` | 교훈 저장소가 스스로 정합한지. id 형식·중복, 참조 무결성, 번호 공간 격리, taxonomy↔registry 대응, 카운터 드리프트, `enforced` 규칙의 게이트 실재, 판정 행 표와 코드의 대응을 FAIL | `flywheel/lessons/*.yaml` · 게이트 스크립트 · 러너 |
| `check_feature_span_provenance.py` | 원장에 적힌 인용과 축 판정을 **corpus 로 되짚어** 확인. 원장 인용의 근거 기록이 로그의 컬렉션으로 해석되는지, chunkId 가 실재하는지, 인용 span 이 그 chunk 본문에 그대로 있는지, 회수 판정이 본문 식별 어휘로 지지되는지를 FAIL 로 잡음 | `02_evidence_ledger.md` · `retrieval_log.json` · Qdrant corpus |
| `check_feature_docs_layout.py` | 문서 트리 루트가 **배치 계약대로**인지. 관장 문서가 선언하지 않은 항목이 루트에 생겼거나, 선언한 자리가 실재하지 않거나 종류가 다르면 FAIL. 트리 안의 문서가 트리 안을 가리키는 링크가 열리지 않는 것도 FAIL (케이스가 아니라 트리 한 벌을 봅니다) | `README.md` 배치 계약 표 · `docs/capability/feature-planning/` 트리 |
| `check_feature_byproduct_layout.py` | 이 트리 **밖의 로그·코드 디렉토리 두 곳**이 선언대로인지. 로그 트리에 케이스 회수 기록이 선언하지 않은 이름의 디렉토리가 있거나, 코드 트리에 선언한 이름꼴 밖의 항목이 있거나, 러너가 부르지 않는 게이트가 있거나, 아무도 부르지 않는 모듈이 남아 있으면 FAIL (문서 트리 게이트의 형제입니다) | `README.md` 부산물 트리 계약 표 · 케이스 회수 기록 · `logs/capability/feature-planning/` · `scripts/capability/feature-planning/` · 러너 |
| `check_feature_judgment_output.py` | 산출물이 **전사를 넘어 판정을 내놓았는지**. 판정 자리 부재, 네 칸 중 빈 칸이 있는 판정 행, 선언 밖 판정어, 판정 못 한 건수 미공개, 회수했는데 이름 색인에 없는 앵커, 번호가 종속의 반대인 단계, 목차 부재·끊긴 목차 행·제목 깊이 건너뜀, 담당 장 밖에 실린 그 담당의 레이어, 같은 축에서 항목 종류마다 갈리는 주체 태그를 FAIL | `01_feature_plan.md` · `retrieval_log.json` · `synthesis.json` · `layer_axis_map.yaml` `judgments`·`document_skeleton`·`owner_groups` |
| `check_feature_constant_column.py` | 표의 열이 **실제로 행을 가르는지**. 되읽는 사람이 읽는 표에 모든 행에서 값이 같은 열이 남아 있음, 그 열이 판정 열이어서 떨어질 수 없는 판정이 판정 표의 모습으로 섬, 접었다고 적은 문구가 가리키는 열이 뒤 표에 그대로 남아 같은 값을 두 번 말함을 FAIL. 계약 표는 값을 표 위에 보존하고 공용 파서가 각 행을 유일하게 복원할 때 접으며, 남은 상수 열은 advisory 로 알립니다 | 케이스의 `*.md` 문서 본문 · `layer_axis_map.yaml` `table_rendering`·`evidence_ledger.tables`·`judgments` |
| `check_feature_ui_view.py` | 케이스를 읽는 **웹 뷰가 현재 문서 본문을 정직하게 보여 주는지**. 본문이 바뀐 뒤 다시 생성하지 않은 오래된 뷰, 화면이 읽는데 자료에 없는 이름, 가리켜 놓고 싣지 않은 장과 아무도 부르지 않는 조각, 문서 본문의 번호·머리글·절 차례와 갈린 뷰의 차례, 문서 본문 선언·뷰 실측·조각 실적 셋이 갈리는 수, 담당이 비거나 선언 밖인 이름, 닿지 않는 원문·검색 링크, 자료형·읽기 오류를 FAIL. `ui/` 경로의 실제 부재는 SKIP | 케이스의 `retrieval_log.json` · `ui/` · `01_feature_plan.md` |

공통 규약입니다.

- 종료 코드 0은 blocking FAIL이 없다는 뜻입니다. 개별 검사의 PASS·FAIL·SKIP과 실제 판정 범위는 출력에서 확인합니다. BLOCKING 과 ADVISORY 는 하위 도구에 `--strict` 를 넘기는지로 구분합니다.
- 등록은 `scripts/common/data-integrity/run_all_integrity_checks.py` `main()` 안의 `tools` 리스트에 `(name, argv)` 튜플을 추가하는 방식입니다. `data-integrity/` 밖 스크립트도 등록 가능합니다(출처: `../flywheel/audits/current_state_assessment.md` §7.4).
- 배치 위치는 `scripts/capability/feature-planning/` 입니다. 5 WG 파티션 전부를 소비하는 cross-phase 도구이므로 WG-first 규칙의 적용 대상이 아닙니다(`../README.md` §2).

### 4.1 게이트별 FAIL 판정

게이트가 무엇을 FAIL 로 잡는지를 검사 이름 단위로 못 박습니다. 이름은 게이트 출력의 `[FAIL] blocking <게이트>/<검사>` 줄에 그대로 찍히므로, 지적을 받았을 때 어느 계약이 깨졌는지 검사 이름으로 지목할 수 있습니다.

**`check_feature_layer_coverage.py`** — 축 집합이 SoT 대로 다 채워졌고, 각 축의 verdict 가 자기 형식의 근거를 갖췄는지

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.retrieval_log` | `retrieval_log.json` 부재·읽기·파싱 오류, 지원되지 않는 정수 `schema_version`, 또는 최상위 객체·축 목록·문자열 `axis_id`·중첩 probe/hit/census의 형식 오류. census 계수는 `0 ≤ matched ≤ total`인 정수나 숫자 문자열이며, `identity`는 불리언으로 받음 |
| `axis.universe` | `layer_axis_map.yaml` 의 축 중 `axes[]` 에 빠진 것이 있거나 `axis_id` 가 중복된 경우 (SoT 밖 축이 더 있는 것은 boundary 게이트 소관) |
| `axis.verdict_vocabulary` | `verdict` 가 `recovered`·`absent`·`out_of_corpus`·`inconclusive` 밖 |
| `axis.evidence_form` | verdict 별 근거 형식 불충족 — `recovered` 인데 `chunkId`+`score` 를 갖춘 `used` hit 0건 / `absent` 인데 **식별 어휘** census 행 0건(이웃 어휘 행만 있는 경우 포함), 또는 갈래 표기 없는 census 행 존재, 또는 식별 어휘 census `total` 이 전부 0(=미적재), 또는 식별 어휘 census `matched>0` / `inconclusive` 인데 probe 0건. 결손 근거는 **식별 어휘 census 로만** 판정합니다 — 이웃 어휘(`handover`·`mobility`)가 세어졌다는 사실로 부재를 뒤집으면 게이트가 되레 이웃 어휘의 동시 출현을 귀속 근거로 요구하게 됩니다 |
| `axis.semantic_evidence` | `recovered` 축에 `kind:"semantic"` 이면서 `score` 를 가진 hit 이 없음 — lexical 만으로 회수를 주장 |
| `axis.vocabulary_exhaustion` | `absent` 축의 probe 가 `abbreviation`·`descriptive`·`anchor_identifier` 3갈래를 소진하지 않음 (→ `inconclusive` 여야 함) |
| `axis.hit_disposition` | hit 의 `disposition` 이 `used`/`dropped` 밖이거나, `dropped` 인데 `reason` 이 공란 |
| `contract.spec_field_declared` | `collection_contracts` 의 kind 중 `spec_field` 키를 **적지 않은** 것이 있음 — payload 에 spec 필드가 없으면 키를 빼는 것이 아니라 명시 `null` 을 적습니다. 키 부재와 명시 null 은 코드에서 같은 값으로 읽히지만 사람에게는 "없다"와 "안 적었다"로 갈립니다 |
| `probe.spec_discrimination` | spec 조건이 선언된 kind 의 컬렉션을 특정 spec 으로 조회했는데, `used` hit 이 밝힌 자기 spec 이 그와 다름 — 조건이 사라져 다른 spec 의 근거로 회수가 성립한 경우. hit 이 spec 을 밝히지 못하면 **판정 불가**로 따로 세어 공시하며 통과로 처리하지 않습니다 |
| `census.spec_discrimination` (advisory) | `total>0`인 census 행에서 `(컬렉션, 토큰, matched, total)`은 같고 spec만 다른 쌍을 확인합니다. 같은 계수는 정상 필터에서도 가능하므로 충돌이 있으면 SKIP으로 판정을 보류하고 실제 hit/spec 또는 필터 검증 기록을 대조합니다. 대조 대상이 있고 충돌이 없으면 PASS, 대상이 없으면 SKIP입니다 |
| `plan.axis_chapters` (advisory) | 어떤 축이 본문에서 축 id·표준 개념·spec 번호 중 어느 것으로도 지목되지 않음 |
| `axis.absence_stated` | 코드 블록 예제를 제외한 본문에서 판정. 결손으로 판정한 축인데 본문 소절이 그 결손을 판정으로 적지 않음. 대상은 **회수 판정이 내려진 축**뿐이고, 회수되지 않은 축은 근거 부재 자체가 판정이라 대상 밖입니다. 대상이 0건이면 PASS 가 아니라 SKIP 으로 남깁니다 |
| `axis.cross_axis_only_disclosed` | 코드 블록 예제를 제외한 본문에서 판정. 근거가 전량 범-축(기고·CR·TR)에서만 온 적재 spec 을 본문이 그대로 밝히지 않음 — 레이어 규정을 댄 것이 아닌데 댄 것처럼 읽힙니다 |
| `axis.declared_spec_cited` | 축이 선언한 대상 spec 을 그 소절이 한 건도 인용하지 않음 |
| `axis.reason_machine_echo` | 기계 판정 사유(로그 필드 값)가 독자 문서 본문에 그대로 실림 |
| `axis.zero_recovery_disclosed` | 코드 블록 예제를 제외한 본문에서 판정. 근거 0건인 대상 spec 을 본문 소절이 이름으로 밝히지 않음 |
| `census.body_claim_form` | 코드 블록 예제를 제외한 본문에서 판정. 결손 주장이 본문에 선언된 형식으로 전량 실리지 않음 |
| `overview.count_column_matches_log` | 한눈에 보기 표의 숫자 칸이 그 열 이름이 약속한 양과 다름 — 본문 칸과 회수 기록의 선언된 자리(`overview_table.count_columns[].log_path`) 값이 불일치, 표의 열 구성이 선언과 다름, 또는 그 표를 본문에서 찾지 못함. 열 이름이 회수한 근거 전부를 말하는데 실린 값이 본문 표시 상한이면, 상한에 걸린 레이어가 전부 같은 수로 보여 어느 레이어가 두껍고 얇은지 독자가 가릴 수 없습니다 |
| `axis.state_matches_evidence` | 근거 상태 표기가 그 레이어가 실제로 댄 것과 다름. 표기가 적히는 자리 전부를 봅니다 — 절 머리 줄과 한눈에 보기 표의 상태 칸. **회수 판정을 그대로 옮기지 않습니다**: 회수는 됐으나 대상 표준의 규범 본문 근거가 없는 레이어는 선언된 다른 표기(`axis_title_correspondence.no_own_body_state`)로 적어야 합니다. 판정을 그대로 옮기면 이 검사는 "생성기가 제 입력을 옮겼는가" 만 묻게 되고, 결함이 바로 그 모양으로 나왔습니다. 표기가 적힌 자리를 한 곳도 찾지 못하면 PASS 가 아니라 FAIL |
| `scope.state_reason_paired` | 답할 수 있는 범위 표에서 기본값이 아닌 상태로 적힌 행의 이유 칸이 비었음(빈 칸 표기 포함). 판정만 있고 그렇게 본 까닭이 문서 본문에 없으면 독자는 판정을 확인할 방법이 없습니다. 기본값 상태(`scope_table.reason_optional_state`)는 이유를 물을 것이 없어 대상 밖이며, 대상이 0건이면 FAIL |

**`check_feature_corpus_boundary.py`** — corpus 안/밖 라벨이 실제 적재 상태·근거 기록과 일치하는지

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.body_readable` | 검사 대상 본문 파일을 UTF-8로 읽는 중 `OSError` 또는 `UnicodeDecodeError` 발생 |
| `boundary.absent_requires_in_corpus` | `absent` 축의 대상 spec 이 전부 corpus 밖(→ `out_of_corpus` 여야 함), 또는 census 에 `total>0` 행이 없음 — 미적재와 부재의 혼용 |
| `boundary.out_of_corpus_justified` | corpus 에 적재된 spec 을 `out_of_corpus` 로 표기하면서 전수 `total=0` 검증 기록도 없음 |
| `boundary.out_of_corpus_no_receipt` | `out_of_corpus` 축에 `used` chunkId 가 붙어 있음 — 라벨과 근거 불일치 |
| `boundary.foreign_axis_declared` | 축 지도 밖 축(사내 SW 모듈 등)이 `out_of_corpus`/`inconclusive` 가 아니거나, corpus 근거 기록이 붙었거나, 본문 언급에 corpus 근거 아님 표기가 없음 |
| `boundary.web_reinforcement_form` | `web_reinforcement[]` 의 `gap`·`url`·`verbatim`·`retrieved_by` 중 공란이 있거나 `url` 이 `http(s)://` 형식이 아님 |
| `boundary.web_marked_in_body` | 웹 보강이 본문 어디에 쓰였는지 찾을 수 없거나, 인용 자리에 corpus 근거 아님 표기가 없음 |
| `boundary.foreign_spec_marked` | 본문이 corpus 미적재 spec 을 참조하면서 근접 위치에 출처 표기(미적재·웹 보강)를 달지 않음 |
| `census.partitions_exhausted` | census 분모가 그 spec 이 적재된 전 컬렉션을 덮지 못함. 분모는 선언이 아니라 corpus 를 직접 물어 세웁니다 — 손으로 적은 컬렉션 목록을 분모로 삼으면 파티션 하나가 빠진 채 '전수' 가 됩니다 |
| `boundary.declared_marker_recognized` | 축 지도가 처방한 corpus-밖 표기를 이 게이트의 인식 어휘가 못 알아봄(케이스와 무관한 1행). 선언에 그 표기가 한 건도 없는 경우도 FAIL — 대조 대상이 없는 것은 통과가 아닙니다. 인식 어휘를 선언에서 읽어 오지 **않는** 것이 이 검사의 요건입니다: 읽어 오면 무엇을 적어도 저절로 통과합니다 |

**`check_feature_wi_binding.py`** — WI 대응과 release 범위가 실제 조회로 확인됐는지, 대응 확정에 실패했으면 그 사실이 명시됐는지

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.scope_doc` | `00_feature_scope.md` 부재·공란 — WI 대응 여부를 공시할 문서 본문이 없음 |
| `wi.binding_declared` | `wi_binding` 블록이 없거나 `bound` 가 bool 이 아님 |
| `wi.codes_present` | `bound:true` 인데 `codes` 공란, 또는 `bound:false` 인데 codes 에 유사 WI 를 부착 |
| `wi.evidence_counts` | `bound:true` 인데 `evidence[]` 가 비었거나, WG 라벨이 SoT 밖이거나, 건수가 정수가 아니거나, `tdoc_count+cr_count` 합계가 0 |
| `wi.codes_in_scope_doc` | 로그의 WI 코드가 `00_feature_scope.md` 에 없음 |
| `wi.unbound_disclosure` | `bound:false` 인데 스코프 문서에 `disclosure.unbound` 선언 문구가 없음 |
| `wi.release_scope` | `wi_binding.release` 가 공란이거나 스코프 문서 본문에 그 release 가 없음 |
| `wi.catalog_seed_validated` | 시드 파일 부재 / SoT 카탈로그가 시드를 단 feature 인데 `catalog_seed` 블록이 없거나 시드 WID 가 `wids` 에서 빠짐 / `validated` 가 아닌 시드를 대응 확정의 근거로 사용 — 독립 `evidence` 없이 대응을 확정했거나, 시드 WID 를 스코프 문서에 자격 표기(SoT `unvalidated_disclosure_markers`) 없이 인용 |
| `wi.release_consistency` (advisory) | 본문에 선언 release 밖 release 토큰이 취지 설명 없이 등장 |
| `wi.suffix_axis_coverage` (advisory) | 실측이 잡힌 WG 인데 대응 접미사 축(`-Core`/`-Perf`/`-UEConTest`) 코드가 `codes` 에 없음 |
| `cr.harvested_value_repaired` | 뽑아 온 식별자가 선언된 되돌리기(`harvested_value_repair.seats`)를 통과하지 못한 꼴로 단계 기록에 남음 — 코퍼스가 실수 꼴로 담은 CR 번호를 그대로 실으면 독자가 그 문서를 조회할 수 없습니다. 파이프라인을 다시 돌리지 않고 남은 값만 봅니다. 선언된 자리가 단계 기록에 한 건도 없으면 SKIP 으로 남기며 통과로 처리하지 않습니다 |
| `wi.release_bindings_grounded` | release별 대응을 뒷받침할 근거가 부족함 — 해당 release의 검색에 사용한 식별자와 검색된 WI 코드의 대응이 확인되지 않음 |

**`check_feature_reader_contract.py`** — 산출물이 독자의 분해축으로 조직됐는지

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.plan_doc` | `01_feature_plan.md` 를 열 수 없거나, 스코프·선언된 추가 본문을 읽는 중 파일 종류·읽기 권한·UTF-8 오류가 발생. 선택 본문의 실제 부재는 허용 |
| `vocab.coined_term_in_body` | `audience_vocabulary.coined_terms[].term` 이 예외 구역 밖 본문에 등장 |
| `vocab.verdict_surface` | verdict 기계 토큰(`recovered` 등)이 예외 구역 밖 본문에 등장 — 본문은 `verdict_surface` 표기를 써야 함 |
| `vocab.glossary_sync` | `glossary.md` 가 `[SPECTRA-coined]` 로 표시한 용어가 `coined_terms` 에 미등재 (양방향 대조) |
| `skeleton.role_chapters` | `document_skeleton.chapters` 의 챕터가 본문에 없거나 선언 순서와 다름 |
| `skeleton.actor_chapter_placement` | 행위 항목의 주체 태그 소속(`side`)이 그 항목이 실린 챕터의 `side` 와 다름 |
| `skeleton.name_slot_form` | 선언의 이름 자리(`title`·`columns`·`*_column`)에 이름이 아니라 물음이 적힘. 물음은 축마다 있는 `question` 자리에서 던지므로, 제목까지 물음이면 합성기가 같은 문장을 잇달아 두 번 찍고 목차에는 이름이 남지 않아 독자가 장을 고를 수 없습니다. 어휘 대조로는 걸리지 않습니다 — 쓰인 낱말은 전부 이미 판정된 일반어이고, 어긋난 것은 낱말이 아니라 문장 꼴입니다 |
| `lane.declared` | 절차 단계 표가 있는데 갈래 구조가 없음 — 개시 조건이 다른 절차를 한 시퀀스로 병합 |
| `lane.trigger_grounded` | 갈래에 개시 조건 서술이 없거나 그 조건에 chunkId 근거가 없음 |
| `lane.step_assignment` | 단계 표의 데이터 행이 0건이거나, 단계 행이 어느 갈래 절에도 속하지 않음 |
| `release.split_required` | 한 서술 단위가 서로 다른 release 접사를 2개 이상 인용하는데 release 로 갈린 하위 구조가 없음 |
| `release.base_then_delta` | release 라벨 형제 절의 순서가 낮은 release 우선이 아님 — 기본 기능이 확장보다 뒤에 옴 |
| `release.untagged_claim` | release 를 주장하는 묶음에 같은 release 의 접사·식별자 이름·원문 판본 근거가 없거나, 회수 기록·본문 캐시의 읽기·UTF-8·JSON 형식·본문 결속 검사에서 오류가 발생 |
| `lane.step_means_declared` | 단계 표의 데이터 행이 0건이거나, 교환 수단 칸이 선언 밖 표기이거나, 상대가 적힌 단계를 자기 처리 표기로 덮음 |
| `vocab.machine_token` | 선언에서 뽑은 기계 토큰이 산문 줄에 그대로 남음 |
| `vocab.protected_keep_source` | `keep_source` 로 선언된 표준 영문 표기를 한국어로 옮겨 적음(조사·서술 어미가 이어 붙은 꼴 포함) |
| `vocab.protected_unify` | 한 개념을 `unify` 선언이 정한 표기 대신 다른 표기로 부름 |
| `vocab.protected_pair_first_mention` | `pair_first_mention` 표기의 첫 등장 자리에 표준 표기 병기가 없음 |
| `vocab.protected_declaration` | 보호 표기 선언 자체가 성립하지 않음(행동 이름 오기) — 선언이 잘못되면 위 세 검사가 해당 표기를 검사하지 못합니다 |
| `vocab.protected_candidates_adjudicated` | 산출물과 인용 원문을 대조해 뽑은 표기 후보 가운데 선언이 판정하지 않은 것이 남음 — 보호 목록이 사람이 짚어 준 항목으로만 자라지 않게 붙드는 자리입니다. 사람이 건넨 표는 표본이지 목록이 아닙니다. 인용 원장의 읽기 오류도 FAIL 이며 코드 블록 예시는 후보 추출에서 제외합니다 |
| `vocab.match_rule_declared` | 대조 규칙 선언이 구현과 다르거나 `prefix_min_term_length` 가 양의 정수가 아님. 길이 진단은 선언된 실제 음절 수를 사용하며 bool·실수·문자열은 정수로 받지 않음 |
| `release.row_own_evidence` | 묶음 전체는 자기 release 근거를 들지만 그 안의 한 행이 반대쪽 release 근거만 듦 |
| `release.row_identifier_release` | 행이 말하는 식별자가 corpus 이름(`-rNN`)으로 요구하는 release 보다 낮은 묶음에 실림 |
| `release.inline_label_identifier` | 산문·표 칸에 손으로 적은 release 라벨이 그 줄이 말하는 식별자와 어긋남 |
| `release.row_unadjudicated` (advisory) | release 를 주장하는 행 가운데 앞의 두 행이 모두 판정 대상으로 삼지 않은 행이 있음 — 앞 두 행은 각자 자기 대상만 봅니다. 하나는 release 접사를 단 근거를 든 행만, 다른 하나는 registry 가 아는 이름을 든 행만 판정합니다. 두 조건에 모두 걸리지 않는 행은 어느 쪽에서도 세지 않은 채 두 PASS 뒤로 지나가므로, 독자가 그 행의 release 를 근거로 확인하려 하면 확인할 자리가 없습니다. 판정 대상이 0건이면 SKIP 이 아니라 '대상 없음' 을 판정문에 적습니다. advisory 인 이유는 행마다 release 근거를 다는 계약이 아직 정의되지 않았기 때문입니다. 계약 개선은 AGENTS.md §3.1에 따라 작업 세션이 근거·영향을 검토하고 검증해 직접 결정합니다. blocking 으로 올릴 조건: 행 단위 release 근거 표기가 계약에 정의되면 |
| `artifact.unmapped_stated` | 제어 아티팩트 표에서 대응을 싣지 못한 칸이 빈칸으로 남음. 빈칸은 '해당 아티팩트가 없다' 와 '찾지 못했다' 를 구분해 주지 않으므로 선언된 빈 자리 표기(`control_artifact_map.unmapped_axes`)로 적어야 합니다 |
| `artifact.unmapped_axis_grounded` | 빈 자리 칸이 든 축이 그 칸의 실제 상태와 어긋남. 「근거 못 찾음」 은 표준 원문을 열라는 지시이고 「해당 없음」 은 열 것이 없다는 말이라, 성립하지 않는 자리에 앞의 축을 달면 독자는 없는 것을 찾으러 갑니다 — 틀린 축은 빈 칸보다 나쁩니다. 세 가지를 봅니다. ① 빈 자리 칸이 선언된 상태의 표기로 적혀 있는가 ② 못 찾았다고 적은 칸이 무엇을 못 찾았는지 이름을 들고 그 이름이 정의 자리 등재부에 실재하는가 ③ 성립하지 않는다고 적은 칸의 단계 서술이 그 종류의 이름을 부르지 않는가. ③ 은 한 방향으로만 판정합니다 — 없는 것을 있다고 적은 자리만 잡고 그 반대는 잡지 않습니다. 정의 자리 등재부의 읽기·UTF-8·JSON 형식 오류는 FAIL 이며 실제 부재는 SKIP 입니다 |
| `artifact.coverage_stated` | 단계 표의 데이터 행이 0건이거나, 갈래마다 몇 단계가 대응을 얻었는지가 표 아래 본문에 없거나, 적힌 수가 표를 다시 센 값과 다름. 코드 블록의 대응 확보 예시는 본문 선언에서 제외 |
| `parts.present` | 분할 뷰 파일 목록이 선언과 다름 |
| `parts.byte_identical` | 분할 뷰를 이어 붙인 텍스트가 본체와 같지 않음(UTF-8 로 읽은 문자열 비교이므로 CRLF 와 LF 차이는 보지 않음) |
| `parts.index_current` | 분할 뷰 인덱스가 현재 본체를 가리키지 않음 |

**`check_feature_translation_lexicon.py`** — 본문의 한국어 표기가 단어집의 판정을 얻었는지

| 검사 | blocking FAIL 조건 |
|---|---|
| `lexicon.present` | `translation_lexicon.yaml` 부재·판독 실패 — 판정을 적어 두는 자리가 없으면 아래 검사들이 전부 공허해집니다 |
| `body.readable` | `01_feature_plan.md` 부재 — 대조할 본문이 없는 것을 통과로 처리하면 게이트를 돌리지 않은 것과 구분되지 않습니다 |
| `lexicon.every_stem_adjudicated` | 본문에서 기계적으로 뽑은 어간 가운데 단어집·선언 어느 쪽에도 없는 것이 남음. 미등재는 '일반어' 가 아니라 **미판정**이며, 기본 판정을 두면 다음 케이스의 새 조어가 조용히 통과합니다. 어간 추출은 `plan_doc.body_stems` 한 곳에만 있고 단어집을 짓는 쪽과 대조하는 쪽이 같은 함수를 씁니다 |
| `lexicon.no_flagged_term_in_body` | `생산자어휘`·`과번역` 으로 판정된 표기가 본문에 그대로 있음 — 판정만 적고 산출물은 그대로 두는 자리입니다 |
| `lexicon.coined_term_boundary` | 금지 조어가 접두사·어미를 달고 본문에 있음. 대조 경계는 `audience_vocabulary.match_rule` 이 선언한 `eojeol_affix` 이며, 어절 **앞쪽**을 보지 않던 동안 `미결박` 이 60회 실려 여섯 판본을 통과했습니다. 접두사 대조는 `prefix_min_term_length` 이상 길이의 조어에만 겁니다 — 1음절 형태소 앞의 다른 형태소는 굴절이 아니라 다른 한자어입니다(`비축`·`압축`) |
| `lexicon.declared_surface_clean` | 렌더러가 쓰는 독자 표기 선언(`*_surface`·`*_column`)이 금지 조어를 포함함 — 선언값은 본문 대조의 밖이므로, 여기서 새면 조어가 '선언됐다' 는 자격으로 산출물에 실립니다 |
| `lexicon.self_description_current` | 단어집이 스스로에 대해 적어 둔 수(구획 머리의 종수 · `source.terms_recorded` · 계약 산출물 목록)가 지금의 자신과 어긋남 — 손으로 적힌 수는 행을 더할 때마다 조용히 낡고, 낡은 수는 '다 판정했다' 는 착시를 주어 이 단어집이 막으려던 바로 그 통과를 만듭니다 |
| `lexicon.self_description_stem_count` | `source.stems_in_body` 가 선언이 가리킨 판의 본문 어간 수와 어긋남. 이 수는 **어느 판에서 쟀는가**에 매이므로 선언이 다른 판을 가리키면 SKIP 으로 '맞대지 않았다' 고 말합니다 — 통과로 처리하면 그 자리는 영영 검사받지 않습니다 |

**`check_feature_absence_vocabulary.py`** — 빈 자리를 적는 표기가 한 갈래로 서 있는지

| 검사 | blocking FAIL 조건 |
|---|---|
| `absence.declared` | 축 지도에 `absence_vocabulary` 축·물러난 표기 선언이 없음 — 없음을 적는 말이 어디에도 정해져 있지 않으면 아래 검사들이 전부 공허해집니다. 선언이 비어 있으면 SKIP 으로 남기며 통과로 처리하지 않습니다 |
| `artifact.pages` | 케이스에 읽을 문서 본문(`*.md`)이 한 장도 없음 — 대조 불가로 SKIP 이며, 문서 본문 없음을 통과로 처리하지 않습니다 |
| `absence.axis_surface_distinct` | 축 표기가 서로 겹치거나 한 표기가 다른 표기의 앞자락임 — 한 표기가 두 축을 뜻하면 독자는 칸 하나만 보고 뜻을 고를 수 없습니다 |
| `absence.retired_surface_gone` | 물러난 표기가 표의 **칸 전체**로 되살아난 자리가 있음. 산문 안을 지나가는 같은 글자는 대상이 아닙니다 — 칸 하나가 통째로 표기일 때만 독자에게 다른 단서가 없습니다. 빈 자리가 아닌데 없음처럼 읽히는 표기(`absence_vocabulary.exempt`)는 검사하지 않습니다 |
| `absence.retired_surface_not_prescribed` | 물러난 표기를 아직 **쓰라고 적어 둔** 선언 자리가 남아 있음 — 본문에서 걷어 내도 처방이 남으면 다음 회전에 그대로 되살아납니다. 무엇이 물러났는지 적는 자리(`absence_vocabulary` 자신)는 대상 밖입니다 |
| `absence.no_local_minting` | 축 표기를 **제 자리에 리터럴로 다시 적어 둔** 선언 자리가 있음 — 표기를 짓는 자리가 둘이 되면 축을 고친 날 한쪽만 옛 표기로 남고, 그때 산출물은 같은 뜻을 두 표기로 적습니다. 앞 행(물러난 표기)은 이 자리를 잡지 못합니다: **현행** 표기를 베껴 적은 자리는 오늘은 옳고 내일 어긋나기 때문입니다. 표기를 짓는 단어집 자신과 `surface_from` 으로 출처를 밝힌 블록은 검사 대상에서 제외합니다. 축 표기 선언이나 `binding.no_local_minting` 이 비어 있으면 SKIP 이며 통과가 아닙니다 |
| `absence.axis_keyed` | 본문이 실제로 쓴 축 가운데 용어 설명 표(`absence_vocabulary.key_block.columns`)에 정의되지 않은 축이 있음 — 본문에서 사용하는 축의 뜻은 같은 산출물의 용어 설명 표에서 확인할 수 있어야 합니다. 열 이름 선언이 없거나 축 표기를 단 칸이 0건이면 SKIP 이며 통과가 아닙니다 |
| `absence.cited_axis_grounded` | 인용을 요구하는 축(`absence_vocabulary.axis_evidence_rule.licenses[]` 중 `requires_citation` 이 참인 축)이 선 행의 근거 열이 비었거나, 그 자리에 인용 대신 없음 표기가 다시 기재됨. 어휘 조사 0건이 말하는 것은 "우리가 쓴 말로는 못 찾았다" 뿐인데 그것을 "표준이 안 정했다" 로 적으면 독자는 구현 재량이 있다고 읽고 제 값을 넣습니다 — 적극적 사실은 표준이 스스로 말할 때만 성립하므로 그 본문 인용을 함께 요구합니다. 대상이 0건이면 SKIP 이며 통과가 아닙니다 |
| `absence.reader_key_present` | 세 축의 뜻을 구분한 용어 설명 블록(`absence_vocabulary.key_block.heading`)이 어느 문서에도 없음 — 표기를 통일해도 뜻을 적어 두지 않으면 독자는 셋을 여전히 같은 것으로 읽습니다 |

**`check_feature_decidability.py`** — 문장이 구현자가 판정할 수 있는 형태인지

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.plan_doc` | `01_feature_plan.md` 부재 또는 UTF-8 읽기 오류(`OSError`·`UnicodeError`) |
| `artifact.case_inputs` | 회수 기록·본문 캐시 경로가 디렉터리·깨진 링크 등 일반 파일로 읽을 수 없는 형태이거나, 읽기·JSON 파싱·순회 필드의 형식 오류가 있음. 선택 입력의 실제 부재는 각 검사에서 기존 SKIP 조건으로 처리합니다 |
| `actor.tag_present` | 행위 항목에 주체 태그가 없음 |
| `actor.tag_vocabulary` | 주체 태그가 `normative_actors[].surface` 밖 |
| `actor.axis_correspondence` | 태그된 주체가 그 항목이 실린 레이어 소절의 축에 허용되지 않음 — 허용 축은 선언 `normative_actors[].axes` 와 **회수 본문에서 그 주체가 실제로 규범 주어로 쓰인 축**의 합집합이고, 그 합집합 밖이면 FAIL. 선언만 보면 손으로 잇는 목록이 판정 권위가 되어 옳은 태그를 막는다(측정: 유한 축 주체 10종 중 5종이 선언 밖 축에서 규범 주어로 쓰였다) |
| `bounds.table_form` | 제약 표의 열이 `constraint_bounds.table.columns` 와 다름 |
| `bounds.cell_domain` | `최소`·`최대` 칸이 공란·대시이거나 `cell_domain`(수치 / 규정 없음 / 근거 못 찾음) 밖 |
| `bounds.unrecovered_requires_probe` | `근거 못 찾음`으로 적힌 항목에 대해 `retrieval_log.json` 에 그 항목을 찾은 probe 기록이 없음 — 찾지 않고 미회수를 선언 |
| `completion.recovered_axis_block` | `own_body_specs`로 대상 규격의 규범 본문 회수가 확인된 레이어 소절에 선언된 머리글의 완료 판정 표가 없음 (조건부 의무) |
| `completion.entry_form` | 완료 판정 표의 판정 행이 0건이거나, 항목의 관찰 대상이 비었거나, `근거 못 찾음`으로 선언한 관찰 이외의 항목에 chunkId 근거가 없음 |
| `completion.failure_paired` | 성공 판정만 있고 짝인 실패 판정이 없음 |
| `completion.both_readings` | 완료 판정 블록이 두 독해(`절차` / `구현`) 중 한쪽 행을 갖지 않음 — 실행 중 관측과 개발 종료 기준이 구분되지 않음 |
| `completion.cell_vocabulary` | `판정 대상`·`판정` 칸이 `completion_criteria.table` 의 `reading_surface`·`outcome_surface` 밖 |
| `actor.cue_in_evidence_body` | 태그된 주체가 그 항목의 근거 본문에서 주어로 쓰이지 않음. 레이어 spec 이 자기 레이어를 주어로 적은 자리(`The MAC entity shall …`)와 총칭 주어로 적은 자리(`The UE shall …`)를 함께 봅니다 |
| `actor.uncontrasted_subject_absent` (advisory) | 미대조로 센 항목의 근거 본문에 규범 주어가 쓰여 있음 — 이름 자리를 연 꼴(`cue_form` 의 `open_subject`)로 다시 물어 뜨는 자리입니다. 앞 행이 주어를 찾는 자리는 선언된 이름뿐이라, 본문이 주어를 세워 두었어도 그 이름이 어휘 밖이면 '주어가 아예 서지 않은 근거' 와 같은 범주로 분류됩니다. 두 상태는 조치가 다릅니다 — 앞엣것은 근거를 더 회수하거나 결손으로 적는 자리, 뒤엣것은 선언이 그 주체를 담지 못한 자리입니다. 열린 이름 자리는 행위 주체와 기전을 가르지 못하므로 이 행의 검사 범위는 오귀속 판정까지 포함하지 않고 그 단계에 한정되며, 그래서 advisory 입니다. blocking 으로 올릴 조건: 뜬 이름을 담는 주체 표기가 `normative_actors` 에 정의되면 |
| `completion.table_header` | 완료 판정 표 머리글이 선언과 어긋남 — 머리글이 어긋나면 이 표를 읽는 검사들이 통째로 비켜갑니다 |
| `completion.anchored_to_lane_step` | 완료 판정 행에 대상 절차와 단계가 연결되지 않음 |
| `completion.anchor_lane_discriminated` (advisory) | 완료 판정 행의 인용에 연결된 절차를 구별할 근거가 없음 — 앞 검사는 연결한 절차·단계의 존재를 확인합니다. 이 검사는 단계 표의 chunkId를 절차별로 모아, 완료 판정 행이 해당 절차에만 속한 근거를 하나 이상 인용하는지 확인합니다. 현재는 advisory입니다. 여러 절차가 같은 규범 근거를 공유할 수 있지만 `completion_criteria.table`에는 이를 표현하는 항목이 없고, 비교하는 두 표를 같은 작성 주체가 생성하기 때문입니다. 공유 근거를 표현할 형식이 마련되면 blocking 전환을 검토합니다 |
| `completion.rows_distinguishable` | 같은 판정 문구가 되풀이됨. 축을 넘어서만이 아니라 **같은 축 안에서도** 봅니다 — 축 이름만 다르면 통과시키던 판은 한 축이 같은 문구를 반복하는 자리를 놓쳤습니다 |
| `artifact.linked_in_step_evidence` | 제어 아티팩트 표의 칸에 적힌 이름이 **같은 번호 단계 행의 근거 본문**에 나오지 않음, 또는 그 번호가 단계 표에 아예 없음. 대조 키는 release 접미사를 뗀 꼴이고 본문 쪽은 접미사가 붙어 있어도 같은 이름으로 봅니다. 대조 자료(회수 본문 기록)가 없으면 SKIP 입니다 |

**`check_feature_span_provenance.py`** — 원장에 적힌 것과 corpus에 있는 것이 같은지 (라이브 원문 대조)

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.ledger_tables` (advisory) | `layer_axis_map.yaml` 이 선언한 원장 표 종류가 `02_evidence_ledger.md` 에서 실재하지 않음 |
| `ledger.receipt_resolvable` | 원장 인용 행의 근거 기록이 로그의 어느 컬렉션으로도 풀리지 않음 — 어디서 왔는지 되짚을 수 없는 인용 |
| `ledger.chunk_present` | 인용된 chunkId 가 해당 컬렉션 corpus 에 없음 |
| `ledger.span_in_body` | 인용 span 이 그 chunk **본문**에 그대로 없음 — 메타데이터(제목·IE 이름)를 본문 인용인 척 실은 경우 포함 |
| `ledger.destination_earned` | 위치 칸을 결손 표기(`evidence_ledger.destination.absent`)로 적어 두었는데 그 chunk 의 payload 가 목적지를 **실제로 들고 있음** — 독자는 회수 결함을 문서의 성질로 읽고, 원문을 열라는 지시만 받은 채 어디를 열지 모릅니다. 선언한 목적지를 찾는 순서를 전수로 훑어 하나라도 값이 확인되면 FAIL 입니다. 결손 표기 선언이 없으면 SKIP 이고, 그 표기로 적은 행이 0건이면 대조할 것이 없으므로 PASS 사유에 그 수를 적습니다 |
| `ledger.condition_in_tree` | 인용된 chunk 본문이 규범 조건 트리(`N>` 들여쓰기)를 가지는데 원장 **조건** 칸이 그 트리 안 줄을 담지 않음 — 트리 밖 서술 서두만 실렸거나, 담긴 줄의 조상 조건이 잘려 어느 조건 아래 걸린 동작인지 사라졌거나, 본문의 연속한 줄 구간과 일치하지 않음. 트리를 가진 인용이 0건이면 통과가 아니라 SKIP 으로 사유를 적습니다 |
| `span.body_cache_receipted` | 본문 사전의 읽기·JSON 객체·항목 형식 오류, 인용한 chunkId의 보관 본문 누락·빈 본문, 또는 보관 본문·컬렉션과 인용 근거 기록의 불일치. (컬렉션, chunkId) 쌍으로 현재 원문과 대조하며, 앞부분만 보관한 경우와 다른 글을 보관한 경우를 구분합니다. 사전의 실제 부재·빈 사전·대상 인용 0건은 사유 있는 SKIP이며, corpus 조회 실패는 실행 전체의 `corpus.retrieval_complete` FAIL로 구분합니다 |
| `axis.verdict_grounded` | `recovered` 축의 근거 chunk 본문에 Step 0 식별 어휘가 하나도 없거나, 존재하는 Step 0 판정 근거를 읽거나 해석하지 못함. Step 0 실제 부재·식별 어휘 0건은 사유 있는 SKIP |
| `corpus.retrieval_complete` | 판정 도중 corpus 회수 왕복이 하나라도 실패함 — 실패를 "그 자리에 없다" 로 읽으면 그 인용이 판정에서 조용히 빠지고 남은 것만으로 PASS 가 납니다. 이 행이 FAIL 이면 산출물이 아니라 **그 실행**이 판정이 아니며, 같은 실행의 다른 행은 PASS·FAIL 을 판정하지 않고 보류합니다 |
| `corpus.chunk_id_unique` (advisory) | 한 컬렉션 안에서 같은 chunkId 가 여러 점에 걸림 — 되짚기가 갈립니다(적재 쪽 성질이라 케이스 결함으로 세지 않음) |
| `span.body_citations_in_ledger` | 본문이 든 근거인데 원장에 되짚을 행이 없음. 뜨는 인용이 0건인 상태 자체도 위반으로 셉니다 |
| `span.body_citations_recorded` | 본문이 든 chunkId 가 회수 기록 밖에 있음 — 원장이 애초에 싣지 않으면 위 검사에서는 그 자리가 보이지 않습니다 |
| `bounds.numeric_in_cited_evidence` | 규정 값 양끝 칸에 적은 수가 **그 행이 인용한 자리**가 그 이름에 내놓는 값 범위에 없음. 같은 필드 이름이 부모 IE 마다 다른 범위를 가지므로 '그 이름의 범위' 가 아니라 '그 행이 인용한 자리의 범위' 로만 판정합니다 |
| `bounds.not_recovered_absent` | `근거 못 찾음` 을 적은 칸인데 지금 물으면 값이 나옴 |
| `bounds.symbolic_out_of_corpus` | 상수 이름을 적은 칸인데 그 상수의 정의가 지금 물으면 corpus 에 있음 |
| `artifact.name_at_definition_site` | 제어 아티팩트 표의 칸이 적은 이름이 **그 행의 정의 자리**에서 확인되지 않음. 확인하는 자리는 종류마다 선언(`resolution`)이 정합니다 — 절 제목 · 이름 자리(`capability.feature`) · 부모 IE 본문. 자리를 본문 하나로 뭉뚱그리면 노드 간 메시지가 구조적으로 통과하지 못합니다(F1AP 메시지 절 본문은 제 이름을 담지 않습니다) |
| `artifact.kind_from_definition_site` | 이름이 확인된 정의 자리가 그 종류의 선언된 spec · 절 번호 묶음이 아님. 종류는 이름 생김새가 아니라 정의된 자리가 정합니다 — 38.473 은 메시지를 §9.2, IE 를 §9.3 에 둡니다 |

이 게이트는 corpus 를 직접 조회하므로 VDB 가 내려가 있으면 SKIP 이 아니라 FAIL 합니다. 무검증은 통과가 아니라는 규약의 귀결이며, 산출물의 결함이 아닙니다.

이 표는 검사별 계약을 정리합니다. 해당 조건이 발동하는 blocking 검사의 FAIL은 exit 1로 연결됩니다. advisory와 대상 없음 SKIP은 별도 상태이며, 각 반증 시험의 실제 적용 조건·출력은 시험 기록으로 확인합니다. 게이트를 고칠 때는 이 표도 같은 커밋에서 갱신합니다.

어휘 계약을 board 계열과 다르게 세웁니다. board 의 `check_audience_leak_primary` 는 `Qdrant`·`Neo4j`·`chunkId` 를 금지어로 두는데, 구현자용 기획서는 근거 칸에 chunkId 를 실어야 하므로 그 금지어 목록을 그대로 쓸 수 없습니다(출처: `../flywheel/audits/current_state_assessment.md` §7.2). 그렇다고 어휘 검사 자체를 면제하면 **생산 장치의 개념어가 그대로 본문에 실립니다** — 실제로 그렇게 발행됐고 첫 외부 검수에서 "문구와 단어가 실제 개발팀 용어와 맞지 않아 의도 파악이 어렵다" 로 돌아왔습니다.

그래서 면제 대신 **금지 대상을 바꿉니다**. 금지되는 것은 SPECTRA 파이프라인 내부 개념어(`축`·`회수`·`결손`·`조인`·`전제선`·`probe`·`census`·`verdict`)이고, 3GPP 아키텍처 용어(`gNB-CU`·MAC 엔티티·`F1AP`·DCI)는 금지 대상이 **아닙니다**. 목록의 정본은 `layer_axis_map.yaml` `audience_vocabulary` 이며 `glossary.md` 의 `[SPECTRA-coined]` 마킹과 양방향으로 대조합니다 — 새 조어를 만들면서 목록에 넣지 않는 것이 이 계약의 유일한 우회 경로이기 때문입니다. 근거 칸의 chunkId·코드 블록·근거 원장·부록 용어 대조 절은 예외 구역입니다.

**`check_feature_flywheel_store.py`** — 교훈 저장소가 스스로 정합한지 (케이스가 아니라 저장소를 봅니다)

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.store_files` | 선언된 저장소 파일 중 부재·파싱 실패가 있음 |
| `store.id_format` | id 가 이 트랙의 선언된 접두와 다름 |
| `store.id_unique` | 같은 리스트 안 중복, 또는 종류를 가로지르는 id 충돌 |
| `store.fk_integrity` | 참조 필드가 실재하지 않는 항목을 가리킴 |
| `store.number_space_isolation` | id·참조 자리에 답변 트랙 번호가 섞임 — 두 트랙의 번호 공간이 겹치면 한쪽 규칙이 다른 쪽 규칙으로 읽힙니다 |
| `store.taxonomy_registry_parity` | taxonomy 와 registry 중 한쪽에만 있는 규칙이 있음 |
| `store.counters` | 저장소가 적어 둔 계수가 실측과 어긋남 |
| `store.doctrine_enforcement_pair` | `enforced`로 적힌 registry 규칙의 게이트 경로가 없거나, 러너 AST에서 주석·docstring을 제외한 문자열 리터럴의 basename으로 게이트 파일명을 찾지 못함. 정적 등록 확인과 실제 호출·차단 동작 검증을 구분하고, 실행 결과는 해당 회귀 시험으로 남깁니다 |
| `store.cycle_records` | `closed` 사이클인데 기록 디렉토리가 없음 |
| `store.cycle_registered` | 기록 디렉토리는 있는데 `stats.cycles` 에 등재되지 않은 사이클이 있음 — 등재에서 출발해 디렉토리를 찾는 대조는 자기가 출발한 목록 안에서만 참이므로, 등재 밖 회전의 결함은 총계에만 들고 회전별 내역 어디에도 나타나지 않습니다 |
| `store.evidence_paths` | 패턴의 `affected_components` 나 레시피 layer 의 `location` 이 실재하지 않는 자리를 가리킴, 또는 `(삭제됨)` 으로 선언해 두고 그 자리가 살아 있음 — 경로 모양의 인용이 하나도 없는 것도 FAIL 입니다(대상 0건은 통과가 아닙니다). 케이스 트리 하나를 지우면 인용만 남는데 저장소는 내부적으로 정합한 채이고 문서 참조 게이트는 `*.md` 만 훑으므로 yaml 안의 이 자리는 아무도 보지 않습니다. 부재 선언은 양방향으로 판정되므로 표기로 검사를 우회할 수 없습니다 |
| `contract.gate_rows_documented` | 게이트가 내는 blocking 판정 행 중 아래 표들에 이름이 없는 것이 있거나, 표에만 남고 게이트가 더는 내지 않는 이름이 있음 — 이 절의 표를 코드와 같은 커밋에서 갱신하겠다는 약속을 기계가 붙듭니다 |
| `contract.figures_current` | 실측으로 도출되는 게이트 행 계수를 저장소가 적어 둔 자리(`stats.cumulative.gate_rows`)가 실측과 어긋나거나, 도출되는 계수를 적지 않았거나, 게이트가 도출하지 못하는 이름을 적었거나, 선언 자체가 없음 — 회전마다 움직이는 수를 여러 자리에 손으로 옮겨 적으면 한 자리만 고친 부분 수리가 남습니다 |
| `contract.gate_version_current` | 모듈이 선언한 `__version__` 과 그 모듈 docstring `## Changelog` 의 최신 항목이 어긋나거나, 버전을 선언하고 이력 항목이 하나도 없거나, 버전을 선언한 모듈을 하나도 찾지 못함 — 같은 사건을 두 자리에 적어 두고 한쪽만 손대면 도구가 실제보다 낡아 보이거나(이력이 앞섬) 어느 판에서 무엇이 늘었는지 되짚을 수 없게 됩니다(선언이 앞섬). 이력과 선언을 함께 둔 채 코드만 고친 변경은 이 검사가 말하지 못하며, 판정 행이 늘어난 경우에 한해 `contract.gate_rows_documented` 가 잡습니다 |
| `store.nothing_adjudicated` | 판정 행이 0건 — 검사 대상 0건은 통과가 아닙니다 |

**`check_feature_docs_layout.py`** — 문서 트리의 배치가 선언대로인지 (케이스가 아니라 트리 한 벌을 봅니다)

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.docs_root` | 문서 트리 디렉토리 자체가 없음 — 대조 대상이 없는 것을 통과로 처리하면 게이트를 돌리지 않은 것과 구분되지 않습니다 |
| `contract.placement_declared` | 관장 문서가 없거나, 배치 계약 절을 찾지 못하거나, 그 절의 표에서 읽어 낸 선언이 0건 — 선언을 지워 대조를 없애는 것으로 이 검사를 끌 수 없습니다 |
| `layout.root_undeclared` | 트리 루트에 배치 계약이 선언하지 않은 파일·디렉토리가 있음 — 자리를 정하지 않고 루트에 둔 것입니다. 새 종류라면 표를 먼저 고칩니다 |
| `layout.declaration_resolves` | 선언한 항목이 실재하지 않거나, 선언은 디렉토리인데 실제는 파일(또는 그 반대) — 없는 자리를 가리키는 선언은 독자를 빈 곳으로 보냅니다 |
| `layout.links_resolve` | 트리 안의 문서가 트리 안을 가리키는 링크 가운데 열리지 않는 것이 있음 — 자리를 옮기거나 지우는 일은 그 자리를 가리키던 문서와 따로 일어나므로, 가리키던 쪽은 아무 일도 겪지 않은 채 그대로 남습니다. 죽은 링크는 눌러야만 드러나고, 누르지 않은 독자에게 그 문서는 끝까지 근거가 달린 문서로 읽힙니다. 바깥 주소(`http`·`mailto:`)는 이 트리를 고쳐 되돌릴 수 있는 것이 아니므로 보지 않으며, 트리 안을 가리키는 링크가 한 건도 없으면 대조 대상이 사라진 것이므로 FAIL 입니다 |

**`check_feature_byproduct_layout.py`** — 이 트리 밖의 두 디렉토리(로그 · 코드)가 선언대로인지 (문서 트리 게이트의 형제입니다)

| 검사 | blocking FAIL 조건 |
|---|---|
| `contract.byproduct_declared` | 관장 문서가 없거나, 부산물 트리 계약 절이나 그 하위 두 절을 찾지 못하거나, 하위 표에서 읽어 낸 선언이 0건 — 선언을 지워 대조를 없애는 것으로 이 검사를 끌 수 없습니다. 선언을 읽지 못하면 두 트리는 이 실행에서 판정되지 않으므로 아래 검사는 실행되지 않습니다 |
| `artifact.logs_root` | 로그 트리 자리를 디렉토리가 아닌 것이 차지함 — 이름은 있는데 어떤 판본도 들어갈 수 없습니다. 트리가 아예 **없으면** FAIL 이 아니라 SKIP 입니다(로그는 git 추적 밖이고 재생성 가능하므로, 갓 받아 온 저장소에 없는 것이 정상입니다). SKIP 은 통과가 아니라 이 실행에서 로그 계약이 판정되지 않았다는 공시이며, 코드 트리 쪽 검사는 그대로 서므로 게이트가 통째로 공허해지지는 않습니다 |
| `logs.entry_kind` | 로그 트리 최상위에 디렉토리가 아닌 항목이 있음 — 최상위는 케이스 판본의 자리이고, 그 밖의 파일은 어느 판본의 것인지 이름으로 가릴 수 없습니다 |
| `logs.case_id_declared` | 로그 디렉토리 이름이 어느 케이스 회수 기록(README 로그 트리 표의 마지막 칸이 지목하는 `cases/<case_id>/retrieval_log.json`)의 `case_id` 도 아니고 로그 트리 표가 적어 둔 이름꼴에도 들지 않음, 또는 표가 읽을 자리를 적지 않았거나 그 자리에서 회수 기록을 한 건도 찾지 못하거나 `case_id` 를 선언하지 않은 회수 기록이 있음 — 케이스를 지우면 그 로그는 이름만 남는데, 저장소는 내부적으로 정합한 채이므로 아무도 그 자리를 보지 않습니다. 대조 대상이 사라지는 것도 통과가 아닙니다. 방향은 한쪽만 봅니다 — 회수 기록이 선언한 케이스의 로그가 없는 것은 결함이 아닙니다(README 로그 트리 절과 같습니다). 케이스가 아닌 자리(반증 하네스가 심었다 거두는 한 벌)는 표에 이름꼴로 적혀 있어야 통과하며, 그 행을 지우면 그 자리도 FAIL 입니다 |
| `artifact.scripts_root` | 코드 트리 디렉토리 자체가 없음 — 대조 대상이 없는 것을 통과로 처리하면 게이트를 돌리지 않은 것과 구분되지 않습니다 |
| `scripts.entry_declared` | 코드 트리 최상위에 선언된 이름꼴 어디에도 들지 않는 항목이 있음 — 메모 `.md`, 중간 산출 `.json`, 하위 디렉토리가 여기에 배치되는 것을 막습니다. 새 종류라면 표를 먼저 고칩니다 |
| `scripts.gate_registered` | 코드 트리의 게이트 가운데 러너에 이름이 없는 것이 있음, 또는 선언한 등록부가 실재하지 않거나 게이트를 한 건도 찾지 못함 — 러너가 부르지 않는 게이트는 만들어 두기만 한 것이고, 그 게이트가 지키기로 한 자리는 리포트에서 「위반 0」과 똑같이 생긴 채 한 번도 검사되지 않습니다 |
| `scripts.module_reachable` | 게이트도 반증 하네스도 아닌 모듈이 같은 트리의 어느 모듈에도 import 되지 않고 자기 진입점도 갖지 않음 — 한 번 쓰고 만 도구가 남는 자리가 정확히 여기입니다. 반증 하네스는 되부르는 곳이 없는 것이 정상이므로 이 검사의 대상이 아닙니다(`../README.md` §6 의 🔴 경고) |

**`check_feature_judgment_output.py`** — 산출물이 판정을 내놓았는지 (근거를 완벽하게 붙인 전사도 앞 게이트들은 전부 통과합니다)

| 검사 | blocking FAIL 조건 |
|---|---|
| `judgment.declared` | 축 지도가 판정 종류를 하나도 선언하지 않음 — 종류를 코드가 만들지 않으므로, 선언을 비우면 이 게이트는 검사할 것이 없어 통과하는 것이 아니라 판정 근거를 잃어 FAIL 입니다 |
| `judgment.kinds_present` | 선언이 판정을 지라고 적어 둔 자리에 그 판정 제목이 없거나, 제목 아래에 데이터 행이 있는 표도 없음 표기도 없거나, 선언된 판정 종류 가운데 문서 본문 어디에도 나오지 않는 것이 있음. 코드 블록의 예시와 머리글뿐인 표는 판정 내용으로 세지 않습니다. 어느 장도 판정을 선언하지 않았으면 대상 0건이 아니라 FAIL 입니다 — 판정 없는 산출물이 곧 이 게이트가 막는 것입니다 |
| `judgment.rows_adjudicated` | 판정 행의 네 칸(근거 둘 · 도출 규칙 · 판정) 가운데 빈 칸이 있음, 판정어가 선언 밖의 말, 사유 칸이 선언 밖의 갈래, 도출 규칙을 열에도 두지 않고 표 아래 문장으로도 적지 않음, 판정 못 한 행이 있는데 그 건수를 전체 건수와 함께 밝힌 줄이 없음 — 못 한 것을 세지 않으면 판정률은 늘 100% 로 보입니다. 코드 블록을 제외한 판정 데이터 행이 0건인 경우도 FAIL입니다 |
| `judgment.anchor_recorded` | 축 교차가 건진 앵커 가운데 이름 색인에 없는 것이 있거나, 이름 색인 표 자체가 산출물에 없음. 회수 기록의 읽기·JSON 오류, 객체가 아닌 루트, 목록이 아닌 `cross_layer_joins`, 객체가 아닌 교차 항목, 문자열이 아니거나 공백뿐인 앵커도 FAIL입니다 — 회수량과 수록량의 차이가 기록되지 않으면 검색하지 않은 경우와 검색한 근거를 본문에 싣지 않은 경우를 구별할 수 없습니다 |
| `judgment.order_consistency` | 어떤 단계의 선행 조건을 그 단계와 같거나 뒤 번호의 단계가 만족시킴, 또는 판정 칸이 그 계산과 어긋남, 또는 만족 단계 지목이 없는데 판정 못 함 표기가 아님. 순서 판정 표가 없는 것도 FAIL 입니다 |
| `navigation.entry_points` | 목차 표가 없음, 목차가 가리키는 장 집합·순서가 선언과 다름, 목차 행이 가리키는 자리가 문서 본문에 없음, 제목 깊이를 건너뛴 자리가 있음 — 목차 없는 산출물에서 독자는 제 몫을 직접 검색보다 느리게 찾습니다 |
| `owner.self_sufficiency` | 선언에서 다시 계산한 담당별 배정 경로 분포가 산출물이 적어 둔 경로 표와 다름, 경로 표 자체가 없음, 또는 어느 담당의 항목이 실린 레이어의 소절이 그 담당 장 안에 없음. 합성 결과의 읽기·JSON 오류, 객체가 아닌 루트·`axes`·개별 축, 선언된 항목 종류의 값이 객체 목록이 아닌 경우도 FAIL입니다 — 다른 장을 읽어야 제 몫이 끝나면 장을 나눈 뜻이 없어집니다. 배정은 합성기를 부르지 않고 선언에서 다시 계산합니다(세는 자리와 맞대는 자리를 가릅니다) |
| `routing.kind_tag_parity` | 한 축 안에서 어떤 항목 종류의 행은 주체 태그를 달고 다른 종류의 행은 달지 않음. 합성 결과의 읽기·JSON 오류와 `owner.self_sufficiency`에 적힌 구조 오류도 FAIL입니다 — 같은 축의 항목이 종류별로 다른 경로를 타 서로 다른 담당 장에 흩어집니다. fallback·축 소유 경로 자체는 막지 않습니다(선언이 연 경로입니다). 두 종류 이상을 함께 가진 축이 하나도 없으면 대상 0건이 아니라 FAIL 입니다 |

**`check_feature_constant_column.py`** — 표의 열이 행을 가르는지 (판정이 있어도 그 판정이 모든 행에서 같으면 답한 것이 없습니다)

| 검사 | blocking FAIL 조건 |
|---|---|
| `table.declared` | 축 지도에 `table_rendering.constant_column` 선언이 없음 — 접을 규칙이 비면 접을 열이 0건이 되고, 0건은 접을 것이 없음과 구분되지 않습니다. 진입점에서 세우므로 이 행이 FAIL 이면 아래 검사는 실행되지 않습니다 |
| `table.constant_column` | 데이터 행이 둘 이상인 표에 모든 행의 값이 같은 열이 있음 — 행을 가르지 않는 열은 행의 성질이 아니라 표의 성질이므로 표 위에 한 번 적고 뺍니다. 값을 버리는 것이 아니라 되풀이만 없애는 것이고, 접는 일은 표를 짓는 한 자리에서 합니다. 표가 하나도 없으면 SKIP 이며, 판정한 blocking 행이 하나도 없는 케이스는 `case.nothing_adjudicated` 로 FAIL 입니다 |
| `table.constant_verdict` | 상수 열이 선언된 판정 열임 — 모든 행이 같은 판정이면 그 판정은 이 표 안에서 행을 가르지 못합니다. 공통 판정·검사한 건수·실제 도출 규칙을 표 위에 적고 판정 열을 접습니다. 행별 근거와 규칙은 보존하고 공용 파서가 원래 표를 유일하게 복원해야 합니다. 관측된 공통 판정을 모든 입력에서 성립하는 불변식으로 확대하지 않습니다. 판정 열 선언이 0종이면 SKIP 입니다 — 선언을 비워 이 검사를 끌 수는 있어도 통과로 처리되지는 않습니다 |
| `table.fold_note_consistent` | 접었다고 적은 문구가 가리키는 열이 바로 뒤 표의 머리글에 그대로 남아 있음 — 문구와 열이 같은 값을 두 번 말합니다. 접기 문구가 0건이면 SKIP 입니다 |

| 검사 | advisory FAIL 조건 |
|---|---|
| `table.contract_constant_column` | 열 구성이 검사기가 읽는 계약인 표(`evidence_ledger.tables`)에 상수 열이 남아 있음. 렌더러는 값을 표 위에 보존하고 공용 파서가 각 행을 유일하게 복원할 때 접습니다. 복원이 모호하면 열을 유지하며 이 advisory 가 남습니다 |

**`check_feature_ui_view.py`** — 웹 뷰의 내용·탐색·검색이 현재 케이스 문서와 일치하는지

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.delivery_resolved` | 케이스의 회수 기록이 없거나 JSON 객체로 읽히지 않거나 `case_id` 가 비어 있지 않은 문자열이 아님. 케이스 이름은 `retrieval_log.json` 의 선언에서 읽으며, 계보표나 판본 디렉토리 목록으로 짐작하지 않습니다. 해소에 실패하면 뒤의 케이스별 뷰 검사는 실행되지 않습니다 |
| `artifact.ui_present` | `ui/` 경로가 파일·깨진 링크이거나, 뷰 한 벌(`index.html` · `view.css` · `view.js` · `data.js`)이 온전하지 않거나, 선언의 JSON·중첩 배열 형식 또는 `view.js` 읽기에 오류가 있음. `ui/` 경로의 실제 부재는 SKIP이며, 해당 실행에서 뷰를 대조한 범위를 구분합니다 |
| `view.not_stale` | 뷰가 적은 답의 해시가 **지금** 문서 본문의 해시와 다르거나, 뷰가 스스로 적은 케이스 이름이 뷰가 있는 폴더 이름과 다름 — 문서 본문이 앞서가고 뷰가 남으면 옛 내용이 현재 케이스의 라벨을 답니다. 오래된 뷰는 고장 난 화면이 아니라 "그런 내용" 처럼 보입니다 |
| `view.fields_backed` | 화면(`view.js`)이 자료에서 읽는 이름 가운데 자료의 최상위 선언에 없는 것이 있음 — 그 화면은 빈 채로 그려지고, 빈 화면은 "그런 내용이 없다" 와 구분되지 않습니다. 화면이 자기가 대입하는 이름은 읽기에서 뺍니다. 읽는 이름을 한 건도 찾지 못하면 읽기 꼴이 바뀐 것이므로 조용히 비지 않고 FAIL 입니다 |
| `view.payloads_complete` | 조각의 읽기·JSON·중첩 자료형에 오류가 있거나, 뷰가 가리킨 장(차례 장 ∪ 항목 장 ∪ 판정 장)의 조각이 실리지 않았거나, 차례에도 항목·판정에도 없는 장 조각이 남았거나, 화면이 이름을 적어 부르는 가로지르는 조각이 실리지 않았거나, 실렸는데 아무도 부르지 않거나, 조각의 이름이 장·가로지르는 표 어느 자리에도 속하지 않음 — 이름으로 불러들이는 조각은 이름이 어긋나면 실려 있어도 영영 닿지 않아 부재와 같은 모양이 됩니다. 장의 조각은 곁의 차례가 부르고 가로지르는 조각은 화면이 제 이름을 적어 부르므로 대조 상대가 서로 다르며, 한데 섞어 "어딘가에서 불리면 된다" 로 보면 장의 이름이 표의 이름을 차지한 뷰도 통과합니다. 가리킨 장이 0건이거나 화면이 조각을 부르는 자리를 한 곳도 찾지 못하면 대조 대상이 없으므로 FAIL 입니다 |
| `view.part_shape_matches_kind` | 장의 조각이 제 자리의 꼴(`items` · `judgments` · `blocks`)을 갖추지 못했거나, 가로지르는 조각이 빈 채로 실렸거나 장의 형식을 포함함 — 조각이 있는지만 보는 검사는 한 이름을 두 생산자가 나눠 쓰다 나중 쓴 쪽만 남은 자리를 "조각 있음" 으로 통과시킵니다. 그 장은 화면에서 빈 자리가 되지만 파일은 실재하므로 부재 검사에는 걸리지 않습니다. 조각이 0건이면 대조 대상이 사라지는 것으로 검사를 끌 수 없으므로 FAIL 입니다 |
| `view.outline_matches_page` | 분할 본문을 읽지 못하거나, 웹 뷰의 장 번호·제목·절 순서가 현행 문서와 다르거나, 절의 HTML 앵커가 원문과 다름. 웹 뷰는 원문의 번호와 연결 위치를 사용해야 독자가 두 문서를 대조할 수 있습니다. 대조할 장이 0건이면 FAIL입니다 |
| `view.counts_agree` | 선언·실측 값이 0 이상의 정수(`bool` 제외)가 아니거나 `agree`가 `true`가 아니거나, 담당·장 집계 행이 중복되거나, 문서 본문이 선언한 항목 수 · 뷰가 실측이라고 적은 수 · 조각이 실제로 싣고 온 수 셋 중 하나가 다름, 또는 수 대조 표에 서지 않은 담당의 항목이 실림 — 셋 중 둘만 맞대면 남은 하나는 아무도 보지 않습니다. 대조 행이 0건이면 FAIL 입니다 |
| `view.owner_resolved` | 이름 색인의 담당이 비었거나, 뷰가 실어 온 담당 목록 밖 표기임 — 담당 해소가 조용히 기본값으로 흡수되면 모르는 표기가 정상 값처럼 기록됩니다. 담당 목록이나 이름 색인 조각 자체가 없으면 되물을 사전이 없으므로 FAIL, 이름이 0건이면 SKIP 입니다 |
| `view.links_resolve` | 뷰가 적은 원문 자리나 그 아래 장 조각이 실재하지 않음, 또는 검색 결과가 실리지 않은 항목을 가리킴 — 자리 이름을 규칙으로 다시 조립하는 코드는 분할 규칙이 바뀐 회전에 링크만 옛 자리를 가리킨 채 조용히 깨집니다. 검색 행이 있는데 갈 곳을 한 건도 해석하지 못하면 경로 꼴이 바뀐 것이므로 FAIL 입니다 |
| `view.search_reads_body` | 장의 본문을 검색하는 코드가 없거나 장마다 호출되지 않음, 분할 본문이 비어 있음, 또는 제목에 검색 결과로 연결할 HTML 앵커가 없음. 항목·이름·단계 색인만 검색하면 일반 문장과 표의 내용은 검색되지 않습니다. 검색 대상 장이나 제목이 0건이면 FAIL입니다 |
| `view.index_hands_over_query` | 케이스 색인 페이지가 없거나 읽기 오류가 있음, 검색어 입력란이나 케이스 링크가 없음, 또는 입력한 검색어를 케이스의 웹 뷰에 전달하지 않음. 색인 페이지에는 케이스 이름과 집계만 있으므로 본문 검색은 각 케이스의 웹 뷰에서 수행합니다. 이 검사는 전체 케이스에 대해 한 번 판정합니다 |
| `view.reader_words` | 선언된 화면 파일의 문장을 읽지 못하거나, 화면이 독자에게 내보이는 문장에 생산자 어휘(`audience_vocabulary.coined_terms`)가 실림 — 독자 어휘 계약은 케이스의 마크다운 세 벌만 독자용 산출물로 인정했고, 같은 케이스를 읽는 화면은 그 밖에 있었습니다. 화면의 문장을 적는 자리는 렌더러 코드 안이라 적는 사람 눈앞에 선 것이 독자가 아니라 생성기의 부품입니다. 금하는 목록은 여기서 다시 적지 않고 문서 게이트와 같은 한 자리에서 읽으므로, 낱말이 늘어나면 두 산출물이 함께 움직입니다. 읽는 표면은 `audience_vocabulary.screen_surfaces` 가 기계가 읽는 목록으로 정하고, 주석과 한글 없는 문자열은 그 선언이 면제합니다. 표면이 있는데 독자 문장을 한 줄도 추리지 못하면 대조 대상이 사라진 것이므로 FAIL 입니다. 이 행은 케이스마다가 아니라 전체 케이스에 대해 한 번 판정합니다 |

**전 게이트 공통 — 진입점 판정**

이 행들은 모든 게이트가 진입점에서 공통으로 세웁니다. 이름이 같으면 뜻도 같으므로 기본형을
여기 한 번만 적고, 어떤 게이트가 그보다 좁은 조건을 함께 보는 경우(그 게이트가 요구하는
선언이 따로 있는 경우)에만 그 게이트의 표에서 조건을 다시 적습니다.

| 검사 | blocking FAIL 조건 |
|---|---|
| `artifact.case_dir` | 지목한 케이스 디렉토리가 없음 — 없는 경로를 조용히 통과시키면 게이트를 돌리지 않은 것과 구분되지 않습니다 |
| `artifact.plan_doc` · `artifact.ledger` · `artifact.scope_doc` · `artifact.retrieval_log` | 그 게이트의 주 입력 파일이 부재하거나 판독되지 않음. span 게이트의 `artifact.ledger`에는 회수 기록의 읽기·JSON 객체·회수 채널 형식 오류도 포함되며, `artifact.plan_doc`은 본문 읽기·UTF-8 오류를 포함합니다 |
| `case.nothing_adjudicated` | 그 케이스에서 판정 행이 0건 — 렌더러가 표기를 바꾸면 파싱이 0행이 되는데, 0행을 통과로 처리하면 게이트가 조용해집니다 |
| `artifact.name_resolves` | 케이스가 회수 기록에 `case_id` 를 선언하지 않았거나, 그 이름으로 되물으면 다른 자리가 나옴 — 케이스를 `cases/<case_id>/` 라는 **경로 규약**으로 짚는 코드는 판본을 폴더로 묶는 순간 짝을 잃는데, 그 실패가 예외가 아니라 0건으로 나므로 "그런 케이스가 없다" 와 구분되지 않습니다. 회수 기록이 없어 선언 자리 자체가 없거나, 케이스 트리 밖 디렉토리를 직접 지목한 실행이라 되물을 트리가 없으면 통과가 아니라 SKIP 입니다 |

## 5. 개선 경로 — doctrine 과 enforcement 는 항상 짝

산출물에서 결함이 나오면 **규칙 설명(doctrine)과 해당 규칙을 확인하는 검사(enforcement)를 함께** 고칩니다. 설명만 바꾸면 같은 결함이 다음 케이스에서도 발생할 수 있습니다.

- **doctrine 개정 대상**: 이 문서 · [`glossary.md`](glossary.md) · [`layer_axis_map.yaml`](layer_axis_map.yaml) · 해당 Step 문서
- **enforcement 추가 대상**: 위 §4 표의 게이트 중 하나에 검사 추가, 또는 신규 `check_*` 함수

<a id="51-flywheel-에-태우는-절차"></a>
### 5.1 Flywheel 적용 절차

개선 절차는 기능 기획의 [`../flywheel/process/improvement_loop.md`](../flywheel/process/improvement_loop.md)에 정의된 8단계를 따릅니다. 질의응답은 질문 1건에 대한 답변을, 기능 기획은 feature 키워드 1건에 대한 여러 레이어의 기획 자료를 만듭니다. 산출물과 검사 대상이 달라 개선 절차도 별도로 관리합니다. 그 이유는 [`../flywheel/README.md`](../flywheel/README.md)에 설명되어 있습니다. 단계 목록은 해당 문서를 기준으로 확인합니다.

이 문서에서 정하는 개선 작업의 범위는 다음과 같습니다.

- **부류·패턴·레시피·규칙의 등재처는 이 트랙의 store** [`../flywheel/lessons/`](../flywheel/lessons/) 입니다. 🔴 답변 트랙의 번호(`R`·`P-`·`FR-`·`AP-`)를 빌려오지 않고 `FP-` 접두로 새로 등록하며, 같은 이름의 결함이 양쪽에서 관측돼도 `cross_track_reference` 로만 잇습니다. 빌려온 번호는 한쪽이 그 규칙을 은퇴시킬 때 다른 쪽이 가리키는 대상을 잃습니다.
- **doctrine 을 어디서 고치고 enforcement 를 어디에 붙이는가**는 §5 머리의 두 줄이 정본입니다. 회전의 doctrine 개정·게이트 구현 단계가 실제로 손대는 자리가 그 둘입니다.
- **재생성은 §6** 이 정본입니다. 케이스를 손으로 고치지 않습니다.
- **개별 산출물의 품질 심사는 이 회전이 하지 않습니다** — [`step_5_synthesis.md`](step_5_synthesis.md) 의 검증이 봅니다. 회전은 같은 결함이 다시 나오지 않게 하는 일만 합니다.

### 5.2 fix 의 완료 조건

fix 가 일반화됐다는 것은 별도 세션의 blind 실행이 같은 결함을 재현하지 않는다는 뜻입니다. 결함을 낸 케이스에서만 통과하는 fix 는 완료가 아닙니다. 규칙 ID 는 이 트랙 레지스트리 [`../flywheel/lessons/rule_registry.yaml`](../flywheel/lessons/rule_registry.yaml) 의 다음 `FP-R` 번호를 씁니다. 착수 시점에는 답변 파이프라인 레지스트리에 트리·산출물 종류를 구분하는 필드가 없다는 것이 열린 문제였으나(`../flywheel/audits/current_state_assessment.md` §7.4), 그 갈래는 **이 트랙 전용 레지스트리를 따로 두는 쪽으로 닫혔습니다** — 답변 트랙 레지스트리의 스키마는 확장하지 않습니다([`../flywheel/process/improvement_loop.md`](../flywheel/process/improvement_loop.md) 의 「답변 트랙 flywheel 과의 관계」).

## 6. 피드백 수용 규칙 — 손으로 고치지 않습니다

검증이 완료된 기획서를 직접 수정하면 저장된 해시와 실행 기록이 현재 본문을 설명하지 못합니다. 수정할 내용은 입력과 생성 절차에 반영하고, 본문과 근거 기록을 함께 다시 생성합니다.

- **비평은 수정 지시가 아니라 새 입력입니다.** 지적을 받으면 그 지적을 probe·축·질의에 반영해 케이스를 **재생성**합니다.
- **케이스 폴더에는 현재 결과물 한 세트만** 둡니다. 재생성 전의 개인 케이스·중간 기록은 [백업 안내](../../../common/process/internal_backup_guide.md#1-무엇을-함께-보관하는가)에 따라 소스 판본·설정·원문·DB와 같은 시점의 로컬 백업으로 보존합니다. 이전 판은 실행 중인 케이스 밖에서 보관하며, 개인 산출물은 배포 Git의 코드 이력과 구분합니다([`../README.md` §4](../README.md#4-산출물-계약)).
- **검출 지문**: 생성 시 `01_feature_plan.md` 본문의 sha256 을 `provenance.answer_sha256` 에 기록합니다. audit 이 이를 재계산해 **불일치하면 blocking FAIL**이며, 재생성 시 실제 파일 해시와 재생성 기록을 함께 갱신합니다. `provenance.regenerated` 플래그만으로 불일치를 면제하지 않습니다. `00_feature_scope.md` 와 `02_evidence_ledger.md` 도 본체와 함께 재생성하며 손보수 금지가 동일하게 적용됩니다(검출 지문은 본체 기준입니다).
- 이 규칙의 전문과 board 계열 적용 사례는 [`../../../../scripts/capability/answer/answer_pipeline/system_prompt.md`](../../../../scripts/capability/answer/answer_pipeline/system_prompt.md) 에 있습니다.

<a id="7-미확정--사용자-결정이-필요한-항목"></a>

## 7. 미확정 — 추가 설계·검증이 필요한 항목

기술적 설계 판단은 AGENTS.md §3.1을 따릅니다. 아래 항목은 추가 근거와 실행 검증이 필요한 상태입니다.

- `board_write_retrieval_log.py` 의 `_ruleset_fingerprint()` 가 답변 파이프라인 3파일 해시로 고정돼 있어(`../flywheel/audits/current_state_assessment.md` §7.1), 이 트랙이 자체 doctrine·게이트를 갖는 순간 지문 정의를 어떻게 조정할지
- 축 지도의 커버리지 판정이 LTM 외 feature 에서도 같은 모양인지 (단일 사례만 검증됨 — `../flywheel/audits/current_state_assessment.md` §8)

## 8. 관련 SoT

- [`../../../../scripts/capability/feature-planning/README.md`](../../../../scripts/capability/feature-planning/README.md) — 실행 모듈·공통 헬퍼·반증 도구 색인
- `../cases/LTM_probe/README.md` (개발 원본의 역사·참고 자료, 배포 제외: `docs/capability/feature-planning/cases/LTM_probe/README.md`) — 현재 케이스의 결과물과 재생성 경로
- [`../../../tsg/build/standards/spec_chapter_map.yaml`](../../../tsg/build/standards/spec_chapter_map.yaml) — spec ↔ WG ↔ role 매핑. 축 → 컬렉션 해석의 정본
- [`../../../../scripts/capability/answer/answer_pipeline/spec_registry.py`](../../../../scripts/capability/answer/answer_pipeline/spec_registry.py) — 위 YAML 로더 API
- [`../../../../ontology/config/feature_catalog.yaml`](../../../../ontology/config/feature_catalog.yaml) — feature 키워드 시드. 검증 대상이지 근거가 아닙니다
- [`../../answer/standards/query_standards.md`](../../answer/standards/query_standards.md) — Cypher 정렬·주석 표준
- [`../../../common/standards/record_keeping_standard.md`](../../../common/standards/record_keeping_standard.md) — 중간 산출물 위치·수명
