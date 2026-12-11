# Detecting and Repairing Missing Graph Links

**English** · [한국어](../../../../tsg/build/process/orphan_detection_guide.md)

**Scope** covers orphan and placeholder nodes across all node types for five WGs
and Phases 0–11. The historical repair reduced the orphan count from 14,454 to 0,
added 22,117 `PRESENTED_AT` relationships and 12 `Meeting` nodes, and passed 75 CQs
without regressions.

## Current RAN1 Referential Integrity Checks

`CQ-RAN1-P1-DQ-01` and `CQ-RAN1-P1-DQ-T4-04` continue to report the raw count of
unlinked nodes and the count with a backfill marker and no recovery marker.
The [shared evaluator](../../../../../scripts/common/cq/data-quality/reference_integrity.py)
applies the question's `evaluation` declaration. It compares the source, current
canonical generation rules and run outputs, fields owned by each generator, and
expected relationships.

This comparison separates explained nodes from unexplained defects. A pass
requires zero unexplained defects and completed source and generation checks.
A label or `_createdBy` marker alone does not make a node valid. Missing or altered
sources, canonical mismatches, duplicate identities, and missing expected links
receive distinct diagnostics. Each required reference ID must occur exactly once
in the current graph with the declared label.

This change updates the CQ definition and output. The former baseline of 72, its
upper bound of 79, and the observation of zero backfill orphans remain historical
records. The two RAN1 questions now apply the referential integrity contract.
Other WGs continue to use their numerical baselines and `ACKNOWLEDGED_STALE`
declarations. Counts below refer to the time of each repair.

---

## 1. Catalog of Orphan Patterns

### Pattern A: Phase-6 Backfill TDoc Placeholders (14,454 Across Four WGs)

**Symptom.** A TDoc exists in the vector database without a KG node. Phase-6
creates a placeholder with `_createdBy='phase-6-backfill'` and empty properties.

**Historical distribution by WG**

| WG | Placeholders | Rate |
|---|---:|---:|
| RAN1 | 1 | 0.001% |
| RAN2 | 2,244 | 1.87% |
| **RAN3** | **8,682** | **14.85%** |
| RAN4 | 3,527 | 2.11% |

The team identified the defect by checking actual placeholder relationships
separately from the phase completion totals.

#### Five Contributing Causes

| # | Phase | Defect | Impact |
|---|---|---|---|
| 1 | Phase-1 regex omitted dashes | The regex recognized `RAN3#` but not `RAN3-103`. The meeting ID became `None` and the meeting was skipped. | RAN3 ~3,161 |
| 2 | Phase-1 regex false positive | `[-_]?(e)?` matched the initial letter of `EOM` in `RAN3#127_EOM_v5.xlsx`. | RAN3 ~2,038 |
| 3 | Phase-0 downloaded a participant list | 3GPP published a participant list as `TDoc_List_Meeting_RAN3#101Bis.xlsx`. | RAN3 2,299 |
| 4 | Phase-0 missed certain XLSX files | Some meetings, including RAN3#107-e and #119bis-e, did not have a TDoc listing XLSX. | RAN3 ~3,198 |
| 5 | Phase-6 RAN5 `convert_meeting_id` ignored Electronic | `TSGR5_86_Electronic` became `RAN5#86`, while the KG used `RAN5#86-e`. | 27 naming mismatches across four WGs |

**Cause 1 detail** (`scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/03_tdoc_instances.py:122`)

```python
# Before
match = re.search(r'RAN3#(\d+)[-_]?(bis|BIS|Bis)?(?:[-_]?(e))?', filename)
# After (2026-04-25 v1, 2026-04-27 v2)
match = re.search(r'RAN3[#\-_](\d+)(?:[-_]?(bis|BIS|Bis))?(?:[-_](e))?(?=[^A-Za-z0-9]|$)', filename)
```

The v2 lookahead `(?=[^A-Za-z0-9]|$)` accepts spaces, dots, dashes, underscores,
and the end of the string. V1 excluded spaces and missed nine cases.

**Cause 5 detail** (`scripts/tsg/RAN/formal/RAN5/phase-6/tdoc-parser/parse_tdoc_lib.py:1378`)

