# Release-aware expansion for 14 selected TRs

**English** · [한국어](../../../../tsg/build/improvement-plans/tr-release-aware-plan.md)

> **Status.** Section 6 preserves the previous Stage 1–4 implementation and verification results. This document explains the scope and method used at the time. Recheck the current environment with matching inputs and settings before claiming completion.
> **Measured scope.** A full 3GPP Specs archive lookup for 150 TRs across five WGs.
> **Precedent.** Release-specific TS downloads, section grouping, and additive ingestion. See the [update guide](../../../common/process/internal_update_guide.md) for current operations.

---

## 1. Question and measured answer

**Question.** Do TRs have distinct versions by release, as TSs do? If so, should Neo4j and Qdrant support release-aware TRs?

**Answer.** At the time of the 3GPP Specs archive lookup, 14 of the 150 TRs across five WGs had final versions in at least two releases from Rel-15 onward.

| WG | TRs | 2 or more release finals | One | Zero (pre-Rel-15 only) |
|---|---|---|---|---|
| RAN1 | 26 | 3 | 19 | 4 |
| RAN2 | 8 | 1 | 6 | 1 |
| RAN3 | 12 | 0 | 10 | 2 |
| RAN4 | 101 | 8 | 90 | 3 |
| RAN5 | 3 | 2 | 1 | 0 |
| **Total** | **150** | **14 (9.3%)** | 126 | 10 |

The initial expansion targeted the 14 multi-release TRs. The other 126 with one final and 10 with pre-Rel-15 copies were tracked separately. Confirm available versions per TR when defining a new selection.

### 1.1 Cross-check against the archive and separate analysis

**Claim under review.** TRs are study documents and can generally be served from their latest versions alone.

**Finding.** The generalization fits most observed TRs, but per-document version availability matters.

1. **Check individual TRs.** This collection includes multi-release versions of TRs such as 38.901. Check the available archive versions before choosing a scope instead of deciding solely from the document type.
2. **Qualify the count.** The 9.3% (14/150) applies to the RAN1–RAN5 list investigated. Count the relevant TRs separately when expanding to CA or other working groups.
3. **Distinguish available versions from changed content.** 3GPP automatic release upgrades can add version numbers without substantive content changes. The availability percentage is an upper bound on the proportion with changed text. Stage 2 groups section content by SHA-256 and embeds only divergent sections.

## 2. The 14 TRs maintained across releases

| WG | TR | Release finals | Subject |
|---|---|---|---|
| RAN1 | 38.901 | Rel-15–19 (5) | Channel model revised across releases |
| RAN1 | 38.843 | Rel-18–19 | AI/ML for the NR air interface |
| RAN1 | 38.769 | Rel-19–20 | Ambient IoT, with local `k00` during Rel-20 work |
| RAN2 | 38.822 | Rel-15–19 (5) | UE feature list updated across releases, useful for answering questions |
| RAN4 | 38.863 | Rel-17–19 | NTN RF (3) |
| RAN4 | 38.921 | Rel-17–19 | 7–24 GHz (3) |
| RAN4 | 38.741/761/817-01/849/854/870 | Two each | RF and coexistence study extensions |
| RAN5 | 38.903 | Rel-15–19 (5) | Test tolerances |
| RAN5 | 38.905 | Rel-15–19 (5) | Test point derivation |

- **42 release finals** across 14 TRs. With one latest version per TR already local, expect **about 28 additional ZIPs**.
- Latest-only TR vector size before expansion was 16,742 points: RAN1 2,967, RAN2 674, RAN3 486, RAN4 12,236, and RAN5 379.

## 3. Four-stage plan based on the TS implementation

Reuse the verified release-aware TS approach with a 14-TR scope.

### Stage 1 — Additive collection

- Generalize fetching and version selection in `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py` to `data/corpus/tsg/RAN/formal/TR/{WG}/source/{spec}/{release}/`, using `--doc-type TR` or a sibling entry point.
- Target the approximately 28 missing release finals for the 14 TRs. Keep minimum release 15 as for TS, outside the 10 pre-Rel-15 TRs.
- The archive has a Rel-20 final for 38.769. The base-36 decoder already handles `k=20`, so the remaining decision is scope. The plan recommends including the available final.

### Stage 2 — Release-aware parsing using Phase 5 and 9 parsers

- Read **the cover page's Release N and title first**. File stems alone are insufficient. A previous Phase 5 parsing failure came from skipping the cover (`lesson_tr_parser_cover_page_root_cause`).
- As in TS, group SHA-256 hashes by (TR, section) across releases. The group whose text matches `ontology/input` corresponds to current latest points.

### Stage 3 — Additive Phase 5 graph loading

- Reuse the TS hybrid approach. Preserve TR hub `Spec` nodes, add release-keyed objects, and link them with `IN_RELEASE_OF`. The plan proposed release-keyed sections for the 14 TRs only, leaving the other 136 unchanged. Section 6 records the actual document-level implementation.
- Apply the TS Stage 5 gate with a pre-change snapshot, preservation of existing counts, and zero CQ regressions.

### Stage 4 — Additive Qdrant embedding

