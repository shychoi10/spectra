# Step-1: TR Parsing & JSON-LD Generation

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

RAN2 관련 TR 8개 문서에서 메타데이터(scope, conclusions, version, status)를 추출하고, TR-TS 영향 매핑 CSV와 결합하여 JSON-LD 인스턴스를 생성한다.

`scope`와 `conclusions`는 해당 절의 첫 10문단을 이어 붙여 최대 800자까지 저장한다. 이 단계는 제목·판본·RP 번호·참고 TR 등의 문서 메타데이터를 생성하며, 표 셀의 상세 내용과 그림·수식의 실제 모양은 로컬 원문 DOCX에서 확인한다.

## Stage

| Stage | 내용 |
|-------|------|
| 1-1 | TR 문서 파싱 |
| 1-2 | JSON-LD 인스턴스 생성 |

---

## Stage 1-1: TR 문서 파싱

### 파싱 전략

TR 문서의 Heading 구조에서 메타데이터를 추출:
- **trNumber**: TR 디렉토리 이름에서 추출 (예: `38744` → `38.744`)
- **scope**: "Scope" Heading 아래 본문
- **conclusions**: "Conclusions" Heading 아래 본문 (없으면 null)
- **trVersion**: 표지 첫 줄 `3GPP TR XX.YYY VN.x.y` 를 먼저 쓰고, 표지에서 못 읽으면 파일명 코드(TS 21.801 규칙)로 변환한 값을 쓴다
- **targetRelease**: 표지의 `(Release N)` 을 먼저 쓰고, 표지에서 못 읽으면 파일명 코드에서 변환한 값을 쓴다
- **trTitle**: 표지 제목을 먼저 쓰고, 없으면 Scope 의 `Study on/of ...` 문장, 문서 앞 50문단의 같은 패턴, Scope 첫 문장 순으로 쓴다
- **trStatus**: 버전과 TR 번호로 판단 (아래 표)

### 입력

```
ontology/input/tsg/RAN/formal/TR/RAN2/38.xxx/
```

8개 TR 문서 (전부 .docx)

> 주의: 본문 docx 를 고르기 전에 표지 이름(`scripts/tsg/RAN/formal/common/docx_pick.py` 의 `COVER_NAME`)의 파일을 후보에서 뺀다. 표지 이름에도 TR 번호가 들어 있어 이름 · 순서 규칙만으로는 표지가 뽑힐 수 있어서다. 후보가 모두 표지면 그대로 고른다. 같은 폴더에 정리판(이름 끝 `cl`)이 함께 있으면 그 짝인 수정 표시판(이름 끝 `rm`, 변경 추적이 든 판)도 본문 후보에서 뺀다(`docx_pick.prefer_body`). 수정 표시판은 삭제된 글을 `w:del` 로 포함하고 있어 본문으로 읽으면 지운 문장까지 섞이기 때문이다. TR 입력(RAN1~5 · TSG RAN)에서 이런 짝은 RAN1 `38760-1-010_rm/_cl` 하나다. TS 쪽 짝인 RAN3 `38.475-030 rm/cl` 은 `Rel-*` 디렉토리 밖에 있어 TS 파서가 읽지 않는다.

### 추출 속성

| 속성 | 추출 방법 | 커버리지 |
|------|----------|---------|
| scope | "Scope" Heading 본문 | 8/8 (100%) |
| conclusions | "Conclusions" Heading 본문 | 6/8 (75%) |
| trVersion | 표지, 없으면 파일명 코드 | 8/8 (100%) |
| targetRelease | 표지, 없으면 파일명 코드 | 8/8 (100%) |
| trStatus | 버전 · TR 번호 판단 | 8/8 (100%) |
| trTitle | 표지 제목 우선 | 8/8 (100%) |
| referencesTR | "References" Heading 본문의 `TR \d{2}.\d{3}` 중 이 코퍼스에 있는 TR | 0/8 (References 절 8/8 탐지, 코퍼스 안 인용 0) |

`studyItemRpNumber` · `workItemRpNumber` 는 Scope 와 본문 모든 문단에서 `RP-NNNNNN` 을 찾아 정한다. RP 번호가 하나뿐이고 LS·Liaison 표지가 없는 문단만 본다. 그 문단에 SID·Study Item 표지만 있으면 Study Item 후보, WID·Work Item 표지만 있으면 Work Item 후보다(둘 다 있거나 둘 다 없으면 후보가 아니다). 한 역할의 후보 번호가 정확히 하나일 때만 그 값을 쓰고, 둘 이상이거나 없으면 비운다. 같은 번호가 두 역할의 후보이면 둘 다 비운다. 번호가 몇 번째로 나왔는지는 역할을 정하지 않는다.

### 버전 추출 규칙

3GPP 파일명 코드 (TS 21.801): `{spec}-{code}{y}{z}.docx` → 버전 `{release}.{y}.{z}`. 지금 8개 TR 은 표지 버전과 파일명 코드 버전이 같다.