```python
# Before — Electronic 키워드 무시
if wg == "RAN5":
    m = re.match(r'_?(\d+[a-z]*(?:bis)?)', suffix)
    return f"{wg}#{m.group(1)}"  # TSGR5_86_Electronic → RAN5#86

# After — Electronic 인식
if wg == "RAN5":
    m = re.match(r'_?(\d+[a-z]*(?:bis)?)(.*)$', suffix)
    if m:
        meeting_num = m.group(1)
        location = m.group(2) or ""
        if 'electronic' in location.lower():
            return f"{wg}#{meeting_num}-e"  # TSGR5_86_Electronic → RAN5#86-e
        return f"{wg}#{meeting_num}"
```

#### Detection

```cypher
MATCH (t:Tdoc) WHERE t._createdBy='phase-6-backfill' AND NOT (t)--() RETURN count(t)
```

#### Three Recovery Rounds

**Round 1 restored PRESENTED_AT from VDB metadata (12,039).**

- All examined VDB payloads had a `meetingId` to match against KG Meeting nodes.
- Marker `recoveredBy='phase-6-backfill-recovery'`.

**Round 2 added missing Meeting nodes and mapped aliases (2,415).**

- Four new Meeting nodes for RAN3#107-e, #119bis-e, RAN4#101-bis-e, and RAN4#80Bis.
- RAN3#128 and RAN3#129 aliases were normalized to #128-e and #129-e.
- Marker `recoveredBy='phase-6-backfill-recovery-round2'`.

**Round 3 added eight RAN4 Bis meetings (7,663).**

- RAN4#78Bis, #82Bis, #84Bis, #86Bis, #88Bis, #90Bis, #92Bis, and #94_eBis.
- Marker `recoveredBy='phase-6-backfill-recovery-round3'`.

**Historical totals**

| WG | Placeholders before | After | Total restored PRESENTED_AT |
|---|---:|---:|---:|
| RAN1 | 1 | **0** | 1 |
| RAN2 | 2,244 | **0** | 2,244 |
| RAN3 | 8,682 | **0** | 8,682 |
| RAN4 | 3,527 | **0** | 11,190 (includes 7,663 non-placeholder TDocs) |
| **Total** | **14,454** | **0** | **22,117** |

#### Scope of the Historical Checks

The 24 domain samples from RAN4 Round 3 matched on both time period and domain
using meeting dates and TDoc prefixes. This sample did not check the other
7,639 records. The historical analysis flagged 0.014% of electronic-suffix alias
matches for uncertainty about whether the KG and VDB values referred to the
same meetings.

#### Preventing Recurrence

- The historical baseline contained 75 CQs. Current questions and decisions use
  the tier declarations and generators in `run_all.py` and each evaluation contract.
- Phase-1 column checks were applied to all five WGs and reject participant lists.
- Phase-1 regex v2 accepts dashes and checks word boundaries for RAN3 and RAN4.
- Phase-6 electronic meeting recognition was applied across RAN1–5.
- Three checks were added, `validate_tdoc_list_xlsx.py`,
  `check_meeting_consistency.py`, and `detect_backfill_patterns.py`.
- `check_meeting_extractor_parity.py` treats TDocs not linked to a meeting as
  blocking in all five WGs.

#### Current Checks and Tracing Earlier Repairs

`check_meeting_extractor_parity.py` blocks TDocs with no meeting relationship in
all five WGs. `detect_backfill_patterns.py` reports backfill placeholders and
the distribution of orphans. Query failures affect its exit status. Run the checks
to find the values for your current build.

Existing `_createdBy` and `recoveredBy` markers together with the corresponding
run record help identify the repair scope. Compare meeting names against the WG's
normalization rules in `phase-1/jsonld/meeting_id.py`.

#### Reverting Recovered Links

Use the markers to identify the historical operation, then read the IDs and
current connections of the nodes and relationships under consideration. Confirm
the exact targets against the backup and run record for that build. Check links
added since the repair and restrict any change to the confirmed list.

---

### Pattern B: Placeholders for Missing Meetings (Eight RAN4 Bis Meetings and RAN3 #107-e and #119bis-e)

**Symptom.** A TDoc placeholder cannot link through PRESENTED_AT because its
Meeting node is missing.

**Causes**

1. The Phase-0 XLSX was absent, including for RAN3#107-e and RAN3#119bis-e.
2. The Phase-1 regex mapped valid RAN4 Bis XLSX inputs to a different meeting.

