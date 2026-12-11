# E-5 (질의 시점 맥락 주입) — S6 직접-질문→E 채널 Spec 계약 (RAN1)

설치·운영은 [E5 README](../README.md)의 로컬 인코더와 해당 실행 매니페스트를 기준으로 합니다. 아래 §7.1의 θ_E=0.558519·rank 3/106은 이관 전 공간에서 얻은 예시 기록입니다. 점수 문턱과 순위는 임베딩 공간·입력별로 다시 산출하며, 해당 예시의 품질 라벨을 다른 실행에 그대로 적용하지 않습니다.

> **역할:** 본 문서 = E-5 사이클 **S6(직접-질문→E 의미 주입 채널)** 의 기준 계약.
> [anchor_injection_spec.md](anchor_injection_spec.md)(S1, hard/easy 주입 계약, CQ-5.1~5.7 닫힘)에
> **덧붙는(additive) 채널**을 확정한다 — S1~S5의 닫힌 hard/easy 검증을 **건드리지 않는다**(추가만,
> 대체 아님). 본 계약은 (a) 채널 지점·시점 (b) **E⊥D 불변식** (c) 임베딩 경로(로컬 bge-m3, §1.2)
> (d) θ_E 게이트(answer-agnostic 데이터-도출) (e) limit safety-cap (f) 주입 레코드·retrieval_log
> 스키마 (g) 검증(EX2 clean / EX1 marginal, 실측·과대주장 금지) (h) LLM 경계·결정 영역
> (i) S6 CQ 게이트 (j) degrade 안전을 확정한다. 구현(deliberation_context.py `_deliberation_direct`
> tier)은 이 계약을 `# Spec §X.Y`로 참조.
>
> **동기(왜 이 채널이 필요한가).** 기존 hard/easy 주입(S1 §2~§3)은 D(Neo4j) 엔티티에서 ANCHORS
> **역조인**으로 E(이메일 청크)를 찾는다. 따라서 E 검색 recall ⊆ **질문→D 엔티티 검색** recall:
> 자연어 질문이 정답을 앵커링한 D 엔티티에 상류에서 도달하지 못하면, 그 D 엔티티에 걸린 정답
> 이메일도 검색 불가하다(직교 D-검색의 상류 한계, [step5_examples_verification.md](../step5_examples_verification.md)
> 실측). 본 채널은 질문을 **직접 임베딩**해 E corpus(`ran1_email_chunks`)를 벡터검색 →
> 점수 게이트 θ_E 로 심의 청크를 주입한다(**D 엔티티 경유 없음**). 이로써 정답 이메일이 정답
> D 엔티티 도달 여부와 **무관하게** 질문에서 직접 도달 가능해진다.
>
> **E⊥D 불변식(본 트랙의 지배 철학, 반드시 고수·명시).** E 계층과 D 계층은 **구조적으로 독립**
> 이며, 유일한 교차 타입은 **ANCHORS 엣지**다(E⊥D). 본 채널은 이 불변식을 **보존하고 나아가
> E의 D-독립성을 입증**한다: 새 구조 조인 **0**(ANCHORS 여전히 유일 교차), 채널은 D를 전혀
> 읽지·쓰지 않으며(순수 E-side Qdrant 벡터검색), 질문→E 검색이 **D 없이** 성립한다. 채널은
> 그래프에 노드·엣지·프로퍼티를 만들지 않는다(검색 시 조회만 수행).
>
> **동결 불변식.** `ontology/schema/tdoc-ontology.ttl`(D 코어)·`ontology/schema/email-ontology.ttl`(E 스키마)
> 변경 **0**. 채널은 `ran1_email_chunks` payload/벡터를 **read-only**로 읽어 답변 retrieval_log에
> 주입할 뿐, 노드·엣지·스키마를 쓰지 않는다. TTL 변경 0 · KG write 0.

---

## §0. 이 Spec이 확정하는 것 + 계승

