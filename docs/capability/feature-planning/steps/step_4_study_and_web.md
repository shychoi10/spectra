# Step 4 — study 축과 웹 보강 (왜 그렇게 정해졌는가 · 무엇이 아직 열려 있는가)

> 프로세스 전체 그림과 산출물 계약은 [`process.md`](process.md) 에 있습니다. 용어 정의는 [`glossary.md`](glossary.md), 기계 계약은 [`layer_axis_map.yaml`](layer_axis_map.yaml) 을 따릅니다.

## 목적

Step 1~3은 **표준 본문·CR·기고 활동의 근거**를 검색하고 집계합니다. 어느 절이 무엇을 규정하는지, 어느 CR이 무엇을 바꾸려 했는지, 누가 얼마나 기고했는지를 그 근거 범위에서 확인합니다.

규범 본문에는 적용되는 요구사항과 절차가 실립니다. 검토한 대안과 선택 이유는 TR·Tdoc의 심의 기록도 함께 대조해야 파악할 수 있습니다.

- **왜 이렇게 정해졌는가** — 어떤 후보들이 경쟁했고 무엇이 왜 탈락했는가.
  이 정보가 없으면 기획서는 "이렇게 하라"만 말하고 "이 값을 건드리면 무엇이 깨지는가"를 말하지 못합니다.
  구현 담당자가 최적화 여지를 판단하려면 규정값이 어느 폭의 후보 중에서 골라진 값인지를 알아야 합니다.
- **무엇이 미결로 기록됐고 현재 어떻게 정리됐는가** — 당시의 FFS·미결·후속 release 이월 기록을 TS·CR·후속 결정과 대조합니다.
  이것을 모르면 담당자가 이미 닫힌 것과 아직 확정되지 않은 것을 구분하지 못한 채 설계합니다.
  미확정 항목을 하드코딩하는 설계가 여기서 나옵니다.

이 두 가지는 TR(study) 축과 Tdoc 축에 남아 있습니다. corpus 가 그마저도 갖고 있지 않을 때에만 웹으로 나갑니다.

### 이 Step 이 하지 않는 것

이 Step 은 **축 verdict 를 뒤집는 단계가 아닙니다.** Step 1 이 낸 축 verdict 는 그대로 둡니다.

TR 에서 찾은 절을 근거로 TS 축 verdict 를 `recovered` 로 올리는 것은 규범 근거와 검토 근거를 등치시키는 것이므로 금지합니다. 이 Step 이 하는 일은 이미 확정된 축 판정 **위에** 배경과 미결을 덧붙이는 것뿐입니다.

활동량 집계(기고 건수 · 회사 구성 · 회의 시계열)도 이 Step 소관이 아닙니다. 그것은 Step 3 의 `activity` 이며, 여기서 Tdoc 을 다시 세면 두 Step 이 서로 다른 수를 내놓게 됩니다.

프로브 어휘를 새로 만드는 일도 하지 않습니다. Step 1 이 확정한 3갈래 어휘를 그대로 재사용합니다. 이 Step 에서 어휘를 늘리면 어느 갈래가 소진됐는지의 판정 기준이 Step 마다 달라지고, `absent` 와 `inconclusive` 의 경계가 무너집니다.

## 입력

| 입력 | 소재 | 성격 |
|---|---|---|
| Step 1 의 축 결과 | `retrieval_log.json` `axes[]` | 근거를 찾지 못한 축(`absent` · `out_of_corpus` · `inconclusive`)이 이 Step 의 1순위 대상 |
| Step 0 의 WI 연결 | `retrieval_log.json` `wi_binding` | WI 코드와 release 범위. study → work item 전이 추적의 키 |
| TR 절 컬렉션 | Qdrant `*_tr_sections` | 본문 키 `text`, spec 필드 `trNumber`. 파티션은 RAN1~5 + TSG_RAN |
| Tdoc 본문 컬렉션 | Qdrant `*_tdoc_chunks` | 본문 키 `content`. **`specNumber` 키 없음** |
| 프로브 어휘 3갈래 | [`layer_axis_map.yaml`](layer_axis_map.yaml) `retrieval.probe_vocabulary` | Step 1 과 같은 어휘를 재사용합니다. 이 Step 에서 새 어휘를 발명하지 않습니다 |
| 축 정의 | [`layer_axis_map.yaml`](layer_axis_map.yaml) `axes` | 축 ID 와 `corpus_membership` 선언. 어느 축이 애초에 corpus 밖인지의 정본 |
| 웹 | corpus 밖 | 회사 승인 Claude·Codex 세션이 웹 원문을 직접 조회하고 실제 주체를 `claude-direct`·`codex-direct`로 기록합니다. 모델 호출 정책은 AGENTS.md §1.2를 따릅니다 |

