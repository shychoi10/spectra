# 운영 상태와 설계 기준의 구분

아래 설계 본문과 Appendix A 기준값은 보존한다. 현재 실측은 [운영 개요](../README.md), 실제 판정 범위는 [Step-3](../step3_validation.md)에 있다. 현재 파일은 TR 8개·청크 696개, Qdrant는 최신층 692점·release 층 8점이다. 현재 release 계획 28개와 저장된 적재 리포트 8개도 구분한다. 이 값으로 기준선을 갱신하지 않았다.

설계의 Precision@5·전수 메타데이터·KG 정확성 기준을 prefix recall·일부 필터 CQ PASS로 대체하지 않는다. 설계의 H7·Introduction 수·상한 적용 위치·과거 한국어 질의 설명은 현재 운영 코드와 구분해 읽는다.

---

# phase-9: TR Section VectorDB 구축

## Step-0 배경

### 0.1 문제 정의

RAN2 Phase-5에서 8개 Technical Report(TR)의 메타데이터(제목, 상태, 릴리스, 영향 관계)를 Neo4j KG에 적재했으나, **TR 본문 텍스트는 검색 불가능**한 상태이다. TR의 Section 본문을 시맨틱 검색할 수 있는 Vector DB가 필요하다.

### 0.2 해결하는 문제

| 문제 | 해결 |
|------|------|
| TR 본문 키워드/시맨틱 검색 불가 | Section 단위 벡터 임베딩 + Qdrant 저장 |
| Phase-5 KG와 TR 본문 연동 불가 | `trNumber`를 KG 연결 키로 사용 |
| release/status 필터 검색 불가 | 메타데이터 페이로드 인덱싱 |

### 0.3 전체 아키텍처

```
TR DOCX (Phase-5 §2.1 목록 참조) → Section 파싱 → 청킹 → 임베딩 → Qdrant (ran2_tr_sections)
                                                                      ↕ trNumber
                                                                   Neo4j (Phase-5 KG)
```

### 0.4 전제 조건

| 전제 | 상태 |
|------|------|
| Phase-5 완료 (TR KG 적재) | ✅ [P5-V01] TechnicalReport + [P5-V02] TRImpact |
| TR DOCX 준비 | ✅ Phase-5 §2.1 목록 참조 (TR DOCX 입력 디렉토리) |
| Qdrant 인스턴스 | ✅ Qdrant |
| 임베딩 모델 | ✅ 로컬 GPU 인코더 ([P9-V09]) |

### 0.5 의존성

| 의존 Phase | 제공 데이터 | 용도 |
|------------|-----------|------|
| Phase-5 | TechnicalReport 노드 (trNumber, trStatus, release) | 메타데이터 필터 |
| Phase-5 | TRImpact 관계 (TR→TS 영향) | KG 연동 시나리오 |
| Phase-7 | WG TS Section VDB 컬렉션 | Cross-DB 검색 시나리오 |

### 0.6 Phase-6·Phase-7·Phase-8과의 관계

| 항목 | Phase-6 (TDoc) | Phase-7 (TS Section) | Phase-8 (CR) | **Phase-9 (TR Section)** |
|------|----------------|---------------------|--------------|--------------------------|
| 대상 | TDoc 원문 | TS Section | CR 변경 본문 | **TR Section** |
| 컬렉션 | WG TDoc VDB | WG TS Section VDB | WG CR Chunk VDB | **WG TR Section VDB** |
| KG 연동 | tdocNumber | sectionId (Phase-3) | tdocNumber (Phase-4) | **trNumber (Phase-5)** |
| 청킹 | 섹션 기반 | Section + Giant 분할 | 4-Strategy | **Section + Giant 분할** |

### 0.7 RAN2 Phase-9 데이터 특성

| 항목 | RAN2 |
|------|------|
| TR 수 | Phase-5 적재 TR 전체 (§2.1 목록) |
| Split Annex | **없음** |
| Void 섹션 | **[P9-V02]** |
| 본문 Heading 수 | [P9-V01] |
| H7 사용 | **없음** |
| 컬렉션 | **WG TR Section VDB** |

**핵심 특성**: Split Annex 없음, Void 0건, H7 미사용. Section heading 기반 파싱, Giant Section 분할, Void/Container 제외 로직을 적용.

### 1. 용어 정의

| 용어 | 정의 |
|------|------|
| Section | Heading으로 시작하는 문서 단위. Heading level 1~6(본문) + 8~9(Annex) |
| Chunk | Qdrant에 저장되는 최소 검색 단위. 기본: 1 Section = 1 Chunk |
| Giant Section | 10K 토큰 초과 섹션. 하위 Heading 또는 문단 경계로 분할 |
| Container Section | 본문/테이블 텍스트 0자인 구조적 섹션 (자식에 본문 위임) |
| Void Section | heading에 "void"/"Void" 포함된 삭제 섹션 |
| trSectionId | `{trNumber}-{sectionNumber}` 형식의 섹션 고유 ID |

### 2. 개요

8개 RAN2 TR의 Section 본문을 Vector DB(Qdrant)에 저장하여 시맨틱 검색을 제공한다.

