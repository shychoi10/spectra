# Feature Planning 용어집 — 축·조인·전제의 단일 정의

> 이 문서는 기능 기획의 산출물·코드·처리 절차에 쓰는 용어를 정의합니다(SoT). 두 가지 원칙을 따릅니다.
>
> 1. **표준 용어 우선** — 3GPP 표준이 이미 이름 붙인 개념은 그 이름을 그대로 쓴다. 정의 출처(spec 번호·절)를 붙인다.
> 2. **자체 정의한 용어는 명시한다** — 표준에 없는 개념은 `[SPECTRA-coined]` 마킹을 강제한다. coined 용어를 표준 용어인 척 산출물에 쓰는 것은 AGENTS.md §0.5 위반이다.
>
> 프로그램이 읽는 기준 파일은 [`layer_axis_map.yaml`](layer_axis_map.yaml)이며, 이 문서는 각 용어의 의미를 설명합니다. 두 파일이 다르면 YAML의 선언을 기준으로 확인합니다.

---

## 1. 레이어 축 (layer axis) `[SPECTRA-coined]`

**정의**: feature 요구사항을 회수하는 probe 의 단위. 3GPP 는 "프로토콜 레이어"와 "spec 문서"가 1:1 이 아니므로(38.300 은 레이어가 아니라 Stage-2 전체 기술서), 레이어·spec·WG 를 한 줄로 묶은 회수 단위를 별도로 정의한다. coined 인 것은 **축 묶음 그 자체**이고, 각 축의 이름·spec 은 전부 표준 용어다.

축 목록은 feature 와 무관한 **스윕 전량(universe)** 이다. 각 축에서 확인한 근거 상태는 축 목록을 유지한 채 **verdict**로 표기한다.

| verdict | 뜻 | 요구 근거 |
|---|---|---|
| `recovered` | 회수 근거 있음 | chunkId + score |
| `absent` | corpus 내 검색 조건에 일치하는 근거 없음 | 전수 census `matched/total` **× 프로브 어휘 3갈래 전부** |
| `out_of_corpus` | spec 계열 자체가 미적재 | 컬렉션 부재 실측 |
| `inconclusive` | 3갈래를 소진하지 않음 | 미소진 갈래 명시 (absent 주장 불가) |

아래 LTM 예시의 건수·점수·적재 여부는 개발 당시 측정 기록입니다. 새 케이스는 자신의 자료 범위와 `layer_axis_map.yaml` 선언을 대조해 근거 상태를 기록합니다.

