# RAN3 Phase-4: CR Ontology Extension

## 개요

RAN3 CR(Change Request) 문서에서 변경 이유 · 변경 요약 · 승인되지 않을 때의 영향과, 다른 스펙에 미치는 영향(Cross-Spec)을 뽑아 Knowledge Graph 에 더한다. CR 이 고치는 TS 절을 Phase-3 의 Section 과 이어, 회의 결정(Phase-2) → CR → TS 절로 따라갈 수 있게 한다.

## 목표

- **입력**: CR 문서 4,618개와 Cover Sheet 603개 (Rel-15 ~ Rel-19)
- **핵심 기능**: CR 변경 이유 조회, Cross-Spec 영향 분석, CR Pack 단위 분석, Phase-1 ~ 3 와의 연결
- **검증 질문(CQ)**: 15개 (`logs/tsg/RAN/formal/RAN3/phase-4/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 쓰는 곳 |
|------|------|------|
| CR 문서 | `data/corpus/tsg/RAN/formal/change-requests/RAN3/derived/Rel-*/TSG/{팩}/` | 변경 이유 · 요약 · 영향 · 고치는 절(`clausesAffected`) · Cross-Spec 추출 |
| Cover Sheet | 같은 팩 디렉토리 | CR Pack 번호(RP-XXXXXX), TSG 회의, 팩에 든 CR 목록 |
| Phase-1 KG | RAN3 Neo4j | CR · Tdoc · Spec · Meeting 노드 |
| Phase-3 KG | RAN3 Neo4j | release 별 Section 노드 (`clausesAffected` 를 잇는 대상) |

`derived` 의 CR 문서는 모두 `.docx` 다(소문자 3,032개 · 대문자 `.DOCX` 7개, unique CR 기준). 구형 `.doc` 은 Phase-0 Step-6 에서 이미 `.docx` 로 바뀌었다.

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | Cover Sheet 파싱, CR 문서 파싱 | `cr-parser/01_parse_cover_sheets.py`, `cr-parser/02_parse_cr_documents.py` | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | JSON-LD 생성, Neo4j 적재 | `cr-parser/03_generate_cr_jsonld.py`, `neo4j/01_load_cr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 15개를 Cypher 로 검증 | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

## 주요 수치

파싱 결과는 `ontology/output/tsg/RAN/formal/parsed_cr/RAN3/` 의 `cover_sheets.json` · `cr_documents.json` 메타데이터와 `logs/tsg/RAN/formal/RAN3/phase-4/` 의 실행 로그에서, JSON-LD 수치는 `ontology/output/tsg/RAN/formal/instances/phase-4/RAN3/` 에서 센 값이다.

### CR 문서와 Cover Sheet

| 항목 | 값 |
|------|-----|
| CR 문서 입력 | 4,618개 (Cover Sheet 603개는 따로 센다. RAN3 슬롯에 놓였지만 파일 이름이 RAN2 번호인 2개는 RAN2 가 읽는다) |
| Unique CR (`tdocNumber` 기준) | 3,038개. 중복 1,516개를 뺐고, 자기 R3 TDoc 번호를 파일 이름과 본문 어디서도 얻지 못한 문서가 64개다. 팩 안 CR 폴더의 첨부로 뺀 문서는 0개다 |
| CR Pack 후보 | 475개. Cover Sheet 603개에서 나온 팩 464개 + Cover Sheet 없이 디렉토리만 있는 팩 11개 |
| CR Pack (JSON-LD) | 463개. 후보 가운데 소속 CR 이 하나도 없는 12개(Cover Sheet 가 있는 팩 RP-233836 · 없는 팩 11)는 만들지 않는다(Spec 에서 `hasCR` 는 1개 이상). 같은 CR 이 두 팩에 있으면 TSG 회의 판정이 앞서는 팩에 두므로, 회의가 다시 낸(`revised` · `reissued`) 이 12개 팩에는 CR 이 남지 않는다(`step1_cr_parsing.md` Stage 1-1 의 주의). 463개 모두 TSG 회의 정보를 가진다 |
| Cover Sheet 의 CR 항목 | 3,155개 (Rel-15 1,077 · Rel-16 847 · Rel-17 543 · Rel-18 451 · Rel-19 237) |
| 동적 Spec | 11개. CR 이 영향을 준다고 적었지만 Phase-1 에 없는 스펙(34.370, 36.323, 36.331, 36.355, 36.473, 36.483, 37.355, 38.215, 38.304, 38.331, 38.351)을 새로 만든다. 제목 정보가 있는 것은 4개다 |

### CR 메타데이터가 채워진 비율

| 필드 | 값 |
|------|-----|
| reasonForChange | 3,038 / 3,038 (100.0%) |
| summaryOfChange | 3,037 / 3,038 (100.0%) |
| consequencesIfNotApproved | 3,028 / 3,038 (99.7%) |
| clausesAffected | 2,971 / 3,038 (97.8%) |
| Cross-Spec 영향이 있는 CR | 839 / 3,038 (27.6%) |

### JSON-LD 관계 수

적재기는 적재가 끝나면 KG 의 Phase-4 부분을 입력 JSON-LD 와 같게 맞춘다(옛 입력이 남긴 노드 · 간선 · 속성을 지운다). 그래서 마지막 적재 직후 KG 의 수는 아래 JSON-LD 값과 같고, RAN3 Neo4j 7689 에서 다시 센 값도 같다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR → CRPack / CRPack → CR | 3,038 (두 팩에 소속된 CR 0) |
| `AFFECTS_CORE_SPEC` | CR → Spec (Core 스펙 영향) | 2,068 |
| `AFFECTS_TEST_SPEC` | CR → Spec (Test 스펙 영향) | 29 |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M 스펙 영향) | 40 |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR → Section / Section → CR | 10,064 (CR 2,397개, Section 3,972개) |

