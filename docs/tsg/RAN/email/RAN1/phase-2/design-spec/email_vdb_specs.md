# Email Layer E — E-2 (VDB) Spec · RAN1 (S1)

> **역할**: 이 문서 = E-2(이메일 본문 → 벡터DB) 단계의 **구현 전 설계·기준 문서**(우리의 "spec").
> S3 구현(임베더)·S4 검수(CQ)·S5 기록이 이 문서를 SoT로 삼는다.
> 상위 SoT = [email_layer_plan.md](../../../email_layer_plan.md) §4(E-2 행)·§6(hard 앵커 전제),
> 사이클 규율 = [email_layer_process.md](../../../email_layer_process.md) §1(S0~S5).
> D층 대응 = Phase-7/8/9 (TS/CR/TR 섹션 → Qdrant). E-2 = 그 **E-native 대응**이지 canonical Phase 평행 아님.

---

## §0. 두 근본 기준 (E-2가 반드시 지키는 위상)

**기준 A — E-VDB는 D-VDB와 동일 위상.** D층은 구조화 코퍼스(TS/CR/TR 섹션) 본문을 청킹·임베딩해
Qdrant에 적재했다(`ran1_ts_sections`·`ran1_cr_chunks`·`ran1_tr_sections`·`ran1_tdoc_chunks`).
E-2는 **비정형 심의 코퍼스(이메일 본문)** 를 같은 방식으로 청킹·임베딩해 별도 컬렉션
`ran1_email_chunks`에 적재한다. 원본 온톨로지(D)를 늘려 붙이지 않고 분리 관리하는 방법론과 동형 —
D의 VDB와 나란한 **독립 컬렉션**이지 D 컬렉션에 섞지 않는다.

**기준 B — 계층 간 임베딩 비교.** E-5(맥락 주입)는 이메일 청크와 TS/CR/TR 청크를 사용해
결정 과정과 규범을 연결한다. 벡터 유사도를 비교하려면 같은 임베딩 모델·설정·차원을 써야 한다.
E-2 설계 당시에는 D 코퍼스의 실측을 바탕으로 청킹 설정도 정했다. 표에서는 당시 기준과 현재 설정이 다른 경우를 구분한다.

| 정합 축 | D층 설계 근거 또는 현행 설정 | E-2 설정 | 근거 |
|---|---|---|---|
| 임베딩 모델 | `BAAI/bge-m3` (로컬) | 동일 | 같은 모델·설정·차원의 벡터 공간에서 코사인 점수를 비교한다. 모델은 `scripts/common/common/embedding_registry.py` 의 컬렉션 선언이 정한다 |
| 벡터 차원 | 1024 | 동일 | 모델 종속 |
| 거리 척도 | Cosine | 동일 | `scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py` (`Distance.COSINE`) |
| 청커 | `scripts/common/common/chunker.py` `split_giant_section_v2` | **재사용**(신규 청커 금지) | 청크 입도 동일 |
| 토큰 카운트 | `bge-m3` 토크나이저 | 동일(청커 내장) | chunker.py `count_tokens` |
| SPLIT_THRESHOLD | 10,000 토큰 | 동일 | chunker.py `SPLIT_THRESHOLD` |
| SPLIT_TARGET | 2,000 토큰 | 동일 | chunker.py `SPLIT_TARGET` |
| SPLIT_OVERLAP | 100 토큰 | 동일 | chunker.py `SPLIT_OVERLAP` |
| HARD_MAX | 당시 비교한 D 구축본은 7,500 토큰, 현행 RAN1 TS 파서는 공용 기본값 6,500 토큰 | 7,500 토큰 | E-2 적재기가 청커에 설계 당시 상한을 직접 지정한다 |
| point_id | `int(md5(chunkId)[:16],16)` | 동일 | qdrant loader L281-284 |

- E-2는 공용 기본값(6,500)이 아닌 설계 당시 상한 7,500 토큰을 명시해 사용한다. 이 값은 당시 비교한 D 코퍼스에서
  가져온 설정이며, 현재 모든 D 파서의 상한이 7,500 토큰이라는 뜻은 아니다. 청크 길이를 비교할 때는 현행 파서 설정을 확인한다.
