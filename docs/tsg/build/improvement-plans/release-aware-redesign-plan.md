# SPECTRA Release-Aware 재설계 — 전체 계획 (RAN1~5)

> 기록된 실행 상태 = **Stage 1~5 실행 · Stage 6 부분 · Stage 7~8 미완** — Stage 1~4 실행 흔적 실측 확인(Stage 1 `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py`, Stage 2 같은 폴더 `ts_cover_metadata.py`, Stage 3 당시 스키마 `owl:versionInfo "4.1.0"` 도입 + `tdoc:Release`/`specInRelease`/`inReleaseOf` 선언, Stage 4 `scripts/tsg/RAN/formal/RAN{N}/phase-3/neo4j/migrate_to_release_aware.py` 5 WG). Stage 5(VDB release-aware)도 5 WG 실행 완료 — 단 §4의 fresh 재구축이 아니라 **선별 가산**(기존 latest 포인트 무손실 보존 + divergent 그룹만 신규 임베딩 + `isLatest`/`specReleases`/`releaseAware` payload 가산)으로 진행; 결과 `logs/common/RAN{N}/release-aware-migration/vdb_report.json` 5/5. Stage 6은 부분 반영(`answer_pipeline/catalog_helpers.py`가 `specReleases`/`isLatest` 사용), Stage 7은 미착수(`check_release_scope_leak` 하드코딩 마커가 `audit_answer.py`에 잔존). Stage별 정확한 완료 여부는 §4 각 Stage 표기 + 해당 산출물로 확인할 것. 발단 = 표준화 리뷰어 피드백("Rel-15 기준 질문인데 최신 release(FR2-1/FR2-2, deriveSSB-IndexFromCellInter-r17, Rel-16+ CSI-RS L3 measurement) 내용이 섞임"). 근본 원인은 답변 프롬프트가 아니라 **코퍼스가 spec당 최신 1버전만 보유**하는 데이터 레이어 결함.

이 문서는 release-aware 전환의 설계·구현 근거와 당시 실행 결과를 보존한다. 현행 TS 수집·갱신은
[갱신 안내](../../../common/process/internal_update_guide.md)를 따르며, 현재 스키마 버전은
`ontology/schema/tdoc-ontology.ttl`에서 확인한다. 아래 재개 항목은 현행 구현과 해당 산출물을
대조한 뒤 실행 범위를 확정한다.

---

## 0. 한 줄 정의

재설계 전 SPECTRA는 각 3GPP TS를 **최신 버전 1개**만 수집·적재했다. 같은 spec 번호(예 TS 38.133)도 Rel-15/16/17/18에서 내용이 다른데, 당시 코퍼스에 최신만 있어 "Rel-15 기준"질문에 **구조적으로 정답 불가**. → raw data → ontology → vector DB → retrieval → answer 전 파이프라인을 **release-aware(spec-version-release 단위)** 로 재구축한다.

---

## 1. 재설계 전 상태 (실측 기준선)

§0~1의 latest-only 상태와 본문의 `update_ts.py` 언급은 재설계 전 기준선을 가리킨다. 실행 결과와 재개 지점은 머리말과 §10 마지막 안내에 있다.

### 1.1 Raw data — 최신 1버전만 (확정)
- 당시 latest-only 수집 코드: commit `2110efa1801579bdb77c2e6a49da840541791621`의 `scripts/tsg/RAN/formal/common/phase-0/update_ts.py` (blob `a9a87ef6eaaab8444722b5470fb675b77ae1b901`). `get_ftp_latest()`가 `sorted(zips)[-1]`로 **알파벳상 마지막=최신 1개**만 선택하고, `download_and_extract()`는 새로 저장한 ZIP을 남기고 이전 ZIP과 DOCX·DOC를 정리했다.
- 디스크 레이아웃: `data/corpus/tsg/RAN/formal/TS/{WG}/source/{specNumber}/{code}-{ver}.zip`, spec 폴더당 **zip 1개**. 파일명은 version-coded(`38133-j30.zip`). letter→release: **f=Rel-15, g=16, h=17, i=18, j=19**.
- WG별 TS spec 수: **RAN1=8, RAN2=14, RAN3=25, RAN4=30, RAN5=16 → 합계 93 spec** (현재 각 1버전).
- 메타 CSV(`download_metadata.csv`) 컬럼: `spec, version, filename, status, size, url, timestamp` — **release 컬럼 없음**.
- step3 doc:194 명시: "We download ONLY the latest version per spec, not all 1,131 versions!" (FTP archive엔 전 release 존재).

