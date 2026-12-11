# Chunking Standards (5 WG 공통)

> **목적**: Phase-7 (TS Section VectorDB) 및 관련 phase에서 적용되는 chunker 정책의 공식 기준.
> 5 WG (RAN1~5) 모두 동일 표준 준수. 향후 chunker 코드는 본 문서 + `scripts/common/common/chunker.py` 라이브러리를 사용.
>
> 발견 경로: 4Q usecase 평가에서 검출된 chunker 결함 → root cause 분석 → 본 표준 신설.

## 1. 임베딩 모델 한계

| 항목 | 값 |
|---|---|
| 임베딩 모델 | 인코더 선언이 정본 (`embedding_registry`) — 로컬 GPU |
| 모델 토큰 한계 | 8,192 tokens |
| 문자 환산 | **최종 한도 판정에는 쓰지 않는다.** 거대 문단의 후보 창은 문자 단위로 만들고, 최종 조각은 실제 인코더 토큰으로 검사·추가 분할한다. 한도는 토큰 단위이고 글자 수는 그 대용이 될 수 없다 — 이 코퍼스 실측 글자/토큰 비는 중앙 3.3, p05 1.9, 최소 1.4 로 흩어져서, 고정 비율로 환산하면 빽빽한 청크를 최대 2.9배까지 과소계상한다 |
| **HARD_MAX (안전 마진 적용)** | **6,500 tokens (8,192 한계의 ~80%)** |

**핵심 원칙**: chunk text의 어떤 부분도 **임베딩 한계를 넘지 않아야 한다**. 한 chunk가 8K 토큰을 초과하면 임베딩 시 앞부분만 반영되어 검색 정확도 손실.

## 2. Chunker 정책 (P7-V06~V12)

| ID | 정책 | 값 | 적용 위치 |
|---|---|---|---|
| P7-V06 | SPLIT_THRESHOLD | 10,000 tokens | 섹션 토큰 합계가 이 값 초과 시 paragraph 단위 split 트리거 |
| P7-V07 | SPLIT_TARGET | 2,000 tokens | 분할 시 각 chunk의 목표 크기 |
| P7-V08 | SPLIT_OVERLAP | 100 tokens | 분할 시 chunk 간 오버랩 |
| **P7-V11** | **HARD_MAX** | **6,500 tokens** | 단일 chunk 절대 최대. 단일 paragraph가 이 값 초과 시 행/문자 단위 강제 split. **token 카운트는 실제로 임베딩할 인코더 자신의 토크나이저로 정확 측정한다 (`count_tokens`) — 측정에 사용하는 토크나이저와 임베딩에 사용하는 토크나이저가 다르면 두 수를 동일한 기준으로 비교할 수 없다. 토크나이저를 열지 못하면 세지 않고 `TokenizerUnavailable` 로 멈추며, `estimate_ok=True` 를 명시한 자리에만 `len // 2` 어림을 준다(그 값은 토큰 수가 아니다)** |
| **P7-V12** | EMBEDDING_MODEL | 인코더 선언에서 가져온다 (`embedding_registry`) | 청커는 모델 이름과 한도를 따로 적지 않는다 — 적으면 두 정의가 달라질 수 있다. chunker 정책 변경 시 인코더 선언의 한도와 일치 여부 검증 필수 |

## 3. 거대 paragraph 처리 (P7-V11)

### 3.1 표(table) paragraph 판별

```
pipe_count = text.count('|')
line_count = text.count('\n') + 1
is_table = (pipe_count > 50) and (pipe_count / line_count > 2)
```

→ True 면 행(row) 단위 split. False 면 문자 단위 sliding window split.

### 3.2 행 단위 split (`split_huge_paragraph_by_rows`)

표 paragraph (예: 38.306 §4.2.7.2 BandNR parameters = 100K 토큰):
- 첫 줄(헤더) 보존, 각 chunk에 재포함
- target_tokens 도달 시 split
- 각 chunk: 헤더 + 본문 행들

### 3.3 문자 단위 split (`split_huge_paragraph_by_chars`)

비표 paragraph (예: 38.331 §5.x 거대 절차 본문):
- target_tokens × 4 chars sliding window
- overlap_tokens × 4 chars 오버랩
- 위 수치는 문자창의 목표다. 최종 HARD_MAX는 실제 토큰으로 다시 검사하며, 문자창의 목표·겹침 수치가 실제 토큰 수와 정확히 같다는 뜻은 아니다.

### 3.4 섹션 split 의 짧은 앞 조각 (`split_giant_section_v2`)

섹션을 SPLIT_TARGET 단위로 나눌 때, 쌓인 글에 다음 문단을 더하면 목표를 넘는 순간 쌓인 글을 한 청크로 내보내고 끝의 SPLIT_OVERLAP 만큼을 다음 청크 앞에 다시 싣는다. 쌓인 글 전체가 오버랩 크기 안에 들면 내보낸 청크는 다음 청크 안에 통째로 다시 들어 있는 중복 조각이 된다. 그래서 이때는 내보내지 않고 다음 문단과 합친다. 합친 글이 HARD_MAX 를 넘으면 그대로 내보낸다(오버랩도 HARD_MAX 앞에서는 버려진다).