Step 1 의 verdict 별로 이 Step 이 하는 일이 다릅니다.

| 들어온 verdict | 이 Step 이 하는 일 | 나가는 상태 |
|---|---|---|
| `recovered` | 규정값의 배경이 판단을 좌우할 때만 TR 배경을 붙입니다 | verdict 불변, `study` 항목 추가 |
| `absent` | 왜 없는지를 TR 에서 찾습니다(아직 study 단계인가, 다른 축으로 흡수됐는가) | verdict 불변, 사유가 본문에 남습니다 |
| `inconclusive` | 어휘 갈래 소진이 먼저입니다. 이 Step 은 소진을 대신해 주지 않습니다 | Step 1 로 되돌립니다 |
| `out_of_corpus` | 웹 보강 조건 ① 의 대상입니다 | verdict 불변, `web_reinforcement[]` 항목 추가 |

## 절차

1. **보강 대상 선정** — 두 갈래에서 대상을 고릅니다.
   - Step 1 이 `absent` · `out_of_corpus` · `inconclusive` 로 닫은 축 전부. `absent`는 대상 spec의 적재된 전 컬렉션에서 검색어 3갈래의 식별 어휘 전수 확인을 마치고, 적재된 원문 구간을 분모로 한 일치 건수가 모두 0인 상태, `out_of_corpus`는 대상 표준이 수집 범위 밖인 상태, `inconclusive`는 검색어 확인이 끝나지 않은 상태입니다. 각 상태와 남은 확인 사항을 구분해 study·외부 자료를 조사합니다.
   - `recovered` 축이라도 규정값의 배경이 기획 판단을 좌우하는 경우. 규정된 수치·타이밍·조건이 그 자체로 구현 여유를 결정하는 자리입니다.
   - 선정하지 않은 축이 있으면 왜 선정하지 않았는지를 기록에 남깁니다. 조용히 빠뜨린 축과 의도적으로 제외한 축은 사후에 구분되지 않습니다.

2. **TR 축 프로브** — `*_tr_sections` 에 의미검색을 겁니다. 컬렉션 계약을 어기면 조용히 0건이 되므로 다음을 그대로 지킵니다.
   - 본문 키는 `text` 입니다.
   - spec 필터 키는 **`trNumber`** 입니다. `specNumber` 로 걸면 키가 없어 0건입니다.
   - `isLatest=true` 단독 필터를 걸지 않습니다. 특정 판본 변종에만 남아 있는 서술이 실재합니다.
   - release 변종이 top-k 를 잠식하므로 chunkId 로 dedup 한 뒤 유효 top 을 확보합니다(권장치의 실측 근거는 `layer_axis_map.yaml` `collection_contracts.sections.fanout_hazard`).
   - 다중 단어 프레이즈는 인덱스 부재로 조용히 0건이 되므로 단일 토큰 AND 로 분해합니다.
   - 파티션은 RAN1~5 에 TSG_RAN 을 더한 전량입니다. WG 파티션 하나만 보고 "study 가 없다"고 결론내지 않습니다.

3. **TR hit 의 성격 라벨링** — TR 은 규범이 아닙니다. 찾은 절마다 아래 role 중 하나를 붙이고, 라벨 없이 본문에 인용하지 않습니다.

   | role | 뜻 | 기획서에서의 쓰임 |
   |---|---|---|
   | `candidate` | 검토된 후보·대안 | "이 방식 말고 저 방식도 있었다" 의 근거. 채택 여부는 별도 확인 |
   | `evaluation` | 후보 간 비교·평가·시뮬레이션 결과 | 왜 그 값·그 구조가 골라졌는지의 배경 |
   | `agreement` | 합의·결론 문구 | 규범 본문으로 넘어갔는지 TS 축에서 반드시 대조 |
   | `open_issue` | 해당 문헌 시점의 FFS·미결·후속 release 이월 표지 | 현재 해소 여부를 TS·CR·후속 결정으로 확인할 조사 입력 |

   현재 `study_web.role_of`는 본문의 cue를 정해진 우선순위로 찾아 role을 붙입니다. 이 라벨은 원문에서 발견한 심의 표지이며, 문헌 시점과 해당 문장을 읽어 해석합니다. `open_issue`의 현재 해소 여부와 `agreement`의 규범 반영 여부는 TS·CR·후속 결정으로 따로 확인합니다.

