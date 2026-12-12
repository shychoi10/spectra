# Step 1 — layer sweep (축별 회수와 결손 근거화)

> 프로세스 전체 그림과 산출물 계약은 [`process.md`](process.md) 에 있습니다. 용어 정의는 [`glossary.md`](glossary.md), 기계 계약은 [`layer_axis_map.yaml`](layer_axis_map.yaml) 을 따릅니다.

## 목적

Step 0의 WI 대응 결과와 feature 키워드를 입력으로 **레이어 축 전량을 스윕**해서, 축마다 "회수됐다 / 없다 / 범위 밖이다 / 아직 모른다" 중 하나를 근거와 함께 확정하는 단계입니다.

이 Step 의 산출은 두 성격을 동시에 갖습니다. 하나는 뒤 Step 이 소비할 **원재료**(회수된 chunk 의 본문과 chunkId)이고, 다른 하나는 그 자체로 결론인 **커버리지 지도**입니다. 어느 레이어의 근거를 현재 수집 범위와 검색 조건에서 확인했는지는 기획서의 범위를 정하는 정보이므로, 결손도 1급 산출입니다. 레이어 적용성은 회수된 규범 본문과 Step 2의 호출·연결 근거로 별도 판단하며 검색 미검출과 등치하지 않습니다.

다만 결손을 1급 산출로 인정하는 순간 **거짓 결손이 가장 비싼 결함**이 됩니다. 회수 실패를 부재(`absent`)로 판정하면 기획서는 "이 레이어는 무관합니다" 라는 틀린 결론을 근거가 있는 것처럼 싣게 됩니다. 이 Step 의 절차 대부분은 회수 실패가 부재 판정으로 기록되는 것을 구조적으로 막기 위해 존재합니다.

축 목록 자체는 이 문서가 갖지 않습니다. 정본은 [`layer_axis_map.yaml`](layer_axis_map.yaml) 의 `axes`입니다. 축의 추가·삭제·spec 변경은 그 YAML 에서만 일어나고, 이 문서와 파이프라인은 목록을 복제하지 않고 읽습니다. 문서에 목록을 베껴 두면 두 곳이 어긋나는 순간 어느 쪽이 정본인지 알 수 없게 되기 때문입니다.

이 Step 이 답하는 질문은 셋입니다.

- 이 feature 의 규범 내용이 **어느 spec 의 어느 절에** 있는가(chunkId 단위)
- 어느 축에서 **검색 조건에 일치하는 근거를 찾지 못했는가**, 그리고 검색 범위와 소진 조건이 기록됐는가
- 아직 **모르는** 축은 어디이고 무엇을 더 하면 확정되는가

반대로 이 Step 이 답하지 않는 질문도 분명히 해 둡니다. 축과 축이 어떻게 이어지는지는 [`step_2_cross_layer_join.md`](step_2_cross_layer_join.md), 누가 얼마나 밀고 있으며 CR 임팩트가 어디에 얼마나 걸리는지는 [`step_3_wi_activity.md`](step_3_wi_activity.md) 소관입니다. 여기서 회수 결과를 해석해 설계 결론을 미리 적으면, 근거와 해석이 같은 파일에 섞여 뒤 Step 의 검증이 자기 참조가 됩니다.

## 입력

| 입력 | 소재 | 성격 |
|---|---|---|
| `feature_keyword` · 동의어 | Step 0 산출 · WG별 `ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json` | 프로브 어휘 갈래 ① ② 의 재료 |
| `wi_binding` | `retrieval_log.json` | 축 라우팅 힌트(WG 접미사 ↔ 축) · release 범위 |
| 축 universe | [`layer_axis_map.yaml`](layer_axis_map.yaml) `axes` | 스윕 대상 전량. feature 와 무관하게 고정 |
| 컬렉션 해석기 | `spec_registry.collection_for_spec(spec, kind)` | `(spec, kind)` → 컬렉션 이름. 리터럴 하드코딩 금지 |
| 컬렉션 계약 | 같은 YAML `collection_contracts` | 본문 키 · 필터 키 · chunkId 형태 · 샤드 규칙 |
| 프로브 어휘 규약 | 같은 YAML `retrieval.probe_vocabulary` | 3갈래 정의와 소진 규칙 |
| 팬아웃 규칙 | 같은 YAML `retrieval.fanout_rules` | 거짓 부재를 만드는 함정 목록 |
| census 규약 | 같은 YAML `census` | 부재 주장의 유일한 형식 |
| 의미검색 모듈 | `scripts/capability/answer/answer_pipeline/board_semantic_probe.py` | score-bearing hit 의 출처 |
| 어휘 enum | `layer_sweep._probe_lexical` · `_probe_census` | IE 이름 prefix enum과 census scroll. 현재 스윕의 실제 호출 경로이며 벡터 검색과 구분합니다 |

`spec_registry` 를 경유하라는 요구는 편의가 아니라 계약입니다. YAML `axes[].specs` 는 "이 축이 어느 spec 을 대상으로 삼는가" 의 선언이고, 그 spec 이 어느 WG 파티션의 어느 컬렉션으로 내려가는지는 `spec_chapter_map.yaml` + `spec_registry` 가 정본입니다. 컬렉션 이름을 코드나 문서에 직접 적으면 WG 재편·샤드 추가 때 조용히 어긋납니다.

실행 전제는 Qdrant 단일 인스턴스이며 WG 는 인스턴스가 아니라 컬렉션 접두사로 갈립니다. 즉 이 Step 은 인스턴스를 옮겨 다니지 않고 컬렉션 이름만 바꿔 가며 돕니다. 반대로 Step 3 의 Neo4j 는 WG 마다 인스턴스가 따로이므로 접속 자체가 갈립니다. 두 저장소의 분할 방식이 다르다는 점을 섞으면, Qdrant 쪽에서 "WG 인스턴스를 못 찾았다" 같은 존재하지 않는 원인을 찾게 됩니다.

임베딩 모델은 컬렉션 적재 시점의 모델과 동일해야 합니다. 질의 임베딩만 다른 모델로 만들면 유사도가 무의미해지며, 그 결과는 예외가 아니라 낮은 score 와 엉뚱한 hit 으로 나타나 부재로 오독되기 쉽습니다. 질의 임베딩은 `embedding_registry.local_encoder_for()` 로 컬렉션의 인코더를 고르고 `embed_local()` 로 로컬에서 만듭니다(AGENTS.md §1.2).

`wi_binding` 은 이 Step 의 필수 입력이 아니라 라우팅 힌트입니다. Step 0 이 `bound:false` 로 닫혔더라도 이 Step 은 어휘 기반으로 그대로 진행합니다. 현재 `run()`은 WI 대응 여부와 관계없이 축 지도에 선언된 순서로 스윕하며, WI 접미사에 따른 우선순위 재배치는 수행하지 않습니다.