| 축 ID | 표준 개념 | 정본 spec | WG | LTM 실측 소재 |
|---|---|---|---|---|
| `stage2_overall` | Overall description (Stage 2) | 38.300 | RAN2 | `recovered` §9.2.3.5.2 (score 0.6781) |
| `rrc` | RRC (Radio Resource Control) | 38.331 | RAN2 | `recovered` §5.3.5.18.1 (0.7102) |
| `mac` | MAC (Medium Access Control) | 38.321 | RAN2 | `recovered` §6.1.3.75 (0.7101) |
| `phy_procedures` | Physical layer procedures | 38.213 · 38.214 | RAN1 | `recovered` 38.213 §21 (0.5706) |
| `phy_channels` | Physical channels / DCI | 38.211 · 38.212 | RAN1 | `recovered` 38.212 §7.3.1.2.1 — chunk `38.212-Rel-18-7.3.1.2.1-001`, 앵커 `EarlyUL-SyncConfig`, top1 0.6063 (census 2/461) |
| `ue_capability` | UE radio access capability | 38.306 | RAN2 | `recovered` capability 항목 (0.7185) |
| `rrm` | RRM requirements | 38.133 | RAN4 | `recovered` §6.3.1.2 (0.6706) |
| `ng_ran_interfaces` | NG-RAN 노드 간 시그널링 (F1AP·XnAP) | 38.473 · 38.423 | RAN3 | `recovered` F1AP §9.3.1.361 (0.6703) · XnAP §9.1.5.1 (0.6971) |
| `architecture` | NG-RAN architecture | 38.401 | RAN3 | `recovered` §8.2.1.5 (0.6717) |
| `conformance` | Conformance testing | 38.523-1 · 38.508-1 · 38.533 | RAN5 | `recovered` 38.523-1 §7.1.1.3.28A (시험 절차) **+ 38.508-1 CR 38건** (시험용 기준 파라미터 Table 4.6.3-67B~67I: `LTM-Config`·`LTM-Candidate`·`LTM-CSI-ReportConfig`·`LTM-TCI-Info`·`LTM-ConfigNRDC`·`LTM-ExecutionConditionList`). 38.508-1 **TS 본문**은 3갈래 전부 0/1,180 |
| `core_network` | CN 방향 인터페이스 (NGAP·E1AP) | 38.413 · 38.463 | RAN3 | `absent` — 3갈래 소진(TS+CR): 38.413 0/7,916 · 38.463 0/2,166. 38.413 의 `candidate cell` 8건은 전부 §9.3.3.40 Inter-system HO Report 의 `>>Candidate Cell List`, `cell switch` 1건은 inter-system energy saving 으로 LTM 무관(verbatim 확인) |
| `l2_rlc_pdcp` | RLC · PDCP | 38.322 · 38.323 | RAN2 | **38.322 `recovered`** — CR 파티션 `R2-2406089-header` (CR0056, WI `NR_Mob_enh2-Core`, clause 7.1): UE가 LTM 빠른 복구 또는 셀 전환을 수행할 때 모든 RLC SDU의 `RETX_COUNT`를 초기화하자는 변경 제안. TS 본문은 0/131. 38.323 은 `absent` 0/630. 38.331 §5.3.5.18.6 에서 TS 38.322 [4]를 참조하는 것과 별개 근거 |
| `idle_mobility` | Idle/inactive 모드 이동성 | 38.304 | RAN2 | `absent` — 3갈래 소진 0/1,161(TS+CR). `candidate cell` 2건은 IAB 지원 지시·셀 재선택으로 LTM 무관(verbatim 확인) |
| `measurements` | Physical layer measurements | 38.215 | RAN1 | `absent` — 3갈래 소진 0/361(TS 100 + CR 261). WG 귀속은 `spec_chapter_map.yaml` 기준 RAN1 이며 적재 파티션도 `ran1_*` |
| `multi_rat_dc` | Multi-connectivity (MR-DC) | 37.340 | RAN2 | **TS 본문 미적재**(`ran2_ts_sections` 에 37.340 청크 0건, `spec_chapter_map.yaml` 미등재) + **CR 파티션에는 실재** → `recovered`(CR 한정). LTM 45/831(dedup 전 838), 앵커 `LTM Cell Switch Command MAC CE` 11건. 대표 근거 `R2-2506616-body-001`: NR-DC의 MCG·SCG LTM을 TS 38.300 [3]의 LTM 원리와 연결하는 변경 제안 |
| `security` | Security architecture | 33.501 | SA3 | `out_of_corpus` — 33-시리즈 미적재. `corpus_membership: not_loaded` 선언에 따라 `out_of_corpus`로 분류. 자료 범위를 확장할 때는 실제 적재와 선언을 함께 갱신 |

축의 **커버리지는 feature 마다 다르다**. 결손은 현재 수집 범위와 검색 조건에서 어느 레이어의 근거를 확인하지 못했는지 나타내는 정보다. 해당 레이어에 대한 feature의 적용성은 별도의 규범 근거로 판단한다. 결손 판정에는 세 조건이 모두 필요하다.

1. **전수 census `matched/total`** — 표본이 아니라 분모를 밝힌 전수
2. **프로브 어휘 3갈래 소진** — 약어 · 풀네임/서술형 · 앵커 식별자. 한 갈래만 돌린 0건은 부재가 아니라 `inconclusive` 다. LTM 의 `phy_channels` 축을 약어 단독 프로브로 "결손" 판정했다가 앵커 갈래에서 즉시 회수된 오판이 이 규칙의 근거다
3. 🔴 **파티션 소진** — 그 spec 이 존재하는 컬렉션 **전부**(`*_ts_sections` · `*_cr_chunks` · `*_p12` 샤드)를 분모에 넣는다. TS 파티션만 센 census 로 `l2_rlc_pdcp`(38.322)와 `conformance`(38.508-1) 두 축을 `absent` 로 닫을 뻔한 실적이 있다 — 둘 다 CR 파티션에 규범 근거가 실재했다. **spec 의 WG 귀속도 가정하지 않는다**: 38.215 는 RAN4 로 적어 두었으나 실제 적재·SoT 귀속은 RAN1 이었다

정본 규칙은 [`layer_axis_map.yaml`](layer_axis_map.yaml) `retrieval.probe_vocabulary` · `census.census_partitions` 에 있다.

