# Email Layer E — RAN1 E-2 (vector database) design contract, S1

**English** · [한국어](../../../../../../../tsg/RAN/email/RAN1/phase-2/design-spec/email_vdb_specs.md)

> **Role.** This is the E-2 design and implementation contract for turning email bodies into vector database records. S3 embedding implementation, S4 CQ verification, and S5 run records follow it. See [email_layer_plan.md](../../../email_layer_plan.md) §4 for the E-2 stage and §6 for the hard-anchor dependency. The S0–S5 cycle is in [email_layer_process.md](../../../email_layer_process.md) §1. E-2 is the email counterpart to document-layer Phase-7/8/9 (TS, CR, and TR section indexing), with independent stage numbering.

---

## §0. Two design principles for E-2

**A — Separate collections at the same level.** The document layer chunks and embeds structured TS, CR, and TR bodies and loads them into Qdrant collections such as `ran1_ts_sections`, `ran1_cr_chunks`, `ran1_tr_sections`, and `ran1_tdoc_chunks`. E-2 uses the same building blocks to embed unstructured email text, loading its own `ran1_email_chunks` collection. This keeps the two vector layers separate, as with the two ontologies.

**B — Comparable embedding spaces across the layers.** E-5 uses email and document chunks when connecting deliberation context to normative text. To compare vector similarity, use the same embedding model, configuration, and dimensions. The original E-2 design also took shared chunking settings from the measured D corpus. The table distinguishes those design measurements from today's settings where they differ.

| Dimension | D design reference or current setting | E-2 setting | Rationale |
|---|---|---|---|
| Embedding model | Local `BAAI/bge-m3` | Same | Compare cosine scores in the same embedding space. `scripts/common/common/embedding_registry.py` declares the model by collection. |
| Vector dimensions | 1024 | Same | Determined by the model. |
| Distance | Cosine | Same | `scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py` (`Distance.COSINE`). |
| Chunker | `scripts/common/common/chunker.py`, `split_giant_section_v2` | Reuse the shared chunker | Consistent chunking approach. |
| Token count | `bge-m3` tokenizer | Same, via the chunker | chunker.py `count_tokens`. |
| SPLIT_THRESHOLD | 10,000 tokens | Same declaration | chunker.py `SPLIT_THRESHOLD`. |
| SPLIT_TARGET | 2,000 tokens | Same | chunker.py `SPLIT_TARGET`. |
| SPLIT_OVERLAP | 100 tokens | Same | chunker.py `SPLIT_OVERLAP`. |
| HARD_MAX | 7,500 tokens for the D build used in the original comparison; the current RAN1 TS parser imports the shared 6,500-token default | 7,500 | E-2 explicitly supplies its own observed-design limit to the chunker. |
| point_id | `int(md5(chunkId)[:16],16)` | Same | Qdrant loader L281–284. |

- E-2 explicitly retains its 7,500-token design limit and does not use the shared 6,500-token default. This preserves the behavior chosen from the D corpus measured at the time. It does not mean all current D loaders use the same maximum. Compare current loader settings before making assumptions about compatible chunk lengths.
- These settings are supported by the original D measurements (§0.1), not ad hoc E-2 thresholds. §3 derives E-2's own choice of chunking unit from email-specific measurements.

---

## §1. Scope and outputs

**In scope:** Chunk and embed the email message body (`body_original`) and load it into `ran1_email_chunks` in Qdrant. Each chunk payload holds KG references (chunkId, messageId, threadKey, and senderKey) and D-anchor signals (specAnchors, meetingAnchors, and bracketIds).

**Handled outside E-2:**

- E-3 uses the vectors to create hard anchors from implicit citations, with state=candidate and relevance<1.0.
- E-4 owns anchor health, score derivation, and state-transition thresholds.
- E-6 characterization and E-7 discovery can use the body vectors in subsequent stages.
- E-2 preserves `body_original` while chunking. Rewriting, summarization, translation, and synthesis are outside its contract (§0.5).

