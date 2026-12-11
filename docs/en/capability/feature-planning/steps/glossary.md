# Feature planning glossary: Axes, joins, and implementation prerequisites

**English** · [한국어](../../../../capability/feature-planning/steps/glossary.md)

> This page defines the terms used in feature planning outputs, code, and procedures. It follows two principles.
>
> 1. **Use standards terminology first.** If 3GPP already names a concept, use that name and cite its specification and clause.
> 2. **Identify project terms.** Mark concepts coined by this project as `[SPECTRA-coined]`. Presenting them as standards terminology in an output violates AGENTS.md §0.5.
>
> Code reads [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml). This glossary explains the terms. If the descriptions diverge, verify against the declarations in the YAML file.

---

## 1. Layer axis `[SPECTRA-coined]`

A **layer axis** is the unit of a search probe for feature requirements. 3GPP protocol layers do not map one-to-one to specifications. For example, 38.300 is a Stage 2 overview, not a protocol layer. An axis groups a layer, specification, and WG into one retrieval unit. The grouping is coined by SPECTRA. The individual names and specifications use standards terminology.

The axis list is the **complete sweep universe** for every feature. Keep every axis in the list and record its evidence state as a verdict.

| Verdict | Meaning | Evidence required |
|---|---|---|
| `recovered` | Evidence retrieved | `chunkId` and score |
| `absent` | No corpus evidence matched the search conditions | Complete census with `matched/total` for **all three vocabulary branches** |
| `out_of_corpus` | The specification family is not loaded | Observation that the relevant collection is absent |
| `inconclusive` | Not all three search branches ran | Identify the remaining branches. Do not claim absence |

The counts, scores, and data available in the LTM example below are historical development measurements. For a new case, compare your local data with `layer_axis_map.yaml` and record the evidence state for that case.

| Axis ID | Standard concept | Canonical specification | WG | LTM measurements and evidence |
|---|---|---|---|---|
| `stage2_overall` | Overall description (Stage 2) | 38.300 | RAN2 | `recovered` §9.2.3.5.2 (score 0.6781) |
| `rrc` | Radio Resource Control (RRC) | 38.331 | RAN2 | `recovered` §5.3.5.18.1 (0.7102) |
| `mac` | Medium Access Control (MAC) | 38.321 | RAN2 | `recovered` §6.1.3.75 (0.7101) |
| `phy_procedures` | Physical layer procedures | 38.213 and 38.214 | RAN1 | `recovered` 38.213 §21 (0.5706) |
| `phy_channels` | Physical channels and DCI | 38.211 and 38.212 | RAN1 | `recovered` 38.212 §7.3.1.2.1, chunk `38.212-Rel-18-7.3.1.2.1-001`, anchor `EarlyUL-SyncConfig`, top score 0.6063 (census 2/461) |
| `ue_capability` | UE radio access capability | 38.306 | RAN2 | `recovered` capability item (0.7185) |
| `rrm` | RRM requirements | 38.133 | RAN4 | `recovered` §6.3.1.2 (0.6706) |
| `ng_ran_interfaces` | NG-RAN inter-node signaling (F1AP and XnAP) | 38.473 and 38.423 | RAN3 | `recovered` F1AP §9.3.1.361 (0.6703) and XnAP §9.1.5.1 (0.6971) |
| `architecture` | NG-RAN architecture | 38.401 | RAN3 | `recovered` §8.2.1.5 (0.6717) |
| `conformance` | Conformance testing | 38.523-1, 38.508-1, and 38.533 | RAN5 | `recovered` 38.523-1 §7.1.1.3.28A (test procedure) **and 38 CRs for 38.508-1**. Test reference parameter Tables 4.6.3-67B to 67I include `LTM-Config`, `LTM-Candidate`, `LTM-CSI-ReportConfig`, `LTM-TCI-Info`, `LTM-ConfigNRDC`, and `LTM-ExecutionConditionList`. The 38.508-1 **TS body** returned 0/1,180 in all three branches |
| `core_network` | Core network interfaces (NGAP and E1AP) | 38.413 and 38.463 | RAN3 | `absent` after all three branches (TS and CR): 38.413 0/7,916, 38.463 0/2,166. Eight 38.413 hits for `candidate cell` concerned the candidate-cell list in the Inter-system HO Report (§9.3.3.40). The one `cell switch` hit concerned inter-system energy saving. The source text confirmed that none was about LTM |
| `l2_rlc_pdcp` | RLC and PDCP | 38.322 and 38.323 | RAN2 | **38.322 `recovered`** in the CR partition, `R2-2406089-header` (CR0056, WI `NR_Mob_enh2-Core`, clause 7.1). The proposed change concerns initializing `RETX_COUNT` for all RLC SDUs when the UE performs LTM fast recovery or cell switching. TS body: 0/131. 38.323: `absent`, 0/630. This is separate from the reference to TS 38.322 [4] in 38.331 §5.3.5.18.6 |
| `idle_mobility` | Mobility in idle and inactive modes | 38.304 | RAN2 | `absent` after all three branches, 0/1,161 (TS and CR). Source checks showed two `candidate cell` matches about IAB support and cell reselection, not LTM |
| `measurements` | Physical layer measurements | 38.215 | RAN1 | `absent` after all three branches, 0/361 (100 TS and 261 CR). `spec_chapter_map.yaml` assigns it to RAN1, and the loaded partitions use `ran1_*` |
| `multi_rat_dc` | Multi-connectivity (MR-DC) | 37.340 | RAN2 | **TS body not loaded** (zero 37.340 chunks in `ran2_ts_sections`, no `spec_chapter_map.yaml` entry). **CR evidence present**, so `recovered` for CR only. LTM 45/831 (838 before deduplication), with 11 matches for `LTM Cell Switch Command MAC CE`. `R2-2506616-body-001` connects MCG and SCG LTM in NR-DC to the principles in TS 38.300 [3] |
| `security` | Security architecture | 33.501 | SA3 | `out_of_corpus` because the 33 series is not loaded, consistent with `corpus_membership: not_loaded`. When extending scope, update both the load and the declaration |

