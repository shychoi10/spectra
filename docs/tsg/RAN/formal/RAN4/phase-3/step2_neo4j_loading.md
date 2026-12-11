# Step-2: Neo4j Loading

## 개요

Step-1 파서가 생성한 `ts_{spec}_{release}.json`을 Neo4j RAN4 인스턴스(`bolt://localhost:7690`)에 직접 적재한다. 적재기는 입력 폴더의 `ts_*_Rel-*.json`을 읽으며, 중간 JSON-LD 단계 없이 이 파서 JSON을 기준으로 그래프를 구성한다. Phase-1에서 생성한 추상 Spec 허브가 선행 입력이다.

## release-aware 적재와 이전 전환 기록

아래 수량은 개발 환경에서 release-aware 전환 후 확인한 구축 기록이다. 당시 파서 JSON 106개(28 spec)를 적재한 결과는 release-키 Section 77,895(legacy 0), 허브 Spec 360 + release-키 Spec 106, IN_RELEASE_OF 106, 게이트 6/6 PASS, CQ 49/49 PASS였다. PRE snapshot 파일명은 `ran4-neo4j-PRE-release-aware-2026-06-10.tar.gz`로 기록했다. 당시 CONTAINS_TABLE은 TSTable 45,389개 모두에, CONTAINS_FIGURE는 TSFigure 3,042개 모두에 연결되었다. 각 PC의 입력 범위와 적재 결과는 해당 실행의 출력과 검증 결과에서 확인한다.

| 항목 | latest-only 구축 기록 (전환 이전) | release-aware 구축 기록 (전환 이후) |
|------|------|------|
| sectionId | `38.133-9.2.1` | `38.133-Rel-18-9.2.1` (하이픈 spec 예: `38.101-1-Rel-15-6.2.4`) |
| Spec 노드 | spec당 1개 (최신) | (specNumber, release)당 1개 — `specInRelease`/`specRelease`/`specVersion` 부착 |
| `MERGE` 키 | sectionId / specNumber | release-키 sectionId / (specNumber, release) |
| 인덱스 | sectionId, tableId, figureId | 동일 (release-키 포함 ID이므로 인덱스 정의 불변) |
| Section 수 | 22,374 (아래 표) | 77,895 (28 spec × release별 final 합산, Spec Appendix A.1.3) |

현재 적재기는 `(specNumber, specRelease)`로 판본별 Spec을 식별한다. 실행 전 `validate_release_integrity.py`로 이번 입력의 R1~R6을 검사한다. 기존 DB를 갱신할 때는 해당 DB를 사용하는 업무를 멈추고 [백업 절차](../../../../../common/process/internal_backup_guide.md)에 따라 복구할 수 있는 상태를 준비한다. 적재 중 입력 범위의 소유 구조 간선을 삭제하고 다시 생성하는 범위는 아래 정합화 절에 설명한다.

## 현재 적재 순서

1. `parsed_ts/RAN4/ts_*_Rel-*.json`을 읽고 각 파일의 Section 목록이 비어 있지 않은지 확인한다.
2. Neo4j 연결을 확인하고 인덱스를 준비한다. `--dry-run`에서는 인덱스를 생성하지 않는다.
3. spec별 트랜잭션을 열어 기존 구조를 입력과 맞춘 뒤, 판본별 Spec과 Section·TSTable·TSFigure를 적재한다.
4. `IN_RELEASE_OF`, 절의 소속과 계층, 표·그림 소속, 절 사이 참조와 추상 Spec 참조를 연결한다.
5. 필수 구조 관계의 수를 입력과 대조하고 해당 spec의 트랜잭션을 커밋한다.
6. 모든 spec을 적재한 뒤 절의 클래스 라벨을 적용하고 대상 수와 확인 수를 대조한다.

spec별 적재 중 예외가 발생하면 해당 spec에서 삭제·생성한 데이터는 함께 롤백된다. 앞서 커밋한 spec은 유지되며, 마지막 클래스 라벨 적용은 별도 단계다. 이 적재는 WG 전체를 한 번에 롤백하는 방식과 구분한다.

