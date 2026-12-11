# Specification change impact report

**English** · [한국어](../../../../capability/answer/reports/spec_impact_guide.md)

This report aggregates Technical Specification (TS) changes from Change Requests (CRs) across multiple meetings and assesses their implementation impact. It helps PHY implementers see which specifications and clauses changed and what they may need to update.

> **Shared setup**: Follow the [catalog prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and [current-session task pack and optional CLI modes](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If normal generation exits with code 4, write and resume from the associated task pack. Run these RAN1 examples from the working source directory with the corresponding meeting graph and vector collections. Use its `.env` and the absolute interpreter path in `$PY`.

---

## At a glance

| Item | Details |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_trend_report.py --persona engineer` |
| Output | `logs/capability/answer/reports/spec_impact_{과거미팅}_{최신미팅}.md` (oldest and newest meetings in scope) |
| Data | Neo4j graph (Phases 1–5) and Qdrant collections (`ts_sections`, `cr_chunks`, `tr_sections`) |
| Authoring modes | Default: current session (`session`). Optional: delegate to the CLI. `--no-llm` yields a draft with data only |
| Completion checks | Confirm source text and evidence IDs in the databases used, report-specific checks, independent review, and the final file |

---

## Generate a report

Run `generate_trend_report.py --persona engineer` to prepare the draft.

```bash
# Generate the specification impact report.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer

# Data tables only, without an LLM.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer --no-llm

# Use only the knowledge graph, without the vector database.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer --no-vectordb

# Limit the scope to the N most recent meetings.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona engineer --count 10
```

The output is `logs/capability/answer/reports/spec_impact_{과거미팅}_{최신미팅}.md`.

> `--persona all` produces the strategy, manager, and engineer reports in one run.

---

## Report structure

```
§1 Change summary (LLM synthesis)
   - Changed areas, CR counts, and impact by specification
   - One-line overview of key changes by technical domain
§2 Changes by specification
   [38.201] Physical layer general description
   [38.202] Services provided by the physical layer
   [38.211] Physical channels and modulation
   [38.212] Channel coding
   [38.213] Physical layer procedures (uplink control)
   [38.214] Physical layer procedures (data)
   [38.215] Measurement procedures
   - For each spec: relevant CR ID, changed clause, explanation, and implementation action
   - Vector evidence tags: [VDB-TS:38.XXX-N.N.N], [VDB-CR:38.XXX]
§3 Implementation impact checklist
   - Evidence for the change, applicable release, and feature scope
   - Expected impact and points for the owner to review
   - Suggested actions and priorities for the user's product
§4 FFS items to watch
   - Count and details of FFS items that directly affect implementation
   - Per domain: FFS ID, one-line summary, and expected impact
Appendix A: CR summary and details by specification
   - Clause, CR number, meeting, and title for the first 15 entries, with a count of the rest
Appendix B: Retrieved TR-to-specification impact relationships, statuses, and descriptions
Appendix C: Abbreviations
```

---

## Core Neo4j query patterns

Use the same clause-change and decision paths as `generate_trend_report.py`.

### Connect CRs to TS clauses

```cypher
MATCH (cr:Tdoc)-[:MODIFIES_SECTION]->(sec:Section),
      (cr)-[:PRESENTED_AT]->(m:Meeting)
WHERE m.meetingNumber IN $meetings
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       cr.tdocNumber AS crNumber,
       cr.title AS crTitle,
       sec.sectionId AS sectionId,
       sec.sectionTitle AS sectionTitle
ORDER BY sec.sectionId, m.meetingNumberInt DESC
```

### Connect Agreements to TS clauses

```cypher
MATCH (a:Agreement)-[:HAS_DISPOSITION]->
      (:DecisionDisposition {dispositionCode: 'agreed', evidenceStatus: 'source_verified'})
      -[:DISPOSITION_TARGET]->(cr:Tdoc)-[:MODIFIES_SECTION]->(sec:Section),
      (a)-[:MADE_AT]->(m:Meeting)
WHERE m.meetingNumber IN $meetings
OPTIONAL MATCH (a)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       a.resolutionId AS resolutionId,
       a.content AS content,
       a.hasFFS AS hasFFS,
       coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
       cr.tdocNumber AS crNumber,
       sec.sectionId AS sectionId,
       sec.sectionTitle AS sectionTitle
ORDER BY sec.sectionId, m.meetingNumberInt DESC
```

## Implementation impact categories

| Impact | Color | Criteria |
|:-------|:-----|:-----|
| Very high | 🔴 | A new codebook structure or a change to bits in the DCI format |
| High | 🟠 | A change to existing procedure logic or a new physical channel |
| Medium | 🟡 | A changed parameter range or an additional measurement |
| Low | 🟢 | Editorial correction, clarification, or optional feature |

Use the actual change and product conditions to apply these examples. Check the release, feature, and approved CR before deciding whether an implementation change is required.

- A new codebook type may require a hardware change (🔴).
- A change to DCI bits may require a DCI decoder update (🔴).
- A new physical channel signal adds signal-processing logic (🟠).
- A changed parameter range may expand configuration values (🟡).
- For editorial and error corrections, compare the old and new conditions, figures, and procedures before assessing impact.

---

## Use vector evidence

Retrieve related TS clause text, CR contents, and TR findings from Qdrant and include them as evidence.

| Collection | Example search intent |
|---|---|
| `ran1_ts_sections` | MIMO Phase 5 CSI-RS port mapping |
| `ran1_cr_chunks` | HARQ process number DCI format extension |
| `ran1_tr_sections` | CSI overhead reduction simulation results |

See `_fetch_vdb_engineer()` in `generate_trend_report.py` and `VectorDBClient` for the actual calls and filters.

Cite retrieved evidence in the report using tags such as `[VDB-TS:38.214-5.2.2.2.9a]`, `[VDB-CR:38.212]`, and `[VDB-TR:38.843]`.

---

## How the generator works

1. **Query Neo4j.** Find CR-to-Section links and verified adoption decisions linked through CR to Section within the meeting range.
2. **Group by specification.** Use the specification and clause from each returned `sectionId`.
3. **Synthesize change details.** The LLM combines the CR ID, clause, technical explanation, and implementation action in Korean.
4. **Classify impact.** Apply the categories above, such as very high for codebook structure and medium for parameter range.
5. **Extract FFS.** Count Resolution entries that contain FFS keywords separately.
6. **Retrieve vector evidence.** Find relevant text in `ts_sections`, `cr_chunks`, and `tr_sections` and cite it with tags such as `[VDB-TS:...]`.

---

## Parameters

The engineer persona in `generate_trend_report.py` uses these parameters.

| Parameter | Default | Purpose |
|:--------|:------|:-----|
| `--persona engineer` | — | Select the specification impact report |
| `--count N` | 10 | Number of recent meetings to analyze |
| `--no-llm` | — | Skip LLM synthesis and generate only data tables |
| `--no-vectordb` | — | Skip vector retrieval and use only the knowledge graph |
| `--output-dir PATH` | `logs/capability/answer/reports/` | Output directory, created on execution |

---

## Related documents

- Trend report for the engineer persona: `docs/capability/answer/reports/trend_report_guide.md`.
- Report catalog: `docs/capability/answer/reports/report_catalog.md`.
- Cypher query standards: `docs/capability/answer/standards/query_standards.md`.