### §0.1 계승 관계

| 원료 | SoT | 본 계약에서의 역할 |
|---|---|---|
| θ 도출 규율(실측 분포 유도, 임의 임계 금지) | E-4 `05_theta_manifest.py` + [anchor_health_spec.md](../../phase-4/design-spec/anchor_health_spec.md) §3·§4 | θ_E 를 answer-agnostic null 분포 p99 로 도출(§4) |
| limit_cap 원료 | s3_injection_manifest.json (실행 후 생성·배포 제외: `logs/tsg/RAN/email/RAN1/phase-5/s3_injection_manifest.json`)`#hard.global_topk_p99` | safety-cap 재사용(§5, 별도 임의값 신설 X) |
| 임베딩 경로 | `scripts/capability/answer/answer_pipeline/board_semantic_probe.py` (`load_env`·`embed`) | 질문 임베딩(§3, 로컬 bge-m3) |
| 검색 결과를 전달하는 함수 | `deliberation_context.py` `build_deliberation_context(v3_log, question_text)` | `question_text`를 처음 사용하는 곳은 본 채널(§1) |
| 산출 매니페스트 | s6_direct_channel_manifest.json (실행 후 생성·배포 제외: `logs/tsg/RAN/email/RAN1/phase-5/s6_direct_channel_manifest.json`) | θ_E·limit_cap·검증 SoT(코드 리터럴 0, 여기서 로드) |
| verbatim 프로브 | direct_channel_probes.json (실행 후 생성·배포 제외: `logs/tsg/RAN/email/RAN1/phase-5/verification/direct_channel_probes.json`) | 동기 예시 2건 질문·정답 청크(θ_E 도출 미사용, 검증 전용) |

### §0.2 S1(hard/easy)과의 관계 — additive, 비파괴

본 채널은 S1 계약의 hard(`_deliberation_context`)·easy(`_deliberation_threads`) 두 티어에 **세 번째
독립 티어** `_deliberation_direct`를 더한다. 세 티어는 **예산 상호 잠식 0**(각기 독립 캡). S1 S4 게이트
CQ-5.1~5.7의 최초 통과는 당시 S1 실행 기록이다. 이후 공통 주입 코드의 정확성 보완은 해당 계약과 회귀시험으로 다시 확인한다. E⊥D 관점:
hard 는 D→E 역조인(ANCHORS 조회), 본 채널은 질문→E 직접 — 둘 다 새 구조 조인을 만들지 않는다.

---

## §1. 채널 지점·시점 계약

**§1.1 주입 지점.** `build_deliberation_context(v3_log, question_text)`(generate_answer.py
`build_v3_retrieval_log`가 호출) 내부에서 D manifest 로드와 hard/easy 조립에 **앞서** `_deliberation_direct`
티어를 산출해 반환 dict 에 추가한다. direct 결과는 D 엔티티가 비어 있거나 D 조립이 실패하는 경우에도 독립적으로 유지한다. 신규 반환 키는 generate_answer.py 로 자동 전파(별도 배선 불요).

**§1.2 시점.** retrieve 후·합성 전(hard/easy 와 동일 단계). 답변 합성(§0.6 Claude-direct)은
`_deliberation_direct`를 hard/easy 와 나란히 활용한다.

**§1.3 입력.** `question_text`(verbatim 자연어 질문). 빈 문자열이면 채널 비활성(빈 배열 반환) —
D 단독·hard/easy 로 답변 성립(§10 degrade).

---

## §2. E⊥D 계약 (핵심)

**§2.1 구조 조인 0.** 본 채널은 E와 D 사이에 새 그래프 조인을 만들지 않는다. ANCHORS 엣지가
E×D 유일 교차로 유지된다. 채널의 검색 경로는 `질문 → 임베딩 → Qdrant(ran1_email_chunks) 벡터검색
→ 청크`이며 **D(Neo4j) 노드·엣지·Cypher 를 전혀 경유하지 않는다**.

