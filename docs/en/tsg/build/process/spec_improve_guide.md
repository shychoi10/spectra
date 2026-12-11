# Managing Numbers in Design Specifications

**English** · [한국어](../../../../tsg/build/process/spec_improve_guide.md)

> Classify each number as a variable or move it out of the body.

---

## 1. Purpose

Manage identified numerical values in specifications to reduce maintenance,
put the values needed for implementation checks in one appendix, and keep
references between phases consistent.

---

## 2. Files in Scope

| Phase | Domain | Specification file pattern for RAN1–5 |
|-------|--------|-----------|
| 1 | TDoc metadata ontology | `docs/tsg/RAN/formal/RAN{N}/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md` |
| 2 | Final report ontology | `docs/tsg/RAN/formal/RAN{N}/phase-2/design-spec/tdoc_ontology_specs(Final_report).md` |
| 3 | TS structure ontology | `docs/tsg/RAN/formal/RAN{N}/phase-3/design-spec/tdoc_ontology_specs(TS).md` |
| 4 | CR ontology extension | `docs/tsg/RAN/formal/RAN{N}/phase-4/design-spec/tdoc_ontology_specs(CR).md` |
| 5 | TR ontology | `docs/tsg/RAN/formal/RAN{N}/phase-5/design-spec/tdoc_ontology_specs(TR).md` |
| 6 | TDoc vector database | `docs/tsg/RAN/formal/RAN{N}/phase-6/design-spec/tdoc_vectordb_specs(Tdoc).md` |
| 7 | TS vector database | `docs/tsg/RAN/formal/RAN{N}/phase-7/design-spec/tdoc_vectordb_specs(TS).md` |
| 8 | CR vector database | `docs/tsg/RAN/formal/RAN{N}/phase-8/design-spec/tdoc_vectordb_specs(CR).md` |
| 9 | TR vector database | `docs/tsg/RAN/formal/RAN{N}/phase-9/design-spec/tdoc_vectordb_specs(TR).md` |

**Direction of specification ID dependencies**

```
P1 (independent) → P2 → P3 → P4 → P5
P1 → P6                 P3 → P7 → P8
                        P5 → P9
```

### 2.1 Exclusions

| Phase | Name | Treatment |
|-------|------|------|
| 0 | Data Collection & Preparation | No design specification file |
| 10 | New Meeting Update Pipeline | Orchestration spec. No candidates for instance count or coverage V-IDs. Explicit external-specification, model, or collection names can get a V-ID for cross-phase references. |
| 11 | TS/TR/CR Update Pipeline | Same as Phase-10 |

> The Phase-10 and Phase-11 orchestration specs define execution order, settings,
> and idempotency for existing phases. They leave out variable figures such as
> instance counts and coverage. Hard-coded measurements, models, and collection
> names from another phase can drift without notice. Use a cross-phase reference.
> If the original phase has no V-ID for an item such as an embedding model
> setting, add Appendix A to Phase-10 or Phase-11 and assign an ID there.
> RAN1 examples include P10-V01 for the embedding model, P11-V01 sharing that
> setting, and P11-V02 through V04 for the TS, CR, and TR collection names.

---

## 3. Two Categories for Numbers

### 3.1 Classification

| Category | Conditions | Appendix A | Body | Update |
|------|------|-----------|----------|----------|
| **Variable (V-ID)** | Variable, necessary, and not directly countable, all three | Keep the `Pn-Vxx` ID | Cite `[Pn-Vxx]` | Update only the appendix |
| **Remove from the body** | All other numbers, including design figures, countable lists, totals, distributions, analyses, decision evidence, and hard-coded external-spec values | Move to Appendix A notes or subsections, or a separate operations or research document as appropriate | Remove the literal | — |

> This classification defines where numerical and configuration values belong
> and how the body references them. Keep the actual design and success criteria
> in the specification. Link values to the appendix or runtime settings.
> Put statistics, distribution counts, and decision evidence in Appendix A notes
> or subsections, or in an operations or research document.

