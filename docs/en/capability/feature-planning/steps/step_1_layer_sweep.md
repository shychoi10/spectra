# Step 1 — Search each layer and document evidence gaps

**English** · [한국어](../../../../capability/feature-planning/steps/step_1_layer_sweep.md)

> See [`process.md`](process.md) for the workflow and output contract, [`glossary.md`](glossary.md) for terms, and [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) for the machine-readable contract.

## Purpose

Use Step 0's WI binding and feature terms to search every layer axis. For each axis, record whether evidence was recovered, absent under the search conditions, outside the loaded corpus, or still inconclusive. Support every verdict with the search record.

The sweep supplies the text and chunk IDs for later steps and creates a coverage map for the plan. A gap is a result worth reporting. Assess layer applicability separately using recovered normative text and the references confirmed in Step 2.

Marking an incomplete search as `absent` can make an applicable layer look irrelevant. The steps below keep search misses distinct from a supported absence verdict.

The authoritative list is `axes` in [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml). Add, remove, or change the specifications of an axis there. The documentation and pipeline read that declaration rather than maintaining separate lists.

The sweep answers three questions.

- **Which specification and clause** contain the feature's normative text? Record the chunk ID.
- **Which axes returned no matching evidence?** Record the search scope and the checks used to establish whether the search was complete.
- **Which axes remain inconclusive?** Identify the work needed for a verdict.

Use [`step_2_cross_layer_join.md`](step_2_cross_layer_join.md) to relate the axes, and [`step_3_wi_activity.md`](step_3_wi_activity.md) for contributing activity and CR impact. Keep design interpretation for synthesis so later checks can assess the evidence independently.

## Inputs

| Input | Location | Purpose |
|---|---|---|
| `feature_keyword` and synonyms | Step 0 output, per-WG `ontology/config/tsg/RAN/formal/RAN{N}/domain_synonyms.json` | Terms for vocabulary lanes ① and ② |
| `wi_binding` | `retrieval_log.json` | Routing hints from WG suffixes to axes, and the release range |
| Axis universe | [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml) `axes` | All axes to search, regardless of feature |
| Collection resolver | `spec_registry.collection_for_spec(spec, kind)` | Resolves `(spec, kind)` to a collection name |
| Collection contract | `collection_contracts` in the same YAML | Body fields, filters, chunk ID form, and shard rules |
| Probe vocabulary | `retrieval.probe_vocabulary` in the same YAML | Three lanes and their exhaustion rules |
| Fan-out rules | `retrieval.fanout_rules` in the same YAML | Search pitfalls that can produce a false absence |
| Census rules | `census` in the same YAML | Required format for asserting absence |
| Semantic search module | `scripts/capability/answer/answer_pipeline/board_semantic_probe.py` | Source of scored hits |
| Lexical enumeration | `layer_sweep._probe_lexical` and `_probe_census` | IE name prefix enumeration and census scroll in the current sweep, separate from vector search |

Use `spec_registry` for resolution. YAML `axes[].specs` declares the target specifications for each axis. `spec_chapter_map.yaml` and `spec_registry` resolve the WG partition and collection for each specification. Hard-coded names can silently become stale when WGs or shards change.

The sweep uses one Qdrant instance. WG prefixes select different collections on that instance. In Step 3, Neo4j instances are separate by WG, so the connection changes there.

Query with the embedding model that built the collection. A different model can produce misleading scores and hits without an exception. Choose the collection's encoder with `embedding_registry.local_encoder_for()` and embed queries locally with `embed_local()` (AGENTS.md §1.2).

`wi_binding` is a routing hint, not a prerequisite. The vocabulary sweep still runs if Step 0 returned `bound:false`. Current `run()` follows the axis map order in either case and does not reorder axes by WI suffix.

## Procedure

Prepare the sweep, search in two passes, and then finalize verdicts. Lane ③ can use results from another axis, which is why it needs a second pass.

### Preparation

1. **Load all axes.** Read the full YAML `axes` list to initialize `axes[]`. Keep every axis, including those that look unrelated, and record each verdict explicitly. The current runner keeps axis records in memory until `run()` completes and saves the Step 1 file and body cache. For interrupted runs, inspect saved outputs and run state to decide what needs repeating.

