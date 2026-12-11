# Normalizing Meeting IDs and Folder Names

**English** · [한국어](../../../../tsg/build/standards/meeting_id_normalization.md)

**Companion document.** This page extends the partial pattern list in `docs/tsg/build/phase-0/wg_report_naming_patterns.md`.

---

## 1. Why this matters

The five WGs use different forms for electronic meetings and venue names. Resolving a meeting ID to the real folder requires more than exchanging `-e` and `_e`. Figure and equation enrichment uses this lookup to open its source DOCX.

**Examples that a previous simple conversion missed:**

- `meeting_id_to_folder("RAN1#101-e")` returned `TSGR1_101_e`, while the actual folder was **`TSGR1_101-e`**.
- `meeting_id_to_folder("RAN5#80")` returned `TSGR5_80`, while the actual folder was **`TSGR5_80_Gothenburg`**.
- `meeting_id_to_folder("RAN4#100-e")` returned `TSGR4_100_e`, while the actual folder was **`TSGR4_100-e`**.

**Measured scope.** This record covers 335 meeting folders for RAN1–5 and TSG_RAN in the development environment. Compare the selected meetings and folder listing on your own PC. §2.1–§2.5 document electronic meeting patterns by WG, and §2.6 explains how to interpret the common-regex counts.

---

## 2. Observed folder naming patterns

### 2.1 RAN1 (16 electronic meetings)

| Pattern | Count | Examples |
|---------|------:|----------|
| `_e` (legacy) | 2 | `TSGR1_100_e`, `TSGR1_100b_e` |
| `-e` (later) | 14 | `TSGR1_101-e`, `TSGR1_104b-e`, `TSGR1_112b-e` |
| Location suffix | 0 | — |

**Transition:** `-e` starts at #101. Only #100 and #100b use the legacy style.

### 2.2 RAN2 (16 electronic meetings)

| Pattern | Count | Examples |
|---------|------:|----------|
| `_e` | 1 | `TSGR2_109_e` |
| `-e` | 15 | `TSGR2_110-e`, `TSGR2_109bis-e`, `TSGR2_121bis-e` |

**Transition:** `-e` starts at #109bis. All bis electronic meetings use `-e`.

### 2.3 RAN3 (15 electronic meetings)

| Pattern | Count | Examples |
|---------|------:|----------|
| `_e` | 2 | `TSGR3_107_e`, `TSGR3_107bis_e` |
| `-e` | 13 | `TSGR3_108-e`, `TSGR3_117bis-e`, `TSGR3_119bis-e` |

**Transition:** `-e` starts at #108.

### 2.4 RAN4 (15 electronic meetings)

| Pattern | Count | Examples |
|---------|------:|----------|
| `_e` | 6 | `TSGR4_94_e`, `TSGR4_98bis_e` |
| `-e` | 9 | `TSGR4_99-e`, `TSGR4_104bis-e`, `TSGR4_101-bis-e` (special case) |

**Exceptions:** `TSGR4_101-bis-e` has hyphens on both sides of bis. `TSGR4_92Bis` uses an uppercase B and was not an electronic meeting.

### 2.5 RAN5 (11 electronic meetings plus regular hybrid meetings)

RAN5 appends the venue after the meeting number. The prefix changes from one underscore to two for meetings numbered 100 and above.

| Number | Pattern | Examples |
|--------|---------|----------|
| 1–99 | `TSGR5_{N}_{Location}` (single `_`) | `TSGR5_80_Gothenburg`, `TSGR5_86_Electronic` |
| 100+ | `TSGR5__{N}_{Location}` (**double `__`**) | `TSGR5__100_Toulouse`, `TSGR5__108_Bangalore` |
| Electronic meeting | `_Electronic` suffix | `TSGR5_86_Electronic`, `TSGR5_96_Electronic` |

### 2.6 Interpreting counts from the common regex

The historical table uses a common regex that does not handle every WG variant. It is distinct from a test of detailed TSG_RAN folder rules. The count removed the WG prefix, read the integer as the meeting number, treated trailing letters as additional marking and underscore-separated text as venue names, and dropped electronic meeting markers (`e`, `E`, or `Electronic`).

