# 승인 에이전트 질문 작업

`scripts/common/bootstrap/prepare_agent_task.py --kind answer --input <질문파일>
--case-id <새_ID> --output <새_작업팩_폴더>`로 작업 지시문 task.md와 질문 입력·참조 문서 SHA를 기록한 task.json을
만든 뒤 그 지시를 수행합니다. 실제 검색·감사·독립 검토 결과와 최종 본문 해시 기록을 근거로 완료를 기록합니다.