2. **Resolve collections.** Call `spec_registry.collection_for_spec()` for every `(spec, collection_kind)` combination. An axis with multiple specifications or kinds needs the full Cartesian product. For `ue_capability`, search `sections`, `capabilities`, and `ie_descriptions` together. See the measured examples in the YAML comments. The `rrc` and `ng_ran_interfaces` axes search `asn1_chunks` and `sections` for the same reason.

3. **Include shards.** Check resolved collections for a `*_p12` companion. The declared companions are `ran3_ts_sections_p12` and `ran5_ts_sections_p12`. Register the main collection and shard separately, then merge after querying.

4. **Check corpus membership.** Read the YAML `corpus_membership` declaration. Current `layer_sweep.sweep_axis` runs a census for each target. When a specification has a zero population, it checks live collections and `corpus_membership.membership` evidence. A `not_loaded` declaration alone does not skip the sweep. Record zero hits from an unloaded series as `out_of_corpus`. Supplement through separately recorded `web_reinforcement[]` when needed. That evidence belongs in the ledger phase rather than this step.

5. **Prepare the first-pass vocabulary.** Create lane ① `acronym` for the feature acronym, and lane ② `expanded_or_descriptive` for full or descriptive standard terms. Use the synonym dictionaries and verify that expanded forms occur in standard documents. An internal name or translated wording can hide whether a miss is due to the vocabulary or the scope. Pass one uses only Step 0's seed anchors for lane ③ `anchor_identifier`. Pass two adds anchors recovered from other axes (`layer_sweep.sweep_axis`).

### First pass — Lanes ① and ②, plus seed anchors for lane ③

6. **Run lexical and semantic search.** For each axis, use the census to select a representative term and matching terms. Run applicable IE prefix enumeration, census scroll, and semantic search in that order. Record `kind:"semantic"`, `query`, `collection`, and `top` in `probes[]`. Lexical enumeration uses scroll and has no similarity score. A `recovered` verdict based only on lexical hits fails the gate.

7. **Apply fan-out and filter rules in both passes.** These six pitfalls caused false absences in measured cases.
   - **Release variants.** Multiple editions of a clause can fill the top-k with duplicates. Up to three variants were observed. Deduplicate by chunk ID and then select the effective top results. YAML recommends `top≥16` based on the observed fan-out.
   - **Filtering only on `isLatest=true`.** In one case, a formula or condition existed only on a release variant (the 38.133 delay formula). Retrieve all relevant variants and take their chunk ID union.
   - **`*_p12` shard.** The shard is a full subset in one WG and overlaps only partly in the other. Query both individually and take their chunk ID union.
   - **Specification filters.** Filter TS, CR, and TR by their specification field. `tdoc_chunks` has no `specNumber`, and a filter on it returns zero results silently. Use just the number, such as `38.331`, without the `TS ` prefix. TR uses `trNumber`.
   - **Body fields.** Read the actual string body from `text` or `content` for each point. `ran5_ts_sections` has both `text` in its latest layer and `content` for older releases. Match lexical tokens with AND within a field and OR across fields. Count each point once. Serialize `asn1` and `capability` objects for structured vocabulary matching. Take verbatim evidence only from the accompanying prose `text`. Stop if two prose fields on a point disagree.
   - **Phrase matching.** Multiword phrases in MatchText can silently return zero when a phrase index is absent. Split them into AND-connected single terms.

   All six conditions can look like ordinary zero results. Check them before interpreting an empty query.

8. **Record the disposition of each hit.** Use `used` or `dropped` with a `reason`. A missing reason for a dropped hit is a blocking violation. Keep an explicit record even when dropping the top hit. Give a checkable reason, for example:
   - Duplicate of the same clause in another release, with representative chunk ID.
   - A table of contents or scope clause, confirmed by clause number, that contains no normative text.
   - An IE with the same name for a different feature, confirmed by the definition clause.
   - Matching vocabulary in a specification outside the target axis set.

9. **Extract anchors.** Use the body text from first-pass `used` hits. YAML `anchor_identifier_kinds` defines five identifier types. Current `layer_sweep.harvest_anchors` excludes clause references and extracts new candidates that contain spaces or look like an IE and co-occur with a feature identity term in the same verbatim span. Preserve the exact form, including case, hyphens, and `-rNN`. Normalize only for term expansion, not for the next step's exact comparison.