## 절차

절차는 준비 · 1회전 · 2회전 · 확정의 네 묶음입니다. 회전을 둘로 나누는 이유는 프로브 어휘 갈래 ③ 이 다른 축의 회수 결과에 의존하기 때문이며, 이 의존성이 순서를 강제합니다.

### 준비

1. **축 universe 적재** — YAML `axes` 를 전량 읽어 `axes[]` 의 뼈대를 먼저 만듭니다. 이 feature 와 무관해 보이는 축도 원소로 만들어 둡니다. 축을 목록에서 빼는 방식으로 검색 결과를 생략하지 않으며, 각 축의 근거 상태를 verdict로 기록합니다. 현재 러너는 축별 레코드를 메모리에 모은 뒤 `run()`이 끝나면 Step 1 파일과 본문 캐시를 저장합니다. 스윕 중단 시 중간 레코드가 파일에 남는다고 보장하지 않습니다. 중단된 실행은 저장된 산출물과 실행 상태를 확인해 재실행 범위를 정합니다.

2. **컬렉션 해석** — 각 축의 `(spec, collection_kind)` 조합을 `spec_registry.collection_for_spec()` 에 넘겨 실제 컬렉션 이름을 얻습니다. 한 축이 복수 spec · 복수 kind 를 가지면 그 곱집합 전부가 스윕 대상입니다. `ue_capability` 축처럼 `sections` · `capabilities` · `ie_descriptions` 세 kind 를 동시에 가진 축은 **한쪽만 조회하면 miss 가 납니다**(YAML 축 주석의 실측 근거). `rrc` 축의 `asn1_chunks`, `ng_ran_interfaces` 축의 `asn1_chunks` 도 같은 이유로 `sections` 와 함께 돕니다.

3. **샤드 편성** — 해석된 컬렉션에 `*_p12` 짝이 있는지 확인합니다. 샤드는 전 WG 에 있는 것이 아니라 `ran3_ts_sections_p12` · `ran5_ts_sections_p12` 둘뿐입니다. 있으면 본 컬렉션과 샤드를 각각 조회 대상으로 등록합니다(합치는 것은 조회 뒤입니다).

4. **corpus 소속 확인** — YAML 의 `corpus_membership` 선언을 확인합니다. 현재 `layer_sweep.sweep_axis`는 조회 대상별 census를 수행하고, spec 모집단이 0이면 live 컬렉션과 `corpus_membership.membership` 근거 기록으로 소속을 확인합니다. `not_loaded` 선언만으로 스윕을 건너뛰는 구현은 아닙니다. 적재되지 않은 계열의 0건은 `out_of_corpus`로 기록합니다. 판단이 필요하면 corpus 근거와 분리된 `web_reinforcement[]` 로만 보강하며, 그 보강은 이 Step 이 아니라 근거 원장 작성 단계에서 기록합니다.

5. **프로브 어휘 편성(1회전분)** — 갈래 ① `acronym`(feature 약어 그대로)과 갈래 ② `expanded_or_descriptive`(풀네임·서술형 표준 표현)를 만듭니다. 갈래 ② 는 동의어 사전을 통합해 확장하되, 확장된 표면형이 표준 문헌에서 실제로 쓰이는 표현인지 먼저 확인합니다. 사내 통칭이나 번역어를 표준 표현인 척 프로브에 넣으면 회수 실패의 원인이 어휘인지 부재인지 구분할 수 없게 됩니다. 갈래 ③ `anchor_identifier` 는 1회전에서 Step 0 이 넘긴 시드 앵커만으로 돌고, 다른 축에서 회수한 앵커는 2회전에서 더합니다(`layer_sweep.sweep_axis`).

### 1회전 — 갈래 ① ② (③ 은 시드 앵커만)

6. **어휘 조회와 의미검색 실행** — 축마다 census로 대표어와 일치 어휘를 고른 뒤, 적용 가능한 IE prefix enum·census scroll·의미검색 순으로 조회합니다. `probes[]` 원소에 `kind:"semantic"` · `query` · `collection` · `top` 을 그대로 기록합니다. 어휘 enum은 의미검색과 별도의 lexical 근거입니다. enum 은 scroll 기반이라 score 가 없고, **score-bearing hit 없이 lexical-only 로 "회수" 를 주장하는 것은 게이트 FAIL** 입니다.

7. **팬아웃·필터 규율 적용** — 1회전과 2회전 모두에 아래를 강제합니다. 전부 거짓 부재를 만든 실측 함정입니다.
   - **release 변종** — 같은 절이 release 별 변종 chunk 로 여러 벌 존재해 top-k 를 잠식합니다. 실측상 3벌까지 확인됐으므로 chunkId 기준 dedup 후 유효 top 을 확보하며, YAML 은 실측 근거로 `top≥16` 을 권고합니다.
   - **`isLatest=true` 단독 필터 금지** — 수식·조건문이 특정 release 변종 chunk 에만 존재한 실측이 있습니다(38.133 지연 수식). 변종 전량을 회수한 뒤 chunkId 합집합으로 dedup 합니다.
   - **`*_p12` 샤드** — 본 컬렉션과의 관계가 WG 마다 갈립니다. 한쪽은 완전 부분집합이고 다른 쪽은 일부만 겹칩니다. 통째로 넣어도 빼도 틀리므로 **각각 조회 후 chunkId 합집합** 만 안전합니다.
   - **`specNumber` 필터 범위** — ts · cr · tr 계열에만 유효합니다. `tdoc_chunks` 에는 그 키가 없어 필터를 걸면 **조용히 0건** 이 됩니다. 값 형식도 순수 번호(`38.331`)이며 `TS ` 접두사를 붙이면 0건입니다. TR 계열은 키 이름 자체가 `trNumber` 로 다릅니다.
   - **본문 키 분기** — 산문은 점마다 `text` · `content` 중 실제 문자열 필드에서 읽습니다. `ran5_ts_sections`에는 최신층의 `text`와 과거 release 층의 `content`가 함께 있으므로 첫 점의 키를 컬렉션 전체에 고정하지 않습니다. 어휘 검색은 각 키 안에서 토큰 AND, 키끼리 OR로 묶어 같은 점을 한 번만 셉니다. `asn1`·`capability` 객체는 구조 어휘 대조에 직렬화하되, verbatim은 함께 적재된 산문 `text`에서만 뜹니다. 같은 점의 두 산문 필드가 서로 다르면 임의 선택하지 않고 중단합니다.
   - **프레이즈 매칭** — MatchText 에 다중 단어 프레이즈를 넣으면 인덱스 부재로 조용히 0건이 됩니다. 단일 토큰 AND 로 분해합니다.

   이 여섯 함정의 공통점은 **오류가 예외가 아니라 0건으로 나타난다**는 것입니다. 조용한 0건은 부재와 구분되지 않으므로, 0건을 만난 즉시 함정 목록을 한 번 훑고 나서 다음 판단으로 넘어갑니다.

