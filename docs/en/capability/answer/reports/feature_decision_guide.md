# 6G feature decision report and lock-in recommendation

**English** · [한국어](../../../../capability/answer/reports/feature_decision_guide.md)

Use 3GPP RAN1 KG and VDB data to assess agreement on a 6G feature and recommend when to lock in an early design.

The current implementation analyzes **6G channel bandwidth and subcarrier spacing**. The same framework can be adapted to other features.

> **Shared setup.** Follow the [report prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and [current conversation or optional CLI workflow](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If a standard run exits with code 4, use the linked task package procedure to write the report and resume. The RAN1 examples below use an absolute `$PY` path and the work source directory's `.env`. That directory needs access to the meeting KG and the VDB collections for the requested source types.

> **Review extracted positions.** The runner parses the original position JSON written in the current conversation or returned by the optional CLI, then runs the existing evidence checks and convergence calculation. Invalid JSON and missing required values are recorded as failures. Per-company object extraction gets one retry. A valid empty array is retained, while source and independent review establish whether the company actually has no position in scope. Treat convergence and lock-in recommendations from `--no-llm` as a data draft with incomplete decision inputs.

---

## Overview

| Item | Details |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_feature_decision_report.py` |
| Output | `logs/capability/answer/reports/feature_decision_6g_v{N}_{timestamp}.md` |
| Data sources | RAN1 Neo4j KG, local TDoc chunks, and Qdrant collections `ran1_tdoc_chunks`, `ran1_ts_sections`, `ran1_cr_chunks`, `ran1_tr_sections` |
| Writing mode | Current conversation by default (`session`), optional CLI delegation, or `--no-llm` for an incomplete data draft |
| Completion checks | Inspect the source text and evidence IDs from the queried DB scope, checks by type, independent review, and final file |

---

## Run the report

```bash
# Standard report (write in the current conversation and resume using the task package)
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py

# Data tables and appendices only
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py --no-llm

# Limit the scan to the latest N meetings
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py --meetings 15

# Set an output directory
"$PY" -B scripts/capability/answer/reports/generate_feature_decision_report.py --output-dir /path/to/dir
```

**Prerequisites**

- Run RAN1 Neo4j. The connection URI comes from `axis.bolt_uri("RAN1")` and authentication comes from the work source directory's `.env`.
- Run Qdrant (`http://localhost:6333`).
- Have the approved agent review the evidence for the narrative. VDB search also needs the local embedding model.
- Prepare the KG for the chosen meetings and `vectordb/parsed/tdocs/RAN1/<회의>/<TDoc>/chunks.json`. The script uses these local files for meeting discovery.
- Build the Qdrant collections for the chosen source types. Their embedding models must match the local registry.

The cover and relevant appendices show query counts and the status for each collection: succeeded (`성공`), partly failed (`부분 실패`), failed (`실패`), or not run (`미실행`). This distinguishes a successful empty search from a connection, embedding, or query failure. If some queries fail, the report preserves the evidence retrieved and the number of failures. If VDB search stops altogether, the report continues with the KG and local TDocs and leaves VDB inputs empty. Check the cover's evidence input list and search status and recheck any collections you still need. Treat failed or unrun searches as unknown coverage. Error records contain the exception type and failure count only.

---

## Report structure

```
§0 Analysis background
   - Analysis scenario
   - Key terms (BW and SCS options)
   - Meeting coverage table (range and data counts)
§1 Lock-in recommendation (LLM synthesis)
   - Recommendations and conditions for review by extracted band and parameter
   - Evidence IDs, quotations, and verification status
§2 Analysis of key companies (LLM synthesis)
   - Narrative on the positions of five leading companies
   - Direction of convergence across companies
§3 Risk assessment and timeline (LLM synthesis)
   - Risks for settled and unsettled decisions by scenario
   - Implementation impact of delaying lock-in
§4 5G NR baseline (reference)
   - Compare the conditions in the retrieved TS with the extracted candidates
§5 Agreement summary (one page)
   - Decision matrix: convergence score by option
Appendix A: Decision matrix and convergence calculation evidence
Appendix B: Positions (recency display weights and [VERIFIED]/[UNVERIFIED])
Appendix C: Evidence chain (KG Agreement provenance)
Appendix D: TDoc text excerpts (VDB: tdoc_chunks)
Appendix E: Original Agreements and Conclusions (direct KG query)
Appendix F: TR 38.760-1 search results (VDB: tr_sections)
Appendix G: 5G NR specification excerpts (VDB: ts_sections)
Appendix H: CR change text excerpts (VDB: cr_chunks)
```

---

## Analysis methods

### Find the latest N meetings

Scan the local meeting data directory for the latest N meeting numbers and include meetings with a TDoc under an agenda starting with `11`. `--meetings N` sets how many meetings to inspect. Fewer can qualify. Per-meeting KG queries and TDoc VDB search use the selected meeting range. TS, TR, and CR searches retrieve relevant evidence from their local collections.

### Display weights by recency

Appendix B orders each position by the weight of the latest meeting among its supporting TDocs. The weights are for display only and do not affect synthesis input or convergence scores.

- Latest meeting: weight 1.0.
- Earlier meeting: `max(0.3, 1.0 - gap × 0.15)` (decay rate = 0.15, minimum = 0.3).
  - A meeting number difference of 1 gives 0.85 and a difference of 2 gives 0.70. The script treats `#122b` as `122.5`, giving a gap of 0.5 from `#122`. A missing meeting mapping gives a display weight of 0.50.

### Convergence score

Count decisions in the selected KG meetings whose text (`searchContent`) matches channel bandwidth or SCS keywords. The result is a rule-based review indicator from 0 to 1. Read it in the context of the input scope and weighting rules below. The authoritative implementation is `compute_convergence` in `scripts/capability/answer/reports/generate_feature_decision_report.py`.

- `agr` counts matching Agreements, `ffs` counts matching Agreements marked FFS, `con` counts Conclusions, and `wa` counts Working Assumptions.
- `total = agr + con + wa`. The score is `(agr×1.0 + wa×0.7 − ffs×0.3) / total` clamped to 0–1, or 0 when `total = 0`.
- Conclusions enter only the denominator. VDB results and meeting recency are outside the score.
- Readiness is Green at or above `CONVERGENCE_GREEN_MIN` (0.7), Yellow at or above `CONVERGENCE_YELLOW_MIN` (0.4), and Red below that.

### Merge positions and recompute confidence labels

Responses extracted from disk and VDB use the same generation path and keep the provided evidence TDoc IDs after deduplication. Entries with the same `(company, parameter, value, band, stance)` combine their evidence TDocs and quotations. `_normalize_band` standardizes band names.

Verification resets previous V/U markers and `matched_tdocs`, then records the TDocs containing the matching number and unit in `matched_tdocs`. `_recalculate_confidence()` assigns the labels below from those checks and the meeting mapping. The labels describe evidence checks and should be read separately from any probability of correctness.

- `high`: Verified number and unit in `matched_tdocs` linked to at least two distinct meetings.
- `medium`: Verified number and unit in a standard extraction, with fewer confirmed meetings than the high threshold.
- `low`: N/A, unverified number and unit, or extraction based only on TR evidence.

An automatic V/VERIFIED marker means the source contains the preferred number with the same unit. Verification separates entries by band before checking values, so every value gets its own result. Decimal values retain the number and unit. Review the cited source separately to see whether the company, band, stance, and quantity role support the position.

For the most-supported lock-in value by band, count distinct companies for each value and band across `propose`, `support`, and `prefer` positions. Count repeated proposals or support from the same company once and report all values tied at the top. Appendix A.1 applies the same rules to tracked companies in `ALL_TRACKED`. Appendix B lists individual positions and FFS, analysis, and agreement entries.

The §4 comparison table shows retrieved TS clauses alongside actual extracted candidates. Missing input values stay blank. Scenarios separate observed evidence from conditional interpretations. Check design deadlines, probabilities, and redesign costs against the linked sources or conditions provided by the user.

Company activity is the number of distinct 6G TDocs per company across the selected meetings. Aliases and duplicate rows collapse to one company–TDoc pair. A joint submission counts once for each submitting company. This measures submission activity, separately from support for a parameter.

### Attach meeting information

Look up the meeting for a TDoc number (`R1-XXXXXXX`) and show it in Appendix B as `R1-XXXXXXX (RAN1#XXXx)`.

---

## VDB search strategy

For each feature parameter such as BW and SCS, run separate query lists by collection.

**Configuration.** The `PARAMETERS` dictionary holds a nested query configuration for each parameter.

```python
PARAMETERS = {
    "channel_bandwidth": {
        "label": "Channel Bandwidth",           # Display name
        "search_queries": [                     # tdoc_chunks (Phase-6)
            "6G channel bandwidth options MHz",
            "carrier bandwidth 6G NR numerology",
        ],
        "tr_queries": [                         # tr_sections (Phase-9)
            "channel bandwidth 6G study",
        ],
        "cr_queries": [                         # cr_chunks (Phase-8)
            "bandwidth CR change request 6G",
        ],
        "value_patterns": [                     # Regexes for values in Agreement text
            r'(\d+)\s*MHz.*?(?:channel\s+)?bandwidth',
            r'bandwidth.*?(\d+)\s*MHz',
        ],
        "candidate_values": [                   # Allowed candidate options
            "100MHz", "200MHz", "400MHz", "800MHz"
        ],
    },
    "subcarrier_spacing": { ... },             # Same structure
}

BASELINE_QUERIES = {                           # ts_sections (Phase-7), keyed by parameter
    "channel_bandwidth": [
        "channel bandwidth definition NR operating band",
        "NR channel bandwidth SCS 5G",
    ],
    "subcarrier_spacing": [
        "subcarrier spacing supported values NR numerology",
        "subcarrier spacing 15 30 60 kHz",
    ],
}
```

**Search flow**

1. `PARAMETERS[param]["search_queries"]` searches `tdoc_chunks`.
2. `PARAMETERS[param]["tr_queries"]` searches `tr_sections`.
3. `PARAMETERS[param]["cr_queries"]` searches `cr_chunks`.
4. `BASELINE_QUERIES[param]` searches `ts_sections` for the 5G NR baseline.

> **`value_patterns`** contains regular expressions for extracting values from Agreements. Adapt the regexes to the numeric forms the new feature uses.
> **`candidate_values`** is the allowlist for values extracted by the Agreement regexes and is also the candidate list passed to the LLM. Check LLM-extracted positions by looking for the values in the sources and reviewing them independently.

Collections: `tdoc_chunks` (Phase 6), `ts_sections` (Phase 7), `cr_chunks` (Phase 8), `tr_sections` (Phase 9).

These are shorthand names. The current script uses collection names prefixed with `ran1_`. The TR search is restricted to `38.760-1`, as stated in the report.

---

## Adapt the report to another feature

The current generator is a BW/SCS implementation example. For another feature, update the following paths alongside the search settings and verify they work together on a small synthetic input.

1. **Search scope.** Set `WG`, actual collection names, `TDOC_PARSED_BASE`, filters for WorkItem, Agenda, and TR, and meeting discovery conditions.
2. **Search and extraction.** Align `PARAMETERS`, `BASELINE_QUERIES`, disk classifiers `_TITLE_KW_*` and `_BODY_KW_*`, and `PARAM_CLASSIFY_KEYWORDS`.
3. **Data contract and validation.** The current JSON contracts are `bw-scs-object` and `bw-scs-array`. Value checks use quantities in MHz, kHz, and GHz. For categorical features, implement the corresponding types, parsers, and validators.
4. **Aggregation and rendering.** Adapt the branches, tables, convergence scores, and prompts that use BW/SCS keys directly. Check that the report only displays dates and values present in the inputs.
5. **Small regression tests.** Test values with and without source evidence, multiple bands, conflicting positions, and empty search results. See `test_report_source_metadata.py` for existing checks.

`generate_modulation_decision_report.py` is an example of this adaptation.

---

## Related documents

- Report output appears in `logs/capability/answer/reports/`.
- Modulation adaptation example: `docs/capability/answer/reports/modulation_decision_guide.md`
- Report catalog: `docs/capability/answer/reports/report_catalog.md`