4. **study → work item 전이 확인** — study item(`FS_` 접두사 계열)과 Step 0 에서 연결한 WI 코드가 이어지는지 확인합니다.
   - 그래프에 계보 엣지가 없으므로 코드 명명과 Tdoc 시계열로 **유도한** 판정입니다.
   - 유도했다는 사실 자체를 기록에 남깁니다. 그래프에서 읽은 사실과 유도한 판정을 같은 어조로 쓰면 뒤에서 구분되지 않습니다.
   - Step 3의 회의 시계열을 WG별로 나누고, 후보의 선행 여부는 같은 WG 안에서만 비교합니다. WG나 회의번호를 확인하지 못한 경우 `precedes_bound_wi`는 `null`로 남깁니다.
   - 코드 어간 대조에서는 `Rel19`·`r19`·`Release19` 같은 release 태그를 제외합니다. 기술 어간의 일치는 후보 선정 근거이며 실제 계보의 확정 근거는 아닙니다.
   - 이 항목은 구현 전제선(`glossary.md` §4)의 WI 계보 축으로 그대로 들어갑니다.

5. **Tdoc 축 프로브** — 심의 맥락은 TR 보다 Tdoc 본문에 더 촘촘하게 남습니다. `*_tdoc_chunks` 를 다음 계약으로 조회합니다.
   - 본문 키는 **`content`** 입니다(`text` 아님).
   - 쓸 수 있는 메타 필드는 `tdocNumber` · `meetingId` · `agendaItem` · `title` · `source` · `release` · `type` 입니다.
   - 🔴 **`specNumber` 키가 없습니다.** spec 필터를 걸면 예외 없이, 그리고 아무 경고 없이 0건이 됩니다.
     이 0건을 "그 spec 에 대한 기고가 없다"로 읽는 것이 이 Step 의 대표적 오판입니다.
     Tdoc 을 spec 에 귀속시켜야 한다면 Qdrant 필터가 아니라 Neo4j 쪽 관계로 갑니다.
   - `agendaItem` 과 `type` 은 심의 성격을 좁히는 데 쓸 수 있습니다. 다만 이 값들로 필터를 좁힌 뒤의 0건 역시 부재 근거가 아닙니다.

6. **웹 보강 조건 판정** — 웹은 기본값이 아닙니다. 아래 두 조건 중 하나에 해당할 때만 켜고, 해당 조건을 `web_reinforcement[].gap` 에 명시합니다.

   **조건 ① — corpus 밖으로 확정된 spec 계열의 인정된 spec-id 를 verbatim 확인해야 할 때.**
   예를 들어 현재 축 지도에서 33-시리즈 보안 spec을 `not_loaded`로 선언하고 있습니다. 실행에서 확인한 자료 범위가 이 선언과 같으면 `security`는 `out_of_corpus`로 다룹니다. 새로 적재한 경우에는 선언과 소속 근거도 함께 갱신합니다.
   그런데 검색된 RRC 절이 보안 절차를 인용하고 있다면, 그 인용이 가리키는 spec-id 와 절 번호는 실재하며 확인 가능한 사실입니다.
   이때 웹으로 나가 그 spec-id 를 verbatim 으로 확인해 오는 것은 정당합니다.
   확인해 온 사실은 여전히 corpus 밖 근거이므로 격리 기록 대상입니다.

   **조건 ② — corpus 가 결과값만 갖고 있어 배경·일정·경쟁 구도가 필요할 때.**
   어느 release 창에 어떤 순서로 논의가 진행됐는지, 어느 진영이 어떤 안을 밀었는지 같은 맥락이 corpus 안 근거만으로는 잡히지 않을 때입니다.
   이 경우에도 corpus 안에서 먼저 찾아본 뒤에 나갑니다. 순서를 뒤집으면 조건 ② 가 아니라 아래의 금지 사례가 됩니다.
   `emit_gaps`의 배경 후보는 이번 TR·Tdoc 프로브에서 후보·평가 근거를 찾지 못했다는 뜻입니다. 회사 승인 에이전트는 실제로 찾은 근거가 어떤 결과값을 담고 있으며 그 배경 확인이 왜 필요한지 대조한 뒤, `condition_justification`에 조건 ②의 적용 근거를 기록합니다. `recovered`나 배경 후보 생성만으로 조건 ② 충족을 확정하지 않습니다.

   **금지 — corpus 안에서 찾을 수 있는 자료를 웹으로 대체하는 것.**
   프로브가 근거를 찾지 못했다는 이유로 웹에서 요약본을 가져와 채우면, 파이프라인으로 생성했다는 표기가 실제 생성 과정과 어긋나게 됩니다.
   검색이 어려우면 세 종류의 프로브 어휘를 모두 사용하고, 그래도 근거를 찾지 못하면 `inconclusive`로 기록합니다.