**Detection**

```cypher
MATCH (m:Meeting) WHERE NOT (m)--() RETURN m.meetingNumber
```

Alternatively, use `check_meeting_consistency.py` to compare Phase-1 and Phase-6
meetings.

**Historical fix.** Create the Meeting nodes and restore PRESENTED_AT.
`check_meeting_extractor_parity.py` now detects recurrence by checking for unlinked TDocs.

**Prevention**

- `validate_tdoc_list_xlsx.py` checks Phase-0 XLSX classification.
- `check_meeting_consistency.py` checks meeting consistency after Phase-6.
- Phase-1 regex v2 supports word boundaries and dash forms across all five WGs.

---

### Pattern C: KG and VDB Naming Mismatch (27 Possible Aliases)

**Symptom.** The same meeting has a simple VDB name such as `RAN3#128` and a KG
name with a suffix such as `RAN3#128-e`.

**Cause.** Phase-1 added `-e` when the XLSX filename contained it. Phase-6
RAN5's `convert_meeting_id` ignored `Electronic`, so the same meeting appeared
as `RAN5#86-e` in the KG and `RAN5#86` in the VDB.

**Detection**

```bash
python3 scripts/common/data-integrity/check_meeting_consistency.py
```

**Handling.** The ID including the meeting format belongs in
`Meeting.meetingNumber` and VDB `payload.meetingId`. Save the normalized comparison
ID in `Meeting.canonicalMeetingNumber`, as described in
`docs/tsg/build/standards/meeting_id_normalization.md` §3.2. Normalize both sides
before comparison. A mismatch after normalization indicates missing data rather
than a notation difference.

**Prevention**

- Phase-6's `convert_meeting_id` recognizes electronic meetings across RAN1–5.
- `check_meeting_consistency.py` normalizes both sides for comparison (check C).
  It separately counts fields that disagree with the canonical rules (check A)
  and duplicate nodes for one meeting (check B). Use these results to distinguish
  property correction from duplicate-node cleanup.

---

### Pattern D: Spec Placeholders with Comma-Separated Numbers (37 in RAN3, One in RAN5)

**Symptom.** `Spec.specNumber` contains multiple values separated by commas, for
example `38.423, 36.423`, and has no relationships.

**Cause.** A Phase-1 Spec node should hold one number. A CR or TDoc indication that
multiple specifications were affected was kept as one comma-separated string.

**Detection**

```cypher
MATCH (s:Spec)
WHERE s.specNumber CONTAINS ',' OR s.specNumber = '-' OR s.specNumber IS NULL OR s.specNumber = ''
OPTIONAL MATCH (s)-[r]-()
RETURN elementId(s) AS elementId, s.specNumber AS specNumber, count(r) AS relationships
```

**Handling.** Compare even a node with no relationships against its source and
generation rules. Put only confirmed incorrect nodes' `elementId` values in
`$confirmedElementIds` and recheck them in the same database immediately before
deletion. The following command deletes only entries in that list with both an
invalid number and no relationships.

```cypher
MATCH (s:Spec)
WHERE elementId(s) IN $confirmedElementIds
  AND (s.specNumber CONTAINS ',' OR s.specNumber = '-' OR s.specNumber IS NULL OR s.specNumber = '')
  AND NOT (s)--()
DELETE s
```

**Prevention.** The RAN3 and RAN5 Phase-1 `02_reference_classes.py` scripts use
`normalize_spec_list()` to split and normalize numbers, and `generate_specs()`
to produce a separate `Spec` per number. After regeneration and loading, run
the check above for invalid numbers and their relationships.

---

### Pattern E: Orphaned Meeting Duplicates from Alternative Names (Four in RAN3)

**Symptom.** The same meeting has two KG nodes. One has its TDocs and the other is
an orphan.

**Historical examples**

- `RAN3#121-bis` (orphan, zero TDocs) and `RAN3#121bis` (1,011 TDocs).
- `RAN3#123-bis` (orphan) and `RAN3#123bis` (743 TDocs).

**Cause.** Phase-1's `reference_classes.py` made different nodes for `-bis` and
`bis` spellings of the same meeting, without normalization.

**Detection**