| Output | Location |
|---|---|
| Qdrant collection | `ran1_email_chunks`, instance :6333 |
| Embedder script | `scripts/tsg/RAN/email/RAN1/phase-2/qdrant/01_load_email_chunks.py` (§4.2 header) |
| CQ dataset | `logs/tsg/RAN/email/RAN1/phase-2/cq_test_dataset.json` |
| CQ results | `logs/tsg/RAN/email/RAN1/phase-2/cq_vdb_results.json` |
| Run logs and measurements | Local run records for each PC, WG, and stage |

---

## §2. Input contract from E-0

Stream `data/corpus/tsg/RAN/email/RAN1/threads.jsonl` (542 MB in the recorded build) rather than loading the entire file. The frozen `manifest.json` defines the schema and policy. E-2 consumes this contract read-only.

The text comes from `body_original` with quotations removed, and `body_original_len` records its precomputed length. Message keys are `index, msg_id, archive_code, date_str, date_parsed, sender_raw, subject, round_num, body_original, body_original_len`. Thread keys supplying anchor signals include `thread_key, subject, ..., bracket_ids, spec_refs, meeting_anchors, spec_anchors, participant_keys, total_messages, earliest_date, latest_date`.

The full S0 measurement below informed the chunking unit in §3.

| Item | Measurement |
|---|---|
| Threads | 12,387 |
| Messages | 204,236 |
| Messages with empty bodies | 36 (0.0176%); **0 chunks** for these (§3.4) |
| Round coverage | round_num present in 2,969 (1.5%), absent in 201,267 (98.5%) |
| Body text characters | 441,558,673 (estimated ~110M tokens) |
| Message length distribution (characters) | p10=136, p25=263, p50=486, p75=1,110, p90=2,477, p95=4,617, p99=43,286, max=424,649 |
| More than 30,000 characters | 5,899 (2.9%) |
| More than 16,000 characters | 6,131 (3.0%) |
| Thread body size (characters) | p50=1,952, p90=94,867, p95=184,884, p99=514,157, max=4,073,909 |
| Thread size (messages) | One: 36.0%; 2–10: 32.0%; 11–50: 22.5%; 51+: 9.5%; max=478 |

---

## §3. Chunking rules derived from email data

### §3.1 Message as the chunking unit

| Candidate unit | Measurement | Decision |
|---|---|---|
| **Round** | round_num is missing in 98.5% (201,267/204,236). | Rejected. Most messages have no round label. |
| **Thread** | Thread body p90=94,867 and max=4,073,909 characters. Many exceed the single-embedding limit of 8,192 tokens. | Rejected. Splitting whole threads into multiple chunks would obscure deliberation boundaries. |
| **Message** | A message is one contribution to the deliberation. Length p50=486 and p90=2,477 characters, so most messages fit one chunk. | Chosen. |

A message represents one participant's contribution, such as a proposal, objection, or agreement. It is a useful unit for reasoning about why and how a decision was reached. Chunking by message preserves that boundary and lets each chunk retain the sender, date, and round metadata. The S0 distribution suggested 97% or more would fit in one chunk. Measure the actual fraction in S3 and S4.

### §3.2 Mapping a message to chunks with the shared chunker

Chunk `body_original` from each nonempty message with the shared chunker and the configured parameters.

```
from common.chunker import split_giant_section_v2
chunks = split_giant_section_v2([body_original], target=2000, overlap=100, hard_max=7500)
```

- The input is `[body_original]`, a one-item list. The chunker can split further by paragraphs, lines, and characters.
- This call treats the body as one paragraph initially. If it is at most `HARD_MAX(7,500)`, retain a single chunk. Otherwise, split paragraphs and regroup with a target of 2,000 tokens and overlap of 100 tokens.
- The shared chunker declares `SPLIT_THRESHOLD(10,000)`, but this function actually splits when the input exceeds `hard_max`. The loader checks the final token count with `enforce_hard_max`.
- **MIN_CHUNK_TOKENS(50) is a warning threshold only.** Short contributions, for example an explicit statement of support, still constitute deliberation and are not dropped (§0.5).

