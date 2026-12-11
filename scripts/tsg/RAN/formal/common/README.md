# RAN 정형 파이프라인 공용 도구

WG별 파이프라인이 함께 쓰는 모듈, 운영 도구, 회귀 시험을 역할별로 찾는 안내입니다.
아래 목록은 이 폴더 직속 파일을 다루며, 분류 도구와 phase별 도구는 각 절에서 연결합니다.
입력·옵션·처리 범위는 각 소스의 docstring과 CLI 인자 정의에서 확인합니다.
설계와 작업 절차는 연결된 문서를 따릅니다.

## WG별 진입점과 공통 구현

실행은 기존 `formal/{WG}/phase-{N}/` 경로에서 시작합니다. 여러 WG에서 같은
알고리즘을 쓰는 부분은 아래 모듈을 호출하고, WG별 경로·설정·입력 판정은 진입점에서
명시적으로 전달합니다. 새 WG를 추가하거나 공통 처리를 바꿀 때는 해당 정책과 정상·실패
회귀 검사를 함께 확인하세요.

| 공통 구현 | 공유하는 처리 | WG별로 유지하는 설정·판정 |
|---|---|---|
| [cr_download.py](phase-0/cr_download.py) | CR 다운로드 실행·완료 확인·임시 입력 정리 | 빈 목록 처리, 원본 목록과 다운로드 도구 설정 |
| [date_columns.py](phase-1/date_columns.py) | 회의 목록의 날짜 열 보정 | 입력 파일과 WG 실행 경로 |
| [submitter_role_rules.py](phase-1/submitter_role_rules.py) | 제출자·회사명에서 역할 표기 분리 | WG가 사용하는 공개 함수와 추출 호출부 |
| [equation_conversion.py](phase-2/equation_conversion.py) | Word 수식 변환 | 공통 변환기를 사용하는 WG의 추출 경로 |
| [ts_part_parser.py](phase-3/ts_part_parser.py) | TS 본문 파트의 순차 판독 | 제목·캡션 판독과 절 경계 정책 |
| [cr_section_index.py](phase-4/cr_section_index.py) | 판본별 절 색인과 CR의 대상 절 조회 | CR 입력 형식과 WG별 적재 흐름 |
| [minutes_recognizer_common.py](phase-10/minutes_recognizer_common.py) | 회의록 파일의 이름·본문 판독 | WG별 초안 상태 해석 |
| [phase11_ftp.py](phase-11/phase11_ftp.py) | 판본 조회·ZIP 수신·파일 복사·SHA 계산 | RAN2의 ZIP 이름 일치 규칙과 다른 WG의 문서 번호 일치 규칙 |
| [phase11_collection.py](phase-11/phase11_collection.py) | TS·TR 수집과 변경 판정 후 상태 기록 | 스캐너, 고정 ZIP, TR 영향 자료 검사 |
| [phase11_cr_collection.py](phase-11/phase11_cr_collection.py) | 회의별 CR 수집과 파일 검증 기록 | WG별 회의 식별자 해석·설정·상태 파일 |
| [phase11_cr_kg.py](phase-11/phase11_cr_kg.py) | CR 파싱·생성 뒤 구조·SHACL 검사와 KG 적재를 순서대로 실행 | WG별 파서·생성기·적재기와 실행 환경 |
| [phase11_cr_vdb.py](phase-11/phase11_cr_vdb.py), [phase11_ts_entity.py](phase-11/phase11_ts_entity.py) | 증분 CR 벡터 적재·TS 엔티티 적재 실행 | WG별 하위 스크립트·환경변수·대상 범위 |
| [phase11_state.py](phase-11/phase11_state.py) | TS·CR·TR 상태 전이와 저장 충돌 검사 | WG별 기본 상태 파일과 저장 함수 연결 |

정형 자료와 이메일의 Qdrant 재시도는
[`qdrant_retry.py`](../../../../common/common/qdrant_retry.py)를 공유합니다.
WG별 `_with_retry` 함수는 기존 호출 경로를 유지하며 대기 한도와 시간 함수를 전달합니다.
이메일 전용 엔진은 정형 자료와 구분해 `email/common/phase-{N}/`에 둡니다.

Phase-10의 ZIP 재개는 [`archive_resume.py`](../../../../common/common/archive_resume.py)를
공유합니다. 기존 파일과 추출할 파일을 먼저 대조하고, 내용이 충돌하면 기존 결과를 보존한
채 실패를 보고합니다. 누락 파일을 추가하던 중 중단된 경우에는 다음 실행에서 다시 대조합니다.
WG별 진입점은 압축 해제·추출 잔재 정리·경로 제외 규칙을 전달합니다.

## 운영 도구

| 파일 | 역할 |
|---|---|
| [replay_formal_cqs_readonly.py](replay_formal_cqs_readonly.py) | 다섯 WG의 Phase-1~5 CQ를 실제 Neo4j의 읽기 전용 트랜잭션에서 실행하고 매번 rollback합니다. `--out`에 실행 오류·guard 오류·선언된 최소 결과 수 검사를 기록합니다. |
| [build_decision_dispositions.py](build_decision_dispositions.py) | 회의록의 결정과 원문에서 대상별 처분 산출물을 구성합니다. |
| [reconcile_decision_dispositions.py](reconcile_decision_dispositions.py) | 원문에 기록된 처리 결과의 KG 정합화 계획·적용과 저널을 다룹니다. |
| [prune_stale_backfill.py](prune_stale_backfill.py) | 근거를 잃은 backfill Tdoc를 정규 번호 노드와 정합화합니다. |
| [reconcile_tdoc_source_classification.py](reconcile_tdoc_source_classification.py) | 원문 근거에 따른 CR 문서 분류의 정합화 제안을 구성합니다. |
| [reconcile_tdoc_source_metadata.py](reconcile_tdoc_source_metadata.py) | 확인된 문서 신원을 파싱·KG·벡터 산출물의 메타데이터에 반영합니다. |
| [reconcile_tdoc_source_supplements.py](reconcile_tdoc_source_supplements.py) | 원문 보충 목록에 따른 Phase-1 정합화와 실행 기록을 다룹니다. |
| [reconcile_tdoc_revisions.py](reconcile_tdoc_revisions.py) | 검토한 XLSX 개정 근거로 직접 선후 관계와 원문 주장을 정합화하고, 계획·전후 사본·정확 readback을 다룹니다. |
| [tdoc_supplement_vectors.py](tdoc_supplement_vectors.py) | 보충 문서의 검색 산출물 구성과 정합화를 다룹니다. |
| [review_tr_impact_sources.py](review_tr_impact_sources.py) | TR 매핑의 주장별 원문 근거 평가 자료를 구성합니다. |
| [reconcile_tr_impact_evidence.py](reconcile_tr_impact_evidence.py) | 원문 근거 평가에 따른 TR 주장과 연구 결과의 정합화를 다룹니다. |
| [reconcile_tr_source_identity.py](reconcile_tr_source_identity.py) | TR 제목과 벡터 원본 자료의 식별정보의 정합화를 다룹니다. |
| [reconcile_pptx_search_text.py](reconcile_pptx_search_text.py) | 원문 슬라이드와 대조한 검색 본문을 선별 보정하고, 전후 사본·로컬 임베딩·자신이 적용한 변경의 복구를 다룹니다. |
| [prepare_ts_source_context_split.py](prepare_ts_source_context_split.py) | 원문 표의 셀·헤더·조건·주석과 좌표를 기록한 TS 분할 후보를 구성·검증합니다. |
| [publish_ts_source_context_plan.py](publish_ts_source_context_plan.py) | 검증한 분할 후보에 판본·원문 SHA·전체 부모 본문을 기록하고 대조해 정식 재생성용 설정으로 발행합니다. |
| [ts_hierarchy_repair.py](ts_hierarchy_repair.py) | 검토한 원문 제목과 전체 전후 사본을 대조해 누락된 TS 부모와 하위 절 구조를 선별 정합화합니다. |
| [backfill_section_spec_number.py](backfill_section_spec_number.py) | 기존 그래프의 빈 `Section.specNumber`를 소속 Spec의 값으로 채웁니다. 기본값은 읽기 전용 계획이고, `--apply`는 저널을 먼저 남긴 뒤 Spec별 트랜잭션으로 쓰고 다시 감사합니다. 정의는 `scripts/common/common/section_spec_number.py`에 있습니다. |
| [cr_cq_gold.py](cr_cq_gold.py) | CR 검색 CQ의 기준 정답·판정 정의와 WG별 정답 자료를 구성합니다. |
| [cr_hybrid_search.py](cr_hybrid_search.py) | CR 어휘 검색 캐시와 단일 컬렉션 캐시 구성 CLI를 제공합니다. |