- **입력**: 8개 TR DOCX
- **출력**: `WG TR Section VDB` Qdrant 컬렉션
- **검증**: CQ 테스트

### 3. Spec 단계 정의

| Step | 이름 | 내용 |
|------|------|------|
| Step-1 | 목표와 범위 | 검색 시나리오, 포함/제외 범위 |
| Step-2 | 데이터 소스 | TR 목록, 문서 구조, 섹션 분류 |
| Step-3 | 저장 구조 | 청킹 전략, 메타데이터 스키마, Qdrant 설계 |
| Step-4 | 검증 | CQ 테스트 케이스, 성공 기준 |

### 4. 제약사항 (Out of Scope)

- LLM 기반 요약/답변 생성 (Phase-9은 검색만)
- TR 본문 번역 (영문 원문 그대로 저장)
- 이미지 바이너리 임베딩 (텍스트만 대상. 수식은 선형 표기 글로 청크 본문에 든다 — §2.7.1)
- 실시간 TR 업데이트 반영

---

## Step-1 목표와 범위

### 1.1 목표

RAN2 TR Section 본문을 시맨틱 검색 가능하게 하여, Phase-5 KG의 구조적 관계를 본문 수준으로 확장한다.

### 1.2 타겟 사용자별 핵심 니즈

| 사용자 | 니즈 | 시나리오 |
|--------|------|----------|
| 3GPP 엔지니어 | "AI/ML mobility 관련 TR 내용 검색" | 기술 키워드 검색 |
| 표준 분석가 | "38.804의 NR architecture 섹션 찾기" | TR+키워드 조합 |
| 프로젝트 매니저 | "Completed TR 중 relay 관련 내용" | Status 필터 검색 |

### 1.3 검색 시나리오

#### 시나리오 1: 기술 키워드 검색 (Vector 단독)

사용자가 기술 키워드로 TR Section 본문을 시맨틱 검색한다.
- 예: "sidelink relay L2 architecture" → 38.836 관련 섹션
- 예: "IAB multi-hop topology" → 38.874 관련 섹션

#### 시나리오 2: TR + 키워드 조합 (Vector + 메타 필터)

특정 TR 내에서 키워드 검색한다.
- 예: trNumber="38.804" + "RRC configuration" → 38.804 내 RRC 관련 섹션

#### 시나리오 3: Status/Release + 키워드 (Vector + 메타 필터)

release 또는 status로 필터링 후 검색한다.
- 예: release="Rel-19" + "mobility prediction" → 38.744, 38.822의 관련 섹션

#### 시나리오 4: TR→TS 영향 기반 검색 (KG→Vector)

Phase-5 KG의 TRImpact 관계를 활용하여 TR Section을 검색한다.
- 예: 38.331에 영향을 준 TR들의 관련 섹션 → 38.744, 38.804, 38.822, 38.825
- **DEFER**: Phase-5 KG 연동 필요

#### 시나리오 5: TR 간 참조 검색 (KG→Vector)

동일 TS에 영향을 주는 TR들 간 교차 검색.
- 예: 38.300에 영향을 주는 TR들 → 38.804, 38.835, 38.836, 38.874
- **DEFER**: Phase-5 KG 연동 필요

#### 시나리오 6: Cross-DB 검색 (Cross-DB)

TS Section ↔ TR Section 교차 검색.
- 예: "handover procedure" → TS 38.331 섹션 + TR 38.744 섹션 동시 검색
- **DEFER**: Phase-7 WG TS Section VDB 연동 필요

#### 시나리오 7: 시맨틱 검색 (한국어↔영어)

한국어 쿼리로 영문 TR 본문을 검색한다.
- 예: "사이드링크 릴레이" → 38.836 관련 섹션
- 이전 Phase-7 한국어 질의 실행에서 2건 FAIL을 관찰했다. 임베딩 공간·검색 질의가 다른 실행 결과와 구분한다.

### 1.4 시나리오 요약

| 시나리오 | 검색 유형 | Phase-9 단독 | DEFER |
|----------|----------|:------------:|:-----:|
| 1. 기술 키워드 | Vector 단독 | ✅ | |
| 2. TR+키워드 | Vector + 메타 | ✅ | |
| 3. Status/Release | Vector + 메타 | ✅ | |
| 4. TR→TS 영향 | KG→Vector | | DEFER |
| 5. TR 간 참조 | KG→Vector | | DEFER |
| 6. Cross-DB | Cross-DB | | DEFER |
| 7. 시맨틱 | Vector 단독 | ✅ | |

### 1.5 포함/제외 범위

#### 포함 (In Scope)

- 8개 TR DOCX Section 파싱 + 청킹
- Qdrant `WG TR Section VDB` 컬렉션 적재
- Phase-5 메타데이터(release, status) 연동
- CQ 검증

#### 제외 (Out of Scope)

- Split Annex 병합 (RAN2 TR에 Split Annex 없음)
- parsed_tr JSON 생성 (Phase-5에서 미생성; 파서가 DOCX 직접 파싱)
- LLM 답변 생성 / RAG 파이프라인
- 다국어 임베딩 모델 평가

### 1.6 KG 연동 패턴

