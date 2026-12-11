# Step 2 — Neo4j loading

**English** · [한국어](../../../../../../tsg/RAN/formal/RAN1/phase-2/step2_neo4j.md)

## Overview

Load the JSON-LD into Neo4j and link it with the Phase 1 graph. Run the Resolution, role, and embedded-content loaders in that order.

## Stage

| Stage | Work | Recorded status |
|-------|------|-----------------|
| 2-1 | Load Resolution nodes | Complete |
| 2-2 | Load Summary and SessionNotes nodes | Complete |
| 2-3 | Load Figure, Table, and Chart nodes | Complete |
| 2-4 | Create relationships | Complete |

## Nodes

The numbers below are from a previous load and verification. For a new run, compare its input scope and output in the run log.

| Node | Count |
|------|-------|
| Resolution (total) | 25,856 |
| Agreement | 22,094 |
| Conclusion | 2,824 |
| WorkingAssumption | 938 |
| Summary | 3,710 |
| SessionNotes | 721 |
| Figure | 1,411 |
| Table | 1,518 |
| Chart | 1 |

### Resolution properties (Spec §3.1 and §7)

| Property | Meaning |
|----------|---------|
| `resolutionId` | Unique identifier, for example `AGR-112-8.1-001` |
| `content` | Decision body with `[EQUATION]` markers, used for search |
| `contentWithEquations` | Decision body with equations inline, such as LaTeX, used for answers and rendering |
| `sequence` | Position within the agenda item |
| `sessionContext` | Session information |
| `note` | Additional notes |
| `hasFFS` / `hasTBD` | Agreement and WorkingAssumption flags from the decision text. Check later decisions to determine whether the issue was resolved. |
| `hasConsensus` | Conclusion flag determined by rules for expressions that indicate no consensus. |

### Figure file paths

`Figure.filePath` is the primary file path relative to the repository root. Store other media parts and drawing XML for the same figure in the optional string list `moreFilePaths`. The Step 1 JSON field `more_file_paths` becomes `moreFilePaths` in JSON-LD. The Neo4j property holds an empty list if there are no extra files. It retains the existing `figureId` and primary `filePath`.

## Relationships

| Relationship | Direction | Count |
|--------------|-----------|-------|
| `RESOLUTION_BELONGS_TO` | Resolution to AgendaItem | 25,856 |
| `MADE_AT` | Resolution to Meeting | 25,856 |
| `REFERENCES` | Resolution to TDoc | 4,344, across 2,962 decisions and 3,540 TDocs |
| `PRESENTED_AT` | Summary or SessionNotes to Meeting | 4,432 (3,711 for Summary and 721 for SessionNotes). Summary R1-2007482 links to RAN1 #102-e per the Phase 1 TDoc list and to RAN1 #103-e per the minutes. |
| `MODERATED_BY` | Summary to Company | 3,710 (all summaries) |
| `CHAIRED_BY` | SessionNotes to Company | 721 |
| `HAS_FIGURE` | Resolution to Figure | 1,297 figures across 392 decisions, one decision per figure |
| `HAS_TABLE` | Resolution to Table | 1,281 |
| `HAS_CHART` | Resolution to Chart | 1 |
| `CONTAINED_IN` | Figure, Table, or Chart to Meeting | 2,930 (1,411 figures, 1,518 tables, one chart) |
| `RELATED_TO` | TDoc or CR to WorkItem | 82,295 (restored by a patch) |
| `TARGET_RELEASE` | TDoc to Release | 87,067 (restored by a patch). The 26 TR–Release edges belong to Phase 5. |
| `IS_REVISION_OF` | TDoc to TDoc | 11,433 (restored by a patch) |
| `REVISED_TO` | TDoc to TDoc | 11,433 (restored by a patch) |
| `CC_TO` | LS to WorkingGroup | 3,086 (restored by a patch) |
| `ORIGINAL_LS` | LS to LS | 0 (target LS documents are out of scope) |
| `REPLY_IN` | TDoc to TDoc | 466 |

`REFERENCES` comes from the TDoc numbers in the decision's `content`. The decision body ends before the next decision marker or TDoc item, subject to the exceptions in the module header of `scripts/tsg/RAN/formal/common/decision_marks.py`. The old parser included subsequent TDoc entries and produced 19,454 references. The loader requires the target to exist in Phase 1, so 4,344 of the 4,405 JSON-LD references became edges.

> The original pattern `R\d-\d{7}` missed IDs with spaces after a hyphen or other hyphen characters (16 references in 16 decisions in the recorded run, including `R1- 2004871` in `AGR-101-e-7.2.3-001`). The [Step 1 parser](step1_parsing.md) normalizes IDs with `decision_marks.tdoc_ids`. The loader matches JSON-LD `references` to the Phase 1 `tdocNumber`.

