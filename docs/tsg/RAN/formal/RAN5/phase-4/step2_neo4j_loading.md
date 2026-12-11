# RAN5 Phase-4 Step-2: Neo4j Loading

## 개요

Step-1에서 생성한 `cr_documents.json`(29,438 unique CR)과 `crpacks.json`(1,430 Pack)을 Phase-1 RAN5 KG(`bolt://localhost:7691`)에 확장 적재한다.

Phase-1에서 이미 CR 노드는 `tdocNumber` 기준으로 생성되어 있으므로 Phase-4 로더는 **CR 노드를 `tdocNumber` 로 MERGE 해 속성을 SET** 하고(Tdoc List 밖의 CR 은 backfill 노드로 새로 만든다, 3절), 신규 `CRPack` 노드와 7종 관계(CR Pack 2종 + Cross-Spec 3종 + Section 2종)를 생성한 뒤, 이 소유분을 입력 JSON 과 맞춘다(정합화). Section 연결은 Phase-3에서 생성한 release-키 Section 노드를 대상으로 한다.

## 참조 데이터

| 소스 | 수량 | 비고 |
|------|------|------|
| CR (Neo4j) | 59,672 | `tdocNumber` 매칭 대상. `Tdoc:CR` 56,087 + Phase-4 backfill 3,585 |
| 릴리스 구분 없는 Spec 노드 (Neo4j, `specRelease IS NULL`) | 93 | Cross-Spec 매칭 대상. Phase-1 77 + Dynamic 16 |
| Spec release-키 변형 (Neo4j) | 76 | Cross-Spec 매칭 대상에서 제외한다 (`IN_RELEASE_OF` → 릴리스 구분 없는 노드) |
| Section (Neo4j, release-키) | 84,103 | `MODIFIES_SECTION` 매칭 대상 |
| Step-1 cr_documents.json | 29,438 | unique CR |
| Step-1 crpacks.json | 1,430 | CRPack 목록 |

## 스크립트

단일 스크립트: `scripts/tsg/RAN/formal/RAN5/phase-4/neo4j/01_load_cr_ontology.py`

## 적재 순서

### 1. 인덱스 생성

```cypher
CREATE INDEX IF NOT EXISTS FOR (p:CRPack) ON (p.crPackId)
```

`CR.tdocNumber`, `Spec.specNumber`, `Section.sectionId` 인덱스는 Phase-1/3에서 이미 생성됨.

### 2. CRPack 노드 MERGE

```cypher
UNWIND $batch AS p
MERGE (pack:CRPack {crPackId: p.crPackId})
SET pack.tsgMeeting = p.tsgMeeting
```

BATCH_SIZE = 500. `tsgMeeting` 은 파서가 팩 커버 `RP-NNNNNN_cover.*` 에서 읽은 값(`RAN#NNN`)이다.

### 3. CR 속성 확장

속성을 쓰기 전에(중복 노드 병합보다도 먼저) 입력 CR 과 번호가 같은데 `:CR` 레이블이 없는 Tdoc 에 레이블을 붙인다. Phase-1 이 TDoc List 의 type 으로 CR 이 아니라고 분류한 문서가 이 경우다. 레이블이 없으면 아래 `MERGE (cr:CR {tdocNumber})` 가 그 Tdoc 을 못 찾고 같은 문서의 backfill 노드를 따로 만든다.

```cypher
UNWIND $tdocs AS num
MATCH (t:Tdoc {tdocNumber: num})
WHERE NOT t:CR
SET t:CR
```

Phase-1 기존 CR 노드에 Phase-4에서 추출한 본문 3개 필드를 SET 한다. Phase-1 Tdoc List 밖의 CR 은 노드를 새로 만들고 `_createdBy = 'phase-4-backfill'` 로 표지한다:

```cypher
UNWIND $batch AS d
MERGE (cr:CR {tdocNumber: d.tdoc})
ON CREATE SET cr._createdBy = 'phase-4-backfill'
SET cr.reasonForChange = d.reason,
    cr.summaryOfChange = d.summary,
    cr.consequencesIfNotApproved = d.consequences
```

`clauses_affected`는 CR 노드 속성이 아닌 Section 매칭용 데이터로만 사용(6절).