8. **hit 처분 기록** — 회수된 hit 은 예외 없이 `disposition` 을 답니다. 채택은 `used`, 배제는 `dropped` + `reason` 입니다. **사유 없는 드롭은 blocking 위반** 입니다. rank-1 로 올라온 hit 을 아무 기록 없이 버리면 결정 근거를 놓치고도 게이트는 PASS 를 반환하기 때문입니다. 드롭 사유는 "관련 없음" 같은 동어반복이 아니라 판별 가능한 문장이어야 합니다. 실제로 쓸 수 있는 사유의 예는 이런 형태입니다.
   - 동일 절의 release 변종 중복(대표 chunkId 지목)
   - 목차·범위 절이라 규범 내용이 없음(절 번호로 확인)
   - 다른 feature 의 동명 IE(정의 절이 다름을 확인)
   - 어휘는 일치하나 대상 spec 이 이 축의 spec 집합 밖

9. **앵커 추출** — 1회전에서 `used` 로 남은 hit 의 본문에서 앵커 식별자를 추출합니다. 식별자 종류는 YAML `anchor_identifier_kinds`의 5종입니다. 현재 `layer_sweep.harvest_anchors`는 그중 절 번호 인용을 제외하며, feature 식별 어휘와 같은 verbatim span에 있고 공백을 포함하거나 IE 형태를 갖춘 새 앵커만 추출합니다. 추출한 표기는 **본문에 있던 그대로** 보관합니다(대소문자·하이픈·`-rNN` 접미사 포함). 정규화한 표기는 프로브 확장용으로만 쓰고, 뒤 Step 의 verbatim 대조에는 원형을 씁니다.

### 2회전 — 갈래 ③

10. **앵커 프로브 재스윕** — 추출한 앵커를 앵커 갈래에 더해, 1회전에서 `recovered` 나 `out_of_corpus` 로 닫히지 않은 축을 다시 돕니다(`layer_sweep.run`). 이미 근거를 찾은 축과 범위 밖 축은 verdict가 바뀌지 않으므로 다시 검색하지 않습니다. 2회전이 존재하는 이유는 실측 오판 때문입니다. 규범 본문이 feature 약어를 한 번도 쓰지 않고 IE 이름·필드명으로만 기술하는 경우가 있어, 약어 단독 프로브로 축을 "결손" 으로 판정했다가 앵커를 사용한 검색에서 즉시 근거를 찾은 사례가 있습니다. `phy_channels` 축이 그 사례이며, 앵커 `EarlyUL-SyncConfig` 로 프로브하자 38.212 §7.3.1.2.1을 찾았습니다(chunk `38.212-Rel-18-7.3.1.2.1-001`, top1 score 0.6063, 해당 spec census 2/461).

11. **교차 축 앵커 우선순위** — 앵커는 그것이 나온 축이 아니라 **다른 축**에 던질 때 값이 큽니다. RRC 축에서 얻은 IE 이름은 capability · RRM · conformance · PHY 축으로, MAC CE 이름은 PHY · RRC 축으로, 절 번호 인용은 인용 대상 축으로 보냅니다. 같은 축 안에서만 앵커를 사용하면 2회전이 1회전의 반복에 그칩니다. 지금 코드(`layer_sweep.harvest_anchors`)는 축을 가리지 않고 추출한 앵커 전부를 2회전 대상 축 모두에 던지므로, 이 우선순위는 따로 집행되지 않습니다.

12. **회전 종료 조건** — 회전은 두 번으로 끝납니다. `layer_sweep.run` 은 1회전 뒤 앵커를 한 번 추출해 2회전을 한 번 돌고, 2회전에서 찾은 chunk가 또 다른 앵커를 드러내도 3회전은 돌지 않습니다. 산출물에는 추출한 앵커 목록(`harvested_anchors`)과 2회전을 돈 축(`round2_axes`)이 남습니다.

### 확정

13. **census 수행** — census 는 프로브보다 먼저, 그 회전에 도는 축마다 대상 컬렉션 × 활성 갈래의 모든 어휘에 대해 돕니다(`layer_sweep.sweep_axis`). 프로브는 census 가 고른 어휘(갈래 대표어 1개와 일치가 1건 이상인 어휘)로만 돌고, 전체 조각이 0인 spec 은 프로브를 건너뜁니다. 대상 컬렉션을 full scroll 해 `matched/total` 을 셉니다. `total` 은 반드시 **그 spec 의 전체 chunk 수**여야 합니다. 컬렉션 전체를 분모로 쓰면 다른 spec 의 chunk 가 분모를 부풀려 결손이 실제보다 희석돼 보입니다. 정규식 기반 카운트는 표기 변형을 놓칠 수 있으므로 하한값임을 명시합니다. census 는 갈래별로 따로 세는 편이 유용합니다. 갈래 ① 만 0인지, 세 갈래 전부 0인지가 verdict 를 가르기 때문입니다.

14. **verdict 확정** — 아래 결정표대로만 적습니다. 결정표 밖의 값은 스키마 위반입니다.

    | 조건 | verdict | 이 행을 강제하는 게이트 행 |
    |---|---|---|
    | `disposition:"used"` 인 hit 이 하나 이상 있고 그중 score 를 가진 것이 있음 ∧ 그 score 를 만든 probe 가 `kind:"semantic"` 인 것이 하나 이상 | `recovered` | `axis.evidence_form` · `axis.semantic_evidence` |
    | 3갈래 전부 소진 ∧ 대상 spec 전수 census `matched/total` 부착 ∧ census 행 전량이 `identity` 표시 보유 ∧ `identity:true` 행이 하나 이상이고 그 `total` 이 전부 0은 아님 ∧ **`identity:true` 행의 `matched` 가 전량 0** | `absent` | `axis.vocabulary_exhaustion` · `axis.evidence_form` |
    | semantic used hit이 없고, 조회 대상이 없거나 소속 근거 기록에서 미적재 spec이 확인되거나 census 모집단이 전부 0 | `out_of_corpus` | 생산자 `_verdict` · `axis.evidence_form`(형식 검사이며 소속 정당성은 corpus_boundary 게이트) |
    | 위 어디에도 해당하지 않음(특히 갈래 미소진) ∧ probe 가 하나 이상 | `inconclusive` | `axis.evidence_form` |

    `absent` 행이 세는 `matched` 는 **식별 어휘(`identity:true`) 행의 것만**입니다. 이웃 어휘(`identity:false` — `handover` · `source cell` · `ID IE` 같은 것)의 `matched` 가 아무리 커도 부재를 뒤집지 않습니다. census 방법이 단일토큰 AND 이라 `cell switch` 가 `cell` AND `switch` 로 세어지고, 그렇게 부풀린 계수를 분자로 쓰면 이웃 어휘 공기만으로 축이 회수된 것처럼 읽히기 때문입니다(FP-R17 · FP-R19). 축 기록의 `verdict_reason` 도 그 한정을 문면에 담습니다.

    표의 오른쪽 열은 장식이 아닙니다. 이 표의 문면이 게이트가 실제로 세는 술어보다 약하면, 같은 로그를 받은 사람·에이전트가 표대로 도출했을 때 기록과 다른 verdict 로 갑니다. 실측 사례가 있습니다 — 이 표가 `absent` 조건을 그냥 "matched 0" 이라고만 적고 있던 동안, 로그만 받고 blind 로 재유도한 별도 에이전트가 `core_network` · `idle_mobility` · `measurements` 세 축을 `inconclusive` 로 도출했습니다. 이웃 어휘 `matched` 합(9,244 · 469 · 428)이 0이 아니었기 때문이며, 게이트는 같은 축들을 식별 어휘 기준으로 `absent` 로 통과시키고 있었습니다. 표를 고쳐 술어를 일치시키는 것이 이 어긋남의 유일한 수리입니다(FP-R23).

