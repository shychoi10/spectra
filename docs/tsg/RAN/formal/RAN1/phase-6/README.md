# RAN1 Phase-6: VectorDB Construction

## 개요

3GPP RAN1 TDoc 원문을 Vector DB(Qdrant)에 넣어 의미 검색을 할 수 있게 한다. Phase-1~5 에서 만든 Knowledge Graph 의 메타데이터(회의, 회사, release, 안건)로 검색 결과를 거를 수 있다.

이 문서의 주요 수치·검증 결과·알려진 한계는 기존 구축·조회 기록이다. 본문의 “지금”은 해당 집계의 관측 시점을 가리킨다. 현재 환경의 입력·컬렉션 상태와 검색 품질은 [Step-3](step3_validation.md)의 절차로 다시 확인한다. 실행 옵션은 [Step-2](step2_loading.md)의 현행 적재 절차를 따른다.

## 목표

- **핵심 기능**: TDoc 원문 의미 검색, KG 메타데이터 필터링
- **대상 사용자**: 표준화 담당자, 특허/IP 담당자
- **검증 질문(CQ)**: 13개. 정의는 Spec(`design-spec/tdoc_vectordb_specs(Tdoc).md`), 데이터셋은 `logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.json` 에 있다.

## 입력 데이터

| 입력 | 형태 | 용도 |
|------|------|------|
| TDoc 파일 (docx, docm) | 본문(Word) | 원문 파싱 → 청크 → 임베딩 |
| Neo4j KG (Phase-1~5) | 그래프 | 청크에 붙일 메타데이터 (회사, release, 안건) |

TDoc 파일은 `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/{회의}/Docs/{TDoc 번호}/` 아래에 있다.

## 단계 구성

| 단계 | 하는 일 | 상세 문서 |
|------|------|------|
| Step-1 | TDoc 파싱, 그림·표 추출, OMML·OLE 수식 판독, 절 단위 청킹 | [step1_parsing.md](step1_parsing.md) |
| Step-2 | 청크에 KG 메타데이터 붙이기 → 로컬 bge-m3 로 임베딩 → Qdrant 적재 | [step2_loading.md](step2_loading.md) |
| Step-3 | 무결성, 검색 품질, 메타데이터 필터, KG 정합성 검증과 적재되지 않은 문서 원인 조사 | [step3_validation.md](step3_validation.md) |

청킹은 절 제목을 기준으로 나누고, 100 토큰보다 작은 청크는 앞 청크와 합치며 2,000 토큰보다 큰 청크는 나눈다(`07_rechunk_all.py` 의 `MIN_TOKENS` · `MAX_TOKENS`).

## 주요 수치

### 지금 상태

| 항목 | 값 | 어디서 센 값인가 |
|------|-----|------|
| 원본 TDoc 디렉토리 | 126,073개 (회의 66개) | `data/corpus/tsg/RAN/formal/meetings/RAN1/derived/*/Docs/` 아래 디렉토리 수 |
| 파싱된 TDoc | 119,870개 (회의 62개) | `vectordb/parsed/tdocs/RAN1/` 아래 TDoc 디렉토리 수 (모두 `chunks.json` 있음) |
| 그중 TDoc 번호 기준 | 119,867개 | RAN1#100 과 RAN1#100-e 양쪽에 들어 있는 TDoc 3개를 하나로 센 값 |
| Qdrant 에 들어간 TDoc | 119,866개 | `ran1_tdoc_chunks` 의 `tdocNumber` 값 수 |
| Qdrant 포인트 | 1,052,644개 | `ran1_tdoc_chunks`, 로컬 bge-m3 1024차원 |
| 메타데이터가 채워진 TDoc 비율 | source 99.3% · release 71.0% · agendaItem 100% (빈 것 1개) · type 100% | `ran1_tdoc_chunks` 의 TDoc 119,866개 기준 ([step2_loading.md](step2_loading.md) 「메타데이터 붙이기」) |

원본에만 있는 회의 4개는 아직 파싱하지 않았다.

- RAN1#125: TDoc 디렉토리 1,653개가 있다. Phase-10 기록(`logs/tsg/RAN/formal/RAN1/phase-10/update_history.json`)에서 이 회의는 `failed` 뒤 `not_ready` 로 남아 있다. 이 기록에는 대기 사유가 적혀 있지 않다.
- RAN1#126, #126bis, #127: 회의 폴더에 안내 파일(`Welcome_to_RAN_WG1`) 하나만 있다.