**Coverage varies by feature.** Missing evidence says where this collection scope and search could not establish a result. Determine whether a feature actually applies to a layer from separate normative evidence. An absence verdict requires all three conditions.

1. **Complete census `matched/total`** — Use the full population and state the denominator.
2. **All three probe vocabulary branches** — Acronym, full name or descriptive phrase, and anchor identifier. A zero in only one branch is `inconclusive`, not absent. The acronym alone missed the LTM `phy_channels` evidence, which an anchor query immediately recovered.
3. **All relevant partitions** — Count all collections containing the specification, including `*_ts_sections`, `*_cr_chunks`, and `*_p12` shards. A TS-only census almost missed CR evidence for `l2_rlc_pdcp` (38.322) and `conformance` (38.508-1). Verify WG assignment instead of assuming it. 38.215 had initially been documented as RAN4, but the loaded partition and registry put it in RAN1.

The canonical rules are `retrieval.probe_vocabulary` and `census.census_partitions` in [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml).

**An unloaded TS is not an `absent` topic.** The `ran2_ts_sections` collection has zero 37.340 chunks in the example, while its CR partition has 45 LTM CRs. Set `recovered` on the strength of the CR evidence and explain that the TS body is not loaded.

## 2. Cross-layer exchange mechanisms use standards terms

Describe how layers exchange data using a specific mechanism from this table. “Tell the PHY” does not identify the mechanism.

