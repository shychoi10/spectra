# Step-1: TR Parsing & JSON-LD Generation

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

RAN3 관련 TR 12개 문서에서 메타데이터(scope, conclusions, version, status)를 추출하고, TR-TS 영향 매핑 CSV와 결합하여 JSON-LD 인스턴스를 생성한다.

## Stage

| Stage | 내용 |
|-------|------|
| 1-1 | TR 문서 파싱 |
| 1-2 | JSON-LD 인스턴스 생성 |

---

## Stage 1-1: TR 문서 파싱

### 파싱 전략

TR 문서의 Heading 구조에서 메타데이터를 추출:
- **trNumber**: TR 디렉토리 이름에서 추출 (예: `38743` → `38.743`, `38.760-3` 은 그대로)
- **scope**: "Scope" Heading 아래 본문
- **conclusions**: "Conclusions" Heading 아래 본문 (없으면 null)
- **trVersion**: 표지 첫 줄 `3GPP TR XX.YYY VN.x.y` 를 먼저 쓰고, 표지에서 못 읽으면 파일명 코드(TS 21.801 규칙)로 변환한 값을 쓴다
- **targetRelease**: 표지의 `(Release N)` 을 먼저 쓰고, 표지에서 읽지 못하면 파일명 코드에서 변환한 값을 쓴다. 표지에서 판본과 Release를 모두 읽으면 두 값을 함께 우선한다
- **trTitle**: 표지 제목을 먼저 쓰고, 없으면 Scope 의 `Study on/of ...` 문장 등 본문에서 찾는다
- **trStatus**: 버전으로 판단 (아래 표)

### 입력

```
ontology/input/tsg/RAN/formal/TR/RAN3/38.xxx/
```

12개 TR 문서 (전부 .docx)

### 추출 속성

| 속성 | 추출 방법 | 커버리지 |
|------|----------|---------|
| scope | "Scope" Heading 본문 | 12/12 (100%) |
| conclusions | "Conclusions" Heading 본문 | 10/12 (38.801 · 38.821 없음) |
| trVersion | 표지, 없으면 파일명 코드 | 12/12 (100%) |
| targetRelease | 표지, 없으면 파일명 코드 | 12/12 (100%) |
| trStatus | 버전 판단 | 12/12 (100%) |
| trTitle | 표지 제목 우선 | 12/12 (100%) |
| referencesTR | "References" Heading 본문의 `TR \d{2}.\d{3}` 중 이 코퍼스에 있는 TR | 2/12 (38.806 · 38.816 → 38.801) |

`studyItemRpNumber` · `workItemRpNumber` 는 Scope 와 본문 모든 문단에서 `RP-NNNNNN` 을 찾아 정한다. RP 번호가 하나뿐이고 LS·Liaison 표지가 없는 문단만 본다. 그 문단에 SID·Study Item 표지만 있으면 Study Item 후보, WID·Work Item 표지만 있으면 Work Item 후보다(둘 다 있거나 둘 다 없으면 후보가 아니다). 한 역할의 후보 번호가 정확히 하나일 때만 그 값을 쓰고, 둘 이상이거나 없으면 비운다. 같은 번호가 두 역할의 후보이면 둘 다 비운다. 번호가 몇 번째로 나왔는지는 역할을 정하지 않는다.

### 본문 docx 선택

`select_main_docx()` 는 표지 첫 줄이 `3GPP TR XX.YYY VN.x.y` 인 파일을 먼저 고르고, 없으면 이름에 `presentation` 이 들어간 파일과 표지 파일을 뺀 나머지 가운데 이름이 가장 짧은 파일을 고른다. 지금 입력에서 파일이 둘 이상인 TR 폴더는 38.760-3 하나다.