### 3.2 Conditions for a Variable

| Condition | Meaning | Example that fails it |
|------|------|------------|
| **Variable** | Changes when new data is added | Three classes, fixed once the design is settled |
| **Necessary** | Required to check implementation against the spec | Number of classes used directly in CQs, when the list is sufficient |
| **Not directly countable** | Cannot be counted from a list or table in the body | Five inverse pairs listed directly above |

### 3.3 Numbers and Related Material to Remove from the Body

| # | Type | Meaning | Example |
|---|------|------|------|
| 1 | **Total** | Exists only as the sum of other values | “Property count = OP + DP” |
| 2 | **Countable** | Readable from a list or table in the same document | “11 classes” with the list above, or “### 3.1 Data Property (8 entries)” with an eight-row table |
| 3 | **Fixed ontology design count** | Stable after design decisions and countable in the body | “3 classes”, “25 CQs”, “15 OPs” |
| 4 | **Informative statistic** | A descriptive number for reference | Distribution of instance counts by class |
| 5 | **Enum distribution** | Count for each enum value | “Revised: 5,234, Approved: 3,201” |
| 6 | **Estimate** | Depends on a filter or prediction | “222 companies with at least 10 cases”, “about five expected” |
| 7 | **Preliminary or retired figure** | Already classified as unnecessary | “(Preliminary) inverse pair count” |
| 8 | **Accumulated total row or column** | Sum across phases | “Total \| 11+9+3 = 23” |
| 9 | **Vector database setting** | Values in code or configuration, such as model, metric, embedding dimensions, collection, or threshold. Cite the setting's location in the body. | “BAAI/bge-m3”, “distance: Cosine”, “threshold 0.7”, “collection: tdoc_chunks” |
| 10 | **Empty table or row** | Placeholder shell after removing numerical values | “OP \| (see list) \| (see list)” |
| 11 | **Project paths** | Avoid coupling the spec to a particular layout. Example paths use placeholders. | `scripts/tsg/RAN/formal/RAN{X}/phase-{N}/{module}/`, `ontology/output/` |

> Type 3 concerns the size of the ontology design, such as the number of
> classes, OPs, DPs, and CQs. Type 9 concerns implementation settings in vector
> database specs, such as model names or thresholds. In both cases cite the
> source for the value instead of writing it in the body. A model change also
> requires reviewing the associated implementation and validation criteria.
>
> Classify measured variable values using the three V-ID conditions and follow
> §4.3 for N/A entries explaining WG applicability. Other figures and settings
> should point to evidence in the relevant list, table, Appendix A note or
> subsection, or implementation code or settings.
>
> Place statistics, distributions, and counts removed from the body in this order.
> 1. **Appendix A notes column** for formulas, measurement timestamps, and small statistics.
> 2. **Appendix A subsections**, such as A.4 for distribution analysis and A.5 for larger design evidence tables.
> 3. **Separate operations or research documents** in `docs/common/standards/`, `docs/tsg/build/standards/`, or `docs/capability/answer/evaluation/evaluations/` for design analysis, proof-of-concept results, and impact assessments.
>
> Apply the removal rules only to the specification body (Steps 1–7).
> Appendix A's V-ID baseline values, notes, and subsections such as A.2 and A.3
> are where numbers are meant to be managed. Appendix A notes and subsections
> need not be updated with every measurement. Refresh baseline values in table
> A.1 when their measurements change (§4).
>
> After removing a derived total from the appendix, remove the copy in the body
> and point to its components. For example, change
> `520 (Cover Sheet [P4-V02] + No-Cover [P4-V10])` to
> `Cover Sheet [P4-V02] + No-Cover [P4-V10]`.
> An independently measured figure such as “125,480 total TDocs” is not
> classified as a derived total merely because it can be broken down.
>
> Derived ratios such as “999 (0.81%)”, numerator and denominator formulas
> such as “1,901/1,942 = 97.9%”, and other context in the Appendix A notes
> are not V-ID baseline values. They stay in the appendix and are outside
> the derived-total removal rule.
>
> Remove table structures left with only placeholders such as “-” or empty
> strings. Keep useful pointers to actual lists. Remove the whole table if
> all data cells are empty placeholders, a column if only that column is
> empty, or a row if only that row is empty.