- Adapt the `05_parse_release_sections.py` and `02_load_release_points.py` approach to `{wg}_tr_sections`. Preserve existing points with `isLatest` and `specReleases` payloads. Embed only divergent groups with `releaseAware=true`.
- Initial estimate was a few thousand chunks at most on the selected subset of 16,742 points, pending measurement in Stage 2. The plan's checkpoint calls for revisiting evidence and alternatives above 10,000 chunks.
- Retrieval follows TS. The default excludes `releaseAware` and preserves existing behavior. Release-pinned search uses `specReleases`. `catalog_helpers.py` is collection-independent and needs confirmation rather than changes.

## 4. Work outside this plan

- Retain the 136 TRs outside the selected expansion without reloading or embedding them: 126 single-final and 10 pre-Rel-15 TRs from §1.
- Treat the 10 TSG_RAN TRs as a separate scope decision.
- Retain the copy of 38.818 while its archive listing returns 403 or 404 and record it separately for investigation.

## 5. Shared verification gates

1. Take snapshots before any operation that could remove or overwrite data, using Qdrant `create_snapshot` and a Neo4j tar archive.
2. Verify preservation of existing point counts, a total equal to existing plus new points, and no embedding failures.
3. Use the TS P1–P5 probe pattern to check unchanged default behavior, superseded-clause retrieval, payload integrity, and release-pinned semantic search.
4. Require zero regressions in `run_all_integrity_checks.py --strict`.

## 6. Recorded results for all four stages

### Stage 1 — Collection

- Generalized `download_ts_releases.py` with `--doc-type {TS,TR}` and collected **42/42 release finals with zero failures**: RAN1 9, RAN2 5, RAN4 18, and RAN5 10. Metadata is in `data/corpus/tsg/RAN/formal/TR/{WG}/source/metadata/release_download_metadata.csv`.
- For two RAN5 Rel-15 finals published as `.doc`, verified conversion with `soffice` and parsing with `python-docx`. The original Rel-15 documents 38.903 and 38.905 were short outlines with 43 and 37 paragraphs respectively.
- Collected 38.769 Rel-20 (`k00`).

### Stage 2 — Section grouping

- Used `scripts/tsg/RAN/formal/{WG}/phase-9/tr-parser/02_parse_release_chunks.py` across four WGs. It detects living TRs by `Rel-*` directories and uses input hashes to infer the corresponding release. Output is `vectordb/parsed/tr/{WG}/release-aware/release_groups.json`.
- Found **249 divergent embedding chunks**: RAN1 102, RAN2 8, RAN4 88, and RAN5 51, about one fortieth of the 10,000-chunk decision threshold. The result was below the initial estimate because growth often added sections rather than changing them. For example, 38.822 grew from five to 163 chunks between Rel-15 and Rel-19, but only eight diverged. 38.921 had no divergence across three releases, illustrating §1.1.
- All 14 TRs recorded `input_parsed=True`, with no parse failures.

### Stage 3 — Additive Neo4j load

- Adjusted the proposed section-level representation. The Phase 5 graph models TRs at document level, not as TR Section nodes. TTL v4.1 already covers TS and TR with `tdoc:Spec` and `inReleaseOf`. The implementation therefore added document-level release-keyed Spec variants without changing TTL.
- `scripts/tsg/RAN/formal/{WG}/phase-5/neo4j/02_load_tr_release_specs.py` recorded **42 variants**, 42 `IN_RELEASE_OF` links, and 42 `SPEC_IN_RELEASE` links, with all 14 hubs preserved. Versions come from the download metadata CSV. The observed TS conventions were `id` for RAN1 and RAN2 and `specInRelease` for RAN4 and RAN5. In the latter pair, the property used the Spec's own IRI rather than the Release IRI prescribed by Release Integrity R5 (`tdoc:release/Rel_NN`). TS and TR loaders were changed to use the Release IRI. Existing databases keep the old value until reloaded.
- The six checks passed in all four WGs: variant delta equals CSV rows, hubs unchanged, correct `IN_RELEASE_OF` delta, links to every hub and release, and an additive-only load.

### Stage 4 — Additive Qdrant load

- `scripts/tsg/RAN/formal/{WG}/phase-9/qdrant/02_load_release_points.py` took a snapshot, indexed payload fields, set `isLatest` and `specReleases` defaults, refined latest-group metadata, and added embeddings for divergent sections.
- Point counts were RAN1 2,967 to 3,069 (+102), RAN2 674 to 682 (+8), RAN4 12,236 to 12,324 (+88), and RAN5 379 to 430 (+51). All three gates passed in all four WGs. Results are recorded in `logs/common/{WG}/release-aware-migration/tr_vdb_report.json`.
- Applied `specReleases=[that release]` to single-release TRs as well so release-pinned lookup uses a uniform contract. RAN4 38.803 remains the exception because its release metadata is `None` and cannot establish a value.
- The RAN5 parser's `tr_meta` assigned the latest Neo4j version to every chunk. New points now use the measured `trVersion` from the CSV's (TR, release) entry.

### Verification

- All five recorded probes passed. P1 preserved existing counts across four collections under `must_not releaseAware`. P2 retrieved 38.901 pinned to Rel-15. P3 found that its §7.5 Rel-15 content differs from latest. P4 found zero payload defects across all 249 new points. P5 found that Rel-15 semantic retrieval could also include single-release TR 38.900.
- `detect_baseline_drift.py` reported zero deviations across 44 in-range checks. `run_all_integrity_checks.py --strict` passed **15/15** in that run.
- No RAN3 change was planned or applied because the historical selection contained no multi-release TR for RAN3.
