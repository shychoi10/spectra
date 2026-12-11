# E-5 검증 — 동기 예시 2건 end-to-end 파이프라인 회부

> **출처 — 공간 이관:** 아래의 임베딩 관련 수치·판정은 **이관 전 원격 공간(1536-dim)에서 받은 것**이다.
> 현행 공간은 로컬 `BAAI/bge-m3`(1024-dim)이므로, 재측정은 단계 D 재검증이 맡는다.

이 문서는 단계별 실측 이력을 보존합니다. §3.4의 “현재 배선”과 §4의 D-side 판정은 S6 직접 채널을 더하기 전의 실행을 가리키며, §3.1b는 이후 직접 채널 측정입니다. 당시의 수치·품질 라벨·PASS는 각 입력과 임베딩 공간에 대한 기록으로 읽습니다. 현행 실행 계약은 [E5 README](README.md)와 [직접 채널 계약](design-spec/direct_query_channel_spec.md)을 따릅니다. null 표본에서 계산한 p99와 그 표본의 초과 비율은 전체 코퍼스·미래 질문의 FPR을 보증하지 않으며, 해당 해석에는 독립 표본 검증이 필요합니다.

> **위상**: E-5(질의 시점 심의 맥락 주입) 산출물을, 동기 예시 2건(EX1·EX2)에
> **실제 SPECTRA 답변 생성 파이프라인**(Qdrant 의미검색 + Neo4j, 수작업 합성 0)으로 직접 회부해
> 메일 계층이 두 심의 사례의 근거를 저장하고 문서와 연결하여 답변 입력에 제공하는지 측정한 기록.
>
> **E⊥D 고수(명시)**: E(비정형 심의)와 D(정형)는 **구조적으로 독립**이며 오직 `ANCHORS`
> 앵커 링크(단일 crossing 타입)로만 결합된다. 본 검증은 그 경계 위에서 **두 진입 경로**를 실측한다 —
> (1) **D-엔티티 구동 역-앵커 조인**(hard/easy, [anchor_injection_spec.md](design-spec/anchor_injection_spec.md)):
> E는 질문을 직접 받지 않고 D 검색 결과를 받아 역조인으로만 주입 → E 검색 ⊆ D 검색(D 검색 범위가 상한);
> (2) **직접 질문→E 채널**(S6, [direct_query_channel_spec.md](design-spec/direct_query_channel_spec.md)):
> 질문 임베딩 → Qdrant `ran1_email_chunks` 의미검색만, **D(Neo4j) 미경유**. 새 구조 조인 0 — ANCHORS는
> 여전히 유일 crossing 타입이며, 질문에서 E를 직접 검색하므로 D 검색 범위의 **제약을 받지 않는다**(E⊥D 강화).

## 1. 검증 대상 (동기 예시 2건)

정본 = 아래 표(EX1 · EX2).

| ID | 심의 쟁점 | 정답 심의 스레드(청크) | 앵커 D 엔티티 |
|---|---|---|---|
| **EX1** | UL CA·SCell 상이 TAG에서 PDCCH-order RA의 RAR/PUSCH numerology 정렬(38.213 최신 독해 n=3 vs Tdoc 독해 n=2) | `a9d87f5997377b41#8#0` (CATT — 38.213/38.214 PUSCH Tproc,2 코멘트) | Tdoc `R1-1808380` · Resolution `WA-94-7.1.3.3-002` · Section 38.213 §6.4 |
| **EX2** | Rel-16 PDSCH DMRS type B의 슬롯 전반 증가 — LTE CRS 충돌율 정합(MBSFN 서브프레임 실충돌 여부) | `c7077a53e6dfb836#15#0` (draft CR `[99-NR-NR_unlic-Core-211]` — 7.4.1.1.2 shifting DMRS) | Tdoc `R1-2006862` · Resolution `AGR-99-7.2.2.1.2-012` |

<a id="2-방법-3층-손합성-0--실제-인프라"></a>

## 2. 방법 (3층, 수작업 합성 0 · 실제 인프라)

1. **검증 A — corpus E 실재성**: `ran1_email_chunks` 컬렉션에 대해 **실 임베딩 vector similarity**
   (당시 원격 인코더 `openai/text-embedding-3-small`) 순수 의미검색(keyword filter 없음).
   → 정답 심의 스레드가 상위 검색 결과에 나타나는지.
