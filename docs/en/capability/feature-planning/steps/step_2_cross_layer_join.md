# Step 2 — Connect layers using standard identifiers

**English** · [한국어](../../../../capability/feature-planning/steps/step_2_cross_layer_join.md)

> See [`process.md`](process.md) for the workflow and output contract, [`glossary.md`](glossary.md) for terms, and [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) for the machine-readable contract.

## Purpose

Keep the relationships between chunks from different Step 1 axes that standard identifiers can establish. A design statement about how PHY information drives MAC behavior needs evidence for the link itself. This step records that evidence.

A join requires an explicit reference in one clause to the other side's identifier. [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) defines the authoritative `join_rule`. The identifier must appear verbatim in both chunk bodies, and the two chunk IDs must be recorded. Shared feature vocabulary, neighboring clause numbers, and similar wording do not establish a join.

Two real passages can still be connected by an unsupported relationship. Checking the relationship itself keeps such links out of the design.

**A confirmed join and an axis verdict are separate facts.** A higher-level procedure can call a generic procedure in an axis whose TS text contains none of the feature identity terms. Preserve the verified join while keeping that axis `absent` or `inconclusive` as appropriate. A confirmed join on its own does not justify changing the axis to `recovered`.

This step answers three questions.

- **What connects the layers?** Identify the IE, MAC CE, field, or clause reference.
- **Where is it defined and used?** Identify the direction from the defining axis to the consuming axis.
- **Which connections still lack evidence?** Keep them as candidates.

In the plan, these become an interface statement, the boundary between implementation responsibilities, and an open research item. Writing them separately keeps evidence and pending work distinct.

Synthesis is responsible for design implications such as implementation order. See the procedure-order section of [step_5_synthesis.md](step_5_synthesis.md). It appears as `## 절차 순서 (MSC)` in `01_feature_plan.md`. Accepted joins populate its table of points of contact between axes.

## What is automated today

[`cross_layer_join.py`](../../../../../scripts/capability/feature-planning/cross_layer_join.py) gathers the body text of Step 1 `used` hits by axis, collection, and `chunkId`. When it finds an anchor in two or more axes, it records a span and location evidence. Hits with the same axis and chunk ID in different collections remain separate inputs. Missing text in one collection does not obscure text in another.

This automatic record alone does not establish citation direction, definition and use roles, or release consistency. The procedures and checks below are needed to support those claims. Current `join()` records a `clause_citation` only when the same anchor is in the inputs for both axes. It does not retrieve the other side separately when that side has no feature vocabulary.

## Inputs

| Input | Location | Purpose |
|---|---|---|
| `used` hits in `axes[]` | `step1_layer_sweep.json` | Population for join candidates, identified by chunk ID and collection |
| Chunk text | Step 1 body cache, or Qdrant when absent | Sole source for anchors and verbatim spans |
| Allowed anchor types | [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) `anchor_identifier_kinds` | Five recognized types |
| Join rule | `join_rule` in the same YAML | Conditions for a join and span restrictions |
| Exchange mechanisms | `exchange_means` in the same YAML | Use declared IDs for classification |
| Text field contract | `collection_contracts` in the same YAML | Declared string body fields such as `text`, `content`, and `description`. An `asn1` object is structured data, not body text |
| Explanations and examples | [`glossary.md`](glossary.md) §2 and §3 | Exchange mechanisms, joins, and anchors |

Candidate inputs come from `used` hits. To use a hit previously marked `dropped`, return to Step 1 to revise its `disposition` and reason before extracting anchors from it.

Read the Step 1 body cache for the specific collection. When a body is missing there, fetch it again from that same collection. Exact spans come from stored or re-fetched text, never from memory, summaries, or another collection's text for the same chunk ID.

To regenerate using saved bodies only, use `--offline --expected-sha256 <검토한 Step 2 파일 SHA256>`, with the reviewed Step 2 file's SHA-256. A missing cached body stops the run without fetching. If the producer, axis map, Step 1, cache, or output to be overwritten changes during execution, the run does not publish the output. `classification_provenance` records actual input hashes and whether the run was offline.