- 위 설정은 설계 당시 D 코퍼스의 실측 근거를 따르며(§0.1) 임의로 정하지 않았다. E-2의 청킹 단위는 §3의 이메일 실측으로 정한다.

---

## §1. 범위·산출물 (무엇을 / 무엇이 아님)

**E-2가 하는 일**: 이메일 **메시지 본문**(`body_original`)을 청킹·임베딩해 Qdrant 컬렉션
`ran1_email_chunks`에 적재하고, 각 청크 payload에 **KG 역참조 FK**(chunkId·messageId·threadKey·
senderKey)와 **D-앵커 신호**(specAnchors·meetingAnchors·bracketIds)를 부착한다.

**E-2가 하지 않는 일(다음 단계로 이월)**:
- **E-3 hard 앵커**(암묵 인용 → candidate/relevance<1.0): E-2가 만든 벡터를 **사용**하지만 앵커 생성은 E-3.
- **E-4 건강도·전이 θ**: state/score 파생은 E-4.
- **E-6 특성화·E-7 발견**: 본문 벡터를 사용하는 후속 단계.
- 본문 **재작성·요약·번역**: E-2는 `body_original`을 **그대로** 청킹만 한다(합성 금지, §0.5).

**산출물**:
| 산출물 | 위치 |
|---|---|
| Qdrant 컬렉션 | `ran1_email_chunks` (인스턴스 :6333) |
| 임베더 스크립트 | `scripts/tsg/RAN/email/RAN1/phase-2/qdrant/01_load_email_chunks.py` (신규, §4.2 헤더) |
| CQ 데이터셋 | `logs/tsg/RAN/email/RAN1/phase-2/cq_test_dataset.json` |
| CQ 결과 | `logs/tsg/RAN/email/RAN1/phase-2/cq_vdb_results.json` |
| 실행 로그·실측 | 각 PC의 해당 WG·단계 로컬 실행 기록 |

---

## §2. 입력 계약 (E-0 산출 = SSoT)

**입력 파일**: `data/corpus/tsg/RAN/email/RAN1/threads.jsonl` (스트리밍 전용, 542MB — 전체 로드 금지).
스키마·정책 = `manifest.json`(frozen). E-2는 이 계약을 **읽기만** 하고 바꾸지 않는다.

**본문 필드 = `body_original`** (인용 제거된 본문), 길이 = `body_original_len`(사전계산).
메시지 스키마 키: `index, msg_id, archive_code, date_str, date_parsed, sender_raw, subject,
round_num, body_original, body_original_len`.
스레드 스키마 키(앵커 신호를 얻는 필드): `thread_key, subject, ..., bracket_ids, spec_refs,
meeting_anchors, spec_anchors, participant_keys, total_messages, earliest_date, latest_date`.

**S0 실측(전수, 직접 측정 — 이 값이 §3 청킹 단위 결정의 근거)**:
| 항목 | 실측 |
|---|---|
| 스레드 | 12,387 |
| 메시지 | 204,236 |
| 빈 본문 메시지 | 36 (0.0176%) → **청크 0개**(§3.4) |
| round_num 채워짐 | 2,969 (1.5%) / 부재 201,267 (98.5%) |
| 본문 총 문자 | 441,558,673 (~110M 토큰 추정) |
| 메시지 길이 분포(chars) | p10=136 · p25=263 · p50=486 · p75=1,110 · p90=2,477 · p95=4,617 · p99=43,286 · max=424,649 |
| >30,000 chars | 5,899 (2.9%) |
| >16,000 chars | 6,131 (3.0%) |
| 스레드 총 본문(chars) | p50=1,952 · p90=94,867 · p95=184,884 · p99=514,157 · max=4,073,909 |
| 스레드 크기(메시지 수) | 1개 36.0% / 2–10 32.0% / 11–50 22.5% / 51+ 9.5% / max=478 |

---

## §3. 청킹 규약 (E-2 고유 결정 — 데이터로 도출)

### §3.1 청킹 **단위 = 메시지** (세 후보 중 데이터가 배제한 결과)