### 1.2 Ontology — release-blind (충돌 위험)
- `tdoc:Spec`: specNumber 단일 식별(`tdoc:spec/38_133`). `specVersion`은 **덮어쓰는 문자열 속성**(버전 히스토리 없음, Phase-3 spec doc:207에 "단일 버전(최신)" 명시).
- `tdoc:Release` **클래스는 존재**하나 `Tdoc`/`TechnicalReport`(`targetRelease`)·`Feature`(`evolvesAcrossRelease`)에서만 연결. **Spec·Section엔 release 엣지 없음**.
- `tdoc:Section`: 키=`{specNumber}-{sectionNumber}`(예 `38.133-9.10`), `belongsToSpec`=functional(정확히 1 Spec).
- **귀결**: Rel-15와 Rel-17의 같은 clause 9.10을 넣으면 동일 `Section{sectionId:"38.133-9.10"}` 노드에 MERGE → **release별 내용 구분 불가, 덮어쓰기/충돌**.

### 1.3 Vector DB — TS는 release-blind / TR·RAN5-CR은 이미 release-aware
- TS section 컬렉션 `ran{1-5}_ts_sections` payload: `chunkId, sectionId, specNumber, sectionNumber, sectionTitle, level, parentSectionId, chunkIndex, totalChunks, text, tokenCount` (+RAN5만 isAnnex/hasTables/hasFigures). **release/version 필드 전무**.
- 대조군(복제할 정답 패턴):
  - **TR section `ran{1-5}_tr_sections`**: payload에 `release` 존재 + **KEYWORD 인덱스**(phase-9 loader:313). `filter: release==Rel-15` 오늘도 동작.
  - **RAN5 CR `ran5_cr_chunks`**: `release` 보유+인덱스. (RAN1~4 CR은 미보유)

### 1.4 기존 release 처리 자산 (재사용/폐기 인벤토리)
- **재사용 가능**:
  - Phase-5 TR 파서 `extract_release_from_cover`(`zipfile+ET`로 cover-page `(Release 15)` 매칭) — **TS로 이식할 cover 추출 로직**(5 WG 공통 패턴).
  - 파일명 letter→release 매핑(RAN2는 이미 파일명에서 release 도출).
  - `spec_chapter_map.yaml`의 `release_added`(일부 chapter 단위, 예 38.213 §21=Rel-18).
  - TR/RAN5-CR의 `release` payload+인덱스 패턴.
- **데이터 레이어 정착 후 폐기/강등 대상(답변단 임시 보완 로직)**:
  - `audit_answer.py:check_release_scope_leak`(advisory, 하드코딩 마커 FR2-1/FR2-2/960kHz 3개뿐) → 실제 release 필터로 대체.
  - `check_release_provenance`(advisory) + `release_provenance_cache.json`(현재 빈 배열) → introduced-in-release를 **코퍼스에서 도출** 가능해지면 외부 의존 축소.
  - `system_prompt.md` §0.2b("corpus는 latest-only snapshot이니 demarcate하라")·§0.4.7c → 전제가 바뀌므로 재작성. (line 134가 이미 "section 단위로 확장하라"고 명시)

---

## 2. 목표 상태 (release-aware 정의)