2. **앵커 연결 실측** — 정답 청크의 `ANCHORS`가 정답 D 엔티티로 연결되고 `channel/state/relevance`가
   hard 역조인 필터(state=candidate ∧ relevance ≥ θ_approve[channel])를 통과하는지.
3. **검증 B — end-to-end**: (B-1) **주입 격리** — 정답 D 엔티티를 수동으로 입력한 v3_log를 실제
   `deliberation_context.build_deliberation_context`에 넣어 역조인이 정답 이메일을 검색 결과로 반환하는지.
   (B-2) **실 파이프라인** — 자연어 질문을 `generate_answer.build_v3_retrieval_log` → D-side
   feature 검색 → 주입까지 그대로 돌려, 배선된 그대로 정답 맥락이 나오는지.

θ_approve(라이브, `s3_injection_manifest.json` `hard.theta_approve`) = tdoc **0.721758** ·
resolution **0.684751** · section **0.861503**.

## 3. 실측 결과

### 3.1 검증 A — corpus E는 두 예시의 정답 심의 근거를 보유 (의미검색 상위)

| 예시 | 청크 | 의미유사도 | 성격 |
|---|---|---|---|
| EX1 | `6fa5e6ee0a6b55c4#80#0` | 0.6721 | 38.213 Clause 9 Rel-16 TP |
| EX1 | `a9d87f5997377b41#8#0` | **0.6678** | **정답 — CATT 38.213/38.214 PUSCH Tproc,2** |
| EX1 | `0171719f825b7655#106#8` | 0.6662 | PDCCH-order PRACH 38.214 |
| EX2 | `5452775cecf74e62#6#0` | 0.6606 | MBSFN shifted DMRS agreement |
| EX2 | `c7077a53e6dfb836#15#0` | **0.6497** | **정답 — draft CR 7.4.1.1.2 shifting DMRS** |
| EX2 | `4a5441ac49fa86bb#23#0` | 0.6481 | two overlapping CRS 패턴 TP |

→ **정답 심의 스레드가 corpus E에 실재하고 앵커돼 있다** (청크·ANCHORS 존재 = 사실).

> **정정 (teaching-to-the-test 제거)**: 위 표의 EX1 `a9d87f5997377b41#8#0` **0.6678**은 정답에만
> 나오는 **38.214** 표기와 문서 편집자에게 후속 처리를 요청하는 표현을 담은 probe(`direct_channel_probes.json` EX2)로 얻은
> 값이다 — corpus 실재성 근거로는 유효하나 **일반 검색 가능성의 근거로는 무효**(질문에 없는 정답
> 어휘 주입). 질문 본문만으로 임베딩하면 이 청크의 실제 유사도는 **0.6412**다. 아래 §3.1a가 정답
> 어휘를 전혀 쓰지 않은 재측정이며, 일반 검색 가능성 판정은 §3.1a를 따른다.

<a id="31a-정답-블라인드-재검증--일반-기전-회수-가능성-teaching-to-the-test-0"></a>
### 3.1a 정답-블라인드 재검증 — 일반 기전 검색 가능성 (teaching-to-the-test 0)

질문 본문에만 있는 용어로 두 종류의 **정답-블라인드** 직접-E probe를 실측: (1) **전체 질문 임베딩**
직접 probe(top-20), (2) **개념분해** probe(질문 용어만 3~4구, Rule 29/30 어휘분해 ≥2). 배경 noise
floor(800 무작위 청크 대 질문 벡터): p50 0.351 · p90 0.4904 · p99 0.5645 · **max 0.6299** · mean 0.334.

| 예시 | 정답 청크 | 전체-질문 직접 probe | 개념분해 probe | 배경 max(0.6299) 대비 | 판정 |
|---|---|---|---|---|---|
| **EX2** | `c7077a53e6dfb836#15#0` | **rank 3 / 0.6457** (top-20) | rank 6 / 0.6174 (P1), rank 9 (P2) | 0.6457 > 0.6299 | ✅ 검색 |
| **EX1** | `a9d87f5997377b41#8#0` | **0.6412 · top-20 밖** (rank20 floor 0.6662) | top-10에 나타나지 않음 (4 probe 전부) | 0.6412 > 0.6299 이나 top-20 밖 | △ top-20 밖(→§3.1b) |

