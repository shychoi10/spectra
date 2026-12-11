# End-to-End Review for a Working Group

**English** · [한국어](../../../../tsg/build/process/rigorous_review_guide.md)

> Read every document, code file, and competency-question (CQ) file in full.
> Count over the complete population. For sample-based checks of individual
> text and source alignment, record the population, selection method, sample
> size, and what was observed. Keep saved counts distinct from new service
> measurements. Run databases and models within the approved scope of the task.

> This is the final quality gate after implementing Phases 0–11 for one working
> group (WG) and before moving to another. The required method is a full read
> and comparison against evidence. Search can locate material, while the
> review still requires reading the files and checking the evidence.

---

## When to Use This Guide

- Once implementation and CQ validation are complete for Phases 0–11 of a WG
  (RAN1 through RAN5).
- Before moving to the next WG or handing work over for use in operations.
- When rechecking a WG previously marked complete.

Use this procedure to review a built WG in full before handoff. For a first
installation's small validation scope and commands, follow the
[Installation Guide](../../../common/process/internal_install_guide.md).
Start only the services and models needed for the current step, one after the
other, and check resources before and after.

## Requirements

| # | Requirement | Evidence of completion |
|---|------|-----------|
| 1 | **Read every file in full.** | Record review of the complete source file separately from search results. |
| 2 | **Support every finding with evidence.** | Give the location as file:line and the relevant original excerpt alongside the summary. |
| 3 | **Compare four layers.** | Match the design spec, implementation, documentation, and instances against each other. |
| 4 | **Check all figures.** | Recount current figures and confirm historical observations against their original evidence. Record input scope, version, date, counting method, and whether services were rerun. |
| 5 | **Review every phase, file, and CQ.** | Include each similar file individually. |
| 6 | **Complete all five areas.** | Mark the review incomplete if any area remains. |

Determine completion from the records and evidence for all five areas below.

---

## Five Review Areas

Review all five areas in order for each phase. A gap in any area leaves the
phase review incomplete.

### Area 1: Read the Design Specifications

**Purpose.** Extract specification requirements into a structured checklist
for comparison in areas 2–5.

**Scope.** Every `docs/tsg/RAN/formal/{WG}/phase-{N}/design-spec/*.md` file.

**Procedure**

1. List every file with `ls docs/tsg/RAN/formal/{WG}/phase-{N}/design-spec/` and
   check completeness.
2. Read each file from start to finish and track line numbers throughout.
3. Record each of the following.
   - Step list and order.
   - Input and output paths.
   - Schema for nodes, relationships, properties, or chunks.
   - Numerical targets in Appendix A (`P{N}-V{NN}`).
   - Parser strategy, including A/B/C/D, chunk size, and token limits.
   - CQ inventory, categories, and expected results.
4. Check internal consistency.
   - Do the Appendix A figures match the main text?
   - Does step N's output match step N+1's input?
   - Do the example TDoc, CR, and TR identifiers belong to this WG's scope?
   - Is the document clear of remnants from earlier WGs, such as `R3-` or `RAN3#`?

**Output.** `{phase-N}_spec_checklist.md` with checklist items by step, target, and
schema requirement.

**Insufficient checks**

- Concluding that something is absent from a grep search.
- Reading part of the design spec and assuming the shared structure is correct.
- Reading Appendix A while skipping the body.

---

### Area 2: Review the Implementation

**Purpose.** Verify that the scripts implement the specification completely and
accurately, with any additional behavior identified.

**Scope**

- All of `scripts/tsg/RAN/formal/{WG}/phase-{N}/`.
- Every Python file in that tree.

**Procedure**

1. Inventory every file using `find scripts/tsg/RAN/formal/{WG}/phase-{N} -name "*.py"`.
2. Read each file in full, including its import block.
3. Compare each item from the area 1 checklist with the code.
   - `[Implemented]` Give the file:line and original excerpt.
   - `[Missing]` Record the requirement present only in the design spec.
   - `[Out of scope]` Record behavior in code beyond the design spec.
