# Versioning standard

**English** · [한국어](../../../common/standards/versioning_standard.md)

Version the contents of a file through Git history and, when needed, a
changelog. Name a file for its purpose. A version number is a label. Git and the
changelog establish the history behind it.

| Artifact | Version label | Where to trace changes | Meaning |
|---|---|---|---|
| **Python module or script** | Optional `__version__` | Git history and the docstring's `## Changelog` | A lineage tag written in SemVer format, not strict SemVer |
| **Ontology TTL** (`tdoc-ontology.ttl`, `*-shapes.ttl`) | All three of `owl:versionInfo`, `owl:versionIRI`, and `owl:priorVersion` | TTL file and the commit's `(M/m/p)` tag | Strict SemVer, as defined below |
| **Configuration** (`ontology/config/`) | `version` (SemVer), plus `enhancement_log` / `schema_version` / `catalog_version` as applicable | Git and dates and changes in `enhancement_log` | Change history |
| **Lessons store** (`lessons/*.yaml`) | `schema_version` for the YAML format | Git and the cycle log | Content is tracked by entry ID (P-/FR-/R-/AP-) and cycle |
| **Documentation and answers** | No version label | Git history and document dates or cycle identifiers | Keep version suffixes out of filenames and prose |
| **Citations of a 3GPP specification or TR edition** (e.g. `v15.5.0`, `v0.0.1`) | — | — | Source data, outside this versioning standard |

## Rules for all artifact types

1. Keep `_v<N>` and `v<N>` suffixes out of filenames. Revise the existing file
   rather than creating another copy. The explicit exceptions and research
   sources bound to an existing preservation ledger follow their own contracts.
2. Record version explanations in `## Changelog`, `enhancement_log`, or the
   commit. Leave the declaration itself as `__version__ = "X.Y.Z"`, without a
   comment about what the version means.
3. Call a Python version label that is not interpreted by the code a lineage
   tag, not strict SemVer. Its major number may continue an older `_vN` filename
   convention and does not necessarily count breaking changes.
4. Use version labels for real lineages. An isolated “v2” without the versions it
   is supposed to distinguish is not useful.
5. Link to this standard instead of repeating the policy in other documents.

## Python's `__version__`

- The declaration is optional. Where present, use a bare
  `__version__ = "X.Y.Z"`.
- Keep it if a tool includes its own version in its report, as
  `audit_filename_versioning.py` does.
- When using `from __future__ import annotations`, put the module docstring
  first, then the future import, then `__version__`, then the other imports.
  Putting the declaration before the future import raises `SyntaxError`.
- When renaming a file, update imports, string paths, and active documentation
  references in the same commit. Leave former names as written in historical
  records such as cycle logs.

## Strict SemVer for ontology TTL

| Bump | Change |
|---|---|
| **MAJOR** | Remove a class, change `rdfs:subClassOf`, narrow a property's domain or range, or change an IRI namespace |
| **MINOR** | Add a backward-compatible class or property |
| **PATCH** | Change a comment or label, or fix a typo |

- The numbers in `versionInfo` and `versionIRI` match. Versions increase
  monotonically along the `priorVersion` chain. Keep the ontology and its
  shapes at the same version.
- `release_package/ontology/*.ttl` uses a separate public-release version
  lineage.

## Filename exceptions and preservation

- **Measurement generations** appear in `WHITELIST_RELATIVE` in
  `audit_filename_versioning.py`. These labels identify fixed inputs or
  outputs of a particular measurement, rather than revisions of active code.
- **Research sources in the preservation ledger** keep fixed filenames after
  verifying every path, size, and SHA-256 in the ledger. Missing or changed
  files fail the check. This does not permit new versioned filenames generally.
- **Comparison documents** such as `spectra_v2_vs_v3_*.md` name the two
  versions they actually compare.
- **Legacy historical snapshots** at
  `docs/capability/answer/evaluation/answers/spectra_v*/` record how answers
  changed between cycles. Preserve existing snapshots and do not add new ones.

## Separate version lineages and source data

Version labels belong to the managed artifact types above or to one of the two
categories outside this standard.

- **`release_package/`** contains public releases with their own version
  lineage, independent of active development. Examples include
  `owl:versionInfo "1.0.0"` and `spectra_cq_v1.0`.
- **3GPP specification or TR edition citations**, such as `v15.5.0` and draft
  `v0.x.y`, identify the source material.

## Backward compatibility

- Keep old and new functions in the same file and mark the former
  `@deprecated` so calls produce a warning. A separate `_v2` file is
  unnecessary.
- Remove obsolete files with `git rm`. Git history serves as the archive, so
  there is no need to add an `_archive*` directory.

## Verification

- `python3 scripts/common/data-integrity/audit_filename_versioning.py --strict`
  checks Python filename suffixes, declared exceptions, and the source
  preservation ledger. It is included in `run_all_integrity_checks.py`.
- `rg --files scripts -g '*_v[0-9]*.py'` only finds candidates. It can also
  list files with measurement generations in the middle of the name or files
  preserved with fixed names. Do not infer compliance from the count alone.