1. **Raw**: spec당 release별 최신 버전 보유 (`38.133` → V15.x.y / V16.x.y / V17.x.y / V18.x.y [/ V19.x.y]).
2. **Ontology**: Spec·Section이 release 축을 가짐. 같은 clause가 release별로 독립 표현 가능. introduced-in-release를 코퍼스 diff로 도출 가능.
3. **Vector DB**: 모든 TS chunk payload에 `release`(+ `specVersion`), KEYWORD 인덱스. `filter: release==Rel-N` 가능.
4. **Retrieval**: 질문에서 target release 추출 → release 필터 적용. post-scope 내용은 자동 제외 또는 명시적 분리.
5. **Answer**: "Rel-15 기준" 질문 = Rel-15 코퍼스만 근거. 답변단 advisory가 아니라 데이터로 보장.

> 🔴 **근본 재설계 원칙 (사용자 명시)**: 이건 latest-only 위에 얹는 additive 패치가 **아니다**. "spec당 최신 1버전" 가정 자체가 **폐기·교체 대상**이며, "각 release final 전부 보유"가 코퍼스의 **정본 상태**다. ontology(TTL/SHACL/Neo4j)·VDB(Qdrant payload/스키마)·spec 문서를 release-aware 네이티브 전제로 **새로 작성**한다. 단 "fresh"의 범위 = release 축 핵심부(Phase-3 TS-structure + Phase-7 TS-section VDB)는 fresh 재구축, 그 참조자(entity `definedInSection`/CR `modifiesSection`/TR impact)는 release-키 Section으로 **re-point**, release 축과 무관한 정상 그래프(Meeting/Tdoc/CR/TR)는 **wipe 금지·참조만 갱신**. (사용자가 전면 0-재적재를 명시하면 확대.)

---

## 3. 핵심 설계 결정 (✅ 4건 전부 확정)

> **확정**: D1 = release별 final 1개 / D2 = 핵심 spec 우선(RAN1은 8 spec 전부) / D3 = **(a) release-키 Section/Spec** / D4 = **RAN1 파일럿 → RAN2~5 순차**. 이하 옵션 설명은 근거 보존용.
> ※ RAN1 파일럿 한계 인지: 표준화 리뷰어 원케이스(38.133/38.331)는 RAN2/RAN4 spec — RAN1은 **메커니즘** 검증(38.211~215 PHY release 진화). 원케이스 해소 검증은 RAN2/RAN4 확장 시점.

### D1. Release 수집 깊이
- **(A) release별 최신 final 1개** [권장]: Rel-15/16/17/18 final + 현재 Rel-19. spec당 ~4–5버전. MVP·대부분 질문 커버.
- (B) 전 minor-version 히스토리(모든 V15.x.y …): 특정 CR 반영 전후/meeting 추적까지 가능하나 볼륨 폭증(1 spec당 수십~수백 버전). **YAGNI — 보류 권장**, 추후 특정 spec만 선별 확장.
- → **권장 = (A)**. 사용자 발언("각 rel별로 따로 다운")과 일치.

### D2. Spec 범위 / 우선순위
- 최종 목표 = 93 TS spec × 해당 release 전부. 단 **모든 spec이 모든 release에 존재하지 않음**(NR 38-series는 Rel-15 시작; 후발 spec은 Rel-17+만). 실제 수 < 상한.
- **단계 우선순위**(질문 빈도 기준): 38.331/38.133/38.214/38.213/38.215/38.211/38.212/38.306/38.304 → 38.321/322/323 → 나머지.
- → **권장**: 핵심 spec 먼저 1개 WG로 파일럿 → 5 WG 확장.

