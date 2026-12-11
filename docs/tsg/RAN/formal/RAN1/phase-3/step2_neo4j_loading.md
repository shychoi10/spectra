# Step-2: Neo4j Loading

현행 release-aware 적재는 `(specNumber, specRelease)` 키로 Spec을 MERGE하고 릴리스별 Section과 연결한다. 전환 전 latest-only 설계는 아래 비교 표와 설계 이력에서 구분한다.

## 개요

RAN1 TS(Technical Specification) 8개 문서의 Phase-3 JSON-LD 인스턴스를 Neo4j에 적재한다. Section, TSTable, TSFigure 노드를 생성하고 계층 관계, 교차 참조 관계, Phase-1 Spec 노드와의 연결을 수립한다.

## release-aware 재적재 (✅ 완료, 파괴적 단계)

release-aware JSON-LD 산출물(`instances/phase-3/RAN1/release-aware/`)을 입력으로 **파괴적 재적재가 완료되었다**. 기존 latest-only Section/Spec 노드를 hybrid 모델(abstract hub Spec + release-키 Spec/Section)로 교체했다. 재적재 때 실측: release-키 Section 3,949(legacy 0), hub Spec 83 + release-키 Spec 36, IN_RELEASE_OF 36, **게이트 5/5 PASS**, **CQ 53/53 100%**. PRE snapshot `ran1-neo4j-PRE-release-aware-2026-06-10.tar.gz` 보존. 아래 비교 표의 latest-only 열은 **재적재 이전 historical 기록**이다.

| 항목 | latest-only (재적재 이전) | release-aware (현재 적재) |
|------|------|------|
| sectionId | `38.214-5.1.3.2` | `38.214-Rel-15-5.1.3.2` (release 토큰 포함) |
| Spec 노드 | spec당 1개 (8) | spec×release당 1개 (36) + `specInRelease`/`specRelease` |
| MERGE 키 | `sectionId` (release 무관) | `sectionId` (release 포함 → release별 분리) |
| 인덱스 | sectionId, tableId, figureId | 동일 (+ release 차원은 ID에 내포) |
| Section 수 | 1,003 | 3,949 |
| TSTable / TSFigure | 680 / 13 | 2,376 / 50 |

> RAN1 generate는 `referencesSpec`를 산출하지 않으므로 R6(referencesSpec 동일-release Spec 노드)은 RAN1에 미적용. R1~R5만 적용된다.

## Stage

| Stage | 내용 | 상태 |
|-------|------|------|
| 2-1 | 인덱스 생성 | ✅ 완료 |
| 2-2 | Section/Table/Figure 노드 적재 | ✅ 완료 |
| 2-3 | 계층 관계 생성 | ✅ 완료 |
| 2-4 | 교차 참조 관계 생성 | ✅ 완료 |
| 2-5 | Spec 확장 (hasSection) | ✅ 완료 |

## 적재 순서 (Spec §9.2)

| 순서 | 작업 | 설명 |
|------|------|------|
| 1 | 인덱스 생성 | sectionId, tableId, figureId |
| 2 | Section 노드 | belongsToSpec 관계 포함 |
| 3 | Section 계층 | parentSection, hasSubSection |
| 4 | TSTable/TSFigure 노드 | tableInSection, figureInSection |
| 5 | 교차 참조 | referencesSection, referencedBySection |
| 6 | Spec 확장 | hasSection (Spec → level 1 Section) |

## 노드

기존 release-aware 재적재·재파싱 반영 뒤 측정한 수량이다. 재실행 시 입력과 적재 로그를 함께 대조한다.

| 노드 | 수량 | 속성 |
|------|------|------|
| Section | 3,949 | sectionId, sectionNumber, sectionTitle, level, isVoid |
| TSTable | 2,376 | tableId, tableNumber, tableCaption |
| TSFigure | 50 | figureId, figureNumber, figureCaption |

## 관계

그래프의 관계 타입 이름이다. 괄호 안은 온톨로지 속성 이름이다.

| 관계 | 설명 | 수량 |
|------|------|------|
| `BELONGS_TO_SPEC` (`belongsToSpec`) | Section → Spec | 3,949 |
| `HAS_SECTION` (`hasSection`) | Spec → Section (level 1) | 346 |
| `PARENT_SECTION` (`parentSection`) | Section → Section (부모) | 3,603 |
| `HAS_SUB_SECTION` (`hasSubSection`) | Section → Section (자식) | 3,603 |
| `CONTAINS_TABLE` (`containsTable`) | Section → TSTable | 2,376 |
| `TABLE_IN_SECTION` (`tableInSection`) | TSTable → Section | 2,376 |
| `CONTAINS_FIGURE` (`containsFigure`) | Section → TSFigure | 50 |
| `FIGURE_IN_SECTION` (`figureInSection`) | TSFigure → Section | 50 |
| `REFERENCES_SECTION` (`referencesSection`) | Section → Section (교차참조) | 5,613 |
| `REFERENCED_BY_SECTION` (`referencedBySection`) | Section → Section (역참조) | 5,613 |

