# Onboarding a new Working Group

**English** · [한국어](../../../../tsg/build/process/new_wg_onboarding_guide.md)

> Use this guide to add a new WG to SPECTRA. It applies to TSGs and WGs declared in the registry.
>
> See the [directory structure guide](../../../common/standards/directory_structure_guide.md) for the WG-first layout, naming conventions, and onboarding checklist.
>
> Use the registry in `scripts/common/common/axis.py` for paths, FTP URLs, and prefixes. Substitute your WG in the examples and call the registry helpers to check the resulting paths.

---

## Decide the scope first

Decide which questions the new WG should help answer, which official records and mail to collect, and which meetings and specification releases to build first. For an existing WG and a different scope, start with the [agent workflow guide](../../../common/process/internal_agent_workflow.md). Use this page when you also need collectors or parsers for a new WG.

First collect and parse a small sample, build its KG and Vector DB, and confirm that the evidence for your target questions can be found. Expand after that check. Use existing WG schemas and stages as reference points. Design the new format, identifiers, relations, and competency questions against the actual material.

## 1. Prerequisites

- A working pipeline for the reference WG.
- Access to the target WG's 3GPP FTP archive and Portal entries.
- Familiarity with the new-WG checklist in `directory_structure_guide.md`.

## 2. Inspect the registry for the target WG

`axis.py` owns TDoc prefixes, sets of meeting folder prefixes, FTP directories, and TSG membership. It has no CLI entry point. Inspect its functions as follows.

```bash
python3 -c "
import sys; sys.path.insert(0, 'scripts/common/common'); import axis
for wg in sorted(axis.VALID_WGS):
    print(wg, axis.tsg_of(wg), axis.tdoc_pattern(wg).pattern,
          axis.meeting_folder_prefixes(wg), axis.ftp_url(wg, trailing_slash=True))
"
```

Read prefixes from the WG registry. `RAN5` has `('TSGR5_', 'TSGR5__')` and `TSG_RAN` has `('TSGR_',)`. Use `axis.meeting_folder_prefixes()` and `axis.strip_meeting_prefix()` rather than a formula such as `f"TSGR{wg[-1]}_"`.

**Use `axis.ts_series(wg)` to inspect TS series in the corpus.** `None` indicates that the directory is absent. An empty tuple indicates that the directory exists but no entry starts with a two-digit series number followed by `.` or `_`.

## 3. Directory layout

Download original material into the corpus **`source` directory**. Copy the subset selected for pipeline use into the ontology input tree. Code uses `promote` for this copy, which preserves the original source files. These are separate trees with different `doc_type` names, such as `change-requests` in `corpus` and `CR` in `ontology_input`. Resolve paths with `axis.tree_path()`.

```bash
python3 -c "
import sys; sys.path.insert(0, 'scripts/common/common'); import axis
wg = 'RAN1'   # Target WG
R = axis.PROJECT_ROOT
for dt in axis.DOC_TYPES_BY_TREE['corpus']:
    print('corpus  ', dt, axis.tree_path('corpus', wg=wg, doc_type=dt, slot='source').relative_to(R))
for dt in axis.DOC_TYPES_BY_TREE['ontology_input']:
    print('onto-in ', dt, axis.tree_path('ontology_input', wg=wg, doc_type=dt).relative_to(R))
for dt in axis.DOC_TYPES_BY_TREE['vectordb_parsed']:
    print('vdb     ', dt, axis.tree_path('vectordb_parsed', wg=wg, doc_type=dt).relative_to(R))
"
```

`axis.TREE_LAYOUT` defines segment order. `ontology_instances` places the phase before the WG, and `vectordb_parsed` uses document type and WG. Follow §3.1 of [AGENTS.md](../../../reference/AGENTS.md) for registry change authority and validation requirements. Claude Code reads the same instructions through `CLAUDE.md`'s import.

## 4. Add the new WG

### Step 1: Collect source files

Store original downloads in the **corpus `source` slot**. `ontology/input` holds material copied during promotion in Step 5.

- **FTP base URL.** Use `axis.ftp_url(wg)`. URLs use `https://`. RAN1 maps to `.../ftp/tsg_ran/WG1_RL1/`, and RAN5 to `.../ftp/tsg_ran/WG5_Test_ex-T1/`. Pass path components to include a subfolder, as in `axis.ftp_url(wg, folder, "Docs", trailing_slash=True)`.
- **Location.** Call `axis.tree_path("corpus", wg=wg, doc_type=…, slot="source")`. Use the §3 example to confirm the available `doc_type` values (`meetings`, `change-requests`, `TS`, and `TR`). Preserve the exact FTP meeting folder name under `…/source/{FTP folder}/`.
- Follow the supplied collection scope, download verification, and temporary-file rules in `scripts/common/corpus-collection/`. For a new TSG or WG, first choose specifications, meetings, and material types, then align the collection mapping and validation.