| 패턴 | 흐름 | 예시 |
|------|------|------|
| A: Vector 단독 | Query → Qdrant → 결과 | 시나리오 1, 2, 3, 7 |
| B: KG→Vector | Query → Neo4j(trNumber 목록) → Qdrant(필터) → 결과 | 시나리오 4, 5 |
| C: Cross-DB | Query → Qdrant(WG TR Section VDB) + Qdrant(WG TS Section VDB) → 병합 | 시나리오 6 |

### 1.7 RAN2 Phase-9 데이터 특성 (영향 요약)

> 데이터 특성 요약은 §0.7 참조. 본 절은 해당 특성이 설계에 미치는 영향만 기술한다.

| 항목 | 영향 |
|------|------|
| TR 수 | 규모 작음, 병렬화 불필요 |
| Split Annex 없음 | Split Annex 병합 로직 불필요 |
| Void 섹션 | Void 제외 로직은 유지하되 대상 적음 |
| H7 미사용 | 최대 depth H6 (본문) / H8-H9 (Annex) |
| Introduction | 일부 TR에만 존재. Introduction 처리 로직 유지 |
| parsed_tr | 미생성. 파서가 DOCX 직접 파싱 |
| 컬렉션명 | WG TR Section VDB (WG 구분) |

---

## Step-2 데이터 소스

### 2.1 대상 문서

8개 RAN2 TR DOCX. Split Annex 없음 (모든 TR이 단일 DOCX).

| TR | 파일명 | Release | Status |
|----|--------|---------|--------|
| 38.744 | 38744-j01.docx | Rel-19 | Living |
| 38.804 | 38804-e00.docx | Rel-14 | Completed |
| 38.822 | 38822-j00.docx | Rel-19 | Completed |
| 38.825 | 38825-g00.docx | Rel-16 | Completed |
| 38.832 | 38832-h00.docx | Rel-17 | Completed |
| 38.835 | 38835-i01.docx | Rel-18 | Completed |
| 38.874 | 38874-g00.docx | Rel-16 | Completed |
| 38.836 | 38836-h00.docx | Rel-17 | Completed |

> 파일 크기·Heading·Table·Token 분포는 Appendix A 참조. Heading 합계는 [P9-V01].

**경로**: TR DOCX 입력 디렉토리 내 `{trNumber}/{trNumber}-{version}.docx`

### 2.2 제외 파일

없음. 8개 TR 전부 대상. (RAN1에서는 38.742 Draft 제외했으나, RAN2에는 Draft TR 없음)

### 2.3 TR 문서 공통 구조

```
Foreword                    ← 제외 (보일러플레이트)
Introduction                ← 포함 (3/8 TR에만 존재)
1  Scope                    ← 포함
2  References               ← 제외 (참조 목록)
3  Definitions/Abbreviations ← 제외 (약어 목록 + 하위 3.x)
4  ...                      ← 포함 (본문 시작)
...
N  Conclusions              ← 포함
Annex A~E                   ← 포함 (H8/H9)
Change history              ← 제외
```

### 2.4 섹션 분류 및 수량

#### 2.4.1 전체 섹션 분류

| 분류 | 수량 | 비고 |
|------|-----:|------|
| 전체 heading | [P9-V01] | 파서 인식 기준 |
| Foreword | TR당 1개 | 보일러플레이트 |
| References (§2) | TR당 1개 | 참조 목록 |
| Definitions (§3+하위) | [P9-V06] | TR당 소수 하위 |
| Change History | TR당 1개 | 버전 이력 |
| Void | [P9-V02] | 스캔 시 대상 적음 |
| Container | [P9-V03] | 본문+테이블 0자 |
| **청크 대상** | **[P9-V04]** | 제외 후 잔여 |

#### 2.4.2 제외 사유별 정의 (판정 순서)

1. **Foreword** — heading 텍스트에 "Foreword" 포함 → 보일러플레이트 제외
2. **References** — section 번호 = "2" & 텍스트에 "Reference" 포함 → 참조 목록 제외
3. **Definitions** — section 번호 = "3" & "Definition" 또는 "Abbreviation" 포함. **하위 섹션(3.1~3.3) 포함** 제외
4. **Change History** — heading 텍스트에 "Change history" 포함 → 버전 이력 제외
5. **Void** — heading 텍스트에 "Void" 또는 "void" 포함 (contains, case-insensitive) → 삭제 섹션 제외
6. **Container** — 본문 텍스트 0자 & 테이블 텍스트 0자 (위 5종 제외 후 판정) → 구조적 섹션 제외

판정은 순차적: 이전 단계에서 제외된 섹션은 이후 단계에서 재판정하지 않는다.

### 2.5 Heading depth 분포

Heading 합계는 [P9-V01]. Level별(H1~H9) 수량·비율 분포는 Appendix A 참조.

**특이사항**:
- H3이 가장 큰 비중 — 38.822는 H3 중심의 테이블 중심 구조
- H7 미사용 — RAN1과 달리 RAN2 TR은 6단계까지만 사용
- Annex 머리 문단(`Annex A (…): …`)은 H8 또는 H9 스타일이고, 부속서 하위 절(`A.1` · `A.2.1`)은 H1/H2 스타일이다. 청크의 level 은 스타일이 아니라 번호 깊이로 정한다

