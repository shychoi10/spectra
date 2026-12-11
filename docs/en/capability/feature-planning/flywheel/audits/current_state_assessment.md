# Feature planning retrieval architecture and rationale

**English** · [한국어](../../../../../capability/feature-planning/flywheel/audits/current_state_assessment.md)

This guide explains how retrieval and input checks support a planning package that spans every relevant layer for a feature keyword. Follow the [track guide](../../README.md) and [full procedure](../../steps/process.md) for current execution steps. Record the data scope and retrieval time in the case's `00_feature_scope.md` and retrieval record.

## 1. What feature planning needs to support

Feature planning covers detecting standards changes, analyzing activities for the feature, organizing requirements by layer, and assessing implementation impact. Record the source and document type for evidence drawn from standards, contributions, and Change Requests (CRs). Treat organization-specific modules, responsible teams, and implementation schedules as separately provided inputs.

## 2. What to check before retrieval

### 2.1 Qdrant (vector database)

Check the collections, then the scope, payload fields, and editions available in each one. [`layer_axis_map.yaml`](../../../../../capability/feature-planning/steps/layer_axis_map.yaml) defines the partitions and lookup axes. Verify whether the target spec is loaded by recording the per-spec census and retrieval results. A collection name alone does not establish coverage.

### 2.2 Neo4j (graph)

Check connection settings, labels, relationships, and properties for each target WG. Within the configured scope, check which of the relationships among `Tdoc`, `CR`, `WorkItem`, `Spec`, and `Section` are present, and preserve each WG's results separately. Record instance counts and schema differences from the current queries.

## 3. How retrieved evidence becomes a planning package

### 3.1 Retrieve evidence per layer from a feature keyword

Use the abbreviation, full name, and unique identifiers to construct queries for the target partitions. Record the axis, spec, document type, `chunkId`, and edition for each result. Use the process in [Step 1](../../steps/step_1_layer_sweep.md) to judge the retrieval outcome per axis.

### 3.2 Connect activities with Work Item codes

Use the set of Work Item (WI) base codes established in Step 0. Query case and suffix variants as specified by `wi_matching` in [Step 3](../../steps/step_3_wi_activity.md). Record distinct TDoc and CR counts per WG. Verify the relationships from the ontology's Feature class and those needed by the WI aggregation separately.

### 3.3 Separate CR impact at the spec and clause levels

Aggregate the `MODIFIES` and `MODIFIES_SECTION` relationships separately. Count distinct `specNumber` values to measure the number of specifications, and distinguish that from the number of edition-specific nodes. For clause impact, present the total number of CRs and the number linked to clauses. Use `Section-[:BELONGS_TO_SPEC]->Spec` to find a clause's parent specification.

### 3.4 Count submitting organizations

Count by submitter using the `SUBMITTED_BY` relationship and `companyName`. Preserve the names as written and track joint submissions. State the counting unit, target WIs, WG, and lookup scope. Report the count of contributions, disposition, and resulting changes to specifications from their separate evidence.

### 3.5 Show activity by meeting

Use `meetingNumberInt` to group activity by meeting in each WG. For dates, connect the meeting records to that WG's calendar and verify the completeness of the last collection interval. Report the observed activity distribution separately from the WI's formal status.

### 3.6 Separate confirmed WI lineage from inferences

Mark any order inferred from names and suffixes as a naming-based inference. For connections confirmed in graph relationships or the source documents, record the evidence separately.

### 3.7 Assemble message-sequence material

Connect the feature procedure, RRC, MAC, and physical-layer behavior, interfaces between nodes, capabilities, and test conditions. Distinguish text verified directly on each axis from the proposal or change history in CRs and contributions. Match what you claim to the type of document and the cited text. Use [Step 1](../../steps/step_1_layer_sweep.md) and [Step 2](../../steps/step_2_cross_layer_join.md) to establish retrieval status and whether the evidence is normative.

## 4. What to verify about the data and lookup paths

### 4.1 Feature and WorkItem connectivity

Check whether the classes exist and whether the relationships required for aggregation are present. WI activity counts use `(:Tdoc)-[:RELATED_TO]->(:WorkItem)` and the WI set established in Step 0.

### 4.2 Clause attribution coverage

Record both the number of CRs with a clause link and the total number of CRs. Distinguish evidence from graph links, clauses found in CR text, and contents checked directly in the specification. Flag unlinked items for follow-up.

### 4.3 Lineage evidence

Compare links suggested by naming conventions with the graph and the source documents. Record the evidence for each relationship and whether it was inferred.

### 4.4 Time axis

Distinguish meeting number order from actual meeting dates. For date-based analysis, check that date fields are filled and verify the meeting schedule.

### 4.5 Retrieval scope and payload handling

Use configuration and the spec registry to set the WGs and collections. Follow [Step 1](../../steps/step_1_layer_sweep.md) for preserving edition per `chunkId`, handling prose separately from structured data, and querying each partition. Record the results for the abbreviation, full name, and unique identifiers, along with the census scope.

### 4.6 Evidence of higher-level approval

Use the appropriate records to check WG discussions, CR disposition, and higher-level approval separately. When reporting an approval status, identify the source that directly establishes it and the lookup scope.

## 5. Linking organization-specific inputs

| Input needed | Planning element it informs |
|---|---|
| Modules, responsible layers, and corresponding specification scope | Mapping specifications and clauses to internal software modules |
| Responsible team and owner | Responsibility assignment |
| Module size, coupling, and code state | Review of implementation impact and effort |
| Current protocol design document | Review of design differences |
| IODT and PoC schedules and roadmap | Review of implementation timing |

When an internal mapping is provided, connect it to the evidence for each specification and clause. Assess completeness and implementation size using the actual input scope and the results of the design review.

## 6. Verify the execution environment

For each WG, check labels, relationships, indexes, date fields, and the specification editions present. For vector collections, confirm the embedding dimension and payload format and use the corresponding query tool. Distinguish success, zero results, a missing label, a connection failure, and a query that was not run.

## 7. Shared infrastructure and checks

### 7.1 Reuse retrieval and infrastructure modules

Use the shared specification registry, glossary, retrieval helpers, and corpus membership modules. Check each module's input contract and target corpus, then provide the relevant axis, WI, and source information from feature planning.

### 7.2 Check each output against its own contract

Question answering and feature planning use checks for their own output contracts. Distinguish common evidence checks from capability-specific inputs and fields. Record what each check covered and the scope of its verdict.

### 7.3 Feature planning gates

For checks on layer retrieval status, corpus coverage, WI selection, and aggregation, follow §4 of the [full procedure](../../steps/process.md) and the feature planning lesson registry. Confirm both that the check exists and that it ran against the actual input.

### 7.4 Registering checks

Register each check that should run as part of the combined suite in its shared runner. Use the feature planning FP-R, FP-P, and FP-FR IDs to connect lessons and checks. Consult the current procedure and check contract for the entry point.

## 8. Acceptance for individual cases

- Record the selected WGs, specs, editions, collections, and lookup time.
- Compare the per-axis queries and census and verify document types and citation scopes.
- Check the population, distinct keys, and coverage numerator and denominator for WI aggregation.
- Confirm which organization-specific inputs were supplied and how they link to standards evidence.
- Run the gates for the current output contract and keep the results and reasons for any checks not run.
