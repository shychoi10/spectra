# TR release-aware 확장 계획 (선별 14 TR)

> 상태: **Stage 1~4의 기존 실행과 검증 결과 보존** (§6). 이 문서는 당시 선별 범위와 적용 방법을 설명한다. 현재 환경의 완료 상태는 같은 입력·설정으로 다시 검증한다.
> 실측 범위: 3GPP Specs archive 전수 조회, 5 WG TR 150개.
> 선행 패턴: TS의 Release별 수집·절 그룹핑·가산 적재. 현재 운영 절차는 [갱신 안내](../../../common/process/internal_update_guide.md)를 따른다.

---

## 1. 질문과 답 (실측)

**질문**: TR도 TS처럼 release마다 버전이 따로 있는가? 그렇다면 온톨로지(Neo4j)와 Qdrant에 release-aware 확장이 필요한가?

**답**: 조사한 5 WG TR 150개 중 Rel-15 이상 release-final이 둘 이상인 TR은 14개였다. 당시 3GPP Specs archive 조회 결과는 다음과 같다.

| WG | TR 수 | 2+ release-final | 1개 | 0개(pre-Rel-15만) |
|---|---|---|---|---|
| RAN1 | 26 | 3 | 19 | 4 |
| RAN2 | 8 | 1 | 6 | 1 |
| RAN3 | 12 | 0 | 10 | 2 |
| RAN4 | 101 | 8 | 90 | 3 |
| RAN5 | 3 | 2 | 1 | 0 |
| **계** | **150** | **14 (9.3%)** | 126 | 10 |

이 조사에서는 여러 release에 판본이 존재하는 14개를 우선 확장 대상으로 골랐다. release-final이 하나인 126개와 pre-Rel-15 판만 확인된 10개는 별도로 구분했다. 새 수집 범위를 정할 때도 TR별 가용 판본을 확인한다.

### 1.1 외부 교차검증 (웹 + 타 분석 대조)

**검증 대상 주장**: "TR은 연구 아이템이라 TS처럼 과거 release별 관리가 필요 없고 최신만 있으면 된다."

**판정: 대체로 사실이나 일괄 정책으로는 오류.** 근거:

1. **문서별 판본 확인**: 이 계획의 수집 목록에는 38.901 등 여러 release의 판본이 있는 TR이 포함된다. TR이라는 문서 유형만으로 최신판 하나를 선택하기보다, 각 규격의 가용 판본을 확인해 범위를 정한다.
2. **집계 범위**: 위 9.3%(14/150)는 조사한 RAN1~5의 TR 목록에서 나온 값이다. CA나 다른 TSG·WG로 확장할 때는 그 대상 목록에서 별도로 집계한다.
3. **방법론 주의**: "release별 final 존재" ≠ "본문이 실제로 다름". 3GPP auto-upgrade로 내용 변화 없이 버전만 올라간 사본이 섞일 수 있어, 존재 기반 비율은 내용 진화 비율의 상한. 본 계획 Stage 2의 절 단위 SHA-256 그룹핑이 이를 흡수(실제 divergent 절만 임베딩).

## 2. 예외: release마다 진화하는 living TR 14개

| WG | TR | release-finals | 성격 |
|---|---|---|---|
| RAN1 | 38.901 | Rel-15~19 (5개) | 채널 모델 — release마다 개정되는 대표 living TR |
| RAN1 | 38.843 | Rel-18~19 | AI/ML for NR air interface |
| RAN1 | 38.769 | Rel-19~20 | Ambient IoT (Rel-20 진행 중, 로컬 k00 보유) |
| RAN2 | 38.822 | Rel-15~19 (5개) | **UE feature list** — release마다 갱신, 답변 가치 높음 |
| RAN4 | 38.863 | Rel-17~19 | NTN RF (3개) |
| RAN4 | 38.921 | Rel-17~19 | 7~24GHz (3개) |
| RAN4 | 38.741/761/817-01/849/854/870 | 각 2개 | RF/coexistence study 연장분 |
| RAN5 | 38.903 | Rel-15~19 (5개) | test tolerances — living |
| RAN5 | 38.905 | Rel-15~19 (5개) | test point derivation — living |

- 14 TR의 release-final 총합 **42개**, 로컬 보유는 각 TR 최신 1개(14개) → **추가 수집 ~28개 zip** (소규모).
- 확장 전 TR VDB 규모(latest-only): ran1 2,967 / ran2 674 / ran3 486 / ran4 12,236 / ran5 379 = 16,742 포인트.

