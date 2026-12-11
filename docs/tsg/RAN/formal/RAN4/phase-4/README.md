# RAN4 Phase-4: CR Ontology Extension

## 개요

RAN4 CR(Change Request) 문서에서 변경 이유 · 변경 요약 · 승인되지 않을 때의 영향과, 다른 스펙에 미치는 영향(Cross-Spec)을 뽑아 Knowledge Graph 에 더한다. CR 이 고치는 TS 절을 Phase-3 의 Section 과 이어, 회의 결정(Phase-2) → CR → TS 절로 따라갈 수 있게 한다.

## 목표

- **입력**: CR 문서 31,046개와 Cover Sheet 2,239개 (Rel-15 ~ Rel-20 디렉토리)
- **핵심 기능**: CR 변경 이유 조회, Cross-Spec 영향 분석, CR Pack 단위 분석, Phase-1 ~ 3 와의 연결
- **검증 질문(CQ)**: 15개 (`logs/tsg/RAN/formal/RAN4/phase-4/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 쓰는 곳 |
|------|------|------|
| CR 문서 | `data/corpus/tsg/RAN/formal/change-requests/RAN4/derived/Rel-*/TSG/{팩}/` | 변경 이유 · 요약 · 영향 · 고치는 절(`clausesAffected`) · Cross-Spec 추출 |
| Cover Sheet | 같은 팩 디렉토리 | CR Pack 번호(RP-XXXXXX), TSG 회의, 팩에 든 CR 목록 |
| Phase-1 KG | RAN4 Neo4j (7690) | CR · Tdoc · Spec · Meeting 노드 |
| Phase-3 KG | RAN4 Neo4j (7690) | release 별 Section 노드 77,895개 (`clausesAffected` 를 잇는 대상) |

`derived` 의 CR 문서는 모두 `.docx` 다(소문자 13,920개 · 대문자 `.DOCX` 32개, unique CR 기준). RAN4 에는 Phase-3 JSON-LD 파일(`ontology/output/tsg/RAN/formal/instances/phase-3/RAN4/`)이 없다. 그래서 JSON-LD 생성기가 Section 목록을 RAN4 Neo4j 에서 직접 읽는다.

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | Cover Sheet 파싱, CR 문서 파싱 | `cr-parser/01_parse_cover_sheets.py`, `cr-parser/02_parse_cr_documents.py` | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | JSON-LD 생성, Neo4j 적재 | `cr-parser/03_generate_cr_jsonld.py`, `neo4j/01_load_cr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 15개를 Cypher 로 검증 | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## 주요 수치

아래는 저장된 파싱·적재·검증 결과다. 파싱 수치는 `logs/tsg/RAN/formal/RAN4/phase-4/`의 실행 로그, JSON-LD 수치는 `ontology/output/tsg/RAN/formal/instances/phase-4/RAN4/`, KG 수치는 당시 RAN4 Neo4j(7690) 검증에서 얻었다. 이번 문서 검토에서는 DB를 재실행하지 않았다.

### CR 문서와 Cover Sheet

| 항목 | 값 |
|------|-----|
| CR 문서 입력 | 31,046개 (Cover Sheet 2,239개는 따로 센다) |
| Unique CR (`tdocNumber` 기준) | 13,952개. 같은 CR 이 여러 release 디렉토리 · 팩에 다시 들어 있는 중복 16,882개를 뺐고, R4 번호를 찾지 못한 문서가 208개, TSG CR 디렉토리(RP 번호 자체가 CR 인 디렉토리, 설계 참조)에 든 문서가 4개다 |
| CR Pack 후보 | 1,331개. Cover Sheet 가 있는 팩 1,328개 + Cover Sheet 없이 CR 파일 하나만 든 디렉토리 3개(RP-182836 · RP-182837 · RP-190679) |
| CR Pack (JSON-LD) | 1,328개. 후보 가운데 소속 CR 이 하나도 없는 3개는 만들지 않는다(Spec 에서 `hasCR` 는 1개 이상). 1,328개 모두 TSG 회의 정보를 갖는다 |
| Cover Sheet 의 CR 항목 | 13,946개 (Rel-15 5,130 · Rel-16 3,817 · Rel-17 2,774 · Rel-18 1,522 · Rel-19 676 · Rel-20 27) |
| 동적 Spec | 43개. CR 이 영향을 준다고 적었지만 Phase-1 에 없는 스펙을 새로 만든다. 36.5xx · 38.5xx 시험 스펙이 25개로 가장 많고(36.508 · 36.521-1 · 38.521-3 · 38.533 · 38.561 등), 38.304 · 38.331 · 37.355 같은 스펙도 있다. 제목 정보가 있는 것은 36.306 · 38.304 · 38.331 세 개다 |
| Phase-1 에 없는 CR | 4개(RP-180264 의 R4-1801044 · R4-1801083, RP-181910 의 R4-1808635 · R4-1809527). Phase-1 TDoc List 에 없어 `_createdBy = 'phase-4-backfill'` 노드로 만든다. 네 번호 모두 Phase-1 Tdoc 노드가 비어 있는 번호 구간(R4-1714571 다음이 R4-1801400, R4-1808552 다음이 R4-1809600)에 든다 |

### CR 메타데이터가 채워진 비율

| 필드 | 값 |
|------|-----|
| reasonForChange | 13,945 / 13,952 (99.9%) |
| summaryOfChange | 13,926 / 13,952 (99.8%) |
| consequencesIfNotApproved | 13,920 / 13,952 (99.8%) |
| clausesAffected | 13,743 / 13,952 (98.5%) |
| Cross-Spec 영향이 있는 CR | 6,819 / 13,952 (48.9%) |

### KG 관계 수

적재기는 적재가 끝나면 KG 의 Phase-4 부분을 입력 JSON-LD 와 같게 맞춘다(옛 입력이 남긴 노드 · 간선 · 속성을 지운다). RAN4 Neo4j 에서 센 아래 수는 JSON-LD 의 수와 같다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR → CRPack / CRPack → CR | 13,952 |
| `AFFECTS_CORE_SPEC` | CR → Spec (Core 스펙 영향) | 1,669 (CR 901개, 허브 Spec 64개) |
| `AFFECTS_TEST_SPEC` | CR → Spec (Test 스펙 영향) | 7,136 (CR 6,409개, 허브 Spec 69개) |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M 스펙 영향) | 1 (R4-1907651 → 37.145-2) |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR → Section / Section → CR | 38,102 (CR 10,789개, Section 18,334개) |

