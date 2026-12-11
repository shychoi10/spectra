# Step 6 — synthesize a self-contained implementation plan by layer

**English** · [한국어](../../../../capability/feature-planning/steps/step_5_synthesis.md)

> See [`process.md`](process.md) for the workflow and deliverable contracts, [`glossary.md`](glossary.md) for definitions, and [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) for the machine-readable contract.

> The `step_5` filename follows **the contract documents' order**, not the runner's step numbers. The runner's reference is `STEPS` in `run_case.py`. Synthesis is **index 6**. With `--stop-step 5`, the runner performs only the follow-up probes (5a and 5b) and stops before synthesis. This document covers the contracts for `bounds_probe.py` and `definition_sites.py` because both investigate values required in the plan. Their `Spec:` entries point here.

## Purpose

Use the evidence collected in Steps 0–4 to produce a document engineers can act on after reading just their own layer subsection.

RRC engineers need not read the physical-layer subsection, and RAN4 requirements engineers need not read the conformance subsection. They do, however, need to know what information passes between those areas. Give each group its own section and show **where it connects to other sections**.

Organize the document first by **implementation owner**, grouping the actors a standard assigns obligations to by who implements them. Within each owner's chapter, organize subsections by the **layers** where standards evidence was found. Retrieval runs by layer, but the reader starts with the chapter for their role. If the document follows the retrieval axes instead, readers must find their own responsibilities scattered across the document. The chapter list and order come from `document_skeleton` in [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml).

Synthesis preserves three properties.

- **Self-contained.** Each layer's section explains the actions that layer must perform, without requiring readers to understand another section first.
- **Traceable.** Follow citations back to evidence rows in the ledger and read the source to confirm it supports the claim. A single piece of evidence can support several claims. Claims and ledger rows need not match one for one.
- **Scoped.** Readers can tell which questions the standards evidence answers and which require internal engineering information.

### What synthesis leaves to other steps

- **Collect evidence in the retrieval steps.** If synthesis exposes a gap, send the relevant axis back to the appropriate step. Evidence collected during synthesis would lack a step and probe record in the ledger.
- **Revise expectations against the evidence.** If a retrieved clause contradicts the expectation, correct the expectation. Selecting only evidence that fits the conclusion reverses the reasoning.
- **Carry forward gaps.** Keep `absent`, `out_of_corpus`, and `inconclusive` in the output. Synthesis alone cannot resolve them.
- **Leave prioritization, scheduling, and effort estimates to the team.** The corpus provides standards evidence for what to implement. The team uses its own information to decide when and in what order.

## Inputs

| Input | Location | Role |
|---|---|---|
| WI binding | `wi_binding` in `retrieval_log.json` | Supports the binding evidence table in `00_feature_scope.md` |
| Axis sweep | `axes[]` in `retrieval_log.json` | Defines the axis sections, which open with the verdict and hits or census |
| Cross-layer joins | `cross_layer_joins[]` in `retrieval_log.json` | Sole source for the data exchange in each axis section |
| WI activity | `activity` in `retrieval_log.json` | Contributors, timeline, and CR clause coverage |
| Study and web evidence | `study` and `web_reinforcement[]` in `retrieval_log.json` | Background and open issues, keeping evidence outside the corpus separate |
| Chunk body | Qdrant | Sole source of verbatim spans. Use prose strings from declared candidate fields. Serialize structured `asn1` objects only for term matching |
| Axis and exchange definitions | `axes` and `exchange_means` in [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) | Defines section order and the vocabulary for exchange methods |

Populate the final log's `wi_binding.evidence[]` from the Step 3 recount. Step 0 records counts under the same contract. Its numbers stay in its own log, and `activity.crosscheck` compares the two by WG. Synthesis records that comparison and makes discrepancies visible instead of choosing which count to use. It also retains `activity.errors` and `zero_wg_check`. A lookup error or a missing WG count stops synthesis rather than recording a default zero as measured evidence. If Step 3 was skipped because the WI remained unbound, leave `evidence[]` empty.

## Procedure

1. **Check that the inputs are complete.** Before synthesis, confirm the following. Send a failed check back to the relevant step.
   - Does `axes[]` include every axis declared under `axes` in `layer_axis_map.yaml`?
   - Does each hit have a `disposition`, and each `dropped` hit a `reason`?
   - Does each axis with `verdict:"absent"` include a `census`?
   - If any axis still has `verdict:"inconclusive"`, are the search branches that were not exhausted documented?
   - Did Step 3 finish its lookups without errors? If counts were collected, confirm that each WG has a verified integer for both TDocs and CRs. An error or omission is not zero activity. Record actual zero counts and missing labels with the reason in `zero_wg_check`. A SKIP due to an unresolved WI is valid.

2. **Write `00_feature_scope.md`.** It defines the case's scope and includes the following.
   - The feature definition and the original `feature_keyword`.
   - WI binding evidence, with measured counts by WG. If the binding is unconfirmed, reproduce the `wi_matching.disclosure.unbound` wording and identify the steps that were skipped.
   - Release coverage, with both the predominant and less common releases. Preserve the distribution.
   - The boundary between axes the corpus can answer and those it cannot. Internal modules, ownership, and effort remain outside scope.
   - The catalog seed's verification status. If `catalog_seed.validated` is `false`, treat the seeded WID as unconfirmed.

3. **Build the structure of `01_feature_plan.md`.** Create the chapters in the order declared by `document_skeleton.chapters` in `layer_axis_map.yaml`. Route items to owners using `owner_groups.route`, then group them into layer subsections. Use `axes` order within each chapter so cases remain comparable. A layer can appear in several owners' chapters, with each subsection covering only the items assigned to that owner.

