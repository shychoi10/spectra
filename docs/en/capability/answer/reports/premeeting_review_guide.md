# Pre-Meeting TDoc Review Report Guide

**English** · [한국어](../../../../capability/answer/reports/premeeting_review_guide.md)

Before a 3GPP RAN1 meeting, compare TDocs posted on FTP with existing agreements and decisions to identify potential conflicts. Use the findings and draft to help a standards team consider how to respond.

> **Common setup.** First follow the [catalog prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and [current-session task packs and optional CLI](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If standard generation exits with code 4, complete the linked task pack and resume the run. Run the RAN1 examples from the working source directory with the knowledge graph and relevant vector collections for that meeting. Use its `.env` and an absolute `$PY` path.

---

## Overview

| Item | Details |
|:-----|:--------|
| Script | `scripts/capability/answer/reports/generate_premeeting_review.py` |
| Output | `logs/capability/answer/reports/premeeting_review_{meeting}_{timestamp}.md` |
| Data sources | Neo4j KG (Phases 1–5) and Qdrant VDB (Phases 6–9) |
| Writing mode | Current conversation (`session`) by default. Optional CLI delegation. `--no-llm` produces an unfinished data draft. |
| Completion checks | Verify original sources and evidence IDs in the database scope you used, check results by type, confirm independent review, and inspect the final file. |
| Runtime | Measure retrieval, draft generation, and agent writing separately in your environment. |

---

## Run the generator

```bash
# Standard run with a current-session task pack, VectorDB, and Samsung as the focus company
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --focus-company Samsung

# Without an LLM (data tables and conflict detection only)
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --no-llm

# Without VectorDB (KG data only)
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --no-vectordb

# Minimal run to check the data structure
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --no-llm --no-vectordb
```

A normal VDB run calculates conflict scores after the connection, embedding, and lookup all succeed. An error or interruption at these steps stops the run before scoring or saving a report, leaving any previous report intact. A successful lookup that returns zero results is a valid input. With `--no-vectordb`, the user elects to omit vector search and W5 (number of VDB evidence items) is zero. Compare scores in light of the input scope and whether VDB was used. A run with `--no-llm` alone still uses VDB for scoring.

`--focus-company` defaults to `Samsung`. Selecting another company affects which TDocs are selected, the per-domain risk bonus (+0.03), the agent's recommendations, and the company detail tables. The match is a case-insensitive substring, so check the company names and TDoc list selected in your report.

```bash
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#122b --focus-company "회사 이름"
```

**Prerequisites**

- The registered RAN1 Neo4j partition is running, with authentication configured in the working source directory's `.env`.
- If using VDB, Qdrant is running at `http://localhost:6333`.
- Narrative writing requires evidence review by an approved agent. VDB search requires a local embedding model.
- Phase 1–5 KG data has been loaded.
- If using VDB, Phase 6–9 vector collections have been loaded.

---

## Report structure (six sections and three appendices)

```
§1 Executive Summary (LLM synthesis)              Top 3 risk domains and key points for action
§2 TDocs under review                            Counts by company and agenda
§3 Conflict analysis                             Candidates by domain, against prior agreements
  3.1–3.N Per domain                              Status, concerns, FFS items, recommended actions
§4 Spec impact                                   Relevant TS Sections and CRs
§5 Company positions                             Influence scores for major companies
§6 Recommendations and action items (synthesis)  Playbook (🟦), monitoring (🟨), and checklist
Appendix A: TDoc and agreement details for each candidate conflict
Appendix B: VectorDB retrieval evidence
Appendix C: Acronyms
```

---

Section 2.2 shows each company's submitted TDoc count and the count of distinct agreements that directly cite its TDocs. Agreements cited per 100 submissions is `100 × number of citing agreements / number of submitted TDocs`. It can exceed 100. The influence score is `submitted TDocs × 1.0 + citing agreements × 2.0`, normalized by the maximum across companies. These measures are distinct from the acceptance rate for contributions.

## Data flow

```
Phase 1–5 KG (Neo4j)                 Phase 6–9 VDB (Qdrant)
TDoc metadata                        TDoc text chunks (Phase 6)
Agreement text                       TS Section chunks (Phase 7)
Section hierarchy                    CR change chunks (Phase 8)
CR to Section links                  TR Section chunks (Phase 9)
TR to Spec links
    │                                     │
    └─────────────────────┬───────────────┘
                          ▼
    [1/5] Extract Neo4j data
          Nine fetch_*() functions populate the data dict.
    [2/5] Run semantic search on the VDB
          run_vdb_searches() builds the vdb_results dict.
    [3/5] Detect conflicts
          detect_conflicts() returns a conflicts list.
          Classify domains, match agreements, and compute risk scores.
    [4/5] Write the narrative
          synthesize_*() produces Korean analysis per domain.
          Four post-processing steps standardize the output.
    [5/5] Generate the report
          build_report() writes the Markdown file.
```

---

## Technical domain mapping

`DOMAIN_MAP` classifies TDocs by agenda item number.

| Domain | Prefix | Related maintenance | Description |
|:-------|:-------|:--------------------|:------------|
| AI/ML-based CSI compression | `10.1` | `8.1.` | AI/ML CSI feedback, data collection, and model pairing |
| SRS/CSI enhancements | `10.2` | — | SRS transmission enhancements and initial SRS/CSI triggering |
| Ambient IoT (R2D/D2R) | `10.3` | — | Rel-20 R2D/D2R evaluation scenarios |
| NR ISAC | `10.5` | — | Integrated sensing and communications performance metrics |
| NTN | `10.6`, `8.11` | — | GNSS resilience and NR-NTN/IoT-NTN maintenance |
| 6G radio interface | `11.` | — | 6GR design direction, waveform, and SCS |
| MIMO and beam management | `8.2`, `8.4` | — | Beam management, CSI enhancements, mTRP, and 3TX codebook |
| **Rel-19 maintenance and others** | *All other items* | — | Catch-all domain |

**Matching.** Try longer prefixes first. For example, `8.11` takes precedence over `8.1`.

**Two-step reclassification of catch-all items (v1.3+)**

1. Try to match keywords in the TDoc title to a known domain.
2. If no match is found, group by `agendaDescription`, for example `AI: Further NR coverage enhancements`.

---

## Neo4j and Qdrant queries

### Neo4j queries

| Function | Data | Used in |
|:---------|:-----|:--------|
| `fetch_meeting_info()` | Meeting number and working group | Cover |
| `fetch_tdocs_for_meeting()` | All TDocs for the current meeting | §2, §3, §5 |
| `fetch_prior_agreements()` | Agreements within the previous five meeting numbers | §3 conflict analysis |
| `fetch_company_breakdown()` | TDoc counts by company | §2, §5 |
| `fetch_agenda_resolution_counts()` | Resolution counts by agenda | §2 |
| `fetch_section_cr_history()` | CR history by Section from the previous five meeting numbers, up to 500 rows | §4 history and Hot Section counts |
| `fetch_open_ffs_items()` | Agreements marked FFS in the previous five meeting numbers, up to 100 rows | §3 FFS links |
| `fetch_agenda_desc_lookup()` | Agenda description text | Domain classification |
| `fetch_tdoc_references()` | Current-meeting references from agreements to TDocs | `tdocReferences` in extracted data |

### Qdrant vector search

In a standard run, `run_vdb_searches()` queries three collections for each domain.

| Collection | Use |
|:-----------|:----|
| `ran1_ts_sections` (Phase 7) | Relevant TS Section evidence |
| `ran1_cr_chunks` (Phase 8) | Relevant CR change evidence |
| `ran1_tr_sections` (Phase 9) | Relevant TR Section evidence |

The submitted TDoc information passed along in a standard run is metadata such as title, company, and status. During conflict review, distinguish what metadata establishes from what the original text establishes. Check the original TDoc for parameter values or change proposals found in its body.

---

## Risk scoring (five factors)

`_compute_risk_score()` implements the multidimensional risk score introduced in v1.4.

| Factor | Weight | Normalization | Meaning |
|:-------|:------:|:--------------|:--------|
| W1: Prior agreement count | 0.30 | min(count, 30) / 30 | More past agreements provide a broader area to check for conflicts. |
| W2: Recent fraction | 0.25 | recent / max(total, 1) | Fraction of prior agreements with a meeting number within two of the target meeting. |
| W3: FFS history | 0.15 | min(count, 5) / 5 | Number of retrieved records marked FFS. |
| W4: TDoc activity | 0.15 | min(count, 20) / 20 | Number of TDocs at the current meeting. |
| W5: VDB evidence | 0.15 | min(count, 10) / 10 | Number of relevant items found by semantic search. |

**Bonus.** Add +0.03 if the domain has a TDoc from the company selected with `--focus-company`. This weighted score helps prioritize review. It is not a probability of an actual conflict. FFS inputs are records within the query window above. To determine whether the issue was resolved, link the original FFS and the subsequent decision by subject and applicable conditions.

**Thresholds**

- 🔴 **HIGH**: score >= 0.65
- 🟡 **MEDIUM**: score >= 0.30
- 🟢 **LOW**: score < 0.30

---

## Conflict detection algorithm

`detect_conflicts()` follows these steps.

```
1. Classify TDocs by domain.
   └─ classify_agenda_item() selects a named domain or the catch-all.
   └─ v1.6: Check content keywords for named domains too. Reclassify if they point to a different domain.

2. Reclassify catch-all TDocs (v1.3).
   └─ First try to match title keywords to a known domain.
   └─ Then group by agendaDescription.

3. Classify agreements with _classify_agreement_domain().
   └─ (a) Keyword matches produce a candidate domain.
   └─ (b) Check the agenda. If it indicates a different named domain, prefer the agenda.
   └─ (c) v1.7: For a catch-all agenda, check the candidate domain prefix.
       If the agenda does not belong to that prefix, disregard the keyword match and continue.

4. Match TDocs to agreements.
   └─ Exact: match within the same domain.
   └─ Fuzzy: match agendaDescription similarity (v1.6 threshold 4, with 20 stop words).

5. Compute the risk score, classify as HIGH, MEDIUM, or LOW, and sort by descending score.
```

---

## Narrative synthesis pipeline

### Synthesis functions

| Function | Output | Role |
|:---------|:------:|:-----|
| `synthesize_executive_summary()` | Summary | §1 top 3 risks and key points for action |
| `synthesize_conflict_analysis()` | Per-domain analysis | §3 conflict analysis for each domain |
| `synthesize_recommendations()` | Recommendations | §6 recommendations and action items |

### Conflict grades

Section 3 uses these evidence grades.

| Grade | Meaning | Choose one conflict type |
|:------|:--------|:------------------------|
| **[A] Direct conflict** | An explicit change to or reversal of an agreement | `Spec-text-conflict` / `Procedure-conflict` / `Parameter-range-conflict` |
| **[B] Interpretation risk** | Broadening or blurring the scope of an existing agreement | `Scope-expansion` / `Terminology-ambiguity` / `Implicit-override` |
| **[C] Related topic** | A related issue without a direct conflict | No tag |

Use TDoc metadata in the standard input to evaluate [B] and [C] candidates and identify originals to review. For [A], compare the proposed change in the TDoc body directly with the original agreement.

### Post-processing (four steps)

Apply these steps in order to the generated text.

```
1. latex_to_readable()       Converts supported math for display. Keeps unsupported math unchanged.
2. _fix_llm_heading_level() Normalizes Markdown heading levels.
3. _remove_meta_statements() Removes drafting remarks such as "이 분석은..." and "요약하면...".
4. _fix_conflict_grade()     Corrects violations of the [A] grading rules (v1.7 R22).
```

For supported math syntax and when to preserve the input as written, see the [meeting report guide](meeting_report_guide.md#make-formulas-readable-in-appendices).

---

<a id="a-등급-가드레일"></a>

## Criteria for grade [A]

### What must be verified

Check every grade [A] statement by the approved agent against its AGR ID citation. Post-processing checks the grade and citation format. Verify separately that the cited text supports the conclusion.

### Prompt instructions and code checks

**Prompt rules (v1.7 R20)**

1. Cite a specific AGR ID (AGR-XXX-...).
2. Use one of three conflict types (`Spec-text-conflict` / `Procedure-conflict` / `Parameter-range-conflict`).
3. Wording that signals uncertainty, such as "possible" or "potential," disqualifies a grade [A] claim.

**Code post-processing** applies deterministic corrections with `_fix_conflict_grade()` (v1.7 R22).

| Rule | Condition | Correction |
|:-----|:----------|:-----------|
| Type reserved for grade [B] | `[A/Scope-expansion]`, `[A/Terminology-ambiguity]`, or `[A/Implicit-override]` | Change to `[B/...]`. |
| Uncertainty wording | A qualifying phrase appears within the same numbered item. | Change to `[B/...]`. |
| Missing AGR ID | The same numbered item contains no `AGR-\d+-...` pattern. | Change to `[B/...]`. |

**Uncertainty patterns** (`_UNCERTAIN_PHRASES`) match the following Korean text.

```
가능성 | 잠재적 | 간접적 | 미칠 수 있 | 변경될 수 있 | 이어질 수 있 |
야기할 수 있 | 유발할 수 있 | 영향을 미칠 | 않으나 | 않지만 | 아니지만 |
불분명 | 모호 | 불확실 | 확인이 필요 | 만약 | 할 수 있
```

**Workflow.** The prompt sets the writing rules, post-processing checks the format, and an approved agent compares the original text with the conclusion.

---

## Version history

| Version | Main changes |
|:--------|:-------------|
| **v1.3** | Catch-all reclassification, consistent heading levels, broader VDB citations |
| **v1.4** | Five-factor risk scoring, agreement time bands, [A/B/C] grading, P0–P3, Hot Sections |
| **v1.5** | Company TDoc mapping by domain, date-range labels, conflict-type tags, response playbooks |
| **v1.6** | Agenda cross-checks, content reclassification, fuzzy matching stop words, [A] writing rules, separate modes |
| **v1.7** | Reverse prefix check for catch-all items, [A] conflict-type checks, post-processing corrections |
| **Current workflow** | `--focus-company` feeds analysis, scoring, prompts, and detail tables. Metadata and original-text review are kept distinct. |

### Improvements in detail (R1–R22)

| # | Change | Category |
|:--|:-------|:---------|
| R1 | Multidimensional risk score with five weighted factors | Scoring |
| R2 | Agreement time bands (recent, intermediate, early) | Data structure |
| R3 | Conflict evidence grades [A], [B], and [C] for the LLM | Prompt |
| R4 | P0–P3 priorities for Samsung TDocs | Data structure |
| R5 | Hot Section analysis (at least two past CRs with meeting numbers within three of the target) | Analysis |
| R6 | Company influence score | Scoring |
| R7 | Risk scores in the executive summary | Prompt |
| R8 | Samsung TDoc mapping by domain to prevent incorrect associations | Prompt |
| R9 | Clearer date-range labels for TDocs and agreements | Prompt |
| R10 | Conflict-type tags such as Spec-text-conflict | Prompt |
| R11 | TDoc numbers in Hot Sections | Data |
| R12 | Three-line Samsung playbook outlining what to defend, what to concede, and alternatives | Prompt |
| R13 | Cross-check agreement domain against the agenda | Domain classification |
| R14 | Reclassify TDocs in named domains based on content | Domain classification |
| R15 | More fuzzy matching stop words and a higher threshold | Matching |
| R16 | AGR ID citation required for grade [A] | Prompt |
| R17 | Separate playbook and monitoring modes | Prompt |
| R18 | Top-three risk format in the executive summary | Prompt |
| R19 | Reverse prefix check for catch-all agendas (NTN fix) | Domain classification |
| R20 | Stronger cross-check of grade [A] conflict types | Prompt |
| R21 | No [A/B/C] tags in §6 and distinct recommendations for monitoring | Prompt |
| R22 | Automatic correction by `_fix_conflict_grade()` | Code post-processing |

---

## Quality review criteria

| Dimension | What to assess | Score |
|:----------|:---------------|:-----:|
| Structure and readability | Report structure, flow, visual clarity | /10 |
| Risk scoring | Accuracy of the five-factor scoring and validity of HIGH/MEDIUM/LOW classifications | /10 |
| Technical accuracy | Correct domains and [A/B/C] grades, with checks for false positives such as NTN | /10 |
| Decision support | Specific TDoc/AGR citations, actionable recommendations, and playbook quality | /10 |
| Overall | Weighted average across the four dimensions | /10 |

Record the meeting, database scope, original IDs, generated file, reviewer, and reasons for the rating. Compare outputs with the same input scope and assess scores alongside the evidence.

---

## Verification checklist

After generating the report, check the following.

### 1. Review every grade [A] item

```bash
REPORT="logs/capability/answer/reports/premeeting_review_RAN1_122b_YYYYMMDD_HHMMSS.md"  # Replace with the generated file path
rg -n '\[A/' "$REPORT"
```

- Compare the original agreement against the conflict conditions in each `[A]` proposal. Record the citation format check and substantive review together.
- The historical L124 reproduction fixture recorded zero `[A]` items. Judge the expected count for a new meeting using evidence from that run.

### 2. Compare the agenda and domain classification

```bash
rg -n 'AGR-.*-9\.12' "$REPORT"
```

- This search finds previous examples involving `9.12.x`. Verify the classification using the target meeting's agenda description and current `DOMAIN_MAP`.
- If an agreement found here is assigned to NTN, check the original topic, the agenda number, and the prefix test in `_classify_agreement_domain()`.

### 3. Check for conflict tags in the §6 recommendations

```bash
awk '/^## 6\./,0' "$REPORT" | rg '\[A/|\[B/|\[C\]'
```

- **Expected:** zero matches. [A/B/C] tags belong in §3 only.

### 4. Differentiate monitoring by domain

```bash
rg -n '경쟁사 동향' "$REPORT"
```

- Check whether each matched statement includes specific TDocs, companies, FFS items, or other evidence for its domain.
- For each 🟨 domain, identify the technical question and what must be checked next.

### 5. Verify domain classification

Run in `--no-llm` mode and compare the TDoc and agreement counts for each domain with the input records. Review titles and agenda descriptions to check for TDocs from unrelated domains in catch-all groups such as `AI: ...`.

---

## Pitfalls and lessons

### 🔴 False positives from catch-all agreements in NTN

**Issue.** Agreements under agenda 9.12.x (CA switching and MCE) initially went into the catch-all. An NTN keyword in the agreement text then led to an incorrect NTN assignment.

**Cause.** `_classify_agreement_domain()` accepted matches on content keywords without checking whether a catch-all agenda such as `9.12.x` belonged to the NTN domain prefixes `10.6` or `8.11`.

**Fix (v1.7 R19).** `_agenda_in_domain()` checks that the agenda belongs to the domain inferred from keywords. If it does not match, the keyword match is disregarded.

**Lesson.** 3GPP terminology often spans domains, so cross-check keyword matches against a structural indicator such as the agenda prefix.

### Verify citations for grade [A]

**What to check.** AGR IDs and citations to original texts in grade [A] statements.

**How to check.** Review the grade and citation format with `_fix_conflict_grade()`, and compare the result with the original agreement.

**Post-processing (v1.7 R22).** `_fix_conflict_grade()` adjusts grades according to the rules. Review technical conclusions against the linked evidence.

**Completion.** Keep the grade and citation format results alongside the evidence from the originals. Evaluate quality for new internal data separately.

### 🟡 Generic recommendations for monitored domains

**Issue.** Six 🟨 domains with no Samsung TDocs had the same kind of general recommendation to watch competitors.

**Cause.** The LLM lacked domain-specific context such as TDoc count, the main companies involved, and FFS count.

**Fix (v1.7 R21).** `_get_top_companies()` extracts the main companies for each domain. The prompt now receives specific counts and requires a distinct technical issue for every domain.

### 🟡 False positives from fuzzy matching

**Issue.** Fuzzy matching associated unrelated TDocs and agreements.

**Fix (v1.6 R15).** Expanded the stop word list from 8 to 20 and raised the matching threshold from 3 to 4.

**Lesson.** Many 3GPP titles share keywords. Use a conservative stop word list and threshold.

### 🟡 Ambient IoT TDocs assigned to MIMO

**Issue.** An Ambient IoT TDoc was incorrectly assigned to MIMO based on a title keyword (`R2D`).

**Fix (v1.6 R14).** Check content keywords for named domains and reassign when they identify a different named domain.

**Lesson.** Cross-check agenda-based assignments against content, including assignments to named domains.

### Writing and review checks

- **Structure and readability.** Review headings, table placement, and citation placement.
- **Technical accuracy.** Check grade and citation post-processing results and compare technical conclusions with the original texts.
- **Decision support.** Check that company positions, timing, and counterevidence are linked in both the writing context and final report.

Measure writing quality and elapsed time separately in your environment.

---

## Apply the report to other meetings

### When you only need to change the meeting number

For another RAN1 meeting, such as RAN1#123:

```bash
"$PY" -B scripts/capability/answer/reports/generate_premeeting_review.py RAN1#123 --focus-company Samsung
```

**Prerequisite.** The meeting's TDocs must be loaded into the Phase-1 KG.

### When DOMAIN_MAP needs to change

When the agenda structure changes, for instance after the addition of a study item:

1. Edit `DOMAIN_MAP` in `scripts/capability/answer/reports/generate_meeting_report.py`.
   - Add a new prefix or change an existing one.
2. `generate_premeeting_review.py` imports the same `DOMAIN_MAP`, so it picks up the change automatically.
3. Verify domain classification in `--no-llm` mode.
4. Review TDoc titles and agenda descriptions still in catch-all, and update `DOMAIN_MAP` for recurring new topics.

### Checks for a new meeting

1. Check data extraction with `--no-llm --no-vectordb`.
2. Check whether TDoc and agreement counts by domain are reasonable.
3. Check the fraction in the catch-all domain. Extend `DOMAIN_MAP` if warranted.
4. Generate the complete report and perform all five verification checklist items.

---

## Related documents

| Document | Path |
|:---------|:-----|
| Meeting report generator guide | `docs/capability/answer/reports/meeting_report_guide.md` |
| Report catalog | `docs/capability/answer/reports/report_catalog.md` |
| Phase-1 spec (TDoc ontology) | `docs/tsg/RAN/formal/RAN1/phase-1/design-spec/tdoc_ontology_specs(Tdoc_list).md` |
| Phase-2 spec (final report) | `docs/tsg/RAN/formal/RAN1/phase-2/design-spec/tdoc_ontology_specs(Final_report).md` |
| Phase-3 spec (TS) | `docs/tsg/RAN/formal/RAN1/phase-3/design-spec/tdoc_ontology_specs(TS).md` |
| Phase-4 spec (CR) | `docs/tsg/RAN/formal/RAN1/phase-4/design-spec/tdoc_ontology_specs(CR).md` |
| Phase-5 spec (TR) | `docs/tsg/RAN/formal/RAN1/phase-5/design-spec/tdoc_ontology_specs(TR).md` |
| Phase-7 spec (TS VectorDB) | `docs/tsg/RAN/formal/RAN1/phase-7/design-spec/tdoc_vectordb_specs(TS).md` |
| Phase-8 spec (CR VectorDB) | `docs/tsg/RAN/formal/RAN1/phase-8/design-spec/tdoc_vectordb_specs(CR).md` |
| Phase-9 spec (TR VectorDB) | `docs/tsg/RAN/formal/RAN1/phase-9/design-spec/tdoc_vectordb_specs(TR).md` |
