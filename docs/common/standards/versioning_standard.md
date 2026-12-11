# Versioning Standard (프로젝트 통일 버전 관리 기준)

> SoT. 프로젝트 전체의 버전 관리 단일 기준.
> 원칙: **파일명은 기능을 가리키고, 버전·변경은 git history + (필요시) changelog 로 추적한다.** 버전 "숫자"는 추적의 권위가 아니라 표기 — 권위는 git + changelog.

핵심 분류: artifact 마다 **버전 표기 방식 / 추적 권위 / 금지** 가 정해져 있다. 새 코드·데이터·문서를 만들 때 이 표를 따른다.

| Artifact class | 버전 표기 | 추적 권위 | 의미론 |
|---|---|---|---|
| **Python 모듈/스크립트** | `__version__` 변수 (**optional**) | git history + docstring `## Changelog` | SemVer **형식** lineage 태그 (strict SemVer 아님) |
| **Ontology TTL** (`tdoc-ontology.ttl`, `*-shapes.ttl`) | `owl:versionInfo` + `owl:versionIRI` + `owl:priorVersion` (**의무 3종**) | TTL 자체 + commit `(M/m/p)` 태그 | **Strict SemVer** (아래 §SemVer) |
| **Config** (`ontology/config/`) | `version` (SemVer) + `enhancement_log` / `schema_version` / `catalog_version` | 파일 내 `enhancement_log` (버전별 날짜·변경) + git | provenance changelog |
| **Lessons store** (`lessons/*.yaml`) | `schema_version` (yaml 스키마 형식 버전) | git + cycle log | entry id(P-/FR-/R-/AP-)+cycle 가 내용 추적 |
| **Docs / 답변** | (버전 표기 없음) | git history + 문서 내 날짜/cycle | 파일명·본문에 버전 접미사 금지 |
| **3GPP spec/TR 판본 인용** (`v15.5.0`, `v0.0.1` 등) | — | — | **도메인 데이터 — 본 표준 적용 안 함** (우리 artifact 버전 아님) |

## 공통 절대 규칙

1. **파일명에 `_v<N>` / `v<N>` 접미사 금지.** 새 iteration = 새 파일이 아니라 **같은 파일 수정**. 아래에 명시한 의미상 예외와 기존 보존 원장에 결속된 연구 소스는 해당 계약을 따른다.
2. **버전 숫자 옆에 설명 prose 금지.** 변경 설명은 `## Changelog`/`enhancement_log`/commit 이 한다. `# SemVer ...`, `# 버전 태그 — major 3 은 …` 같은 변수-옆-주석 금지 (bare `__version__ = "X.Y.Z"`).
3. **over-claim 금지.** 코드가 소비하지 않는 `__version__` 을 "strict SemVer 준수" 라 칭하지 않는다 (그것은 lineage 태그). major 가 구 `_vN` 파일명 계보일 수 있고 breaking-count 아님.
4. **고아 레이블 금지.** `vN` 을 쓰면 그 계열이 실재해야 한다 (v1/v3 없는 단독 "v2" 금지).
5. **버전 정책은 한 곳(본 문서).** 다른 문서는 중복 서술하지 말고 링크.

## Python `__version__` 세부

- **optional** — 없어도 됨. 있으면 bare `__version__ = "X.Y.Z"` (주석 X).
- audit 도구가 자기 `__version__` 을 report 출력에 넣어 **소비**하면(예: `audit_filename_versioning.py`) 유지 의무.
- **🔴 위치 함정**: `from __future__ import annotations` 파일은 순서가 `"""docstring"""` → `from __future__ import annotations` → `__version__` → 나머지 import. `__version__` 을 future import 앞에 두면 `SyntaxError`.
- rename 시: 같은 commit 에서 `from <old> import`·문자열 경로·활성 docs 전방참조 정정. cycle-log 등 역사 기록의 옛 이름은 보존.

## SemVer (Ontology TTL 전용 — strict)

| Bump | 트리거 |
|---|---|
| **MAJOR** | 클래스 삭제 / `rdfs:subClassOf` 변경 / property domain·range 좁힘 / IRI namespace 변경 |
| **MINOR** | 신규 클래스·property (backward-compatible) |
| **PATCH** | comment/label/오탈자 |

- `versionInfo` 숫자 == `versionIRI` 숫자, `priorVersion` 체인 단조 증가. ontology ↔ shapes 동일 버전 정렬.
- `release_package/ontology/*.ttl` 은 **공개 release 버전**(별개 lineage).

## 파일명 예외와 보존 계약

- **측정 세대 이름**: `audit_filename_versioning.py`의 `WHITELIST_RELATIVE`에 선언된 파일. 이름이 소스 개정판이 아니라 확정된 측정 입력·산출물의 세대를 가리키는 경우다.
- **보존 원장에 등록된 연구 소스**: 원장 전체의 경로·크기·SHA-256을 검증한 뒤 고정 파일명으로 보존한다. 누락·변조는 검사 실패이며, 새 버전 파일을 추가하는 일반 예외로 사용하지 않는다.
- **비교 문서**: `spectra_v2_vs_v3_*.md` (v2 와 v3 비교 내용 자체).
- **레거시 history snapshot**: `docs/capability/answer/evaluation/answers/spectra_v*/` (cycle별 답변 evolution — 보존, 신규 생성 금지).

## 범위 밖 — 별개 lineage / 데이터 (본 표준 미적용)

프로젝트의 버전 레이블은 위 표의 **관리 대상**이거나 아래 두 가지 **적용 제외 대상** 중 하나여야 한다. 어느 쪽에도 해당하지 않는 버전 레이블은 위반이다.

- **`release_package/`** — 공개 release 산출물. 자체 release 버전 lineage (`owl:versionInfo "1.0.0"`, `spectra_cq_v1.0` 등). 활성 dev 버전과 별개.
- **3GPP spec/TR 판본 인용** (`v15.5.0`, draft `v0.x.y`) — 도메인 데이터 (메인 표 마지막 행).

## Backwards-compat

- 같은 파일 안 신/구 함수 공존 + `@deprecated` (옛 함수 호출 시 warning). 별도 `_v2` 파일 X.
- 옛 파일은 `git rm` — git history 가 archive (`_archive*` 디렉토리 신설 금지).

## 검증

- `python3 scripts/common/data-integrity/audit_filename_versioning.py --strict` — Python 파일명 끝 `_v[N]`과 의미상 예외, 연구 소스 보존 원장을 함께 검증한다. `run_all_integrity_checks.py`에 통합되어 있다.
- `rg --files scripts -g '*_v[0-9]*.py'`는 후보 탐색이다. 이름 중간에 측정 세대가 든 파일과 고정 보존 소스도 출력하므로, 검색 건수만으로 정책 준수를 판정하지 않는다.
