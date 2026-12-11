# TSG_RAN Phase-5 Step-1: TR Parsing & JSON-LD Generation

## 목적

TSG_RAN study TR 10종의 **문서 수준 메타데이터**(번호·제목·버전·release·status)를 추출하여 JSON-LD 인스턴스(`TechnicalReport`+`Release`)로 변환한다. 절 본문은 본 Step의 대상이 아니다(Phase-9에서 별도 청킹).

## 입력 / 출력

| | 경로 |
|---|---|
| 입력 | `ontology/input/tsg/RAN/formal/TR/TSG_RAN/{trNumber}/` (변환 docx 10종) |
| 출력 | `ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_ontology.jsonld` |
| 스크립트 | `scripts/tsg/RAN/formal/TSG_RAN/phase-5/tr-parser/01_parse_tr_docs.py` → `02_generate_tr_jsonld.py` |

## 처리 절차

1. **01_parse_tr_docs.py** — 각 TR docx의 cover page에서 TR 번호·제목·버전을 추출하고, version major 또는 본문 release 표기로 release/status를 판정한다.
2. **02_generate_tr_jsonld.py** — 추출 결과를 `tdoc:TechnicalReport` + `tdoc:Release` JSON-LD 인스턴스로 직렬화한다(`TARGET_RELEASE` 엣지 포함).

> 주의: 본문 docx 를 고르기 전에 표지 이름(`scripts/tsg/RAN/formal/common/docx_pick.py` 의 `COVER_NAME`)의 파일을 후보에서 뺀다. 표지 이름에도 TR 번호가 들어 있어 이름 · 순서 규칙만으로는 표지가 뽑힐 수 있어서다. 후보가 모두 표지면 그대로 고른다. 같은 폴더에 정리판(이름 끝 `cl`)이 함께 있으면 그 짝인 수정 표시판(이름 끝 `rm`, 변경 추적이 든 판)도 본문 후보에서 뺀다(`docx_pick.prefer_body`). 수정 표시판은 삭제된 글을 `w:del` 로 포함하고 있어 본문으로 읽으면 지운 문장까지 섞이기 때문이다. TR 입력(RAN1~5 · TSG RAN)에서 이런 짝은 RAN1 `38760-1-010_rm/_cl` 하나다. TS 쪽 짝인 RAN3 `38.475-030 rm/cl` 은 `Rel-*` 디렉토리 밖에 있어 TS 파서가 읽지 않는다.

## release / status 판정 (cover-page aware)

- 표지에서 읽은 판본과 Release를 우선하고, 표지에 해당 값이 없으면 파일명에서 읽은 값을 유지한다.
- 표지와 파일명 모두에서 Release를 찾지 못했을 때만 판본의 major로 보완한다(major>0이면 Rel-major, major==0인 초안은 판본만으로 Release를 정하지 않음).
- 38.805만 pre-NR(Rel-14) TR로, 다른 9종(Rel-15~20)과 release 폭이 넓다.

## 산출 검증

- TechnicalReport 인스턴스 = 10 (입력 docx 수와 1:1).
- Release 고유값 = 7 (Rel-14/15/16/17/18/19/20).
- Draft 0건. 10종 모두 승인 판본이고 `trStatus` = Completed 다(38.914 는 20.0.0 판본).

## 알려진 산물

`trTitle`의 38.882("verifiedUE")·38.893("subsetsof") 띄어쓰기 결손은 소스 docx text-run 경계 연결 산물이며 파서 버그가 아니다. Phase-9 임베딩은 `trTitle` 접두부도 포함하므로 검색 입력에 반영된다. 품질 영향의 크기는 별도 측정 대상이다. 상세는 [README](README.md) 핵심 설계 결정 참조.