### 2.6 토큰 분포

#### 2.6.1 TR별 토큰 규모

TR별 토큰 규모와 비율 분포는 Appendix A 참조. 38.874(IAB multi-hop relay)와 38.835(XR Enhancements)가 상대적 최대, 38.822(테이블 중심)가 최소.

**참고**: 토큰은 `len(paragraph_text) // 4` 근사치. 테이블 셀 텍스트 미포함.
38.822는 heading 텍스트 토큰이 적지만 테이블 다수로 실제 콘텐츠량은 더 큼.

#### 2.6.2 극초대형 섹션

테이블 셀 텍스트를 포함한 실측 기준으로 10K 토큰 초과 섹션 수: [P9-V05]
(구현 단계에서 측정 후 Appendix A에 기재)

### 2.7 특수 요소 처리

| 요소 | 처리 | 비고 |
|------|------|------|
| 테이블 | 셀 텍스트 추출 → 해당 Section 청크에 포함 | 38.822, 38.835 테이블 다수 (구체 수는 §2.1 참조) |
| 이미지/그림 | 캡션만 포함, 바이너리 제외 | |
| 수식 (OMML · 수식 개체) | 선형 표기 글로 바꿔 제자리에 포함 | §2.7.1 |
| Change History 테이블 | 제외 (§ Change History와 함께) | |

#### 2.7.1 수식 처리

| 처리 | 설명 |
| --- | --- |
| 수식 (OMML) | 선형 표기 글로 바꿔 문단 · 표 칸의 제자리에 넣는다 → 포함. 지운 수식(변경 표시 `w:del` 안)은 넣지 않는다 |
| 수식 개체 (OLE, Equation Editor 3 · MathType) | 개체 안 MTEF 를 풀어 선형 표기 글로 넣는다. 풀리지 않거나 해독 글의 글자가 미리보기 그림의 글자와 다르면 미리보기 그림의 글자를 넣는다 → 포함. 미리보기가 수식이 아닌 그림이면 넣지 않는다 |
| 수식 주변 텍스트 | "where X is...", "The value is given by..." 등 → 포함 |

**수식 포함 결정**

| 항목 | 내용 |
| --- | --- |
| **결정** | 수식(OMML · 수식 개체)을 선형 표기 글로 바꿔 절 본문 · 표 칸 글의 제자리에 넣는다(`docx_text.chunk_text`). 지운 수식은 넣지 않는다. 절 제목은 수식을 빼고 읽는다(`docx_text.final_text`). 표 · 그림 캡션(TH · TF 스타일) 문단은 따로 가르지 않고 본문 문단과 같이 `chunk_text` 로 읽으므로, 캡션 안 수식도 선형 표기로 들어간다 |
| **근거** | 수식에만 나오는 첨자 식별자는 수식을 빼면 청크 어디에도 남지 않는다. 파서가 읽는 8개 TR 문서를 모두 쟀다. 1 개 문서에 수식이 있다. 지우지 않은 수식 6 개(OMML 6 · 수식 개체 0) 가운데 6 개에 아래첨자 · 위첨자가 붙은 식별자가 있고, 그중 6 개는 그 식별자 가운데 하나 이상이 그 문서의 수식 밖 글(본문 · 표 · 각주 · 미주)에 나오지 않는다. 문서별로 센 첨자 식별자 1 개 가운데 1 개(100%)가 수식에만 나온다(38822-j00.docx). 수식을 빼면 이런 식별자를 묻는 질의로 정의 · 계산식이 든 절을 검색할 수 없다 |
| **측정 방식** | 수식 밖 출현은 공백을 뺀 수식 밖 글에 식별자 글이 부분 문자열로 들어 있거나 선형 표기가 그대로 들어 있으면 나온 것으로 넓게 셌다. 그래서 수식에만 나오는 수는 적게 잡힌 쪽이다. 문서 전체를 셌으므로 파서가 청크로 싣지 않는 절(Foreword · References · Change History)의 수식도 들어 있다 |
| **저장** | 수식을 따로 뽑는 파일은 두지 않는다. 수식 글은 청크 본문에만 든다 |

### 2.8 파싱 관련 용어 정의

| 용어 | 정의 |
|------|------|
| 본문 heading | H1~H6 (본문 섹션) |
| Annex heading | H8~H9 (Annex 섹션) |
| 비번호 heading | "Introduction", "Foreword" 등 번호 없는 heading |
| 테이블 셀 텍스트 | 테이블 내 모든 셀의 텍스트를 순회·결합한 결과 |

### 2.9 초기 설계의 TR별 특성 요약

| TR | 주제 | 핵심 특성 | Impact 유형 |
|----|------|----------|-------------|
| 38.744 | AI/ML Mobility | RRM 측정 예측, 이벤트 예측 | ExtendSection |
| 38.804 | NR Stage-2 기반 | NR 아키텍처/RRC/MAC/UE Capability | NewTS |
| 38.822 | UE Feature List | Release별 UE Feature 추적 (테이블 중심) | ExtendSection |
| 38.825 | IIoT PDCP 강화 | PDCP duplication 4-copy, 우선순위 | ExtendSection |
| 38.832 | RAN Slicing | Slicing 강화 (RAN2 영향 없음) | **NoChange** |
| 38.835 | XR Enhancements | 전력 절감, 용량 강화 | ExtendSection |
| 38.836 | Sidelink Relay | L2 UE-to-UE/Network relay | ExtendSection |
| 38.874 | IAB | Multi-hop relay 아키텍처 | ExtendSection |