**§2.2 D-독립 검색 입증.** hard 채널이 "질문→D 엔티티→ANCHORS→E"인 반면 본 채널은 "질문→E"이므로,
정답 이메일이 정답 D 엔티티 검색 여부와 **독립**으로 도달 가능함을 보인다 = E의 D-독립성 입증.
이는 E⊥D 를 약화하는 것이 아니라 **드러낸다**(E가 D 없이 질의 가능).

**§2.3 D 미기록.** 채널은 D·E 어느 그래프에도 쓰지 않는다(검색 시 조회만 수행). ANCHORS.state·
relevance 재산출·전이 없음(E-3 생성·E-4 전이 소관과 무관).

---

## §3. 임베딩 계약 (로컬 bge-m3)

**§3.1 임베딩 1회/질문.** `board_semantic_probe.load_env()` 선행 후 `embed(question_text)`로
질문당 정확히 **1회** 임베딩(로컬 `BAAI/bge-m3`, 1024-dim). AGENTS.md **§1.2 — 임베딩은
로컬 전용**이다. 이 채널의 chat/합성 LLM 호출은 **0** 이다(답 합성은 §0.6 의 답변 파이프라인이 맡는다).

**§3.2 재현 조건.** 같은 인코더·매니페스트·코퍼스·인덱스를 고정해 비교한다. `_EMBED_CACHE`는 프로세스 안에서 인코더 키와 질문별 벡터를 재사용한다. 반환된 유효 hit는 score 내림차순·chunkId 오름차순으로 정렬한다. 캐시와 정렬만으로 인덱스 변경이나 검색 경계의 동점 후보까지 동일하게 검색된다고 보장하지는 않는다.

---

## §4. θ_E 게이트 계약 (answer-agnostic 데이터-도출)

**§4.1 θ_E 정의.** θ_E = **answer-agnostic null 분포**(질문 × 무작위 non-answer 청크 코사인)의
**p99**. 고정된 질문×청크 표본에서 관측한 상위 1% 분위수다. CQ는 같은 표본의 θ_E 이상 점수 비율을 1% 상한과 대조한다. 전체 코퍼스·미래 질문의 FPR 추정은 별도 독립 표본을 사용한다.

**§4.2 answer-agnostic 규율(teaching-to-the-test 금지).** θ_E 는 정답 청크 점수를 **보기 전에**
고정된 규칙(null p99)으로 결정한다. 정답 청크는 null 표본에서 **제외**되며(도출 오염 0), 정답 점수는
분리된 '검증'(§7)에만 쓰인다(임계 튜닝에 미사용). null 표본은 결정적 scroll(포인트 id 순, RNG 무관)로
수집해 재현 가능.

**§4.3 하드코딩 금지.** θ_E 값은 s6_direct_channel_manifest.json (실행 후 생성·배포 제외: `logs/tsg/RAN/email/RAN1/phase-5/s6_direct_channel_manifest.json`)`#theta_E.value`
에서 **로드**한다(코드에 float 임계 리터럴 금지 — §9 CQ-5.9 code-neutrality AST 가드). 도출 스크립트 =
[01_direct_channel_theta.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-5/qdrant/01_direct_channel_theta.py).
값 재계산·재도출은 매니페스트 갱신 경로로만(코드 상수화 금지).

**§4.4 게이트 적용.** Qdrant `/points/query`에 `score_threshold = θ_E` 를 실어 θ_E 미만 청크는
검색 자체에서 배제(1차 선별자 = θ_E).

---

## §5. limit safety-cap 계약

**§5.1 값·출처.** `limit_cap` = D-side s3_injection_manifest.json (실행 후 생성·배포 제외: `logs/tsg/RAN/email/RAN1/phase-5/s3_injection_manifest.json`)`#hard.global_topk_p99`
재사용(별도 임의값 신설 X). 이 값은 D-side ANCHORS fan-out 분포 p99 로 이미 확정된 answer-agnostic
값이다(정답을 포함하도록 역산한 값 아님).

