# SPECTRA Release-Aware Redesign Plan (RAN1–5)

**English** · [한국어](../../../../tsg/build/improvement-plans/release-aware-redesign-plan.md)

> **Recorded progress: Stages 1–5 implemented, Stage 6 partial, Stages 7–8 incomplete.** Implementation evidence includes Stage 1's `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py`, Stage 2's `ts_cover_metadata.py` in the same directory, Stage 3's historical `owl:versionInfo "4.1.0"` with `tdoc:Release`, `specInRelease`, and `inReleaseOf`, and Stage 4's `scripts/tsg/RAN/formal/RAN{N}/phase-3/neo4j/migrate_to_release_aware.py` for five WGs. All five also completed Stage 5 using selective additions instead of the rebuild proposed in §4: retain existing latest points, embed divergent groups only, and add `isLatest`, `specReleases`, and `releaseAware` payload fields. Five `logs/common/RAN{N}/release-aware-migration/vdb_report.json` reports record the outcome. Stage 6 is partial: `answer_pipeline/catalog_helpers.py` uses `specReleases` and `isLatest`. Stage 7 had yet to start, with hard-coded markers in `audit_answer.py`'s `check_release_scope_leak`. Check §4 and actual artifacts for each stage. A standards review found later-release details leaking into a Rel-15 answer (FR2-1/FR2-2, `deriveSSB-IndexFromCellInter-r17`, and Rel-16+ CSI-RS L3 measurement). The data layer, which held only the newest version of each specification, was the underlying cause.

This page records design decisions and results from that migration. Use the [update guide](../../../common/process/internal_update_guide.md) for current TS collection and updates. Check `ontology/schema/tdoc-ontology.ttl` for the current schema version. Compare any unfinished work below with the implementation and generated artifacts before restarting it.

---

## 0. Redesign in brief

Before the redesign, SPECTRA collected and loaded **one latest version** per 3GPP TS. A specification such as TS 38.133 differs across Rel-15, 16, 17, and 18. A latest-only corpus could not ground an answer for Rel-15. The redesign adds release identity to document collection, the ontology, the vector database, retrieval, and answers.

---

## 1. Measured pre-redesign baseline

The latest-only behavior in §0–1 and references to `update_ts.py` describe the baseline before migration. The opening note and §10 record what was implemented and where work left off.

### 1.1 Source data: one latest version

- Historical implementation: `scripts/tsg/RAN/formal/common/phase-0/update_ts.py` at commit `2110efa1801579bdb77c2e6a49da840541791621`, blob `a9a87ef6eaaab8444722b5470fb675b77ae1b901`. `get_ftp_latest()` used `sorted(zips)[-1]` to take the lexically last ZIP. `download_and_extract()` retained the new ZIP and removed older ZIP, DOCX, and DOC files.
- Disk layout: `data/corpus/tsg/RAN/formal/TS/{WG}/source/{specNumber}/{code}-{ver}.zip`, one ZIP per specification directory. Version-coded filenames such as `38133-j30.zip` map f, g, h, i, and j to Rel-15 through Rel-19.
- Specification counts: **RAN1 8, RAN2 14, RAN3 25, RAN4 30, RAN5 16; 93 total**, with one version each at the time.
- `download_metadata.csv` columns: `spec, version, filename, status, size, url, timestamp`. There was no release column.
- The earlier Step 3 guide (line 194 at the time) noted that the collector fetched only the latest version per specification, not all 1,131 FTP archive versions.

### 1.2 Ontology: release-independent keys

- `tdoc:Spec` used the specification number alone as its identity (for example, `tdoc:spec/38_133`). `specVersion` was an overwritten string without history, as the Phase-3 design document recorded (then line 207).
- The `tdoc:Release` class already existed. Only Tdoc and TechnicalReport linked via `targetRelease`, and Feature via `evolvesAcrossRelease`. Spec and Section lacked release edges.
- `tdoc:Section` used `{specNumber}-{sectionNumber}` (for example, `38.133-9.10`) and a functional `belongsToSpec` property for one Spec.
- Loading clause 9.10 from Rel-15 and Rel-17 would merge both into `Section{sectionId:"38.133-9.10"}`, conflating or overwriting release-specific content.

### 1.3 Vector database: release-independent TS, release-aware TR and RAN5 CR

