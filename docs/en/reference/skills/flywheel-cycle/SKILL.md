---
name: flywheel-cycle
description: Run one improvement cycle after external feedback on an answer. Confirm the defects, diagnose their causes, improve the system, regenerate the answer, run automated audits, commission an independent derivation, check for regressions, align documentation, obtain external review, and update the lessons repository. The goal is to prevent the same class of defect in the next answer.
---

# /flywheel-cycle

**English** · [한국어](../../../../../.claude/skills/flywheel-cycle/SKILL.md)

Find **why** the reported defects occurred. Fix the relevant doctrine, gates, retrieval tools,
or data, then record what you learned so the next answer avoids the same class of defect.
To regenerate just one answer, follow the regeneration section of `/spectra-answer`.

| Subject | Canonical reference |
|---|---|
| Stage outputs, tools, eight change areas, and alignment targets | `docs/capability/answer/flywheel/process/flywheel-process.md` §2 and §3 |
| Lessons repository (defect classes R, patterns P, fix recipes FR, and cycle statistics) | `taxonomy.yaml`, `patterns.yaml`, `fix_recipes.yaml`, `antipatterns.yaml`, and `stats.yaml` under `docs/capability/answer/flywheel/lessons/` |
| Mapping between Rule and R identifiers | `docs/capability/answer/flywheel/lessons/rule_registry.yaml` |
| Answer-writing rules | `scripts/capability/answer/answer_pipeline/system_prompt.md` §0 |
| Where to record a cycle | `docs/capability/answer/flywheel/cycles/cycle-{NN}-{슬러그}-{날짜}/` (cycle number, slug, date) |

If this guide and a canonical reference disagree, follow that reference and correct the guide.

