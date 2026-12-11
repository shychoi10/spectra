# RAN5 Phase-4: CR Ontology Extension

## 개요

RAN5 CR(Change Request) 문서에서 변경 이유 · 변경 요약 · 승인되지 않을 때의 영향과, 다른 스펙에 미치는 영향(Cross-Spec)을 뽑아 Knowledge Graph 에 더한다. CR 이 고치는 스펙의 절을 Phase-3 의 Section 과 이어, 회의 결론(Phase-2 Conclusion) → CR → TS 절로 따라갈 수 있게 한다.

아래 입력·KG·CQ 수치는 당시 실행 기록을 보존한다. 현재 실행의 입력 범위와 결과는 해당 실행 산출물로 확인한다.

RAN5 CR 은 대부분 38.5xx 시험 스펙을 고친다. Unique CR 29,438개 가운데 23,112개(78.5%)가 38.5xx 스펙의 CR 이다.

## 목표

- **입력**: CR 문서 40,920개 (Rel-15 ~ Rel-19 디렉토리, 팩 표지 1,790개는 뺀 수)
- **핵심 기능**: CR 변경 이유 조회, Cross-Spec 영향 분석, CR Pack 단위 분석, Phase-1 ~ 3 와의 연결
- **검증 질문(CQ)**: 15개 (`logs/tsg/RAN/formal/RAN5/phase-4/cq_test_dataset.json`)

## 입력 데이터

| 입력 | 경로 | 쓰는 곳 |
|------|------|------|
| CR 문서 | `data/corpus/tsg/RAN/formal/change-requests/RAN5/derived/Rel-*/TSG/{팩}/` | 변경 이유 · 요약 · 영향 · 고치는 절(`clausesAffected`) · Cross-Spec · release 추출 |
| 팩 표지 (`RP-NNNNNN_cover.docx`) | 같은 팩 디렉토리 | 팩이 올라간 TSG 회의(`tsgMeeting`) |
| Phase-1 KG | RAN5 Neo4j (7691) | CR · Tdoc · Spec · Meeting 노드 |
| Phase-2 KG | RAN5 Neo4j (7691) | CR 을 참조하는 Conclusion (CQ4 에서 쓴다) |
| Phase-3 KG | RAN5 Neo4j (7691) | 스펙 15개의 release 별 Section 84,103개 (`clausesAffected` 를 잇는 대상) |

파일은 `scripts/tsg/RAN/formal/common/cr_inputs.py` 의 `collect` 가 모은다. 팩 디렉토리에서 ZIP 으로 열리는 `.docx` 는 42,691개다. `.doc` 11,210개 가운데 11,193개는 같은 디렉토리에 `.docx` 변환본이 있어 그것을 읽는다. 한 폴더에 배포 `X.docx` 와 `X.doc` 변환본 `X.doc.docx` 가 함께 있으면 글이 적은 쪽을 뺀다(`docx_pick.drop_shipped_twins`). 지금은 R5-252974 `38.533 12.4.1.1 TT` 의 배포 `.docx` 가 Rel-18 · Rel-19 폴더에서 하나씩, 2개 빠진다. 변환본이 없는 `.doc` 17개와 ZIP 이 아닌 `.docx` 4개(IRM 암호화)는 본문을 읽지 못하지만, 팩의 CR 목록에서 빠지지 않도록 열기 실패 기록으로 넣고 `cr_documents.json` 메타데이터의 `unconverted_doc` 에도 남긴다. 이름이 `_cover.docx` 로 끝나는 팩 표지 1,790개는 CR 이 아니라서 빼므로, CR 문서 입력은 40,920개(40,899 + 21)다.

RAN5 CR 은 CR 서식(CR Form)과 본문이 한 파일에 들어 있다. 그래서 파서 하나가 서식 표와 본문을 함께 읽는다.

## 단계 구성