| 후보 단위 | 데이터 판정 | 결론 |
|---|---|---|
| **round 단위** | round_num이 98.5% 부재(201,267/204,236) | **불가** — 대부분 메시지에 라운드 라벨 없음 |
| **스레드 단위** | 스레드 총 본문 p90=94,867 · max=4,073,909 chars → 단일 임베딩 8,192 토큰 한계 대량 초과 | **불가** — 스레드는 청크 여러 개로 쪼개져 심의 경계 소실 |
| **메시지 단위** | 하나의 발화(심의 행위) = 원자적 단위; p50=486·p90=2,477 chars → 대부분 단일 청크 | **채택** |

메시지 = 3GPP 심의에서 한 참여자의 **하나의 발화(제안·반대·합의)** = WHY/HOW의 원자 단위.
메시지 단위 청킹은 (a) 심의 경계를 보존하고, (b) 발신자·시각·라운드 메타를 청크에 자연 부착하며,
(c) S0 분포로는 97%+ 메시지가 단일 청크일 것으로 예상된다(실제 비율은 S3·S4에서 측정).

### §3.2 메시지 → 청크 매핑 (공유 청커 재사용)

비어 있지 않은 메시지의 `body_original`을 공용 청커에 넘기고, E-2에 설정한 분할 값을 적용한다.

```
from common.chunker import split_giant_section_v2
chunks = split_giant_section_v2([body_original], target=2000, overlap=100, hard_max=7500)
```

- 입력 = `[body_original]` (문단 리스트 대신 본문 1개 원소; 청커가 내부에서 문단/행/문자 분해).
- 이 호출은 본문을 한 문단으로 넘긴다. `HARD_MAX(7,500)` 이하면 단일 청크를 유지하고, 초과하면 문단을 먼저 나눈 뒤 `target=2,000`·`overlap=100`으로 조각을 묶는다.
- 공유 청커의 `SPLIT_THRESHOLD(10,000)` 선언과 별개로, 이 함수의 실제 분할 조건은 `hard_max`다. 로더는 `enforce_hard_max`로 최종 토큰 수를 다시 확인한다.
- **MIN_CHUNK_TOKENS(50) = 경고용만**(D와 동일) — 짧은 발화("I support the proposal" 등)도
  심의 행위이므로 **드롭하지 않는다**(§0.5: 임의 절삭 금지).

### §3.3 분할 규모 예측 (S0 당시 설계 추정)

- 토크나이저 실측 전 보수 추정: 이메일 산문 chars/token ≈ 4 → 10,000 토큰 ≈ 40,000 chars.
- >30,000 chars = 2.9%(5,899건)만 분할 후보 영역(정확 분할 여부는 S3에서 토크나이저로 실측).
- 따라서 **총 청크 ≈ 메시지 수 + 소수 tail 추가분** — 대략 204,200 ~ 210,000 규모(S4에서 실측 확정).
- 위 값은 S0 당시의 문자 수 기반 예측이다. 현행 `hard_max=7,500` 조건의 정확한 분할 수와 단일 청크 비율은 **S3 실행 후 측정**해 S5에 기록한다.

### §3.4 빈 본문 처리

`body_original_len == 0` 메시지 36건(0.0176%)은 **청크를 만들지 않는다**(임베딩할 텍스트 없음).
KG의 EmailMessage 노드는 존재(구조 보존)하되 VDB 청크는 부재 — 이 비대칭은 **의도된 것**이며
S4 대칭 검사에서 `204,236 - 36 = 204,200`을 커버리지 기대값으로 명시(§8).

---

## §4. Qdrant 컬렉션 계약

| 속성 | 값 | 근거 |
|---|---|---|
| 컬렉션명 | `ran1_email_chunks` | naming 규약(`ran1_*_chunks`) + plan §6 |
| 벡터 차원 | 1024 | `BAAI/bge-m3` |
| 거리 | Cosine | D 정합(§0 기준 B) |
| point_id | `int(md5(chunkId).hexdigest()[:16], 16)` | D `generate_point_id` 동일 |
| 인스턴스 | localhost:6333 (단일 인스턴스 + WG prefix) | `infra_ports` / `project_qdrant_strategy` |
| upsert 방식 | 결정적 point_id → 재실행 시 덮어씀(idempotent) | D 동일 |

