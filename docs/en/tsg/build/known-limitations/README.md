# Source constraints, evaluation, and operating decisions

**English** · [한국어](../../../../tsg/build/known-limitations/README.md)

This directory records verified source constraints, evaluation conditions, and operating decisions for data builds. Each document explains the following.

1. The inputs and outputs examined and the scope of the investigation.
2. The processing methods tried and their results.
3. The current approach and what would trigger a review.

Choose a location based on the scope of the constraint.

| Scope | Location |
|---|---|
| One phase of one WG | That phase's documentation directory. For example, see [the unavailable CR fields in RAN5 Phase 4](../../RAN/formal/RAN5/phase-4/known_limit.md). |
| Data builds in general | This directory |
| At least two workflows | `docs/common/` |
| Question answering | `docs/capability/answer/` |

The other directories under `docs/tsg/build/` have distinct roles. `../standards/` defines output formats, `../process/` gives procedures, and `../improvement-plans/` describes planned changes. This directory covers observed constraints and operating decisions.

Keep the table below current when a document is added.

## Documentation index

| File | Scope | How to use it |
|---|---|---|
| `README.md` | This index | — |
| [Semantic search evaluation](vdb_semantic_search_evaluation.md) | Selection of expected documents and text retrieval evaluation for Phases 6 and 8 | Keep previous figures alongside their selection criteria. Set expected results and evidence independently for a new evaluation. |
| [Phase 6/8 scope boundary](p6_p8_scope_boundary.md) | Separate document scopes for the TDoc vector DB in Phase 6 and CR vector DB in Phase 8 | Keep the load scopes distinct. |
| [Reranking decision](reranker_decision.md) | A historical reranking comparison recorded one improvement and 22 regressions | Distinguish the comparison from current settings. Reranking is on for Phase 8 and off for Phases 7 and 9. |
| [Defects in external data](external_data_defects.md) | 35 observations in original 3GPP files: six in Phase 0 (encrypted, corrupt, empty, or unpublished files), 18 RAN4 chair-report drafts, and 11 documents that list themselves as their revision source | Preserve source state and self-reference annotations in an inventory. Treat draft reports as N/A in the relevant CQ. |

## Related locations

- Put untested or planned changes under [improvement plans](../../../../tsg/build/improvement-plans).
- Put a WG- and phase-specific constraint in that phase's documentation.
- Put constraints shared across workflows under `docs/common/`.
