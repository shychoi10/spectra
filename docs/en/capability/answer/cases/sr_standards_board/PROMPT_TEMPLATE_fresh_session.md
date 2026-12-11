# Run a question with an approved agent

**English** · [한국어](../../../../../capability/answer/cases/sr_standards_board/PROMPT_TEMPLATE_fresh_session.md)

Run `scripts/common/bootstrap/prepare_agent_task.py --kind answer --input <question-file>
--case-id <new-id> --output <new-task-pack-directory>` to create the instruction file `task.md` and `task.json`, which records hashes of the question input and reference documents. Then follow the instructions. Record completion against the actual search, audit, and independent review results and the hash of the final answer body.
