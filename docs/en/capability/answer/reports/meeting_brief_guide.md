# Meeting briefing report

**English** · [한국어](../../../../capability/answer/reports/meeting_brief_guide.md)

This report groups the main decisions and Further Study (FFS) items from several meetings by technical domain. It helps standards managers and project leads quickly see what happened in recent meetings.

> **Shared setup**: Follow the [catalog prerequisites](report_catalog.md#prerequisites-for-meeting-reports) and [current-session task pack and optional CLI modes](report_catalog.md#%EC%8A%B9%EC%9D%B8-cli-%EC%84%A4%EC%A0%95%EA%B3%BC-%EC%8B%A4%ED%96%89-%EB%AA%A8%EB%93%9C). If normal generation exits with code 4, write and resume from the associated task pack. Run these RAN1 examples from the working source directory with the corresponding meeting graph and vector collections. Use its `.env` and the absolute interpreter path in `$PY`.

---

## At a glance

| Item | Details |
|:-----|:-----|
| Script | `scripts/capability/answer/reports/generate_trend_report.py --persona manager` |
| Output | `logs/capability/answer/reports/meeting_brief_{과거미팅}_{최신미팅}.md` (oldest and newest meetings in scope) |
| Data | Neo4j graph (Phases 1–5) and Qdrant collections (`tdoc_chunks`, `cr_chunks`) |
| Authoring modes | Default: current session (`session`). Optional: delegate to the CLI. `--no-llm` yields a draft with data only |
| Completion checks | Confirm source text and evidence IDs in the databases used, report-specific checks, independent review, and the final file |

---

## Generate a report

Run `generate_trend_report.py --persona manager` to prepare the draft.

```bash
# Generate the meeting briefing.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager

# Data tables only, without an LLM.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager --no-llm

# Use only the knowledge graph, without the vector database.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager --no-vectordb

# Limit the scope to the N most recent meetings.
"$PY" -B scripts/capability/answer/reports/generate_trend_report.py --persona manager --count 10
```

The output is `logs/capability/answer/reports/meeting_brief_{과거미팅}_{최신미팅}.md`.

> `--persona all` produces the strategy, manager, and engineer reports in one run.

---

## Report structure

```
Header metadata
  - Scope: RAN1#XXXb to RAN1#XXXb (N meetings)
  - Generated date, intended audience, and report type

§1 Highlights from the two most recent meetings
   - Three to seven key agreements by domain
   - For each agreement: AGR ID, technical meaning, and follow-up

§2 Domain briefings across the full analysis scope
   - Each domain: "N FFS records in scope"
   - Recent agreements with AGR IDs
   - Main FFS issues that need follow-up

§3 FFS dashboard
   - Counts and proportions of Agreement and FFS records per meeting
   - FFS record counts and changes by domain

§4 Follow-up checklist
   - What to monitor before the next meeting
   - Recommended internal review

Appendix A: Activity by meeting (TDocs, Agreements, Conclusions, and WAs)
Appendix B: Agreement counts by meeting and domain
Appendix C: Company TDoc reference metric (TDocs referenced by Agreements per 100 submissions to the meeting)
Appendix D: Abbreviations
```

---

## Core Neo4j query patterns

### Meeting and agenda counts used by the generator

These patterns correspond to `fetch_meeting_overview` and `fetch_domain_resolutions` in `generate_trend_report.py`. Each `WITH` closes the current aggregation to avoid multiplying TDoc and Resolution rows.

```cypher
MATCH (m:Meeting) WHERE m.meetingNumber IN $meetings
WITH m ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
OPTIONAL MATCH (t:Tdoc)-[:PRESENTED_AT]->(m)
WITH m, count(DISTINCT t) AS tdocTotal
OPTIONAL MATCH (a:Agreement)-[:MADE_AT]->(m)
WITH m, tdocTotal, count(DISTINCT a) AS agrCount
OPTIONAL MATCH (c:Conclusion)-[:MADE_AT]->(m)
WITH m, tdocTotal, agrCount, count(DISTINCT c) AS conCount
OPTIONAL MATCH (wa:WorkingAssumption)-[:MADE_AT]->(m)
WITH m, tdocTotal, agrCount, conCount, count(DISTINCT wa) AS waCount
OPTIONAL MATCH (aFFS:Agreement {hasFFS: true})-[:MADE_AT]->(m)
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       tdocTotal, agrCount, conCount, waCount,
       count(DISTINCT aFFS) AS ffsCount
ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC
```

```cypher
MATCH (res:Resolution)-[:MADE_AT]->(m:Meeting)
WHERE m.meetingNumber IN $meetings
OPTIONAL MATCH (res)-[:RESOLUTION_BELONGS_TO]->(ai:AgendaItem)
RETURN m.meetingNumber AS mn, m.meetingNumberInt AS mni,
       coalesce(ai.agendaNumber, 'N/A') AS agendaNumber,
       sum(CASE WHEN 'Agreement' IN labels(res) THEN 1 ELSE 0 END) AS agrCount,
       sum(CASE WHEN 'Conclusion' IN labels(res) THEN 1 ELSE 0 END) AS conCount
ORDER BY m.meetingNumberInt DESC, m.meetingNumber DESC, agendaNumber
```

`hasFFS` marks FFS records. Check source documents and linked records before claiming that the issue carried over or was resolved.

## How to judge the current state of an FFS issue

The generator counts `hasFFS` flags for each meeting. For a particular issue, connect the original FFS and any later decision using evidence about who took the decision, what it covered, and under what conditions. Use the following review criteria.

| State | Meaning | Next action |
|:-----|:-----|:---------|
| **Resolved** | A later decision resolved the same issue under confirmed conditions | Record the evidence and update the checklist |
| **In progress** | Later discussions addressed the same issue and conditions remain open | Check the next meeting outcome |
| **Recurring discussion** | The same issue continued over multiple meetings | Compare the issue and company-level evidence |
| **First observed in scope** | The earliest retrieved FFS within the selected scope | Check earlier records and add it to the monitoring list |

---

## What to include in a domain briefing

Each domain section includes the following information.

1. **FFS heading**: “Domain name (N FFS records in scope).”
2. **Recent agreements**, primarily from the two latest meetings:
   - For each agreement, cite `[AGR-XXXb-N.N.N-NNN]` and explain the technical meaning.
3. **FFS issues and follow-up**, where present:
   - Cite `[AGR-XXX-N.N.N-NNN]` and explain the issue and implementation impact.
   - Say whether the issue remains open based on the linked decisions actually verified.

Authoring rules

- Cite an AGR ID using `[AGR-XXXXXX]`.
- Identify the meeting and issue for each FFS. Base its current status on connected evidence from later records.
- When useful, cite vector retrieval evidence as `[VDB-CR:38.XXX-CRxxxx]`.

---

## Parameters

The manager persona in `generate_trend_report.py` uses these parameters.

| Parameter | Default | Purpose |
|:--------|:------|:-----|
| `--persona manager` | — | Select the meeting briefing |
| `--count N` | 10 | Number of recent meetings to analyze |
| `--no-llm` | — | Skip LLM synthesis and generate only data tables |
| `--no-vectordb` | — | Skip vector retrieval and use only the knowledge graph |
| `--output-dir PATH` | `logs/capability/answer/reports/` | Output directory, created on execution |

---

## Related documents

- Detailed single-meeting analysis: `docs/capability/answer/reports/meeting_report_guide.md`.
- Report catalog: `docs/capability/answer/reports/report_catalog.md`.
- Cypher query standards: `docs/capability/answer/standards/query_standards.md`.