### D3. Ontology 식별 전략 (스키마 — MAJOR)
- **(a) release-키 Section/Spec** [권장]: `Spec` 노드를 release별로(`tdoc:spec/38_133/Rel-15`), Section키에 release 포함(`38.133-Rel-15-9.10`), `Spec --inRelease--> Release` 엣지 추가. 단순·retrieval 친화·충돌 원천 제거. 단 노드 수 ~5배.
- (b) abstract Spec/Section 허브 유지 + `SpecVersion`/`SectionVersion` 하위 레이어 추가: 정규화 우수하나 쿼리·로더 복잡↑.
- → **권장 = (a)**. KG 쿼리/Qdrant FK 단순성이 (b)의 정규화 이점보다 큼. (단 release-blind 집계 CQ는 abstract 뷰가 필요할 수 있어 보조 hub 노드는 검토.)

### D4. 실행 단위 (WG 차원)
- 스키마(Stage 3)는 **5 WG 공통 TTL 1회 변경**. 수집·파싱·임베딩(Stage 1/2/4/5)은 **WG별 반복**.
- → **권장**: RAN1을 파일럿(8 spec, 최소)으로 전 stage 관통 → 패턴 확정 후 RAN2~5 순차(§3.3 일임 원칙).

---

## 4. 단계별 계획 (Stage 0~8)

> 의존: 0→1→2→(3 설계는 1/2와 병행 가능)→4→5→6→7→8. WG 차원: 3=공통, 1·2·4·5=WG 반복.

### Stage 0 — 설계 확정 (코드 없음, 결정 게이트)
- D1~D4 확정. 산출 = 본 문서 §3 확정 + Phase-3/7 spec addendum 초안. **사용자 결정**.

### Stage 1 — Raw data 수집 release-aware화  ✅ RAN1 완료
- 구현 = **신규 독립 스크립트** `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py` (기존 `update_ts.py` latest 모드 미변경 = phase-11 의존 보호; import 없음 확인). selection = version-code 3-char base-36 `{major}{minor}{patch}` → major-letter별 그룹 → (minor,patch) 최대 = release final. major≥`--min-release`(기본 15)만. **삭제 없음·resumable**(존재 시 skip).
- 디렉토리: `data/corpus/tsg/RAN/formal/TS/{WG}/source/{spec}/{release}/{file}` (additive, 기존 flat 보존). 메타 = `metadata/release_download_metadata.csv`(spec,release,version,version_code,filename,status,size,timestamp; (spec,release) 키 병합).
- **RAN1 결과**: 36/36 다운로드 성공(실패 0, 삭제 0), ground-truth 매트릭스 일치. 7 spec×5 release + 38.291(Rel-19 only)=36. §4.2 헤더 audit 통과(신규 1개 PASS).
- **알려진 처리사항**: 38.201은 `.doc` 배포(구 포맷) → Stage 4에서 release별 DOC→DOCX 변환 필요(변환기 `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py` 존재).
- 5 WG 확장 시 규모(상한): 93 spec × ~5 = **~465 spec-version**(release-미존재 spec만큼 감소). `--min-release`로 release floor 조정.

### Stage 2 — Release 추출 (cover-page 정본)
- TR `extract_release_from_cover`(zipfile+ET) **TS 파싱에 이식** → 각 docx cover에서 (version, release) 정본 추출. 파일명 letter와 **교차검증**(불일치 시 cover 우선; memory `lesson_tr_parser_cover_page_root_cause`).
- 품질 heuristic baseline 필수(string 매칭만으론 구버전 포맷 누락 — 같은 교훈).

### Stage 3 — Ontology 스키마 재설계 (MAJOR / BREAKING)
- D3(a) 적용: Spec release-키화, Section키에 release, `tdoc:specRelease`(Spec→Release object property) 또는 `tdoc:inRelease` 추가, `belongsToSpec`을 release-versioned Spec으로.
- SemVer **MAJOR**(v3.0→v4.0): `owl:versionInfo`/`versionIRI`/`priorVersion`. **SHACL `tdoc-ontology-shapes.ttl` 동기화**.
- 기존 단일버전 데이터 **마이그레이션**: 현 적재분(전부 최신 release)을 실제 release로 재라벨(삭제 전 snapshot).
- 정합 update 의무(§4.1): 영향 spec docs + Phase README + CLAUDE.md + implementation_process.md 동시.

