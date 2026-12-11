# Provenance of the email collection method

**English** · [한국어](../../../../../tsg/RAN/email/collection/README.md)

> This directory records where the collection method comes from. The code for collecting ETSI LISTSERV mail came from an external 3GPP mailing-list collection project. This document maps that method to the SPECTRA email layout: RAN1–5 and TSG_RAN sit side by side, with `source`, `derived`, and normalized records in each directory. See the documents below for the data model and collection results.

## Canonical references

| Subject | Reference |
|---|---|
| Email data and principles for linking it to meeting documents | [`../README.md`](../README.md) |
| Data locations, conventions, and E-0 workflow | [`../email_layer_plan.md`](../email_layer_plan.md) |
| Measured RAN1 collection, import, and normalization results | [`../RAN1/phase-0/README.md`](../RAN1/phase-0/README.md) |
| Collection, cleanup, and normalization code | [`scripts/tsg/RAN/email/common/phase-0/`](../../../../../../scripts/tsg/RAN/email/common/phase-0) (individual script docstrings) |

The external project's original code and documentation are under `scripts/common/corpus-collection/`. Its email guide is `scripts/common/corpus-collection/docs/emails.md`. The directory structure in that guide differs from the layout used here in the ways described below.

## How the directory conventions differ

The external project organized 18 working groups (WGs) under their corresponding TSGs and used `src/scripts` and `data_processed`. This repository changes that structure as follows.

| External project | Email data in this repository |
|---|---|
| 18 WGs grouped by TSG | **Six sibling directories**: RAN1–5 and TSG_RAN, without an intermediate directory |
| `src/scripts/{emails,...}` | `scripts/tsg/RAN/email/common/phase-0/` (shared code with separate outputs per WG) |
| `data_raw` to `data_processed` (two stages) | **`source`**, then **`derived`**, then normalized records directly under each WG directory |
| `data_extracted` omitted as a reproducible cache | **`derived` is a formal stage**, with message-level cleanup results and minimal loss |
| N/A | The root of each WG directory holds the collected email in a common record format. E-1 and E-2 read these normalized records. Before handing them off, run `verify_normalization.py` to check message counts, thread-level accounting, schemas, the masking report, and attachment links. |

> TSG_RAN is the plenary mailing list. It is separate from RP-WID collection (AGENTS.md §0.4).

## Collection method at a glance

See the script docstrings for implementation details.

### ETSI LISTSERV

- Server: `https://list.etsi.org`. List names are in `WG_LIST_NAMES` in `common.py` (RAN1 is `3GPP_TSG_RAN_WG1`, TSG_RAN is `3GPP_TSG_RAN`).
- The four page stages are archive list, message list, message details and headers, then body and attachments (MIME parts).
- LISTSERV masks addresses as `[log in to unmask]` in `sender_raw`. Use display names to distinguish participants.

### Archive code format

- `YYMM[A-E]`: `YY` is the two-digit year, `MM` is the two-digit month, and `A-E` represents the week within the month (A for week 1 through E for week 5). Examples: `1604A`, `2603D`.
- The `_1` suffix (for example, `2108D_1`) identifies an archive that was split because a single week had too many messages. Volume rose when meetings moved to email.

### Request throttling (`03_crawl_message_detail.py`)

- A token bucket limits the request rate. It lets jobs run concurrently, replacing serial execution under a single global lock.
- For HTTP 429, wait before retrying. For HTTP 503, increase the delay up to the configured retry count. For connection errors, retry with exponential backoff.
- Space out retries to respect the server's rate limits. Downloads are resumable because messages already fetched are skipped. requests uses its default TLS certificate verification.

### Stripping quoted text (`06_strip_quotes.py`)

- Remove quoted content from previous emails and corporate disclaimers, leaving text written by the sender in `body_original`. Preserve `body_plain` for comparison.
- Detect quote boundaries in **eight languages**. English patterns include `From:` with `Sent/To`, `On … wrote:`, and `--- Original Message ---`. The script also recognizes header patterns in Chinese, Japanese, French, German, Korean, Spanish, and Italian. See `06_strip_quotes.py` for the actual patterns.
- When no quote boundary is detected, keep the entire body. Duplicate text is preferable to losing information. Preserve signatures to retain technical text that follows one, and remove only corporate disclaimers.

### Downloading attachments (`07_download_attachments.py`)

- Download MIME parts and check whether the body is an error response such as an HTML error page. A retry shell script re-downloads failed items.

### Recovering unreadable message bodies from quoted replies

- For a small fraction of messages, LISTSERV cannot render the MIME content and the details page cannot be fetched directly. Changing the HTTP client does not resolve that server-side failure.
- Replies in the same thread often quote the original. Recover the body and metadata from headers in a later reply with the same subject. Record the ID of the reply used for recovery and set `fetch_status: recovered_from_quote`.
- The external project's email guide, `scripts/common/corpus-collection/docs/emails.md`, documents this as a manual procedure rather than a script. This repository's `06_strip_quotes.py` treats `recovered_from_quote` messages like ordinary messages.
- Messages with no replies and original attachments such as images cannot be recovered this way. If the quoted text was edited, the recovered body is incomplete.

---

**Scope.** This is a provenance note for the collection method. The external project's full change history, 18-WG counts, and directory guide describe a different repository. Use the script docstrings for operational details and [`../RAN1/phase-0/README.md`](../RAN1/phase-0/README.md) for measured RAN1 results.
