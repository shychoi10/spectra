# RAN5 Phase-0: Data Collection & Preparation

## 목표

3GPP RAN5 원본 데이터를 내려받아 파싱할 수 있는 상태로 만든다.

- 회의 자료(Meetings), CR(Change Request), TS(Technical Specification), TR(Technical Report)을 내려받는다.
- ZIP 을 푼다.
- 파생 자료의 시스템 잔재를 정리하고, 구형 DOC을 DOCX로 바꾼다.

## 데이터 출처

- **회의 자료**: 3GPP FTP `tsg_ran/WG5_Test_ex-T1/` 아래 회의 폴더. #99 까지는 `TSGR5_{N}_{도시}/`, #100 부터는 밑줄이 두 개인 `TSGR5__{N}_{도시}/` 다.
- **CR**: 3GPP Portal 의 CR 목록 + FTP 의 TSG 회의 ZIP (Rel-15 ~ Rel-19)
- **TS**: 3GPP FTP, 38.5xx 15개(하위 부분이 있는 스펙 포함)
- **TR**: 3GPP FTP, 3개(38.903 · 38.905 · 38.918)

---

## 단계별 작업과 당시 결과

아래 결과는 단계별 실행 기록이다. 그 뒤 Phase-10이 새 회의(#111, #112)를 들여오고 TR의 Release별 판본을 따로 수집한 조사 기록을 「후속 디스크 조사 기록」에 구분했다. Step-3의 수는 Release별 판을 수집한 기록이다. 이 문서의 수량과 그래프 통계는 해당 관측 시점의 값이며, 실행 명령은 연결된 단계 문서에서 확인한다.

| 단계 | 하는 일 | 당시 결과 |
|------|------|------|
| **[Step-1](./step1_meetings-download.md)** | 회의 자료 다운로드 | 회의 35개(#76 ~ #110), 파일 59,009개 |
| **[Step-2](./step2_change-requests-download.md)** | CR 목록 수집과 TSG ZIP 다운로드 | CR 22,469건, TSG ZIP 1,243개 |
| **[Step-3](./step3_specifications-download.md)** | TS 다운로드 | TS 15개, Release 별 판 66개 |
| **[Step-4](./step4_extraction.md)** | ZIP 압축 해제 | 회의 자료 74,027개 + CR 35,520개 |
| **[Step-5](./step5_data-cleanup.md)** | 불필요한 파일 정리 | 80개 항목(macOS 가 ZIP 에 넣는 `__MACOSX/` 폴더 59개 + `.DS_Store` 21개) |
| **[Step-6](./step6_data-transformation.md)** | DOC → DOCX 변환 | 회의 자료 22,841개 변환 + 37,579개 복사, CR 9,802개 변환 + 24,303개 복사 |
| **[Step-7](./step7_tr-download.md)** | TR 다운로드 | TR 3개 |

CR 22,469건은 내려받은 CR 목록 CSV의 Rel-15 ~ Rel-19 행 수다(Rel-15 2,666 · Rel-16 6,303 · Rel-17 7,240 · Rel-18 4,737 · Rel-19 1,523). 후속 디스크 조사에는 대상 범위 밖인 Rel-20(9행) · Rel-21(1행) CSV도 기록돼 있다. CR 목록 수집 스크립트(`scripts/tsg/RAN/formal/common/phase-0/crawl_by_spec.py --wg RAN5`)의 Release 선택과 Portal 코드 확인 절차는 [Step-2](./step2_change-requests-download.md)를 따른다.

Step-6 결과 표의 미처리 합계는 회의 자료 237개(오류 2 · 시간 초과 235)와 CR 36개(시간 초과), 총 273개다. 처리 합계 94,525 / 94,798(99.71%)와 별도 요약 94,510 / 94,798·미변환 288건의 차이는 [Step-6](./step6_data-transformation.md)에 구분했다. 후속 derived 조사에서 DOCX 짝이 없는 DOC은 회의 자료 29개(#79 ~ #89)와 CR 17개(Rel-15 3 · Rel-16 14)였다.

Step-4에서 크기가 0바이트였던 ZIP 3개(`R5-205114.zip` · `R5-205116.zip` · `R5-205121.zip`)는 당시 FTP 재수집본도 빈 파일이었다. 조사 위치는 회의 자료 `TSGR5_89_Electronic/Docs/`와 CR `source/Rel-16/wg_docs/`였다.

Step-4 를 처음 실행했을 때는 `ontology/input/tsg/RAN/formal/CR/RAN5/` 아래에 따로 들어와 있던 ZIP 142개를 풀지 않았다. 추출 스크립트가 `data/corpus/tsg/RAN/formal/change-requests/RAN5/source` 만 읽었기 때문이다. 그 결과 CR 107건의 본문이 빠졌다. 나중에 이 ZIP 들을 같은 폴더에 풀어 derived 에도 넣고 Phase-4 CR 파서를 다시 돌려 본문이 빠진 CR 을 0건으로 만들었다. 현재 추출 방법은 [Step-4](./step4_extraction.md)에서 확인한다.

TS 는 Step-3 을 처음 실행할 때 스펙마다 최신판 하나만 받았고, 나중에 Release 별 판본을 따로 받았다(`TS/RAN5/source/metadata/release_download_metadata.csv` 66행, 15개 스펙 모두). Phase-3 TS 파서는 `source/{스펙}/{Release}/`로 처리 범위를 정하고, 본문 DOCX는 대응하는 `source`와 `derived`에서 선택한다. 같은 이름의 DOCX가 양쪽에 있으면 `source`를 우선한다. TR 의 Release 별 판본 기록(`TR/RAN5/source/metadata/release_download_metadata.csv` 10행)에는 38.903 · 38.905 만 있다. 38.918 은 source 의 `Rel-18/` 폴더에 i40 판본 하나만 있다.

---

## 후속 디스크 조사 기록

경로는 `data/corpus/tsg/RAN/formal/` 아래다. `source` 는 내려받은 원본, `derived` 는 압축 해제·변환을 거친 결과다.

| 대상 | source | derived |
|------|------|------|
| 회의 자료 `meetings/RAN5/` | 회의 폴더 37개(#76 ~ #112) + `meeting_list.txt`, 파일 63,625개, 8.2G | 회의 폴더 37개, 파일 103,286개, 20G |
| CR `change-requests/RAN5/` | Rel-15 ~ Rel-21, 파일 47,215개, 8.0G | Rel-15 ~ Rel-19, 파일 47,544개, 6.5G |
| TS `TS/RAN5/` | 스펙 폴더 53개(대상 15개 + 참고용 34.xxx · 36.xxx · 37.xxx 38개) + `metadata/`, 파일 416개, 1.3G | 대상 15개, 파일 67개, 156M |
| TR `TR/RAN5/` | TR 폴더 8개(대상 3개 + 참고용 36.903 · 36.904 · 36.905 · 37.901 · 37.901-5) + `metadata/`, 파일 51개, 569M | 대상 3개, 파일 521개, 120M |

`meeting_list.txt` 는 Step-1 의 35개 회의(#76 ~ #110) 이름만 담고 있고, Phase-10 이 들여온 `TSGR5__111_Dalian` · `TSGR5__112_Maastricht` 는 없다.

CR source 의 TSG ZIP 은 파일 1,802개, 서로 다른 파일 1,442개다. 한 TSG 회의 ZIP 이 여러 Release 의 CR 을 담고 있으면 같은 파일을 Release 폴더마다 하드링크로 두었다. CR 목록 CSV 가 가리키는 TSG ZIP 1,243개는 모두 derived 에 풀려 있다. CSV 가 가리키지 않는 TSG ZIP 199개는 풀지 않았다. 같은 source 의 `wg_docs/` 에 있는 회의 문서 ZIP 45,406개는 수집 공통 규칙(`scripts/common/corpus-collection/COLLECTION_RULES.md`)이 정한 폴더이고, RAN5 추출 스크립트(`scripts/tsg/RAN/formal/RAN5/phase-0/extract/extract_crs.py`)는 `Rel-*/TSG/` 만 읽는다.

derived 회의 자료의 파일 형식은 DOCX 65,310개(63.2%), DOC 23,191개(22.5%), XLS 8,206개, XLSX 3,866개, PPTX 828개, ZIP 420개, VSD 268개, JSON 257개, PPT 254개, XLSM 247개다. DOC 은 DOCX 로 바꾼 뒤에도 그 자리에 남겨 두었다. derived CR 은 DOCX 36,190개, DOC 9,838개다.

derived TS 15개 가운데 6개(38.508-1 · 38.521-1 · 38.521-2 · 38.521-4 · 38.523-1 · 38.533)는 최신판이 부분 파일 여러 개로 나뉘어 있다(예: 38.523-1 은 DOCX 12개). 일부 스펙은 `Rel-15/` 판본도 함께 있다. TR 38.903 은 단말 적합성 시험의 시험 허용 오차(test tolerance)와 측정 불확도를 도출하는 문서로, derived 에는 본문(`38903-j20.docx`, `Rel-15/38903-f40.docx`) 말고 ZIP 514개(506개는 `37.571-1 14.2.1 TT v3.zip` 처럼 이름에 `TT` 가 붙는다)와 XLSX 1개가 있다.

파싱 입력은 `ontology/input/tsg/RAN/formal/` 아래에 따로 모은다.

| 입력 | 위치 | 당시 수 |
|------|------|------|
| 회의 보고서 | `meetings/RAN5/Final_Report/` | DOCX 37개(#76 ~ #112, 회의마다 하나) |
| TDoc List | `meetings/RAN5/TDoc_List/` | XLSX 38개, 회의 37개 |
| CR 문서 | `CR/RAN5/Rel-{15~19}/TSG/` | 파일 37,724개(.docx 26,361 · .doc 9,837 · .xlsx 779 · .xls 335 · ZIP 142 · .vsd 141 · 그 밖 129) |
| TS | `TS/RAN5/` | 스펙 폴더 15개, 파일 56개 |
| TR | `TR/RAN5/` | 38.903(j20) · 38.905(j30) · 38.918(i40) + `tr_impact_mapping.csv` |

- **CR 문서**: derived CR 을 한 번 복사해 둔 사본이다. 지금 Phase-4 · Phase-8 CR 파서와 Phase-11 CR 파이프라인은 이 사본이 아니라 derived 를 읽는다(`scripts/tsg/RAN/formal/common/cr_inputs.py`).
- **TS**: Phase-11 TS 파이프라인이 읽는 폴더다(`scripts/tsg/RAN/formal/RAN5/phase-10/config/pipeline_config.json` 의 `phase11.ts.docx_input_dir`). 15개 가운데 4개는 derived 보다 옛 판본이다(38.509 i00 · derived i10, 38.522 j11 · derived j20, 38.533 j00 · derived j10, 38.561 i30 · derived j00).

---

## RAN5 개요

| 항목 | 내용 |
|------|------|
| **다루는 영역** | 단말 적합성 시험(Conformance Testing): 공통 시험 환경(38.508), 무선 송수신(38.521), 프로토콜(38.523), RRM(38.533) 시험 |
| **TS 시리즈** | 38.5xx 15개. 하위 부분이 있는 스펙이 많다(38.508-1/2, 38.521-1 ~ -5, 38.523-1 ~ -3) |
| **TDoc 번호** | 보유 자료의 예: `R5-` 뒤에 6자리(`R5-NNNNNN`). 실제 식별은 공통 축 레지스트리의 TDoc 패턴을 따른다 |
| **FTP 경로** | `tsg_ran/WG5_Test_ex-T1/TSGR5_{N}_{도시}/`(#99 까지), `TSGR5__{N}_{도시}/`(#100 부터) |

대상 TS 15개는 38.508-1, 38.508-2, 38.509, 38.521-1 ~ -5, 38.522, 38.523-1 ~ -3, 38.533, 38.551, 38.561 이다.

## RAN5 데이터의 특징

1. **회의 폴더 이름**: 폴더 이름에 도시 이름이 들어간다(`TSGR5_76_Berlin`). #100 부터는 번호 앞 밑줄이 두 개다(`TSGR5__100_Toulouse`). 전자회의는 도시 대신 `_Electronic` 을 붙인다(#86 ~ #96, 11개).
2. **회의 구성**: 조사한 37개 회의 폴더에는 bis 회의가 관측되지 않았다.
3. **회의 보고서 파일 이름**: 대부분 `draft_R5-NNNNNN_..._meeting_report_{일월}` 형식의 초안이다. #76 ~ #88 은 `meeting_report_RAN5#N` 순서로, #89 부터는 `RAN5#N_meeting_report` 순서로 쓴다. #97 은 TDoc 번호가 없고(`draft_RAN5#97_meeting_report_1212.docx`), #106 은 회의 번호가 없다(`draft_R5-250024_meeting_report_1403.docx`). `R5-NNNNNN_exR5-NNNNNN_...`은 이전 문서 번호를 연결하는 재제출 형식으로, 조사 자료의 #88 · #108 · #110 · #111에서 관측됐다. 승인 상태는 해당 회의 결정과 보고서 판본을 대조한다.
4. **당시 TDoc 유형 분포**: RAN5 그래프의 Tdoc 노드 65,375개 가운데 `type`이 CR인 것이 54,094개(82.7%)였다. 그다음은 discussion 2,843개, pCR 1,959개였다.
5. **하위 부분이 있는 스펙이 많다**: 대상 TS 15개 가운데 10개가 38.508 · 38.521 · 38.523 의 하위 부분이다.

## 다음 Phase 를 만들 때 주의할 점

아래는 착수 전 조사와 후속 복구의 기록이다. 각 항목에서 두 시점을 구분한다.

### TDoc List (Phase-1)

- **빠진 TDoc List**: 착수 전 조사 때는 #108 · #110 의 TDoc List 가 없었다. 후속 조사에서는 `tdocList_3GU_format_MMexport_{날짜}.xlsx` 두 파일이 이 두 회의를 덮었다. 파일 이름에 회의 번호가 없으므로 Phase-1 이 파일 이름에 든 내보낸 날짜로 회의를 정한다. 날짜와 회의 번호의 짝은 `scripts/tsg/RAN/formal/RAN5/phase-1/jsonld/meeting_id.py` 의 `_3GU_DATE_TO_MEETING` 에 있다. 두 파일의 행은 각각 1,642개(R5-253700 ~ R5-255421), 1,540개(R5-260001 ~ R5-261681)다.
- **파일이 2개인 회의**: #98 은 `TDoc_List_TSGR5_98_Athens.xlsx` 와 `TdocList_master_local_R5#98_1003.xlsx` 두 파일이 있다. 그래서 38개 파일이 37개 회의를 덮는다.
- **열 개수가 파일마다 다르다**: 31개 열 20개(#76 ~ #96 의 `TDoc_List_Meeting_RAN5#N` 파일 18개 + 3GU 파일 2개), 36개 열 10개, 41개 열 8개(`TdocList_master_local_R5#N_{일월}` 파일)다. 36개 열 파일은 31개 열에 `CN` · `Clauses Affected` · `ME` · `RAN` · `UICC` 를 더한 것이다.
- **열 이름 표기가 다르다**: 41개 열 파일은 `ReplyTo` · `ContactID` · `originalLS` · `ReservationDate` 처럼 붙여 쓰고, 나머지 30개 파일은 `Reply to` · `Contact ID` · `Original LS` · `Reservation date` 로 쓴다.
- **손상된 파일**: 착수 전 조사 때 #109 파일이 CRC 오류로 열리지 않아 FTP 에서 다시 받았다. 복구 후 38개 파일을 모두 오류 없이 열었다는 기록이 있다.

### 회의 보고서 (Phase-2)

- **Agreement·Conclusion 관측**: 착수 전 조사 때 표본 보고서에서 Agreement 표기를 찾지 못했고 Conclusion 은 5건 있었다. Phase-2 는 Conclusion 만 뽑도록 설계했다(Conclusion 91개, Agreement · WorkingAssumption 0개). [Phase-2 README](../phase-2/README.md) 「핵심 설계 결정」에 있다.
- **스타일**: 표준 제목 스타일 외에 사용자 정의 스타일 `EX` · `TAL` · `TH` 3종이 나온다.

### 회의 보고서 파일 정리

후속 조사에서 `Final_Report/`에는 37개 회의(#76 ~ #112)의 파일이 하나씩 있었다.

- #108 · #110 · #111은 재제출 형식의 보고서(`R5-…_exR5-…`)다. 당시 원본과 비교한 크기는 각각 같았다(825,319 · 802,989 · 774,164바이트). 바이트 동일성은 해시·본문 대조로, 승인 상태는 회의 결정과 판본으로 확인한다.
- #112 는 초안이다(829,008 바이트).
- #109는 당시 source의 초안(`draft_R5-256733_RAN5#109_meeting_report_0112.docx`, 693,189 바이트)과 크기가 다르다(706,981 바이트). 어디서 온 파일인지는 기록에 없다.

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