---

## 4. Appendix A Structure

### 4.1 V-Only Identifiers

```markdown
## Appendix A: Baseline Figures

> This table holds the specification's numerical baselines.
> Update this table when a value changes.

| ID | Item | Baseline | Notes |
| --- | --- | --- | --- |
| Pn-V01 | ... | ... | ... |
| Pn-V02 | ... | ... | ... |
```

### 4.2 Naming

- Use `P{phase number}-V{sequence number}` in order from V01 with no gaps.
- Reserve V-IDs for numbers meeting all three variable criteria.
- After removing an ID, renumber the following IDs to close the gap.

### 4.3 Cross-Phase References

| Situation | Handling |
|------|------|
| Source phase V-ID is renumbered | Update referring phases. |
| Source phase V-ID is removed | Remove the referencing row or sentence. |
| Another phase's measurement is hard-coded in the body | Cite the original phase's V-ID, for example `see Phase-6 Appendix A [P6-V10]`. |
| **N/A V-ID for comparison across five WGs** | When an item exists in another WG but is outside this WG's input scope, mark it `N/A` in Appendix A and explain why. This comparison entry is separate from variable measurements. Check the WG's phase spec for current IDs and applicability. |

> Compress surviving IDs from V01 without gaps. For example, rename V01, V03,
> and V05 to V01, V02, and V03.
>
> Reference another phase's measurements as `see Phase-N Appendix A` or
> `[Pn-Vxx]` instead of writing the value directly in the body. The original
> phase's Appendix A is authoritative.
>
> An explicit `N/A` V-ID distinguishes a deliberate exclusion from an
> omission in a five-WG comparison, explains the decision to future authors,
> and leaves an ID for a possible scope change. Record the reason, such as
> the absence of ASN.1 IE definitions in a PHY spec, and other WGs' applicability
> in Appendix A notes.

---

## 5. Review Procedure

### 5.1 Recommended Eight Steps by Phase

Combine or omit steps where the review scope warrants it.

```
① Read the whole spec.
② Extract all Appendix A IDs and classify them as variable or for removal.
③ Find all body [Pn-*] references and map them.
④ Search for "Section A." and "Appendix A" references to find dangling references.
⑤ Review removal candidates, classification, integrity, and formatting.
⑥ Write change instructions with locations and before and after code blocks.
⑦ Find effects across phases by searching the other phase specs.
⑧ Compare all IDs again to check for omissions.
```

### 5.2 Four Checks

| Check | Description |
|------|------|
| **A. Figures for removal** | Figures that meet §3.3. |
| **B. V-ID classification** | B-1 is an assigned V-ID that misses the §3.2 criteria. B-2 is a qualifying value missing a V-ID. |
| **C. Appendix integrity** | Dangling body references missing from the appendix, and unused IDs found only inside Appendix A. See §7.1. |
| **D. Formatting** | Duplicated headers, malformed tables, or broken code blocks. |

### 5.3 Comparisons Across Phases

| Pair | Check |
|---------|----------|
| P1 ↔ P2 | Consistency of `P1-V**` references |
| P1 ↔ P6 | Preservation or renumbering of P1-V01 (total TDocs) |
| P2–P5 A.3 | Consistent removal of cumulative rows and individual values |
| P3 ↔ P7 | Consistent TS document and section counts |
| P4 ↔ P8 | Consistent CR counts |
| P5 ↔ P9 | Consistent TR counts (P5 V-IDs) |
| P7 ↔ P8 | sectionId metadata links |

---

## 6. Recommended Change Instructions

### 6.1 Template