7. **웹 원문 조회** — 조건이 성립한 항목만 회사 승인 Claude·Codex 세션에서 웹 원문을 직접 조회하고, 실제 조회 주체를 기록합니다.
   - 조회한 원문은 요약하지 않고 **verbatim 문자열**로 기록합니다.
   - url 과 verbatim 이 둘 다 없는 항목은 기록하지 않습니다. 둘 중 하나라도 비면 게이트 FAIL 입니다(`process.md` §4.1).
   - 인정된 spec-id 를 확인하는 경우, 확인 대상은 그 식별자 자신의 문서입니다. 형제 문서나 상위 목록에서 본 언급으로 대신하지 않습니다.

8. **격리 기록** — 웹 근거는 `web_reinforcement[]` 에만 적재합니다.
   - `axes[]` 나 `study` 에 섞어 넣지 않습니다.
   - 이 격리가 곧 corpus 안 근거와 밖 근거의 물리적 분리이며, 기획서 본문에서 두 근거가 한 문장에 섞이는 것을 구조적으로 막는 장치입니다.

9. **결손의 정직한 라벨링** — 이 Step 을 마치고도 답이 없는 항목은 다음 셋 중 하나로 반드시 라벨링합니다. 라벨 없이 조용히 지나가는 것이 결손 은폐입니다.
   - `out_of_corpus` — spec 계열 자체가 미적재. 웹으로 보강했으면 그 사실을 함께 적습니다.
   - `absent` — corpus 안인데 전수 census 와 어휘 3갈래 소진 후에도 없음.
   - `inconclusive` — 어휘 갈래가 남아 있음. 남은 갈래를 명시합니다.

10. **verdict 불변 확인** — 이 Step 이 `axes[].verdict` 값을 바꾸지 않았는지 확인합니다. 바꿨다면 그 변경은 이 Step 의 산출이 아니라 Step 1 로 되돌려야 할 작업입니다.

## 산출 필드

`retrieval_log.json` 의 `study` 와 `web_reinforcement[]` 를 이 Step 이 채웁니다. 상위 키 이름은 [`process.md`](process.md) §3.1 스키마 블록이 정본이며, 그 블록이 비워 둔 원소 구조를 이 절이 확정합니다.