---

## Step-3 저장 구조

### 3.1 청크 단위

#### 3.1.1 기본 원칙

**1 Section = 1 Chunk**. 섹션 경계를 존중하여 의미 단위를 보존한다.

#### 3.1.2 섹션 크기별 청크 전략

| 조건 | 전략 | 비고 |
|------|------|------|
| 토큰 ≤ 10K | 1 Section = 1 Chunk | 대다수 섹션 |
| 토큰 > 10K (Giant) | 하위 Heading 또는 문단 경계 분할 | [P9-V05]개 해당 |
| Container (본문 0자) | 제외 | 자식 섹션에 본문 위임 |
| Void | 제외 | 삭제 섹션 |

#### 3.1.3 극초대형 섹션 분할 전략

- 임계값: 10,000 토큰 (테이블 셀 텍스트 포함)
- 분할 우선순위: (1) 하위 Heading 기준 → (2) 문단 경계 기준
- 분할 청크 목표: 임베딩 모델 한계 절반 수준 (구체값 — 구현 설정)
- 오버랩: 100 토큰
- 최소 청크: 50 토큰 (미만 시 이전 청크에 병합)

### 3.2 청크 크기 제한

| 항목 | 값 | 비고 |
|------|-----|------|
| Giant 임계값 | 10,000 토큰 | [P9-V05] |
| 분할 목표 | 2,000 토큰/청크 | |
| 오버랩 | 100 토큰 | |
| 최소 청크 | 50 토큰 | |
| HARD_MAX (절대 상한) | 6,500 토큰 | [P9-V08] 단일 paragraph 초과 시 행/문자 단위 강제 split (`01_parse_tr_chunks.py::save_chunks` 직전 `enforce_hard_max`). hook 통합 |
| EMBEDDING_MODEL | [P9-V09] | 이름·한도 모두 인코더 선언이 정본 |

### 3.3 메타데이터 스키마

| 필드 | 타입 | 설명 | 예시 | 인덱스 |
|------|------|------|------|--------|
| chunkId | String | `{trSectionId}-{chunkIndex:03d}` | "38.874-4.1-001" | — |
| trSectionId | String | `{trNumber}-{sectionNumber}` | "38.874-4.1" | Keyword |
| trNumber | String | **KG 연결 키** | "38.874" | Keyword |
| sectionNumber | String | 섹션 번호 또는 "Introduction" | "4.1" | Keyword |
| sectionTitle | String | 섹션 제목 | "Example node architecture" | — |
| level | Integer | Heading 깊이 (1~6, 8~9) | 2 | Integer |
| parentTrSectionId | String | 부모 섹션 ID | "38.874-4" | Keyword |
| release | String | Phase-5 TechnicalReport.release | "Rel-16" | Keyword |
| status | String | Phase-5 TechnicalReport.trStatus | "Completed" | Keyword |
| isAnnex | Boolean | Annex 여부 (H8/H9) | false | Bool |
| sourceFile | String | 원본 파일명 |  "..."  | Keyword |
| chunkIndex | Integer | 청크 순서 (분할 시) | 1 | — |
| totalChunks | Integer | 해당 Section 총 청크 수 | 1 | — |
| text | String | 청크 본문 (임베딩 대상) | "<section text generated locally>" | — |
| tokenCount | Integer | `len(text) // 4` 근사 | 312 | — |

#### 3.3.1 Phase-7 메타데이터와의 비교

| 필드 | Phase-7 (TS) | Phase-9 (TR) | 비고 |
|------|-------------|-------------|------|
| 연결 키 | sectionId → Phase-3 KG | trNumber → Phase-5 KG | 다른 KG 대상 |
| specNumber | TS 번호 | — (trNumber로 대체) | |
| release | — | ✅ (Phase-5 제공) | TR 고유 메타데이터 |
| status | — | ✅ (Phase-5 제공) | TR 고유 메타데이터 |
| isAnnex | — | ✅ | H8/H9 Annex 구분 |
| sourceFile | — | ✅ | RAN1은 Split Annex 추적용, RAN2는 단일 파일이나 필드 유지 |

### 3.4 KG 연결 키

- **연결 키**: `trNumber` (예: "38.874")
- **대응 KG 노드**: `TechnicalReport` (Phase-5)
- **Cypher 예시**:
  ```cypher
  MATCH (tr:TechnicalReport {trNumber: $trNumber})
  RETURN tr.trTitle, tr.trStatus, tr.release
  ```

### 3.5 저장 예시
아래 제목과 본문은 구조를 보여주기 위한 합성 예시입니다. 원문을 파싱한 결과는 각 PC에서 생성합니다.
#### 3.5.1 일반 Section

```json
{
  "chunkId": "38.874-4.1-001",
  "trSectionId": "38.874-4.1",
  "trNumber": "38.874",
  "sectionNumber": "4.1",
  "sectionTitle": "Example node architecture",
  "level": 2,
  "parentTrSectionId": "38.874-4",
  "release": "Rel-16",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "...",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 245
}
```