- 모든 적재 모드는 입력을 검사하고 실제 생성할 청크가 1개 이상인지 확인한 뒤 컬렉션을 엽니다. 입력 전체가 빈 본문이거나 청킹 결과가 모두 비어 있으면 기존 컬렉션을 변경하기 전에 거절합니다. 다른 메시지에 유효한 청크가 있으면 빈 본문으로 바뀐 부모의 이전 청크는 정상적으로 정리합니다. `--estimate`는 청크가 0개여도 규모만 출력합니다.
- 기본 실행은 기존 컬렉션에 upsert합니다. `--recreate`는 벡터 설정이 같으면 기존 컬렉션에 쓰고, 전량 적재 완료 후 잔여 point를 정리합니다. 다른 설정이면 옆 컬렉션에 적재한 뒤 교체합니다. 같은 설정에서 중도 실패하면 이미 반영한 upsert·부모별 꼬리 정리는 유지됩니다. 재생성은 §10의 실행 전 검토를 따릅니다.

---

## §5. chunkId · payload 스키마 (KG↔VDB FK 계약)

### §5.1 chunkId 규약 (역참조 결정)

```
EmailMessage.id = sha1(threadKey)[:16] + "#" + sha1(msg_id)[:12]   # E-1 로더가 민팅한 안정 키
chunkId         = EmailMessage.id + "#" + str(chunkIndex)          # E-2 가 부착
                = sha1(threadKey)[:16] + "#" + sha1(msg_id)[:12] + "#" + chunkIndex
```

- **역참조**: `chunkId.rsplit("#", 1)[0]` == `EmailMessage.id` → KG의 EmailMessage 노드로 직결.
  이 항등식이 S4 CQ의 근간(모든 청크가 실재 메시지에 매핑).
- chunkIndex = 0-기반, 단일 청크 메시지는 `#0`.
- 키를 만드는 자리는 `scripts/tsg/RAN/email/common/phase-0/message_identity.py` 의 `message_key` · `chunk_key`
  하나다. phase-1 그래프 적재기와 phase-2 Qdrant 적재기가 모두 이 함수를 불러 쓴다.
- msg_id 는 ETSI 아카이브가 붙인 원문 식별자(`EmailMessage.messageId` 와 같은 문자열)다. 스레드를 넘어서는
  유일하지 않을 수 있어 스레드 키와 묶는다. msg_id 가 비었거나 한 입력 안에서 키가 겹치면 적재기가 멈춘다.
- 스레드 안 정렬 위치(index)는 신원에 넣지 않는다. 같은 메시지라도 동률 정렬이나 새 메시지 합류로 위치가
  바뀌면 다른 메시지가 그 키를 물려받기 때문이다. 위치는 `messageIndex` 속성(그래프 노드와 payload)으로만 싣는다.

### §5.2 payload 스키마

각 청크 point의 payload(전부 청크 단위로 denormalize — Qdrant는 point별 필터라 D도 동일):

| 필드 | 타입 | 입력 필드 | 용도 |
|---|---|---|---|
| `chunkId` | str | §5.1 | point 식별·역참조 |
| `messageId` | str | `EmailMessage.id`(=`rsplit`) | KG EmailMessage 조인 FK |
| `messageIndex` | int | msg `index` | 스레드 안 표시 순서(신원 아님, §5.1) |
| `threadKey` | str | 스레드 `thread_key` | KG EmailThread 조인 FK |
| `senderKey` | str | `participant_key(sender_raw)` | KG Delegate(=delegateId) 조인 FK |
| `archiveCode` | str | msg `archive_code` | 아카이브 역추적 |
| `sentDate` | str(ISO) | msg `date_parsed` | 시간 필터·정렬(§5.1 DESC 원칙) |
| `roundNum` | int\|null | msg `round_num` | 라운드 필터(1.5%만 존재) |
| `subject` | str | msg `subject` | 표시·주제 필터 |
| `chunkIndex` | int | §5.1 | 메시지 내 청크 순번 |
| `totalChunks` | int | 청커 산출 | 메시지 총 청크 수 |
| `textSha256` | str | `sha256(text)` | `--resume` 의 본문 대조(벡터 재사용 판정) |
| `text` | str | 청크 본문 | 검색 표시·E-5 맥락 주입 |
| `tokenCount` | int | `count_tokens` (bge-m3 토크나이저) | 크기 감사(HARD_MAX 검사) |
| `specAnchors` | list[str] | 스레드 `spec_anchors` | D Spec 앵커 신호(E-3/E-5 필터) |
| `meetingAnchors` | list[str] | 스레드 `meeting_anchors` | 회의 앵커 신호 |
| `bracketIds` | list[str] | 스레드 `bracket_ids` | `[RAN1#90bis]` 등 태그 필터 |

