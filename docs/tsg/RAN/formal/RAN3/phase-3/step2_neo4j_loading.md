# Step-2: Neo4j Loading

현행 release-aware 적재는 `(specNumber, specRelease)` 키로 Spec을 MERGE한다. 이 문서의 노드·관계 수와 PASS 표시는 기록된 재적재 결과이며, 현행 DB 상태는 실행·검증 절차로 확인한다.

## 개요

대상 TS 24종 중 release 입력이 있는 23종·115 spec-release의 Phase-3 JSON-LD 인스턴스를 Neo4j에 적재한다. Section, TSTable, TSFigure 노드를 생성하고 계층 관계, 교차 참조 관계, Phase-1 Spec 노드와의 연결을 수립한다.

## release-aware 재적재 (✅ 완료, 파괴적 단계)

release-aware 전환은 Stage 4(파서/생성/검증, 비파괴)에 이어 **Neo4j 파괴적 재적재까지 완료되었다**. 기존 Section/Spec 노드를 hybrid 모델(abstract hub Spec + release-키 Spec/Section)로 재생성했다. 재적재 시점 실측: release-키 Section 16,268(legacy 0, 지금은 재파싱으로 16,281), hub Spec 169 + release-키 Spec 115, IN_RELEASE_OF 115, **게이트 6/6 PASS**, **CQ 49/49 100%**. PRE snapshot `ran3-neo4j-PRE-release-aware-2026-06-10.tar.gz` 보존. 아래 표의 latest-only 열은 **재적재 이전 historical 기록**이다.

| 항목 | latest-only (재적재 이전) | release-aware (현재 적재) |
|------|------|------|
| sectionId | `38.413-9.2.3.1` | `38.413-Rel-15-9.2.3.1` |
| Spec 노드 | spec당 1개 (최신) | (specNumber, release)당 1개 — `specInRelease`/`specRelease`/`specVersion` 부착 |
| `MERGE` 키 | sectionId / specNumber | release-키 sectionId / (specNumber, release) |
| 인덱스 | sectionId, tableId, figureId | 동일 (release-키 포함 ID이므로 인덱스 정의 불변) |
| Section 수 | 4,044 | 16,281 (23 spec × release별 final 합산, Spec Appendix A.1.3) |

> 재적재는 `01_load_ts_structure.py`를 release-aware JSON-LD(`instances/phase-3/RAN3/release-aware/`) 입력으로 전환하고, Spec `MERGE`를 (specNumber, release) 복합 키로 바꾼 뒤 snapshot 을 먼저 떠 두고 수행했다. RAN3 Neo4j는 `bolt://localhost:7689`.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | 인덱스 생성 | ✅ 완료 |
| 2-2 | Section/Table/Figure 노드 적재 | ✅ 완료 |
| 2-3 | 계층 관계 생성 | ✅ 완료 |
| 2-4 | 교차 참조 관계 생성 | ✅ 완료 |
| 2-5 | Spec 확장 (hasSection) | ✅ 완료 |

## 적재 순서 (Spec S9.2)

| 순서 | 작업 | 설명 |
|------|------|------|
| 1 | 인덱스 생성 | sectionId, tableId, figureId |
| 2 | Section 노드 | belongsToSpec 관계 포함 |
| 3 | Section 계층 | parentSection, hasSubSection |
| 4 | TSTable/TSFigure 노드 | tableInSection, figureInSection |
| 5 | 교차 참조 | referencesSection, referencedBySection |
| 6 | Spec 확장 | hasSection (Spec -> level 1 Section) |

## 노드

지금 그래프(release-aware 재적재 후, 재파싱 반영)의 실측 수량이다.

| 노드 | 수량 | 속성 |
|------|------|------|
| Section | 16,281 | sectionId, sectionNumber, sectionTitle, level, isVoid |
| TSTable | 64 | tableId, tableNumber, tableCaption |
| TSFigure | 1,924 | figureId, figureNumber, figureCaption |

## 관계

그래프의 관계 타입 이름이다. 괄호 안은 온톨로지 속성 이름이다.

| 관계 | 설명 | 수량 |
|------|------|------|
| `BELONGS_TO_SPEC` (`belongsToSpec`) | Section -> Spec | 16,281 |
| `HAS_SECTION` (`hasSection`) | Spec -> Section (level 1) | 920 |
| `PARENT_SECTION` (`parentSection`) | Section -> Section (부모) | 15,361 |
| `HAS_SUB_SECTION` (`hasSubSection`) | Section -> Section (자식) | 15,361 |
| `CONTAINS_TABLE` (`containsTable`) | Section -> TSTable | 64 |
| `TABLE_IN_SECTION` (`tableInSection`) | TSTable -> Section | 64 |
| `CONTAINS_FIGURE` (`containsFigure`) | Section -> TSFigure | 1,924 |
| `FIGURE_IN_SECTION` (`figureInSection`) | TSFigure -> Section | 1,924 |
| `REFERENCES_SECTION` (`referencesSection`) | Section -> Section (교차참조) | 934 |
| `REFERENCED_BY_SECTION` (`referencedBySection`) | Section -> Section (역참조) | 934 |
| `REFERENCES_SPEC` (`referencesSpec`) | Section -> Spec (규격 번호 참조) | 1,059 |

### RAN3 관계 통계

| 관계 | RAN3 |
|------|------|
| Section 계층 | **15,361** |
| 교차 참조 | **934** |
| hasSection | **920** |
| Table 관계 | 64 |
| Figure 관계 | **1,924** |
| Spec 참조 | 1,059 |

### RAN3 고유 특성