> 주의: 이 경우는 거대 표 바로 앞의 표 제목 한 줄이나 짧은 도입 문장에서 생긴다. 예: 38.521-3 §5.5B.4.2 는 표 제목만 든 청크(18 토큰)와 같은 제목 + 표 청크로 갈렸다. 고치기 전 RAN4·RAN5 TS 청크에서 표 제목만 든 청크가 최신 층 58개 · Release 층 81개였고, RAN1·RAN2 는 0개였다. 같은 함수를 쓰는 email 적재기(`scripts/tsg/RAN/email/RAN{N}/phase-{2,3}/qdrant/`)도 다음 적재 때 같은 규칙을 따른다.

### 3.5 원문 자체가 짧거나 다른 절만 참조하는 경우

청크 길이만으로 본문을 삭제하지 않는다. 짧은 정의·수식·요구사항도 근거가 되므로
원문과 절·청크 식별자를 그대로 저장한다. §3.4의 분할 부산물 처리와 구분한다.

TS 검색 검증기와 게시판 검색 드라이버는 기본 검색에서 본문 전체가 다른 절을
가리키는 문장인지 확인한다. 합성 예문 `Example input processing is described
in clause 7.4.3.`은 참조 대상으로 `7.4.3`을 기록하고, 기본 답변 근거에서는 제외한다.
`See clause …`, `… is described/specified/defined/given in clause …`와 같은 완전한
참조 문장만 이 규칙에 해당한다. 설명 본문과 참조 문장이 함께 있는 청크는 유지한다.

요청한 결과 수보다 많은 후보를 조회해 본문을 선택한다. 후보 수는
`min(512, max(32, top * 8))`이고, `top`은 1~512의 정수다. 후보 안에 적합한 본문이
없으면 빈 결과를 반환한다. 게시판 probe에 `"include_references": true`를 지정하면
참조 문장도 원래 점수와 순서로 조회할 수 있다. 결과의 `evidence_kind`와
`reference_targets`가 이 구분을 기록한다. 원본 텍스트·식별자·벡터는 변경하지 않는다.
참조 대상 절의 본문이 필요하면 해당 절을 별도로 조회해 확인한다.

이 선택 규칙은 참조 문장이 상위 결과를 차지하는 경로를 다룬다. 전체 검색 품질은
WG별 CQ로 평가하며, 소량 smoke는 고정 TS 한 질의에 대해 상위 5개 본문 결과의
예상 절 검색 재현율을 검사한다. 이 결과를 전체 규격의 검색 성능으로 해석하지 않는다.

## 4. ASN.1 섹션 처리 (별도 컬렉션 적재)

### 4.1 main 에서 일괄 제외하던 처리의 문제

이전 처리: 38.331 ASN.1 760개 섹션을 main chunks 에서 일괄 제외 (대시 접두사 헤딩 감지 → continue).

**문제점** (4Q usecase 평가에서 검출):
- LTM-Config / CodebookConfig / TCI-State / BeamFailureRecoveryConfig IE 본문 0건 검색
- 외부 LLM(Claude) 대비 Coverage 약점
- "What fields does LTM-Config IE contain?" 같은 쿼리 답변 불가

### 4.2 별도 컬렉션 적재

| 컬렉션 | 적재 대상 |
|---|---|
| `ran{N}_ts_sections` (main) | ASN.1 헤딩 + level/parent 메타만 보존 (본문 제외, 기존과 동일) |
| **`ran{N}_ts_asn1_chunks`** | **IE 단위 본문 (SEQUENCE/CHOICE/ENUMERATED/INTEGER 등) 적재** |

### 4.3 ASN.1 IE 추출 절차

```python
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.chunker import HARD_MAX_DEFAULT
# (별도 라이브러리 또는 phase-7 스크립트에서 ASN.1 추출)

# 1. docx의 ASN.1 IE SEQUENCE/CHOICE/ENUMERATED 정의 block 추출
# 2. 각 IE를 1 chunk로:
#    chunkId: "{spec}-asn1-{IE_NAME}-001"
#    sectionTitle: "{IE_NAME} IE"
#    text: ASN.1 SEQUENCE { ... } 본문
#    payload.asn1: {ieName, ieKind}
# 3. 새 컬렉션 `ran{N}_ts_asn1_chunks` 적재 + sparse(BM25) hybrid retrieval 권장
```

### 4.4 제공 보조 파이프라인의 적용 범위