The collections depend on the configured axes. TS clause and ASN.1 collections are the main sources. Conformance clauses often supply the citing side of a `clause_citation`. When using a CR span, record any pending change as CR evidence rather than current TS text. Use the body contract in YAML rather than hard-coding collection names.

## Procedure

### Identify anchors

1. **Collect candidate anchors.** Extract identifiers from `used` hit bodies. The five recognized types are listed below.

   | Type | Typical axis | Form |
   |---|---|---|
   | ASN.1 IE or field name | `rrc` and `ue_capability` | IE name such as `LTM-Config-r18` |
   | MAC CE name | `mac` | Named control element in the form “… MAC CE” |
   | DCI format or field name | `phy_channels` | Format number plus its field or conditional IE |
   | Clause reference | `conformance` to a higher-level axis | Reference such as “TS 38.331 §…” |
   | Signaling message or procedure name | `ng_ran_interfaces` | F1AP or XnAP messages and IEs |

2. **Preserve the exact form.** Keep case, hyphens, and `-rNN` release suffixes as they appear. Normalized forms can broaden probes, while join decisions and recorded spans use the original. Removing a suffix can silently match a same-name IE from another release.

3. **Check the definition.** Distinguish a definition from a mention in each chunk. Some identifiers have no definition chunk (see the Step 1 note on `ue_capability`). Use the identifier's own definition to say where it is defined. A mention can establish a join without establishing its definition location or granularity.

4. **Check each identifier on its own.** A related identifier's definition location is not evidence of this identifier's location.

5. **Prioritize anchors already found in multiple axes.** They need less retrieval than single-axis candidates. Keep deferred candidates on the list and revisit them after using up higher-priority candidates.

### Find the other side

6. **Search another axis.** Use the anchor as a probe term for the Step 1 second pass (group ③). Keep the retrieved results once in Step 1's `axes[]`. This step decides whether they form a join.

7. **Determine citation direction.** Identify which body refers to which identifier. An RRM requirement naming a capability as a condition and a capability definition referring to an RRM clause are distinct facts. Leave the result as a candidate if its direction is unresolved.

8. **Check the reverse direction.** If you find a reference, check for a reference back. When both are present, put both sides' chunk IDs in one join's `pairs[]` and use the spans to show both directions.

### Compare and record

9. **Verify exact text.** The anchor must occur verbatim in both chunk bodies. When it appears only in the citing chunk, check whether the definition is in another specification or uses a different form before changing the target.

10. **Take spans from body text.** `planning_common.body_of` selects a prose string from the declared candidate fields. Even within a collection, points can use different fields such as `text` or `content`. An ASN.1 object can support vocabulary matching, while a verbatim span must come from retrieved prose. A span taken from metadata such as `sectionTitle` is a **blocking gate failure**. Metadata describes the chunk but does not support a claim about normative wording.

11. **Capture enough context.** Extract a sentence that contains the anchor so its function as a condition, object, or exception remains visible. Adjust span boundaries rather than paraphrasing or reproducing a whole clause.

12. **Classify the join.** Use one schema value for `kind`: `asn1_ie`, `mac_ce`, `dci_field`, `clause_citation`, or `inter_node_message`. For a message, retain the span that explicitly names it as `NAME message` and its retrieval location in `classification_evidence`, then connect other body occurrences of the same name. The reader label for `inter_node_message` is signaling message. Establish its exchange direction separately through `exchange_means` evidence. Record unclassified uppercase phrases under `rejected_anchors` with `unclassified_term` and a reason, outside joins or message evidence.

13. **Assign an exchange mechanism.** Use a declared ID from YAML `exchange_means`. The authoritative list and count stay in that file. Use the associated direction, network to UE, UE to network, or between nodes, to check the assignment.