- The `ran{1-5}_ts_sections` payload held `chunkId, sectionId, specNumber, sectionNumber, sectionTitle, level, parentSectionId, chunkIndex, totalChunks, text, tokenCount`. RAN5 also used `isAnnex/hasTables/hasFigures`. No release or version was recorded.
- Existing comparison paths served as examples.
  - TR sections in `ran{1-5}_tr_sections` had a `release` payload and KEYWORD index (then Phase-9 loader line 313), supporting an exact Rel-15 filter.
  - RAN5 CR points in `ran5_cr_chunks` had the same type of release field and index. RAN1–4 CR points did not.

### 1.4 Release-related logic to reuse or retire

- **Reuse:**
  - Phase-5 TR `extract_release_from_cover` uses zipfile and ET to read the release from the cover. Port that five-WG pattern to TS parsing.
  - Map the release letter from filenames. RAN2 already did so.
  - Use the chapter-level `release_added` for selected entries in `spec_chapter_map.yaml` (for example, 38.213 §21 in Rel-18).
  - Reuse the TR and RAN5 CR payload and index pattern.
- **Retire or downgrade answer-layer workarounds after the data layer is ready:**
  - Replace the three advisory markers (FR2-1, FR2-2, and 960kHz) in `audit_answer.py:check_release_scope_leak` with a release filter.
  - Reduce external dependence on advisory `check_release_provenance` and the then-empty `release_provenance_cache.json` once first appearance can be derived from the corpus.
  - Revise `system_prompt.md` §0.2b and §0.4.7c when the latest-only premise changes. The earlier line 134 already proposed section-level coverage.

---

## 2. Target release-aware design

1. **Source documents.** Retain the latest version in each release per specification. For example, `38.133` has V15.x.y, V16.x.y, V17.x.y, V18.x.y, and when available V19.x.y.
2. **Ontology.** Give Spec and Section a release axis. Represent the same clause independently in different releases and infer first appearance from corpus differences.
3. **Vector database.** Record `release` and `specVersion` in TS chunk payloads with a KEYWORD release index for exact queries such as `release==Rel-N`.
4. **Retrieval.** Parse the requested release, apply its filter, and exclude or clearly separate evidence outside that scope.
5. **Answers.** Ground a Rel-15 answer in the Rel-15 corpus, enforced at the data layer.

> **Design boundary.** Replace the one-latest-version assumption with the final version of each release. Author the ontology (TTL, SHACL, and Neo4j), payload schema, and specifications around release-specific keys. The proposed clean rebuild applied to the release-sensitive core (Phase-3 TS structure and Phase-7 TS vectors). Redirect references such as `definedInSection`, CR `modifiesSection`, and TR impact to release-keyed sections. Preserve unrelated Meeting, Tdoc, CR, and TR graph data, updating its references only. Expand the rebuild only if the user explicitly requests it.

---

## 3. Four confirmed design decisions

> **Decisions.** D1: select one final version per release. D2: start with key specifications (all eight for RAN1). D3: use **(a) release-keyed Sections and Specs**. D4: pilot RAN1 and then extend to RAN2–5. Options below explain the rationale.
> The original review case involves 38.133 and 38.331 in RAN2/RAN4. RAN1 can validate the mechanism on 38.211–215 PHY evolution. Validate the original case when RAN2/RAN4 are included.

### D1. How many versions to collect

- **(A), selected:** Latest final per release, with finals from Rel-15–18 and the latest Rel-19. Around four or five versions per specification support the initial use cases.
- (B): Every minor version (all V15.x.y, etc.) supports before/after CR and meeting-level tracing but can require tens or hundreds of versions per specification. Defer it and expand selected specifications if needed.
- (A) matches the request to download separate releases.

### D2. Specification coverage and sequence

- Target 93 TS specifications across their applicable releases. NR 38-series starts at Rel-15 and later specifications can start at Rel-17 or afterward, so the actual count is below the upper bound.
- Prioritize frequent questions: 38.331/38.133/38.214/38.213/38.215/38.211/38.212/38.306/38.304, then 38.321/322/323, then the remainder.
- Pilot key specifications for one WG before expanding to all five.

### D3. Ontology identity (major schema change)

- **(a), selected:** Key each Spec by release (`tdoc:spec/38_133/Rel-15`), add the release to Section IDs (`38.133-Rel-15-9.10`), and link Spec to Release with `inRelease`. This simplifies retrieval and avoids collisions, with roughly five times as many nodes.
- (b): Keep abstract Spec/Section hubs and add SpecVersion/SectionVersion layers. This improves normalization but complicates queries and loading.
- (a) retains simpler KG queries and Qdrant foreign keys. Consider a supporting abstract hub for release-independent aggregation CQs.

### D4. WG execution sequence