| Partition | Folders | Number extraction failures | Canonical collisions | Format-preserving collisions | IDs with the same normalized form |
|-----------|--------:|---------------------------:|---------------------:|-----------------------------:|----------------------------------|
| RAN1 | 69 | 0 | 4 | 0 | `RAN1#100`, `RAN1#100b`, `RAN1#101`, `RAN1#102` |
| RAN2 | 63 | 0 | 2 | 0 | `RAN2#109`, `RAN2#111` |
| RAN3 | 64 | 0 | 3 | 0 | `RAN3#107bis`, `RAN3#108`, `RAN3#109` |
| RAN4 | 64 | 0 | 3 | 1 | `RAN4#94`, `RAN4#95` |
| RAN5 | 37 | 0 | 0 | 0 | — |
| TSG_RAN | 38 | 0 | 0 | 0 | — |
| **Total** | **335** | **0** | **12** | **1** | |

- **Canonical collisions** count each extra folder with the same normalized ID, after the first.
- **Format-preserving collisions** remain even when the electronic marker is kept. The common regex did not distinguish RAN4's `TSGR4_94_eBis` from `TSGR4_94`.
- **Zero extraction failures** means each folder supplied a number, not that every full name was interpreted correctly.

**Treat the 12 collisions as review candidates rather than confirmed defects.** The common regex may combine separate folders or miss equivalent names. Compare the actual WG's conversion function with the listed folders.

> **Reproduce the count.** Apply the three parsing treatments to directories under `data/corpus/tsg/RAN/formal/meetings/*/source`, using `axis.strip_meeting_prefix()` for the prefix. For the original inputs, expect 335 folders and one format-preserving collision (`TSGR4_94_eBis`). For a local deployment, record the selected meetings and folder listing before comparing counts. Separate differences in inputs from differences in counting logic.

---

## 3. Normalization rules

### 3.1 Forward lookup: meeting_id to folder

**Input:** `RAN{1-5}#{meeting number and suffix}[-e]`, with optional markers such as `b` and `bis`.<br>
**Output:** The folder found on disk, or a computed candidate if lookup failed. Check the path before using a candidate.

1. Pass `base_dir` to look up real folders. Without it, the function returns a computed candidate.
2. First search actual folders in `base_dir` for a reverse-converted ID match. Then check the `{prefix}{number}{suffix}` candidate.
3. Verify whether the candidate exists.
4. If it does not, look for alternate patterns.
   - Try both directions of `-e ↔ _e`.
   - For RAN5, glob venue suffixes with `_*` and double-underscore names with `__{N}_*`.
   - For RAN4, try `-bis-e`, `bis-e`, and `bis_e`.
5. If no matching folder exists, return the computed candidate. The caller must check existence.

### 3.2 Reverse lookup: folder to meeting_id

**Input:** A `TSGR{N}_{...}` folder name.<br>
**Output:** Choose the appropriate form at the call site.

| Form | Shape | Producer | Stored in |
|------|-------|----------|-----------|
| **Format-preserving** | `RAN{N}#{NUM}[bis][-e]`, retaining the meeting-format marker | Phase-6 `parse_tdoc_lib.convert_meeting_id` | Parsed tree directories, Qdrant `payload.meetingId`, KG `Meeting.meetingNumber` |
| **Canonical** | `RAN{N}#{NUM}[bis]`, dropping the meeting-format marker | Phase-10 `config_loader.normalize_meeting_id` | KG `Meeting.canonicalMeetingNumber` |

The format-preserving ID keeps the folder's meeting-format information. The canonical ID supports lookups and joins. They can coexist for one meeting, so normalize before comparing. For example, `RAN5#86` and `RAN5#86-e` refer to the same meeting.

1. Match WG_FOLDER_PREFIX and extract the suffix.
2. Remove RAN5 venue suffixes such as `_Gothenburg` and support the double underscore from meeting 100 onward.
3. For `-e`, `_e`, and `_Electronic`, use trailing `-e` in the format-preserving ID and remove it in the canonical ID. Some folders place the marker before bis, as in `94_eBis`.
4. In canonical IDs, append lowercase bis without a hyphen. The format-preserving ID can keep a separator such as `121-bis`. The special `94_eBis` converts to `94bis-e`.

```
Folder               Format-preserving   Canonical
TSGR1_123         →  RAN1#123          →  RAN1#123
TSGR1_105-e       →  RAN1#105-e        →  RAN1#105
TSGR3_121-bis     →  RAN3#121-bis      →  RAN3#121bis
TSGR4_94_eBis     →  RAN4#94bis-e      →  RAN4#94bis
TSGR5__107_Malta  →  RAN5#107          →  RAN5#107
```