| 필드 | 내용 |
|---|---|
| `study.trs[]` | TR 검색 결과의 원소 목록 |
| `study.trs[].tr` | TR 번호(`trNumber` 실측 표면형 그대로) |
| `study.trs[].collection` | 검색한 컬렉션 이름(`*_tr_sections` 또는 `*_tdoc_chunks`) |
| `study.trs[].chunkId` | 원본 payload의 비어 있지 않은 문자열 식별자 그대로 |
| `study.trs[].section` | 절 번호 |
| `study.trs[].role` | `candidate` · `evaluation` · `agreement` · `open_issue` 중 하나 |
| `study.trs[].role_cue` | 그 role 을 판정하게 한 본문 단서 표면형. role 을 인상으로 붙였는지 단서로 붙였는지가 여기서 갈립니다 |
| `study.trs[].score` | 의미검색 score |
| `study.trs[].disposition` | `used` 또는 `dropped` |
| `study.trs[].reason` | `dropped` 인 경우 사유. 빈 값 금지 |
| `study.trs[].related_axes[]` | 이 절이 배경을 대는 축 목록 `{axis_id, via, basis}`. 걸린 축이 여럿이면 전부 싣습니다 — 근거 없는 조인은 여럿 중 하나를 고르는 쪽이지 여럿을 다 다는 쪽이 아니고, 각 축의 근거는 서로 독립 verbatim 이기 때문입니다. 어느 축에도 닿지 않으면 빈 목록 |
| `study.trs[].related_axes[].via` | 귀속 갈래. `spec_number` = 본문에 그 축의 대상 spec 번호가 verbatim. `join_anchor` = Step 2 가 chunkId 짝과 함께 확인해 둔 feature 앵커가 이 본문에도 verbatim |
| `study.trs[].related_axes[].basis` | 그 갈래를 성립시킨 실물(verbatim 문자열 · 상대 chunkId) |
| `study.trs[].related_axes_note` | 귀속했거나 비운 근거 요약. 빈 목록도 사유가 있어야 "안 봤다" 와 구분됩니다 |
| `study.trs[].query` | 이 원소를 찾은 질의 어휘 그대로 |
| `study.trs[].release` · `meeting` · `agenda_item` | 검색 결과 payload의 출처 정보(`release`, `meetingId`, `agendaItem`)를 그대로 보존합니다. TR의 release도 보존하며, 원본에 없는 필드는 빈 값입니다 |
| `study.scanned` | 스캔 규모 `{elements, used, dropped, drop_reasons, rule}`. `trs[]` 에는 `used` 만 실리므로 검색된 전체 규모는 여기서만 보이며, `rule`은 제외 건수를 기록한 `truncation` 항목 이름입니다 |
| `study.summary` | 채택분 요약 `{elements, used, roles, axis_attributed, attribution_by_via, gaps_open}`. `roles` 는 role 별 건수, `axis_attributed` 는 축에 닿은 원소 수, `attribution_by_via` 는 갈래별 귀속 건수, `gaps_open` 은 열린 결손 수. 귀속 0 은 결손이 아니라 **귀속 경로가 안 걸렸다는 신호**이므로 배경 gap 을 읽기 전에 이 두 수부터 봅니다 |
| `study.selection` | 축별 배경 부착 판단의 근거 목록 `{axis_id, verdict, used_hits, role, reason, return_to_step1}`. 어느 축에 배경을 붙였고 어느 축은 왜 안 붙였는지가 여기 남습니다 |
| `study.term_selection` | 어느 어휘로 스캔했는지의 선택 근거 `{rule, identity_terms, selected, skipped, selected_by_kind, tr_census, tdoc_census}`. `selected`·`skipped`는 TR census에 따른 선택 기록입니다. `selected_by_kind.tr_sections`는 그 TR 선택어, `selected_by_kind.tdoc_chunks`는 Step 1 식별어 전체입니다. TR 0건을 이유로 Tdoc 검색어를 제외하지 않습니다 |
| `study.gaps[]` | 웹 보강 후보와 Step 1 반송 항목 `{gap_id, condition, axis_id, gap, what_to_confirm, status}`. 배경 후보에는 `requires_gap_review: true`도 기록합니다. `gap_id` 는 `{axis_id}.{종류}` 로 짓습니다 — 종류는 조건 ① 이면 `out_of_corpus`, 조건 ② 후보면 `background`, Step 1 반송이면 `inconclusive` 입니다. 배경 후보는 이번 프로브에서 근거를 찾지 못했다는 뜻이며, corpus 전체의 배경 부재를 판정하지 않습니다 |
| `study.checks` | 이 Step 의 자가검사 결과 `{filter_key_selfcheck, verdict_invariance, isolation, agreement_crosscheck, zero_results, collections, anchor_attribution, web_intake_rejected}`. 중간 로그에만 두면 검사 사실이 산출물에서 사라지므로 최종 로그까지 올립니다. `anchor_attribution` 은 Step 2 조인 앵커 중 feature 식별 어휘로 남은 수(`feature_anchors`)로, 두 번째 귀속 갈래가 얼마나 넓게 깔렸는지를 보여 줍니다 |
| `web_reinforcement[].gap` | 웹으로 나간 사유. 절차 6 의 조건 ①·② 중 어느 것인지 명시 |
| `web_reinforcement[].gap_id` · `condition` · `axis_id` | 이 항목을 낳은 `study.gaps[]` 원소로 되돌아가는 키. 웹 근거가 어느 결손에 대응하는지를 산문 대조 없이 확인하는 자리 |
| `web_reinforcement[].url` | 호스트를 포함한 HTTP(S) 출처 주소 |
| `web_reinforcement[].verbatim` | 출처에서 그대로 뜬 문자열. 요약 금지, 빈 값 금지 |
| `web_reinforcement[].retrieved_by` | 실제로 웹 원문을 조회한 세션에 따라 `"claude-direct"` 또는 `"codex-direct"`. 다른 주체로 바꿔 기록하지 않습니다 |
| `web_reinforcement[].condition_justification` | `requires_gap_review: true`인 배경 후보의 조건 ② 적용 근거. 실제로 찾은 결과값과 필요한 배경 확인의 관계를 대조해 기록합니다 |

