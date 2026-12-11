# CSI port implementation analysis report

**English** · [한국어](../../../../capability/answer/reports/csi_port_guide.md)

Follow CSI port decisions across dozens of 3GPP RAN1 meetings. This report prepares the data and draft analysis needed to decide when modem implementation can start and which direction to take.

> **Shared setup.** Follow the [report prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and [current conversation or optional CLI workflow](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If a standard run exits with code 4, use the linked task package procedure to write the report and resume. The RAN1 examples below use an absolute `$PY` path and the work source directory's `.env`. That directory needs access to the meeting KG and the VDB collections for the requested source types.

---

## Overview

| Item | Details |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_csi_port_report.py` |
| Output | `logs/capability/answer/reports/csi_port_implementation_{timestamp}.md` |
| Data sources | Neo4j KG (Phases 1–4) and Qdrant VDB (all four collections) |
| Writing mode | Current conversation by default (`session`), optional CLI delegation, or `--no-llm` for an incomplete data draft |
| Completion checks | Inspect the source text and evidence IDs from the queried DB scope, checks by type, independent review, and final file |

---

## Run the report

```bash
# Standard report (write in the current conversation and resume using the task package)
"$PY" -B scripts/capability/answer/reports/generate_csi_port_report.py

# Data counts and appendices only (§0–§6 contain placeholders)
"$PY" -B scripts/capability/answer/reports/generate_csi_port_report.py --no-llm

# Skip VDB search
"$PY" -B scripts/capability/answer/reports/generate_csi_port_report.py --no-vectordb
```

`--no-llm` writes `(--no-llm 모드)` in §0–§6 and generates data counts and appendices. A standard run generates the decision status matrix during §0 synthesis.

A standard run reports VDB connection, local embedding, or query failures and stops before saving the report. The header shows `VectorDB 검색 결과 0건` only after a successful search returns no results. Use `--no-vectordb` to use the KG alone. The header then indicates that the VDB search was skipped.

**Prerequisites**

- Run Neo4j and load Phases 1–4.
- For VDB search, start Qdrant and prepare the Phase 6–9 data and local embedding model. `--no-vectordb` skips VDB search.
- Have the approved agent review the evidence before writing the narrative.

---

## Report structure

```
[Header]
   - Metadata: generation date, analysis scope, and data sources
   - Search ordering and labels for each evidence type
   - Data counts
Glossary
   - Definitions of 18 key abbreviations, including CSI, CRI, O_CPU, CMR/IMR, FD/SD, and mTRP/CJT
   - Notes on easy-to-confuse terms (for example, O_CPU ≠ Overlapping)
§0 Executive summary (one page)
   - Five highest-priority implementation recommendations
   - Decision status matrix
§1 Implementation implications and recommendations (LLM synthesis)
   - For each feature: ready to implement, wait, or defer
   - Review recent meeting records first and check the scope and rationale of changes to the same item
§2 Standardization decisions
   - Timeline of key Agreements by meeting
   - Classification by decision status
§3 Technical details: codebooks and reporting
   - Type-I and Type-II codebook status
   - CRI (CSI-RS Resource Indicator) reporting
§4 Specification change history (from CRs)
   - Relevant CRs for TS 38.211/212/213/214
   - Changes by clause
§5 Implementation implications of TR studies
   - CSI port findings from the TR 38.843 AI/ML study
§6 Implementation roadmap (WBS and gates, LLM synthesis)
   - Proposed implementation milestones by phase
   - Dependencies for items awaiting a final decision
Appendix A: All Agreements (direct KG query)
Appendix B: CR change details (direct KG query)
Appendix C: Original TS clause text (VDB: ts_sections)
Appendix D: CR change text (VDB: cr_chunks)
Appendix E: TR excerpts (VDB: tr_sections)
Appendix F: TDoc excerpts (VDB: tdoc_chunks)
Appendix G: All Conclusions and WAs (direct KG query)
```

---

## Decision status labels

The report classifies each CSI port feature into one of five levels.

| Label | Meaning | Implementation decision |
|:-----|:-----|:---------|
| **Confirmed** (`확정`) | Agreement with no `hasFFS` flag | Check the applicable version, feature scope, and approval evidence before deciding to start |
| **Partially confirmed** (`부분확정`) | Core decision made, detailed parameters FFS | Start the basic structure and wait for parameters |
| **Direction agreed** (`방향확정`) | General agreement, details open | Start architecture design and wait to implement |
| **Under discussion** (`논의중`) | Active discussion, agreement pending | Monitor and defer implementation |
| **Working assumption** (`잠정가정`) | Recorded as a Working Assumption | Start if the team accepts the risk |

`compute_confidence_level()` assigns these labels from the record type, `hasFFS`, and `hasConsensus`. Start with recent meeting records. When the decision changes, check the applicable release, version, feature scope, and evidence for subsequent approval. Record the change history and evidence in §2.

---

## CSI port filtering for Agreements

This regular expression selects CSI port Agreements from Neo4j.

```python
CSI_PORT_REGEX = (
    r'(?i).*(128|64|48)[-\s]*(CSI[-\s]?RS)?\s*port.*'   # Port count and CSI-RS
    r'|.*port.*(128|64|48).*'                             # Port count in reverse order
    r'|.*CSI[-\s]?RS.*port.*'                             # Direct CSI-RS port mention
    r'|.*Type[-\s]?(I|II).*codebook.*'                    # Type-I/II codebook
    r'|.*CRI[-\s]based.*CSI.*'                            # CRI-based CSI
    r'|.*codebook.*refin.*'                               # Codebook refinement
    r'|.*CSI.*overhead.*'                                 # CSI overhead
)
```

---

## VDB search queries

Run a query set tailored to each collection, for **12 VDB queries** in total.

```python
# TDoc text (tdoc_chunks): 5 queries
VDB_QUERIES = {
    "codebook_type1":  "CSI-RS port Type-I codebook SP MP 128-port 64-port precoding refinement",
    "codebook_type2":  "Type-II codebook Doppler CSI feedback overhead CRI reporting 128 port",
    "cri_reporting":   "CRI based CSI reporting PUCCH multiplexing resource indicator overhead",
    "port_config":     "CSI-RS port configuration 48 64 128 antenna port mapping resource",
    "implementation":  "CSI port implementation complexity modem codebook UE capability",
}

# TS clauses (ts_sections): 3 queries
TS_CSI_QUERIES = [
    "CSI reporting codebook Type-I Type-II configuration",
    "CSI-RS resource configuration port mapping antenna",
    "PMI codebook selection CRI CSI-RS 128 port",
]

# CR change text (cr_chunks): 2 queries
CR_QUERIES = [
    "CSI port codebook Type-I Type-II refinement change",
    "CRI based CSI reporting overhead port extension",
]

# TR studies (tr_sections): 2 queries
TR_QUERIES = [
    "CSI codebook MIMO evaluation port extension performance",
    "MIMO enhancement CSI feedback overhead codebook comparison",
]
```

---

## Technical context used during development

These points served as references when designing the report. For a new report, check what applies using the clauses of the target release and version together with the subsequent meeting evidence for each item.

### Type-I codebook
- Supports single and multiple panels.
- Supports up to 32 CSI-RS ports.
- Relatively stable, based on Rel-15/16.

### Type-II codebook
- High-precision beamforming (FD-MIMO).
- `typeII-FePortSelection-r19` is the 48/64-port codebook in TS 38.214 V19.3.0 §5.2.2.2.9a.
- Related to AI/ML-based CSI compression research in TR 38.843.

### Implementation considerations
- For `typeII-FePortSelection-r19` parameters (`paramCombination-r19`), check recorded FFS items and subsequent Agreements. Base the decision to start implementation on the status in the target version.
- CSI-RS resource mapping for 48/64-port sets changed in Rel-19 (TS 38.214 §5.2.2.2.9a).

---

## Adapt the report to another feature

For a report on another Rel-19/20 feature such as HARQ extensions, NTN PRACH, or AI/ML beam management:

1. Replace `CSI_PORT_REGEX` with an Agreement filter for the feature.
2. Replace the five entries in `VDB_QUERIES` (dict) with general feature queries for `tdoc_chunks`.
3. Replace the three entries in `TS_CSI_QUERIES` (list) with queries for `ts_sections`.
4. Replace the two entries in `CR_QUERIES` (list) with queries for `cr_chunks`.
5. Replace the two entries in `TR_QUERIES` (list) with queries for `tr_sections`.
6. Update the title of the technical details section in §3.
7. Reuse the appendix structure.

---

## Related documents

- Lock-in recommendation example: `docs/capability/answer/reports/feature_decision_guide.md`
- Report catalog: `docs/capability/answer/reports/report_catalog.md`