14. **Clause citation exception.** A `clause_citation` can connect to a called axis without feature vocabulary in the generic clause. Record the called chunk ID in `pairs[]` and keep its axis verdict. An axis can lack direct feature evidence while remaining relevant to the design.

15. **Build chains one link at a time.** For multiple mechanisms, connect defining axes to consuming axes. Each link needs independent evidence. Evidence for A→B and B→C does not establish a direct A→C join. Synthesis can identify such a connection explicitly as an inference if needed.

16. **Preserve unconfirmed candidates.** A single-axis anchor is a candidate for later retrieval. Keep these and their status in a separate evidence ledger row or an axis note. Add only verified items to `cross_layer_joins[]`.

### Candidate and verification states

Record the last completed state so later cases can resume from the reason the candidate has not been verified.

| State | Evidence available | Next step | In `cross_layer_joins[]` |
|---|---|---|---|
| Candidate | Exact anchor from one axis | Retrieve the other side | No |
| Other side retrieved | Chunk with the same form in another axis | Determine direction | No |
| Direction confirmed | Which body refers to the identifier | Verify verbatim text in both chunks | No |
| Comparison complete | Body spans and a pair of chunk IDs | Complete | Yes |

Only the last state establishes a join. The earlier states do not support a confirmed link in the plan.

Some verified joins use general identifiers such as `38.214`. A valid general reference alone does not prove a feature-specific relationship. Synthesis includes joins in `cross_layer_joins[]` only when they qualify under one of these paths.

- **`anchor` path.** The exact anchor is a feature identity term linking the two axes directly.
- **`span` path.** A general anchor, such as `MAC CE` or a clause number, is supported by verbatim span evidence that contains feature identity vocabulary.

Synthesis records counts and top examples of other joins under `truncation.join_triage.generic_anchor_joins`, and counts of rejected anchors by reason under `truncation.join_triage.rejected_anchors`. One measured case had 5,451 rejected anchors. Recording exclusions distinguishes filtering from a lack of joins.

**Use only Step 0 terms for the identity decision.** Step 1's added terms can improve search and hit selection. But allowing a co-occurring general term such as `MAC CE`, `OCTET STRING`, or `CSI-ReportConfig` to decide acceptance globally would match unrelated features. Check its span-local context through the `span` path. In the measured Step 2 case with 5,203 confirmed joins, this rule retained 678 joins (`anchor` 345 and `span` 333) and classified 4,525 as general references. The previous method had retained 841. It included 179 based solely on expanded terms, with no feature vocabulary in their joins. The `span` path newly recovered 16 clause citations.

### Considerations by axis combination

The cases below describe observed patterns, not an exhaustive list of permitted combinations.

- **`rrc` and `ue_capability`.** ASN.1 naming can make unrelated identifiers look similar. Check the defining specification and clause to distinguish configuration IEs from capability fields and condition from object. A capability mention may support a join even when its definition chunk is missing.
- **`rrc` and `mac`.** RRC often configures behavior that MAC signals dynamically. A configuration IE and a MAC CE have distinct directional roles and `kind` values.
- **`rrc` or `mac` and `phy_channels`.** A DCI field may appear in prose rather than as a discrete IE name. Use the format number and field name together. Require a verbatim match in both bodies.
- **Higher-level axis and `conformance`.** A test clause often cites a higher-level requirement under the conformance requirements heading. The reverse is uncommon, so verify direction.
- **`rrc` and `ng_ran_interfaces`.** For a message carrying a UE configuration container, use `asn1_ie` if the container IE name is the anchor. Use `inter_node_message` when the anchor is the name of the message itself.
- **`rrm` and `ue_capability`.** Requirement conditions can explicitly cite capability names. If the occurrence is in an equation or table, use the full row where the condition applies when a sentence span is unavailable.
- **`rrc` and `l2_rlc_pdcp`.** A procedure can call a generic clause. Read the called axis's gap verdict together with that join.
- **Axes without anchors.** Record zero joins when the required anchor matches are absent.

### Verified join examples

