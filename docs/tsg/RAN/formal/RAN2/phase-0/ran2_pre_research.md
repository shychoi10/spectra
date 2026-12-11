# RAN2 사전 조사 결과

> RAN2 온톨로지 착수 당시의 실데이터 스캔·웹 조사 기록.
> 아래 표와 설계 후보는 당시 입력 기준이며, 현행 실행은 각 Phase 가이드를 따른다.

---

## 1. Final Report (Phase-2)

### 1-1. Resolution 유형

RAN2 보고서 4건 샘플 스캔 결과 — 3가지 유형 존재:

| 유형 | 문서당 건수 | 비고 |
|------|-----------|------|
| Agreement | 4~57건 | 가장 많음 |
| Conclusion | 0~45건 | 편차 큼 (RAN2-128은 0건) |
| Working Assumption | 0~6건 | 매우 드묾 |

- "Agreement" **paragraph style** 발견 (RAN2-128에서 1,110개)
- 미확인 패턴: "Decision:", "comeback", "changed to an agreement" (WA→AGR 전환)

### 1-2. Moderator / FL Summary 부재

- 58건 전수 스캔: Moderator **1건**, FL Summary **0건**, Session Notes **0건**
- 대신 **"Rapporteur"** 패턴이 문서당 26~117건으로 대량 존재
- 웹 서치 확인: RAN2는 **Plenary 중심 운영** (RAN2#131bis 기준 "no parallel RAN2 sessions are planned")
- RAN2는 **email discussion**도 매우 활발 (Post-email discussion 문서 정식 발행)
- **결론**: CQ4(역할 분석) 제외 거의 확정. Rapporteur 데이터 대체 활용 여부가 관건.

### 1-3. Embedded Content

4건 샘플 스캔:

| 파일 | 총 문단 | 테이블 | 그림 참조 | 수식 |
|------|--------|--------|----------|------|
| RAN2-128 | 10,046 | 33 | 5 | 0 |
| RAN2-95 | 6,972 | 25 | 3 | 0 |
| RAN2-103 | 8,411 | 14 | 0 | 0 |
| RAN2-110-e | 13,104 | 14 | 2 | 0 |

- 초기 4건 스캔에서는 수식·차트 0건, 그림 참조 0~5건, 테이블 14~33개를 기록했다.
- 당시에는 OMML·Figure/Chart 처리를 생략하는 방안을 검토했으나, 후속 전수 조사에 따라 아래 현행 규칙을 채택했다.

> 주의: 위 결론은 표의 보고서 4개에서 관측한 값에 따른 초기 판단이다. Final Report 61개 전수로 다시 세면 OMML `m:oMath` 28개(6개 보고서)와 ProgID 가 빈 수식 OLE 4개(RAN2#95)가 있고, 결정 본문에 든 것이 2건, 그림이 14건이다. 그래서 지금 구현은 OMML→LaTeX와 Figure를 RAN1과 같은 규칙으로 둔다. 현재 규칙은 [Phase-2 파싱 안내](../phase-2/step1_parsing.md)를 따른다.

### 1-4. bis 미팅

- bis 접미사: `bis`. 대소문자 혼재 (`BIS`, `Bis`, `bis`)
- bis 보고서도 동일한 Resolution 패턴 (Agreement/Conclusion/WA)
- 전자회의 접미사 혼재: `-e`, `_e`, `bis-e`
- **결론**: 파서에서 대소문자 정규화 + 접미사 패턴 통일 필요.

### 1-5. Heading 스타일

RAN2 Final Report의 Heading 스타일:
- 표준: `Heading 1` ~ `Heading 6`, `Heading 9`
- 추가: `MiniHeading`, `SubHeading`, `Agreement`, `AgreementsBox`
- 본문: `Doc-text2` (3,700~4,500건/문서), `Doc-title` (1,900~2,400건/문서)

---

## 2. TDoc List (Phase-1)

### 2-1. 기본 구조

| 항목 | RAN2 |
|------|------|
| 총 TDoc | ~118,996 |
| 미팅 수 | 58 |
| 클래스/속성/CQ | 11 / 15 OP + 35 DP / 25 CQ |

### 2-2. 주요 분포

| 항목 | RAN2 |
|------|------|
| CR 비중 | 24.1% |
| Agreement 목적 | 26.2% |
| not treated | 15.9% |
| CR revision | 36.5% |

### 2-3. Enum 특성

| Enum | RAN2 관측값 |
|------|-----------|
| type | CR pack, TS or TR cover 포함 |
| status | reissued, rejected 포함 |
| crCategory | 1, 2, 3 (레거시 숫자 코드, 매핑 미확인) |
| releaseName | Rel-5 포함 |

### 2-4. 컬럼 구조

- 초기 3건(.xlsm): 32컬럼 (`TDoc #`, `CR #` 등 비표준 컬럼명)
- 중기 37건: 표준 31컬럼
- 최신 18건: 36컬럼 (+UICC, ME, RAN, CN, Clauses Affected)
- Release 오염: #93-BIS(12%), #95-BIS(9%), #96(100%) — `Rel-`로 시작하지 않는 값 필터링 필요

---

## 3. TS / TR / CR

### 3-1. TS (14개)

| Spec | 크기 | 비고 |
|------|------|------|
| 38.331 | 4.4 MB | RRC — 최대 Spec (수천 페이지, ASN.1 포함) |
| 38.300 | 8.0 MB | Overall Description Stage-2 |
| 38.321 | 4.0 MB | MAC |
| 38.305 | 4.0 MB | UE Positioning Stage-2 |
| 38.306 | 1.1 MB | UE Radio Access Capabilities |
| 38.323 | 990 KB | PDCP |
| 38.322 | 782 KB | RLC |
| 38.340 | 490 KB | BAP |
| 38.351 | 445 KB | Sidelink Relay Adaptation Protocol (SRAP) |
| 38.355 | 454 KB | Sidelink Positioning Protocol (SLPP) |
| 38.391 | 419 KB | Ambient IoT MAC |
| 37.324 | 410 KB | SDAP |
| 38.314 | 287 KB | Layer 2 Measurements |
| 38.304 | 311 KB | UE procedures in Idle mode |

- 총 14개
- **Heading 스타일**: `ZA`, `ZB`, `ZT`, `ZU` 등 커스텀 코드

### 3-2. TR (8개)

| TR | 크기 | 주제 |
|----|------|------|
| 38.874 | 8.7 MB | Integrated Access and Backhaul (IAB) |
| 38.804 | 2.9 MB | NR radio interface protocol aspects |
| 38.744 | 1.3 MB + 11 MB Excel | AI/ML for mobility in NR |
| 38.832 | 1.2 MB | RAN slicing enhancement |
| 38.822 | 1.1 MB | UE feature list |
| 38.836 | 952 KB | NR sidelink relay |
| 38.835 | 704 KB | XR enhancements for NR |
| 38.825 | 651 KB | NR Industrial IoT |

- 총 8개 (별도 Annex 없음)
- TR 38.744에 Excel 부속 파일 존재

### 3-3. CR (9,065건)

| Release | RAN2 |
|---------|------|
| Rel-15 | 2,012 |
| Rel-16 | 2,473 |
| Rel-17 | 2,209 |
| Rel-18 | 1,865 |
| Rel-19 | 506 |

CR 비중이 높은 추정 원인:
1. 38.331(RRC)이 3GPP 최대 Spec → RRC signaling 변경마다 CR 필수
2. Mirror CR(Cat A): 대형 Spec correction은 모든 후속 Release에 Cat A 필요
3. Multi-RAT: 3G(25.331) + LTE(36.331) + NR(38.331) 동시 유지보수
4. 프로토콜 Spec = 직접 구현 대상 → 모호성/오류 발견 빈도 높음

---

## 4. RAN2 WG 개요 (웹 서치 기반)

### 담당 프로토콜

| 계층 | 프로토콜 | 설명 |
|------|----------|------|
| Layer 3 | RRC | UE-gNB 제어 프로토콜 |
| Layer 2 | SDAP | QoS flow-to-DRB 매핑 (5G 신규) |
| Layer 2 | PDCP | 헤더 압축, 암호화, 무결성 보호 |
| Layer 2 | RLC | 세그멘테이션, ARQ 재전송 |
| Layer 2 | MAC | 스케줄링, HARQ, 랜덤 액세스 |

RAN2 = L2/L3 프로토콜 스택 (38.3xx)

### 미팅 운영 특성

| 항목 | RAN2 |
|---|---|
| 세션 운영 | **Plenary 중심** |
| 역할 체계 | **Rapporteur** |
| email discussion | 매우 활발 (정식 문서 발행) |
| Summary 기록 | 별도 conclusions 문서 |

### 참고 소스

- [RAN WG2 - 3GPP](https://www.3gpp.org/3gpp-groups/radio-access-networks-ran/ran-wg2)
- [3GPP R2 Specs](https://www.3gpp.org/DynaReport/TSG-WG--R2.htm)
- [3GPP R2 Work Items](https://www.3gpp.org/DynaReport/TSG-WG--R2--wis.htm)
