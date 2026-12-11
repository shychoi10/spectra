# Local question cases

**English** · [한국어](../../../../capability/answer/cases/README.md)

## New questions and retrieval records

Prepare a task pack with `prepare_agent_task.py --kind answer`. The approved agent creates the case by following the [agent setup guide](../../../common/process/internal_agent_guide.md) and the answer rules. Use a new ID for each question and use it to connect the originals, answer, audit result, and retrieval evidence. Each PC prepares cases from its own downloaded originals and questions. `retrieval_log.json` is the **retrieval record**. Store it with the body file referred to by `bodies_ref`. The logging tool puts the body SHA-256 and run identifier in the filename and links it from the retrieval record.

<a id="답변-재생성과-반례-보존"></a>
## Regenerate an answer and preserve counterexamples

Follow the regeneration procedure in the [answer rules, section 0.11 and Rule 35](../../../reference/scripts/capability/answer/answer_pipeline/system_prompt.md). Use the reported issues to plan fresh searches rather than editing the existing answer. Create the retrieval record, claim evidence, answer, and audit results in a new run.

Before regenerating, move the old answer out of the active case into a Git-ignored run directory under `logs/`. During the independent rewrite, leave the old answer unopened and keep it out of the inputs. Preserve the previous retrieval record and fetched bodies with the old answer's path and hash, separate from records of the new run. Use the logging tool's regeneration procedure to record the reason, probes you reran, and the new body hash.

If the defect is useful as a gate counterexample, keep it as a separate regression-test input after regeneration. Record how to reproduce the defect, what the check should report, and why the test is worth keeping. Store material that contains original sources or personal questions in a local Git-ignored location. The active answer points to the new result. Retired answers stay outside the case without a separate restored-filename convention. Follow the [record-keeping standard](../../../common/standards/record_keeping_standard.md) for retention and cleanup.
