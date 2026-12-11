# RAN3 Phase-9 Step-1: TR 파싱

`scripts/tsg/RAN/formal/RAN3/phase-9/tr-parser/01_parse_tr_chunks.py`가 최신 입력 폴더에서 본문 DOCX를 고른다. Phase-5 `tr_documents.json`의 `targetRelease`·`trStatus`를 청크의 `release`·`status`로 옮긴다.

## 절과 본문

Tdoc 초안(`R3-`)·`_rm.` 파일을 제외하며 공통 `docx_pick`을 사용한다. 파서에는 Annex 파일 병합 진입점이 있으나 현재 문서 범위에서는 별도 Annex가 없다는 기존 설계와 구분한다. 파일 선택 순서·확장자 대소문자 규칙은 유지했다.

Heading 1~7과 Annex Heading 8·9를 읽는다. 절 번호·순서·계층은 `ts_section_number`를 사용하며 Introduction은 번호 없는 절로 포함한다. Foreword·2 References·3 Definitions/Abbreviations·Change History를 제외한다. 이 번호 조건 때문에 38.760-3의 3 References와 4 Definitions 하위 절은 제외되지 않는다. References 하위 재진입과 Definitions 상태 해제도 점검 대상이다.

void와 container를 제외한 문단·표·캡션·글상자 글을 문서 순서로 합친다. 수식은 본문·표 칸의 `docx_text.chunk_text`에 들어가며 제목의 `final_text`는 수식을 빼고 읽는다. 제목에서 분리한 본문 문장의 수식·XML wrapper·표만 있는 void 절의 처리는 검토 대기 사항이다.

표 칸과 본문의 OMML·판독 가능한 OLE·MathType 수식은 선형 텍스트로 반영합니다. 복합 도식은 그림으로 구분합니다. 수식의 2차원 배치·이미지 의미·병합 표 구조는 [같은 판본의 원본 확인](../../../../../common/process/internal_user_manual.md#source-assets)을 병행합니다. 제목 스타일이 잘못 적용된 표·그림 캡션은 공통 `heading_styled_role` 판정으로 처리합니다.

## 청크와 출력

giant 분기는 글자 수 ÷ 4 추정치 10,000 이상, 목표 2,000·overlap 100을 쓴다. 분할하지 않는 작은 절에 최소 50을 적용하지 않으므로 작은 청크가 남는다.

`generate_chunks`가 절별 `enforce_hard_max`로 인코더 토큰 상한 6,500을 적용하고 최종 `tokenCount`를 쓴다. ID는 `{TR}-{절 번호}-001`이며 상한 분할 조각은 접미 순번을 더한다.

출력은 `vectordb/parsed/tr/RAN3/{TR}/chunks.json`과 `parse_summary.json`이다.

입력이 없거나 선택한 TR에서 청크가 생성되지 않으면 실패로 종료합니다. 규격별 파일과 전체 요약은 별도로 저장되므로, 실패 후에는 이미 완료된 규격의 산출물과 이전 요약을 함께 확인한 뒤 재실행합니다. 로그 설정은 main 실행에서 수행합니다.

```bash
python3 scripts/tsg/RAN/formal/RAN3/phase-9/tr-parser/01_parse_tr_chunks.py
```

## 관련 문서

- [개요](README.md)
- [파싱](step1_tr_parsing.md)
- [적재](step2_qdrant_loading.md)
- [검증](step3_validation.md)
- [설계 기준](design-spec/tdoc_vectordb_specs%28TR%29.md)
