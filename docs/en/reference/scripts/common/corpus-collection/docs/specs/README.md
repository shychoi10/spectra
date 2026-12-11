# Collecting 3GPP specifications (TS and TR)

**English** · [한국어](../../../../../../../../scripts/common/corpus-collection/docs/specs/README.md)

This overview describes how and where the project collects TS and TR documents for TSG RAN specifications active from NR (Rel-15) onward.

## Collection rules

- **Keep the final version of each specification for each release.** This is Rule 3 in `COLLECTION_RULES.md`. See [the release-aware collection guide](release-aware-collection.md).
- **Collect specifications maintained from NR (Rel-15) onward.**
- The specification inventory is in `data/data_raw/specs/spec_master_list.csv`, with the release index at `data/data_raw/specs/spec_release_index.csv`.

## TSG structure

### TSG RAN (Radio Access Network)

- **RAN1** covers the physical layer (PHY), including the 38.21x series.
- **RAN2** covers radio protocols (MAC, RLC, PDCP, and RRC), including 38.30x, 38.32x, and 38.33x.
- **RAN3** covers NG-RAN architecture and interfaces, including 38.4xx.
- **RAN4** covers RF and radio performance, including 38.10x and 38.521.
- **RAN5** covers conformance testing, including 38.5xx.
- **RAN Plenary** covers vocabulary (21.xxx) and the work plan.

## Counts

See [how to verify the current collection scope](../cleanup-guide.md) for specification counts by WG and final-version file counts by release. Keeping those figures in one place prevents inconsistent updates.

## Storage paths

All paths are relative to the **collection project root**. The release directory is one level below each specification, as required by Rule 3.

| TSG | Path |
|---|---|
| RAN1–5 | `data/data_raw/specs/tsg_ran/RAN{N}/{spec}/Rel-NN/{spec}-{version}.zip` |
| RAN Plenary | `data/data_raw/specs/plenary/TSG_RAN/{spec}/Rel-NN/{spec}-{version}.zip` |

## Data sources

- **TS/TR classification** uses the 3GPP status report (https://www.3gpp.org/dynareport?code=status-report.htm).
- **Version information** comes from `https://www.3gpp.org/ftp/Specs/archive/{NN}_series/{spec}/`.
- **WG ownership** comes from the 3GPP work plan.
