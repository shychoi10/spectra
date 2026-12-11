# RAN4 Phase-4 Step-2: JSON-LD Generation & Neo4j Loading

## 개요

파싱된 CR 데이터를 JSON-LD 인스턴스로 변환하고 Neo4j(port 7690)에 적재한다.

## Step 2-1: JSON-LD 인스턴스 생성

### 스크립트

`scripts/tsg/RAN/formal/RAN4/phase-4/cr-parser/03_generate_cr_jsonld.py`

### 참조 데이터

| 소스 | 수량 | 비고 |
|------|------|------|
| Phase-1 Tdoc (tdocs.jsonld, `tdoc:CR`·`tdoc:Tdoc` 타입) | 169,432 | 매칭 대상 |
| Phase-1 Spec (specs.jsonld) | 334 | Cross-Spec 참조 |
| Phase-3 Section (Neo4j 직접 조회, release-키) | 77,895 | modifiesSection 매칭 |

### 생성 결과

| 파일 | 인스턴스 수 | 크기 |
|------|-----------|------|
| crpacks.jsonld | 1,328 | 586 KB |
| cr_extensions.jsonld | 13,952 | 15,301 KB |
| section_extensions.jsonld | 18,334 | 3,005 KB |
| spec_dynamic.jsonld | 43 | 5 KB |
| **합계** | **33,657** | |

### 매칭 통계

| 항목 | 수치 |
|------|------|
| Phase-1 매칭 CR | 13,948 |
| Phase-1 미매칭 CR (backfill 대상) | 4 |
| CRPack 생성 스킵 (소속 CR 0건) | 3 (RP-182836 · RP-182837 · RP-190679) |
| 신규 Spec 동적 생성 | 43 |
| Section resolve | exact 38,142 · fallback-fwd 42 · fallback-le 125 · drop-nosec 1,581 · drop-nospec 9,154 |

매칭 통계는 backfill 로 보강하기 **전**의 Phase-1 집합으로 센다. 보강한 집합으로 세면 미매칭이 정의상 0 이 되어 아무것도 재지 않는다.

### CRPack 소속의 두 출처

팩 소속은 Cover 표의 CR 행과, CR 문서가 놓인 팩 디렉토리(`cr_pack_id` → CR 확장의 `belongsToCRPack`) 두 곳에서 온다. 생성기는 **두 출처의 합집합**으로 팩과 `hasCR` 을 만든다. Cover 만으로 팩을 만들면, Cover 셀이 어긋난 팩이 빠지고 그 팩의 CR 은 여전히 `belongsToCRPack` 으로 그 팩을 가리켜 없는 팩을 가리키는 참조가 된다. 실제로 RP-233372 의 Cover TD# 셀이 `R4-2321075Chicago,US,November13-17,2023` 로 회의명과 붙어 있어 팩이 통째로 빠졌었다. Cover 파서는 이제 셀 전체가 아니라 `R4-\d{7}` 에 맞은 부분만 번호로 삼는다(Step-1 참조).

합집합을 그대로 쓰면 두 가지가 어긋난다.

- **소속이 둘인 CR** — `belongsToCRPack` 은 Functional(0..1)이므로 소속은 CR 마다 하나다. CR 문서의 `cr_pack_id`(TSG 회의 판정 순위로 중복을 뺀 쪽, Step-1 의 주의), 그것이 없으면 그 CR 을 싣는 첫 팩이다. `hasCR` 은 이 소속의 역만 싣는다. RP-182836 · RP-182837 · RP-190679 는 TSG 에 RP 번호로 바로 올라온 CR 의 디렉토리이고, 그 안의 파일은 CR 기록이 되지 않는다(Step-1 의 주의). 파일 이름이 적은 R4-1816555 · R4-1815562 · R4-1902678 의 소속은 RP-182359 · RP-190403 이고, 세 팩은 소속 CR 0 이 되어 만들지 않는다.
- **Cover 행의 번호가 파일과 다른 CR** — 같은 팩 디렉토리에 (spec, CR 번호)가 같은 CR 파일이 있는데 Cover 행의 Tdoc 번호가 다른 행이 18개다. Cover 의 오타(RP-233332 의 CR 0675~0678 을 R4-2318980~83 으로 적었으나 파일은 R4-2318990~93)이거나 revision 이전 번호다. 그 번호를 쓰면 엉뚱한 Tdoc(다른 CR 의 draftCR · TR 의 pCR · 논의 문서)이 팩에 붙으므로, 파일명(spec · CR 번호 · Tdoc 번호)을 정본으로 삼고 그런 Cover 행은 소속 근거에서 뺀다. CR 파일 없이 Cover 행만 있는 소속은 없다. RP-252400 의 `R4-2511845/` 폴더에 든 파일은 이름이 `Rev of R4-2509437 …` 로 시작하지만 앞선 번호를 Tdoc 으로 읽지 않아 R4-2511845(38.755 CR 0002)의 기록이 된다(Step-1 의 주의).

### clausesAffected → Section