4. Check five aspects of every script.

   | Aspect | Check |
   |------|----------|
   | Inputs | Are the paths those declared in the spec? Does the code check that inputs exist? |
   | Outputs | Do output paths and schema match the spec? |
   | Error handling | Review the exception scope and logging. |
   | Edge cases | Check empty input, large inputs, duplicates, and Unicode. |
   | Dependencies | Look for hard-coded environment settings, ports, and passwords. |

5. Look for less visible defects.
   - Hard-coded paths, ports, or IDs.
   - Duplicated logic.
   - Dead code and blocks commented out.
   - TODO, FIXME, and XXX markers.
   - Remnants of an earlier WG, such as an `R3-` pattern or port 7689.

**Output.** `{phase-N}_impl_review.md` with checklist evidence and issues.

**Insufficient checks**

- Judging dependency correctness from `grep import` alone.
- Judging functionality from signatures alone.
- Reading one file and extrapolating to the others.

---

### Area 3: Review the Documentation

**Purpose.** Verify all figures and paths stated in the documentation.

**Scope**

- `docs/tsg/RAN/formal/{WG}/phase-{N}/README.md`.
- Every `docs/tsg/RAN/formal/{WG}/phase-{N}/step*.md`.
- Other phase documentation. Design specifications are covered in area 1.

**Procedure**

1. List every file with `find docs/tsg/RAN/formal/{WG}/phase-{N} -name "*.md" -not -path "*design-spec*"`.
2. Read each file all the way through.
3. Record all numerical claims.
   - Nodes and relationships, chunks, and points.
   - CQ PASS, FAIL, and WARN counts.
   - Files, meetings, and TS and TR documents.
4. Check each figure against measurements.
   - Neo4j and Qdrant counts from direct queries.
   - File counts using `find` and `wc`.
   - CQ results in `logs/tsg/RAN/formal/{WG}/phase-{N}/cq_*_results.json`.
5. Check all documented file and directory paths.
   - Confirm they exist.
   - Confirm the referenced scripts can run.
6. Check consistency.
   - Figures in the README and step pages match.
   - Step outputs match subsequent step inputs.
   - No previous WG's domain identifiers remain where this WG's apply.
   - Actual CQ results files agree with the documented numbers (lesson 28).

**Output.** `{phase-N}_docs_review.md` with a table of all figures and paths and
a list of mismatches.

**Insufficient checks**

- Assuming that current figures were verified in the past.
- Checking only the most prominent figures.
- Sampling only a subset of paths.

---

### Area 4: Review Stored Instances

**Purpose.** Compare the complete Neo4j and Qdrant scope, counts, IDs, and
required-property constraints with the spec. Record separately the scope of any
sample-based checks of text meaning and alignment to original material.

**Scope**

- Neo4j labels and relationship types for the selected WG.
- The primary (`tdoc_chunks`, `ts_sections`, `cr_chunks`, and `tr_sections`) and
  auxiliary or test collections actually built in Qdrant for the selected WG.

**Procedure**

#### Neo4j (Phases 1–5)

1. **Inventory the graph.**
   ```cypher
   MATCH (n) RETURN labels(n) AS labels, count(*) AS cnt ORDER BY cnt DESC
   MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS cnt ORDER BY cnt DESC
   ```
2. **Check properties per label.** Count all required-field violations. For
   individual values or source alignment, record the population and selection
   rationale of the sample.
3. **Check orphan nodes.** Find nodes with no relationships.
4. **Check WG prefixes.**
   ```cypher
   MATCH (t:Tdoc) WHERE NOT t.tdocNumber STARTS WITH $tdocPrefix RETURN t LIMIT 5
   MATCH (m:Meeting) WHERE NOT m.canonicalMeetingNumber STARTS WITH $meetingPrefix RETURN m LIMIT 5
   ```
   Set parameters from the selected WG's registry. RAN1 uses `R1-` and `RAN1#`.