**§5.2 맥락 입력량 상한.** θ_E(§4.4)로 먼저 청크를 선별하고, limit_cap으로 과도한 맥락 입력을 제한한다. θ_E를 통과한 청크 수가 limit_cap을 초과하면 상위 limit_cap개만 입력한다. 이때 실제로 적용되는 최저 유사도 점수는 `effective_floor = rank=limit_cap 청크 점수`다.

**§5.3 하드코딩 금지.** limit_cap 도 매니페스트에서 로드(§4.3 동일 규율).

---

## §6. 주입 레코드 + retrieval_log 스키마

**§6.1 `_deliberation_direct` 배열.** θ_E·limit_cap 통과 청크는 아래 필드 레코드로
`_deliberation_direct`에 적재(전 필드 provenance 실물, §0.6 real-hit):

| 필드 | 값 | 근거 |
|---|---|---|
| `direct_chunkId` | Qdrant hit payload `chunkId`(`<sha1(threadKey)[:16]>#<sha1(msg_id)[:12]>#<chunkIndex>`, [email_vdb_specs.md](../../phase-2/design-spec/email_vdb_specs.md) §5.1) | 실 Qdrant hit |
| `score` | 코사인 유사도(질문 임베딩 × 청크 벡터) | score-bearing hit(§0.6) |
| `channel` | `"direct_question"` (고정) | 채널 식별 |
| `source_tier` | `"semi-official"` (이메일 심의 = 규범 아님) | S1 §6 계승 |
| `text` | 청크 본문(payload) | 원본성 보존 |

**§6.2 인용 형식.** 답변에서 본 채널 청크 인용 = `direct=<chunkId>`(hard 의 `deliberation=<chunkId>`
와 **별도 형식** → D/E/직접 검증 경로 독립). source_tier=semi-official 라벨로 규범 인용과 분리(§0.6
audience separation).

**§6.3 검색 범위 기록.** `_deliberation_meta.direct`에 `theta_E`·`limit_cap`·`injected`·`cap_binds`·`effective_floor`를 기록한다. `cap_binds`는 반환 point 수가 cap 이상인 경우의 절단 가능성 표지다. 이 응답만으로 cap 밖이나 θ_E 미달의 전체 청크 수를 계산할 수 없으므로 정확한 제외 건수로 해석하지 않는다.

**§6.4 정렬·원문 계약.** 수신한 유효 청크는 score DESC, tie-break chunkId 사전순으로 정렬한다(재현 조건은 §3.2). chunkId와 본문은 비어 있지 않은 문자열이어야 하며 본문을 그대로 보존한다. 동일 ID·동일 payload는 한 청크로 합쳐 최고 점수를 보존하고, 동일 ID의 payload 충돌이나 잘못된 응답 구조·빈 본문은 채널 unavailable로 처리한다. 이 검사는 원문의 의미적 지지 여부와 구분한다.

---

## §7. 검증 (answer-agnostic) — EX2 clean / EX1 marginal

> 🔴 과대주장 금지(§0.8·§2.2). 아래는 **실측 결과**이며 두 예시를 균질하게 "해결"이라 뭉뚱그리지
> 않는다. "resolvable"의 정확한 의미 = **정답 청크가 주입 집합(상위 limit_cap)에 존재** = 질문에서
> 직접 도달 가능. LLM 합성이 그 청크를 실제로 활용해 정답을 산출하는지는 별개 문제이며 본 계약이
> 보증하지 않는다.

**§7.1 실측**(매니페스트 SoT, θ_E=0.558519·limit_cap=128 — 값은 재현 실행마다 매니페스트 참조):

