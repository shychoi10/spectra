# E-0 — Collecting the RAN1 email discussion corpus

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-0/README.md)

> This is the first stage of the email layer. It collects and prepares original data, just as [Phase-0 of the document layer](../../../formal/RAN1/phase-0/README.md) collects TSs, TRs, CRs, and meeting documents. E-0 works with discussions from 3GPP mailing lists.

**Historical E-0 status:** Download, extraction, per-message cleanup (06), attachment link repair, and normalization directly under the WG directory were complete. All five normalization integrity checks passed.

Like the document layer, E-0 downloads, extracts, cleans up, and transforms the material. Output progresses from `source` to `derived` to normalized records directly under the WG directory.

- **Download and extract:** Use the shared collection pipeline in the table below. See [the collection provenance note](../../collection/README.md) for the method and the docstrings under `scripts/tsg/RAN/email/common/phase-0/` for implementation details.
- **Storage:** Keep original and processed material separate under the `email` area of `data/`. The historical run measured 18G of originals and 7.2G of processed material.
- **Normalization:** The final E-0 stage built the normalized corpus in `data/corpus/tsg/RAN/email/RAN1/`, fixed the schema, and passed all 5/5 normalization integrity checks.

> **When the figures were measured.** The figures in this document were measured at the end of E-0. Later runs of collectors such as `daily_etsi_archives.sh` added messages and attachments to `source` and `derived` without regenerating `threads.jsonl`. Use the commands under **Count the current files** to check the current state.

---

## Purpose

Collect RAN1 WG discussion emails that explain how and why decisions were reached. Preserve the original messages locally, and prepare data for the ontology, knowledge graph (KG), vector database (VDB), and cross-layer anchors.

