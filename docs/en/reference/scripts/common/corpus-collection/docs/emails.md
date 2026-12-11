# Collect 3GPP mailing lists across working groups

**English** · [한국어](../../../../../../../scripts/common/corpus-collection/docs/emails.md)

## Overview

Collect email archives for 3GPP RAN1–5 and the TSG_RAN plenary from ETSI LISTSERV (https://list.etsi.org). The scope starts with Rel-15, when NR (New Radio, part of 5G) standardization discussions began.

Paths such as `src/`, `data/`, and `logs/` and shell commands are relative to `scripts/common/corpus-collection/` in SPECTRA. Run the commands from that directory. For first installation and scope selection, see the [installation guide](../../../../../common/process/internal_install_guide.md).

Engineers in the working groups use mailing lists to discuss technical proposals, review Change Requests (CRs), and share Liaison Statements (LSs). The archives document discussions and decision-making context that complement the specifications.

---

## Collection scope

### Mailing lists

`WG_LIST_NAMES` in `src/scripts/emails/common.py` is the canonical mapping.

| Group | List name pattern | Coverage |
|------|-------------------|----------|
| RAN WG | `3GPP_TSG_RAN_WG{1..5}` | RAN1–RAN5 |
| Plenary | `3GPP_TSG_RAN` | TSG_RAN |

URL: `https://list.etsi.org/scripts/wa.exe?A0={LIST_NAME}`

### NR starting point

`NR_START_ARCHIVES` in the shared `scripts/common/common/email_message_index.py` defines the starting archive code. `02_crawl_messages.py` reads that mapping.

- **Plenary (TSG_RAN):** `1603A` (March 2016), when the NR Study Item started. This matches the Rule 1 cutoff.
- **RAN1–5:** The reasons below come from historical archive sampling. Use them as context for, not as a substitute for, the current code configuration.

| WG | Starting archive code | Starting month | Historical evidence |
|------|-----------------------|----------------|---------------------|
| RAN1 | `1604A` | April 2016 | First handling of a 5G channel-modeling LS at RAN1#84bis. From May 2016, 99% of messages were NR-related. |
| RAN2 | `1605A` | May 2016 | RAN2#93bis started discussing the NR TR outline. The earlier sample had no NR emails. |
| RAN3 | `1606A` | June 2016 | A RAN#72 status report provided the first NR mention. TR 38.801 discussions began in September 2016. |
| RAN4 | `1612A` | December 2016 | RAN4 NR ad hoc meeting announcements appeared. From April 2017, at least a third of traffic was NR-related. |
| RAN5 | `1709A` | September 2017 | The first 5G/NR Work Item appeared after RAN5#76. NR conformance testing activity picked up in March 2018. |

---

## Collection pipeline

### Step 1. Collect the archive list (`01_crawl_archives.py`)

Parse the A0 page for all archive codes.

- **Input:** ETSI LISTSERV A0 URL.
- **Output:** `archives.jsonl`. The number of entries varies by WG and collection date.

```bash
python3 src/scripts/emails/01_crawl_archives.py --wg ALL
```

### Step 2. Collect the message index (`02_crawl_messages.py`)

Parse each archive's A1 page for message IDs, subjects, senders, and dates. `NR_START_ARCHIVES` filters entries to those at or after NR's start.

- **Input:** `archives.jsonl`
- **Output:** `message_index.jsonl`
- **Settings:** 10 workers, 0.5 seconds per request.

```bash
python3 src/scripts/emails/02_crawl_messages.py --wg ALL
```

### Step 3. Collect message details and bodies (`03_crawl_message_detail.py`)

Read message_index.jsonl, then fetch the A2 details and A3 body for each message in sequence.

- **Input:** `message_index.jsonl`
- **Output:** `messages/{archive_code}/{msg_id}.json`
- **Settings:** Token bucket (6.7 requests/second, burst 10), 15 workers.
- **Body extraction:** LISTSERV wraps the A3 text response in HTML. Extract the text from the `<pre>` tag.

The body A3 response is HTML. Do not apply transfer decoding again simply because the URL has `E=base64` or `E=quoted-printable`. Follow the current collector's `decode_body()` by applying the response's character encoding and extracting the body from `<pre>` or `<body>`. If characters remain corrupted, compare the extracted body with the response.

- **Body priority:** text/plain > iframe > text/html.
- **Resume:** Determine pending work from saved file state. Fetch corrupt or unknown files again. Use `--retry-failed` to retry records explicitly marked as collection failures.

```bash
# Check access using one message from one WG.
python3 src/scripts/emails/03_crawl_message_detail.py --wg RAN1 --workers 1 --limit 1
```

### Step 3-1. Retry failures (`retry_until_done.sh`)

Retry failed RAN1–5 messages in WG order. Each WG uses parallel message workers. Wait 60 seconds between rounds, with up to 30 rounds. For a small check on just one working group, run the Step 3 CLI directly.

```bash
bash src/scripts/emails/retry_until_done.sh
```

### Step 4. Verify (`04_verify.py`)

Compare archive, index, and file counts, and generate a yearly coverage report.

```bash
python3 src/scripts/emails/04_verify.py --wg ALL
```

### Run the full pipeline (`run_pipeline.py`)

Run Steps 1–4 in order: list, index, details, and verification. Use tools 06–09 below for attachments, cleanup, and threading.

```bash
python3 src/scripts/emails/run_pipeline.py --wg RAN1 --start-archive 1604A
```

For a small check, add `--test --workers2 1 --workers3 1`. Step 1 fetches the archive list. Step 2 is limited to one archive and Step 3 to one message. The full message listing for that archive is still queried. The one-message limit applies to message body collection. Measure time and throughput with your chosen data and environment.

To add new issues, refresh the archive list with `01_crawl_archives.py --wg RAN1 --force`. Then run `02b_refresh_message_index.py --wg RAN1 --recent 2` to refresh messages in existing recent archives. Run 03, 06, 07, 08, and 09 in order. Also include new archives that fall outside `--recent`. For scheduled runs, see [the operations guide](cleanup-guide.md) §9.

---

## Collection results

The [current collection scope and verification guide](cleanup-guide.md) is the canonical reference for historical counts and observation dates for WG messages and attachments. See [current collection and verification procedures](cleanup-guide.md) for collection history. The processing and verification tables below also describe earlier runs.

Cases observed during collection:

- **Duplicate index entries:** message_index.jsonl can list the same msg_id more than once. Save one file per unique msg_id.
- **Quote recovery:** For `RAN2 | b9ba76b1.2508A`, direct collection failed. The message body was recovered from a quotation in reply `377f00c1.2508A` and marked `fetch_status: recovered_from_quote`.

---

## Download attachments (07_download_attachments.py)

### Overview

Download non-text attachments (images, documents, ZIP archives, etc.) from the A3 URLs in the message's `parts` field. These A3 URLs return binary or image data directly without an HTML wrapper.

### Collection results

For the historical attachment totals and dates, see [current collection scope and verification](cleanup-guide.md).

### Validate error responses

ETSI LISTSERV can return an HTML error with HTTP 200 OK. The attachment downloader checks the response body to detect these errors and retry.

Errors include:

- `Error during command authentication`: LISTSERV internal communications error.
- `Error - invalid parameter`: Failed to parse URL parameters.
- `Error: No output produced` (errno: 2): Spool file deleted.

### Failure analysis (301 total for RAN2–5)

| Type | Count | Description |
|------|-------|-------------|
| Multipart container | 102 | MIME containers, not downloadable files |
| ATTxxxxx (generated) | 132 | Files made by LISTSERV when separating inline parts. Spool copies have been removed. |
| Signature image | 26 | Server-side spool files removed |
| smime.p7s | 6 | Digital signatures with server errors |
| **Technical document** | **33** | See unrecovered technical documents below. |
| **Total of listed categories** | **299** | The difference of two from the recorded total of 301 warrants checking classification and counting inputs. |

The historical total was 301. These categories sum to 299. Identify the other two from the original count before classifying them.

### Technical documents recovered from 3GPP FTP (7)

For attachments unavailable from ETSI but with known TDoc numbers, the earlier recovery searched 3GPP FTP.

| TDoc | WG | Source |
|------|----|--------|
| RP-230293 | RAN2, RAN3 | 3GPP FTP TSGR_99/Docs/ |
| R4-1711571 | RAN4 | 3GPP FTP TSGR4_84bis/Docs/ |
| R4-1714393 | RAN4 | 3GPP FTP TSGR4_85/Docs/ |
| R4-2220485 | RAN4 | 3GPP FTP TSGR4_105/Docs/ |
| RP-231718 | RAN4 | 3GPP FTP TSGR_101/Docs/ |
| TR 36.788 v1.0.0 | RAN4 | 3GPP Specs archive 36_series/ |

### Unrecovered technical documents (26)

ETSI LISTSERV deleted the spool files, and draft identifiers such as `R2-170xxxx` cannot be mapped to 3GPP FTP. Most were working drafts discussed by email between 2017 and 2024.

**Recovery methods previously attempted:**

1. Try direct, session-based, and alternate A3 URLs. They returned errno:2 (deleted spool files).
2. Extract the A3 link again from A2. The error persisted.
3. Check 3GPP FTP Docs/Email_Discussions/Inbox folders. Draft xxxx identifiers lacked mappings or requests returned 403.
4. Search the Wayback Machine. No cache was available.
5. Look for the final TDoc number in email threads. None was found.

These attempts did not restore the remaining attachments. Other possible avenues include:

- Ask ETSI administrators about restoring LISTSERV backups.
- Ask 3GPP MCC whether it archives attachments from email discussions.
- Request a copy from an organization that authored the document, such as Intel or Nokia.

**Note:** The original email bodies retain the discussion and agreement context for these 26 items. The missing attachments contain the exact CR text or tables.

---

## Strip quoted material (06_strip_quotes.py)

### Overview

Remove earlier messages copied into replies and disclaimer text to isolate what the sender wrote. This is a preprocessing step for ontology conversion.

- Keep `data_raw` unchanged and save processed results under `data_processed`.
- Add `body_original`, containing the cleaned text, to each message JSON.
- Keep `body_plain`, the full original body, for comparison.

### Quote boundary patterns

| Language | Pattern | Share (RAN1) |
|----------|---------|--------------|
| English | `From:` with `Sent:/Date:/To:` (up to a five-line gap) | 89.2% |
| English | `On ... wrote:` | 3.9% |
| English | `--- Original Message ---` | 0.8% |
| Chinese | `发件人:` / `原始邮件` | 0.8% |
| French | `De:` with `Envoyé/Objet` | 0.1% |
| Japanese | `送信者:` / `差出人:` | Detected |
| German | `Von:` with `Gesendet/Betreff` | Detected |
| Korean | `보낸 사람:` | Detected |
| Spanish | `De:` with `Enviado/Asunto` | [Additions and reprocessing — current collection and verification procedures](cleanup-guide.md) |
| Italian | `Da:` with `Inviato/Oggetto` | See the same additions and reprocessing record. |
| `>` prefix | Three or more consecutive lines | 0.3% |

### Cleanup results

| WG | Processed | Quotes removed | Original size | Cleaned size | Reduction | Errors |
|----|-----------|----------------|---------------|--------------|-----------|--------|
| RAN1 | 173,973 | 159,384 (91.6%) | 3,950MB | 159MB | 96.0% | 0 |
| RAN2 | 93,768 | 79,447 (84.7%) | 935MB | 75MB | 92.0% | 0 |
| RAN3 | 42,273 | 35,067 (83.0%) | 345MB | 27MB | 92.3% | 0 |
| RAN4 | 112,134 | 95,893 (85.5%) | 893MB | 69MB | 92.3% | 0 |
| RAN5 | 9,150 | 4,353 (47.6%) | 32MB | 11MB | 66.7% | 0 |

### Verification results

| Check | RAN1 | RAN2–5 |
|------|------|--------|
| Zero characters in cleaned text (no original contribution in the message) | 86 (0.05%) | 72 |
| Lost decision keywords | **0** | **0** (12 false alarms) |
| Information lost to incorrect quote boundary | **0** (10,000 samples) | **0** (5,000 samples per WG) |

### Design principles

- **Keep uncertain text.** If a quote boundary cannot be found, retain the whole body. Redundancy is preferable to information loss.
- **Keep signatures.** Technical content can follow `Thanks` or `BR,`, as in 1.6% of cases.
- **Strip disclaimers.** Only remove legal boilerplate such as `This email is confidential...`.

---

### Why message volume grew

During COVID-19 (2020–2022), meetings moved from in-person sessions to email, increasing traffic substantially. A suffix such as `_1` in `2108D_1` indicates a split archive in a busy week.

---

## ETSI LISTSERV URL structure

```
A0: Archive list
  https://list.etsi.org/scripts/wa.exe?A0=3GPP_TSG_RAN_WG1

A1: Message list for one archive
  https://list.etsi.org/scripts/wa.exe?A1=ind{ARCHIVE_CODE}&L=3GPP_TSG_RAN_WG1

A2: Message details (headers and metadata)
  https://list.etsi.org/scripts/wa.exe?A2=3GPP_TSG_RAN_WG1;{MSG_ID}&S=

A3: Message body or attachment (MIME part)
  https://list.etsi.org/scripts/wa.exe?A3=...
```

### Archive code format

```
YYMM[A-E]
  YY  = Two-digit year, e.g. 16 = 2016
  MM  = Two-digit month, e.g. 04 = April
  A-E = Week in the month, A=1, B=2, ..., E=5

Examples: 1604A = First week of April 2016
          2603D = Fourth week of March 2026
          2108D_1 = Fourth week of August 2021 (split archive)
```

---

## Data layout

```
data/data_raw/emails/tsg_ran/
├── RAN1/
│   ├── archives.jsonl         # Complete archive list
│   ├── message_index.jsonl    # Message index from the start of NR
│   ├── messages/
│   │   └── {YYMM}{A-E}/       # Directory per archive code
│   │       └── {msg_id}.json  # Message details and body
│   └── attachments/
│       └── {YYMM}{A-E}/       # Directory per archive code
│           └── {msg_id}/      # Directory per message
│               └── {filename} # Attachment such as an image or document
├── RAN2/ ~ RAN5/ (same layout)

data/data_processed/emails/tsg_ran/
├── RAN1/ ~ RAN5/
│   └── messages/
│       └── {YYMM}{A-E}/
│           └── {msg_id}.json  # Cleaned message with body_original

logs/emails/tsg_ran/
└── RAN1/ ~ RAN5/
    ├── 03_details.log
    ├── retry.log
    └── failed_messages.jsonl
```

The example shows RAN WGs. Plenary files use `plenary/TSG_RAN` in place of `tsg_ran/{RAN1..5}`.

### Message JSON schema

These synthetic values illustrate the schema.

```json
{
  "wg": "RAN1",
  "archive_code": "1604A",
  "msg_id": "feed0001.1604A",
  "subject": "[Example meeting] Review of a technical liaison",
  "sender_raw": "John Doe <[log in to unmask]>",
  "date_str": "Mon, 4 Apr 2016 10:00:00 +0000",
  "to_raw": "[log in to unmask]",
  "cc_raw": null,
  "reply_to_raw": null,
  "content_type": "multipart/mixed",
  "parts": [
    {"mime_type": "text/plain", "size_kb": 5.0, "encoding": "base64", "url": "https://..."}
  ],
  "body_plain": "Dear all, ...",
  "body_type": "text/plain",
  "body_fetch_url": "https://...",
  "detail_url": "https://...",
  "crawled_at": "2026-03-28T14:00:00",
  "fetch_status": "ok"
}
```

**fetch_status values**

- `ok`: Details and body fetched.
- `detail_failed`: A2 details fetch failed.
- `body_failed`: Details fetched but A3 body fetch failed.
- `no_body_url`: Message has no body URL, such as one with attachments only.
- `recovered_from_quote`: Historical manual recovery from a quotation. Preserve separately from automatic collector status. See Quote recovery below.

---

## Scripts

| File | Purpose |
|------|---------|
| `common.py` | Shared constants (WG_LIST_NAMES, HEADERS, WORKSPACE_ROOT, BASE_URL) |
| `01_crawl_archives.py` | Collect archive lists from A0. |
| `02_crawl_messages.py` | Collect message indexes from A1 with NR filtering. |
| `02b_refresh_message_index.py` | Refresh message lists for recent and new archives. |
| `03_crawl_message_detail.py` | Collect details and bodies from A2 and A3 with token-bucket rate limiting. |
| `04_verify.py` | Verify collection results. |
| `run_pipeline.py` | Coordinate the collection pipeline. |
| `06_strip_quotes.py` | Remove quotations and disclaimers to extract the text originally written, with multilingual quote headers. |
| `07_download_attachments.py` | Download attachments and validate error responses. |
| `08_build_threads.py` | Group cleaned messages into threads by subject and time. |
| `09_link_thread_attachments.py` | Link attachments by thread. |
| `retry_until_done.sh` | Retry failed messages for up to 30 rounds. |
| `retry_attachments.sh` | Retry failed attachments. |

---

## Rate limiting

### Token bucket settings and historical throughput

The original rate limiter held a global lock while sleeping, so 15 workers effectively ran serially. The token bucket lets workers issue requests in parallel.

| Item | Before | After |
|------|--------|-------|
| Method | Global Lock + sleep(0.3) | Token Bucket (6.7 req/s, burst=10) |
| Observed throughput | ~110 msg/min/WG | ~500 msg/min/WG |
| Parallelism | Serialized by the lock | 15 workers in parallel |

### HTTP error handling

- **429 Too Many Requests:** Wait 60 seconds and retry.
- **503 Service Unavailable:** Wait 30 seconds × attempt and retry (up to three times).
- **ConnectionError:** Retry with exponential backoff (2^attempt seconds).

---

## Operational notes

- **TLS certificates:** Keep HTTPS certificate verification enabled. If your environment needs a company CA, point `REQUESTS_CA_BUNDLE` or `CURL_CA_BUNDLE` at the trusted PEM.
- **Redacted email addresses:** ETSI LISTSERV stores `[log in to unmask]` in `sender_raw`. You cannot collect the actual address without logging in.
- **Resume:** Check saved state to decide what to collect. Retry corrupt or unknown state records and use `--retry-failed` for collection failures.
- **Temporary throttling:** ETSI can temporarily block excessive requests. Earlier blocks cleared after a few to several dozen minutes. Wait 60 seconds between retry rounds.
- **Unfetchable body:** When a message repeatedly fails, check its collection state and the response symptom. If recovering from a quotation as below, store the recovered copy separately and identify the source message.

---

## Quote recovery

### Background and historical manual recovery

In an earlier case, multiple clients had their connections dropped on a specific A2 page. The recovery below came from a quotation in a reply. Maintain the evidence and recovered output separately from the automatic collector, retaining the failed record and the source message. The observed response alone does not establish the cause.

### Recovery procedure

Replies to mailing-list messages can quote the original.

1. **Find a reply in the same subject thread.**
   - Search message_index.jsonl for the same subject.
   - Look for a reply dated after the failed message.
2. **Find the quote header in the reply.**
   - Look for `From: {발신자}`, `Sent:`, `To:`, `Cc:`, and `Subject:`.
3. **Extract the quoted region.**
   - Take the text immediately after the quote header through the start of the next quote or the end of the body.
4. **Write the recovered text to a separate copy of the failed JSON.**
   - `body_plain`: Extracted text.
   - `body_type`: `recovered_from_quote`.
   - `fetch_status`: `recovered_from_quote`.
   - `recovered_from`: Source msg_id for traceability.
   - Recover metadata such as sender_raw, to_raw, and cc_raw from quote headers where available.

### Observed case

| Failed message | Recovery source | Description |
|----------------|-----------------|-------------|
| `RAN2/b9ba76b1.2508A` (2025-08-05) | `377f00c1.2508A` (2025-08-06) | Technical discussion of an identifier for AI-based physical-layer positioning (1,952 characters recovered) |

### Limitations

- A message without a reply cannot be recovered this way.
- This procedure recovers text, not attachments such as images.
- Edited or truncated quotes can yield incomplete copies.

### Checklist for future cases

1. Check whether retrying resolves collection (up to 30 rounds).
2. Check whether other messages in the same archive work to understand the failure scope.
3. Search message_index.jsonl for a reply with the same subject.
4. Extract the `From: {실패 메시지 발신자}` quotation in the reply.
5. Record `fetch_status: recovered_from_quote` and the source message ID separately from the failed JSON. Retain both the original and the recovered copy.