→ **EX2**는 질문 본문만으로(정답 어휘 0) 직접-E 의미검색이 정답 심의를 **top-3**에 올린다 — 일반·재현
가능. **EX1**은 **임의 top-20** 한도 안엔 못 든다(전체질문 0.6412는 noise 위지만 rank 20 밖 = 20+개의
더 높은 무관·인접 청크에 섞임). EX1의 정답과 질문을 연결하려면 **도메인 추론 단계**
("timing slot n" ↔ "PUSCH preparation time Tproc,2")가 필요하므로, 순수 의미검색에서는 정답 청크가 낮은 순위로 검색된다. **단 top-20은
탐색용 임의 한도** — 실제 배선되는 채널의 원칙 게이트(θ_E floor + D-side와 동일한 128 cap)에서는
EX1도 admit된다(§3.1b, marginal). "top-k 밖"을 "검색되지 않음"으로 단정하지 않는다.

**E→D→E 부트스트랩(EX1 구제 시도, 측정)**: EX1 정답-블라인드 probe가 찾은 청크들의 `ANCHORS`를
전수 조회 → 정답 D 엔티티(`R1-1808380`·`WA-94-7.1.3.3-002`) 도달 **0건**. 유일 "매치"는
`dd34cddc81c165d9#51#0`(score 0.5348, 관련대역 미만)의 bare section `6.4` **우연 일치**이며 그 청크
실제 앵커(`AGR-97-7.2.13.2-003`·`R1-1903007`)는 EX1과 무관 → **구제 실패**.

### 3.1b θ_E 최저 점수와 limit_cap 적용 시 두 예시의 근거 청크 선택 결과

§3.1a의 `top-20`은 **탐색용 임의 한도**였다. 실제 배선되는 **직접 질문→E 채널**(S6)은 임의 top-k가
아니라 **데이터-도출 게이트**로 검색 여부를 정한다:

- **θ_E = 0.558519** — 정답-agnostic null 분포의 **p99**(질문 × 무작위 비-정답 청크 cosine, 2질문 ×
  5000청크 = 10000 표본, 정답 청크 배제, point-id 순 결정성 scroll). FPR ≤ 1%. **2예시가 아닌 배경
  분포에서 도출** → teaching-to-the-test 0.
- **limit_cap = 128** — D-side `s3_injection_manifest.json#hard.global_topk_p99`의 재사용(정답-agnostic).
  역할 = 안전 상한(θ_E 가 1차 선택자).
- **품질 라벨** = `unresolved`(θ_E·cap 밖) / `marginal`(rank ≥ ⌊2·cap/3⌋ = 85) / `clean`(그 위).

실 파이프라인 진입점(`generate_answer.build_v3_retrieval_log`, 테스트 픽스처 아님)으로 두 질문을
입력해 `_deliberation_direct` 내 정답 청크 rank 실측:

| 예시 | 정답 청크 | score | θ_E(0.5585) 통과 | measured rank / 128 | 품질 라벨 | admit |
|---|---|---|---|---|---|---|
| **EX2** | `c7077a53e6dfb836#15#0` | 0.645698 | ✅ | **rank 3** | `clean` | ✅ |
| **EX1** | `a9d87f5997377b41#8#0` | 0.641211 | ✅ | **rank 106** | `marginal` | ✅ |

→ **원칙 게이트에서는 두 예시의 정답 심의 청크가 모두 `_deliberation_direct`에 주입된다** — EX2는
`clean`(rank 3, 얕음), EX1은 `marginal`(rank 106, 깊음). §3.1a의 "EX1 top-20 밖"은 **임의 20-cut의
산물**이었고, 실배선 게이트(θ_E + 128 cap)는 EX1을 marginal로 admit한다. θ_E 가 정답-agnostic이므로
**teaching-to-the-test 아님**.

