# 모뎀 블록 기술 분석 보고서 가이드

모뎀 기능 블록(RX-A\~F, TX-A\~C)별로 RAN1 회의의 표준화 동향을 분석하는 보고서입니다. KG에서 Agreement·Conclusion/WA·CR·TR을 조회하고, VectorDB에서 관련 원문을 검색해 담당 블록의 변경사항과 구현 고려사항을 정리합니다.

블록 설정의 키워드와 검색 질의를 조정하면 담당 영역에 맞는 보고서를 만들 수 있습니다. 승인 에이전트가 작성한 초안을 근거 ID·원문과 대조하고, 검증기 결과를 확인해 구현 우선순위 판단에 활용합니다.

> **실행 공통 설정**: [카탈로그의 선행 조건](report_catalog.md#회의-보고서의-선행-조건)과 [현재 대화 작업팩·선택 CLI](report_catalog.md#승인-cli-설정과-실행-모드)를 먼저 따릅니다. 일반 생성 중 종료 코드 4가 나오면 연결된 작업팩 절차로 작성·재개합니다. 아래 RAN1 예시는 해당 회의 KG·유형별 VDB를 갖춘 실행용 코드 폴더에서 절대 경로 `$PY`와 그 폴더의 `.env`를 사용합니다.

---

## 개요

| 항목 | 내용 |
|:-----|:-----|
| 스크립트 | `scripts/capability/answer/reports/generate_block_report.py` |
| 검증기 | `scripts/capability/answer/reports/validate_block_report.py` |
| 설정 파일 | `ontology/config/block_keyword_mapping.json` |
| 출력 | `logs/capability/answer/reports/block/{meeting}_{block}_{short_name}.md` (파일명에서는 `#`를 제거하고 블록 ID의 `-`를 `_`로 바꿈) |
| 데이터 소스 | Neo4j KG (Phase 1-5) + Qdrant VDB 4개 (Phase 6-9). 보고서 헤더에 실제 사용 컬렉션·검색 0건·검색 생략을 구분해 표시 |
| 작성 방식 | 기본: 현재 대화 (`session`) / 선택: CLI 자동 위임 / `--no-llm`: 미완료 데이터 초안 |
| 완료 확인 | 실행한 DB 범위의 원문·근거 ID, 유형별 검사 결과, 독립 검토, 최종 파일을 확인 |
| 실행 시간 | 사내 환경에서 조회·초안 생성·에이전트 작성 단계를 각각 측정 |
| 검증 항목 | 4계층 검사. 실행 대상에 따른 항목수·PASS/WARN/FAIL 확인 |

---

## 실행 방법

```bash
# 단일 블록 생성
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --block "RX-D" --meeting "RAN1#122b"

# 설정된 전체 블록 생성 (기본 설정: 9개)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#122b"

# RX 체인만 생성 (RX-A~F)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --chain RX --meeting "RAN1#122b"

# TX 체인만 생성 (TX-A~C)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --chain TX --meeting "RAN1#122b"

# 다른 미팅의 보고서 생성
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#123"

# LLM 없이 (데이터 수집만)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#122b" --no-llm

# VDB 없이 (KG만)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#122b" --no-vectordb

# 검증 실행
"$PY" -B scripts/capability/answer/reports/validate_block_report.py --meeting "RAN1#122b"
```

### CLI 파라미터

| 파라미터 | 기본값 | 설명 |
|:--------|:------|:-----|
| `--block BLOCK` | — | 블록 ID (예: `RX-D`, `TX-A`) |
| `--meeting MEETING` | (필수) | 미팅 번호 (예: `RAN1#122b`) |
| `--all` | — | 설정된 블록 전체 생성 (기본 설정: 9개) |
| `--chain {RX,TX}` | — | 특정 체인만 생성 |
| `--no-llm` | — | LLM 합성 건너뛰기 (데이터만) |
| `--no-vectordb` | — | VDB 검색 건너뛰기 (KG만) |
| `--output-dir PATH` | `logs/capability/answer/reports/block/` | 출력 경로 (실행 시 생성) |

`--block`·`--all`·`--chain` 중 하나를 선택합니다. 선택한 체인에 블록 설정이 없으면 종료 코드 1로 알립니다.

일반 실행에서 KG·VectorDB 연결, 로컬 임베딩 또는 검색이 실패하면 해당 블록의 생성을 실패로 처리합니다. KG만 사용할 때는 `--no-vectordb`를 지정합니다. 생성 파일은 완성된 내용을 원자적으로 교체하며, 저장 도중 오류나 중단이 발생하면 기존 파일과 재시도 경로를 유지합니다.

생성 위치를 바꿨다면 `REPORT_DIR`에 생성 때 `--output-dir`로 지정한 경로를 넣고 검증기에도 전달합니다.

```bash
"$PY" -B scripts/capability/answer/reports/validate_block_report.py \
  --meeting "RAN1#122b" --block RX-D --report-dir "$REPORT_DIR" \
  --output "$REPORT_DIR/validation.json"
```

검증기는 선택한 회의·블록에 해당하는 파일을 찾습니다. 같은 블록의 보고서가 두 개 이상이면 각 실행 결과를 별도 디렉토리로 나눠 다시 검사합니다.

---

## 보고서 구조

```
§0 블록 요약
   - 근거가 있는 핵심 결정 최대 5개
   - 블록 영향 종합 평가
   - 주요 기여 회사
   데이터: KG Agreement·Conclusion/WA·회사별 TDoc 통계

§1 표준화 결정사항
   - 확정 사항과 FFS 항목 (Agreement 본문)
   - Conclusion/Working Assumption
   데이터: KG Agreement/Conclusion/WA

§2 기술 상세
   - Spec 현행 규정 (TS 조문 핵심)
   - TDoc 기술 동향 (회의 제안/논의)
   - 구현 기술 포인트 (종합)
   데이터: VDB ts_sections + tdoc_chunks → LLM 합성

§3 CR 변경 영향
   - Release·Work Item별 CR 분류 및 시간축 변경 흐름
   - 구현 영향도 평가
   데이터: KG CR + VDB cr_chunks → LLM 합성

§4 TR 연구 시사점
   - TR별 연구 결과 요약
   - 구현 시사점
   데이터: KG TR + VDB tr_sections → LLM 합성

§5 구현 권고
   - 우선순위별 구현 항목
   - 리스크 및 대응 방안
   데이터: KG Agreement·미합의 Conclusion → LLM 합성

부록 A: Agreement 전체 목록 (ID, 미팅, FFS, 본문 200자)
부록 B: Conclusion/Working Assumption 전체 목록
부록 C: VDB 검색 원문 (4컬렉션별 상위 결과)
```

### 섹션별 데이터 소스

| 섹션 | KG | VDB tdoc | VDB ts | VDB cr | VDB tr | LLM |
|------|:--:|:--------:|:------:|:------:|:------:|:---:|
| §0 블록 요약 | ● | | | | | ● |
| §1 결정사항 | ● | | | | | ● |
| §2 기술 상세 | | ● | ● | | | ● |
| §3 CR 영향 | ● | | | ● | | ● |
| §4 TR 시사점 | ● | | | | ● | ● |
| §5 구현 권고 | ● | | | | | ● |
| 부록 A/B | ● | | | | | |
| 부록 C | | ● | ● | ● | ● | |

각 섹션은 입력 근거의 범위에 맞춰 작성합니다. 결정 조회가 0건이면 결정·권고 섹션에 조회 결과를 표시합니다. TS와 TDoc 원문이 모두 0건이면 §2에 원문 입력 상태를 표시하고, TR 메타데이터만 있으면 §4에 번호·제목과 원문 입력 상태를 표시합니다. 이 경우 해당 섹션의 에이전트 호출은 생략합니다.

---

## 블록 구성 (9개)

| ID | 이름 | 체인 | 도메인 키 | TS 검색 접두 예시 |
|:---|:-----|:----:|:---------|:--------|
| RX-A | Rx Front-End & AGC | RX | timing, PDSCH, PUSCH | 38.211-4, 38.213-4 |
| RX-B | Cell Search & Sync | RX | beam, timing, PDCCH | 38.211-7.4.2, 38.213-4 |
| RX-C | FFT & Resource Demapping | RX | PDSCH, PDCCH, timing, MIMO | 38.211-4.4, 38.211-7.3.1 |
| RX-D | Channel Estimation & Interference | RX | MIMO, CSI, beam, AI_ML | 38.211-7.4.1, 38.214-5.2.1 |
| RX-E | Detection & CSI/Mobility Measurement | RX | CSI, MIMO, beam, PDSCH, AI_ML | 38.214-5.2.2, 38.215-5.1 |
| RX-F | Channel Decoder & HARQ | RX | HARQ, PDSCH, PDCCH | 38.212-7.2, 38.212-7.3 |
| TX-A | Tx Channel & RS Generation | TX | PUSCH, PUCCH, HARQ, CSI, beam | 38.211-6.3, 38.211-6.4 |
| TX-B | DFT & IFFT Waveform | TX | PUSCH, timing, MIMO | 38.211-5.3, 38.211-6.3.1 |
| TX-C | Tx Front-End & Power Control | TX | power_control, PUSCH, PUCCH | 38.213-7, 38.213-7.1 |

---

## 데이터 파이프라인

```
1. 블록 설정 로드
   block_keyword_mapping.json → primary_keywords, neo4j_regex, noise_regex, vdb_queries

2. 도메인 용어 조회
   domain_keys → RAN1 domain_synonyms.json 의 TS 용어. 실행 로그에 개수와 일부 항목을 기록하며, 검색 정규식·VDB 질의·프롬프트는 각 설정값을 사용

3. Neo4j KG 쿼리 (5종)
   ① Agreement: regex 매칭 → noise_regex 제외 → 미팅 필터
   ② Conclusion/WA: 동일 패턴
   ③ CR: regex 매칭 (reasonForChange, summaryOfChange)
   ④ TDoc 통계: 회사별 기여도
   ⑤ TR: trTitle/scope regex 매칭

4. VDB 시맨틱 검색 (4컬렉션)
   vdb_queries의 쿼리 문자열 + KG-guided 확장 → Qdrant 검색
   컬렉션: tdoc_chunks, ts_sections, cr_chunks, tr_sections
   결과를 KG whitelist로 필터링 (관련 TR만 유지)
   미팅 필터의 TDoc·CR 검색이 실제로 0건이면 미팅 제한을 풀어 이력 자료 검색

5. LLM 합성 (§0~§5)
   KG 데이터 + VDB context → 현재 대화의 서술 (CLI 자동 위임 선택 가능) → 기존 검증·보고서 렌더링 → 독립 검토
   각 섹션별 전용 프롬프트, VDB 출처 태그 [VDB-TS:*], [VDB-TDoc:*] 등 인용

6. 후처리
   VDB 태그와 검색 결과의 출처 대조, 수식 표시용 서식 정리, 보고서 조립
```

수식 후처리는 달러 구분자와 단순 문자 서식을 정리합니다. 분수·윗줄·취소선처럼 의미를 해석해야 하는 명령은 인자와 함께 보존합니다. L3 검사에서 남은 LaTeX 명령을 알리면 원문과 대조해 표기를 확인합니다.

TDoc·CR의 이력 자료를 인용할 때는 문서의 미팅을 확인합니다. 검색 결과에 미팅 메타데이터가 있으면 프롬프트와 부록의 출처 옆에 `meeting=...`으로 표시합니다. TS·TR 검색은 미팅 필터를 사용하지 않습니다. 생성 중 검색 결과와 일치하지 않는 VDB 출처 태그가 나오면 해당 블록의 저장을 중단하므로, 오류에 나온 출처와 입력 근거를 대조한 뒤 다시 실행합니다.

---

## 설정 파일: block_keyword_mapping.json

위치: `ontology/config/block_keyword_mapping.json`

### 구조

아래는 필드 관계를 보여 주는 개략 예시입니다. `...`로 생략한 값은
실제 설정 파일의 해당 목록과 문자열로 채웁니다.

```text
{
  "metadata": {
    "version": "1.0",
    "description": "모뎀 블록별 키워드 매핑"
  },
  "blocks": {
    "RX-A": {
      "name": "Rx front-end + TD-AGC",
      "short_name": "Rx Front-End & AGC",
      "chain": "RX",
      "domain_keys": ["timing", "PDSCH", "PUSCH"],
      "primary_keywords": ["AGC", "gain control", "front-end", ...],
      "neo4j_regex": "(?si).*(AGC|gain control|front.end|...)...",
      "noise_regex": "(?si).*(sidelink|NTN|...)...",
      "vdb_queries": {
        "tdoc_chunks": ["쿼리1", "쿼리2", "쿼리3"],
        "ts_sections": ["쿼리1", "쿼리2"],
        "cr_chunks": ["쿼리1"],
        "tr_sections": ["쿼리1"]
      },
      "ts_sections_override": ["38.211-4", "38.211-4.1", ...],
      "block_glossary": {"AGC": "Automatic Gain Control", ...}
    }
  }
}
```

### 필드 설명

| 필드 | 용도 |
|:-----|:-----|
| `name` | 블록 정식 명칭 (내부 식별) |
| `short_name` | 보고서 헤더에 표시되는 이름 |
| `chain` | `RX` 또는 `TX` (체인 필터용) |
| `domain_keys` | RAN1 사전의 TS 용어를 조회해 실행 로그에 표시하는 도메인 키 |
| `primary_keywords` | KG 정규식 조회 뒤 Agreement·Conclusion/WA에 적용하는 추가 문자열 필터. 대소문자를 구분하지 않고 본문에 핵심어가 하나 이상 포함된 항목을 유지 |
| `neo4j_regex` | KG 쿼리에 사용하는 정규식 (Agreement/CR 매칭) |
| `noise_regex` | 제외할 패턴 (다른 블록 소관 항목 필터링) |
| `vdb_queries` | VDB 4컬렉션별 검색 질의 목록. 각 질의는 내용이 있는 문자열로 지정 |
| `ts_sections_override` | TS 섹션 번호 접두. `TS {접두} section specification` 형식의 의미검색 질의에 사용(접두마다 3건). 검색 결과의 ID를 제한하는 필터와 구분 |
| `block_glossary` | 블록 전용 약어 정의 |

---

## 검증 체계

검증기: `scripts/capability/answer/reports/validate_block_report.py`

### 4계층 검사

| 계층 | 항목수 | 내용 |
|:-----|:------|:-----|
| **L1** 데이터 정합 | 입력·실행 모드에 따라 변동 | 필수 헤더, Agreement·FFS·Conclusion/WA·CR 건수의 KG 대조, 부록 A/B 행수, ID 유효성, 미팅 일치 |
| **L2** 블록 간 교차 | 최대 4항목 | 최대 중복률 <30%, 인접 평균 중복률 <25%, union 커버리지 >40%, 할당·중복 통계 |
| **L3** 작성 결과 검사 | 입력에 따라 변동 | Agreement ID 유효성, §0 수치 포함, LaTeX 잔존, 섹션 완전성, 블록명 혼입 |
| **L4** 근거 반영·VDB 출처 | 입력에 따라 변동 | §1/§5의 FFS 언급 수, 본문·부록 VDB 태그 대응, CR/TR 본문 반영, 필수 헤더 수치와 사용 컬렉션의 부록 수록 |

요청한 회의·블록과 보고서 헤더의 식별자가 일치해야 합니다. Agreement·FFS·Conclusion/WA·CR 총건수와 세 기간별 건수·TR·전체 TDoc, VDB 4개 컬렉션의 헤더 수치를 필수 입력으로 검사합니다. 수치 누락은 FAIL로 기록하고 나머지 검사를 이어갑니다. VDB 검색 0건은 네 수치가 모두 명시된 경우에 판정합니다.

헤더는 첫 구분선 또는 본문 제목 앞에서 읽고, 코드 블록 안의 예제는 검사 대상에서 제외합니다. 같은 필수 수치·회의·블록 헤더가 반복되면 파싱 FAIL로 기록하므로 현재 실행의 값만 한 번씩 남깁니다.

CR 기간별 합계는 총건수와, FFS 건수는 Agreement 총건수와 대조합니다. CR은 CR 문서 번호와 미팅 정본 ID의 조합으로 집계하며, 여러 Spec에 연결된 CR도 한 건으로 셉니다. Spec별 영향 관계·섹션과 CR Pack·Work Item 연결은 함께 보존합니다. 이번 미팅은 요청한 회의의 정본 ID로 구분합니다. 최근 범위는 로컬 Meeting 목록에서 직전 5개 회의이며 CR이 없는 회의도 포함합니다. 회의 숫자와 정본 ID의 접미사 순서로 정렬하고, 그보다 오래된 CR은 이력으로 분류합니다. 요청 회의 이후의 CR은 분석 범위에서 제외합니다. KG 대조 시 조회 행의 식별자 집합으로 각 기간별 건수를 확인합니다. L4의 FFS 검사는 용어 언급 수를 세는 보조 지표이며 각 FFS의 실제 반영 여부는 근거 ID와 원문으로 확인합니다.

일반 실행에서는 Neo4j 연결·조회와 블록 설정 읽기도 검사에 포함됩니다. 이 단계에서 오류가 나면 FAIL로 기록하고 종료 코드 1을 반환합니다. 파일 구조·본문·부록만 점검하려면 `--skip-neo4j`를 지정합니다. 이 모드에서는 KG 대조 생략이 WARN으로 남고 DB 자격증명을 사용하지 않습니다.

종료 코드 0은 실행한 검사에서 FAIL이 없다는 뜻입니다. WARN에는 출처 ID·VDB 태그 대응처럼 원문과 대조할 항목도 포함되므로 결과 JSON의 내용을 확인합니다. 문장의 의미와 구현 권고는 원문 및 독립 검토로 확인합니다. 두 개 이상의 보고서를 검사하면 JSON의 `blocks`에 `CROSS-BLOCK` 결과가 추가되며 `summary.total_blocks`는 실제 보고서 수를 나타냅니다.

**완료 확인**: 선택한 블록과 데이터 범위로 검증기를 실행하고 실제 항목수·PASS/WARN/FAIL을 보존합니다. 미완료 표시와 원문 인용을 확인하고 현재 대화의 작업팩 또는 선택한 CLI의 호출 근거·독립 검토 결과도 함께 보존합니다.

---

## 다른 미팅의 보고서 생성

해당 미팅의 데이터를 적재한 뒤 `--meeting`을 바꾸면 같은 파이프라인으로 보고서를 생성할 수 있습니다.

```bash
# RAN1#123 미팅 보고서 생성
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#123"

# 검증
"$PY" -B scripts/capability/answer/reports/validate_block_report.py --meeting "RAN1#123"
```

### 전제 조건

1. **해당 미팅의 KG 적재**: Phase 1-5로 미팅과 TDoc·결정·CR·TR 등 분석할 자료를 Neo4j에 적재합니다.
2. **관련 원문의 VDB 적재**: Phase 6-9로 사용할 컬렉션을 Qdrant에 구축합니다. `--no-vectordb`를 지정하면 KG만 사용합니다.
3. **블록 설정 확인**: 모뎀 블록 구분은 여러 미팅에 공통으로 사용할 수 있습니다. 새 미팅의 기술 용어를 반영하려면 검색 키워드를 조정합니다.

### 미팅 간 설정 재사용

설정 파일(`block_keyword_mapping.json`)은 **모뎀 하드웨어 아키텍처**에 따라 블록을 구분합니다. 같은 설정을 여러 미팅에 적용하면 블록별로 검색된 자료를 일관된 구조로 비교할 수 있습니다.

---

## 다른 도메인/키워드로 확장

`block_keyword_mapping.json`에서 블록과 검색 조건을 조정해 담당 영역을 확장할 수 있습니다.

### 새 블록 추가

`block_keyword_mapping.json`의 `blocks`에 새 블록을 추가합니다.

```text
"RX-G": {
  "name": "새 블록 이름",
  "short_name": "New Block",
  "chain": "RX",
  "domain_keys": ["관련_도메인_키"],
  "primary_keywords": ["keyword1", "keyword2"],
  "neo4j_regex": "(?si).*(keyword1|keyword2).*",
  "noise_regex": "",
  "vdb_queries": {
    "tdoc_chunks": ["시맨틱 검색 쿼리"],
    "ts_sections": ["TS 검색 쿼리"],
    "cr_chunks": ["CR 검색 쿼리"],
    "tr_sections": ["TR 검색 쿼리"]
  },
  "ts_sections_override": ["38.XXX-N.N"],
  "block_glossary": {"약어": "풀이"}
}
```

생성기는 설정에 추가한 블록을 `--block`·`--chain`·`--all`로 선택할 수 있습니다. 검증기까지 확장하려면 `validate_block_report.py`의 `BLOCK_IDS`에도 같은 ID를 추가하고, 새 블록의 인접 관계에 맞게 `layer2_cross_block()`의 `chain_pairs`를 검토합니다. 작은 보고서 한 건으로 생성·검증을 실행한 다음 대상 범위를 넓힙니다.

### 키워드 조정

기존 블록의 조회 범위는 다음 항목으로 조정합니다.

1. `primary_keywords`: Agreement·Conclusion/WA의 추가 선별에 사용할 핵심어를 조정합니다.
2. `neo4j_regex`: KG에서 조회할 주제를 조정합니다.
3. `noise_regex`: 제외할 주제를 지정합니다.
4. `vdb_queries`: 찾으려는 원문의 관점에 맞춰 검색 질의를 조정합니다.

작은 미팅 한 개에서 조회 건수와 실제 관련 문서를 함께 확인한 뒤 범위를 넓힙니다.

### 도메인 확장

`domain_keys`는 `ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json`의 TS 용어를 조회해 실행 로그에 표시합니다. 검색에 반영할 용어는 `neo4j_regex`와 `vdb_queries`에 직접 지정합니다. slot·symbol처럼 여러 블록에 걸쳐 쓰이는 용어를 추가할 때는 실제 검색 결과를 확인하며 범위를 조정합니다.

---

## 관련 문서

- 보고서 카탈로그: `docs/capability/answer/reports/report_catalog.md`
- [도메인 용어 사전 생성·검증 안내](../../../../scripts/tsg/RAN/domain-vocab/README.md)
- Cypher 쿼리 표준: `docs/capability/answer/standards/query_standards.md`
- 도메인 동의어: `ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json`
