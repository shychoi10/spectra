# Technology lock-in recommendation report — 6G modulation

**English** · [한국어](../../../../capability/answer/reports/modulation_decision_guide.md)

Prepare the data and draft for a report about how consensus is converging on 6G modulation techniques and when to lock in an early design. This example uses the 3GPP RAN1 knowledge graph and vector database.

It follows the same analytical steps as the bandwidth and subcarrier spacing (BW/SCS) report. A separate generator classifies modulation families and extracts performance claims.

> **Shared setup**: Follow the [catalog prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and the [current-session task pack and optional CLI modes](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If normal generation exits with code 4, write and resume via the associated task pack. Run the RAN1 examples below from the working source directory that has the chosen meeting graph and vector collections. Use its `.env` and the absolute interpreter path in `$PY`.

> **Check extracted positions**: After parsing the position JSON written by the current session or returned by the selected CLI, validate the evidence and calculate convergence. Invalid JSON or required fields that are missing count as failure. The per-company extraction retries once. A valid empty array is preserved. Check the original document and obtain independent review before interpreting it as the company having no position. With `--no-llm`, read the convergence and lock-in fields as a data draft with judgement inputs still pending.

---

## At a glance

| Item | Details |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_modulation_decision_report.py` |
| Output | `logs/capability/answer/reports/modulation_decision_6g_v{N}_{timestamp}.md` |
| Data | RAN1 Neo4j graph, local TDoc chunks, and Qdrant collections `ran1_tdoc_chunks`, `ran1_ts_sections`, `ran1_cr_chunks`, and `ran1_tr_sections` |
| Authoring modes | Default: current session (`session`). Optional: delegate to the CLI. `--no-llm` yields a draft with data only |
| Completion checks | Confirm source text and evidence IDs in the databases used, report-specific checks, independent review, and the final file |

---

## Run the report

```bash
# Normal generation. Author and resume through the current-session task pack.
"$PY" -B scripts/capability/answer/reports/generate_modulation_decision_report.py

# Data tables and appendices only, without an LLM.
"$PY" -B scripts/capability/answer/reports/generate_modulation_decision_report.py --no-llm

# Limit the scope to the most recent N meetings.
"$PY" -B scripts/capability/answer/reports/generate_modulation_decision_report.py --meetings 15
```

The prerequisites match the BW/SCS report (`feature_decision_guide.md`).

- Run Neo4j and Qdrant.
- Use an approved agent to review evidence before writing the prose. Prepare the local embedding model for vector retrieval.
- Prepare the KG for the selected meetings, local chunks at `vectordb/parsed/tdocs/RAN1/<회의>/<TDoc>/chunks.json`, and the collections for the document types you will use. The generator discovers the most recent N meetings from local files and selects those with documents under agendas beginning with `11.4`.

The cover and related appendices show retrieval status for each collection. A valid empty response is Success (`성공`). Mixed successes and failures are Partial failure (`부분 실패`). An attempted request with no valid response is Failure (`실패`). A collection that could not be queried is Not run (`미실행`). Check the attempt count, completion count, and error category. Failure and Not run do not establish that evidence is missing. If vector retrieval stops unexpectedly, the modulation report retains vector evidence already retrieved and continues with Neo4j and local TDocs. The BW/SCS report clears its vector inputs in that case and uses Neo4j and local TDocs. Each cover lists only the collections that actually supplied inputs to that report. It leaves out raw exception messages and connection credentials.

---

## Modulation taxonomy

The report uses these families.

| Family | Technique | Description |
|:-----|:-----|:-----|
| **GS (Geometric Shaping)** | 1D-NUC | One-dimensional non-uniform constellation |
| | 2D-NUC | Two-dimensional non-uniform constellation |
| | AI-ML NUC | AI/ML-based constellation optimization |
| | NP-NUC | Non-parametric constellation |
| **PS (Probabilistic Shaping)** | PAS+CCDM | Probabilistic amplitude shaping with CCDM |
| | ESS | Enumerative sphere shaping |
| | AC | Based on arithmetic coding |
| **Hybrid** | GS+PS | Combines both families |
| **Higher-QAM** | 4096-QAM and higher | Higher-order QAM alone |
| **NR baseline** | Modulation definitions in retrieved TS documents | Compare by applicable release, band, and channel conditions |
| **Enhanced-MCS** | MCS table extension | New modulation and coding combinations |

---

## Report structure

```
§0 Background
   - Scenarios (GS vs. PS vs. Hybrid vs. NR baseline)
   - Terms and techniques by family
   - Meeting coverage table
§1 Lock-in recommendation (LLM synthesis)
   - Design recommendation and conditions for reconsidering it
   - Three confidence levels
§2 Analysis of key companies (LLM synthesis)
   - Positions of the five main companies
   - Distribution of support by technique family
§3 Risks and timeline (LLM synthesis)
   - Complexity and performance risks
   - Implementation impact while GS vs. PS is unresolved
§4 5G NR modulation baseline (reference)
   - Compare the techniques with the TS documents actually retrieved
§5 Consensus summary
Appendix A: Decision matrix (technique support, performance claims, and overall convergence)
Appendix B: Positions (time weighting and GS/PS stance by company)
Appendix C: Performance claim summary (figures extracted from TDocs)
Appendix D: Evidence chain
Appendix E: TDoc excerpts (VDB: tdoc_chunks)
Appendix F: Agreement and Conclusion text (directly from the KG)
Appendix G: TR search results (VDB: tr_sections)
Appendix H: 5G NR specification excerpts (VDB: ts_sections)
```

---

## How this differs from the BW/SCS guide

| Item | feature_decision | modulation_decision |
|:-----|:----------------|:-------------------|
| Technology categories | Flat list of options | Tree of GS, PS, and hybrid families |
| Appendices | A through H | Adds Appendix C for performance claims and orders D through H differently |
| Vector inputs | TDoc, **CR**, TS, and TR | TDoc, **CR**, TS, and TR |
| Complexity | Medium | High, because one company can have positions that span families |

### Extract and review performance claims

An approved agent extracts `technique_stances[].performance_claims` and `evidence_quote` as JSON from TDoc and TR excerpts and Agreement text. Appendix C presents those fields in a table. Check the meaning of each figure, measurement conditions, and company attribution against the cited source text.

`[UNQUOTED]` marks a claim without a quotation. Automatic V/U indicates whether the primary technique name appears in the source. That differs from verifying a performance figure or a company's stance.

When a company's primary positions conflict, the summary is `neutral` and the report preserves stances, citations, and performance claims per technique. Appendix B identifies the company and represents both support and opposition when they appear for the same technique.

---

## Vector retrieval strategy

Query lists are `MODULATION_SEARCH_QUERIES`, `MODULATION_TR_QUERIES`, `MODULATION_CR_QUERIES`, and `MODULATION_BASELINE_QUERIES`. Local chunks are selected by title or body keywords and grouped by company for extraction.

**Examples of the body filter (`_BODY_KW_MOD`)**: `modulation`, `constellation`, `shaping`, `NUC`, `non-uniform`, `probabilistic`, `geometric`, `QAM`, `CCDM`, `PAS`, `PAPR`, `MCS table`, and `spectral efficiency`. Use the script constant for the exact list.

**Graph filter (`MODULATION_KG_KEYWORDS`)**

- The initial Neo4j lookup collects related source material broadly. The convergence calculation and appendices narrow it with `MODULATION_STRICT_KEYWORDS` and agenda conditions.

Search results from local chunks, vector chunks, and TRs go into the position extractor as parameters. There is no single `VDB_QUERIES` dictionary.

**Collections searched**: `tdoc_chunks` (Phase 6), `ts_sections` (Phase 7), `cr_chunks` (Phase 8), and `tr_sections` (Phase 9).

The actual collection names use the `ran1_` prefix. TR text is limited to `38.760-1`, which the report cites. Convergence is a rule-based indicator from Agreement and FFS counts, not a probability. Interpret dates, costs, and performance using the source and the user's constraints.

To extend this report to another feature, follow the [extension steps in the BW/SCS guide](feature_decision_guide.md#adapt-the-report-to-another-feature). Align the search scope, JSON contract, verification, aggregation, and report output. Use a small synthetic input to check multiple techniques, conflicting positions, and retention of valid empty results.

---

## Related documents

- Find generated reports under `logs/capability/answer/reports/`.
- BW/SCS lock-in example: `docs/capability/answer/reports/feature_decision_guide.md`.
- Report catalog: `docs/capability/answer/reports/report_catalog.md`.