### Second pass — Lane ③

10. **Sweep again with anchors.** Add the extracted identifiers to the anchor lane and rerun axes that finished the first pass with neither `recovered` nor `out_of_corpus` (`layer_sweep.run`). Closing those two verdicts ends search for that axis. Some normative text describes IEs and fields without the feature acronym, so an anchor can recover evidence missed by acronym-only search. In one measured `phy_channels` case, `EarlyUL-SyncConfig` recovered 38.212 §7.3.1.2.1 (chunk `38.212-Rel-18-7.3.1.2.1-001`, top score 0.6063, specification census 2/461).

11. **Prioritize anchors from other axes.** For example, use an RRC IE to probe capability, RRM, conformance, and PHY, use a MAC CE to probe PHY and RRC, or use a clause citation to probe its target. Searching only the originating axis would repeat the first pass. The current code (`layer_sweep.harvest_anchors`) supplies all harvested anchors to every eligible second-pass axis and does not enforce this priority.

12. **Stop after two passes.** `layer_sweep.run` harvests anchors once after pass one and runs pass two once. Additional anchors seen on pass two do not start a third pass. The output records `harvested_anchors` and `round2_axes`.

### Finalize verdicts

13. **Run the census for each pass.** `layer_sweep.sweep_axis` reviews each target collection and all terms of the active lanes before probing that axis. Probes use a representative per lane and terms with at least one census match. Skip probes for a specification with no chunks in the population. Full-scroll the target collection to count `matched/total`. The denominator must be the total chunks for that specification, not the whole collection. Pattern-based matches can miss variants, so state them as a lower bound. Keep counts per lane to distinguish one empty lane from all three.

14. **Use the verdict table.** The schema allows only these verdicts.

    | Condition | Verdict | Enforcing check |
    |---|---|---|
    | At least one `disposition:"used"` hit has a score, and at least one credited score came from a `kind:"semantic"` probe | `recovered` | `axis.evidence_form`, `axis.semantic_evidence` |
    | All three lanes exhausted, full specification census with `matched/total`, `identity` on every census row, at least one `identity:true` row with a nonzero `total`, and **zero `matched` on every `identity:true` row** | `absent` | `axis.vocabulary_exhaustion`, `axis.evidence_form` |
    | No semantic used hits, and no target to query, an unloaded specification established by membership evidence, or all census populations zero | `out_of_corpus` | Producer `_verdict`, `axis.evidence_form` for form, and the corpus_boundary gate for membership |
    | No condition above applies, including incomplete lanes, and at least one probe is present | `inconclusive` | `axis.evidence_form` |

    Count only identity terms (`identity:true`) when interpreting `matched` for absence. Related terms (`identity:false`) such as `handover`, `source cell`, and `ID IE` do not override absence. The census matches single terms with AND, so a phrase such as `cell switch` can match unrelated co-occurrences and inflate a count (FP-R17 and FP-R19). State the restriction in `verdict_reason`.

    The table must match the gate predicate so independent reviewers can derive the same verdict. When the earlier table said only “matched 0,” a separate session reviewing only the log derived `inconclusive` for `core_network`, `idle_mobility`, and `measurements` because related-term match sums were 9,244, 469, and 428. The gate passed those axes as `absent` on identity terms. The fix was to state the same predicate in both places (FP-R23).

15. **Identify outstanding lanes.** Record which checks remain for an `inconclusive` axis. Lane ③ can remain unavailable when the feature's other axes supply no anchors. Record this directly.

16. **Check CR evidence alongside TS gaps.** CRs for the same specification may exist under a WI even if a TS body census is zero. This occurred on `multi_rat_dc`. Check cross-axis retrieval (`cr_chunks`) and Step 3 CR impact before interpreting the applicability of a specification, then add a note to the axis record.

17. **Complete every axis record.** Fill `axis_id`, `specs`, `verdict`, `probes[]`, and `census[]` for each member of `axes[]`.

### Structural lexical retrieval for TS clauses