```cypher
MATCH (m1:Meeting), (m2:Meeting)
WHERE m1.meetingNumber <> m2.meetingNumber
  AND replace(m1.meetingNumber, '-', '') = replace(m2.meetingNumber, '-', '')
RETURN m1.meetingNumber, m2.meetingNumber
```

Alternatively, list unlinked meetings.

```cypher
MATCH (m:Meeting) WHERE NOT (m)--() RETURN m.meetingNumber
```

**Handling.** Remove the orphan duplicate after confirming that all data is
linked to the valid node.

**Prevention**

- Current RAN3 Phase-1 `meeting_id.py` normalizes both suffixes to `bis` in
  `extract_meeting_from_filename()` and builds the canonical form in
  `canonical_meeting_id()`. `02_reference_classes.py` uses both functions
  when generating `Meeting` instances.
- Check duplicates and normalization mismatches with
  `check_meeting_consistency.py` and the applicable data quality CQ.

---

### Pattern F: Orphaned CR with a Separate TDoc (Two Cases)

**Symptom.** The TDoc has relationships but the CR with the same tdocNumber has
none. There are also no chunks for it in VDB `cr_chunks`.

**Examples.** R2-1805402 and R3-186101.

**Cause.** Phase-4 backfill populated reasonForChange and summaryOfChange in the
CR placeholder without connecting Meeting, CRPack, or Spec.

**Detection**

```cypher
MATCH (c:CR)
WHERE c._createdBy='phase-4-backfill' AND NOT (c)--()
RETURN c.tdocNumber
```

**Handling.** Restore PRESENTED_AT on the CR from the verified TDoc with the same
tdocNumber.

```cypher
MATCH (t:Tdoc {tdocNumber: 'X'})-[:PRESENTED_AT]->(m:Meeting),
      (c:CR {tdocNumber: 'X'})
WHERE NOT (c)-[:PRESENTED_AT]->(m)
CREATE (c)-[:PRESENTED_AT {recoveredBy:'cr-orphan-recovery'}]->(m)
```

**Prevention.** The Phase-4 backfill policy now requires creating relationships
at the same time as the placeholder.

---

### Pattern G: Unreferenced Entities (Around 200 Spec, Company, Contact, and Other Nodes)

**Symptom.** A correctly loaded node has no references from other nodes.

**Examples.** Study documents such as Spec 38.808 and 38.857.

**Cause.** The entity is defined but not used in the selected data. This is
expected and does not require repair.

**Handling.** Keep the node.

**Current RAN1 distinction.** Rebuild the actual identity from sources, then
compare the properties owned by canonical generation and the expected links.
The raw count includes source-backed reference nodes that are expected to have
no links. Properties and markers help diagnose the case, while the shared
evaluator's comparison determines whether it is valid.

---

## 2. Diagnostic Commands

### Routine Review with Declared Data Quality CQs

```bash
python3 scripts/common/cq/data-quality/run_all.py
# 실행 대상은 run_all.py의 선언과 생성기 문항을 따른다.
```

### Detailed Backfill Analysis

```bash
python3 scripts/common/data-integrity/detect_backfill_patterns.py
# 모든 _createdBy 마커 + orphan 분포
```

### Phase-0 XLSX Validation Immediately After Collection

```bash
python3 scripts/common/data-integrity/validate_tdoc_list_xlsx.py --strict
# Participant List 등 잘못된 xlsx 즉시 차단
```

### Meeting Checks After Phase-6

```bash
python3 scripts/common/data-integrity/check_meeting_consistency.py --strict
# KG↔VDB 미팅 일치성 검증 (KG 부재 미팅 즉시 발견)
```

---

## 3. Cypher for Immediate Diagnostics

### Count Orphans for Every Node Type

```cypher
MATCH (n) WHERE NOT (n)--()
RETURN labels(n)[0] AS label, count(n) AS c
ORDER BY c DESC
```

### Backfill Markers and Unlinked Nodes

```cypher
MATCH (n)
WHERE n._createdBy IS NOT NULL
  AND n._createdBy CONTAINS 'backfill'
  AND NOT n._createdBy CONTAINS 'recovery'
  AND NOT (n)--()
RETURN labels(n)[0], n._createdBy, count(n)
ORDER BY count(n) DESC
```

### Missing or Malformed Identifier Fields