| 예시 | 정답 코사인 | rank | θ_E 통과 수 | 실효 바닥(rank-cap 점수) | cap 구속 | 품질 |
|---|---|---|---|---|---|---|
| **EX2** (DMRS type B / lte-CRS-ToMatchAround / MBSFN) | 0.645698 | **3**/128 | 231 | 0.572706 | 예 | **clean** |
| **EX1** (UL CA cross-numerology RAR timing) | 0.641211 | **106**/128 | **>2048** | 0.637177 | 예 | **marginal** |

**§7.2 해석(정직).**
- **EX2 = clean.** 정답 청크가 rank 3/128 로 주입 집합 상위에 위치. 청크 본문이 질문을 직접 해소
  (비 MBSFN 서브프레임을 포함하는 적용 범위와 DMRS type B 관련 조건의 설명).
  D-side 역조인이 도달하지 못하던 관련 근거를 직접 채널로 확인한 사례입니다.
- **EX1 = marginal.** 정답 청크가 rank 106/128 로 주입 집합에 **존재하나 하위**. θ_E 통과 청크가
  **2048개 초과**(cap 128 이 강하게 구속) 상황에서 정답이 실효 바닥(0.637177)을 근소하게 넘겨
  주입 집합에 포함됨. 청크 본문은 질문에 **인접**(CATT 의 38.213 CR 코멘트 — cross-numerology SCS 결정·
  Tproc,2 PUSCH prep time)하나 n=2/n=3 RAR 슬롯 카운트를 **축자적으로 해소하지는 않음**. 따라서
  "정답 청크 주입됨(도달성 회복)"은 참이나 "선명한 해소"는 아님.

**§7.3 answer-agnostic 확인.** θ_E(null p99)·limit_cap(D-side fan-out p99) **두 게이트 파라미터 모두
정답과 무관하게** 도출됨 → 위 결과는 튜닝이 아닌 실측. 정답 청크는 null 표본에서 제외(도출 오염 0).

**§7.4 요구사항과 측정 결과.** "E-mail layer 없이는 안 되다가 추가되면 가능": D-side 배선만으로는 두 정답 모두
질문에서 미도달 → 직접 채널 배선 시 **EX2 선명히·EX1 한계적으로** 도달. teaching-to-the-test 아님
(§7.3). EX1 의 한계성은 은폐하지 않고 명시(§0.8 categorical over-claim 회피 — 어느 방향으로도 단순화하지
않음: "둘 다 깔끔히 해결"도, "EX1 미해결"도 아닌 실측 그대로).

---

## §8. LLM 경계 · 상태 불변 · 결정 영역

**§8.1 LLM 호출.** 질문당 로컬 임베딩 1회(§1.2)만. chat/합성 신규 호출 0(§3.1). 나머지
파이프라인(벡터검색·게이트·정렬·적재) 전량 결정론.

**§8.2 상태·그래프 불변.** ANCHORS·D·E 그래프 read/write 0(채널은 D를 아예 읽지 않고 E는 Qdrant
payload read-only). KG write 0 · TTL 변경 0.