5. **Check nulls in required properties.** Measure the actual null rate for
   fields marked required in the specification.

#### Qdrant (Phases 6–9)

1. Compare all collections from `get_collections()` with the selected build
   scope and registry. Include derived text, email, and test collections when used.
2. Compare point counts with parsed outputs in `vectordb/parsed/{tdocs,ts,cr,tr}/{WG}/`.
3. Check payload completeness.
   - Use the collection specification to define required fields and formats and
     where empty values are allowed. Count violations over the full scope.
   - Apply the distinct ID and payload contracts for TDoc, TS, CR, and TR.
4. Check vector dimensions, finite values, and zero-vector constraints for the
   selected model. Record which checks used the entire set and which used a sample.
5. Compare actual collections and aliases with Phase-10 and Phase-11 naming
   expectations (`{wg}_*`).

#### Phases 10–11 (Update Pipeline)

- Check the most recent run log.
- Validate state files.
- Compare Neo4j and Qdrant for consistency.

**Output.** `{phase-N}_instance_review.md`.

- Measured node, relationship, and point counts.
- Orphans, empty fields, earlier WG remnants, and naming mismatches.

**Insufficient checks**

- Checking node counts without checking payload.
- Checking that collections exist without counting points.
- Substituting an earlier pass for a current check.

---

### Area 5: Review Competency Questions

**Purpose.** Validate the CQ dataset and result files and verify reported figures
against actual measurements.

**Scope**

- Dataset at `logs/tsg/RAN/formal/{WG}/phase-{N}/cq_test_dataset.json`.
- Results at `logs/tsg/RAN/formal/{WG}/phase-{N}/cq_*_results.json`.

**Procedure**

1. Read every CQ in the dataset.
   - Is the search phrase or Cypher query specific enough to run?
   - Was the expected result independently determined instead of copied from the
     search results (lesson 29)?
   - Is the recommended `selection_method` present?
   - Are the TDoc and meeting numbers free of remnants from a previous WG?
2. Confirm that all CQ result JSON files exist (lesson 28).
3. Match the result files' PASS, FAIL, WARN, SKIP, and DEFER totals to the docs.
4. Examine each FAIL, WARN, SKIP, and DEFER individually.
   - FAIL. Diagnose the cause, check the fix, and rerun to see whether it passes.
   - WARN. Diagnose and correct the cause (lesson 25).
   - SKIP. Check whether a technical limit or a missed run caused the skip.
   - DEFER. Reassess whether it can run and determine the outcome from a real run.
5. Rerun every CQ against the current database and verify a 100% pass.

**Output.** `{phase-N}_cq_review.md`.

- Complete CQ list and current status of each question.
- FAIL, WARN, SKIP, and DEFER history and resolution.
- Final pass rate.

**Insufficient checks**

- Excusing a FAIL because another WG behaves similarly (lesson 25).
- Leaving DEFER without resolving results.
- Reporting PASS without the result files (lesson 28).
- Relying on documented counts without rerunning CQs.

---

## Execution Order

### Review One Phase at a Time

Follow the dependencies in `scripts/common/bootstrap/stages.yaml` and the WG
specification. Phase-3 structural parsing and loading run separately from entity
loading and CQs, which depend on Phase-7 collections. Review the latter after
Phase-7. A phase is complete after checking all five areas and each dependency.

Within each phase:

1. Read the design specification and build the checklist.
2. Compare the implementation with the checklist.
3. Review documentation figures and paths.
4. Compare instance data with measurements.
5. Rerun CQs and verify 100% PASS.
6. Write the phase review report.

### Managing Context for Large Files

> **Full reading and division of work.** Follow [AGENTS.md §0.2 and §3.7](../../../reference/AGENTS.md).
> When the user explicitly requests multiple agents, assign numbered groups of
> files. Each reviewer reads the complete assigned files. Record the source
> ranges, file hashes, reread after edits, and validation evidence. The lead
> reviewer compares each report with the actual outputs.

- Read large files from beginning to end in consecutive ranges and log each
  range's beginning and end.