| Mechanism | Direction | Standard evidence axis | LTM example |
|---|---|---|---|
| **RRC configuration (IE)** | Network to UE, RRC to lower layers | `rrc` (38.331 ASN.1) | `LTM-Config-r18` |
| **MAC CE** | Network and UE, Layer 2 | `mac` (38.321) | LTM Cell Switch Command MAC CE (38.321 §6.1.3.75) |
| **DCI** | Network to UE, Layer 1 | `phy_channels` (38.212) | 38.212 §7.3.1.2.1 has a conditional field controlled by `EarlyUL-SyncConfig`. Evidence supports a conditional extension to an existing format, not a separate format |
| **UE capability transfer** | UE to network | `ue_capability` (38.306) | `ltm-FastProcessingConfig-r18` |
| **RRC uplink message** | UE to network | `rrc` (38.331) | `MeasurementReport`, `UECapabilityInformation`, or `RRCReconfigurationComplete`. Use this type for uplink, because RRC configuration (IE) is declared in the other direction |
| **Inter-node procedure (message)** | Between gNBs or between CU and DU | `ng_ran_interfaces` (38.473/38.423) | F1AP §9.3.1.361 and XnAP §9.1.5.1 |
| **Requirements (values and formulas)** | Normative requirement | `rrm` (38.133) | `TLTM-RRC-processing` delay formula (38.133 §6.3.1.3) |
| **Test case** | Conformance judgement | `conformance` (38.523-1) | §7.1.1.3.28A Main behaviour |

## 3. Cross-layer join `[SPECTRA-coined]`

A **cross-layer join** exists when retrieved chunks from different axes share **the same standards identifier in their body text**. An inferred connection in prose is a false join (development key `feedback_false_join_confabulation`).

Three joins were verified for LTM.

- 38.133 §6.3.1.3 (`rrm`) uses the 38.306 capability name `ltm-FastProcessingConfig-r18` (`ue_capability`) in a condition in its delay formula.
- 38.523-1 §7.1.1.3.28A (`conformance`) explicitly references parent specification clauses for conformance requirements.
- 38.331 §5.3.5.18.6 (`rrc`) invokes general RLC procedures in TS 38.322 [4]. The join holds even if the called axis's TS body (`l2_rlc_pdcp`) has no feature terms. **A confirmed join is not the same as a recovered axis.** Record both results separately.

### 3.1 Anchor identifier `[SPECTRA-coined]`

An anchor identifier in the standards text connects two retrieved results. Five types qualify.

| Type | Example | Evidence axis |
|---|---|---|
| ASN.1 IE or field name | `LTM-Config-r18`, `ltm-FastProcessingConfig-r18` | rrc, ue_capability |
| MAC CE name | LTM Cell Switch Command MAC CE | mac |
| DCI format or field name | Conditional field in 38.212 §7.3.1.2.1 (condition IE `EarlyUL-SyncConfig`) | phy_channels |
| Clause reference | A conformance reference to a clause of TS 38.331 | conformance to a parent axis |
| Signaling message or procedure name | The IE family in 38.473 §9.3.1.361 | ng_ran_interfaces |

Find the identifier **verbatim in the body of both chunks**, record both chunk IDs, and add the matching span to the output's `grounding_ledger`. A span must come from the chunk body rather than payload metadata (development key `lesson_ledger_span_must_be_body_not_metadata`).

## 4. Implementation baseline `[SPECTRA-coined]`

The implementation baseline specifies what already needs to be implemented before adding the feature. It is the union of the following three evidence sources. Supply evidence for each item.

1. **WI lineage** — A predecessor of the selected WI, such as `NR_Mob_enh` before `NR_Mob_enh2`. The graph has no technology-tree edge for this (assessment §4.3). Use code naming and TDoc chronology, and state the basis for the inference.
2. **Normative references** — Other clauses or specifications cited normatively in the actual text of a recovered clause.
3. **Capability prerequisites** — Conditions stated in the 38.306 capability definition.

Whether a company has implemented those prerequisites in its own codebase is **outside the corpus** (README §5). This term covers standards prerequisites only.

## 5. Map a feature keyword to Work Item codes

Establish which WI codes bind to the keyword, and use the failure branch below if the match cannot be confirmed. In development measurements there were no linking relationships out of the ontology `Feature` class, so this pipeline uses the relationship between WIs and contributions (assessment §4.1).

