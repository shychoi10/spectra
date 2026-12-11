# 3GPP NR collection documentation

**English** · [한국어](../../../../../../../scripts/common/corpus-collection/docs/README.md)

These guides cover how the collection project organizes and maintains records of 3GPP NR (5G) standardization from Rel-15 onward, by WG.

## Documentation index

| Topic | Guide |
|---|---|
| Project structure and management rules | [Directory structure](directory-structure.md) |
| Operations, validation, cron in §9, and extraction in §10 | [Operations guide](cleanup-guide.md) |
| Final specification versions by release | [Release-aware specification collection](specs/release-aware-collection.md) |
| Email collection across all WGs | [Email collection](emails.md) |

## Guides by TSG

| TSG | Directory | Working groups |
|---|---|---|
| **RAN** (Radio Access Network) | [RAN](tsg_ran/README.md) | RAN1, RAN2, RAN3, RAN4, RAN5 |
| **Plenary** | [Plenary](plenary/README.md) | TSG_RAN |

Keep a single set of shared email, specification, and operations guides directly under docs and [specs/](specs/README.md). TSG directories hold their own README, meeting guide, and Portal-specific CR instructions. For the latter, see [RAN change requests](tsg_ran/change-requests.md).

## Specification collection

[specs/](specs/README.md) contains the [TSG and WG overview](specs/README.md) and the [collection and verification guide](specs/release-aware-collection.md). Record local counts by WG, material scope, release, and execution time.

## Collection records

Collection and survey reports describe the scope, size, and validation results at the time of each run. Use the validation tools to check this installation's current state.

**Record counts locally for the selected WG, material scope, and execution time.** The data are email messages and attachments, meeting ZIPs, final specification versions by release, and CR ZIPs for RAN working groups and the plenary.

See [the operations guide](cleanup-guide.md) §7 for the validators.

## Collection rules

1. **Start at NR Rel-15.** Collection and storage cover Rel-15 onward.
2. **Verify the scope before declaring completion.** Compare the entire scoped crawl and index inventory with the FTP and Portal originals. For installation and functional checks, use a separate small input and record that scope and its results.
3. **Keep final specification versions by release.** Keep one final version per specification per release from Rel-15 onward. See [release-aware collection](specs/release-aware-collection.md).
4. **Keep Docs/ and the final Report/ for meetings.** Retain each meeting's TDocs and one final report.

See [COLLECTION_RULES.md](../COLLECTION_RULES.md) in the project root.

## Top-level directory structure

```
workspace/
├── data/
│   ├── data_raw/{emails,meetings,change-requests,specs}/{tsg_ran,plenary}/{WG}/
│   └── data_processed/...   # Pipeline outputs. Keep these files.
├── logs/{same structure}/
├── src/scripts/{emails,meetings,change-requests,specs,audit,survey,extract,cron}/...
└── docs/  (this directory)
```

Run extraction with `src/scripts/extract/`. See [the operations guide](cleanup-guide.md) §10.

See [Directory structure](directory-structure.md) for the layout and management rules.
