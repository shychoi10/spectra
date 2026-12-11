# RAN2 Phase-0: Data Collection & Preparation

## 목표

3GPP RAN2 원본 데이터를 내려받아 파싱할 수 있는 상태로 만든다.

- 회의 자료(Meetings), CR(Change Request), TS(Technical Specification), TR(Technical Report)을 내려받는다.
- ZIP 을 푼다.
- 파싱 전에 쓸모없는 파일을 지우고, 구형 DOC 을 DOCX 로 바꾼다.

## 데이터 출처

- **회의 자료**: 3GPP FTP `tsg_ran/WG2_RL2/TSGR2_{N}/`
- **CR**: 3GPP Portal 의 CR 목록 + FTP 의 TSG 회의 ZIP (Rel-15 ~ Rel-19)
- **TS**: 3GPP FTP, 14개 (38.3xx + 37.324)
- **TR**: 3GPP FTP, 8개

---

## 단계별 작업과 당시 결과

아래 결과는 각 단계를 처음 실행했을 때의 수다. 그 뒤 기존 개발 환경에서 Phase-10으로 새 회의를 추가해 파일 수가 늘었다. Step-3은 Release별 final 판을 선택해 받은 수다. 후속 집계는 아래 「기존 개발 환경의 디스크 집계」에 보존한다.

| 단계 | 하는 일 | 당시 결과 |
|------|------|------|
| **[Step-1](./step1_meetings-download.md)** | 회의 자료 다운로드 | 60개 회의, 파일 116,774개 |
| **[Step-2](./step2_change-requests-download.md)** | CR 목록 수집과 TSG ZIP 다운로드 | CR 4,469건, TSG ZIP 621개 |
| **[Step-3](./step3_specifications-download.md)** | TS 다운로드 | TS 14개, Release 별 판 59개 |
| **[Step-4](./step4_extraction.md)** | ZIP 압축 해제 | 회의 자료 119,413개 + CR 8,407개 |
| **[Step-5](./step5_data-cleanup.md)** | 불필요한 파일 정리 | 51개 항목 |
| **[Step-6](./step6_data-transformation.md)** | DOC → DOCX 변환 | 회의 자료 118,416개(.doc 43,508 + .docx 74,908), CR 8,407개(.doc 1,557 + .docx 6,850) |
| **[Step-7](./step7_tr-download.md)** | TR 다운로드 | TR 8개 |

CR 수는 두 가지가 있다. Step-2 의 4,469건은 내려받은 CR 목록 CSV 의 행 수이고(Rel-15 1,052 · Rel-16 1,099 · Rel-17 1,084 · Rel-18 964 · Rel-19 270), 같은 때 CR DB 에는 4,477건이 있어 8건 차이가 난다. 착수 전 조사가 적은 9,065건(Rel-15 2,012 · Rel-16 2,473 · Rel-17 2,209 · Rel-18 1,865 · Rel-19 506)은 Portal 의 Release 별 집계로, 센 대상이 다르다.

**착수 전 조사**: [ran2_pre_research.md](./ran2_pre_research.md) — Phase-0 를 시작할 때 실제 데이터를 훑어 본 기록이다. Phase-1 설계가 이 기록을 근거로 인용하므로, 지금 다시 센 수로 덮어쓰지 않는다.

---

## 기존 개발 환경의 디스크 집계

아래 수치는 기존 개발 PC의 관측값이다. 각 PC의 파일 수는 선택한 수집 범위와 실행 결과에 따라 확인한다. 경로는 `data/corpus/tsg/RAN/formal/` 아래다. `source`는 내려받은 원본, `derived`는 압축 해제·변환 결과다.

| 대상 | source | derived |
|------|------|------|
| 회의 자료 `meetings/RAN2/` | 회의 폴더 63개(TSGR2_93 ~ TSGR2_134, bis·전자회의 포함) + `meeting_list.txt`, 파일 120,853개, 15G | 회의 폴더 61개, 파일 167,460개, 26G |
| CR `change-requests/RAN2/` | 파일 20,323개, 4.1G | 파일 10,628개, 1.6G |
| TS `TS/RAN2/` | 스펙 폴더 31개(대상 14개 + 참고용 34.109 · 36.3xx 13개 · 37.320 · 37.340 · 37.355) + `metadata/` | 대상 14개 |
| TR `TR/RAN2/` | TR 폴더 25개 + `metadata/`, 파일 79개 | 대상 8개 |