| WG | ASN.1 IE 적재 | 그 밖의 보조 적재 |
|---|---|---|
| RAN1 | 제공 실행 단계의 적용 대상 밖 | 제공 단계 없음 |
| RAN2 | 38.331·38.355 | IE 설명·Capability 행 |
| RAN3 | 38.413·38.423·38.473·38.463을 추출 대상 목록으로 사용. 실제 추출량은 입력 판본에 따라 확인 | — |
| RAN4 | 제공 실행 단계의 적용 대상 밖 | 제공 단계 없음 |
| RAN5 | 제공 실행 단계의 적용 대상 밖 | IE 설명 |

실행 단계 선택은 `run_phase7_auxiliary.py`의 `AUX_STEPS`와 각 추출기의 대상 목록을 따른다. 새 규격·WG를 추가할 때는 원문 형식, 컬렉션 선언과 회귀 검증도 함께 확장한다.

## 5. 검증 (Phase-7 완료 게이트)

### 5.1 G1+G2 (필수 PASS)

`scripts/common/validation/validate_chunk_quality.py --wg {WG}`:
- G1: 청크 본문을 공용 토크나이저로 다시 세어 max ≤ HARD_MAX 확인
- G2: violations (token > HARD_MAX) = 0 건

### 5.2 G3 (RAN2/3/4/5 권장)

검증기는 선언된 ASN.1 별도 컬렉션의 존재·건수를 참고 정보로 보고한다. 핵심 IE 회귀 검색은 해당 WG의 CQ에서 별도로 실행한다. 실제 보조 적재 지원 범위는 §4.4를 따른다.

### 5.3 P7 완료 선언 조건

위 G1+G2 PASS, G3는 권장. 미통과 시 phase-7 "Complete" 선언 금지.

## 6. 재발 방지 게이트 적용

### 6.1 신규 spec 추가 시

1. 청커 실행·적재 후 `validate_chunk_quality.py --wg {WG}`를 실행해 실제 컬렉션의 본문을 검증한다.
2. violations > 0 → 작업자에게 경고 + 거대 chunk root cause 자동 분류 (표/Annex/거대 단락 등)
3. PASS 못 하면 Phase-7 산출물 commit 금지

### 6.2 chunker 코드 수정 시

1. 5 WG 동시 영향 검증 (1개 WG만 통과는 부족)
2. `chunker.py` 통합 라이브러리 수정 → 5 WG 자동 반영
3. 단위 테스트 (P7-V06~V12 정책 모두 검증)

본문이 `text` 또는 `content`에 저장된 경우 검증과 재분할은 같은 필드를 사용한다.
`text`가 공백이고 `content`에 본문이 있으면 `content`를 검사한다. 본문 필드는 문자열
또는 null을 사용한다. 새 분할이 생겼을 때 문서 안의 청크 번호를 다시 매기며,
이미 한도 안에 있는 목록은 기존 번호를 유지한다.

### 6.3 임베딩 모델 변경 시

1. [로컬 임베딩 모델 안내](../../../common/process/internal_embedding_guide.md)에 따라 인코더 선언·컬렉션 매핑·질의 인코더를 맞춘다. 공용 청커는 현재 `bge-m3` 선언의 토크나이저를 사용하므로, 새 모델을 선택하면 청킹·검증에서도 같은 토크나이저와 한도를 사용하는지 확인한다.
2. `chunker.HARD_MAX_DEFAULT`(P7-V11) 가 새 한계에 대해 여전히 안전 마진 안에 있는지 확인한다 — 한도는 chunker 한 곳에서만 관리한다
3. 새 모델로 파싱·재분할한 작은 세트를 별도 컬렉션에 적재해 검증한 뒤 범위를 넓힌다. 모델 변경과 기존 벡터의 재구축은 임베딩 안내의 전환 절차에 따라 수행한다.

## 7. 변경 이력

| 일자 | 변경 | 사유 |
|---|---|---|
| 2026-04-29 | 본 표준 신설 | 4Q usecase 평가에서 chunker 결함 검출 → 5 WG 통합 점검 결과 748개 chunk가 임베딩 한계 초과 → systemic 표준 필요 |
| 2026-04-29 | P7-V11 (HARD_MAX) / P7-V12 (EMBEDDING_MODEL) 신설 | 단일 paragraph가 임베딩 한계 초과해도 split 안 되던 결함 보강 |
| 2026-04-29 | ASN.1 섹션 처리: main 에서 일괄 제외(skip) → 별도 컬렉션 적재 | 38.331 760 섹션 일괄 제외로 인한 IE 본문 검색 누락 결함 보강 |
| 2026-10-14 | §3.4 섹션 split 의 짧은 앞 조각을 다음 문단과 합침 | 오버랩으로 다음 청크에 통째로 다시 실리는 표 제목만 든 청크 제거 |

## 8. 참조

- `scripts/common/common/chunker.py` (구현 라이브러리)
- `scripts/common/validation/validate_chunk_quality.py` (재발 방지 게이트)
- `docs/tsg/RAN/formal/RAN{N}/phase-7/design-spec/tdoc_vectordb_specs(TS).md` (각 WG의 phase-7 spec — 본 표준에 일치하도록 정정)