- `senderKey` = E-1 `participant_key`(소문자·공백정규)와 **byte-identical 로직** → Delegate.delegateId와
  동일 identity(별도 정규화 금지, 재사용). 동명이인은 E-0 known-limit 승계(새 주장 안 함).
- `specAnchors`/`meetingAnchors`/`bracketIds` = **스레드 수준 신호를 그 스레드의 모든 메시지 청크에
  denormalize**(D가 섹션 청크에 specNumber 를 추가하는 것과 동형). E-3 hard 앵커 탐색·E-5 필터가 사용.

---

## §6. 임베딩 규약

- 모델 = `BAAI/bge-m3` (1024-dim, 이 호스트의 GPU). **§1.2**: 임베딩은 로컬에서만 만들고
  외부 임베딩 API 는 쓰지 않는다. E-2는 이 인코더 한 종류만 쓴다.
- 배치 임베딩: 호출당 128개(`BATCH`), GPU 미세배치 4개(`ENCODE_BATCH`). 텍스트 배치 → 벡터 배치 → PointStruct.
- 임베딩 예외·벡터 수 불일치·누락 벡터(None)는 실행 오류로 처리한다. 벡터 수와 누락 여부를 검사한 뒤 해당 배치를 쓰며, 오류 발생 전 배치의 반영 범위는 §4의 적재 방식에 따른다.
- **idempotent**: 결정적 point_id → 재실행 시 동일 point 덮어씀(중복 적재 없음). 입력이 바뀌어 한 스레드가 만드는
  청크가 달라지면 그 스레드의 옛 id 는 적재 직후 지운다(`prune_parents`). 입력에서 통째로 빠진 스레드의 point 는
  `--prune-absent` 를 줄 때만 지운다. `--resume` 은 이미 있는 point 를 point_id 로 찾고 본문 sha(`textSha256`, 없으면 저장된 `text` 로 다시 잰다)를
  대조한다. 본문이 다르거나 point 가 없으면 다시 임베딩하고, 본문은 같고 payload 만 다르면 저장된 벡터로 payload 만
  다시 쓰고, 둘 다 같으면 건너뛴다.
- **스트리밍**: threads.jsonl 라인 단위(E-1 `stream_threads` 재사용) → 전체 로드 금지(542MB).

---

## §7. 처리 흐름 (S3 구현 골격)

```
1. 입력 파일·메시지 신원·본문 형식과 유효 청크 존재 검사 → 로컬 인코더 준비 → Qdrant 적재 대상 확보
2. threads.jsonl 스트리밍(라인=스레드):
   for thread in stream:
     anchors = (thread.spec_anchors, thread.meeting_anchors, thread.bracket_ids)
     for msg in thread.messages:
       if body_original_len == 0: continue            # 빈 본문 skip(§3.4)
       chunks = split_giant_section_v2([body_original], target=2000, overlap=100, hard_max=7500)
       for i, ck in enumerate(chunks):
         chunkId = f"{msgId}#{i}"; payload=(§5.2); 배치 적재
3. --resume이면 신원·본문 sha·payload 대조 → 필요한 배치 임베딩 → 벡터 수·누락 검사 → upsert
4. 완성된 스레드의 옛 꼬리 정리; --prune-absent는 전량 입력에 없는 point 정리
5. --recreate이면 전량 적재 완료 후 최종 정리·교체
6. ##METRICS## 출력(threads/messages_chunked/empty_skipped/chunks/points/time)
```

- `# Spec §X.Y` 주석으로 규약 지점 표기(§3.1 참조).
- WG별 입력 형식과 판정 조건은 해당 진입점에 유지합니다. 입력·출력 계약이 같은 적재 처리는 공통 엔진에서 재사용하며, 변경 뒤에는 모든 WG의 정상 입력과 반례를 검사합니다.