- **Discovery**: Check the code binding for seed WIDs in `feature_catalog.yaml`. Build queries from the keyword and its synonyms. Match all words against TDoc titles at word boundaries. Bind to the unique base code with the highest deduplicated count. Record no binding when there is no candidate or a tie for first place. Follow Step 0 to associate follow-on WIs by release.
- **Case**: Use `toLower(w.workItemCode) STARTS WITH toLower(<코드>)`, replacing `<코드>` with the code. RAN3 and RAN4 contained a `NR_mob_enh2-Core` variant (assessment §3.2).
- **WG suffixes and axes**: `-Core` is the feature core in RAN1/2/3, `-Perf` maps RAN4 to `rrm`, and `-UEConTest` maps RAN5 to `conformance`. RAN5 has one suffix, so its base-code match also matches the suffix.
- **No match**: Record the missing WI in `00_feature_scope.md` using the disclosure from `wi_matching.disclosure.unbound` in `layer_axis_map.yaml`. Sweep the axes with vocabulary only and mark M1/M3 (WI-dependent axes) SKIP. A similar WI cannot stand in for a verified match.

## 6. Output hierarchy

This tree is not a data-build phase. It organizes work in **cases and steps**.

- **Case** — The full set of outputs for one feature keyword (`cases/<FEATURE>_<slug>/`).
- **Step** — A pipeline step inside a case (Step 0 feature resolution through Step 6 synthesis). This borrows the Step tier from the Phase, Step, and Stage hierarchy in AGENTS.md §5.4.

## 7. Normative actor

A **normative actor** is the entity to which the retrieved clause assigns an obligation. The actor comes from the subject of an obligation, configuration, or permission in the text, for example the MAC entity or the network, rather than from the name of the document.

**Retrieval axis and normative actor are separate.** A sentence retrieved from 38.321 (MAC) can assign the work elsewhere. In 38.321 §5.35.2, TS 38.214 supplies the rules for Layer 1 beam measurement, Layer 1 filtering is left to the implementation, and the MAC entity evaluates reporting criteria from lower-layer Layer 1 measurements. Labeling all three as MAC hides those distinctions.

Begin each action with its actor tag, as in `- **[UE-MAC]** …`. Use only the closed set under `normative_actors` in [`layer_axis_map.yaml`](../../../../capability/feature-planning/steps/layer_axis_map.yaml).

| Actor | Tag | Side | Allowed axes |
|---|---|---|---|
| UE, generic | `UE` | Device | All axes |
| UE RRC | `UE-RRC` | Device | rrc, stage2_overall, idle_mobility, multi_rat_dc |
| UE MAC | `UE-MAC` | Device | mac, stage2_overall |
| UE physical layer | `UE-PHY` | Device | phy_procedures, phy_channels, measurements, stage2_overall |
| UE RLC or PDCP | `UE-RLC`, `UE-PDCP` | Device | l2_rlc_pdcp |
| Network, generic | `NW`, `gNB` | Network | All axes |
| gNB-CU or gNB-DU | `gNB-CU`, `gNB-DU` | Network | architecture and ng_ran_interfaces (CU also includes core_network) |
| AMF | `AMF` | Network | core_network |
| Test system | `시험 시스템` | Test | conformance and rrm |

The table lists declared default axes. The `actor.axis_correspondence` check in `check_feature_decidability.py` permits those axes plus any axis where the retrieved text explicitly establishes that actor as the normative subject. Recheck placement and the citation if neither supports it. Do not move or retag a correctly cited action solely because it falls outside the default axes. Split a clause into separate items if it assigns actions to multiple actors.

## 8. Output chapters and procedure lanes

A **chapter** organizes work for the reader. A **layer axis** organizes the corpus for retrieval. Organize the output by chapter and use the layer axes for subsections. The canonical order is `document_skeleton` in `layer_axis_map.yaml`. The device chapter precedes the network chapter because the primary reader implements the device.