The standard Step 1 run tries `section_ancestry_enum` after regular probes. When a P3 parent clause title exactly matches the Step 0 full feature name or a real source abbreviation–expansion pair, it queries the parent's actual direct children. It can also query all sibling clauses under the direct parent of an existing `used` hit when feature identity wording appears in both that body and a P3 ancestor title in the same source. The record keeps the original hit's collection, chunk ID, body SHA, and ancestor path. It separately records why points from older versions were excluded from the current source anchor set. Titles that merely resemble each other and clause number prefixes do not establish membership.

Bind the DOCX cover and body of one version using the official download listing and ZIP member, or a formal input pin. Without a pin containing the ZIP size and SHA, read the full official archive ZIP again and check it against the local ZIP, whether or not a listing is available. Listing HTML bytes do not identify the ZIP.

Recheck version, hierarchy, and text from that source using the P3/P7 parser readers. Record lexical evidence with `score:null` only when the existing KG's bidirectional parent relations, matching Spec version, all 11 Qdrant payload fields, and all split chunks agree. When source or version identity is unclear, record only the reason. The resulting record establishes structural membership. Read the body separately to interpret technical claims and conditions. It preserves previous semantic search, census, and `dropped` decisions, then reapplies the original `_verdict` rules. Lexical-only evidence remains `inconclusive`.

The record uses the existing Step 1 probe channel. Older versions in the same collection remain separate. This lookup is bound to the full child-clause chunk ID set designated by the current source's P7 output. Missing IDs, duplicate points for the same ID, or mismatches in any of the 11 fields cause failure.

Run from the working source root with the case's database settings. Set the absolute `PY` path as in [§2 of the user manual](../../../common/process/internal_user_manual.md#2-check-your-installation-and-build-scope). Replace `my-feature-case` with the existing case ID.

```bash
"$PY" -B scripts/capability/feature-planning/layer_sweep.py \
  --case-id "my-feature-case" --structural-only
```

This adds evidence records and body text to the existing checkpoint. It reuses successful evidence records and skips the full Steps 0–4 run and model calls. The command saves the body cache and checkpoint atomically, one file at a time. It saves the cache first, so you can rerun the command after an interruption between writes.

Use `--structural-spec "38.331"` to add results for a single specification, or repeat the option for others. This limits the new lookup while preserving the previous census, probes, and decisions for all axes. New evidence continues to identify the actual specification, source version, and complete child set.

### Fill the body cache for citations in the current ledger

If the study, definitions, or value-range retrieval records retain only metadata or excerpts, fetch the missing full text for citations in the current ledger. Set `CASE_DIR` to the active case directory. Set the two SHA-256 variables to the hashes of the reviewed `logs/capability/feature-planning/my-feature-case/step1_bodies.json` and the case directory's `retrieval_log.json`, respectively. Use the same `PY` and existing case ID as above.

```bash
"$PY" -B scripts/capability/feature-planning/layer_sweep.py \
  --case-id "my-feature-case" --cache-receipted-bodies \
  --case-dir "$CASE_DIR" \
  --expected-bodies-sha256 "$REVIEWED_BODY_CACHE_SHA256" \
  --expected-log-sha256 "$REVIEWED_RETRIEVAL_LOG_SHA256"
```

The command reads Qdrant by exact `(collection, chunkId)` and adds missing bodies to the local cache. Use it for the active ledger.

The command preserves existing cache entries, retrieval records, scores, and dispositions. It stops before saving if the lookup returns empty or conflicting bodies, or if the inputs or code change during the lookup. A new entry's `cache_fill` records the lookup time, retrieval channel, and the SHA-256 hashes of the inputs and received body. After filling the cache, regenerate the output, link its evidence, and run validation through Step 6.

### Considerations by axis

Axes use the same procedure with different collection contracts and styles of specification text. The following observed patterns explain why a zero can have different meanings.