derived 회의 자료의 파일 형식은 DOCX 122,583개(73.2%), DOC 43,745개(26.1%), XLSX 564개, PPTX 145개, XLS 131개, ZIP 121개, PDF 39개다.

---

## RAN2 개요

| 항목 | 내용 |
|------|------|
| **다루는 영역** | L2/L3 프로토콜, RRC (Radio Resource Control) |
| **TS 시리즈** | 38.3xx (+ 37.324) |
| **TDoc 번호** | `R2-` 뒤에 7자리 (`R2-NNNNNNN`) |
| **FTP 경로** | `tsg_ran/WG2_RL2/TSGR2_{N}/` |

## RAN2 데이터의 특징

1. **회의 보고서 파일 이름**: TDoc 번호 그대로다 (`R2-NNNNNNN.zip`).
2. **bis 회의 표기**: 폴더 이름은 `TSGR2_93bis` 처럼 소문자지만, 문서 안에서는 `BIS` · `Bis` · `bis` 가 섞여 있다.
3. **전자회의 표기**: `-e` · `_e` · `bis-e` 가 섞여 있다 (예: `TSGR2_109_e`, `TSGR2_110-e`, `TSGR2_109bis-e`).
4. **TS 시리즈**: 38.3xx + 37.324.

## 다음 Phase 를 만들 때 주의할 점

아래 내용은 착수 전 조사의 기록이다.

### TDoc List (Phase-1)

- **열 이름이 다른 파일**: 초기 3건(.xlsm)은 `TDoc #`, `CR #`, `Spec #`, `CR revision #`, `Agenda item #` 처럼 표준과 다른 열 이름을 쓴다. 표준 31개 열에 맞춰 대응시켜야 한다.
- **열 개수 변화**: 초기 3건은 32개 열, 중기 37건은 31개 열, 최신 18건은 36개 열(UICC · ME · RAN · CN · Clauses Affected 추가)이다.
- **Release 열에 잘못 입력된 값**: #93-BIS(12%), #95-BIS(9%), #96(100%)에서는 Release 열에 TDoc 번호가 들어가 있다. `Rel-` 로 시작하지 않는 값은 걸러내야 한다.

### 회의 보고서 (Phase-2)

- **Moderator / FL Summary 가 거의 없다**: 58건을 모두 훑어 보니 Moderator 1건, FL Summary 0건이었다. 대신 "Rapporteur" 표기가 보고서마다 26~117건 나온다.
- **차트가 없고 수식은 적다**: 차트 0건. 수식은 OMML `m:oMath` 28개 · `m:oMathPara` 7개(6개 보고서)와 ProgID 가 빈 수식 OLE 4개(RAN2#95)이고, 결정 본문에 든 것은 2건이다. OMML 은 RAN1 과 같은 규칙으로 LaTeX 로 바꾼다.
- **제목·본문 스타일**: 표준 `Heading 1` ~ `Heading 6`, `Heading 9` 에 더해 `MiniHeading`, `SubHeading`, `Agreement`, `AgreementsBox` 를 쓰고, 본문은 `Doc-text2` · `Doc-title` 을 쓴다.

### TS / TR / CR

- **TS 제목 스타일**: `ZA`, `ZB`, `ZT`, `ZU` 같은 3GPP 전용 스타일 코드를 쓴다.
- **CR 비중 24.1%**: TDoc List 항목 가운데 CR 이 차지하는 비율이다. 38.331(RRC) 처럼 CR 이 많이 들어오는 스펙이 있어서다.
- **CR 9,065건**: Portal 의 Release 별 집계다(위 「단계별 작업과 당시 결과」의 설명 참고).

---

## 다른 Phase

- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-6: VectorDB Construction](../phase-6/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)

각 Phase 의 진행 상태는 그 Phase 의 README 에 있다.
