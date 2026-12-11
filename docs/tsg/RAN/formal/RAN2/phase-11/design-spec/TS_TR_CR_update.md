# phase-11: RAN2 TS, TR, CR update

## Step-0 배경

### 0.1 문제 정의

RAN2 Phase-11은 Phase-10(Meeting 파이프라인)과 쌍을 이루는 **3개 독립 파이프라인(TS·CR·TR)** 이다. Phase-10이 회의 단위(TDoc·Resolution·Meeting)를 증분 관리한다면, Phase-11은 3GPP 공식 규격 자산(TS·CR·TR) 자체의 변경을 감지·수집·KG·VDB에 반영한다.

> 이하 표의 baseline 수치는 원본 Phase Appendix A를 수치의 기준 자료로 참조한다 (Section: [P3-V01], CR: [P4-V04], TS Section VDB: [P7-V05], CR VDB: [P8-V01], TR Section VDB: [P9-V04]). 최신 실측은 해당 Phase Appendix A에서 확인한다.
>

| 단계 | 역할 | 한계 |
| --- | --- | --- |
| Phase-0 RAN2 | TS·CR·TR 수집 | 수동. 1회성 |
| Phase-3 RAN2 | TS (Phase-3 §2.1 목록 참조) → Neo4j | 수동 재실행 |
| Phase-4 RAN2 | CR (Phase-4 Appendix A 참조) → Neo4j | 수동 재실행 |
| Phase-5 RAN2 | TR (Phase-5 §2.1 목록 참조) → Neo4j | 수동 재실행 |
| Phase-7 RAN2 | TS Section → Qdrant(WG TS Section VDB, [P7-V05]) | 수동 재실행 |
| Phase-8 RAN2 | CR 본문 → Qdrant(WG CR Chunk VDB, [P8-V01]) | 수동 재실행 |
| Phase-9 RAN2 | TR Section → Qdrant(WG TR Section VDB, [P9-V04]) | 수동 재실행 |
| **Phase-11 RAN2** | **위 6단계 증분 갱신을 3개 독립 파이프라인으로 조율** | — |

> Phase-11 RAN2는 3개 독립 파이프라인 × 3 Task 아키텍처로 구성되며, 공통 파이프라인 코드를 **WG 동적화**하여 `--config RAN2/pipeline_config.json` 한 인자만으로 사용한다.
>

### 0.2 RAN2 Phase-11 주요 설정

| 항목 | RAN2 |
| --- | --- |
| TS 대상 | 37.324, 38.300·304·305·306·314·321·322·323·331·340·351·355·391 |
| TR 대상 | 38.744·804·822·825·832·835·836·874 |
| CR 대상 범위 | `phase11.cr.releases` 명시 목록. 생략 시 크롤러가 발견한 Rel-15 이상 전체(기존 baseline은 Rel-15~19) |
| Neo4j URI | **Neo4j KG URI** |
| Qdrant 컬렉션 | **WG TS Section VDB / WG CR Chunk VDB / WG TR Section VDB** |
| FTP base (미팅, Phase-10과 공유) | **`https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/`** (단축 표기: `WG2_RL2/`) |
| FTP base (Specs 아카이브, Phase-11 전용) | **`https://www.3gpp.org/ftp/Specs/archive/38_series`** (단축 표기: `archive/38_series/`. 37 시리즈는 `archive/37_series/`) |
| CR Portal 크롤러 | Phase-0 CR 크롤링 스크립트 |
| Phase-3~9 서브스크립트 | RAN2 WG별 파서/적재 스크립트 (ts-parser·neo4j·qdrant·cr-parser·tr-parser) |
| 입력 경로(TS) | TS DOCX 입력 디렉토리 |
| 입력 경로(TR) | TR DOCX 입력 디렉토리 |
| 입력 경로(CR raw CSV) | CR raw CSV 디렉토리 |
| TRImpact CSV | **RAN2/tr_impact_mapping.csv (8 TR / 16 매핑)** |
| Phase-10 상태 파일 | Phase-10 증분 상태 파일 |
| Phase-11 상태 파일 | Phase-11 상태 파일 |
| 로그 루트 | Phase-11 RAN2 로그 디렉토리 |

**스키마**: Neo4j 레이블(`Spec`, `Section`, `CR`, `CRPack`, `TechnicalReport`, `TRImpact`)과 관계(`HAS_SECTION`, `BELONGS_TO_SPEC`, `modifiesSection`, `impactsSection`, `impactsSpec`, `hasTRImpact`)를 사용한다.