### §3.3 Predicted chunk volume at S0

- Before tokenizer measurements, the conservative estimate assumed about 4 characters per token for email prose, or about 40,000 characters for 10,000 tokens.
- Only 5,899 messages (2.9%) had more than 30,000 characters and were counted as likely candidates for splitting. Actual splitting depends on S3 tokenizer measurements.
- The expected count was roughly the number of messages plus a small set of extra chunks from long messages, about 204,200 to 210,000 total. S4 measures the actual count.
- These were character-based S0 estimates. Measure the actual split count and single-chunk fraction after S3 with `hard_max=7,500`, and record them in S5.

### §3.4 Empty bodies

Messages with `body_original_len == 0` produce no chunks. The 36 such messages (0.0176%) keep their EmailMessage nodes in the KG so the structure stays intact. Treat the absence of vectors as intentional. S4 expects `204,236 - 36 = 204,200` messages with chunk coverage in this run (§8).

---

## §4. Qdrant collection contract

| Property | Value | Basis |
|---|---|---|
| Collection | `ran1_email_chunks` | Naming rule `ran1_*_chunks` and plan §6 |
| Vector dimensions | 1024 | `BAAI/bge-m3` |
| Distance | Cosine | D alignment (§0B) |
| point_id | `int(md5(chunkId).hexdigest()[:16], 16)` | Same as D's `generate_point_id` |
| Instance | localhost:6333 (one instance with WG-specific prefixes) | `infra_ports` and `project_qdrant_strategy` |
| Upsert | Deterministic point_id, so reruns overwrite the same points | Same as D |

- Every loading mode validates inputs and confirms it will produce at least one chunk before opening a collection. Reject inputs with all empty bodies or all-empty chunk outputs before changing an existing collection. If other messages have valid chunks, remove obsolete chunks belonging to a parent with a newly empty body. `--estimate` reports volume even when the number of chunks is zero.
- Default runs upsert into the existing collection. With matching vector settings, `--recreate` writes into the existing collection and clears leftover points after loading the complete input. With different vector settings, load into a side collection and then replace. If a run with matching settings stops partway through, completed upserts and per-parent cleanup remain in place. Follow §10 before recreating collections.

---

## §5. chunkId and payload schema for KG-to-VDB foreign keys

### §5.1 chunkId and reverse lookup

```
EmailMessage.id = sha1(threadKey)[:16] + "#" + sha1(msg_id)[:12]   # Stable key assigned by the E-1 loader
chunkId         = EmailMessage.id + "#" + str(chunkIndex)          # Appended by E-2
                = sha1(threadKey)[:16] + "#" + sha1(msg_id)[:12] + "#" + chunkIndex
```

- **Reverse lookup:** `chunkId.rsplit("#", 1)[0]` equals `EmailMessage.id` and identifies the KG EmailMessage node. S4 uses this invariant to verify every chunk maps to a real message.
- chunkIndex is zero-based. A single-chunk message has `#0`.
- Only `message_key` and `chunk_key` in `scripts/tsg/RAN/email/common/phase-0/message_identity.py` generate these keys. Both the Phase-1 graph loader and Phase-2 Qdrant loader use those helpers.
- msg_id is the original identifier assigned by the ETSI archive, the same string stored in `EmailMessage.messageId`. It is scoped with the thread key because it may not be globally unique. The loader stops when msg_id is empty or duplicate keys exist within an input.
- A message's sort position within the thread (index) is excluded from its identity. When ties reorder or a new message is added, that position can belong to a different message. Keep position only in `messageIndex`, on the graph node and in the payload.

### §5.2 Payload schema

Denormalize these fields onto each chunk. Qdrant filters at the point level, just as it does for D chunks.

