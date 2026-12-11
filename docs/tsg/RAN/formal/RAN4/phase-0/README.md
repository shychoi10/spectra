# RAN4 Phase-0: Data Collection & Preparation

## 목표

3GPP RAN4 원본 데이터를 내려받아 파싱할 수 있는 상태로 만든다.

- 회의 자료(Meetings), CR(Change Request), TS(Technical Specification), TR(Technical Report)을 내려받는다.
- ZIP 을 푼다.
- 파싱 전에 쓸모없는 파일을 지우고, 구형 DOC 을 DOCX 로 바꾼다.

## 데이터 출처

- **회의 자료**: 3GPP FTP `tsg_ran/WG4_Radio/TSGR4_{N}/`
- **CR**: 3GPP Portal 의 CR 목록 + FTP 의 TSG 회의 ZIP (Rel-15 ~ Rel-19)
- **TS**: 3GPP FTP, 29개 (38.1xx 와 38.307, 하위 부분이 있는 스펙 포함)
- **TR**: 3GPP FTP, 대상 101개 중 100개

---

## 단계별 작업과 당시 결과

아래 결과는 각 단계를 처음 실행했을 때의 수다. 그 뒤 Phase-10 이 새 회의(#118, #118bis, #119)를 들여와 디스크의 수는 바뀌었다. Step-3 은 지금 방식(Release 별 final 판)으로 받은 수다. 지금 수는 아래 「지금 디스크 현황」에 있다.

| 단계 | 하는 일 | 당시 결과 |
|------|------|------|
| **[Step-1](./step1_meetings-download.md)** | 회의 자료 다운로드 | 회의 폴더 61개(#78 ~ #117), 파일 150,202개 |
| **[Step-2](./step2_change-requests-download.md)** | CR 목록 수집과 TSG ZIP 다운로드 | CR 10,773건, TSG ZIP 1,231개 |
| **[Step-3](./step3_specifications-download.md)** | TS 다운로드 | TS 28개, Release 별 판 106개 |
| **[Step-4](./step4_extraction.md)** | ZIP 압축 해제 | 회의 자료 155,638개 + CR 29,722개 |
| **[Step-5](./step5_data-cleanup.md)** | 불필요한 파일 정리 | 28개 항목(macOS 의 `.DS_Store`) |
| **[Step-6](./step6_data-transformation.md)** | DOC → DOCX 변환 | 회의 자료 37,871개 변환 + 109,905개 복사, CR 1,472개 변환 + 19,142개 복사 |
| **[Step-7](./step7_tr-download.md)** | TR 다운로드 | TR 100개(101개 중 38.818 은 FTP 가 403 을 돌려줘 받지 못했다) |

Step-1 의 회의 폴더 61개 가운데 3개(`TSGR4_94` · `TSGR4_94Bis` · `TSGR4_95`)는 같은 회의의 다른 이름 폴더다. 회의 자료는 `TSGR4_94_e` · `TSGR4_94_eBis` · `TSGR4_95_e` 에 있고, 이 3개에는 `TSGR4_94` 의 TDoc List 1개 말고는 파일이 없다. 그래서 회의 수로는 58개다.

CR 10,773건은 내려받은 CR 목록 CSV 의 Rel-15 ~ Rel-19 행 수다(Rel-15 1,218 · Rel-16 2,639 · Rel-17 3,119 · Rel-18 2,850 · Rel-19 947). 지금 디스크의 CSV 에는 Rel-20 272행이 더 있어 모두 11,045행이지만, Rel-20 은 대상 범위 밖이다.

Step-4 를 처음 실행했을 때는 `ontology/input/tsg/RAN/formal/CR/RAN4/` 아래에 따로 들어와 있던 ZIP 135개를 풀지 않았다. 추출 스크립트가 `data/corpus/tsg/RAN/formal/change-requests/RAN4/source` 만 읽었기 때문이다. 그 결과 CR 43건의 본문이 빠졌다. 나중에 이 ZIP 들을 같은 폴더에 풀고(ZIP 은 그대로 두었다) Phase-4 CR 파서와 적재, Phase-8 CR VectorDB 를 다시 돌려 본문이 빠진 CR 을 0건으로 만들었다. 현재 추출 방법은 [Step-4](./step4_extraction.md)에서 확인한다.

TS 는 Step-3 을 처음 실행할 때 스펙마다 최신판 하나만 받았고, 나중에 Release 별 판본을 따로 받았다(`TS/RAN4/source/metadata/release_download_metadata.csv` 106행, 28개 스펙). 38.173 은 초안(v0.0.1) 뿐이라 Release 별 판본이 없다. TR 도 8개(38.741 · 38.761 · 38.817-01 · 38.849 · 38.854 · 38.863 · 38.870 · 38.921)는 Release 별 판본을 따로 받았다(`TR/RAN4/source/metadata/release_download_metadata.csv` 18행).

---

## 지금 디스크 현황

경로는 `data/corpus/tsg/RAN/formal/` 아래다. `source` 는 내려받은 원본, `derived` 는 압축 해제·변환을 거친 결과다.

| 대상 | source | derived |
|------|------|------|
| 회의 자료 `meetings/RAN4/` | 회의 폴더 64개(TSGR4_78 ~ TSGR4_119, bis·전자회의 포함) + `meeting_list.txt`, 파일 156,980개, 24G | 회의 폴더 61개, 파일 262,524개, 40G |
| CR `change-requests/RAN4/` | Rel-15 ~ Rel-20, 파일 25,001개(TSG ZIP 2,442개 · 회의 문서 ZIP 22,553개 · 목록 CSV 6개), 2.2G | Rel-15 ~ Rel-19, 파일 31,844개, 4.4G |
| TS `TS/RAN4/` | 스펙 폴더 105개(대상 29개 + 참고용 25.1xx ~ 25.3xx · 34.1xx · 36.1xx · 36.3xx · 37.1xx 76개) + `metadata/`, 파일 794개, 1.3G | 대상 29개, 파일 66개, 105M |
| TR `TR/RAN4/` | TR 폴더 166개(대상 100개 + 참고용 25.7xx · 25.9xx · 34.9xx · 36.7xx · 36.9xx · 37.7xx ~ 37.9xx 66개) + `metadata/`, 파일 482개, 952M | 대상 100개, 파일 110개, 280M |

`meeting_list.txt` 는 Step-1 의 61개 폴더 이름만 담고 있고, Phase-10 이 들여온 `TSGR4_118` · `TSGR4_118bis` · `TSGR4_119` 는 없다. 앞에서 말한 이름만 다른 폴더 3개는 derived 에 없다.

TSG ZIP 2,442개는 서로 다른 파일 1,531개다. 한 TSG 회의 ZIP 이 여러 Release 의 CR 을 담고 있으면 같은 파일을 Release 폴더마다 하드링크로 두었다.

derived 회의 자료의 파일 형식은 DOCX 154,390개(58.8%), JSON 61,833개(23.6%), DOC 37,911개(14.4%), PPTX 3,643개, XLSX 2,257개, MAT 932개, PDF 418개다. JSON 은 TDoc 에 딸려 온 밴드 조합(band combination) 파일로, #116 부터 나오고 대부분(57,527개)이 #119 에 있다.

파싱 입력은 `ontology/input/tsg/RAN/formal/` 아래에 따로 모은다.

| 입력 | 위치 | 지금 수 |
|------|------|------|
| 회의 보고서 | `meetings/RAN4/Final_Report/` | DOCX 61개(#78 ~ #119, 회의마다 하나) |
| TDoc List | `meetings/RAN4/TDoc_List/` | 65개(.xlsx 55 + .xlsm 10), 회의 61개 |
| CR 문서 | `CR/RAN4/Rel-{15~19}/` | 파일 29,856개(.docx 27,555 · .doc 1,992 · ZIP 135 · 대문자 확장자 .DOCX 61 · 밴드 조합 .json 53 · .json.diff 53 · .xlsx 7) |
| TS | `TS/RAN4/` | 스펙 폴더 29개, 파일 65개 |
| TR | `TR/RAN4/` | TR 폴더 100개 + `tr_impact_mapping.csv` |

---

## RAN4 개요

| 항목 | 내용 |
|------|------|
| **다루는 영역** | 단말·기지국의 무선 성능(RF) 요구사항, 무선 자원 관리(RRM) 요구사항, 전자파 적합성(EMC), 적합성 시험 |
| **TS 시리즈** | 38.1xx 와 38.307. 하위 부분이 있는 스펙이 많다(38.101-1 ~ -5, 38.115-1/2, 38.141-1/2, 38.176-1/2) |
| **TDoc 번호** | `R4-` 뒤에 7자리(`R4-NNNNNNN`). #78 ~ #80Bis 만 6자리(`R4-16NNNN`) |
| **FTP 경로** | `tsg_ran/WG4_Radio/TSGR4_{N}/` |

## RAN4 데이터의 특징

1. **회의 보고서 파일 이름**: #78 ~ #96 의 최종 보고서는 TDoc 번호를 이름으로 쓴 ZIP 이다(`R4-161502.zip` 등). #85 ~ #88 에는 `Draft_RAN4#85 meeting report.zip` 같은 초안이 함께 있고, #94-e 에는 초안(`DraftReportRAN4#94-e_v000.zip`)만 있다. #97 ~ #99 는 `MeetingReport__{날짜}`, `DraftMeetingReport__{날짜}`, `SkeletonReport__{날짜}` 처럼 날짜가 붙은 이름이다. #100 이후에는 `Draft_MeetingReport__{날짜}`, `R4-23xxxxx_Skeleton_v4.zip` 같은 초안·빈 틀과 `R4-2603201.zip` 같은 TDoc 번호 파일이 섞여 있다.
2. **bis 회의 표기**: 폴더 이름에서 #78Bis ~ #94_eBis 는 대문자 `Bis`, #98bis_e 부터는 소문자 `bis` 다(`TSGR4_101-bis-e` 처럼 하이픈이 붙기도 한다).
3. **전자회의 표기**: `-e` · `_e` 가 섞여 있다. 전자회의 폴더는 16개다(#94_e ~ #106bis-e).
4. **TDoc 번호 자릿수**: #78 ~ #80Bis 는 6자리, #81 부터 7자리다.
5. **TDoc 에 딸린 밴드 조합 JSON**: #116 부터 일부 TDoc 과 CR 이 밴드 조합 정의를 JSON 파일 여러 개로 함께 낸다.

## 다음 Phase 를 만들 때 주의할 점

아래 내용은 착수 전 조사의 기록이다. 지금 디스크와 달라진 점은 각 항목 끝에 따로 적었다.

### TDoc List (Phase-1)

- **빠진 TDoc List**: 착수 전 조사 때는 13개 회의의 TDoc List 가 없었다. 그 뒤 11개를 더 구했고, 남은 #107 · #117 은 FTP 에 있었지만 내려받지 않았던 것이라 다시 받았다. 회의 번호가 없는 `TDoc_List_Meeting.xlsx` 는 #94-e 의 TDoc List 라서 `TDoc_List_Meeting_RAN4#94-e.xlsx` 로 복사해 두었다. 지금 65개 파일이 61개 회의를 모두 덮는다. 파일이 2개인 회의는 #94-e(위의 복사본), #114bis, #115, #117 이다.
- **열 개수가 파일마다 다르다**: 착수 전 조사 때는 12가지였고, 열이 3 ~ 5개인 부분 목록이 4건 있었다. 그래서 Phase-1 파서는 열이 10개보다 적은 파일을 건너뛴다(`scripts/tsg/RAN/formal/RAN4/phase-1/jsonld/02_reference_classes.py`, `03_tdoc_instances.py`). 지금 65개 파일은 31개 열 28개, 32개 열 5개, 34개 열 5개, 36개 열 27개이고 열이 10개보다 적은 파일은 없다.
- **열 이름이 다른 파일**: #78 ~ #81 의 파일 6개는 `TDoc #`, `CR #`, `Spec #` 처럼 `#` 이 붙은 열 이름을 쓴다. #82bis 파일은 첫 열 이름이 `Tdoc` 이다.
- **파일 이름이 제각각이다**: `TDoc_List_Meeting_RAN4#N...`, `TDoc_List_TSGR4_N.xlsx`, `R4-NNNNNNN TDoc_List_...` 처럼 TDoc 번호가 앞에 붙은 형식이 섞여 있다. 착수 전 조사 때는 17개 파일(TDoc List 14개 + CR 표지 3개)에 TDoc 번호 접두사가 붙어 있었고, 지금 `TDoc_List/` 에는 9개다. 공백이 들어간 파일 이름도 5개 있다.
- **회의 이름 정규화**: bis 는 `Bis`, `bis`, `-bis-e`, `bis-e`, `_eBis`, `bis_e` 여섯 가지로, 전자회의는 `-e` · `_e` 두 가지로 쓰여 있어 회의 번호를 뽑을 때 모두 같은 형태로 맞춰야 한다. 지금 TDoc List 파일 이름에는 `-BIS` · `-Bis` · `-bis` 도 쓰인다.

### 회의 보고서 (Phase-2)

- **Moderator 표기**: 착수 전 조사는 텍스트 검색으로 Moderator 385건을 셌지만, Phase-2 본 파싱에서는 0건이었다. 385건은 텍스트 검색이 잘못 걸린 것이었다. 그래서 Phase-2 는 Summary · SessionNotes · moderatedBy 와 역할 분석 CQ(CQ4)를 모두 빼고 설계했다. [Phase-2 README](../phase-2/README.md) 「핵심 설계 결정」에 있다.
- **bis 표기**: 보고서 파일 이름에도 위의 여섯 가지 bis 표기가 섞여 있다.
- **Annex**: 표본으로 본 보고서 3건에는 Annex 절이 없었다.
- **스타일**: 표준 제목 스타일 외에 `CR Cover Page`, `WW-Caption`, `TH` 등 사용자 정의 스타일 6종이 나온다.

### 회의 보고서 파일 정리

착수 당시 FTP 에서 받은 회의 보고서는 57개였다. 다음과 같이 정리해 56개로 줄였다.

- 중복 1건 삭제: `RAN4-94.docx` 가 `RAN4-93.docx` 와 MD5 가 같았다(본문은 #93).
- `RAN4-98bis.docx` 는 본문에 회의 번호가 없어 파일 이름이 맞는지 손으로 확인했다.

Phase-2 는 이 56개 가운데 `RAN4-99` 를 빼고 55개를 파싱했다. 이 파일에는 본문이 없다. Phase-1 의 Meeting 노드는 회의 보고서가 아니라 TDoc List 파일 이름에서 만들기 때문에 58개였다. 57 · 56 · 55 · 58 은 서로 다른 단계에서 센 수다.

지금 `Final_Report/` 에는 61개 회의(#78 ~ #119)의 파일이 하나씩 있다.

- `Final_Report_RAN4-94-e.docx` 는 Phase-10 이 #94-e 를 다시 처리하며 넣은 초안이다(`TSGR4_94_e/Report/DraftReportRAN4#94-e_v000.docx` 와 크기가 529,538 바이트로 같다).
- `Final_Report_RAN4-99-e.docx` 는 초기에는 #100-e 빈 틀로 분류됐고, 이후 원본 부록의 올바른 회의록으로 승격됐다. 현행 Phase-2는 #99-e도 파싱하는 61개 회의 범위를 사용한다. 파일 승격 근거와 파싱 집계는 Phase-2 README를 따른다.
- RAN4 보고서의 머리글에는 그 보고서를 승인한 다음 회의의 번호가 적혀 있다(예: #93 보고서의 첫 줄은 「Meeting #94」). 머리글로 회의 번호를 뽑으면 한 회의씩 밀린다.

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
