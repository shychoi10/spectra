# Modem block technical report

**English** · [한국어](../../../../capability/answer/reports/block_report_guide.md)

This report analyzes standards work at a RAN1 meeting by modem block (RX-A through RX-F and TX-A through TX-C). It retrieves Agreements, Conclusions, Working Assumptions (WAs), Change Requests (CRs), and Technical Reports (TRs) from the knowledge graph (KG). It searches the vector database for related source text, then summarizes changes and implementation considerations for the selected block.

Adjust the keywords and search queries to match the block you own. Compare the approved agent's draft with the evidence IDs and source text. Review the validator output before using the report to prioritize work.

> **Prerequisites for every run.** Follow the [report catalog prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and the [session work package or optional CLI instructions](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If normal generation exits 4, complete the work package and resume through that workflow. The RAN1 examples below use the runtime code directory with the relevant meeting graph and document-type VDB collections, an absolute `$PY` path, and that directory's `.env`.

---

## Overview

| Item | Details |
|:-----|:-----|
| Generator | `scripts/capability/answer/reports/generate_block_report.py` |
| Validator | `scripts/capability/answer/reports/validate_block_report.py` |
| Configuration | `ontology/config/block_keyword_mapping.json` |
| Output | `logs/capability/answer/reports/block/{meeting}_{block}_{short_name}.md` (the filename omits `#` and replaces the block ID's `-` with `_`) |
| Data | Neo4j KG (Phases 1–5) and four Qdrant collections (Phases 6–9). The header distinguishes collections actually used, searches that returned zero, and skipped searches |
| Writing mode | Active conversation by default (`session`), optional CLI delegation, or `--no-llm` for an unfinished data-only draft |
| Completion | Confirm source excerpts and IDs within the selected DB scope, results of applicable checks, independent review, and the final file |
| Runtime | Measure retrieval, draft generation, and agent writing separately on the target network |
| Validation | Four layers. Check the number of applicable checks and the PASS, WARN, and FAIL results for the run |

---

## Run the report

```bash
# Generate one block
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --block "RX-D" --meeting "RAN1#122b"

# Generate all configured blocks (nine by default)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#122b"

# Generate only the RX chain (RX-A through RX-F)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --chain RX --meeting "RAN1#122b"

# Generate only the TX chain (TX-A through TX-C)
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --chain TX --meeting "RAN1#122b"

# Generate for another meeting
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#123"

# Collect data only
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#122b" --no-llm

# Use the KG only
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#122b" --no-vectordb

# Validate the report
"$PY" -B scripts/capability/answer/reports/validate_block_report.py --meeting "RAN1#122b"
```

### CLI options

| Option | Default | Description |
|:--------|:------|:-----|
| `--block BLOCK` | — | Block ID, such as `RX-D` or `TX-A` |
| `--meeting MEETING` | Required | Meeting ID, such as `RAN1#122b` |
| `--all` | — | Generate all configured blocks, nine by default |
| `--chain {RX,TX}` | — | Generate the selected chain |
| `--no-llm` | — | Produce a data-only draft without agent synthesis |
| `--no-vectordb` | — | Query only the KG |
| `--output-dir PATH` | `logs/capability/answer/reports/block/` | Output directory, created on demand |

Choose exactly one of `--block`, `--all`, or `--chain`. Selecting a chain with no configured blocks returns exit code 1.

A normal run fails the affected block if its KG or vector DB connection, local embedding, or retrieval fails. Use `--no-vectordb` for a KG-only run. The generator atomically replaces a finished output. A write failure or interruption preserves the earlier file and the ability to retry.

If you used `--output-dir` to generate the report elsewhere, set `REPORT_DIR` to the same path for validation.

```bash
"$PY" -B scripts/capability/answer/reports/validate_block_report.py \
  --meeting "RAN1#122b" --block RX-D --report-dir "$REPORT_DIR" \
  --output "$REPORT_DIR/validation.json"
```

The validator selects files by meeting and block. If two or more reports exist for the same block, separate the runs into different directories before checking them again.

---

## Report structure

```
§0 Block summary
   - Up to five key decisions with supporting evidence
   - Overall effect on the block
   - Main contributing companies
   Data: KG Agreements, Conclusions/WAs, and TDoc counts by company

§1 Standards decisions
   - Confirmed and for-further-study (FFS) items from Agreements
   - Conclusions and Working Assumptions
   Data: KG Agreements, Conclusions, and WAs

§2 Technical details
   - Current TS requirements and key clauses
   - Proposals and discussions in meeting TDocs
   - Implementation considerations
   Data: synthesis from VDB ts_sections and tdoc_chunks

§3 CR impact
   - CRs by release and Work Item, with a timeline of changes
   - Implementation impact
   Data: synthesis from KG CRs and VDB cr_chunks

§4 TR study implications
   - Findings by TR
   - Implementation implications
   Data: synthesis from KG TRs and VDB tr_sections

§5 Implementation recommendations
   - Implementation items by priority
   - Risks and mitigations
   Data: synthesis from KG Agreements and unresolved Conclusions

Appendix A: All Agreements (ID, meeting, FFS, and 200 characters of body text)
Appendix B: All Conclusions and Working Assumptions
Appendix C: Top source excerpts from each of the four VDB collections
```

### Data used by section

| Section | KG | VDB tdoc | VDB ts | VDB cr | VDB tr | LLM |
|------|:--:|:--------:|:------:|:------:|:------:|:---:|
| §0 Block summary | ● | | | | | ● |
| §1 Decisions | ● | | | | | ● |
| §2 Technical details | | ● | ● | | | ● |
| §3 CR impact | ● | | | ● | | ● |
| §4 TR implications | ● | | | | ● | ● |
| §5 Recommendations | ● | | | | | ● |
| Appendices A and B | ● | | | | | |
| Appendix C | | ● | ● | ● | ● | |

Each section reflects the evidence available to it. Zero decisions are shown in decisions and recommendations. If both TS and TDoc return no body text, §2 reports that input state. If only TR metadata is available, §4 reports the numbers and titles with the body-text status. These sections skip agent synthesis in those cases.

---

## Configured blocks (nine)

| ID | Name | Chain | Domain keys | Example TS search prefixes |
|:---|:-----|:----:|:---------|:--------|
| RX-A | Rx Front-End & AGC | RX | timing, PDSCH, PUSCH | 38.211-4, 38.213-4 |
| RX-B | Cell Search & Sync | RX | beam, timing, PDCCH | 38.211-7.4.2, 38.213-4 |
| RX-C | FFT & Resource Demapping | RX | PDSCH, PDCCH, timing, MIMO | 38.211-4.4, 38.211-7.3.1 |
| RX-D | Channel Estimation & Interference | RX | MIMO, CSI, beam, AI_ML | 38.211-7.4.1, 38.214-5.2.1 |
| RX-E | Detection & CSI/Mobility Measurement | RX | CSI, MIMO, beam, PDSCH, AI_ML | 38.214-5.2.2, 38.215-5.1 |
| RX-F | Channel Decoder & HARQ | RX | HARQ, PDSCH, PDCCH | 38.212-7.2, 38.212-7.3 |
| TX-A | Tx Channel & RS Generation | TX | PUSCH, PUCCH, HARQ, CSI, beam | 38.211-6.3, 38.211-6.4 |
| TX-B | DFT & IFFT Waveform | TX | PUSCH, timing, MIMO | 38.211-5.3, 38.211-6.3.1 |
| TX-C | Tx Front-End & Power Control | TX | power_control, PUSCH, PUCCH | 38.213-7, 38.213-7.1 |

---

## Data pipeline

```
1. Load the block configuration
   block_keyword_mapping.json supplies primary_keywords, neo4j_regex, noise_regex, and vdb_queries.

2. Retrieve domain terminology
   Read TS terms from RAN1 domain_synonyms.json for domain_keys. Log the count and some entries.
   Search regexes, VDB queries, and prompts use their own settings.

3. Query the Neo4j KG in five ways
   ① Agreements: match the regex, exclude noise_regex, then filter by meeting.
   ② Conclusions/WAs: use the same pattern.
   ③ CRs: match reasonForChange and summaryOfChange.
   ④ TDoc counts: calculate contributions by company.
   ⑤ TRs: match trTitle and scope.

4. Search four VDB collections
   Search Qdrant with vdb_queries and KG-guided expansion.
   Collections: tdoc_chunks, ts_sections, cr_chunks, tr_sections.
   Filter against the KG allowlist and retain only relevant TR results.
   When meeting-filtered TDoc or CR searches return zero, search historical material without that filter.

5. Synthesize §§0–5
   Use KG records and VDB context in the active conversation or optional delegated CLI.
   Apply existing validation and rendering, then obtain an independent review.
   Use section-specific prompts and cite tags such as [VDB-TS:*] and [VDB-TDoc:*].

6. Post-process
   Compare VDB tags with actual retrieval, normalize math markup, and assemble the report.
```

Math post-processing normalizes dollar delimiters and simple character formatting. Commands whose arguments carry meaning, such as fractions, overlines, and strikeouts, remain intact. If L3 flags remaining LaTeX commands, compare the rendering with the source.

Check the meeting when citing historical TDocs or CRs. When result metadata includes the meeting, the prompt and appendix show `meeting=...` beside the citation. TS and TR searches do not use a meeting filter. Generation stops the affected block before saving if a VDB source tag disagrees with the retrieval results. Compare the cited source with the input evidence and rerun.

---

## Configuration: block_keyword_mapping.json

Location: `ontology/config/block_keyword_mapping.json`

### Structure

The abbreviated example shows how the fields fit together. Replace the lists and strings marked with `...` using the relevant configuration values.

```text
{
  "metadata": {
    "version": "1.0",
    "description": "Keyword mappings by modem block"
  },
  "blocks": {
    "RX-A": {
      "name": "Rx front-end + TD-AGC",
      "short_name": "Rx Front-End & AGC",
      "chain": "RX",
      "domain_keys": ["timing", "PDSCH", "PUSCH"],
      "primary_keywords": ["AGC", "gain control", "front-end", ...],
      "neo4j_regex": "(?si).*(AGC|gain control|front.end|...)...",
      "noise_regex": "(?si).*(sidelink|NTN|...)...",
      "vdb_queries": {
        "tdoc_chunks": ["query 1", "query 2", "query 3"],
        "ts_sections": ["query 1", "query 2"],
        "cr_chunks": ["query 1"],
        "tr_sections": ["query 1"]
      },
      "ts_sections_override": ["38.211-4", "38.211-4.1", ...],
      "block_glossary": {"AGC": "Automatic Gain Control", ...}
    }
  }
}
```

### Fields

| Field | Purpose |
|:-----|:-----|
| `name` | Canonical block name used internally |
| `short_name` | Name shown in the report header |
| `chain` | `RX` or `TX` for chain selection |
| `domain_keys` | Keys used to look up TS terminology in the RAN1 vocabulary for the execution log |
| `primary_keywords` | Additional case-insensitive text filter after the KG regex query for Agreements and Conclusions/WAs. Keep entries containing at least one keyword |
| `neo4j_regex` | Regular expression for KG matching, including Agreements and CRs |
| `noise_regex` | Exclusion pattern, for example to remove another block's topics |
| `vdb_queries` | Nonempty query strings grouped by the four VDB collections |
| `ts_sections_override` | TS section prefixes for semantic queries of the form `TS {접두} section specification` (three hits per prefix). They do not filter result IDs |
| `block_glossary` | Block-specific acronym definitions |

---

## Validation

Use `scripts/capability/answer/reports/validate_block_report.py`.

### Four layers

| Layer | Number of checks | Checks |
|:-----|:------|:-----|
| **L1** Data consistency | Depends on input and mode | Required headers, KG comparison for Agreement, FFS, Conclusion/WA, and CR counts, appendix A/B row counts, valid IDs, and matching meeting |
| **L2** Cross-block comparison | Up to four | Maximum overlap <30%, average adjacent overlap <25%, union coverage >40%, and assignment and overlap statistics |
| **L3** Report checks | Depends on input | Valid Agreement IDs, numbers in §0, remaining LaTeX, section completeness, and unrelated block names |
| **L4** Evidence use and VDB citations | Depends on input | FFS mentions in §§1 and 5, matching VDB tags in the body and appendix, coverage of CRs and TRs in prose, and required counts and collection-specific appendices |

The meeting and block in the report header must match the request. The validator requires header counts for Agreements, FFS, Conclusions/WAs, CR totals and all three periods, TRs, all TDocs, and the four VDB collections. A missing count is FAIL, and remaining checks still run. A vector search counts as zero only when all four values are explicitly present.

Header parsing ends at the first divider or body heading. Code-block examples are ignored. A repeated required count, meeting, or block header is a parse FAIL. Keep one header value for each field.

Compare the CR period sum with the total and the FFS count with total Agreements. Count a CR once for each distinct pair of CR document number and canonical meeting ID, even when it affects multiple specs. Preserve spec impact relationships and sections, plus CR Pack and Work Item links. Current-meeting CRs use the requested meeting's canonical ID. The recent window is the five preceding meetings in the local Meeting list, including meetings with no CRs. Sort by meeting number and canonical ID suffix. Earlier CRs are historical, and later CRs are outside the analysis. Compare period counts against sets of identifiers returned by the KG. L4 FFS mention counts are an aid. Confirm the actual treatment of each FFS item against its evidence ID and source text.

Normal validation checks Neo4j connection and queries as well as the block configuration. Errors there become FAIL and return 1. Use `--skip-neo4j` to check only file structure, report prose, and appendices. This records the omitted KG comparison as WARN and avoids using database credentials.

Exit 0 means no FAIL among the checks performed. Read the result JSON for WARNs, including IDs and VDB tags that need source comparison. Check the meaning of claims and implementation recommendations against the sources and through independent review. With multiple reports, `blocks` includes a `CROSS-BLOCK` result and `summary.total_blocks` counts actual reports.

**Completion.** Run the validator against the selected blocks and data scope. Preserve the actual check counts and PASS, WARN, and FAIL results. Review incomplete labels and citations. Keep the active session's work package or optional CLI call evidence, and the independent review result.

---

## Report on another meeting

Load the target meeting and change `--meeting` to reuse the same pipeline.

```bash
# Generate reports for RAN1#123
"$PY" -B scripts/capability/answer/reports/generate_block_report.py --all --meeting "RAN1#123"

# Validate
"$PY" -B scripts/capability/answer/reports/validate_block_report.py --meeting "RAN1#123"
```

### Prerequisites

1. **Load the meeting into the KG.** Use Phases 1–5 to load the meeting and the TDocs, decisions, CRs, and TRs you want to analyze into Neo4j.
2. **Load relevant source text into the VDB.** Use Phases 6–9 to build the Qdrant collections you need, or select KG-only mode with `--no-vectordb`.
3. **Check the block configuration.** Reuse the block definitions across meetings and update search keywords when the terminology changes.

### Reuse the configuration across meetings

The configuration file (`block_keyword_mapping.json`) groups blocks by modem hardware architecture. Using the same grouping across meetings makes it easier to compare what was found for each block.

---

## Expand to another domain or keyword set

Update block definitions and search criteria in `block_keyword_mapping.json`.

### Add a block

Add a new entry under `blocks`.

```text
"RX-G": {
  "name": "New block name",
  "short_name": "New Block",
  "chain": "RX",
  "domain_keys": ["related_domain_key"],
  "primary_keywords": ["keyword1", "keyword2"],
  "neo4j_regex": "(?si).*(keyword1|keyword2).*",
  "noise_regex": "",
  "vdb_queries": {
    "tdoc_chunks": ["semantic search query"],
    "ts_sections": ["TS search query"],
    "cr_chunks": ["CR search query"],
    "tr_sections": ["TR search query"]
  },
  "ts_sections_override": ["38.XXX-N.N"],
  "block_glossary": {"acronym": "definition"}
}
```

The generator can select a newly configured block with `--block`, `--chain`, or `--all`. To expand validation too, add its ID to `BLOCK_IDS` in `validate_block_report.py` and review `chain_pairs` in `layer2_cross_block()` against the block's actual neighbors. Generate and validate a small report before expanding the scope.

### Tune keywords

Adjust the query scope for an existing block in these fields.

1. `primary_keywords`: secondary terms for selecting Agreements and Conclusions/WAs.
2. `neo4j_regex`: topics to query in the KG.
3. `noise_regex`: topics to exclude.
4. `vdb_queries`: semantic queries for the angle you want the source text to cover.

Start with one meeting. Compare result counts and actual relevant documents before broadening the scope.

### Expand domain terminology

`domain_keys` looks up TS terms in `ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json` for the run log. Supply search terms directly in `neo4j_regex` and `vdb_queries`. Inspect real results when adding cross-block terms such as slot or symbol so scope remains useful.

---

## Related documentation

- Report catalog: `docs/capability/answer/reports/report_catalog.md`
- [Generate and validate the domain vocabulary](../../../reference/scripts/tsg/RAN/domain-vocab/README.md)
- Cypher query conventions: `docs/capability/answer/standards/query_standards.md`
- Domain synonyms: `ontology/config/tsg/RAN/formal/RAN1/domain_synonyms.json`