### Stage 4 — Phase-3 파서/로더 release-aware화
- 파서: 현재 spec당 docx 1개 하드코딩(`TS_FILES` dict) → **(spec, release) 전체 순회**. Section/Spec에 release emit.
- Neo4j 로더: release-키 MERGE. WG별 반복.

### Stage 5 — Vector DB release-aware화 (fresh 재구축)

> 아래는 처음 세운 계획이다. 실제로는 fresh 재구축이 아니라 선별 가산으로 실행했다(기존 latest 포인트 보존, 내용이 다른 그룹만 새로 임베딩, payload 에 `isLatest` · `specReleases` · `releaseAware` 추가). 실행 결과는 머리말의 상태 줄과 `logs/common/RAN{N}/release-aware-migration/vdb_report.json` 에 있다.
- 새 스키마(release-키 sectionId/chunkId, payload `release`+`specVersion`, KEYWORD 인덱스 — TR/RAN5-CR 패턴)로 **컬렉션 fresh 재구축**. sectionId가 release-키로 바뀌어 기존 vector 그대로 재사용 불가 → 재키잉이 필요하므로 fresh가 더 깨끗(근본 재설계 원칙).
- **RAN1 파일럿**: 소규모(<1만 청크) → fresh 재임베딩 바로 실행. drop 전 snapshot.
- **5 WG 풀스케일**: >1만 청크 → §3.6대로 규모·비용 산정 + 사용자 확인 후. (Rel-19 vector 재사용+백필로 1/5 절약 가능하나, 재설계 청결성과 trade-off — 스케일 시점에 결정.)
- 임베딩 = 로컬 GPU 인코더(§1.2 — 외부 임베딩 API 금지). 어느 인코더인지는 컬렉션별 인코더 선언(`embedding_registry`)이 정한다. Qdrant 디스크 ~5배 → Qdrant named volume(영구) 용량 모니터.

### Stage 6 — Retrieval release-aware화
- 답변 파이프라인: 질문에서 target release 추출 → Qdrant `filter: release==Rel-N`. **필터 시맨틱 결정**(정확일치 vs ≤Rel-N 누적; 권장=정확일치 + 명시 시 누적).
- Neo4j 쿼리 release-scoped MATCH. → **표준화 리뷰어 케이스 실제 해결 지점**.

<a id="stage-7--답변단-땜질-정리--doctrine-갱신"></a>
### Stage 7 — 답변단 임시 보완 로직 정리 + doctrine 갱신
- `check_release_scope_leak` 하드코딩 마커 → 실제 release 필터로 대체/강등.
- introduced-in-release를 **코퍼스 diff로 도출**(release별 존재 여부) → `release_provenance` 외부 의존 축소(메타 일부는 여전히 Change-History 권위 필요).
- `system_prompt.md` §0.2b/§0.4.7c **재작성**(전제 "latest-only snapshot" 폐기). CLAUDE.md/lessons/specs 갱신.

### Stage 8 — 검증 / CQ
- WG별 엄밀 검수(§3.4). **release-aware 신규 CQ**("Rel-15 38.133 §9.10이 Rel-17과 다른가" 등). baseline drift 재측정(§5.2). 100% PASS 게이트.

---

## 4b. 영향 spec 문서 업데이트 매트릭스 (🔴 근본 재설계 = 모든 영향 phase spec 갱신 의무, 사용자 명시)

스키마/코드만이 아니라 **영향받는 모든 phase의 spec 문서·README가 release-aware로 갱신**돼야 한다(§4.1 정합). 단 임의 일괄 수정 금지 — 각 Stage가 해당 레이어를 바꿀 때 **그 Stage에서 함께** 갱신(코드↔TTL↔스펙 동시 evolution). 아래는 RAN1 근거 스캔(영향 hit 수) 기반 범위. RAN2~5는 확장 시 동일 매트릭스 반복.