## 이전 latest-only 적재 결과

아래 수량은 release-aware 전환 이전에 spec당 최신 1판을 적재한 기록이다. 전환 후 구축 기록은 상단 표에 두었다.

| 노드/관계 | 수 | 비고 |
|----------|-----|------|
| Section | 22,374 | 파서 출력과 동일 (latest-only) |
| TSTable | 13,190 | 파서 출력과 동일 |
| TSFigure | 854 | 파서 출력과 동일 |
| BELONGS_TO_SPEC | 22,374 | 모든 Section |
| HAS_SECTION | 962 | Spec → level-1 Section |
| HAS_SUB_SECTION | 21,412 | 부모 → 자식 |
| PARENT_SECTION | 21,412 | HAS_SUB_SECTION 역관계 |
| CONTAINS_TABLE | 13,188 | "Table Table" 무효 TH 2건 제외 |
| TABLE_IN_SECTION | 13,188 | CONTAINS_TABLE 역관계 |
| CONTAINS_FIGURE | 854 | 전수 매핑 |
| FIGURE_IN_SECTION | 854 | CONTAINS_FIGURE 역관계 |
| REFERENCES_SECTION | 10,436 | TS 간/내부 Section 참조 |
| REFERENCED_BY_SECTION | 10,436 | 역관계 |
| REFERENCES_SPEC | 1,737 | Section → Spec 참조 |

## 이전 latest-only 결과의 수치 대조

| 항목 | 파서 | Neo4j | 일치 |
|------|------|-------|------|
| Sections | 22,374 | 22,374 | ✅ |
| TSTables | 13,190 | 13,190 | ✅ |
| TSFigures | 854 | 854 | ✅ |
| references (Section) | 10,436 | 10,436 | ✅ |
| references (Spec) | 1,737 | 1,737 | ✅ |
| Void Sections | 544 | 544 | ✅ |

## 이전 latest-only 결과의 미연결 표 2건

파서에서 13,190 Table 생성 → Neo4j CONTAINS_TABLE 관계 13,188개 생성.
차이 2건은 캡션이 `"Table Table ..."`으로 시작하는 무효 TH(Table Header) 파싱 결과로, Section 매핑이 되지 않아 관계를 만들지 못함. 파서 Warning(118건 중 2건)에 기록.

현행 파서는 중복된 캡션 접두어를 하나로 정규화하여 해당 표를 소속 절에 연결한다. 상단의 release-aware 구축 기록에서는 미연결 표가 없었다. 이전에 연결되지 않았던 38.133 `T14.5.1.7.2-4`(Rel-18 · Rel-19)는 부록 절 `A.14.5.1.7.2`에 연결되었다.

## 이전 latest-only 실행의 소요 시간

아래 시간은 위 latest-only 입력을 적재했던 실행의 기록이다. 현재 release-aware 전체 범위의 소요 시간은 각 PC에서 실행한 결과로 확인한다.

| 항목 | 값 |
|------|-----|
| 총 노드 MERGE | 36,418 (Section + TSTable + TSFigure) |
| 총 관계 생성 | ~71,600 |
| 소요 시간 | **4.6초** |
| 방식 | UNWIND + MERGE 배치 |

## 스크립트 & 실행

```bash
# Neo4j RAN4 컨테이너 확인
docker ps | grep neo4j-tdoc-ran4

# 삭제할 간선 수 · 입력 밖 노드 수만 확인 (쓰지 않음)
python scripts/tsg/RAN/formal/RAN4/phase-3/neo4j/01_load_ts_structure.py --dry-run

# 같은 입력을 실제로 적재
python scripts/tsg/RAN/formal/RAN4/phase-3/neo4j/01_load_ts_structure.py
```

## 입출력 경로

```
입력: ontology/output/tsg/RAN/formal/parsed_ts/RAN4/ts_*_Rel-*.json
대상: Neo4j RAN4 (bolt://localhost:7690, 인증 `.env` 의 `NEO4J_PASSWORD`)
```

