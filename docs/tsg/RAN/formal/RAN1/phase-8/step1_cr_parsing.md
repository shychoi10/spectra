# RAN1 Phase-8 Step-1: CR 파싱

## 저장된 측정과 확인 범위

아래 수치는 연결된 입력과 실행의 저장 관측입니다. 후속 실행에서는 해당 입력·파서 버전·출력을 함께 확인하고, 구현 절차와 저장 수치를 구분해 읽습니다.

저장된 청크는 12,506개입니다. 유형별 수는 body 10,379개, header 2,127개이며 TDoc 2,120개, 규격 22개, CR pack 522개입니다.

| 청크 유형 | 청크 수 | 저장 토큰 집계 |
| --- | ---: | --- |
| body | 10,379 | 최솟값 51, 최댓값 6,468, 평균 1,472.02, 중앙값 1,230, 합계 15,278,135 |
| header | 2,127 | 최솟값 30, 최댓값 6,010, 평균 325.89, 중앙값 219, 합계 693,165 |

토큰 수는 저장된 tokenCount를 집계한 값이며 전수 재토큰화 결과가 아닙니다.

body와 body_section의 저장 토큰이 50 미만인 청크는 0개, 5000 초과는 73개, 6500 초과는 0개입니다. hard max 표식 청크는 464개입니다.

청크 전략별 수는 A 22개, B 2,770개, C 9,245개, D 469개입니다. 전략별 고유 TDoc 수는 A 22개, B 1,385개, C 597개, D 116개이며, 같은 TDoc이 여러 전략에 포함될 수 있어 합계를 전체 TDoc 수로 해석하지 않습니다.

중복 ID 추가 행은 0개, 빈 text는 0개, 빈 유효 본문은 0개입니다. 필수 값 누락은 crNumber 0개, specNumber 0개, tdocNumber 0개, text 0개, 헤더 값 누락은 category 0개, clausesAffected 24개, crPackId 0개, meeting 0개, source 0개, title 0개, workItem 0개, 형식 이상은 없음입니다.

parse stats의 오류는 0개입니다. CR 제외 분류는 folder_attachment 0개, no_cr_form 1개, tsg_direct 59개이며, 변경 없는 절 생략은 337개 TDoc에서 1,899개 절입니다. 이어지는 입력은 0개 TDoc의 0개 파일입니다.

근거: 5WG 청크·저장 토큰 집계의 RAN1 기록 (실행 후 생성·배포 제외: `logs/tsg/RAN/formal/common/phase-8/p8_measurement.json`).