- **교차 참조가 적다**: 934건(RAN2 는 4,471건). RAN3 TS는 Interface별 독립 프로토콜이라 절 사이 상호 참조가 적다
- **Table 관계가 적다**: 64건. ASN.1 기반 IE 정의가 대부분이라 캡션 형식 Table이 거의 없다
- **Spec-외부 참조 별도 관리**: `REFERENCES_SPEC` 1,059건(절 → 규격 번호 참조)은 별도 관계로 관리

## 환경

| 항목 | 값 |
|------|-----|
| Neo4j | 5.26.0 + APOC |
| Bolt 포트 | 7689 (RAN3 전용 DB) |
| Password | `.env` 의 `NEO4J_PASSWORD` |
| 배치 크기 | 500 노드/관계 |

## 핵심 설계 결정

### 배치 처리

노드·관계 입력은 500건씩 나눠 질의합니다. 정합화와 전체 적재를 하나의 트랜잭션에서 수행하고, 필수 관계 수를 확인한 뒤 커밋합니다. 적재 도중 오류가 발생하면 이 트랜잭션의 변경을 롤백합니다. 인덱스 생성은 별도로 실행합니다.

### 2-패스 적재

노드를 먼저 생성한 뒤 관계를 나중에 생성. 순환 참조 문제 방지.

### Spec 노드 확장 전략

각 release의 Spec 노드를 `(specNumber, specRelease)`로 구분하고, release와 무관한 Phase-1 Spec 허브에 `IN_RELEASE_OF`로 연결한다. `hasSection`은 해당 release Spec의 최상위 Section에 연결한다.

### 양방향 관계 생성

모든 관계를 양방향으로 생성하여 양쪽에서 탐색 가능:
- `parentSection` <-> `hasSubSection`
- `containsTable` <-> `tableInSection`
- `containsFigure` <-> `figureInSection`
- `referencesSection` <-> `referencedBySection`

### 인덱스 전략

적재 전 sectionId, tableId, figureId에 인덱스를 생성하여 MATCH 성능 최적화.

### 입력과 맞추기 (reconcile)

적재기는 MERGE 만으로는 입력에서 사라진 것을 지우지 못한다. 재파싱으로 거짓 절 인용이 빠져도 이전 적재가 만든 `REFERENCES_SECTION` 이 그래프에 남고, 입력에서 사라진 절도 남는다. 그래서 적재 전에 공용 모듈 `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py` 의 `reconcile_structure()` 로 입력 범위의 구조를 입력과 맞춘다.

- **범위**: 입력에 든 spec 의 `{spec}-Rel-` 접두 ID 를 가진 Section · TSTable · TSFigure, 그리고 그 spec 의 release-키 Spec 에 `BELONGS_TO_SPEC` 로 걸린 Section.
- **소유 간선**: 이 적재기가 만드는 구조 간선 타입(`OWNED_REL_TYPES`)은 범위 안에서 전부 삭제하고 입력에서 다시 생성한다.
- **입력 밖 노드**: 다른 단계에서 생성한 간선(CR `MODIFIES_SECTION` · Email `ANCHORS` · `definedInSection` 등)이 없으면 지우고, 있으면 남기고 개수와 ID 를 보고한다. 남은 노드는 그 간선을 생성하는 단계를 다시 실행한 뒤 이 적재기를 한 번 더 돌리면 정리된다.
- 다른 단계에서 생성한 간선은 건드리지 않는다.

`--dry-run` 은 삭제할 간선 수와 입력 밖 노드 수만 세고 쓰지 않는다. 삭제할 간선 수는 소유 타입별 간선 수의 합과 같아야 한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN3/phase-3/neo4j/01_load_ts_structure.py` | TS 구조 Neo4j 적재 |

## 실행 방법

```bash
# TS 구조 Neo4j 적재
# 삭제할 간선 수 · 입력 밖 노드 수만 확인 (쓰지 않음)
python scripts/tsg/RAN/formal/RAN3/phase-3/neo4j/01_load_ts_structure.py --dry-run
python scripts/tsg/RAN/formal/RAN3/phase-3/neo4j/01_load_ts_structure.py
```

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-1: TS Parsing](step1_ts_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)
- [TS Structure Ontology Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-04-06 | 초기 적재 완료 (4,044 Section, 12 Table, 498 Figure) |
| 2026-04-06 | 교차 참조 119개 양방향 관계 생성 |
| 2026-04-06 | Phase-1 Spec 노드 확장 (hasSection 187개) |
| 2026-06-10 | release-aware 재적재 설계 명시(Spec=(specNumber, release), release-키 sectionId). 재적재 자체는 파괴적 단계로 보류(Stage 5+) — 위 통계는 latest-only 현 상태. release-aware 파서 baseline은 Spec Appendix A.1.3 |
| 2026-10-14 | 노드·관계 표를 지금 그래프 실측으로 교체(재파싱 후 재적재 반영, 관계는 그래프 타입 이름으로 표기). 누적 통계 절은 다른 phase 와 섞여 값을 세울 수 없어 지웠다 |
| 2026-10-17 | 다른 문서 인용 읽기 규칙(`ts_citation`, [Step 1](step1_ts_parsing.md) 「교차 참조」 항목) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 495→934(더해진 것 452 · 빠진 것 13) · REFERENCES_SPEC 939→1,059, Section · 표 · 그림 · 계층은 그대로(구조 파일 115개 차이 0). 빠진 것은 다른 문서의 절 인용(`Section 6 of IETF RFC 5905`)을 제 TS 의 절로 잇던 간선이다. 다른 TS 를 가리키는 절 간선 21→83. CQ 49/49 PASS |