**TS 미적재는 `absent` 가 아니다.** 37.340 은 `ran2_ts_sections` 에 청크가 0건이면서 CR 파티션에는 LTM CR 이 45건 있다. 이 경우 TS 축 결손을 그 주제 자체의 부재로 확대 해석하면 안 되며, verdict 는 CR 근거로 `recovered` 를 주고 "TS 본문 미적재" 를 별도로 명시한다.

## 2. 크로스레이어 교환 수단 — 전부 표준 용어

"레이어들끼리 데이터를 어떻게 주고받는가"의 답은 아래 표준 수단 중 하나로 분류해 표기한다. 자유 산문("PHY에 알려준다")만으로 구체적인 수단을 생략하지 말 것.

| 수단 | 방향 | 표준 근거 축 | LTM 실측 예 |
|---|---|---|---|
| **RRC configuration (IE)** | NW→UE, RRC→하위 레이어 | `rrc` (38.331 ASN.1) | `LTM-Config-r18` |
| **MAC CE** | NW↔UE L2 | `mac` (38.321) | LTM Cell Switch Command MAC CE (38.321 §6.1.3.75) |
| **DCI** | NW→UE L1 | `phy_channels` (38.212) | 38.212 §7.3.1.2.1 의 조건부 필드(조건 IE `EarlyUL-SyncConfig`) — 전용 신규 DCI format 이 아니라 **기존 format 의 조건부 확장**으로 회수됨 |
| **UE capability transfer** | UE→NW | `ue_capability` (38.306) | `ltm-FastProcessingConfig-r18` |
| **RRC uplink message** | UE→NW | `rrc` (38.331) | `MeasurementReport` · `UECapabilityInformation` · `RRCReconfigurationComplete` — 상향 RRC 메시지는 이 수단으로 적는다. RRC configuration (IE) 는 방향이 NW→UE 로 선언돼 있어 상향에 쓸 수 없다 |
| **Inter-node procedure (message)** | gNB↔gNB, CU↔DU | `ng_ran_interfaces` (38.473/38.423) | F1AP §9.3.1.361 · XnAP §9.1.5.1 |
| **Requirements (수치·수식)** | 규범 요구치 | `rrm` (38.133) | `TLTM-RRC-processing` 지연 수식 (38.133 §6.3.1.3) |
| **Test case** | 적합성 판정 | `conformance` (38.523-1) | §7.1.1.3.28A Main behaviour |

## 3. 크로스레이어 조인 (cross-layer join) `[SPECTRA-coined]`

**정의**: 서로 다른 축에서 회수된 chunk 들이 **동일한 표준 식별자를 본문에 공유**할 때, 그리고 그때만 성립하는 관계. 산문 추론으로 "관련 있어 보인다"고 잇는 것은 조인이 아니라 false-join 이다(memory `feedback_false_join_confabulation`).

LTM 에서 실증된 조인 3건:
- 38.133 §6.3.1.3 (rrm 축) 이 38.306 capability 이름 `ltm-FastProcessingConfig-r18` (ue_capability 축) 을 지연 수식의 조건으로 verbatim 사용
- 38.523-1 §7.1.1.3.28A (conformance 축) 가 상위 spec 절을 "Conformance requirements:" 로 명시 인용
- 38.331 §5.3.5.18.6 (rrc 축) 이 TS 38.322 [4]의 RLC 일반 절차를 참조 — 피호출 축(`l2_rlc_pdcp`) 의 TS 본문에 feature 어휘가 없어도 조인은 성립한다. **조인 성립 ≠ 해당 축 recovered** 이므로 두 사실을 각각 기록한다

### 3.1 앵커 식별자 (anchor identifier) `[SPECTRA-coined]`

서로 다른 검색 결과를 연결할 때 사용하는, 표준 원문에 쓰인 식별자다. 다음 다섯 종류를 인정한다:

| 종류 | 예 | 출처 축 |
|---|---|---|
| ASN.1 IE/field 이름 | `LTM-Config-r18`, `ltm-FastProcessingConfig-r18` | rrc, ue_capability |
| MAC CE 이름 | LTM Cell Switch Command MAC CE | mac |
| DCI format/field 이름 | 38.212 §7.3.1.2.1 의 조건부 필드 (조건 IE `EarlyUL-SyncConfig`) | phy_channels |
| 절 번호 인용 | "Conformance requirements: TS 38.331 §…" | conformance → 상위 축 |
| 시그널링 message/procedure 이름 | 38.473 §9.3.1.361 의 IE 계열 | ng_ran_interfaces |