대상별 처분의 설계는 [처분 계약](../../../../../docs/tsg/build/standards/decision_disposition_contract.md),
CQ의 작업 순서는 [CQ 검증 절차](../../../../../docs/tsg/build/standards/cq_validation_workflow.md)에서 찾습니다.

## 분류 도구

[classification/](classification/)은 RAN 정형 데이터의 WG별 분류 규칙을 둡니다. Qdrant 검색 메타데이터와 Neo4j 절 라벨을 각 도구의 원문·대상 spec 계약에 따라 설정합니다.

| 파일 | 역할과 사용 범위 |
|---|---|
| [audit_classtype_coverage.py](classification/audit_classtype_coverage.py) | Qdrant classType 분포와 Neo4j 엔티티 라벨 수를 읽습니다. `--strict`는 고정 기준선의 감소를 검사하며, 누락·접속 실패를 모두 실패로 처리하지는 않습니다. |
| [classify_sections.py](classification/classify_sections.py) | specNumber 목록으로 RAN4 성능 요구사항과 RAN5 적합성 시험 classType을 설정합니다. `--apply`가 없으면 읽기만 합니다. |
| [classify_procedures.py](classification/classify_procedures.py) | RAN1~3의 지정 spec에서 검토된 개별 절차의 전체 원문 chunk·제목·판본이 일치하는 검색 메타데이터를 찾습니다. 기본값과 `--dry-run`은 조회이며, `--apply`는 전체 preimage와 저널을 보존하고 source-unit 재검사·정확한 readback·우리 변경의 guarded 복구를 수행합니다. |
| [add_neo4j_section_labels.py](classification/add_neo4j_section_labels.py) | Neo4j 절 라벨을 설정합니다. RAN5의 release-aware 이행 코드도 이 파일의 `PLAN`을 사용합니다. |

Procedure 회귀 시험은 `scripts/tsg/RAN/formal/common/classification/test_classify_procedures.py`에서 실행하며, 원문 판정 정본과 평가 조건을 그대로 사용합니다.

독립 라벨 CLI의 옵션 충돌·자격증명 지연 조회·오류 시 연결 정리는 `classification/test_section_label_cli.py`에서 합성 대역으로 검사합니다.

## 공용 모듈

### 문서·그림·수식 판독

| 파일 | 역할 |
|---|---|
| [docx_text.py](docx_text.py) | Word 문단·표·수식의 텍스트와 문서 부품을 읽습니다. |
| [docx_search_styles.py](docx_search_styles.py) | Word 스타일 상속과 직접 지정된 첨자 역할을 검색 표현으로 읽습니다. |
| [docx_search_fragments.py](docx_search_fragments.py) | 복구된 Word 원문 구간과 검색 표현의 실제 문자·수식·첨자 역할을 대조합니다. |
| [native_word_conversion.py](native_word_conversion.py) | 원본 Word의 변환·추적 변경 복구 결과를 OOXML 구조·실제 텍스트·변환 기록으로 검증합니다. |
| [pptx_search_text.py](pptx_search_text.py) | 원본 슬라이드의 편집 가능한 텍스트·수식과 명시적 글자·첨자 역할을 검색 블록으로 읽습니다. |
| [doc_fields.py](doc_fields.py) | Word 필드와 LibreOffice 변환에 따른 텍스트 차이를 처리합니다. |
| [docx_pick.py](docx_pick.py) | 같은 폴더의 표지·수정 표시판·본문 후보를 구별합니다. |
| [caption.py](caption.py) | 회의록과 Tdoc의 표·그림 캡션을 읽습니다. |
| [docx_figures.py](docx_figures.py) | Tdoc 그림 개체와 그림·표 캡션의 짝을 읽습니다. |
| [symbol_fonts.py](symbol_fonts.py) | 기호 글꼴의 문자를 유니코드로 읽습니다. |
| [ole_cfb.py](ole_cfb.py) | OLE 복합 파일에서 이름이 있는 스트림을 읽습니다. |
| [mtef.py](mtef.py) | MathType 수식 스트림을 레코드 트리로 읽습니다. |
| [mtef_linear.py](mtef_linear.py) | MTEF 수식 트리를 선형 수식 텍스트로 바꿉니다. |
| [ole_equation.py](ole_equation.py) | OLE 수식 개체를 청크 본문용 수식 텍스트로 읽습니다. |
| [metafile_text.py](metafile_text.py) | WMF·EMF 미리보기의 글자를 읽어 수식 판독과 대조합니다. |
| [preview_math.py](preview_math.py) | OLE 미리보기 그림의 수식을 선형 텍스트로 읽습니다. |
| [glyph_width.py](glyph_width.py) | 미리보기 판독용 글자 폭 표와 글꼴 입력 대조 진입점을 제공합니다. |

<a id="tdoc-body-figures"></a>

#### TDoc 본문과 그림의 공통 계약

Phase-6 파서의 참고문헌 본문 보존과 03·04 그림 색인의 공통 규칙이다. WG별 진단·측정·재파싱 기록은 각 WG Step-1에 둔다.

> 주의: 참고문헌 영역(Spec §1.3 제외)은 기고 자신의 참고문헌 목록만 뜻한다. Spec 2절(References)을 고치는 제안이 그 절을 본문에 옮겨 적으면 같은 제목 줄 규칙에 걸려 제안 본문이 빠진다. 그래서 `_keep_inserted_references` 가 두 경우에 영역 표시를 푼다. ① 변경 삽입(`w:ins` · `w:moveTo`)만으로 된 줄이 있으면 그 줄과 영역 제목 줄을 싣고, 나머지 줄은 `references_unchanged` 로 빼되 앞 절을 닫지 않는다(RAN3 R3-182672 는 2절 전체를, R3-182974 는 `[xx] 3GPP TS 24.501` 한 줄을 삽입했다). ② Spec 2절 머리 문장(`constitute provisions of the present document`)이 든 영역은 변경 표시가 없어도 통째로 싣는다(RAN3 R3-174308). CR 의 양식 뒤 본문은 원래 참고문헌을 싣고 있어 바뀌지 않는다. 빠른 경로(`_fast_layout`)는 ElementTree 요소를 넘기므로 삽입 판정은 조상을 거슬러 오르지 않고 문단에서 아래로 내려간다.

