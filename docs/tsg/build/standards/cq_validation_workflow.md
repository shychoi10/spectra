# 업무 질문과 Cypher의 사전 점검

답할 수 있어야 하는 질문(Competency Question, CQ)과 그 질문에 사용하는 Cypher를 점검하는 절차입니다.

> 이 문서는 RAN1 KG에서 워크플로우 질문·Cypher를 사전 점검하는 절차다. VDB 검색 평가는 해당 Phase의 별도 CQ와 독립적인 기대 결과를 사용한다. 두 평가의 목적과 판정 기준은 [검색 평가 안내](../known-limitations/vdb_semantic_search_evaluation.md)에서 확인한다.

---

## 프로세스 개요

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  1. 질문    │ →  │  2. Pre-    │ →  │  3. 0건    │ →  │  4. 재검증  │
│     설계    │    │   flight    │    │    수정    │    │             │
└─────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
```

---

## Step 1: 질문 설계

### 1.1 워크플로우 JSON 작성

질문은 워크플로우 JSON(`logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json`의 `workflows` 배열)에 적는다. 아래는 그 배열에 넣을 항목 하나의 예시다.

```json
{
  "workflow_id": "WF_EXAMPLE",
  "name": "예시 워크플로우",
  "level": "...",
  "persona": "HW엔지니어",
  "scenario": "PDCCH blind decoding 구현을 위한 표준 현황 파악",
  "questions": [
    {
      "step": 1,
      "question": "PDCCH blind decoding 관련 표준 합의 내용 목록을 보여줘",
      "expected_output": "PDCCH blind decoding 관련 Agreement 목록"
    }
  ]
}
```

Step 마다 근거를 꺼내는 Cypher 는 `scripts/common/cq/workflow/workflow_cypher_queries.py` 의 `WORKFLOW_CYPHER_QUERIES[workflow_id][step]` 에 적는다. 두 자리의 (워크플로우, Step) 키는 일대일이어야 하고, 어긋나면 Step 2 의 검증기가 KG 에 붙기 전에 종료 코드 2 로 멈춘다.

### 1.2 설계 원칙

| 원칙 | 설명 |
|:-----|:-----|
| **데이터 범위 확인** | 목표 질문에 필요한 자료가 구축 범위에 포함되는지 먼저 확인하고, 자료 부재와 검색·쿼리 오류를 구분 |
| **도메인 용어 확장** | 사용자 용어 → TS 실제 용어 매핑 고려 |
| **자연스러운 Step 수** | 시나리오에 맞는 자연스러운 질문 흐름 (4개로 강제 X) |
| **페르소나 기반** | 실제 사용자 역할 기반 질문 설계 |

---

## Step 2: Pre-flight Validation

### 2.1 실행 명령

저장소 루트에서 설치 가상환경을 선택하고, 앞에서 작성한 JSON 파일을 지정한다.

```bash
PY="$PWD/scripts/common/bootstrap/.venv-cpu/bin/python" # CPU 프로필
# GPU 프로필로 설치했다면 다음 경로를 사용합니다.
# PY="$PWD/scripts/common/bootstrap/.venv/bin/python"
"$PY" -B scripts/common/cq/workflow/validate_workflow_cq.py \
  logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json
```

인자를 주지 않으면 위 기본 JSON 을 쓴다. Cypher 는 RAN1 KG 에 실행하고, 리포트는 `logs/common/cq-workflow/cq_validation_report.md` 에 덮어쓴다. FAIL · ERROR 가 있으면 종료 코드 1 이다.

### 2.2 검증 항목

| 상태 | 조건 | 의미 |
|:-----|:-----|:-----|
| ✅ PASS | 결과 ≥ 3건 | 충분한 데이터 |
| ⚠️ WARN | 결과 1-2건 | 확인 필요 |
| ❌ FAIL | 결과 0건 | **수정 필수** |
| 💥 ERROR | 쿼리 실행 오류 | 문법·권한·연결 등 실제 오류 원인 확인 |

건수와 별개로 `ORDER BY ... ASC` 가 있으면 정렬 경고를 붙인다(시간 정렬의 기본은 최신 우선 DESC, [`query_standards.md`](../../../capability/answer/standards/query_standards.md)). 그 Step 의 질문에 "오래된 · 역사 · 처음" 같은 말이 있으면 경고하지 않는다. 경고가 붙은 Step 은 PASS 여도 리포트의 「수정 필요 항목」에 실린다.

### 2.3 출력 예시

```
검증 중: WF_HW_PDCCH
  Step 1: ✅ 결과 15건 - OK
  Step 2: ✅ 결과 20건 - OK
  Step 3: ❌ 결과 0건 - 쿼리 또는 질문 수정 필요

리포트 저장: logs/common/cq-workflow/cq_validation_report.md
```

---

## Step 3: 0건 항목 수정

### 3.1 원인 분석

| 원인 유형 | 예시 | 해결책 |
|:---------|:-----|:------|
| **용어 불일치** | "beam" 검색 → 0건 | 동의어 확장 (TCI, QCL, spatial) |
| **데이터 부재** | CSI+Samsung+Cross-Spec 교집합 | 원래 질문의 부재를 기록하고, 목적에 따라 수집 범위 확장 또는 별도 질문 설계 |
| **쿼리 오류** | 관계명/속성명 오타 | TTL 스키마 확인 |

### 3.2 도메인 용어 확장 활용

저장소 루트에서 `scripts/tsg/RAN/domain-vocab/`을 import 경로에 추가한다. 반환되는 용어는 해당 WG 사전의 현재 내용에 따른다.

```python
import sys
sys.path.insert(0, "scripts/tsg/RAN/domain-vocab")
from domain_utils import expand_search_term, get_ts_terms