- **`rrc`.** Search prose `sections` and `asn1_chunks` together. The ASN.1 collection is authoritative for IEs. The chunk ID form `{spec}-asn1-{IE-name}-{seq}` includes the IE name. Checking this axis early can supply identifiers for pass two.
- **`ue_capability`.** Search `sections`, `capabilities`, and `ie_descriptions`. Match vocabulary in the structured `capability` object and cite the accompanying prose `text`. Capability names can differ from configuration IE names, so search the two forms.
- **`phy_channels` and `phy_procedures`.** Normative text can use format, field, or conditional IE names without the feature acronym. Complete lane ③ before deciding that evidence is absent.
- **`ng_ran_interfaces`.** Search both F1AP and XnAP and include `asn1_chunks`. Message and IE names supply `signalling_message_or_procedure` anchors.
- **`conformance`.** Test clauses often cite a higher-level specification under a conformance requirements heading, supplying `clause_citation` anchors. A test applicability specification outside the axis list can appear only in cross-axis CR results. Report these separately from the axis result.
- **`l2_rlc_pdcp`.** A higher-level procedure calling a generic clause can be a design fact even with no clause dedicated to the feature. Keep the Step 2 join even if the axis is `absent`. Search gaps and relevance are separate.
- **`multi_rat_dc`.** TS text and CRs can occupy different partitions. This is where the parallel check in item 16 is used most often.
- **`security`.** The map declares the 33-series as `corpus_membership: not_loaded`. Check current membership as in item 4 and update the declaration when loading the series. Mark any supplemental external security evidence separately.

### Example record

This is a format example for one axis, rather than a report for a particular case.

```json
{"axis_id":"phy_channels","specs":["38.211","38.212"],"verdict":"recovered",
 "lanes_exhausted":{"acronym":true,"expanded_or_descriptive":true,"anchor_identifier":true},
 "probes":[
   {"kind":"semantic","lexical_class":"abbreviation","lane":"acronym","round":1,
    "query":"<lane 1 acronym>","collection":"ran1_ts_sections","top":16,"hits":[]},
   {"kind":"semantic","lexical_class":"anchor_identifier","lane":"anchor_identifier","round":2,
    "query":"<lane 3 anchor IE name>","collection":"ran1_ts_sections","top":16,
    "hits":[{"chunkId":"38.212-Rel-18-7.3.1.2.1-001","score":0.6063,"sectionNumber":"7.3.1.2.1",
             "disposition":"used","reason":""}]}],
 "census":[{"collection":"ran1_ts_sections","spec":"38.212","matched":2,"total":461}]}
```

The placeholders are the lane ① acronym and lane ③ anchor IE name. Keep the lane ① probe even with zero hits. It records that the acronym search missed and helps avoid repeating the same assumption later.

## Output fields

This step fills `axes[]` in `retrieval_log.json`.

| Field | Contents |
|---|---|
| `axes[].axis_id` | Exact token in YAML `axes[].id` |
| `axes[].specs` | Specifications actually queried |
| `axes[].standard_concept` | Human-readable standard concept from the axis map, used to name the plan section |
| `axes[].verdict` | `recovered`, `absent`, `out_of_corpus`, or `inconclusive` |
| `axes[].verdict_reason` | Condition supporting the verdict, including remaining lanes for `inconclusive` |
| `axes[].lanes_exhausted` | Lane IDs and exhaustion status used by the gate |
| `axes[].probes[].kind` | `semantic` or `lexical`. A `recovered` verdict needs at least one `semantic` probe |
| `axes[].probes[].lexical_class` | `abbreviation`, `descriptive`, or `anchor_identifier`. Record it at creation, using `retrieval.probe_vocabulary.lanes[].lexical_class` in the axis map |
| `axes[].probes[].lane`, `round`, and `method` | Vocabulary lane, pass number, and retrieval method |
| `axes[].probes[].query` | Exact query term |
| `axes[].probes[].collection` | Collection resolved by `spec_registry`, including shards |
| `axes[].probes[].spec` | Target specification number for this particular probe |
| `axes[].probes[].top` | Requested top-k. Record reductions after deduplication |
| `axes[].probes[].hits[].chunkId` | Retrieved item ID, used as a join key in subsequent steps |
| `axes[].probes[].hits[].score` | Similarity for a semantic hit. Lexical enum hits have no score |
| `axes[].probes[].hits[].spec` | Hit's specification number. A mismatch with the probe `spec` suggests incorrect resolution |
| `axes[].probes[].hits[].sectionNumber` | Dotted clause number |
| `axes[].probes[].hits[].disposition` | `used` or `dropped`, required for every hit |
| `axes[].probes[].hits[].reason` | Checkable reason required for a `dropped` hit |
| `axes[].census[]` | `{collection, spec, matched, total, term, tokens, identity, lane, round, method, text_field, text_fields, latest_filter_applied}`, required for an `absent` axis. The counts support the verdict, and other fields identify the term, lane, and field used. `text_fields` lists every queried field and `text_field` is the representative value for older consumers |

