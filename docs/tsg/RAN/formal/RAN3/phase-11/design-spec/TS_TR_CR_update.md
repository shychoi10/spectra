# phase-11: TS, TR, CR update

> **문서 구분**: 이 문서는 초기 설계요건과 이후 구현 보완을 함께 기록한다. 현행 실행 순서는 [운영 개요](../README.md)와 단계별 안내를 따르고, §3.2·3.3·3.9 및 마지막 대조 기록에서 설계와 구현의 차이를 확인한다. 별도로 표시한 당시 설계정책은 현행 실행 명령이나 구현 완료를 뜻하지 않는다.

## Step-0 배경

### 0.1 도입 배경

| 단계 | 역할 | Phase-11 도입 전 운영 |
| --- | --- | --- |
| Phase-0 | TS·CR·TR 파일 수집 (FTP/Portal) | 수동 실행. 일회성 수집 |
| Phase-3 | TS 문서 구조 → KG 적재 | 수동 실행. TS 버전 변경 시 전체 재빌드 필요 |
| Phase-4 | CR 본문·구조 → KG 적재 | 수동 실행. Phase-1 CR 노드 존재 전제 |
| Phase-5 | TR 메타데이터·영향 관계 → KG 적재 | 수동 실행(운영자 트리거). TRImpact 입력·근거 판정은 §3.8과 공통 계약 적용 |
| Phase-7 | TS Section 본문 → VDB 적재 | 수동 실행. Phase-3 완료 후 별도 트리거 |
| Phase-8 | CR 변경 본문 → VDB 적재 | 수동 실행. Phase-4 완료 후 별도 트리거 |
| Phase-9 | TR Section 본문 → VDB 적재 | 수동 실행. Phase-5 완료 후 별도 트리거 |
| **Phase-11** | **위 7단계를 3개 독립 파이프라인으로 조율 (수집+적재)** | - |

> Phase-11은 TS·CR·TR 각각의 **데이터 수집 + KG·VDB 적재**를 3개 독립 파이프라인으로 조율한다. Phase-10(Meeting 파이프라인)과 설정 관리 체계·멱등 적재 패턴을 공유하되, 트리거·처리 단위·의존성이 다르므로 별도 Spec으로 정의한다.
>

> TS 버전 갱신, 새 CR 승인, 새 TR 발행은 각각 독립적인 이벤트이다. Phase-11 도입 전에는 Phase-0에서 일회성으로 수집한 파일에 의존했고, 각 Phase의 스크립트를 수동으로 실행했으며, Phase 간 의존성(TS → CR, TS → TR)을 운영자가 수동으로 관리했다. 설정값도 각 스크립트에 분산·하드코딩되어 있었다.
>

### 0.2 해결하는 문제

| 도입 전 상태 | Phase-11 설계 목표 |
| --- | --- |
| Phase-0의 일회성 수집에 의존 | 파이프라인별 자동 수집 (FTP 스캔 + 다운로드) |
| TS·CR·TR 업데이트 시 7개 Phase 스크립트를 수동 실행 | 3개 독립 파이프라인으로 각각 자동 실행 (수집→KG→VDB) |
| Phase 간 의존성을 운영자가 수동 관리 | 파이프라인 간 의존성을 명시하고 선행 조건을 검증 |
| 설정값이 각 스크립트에 분산 | Phase-10 설정 관리 체계를 확장·재사용 |
| TS 변경 시 전체 재빌드만 가능 | 변경된 TS만 선택적 재빌드 |
| CR·TR 증분 업데이트 기준 불명확 | 파이프라인별 증분 전략 명세 |

### 0.3 전체 아키텍처

Phase-11은 3개 독립 파이프라인을 정의한다. 각 파이프라인은 수집 Task + KG Task + VDB Task = 3개 Task로 구성된다.

```
+------------------------------------------------------------------+
|                    Phase-11 파이프라인들                            |
|                                                                   |
|  [TS 파이프라인]        [CR 파이프라인]        [TR 파이프라인]       |
|  +----+----+----+      +----+----+----+      +----+----+----+     |
|  |TS-0|TS-1|TS-2|      |CR-0|CR-1|CR-2|      |TR-0|TR-1|TR-2|    |
|  |수집 | KG |VDB |      |수집 | KG |VDB |      |수집 | KG |VDB |    |
|  |    |(P-3)|(P-7)|      |    |(P-4)|(P-8)|      |    |(P-5)|(P-9)|    |
|  +--+-+--+-+--+-+      +--+-+--+-+--+-+      +--+-+--+-+--+-+    |
|     |    |    |            |    |    |            |    |    |      |
+-----+----+----+------------+----+----+------------+----+----+-----+
      |    |    |            |    |    |            |    |    |
      v    v    v            v    v    v            v    v    v
    [FTP] [Neo4j] [Qdrant] [Portal] [Neo4j] [Qdrant] [FTP] [Neo4j] [Qdrant]
          P-3     P-7      +FTP    P-4     P-8           P-5     P-9
```

> 3개 파이프라인은 독립 실행 가능하지만, 의존성이 존재한다 (§0.4 참조).
>

### 0.4 파이프라인 간 의존성

```
Phase-10 (Meeting) ----+--> CR 파이프라인
                       |
TS 파이프라인 (독립) ---+--> CR 파이프라인
                       |
                       +--> TR 파이프라인
```

| 파이프라인 | 선행 조건 | 이유 |
| --- | --- | --- |
| TS | Phase-1 Spec 노드 존재 (Phase-10 또는 최초 구축에서 생성) | TS-1이 Spec → Section 관계(hasSection)를 생성하려면 Spec 노드가 필요 |
| CR | Phase-10 Task 2 완료 (해당 회의의 CR TDoc 노드 존재) + Task TS-1 완료 (Section 노드 존재) | CR-1이 modifiesSection 관계를 생성하려면 Section 노드가 필요. CR TDoc 노드는 Phase-10 Task 2에서 생성. CR-1은 TS-2(VDB)에 의존하지 않으므로 TS-1 완료만으로 충분 |
| TR | Task TS-1 완료 (Section 노드 존재) | TR-1이 impactsSection 관계를 생성하려면 Section 노드가 필요. TR-1도 TS-2(VDB)에 의존하지 않음 |

> CR 파이프라인은 가장 많은 선행 조건을 가진다: Phase-10(Meeting) + Task TS-1. 따라서 새 회의 처리 시 실행 순서는: Phase-10 → TS 파이프라인 → CR 파이프라인. TR 파이프라인은 Task TS-1만 선행하면 된다.
>

### 0.5 Phase-10과의 관계

| 항목 | Phase-10 | Phase-11 |
| --- | --- | --- |
| 파이프라인 수 | 1개 (Meeting) | 3개 (TS·CR·TR) |
| Task 수 | 4개 | 9개 (파이프라인당 3개: 수집→KG→VDB) |
| 수집 Task | Task 1 (FTP 다운로드·변환) | Task TS-0 (FTP), CR-0 (Portal+FTP), TR-0 (FTP). Phase-0 수집 패턴 재사용 |
| 트리거 | 새 회의 종료 | TS: 새 Release 발행. CR: Phase-10 완료 후. TR: 새 TR 발행 |
| 처리 단위 | 회의 1개 | TS: TS 문서 1개 또는 전체. CR: 회의 1개의 CR 묶음. TR: TR 문서 1개 또는 전체 |
| 설정 관리 체계 | 정의 | 확장·재사용 |
| 멱등 적재 패턴 | 정의 | 재사용 |
| Task 용어 | 정의 | 재사용 (접두사로 파이프라인 구분: TS-0, CR-1, TR-2 등) |

### 0.6 전제 조건

> Phase-11은 Phase-1~9의 구축 결과물이 이미 존재하는 상태에서 동작한다.
>
> - KG(Neo4j)에 Phase-1~5 데이터가 적재되어 있어야 한다
> - VDB(Qdrant)에 Phase-6~9 데이터가 적재되어 있어야 한다
> - Phase-11은 **최초 전체 구축**을 담당하지 않는다. 변경된 데이터의 **증분 업데이트**만 담당한다.

---

### 0.7 용어 정의

**기존 용어 (Phase-1~9에서 정의됨)**

| 용어 | 정의 | 참조 |
| --- | --- | --- |
| **TS** | Technical Specification. 3GPP 공식 규격 문서 | Phase-3 Spec 클래스 |
| **Section** | TS 내부 계층 구조 단위 | Phase-3 Section 클래스 |
| **sectionId** | 기존 Section 식별자는 `{specNumber}-{sectionNumber}` 형식. 현행 release-aware 식별자는 §3.2 참조 | Phase-3 Section.sectionId |
| **CR** | Change Request. TS 변경 요청 문서 | Phase-1 Tdoc.type = "CR" |
| **CRPack** | 동일 Work Item의 CR들을 묶어 TSG-RAN에 승인 요청하는 문서 | Phase-4 CRPack 클래스 |
| **TR** | Technical Report. 3GPP 연구 보고서 | Phase-5 TechnicalReport 클래스 |
| **trNumber** | TR 고유 식별자 | Phase-5 TechnicalReport.trNumber |
| **TRImpact** | TR이 TS에 미치는 영향 관계 | Phase-5 TRImpact 클래스 |
| **Task** | 파이프라인의 독립 실행 단위 (Phase-10 정의) | Phase-10 §0.7 |
| **멱등 적재** | 동일 데이터를 재실행해도 중복 없이 동일 결과를 보장하는 적재 요건 (Phase-10 정의) | Phase-10 §3.5 |

**Phase-11 신규 용어**

| 용어 | 정의 | 예시 |
| --- | --- | --- |
| **TS 파이프라인** | TS 문서 변경 시 수집·KG·VDB를 갱신하는 파이프라인. Task TS-0, TS-1, TS-2로 구성 | TS 38.473 버전 갱신 |
| **CR 파이프라인** | 새 CR 승인 시 수집·KG·VDB를 갱신하는 파이프라인. Task CR-0, CR-1, CR-2로 구성 | RAN3#123 CR 묶음 처리 |
| **TR 파이프라인** | TR 발행·변경 시 수집·KG·VDB를 갱신하는 파이프라인. Task TR-0, TR-1, TR-2로 구성 | 38.743 신규 TR 추가 |
| **변경 감지** | 3GPP FTP/Portal에서 TS·TR 버전 변경을 자동 탐지하는 메커니즘 | j10→j20 버전 변경 감지 |
| **TRImpact CSV** | TR-1이 Phase-5 생성기에 전달하는 원래 TR→TS 주장 목록. 현행 근거 판정·관계 생성은 공통 TR 원문 근거 계약을 적용 | `tr_impact_mapping.csv` |
| **3GPP FTP** | 3GPP 공식 FTP 서버. TS·TR ZIP 파일 호스팅. TLS 인증서 검증 활성화(§2.1) | `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| **3GPP Portal** | 3GPP 공식 웹 포털. CR 메타데이터 조회 | `https://portal.3gpp.org/ChangeRequests.aspx` |

---

### 0.8 개요

| 항목 | 내용 |
| --- | --- |
| 핵심 목표 | TS·CR·TR 변경 데이터를 3개 독립 파이프라인으로 수집·KG·VDB에 증분 반영 |
| 타겟 사용자 | 파이프라인 운영자 (데이터 엔지니어, 표준화 담당자) |
| 기존 자산 | Neo4j (Phase-1~5 KG), Qdrant (Phase-6~9 VDB), Phase-0 수집 스크립트 |
| 신규 정의 | TS 파이프라인 (TS-0~2), CR 파이프라인 (CR-0~2), TR 파이프라인 (TR-0~2) |
| Phase-10 관계 | 설정 관리 체계·멱등 적재 패턴을 확장·재사용 |

---

### 0.9 Spec 단계 정의

| Step | 이름 | 핵심 질문 | 산출물 |
| --- | --- | --- | --- |
| Step-0 | 배경 | 왜 필요한가? | 문제 정의, 아키텍처, 파이프라인 간 의존성, 용어 |
| Step-1 | 목표와 범위 | 각 파이프라인을 누가 언제 실행하는가? | 파이프라인별 운영 목표·트리거·시나리오, 포함/제외 범위 |
| Step-2 | 설정 관리 체계 | Phase-10을 어떻게 확장하는가? | 파이프라인별 추가 설정, 변경 감지 |
| Step-3 | Task 상세 정의 | 각 Task의 입력·처리·출력은 무엇인가? | 9개 Task별 입력·출력·실패 처리 |
| Step-4 | 실행 제어 요건 | 파이프라인을 어떻게 제어하는가? | 실행 제어, 결과 관측, 이상 상황 제어 |
| Step-5 | 검증 | 완료 후 상태가 올바른가? | 파이프라인별 성공 기준, CQ, 엣지 케이스 |