앵커 식별자는 반드시 **양쪽 chunk 본문에서 verbatim 으로 발견**되어야 하며(chunkId 짝 기록), 산출물의 grounding_ledger 에 span 으로 남긴다. span 은 chunk 본문에서만 취한다(payload 메타데이터 금지 — memory `lesson_ledger_span_must_be_body_not_metadata`).

## 4. 구현 전제선 (implementation baseline) `[SPECTRA-coined]`

**정의**: "이 feature 를 구현하려면 어디까지가 이미 구현되어 있어야 하는가"의 답. 아래 3개 표준 축의 합집합으로만 구성하며, 각 항목에 근거를 붙인다:

1. **WI 계보** — 해당 WI 코드의 선행 WI (예: `NR_Mob_enh2` 의 선행 `NR_Mob_enh`). 그래프에 테크트리 엣지는 없으므로(assessment §4.3) 코드 명명 계보 + Tdoc 시계열로 판정하고 판정 근거를 명시
2. **규범 인용** — 회수된 절이 normative 하게 참조하는 다른 절·spec (본문 인용 실측)
3. **capability 전제** — 38.306 capability 정의문이 명시하는 전제 조건 문구

사내 코드베이스의 실제 구현 여부는 **corpus 밖**이다(README §5). 이 용어는 "표준이 요구하는 전제"까지만 담당한다.

## 5. WorkItem 매칭 규칙 (feature 키워드 → WI 코드)

feature 키워드와 WI 코드 집합의 대응을 먼저 확인하고, 찾지 못한 경우에는 아래 실패 절차를 따른다. 개발 당시 `Feature` 온톨로지 클래스의 연결 관계는 0건으로 측정되어 이 파이프라인은 WI와 기고문의 관계를 사용한다(assessment §4.1).

- **발견 절차**: ① `feature_catalog.yaml` 시드 WID의 코드 대응 확인 → ② 키워드·동의어로 검색어 구성 → ③ Tdoc 제목의 어절 경계 AND 매칭 → ④ base 코드별 중복 제거 건수의 유일 최댓값에 연결. 후보 없음·최댓값 동점은 미연결로 기록한다. release별 후속 WI 연결은 Step 0 문서의 절차를 따른다.
- **대소문자**: `toLower(w.workItemCode) STARTS WITH toLower(<코드>)` 필수 — RAN3·RAN4 에 `NR_mob_enh2-Core` 변종 노드 실재(assessment §3.2)
- **WG 접미사 ↔ 축**: `-Core`(RAN1/2/3 기능 본체) · `-Perf`(RAN4 → `rrm` 축) · `-UEConTest`(RAN5 → `conformance` 축). RAN5 는 접미사 단일이므로 base 코드 매칭이 곧 접미사 매칭
- **매칭 실패 시**: WI 코드가 발견되지 않으면 그 사실 자체를 `00_feature_scope.md` 에 명시하고(문구는 `layer_axis_map.yaml` `wi_matching.disclosure.unbound` 선언을 그대로 쓴다), 축 스윕은 어휘 기반으로만 진행하되 M1/M3(WI 축 의존)는 정직하게 SKIP 한다. 임의로 유사 WI 에 붙이는 것은 금지

## 6. 산출물 위계 용어

이 트리는 데이터-빌드 Phase 가 아니므로 Phase 번호를 쓰지 않는다. 위계는 **케이스 → Step** 2단이다:

- **케이스(case)** — feature 키워드 1건의 전 산출물 묶음 (`cases/<FEATURE>_<slug>/`)
- **Step** — 케이스 내부 파이프라인 단계 (Step 0 feature resolution → Step 6 synthesis). AGENTS.md §5.4 의 Phase→Step→Stage 위계에서 Step 층만 차용

## 7. 규범적 주체 (normative actor)

**정의**: 회수된 절 본문이 **의무를 지우는 대상**. 3GPP 절에서 MAC 엔티티·RRC·망처럼 의무나 설정·허용의 주어로 명시된 대상을 규범적 주체로 본다. 하위 레이어가 제공한 입력은 행위의 주체와 구분한다.

🔴 **회수 축 ≠ 규범적 주체.** 한 문장이 38.321(MAC spec)에서 회수됐다는 사실은 그 동작을 MAC 엔티티가 한다는 뜻이 아니다. 38.321 §5.35.2 는 L1 빔 측정을 TS 38.214에 따르도록 하고, L1 필터링은 구현에 맡긴다. MAC 엔티티는 하위 레이어가 전달한 L1 측정 결과로 보고 기준을 평가한다. 회수 축을 주체로 대신 쓰면 이 세 갈래가 전부 MAC 으로 접힌다.