파싱한 TDoc 가운데 1개(RAN1#93 의 R1-1805895)는 청크가 모두 빈 본문이라 Qdrant 에 한 점도 들어가지 않았다. 그래서 TDoc 번호 기준 119,867개보다 1개 적은 119,866개가 들어갔다.

청크 수와 포인트 수의 차이는 아래처럼 맞아떨어진다. 파싱 결과의 `chunks.json` 을 적재기(`qdrant/02_load_qdrant.py`)와 같은 규칙으로 다시 세고, 그렇게 만든 포인트 ID 집합이 컬렉션의 포인트 ID 집합과 같은 것을 확인했다.

| 항목 | 값 |
|------|-----|
| 파싱 결과의 청크 | 1,052,665 |
| 빈 본문이라 넣지 않은 청크 | 1 |
| 포인트 ID 가 겹쳐 하나로 합쳐진 청크 | 20 |
| 컬렉션 포인트 | 1,052,644 (= 1,052,665 − 1 − 20) |

### 문서 유형 (Qdrant `type` 값)

| 유형 | TDoc 수 | 청크 수 |
|------|-----:|-----:|
| discussion | 90,891 (75.8%) | 913,550 |
| other | 11,436 (9.5%) | 64,513 |
| draftCR | 6,201 | 20,647 |
| LS out | 4,468 | 5,158 |
| CR | 4,306 | 23,502 |
| LS in | 1,896 | 1,967 |
| draft TR | 261 | 8,567 |
| report | 84 | 11,219 |
| agenda | 82 | 275 |
| draft TS | 80 | 2,177 |
| Work Plan | 80 | 718 |
| pCR | 61 | 293 |
| response | 16 | 37 |
| WID new | 3 | 19 |
| WI summary | 1 | 2 |
| 합계 | 119,866 | 1,052,644 |

적재기는 `type` 에 `chunks.json` 의 `metadata.type`(메타데이터 단계가 KG 의 Tdoc 유형으로 채운 값)을 넣고, 그 값이 없을 때만 파서가 정한 유형을 쓴다. 지금 컬렉션의 TDoc 119,866개는 모두 KG 에 Tdoc 노드가 있고, `type` 이 모두 KG 의 `type` 과 같다.

- 수식: 수식 추출 결과(`equations.json`)가 있는 TDoc 119,870개 가운데 수식이 하나 이상 든 것이 48,833개(40.7%)이고, 수식은 모두 2,316,147개다.
- 그림: 파싱 결과의 `figures/` 아래 이미지 파일은 373,992개다.
- release: 청크 201,320개(19.1%)는 `release` 값이 비어 있다. TDoc 로 세면 34,817개다 (아래 「알려진 한계」 참고).

### Phase-6 를 처음 만들 때의 기록

처음에는 RAN1#120 한 회의(TDoc 1,621개, 포인트 1,707개)로 시험한 뒤 RAN1#84 ~ #122bis 의 회의 59개로 넓혔다. 그 뒤 RAN1#123, #124, #124bis 가 더해져 지금 수치가 되었다. 이 가운데 #124 · #124bis 는 Phase-10 으로 더했다.

| 항목 | 당시 값 |
|------|-----|
| 메타데이터 단계가 처리한 TDoc | 116,102 (`vectordb/parsed/tdocs/RAN1/metadata_enrich_report.json`) |
| KG 메타데이터 | 원래 다 있던 79,157 + 새로 채운 36,919. KG 에서 찾지 못한 것 26 (당시 같은 파일) |
| Qdrant 포인트 | 적재 직후 889,396, 그 뒤 증분 적재로 889,534 (원격 임베딩 1536차원) |

지금의 `metadata_enrich_report.json` 은 가장 최근 메타데이터 단계의 기록이라 위 당시 값과 다르다. 이 기록에서는 TDoc 119,870개 가운데 35,284개를 새로 채웠고 84,586개는 이미 채워져 있었으며, KG 에서 찾지 못한 것은 0개다. 그때 Neo4j 에서 읽은 TDoc 은 127,150개다.

## 검증

### 검증 단계

| Level | 이름 | 검증 내용 | 결과 |
|-------|------|----------|------|
| 1 | Integrity | `chunks.json` 필수 필드 · chunkId 유일 · 토큰 범위 · 그림 · 표 파일 | 결과 파일 없음 |
| 2 | Search Quality | CQ 13개, 기준 Recall@10 ≥ 90% | 기준 미달 (아래 「CQ 검색 결과」) |
| 3 | Metadata Filter | 단일 필터 19개 · 복합 필터 5개 | PARTIAL (판정 근거였던 type 사례 `LS in` 0건이 지금은 TDoc 1,896개로 바뀌어 다시 검증해야 한다) |
| 4 | KG Consistency | Neo4j 와 Qdrant 의 대조 (표본 1,000개) · 커버리지 | FAIL (판정 근거는 `type` 불일치 99/985 · 커버리지 93.89% 였다. 지금은 TDoc 119,866개의 `type` 이 모두 KG 와 같아 다시 검증해야 한다) |

Level 3 · 4 는 예전 컬렉션을 읽기만 해서 잰 값이다(결과 파일은 쓰지 않았다). 그때 둘 다 실패한 원인은 컬렉션 payload 의 `type` 이 KG 값이 아니라 예전 파서 값으로 남아 있던 것이다. 지금 컬렉션의 `type` 은 KG 값이므로 두 Level 은 다시 검증해야 한다. 검사 내용과 원인은 [Step-3 가이드](step3_validation.md)에 있다.

위 표의 Recall@10 ≥ 90%는 당시 설계 목표입니다. 현행 스크립트는 질문 유형별 일치 조건으로 판정하며, 라벨 검토가 필요한 질문은 `UNVERIFIED_LABELS`로 보류합니다. 질문별 recall과 PASS 질문 비율은 별도 지표입니다. 현재 판정 절차는 [Step-3 가이드](step3_validation.md)를 따릅니다.

### CQ 검색 결과 (Recall@10)

| 임베딩 | PASS | PARTIAL | FAIL | 결과 파일 |
|------|-----:|-----:|-----:|------|
| 원격 임베딩 (로컬 이관 전) | 6 | 1 | 6 | `logs/tsg/RAN/formal/RAN1/phase-6/cq_search_results.json` |
| 로컬 bge-m3 (지금) | 7 | 0 | 6 | `logs/common/reembedding/local-space-migration/cq-revalidation/RAN1_p6.json` |

- CQ 의 정답 TDoc 은 KG 에서 제목으로 골랐고, 의미 검색은 본문 내용으로 찾는다. 두 기준이 다른 문서를 고르는 경우가 많아 recall 이 낮게 나온다. 그래서 Phase-6 의 recall 은 공식 지표에서 뺐다. 근거는 [VDB 시맨틱 검색 평가의 구조적 한계](../../../../build/known-limitations/vdb_semantic_search_evaluation.md).
- **LLM 관련성 판정 기록** (`logs/tsg/RAN/formal/RAN1/phase-6/cq_ndcg_results.json`, 로컬 이관 전 컬렉션): 상위 10건에 LLM 이 매긴 관련성 점수(1~5)는 CQ 13개 평균 3.02 이고, 2.5 이하인 CQ 가 3개다(가장 낮은 것은 VDB-CQ-006 의 1.3). 같은 파일의 nDCG@10(평균 0.88, 13개 모두 기준 0.6 이상)은 관련성의 근거가 되지 못한다. 판정 스크립트(`scripts/common/cq/data-quality/llm_relevance_eval.py` 의 `ndcg_at_k`)가 이상적인 순위를 같은 10건의 점수를 다시 정렬해 만들기 때문에, 이 값은 10건의 순서만 잰다. 10건이 모두 1점이어도 nDCG 는 1.0 이다.
- 로컬로 옮긴 뒤에도 기준값, 정답, baseline 은 바꾸지 않았다(이관 기록 `ledger.md` 의 발견 153). 현행 재검토는 [기술적 판단 위임](../../../../../../CLAUDE.md)에 따라 원문·Spec·실측과 변경 영향을 대조하고 실행·반례·회귀 검사로 검증한다. 실패를 감추는 기준 완화와 baseline 자동 갱신은 금지한다.

### 적재되지 않은 문서 원인 조사

당시 Qdrant 에 들어가지 않은 RAN1 TDoc 7,714개의 원인을 하나씩 확인했다. 대부분은 Spec 이 파싱 대상에서 뺀 형식(pptx, xlsx, pdf)이거나 3GPP 서버에서 받을 수 없던 문서였다. 실제로 빠뜨린 21개는 추가로 적재했고, 이름에 `%20` 이 들어간 중복 디렉토리 23개는 지웠다. 이 수는 파싱 결과가 116,099개이던 때 기준이다.

지금 원본에 있는데 파싱 결과에 없는 TDoc 번호는 6,195개다. 파일 형식으로 나누면(한 TDoc 을 Word, 변환되지 않은 `.doc`, PowerPoint, PDF, Excel 순서로 먼저 해당하는 하나에만 센다) PowerPoint 4,157 · Word 1,641 · PDF 211 · Excel 163 · 빈 디렉토리 11 · 기타 10 · 변환되지 않은 `.doc` 2 다. Word 1,641개 가운데 1,629개는 아직 파싱하지 않은 RAN1#125 의 것이다.

## RAN1 데이터의 특징과 파서 처리

- **토론 문서 중심**: KG 유형이 discussion 인 TDoc 이 75.8%, 청크로는 86.8% 를 차지한다. CR 은 TDoc 의 3.6%, 청크의 2.2% 다. 그래서 검색 품질은 토론 문서의 절 구조를 얼마나 잘 나누는지에 크게 좌우된다.
- **수식 처리**: 이전 구축에서 수식이 든 TDoc은 40.7%였다. `05_enhance_equations.py`는 OMML·OLE 수식을 `equations.json`에 기록하고, 평평한 OMML 기호열에 한해 LaTeX를 채운다. 구조 수식은 원본 OMML을 보존한다. `06_update_chunks.py`는 그림·수식의 집계를 `chunks.json`에 기록한다. 청크 본문에는 `03_parse_full_scope.py`가 판독한 선형 텍스트를 해당 위치에 넣는다. 수식별 저장 형태는 [Step-1](step1_parsing.md#본문표그림수식)에서 확인한다.
- **아주 큰 문서**: 문단이 10,000개를 넘으면 python-docx 대신 XML 을 바로 읽는다 (`parse_tdoc_lib.py` 의 `_FAST_PATH_THRESHOLD`).
- **손상된 파일**: python-docx 가 열지 못하는 파일은 zipfile 과 lxml 의 `recover=True` 로 다시 읽는다.
- **docm 과 대문자 확장자**: `.docm` 과 `.DOCX` 도 TDoc 파일로 찾는다 (`find_docx_file()`).

파싱 누락을 줄이려고 고친 것의 기록은 아래와 같다.

| 항목 | 내용 |
|------|-----|
| 파일 찾기 | `find_docx_file()` 이 확장자 대소문자를 가리지 않고 `.docm` 도 찾도록 고쳤다 |
| 손상된 파일 | zipfile + lxml recover 로 다시 읽도록 고쳤다 |
| 추가 파싱 | 위 두 수정으로 972개를 더 파싱했다 (`.DOCX` 대문자 확장자, `.docm` 40개, lxml recover) |

### TDoc 발급 WG와 파싱 범위

03 파서(`03_parse_full_scope.py`의 `meeting_slots`)는 TDoc 번호 형식의 폴더에서 WG 접두사가 현재 WG(`R1`)와 다르면 해당 폴더를 파싱 대상에서 제외하고 `foreign_wg`로 기록한다. 접두사는 TDoc 번호를 발급한 WG를 나타낸다. TDoc 번호 형식이 아닌 폴더와 현재 WG 번호에 접미사가 붙은 첨부 폴더는 이 검사 대상에서 제외한다. 회귀 검사는 `scripts/common/data-integrity/check_tdoc_number_issuer.py`다.

검증 사례: RAN2#103의 `R1-1810002`는 RAN1#94의 같은 번호 문서와 바이트가 같았다. 이를 RAN2에서 처리했을 때 RAN1 문서의 식별 정보가 RAN2 파싱 산출·VDB·KG에 기록되었다.

## 알려진 한계

- **같은 번호의 TDoc**: 포인트 ID 는 `md5("{tdocNumber}_{chunkIndex}")` 이고 회의 ID 가 들어가지 않는다. 같은 TDoc 번호가 두 회의에 있으면 청크가 하나로 합쳐진다. RAN1 은 RAN1#100 과 RAN1#100-e 양쪽에 있는 R1-2000506 · R1-2000793 · R1-2000807 의 청크 20개가 합쳐졌고, 합쳐진 청크끼리 내용이 다른 경우는 0건이다.
- **Phase-10 으로 더한 회의**: RAN1#124 와 #124bis 는 처음에 Step-1 의 문서 파싱(`03_parse_full_scope.py`)만 거쳤다. 두 회의는 Phase-10 증분 처리(`scripts/tsg/RAN/formal/RAN1/phase-10/pipelines/meeting_pipeline.py`)의 Task 4 가 문서 파싱과 적재만 부르던 때 처리되었다. 지금 Task 4 는 03 다음, 적재 전에 04~07 을 부른다. 지금 파싱 결과에서는 #124(1,707개)와 #124bis(1,691개)의 모든 문서에 `equations.json` 과 04~07 이 남기는 표시(`equations.json` 의 `enhanced`, `chunks.json` 의 `enhanced_version` 2.0 · `chunk_version` 3.0)가 있고, 그림이 있는 문서(1,013 · 1,056개)의 `figures/index.json` 에는 `image_count` 가 있다. 이미지 파일은 9,194 · 10,503개다. 앞선 RAN1#123(1,369개)도 모든 문서에 같은 표시가 있고 이미지 파일이 6,302개다. 이 회의들을 지금 Task 4 로 다시 돌릴 때의 문제는 [Phase-10 README](../phase-10/README.md) 의 "알려진 한계" 에 있다.
- **비어 있는 메타데이터**: Qdrant 에 들어간 TDoc 119,866개 가운데 회사(`source`)가 빈 것이 873개(0.7%), release 가 빈 것이 34,817개(29.0%)다. 회사가 빈 873개 가운데 763개는 지금 Phase-1 JSON-LD(`tdocs.jsonld` 의 `submittedBy`)에는 값이 있다. release 가 빈 34,817개는 JSON-LD 에도 `targetRelease` 가 없다. 메타데이터 단계(`metadata/01_enrich_metadata.py`)는 JSON-LD 가 아니라 RAN1 Neo4j 에서 값을 읽는다. 지금 RAN1 Neo4j 에서는 회사가 빈 TDoc 가운데 361개에 `SUBMITTED_BY` 회사가 있고, release 와 안건이 빈 TDoc 에는 `TARGET_RELEASE` · `BELONGS_TO` 관계가 없다. 그 단계와 `qdrant/03_update_metadata.py` 를 다시 돌리면 벡터는 그대로 두고 회사 값 361개를 payload 에 채울 수 있다. JSON-LD 에 회사가 있는 763개 가운데 나머지 402개는 그 값이 가리키는 회사(서로 다른 값 177개)가 모두 Neo4j 에 Company 노드로 없어 다시 돌려도 채워지지 않는다. 이 집계 당시 Phase-1의 Company 생성 기준은 기고 10건 이상이었다. 현행 기준은 `--min-company-tdocs`로 선택하며 기본값은 10이다([Phase-1 README](../phase-1/README.md)).

## 실행

RAN1 Phase-6 스크립트는 `--wg` 인자를 받고 기본값은 RAN1 이다. 전체 실행 순서는 `scripts/tsg/RAN/formal/RAN1/phase-6/run_pipeline.sh` 에 있다. 이 스크립트는 파싱이 끝나기를 기다린 뒤 그림 · 수식 보강부터 검증까지 차례로 돌린다.

### 회의 하나를 추가하거나 갱신한다

아래 예제는 RAN1#121의 파싱·보강·벡터 적재를 선택한다. `03_parse_full_scope.py`의 `--meetings`는 원본 폴더 이름(`TSGR1_121`)을, `04`~`07`의 `--meeting`과 적재기의 `--meetings`는 파싱 결과 폴더 이름(`RAN1#121`)을 받는다.

```bash
# Step-1: 선택한 회의 파싱
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/03_parse_full_scope.py --meetings TSGR1_121 --workers 1 --resume

# Step-1: 같은 회의의 그림·수식 보강과 청크 갱신
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/04_enhance_figures.py --meeting "RAN1#121" --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/05_enhance_equations.py --meeting "RAN1#121" --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/06_update_chunks.py --meeting "RAN1#121" --resume
python3 scripts/tsg/RAN/formal/RAN1/phase-6/tdoc-parser/07_rechunk_all.py --meeting "RAN1#121"
```

메타데이터 단계에는 회의 필터가 없다. 아래 명령은 로컬 RAN1 파싱 결과 전체에 Neo4j 메타데이터를 반영한다. 다음 적재 명령은 그중 선택한 회의만 처리한다.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/metadata/01_enrich_metadata.py --wg RAN1
python3 scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py --wg RAN1 --collection ran1_tdoc_chunks --meetings "RAN1#121"
```

회의를 선택한 적재는 입력과 같은 ID의 포인트를 갱신하고 새 포인트를 추가하며, 입력 목록 밖의 포인트는 삭제하지 않는다. TDoc 포인트 ID에는 회의 ID가 포함되지 않으므로 같은 TDoc 번호·청크 순번이 다른 회의에도 있으면 기존 포인트를 덮어쓸 수 있다. 위의 "알려진 한계"에서 해당 조건을 확인한다. 재파싱으로 청크 수가 줄었을 때 이전 청크의 포인트는 자동으로 정리하지 않는다. 청크 경계가 바뀌는 작업은 [재임베딩 정책](../../../../build/standards/reembedding_policy.md#311-정본-파싱-트리에서-청크를-분할한다)에 따라 기존 ID와 새 ID를 대조하고 정리 범위를 정한다.

적재기의 `--resume`은 ID가 이미 존재하는 청크를 건너뛴다. 본문이나 payload가 바뀐 기존 청크를 갱신할 때는 위 예제처럼 적재기의 `--resume`을 생략한다. 파싱·보강 단계의 `--resume`도 기존 산출물을 재사용하므로, 원문이나 파싱 규칙을 바꾼 경우에는 해당 단계의 재처리 범위를 먼저 확인한다.

### 전체 컬렉션을 교체한다

`--recreate`는 로컬 RAN1 파싱 결과 전체를 새 기대 목록으로 사용한다. 전체 교체를 실행하기 전, 유지할 회의의 파싱 산출물이 모두 있는지 확인하고 컬렉션 복구 사본을 준비한다. 적재기는 `--meetings`와 `--recreate`를 함께 지정하면 기존 포인트를 변경하기 전에 거절한다.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/qdrant/02_load_qdrant.py --wg RAN1 --collection ran1_tdoc_chunks --recreate
```

전체 교체도 시작 즉시 기존 포인트를 지우지는 않는다. 벡터 설정이 같으면 새 포인트를 업서트하고, 적재가 완료된 뒤 새 ID 목록 밖의 기존 포인트를 정리한다. 설정이 다르면 임시 컬렉션에 적재를 마친 뒤 교체한다. 같은 설정에서 후속 배치가 실패하면 이미 완료한 업서트는 남고 기존 포인트 정리는 수행하지 않으므로, 입력과 컬렉션을 대조해 재실행 범위를 정한다.

### 입력과 검색 결과를 검증한다

다음 검증기는 회의 하나로 범위를 제한하지 않는다. 데이터 무결성 검사는 로컬 RAN1 파싱 결과를 검사하고, 검색 검사는 지정한 컬렉션과 RAN1 CQ 데이터셋(`logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.json`)을 사용한다. 소량 구축에서는 그 범위에 맞는 검색 평가 문항을 먼저 준비한다.

```bash
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/01_validate_data_integrity.py --wg RAN1
python3 scripts/tsg/RAN/formal/RAN1/phase-6/validation/04_validate_search.py --wg RAN1 --collection ran1_tdoc_chunks
```

메타데이터 단계와 KG 정합성 검증은 `--wg`로 선택한 WG의 Neo4j 주소를 `axis` 레지스트리에서 가져온다. RAN1의 기본 주소는 `bolt://localhost:7687`이다. 접속 구성을 바꿀 때는 WG 레지스트리와 실제 DB 구성을 함께 확인한다.

## 문서와 스크립트의 위치

```
docs/tsg/RAN/formal/RAN1/phase-6/
├── README.md                           # 이 문서
├── design-spec/
│   └── tdoc_vectordb_specs(Tdoc).md   # Spec
├── step1_parsing.md                    # Step-1 상세
├── step2_loading.md                    # Step-2 상세
└── step3_validation.md                 # Step-3 상세

scripts/tsg/RAN/formal/RAN1/phase-6/
├── run_pipeline.sh                     # 파싱 뒤 처리부터 검증까지 차례로 실행
├── tdoc-parser/
│   ├── parse_tdoc_lib.py               # 파서 클래스와 공통 함수
│   ├── 03_parse_full_scope.py          # TDoc 파싱
│   ├── 04_enhance_figures.py           # 그림 추출
│   ├── 05_enhance_equations.py         # 수식 추출
│   ├── 06_update_chunks.py             # 그림·수식 개수를 chunks.json 에 기록
│   └── 07_rechunk_all.py               # 다시 청킹
├── metadata/
│   └── 01_enrich_metadata.py           # KG 메타데이터 붙이기
├── qdrant/
│   ├── 02_load_qdrant.py               # 임베딩과 Qdrant 적재
│   └── 03_update_metadata.py           # 적재된 포인트의 메타데이터 고치기
└── validation/
    ├── 01_validate_data_integrity.py   # Level 1
    ├── 02_validate_metadata_filters.py # Level 3
    ├── 03_validate_kg_consistency.py   # Level 4
    └── 04_validate_search.py           # Level 2 (CQ 검색)

vectordb/parsed/tdocs/RAN1/{회의}/{TDoc 번호}/
├── chunks.json                         # 청크
├── equations.json                      # 수식
├── figures/                            # 그림
└── tables/                             # 표
```

## 온톨로지 확장과의 관계

TDoc 청크에는 온톨로지 확장 클래스(RRCParameter, CapabilityItem, Procedure, Feature, PerformanceRequirement, ConformanceTest)를 붙이지 않는다. 이 클래스들은 TS 본문을 분류하려고 만든 것이고, TDoc 본문(토론 문서, LS, 회의 보고서)은 분류 대상이 아니다. 그래서 TDoc 청크의 payload 는 바꾸지 않았다.

답변 시스템 전체에서는 아래 자료와 함께 쓰인다.

- **온톨로지 스키마**: `ontology/schema/tdoc-ontology.ttl` (위 6개 클래스 포함)
- **Feature 카탈로그**: `ontology/config/feature_catalog.yaml`에 공통 Feature 22개의 개념을 정의한다. 개발 PC의 기존 카탈로그는 원문 근거 검토를 거쳐 `validation_status: source_grounded`로 기록했다. 각 PC의 확정 관계와 인수 상태는 자신의 원문·판본으로 만든 로컬 `ontology/config/feature_grounding_assertions.json`과 적재 검증 기록으로 확인한다. 배포하는 [검토 입력 양식](../../../../../../ontology/config/feature_grounding_assertions.example.json)은 빈 상태에서 시작한다.
- **도메인 동의어 사전**: 공통 사전 `ontology/config/domain_synonyms_base.json` 과 RAN1 사전 `ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json`. 두 사전 모두 capability 별칭 36개를 두고 핵심 용어 12개를 모두 등록했다(`scripts/tsg/RAN/domain-vocab/audit_capability_mapping_coverage.py --json` 으로 확인)
- **Flywheel 절차**: `docs/capability/answer/flywheel/process/flywheel-process.md`
- **점검 도구**: `scripts/tsg/RAN/formal/common/classification/audit_classtype_coverage.py`, `scripts/common/data-integrity/audit_docs_consistency.py`, `scripts/common/data-integrity/audit_domain_vocab_4_layer.py`

## 관련 문서

- [Step-1: 파싱](step1_parsing.md)
- [Step-2: Qdrant 적재](step2_loading.md)
- [Step-3: 검증](step3_validation.md)
- [Tdoc VectorDB Spec](design-spec/tdoc_vectordb_specs%28Tdoc%29.md)
- [구축 표준과 검수 가이드](../../../../build/README.md)

### 다른 Phase

- [Phase-0: Data Collection & Preparation](../phase-0/README.md)
- [Phase-1: Knowledge Graph Construction](../phase-1/README.md)
- [Phase-2: Resolution Ontology](../phase-2/README.md)
- [Phase-3: TS Structure Ontology](../phase-3/README.md)
- [Phase-4: CR Ontology Extension](../phase-4/README.md)
- [Phase-5: TR Ontology Construction](../phase-5/README.md)
- [Phase-7: TS Section VectorDB Construction](../phase-7/README.md)
- [Phase-8: CR VectorDB Construction](../phase-8/README.md)
- [Phase-9: TR Section VectorDB Construction](../phase-9/README.md)
- [Phase-10: New Meeting Update Pipeline](../phase-10/README.md)
- [Phase-11: TS / TR / CR Update Pipeline](../phase-11/README.md)
