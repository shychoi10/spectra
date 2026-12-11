# Step-1: TR Document Parsing

> 현행 생성·적재와 주장 판정의 정본은 [TR 원문 근거와 주장 기록](../../../../build/standards/tr_source_evidence_contract.md)이다. 본문의 구축 수치·이전 생성 및 연결 설명·저장 CQ 결과는 당시 입력과 판정 절차의 기록으로 보존한다. 현재 주장 상태와 인과적 대상 연결을 해석할 때는 공통 계약을 적용하며, 기존 CQ 결과를 원문 근거 판정이나 현행 재검사 결과로 대신하지 않는다.

## 개요

RAN5 TR 3개(38.903 · 38.905 · 38.918)에서 메타데이터와 범위(Scope) · 결론(Conclusions)을 뽑고, `tr_impact_mapping.csv` 에서 TR → TS 영향을 읽어 JSON 두 개로 쓴다. 스크립트는 `scripts/tsg/RAN/formal/RAN5/phase-5/tr-parser/01_parse_tr_docs.py` 하나다.

## 입력 데이터

| TR | 파일 | 크기 | 파일 이름의 버전 코드 |
|----|------|------|------|
| 38.903 | `38903-j20.docx` | 3.0 MB | j20 → 19.2.0 |
| 38.905 | `38905-j30.docx` | 1.9 MB | j30 → 19.3.0 |
| 38.918 | `38918-i40.docx` | 229 KB | i40 → 18.4.0 |

폴더(`ontology/input/tsg/RAN/formal/TR/RAN5/{TR 번호}/`)마다 파일이 하나뿐이다.

### tr_impact_mapping.csv

9행이다(ExtendSection 8 · NoChange 1). `impactsSection` 열은 9행 모두 비어 있다.

| TR | impactType | impactsSpec | impactDescription 요지 |
|----|-----------|-------------|------|
| 38.903 | ExtendSection | 38.521-1 | RF/RRM 시험 허용 오차 산출 |
| 38.903 | ExtendSection | 38.521-2 | Carrier Aggregation · multi-band |
| 38.903 | ExtendSection | 38.521-3 | intermodulation · spurious |
| 38.903 | ExtendSection | 38.522 | UL MIMO · demodulation |
| 38.903 | ExtendSection | 38.533 | RRM 시험 |
| 38.905 | ExtendSection | 38.521-1 | 주요 시험 지점 도출 |
| 38.905 | ExtendSection | 38.521-2 | CA 시험 |
| 38.905 | ExtendSection | 38.521-4 | 성능 요구 사항 |
| 38.918 | NoChange | (비어 있음) | RAN5 TS 에 직접 영향 없음 |

이 CSV 는 사람이 손으로 만든 입력이고, 저장소에는 만드는 스크립트가 없다.

## 처리 순서

1. 폴더 이름 → `trNumber`
2. 본문 docx 선택(아래)
3. 파일 이름의 버전 코드에서 `trVersion` · `targetRelease`를 먼저 읽고, 표지에서 버전이나 Release를 읽으면 해당 값을 우선한다
4. 버전 주 번호가 0 이면 `Draft`, 아니면 `Completed` → `trStatus`
5. 1단계 제목(Heading 1) 단위로 절을 나눈다
6. 제목이 「Scope」인 절 → `scope`. 제목이 「Conclusion」 또는 「Recommendation」으로 시작하는 절 → `conclusions`. 둘 다 첫 10문단을 이어 800자까지만 담는다
7. 제목(`trTitle`): 표지의 `ZT` 스타일 문단에서 머리 문구(「3rd Generation Partnership Project;」 · 「Technical Specification Group Radio Access Network;」 · 「NR;」)를 빼고 「(Release N)」 앞까지 이은 값(10자를 넘을 때, 200자까지). 없으면 Scope 의 「Study on/of …」 → 「technical report for/on …」 → Scope 첫 문장(120자까지) → `3GPP TR {번호}` 순으로 쓴다
8. Scope 와 본문 모든 문단의 `RP-NNNNNN` → `studyItemRpNumber` · `workItemRpNumber`. RP 번호가 하나뿐이고 LS·Liaison 표지가 없는 문단만 본다. 그 문단에 SID·Study Item 표지만 있으면 Study Item 후보, WID·Work Item 표지만 있으면 Work Item 후보다(둘 다 있거나 둘 다 없으면 후보가 아니다). 한 역할의 후보 번호가 정확히 하나일 때만 그 값을 쓰고, 둘 이상이거나 없으면 비운다. 같은 번호가 두 역할의 후보이면 둘 다 비운다. 번호가 몇 번째로 나왔는지는 역할을 정하지 않는다
9. 「References」 절에서 「TR XX.YYY」 꼴로 인용한 번호 가운데 이 코퍼스에 있는 TR → `referencesTR`
10. `tr_impact_mapping.csv` 를 읽어 TRImpact 를 만든다. ID 는 `impactsSpec` 이 있으면 `{TR 번호}-{스펙 번호}`, 없으면 `{TR 번호}-{영향 유형}-{행 번호(0부터)}` 다. NoChange 행도 TRImpact 로 넣는다

### 본문 docx 선택

`select_main_docx_filename` 이 정한다. 파일 이름을 역순으로 세운 뒤 수정 표시판(`_rm.`)과 Annex 파일은 뒤로, 정리판(`_cl.`)은 앞으로 보낸다. 표지 파일은 후보에서 빼고(`docx_pick.prefer_body`), 표지 첫 줄이 「3GPP TR XX.YYY VN.x.y」로 시작하는 첫 파일을 고른다. 그런 파일이 없으면 Presentation · 표지가 아닌 파일 가운데 이름이 가장 짧은 것을 고른다. RAN5 는 폴더마다 파일이 하나라 고를 것이 없다.

## 파싱 결과

`ontology/output/tsg/RAN/formal/parsed_tr/RAN5/tr_documents.json` 에서 센 값이다.

| TR | trVersion | targetRelease | trStatus | trTitle 출처 | Scope 길이 | Conclusions 길이 |
|----|------|------|------|------|------|------|
| 38.903 | 19.2.0 | Rel-19 | Completed | 표지 `ZT` | 725자 | 없음 |
| 38.905 | 19.3.0 | Rel-19 | Completed | 표지 `ZT` | 503자 | 없음 |
| 38.918 | 18.4.0 | Rel-18 | Completed | Scope 「Study on …」 | 139자 | 751자 |

세 TR 모두 RP 번호가 없고, `referencesTR` 도 비어 있다(서로를 인용하지 않는다). TRImpact 는 9개다.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-5/tr-parser/01_parse_tr_docs.py
```

## 출력

```
ontology/output/tsg/RAN/formal/parsed_tr/RAN5/
├── tr_documents.json    # TechnicalReport 3개
└── tr_impacts.json      # TRImpact 9개
```

## 관련 문서

- [Phase-5 Overview](README.md)
- [Step-2: Neo4j Loading](step2_neo4j_loading.md)
- [Step-3: CQ Validation](step3_validation.md)