| Tier | Phase spec (RAN1) | 갱신 시점(Stage) | 내용 |
|---|---|---|---|
| 핵심 재작성 | phase-3 `tdoc_ontology_specs(TS).md` (72) | Stage 3/4 | Spec/Section release-키, "TS 단일버전/멀티버전 Out-of-Scope" 폐기 → release-aware 핵심설계 |
| 핵심 재작성 | phase-7 `tdoc_vectordb_specs(TS).md` (45) + README | Stage 5 | chunk payload `release`+`specVersion`, sectionId FK 포맷 |
| 참조 갱신 | phase-1 `(Tdoc_list).md` (12) | Stage 3/4 | Spec 노드 정체성(Spec는 Phase-1 정의, IRI에 release) |
| 참조 갱신 | phase-9 `(TR)VDB` (49) / phase-5 `(TR)` (44) | Stage 4(참조 re-point 시) | TRImpact→release-키 Section, TR targetRelease 선례 정합 |
| 참조 갱신 | phase-8 `(CR)VDB` (29) / phase-4 `(CR)` (15) | Stage 4(참조 re-point 시) | CR modifiesSection→release-키 Section |
| 참조 갱신 | phase-11 `TS_TR_CR_update.md` (22) / phase-10 (2) | Stage 6/7 | 증분 업데이트 = "각 release final 최신 유지"로 재정의 |
| 경미 | phase-2 (3) / phase-6 (1) | 해당 참조 변경 시 | section 참조 표기 정합 |

+ 공통: `ontology/schema/tdoc-ontology.ttl`(Stage 3), `tdoc-ontology-shapes.ttl`(Stage 4), CLAUDE.md §4.1, `docs/common/process/implementation_process.md`(§4.1 4영역 동시).

🔴 **script-process docs (당초 매트릭스에서 누락 → 추가)**: spec 문서뿐 아니라 **스크립트/프로세스를 기술하는 docs도 정합 대상**(§4.1). 누락 원인 = 매트릭스가 ontology/VDB 스펙에만 집중. 영향:
> - ✅ **Stage 1+2 완료분**: `docs/tsg/build/phase-0/step_3_specs_download.md`(공통 SoT, v4.0 배너+스크립트+실행 갱신) + `docs/tsg/RAN/formal/RAN{1~5}/phase-0/step3_specifications-download.md`(5 WG 배너). 신규 스크립트는 §4.2 docstring `Spec:` 필드로 자기문서화.
> - ⏳ deferred: `docs/tsg/RAN/formal/RAN{1~5}/phase-11/{README,step1_config-state}.md` + `docs/tsg/build/phase-0`(유지보수 관련) = Phase-10/11 재정의(destructive 롤아웃)와 함께. `data_collection_scope.md`(버전깊이 미언급=모순없음, 보완 선택), `new_wg_onboarding_guide.md`(다운로드 단계 참조 시 갱신).

🔴 **유지보수 phase(Phase-10/11) 재정의 (사용자 명시)**: release-aware에서는 신규 수집/증분 유지보수가 **"각 release의 각 spec final을 최신으로 유지"**로 바뀐다(기존 "latest 1개만 갱신"이 아님). 구체:
> - 3GPP가 어떤 spec의 새 minor를 publish → 그 minor가 **속한 release의 final**을 교체(예 새 V19.4.0 → Rel-19 final 갱신; 새 V15.17.0 correction → Rel-15 final 갱신). 해당 release Spec/Section/chunk만 부분 갱신.
> - **새 release letter 등장**(예 Rel-20 'k' 시리즈 최초 freeze) → 새 (specNumber, release) Spec 노드 + Section/chunk **신규 추가**(기존 release 불변).
> - `update_ts.py`(latest)는 `download_ts_releases.py`(release-aware)로 대체. Phase-10/11 코드·spec(`TS_TR_CR_update.md`/`new_meeting_update.md`)·state 스키마를 이 시맨틱으로 재작성. (Stage 6/7, **destructive 롤아웃**에 포함 — 답변 생성 종료 후.)