| Field | Type | Source | Purpose |
|---|---|---|---|
| `chunkId` | str | §5.1 | Point ID and reverse lookup |
| `messageId` | str | `EmailMessage.id` (via `rsplit`) | Foreign key to KG EmailMessage |
| `messageIndex` | int | Message `index` | Display order in thread, not identity (§5.1) |
| `threadKey` | str | Thread `thread_key` | Foreign key to KG EmailThread |
| `senderKey` | str | `participant_key(sender_raw)` | Foreign key to KG Delegate (=delegateId) |
| `archiveCode` | str | Message `archive_code` | Trace back to the archive |
| `sentDate` | str (ISO) | Message `date_parsed` | Date filtering and sorting (§5.1, descending) |
| `roundNum` | int\|null | Message `round_num` | Filter by round (present in only 1.5%) |
| `subject` | str | Message `subject` | Display and topic filtering |
| `chunkIndex` | int | §5.1 | Chunk order in a message |
| `totalChunks` | int | Chunker output | Total chunks for the message |
| `textSha256` | str | `sha256(text)` | Compare text for vector reuse with `--resume` |
| `text` | str | Chunk body | Display search results and supply E-5 context |
| `tokenCount` | int | `count_tokens` (bge-m3 tokenizer) | Audit size against HARD_MAX |
| `specAnchors` | list[str] | Thread `spec_anchors` | D Spec anchor signal for E-3/E-5 filters |
| `meetingAnchors` | list[str] | Thread `meeting_anchors` | Meeting anchor signal |
| `bracketIds` | list[str] | Thread `bracket_ids` | Filter on tags such as `[RAN1#90bis]` |

- `senderKey` uses exactly the same E-1 `participant_key` code for lowercase and whitespace normalization. This shares the identity with Delegate.delegateId. Continue to observe E-0's documented limits for identical display names.
- `specAnchors`, `meetingAnchors`, and `bracketIds` copy thread-level signals onto all chunks from that thread. This is analogous to adding a specNumber to a D section chunk. E-3 hard-anchor discovery and E-5 filters use them.

---

## §6. Embedding rules

- Use local `BAAI/bge-m3` (1024 dimensions), with GPU in the recorded host setup. E-2 uses this one encoder and follows §1.2's local-only requirement.
- Batch 128 texts per call (`BATCH`), with GPU micro-batches of 4 (`ENCODE_BATCH`). Convert the vector batch to PointStruct records.
- Treat embedding exceptions, incorrect vector counts, and missing vectors (None) as run errors. Check count and completeness before writing each batch. See §4 for the persistence of previously written batches on failure.
- **Idempotence:** Deterministic point_id causes reruns to overwrite the same points. If a thread's chunks change, remove obsolete IDs for that thread after loading it (`prune_parents`). Delete points for a thread absent from the input only with `--prune-absent`. With `--resume`, look up each point_id and compare the text hash (`textSha256`, computing it from stored `text` if absent). Re-embed if the point is missing or the text changed. For changed payload with identical text, update only the payload using the stored vector. If both match, skip the point.
- **Streaming:** Read one thread per line in threads.jsonl through E-1's `stream_threads` rather than loading the 542 MB input at once.

---

## §7. Processing sequence for S3

```
1. Validate input, message identity, body format, and nonempty chunk output.
   Prepare the local encoder and choose the Qdrant destination.
2. Stream one thread per line from threads.jsonl:
   for thread in stream:
     anchors = (thread.spec_anchors, thread.meeting_anchors, thread.bracket_ids)
     for msg in thread.messages:
       if body_original_len == 0: continue            # Skip an empty body (§3.4)
       chunks = split_giant_section_v2([body_original], target=2000, overlap=100, hard_max=7500)
       for i, ck in enumerate(chunks):
         chunkId = f"{msgId}#{i}"; payload=(§5.2); queue the batch
3. With --resume, compare identity, text hash, and payload. Embed needed batches,
   check vector count and completeness, and upsert.
4. Remove obsolete chunks of completed threads. With --prune-absent,
   remove points not represented in the complete input.
5. With --recreate, perform final cleanup or replacement after the full load.
6. Write ##METRICS## (threads/messages_chunked/empty_skipped/chunks/points/time).
```