4. **Complete each layer subsection.** Open with the **evidence status** so readers can judge what follows. Use the reader-facing wording in `audience_vocabulary.verdict_surface`, not the machine token. The Korean strings below are literal output values.

   | Log verdict | Subsection opening | Required subsection content |
   |---|---|---|
   | `recovered` | `근거 상태: 표준 근거 있음` | All of (a)–(g) |
   | `recovered` with evidence only outside the target standard's normative body | `근거 상태: 규범 본문 근거 못 찾음 — 찾은 근거가 대상 표준의 규범 본문 밖에 있음` (`verdict_surface.no_own_body_evidence`) | Leave the subsection content empty and give the `axis_title_correspondence.absence_note` from `layer_axis_map.yaml` |
   | `absent` | `근거 상태: 근거 못 찾음 — 검사한 자료 범위에서 검색어가 한 건도 일치하지 않음` | Census counts, any interface with other layers, and what the absence means |
   | `out_of_corpus` | `근거 상태: 근거 못 찾음 — 대상 표준이 SPECTRA 수집 목록에 없음` | What is outside the collection and any web evidence, with its source |
   | `inconclusive` | `근거 상태: 근거 못 찾음 — 검색어를 모두 확인하지 못해 추가 확인 필요` | Term branches still to check and why |

   For a layer supported by the target standard's normative body, include these seven items in order.

   - **(a) Required actions.** Explain the required actions in enough detail for the engineer to start. A clause number alone is insufficient. Start each item with the normative actor tag described below. When requirements differ by release, use `##### Rel-NN` subsections in ascending order and state only what each later release adds.
   - **(b) Specified values.** Put numeric constraints for capabilities, timers, and counts in the table declared by `constraint_bounds.table.columns`. Include both bounds. If the standard specifies only one, mark the other `규정 없음` (not specified). Use `근거 못 찾음` (no evidence found) if the search did not establish it. A blank or dash cannot distinguish these states.
   - **(c) Completion criteria.** Distinguish **procedure** (an observable point at runtime) from **implementation** (a normative requirement or conformance test indicating development is complete). Pair the observation with a supporting chunkId and pair each success criterion with its corresponding failure criterion. If evidence supports only one reading, retain the other row as `근거 못 찾음`.
   - **(d) Data exchanged.** State what passes to or from other layers. Classify it using only `exchange_means` in `layer_axis_map.yaml`. Entries in `cross_layer_joins[]` establish the link. Prose inference alone does not.

     State the direction as well. Two exchanges with the same anchor can assign different responsibilities. Use the definitions in `exchange_means` and describe them in the section as follows.

     | Exchange method | Direction | What to describe |
     |---|---|---|
     | Configuration IE | Network to UE | Which clause configures the IE and what the UE does on receipt |
     | MAC CE | Network and UE | Which CE conveys which state, and what the receiving side does |
     | DCI field | Network to UE | Which field signals the action and where its interpretation rules are defined |
     | Capability signaling | UE to network | Which field reports what and how the network acts on that value |
     | Inter-node message | Between network nodes | Which IE in which message conveys what to which node |
     | Requirement | Normative value | What value must be met under what conditions |
     | Test case | Verdict | Which pass criteria apply to which procedure |

     If an interface looks plausible but the join is unconfirmed, mark it as a candidate and state that the join was not established.
   - **(e) Standards evidence.** Cite the specification, clause, and retrieved chunkId. Readers need the clause to read the source and the chunkId to replay retrieval.
   - **(f) Implementation prerequisites.** State what must already be in place, citing evidence for each item. Use only the three types in `glossary.md` §4: WI lineage, normative references, and capability prerequisites. Actual implementation status in the internal codebase is outside this subsection.
   - **(g) Items to confirm.** Carry over each Step 4 `open_issue` as an unresolved point at that publication date. Add the current status after comparing the TS, CR, and later decisions. Include unexhausted term branches and CRs whose clause-level impact cannot be determined because coverage is incomplete.

   **Normative actor.** Use the normative subject of the cited sentence, not the layer where it was retrieved. For example, a MAC procedure can delegate measurement to the physical layer through a reference to TS 38.214. The physical layer, not MAC, is the actor for that action. The first external review identified this type of misassignment. `normative_actors` in `layer_axis_map.yaml` declares actor vocabulary and default allowed layers. The allowed set also includes layers where a retrieved normative sentence establishes the actor (`process.md` §4.1, `actor.axis_correspondence`). Start an item with a tag such as `- **[UE-MAC]** …`. Split a clause covering several actors into one item for each actor.

5. **Write subsections for axes with evidence gaps.** Include axes marked `absent`, `out_of_corpus`, or `inconclusive`. Record the scope examined, retrieval status, and evidence needed for follow-up.
   - Keep the subsection visible so readers can distinguish an investigated gap from an omitted axis.
   - If a higher-level procedure normatively invokes a general procedure on an `absent` axis, record that invocation as a join. Evidence missing from an axis does not establish irrelevance.
   - A missing TS body can coexist with a CR partition. Check the CR impact before concluding that a specification is irrelevant.

6. **Describe CR impact.** Group the specifications and clauses changed by CRs by axis.
   - Specification-level and clause-level attribution have different coverage. For a clause-level claim, include the coverage of clause-level relationships.
   - **Internal boundary.** Report the impact on the standards, down to the supported specification or clause. Mapping it to internal software modules, teams, or effort requires a separate internal module map.
   - Say explicitly what information would let the team extend the analysis.