Three joins were observed in the LTM case. Use them as examples of join types. Confirm each other feature's joins against its own corpus evidence.

| Citing clause | Cited identifier | Cited axis | Kind | What it shows |
|---|---|---|---|---|
| Delay formula condition in 38.133 §6.3.1.3 | `ltm-FastProcessingConfig-r18` | `ue_capability` | `asn1_ie` | The RRM requirement explicitly conditions on UE capability |
| 38.523-1 §7.1.1.3.28A | Higher-level specification clause under the conformance requirements heading | Higher-level axis corresponding to the cited specification | `clause_citation` | The test clause explicitly cites a normative clause |
| 38.331 §5.3.5.18.6 | Reference to TS 38.322 [4] | `l2_rlc_pdcp` | `clause_citation` | The RRC procedure calls a general RLC procedure |

The first two citing clauses come from lower-level axes: a requirements document refers to UE capability, and a test document points to normative material. This is a pattern in 3GPP document references rather than a requirement for all joins.

The third example shows how a called axis can retain its gap verdict for feature vocabulary while remaining relevant to design. The join records that relationship.

### Example record

```json
{"anchor":"<본문에 있던 그대로의 식별자>","kind":"asn1_ie",
 "pairs":[
   {"axis":"rrm","chunkId":"<인용하는 쪽 chunkId>","verbatim":"<앵커가 쓰인 문장>"},
   {"axis":"ue_capability","chunkId":"<정의·언급 쪽 chunkId>","verbatim":"<앵커가 나타난 문장>"}]}
```

The placeholders stand for the exact anchor and clause text from each chunk, with the ID of the citing and defining or mentioning chunk. A confirmed join needs at least two `pairs[]` entries. An anchor referenced in several axes can have more entries, each with its own body span.

## Output fields

This step provides `cross_layer_joins[]` in `retrieval_log.json`. Synthesis retains joins that meet the `anchor` or `span` criterion and moves other records to `truncation.join_triage`. The fields below describe included entries.

| Field | Contents |
|---|---|
| `cross_layer_joins[].anchor` | Exact anchor form from the body text |
| `cross_layer_joins[].kind` | `asn1_ie`, `mac_ce`, `dci_field`, `clause_citation`, or `inter_node_message` |
| `cross_layer_joins[].identity.tier` | Acceptance path: `anchor` for a feature identity anchor, `span` for a feature identity term in the join's verbatim span |
| `cross_layer_joins[].identity.term` | Feature identity term supporting acceptance, from Step 0 only |
| `cross_layer_joins[].identity.axis` and `.chunkId` | In the `span` path, the axis and chunk that contain the term |
| `cross_layer_joins[].pairs[].axis` | Axis ID present in `axes[].axis_id` |
| `cross_layer_joins[].pairs[].chunkId` | Chunk in that axis containing the anchor |
| `cross_layer_joins[].pairs[].verbatim` | Exact span from the chunk body |
| `cross_layer_joins[].pairs[].pairs_in_axis` | Number of pairs matching the anchor in that axis. The final log keeps one representative per axis, prioritizing a span with the acceptance term, then the shortest verbatim span. The count preserves how many were represented. Step 6 adds this field during serialization. It is absent from Step 2's intermediate log |

Step 2 leaves `axes[]` unchanged. If the procedure's item 6 retrieves new hits, record them in Step 1 according to its contract, including a `disposition` and a new `probes[]` entry. A join alone does not change an axis verdict.

Put the exchange mechanism in the plan and evidence ledger. It is not a schema field. `kind` and mechanism are not one-to-one, since an `asn1_ie` may describe RRC configuration or capability transfer. Use the axis information to distinguish them.

### How later steps use the joins

- Synthesis uses this array in its inter-layer interface section. Confirm a join before writing a connection there.
- The ledger expands `pairs[]` into rows with the anchor, axis, chunk ID, and exact span. Preserve the extracted string for verification.
- A connection with a gap verdict can support saying that a higher-level procedure calls an axis even when direct TS evidence for the feature was not recovered there.
- The gate compares recorded spans with chunk bodies. These records provide its inputs.