`clausesAffected` 셀은 자유 서술이다(`Tables A.5.5.1.1-4`, `A.7.3.1.1 - 3`, `6.2E.3F.1~6`). 절 번호는 `scripts/tsg/RAN/formal/common/cr_clause.py` 의 `clause_candidates` 가 절 번호 문법(본문 `N.N…` · 부록 `A.N…`)으로 읽는다. 표 번호의 `-N` 꼬리와 범위 표기를 숫자에 이어 붙이지 않으므로 `A.5.5.1.1-4` 는 절 `A.5.5.1.1` 이 된다 — 예전 추출은 이것을 `A.5.5.1.14` 로 이어 붙여 CR 과 무관한 Rel-19 절 10곳에 거짓 간선을 냈다. 번호는 CR 의 release 로 release-키 Section 에 붙인다(`exact` → 없으면 앞뒤 release 로 `fallback`). 주의: 머리말과 번호 사이의 붙임표(`Annex-A` · `Annex-H` · `…, Annex-C`)는 머리말째 떼어 읽는다. 붙임표를 남기면 번호 앞 글자 검사가 `A` 를 더 긴 식별자의 일부로 보고 버려, 이 꼴만 적힌 칸은 영향 절이 비고 섞인 칸은 부록 절을 잃는다. RAN4 에만 이 꼴이 있다.

## Step 2-2: Neo4j 적재

### 스크립트

`scripts/tsg/RAN/formal/RAN4/phase-4/neo4j/01_load_cr_ontology.py` (`--dry-run` 은 KG 에 아무것도 기록하지 않고 흡수·정합화가 바꿀 건수만 센다)

### 적재 순서 (Spec §10)

1. 인덱스 생성 (CRPack.crPackId)
2. CRPack 노드 생성
3. 동적 Spec 노드 생성 — 키는 Phase-1 과 같은 `id`(`tdoc:spec/<번호>`), 같은 번호의 `id` 없는 허브는 받아들인다
4. CR 레이블 보장 (:Tdoc → :CR), 이어서 backfill 중복 노드 병합
5. CR 속성 확장 (reasonForChange, summaryOfChange, consequencesIfNotApproved)
6. BELONGS_TO_CR_PACK / HAS_CR 양방향 관계
7. AFFECTS_CORE_SPEC / AFFECTS_TEST_SPEC / AFFECTS_OM_SPEC 관계 — 허브 Spec(`specRelease IS NULL`)에만
8. MODIFIES_SECTION / MODIFIED_BY_CR 양방향 관계
9. 정합화(reconcile): 이 적재기가 소유한 노드·간선·속성 가운데 입력에 없는 것 제거
10. 빈 CRPack 삭제 (Spec §13.1)

### 소유와 정합화

CRPack 노드, BELONGS_TO_CR_PACK/HAS_CR, AFFECTS_*_SPEC, CR 발 MODIFIES_SECTION/MODIFIED_BY_CR, `_createdBy='phase-4-backfill'` CR 노드, CR 의 CR-Form 속성은 이 적재기 말고 만드는 자리가 없다. MERGE 만 하면 옛 입력이 남긴 것이 영영 남으므로, 적재 뒤 그 부분을 입력 JSON-LD 와 같게 맞춘다. AFFECTS_*_SPEC 을 `specNumber` 로만 MATCH 하면 같은 번호의 release-키 Spec 변형에도 붙어 CR 이 적지 않은 release 를 고쳤다는 거짓 간선이 되므로, 허브가 아닌 Spec 으로 간 이 간선은 입력과 무관하게 지운다. 입력의 읽기가 바뀌어 번호가 사라진 동적 Spec 은 간선만 삭제되고 노드가 남으므로, 정합화가 Phase-1 목록에도 이번 입력에도 없고 간선이 하나도 없는 허브를 지운다(간선이 있으면 Email 층 `ANCHORS` 처럼 다른 단계에서도 사용하는 노드라 남긴다).

> 주의: Phase-1 입력(Tdoc List)에 없는 CR 은 backfill 노드로 서므로 Tdoc List 칸에서 오는 제목 · `MODIFIES` · `RELATED_TO` 가 비고, spec · 작업 항목으로 CR 을 찾는 질의가 그 CR 을 말없이 건너뛴다. 그래서 그 칸들을 CR 서식 값(`cr_documents.json` 의 title · spec_number · work_item)으로 채운다(`fill_backfill_form`, `scripts/tsg/RAN/formal/common/cr_backfill_form.py`). 쓰는 자리는 `:Tdoc` 이 아닌 backfill 노드뿐이고, 제목은 비어 있을 때만 쓰며 `titleSource = 'cr-form'` 을 붙인다. 간선은 Phase-1 과 같은 id(`Spec {id}` · `WorkItem {id}`)로 이미 있는 노드에만 달고 `_createdBy = 'phase-4-backfill'` 를 붙인다. 대상 Spec · WorkItem 노드가 없으면 만들지 않고 dry-run 이 센다.