> 주의: Phase-1 입력(Tdoc List)에 없는 CR 은 backfill 노드로 생성되므로 Tdoc List 칸에서 오는 제목 · `MODIFIES` · `RELATED_TO` 가 비고, spec · 작업 항목으로 CR 을 찾는 질의가 그 CR 을 말없이 건너뛴다. 그래서 그 칸들을 CR 서식 값(`cr_documents.json` 의 title · spec_number · work_item)으로 채운다(`fill_backfill_form`, `scripts/tsg/RAN/formal/common/cr_backfill_form.py`). 적용 대상은 `:Tdoc` 이 아닌 backfill 노드뿐이고, 제목은 비어 있을 때만 쓰며 `titleSource = 'cr-form'` 을 붙인다. 간선은 Phase-1 과 같은 id(`Spec {id}` · `WorkItem {id}`)로 이미 있는 노드에만 달고 `_createdBy = 'phase-4-backfill'` 를 붙인다. 대상 Spec · WorkItem 노드가 없으면 만들지 않고 dry-run 이 센다.

### 4. CR Pack 양방향 관계

```cypher
MATCH (pack:CRPack {crPackId: $packId})
UNWIND $tdocs AS tdoc
MATCH (cr:CR {tdocNumber: tdoc})
MERGE (cr)-[:BELONGS_TO_CR_PACK]->(pack)
MERGE (pack)-[:HAS_CR]->(cr)
```

3절이 모든 입력 CR 의 노드를 보장하므로 팩 구성원은 전부 연결된다.

### 5. Cross-Spec 관계 + Dynamic Spec

#### Spec 번호 정규화

파서는 파일명 `38521-1`을 그대로 저장하지만 Neo4j Spec 표기는 `38.521-1`이다:

```python
def normalize_spec_number(raw):
    if "." in raw:
        return raw
    m = re.match(r'^(\d{2})(\d{3})(.*)', raw)
    if m:
        return f"{m.group(1)}.{m.group(2)}{m.group(3)}"
    return raw
```

#### Dynamic Spec 생성

Cross-Spec 필드에 나오지만 릴리스 구분 없는 Spec 이 없는 번호만 `_dynamic = true` 로 새로 만든다. 새 노드는 Phase-1 적재기(`MERGE (s:Spec {id})`)와 같은 `id`(`tdoc:spec/38_101-1` 꼴)를 갖도록 생성된다. id 가 없으면 뒤에 그 번호가 Phase-1 목록에 들어올 때 Phase-1이 기존 노드를 못 찾아 같은 규격의 노드를 하나 더 만든다. 앞선 실행이 id 없이 만든 해당 Spec 노드에는 만들기 전에 id 를 붙인다. 존재 판정도 릴리스 구분 없는 노드 기준이다 — `MERGE (sp:Spec {specNumber})` 는 같은 번호의 release-키 변형에 걸려 릴리스 구분 없는 노드를 만들지 못할 수 있다:

```cypher
MATCH (sp:Spec) WHERE sp.specNumber IN $sns AND sp.specRelease IS NULL
RETURN sp.specNumber AS sn            // 이 집합에 없는 번호만
CREATE (sp:Spec {id: $id, specNumber: $sn, _dynamic: true})
```

로그의 `Dynamic Spec created` 는 이번 실행에서 새로 만든 수다. 재적재에서는 0 이 정상이다. 입력의 읽기가 바뀌어 번호가 사라진 `_dynamic` 노드는 간선만 제거되고 남으므로, 정합화가 이번 입력에 없고 간선이 하나도 없는 것을 지운다(간선이 있으면 다른 단계에서도 사용하는 노드라 남긴다).

#### 3종 관계 생성

```cypher
MATCH (cr:CR {tdocNumber: $tdoc})
UNWIND $specs AS sn
MATCH (sp:Spec {specNumber: sn}) WHERE sp.specRelease IS NULL
MERGE (cr)-[:AFFECTS_CORE_SPEC]->(sp)
```

(AFFECTS_TEST_SPEC, AFFECTS_OM_SPEC도 동일 패턴). 🔴 `specRelease IS NULL` 이 빠지면 같은 번호의 release-키 변형 전부에 간선이 붙는다 — CR 이 명시하지 않은 release 를 고쳤다는 거짓 간선이다(릴리스 구분 없는 노드 간선 5,619 에 릴리스별 중복 관계 25,206개가 더 생겼던 적이 있다).

### 6. MODIFIES_SECTION

`clauses_affected` 문자열(`"4.5, 4.5A, 4.9"`)을 쉼표·세미콜론으로 나누고 괄호 주석을 지운 뒤, `SectionIndex.resolve(spec, clause, CR release)` 로 release-키 sectionId(`{spec}-Rel-{N}-{secnum}`)를 찾는다. 해소 순서는 Phase-3 `migrate_to_release_aware.py` 와 같다: exact → fallback-le(target 이하 최신) → fallback-fwd → drop, release 미상이면 latest. 서로 다른 clause 가 같은 Section 으로 해소될 수 있으므로 CR 별로 중복을 지운다.