- Mark implementation references with `# Spec §X.Y` comments (see §3.1).
- Keep input formats and decisions specific to each WG at its entry point. Reuse the shared engine for identical input/output contracts, and check normal and negative cases across all WGs after changes.

---

## §8. S4 full KG-to-VDB reconciliation

| Agreement check | Expected value | Method |
|---|---|---|
| Chunk coverage | distinct `messageId` in Qdrant == **204,200** (204,236 − 36 empty bodies) | Compare distinct messageId from Qdrant scroll with KG count |
| Chunks at least equal to messages | Total points ≥ 204,200 (long messages can produce extra chunks) | Qdrant count |
| Message foreign key | Each chunk's messageId refers to an existing KG EmailMessage | Join sample or full set and require zero orphans |
| senderKey integrity | Each chunk's senderKey refers to a KG Delegate | Join and require zero orphans |
| HARD_MAX | Every tokenCount ≤ 7,500 | Maximum from payload aggregation |
| Point count | Qdrant point count equals emitted chunk count | Compare loader METRICS with Qdrant count |

Record the 36 intentionally unrepresented empty bodies and the reason in S5 (§2.2).

---

## §9. CQ verification gate before E-3

Use self-judging CQs with `actual`, `expected`, and `pass` columns from each query, following the E-1 runner. Check Qdrant vectors against the Neo4j KG. CQ7 checks containment in the direction listed below, with an empty-body exception.

1. Chunk coverage equals the count of messages with nonempty bodies.
2. Each chunk's messageId refers to a KG EmailMessage, with zero orphans.
3. Each chunk's senderKey refers to a KG Delegate, with zero orphans.
4. The Qdrant point count equals the emitted chunk count, with no loss.
5. Each chunk's tokenCount is at most HARD_MAX(7,500).
6. Vector dimensions are 1024 and the distance is Cosine, consistent with D.
7. For each thread, all KG ANCHORS targets `Spec.specNumber` are contained in the union of `specAnchors` across its chunk payloads. Re-stream the original `threads.jsonl` to identify and exclude threads whose messages all have empty bodies. Missing targets remain a failure whenever a thread has a nonempty message.
8. Measure the fraction of single-chunk messages (check the 97% or more prediction). This is a recorded observation.

- **Gate:** Exit 1 if any blocking item fails and do not begin E-3. Establish each PASS with a result file (§3.5). Results go to `logs/tsg/RAN/email/RAN1/phase-2/cq_vdb_results.json`.
- CQ7 checks that each KG anchor target for a thread with text appears in the union of that thread's chunk `specAnchors`.
- `restream_empty_and_total()` and the CQ7 branch in `scripts/tsg/RAN/email/RAN1/phase-2/validation/01_validate_email_vdb_cq.py` establish the empty-body exception.

---

## §10. Confirmation before execution

- **Embedding size:** About 204,200 message embeddings with local `BAAI/bge-m3` in this build. Local compute is the constraint rather than an API cost. Report the scale and expected duration before the first large embedding job (§3.6).
- **Full `text` payload:** Around 441M characters of text are stored in Qdrant, equivalent to retaining section text for D. Record the disk tradeoff in S5. The default retains text for result display and E-5 enrichment.
- **Collection recreation:** If the existing same-name collection has incompatible vector settings, follow the §3.6 re-embedding checklist and confirm with the user first.

Chunking units and parameters, payload fields, and the foreign-key contract already follow the measured data and D alignment. Apply them as designed rather than deferring routine implementation choices (see §feedback_no_artificial_user_decision).