`cr-parser/01_parse_cr_chunks.py`는 [CR 입력·표지 공통 규칙](../../../../build/standards/extraction_policy.md#cr-parser-inputs)에 따라 Phase-0의 `Rel-*/TSG/`에서 모은 RAN1 CR DOCX를 읽고 `cr_inputs.without_covers`로 표지를 제외한다. `cr_other_wg.collect`가 다른 WG 슬롯의 RAN1 번호 문서도 포함한다. TDoc 번호(Phase-4 기록의 번호, 기록이 없으면 파일 이름에서 읽은 번호, 둘 다 없으면 파일 이름 자체)로 중복을 제거하고, 같은 번호의 사본 가운데 Phase-4 가 기록한 파일을 남긴다. Phase-4의 `ontology/output/tsg/RAN/formal/parsed_cr/RAN1/cover_sheets.json`, `cr_documents.json`에서 메타데이터와 변경 이유·요약을 가져온다. `title` · `work_item` 은 `cover_sheets.json` 값을 먼저 쓰고 비었을 때만 `cr_documents.json` 값을 쓰며, `clauses_affected` 는 반대로 `cr_documents.json` 값을 먼저 쓴다. 원본 `.doc` 의 Title · Work item 칸을 다시 읽는 일(`common/cr_word_title.py`)은 Phase-4 가 `cr_documents.json` 값에 하고 이 파서는 하지 않는다.

## 본문 읽기

Word XML에서 CR 양식 표 뒤의 문단과 표를 순서대로 읽는다. 양식 끝은 키워드와 표 구조로 찾는다. `_body_blocks`는 body의 문단·표와 `w:sdt`·`w:customXml` 안의 본문 블록을 순회하고, 목차 내용 제어는 건너뛴다. 표지 표 셀에 이어 쓴 본문은 `cr_cover_cell.unwrap`으로 꺼낸다. 문서별 양식 경계는 해당 입력과 파싱 결과를 대조해 확인한다.

공용 `docx_text`가 문단·표 칸의 글과 수식을 읽는다. 삽입된 글은 포함하고 삭제된 글은 `[DEL]…[/DEL]`로 표시한다. 글상자도 공용 함수로 읽는다. 제목과 양식 경계 판별은 수식을 빼고 읽으므로 제목 수식 보존은 별도 한계다. 이 동작 설명은 코드 확인이며 새 수식 보존률 측정이 아니다.

수식 개체·MathType 그림·복합 EMF 판별과 UTF-16 수학 글자 처리는 [공용 수식 판독 계약](../../../../build/standards/extraction_policy.md#shared-equation-text)을 따른다. CR 원본(`change-requests/RAN1/derived`) DOCX 3,445개 가운데 474개의 본문 부품에 수식 그림이 관측됐고(지운 자리·글상자 안 포함), 그중 177개는 본문에 OLE 개체가 없었다. `parse_body_xml`이 사용하는 `docx_text.zip_part`는 OLE 개체가 없어도 그림 단위가 있으면 판독해 이 입력을 처리한다. 같은 CR 원본의 서명 있는 EMF 10개(3문서) 중 3개(1문서)는 복합 그림으로 관측됐다.

> 주의: 청크 본문을 읽는 `docx_text.chunk_text` 는 수식 개체 · 수식 그림에서 읽은 글을 넣지만 일반 그림의 자리 표지(`[FIGURE]`)는 넣지 않는다. 그림 자리 표지는 `drawn_marker` 를 부르는 판독기에만 있다. 따라서 청크에 남은 그림 제목과 그림 개체의 위치 정보를 같은 것으로 취급하지 않는다.

> 주의: 지운 글을 `[DEL]…[/DEL]` 로 감싸 읽는 방식(`docx_text.chunk_text(deleted=MARK)`)은 수식(OMML) 안의 지운 자리도 같은 표지로 감싼다. 수식 안에서는 지운 글 조각과, 지운 수식 짜임(첨자 · 분수 · 괄호 같은 구조. 짜임을 지운 표시는 짜임 속성의 제어 속성 `m:ctrlPr` 안 `w:del` 로 적힌다)이 그리는 기호(`_` · `^` · `/` · 괄호 · 칸 구분)를 먼저 내부 표지(`_DEL_ON` · `_DEL_OFF`)로 감싸고, 선형 글을 다 만든 뒤 맞닿은 지운 자리를 하나로 합쳐 `[DEL]` · `[/DEL]` 로 바꾼다(`_del_marked`). 표지를 처음부터 `[DEL]` 글로 넣으면 짜임째 지운 수식의 기호가 표지 밖에 남고, `[` · `]` 가 수식 글로 읽혀 첨자에 괄호가 더 붙으며, 보이지 않는 연산자만 지운 자리에 빈 `[DEL][/DEL]` 이 남는다. 수식과 둘레 글의 경계에 표지가 맞닿으면 표지를 건너뛴 두 이웃 글자로 띄어쓰기를 정하고 빈칸은 지운 쪽 자리 안에 둔다(`_EDGE_GAP_MARKED`). 표지만 걷으면 지운 글을 함께 읽은 글(KEEP)이 되고, 지운 자리를 통째로 빼면 바뀐 뒤의 글(DROP)이 되도록 맞춘 것이다. 이 읽기는 Phase-8 CR 파서만 쓰므로 다른 Phase 파서가 읽는 수식 글은 바뀌지 않는다. 규칙의 상세는 `scripts/tsg/RAN/formal/common/docx_text.py` 의 `_DEL_ON` 주석에 있다.

## CR 이 아닌 문서

팩 디렉토리에 놓였어도 CR 이 아닌 문서는 청크로 만들지 않고 `parse_stats.json` 과 청크 metadata 의 `notCr` 에 갈래별 경로로 남긴다.

| 갈래 | 뜻 | RAN1 |
|---|---|---:|
| `tsg_direct` | Phase-4 기록과 파일 이름 어느 쪽으로도 CR 식별자를 얻지 못한 파일 가운데, Phase-4 가 `tsg_direct_cr` 로 기록한 경로이거나 그 기록이 있고 WG 번호 CR 기록이 없는 디렉토리에 놓인 파일(`cr_attachments.split_unidentified`). WG 를 거치지 않고 TSG 에 바로 낸 RP 번호 문서다 | 59 |
| `folder_attachment` | 식별자를 얻지 못한 파일 가운데, 팩의 CR 폴더 안에 놓였고 그 폴더 번호의 CR 이 이 실행에서 청크를 낸 파일(`cr_attachments.split_unidentified`). Phase-4 가 첨부로 기록한 문서(`cr_attachments.recorded_attachments`)는 파싱 전에 입력에서 빼므로 여기 세지 않는다 | 0 |
| `no_cr_form` | 같은 Tdoc 의 어느 사본도 CR 서식을 갖지 않아 Phase-4 가 CR 기록에서 뺀 문서 | 1 (`R1-2601731`) |

> 주의: `no_cr_form` 은 번호가 아니라 경로로 가린다(`cr_attachments.recorded_no_form`). Phase-4 기록이 빠진 문서는 이름에 CR 번호가 없으면 식별자를 얻지 못해 `tsg_direct` 로 잘못 세고, 표지가 번호를 두는 문서는 표지 행으로 식별되어 CR 본문이 아닌 글이 청크가 된다. `R1-2601731` 은 `RP-260581` 의 `Clause7.3_R1-2601731/` 폴더에 든 토론 문서로, 표지는 이 팩의 CR 을 `R1-2601732` · `R1-2601735` 둘로만 적고 CR0002(`R1-2601735`)가 새로 넣는 절 7.3 의 첨부다. 폴더 번호와 문서 번호가 같으므로 CR 폴더 첨부 규칙은 이 문서를 가리지 못한다([Phase-4 step1](../phase-4/step1_cr_parsing.md) 의 `no_cr_form` 주의).

## 청크 생성

header는 변경 이유·요약·미승인 영향을 담는다. body는 실제 변경 본문을 담는다. heading 스타일은 공백 유무가 다른 Heading 계열과 약어를 함께 처리한다.

| 전략 | 조건 | 처리 |
|---|---|---|
| A | 본문 100토큰 미만 | header에 본문을 담고 body를 만들지 않음 |
| B | 본문 2,000토큰 미만 | 본문 청크 하나 |
| C | 긴 본문, heading 2개 이상 | 절 단위 분할·작은 조각 병합 |
| D | 그 밖의 긴 본문 | 목표 2,000토큰, 겹침 목표 200토큰 |

분류·분할은 글자 수 기반 어림값을 쓴다. 이후 CR별 header/body에 6,500토큰 상한을 적용하며 `tokenCount`는 실제 토크나이저 기준이다. 최소 조각 목표 50(`MIN_CHUNK_TOKENS`)은 상한 처리 전 절 조각 합치기(`_merge_small_chunks`)에서는 글자 수 어림값으로 재고, 상한 처리로 생긴 조각은 이웃 조각과 합쳐 상한을 넘거나 원문에서 자리를 찾지 못하면 그대로 두므로 전체 출력의 보장이 아니다. 현재 파일의 본문 최소는 51이고 50 미만 본문 청크는 0개다.

> 주의: 바뀐 자리의 시작 · 끝 · 생략을 알리는 변경 표지는 본문에 넣지 않는다(`_is_change_marker`). 규칙은 [설계 명세](design-spec/tdoc_vectordb_specs(CR).md) §2.7 에 있다. 새 규칙이 예전 규칙(대시로 시작하는 꼴과 짧은 표지 어휘 문단)에 더한 것은 변이형 · 오타 닻 낱말(「unchaged」 · 「skiped」), 번호를 붙여 쓴 낱말(「change1」), 괄호 안 절 번호(「<6.6 skipped>」), 지운 표지(`[DEL]<Start of modified section>[/DEL]`), 모든 칸이 표지인 표 행, `changed` · `request` 짝 낱말 조건, `omit` 과 코드 줄 가드다. 새 규칙을 넣기 전 청크 파일 전체에서 새 규칙이 빼고 예전 규칙이 남기는 줄 9 줄을 모두 읽었다. 모두 표지였고 본문을 표지로 잘못 본 줄은 찾지 못했다.

> 주의: CR 청크가 6,500토큰 상한을 넘으면 공용 `enforce_hard_max` 를 그대로 부르지 않고 `_harden_keep_prefix` 로 자른다. 공용 함수는 글을 앞에서부터 잘라 CR 표지(`[CR x | spec | …]` · `[CR x for spec]`)가 첫 조각에만 남고, 나머지 조각은 어느 CR · 어느 Spec · 어느 절의 글인지 모른 채 임베딩된다. 전략 D 의 `Part i/N` 표시도 자르기 전 순번으로 남아 chunkIndex · totalChunks 와 어긋난다. `_harden_keep_prefix` 는 CR 별(TDoc · Spec 쌍) header 목록과 body 목록을 따로 받아, 넘는 조각을 표지를 뗀 글로 자르고 조각마다 표지를 다시 붙이며 `Part i/N` 을 최종 순번 · 개수로 고친다. 상한을 넘는 청크가 없는 묶음은 글 · ID · 자리표가 바이트까지 그대로라 다시 임베딩하지 않아도 된다. docx 를 다시 파싱해 잰 값(예전 → 새): CR 표지가 없는 조각 16 → 0개, 틀린 `Part i/N` 표시 39개 가운데 39 → 0개. 규칙은 [설계 명세](design-spec/tdoc_vectordb_specs(CR).md) §3.3 의 HARD_MAX 행에 있다.

> 주의: 상한 처리로 생긴 조각은 원문에서 자리를 찾아, 글 토큰이 `MIN_CHUNK_TOKENS`(50) 미만인 조각을 앞 조각에(앞 조각과 합쳐 상한을 넘으면 뒤 조각에) 원문 구간 그대로 합친다(`cr_split_pieces.merge_small_pieces`). 공용 `enforce_hard_max` 는 남은 끝을 그대로 조각 하나로 두어 제목 줄과 표 몇 행만 든 조각이 따로 임베딩되었다. 현재 파일에서 상한 처리로 생긴 조각은 92개 청크에서 나온 465개이고 그 가운데 50토큰 미만은 0개다. 합치기를 넣기 전 파일과 비교하면 본문 청크가 10,387개에서 10,386개로 줄었고 TDoc 과 전략은 그대로다.

> 주의: `split_by_tokens` 는 다음 문단을 넣으면 조각 목표(2,000토큰)를 넘어도, 지금 조각에서 앞 조각이 넘겨준 오버랩을 뺀 새 글이 `MIN_CHUNK_TOKENS`(50) 미만이면 끊지 않는다. 끊으면 넘겨받은 오버랩과 절 제목만 든 조각이 생겨 새 정보 없이 검색 자리만 차지한다. 그 제목은 다음 문단과 한 조각이 되고, 커진 조각은 저장 직전 상한 처리가 자른다. 이 분할은 Strategy C 에서 목표를 넘는 절과 Strategy D 에 쓴다. 측정: 무작위 CR 75건과 30MB 이하에서 가장 큰 CR 75건, 모두 150건 표본에서 분할 호출 272번의 조각 가운데 오버랩을 뺀 새 글이 50토큰 미만인 조각이 15개에서 1개로 줄었다. 각 조각에서 오버랩을 걷어 이어 붙인 글은 모든 호출에서 분할 전 글과 같았다(바뀐 것은 끊는 자리뿐이다).

RAN1 청크 ID에는 TDoc 번호와 Spec 번호가 들어간다. header가 추가 분할되면 한 CR에 header 여러 개가 생긴다. `chunkIndex`와 `totalChunks`는 header/body별 상한 처리 결과이며 서로 다른 CR의 전역 순번이 아니다.

`sectionIds` 는 위 Clauses affected 값을 Phase-4 와 같은 `cr_clause.clause_candidates` 로 읽어, 절마다 절 번호 꼴 후보 가운데 꼬리를 뗀 마지막 후보 하나를 `{spec}-{절}` 로 만든다. ASN.1 정의명 후보는 넣지 않는다.

> 주의: 변경 추적 표시가 있는 CR 에서 표시가 없는 절은 옮겨 적은 표준 글이라 전략을 고르기 전에 본문에서 뺀다(`common/cr_revision_marks.py`). 토큰 수와 전략(A 부터 D 까지, C 의 heading 수 포함)은 남긴 본문으로 정한다. 표시가 없는 CR, 표지 Clauses affected 에 적힌 절과 그 위 · 아래 절, 밑줄 · 취소선을 직접 건 절, 첫 제목 앞 글은 남긴다. 뺀 절은 `parse_stats.json` 의 `unchangedSectionsOmitted` 에 CR 별로, 청크 metadata 에는 그 수로 남는다. 규칙과 표본 측정은 [설계 명세](design-spec/tdoc_vectordb_specs(CR).md) §1.5 의 주의에 있다.

> 주의: 문단의 `w:pStyle` 에는 스타일 이름이 아니라 styleId 가 들어 있다. 영어가 아닌 Word 로 만든 문서는 styleId 를 `2` · `40` · `Titre2` 처럼 적고(styleId `5` 가 heading 4 인 문서도 있다) `heading N` 이라는 이름은 `word/styles.xml` 에만 남는다. 그래서 파서는 `common/docx_text.py` 의 `style_table` 로 styleId 마다 이름과 개요 수준(자기 `outlineLvl` 이나 `heading N`, 없으면 `basedOn` 을 따라 올라가 찾는다)을 구해 `annotate_paragraph_styles` 로 문단에 붙이고, 제목은 스타일 이름 표 → 문단 `outlineLvl` → 스타일 개요 수준 차례로 찾는다. 이름 표에는 `Heading 7` · `Heading7` 과 공백 없는 부록 제목 `Heading8` · `Heading9` 도 있다. styleId 로만 찾으면 놓친 제목의 글이 앞 절에 붙어 그 절의 변경 표시 · 표지 판정을 따른다. RAN1 CR 2,120건을 셌을 때 92건에서 제목 문단 388개를 놓쳤었다(찾은 제목 8,834개). 표본 88건을 앞 파서와 비교하면 77건이 같고, 줄어든 글 15줄은 모두 새로 찾은 제목 아래의 변경 표시 · 표지 선언 · 손 표기가 없는 절(부록 변경 이력 표 따위)이다.

> 주의: LibreOffice 로 변환한 `.docx` 가운데 `word/document.xml` 의 태그 짝이 맞지 않아 XML 로 읽히지 않는 파일이 있다. `docx_text.zip_part` 가 `doc_fields.settle_part` 에 `docx_text.repair_tag_balance` 를 넘겨 짝을 맞춘 뒤 읽는다. 짝 맞춤이 글을 잃지 않았는지는 고친 뒤의 `w:t` 글과 원본 바이트의 `w:t` 글이 같은지로 확인한다. 다시 파싱한 뒤 이 둘이 다르면 짝 맞춤이 글을 지운 것이니 수정 대상이다.

> 주의: CR 서식에는 숨김 글(`w:vanish`)로 된 서식 변경 이력(`form change history:`) 덩어리가 있다. `docx_text.zip_part` 가 부르는 `doc_fields` 가 숨김 run 의 글을 비우므로(`_blank_hidden`) 원본 XML 의 `w:t` 글자 수는 청크 글자 수보다 크다. 이 차이는 의도된 정리이며 손실이 아니다. 글 손실을 의심할 때는 원본 `w:t` 글자 수에서 숨김 run 의 `w:t` 글자 수를 뺀 값을 열린 문서의 글자 수와 견준다. 둘이 같으면 줄어든 분량은 모두 숨김 글이다.

## 저장된 출력 집계

| 항목 | 값 |
|---|---:|
| 중복 제거 후 입력 기록 | 2,179개 |
| CR 이 아닌 문서 (`notCr`) | 60개 = TSG 직접 제출 59 + CR 서식 없음 1 |
| 오류 기록 | 0개 |
| 서로 다른 TDoc | 2,120개 |
| header | 2,127개 |
| body | 10,379개 |
| 총 청크 | 12,506개 |
| 본문 토큰 최소 / 최대 | 51 / 6,468 |
| 본문 토큰 평균 / 중앙값 | 1,472.02 / 1,230 |
| 빈 본문 / 중복 ID | 0 / 0 |
| 표시 없는 절을 뺀 CR / 뺀 절 (`unchangedSectionsOmitted`) | 337개 / 1,899개 |

`vectordb/parsed/cr/RAN1/ran1_cr_chunks.json` 전체를 다시 집계한 값이다. `parse_stats.json`과 청크 metadata의 입력·오류 기록은 위 규칙을 모두 넣은 파서로 다시 파싱한 실행이 남긴 기록이다. Strategy 는 B 1,385 · C 597 · D 116 · A 22 CR 이다. 청크가 생겼다는 사실은 모든 원문 내용의 보존을 증명하지 않는다.

출력은 청크 파일과 `parse_stats.json`에 각각 임시 파일을 쓴 뒤 교체한다. 둘의 교체를 하나의 트랜잭션으로 처리하지는 않는다. 입력이 없거나 일부 CR의 파싱 오류가 발생하면 앞 출력을 유지하고 종료 코드 1로 끝난다. 파싱 후 청크가 하나도 없는 경우에도 앞 출력을 유지하고 1로 끝난다.

## 실행과 후속 작업

파서는 로그와 파일을 쓰므로 실행 결과를 보존할 준비가 된 작업에서 사용한다.

```bash
python3 -B scripts/tsg/RAN/formal/RAN1/phase-8/cr-parser/01_parse_cr_chunks.py
```

파일·Qdrant의 집계와 ID·본문 대조 범위는 [README](README.md)에 있다. 적재 후에는 같은 실행의 파일과 컬렉션을 대상으로 ID·본문을 대조한다. [적재](step2_qdrant_loading.md), [검증](step3_validation.md), [설계 명세](design-spec/tdoc_vectordb_specs%28CR%29.md)를 함께 참조한다.