#### 3.5.2 Annex Section

```json
{
  "chunkId": "38.804-A.1-001",
  "trSectionId": "38.804-A.1",
  "trNumber": "38.804",
  "sectionNumber": "A.1",
  "sectionTitle": "Example deployment scenario",
  "level": 9,
  "parentTrSectionId": "38.804-A",
  "release": "Rel-14",
  "status": "Completed",
  "isAnnex": true,
  "sourceFile": "...",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 180
}
```

#### 3.5.3 Introduction Section (비번호 heading)

```json
{
  "chunkId": "38.804-Introduction-001",
  "trSectionId": "38.804-Introduction",
  "trNumber": "38.804",
  "sectionNumber": "Introduction",
  "sectionTitle": "Introduction",
  "level": 1,
  "parentTrSectionId": null,
  "release": "Rel-14",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "...",
  "chunkIndex": 1,
  "totalChunks": 1,
  "text": "<section text generated by local parsing>",
  "tokenCount": 85
}
```

#### 3.5.4 극초대형 Section (분할)

```json
{
  "chunkId": "38.874-6.2.1-002",
  "trSectionId": "38.874-6.2.1",
  "trNumber": "38.874",
  "sectionNumber": "6.2.1",
  "sectionTitle": "Example topology adaptation",
  "level": 3,
  "parentTrSectionId": "38.874-6.2",
  "release": "Rel-16",
  "status": "Completed",
  "isAnnex": false,
  "sourceFile": "...",
  "chunkIndex": 2,
  "totalChunks": 5,
  "text": "<section text generated by local parsing>",
  "tokenCount": 1980
}
```

### 3.6 청크 수 추정

| 항목 | 추정 |
|------|------|
| 전체 heading | [P9-V01] |
| 제외 (Foreword+References+Definitions+ChangeHistory+Void) | ~40~50 |
| Container | [P9-V03] |
| 청크 대상 | [P9-V04] |
| Giant 분할 추가 | [P9-V05] × ~4 |
| **예상 총 청크** | [P9-V04] + Giant 추가분 |

(정확한 수치는 구현 후 Appendix A에 기재)

### 3.7 Qdrant 컬렉션 설계

| 항목 | 값 |
|------|-----|
| 컬렉션 이름 | `WG TR Section VDB` |
| 벡터 차원 | 1024 ([P9-V09] 인코더 선언) |
| 거리 함수 | Cosine |
| 페이로드 인덱스 (Keyword) | trNumber, sectionNumber, parentTrSectionId, trSectionId, release, status, sourceFile |
| 페이로드 인덱스 (Integer) | level |
| 페이로드 인덱스 (Bool) | isAnnex |

### 3.8 설계 결정 노트

#### 3.8.1 Section = Chunk 고정 결정

- **결정**: 1 Section = 1 Chunk를 기본으로, Giant만 분할
- **근거**: RAN2 Phase-7에서 검증된 패턴. 섹션 경계가 의미 단위를 보존

#### 3.8.2 trSectionId 자체 생성 결정

- **결정**: `{trNumber}-{sectionNumber}` 형식으로 파서가 자체 생성
- **근거**: Phase-5 KG에 Section 단위 노드 없음. TR 단위(trNumber)만 연결

#### 3.8.3 release·status 메타데이터 포함 결정

- **결정**: Phase-5 TechnicalReport의 release, trStatus를 청크 메타데이터에 포함
- **근거**: Qdrant 필터로 release/status별 검색 지원. KG 조회 없이 단독 필터 가능

#### 3.8.4 WG TR Section VDB 컬렉션명 결정

- **결정**: `WG TR Section VDB` (WG prefix)
- **근거**: RAN2 Phase-7의 `WG TS Section VDB` 패턴 준수. 다중 WG 지원

#### 3.8.5 Split Annex 로직 불필요 결정

- **결정**: Split Annex 병합 로직 구현하지 않음
- **근거**: RAN2 TR 8개 모두 단일 DOCX. Annex가 본문 내 H8/H9로 포함

---

## Step-4 검증

### 4.1 검증 목표

1. 파싱 정확성: 제외 규칙 적용 후 청크 수 일치
2. 검색 품질: 시나리오별 Precision@5 기준 충족
3. 메타데이터 정확성: release, status, isAnnex 100% 정확
4. KG 연결 무결성: trNumber가 Phase-5 TechnicalReport 노드와 100% 매칭

### 4.2 성공 기준 정의

| 항목 | 기준 |
|------|------|
| 파싱 청크 수 | [P9-V04] ± 2% |
| Precision@5 (시나리오 1~3) | ≥ 0.6 |
| 메타데이터 정확성 | 100% |
| KG 연결 | 전체 TR trNumber 매칭 (Phase-5 TechnicalReport 집합과 1:1) |
| CQ PASS율 | Active CQ ≥ 90% (실측치 [P9-V07]) |

### 4.3 테스트 케이스

#### 시나리오 1: 기술 키워드 검색