7. **Write `02_evidence_ledger.md`.** Trace the evidence cited by tables and prose.
   - Include the union of supporting evidence cited in tables and prose for each axis. Use the chunkId and verbatim span to find the source. Assess whether it supports the claim separately.
   - **Use actual chunk body prose from declared candidate fields for spans.** Structured `asn1` objects can be serialized for term matching only. Payload metadata such as `sectionTitle` is not a body span and causes a blocking FAIL.
   - Give each evidence type its own section. Use chunkId and spans for corpus evidence. Use URL and verbatim blocks for external evidence in the web section.
   - For graph facts such as activity counts and CR attribution, give the query target and counting criteria.
   - Account for unused evidence in the ledger. The synthesis log's `omitted.dropped` and `serialized.dropped_hits` retain counts, not each hit and reason. Refer to the original step input to check an individual decision, and mark it unverified if that input lacks the reason.
   - Readers should be able to find every citation for a claim in the ledger. One row can support several claims citing the same chunkId.
   - Keep graph, join, study, web evidence, and counts of dropped hits in their respective sections.

8. **Consolidate open items.** Collect each axis's item (g) in a case-wide list.
   - Distinguish items needing more retrieval, broader ingestion, completion of standards work, or internal information. They have different resolution paths.
   - State what evidence would close each item.
   - Keep genuine gaps visible. The length of the open-item list is not a quality metric.

9. **Check for overclaims.** Apply the overclaim table under Failure modes and boundaries to the entire plan. Recheck the deciding evidence or document the alternative readings. Remove claims that remain unsupported.

10. **Record the plan hash.** Record the SHA-256 of the `01_feature_plan.md` body in `provenance.answer_sha256`. Set `provenance.regenerated` for a regenerated case.

11. **Request independent re-derivation.** Ask a separate agent to derive the findings from the same inputs and procedure without showing it the plan. See verification item 2.

## Output fields