- Change the shared TTL once in Stage 3. Repeat collection, parsing, and embedding by WG in Stages 1, 2, 4, and 5.
- Pilot the eight-specification RAN1 path from end to end, then apply the validated approach sequentially to RAN2–5 (§3.3 delegation rule).

---

## 4. Stage plan (0–8)

> Dependency order: 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8. Stage 3 design may overlap Stages 1–2. Stage 3 is shared. Stages 1, 2, 4, and 5 repeat by WG.

### Stage 0 — Confirm design decisions

- Confirm D1–D4. The deliverables are §3 and a draft Phase-3/7 design addendum. No code is required. The decision belongs to the user.

### Stage 1 — Collect source data by release (RAN1 completed)

- Create independent `scripts/tsg/RAN/formal/common/phase-0/download_ts_releases.py`, preserving historical `update_ts.py` behavior for Phase 11. There are no imports between them. Decode the three-character base-36 version code `{major}{minor}{patch}`, group by major letter, and select the greatest minor/patch pair per release. Apply `--min-release` (default 15). Skip existing files and avoid deletions.
- Add `data/corpus/tsg/RAN/formal/TS/{WG}/source/{spec}/{release}/{file}` alongside the former flat layout. Merge `metadata/release_download_metadata.csv` by specification and release, recording spec, release, version, version_code, filename, status, size, and timestamp.
- **RAN1 result:** 36/36 downloads, no failures or deletions, matching the expected matrix of seven specifications across five releases plus Rel-19-only 38.291. The §4.2 header audit passed with one new item.
- 38.201 ships as legacy DOC. Stage 4 requires per-release conversion using `scripts/tsg/RAN/formal/RAN1/phase-0/transform/01_transform_doc_to_docx.py`.
- Five-WG upper bound: 93 specifications × about five releases, or **about 465 versions**. Exclude releases without an edition. Adjust the floor with `--min-release`.

### Stage 2 — Read the release from the cover

- Port TR `extract_release_from_cover` (zipfile and ET) to TS parsing. Extract the version and release from the DOCX cover and cross-check the filename letter. Prefer the cover when they disagree (lesson `lesson_tr_parser_cover_page_root_cause`).
- Check the quality heuristics against a baseline because string matching alone misses older cover formats.

### Stage 3 — Major ontology schema redesign

- Apply D3(a). Key Spec and Section by release, add `tdoc:specRelease` (Spec to Release) or `tdoc:inRelease`, and make `belongsToSpec` point to the release-specific Spec.
- Plan a SemVer major change from v3.0 to v4.0, update `owl:versionInfo`, `versionIRI`, and `priorVersion`, and synchronize `tdoc-ontology-shapes.ttl`.
- Migrate the existing latest-only data to its actual release. Snapshot before deleting anything.
- Update affected design docs, Phase READMEs, CLAUDE.md, and implementation_process.md together (§4.1).

### Stage 4 — Make the Phase-3 parser and loader release-aware

- Replace a fixed single DOCX per specification in `TS_FILES` with iteration across specification-release pairs. Emit the release on Spec and Section.
- Use release keys for Neo4j MERGE and repeat by WG.

### Stage 5 — Make the vector database release-aware (original rebuild plan)

> The original plan below proposed a fresh rebuild. The actual migration retained latest points, embedded only divergent groups, and added `isLatest`, `specReleases`, and `releaseAware`. See the opening status and `logs/common/RAN{N}/release-aware-migration/vdb_report.json`.

- The proposed new schema uses release-keyed sectionId and chunkId and `release` plus `specVersion` in an indexed payload, following TR and RAN5 CR. The original plan favored a rebuild because reuse would require rekeying old section IDs.
- **RAN1 pilot:** Re-embed fewer than 10,000 chunks. Snapshot the collection before dropping it.
- **Five-WG scale:** Estimate volume and effort and obtain confirmation for more than 10,000 chunks (§3.6). Retaining Rel-19 vectors with backfill could save one fifth, to be weighed at rollout.
- Use a local GPU encoder from `embedding_registry` per collection (§1.2). Monitor the persistent named Qdrant volume for the planned approximately fivefold storage increase.

### Stage 6 — Retrieve release-specific evidence

- Read the target release from the question and apply a Qdrant release filter. Prefer exact matching, with cumulative ≤Rel-N matches only when requested.
- Scope Neo4j MATCH patterns by release. This is the retrieval layer needed to address the original review case.

<a id="stage-7--답변단-땜질-정리--doctrine-갱신"></a>
### Stage 7 — Replace answer-layer workarounds and revise instructions

