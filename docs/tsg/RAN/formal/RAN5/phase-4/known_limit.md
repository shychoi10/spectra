# RAN5 Phase-4 — Known Limit 문서

## 현행 구현과 기록 범위

이하 본문은 당시 파싱·KG 측정과 처리 결정을 보존한 기록이다. 현재 파서는 CR 서식의 `title` · `work_item`을 `cr_documents.json`에 싣고, 적재기는 `cr_backfill_form`으로 Phase-1 Tdoc이 없는 backfill CR의 제목과 기존 Spec · WorkItem으로 향하는 `MODIFIES` · `RELATED_TO`를 보강한다. Phase-1 노드의 값은 TDoc List를 따르고, 대상 노드가 없거나 입력 값이 충돌하면 임의로 만들거나 선택하지 않는다. `PRESENTED_AT` · `SUBMITTED_BY`를 복원하는 기능과는 구분한다. 실제 입력·KG의 잔여 결손은 별도 검사가 필요하며, 이 안내에서 재측정하거나 완료를 판정하지 않았다. 현행 동작과 실행 경계는 [Step-2의 CR 속성 확장](step2_neo4j_loading.md#3-cr-속성-확장)을 따른다.

## 당시 측정과 처리 결정

**상태**: 결손 있음. CR 노드 59,672개 가운데 Phase-4 가 만든 backfill 노드 3,585개는 title 이 없고 Meeting · Company · WorkItem 경로도 없다(2.2). 나머지 기능은 표본 CQ 로 확인했다.

---

## 1. 결론

RAN5 Phase-4 (`ontology/output/tsg/RAN/formal/parsed_cr/RAN5/cr_documents.json`)에 다음 4개 필드가 부재한다.
- `meeting`
- `source`
- `work_item`
- `title`

Phase-1 TDoc List 에서 온 CR 노드는 관계 경로로 이 정보를 얻을 수 있지만, Phase-4 backfill 노드 3,585개는 얻을 수 없다(2.2).

---

## 2. 영향 분석

### 2.1 Qdrant ran5_cr_chunks (검색용 VectorDB)
payload 보강 결과(표본 100건):
- title: 100/100 ✅ (Cover Sheet + Phase-1 출처)
- source: 100/100 ✅ (Cover Sheet)
- workItem: 100/100 ✅ (Cover Sheet)
- crNumber: 98/100 ✅ (Phase-4 cr_documents)
- 총 18 키 보유 (RAN1~4와 schema 통일)

### 2.2 Neo4j RAN5 CR 노드 (Knowledge Graph)
| 필드 | 채워짐 / 전체 | 출처 |
|------|---------------:|------|
| `title` | **56,087 / 59,672 (94.0%)** | Phase-1 (TDoc List) |
| `source` | 0 / 59,672 | (없음) |
| `workItem` | 0 / 59,672 | (없음) |
| `meeting` | 0 / 59,672 | (없음) |

**해석**: title은 Phase-1 경로로 채워진다. 빈 3,585 는 Phase-1 TDoc List 밖이라 Phase-4 가 만든 backfill 노드(`_createdBy` 가 있는 노드) 3,585 와 같은 집합이다. 나머지 3개는 Neo4j에 노드 속성으로는 없으나 **CR↔Tdoc↔Meeting / CR↔Tdoc↔Company / CR↔WorkItem 관계 경로**로 동일 정보 검색 가능. 단 이 경로(`PRESENTED_AT` · `SUBMITTED_BY` · `RELATED_TO`)는 title 이 있는 56,087개 노드에만 있고, backfill 노드 3,585개에는 셋 다 0건이다.

### 2.3 CQ 검증
- Phase-4 RAN5: **15/15 PASS** ✅
- Phase-8 RAN5 (CR VDB): **6/6 PASS** ✅

위 CQ 는 모두 통과했다. 다만 CQ 는 표본 질문이라 backfill 노드 3,585개의 빈 title 과 빈 관계 경로를 잡지 못한다.

---

## 3. 근본 원인

이 4개 필드는 본래 RAN1~4에서 **Cover Sheet 파서**(`scripts/tsg/RAN/formal/RAN{1-4}/phase-4/cr-parser/01_parse_cover_sheets.py`)가 별도 산출물 `cover_sheets.json`을 만들어 채운다. RAN5 는 CR 한 건의 Cover Sheet 와 본문이 한 파일에 있어서 별도 Cover Sheet 파서를 두지 않고 **단일 파서**(`scripts/tsg/RAN/formal/RAN5/phase-4/cr-parser/01_parse_cr_documents.py`)가 CR-Form 표에서 메타데이터와 본문 칸을 함께 읽는다(설계 근거 = `design-spec/tdoc_ontology_specs(CR).md` §1.4).

> 주의: Spec §1.4 는 CR-Form 에서 읽는 Cover Sheet 정보에 title · source 를 넣지만, 당시 파서의 `cr_documents.json` 레코드에는 title · source · work_item · meeting 키가 없었다(레코드 29,438건 전부). Spec 과 구현이 갈리는 자리이고, 이 문서의 결손은 그 차이에서 나온다.

---

## 4. 처리 결정

근본 해결 (Cover Sheet 파서 신규 + 본문 파서 확장 + Phase-4 재실행, 6~10h)을 검토했으나:
- 표본 CQ 는 모두 통과(backfill 노드 3,585개의 title · Meeting · Company · WorkItem 결손은 남는다)
- Qdrant payload는 이미 보강 완료
- Neo4j 부재 필드는 관계 경로로 검색 가능(backfill 노드 3,585개 제외)

당시에는 위 표본 결과와 예상 재처리 시간(6~10h)을 근거로 재파싱을 보류하고,
남은 필드·관계 결손과 재검토 조건을 이 문서에 기록했다. 현행 파서·적재기의 보강 동작은 첫 절에서 설명한다.

---

## 5. 조건부 재파싱 트리거

다음 상황에서는 재파싱 검토 필요:
1. CR.source/workItem/meeting을 노드 속성으로 직접 쿼리하는 CQ가 추가될 때
2. Cover Sheet 파서가 다른 WG 패턴 변경으로 RAN5에도 신규 필드를 도입하게 될 때
3. cross-WG schema 통일이 Spec 수준에서 강제될 때

당시 검색 동작은 §2.3의 표본 CQ로 확인했다. 새로운 검색 조건을 추가할 때는
해당 조건에 필요한 속성·관계가 존재하는지 확인하고, 결손이 있으면 위 재파싱 조건을 검토한다.

---

## 6. 측정 출처

본 문서 §1~§5의 수치는 당시 Phase-4 전 WG 검증에서 관측한 기록이며, 별도 전사 기록은 보존하지 않았다. 현재 결손은 같은 입력 범위에서 노드 속성·관계를 전수 집계해 확인한다. Phase-4 CQ 재실행은 해당 표본 질문의 통과 여부를 확인하는 절차이며, §2.2의 전체 결손 집계와 구분한다.