---

### 0.10 제약사항 (Out of Scope)

| 제외 대상 | 이유 |
| --- | --- |
| Meeting 파이프라인 | Phase-10 범위 |
| 최초 전체 구축 | Phase-0~9에서 완료. Phase-11은 증분 업데이트만 담당 |
| KG·VDB 스키마 변경 | Phase-3~9 Spec 범위 |
| TS 멀티버전 관리 | 복잡도 증가. 단일 버전(최신본)만 대상 |
| TR 멀티버전 관리 | 동일. 단일 버전(최신본)만 대상 |
| RAN3 외 TS·CR·TR | Scope 한정 (38.xxx 계열만) |
| TRImpact grounded 전환 | 현행 CSV 주장과 원문 근거 판정은 [공통 계약](../../../../../build/standards/tr_source_evidence_contract.md) 적용. TSG_RAN 별도 매핑과 5 WG 분모 구분 |
| 성능 최적화 | 구현 이후 |
| 파이프라인 실행 코드 | 구현 단계에서 작성 |

---

## Step-1 목표와 범위

### 1.1 운영 목표

Phase-11의 타겟 사용자는 Phase-10과 동일한 파이프라인 운영자다.

| # | 운영 목표 | 확인 수단 |
| --- | --- | --- |
| O-1 | TS·CR·TR 변경 데이터를 수집·KG·VDB에 누락 없이 반영 | 파이프라인별 노드·포인트 수 검증 (Step-5 §5.2) |
| O-2 | 실패 시 해당 Task만 재실행 가능 | Task 단위 독립 실행 (Step-4) |
| O-3 | 동일 데이터를 재실행해도 KG·VDB 상태 불변 | 멱등 재실행 검증 (Step-5 §5.4) |
| O-4 | 실행 결과를 수치로 확인 가능 | Task별 처리 결과 리포트 (Step-4 §4.2) |
| O-5 | 파이프라인 간 의존성을 자동 검증 | 선행 파이프라인 완료 여부 사전 확인 (Step-4 §4.1) |

---

### 1.2 파이프라인별 운영 시나리오

### TS 파이프라인

| 항목 | 내용 |
| --- | --- |
| **트리거** | 3GPP 새 Release 발행 또는 기존 TS 버전 갱신 (FTP `archive/38_series/` 폴더에서 버전 변경 감지) |
| **처리 단위** | TS 문서 1개 (변경된 TS만) 또는 전체 (Phase-3 대상 TS 전체) |
| **처리 주기** | Release 발행 시 (연 1~2회). 또는 TS 개별 갱신 시 (비정기) |
| **선행 조건** | Phase-1 Spec 노드 존재 |

**시나리오 TS-A: 변경된 TS 선택 업데이트**

| 항목 | 내용 |
| --- | --- |
| 상황 | FTP에서 특정 TS의 버전 변경 감지 (예: 38.473 `j10`→`j20`. 3GPP 버전 코드 `j`는 Rel-19에 대응하며, `j10`→`j20`은 동일 Release 내 버전 변경의 예시) |
| 입력 | 변경된 TS 번호 목록 (예: [38.473]) |
| 수집 (TS-0) | FTP에서 변경 TS ZIP 다운로드 → 해제 → DOCX를 입력 경로에 배치 |
| KG (TS-1) | 해당 TS의 KG Section 노드 삭제 후 재적재 |
| VDB (TS-2) | 해당 TS의 새 포인트를 먼저 적재한 뒤, 새 세대에 없는 기존 포인트만 삭제 |
| 증분 전략 | KG는 "삭제 후 재적재", VDB는 "새 세대 적재 후 나머지 정리" |

**시나리오 TS-B: 전체 TS 재빌드**

| 항목 | 내용 |
| --- | --- |
| 상황 | 새 Release 발행으로 전체 TS가 갱신된 경우, 또는 온톨로지 스키마 변경 후 재빌드 필요 |
| 입력 | 없음 (Phase-3 대상 TS 전체) |
| 출력 | TS-0(전체 수집) → TS-1·TS-2(전체 KG·VDB 재빌드) |
| 비고 | 전체 재빌드 범위는 설정에 선언된 대상 TS 전체 |

**시나리오 TS-C: Task 단독 재실행**

| 항목 | 내용 |
| --- | --- |
| 상황 | TS-2(VDB 적재)만 실패한 경우 |
| 입력 | TS 번호 목록 + 재실행 Task (TS-2) |
| 전제 | TS-1 성공 완료 |

---

### CR 파이프라인

| 항목 | 내용 |
| --- | --- |
| **트리거** | Phase-10 완료 후 (새 회의의 CR 처리) |
| **처리 단위** | 회의 1개의 CR 묶음 (해당 회의에서 승인된 CR 전체) |
| **처리 주기** | Phase-10 완료 직후 (분기 1~2회) |
| **선행 조건** | Phase-10 Task 2 완료 (CR TDoc 노드 존재) + Task TS-1 완료 (Section 노드 존재) |

**시나리오 CR-A: 새 회의 CR 처리**