```cypher
MATCH (s:Spec) WHERE s.specNumber IS NULL OR s.specNumber = '' OR s.specNumber CONTAINS ',' RETURN count(s);
MATCH (m:Meeting) WHERE m.meetingNumber IS NULL OR m.meetingNumber = '' RETURN count(m);
MATCH (n:CR) WHERE n.tdocNumber IS NULL OR n.tdocNumber = '' RETURN count(n);
```

---

## 4. Priorities by Finding

| Finding | Action |
|---|---|
| Unlinked TDoc with `_createdBy='phase-6-backfill'` | Use `check_meeting_extractor_parity.py` to identify missing meetings and begin with their input and parse tree. |
| Unlinked Meeting node | Use `check_meeting_consistency.py` to identify duplicate or missing meetings. |
| Comma-separated Spec or Section identifier with no relationships | Check sources and generation rules, then clean up only confirmed incorrect isolated nodes. |
| Unlinked CR with a TDoc of the same tdocNumber | Compare the WG, meeting, and source identities, and restore necessary relationships. |
| Unlinked Company or Contact | For RAN1, compare the source, canonical result, and expected links to distinguish a reference node from a defect. |
| New backfill marker | Investigate and review the backfill policy in the phase where it appeared. |

---

## 5. Preventive Checks and Code Locations

| Tool | Location | When to run |
|---|---|---|
| Phase-0 XLSX validator | `scripts/common/data-integrity/validate_tdoc_list_xlsx.py` | After collection |
| Phase-1 column validation (five WGs) | `scripts/tsg/RAN/formal/RAN{1~5}/phase-1/jsonld/03_tdoc_instances.py` | Runs automatically in the Phase-1 load workflow. A participant list raises ValueError. |
| Phase-6 electronic meeting recognition (five WGs) | `scripts/tsg/RAN/formal/RAN{1~5}/phase-6/tdoc-parser/parse_tdoc_lib.py` | Runs automatically in the Phase-6 load workflow. |
| Meeting consistency | `scripts/common/data-integrity/check_meeting_consistency.py` | After Phase-6 |
| CQ regression detector | `scripts/common/cq/data-quality/run_all.py` | After loading or during scheduled checks |
| Backfill pattern detector | `scripts/common/data-integrity/detect_backfill_patterns.py` | During integrity or scheduled checks |
| TDocs without meeting links | `scripts/common/data-integrity/check_meeting_extractor_parity.py` | Integrity suite, blocking for all five WGs |

---

## 6. Applying These Checks to Later Work

Use this guide's examples and the
[Meeting ID Normalization Rules](../standards/meeting_id_normalization.md)
when working on later phases or WGs. After loading, verify relationships,
identifiers, and source evidence. Keep a reproducing input and test for each
new defect.

---

## 7. Historical Repair Summary (2026-04-25 to 27)

| Area | Handling |
|---|---|
| 14,454 TDoc placeholders | 0 after recovery (100%) |
| Two unlinked CR placeholders | 0 after restoring TDoc relationships |
| 37 comma-separated RAN3 Spec nodes | Deleted |
| One RAN5 Spec with '-' | Deleted |
| Four duplicate RAN3 Meeting nodes | Deleted after confirming valid counterparts |
| **Orphans across all node types in five WGs** | **0** |
| **Missing identifiers across nine fields in five WGs** | **0** |
| CQ regression checks | **75** (Tiers 1–4) |

---

## 8. Recurrence Prevention Checklist

### When Adding a Phase

- [ ] Check identifier fields for NULL before loading.
- [ ] Report when backfill creates placeholders or set a limit rather than creating them silently.
- [ ] After loading the phase, run `run_all.py` and read all declared CQ results.

### When Adding a Working Group

- [ ] Run the XLSX validator (`validate_tdoc_list_xlsx.py`).
- [ ] Test the Phase-1 regex against the WG's meeting patterns.
- [ ] Check the Phase-6 directory naming rules for Electronic and bis meetings.
- [ ] After loading, run `check_meeting_consistency.py`.

### Monthly Checks

- [ ] Run `run_all.py` for regressions in all declared CQs.
- [ ] Use `detect_backfill_patterns.py` to identify new backfill patterns.
- [ ] If a real orphan is found, add its pattern to §1 of this guide.