| ID | 쿼리 | 기대 TR | 비고 |
|----|------|---------|------|
| 1-1 | "sidelink relay L2 architecture" | 38.836 | Sidelink Relay |
| 1-2 | "IAB multi-hop topology adaptation" | 38.874 | IAB |
| 1-3 | "AI ML mobility measurement prediction" | 38.744 | AI/ML |
| 1-4 | "PDCP duplication enhancement" | 38.825 | IIoT |
| 1-5 | "XR power saving capacity enhancement" | 38.835 | XR |
| 1-6 | "NR overall architecture" | 38.804 | NR Stage-2 |

#### 시나리오 2: TR + 키워드 조합

| ID | trNumber 필터 | 쿼리 | 기대 섹션 |
|----|-------------|------|----------|
| 2-1 | 38.804 | "RRC connection establishment" | RRC 관련 섹션 |
| 2-2 | 38.874 | "backhaul adaptation" | IAB BH 관련 섹션 |
| 2-3 | 38.744 | "measurement event prediction" | AI/ML 예측 섹션 |
| 2-4 | 38.836 | "UE-to-Network relay" | L2 relay 섹션 |

#### 시나리오 3: Status/Release 필터

| ID | 필터 | 쿼리 | 기대 |
|----|------|------|------|
| 3-1 | release="Rel-19" | "mobility" | 38.744, 38.822 |
| 3-2 | status="Living" | "AI ML" | 38.744 |
| 3-3 | release="Rel-16" | "relay architecture" | 38.874 |

#### 시나리오 7: 시맨틱 검색

| ID | 쿼리 (한국어) | 기대 TR | 비고 |
|----|-------------|---------|------|
| 7-1 | "사이드링크 릴레이" | 38.836 | cross-lingual |
| 7-2 | "멀티홉 중계 토폴로지" | 38.874 | cross-lingual |
| 7-3 | "AI 기반 이동성 관리" | 38.744 | cross-lingual |
| 7-4 | "전력 절감 기술" | 38.835 | cross-lingual |

### 4.4 메타데이터 필터링 테스트

| ID | 필터 | 기대 결과 |
|----|------|----------|
| F-1 | trNumber="38.832" | 38.832 섹션만 반환 |
| F-2 | isAnnex=true | Annex 섹션만 반환 |
| F-3 | level=1 | H1 섹션만 반환 |
| F-4 | release="Rel-14" | 38.804 섹션만 반환 |

### 4.5 엣지 케이스 테스트

| ID | 테스트 | 기대 |
|----|--------|------|
| E-1 | 빈 쿼리 | 에러 또는 빈 결과 |
| E-2 | 존재하지 않는 trNumber 필터 | 빈 결과 |
| E-3 | 매우 긴 쿼리 (500토큰+) | 정상 결과 반환 |
| E-4 | 특수문자 쿼리 | 정상 처리 |
| E-5 | Introduction 섹션 검색 | sectionNumber="Introduction" 결과 |
| E-6 | 38.832 (NoChange TR) 검색 | 정상 반환 (본문은 존재) |

### 4.6 KG 연결 무결성 테스트 (DEFER)

| ID | 테스트 | 기대 |
|----|--------|------|
| K-1 | Qdrant trNumber → Neo4j TechnicalReport | TR 전체 매칭 |
| K-2 | Neo4j TRImpact → Qdrant 관련 섹션 | TR→TS 영향 추적 |
| K-3 | 38.832 NoChange → 관련 TS 없음 확인 | TRImpact 0건 |
| K-4 | trNumber 집합 일치 | Qdrant ∩ Neo4j = TR 전체 |

### 4.7 검증 프로세스

> 설계 CQ 수는 §4.9 테스트 케이스 요약을 따른다.

| 단계 | 범위 | 의존성 |
|------|------|--------|
| Phase 1 | Phase-9 단독 (시나리오 1,2,3,7 + F + E) | 없음 |
| Phase 2 | KG 무결성 (K-1~K-4) | Phase-5 |
| Phase 3 | 시나리오 4, 5 | Phase-5 |
| Phase 4 | 시나리오 6 (Cross-DB) | Phase-7 |
| Phase 5 | LLM 답변 품질 | LLM 인프라 |

### 4.8 LLM 자연어 답변 검증 (DEFER)

| ID | 쿼리 | 기대 답변 핵심 | 비고 |
|----|------|-------------|------|
| LLM-1 | "38.874의 IAB 아키텍처 요약" | multi-hop, topology adaptation | |
| LLM-2 | "RAN2 TR 중 relay 관련 TR은?" | 38.836, 38.874 | |
| LLM-3 | "38.744의 AI/ML 이동성 기술 설명" | measurement prediction, event prediction | |
| LLM-4 | "Rel-19 TR에서 다루는 기술 주제" | AI/ML mobility, UE Feature List | |
| LLM-5 | "38.804와 38.331의 관계" | NR Stage-2 기반 → RRC | KG 연동 |

### 4.9 테스트 케이스 요약

