# Lessons from improving answers

**English** · [한국어](../../../../../capability/answer/flywheel/lessons/README.md)

This directory records SPECTRA's answer improvement cycles, also called the flywheel. It collects the types of defects found, their causes, tested fixes, and the history of changes to those records.

## How the records fit together

| Component | What it does |
|---|---|
| Starting a cycle | Follow the steps and outputs in [`../process/flywheel-process.md`](../process/flywheel-process.md). In Claude Code, start with the `/flywheel-cycle` skill (`.claude/skills/flywheel-cycle/`) |
| Running a cycle | The nine steps in [`../process/flywheel-process.md`](../process/flywheel-process.md) |
| Lesson repository | Add what each cycle established to this directory |
| Original cycle records | `../cycles/cycle-{NN}-{슬러그}-{날짜}/`. These preserve the content as recorded at the time |

Recording the defect types, causes, and fixes makes it easier to spot similar problems and choose an appropriate fix in the next cycle. Check that a previously verified fix fits the current input and the current defect before reusing it.

## Files in this directory

| File | Contents | When to update it |
|---|---|---|
| `README.md` | How to use the records and where to find each count | When the file list, workflow, or policy changes. Keep per-cycle numbers in the YAML files |
| `taxonomy.yaml` | Cause categories (R1, R2, and so on) and their change history | When a new cause category is identified |
| `patterns.yaml` | The defect patterns found (P-001, P-002, and so on) | When a cycle identifies a new pattern |
| `fix_recipes.yaml` | Fixes for defect patterns (FR-001, FR-002, and so on) | When a cycle completes a fix |
| `antipatterns.yaml` | Fixes that failed or later regressed | When a regression is found |
| `stats.yaml` | Per-cycle and cumulative measurements | At the end of a cycle |
| `rule_registry.yaml` | Cross-reference for cause IDs (`R<N>`), answer rules (`Rule <N>`), and audit functions (`check_*`). This table is derived from `taxonomy.yaml`, `system_prompt.md`, and `audit_answer.py`. Where they differ, those three files are the source of truth | In the same change as any of the three source files |

## Where to find the current counts

Look in the relevant lists below. This README tells you where the numbers are maintained.

| What to count | Where to look |
|---|---|
| Cycles and cumulative measurements | `cycles:` and `cumulative:` in `stats.yaml` |
| Cause categories (R) | `categories:` in `taxonomy.yaml` |
| Defect patterns (P) | `patterns:` in `patterns.yaml` |
| Fix recipes (FR) | `recipes:` in `fix_recipes.yaml` |
| Regressions (AP) | `antipatterns:` in `antipatterns.yaml` |
| Audit tools | [`../process/audit-tools.md`](../process/audit-tools.md) |

## How to use the records

### At the start of a new cycle

In Claude Code, start with the following command. In Codex, read the [step-by-step process](../process/flywheel-process.md) and follow the same steps and produce the same outputs.

```
/flywheel-cycle <feedback material>
```

In the active session, check and record lessons in this order.

1. Look in `patterns.yaml` for a similar defect in an earlier cycle.
2. If you find one, see whether the fix in `fix_recipes.yaml` fits the current defect and input. The active session decides whether to apply it, following AGENTS.md §3.1.
3. If you find none, register a new cause category (R) and a new defect pattern (P-XXX).
4. After verifying a new fix, record it as an FR-XXX entry.
5. Update the YAML files in this directory when you close the cycle.

### When a previously fixed defect regresses

Add the case to `antipatterns.yaml` and set `times_regressed` for the corresponding recipe in `fix_recipes.yaml` to at least 1.

## Where to see the cumulative effects

Use the following fields in `stats.yaml` to see how each cycle changed the system and what those changes added up to.

| What to look for | Where to look |
|---|---|
| Patterns discovered or expanded in each cycle | `new_patterns`, `refines`, and `extends` in `cycles[]` in `stats.yaml` |
| First reuse and first regression | `cumulative.reuse_metrics` in `stats.yaml` |
| A defect check progressing from prose judgement to a metric and then to an automated check | `compounding_evidence` in `stats.yaml` |

**The proportion of previously identified defect patterns reused** shows whether lessons are useful in later cycles. Record the cycle of the first actual reuse and the cycle of the first actual recurrence in `reuse_metrics`.

## Rules for a fix that regresses

In the next cycle, check whether a fixed defect has recurred. If it has, use the following procedure.

1. Add the case to `antipatterns.yaml` (anti-FR-XXX).
2. Set `times_regressed: N` on the original entry in `fix_recipes.yaml`.
3. Change the recipe's status to `experimental` if the defect has recurred at least once. The active session may decide to reuse it after identifying the cause and running counterexample and regression checks (AGENTS.md §3.1).

## Related documents

- [`../process/flywheel-process.md`](../process/flywheel-process.md) — The nine-step process.
- [`../process/audit-tools.md`](../process/audit-tools.md) — Audit tool inventory and counting criteria.
- `../cycles/cycle-{NN}-{슬러그}-{날짜}/` — Original per-cycle records.
- [`../../../../../CLAUDE.md`](../../../../reference/CLAUDE.md) — SPECTRA-wide rules.

## When to change this repository

- The YAML format (`schema_version`) is currently at 1.0. Update it when a structural change requires a new version.
- If the growing set of causes makes it hard to find the right entry, refine the categories and search method. Check the size of the list in `categories:` in `taxonomy.yaml`.
- If the growing number of defect patterns makes the list hard to review, group related patterns into smaller sets.

Base changes to the repository structure on observed difficulties like these. The cycle count alone does not tell you when to reorganize.
