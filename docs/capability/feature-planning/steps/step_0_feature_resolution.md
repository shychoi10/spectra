# Step 0 — 기능 키워드의 WI 코드와 Release 범위 확인

> 프로세스 전체 그림과 산출물 계약은 [`process.md`](process.md) 에 있습니다. 용어 정의는 [`glossary.md`](glossary.md), 기계 계약은 [`layer_axis_map.yaml`](layer_axis_map.yaml) 을 따릅니다.

## 목적

기능 키워드 1건에 대응하는 **Work Item 코드 집합과 Release 범위를 확정**하는 단계입니다. 코드와 키워드의 대응은 `wi_binding`에 기록합니다. 활동량 축(Step 3)과 임팩트 축은 WI를 기준으로 집계하므로 이 대응이 먼저 확인되어야 합니다.

온톨로지의 `Feature` 클래스는 경유하지 않습니다. 개발 당시 측정에서는 5 WG 전부 22개 고정 노드이고 `Tdoc`·`CR`·`WorkItem`·`Spec` 으로 가는 엣지가 0행이라 키워드 확장성이 없기 때문입니다(`../flywheel/audits/current_state_assessment.md` §4.1). 확장성은 WI 축(5 WG 합집합 distinct 2,054개, 같은 문서 §3.2)에만 있습니다.

대응하는 WI를 확인하지 못하면 `bound:false`로 기록하고 아래 실패·결손 처리 절차를 따릅니다. 이름이 비슷하다는 이유로 다른 WI를 배정하지 않습니다.

## 입력

| 입력 | 소재 | 성격 |
|---|---|---|
| feature 키워드 1건 | 사용자 | 원문 그대로 `feature_keyword` 에 보존 |
| feature 시드 | [`../../../../ontology/config/feature_catalog.yaml`](../../../../ontology/config/feature_catalog.yaml) | `related_wids` · 동의어 · ASN.1 IE 표면형. **검증 대상이지 근거가 아닙니다** |
| WI 매칭 규약 | [`layer_axis_map.yaml`](layer_axis_map.yaml) `wi_matching` | 진입 관계 · 코드 매칭식 · 접미사 ↔ 축 매핑 |
| 그래프 | Neo4j RAN1~5 (7687~7691) | WorkItem·Tdoc 실증. TSG_RAN(7692)은 라벨 부재로 대상 아님 |

## 절차

1. **카탈로그 시드 조회** — 키워드에 해당하는 블록의 `related_wids` 를 **후보 목록으로만** 적재하고 `catalog_seed.file` · `catalog_seed.wids` 에 기록합니다. `catalog_seed.validated` 초기값은 `false` 입니다. 이 카탈로그는 `validation_status: uncurated` 로 선언된 수작업으로 선별한 시드입니다(`../flywheel/audits/current_state_assessment.md` §4.1).
2. **어휘 구성** — feature 키워드와 시드의 동의어·식별자를 `probe_vocabulary`로 모읍니다. WI 코드 후보의 순위는 다음 제목 검색에서 얻습니다.
3. **제목 기반 후보 발견** — 약어·서술형 검색어마다 Tdoc 제목의 각 단어를 어절 경계로 AND 매칭합니다. 제목이 일치한 기고문의 `RELATED_TO` WI를 찾고, WG·Tdoc 식별자 중복을 제거한 base 코드별 건수로 순위를 매깁니다. 카탈로그에 없는 기능도 이 경로로 후보를 찾습니다.
4. **후보별 실증** — 후보마다 5 WG 각각에서 진입 관계 `(:Tdoc)-[:RELATED_TO]->(:WorkItem)` 로 Tdoc 건수를 셉니다. CR 은 `Tdoc:CR` 멀티라벨이므로 같은 관계를 타고 라벨 조건만 추가해 셉니다. 이 관계가 **WorkItem 으로 들어가는 유일한 경로**이며 `Spec`·`Section`·`Feature`·`Release` 에서 WorkItem 으로 가는 직접 관계는 5 WG 전부 0행입니다(`../flywheel/audits/current_state_assessment.md` §3.2).
5. **대소문자·접미사 정규화** — 코드 매칭은 `toLower(w.workItemCode) STARTS WITH toLower($code)` 를 씁니다. 같은 WI의 대소문자 변종을 함께 조회하고, 회수한 코드 표면형을 보존합니다. base 코드를 구할 때 제거하는 접미사는 `wi_matching.suffix_axes` 선언을 사용합니다. 새 접미사는 실제 코드와 축을 확인해 선언에 반영합니다.
6. **접미사 ↔ 축 해석** — `-Core` 는 기능 본체(RAN1/2/3), `-Perf` 는 `rrm` 축(RAN4), `-UEConTest` 는 `conformance` 축(RAN5)입니다. RAN5 는 접미사가 단일이므로 base 코드 매칭이 곧 접미사 매칭입니다.
7. **release 범위 확정** — 제목 어휘 매칭 건수의 유일 최댓값으로 1차 base 코드를 정합니다. 후보가 없거나 최댓값이 동점이면 `bound:false`로 남깁니다. 앵커 식별자의 `-rNN` 표면형으로 확인한 release별로 같은 규칙을 적용해 후속 WI를 연결하고 `release_bindings`에 기록합니다. `wi_binding.release`와 `binding_rule.release_distribution`은 1차 base의 분포이며, WG별 전체 건수는 연결된 base 코드 집합을 합쳐 중복 제거한 값입니다. 각 release의 연결과 분포를 스코프에 함께 남깁니다.
8. **시드 검증 종결** — 1의 시드 WID 각각이 4에서 실증되면 `catalog_seed.validated:true` 로 올립니다. 하나라도 미실증이면 `false` 를 유지하고 `note` 에 미실증 WID 를 나열합니다.
9. **스코프 문서 작성** — `00_feature_scope.md` 에 feature 정의, 연결 근거(WG별 실증 건수 표), release 범위, corpus 안/밖 경계 선언을 적습니다.