---

## 5. WG별 작업량 (스케일)

| WG | TS spec 수 | × release(상한 5) | 비고 |
|---|---|---|---|
| RAN1 | 8 | ~40 | 파일럿 후보(최소) |
| RAN2 | 14 | ~70 | 38.331 등 RRC 핵심 |
| RAN3 | 25 | ~125 | |
| RAN4 | 30 | ~150 | 38.133 RRM, 볼륨 최대 |
| RAN5 | 16 | ~80 | CR은 이미 release 보유 |
| **합계** | **93** | **~465 상한** | 실제는 release-미존재 spec만큼 감소 |

- **반복 작업**(WG×stage): 수집(1)·추출(2)·파싱/로더(4)·임베딩(5) = 5 WG 반복.
- **1회 작업**: 스키마(3)·retrieval(6)·doctrine(7)은 공통 코어 1회 + WG 쿼리 미세조정.
- **난이도 분포**(상대): Stage 3(스키마 MAJOR)=가장 높음, Stage 5(임베딩 볼륨/Qdrant 스토리지)=높음, Stage 1/2/4=중간(반복적·기계적), Stage 6/7=중간(설계 민감), Stage 8=중간(전수 검증).
- ※ 시간 단위 추정은 의도적으로 생략(근거 없는 메트릭 금지 §2.2). 규모는 "현 코퍼스의 약 4~5배 + 스키마 MAJOR 1회"로 특징지음.

---

## 6. 가치 / 기대효과

1. **release-pinned 질문 정답성 확보**(핵심): 표준화 리뷰어 케이스(Rel-15 질문에 FR2-1/2·deriveSSB-r17·Rel-16+ CSI-RS 섞임), RAN2_case_002 류 silent error 구조적 제거. 답변단 advisory 3개 마커 → 데이터 보장.
2. **introduced-in-release를 코퍼스에서 도출**: "이 IE/clause는 언제 도입됐나"를 release별 존재 diff로 데이터 근거 답변 → 외부 Change-History 의존(release_provenance band-aid) 축소.
3. **release evolution / diff 질의 신규 능력**: "Rel-15 vs Rel-17에서 §9.10이 어떻게 바뀌었나" 답변 가능 — 현재 불가능한 완전 신규 capability.
4. **판본별 근거 추적**: 규격과 Release의 연결을 KG에 저장해, 선택한 판본의 본문과 판본 사이의 변경 근거를 함께 조회합니다.
5. **답변단 부채 청산**: 하드코딩 마커·doctrine의 임시 보완 내용 제거로 유지보수성↑, "최신 기준으론 안 틀림"의 회색지대 소멸.

---

## 7. 비용 / 리스크 / 함정

