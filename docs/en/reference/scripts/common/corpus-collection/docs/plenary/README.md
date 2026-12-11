# TSG Plenary

**English** · [한국어](../../../../../../../../scripts/common/corpus-collection/docs/plenary/README.md)

The collection covers the **TSG_RAN** radio access network plenary.
The Technical Specification Group (TSG) plenary gives final approval to
outputs from its working groups (WGs). WGs prepare change requests (CRs)
for approval at the plenary.

## Data location

```
data/data_raw/{emails,meetings,specs}/plenary/TSG_RAN/
```

CRs are grouped by originating WG. The RAN CR list generators
(`03_generate_download_list_ran.py` and `03b_generate_missing_download_list.py`)
place approval TDocs from the plenary (`RP-`) in
`data/data_raw/change-requests/tsg_ran/{WG}/{Release}/TSG/`.
WG TDocs go in `wg_docs/` for the same release.

## Collected data

Check counts by group in [collection scope and verification](../cleanup-guide.md).

## FTP path

| Plenary | FTP path |
|---|---|
| TSG_RAN | `tsg_ran/TSG_RAN/` |

The RAN plenary TDoc number prefix is `RP-`.

## Guides

- [Plenary meeting documents](meetings.md)
- [RAN portal procedure for CRs](../tsg_ran/change-requests.md)
- [Specification collection by release](../specs/release-aware-collection.md)
- [Shared WG email collection guide](../emails.md)
