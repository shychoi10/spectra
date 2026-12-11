# RAN3 사전 조사 결과

> 개발 당시 확보한 RAN3 입력을 조사한 기록입니다. 표의 건수와 ‘확인 필요’,
> ‘예상’ 표시는 당시 조사 범위와 판단을 나타냅니다. 현재 PC의 수집 범위와
> 구현 상태는 [Phase-0 안내](README.md)와 각 Phase의 README에서 확인합니다.

---

## 1. TDoc List (Phase-1)

### 1-1. 기본 구조

| 항목 | RAN3 |
|------|------|
| 총 TDoc | 56,939 |
| 미팅 수 | 58 (51 Final Report) |
| TDoc prefix | R3- |
| FTP prefix | TSGR3_ |

### 1-2. 컬럼 구조

| 컬럼 수 | 파일 수 | 비고 |
|---------|---------|------|
| 31컬럼 | 33개 | 표준 (주류) |
| 36컬럼 | 22개 | 최신 (+UICC, ME, RAN, CN, Clauses Affected) |
| 32컬럼 | 1개 | 중간 시기 |
| 12컬럼 | 1개 | 비표준 |
| 8컬럼 | 1개 | 비표준 (RAN3#107Bis-e, 122행) |

- **31→36 전환**: 최신 미팅에서 5개 컬럼 추가
- **비표준 2개**: 8컬럼(#107Bis-e), 12컬럼 — 파서에서 <10컬럼 스킵 필요

### 1-3. 파일명 패턴

| 패턴 | 수 |
|------|-----|
| `TDoc_List_Meeting_RAN3#N.xlsx` | 50 |
| `RAN3#N_TDoc_List_...xlsx` | 5 |
| `R3-NNNNNN_attachment_...xlsx` | 2 |
| `3GPPRAN3#N_...xlsx` | 1 |

- **비표준 파일명**: 8개 (미팅번호 추출 시 정규식 분기 필요)

### 1-4. Type 분포

| Type | 수 | 비율 |
|------|-----|------|
| discussion | 17,291 | 30.4% |
| **CR** | **16,223** | **28.5%** |
| other | 10,938 | 19.2% |
| draftCR | 3,117 | 5.5% |
| pCR | 3,064 | 5.4% |
| LS out | 2,856 | 5.0% |
| LS in | 2,056 | 3.6% |
| response | 266 | 0.5% |
| Work Plan | 251 | 0.4% |
| draft TR | 210 | 0.4% |
| report | 195 | 0.3% |
| draft TS | 173 | 0.3% |
| agenda | 60 | 0.1% |
| WID new | 1 | 0.0% |

- **CR 비중 28.5%**: 주요 산출물
- **discussion 30.4%**: RAN3은 논의 중심 WG
- **pCR(5.4%)**: pseudo-CR 사용

### 1-5. For 분포

| For | 수 | 비율 |
|-----|-----|------|
| Agreement | 20,651 | 36.3% |
| Discussion | 6,825 | 12.0% |
| Approval | 5,806 | 10.2% |
| Endorsement | 4,160 | 7.3% |
| Decision | 2,800 | 4.9% |
| discussion | 627 | 1.1% |
| - | 600 | 1.1% |
| Information | 170 | 0.3% |

- **Agreement 목적 36.3%**: 최다 비중
- **Endorsement(7.3%)**: RAN3에서 유의미한 분포
- **Decision(4.9%)**: 별도 Resolution 유형인지 확인 필요

### 1-6. Release 분포

| Release | 수 | 비율 |
|---------|-----|------|
| Rel-17 | 9,267 | 16.3% |
| Rel-18 | 9,240 | 16.2% |
| Rel-15 | 8,582 | 15.1% |
| Rel-16 | 8,099 | 14.2% |
| Rel-19 | 7,820 | 13.7% |
| Rel-14 | 2,646 | 4.6% |
| Rel-20 | 837 | 1.5% |
| Rel-13 | 811 | 1.4% |

- Rel-12~20 범위
- **Rel-20**: 837건 존재 (최신)
- **Rel-13 이하**: 레거시 소수

### 1-7. Status 분포

Status 컬럼이 비어있는 파일이 대부분. 별도 조사 필요.

### 1-8. Enum 특이사항

| Enum | RAN3 특이값 | 비고 |
|------|-------------|------|
| Type | response, Work Plan | 비중 상 유의 |
| For | Endorsement, Decision | RAN3에서 유의미 |
| crCategory | 미확인 | 전수 스캔 필요 |

---

## 2. Final Report (Phase-2)

### 2-1. Resolution 유형 (전수 카운트)

| 유형 | 전수 | 비율 |
|------|------|------|
| **Agreement** | **17,555** | **94.1%** |
| **Conclusion** | **874** | **4.7%** |
| **Working Assumption** | **234** | **1.3%** |
| **합계** | **18,663** | |

- **RAN3: Agreement 압도적** (94.1%). Conclusion/WA는 소수.

### 2-2. 역할 패턴

| 패턴 | 전수 | 비고 |
|------|------|------|
| **Moderator** | **1,703** | 주요 역할 |
| **Rapporteur** | **810** | 보조 역할 |
| **FL Summary** | **0** | RAN3에 존재하지 않음 |

- **RAN3은 Moderator 중심**
- **시대별 변화**: 초기(#98~#101) Moderator=0, 중기 이후 Moderator 등장
- **FL Summary 없음**: Summary/SessionNotes 클래스는 Moderator 기반으로 재설계 필요

### 2-3. Heading 스타일

| 스타일 | 특성 |
|--------|------|
| Normal | 압도적 다수 (90%+) |
| Heading 2~5 | 표준 Heading 사용 |
| toc 2~5 | TOC 스타일 병존 |
| Normal5 | 커스텀 (일부 보고서) |
| **Proposal** | **RAN3 고유 커스텀** |
| FP, TH, TT | 커스텀 소수 |

- **⚠️ RAN3#121-bis**: Heading 스타일 0개 (Normal만 5,305개). 텍스트 패턴 기반 파싱 필요.

### 2-4. Embedded Content

| 항목 | 범위 | 비고 |
|------|------|------|
| 테이블 | 0~5개/문서 | 소량 |
| 수식 | 0건 예상 | L3 Architecture WG |
| 차트 | 미확인 | 거의 없을 것으로 예상 |

---

## 3. TS / TR / CR

### 3-1. TS (24개)

| Spec | 시리즈 | 비고 |
|------|--------|------|
| 38.401~38.475 | 38.4xx | RAN3 소관 (Architecture, Interfaces) |

전체 목록: 38.401, 38.410, 38.411, 38.412, 38.413, 38.414, 38.415, 38.420, 38.421, 38.422, 38.423, 38.424, 38.425, 38.455, 38.460, 38.461, 38.462, 38.463, 38.470, 38.471, 38.472, 38.473, 38.474, 38.475

- **RAN3: 24개 (38.4xx)**
- **Interface별 개별 TS** 구성

### 3-2. TR (12개)

38.743, 38.745, 38.760-3, 38.799, 38.801, 38.806, 38.816, 38.821, 38.823, 38.856, 38.879, 38.890

- **RAN3: 12개**
- **38.760-3**: 서브파트 표기 (파일명 파싱 주의)

### 3-3. CR (3,271개)

| Release | 경로 |
|---------|------|
| Rel-15~Rel-19 | `ontology/input/tsg/RAN/formal/CR/RAN3/Rel-{N}/` |

- **CR 3,271개**

---

## 4. RAN3 고유 특성 요약

### 핵심 특성

| 항목 | RAN3 |
|------|------|
| **도메인** | Architecture, Interfaces |
| **TDoc prefix** | R3- (6자리) |
| **CR 비중** | 28.5% |
| **Resolution 수** | ~18,663 |
| **Moderator** | 1,703 |
| **FL Summary** | 0건 |
| **TS 수** | 24 |
| **TR 수** | 12 |
| **수식** | 0건 예상 |
| **bis 접미사** | bis (4변종) |

### Phase별 주의사항

**Phase-1 (TDoc List)**:
- 비표준 컬럼(8/12컬럼) 2개 파일 처리 필요
- bis 접미사 4변종 정규화: `bis`, `bis_e`, `bis-e`, `-bis`
- TDoc prefix R3- (6자리)
- Endorsement/Decision For 값 Enum 추가

**Phase-2 (Final Report)**:
- Moderator 기반 역할 모델
- Heading 없는 보고서(#121-bis) 별도 처리
- Working Assumption 234건 — 적지만 존재
- Proposal 커스텀 스타일 의미 분석 필요

**Phase-3 (TS)**:
- 24개 TS — Heading 스타일 확인 필요
- Interface별 개별 TS (38.41x NG, 38.42x Xn, 38.46x E1, 38.47x F1)

**Phase-4 (CR)**:
- CR 3,271개
- Cover Sheet 구조 확인 필요

**Phase-5 (TR)**:
- 12개 TR
- 38.760-3 서브파트 표기 파싱 주의
