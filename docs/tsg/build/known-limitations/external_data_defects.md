# 외부 데이터 결함 (External Data Defects) — KL

**상태**: 프로젝트의 원본 자료 제약 분류(Known Limitations)
**범위**: 기존 조사에서 확인한 3GPP 원본 파일의 읽기 제약, 보고서 게시 상태와 자기참조 표기. 각 항목의 관측 근거와 시스템 처리 방법을 아래에 기록한다.

---

## 1. 분류 기준

다음 조건을 모두 만족하면 KL로 분류한다.

1. 공식 원본 파일이나 목록에서 읽기 제약·미완성 내용·모순된 표기를 직접 확인했다.
2. 재다운로드·재파싱에서도 같은 원본 상태가 확인됐다.
3. 원문에 충실하게 처리하려면 해당 상태를 보존하고, 추가 원본 확보나 발행 자료의 정정이 필요하다.

→ Phase-0 6건 + RAN4 chairman report draft 18건 + 자기참조 등재 문서 11건 = **총 35건**

---

## 2. Phase-0 6건

| # | 항목 | 결함 유형 |
|:-:|------|----------|
| 1 | RAN1 R1-1903457 | 암호화 ZIP (3GPP 측 비밀번호 보호) |
| 2 | RAN3 R3-204262 | FTP 원본 222 bytes (3GPP 측 corrupted) |
| 3 | RAN4 R4-2404168 | FTP 원본 빈 파일 |
| 4 | RAN4 R4-2120213 | FTP 원본 빈 파일 |
| 5 | RAN4 R4-1814144 | FTP 원본 빈 파일 |
| 6 | RAN4 TR 38.818 | 3GPP 미발행 (v4.0.0 draft 상태) |

---

## 3. RAN4 의장 보고서의 draft·skeleton 게시 상태

### 3.1 결함 유형
기존 FTP 조사에서 확인한 RAN4 보고서는 **draft/skeleton 파일**이었다. 아래 회의와 조회 경로에서 최종 보고서가 확인되지 않았다는 관측으로 분류한다. 게시 상태와 파일 내용이 이 분류의 근거이며, 작성자의 작성 여부는 판정하지 않는다.

### 3.2 영향 회의 (18건)

이 절의 18건은 아래 표에서 `active decisions`와 `not_treated 수`가 수치로 기록된
18개 회의를 가리킨다. `RAN4#108bis`는 `parsed_reports` 부재를 함께 남긴 별도 참조 행이며,
이 18건과 §1의 총 35건 집계에는 포함하지 않는다.

| 회의 | active decisions | not_treated 수 | 비고 |
|------|:-:|:-:|------|
| RAN4#99 | 0 | 0 | 빈 보고서 |
| RAN4#103 | 0 | 2,574 | draft |
| RAN4#106 | 0 | 0 | 빈 보고서 |
| RAN4#107 | 0 | 2,660 | draft |
| RAN4#108 | 0 | 2,775 | draft |
| RAN4#108bis | (parsed_reports 미존재) | - | bis 회의 |
| RAN4#109 | 0 | 2,898 | draft |
| RAN4#110 | 0 | 2,829 | draft |
| RAN4#110bis | 0 | 1,857 | draft |
| RAN4#111 | 0 | 2,722 | draft |
| RAN4#112 | 0 | 2,386 | draft |
| RAN4#112bis | 0 | 1,631 | draft |
| RAN4#113 | 0 | 2,216 | draft |
| RAN4#114 | 0 | 2,195 | draft |
| RAN4#114bis | 0 | 1,570 | draft |
| RAN4#115 | 0 | 2,525 | draft |
| RAN4#116 | 0 | 2,581 | draft |
| RAN4#116bis | 0 | 1,525 | draft |
| RAN4#117 | 0 | 2,248 | draft (FTP에 Skeleton만) |

### 3.3 기존 조사 근거

아래는 당시 조회·분석 기록이다. 이 문서에는 조회 일시가 남아 있지 않으므로 현재 FTP 게시 상태로 해석하지 않는다.

1. **3GPP FTP 직접 확인**:
   - RAN4#117 `/Report/`에 `Skeleton Report_RAN4#117_v1.docx` **단 1개**
   - RAN4#107 `/Reports/`에 `Draft_MeetingReport_*.docx`만, Final 부재
2. **MD5 검증**: 우리 시스템의 `Final_Report_RAN4-117.docx`와 3GPP `Skeleton Report_RAN4#117_v1.docx` MD5 동일 (bcaf866360...)
3. **content 분석**: 18 회의 모두 "Decision: ... not treated" 압도적, "agreed/noted/approved/endorsed" 0건

### 3.4 시스템 처리
1. **Neo4j Meeting 노드 태깅**: `_chairman_report_status='draft'` (18 회의)
2. **Phase-10 RAN4 CQ-K3 조건부 PASS**: draft 회의는 N/A 처리
   ```text
   if m._chairman_report_status == 'draft':
       return PASS, detail="N/A: 3GPP did not publish finalized chairman report"
   ```
3. **Final 회의 (정상 마감)**: `_chairman_report_status='final'` 태깅 (37 회의)

### 3.5 최종 보고서 발행 후 갱신 절차
- 공식 FTP `/Reports/` 또는 `/Report/`에서 새 보고서를 확인하고 원본을 보존한다.
- 해당 회의의 보고서를 다시 파싱·적재한 뒤 결의와 원문을 대조한다.
- 대조 결과에 따라 Meeting의 보고서 상태를 갱신하고 Phase-10 검증을 실행한다.

이 절은 유지보수 절차다. 앞서 제안한 별도 watchdog의 자동 실행은 현행 Phase-10 처리 경로에서 확인하지 못했다.

---

## 4. 자기참조 등재 문서 (11건)

