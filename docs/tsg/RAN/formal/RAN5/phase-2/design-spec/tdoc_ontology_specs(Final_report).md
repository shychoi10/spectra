# Phase-2: Final Report 결론·논의 온톨로지

본문·문맥·수식 예시는 필드 구조를 설명하는 자리표시자 또는 합성 값입니다. 실제 원문과 파싱 결과는 각 사용자 PC에서 생성합니다. 과거 구축 집계는 해당 절의 기록 범위를 따릅니다.

Final Report의 결론·논의·표·그림을 Phase-1 그래프에 연결하는 설계 문서다. 실행 절차는 [Phase-2 안내](../README.md)를 따른다. 본문의 구조 관측과 Appendix 수치는 기록 당시 입력에 대응하며, 새 환경에서는 선택한 회의 범위로 파싱·적재·CQ를 실행해 확인한다. CQ는 설계 목표와 실제 검증 결과를 구분한다.

## Step 1: Domain과 Scope 정의

> 방법 적용 요약: 대상 분야와 사용 목적, 답할 질문, 사용자와 유지관리자를 먼저 정합니다.

참고 방법: [Ontology Development 101 (Noy·McGuinness)](https://protege.stanford.edu/publications/ontology_development/ontology101.pdf). 아래 설계 요약은 이 방법을 제품 데이터 모델에 적용한 절차를 설명합니다.

---

## 1. 기본 질문에 대한 답변

### 1.1 What is the domain?

**3GPP RAN5 Final Report 본문에 기록된 Resolution(결의) 정보**

검토한 RAN5 Final Report는 **Resolution 텍스트 블록**(`Conclusion:`)과 **Decision 패턴**(`Decision:\tThe document was agreed.`)이 공존하는 구조를 가진다. 단, 다른 WG와 달리 `Agreement:` 헤딩이 사실상 존재하지 않으며, `Working Assumption:` 또한 없다.

- Conclusion: 기술적 결론 원문 — Phase-2 핵심 추출 대상 ([P2-V01])
- Decision: 문서 단위 처리 결과 — Phase-1 status와 중복이므로 Phase-2 Scope 밖
- Agreement: 사실상 없음 → **제외**
- Working Assumption: 없음 → **제외**
- Discussion: TDoc 논의 맥락 텍스트 → Tdoc 속성 확장으로 처리 ([P2-V05])
- 독립 Moderator 역할·구조화 Summary: 추출 대상 없음 → **제외**

### 1.2 For what are we going to use the ontology?

**Phase-1 Tdoc 중심 온톨로지를 확장**하여 다음을 지원:

- 회의 결과 분석 — 무엇이 합의/결론되었는가
- 기술 채택 검토 — 결론·기고·관련 규격을 연결해 반영 근거 확인
- 회사별 기여도 파악 — 누가 표준화에 기여했는가

### 1.3 Who will use and maintain the ontology?

| 사용자 | 핵심 니즈 |
| --- | --- |
| **전략/기획** | 회의 결과 파악, 기술 트렌드 분석, 경쟁사 동향 |
| **IP/특허** | 기고의 표준 반영 여부, 기여 증거 확보 |

### 1.4 데이터 소스

| Phase | 데이터 소스 | 비고 |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | 구축 완료 |
| **Phase-2** | **Final Report 본문 (Word)** | Annex 제외 |

- 대상: RAN5#76 ~ RAN5#112 Final Report
- 파일: Final Report DOCX
- bis/-e suffix 없음 (순번만)

### 1.5 전제 조건

> 본 온톨로지는 Phase-1 Tdoc 온톨로지의 확장이다.
>
> Phase-1에서 정의된 클래스 및 관계를 재사용하며, 구체적인 재사용 범위는 Step 2에서 검토한다.
>

### 1.6 RAN5 Final Report 구조 특성 (전수 스캔 결과)

| 항목 | **RAN5** | 근거 |
| --- | --- | --- |
| **Resolution 구조** | **Conclusion만** (Agreement/WA 없음) | 전수 스캔 |
| **Resolution 건수** | [P2-V01] | 실측치 |
| **Decision 패턴** | 존재 | Phase-1 status 중복 → 제외 |
| **Discussion 텍스트** | [P2-V05] (50자 초과) | Tdoc 속성 확장 |
| **Moderator** | **독립 역할·구조화 Summary 제외** | 37건 점검에서 해당 구조 0건. 단어가 나온 516개 단락(22건)은 Tdoc 항목 아래 토론 요약 |
| **FL Summary** | **없음** | |
| **SessionNotes** | **없음 (제외)** | |
| **Embedded Equation** | **없음** | |
| **Embedded Figure** | 표지 구간 · 부록 밖 본문 그림 단위로 식별 | 포함 ([P2-V07]) |
| **Embedded Table** | 존재 | 포함 |
| **Heading 스타일** | **Heading 1~8 + TOC1~8** | 별도 35건 스타일 점검에서 커스텀 0건. 37건 파싱 집계와 점검 범위를 구분 |
| **TDoc 참조 패턴** | **R5-NNNNNN (6자리)** | |
| **bis 미팅** | **없음** (-e suffix 없음) | |
| **빈 파일** | **없음** | |
| **Final Report 수** | 검토 당시 RAN5#76~#112, 37건 (순번만) | |

### 1.7 RAN5 Phase-2 Discussion과 Conclusion의 관계

RAN5 Final Report에서 **Discussion과 Conclusion은 서로 다른 레벨의 정보**이다:

```
[TDoc] R5-241234 CB:#6_UEConTest (discussion)
  Decision:	The document was agreed.   ← TDoc 단위 처리 결과 (Phase-1 status)
  (Discussion text block)              ← 논의 맥락 텍스트 ([P2-V05])
  Conclusion: <결론 본문>             ← 기술적 결론 원문 ([P2-V01])
```

- **Discussion**: TDoc 논의 맥락. 50자를 넘는 텍스트 ([P2-V05]). Tdoc 속성(`discussionText`)으로 확장
- **Conclusion**: 기술적 결론. 독립 Resolution 객체로 모델링
- **Decision**: Phase-1 status와 1:1 대응. Phase-2 추출 대상 아님
- RAN5 Final Report는 Agreement 헤딩이 없는 구조 → Conclusion이 유일한 Resolution 하위 클래스

---

## 2. Competency Questions

여기서는 설계 질문을 정의한다. 기고와 결론의 연결은 `references`와 `aboutTdoc`을 질문에 맞게 조회하고, 실제 규격 반영 여부는 관련 원문을 대조한다.

> 방법 적용 요약: 구축할 지식으로 답할 질문을 작성해 온톨로지의 범위를 정합니다.

---

### CQ1. Resolution 조회

| # | Competency Question |
| --- | --- |
| 1-1 | 특정 회의에서 도출된 Conclusion 목록은? |
| 1-2 | 특정 Agenda Item에서의 Resolution(Conclusion) 목록은? |
| 1-3 | 특정 Release 관련 Resolution 목록은? |
| 1-4 | 특정 Spec을 변경하는 Resolution 목록은? |
| 1-5 | 특정 Work Item의 Resolution 목록은? |
| 1-6 | Resolution이 가장 많은 Agenda Item Top N은? |

> Agreement 0건/Working Assumption 0건이므로 Agreement 조회, WA 조회 CQ는 **제외**. CQ 번호는 Conclusion 기준으로 정렬.

---

### CQ2. Tdoc ↔ Resolution 추적

| # | Competency Question |
| --- | --- |
| 2-1 | 특정 Tdoc이 어떤 Resolution으로 이어졌나? |
| 2-2 | 특정 Resolution이 참조한 Tdoc 목록은? |
| 2-3 | Comeback 결정된 Tdoc 목록은? |
| 2-4 | 특정 Tdoc이 어떤 Spec에 반영됐나? |

---

### CQ3. 회사별 기여도

| # | Competency Question |
| --- | --- |
| 3-1 | 특정 회사 Tdoc이 Resolution으로 이어진 비율은? |
| 3-2 | 특정 기술(Work Item)에서 회사별 Resolution 기여도는? |
| 3-3 | 특정 Spec의 주요 contributor 순위는? |
| 3-4 | 두 회사 간 기여도 비교는? |

---

### CQ4. 역할 (Moderator) — **제외**

| # | Competency Question | 제외 이유 |
| --- | --- | --- |
| 4-1 | 특정 Agenda Item의 Moderator는 누구(어느 회사)인가? | 독립 Moderator 역할·구조화 Summary 0건 |
| 4-2 | 특정 회사가 Moderator를 맡은 Agenda Item 목록은? | 독립 Moderator 역할·구조화 Summary 0건 |
| 4-3 | 특정 회사의 Moderator 담당 비율은? | 독립 Moderator 역할·구조화 Summary 0건 |

---

### CQ5. 후속 조치 — 제외

| # | Competency Question | 제외 이유 |
| --- | --- | --- |
| 5-1 | 특정 회의의 Action Item 목록은? | Annex 필요 |
| 5-2 | 특정 회의에서 승인된 CR 목록은? | Annex 필요 |
| 5-3 | 특정 회의에서 처리된 LS 목록은? | Annex 필요 |

---

### CQ6. 트렌드/비교

| # | Competency Question |
| --- | --- |
| 6-1 | 특정 기술(Work Item)의 Resolution 수 추이는? |
| 6-2 | 특정 회사의 기여율 변화는? |

---

### CQ 결과 규칙

### 정렬 기준 (Default Sort Order)

| CQ 그룹 | Primary Sort | Secondary Sort | 구현 속성 |
| --- | --- | --- | --- |
| CQ1. Resolution 조회 | Meeting 번호 DESC | Agenda 번호 ASC, Sequence ASC | `meetingNumberInt DESC` |
| CQ2. Tdoc ↔ Resolution | Meeting 번호 DESC | Sequence ASC | `meetingNumberInt DESC` |
| CQ3. 회사별 기여도 | Count DESC | Company 이름 ASC | `count DESC` |
| CQ6. 트렌드/비교 | Meeting 번호 DESC (최신 먼저) | Meeting 이름 DESC | `meetingNumberInt DESC` |

최신 우선 원칙: 오래된 순서를 요청한 경우를 제외하고 CQ6을 포함해 회의 번호를 내림차순으로 정렬한다.

### 결과 개수 (Default Limit)

| CQ 유형 | 기본값 | 적용 CQ |
| --- | --- | --- |
| 목록 조회 | 10 | CQ1-1~1-5, CQ2 |
| Top N 조회 | 10 | CQ1-6, CQ3 |
| 트렌드 조회 | 전체 | CQ6 |

---

## 3. Scope 정의

### 3.1 포함 (In Scope)

| 구분 | 포함 대상 | 비고 |
| --- | --- | --- |
| **Resolution** | Conclusion | CQ1~3, CQ6 |
| **Discussion** | TDoc 논의 맥락 텍스트 | Tdoc 속성(`discussionText`)으로 확장 |
| **Embedded Content** | Table·Figure | Resolution 본문의 표와 그림. 그림의 추출 조건·관측 수량은 §4.3과 Appendix A 참조 |
| **데이터 소스** | Final Report 본문 | Annex 제외 |

### 3.2 제외 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| `Agreement:` 텍스트 블록 | 사실상 없음. Resolution으로 취급 불가 |
| `Working Assumption:` | 데이터 없음 |
| `Decision:` 패턴 | Phase-1 status와 중복. Resolution이 아닌 문서 처리 결과 |
| Summary (Moderator) | 독립 Moderator 역할·구조화 Summary 패턴 없음. 구조화 패턴 없음 |
| SessionNotes (Chair) | 없음 |
| Rapporteur | 구조화 어려움 |
| Annex (B, C, D, E, F) | 본문만 파싱 원칙 |
| Chart/Equation | Chart 는 차트 추출기가 없어 Figure 로 남긴다. Equation 은 없음 |
| contentWithEquations | 수식 없음 |
| CQ4 (역할) | 독립 Moderator 역할·구조화 Summary 패턴 없음 |
| CQ5 (후속 조치) | Annex 의존 |

### 3.3 용어 구분

| 용어 | 정의 | 비고 |
| --- | --- | --- |
| **Conclusion** | `Conclusion:` 시작 텍스트 블록 | 온톨로지 추출 대상 ([P2-V01]) |
| **Discussion** | TDoc 논의 블록의 텍스트 | Tdoc 속성 확장 대상 ([P2-V05]) |
| **Decision** | `Decision:\tThe document was ...` 한 줄 패턴 | Phase-1 status 대응. 추출 대상 아님 |

---

## 4. CQ 요약

| CQ 그룹 | 상태 |
| --- | --- |
| CQ1. Resolution 조회 | ✅ 포함 |
| CQ2. Tdoc ↔ Resolution 추적 | ✅ 포함 |
| CQ3. 회사별 기여도 | ✅ 포함 |
| CQ4. 역할 (Moderator) | ❌ 제외 (독립 Moderator 역할·구조화 Summary 0건) |
| CQ5. 후속 조치 | ❌ 제외 (Annex 의존) |
| CQ6. 트렌드/비교 | ✅ 포함 |

> CQ 개수 및 분포는 §3 CQ 목록 참조.

---

## Step 2: 기존 온톨로지 재사용 검토

> 방법 적용 요약: 기존 온톨로지에서 재사용할 개념과 이 프로젝트에서 확장할 부분을 검토합니다.

---

## 1. 재사용 검토 대상

### 1.1 Phase-1 온톨로지

| 항목 | 내용 |
| --- | --- |
| 도메인 | 3GPP RAN5 Tdoc 메타데이터 |
| 데이터 소스 | Tdoc_list (Excel) |

### 1.2 외부 표준 온톨로지

| 온톨로지 | 용도 |
| --- | --- |
| Dublin Core | 문서 메타데이터 (title, identifier, date) |
| FOAF | 조직/사람 (Organization, Person) |

---

## 2. Phase-1 클래스 재사용 검토

### 2.1 CQ 기반 필요성 분석

| Phase-1 클래스 | 관련 CQ | 필요성 |
| --- | --- | --- |
| **Tdoc** | CQ2 (Tdoc ↔ Resolution 추적) | ✅ 필수 |
| **Meeting** | CQ1 (특정 회의의 Resolution) | ✅ 필수 |
| **AgendaItem** | CQ1-2 (Agenda별 Resolution) | ✅ 필수 |
| **Company** | CQ3 (기여도) | ✅ 필수 |
| **Release** | CQ1-3 (Release별 Resolution) | ✅ 필수 |
| **Spec** | CQ1-4, CQ3-3 (Spec별 Resolution) | ✅ 필수 |
| **WorkItem** | CQ1-5, CQ3-2 (WI별 Resolution) | ✅ 필수 |
| CR | (Spec 연결 시 간접 사용) | ⚠️ 간접 |
| LS | — | ❌ 불필요 |
| Contact | — | ❌ 불필요 |
| WorkingGroup | — | ❌ 불필요 |

### 2.2 재사용 클래스 결정

| 구분 | 클래스 |
| --- | --- |
| **필수** | Tdoc, Meeting, AgendaItem, Company, Release, Spec, WorkItem |
| **간접** | CR (Tdoc 하위 클래스 유지) |
| **불필요** | LS, Contact, WorkingGroup |

---

## 3. Phase-1 관계 재사용 검토

| 구분 | 관계 | 관련 CQ |
| --- | --- | --- |
| **필수** | submittedBy, belongsTo, presentedAt, targetRelease, relatedTo, modifies | CQ1~3, CQ6 |
| **간접** | isRevisionOf, revisedTo | 유지 |
| **불필요** | hasContact, sentTo, ccTo, originalLS, originatedFrom, replyTo, replyIn | Phase-2에서 직접 사용 안 함 |

---

## 4. 외부 온톨로지 재사용

| 온톨로지 | Phase-1 용도 | Phase-2 결정 |
| --- | --- | --- |
| Dublin Core | Tdoc title, identifier | ✅ 유지 |
| FOAF | Company, Contact | ✅ 유지 |
| 추가 온톨로지 | — | ❌ 불필요 |

---

## 5. 요약

| 구분 | 대상 |
| --- | --- |
| **Phase-1 클래스** | Tdoc, Meeting, AgendaItem, Company, Release, Spec, WorkItem |
| **Phase-1 관계** | submittedBy, belongsTo, presentedAt, targetRelease, relatedTo, modifies |
| **외부 온톨로지** | Dublin Core, FOAF |

---

## Step 3: 중요 용어 나열

> 방법 적용 요약: 표현할 개념과 설명에 필요한 용어를 모은 뒤 클래스와 속성 후보를 구분합니다.

---

## 1. Step 3 목적

- 도메인에서 나오는 **명사, 동사를 나열**
- 아직 **클래스/속성 구분 없이** 후보 용어로 정리
- Final Report 본문에서 **실제로 추출 가능한지** 확인

---

## 2. 데이터 소스

| 항목 | 내용 |
| --- | --- |
| 대상 | RAN5 Final Report |
| 형식 | Word 문서 (.docx) |
| 범위 | 본문만 (Annex 제외) |

---

## 3. 용어 나열

### 3.1 Resolution 관련

| 용어 | 여러 인스턴스? | 독립 객체? | 클래스 여부 | RAN5 건수 |
| --- | --- | --- | --- | --- |
| **Conclusion** | ✅ | ✅ | ✅ 클래스 | [P2-V01] |

**제외 대상 (전수 스캔 근거):**
- Agreement: 사실상 없음 → **제외**
- Working Assumption: 없음 → **제외**

### 3.2 Role 관련 — **제외**

> RAN5 Final Report 전수 스캔 결과:
>
> - **Moderator**: 단어가 나온 단락 516개(22건)는 Tdoc 항목 아래 토론 요약이며, 독립 역할·구조화 Summary 패턴은 없음
> - Rapporteur: 구조화 어려움 → 제외
> - FL Summary: 없음, Ad-hoc Chair: 없음 → 제외
>
> 위 구조화 역할 추출 범위에 따라 Role 관련 클래스/속성은 제외한다.

### 3.3 Discussion 관련 — **RAN5 고유**

| 용어 | 여러 인스턴스? | 독립 객체? | 클래스 여부 | RAN5 건수 |
| --- | --- | --- | --- | --- |
| **Discussion** | ✅ | ❌ (Tdoc 속성) | ❌ 속성 | [P2-V05] |

> Discussion 텍스트는 TDoc 논의 맥락으로, 독립 객체가 아니라 **Tdoc의 속성(`discussionText`)**으로 모델링.
> 50자를 넘는 텍스트만 저장.

### 3.4 Relationship 관련

| 용어 | 의미 | 관련 CQ |
| --- | --- | --- |
| **references** | Resolution이 Tdoc을 참조 | CQ2-1, CQ2-2 |
| **madeAt** | Resolution이 Meeting에서 도출 | CQ1-1 |
| **resolutionBelongsTo** | Resolution이 AgendaItem에 속함 | CQ1-2 |
| **hasTable** | Resolution이 Table을 참조 | — |
| **containedIn** | Table · Figure 가 Meeting 에 포함 | - |
| **hasFigure** | Resolution 본문 범위 안에 Figure 가 놓임 | - |

*hasChart 미정의: Chart 는 RAN5 에 차트 추출기가 없어 차트 단위를 Figure 로 남기므로 따로 두지 않고, Equation 은 OMML · OLE 수식이 없어 두지 않는다*

### 3.5 Property 관련

| 용어 | 의미 | 관련 CQ |
| --- | --- | --- |
| **content** | Resolution 본문 텍스트 | CQ2-3 |
| **resolutionId** | Resolution 고유 식별자 | 전체 |
| **sequence** | 같은 Agenda 내 순서 | CQ1 |
| **hasConsensus** | 합의 수준 표시 | — |
| **note** | 부가 설명 | — |
| **hasFFS** | "For Further Study" 포함 여부 | — |
| **hasTBD** | "To Be Determined" 포함 여부 | — |
| **discussionText** | TDoc 논의 맥락 텍스트 | — |

*`discussionText`: RAN5 Final Report의 Discussion 텍스트(50자 초과, [P2-V05])를 TDoc 속성으로 확장*

### 3.6 Embedded Content 관련

| 용어 | 패턴 | 비고 |
| --- | --- | --- |
| **Table** | 보고서 내 테이블 | [P2-V02] (캡션+구조 기반 식별) |
| **Figure** | 보고서 본문 그림 (캡션 경로 + 캡션 없는 그림 단위) | [P2-V07] |

*Chart · Equation 클래스 미정의: Chart 는 RAN5 에 차트 추출기가 없어 차트 단위를 Figure 로 남기므로 따로 두지 않고, Equation 은 OMML · OLE 수식이 없어 두지 않는다*

---

## 4. CQ별 필요 용어 매핑

| CQ | 필요 용어 |
| --- | --- |
| CQ1-1 | Conclusion, madeAt |
| CQ1-2 | Resolution, resolutionBelongsTo |
| CQ1-3~1-5 | Resolution, references → Phase-1 Tdoc/Release/Spec/WorkItem |
| CQ1-6 | Resolution, resolutionBelongsTo |
| CQ2-1~2-4 | Resolution, references, content |
| CQ3-1~3-4 | Resolution, references → Phase-1 Tdoc/Company/WorkItem/Spec |
| CQ6-1~6-2 | CQ1, CQ3 용어 + madeAt |

---

## 5. 요약

### 5.1 용어 목록

| 카테고리 | 용어 |
| --- | --- |
| **Resolution** | Conclusion |
| **Discussion** | discussionText (Tdoc 속성) |
| **Relationship** | references, madeAt, resolutionBelongsTo, hasTable, hasFigure, containedIn |
| **Property** | content, resolutionId, sequence, hasConsensus, note, hasFFS, hasTBD, discussionText |
| **Embedded Content** | Table, Figure |

### 5.2 RAN5 포함/제외 결정 요약

| 구분 | RAN5 | 근거 |
| --- | --- | --- |
| **Agreement** | ❌ **제외** | 사실상 없음 |
| **Working Assumption** | ❌ **제외** | 없음 |
| **discussionText** | ✅ **추가** | [P2-V05] |
| CQ4 (역할) | ❌ 제외 | 독립 Moderator 역할·구조화 Summary 패턴 없음 |
| CQ5 (후속 조치) | ❌ 제외 | Annex 의존 |
| Figure | ✅ 포함 | RAN1 · RAN2 · RAN4 와 같은 그림 규칙 (Step 4 §4.3 의 주의, [P2-V07]) |

### 5.3 검증

| 검증 항목 | 결과 |
| --- | --- |
| CQ에 필요한 용어가 정의되었는가? | 정의 목록을 대조함. 실제 조회는 연결된 입력 범위에서 검증 |
| 모든 용어가 Step 1 Scope 내? | ✅ |
| Final Report에서 추출 가능? | ✅ |
| Step 2 직접 정의 목록과 일치? | ✅ |

---

## Step 4: 클래스와 계층 구조 정의

> 방법 적용 요약: 클래스와 상하위 관계를 정하고, 각 하위 개념이 상위 개념에 포함되는지 확인합니다.

---

## 1. Step 4 목적

- Step 3에서 나열한 용어 중 **클래스를 확정**
- **is-a (상속) 관계**로 계층 구조 정의
- 속성(Property) 정의는 Step 5에서 진행

---

## 2. 클래스 판단 기준

> 방법 적용 요약: 독립된 대상을 표현하는 개념은 클래스로, 대상의 특성은 속성으로 구분합니다.

| 질문 | 클래스 여부 |
| --- | --- |
| 여러 개의 인스턴스를 가질 수 있는가? | ✅ 클래스 |
| 독립적으로 존재하는 객체인가? | ✅ 클래스 |
| 다른 객체의 속성/값인가? | ❌ Property |

### 하위 클래스 조건

| 조건 | 설명 |
| --- | --- |
| 추가 속성 | 상위 클래스에 없는 속성이 있음 |
| 다른 관계 | 다른 관계에 참여함 |
| 다른 제약조건 | 속성의 제약이 다름 |

---

## 3. Step 3 용어 → 클래스 판단

### 3.1 Resolution 관련 용어

| 용어 | 여러 인스턴스? | 독립 객체? | 클래스 여부 |
| --- | --- | --- | --- |
| **Conclusion** | ✅ | ✅ | ✅ 클래스 |

→ Conclusion만으로도 "회의에서 도출된 결의"라는 일반 개념 → **상위 클래스 Resolution** 유지 (WG 간 일관성)

**제외 대상 (Step 1 §1.6 근거):**
- Agreement: 사실상 없음 → **제외**
- Working Assumption: 없음 → **제외**

### 3.2 Role 관련 용어 — **제외**

> 독립 Moderator 역할·구조화 Summary 패턴 없음. Summary 클래스 불필요.

### 3.3 Discussion 관련 — **속성 확장 (클래스 아님)**

> Discussion 텍스트는 TDoc 논의 맥락으로, 독립 객체가 아니라 **Tdoc의 속성(`discussionText`)**으로 모델링.
> 클래스가 아닌 Data Property로 처리 (Step 5에서 정의).

### 3.4 기타 용어

| 용어 | 판단 |
| --- | --- |
| references, madeAt, resolutionBelongsTo, hasTable, hasFigure, containedIn | ❌ 관계 (Step 5) |
| content, resolutionId, sequence, sessionContext, note, hasFFS, hasTBD, hasConsensus | ❌ 속성 (Step 5) |

---

## 4. Phase-2 신규 클래스

### 4.1 Resolution 계층

| 클래스 | 정의 | 인스턴스 수 |
| --- | --- | --- |
| **Resolution** (abstract) | 회의에서 도출된 기술적 결의 | - |
| **└─ Conclusion** | 논의 결론 | [P2-V01] |

**Resolution을 상위 클래스로 유지하는 이유**:

- 상위 클래스 Resolution 유지 시 "Resolution" 통합 조회 쿼리 패턴 재사용 가능
- RAN5에서 Conclusion만 존재하더라도 상위 클래스 유지가 cross-WG 쿼리에 유리

> Agreement(사실상 없음→제외), WorkingAssumption(없음→제외)으로 Conclusion만 남음.

### 4.2 Tdoc 확장 클래스 — 해당 없음

> 독립 Moderator 역할·구조화 Summary 패턴 없음이므로 Summary 클래스 불필요.
> 단, Tdoc에 `discussionText` 속성이 추가됨 (Step 5에서 정의).

### 4.3 Embedded Content 클래스

| 클래스 | 정의 | Graph DB 저장 | 별도 저장소 |
| --- | --- | --- | --- |
| **Table** | 문서 내 삽입된 테이블 | ID, caption, filePath | 원본 HTML |
| **Figure** | 문서 내 삽입된 그림 | ID, caption, filePath, moreFilePaths(선택), figureNumber | 추출한 미디어·XML 파일 |

**Table · Figure 를 클래스로 정의하는 이유**:

- 여러 인스턴스를 가지며 Resolution과 참조 관계를 가짐
- 기술적 Table 대상 (포맷팅용 제외). RF 적합성 시험, 성능 검증 결과 등 기술적 테이블 ([P2-V02])
- 캡션 유무와 무관하게 Resolution 본문에 포함된 실질적 콘텐츠를 추출하며, 식별 기준은 Step 7에서 정의

**Figure 추출 규칙**

- 캡션(`Figure X:` 정의 문단 바로 앞 그림)과 공용 `docx_figures.report_units`의 캡션 없는 그림 단위를 함께 읽는다. 그림 크기 하한은 두지 않는다.
- 표지 구간(`docx_figures.cover_end` 앞, 3GPP 로고)과 부록 시작 블록 이후는 제외한다.
- 별도 차트 추출기가 없는 RAN5에서는 차트 단위도 Figure로 보존한다. 그림 단위의 각 부품을 파일로 저장하고, 부품 없이 도형만 있는 단위는 XML을 `.xml` 파일로 저장한다.
- 캡션이 있는 Figure는 기존 `filePath`와 ID를 유지하며, 같은 그림의 추가 부품을 선택 속성 `moreFilePaths`에 기록한다. 캡션 없는 그림은 기존대로 부품별 Figure 항목을 생성한다. XML·미디어 파일의 보존과 독립적인 화면 렌더링은 구분한다.
- 구현: `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/figure_extractor.py`. 집계는 Appendix A [P2-V07]을 따른다.

**변경·관측 이력.** 초기의 최상위 `w:drawing` 및 50KB 하한 규칙은 OLE·VML 그림을 놓쳤다. 이후 공용 그림 판정 규칙을 적용했다. 당시 RAN5 보고서의 표지 뒤 그림은 모두 부록 시작 이후의 회의 일정 자료에 해당해 추출 결과가 0개였다. 이 수치는 당시 입력의 관측이며, 새 보고서는 같은 추출 규칙으로 확인한다.

> RAN5는 차트 단위를 Figure로 보존하며 별도 Chart 클래스로 생성하지 않는다. Equation 클래스가 없는 설계와 OMML·OLE 수식 0건이라는 당시 입력의 관측은 구분한다. 현재 수식 추출·표시 범위는 [Phase-2 안내](../README.md)를 따른다.

---

## 5. 전체 클래스 계층 다이어그램

```mermaid
classDiagram
  Resolution <|-- Conclusion
  Conclusion --> Tdoc : references / aboutTdoc
  Conclusion --> Meeting : madeAt
  Conclusion --> AgendaItem : resolutionBelongsTo
  Conclusion --> Table : hasTable
  Conclusion --> Figure : hasFigure
  Table --> Meeting : containedIn
  Figure --> Meeting : containedIn
  class Tdoc {
    discussionText
  }
```

Resolution·Conclusion·Table·Figure와 `Tdoc.discussionText`를 Phase-2에서 정의한다. Meeting·AgendaItem·Tdoc은 Phase-1을 재사용한다.

**RAN5 특징**: Agreement, WorkingAssumption 미정의. discussionText 속성 확장 추가.

---

## 6. 요약

### 6.1 Phase-2 신규 클래스

| 계층 | 클래스 |
| --- | --- |
| **Resolution 계층** | Resolution (abstract), Conclusion |
| **Embedded Content** | Table, Figure |

**총 신규: 4개**

### 6.2 클래스로 정의하지 않은 용어

| 용어 | 이유 | 처리 |
| --- | --- | --- |
| references, madeAt 등 | 관계 | Step 5 |
| content, note 등 | 속성 | Step 5 |
| Discussion | Tdoc 속성 | Step 5 (discussionText DP) |

### 6.3 RAN5 미정의 클래스와 근거

| 클래스 | **RAN5** | 근거 |
| --- | --- | --- |
| Agreement | **❌** | 사실상 없음 |
| WorkingAssumption | **❌** | 없음 |
| Summary | **❌** | 독립 Moderator 역할·구조화 Summary 패턴 없음 |
| SessionNotes | **❌** | 없음 |
| Chart | **❌** | 차트 추출기가 없어 차트 단위를 Figure 로 남긴다 (Step 4 §4.3 의 주의) |

---

## Step 5: 속성(Slot) 정의

> 방법 적용 요약: 클래스별로 필요한 특성과 다른 대상에 대한 관계를 속성으로 정의합니다.

---

## 1. Step 5 목적

- Step 4에서 정의한 클래스의 **속성(Slot)** 정의
- **Data Property**: 클래스 인스턴스의 값 (String, Integer, Boolean 등)
- **Object Property**: 클래스 인스턴스 간의 관계
- 제약조건(Cardinality 등)은 Step 6에서 정의

---

## 2. 속성의 종류

| 종류 | 설명 | 예시 |
| --- | --- | --- |
| **Data Property** | 객체의 속성값 | content, hasFFS |
| **Object Property** | 다른 객체와의 관계 | references, madeAt |

---

## 3. Resolution 계층 속성

### 3.1 Resolution (추상 클래스)

하위 클래스(Conclusion)가 **공통으로 상속**하는 속성

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| resolutionId | String | Resolution 고유 식별자 (예: CON-98-8.1-001) |
| content | String | Resolution 본문 텍스트 |
| sequence | Integer | 같은 Agenda 내 순서 |
| sessionContext | String | 세션 정보 (예: "Thursday session", "Online") |
| note | String | 부가 설명 (Note: ...) |

> contentWithEquations 미정의: 수식 0건이므로 content만 사용 (Step 1 §1.6 근거)

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| references | Tdoc | Resolution이 참조하는 Tdoc |
| aboutTdoc | Tdoc | Conclusion 이 놓인 Tdoc 항목(그 결론이 다루는 Tdoc). RAN5 고유 |
| madeAt | Meeting | Resolution이 도출된 회의. Phase-1 Meeting의 `canonicalMeetingNumber`와 매칭 |
| resolutionBelongsTo | AgendaItem | Resolution이 속한 Agenda |
| hasTable | Table | Resolution이 참조하는 Table |
| hasFigure | Figure | Resolution 본문 범위 안에 놓인 Figure |

> hasChart 미정의: Chart 클래스 미정의

> 현행 [적재기](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py)는 `madeAt`에서 정규화한 canonical을 `Meeting.canonicalMeetingNumber`와 `MATCH`로 대조한다(Phase-1 `RAN5_86-e`와 Phase-2 `RAN5_86`처럼 생성 단계마다 다른 표기를 반영). 회의 노드는 Phase-1에서 제공하며 이 단계는 기존 회의에 관계를 연결한다.

### 3.2 Conclusion

Resolution 속성 상속 + 추가 속성

**추가 Data Property**

| Property | Type | Description |
| --- | --- | --- |
| hasConsensus | Boolean | 합의 도달 여부 |
| hasFFS | Boolean | "For Further Study" 포함 여부 |
| hasTBD | Boolean | "To Be Determined" 포함 여부 |

> RAN5는 Agreement 없이 Conclusion만 존재하므로, **hasConsensus/hasFFS/hasTBD 세 속성 모두 Conclusion에 통합 정의**.

---

## 4. Tdoc 속성 확장 (discussionText)

> RAN5 Final Report는 TDoc별 논의 맥락 텍스트(Discussion)가 존재 ([P2-V05]).
> 독립 클래스가 아닌 **Phase-1 Tdoc의 Data Property 확장**으로 처리.

**추가 Data Property**

| Property | Domain | Type | Description |
| --- | --- | --- | --- |
| discussionText | Tdoc | String | TDoc 논의 맥락 텍스트 (50자 초과, [P2-V05]) |

> Phase-1 Tdoc 클래스의 Data Property 확장.
> 빈 값/50자 이하는 저장하지 않음.

---

## 5. Embedded Content 클래스 속성

### 5.1 Table

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| tableId | String | Table 고유 식별자 (예: TBL-98-001) |
| caption | String | Table 캡션 텍스트 |
| filePath | String | 원본 테이블 파일 경로 (HTML) |
| tableNumber | String | 원본 Table 번호 (예: "Table 7.8-1") |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Table이 포함된 회의 |

### 5.2 Figure

**Data Property**

| Property | Type | Description |
| --- | --- | --- |
| figureId | String | Figure 고유 식별자 (패턴 `FIG-{meeting}-{seq}`) |
| caption | String | Figure 캡션 텍스트 |
| filePath | String | 추출한 대표 미디어·XML 파일 경로 |
| moreFilePaths | String 목록 (선택) | 같은 그림의 추가 부품 파일 경로 |
| figureNumber | String | 원본 Figure 번호 (예: "Figure 1") |

**Object Property**

| Property | Range | Description |
| --- | --- | --- |
| containedIn | Meeting | Figure가 포함된 회의 |

---

## 6. 전체 Object Property 목록 (Phase-2 신규)

| # | Property | Domain | Range | Description |
| --- | --- | --- | --- | --- |
| 1 | references | Resolution | Tdoc | Resolution이 참조하는 Tdoc |
| 2 | madeAt | Resolution | Meeting | Resolution이 도출된 회의 |
| 3 | resolutionBelongsTo | Resolution | AgendaItem | Resolution이 속한 Agenda |
| 4 | hasResolutions | AgendaItem | Resolution | Agenda에 속한 Resolution (역관계) |
| 5 | hasTable | Resolution | Table | Resolution이 참조하는 Table |
| 6 | containedIn | Table, Figure | Meeting | Table · Figure 가 포함된 회의 |
| 7 | aboutTdoc | Conclusion | Tdoc | Conclusion 이 놓인 Tdoc 항목 (RAN5 고유) |
| 8 | hasFigure | Resolution | Figure | Resolution 본문 범위 안에 놓인 Figure |

**총 신규 OP: 8개**

> 미정의 OP: moderatedBy (독립 Moderator 역할·구조화 Summary 패턴 없음), chairedBy, hasChart, promotedTo — 해당 클래스/데이터 부재

---

## 7. 전체 Data Property 목록 (Phase-2 신규)

| # | Property | Domain | Type | Description |
| --- | --- | --- | --- | --- |
| 1 | resolutionId | Resolution | String | Resolution 고유 식별자 |
| 2 | content | Resolution | String | Resolution 본문 텍스트 |
| 3 | sequence | Resolution | Integer | 같은 Agenda 내 순서 |
| 4 | sessionContext | Resolution | String | 세션 정보 |
| 5 | note | Resolution | String | 부가 설명 |
| 6 | hasConsensus | Conclusion | Boolean | 합의 도달 여부 |
| 7 | hasFFS | Conclusion | Boolean | FFS 포함 여부 |
| 8 | hasTBD | Conclusion | Boolean | TBD 포함 여부 |
| 9 | discussionText | Tdoc | String | TDoc 논의 맥락 텍스트 |
| 10 | tableId | Table | String | Table 고유 식별자 |
| 11 | caption | Table, Figure | String | 캡션 텍스트 |
| 12 | filePath | Table, Figure | String | 원본 파일 경로 |
| 13 | tableNumber | Table | String | 원본 Table 번호 |
| 14 | figureId | Figure | String | Figure 고유 식별자 |
| 15 | figureNumber | Figure | String | 원본 Figure 번호 |

**총 신규 DP: 15개**

> Conclusion에 hasFFS/hasTBD 통합, discussionText 추가.
> 미정의 DP: contentWithEquations, roundNumber, summaryType, Chart/equation 관련 속성 — 해당 클래스/데이터 부재

---

## 8. CQ 답변 가능성 검증

| CQ | 필요 속성 | 정의 여부 |
| --- | --- | --- |
| CQ1-1 | madeAt, Conclusion | ✅ |
| CQ1-2 | resolutionBelongsTo | ✅ |
| CQ1-3 | references → Tdoc → targetRelease (Phase-1) | ✅ |
| CQ1-4 | references → Tdoc → modifies (Phase-1) | ✅ |
| CQ1-5 | references → Tdoc → relatedTo (Phase-1) | ✅ |
| CQ1-6 | resolutionBelongsTo | ✅ |
| CQ2-1~2-2 | references | ✅ |
| CQ2-3 | content | ✅ |
| CQ2-4 | references → Tdoc → modifies (Phase-1) | ✅ |
| CQ3-1~3-4 | references → Tdoc → submittedBy (Phase-1) | ✅ |
| CQ6-1~6-2 | madeAt (시계열) + CQ1/CQ3 속성 | ✅ |

16개 설계 CQ에 필요한 속성·연결 경로를 정의했다. 기여도·규격 반영 여부를 해석할 때는 결론과 TDoc의 연결 원문을 함께 확인한다.

---

## Step 6: 제약조건(Facet) 정의

> 방법 적용 요약: 속성의 값 형식, 허용 범위와 개수를 명시해 입력과 검증 규칙을 맞춥니다.

---

## 1. Step 6 목적

- Step 5에서 정의한 속성의 **제약조건(Facet)** 정의
- **Cardinality**: 속성값 개수 (0..1, 1, 0..*, 1..*)
- **필수 여부**: 인스턴스 생성 시 반드시 값이 필요한지
- **Functional**: 단일값만 허용하는지
- **Inverse**: 역관계가 있는지

---

## 2. Facet 종류

| Facet | 설명 | 예시 |
| --- | --- | --- |
| **Cardinality** | 속성값 개수 | 0..1, 1, 0..*, 1..* |
| **Required** | 필수 여부 | ✅ / ❌ |
| **Functional** | 단일값만 허용 | ✅ (최대 1개) |
| **Inverse** | 역관계 | resolutionBelongsTo ↔ hasResolutions |

### Cardinality 표기법

| 표기 | 의미 | Required | Functional |
| --- | --- | --- | --- |
| 1 | 정확히 1개 | ✅ | ✅ |
| 0..1 | 0개 또는 1개 | ❌ | ✅ |
| 1..* | 1개 이상 | ✅ | ❌ |
| 0..* | 0개 이상 | ❌ | ❌ |

---

## 3. Data Property Facet

### 3.1 Resolution (추상 클래스)

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| resolutionId | String | 1 | ✅ | PK, 패턴: `{TYPE}-{meeting}-{agenda}-{seq}` |
| content | String | 1 | ✅ | Resolution 본문 텍스트 |
| sequence | Integer | 1 | ✅ | 같은 Agenda 내 순서. *Note: resolutionId에서 추출 가능 (예: CON-98-8.1-001의 001)* |
| sessionContext | String | 0..1 | ❌ | 세션 정보 (예: "Thursday session", "Online") |
| note | String | 0..1 | ❌ | 부가 설명 |

### 3.2 Conclusion

Resolution 상속 + 추가 속성

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| hasConsensus | Boolean | 0..1 | ❌ | 합의 도달 여부 |
| hasFFS | Boolean | 0..1 | ❌ | default: false |
| hasTBD | Boolean | 0..1 | ❌ | default: false |

> RAN5는 Agreement 없이 Conclusion만 존재하므로, **hasConsensus/hasFFS/hasTBD 세 속성 모두 Conclusion에 통합**.

### 3.3 Tdoc 속성 확장

| Property | Domain | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- | --- |
| discussionText | Tdoc | String | 0..1 | ❌ | TDoc 논의 맥락 텍스트. 50자 초과만 저장 |

> Phase-1 Tdoc 클래스에 Data Property 추가.

### 3.4 Table

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| tableId | String | 1 | ✅ | PK, 패턴: `TBL-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Table 캡션 (있는 경우만) |
| filePath | String | 1 | ✅ | 원본 HTML 파일 경로 |
| tableNumber | String | 0..1 | ❌ | 원본 Table 번호 |

### 3.5 Figure

| Property | Type | Cardinality | Required | Description |
| --- | --- | --- | --- | --- |
| figureId | String | 1 | ✅ | PK, 패턴: `FIG-{meeting}-{seq}` |
| caption | String | 0..1 | ❌ | Figure 캡션 (캡션 경로만) |
| filePath | String | 0..1 | ❌ | 원본 그림 파일 경로 (파일을 쓰지 않은 실행에서는 없음) |
| figureNumber | String | 0..1 | ❌ | 원본 Figure 번호 (캡션 경로만) |

---

## 4. Object Property Facet

### 4.1 Resolution 관계

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| references | Resolution | Tdoc | 0..* | ❌ | - |
| aboutTdoc | Conclusion | Tdoc | 0..1 | ✅ | - |
| madeAt | Resolution | Meeting | 1 | ✅ | - |
| resolutionBelongsTo | Resolution | AgendaItem | 1 | ✅ | hasResolutions |
| hasTable | Resolution | Table | 0..* | ❌ | - |
| hasFigure | Resolution | Figure | 0..* | ❌ | - |

> hasChart 미정의.
> madeAt Cardinality: 1. 각 결론은 출처 회의 하나에 연결한다.

### 4.2 AgendaItem 역관계 (Phase-1 확장)

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| hasResolutions | AgendaItem | Resolution | 0..* | ❌ | resolutionBelongsTo |

### 4.3 Summary 관계 — 해당 없음

> 독립 Moderator 역할·구조화 Summary 패턴 없음. Summary 클래스 없음. moderatedBy 관계 없음.

### 4.4 Embedded Content 관계

| Property | Domain | Range | Cardinality | Functional | Inverse |
| --- | --- | --- | --- | --- | --- |
| containedIn | Table, Figure | Meeting | 1 | ✅ | - |

---

## 5. 필수 속성 요약

### 5.1 필수 Data Property

| Class | Required Properties |
| --- | --- |
| Resolution | resolutionId, content, sequence |
| Conclusion | (상속) |
| Table | tableId, filePath |
| Figure | figureId |

### 5.2 필수 Object Property

| Class | Required Properties |
| --- | --- |
| Resolution | madeAt, resolutionBelongsTo |
| Table | containedIn |
| Figure | containedIn |

---

## 6. Functional Property 요약

단일값만 허용하는 Object Property:

| Property | Domain | Range | Description |
| --- | --- | --- | --- |
| madeAt | Resolution | Meeting | Resolution은 하나의 회의에서만 도출 |
| resolutionBelongsTo | Resolution | AgendaItem | Resolution은 하나의 Agenda에만 |
| containedIn | Table, Figure | Meeting | Table · Figure 는 하나의 회의에만 |

---

## 7. Inverse Property 요약

| Forward | Inverse | Description |
| --- | --- | --- |
| resolutionBelongsTo | hasResolutions | Resolution ↔ AgendaItem |

---

## Step 7: 인스턴스 생성 명세

> 방법 적용 요약: 클래스와 속성에 맞춰 개별 인스턴스를 만들고, 정의한 질문으로 결과를 검증합니다.

---

## 1. Step 7 목적

- Step 4에서 정의한 클래스의 **인스턴스 생성 규칙** 정의
- **ID 생성 규칙**: 인스턴스 식별자 패턴
- **데이터 소스 매핑**: Final Report → 속성값
- **예시 인스턴스**: 형식을 설명하는 합성 예시

---

## 2. 인스턴스 현황

| Phase | 데이터 소스 | 상태 |
| --- | --- | --- |
| Phase-1 | Tdoc_list (Excel) | ✅ 구현 완료 |
| **Phase-2** | **Final Report (Word)** | ✅ 구현 완료 |

---

## 3. ID 생성 규칙

### 3.1 ID 생성 원칙

| 원칙 | 설명 |
| --- | --- |
| 유일성 | 클래스 내에서 고유한 값 |
| 재현성 | 같은 입력·파서·추출 규칙으로 같은 ID를 생성. 규칙 변경 시 이전 ID와 정리 범위 대조 |
| 의미성 | 도메인 의미 반영 |
| 추적성 | 데이터 소스와 매핑 가능 |

### 3.2 Resolution 계층 ID

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| Conclusion | resolutionId | `CON-{meeting}-{agenda}-{seq}` | CON-98-8.1-001 |

> Agreement(AGR-), WorkingAssumption(WA-) ID 패턴 미정의 — 해당 클래스 없음. Conclusion만 존재.
> `{meeting}`은 Phase-1 `canonicalMeetingNumber`와 매칭되는 회의 번호.

**ID 구성 요소**:

- `{meeting}`: 회의 번호
- `{agenda}`: Agenda Item 번호 (예: 8.1, 9.2.1)
- `{seq}`: 해당 Agenda 내 순번 (001, 002, ...)

> RAN5는 bis 미팅 없음. 순번만.
> Phase-1 canonicalMeetingNumber와 일치.

### 3.3 Embedded Content ID

| 클래스 | ID 속성 | 패턴 | 예시 |
| --- | --- | --- | --- |
| Table | tableId | `TBL-{meeting}-{seq}` | TBL-98-001 |
| Figure | figureId | `FIG-{meeting}-{seq}` | 회의 번호와 순번 (산출 수는 [P2-V07]) |

**ID 구성 요소**:

- `{meeting}`: 회의 번호
- `{seq}`: 해당 회의 내 순번 (001, 002, ...)

> Chart ID (CHT-) 미정의 — 해당 클래스 없음

---

## 4. 데이터 소스 매핑

### 4.1 Resolution 매핑

**소스**: Final Report 본문

| 관계 | 소스 | 변환 규칙 |
| --- | --- | --- |
| references → Tdoc | content 내 참조 | `R5-\\d{6}` 패턴 추출 (6자리) |
| aboutTdoc → Tdoc | Conclusion 시작 줄 앞쪽의 Tdoc 시작 문단 | 결론 시작 줄에서 앞쪽으로 가장 가까운 `R5-\\d{6}` 로 시작하는 줄의 번호. 제목 꼴 문단이나 앞 Tdoc 의 `Decision` 칸을 먼저 만나면 만들지 않는다. Phase-1 Tdoc 에 없으면 관계 생략 (실측 [P2-V06]) |
| madeAt → Meeting | 문서 메타 | 파일명에서 회의 번호 추출 후 Phase-1 Meeting의 `canonicalMeetingNumber`와 매칭 |
| resolutionBelongsTo → AgendaItem | 섹션 헤더 | Agenda 번호 추출. **같은 미팅 내의 AgendaItem과 매칭** (madeAt으로 결정된 Meeting의 AgendaItem) |
| hasTable → Table | 결정 본문 블록 범위 | 결론의 `body_blocks`(결론 시작 줄 블록부터 본문 끝 문단 블록 앞까지의 `[시작, 끝)`) 안에 `paragraph_index` 가 놓인 같은 미팅 TBL 인스턴스 연결 |
| hasFigure → Figure | 결정 본문 블록 범위 | hasTable 과 같은 범위 규칙. `body_blocks` 안에 `paragraph_index` 가 놓인 같은 미팅 FIG 인스턴스 연결 |

*참고: `aboutTdoc`은 `references`와 별도로 둡니다. 회의록의 Tdoc 머리 줄과 `Conclusion:`·`Decision:` 경계에서 해당 결론의 주제 문서를 찾고, 본문 속 Tdoc 번호는 인용 관계로 따로 기록합니다. 합성 예시로, A 문서 항목 안의 결론이 B 문서를 언급하면 `aboutTdoc`은 A, `references`는 B입니다.*

*참고: hasTable 은 결론 글에 적힌 `Table N` 번호로 잇지 않는다(RAN1 과 같은 규칙). 결론 본문의 번호는 대개 TS 나 다른 Tdoc 의 표를 가리키기 때문이다. 실제 연결 범위는 위 hasTable·hasFigure 매핑을 따른다.*

> RAN5 TDoc 참조 패턴: `R5-\\d{6}` (6자리)

**references → Tdoc 매칭 규칙 (Tdoc / CR / LS 모두 대상):**

> Phase-1은 `R5-\d{6}` TDoc 번호를 **Tdoc / CR / LS 세 클래스**로 분류 적재한다. Resolution의 references는 세 클래스 모두를 대상으로 하며, 아래 표는 대상 분류와 존재 조건을 구분한다.

| 구분 | 매칭 대상 | 조건 | 처리 |
| --- | --- | --- | --- |
| 1 | Tdoc 클래스 | Phase-1 Tdoc 인스턴스에 `tdocNumber` 일치 | references 관계 생성 |
| 2 | CR 클래스 (Tdoc 하위 클래스) | Phase-1 CR 인스턴스에 `tdocNumber` 일치 | references 관계 생성 |
| 3 | LS 클래스 (Tdoc 하위 클래스) | Phase-1 LS 인스턴스에 `tdocNumber` 일치 | references 관계 생성 |
| 4 | 세 클래스 중 어디에도 없음 | Phase-1에 미존재 | 관계 생성 안 함 + 관계 생성 집계에서 미매칭으로 보고 |

*구현 상세: [Phase-1 적재기](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-1/neo4j/01_load_kg.py)는 모든 해당 노드를 `Tdoc` 라벨로 만들고 CR·LS에는 각각의 라벨을 추가한다. [Phase-2 적재기](../../../../../../../scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py)는 `MATCH (t:Tdoc {tdocNumber: $tdocNum})` 한 질의로 이들을 조회하며 클래스별 우선순위 탐색을 하지 않는다. references의 Range는 Tdoc이며, 같은 라벨이 명시된 CR·LS도 매칭 대상에 포함된다.*

*참고: Resolution 본문에서 추출된 `R5-\d{6}` 패턴이 Phase-1 Tdoc/CR/LS 어디에도 존재하지 않을 수 있음. 이 경우 동적 생성하지 않고 관계를 생략함.*

**Meeting 연결 규칙:**

| Final Report 파일명 | 추출된 회의 번호 | 매칭 대상 (Phase-1) |
| --- | --- | --- |
| Final_Report_RAN5-76.docx | RAN5#76 | canonicalMeetingNumber = "RAN5#76" |
| Final_Report_RAN5-98.docx | RAN5#98 | canonicalMeetingNumber = "RAN5#98" |
| Final_Report_RAN5-110.docx | RAN5#110 | canonicalMeetingNumber = "RAN5#110" |

**미팅 번호 추출:**

> 파일명 기반으로 미팅 번호 추출. RAN5는 bis 미팅 없음 (순번만).

### 4.2 Conclusion 추가 매핑

| 속성 | 소스 | 변환 규칙 |
| --- | --- | --- |
| hasConsensus | content | 부정 합의 패턴 미포함 시 true |
| hasFFS | content | `FFS` 포함 여부 → Boolean |
| hasTBD | content | `TBD` 포함 여부 → Boolean |

> RAN5는 Agreement 없이 Conclusion만 존재하므로, **세 속성 모두 Conclusion에서 매핑**. `hasConsensus`는 아래 부정 패턴의 탐지 결과를 나타내는 규칙 기반 속성이다. 실제 합의의 의미는 결론 원문과 함께 확인한다.

**부정 합의 패턴** (아래 중 하나라도 content에 포함되면 `hasConsensus = false`):

| # | 패턴 | 매칭 예시 |
| --- | --- | --- |
| 1 | `no [0~1단어] consensus` | "no consensus", "no RAN5 consensus" |
| 2 | `not [0~1단어] consensus` | "not consensus", "currently not consensus" |
| 3 | `did not reach consensus` |  |
| 4 | `could not reach consensus` |  |
| 5 | `has not reached consensus` |  |
| 6 | `lack of consensus` |  |

*참고: "not supported"는 합의 결과가 미지원인 것이며 합의 부재가 아니므로 false 대상이 아님*

### 4.3 Discussion 매핑 (discussionText)

**소스**: Final Report 본문 내 TDoc 논의 블록

| 속성 | Domain | 소스 | 변환 규칙 |
| --- | --- | --- | --- |
| discussionText | Tdoc | TDoc 논의 텍스트 블록 | 50자 초과 텍스트만 저장. 빈 값/50자 이하 스킵 |

**매핑 규칙:**

- TDoc 번호(`R5-\\d{6}`)가 Phase-1 인스턴스에 존재하는 경우에만 `discussionText` 속성 추가
- Phase-1 인스턴스에 없는 TDoc은 속성 추가 안 함 + 로그 기록
- 같은 TDoc이 여러 회의에서 논의된 경우: 가장 긴 텍스트 하나를 보존

> RAN5 Final Report 고유 매핑. Phase-1 Tdoc의 Data Property로 저장.

### 4.4 Summary 매핑 — 해당 없음

> 독립 Moderator 역할·구조화 Summary 패턴 없음. Summary 클래스 없음.

### 4.5 Table 매핑

**소스**: Final Report 본문 `<w:tbl>`

**식별 기준**:

1. 캡션 기반: 표 바로 앞 세 문단 안에 `Table {번호}` 제목 문단(`caption.TABLE`)이 있는 경우. 번호는 TDoc 캡션과 같은 문법으로 읽어 부록 문자·번호 접미사·미정 번호 문자·로마 숫자를 인식한다(`7.8-1`·`6.1.1-x`·`A.3-1`·`7.3.1.1.2-5E`·`X.12`). 예를 들어 합성 캡션 `Table 6.1.1-x: 시험 조건 예시`는 `6.1.1-x` 전체를 번호로 읽는다.
2. 구조 기반: 캡션 없는 `<w:tbl>`은 현재 `table_extractor._is_technical_table`의 조건을 모두 통과한 경우에 보존한다.
   - 행 4개 이상·열 2개 이상이며 행×열이 4를 넘는다.
   - 전체 셀 텍스트에 `[\d.+\-*/=<>%]` 중 한 문자가 있다.
   - TDoc 번호 수가 행 수의 절반 미만이다.
   - 일정·안건 정규식(`Monday`~`Friday`, `AI`+숫자, `SWG`, `Chairman`, `Rapporteur`, `Secretary`)의 전체 셀 일치가 3회 미만이다.
   - 각 행의 첫 셀이 모두 `Agenda Item`·`Source`·`Title`·`Document for`인 회의록 머리 표는 제외한다.

표지·부록과 캡션 판정은 실행 안내의 공통 경계를 따른다. 과거 raw `<w:tbl>` 532건과 중간 선별 49건은 초기 관측이며, Appendix A의 최종 0건과 구분한다.


**tableId `{seq}` 결정성 규칙 (감사 이슈 H-5 대응):**

| 규칙 | 내용 |
| --- | --- |
| 순서 정의 | `{seq}`는 동일 미팅 내 Final Report의 `<w:tbl>` 출현 순서 (문서 시작부터 1, 2, 3, ...). python-docx 기준 `document.tables` 순서. |
| 식별 기준 우선순위 | 식별 기준 (1) 또는 (2)를 만족한 Table에만 `{seq}` 번호 부여. 판별에서 탈락한 `<w:tbl>`은 `{seq}`를 증가시키지 않음(skip). |
| 재현 조건 | 동일 Final Report DOCX에 대해 재파싱 시 동일 `{seq}` 산출. 같은 파서·추출 설정과 전체 셀 텍스트를 사용하면 같은 집합을 선별한다. |
| Phase-10 재실행 대응 | 재파싱에서 식별 기준 변경으로 `{seq}`가 달라지면 이전 TBL 노드가 orphan으로 남을 수 있음. 식별 기준 변경은 Minor 버전 업 + cleanup_stale 처리 필요 (Phase-10 §3.5 stale cleanup 범위에 Table 포함). |

| 속성 | 소스 | 변환 규칙 |
| --- | --- | --- |
| tableId | 자동 생성 | `TBL-{meeting}-{seq:03d}` (3자리 zero-pad, 위 결정성 규칙 적용) |
| caption | 본문 패턴 | `Table {번호}: {제목 글}` (제목 글이 없으면 `Table {번호}`) |
| filePath | 변환 저장 | HTML 파일 경로 |
| tableNumber | 캡션 패턴 | `Table {번호}` (예: `Table 6.1.1-x` · `Table A.3-1`) |

| 관계 | 소스 | 변환 규칙 |
| --- | --- | --- |
| containedIn → Meeting | 문서 메타 | 파일명에서 회의 번호 추출 |

### 4.6 Heading 스타일 매핑 규칙

> 별도 스타일 점검 기록은 보고서 35건에서 **표준 Heading/TOC 스타일**을 확인하고 커스텀 스타일을 0건으로 기록했다. 37건 파싱 집계와 점검 범위를 구분한다.

| Heading 스타일 | 매핑 | 비고 |
| --- | --- | --- |
| Heading 1 | **본문 텍스트로 처리 (Agenda 아님)** | 문서 제목 등 |
| Heading 2 | Agenda Level 1 | 표준 |
| Heading 3 | Agenda Level 2 | 표준 |
| Heading 4 | Agenda Level 3 | 표준 |
| Heading 5 | Agenda Level 4 | 표준 |
| Heading 6 | Agenda Level 5 | 표준 |
| Heading 7 | Agenda Level 6 | 표준 |
| Heading 8 | Agenda Level 7 | 표준 |
| TOC1~TOC8 | **Heading N과 동일 레벨로 매핑** | Heading과 1:1 대응 |

> 위 35건 스타일 점검 범위의 표준 Heading/TOC 매핑이다. 새 입력의 스타일은 실행 시 확인한다.

### 4.7 Figure 매핑

**소스**: Final Report 본문 블록(머리말 · 꼬리말 제외)과 그 그림 부품

**식별 기준** (RAN1 · RAN2 · RAN4 와 같은 규칙. 근거는 Step 4 §4.3 의 주의):

1. 캡션 기반: `Figure {번호}` 정의 문단(`caption.FIGURE`, 참조 문장은 아님) 바로 앞 요소의 그림. 본문 최상위 문단과 표 칸 안 문단 캡션을 모두 본다
2. 캡션 없는 그림 단위: 공용 `docx_figures.report_units` 가 그림으로 분류한 모든 단위(DrawingML 그림 · VML 그림 · 수식이 아닌 OLE 개체 · 도형 묶음 · 그리기 캔버스 · SmartArt · 차트). 표 셀·글상자 내부의 단위도 포함하며 크기 하한은 두지 않는다. 캡션 경로가 이미 가진 그림을 담은 단위는 뺀다

*Note: 표지 구간(`docx_figures.cover_end` 앞, 3GPP 로고)과 부록 시작 블록(`annex.block_annex_start`)이후는 제외한다. 부록 시작은 표·결정 추출과 같은 기준으로 판정한다. 수식 그림 · 수식 OLE · 낱 도형 · 글상자는 그림으로 분류하지 않는다*

| 속성 | 소스 | 변환 규칙 |
| --- | --- | --- |
| figureId | 자동 생성 | `FIG-{meeting}-{seq}` (회의 안 순번. 캡션 경로 그림 다음에 캡션 없는 단위가 온다) |
| caption | 본문 패턴 | `Figure {번호}: {제목 글}` (제목 글이 없으면 `Figure {번호}`). 캡션 없는 단위는 비운다 |
| filePath | 그림 부품 | `ontology/output/tsg/RAN/formal/figures/RAN5/RAN5_{num}/FIG-{num}-{seq}{ext}`. 그림 단위의 각 부품을 Figure 하나로 저장하며, 부품 없이 도형으로만 그린 단위는 그 단위 XML 을 `.xml` 로 둔다 |
| figureNumber | 캡션 패턴 | `Figure {번호}` (캡션 경로만) |

| 관계 | 소스 | 변환 규칙 |
| --- | --- | --- |
| containedIn → Meeting | 문서 메타 | 파일명에서 회의 번호 추출 |
| hasFigure (Resolution → Figure) | 결정 본문 블록 범위 | §4.1 의 hasFigure 행과 같다 |

### 4.8 Null 값 처리 규칙

| 속성/관계 | 상황 | 처리 | 로그 레벨 |
| --- | --- | --- | --- |
| content | 파싱 실패 | Resolution 인스턴스 미생성 | ERROR |
| references | Tdoc 번호가 Phase-1 인스턴스에 없음 | 해당 참조만 스킵 (§4.1 참조) | WARNING |
| references | Tdoc 번호 파싱 실패 | 해당 참조만 스킵 | WARNING |
| discussionText | 50자 이하 | 저장하지 않음 (정상) | - |
| caption (Table) | 캡션 없음 | null 유지 (정상) | - |
| caption (Figure) | 캡션 없는 그림 단위 | null 유지 (정상) | - |

**처리 원칙:**

- `content`(Resolution)은 필수 속성(Cardinality: 1)이므로 값을 채울 수 없으면 인스턴스 자체를 생성하지 않음
- `caption`은 선택 속성(Cardinality: 0..1)이므로 null이 정상
- `discussionText`는 선택 속성(Cardinality: 0..1)이므로 50자 이하 스킵이 정상

---

## 5. 예시 인스턴스

아래 JSON은 필드 구성을 설명하는 합성 예시다. ID와 관계 표기는 개념 예시이며, 실행에는 파서가 만든 JSON-LD와 그 `@context`를 사용한다.

### 5.1 Conclusion 예시

```json
{
  "@type": "Conclusion",
  "resolutionId": "CON-98-8.1-001",
  "content": "<결론 본문 자리표시자>",
  "sequence": 1,
  "hasConsensus": true,
  "hasFFS": false,
  "hasTBD": false,
  "references": [
    { "@id": "tdoc:R5-241234" }
  ],
  "resolutionBelongsTo": { "@id": "agenda:8.1" },
  "madeAt": { "@id": "meeting:RAN5#98" }
}
```

### 5.2 Table 예시

```json
{
  "@type": "Table",
  "tableId": "TBL-98-001",
  "caption": "<표 캡션 자리표시자>",
  "filePath": "...",
  "tableNumber": "Table 7.8-1",
  "containedIn": { "@id": "meeting:RAN5#98" }
}
```

**캡션 없는 Table 예시**

```json
{
  "@type": "Table",
  "tableId": "TBL-98-015",
  "filePath": "...",
  "containedIn": { "@id": "meeting:RAN5#98" }
}
```

### 5.3 Tdoc discussionText 예시

```json
{
  "@type": "Tdoc",
  "@id": "tdoc:R5-241234",
  "discussionText": "<50자를 넘는 합성 논의 텍스트를 넣는 자리표시자. 실제 사용에서는 선택한 원문에서 추출한 텍스트를 기록합니다.>"
}
```

> Phase-1에서 생성된 Tdoc 인스턴스에 `discussionText` 속성을 추가하는 형태.

---

## 6. 요약

### 6.1 Phase-2 인스턴스 생성 명세

| 클래스 | ID 패턴 | 데이터 소스 | 예상 수 |
| --- | --- | --- | --- |
| Conclusion | CON-{m}-{a}-{s} | Final Report 본문 | [P2-V01] |
| Table | TBL-{m}-{s} | 본문 `<w:tbl>` (캡션 + 구조 기반) | [P2-V02] |
| Figure | FIG-{m}-{s} | 본문 그림 단위 (캡션 경로 + 캡션 없는 그림 단위) | [P2-V07] |


> Agreement(AGR-), WorkingAssumption(WA-) 인스턴스 없음 — 해당 클래스 미정의

### 6.1.1 Resolution 합계와 REFERENCES 관계

| 항목 | 값 | 비고 |
| --- | --- | --- |
| Resolution 합계 (Conclusion 단일 타입) | [P2-V04] | Agreement/WorkingAssumption 없음 → [P2-V01] = [P2-V04] |
| REFERENCES 관계 수 (Resolution → Tdoc) | [P2-V03] | Phase-1 tdocNumber 매칭 성공분만 생성 |

> RAN5 Phase-2는 Conclusion 단일 타입이므로 Resolution 합계는 Conclusion 수와 동일([P2-V01] = [P2-V04]).

### 6.2 매핑 규칙 요약

| 클래스 | 식별 패턴 | 주요 추출 |
| --- | --- | --- |
| Conclusion | `Conclusion:` 시작 텍스트 블록 | content, hasConsensus, hasFFS, hasTBD |
| Table | 캡션 패턴 또는 구조 기반 | caption (Optional), filePath, tableNumber |
| Figure | 캡션 경로 또는 그림 단위 | caption (Optional), filePath, figureNumber (Optional) |

### 6.3 추가 매핑 (discussionText)

| 대상 | 매핑 | 주요 추출 |
| --- | --- | --- |
| Tdoc.discussionText | TDoc 논의 블록 텍스트 | 50자를 넘는 텍스트 |

### 6.4 RAN5 인스턴스 생성 결정 요약

| 항목 | **RAN5** |
| --- | --- |
| TDoc 참조 패턴 | **`R5-\\d{6}` (6자리)** |
| 미팅 번호 소스 | **파일명** |
| bis 미팅 | **없음** |
| 빈 파일 | **없음** |
| Heading 추가 스타일 | **TOC1~8 (별도 35건 스타일 점검에서 커스텀 0건)** |
| Summary | **❌** (독립 Moderator 역할·구조화 Summary 패턴 없음) |
| SessionNotes | **❌** (없음) |
| Figure | **✅** (RAN1 · RAN2 · RAN4 와 같은 그림 규칙) |
| Chart/Equation | **❌** (Chart 는 Figure 로 남김, Equation 없음) |
| discussionText | **✅** (TDoc 속성 확장) |
| Agreement | **❌** (사실상 없음→제외) |
| WorkingAssumption | **❌** (없음) |

---

## 7. 전체 완료

Phase-2 온톨로지 설계가 완료되었습니다.

### 7.1 Embedded Content 처리 요약

| 대상 | Graph DB | 별도 저장소 | 변환 방식 |
| --- | --- | --- | --- |
| **Table** | 메타데이터 (ID, caption, filePath) | 원본 HTML | XML 파싱 + HTML 변환 |
| **Figure** | 메타데이터 (ID, caption, filePath, figureNumber) | 원본 그림 파일 (`ontology/output/tsg/RAN/formal/figures/RAN5/RAN5_{회의}/`) | 그림 부품 그대로 저장, 도형만 그린 단위는 `.xml` |

> Chart/Equation 미정의: Chart 는 RAN5 에 차트 추출기가 없어 차트 단위를 Figure 로 남기므로 따로 두지 않고, Equation 은 OMML · OLE 수식이 없어 두지 않는다

---

## Appendix A: 기준 수치

> 이 표에서 Spec의 기준 수치와 관측 범위를 관리한다.
>

> 새 회의를 추가하면 파싱 → JSON-LD 생성 → 적재 → CQ 검증을 수행하고 입력 범위·관측 시점과 함께 이 표를 갱신한다.
>

| ID | 항목 | 기준값 | 비고 |
| --- | --- | --- | --- |
| P2-V01 | Conclusion 수 | **87** | 당시 37개 Report 파싱 결과 (디스크 JSON-LD) |
| P2-V02 | Table 수 | **0** | 37개 Report 파싱 결과. 캡션+구조 기반 식별. 부록 표(참석자 명단 · WI 목록 · 일정표)와 Tdoc 메타데이터 표는 기술 표가 아니라 뺀다 |
| P2-V03 | REFERENCES 관계 수 | **4** | Resolution → Tdoc (Phase-1 매칭 성공분). 결론 본문에 적힌 Tdoc 번호만 센다 |
| P2-V04 | Resolution 합계 | **87** | Conclusion = P2-V01 |
| P2-V05 | discussionText 수 | **11,720** | 50자를 넘는 텍스트 (Neo4j 실측). JSON-LD 11,726 가운데 Phase-1 KG 에 없는 Tdoc 6개는 적재되지 않는다 |
| P2-V06 | ABOUT_TDOC 관계 수 | **87** | Conclusion → Tdoc (Phase-1 매칭 성공분). 결론 시작 줄 앞쪽으로 가장 가까운 Tdoc 시작 문단의 번호로 잇는다. 결론 87건마다 하나씩, Tdoc 86개(R5-200241 에 결론 2건) |
| P2-V07 | Figure 수 | **0** | 당시 37개 Report 파싱 결과 (당시 디스크 JSON-LD와 Neo4j 관측값이 같았다). 그림 단위 96 가운데 74 는 표지 구간(`cover_end` 앞), 22 는 부록 시작 블록부터 뒤라 빠지고 본문 0 이 남는다. 캡션 경로 0(`Figure` 캡션 문단 5 는 바로 앞에 그림이 없다), 차트 0. `hasFigure` 를 가진 Resolution 0 |

> **사전 스캔 대비 실측치 비교**:
> - Conclusion: 사전 스캔 ~75 → 실측 87
> - Table: 사전 스캔 ~532 (raw w:tbl) → 실측 0 (캡션+구조 기반, 부록 · Tdoc 메타데이터 표 제외)
> - discussionText: 사전 스캔 ~23,311 → 실측 11,720 (`Decision:` 칸에서 논의 글 모으기를 끝낸다)

> Agreement 수, WorkingAssumption 수 항목 없음 — 해당 클래스 미정의
> discussionText 수 (P2-V05) — Phase-1 Tdoc 속성 확장 실측치

### A.2 구현 CQ 검증 결과

> Spec Step 1의 CQ는 온톨로지 **설계 근거**이다.
아래는 구현에서 사용하는 **검증 CQ**로, 설계 CQ를 포함하되 구현 검증용으로 확장/재구성되었다.
>

| 항목 | 설계 CQ (Spec) | 검증 CQ (구현) |
| --- | --- | --- |
| 데이터셋 | 16개 (CQ1×6, CQ2×4, CQ3×4, CQ6×2) | Phase-2 CQ 데이터셋 |
| 검증 결과 | - | **16/16 PASS** |
| 결과 파일 | - | Phase-2 CQ Cypher 결과 |

---