> 주의: 묶음(`wpg` · `v:group`) · 캔버스, 그림 여러 장을 담은 VML 개체는 그림 단위 하나가 그림 부품을 여럿 그린다(예: R3-161354 는 묶음 하나에 부품 97개). 색인 항목의 `filePath` 는 첫 부품 자리이고, 둘째부터의 부품 자리는 문서 순서대로 `moreFilePaths` 에 둔다. 부품이 하나뿐인 항목에는 이 키가 없다. 03 과 04 는 같은 함수(`docx_figures.index_entry`)로 색인 항목을 만든다 — 두 자리가 키를 따로 적으면 04 가 모든 문서를 낡은 색인으로 거절한다.

> 주의: 그림 부품만 그림 파일로 두면 차트 · SmartArt · 잉크 · 미리보기 없는 OLE 개체(Visio · Mscgen)와 도형으로만 그린 묶음 · 캔버스는 `filePath` 가 비어 그림의 내용이 Phase-6 산출물 어디에도 남지 않는다(예: RAN1 R1-2003968 의 차트, RAN4 R4-2112336 의 도형 묶음). 그래서 그림 부품이 없는 단위는 짝 `mc:Fallback` 의 대체 그림을, 그다음 내용 부품(차트 XML · SmartArt 자료 부품 · 잉크 XML · OLE 개체 부품)을 그림 파일로 두고, 부품이 하나도 없는 묶음 · 캔버스 · VML 묶음은 단위 XML 자체를 `media/drawings/drawing{n}.xml` 에 둔다. 그림 부품이 있던 단위는 `filePath` 가 그대로이고 내용 부품만 `moreFilePaths` 뒤에 붙는다. 외부 연결 그림과 관계 대상이 없는 그림(`NULL`)은 원본에 담을 내용이 없어 `filePath` 가 빈 채로 남는다. 차트 XML 은 그린 값(`c:numCache` · `c:strCache`)을 담지만 원본 통합 문서(차트 부품의 관계)는 옮기지 않는다. 규칙은 `docx_figures.figures` 한 곳이다.

<a id="tdoc-figure-captions"></a>

- **그림 캡션 짝 규칙**

    `figures/index.json` 의 `figureNumber` · `caption` 은 그림 단위와 그림 캡션 문단의 짝으로 정한다. 규칙의 정본은 `scripts/tsg/RAN/formal/common/docx_figures.py` 모듈 docstring 「캡션 짝」 절이고, 다섯 WG 가 이 모듈 한 벌을 쓴다. 이 소절은 요약과 합성 배치의 기대 결과만 둔다.

    1. 캡션 하나는 바로 인접한 그림 단위 여럿을 가질 수 있다(복합 그림). 그림 단위 하나는 캡션 하나에만 붙는다.
    2. 캡션 양쪽에 후보가 있으면 앞(선행) 단위를 고른다. 예외: 캡션과 그림이 번갈아 이어지는 줄이 캡션으로 시작해 그림으로 끝나고 캡션을 둘 이상 담으면(캡션이 그림 위) 그 줄의 캡션은 뒤를 먼저 본다.
    3. 짝을 못 정한 상태는 두지 않는다. 어느 캡션과도 짝짓지 못한 단위는 캡션 없는 항목(`figureNumber` · `caption` 이 빈 글)이 된다.
    4. 짝은 문서 순서만 본다. 그림 부품 파일 이름 · 미디어 번호(`imageN`)는 쓰지 않는다.
    5. 캡션 문단 안에서 캡션 글 뒤에 놓인 그림 단위는 1~4 로는 그 캡션의 것이 되지만, 세 조건이 모두 맞으면 바로 다음 캡션의 것으로 옮긴다: 다음 캡션이 그때까지 아무 단위도 갖지 못함 · 앞 캡션이 캡션 글 뒤 단위 말고도 단위를 가짐 · 두 캡션 사이에 글 있는 문단이 없음(그림을 캡션 문단 끝에 붙여 둔 '그림 아래 캡션' 문서). 하나라도 어긋나면 옮기지 않는다.

    합성 배치의 기대 결과(회귀 테스트 `scripts/tsg/RAN/formal/common/test_docx_figures_caption_pairing.py` 가 검사하고 exit 0 이어야 한다):

    | 배치 | 문서 순서 | 기대 짝 | 캡션 없는 항목 |
    | --- | --- | --- | --- |
    | 무로고 | 그림 A · Figure 1 | Figure 1 → A | 없음 |
    | 분리 로고 | 로고 · 본문 · 그림 A · Figure 1 | Figure 1 → A | 로고 |
    | 인접 | 그림 A · 그림 B · Figure 1 | Figure 1 → A, B (복합 그림) | 없음 |
    | 그림 → 본문 → 캡션 → 그림 | 그림 A · 본문 · Figure 1 · 그림 B | Figure 1 → A | B |
    | 그림 → 캡션 → 그림 | 그림 A · Figure 1 · 그림 B | Figure 1 → A | B |
    | 미디어 이름 교환 | 로고 · 본문 · 그림 A · Figure 1 · 그림 B · Figure 2, 두 그림 부품의 파일 이름을 맞바꾼 사본 | Figure 1 → A, Figure 2 → B (사본도 같음) | 로고 |
    | 캡션이 그림 위인 줄 (규칙 2 의 예외) | Figure 1 · 그림 A · Figure 2 · 그림 B | Figure 1 → A, Figure 2 → B | 없음 |
    | 캡션 글 뒤 그림 → 빈 다음 캡션 (규칙 5) | 그림 A · [Figure 1 글 · 그림 B] · Figure 2 | Figure 1 → A, Figure 2 → B | 없음 |
    | 캡션 글 뒤 그림, 다음 캡션이 그림을 가짐 (규칙 5 가 옮기지 않음) | [Figure 1 글 · 그림 A] · Figure 2 · 그림 B | Figure 1 → A, Figure 2 → B | 없음 |
    | 캡션 글 뒤 그림, 다음 캡션 없음 (규칙 5 가 옮길 곳 없음) | 그림 A · [Figure 1 글 · 그림 B] | Figure 1 → A, B | 없음 |
    | 캡션 글 뒤 그림이 캡션의 하나뿐인 그림 (규칙 5 가 옮기지 않음) | [Figure 1 글 · 그림 A] · Figure 2 | Figure 1 → A (Figure 2 는 그림 없음) | 없음 |
    | 캡션 글 뒤 그림, 다음 캡션 앞에 본문 (규칙 5 가 옮기지 않음) | 그림 A · [Figure 1 글 · 그림 B] · 본문 · Figure 2 | Figure 1 → A, B | 없음 |

    `[…]` 는 한 문단이다(캡션 글 다음 같은 문단에 그림이 붙음).


### 회의록 결정과 대상별 처분

