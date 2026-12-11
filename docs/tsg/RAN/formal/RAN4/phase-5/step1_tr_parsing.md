# Step-1: TR Parsing & JSON-LD Generation

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

RAN4 TR 100개 문서에서 메타데이터를 추출하고, TR-TS 영향 매핑과 합쳐 JSON-LD 인스턴스를 생성한다.

## Stage 1-1: TR 문서 파싱

**스크립트**: `scripts/tsg/RAN/formal/RAN4/phase-5/tr-parser/01_parse_tr_docs.py`

| 항목 | 값 |
|------|-----|
| 입력 | `ontology/input/tsg/RAN/formal/TR/RAN4/{38.NNN[-XX[-YY]]}/*.docx` (100개) |
| 출력 | `ontology/output/tsg/RAN/formal/parsed_tr/RAN4/tr_documents.json` |
| Scope 추출 | 100/100 |
| Conclusions 추출 | 14/100 |
| studyItemRpNumber · workItemRpNumber | 53/100 · 18/100 |
| TR 참조(`referencesTR`) | TR 26개가 33건 (자기 자신을 가리키는 3건은 적재 때 빠져 Neo4j `REFERENCES_TR` 은 30건) |

### 본문 docx 선택

폴더에 docx 가 여러 개면 `select_main_docx_filename` 이 고른다. 이름 역순으로 세운 뒤 수정 표시판(`_rm.`)과 Annex 파일은 뒤로, 정리판(`_cl.`)은 앞으로 보내고, 표지 파일은 본문 후보가 남으면 뺀다. 그 순서대로 표지 첫 줄이 「3GPP TR XX.YYY VN.x.y」인 파일을 고르고, 없으면 이름에 presentation 이 없고 표지도 아닌 파일 가운데 이름이 가장 짧은 것을 고른다.

### 추출 속성

| 속성 | 소스 | 방법 |
|------|------|------|
| trNumber | 폴더명 | 38.803, 38.716-01-01 등. 폴더명에 점이 없으면 앞 다섯 자리를 `NN.NNN` 으로 바꾼다 |
| trVersion | 표지 첫 줄, 없으면 파일명 | 표지의 「3GPP TR XX.YYY VN.x.y」를 먼저 쓴다. 표지에 없으면 파일명의 버전 코드를 읽는다(첫 글자 = Release, 둘째 · 셋째 글자 = minor · patch, 각각 0-9 · a-z 를 0-35 로. 예: `38803-e40.docx` → 14.4.0, `fc0` → 15.12.0). 표지는 python-docx 가 틀 안 글을 빠뜨릴 수 있어 `word/document.xml` 을 직접 읽는다 |
| targetRelease | 파일명, 없으면 표지 | 파일명 버전 코드의 첫 글자(`a`~`j` → Rel-10 ~ Rel-19). 코드가 없거나 표에 없는 글자면 표지의 「(Release N)」 줄을 쓴다 |
| trTitle | 표지 | 표지 앞 15문단에서 「3GPP TR」 · 「Technical Report」 · 「3rd Generation Partnership Project」 · 「Technical Specification Group」 줄은 건너뛰고, 「The present document has been」 · 「(Release N)」 · 「3GPP」 같은 줄이 나오기 전까지를 제목으로 모은다. 표지에서 못 읽으면 Scope 의 「Study on/of …」, 「technical report for/on …」, Scope 첫 문장(20자 초과) 순으로 쓰고, 그래도 없으면 「3GPP TR {번호}」 |
| trStatus | trVersion · 번호 | 주 번호 0 → Draft, Living TR 목록(`LIVING_TRS`) → Living, 나머지 → Completed |
| scope | Heading 1 「Scope」 | 첫 10문단을 이어 800자까지 |
| conclusions | Heading 1 「Conclusion…」 · 「Recommendation…」 | 첫 10문단을 이어 800자까지 (없으면 null) |
| studyItemRpNumber · workItemRpNumber | Scope 와 본문 모든 문단 | RP 번호가 하나뿐이고 LS·Liaison 표지가 없는 문단만 본다. 그 문단에 SID·Study Item 표지만 있으면 Study Item 후보, WID·Work Item 표지만 있으면 Work Item 후보다(둘 다 있거나 둘 다 없으면 후보가 아니다). 한 역할의 후보 번호가 정확히 하나일 때만 그 값을 쓰고, 둘 이상이거나 없으면 비운다. 같은 번호가 두 역할의 후보이면 둘 다 비운다. 번호가 몇 번째로 나왔는지는 역할을 정하지 않는다 |
| referencesTR | Heading 1 「References」 | 각 참고문헌 항목의 선두 인용 식별자가 「[3GPP] TR XX.YYY[-NN[-NN]]」이고 코퍼스에 있는 경우만. 기고문 제목에 언급된 TR 번호는 인용 대상 TR로 연결하지 않는다 |

### 멀티파트 TR 처리

| 시리즈 | 파트 수 | trNumber 예시 |
|--------|---------|---------------|
| 38.716 | 5 | 38.716-01-01, 38.716-02-00, ... |
| 38.717 | 7 | 38.717-01-01, 38.717-05-01, ... |
| 38.718 | 4 | 38.718-00-02, 38.718-01-01, ... |
| 38.719 | 4 | 38.719-00-00, 38.719-03-01, ... |
| 38.817 | 2 | 38.817-01, 38.817-02 |


## Stage 1-2: TR-TS 영향 분석

**데이터**: `ontology/input/tsg/RAN/formal/TR/RAN4/tr_impact_mapping.csv`

| Impact Type | 건수 | 주요 대상 |
|-------------|------|-----------|
| NewTS | 4 | 38.101-1/2/3, 38.104 |
| ExtendSection | 64 | 38.101-1 (47), 38.101-2 (10) |
| NoChange | 37 | 38.716 ~ 38.719 밴드 조합 TR 20 + 나머지 17 |

## Stage 1-3: JSON-LD 생성

**스크립트**: `scripts/tsg/RAN/formal/RAN4/phase-5/tr-parser/02_generate_tr_jsonld.py`

| 항목 | 값 |
|------|-----|
| TechnicalReport 노드 | 100 |
| TRImpact 노드 | 68 |
| 총 노드 | 168 |
| 출력 | `ontology/output/tsg/RAN/formal/instances/phase-5/RAN4/tr_ontology.jsonld` |

생성기는 CSV 에 아래 결함이 있으면 그 행을 밝히고 멈춘다. 건너뛰거나 덮어쓰면 영향 기록 한 건이 별도 오류 없이 누락되기 때문이다.

- 머리줄보다 열이 많은 행(설명 안의 쉼표를 따옴표로 감싸지 않은 경우). 그대로 읽으면 설명이 쉼표 앞에서 잘린다
- NoChange 가 아닌데 `impactsSpec` 이 빈 행
- `trImpactId` 가 겹치는 행. 적재기가 `trImpactId` 로 MERGE 하므로 하나로 합쳐진다