> **정직한 경계(구분 유지)**: "admit/resolvable" = 정답 청크가 **주입 집합에 존재**(rank ≤ cap ∧
> score ≥ θ_E)라는 뜻이지, LLM 이 그 청크에서 **정답을 합성한다**는 보장이 아니다. EX1 `marginal`
> (rank 106, 깊음)은 EX2 `clean`(rank 3)과 **질적으로 다르다** — 라벨을 동질화하지 않는다. EX1
> 질문과 정답을 연결하려면 여전히 도메인 추론 단계가 필요하다는 §3.1a 관찰은 유효하며, marginal 라벨이 바로 그
> 의미검색에서 정답 청크가 낮은 순위로 검색되는 한계를 정직하게 표시한다.

근거 산출물: `s6_direct_channel_manifest.json`(θ_E null 분포·provenance·예시 rank),
`cq_direct_channel_results.json`(CQ-5.8~5.12 blocking gate **5/5 PASS**),
`verification/e2e_direct_channel_result.json`(실 파이프라인 end-to-end rank 실측 · E⊥D 실증).

<a id="32-다리-실측--정답-앵커가-θ_approve를-통과-측정"></a>

### 3.2 앵커 연결 실측 — 정답 앵커가 θ_approve를 통과 (측정)

| 예시·청크 | channel | 대상 D | state | relevance | θ | 판정 |
|---|---|---|---|---|---|---|
| EX2 `c7077a53e6dfb836#15#0` | resolution | AGR-99-7.2.2.1.2-012 | candidate | 0.7180612 | 0.684751 | ✅ PASS |
| EX2 `c7077a53e6dfb836#15#0` | tdoc | R1-2006862 | candidate | 0.7519847 | 0.721758 | ✅ PASS |
| EX1 `a9d87f5997377b41#8#0` | resolution | WA-94-7.1.3.3-002 | candidate | 0.78865653 | 0.684751 | ✅ PASS |
| EX1 `a9d87f5997377b41#8#0` | tdoc | R1-1808380 | candidate | 0.8340799 | 0.721758 | ✅ PASS |
| EX1 `a9d87f5997377b41#8#0` | section | 6.4 | candidate | 0.7364207 | 0.861503 | ✗ FAIL(section만) |

→ **ANCHORS 연결은 유효하다.** 정답 앵커의 tdoc·resolution 채널이 hard 필터를 통과한다
(EX1 section 채널만 θ 미달 — tdoc/resolution 통과로 정답 검색엔 지장 없음).

<a id="33-검증-b-1--주입-격리-정답-d-엔티티를-먹이면-실제-코드가-정답-이메일-표면화"></a>

### 3.3 검증 B-1 — 주입 격리: 정답 D 엔티티를 입력했을 때 정답 이메일이 반환되는지 확인

| 예시 | 입력한 D 엔티티 | hard 주입 | 정답 청크 반환 여부 | meta |
|---|---|---|---|---|
| EX2 | tdoc R1-2006862, resolution AGR-99-7.2.2.1.2-012 | **2** | 둘 다 `c7077a53e6dfb836#15#0` | candidates_after_theta=2 · qdrant_missing=[] |
| EX1 | section 38.213§6.4, tdoc R1-1808380, resolution WA-94-7.1.3.3-002 | **111** | 최상위 = `a9d87f5997377b41#8#0` | candidates_after_theta=334 · kept_after_topk=111 · per_channel_truncated{resolution:223} |

→ **정답 D 엔티티를 주면 실제 `build_deliberation_context`가 두 예시의 정답 이메일을
end-to-end로 검색·인용(`deliberation=<chunkId>`)한다.** 주입 기전은 검증됨.
(EX1은 resolution 채널 fan-out으로 111개 중 정답 1개 = 노이즈 존재 — 정직 명시.)

### 3.4 검증 B-2 — S6 추가 전 자연어 질문의 역조인 측정

| 예시 | D-side 검색 결과 | hard | easy | 결과 |
|---|---|---|---|---|
| EX1 | catalog section_enums=0 → `_extract_d_entities` sections/specs/tdocs/resolutions **전부 0** | [] | [] | E 주입 0 |
| EX2 | 잘못된 feature("Beam Failure Detection/Recovery") 매칭 → sections 15·specs 3(38.213/38.133/38.321)·tdoc 0·resolution 0 | candidates_after_theta **0** | 677후보→54주입 = **전부 무관 RAN1#113-125 Rel-18/19 유지보수 스레드** | 정답 이메일 주입 0 |