| 파일 | 역할 |
|---|---|
| [agenda_number.py](agenda_number.py) | 목차·제목·문단의 의제 번호를 읽습니다. |
| [agenda_retention.py](agenda_retention.py) | Phase-1 정본의 의제를 Phase-2 정리에서 보존하고, 정리 중 정본 세대가 바뀌면 트랜잭션을 중단합니다. |
| [agenda_source_supplements.py](agenda_source_supplements.py) | Tdoc 목록에 없는 회의록 의제를 원문 목차·제목과 대조해 Phase-1 참조에 보충합니다. |
| [report_decision_identity.py](report_decision_identity.py) | 의제 배치 정정 중 같은 결정 사건의 기존 Resolution·처분 ID를 보존합니다. |
| [role_agenda_evidence.py](role_agenda_evidence.py) | 회의록의 원문 위치 근거와 보고 의제 배치를 EvidenceAssertion·EvidenceFragment로 직렬화합니다. |
| [decision_marks.py](decision_marks.py) | 회의록의 결정 표지와 본문 경계를 읽습니다. |
| [decision_boxes.py](decision_boxes.py) | 표 상자 안의 결정 표지를 읽습니다. |
| [decision_disposition.py](decision_disposition.py) | 대상별 회의 처분과 원본 자료 근거를 구성·검증합니다. |
| [document_decision_source.py](document_decision_source.py) | 문서별 entry에 적힌 명시적 처분 사건을 읽습니다. |
| [document_decision_storage.py](document_decision_storage.py) | 문서 처분 사건의 식별자·원문 근거를 검증하고 직렬화·적재합니다. |
| [tsg_cr_decision.py](tsg_cr_decision.py) | TSG RAN의 TDoc 목록에서 CR별 판정을 읽습니다. |

### Tdoc 신원과 원문 보충

| 파일 | 역할 |
|---|---|
| [contact_scope.py](contact_scope.py) | Phase-1에서 내보내는 Tdoc와 Contact 참조의 범위를 맞춥니다. |
| [phase1_count_contract.py](phase1_count_contract.py) | 선택한 회의 원본 자료에서 Phase-1 기대 건수·식별정보를 계산하고 입력 해시와 함께 저장합니다. |
| [tdoc_copy_owner.py](tdoc_copy_owner.py) | 같은 바이트를 가진 문서들의 TDoc 번호·소유 관계를 구별합니다. |
| [tdoc_reference_fields.py](tdoc_reference_fields.py) | liaison 필드에 명시된 선행 문서 신원을 읽습니다. |
| [tdoc_document_supplements.py](tdoc_document_supplements.py) | 원문 문서 신원 보충 자료를 검증합니다. |
| [tdoc_source_supplements.py](tdoc_source_supplements.py) | XLSX에 없는 원문 식별 문서의 보충 목록을 읽고 검증합니다. |
| [tdoc_source_identity_corrections.py](tdoc_source_identity_corrections.py) | 별도로 확인한 CR 신원 보정 자료를 읽고 적용합니다. |
| [tdoc_source_metadata.py](tdoc_source_metadata.py) | 판정된 CR 원본 자료의 식별정보를 문서 메타데이터로 투영합니다. |
| [tdoc_body_source_metadata.py](tdoc_body_source_metadata.py) | 등록 정보와 실제 본문 표지 정보를 구별하고, 원문 바이트·신원 근거를 확인해 각 검색 view에 투영합니다. |
| [tdoc_revision_evidence.py](tdoc_revision_evidence.py) | XLSX의 등록된 개정 주장과 검토된 직접 선후 관계를 구별해 원문 근거·RDF·적재 전 검증에 연결합니다. |
| [tdoc_native_cr_sources.py](tdoc_native_cr_sources.py) | 원래 CR-pack 모집단에 포함되지 않은 CR 원문을 XML·표지·원본 ZIP·정확한 회의록 행과 대조해 본문 입력으로 검증합니다. |
| [tdoc_source_classification.py](tdoc_source_classification.py) | 지정 CR 문서의 원문 근거 분류를 검증·적용합니다. |
| [tdoc_classification_views.py](tdoc_classification_views.py) | 검증한 지정 CR 원문과 본문 복구가 명시된 신원 보정 원문을 Phase-4·8에 연결합니다. |
| [reconcile_tdoc_classified_views.py](reconcile_tdoc_classified_views.py) | 원문·계약 SHA와 기존 본문·벡터를 검증하고 누락 CR 본문만 정본 및 로컬 임베딩 검색에 추가합니다. |
| [reconcile_tdoc_source_extensions.py](reconcile_tdoc_source_extensions.py) | 실제 CR 원문의 변경 이유·변경 요약·미승인 시 결과를 다시 파싱하고 Phase-4 JSON-LD와 KG에 같은 값을 반영합니다. |

분류·메타데이터·본문 정합화 CLI의 `--targets-file`은 저장소에 보존한 Tdoc 번호 JSON 배열로 증분 범위를 지정합니다. 전체 입력 목록의 SHA와 선택 문서의 원문 SHA를 함께 검증하며, 기본 실행은 선택 회의의 전체 원문 목록을 사용합니다. 문서 분류, CR 신원, 보고서의 처분은 각 근거에 따라 별도로 반영합니다.

`tdoc_native_cr_sources.json`은 원문 본문 복구를 위한 별도 입력 목록입니다. 각 행은 실제 표지·본문의 문서 신원,
배정된 CR 서식, 공식 ZIP 멤버, 정확한 Annex 행의 SHA·위치·인용문을 보존합니다.
`reconcile_tdoc_source_metadata.py`가 누락된 Phase-4 기록을 만들고,
`reconcile_tdoc_source_extensions.py`가 변경 이유·요약·미승인 결과를 JSON-LD와 KG에 반영합니다.
`reconcile_tdoc_classified_views.py`의 기본 실행으로 실제 청크·로컬 인코더·추가 point 계획을 먼저 보존한 뒤,
같은 검증 기록에 `--apply`를 주면 기존 본문·ID·벡터를 유지하면서 누락된 본문을 추가합니다.
이 과정의 근거 상태는 문서별 승인 판정과 별개이며, 미명시·모호한 개정 문자는 원문과 상태를 함께 유지합니다.

### CR 입력·서식·변경 본문

| 파일 | 역할 |
|---|---|
| [cr_inputs.py](cr_inputs.py) | Phase-0 산출 슬롯에서 CR 파서 입력을 모읍니다. |
| [cr_other_wg.py](cr_other_wg.py) | 다른 WG 슬롯에 놓인 CR을 발행 WG의 입력으로 구별합니다. |
| [cr_identity.py](cr_identity.py) | Phase-4 기록에서 CR 문서의 spec·CR·Tdoc 신원을 읽습니다. |
| [cr_number_sheet.py](cr_number_sheet.py) | TSG CR 시트와 Phase-4 기록으로 CR 번호를 맞춥니다. |
| [cr_form.py](cr_form.py) | 파일명·서식에서 spec 번호와 CR 표지 값을 읽습니다. |
| [cr_form_slot.py](cr_form_slot.py) | CR 서식의 이유·요약·미승인 결과·영향 절 칸을 읽습니다. |
| [cr_cover_cell.py](cr_cover_cell.py) | CR 표지 표의 칸 안에 이어진 변경 본문을 꺼냅니다. |
| [cr_clause.py](cr_clause.py) | Clauses affected 값에서 영향 절 번호와 후보를 읽습니다. |
| [cr_revision_marks.py](cr_revision_marks.py) | 변경 추적 표시로 CR 본문의 수정 범위를 구별합니다. |
| [cr_del_state.py](cr_del_state.py) | CR 변경 본문의 삭제 상태와 원문 구간 근거를 다룹니다. |
| [cr_attachments.py](cr_attachments.py) | CR 팩의 CR 본문·첨부·이어지는 본문을 구별합니다. |
| [cr_backfill_form.py](cr_backfill_form.py) | CR 서식 값으로 backfill 노드의 제목·관련 참조를 채웁니다. |
| [cr_word_title.py](cr_word_title.py) | 원본 Word 필드 표시를 대조해 CR 제목과 작업 항목을 읽습니다. |
| [cr_text_encoding.py](cr_text_encoding.py) | CR 문단 사본의 확인된 문자 인코딩 변형을 처리합니다. |
| [cr_unopenable.py](cr_unopenable.py) | 확인된 문서 열기 실패 목록과 파일 해시를 대조합니다. |
| [cr_split_pieces.py](cr_split_pieces.py) | 작게 분할된 CR 청크를 원문 구간에 따라 합칩니다. |