- Replace or downgrade `check_release_scope_leak`'s hard-coded markers in favor of the release filter.
- Compare presence across releases to derive first appearance and reduce dependence on `release_provenance`. Some metadata still requires the authoritative change history.
- Rewrite the latest-only assumptions in `system_prompt.md` §0.2b and §0.4.7c. Update CLAUDE.md, lessons, and design specifications.

### Stage 8 — Verify each WG and its CQs

- Perform the per-WG review required by §3.4. Add release-aware CQs, for example whether 38.133 §9.10 differs between Rel-15 and Rel-17. Recheck baseline drift (§5.2) and require all new CQs to pass.

---

## 4b. Documentation changes by stage

Update the design specifications and READMEs of every affected phase alongside the corresponding code and TTL changes (§4.1). Keep each update scoped to its stage. The table gives the RAN1 review scope and matching reference counts. Repeat the approach for RAN2–5 as they are added.

| Tier | RAN1 design specification | Stage | Change |
|------|---------------------------|-------|--------|
| Core rewrite | phase-3 `tdoc_ontology_specs(TS).md` (72) | 3/4 | Release-keyed Spec and Section identity replaces the single-version assumption |
| Core rewrite | phase-7 `tdoc_vectordb_specs(TS).md` (45) and README | 5 | Chunk payload `release` and `specVersion`, sectionId foreign key |
| Reference update | phase-1 `(Tdoc_list).md` (12) | 3/4 | Spec identity and release in the IRI |
| Reference update | phase-9 `(TR)VDB` (49) and phase-5 `(TR)` (44) | 4 (when redirecting references) | TRImpact points to release-keyed Sections consistently with TR targetRelease |
| Reference update | phase-8 `(CR)VDB` (29) and phase-4 `(CR)` (15) | 4 (when redirecting references) | CR modifiesSection points to release-keyed Sections |
| Reference update | phase-11 `TS_TR_CR_update.md` (22) and phase-10 (2) | 6/7 | Define incremental updates as keeping each release's final current |
| Small update | phase-2 (3) and phase-6 (1) | When references change | Align section reference notation |

Shared files: `ontology/schema/tdoc-ontology.ttl` (Stage 3), `tdoc-ontology-shapes.ttl` (Stage 4), CLAUDE.md §4.1, and `docs/common/process/implementation_process.md` (§4.1 synchronization across four areas).

**Script and process documentation.** The initial matrix tracked ontology and vector database specifications only. Include documentation of scripts and procedures in the same review (§4.1).
> - **Completed in Stages 1–2:** `docs/tsg/build/phase-0/step_3_specs_download.md` (shared guide with v4.0 banner, script, and commands) and `docs/tsg/RAN/formal/RAN{1~5}/phase-0/step3_specifications-download.md` (five WG banners). The new script uses a `Spec:` docstring field (§4.2).
> - **Deferred:** `docs/tsg/RAN/formal/RAN{1~5}/phase-11/{README,step1_config-state}.md` and maintenance guidance in `docs/tsg/build/phase-0` alongside the planned Phase-10/11 rollout. `data_collection_scope.md` can clarify version depth, and `new_wg_onboarding_guide.md` should reflect changes to download references.

**Phase-10/11 maintenance.** Maintain the latest final version of each specification in each release rather than updating one latest version.
> - A newly published minor version replaces the latest within its own release. For example, V19.4.0 updates Rel-19 and a V15.17.0 correction updates Rel-15. Refresh only that release's Spec, Sections, and chunks.
> - A new release letter, such as the first freeze in the Rel-20 `k` series, adds a specification-release pair and its Sections and chunks without modifying older releases.
> - Replace historical latest-only `update_ts.py` use with `download_ts_releases.py`. The proposal includes corresponding Phase-10/11 implementation, design specifications (`TS_TR_CR_update.md` / `new_meeting_update.md`), and state schema changes in the Stage 6/7 rollout after answer-generation work ends.

---

## 5. Workload by WG

| WG | TS specs | Versions at five releases (upper bound) | Note |
|----|---------:|----------------------------------------:|------|
| RAN1 | 8 | ~40 | Smallest pilot |
| RAN2 | 14 | ~70 | RRC specifications including 38.331 |
| RAN3 | 25 | ~125 | |
| RAN4 | 30 | ~150 | 38.133 RRM, largest volume |
| RAN5 | 16 | ~80 | CRs already contain release fields |
| **Total** | **93** | **~465** | Fewer when a specification has no edition in a release |