```cypher
MATCH (cr:CR {tdocNumber: $tdoc})
UNWIND $sids AS sid
MATCH (sec:Section {sectionId: sid})
MERGE (cr)-[:MODIFIES_SECTION]->(sec)
MERGE (sec)-[:MODIFIED_BY_CR]->(cr)
```

당시 해소 통계 기록: exact 16,482 · fallback-fwd 17,939 · fallback-le 3,923 · drop-nosec 3,880 · drop-nospec 10,040. [README의 별도 집계](README.md#kg-관계-수)에는 잇지 못한 절이 각각 3,701개 · 9,993개로 적혀 있다. 두 기록은 입력·집계 검증 기록을 대조할 대상으로 보존하며, 같은 시점의 동일 모집단 수치로 합치지 않는다.

### 7. 정합화 (reconcile)

MERGE 는 입력에서 빠진 것을 지우지 않는다. 그대로 두면 KG 는 지난 적재들의 합집합이 되므로, 이 로더만 만드는 것(아래 표)을 입력 JSON 과 맞춘다. 규칙 정본은 설계 명세 「생성 순서」의 [6단계] 정합화 규칙.

| 대상 | 제거 조건 |
|------|------|
| CRPack | crpacks 에 없는 crPackId |
| BELONGS_TO_CR_PACK / HAS_CR | 입력에 없는 (CR, Pack) 쌍 |
| AFFECTS_*_SPEC | 릴리스 구분 없는 노드가 아닌 Spec 으로 간 것, 또는 입력에 없는 (CR, Spec) 쌍 |
| MODIFIES_SECTION / MODIFIED_BY_CR | 이번 해소 결과에 없는 (CR, Section) 쌍 |
| CR 의 reasonForChange / summaryOfChange / consequencesIfNotApproved | 입력에 없는 CR 에 남은 값 (속성만 지운다 — 노드는 Phase-1 소유) |
| backfill CR 노드 | 입력에 없는 것. 다른 단계에서 생성한 간선(Email Layer `ANCHORS` 등)이 달린 노드는 남기고 수만 보고 |

#### backfill 중복 노드 병합 (인덱스 생성 · 레이블 보장 직후)

backfill CR 노드에는 Phase-1 의 신원(`:Tdoc` 라벨 · `id`)이 없다. Phase-1 이 backfill 뒤에 같은 tdocNumber 의 Tdoc 을 적재하면 `MERGE (t:Tdoc {id})` 가 그 노드를 못 찾고 둘째 노드를 만들어, tdocNumber 로 MATCH 하는 간선·속성이 두 벌이 된다. 이런 backfill 노드를 지우면 그 노드에 달린 다른 단계에서 생성한 간선이 함께 사라지므로, 적재 전에 Tdoc 노드에 **병합**한다 — 다른 단계에서 생성한 간선은 짝으로 옮기고, 짝에 같은 타입·상대·속성의 간선이 이미 있으면 버린다. 짝이 둘 이상이면 정본을 정할 수 없어 건드리지 않고 센다. 짝은 `:CR` 레이블과 상관없이 같은 번호의 `:Tdoc` 이다. 입력에 있는 CR 이면 3절의 레이블 보장이 중복 노드 병합 전에 이미 레이블을 붙였고, 입력에 없는 문서면 Phase-1 이 CR 로 보지 않은 그 Tdoc 이 정본이다. 짝을 `Tdoc:CR` 로만 찾으면 이 둘째 경우의 backfill 노드가 같은 문서의 둘째 노드로 남는다. 정합화는 다른 단계에서 생성한 간선이 붙은 backfill 노드를 지우지 않기 때문이다.

적재기에 레이블 보장이 없고 중복 노드 병합 단계가 `Tdoc:CR` 짝만 찾던 때 적재된 KG 에는 그렇게 남은 노드가 있다. type 이 `discussion` 인 Tdoc 과 번호가 같은 backfill 노드 3개(`R5-192448` · `R5-198137` · `R5-200241`)였고, 지금 적재는 이 세 중복 노드를 병합해 세 번호 모두 Phase-1 의 `:Tdoc` 노드 하나씩만 남는다. id 없이 만든 동적 릴리스 구분 없는 노드도 id 를 받아, 지금 `_dynamic` Spec 16개 모두 id 를 갖는다.

#### 입력 밖 :CR 레이블

> 주의: CR 레이블 보장(`ensure_cr_labels`)은 입력의 CR 기록이 가리키는 Phase-1 Tdoc 에 :CR 을 붙인다. 붙인 레이블은 입력이 바뀌어 그 문서가 CR 기록에서 빠져도 남으므로, 정합화가 마지막 단계에서 해당 레이블을 제거한다. 레이블 제거 대상은 Phase-1 이 적은 Tdoc 목록 Type 이 :CR 종류(`PHASE1_CR_TYPES` = `CR` · `draftCR` · `pCR`, Phase-1 의 `CR_TYPES`)가 아니고, 이번 입력의 CR 기록에도 팩 표지의 소속 행에도 없는 :Tdoc:CR 이다. Type 이 `other` 여도 입력의 CR 이면 둔다. 레이블은 정합화의 다른 삭제 단계가 `(cr:CR)` 로 잡으므로 그 뒤에 제거한다. 로그의 `:CR 레이블 (입력 밖 · Phase-1 비 CR Type)` 이 레이블 제거 건수다. RAN5 에서 레이블을 제거한 대상은 R5-181524 · R5-181525 · R5-192448(모두 `discussion`) 셋으로, 다른 CR 폴더에 든 TP 분석 · 토의 문서라 Phase-4 가 첨부로 뺀 문서다([Step-1](step1_cr_parsing.md) Stage 1-7 의 첨부 주의). CR 서식이 없어 CR 기록에서 뺀 `R5-244000` 은 Phase-1 Type 이 `CR` 이라 레이블을 둔다.

## 적재 결과 (실측)

| 항목 | 수치 |
|------|------|
| CRPack 노드 | 1,430 (tsgMeeting 1,430) |
| Dynamic Spec 노드 | 16 (릴리스 구분 없는 노드 93 중) |
| CR with reasonForChange | 29,420 |
| CR with summaryOfChange | 29,416 |
| CR with consequencesIfNotApproved | 29,408 |
| `BELONGS_TO_CR_PACK` | 29,438 |
| `HAS_CR` | 29,438 |
| `AFFECTS_CORE_SPEC` | 88 |
| `AFFECTS_TEST_SPEC` | 6,292 |
| `AFFECTS_OM_SPEC` | 1 |
| `MODIFIES_SECTION` | 38,324 |
| `MODIFIED_BY_CR` | 38,324 |

(팩 소속 CR 기준. 위 수치는 파서 필드 커버리지와 같다)

### 수치 해석

- **29,438(unique CR) = 팩 소속 CR 29,438**: 그중 3,585 는 Phase-1 Tdoc List 밖이라 3절이 만든 backfill 노드다.
- **Cross-Spec 98.6%가 Test Spec**: RAN5 CR 대부분이 38.5xx Test Spec 내부 변경을 담고 있음을 반영. 간선은 CR 5,638 건에서 나온다.
- **MODIFIES_SECTION 38,324**: `clauses_affected`에 여러 clause가 쉼표로 나열되므로 확장 CR 수보다 큰 것이 정상.

## 실행

```bash
python3 scripts/tsg/RAN/formal/RAN5/phase-4/neo4j/01_load_cr_ontology.py --dry-run   # 기록하지 않고 중복 노드 병합·정합화가 바꿀 건수만 출력
python3 scripts/tsg/RAN/formal/RAN5/phase-4/neo4j/01_load_cr_ontology.py
```

적재 직후 `--dry-run`으로 남은 중복 노드 병합·정합화 변경 건수를 확인한다. backfill CR 수와 CR 서식 대상 부재·빈 칸·충돌 등 진단은 변경 예정 건수와 구분해 해석한다.

## 기술 노트

- 드라이버는 `max_connection_pool_size` 를 지정하지 않는다(`01_load_cr_ontology.py` 의 `GraphDatabase.driver` 호출, 기본값 사용)
- `BATCH_SIZE = 500`: 호출마다 처리하는 최대 행 수
- 로더는 JSON-LD 중간 변환 없이 Step-1 JSON을 직접 읽어 적재 (RAN5 간소화 설계)
- Phase-1 CR 노드 재사용으로 중복 생성 방지. Phase-1 이 backfill 뒤에 같은 tdocNumber 로 `Tdoc` 을 만들면 적재 전에 중복 backfill 노드를 그 Tdoc 에 병합한다(7절)

## 관련 문서

- [Phase-4 Overview](README.md)
- [Step-1: CR Parsing](step1_cr_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)