| 항목 | 내용 |
| --- | --- |
| 상황 | Phase-10이 RAN3#123을 처리한 후, 해당 회의의 CR을 처리 |
| 입력 | 회의 식별자 (예: RAN3#123) |
| 수집 (CR-0) | 3GPP Portal 크롤링으로 해당 회의 CR 메타데이터 수집 → TSG FTP에서 CR DOCX 다운로드 → 입력 경로에 배치 |
| KG (CR-1) | CRPack·CR 확장 속성 적재 |
| VDB (CR-2) | CR 청크 적재 |
| 데이터 소스 | 3GPP Portal (`ChangeRequests.aspx`) + TSG FTP (`tsg_ran/TSG_RAN/`). Phase-0 Step-2 패턴 재사용 |

> CR DOCX는 Phase-10 Task 1이 수집하는 TDoc DOCX와 **별도 경로**에 저장된다. Phase-10의 TDoc DOCX는 FTP Docs/ 폴더에서 수집하고, CR DOCX는 3GPP Portal 크롤링으로 별도 수집한다. 같은 CR 문서라도 원본 경로가 다르다.
>

> **CR 수집 커버리지 제약**: FTP에서 오래된 TSG 파일이 삭제되어 있는 경우 해당 CR은 수집 불가. Phase-0 Step-2에서 관찰된 오래된 Release CR의 수집 커버리지 제약과 동일. 수집 불가 CR은 건너뛰고 로그에 기록한다.
>

**시나리오 CR-B: Task 단독 재실행**

| 항목 | 내용 |
| --- | --- |
| 상황 | CR-2(VDB 적재)만 실패한 경우 |
| 입력 | 회의 식별자 + 재실행 Task (CR-2) |
| 전제 | CR-1 성공 완료 |

---

### TR 파이프라인

| 항목 | 내용 |
| --- | --- |
| **트리거** | 새 TR 발행 또는 기존 TR 상태 변경 (비정기) |
| **처리 단위** | TR 문서 1개 또는 전체 |
| **처리 주기** | 비정기 (TR 발행 시) |
| **선행 조건** | Task TS-1 완료 (Section 노드 존재, impactsSection 관계에 필요) |

**시나리오 TR-A: 신규 TR 추가**

| 항목 | 내용 |
| --- | --- |
| 상황 | 새 TR이 3GPP에 발행됨 |
| 입력 | TR 번호 (예: 38.770) |
| 수집 (TR-0) | FTP에서 TR ZIP 다운로드 → 해제 → DOCX를 입력 경로에 배치 |
| KG (TR-1) | TechnicalReport·TRImpact 노드 적재 |
| VDB (TR-2) | TR Section 청크 적재 |
| 전제 | 해당 TR의 TR→TS 영향 매핑이 입력에 존재해야 함 (CSV 주장 입력과 현행 근거 판정은 §3.8 참조) |

**시나리오 TR-B: 기존 TR 버전 갱신**

| 항목 | 내용 |
| --- | --- |
| 상황 | 기존 TR의 상태 변경 (Draft→Completed) 또는 본문 갱신 |
| 입력 | TR 번호 (예: 38.743) |
| 수집 (TR-0) | FTP에서 갱신된 TR ZIP 다운로드 → DOCX 교체 |
| KG (TR-1) | TR 노드 속성 갱신 |
| VDB (TR-2) | TR 새 포인트를 먼저 적재한 뒤, 새 세대에 없는 기존 포인트만 삭제 |
| 비고 | TRImpact CSV 수정은 불필요 (기존 영향 관계 유지) |

**시나리오 TR-C: 전체 TR 재빌드**

| 항목 | 내용 |
| --- | --- |
| 상황 | 온톨로지 스키마 변경 후 재빌드 필요 |
| 입력 | 없음 (Phase-5 대상 TR 전체. RAN3에는 분할 Annex 파일 없음. Phase-9 §2.2 참조) |
| 출력 | TR-0(전체 수집) → TR-1·TR-2(전체 KG·VDB 재빌드) |

**시나리오 TR-D: Task 단독 재실행**

| 항목 | 내용 |
| --- | --- |
| 상황 | TR-2(VDB 적재)만 실패한 경우 |
| 입력 | TR 번호 + 재실행 Task (TR-2) |
| 전제 | TR-1 성공 완료 |

---

### 1.3 포함/제외 범위

**포함 (In Scope)**

| 항목 | 파이프라인 | 비고 |
| --- | --- | --- |
| TS 데이터 수집 (FTP) | TS | Task TS-0. FTP ZIP 다운로드 → DOCX 배치 |
| CR 데이터 수집 (Portal+FTP) | CR | Task CR-0. 3GPP Portal 크롤링 + TSG FTP 다운로드. 단, FTP 파일 미존재 시 해당 CR 건너뜀 (Phase-0 Step-2와 동일) |
| TR 데이터 수집 (FTP) | TR | Task TR-0. FTP ZIP 다운로드 → DOCX 배치 |
| TS 구조 KG 증분 반영 | TS | Phase-3 KG 증분 |
| TS Section 본문 VDB 증분 반영 | TS | Phase-7 VDB 증분 |
| CR 본문·구조 KG 증분 반영 | CR | Phase-4 KG 증분 |
| CR 변경 본문 VDB 증분 반영 | CR | Phase-8 VDB 증분 |
| TR 메타데이터·영향 관계 KG 증분 반영 | TR | Phase-5 KG 증분 |
| TR Section 본문 VDB 증분 반영 | TR | Phase-9 VDB 증분 |
| 파이프라인별 Task 단독 실행 | 공통 | 시나리오 C/D 지원 |
| 멱등 재실행 | 공통 | Phase-10 패턴 재사용 |
| TS·TR 변경 감지 | TS·TR | FTP 버전 스캔 |
| 검증 모드 | 공통 | Phase-10 패턴 재사용 |

**제외 (Out of Scope)**

| 항목 | 이유 |
| --- | --- |
| Meeting 파이프라인 | Phase-10 범위 |
| TRImpact grounded 전환 | 현행 CSV 주장과 원문 근거 판정은 [공통 계약](../../../../../build/standards/tr_source_evidence_contract.md) 적용. TSG_RAN 별도 매핑과 5 WG 분모 구분 |
| TS·TR 멀티버전 관리 | 단일 버전(최신본)만 대상 |
| 복수 파이프라인 동시(병렬) 실행 | 복잡도 증가. 향후 확장 가능 |

---

## Step-2 설정 관리 체계

Phase-10이 정의한 설정 관리 체계(설정 항목 vs 실행 파라미터, 상태 정보)를 Phase-11에서 확장한다. 분류 원칙과 구조는 Phase-10 Step-2 §2.1~2.2를 그대로 재사용하며, 여기서는 Phase-11에서 추가되는 항목만 정의한다.

---

### 2.1 추가 설정 항목

Phase-10에서 정의한 공통 설정(KG·VDB 연결 정보, 3GPP 원격 저장소 접근 정보)은 Phase-11에서도 동일하게 사용한다. 아래는 Phase-11에서 추가되는 항목이다.

| 항목 | 범주 | 값 유형 | 변경 빈도 | 비고 |
| --- | --- | --- | --- | --- |
| TS 대상 범위 | 범위 설정 | 설정 항목 | 거의 없음 | 대상 TS 번호 목록: Phase-3 §2.1과 동일한 24개 (38.401, 38.410~38.415, 38.420~38.425, 38.455, 38.460~38.463, 38.470~38.475). 범위 약칭으로 "38.4xx"를 사용 |
| TS FTP 루트 URL | 환경 설정 | 설정 항목 | 거의 없음 | `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| TS DOCX 입력 경로 | 환경 설정 | 설정 항목 | 거의 없음 | TS DOCX 입력 디렉토리 (Spec번호별 하위 폴더) |
| CR Portal URL | 환경 설정 | 설정 항목 | 거의 없음 | `https://portal.3gpp.org/ChangeRequests.aspx` |
| CR TSG FTP URL | 환경 설정 | 설정 항목 | 거의 없음 | `https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/` |
| CR DOCX 입력 경로 | 환경 설정 | 설정 항목 | 거의 없음 | 경로는 운영자 설정값 |
| TR 대상 범위 | 범위 설정 | 설정 항목 | TR 추가 시 | 대상 TR 번호 목록 (Phase-5 대상 TR 전체) |
| TR FTP 루트 URL | 환경 설정 | 설정 항목 | 거의 없음 | TS와 동일: `https://www.3gpp.org/ftp/specs/archive/38_series/` |
| TR DOCX 입력 경로 | 환경 설정 | 설정 항목 | 거의 없음 | TR DOCX 입력 디렉토리 (TR번호별 하위 폴더) |
| TRImpact CSV 경로 | 환경 설정 | 설정 항목 | 거의 없음 | TR 입력 디렉토리 내 tr_impact_mapping.csv |

> **TS와 TR은 동일한 FTP 루트**(`archive/38_series/`)를 사용한다. specNumber/trNumber에 해당하는 하위 폴더만 다르다 (예: `38_series/38.473/` vs `38_series/38.743/`).
>

> **3GPP FTP TLS 설정**: 현행 설정 로더와 FTP 스캐너는 [공통 TLS 정책](../../../../../../../scripts/common/common/tls_policy.py)의 `require_tls_verification`을 적용하여 `verify_ssl=True`를 사용한다. 회사 CA는 `REQUESTS_CA_BUNDLE` 또는 `CURL_CA_BUNDLE`로 지정한다. 설계 당시 인증서 체인 문제로 `verify=False`를 제안했던 내용은 당시 검토 기록으로 보존한다.
>

---

### 2.2 추가 실행 파라미터

| 항목 | 적용 파이프라인 | 변경 빈도 | 비고 |
| --- | --- | --- | --- |
| 대상 TS 번호 목록 | TS | 매 실행 | 변경된 TS만 지정. 생략 시 Phase-3 §2.1 대상 TS 전체 (상세 목록은 Phase-3 Spec 참조) |
| 대상 회의 식별자 | CR | 매 실행 | Phase-10과 동일 형식. 해당 회의의 CR 묶음 처리 |
| 대상 TR 번호 목록 | TR | 매 실행 | 변경/신규 TR만 지정. 생략 시 전체 |
| 재실행 Task ID | 공통 | 해당 시 | TS-0~2, CR-0~2, TR-0~2 중 하나 |
| 실행 모드 | 공통 | 해당 시 | 수동 지정(기본) / 자동 감지 / 검증 모드 |

---

### 2.3 추가 상태 정보

각 파이프라인이 독립적으로 상태 정보를 기록한다.

| 범주 | 파이프라인 | 설명 | 예시 |
| --- | --- | --- | --- |
| **처리 이력** | TS | TS별 마지막 처리 버전 + 처리 일시 기록 | 38.473: j10 (`YYYY-MM-DDThh:mm:ssZ`) |
| **처리 이력** | CR | 회의 단위 CR 처리 완료 + 처리 일시 기록 | RAN3#123: 완료 (`YYYY-MM-DDThh:mm:ssZ`) |
| **처리 이력** | TR | TR별 마지막 처리 버전 + 처리 일시 기록 | 38.743: j00 (`YYYY-MM-DDThh:mm:ssZ`) |

> **처리 일시 기록 요건**: 모든 처리 이력에 ISO 8601 형식의 처리 완료 일시를 필수로 기록한다. 처리 일시는 변경 감지(§2.4)에서 "마지막으로 언제 처리했는지"를 판별하고, 운영자가 데이터 신선도를 확인하는 데 사용된다.
>

---

### 2.4 변경 감지 요건

각 파이프라인의 변경 감지 방식이 다르다.

**TS 파이프라인 — FTP 버전 스캔**

| # | 요건 | 설명 |
| --- | --- | --- |
| D-TS-1 | FTP 폴더 접근 가능 | `https://www.3gpp.org/ftp/specs/archive/38_series/{specNumber}/` 에서 파일 목록을 조회할 수 있어야 한다. HTML 디렉토리 리스팅을 BeautifulSoup으로 파싱하여 `<a>` 링크에서 ZIP 파일명을 추출한다 |
| D-TS-2 | 파일명→버전 파싱 | FTP 파일명 패턴: `{specPrefix}-{version}.zip` (예: `38473-j20.zip`). specPrefix는 specNumber에서 `.` 제거 (38.473 → 38473). version은 알파벳순 정렬로 최신을 판별 (j20 > j10 > i00). 상태 정보의 마지막 처리 버전과 FTP 최신 버전을 비교하여 변경 여부를 판별한다 |
| D-TS-3 | 변경 TS 목록 산출 | 버전이 변경된 TS 번호 목록을 자동 산출하여 Task TS-0의 실행 파라미터로 사용한다 |
| D-TS-4 | 다운로드 + 배치 | 변경 TS의 ZIP을 다운로드 → 해제 → DOCX 추출 → TS DOCX 입력 디렉토리에 배치. 기존 DOCX는 새 버전으로 덮어쓰기 |

**CR 파이프라인 — Phase-10 연동 + Portal 크롤링**

| # | 요건 | 설명 |
| --- | --- | --- |
| D-CR-1 | Phase-10 완료 상태 확인 | Phase-10의 상태 정보에서 대상 회의의 처리 완료 여부를 확인한다 |
| D-CR-2 | Task TS-1 완료 확인 | Task TS-1의 상태 정보에서 Section 노드가 최신 상태인지 확인한다 |
| D-CR-3 | Portal 크롤링 | 3GPP Portal (`ChangeRequests.aspx`)에서 대상 회의의 CR 메타데이터를 수집한다. Phase-0 Step-2의 크롤링 패턴을 재사용한다 |
| D-CR-4 | TSG FTP 다운로드 | CR 메타데이터에서 TSG TDoc 다운로드 URL을 추출하고, TSG FTP (`tsg_ran/TSG_RAN/`)에서 ZIP을 다운로드 → 해제 → CR DOCX 추출. FTP에서 파일 미존재 시 해당 CR 건너뜀 + 로그 기록 |

> CR 파이프라인은 FTP 스캔 기반 자동 감지가 아니라, Phase-10 완료를 트리거로 운영자가 수동 실행하는 것이 기본이다.
>

**TR 파이프라인 — FTP 스캔 + TRImpact CSV 확인**

| # | 요건 | 설명 |
| --- | --- | --- |
| D-TR-1 | FTP 폴더 접근 가능 | `https://www.3gpp.org/ftp/specs/archive/38_series/{trNumber}/` 에서 파일 목록을 조회할 수 있어야 한다. TS(D-TS-1)와 동일한 FTP 루트 + 동일한 파싱 메커니즘 |
| D-TR-2 | TRImpact CSV 존재 확인 | 신규 TR의 경우, TRImpact CSV에 해당 TR의 영향 분석이 추가되어 있어야 한다. 미존재 시 경고 보고 |
| D-TR-3 | 파일명→버전 파싱 | FTP 파일명 패턴: `{trPrefix}-{version}.zip` (예: `38821-g20.zip`). TS(D-TS-2)와 동일한 파싱 메커니즘. 상태 정보의 마지막 처리 버전과 비교하여 변경 여부를 판별한다 |
| D-TR-4 | 신규 TR 감지 | 설정의 TR 대상 범위 vs FTP `archive/38_series/` 전체 스캔을 대조하여, 대상 범위에 미등록된 TR을 신규 TR로 탐지한다. 신규 TR 처리 전 TRImpact CSV 갱신이 필요하다 (D-TR-2) |
| D-TR-5 | 다운로드 + 배치 | 변경/신규 TR의 ZIP을 다운로드 → 해제 → DOCX 추출 → TR DOCX 입력 디렉토리에 배치. 기존 DOCX는 새 버전으로 덮어쓰기. |

---

## Step-3 Task 상세 정의

### 3.0 전체 흐름

**TS 파이프라인**: Task TS-0 (수집) → TS-1 (KG) → TS-2 (VDB) — 순차
**CR 파이프라인**: Task CR-0 (수집) → CR-1 (KG) → CR-2 (VDB) — 순차
**TR 파이프라인**: Task TR-0 (수집) → TR-1 (KG) → TR-2 (VDB) — 순차

각 파이프라인은 독립 실행 가능하다. 파이프라인 간 의존성은 Step-0 §0.4에서 정의한다.

> Task 0(수집)은 독립 실행도 가능하다. 수집만 먼저 실행하고, KG·VDB 적재를 나중에 실행하는 운용 패턴을 지원한다.
>

---

### 3.1 Task TS-0: TS 데이터 수집

| 항목 | 내용 |
| --- | --- |
| **역할** | 3GPP FTP에서 대상 TS의 최신 ZIP을 다운로드하고, 해제하여 DOCX를 입력 경로에 배치. Phase-0 Step-3 수집 패턴을 재사용한다 |
| **선행 조건** | FTP 접근 가능 (§2.4 D-TS-1) |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 TS 번호 목록 | 실행 파라미터 (--auto 시 변경 감지로 자동 산출) |
| TS FTP 루트 URL | 설정 항목 (`https://www.3gpp.org/ftp/specs/archive/38_series/`) |
| TS DOCX 입력 경로 | 설정 항목 (TS DOCX 입력 디렉토리, Spec번호별 하위 폴더) |

**처리 단계**

| 단계 | 설명 |
| --- | --- |
| 1. FTP 스캔 | `{FTP루트}/{specNumber}/` 디렉토리에서 ZIP 파일명 목록을 HTML 파싱으로 추출 |
| 2. 최신 버전 판별 | ZIP 파일명에서 version 추출, 알파벳순 정렬로 최신 결정 (예: j20 > j10) |
| 3. 변경 판별 | 상태 정보의 마지막 처리 버전과 비교. 변경 없으면 해당 TS 건너뜀 |
| 4. 다운로드 | requests로 ZIP 다운로드 (소규모, aria2c 불필요). TLS 검증은 §2.1 적용 |
| 5. 해제 + 배치 | ZIP 해제 → DOCX 추출 → 입력 경로에 배치 (기존 파일 덮어쓰기) |

**출력**

| 항목 | 설명 |
| --- | --- |
| TS DOCX 파일 | 입력 경로에 배치된 최신 버전 DOCX |
| 수집 결과 보고 | 수집 성공 TS 목록, 건너뛴 TS(변경 없음), 실패 TS(FTP 접근 오류 등) |

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| FTP 접근 불가 | 파이프라인 중단. 운영자에게 FTP 연결 오류 보고 |
| 특정 TS FTP 폴더 미존재 | 해당 TS 건너뜀. 건너뛴 목록 보고. 나머지 TS 계속 진행 |
| ZIP 다운로드 실패 | 재시도(최대 3회) 후 실패 시 해당 TS 건너뜀 |
| ZIP 해제 오류 | 해당 TS 건너뜀. 오류 원인 보고 |

---

### 3.2 Task TS-1: TS 구조 KG 반영

| 항목 | 내용 |
| --- | --- |
| **역할** | 신규 TS DOCX의 release를 cover page에서 판정하고, source release 디렉토리 동기화 → Phase-3 release-aware 전체 재파싱 → 해당 (spec, release) 스코프의 기존 노드 삭제 → 새 버전 노드 적재 → 외부 엣지 repoint. release-aware corpus에서 "삭제 후 재적재"는 (spec, release) 스코프로만 수행하여 타 release 변형을 보존한다 |
| **선행 조건** | Task TS-0 완료 (DOCX 배치 완료). Phase-1 Spec 노드 존재. KG 연결 정보 준비 완료 |

**release 판정과 가드** (적재 전 사전 차단)

| 가드 | 내용 |
| --- | --- |
| release 판정 | cover page "(Release N)" 마커가 정본. 마커가 제목 줄 끝 인라인이라 미검출되면 같은 cover의 버전 major로 fallback (발행 spec은 버전 major = release 번호) |
| 버전 판정 불가 | cover에서 버전을 읽지 못하면 다운그레이드 비교가 불가하므로 보수적으로 건너뜀 |
| draft 가드 | 버전 major < 15는 미발행 draft 번호 체계(0.x/1.x/2.x) — release-aware corpus는 발행판 기준이므로 건너뜀 |
| 다운그레이드 가드 | `source`의 동일 release 디렉토리에 더 최신 버전이 있으면 입력이 stale(TS-0 미실행 등) — 덮어쓰면 corpus 회귀이므로 건너뛰고 TS-0 재실행 안내 |
| 구버전 정리 | 동기화할 때 `source` release 디렉토리의 구버전 파일(docx·doc, 새 버전과 stem 이 다른 zip)을 지우고, 지우는 `.doc` 의 변환본(`derived` 짝 디렉토리의 같은 stem `.docx`)도 함께 지운다. 파서는 두 슬롯을 합쳐 읽으므로 변환본이 남으면 구버전 본문이 새 버전과 한 release 에 섞인다 |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 TS 번호 목록 | Task TS-0 수집 결과 (수집 성공 TS만) 또는 실행 파라미터 |
| TS DOCX 파일 | 설정 항목 TS DOCX 입력 경로 (Spec번호별 하위 폴더) |
| KG 연결 정보 | 설정 항목 |

**출력 명세**

| 항목 | 설명 |
| --- | --- |
| Section 노드 | 대상 (spec, release)의 전체 Section. 해당 release-변형 Spec(`specNumber`+`specRelease`)에 `belongsToSpec`으로 연결된 기존 Section만 일괄 삭제한 후, 새 버전에서 파싱한 Section을 신규 생성 (타 release 변형의 Section은 보존). 식별 기준: `sectionId` (`{specNumber}-{Rel-NN}-{sectionNumber}`) |
| Section 계층 관계 | `hasSection` (Spec→최상위 Section), `hasSubSection`/`parentSection` (부모↔자식), `belongsToSpec` (Section→Spec) |
| Section 참조 관계 | `referencesSection`/`referencedBySection` (Section 간 참조) |
| TSTable 노드 | 대상 TS의 테이블. 기존 TSTable도 함께 삭제 후 신규 생성. 식별 기준: `tableId` (`{specNumber}-{Rel-NN}-T{tableNumber}`) |
| TSTable → Section 관계 | `tableInSection`/`containsTable` |
| TSFigure 노드 | 대상 TS의 그림. 기존 TSFigure도 함께 삭제 후 신규 생성. 식별 기준: `figureId` (`{specNumber}-{Rel-NN}-F{figureNumber}`) |
| TSFigure → Section 관계 | `figureInSection`/`containsFigure` |

> **KG "삭제 후 재적재" 전략의 이유**: TS 버전 갱신 시 Section이 추가·삭제·번호 변경될 수 있다. MERGE(생성 또는 갱신)만 수행하면 구버전에만 존재하던 Section 노드가 KG에 orphan으로 남는다. (spec, release) 범위의 기존 노드를 지운 뒤 새 구조를 적재하며, 다른 release 변형은 삭제 대상에서 제외한다. VDB(TS-2)는 새 포인트를 먼저 적재한 뒤 새 세대에 없는 기존 포인트만 지우는 순서를 쓴다.
>
>
> **실행 순서**: (1) 전 대상의 release 판정·가드·`source` 동기화·외부 엣지 capture (2) Phase-3 release-aware 전체 재파싱 subprocess — 갱신 spec의 release-키 파싱 산출 존재를 확인 (3) 확인 성공 후 (spec, release) 스코프 KG 삭제 (4) 적재 (5) 외부 엣지 repoint. 재파싱 성공과 대상 산출물의 Section 존재를 확인한 뒤 KG 삭제를 시작한다. 삭제와 같은 트랜잭션에서 대상 스코프 사본을 저장하고, 적재 완료 전 실패하면 그 사본으로 복원을 시도한다. 복원 결과와 실패 원인을 확인해야 하며, source 동기화까지 함께 되돌리는 동작은 아니다. 부분 파싱(갱신 spec만)을 쓰지 않는 이유: 타 spec→갱신 spec의 referencesSection 해소가 구버전 섹션 집합 기준으로 남아 소멸 섹션을 참조하게 된다.
>
> **TS별 독립 처리**: 복수 TS를 처리할 때, release 판정·가드·capture는 TS별 독립이며 특정 TS가 실패해도 나머지 TS는 계속 진행한다. 실패한 TS만 목록에 기록하여 운영자가 해당 TS만 재실행할 수 있다.
>
> **CR·TR 관계 영향 (capture→repoint 내장)**: TS-1이 Section 노드를 삭제하면 `modifiesSection`(Phase-4 CR→Section)·`impactsSection`(Phase-5 TRImpact→Section)·`hasComponentSection`·`definedInSection`·이메일 phase-3 의 `ANCHORS`(EmailMessage→Section) 등 비-구조 외부 엣지가 함께 끊어진다. Phase-4 JSON-LD가 legacy sectionId 형식이라 CR·TR 파이프라인 재실행으로는 복구되지 않으므로, TS-1이 삭제 전 외부 엣지를 capture(로그 영속화 포함)하고 재적재 후 동일 sectionNumber의 신규 Section으로 repoint한다 (migrate_to_release_aware.py 선례 패턴의 (spec, release) 스코프 내장). 새 버전에서 renumber·삭제된 절을 가리키던 엣지만 drop되며 drop 절 번호가 보고된다. 삭제 직전 capture를 `ts1-edge-capture/{spec}_{release}.pending.json`으로 남기고 repoint가 끝난 뒤 지우므로, 삭제 뒤 실패한 실행의 엣지는 다음 실행이 pending을 합쳐 함께 repoint한다(src 노드가 사라졌거나 라벨이 달라진 엣지는 잇지 않고 미연결 수로 보고). pending을 읽지 못하면 그 spec은 삭제하지 않고 실패로 남긴다. 같은 메시지와 절 사이에 여러 개 존재할 수 있는 `ANCHORS`는 이메일 적재기의 MERGE 키(`context_chunk_id`, `entity_URI`)로 하나씩 옮겨, 평행 엣지를 하나로 합치지 않는다.
>

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| KG 연결 불가 | 파이프라인 중단. 운영자에게 연결 오류 보고 |
| KG 기존 노드 삭제 실패 | 해당 TS 중단 (KG 부분 삭제 위험). 실패 TS 기록 후 나머지 TS는 계속 진행 |
| TS DOCX 파일 미존재 | 해당 TS 건너뜀 (KG 삭제 미시작). 건너뛴 목록 보고 |
| TS DOCX 파싱 오류 | 해당 TS 건너뜀 (KG 삭제 미시작). 파싱 실패 원인 보고 |
| 개별 노드 적재 실패 (삭제 후 적재 중) | 삭제 직전 사본으로 대상 스코프 복원을 시도하고 `kg_restored_scopes`·`kg_absent_scopes`와 실패 원인을 기록한다. source 동기화는 별도로 남으며, 실패한 Task를 다시 실행한다 |

---

### 3.3 Task TS-2: TS 벡터 검색 반영

| 항목 | 내용 |
| --- | --- |
| **역할** | 대상 TS의 Section 본문을 청크·임베딩하여 VDB에 적재. 변경 TS의 새 포인트를 먼저 적재한 뒤, 새 세대에 없는 기존 포인트만 삭제 |
| **선행 조건** | Task TS-1 성공 완료. VDB 연결 정보 준비 완료 |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 TS 번호 목록 | Task TS-1과 동일 |
| TS DOCX 파일 | Task TS-1과 동일 입력 경로 |
| VDB 연결 정보 | 설정 항목 |
| KG 연결 정보 | 설정 항목 (Section 메타데이터 조회에 필요) |

**출력 명세**

| 항목 | 설명 |
| --- | --- |
| VDB 포인트 | TS Section별 임베딩 벡터 + sectionId·specNumber 등 메타데이터 (메타데이터 스키마: Phase-7 §3.3 참조). Qdrant 컬렉션: `WG TS Section VDB` |

> **VDB 증분 전략**: TS의 Section 구조는 버전 갱신 시 대폭 변경될 수 있다 (Section 추가·삭제·번호 변경). 따라서 변경 TS의 새 포인트를 먼저 적재하고(포인트 id가 chunkId의 결정적 함수라 같은 chunk는 덮어쓰인다), `specNumber` 메타데이터 필터 + `must_not releaseAware` + `must_not` 새 세대 id로 남은 기존 포인트를 일괄 삭제한다. 이 "새 세대 적재 후 나머지 정리" 전략은 정리가 성공한 대상 범위에서 구버전에만 있던 포인트를 제거하며, 임베딩이 하나라도 실패하면 아무것도 쓰지 않아 기존 포인트를 그대로 둔다. release-aware 가산 포인트(과거 release divergent 절, `releaseAware=true`)는 TS-2 갱신 대상이 아니므로 must_not 필터로 보호된다 — 가산 측 갱신은 phase-7의 release 그룹핑 파서와 release 포인트 로더 재실행(수동 절차, chunkId 기반 멱등 upsert)으로 수행한다.
>

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| VDB 연결 불가 | 파이프라인 중단. 운영자에게 연결 오류 보고 |
| 나머지 기존 포인트 정리 실패 | 해당 TS를 실패로 기록 (새 포인트는 이미 적재되어 기존 포인트와 함께 남고, 재실행 시 정리된다). 나머지 TS는 계속 진행 |
| 임베딩 생성 실패 | 해당 TS의 새 포인트 적재·기존 포인트 정리를 시작하지 않고 실패 목록에 기록. 다른 TS는 계속 처리 |
| 임베딩·적재 실패 (정리 전) | 기존 포인트를 지우지 않으므로 해당 TS는 이전 세대로 남는다 (적재 도중 실패면 같은 chunk 일부가 새 포인트로 덮어쓰인 상태). 실패 TS 기록 후 나머지 TS는 계속 진행. 완료 후 실패 TS 목록 보고 |

> **TS별 독립 처리**: 각 TS에서 임베딩을 준비하고 새 포인트 적재→기존 포인트 정리 순서로 처리한다. 특정 TS가 실패해도 나머지 TS는 계속 진행한다.
>

---

### 3.4 Task CR-0: CR 데이터 수집

| 항목 | 내용 |
| --- | --- |
| **역할** | 3GPP Portal 크롤링으로 대상 회의의 CR 메타데이터를 수집하고, TSG FTP에서 CR DOCX를 다운로드하여 입력 경로에 배치. Phase-0 Step-2 수집 패턴을 재사용한다 |
| **선행 조건** | Phase-10 완료 (해당 회의 처리 완료). Portal 및 FTP 접근 가능 |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 회의 식별자 | 실행 파라미터 |
| CR Portal URL | 설정 항목 |
| CR TSG FTP URL | 설정 항목 |
| CR DOCX 입력 경로 | 설정 항목 (§2.1 CR DOCX 입력 경로) |

**처리 단계**

| 단계 | 설명 |
| --- | --- |
| 1. Portal 크롤링 | 3GPP Portal에서 대상 회의의 CR 메타데이터 수집 (cr_list.csv에 증분 추가) |
| 2. 다운로드 URL 추출 | 메타데이터에서 TSG TDoc 다운로드 URL 추출 |
| 3. TSG ZIP 다운로드 | FTP에서 TSG ZIP 다운로드. 기존에 수집된 파일은 건너뜀 (증분) |
| 4. 해제 + 배치 | ZIP 해제 → CR DOCX 추출 → 입력 경로에 배치 |

**출력**

| 항목 | 설명 |
| --- | --- |
| CR DOCX 파일 | 입력 경로에 배치된 CR 문서 |
| 수집 결과 보고 | 수집 성공 CR 수, 건너뛴 CR(FTP 파일 미존재), 실패 CR |

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| Portal 접근 불가 | 파이프라인 중단. 운영자에게 Portal 연결 오류 보고 |
| TSG FTP 접근 불가 | 파이프라인 중단. 운영자에게 FTP 연결 오류 보고 |
| 특정 TSG ZIP 미존재 (FTP 파일 삭제됨) | 해당 CR 건너뜀. 건너뛴 목록 보고. 나머지 CR 계속 진행 |
| ZIP 해제 오류 | 해당 CR 건너뜀. 오류 원인 보고 |

> **CR 수집 커버리지 제약**: FTP에서 오래된 TSG 파일이 삭제되어 있는 경우 해당 CR은 수집 불가. Phase-0 Step-2와 동일한 제약. 수집 불가 CR은 건너뛰고 로그에 기록한다.
>

---

### 3.5 Task CR-1: CR 본문 KG 반영

| 항목 | 내용 |
| --- | --- |
| **역할** | 대상 회의의 CR DOCX를 파싱하여 Phase-4 클래스(CRPack, CR 확장 속성)를 KG에 증분 적재. CR form 헤더(reasonForChange, summaryOfChange, clausesAffected 등)와 modifiesSection 관계를 생성 |
| **선행 조건** | Task CR-0 완료 (CR DOCX 배치 완료). Phase-10 Task 2 완료 (CR TDoc 노드 존재). Task TS-1 완료 (Section 노드 존재). KG 연결 정보 준비 완료 |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 회의 식별자 | 실행 파라미터 |
| CR DOCX 파일 | Task CR-0 수집 결과 (설정 항목 CR DOCX 입력 경로) |
| KG 연결 정보 | 설정 항목 |

**출력 명세**

| 항목 | 설명 |
| --- | --- |
| CRPack 노드 | Cover Sheet 단위 묶음. 이미 존재하면 갱신 (멱등). 식별 기준: `crPackId` (`RP-XXXXXX` 패턴) |
| CR 확장 속성 | 기존 CR TDoc 노드(Phase-1에서 생성됨)에 Phase-4 확장 속성 추가: `reasonForChange`, `summaryOfChange`, `consequencesIfNotApproved`, `clausesAffected`, `category` 등 |
| modifiesSection 관계 | CR → Section. `clausesAffected` 필드를 파싱하여 Section 노드(`sectionId`)와 연결 |
| affectsCoreSpec·affectsTestSpec·affectsOMSpec 관계 | CR → Spec. CR form "Other specs affected" 필드에서 파싱. 대상 Spec이 Phase-1에 없으면 동적 생성 (Phase-4 §8 참조) |
| CRPack → CR 관계 | CRPack이 포함하는 CR 목록 (`hasCR`/`belongsToCRPack`) |

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| KG 연결 불가 | 파이프라인 중단. 운영자에게 연결 오류 보고 |
| Phase-10 미완료 (CR TDoc 노드 미존재) | 파이프라인 실행 거부. Phase-10 선행 완료 안내 |
| Section 노드 미존재 (TS 파이프라인 미완료) | modifiesSection 관계 생성 건너뜀. 경고 보고. 나머지 적재는 계속 진행 |
| CR DOCX 파일 미존재 | 해당 CR 건너뜀. 건너뛴 목록 보고 |
| CR form 파싱 오류 | 해당 CR 건너뜀. 파싱 실패 원인 보고 |
| 개별 노드 적재 실패 | 실패 항목 기록 후 계속 진행. 완료 후 실패 목록 보고 |

---

### 3.6 Task CR-2: CR 벡터 검색 반영

| 항목 | 내용 |
| --- | --- |
| **역할** | 대상 회의의 CR DOCX를 청크·임베딩하여 VDB에 적재 |
| **선행 조건** | Task CR-1 성공 완료. VDB 연결 정보 준비 완료 |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 회의 식별자 | Task CR-1과 동일 |
| CR DOCX 파일 | Task CR-1과 동일 입력 경로 |
| VDB 연결 정보 | 설정 항목 |
| KG 연결 정보 | 설정 항목 (CR 청크 메타데이터 enrichment에 필요: KG에서 category, workItem, clausesAffected→sectionIds 등을 조회하여 VDB 포인트 메타데이터에 첨부) |

**출력 명세**

| 항목 | 설명 |
| --- | --- |
| VDB 포인트 | CR 청크별 임베딩 벡터 + tdocNumber·category·workItem·clausesAffected 등 메타데이터 (메타데이터 스키마: Phase-8 §3.3 참조). Qdrant 컬렉션: `WG CR Chunk VDB` |

> **VDB 증분 전략**: CR은 회의 단위로 처리된다. Phase-10 Task 4와 동일하게 chunkId 기반 upsert를 사용한다. CR 청크의 chunkId 스키마는 Phase-8 §3.5를 따른다 (예: `{tdocNumber}-header`, `{tdocNumber}-body-{NNN}`). CR-2는 이 chunkId로 신규 포인트를 생성하거나 같은 ID의 포인트를 갱신한다. 기존 ID가 새 파싱 결과에서 사라지는 경우의 정리와 전체 재생성 비용은 이 upsert 설명에 포함하지 않는다.
>

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| VDB 연결 불가 | 파이프라인 중단. 운영자에게 연결 오류 보고 |
| 임베딩 생성 실패 | 재시도 후 실패 시 해당 청크 건너뜀. 건너뛴 목록 기록 |
| 개별 포인트 적재 실패 | 실패 항목 기록 후 계속 진행. 완료 후 실패 목록 보고 |

---

### 3.7 Task TR-0: TR 데이터 수집

| 항목 | 내용 |
| --- | --- |
| **역할** | 3GPP FTP에서 대상 TR의 최신 ZIP을 다운로드하고, 해제하여 DOCX를 입력 경로에 배치 |
| **선행 조건** | FTP 접근 가능 (§2.4 D-TR-1) |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 TR 번호 목록 | 실행 파라미터 (--auto 시 변경 감지로 자동 산출) |
| TR FTP 루트 URL | 설정 항목 (TS와 동일: `https://www.3gpp.org/ftp/specs/archive/38_series/`) |
| TR DOCX 입력 경로 | 설정 항목 (TR DOCX 입력 디렉토리, TR번호별 하위 폴더) |

**처리 단계**

| 단계 | 설명 |
| --- | --- |
| 1. FTP 스캔 | `{FTP루트}/{trNumber}/` 디렉토리에서 ZIP 파일명 목록을 HTML 파싱으로 추출. TS-0과 동일 메커니즘 |
| 2. 최신 버전 판별 | ZIP 파일명에서 version 추출, 알파벳순 정렬로 최신 결정 |
| 3. 변경/신규 판별 | 상태 정보와 비교. 변경 없으면 해당 TR 건너뜀. 신규 TR이면 TRImpact CSV 갱신 필요 알림 |
| 4. 다운로드 | requests로 ZIP 다운로드. TLS 검증은 §2.1 적용 |
| 5. 해제 + 배치 | ZIP 해제 → DOCX 추출 → 입력 경로에 배치 (기존 파일 덮어쓰기) |

**출력**

| 항목 | 설명 |
| --- | --- |
| TR DOCX 파일 | 입력 경로에 배치된 최신 버전 DOCX |
| 수집 결과 보고 | 수집 성공 TR 목록, 건너뛴 TR(변경 없음), 신규 TR 감지 알림, 실패 TR |

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| FTP 접근 불가 | 파이프라인 중단. 운영자에게 FTP 연결 오류 보고 |
| 특정 TR FTP 폴더 미존재 | 해당 TR 건너뜀. 건너뛴 목록 보고. 나머지 TR 계속 진행 |
| ZIP 다운로드 실패 | 재시도(최대 3회) 후 실패 시 해당 TR 건너뜀 |
| ZIP 해제 오류 | 해당 TR 건너뜀. 오류 원인 보고 |
| 신규 TR 감지 + TRImpact CSV 미갱신 | 수집은 완료. 경고 보고: "신규 TR {trNumber} 감지. TRImpact CSV 갱신 후 TR-1 실행 필요" |

---

### 3.8 Task TR-1: TR 메타데이터 KG 반영

| 항목 | 내용 |
| --- | --- |
| **역할** | 대상 TR DOCX를 파싱하여 Phase-5 클래스(TechnicalReport·TRImpact)를 KG에 증분 적재. TRImpact CSV에서 TR→TS 영향 관계를 읽어 KG에 반영 |
| **선행 조건** | Task TR-0 완료 (DOCX 배치 완료). Task TS-1 완료 (Section 노드 존재, impactsSection 관계에 필요). KG 연결 정보 준비 완료 |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 TR 번호 목록 | Task TR-0 수집 결과 (수집 성공 TR만) 또는 실행 파라미터 |
| TR DOCX 파일 | 설정 항목 TR DOCX 입력 경로 (TR번호별 하위 폴더) |
| TRImpact CSV | 설정 항목 경로 (TR 입력 디렉토리 내 tr_impact_mapping.csv) |
| KG 연결 정보 | 설정 항목 |

> **TRImpact 현행 입력과 근거 판정**: [TR-1 실행기](../../../../../../../scripts/tsg/RAN/formal/RAN3/phase-11/tasks/tr_kg.py)는 원래 CSV 주장을 읽는 Phase-5 생성기를 호출한다. 생성기는 [공통 원문 근거 계약](../../../../../build/standards/tr_source_evidence_contract.md)에 따라 주장 신원과 판정·검증 기록을 보존하고 검증된 인과 대상과 후보 대상을 구분한다. TSG_RAN의 별도 [grounded 판정기](../../../../../../../scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/05_adjudicate_grounded_impact.py)는 저장된 검색 근거에 고정 규칙을 적용하며 런타임 LLM을 호출하지 않는다. 아래 입력 관리와 전환 판단은 설계 당시 기록이다: 신규 TR 추가 시 해당 TR의 영향 항목이 입력에 있어야 TRImpact 관계가 생성되고(없으면 TechnicalReport 노드만 생성), 기존 TR 버전 갱신(Draft→Completed)에서는 입력 수정이 불필요하다. 5-WG grounded 전환은 기존 CSV 관계를 유지한 채 근거 판정을 비교·측정한다. grounded TopicalCandidate 재현 결과가 기존 CSV 관계의 의미를 모두 재현하지 못해 입력 전환을 보류한 기록이며, 현행 근거 판정은 공통 계약을 따른다.
>

**출력 명세**

| 항목 | 설명 |
| --- | --- |
| TechnicalReport 노드 | 대상 TR. 이미 존재하면 갱신 (멱등). 식별 기준: `trNumber` |
| TechnicalReport 속성 | `trNumber`, `trVersion`, `trTitle`, `trStatus`, `scope`, `conclusions`, `targetRelease` 등. 상세: Phase-5 Step 5 참조 |
| TRImpact 노드 | TR→TS 영향 관계. 이미 존재하면 갱신 (멱등). 식별 기준: `trImpactId` (`{trNumber}-{specNumber}[-S{section}]`) |
| TRImpact 관계 | `impactOfTR` (TRImpact→TR), `impactsSpec` (TRImpact→Spec), `impactsSection` (TRImpact→Section, 존재하는 경우) |
| TR 간 참조 관계 | `referencesTR`/`referencedByTR` (TR→TR) |
| TR → WorkItem 관계 | `relatedToWorkItem` (존재하는 경우) |

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| KG 연결 불가 | 파이프라인 중단. 운영자에게 연결 오류 보고 |
| TR DOCX 파일 미존재 | 해당 TR 건너뜀. 건너뛴 목록 보고 |
| TR DOCX 파싱 오류 | 해당 TR 건너뜀. 파싱 실패 원인 보고 |
| TRImpact CSV 미존재 | 파이프라인 중단. 운영자에게 보고 |
| TRImpact CSV에 해당 TR 미등록 | 경고 보고. TechnicalReport 노드는 생성하되 TRImpact 관계 미생성 |
| Section 노드 미존재 (impactsSection 대상) | impactsSection 관계 건너뜀. 경고 보고. 나머지 적재는 계속 진행 |
| 개별 노드 적재 실패 | 실패 항목 기록 후 계속 진행. 완료 후 실패 목록 보고 |

---

### 3.9 Task TR-2: TR 벡터 검색 반영

| 항목 | 내용 |
| --- | --- |
| **역할** | 대상 TR DOCX의 Section 본문을 청크·임베딩하여 VDB에 적재 |
| **선행 조건** | Task TR-1 성공 완료. VDB 연결 정보 준비 완료 |

**입력**

| 항목 | 출처 |
| --- | --- |
| 대상 TR 번호 목록 | Task TR-1과 동일 |
| TR DOCX 파일 | Task TR-1과 동일 입력 경로 |
| VDB 연결 정보 | 설정 항목 |

> Phase-9은 TR Section 노드가 KG에 없으므로, trNumber 단위로만 KG 연결하고 Section 내부는 VDB 메타데이터(`trSectionId`)로 관리한다. 따라서 TR-2는 KG 연결 정보가 불필요하다 (TS-2·CR-2와 다른 점).
>

**출력 명세**

| 항목 | 설명 |
| --- | --- |
| VDB 포인트 | TR Section별 임베딩 벡터 + trNumber·trSectionId 등 메타데이터 (메타데이터 스키마: Phase-9 §3.3 참조). Qdrant 컬렉션: `WG TR Section VDB` |

> **VDB 증분 전략**: 변경 TR의 새 포인트를 먼저 적재한 뒤, `trNumber` 메타데이터 필터 + `must_not releaseAware` + `must_not` 새 세대 id로 남은 기존 포인트만 삭제한다. 임베딩이 하나라도 실패하면 아무것도 쓰지 않는다. per-TR 순회 구조(Phase-9 파서가 TR 단위로 독립 처리)를 활용한다.
>

**실패 처리**

| 실패 유형 | 처리 방법 |
| --- | --- |
| VDB 연결 불가 | 파이프라인 중단. 운영자에게 연결 오류 보고 |
| 나머지 기존 포인트 정리 실패 | 해당 TR을 실패로 기록 (새 포인트는 이미 적재되어 기존 포인트와 함께 남고, 재실행 시 정리된다). 나머지 TR은 계속 진행 |
| 임베딩 생성 실패 | 해당 TR의 새 포인트 적재·기존 포인트 정리를 시작하지 않고 실패 목록에 기록. 다른 TR은 계속 처리 |
| 임베딩·적재 실패 (정리 전) | 기존 포인트를 지우지 않으므로 해당 TR은 이전 세대로 남는다 (적재 도중 실패면 같은 chunk 일부가 새 포인트로 덮어쓰인 상태). 실패 TR 기록 후 나머지 TR은 계속 진행. 완료 후 실패 TR 목록 보고 |

> **TR별 독립 처리**: 각 TR에서 임베딩을 준비하고 새 포인트 적재→기존 포인트 정리 순서로 처리한다. 적재와 정리는 별도 요청이며 부분 적재를 되돌리는 트랜잭션은 아니다. 특정 TR이 실패해도 나머지 TR은 계속 진행한다.
>

---

### 3.10 멱등 적재 메커니즘

Phase-10 §3.5에서 정의한 두 패턴을 재사용한다.

**KG 적재 (Task CR-1·TR-1) — 생성 또는 갱신 패턴**

| 원칙 | 설명 |
| --- | --- |
| 노드 식별 기준 | Task CR-1: `crPackId` (CRPack, `RP-XXXXXX` 패턴), `tdocNumber` (CR 확장 속성). Task TR-1: `trNumber` (TechnicalReport), `trImpactId` (TRImpact) |
| 존재 시 | 속성 값을 갱신. 노드를 새로 생성하지 않음 |
| 미존재 시 | 노드 신규 생성 |
| 관계 | 방향·타입·키가 동일한 관계가 이미 존재하면 생성하지 않음 |

**KG 적재 (Task TS-1) — 삭제 후 재적재 패턴**

| 원칙 | 설명 |
| --- | --- |
| 대상 범위 | `belongsToSpec` 관계로 대상 (spec, release)에 속한 Section·TSTable·TSFigure 노드를 특정 |
| 기존 노드 처리 | §3.2에서 준비한 대상 (spec, release)의 Section·TSTable·TSFigure 노드와 관련 관계를 삭제 |
| 새 노드 적재 | 삭제 전에 생성·확인한 파싱 결과로 노드와 관계를 적재 |

> **TS-1이 MERGE가 아닌 삭제 후 재적재를 사용하는 이유**: TS 버전 갱신 시 Section이 추가·삭제·번호 변경될 수 있다. MERGE 패턴은 구버전에만 존재하던 Section 노드를 삭제하지 않으므로, KG에 orphan 노드가 남는다. CR·TR은 이 문제가 발생하지 않는다 — CR은 역사적 기록이므로 삭제 대상이 없고, TR은 Section 노드가 KG에 없기 때문이다.
>

> **역관계 자동 생성**: KG 적재 시 정방향 관계 생성과 함께 역관계를 자동 생성한다. Task CR-1: `modifiedByCR` ← `modifiesSection`, `hasCR` ← `belongsToCRPack`. Task TR-1: `impactOfTR` ← `hasTRImpact`, `specImpactedBy` ← `impactsSpec`, `sectionImpactedBy` ← `impactsSection`, `hasRelatedTR` ← `relatedToWorkItem`, `referencedByTR` ← `referencesTR`.
>

**VDB 적재 (Task TS-2·CR-2·TR-2)**

| 원칙 | 설명 |
| --- | --- |
| 대상 범위 | TS-2: `specNumber` 필터 + `must_not releaseAware`로 legacy 포인트만 교체 (release-aware 가산 포인트 보호). CR-2: chunkId 기반 upsert (Phase-10 Task 4와 동일). TR-2: `trNumber` 필터 + `must_not releaseAware` 범위의 legacy 포인트만 교체 |
| 기존 포인트 처리 | TS-2·TR-2: 새 포인트 적재 뒤, 대상 범위에서 새 세대 id에 없는 기존 포인트만 삭제. CR-2: chunkId 일치 시 갱신 (upsert) |
| 새 포인트 적재 | TS-2·TR-2: 정리보다 먼저 새 포인트를 적재 (같은 chunk는 결정적 id로 덮어씀). CR-2: 미존재 시 신규 생성 (upsert) |

> **TS-2·TR-2의 교체(적재 후 정리) vs CR-2의 upsert**: TS·TR은 버전 갱신 시 문서 구조가 변경(Section 추가·삭제·번호 변경)될 수 있으므로, 새 포인트를 먼저 적재하고 대상 범위에서 새 세대에 없는 기존 포인트를 정리한다. 정리가 성공하면 그 범위의 구버전 전용 포인트가 제거된다. CR-2는 Phase-10 Task 4와 동일한 chunkId 기반 upsert를 사용한다.
>

---

## Step-4 실행 제어 요건

### 4.1 실행 제어

Phase-10과 동일한 3가지 실행 모드를 사용한다: 수동 지정(기본), 자동 감지, 검증 모드.

**실행 전 유효성 검사**

| # | 검사 항목 | 적용 조건 | 실패 시 |
| --- | --- | --- | --- |
| V-1 | KG·VDB 연결 가능 여부 | 항상 | 실행 거부 |
| V-2 | 실행 파라미터 유효성 (TS/TR 번호가 대상 범위 내, 회의 식별자 형식) | 항상 | 실행 거부. 유효 범위 안내 |
| V-3 | 선행 Task 완료 여부 | Task 단독 실행 시 | 실행 거부. 미완료 Task 안내 |
| V-4 | 파이프라인 간 선행 조건 | CR 파이프라인: Phase-10 완료 + Task TS-1 완료 여부. TR 파이프라인: Task TS-1 완료 여부 | 실행 거부. 선행 파이프라인 안내 |
| V-5 | 벡터 공간 일치 여부 | VDB Task (TS-2·CR-2·TR-2) 실행 포함 시. 파이프라인의 VDB 컬렉션 이름에 선언된 인코더의 차원과 VDB 가 보고하는 그 컬렉션의 실제 벡터 차원을 대조 | 실행 거부 (선언 없음 · 차원 불일치 · VDB 접근 불가). 컬렉션이 아직 없으면 대조할 컬렉션이 없음을 기록하고 통과 |
| V-6 | TRImpact CSV 존재 여부 | TR 파이프라인 실행 시 | 파이프라인 중단. CSV 경로 안내 |
| V-7 | FTP/Portal 접근 가능 여부 | 수집 Task (TS-0·CR-0·TR-0) 실행 시 | 실행 거부. FTP/Portal 연결 오류 안내 |

> V-4는 Phase-11에서 추가된 검사다. Phase-10에는 파이프라인 간 의존성이 없었으나, Phase-11은 3개 파이프라인 간 의존성이 존재한다.
>

> **V-5 는 상태 기록을 보지 않는다**: 상태 정보에 남긴 임베딩 모델 이름은 VDB 에 실제로 실린 벡터를 증명하지 못하고, VDB Task 가 끝난 뒤에만 고쳐지므로 한 번 어긋나면 VDB Task 를 포함한 모든 실행이 V-5 에서 멈추는 교착을 만든다. V-5 는 컬렉션 이름에 선언된 인코더와 VDB 의 해당 컬렉션을 대조한다. 차원 일치는 같은 모델이라는 증명이 아니다. VDB Task는 같은 컬렉션 선언을 기준으로 인코더를 선택한다.
>

#### V-4 (Hard 차단) ↔ Task CR-1/TR-1 Section 미존재 처리 (Soft 경고) 경계 규칙

감사 라운드 3에서 "전자는 Hard 의존, 후자는 Soft 의존" 모순이 지적됨. 두 규칙은 **적용 단계가 다르다**:

| 단계 | 규칙 | 근거 |
| --- | --- | --- |
| 파이프라인 진입 시 사전 검사 (V-4) | TS-1의 전역 완료 **증적** 부재 → **실행 거부 (Hard)**. Hard 기준: `ts_pipeline.state`에 대상 TS 중 하나 이상 `task_ts1.status==COMPLETED` 기록 없음 | §0.4 "CR/TR 파이프라인: Task TS-1 완료" |
| 개별 CR/TR Task 실행 중 (§3.5 / §3.8) | TS-1이 전역 완료 상태(V-4 통과)이지만, 특정 `sectionId`가 KG에 **개별 부재** → 해당 관계 **건너뜀 + 경고 (Soft)** | §3.5 "Section 노드 미존재 → modifiesSection 건너뜀" |

**규칙 R-V4-SOFT 명시**:

1. V-4 통과 조건: `ts_pipeline.state`에 `task_ts1.status==COMPLETED` 기록이 **최소 1건** 존재. 통과 실패 시 Hard 차단(실행 거부).
2. V-4 통과 후, 실제 CR-1/TR-1 실행 중 개별 `sectionId`의 KG 부재는 Soft 경고(건너뜀 + 카운트 기록)로 처리. 정당한 케이스: 대상 CR이 V-4 기준 TS 외의 specNumber(예: Phase-3 범위 밖 TS)를 참조하거나, TS-1 이후 Section 번호가 재매핑되어 구 번호가 orphan화된 경우.
3. Soft 경고 카운트는 `validation_report.json`의 `missing_section_warnings` 필드에 총합 + Top-K 샘플(`sectionId`, `tdocNumber`)로 기록. 임계치 초과(기본 5%) 시 파이프라인 최종 status를 `PARTIAL`로 표시.
4. Hard/Soft 전환 파라미터(`--strict-section-binding`): 운영자가 Soft를 Hard로 승격(관계 누락 0 허용)시키려는 경우 사용. 기본 OFF.

이 규칙으로 `§0.4 Hard + §3.5 Soft` 서술이 "서로 다른 단계에서 각각 적용"되는 것임이 명시되었다.


> V-7은 수집 Task 추가로 인해 신규 정의된 검사다.
>

> **검증 모드**: 검증 모드 동작은 Phase-10 §4.1을 따른다. 검증 모드에서는 KG·VDB 상태를 변경하지 않고 예상 결과만 보고한다. 수집 Task(TS-0·CR-0·TR-0)에서는 FTP/Portal 스캔만 수행하고 실제 다운로드는 하지 않는다. 3개 파이프라인 각각에 대해 독립적으로 검증 모드 실행이 가능하다.
>
- **-auto 모드 상세**

| 파이프라인 | 자동 감지 흐름 |
| --- | --- |
| TS --auto | (1) FTP 스캔 → 대상 TS 전체(Phase-3 범위) 최신 버전 확인 (2) 상태 정보와 비교 → 변경 TS 목록 산출 (3) TS-0(다운로드) → TS-1(KG) → TS-2(VDB) 자동 실행. 변경 없으면 "변경 없음" 보고 후 종료 |
| CR --auto | (1) Phase-10 처리 완료 회의 중 Phase-11 CR 파이프라인 상태 정보(§2.3)에 미등록된 회의를 확인 (2) 미처리 회의 있으면 CR-0(수집) → CR-1(KG) → CR-2(VDB) 실행. 미처리 회의 없으면 "처리 대상 없음" 보고 후 종료 |
| TR --auto | (1) FTP 스캔 → 대상 TR 최신 버전 + 신규 TR 확인 (2) 상태 정보와 비교 → 변경/신규 TR 목록 산출 (3) 신규 TR이면 "TRImpact CSV 갱신 필요" 경고 → 운영자 확인 대기 (4) 확인 후 TR-0(다운로드) → TR-1(KG) → TR-2(VDB) 실행. 변경 없으면 "변경 없음" 보고 후 종료 |

---

### 4.2 결과 관측

파이프라인 실행 완료 후 운영자가 확인하는 수치와 항목이다.

**TS 파이프라인 결과 수치**

| Task | 항목 | 설명 |
| --- | --- | --- |
| TS-0 | 수집 성공 TS 수 | FTP에서 다운로드 성공한 TS 수 |
| TS-0 | 변경 없음 TS 수 | FTP 버전과 상태 정보 버전이 동일하여 건너뛴 수 |
| TS-0 | 수집 실패 TS 수 | FTP 접근 오류 등으로 수집 실패한 수 |
| TS-1 | 처리 TS 수 | 이번 실행에서 처리된 TS 수 |
| TS-1 | KG 삭제 Section 수 | 기존 Section 노드 중 삭제된 수 |
| TS-1 | KG 신규 Section 수 | 새 버전에서 신규 생성된 Section 노드 수 |
| TS-1 | KG TSTable·TSFigure 수 | 적재된 TSTable·TSFigure 노드 수 |
| TS-2 | VDB 삭제 포인트 수 | 기존 포인트 중 삭제된 수 |
| TS-2 | VDB 신규 포인트 수 | 이번 실행에서 새로 적재된 수 |

**CR 파이프라인 결과 수치**

| Task | 항목 | 설명 |
| --- | --- | --- |
| CR-0 | 수집 성공 CR 수 | Portal + FTP에서 수집 성공한 CR 수 |
| CR-0 | 수집 건너뜀 CR 수 | FTP 파일 미존재로 건너뛴 CR 수 |
| CR-1 | 처리 CR 수 | 이번 실행에서 처리된 CR 수 |
| CR-1 | KG CRPack 수 | 적재된 CRPack 노드 수 |
| CR-1 | KG modifiesSection 관계 수 | 생성된 CR→Section 관계 수 |
| CR-1 | Section 미존재 경고 수 | modifiesSection 대상 Section이 KG에 없어 건너뛴 수 |
| CR-2 | VDB 신규 포인트 수 | 이번 실행에서 적재된 CR 청크 포인트 수 |

**TR 파이프라인 결과 수치**

| Task | 항목 | 설명 |
| --- | --- | --- |
| TR-0 | 수집 성공 TR 수 | FTP에서 다운로드 성공한 TR 수 |
| TR-0 | 신규 TR 감지 수 | 기존 목록에 없는 신규 TR 감지 수 |
| TR-0 | 변경 없음 TR 수 | 건너뛴 TR 수 |
| TR-1 | 처리 TR 수 | 이번 실행에서 처리된 TR 수 |
| TR-1 | KG 신규 TechnicalReport 수 | 새로 생성된 TR 노드 수 |
| TR-1 | KG 갱신 TechnicalReport 수 | 이미 존재하여 갱신된 TR 노드 수 |
| TR-1 | KG TRImpact 수 | 적재된 TRImpact 노드 수 |
| TR-1 | TRImpact CSV 미등록 TR 수 | CSV에 영향 분석이 없어 TRImpact 미생성된 TR 수 |
| TR-2 | VDB 삭제 포인트 수 | 기존 포인트 중 삭제된 수 |
| TR-2 | VDB 신규 포인트 수 | 이번 실행에서 새로 적재된 수 |

**상태 정보 갱신 항목**

각 파이프라인 실행 완료 후 자동으로 기록하는 항목이다.

| 항목 | 내용 |
| --- | --- |
| 처리 완료 대상 | 이번 실행에서 성공적으로 완료된 대상 (TS: specNumber + 버전, CR: 회의 식별자, TR: trNumber + 버전) |
| 실패 이력 | 실패한 Task ID, 실패 대상(TS/TR 번호 또는 회의 식별자), 실패 원인. 실패 시에만 기록 |
| Task별 완료 시각 | 각 Task의 시작·완료 시각 (ISO 8601) |
| 처리 결과 수치 | 위 파이프라인별 처리 결과 수치 전체 |
| 임베딩 모델 | TS-2·TR-2 완료 기록에 남기는, 적재에 실제로 쓴 임베딩 공간(`embedding_registry` 의 컬렉션 선언)의 모델 이름. 기록으로만 남기며 검사에 쓰지 않는다 (벡터 차원은 V-5 가 VDB 에서 직접 조회해 대조한다) |

**실행 로그 저장**

Phase-10 §4.2 실행 로그 체계를 재사용한다. 파이프라인별로 독립 저장한다.

| 항목 | 내용 |
| --- | --- |
| 저장 경로 | Phase-11 로그 디렉토리 내 `{날짜}_{파이프라인}_{대상ID}/` |
| pipeline.log | 전체 실행 로그 (stdout/stderr). Task별 시작·완료·오류 메시지 포함 |
| validation_report.json | CQ 검증 결과 + 위 파이프라인별 처리 결과 수치의 스냅샷 |
| 보존 정책 | 무기한 (Phase-10과 동일) |

**업데이트 이력 (누적)**

실행 완료 시마다 Phase-11 로그 디렉토리의 update_history.json에 이력을 누적 append한다. Phase-10과 별도 파일로 관리한다.

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| run_id | String | `{날짜}_{파이프라인}_{대상ID}` (예: "20260320_TS_38.401") |
| pipeline | String | "ts" / "cr" / "tr" |
| target | String | 대상 식별자 (예: "38.401 (j10→j20)", "RAN3#123", "38.743") |
| executed_at | String | 실행 완료 시각 (ISO 8601) |
| duration_seconds | Integer | 전체 파이프라인 소요 시간 (초) |
| scenario | String | 실행 시나리오 (A/B/C/D) |
| tasks_run | Array | 실행된 Task ID 목록 (예: ["TS-0", "TS-1", "TS-2"]) |
| status | String | "success" / "partial" / "failed" |
| cq_result | String | CQ 검증 결과 요약 |
| metrics | Object | 위 파이프라인별 처리 결과 수치 |

> Phase-10과 Phase-11의 이력 파일은 별도로 관리한다. 실행 주기와 파이프라인 구조가 다르므로 통합하지 않는다.
>

---

### 4.3 이상 상황 제어

Phase-10 §4.3의 이상 상황 제어를 기반으로, Phase-11에서 추가되는 상황을 정의한다.

| 이상 상황 | 감지 방법 | 파이프라인 행동 | 운영자 조치 |
| --- | --- | --- | --- |
| FTP 접근 불가 (TS-0·TR-0) | V-7 검사 또는 수집 중 연결 오류 | 수집 Task 중단. 파이프라인 중단 | FTP 복구 후 재실행. 또는 수동으로 DOCX 배치 후 Task 1부터 실행 |
| Portal 접근 불가 (CR-0) | V-7 검사 또는 크롤링 중 연결 오류 | 수집 Task 중단. 파이프라인 중단 | Portal 복구 후 재실행 |
| FTP 파일 미존재 (CR-0 TSG ZIP) | 다운로드 시 404 | 해당 CR 건너뜀. 나머지 CR 계속 진행 | 건너뛴 CR 목록 확인. FTP에서 파일이 삭제된 것이므로 수집 불가 (제약사항) |
| Task 중간 실패 | Task 실패 감지 | 해당 파이프라인 중단. 다른 파이프라인에 영향 없음 | 원인 확인 후 해당 Task 재실행 |
| KG·VDB 연결 중단 | 연결 오류 감지 | 현재 Task 중단. 파이프라인 중단 | 연결 복구 후 재실행 |
| 파이프라인 간 선행 조건 미충족 | V-4 검사 | 실행 거부. 선행 파이프라인 안내 | 선행 파이프라인 먼저 실행 |
| TRImpact CSV 미존재 | V-6 검사 | TR 파이프라인 중단 | CSV 준비 후 재실행 |
| TS 구조 변경으로 CR·TR 관계 끊어짐 | TS-1 실행 후 Section 노드 재생성 | TS-1이 기존 Section 삭제 후 재생성하면 `modifiesSection`(CR→Section)·`impactsSection`(TRImpact→Section) 등 외부 엣지가 끊어진다. Phase-4 JSON-LD가 legacy sectionId라 CR·TR 파이프라인 재실행으로는 복구 불가 | TS-1이 삭제 전 capture → 재적재 후 동일 sectionNumber repoint를 내장 수행 (§3.2). 신규 버전에서 소멸·renumber된 절의 엣지만 drop + 보고 |
| 벡터 공간 불일치 | 유효성 검사 V-5 | 실행 거부. 선언된 차원과 실제 차원 보고 | 컬렉션 선언을 바로잡거나 컬렉션을 선언된 인코더로 재적재한 뒤 재실행 |
| VDB 적재 또는 정리 실패 | 적재·정리 예외 감지 | 해당 문서를 실패로 기록. 정리 전 실패라 기존 포인트가 남는다 | 해당 파이프라인 재실행으로 교체 완료 |
| 신규 TR 감지 + TRImpact CSV 미갱신 | TR-0에서 신규 TR 감지 | TR-0 수집은 완료. TR-1에서 TRImpact 미생성 경고 | TRImpact CSV에 영향 분석 추가 후 TR 파이프라인 재실행 |

> **VDB 교체 도중 실패 주의**: TS-2·TR-2는 새 포인트를 먼저 적재하고 마지막에 새 세대에 없는 기존 포인트를 정리한다. 임베딩이 하나라도 실패하면 아무것도 쓰지 않고, 적재 도중 실패하면 기존 포인트 일부가 같은 chunk의 새 포인트로 덮어쓰인 채 남으며, 정리 단계가 실패하면 기존 포인트와 새 포인트가 함께 남는다. 이 실패 처리에서는 새 포인트 적재 전 기존 포인트를 일괄 삭제하지 않는다. 재실행하면 같은 chunk는 결정적 id로 덮어쓰이고 정리가 다시 수행된다.
>

---

## Step-5 검증

### 5.1 검증 목표

| # | 검증 목표 | 대응 운영 목표 |
| --- | --- | --- |
| G-1 | TS·CR·TR 변경 데이터가 수집·KG·VDB에 누락 없이 반영되었는지 확인 | O-1 |
| G-2 | 멱등 재실행 후 KG·VDB 상태가 불변인지 확인 | O-3 |
| G-3 | Task 단독 실행이 선행 Task 의존성을 올바르게 처리하는지 확인 | O-2 |
| G-4 | 파이프라인 간 선행 조건이 올바르게 검증되는지 확인 | O-5 |
| G-5 | VDB "적재 후 정리" 교체 전략이 orphan 포인트 없이 완료되는지 확인 | O-1 |
| G-6 | 수집 Task가 FTP/Portal에서 올바르게 다운로드·배치하는지 확인 | O-1 |

---

### 5.2 성공 기준

**TS 파이프라인**

| # | 기준 항목 | 성공 조건 |
| --- | --- | --- |
| S-TS-0 | Task TS-0 수집 완료 | 대상 TS의 DOCX가 입력 경로에 배치됨. 수집 실패 TS 수 = 0 (FTP 접근 오류 제외) |
| S-TS-1 | Task TS-1 KG 적재 완료 | 대상 TS별 Section 노드 수 > 0. TSTable·TSFigure 노드 적재 완료 |
| S-TS-2 | Task TS-2 VDB 적재 완료 | 대상 TS별 VDB 포인트 수 > 0. 단, Void-only TS(모든 Section이 isVoid=true)는 0건 허용. 임베딩 실패 수는 0이어야 하며, 0이 아닌 경우 건너뛴 목록 보고 후 운영자가 허용 여부를 판단 |
| S-TS-3 | Section 계층 무결성 | 모든 비최상위 Section에 parentSection 관계 존재. 모든 최상위 Section에 hasSection(Spec→Section) 관계 존재 |

**CR 파이프라인**

| # | 기준 항목 | 성공 조건 |
| --- | --- | --- |
| S-CR-0 | Task CR-0 수집 완료 | 대상 회의의 CR DOCX가 입력 경로에 배치됨. 수집 건너뜀(FTP 파일 미존재)은 로그 기록 후 허용 |
| S-CR-1 | Task CR-1 KG 적재 완료 | 대상 회의 CR 수 > 0. CR 확장 속성(reasonForChange 등) 적재 완료 |
| S-CR-2 | Task CR-2 VDB 적재 완료 | 대상 회의 CR 포인트 수 > 0 |
| S-CR-3 | modifiesSection 관계 생성 | clausesAffected가 있는 CR에 modifiesSection 관계 존재 (Section 노드가 KG에 존재하는 경우) |

**TR 파이프라인**

| # | 기준 항목 | 성공 조건 |
| --- | --- | --- |
| S-TR-0 | Task TR-0 수집 완료 | 대상 TR의 DOCX가 입력 경로에 배치됨. 수집 실패 TR 수 = 0 (FTP 접근 오류 제외) |
| S-TR-1 | Task TR-1 KG 적재 완료 | 대상 TR별 TechnicalReport 노드 존재. 필수 속성(trNumber, trVersion, trTitle, trStatus) 적재 완료 |
| S-TR-2 | Task TR-2 VDB 적재 완료 | 대상 TR별 VDB 포인트 수 > 0. 임베딩 실패 수는 0이어야 하며, 0이 아닌 경우 건너뛴 목록 보고 후 운영자가 허용 여부를 판단 |
| S-TR-3 | TRImpact 관계 생성 | TRImpact CSV에 등록된 TR에 TRImpact 노드·관계 존재 |

---

### 5.3 검증 쿼리 (CQ)

**TS 수집 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-TS-C1 | 수집 파일 존재 확인 | 대상 TS의 DOCX 파일이 입력 경로에 존재 |
| CQ-TS-C2 | 수집 버전 일치 | 입력 경로의 DOCX 파일명 버전이 FTP 최신 버전과 일치 |

**TS KG 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-TS-K1 | 대상 TS Section 수 확인 | Spec 노드에 연결된 Section 노드 수 > 0 |
| CQ-TS-K2 | Section 계층 무결성 | parentSection 없는 Section은 level=1인 최상위 Section만 |
| CQ-TS-K3 | Section 중복 없음 | 동일 sectionId를 가진 Section 노드가 2개 이상 존재하지 않음 |
| CQ-TS-K4 | TSTable → Section 관계 무결성 | 모든 TSTable에 tableInSection 관계 존재 |
| CQ-TS-K5 | TSFigure → Section 관계 무결성 | 모든 TSFigure에 figureInSection 관계 존재 |

**TS VDB 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-TS-V1 | 대상 TS 포인트 수 확인 | `specNumber` 필터로 대상 TS의 포인트 수 > 0 |
| CQ-TS-V2 | 필수 메타데이터 무결성 | 대상 TS 포인트 전체에 sectionId·specNumber 메타데이터 존재 |
| CQ-TS-V3 | orphan 포인트 없음 | 대상 TS의 VDB 포인트 sectionId가 KG Section 노드와 일치 |

**CR 수집 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-CR-C1 | 수집 파일 존재 확인 | 대상 회의의 CR DOCX 파일이 입력 경로에 존재 |
| CQ-CR-C2 | 수집 커버리지 확인 | 수집 성공 CR 수 / 대상 회의 전체 CR 수. 100% 미달은 FTP 파일 미존재 제약으로 허용 |

**CR KG 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-CR-K1 | 대상 회의 CR 확장 속성 확인 | 대상 회의 CR 가운데 CRPack에 실린 CR에 reasonForChange가 하나 이상 존재. 대상 회의 CR이 실린 CRPack이 없으면 SKIP. 모수를 CRPack CR로 잡는 까닭: Phase-4는 TSG 팩에 실린 CR 서식만 읽으므로 회의 TDoc 목록에서만 온 CR 노드에는 확장 속성이 처음부터 없다 |
| CQ-CR-K2 | modifiesSection 관계 확인 | clausesAffected가 있는 CR에 modifiesSection 관계 존재 |
| CQ-CR-K3 | CRPack 노드 확인 | 대상 회의의 CRPack 노드 존재 (해당하는 경우) |

**CR VDB 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-CR-V1 | 대상 회의 CR 포인트 수 확인 | `meetingId` 필터로 대상 회의의 CR 포인트 수 > 0 |
| CQ-CR-V2 | 필수 메타데이터 무결성 | 대상 회의 CR 포인트 전체에 tdocNumber·meetingId 메타데이터 존재 |

**TR 수집 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-TR-C1 | 수집 파일 존재 확인 | 대상 TR의 DOCX 파일이 입력 경로에 존재 |
| CQ-TR-C2 | 수집 버전 일치 | 입력 경로의 DOCX 파일명 버전이 FTP 최신 버전과 일치 |
| CQ-TR-C3 | 신규 TR 감지 보고 확인 | --auto 모드에서 신규 TR 감지 시 경고 보고가 출력됨 |

**TR KG 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-TR-K1 | 대상 TR TechnicalReport 노드 확인 | trNumber = 대상 TR인 노드 존재. 필수 속성 적재됨 |
| CQ-TR-K2 | TRImpact 관계 확인 | TRImpact CSV에 등록된 TR에 hasTRImpact 관계 존재 |
| CQ-TR-K3 | impactsSpec 관계 확인 | TRImpact 노드에 impactsSpec 관계 존재 |
| CQ-TR-K4 | TR 중복 없음 | 동일 trNumber를 가진 TechnicalReport 노드가 2개 이상 존재하지 않음 |

**TR VDB 검증**

| CQ | 목적 | 기대 결과 |
| --- | --- | --- |
| CQ-TR-V1 | 대상 TR 포인트 수 확인 | `trNumber` 필터로 대상 TR의 포인트 수 > 0 |
| CQ-TR-V2 | 필수 메타데이터 무결성 | 대상 TR 포인트 전체에 trNumber·trSectionId 메타데이터 존재 |
| CQ-TR-V3 | orphan 포인트 없음 | 대상 TR의 VDB 포인트 trNumber가 KG TechnicalReport 노드와 일치 |

---

### 5.4 멱등성 검증

각 파이프라인별로 멱등 재실행을 검증한다.

**TS 파이프라인 멱등성**

| 단계 | 행동 | 기대 결과 |
| --- | --- | --- |
| 1 | TS 파이프라인 실행 (TS-A 시나리오) | §5.2 S-TS-0~3 충족. KG 노드 수, VDB 포인트 수 기록 |
| 2 | 동일 TS에 대해 재실행 | TS-0: 변경 없음 → 다운로드 건너뜀. TS-1·TS-2: 정상 완료 |
| 3 | 재실행 후 KG Section 수 비교 | 1단계와 동일 |
| 4 | 재실행 후 VDB 포인트 수 비교 | 1단계와 동일 (같은 chunk는 결정적 id로 덮어쓰고 새 세대 밖만 정리하므로 동일 수) |

**CR 파이프라인 멱등성**

| 단계 | 행동 | 기대 결과 |
| --- | --- | --- |
| 1 | CR 파이프라인 실행 (CR-A 시나리오) | §5.2 S-CR-0~3 충족 |
| 2 | 동일 회의에 대해 재실행 | CR-0: 기존 파일 건너뜀 (증분). CR-1: KG CR 확장 속성 갱신 (값 동일). CR-2: VDB 재적재 (포인트 수 동일) |

**TR 파이프라인 멱등성**

| 단계 | 행동 | 기대 결과 |
| --- | --- | --- |
| 1 | TR 파이프라인 실행 (TR-A 시나리오) | §5.2 S-TR-0~3 충족 |
| 2 | 동일 TR에 대해 재실행 | TR-0: 변경 없음 → 다운로드 건너뜀. TR-1: KG TR 노드 갱신 (값 동일). TR-2: VDB 적재 후 정리 (포인트 수 동일) |

---

### 5.5 엣지 케이스

| 케이스 | 파이프라인 | 상황 | 기대 동작 |
| --- | --- | --- | --- |
| E-0a | TS | FTP 접근 불가 (TS-0) | V-7에서 실행 거부. FTP 복구 안내. 또는 운영자가 수동으로 DOCX 배치 후 TS-1부터 실행 |
| E-0b | CR | Portal 접근 불가 (CR-0) | V-7에서 실행 거부. Portal 복구 안내 |
| E-0c | CR | TSG ZIP 미존재 (FTP 파일 삭제됨) | 해당 CR 건너뜀. 수집 커버리지 < 100% 허용. 로그 기록 |
| E-0d | TR | FTP 접근 불가 (TR-0) | V-7에서 실행 거부. FTP 복구 안내. 또는 운영자가 수동으로 DOCX 배치 후 TR-1부터 실행 |
| E-0e | TR | 신규 TR 감지 + TRImpact CSV 미갱신 | TR-0 수집 완료. TR-1에서 TRImpact 미생성 경고. 운영자가 CSV 갱신 후 TR 파이프라인 재실행 |
| E-1 | TS | Void Section만 있는 TS (본문 없음) | TS-1: Void Section 노드 생성 (isVoid=true). TS-2: 청크 대상 0건 → 포인트 0건 (정상) |
| E-2 | TS | 새 Section 추가 + 기존 Section 삭제·번호 변경 | TS-1 KG "삭제 후 재적재" + TS-2 VDB "적재 후 정리"로 KG·VDB 모두 orphan 없음 |
| E-2a | TS+CR+TR | TS-1 실행 후 CR·TR의 Section 참조 관계 끊어짐 | TS-1 내장 capture→repoint로 자동 복구 (§3.2). 신규 버전에서 소멸·renumber된 절의 엣지만 drop + 보고 |
| E-3 | CR | Phase-10 미완료 상태에서 CR 파이프라인 실행 | V-4에서 실행 거부. Phase-10 선행 완료 안내 |
| E-4 | CR | clausesAffected의 Section이 KG에 없음 | modifiesSection 관계 건너뜀. 경고 보고. 나머지 정상 진행 |
| E-5 | TR | 신규 TR이지만 TRImpact CSV 미갱신 | TR-1: TechnicalReport 노드 생성. TRImpact 미생성. 경고 보고 |
| E-6 | TR | 분할 Annex 파일 처리 | RAN3 해당 없음 (Phase-9 §2.2 참조). 향후 분할 Annex가 있는 TR 추가 시 본문 + 분할 Annex 파일을 모두 파싱하여 통합 처리 |
| E-7 | 공통 | VDB 컬렉션의 실제 벡터 차원이 선언된 인코더 차원과 다름 | V-5에서 실행 거부 |
| E-8 | 공통 | Task TS-1 미완료 상태에서 TR 파이프라인 실행 | V-4에서 실행 거부. Task TS-1 선행 완료 안내 |
| E-9 | TS | TS-2에서 적재 도중 또는 정리 단계 실패 | 기존 포인트가 남아 해당 TS 포인트가 비지 않는다. 파이프라인 재실행으로 교체 완료 |
| E-9a | TS | TS-1에서 KG 삭제 성공 후 적재 실패 | §3.2의 삭제 직전 스코프 사본 복원을 시도하고 실제 복원 결과를 확인한다. pending 외부 엣지는 다음 TS-1 실행에서 합쳐 repoint하며, CR·TR 파이프라인 재실행만으로 legacy 절 참조가 복원된다고 가정하지 않는다 |
| E-10 | 공통 | 검증 모드 실행 | KG·VDB 상태 변경 없음. 수집 Task는 FTP/Portal 스캔만 수행, 다운로드 안 함. 예상 결과만 보고 |

---

## 실행 구현과 원문 계약의 대조 기록

초기 설계정책과 현재 구현의 차이를 아래에 구분하고, 구현 순서와 실패 처리의 설명을 현행 코드에 맞췄습니다. 수집은 임시 위치에서 검증·해제한 뒤 배치하며 본문 부재·해제 실패 시 기존 입력을 보존합니다. 상태·이력·보고서는 임시 JSON 교체로 저장하고 dry-run은 로그·이력·상태를 쓰지 않습니다. 임베딩 응답 수가 청크 수와 다르면 적재·정리를 시작하지 않습니다. 설정 WG의 경로·컬렉션·상태 기본값을 적용한 뒤 명시 override를 읽습니다.

현재 구현은 27 CQ이며 멱등성 5개는 미구현입니다. 개별 CQ 판정·온톨로지와 기존 SKIP 집계 정책은 유지합니다. 전체 완료 기록에는 SKIP이 아닌 실제 평가 결과 최소 1건, SKIP을 제외한 FAIL 0건, 보고서 저장·검증기 종료 성공을 요구합니다. TS·TR의 혼합 결과는 통과한 대상만 완료로 기록하며 CR의 기존 전체 범위 판정은 유지합니다. 상태의 baseline, 과거 이력 15건, 별도 TR 검증 파일, 현재 Qdrant 읽기 조회를 구분했습니다. 실제 수집·적재·CQ는 이번에 재실행하지 않았습니다.

설계 R-V4-SOFT의 최소 TS-1 하나 조건은 구현과 일치하지만 missing_section_warnings·5% PARTIAL·strict-section-binding은 없습니다. 설계의 TR scope_trs·전용 FTP 필드, 멀티 버전 범위 밖 설명과 release-aware 확장, 삭제 먼저 설명과 새 세대 우선 적재는 검토 대상으로 남겼습니다. 설정 TS 24건과 Phase-7 발행판 23건은 draft 38.475 때문에 다릅니다. 현재 TS 검증은 `--task 3`으로 별도 실행할 수 있으며, 명시한 TS 번호 또는 설정된 TS 범위를 사용합니다. CLI는 동일 사용자·저장소 경로·WG의 실행을 잠금으로 직렬화합니다. 다른 체크아웃이나 개별 Task·로더의 직접 호출은 이 잠금의 적용 범위와 구분합니다. 원본 동기화·부분 upsert 롤백과 호출마다 고유한 실행 식별자는 별도 검토 대상입니다.

현재 TR 수집 대상은 명시한 TR 번호이며, 미지정 시 상태에 등록된 TR 목록을 사용한다. FTP 전체에서 미등록 TR을 발견하는 D-TR-4 설계와 구분한다. 대상 목록과 상태가 모두 비면 조회 대상 0건으로 반환하므로 신규 TR 수집이나 CQ 통과 실적으로 세지 않는다.

현재 자동 수집은 원격 판이 같아도 상태가 `completed`가 아닌 TS/TR을 다시 수집하여 후속 Task를 재시도합니다. Task 처리와 대상별 CQ 검증을 마치고 검증 연결 종료·보고서 저장까지 성공한 대상을 완료로 기록합니다. 이 재시도는 원본 동기화·KG 삭제·벡터 upsert를 함께 되돌리는 롤백과는 별도의 동작입니다.