### backfill 중복 노드 병합

backfill CR 노드에는 Phase-1 의 신원(`:Tdoc` 라벨 · `id`)이 없다. 뒤에 Phase-1 이 같은 tdocNumber 의 Tdoc 을 적재하면 `MERGE (t:Tdoc {id})` 가 그 노드를 못 찾고 둘째 노드를 만들고, `MATCH (c:CR {tdocNumber})` 가 둘을 함께 잡아 간선·속성이 두 벌이 된다. 적재 전에 그런 backfill 노드를 Tdoc 노드에 병합한다 — 다른 단계에서 생성한 간선(Email 층 ANCHORS 등)은 짝으로 옮기고, 짝에 같은 타입·상대·속성의 간선이 이미 있으면 버린다. 짝이 둘 이상이면 정본을 정할 수 없어 건드리지 않고 센다.

첫 흡수 실행 실측: 중복 노드 423쌍 병합 · 다른 단계에서 생성한 간선 1,175건 이동 · 중복으로 버린 간선 0 · 모호 0.

### 입력 밖 :CR 레이블

> 주의: CR 레이블 보장(`ensure_cr_labels`)은 입력의 CR 기록이 가리키는 Phase-1 Tdoc 에 :CR 을 붙인다. 붙인 레이블은 입력이 바뀌어 그 문서가 CR 기록에서 빠져도 남으므로, 정합화가 마지막 단계에서 해당 레이블을 제거한다. 레이블 제거 대상 노드는 Phase-1 이 적은 Tdoc 목록 Type 이 :CR 종류(`PHASE1_CR_TYPES` = `CR` · `draftCR` · `pCR`, Phase-1 의 `CR_TYPES`)가 아니고, 이번 입력의 CR 기록에도 팩 표지의 소속 행에도 없는 :Tdoc:CR 이다. Type 이 `other` 여도 입력의 CR 이면 둔다. 레이블은 정합화의 다른 가지치기가 `(cr:CR)` 로 잡으므로 그 뒤에 제거한다. 로그의 `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` 이 레이블 제거 건수다. RAN4 에서 레이블을 제거한 대상은 R4-2119840 · R4-2008959 · R4-2215129(모두 `discussion`) 셋이다. Type 이 `other` 인 :Tdoc:CR 501개는 모두 입력의 CR 이고 팩 소속과 CR 서식 속성을 가지므로 남는다.

### 적재 결과 (저장된 실측)

아래는 입력 밖 discussion 문서 3개의 CR 레이블을 제거한 후속 정합화 실행의 결과다. README와 Step-3의 앞선 77,909개 집계와 측정 시점이 다르다.

| 항목 | 수치 |
|------|------|
| CRPack 노드 | 1,328 (입력 = KG) |
| CRPack 중 tsgMeeting 없음 | 0 |
| CR 노드 / distinct tdocNumber | 77,906 / 77,906 |
| CR with reasonForChange | 13,945 |
| CR with summaryOfChange | 13,926 |
| CR with consequencesIfNotApproved | 13,920 |
| BELONGS_TO_CR_PACK / HAS_CR | 13,952 / 13,952 |
| AFFECTS_CORE_SPEC | 1,669 |
| AFFECTS_TEST_SPEC | 7,136 |
| AFFECTS_OM_SPEC | 1 |
| MODIFIES_SECTION / MODIFIED_BY_CR | 38,102 / 38,102 |
| Spec 총 수 | 501 (허브 377 = Phase-1 334 + 동적 43 · release-키 124) |
| backfill CR 노드 | 4 (Phase-1 미커버, 중복 노드 0) |

`BELONGS_TO_CR_PACK` 13,952 는 CR 문서 13,952개의 소속과 같은 수다. Cover 행만 있는 소속이 없어 적재기가 `crpacks.jsonld` 의 `hasCR` 에서 보완한 소속도 없다.

> 주의: `AFFECTS_OM_SPEC` 1건은 R4-1907651(37.105 CR 0143 rev 1, RP-191262) → 37.145-2 허브 Spec 이다. 이 CR 서식의 O&M Specifications 행에 `TS/TR 37.145-2 CR 0110` 이 적히고 영향 칸에 X 가 있다. `CR 0110` 은 서식에 함께 적힌 37.145-2 쪽 CR 번호이고, KG 의 CR 자신의 번호는 0143 이다. unique CR 13,952개 가운데 O&M 스펙을 적은 기록은 이 하나다.

적재 직후 `--dry-run` 은 흡수·정합화 전 항목 0 이다.

### 기술 노트

- `max_connection_pool_size=1` — 대규모 배치 MERGE에서 deadlock 방지
- `execute_write` 트랜잭션 함수 — deadlock 자동 재시도
- 배치 크기 300 — deadlock 빈도 감소
- 적재 수는 입력 쌍을 중복 제거한 뒤 센다 — UNWIND 행의 `count(*)` 는 같은 쌍이 두 번 오면 부풀어 KG 와 어긋난다.