## 3. 실행 계획 (TS 패턴 축소 재사용, 4 Stage)

TS release-aware에서 검증된 패턴을 그대로 쓰되, 대상을 14 TR로 한정한다.

### Stage 1 — 수집 (additive, 비파괴)
- `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py`의 fetch/select 로직을 TR 경로(`data/corpus/tsg/RAN/formal/TR/{WG}/source/{spec}/{release}/`)로 일반화 (`--doc-type TR` 옵션 또는 자매 스크립트).
- 대상: 14 TR의 비보유 release-final ~28개. min-release 15 정책 동일 적용(pre-Rel-15 10개 TR은 범위 밖, TS와 동일 기준).
- 주의: 38.769는 Rel-20 final 존재(k-코드) — TS 파이프라인의 release 디코딩(base-36 major)은 k=20을 이미 처리 가능, Rel-20 포함 여부만 결정(권고: 포함, archive에 final이 있으므로).

### Stage 2 — 파서 release-aware (Phase-5/9 파서 재사용)
- TR release 판별은 **cover page(Release N + Title) 우선** — 파일명 stem 휴리스틱 단독 금지 (Phase-5 파서 교훈: cover 미사용이 과거 root cause였음, `lesson_tr_parser_cover_page_root_cause`).
- TS와 동일한 절 단위 SHA-256 그룹핑: (TR, 절번호)별 release 본문 hash → ontology/input 본문과 일치하는 그룹 = 기존 latest 포인트.

### Stage 3 — Neo4j (Phase-5 KG 가산)
- TS hybrid 패턴 재사용: TR hub Spec 노드 유지 + release-키 가산층 + `IN_RELEASE_OF`. 14 TR만 release-키 Section 생성, 나머지 136개는 현행 유지(이미 release-정확).
- 게이트: TS Stage 5와 동일(사전 snapshot, 기존 수 보존, CQ 회귀 0).

### Stage 4 — Qdrant (가산 임베딩)
- TS와 동일: `05_parse_release_sections.py`/`02_load_release_points.py` 패턴을 `{wg}_tr_sections` 컬렉션용으로 변형. 기존 포인트 무손실 보존(`isLatest`/`specReleases` payload) + divergent 그룹만 신규 임베딩(`releaseAware=true`).
- 규모 추정: 14 TR ⊂ 현 16,742 포인트의 일부 × divergence율 → **수천 청크 수준으로 예상되나 Stage 2 그룹핑 실측 후 확정** (§3.6 체크: >1만 청크면 근거/대안 재보고).
- retrieval: TS와 동일 계약(기본 = releaseAware 제외 필터 → 종전과 동일, release-pinned = `specReleases` 필터). `catalog_helpers.py`는 컬렉션-불문 동작이므로 변경 불요 확인만.

## 4. 하지 않을 것

- 우선 확장 대상 밖인 TR 136개(§1의 단일 release-final 126개와 pre-Rel-15 10개)의 재적재/재임베딩. 이 계획은 여러 release-final을 가진 14개를 선별 확장한다.
- TSG_RAN TR 10개 수집 (별도 범위 결정 사항, 본 계획 범위 밖).
- 38.818: archive 리스팅 403/404 — 현 보유본 유지, 별도 조사 항목으로만 기록.

## 5. 게이트/검증 (전 Stage 공통)

1. 모든 파괴 가능 단계 전 snapshot (Qdrant `create_snapshot`, Neo4j tar).
2. 적재 게이트 3종: 기존 포인트 수 보존 / 총합 = 기존+신규 / 임베딩 실패 0.
3. probe: TS probe P1~P5 동형(기본 경로 불변, removed-clause 검색, payload 무결성, semantic release-pinned).
4. `run_all_integrity_checks.py --strict` 회귀 0.

## 6. 실행 결과 (전 Stage 완료)

### Stage 1 — 수집 ✅
- `download_ts_releases.py`에 `--doc-type {TS,TR}` 일반화 후 **42/42 release-final 수집, 실패 0** (RAN1 9 / RAN2 5 / RAN4 18 / RAN5 10). 메타데이터 `data/corpus/tsg/RAN/formal/TR/{WG}/source/metadata/release_download_metadata.csv`.
- RAN5 Rel-15 final 2건은 .doc(pre-docx 시대) → soffice 변환, python-docx 파싱 정상 확인. 38.903/38.905 Rel-15는 본문 자체가 골격 수준(실측: 각 43/37 문단)으로 작은 크기가 정상.
- 38.769 Rel-20(k00) 포함 수집.