## Failures and boundaries

- **Inferred joins.** Shared feature context between two real chunks does not establish a link.
- **Metadata spans.** A span taken from a field like `sectionTitle` causes a blocking failure. Check the collection's body field contract if text is missing.
- **Anchor on one side only.** Keep such a match as a candidate until both sides are verified.
- **Join treated as axis recovery.** Preserve the axis verdict separately from join confirmation.
- **Borrowed definition.** Use the identifier's own definition for location and granularity claims.
- **Release variants.** Keep suffixes to distinguish same-name identifiers in different releases.
- **Homonyms.** An identical name can have different definitions. Check the defining clause.
- **Missing direction.** Describe who cites whom to prevent reversal in the plan.
- **Paraphrased spans.** A rewritten span fails exact comparison.
- **Wrong axis ID.** `pairs[].axis` must reference `axes[]`.
- **Overproducing joins.** An anchor in multiple axes need not create every pairing. Identify its defining axis and check which others actually reference it.
- **Unconfirmed candidates in the array.** `cross_layer_joins[]` requires text from both sides and a matching identifier.
- **Copied joins.** Recheck the evidence for each feature rather than reusing another case's joins with changed vocabulary.
- **Anchors from dropped hits.** If a drop decision was wrong, revise it in Step 1 before using the chunk.
- **Loose matches.** Case-insensitive, hyphen-stripped, or partial matches can join different identifiers. Compare original forms and explain variants in a note.
- **Anchors from memory.** Use IDs from `used` hit bodies.
- **Join counts treated as quality.** Report counts as results rather than objectives.
- **Missing intermediate links.** A chain A→B→C does not establish a direct A→C citation.
- **Zero joins treated as a defect.** Record zero and the reason where appropriate.
- **Arbitrary release copy.** For clauses with multiple stored release variants, choose within `wi_binding.release`. If multiple copies qualify, record that in a note.

## Verification

1. **Re-fetch spans.** Use `pairs[].chunkId` and check mechanically that `verbatim` occurs in the proper body field. Follow the field contract for each collection.
2. **Check metadata-only spans.** Identify strings found in metadata such as `sectionTitle` but absent in the body. This is the blocking case.
3. **Check axis references.** Every `pairs[].axis` must be in `axes[].axis_id`.
4. **Check pair counts.** Every `pairs[]` array must have at least two items.
5. **Check verdict independence.** List joins touching a gap axis and confirm the join did not change the axis to `recovered`. A join can be valid alongside a gap verdict.
6. **Check definition evidence.** A claim locating an IE definition should cite the defining chunk, rather than a mention.
7. **Check candidates were retained.** Confirm candidates from procedure item 16 are visible, so reviewers can distinguish investigated candidates from unsearched ones.
8. **Compare the ledger and final log.** Check that ledger entries correspond to `cross_layer_joins[]`. Connections in the plan without a record lack evidence. Connections collected in the log and left unused in the plan need attention as well.
9. **Check the kind enumeration.** Use the five schema values. Reassess the join itself if an entry requires an undefined value.
10. **Check releases.** Verify that each pair's chunk belongs to `wi_binding.release`. Record a reason in a note for any out-of-range evidence.
11. **Independently derive the joins.** Ask a separate session that has not seen this case's output to check whether it obtains the same anchors and pairs of chunk IDs. Re-reading one's own output is not an independent completion check.

### Reproduce the joins

Compare three things in a repeat run.

- The anchor set from the same `used` hits.
- The chunk ID pairs for the same anchors.
- The axis combinations that have no join.

Span boundaries can vary when the selected text still matches the body. Different chunk ID pairs mean different evidence and fail this reproduction check.

## Next step

[`step_3_wi_activity.md`](step_3_wi_activity.md) counts activity, contributors, and CR impact for the feature using the graph.
