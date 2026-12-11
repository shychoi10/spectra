# Collect specifications by release

**English** · [한국어](../../../../../../../../scripts/common/corpus-collection/docs/specs/release-aware-collection.md)

The rules are in [COLLECTION_RULES.md](../../COLLECTION_RULES.md). This
guide explains how `src/scripts/specs/` works and what it verifies in
SPECTRA's `scripts/common/corpus-collection/` subproject. Run the examples
from that subproject and use the verification tools for current results.

## Selection and storage

`collect_release_finals.py` reads suffixes of the form `{spec}-{XYZ}.zip`
from the specification's FTP archive. It interprets the first character as
a base-36 release number, selects Rel-15 or newer, and then picks the
case-insensitive lexicographically greatest suffix within each release.
It does not independently check whether a document is a TS or TR or whether
it is frozen. Here, “final” describes filename selection.

Files go to `data/data_raw/specs/{tsg_group}/{WG}/{spec_number}/Rel-NN/{spec}-{version}.zip`.
`--wg` enumerates specification directories already on disk, and `--specs`
also requires the corresponding directories. If a specification appears under
multiple WGs, the first match is used.

Downloaded ZIPs pass ZIP and CRC checks before the temporary file replaces
its destination. If the destination already exists, the collector skips the
download and reports integrity. Inspect and repair an existing corrupt ZIP
separately. If the chosen final ZIP exists directly under the specification
directory, move it to the release directory and reuse it. Other files at the
top level stay in place. If the release directory already has a different
final ZIP, report `other_final_present` and exit with code 1. Review the
existing file before replacing a version separately. Neither a failed download
nor an `other_final_present` row replaces the existing index row for the same
`(spec_number, release)`.

The index is `data/data_raw/specs/spec_release_index.csv`, keyed by
`(spec_number, release)` without WG. New processed rows are merged with
existing rows. Writing one file is atomic, but the ZIPs, index, and concurrent
collection processes are not part of one transaction. Download failure,
ZIP validation failure, or a specification with no collection result is
recorded as exit code 1.

## Tools

| File | Scope |
|---|---|
| `collect_release_finals.py` | Collects with `--specs`, `--wg`, and a positive `--workers` |
| `run_all_release_finals.sh` | Runs selected WGs sequentially and propagates child failures in the exit status. Defaults to RAN1–RAN5 |
| `verify_release_finals.py` | Checks WG folder structures and ZIP files, sampling cover pages and FTP completeness. Review empty scopes and exclusions as well |
| `verify_completeness_all.py` | Compares release sets on disk with FTP listings. Output excluding failed listing requests does not establish completeness |
| `sweep_new_specs.py` | Reports new directories by comparing FTP series with the master list. It does not create the master list or WG directories. It writes a JSON result and returns exit code 1 if a request fails |

```bash
python3 -B src/scripts/specs/collect_release_finals.py --wg RAN2 --workers 6
bash src/scripts/specs/run_all_release_finals.sh RAN2 RAN4
python3 -B src/scripts/specs/verify_release_finals.py --wg RAN2
python3 -B src/scripts/specs/verify_completeness_all.py
python3 -B src/scripts/specs/sweep_new_specs.py 8
```

## Verification scope and interpreting results

The collector, both verifiers, and the sweep share the version logic of
`collect_release_finals.py`. They exclude known `SDL` companion files
from three-character base-36 suffixes and select Rel-15 and newer, including
future releases. Final selection is case insensitive and retains the server's
case in the stored suffix. The sweep also preserves hyphens in multipart
specification numbers. The collector leaves unselected loose versions where
they are. The verifier reports loose ZIPs of valid NR versions as layout
findings. Synthetic input regressions are covered in
`src/scripts/specs/test_spec_verification.py`.

Record unreadable legacy documents in the cover sample, FTP access errors,
empty catalogs, and extra local files separately. Determine completeness of
a single-release TR against the actual FTP archive contents rather than the
number of folders. This review did not measure completeness across every WG,
current FTP state, or processing time.