The final log adds `identity_term_count`, `serialized`, and `probes[].omitted` for Step 6 truncation accounting (see [`step_5_synthesis.md`](step_5_synthesis.md)). Some intermediate diagnostics are not projected into the final log: `probes[].raw_hits`, `deduped`, `enumerated`, `scrolled`, `requested_limit`, `collection_kind`, `probe_method`, and `hits[].sectionTitle`, plus the axis fields `targets`, `membership`, `identity_terms`, and `collection_kinds`. Compare original bytes and SHA-256 via `truncation.sources`.

Record `web_reinforcement[]` separately in the ledger, keeping outside sources distinct from corpus evidence.

`study.trs[]` also belongs to a separate path. TRs provide cross-axis study retrieval (`study_phase`) rather than a separate axis in Step 1.

### How later steps use the results

- **Step 2** reads the bodies of `disposition:"used"` hits for anchors and exact spans. A collection name enables reretrieval with the chunk ID.
- **Step 3** does not consume this sweep directly, but any divergence between axis verdicts and CR impact warrants cross-checking. If many CRs affect specifications with TS gaps, verify the parallel check in item 16.
- **The plan** presents axis chapters in layer order, with sections also for `absent`, `out_of_corpus`, and `inconclusive` axes.

## Failures and boundaries

- **Conflating `inconclusive` and `absent`.** A zero with outstanding lanes does not support absence. Keep the verdict `inconclusive`.
- **Missing dispositions or drop reasons.** Record a disposition for each hit, and a nonempty reason for each drop, before running the gate.
- **Lexical-only recovery.** Scroll enumeration shows that a term appears. The gate rejects a `recovered` axis with no `kind:"semantic"` probe.
- **Arbitrary similarity threshold.** Assess individual hits from their text. If a threshold is needed, examine the case's observed score distribution, verify what gets excluded, and record the rationale.
- **Hard-coded collections.** Resolve names using `spec_registry`.
- **Missing axes.** Compare the `axes[]` count against the YAML `axes` list, including apparently unrelated axes.
- **Conflating mentions and definitions.** Some capabilities have references but no defining chunk. Check the identifier's own definition before making location or granularity claims.
- **Interpreting zero `ie_descriptions`.** Some specifications and IEs lack field-description prose. In RRC, `asn1_chunks` provides the authoritative IE form. A missing prose entry does not establish absence.
- **Omitted specification filter.** The collection contract's `spec_field` creates the filter. A missing or `null` field gives an empty condition list and the query runs unfiltered. Wrong-spec hits can then produce `recovered` and identical counts for different specifications. Declare `spec_field` for every kind, using explicit `null` with a reason when no payload field exists, as with `tdoc_chunks`. Use Step 3's graph relationships for TDoc specification attribution. Explicit `null` distinguishes a documented absence from an omitted declaration even when code reads both alike.
- **Copying a query value into a hit.** Record the specification from the retrieved chunk, rather than repeating the spec filter. Keep a missing hit specification unconfirmed.
- **Wrong body key.** Check declared fields for a string per point in mixed collections before comparing verbatim text.
- **One-pass conclusion.** Without the third vocabulary lane, empty axes remain `inconclusive`.
- **Out of scope marked absent.** Use `out_of_corpus` for unloaded series. `absent` means independent normative evidence for the feature was not found under the recorded scope and terms.
- **Unverified collection assumptions.** Before using a collection marked unmeasured in YAML, verify nonempty points for each declared body candidate and check the filter keys. Update YAML afterward. A single point cannot represent the entire collection.
- **Prior knowledge.** Lane ② can include externally known standard terms for probing, with their origins documented next to `query`. Support conclusions only with recovered evidence. Unretrieved prior knowledge is unconfirmed.
- **Conflating cross-axis evidence and normative text.** `tdoc_chunks`, `cr_chunks`, and `tr_sections` support cross-axis retrieval. Current `axis_targets` searches the union of declared collections and partitions with the target specification. Identify whether evidence came from normative text, a contribution, a CR, or a TR.
  - The `recovered` predicate is independent of the collection family. A cross-axis hit can support it. When every `used` hit for a specification is from cross-axis kinds, name that specification and those evidence types in the subsection.
  - Use `layer_axis_map.yaml` `cross_cutting[].collection_kind` for the kinds and `census.cross_axis_only_spec` for disclosure wording and markers. Existing scope labels cover unloaded specifications.
  - `check_feature_layer_coverage` enforces `axis.cross_axis_only_disclosed` in each relevant subsection, including each occurrence in different role chapters.
