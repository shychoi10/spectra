# RAN3 Phase-0: Data Collection & Preparation

## 목표

3GPP RAN3 원본 데이터를 내려받아 파싱할 수 있는 상태로 만든다.

- 회의 자료(Meetings), CR(Change Request), TS(Technical Specification), TR(Technical Report)을 내려받는다.
- ZIP 을 푼다.
- 파싱 전에 쓸모없는 파일을 지우고, 구형 DOC 을 DOCX 로 바꾼다.

## 데이터 출처

- **회의 자료**: 3GPP FTP `tsg_ran/WG3_Iu/TSGR3_{N}/`
- **CR**: 3GPP Portal 의 CR 목록 + FTP 의 TSG 회의 ZIP (Rel-15 ~ Rel-19)
- **TS**: 3GPP FTP, 24개 (38.4xx)
- **TR**: 3GPP FTP, 12개

---

## 단계별 작업과 당시 결과

아래 결과는 각 단계를 처음 실행했을 때의 수다. 그 뒤 Phase-10 이 새 회의(#131, #131bis, #132)를 들여와 디스크의 수는 바뀌었다. Step-3 은 지금 방식(Release 별 final 판)으로 받은 수다. 지금 수는 아래 「지금 디스크 현황」에 있다.

| 단계 | 하는 일 | 당시 결과 |
|------|------|------|
| **[Step-1](./step1_meetings-download.md)** | 회의 자료 다운로드 | 61개 회의(#91 ~ #130), 파일 56,493개 |
| **[Step-2](./step2_change-requests-download.md)** | CR 목록 수집과 TSG ZIP 다운로드 | CR 2,442건, TSG ZIP 475개 |
| **[Step-3](./step3_specifications-download.md)** | TS 다운로드 | TS 23개, Release 별 판 115개 |
| **[Step-4](./step4_extraction.md)** | ZIP 압축 해제 | 회의 자료 58,655개 + CR 4,519개 |
| **[Step-5](./step5_data-cleanup.md)** | 불필요한 파일 정리 | 4개 항목 |
| **[Step-6](./step6_data-transformation.md)** | DOC → DOCX 변환 | 회의 자료 25,907개 변환 + 32,188개 복사(오류 11, 시간 초과 3), CR 1,552개 변환 + 2,967개 복사 |
| **[Step-7](./step7_tr-download.md)** | TR 다운로드 | TR 12개 |

CR 2,442건은 내려받은 CR 목록 CSV 의 Rel-15 ~ Rel-19 행 수다(Rel-15 511 · Rel-16 639 · Rel-17 585 · Rel-18 508 · Rel-19 199). 지금 디스크의 CSV 에는 Rel-20 93행이 더 있어 모두 2,535행이지만, Rel-20 은 대상 범위 밖이다. 착수 전 조사가 적은 「CR 3,271개」는 CR 건수가 아니라 `ontology/input/tsg/RAN/formal/CR/RAN3/` 아래 `.docx` 파일 수다.

TS 는 Step-3 을 처음 실행할 때 스펙마다 최신판 하나만 받았고, 나중에 Release 별 판본을 따로 받았다(`TS/RAN3/source/metadata/release_download_metadata.csv` 115행, 23개 스펙. 38.475 는 초안만 있어 건너뛰었다).

**착수 전 조사**: [ran3_pre_research.md](./ran3_pre_research.md) — Phase-0 를 시작할 때 실제 데이터를 훑어 본 기록이다. Phase-1 설계가 이 기록을 근거로 인용하므로, 지금 다시 센 수로 덮어쓰지 않는다.

---

## 지금 디스크 현황

경로는 `data/corpus/tsg/RAN/formal/` 아래다. `source` 는 내려받은 원본, `derived` 는 압축 해제·변환을 거친 결과다.

| 대상 | source | derived |
|------|------|------|
| 회의 자료 `meetings/RAN3/` | 회의 폴더 64개(TSGR3_91 ~ TSGR3_132, bis·전자회의 포함) + `meeting_list.txt`, 파일 59,348개, 6.5G | 회의 폴더 60개, 파일 87,872개, 15G |
| CR `change-requests/RAN3/` | Rel-15 ~ Rel-20, 파일 14,016개(TSG ZIP 682개 · 회의 문서 ZIP 13,328개 · 목록 파일 6개), 1.6G | Rel-15 ~ Rel-19, 파일 6,414개, 785M |
| TS `TS/RAN3/` | 스펙 폴더 106개(대상 24개 + 참고용 25.4xx · 29.108 · 29.413 · 36.4xx · 37.4xx) + `metadata/`, 파일 680개 | 대상 24개, 파일 70개 |
| TR `TR/RAN3/` | TR 폴더 19개(대상 12개 + 참고용 25.931 · 36.742 · 36.927 · 36.933 · 37.816 · 37.817 · 37.876), 파일 55개 | 대상 12개, 파일 19개 |

회의 원본 폴더 가운데 4개는 derived 에 없다. `TSGR3_107-cancelled` 는 취소된 회의이고, `TSGR3_107bis` · `TSGR3_108` · `TSGR3_109` 는 빈 폴더다(같은 회의의 자료는 `TSGR3_107bis_e` · `TSGR3_108-e` · `TSGR3_109-e` 에 있다).

derived 회의 자료의 파일 형식은 DOCX 61,051개(69.5%), DOC 26,110개(29.7%), XLSX 329개, PPTX 108개, XLS 73개, ZIP 69개, PDF 57개, PPT 27개다.

파싱 입력은 `ontology/input/tsg/RAN/formal/` 아래에 따로 모은다.

| 입력 | 위치 | 지금 수 |
|------|------|------|
| 회의 보고서 | `meetings/RAN3/Final_Report/` | DOCX 60개(#91 ~ #132) |
| TDoc List | `meetings/RAN3/TDoc_List/` | 63개(.xlsx 56 + .xlsm 7) |
| CR 문서 | `CR/RAN3/Rel-{15~19}/` | 파일 4,848개(.docx 3,271 · .doc 1,559 · 대문자 확장자 18) |
| TS | `TS/RAN3/` | 스펙 폴더 24개, 파일 27개 |
| TR | `TR/RAN3/` | TR 폴더 12개 + `tr_impact_mapping.csv` |

---

## RAN3 개요

| 항목 | 내용 |
|------|------|
| **다루는 영역** | 무선 접속망 구조와 망 내부 인터페이스(F1, Xn, E1, NG 등) |
| **TS 시리즈** | 38.4xx |
| **TDoc 번호** | `R3-` 뒤에 6자리 (`R3-NNNNNN`) |
| **FTP 경로** | `tsg_ran/WG3_Iu/TSGR3_{N}/` |

## RAN3 데이터의 특징

1. **회의 보고서 파일 이름**: 초기(#91 ~ #99)는 TDoc 번호 그대로다(`R3-NNNNNN.zip`). 최근(#127 ~)은 `draft_` 접두사가 붙지 않은 회의 보고서 ZIP 이 최종본이다.
2. **bis 회의 표기**: 폴더 이름은 `TSGR3_91bis` 처럼 소문자지만, 회의 보고서 파일 이름에는 `101Bis` · `121-bis` · `131bis` · `119bis-e` 가 섞여 있다.
3. **전자회의 표기**: `-e` · `_e` 가 섞여 있다 (예: `TSGR3_107_e`, `TSGR3_107bis_e`, `TSGR3_108-e`).
4. **TDoc 번호**: `R3-` 뒤가 6자리다(`R3-NNNNNN`).
5. **취소 회의**: `TSGR3_107-cancelled` 폴더가 있지만 회의 자료는 없다.

## 다음 Phase 를 만들 때 주의할 점

아래 내용은 착수 전 조사의 기록이다. 지금 디스크와 달라진 점은 각 항목 끝에 따로 적었다.

### TDoc List (Phase-1)

- **열 개수가 파일마다 다르다**: 31개 열 33건, 36개 열 22건(UICC · ME · RAN · CN · Clauses Affected 추가), 32개 열 1건, 표준과 다른 8개 열(#107bis-e) 1건과 12개 열 1건이었다. 열이 10개보다 적은 파일은 파서가 건너뛰어야 한다. 지금 디스크의 63개 파일은 31개 열 36개, 36개 열 26개, 32개 열 1개이고 8개 열·12개 열 파일은 없다.
- **열 이름이 다른 파일**: 32개 열 파일(#94)은 `TDoc #`, `Spec #`, `CR #` 처럼 표준과 다른 열 이름을 쓴다.
- **파일 이름이 제각각이다**: `TDoc_List_Meeting_RAN3#N.xlsx` 50건 외에 `RAN3#N_TDoc_List_...xlsx`, `R3-NNNNNN_attachment_...xlsx`, `3GPPRAN3#N_...xlsx` 가 있다. 회의 번호를 뽑는 정규식이 이 네 가지 형식을 모두 처리해야 한다.
- **For 열 값**: RAN3 에서는 `Endorsement`(7.3%)와 `Decision`(4.9%)이 적지 않게 나온다.

### 회의 보고서 (Phase-2)

- **결론 유형**: Agreement 17,555건(94.1%), Conclusion 874건, Working Assumption 234건이다.
- **역할 표기**: Moderator 1,703건, Rapporteur 810건, FL Summary 0건이다. 초기(#98 ~ #101)에는 Moderator 표기도 없다.
- **스타일**: 표준 `Heading 2` ~ `Heading 5` 와 목차 스타일 외에 `Proposal`, `Normal5`, `FP`, `TH`, `TT` 가 나온다. Phase-2 파서는 이들을 안건 제목이 아니라 본문으로 읽는다. 지금 60개 보고서를 세어 보면 `FP`(49개 보고서), `B1`(24개), `ZU`(21개), `Proposal`(11개)도 쓰인다.
- **제목 스타일이 없는 보고서**: 착수 전 조사는 #121-bis 에 제목 스타일이 하나도 없다고 적었지만, 지금 디스크의 파일에는 제목 스타일 문단이 103개 있다.
- **수식**: 수식은 없을 것으로 봤다.
- **취소 회의**: `TSGR3_107-cancelled` 는 건너뛴다.

### 회의 보고서 파일 정리

착수 전 조사 때 회의 보고서는 59개였고, 다음과 같이 정리해 51개로 줄였다.

- 중복 8건 삭제: 107(→ 107bis), 112(→ 112-e), 119bis(→ 119), 123-b(→ 123-bis), 125-b(→ 125-bis), 127-b(→ 127-bis)
- 이름 바꿈 1건: 본문 제목을 보고 125 → 124

지금 `Final_Report/` 에는 60개가 있다(#91 ~ #132). 51개는 정리 당시의 수다.

### TS / TR / CR

- **TS 24개**: 인터페이스마다 TS 가 따로 있다(38.41x NG, 38.42x Xn, 38.46x E1, 38.47x F1).
- **TR 38.760-3**: 번호에 하위 부분 표기(`-3`)가 붙어 있어 파일 이름을 읽을 때 주의해야 한다.
- **CR 비중 28.5%**: TDoc List 항목 가운데 CR 이 차지하는 비율이다. discussion 이 30.4% 로 가장 많다.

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