For Python examples, set `$PY` to the absolute path of the installed interpreter recorded in the
task pack. See [the user manual, §2](../../../common/process/internal_user_manual.md#2-check-your-installation-and-build-scope)
for setup.

## Usage

```
/flywheel-cycle <지적 문서 또는 메시지> [대상 케이스 디렉토리 …]
```

Pass the feedback document or message first, followed by the relevant case directories if known.

## Operating boundaries

- **Fix the underlying defect, not just the wording of the answer** (AGENTS.md §0.0). Before acting,
  classify each proposed change as (a) wording, (b) definition or format, or (c) new measurement.
  Stop if the plan only changes the wording. When you fix a defect, name its class and run the
  same checks wherever else it can occur.
- Follow [AGENTS.md §3.1](../../AGENTS.md) for delegated technical decisions and required
  verification. For semantic changes, check evidence and impact against the relevant canonical
  reference, then verify the affected contract, implementation, and outputs together.
- When you change a rule, pair it with a gate that enforces the new rule (AGENTS.md §0.0).
  The goal is effective enforcement, not more gates. Do not make a gate tailored to one answer.
- Follow AGENTS.md §1.2 for model calls and embedding. Use a local model registered in
  `scripts/common/common/embedding_registry.py`, with the pinned `BAAI/bge-m3` as default.
  Before switching models, use the [embedding guide](../../../common/process/internal_embedding_guide.md)
  to check the profile, files, and separate collection. Apply the same model, revision, and
  profile-specific processing rules to both source text and questions. The approved agent makes
  the final judgment.

## Procedure

Stage numbering follows §2 of `flywheel-process.md`. See the correspondingly numbered entries
in §3 for detailed stage outputs.

### ① Confirm the defect list

1. Read the feedback and separate the defects. For each one, record **where it occurs, what
   is wrong, and why** in one line.
2. Create a cycle directory and place the original feedback and defect list in
   `defect-fix-log.md`. Use the number after the last cycle in `stats.yaml`.
3. Report the defect list to the user and incorporate any corrections and new evidence.

### ② Diagnose the root cause

1. Consult the lessons repository first. Check `taxonomy.yaml` for the same class and
   `patterns.yaml` for the same symptom. If present, start by asking why the previous fix
   did not prevent this instance.
2. For every defect, perform α (diagnose the current state) followed by γ (analyze the cause),
   as in process §3②. Measure the current state with a full scan rather than filling gaps by
   inference.
3. Identify the affected layer. L1 is code, L2 is the fields retrieval passes to synthesis,
   L3 is doctrine, L4 is prepared data, and L5 is the knowledge graph.
4. Assign an existing R class or record a candidate for a new class if none fits. Confirm
   new classes in ⑨.

**Check.** Every defect has a layer and class, and each symptom and its cause are described
in separate statements.

### ③ Improve the system layer

1. Look for a fix recipe for the same class in `fix_recipes.yaml`.
2. Decide which of the eight areas to change (process §3③): ontology TTL, SHACL, domain vocabulary,
   Feature catalog, doctrine, retrieval code, question-specific cross-WG configuration, or the
   Qdrant/Neo4j data layer.
3. Report the scope and reasons to the user. Make technical decisions within the delegation
   defined in AGENTS.md §3.1.
4. Do both β (fix the observed problem) and δ (prevent recurrence with a checker, gate, or
   self-check). β alone is a one-off fix.

### ④ Regenerate the answer

- **Case answers** (`docs/capability/answer/cases/…`). Regenerate using the `/spectra-answer`
  procedure. Do not patch the previous answer by hand (Rule 35). Use feedback items as new probes.
- **Local case regression comparison.** Preserve the immediately preceding answer outside
  the case at `logs/capability/answer/flywheel/<사이클ID>/previous/`, substituting the cycle
  ID. Do not open it during regeneration. After regenerating and reviewing the answer, put
  a copy in that run's `current/` directory for comparison. In the original case, still
  write the evidence ledger, audit the answer, and record its final path and hash.
- **Benchmark answers** (`docs/capability/answer/evaluation/answers/`). Use this route only
  if you maintain separate development evaluation data. Write to a new directory
  `spectra_v{N}_{라벨}/`, substituting the version and label. The default is the local case
  comparison above. For a benchmark, retain the previous directory as the baseline for ⑥a.
- Regeneration follows the scope set in ③. If it changes, tell the user why and what is affected.
  Follow AGENTS.md §1.2 for authority to invoke a model.
- Apply this cycle's new rules and gates to the regenerated answer and verify that they took
  effect in ⑤.

### ⑤ Run automated audits

```
"$PY" -B scripts/common/data-integrity/run_all_integrity_checks.py --strict
"$PY" -B scripts/capability/answer/answer_pipeline/audit_answer.py --all
"$PY" -B scripts/capability/answer/answer_pipeline/test_retrieve.py
```

- Run the four Stage 7 commands in `/spectra-answer` against the regenerated answer as well.
- Every command must exit 0. Preserve the actual output as evidence in the cycle directory.
- The checks each runner invokes are the canonical set. Do not document a fixed tool count here.
- A passed gate means it did not detect a defect. It does not prove the answer correct.

### ⑥ Commission an independent derivation

Follow process §3⑥. The main steps are:

1. Ask an independent reviewer to derive the verdict and key quantities from scratch. Supply
   only the question and standards text (see the completion criteria in system_prompt §0.8).
   If there is no subagent tool, open a separate new company-approved conversation. If you cannot
   arrange an independent reviewer, record that review is pending.
2. Keep a verdict that agrees. Treat disagreement as counterevidence and return to ②. If
   the decisive quantity cannot be found, record that there is insufficient evidence to decide.
3. In `v{X}-evaluation.md`, rate the answer on six axes (accuracy, scope, citation integrity,
   hallucination, inter-document connections, and lifecycle). Grade each defect as
   fully resolved, partly resolved, disclosed as a limitation, or unresolved.
4. State at the head of the evaluation that it is self-evaluation by the same system, rather
   than ground truth.

### ⑥a Check for regressions

```
"$PY" -B scripts/capability/answer/answer_pipeline/evaluate_evolution.py \
    --prev-dir <직전 답변 디렉토리> --curr-dir <이번 답변 디렉토리> \
    --output <사이클 디렉토리>/evolution-validation.md --strict
```

- The default regression patterns are in `docs/capability/answer/standards/answer_regression_patterns.yaml`.
- For local cases, set `--prev-dir` and `--curr-dir` to the comparison folders from ④. Put
  only answer text in those folders and align the file names for the same question. Differentiate
  multiple cases, for example by case ID. The tool pairs files by the same `q<N>` prefix or
  file name. Check how many pairs were actually compared.
- Stop the cycle on any regression. Do not proceed to ⑦.
- These metrics are proxies, not proof of quality. They do not replace external review in ⑧.

### ⑦ Align the related documents

1. For every area changed in ③, update all alignment targets specified in the table in process
   §3⑦. Without this step the change remains a one-off fix.
2. If doctrine changed, record it in the lessons repository even if no new gate was added.
   Use a new ID for a new class. For a refinement, attach `refined_in` to its existing entry.
3. Show the user the list of updates.

### ⑧ Obtain external review

- The user sends the regenerated answer and cycle results to a standards engineer.
  Claude only prepares the package: the answer, a resolution table by defect, and any remaining
  limitations.
- When new feedback arrives, start the next cycle at ①.

### ⑨ Update the lessons repository

1. In `taxonomy.yaml`, confirm a new candidate class from ② and give it an R ID, or add
   `refined_in` to an existing class.
2. Write the symptom pattern in `patterns.yaml` and the fix recipe in `fix_recipes.yaml`.
   Record ineffective fixes in `antipatterns.yaml`.
3. In `rule_registry.yaml`, update the mapping to the R identifier for added or changed Rules.
4. In `stats.yaml`, add the cycle number, date, triggering case, any new R/P/FR IDs, and
   cycle directory.
5. Record completed and pending items, verification evidence, and where to resume in the
   cycle record (AGENTS.md §3.7). If the active agent has a separate memory facility, link
   the same status there.

## Progress reports and external handoff

Report the defect list from ①, the changes and reasons from ③, any regeneration scope change
in ④, and the list of aligned documents from ⑦. Technical decisions follow AGENTS.md §3.1
and model calls follow §1.2. The user handles external distribution in ⑧.
Complete diagnosis, measurement, regeneration, audits, independent derivation, and lesson
recording, and report the actual results.

## Roles of automated checks and independent review

- Automated audits and regression checks enforce implemented conditions. Find new defect
  classes through source comparison, counterexamples, independent review, and external review,
  then incorporate them into the checks.
- The assessment in ⑥ is still produced by the same system. A separate agent's derivation
  reduces shared bias but does not eliminate it.
- Read `stats.yaml` for the accumulated cycle history. Do not put a cycle count in this guide.
