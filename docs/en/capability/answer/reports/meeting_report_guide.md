# Meeting technical analysis report

**English** · [한국어](../../../../capability/answer/reports/meeting_report_guide.md)

Prepare data and a Korean-language technical report from the Neo4j knowledge graph for a 3GPP RAN1 meeting.

> **Prerequisites for every run.** Follow the [report catalog prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and the [session work package or optional CLI instructions](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If normal generation exits 4, complete the work package and resume through that workflow. The examples below use a runtime code directory with the relevant meeting KG and document-type VDB collections, an absolute `$PY` path, and that directory's `.env`.

---

## Overview

| Item | Details |
|:-----|:-----|
| Generator | `scripts/capability/answer/reports/generate_meeting_report.py` |
| Output | `logs/capability/answer/reports/meeting_report_{meeting}.md` |
| Data | Neo4j KG (Phases 1–4) |
| Writing modes | Active conversation by default (`session`), optional CLI delegation, `--no-llm` for an unfinished data draft, or `--analysis-json` to re-render from stored data and reviewed analysis |
| Completion | Confirm original sources and evidence IDs in the selected DB scope, results of applicable checks, independent review, and the final file |

---

## Generate the report

```bash
# Generate using the active conversation work package, then resume
"$PY" -B scripts/capability/answer/reports/generate_meeting_report.py "RAN1#122"

# Produce only the data tables and appendices
"$PY" -B scripts/capability/answer/reports/generate_meeting_report.py "RAN1#122" --no-llm
```

**Prerequisites**
- Neo4j is running (`bolt://localhost:7687`, user `neo4j`, and `NEO4J_PASSWORD` from `.env`).
- The approved agent reviews KG evidence before writing the narrative.
- Phase 1–4 data is loaded.

### Review the analysis and re-render

Normal generation saves `source_data.json` and `analysis.json` together in a unique `analysis-*` subdirectory of the output directory and prints the analysis JSON path. The active agent reads the data and reviews `domain_syntheses.*.llm_text` and `llm_sections` in `analysis.json`. During review, keep the linked data file and SHA-256, meeting ID, per-domain counts, and agenda list intact so the report can verify the analysis against its inputs. Generate the final report using the generator.

```bash
# Replace the placeholder with the actual analysis-* path printed to the console.
ANALYSIS="logs/capability/answer/reports/analysis-<식별자>/analysis.json"
"$PY" -B scripts/capability/answer/reports/generate_meeting_report.py "RAN1#122" \
  --analysis-json "$ANALYSIS" \
  --output-dir logs/capability/answer/reports/reviewed-ran1-122
```

Keep both JSON files within the working source directory and choose a new output directory. Re-rendering verifies the stored data's SHA-256, the meeting, and the domain structure. It then repeats the original analysis checks and the final report checks. This mode makes zero new DB queries and zero new agent calls. `render_provenance.json` records the inputs, generator, and output SHA-256 values and the execution mode. Check citations, schedules, and counting units in the rendered report, then confirm completion alongside the independent review. Assess any issues in the check summary in the context of the cited source.

---

## Report structure

```
1. Executive summary                  ← agent writes in Korean
2. Meeting snapshot
   2.1 TDoc statistics (counts by observed status)
   2.2 Contributions by company (top 15)
   2.3 Decision totals
   2.4 Decision distribution by agenda item
   2.5 Specifications affected
   2.6 Decision distribution by report category derived from agenda
3. Technical subjects                 ← agent writes in Korean for eight domains
   3.1 AI/ML-based CSI compression
   3.2 SRS and CSI enhancements
   3.3 Ambient IoT (R2D/D2R)
   3.4 NR ISAC
   3.5 Non-terrestrial networks (NTN)
   3.6 6G radio interface
   3.7 MIMO and beam management
   3.8 Rel-19 maintenance and other
4. Company trends
   4.1 Contributions (distinct referencing Agreements per 100 submitted TDocs)
   4.2 FL and Moderator activity
   4.3 Competitive landscape          ← agent writes in Korean
5. Technical trends and recommendations ← agent writes in Korean
Appendix A: Agreement excerpts (Unicode display conversion of contentWithEquations)
Appendix B: Conclusion and Working Assumption excerpts
Appendix C: Formula index (all Agreements, Conclusions, and WAs containing formulas)
Appendix D: Acronyms used and their expansions
```

---

## Technical domain mapping

`DOMAIN_MAP` classifies records by agenda-item number.

| Domain | Prefix | Related maintenance |
|:-------|:-------|:----------------|
| AI/ML-based CSI compression | `10.1` | `8.1.` |
| SRS and CSI enhancements | `10.2` | — |
| Ambient IoT (R2D/D2R) | `10.3` | — |
| NR ISAC | `10.5` | — |
| Non-terrestrial networks (NTN) | `10.6`, `8.11` | — |
| 6G radio interface | `11.` | — |
| MIMO and beam management | `8.2`, `8.4` | — |
| Rel-19 maintenance and other | All remaining | — |

Match the longest prefix first, such as `8.11` before `8.1`.

---

## Neo4j queries

| Function | Data | Used in |
|:-----|:-------|:---------|
| `fetch_meeting_info()` | Meeting metadata | Cover |
| `fetch_tdoc_stats()` | TDoc counts by observed status and top 15 companies | §§2.1 and 2.2 |
| `fetch_resolutions()` | All Agreements, Conclusions, and WAs | §§2.3–2.6, 3, and Appendices A and B |
| `fetch_company_contribution()` | Submitted TDocs and distinct referencing Agreements per company | §4.1 |
| `fetch_moderator_analysis()` | Companies responsible for FL or Moderator Summaries | §4.2 |
| `fetch_referenced_tdocs()` | References from Agreements to TDocs | Appendix A |
| `fetch_spec_mentions()` | Frequency of TS specification mentions | §2.5 |
| `fetch_agenda_item_stats()` | Decision distribution per agenda item | §2.4 |

A company's referenced-Agreement count is the number of distinct Agreements that directly cite one of its TDocs. An Agreement citing several of that company's TDocs counts once. Divide by the company's submitted TDocs and multiply by 100 to obtain Agreements per 100 TDocs. Values above 100 are possible. The measure describes direct references.

Section 2.6 groups `11.*` agenda items as 6G (Rel-21+), `10.*` as Rel-20, and the remainder as Rel-19. Confirm any release stated for an individual contribution in the original document.

---

## Make formulas readable in appendices

Appendices use `contentWithEquations` where available and `content` otherwise. `latex_to_readable()` converts supported LaTeX symbols and structures to display text. This is distinct from typesetting. Formulas that cannot be converted safely stay in their LaTeX source form so readers can check them.

### Main conversions (`_latex_inner_convert`)

| Input | Display behavior | Example |
|:-----|:----------|:-----|
| Greek letters and operators | Matching Unicode characters | `\alpha` → `α`, `\leq` → `≤` |
| Mathematical functions | Preserves function name | `\log_{10}` → `log_(10)`, `\sin^{2}` → `sin²` |
| Fractions | Parenthesizes numerator and denominator separately | `\frac{a+b}{c+d}` → `((a+b)/(c+d))` |
| Nested fractions | Preserves the inner fraction's grouping | `\frac{a}{\frac{b+c}{d+e}}` → `((a)/(((b+c)/(d+e))))` |
| Superscripts and subscripts | Single Unicode glyph or a parenthesized index | `^{2}` → `²`, `_{sb}` → `_(sb)` |
| Strikeout | Marks deleted content | `\sout{old}` → `[삭제: old]` |
| Overline | Names the operand | `\overline{x}` → `overline(x)` |
| Supported simple formatting | Displays inner text or a symbol | `\text{PDCCH}` → `PDCCH`, `\sqrt{x}` → `√(x)` |
| Supported environments such as matrix and cases | Represents rows and columns with text separators | ` ; ` separates rows, and a space-padded ` & ` becomes `, ` |

Fraction conversion checks braces to preserve the intended operation order. Subscripts and superscripts also handle nested braces. Keep an entire formula in LaTeX when it contains nested arguments that cannot be handled by simple formatting, unsupported commands such as `\hat` or `\binom`, or unprocessed escapes. For example, `\sqrt{a_{1}}` stays as written rather than being partially converted. When adding support, pair the conversion with a synthetic regression test and preserve the source meaning.

### Selected `_OPERATOR_MAP` mappings

| LaTeX | Unicode | Meaning |
|:------|:--------|:-----|
| `\circ` | `°` | Degree symbol |
| `\degree` | `°` | Degree symbol |
| `\times` | `×` | — |
| `\leq`/`\geq` | `≤`/`≥` | — |
| `\infty` | `∞` | — |
| `\pm` | `±` | — |

### Further cleanup (`latex_to_readable`)

| Operation | Example |
|:-----|:-----|
| Separate TDoc ID from following text | `R1-2506497FL...` → `R1-2506497 — FL...` |
| Normalize omitted-text markers | `<omitted text>` → `[...]` |
| Repair an embedded tab within a TDoc ID | `R1-2\t507297` → `R1-2507297` |
| Display other tabs as spaces | `1\t2` becomes `1 2` to keep adjacent values distinct |

---

## Agent prompt rules

The four prompts cover domain synthesis, the executive summary, competitive analysis, and recommendations. They share the following rules.

### Expand only known acronyms
- **Expand only an acronym whose meaning is known.** Keep the acronym as written if the expansion cannot be verified.
- Give the prompts the known lists: RMa, UMi, UMa, InH, PDCCH, SRS, CSI, BWP, DCI, NMSE, and SGCS.
- This addresses the v3.5 audit finding where SGCS appeared with two invented expansions.

### Use consistent Korean register
- Use `-습니다/-입니다` formal endings throughout.
- Avoid plain-register endings such as `-다/-한다/-였다/-했다` in the report.

### Start with the substance
- Skip introductions that merely announce the report, such as “The following is a report.”

### Use measured counts in competitive analysis
- Use only numbers in the provided data.
- Describe companies with nonzero FL or Moderator counts as having activity.

---

## Post-processing checks for unsupported output

Regular expressions and dictionaries detect or correct known output defects. These checks make no additional language-model calls.

### Pipeline

```
main()
  ├─ extract_all()                          Extract data from Neo4j
  ├─ _build_acronym_dict(data)              Build the acronym dictionary
  ├─ generate_domain_syntheses(data, acr)   Validate each response
  │    └─ validate_llm_output()
  ├─ generate_llm_sections(data, acr)       Validate each response
  │    └─ validate_llm_output()
  ├─ build_report()
  ├─ validate_final_report()                 Check the assembled report
  └─ _print_validation_summary()             Print the check summary
```

### Build the acronym dictionary (`_build_acronym_dict`)

The mapping uses three sources in priority order.

| Priority | Source | Description | Approximate entries |
|:--------|:-----|:-----|-------:|
| 1 (highest) | Built-in | Prompt allowlist and common 3GPP acronyms | ~40 |
| 2 | Extracted from sources | `ACRONYM(Full Name)` in Resolution `searchContent` | Variable |
| 3 (lowest) | `RAN1/domain_synonyms.json` | Uppercase keys such as MIMO and CSI | ~15 |

- Source extraction cannot override a built-in entry.
- Use `searchContent` to avoid false positives from LaTeX in `content`.
- Exclude Resolution ID prefixes `AGR-`, `CON-`, and `WA-` automatically.

### Four kinds of check

| Check | Severity | Automatic correction | Behavior |
|:-----|:-------|:---------|:-----|
| Invented acronym expansion | CRITICAL | Yes | Compare against the dictionary, then replace incorrect expansions or remove unverified ones |
| Number accuracy | CRITICAL | Warning only | Compare with context-specific ground truth such as Agreement or FL/Moderator counts |
| Math formatting artifact | MAJOR | Yes | Remove empty indices such as `_()^()` |
| Mixed register | MINOR | Warning only | Detect plain Korean endings such as `-한다.` or `-된다.` |

### Two stages of checking

1. **Per response.** Run `validate_llm_output()` after each response.
   - Domain synthesis: check that Resolution IDs exist.
   - Executive summary: compare global counts of Agreements, Conclusions, WAs, and TDocs.
   - Competitive analysis: compare claims of no FL or Moderator activity with actual counts.
   - Recommendations: compare counts for affected specs.
2. **Final report.** Run `validate_final_report()` after assembly.
   - Scan for math artifacts.
   - Detect remaining LaTeX (`$...$`).
   - Check whether one acronym has conflicting expansions.
   - Check the heading structure.

### Handling an agent error

In the default `session` mode, exit code 4 means the generator is waiting for the work package. Complete it and rerun the same command. Input-validation errors exit 2, and errors from a selected approved CLI propagate. `--no-llm` produces an unfinished data draft and skips final prose checks. For compatibility, validation ignores older markers `"(LLM 호출 실패: ...)"` and `"(LLM 합성 비활성화: ...)"`.

### Example console output

The runtime emits Korean messages. This English rendering illustrates the corresponding results.

```
=== Output validation results ===
  [CRITICAL] Invented expansion: SGCS(Spectral Gain...) → SGCS(Squared Generalized Cosine Similarity) → corrected
  [MAJOR] Math artifact: removed empty index '_()^()' → corrected
  [MINOR] Mixed register: detected plain ending '...한다.'
  Total: CRITICAL 1, MAJOR 1, MINOR 1 — 2 automatic corrections
```

---

## Normalize generated headings

`_fix_llm_heading_level` aligns generated headings with the report hierarchy.

1. Remove an inserted `## ...` title when it matches terms such as meeting, analysis, report, or Summary.
2. Demote remaining headings one level, from `##` to `###` and from `###` to `####`.
3. Apply the rules at all four insertion points, in §§1, 3, 4.3, and 5.

---

## Deduplicate Appendix A by Agreement content

When the same Agreement content appears under different agenda items, display the first copy and refer later readers to it.

- Key: `content.strip()` on the converted full body.
- Display: `**AGR-xxx** *(= AGR-yyy 와 동일)*` (“same as AGR-yyy”).
- The display changes, while the KG data remains intact.
- Total counts still reflect the original rows before deduplication.

---

## Appendix C formula index

Collect all Resolutions (Agreements, Conclusions, and Working Assumptions) containing formulas in one index.

- **Detection.** Greek characters (`αβγ...`), indices (`₀₁²³`), LaTeX blocks and preserved commands such as `\hat{x}`, and mathematical symbols (`≤≥±∞∫`).
- **Source.** Prefer `contentWithEquations` and fall back to `content`.
- **Conversion.** Apply `latex_to_readable()`, then test with `_has_formula()`.
- **Display.** `> 수식을 포함한 Resolution N건` gives the total, followed by each entry's ID, agenda item, and text.

### Historical verification

| Meeting | Resolutions containing formulas |
|------|:-------------------:|
| RAN1#122 | 34 |
| RAN1#122b | 20 |

---

## Version history

| Version | Date | Main changes |
|:-----|:-----|:---------|
| v2.0 | 2026-02-09 | Initial version with 14 sections, English excerpts, and `content` |
| v3.0 | 2026-02-10 | Restructured into seven sections plus appendices with Korean synthesis and `contentWithEquations` |
| v3.1 | 2026-02-10 | Improved LaTeX conversion for matrix and cases, escapes, TDoc separators, and omitted text |
| v3.2 | 2026-02-10 | Fixed generated heading depth (`###` to `####`), removed duplicate `##` titles, and strengthened heading prompt rules |
| v3.3 | 2026-02-11 | Fixed formulas with nested braces, converted matrix column separator `&` to `,`, deduplicated Appendix A by content, counted observed TDoc statuses, and aligned footer versions |
| v3.4 | 2026-02-11 | Added stack-based matching in `_match_brace()` and helpers `_process_frac`, `_process_subscripts`, and `_process_superscripts` |
| v3.5 | 2026-02-11 | Cleaned up step 11.5 `\` boundary artifacts, simplified `\sum` and `\prod`, and handled LaTeX spacing commands |
| v3.6 | 2026-02-12 | Mapped `\circ` to `°`, preserved functions such as `\log` at step 7.5, handled `\sout` and `\overline`, and added acronym, register, and data accuracy rules |
| v3.7 | 2026-02-12 | Added acronym checks, numeric verification, math artifact cleanup, register checks, and per-response plus final validation |
| v3.8 | 2026-02-12 | Added Greek variants such as `\varphi` and `\varepsilon`, expanded operators including `\lceil`, `\lfloor`, and `\rightarrow`, inserted spaces after formulas, removed tracked-change braces, and normalized hyphens for checks |
| v3.9 | 2026-02-12 | Added Appendix C and incorporated the Phase 2 parser's embedded table change (pipe-delimited tables in Agreement content) |
| v3.10 | 2026-02-27 | Converted bold to headings, prevented numbered domain subheadings, changed executive heading depth from #### to ###, and added annotations and interpretation guidance for the competitive-analysis ratio |

---

## Historical run results

### v3.5 completeness against all Neo4j records

| Check | RAN1#122 | RAN1#122b |
|----------|----------|-----------|
| Agreement IDs 1:1 | 296/296 PASS | 287/287 PASS |
| Conclusion IDs 1:1 | 27/27 PASS | 32/32 PASS |
| WA IDs 1:1 | 2/2 PASS | 3/3 PASS |
| Total TDocs | 1593=1593 PASS | 1563=1563 PASS |
| Full agenda item list | 50/50 PASS | 28/28 PASS |
| Appendix A counts per agenda item | All 48 matched | All 27 matched |
| Total across TDoc status rows | 1593=1593 PASS | 1563=1563 PASS |

### v3.5 audit findings before correction

| Severity | Count | Findings |
|:-------|-----:|:---------|
| CRITICAL | 3 | Invented SGCS expansion, inconsistent Xiaomi FL/Moderator activity in generated prose, and empty math `_()_()^()` |
| MAJOR | 7 | Missing degree mapping, lost `\log` function, empty variable parentheses, inconsistent FFS, heading violations, and missing recommendations section |
| MINOR | 13 | Canned language-model prose, mixed register, heading numbering inconsistencies, and similar issues |

### v3.6 fixes

| Issue | Change | Effect |
|:-----|:-----|:-----|
| Unmapped `\circ` became `{^ }` | Mapped `\circ` to `°` in `_OPERATOR_MAP` | Degree symbol displays correctly |
| Lost `\log` produced `_(10)` | Preserved functions at step 7.5 | `\log_{10}` displays as `log_(10)` |
| Invented SGCS expansion | Added known acronym list and a rule against guesses | Prevents unverified expansions in the prompt contract |
| Conflicting FL/Moderator activity | Added data accuracy rules to the competitive-analysis prompt | Aligns narrative with provided counts |
| Mixed formal and plain Korean | Added the formal-register rule to four prompts | Consistent register |
| Canned opening text | Asked prompts to start with findings | Direct opening |

---

## Current KG use and possible extensions

These are observations about the existing implementation. When checking a new internal build, compare its actual schema and query scope with the run requirements.

### Potential extensions

| Priority | Data | Value | Effort |
|:--------|:-------|:-----|:------|
| 1 | LS (Liaison Statement) | Analyze cross-WG coordination | EASY |
| 2 | CR and CR-to-Section links | Track changes by spec clause | EASY |
| 3 | Cross-meeting comparison | Analyze trends across meetings | MEDIUM |
| 4 | WorkItem-based domains | Replace hardcoded DOMAIN_MAP | MEDIUM |
| 5 | SessionNotes | Include session chair information | EASY |