| TR | 파일명 코드 | 버전 | Release |
|----|-------------|------|---------|
| 38.744 | j01 | 19.0.1 | Rel-19 |
| 38.804 | e00 | 14.0.0 | Rel-14 |
| 38.822 | j00 | 19.0.0 | Rel-19 |
| 38.825 | g00 | 16.0.0 | Rel-16 |
| 38.832 | h00 | 17.0.0 | Rel-17 |
| 38.835 | i01 | 18.0.1 | Rel-18 |
| 38.836 | h00 | 17.0.0 | Rel-17 |
| 38.874 | g00 | 16.0.0 | Rel-16 |

### trStatus 판단 규칙

`infer_tr_status()` 가 아래 순서로 판단한다. conclusions 유무는 판단에 쓰지 않는다.

| 조건 | trStatus | 해당 TR |
|------|----------|---------|
| 버전 major 가 0 | Draft | 없음 |
| TR 번호가 38.744 | Living | 38.744 |
| 그 외 | Completed | 38.804, 38.822, 38.825, 38.832, 38.835, 38.836, 38.874 |

### 설계 결정: Conclusions 부재 TR

38.804(Study on New Radio Access Technology Radio Interface Protocol Aspects), 38.822(NR UE feature list) 2개 TR에 Conclusions 섹션이 구조적으로 없음. RAN1에서는 26개 TR 중 대부분 존재했으나 RAN2는 8개 중 2개 없음 (25%). Spec §6에서 conclusions Cardinality를 0..1로 정의.

### 출력

`ontology/output/tsg/RAN/formal/parsed_tr/RAN2/tr_documents.json`

---

## Stage 1-2: JSON-LD 인스턴스 생성

### 입력

- `ontology/output/tsg/RAN/formal/parsed_tr/RAN2/tr_documents.json`
- `ontology/input/tsg/RAN/formal/TR/RAN2/tr_impact_mapping.csv` (15행)

### TR-TS 영향 매핑 CSV

이 CSV 는 사람이 손으로 작성한 입력이다. Impact 섹션이 8개 TR 중 3개에만 있어 당시 문서에서 자동 추출할 수 없었다. TSG_RAN 은 같은 영향 관계를 코퍼스 근거에 `05_adjudicate_grounded_impact.py`의 결정론적 규칙을 적용해 만든다(판정 시 런타임 LLM 호출 0).

| impactType | 건수 | 설명 |
|------------|------|------|
| ExtendSection | 10 | 기존 TS 섹션 확장 |
| NewTS | 4 | 새 TS 생성 (38.804 → 38.300 · 38.321 · 38.306 · 38.331) |
| NoChange | 1 | 영향 없음 (38.832, 대상 TS 없음) |

`impactsSection` 열은 15행 모두 비어 있어 TRImpact 에 affectedSection 이 들어가지 않는다.

생성기는 CSV 에 아래 결함이 있으면 그 행을 밝히고 멈춘다. 건너뛰거나 덮어쓰면 영향 항목 하나가 누락되어도 드러나지 않기 때문이다.

- 머리줄보다 열이 많은 행(설명 안의 쉼표를 따옴표로 감싸지 않은 경우). 그대로 읽으면 설명이 쉼표 앞에서 잘린다
- NoChange 가 아닌데 `impactsSpec` 이 빈 행
- `trImpactId` 가 겹치는 행. 적재기가 `trImpactId` 로 MERGE 하므로 하나로 합쳐진다

이전 구축 입력에서는 설명에 포함된 쉼표를 따옴표로 감싸지 않아 열 수가 늘어난 행이 있었다. 현재 생성기는 이런 행을 명시적으로 거절한다. 각 PC에서 CSV를 준비할 때 쉼표가 든 설명 전체를 따옴표로 감싸고, 이전에 적재한 설명이 잘렸다면 입력을 바로잡은 뒤 생성·적재를 다시 실행한다.

### ID 패턴

| 클래스 | 패턴 | 예시 |
|--------|------|------|
| TechnicalReport | `tr:{trNumber}` | `tr:38.744` |
| TRImpact | `impact:{trNumber}-{specNumber}` | `impact:38.744-38.331` |

### 생성 결과

| 인스턴스 | 수량 |
|----------|------|
| TechnicalReport | 8 |
| TRImpact | 14 (NoChange 1건 제외) |
| **총계** | **22** |

### 출력

- `ontology/output/tsg/RAN/formal/instances/phase-5/RAN2/tr_ontology.jsonld`

## 스크립트

| 스크립트 | 용도 | 실행 순서 |
|----------|------|-----------|
| `scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/01_parse_tr_docs.py` | TR 문서 파싱 | 1번째 |
| `scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/02_generate_tr_jsonld.py` | JSON-LD 생성 | 2번째 |

## 실행 방법

```bash
# 1. TR 문서 파싱
python scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/01_parse_tr_docs.py

# 2. JSON-LD 생성
python scripts/tsg/RAN/formal/RAN2/phase-5/tr-parser/02_generate_tr_jsonld.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-02 | TR 8개 파싱 완료 (scope 100%, conclusions 75%) |
| 2026-04-02 | TR-TS 영향 CSV 수동 작성 (15행) |
| 2026-04-02 | JSON-LD 생성 완료 (22 인스턴스) |