## Scripts

| Script | Purpose | Order |
|--------|---------|-------|
| `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/01_load_decisions.py` | Load Resolution nodes and edges. | 1 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/02_load_roles.py` | Load Summary and SessionNotes nodes and edges. | 2 |
| `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/03_load_embedded.py` | Load Figure, Table, and Chart nodes and edges. | 3 |

## Run

```bash
# Load resolutions.
python3 scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/01_load_decisions.py

# Load roles.
python3 scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/02_load_roles.py

# Load embedded objects.
python3 scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/03_load_embedded.py
```

## Design decisions

### `content` and `contentWithEquations` (Spec §8)

Load both fields into Neo4j. Search `content` and prefer the rendered form when producing an answer.

```cypher
// Spec §8: WHERE=content (search), RETURN=COALESCE(contentWithEquations, content) (answer)
MATCH (r:Agreement)
WHERE r.content CONTAINS 'processing time'
RETURN r.resolutionId, COALESCE(r.contentWithEquations, r.content)
```

### Avoiding duplicate Summary and SessionNotes nodes

Reuse existing Phase 1 TDoc nodes and add a label in two passes.

1. Match the Phase 1 TDoc by its exact `tdocNumber` and add the role label, for example with `SET t:Summary`. The current loader uses `t.tdocNumber = $tdocNumber` for the scalar property.
2. Create a new node only if no existing node matches.

<a id="재적재-시-옛-노드--간선-회수"></a>
### Removing stale nodes and relationships on reload

With `cleanup_stale_nodes`, `01_load_decisions.py` runs `DETACH DELETE` on Resolution nodes absent from JSON-LD. `03_load_embedded.py` does the same for Figure, Table, and Chart nodes. Table IDs such as `TBL-100-001` are based on meeting and sequence. If the parser loses a table or the meeting identity changes, leaving old nodes in place can associate the same table with two meetings.

`reclaim_stale_edges` also removes edges the new JSON-LD no longer declares. Node cleanup only detects vanished IDs. Because a decision ID combines its agenda and sequence, an extra or missing decision can result in the same ID pointing to a different decision. The loader then updates the node, but `MERGE` alone does not remove the previous `REFERENCES` or other edges.

- Each relationship this loader creates or matches with `MERGE` gets the current run's `_run` marker.
- After loading, remove edges with a different marker for the source labels and relationship types in `OWNED_EDGES`. This avoids maintaining separate sets of creation and cleanup rules.
- Remove the old edges before cleaning up orphaned backfilled AgendaItem nodes.
- A run of the loader without arguments reads the entire JSON-LD input. Treating a partial input as the complete declaration would violate that assumption.
- `01_load_decisions.py` owns Resolution `MADE_AT`, `RESOLUTION_BELONGS_TO`, and `REFERENCES`. `03_load_embedded.py` owns Resolution `HAS_FIGURE`, `HAS_TABLE`, and `HAS_CHART`, and Figure, Table, and Chart `CONTAINED_IN`. `02_load_roles.py` clears Summary `MODERATED_BY` and SessionNotes `CHAIRED_BY` in the same way.
- `02_load_roles.py` also removes `Summary` and `SessionNotes` labels and their associated properties from a TDoc if the input no longer declares them, using `reclaim_role_labels`. `SET` alone would otherwise leave the old labels and inflate the counts.

> `CompanyResolver` checks three candidates for a moderator or chair's company: an exact URI match to Phase 1 `Company.id`; a unique match of the recovered name to `companyName` or `aliases`; then the role document's `SUBMITTED_BY` company if there is exactly one. If none is supported, the loader leaves the link unset and lists the unresolved item at the end. The earlier URI-only rule missed company names containing a slash replaced with an underscore, report typos such as `Sumsung`, and names of people in place of companies. The submitting company is a fallback, since moderators commonly submit the summary.

### Meeting links

The `madeAt` value in JSON-LD uses the Phase 1 `Meeting.id` format, including any `-e` suffix. The loader matches that value directly. Each decision links to one meeting. If the meeting is absent from Phase 1, the loader does not create it.

```
JSON-LD: madeAt = "tdoc:meeting/RAN1_100-e" → Neo4j: MATCH (m:Meeting {id: "tdoc:meeting/RAN1_100-e"})
```

## Bug-fix history

### Meeting ID format mismatch (2026-01-22)

The historic matcher missed the `-e` suffix on electronic meetings. A prefix match was used at the time.

```cypher
MATCH (m:Meeting) WHERE ANY(num IN m.meetingNumber
  WHERE num = r.meetingNum OR num STARTS WITH r.meetingNum + '-')