### CR 검색 연결과 판정

| 파일 | 역할 |
|---|---|
| [cr_search_adapter.py](cr_search_adapter.py) | 공용 CR 검색을 기존 호출부와 점수 출처에 연결합니다. |
| [cr_search_policy.py](cr_search_policy.py) | 원본 자료의 수집 범위와 선형 순위 결합 정책을 계산합니다. |
| [cr_search_legacy.py](cr_search_legacy.py) | 어휘 캐시 범위 밖 필터의 기존 검색 경로를 제공합니다. |
| [cr_tdoc_ranking.py](cr_tdoc_ranking.py) | 청크 검색을 Tdoc 순위로 모으고 CQ 기준 정답과 대조합니다. |

<a id="cr-search-contract"></a>

#### CR 검색 공통 계약

5WG Phase-8 검증기의 `SearchClient.search`와 `criteria_gold`가 사용하는 계약이다. WG별 측정값·실패 원인·실행 산출물은 각 WG의 검증 안내에서 확인한다.
결합 정책의 구현·실행 조건은 이 절에서 설명하고, 검색 품질은 각 WG의 실제 CQ 결과와 연결해 평가한다.

> 주의: `SearchClient.search`의 직접 검색은 원래 청크 단위 `top_k`와 같은 TDoc의 여러 청크를 허용하는 반환 계약을 사용한다. 일반 모드는 원래 밀집검색 청크 순위를, rerank 모드는 원래 후보 범위와 `rerank_only` CE 청크 순위를 사용하며, 출력 필드와 점수의 반올림도 원형을 유지한다. `criteria_gold`는 별도 TDoc 검색 API를 통해 서로 다른 TDoc의 공통 결합 순위를 평가한다. 두 API는 질의와 필터를 그대로 전달하며 각각의 검색 단위를 추적한다.
>
> criteria TDoc 검색은 필터를 만족하는 전체 원본 문서의 제목과 표지 요약으로 BM25F 어휘 순위를 구한다. 제목 가중치는 16, 표지 요약 가중치는 1이며, BM25F 어휘 순위의 동률은 최초 밀집검색 후보의 실제 최고 점수와 TDoc 식별자 순서로 정한다. Q는 전체 필터 모집단의 `termScores` 키 합집합 크기, M은 같은 모집단의 `titleTf`와 `headerTf` 키 합집합 크기다. 한 질의가 공유하는 신경 순위 가중치는 M이 양수일 때 `0.5 × (Q − M)`, M이 0일 때 1이다. RRF 상수는 60이며, 일반 모드는 최초 후보의 문서별 최고 실제 cosine 순위, rerank 모드는 최초 후보 청크 전체의 문서별 최고 실제 CE 안정 순위를 결합한다.
>
> 직접 검색과 cache 지원 필터의 criteria TDoc 검색 CE는 기존 native 문서 선택 순서, 선택된 글의 앞 2,000자, 최대 길이 512와 fp32를 유지하며, 각 클라이언트의 private predict proxy에 batch 8을 명시한다. 원래 native predict 호출은 batch 인자를 지정하지 않았으므로 그 기본값을 별도 측정값으로 해석하지 않는다. 명시적 batch 1 진단 스칼라와 batch 8의 bitwise 비교 범위는 구분하고, 운영 결과는 실제 batch 8로 수행한 native CQ 산출물에 연결한다.
>
> 출력 `score`의 단위는 rerank 모드의 실제 CE 또는 일반 모드의 실제 cosine이다. criteria 결합 점수는 `rank_score`와 `rank_score_kind`에 따로 둔다. 선택 TDoc가 최초 후보 밖에 있으면 같은 전체 필터와 TDoc 조건으로 실제 Qdrant 청크를 조회해 표시용 원점수를 구하고, 선택한 문서 순서와 최초 결합 입력을 유지한다. 직접 검색은 원래 청크 반환형에 `score_kind`와 검색 경로 추적을 추가한다.
>
> 두 API는 지원 필터에 대해 전체 eligible 원본의 제목과 표지 요약, 그리고 필터를 모두 만족하는 같은 실제 청크의 본문, 원형 표지와 metadata에서 어휘 근거를 확인한다. 전체 근거가 0이면 임베딩, Qdrant 조회와 CE 전에 빈 결과를 반환하고, 질의와 필터, cache 세대를 기록한다. 직접 청크 검색의 추적 정보에는 eligible 문서 수와 양성 문서 수도 남긴다. 읽기 전용 cache는 원본 SHA를 기록해 명시적으로 생성하고 클라이언트 수명 동안 재사용한다. 지원 범위 밖 metadata 필터는 각 API의 기존 native 필터 검색을 사용하며 `search_policy`, `fallback_reason`, `unsupported_filter_fields`로 경로를 기록한다. 이 경로의 직접 청크 검색에도 private batch 8 CE를 전달하고, criteria TDoc 호환 경로의 원형 native 호출은 그대로 유지한다.

<a id="cr-cache-first-build"></a>

#### 개인 PC에서 CR 검색 캐시 준비하기

Phase-8 검색은 로컬 CR 청크 파일과 같은 세대의 어휘 캐시를 사용합니다. 먼저 선택한 범위의 CR을 수집·파싱하고 Qdrant에 적재한 다음, 아래 명령으로 캐시와 원본 등록 파일(`source_manifest.json`)을 만듭니다. 이 캐시 구축은 별도 CLI로 실행합니다. bootstrap과 검색 호출은 캐시를 자동 생성하지 않습니다.

아래는 WSL2에서 실행하는 RAN1 예시입니다. `--collection`과 `cr_source`는 사용 중인 검색 클라이언트의 `collection_name`, `chunks_path`와 같아야 합니다. 다른 WG는 두 값을 함께 바꿉니다. 저장소 루트에서 실행하며, `$PY`에는 설치 안내에서 준비한 해석기의 절대 경로를 유지합니다.

```bash
export SPECTRA_CR_SEARCH_CACHE="$HOME/.cache/spectra/cr_search/ran1-first"
cr_source="vectordb/parsed/cr/RAN1/ran1_cr_chunks.json"
cr_builder="scripts/tsg/RAN/formal/common/cr_hybrid_search.py"
cr_source_sha=$(sha256sum "$cr_source" | cut -d ' ' -f 1)
cr_code_sha=$(sha256sum "$cr_builder" | cut -d ' ' -f 1)
"$PY" -B "$cr_builder" \
  --build-mode local-small \
  --collection ran1_cr_chunks \
  --source "$cr_source" --source-sha256 "$cr_source_sha" \
  --expected-code-sha256 "$cr_code_sha" \
  --cache-root "$SPECTRA_CR_SEARCH_CACHE" \
  --write-source-manifest "$SPECTRA_CR_SEARCH_CACHE/source_manifest.json" \
  --receipt "$SPECTRA_CR_SEARCH_CACHE/first-build.json"
```