```markdown
# Phase-N Specification Change Instructions

> Target: `docs/tsg/RAN/formal/RAN{N}/phase-N/design-spec/...`
> Guide: `spec_improve_guide.md`

## 0. V-ID Classification
### Retained V-IDs (X)
| Current ID | New ID | Item | Current value | Category | Evidence |

### Removed (Y)
| Current ID | Item | Previous value | Evidence |

## 1. New Appendix A
(V-only code block)

## 2. Changes
### Change N. [Step X §Y] (LN)
Before: (code block)
After: (code block)

## 3. Cross-Phase Impact
| Target phase | Referenced ID | Affected location | Handling |

## 4. Check for Omissions
| Check | Result |
```

### 6.2 Writing Rules

1. Locate each change as `[Step X §Y] (LN)`.
2. Supply before and after code blocks so the changes can be compared.
3. On ID changes, search every phase spec for `[Pn-*]` references.
4. Compare all IDs to catch missed entries.

> You can simplify the template for small changes. Keep line numbers and the
> before and after comparison.

---

## 7. Completion Criteria

| # | Item | Criterion |
|---|------|------|
| 1 | Unused IDs | Zero Appendix A IDs without body references outside the appendix. See the strict rule in §7.1. |
| 2 | Dangling references | Zero references in the body without an appendix entry. |
| 3 | Derived totals | Zero obsolete cumulative rows, columns, or total IDs. |
| 4 | Enum frequency counts | Remove count tables and retain the lists of accepted values. |
| 5 | Preliminary or retired entries | Remove all from Appendix A. |
| 6 | V-ID rationale | Measured values meet the three conditions. Explain N/A and orchestration items as in §§2.1 and 4.3. |
| 7 | Cross-phase consistency | All phases reflect the same renumbering. |

### 7.1 Strict Rule for Unused IDs

A V-ID connects text in the body to evidence in Appendix A. A reference in A.2
or A.3 that points back to an ID in A.1 remains inside the appendix and cannot
establish that the body uses the ID.

- **Used.** `[Pn-Vxx]` occurs in the body outside Appendix A at least once. The
  checker returns to the body at the next heading of the same or higher level.
- **Unused.** Any Appendix A definition that fails that test, including IDs
  mentioned only in appendix tables, notes, or summaries.

Common examples:

- `coverage [Pn-Vxx]` in an A.3 property table remains unused.
- `[Pn-Vxx] baseline` in an A.2 CQ table remains unused.
- `[Pn-Vxx]` in the evidence column of a §N.M body table counts as used.

Resolve in this order, consistent with the guide's procedure.

1. Add `[Pn-Vxx]` to the relevant body text, evidence column, or success criteria.
2. If the number follows directly from the design or is a derived total, remove
   the ID from Appendix A and renumber subsequent IDs.
3. A move within the appendix alone does not resolve an unused ID.

```bash
# Default: strict mode requires a reference from the body
python3 scripts/common/validation/verify_vid_references.py --wg RAN{N} --strict

# Reproduce historical reports that treated appendix references as usage
python3 scripts/common/validation/verify_vid_references.py --wg RAN{N} --strict --allow-appendix-internal
```

> Reserve `--allow-appendix-internal` for historical report reproduction.

---

## 8. Common Cases

These patterns recur in specification reviews. Confirm their actual locations
in each spec.

### 8.1 Ontology Specs (Phases 1–5)

| ID type | Treatment | Rationale |
|---------|------|------|
| Class, OP, and DP count | Remove | Fixed design, countable from lists (§3.3 types 2 and 3) |
| CQ count | Remove | Countable from the CQ list |
| Inverse pair count | Remove | Usually tagged preliminary and countable |
| Document scope count | Remove | Fixed design and countable from the list |
| Existing classes or relationships used in CQs | Remove | Countable |
| Required OP or DP count | Remove | Countable |
| Functional OP count | Remove | Countable |
| Total instance count (derived sum) | Remove | Derived total (§3.3 type 1) |
| Instance count per class | Variable | Parsing output changes and load validation needs it |
| Coverage rate | Variable | Changes with data and is required for constraint validation |

### 8.2 Vector Database Specs (Phases 6–9)