## 산출 필드

`retrieval_log.json` 의 `wi_binding` 전체를 이 Step 이 채웁니다.

| 필드 | 내용 |
|---|---|
| `wi_binding.bound` | 제목 어휘 매칭 건수의 유일 최댓값 후보에 연결되면 `true`; 후보 없음·최댓값 동점이면 `false` |
| `wi_binding.base_code` | 접미사를 떼고 순위 1위로 남은 base 코드. Step 3 의 `STARTS WITH` 매칭이 이 값을 받습니다. 이 필드는 Step 0 로그에만 남고 최종 로그에는 실리지 않습니다(같은 값이 `activity.base_code` 로 다시 나타납니다) |
| `wi_binding.codes` | 연결을 확인한 WI 코드 전체(변종 표기 포함, 실측된 표면형 그대로) |
| `wi_binding.release` | 지배적 release 코드(`Rel-18` 형식) |
| `wi_binding.evidence[]` | `{wg, tdoc_count, cr_count}` — WG 별 실증 건수. 이 Step 이 세는 것은 Step 0 로그에 남고, **최종 로그의 같은 자리는 Step 3 재계수로 덮입니다**([`step_5_synthesis.md`](step_5_synthesis.md)). 두 값의 대조는 `activity.crosscheck` 이 WG 단위로 합니다 |
| `wi_binding.binding_rule` | `{rule, title_match_total, runner_up, tdocs, crs, release_distribution, ranked, title_evidence}` — 실제로 쓴 매칭식과 그 매칭이 만든 순위. 연결 결과가 2위 후보를 얼마나 앞섰는지가 여기서만 보입니다 |
| `wi_binding.catalog_seed` | `{file, wids, validated, resolved, note}` — 시드 출처와 검증 상태. `resolved` 는 시드 WID → 해석된 코드 목록의 사전이며, 빈 목록이 곧 미검증의 내용입니다 |

`feature_keyword`와 `case_id`도 이 Step에서 확정합니다. 케이스 디렉토리는 `--case-dir`로 지정하거나 해당 `case_id`를 선언한 유일한 `retrieval_log.json`으로 찾습니다. 첫 실행에서는 `--case-dir`로 생성 위치를 지정합니다.

## 실패·결손 처리 규칙

- **WI 대응 확정 실패** — 제목 어휘 매칭 후보가 없거나 최다 건수가 동점이면 `bound:false` 로 기록하고 `00_feature_scope.md` 에 그 사실을 명시합니다. 공시 문구는 여기에 옮겨 적지 않습니다 — `layer_axis_map.yaml` `wi_matching.disclosure.unbound` 선언이 그 문장의 유일한 자리이고, 렌더러와 게이트가 같은 자리를 읽습니다. 이 경우 Step 3 은 통째로 SKIP 하고 그 사유를 남깁니다. Step 1·2·4·5 는 어휘 기반으로 계속 진행합니다.
- **임의 부착 금지** — 이름이 비슷한 상위·인접 WI 에 붙여 연결을 만들어 내지 않습니다. 연결은 실측 건수로만 확정합니다.
- **시드 무검증 단정 금지** — `catalog_seed.validated:false` 인 상태에서 시드 WID 를 확정 사실처럼 서술하면 안 됩니다. "시드에 이 WID 가 있으나 실증하지 못했다" 가 정확한 서술입니다.
- **일부 WG에서만 확인한 연결** — 일부 WG 에서만 실증되면 그대로 기록합니다. 실증되지 않은 WG 는 `tdoc_count:0` 으로 남기고 삭제하지 않습니다. 이 0은 현재 corpus·선택 WI·매칭식에서 그 WG의 연결 기고문을 회수하지 못했다는 뜻입니다. 표준 적용성은 규범 근거와 함께 판단합니다.
- **TSG_RAN** — 이 인스턴스에 WI 질의를 시도하지 않습니다. 라벨 부재를 "이 feature 는 상위 승인이 없다" 로 해석하는 것은 오독입니다.

## 검증 방법

1. **게이트** — `check_feature_wi_binding.py` 를 돌립니다. FAIL 판정 목록은 [`process.md`](process.md) §4.1 에 있습니다.
2. **정확 매치 흔적 검사** — 실행 로그에 WI 코드 정확 매치(`w.workItemCode = ...`) 질의가 남았는지 확인합니다. 남아 있으면 대소문자 변종 누락 가능성이 있으므로 `STARTS WITH toLower()` 로 재실행합니다.
3. **총계 대조** — WG 별 `tdoc_count` 합계가 Step 3 에서 다시 셀 때 같은 값이 나오는지 대조합니다. 어긋나면 두 Step 이 서로 다른 코드 집합을 쓰고 있다는 뜻입니다.
4. **시드 왕복 확인** — `catalog_seed.wids`의 각 WID에 대응하는 `resolved[WID]` 코드 목록을 확인합니다. 빈 목록인 WID는 미실증 사유를 `note`와 대조합니다. WID는 기고문 식별자이고 `codes`는 WI 코드 목록이므로 두 목록의 문자열을 직접 비교하지 않습니다.

## 다음 Step

[`step_1_layer_sweep.md`](step_1_layer_sweep.md) — 연결을 확인한 WI 와 키워드로 축 지도의 전 축을 스윕합니다.