# 사용자 용어 → TS 용어 확인
print(get_ts_terms("beam"))
# → ['TCI', 'QCL', 'spatial relation', 'CSI-RS', 'SSB', ...]

# Cypher 정규식 확장 (각 용어는 re.escape 로 이스케이프된다)
pattern = expand_search_term("beam")
# → "(beam|TCI|QCL|spatial\ relation|CSI\-RS|SSB|...)"
```

### 3.3 수정 유형

| 유형 | 언제 | 예시 |
|:-----|:-----|:-----|
| **쿼리 수정** (`workflow_cypher_queries.py`) | 용어 불일치 | `=~ '(?i).*beam.*'` → `=~ '(?i).*(TCI\|QCL).*'` |
| **별도 질문 설계** (워크플로우 JSON) | 사용 목적상 더 넓은 범위도 유용한 경우 | 원래 질문의 자료 부재를 기록하고, 별도 질문으로 "Samsung 전체 CR" 추가 |

---

## Step 4: 재검증

수정 후 다시 Pre-flight Validation 실행:

```bash
"$PY" -B scripts/common/cq/workflow/validate_workflow_cq.py
```

**사전 점검 기준**: FAIL·ERROR가 있으면 종료 코드 1, PASS·WARN만 있으면 0이다. WARN·정렬 경고의 근거를 확인하고 실제 업무 질문을 충족하는지 판정한다. 이 종료 코드는 Phase 전체 CQ의 완료 판정과 구분한다.

### Cypher 기반 CQ의 반환 조건

`scripts/common/bootstrap/seeds/formal-cq/`의 Phase별 CQ는 각 WG 검증기에서 실행한다. 이 중 Cypher 기반 검증기는 위 워크플로우의 사전 점검과 별도로 `cq_anchor_guard.py`를 통해 식별자·스키마·문서 역할 및 문항에 선언한 반환 조건을 검사한다. 벡터 검색 CQ는 해당 검증기의 검색 지표와 판정 조건을 따른다. Cypher 조회에서는 결과 행이 있다는 사실과 질문에서 요구한 값이 맞다는 사실을 함께 확인한다.

| CQ 필드 | 검사 조건 |
|:--------|:----------|
| `nonzero_columns` | 지정한 각 열에서 참으로 평가되는 값이 적어도 한 행에 있어야 한다. |
| `nonnull_columns` | 모든 행에 지정한 열이 있고 그 값이 `null`이 아니어야 한다. |
| `equal_columns` | `[["linked", "total"]]`처럼 열 이름 쌍을 지정한다. 모든 행의 두 값이 같은 숫자 타입과 값이어야 하며, 불리언·문자열·누락·`null`·비유한 실수는 거절한다. |
| `true_columns` | `["found"]`처럼 열 이름을 지정한다. 모든 행의 값이 불리언 `True`여야 한다. |

`equal_columns`·`true_columns` 위반은 CQ ID와 해당 결과 행 번호를 결함에 기록한다. 검증기는 조회 결과의 표본을 예시 답변으로 리포트에 함께 남긴다. 빈 결과의 통과 여부는 `expected_min_rows` 등 해당 검증기의 행 수 기준이 결정한다.

`absent_by_design`은 해당 WG에서 설계상 적재하지 않는 요소를 명시하는 별도 계약이다. 예를 들어 RAN1의 `P3-S8-CQ06`은 RRCParameter 부재를 검사하는 진단이며, RAN2·RAN3의 같은 문항은 `true_columns`로 지정된 IE의 존재를 요구한다. 각 WG의 적재 범위와 문항 정의를 함께 읽는다.

---

## 교훈 (Lessons Learned)

### Issue 1: "beam" 검색 0건

**당시 관측**: 점검한 제목·쿼리 범위에서 "beam" 단독 검색 결과가 0건이었다.
**해결**: 도메인 동의어 확장 (`TCI|QCL|spatial|CSI-RS`)
**분류**: 쿼리 수정 (시스템 개선)

### Issue 2: Samsung CSI CR Cross-Spec 0건

**원인**: Samsung CSI CR(42개)과 Cross-Spec CR(83개) 교집합 없음
**대응**: 더 넓은 질문인 "Samsung 전체 CR Cross-Spec Top 10"을 별도 워크플로우로 설계했다. 원래 CSI 교집합 질문과 새 질문의 대상 범위를 구분해 해석한다.
**분류**: 워크플로우 재설계

---

## 관련 파일

| 구성 요소 | 경로 |
|:---------|:-----|
| Pre-flight 검증 | `scripts/common/cq/workflow/validate_workflow_cq.py` |
| Step 별 Cypher | `scripts/common/cq/workflow/workflow_cypher_queries.py` |
| 도메인 유틸리티 | `scripts/tsg/RAN/domain-vocab/domain_utils.py` |
| 동의어 사전 | `ontology/config/tsg/RAN/formal/{WG}/domain_synonyms.json` (기본 WG: RAN1), 병합 사전은 `ontology/config/domain_synonyms_merged.json` |
| 검증 리포트 | `logs/common/cq-workflow/cq_validation_report.md` |
| 워크플로우 데이터 | `logs/common/cq-workflow/new_algorithm_workflow_cq_sets.json` |

---
