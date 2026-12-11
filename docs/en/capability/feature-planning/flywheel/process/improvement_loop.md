# Improvement loop: Turn feedback into rules and gates

**English** · [한국어](../../../../../capability/feature-planning/flywheel/process/improvement_loop.md)

> See the [full procedure and output contracts](../../steps/process.md), the [glossary](../../steps/glossary.md), and the [machine-readable contract](../../../../../capability/feature-planning/steps/layer_axis_map.yaml).

## Purpose

This procedure reproduces reported problems and turns the findings into rules and checks that prevent the same kind of defect. Verify problems such as misinterpreted specifications, missing implementation prerequisites, and unsupported claims against the case, then improve the affected step and its checks together.

The loop has three jobs.

- Put feedback into a **reproducible form** so you can tell whether a fix worked.
- **Identify the conditions shared across the defect category** so the fix and check also work on other cases under those conditions.
- **Define a machine-checkable condition** for each rule and add it to a gate that runs on future cases.

### Where feedback comes from

The source of feedback often points to a different failure mode and a different way to reproduce it. Record the source to choose the right reproduction method, not to assign weight to the feedback.

| Source | Typical concern | How to reproduce it |
|---|---|---|
| Standards engineer | Clause interpretation, normative citation, or release coverage | Retrieve the same clause again and compare it with the claim |
| Layer owner | Whether a section stands alone, prerequisites for implementation, or exchanged data | Read the section on its own and see whether there is enough information to start |
| Self-audit | Missing evidence, ledger discrepancies, or claims stronger than the evidence | Trace claims to and from the ledger and examine the closing statements |
| Gate | Violation of a structural contract | Rerun the gate and check for the same verdict |

When several sources flag the same sentence, compare reproduction conditions and root causes first. Group reports of the same cause. Separate cycles for distinct causes or contract violations, regardless of where the feedback came from.

## Three principles

A cycle is ready to close only when all three principles hold, even if every procedural step has run.

### 1. Fix the category of defect

After correcting the reported sentence, classify its cause and apply the check to other cases under the same conditions. A fix is complete once the rule that prevents the defect and its regression check are both in place.

- **Define the category.** Go beyond “the clause citation on this axis is wrong” to “a missing axis was described using evidence from a neighboring axis.” Naming the category lets the next cycle recognize the same problem.
- **Fix the rule that governs the category.** Change the relevant step document or machine-readable contract, rather than addressing only the case.
- **Use independent blind reproduction.** Give a separate agent the revised rules and the same input. The defect must not recur.
- **Avoid teaching to the test.** A gate keyed to strings or axis names from one case will only work for that case. Check the contract, including field presence, permitted values, or relationships, without encoding the case itself.

Ask whether the change would prevent the same defect in a case that has not been created yet. If it would not, the change is still a case-level fix.

### 2. Pair each authoring rule with an enforcement gate

Add the rule to both the documentation and the gate. State what the gate tests and what constitutes failure so the next case applies the rule consistently.

- **One new rule has a prose statement and a machine check.** Apply both in the same cycle. Updating the document alone does not close the work.
- **Rewrite rules that cannot be checked.** “Describe it adequately” does not produce a test. “Each axis section has an explicit verdict” does.
- **Required checks must stop execution on failure.** In this procedure a recurrence check is `blocking`. An `advisory` warning does not meet the completion requirement. Keep a rule open until its stop condition is implemented.
- **Show that the gate catches the defect.** Run it on defective input and observe FAIL. A gate tested only on passing inputs may be doing nothing.

### 3. Apply improvements going forward