행위 항목은 주체 태그를 앞에 표기한다. 표기는 `- **[UE-MAC]** …` 형식이며, 쓸 수 있는 주체는 [`layer_axis_map.yaml`](layer_axis_map.yaml) `normative_actors` 의 닫힌 집합뿐이다.

| 주체 | 표기 | 소속 | 배치 가능한 축 |
|---|---|---|---|
| UE (총칭) | `UE` | 단말 | 전 축 |
| UE RRC | `UE-RRC` | 단말 | rrc · stage2_overall · idle_mobility · multi_rat_dc |
| UE MAC | `UE-MAC` | 단말 | mac · stage2_overall |
| UE 물리계층 | `UE-PHY` | 단말 | phy_procedures · phy_channels · measurements · stage2_overall |
| UE RLC / PDCP | `UE-RLC` · `UE-PDCP` | 단말 | l2_rlc_pdcp |
| 망 (총칭) | `NW` · `gNB` | 망 | 전 축 |
| gNB-CU / gNB-DU | `gNB-CU` · `gNB-DU` | 망 | architecture · ng_ran_interfaces (CU 는 core_network 포함) |
| AMF | `AMF` | 망 | core_network |
| 시험 시스템 | `시험 시스템` | 시험 | conformance · rrm |

위 표는 선언된 기본 허용 축이다. `check_feature_decidability.py`의 `actor.axis_correspondence`는 이 축과 회수 본문에서 해당 주체가 실제 규범 주어로 확인된 축의 합집합을 검사한다. 선언 밖 축이라는 이유만으로 항목을 옮기거나 주체 태그를 바꾸지 않는다. 두 근거 모두 해당 배치를 지지하지 않으면 항목의 위치와 본문 인용을 다시 확인한다. 한 절이 여러 주체를 규정하면 항목을 주체 수만큼 쪼갠다.

## 8. 산출물 챕터와 절차 갈래

**챕터**는 독자가 일을 나누는 축이고, **레이어 축**은 회수 장치가 corpus 를 나누는 축이다. 산출물은 챕터로 조직하고 레이어 축은 챕터 안의 소절로 내린다. 챕터 목록·순서의 정본은 `layer_axis_map.yaml` `document_skeleton` 이며, 단말 챕터가 망 챕터보다 앞선다(1차 독자가 단말 구현자이기 때문).

**절차 갈래(lane)** — 개시 조건이 다른 절차는 갈라서 렌더한다. 한 feature 가 서로 다른 트리거로 개시되는 복수의 절차를 가질 때 그것을 한 시퀀스로 접으면 "언제 어느 쪽이 도는가" 가 문서에서 사라진다. 갈래 집합은 feature 마다 다르므로 코드가 고정하지 않고, 합성 시점에 근거에서 읽어 선언한다. 강제되는 것은 갈래 개수가 아니라 형식적 완결성이다:

- 모든 갈래는 개시 조건 1문장 + 그 조건의 chunkId 를 갖는다 (근거 없는 갈래 선언 불가)
- 모든 단계 행은 정확히 하나의 갈래에 속한다 (갈래 미표기 단계 금지)
- 두 갈래가 공유하는 단계는 **양쪽에 각각 적는다**. 공통 절로 빼면 독자가 자기 갈래만 떼어 읽지 못한다 — 중복 서술이 정답이다

## 9. 판정 가능성 3요소 — 누가 · 얼마까지 · 언제 끝

구현자가 기획서에 대고 판정하는 것은 세 가지다. 하나라도 빠지면 그 문단은 읽을 수는 있어도 쓸 수는 없다.

| 요소 | 담당 계약 | 규칙 |
|---|---|---|
| **누가 하는가** | `normative_actors` (§7) | 행위 항목마다 주체 태그. 주체는 근거 본문의 규범적 주어에서 읽는다 |
| **얼마까지인가** | `constraint_bounds` | 규정 값은 최소·최대를 **동시에** 적는다. 표준이 규정하지 않으면 "규정 없음", 회수하지 못했으면 "근거 못 찾음". 빈 칸·대시는 두 상태를 구분하지 못하므로 금지. ASN.1 값 범위(`INTEGER (a..b)`)가 corpus 에 있으면 그 범위가 곧 양끝이며, 파라미터 이름만 인용하고 범위를 비우는 것은 "회수 가능한데 하지 않음" 이다 |
| **언제 끝인가** | `completion_criteria` | 두 독해가 모두 있다 — ⓐ **절차의 완료**(관측 가능한 시점: 특정 메시지 수신·타이머 정지) ⓑ **구현의 완료**(적합성 시험 케이스·규범 요구치). 한쪽만 적고 닫지 않으며, 근거가 한쪽뿐이면 다른 쪽을 "근거 못 찾음"으로 명시한다. 성공 판정을 적으면 짝인 실패 판정(타이머 만료·재시도 소진·복구 진입)을 같은 자리에 적는다. 표에서는 `판정 대상` 칸에 `절차`·`구현` 만, `판정` 칸에 `성공`·`실패` 만 쓴다 |