| ID type | Treatment | Rationale |
|---------|------|------|
| Model name, collection settings, threshold | Remove | Implementation constants (§3.3 type 9), look up in code or configuration |
| Chunk size and overlap, document classification boundaries | Variable or remove | Assign a V-ID only if all three §3.2 conditions hold. Being adjustable is insufficient. Refer to Appendix A or runtime settings for the other values. |
| Recall or precision targets | Remove | Fixed success criteria, independent of data changes |
| CQ category count | Remove | Fixed and countable from the CQ list |
| Input document count | Variable or remove | Cite the original phase's V-ID where available. Otherwise remove if countable from the list. |
| Chunk count | Variable | Parsing output varies and Qdrant load validation needs it |
| Point count | Variable (roughly the chunk count) | Needed for load integrity |
| Enum frequency counts | Remove | Enum distribution (§3.3 type 5) |
| Cumulative total | Remove | Derived total |
| Measured parser output such as counts by strategy or headings | Variable or remove | Use a V-ID only if all three conditions hold. Other numbers belong in Appendix A notes or subsections (§8.2.1). |
| Data analysis such as tokens or size distribution per TS | Remove from body | Appendix A notes or subsections, or operations and research docs (§3.3) |

#### 8.2.1 Keep Data Analysis Statistics Outside the Body

Apply §3.3 to vector database analysis such as token counts per TS, clause
size distributions, strategy counts, special element counts, cross-phase
comparison, and parser success rates. Use the placement order in §3.3.

> Put the actual decision in the body, such as “Split very large paragraphs
> by row or character. See [P7-V11].” Keep the analysis out of the body,
> including figures such as “748 over the limit across five WGs”,
> “8,192 × 0.8 = 6,500”, or “212 units between 0 and 100 tokens”. If a value
> satisfies the three variable criteria, assign it a V-ID.

#### 8.2.2 Coverage and Parsing Success Rates

| Situation | Handling |
|------|------|
| The originating phase defines a V-ID | Cite that V-ID, for example `[P4-V08]` for clausesAffected coverage. |
| The originating phase lacks the value and vector database parsing measures it | Create a V-ID if all three conditions hold. Otherwise move it from the body to Appendix A notes or subsections. |
| The measure differs from the originating phase's V-ID, such as a rate vs. a count | Assign its own V-ID. |

#### 8.2.3 Avoid Duplicate Figures in Vector Database Specs

The same figures can appear in Step-0 (background and analysis) and Step-2
(storage structure). Repeated figures make updates harder to maintain.

| Situation | Handling |
|------|------|
| The same figure appears in Step-0 and Step-2 | Put it in neither body section. Maintain one V-ID in Appendix A if it qualifies, or one separate location under §3.3 otherwise. Both sections reference that location (§8.2.1). |
| Step-2 transforms or reclassifies the figure | Treat it as a different value. Use a distinct V-ID if it qualifies, or a separate location under §3.3 (§8.2.2). |
| Clause size distribution repeats in §2 and §3 | Move it to one location under §3.3 such as an Appendix A subsection. Both sections reference it (§8.2.1). |

### 8.3 One ID Used with Different Meanings

An ID may mean different things in different parts of the body. Read each use
in context.

1. List all occurrences and determine each meaning.
2. Separate the meanings and keep a V-ID or remove the number as appropriate.
3. Document the original ID's multiple meanings and evidence in the change instructions.

Look for words such as “scope” to identify design values, “data source” or “X
documents” to identify actual processed counts, and “instance count” or “parse
results” to identify measured values. Apply the V-ID criteria to each meaning.

---

## 9. Outputs

| Output | Path |
|--------|------|
| This guide | `docs/tsg/build/process/spec_improve_guide.md` |
| Automated audit | `scripts/common/validation/spec_body_audit.py` |
| Optional phase findings and changes | `logs/common/RAN{N}/spec-inspection-improve/phase-{N}_detection.md` |
| Optional cross-phase verification | `logs/common/RAN{N}/spec-inspection-improve/cross_phase_verification.md` |

