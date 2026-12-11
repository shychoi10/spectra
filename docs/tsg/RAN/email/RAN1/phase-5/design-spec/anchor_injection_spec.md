# E-5 (질의 시점 맥락 주입) — S1 Spec 계약 (RAN1)

> **역할:** 이 문서는 질의 시점 이메일 문맥 주입의 계약입니다. 주입 지점, 역조인, 상태·채널·θ 선별, 결정적 정렬, 원문 조회·기록, tier·인용과 CQ 조건을 정의하며 구현은 해당 절을 참조합니다.
>
> **설계 근거 = 앵커 운영 4동작 ∪ 심의 마이닝 3과업**(합집합). E-5 = **op4**(질의 시점 그래프 유도 맥락
> 동적 주입) = 앵커 운영 headline·닫힌 루프(이중계층 분리→연속 모니터링→질의 시점 주입)의
> 세 번째 축. **op4 계약의 정본 = 본 문서 §1~§6**(주입 지점·시점 · D→E 역추적 조인 · 선별 ·
> 4키 결정적 정렬 · 원본 fetch·retrieval_log 스키마 · source_tier 라벨·인용 스킴)이고, 축
> 수준 위치는 [email_layer_plan.md](../../../email_layer_plan.md) §1·§4 가 정한다.
> 앵커 6필드 SoT =
> [phase-1/design-spec/email_ontology_specs(Email_thread).md](../../phase-1/design-spec/email_ontology_specs%28Email_thread%29.md)
> §6 · `ontology/schema/email-ontology.ttl` L70-92. θ 원료 SoT = E-4
> [phase-4/design-spec/anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §3·§4 +
> `scripts/tsg/RAN/email/RAN1/phase-4/neo4j/05_theta_manifest.py`.
>
> **D 동결 불변식:** 본 계약은 `ontology/schema/tdoc-ontology.ttl`(D 코어)·`ontology/schema/email-ontology.ttl`
> (E 스키마)를 **변경하지 않는다**. E-5는 ANCHORS 엣지와 email chunk payload를 **read-only**로
> 읽어 답변 retrieval_log에 주입할 뿐, 노드·엣지·스키마를 쓰지 않는다(앵커 생성=E-3, 상태
> 전이=E-4 소관; E-5 소관 아님). TTL 변경 0 · KG write 0.

---

## §0. 이 Spec이 확정하는 것 + 설계 근거 정합

### §0.1 S0 입력 → 계약 매핑

| S0 §8 | 계약 절 |
|---|---|
| 1 주입 지점(retrieve 후·합성 전, LLM 신규 0) | §1 |
| 2 선별(easy active-only + hard 의미채널 candidate·θ) | §3 |
| 3 조인(chunkId 형식, payload filter fetch) | §2·§5 |
| 4 θ = E-4 manifest 재사용, 하드코딩 금지 | §3.3 |
| 5 적응 4건 명시 | §0.2 |
| 6 source_tier=semi-official 라벨·D 규범 인용 분리 | §6 |
| 7 게이트 must-fix 4건 | §7 |
| 8 상태전이·앵커생성 안 함(read-only) | §9 |
| 9 S2 확인 대상(θ 산출형식·top-k·recency·스킴) | §12 |
| 10 EP-1 TSG_RAN/RP-WID 비연결 | §10 |

### §0.2 표준 op4 동작 대비 적응 명시 플래그 (숨기지 않음)

표준 op4 동작은 파이프라인·정렬 규칙을 **계약(수식·순서)** 과 **예시(상수·구현 수단)** 로
가른다 — 예시 값은 이식하지 않고 실측으로 도출한다. 본 spec의 적응 4건은 전부 이 범위
안이며, 각각 실측/아키텍처가 강제한 것이다:

| # | 표준 op4 동작 | 본 계약의 적응 | 강제한 실측/구조 | 허용 근거 |
|---|---|---|---|---|
| B1 | step1 = 정형 질의 결과 엔티티 집합 | **D 조회 기록·카탈로그 조회 결과에서 조립한 엔티티 집합** | D층=Neo4j+Qdrant, RDF triplestore 아님(SPARQL 부재) | 예시 수치 비이식 + 스키마 독립 전제(phase-1 spec §0.C) |
| B2 | step2 = `active` 만 선택(+provisional 선택적 포함) | **easy=active-only(stale/retired 제외) + hard 의미채널=candidate·relevance≥θ_approve** | hard active 0건(hard 승격 LLM 인가 대기로 deferred); 엄격 적용 시 message 심의 starvation(S0 §2) | "선택적 포함" 조항의 확장 + 예시 수치 비이식 |
| B3 | step3-4 = 비정형 원본 직접 반환 · LLM 생성 개입 최소 | **원본 청크를 source_tier·chunkId 라벨 부착 인용으로 주입 + grounding/인용 게이트로 결정성·감사 보증** | SPECTRA D 답변=Claude-direct 합성(§0.6); no-LLM 반환 불가 | 환각 방지 지점 이동(구조적→인용검증), 반환 원본성·결정성은 보존 |
| B4 | step3 = 4키 정렬 `state>tier>relevance>recency` | **수식 불변, 퇴화 명시**(tier 균일 semi-official, easy relevance 상수 1.0 → 실효 판별키=state·relevance(hard)·recency) | 코퍼스 tier 단일·easy relevance 상수(S0 §2) | 수식 변경 아님(예시 수치 비이식, 판별키 퇴화만 문서화) |

informal→active 승격 예외는 E-5 소관 아님(E-4 op3). E-5는 relevance/state를
**읽기만** 하고 재산출·전이하지 않는다(재산출은 op2/op3 모니터링 소관).
표준 동작의 예시 수치(가중치 w₁~w₄, state_weight 1.0/0.6/0.2 등)는 절대 이식하지 않는다 —
§4는 4단계 사전식 정렬(가중합 아님)을 채택해 임의 가중치 도입 자체를 회피한다.

---

## §1. 주입 지점·시점 계약

**§1.1 단일 지점.** E-5 주입은 `scripts/capability/answer/answer_pipeline/generate_answer.py`
의 `build_v3_retrieval_log(q, out_path, question_text="")`(현 L101) 안에서, **D retrieve 결과가
v3 log에 조립된 직후 · out_path 기록 직전**에 `_deliberation_context`(hard chunk-tier)·
`_deliberation_threads`(easy thread-tier) 두 형제 블록을 추가하는 형태로만 수행한다(분리 주입 §9.3;
스키마 §5.1·§5.1b). 현재 `generate_answer.py`는 저장된 조회 기록과 카탈로그 조회 결과를
조립하며, `retrieve.py`는 어휘·카탈로그 조회 helper를 제공합니다. E 주입 결과도 이 조립
지점에서 병합합니다.

**§1.2 시점 불변.** 주입은 **질의 시점(query-time)** 전용이다(op4 = query-time).
구축 시 검색 맥락을 미리 넣거나 캐시를 만들어 두지 않는다. 매 질의의 D층 검색 결과에서 출발해 관련 이메일을 역추적한다.
표준 동작의 "동일 질의 반복 시 동일 순서" 결정성은 §4 정렬로 보증(비결정 재랭킹 금지).

**§1.3 LLM 신규 호출 0.** 주입 파이프라인(역추적·θ 필터·정렬·fetch)은 전부 결정론. 신규 LLM
호출을 추가하지 않는다(§1.2·§9). 합성은 기존 §0.6 Claude-direct 경로 그대로 — E-5는 그 경로에
합성에 사용할 입력(_deliberation_context)을 제공할 뿐이다.

**§1.4 비침습.** D 답변 품질 무회귀 — E 앵커 0인 질의는 `_deliberation_context: []`(빈 배열)로
D 단독 답변이 그대로 성립(§11 CQ-5.7). E 주입 실패(Neo4j/Qdrant 미가용)는 D 답변을 막지 않고
해당 블록을 `{"status":"unavailable", ...}`로 표시한다. hard의 Qdrant fetch 실패와
easy의 Neo4j 조회는 독립적으로 처리하며, 직접 채널의 결과도 보존한다. 공통 manifest나
Neo4j 드라이버를 사용할 수 없을 때는 두 역조인 블록에 함께 진단을 남긴다.

---

## §2. D→E 역추적 조인 계약

**§2.1 방향.** op4 는 정형 결과 엔티티 → 앵커 링크 추적. E-5는 D retrieve가 반환한
D 엔티티 집합 각각에 대해 **incoming ANCHORS**를 역추적한다:
`(email:EmailThread|EmailMessage)-[a:ANCHORS]->(d:D엔티티)` 에서 d를 앵커로 a·email을 검색.

**§2.2 D 엔티티 키.** D retrieve 결과에서 앵커 대상이 되는 식별자 = {Tdoc(tdocNumber), Resolution,
TS/TR Section, Spec/Feature entity_URI}. hard 앵커는 EmailMessage→{Tdoc,Resolution,Section},
easy 앵커는 EmailThread→Spec. retrieve 결과에 실재하는 D 노드만 역추적(허구 엔티티 조인 금지).

**§2.3 chunk 조인.** hard 앵커의 `context_chunk_id` == Qdrant `ran1_email_chunks.chunkId`
(형식 `{sha1(threadKey)[:16]}#{sha1(msg_id)[:12]}#{chunkIndex}`, [email_vdb_specs.md](../../phase-2/design-spec/email_vdb_specs.md) §5.1; `fd8c06009edd83c5#5#3` 은 옛 위치 키로 적재된 컬렉션의 실측 예). fetch는 Qdrant point-id가
아니라 **payload `chunkId` filter 매치**로 원본 `text`(+subject·sentDate·senderKey·roundNum)를
찾는다(S0 §3: point-id≠chunkId).

**§2.4 홉 범위.** 표준 동작은 1-홉·N-홉을 모두 허용하나, E-5 RAN1 계약은 **1-홉만**(D 엔티티에 직접
걸린 ANCHORS). N-홉 확장(D 엔티티→관계→인접 D→그 앵커)은 주입 폭증·관련도 희석 위험으로 본
계약에서 제외(향후 단계 결정 영역, §12). 1-홉으로도 표준 동작의 대표 흐름(R1의 앵커 3건 직접
검색) 충족.

---

## §3. 선별 계약 (state · 채널 · θ)

**§3.1 easy 채널(NULL, EmailThread→Spec).** state=`active`만 주입(표준 동작 충실 — "active = 주입
대상"). `stale`·`retired` 제외. relevance는 상수 1.0(§0.2 B4 퇴화).

**§3.2 hard 채널(EmailMessage→D).**
- **의미 3채널(tdoc·resolution·section):** state=`candidate` 허용 + `relevance_score ≥ θ_approve[channel]`
  게이트(§3.3). hard active가 0건인 실측 제약(S0 §2)에서 message-level 심의 맥락을 주입하는 유일 경로
  (§0.2 B2). candidate = "아직 승격 안 된 후보 링크"이므로 주입 맥락에 **잠정 심의(provisional
  deliberation)** 로 라벨(§6.2) — 규범 아님.
- **결정론 3채널(agenda·meeting·cr):** agenda·meeting의 relevance 상수는 0.15–0.18, 후속 cr 채널은 0.000425이며, match_key 기반 구조·인용 연결이다(E-3 spec §4.2).
  **심의 주입에서 제외**(의미 θ_approve로 자연 배제되나 명시적으로 배제 계약). 구조 네비게이션
  용도는 별도 단계 결정 영역(§12).

**§3.3 θ = 데이터-도출, 하드코딩 금지.** θ_approve[channel]는 E-4
`05_theta_manifest.py`가 산출한 **채널별 값을 재사용**한다(재계산·재도출 금지 — E-4가 이미 확정한
분포 기반 임계). 코드에 relevance 임계 리터럴을 직접 지정하지 않는다(§11 CQ-5.2 code-neutrality). manifest는 `logs/tsg/RAN/email/RAN1/phase-4/s3_theta_manifest.json`의
`theta.approve.<channel>.theta`에서 읽는다(S2 확정, [검증 기록 — 현재 이메일 설계·CQ 계약](anchor_injection_spec.md) §7-i).

**§3.4 top-k.** 엔티티당 주입 청크 수 상한 k는 임의 숫자 금지 — incoming ANCHORS fan-out 분포와
context 예산으로 도출(S2 측정, §12-ii). 표준 동작의 "상위 2건"은 예시이므로 이식 금지.
정렬(§4) 후 상위 k만 주입; k 초과분은 drop을 retrieval_log에 명시(§11 CQ-5.5 기록 없는 절단 금지).

---

## §4. 4키 결정적 정렬 계약

**§4.1 사전식 4키(가중합 아님).** 주입 후보를 다음 순서의 사전식(lexicographic) 정렬로 결정적
배열한다(가중합 대안은 임의 가중치 도입이라 미채택, §0.2):

1. **state** — `active` > `candidate`(easy active > hard candidate). retired/stale은 §3에서 이미 배제.
2. **source_tier** — `semi-official` > `informal`(코퍼스 실측 semi-official 단일이라 실효 퇴화, B4).
3. **relevance_score** — 내림차순(hard 의미채널에서 실효; easy는 상수 1.0).
4. **temporal recency** — 최신 우선(§5.1 recency 필드; §12-iii S2 확정).

**§4.2 결정성·재현성.** 질의와 조회 결과, 앵커 데이터, 매니페스트를 고정했을 때 같은 순서로
정렬합니다. 동점은 chunkId 사전순으로 결정하며, 무작위·시간의존 재랭킹을 적용하지 않습니다.

**§4.3 가중치 이식 금지.** 표준 동작의 예시 state_weight(1.0/0.6/0.2)·w₁~w₄ 이식 안 함(§0.2). 사전식 정렬은
가중치 튜닝 자체를 불필요하게 만들어 임의 상수 도입을 원천 차단.

---

## §5. 원본 fetch + retrieval_log 스키마 계약

**§5.1 hard 주입 레코드(`_deliberation_context`, chunk-tier).** hard 의미 3채널(tdoc/resolution/
section) 선별·정렬·top-k 후, 각 주입 청크는 아래 필드를 갖는 레코드로 `_deliberation_context` 배열에
적재된다(전 필드 provenance 실물, §0.6):

| 필드 | 출처 | 역할 |
|---|---|---|
| `deliberation_chunkId` | ANCHORS.context_chunk_id (== ran1_email_chunks.chunkId) | E 인용 키(§6.3) |
| `citation` | `deliberation=<deliberation_chunkId>` 파생 | 답변 부착 인용 토큰(§6.3) |
| `d_entity` | 역추적 앵커 대상 D 식별자(tdocNumber/resolution/section/entity_URI) | "어느 D 결정의 맥락인가" |
| `channel` | ANCHORS.channel (tdoc/resolution/section) | 심의 유형(§6.4 본문 비노출) |
| `source_tier` | ANCHORS.source_tier (semi-official) | 규범-비규범 구분(§6.1) |
| `state` | ANCHORS.state (candidate) | 잠정성 라벨(§6.2) |
| `relevance_score` | ANCHORS.relevance_score (6자리 반올림) | 정렬·투명성(§6.4 본문 비노출) |
| `text` | ran1_email_chunks.text (payload) | 원본 심의 본문(직접 인용, B3) |
| `subject` / `sentDate` / `senderKey` / `roundNum` | ran1_email_chunks payload | 맥락·recency·감사(`roundNum` nullable — 코퍼스 대부분 결측, 조인·정렬 필수 아님; 있으면 회차 감사에만 사용) |
| `provenance` | 조립 상수 | real-hit 출처 라벨(§5.4) |

**§5.1b easy 주입 레코드(`_deliberation_threads`, thread-tier).** easy 채널(EmailThread→Spec,
state=active, channel IS NULL)은 chunk 근거·relevance 랭킹이 없어(B4 퇴화, §0.2) chunk-tier로 승격하지
않고 **별도** `_deliberation_threads` 배열에 스레드-레벨 포인터로 적재된다(§9.3 "분리 주입"). chunk 인용
없음 — 답변엔 "이메일 스레드에서 논의됨"류 산문으로만, 앵커 토큰 미부착(§6.3):

| 필드 | 출처 | 역할 |
|---|---|---|
| `d_entity` | Spec.specNumber | "어느 Spec의 스레드 맥락인가" |
| `channel` | 상수 `"thread"` | easy 스레드-레벨 표식(§6.4 본문 비노출) |
| `state` | ANCHORS.state (active) | 확립된 스레드 연결(§6.2) |
| `source_tier` | ANCHORS.source_tier (semi-official) | 규범-비규범 구분(§6.1) |
| `relevance_score` | 상수 `1.0` (B4 퇴화, §0.2) | 투명성(랭킹 근거 아님; recency 정렬은 §4.1) |
| `threadKey` / `subject` / `latestDate` | EmailThread payload | 스레드 식별·맥락·recency |
| `provenance` | 조립 상수 | Neo4j-only thread-tier 출처 라벨(chunk citation 없음, §5.4) |

**§5.2 recency 원료.** §4.1 4차키(temporal recency)의 필드는 email `sentDate`(payload)다.
S2에서 ANCHORS의 생성 시각 필드가 없음을 측정해 확정했다([검증 기록 — 현재 이메일 설계·CQ 계약](anchor_injection_spec.md) §7-iii).
`temporal_validity`는 상태별 이중 의미론(E-4 S0 §2)이 있으므로 정렬 원료로 사용하지 않는다.

**§5.3 위치·walk 가능성.** `_deliberation_context`·`_deliberation_threads`는 v3 log의 최상위 형제
블록으로 둔다. hard `_deliberation_context`의 `deliberation_chunkId`는 **반드시 grounding walk 대상에
포함**되도록 §7.2를 함께 이행한다(형제로만 두고 walk 미포함이면 오탐). easy `_deliberation_threads`는
chunk 인용이 없어 walk 대상 아님(스레드-레벨 포인터 — 답변 본문에 앵커 토큰 미부착, §6.3).

**§5.4 real-hit 불변식(§0.6).** hard `_deliberation_context`의 모든 레코드는 실제 Neo4j 역추적 + 실제
Qdrant payload fetch 산물이어야 한다 — payload 없는 chunkId는 주입 금지·drop(위조 X). docx/zipfile/grep
결과를 수작업으로 조합한 흔적 0, `deliberation_chunkId`·channel·relevance 실물 존재. easy `_deliberation_threads`는 chunk
fetch 없이 Neo4j 역추적(EmailThread→Spec active) 산물이어야 한다 — thread-tier provenance(threadKey·
latestDate) 실물, chunk 위조 여지 자체 없음. E 주입이 있는 답변의 retrieval_log는 이 provenance로 §0.6
게이트를 통과해야 한다(hard=Qdrant score-bearing hit, easy=Neo4j reverse-join).

원본 fetch는 요청 ID를 중복 제거하고 `next_page_offset`을 따라 모든 페이지를 읽는다.
동일 `chunkId`의 payload가 서로 다르거나 원문이 비어 있거나 식별자가 일치하지 않으면
hard 블록에 `unavailable` 진단을 남긴다. 실제로 검색되지 않은 ID는 기존 계약대로
drop하고 누락 목록에 기록한다. 원문 문자열은 공백을 포함한 원형으로 보존한다.
hard/easy 조립은 CQ-5.3에 명시한 티어를 검사한다. 이 검사는 인용 대상의 식별·원문·티어
계약을 확인하며, 원문이 답변의 개별 해석을 지지하는지는 합성·내용 검수에서 대조한다.

---

## §6. source_tier 라벨링 + 인용 스킴 계약

**§6.1 규범-비규범 물리 분리.** E 심의 맥락은 **절대 규범(normative)으로 제시하지 않는다**.
source_tier=semi-official(email)은 D의 TS/TR/CR 규범 인용과 성격이 다르다(source_tier 차등 계약, §6).
답변은 D 결정("무엇")과 E 심의("왜/배경")를 명시적으로 구분해 제시한다(op4 step4 = "무엇+왜"). E를 "결정되었다"로 서술 금지 — "심의/논의 배경"으로만.

**§6.2 잠정성 라벨.** hard candidate 앵커 = 아직 승격 안 된 후보 링크 → 주입 시 **잠정 심의**로
라벨(state 필드 노출). easy active만 확립된 스레드-레벨 연결. asker에게 링크 확실성을 투명 제공.

**§6.3 별도 인용 스킴.** hard `_deliberation_context` 청크 인용은 **`deliberation=<chunkId>`** 스킴 전용
(D 규범 청크 인용 `chunkId=<...>`와 물리 분리). 이유: (a) email chunkId는 `#` 포함이라 기존
`chunkId=([A-Za-z0-9._\-]+)` 정규식(#미포함)에 안 잡힘 (b) 스킴 분리로 D 규범 인용과 E 심의 인용의
grounding·audit 경로를 독립 검증(§7.2·§7.3). `deliberation=` 값 형식 = chunkId 원형
(`{sha1(threadKey)[:16]}#{sha1(msg_id)[:12]}#{chunkIndex}`). easy `_deliberation_threads`는 chunk가 없어 **인용 토큰을 부착하지 않는다**
— 스레드-레벨 배경은 산문으로만 제시(앵커 없는 "왜"의 약한 근거; grounding walk·audit round-trip 비대상).

**§6.4 audience separation(§4 상시 적용하는 안전 기준).** 두 블록(`_deliberation_context`·`_deliberation_threads`)의
내부 필드명(channel/state/source_tier/relevance_score)은 답변 본문에 표시하지 않는다 — 답변은
"이메일 심의에서 …가 논의됨(잠정)"처럼 자연어로, hard 근거만 인용 앵커 `deliberation=<chunkId>`로 부착
(easy는 앵커 없이 산문). 내부 스키마 노출은 audit Rule 32c로 차단(§7.3).

---

## §7. 게이트 정합 계약 (must-fix 4건 — doctrine ∧ enforcement 짝)

§0.5(doctrine 변경은 enforcement와 짝) 준수: 아래 4건은 doctrine(문서) 변경과 enforcement(코드
게이트)를 **짝으로** 확정한다. S3는 짝을 함께 구현(한쪽만=회귀).

**§7.1 system_prompt.md E층 맥락 사용 규칙 추가.** `system_prompt.md` L674 앵커
("Document Lifecycle Trace") 근방에 E층 심의 맥락을 사용하는 방법 추가: (a) _deliberation_context가 무엇인가
(D 결정의 "왜/배경", email 원본) (b) source_tier=semi-official≠규범(§6.1) (c) 인용 스킴
`deliberation=<chunkId>`(§6.3) (d) "무엇(D)/왜(E)" 분리 제시(§6.1) (e) candidate=잠정 라벨(§6.2)
(f) E 앵커 부재 시 D 단독 답변(허구 E 생성 금지).

**§7.2 grounding validator E-인지(enforcement).** `generate_answer.py`:
- `post_validate`(L291-302): validate_grounding에 넘기는 log에 **v2_base + _deliberation_context**를
  포함(현재 v2_base만 → E 인용 오탐). `_deliberation_context`의 chunkId를 retrieved 집합에 합류.
- `validate_grounding`(L186): 답변의 `deliberation=<chunkId>` 인용을 별도 추출해, `_deliberation_context`
  에 실재하지 않는 chunkId는 `missing_deliberation_ids`로 플래그(주입 안 된 email 청크 인용=오류).
  기존 `chunkId=`(D 규범) 경로는 불변(스킴 분리, §6.3).

**§7.3 audit_answer.py E-게이트 신설(enforcement, doctrine 짝).** §0.5 짝으로:
- E 인용이 주입된 청크로 해소되는가(§7.2와 동형, audit-측 재검).
- E 맥락이 규범으로 인용되지 않았는가(§6.1: "결정" 서술에 deliberation= 근거 단독 부착 금지).
- 주입 시 source_tier 라벨 실재·"official" 표기 부재(email은 semi-official만).
- code-neutrality: 새 게이트가 특정 리터럴(θ 값·채널명 하드코딩)에 teaching-to-the-test 하지 않도록
  ban-list는 데이터 구동(§0.5 일반화 원칙, `_TTT_BAN_CONTEXT_ANCHORS` 계열 가드와 정합).

**§7.4 §0.6 real-hit 게이트(enforcement).** E 주입이 있는 답변의 retrieval_log이 실제 Neo4j+Qdrant
provenance(§5.4)를 담는지 검증. docx/grep/zipfile 흔적·chunkId 부재·relevance 부재면 "SPECTRA 답변"
라벨 거부. semantic probe 증거(hard 의미채널 relevance score-bearing hits)로 §0.6 게이트 충족.

---

## §8. 우선순위 → S3 구현 순서 (앵커 운영 축5 = op4)

앵커 운영 축5("질의 시점 앵커 추적 동적 주입")를 최소 폐루프로 세우는 순서. 각 단계는 그
자체로 검증 가능(부분 구현도 D 답변 무회귀, §1.4):

1. **역추적 조인(§2)** — D retrieve 결과 → incoming ANCHORS 1-홉 → context_chunk_id 집합. (조인
   무결성 CQ-5.1 선통과)
2. **선별·θ(§3)** — easy active + hard 의미채널 candidate·relevance≥θ_approve(manifest 재사용).
   (θ 하드코딩 부재 CQ-5.2)
3. **정렬·top-k(§4·§3.4)** — 4키 사전식 결정 정렬 + fan-out 도출 k. (결정성 CQ-5.5)
4. **fetch·주입(§5)** — chunkId payload filter fetch → `_deliberation_context` 적재. (real-hit CQ-5.6)
5. **인용 스킴·grounding(§6.3·§7.2)** — `deliberation=` 추출 + walk 포함. (round-trip CQ-5.4)
6. **doctrine·audit 짝(§7.1·§7.3)** — system_prompt 섹션 + audit E-게이트. (§0.6 CQ-5.6·규범분리 CQ-5.3)

1→2→3→4가 데이터 경로, 5→6이 게이트 경로. 게이트(5-6) 없이 4까지만 있으면 E 인용이 오탐되므로
S4 게이트 통과 전 5-6 필수.

---

## §9. LLM 0 · 상태 불변 · 결정 영역 경계

**§9.1 LLM 신규 호출 0.** E-5 주입 파이프라인(역추적·필터·정렬·fetch)은 전량 결정론. 신규 LLM
호출 금지(§1.3). 합성은 기존 §0.6 Claude-direct(자동 OpenRouter/gemini 금지, §1.2). 임베딩 재계산
없음(저장된 relevance·벡터 read-only 사용).

**§9.2 상태·앵커 불변.** E-5는 ANCHORS.state를 **읽기만** 한다 — 전이(candidate→active 등)·생성·
relevance 재산출은 E-3(생성)·E-4(전이·재산출) 소관이며 E-5가 수행하지 않는다(op4 는 "생성·조회·
정렬만"). candidate hard 앵커를 주입에 쓰되 그 승격은 별개(LLM 인가 대기, 미착수).

<a id="e5-change-review"></a>

**§9.3 현행 기술 판단과 당시 결정 기록.** 후속 기술 검토는 [AGENTS.md §3.1](../../../../../../../AGENTS.md)의 위임에 따라 원문·Spec·실측, 영향 범위와 실행·반례·회귀 근거를 대조해 판단한다. 아래 목록은 당시 사용자 보고 대상으로 분류한 기록이다. 이 안내는 기존 θ·cap·상태 범위나 당시 측정·승인 결과를 변경하지 않는다:
- N-홉 확장 도입(§2.4 현재 1-홉) · 결정 2채널(agenda/meeting) 구조 네비게이션 활용(§3.2) · 가중합
  점수(§4 현재 사전식) 채택 · candidate 외 provisional/기타 state 주입 확대.
- **top-k 예산 정책(해소).** 사용자 결정 "분리 주입" — hard(`_deliberation_context`, chunk-tier,
  global_topk p99)와 easy(`_deliberation_threads`, thread-tier, per-Spec p50 cap)를 **물리 분리**해
  예산 상호 잠식(crowd-out) 0. 각 캡은 데이터 도출(하드코딩 0, §3.4·CQ-5.2); 캡 수치 조정은 T1 튜너블.
- 🟢 Claude 소관: 조인·필터·정렬·fetch 코드 구현, θ manifest 로더, retrieval_log 스키마 필드,
  게이트 코드, 버그픽스(결과=본 spec 일치).

---

## §10. D-TTL 동결 · E-온톨로지 경계 · EP-1

**§10.1 D 코어 동결.** `ontology/schema/tdoc-ontology.ttl` 변경 0. E-5는 D 노드·엣지·스키마를 읽기만.

**§10.2 E-온톨로지 경계.** `ontology/schema/email-ontology.ttl`(E 스키마) 변경 0. E-5는 ANCHORS 엣지
*속성*(state·source_tier·relevance·channel·context_chunk_id)과 email chunk payload를 read-only
조회한다. 클래스·프로퍼티 추가 없음. 앵커 엣지 운영 속성은 phase-1 spec §6.4 경계(운영 검증, SHACL
아님) 안 → TTL 변경 0.

**§10.3 EP-1.** TSG_RAN Plenary(RP-WID) 미수집(영구 결정) — E-5는 RP-WID 앵커를 주입하지 않으며
RAN1 코퍼스 전용. TSG_RAN 연결 비대상.

---

## §11. S4 CQ 설계 (100% PASS 게이트 — blocking)

E-5 S4는 아래 CQ 전건 PASS 전 다음 단계(E-6) 진입 금지(FAIL 합리화·결과파일 없는 PASS 금지). 각
CQ는 라이브 DB/실행 산물로 검증(LLM verdict 아님).

| CQ | 검증 대상 | PASS 기준 | 계약 절 |
|---|---|---|---|
| CQ-5.1 | 역추적 조인 무결성 | 앵커 보유 D 엔티티 표본에 대해 주입 집합 = 필터(state·relevance≥θ) 만족 앵커 정확 일치(초과·누락 0) | §2·§3 |
| CQ-5.2 | θ 비하드코딩 | 주입 θ 값 == E-4 manifest θ_approve[channel]; 코드에 relevance 임계 리터럴 부재(AST/grep) | §3.3 |
| CQ-5.3 | 규범-비규범 분리 | 주입 청크 전건 source_tier∈{semi-official,informal}, "official" 0; 답변에서 E가 규범 인용 채널로 혼입 0 | §6.1 |
| CQ-5.4 | grounding round-trip | 주입 청크를 `deliberation=`로 인용한 답변 = hallucination 오탐 0; 미주입 email chunkId 인용 = 정탐 플래그 | §7.2·§6.3 |
| CQ-5.5 | 결정성·기록 없는 절단 없음 | 동일 질의 2회 → `_deliberation_context`·`_deliberation_threads` 순서 동일; top-k drop 건수 log 명시 | §4·§3.4 |
| CQ-5.6 | §0.6 real-hit | hard `_deliberation_context`=실 Qdrant score-bearing hit(`deliberation_chunkId`·channel·relevance), easy `_deliberation_threads`=실 Neo4j reverse-join(threadKey·latestDate); docx/grep/zipfile 흔적 0 | §5.4·§7.4 |
| CQ-5.7 | empty/degrade 안전 | 앵커 0 엔티티 → 두 블록 `[]`로 D 단독 답변 성립(크래시·허구 E 0); 인프라 미가용 → unavailable degrade | §1.4 |

측정 기록과 각 CQ 결과 파일 경로는 해당 PC의 로컬 실행 기록에 남깁니다. CQ 실행기는 이 절의 판정 조건과 현재 검증 모듈을 따릅니다.

---

## §12. S2 준비 + 설계 결정 해소

아래는 S1에서 S2로 넘긴 검증 항목이다. [S2 검증 기록 — 현재 이메일 설계·CQ 계약](anchor_injection_spec.md) §7에서 전부 해소했으며, 확정 결과는 본 문서 Changelog 1.0.1에도 기록했다:

- **(i) θ manifest 산출 형식.** `05_theta_manifest.py`가 θ_approve[channel]를 machine-readable
  (JSON 등)로 산출하는지·경로 확인(S0 §7 미측정). report-only면 S3가 θ export 선행(§3.3, 리터럴
  금지).
- **(ii) top-k 도출.** incoming ANCHORS fan-out 분포(D 엔티티당 앵커 차수) 측정 → context 예산과
  결합해 k 도출(§3.4, 임의 숫자 금지). 표준 동작의 "상위 2건" 이식 금지.
- **(iii) recency 필드.** §4.1 4차키 = email sentDate vs ANCHORS 생성시점(corr_*/run_ts) 택일
  (§5.2; temporal_validity 이중 의미론 회피).
- **(iv) 채널→θ_approve 매핑 확정.** 의미 3채널(tdoc/resolution/section) 각 θ_approve 값이 manifest에
  실재하는지·결정 2채널 배제가 θ로 자연 성립하는지 재확인(§3.2).
- **(v) 인용 스킴 최종.** `deliberation=<chunkId>`(권고) vs chunkId 정규식 `#` 확장 택일 확정(§6.3).
  권고 = 별도 스킴(D/E 검증 경로 독립).
- **(vi) 게이트 삽입 좌표.** system_prompt.md 정확한 삽입 지점(L674 근방) · audit_answer.py 신규
  체크 함수 배치 · post_validate walk 병합 지점(L302) 재확인(§7).

검토한 계약 조건·근거·적용 범위는 각 PC의 로컬 검증 기록에 남깁니다.

---

## 변경 이력

현재 사용 조건은 위 계약과 구현을 대조합니다. 변경 내역과 검토 근거는 소스 이력 및 각 PC의 로컬 기록에서 관리합니다.