### 4.1 결함 유형
3GPP가 발행한 TDoc_List 에서 한 문서가 **자기 자신을** revision 원본 / revision 결과 /
Original LS 로 등재한 경우. 문서가 자기 자신의 개정본이라는 진술은 성립하지 않지만,
원본이 그렇게 발행돼 있으므로 재다운로드·재파싱해도 동일하다. 우리 파서는 원본을 그대로
옮기며, KG 에는 자기참조 관계(self-loop)로 나타난다.

### 4.2 해당 문서와 원본 근거

| WG | TDoc | 회의 | 원본 TDoc_List 의 자기참조 컬럼 | KG self-loop 엣지 |
|----|------|------|------|------|
| RAN1 | R1-2106341 | RAN1#105-e | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN2 | R2-1806413 | RAN2#101bis | `Original LS` | `ORIGINAL_LS` (1) |
| RAN2 | R2-2302049 | RAN2#121 | `Original LS` | `ORIGINAL_LS` (1) |
| RAN4 | R4-1811916 | RAN4#88 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-1915604 | RAN4#93 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-1915869 | RAN4#93 | `Is revision of` (`Revised to` 는 자기 + R4-1915915) | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2114749 | RAN4#100-e | `Is revision of` (`Revised to` 는 자기 + R4-2115049) | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2115019 | RAN4#100-e | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2115045 | RAN4#100-e | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2220446 | RAN4#105 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |
| RAN4 | R4-2314484 | RAN4#108 | `Is revision of`, `Revised to` | `IS_REVISION_OF`, `REVISED_TO` (2) |

RAN3·RAN5 는 0건. 11건 모두 `ontology/input/tsg/RAN/formal/meetings/{WG}/TDoc_List/` 의 원본
xlsx 행에서 직접 확인했다 — 뒤에 덧붙인 3건(R2-1806413 · R4-1811916 · R4-2220446)도
`TDoc_List_Meeting_RAN2#101-Bis.xlsx` · `TDoc_List_TSGR4_88.xlsx` ·
`TDoc_List_TSGR4_105.xlsx` 의 해당 행을 직접 읽어 확인했다.

### 4.3 계수의 단위 — 엣지가 아니라 문서

`data_quality_self_loop` CQ 는 `MATCH (n)-[r]->(n) WITH count(r)` 로 **엣지**를 셌다.
그런데 결함의 단위는 **문서**다. 한 문서가 관계 컬럼 두 개를 자기 자신으로 채우면 엣지는
2, 하나만 채우면 1 이 되므로, 결함 문서가 하나도 늘지 않아도 상한을 넘을 수 있다.

이건 가정이 아니었다. 이 절은 "지금 얼려 둔 RAN4 의 6 은 재적재하면 6→12 로 움직인다"고
적어 두었고, 재적재 후 실측은 **16 엣지 / 8 문서**다. 예측한 12 는 그때 표에 있던 6 문서의
왕복 엣지였고, 나머지 4 는 표에 없던 두 문서(R4-1811916 · R4-2220446)가 같은 모양으로
들어온 것이다. 즉 엣지 수는 결함 문서 2 건의 증가를 엣지 10 개의 증가로
표시했다 — 이 값만으로는 변경된 결함 문서를 식별할 수 없다.

그래서 **단위를 문서로 바꿨다**: `WITH count(DISTINCT n)`. 이제 이 수는 위 4.2 표의 WG 별
행 수와 정확히 같다(RAN1 1 · RAN2 2 · RAN3 0 · RAN4 8 · RAN5 0). 이 수를 사람이 읽을
수 있는 목록과 대조할 수 있으므로, 상한을 넘으면 "표에 없는 문서가 생겼다"는 뜻이 되어 조사 대상을
바로 정할 수 있다. 단위 교정은 무엇을 결함으로 볼지를 바꾸지 않으므로 설계 변경이 아니다 —
같은 결함을 세는 두 가지 방식 중 목록과 대조되는 쪽을 골랐을 뿐이다.

### 4.4 시스템 처리
관계를 지우지 않는다 — 지우면 KG 가 원본에 불충실해진다. baseline 은 실측치를 pin 하되,
그 수가 무엇인지는 위 4.2 표에 명시되어 있다.

---

## 5. 보고서 상태와 CQ 판정 범위

보고서 상태는 확인한 원본 파일과 FTP 경로를 근거로 기록한다. `not treated`라는 원문은 해당 항목의 처리 상태로 보존하며, 승인 결의로 바꾸어 해석하지 않는다.

RAN4 Phase-10 `post_validate.py`의 CQ-K3는 Meeting의 `_chairman_report_status='draft'`를 확인하면 `passed=True`와 N/A 설명을 함께 반환한다. 집계에 표시되는 PASS는 이 상태 처리의 결과이며, 최종 보고서의 결의 추출을 검증한 결과와 구분한다. 상태 태그가 없거나 최종 보고서 대상이면 일반 결의 수 검사를 적용한다. 아래 표와 검증 기록도 이 조건으로 읽는다.

---

## 6. 영향 받는 CQ

| CQ | 적용 범위 | draft 회의 처리 |
|----|----------|----------------|
| Phase-10 CQ-K3 (Resolution 수) | Phase-10 incremental | draft → N/A (`passed=True`) |
| 다른 Phase의 Resolution 관련 CQ | Phase-2 CQ들 | 영향 없음 (final 회의 위주 검증) |

---

## 7. 검증

기존 기록에 남은 RAN4#117 `post_validate` 재실행 결과다. 이 문체 수정에서 서비스를 다시 실행한 결과와 구분한다.
- BEFORE: 12/13 PASS, CQ-K3 FAIL
- AFTER: **13/13 PASS** (CQ-K3 PASS with N/A note)
- 회귀 0건