→ **현재 배선 그대로는 두 예시 모두 파이프라인이 정답 심의 맥락을 주입하지 못한다.**
원인 = 상류 **D-side 의미검색**이 해석-질문을 정답 D 섹션/Tdoc/Resolution으로 라우팅하지 못함.

<a id="4-판정-두-독해--하나로-뭉개지-않음"></a>

## 4. 판정 (두 독해 — 구분 유지)

- **독해 1 "E-layer 구조가 두 예시의 해소 근거를 보유·연결·주입하는가?" → 예 (측정).**
  corpus 보유(§3.1) + ANCHORS 연결의 θ 통과(§3.2) + 정답 D 엔티티 주입 시 실제 코드가 정답
  이메일 검색(§3.3). **E-5 산출물(주입 기전)은 건전하고 검증됨.**
- **독해 2 "자연어 질문을 D-엔티티 구동 역조인 경로에 던지면 정답 심의 맥락이 나오는가?" → 아니오 (측정).**
  상류 D 검색이 정답 D 엔티티를 못 찾아 역조인 E 주입(`_deliberation_context`/`_deliberation_threads`)이
  비거나(EX1) 무관(EX2)하다(§3.4). **이 한계는 역조인 경로에 국한**되며, 아래 독해 3의 직접 질문→E
  채널(`_deliberation_direct`)은 D 검색 범위의 제약을 받지 않는다.

**아키텍처적 발견**: E 주입은 설계상 **D-엔티티 구동 역조인**([anchor_injection_spec.md](design-spec/anchor_injection_spec.md))이다.
따라서 **이 측정의 역조인 경로에서는 E 검색 recall ⊆ D 검색 recall** — E 검색 범위의 상한은 D 검색 범위다. 병목은
E가 아니라 **직교하는 D-side 의미-검색 recall 한계**다.

- **독해 3 "질문을 D 우회하고 E에 직접 의미검색하면 정답 심의가 나오는가?" → EX2 clean / EX1 marginal, 둘 다 admit (측정, §3.1b).**
  **직접 질문→E 채널**은 D-엔티티 역조인을 거치지 않으므로 위 subset 관계의 **제약을 받지 않는다**(E 검색이 D 검색 범위와
  독립). 배선된 **원칙 게이트**(θ_E=0.5585 floor + limit_cap=128, 둘 다 정답-agnostic)에서 **두 예시의
  정답 심의 청크가 모두 `_deliberation_direct`에 주입**된다 — **EX2 `clean`(rank 3)**, **EX1
  `marginal`(rank 106)**. 현행 D-side가 못 푸는 두 예시를 E-layer가 직접 채널로 실제 찾는 지점.
  **구분 유지**: EX1 marginal(깊음)은 EX2 clean(얕음)과 질적으로 다르며, "admit"은 정답 청크가
  주입 집합에 **존재**한다는 뜻이지 LLM 이 정답을 **합성**한다는 보장이 아니다(§3.1b 정직한 경계).
  §3.1a의 "EX1 top-20 밖"은 **임의 20-cut의 산물**이었고 실배선 게이트가 아니다. 이 채널은 **E⊥D를
  강화한다**(새 구조 조인 0, ANCHORS 여전히 유일 교차 타입; E를 질문에서 직접 진입).

## 5. 결정 (직접 결정 · 근거 기록 — 사용자 위임 없음)

1. **근거 청크 포함 여부를 경로별로 판정한다.** 직접 메일 검색에서는 EX2(rank 3)·EX1(rank 106)의 근거 청크가 모두 포함되었다. D 검색 결과에서 출발하는 역조인의 도달 범위와 최종 답변 합성 여부는 별도 검증 항목이다.
2. **teaching-to-the-test 금지**: domain_vocab을 이 2예시에 맞춰 수동 튜닝하거나 D-retrieval을 억지
   통과시키는 것은 [[feedback_fixes_must_generalize]] 위반 + §0.6 수작업 합성 "SPECTRA가 풀었다" 날조.
   **하지 않는다.**
