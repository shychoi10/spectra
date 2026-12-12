# Work with a Company-Approved Agent

**English** · [한국어](../../../common/process/internal_agent_guide.md)

An approved agent reads evidence retrieved from local Neo4j and Qdrant and writes answers, plans, and reports.
This guide defaults to **the current Claude Code or Codex conversation, opened in VS Code or a similar environment, reading the repository and carrying out the required commands and task-pack instructions**.
The agent uses command tools for installation, construction, and retrieval, and performs judgment, writing, and review in the current conversation.
When a script requires structured judgments, the agent reads the prepared inputs, writes a response file, and continues through the same validation path.
Select an approved CLI only when automatically delegating a whole task or stage-specific judgments to a separate process.
CLI, or Command Line Interface, means running a program from the command line.
An approved CLI in this document is an agent program permitted by the company.
Retrieval embeddings use a registered local model; the default is pinned `BAAI/bge-m3`.
Follow the [embedding guide](internal_embedding_guide.md) to compare models and migrate according to your work.

| What to check now | Where to read |
|---|---|
| Establish the objective and data scope first | [Agent getting-started guide](internal_agent_workflow.md) |
| Locations of agent instructions and skills | Preparation section below |
| Work in the current conversation and inspect results | Execution-path section below |
| Connect the company account for selected automatic delegation | Approved CLI connection section below |
| Check inputs and final results for questions, plans, and reports | [User manual §§4–8](internal_user_manual.md#4-create-the-first-question-file-and-task-pack) |

## Preparation

First prepare the agent's company account, authentication, and tool permissions.
Required tools are file reading, command execution, and source retrieval.
Map tool names in the instructions to tools actually provided by the selected agent.

Approval to use agent tools is separate from Ubuntu administrator and Docker-access permissions.
For OS preparation, group membership, and daemon startup, follow the user/agent responsibilities and Desktop/Engine branches in
[installation guide §2.2](internal_install_guide.md#22-connect-docker).

Before each command or tool call, apply the [resource-checking section of the agent getting-started guide](internal_agent_workflow.md#resource-safe-execution).
Before running DBs, local models, or loading, inspect current services and host/container memory use, then start with small batches.

The distribution provides common execution instructions and two skills in the following locations.
A skill is a document containing procedures and verification criteria for repeated work.

| Agent | Starting instructions | Project skills |
|---|---|---|
| Claude Code | `CLAUDE.md` | `.claude/skills/spectra-answer/`, `.claude/skills/flywheel-cycle/` |
| Codex | `AGENTS.md` | `.agents/skills/spectra-answer/`, `.agents/skills/flywheel-cycle/` |

Other agents, such as OpenCode, can also read the common `AGENTS.md` and capability-specific skills and work through file, command, and retrieval tools.
Verify actual skill loading, tool permissions, and resumption after interruption in that environment.
The built-in CLI runners for optional automatic delegation support Claude Code and Codex;
connect another CLI through the custom runner described below.

Use the paths corresponding to your agent.
Common rules reside in `AGENTS.md`; Claude Code imports them through `@AGENTS.md` in `CLAUDE.md`, while Codex reads them directly.
Skills are generated with identical file contents in both paths and recorded in the manifest, the distribution file list.
The source preparation repository's canonical skills reside in `.claude/skills/`.
When modifying common skills in a selected distribution, keep both paths aligned.
Follow the [Codex instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md),
[Codex skills documentation](https://learn.chatgpt.com/docs/build-skills),
[Claude Code instructions](https://code.claude.com/docs/en/memory), and
[Claude Code skills documentation](https://code.claude.com/docs/en/skills) for how each path is read.

Keep credentials in approved local configuration on the corresponding PC.
Prompts, questions, and retrieval records retain evidence and execution identifiers.

## Execute in the Current Conversation or Through an Approved CLI

A task pack is a directory containing inputs, execution instructions, and reference documents.
After preparing one through the user manual, first ask the current Claude Code or Codex conversation to read and carry out its generated `task.md`.
Choose the second path when separate execution is needed.

| Execution path | How it works |
|---|---|
| Current Claude Code or Codex conversation | Read the generated `task.md` and linked capability rules, then execute with the current conversation's file, command, and retrieval tools |
| Separate approved CLI | Pass an existing `task.md` to the runner, or prepare and execute a new task through `prepare_agent_task.py --run` |

Both paths find evidence and validate results under the same capability rules.
Follow [user manual §5](internal_user_manual.md#5-run-the-task-with-an-approved-agent) for actual handoff commands
and the distinction between executing a new task and an existing task pack.

Inspect a prepared task pack's status with the following command.
Set `TASK_PACK` to the actual directory containing `task.json`.
The query changes no files and calls no agent.

```bash
TASK_PACK='/path/to/your/task-pack'
"$PY" -B scripts/common/bootstrap/prepare_agent_task.py --status "$TASK_PACK"
```

`preparation: prepared` means the inputs and instructions have been prepared.
If executed through `--run`, `execution` separately records the CLI's running, returned, failed, or interrupted state and exit code.
This state is not automatically updated when working directly in the current conversation or passing existing instructions to a CLI,
so inspect the corresponding execution records too.
`inputs_unchanged` is the SHA comparison result for copied inputs and reference rules.
Judge acceptance of the final result through capability-specific deliverable checks and independent content review.

Judgments from the current conversation can also be supplied in the JSON format read by the tools.
JSON expresses inputs and responses through defined fields; it does not imply a separate model connection.

```mermaid
flowchart TD
  A["Agent in the current conversation"] --> B["Prepare local collection, retrieval,<br/>and judgment inputs"]
  B --> C{"Judgment and writing method"}
  C -->|Default| D["Read in the current conversation<br/>and write result files"]
  C -->|Selected automatic delegation| E["Separate approved CLI"]
  D --> F["Input and response validation<br/>and rendering"]
  E --> F
  F --> G["Audit, independent review,<br/>and final result verification"]
```

*The current conversation leads the work, and both judgment paths pass through the same capability-specific validation.*

| Task requiring judgment | How to continue in the current conversation |
|---|---|
| Answers and feature plans | Perform retrieval, writing, and audits according to the task pack and skills. |
| Reports | Read `request.json` and `prompt.txt` prepared by the generator, write `response.json`, and rerun the same command. Follow [manual §8](internal_user_manual.md#8-start-a-report). |
| Answer maintenance and condition diagnosis | Write results in the response format from each stage's `task.json`, then accept and validate them through `--resume --response`. Follow [manual §6.1](internal_user_manual.md#evidence-workflows). |
| Impact and relationship review for full TRs | Submit the authored result and independent review result separately as described below. |

<a id="tr-evidence-packet"></a>

Once evidence for full TRs is prepared, pass the selected `--wg` and `--mode pack` to `prepare_tr_mappings.py`.
In the current conversation, write `claims.json` according to `author-task.md`, then use `--mode build` for the same WG
to validate the authored result and refresh the hash-bound `review-task.md`.
If a separate runner has not been selected, it stops at `독립 검토 결과 대기` (waiting for the independent review).
Perform an independent review in a separate session without the authoring context, save `review.json` in the same evidence-pack directory,
and resume construction with the same scope.
Checks cover source quotations, exhaustive-review scope, WorkItem keys, author/reviewer hashes, and per-row acceptance.
Use the approved JSON connection when selecting automatic authoring and review calls.
For pending judgments, write the corresponding result file and resume.
Changes to inputs, code, or source text start a new review; accepted responses are retained.
Follow the agent getting-started guide for additional data or WG changes.

## Connect an Approved CLI

This section applies **when separate automatic delegation is selected**.
Install the CLI and authenticate with the company account according to [installation guide §4.3](internal_install_guide.md#43-%EC%8A%B9%EC%9D%B8-cli%EB%A5%BC-%EC%A4%80%EB%B9%84%ED%95%9C%EB%8B%A4).
Run the following command **after preparing the current execution-source directory and the absolute installation-venv path `$PY`**
through the installation and usage guides.
Retain the same absolute `$PY` after moving to a small-verification results directory.

```bash
SPECTRA_AGENT_RUNNER_CONFIG="$PWD/scripts/common/bootstrap/config/approved_agent_claude_json.json" \
  "$PY" -B scripts/common/bootstrap/doctor.py --agent-only --probe-agent
```

**Check results:** `--probe-agent` checks the actual CLI's readiness response; working tool permissions are checked in the corresponding task.
Inspect the output connection result and exit code. On failure, follow the [connection-recovery guide](internal_install_guide.md#agent-connection-recovery).
The execution examples here use a company-authenticated Claude Code CLI and the Claude configuration below.

| Configuration | Where it is used |
|---|---|
| `approved_agent_claude_json.json` | JSON-response connection used through `SPECTRA_AGENT_RUNNER_CONFIG` for automatic TR authoring and review, explicit `SPECTRA_REPORT_AGENT_MODE=cli` for reports, and `--runner-config` for maintenance and condition diagnosis |
| `approved_agent_claude_task.json` | Task-pack `--runner-config`: execution delegating an entire answering, planning, or reporting task to a separate CLI |

Choose the configuration matching the call's purpose.
`prepare_agent_task.py --run` creates a new task pack and executes it; use a **task configuration** with the built-in runner.
A JSON configuration or duplicate mode specification stops with an error before creating a task pack.
If the CLI failed and left only the task pack, continue by passing its existing `task.md` according to the manual.

Use `--agent codex` to delegate full TR judgments automatically to Codex during a working build.
Specify `approved_agent_codex_json.json` for tools receiving JSON responses,
and `approved_agent_codex_task.json` as the task pack's `--runner-config` when delegating the whole task.
In the current conversation, follow `AGENTS.md` and `.agents/skills/`.
The Codex adapter uses company CLI/project configuration and the working root and receives the final response through `--output-last-message`.
Follow the [Codex documentation](https://learn.chatgpt.com/docs/non-interactive-mode) for non-interactive execution.

## Organization-Specific CLI Configuration

MCP connects agents to external tools; hooks are automatic procedures executed before or after particular actions.
The supplied Claude adapter clears the MCP-server list and disables hooks during non-interactive execution,
and requests the file, command, and web tools required by task mode together with the Agent tool for independent review.
When invoking the CLI from a current Claude Code conversation, it separates the child process's session-identification environment.
If your organization requires MCP, hooks, or tool policies, use an approved CLI configuration preserving those requirements
and verify its connection and capabilities.

A company CLI accepting instructions on standard input can use the following local runner configuration.
Follow the internal approved-CLI documentation for executable and arguments and prepare authentication through that CLI's account configuration.

```json
{"argv": ["approved-agent-cli", "APPROVED_STDIN_ARGUMENT"]}
```

Pass this file as the task pack's `--runner-config`.
The runner executes the program and arguments in `argv` without shell interpretation.
It supplies `task.md` on standard input from the repository root and returns the CLI's exit code unchanged.

When connecting to JSON calls inside a generator, also satisfy the response format and fields required by that generator.

## Stage Review for Version Maintenance and Condition Diagnosis

The common runner in [user manual §6.1](internal_user_manual.md#evidence-workflows) prepares the next judgment input for maintenance or condition diagnosis.
It validates responses written by the current conversation stage by stage,
then uses validated results to continue with subsequent stages and candidate generation.
For separate automatic delegation, specify the **JSON configuration** from the table above through `--runner-config` on the initial run.
Task configurations delegate the whole task.
Assign answer-blind reference writing or independent fresh writing to an agent in a fresh context receiving only that stage's input.
Follow [manual §6.1](internal_user_manual.md#evidence-workflows) for fresh-context preparation and waiting conditions.

A source packet is an input grouping the source body used for this judgment with identifiers such as document, version, and location.
Before execution, define the documents, versions, locations, and question scope to include.
Condition diagnosis also takes an upper limit on the Unicode character count of additional source text.
For CLI automatic delegation, you can specify a call limit (`--max-calls`) and per-call timeout (`--timeout`).
Handle question, source, and answer context within the organization's approved model, account, and transfer scope.

Inputs, responses, execution identifiers, and hashes for each stage are retained in the workflow directory's `calls/` and `receipt.json`.
You can check input validation first with `--validate-only`.
Continue a response wait for the same revision in the same directory through `--resume --response`;
use a new directory and case for a new revision with changed inputs, source text, or code.
Record validated-stage counts separately from actual calls to a separate CLI.

Reviewed candidates pass through the original answer/planning audits and independent review,
then connect to final hash recording through `--evidence-workflow`.
Final hash recording binds the reviewed execution records and final body through hashes.
Because input JSON and call records contain retrieved source text and working results, retain them in protected personal backups;
apply the existing [Git selection check](internal_components.md) when sharing source changes.

## Checks After Use

Perform the first capability in the current conversation and verify actual retrieval, deliverables, inspections, and independent review.
If automatic delegation was selected, also verify the separate CLI's connection result.
Compare completion conditions in the capability manual and the [distribution readiness guide](internal_deployment_readiness.md), then continue to the next task.
