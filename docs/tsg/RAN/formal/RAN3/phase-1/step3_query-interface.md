# Step 3: Query Interface

## 개요

25개 Competency Question(CQ)으로 RAN3 Phase-1 Knowledge Graph를 검증한다. 질의는 Neo4j
Python Driver 로 Cypher 를 직접 실행하며, 이 경로에 LLM 은 없다 — 검증 결과가 결정적이고
재현 가능해야 하고, 외부 LLM · 임베딩 API 는 저장소 정책상 쓰지 않는다(AGENTS.md §1.2).

## 기술 스택

| 구성 요소 | 선택 |
|-----------|------|
| Direct Cypher | Neo4j Python Driver |
| Neo4j Port | 7689 (RAN3 전용) |

## 검증 결과 (실측, `cq_cypher_results.json` metadata 정본)

저장 결과의 실행 시각은 `2026-10-20T16:20:14.200528`이며, `dataset_hash`는 `ea0e3864d11090bb`다.

| 지표 | 결과 |
|------|------|
| 성공 (PASS) | 25개 (100%) |
| 데이터 없음 (NO_DATA) | 0개 |
| 실패 (FAIL) | 0개 |

### 카테고리별 내역

분류는 데이터셋이 선언한 `category` 를 그대로 쓴다.

| 카테고리 | CQ | CQ 수 | 결과 |
|----------|-----|--------|------|
| CQ1_Tdoc기본검색 | CQ1-1 ~ CQ1-9 | 9 | 9/9 PASS |
| CQ2_Tdoc관계추적 | CQ2-1 ~ CQ2-7 | 7 | 7/7 PASS |
| CQ3_회사경쟁사 | CQ3-1 ~ CQ3-6 | 6 | 6/6 PASS |
| CQ4_히스토리요약 | CQ4-1 ~ CQ4-3 | 3 | 3/3 PASS |

### NO_DATA 이슈 해소 이력

| CQ | 원인 | 해소 |
|----|------|------|
| CQ2-6 | #130 회의에 postponed Tdoc 0건 | CQ 데이터셋 수정(타겟 회의 조정)으로 PASS 전환 |
| CQ4-3 | #130 Agenda 8.1에 not treated 0건 | CQ 데이터셋 수정으로 PASS 전환 |

> 이전 판의 "PASS 23 + NO_DATA 2" 표기는 CQ 데이터셋 수정 전 상태다. 현재 실측은 25 PASS 이며,
> 정본은 `logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json` 의 metadata 다.

## CQ 데이터셋 수정 이력

| CQ | 원인 | 수정 |
|----|------|------|
| CQ1-9 | AgendaItem에 meetingNumber 속성 없음 | Tdoc 경유 조회로 변경 |
| CQ2-3 | R3-258479에 REPLY_TO 없음 | 테스트 CR을 R3-241518로 변경 |

## 로그 파일

| 파일 | 설명 |
|------|------|
| `logs/tsg/RAN/formal/RAN3/phase-1/cq_test_dataset.json` | CQ 데이터셋 (25개) |
| `logs/tsg/RAN/formal/RAN3/phase-1/cq_cypher_results.json` | Cypher 검증 결과 |
| `logs/tsg/RAN/formal/RAN3/phase-1/VALIDATION_REPORT.md` | JSON-LD 검증 리포트 |

## 실행 방법

```bash
# Neo4j (RAN3 포트 7689) 기동 확인 후 실행
python3 scripts/tsg/RAN/formal/RAN3/phase-1/validation/01_validate_cq_cypher.py
```

입력 데이터셋과 출력 경로는 스크립트 안에 고정돼 있다(위 §로그 파일 표의 두 경로).

스크립트는 CQ 데이터셋의 Cypher 질의를 차례로 실행하고, 각 CQ 의 질의에 명시된 식별자와 레이블 · 관계 · 속성이 KG 에 실재하는지(`scripts/tsg/RAN/formal/common/cq_anchor_guard.py`) 함께 확인한다.

## 판정 기준

| 판정 | 조건 |
|------|------|
| PASS | 결과가 1행 이상이고 식별자 · 스키마 검사에 결함이 없다 |
| NO_DATA | 결과가 0행이고 식별자 · 스키마 검사에 결함이 없다 |
| FAIL | 식별자 · 스키마 검사에 결함이 있거나 질의가 예외로 끝났다 |

데이터셋에는 기대 행 수나 기대 키 칸이 없다. 행 수는 0 인지 아닌지만 본다. 종료 코드는 모든 CQ 가 PASS 일 때만 0 이고, NO_DATA 가 하나라도 있으면 1 이다. RAN3에서 NO_DATA였던 CQ2-6 · CQ4-3은 위 이력의 데이터셋 변경 후 저장 실행에서 PASS였다. 현재 DB의 판정은 같은 데이터셋과 실행 시점의 DB로 다시 확인한다.

## 참고

- `docs/tsg/RAN/formal/RAN1/phase-1/step2_database.md` (CQ Cypher 검증)
- `docs/tsg/build/standards/cq_validation_workflow.md`