**Why canonical IDs omit the format.** Folder aliases such as `_e`, `-e`, and `_Electronic` can refer to the same meeting. Using them as canonical names could create two graph nodes, while a `meetingId` filter finds only one. Meeting format is a property, not an identity.

**Earlier measurement.** No `-e` or `_e` marker remained among 270 Neo4j `Meeting.canonicalMeetingNumber` values (RAN1 61, RAN2 58, RAN3 58, RAN4 58, RAN5 35). Normalizing `meetingNumber` disagreed with the stored canonical value for one node, `RAN3#127-bis`. Of the 54 bis meetings, this was the only hyphenated canonical value. It was a known duplicate of `RAN3#127bis`, not a supported canonical format.

The earlier rule of changing `_e` to `-e` describes the format-preserving form only. For exact storage fields and canonical IDs, see the table above.

<a id="33-조인-규칙--견주기-전에-정본형으로-접는다"></a>
### 3.3 Normalize both IDs before joining

To compare KG and VDB references, normalize both sides to the **canonical form**.

| WG | What the current generator writes to VDB `payload.meetingId` |
|----|------------------------------------------------------------|
| RAN1, RAN2, RAN3, RAN4 | Format-preserving (`RAN1#100-e`, `RAN3#121-bis`, `RAN4#78Bis`) |
| RAN5 | Format-preserving (`RAN5#86-e`, `RAN5#107`) |

The same comparison handles older built values such as `RAN5#86`.

`scripts/common/data-integrity/check_meeting_consistency.py` reports discrepancies remaining after normalization. It also compares the meeting-format property in the graph with the actual folder.

---

## 4. Implementation

### 4.1 Conversion functions and callers

| Location | Role |
|----------|------|
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-6/tdoc-parser/parse_tdoc_lib.py` | `meeting_id_to_folder` finds actual folders; `convert_meeting_id` creates format-preserving IDs from their names |
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-10/core/config_loader.py` | `normalize_meeting_id` creates canonical IDs; `meeting_id_to_ftp_folder` finds the corresponding folder |
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-1/jsonld/meeting_id.py` | `extract_meeting_from_filename` reads the format-preserving ID from a TDoc list filename; `canonical_meeting_id` forms the canonical ID |
| `scripts/tsg/RAN/formal/RAN{1-5}/phase-1/jsonld/02_reference_classes.py` | Calls its WG's `meeting_id.py` |
| `scripts/tsg/RAN/formal/RAN5/phase-2/neo4j/01_load_decisions.py` | `_normalize_canonical_meeting` aligns lookup keys with Phase 1 |
| `scripts/common/data-integrity/check_meeting_consistency.py` | Normalizes IDs for comparison |

RAN1–4 Phase 2 reads the output's `madeAt` (Phase-1 `Meeting.id`) directly with `MATCH (m:Meeting {id: r.meetingId})`, so it needs no conversion helper. Only RAN5 matches `canonicalMeetingNumber`.

The WG-specific code follows the independent-pipeline design in `directory_structure_guide.md`. Compare folder grammar, call contracts, and change scope when deciding whether to share code. Use §4.3 to verify consistent output regardless of that choice.

### 4.2 Filesystem glob lookup (all five WGs)

Instead of assuming a folder can be computed from an ID, construct candidates and check the filesystem. `-e` and `_e`, RAN5 venues, and RAN4 bis variants are all folder-dependent.

- `scripts/tsg/RAN/formal/RAN{1-5}/phase-6/tdoc-parser/parse_tdoc_lib.py` globs under `base_dir`, including RAN5 venue suffixes and both electronic markers and bis variants in RAN4.
- Ten callers, the five WG copies of `04_enhance_figures.py` and `05_enhance_equations.py`, pass `base_dir=data_base`.

### 4.3 Check normalized results

When changing WG code or shared modules, compare actual identifiers with stored results.

| Check | Detects | Status |
|-------|---------|--------|
| `scripts/common/data-integrity/check_meeting_consistency.py` | The two KG fields disagree (A), duplicate meetings (B), VDB meeting names missing from the KG (C), meetings with zero chunks (D, `--strict`), and actual folders inconsistent with meeting format (E) | Registered in integrity suite, blocking |
| `scripts/common/validation/check_meeting_folders.py` | Folder names, source-to-derived pairing, TDoc lists, and duplicate meeting numbers in RAN2–5 | Advisory, always exits 0, outside the suites |

Check A compares `canonical(meetingNumber)` and `canonicalMeetingNumber` for each Meeting in scope. Record the local node count and results. A checks agreement between stored fields. If both agree on the wrong value, check E consults the actual folders.

`check_meeting_folders.py` defaults to RAN2–5 and normally exits 0 regardless of issue count. The earlier tally of 64 issues included legitimate FTP folder forms such as the double underscore in `TSGR5__107_Malta`. Distinguish valid names from actual errors before making this check blocking.

### 4.4 Earlier errors and handling

- **Different lookup keys across phases.** Phase 2 uses meeting IDs made in Phase 1. Distinguish lookup by `Meeting.id` in RAN1–4 from `canonicalMeetingNumber` in RAN5, and use the same normalization function wherever a canonical value is needed. Before merging existing nodes, inspect the original meetings and connected TDocs and review the merge separately.
- **Duplicate unused implementations.** Consult the functions above when adding rules. Read WG prefixes and paths from `scripts/common/common/axis.py`.
- **Electronic marker before bis.** Support `TSGR4_94_eBis` as `RAN4#94bis-e`. After changing producers, inspect existing parsed folders and Qdrant `meetingId` values. Code edits do not retroactively change outputs. Keep old `retrieval_log.json` files as records of their original query and distinguish them from new results.