| 카테고리 | CQ 수 | Phase-9 단독 | DEFER |
|----------|------:|:------------:|:-----:|
| 시나리오 1: 기술 키워드 | 6 | 6 | |
| 시나리오 2: TR+키워드 | 4 | 4 | |
| 시나리오 3: Status/Release | 3 | 3 | |
| 시나리오 4: TR→TS 영향 | 2 | | 2 |
| 시나리오 5: TR 간 참조 | 2 | | 2 |
| 시나리오 6: Cross-DB | 3 | | 3 |
| 시나리오 7: 시맨틱 | 4 | 4 | |
| 메타데이터 필터 (F) | 4 | 4 | |
| 엣지 케이스 (E) | 6 | 6 | |
| KG 무결성 (K) | 4 | | 4 |
| LLM 답변 (LLM) | 5 | | 5 |

### 4.10 설계 결정 노트

#### 4.10.1 CQ 구성 근거

- 전체 CQ 구조 (§4.9 요약 테이블 참조) 사용
- TR 특정 쿼리는 RAN2 TR 대상
- Active / DEFER 분리 (구체 수는 §4.9 참조)

#### 4.10.2 시맨틱 검색 FAIL 예상

- 이전 RAN2 Phase-7에서 한국어 CQ 일부 FAIL을 관찰했다.
- Phase-9에서도 시나리오 7의 한국어 CQ FAIL 가능성 있음
- 실제 실패 원인은 해당 입력·검색 결과로 확인하며, 한국어 질의를 완료 기준에서 제외하지 않는다.

---

## Appendix A: 기준 수치

> **실측값 기입 완료**

| ID | 항목 | 기준값 | 비고 |
|----|------|--------|------|
| P9-V01 | 본문 Heading 수 | 697 | 파서 인식 기준 (8 TR) |
| P9-V02 | Void 섹션 수 | 0 | 스캔 시 0건 확인 |
| P9-V03 | Container 섹션 수 | 129 | 본문 0자, 자식 위임 |
| P9-V04 | 최종 청크 수 (= Qdrant 최신판 포인트) | 692 | 청크 파일 692 · Qdrant `isLatest=true` 포인트 692 (컬렉션 전체 700 = 최신판 692 + `releaseAware=true` 8). `parse_summary.json` 의 572 = 청크 대상 섹션 568 (= 697 Heading − 0 Void − 129 Container) + Giant 분할 4 는 6,500 토큰 상한으로 다시 나누기 전 값이다. **이름 주의**: P9-V04는 "청크대상 568"이 아니라 최종 청크를 가리킨다. TR별 청크 수는 README 「주요 수치」. |
| P9-V05 | 극초대형 섹션 수 (10K+) | 4 | 모두 38.822 (Giant 분할 → +4) |
| P9-V06 | Definitions 제외 수 | 0 | Foreword/Ref/Def/ChangeHistory는 heading 레벨에서 건너뜀 (Container 129에 포함) |
| P9-V07 | CQ PASS율 | **92.6% (25/27)** | Active 27개 기준, 로컬 `bge-m3` 공간(`logs/common/reembedding/local-space-migration/cq-revalidation/RAN2_p9.json`). FAIL 1(TR-CQ-2-3) · WARN 1(TR-CQ-E-4). 예전 공간(`openai/text-embedding-3-small`)에서는 27/27 이었다. 한국어 TR-CQ-7-2가 예전 공간에서 FAIL이었던 실행은 26/27이며, 영문 검색어를 사용한 27/27과 구분한다. 당시 로컬 공간의 추가 비교에서는 원래 한국어와 영문 질의가 같은 절을 선택했다고 기록했다. 저장 데이터셋의 TR-CQ-7-2 `question`은 `multi-hop relay topology`, `search_query`는 `multi-hop relay topology IAB backhaul`이므로 이 항목의 저장 결과를 한국어 검색 측정으로 계산하지 않는다. |
| P9-V08 | HARD_MAX (절대 상한) | 6,500 토큰 | `01_parse_tr_chunks.py::save_chunks` 직전 `enforce_hard_max(chunks, hard_max=HARD_MAX_DEFAULT)` 호출. 단일 paragraph가 한도 초과 시 행/문자 단위 강제 split. 정본: `logs/capability/answer/improvements/post_p2b_v2_violations.json` |
| P9-V09 | EMBEDDING_MODEL | `BAAI/bge-m3` | 정착. max 8,192 토큰 |

### TR별 청크 분포

| TR | 섹션 | Container | 청크대상 | Giant | 청크 | Annex | Intro |
|----|-----:|----------:|--------:|------:|-----:|------:|------:|
| 38.744 | 65 | 20 | 45 | 0 | 45 | 0 | 0 |
| 38.804 | 92 | 13 | 79 | 0 | 79 | 16 | 1 |
| 38.822 | 172 | 13 | 159 | 4 | 163 | 1 | 0 |
| 38.825 | 72 | 22 | 50 | 0 | 50 | 0 | 0 |
| 38.832 | 39 | 11 | 28 | 0 | 28 | 0 | 0 |
| 38.835 | 61 | 11 | 50 | 0 | 50 | 33 | 0 |
| 38.836 | 80 | 16 | 64 | 0 | 64 | 0 | 0 |
| 38.874 | 116 | 23 | 93 | 0 | 93 | 5 | 0 |

> 주요 합계는 [P9-V01] (heading), [P9-V03] (container), [P9-V04] (최종 청크), [P9-V05] (Giant 분할)를 참조한다.