### 0.3 전체 아키텍처

```
+------------------------------------------------------------------+
|                  Phase-11 RAN2 파이프라인                           |
|                                                                   |
|  [TS 파이프라인]        [CR 파이프라인]        [TR 파이프라인]       |
|  +----+----+----+      +----+----+----+      +----+----+----+    |
|  |TS-0|TS-1|TS-2|      |CR-0|CR-1|CR-2|      |TR-0|TR-1|TR-2|    |
|  |수집 | KG |VDB |      |수집 | KG |VDB |      |수집 | KG |VDB |    |
|  +--+-+--+-+--+-+      +--+-+--+-+--+-+      +--+-+--+-+--+-+    |
|     |    |    |            |    |    |            |    |    |    |
|     v    v    v            v    v    v            v    v    v    |
|  [FTP]  [Neo4j] [Qdrant] [Portal] [Neo4j] [Qdrant] [FTP] [Neo4j]  |
|         (P-3    (P-7    +FTP    (P-4    (P-8          (P-5    [Qdrant]
|         RAN2)   RAN2)            RAN2)   RAN2)          RAN2) (P-9 RAN2)
+------------------------------------------------------------------+
```

각 Task는 해당 Phase의 `-RAN2` 변종 스크립트를 subprocess로 호출한다.

### 0.4 파이프라인 간 의존성

| 파이프라인 | 선행 조건 | 이유 |
| --- | --- | --- |
| TS | Spec 노드 존재 (Phase-1 RAN2 또는 Phase-3 RAN2에서 생성) | TS-1이 HAS_SECTION 관계를 생성하려면 Spec 노드 필요 |
| CR | Phase-10 RAN2 Task 2 완료 + TS-1 완료 | CR-1이 modifiesSection 관계를 생성하려면 Section 노드 필요. CR TDoc 노드는 Phase-10 Task 2가 생성 |
| TR | TS-1 완료 | TR-1이 impactsSection 관계를 생성하려면 Section 노드 필요 |

### 0.5 전제 조건

> Phase-11 RAN2는 이미 적재된 baseline을 증분 갱신한다. 최초 구축은 Phase-0~9 RAN2에서 완료됨(Neo4j·Qdrant 상태는 Appendix A 참조).
>

### 0.6 용어 정의

신규 용어 없음.

### 0.7 제약사항 (Out of Scope)

| 제외 | 이유 |
| --- | --- |
| Meeting 파이프라인 | Phase-10 RAN2 범위 |
| 최초 전체 구축 | Phase-0~9 RAN2 완료 (Appendix A baseline) |
| TS·TR 멀티버전 관리 | 최신본만 |
| 다른 WG | 본 Spec 범위 외 |
| TRImpact grounded 전환 | 현행 CSV 주장과 원문 근거 판정은 [공통 계약](../../../../../build/standards/tr_source_evidence_contract.md) 적용. TSG_RAN 별도 매핑과 5 WG 분모 구분 |
| 병렬 파이프라인 실행 | 향후 확장 |

---

## Step-1 목표와 범위

### 1.1 운영 목표

공통 운영 목표(O-1 ~ O-5)를 적용한다.

### 1.2 파이프라인별 운영 시나리오

시나리오 구조는 TS-A/B/C, CR-A/B, TR-A/B/C/D로 구성된다. 대상 목록:

**TS 파이프라인** (대상: §0.2 scope_specs 목록 참조)

| 항목 | 내용 |
| --- | --- |
| 트리거 | 3GPP Release 발행 또는 기존 TS 버전 갱신 (FTP `archive/38_series/` / `archive/37_series/`) |
| 처리 단위 | TS 1개 또는 §0.2 scope_specs 전체 |
| 선행 조건 | 대상 TS의 `Spec` 노드 존재 (RAN2 Neo4j에 모두 존재: Appendix A) |

**CR 파이프라인 (설정된 Release 범위)**

