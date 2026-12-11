# 데이터 수집 범위 선택

각 사용자는 첫 질문·결과에 필요한 자료 종류·규격·Release 또는 회의·기간과 자원 한도를 정한다. WG는 관심 분야이며 실제 다운로드 목록과 구분한다. 현재 자료로 가능한 작업부터 시작하고, 추가 자료는 지원되는 작은 업무 구축을 우선 검토한다. 선택한 자료와 실제 처리 목록을 실행 기록에 남기고, 그 범위에서 KG·Vector DB·검색을 검증한다.

`--build-mode full`의 회의 조건은 회의 문서·TDoc 및 그 파생 산출물에 적용하고, TS·TR·CR·메일은 선택 WG의 해당 자료 유형 전체를 처리한다.

`--build-mode bounded`는 RAN1~5의 선택 TS/TR·TDoc·최종 회의록·CR·이메일을 수집·파싱·적재·검증하며, 선택 조건과 실제 파일 SHA를 함께 고정한다. TS/TR은 각 WG를 `--scope`로 명시하고 `--document WG:종류:규격:Release`로 선택한다. 여러 WG의 TS·TR을 함께 고를 수 있으며 WG·자료 종류·규격마다 Release 한 개를 정한다. 같은 종류와 Release를 사용할 때는 기존 `--data-kind TS` 또는 `--data-kind TR`에 `--spec WG:번호`·`--release N`을 함께 지정한다. `--document`와 `--spec`·`--release`는 별도 선택 방식이다. 선택 TR은 검증한 원문에서 제목·Release 등의 문서 KG와 본문 VDB를 구축한다. 본문 청크에는 기존 파서가 읽는 절 텍스트·표 셀·캡션·수식의 선형 텍스트를 담고, 그림 내용은 원문의 이미지와 대조한다. 영향·WorkItem·결정 판정은 전체 경로의 별도 근거·승인 절차를 따른다.

회의 TDoc는 TS/TR과 별도 실행에서 `--data-kind tdoc`와 번호 범위 또는 정확한 회의 폴더를 명시한다. 같은 번호의 bis·전자회의가 포함될 수 있으므로 `-e`·`_e`·bis를 포함한 실제 폴더 이름을 미리보기에서 확인한다. 다른 회의·규격의 참조 원문은 별도 수집 범위로 정한다.

최종 회의록은 별도 실행에서 `--data-kind meetings`와 회의 조건을 사용한다. 공식 목록 메타데이터와 회의록 결정을 구축하며 TDoc 본문은 별도 선택 자료다. CR은 `--cr-pack WG:Release:공식ZIP_URL`, 이메일은 `--mail-message WG:archive_code:msg_id`를 사용한다. CR 문서·본문과 메일 독립 그래프·본문은 각각 선택 범위의 검사로 확인한다. TS 절 수정·메일 교차 문서 연결·전체 CQ는 필요한 선행 입력을 갖춰 검증한다. TDoc·회의록·CR·이메일은 종류별로 새 소스·데이터와 빈 DB 환경에 구축한다.

신규 전체 구축은 실제 수집 규모를 검토한 뒤 `--build-mode full`로 명시적으로 선택한다. 고정 회의·TDoc·메일의 소량 검증은 임의 기간의 제한 업무 구축과 구분한다. 작은 범위가 지원되지 않을 때에는 범위 축소·기존 자료 활용·필요한 구현을 검토한다. 기존 실행은 저장 범위를 유지해 재개하고, 추가 범위는 별도로 계획한다.

설치 전 `--preview`로 선택 범위·현재 자원을 확인하고 같은 선택의 `--plan`으로 환경과 초기 입력을 준비한다. `--min-free-gb`·`--max-new-gb`·`--min-memory-gb`는 실행의 여유와 사용 증가 한도다. 범위 예시와 새 소스 사본·별도 빈 DB의 준비는 [설치 안내](../../../common/process/internal_install_guide.md#52-실제-업무용-구축-범위를-선택한다)를 따른다.

| 자료 | 구축 경로 | 갱신 경로 |
| --- | --- | --- |
| RAN1~RAN5 선택 TS/TR | bounded 규격 전용 경로의 원문·KG·VDB | 새 규격·Release는 새 소스·데이터와 독립 DB에 구축 |
| RAN1~RAN5 선택 회의 TDoc | bounded 회의 전용 경로의 Phase-0·1·6 | 완료한 TDoc 구축에는 갱신 안내의 전용 회의 추가 실행기 |
| RAN1~RAN5 선택 최종 회의록 | bounded 회의록 경로의 목록 메타데이터·결정 KG·VDB | 추가 회의는 새 소스·데이터와 독립 DB에 구축 |
| RAN1~RAN5 선택 CR 팩 | bounded CR 경로의 WG·Release별 문서·본문 KG·VDB | 추가 팩은 새 소스·데이터와 독립 DB에 구축 |
| RAN1~RAN5 선택 메일 메시지 | bounded 메일 경로의 독립 메일 KG·본문 VDB | 추가 메시지는 새 소스·데이터와 독립 DB에 구축 |
| 전체 경로의 RAN1~RAN5 회의 기고문·회의록 | Phase-0·1·2·6 | 새 회의는 Phase-10 |
| 전체 경로의 TS·CR·TR | Phase-3~9의 자료별 경로 | 판본 갱신은 Phase-11 |
| 이메일 | 이메일 수집·메시지·스레드·연결·벡터 검색 경로 | 공식 회의 경로와 별도로 갱신 |

먼저 [설치 안내](../../../common/process/internal_install_guide.md)의 대표 자료로 소량 구축을 확인하고, 실제 업무 범위를 선택해 별도 빈 DB에 구축한다. 기존 개발 PC의 수집량이나 과거 수집 제외 결정은 새 PC의 완료 상태를 대신하지 않는다.

TSG_RAN의 TR 처리 경로와 WG·자료 종류별 개발 범위는 [구성 안내](../../../common/process/internal_components.md)에서 구분한다. CA 같은 주제는 사용할 자료·WG·판본을 에이전트와 정하고, 새 자료 유형이 필요하면 수집·파싱·스키마·검색·검증을 함께 확장한다. [에이전트 작업 안내](../../../common/process/internal_agent_workflow.md)와 [온톨로지 안내](../../../common/process/internal_ontology_guide.md)를 따른다.

추출·재임베딩은 [추출 정책](extraction_policy.md)과 [재임베딩 정책](reembedding_policy.md)을 적용한다. 수집 범위를 바꾸면 선택 목록·설정·관련 문서와 검증 범위도 함께 갱신한다.