웹 근거 입력은 `step4_web_intake.json`의 항목 목록으로 저장합니다. 각 항목의 `gap_id`는
이번 실행에서 내보낸 열린 웹 보강 항목(`status: open`)을 가리켜야 하며, `condition`과
`axis_id`도 그 항목과 같아야 합니다. Step 1로 돌려보낸 `inconclusive` 항목은 웹 보강을
승인하는 키로 쓰지 않습니다. `requires_gap_review: true`인 후보에는 비어 있지 않은 문자열 `condition_justification`이 필요하며 입력 검증 결과에도 보존합니다. 입력 검사는 이 근거의 형식과 존재를 확인하고, 실제 조건 충족은 회사 승인 에이전트가 원문과 대조합니다. 형식이나 연결이 맞지 않는 항목은 원래 입력과 사유를
`study.checks.web_intake_rejected`에 남깁니다. 이 검사는 입력 형식과 연결을 확인하며,
실제로 해당 출처를 조회했는지와 기록이 원문과 일치하는지는 아래의 왕복 확인에서 검토합니다.

중간 로그에만 남는 항목도 있습니다. 검색 프로브 기록(`probes`)과 축↔WI 대조 보조표(`study_to_wi`)는 최종 로그의 `study` 로 올라가지 않으며, `trs[]` 도 `disposition:"used"` 원소만 실립니다. 드롭된 분량은 `study.scanned` 의 건수로만 남고 원본 대조는 `truncation.sources` 로 합니다.

`study_to_wi.bound_timeline.by_wg`는 `{WG: {first_meeting, last_meeting}}` 구조입니다. 상위 `first_meeting`·`last_meeting`은 단일 WG일 때만 채우고, 여러 WG의 회의번호를 하나의 범위로 합치지 않습니다. 후보의 `precedes_bound_wi`가 `true`여도 코드 명명과 해당 WG 시계열로 유도한 연결이므로, 실제 계보는 관련 문헌과 함께 확인합니다.

Tdoc 프로브 결과는 별도 최상위 키를 만들지 않습니다. 심의 맥락으로 쓴 Tdoc 은 `study.trs[]` 와 같은 원소 구조를 쓰되 `tr` 자리에 `tdocNumber` 를 적고 `collection` 으로 구분합니다.

TR·Tdoc 모두 검색 hit의 `chunkId`로 원본 payload를 전 페이지 조회합니다. 중복 질의 ID는 한 번 조회하고, 같은 ID의 payload가 서로 다르거나 요청한 ID가 누락되면 실행을 거절합니다. 검색 hit와 원본의 식별자·본문·문서 번호·절·목적지가 일치하는지 확인한 뒤, 원소의 문서 식별과 출처 좌표는 그 payload 하나에서 가져옵니다.

### 기록 단위

`web_reinforcement[]` 의 원소 하나는 **주장 하나**에 대응합니다. 한 페이지에서 서로 다른 사실 두 개를 확인했다면 원소 두 개입니다.

- 같은 url 이 여러 원소에 반복되는 것은 정상입니다. 원소를 합치면 어느 verbatim 이 어느 주장을 지지하는지가 사라집니다.
- `gap` 은 "무엇이 없어서 나갔는가"를 적는 자리이지 "무엇을 찾았는가"를 적는 자리가 아닙니다. 결손을 적어야 이 항목이 정당했는지 사후에 판정할 수 있습니다.
- 확인에 실패한 경우도 남깁니다. `verbatim` 을 확보하지 못했으면 그 항목은 기록하지 않되, 무엇을 확인하려다 실패했는지는 기획서 본문의 미결 항목으로 넘깁니다.

## 실패·경계 조건

- **🔴 corpus 부재를 "알 수 없음"으로 위조하지 않습니다.**
  corpus 에 없다는 것은 **적재 범위(scope)의 사실**이지 **알 수 없다는 뜻이 아닙니다.**
  적재되지 않았다는 이유만으로 결론을 회피하면, 답할 수 있었던 질문을 답하지 않고 닫은 것이 됩니다.
  부재를 만나면 둘 중 하나를 합니다 — 밖에서 확인해 오거나(절차 6~7), `out_of_corpus` 로 정직하게 라벨링하고 그 라벨이 무엇을 뜻하는지(적재 범위 밖이지 세상에 없다는 뜻이 아님) 함께 적거나.