---

## 5. Validation tools

### 5.1 Check filesystem and canonical IDs

```bash
python3 scripts/common/validation/check_meeting_folders.py            # default scope
python3 scripts/common/validation/check_meeting_folders.py --wg RAN1  # one partition
python3 scripts/common/validation/check_meeting_folders.py --tsg RAN  # one TSG
```

Compare normalized IDs with actual folder names. Count source/parsed pairings, TDoc list availability, duplicate meeting numbers, and bis variants. The default is **four partitions, `DEFAULT_SCOPE = ("RAN2","RAN3","RAN4","RAN5")`**. Use `--wg` or `--tsg` for RAN1 and TSG_RAN. All six partitions use the same prefix lookup, `meeting_folder_prefixes()` in `scripts/common/common/axis.py`. This is an advisory check and always exits 0. It prints duplicate counts without adding them to `issue_count`.

### 5.2 Verify enrichment output

```bash
# RAN5 enrichment output sample
.venv/bin/python -B - <<'PYTHON'
import json
from pathlib import Path

for path in sorted(Path("logs/tsg/RAN/formal/RAN5/phase-6").glob("enhance_figures_*.json")):
    report = json.loads(path.read_text())
    print(path.name, report["summary"], {"total_images": report["stats"]["total_images"]})
PYTHON
# Check the total, success, and error counts and the extracted images for your inputs.
# If a source has figures but total_images is zero, check path resolution and extraction.
```

---

## 6. Adding new data

When adding electronic meeting folders:

1. Compare the actual folder names with official meeting documents for that WG. Add new patterns to §2. Common-regex counts alone do not define a WG's naming rules.
2. Pass `base_dir` and verify that an ID resolves to an existing folder.
3. When a variant is unsupported, update both forward lookup candidates and reverse conversion. Recheck `-e`, `_e`, `_Electronic`, RAN5 venues, and RAN4 bis variants.
4. After building, compare the KG, VDB, and folders via `check_meeting_consistency.py`. Record the local selected meeting scope and the actual checked inputs with the result.

Update this page and the five RAN `parse_tdoc_lib.py` implementations together when introducing a new pattern.

---

## 7. Historical incidents

| Date | WG | Observed impact | Cause |
|------|----|-----------------|-------|
| 2026-04-15 | RAN5 | TDoc figures and equations missing | `meeting_id_to_folder` ignored venue suffixes |
| 2026-04-28 | RAN1/2/3 | Some electronic meetings numbered 100+ had captions only, without enrichment | Simple `-e/_e` substitution without filesystem glob |
| 2026-04-13 | RAN4 | LaTeX equation conversion missing | Mixed `-e/_e` forms and direct conversion in `meeting_id_to_folder` |

See `docs/common/process/lessons_learned.md` for related guidance.