```

| Relationship | Before | After |
|--------------|--------|-------|
| MADE_AT (Resolution) | 68.2% (16,629) | 100%+ (24,646) |
| PRESENTED_AT (Summary) | 50.4% (1,698) | 100% (3,370) |
| PRESENTED_AT (SessionNotes) | 60.3% (399) | 100% (662) |

### Converting underscores to hashes in meeting IDs (2026-01-27)

> The current loader matches `madeAt` against `Meeting.id` directly. See Meeting links above and `create_resolution_relationships` in `01_load_decisions.py`.

The earlier loader converted underscore-form IDs in Phase 2 JSON-LD (`RAN1_100`) to the hash form used in Phase 1 (`RAN1#100`).

```text
"canonicalMeetingNum": r["madeAt"].replace("tdoc:meeting/", "").replace("_", "#")
```

### `canonicalMeetingNumber` property (2026-01-26)

This property grouped related COVID-era meetings. RAN1 #100 began in person and was interrupted by COVID. Its electronic continuation, RAN1 #100-e, shares `canonicalMeetingNumber = 'RAN1#100'` with it.

The historical Spec §5.6 retained both Meeting nodes and linked each applicable Resolution to both (246 `MADE_AT` edges).

> The current loader creates a single `MADE_AT` link using the matching `Meeting.id`. The earlier two-meeting rule describes the old design and behavior.

### Duplicate Summary and SessionNotes nodes (2026-01-29)

The previous loader created duplicates instead of reusing Phase 1 TDocs. It moved from `MERGE` to two passes with `MATCH` and conditional `CREATE`.

### Orphaned Company nodes (2026-01-30)

The recorded cleanup removed five unlinked Company nodes.

| Node | Cause | Edges |
|------|-------|-------|
| `Pengcheng Laboratory` | Case-only duplicate of the lowercase `laboratory` form | 0 |
| `WI rapporteur (X)` × 4 | Role names misread as companies | 0 |

Added WI, SI, and SWI role patterns and case-insensitive deduplication to `01_company_normalization.py` to prevent a recurrence.

### Missing WorkItem `RELATED_TO` links (2026-01-31)

The cause was a JSON-LD key mismatch in `03_tdoc_instances.py`.

| Item | `relatedTo` before the fix | Other object properties |
|------|----------------------------|-------------------------|
| JSON-LD key | `"tdoc:relatedTo"` | `"submittedBy"`, `"belongsTo"`, and so on |
| `01_load_kg.py` | `item['relatedTo']` | `item['submittedBy']`, and so on |
| Result | **Null** because the keys differed | Match |

Object property keys such as `"submittedBy"`, `"hasContact"`, and `"belongsTo"` were written without a prefix. `"tdoc:relatedTo"` was the exception. The loader missed the key and left 419 WorkItem nodes orphaned. This affected WorkItem links for all 74,259 TDocs in that build.

1. Changed `"tdoc:relatedTo"` to `"relatedTo"` in `scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py` (then line 326).
2. Added `coalesce(item['relatedTo'], item['tdoc:relatedTo'])` in `scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py` (then line 170) to read either key.
3. Patched the stored graph at the time. The current generator and loader create the relationships on reload.

Recorded patch results:

| Item | Before | After |
|------|--------|-------|
| RELATED_TO relationships | 0 | 78,101 |
| Linked WorkItems | 0/419 | 419/419 |
| CR to WorkItem links | 0 | 11,368 |
| Orphaned WorkItems | 419 | 0 |

CQ path verification:

| Path | WorkItems | CRs | Targets |
|------|-----------|-----|---------|
| WorkItem to CR to Spec (CQ 3-5) | 204 | 10,530 | 50 Specs |
| WorkItem to CR from Resolution (CQ 4-4) | 119 | 2,771 | 1,264 Resolutions |

### Six object property key mismatches (2026-02-02)

Six additional keys in `03_tdoc_instances.py` had the same prefix mismatch as `relatedTo`. `01_load_kg.py` did not match the prefixed keys.

| Prefixed key | Relationship | JSON-LD declarations | Missing edges |
|:-------------|:-------------|---------------------:|--------------:|
| `tdoc:targetRelease` | TARGET_RELEASE | 82,626 | 82,626 |
| `tdoc:isRevisionOf` | IS_REVISION_OF | 11,810 | 11,810 |
| `tdoc:revisedTo` | REVISED_TO | 11,457 | 11,457 |
| `tdoc:ccTo` | CC_TO | 2,956 | 2,956 |
| `tdoc:originalLS` | ORIGINAL_LS | 1,818 | 1,818 |
| `tdoc:replyIn` | REPLY_IN | 192 | 192 |
| **Total** | | **110,859** | **110,859** |