이전 검증에서 KG의 CR 노드는 77,909개였다. 이후 입력 밖 discussion 문서 3개의 CR 레이블을 제거한 [Step-2 정합화 기록](step2_neo4j_loading.md#입력-밖-cr-레이블)은 77,906개를 기록한다. 대부분은 Phase-1 이 TDoc List 에서 만든 노드이고, 이 가운데 CR 문서에서 변경 이유를 얻은 것이 13,945개다. `BELONGS_TO_CR_PACK` 13,952 는 unique CR 13,952개의 소속이고, CR 파일 없이 Cover 행만 있는 소속은 없다.

`MODIFIES_SECTION` 은 CR 의 `clausesAffected` 를 CR 이 대상으로 한 release 의 Section 에 이은 결과다. 절 하나마다 찾아볼 번호를 차례로 정해 두고(부속서 표 번호 `A.4.3-1` 이면 `A.4.3-1` 다음에 `A.4.3`) 처음 찾은 Section 하나에 잇는다. 같은 release 에 그 절이 있으면 그대로 잇고(38,142), 없으면 그보다 이른 release 가운데 가장 최근 판(125), 그것도 없으면 더 늦은 판(42)에 잇는다. 이렇게 이은 절 38,309개 가운데 한 CR 안에서 같은 Section 을 두 번 가리킨 207개는 하나로 친다. 그 결과 `clausesAffected` 가 있는 CR 13,743개 가운데 10,789개(78.5%)가 Section 을 하나 이상 얻었다.

이을 수 없던 절은 9,636개다. 스펙에 Phase-3 Section 이 아예 없는 경우가 9,114개(스펙 87개. 절 수로 37 계열 4,953 · 36 계열 3,097 · 38 계열 910 · 25 계열 146 · 34 계열 8 이고, 스펙으로는 37.145-2 1,232 · 36.133 1,027 · 36.101 939 · 37.105 873 · 37.145-1 753 순), 스펙은 있지만 그 절 번호가 없는 경우가 522개다. `03_generate_cr_jsonld.log` 의 `Section resolve 통계` 는 절이 아니라 번호를 찾아본 횟수를 센다. 찾아볼 번호가 둘인 절이 첫 번호에서 실패하면 한 번 더 세므로, 로그의 `drop-nospec` 9,154 · `drop-nosec` 1,581 은 위 절 수보다 크다. 위 절 수는 생성기의 규칙을 그대로 따라 다시 센 값이고, 다시 센 (CR, Section) 쌍 38,102개는 JSON-LD 와 하나도 다르지 않다.

### CR 이 많이 몰린 스펙

38.133 (4,344) · 38.101-1 (1,946) · 38.101-3 (1,017) 세 스펙이 unique CR 13,952개의 52.4% 다. 그다음이 38.101-4 (639) · 38.104 (543) 다.

## CQ 검증 결과

`logs/tsg/RAN/formal/RAN4/phase-4/cq_cypher_results.json` (RAN4 Neo4j 7690 에 대해 실행).

| 묶음 | CQ 수 | 결과 |
|------|------|------|
| CQ1 변경 근거 | 3 | 3/3 PASS |
| CQ2 Cross-Spec 영향 | 4 | 4/4 PASS |
| CQ3 CR Pack 분석 | 3 | 3/3 PASS |
| CQ4 Phase-1 ~ 3 연결 분석 | 5 | 5/5 PASS |
| **합계** | **15** | **15/15 PASS** |

검증기는 결과 행이 1개 이상이고 CQ 별 추가 점검(`guard_defects`)에 걸린 것이 없으면 PASS 로 본다.

## 설계

### Phase-1 CR 노드 확장

적재기는 CR 노드를 `tdocNumber` 로 `MERGE` 하고 CR 문서에서 뽑은 `reasonForChange` · `summaryOfChange` · `consequencesIfNotApproved` 를 넣는다. Phase-1 노드가 있으면 그 노드에 더하고, Phase-1 TDoc List 에 없는 CR 이면 `_createdBy = 'phase-4-backfill'` 노드를 새로 만든다(지금 JSON-LD 에서는 4개). 나중에 Phase-1 이 같은 번호의 Tdoc 을 적재하면 노드가 둘이 되므로, 적재기는 적재 전에 그런 backfill 노드를 Phase-1 노드로 합친다.

### CR Pack

Cover Sheet 의 표에서 CR Pack 번호(RP-XXXXXX), TSG 회의, 팩에 든 CR 목록을 뽑는다. 팩 소속은 Cover Sheet 의 CR 행과 CR 문서가 놓인 팩 디렉토리 두 곳에서 얻는다. 한 CR 은 한 팩에만 속하므로(Spec §6), CR 문서가 놓인 디렉토리가 있으면 그 팩, 없으면 그 CR 을 싣는 첫 팩을 소속으로 정한다. CR 과 팩은 `BELONGS_TO_CR_PACK` / `HAS_CR` 두 방향으로 잇는다.

RP-182836 · RP-182837 · RP-190679 · RP-243079 는 Cover Sheet 없이 CR 파일 하나씩만 든 디렉토리이고, TSG 회의 TDoc 목록에서 이 RP 번호는 팩이 아니라 CR 그 자체다(CR 시트에 이 번호의 팩 행이 없고 TDoc 시트의 종류가 CR). 이런 TSG CR 디렉토리의 문서는 파일 이름이나 서식 머리가 R4 번호를 적어도 그 WG CR 의 기록으로 받지 않고 `tsg_direct_cr` 에 그 R4 번호와 함께 남긴다. 앞의 세 디렉토리의 R4 번호(R4-1816555 · R4-1815562 · R4-1902678)는 RP-182359 · RP-190403 디렉토리에 든 WG CR 이고, 그 CR 의 기록은 그 팩 쪽 파일에서 나온다. `RP-243079.docx` 는 서식 머리에 `R4-2420 522` 를 적지만 Phase-1 의 R4-2420522 는 38.307 의 draftCR 이므로, WG 번호로 받으면 그 draftCR 이 38.101-1 CR 의 서식을 갖고 RP-243079 팩에 소속된다. 그래서 네 디렉토리 모두 소속 CR 이 없고, Cover 후보인 앞의 세 팩은 만들지 않는다.

### Cross-Spec 영향

CR 문서의 "Other specs affected" 칸에서 Core · Test · O&M 구분을 읽어 `AFFECTS_CORE_SPEC` · `AFFECTS_TEST_SPEC` · `AFFECTS_OM_SPEC` 세 관계를 만든다. 이 관계는 release 가 없는 허브 Spec 노드에만 단다. 스펙 번호로만 찾으면 같은 번호의 release 별 Spec 노드에도 모두 붙어, CR 이 적지 않은 release 까지 고친 것처럼 보이기 때문이다.

### Graph DB 와 Vector DB 의 경계

변경 이유 · 요약 · 영향은 1 ~ 5문장 정도로 짧아 Graph DB 속성으로 둔다. 변경 표시(Track Changes) 본문, 기술 표의 셀 내용, ASN.1 코드 본문은 Vector DB 쪽에 둔다(Spec §2.3).

## RAN4 데이터의 특징

- **CR 서식 표로 파싱**: CR 서식 표(CR Form Table) 구조라 표 칸을 읽어 필드를 뽑는다.
- **TDoc 번호**: `R4-` 뒤에 7자리다. 스펙 번호에 `-1` · `-3` 같은 부분 번호가 붙는 경우가 많다(38.101-1 · 38.101-3).
- **CR 수**: 중복을 뺀 CR 이 13,952개다.
- **Cross-Spec 은 대부분 Test 스펙 영향이다**: Cross-Spec 영향이 있는 CR 6,819개 가운데 6,409개가 Test 스펙을 적었다. `AFFECTS_TEST_SPEC` 7,136개가 가리키는 스펙은 38.533 (1,590) · 38.521-1 (1,231) · 38.521-3 (746) 순이다. Core 스펙 영향 1,669개는 38.104 (304) · 37.104 (225) · 37.105 (204) 순이다. O&M 스펙 영향은 R4-1907651(37.105 CR 0143)이 서식의 O&M 행에 37.145-2 를 적은 1건이다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| R4 번호를 못 찾은 문서 | 208개. 199개는 WG 번호 없이 TSG 에 바로 낸 CR 서식 문서(`RP-182129 38101-3_CR0020_(Rel-15).docx` 처럼 대부분 RP 번호가 붙은 이름)로, Spec 은 CR 을 WG 번호로만 식별하므로 CR 기록에서 빠지고 `cr_documents.json` 메타데이터의 `tsg_direct_cr` 에만 남는다. 나머지 9개는 `38.133 A1-A5 after RAN4_90 v2.docx` 같은 38.133 부속서 초안 · 회사 CR 파일 6개와, 서식을 표지에 두고 본문만 따로 실은 TSG 직접 CR(RP-182887 · RP-182899 · RP-190747, 38.101-2)의 본문 파일 3개다. 목록은 `02_parse_cr_documents.log` 와 같은 메타데이터의 `tdoc_extraction_failed_paths` 에 있다. `tsg_direct_cr` 에는 이 199개와 TSG CR 디렉토리의 문서 4개(설계 참조)가 함께 있다 |
| Section 에 잇지 못한 절 | `clausesAffected` 의 절 9,636개가 Section 에 이어지지 않는다. 대부분(9,114)은 Phase-3 Section 이 없는 스펙의 절이고, 그중 8,050개가 36 · 37 계열이다 |
| 값이 비어도 PASS 인 CQ | CQ1-1 ~ 1-3 은 Phase-1 이 만든 CR 노드를 번호로 찾아 Phase-4 속성을 돌려준다. 속성이 비어 있어도 값이 null 인 한 행이 나와 PASS 가 된다. 지금 결과의 값은 채워져 있다 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN4/phase-4/
├── README.md                          # 이 문서
├── step1_cr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Spec

scripts/tsg/RAN/formal/RAN4/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # Cover Sheet 파싱
│   ├── 02_parse_cr_documents.py       # CR 문서 파싱
│   └── 03_generate_cr_jsonld.py       # JSON-LD 생성
├── neo4j/
│   └── 01_load_cr_ontology.py         # Neo4j 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_cr/RAN4/          # 파싱 결과 (cover_sheets.json, cr_documents.json)
ontology/output/tsg/RAN/formal/instances/phase-4/RAN4/  # JSON-LD
├── crpacks.jsonld                     # CRPack 1,328개
├── cr_extensions.jsonld               # CR 확장 13,952개
├── section_extensions.jsonld          # Section 확장 18,334개
└── spec_dynamic.jsonld                # 동적 Spec 43개

logs/tsg/RAN/formal/RAN4/phase-4/
├── 01_parse_cover_sheets.log          # Step-1 Cover Sheet 파싱 로그
├── 02_parse_cr_documents.log          # Step-1 CR 문서 파싱 로그
├── 03_generate_cr_jsonld.log          # Step-2 JSON-LD 생성 로그
├── cq_test_dataset.json               # CQ 데이터셋 (15개)
└── cq_cypher_results.json             # CQ Cypher 검증 결과
```

같은 디렉토리의 `cq_test_dataset.dq_candidates.json`(Tier 1, 후보 1개)과 `cq_test_dataset.dq_tier2_candidates.json`(Tier 2, 후보 2개)은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다. CQ 데이터셋에는 합치지 않았다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN4/phase-4

# Step-1: Cover Sheet · CR 문서 파싱
python3 cr-parser/01_parse_cover_sheets.py
python3 cr-parser/02_parse_cr_documents.py

# Step-2: JSON-LD 생성과 Neo4j 적재 (RAN4 Neo4j 7690 이 떠 있어야 한다)
python3 cr-parser/03_generate_cr_jsonld.py
python3 neo4j/01_load_cr_ontology.py

# Step-3: CQ 검증
python3 validation/01_validate_cq_cypher.py
```

새 CR이 들어오면 Phase-11의 CR 작업(`scripts/tsg/RAN/formal/RAN4/phase-11/tasks/cr_kg.py`)이 파싱·생성을 다시 실행하고, Neo4j 적재 직전에 공통 구조 검사와 SHACL 검사를 실행한다. 두 검사 중 하나라도 실패하면 적재와 Task 완료 기록을 진행하지 않는다.

## 관련 문서

- [Step-1: CR 파싱](step1_cr_parsing.md)
- [Step-2: JSON-LD 생성과 Neo4j 적재](step2_neo4j_loading.md)
- [Step-3: CQ 검증](step3_validation.md)
- [Phase-4 Spec](design-spec/tdoc_ontology_specs%28CR%29.md)

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
