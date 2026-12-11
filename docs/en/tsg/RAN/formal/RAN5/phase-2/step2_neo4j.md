# Step-2: Neo4j Loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN5/phase-2/step2_neo4j.md)

## Overview

Load the JSON-LD instances from Step 1 (87 Conclusions, zero Tables, zero Figures, and 11,726 Discussions in the recorded run) into the **Phase 1 RAN5 knowledge graph (Neo4j at bolt://localhost:7691)**. The RAN5 parser creates only Conclusion instances in the Resolution family. The cited output has 87 Conclusions and no Agreements or Working Assumptions. RAN5 also adds a `discussionText` property to TDoc nodes.

The completion status and numbers below are from a previous load. Before rerunning, check that the JSON-LD and the Phase 1 graph cover the same scope.

## Stages

| Stage | Task | Status |
|-------|------|------|
| 2-1 | Create Conclusion nodes (87). | ✅ Complete |
| 2-2 | Create Table nodes (0). | ✅ Complete |
| 2-2b | Create Figure nodes (0). | ✅ Complete |
| 2-3 | Create relationships (MADE_AT, RESOLUTION_BELONGS_TO, REFERENCES, ABOUT_TDOC, CONTAINED_IN). | ✅ Complete |
| 2-4 | Update the discussionText property (RAN5 only). | ✅ Complete |
| 2-5 | Validate 16 CQs with Cypher. | ✅ 16/16 PASS |

## Data Sources

| File | Path | Instance count |
|------|------|-------------|
| Conclusions | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/resolutions_conclusions.jsonld` | 87 |
| Tables | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/tables.jsonld` | 0 |
| Figures | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/figures.jsonld` | 0 |
| Discussions | `ontology/output/tsg/RAN/formal/instances/phase-2/RAN5/discussions.jsonld` | 11,726 |

## Neo4j Schema Extensions

### New Node Labels

| Label | Properties | Count |
|------|------|-----|
| `Resolution:Conclusion` | resolutionId, content, sequence, hasConsensus, hasFFS, hasTBD, sessionContext, note | 87 |
| `Table` | tableId, caption, tableNumber, filePath | 0 |
| `Figure` | figureId, caption, figureNumber, filePath, moreFilePaths | 0 |

`Figure.filePath` points to the primary file relative to the repository root. Additional media parts and drawing XML for the same figure go into the optional `moreFilePaths` string array. Step 1 maps the JSON field `more_file_paths` to JSON-LD `moreFilePaths`. When there are no additional files, Neo4j stores an empty array. Existing `figureId` and primary `filePath` values stay unchanged.

### Property Update (RAN5 Only)

| Target | Property | Meaning | Loaded count |
|------|------|------|-----|
| `Tdoc` | `discussionText` | Discussion text longer than 50 characters extracted from the Final Report | 11,720 |

### New Relationships

| Relationship | From | To | Count |
|------|------|-----|-----|
| `MADE_AT` | Conclusion | Meeting | 87 |
| `RESOLUTION_BELONGS_TO` | Conclusion | AgendaItem | 87 |
| `REFERENCES` | Conclusion | Tdoc | 4 |
| `ABOUT_TDOC` | Conclusion | Tdoc | 87 |
| `CONTAINED_IN` | Table | Meeting | 0 |
| `HAS_FIGURE` | Conclusion | Figure | 0 |
| `CONTAINED_IN` | Figure | Meeting | 0 |

## RAN5 Phase 2 Output

The RAN5 extractor creates only **Conclusions** in the Resolution family. It treats Agreement and Working Assumption markers as the end of the preceding Conclusion body. The recorded output contains no Agreements or Working Assumptions. The RAN5 Final Report format has no separate Chairman Summary or Session Notes sections, so those nodes are not generated either. RAN5 uses the same extraction rules as RAN1, RAN2, and RAN4 to load `Figure` nodes and `HAS_FIGURE` relationships (see the figure notes in `step1_parsing.md`). It does not have a separate chart extractor, so chart units remain Figures rather than getting Chart nodes.

| Element | RAN5 count | Notes |
|------|----------|------|
| Conclusion nodes | **87** | Only Resolution subtype. |
| Agreement nodes | 0 | The parser creates only Resolution instances of subtype Conclusion. |
| WorkingAssumption nodes | 0 | The parser creates only Resolution instances of subtype Conclusion. |
| Summary nodes | 0 | The Final Report has no Chairman Summary section. |
| SessionNotes nodes | 0 | The report does not record separate session notes. |
| Figure nodes and `HAS_FIGURE` | **0** | All figure units after the cover fall in the annex (Spec Appendix A [P2-V07]). |
| Chart nodes | None | The parser keeps chart units as Figures. |
| Table nodes | **0** | There are no captioned or technical tables before the annex (see below). |
| Tdoc.discussionText properties | **11,720** | **RAN5 only**. The TDoc node stores the discussion for that TDoc as a property. |

## Extracting discussionText (RAN5 Only)

RAN5 Final Reports record discussion of individual TDocs after a `Discussion:` marker. This text is distinct from a decision classified as a Conclusion. Store it as a TDoc node property so that answer generation can use the discussion context.

### Extraction Algorithm (`extract_discussions()` in `scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/decision_extractor.py`, at line 211 and following)

1. **Find the TDoc header.** Use the shared `decision_marks.tdoc_number("5", "6")` pattern at the start of a paragraph to locate the start of a TDoc block, then normalize the number with `canonical_tdoc`. It accepts spaces around a hyphen, Unicode hyphens, and missing hyphens when the name boundary permits.
2. **Find the block boundary.** Stop collecting discussion at a Heading paragraph, the next TDoc header, a Conclusion, Agreement, or Working Assumption marker recognized by `decision_marks.classify`, or a `Decision:` disposition field recognized by `decision_marks.template_head`.
3. **Filter lines.**
   - Exclude metadata lines such as `Type: / Source: / For: ...`.
   - At a `Discussion:` marker, start collecting with the inline text after the marker.
   - Collect other text paragraphs.
4. **Join paragraphs.** Use `\n` as the separator.
5. **Apply the length filter (Spec §4.3).** Save discussion when `len(discussion_text) > 50`. This checks only length. Interpret meaning and quality in light of the source text.
6. **Deduplicate.** When a TDoc appears more than once in a report, keep the **longest text** in the `best_by_tdoc` dictionary. When a TDoc appears in multiple meetings, apply the same rule during JSON-LD generation (`01_parse_all.generate_jsonld`). Without this rule, the loader's `SET` would keep the last record in file order.

### Output Counts

| Step | Count | Notes |
|------|------|------|
| Pass the longer-than-50-characters filter (per meeting) | 11,729 | Keep the longest text per TDoc within each meeting. |
| Keep one record per TDoc across meetings | 11,726 | Number of `@graph` entries in `discussions.jsonld`. |
| Match a Phase 1 Tdoc node by tdocNumber | **11,720** | Number of `SET t.discussionText` updates. |
| No matching Phase 1 Tdoc | 6 | R5 numbers absent from Phase 1 Tdoc_list. |

## Table Selection by Caption or Structure

Scanning raw DOCX `w:tbl` elements finds hundreds of tables in each RAN5 Final Report. Most are **layout tables** for TDoc lists, page headers, or report formatting rather than Resolutions.

`scripts/tsg/RAN/formal/RAN5/phase-2/report-parser/table_extractor.py` accepts tables before the annex that meet either condition, as described in Spec §4.5:

1. **Caption.** Accept the table when the shared `caption` module finds a table caption (`Table ...`) in a paragraph within the previous three blocks (`_detect_caption`).
2. **Structure.** A table without a caption must pass every `_is_technical_table` condition. It needs at least four rows, two columns, and five cells, nonempty text, and numbers or mathematical symbols. The count of TDoc numbers (`R5-NNNNNN`) must be below half the row count (`if len(tdoc_refs) >= row_count * 0.5: return False`), and schedule keywords (weekdays, agenda item numbers, Chairman, and similar) must occur fewer than three times.

The 37 reports yielded **zero** accepted tables in the recorded output, so there are no `Table` nodes or table `CONTAINED_IN` and `HAS_TABLE` relationships. The 52 tables found in an earlier run were attendee lists, work item lists, and schedules in the annex, which is now excluded after the `annex.block_annex_start` boundary. The first table in RAN5#111 was the report's own TDoc header with `Agenda Item:`, `Source:`, `Title:`, and `Document for:` cells. `_is_tdoc_header` excludes it. If the parser accepts a table, `CONTAINED_IN` links it to its meeting and `HAS_TABLE` links a Conclusion to its Table based on the `hasTable` array in the Conclusion JSON-LD. The array contains tables in the same meeting within the Conclusion's body block range. See the notes in `step1_parsing.md`.

## Pipeline

```
JSON-LD instances (11,813 = 87 + 0 + 11,726)
        │
        ▼
┌────────────────────────────────────────┐
│ 1. Create Conclusion nodes (87)        │  UNWIND batch (500)
│    - resolutionId, content, sequence,  │
│      hasConsensus, hasFFS, hasTBD,     │
│      sessionContext, note              │
│                                        │
│ 2. Create Table nodes (0)              │
│    - tableId, caption, tableNumber,    │
│      filePath                          │
│    Create Figure nodes (0)             │
│    - figureId, caption, figureNumber,  │
│      filePath                          │
│                                        │
│ 3. Create relationships                │
│    - MADE_AT (87)                      │
│    - RESOLUTION_BELONGS_TO (87)         │
│    - REFERENCES (4)                    │
│    - ABOUT_TDOC (87)                   │
│    - CONTAINED_IN (0)                  │
│    - HAS_FIGURE (0)                    │
│                                        │
│ 4. Update discussionText (RAN5 only)    │
│    - Tdoc.discussionText property       │
│    - 11,726 JSON-LD records,           │
│      11,720 matched                    │
└────────────────────────────────────────┘
        │
        ▼
  Extended Phase 1 RAN5 graph
  (bolt://localhost:7691)
```

## Scripts

| Script | Purpose |
|----------|------|
| `scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py` | Loads JSON-LD into Neo4j. One file runs all stages. |

### How to Run

```bash
# Confirm the RAN5 Neo4j container is running.
docker ps | grep neo4j-tdoc-ran5

# Run the loader.
set -a; . ./.env; set +a
python3 scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py
```

## Cypher Examples

### Create Conclusion Nodes in Batches

```cypher
UNWIND $conclusions AS r
MERGE (res:Resolution:Conclusion {resolutionId: r.resolutionId})
SET res.content = r.content,
    res.sequence = r.sequence,
    res.hasConsensus = r.hasConsensus,
    res.hasFFS = COALESCE(r.hasFFS, false),
    res.hasTBD = COALESCE(r.hasTBD, false),
    res.sessionContext = r.sessionContext,
    res.note = r.note
```

### MADE_AT: Match canonicalMeetingNumber

```cypher
UNWIND $resolutions AS r
MATCH (res:Resolution {resolutionId: r.resolutionId})
MATCH (m:Meeting {canonicalMeetingNumber: r.normalizedCanonical})
MERGE (res)-[e:MADE_AT]->(m)
SET e._run = $run
```

- JSON-LD stores `madeAt` in the form `tdoc:meeting/RAN5_81`. Convert the meeting part to the `RAN5#81` form with `replace("_", "#")` and remove a trailing `-e` or `_e` with `_normalize_canonical_meeting`. Match the Phase 1 Meeting by `canonicalMeetingNumber`.
- The loader uses `MATCH` and does not create Meeting nodes. If it finds no match, it leaves the relationship absent. Table-to-Meeting `CONTAINED_IN` works the same way.

### Set the discussionText Property

```cypher
MATCH (t:Tdoc {tdocNumber: $tdocNum})
SET t.discussionText = $text
```

- If the Phase 1 Tdoc node is absent, this operation has no effect (six cases in the recorded run). Phase 1 creates TDoc nodes. Phase 2 only adds properties.

### REFERENCES: Conclusion to TDoc

```cypher
MATCH (res:Resolution {resolutionId: $resolutionId})
MATCH (t:Tdoc {tdocNumber: $tdocNum})
MERGE (res)-[e:REFERENCES]->(t)
SET e._run = $run
```

- The loader strips the `tdoc:` prefix from JSON-LD `references` and checks for an exact Phase 1 `tdocNumber` match. See the shared rules in the [Step 1 parser](step1_parsing.md) for recognizing and normalizing TDoc numbers. Skip references to TDocs absent from Phase 1.

### ABOUT_TDOC: Conclusion to the TDoc It Addresses

```cypher
MATCH (res:Resolution {resolutionId: $resolutionId})
MATCH (t:Tdoc {tdocNumber: $tdocNum})
MERGE (res)-[e:ABOUT_TDOC]->(t)
SET e._run = $run
```

- `$tdocNum` retains the Conclusion JSON-LD `aboutTdoc` value without `tdoc:` (`create_about_tdoc_relationships`). The parser looks backward from the `Conclusion:` line for the closest TDoc header recognized by the shared `TDOC_LINE_PATTERN` and normalizes the number with `canonical_tdoc`. It leaves `aboutTdoc` unset if it first encounters a heading-like paragraph or the previous TDoc's `Decision:` field (`_subject_tdoc` in `decision_extractor.py`). Each Conclusion has at most one `aboutTdoc`.
- Skip the relationship if the TDoc is absent from Phase 1. The recorded JSON-LD has `aboutTdoc` for all 87 Conclusions, and all 87 matched Phase 1 TDocs (the load log showed 87 declarations and 87 attachments for `[ABOUT_TDOC]`).
- Synthetic example: If a Conclusion is in the `R5-EXAMPLE-A` entry but names `R5-EXAMPLE-B` in its text, then `ABOUT_TDOC` points to A and `REFERENCES` to B. The placeholders illustrate the relationship types without copying report text.
- Keep this separate from `REFERENCES`. The recorded output has only four `REFERENCES` relationships because Conclusion text seldom includes a TDoc number. Two point to the same TDoc as that Conclusion's `ABOUT_TDOC`.

## cleanup_stale_nodes

For idempotent reruns, run `DETACH DELETE` for existing nodes of each label whose IDs are absent from JSON-LD.

```python
def cleanup_stale_nodes(session, label, id_field, jsonld_ids):
    # Read all Neo4j node IDs for the current label.
    result = session.run(f"MATCH (n:{label}) RETURN n.{id_field} AS nid")
    neo4j_ids = {r["nid"] for r in result}
    stale = neo4j_ids - jsonld_ids
    if stale:
        session.run(
            f"MATCH (n:{label}) WHERE n.{id_field} IN $ids DETACH DELETE n",
            ids=list(stale),
        )
```

- Run this before loading each of Conclusion, Table, and Figure.
- This prevents stale nodes from accumulating when parser updates change instance IDs.
- TDoc nodes belong to Phase 1 and stay in place. Instead, `remove_stale_discussion_text` clears only `discussionText` on TDocs not present in the current JSON-LD.

> Note: `update_discussion_text` uses `SET` to overwrite properties for TDocs present in the JSON-LD. Without a cleanup step, a TDoc that no longer has extracted discussion text would retain an earlier value. The previous parser included the `Decision:` line in discussion text, so even TDocs with empty discussion sometimes exceeded the 50-character threshold solely because of the disposition line. Cleanup removed 34,227 properties and left 11,720 in the recorded run. Only this loader writes `discussionText`, so its JSON-LD must declare the entire set. A new call that loads only selected meetings would not meet this assumption.

<a id="옛-간선-회수"></a>
### Remove Stale Relationships

On reruns, `reclaim_stale_edges` removes **relationships** no longer declared in JSON-LD. Node cleanup checks only IDs that disappear from input. A decision ID such as `CON-112-7.2-001` uses the agenda and sequence. If a parser update adds or omits a decision, the same ID can then refer to a different decision. The loader overwrites the node text, but `MERGE` alone would leave relationships such as `REFERENCES` from the previous decision in place.

- Every relationship this loader `MERGE`s receives the current run's marker (`_run`).
- After creating relationships, delete each relationship whose `_run` differs from the current run ID for the start label and types named in `OWNED_EDGES`. Cleanup compares run IDs instead of recreating the conditions used to generate relationships.
- Relationship cleanup runs before orphaned backfill AgendaItem cleanup. An AgendaItem can only become an orphan after stale relationships are removed.
- With no arguments, the loader reads all JSON-LD files, so a run sees all declared data. A new call that loads only part of the data would violate that assumption.
- This loader owns `MADE_AT`, `RESOLUTION_BELONGS_TO`, `REFERENCES`, `ABOUT_TDOC`, `HAS_TABLE`, and `HAS_FIGURE` from Resolution, plus `CONTAINED_IN` from Table and from Figure (`OWNED_EDGES`). The recorded reload reported zero removals for all six reported categories.

## Phase 1 Dependencies

### canonicalMeetingNumber

- Use the canonical form `canonicalMeetingNumber = "RAN5#81"`. For electronic meetings, normalize after removing the `-e` suffix.
- Phase 1 creates Meeting nodes. Phase 2 finds them with `MATCH` and skips relationships where no node matches.

### TDoc Match Keys

- RAN5 Phase 1 `jsonld/03_tdoc_instances.py` generates a single string for `tdoc:tdocNumber`, and `neo4j/01_load_kg.py` stores it as `t.tdocNumber`. The Phase 2 loader checks for the same number with an exact `{tdocNumber: $tdocNum}` match.
- When rerunning, check match counts against the Phase 1 load scope and the numbers in the JSON-LD.

## Related Documents

- [Phase 2 overview](README.md)
- [Step 1: Report parsing](step1_parsing.md)
- [Step 3: CQ validation](step3_validation.md)
- [Phase 2 Spec](design-spec/tdoc_ontology_specs(Final_report).md)

## Change History

| Date | Change |
|------|----------|
| 2026-04-13 | Completed the first Neo4j loader run. |
| 2026-04-13 | Loaded 83 Conclusions, 49 Tables, and 43,626 discussionText values. |
| 2026-04-13 | Created 83 MADE_AT, 83 RESOLUTION_BELONGS_TO, 343 REFERENCES, and 49 CONTAINED_IN relationships. |