- **🔴 TR 근거를 TS 근거와 같은 무게로 쓰지 않습니다.**
  TR 은 후보·대안·평가의 기록이고 TS 는 규범입니다.
  TR 절 하나를 인용해 "이렇게 규정되어 있습니다"라고 쓰면 검토 중이던 안을 확정 요구사항으로 승격시키는 것입니다.
  기획서 본문에서 TR 근거는 반드시 study 근거임이 드러나는 형태로 씁니다(어느 TR 의 어느 절이고 role 이 무엇인지).
  `agreement` role 이라도 TS 본문 대조 없이는 규범으로 쓰지 않습니다.
- **🔴 웹 근거와 corpus 근거를 한 문장에 섞지 않습니다.**
  한 문장 안에서 두 출처를 이어 붙이면 독자가 어느 부분이 corpus 근거이고 어느 부분이 외부 출처인지 분리할 수 없습니다.
  웹으로만 지지되는 주장은 기획서 본문에서 그 출처를 문장 안에 명시적으로 밝힙니다.
- **🔴 corpus 내 검색을 웹으로 대체하지 않습니다.** 프로브 실패는 웹을 켜는 사유가 아닙니다. 어휘 3갈래 소진이 먼저입니다.
- **url 또는 verbatim 없는 웹 주장 금지.** "웹에서 확인했습니다" 만 적힌 항목은 재현이 불가능하므로 근거가 아닙니다. 게이트가 이 두 필드의 공백을 FAIL 로 잡습니다.
- **Tdoc spec 필터 0건 오독 금지.**
  `*_tdoc_chunks` 에 spec 필터를 건 0건은 "기고가 없다"가 아니라 "필터 키가 없다"입니다.
  이 0건을 결손 근거로 쓰면 census 요건도 함께 위반합니다. census 는 필터 없는 전수 스크롤 카운트여야 합니다.
- **TSG_RAN 파티션 취급.**
  `tsgran_tr_sections` 는 TR 절 검색 대상에 포함됩니다.
  다만 TSG_RAN Neo4j 인스턴스에는 WorkItem·Tdoc·Meeting 라벨 자체가 없으므로, 이 파티션에서 찾은 TR 절을 WI 활동량과 조인하려 시도하지 않습니다.
- **role 미기재 인용 금지.** role 없이 TR 절을 인용하면 그 절이 후보였는지 결론이었는지 독자가 알 수 없습니다.
- **드롭 사유 필수.** 검색했지만 쓰지 않기로 한 hit 은 `disposition:"dropped"` 와 `reason` 을 함께 남깁니다. 사유 없는 드롭은 결정 근거를 지우는 것이므로 blocking 위반입니다.
- **활동량 재집계 금지.** 기고 건수·회사·회의 시계열은 Step 3 의 `activity` 소관입니다. 여기서 다시 세면 같은 케이스 안에 서로 다른 수가 남습니다.
- **요약을 verbatim 으로 적지 않습니다.**
  `verbatim` 은 출처에 그대로 있는 문자열입니다. 읽고 다듬은 문장을 이 필드에 넣으면 재확인이 불가능해지고, 게이트는 필드가 채워졌다는 이유로 통과시킵니다.
  다듬은 서술이 필요하면 기획서 본문에 쓰고, 이 필드에는 원문을 둡니다.
- **release 창 밖 TR 인용 주의.**
  연결을 확인한 WI 의 release 범위 밖에 있는 TR 절은 배경으로는 쓸 수 있으나 현재 요구사항의 근거로는 쓸 수 없습니다.
  인용할 때 그 TR 이 어느 release 창의 검토인지 함께 적습니다.
- **웹 출처의 성격 표기.**
  같은 사실이라도 표준화 기구 문서와 2차 해설은 성격이 다릅니다. `verbatim` 과 `url` 이 이 차이를 드러내므로, 본문에서 출처를 밝힐 때 어느 쪽인지 구분되게 씁니다.
- **어휘 3갈래 소진을 이 Step 이 대신하지 않습니다.** `inconclusive` 축은 Step 1 로 되돌립니다. TR 배경을 붙여 놓고 축이 정리된 것처럼 보이게 만드는 것이 가장 조용한 실패 양식입니다.

## 검증