| 단계 | 하는 일 | 스크립트 | 상세 문서 |
|------|------|------|------|
| Step-1 | CR 문서 파싱 (팩 표지에서 TSG 회의를 읽는다) | `cr-parser/01_parse_cr_documents.py` | [step1_cr_parsing.md](step1_cr_parsing.md) |
| Step-2 | Neo4j 적재 | `neo4j/01_load_cr_ontology.py` | [step2_neo4j_loading.md](step2_neo4j_loading.md) |
| Step-3 | CQ 15개를 Cypher 로 검증 | `validation/01_validate_cq_cypher.py` | [step3_validation.md](step3_validation.md) |

파서는 문서를 2,000개씩 묶어 읽는다(당시 21개 배치). 워커 기본 상한은 8개이며 메모리와 `SPECTRA_PARSE_WORKERS`에 따라 제한한다([Step-1](step1_cr_parsing.md#stage-1-9-병렬-처리와-resume)). 묶음이 끝날 때마다 진행 상태를 `logs/tsg/RAN/formal/RAN5/phase-4/01_resume_state.json` 에 적어 두므로, 중간에 멈추면 다시 돌렸을 때 이어서 읽는다. 다만 그사이 입력 파일 · 배치 크기 · 파서 코드가 바뀌었으면 이어 읽지 않고 처음부터 다시 읽는다(진행 상태에 입력 지문을 함께 적어 두고 비교한다). 끝까지 돌면 이 파일을 지운다. 적재기는 파싱 결과(`cr_documents.json` · `crpacks.json`)를 그대로 읽어 적재하며, JSON-LD 를 따로 만들지 않는다.

## 주요 수치

파싱 수치는 `logs/tsg/RAN/formal/RAN5/phase-4/01_parse_cr_documents.log` 와 `ontology/output/tsg/RAN/formal/parsed_cr/RAN5/parse_summary.json` 에서, KG 수치는 RAN5 Neo4j(7691)에서 센 값이다.

### CR 문서와 CR Pack

| 항목 | 값 |
|------|-----|
| CR 문서 입력 | 40,920개 |
| Unique CR (`tdocNumber` 기준) | 29,438개. 같은 CR 이 여러 release 디렉토리 · 팩에 다시 들어 있는 중복 9,614개를 뺐고, R5 번호를 찾지 못한 문서가 1,839개, 다른 CR 폴더에 든 첨부라 뺀 문서가 27개, TSG 에 바로 낸 CR 이라 따로 둔 문서가 1개, CR 서식이 없어 CR 이 아닌 문서가 1개다 (40,920 = 29,438 + 9,614 + 1,839 + 27 + 1 + 1) |
| `R5s` 번호 CR | 3,582개. 번호가 `R5-` 가 아니라 `R5s` 로 시작한다. 파서는 이 번호를 `R5-` 로 바꾸지 않고 그대로 둔다 |
| 파싱 오류 | 18개. 변환본 없는 `.doc` 이라 본문을 읽지 못한 문서 14개, 암호화(IRM)되어 열지 못한 문서 4개다(알려진 한계 참고) |
| CR Pack | 1,430개. 모두 팩 표지에서 TSG 회의를 얻었다(RAN#78 ~ RAN#112, 회의 35개) |
| 동적 Spec | 16개. CR 이 영향을 준다고 적었지만 KG 에 허브 Spec 노드가 없는 스펙을 새로 만든다(34.229 · 36.101 · 36.102 · 36.579 · 37.144 · 38.101-1 ~ 38.101-5 · 38.133 · 38.151 · 38.161 · 38.508 · 38.521 · 38.523). 제목은 모두 비어 있다 |

### CR 메타데이터가 채워진 비율

| 필드 | 값 |
|------|-----|
| reasonForChange | 29,420 / 29,438 (99.94%) |
| summaryOfChange | 29,416 / 29,438 (99.93%) |
| consequencesIfNotApproved | 29,408 / 29,438 (99.90%) |
| clausesAffected | 29,379 / 29,438 (99.80%) |
| Cross-Spec 영향이 있는 CR | 5,638 / 29,438 (19.15%) |

변경 이유가 없는 18개는 파싱 오류 18개와 같은 CR 이다.

### Release 별 CR

| Release | Unique CR | 변경 이유가 있는 CR | 파싱 오류 |
|---------|-----------|-----------------|------|
| Rel-13 | 18 | 18 | 0 |
| Rel-14 | 297 | 297 | 0 |
| Rel-15 | 3,869 | 3,869 | 0 |
| Rel-16 | 7,991 | 7,977 | 14 |
| Rel-17 | 8,488 | 8,488 | 0 |
| Rel-18 | 6,124 | 6,120 | 4 |
| Rel-19 | 2,651 | 2,651 | 0 |
| **합계** | **29,438** | **29,420** | **18** |

파서는 CR 의 release 를 파일 이름의 `Rel-N` 토큰, CR 서식의 `Release:` 칸, 파일이 든 release 디렉토리 순으로 읽고, TSG 회의 CR 시트가 그 (팩 · WG 문서) 쌍에 release 를 적었으면 시트 값으로 바꾼다(step1 의 주의 참고). 그래서 디렉토리(Rel-15 ~ Rel-19)에는 없는 Rel-13 · Rel-14 가 나온다. 315개 가운데 310개는 파일 이름에 그 토큰이 있다. 파일 이름이 `37571-3_CR0127_(Rel-10)_R5-201624.docx` 인 CR 은 시트가 Rel-16 으로 적어 Rel-16 이다.

### KG 관계 수

적재기는 적재가 끝나면 KG 의 Phase-4 부분을 입력과 같게 맞춘다(옛 입력이 남긴 노드 · 간선 · 속성을 지운다). 아래는 당시 RAN5 Neo4j 에서 센 수다. 그 실행에서 CR 서식 글(변경 이유 · 요약 · 영향)과 `MODIFIES_SECTION` 쌍이 해당 파싱 결과와 일치했다.

| 관계 | 방향 | 수 |
|------|------|-----|
| `BELONGS_TO_CR_PACK` / `HAS_CR` | CR → CRPack / CRPack → CR | 29,438 |
| `AFFECTS_CORE_SPEC` | CR → Spec (Core 스펙 영향) | 88 (CR 88개, Spec 20개 · 그중 동적 Spec 11개) |
| `AFFECTS_TEST_SPEC` | CR → Spec (Test 스펙 영향) | 6,292 (CR 5,561개, Spec 51개 · 그중 동적 Spec 8개) |
| `AFFECTS_OM_SPEC` | CR → Spec (O&M 스펙 영향) | 1 (R5-216347 → 36.579-1) |
| `MODIFIES_SECTION` / `MODIFIED_BY_CR` | CR → Section / Section → CR | 38,324 (CR 20,173개, Section 13,612개) |

KG 의 CR 노드는 59,672개다. Phase-1 이 TDoc List 에서 만든 노드가 56,087개이고, Phase-1 TDoc List 에 없는 CR 이라 Phase-4 가 만든 노드(`_createdBy = 'phase-4-backfill'`)가 3,585개다. backfill 노드 가운데 3,582개는 `R5s` 번호 CR 이다. Phase-1 에는 `R5s` 번호의 Tdoc 이 하나도 없다. 변경 이유가 있는 CR 은 Phase-1 노드 25,835개와 backfill 노드 3,585개를 합쳐 29,420개로, 파싱 결과의 수와 같다.

`MODIFIES_SECTION` 은 CR 의 `clausesAffected` 를 Phase-3 Section 에 이은 결과다. 절 하나마다 찾아볼 번호를 차례로 정해 두고(부속서 표 번호 `A.4.3-1` 이면 `A.4.3-1` 다음에 `A.4.3`) 처음 찾은 Section 하나에 잇는다. CR 의 release 에 그 절이 있으면 그대로 잇는다. 없으면 그보다 이른 release 가운데 가장 최근 판에 잇고, 그것도 없으면 더 늦은 release 가운데 가장 최신 판에 잇는다. 당시 `cr_documents.json` 에 적재기의 이 규칙을 적용해 집계한 기록은 다음과 같다.

| 이은 방법 | 절 수 |
|------|------|
| CR 과 같은 release | 16,482 |
| 더 이른 release 가운데 가장 최근 판 | 3,923 |
| 더 늦은 release 가운데 가장 최신 판 | 17,939 |
| 잇지 못함 — 스펙에 Phase-3 Section 이 없음 | 9,993 |
| 잇지 못함 — 스펙은 있지만 그 절 번호가 없음 | 3,701 |

이은 절 38,344개 가운데 한 CR 안에서 같은 Section 을 두 번 가리킨 20개는 하나로 치므로 (CR, Section) 쌍은 38,324개다. 그 결과 `clausesAffected` 가 있는 CR 29,379개 가운데 20,173개(68.7%)가 Section 을 하나 이상 얻는다. 그래프의 38,324개와 쌍 단위로 같다.

더 늦은 판에 이은 절이 많은 것은 Phase-3 Section 이 release 마다 고르게 있지 않기 때문이다. 여러 스펙에서 Rel-15 ~ Rel-17 판의 Section 은 5 ~ 8개뿐이고, 본문 절은 Rel-18 · Rel-19 판에 있다. 예를 들어 38.521-1 은 Rel-15 · Rel-16 · Rel-17 이 각각 6개, Rel-18 이 4,906개, Rel-19 가 5,247개다. 38.533 은 Rel-15 ~ Rel-17 이 각각 7 · 8 · 6개, Rel-18 이 12,454개, Rel-19 가 12,671개다. 그래프의 `MODIFIES_SECTION` 이 가리키는 Section 의 release 는 Rel-15 4,908 · Rel-16 98 · Rel-17 2,194 · Rel-18 9,579 · Rel-19 21,545 다.

### CR 이 많이 몰린 스펙

38.523-1 (4,286) · 38.533 (4,071) · 38.521-1 (3,060) · 38.508-1 (2,982) 네 스펙이 unique CR 29,438개의 48.9% 다. 그다음이 38.523-3 (2,792) · 38.521-3 (1,622) 이다.

`AFFECTS_TEST_SPEC` 이 많이 가리키는 스펙은 38.533 (869) · 38.523-2 (808) · 38.523-1 (621) · 38.522 (591) · 38.905 (550) · 38.903 (502) 순이다. `AFFECTS_CORE_SPEC` 은 38.133 (25) · 38.101-1 (19) 순이다.

## CQ 검증 결과

`logs/tsg/RAN/formal/RAN5/phase-4/cq_cypher_results.json` (RAN5 Neo4j 7691 에 대해 실행).

| 묶음 | CQ 수 | 결과 |
|------|------|------|
| CQ1 변경 근거 | 3 | 3/3 PASS |
| CQ2 Cross-Spec 영향 | 4 | 4/4 PASS |
| CQ3 CR Pack 분석 | 3 | 3/3 PASS |
| CQ4 Phase-1 ~ 3 연결 분석 (Section · Conclusion · Work Item · 회사) | 5 | 5/5 PASS |
| **합계** | **15** | **15/15 PASS** |

현행 검증기는 결과 행 수가 CQ별 `expected_min_rows` 이상이고, 추가 점검(`guard_defects`)을 통과하면 PASS로 판정한다. 추가 점검은 CQ 가 이름으로 명시한 노드(CR 번호 · 회의 번호 등)가 KG 에 있는지, 그리고 CQ 가 KG 에 없는 레이블 · 관계 · 속성을 사용하지 않는지를 본다. 표의 15/15는 해당 결과 파일의 실행 기록이다. 현재 CLI는 모든 CQ가 PASS일 때 0, 그 밖에는 1을 반환하며, 쿼리 오류는 ERROR로 기록한다.

## 설계

### Phase-1 CR 노드 확장

적재기는 CR 노드를 `tdocNumber` 로 `MERGE` 하고, CR 문서에서 뽑은 `reasonForChange` · `summaryOfChange` · `consequencesIfNotApproved` 를 넣는다. Phase-1 노드가 있으면 그 노드에 더하고, Phase-1 TDoc List 에 없는 CR 이면 `_createdBy = 'phase-4-backfill'` 노드를 새로 만든다. 나중에 Phase-1 이 같은 번호의 Tdoc 을 적재하면 노드가 둘이 된다. 그래서 적재기는 그런 backfill 노드를 Phase-1 노드로 합치고, backfill 노드에 걸린 다른 Phase 의 간선도 옮긴다.

`clausesAffected` 는 CR 노드 속성으로 싣지 않고 `MODIFIES_SECTION` 을 만드는 데만 쓴다. 그래프의 CR 8,891개에 있는 `clausesAffected` 속성은 Phase-1 이 TDoc List 의 `Clauses Affected` 열에서 넣은 값이다.

### CR Pack

CR Pack 번호는 CR 파일이 든 팩 디렉토리(`TSG/RP-NNNNNN/`) 이름이다. 팩 안의 하위 디렉토리에 든 파일도 그 팩에 속한다. 팩의 TSG 회의(`tsgMeeting`)는 팩 표지 `RP-NNNNNN_cover.docx` 의 앞 다섯 문단에서 `RAN#N` 을 찾아 정한다. 한 팩에 표지가 여럿이고 회의가 서로 다르면 비워 둔다(지금은 그런 팩이 없다). CR 과 팩은 `BELONGS_TO_CR_PACK` / `HAS_CR` 두 방향으로 잇는다.

### Cross-Spec 영향

CR 서식의 "Other specs affected" 칸부터 아래 4행에서 스펙 번호를 읽어 Core · Test · O&M 으로 나눈다. 스펙 번호는 두 가지를 통과해야 받아들인다. 파서가 정해 둔 스펙 계열(01 ~ 13, 21 ~ 38, 41 ~ 52, 55)에 들어야 하고, 저장소 안에 그 스펙이 있어야 한다(TS/TR 코퍼스 디렉토리, Phase-1 Spec 목록, `ontology/input/spec_titles.json`. 38.101-1 이 있으면 계열 번호 38.101 도 있는 것으로 친다). 이렇게 걸러진 번호가 13번(서로 다른 번호 10개) 나왔고, 파싱 결과의 `rejected_spec_refs` 에 남는다. 계열 밖 번호가 3개(39.903 · 39.905 · 58.521-2), 계열 안이지만 저장소에 없는 번호가 7개(35.521-1 · 37.371-5 등)다.

받아들인 스펙은 `AFFECTS_CORE_SPEC` · `AFFECTS_TEST_SPEC` · `AFFECTS_OM_SPEC` 세 관계로 잇는다. 이 관계는 release 가 없는 허브 Spec 노드에만 단다. 스펙 번호로만 찾으면 같은 번호의 release 별 Spec 노드에도 모두 붙어, CR 이 적지 않은 release 까지 고친 것처럼 보이기 때문이다. 허브 Spec 이 없으면 `_dynamic = true` 인 Spec 노드를 새로 만든다.

### Graph DB 와 Vector DB 의 경계

변경 이유 · 요약 · 영향은 짧아서 Graph DB 속성으로 둔다. 변경 표시(Track Changes) 본문, 기술 표의 셀 내용, 시험 파라미터 수치는 Vector DB 쪽에 둔다(Spec §2.3).

## RAN5 데이터의 특징

- **CR 서식과 본문이 한 파일**: CR 한 건이 파일 하나다. 파서는 행이 10개 이상인 CR 서식 표를 찾아 칸 이름("Reason for change" · "Summary of change" · "Consequences if not approved" · "Clauses affected")으로 값을 읽는다. 팩 표지는 따로 있는 파일이고, TSG 회의를 읽는 데만 쓴다.
- **TDoc 번호**: `R5-` 뒤에 6자리인 번호와, `R5s` 뒤에 6자리인 번호가 있다. 번호는 파일 이름에서 먼저 찾고, 없으면 앞 8문단의 3GPP/TSG 머리글을 본다. CR 서식이 있는 문서는 변경 설명이 시작되기 전 문단도 본다. `R5_NNNNNN` 꼴은 `R5-NNNNNN` 으로 고친다.
- **Cross-Spec 은 대부분 Test 스펙 영향이다**: Cross-Spec 영향이 있는 CR 5,638개 가운데 5,561개가 Test 스펙을 적었다. Core 스펙을 적은 CR 은 88개, O&M 스펙은 1개다.
- **Phase-2 와의 연결은 Conclusion 하나**: Phase-2 Conclusion 87개가 다루는 Tdoc(`ABOUT_TDOC`)과 본문에 적힌 Tdoc(`REFERENCES`)으로 CR 에 닿는다. CR 에 닿는 간선은 `ABOUT_TDOC` 17개 · `REFERENCES` 3개로 CR 19개다. CQ4-2 · CQ4-5 가 두 관계를 함께 따라간다(`[:ABOUT_TDOC|REFERENCES]`). Conclusion 수가 적은 까닭은 [Phase-2 README](../phase-2/README.md) 에 있다.

## 알려진 한계

| 항목 | 내용 |
|------|------|
| CR 서식 필드와 backfill 보강 | 현재 파서는 `title` · `work_item`을 기록하고, 적재기는 CR 서식 값으로 backfill CR의 제목과 기존 Spec · WorkItem 대상 간선을 보강한다([Step-2](step2_neo4j_loading.md#3-cr-속성-확장)). Phase-1 노드 값은 TDoc List를 따른다. 당시 제목 56,087개 · 결손 backfill 3,585개와 `source` · `meeting`을 포함한 결손 분석은 [known_limit.md](known_limit.md)에 측정 기록으로 보존한다. 현재 결손 건수를 새로 측정한 안내는 아니다 |
| R5 번호를 못 찾은 문서 | 1,839개. 이름이 `38.521-1_TPanalysis_6.2.3_AMPR_NS_41.docx` 같은 TP analysis 파일이 621개, `38.533 7.3.4.3 TT.docx` 같은 이름의 파일 등이 1,207개다. 나머지 11개는 WG 번호 없이 RP 번호로 TSG 에 바로 낸 CR 서식 문서로, 메타데이터의 `tsg_direct_cr` 에 남는다. `tsg_direct_cr` 의 열두 번째 항목 RP-193059 는 이 1,839개에 들지 않는다. WG 번호 R5-197218 을 가진 TSG 직접 CR 이라 따로 두었고, R5-197218 자신은 팩 RP-191692 의 CR0887 기록으로 남는다. 전체 목록은 `tdoc_extraction_failed_paths` 에 있다 |
| 파싱 오류 | 18개. 변환본 없는 `.doc` 14개(R5-198526 ~ R5-206750, 모두 38.521-1 CR) · IRM 암호화 4개(R5-241785 ~ R5-241788). 변경 이유 · 요약 · 영향이 비어 있다. CR 서식이 없는 R5-244000(38.903 PRD 문서)은 CR 이 아니라 CR 기록에서 뺐다(메타데이터 `no_cr_form`) |
| Section 에 잇지 못한 절 | 13,694개. 9,993개는 Phase-3 Section 이 없는 스펙 47개의 절이다(38.903 1,182 · 38.905 1,082 · 37.571-1 1,003 · 36.521-1 846 순). Phase-3 Section 이 있는 스펙은 15개뿐이다. 3,701개는 스펙은 있지만 그 절 번호가 없다 |
| 더 늦은 판은 가장 최신 판에 잇는다 | 더 늦은 release 로 넘어간 절 17,939개 가운데 17,934개는 그 사이 판에도 같은 절이 있었지만, 규칙대로 가장 최신 판에 이어졌다. Rel-16 CR 의 절이 Rel-17 에는 없고 Rel-18 에 있는데 Rel-19 에 이어진 경우가 7,151개, Rel-17 · Rel-18 둘 다에 있는데 Rel-19 에 이어진 경우가 2,533개다. Rel-17 CR 의 절이 Rel-18 에 있는데 Rel-19 에 이어진 경우가 6,283개다. 이 규칙은 Phase-3 `migrate_to_release_aware.py` 의 규칙과 같다 |
| 계열 번호로 만든 동적 Spec | 동적 Spec 16개 가운데 34.229 · 36.579 · 38.508 · 38.521 · 38.523 다섯은 CR 이 부분 번호 없이 계열 번호로 적은 스펙이다. 38.508-1 같은 부분 번호 스펙과 따로 노드가 생긴다 |
| CQ의 값 조건 선언 | CQ1-1 ~ 1-3은 CR 하나(R5-261671)의 Phase-4 속성을 돌려준다. 현재 이 세 항목에는 `nonnull_columns` 선언이 없어 행 수와 다른 guard 조건을 검사한다. `expected`의 설명문은 값 조건으로 자동 집행되지 않으며, null 여부 등 값 조건은 `nonnull_columns` 등 구조화된 선언을 따른다. 기록된 결과의 값은 채워져 있다 |

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN5/phase-4/
├── README.md                          # 이 문서
├── known_limit.md                     # 당시 결손 측정과 현행 구현 범위
├── step1_cr_parsing.md                # Step-1 상세
├── step2_neo4j_loading.md             # Step-2 상세
├── step3_validation.md                # Step-3 상세
└── design-spec/
    └── tdoc_ontology_specs(CR).md     # Spec

scripts/tsg/RAN/formal/RAN5/phase-4/
├── cr-parser/
│   └── 01_parse_cr_documents.py       # CR 문서 파싱 (팩 표지에서 TSG 회의)
├── neo4j/
│   └── 01_load_cr_ontology.py         # Neo4j 적재 (--dry-run 지원)
└── validation/
    └── 01_validate_cq_cypher.py       # CQ Cypher 검증

ontology/output/tsg/RAN/formal/parsed_cr/RAN5/
├── cr_documents.json                  # CR 29,438개
├── crpacks.json                       # CR Pack 1,430개
└── parse_summary.json                 # 파싱 요약

logs/tsg/RAN/formal/RAN5/phase-4/
├── 01_parse_cr_documents.log          # Step-1 파싱 로그
├── cq_test_dataset.json               # CQ 데이터셋 (15개)
└── cq_cypher_results.json             # CQ Cypher 검증 결과
```

같은 디렉토리의 `cq_test_dataset.dq_candidates.json`(Tier 1, 후보 1개)과 `cq_test_dataset.dq_tier2_candidates.json`(Tier 2, 후보 2개)은 데이터 품질 CQ 후보로, `scripts/common/cq/data-quality/` 가 만든다. CQ 데이터셋에는 합치지 않았다. 세 후보가 묻는 값(CR 노드 59,679 · `AFFECTS_TEST_SPEC` 6,292 · 38.523-2 를 가리키는 `AFFECTS_TEST_SPEC` 808)은 당시 후보 검사에서 정한 범위 안에 있었다.

## 실행

```bash
cd scripts/tsg/RAN/formal/RAN5/phase-4

# Step-1: CR 문서 파싱 (중간에 멈추면 같은 명령으로 이어서 읽는다)
python3 cr-parser/01_parse_cr_documents.py

# Step-2: Neo4j 적재 (RAN5 Neo4j 7691 이 떠 있어야 한다)
python3 neo4j/01_load_cr_ontology.py --dry-run   # 합치거나 지울 노드 · 간선 수만 본다
python3 neo4j/01_load_cr_ontology.py

# Step-3: CQ 검증
python3 validation/01_validate_cq_cypher.py
```

새 CR 이 들어오면 Phase-11 의 CR 작업(`scripts/tsg/RAN/formal/RAN5/phase-11/tasks/cr_kg.py`)이 파서와 적재기를 이 순서로 다시 돌린다.

## 관련 문서

- [Step-1: CR 파싱](step1_cr_parsing.md)
- [Step-2: Neo4j 적재](step2_neo4j_loading.md)
- [Step-3: CQ 검증](step3_validation.md)
- [Phase-4 Spec](design-spec/tdoc_ontology_specs%28CR%29.md)
- [당시 결손 측정과 현행 구현 범위](known_limit.md)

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