- Repeat collection (1), extraction (2), parsing/loading (4), and embedding (5) for all five WGs.
- Implement the schema (3), retrieval (6), and instructions (7) in the shared core once, adjusting WG queries as needed.
- Stage 3 has the highest schema impact. Stage 5 requires embedding work and Qdrant capacity. Stages 1, 2, and 4 are repeatable; 6 and 7 require design choices; 8 requires broad validation.
- The plan did not estimate elapsed time (§2.2). It estimated about four to five times the old corpus depth and one major schema migration.

---

## 6. Intended benefits

1. **Ground answers in the requested release.** Correct the class of answer that mixes later FR2-1/2, deriveSSB-r17, or Rel-16+ CSI-RS content into a Rel-15 response, including cases like RAN2_case_002. Move this protection from three advisory markers to the data layer.
2. **Establish when an information element or clause appeared.** Use differences among release corpora and rely less on separately cached change histories.
3. **Compare clause evolution.** Support questions such as what changed in §9.10 between Rel-15 and Rel-17.
4. **Trace evidence by version.** Link specifications to releases in the graph and retrieve chosen editions and evidence for changes between them.
5. **Simplify the answer stage.** Retire hard-coded markers and temporary instructions once equivalent support is exercised in retrieval.

---

## 7. Costs and risks

- **Stage 3 migration.** A breaking change across five WGs can produce conflicts or lose data. Follow the SemVer major process, snapshot Neo4j and Qdrant before deletion, run SHACL, and validate RAN1 first.
- **Older DOCX formats.** Cover and heading conventions can differ. An earlier lesson reported that without reading the cover, 92% of defects were missed. Check heuristic baselines and official covers in Stage 2.
- **Embedding and storage.** The original upper bound is about five times as many TS chunks and longer local GPU use. Monitor the persistent Qdrant volume (§1.2) and keep it outside temporary directories.
- **Nonexistent release editions.** Detect available releases on FTP rather than treating absent editions as failed downloads.
- **Scope growth.** Hold to latest-per-release and defer full minor-version histories (D1-B).
- **Re-embedding policy (§3.6).** Preserve existing vectors, backfill payload, and keep new embeddings selective. A previous redundant run took 32 hours.
- **Filter meaning.** Resolve exact versus cumulative release scope explicitly in Stage 6.

---

## 8. Reuse and retirement

| Action | Component | Plan |
|--------|-----------|------|
| Reuse | TR `extract_release_from_cover` (zipfile and ET) | Port to the TS parser in Stage 2 |
| Reuse | Filename letter-to-release mapping | Group downloads in Stage 1 |
| Reuse | TR/RAN5 CR `release` payload plus KEYWORD index | Apply to TS payload in Stage 5 |
| Reuse | `release_added` in `spec_chapter_map.yaml` | Add supporting chapter-level evidence |
| Retire or downgrade | Three hard-coded `check_release_scope_leak` markers | Replace with a release filter in Stage 7 |
| Rewrite | Latest-only premise in system_prompt §0.2b and §0.4.7c | Update after data-layer change in Stage 7 |
| Reduce | External `release_provenance_cache.json` dependence | Derive part of it from corpus differences in Stage 7 |

---

## 9. Stage completion checks

- Stage 1: Match the downloaded releases to available official FTP editions for each specification. No deletions.
- Stage 2: Compare the cover and filename release across the corpus and resolve every mismatch.
- Stage 3: Zero SHACL violations, saved snapshots, passing `audit_*` checks, and populated versionIRI and priorVersion.
- Stage 4: Parse every selected specification-release pair without Section key collisions.
- Stage 5: Check the `release` payload and KEYWORD index, with existing vectors preserved and payload backfilled.
- Stage 6: Test release-specific queries and verify that no later-release chunks enter their evidence.
- Stage 7: Run the §4.5 self-check, update advisory checks, and align all five instruction locations.
- Stage 8: Verify by WG, pass all new CQs, and resolve baseline drift.

---

## 10. Original rollout order

1. Confirm D1–D4 in §3, especially version depth and ontology identity.
2. Pilot one or two key specifications through Stages 1–6, such as 38.214 or 38.331 as named in the original plan. Confirm the implementation pattern and edge cases.
3. After the pilot, finish RAN1 and extend sequentially to RAN2–5 (§3.3).
4. Once all five WGs are loaded, complete Stage 7 instruction cleanup and Stage 8 validation.

> **Where to resume.** D1–D4 are decided. Stages 1–5 have outputs for five WGs. Review outstanding Stage 6 release filtering and Stage 7 instruction cleanup. Compare the §4 plan with the artifacts before deciding what to run.