> Follow the WG-first directory rule in CLAUDE.md. Place WG logs under
> `RAN{N}/`. To record version history, use `RAN{N}/v{X}/` rather than a
> suffix on the WG directory. For the current version alone, use the WG root.

---

## 10. Review Notes

1. Use the same change scope for all five WGs. Agents can decide on formatting
   and prose clarifications, V-ID references, typo fixes, updates to measurements
   and appendices, filenames, and semantic changes within their delegated scope.
   Follow [AGENTS.md §3.1](../../../reference/AGENTS.md) for delegation and validation.
   - Semantic changes include cardinality (0..1 ↔ 0..*), adding or removing
     properties, relationships, or classes, changing CQ design, and changing
     gates or validation procedures. Compare sources, current specs, code, and
     measurements. Record the reason and affected scope. Update the spec,
     implementation, outputs, and docs together, then verify real execution
     and run negative and regression tests.
2. Check Appendix A measurement accuracy in a separate measurement task.
3. Fixed values such as `100%` and `0%` need no ID.
4. Keep lists of allowed enum values. Remove their frequency distributions.
5. Use the list or table itself for counts that can be read directly.
6. Remove derived totals and their rows or columns.
7. Search every phase for references before removing an ID.
8. Handle different meanings of the same ID separately (§8.3).
9. Remove empty rows, columns, and tables after numerical cleanup. A pointer
   to an actual list may remain under §3.3.
10. Put vector database analysis tables outside the body following §3.3
    regardless of annotations (§8.2.1).
11. Describe a statistic in one location and refer to it elsewhere (§8.2.3).
12. Limit this pass to numerical changes. Keep unrelated Markdown cleanup,
    including wrapping and block quote boundaries, separate.
13. Keep the body independent of internal layouts such as `scripts/`,
    `ontology/`, and `logs/`. Preserve paths used as values in JSON examples
    such as `"source": "data/corpus/tsg/RAN/formal/meetings/RAN1/derived/..."`,
    external URLs such as 3GPP links, and identifiers such as
    `domain_synonyms_ran1.json` and `tdoc-ontology.ttl`.
14. State the current design in Steps 1–7. Put history and dates elsewhere.
    - V-ID measurement dates go in Appendix A notes, for example “Measured
      in Neo4j on 2026-04-22.”
    - Design changes go in Appendix A history or a separate changelog.
    - Operations history goes in operations docs such as `logs/` or READMEs.
    - Move notes such as “added 2026-XX-XX”, “corrected 2026-XX-XX”, or
      “changed from X to Y” out of the body.
15. State decisions in the body and keep their supporting analysis elsewhere.
    - A suitable rule is “If HARD_MAX is exceeded, split by row or character.
      See [P7-V11].”
    - Move impact counts such as “748 across five WGs” or “6 in RAN1”,
      derivations such as “8,192 × 0.8 = 6,500” or “tiktoken measured about two
      chars/token, leading to about 80% of 8,192”, and findings such as a
      100,571-token 38.306 §4.2.7.2 BandNR chunk out of the body. Keep external
      settings such as the example 8,192-token limit of
      `text-embedding-3-small` outside the body under §3.3 type 9.
    - In order of preference, put formulas, dates, and corrections in
      Appendix A notes, decision and count history in an Appendix A history
      subsection such as A.3, substantial impact analyses, defects, and
      proofs of concept in another operations or research document, or
      change history in a separate changelog.

    > When the decision's rationale is needed, use the appendix rather than
    > the body. Appendix A is outside the §3.3 removal rule for numbers,
    > history, and calculations.
    >
    > The body states that HARD_MAX is the model input limit minus a safety
    > margin and that an oversized paragraph is split by row or character,
    > with the value in [P7-V11]. Keep the choice of 6,500, the measured
    > chars/token ratio, the example model's token limit, and the affected
    > counts as evidence outside the body.
    >
    > This level of abstraction keeps the next run valid when models,
    > thresholds, or affected counts change. Update the relevant V-ID values
    > and operational documentation.

---