- **🔴 Stage 3 마이그레이션 리스크**(5 WG BREAKING): 기존 적재 충돌·데이터 손실 가능. 완화 = SemVer MAJOR 정식 절차 + **삭제 전 Neo4j/Qdrant snapshot** + SHACL 게이트 + RAN1 파일럿 선검증.
- **🔴 구버전 docx 파싱 편차**: 오래된 release docx는 cover/heading 포맷이 다를 수 있음(memory: cover-page 미사용 시 92% 결함 미검출). 완화 = 품질 heuristic baseline + cover 정본 교차검증(Stage 2).
- **🟡 임베딩 볼륨/스토리지**: TS chunk ~5배 → Qdrant 디스크↑, 임베딩 시간↑. 임베딩은 로컬 GPU 에서 만드니(§1.2) 외부 API 승인 게이트 비용이 아니고, 대신 **GPU 점유 시간**이 비용이다. Qdrant named volume(영구) 용량 모니터(§1.2 /tmp 금지).
- **🟡 release 미존재 spec**: 일괄 5배 가정 금지 — FTP 가용성 탐지 필수(없는 release를 "수집 실패"로 오판 X).
- **🟡 scope creep**: 전 minor-version 히스토리(D1-B)는 함정. latest-per-release로 고정(YAGNI).
- **🟡 §3.6 재임베딩 규율**: 기존 chunk는 **재임베딩 금지, payload backfill만**. "전부 재임베딩" 제안 자체가 위반(과거 32시간 낭비 이력).
- **🟢 retrieval 필터 시맨틱**: "Rel-15 기준"을 정확일치로 할지 ≤누적으로 할지 결정 안 하면 또 회색지대. Stage 6에서 명시 고정.

---

## 8. 재사용 / 폐기 인벤토리

| 구분 | 항목 | 처리 |
|---|---|---|
| 재사용 | TR `extract_release_from_cover`(zipfile+ET) | TS 파싱에 이식(Stage 2) |
| 재사용 | 파일명 letter→release 매핑 | 수집 그룹핑 키(Stage 1) |
| 재사용 | TR/RAN5-CR `release` payload+KEYWORD 인덱스 | TS payload에 복제(Stage 5) |
| 재사용 | `spec_chapter_map.yaml` `release_added` | chapter 단위 보조 근거 |
| 폐기/강등 | `check_release_scope_leak` 하드코딩 마커 3개 | 실제 release 필터로 대체(Stage 7) |
| 재작성 | system_prompt §0.2b/§0.4.7c "latest-only" 전제 | 전제 폐기 → 갱신(Stage 7) |
| 축소 | `release_provenance_cache.json` 외부 의존 | 코퍼스 diff 도출로 부분 대체(Stage 7) |

---

## 9. 검증 게이트 (각 Stage 완료 선언 조건)

- Stage 1: spec별 수집된 release 목록 = FTP 가용 release와 1:1(미존재 제외), 삭제 0건.
- Stage 2: cover 추출 release vs 파일명 letter 교차일치율 측정, 불일치 전수 해소.
- Stage 3: SHACL 0 violation, snapshot 존재, `audit_*` 통과, versionIRI/priorVersion 기재.
- Stage 4: (spec,release) 전수 파싱, Section release-키 충돌 0.
- Stage 5: payload `release` 전수 존재 + KEYWORD 인덱스 확인, 기존 chunk 재임베딩 0(backfill만).
- Stage 6: release-pinned 테스트 질의 N건에서 post-scope chunk 미혼입 실증.
- Stage 7: §4.5 self-check + advisory 정리, doctrine 5위치 동기화.
- Stage 8: WG별 전수 검수 + 신규 CQ 100% PASS + baseline drift 처리.

---

## 10. 당초 권장 실행 순서

1. **사용자 결정**: §3의 D1~D4 확정(특히 D3 스키마 (a)/(b), D1 깊이).
2. RAN1 핵심 spec(예 38.214/38.331) **1~2개로 Stage 1→6 수직 관통 파일럿** → 패턴·함정 확정.
3. 파일럿 검증 후 RAN1 전체 → RAN2~5 순차(§3.3).
4. 5 WG 데이터 완료 후 Stage 7(doctrine 청산) + Stage 8(검증).

> **재개 시 첫 행동**: §3 결정 D1~D4는 확정 완료(§3 헤더) · Stage 1~5는 5 WG 실행분 존재(상단 상태줄) → 재개점은 **Stage 6(retrieval release 필터) 잔여분 + Stage 7(doctrine 청산)**. 착수 전 §4 각 Stage 표기와 실제 산출물을 대조해 실행 범위를 먼저 확정할 것.