## 핵심 설계 결정

### 배치 처리

500 노드/관계 단위 트랜잭션으로 대량 데이터를 안전하게 적재.

### 2-패스 적재

노드를 먼저 생성한 뒤 관계를 나중에 생성. 순환 참조 문제 방지.

### Spec 노드 확장 전략

현행 로더는 `(specNumber, specRelease)`가 같은 Spec 노드를 재사용하거나 생성하고 `hasSection` 관계를 추가한다.

이전 latest-only 설계에서는 Phase-1의 기존 Spec 노드에 관계만 추가했다. 이 설계는 위 비교 표의 재적재 이전 상태에 해당한다.

### 양방향 관계 생성

모든 관계를 양방향으로 생성하여 양쪽에서 탐색 가능:
- `parentSection` ↔ `hasSubSection`
- `containsTable` ↔ `tableInSection`
- `containsFigure` ↔ `figureInSection`
- `referencesSection` ↔ `referencedBySection`

### 인덱스 전략

적재 전 sectionId, tableId, figureId에 인덱스를 생성하여 MATCH 성능 최적화.

### 입력과 맞추기 (reconcile)

적재기는 MERGE 만으로는 입력에서 사라진 것을 지우지 못한다. 재파싱으로 거짓 절 인용이 빠져도 이전 적재가 만든 `REFERENCES_SECTION` 이 그래프에 남고, 입력에서 사라진 절도 남는다. 그래서 적재 전에 공용 모듈 `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py` 의 `reconcile_structure()` 로 입력 범위의 구조를 입력과 맞춘다.

- **범위**: 입력에 든 spec 의 `{spec}-Rel-` 접두 ID 를 가진 Section · TSTable · TSFigure, 그리고 그 spec 의 release-키 Spec 에 `BELONGS_TO_SPEC` 로 걸린 Section.
- **소유 간선**: 이 적재기가 만드는 구조 간선 타입(`OWNED_REL_TYPES`)은 범위 안에서 전부 삭제하고 입력에서 다시 생성한다.
- **입력 밖 노드**: 다른 단계에서 생성한 간선(CR `MODIFIES_SECTION` · Email `ANCHORS` · `definedInSection` 등)이 없으면 지우고, 있으면 남기고 개수와 ID 를 보고한다. 남은 노드는 그 간선을 생성하는 단계를 다시 실행한 뒤 이 적재기를 한 번 더 돌리면 정리된다.
- 다른 단계에서 생성한 간선은 건드리지 않는다.

`--dry-run` 은 제거할 간선 수와 입력 밖 노드 수만 세고 쓰지 않는다. 제거할 간선 수는 소유 타입별 간선 수의 합과 같아야 한다.

## 스크립트

| 스크립트 | 용도 |
|----------|------|
| `scripts/tsg/RAN/formal/RAN1/phase-3/neo4j/01_load_ts_structure.py` | TS 구조 Neo4j 적재 |

## 실행 방법

```bash
# TS 구조 Neo4j 적재
# 제거할 간선 수 · 입력 밖 노드 수만 확인 (쓰지 않음)
python3 scripts/tsg/RAN/formal/RAN1/phase-3/neo4j/01_load_ts_structure.py --dry-run
python3 scripts/tsg/RAN/formal/RAN1/phase-3/neo4j/01_load_ts_structure.py
```

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-01-31 | 초기 적재 완료 (992 Section, 680 Table, 13 Figure) |
| 2026-01-31 | 교차 참조 926개 양방향 관계 생성 |
| 2026-02-11 | regex 수정 반영: Section 992→993 (+38.213-9.A), 교차참조 926→929 |
| 2026-01-31 | Phase-1 Spec 노드 확장 (hasSection 관계 ~60개) |
| 2026-06-10 | release-aware: sectionId에 release 토큰 포함, Spec 노드 spec×release(36)+`specInRelease`/`specRelease` 설계. release-키 Neo4j 재적재는 파괴적 단계로 보류(Stage 5). 본문 수치는 latest-only 기준 유지 |
| 2026-10-14 | 노드·관계 표를 지금 그래프 실측으로 교체(재파싱 후 재적재 반영, 관계는 그래프 타입 이름으로 표기) |
| 2026-10-17 | 다른 문서 인용 읽기 규칙(`ts_citation`, [Step 1](step1_ts_parsing.md) 「교차 참조」 항목) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 4,775→5,613(더해진 것 895 · 빠진 것 57), Section · 표 · 그림 · 계층은 그대로(구조 파일 36개 차이 0). 빠진 것은 다른 문서의 절 인용(`Clause 7.1.1 of [5, TS38.213]`)을 제 TS 의 절로 잇던 간선이다. 다른 TS 를 가리키는 절 간선 1,540→1,832. CQ 53/53 PASS |