- **Reusing results between cases.** Recover and assess evidence for each feature rather than copying another case's `axes[]`.
- **Ignoring release scope.** A chunk outside `wi_binding.release` can be inappropriate or provide essential evidence of a feature's conditional extension to a previous clause. Record why it was used or dropped.
- **Hiding results for individual specifications.** One specification out of several can provide evidence while the others return zero. Record that with per-specification `census[]` entries even when the axis is `recovered`.
  - Keep the axis verdict and disclose by name any declared specification with zero evidence in the subsection.
  - `check_feature_layer_coverage` enforces `axis.zero_recovery_disclosed`. This and the cross-axis-only disclosure both prevent an axis verdict from obscuring coverage of its declared members.

## Verification

1. **Run the gate.** Use `check_feature_layer_coverage.py`. See [`process.md`](process.md) §4.1 for failures. Compare the actual axis count with the length of YAML `axes`, rather than a fixed number.
2. **Compare axis IDs.** The `axes[].axis_id` and YAML `axes[].id` sets must match exactly.
3. **Reproduce census counts.** In another session, rerun `matched/total` for `absent` axes using the same collection and patterns. Check the per-specification denominator. Revisit the verdict if counts cannot be reproduced.
4. **Check deduplication.** Verify `hits[].chunkId` is unique and shard results were unioned. Re-sweep if duplicates reduced effective coverage.
5. **Trace anchors to the source.** Separate pass-two anchors into Step 0 seeds and first-pass additions. Check the latter against `harvest_anchors` criteria in the body of a first-pass `used` hit. Trace seeds to Step 0. Keep untraceable anchors unconfirmed.
6. **Check every disposition.** Flatten `hits[]` and count missing dispositions and `dropped` hits with empty `reason`. Both counts must be zero.
7. **Check gap disclosures.** Ensure the plan addresses all gaps and unconfirmed axes. Omission also fails `check_feature_corpus_boundary.py`.
8. **Recheck zero-result pitfalls.** For each `absent` or `inconclusive` axis, inspect the query parameters for the six pitfalls in item 7. Body keys, `specNumber` value format, and phrase splitting produce silent zeros.
9. **Trace specification filters.** Compare the declared specification to each `used` hit's specification. If the declared target has no evidence but the axis is `recovered`, inspect whether another specification supplied it. Group `census[]` by collection and token and compare `(matched, total)` across specifications. Equal counts may be legitimate, so check actual hit specifications or filter evidence before deciding. `check_feature_layer_coverage.py` checks `probe.spec_discrimination` and `contract.spec_field_declared`, with an advisory SKIP from `census.spec_discrimination` for matching counts.
10. **Inspect retrieved chunks.** Re-fetch a representative `used` hit for every axis by chunk ID and read its body. Retrieval establishes that a chunk was found. Reading the actual text establishes that it addresses the feature. Use the same material for Step 2 span extraction.

### Reproduce the sweep

A separate session reruns the same input and checks four results.

1. Axis ID set built from YAML.
2. Verdict for each axis.
3. Census counts with the same numerator and denominator.
4. Anchor list extracted from first-pass `used` hits.

This means a separate execution rather than rereading the generated output. Similarity scores and rank can vary with embedding or index state. Compare which chunks were `used` and whether verdicts agree.

## Next step

[`step_2_cross_layer_join.md`](step_2_cross_layer_join.md) uses anchors from the retrieved chunk bodies to connect axes.