### Stage 2 — 절 그룹핑 ✅
- 4 WG `scripts/tsg/RAN/formal/{WG}/phase-9/tr-parser/02_parse_release_chunks.py` (living TR=Rel-* 디렉토리 자동 식별, input-hash 의사-release 판별). 산출 `vectordb/parsed/tr/{WG}/release-aware/release_groups.json`.
- divergent 신규 임베딩 청크 **249** = RAN1 102 / RAN2 8 / RAN4 88 / RAN5 51 (§3.6 1만 임계 대비 1/40 수준 — 추정치 "수천"보다 작은 이유는 accretion 패턴: 38.822는 Rel-15 5청크→Rel-19 163청크로 절 추가 위주 성장, divergent 절은 8개뿐. 38.921은 3 release 간 divergence 0 — "존재≠본문 다름" §1.1 방법론 주의의 실증).
- 14/14 TR input_parsed=True, 파싱 실패 0.

### Stage 3 — Neo4j 가산 ✅
- 계획의 "release-키 Section 생성"은 전제 보정: Phase-5 KG는 TR을 문서 수준으로만 모델링(TR Section 노드 부재). TTL v4.1 `tdoc:Spec`(TS or TR 공용)+`inReleaseOf`가 TR을 이미 포괄 → **문서 수준 release-키 Spec 변형 노드 가산**으로 적용(TTL 변경 0).
- `scripts/tsg/RAN/formal/{WG}/phase-5/neo4j/02_load_tr_release_specs.py`: **42 변형 노드**(hub 14 불변) + IN_RELEASE_OF 42 + SPEC_IN_RELEASE 42. 버전 출처=다운로드 메타데이터 CSV. WG별 변형 속성 관례 준수(RAN1/2=`id`, RAN4/5=`specInRelease` — 기존 TS 변형 실측). 그런데 RAN4/5 의 이 값은 자기 Spec IRI 여서, TS 설계서 Release Integrity R5 가 정한 Release 노드 IRI(`tdoc:release/Rel_NN`)와 달랐다. TS · TR 적재기는 Release IRI 를 쓰도록 고쳤고, DB 는 다시 적재하기 전까지 옛 값이다.
- 게이트 6종(변형 delta=CSV행 / hub 불변 / IN_RELEASE_OF delta / hub 연결 전건 / Release 연결 전건 / 순수 가산) ×4 WG 전부 PASS.

### Stage 4 — Qdrant 가산 ✅
- `scripts/tsg/RAN/formal/{WG}/phase-9/qdrant/02_load_release_points.py` (snapshot → payload 인덱스 → isLatest/specReleases 기본값 → latest 그룹 정밀 갱신 → divergent 신규 임베딩).
- 결과: ran1 2,967→3,069(+102) / ran2 674→682(+8) / ran4 12,236→12,324(+88) / ran5 379→430(+51). 게이트 3종×4 WG 전부 PASS. 리포트 `logs/common/{WG}/release-aware-migration/tr_vdb_report.json`.
- 균일 검색 계약: living TR 외 **단일-release TR에도** 기존 release payload 기반 `specReleases=[그 release]` 부여 → release-pinned 질의가 TR 종류 불문 동작. 예외 1건: ran4 38.803(release 메타 None) → specReleases 미부여(근거 없는 값 날조 금지).
- RAN5 보정: 파서 tr_meta가 Neo4j 최신 버전을 모든 청크에 넣는 결함 발견 → 신규 포인트 trVersion을 CSV (TR, release) 실측 버전으로 교정 적재.

### 검증 ✅
- probe 5종 PASS: P1 기본 경로(must_not releaseAware) 4 컬렉션 기존 수 보존 / P2 38.901 Rel-15 pinned 검색 / P3 38.901 §7.5 Rel-15 변형 vs latest 본문 상이 / P4 신규 249 포인트 payload 무결성 전수 0결함 / P5 semantic Rel-15 pinned(단일-release TR 38.900 자연 포함 = 균일 계약 동작 확인).
- `detect_baseline_drift.py` drift 0 (44 in-range) + `run_all_integrity_checks.py --strict` **15/15 PASS**.
- RAN3: living TR 0 → 계획대로 무변경.
