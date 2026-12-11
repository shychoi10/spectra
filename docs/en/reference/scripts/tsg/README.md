# scripts/tsg/ — Scripts by technical specification group

**English** · [한국어](../../../../../scripts/tsg/README.md)

This directory groups scripts by Technical Specification Group (TSG). The shared
registry defines the corpus types and the placement of working groups (WGs).

`TREE_LAYOUT` in `scripts/common/common/axis.py` specifies the order of path
segments. Construct paths with `axis.tree_path()`. Check new paths with
`check_tsg_axis_adoption.py`.

## Current layout

| TSG | Corpus and domain directories |
|---|---|
| `RAN/` | `formal/`, `email/`, and `domain-vocab/` |

`formal/` and `email/` contain WG-specific tools. `domain-vocab/` contains
tools shared across RAN. The shared tools still distinguish dictionaries
and mappings by WG. Resolve actual paths through `axis.tree_path()`.

See the [shared RAN formal tools](RAN/formal/common/README.md) by role for
pipeline modules, operational tools, and regression tests.

Create a directory when it has scripts to contain. The table describes the
current state rather than planned TSGs. Run `ls -1 scripts/tsg` for the
current directory list.

## Where other scripts belong

Keep TSG-independent code outside this tree. Reusable support tools belong in
`scripts/common/`. Capabilities independent of a TSG and code for producing
external-facing artifacts each have their own directory under `scripts/`.
The complete layout and decision rules are in
`docs/common/standards/directory_structure_guide.md`.