The case directory is `docs/capability/feature-planning/cases/<FEATURE>_<slug>/`. The four files below are its core deliverables. See the [track README §4](../README.md#4-case-artifacts) for persisted synthesis inputs and additional outputs such as split and web views.

| Output | Responsibility | Completion criteria |
|---|---|---|
| `00_feature_scope.md` | Defines what the case covers | Includes WI evidence, release coverage, and the corpus boundary |
| `01_feature_plan.md` | Owner chapters, self-contained layer subsections, and procedure lanes | Includes chapters in `document_skeleton` order, every layer with an opening evidence status, and procedure lanes with trigger evidence |
| `02_evidence_ledger.md` | Traces citations and evidence | Includes the plan's cited chunks, with identifiers, body spans, and count conditions visible for the relevant evidence types |
| `retrieval_log.json` | Records retrieval, verdicts, and provenance | `provenance.answer_sha256` matches the plan body and inputs, intermediate outputs, and run records can be compared |

Each file serves a different purpose. Duplicated prose can diverge after regeneration. Keep scope in `00`, the plan in `01`, supporting evidence in `02`, and machine records in `retrieval_log.json`.

### Sections in `00_feature_scope.md`

| Section | Content | When evidence is missing |
|---|---|---|
| Feature definition | What the name refers to, with the original `feature_keyword` | — |
| WI binding evidence | Measured counts by WG | If `bound:false`, include the `disclosure.unbound` wording and identify skipped steps |
| Release coverage | Predominant and less common releases | Leave unsupported claims open |
| Corpus boundary | Axes the document can and cannot answer | Mark internal modules, ownership, and effort as outside scope |
| Seed verification | `catalog_seed.validated` and unverified WID | If `false`, say the seed is unconfirmed |

### Document structure

The chapter list, order, content, and appendices in `01_feature_plan.md` follow `document_skeleton.chapters` and `appendices` in [layer_axis_map.yaml](../../../../capability/feature-planning/steps/layer_axis_map.yaml). Chapters identify implementation owners and contain their layer subsections. The same declaration defines `owner_groups.groups` and `route`. Maintain the complete structure there.

- **Use `##` for chapters, `###` for procedure lanes and layer subsections, and `####` for items within a subsection.** If nested one level deeper, the outline would show each layer as belonging to a procedure.
- **Place UE chapters before network chapters.** UE implementers are the primary readers.
- **Route layer items by `owner_groups.route`.** Routing can use a specific actor, axis owner, or fallback. For generic actors routed by axis ownership, the actor and owner must share the same `side` (`_route_owner()` in `synthesize.py`). The same layer may appear in multiple chapters, each with that owner's items.
- **Use the declared standards concept in each layer subsection heading.** `plan_doc.axis_id_of_title()` looks it up against `standard_concept` in `layer_axis_map.yaml` and still recognizes legacy headings with a backticked axis ID. Check the set of identified axes even when an axis appears under multiple owners.
- **Appendix B is the terminology crosswalk.** It explains 3GPP acronyms and project terms in the development team's vocabulary. It is exempt from the reader-vocabulary check. Titles and order follow `document_skeleton.appendices`.

### Procedure lanes

Step 2 resolves what is exchanged. Synthesis explains implementation order in the procedure-lane section of the `flow` chapter in `document_skeleton.chapters`. Each layer subsection remains self-contained. Sequence across layers belongs in this separate chapter.

**Use one lane per trigger.** A feature can have several procedures that start under different conditions. If they are merged, engineers cannot identify the start and end of their procedure. The trigger and subsequent sequence determine the lane.

Each lane has these parts.

| Location | Content | When unavailable |
|---|---|---|
| Lane name | Identify the procedure by its trigger | Indistinguishable names hide lanes in the table of contents |
| Trigger | What starts the procedure, plus the chunkId defining that condition | Declare a lane only with evidence, because separating lanes is itself a claim |
| Step table | Columns declared by `procedure_order.step_table.columns` | If evidence is unavailable, skip the table and state why. A header-only table fails |

- **Assign each step row to exactly one lane.** Otherwise readers cannot tell when the step occurs.
- **Repeat shared steps in each applicable lane.** A reference such as “same as above” leaves engineers without a complete procedure in the lane they are assigned.
- **Declare lanes in `procedure_lanes[]` in `synthesis.json`.** The code reads that declaration. Hardcoded lane names do not generalize to another feature.
- **Read order evidence from the fixed layer set in `procedure_order.sources` in `layer_axis_map.yaml`.** Its selection follows stable specification roles such as Stage 2 descriptions, architectural procedures, and test procedures.
- **Use the script to bring evidence together.** It leaves step prose PENDING. Interpreting the chronological order requires reading the cited content.
- **Use `exchange_means` IDs in the exchange-method column.** A fixed vocabulary keeps labels comparable across cases.
- **If no source layer yielded evidence, omit the step table and make the gap explicit.** This indicates that cross-layer ordering could not be established, not that the feature has no procedure.
- **Keep source excerpts in the layer subsections.** Add the required chunkId to triggers and steps here and point to the related subsection. Repeating the evidence text creates two versions that can diverge.
- Layers not named by the declaration can still carry order evidence within their own layer. The declaration only sets where to read sequence *across* layers.

### Layer subsection template

Use the same structure for each case so owners can find their section easily. The following is the literal Korean renderer-facing template.

```
### 2.3 <선언된 standard_concept> (<대상 spec>)[ — <경계 수식어>]

근거 상태: 표준 근거 있음

#### 해야 하는 동작

##### Rel-18 기본

- **[UE-RRC]** <행위 서술> — `<chunkId>`

##### Rel-19 확장 (Rel-18 대비 delta)

- **[UE-RRC]** <Rel-18 대비 더해진 것> — `<chunkId>`

#### 규정 값

| 항목 | 최소 | 최대 | 단위 | 근거 |
| --- | --- | --- | --- | --- |
| <항목> | 1 | 8 | 개 | `<chunkId>` |
| <항목> | 규정 없음 | 8 | 개 | `<chunkId>` |

#### 완료 판정

| 판정 대상 | Path · 단계 | 판정 | 관측 항목 | 근거 |
| --- | --- | --- | --- | --- |
| 절차 | <갈래 이름 · 단계 번호> | 성공 | <관측 가능한 시점> | `<chunkId>` |
| 절차 | <갈래 이름 · 단계 번호> | 실패 | <관측 가능한 시점> | `<chunkId>` |
| 구현 | 해당 없음 | 성공 | <적합성 시험 케이스 · 규범 요구치> | `<chunkId>` |
| 구현 | 해당 없음 | 실패 | <시험 실패 조건 · 요구치 위반> | `<chunkId>` |

#### 주고받는 데이터

| # | 앵커 | 종류 | 채택 갈래 | 잇는 레이어 | 근거 chunk |
| ---: | --- | --- | --- | --- | --- |
| 1 | <앵커> | <exchange_means id> | anchor (`<어휘>`) | `<상대 레이어 ID>` | `<chunkId>` |

> 교환 수단 `<id>` · 방향 <방향>

#### 표준 근거

| # | spec · 절 | chunk ID | 검색 방식 | score | 질의 |
| ---: | --- | --- | --- | ---: | --- |
| 1 | <spec> §<절> | `<chunkId>` | semantic | 0.5444 | `<질의>` |

> 상위 <N>건 / 채택 <M>건 — 직렬화된 근거는 `retrieval_log.json`의 `axes[].probes[].hits`, 생략·드롭 집계는 `axes[].serialized`, 원래 Step 입력 위치·해시는 `truncation.sources`에서 확인합니다.

#### 구현 전제

<산문>

#### 확인 필요

<산문>
```

The format rules below match the auditors and gates.

- **Use `####` subheadings for the seven items.** An indented plain-text line can merge with neighboring text in Markdown and obscure the distinction between evidence and exchanged data. The auditor's `section_labels()` accepts subheadings from `#### ` through `###### ` and short unindented standalone lines.
- **Keep the evidence status as plain text: `근거 상태: <표기>`.** Bold or backticks prevent the auditor from recognizing the status and therefore the subsection. Use one of the five values in `audience_vocabulary.verdict_surface`. Keep tokens such as `recovered` in `retrieval_log.json`.
- **Start each action with `- **[<주체>]** `.** An actor tag makes the implementation owner clear. The allowed tags are in `normative_actors[].surface`. Check both the declared default axes and the axes where retrieved prose establishes that actor as the normative subject.
- **Separate release-specific actions under `#####` headings in ascending order.** Establish the baseline first, then state what changes. Confirm release from the chunkId infix (`release_attribution.chunk_infix`), identifier registry, and edition evidence from the retrieved body. Leave the release unspecified if the evidence does not establish it.
- **Use the declared vocabulary in the numeric bounds.** The `최소` and `최대` cells accept a number, `규정 없음` (not specified), or `근거 못 찾음` (no evidence found). A blank or dash hides the distinction between an implementation choice and an open research question. Preserve ASN.1 range constraints.
- **Use `근거 못 찾음` only after a search.** Without a matching probe in `retrieval_log.json`, the value is uninvestigated.
- **Pair success and failure criteria.** Engineers need both to implement the behavior and design tests.
- **Use tables for fixed-column lists.** Keep evidence and join rows in tables. Add notes and counts in a separate blockquote (`> `) so they are distinct from claims.
- **Add the scope qualifier once.** In prose and cells use a form such as `37.340 (적재 범위 밖)`. In headings, where the specification is already in parentheses, put the qualifier after the closing parenthesis and a dash. In either form the marker stays on the same line, preserving the boundary gate's proximity check (`PROXIMITY_LINES`).

For a layer with missing evidence, follow the evidence status with the basis for the gap: census counts, measured collection absence, or unexhausted branches. Retain the headings for inapplicable items and put “해당 없음” with the reason. An omitted heading does not distinguish an inapplicable item from an unexamined one.

### What `synthesis.json` declares

This file records judgments the synthesizing agent made after reading the citations. The renderer reads the declarations to produce the plan, and the gates inspect the resulting plan. Keep these judgments in the case inputs so they can be made afresh for another feature.

| Field | Content | When missing |
|---|---|---|
| `definition` | String array with the feature definition in `00_feature_scope.md` | The definition stays at the 〔합성 대기〕 placeholder |
| `release_scope` | String array defining included releases and additions by release | The release section remains pending and readers cannot distinguish the R18 baseline from R19 additions |
| `out_of_scope` | String array with prose to append after the generated table of unrecovered axes and internal information | Only the table renders, without a document-level explanation |
| `evidence_bindings` | For the same chunkId with actual used evidence in several collections, `{chunkId: {collection, body_sha256}}`. Hash the UTF-8 bytes of the selected retrieved prose. The table, ledger, and index share the selection | An ambiguous collection stops synthesis. Unretrieved or dropped evidence remains ineligible even when explicitly named |
| `procedure_lanes[]` | `{id, name, trigger, trigger_evidence, side, steps[]}`. `trigger_evidence` requires a chunkId | No lanes are created and steps merge into one sequence |
| `axes[].actions[]` | `{actor, release, text, evidence}`. Use `normative_actors[].surface` for `actor` and `Rel-NN` or `null` for `release` | Items render without actor and release |
| `axes[].bounds[]` | `{item, min, max, unit, evidence}`. `min` and `max` are numbers, `규정 없음`, or `근거 못 찾음` | The values table is empty or reverts to showing just one bound |
| `axes[].completion[]` | `{reading, outcome, observation, evidence}`. `reading` ∈ {절차, 구현}, `outcome` ∈ {성공, 실패} | The completion block does not render or combines runtime observation and implementation completion in one cell |
| `axes[].premise` and `axes[].open_items` | Prose on implementation prerequisites and open items | The items render as “해당 없음” |
| `appendix_terms[]` | `{term, meaning}` for Appendix B | Readers encounter acronyms without definitions |

Synthesis populates the following fields in `retrieval_log.json`.

| Field | Content |
|---|---|
| `provenance.pipeline` | Pipeline entry-point path. Compare input and output hashes and run records to establish whether it actually ran |
| `provenance.answer_sha256` | SHA-256 of the `01_feature_plan.md` body |
| `provenance.regenerated` | Whether the case was regenerated |
| `evidence_bindings` | Persisted collection selection verified against actual used hits and SHA-256 of the body. Other retrieval records for the same chunkId stay at their original locations |
| `wi_binding.evidence[]` | Step 3 recount of `tdocs` and `crs` by WG. Step 0's counts in the same shape remain in the Step 0 log |
| `axes[].identity_term_count` | Number of feature identity terms that the axis actually **searched**, including additional Step 1 terms. Zero explains why the axis has no citations or joins. Step 0 terms, not this count's term set, govern join acceptance. See `step_2_cross_layer_join.md` |
| `axes[].serialized` | Axis-level serialization counts `{used_hits, omitted_duplicate, omitted_over_top, dropped_hits, census_rows, census_omitted}` |
| `axes[].probes[].omitted` | Probe-level truncation counts `{used_duplicate_chunkid, used_over_effective_top, dropped, rule}`. `rule` identifies the entry in `truncation` describing the omission |
| `cross_layer_joins[].identity` | Branch and term supporting join acceptance for this feature, `{tier, term, axis?, chunkId?}`. `tier` is `anchor` when the anchor itself is an identity term, or `span` when a cited body span contains it |
| `cross_layer_joins[].pairs[].pairs_in_axis` | Number represented after choosing one pair per axis. Prefer a span containing the identity term that justified acceptance, otherwise the shortest verbatim span |
| `truncation.effective_top` and `effective_top_source` | Effective top-k and the contract that determines it. Without the source, readers cannot tell whether the bound was arbitrary |
| `truncation.hits`, `census`, `joins`, and `study` | Each truncation rule states what was retained and omitted |
| `truncation.totals` | Totals across all axes `{used_hits, omitted_duplicate, omitted_over_top, dropped_hits, census_omitted}` |
| `truncation.join_triage` | Counts for excluded joins, `generic_anchor_joins{count, by_kind, reason, sample}` and `rejected_anchors{count, by_reason}` |
| `truncation.sources` | `{path, bytes, sha256}` per intermediate output, so a recipient with the final log can compare the originals |

The sections of `02_evidence_ledger.md` appear below with their literal output titles. A contents list with row counts helps readers navigate even a ledger thousands of rows long.

| Section | Unit per row | Split by axis? |
|---|---|---|
| `graph — WI 연결과 활동량` | TDoc and CR counts by WG, CR-to-section coverage | No. Counts are per WI |
| `chunk — 축별 회수 근거` | One retrieved chunk | Yes, with `### <축 이름> \`<축 ID>\`` for each axis |
| `chunk — 크로스레이어 조인` | One accepted join | Yes, with the same axis heading |
| `chunk — 스터디(제안·평가·합의·미결)` | One study deliberation item | No |
| `web — 외부 회수` | One external source | No. State when there are zero records. Use `### <번호>. 공백 \`<gap_id>\` — 조건 <①/②> · 축 \`<축 ID>\`` per record |
| `드롭 회계` | Axis-level serialization counts plus join, anchor, and study counts and drop reasons | Put all axis counts in one table |

If a value is fixed throughout a section, move it out of the table and into a section-opening blockquote. Repeating the evidence type and axis ID on every row makes it harder to compare claims and excerpts.

| Column | Content | Where |
|---|---|---|
| Claim | What the evidence covers and why it was kept. Read the original to assess whether it supports an assertion | Sections by evidence type |
| Chunk ID | Identifier for `chunk` evidence | Retrieval, joins, and study |
| Verbatim | String taken directly from the chunk **body**. Payload metadata such as `sectionTitle` is not verbatim body evidence | Retrieval and joins. Web uses blocks instead of columns |
| Location | Specification and clause numbers, or counting conditions for graph evidence | Retrieval, graph, and study |
| Basis for acceptance | The term and branch (`anchor` or `span`) that justify the join | Joins |
| Evidence type and axis | `chunk`, `graph`, or `web`, and axis ID | **Section-opening blockquote**, not a column |

Use one block per web record to preserve lines across headings, paragraphs, and notes. List the reason for external lookup, the source, and who retrieved it. Put the verbatim excerpt in a blockquote with blank quoted lines (`>`) where line boundaries need to survive rendering.

The study section has no verbatim column. Role classification matches a cue case-insensitively. A cue can therefore differ from the actual prose, so quoting it as verbatim can introduce text not present in the source. Retrieve the body again by chunkId when you need an exact excerpt.

### What each reader needs

Each reading path below should be complete. If an engineer needs another section to act on their own section, the latter is not self-contained.

| Reader | Read | Question it answers |
|---|---|---|
| Layer implementer | Scope boundary in `00` and the layer subsection in their owner's chapter | What must I implement, and what must already be in place? |
| Adjacent-layer implementer | Data exchanged in the other layer's subsection | What do I send or receive, and to or from whom? |
| Integration or system engineer | Procedure lanes in `flow` | Which triggers start the feature's procedures, and which layer acts first in each? |
| Implementer targeting one release | Earlier-release subsections, then their deltas | What belongs to my target release, and what is added later? |
| Test or verification engineer | Completion criteria and specified values in each relevant subsection | How do I distinguish success from failure? |
| Reviewer | Claim in `01` and evidence in `02` | Which clause and chunk support the claim? |
| Reproducer | `retrieval_log.json` | Do the same inputs reproduce the result? |

## Failure modes and boundaries

- **Regenerate rather than hand-edit final outputs.**
  Correct the inputs and regenerate the plan, scope, and ledger together. Edits to final files cannot be reproduced from the recorded inputs and do not match the generation path or body hash.
  - **Use critique as new input.** Incorporate a finding into the probe, axis, or query, then rebuild the case.
  - **Keep one current output set** in the case directory. Preserve the necessary original evidence, retrieval evidence, and existing version history rather than creating cleanup copies. Frozen measurement inputs and outputs follow their own preservation contract.
  - **The audit recomputes `provenance.answer_sha256`.** A mismatch with the body is a blocking FAIL. Regeneration computes the new body's hash.
  - Regenerate `00_feature_scope.md` and `02_evidence_ledger.md` along with the plan rather than fixing them manually.
- **Check categorical claims before closing them.**
  Dismissing an axis or a premise requires source evidence from the relevant scope. Complete the evidence check or document alternative readings before concluding absence, equivalence, or applicability.
  - **Name the deciding quantity.** Cite the clause defining the value that decides the question and check that value.
  - **Or branch into supported readings.** If there are two plausible interpretations, explain the consequence of each.
  - A calculation made elsewhere does not exempt this claim from the check it requires.
  - A related technology does not settle the premise presented in the question. Address it directly or separate the readings.

  Use this table for common cases.

  | Closing claim | Problem | What to do |
  |---|---|---|
  | “There is no such rule” | Promotes a search miss to absence of a rule | Report the census as a miss under the tested scope and terms. To claim absence, find normative prose that explicitly establishes it. Until then use `근거 못 찾음` |
  | “The premise is wrong” | Dismisses the premise without addressing it | Consider a reading under which the premise holds and give its consequence |
  | “This is irrelevant to the axis” | Promotes an axis gap to layer irrelevance | Check whether a higher-level procedure normatively invokes the layer, and record a join if it does |
  | “They are effectively the same” | Hides a rule-level difference behind one value | Cite both rules and explain when they differ |
  | “Even the worst case is fine” | Uses an average case in place of the worst case | Name and calculate the worst case |
  | “This corner case never occurs” | Dismisses it without checking when it occurs | Find the clause defining the conditions, or leave it open |

  A quick verdict with no exceptions merits a final pass against the table.
- **Describe gaps without filling them with background knowledge.** A sentence such as “typically in these cases” is not evidence for the missing axis. Say what would let the investigation proceed.
- **Preserve the evidence verdict.** A weakly supported axis does not become `recovered` for convenience. Taking one hit from an `absent` axis to add a join is a common route to that error.
- **Distinguish `absent` from `out_of_corpus`.** A source that was never loaded cannot support a census finding. Calling a searched but missing item out of scope hides the obligation to establish the absence.
- **Stop at the standards boundary.** Describing internal modules, ownership, or effort requires an internal module map joined to the case.
- **Extract literal spans only from prose in declared candidate body fields.** Use serialized `asn1` objects for term matching only. Payload metadata used as body evidence causes a blocking FAIL.
- **Require real joins.** Both chunk bodies must contain the anchor verbatim, and the two chunkIds must be recorded. Two real pieces of evidence do not by themselves establish a relationship.
- **Keep investigated gaps visible.** Include the affected axis so readers can see what has and has not been established.
- **Make each section self-contained.** Repeat the minimum needed for the reader to act without consulting a different section.
- **Open every subsection with its evidence status.** Readers need it before encountering claims.
- **Tag each action's actor.** The UE chapter alone does not identify the responsible layer.
- **Use the actor given by the normative prose.** When a higher-layer spec delegates a behavior, the lower layer is the actor even though the evidence was retrieved from the higher-layer spec.
- **Document both ends of each numeric constraint.** If the standard omits an endpoint, use `규정 없음`. If the search did not recover it, use `근거 못 찾음`.
- **Include completion criteria wherever target normative evidence exists.** Pair success and failure for both procedure and implementation so the implementer can read the test conditions and definition of done.
- **Separate releases.** If cited evidence lacks a release infix, check the identifier registry and edition in the retrieved body before attributing it to a release.
- **Use the development team's vocabulary.** Keep project-specific terms and machine verdict tokens out of body prose. Define unavoidable terms in Appendix B.
- **Keep an unverified seed unconfirmed.** This applies when `catalog_seed.validated:false`.
- **Ground release claims.** An asserted release without `wi_binding.release` fails the gate.
- **Check drop accounting.** Compare the ledger and synthesis-log counts, then return to the original step input for individual decisions and reasons. Totals alone cannot reconstruct those decisions.
- **Separate corpus and web evidence.** Keep them in separate sentences and ledger locations. Attribute claims supported only by web evidence.
- **Use TR evidence as study context.** Candidates, evaluations, and discussions explain the background and remaining questions. Normative claims need TS evidence.
- **Send new retrieval to the source step.** Evidence attached during synthesis would have no reproducible probe entry.
- **Keep each statement in its own output.** Duplicating prose in `00` and `01` lets regenerated versions diverge.
- **Follow the declared structure.** `document_skeleton` in `layer_axis_map.yaml` defines chapters and `axes` defines layer-subsection order. This keeps cases comparable and lets readers and checks find the same structure in each case.

### Regenerating a case

When a finding requires a correction, follow this sequence. Regenerate the final files from corrected inputs.

1. Turn the critique into an input. Identify the affected axis, claim, and reason, and decide whether to change probe terms, the query, or axis scope. Submit changes to persisted synthesis input (`synthesis.json`) as a **promotion delta**. [`promote_case.py`](../../../../../scripts/capability/feature-planning/promote_case.py) applies it to the input. If the lane order changes, update completion references with it. By default, write a new directory with a new case ID. To correct unfrozen current input in place, pass the same directory to `--from` and `--to` and specify `--in-place --expected-sha256 <검토한 synthesis.json의 SHA256>`. An input changed since review is left untouched.

   - `axis_open_items` replaces unresolved items by axis, keeping retrieval evidence and axis verdicts.
   - `glossary_meanings` takes an object keyed by existing terms. Each key must match exactly one term, whose meaning is replaced by a nonempty string. New or duplicate terms and empty definitions are refused. Other fields stay unchanged.
   - `axis_completion_observations` takes `expected_count` and `rows` per axis. Specify the one-based `row`, complete previous row as `expected`, and new `observation`. When the count and row match, only the observation changes. Evidence, actor, references, and other outcomes remain. This can correct a NOTE recommendation that was rendered as a shall obligation after checking the source. Duplicate rows, blank replacements, and extra fields are refused.
   - `lane_step_texts` uses the same contract by lane ID and changes only `text`, preserving count, order, and evidence.
   - `axis_bounds_deduplicate` compares the full existing `bounds` array by axis and removes only rows identical in every field. Rows with different sources, actors, or conditions stay.
   - `axis_bounds_corrections` checks `expected_count` and `rows` by axis. Each row supplies `row`, complete `expected`, and `changes`. Only `unit` and `novelty` may change. Values, evidence, and actors remain.
   - `axis_premises` takes the prior premise array as `expected` and an equally sized array of `replacement` strings by axis.
   - `open_decision_corrections` checks all previous `open_decisions` against `expected` and takes an equally sized `replacement` array. Only the question, reason category, and evidence can change. Keep the owner, deciding actor, and other fields. Add evidence only after checking the actual stored source.
   - To establish when a value was introduced, `novelty` records `a`, `b`, `rule`, `comparison.before`, and `comparison.after`. The comparisons use distinct `version` values and `evidence` arrays drawn from the value row's evidence. If the evidence establishes only a fixed bit width or whether a field appears under a configuration, keep `verdict: undecided`.

   Generate the body in the next step. The module docstring defines the delta format.
2. Rerun from the affected step. Start at the sweep for a retrieval issue, or at synthesis for a prose issue.
3. Rebuild all four files. Updating only `01` would let `00` and `02` diverge.
4. Keep one current output set in the case directory and preserve the underlying source evidence, retrieval evidence, and existing history.
5. Set `provenance.regenerated` and update `provenance.answer_sha256` to the new body hash.
6. Rerun every gate and have a separate agent independently re-derive the results. Regenerated outputs meet the same verification requirements.

The procedure step's `artifact_mentions` array consists of `{kind, name, role, verbatim}`. It accepts only the `background` and `not_used` roles. `verbatim` must occur exactly once in the step's `text` and contain the named artifact exactly once. Duplicate or overlapping spans and undeclared keys or kinds are refused. The use table excludes only this occurrence; it retains the step narrative and evidence, actual use of the same name elsewhere, and other unresolved names. The `lane_artifact_mentions` delta takes `expected_count` and `rows` per lane. Each row specifies only `row`, the entire existing step as `expected`, and the new `artifact_mentions`. Only that field changes when all steps, counts, and declarations agree. Background and unused names still appear with their roles, but do not count toward resolution or actual use. `lane_step_participants` uses the same full-step and count check to correct only `actor` and `peer`, validating both against existing actor declarations.

## Verification

1. **Run all case gates.** Run each gate accepting `--case-dir` in [`process.md`](process.md) §4 and §4.1. Exit code 0 means no blocking FAIL. Read the output for each PASS, FAIL, or SKIP and the scope of its verdict. Maintain the command list in that table when adding a gate.

   The gates look at three things: whether retrieval scope agrees with the verdict evidence (axis retrieval, corpus boundary, WI binding); whether the results are presented so readers can understand and act on them (reader contract, decidability, outputs, constant columns, absence wording, Korean phrasing); and whether ledger excerpts exist in the corpus (span provenance). Span provenance, release evidence in the reader contract, and corpus-partition checks use live queries. Failed queries retain a FAIL on the affected check.

2. **Re-derive independently.** After synthesis, ask a separate agent to derive the results from the same inputs and procedure.
   - Withhold the plan itself. Showing it would check agreement, not reproducibility.
   - Compare the axis assignments: which were `recovered`, where evidence was missing, and which joins were established.
   - Resolve disagreements with the evidence. If the plan was wrong, regenerate it.
   - Do both an author reread and an independent review. The reread catches omissions and discrepancies between artifacts. For independent review, a separate agent that has not seen the plan must derive axis and join decisions from the same inputs and procedure and compare them with the source. Rereading cannot substitute for that.

3. **Trace citations to the ledger and back.** Find each plan citation in the ledger and check whether its excerpt supports the claim. `span.body_citations_in_ledger` checks membership of plan chunkIds in ledger identifiers. Consider the ledger's separate roles, including graph facts, other evidence, and omitted-hit counts. A ledger row need not repeat a plan sentence.

4. **Verify span sources.** Find each verbatim ledger span in the body of its chunkId. If missing, compare collection, chunkId, body edition, and cited string. Check that titles and IE names from metadata were not used in place of body spans, and leave an exact match unconfirmed until verified. `check_feature_span_provenance.py` checks every record: `ledger.receipt_resolvable` resolves the collection from the source record; `ledger.chunk_present` finds the chunkId in the corpus; `ledger.span_in_body` tests the exact span against the body; and `axis.verdict_grounded` compares body identity terms with the retrieval verdict. Human or agent review still must determine whether the cited words support the claim made for that axis.

5. **Read each section on its own.** Check that an engineer can start without another section and that acronyms unfamiliar outside the layer are defined.

6. **Compare hashes.** Recompute SHA-256 of the plan body and compare it with `provenance.answer_sha256`. Investigate the versions and recording if they differ. A mismatch is a blocking FAIL regardless of `provenance.regenerated`. Matching hashes and flags alone do not prove regeneration ran. Check the inputs, outputs, and execution record as well.

7. **Check the boundary.** Look for estimates of internal modules, ownership, and effort in the plan and ledger. Verify the basis for any such statement. Remove unsupported statements beyond the corpus boundary.

8. **Compare the complete axis sets.** Match the set of layer IDs under `axes` in `layer_axis_map.yaml` to those found in subsection headings by `plan_doc.axis_sections()`. It uses `standard_concept` and accepts legacy backticked IDs. Compare sets, not counts, because some layers belong in both UE and network chapters. An omitted axis is unreviewed. An undeclared ID is a typo or missing from the authoritative axis declaration.

9. **Trace joins both ways.** Find every statement in a subsection's data-exchange table in `cross_layer_joins[]`. Downgrade unconfirmed interfaces to candidates or remove them. Check for accepted anchors missing from every relevant subsection.

10. **Compare evidence-gap wording.** Read the retrieval verdict alongside the presence of target normative body evidence. Check the declared reader wording against the subsection opening and summary table. A `recovered` verdict without target normative body evidence uses `no_own_body_state`, preserving the retrieval verdict but distinguishing what the reader can rely on.

11. **Check for duplicate prose.** Consolidate any statement duplicated between `00` and `01` to avoid divergence after regeneration.

12. **Review categorical conclusions.** Compare them with the overclaim table. Check that each has the required evidence. If it does not, explain the alternate readings or remove the claim.

13. **Check acronym definitions.** In each subsection, define acronyms a reader outside that layer may not know.

14. **Check actors against the cited text.** Re-read each action's cited body. If it delegates the action, credit the responsible layer. A mismatch between the actor's owner and the subsection's chapter indicates incorrect routing.

15. **Check both bounds.** Review the `최소` and `최대` columns for blanks and dashes. For `근거 못 찾음`, confirm a matching probe in `retrieval_log.json`. Without one, mark the field uninvestigated and run that probe.

16. **Check paired completion criteria.** Each subsection with target normative body evidence must cover procedure and implementation, each with paired success and failure criteria. Use observable events or values.

17. **Check release separation.** When cited evidence includes different release infixes, confirm the narrative distinguishes releases, starts with the earliest, and gives only the delta later.

18. **Check reader-facing language.** Search the body for project-specific jargon and machine verdict tokens. Outside Appendix B, replace them with terms the audience uses.

### What does not count as verification

- An author reread presented as independent re-derivation.
- Agreement from a reviewer shown the plan.
- All gates exiting 0 presented as proof that the content is correct. They check structured contracts, not whether the claims are true.
- Matching verdicts by themselves. Both derivations can share a wrong premise. Confirm that the separate agent retrieved the inputs independently.

## Relationship with other steps

Keep earlier decisions in their source steps. If the binding is wrong, send it to Step 0. If the axis verdict is wrong, send it to the sweep. Overriding an earlier decision during synthesis can create a mismatch between the plan and ledger that only human review catches.

State which claim needs evidence, on which axis, and why. Sending it back with “insufficient evidence” alone can lead to the same retrieval being repeated.

## Next step

When feedback arrives, follow [`../flywheel/process/improvement_loop.md`](../flywheel/process/improvement_loop.md). Improve the inputs and regenerate the case.

The improvement loop determines whether the finding is case-specific or likely to recur. For recurring classes, update the rules in this document and the matching gate together rather than editing only the case output.