**§8.3 변경 검토.** 현재 기술 검토는 [E-5 변경 검토 경로](anchor_injection_spec.md#e5-change-review)를 따릅니다.
구현·매니페스트 로더·조회 기록 스키마·CQ 게이트·버그 수정은 이 계약과 대조합니다.
FPR 목표(현재 ≤1%), θ_E 산출 규칙, limit_cap 정책 또는 질문→E를 넘는 새 E×D 연결을
바꿀 때는 근거, 영향 범위와 실행·반례·회귀 결과를 기록하고 해당 검토 절차를 적용합니다.

---

## §9. S6 CQ 설계 (100% PASS 게이트 — blocking)

E-5 S6 는 아래 CQ 전건 PASS 전 채널 활성화 완료로 간주하지 않는다(FAIL 합리화·결과파일 없는 PASS
금지). 각 CQ = 라이브 DB/실행 산물 검증(LLM verdict 아님). **S1 S4 CQ-5.1~5.7 는 불변·불간섭**
(본 게이트는 그와 별개, additive). 게이트 스크립트 =
`scripts/tsg/RAN/email/RAN1/phase-5/validation/02_validate_direct_channel_cq.py`(신규).

| CQ | 검증 대상 | PASS 기준 | 계약 절 |
|---|---|---|---|
| CQ-5.8 | θ_E floor property(answer-agnostic) | null(질문×무작위 non-answer 청크) 재계산 시 p99 == 매니페스트 θ_E(허용 오차 내); 정답 청크 null 표본 제외 확인; FPR≤1% 성립 | §4 |
| CQ-5.9 | code-neutrality + manifest-loaded | 채널 코드에 (0,1) float 임계 리터럴 부재(AST walk); θ_E·limit_cap 이 s6 매니페스트에서 로드됨 | §4.3·§5.3 |
| CQ-5.10 | E⊥D 보존 | 직접 채널 경로에 Neo4j/Cypher/D-엔티티 traversal 0; `ran1_email_chunks`만 read; ANCHORS·그래프 write 0(새 구조 조인 0) | §2 |
| CQ-5.11 | 검증(EX2 clean/EX1 marginal) | EX2 정답 청크 주입 집합(rank≤cap ∧ ≥θ_E) 존재 = clean; EX1 정답 청크 존재하되 marginal(하위 rank) — 두 예시 `_deliberation_direct` 멤버십 실측; 품질 라벨 매니페스트 일치(과대주장 0) | §7 |
| CQ-5.12 | §1.2 불변 + degrade | 질문당 임베딩 1회·chat 0; 로컬 인코더 불가/Qdrant 미가용 → `_deliberation_direct=[]` degrade(크래시·허구 E 0) | §3.1·§10 |

측정 기록 = `step5_measured_results.md`(S5 확장) 또는 신규 결과 파일; 각 CQ 결과 파일 경로 첨부.

---

## §10. degrade 안전

**§10.1 임베딩 불가 degrade.** 로컬 인코더를 실행할 수 없음 → 임베딩 불가 → `_deliberation_direct = []`
(D 단독·hard/easy 로 답변 성립, 크래시 0). Qdrant 미가용(연결 실패) → 동일 degrade + `_deliberation_meta`에
`_deliberation_meta.direct.status = "unavailable"`과 reason을 명시. 매니페스트 부재/파손 → 채널 비활성(허구 θ 금지, 명시적 unavailable).

환경·인코더 초기화와 임베딩 오류도 direct 채널의 unavailable로 기록하고 hard/easy 경로를 계속한다. 실제 진단 필드는 `_deliberation_meta.direct`이며, 빈 질문은 `status="inactive"`로 구분한다.

**§10.2 빈 질문.** `question_text == ""` → 채널 비활성(§1.3). hard/easy 무영향.

**§10.3 허구 금지.** 어떤 degrade 경로도 정답·청크를 지어내지 않는다(빈 배열 + unavailable 라벨만).

---

## Changelog

- **1.0.0** — E-5 S6 직접-질문→E 채널 최초 계약. hard/easy(S1) 위에 `_deliberation_direct` 티어
  additive(비파괴, CQ-5.1~5.7 불변). E⊥D 보존·입증(새 구조 조인 0, 질문→E 가 D 없이 도달, ANCHORS
  유일 교차 유지). θ_E = answer-agnostic null p99(FPR≤1%, 정답 미도출, 매니페스트 로드) · limit_cap =
  D-side global_topk_p99 재사용 · 로컬 임베딩 1회/질문(§1.2)·chat 0 · 검증 EX2 clean(rank 3/128)/
  EX1 marginal(rank 106/128, >2048 경쟁·인접 해소) 실측·과대주장 금지 · S6 CQ 5건(CQ-5.8~5.12) blocking.
  코드·데이터 그래프 변경 0(TTL·KG write 0). 매니페스트 = s6_direct_channel_manifest.json, 도출 =
  01_direct_channel_theta.py, 프로브 = direct_channel_probes.json.
