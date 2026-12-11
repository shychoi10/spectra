# What the historical vector search evaluation measures

**English** · [한국어](../../../../tsg/build/known-limitations/vdb_semantic_search_evaluation.md)

**Status.** Record of the expected-answer selection method and the scope of the prior evaluation.
**Decision date.** 2026-04-17.
**Scope.** Semantic retrieval CQs across WGs for Phase 6 TDoc and Phase 8 CR Vector DBs.
**Interpretation.** Distinguish expected answers copied from search results from answers selected independently. Interpret each score with its original inputs and pass criteria.

---

## 1. How the evaluation issue was found

### Timeline

- **Separate RAN4 run in early April 2026.** The Phase 6 result of 6/6 passing CQs was identified as circular. Independent reevaluation gave **0/6**.
- **RAN4 Phase 8.** The same pattern was found. Independent reevaluation gave **0/5 and 1 PARTIAL**.
- **Follow-up evaluation.** Phase 6 CQs for RAN1, RAN2, and RAN3 were reevaluated independently. Recorded comparisons include the following.
  - RAN1 Phase 6 went from 13/13 passing to **7/13 (53.8%)**.
  - RAN2 Phase 6 scoped went from 6/6 passing to **4/6 (66.7%)**.
  - RAN2 Phase 6 full went from 6/6 passing to **0/6 (0%)**.

### Circular validation

Circular validation occurs if the answer key in `expected_tdocs` is copied from the top N vector search results. Rerunning the same search checks the ranking that already produced the answer key. Measure retrieval performance with a separate, independent evaluation.

---

## 2. Why results differ

**Expected documents selected by title keywords and results ranked by semantic similarity of the body can reflect different relevance criteria.** To assess search quality, first define relevance for the question and determine what body evidence qualifies.

### Knowledge graph title matching for independent expectations

- Cypher example is `MATCH (t:Tdoc) WHERE toLower(t.title) CONTAINS 'handover' RETURN t.tdocNumber LIMIT 5`.
- The keyword must occur **in the title string**.
- The example selects up to five TDocs with `handover` in their titles.

### Vector semantic search being evaluated

- The historical index used the remote `text-embedding-3-small` encoder and Qdrant cosine similarity.
- Ranking reflects **semantic similarity between the body and query**.
- The top five can contain detailed handover discussion in the text even when the titles differ.

### Illustrative difference

| TDoc | Title | Body | KG selection | Vector search |
|------|------|------|---------|----------|
| A | Discussion on beam management | Two pages of general discussion | Yes | No |
| B | Updates for Rel-19 | Fifteen pages of beam management details | No | Yes |

Both fit plausible interpretations of a request for TDocs about beam management. Disagreement with a title-based set does not alone establish a retrieval error.

---

## 3. Options considered

### Option A: Hybrid KG and vector retrieval (deferred at the time)

- Use graph conditions to define the candidate set and vector similarity to rank it.
- This was deferred as a separate implementation. Check any subsequent implementation against the live retrieval path and independent evaluation conditions.

### Option B: Independent expectations from body evidence (deferred for this scope)

- Set the expected documents and their body evidence before viewing the evaluated retriever's top-K results.
- Body-based expectations can be selected independently. Copying from the evaluated retriever's results or ordering remains circular.
- The historical decision weighed annotation effort (5–10 minutes per TDoc for over 1,000 TDocs, estimated at 100 hours or more) and adopted qualitative verification below.
- Follow `post_audit_process.md` for advance selection and supporting evidence when creating a new evaluation set.

### Option C: Document the scope and inspect actual queries (adopted)

- Record the observed evaluation constraint.
- Explain what recall from the previous expectation method measures.
- Use **qualitative review** with samples of actual query results alongside these records.

---

## 4. Historical measurements

### Independent reevaluation results

| WG | Phase | Earlier circular result | Independent reevaluation | Note |
|----|-------|------------|-------------|------|
| RAN1 | 6 | 13/13 (100%) | **7/13 (53.8%)** | Six differences between KG and vector retrieval |
| RAN2 | 6 scoped | 6/6 (100%) | **4/6 (66.7%)** | Two differences |
| RAN2 | 6 full | 6/6 (100%) | **0/6 (0%)** | All differed, the largest circular-evaluation shift |
| RAN4 | 6 | 6/6 (100%) | 0/6 (0%) | Separate run record |
| RAN4 | 8 | 5/5 (100%) | 0/5 and 1 PARTIAL | Separate run record |

### Recorded evidence locations

- The earlier comparison input was `logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.backup_circular.json`. The independently selected dataset and results are the next two files.
- `logs/tsg/RAN/formal/RAN1/phase-6/cq_test_dataset.json` — independent selection based on KG titles
- `logs/tsg/RAN/formal/RAN1/phase-6/cq_search_results_independent.json` — independent reevaluation results
- RAN2 recorded the same structure for its scoped and full runs.

---

## 5. Where these scores apply

These records concern Phase 6 and 8 answer selection and the earlier reevaluation. A retriever's recall against titles selected from the graph measures something different from recall against relevant documents identified by body evidence.

Evaluate Phase 7 and 9 section retrieval and Neo4j loading against their own input and evaluation contracts. Review the underlying sources, filters, version scope, and citations when checking the answer workflow itself. These historical scores are specific to the earlier evaluation and do not give those additional verdicts.

Phase 8 also uses the current `cr_cq_gold` questions, filters, and evidence criteria with TDoc-level ranking evaluation. Align the expected-answer selection method, result unit, and reranker settings when comparing it with historical CQ scores. See [reranker comparison and configuration](reranker_decision.md#current-defaults-and-search-path) for active settings.

---

## 6. Improvement paths considered at the time

These options record the earlier discussion. They are neither prerequisites for a new evaluation nor active tasks.

1. **3GPP expert annotations (not adopted).** The historical estimate used 100–200 TDocs over 20 topics, or 2,000–4,000 annotations.
2. **Public benchmarks.** Compare general-domain embedding benchmarks such as BEIR and MTEB separately from domain performance in this project.
3. **Hybrid search.** Revisit Option A when it serves usability rather than assuming it will increase measured recall.

---

## 7. Decision

Retain the historical circular and title-based CQ results with their selection conditions. Define independent expected documents and supporting evidence before using a measure as a KPI for retrieval of relevant body content.

During operations, keep the following together.

- The recorded work that resolved circular validation.
- Phase 7 and 9 CQs and knowledge graph checks under their own evaluation contracts.
- Input scope, expected-answer method, retrieval settings, and decision criteria for each new evaluation.

---

## 8. Related documentation

- The [CQ validation workflow](../standards/cq_validation_workflow.md) defines the workflow check. Sections 2 through 4 above give the evidence for interpreting the historical evaluation.