`MODIFIES_SECTION` 10,064개는 CR 의 `clausesAffected` 를 CR 이 대상으로 한 release 의 Section 에 이은 결과다. 같은 release 에 그 절이 있으면 그대로 잇고(9,974), 없으면 그보다 이른 release 가운데 가장 최근 판(89), 그것도 없으면 더 늦은 판(1)에 잇는다. 이을 수 없어 버린 것은 2,376개다. 스펙에 Phase-3 Section 이 없는 경우가 2,242(36.423 1,152 · 37.483 449 · 36.413 398 순), 스펙은 있지만 그 절 번호가 없는 경우가 134 (`03_generate_cr_jsonld.log` 의 `Section resolve 통계`).

### CR 이 많이 몰린 스펙

38.473 (689) · 38.423 (590) · 38.413 (440) 세 스펙이 unique CR 3,038개의 56.6% 다. 그다음이 36.423 (244) · 38.401 (198) 이다.

## CQ 검증 결과

`logs/tsg/RAN/formal/RAN3/phase-4/cq_cypher_results.json` (RAN3 Neo4j 7689 에 대해 실행).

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

적재기는 CR 노드를 `tdocNumber` 로 `MERGE` 하고 CR 문서에서 뽑은 `reasonForChange` · `summaryOfChange` · `consequencesIfNotApproved` 를 넣는다. Phase-1 노드가 있으면 그 노드에 더하고, Phase-1 TDoc List 에 없는 CR 이면 `_createdBy = 'phase-4-backfill'` 노드를 새로 만든다(지금 JSON-LD 에서는 24개). 나중에 Phase-1 이 같은 번호의 Tdoc 을 적재하면 노드가 둘이 되므로, 적재기는 적재 전에 그런 backfill 노드를 Phase-1 노드로 합친다.

### CR Pack

Cover Sheet 의 표에서 CR Pack 번호(RP-XXXXXX), TSG 회의, 팩에 든 CR 목록을 뽑는다. CR 과 팩은 `BELONGS_TO_CR_PACK` / `HAS_CR` 두 방향으로 잇는다. CR 문서 없이 Cover Sheet 에만 실린 CR 의 소속은 `HAS_CR` 쪽 정보로 채운다.

### Cross-Spec 영향

CR 문서의 "Other specs affected" 칸에서 Core · Test · O&M 구분을 읽어 `AFFECTS_CORE_SPEC` · `AFFECTS_TEST_SPEC` · `AFFECTS_OM_SPEC` 세 관계를 만든다. 이 관계는 release 가 없는 허브 Spec 노드에만 단다. 스펙 번호로만 찾으면 같은 번호의 release 별 Spec 노드에도 모두 붙어, CR 이 적지 않은 release 까지 고친 것처럼 보이기 때문이다.

### Graph DB 와 Vector DB 의 경계

변경 이유 · 요약 · 영향은 1 ~ 5문장 정도로 짧아 Graph DB 속성으로 둔다. 변경 표시(Track Changes) 본문, 기술 표의 셀 내용, ASN.1 코드 본문은 Vector DB 쪽에 둔다(Spec §2.3).

## RAN3 데이터의 특징