### Step 2: Write the ontology specification

Use the specification of the **reference WG** with a completed build to inform an independently written target WG design. Verify each potentially WG-specific item with the actual material.

| Phase | Reference WG design | What may differ in the new WG |
|-------|------------------|---------------------|
| Phase 1 | Meeting and TDoc structure | TDoc prefixes, meeting IDs, and possibly **several prefixes for meeting folders** in one WG |
| Phase 2 | Resolution parsing | Report formats. Some meeting folders **lack `Report/` entirely**. |
| Phase 3 | TS structure parsing | Applicable TS list and series ranges |
| Phase 4 | CR parsing | The 3GPP CR form is shared, but **what the CR slot contains differs across TSGs**. |
| Phase 5 | TR parsing | **Applicable TR list** |
| Phases 6–9 | Vector DB | Chunk and metadata contracts per material type, including shared and WG-specific fields |

### Step 3: Implement the code

- Read the reference WG code and adapt it to the target WG's actual formats. A copy that changes only paths misses those structural differences.
- For Phases 1–9, resolve the WG-first script tree with `axis.tree_path("scripts", wg=wg, phase="phase-N")`, which follows `scripts/tsg/{TSG}/{track}/{WG}/phase-N/{function}/`.
- For Phases 10 and 11, use the target WG's `pipelines/` entry point and select the configuration with `--config`. Configuration files are in that WG's tree: `{script tree}/phase-10/{config/pipeline_config.json, core/config_loader.py}` and `phase-11/core/config_ext.py`.
- Add the WG's TS and TR lists to `data/inventory/{TSG}/wg_spec_mapping.json`.

### Step 4: Design and validate CQs

- Define competency questions that apply to the target WG, using reference WG CQs as patterns.
- Run Cypher and Qdrant checks. Meet the phase gate and the CQ completion criteria in [AGENTS.md](../../../reference/AGENTS.md) §3.1. Record PASS, FAIL, WARN, and SKIP alongside their material scope to confirm that the required checks actually ran.
- Phase 3 entity loading (Step 8) and its CQs read the TS section collection (`{wg}_ts_sections`) and the ASN.1 collection produced by Phase 7. Run and verify them after Phase 7 ingestion, as the `p3.entities` and `p3.cq` dependencies in `stages.yaml` do. The Phase 3 structural parse and load through `p3.load` still run before Phase 4 in bootstrap.

### Step 5: Connect the pipelines and promote inputs

- In Phase 10, check the target WG, inputs, and connection settings in its `pipeline_config.json`.
- In Phase 11, selecting the target WG configuration makes the state manager create and update WG-specific run history. Its default directory comes from `axis.tree_path("logs", wg=wg, phase=11)`. If no state file exists, reading returns empty initial state and the first real save creates the file.
- For a supported WG's first build, prepare inputs with `scripts/common/bootstrap/prepare_inputs.py --kind meetings --wg {WG}`. It currently targets RAN, so extend supported scope, collection mappings, and input paths when adding a new TSG or WG. For meeting-level promotion, use the target WG's `{script tree}/phase-10/pipelines/meeting_pipeline.py`. It selects from `{corpus source|derived}/{FTP folder}/` and copies to `TDoc_List/` and `Final_Report/` under `axis.tree_path("ontology_input", wg=wg, doc_type="meetings")`. Prepare those inputs for new WGs as well. Phase 1 JSON-LD steps 01, 02, and 03 stop with `SystemExit` without writing empty output if they find no `.xlsx` or `.xlsm` input.

## 5. Configuration reference

| File | Purpose |
|------|------|
| `scripts/common/common/axis.py` | TSG and WG declarations and path helpers. Declare TDoc and meeting folder prefixes, FTP directories, and Neo4j instances here. See `TREE_LAYOUT`, `DOC_TYPES_BY_TREE`, and `DOC_TYPES_BY_TRACK`. |
| `data/inventory/{TSG}/wg_spec_mapping.json` | TS and TR lists per WG, consumed by collection and update scripts in `scripts/tsg/RAN/formal/common/phase-0/` |
| `{script tree}/phase-10/config/pipeline_config.json` | Phase 10 settings for the WG under `axis.tree_path("scripts", wg=wg)` |

## 6. Points to verify

- Use WG mappings for TS and TR. If several WGs share a specification, check their collection and processing scopes separately.
- Reports and parsing patterns can vary by WG. Test with a sample before running the full build.
- Phase 1 TDoc metadata and Phase 4 CRs overlap structurally across WGs and may support reuse.
- Phase 3 TS lists differ by WG. Update `data/inventory/{TSG}/wg_spec_mapping.json` accordingly.
- Check new path examples against `axis.py`. When a new TSG, WG, or tree grammar is needed, extend the registry first and update its code, guides, and path validation together.