15. **미소진 갈래 명시** — `inconclusive` 로 남는 축은 **어느 갈래를 소진하지 못했는지** 를 축 기록에 적습니다. "모른다" 만 적으면 다음 케이스가 이어받을 수 없고, 무엇을 더 하면 확정되는지가 함께 있어야 합니다. 갈래 ③ 미소진은 흔한 정상 상태입니다. 그 feature 의 다른 축이 앵커를 하나도 내놓지 못하면 갈래 ③ 은 원리적으로 돌 수 없고, 그 사실 자체가 기록될 값입니다.

16. **TS 결손과 CR 존재의 병행 확인** — TS 본문 census 가 0인 축이라도 같은 spec 을 대상으로 한 CR 이 WI 아래 실재할 수 있습니다. `multi_rat_dc` 축이 그 실측 사례로, TS 본문 census 는 0이면서 같은 spec 을 고치는 CR 이 WI 아래 존재합니다. TS 본문 결손만 보고 "이 spec 은 무관" 으로 닫지 말고, 범-축 회수(`cr_chunks`)와 Step 3 의 CR 임팩트를 병행해 확인한 뒤 결과를 축 기록의 note 에 남깁니다.

17. **축 기록 완성** — 축마다 `axis_id` · `specs` · `verdict` · `probes[]` · `census[]` 를 채워 `axes[]` 를 닫습니다. 어느 축도 비워 두지 않습니다.

### TS 절의 구조적 lexical 회수

정식 Step 1 실행은 기존 프로브 뒤에 `section_ancestry_enum`을 추가로 시도합니다.
Step 0의 feature 전체명, 또는 원문에 실제로 적힌 약어·전체명 정의쌍이 P3 부모 절의
제목과 정확히 일치하면 그 부모의 실제 직접 자식을 조회합니다. 기존 일반 프로브에서
실제 `used`가 된 본문에 feature 식별 어휘가 있고, 같은 원문 P3 조상 제목에서도 그
식별 어휘가 확인되면 해당 회수 절의 직접 부모 아래 형제 절 전체도 조회합니다.
이 경로는 원래 회수의 collection·chunkId·본문 SHA와 조상 경로를 근거 기록에 남깁니다.
이전 판본의 회수점은 현재 원문의 anchor 집합에서 제외한 이유를 별도로 보존합니다.
비슷한 제목이나 절 번호 접두사만으로 소속을 정하지 않습니다.

공식 다운로드 목록과 실제 ZIP member, 또는 정식 입력 pin으로 한 판본의 표지와 본문
DOCX 전체를 결속합니다. ZIP의 크기·SHA를 보유한 입력 pin이 없으면 목록 유무와
관계없이 공식 archive ZIP 전체를 다시 읽어 로컬 ZIP의 크기·SHA와 일치한 결과를
출처 확인 기록으로 사용합니다. 목록의 HTML 바이트만으로 ZIP의 신원을 대신하지 않습니다.
원 P3/P7 파서의 읽기 함수로 같은 원문의 판본·계층·본문을 다시 대조합니다. 현재 KG의
양방향 부모 관계·동일 Spec 판본과 Qdrant의 정확한 11개 payload 필드·분할 청크 전량이
일치해야 `score:null`인 lexical 근거 기록을 만듭니다. 원문 또는 판본이 불명확하면 원인만
기록합니다. 이 근거 기록은 구조적 귀속을 증명하며, 기술적 주장과 조건의 해석은 실제
본문으로 별도 확인합니다. 기존 의미검색·census·dropped 처분과 verdict 술어를 보존하며,
새 근거 기록을 반영해 원 `_verdict`를 다시 적용합니다. lexical 근거만 있으면 원 기준대로
`inconclusive`이며, 의미검색의 `recovered`로 승격하지 않습니다.
이 기록은 기존 Step 1 프로브 채널을 사용하며 별도 합성 채널을 추가하지 않습니다.
같은 컬렉션의 과거 판본은 별도로 보존하고, 이 조회는 현재 원문 P7이 지정한 자식 절의
전체 chunkId 집합에 결속합니다. 그 집합의 누락·동일 ID 복수 점·11필드 불일치는 실패입니다.