Preserve past outputs along with the inputs and rules under which they were created. If you evaluate them with a new gate, keep a separate review record that identifies the date and conditions. For active outputs in `cases/`, correct the input and regenerate using the [track README's editing procedure](../../README.md#4-case-artifacts). Keep the exact pre-regeneration files in a local backup.

- **Keep past cases as written.** Rebuilding them under today's rules would lose what was known at the time.
- **Apply the existing decision.** A prior FAIL discovered under new rules is a record for this process, not a new question about redoing the old case.
- **Check whether the gate regresses.** Determine whether a case that passed before now fails because of a false positive in the gate. Correct the gate if so. If the failure is real, record it.
- **Close with a short record.** State which cases produced which verdicts and how many.

Keeping corrections forward-looking avoids rebuilding the entire backlog each time a gate is added. That keeps it practical to add new coverage.

## Cycle steps

Each step defines an output and what needs to be present before work moves on.

### Step 1 — Receive the feedback

Record the feedback in its original wording. A summary can obscure the specific point the reviewer raised.

- **Output** — Original feedback, reviewer role (standards engineer, layer owner, self-audit, or gate), case, and affected location (axis, section, or claim).
- **Before continuing** — Identify the affected output and sentence. Without a target you cannot reproduce the report.
- Reproduce the problem before attempting to dispute it.
- Separate unrelated feedback received together. Each cycle handles one defect category.

### Step 2 — Reproduce the problem

Find out whether the same input produces the same defect.

- **Output** — Reproduction steps and result, including an explicit result if reproduction failed.
- **Before continuing** — Record the input, environment, and result. If the problem did not recur, record the scope tested, missing inputs or prerequisites, and any available evidence about the cause. Keep any follow-up open. An unreproduced report is not a completed fix.
- **Reproduce independently.** Reading the output and agreeing it looks wrong is not reproduction. Derive it again from the same input and check whether the defect recurs.
- Preserve the test input for blind reproduction at Step 7.

### Step 3 — Define the defect category

Name and define the class of failure.

- **Output** — The category name, the conditions that define it, and other ways it can appear.
- **Before continuing** — Describe a problem that **could also occur in a future case**. A definition tied to one axis, spec, or string still describes a particular instance or family of examples.
- Look up the category before naming it. Duplicate category names split the corresponding rules.
- Define the boundary. State what falls outside the category so the gate does not flag it.

#### Choose a level that can be tested

A description determines how far the fix will reach. Move from the specific instance to a category that can be checked, without generalizing away the conditions.

| Level | Description | What a fix at this level does |
|---|---|---|
| Instance | A sentence in one case | Fixes that sentence |
| Type | A mistake that repeats on one axis and specification | Leaves the same mistake on another axis |
| Category | The conditions that produce the defect | Gives a gate a testable condition |
| Principle | “Do not make claims without evidence” | Gives too little detail to implement a test |

**A category yields a direct test.** The description must say what counts as a violation and under what conditions. If it does not, it is either too close to one type of example or too broad to enforce.

<a id="이름은-뿌리의-폭으로-적습니다-fp-r24"></a>
#### Name the category for the full scope of its cause (FP-R24)

A category definition can be broad enough while **its name remains tied to the first observed case**. That can make the check too narrow. Suppose a verdict calculated at one level masks missing evidence for individual declared items. Naming the category “an item with zero evidence was reported as retrieved” could miss a case where evidence was retrieved only from a different collection type. Use the name to identify the shared cause and review the other ways it can appear.

Record four items when registering the category.

1. **One sentence stating the root cause** — Say what masks what. Leave out vocabulary specific to the example that triggered the change, such as its axis, specification, or exact form of missing evidence.
2. **Possible and observed manifestations** — Distinguish actual cases from cases that are logically possible under the same cause. Treat an unobserved possibility as a hypothesis, not a measurement.
3. **Scope of the name** — Cover the root cause and its boundaries, rather than one manifestation.
4. **Checks by manifestation** — Add the checks each manifestation requires, and reuse the implementation of a shared predicate. This avoids maintaining divergent copies.

Add a newly observed manifestation to an existing category if it has the same cause. Rename the category if necessary to reflect that cause and update the descriptions and check rows together.

### Step 4 — Revise the rule

Write the rule that prevents the category of defect.

- **Output** — A revised step document or machine-readable contract containing a testable rule.
- **Before continuing** — The rule must tell you what constitutes FAIL. A suggestion such as “where possible, do this” cannot be a gate.
- Put the rule in the step document where it applies. This guide describes the process so the active session can read rules at the point of use.
- Check for conflicts with existing rules. If they conflict, correct the existing rule instead of adding a competing one.

### Step 5 — Implement the gate

Turn the rule into a machine check.

- **Output** — A new check in a gate under `scripts/capability/feature-planning/`. The canonical inventory is the **table in §4 of the [full procedure](../../steps/process.md)**. A separate copy would get out of date as gates change. Gates cover an individual case, a documentation tree, or the lesson store. All use **exit 0 = PASS**.
- **Before continuing** — Confirm FAIL on defective input and PASS on correct input. Both results are required.
- Check field presence, allowed values, relationships between sets, and matching counts. The contract is the test target, not a case's literal strings.
- Assign the check according to what it verifies. Coverage checks axis verdicts and section structure. Boundary checks evidence origin and corpus scope. WI binding checks belong in `wi_binding`.
- **Record a new verdict row by name in the gate's history.** Counts can be derived from source, but the reason a row was added cannot.
- **Make count breakdowns add up to the full population.** If you report the rows traced and not traced, include any rows outside those groups as a named remainder. Include the population size so readers can check the sum.
- **Report unresolved items separately in counting tools.** Claim a complete count only when the remainder is zero. Otherwise a partial count looks identical to an exhaustive one.

#### Forms a check can take

A rule must fit at least one of the four forms below. If it does not, revise the rule at Step 4.

| Form | What it tests | Example |
|---|---|---|
| Presence | A field, section, or marker exists | “Every axis section has a verdict.” |
| Domain | A value is in the allowed set | “A verdict is one of the declared values.” |
| Correspondence | The sets recorded in two places match | “Each claim in the body has a corresponding ledger row.” |
| Conditional requirement | A implies that B must be present | “A missing verdict includes evidence that the data is missing.” |

“Adequate” and “appropriate” still need a testable definition.

### Step 6 — Check for regressions

Run the new gate on existing cases and review its results.

- **Output** — Per-case verdicts and a determination for each new FAIL, separating real violations from false positives.
- **Before continuing** — Classify each new FAIL. An unexplained failure makes the gate unreliable in the next cycle.
- **Fix the gate when it gives a false positive.** Leave the case intact.
- **Record real violations.** Under Principle 3, preserve the historical case and record the violation and the rule applied to it.

#### Classifying FAIL results

| Observation | Verdict | Action |
|---|---|---|
| The case has the defect targeted by the new rule | Real violation | Record the finding and preserve the case |
| The case meets the rule but uses different formatting | False positive | Change the gate to check the contract rather than the format |
| The field is not applicable to that case | Not applicable | Add the applicability condition and return SKIP rather than FAIL |
| The gate flags something unrelated to the rule | Gate defect | Narrow the predicate to the category definition |

If unrelated cases count as FAIL instead of SKIP, the regression tally cannot be trusted.

### Step 7 — Run blind reproduction

Confirm the fix independently.

- **Output** — A separate agent's derivation and a record of whether the original defect recurred.
- **Before continuing** — Give a separate agent **only the revised rules** and the Step 2 input. The original defect must not recur.
- Keep the defect description and expected answer out of the agent's input. Otherwise the agent might avoid the stated problem without correctly applying the rule.
- Review the case again in your own session as a separate check. Independent reproduction requires a different agent that has not seen the earlier conclusion or defect description.
- If the defect recurs, return to Step 3. Recheck the category or whether the rule covers it.
- **If the independent derivation disagrees with the record, establish which is wrong first.** The original output could be wrong, the new derivation could be wrong, or the rule may lack enough detail. If the output and gate are correct but the prose rule is too broad, changing the output would make it conform to the wrong rule. Use the predicate the gate actually measures, its code, and its history. Correct the rule document if it omitted a condition.
- **List the enforcing verdict row next to each decision rule in a table.** If the rule is defined separately in code and prose, code can become narrower while the prose says less without being visibly false. Reread the table whenever narrowing its gate predicate. In FP-R23, every gate exited 0. Comparing the independent derivation with the recorded result identified a condition missing from the written rule.

### Step 8 — Record and close

- **Output** — Category name, location of the revised rule, added check, regression verdict summary, and blind reproduction result.
- **Before closing** — Identify anything unresolved and leave the cycle open until it is resolved.
- Keep the record concise and cover every required field below.
- Describe unresolved work as unresolved. Future readers can mistake “mostly fixed” for a completed item.
- Record whether the cycle went back to Step 3 or Step 7. Where a retry was needed can help the next cycle.
- **When adding a gate, reread the repository's descriptions of itself.** They include assertions of absence such as “this check doesn't exist,” measured counts, and update markers such as `last_updated`. Each can become outdated when a check is added. The store gate enforces matches only for rows with `status: enforced`. Check `unmapped` entries in `rule_registry.yaml`, missing `enforcement.action` entries in `fix_recipes.yaml`, category descriptions in `taxonomy.yaml` that say no enforcement exists, and the gate's history. These locations catch absence claims, not stale counts or update markers, because counts and dates do not use the same phrasing. To verify an update marker, use evidence of a content change. File modification time is not that evidence. If content cannot establish a verdict, state why it remains unverified.
- **Keep measured counts in one place.** If the same number is printed in several places, stale copies can survive a correction. Keep counts derived from the gate source in `cumulative.gate_rows` in `stats.yaml`. Treat prose as a description of that declaration. The enforcement point is `contract.figures_current` in `check_feature_flywheel_store.py`. A missing declaration is FAIL, not agreement.
- **Include the condition that would invalidate a claim of absence.** Name the candidate verdict row so the next cycle can check whether it now exists. Without that condition, a future plan can list a check that has already been implemented.

## Cycle record format

Keep what the next cycle needs to recreate the input and understand the reason for the change. Include each required item without repeating the same explanation.

| Item | What to record | What is lost if it is empty |
|---|---|---|
| Category | Name and one-line definition | What the cycle prevented |
| Trigger | Source of the feedback and target location | How to recreate the input |
| Rule | Revised document and section | Where to find the rule |
| Check | Added check and its gate | What the gate verifies |
| Regression | Per-case verdict summary and any false positives | Whether the next cycle can rely on the gate |
| Blind reproduction | Result and scope of the reproducer's input | Evidence the fix worked |
| Open items | What remains and why | A report could be read as complete when it is not |

Keep dates and cycle numbers in the history rather than repeating them in the body of the record.

## Relationship to the question-answering flywheel

This track has **its own improvement process and records** under [`flywheel/`](../README.md). Its defect categories, audit tools, cycle records, and statistics are independent of the [question-answering track](../../../answer/flywheel/README.md). Both tracks reproduce feedback, classify causes, change rules and checks, verify regressions, and reproduce independently.

The tracks use different output contracts. Question answering produces one answer to one question, enforced by `audit_answer.py` blocking tokens. This track produces one planning package across layers from a feature keyword, enforced by the exit codes of the applicable gates. The contracts can fail in different ways. Shared numbering would make it harder to see which track and layer regressed.

| | Question-answering track | Feature planning track |
|---|---|---|
| Defect category | `R{n}` | `FP-R{n}` |
| Pattern, recipe, antipattern | `P-`, `FR-`, `AP-` | `FP-P-`, `FP-FR-`, `FP-AP-` |
| Cycle | `cycle-{2자리}` | `fp-cycle-{2자리}` |
| Store | `answer/flywheel/lessons/` | [`../lessons/`](../lessons/README.md) |
| Enforcement | `audit_answer.py` blocking tokens | Exit codes from gates under `scripts/capability/feature-planning/` |

Keep the following boundaries.

- **Use each track's own IDs.** Register defects separately even if the two tracks use the same name, and link them only through `cross_track_reference` in [`../lessons/taxonomy.yaml`](../../../../../capability/feature-planning/flywheel/lessons/taxonomy.yaml). A borrowed ID can lose its target when the other track retires the rule.
- **Use the feature planning registry for feature planning fields.** Track-specific information about which tree or output a rule covers belongs in [`../lessons/rule_registry.yaml`](../../../../../capability/feature-planning/flywheel/lessons/rule_registry.yaml), not in fields added to the answer track's schema. Follow AGENTS.md §3.1 to decide and verify technical contract changes.
- **Enforce shared rules where they apply in each track.** AGENTS.md §0 is the authority on cross-track rules such as evidence attribution, overclaiming, and hand-patching. Use this track's categories to describe how those rules break in feature planning outputs without redefining the rules themselves.
- **Use this guide's eight steps for this track.** The answer track has nine steps because its output contract is different. The two sequences do not have to match.

## What this loop does not do

- **Judge an individual case's quality.** The checks in [Step 5: Synthesis](../../steps/step_5_synthesis.md) do that. This loop works on preventing repeat defects.
- **Evaluate feedback at intake.** Use reproduction in Step 2 to determine whether the report is valid. Screening it out sooner can discard a reproducible problem.
- **Centralize all rules in this guide.** Record each rule in the step document where it applies so the active session reads it.
- **Rewrite historical outputs.** Principle 3 keeps past outputs intact.
- **Run gates on behalf of a case.** Gates run where the case is produced. This loop defines what the gate checks.
- **Rank conflicting rules.** Fix conflicting rules so they agree on the condition. Needing an order of precedence can signal that two rules cover the same condition differently.

## Failure and boundary conditions

- **Define the category before adding a gate.** Skipping Step 3 can leave a check tuned to just one case.
- **Pair documentation changes with a gate.** Principle 2 keeps the rule enforceable on later cases.
- **Require independent reproduction before closing.** Repeating Step 7 in the same session cannot distinguish rule enforcement from contextual knowledge.
- **Keep historical FAIL results out of the current work queue.** Classify the regression and close according to Principle 3.
- **Fix false positives in the gate.** Changing a correct case to satisfy a wrong gate makes the error an enforced rule.
- **Handle one category per cycle.** Otherwise you cannot tell which rule prevented which defect.
- **Close fixes only with reproduction evidence.** If Step 2 could not reproduce a report, record that outcome without calling it a fix.
- **Use blocking checks for completion conditions.** Keep the rule open until failure stops execution.
- **Keep this track's fields out of the answer registry.** If a change to the contract is needed, decide and verify it under AGENTS.md §3.1, including evidence, impact, and regression checks.
- **Leave rules in the steps that use them.** This guide describes the loop.
- **Use one name per category.** Duplicate names can lead to distinct enforcement conditions for the same defect.
- **Check regressions on existing cases.** Otherwise a false positive can become a rule immediately.
- **Record feedback in the original wording.** A summary can change what the report applies to and lead to the wrong category.

## Verification

1. **Category language** — Look for a specific axis name, spec number, or literal string in the definition. These may indicate the definition is still tied to a particular case.
2. **Gate behavior on both inputs** — Confirm FAIL on defective input and PASS on correct input. Checking only one does not verify the gate.
3. **Case neutrality** — Check for literal values from any one case in the check code. A gate that names those values may only recognize that case.
4. **Independence of blind reproduction** — Confirm that the reproducer did not see the defect description, expected answer, or existing output.
5. **Regression verdict completeness** — Check whether each new FAIL has a classification.
6. **Rule location** — Confirm the new rule is in its step document, not in this improvement guide.
7. **Duplicate definitions** — Check that the rule is not restated here when the canonical document already defines it.
8. **Closure** — Confirm that each required field in the cycle record is filled. Keep the cycle open if any are empty.
9. **Testable rule** — Confirm that each revised rule can be expressed as presence, domain, correspondence, or a conditional requirement. A gate needs one of these forms.
10. **Category boundary** — Check that the definition specifies what does not belong to the category. This protects against false positives.
11. **Rule and check pairing** — Confirm that every revised rule has a matching check and vice versa. Principle 2 requires both.
12. **Historical integrity** — Confirm that historical case files remained unchanged during the cycle, as required by Principle 3.

### What does not count as verification

- **All new gates return PASS.** Verify that they return FAIL on a counterexample as well.
- **The rule is written down.** Documenting a rule does not confirm it is enforced.
- **The reviewer is satisfied.** That may show the case was fixed. It does not establish that the defect category is prevented.
- **The defect does not recur in the same session.** The session already has context that may be preventing recurrence independently of the rule.