`local-small`은 원본 파일 32 MiB 이하, 청크 10,000개 이하의 소량 구축용입니다. 전체 입력을 처리하고 검증한 캐시만 발행합니다. 한도를 넘으면 구축을 실패로 기록하며, 일부 청크만 담은 캐시는 발행하지 않습니다. SQLite 페이지 캐시는 16 MiB로 설정되며, 이 값은 Python을 포함한 전체 프로세스의 메모리 상한과는 별개입니다. 소량 시험에서는 수집 범위부터 줄이고, 적재한 Qdrant 데이터와 파싱 파일을 같은 범위로 맞춥니다.

기본 모드인 `bounded-unit`은 대량 구축용 실행 조건을 유지합니다. 정확한 사용자 systemd 서비스 이름을 `--unit`으로 전달하고, 해당 서비스 안에서 Nice=19, MemoryMax 12 GiB 이하, 가용 RAM 20 GiB 이상을 확인합니다. `local-small`에는 systemd 서비스가 필요하지 않습니다.

등록 파일에는 컬렉션 이름과 원본 파일 SHA256이 저장됩니다. 검색은 `SPECTRA_CR_SEARCH_CACHE` 아래의 `source_manifest.json`을 읽으며, 설정 객체에 `search_manifest_path`를 주면 다른 등록 파일을 사용할 수 있습니다. 여러 컬렉션을 함께 쓰려면 각 캐시를 구성한 뒤 등록 파일의 `collections`에 각 컬렉션과 정확한 `sourceSha256`을 모읍니다. `--write-source-manifest`는 새 등록 파일만 발행하므로 기존 파일은 보존됩니다. `--receipt`의 결과 기록에는 캐시 경로·SHA와 새 등록 파일 경로·SHA가 기록됩니다.

새 회의를 추가하거나 파싱 결과가 바뀌면 Qdrant를 같은 결과로 갱신하고 새 원본 SHA로 캐시를 다시 만듭니다. 위 예시의 캐시 루트와 결과 기록을 새 이름으로 지정하면 이전 세대를 보존하며 전환할 수 있습니다. 구축 코드가 바뀌어도 새 코드 SHA에 맞는 캐시가 필요합니다. 검색을 실행하는 셸에서도 새 `SPECTRA_CR_SEARCH_CACHE` 값을 사용합니다. 임베딩 모델만 변경하고 파싱 파일·캐시 코드가 같으면 어휘 캐시는 재사용할 수 있으며, Qdrant의 모델 전환 절차는 별도로 수행합니다.

### TS 구조와 TR 원본 자료 근거

| 파일 | 역할 |
|---|---|
| [ts_section_number.py](ts_section_number.py) | TS 제목의 절 번호와 절 구조를 읽습니다. |
| [ts_citation.py](ts_citation.py) | TS 본문의 인용을 대상 문서·절로 나눕니다. |
| [ts_source_bindings.py](ts_source_bindings.py) | Section 교체 전에 기존 판본에 연결된 원문 검토 결과를 확인해 자동 재연결을 차단합니다. |
| [ts_structure_reconcile.py](ts_structure_reconcile.py) | Phase-3 소유 KG 구조를 입력과 정합화하며, 누락 절 보완 CLI도 제공합니다. |
| [tr_impact_evidence.py](tr_impact_evidence.py) | TR 영향 주장과 원문 근거 평가·인용·해시의 일치를 검사합니다. |
| [tr_source_identity.py](tr_source_identity.py) | 기록된 TR 원본 자료의 식별정보 보정 자료를 해석합니다. |
| [tr_bibliographic_references.py](tr_bibliographic_references.py) | 참고문헌에서 실제로 인용한 TR 식별자를 읽어 기고문 제목 속 TR 언급과 구별합니다. |

<a id="ts-version-selection"></a>
#### TS 판본 선택과 버전

Phase-3의 다섯 WG 파서는 spec-release 디렉토리에서 받은 release를 사용하고, `specVersion`은 [ts_cover_metadata.py](phase-0/ts_cover_metadata.py)의 `_find_doc()`가 고른 문서에 `cover_version()`을 적용해 채웁니다. 읽힌 `3GPP TS NN.NNN V x.y.z`의 세 성분을 그대로 사용하며, 판독되지 않으면 `unknown`을 기록합니다.

