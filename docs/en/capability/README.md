# Capability documentation

**English** · [한국어](../../capability/README.md)

Start here for SPECTRA's question-answering and feature-planning guides. Each capability keeps its own standards, cases, evaluation, and maintenance records together.

## Guides by capability

| Capability | Guide | Related directories |
|---|---|---|
| Standards question answering | [Answering guide](answer/README.md) | [Standards](../../capability/answer/standards), [reports](../../capability/answer/reports), [cases](answer/cases/README.md), `evaluation/` (development records, outside the release at `docs/capability/answer/evaluation`), and [improvement process](answer/flywheel/README.md) |
| Feature planning | [Feature-planning guide](feature-planning/README.md) | [Steps](../../capability/feature-planning/steps), `cases/` (development records, outside the release at `docs/capability/feature-planning/cases`), and [improvement process](feature-planning/flywheel/README.md) |

## Related documentation

- TSG-specific documents live under [TSG](../../tsg).
- Shared data build procedures live under [TSG build](../tsg/build/README.md).
- Documents shared across workflows live under [Common](../../common).
- Development records prepared for external readers stay outside this release at `docs/publication`.

Keep a workflow-specific document with its workflow. Create a directory when its first file is needed. Follow [the directory structure guide](../common/standards/directory_structure_guide.md) for placement and the `FUNCTIONAL_AXES` and `KINDS_BY_PATH` registries in [axis.py](../../../scripts/common/common/axis.py) for recognized capabilities and document categories. See [the documentation index](../README.md) for the full map.
