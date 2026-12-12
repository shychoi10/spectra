# Collecting RAN meeting material

**English** · [한국어](../../../../../../../../scripts/common/corpus-collection/docs/tsg_ran/meetings.md)

Choose a build for the material you need from RAN1–RAN5.

- To check a new installation with fixed representative data, use the [small build verification](../../../../../../common/process/internal_install_guide.md#smoke-phase-coverage).
- To work with contributions, choose a [bounded TDoc build](../../../../../../common/process/internal_install_guide.md#bounded-tdocs). Select actual meeting folders or an inclusive range of meeting numbers. A number range can include bis and electronic meetings. Preview the exact folder selection and check the download list before fetching the files.
- To work with decisions in final meeting reports, use the separate [bounded meeting report build](../../../../../../common/process/internal_install_guide.md#bounded-reports).

For stage-by-stage collection and file verification, follow [Phase 0](../../../../../../tsg/build/phase-0/step_1_meetings.md) from the SPECTRA repository root. The collectors read the meeting list prepared for the selected scope. The formal pipeline stores meeting documents under `data/corpus/tsg/RAN/formal/meetings/{WG}/source/`. Use the downloader and validation records described there when checking or resuming this collection.

The collection toolkit also has its own [directory structure](../directory-structure.md) and [operations guide](../cleanup-guide.md) for material already held under `data/data_raw/`.