---

## §8. KG↔VDB 대칭 계약 (S4 전수 대조)

| 대칭 항목 | 기대값 | 판정 방법 |
|---|---|---|
| 청크 커버리지 | distinct `messageId` in Qdrant == **204,200** (= 204,236 − 36 빈본문) | Qdrant scroll distinct messageId vs KG count |
| 청크 ≥ 메시지 | 총 point 수 ≥ 204,200 (tail 분할분 가산) | Qdrant count |
| FK 무결성 | 모든 청크 messageId → 실재 EmailMessage(KG) | 표본/전수 조인 0 orphan |
| senderKey 무결성 | 모든 청크 senderKey → 실재 Delegate(KG) | 조인 0 orphan |
| HARD_MAX 준수 | 모든 청크 tokenCount ≤ 7,500 | payload 집계 max |
| point==chunk | Qdrant point 수 == 산출 청크 수 | loader METRICS vs Qdrant count |

- 비대칭 36건(빈 본문)은 **의도된 것**으로 S5에 수치+근거 명시(§2.2, 숨기지 않음).

---

## §9. 검증·게이트 (CQ 100% PASS — E-3 전 필수, §3.5)

self-judging CQ(각 쿼리가 `actual`/`expected`/`pass` 컬럼 반환; E-1 러너 방식 상속).
CQ는 Qdrant(vector)와 Neo4j(KG)를 교차 검증합니다. CQ7은 아래 7번의 역포함 정의와 빈 본문 예외를 따릅니다.

1. 청크 커버리지 == 비어있지 않은 메시지 수.
2. 모든 청크 messageId가 KG EmailMessage에 존재(orphan 0).
3. 모든 청크 senderKey가 KG Delegate에 존재(orphan 0).
4. Qdrant point 수 == loader 산출 청크 수(유실 0).
5. 모든 청크 tokenCount ≤ HARD_MAX(7,500).
6. 벡터 차원 == 1024 · 거리 == Cosine(D 정합).
7. 앵커 신호 상속(역-포함): 각 스레드의 KG ANCHORS 대상 `Spec.specNumber` ⊆ 그 스레드 청크 payload `specAnchors` 합집합.
   모든 메시지가 빈 본문인 스레드는 원본 `threads.jsonl` 재스트림으로 식별해 제외한다. 본문이 있는 스레드의 누락은 계속 위반이다.
8. 단일 청크 메시지 비율 실측(97%+ 예측 검증) — 기록형.

- **게이트**: 위 blocking 항목 전부 PASS 아니면 exit 1 → E-3 착수 금지(FAIL 합리화·결과파일 없는
  PASS 금지, §3.5). 결과 = `logs/tsg/RAN/email/RAN1/phase-2/cq_vdb_results.json`.
- CQ7은 본문이 있는 스레드의 KG 앵커 대상이 해당 스레드 청크의 `specAnchors` 합집합에 포함되는지 확인합니다.
- 빈 본문 예외는 `scripts/tsg/RAN/email/RAN1/phase-2/validation/01_validate_email_vdb_cq.py`의 `restream_empty_and_total()`과 CQ7 분기로 판별합니다.

---

## §10. 사용자 확인·결정 영역 (실행 전 게이트)

- **임베딩 규모**: ~204,200 메시지 임베딩(로컬 `BAAI/bge-m3`). 외부 API 가 없으므로 비용이 아니라
  **자원**이 제약이다 — 최초 대량 임베딩 실행 전 규모·소요를 보고하고 진행(§3.6 정신).
- **payload `text` 저장**: 본문 전량(~441M chars)이 Qdrant payload에 들어감(D가 섹션 본문 저장하는 것과
  동형). 저장 용량 트레이드오프를 S5에 실측 기록. (검색 표시·E-5 맥락 주입에 필요 → 저장이 기본.)
- **컬렉션 재생성**(기존 동명 컬렉션 스키마 불일치 시): §3.6 재임베딩 체크리스트 → 사용자 확인 후.

그 외(청킹 단위·파라미터·payload 필드·FK 규약)는 데이터·D정합으로 도출되어 Claude 판단 영역
(§feedback_no_artificial_user_decision) — 억지 결정영역으로 미루지 않는다.