`_find_doc()`는 [ts_release_slots.py](phase-0/ts_release_slots.py)의 `release_docx()`로 원본과 파생 DOCX 슬롯을 함께 보고, `_cover` 문서, 밑줄 없는 단일 본문 중 마지막 문서, 첫 분할 문서 순서로 선택합니다. DOCX가 없으면 원본 DOC를 반환하며, 이때 DOCX 표지 판독은 값을 얻지 못합니다. 본문 파트 선택은 [TS 본문 선택 계약](../../../../../docs/tsg/build/standards/extraction_policy.md#ts-body-parts)을 따릅니다.

같은 도구의 별도 `verify_wg()`는 디렉토리 release와 표지의 `(Release N)` 및 버전 major를 비교합니다. 이 교차검증과 파서의 버전 채우기는 별도 경로이며, 파서는 파일명 코드 변환을 `specVersion` 대체값으로 사용하지 않습니다. WG별 입력 범위, 판독 실패 검사와 과거 판본 관측은 각 Spec에 둡니다.

### 입력·실행·검증 공통 처리

| 파일 | 역할 |
|---|---|
| [json_stream.py](json_stream.py) | 큰 JSON의 최상위 배열을 원소별로 읽습니다. |
| [pool_run.py](pool_run.py) | 프로세스 풀의 항목 처리와 워커 실패를 다룹니다. |
| [meeting_slot.py](meeting_slot.py) | 회의별 표·그림·차트 추출 슬롯을 초기화합니다. |
| [section_index_guard.py](section_index_guard.py) | Phase-4·5가 읽는 절 색인과 Phase-3 파서 계수를 대조합니다. |
| [cq_anchor_guard.py](cq_anchor_guard.py) | formal CQ에 고정된 식별자 값, 스키마·Spec 신원·문서 역할을 검사합니다. |

## 회귀 시험

각 파일에서 다루는 경계를 아래에서 찾을 수 있습니다. 실행 진입점과 fixture 구성은 해당 소스에 있습니다.

| 파일 | 다루는 경계 |
|---|---|
| [test_audit_safety_contracts.py](test_audit_safety_contracts.py) | 변환·삭제·인용 처리 |
| [test_backfill_prune_preimage.py](test_backfill_prune_preimage.py) | 보존한 변경 전 사본과 삭제 직전 노드·관계 상태의 일치 |
| [test_cq_anchor_literals.py](test_cq_anchor_literals.py) | CQ에 고정된 문자열 값과 질의 parameter |
| [test_cq_document_roles.py](test_cq_document_roles.py) | Summary 문서와 Resolution 결정의 출처 역할 |
| [test_cr_search_local_cache.py](test_cr_search_local_cache.py) | 소량 캐시의 입력 한도·전체 발행·등록 파일 보존과 실제 검색 어댑터의 최초 연결 |
| [test_attachment_accounting.py](test_attachment_accounting.py) | WG별 적재기의 공통 관계 계측과 상태 분리 |
| [test_decision_disposition.py](test_decision_disposition.py) | 처분에 기록된 대상·revision·modality의 일치 |
| [test_decision_mark_confirmation.py](test_decision_mark_confirmation.py) | 작업 가정의 부정·조건부 확정과 명시적 합의 확정의 구분 |
| [test_document_decision_source.py](test_document_decision_source.py) | 문서 entry의 경계와 명시적 처분 |
| [test_document_decision_storage.py](test_document_decision_storage.py) | 문서 처분의 신원·원본 자료 충돌 |
| [test_docx_figures_caption_pairing.py](test_docx_figures_caption_pairing.py) | 그림 개체와 캡션의 짝 |
| [test_embedding_cardinality.py](test_embedding_cardinality.py) | 임베딩 수와 교체 대상의 일치 |
| [test_input_contracts.py](test_input_contracts.py) | 손상 입력·분할 청크·문자열·실패 상태 전파 |
| [test_json_stream_boundary.py](test_json_stream_boundary.py) | 중복 키·잘린 입력·스트리밍 JSON |
| [test_load_failure_contract.py](test_load_failure_contract.py) | Phase-1 배치 실패와 빈 원본 자료 참조 |
| [test_metadata_input_binding.py](test_metadata_input_binding.py) | 메타데이터 투영의 파싱 입력·변경 전 사본 SHA 대조와 동시 편집 차단 |
| [test_normalization_gate_contract.py](test_normalization_gate_contract.py) | 이메일 스레드와 정규화 보고서의 일치 |
| [test_pptx_repair_vectors.py](test_pptx_repair_vectors.py) | 슬라이드 검색 본문 보정의 임베딩 개수·차원·유한값·정규화 검사 |
| [test_recovered_ts_sections.py](test_recovered_ts_sections.py) | TS 제목 복구와 원본 자료의 소유 관계 차이 |
| [test_residual_generation_contracts.py](test_residual_generation_contracts.py) | 생성·직렬화 실패 시 원본 보존과 CQ 계약 |
| [test_review_label_contract.py](test_review_label_contract.py) | 검토 라벨·필터·검색 품질 판정의 구분 |
| [test_semantic_validation_contracts.py](test_semantic_validation_contracts.py) | 검증 범위와 저장 데이터의 대조 |
| [test_target_routing.py](test_target_routing.py) | 마이그레이션·자동 수집·WG 대상 선택 |
| [test_tdoc_source_supplements.py](test_tdoc_source_supplements.py) | 원문 보충 문서의 신원·revision·출처 |
| [test_tr_cq_semantics.py](test_tr_cq_semantics.py) | TR 원문에 명시된 주장과 인과 질의의 범위 |
| [test_tr_impact_evidence.py](test_tr_impact_evidence.py) | TRImpact 원본 자료·인용·평가와 주장 승격 |
| [test_tr_identity_readback.py](test_tr_identity_readback.py) | TR 식별 메타데이터 교정 후 전체 point 집합·알 수 없는 속성·벡터 보존 |
| [test_tr_evidence_snapshot.py](test_tr_evidence_snapshot.py) | TR 인용·manifest와 실제 읽은 바이트의 일치, 근거 링크 교체 |
| [test_supplement_artifact_snapshot.py](test_supplement_artifact_snapshot.py) | CR 청크 파일의 스트리밍 추가·복구 바이트·동시 편집 보존 |
| [test_tsg_ran_search_gate.py](test_tsg_ran_search_gate.py) | TSG_RAN 검색 판정과 bootstrap 종료 코드 |
| [test_validation_gate_exit.py](test_validation_gate_exit.py) | 검증 보고서 판정과 CLI 종료 코드 |
| [test_agenda_source_supplements.py](test_agenda_source_supplements.py) | 선택한 원문·목차에 근거한 의제 보충과 모호한 제목·다른 부모의 거부 |
| [test_docx_search_fragments.py](test_docx_search_fragments.py) | 복구 구간의 원문 문자·첨자·수식과 모호한 일치의 거부 |
| [test_docx_search_styles.py](test_docx_search_styles.py) | 스타일 상속·직접 baseline·기호 글꼴과 사용한 스타일 순환의 거부 |
| [test_docx_search_text.py](test_docx_search_text.py) | Word 검색 본문의 글자·공백·첨자·변경 추적 역할 보존 |
| [test_ran1_role_agenda_contract.py](test_ran1_role_agenda_contract.py) | 목차 부모별 의제 신원·공유 Tdoc의 등록과 보고 배치·결정 ID 보존 |
| [test_ran1_role_evidence_loader.py](test_ran1_role_evidence_loader.py) | 실제 원문 인용·세대·endpoint·pending 근거와 적재 전 차단 |
| [test_ran2_annex_identity_corrections.py](test_ran2_annex_identity_corrections.py) | 원래 표지·정확한 Annex 행·문서 식별자·revision의 개별 대조 |
| [test_tdoc_native_cr_sources.py](test_tdoc_native_cr_sources.py) | 원래 CR 본문의 소유·표지·Annex 행·원문 SHA 대조 |
| [test_tdoc_revision_evidence.py](test_tdoc_revision_evidence.py) | 직접 선후 관계와 등록 주장·분기·모순·보존 근거의 구별 |
| [test_tr_bibliographic_references.py](test_tr_bibliographic_references.py) | 참고문헌의 직접 TR 인용·기고문 제목·코퍼스 경계의 구별 |
| [test_tr_source_review.py](test_tr_source_review.py) | 여러 WG 평가 교체의 원문 세대·실패 복구·외부 변경 보존 |
| [test_ts_caption_coherence.py](test_ts_caption_coherence.py) | 캡션의 원문 절·판본·희소 식별자 대조와 본문 차이의 거부 |
| [test_ts_hierarchy_repair.py](test_ts_hierarchy_repair.py) | 부모·깊이·역관계의 허용된 구조 변경과 외부 속성·관계 보존 |
| [test_ts_repair_plan_binding.py](test_ts_repair_plan_binding.py) | 동시 편집 중에도 실제 파싱한 TS 복구·문맥 분할 계획과 기록된 SHA의 일치 |
| [test_ts_search_presentation.py](test_ts_search_presentation.py) | 검색 본문의 원문 문자·반복 헤더·청크 경계와 모호한 표현의 거부 |
| [test_ts_search_renderer.py](test_ts_search_renderer.py) | 다섯 WG 실제 파서의 첨자·수식·절 신원과 병렬 스타일 격리 |
| [test_ts_source_context_publication.py](test_ts_source_context_publication.py) | 분할 자식 ID 충돌·절 내 순서·전체 부모 일치와 이웃 속성 보존 |
| [test_ts_source_context_split.py](test_ts_source_context_split.py) | 원문 행·셀·헤더·조건·주석의 분할 문맥과 모호한 근거의 거부 |
| [test_tsg_cr_decision_rows.py](test_tsg_cr_decision_rows.py) | 중복 CR 시트 행에서 선택한 판정과 CR 식별자의 일치 |

## Phase별 하위 도구

| 폴더 | 역할·안내 |
|---|---|
| [phase-0/](phase-0/) | CR·TS·TR 수집과 변환, 릴리스 슬롯 및 수집 회귀 시험. 절차는 [공통 수집 안내](../../../../../docs/tsg/build/phase-0/README.md)에서 찾습니다. |
| [phase-1/](phase-1/) | 날짜 열 보정과 제출자 역할 해석의 공통 구현 |
| [phase-2/](phase-2/) | Word 수식 변환의 공통 구현 |
| [phase-3/](phase-3/) | WG별 제목·캡션 정책을 전달받는 TS 본문 판독 |
| [phase-4/](phase-4/) | CR의 판본별 절 조회와 서식 분할 경계의 회귀 시험 |
| [phase-6/](phase-6/) | 문서 선택·패키지 처리·Tdoc 사본 소유의 회귀 시험 |
| [phase-7/](phase-7/) | ASN.1·IE 설명·Capability 보조 컬렉션과 P1.2 분할의 생성 코드·실행기·회귀 시험. 운영 계약은 아래에서 찾습니다. |
| [phase-8/](phase-8/) | CR 직접 계수와 회귀 시험 |
| [phase-10/](phase-10/) | 회의록 판독기 공통 구현과 WG 진입점 생성, 수집·중복 폴더·상태 재개 회귀 시험 |
| [phase-11/](phase-11/) | 증분 수집·상태·일부 적재의 공통 구현과 임베딩 공간·실행 상태 경로·TS 범위 복원 회귀 시험 |

### Phase-0 CR 다운로드 목록과 파일 검증

`phase-0/cr_download_lists.py`는 `list --wg RAN2`로 CR 목록의 TSG TDoc 주소를 확인하고,
`verify --wg RAN2`로 Release별 파일 존재와 aria2 제어 파일을 검사합니다.
각 WG의 `02_generate_download_list.py`·`04_verify_downloads.py`도 같은 구현을 호출합니다.
같은 실행에서 성공한 주소 조회를 재사용하면서 Release별 다운로드 경로를 유지합니다.
압축물의 형식·CRC 검사는 기존 `03_download_with_aria2c.py`가 담당합니다.
수집 절차와 실패 조건은 [CR 공통 안내](../../../../../docs/tsg/build/phase-0/step_2_change_requests.md),
합성 회귀 시험은 `phase-0/test_cr_download_lists.py`에서 확인합니다.

### Phase-7 보조 컬렉션

| Phase | 최종 스크립트 |
|---|---|
| P1.1 | `apply_p1_to_wg.py` + `p1_1b_extract_ie_descriptions.py` + `p1_1c_extract_capability_rows.py` |
| P1.2 · P2 | `scripts/common/common/chunker.py` (`split_giant_section_v2` · `enforce_hard_max`) |
| Phase-7 보조 | `run_phase7_auxiliary.py` (P7-V13/14/15 정규화를 묶어 실행; `--asn1-only` · `--descriptions-only` · `--capabilities-only`는 하나만 선택 가능) |

`apply_p1_to_wg.py` 는 `--wg` 를 반드시 지정하고, 옵션 없이 실행하면 실제로 적용한다. 미리 보기만 하려면
`--dry-run` 을 붙인다(`--skip-p12` · `--skip-p11` · `--skip-reindex` 로 단계를 건너뛸 수 있다).
P1.2 분할 결과의 크기 검증이 실패하면 백업·원본 덮어쓰기를 시작하지 않는다.
P1.2 재인덱싱과 IE description 적재는 `sync_collection()`으로 변경·신규 본문의 임베딩을 준비한 뒤 포인트를 쓰고, 본문이 같은 포인트는 payload만 갱신합니다. 기본 호출은 입력 목록 밖 포인트를 보존합니다. 선택 규격을 교체하는 P1.2 호출은 해당 규격의 입력에 없는 포인트만 삭제하며, 전체 입력으로 삭제까지 동기화하려면 별도 호출에서 `prune=True`를 지정합니다. 이 경로는 `apply_p1_to_wg.py`의 재시도 함수와 호출 대기 한도를 사용하며, DB 쓰기 중 실패하면 앞서 완료한 갱신은 남습니다.

Capability는 `p1_1c_extract_capability_rows.py`에서 원문 표 행 manifest와 `native_chunks()`를 확인한 뒤 `reconcile_capability_source_rows.py`를 호출합니다. 이 전용 경로는 기존 컬렉션과 원문 행의 일치를 대조하고, 사전에 지정한 초기 포인트만 삭제 대상으로 허용합니다. 쓰기 후에는 전체 결과를 다시 대조하며, 처리 중 예외가 발생하면 해당 실행이 쓴 포인트와 산출물의 저장 전 상태로 복구를 시도합니다. 복구까지 실패하면 보관한 복구 자료와 상태 기록으로 확인해야 합니다.

두 경로 모두 임베딩 입력과 반환 벡터의 개수가 다르면 포인트 쓰기 전에 중단합니다. 동시 writer와 강제 종료에 대한 보장은 각 도구의 계약을 확인합니다.

`reconcile_ie_description_math.py`는 과거 적재된 IE 설명의 수식 복구를 위한 유지보수 도구입니다. 새 구축은 현재 보조 컬렉션 생성 코드를 사용합니다.
`test_embedding_preflight.py` · `test_ie_description_semantics.py` · `test_p12_validation.py` · `test_phase7_exclusive_selection.py`는 임베딩 사전조건, 추출 의미, 쓰기 전 검증, 보조 단계 선택의 회귀를 검사합니다.

TS 본문의 원문 표시와 판본 범위 정합화는 다음 도구를 사용합니다.

| 파일 | 계약 |
|---|---|
| `ts_search_renderer.py` | 실제 DOCX 스타일에 상속된 첨자와 수식 전체를 검색 본문에 보존합니다. 문서별 스타일 컨텍스트를 분리합니다. |
| `ts_caption_coherence.py` | 같은 원문 판본·기존 본문을 공유하는 주 컬렉션과 P1.2 청크의 표제를 정확한 원문 후보와 대조합니다. |
| `phase-7/reconcile_ts_search_presentation.py` | 동일 source group의 선별 본문 보정을 정본 전후 사본·원문/코드 SHA·재개 가능한 로컬 임베딩·전체 readback으로 수행합니다. |
| `phase-7/reconcile_ts_source_scopes.py` | 실제 첨자·표제 판본이 다른 source group과 융합된 절 경계를 명시적인 판본·ID·정본 publication 순서에 맞춰 정합화합니다. |
| `ts_source_context_split.py` | 긴 표의 자식 청크에 실제 행·열 헤더·조건·주석과 원문 좌표를 함께 기록합니다. |
| `ts_source_context_publication.py` | 검토된 원문 절의 전체 본문·SHA를 확인해 일반 분할 이전에 문맥 보존 경로를 선택합니다. 전체 재생성은 새 세대와 FK 정합화 계약을 따릅니다. |
| `phase-7/reconcile_ts_source_context_split.py` | 원문 좌표를 확인한 분할을 변경 전 전체 사본·저널·반영 후 대조·자신이 적용한 변경의 복구 절차에 따라 적용합니다. |
| `phase-7/reconcile_ts_chunk_metadata.py` | 본문·ID·벡터를 보존하며 실제 tokenizer 수와 검토된 절 계층의 payload·정본 metadata를 정합화합니다. |

본문 보정 후 Procedure 인용과 SHA 갱신은 [원문 판정 바인딩 도구](../../../../common/ontology/README.md)의
`rebind_procedure_presentations.py`를 사용합니다. source group의 판본 분할은 별도의 원문 검토를 요구하며,
표시만 바뀐 원문의 기존 판정과 구별합니다.

아래 명령도 설치 안내에서 설정한 `$PY`로 저장소 루트에서 실행합니다.

```bash
"$PY" -B scripts/tsg/RAN/formal/common/phase-7/apply_p1_to_wg.py --wg RAN2 --dry-run
"$PY" -B scripts/tsg/RAN/formal/common/phase-7/run_phase7_auxiliary.py --wg RAN2
```

상위 구성은 [TSG 스크립트 안내](../../../README.md), 배치 기준은
[디렉터리 구조 가이드](../../../../../docs/common/standards/directory_structure_guide.md)에서 찾습니다.