A **lane** is a procedure with a distinct start condition. If procedures have different triggers, give each its own lane so that readers can tell when each sequence applies. Declare the lanes from evidence during synthesis rather than fixing their number in code. Enforce these structural conditions.

- Each lane has one sentence stating the start condition and the chunk ID for that condition.
- Each step belongs to exactly one lane and is labeled accordingly.
- If two lanes share a step, write it in both so each lane can be read by itself.

## 9. Three things an implementer must be able to decide

An implementer needs to know who acts, which limits apply, and when the work is complete. Specify all three to make the output actionable.

| Decision | Contract | Rule |
|---|---|---|
| **Who acts** | `normative_actors` (§7) | Tag every action with its actor. Use the normative subject in the evidence text |
| **What limits apply** | `constraint_bounds` | Record both minimum and maximum for normative values. Use `규정 없음` (not specified) if the standard defines neither, and `근거 못 찾음` (no evidence found) if retrieval did not establish a bound. Empty cells and dashes do not distinguish the two states. If the corpus contains an ASN.1 range such as `INTEGER (a..b)`, use its endpoints. Citing only the parameter name misses available evidence |
| **When it is complete** | `completion_criteria` | Cover both procedure completion (observable events such as message receipt or timer stop) and implementation completion (a conformance case or normative requirement). If evidence establishes only one, mark the other `근거 못 찾음`. Pair a success verdict with its failure condition, such as timer expiry, exhausted retries, or entry into recovery. In the table, `판정 대상` accepts only `절차` or `구현` (procedure or implementation). `판정` accepts only `성공` or `실패` (success or failure) |

**Release attribution** applies to all three because actors, limits, and completion conditions can change by release. Read release affixes such as `-Rel-18-` and `-Rel-19-` from the evidence chunk ID. If the ID lacks an affix, the collection does not encode release in that key. An unaffixed ID alone does not establish release attribution or independence. If a section cites two or more releases, organize it by release. Present the earliest release as the baseline and describe later additions as deltas.

## 10. Reader-facing vocabulary

The `[SPECTRA-coined]` terms in this glossary describe retrieval and planning internals. Use them in contracts, code, and gates. In the body of a case output, write for layer implementers, who need the requirements rather than the way the pipeline partitioned a corpus.

3GPP architecture terms such as gNB-CU, MAC entity, F1AP, and DCI are standard terminology and belong in the output. The restriction is for internal SPECTRA concepts.

| Internal term | Wording for readers |
|---|---|
| Axis | Layer or item |
| Retrieval | Standards evidence found or verified |
| Missing | No evidence found in the searched scope |
| Join | Connection or correspondence |
| Anchor identifier | Connection point |
| Implementation baseline | Implementation prerequisite |
| Open item | Needs review |
| Probe | Search |
| Census | Full check of the scope |
| Verdict | Evidence status |
| Disposition | Adoption evidence |
| Corpus | SPECTRA's collection scope or the selected standards documents |

Keep the machine tokens in `retrieval_log.json` and gate anchors. For output prose, render the following meanings using the wording configured in the contract.

| Machine token | Reader-facing meaning |
|---|---|
| `recovered` | Standards evidence found |
| `absent` | No evidence found because there were no matches in the checked scope |
| `out_of_corpus` | No evidence found because the target standard is outside the intended collection |
| `inconclusive` | No evidence found yet because some planned searches were not run |
| `no_own_body_evidence` | Use `audience_vocabulary.verdict_surface.no_own_body_evidence` in `layer_axis_map.yaml`. Applies when the verdict is `recovered` but all evidence is outside the target standard's own normative body |

Code blocks, chunk IDs in table evidence cells, the evidence ledger (`02_evidence_ledger.md`), `retrieval_log.json`, and the output appendix comparing terms may use internal identifiers. The ledger keeps those IDs for machine checks.

Adding a coined term without registering it would let it escape the policy. The check runs in both directions. It checks whether coined terms appear in the output body and whether every glossary term marked `[SPECTRA-coined]` appears in `audience_vocabulary.coined_terms` in `layer_axis_map.yaml`.