3. **일반화 가능한 전진 방향 = 직접 질문→E 의미 주입 채널 (배선 완료, S6).** 현행 D-엔티티 구동
   역조인을 보완한다. **데이터-도출 θ_E 게이트**(§3.1 — 임의 임계값 금지)를 갖추되, θ_E는 **2 예시가
   아닌 배경 null 분포에서** 도출한다(정답-agnostic → teaching-to-the-test 아님): **θ_E = 0.558519**
   (질문×무작위 비-정답 청크 cosine 10000표본의 p99, 정답 청크 배제, FPR ≤ 1%), 안전 상한 **limit_cap
   = 128**(D-side `global_topk_p99` 재사용). blocking gate CQ-5.8~5.12 **5/5 PASS**
   (`cq_direct_channel_results.json`), 실 파이프라인 end-to-end 실측
   (`verification/e2e_direct_channel_result.json`).
4. **EX1도 marginal 로 admit — 단 clean 과 동질화하지 않는다.** 원칙 게이트(θ_E floor + 128 cap)에서
   EX1 정답 청크(score 0.641211)는 **rank 106 / 128 = `marginal`** 로 `_deliberation_direct`에 주입되고,
   EX2는 **rank 3 = `clean`**(§3.1b). §3.1a의 "EX1 top-20 밖 → 검색되지 않음"은 **임의 20-cut의 산물**이었고
   실배선 게이트가 아니다. θ_E 가 정답-agnostic이므로 이 admit은 억지 검색이 아니다(정답 어휘 주입·
   2예시 맞춤 θ 없음 → [[feedback_fixes_must_generalize]]·§0.6 위반 아님). **정직한 경계**: EX1
   marginal(rank 106, 깊음)은 EX2 clean(rank 3)과 질적으로 다르고, admit = 정답 청크가 주입 집합에
   **존재**함이지 LLM 이 정답을 **합성**한다는 보장이 아니다. 정답과 질문을 연결하려면 도메인 추론 단계가 필요하다는
   §3.1a 관찰은 유효하며 marginal 라벨이 낮은 검색 순위를 표시한다 — 도메인 추론이 필요한 질문의 검색 개선은 E-7
   F→O 이후로 이연.

<a id="6-재현-실제-인프라-손합성-0"></a>

## 6. 재현 (실제 인프라, 수작업 합성 0)

당시 검증 A/A′는 원격 `openai/text-embedding-3-small`로 `ran1_email_chunks`를 의미검색했고, keyword filter는 사용하지 않았다(`filter null`). 검증 A의 EX1 probe에는 정답에서 유래한 표현이 포함되어 §3.1a의 정답-블라인드 재측정으로 대체했다. A′는 질문 원문 전체의 top-20, 질문 용어만의 3~4구 개념분해 probe, 배경 800청크의 유사도 분포를 각각 측정했다. 이 조건은 과거 수치의 해석에 사용하며, 재실행은 현행 로컬 인코더 정책을 따른다.

현재 역조인 재현은 `generate_answer.build_v3_retrieval_log`와 `deliberation_context.build_deliberation_context`를 사용해 자연어 질문 진입과 D 엔티티를 직접 입력한 주입 격리 경로를 구분한다. 실행 코드의 정본은 [답변 파이프라인 안내](../../../../../../scripts/capability/answer/README.md)에 있다.

- §3.1b 원칙 게이트(직접 질문→E 채널, S6): θ_E null 도출 = `01_direct_channel_theta.py` →
  `s6_direct_channel_manifest.json`(null 분포·provenance·예시 rank). blocking gate =
  `02_validate_direct_channel_cq.py`(CQ-5.8~5.12) → `cq_direct_channel_results.json`(5/5 PASS).
  실 파이프라인 end-to-end rank 실측 → `verification/e2e_direct_channel_result.json`
  (`generate_answer.build_v3_retrieval_log` → `_deliberation_direct`; EX2 rank 3 clean / EX1 rank 106
  marginal; D 미경유 = E⊥D 실증). design-spec = `design-spec/direct_query_channel_spec.md`.

> 인용 수치는 위 산출물의 실측값만. corpus docx 직접 읽기·grep·zipfile 수작업 합성 0(§0.6).