The missing edges left all 13 Release nodes and 30 WorkingGroup nodes unlinked and broke the TDoc revision chains.

1. Removed the six `"tdoc:"` prefixes in `scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py`.
2. Applied `coalesce(item['key'], item['tdoc:key'])` to the six keys in `scripts/tsg/RAN/formal/RAN1/phase-1/neo4j/01_load_kg.py`.
3. Patched the existing graph separately. A reload now creates the relationships through the generator and loader.

Recorded patch results:

| Relationship | Before | After | Notes |
|:-------------|-------:|------:|:------|
| TARGET_RELEASE | 0 | 82,626 | Orphaned Release nodes: 13 to 0 |
| IS_REVISION_OF | 0 | 11,243 | 95.2% matched; some targets were out of scope |
| REVISED_TO | 0 | 11,092 | 96.8% matched; some targets were out of scope |
| CC_TO | 0 | 2,956 | Orphaned WG nodes: 30 to 0 |
| ORIGINAL_LS | 0 | 0 | Target LS documents were in other WGs |
| REPLY_IN | 0 | 38 | Most target TDocs were out of scope |
| **Total** | **0** | **107,955** | |

The observed `ORIGINAL_LS` (0%) and `REPLY_IN` (19.8%) match rates reflect graph scope. LS original and reply targets belonging to RAN2, RAN3, or other WGs are outside the RAN1-only database.

### Missing `PRESENTED_AT` links (2026-02-02)

The historical `02_load_roles.py` expected a hyphen in the meeting URI where JSON-LD supplied an underscore (for example `RAN1_100b`).

```text
# Previous bug (in the then-current 02_load_roles.py):
meeting_num = s["meeting"].replace("tdoc:meeting/", "").replace("-", "#")
# Input: tdoc:meeting/RAN1_100b → RAN1_100b (unchanged)

# Correct (01_load_decisions.py line 87):
"canonicalMeetingNum": r["madeAt"].replace("tdoc:meeting/", "").replace("_", "#")
# Input: tdoc:meeting/RAN1_100  → RAN1#100 (converted)
```

This hid all 4,032 `PRESENTED_AT` edges in that build (3,370 Summary and 662 SessionNotes).

1. Changed the historic conversion in `scripts/tsg/RAN/formal/RAN1/phase-2/neo4j/02_load_roles.py` from `replace("-", "#")` to `replace("_", "#")`. The current loader uses the generated `Meeting.id` instead of constructing a normalized display name. The preceding block shows the historic change only.
2. Patched the stored graph separately. The current generator and loader create the relationships on reload.

| Item | Before | After |
|------|--------|-------|
| Summary PRESENTED_AT | 0 | 3,370 |
| SessionNotes PRESENTED_AT | 0 | 662 |
| Total | 0 | 4,032 |
| Unlinked Summary nodes | 3,370 | 0 |
| Unlinked SessionNotes nodes | 662 | 0 |

## Change log

| Date | Change |
|------|--------|
| 2026-01-22 | Ran the first load, which produced duplicates due to a schema mismatch. |
| 2026-01-22 | Resolved the schema mismatch by replacing `decisionId` with `resolutionId`. |
| 2026-01-22 | Fixed the meeting ID mismatch with the historic prefix matcher. |
| 2026-01-22 | Recorded complete relationship coverage. |
| 2026-01-26 | Added `canonicalMeetingNumber` (Spec §5.6 and §7.3.1). |
| 2026-01-27 | Fixed the historic meeting number conversion from underscore to hash. |
| 2026-01-29 | Loaded `contentWithEquations` and `sequence` (Spec §3.1 and §8). |
| 2026-01-29 | Fixed duplicate Summary and SessionNotes nodes with the two-pass method. |
| 2026-01-29 | Added `03_load_embedded.py` to load figures, tables, and charts. |
| 2026-01-30 | Cleaned up orphaned Company nodes and added safeguards. |
| 2026-01-31 | Restored 78,101 WorkItem RELATED_TO edges and reduced orphaned WorkItems from 419 to zero. |
| 2026-02-02 | Restored 107,955 edges for six property key mismatches and resolved the Release and WG orphans. |
| 2026-02-02 | Restored 4,032 PRESENTED_AT edges after fixing the historic meeting URI conversion. |