## RAN4 적재 특성

| 항목 | RAN4 |
|------|------|
| 중간 단계 | **없음** (파서 JSON 직접) |
| 판본 식별 | `(specNumber, specRelease)` |
| 데이터 트랜잭션 | spec별 정합화와 적재 |
| 사전 조회 | `--dry-run`으로 정합화 범위 확인 |

## 입력과 맞추기 (reconcile)

적재기는 MERGE 만으로는 입력에서 사라진 것을 지우지 못한다. 재파싱으로 거짓 절 인용이 빠져도 이전 적재가 만든 `REFERENCES_SECTION` 이 그래프에 남고, 입력에서 사라진 절도 남는다. 그래서 적재 전에 공용 모듈 `scripts/tsg/RAN/formal/common/ts_structure_reconcile.py` 의 `reconcile_structure()` 로 입력 범위의 구조를 입력과 맞춘다.

- **범위**: 입력에 든 spec 의 `{spec}-Rel-` 접두 ID 를 가진 Section · TSTable · TSFigure, 그리고 그 spec 의 release-키 Spec 에 `BELONGS_TO_SPEC` 로 걸린 Section.
- **소유 간선**: 이 적재기가 만드는 구조 간선 타입(`OWNED_REL_TYPES`)은 범위 안에서 전부 삭제하고 입력에서 다시 생성한다.
- **입력 밖 노드**: 다른 단계에서 생성한 간선(CR `MODIFIES_SECTION` · Email `ANCHORS` · `definedInSection` 등)이 없으면 지우고, 있으면 남기고 개수와 ID 를 보고한다. 남은 노드는 그 간선을 생성하는 단계를 다시 실행한 뒤 이 적재기를 한 번 더 돌리면 정리된다.
- 다른 단계에서 생성한 간선은 건드리지 않는다.

`--dry-run` 은 삭제할 간선 수와 입력 밖 노드 수만 세고 쓰지 않는다. 삭제할 간선 수는 소유 타입별 간선 수의 합과 같아야 한다.

## 관련 문서

- [Phase-3 Overview](README.md)
- [Step-1: TS Parsing](step1_ts_parsing.md)
- [Step-3: CQ Validation](step3_validation.md)
- [TS Structure Ontology Spec — 배포용 온톨로지 구축 안내](../../../../../common/process/internal_ontology_guide.md) ([정형 스키마](../../../../../../ontology/schema/tdoc-ontology.ttl))

## 변경 이력

| 날짜 | 변경 내용 |
|------|----------|
| 2026-06-10 | release-aware 전환: release별 final 버전 파싱(파서 JSON 직접 SSoT), sectionId에 release 토큰 포함, Spec 노드 spec×release 분리, specInRelease/specRelease 추가, validate_release_integrity.py 도입. Neo4j 재적재는 보류 |
| 2026-09-24 | 캡션 번호 문법 수정: 번호 첫 토큰을 숫자·부록 문자로 한정하고 겹친 표지("Table Table")를 한 번으로 접음. 재파싱·재적재 실측 — 경고 388 → 382, CONTAINS_TABLE 45,381 → 45,387(TSTable 45,389 중 미귀속 2 = 원문에 절 없는 `T14.5.1.7.2-4`), 미귀속 그림 0 |
| 2026-10-17 | 다른 문서 인용 읽기(`ts_citation`: 머리말과 문서 사이 괄호 · 절 번호 뒤 참고문헌 번호 · 끝 마디 글자 · 나열과 범위) 고침 뒤 재파싱 · 재적재. REFERENCES_SECTION 40,164→61,629(더한 간선 21,650 · 뺀 간선 185, 뺀 간선은 참고문헌 번호가 가리키는 다른 문서의 절을 자기 TS 의 절로 잘못 이은 것) · REFERENCES_SPEC 6,482→8,864, Section · 표 · 그림 · 계층은 그대로(구조 파일 107개 차이 0). 다른 TS 를 가리키는 절 간선 6,418→9,018, release 가 다른 간선 0. CQ 49/49 PASS |