1. **게이트** — `check_feature_corpus_boundary.py` 를 돌립니다. `web_reinforcement[]` 의 `url`·`verbatim` 공백과 근거 종류 혼재를 이 게이트가 잡습니다. 종료 코드 0은 blocking FAIL이 없다는 뜻이며, 개별 검사의 PASS·FAIL·SKIP과 실제 판정 범위는 출력에서 확인합니다.
2. **필터 키 자가검사** — 계약의 TR spec 키가 `trNumber`이고 Tdoc spec 키가 비어 있는지 확인합니다. 현재 feature 어휘 프로브는 두 계열 모두 spec 필터 없이 실행하므로, 실행 로그의 `spec_filter: null`도 확인합니다. `specNumber` 가 이 두 계열 질의에 등장하면 그 질의 결과는 전부 무효로 보고 재실행합니다.
3. **0건 구분** — 이 Step 에서 나온 모든 0건을 "필터 오용에 의한 0건"과 "자료를 찾지 못한 0건"으로 분류합니다. 분류되지 않은 0건이 남아 있으면 결손 라벨을 확정하지 않습니다.
4. **verdict 불변 대조** — Step 1 종료 시점의 `axes[].verdict` 집합과 이 Step 종료 시점의 집합이 동일한지 대조합니다. 달라졌으면 study·web 근거가 축 판정에 새어 들어간 것입니다.
5. **격리 확인** — `axes[]` 와 `study` 안에 URL 문자열이 들어 있지 않은지, `web_reinforcement[]` 안에 chunkId 가 들어 있지 않은지 양방향으로 확인합니다. 어느 쪽이든 섞였으면 corpus 안/밖 경계가 무너진 것입니다.
6. **role 대조** — `agreement` 항목은 대응하는 TS 본문·CR·후속 결정으로 규범 반영 여부를 확인합니다. `agreement_crosscheck`는 관련 축의 TS 절(`collection_kind: sections`) 중 `used`인 후보를 `(collection, chunkId)`로 중복 제거해 `ts_used_hits`에 셉니다. CR·TR은 이 건수에서 제외합니다. `ts_evidence_available`과 `ts_candidate_axes`는 대조할 후보를 찾았는지 여부이며, 내용 일치를 확정하는 값이 아닙니다. 자동 결과는 `ts_corroborated: null`, `corroborated_axes: []`, `requires_source_comparison: true`로 남기고, 원문 합의·TS·후속 CR을 대조한 결과를 따로 기록합니다.
7. **웹 사유 대조** — `web_reinforcement[].gap` 이 전부 조건 ① 또는 ② 로 귀속되는지 확인합니다. 어느 조건에도 붙지 않는 항목은 corpus 내 검색을 웹으로 대체한 것이므로 그 항목을 버리고 corpus 프로브로 돌아갑니다.
8. **verbatim 왕복 확인** — 기록한 `verbatim` 문자열을 해당 `url`의 출처 판본에서 다시 확인합니다. 찾지 못하면 판본 변경·접근 상태·문자열 차이를 확인하고, 원문 일치가 확인될 때까지 해당 인용을 미확인으로 둡니다.
9. **`out_of_corpus` 축 처리 확인** — `layer_axis_map.yaml` 에서 `corpus_membership: not_loaded` 로 선언된 축이 `absent` 로 표기돼 있지 않은지 확인합니다. 이 두 라벨을 바꿔 쓰면 "적재 안 됨"이 "존재하지 않음"으로 읽힙니다.

`study_web.py` CLI는 verdict 변경·출처 격리 실패·웹 근거 입력 거절이 있으면 진단 결과와 gap 목록을 저장한 뒤 종료 코드 1을 반환합니다. 원본 payload 누락·불일치처럼 실행 도중 발생한 오류도 정상 완료로 처리하지 않습니다.

### 저장된 회수로 미확인 항목 다시 도출

회수 결과는 그대로이고 gap 도출 규칙만 개선된 경우에는
`study_web.py --case-id <id> --refresh-gaps --expected-sha256 <검토한 step4_study_web.json의 SHA256>`을 사용합니다.
이 경로는 저장된 Step 1의 축 판정과 Step 4의 선정 축·TR/Tdoc 근거만 읽으며 DB·웹·모델을 호출하지 않습니다.
원문·probe·hit·점수·축 판정은 유지하고 `gaps`·열린 항목 수와 도출 입력 해시만 갱신합니다.
축 판정 불일치, 기존 수납 오류, 새 조건에 맞지 않는 웹 근거 또는 실행 중 입력 변경은 갱신 전에 거절합니다.
이후 Step 6으로 본문·범위·원장을 함께 재생성하고 검증합니다. 이 작업은 새 회수나 표준의 부재를 입증하는 실행이 아닙니다.

## 다음 Step

[`step_5_synthesis.md`](step_5_synthesis.md) — Step 0~4 의 조회 결과를 레이어별 자기완결 기획서로 합성합니다.