> 주의: 본문 docx 를 고르기 전에 표지 이름(`scripts/tsg/RAN/formal/common/docx_pick.py` 의 `COVER_NAME`)의 파일을 후보에서 뺀다. 표지 이름에도 TR 번호가 들어 있어 이름 · 순서 규칙만으로는 표지가 뽑힐 수 있어서다. 후보가 모두 표지면 그대로 고른다. 이 WG 입력에서는 38.760-3 폴더의 `R3-262009_TR38.760-3 (cover page).docx` 가 그런 표지이고, 선택은 지금과 같다(`Draft_38.760-3 V0.5.1.docx`). 같은 폴더에 정리판(이름 끝 `cl`)이 함께 있으면 그 짝인 수정 표시판(이름 끝 `rm`, 변경 추적이 든 판)도 본문 후보에서 뺀다(`docx_pick.prefer_body`). 수정 표시판은 삭제된 글을 `w:del` 로 포함하고 있어 본문으로 읽으면 지운 문장까지 섞이기 때문이다. TR 입력(RAN1~5 · TSG RAN)에서 이런 짝은 RAN1 `38760-1-010_rm/_cl` 하나다. TS 쪽 짝인 RAN3 `38.475-030 rm/cl` 은 `Rel-*` 디렉토리 밖에 있어 TS 파서가 읽지 않는다.

### trStatus 판단 규칙

| 조건 | trStatus | 해당 TR |
|------|----------|---------|
| 버전 major 가 0 | Draft | 38.760-3 (0.5.1) |
| 그 외 | Completed | 나머지 11개 |

RAN3 입력에는 Living TR 이 없어 Living 분기를 두지 않는다.

### 출력

`ontology/output/tsg/RAN/formal/parsed_tr/RAN3/tr_documents.json`

---

## Stage 1-2: JSON-LD 인스턴스 생성

### 입력

- `ontology/output/tsg/RAN/formal/parsed_tr/RAN3/tr_documents.json`
- `ontology/input/tsg/RAN/formal/TR/RAN3/tr_impact_mapping.csv` (19행)

### TR-TS 영향 매핑 CSV

이 CSV 는 사람이 손으로 작성한 입력이다. Impact 섹션이 일부 TR 에만 있어 당시 문서에서 자동 추출할 수 없었다. TSG_RAN 은 같은 영향 관계를 코퍼스 근거에 `05_adjudicate_grounded_impact.py`의 결정론적 규칙을 적용해 만든다(판정 시 런타임 LLM 호출 0).

| impactType | 건수 | 설명 |
|------------|------|------|
| ExtendSection | 14 | 기존 TS 섹션 확장 |
| NewTS | 4 | 새 TS 생성 |
| NoChange | 1 | 영향 없음 (38.856) |

`impactsSection` 열은 19행 모두 비어 있어 TRImpact 에 affectedSection 이 들어가지 않는다.

생성기는 CSV 에 아래 결함이 있으면 그 행을 밝히고 멈춘다. 건너뛰거나 덮어쓰면 영향 기록 하나가 별도 경고 없이 누락되기 때문이다.

- 머리줄보다 열이 많은 행(설명 안의 쉼표를 따옴표로 감싸지 않은 경우). 그대로 읽으면 설명이 쉼표 앞에서 잘린다
- NoChange 가 아닌데 `impactsSpec` 이 빈 행
- `trImpactId` 가 겹치는 행. 적재기가 `trImpactId` 로 MERGE 하므로 하나로 합쳐진다

### ID 패턴

| 클래스 | 패턴 | 예시 |
|--------|------|------|
| TechnicalReport | `tr:{trNumber}` | `tr:38.743` |
| TRImpact | `impact:{trNumber}-{specNumber}` | `impact:38.743-38.423` |

### 생성 결과

| 인스턴스 | 수량 |
|----------|------|
| TechnicalReport | 12 |
| TRImpact | 18 (NoChange 1건 제외) |
| **총계** | **30** |

### 출력

- `ontology/output/tsg/RAN/formal/instances/phase-5/RAN3/tr_ontology.jsonld`

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/01_parse_tr_docs.py` | TR 문서 파싱 | 1번째 |
| `scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/02_generate_tr_jsonld.py` | JSON-LD 생성 | 2번째 |

## 실행 방법

```bash
# 1. TR 문서 파싱
python scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/01_parse_tr_docs.py

# 2. JSON-LD 생성
python scripts/tsg/RAN/formal/RAN3/phase-5/tr-parser/02_generate_tr_jsonld.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | TR 12개 파싱 완료 (scope 83%, conclusions 67%) |
| 2026-04-06 | TR-TS 영향 CSV 수동 작성 (19행) |
| 2026-04-06 | JSON-LD 생성 완료 (30 인스턴스) |