- **CR 서식 표로 파싱**: CR 서식 표(CR Form Table) 구조라 표 칸을 읽어 필드를 뽑는다.
- **TDoc 번호**: `R3-` 뒤에 6자리다.
- **Cross-Spec 비율이 높다**: 27.6% 다. `AFFECTS_CORE_SPEC` 2,068개가 가리키는 스펙은 38.473 (F1AP) 351 · 38.423 (XnAP) 330 · 38.413 (NGAP) 264 순으로, 한 인터페이스를 고치면서 다른 인터페이스 스펙도 함께 고치는 CR 이 많다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| TDoc 번호를 못 찾은 문서 | 64개. 모두 TSG 가 RP 번호로 직접 받은 문서다. 파일 이름이 `RP-182506.docx` · `RP-190201 LI_PSCell_info_CR38423.docx` 처럼 R3 번호를 담지 않거나 `RP-191430 was R3-193262.docx` 처럼 옛 판의 R3 번호만 담고(옛 판 번호는 이 문서의 번호로 읽지 않는다), 본문에서도 자기 번호를 찾지 못했다(RP 번호마다 하나씩 `cr_documents.json` 메타데이터의 `tsg_direct_cr` 에 남고, 그중 29개는 앞선 판을 `revision_of` 로 가리킨다). RAN3 팩에 든 RAN2 CR 2개(R2-1902764 · R2-1908521)는 파일 이름의 WG 번호로 주인을 정해 RAN2 가 읽으므로(`cr_other_wg`, 메타데이터 `other_wg_cr`) 여기에 들지 않는다. 목록은 `02_parse_cr_documents.log` 에 있다 |
| Cover Sheet 가 없는 팩 | 11개(Rel-15 4 · Rel-16 7)는 디렉토리 이름만으로 후보가 된다. 모두 RAN#89-e 가 다시 낸 팩이라 CR 이 다른 팩에 놓여 JSON-LD 에 남지 않는다. 그래서 지금 `tsgMeeting` 이 없는 CRPack 은 0개다. 커버 없는 팩이 CR 을 가지면 `tsgMeeting` 없이 만들어진다 |
| Section 에 잇지 못한 절 | `clausesAffected` 항목 2,376개가 Section 에 이어지지 않는다. 대부분(2,242)은 Phase-3 가 다루지 않는 스펙의 절이다 |
| CQ1 필수 반환값 검사 | CQ1-1 ~ 1-3은 CR 노드를 번호로 찾아 Phase-4 속성을 반환한다. 현행 CQ는 각 필드를 `nonnull_columns`로 지정하므로, 반환 열이 없거나 값이 null이면 행 수와 관계없이 실패한다 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN3/phase-4/
├── README.md                          # 이 문서
├── step1_cr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # 초기 설계·측정 기록

scripts/tsg/RAN/formal/RAN3/phase-4/
├── cr-parser/
│   ├── 01_parse_cover_sheets.py       # Cover Sheet 파싱
│   ├── 02_parse_cr_documents.py       # CR 문서 파싱
│   └── 03_generate_cr_jsonld.py       # JSON-LD 생성
├── neo4j/
│   └── 01_load_cr_ontology.py         # Neo4j 적재
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_cr/RAN3/          # 파싱 결과 (cover_sheets.json, cr_documents.json)
ontology/output/tsg/RAN/formal/instances/phase-4/RAN3/  # JSON-LD
├── crpacks.jsonld                     # CRPack 463개
├── cr_extensions.jsonld               # CR 확장 3,038개
├── section_extensions.jsonld          # Section 확장 3,972개
└── spec_dynamic.jsonld                # 동적 Spec 11개

logs/tsg/RAN/formal/RAN3/phase-4/
├── cq_test_dataset.json               # CQ 데이터셋 (15개)
└── cq_cypher_results.json             # CQ Cypher 검증 결과
```

`logs/tsg/RAN/formal/RAN3/phase-4/cq_test_dataset.dq_candidates.json` 은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN3/phase-4

# Step-1: Cover Sheet · CR 문서 파싱
python3 cr-parser/01_parse_cover_sheets.py
python3 cr-parser/02_parse_cr_documents.py

# Step-2: JSON-LD 생성과 Neo4j 적재 (RAN3 Neo4j 7689 가 떠 있어야 한다)
python3 cr-parser/03_generate_cr_jsonld.py
python3 neo4j/01_load_cr_ontology.py

# Step-3: CQ 검증
python3 validation/01_validate_cq_cypher.py
```

새 CR 이 들어오면 Phase-11 의 CR 작업(`scripts/tsg/RAN/formal/RAN3/phase-11/tasks/cr_kg.py`)이 위 네 스크립트를 같은 순서로 다시 돌린다.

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