- Separate phase context. Keep only a summary in the main context at the end of
  a phase, with source material and findings saved in the report.

---

## Output Layout

```
logs/common/{WG}/verification/full-review/
├── phase-0/
│   ├── spec_checklist.md
│   ├── impl_review.md
│   ├── docs_review.md
│   ├── instance_review.md
│   └── cq_review.md
├── phase-1/...
├── ...
├── phase-11/...
├── summary.md              # Summary across phases
└── action_items.md         # Prioritized list of changes
```

### Phase Review Report Template

Use this structure for each `phase-{N}/*_review.md`.

```markdown
# Phase {N} - {Area} Review Report

## Files reviewed
- file_path_1 (N lines)
- file_path_2 (M lines)
- ...

## Design specification checklist from area 1
| # | Specification requirement | Implementation location | Status |
|---|--------------|-----------|------|
| 1 | ... | scripts/tsg/RAN/formal/{WG}/phase-N/... | ✅ |
| 2 | ... | - | ❌ Not implemented |

## Findings and evidence
### Issue #1: {Title}
- **Location**: `file_path:line_no`
- **Source excerpt**:
  ```
  {Exact code or text excerpt}
  ```
- **Defect**: {What is wrong}
- **Impact**: {Effect on retrieval, parsing, or CQs}
- **Proposed fix**: {Specific change}

## Figures compared (where applicable)
| Item | Docs | Measured | Match |
|------|------|------|------|
| ... | 889,576 | 879,749 | ❌ |

## Verdict
- Review outcome: {PASS / ISSUES FOUND}
- Open issues: N (see action_items.md)
```

### Summary Template

```markdown
# {WG} End-to-End Review Summary

## Review period
{YYYY-MM-DD} to {YYYY-MM-DD}

## Results by phase
| Phase | Area 1 | Area 2 | Area 3 | Area 4 | Area 5 | Issues |
|-------|-------|-------|-------|-------|-------|---------|
| 0     | ✅    | ✅    | ⚠️    | ✅    | ✅    | 2       |
| 1     | ...   | ...   | ...   | ...   | ...   | ...     |

## Issues by severity
- Critical (spec violation or data error): N
- High (CQ failure or implementation mismatch): M
- Medium (disagreement in documented numbers): K
- Low (comment or style): L

## Top 10 findings
{In priority order}

## See action_items.md
```

### Action Items Template

```markdown
# {WG} Review Action Items

## Priority: Critical
- [ ] #001 Phase N: {Issue summary} (file:line)
  - Owner: user/Claude
  - Change: {Specific proposal}

## Priority: High
- [ ] ...

## Priority: Medium
- [ ] ...

## Priority: Low
- [ ] ...
```

---

## Review the Review

After writing the report, answer these questions.

1. **Did you read every file to the end?** Can you give the last line number for each?
2. **Did you verify all numerical evidence?** Are current recounts distinct
   from checks against historical records? Are unverified items identified?
3. **Did you provide evidence?** Include file:line and an excerpt alongside
   conclusions about correctness.
4. **Did you check every file for remnants of previous WGs?** Sampling files
   cannot satisfy this check.
5. **Did you analyze all FAIL, WARN, SKIP, and DEFER cases separately?** A general
   Other category cannot substitute for explanations.
6. **Are action items concrete?** Give file:line and a specific change.

If any answer is no, mark that phase's review incomplete and repeat the
unfinished checks.

---

## Related Documents

- `docs/tsg/build/process/multi_wg_verification_guide.md` for phase verification
  and comparisons of WG structures and results.
- `docs/tsg/build/standards/cq_validation_workflow.md` for designing and
  validating competency questions.
- `CLAUDE.md` for shared execution and validation rules. Follow the
  [Re-embedding Policy](../standards/reembedding_policy.md) for re-embedding.

---

## History

- 2026-04-15. Written after the RAN1 review exposed a gap in the existing guide,
  following lesson 31 on requiring evidence for re-embedding.