기존 체크포인트에 근거를 추가하려면 [사용자 안내 2절](../../../common/process/internal_user_manual.md#2-설치-환경과-구축-범위-확인)에서 설정한 절대 Python 경로 `PY`를 사용합니다. 현재 케이스의 DB 설정이 들어 있는 실행용 코드 폴더의 루트에서 실행하고, `my-feature-case`는 기존 케이스 ID로 바꿉니다.

```bash
"$PY" -B scripts/capability/feature-planning/layer_sweep.py \
  --case-id "my-feature-case" --structural-only
```

기존 체크포인트에 근거 기록과 본문을 추가합니다. 성공 기록을 재사용하며 Step 0~4 전체 실행과 모델 호출을 생략합니다. 캐시와 체크포인트를 파일별로 원자적으로 저장합니다. 캐시를 먼저 저장하므로 두 저장 사이에 중단돼도 같은 명령으로 다시 시도할 수 있습니다.

필요한 spec만 보충하려면 `--structural-spec "38.331"`처럼 대상 번호를 지정하고, 여러 spec은 이 옵션을 반복합니다. 이는 추가 조회의
범위이며, 기존 전 축 census·프로브·처분을 보존합니다. 각 새 근거 기록은 실제 spec과 원문
판본·전체 자식 집합을 계속 기록합니다.

### 현행 원장 인용의 전체 본문 캐시 보강

스터디·정의 위치·값 범위의 조회 기록에 메타데이터나 본문 일부만 남아 있다면 현재 원장 인용에 필요한 전체 본문을 조회합니다. `CASE_DIR`에 현재 케이스 폴더를 지정하고, 두 SHA-256 변수에는 각각 검토한 `logs/capability/feature-planning/my-feature-case/step1_bodies.json`과 케이스 폴더의 `retrieval_log.json` 해시를 지정합니다. 앞에서 설정한 `PY`와 기존 케이스 ID를 사용합니다.

```bash
"$PY" -B scripts/capability/feature-planning/layer_sweep.py \
  --case-id "my-feature-case" --cache-receipted-bodies \
  --case-dir "$CASE_DIR" \
  --expected-bodies-sha256 "$REVIEWED_BODY_CACHE_SHA256" \
  --expected-log-sha256 "$REVIEWED_RETRIEVAL_LOG_SHA256"
```

Qdrant에서 정확한 `(collection, chunkId)`로 읽고 누락된 본문을 로컬 캐시에 추가합니다. 현재 작업 중인 원장에 사용합니다.

기존 캐시 항목과 조회 기록·점수·판정은 보존합니다. 본문이 비었거나 서로 다른 본문이 조회되면 중단합니다. 조회 도중 입력 또는 실행 코드가 바뀌어도 저장하지 않습니다. 새 항목의 `cache_fill`에는 이번 조회 시각, 조회 경로, 입력과 수신 본문의 SHA-256이 기록됩니다. 이 기록으로 현재 확보한 본문을 확인할 수 있습니다. 보강 뒤에는 Step 6에서 산출물을 다시 만들고 근거와 연결한 뒤 검증합니다.

### 축 성격별 주의점

축은 전부 같은 절차를 타지만, 컬렉션 계약과 서술 관행이 달라 0건의 의미가 축마다 다릅니다. YAML 주석에 실측으로 남아 있는 것들을 스윕 순서에 맞춰 다시 정리합니다.

- **`rrc`** — 산문 절(`sections`)과 ASN.1(`asn1_chunks`)을 반드시 함께 돕니다. IE 정본은 `asn1_chunks` 이며 chunkId 형태가 `{spec}-asn1-{IE이름}-{seq}` 라 IE 이름이 식별자에 그대로 드러납니다. 이 축은 앵커 공급원 역할을 겸하므로 1회전에서 가장 먼저 도는 편이 2회전 재료를 넓힙니다.

- **`ue_capability`** — `sections` · `capabilities` · `ie_descriptions` 세 kind 팬아웃이 필수입니다. `capability` 구조 객체와 산문 `text`가 함께 적재됩니다. 구조 객체는 어휘 대조에 쓰고, 인용은 산문에서 뜹니다. capability 표면형은 config IE 표면형과 어휘가 갈리는 경우가 있어, config 쪽 어휘만으로 프로브하면 miss 가 납니다.

- **`phy_channels` · `phy_procedures`** — 규범 본문이 feature 약어를 쓰지 않고 format·필드·조건 IE 이름으로만 기술하는 경우가 있는 축입니다. 갈래 ③ 소진 없이 이 축에 `absent` 를 적는 것은 사실상 금지에 가깝습니다.

- **`ng_ran_interfaces`** — F1AP·XnAP 두 spec 을 함께 보며 `asn1_chunks` 를 겸합니다. 메시지·IE 이름이 앵커 5종 중 `signalling_message_or_procedure` 의 공급원입니다.

- **`conformance`** — 시험 절이 상위 spec 절을 "Conformance requirements:" 로 명시 인용하는 관행이 있어 `clause_citation` 앵커가 가장 잘 나오는 축입니다. 반대로 시험 적용성 spec 처럼 축 spec 집합에 포함되지 않은 문서는 CR 범-축에서만 등장하므로, 축 결과와 CR 결과를 같은 표에 섞지 않습니다.

- **`l2_rlc_pdcp`** — 전용 절이 없어도 상위 절차가 일반 절차를 호출하면 설계 사실이 존재하는 축입니다. 축 verdict 가 `absent` 여도 그 호출은 Step 2 의 조인으로 남아야 하며, **축 결손과 레이어 무관을 등치하지 않습니다**.

- **`multi_rat_dc`** — TS 본문 축과 CR 파티션이 갈릴 수 있는 축입니다. 절차 16의 병행 확인이 이 축에서 가장 자주 발동합니다.

- **`security`** — 축 지도가 33-시리즈를 `corpus_membership: not_loaded`로 선언한 축입니다. 현재 자료의 소속은 위 절차 4로 확인하며, 새로 적재한 경우 선언도 함께 갱신합니다. 기획서의 보안 영향을 외부 근거로 보강하면 corpus 근거와 출처를 분리 표기합니다.

### 기록 예

한 축의 기록이 최소한 어떤 모양이어야 하는지의 예시입니다(값은 형식 예시이며 특정 케이스의 결과가 아닙니다).

```json
{"axis_id":"phy_channels","specs":["38.211","38.212"],"verdict":"recovered",
 "lanes_exhausted":{"acronym":true,"expanded_or_descriptive":true,"anchor_identifier":true},
 "probes":[
   {"kind":"semantic","lexical_class":"abbreviation","lane":"acronym","round":1,
    "query":"<갈래① 약어>","collection":"ran1_ts_sections","top":16,"hits":[]},
   {"kind":"semantic","lexical_class":"anchor_identifier","lane":"anchor_identifier","round":2,
    "query":"<갈래③ 앵커 IE 이름>","collection":"ran1_ts_sections","top":16,
    "hits":[{"chunkId":"38.212-Rel-18-7.3.1.2.1-001","score":0.6063,"sectionNumber":"7.3.1.2.1",
             "disposition":"used","reason":""}]}],
 "census":[{"collection":"ran1_ts_sections","spec":"38.212","matched":2,"total":461}]}
```

갈래 ① 프로브가 0건이어도 그 probe 원소를 지우지 않는 것이 중요합니다. 그 0건이 "약어로는 안 걸린다" 는 사실의 유일한 기록이고, 뒤에 같은 축을 다시 볼 사람이 같은 함정을 반복하지 않게 하는 정보입니다.

## 산출 필드

이 Step 은 `retrieval_log.json` 의 `axes[]` 전체를 채웁니다.

| 필드 | 내용 |
|---|---|
| `axes[].axis_id` | YAML `axes[].id` 와 동일 토큰. 자유 명명 금지 |
| `axes[].specs` | 그 축이 실제로 조회한 spec 목록 |
| `axes[].standard_concept` | 축 지도가 그 축에 붙여 둔 표준 개념 이름. 축 id 와 달리 사람이 읽는 자리이며 본문 챕터 제목의 근거입니다 |
| `axes[].verdict` | `recovered` · `absent` · `out_of_corpus` · `inconclusive` 중 하나 |
| `axes[].verdict_reason` | 그 verdict 를 만든 조건. `inconclusive` 면 미소진 갈래가 여기 적힘 |
| `axes[].lanes_exhausted` | 갈래 id → 소진 여부. 게이트가 3갈래 소진을 되짚는 자리 |
| `axes[].probes[].kind` | `semantic` · `lexical`. `recovered` 주장에는 `semantic` 이 최소 하나 필요 |
| `axes[].probes[].lexical_class` | `abbreviation` · `descriptive` · `anchor_identifier`. 갈래를 질의 모양에서 역추론하지 않도록 생성 시점에 못박습니다. 표기 정본은 축 지도 `retrieval.probe_vocabulary.lanes[].lexical_class` |
| `axes[].probes[].lane` · `round` · `method` | 어느 갈래·몇 회전·어느 회수 수단이었는지 |
| `axes[].probes[].query` | 실제로 던진 어휘 그대로 |
| `axes[].probes[].collection` | `spec_registry` 가 해석한 컬렉션 이름(샤드 포함) |
| `axes[].probes[].spec` | 그 프로브가 겨눈 spec 번호. 한 축이 여러 spec 을 도는 경우 프로브를 spec 별로 가르는 자리 |
| `axes[].probes[].top` | 요청한 top-k. dedup 후 유효 top 이 줄었다면 그 사실도 기록 |
| `axes[].probes[].hits[].chunkId` | 회수 단위의 식별자. 뒤 Step 의 조인 키 |
| `axes[].probes[].hits[].score` | 의미검색 hit 의 유사도. lexical enum hit 은 값이 없음 |
| `axes[].probes[].hits[].spec` | 그 hit 이 나온 spec 번호. 프로브 단위 `spec` 과 어긋나면 컬렉션 해석이 틀린 것 |
| `axes[].probes[].hits[].sectionNumber` | 순수 dotted 절 번호 |
| `axes[].probes[].hits[].disposition` | `used` · `dropped`. 전 hit 필수 |
| `axes[].probes[].hits[].reason` | `dropped` 일 때 필수. 판별 가능한 사유 |
| `axes[].census[]` | `{collection, spec, matched, total, term, tokens, identity, lane, round, method, text_field, text_fields, latest_filter_applied}`. `absent` 축에 필수. `matched`·`total` 이 판정의 근거이고 나머지는 그 수를 **어떤 어휘·어느 갈래·어느 필드**로 셌는지를 되짚는 자리입니다. `text_fields`가 실제 조회 필드 전량이며 `text_field`는 기존 소비자의 대표값입니다 |

최종 로그의 `axes[]` 원소에는 위 표에 없는 자리가 셋 더 있습니다. `identity_term_count`·`serialized`·`probes[].omitted` 는 Step 6 직렬화가 절삭을 회계하려고 덧붙이는 것이라 이 Step 의 중간 로그에는 없습니다([`step_5_synthesis.md`](step_5_synthesis.md)). 반대로 이 Step 의 중간 로그에만 있고 최종 로그로 올라가지 않는 진단 자리도 있습니다 — `probes[].raw_hits`·`deduped`·`enumerated`·`scrolled`·`requested_limit`·`collection_kind`·`probe_method` 와 `hits[].sectionTitle`, 축 단위의 `targets`·`membership`·`identity_terms`·`collection_kinds` 가 그것입니다. 최종 로그에서 이 값들을 찾지 못하는 것은 결손이 아니라 투영 결과이며, 원본 대조는 `truncation.sources` 의 바이트·sha256 으로 합니다.

`web_reinforcement[]` 는 이 Step 에서 채우지 않습니다. `out_of_corpus` 축의 보강은 corpus 근거와 섞이면 안 되므로 출처 열이 분리된 원장에서 따로 기록합니다.

`study.trs[]` 도 이 Step 의 산출이 아닙니다. TR 계열은 축이 아니라 범-축 회수(`study_phase`)이며 별도 경로로 다룹니다.

### 뒤 Step 이 소비하는 방식

- **Step 2** 는 `disposition:"used"` 인 hit 의 **본문**을 읽어 앵커를 찾고 verbatim span 을 뜹니다. 따라서 `used` 로 남긴 hit 은 chunkId 만이 아니라 본문을 다시 가져올 수 있어야 합니다(컬렉션 이름이 기록에 남아 있어야 하는 이유입니다).
- **Step 3** 은 이 Step 의 결과를 직접 쓰지는 않지만, 축별 verdict 와 CR 임팩트 분포가 어긋나면 둘 중 하나가 틀린 것이므로 교차 검토 대상이 됩니다. 특히 TS 본문 결손 축에 CR 이 다수 걸려 있으면 절차 16의 병행 확인이 제대로 됐는지 되짚습니다.
- **기획서 본문** 은 축 챕터를 verdict 순이 아니라 레이어 순으로 배열하되, `absent` · `out_of_corpus` · `inconclusive` 축도 챕터를 갖습니다. 결손 축을 챕터 없이 지나가면 결손 은폐로 잡힙니다.

## 실패·경계 조건

- **`inconclusive` 를 `absent` 로 단정** — 이 Step 에서 가장 비싼 결함입니다. 갈래 미소진 상태의 0건은 부재의 근거가 아니며, 기획서 본문에 "이 레이어는 영향 없음" 으로 옮겨지면 되돌릴 수 없습니다. 소진 여부가 애매하면 `inconclusive` 를 적습니다.

- **무기록 hit 드롭** — `disposition` 누락, 또는 `dropped` 인데 `reason` 이 빈 경우입니다. 게이트가 잡지만 게이트 이전에 이 Step 의 계약 위반입니다.

- **lexical-only 회수 주장** — scroll enum 으로 chunk 를 찾아 놓고 `recovered` 로 적는 경우입니다. enum 은 어휘 존재만 증명하고 의미적 관련성은 증명하지 않습니다. `probes[]` 에 `kind:"semantic"` 이 하나도 없는 `recovered` 는 FAIL 입니다.

- **임의 임계값** — "score 가 얼마 이상이면 채택" 같은 상수를 근거 없이 도입하지 않습니다. 채택·드롭은 본문 확인으로 판정합니다. 컷오프가 필요하다면 그 케이스에서 회수된 score 분포를 실제로 세고, 어느 값에서 무엇이 잘리는지 확인한 뒤 근거와 함께 케이스 문서에 적습니다. 실측 없이 옮겨 온 상수는 다음 feature 에서 조용히 틀립니다.

- **컬렉션 이름 하드코딩** — 컬렉션 리터럴을 코드나 문서에서 직접 읽어 쓰는 경우입니다. 해석은 `spec_registry` 단일 경로로 갑니다.

- **축 삭제** — 무관해 보이는 축을 `axes[]` 에서 빼는 경우입니다. 축 수가 YAML `axes` 길이와 다르면 그 자체가 결함 신호입니다.

- **mention ≠ definition** — 이름이 어딘가에 등장한다고 그 축에서 정의된 것은 아닙니다. 정의 chunk 가 없는 capability 가 실재합니다(YAML `ue_capability` 축 주석의 실측 사례). 위치·입도 주장은 그 식별자 자신의 정의 근거로만 합니다.

- **`ie_descriptions` 0건의 해석** — IE field-description 수록 여부는 spec·IE 마다 다릅니다. 0건은 미수록이지 부재 증거가 아닙니다. RRC 축에서는 `asn1_chunks` 가 IE 정본이며, field-description 산문 표가 반드시 있는 것은 아니라는 실측이 있습니다.

- **오류 보고 없이 spec 조건이 누락됨** — spec 조건은 컬렉션 계약의 `spec_field` 선언에서만 만들어집니다. 그 키가 없거나 `null` 이면 조건은 빈 리스트가 되고, **빈 조건은 예외가 아니라 필터 없음**입니다. 질의는 성공하고 hit 도 나오며 다만 그 hit 이 다른 spec 의 것입니다 — 축이 선언한 spec 과 무관한 근거로 `recovered` 판정이 나오고, 서로 다른 spec 을 선언한 두 축이 같은 컬렉션에서 **같은 계수**를 받습니다(그 동일 계수가 이 결함의 신호입니다). 그래서 계약은 모든 kind 에 `spec_field` 를 **명시**해야 하며, payload 에 spec 식별 필드가 없는 kind 는 키를 빼는 것이 아니라 `null` 을 적고 이유를 남깁니다 — 키 부재와 명시 null 은 코드에서 같은 값으로 읽히지만 사람에게는 "없다"와 "안 적었다"로 갈립니다. `tdoc_chunks` 가 그 `null` 자리이며, Tdoc 쪽 spec 귀속은 검색 필터가 아니라 Step 3 의 그래프 축에서 얻습니다.

- **질의값을 회수값인 척 기록** — hit 레코드에 조회에 건 spec 을 그대로 되쓰면, spec 조건이 실제로 걸렸는지 아무도 되짚을 수 없습니다. hit 은 **회수된 chunk 자신이 밝힌 spec** 을 싣습니다. 싣지 못하는 경우는 판정 불가이며, 판정 불가를 통과로 세지 않습니다.

- **본문 키 오지정** — 혼합 적재 컬렉션을 `text` 또는 `content` 한 키로 고정하면 다른 층의 본문이 비어 verbatim 대조가 무너집니다. 선언된 후보별 문자열 존재를 확인하고 점별 본문을 선택합니다.

- **1회전만 돌고 종료** — 갈래 ③ 없이 축 스윕을 닫으면 모든 0건 축은 `inconclusive` 로 남아야 합니다. 그 상태에서 `absent` 를 적은 축이 하나라도 있으면 결함입니다.

- **corpus 밖을 부재로 표기** — 미적재 계열에 `absent` 를 적는 경우입니다. 범위 밖과 부재는 다른 주장이며, 후자만이 "현재 검색 범위·어휘에서 이 feature의 자체 규범 근거를 찾지 못했다" 를 지지합니다.

- **미실측 컬렉션 계약 가정** — YAML 이 "실측 안 된 컬렉션" 으로 표기한 항목은 사용 전에 선언된 본문 후보마다 비어 있지 않은 점과 필터 키를 확인하고 YAML 을 갱신한 뒤 씁니다. 한 점의 스키마만으로 컬렉션 전체를 대표하지 않습니다. 계약을 추정으로 채우면 0건의 원인이 계약인지 부재인지 영영 갈리지 않습니다.

- **사전지식 어휘 유입** — 프로브 어휘에 corpus 에서 확인하지 않은 표면형을 넣는 것 자체는 허용됩니다(갈래 ② 는 원래 외부 표준 표현을 씁니다). 금지되는 것은 그렇게 얻은 hit 없이 **사전지식으로 결론을 적는 것**이며, 어휘의 출처가 사전지식이면 `query` 옆에 그 사실이 드러나야 합니다. 회수되지 않은 사전지식은 결론이 아니라 미확정입니다.

- **범-축 근거의 성격 혼동** — `tdoc_chunks` · `cr_chunks` · `tr_sections`는 범-축 회수입니다. 현재 `axis_targets`는 축에 선언된 컬렉션과 해당 spec이 실제 적재된 파티션의 합집합을 조회하므로, 범-축 hit도 축 판정의 근거가 될 수 있습니다. 그때 기획서에는 근거가 규범 본문인지 기고·변경요청·연구보고서인지 밝혀 기록합니다.
  - **처방은 분리 공시이지 판정 금지가 아닙니다.** 확정 14항의 `recovered` 행은 컬렉션을 제한하지 않으므로, 범-축 근거만으로도 판정은 `recovered` 가 됩니다 — 뒤집으면 실제 근거가 있는 서술이 "미확인" 으로 내려가 반대 방향의 거짓이 됩니다. 의무는 **그 spec 의 used hit 이 전량 범-축 kind 에서만 왔다는 사실을 소절 본문에 이름으로 밝히는 것**입니다.
  - 대조 kind 는 `layer_axis_map.yaml` `cross_cutting[].collection_kind` 선언에서만 읽고, 밝힘 문구·마커는 `census.cross_axis_only_spec` 선언에서 읽습니다. 미적재 spec 은 경계 표기가 이미 맡으므로 겹쳐 적지 않습니다.
  - 강제: `check_feature_layer_coverage` 의 **`axis.cross_axis_only_disclosed`**(blocking). 밝힘은 문서 전역이 아니라 그 소절 본문 안에서 보고, 한 축이 여러 역할 챕터에 실리면 자리마다 따로 봅니다.

- **케이스 간 결과 재사용** — 다른 feature 케이스의 `axes[]` 를 복사해 어휘만 바꾸는 방식은 금지입니다. 축 커버리지는 feature 마다 다르며, 복사된 verdict 는 근거 없는 단정이 됩니다.

- **release 범위 무시** — 회수된 chunk 의 release 세그먼트가 `wi_binding.release` 와 다른 경우가 있습니다. 이는 드롭 사유가 될 수도, 오히려 핵심 근거가 될 수도 있습니다(선행 release 의 기존 절을 이 feature 가 조건부로 확장하는 경우). 어느 쪽이든 판단을 적지 않고 넘기지 않습니다. release 가 다른 chunk 를 근거로 쓸 때는 그 사실을 hit 기록에 남깁니다.

- **한 축 다중 spec 의 뭉갬** — 한 축이 두 spec 을 가질 때(예: PHY 계열, 인터페이스 계열) 한쪽에서만 회수되고 다른 쪽은 0건인 경우가 흔합니다. 축 verdict 는 `recovered` 로 닫히지만, **spec 별 결과를 함께 남기지 않으면** 어느 spec 이 비어 있는지가 사라집니다. `census[]` 는 spec 단위 원소이므로 이 구분을 담을 수 있습니다.
  - 여기서도 처방은 분리 공시입니다. 판정은 축 단위로 내리고, **선언된 대상 spec 중 근거가 0건인 것은 소절 본문에 이름으로 밝힙니다.**
  - 강제: `check_feature_layer_coverage` 의 **`axis.zero_recovery_disclosed`**(blocking). 위 두 행은 같은 뿌리(판정 단위가 선언 단위를 덮는다)의 두 발현이라 술어를 한 자리에서 씁니다 — 한쪽만 고치면 다른 쪽이 제 산출물을 통과시킵니다.

## 검증

1. **게이트** — `check_feature_layer_coverage.py` 를 돌립니다. FAIL 판정 목록은 [`process.md`](process.md) §4.1 에 있습니다. 축 수 대조 항목은 문서에 적힌 상수가 아니라 **YAML `axes` 를 읽어 센 길이**와 비교해야 합니다. 축 수를 코드에 상수로 고정하면 축이 늘어났을 때 게이트가 불일치를 보고하지 않고 통과합니다.

2. **축 왕복 대조** — `axes[].axis_id` 집합과 YAML `axes[].id` 집합이 정확히 일치하는지 확인합니다. 한쪽에만 있는 id 는 오타이거나 누락입니다.

3. **census 재현** — `absent` 축의 `matched/total` 을 다른 세션에서 같은 컬렉션·같은 정규식으로 다시 세어 같은 값이 나오는지 확인합니다. `total` 이 spec 단위 분모인지도 함께 봅니다. 값이 재현되지 않으면 분모 정의가 흔들린 것이므로 verdict 를 되돌립니다.

4. **dedup 확인** — `hits[].chunkId` 에 중복이 없는지, 샤드 조회분이 합집합으로 들어갔는지 확인합니다. 중복이 남아 있으면 유효 top 이 실제로는 더 좁았다는 뜻이므로 그 축은 재스윕 대상입니다.

5. **앵커 출처 왕복** — 2회전 프로브의 앵커를 Step 0 시드와 1회전 본문에서 추출한 추가분으로 나눠 확인합니다. 추가분은 1회전 `used` hit의 본문에서 `harvest_anchors`의 조건을 충족했는지, 시드는 Step 0의 출처로 되짚습니다. 출처가 설명되지 않는 앵커는 미확인으로 남깁니다.

6. **disposition 전수** — `hits[]` 를 평탄화해 `disposition` 누락 0건, `dropped` 중 `reason` 이 빈 값 0건을 직접 셉니다. 표본 확인이 아니라 전수 카운트로 합니다.

7. **결손 축의 본문 반영 확인** — 결손·미확정 축이 기획서 본문에서 언급 없이 지나가지 않았는지 확인합니다. 은폐는 `check_feature_corpus_boundary.py` 의 FAIL 항목이기도 합니다.

8. **0건 축의 함정 재검** — verdict 가 `absent` 또는 `inconclusive` 인 축마다, 절차 7의 여섯 함정 중 어느 것도 걸리지 않았음을 조회 파라미터로 확인합니다. 특히 본문 키·`specNumber` 값 형식·프레이즈 분해 세 가지는 0건을 만들면서 예외를 내지 않으므로 로그만 봐서는 드러나지 않습니다.

9. **spec 조건 되짚기** — 모든 축에서 선언한 spec과 `used` hit이 속한 spec을 대조합니다. 선언 spec 근거가 0건인데 verdict 가 `recovered` 인 축은 다른 spec 의 근거로 판정된 것입니다. 같은 자리에서 `census[]` 를 컬렉션·토큰별로 모아 spec 만 다른 두 행이 `(matched, total)` 까지 같은지 봅니다 — 같은 계수는 정상 필터에서도 가능하므로 이 경우에는 판정을 보류하고 실제 hit의 spec 또는 필터 검증 기록을 대조합니다. 게이트 `check_feature_layer_coverage.py`의 `probe.spec_discrimination` · `contract.spec_field_declared`가 spec 계약을 검사하며, `census.spec_discrimination`은 계수 충돌을 advisory SKIP으로 알립니다.

10. **회수 chunk 실물 확인** — `used` hit 중 각 축 대표 하나씩은 chunkId 로 다시 조회해 본문을 눈으로 확인합니다. 회수됐다는 사실과 그 chunk 가 실제로 feature 를 다룬다는 사실은 다른 주장이며, 후자는 본문 확인으로만 얻어집니다. 이 확인은 Step 2 의 verbatim span 취득과 같은 자료를 쓰므로 중복 작업이 아닙니다.

### 재현 대상

이 Step의 완료 여부는 다른 세션에서 같은 입력으로 축 판정과 조회 결과를 재현할 수 있는지로 판단합니다. 재현 대상은 넷입니다.

1. 축 집합 — YAML 을 읽어 만든 `axes[]` 의 축 id 집합
2. verdict 분포 — 축별 verdict 가 같은 값으로 재현되는지
3. census 수치 — `matched/total` 이 같은 분모·분자로 재현되는지
4. 앵커 추출 목록 — 1회전 `used` hit 에서 같은 앵커가 나오는지

재현은 같은 세션의 재-Read 가 아니라 **다른 세션에서 같은 입력으로 다시 돌리는 것**을 뜻합니다. 자기 산출을 다시 읽어 일치를 확인하는 방식은 반증력이 없습니다.

score 값과 hit 순위는 재현 대상이 아닙니다. 임베딩·인덱스 상태에 따라 소수점이 흔들릴 수 있으므로, 재현의 단위는 **어느 chunk 가 `used` 로 남았는가** 이지 그 chunk 의 점수가 아닙니다. 점수 일치를 완료 조건으로 걸면 재현이 형식화되고, 정작 중요한 verdict 뒤집힘을 놓칩니다.

## 다음 Step

[`step_2_cross_layer_join.md`](step_2_cross_layer_join.md) — 이 Step 이 회수한 chunk 본문에서 앵커 식별자를 찾아 축과 축을 잇습니다.