**release 귀속**은 이 세 요소 전부에 걸린다. 같은 항목이라도 release 에 따라 주체·상한·완료 조건이 달라지기 때문이다. 근거 chunkId 는 release 접사(`-Rel-18-` · `-Rel-19-`)를 이미 들고 있으므로 귀속은 추정이 아니라 판독이다. 접사가 없는 chunkId 는 "release 무관" 이 아니라 "그 컬렉션이 release 를 키에 싣지 않는다" 이며, 무접사 근거만으로 귀속을 주장하지 않는다. 서로 다른 release 를 2개 이상 인용하는 절은 release 로 갈린 하위 구조를 갖고, 낮은 release 가 기본 기능, 그 위는 기본 대비 **늘어난 것(delta)** 으로 적는다.

## 10. 수신자 어휘 — 이 문서의 말과 산출물의 말

이 용어집이 정의하는 `[SPECTRA-coined]` 용어들은 **검색·기획 도구의 내부 용어**다. 이 트리의 계약 문서·코드·게이트는 이 말로 쓰고, **케이스 산출물 본문은 이 말로 쓰지 않는다**. 산출물 독자는 레이어 구현 담당자이고, 파이프라인이 corpus 를 어떻게 나눴는지는 그의 관심사가 아니다.

경계는 명확하다 — **3GPP 아키텍처 용어(gNB-CU · MAC 엔티티 · F1AP · DCI)는 금지 대상이 아니다.** 그것은 독자가 반드시 봐야 하는 말이다. 금지되는 것은 SPECTRA 파이프라인 내부 개념어뿐이다.

| 이 문서의 말 | 산출물의 말 |
|---|---|
| 축 | 레이어 · 항목 |
| 회수 | 표준 근거 확인 · 찾음 |
| 결손 | 검색 범위에서 근거 못 찾음 |
| 조인 | 연결 · 대응 |
| 앵커 식별자 | 연결 지점 |
| 구현 전제선 | 구현 전제 |
| 미결 항목 | 확인 필요 |
| probe · 프로브 | 검색 |
| census | 전수 확인 |
| verdict | 근거 상태 |
| disposition | 채택 근거 |
| corpus | SPECTRA 수집 범위 · 표준 문서 모음 |

verdict 어휘도 같다. 기계 정본(`retrieval_log.json` · 게이트 앵커)에서는 영문 토큰을 그대로 유지하고, 산출물 본문에는 아래 표기로 렌더한다.

| 기계 토큰 | 산출물 표기 |
|---|---|
| `recovered` | 표준 근거 있음 |
| `absent` | 근거 못 찾음 — 검사한 자료 범위에서 검색어가 한 건도 일치하지 않음 |
| `out_of_corpus` | 근거 못 찾음 — 대상 표준이 SPECTRA 수집 목록에 없음 |
| `inconclusive` | 근거 못 찾음 — 검색어를 모두 확인하지 못해 추가 확인 필요 |
| `no_own_body_evidence` | `layer_axis_map.yaml` `audience_vocabulary.verdict_surface.no_own_body_evidence` 의 표기 (`recovered` 인데 근거가 전부 대상 표준의 규범 본문 밖일 때) |

예외 구역은 코드 블록, 표의 근거 칸에 들어가는 chunkId, 근거 원장(`02_evidence_ledger.md`)과 `retrieval_log.json`, 그리고 산출물 부록의 "용어 대조" 절이다. 근거 원장은 기계 대조용이라 내부 식별자가 정본이다.

🔴 새 조어를 만들면서 이 표에 넣지 않는 것이 이 계약의 유일한 우회 경로다. 그래서 검사는 양방향으로 본다 — 산출물 본문에 조어가 있는지, 그리고 이 문서가 `[SPECTRA-coined]` 로 표시한 용어가 `layer_axis_map.yaml` `audience_vocabulary.coined_terms` 에 등재돼 있는지.
