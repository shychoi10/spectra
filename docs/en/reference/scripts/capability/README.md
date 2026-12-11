# scripts/capability/ — Code by user-facing capability

**English** · [한국어](../../../../../scripts/capability/README.md)

This directory holds code used by exactly one user-facing SPECTRA capability.
The capability definitions are in `FUNCTIONAL_AXES` in
[axis.py](../../../../../scripts/common/common/axis.py). The same names organize `docs/` and
`logs/`. Those trees follow the shared directory rules.

## Current capabilities

| Capability | Directory | Contents |
|---|---|---|
| B — Question answering | [answer/](answer/README.md) | Answer pipeline (`answer_pipeline/`) and report generation (`reports/`) |
| C — Feature planning | [feature-planning/](feature-planning/README.md) | Planning pipeline modules, checks, and negative tests |

Create a directory when it has code to contain. Run `ls -1 scripts/capability`
for the current list rather than copying a directory count here.

## Where other code belongs

Tools that depend on a TSG corpus belong in [tsg/](../tsg/README.md). Tools and checks
shared by multiple workflows belong in [common/](../common/README.md). Tools for creating
external-facing artifacts belong to the development repository's
`scripts/publication` area, which is outside this distribution. See
`docs/common/standards/directory_structure_guide.md` for the complete layout
and decision criteria.
