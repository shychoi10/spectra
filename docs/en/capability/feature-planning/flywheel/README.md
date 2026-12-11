# Feature planning improvement cycles

**English** · [한국어](../../../../capability/feature-planning/flywheel/README.md)

This directory holds the records of feature planning improvement cycles, also called the flywheel. The [improvement procedure](process/improvement_loop.md) explains what to do. This directory holds the records each cycle produces.

## Why feature planning and question answering keep separate cycles

Question answering (`docs/capability/answer/flywheel/`) produces one answer to one question. Feature planning produces a planning package across layers from one feature keyword. Those outputs have different failure modes and use different checks. Question answering uses blocking tokens in `audit_answer.py`. Feature planning uses exit codes from the checks under `scripts/capability/feature-planning/`. To see which checks are enforced, look at the bindings in [`lessons/rule_registry.yaml`](../../../../capability/feature-planning/flywheel/lessons/rule_registry.yaml) and the checks registered in `run_all_integrity_checks.py`. These two places stay current as checks are added or removed.

Combining the numbering and metrics would make it easy for a regression in one track to disappear in the other track's statistics. The tracks share the approach to improvement and keep separate defect categories, tools, cycle records, and measurements.

| | Question answering | Feature planning |
|---|---|---|
| Defect category | `R{n}` | `FP-R{n}` |
| Pattern | `P-{3자리}` | `FP-P-{3자리}` |
| Fix recipe | `FR-{3자리}` | `FP-FR-{3자리}` |
| Antipattern | `AP-{3자리}` | `FP-AP-{3자리}` |
| Improvement cycle | `cycle-{2자리}` | `fp-cycle-{2자리}` |
| Enforcement | Blocking token in `audit_answer.py` | Exit codes from the feature planning checks |

Use each track's own ID for a defect even if both tracks use the same name. Connect the entries only through `cross_track_reference`. The format uses three digits for pattern, recipe, and antipattern IDs and two for cycle IDs.

## Directory contents

| File | Contents | When to update |
|---|---|---|
| [`lessons/README.md`](lessons/README.md) | References among the six YAML files, update rules, and invariants | When the rules or invariants change |
| [`lessons/taxonomy.yaml`](../../../../capability/feature-planning/flywheel/lessons/taxonomy.yaml) | Defect categories (FP-R), which define what counts as a defect | When a new category is confirmed |
| [`lessons/patterns.yaml`](../../../../capability/feature-planning/flywheel/lessons/patterns.yaml) | Observed examples of defects (FP-P) | As soon as a defect is found |
| [`lessons/fix_recipes.yaml`](../../../../capability/feature-planning/flywheel/lessons/fix_recipes.yaml) | Fixes for defect categories (FP-FR). Each pairs a rule with a check that enforces it | When fixing a pattern |
| [`lessons/antipatterns.yaml`](../../../../capability/feature-planning/flywheel/lessons/antipatterns.yaml) | Fixes that no longer worked (FP-AP) and defects caught just before they reached the output (FP-NM) | As soon as a regression is confirmed |
| [`lessons/rule_registry.yaml`](../../../../capability/feature-planning/flywheel/lessons/rule_registry.yaml) | Map connecting FP-R IDs, check scripts, and blocking tokens | When a check script is added or removed |
| [`lessons/stats.yaml`](../../../../capability/feature-planning/flywheel/lessons/stats.yaml) | Cycle records and cumulative counts | When opening or closing a cycle |
| [`process/improvement_loop.md`](process/improvement_loop.md) | How to turn feedback into a rule and a check | When that procedure changes |
| [`audits/current_state_assessment.md`](audits/current_state_assessment.md) | Design rationale and review checklist for linking layer retrieval, Work Item activities, CR impact, and organization-specific inputs | When retrieval or input requirements change, compare with the associated step guides. Keep per-case counts and coverage in that run's results |
| [`cycles/`](../../../../capability/feature-planning/flywheel/cycles) | Immutable per-cycle records. See “Cycle record format” in [`process/improvement_loop.md`](process/improvement_loop.md) for what belongs there. File names may vary by cycle | Create the directory when opening a cycle and finalize it when closing the cycle |

Historic cycle records in the release contain IDs, status, hashes of the original records, and required counts. `stats.yaml` and each `historical-provenance.json` represent those past records without copying the case or review text itself. Use the metadata to trace their origin. To begin a new improvement cycle, register actual feedback with `prepare_flywheel_distribution.py --append-cycle`. It starts as open. Confirm execution completion and quality acceptance separately using that cycle's actual verification results. The release manifest records only the class, SHA, availability, and required count for excluded citations.

## What to do for each kind of change

- **Finding a defect.** Record it as FP-P in `patterns.yaml`. Check that `taxonomy.yaml` has its category and create a new FP-R if necessary. Record the FP-FR in `fix_recipes.yaml` as a rule paired with its check.
- **Creating a check script.** Add its binding to `rule_registry.yaml` and verify that it is registered in `run_all_integrity_checks.py`. A check is enforced only when registered.
- **Opening a cycle.** Add it under `cycles` in `stats.yaml` and create the matching `cycles/{id}/` directory at the same time. If the directory is missing, `check_feature_flywheel_store.py` reports an advisory FAIL for `store.open_cycle_records`. A closed cycle without a record triggers a blocking FAIL.
- **Closing a cycle.** Verify that every `closure_condition` in `stats.yaml` is met. Passing check scripts alone does not close the cycle.

## Requirements for these records

Each cumulative count (`total_*`) must match the length of its list. In the question-answering records, these counts once remained out of sync for several cycles. Feature planning checks this relationship. See the top of [`lessons/stats.yaml`](../../../../capability/feature-planning/flywheel/lessons/stats.yaml) for the details.

Describe metrics in words until there is an actual sample to measure. Record improvement and reuse rates only when supported by measurements.