| 항목 | 내용 |
| --- | --- |
| 트리거 | Phase-10 RAN2 완료 후 |
| 처리 단위 | 회의 1개 (RAN2#{N} 형식) 또는 Release 전체 |
| 선행 조건 | Phase-10 RAN2 Task 2 완료 + TS-1 완료 |
| 현재 적재 | CR [P4-V04] (Phase-4 RAN2 배치 완료, Appendix A 참조) |

**TR 파이프라인** (대상: §0.2 scope_trs 목록 참조)

| 항목 | 내용 |
| --- | --- |
| 트리거 | 새 TR 발행 또는 기존 TR 상태 변경 |
| 처리 단위 | TR 1개 또는 §0.2 scope_trs 전체 |
| 선행 조건 | TS-1 완료 |

### 1.3 포함/제외 범위

TS·CR·TR 3개 파이프라인의 증분 갱신만 포함. Meeting 파이프라인과 최초 구축은 제외.

---

## Step-2 설정 관리 체계

Phase-10 RAN2 pipeline_config.json의 `phase11` 섹션을 재사용한다. Phase-11 코드(`core/config_ext.py`)는 `--config` 인자로 이 파일 경로를 받아 Phase-10 base + Phase-11 확장 필드를 동시에 로드한다.

### 2.1 pipeline_config.json 필수 필드

다음은 생략 기호를 포함한 설정 구조 예시다.

`phase11.ts.scope_specs`는 고유한 비공백 문자열의 목록으로 읽는다. 명시한 빈 목록은 빈 범위를 유지하며, 형식 오류는 설정 로드 단계에서 거절한다.

```text
{
  "scope": { "wg": "RAN2", ... },
  "neo4j": { "uri": "Neo4j KG URI", ... },
  "qdrant": {
    "host": "localhost",
    "port": 6333,
    "collections": {
      "tdoc_chunks": "ran2_tdoc_chunks",
      "ts_sections": "ran2_ts_sections",
      "cr_chunks": "ran2_cr_chunks",
      "tr_sections": "ran2_tr_sections"
    }
  },
  "ftp": { "base_url": "https://www.3gpp.org/ftp/tsg_ran/WG2_RL2/", ... },
  "phase11": {
    "ts": {
      "scope_specs": ["37.324","38.300","38.304","38.305","38.306",
                      "38.314","38.321","38.322","38.323","38.331",
                      "38.340","38.351","38.355","38.391"],
      "docx_input_dir": "(TS DOCX 입력 경로)",
      "ftp_root_url": "https://www.3gpp.org/ftp/Specs/archive/38_series"
    },
    "cr": {
      "csv_dir": "(CR raw CSV 경로)",
      "docx_input_dir": "data/corpus/tsg/RAN/formal/change-requests/{WG}/derived",
      "portal_url": "https://portal.3gpp.org/ChangeRequests.aspx",
      "tsg_ftp_url": "https://www.3gpp.org/ftp/tsg_ran/TSG_RAN/",
      "crawler_script": "(Phase-0 CR 크롤러 경로)"
    },
    "tr": {
      "scope_trs": ["38.744","38.804","38.822","38.825","38.832","38.835","38.836","38.874"],
      "docx_input_dir": "(TR DOCX 입력 경로)",
      "tr_impact_csv": "(TR Impact CSV 경로)",
      "ftp_root_url": "https://www.3gpp.org/ftp/Specs/archive/38_series"
    },
    "state_file": "(Phase-11 상태 파일 경로)"
  }
}
```

> §2.1 필드: `ftp_root_url`(TS·TR 각각), `crawler_script`(CR), `releases`(CR 목록을 갱신할 릴리스. 생략하면 크롤러가 아는 Rel-15 이상 전부이며, 닫힌 목록을 적지 않는다), `scope_trs`(TR 대상 목록). WG 동적화를 위해 명시한다. 필드 누락 시 `Phase11Config`의 기본값을 사용한다.
>

### 2.2 추가 실행 파라미터

| 항목 | 적용 | 비고 |
| --- | --- | --- |
| `--config PATH` | 공통 | Phase-10 RAN2 pipeline_config.json 경로 지정 |

### 2.3 추가 상태 정보

Phase-11 상태 파일에 RAN2 상태를 유지:

| 범주 | 파이프라인 | 키 | 값 예시 |
| --- | --- | --- | --- |
| 처리 이력 | TS | `ts_state[specNumber]` | `{version: "j00", completed_tasks: [1,2], completed_at: "2026-04-10T..."}` |
| 처리 이력 | CR | `cr_state[meetingId]` | `{completed_tasks: [1,2], cr_count: 123, completed_at: ...}` |
| 처리 이력 | TR | `tr_state[trNumber]` | `{version: "j01", completed_tasks: [1,2], completed_at: ...}` |

### 2.4 변경 감지 요건

4가지 감지 메커니즘(D-TS-1~4, D-CR-1~4, D-TR-1~5)을 사용한다. FTP 루트와 TRImpact CSV 경로는 RAN2 설정을 사용한다.

---

## Step-3 Task 상세 정의

9개 Task(TS-0~2, CR-0~2, TR-0~2)의 **역할·입력·출력·실패 처리**를 정의한다. 본 섹션은 RAN2 구현의 핵심 포인트를 명시한다.

### 3.1 Task → RAN2 스크립트 매핑

| Task | 호출 전략 | RAN2 스크립트 경로 | 비고 |
| --- | --- | --- | --- |
| TS-0 | requests + BeautifulSoup FTP 스캔 | 공통 FTP 스캐너 | FTP 루트만 설정에서 주입 |
| TS-1 | subprocess | Phase-3 TS 파서 + Neo4j 적재 스크립트 | WG 분기 (`config.base.wg == "RAN2"`) |
| TS-2 | subprocess | Phase-7 TS 섹션 파서 + Qdrant 적재 스크립트 | 컬렉션 `WG TS Section VDB` |
| CR-0 | importlib | Phase-0 CR 크롤러 + TSG FTP requests | Release 필터: `phase11.cr.releases`, 생략 시 발견된 Rel-15 이상 |
| CR-1 | subprocess | Phase-4 CR 파서 + Neo4j 적재 스크립트 | |
| CR-2 | subprocess | Phase-8 CR 청크 파서 + Qdrant 적재 스크립트 | 컬렉션 `WG CR Chunk VDB` |
| TR-0 | requests + BeautifulSoup FTP 스캔 | 공통 FTP 스캐너 | |
| TR-1 | subprocess | Phase-5 TR 파서 + Neo4j 적재 스크립트 | |
| TR-2 | subprocess | Phase-9 TR 청크 파서 + Qdrant 적재 스크립트 | 컬렉션 `WG TR Section VDB` |

> **구현 원칙**: `core/config_ext.Phase11Config.base.wg`가 "RAN2"이면 tasks 모듈이 위 경로를 선택한다. 단일 코드베이스에서 WG 분기 1줄로 처리.
>

### 3.2 Per-TS/TR 원자성

각 TS·TR은 독립적으로 교체를 수행한다 (KG는 "삭제 후 재적재", VDB는 "새 세대 적재 후 나머지 정리").

### 3.3 멱등 적재 메커니즘

- KG(TS-1): release-aware — cover page에서 release 판정(버전 major fallback, draft·다운그레이드·버전판정불가 가드) → source release 디렉토리 동기화(구버전 파일과, 지우는 `.doc` 의 `derived` 변환본을 함께 제거 — 파서가 두 슬롯을 합쳐 읽으므로 남기면 구버전 본문이 섞인다) → Phase-3 release-aware 전체 재파싱 → 해당 (spec, release) 스코프 Section·TSTable·TSFigure 삭제 후 재적재 (`BELONGS_TO_SPEC` + `specRelease` 기반, 타 release 변형 보존) → 비-구조 외부 엣지(modifiesSection·impactsSection·이메일 phase-3 의 ANCHORS 등) capture→repoint (Phase-4 JSON-LD가 legacy sectionId라 CR-1·TR-1 재실행으로 복구 불가; 소멸·renumber 절 엣지만 drop + 보고; 삭제 직전 capture를 `ts1-edge-capture/{spec}_{release}.pending.json`으로 남기고 repoint 뒤 지워, 삭제 뒤 실패한 실행의 엣지를 다음 실행이 함께 repoint — src 노드 부재·라벨 불일치는 미연결 수로 보고, pending을 읽지 못하면 그 spec은 삭제하지 않고 실패; 같은 메시지·절 사이에 여러 개 존재할 수 있는 ANCHORS는 이메일 적재기의 MERGE 키 `context_chunk_id`·`entity_URI`로 하나씩 옮김)
- KG(CR-1·TR-1): MERGE 패턴 (crPackId / tdocNumber / trNumber / trImpactId)
- VDB(TS-2): `specNumber` 필터 + `must_not releaseAware` 범위에서 새 포인트를 먼저 적재한 뒤 새 세대에 없는 legacy 포인트만 삭제 (임베딩이 하나라도 실패하면 쓰지 않음) — release-aware 가산 포인트 보호 (가산 측 갱신 = phase-7 release 그룹핑 파서 + release 포인트 로더 수동 재실행)
- VDB(TR-2): `trNumber` 필터 + `must_not releaseAware` 범위에서 새 포인트를 먼저 적재한 뒤 새 세대에 없는 legacy 포인트만 삭제
- VDB(CR-2): chunkId 기반 upsert

---

## Step-4 실행 제어 요건

### 4.1 실행 전 유효성 검사 (V-1 ~ V-7)

`--config` 인자로 로드한 설정(Neo4j URI 7688, RAN2 컬렉션명)을 사용하여 7개 검사를 수행한다.

| # | 검사 항목 | RAN2 특이점 |
| --- | --- | --- |
| V-1 | Neo4j + Qdrant 연결 | Neo4j KG URI + 4개 RAN2 컬렉션 존재 확인 |
| V-2 | 실행 파라미터 (TS/TR 번호가 RAN2 scope 내) | scope_specs (Phase-3 §2.1 참조) / scope_trs (Phase-5 §2.1 참조) 검증 |
| V-3 | 선행 Task 완료 | Phase-11 RAN2 state_file 기준 |
| V-4 | 파이프라인 간 선행 조건 | Phase-10 RAN2 state 조회 (config.base.wg == "RAN2") |
| V-5 | VDB 컬렉션 차원 = 선언된 인코더 차원 | RAN2 컬렉션(`ran2_ts_sections` · `ran2_cr_chunks` · `ran2_tr_sections`)의 Qdrant 실제 차원을 `embedding_registry` 선언과 대조. VDB Task 가 실행에 들 때만 |
| V-6 | TRImpact CSV 존재 | TR 입력 디렉토리의 tr_impact_mapping.csv |
| V-7 | FTP/Portal 접근 가능 | WG2_RL2 기반 URL 사용 |

### 4.2 결과 관측

실행 산출물:

| 산출물 | 경로 |
| --- | --- |
| run 디렉토리 | Phase-11 RAN2 로그 하위 `{YYYYMMDD}_{PIPELINE}_{TARGET}/` |
| pipeline.log | run 디렉토리 내부 |
| validation_report.json | run 디렉토리 내부 |
| update_history.json (누적) | Phase-11 RAN2 로그 디렉토리 내 update_history.json |

> RAN2 로그 디렉토리는 Phase-11 RAN2 전용 하위 디렉토리에 격리한다.
>

### 4.3 이상 상황 제어

실패 Task는 state_file에 미완료로 기록하고, 다음 실행 시 해당 Task부터 재개한다.

---

## Step-5 검증

### 5.1 검증 목표

검증 목표 G-1 ~ G-6을 적용한다.

### 5.2 성공 기준

성공 기준 S-TS-0~3, S-CR-0~3, S-TR-0~3을 RAN2 대상 목록에 적용.

### 5.3 검증 쿼리 (CQ)

아래 TS·CR·TR·멱등성 CQ 목록을 사용한다. 컬렉션명은 config에서 주입.

**TS 파이프라인 CQ**

| CQ | 목적 | Cypher / Qdrant |
| --- | --- | --- |
| CQ-TS-C1 | 수집 파일 존재 | TS 입력 디렉토리 내 `{spec}/*.docx` 존재 |
| CQ-TS-C2 | 버전 일치 | DOCX 파일명 버전 == FTP 최신 |
| CQ-TS-K1 | Section 수 | `MATCH (s:Section)-[:BELONGS_TO_SPEC]->(sp:Spec {specNumber: $spec}) RETURN count(s)` > 0 |
| CQ-TS-K2 | 계층 무결성 | level=1 외에는 parentSection 존재 |
| CQ-TS-K3 | Section 중복 없음 | sectionId group by count > 1 = 0 |
| CQ-TS-K4 | TSTable → Section | 모든 TSTable에 tableInSection 존재 |
| CQ-TS-K5 | TSFigure → Section | 모든 TSFigure에 figureInSection 존재 |
| CQ-TS-V1 | 포인트 수 | `WG TS Section VDB` 필터 `specNumber == $spec` count > 0 |
| CQ-TS-V2 | 필수 메타데이터 | sectionId·specNumber payload 존재 |
| CQ-TS-V3 | orphan 없음 | VDB sectionId ⊆ KG Section.sectionId |

**CR 파이프라인 CQ**

| CQ | 목적 | Cypher / Qdrant |
| --- | --- | --- |
| CQ-CR-C1 | DOCX 파일 존재 | CR DOCX 입력 경로에 `{tdoc}.docx` 존재 (§2.1 CR DOCX 입력 경로 참조) |
| CQ-CR-C2 | 수집 커버리지 | 수집 성공 / cr_list.csv 전체 (FTP 파일 부재 허용) |
| CQ-CR-K1 | CR 확장 속성 | 대상 회의 CR 가운데 CRPack에 실린 CR에 reasonForChange가 하나 이상 존재. 대상 회의 CR이 실린 CRPack이 없으면 SKIP. 모수를 CRPack CR로 잡는 까닭: Phase-4는 TSG 팩에 실린 CR 서식만 읽으므로 회의 TDoc 목록에서만 온 CR 노드에는 확장 속성이 처음부터 없다 |
| CQ-CR-K2 | modifiesSection | clausesAffected 있는 CR에 modifiesSection 관계 |
| CQ-CR-K3 | CRPack 노드 | 대상 회의 CRPack 존재 (해당 시) |
| CQ-CR-V1 | CR 포인트 수 | `WG CR Chunk VDB` 컬렉션 전체 count > 0 (Phase-10 RAN2 V3 FAIL과 유사하게 meetingId payload 제약 시 전체 카운트 허용) |
| CQ-CR-V2 | 필수 메타데이터 | tdocNumber payload 존재 |

**TR 파이프라인 CQ**

| CQ | 목적 | Cypher / Qdrant |
| --- | --- | --- |
| CQ-TR-C1 | DOCX 존재 | TR 입력 디렉토리 내 `{tr}/*.docx` |
| CQ-TR-C2 | 버전 일치 | DOCX 버전 == FTP 최신 |
| CQ-TR-C3 | 신규 TR 감지 보고 | --auto 모드 시 경고 출력 |
| CQ-TR-K1 | TechnicalReport 노드 | trNumber 일치, 필수 속성 적재 |
| CQ-TR-K2 | hasTRImpact 관계 | CSV 등록 TR에 관계 존재 |
| CQ-TR-K3 | impactsSpec 관계 | TRImpact 노드에 impactsSpec 존재 |
| CQ-TR-K4 | TR 중복 없음 | 동일 trNumber count > 1 = 0 |
| CQ-TR-V1 | 포인트 수 | `WG TR Section VDB` 필터 `trNumber == $tr` count > 0 |
| CQ-TR-V2 | 필수 메타데이터 | trNumber·trSectionId payload 존재 |
| CQ-TR-V3 | orphan 없음 | VDB trNumber ⊆ KG TechnicalReport.trNumber |

**멱등성 CQ**

| CQ | 목적 |
| --- | --- |
| CQ-IDEM-1 | TS 재실행 후 Section count 불변 |
| CQ-IDEM-2 | TS 재실행 후 VDB 포인트 수 불변 |
| CQ-IDEM-3 | CR 재실행 후 CR 노드 수 불변 |
| CQ-IDEM-4 | TR 재실행 후 TechnicalReport count 불변 |
| CQ-IDEM-5 | TR 재실행 후 VDB 포인트 수 불변 |

(CQ 수는 위 TS·CR·TR·멱등성 표에서 카테고리별로 확인)

### 5.4 멱등성 검증

동일 Task를 2회 실행해도 KG 노드/관계 수와 VDB 포인트 수가 불변임을 확인한다.

### 5.5 엣지 케이스

엣지 케이스 E-0a~E-10을 RAN2에 적용한다.

---

## Appendix A — 실측 수치

> **주의**: 구현·실행 완료 후 실측값으로 채운다. 구현 전 단계에서는 baseline(Phase-0~9 RAN2 적재 상태)만 기록한다.
>

### A.1 Baseline (Phase-0~10 RAN2 완료 시점)

> 아래 값은 원본 Phase Appendix A를 수치의 기준 자료로 참조한다 (Cross-Phase 수치 drift 방지). 최신 실측은 해당 Phase Appendix A에서 확인한다.

| 항목 | 값 | 출처 |
| --- | --- | --- |
| Meeting 노드 | [P10-V01] 참조 | Phase-10 RAN2 |
| Tdoc 노드 | [P1-V01] 참조 | Phase-1 RAN2 (Phase-10 증분 반영 후) |
| Spec 노드 (RAN2 14 + 타 WG 참조) | 129 | Phase-3 RAN2 + Phase-4 RAN2 동적 Spec 생성 (개별 Phase 미발급 V-ID) |
| Section 노드 | [P3-V01] 참조 | Phase-3 RAN2 (14 TS) |
| CR 노드 | 34,515 | Phase-1 RAN2 CR type 합계 (P1 V-ID 미발급) |
| TechnicalReport 노드 | [P5-V01] 참조 | Phase-5 RAN2 |
| Resolution 노드 | [P10-V04] 참조 | Phase-10 RAN2 |
| Qdrant `ran2_tdoc_chunks` | [P6-V11] 참조 | Phase-6 RAN2 |
| Qdrant `ran2_ts_sections` | [P7-V05] 참조 | Phase-7 RAN2 |
| Qdrant `ran2_cr_chunks` | [P8-V01] 참조 | Phase-8 RAN2 |
| Qdrant `ran2_tr_sections` | [P9-V04] 참조 | Phase-9 RAN2 |
| TS 입력 파일 | 14 DOCX | TS DOCX 입력 디렉토리 (Spec별 하위 폴더) |
| TR 입력 파일 | 8 DOCX | TR DOCX 입력 디렉토리 (TR별 하위 폴더) |
| CR cr_list.csv 총합 | 4,477행 | Rel-15 1,055 + Rel-16 1,103 + Rel-17 1,085 + Rel-18 964 + Rel-19 270 |
| CR 추출 DOCX | 7,480 | CR DOCX 입력 경로 (§2.1 참조) |
| TRImpact CSV 엔트리 | 16 | 8 TR |

### A.2 Section per TS (Baseline, Phase-3 RAN2)

| specNumber | Section count |
| --- | --- |
| 37.324 | 53 |
| 38.300 | 603 |
| 38.304 | 90 |
| 38.305 | 546 |
| 38.306 | 126 |
| 38.314 | 73 |
| 38.321 | 326 |
| 38.322 | 103 |
| 38.323 | 135 |
| 38.331 | 1,470 |
| 38.340 | 66 |
| 38.351 | 61 |
| 38.355 | 137 |
| 38.391 | 45 |

> 합계는 §3.3 #1 합산값 규칙으로 제거했다. Section 총 수는 Phase-3 Appendix A [P3-V01] 참조.

### A.3 Phase-11 RAN2 실행 결과 (감사 반영)

> 실측 출처: `logs/tsg/RAN/formal/RAN2/phase-11/update_history.json` (이 사례가 대조한 3개 run_id — 이후 `20260612_TR_38_744` 가 append 되어 현재 4개), `logs/tsg/RAN/formal/RAN2/phase-11/20260410_TS_38_391/validation_report.json`, `logs/tsg/RAN/formal/RAN2/phase-11/20260410_TR_38_744/validation_report.json`. CR run 은 dry-run 이라 validation_report 미생성.

**TS 파이프라인 (38.391, single-spec E2E)**

| Task | 상태 | 수치 |
| --- | --- | --- |
| TS-0 | SUCCESS | 다운로드 + 배치, 1/1 성공 |
| TS-1 | SUCCESS | Section 45→46, TSTable 3→3, TSFigure 10→10 |
| TS-2 | SUCCESS (단독 재실행) | VDB 30→31 points (`ran2_ts_sections`) |
| CQ (full run) | **9/10 PASS** (`update_history.json`) | FAIL 1건 구체 항목은 현 감사 범위 validation_report 에서 특정 보류 (TS-2 단독 재실행분으로 덮임) |
| CQ (TS-2 단독 재실행) | **3/3 PASS** | `validation_report.json` = V1=31, V2 sampling 미비 0, V3 orphan 0 |

**TR 파이프라인 (38.744, AI/ML Mobility)**

| Task | 상태 | 수치 |
| --- | --- | --- |
| TR-0 | SUCCESS | 다운로드 + 배치 |
| TR-1 | SUCCESS (단독 재실행; full run 첫 시도는 `NO_DATA`) | TechnicalReport MERGE, TRImpact 2건 (38.331 + 38.300) |
| TR-2 | SUCCESS (baseline) | 0 points 추가 (`ran2_tr_sections` 는 기존 Phase-9 적재 유지) |
| CQ (full run) | **10/10 PASS** (`update_history.json`) | |
| CQ (TR-1 단독 재실행) | **4/4 PASS** | `validation_report.json` = K1 완전, K2=2, K3=2, K4=1 |

**CR 파이프라인 (RAN2#131, dry-run)**

| 항목 | 값 |
| --- | --- |
| CR-0 dry-run | 155 CR 감지 (cr_list.csv 에서 RAN2#131 필터, 전부 `dry_run: true`) |
| CR-1 / CR-2 | `steps_completed=[]`, 실적재 없음 |
| CR baseline (Phase-4/8 RAN2) | Appendix A.1 (CR: [P4-V04], `ran2_cr_chunks`: [P8-V01]) 참조 |
| CQ | **N/A** (`update_history.json.cq_result="N/A"`; `validation_report.json` 미생성) — 실측재 적재 + CQ 평가는 후속 과제 |

### A.4 알려진 제약 (Phase-3 RAN2 trailing-zero 버그) — **해결 완료**

과거 이슈: Phase-3 RAN2 파서가 specNumber의 trailing zero를 제거하여 `38.300` → `38.3`, `38.340` → `38.34`, `37.320` → `37.32`로 저장. 해당 3개 Spec에 대한 CQ-TS-K1은 FAIL (0 sections).

해결 (README §"후속 조치" 참조): `SPEC_ABBREV` 매핑 마이그레이션 적용 + Loader 수정. **실측 재검증 범위**는 TS 38.391 E2E 1건 (cq_result `9/10 PASS` + TS-2 단독 재실행 `3/3 PASS`), TR 38.744 E2E 1건 (cq_result `10/10 PASS` + TR-1 단독 재실행 `4/4 PASS`), CR RAN2#131 dry-run 1건 (cq_result `N/A`). 과거 "227/227 PASS 전수 재검증, 14 TS 모두 정상 동작" 서술은 `logs/tsg/RAN/formal/RAN2/phase-11/update_history.json` (감사 시점 3개 run_id) 및 `validation_report.json` 2건과 대조한 결과 근거 부재로 확인되어 철회. 14개 TS × 10 CQ = 140, 8 TR × 10 CQ = 80 전수 실행은 현 감사 범위에서 미입증 — SPEC 노드 통합 마이그레이션 자체는 적용 완료했으나, 14 TS 전수 실행에 의한 재검증은 후속 과제.


## 실행 구현과 원문 계약의 대조 기록

위 설계 원문은 보존했습니다. TS·TR 수집은 임시 위치에서 검증·해제한 뒤 배치하고, 본문 부재·해제 실패는 기존 입력을 보존합니다. 상태·이력·보고서는 임시 JSON 교체로 저장하고 dry-run은 로그·이력·상태를 쓰지 않습니다. 임베딩 응답 수가 청크 수와 다르면 새 포인트 적재·정리를 시작하지 않습니다. 설정 WG의 경로·컬렉션·상태 기본값을 모두 적용한 뒤 명시 override를 읽습니다.

현재 구현은 TS 11개·CR 7개·TR 10개, 합계 28 CQ이고 멱등성 5개는 미구현입니다. 개별 CQ 판정·온톨로지와 기존 SKIP 집계 정책은 유지합니다. 전체 완료 기록에는 비어 있지 않은 CQ 결과, SKIP을 제외한 FAIL 0건, 보고서 저장·검증기 종료 성공을 요구합니다. TS·TR의 혼합 결과는 통과한 대상만 완료로 기록하며 CR의 기존 전체 범위 판정은 유지합니다. 기록의 과거 7건과 현재 코드의 고정 SKIP을 구분했으며, 개별 CQ 보고서가 없다는 상태를 step 문서에 반영했습니다. 실제 수집·적재·CQ는 이번에 재실행하지 않았습니다.

설계 §2.1의 TR `scope_trs`·전용 FTP 필드와 로더 구현이 다릅니다. §0.7의 멀티 버전 범위 밖 설명과 §3.3의 release-aware 확장, TS 원자성 설명과 실제 원본 동기화·KG 삭제·부분 upsert 사이의 차이도 별도 검토 대상으로 남겼습니다. 관련 TS·회의 선행 조건, 동시 실행·실행 식별자·롤백을 완료했다고 처리하지 않습니다.

현재 자동 수집은 원격 판이 같아도 상태가 `completed`가 아닌 TS/TR을 다시 수집하여 후속 Task를 재시도합니다. Task 처리와 대상별 CQ 검증을 마치고 검증 연결 종료·보고서 저장까지 성공한 대상을 완료로 기록합니다. 이 재시도는 원본 동기화·KG 삭제·벡터 upsert를 함께 되돌리는 롤백과는 별도의 동작입니다.