- Source: ETSI LISTSERV archive of the 3GPP RAN1 WG mailing list.
- Scope: NR (Rel-15 and later) discussions. RAN1 starts at archive code `1604A` (April 2016, the 5G channel modeling liaison statement at RAN1#84bis).
- This document uses RAN1 as the quality reference. The same collection was completed for all six units, including RAN2–5 and TSG_RAN, as summarized below.

---

## Data sources

- **Server:** `https://list.etsi.org` (ETSI LISTSERV), list `3GPP_TSG_RAN_WG1`.
- **Starting point:** The start of NR Study Item activity. Each unit's starting archive code was selected by checking the archive pages.

  | Unit | First archive code | First month | Rationale |
  |---|---|---|---|
  | RAN1 | `1604A` | 2016-04 | RAN1#84bis first handled a 5G channel modeling liaison statement |
  | RAN2 | `1605A` | 2016-05 | RAN2#93bis began discussion of the NR TR outline |
  | RAN3 | `1606A` | 2016-06 | First NR mention in the RAN#72 NR status report |
  | RAN4 | `1612A` | 2016-12 | First RAN4 NR ad hoc meeting notice |
  | RAN5 | `1709A` | 2017-09 | First 5G/NR Work Item after RAN5#76 |
  | TSG_RAN | `1603A` | 2016-03 | NR Study Item activity starts across the plenary |

- **Address masking:** Under ETSI policy, addresses in `sender_raw` are stored as `[log in to unmask]`. The public view does not provide the address. It retains the display name, as in the synthetic example `John Doe <[log in to unmask]>`, so use display names to distinguish participants.

---

## Stages

Email E-0 follows the document-layer Phase-0 sequence: **Download, Extract, Cleanup, and Transformation (normalization)**, with outputs in `source`, `derived`, and directly under the WG directory. See §5.4 for the phase, step, and stage hierarchy. Email collection already produces structured JSON, so the extract stage checks inventory counts against files rather than unpacking ZIPs.

The pipeline uses WG-specific paths under `data/` for original and processed email. See [the collection provenance note](../../collection/README.md) for the method, the docstrings under `scripts/tsg/RAN/email/common/phase-0/` for implementation, and the results and validation below for the actual measurements in RAN1.

| Workflow | Output location | Email stage | Status | RAN1 result at the time |
|---|---|---|---|---|
| **Download** | `source` | 01 crawl_archives (archive code list) | Complete | 603 codes (`archives.jsonl`) |
| | | 02 crawl_messages (message inventory, NR from `1604A~`) | Complete | 204,235 entries (`message_index.jsonl`) |
| | | 03 crawl_message_detail (details and body) | Complete | 204,235 message JSON files (17 keys) |
| | | 07 download_attachments (URLs in `parts`) | Complete | 653,111 attachment files |
| **Extract** | `derived` | 04 verify (reconcile archive, inventory, and file counts) | Complete | source count = inventory count = derived count (see verification below) |
| | | Store the original and processed files | Complete | 18G original, 7.2G processed |
| **Cleanup** | In place under `derived` | 06 strip_quotes (remove quotes and disclaimers per message to produce `body_original`) | Complete | 173,973 messages with bodies cleaned, 23 keys in derived JSON |
| | | Repair attachment links (remove broken symlink directories and rerun 09) | Complete | Broken links reduced from 63,405 to **0**; 63,405 links rebuilt |
| **Transformation** | From `derived` to the WG directory | Fix thread units, deduplicate, normalize the schema, and record masking | Complete | 12,387 normalized threads, 204,236 messages, 5/5 integrity checks passed |

---

## Collection results

### Six-unit corpus, measured directly at the end of E-0

| Unit | Message JSON files | Attachments | Original size | Entries in derived/threads |
|---|---|---|---|---|
| RAN1 | 204,235 | 653,111 | 18G | 19,852 |
| RAN2 | 122,139 | 105,721 | 9.8G | 26,085 |
| RAN3 | 48,041 | 35,977 | 2.8G | 13,226 |
| RAN4 | 147,474 | 101,814 | 8.9G | 36,703 |
| RAN5 | 10,776 | 7,896 | 1.5G | 7,588 |
| **RAN subtotal** | **532,665** | **904,519** | — | — |
| TSG_RAN | 25,193 | 18,905 | 1.7G | 8,270 |
| **Total** | **557,858** | **923,424** | — | — |

- The units are RAN1–5 and **TSG_RAN**, matching the TR organization under `data/`. TSG_RAN is the plenary mailing list, separate from RP-WID documents. §0.4 excludes RP-WID collection, and the two are kept separate in anchoring and loading.
- The number of entries in `derived/threads` is not proportional to messages: RAN1 has 204K messages and 19,852 entries, while RAN4 has 147K messages and 36,703 entries. **An entry is not necessarily a thread.** The RAN1 entries include 12,387 thread-information files and 7,465 directories of attachment links. Transformation fixed the thread units. After repair, the attachment directories had zero broken links.

---

## Data layout

### RAN1 directories measured at the end of E-0

```
data/corpus/tsg/RAN/email/RAN1/source/        # 18G
├── archives.jsonl                           # Archive code list (603 rows)
├── message_index.jsonl                      # Message inventory (204,235 rows)
├── messages/
│   └── {YYMM}{A-E}/                         # By archive code (598 directories)
│       └── {msg_id}.json                    # Message details and body (204,235 files, 17 keys)
└── attachments/
    └── {YYMM}{A-E}/                         # By archive code (567 directories)
        └── {msg_id}/{filename}              # Attachments (653,111 files)

data/corpus/tsg/RAN/email/RAN1/derived/       # 7.2G
├── messages/                                # Originals with cleanup fields added (204,235 files, 23 keys)
│   └── {YYMM}{A-E}/{msg_id}.json
├── threads/                                 # 12,387 thread files + 7,465 link directories = 19,852 entries
│   ├── {subject}_{hash}.json                # Thread information (12,387 files, 12 keys)
│   └── {subject}_{hash}/                    # Attachment symlinks (7,465 directories, 63,405 links, 0 broken)
└── sig_hashes.json                          # Hashes for repeated attachments such as signatures or logos
                                            # 09_link_thread_attachments reads these 23,045 entries
```

```
data/corpus/tsg/RAN/email/RAN1/               # Transformation outputs and the sole input to E-1 and E-2
├── threads.jsonl                             # One normalized thread per line (12,387, 12 fixed + 7 extra keys)
├── manifest.json                             # schema_version, input/output paths, counts, policy, overmerge samples
└── masking_missing_report.json              # Masking and omissions (0 addresses exposed, 36 empty bodies)
```

### Count the current files

Rerunning collection changes the numbers above. Use these commands for current counts.

```bash
E=data/corpus/tsg/RAN/email/RAN1
wc -l < $E/source/message_index.jsonl                 # Message inventory
find $E/source/messages -name '*.json' | wc -l        # Message JSON files
find $E/source/attachments -type f | wc -l            # Attachment files
find $E/derived/threads -xtype l | wc -l              # Broken attachment links (expect zero)
wc -l < $E/threads.jsonl                              # Normalized threads
```

### Message JSON schema

- **source (17 keys):** `wg` `archive_code` `msg_id` `subject` `sender_raw` `date_str` `to_raw` `cc_raw`
  `reply_to_raw` `content_type` `parts` `body_plain` `body_type` `body_fetch_url` `detail_url`
  `crawled_at` `fetch_status`.
- **derived (23 keys):** The 17 source keys plus 6 cleanup fields added by 06_strip_quotes: `body_original`
  `body_original_len` `body_full_len` `quote_removed` `quote_boundary` `processed_at`.
- Thread information file (`.json`, **12 keys**): `thread_key` `wg` `subject` `total_messages` `earliest_date`
  `latest_date` `participants` `participant_count` `archive_codes` `bracket_ids` `spec_refs` `messages`.
- Per-message item (`messages[]`, 10 keys): `index` `msg_id` `archive_code` `date_str` `date_parsed`
  `sender_raw` `subject` `round_num` `body_original` `body_original_len`.

### RAN1 attachment types by extension (653,111 files)

| Format | Count | Notes |
|---|---|---|
| png / jpg / gif | 472,394 / 73,830 / 51,791 | Mostly inline signature and illustration images |
| No extension or other | 32,306 | Various MIME part names |
| zip | 5,493 | Attachment bundles such as CR and draft TR documents |
| p7s / p7m | 5,357 / 136 | S/MIME digital signatures |
| wmz / emz / mso | 4,626 / 767 / 1,363 | MS Office metadata and vector graphics |
| docx / doc | 2,619 / 897 | Technical documents, a small but important subset |
| xlsx / pptx / ppt | 638 / 326 / 124 | Tables and presentation material |

Images dominate size and count. Prioritize the smaller set of technical document attachments (docx, zip, xlsx, and pptx) when looking for email-to-document anchor candidates.

---

## Verification of imported counts and normalization accounting

The figures were counted and reconciled directly on disk at the end of E-0. The external collection guide recorded an earlier point in time.

This is a record of the count comparison. To identify individual messages that are missing or replaced, compare both bodies and sets of message IDs across `source`, the inventory, and `derived`. Equal file counts show agreement on quantities, and normalization accounting reconciles input and output totals.

| Item | Check | Result |
|---|---|---|
| source messages vs inventory | `messages/*.json` vs `message_index.jsonl` | 204,235 = 204,235 |
| source vs derived messages | Compare input and output message counts | Same count in all 6 units (RAN1: 204,235 = 204,235) |
| Attachments vs external documentation | 653,111 vs 653,104 | Difference of 7 matches the 7 technical documents recovered from 3GPP FTP |
| Messages vs external documentation | 204,235 vs 204,231 | Difference of 4 reflects the earlier external record. Source and derived counts agree. |
| Units | Check all 6 units are present under both source and derived | RAN1–5 and TSG_RAN |

The import count check found matching source and derived message counts and an attachment difference accounted for by FTP recovery.

---

## Related documentation

The collection provenance note summarizes the external project's method. Use it and the code docstrings rather than a separate guide for each stage.

| Subject | Location |
|---|---|
| Collection provenance, mapping to this repository, ETSI, rate limiting, and quote recovery | [collection/README.md](../../collection/README.md) |
| Collection, cleanup, and normalization implementation, including stages 01–07, schema, and deduplication | Individual docstrings under `scripts/tsg/RAN/email/common/phase-0/` |
| Direct RAN1 measurements | Results and verification sections of this document |
| Email-layer plan and stage structure | [Email layer plan](../../email_layer_plan.md) |

---

## Tools and techniques

TLS connections use the default certificate verification in requests.

- **Body extraction:** Select the body URL in order: `text/plain`, iframe, then `text/html`. Use the response's `<pre>` if present, otherwise extract text from `<body>`. Represent HTML table rows and neighboring cells with newlines and tabs. See the [email layer guide](../../README.md#email-body-and-attachment-coverage) for body and attachment coverage.
- **Cleanup:** 06_strip_quotes detects where quotations begin in eight languages. It conservatively retains the entire body when it cannot find the boundary.
- **Storage:** JSON messages are organized by archive code, with attachment files retained in their original format.

---

## Attachment link repair and normalization

Download, extraction, per-message cleanup (06), attachment link repair, and normalization were all completed. Normalization is the transition from `derived` to records directly under the WG directory. It prepares the input for E-1 and corresponds to Step-6 in the document layer. The run results and 5/5 integrity checks follow below. As with 06, 08, and 09, the code is shared by WG under `scripts/tsg/RAN/email/common/phase-0/`, with separate outputs.

**A. Repair attachment links.** This prepares `derived` for parsing, like document-layer Step-5. Check it before normalization.

- The 7,465 attachment-link directories under `threads/` contained 63,405 broken links because they still pointed to the former directory structure. Removing those directories left the 12,387 thread-information files untouched. Rerunning `09_link_thread_attachments.py` under the new structure rebuilt 63,405 links. The repaired links now point at the same unit's `source`, for example `../../../source/attachments/…`.
- **Direct checks:** Zero broken links (`find -xtype l`). All 5 sampled links pointed to an actual file under `source`. The 653,111 original attachments stayed in place, and `total_links` in stage 09's JSON log rose from 0 to 63,405. The repair took place in `derived` without creating another layer.

**B. Normalize the corpus.** This corresponds to document-layer Step-6, preparation for the next phase. It transforms `derived` into `data/corpus/tsg/RAN/email/RAN1/`.

1. **Define thread units and deduplicate.** Inspect the 12,387 draft threads grouped solely by subject for excessive splitting or merging. Use time gaps, thread duration, the number of distinct `bracket_ids`, and the breadth of `archive_codes` to identify candidates for merging or splitting. Set thresholds from measured distributions. Define conservative deduplication before measuring it. The `round_num` field appeared in only 1.45% of messages and 0.61% of threads, ruling it out as the primary signal.
2. **Define the normalized schema from the observed data.** Fix the draft's 12 thread keys and 10 per-message keys as the input format for E-1 and E-2. Normalize the fields used to anchor to the document layer, including `bracket_ids` for meetings and agenda items and `spec_refs` for TSs and TRs.
3. **Distinguish participants.** All addresses were masked, so use a key based on the display name and a `normalized_name` candidate. Prefer to leave ambiguous identities separate and mark uncertainty. Do this in **E-0 normalization**, not E-1.
4. **Report masking and omissions.** Record masking, `fetch_status`, quote depth, and empty-body counts.

### Normalization — measured thread signals across RAN1

`measure_thread_signals.py` read the thread JSON, not message files, for all 12,387 draft threads. Results are recorded in `logs/tsg/RAN/email/audit/thread_signals_RAN1.json`. This was a read-only distribution measurement; thresholds were left open (§0.1).

- **Thread size:** 4,455 threads with one message (36.0%) and 3,973 with at least 11 (32.1%). Median 3, p90 48, p99 152, maximum 478. Total membership was 204,239 (204,235 messages plus four assignments for messages appearing in multiple threads).
- **Overmerging signals (7,932 threads with at least two messages):** The same subject was reused across different meetings or years and grouped in one thread.
  - `max_gap_days` (largest gap between consecutive messages): median 2.2, p90 6.1, **p95 9.35, p99 57.9, maximum 2200**.
  - `span_days` (entire thread duration): median 6.1, p90 13.8, **p95 19.8, p99 78.3, maximum 3492** (about 9.5 years).
  - Distinct `bracket_ids`: median 2, p99 17, maximum 86. Distinct `archive_codes`: median 1, p99 6, maximum 21.
  - **Sample of eight outliers, excluding names and bodies:** The largest `max_gap` values were all generic or recurring subjects reused across years, such as email tests, affiliation notices, status updates, or meeting transport. None in the sample formed a technical discussion thread.
- **Oversplitting signals:** Lowercase alphanumeric keys overlapped in 219 groups, giving 254 candidate threads for merging (2.1%). Subject-only grouping produced little oversplitting. Overmerging was the main issue.
- **`round_num`:** 2,969 of 204,236 messages (1.45%), in 76 of 12,387 threads (0.61%). This rules it out as the main threading signal despite the plan's initial expectation that it would be the principal reply-inference signal.
- **Duplicate candidates (conservative estimate):** 92 groups involving 335 messages were reposted across archives. The group key combines display name, normalized subject, and normalized-body hash. Despite its name, the report's `intra_archive_extra_dup_messages` value of 693 counted every message after the first within a group, regardless of archive. That included cross-archive reposts. After fixing the measurement tool, the current 12,412 draft threads had 693 extras in total (0.34%), including 585 within one archive and 108 across archives. Do not add 335 and 693 because that would double-count the 108 extra cross-archive entries.

**Four confirmed design decisions:** (i) Mark apparent overmerges without forcibly splitting them. The follow-up measurement showed that a change in the bracketed tag cannot occur under the existing grouping rule. Preserve all boundaries and add `overmerge_suspect` only to noise threads without technical discussion evidence, keeping the decision reversible. (ii) Deduplicate conservatively, only when normalized bodies match byte for byte. (iii) Use a normalized display-name identity key. Document the possibility of identical names in E-1 and avoid automatic identity merges or splits. (iv) Fix the minimal existing schema and make additive field changes only (MINOR).

### Normalization — remeasuring criteria for an overmerged thread

The proposed split under decision (i) required a large gap **and** a change in the bracketed tag. To investigate possible thresholds, run `derive_split_cutoff.py` and `characterize_overmerge.py` across the full set without selecting a threshold (§0.1). The read-only results were stored in `logs/tsg/RAN/email/audit/split_cutoff_derivation_RAN1.json` and `overmerge_characterization_RAN1.json`.

- **Finding 1: The bracketed meeting tag cannot change inside a thread.** Re-extracting a meeting ID from each message subject and comparing adjacent messages found **0 changes across 191,852 boundaries**. The `thread_key` includes the subject with its bracketed tag, so every message in a thread has the same tagged subject. The p90 of 6 distinct `bracket_ids` for a thread counts document IDs in bodies, not changes in subject-line meeting tags. A threshold anywhere from 7 to 365 days would split zero threads.
- **Finding 2: Generic, untagged subjects made up the actual overmerges.** The 7,932 threads with at least two messages included 6,708 with a meeting tag and 1,224 with a generic subject. Comparing meeting-tag presence with `max_gap` buckets found only 1 tagged thread with a gap of at least 90 days and 0 with at least 180 days. Among generic subjects, the long-gap buckets had 46 at 90 days or more, 22 at 180 days or more, and 11 at 365 days or more.
- **Finding 3: A direct read of generic-subject samples with gaps of at least 60 days found two kinds of thread.**
  - (a) **Unrelated announcements, social messages, and tests.** Categories included affiliation notices (1187 days, three people posting years apart), email tests (2200 and 1874 days), seasonal greetings (368 days), meeting transport (727 days), annual surveys (365 days), status updates, generic revised-TDoc notices (1447 and 902 days), reminders, and late contribution notices. Roughly 13–20 threads grouped unrelated events solely because the subject was generic. These were genuine overmerges that would be candidates for splitting.
  - (b) **Work on one output over an extended period.** Categories included a Rel-17 reduced-capability status report (24 messages), a Rel-17 NR sidelink status report (117 messages over 630 days), a Rel-18 positioning status report (14 messages across 7 archives), and a sounding-reference-signal switching work-form draft. Each tracked revisions to one artifact (SR or WF) across meetings before a release. The gaps represented time between meetings rather than topic changes. Keep these threads intact to preserve the discussion.

**Conclusion: Distinguish repeated generic subjects from specific artifacts.** Large gaps and missing meeting tags occur in both categories. An artifact-specific subject can include a Rel-NN, WI, SR, WF, or specification-number token. Keep threads for specific artifacts intact. At most 0.16% (about 20 threads) were unrelated generic noise that could be split safely. The adopted policy marks rather than splits even these cases, because marking is reversible and they have no technical discussion signal. The revised criterion was presented to the user for confirmation before applying it in the KG, because decision (i)'s original assumption about a changing tag was disproved (§0.8). Decisions (ii) through (iv) were unaffected.

### Normalization — results for `data/corpus/tsg/RAN/email/RAN1/` and its integrity checks

`10_normalize_threads.py --wg RAN1` produced three files under `data/corpus/tsg/RAN/email/RAN1/`. The run was deterministic, made zero LLM calls, and applied the four decisions above. Direct observations follow.

| Item | Value | Evidence or policy |
|---|---|---|
| Normalized threads | **12,387** (input = output, no changed boundaries) | (i) Preserve thread boundaries |
| Messages, input to output | **204,239 to 204,236** (3 duplicates removed) | (ii) For normalized bodies that match byte for byte, keep the first message in the thread |
| `overmerge_suspect` | **13** flagged threads (advisory only, boundaries unchanged) | (i) Mark generic noise only |
| Unmasked addresses | **0** (recheck 0, report 0) | Display-name identities only, 100% of addresses masked |
| Messages with empty bodies | **36** (0.018%, all recoverable) | Omissions report |
| Thread schema | 12 fixed keys, 7 extra keys, 10 per-message keys | (iv) Preserve a minimal fixed schema with additive fields (MINOR), `schema_version 1.0.0` |

- **Precision-first overmerge rule, advisory only:** Set `overmerge_suspect` when there is no bracketed meeting tag, the largest gap is at least 90 days, the thread spans at least two archives, and the subject contains no artifact marker. The measured threshold came from regular tagged threads: only one had a `max_gap` of at least 90 days, and none had a gap of at least 180 days. Artifact markers in the subject include `Rel-NN`, `R1x`, TS or TR numbers, `WF`, `SR`, `LS`, and `Draft`.
- **Direct sample review (§0.1):** All **13 flagged threads** were generic noise such as email tests, greetings, transport notices, affiliation changes, surveys, generic revision notices, late contributions, or generic offline-session notices. None tracked a specific output. **All 34 threads with large gaps left unflagged** had artifact markers, with examples covering release status reports, a work-form draft, and RAN status reporting. The Rel-17 NR sidelink status report example had 117 messages across 11 archives. In this sample there were zero artifact threads flagged in error and zero missed noise threads.
- **What changed (§2.2 and §0.8):** Normalization changed no boundaries, removed 3 duplicates, and added 13 advisory markers. The principal changes were normalized schemas and anchor fields, plus the report. It prepared existing draft threads for the next stage rather than replacing the thread model.

**Normalization integrity checks (100% PASS):** `verify_normalization.py --wg RAN1` is read-only. Its result was stored in `logs/tsg/RAN/email/audit/normalization_integrity_RAN1.json`.

| Check | Result | Measurement |
|---|---|---|
| C1 Message preservation | PASS | Total 204,236 = output 204,236 = input 204,239 minus 3 removed |
| C2 Preserve thread boundaries | PASS | Output 12,387 = derived 12,387 = manifest 12,387 |
| C3 Schema format | PASS | Zero violations across all 12,387 records (fixed and additional keys, types, and per-record deduplication accounting) |
| C4 Address-masking report | PASS | 0 exposures in the report and recheck; 36 empty bodies |
| C5 Attachment links | PASS | 0 broken links after repair |

All **5/5 checks passed** and fixed the E-1 KG input at `data/corpus/tsg/RAN/email/RAN1/threads.jsonl`. RAN2–5 ran the same `10_normalize_threads.py` and `verify_normalization.py` from the shared WG directory, once per unit. TSG_RAN has `source` and `derived` only and did not produce normalized `threads.jsonl` or `manifest.json`. Its plenary threads remain separate from RP-WID collection (§0.4).

---

## References

- [Email layer guide](../../README.md)
- [Overall plan](../../email_layer_plan.md)
- Ontology 101 methodology reference: ../../references/noy_mcguinness_ontology101_2001.pdf (historical reference in the development checkout, excluded from the source release at `docs/tsg/RAN/email/references/noy_mcguinness_ontology101_2001.pdf`).
- [Document-layer Phase-0, which this guide follows](../../../formal/RAN1/phase-0/README.md)

---

## Known limits

- **Address masking:** ETSI policy masks sender addresses while retaining the display name. This limits identity resolution.
- **Unreadable messages on the server:** For a small fraction with an unavailable detail page, recover the body from a quoted reply. `fetch_status: recovered_from_quote` is a value of `fetch_status`, not a separate field. See [the collection provenance note](../../collection/README.md) on recovering quoted bodies.
- **26 unrecovered technical documents:** These were removed from ETSI storage, and draft numbers could not be matched to 3GPP FTP documents. The discussion body remains available, but the attachment's CR text or tables are missing.
- **TSG_RAN has no `sig_hashes.json`:** The five other units have signature-hash lists. This is a difference in coverage to align when normalizing TSG_RAN, not a regression.
- **An entry in `derived/threads` is not necessarily a thread:** The thread unit was fixed during normalization. RAN1 has 12,387 normalized threads in this run.
- **Threads are inferred from subjects:** Original records do not include In-Reply-To or References headers. Keeping the drafted subject-based boundaries also preserves their errors. Verification covers deduplication, schema, masking, and markers, not whether every inferred boundary is correct.
- **`overmerge_suspect` is advisory:** The 13 flags do not change boundaries. E-1 can use the flags to reduce the weight of noise. Keeping the original boundaries makes that choice reversible.
- **Continued collection changes counts:** Later E-0 collection runs added messages and attachments to `source` and `derived` without regenerating `threads.jsonl`. Use **Count the current files** above to measure locally.
