# Feature planning lesson repository

**English** · [한국어](../../../../../capability/feature-planning/flywheel/lessons/README.md)

The six YAML files in this directory refer to one another by ID. When an entry changes, check the related files so references remain intact. A broken reference can produce a wrong result in a later cycle without making the run fail.

## How the files refer to one another

```
taxonomy.yaml  (FP-R{n})
   ▲                 ▲
   │ root_cause_category │ rules[].id
   │                 │
patterns.yaml ──────┴── rule_registry.yaml ──▶ scripts/capability/feature-planning/*.py
 (FP-P-{3})                (rule to check)            ▲
   │ fix_recipe                                       │ enforcement.location
   ▼                                                  │
fix_recipes.yaml (FP-FR-{3}) ─────────────────────────┘
   ▲ related_recipe
   │
antipatterns.yaml (FP-AP-{3} / FP-NM-{3})

stats.yaml counts entries from the other five files by cycle.
```

- Each pattern (FP-P) in `patterns.yaml` points to its cause category (FP-R) with `root_cause_category` and its fix (FP-FR) with `fix_recipe`.
- `rule_registry.yaml` links the rule for a cause category to the code that checks it under `scripts/capability/feature-planning/`.
- Each regression (FP-AP) or near miss (FP-NM) in `antipatterns.yaml` points to its recipe through `related_recipe`.

## Which files to update

| Situation | What to update |
|---|---|
| Find a new defect | Add an FP-P to `patterns.yaml` and record it under `defects_found` for that cycle in `stats.yaml` |
| The defect has a new kind of root cause | Make the two changes above and add an FP-R to `taxonomy.yaml` |
| Fix a defect | Update the files above and add an FP-FR to `fix_recipes.yaml`. Record the rule (`doctrine`) and the check that enforces it (`enforcement`) together |
| Add a check | Link the rule in `rule_registry.yaml`, confirm runner registration, and update `gates_added` in `stats.yaml` |
| A fixed defect comes back | Add an FP-AP in `antipatterns.yaml`, set the recipe's `status` to `experimental`, and increment `times_regressed` by one |
| Close a cycle | Set `status: closed` in `stats.yaml` and finalize the record under `../cycles/` |

## What each store check verifies

1. `taxonomy.total_categories == len(taxonomy.categories)`
2. `patterns.total_patterns == len(patterns.patterns)`
3. `fix_recipes.total_recipes == len(fix_recipes.recipes)`
4. `antipatterns.total_antipatterns == len(antipatterns.antipatterns)`
5. Every count in `stats.cumulative.*` matches the number of entries in the corresponding file.
6. Referenced IDs exist. Each `patterns[].root_cause_category` is a taxonomy ID and each `patterns[].fix_recipe` is a recipe ID.
7. Enforcement has a runnable path. For each `status: enforced` rule in `rule_registry.yaml`, the `gate_path` and `enforcement_path` must exist and the check filename must appear in the runner.

Verify that the FP-FR `layers.doctrine` rule matches its `layers.enforcement` check and that the check actually fails on a counterexample. Keep that evidence separate from the store check that confirms only the execution path.

## What to avoid

- **Keep existing IDs stable.** Set the `status` of a retired item rather than deleting it. Otherwise older records might point to a different item.
- **Use this track's IDs.** Register even identically named defects here and use `cross_track_reference` to link them to the answer track.
- **Measure before recording a metric.** Report improvement and reuse rates only once a sample exists. Before that, record “insufficient sample.”
- **Reserve fix recipes for rules with a check.** Label an unchecked rule as a note. This store is meant to prevent an unenforced rule from being mistaken for an enforced fix.
