# Repository and Local Directory Layout

**English** · [한국어](../../../common/standards/directory_structure_guide.md)

> The reference for directory placement, naming, and adding a working group.

This guide covers the development repository and local execution environment.
The distribution tools select the source code, settings, and guides to ship.
Each user prepares original documents, parsed output, databases, and model
weights in their own environment. Follow the
[Installation Guide](../process/internal_install_guide.md) for a first install
and the [Distribution Guide](../process/internal_distribution_guide.md) to
assemble a release.

---

## Core Layout Rules

### 1. Put the Working Group Before the Phase

**WG-specific paths put the working group ID before the phase.**

The `scripts`, `docs`, and `logs` trees place phases under a WG. The
`ontology/output/…/instances/` tree explicitly places the phase before the WG.
See §3 and the procedure for adding a WG for those paths.

- Use `{tree}/tsg/{TSG}/formal/{WG}/phase-{N}/{function}/`, for example
  `scripts/tsg/RAN/formal/RAN1/phase-0/meetings/`.
- A suffix such as `…/meetings-RAN1/` splits one WG across functions.
- A single-WG function belongs under an explicit WG path instead of an
  unqualified `{parent}/{function}/`.

This layout keeps functions and validators for a WG in one subtree. Apply the
same pattern to new WGs and follow the registration steps below.

### 2. Naming Conventions

- **Directories.** Use uppercase WG IDs, such as `RAN1/` and `RAN2/`, and an
  uppercase TSG layer such as `RAN/`.
- **Filename suffixes.** Add a lowercase WG suffix to a WG-specific file outside
  its WG directory. For instance, `scripts/common/bootstrap/seeds/meeting_list_ran1.txt`
  needs a suffix. `ontology/config/tsg/RAN/formal/RAN1/cr_domain_index.json` already
  has a WG in its path and needs none.
- **Qdrant collections.** Use the registered `qdrant_prefix`, such as
  `ran1_tdoc_chunks` for RAN1 and `tsgran_tr_sections` for TSG_RAN.
  Resolve names with `axis.qdrant_collections()` and `axis.qdrant_collection()`.
- **Python variables.** Use snake_case, such as `wg` and `tsg`.

Apply the conventions consistently. Variants such as `_RAN1`, `RAN1_`,
`ran1/`, and `Ran1` do not express the layout above.

**Read Neo4j container and volume names from the registry.** Names cannot be
inferred from WG IDs. RAN1 uses `neo4j-tdoc`, while `TSG_RAN` uses
`neo4j-tdoc-tsgran`. Some volume names include a Compose project prefix.
See Infrastructure Naming and Neo4j Instances below.

### 3. Partition by TSG, Corpus, WG, and Phase

Corpus-specific `scripts`, `logs`, `docs`, `data`, and `ontology` share the
TSG and corpus prefix. Scripts, logs, and docs use
`{tree}/tsg/{TSG}/{corpus}/{WG}/phase-{N}/…`. For the data type and slot
layers and the phase-first ontology instance exception, see `axis.TREE_LAYOUT`
and the layouts below.

**`tsg/` groups source handling and build code by technical specification group
(TSG).** As a literal path segment it appears as `=tsg` in `axis.TREE_LAYOUT`,
which defines layout for each tree.

- **TSG.** An uppercase name such as `RAN/`. Create directories as the work
  produces assets. When a corpus is collected, create its
  `data/corpus/tsg/{TSG}/` tree. When a phase begins, create its `docs/`,
  `scripts/`, or `logs/` paths as needed. Use `ls -1 {tree}` to check
  the current structure. Keep future directories out of the tree until needed.
- **Corpus.** Use lowercase `formal/` for TDoc, TS, TR, and CR, or `email/`
  for mailing-list archives.
- **WG.** Use uppercase IDs `RAN1`–`RAN5` and `TSG_RAN` for the plenary.
  Put cross-WG utilities in lowercase `common`.
- **Phase.** Use `phase-0` through `phase-11` under the WG. Create paths when
  the WG and phase produce documentation, code, or outputs. Use run outputs
  and CQs to determine whether a phase is complete.
- **Path construction.** Call `tree_path()` so the registry remains the
  authority even when an axis changes. Examples include
  `tree_path("scripts", wg="RAN1", phase=1) / "jsonld"`,
  `tree_path("logs", wg="RAN2", phase=6)`,
  `tree_path("docs", wg="TSG_RAN", phase=5)`,
  `tree_path("corpus", tsg="RAN", doc_type="meetings", wg="RAN1", slot="source")`,
  and `tree_path("ontology_instances", wg="RAN1", phase=1)`.

Place assets in `{tree}/tsg/{TSG}/` when their behavior depends on the TSG and
other TSGs would have parallel versions.

- **TSG-specific.** Includes `formal/`, `email/` (§8), and
  `domain-vocab/` for synonym and surface-form dictionaries.
  Use a consistent call such as
  `tree_path("scripts", tsg="RAN", track="domain-vocab")` across trees.
  RAN is the TSG for current assets, not a limit of the layout.
- **TSG-independent.** Put cross-partition build tools in `tsg/build/`,
  product capabilities such as question answering and planning in `capability/`,
  and shared processes, standards, and records in `common/`.

Extend this same path grammar to other TSGs and WGs. Resolve new paths with
`tree_path(<tree>, wg=<WG>, phase=<N>)`, keeping the phase first for
`ontology_instances`. A new partition also requires its `axis.py` registry
entry and processing code, configuration, and tests. Register Neo4j Bolt and
HTTP ports, data and logs volumes, and the import root separately, and validate
the runtime environment with `scripts/common/infra/provision_neo4j_instance.py`.
Keep existing RAN1–5 paths as they are.

See `TREE_LAYOUT` in `scripts/common/common/axis.py` for the current path grammar.

---

## Layout by Tree

### 1. Scripts

This is the intended TSG, corpus, WG, and phase layout (§3).

```
scripts/
├── tsg/                                      # Source processing and builds by TSG
│   │                                         # The literal =tsg segment in axis.TREE_LAYOUT["scripts"]
│   ├── RAN/                                  # TSG-RAN-specific subtree (§3)
│   │   ├── formal/                           # Formal corpus (TDoc, TS, TR, CR)
│   │   │   ├── RAN1/
│   │   │   │   ├── phase-0/{TR, change-requests, extract, meetings, transform}/
│   │   │   │   ├── phase-1/{jsonld, neo4j, validation}/  # Add function directories as the WG begins work
│   │   │   │   ├── phase-2/ ~ phase-9/{function}/       # Phases in progress or completed
│   │   │   │   ├── phase-10/{config, core, data-collection, pipelines, validation}/
│   │   │   │   └── phase-11/{core, ... validation}/
│   │   │   ├── RAN2/ ... RAN5/               # Same rules for phases and functions under way
│   │   │   ├── TSG_RAN/phase-{N}/            # Plenary (Phases 5 and 9)
│   │   │   └── common/                       # Shared modules, operations tools, and phase tools
│   │   │       ├── README.md                 # Tools by role
│   │   │       └── phase-{N}/                # Shared tools by phase
│   │   ├── email/                            # Email-layer scripts (§8)
│   │   │   ├── common/phase-0/               # Collection, extraction, and survey across six flat units
│   │   │   └── RAN{N}/phase-{1~7}/           # KG, vector DB, anchors, context, analysis (§8)
│   │   └── domain-vocab/                     # RAN-specific vocabulary and surface forms
│   └── {TSG}/formal/{WG}/                    # Other TSG paths appear with their assets
│                                             # Check actual TSGs with ls -1 scripts/tsg
│
├── capability/                               # Code by capability, alongside its docs and logs
│   ├── README.md                             # Capabilities and their structure
│   ├── answer/                               # Capability B producers: synthesis, validation, evaluation
│   │   └── README.md                         # Complete inventory
│   └── feature-planning/                     # Capability C producers: one plan set across layers per feature
│       └── README.md                         # Tools by role; flat tree with filename prefixes
│
└── common/                                   # Repository-wide tools (§3)
    └── README.md                             # Components and entry points
```

See [the formal RAN tools README](../../reference/scripts/tsg/RAN/formal/common/README.md)
for shared modules, operational tools, and phase tools.

**`common/infra/`** configures and verifies containers, volumes, and mounts.
It compares environment state with `WG_REGISTRY` in `axis.py`. Incorrect mounts
can look like empty input or an empty graph, so check the input path and read
permissions first. See Infrastructure Naming and Neo4j Instances below.

**Keep email-layer scripts in `scripts/tsg/RAN/email/`.** This is a separate
tree from `scripts/tsg/RAN/formal/…`. See §8 for the separation rule.

**WG-first layout (Option A)**

| Phase | Pattern |
|-------|------|
| **phase-0 to phase-11** | `scripts/tsg/RAN/formal/{WG}/phase-{P}/{function}/`. Keep WG entry points, interpretations, and settings in the WG tree. Create phase directories for WGs that start the phase. |

Phases 6, 10, and 11 follow the same pattern. Each WG defines its source format,
meaning, and verification constraints. Compare inputs, branches, and output
contracts before moving equivalent processing into a shared partition directory.
Call it from each WG entry point with explicit WG arguments. Compare successes
and failures before and after sharing code with regression tests. Create the
phase directory when the WG enters that phase.

For a new WG such as RAN6:

1. Create `scripts/tsg/RAN/formal/RAN6/phase-0/` when Phase-0 starts.
2. Create `scripts/tsg/RAN/formal/RAN6/phase-1/{jsonld, neo4j, ...}/` when Phase-1 starts.
3. Create each subsequent phase directory when work begins.
4. Prescan first to identify WG-specific data. Reuse the shared implementation
   for matching procedures and implement different interpretations at the WG level.
5. For a new TSG, use `scripts/tsg/{TSG}/formal/{WG}/phase-0/` and the same
   `formal/{WG}/phase-{N}/` structure under it (§3).

---

### 2. Documentation

```
docs/
├── README.md                           # Root index with organization and navigation
│
├── tsg/                                # Data processing and build guides by TSG
│   │                                   # The literal =tsg segment in axis.TREE_LAYOUT["docs"]
│   ├── RAN/                            # RAN-specific subtree (§3)
│   │   ├── formal/                     # Formal corpus documentation
│   │   │   ├── RAN1/phase-{0~11}/      # WG-first
│   │   │   ├── RAN2/phase-{0~11}/
│   │   │   ├── RAN3/phase-{0~11}/
│   │   │   ├── RAN4/phase-{0~N}/       # Phases started
│   │   │   ├── RAN5/phase-{0~N}/       # Phases started
│   │   │   └── TSG_RAN/phase-{N}/      # Plenary
│   │   ├── email/                      # Email reflector documentation (§8)
│   │   └── domain-vocab/               # RAN terminology mappings
│   └── build/                          # Build standards and process across TSGs
│       │                               # Beside TSG-specific docs
│       │                               # Declared in axis.TSG_HEADS, separate from VALID_TSGS
│       ├── standards/         # chunking, extraction_policy, reembedding_policy,
│       │                      # meeting_id_normalization, data_collection_scope,
│       │                      # cq_validation_workflow, spec_chapter_map.yaml
│       ├── process/           # new_wg_onboarding, multi_wg_verification,
│       │                      # rigorous_review, post_audit, spec_improve, orphan_detection
│       ├── improvement-plans/ # Release-aware and TR release-aware redesign plans
│       ├── known-limitations/ # Reviewed limits retained in the design
│       │                      # external_data_defects, p6_p8_scope_boundary,
│       │                      # reranker_decision, vdb_semantic_search_evaluation (see README)
│       └── phase-0/           # Shared collection steps for meetings, CR, specs, and extraction,
│                              # and WG report naming patterns. WG detail lives in its partition.
│
├── capability/                         # Capability docs, standards, outputs, validation, and improvements
│   ├── answer/                         # Capability B: SPECTRA question answering
│   │   ├── standards/         # query_standards, cross_wg_retrieval,
│   │   │                      # english_canonical_retrieval, wg_decision_pattern_comparison,
│   │   │                      # and answer_regression_patterns.yaml
│   │   ├── reports/           # Report guides. Index in report_catalog.md
│   │   ├── cases/             # Standards question use cases by team or case
│   │   ├── evaluation/        # Answers, evaluations, questions, and feedback
│   │   └── flywheel/          # Improvement process and tools, architecture, rules,
│   │                          # patterns, recipes, and cycle records
│   └── feature-planning/               # Capability C: implementation plans across layers
│       ├── README.md          # Layout, workflow, output contract, and gates
│       ├── steps/
│       │   ├── process.md              # Output requirements and gate decision table
│       │   ├── glossary.md             # Layers, joins, assumptions, and project-specific terms
│       │   ├── layer_axis_map.yaml     # Machine-readable reference for layers
│       │   ├── step_*.md               # Procedure for each step
│       │   └── translation_lexicon.yaml # Terminology checked by the validation gates
│       ├── cases/<FEATURE>_probe/      # One current set per feature, older versions in Git
│       └── flywheel/          # Improvement process, audits, lessons, and cycle records
│
└── common/                             # Repository-wide documents used by multiple capabilities
    │                                   # Keep the root for README.md.
    │                                   # Document exceptions in axis.FLAT_EXEMPT_BY_PATH.
    ├── process/               # Spec writing and checklist, implementation, docs writing,
    │                          # deployment readiness, operating rules, and lessons
    ├── standards/             # Naming, versioning, paths, recordkeeping, and directory layout
    ├── baselines/             # Snapshots and drift criteria
    └── improvement-plans/     # Cross-capability plans, including the TSG layout contract
                               # An individual build plan belongs in tsg/build/
```

The release includes product usage, build, and operating documents. Papers,
patents, and their supporting materials are outside the release scope.

**Classify top-level documentation in two steps.** First ask whether the
subject varies by TSG or WG partition. If so, use the partition tree. Otherwise
ask which capability or global scope the rules and outputs serve. Mixing the
questions conflates the two axes and gives one document two possible homes.
Document types such as standards, processes, plans, and records are not
top-level partitions.

| Folder | Axis | Placement question |
|---|---|---|
| `tsg/{TSG}/`, such as `tsg/RAN/` | Partition | Does the material vary by TSG corpus (§3)? |
| `tsg/build/` | Shared TSG build | Is it a standard or process for building multiple partitions, including shared Phase-0 guides? |
| `capability/` | One capability | Does it serve a single SPECTRA capability, such as `answer/` for question answering or `feature-planning/` for planning? |
| `common/` | Global | Does it serve two or more functions or the whole repository, such as naming, processes, records, baselines, or known limits? |

`tsg/build/` houses build contracts and procedures that apply across TSGs.
It belongs in `axis.TSG_HEADS` and stays distinct from actual TSGs in
`VALID_TSGS`. This lets checkers and registry iteration distinguish shared
build content from a TSG.

Place `answer/` and `feature-planning/` separately in `capability/`. Each
contains its components and operating documents.

`FUNCTIONAL_AXES`, `TSG_HEADS`, `KINDS_BY_PATH`, and `FLAT_EXEMPT_BY_PATH` in
`scripts/common/common/axis.py` define supported top-level paths, allowed
subtypes, and exceptions for flat documents. Check 7 in
`check_directory_policy.py` compares the declarations with actual directories.

Check diagrams separately. The tool compares declarations and directories,
while the ASCII tree calls for a direct comparison with `ls -1 docs`,
`ls -1 scripts`, and `ls -1 logs` after moving files.

Put each capability's standards, outputs, cases, evaluation, and improvement
records in its own subtree. For `answer/` these are `standards/`, `reports/`,
`cases/`, `evaluation/`, and `flywheel/`. For `feature-planning/` they are
`steps/`, `cases/`, and `flywheel/`. Separate improvement cycles keep output
contracts, defect categories, and enforcement distinct, so their numbering
identifies where a regression occurred. See
`docs/capability/feature-planning/flywheel/README.md`.

Use document types such as `standards/`, `improvement-plans/`, and
`known-limitations/` inside their axis. The former `cross-phase/` area mixed
the corpus, answer, and global scopes and was dismantled.

Create a subdirectory when an axis has documents of that type. Otherwise
placing them directly under the axis root makes an undeclared default, the
same problem §5.3 identifies for partitions. For example, `common/` formerly
held six flat process documents. Keep only `README.md` at an axis root and give
a reason in `axis.FLAT_EXEMPT_BY_PATH` if a document does not fit a type.
See `path_standard.md` §3 for this declaration.

When two placements seem possible, prefer the subtree for a single consumer.
Use `common/` when the actual scope spans more than one function.

**Phase contents, using RAN1 as a reference**

```
docs/tsg/RAN/formal/{RAN}/phase-{N}/
├── README.md                  # Required
├── design-spec/               # Required for Phases 1–11
│   └── {ontology_spec}.md
├── step1_*.md                 # Required
├── step2_*.md                 # Required
└── step3_*.md                 # When a separate step exists (Phases 10–11 use steps 1–5)
```

Phase-0 uses seven step files and no `design-spec/`. A WG that includes
Phase-1 CQ validation in Step 2 puts instructions and results in
`step2_database.md`. A WG without a separate query interface does not need a
Step 3 page documenting its removal.

Use unpadded step numbers 1–9 and lowercase names with hyphens and underscores,
such as `step1_ts_parsing.md`. Prefer descriptive RAN1 reference names to vague
ones such as `step1_parsing.md`.

---

### 3. Data

```
data/
├── corpus/                                             # Source and derived assets under their WG
│   ├── tsg/{TSG}/formal/{type}/{WG}/{source,derived}/  # Formal corpus (layer D)
│   └── tsg/{TSG}/email/{unit}/{source,derived}/        # Email corpus (layer E); normalized records at unit root
└── inventory/                                          # Download inventory: specs.csv, downloads.csv, {TSG}/

TSG: RAN
type (formal): meetings, change-requests, TS, TR
unit: WG or plenary by type (formal); RAN1–5 and TSG_RAN (email)
```

Use `corpus/tsg/{TSG}/formal/{type}/{WG}/{source|derived}/` for formal data and
`corpus/tsg/{TSG}/email/{unit}/{source|derived}/` for email. Partition by TSG and
data type and use the WG's `source` and `derived` slots to distinguish original
and processed documents. Formal source types are `meetings`, `TS`, `TR`,
and `change-requests`.

**Stage-specific naming of CRs.** Collection and extraction use
`change-requests` under `data` and `logs`, matching the 3GPP directory name.
Ontology parsing and modeling use `CR` in paths and schema, matching the
entity class. Log categories such as `specs`, `change-requests`, and `meetings`
follow extraction script names independently of the data tree's TS/TR split.

**Email exception.** Email has six flat units, RAN1–5 and `TSG_RAN`, with
neither a data type layer nor an intermediate `tsg_group`. Its paths are
defined by `scripts/tsg/RAN/email/common/phase-0/common.py`.
`corpus/tsg/{TSG}/email/{unit}` is alongside the `formal` corpus.
`scripts/`, `logs/`, and `docs/` each have their own
`{tree}/tsg/RAN/email/` subsystem tree, similar to
`tsg/RAN/domain-vocab/`. See [8. Email Layer (E)](#8-email-layer-e).

The original and processed files for the user's selected scope stay in
`data/`, which Git ignores. The release supplies code and settings for
collection and builds.

---

### 4. Ontology

```
ontology/
├── config/                            # Vocabulary configuration; see ontology/config/README.md
│   ├── README.md
│   ├── FEATURE_CATALOG_README.md
│   ├── domain_synonyms_base.json      # Global seeds stay at the root
│   ├── domain_synonyms_merged.json    # Merged across WGs
│   ├── block_keyword_mapping.json     # Shared block mappings
│   ├── feature_catalog.yaml
│   ├── feature_catalog_schema.yaml
│   └── tsg/RAN/formal/{WG}/           # Main WG-specific configuration files
│       ├── domain_keywords.json
│       ├── domain_synonyms.json
│       ├── cr_domain_index.json
│       ├── section_domain_mapping.json
│       └── tr_new_domains.json
│
├── input/tsg/RAN/formal/{type}/{WG}/  # Parsing inputs, including DOCX and XLSX
│   type: meetings, TS, TR, CR  (CR is the change-requests corpus in data and logs; see §3)
│
├── intermediate/tsg/RAN/formal/       # Intermediate output
│   ├── RAN{1~5}/phase-1/
│   │   ├── company_aliases.json
│   │   ├── company_aliases_significant.json
│   │   └── company_raw.json
│   └── common/phase-1/                # Shared across WGs
│       └── README.md
│
├── output/tsg/RAN/formal/             # Parsed output; see ontology/output/README.md
│   ├── instances/phase-{P}/{WG}/      # JSON-LD instances, Phases 1–5
│   ├── parsed_reports/RAN{N}/         # Phase-2 final reports
│   ├── parsed_ts/RAN{N}/              # Phase-3 TS
│   ├── parsed_cr/RAN{N}/              # Phase-4 CR
│   ├── parsed_tr/RAN{N}/              # Phase-5 TR (tr_documents, tr_metadata, tr_impacts)
│   ├── tables/RAN{N}/RAN{N}_{num}/    # HTML tables by meeting
│   ├── figures/RAN{N}/                # Figures extracted from documents
│   └── charts/RAN{N}/                 # Extracted charts
│
└── schema/                            # Schemas shared across partitions
    ├── tdoc-ontology.ttl              # TDoc schema
    ├── tdoc-ontology-shapes.ttl       # TDoc SHACL shapes
    ├── email-ontology.ttl             # Email schema
    └── email-ontology-shapes.ttl      # Email SHACL shapes
```

The input and extraction results determine whether `figures/` and `charts/`
are created. See `ontology/output/README.md` for formats and processing rules.
This local output README is outside the distribution.

For meeting directories in `ontology/output/tsg/RAN/formal/*/RAN{N}/`,
use `RAN{N}_{number}` or `RAN{N}_{number}bis`. Use lowercase `bis` with
no hyphen. Examples are `RAN1_122b`, `RAN2_131bis`, and `RAN3_91bis`.
Forms such as `RAN3_121-bis` and `RAN4_78Bis` do not follow this convention.
The parser normalizes `Bis` to `bis`.

---

### 5. Vector Database Files

```
vectordb/parsed/{type}/RAN{N}/         # Chunk JSON before embedding
type: tdocs, ts, tr, cr
```

Generate runtime content under `vectordb/` locally. The explanatory
`vectordb/README.md` is a Git exception in development and stays outside the
release.

---

### 6. Reserved (Former `qdrant_data/`)

Qdrant storage is a Docker named volume. Its declaration is in
`scripts/common/infra/qdrant/docker-compose.yml`. See Infrastructure Naming
for the instance, §2 and Patterns to Avoid for collection names, and Qdrant
Collection Coverage for current coverage. The old section number is reserved
so references to §§7 and 8 continue to work. See Git history for changes.

---

### 7. Logs

```
logs/
├── tsg/                            # Execution records by TSG
│   │                              # The literal =tsg segment in axis.TREE_LAYOUT["logs"]
│   ├── RAN/                        # TSG-RAN-specific tree (§3)
│   │   ├── formal/                 # Formal corpus run logs
│   │   │   ├── RAN{N}/
│   │   │   │   ├── phase-0/        # WG-first
│   │   │   │   │   ├── meetings/             # aria2c download logs
│   │   │   │   │   ├── change-requests/      # CR collection logs
│   │   │   │   │   ├── remote-change-requests/  # Remote CR (RAN2–5)
│   │   │   │   │   └── transform/            # DOC-to-DOCX conversion statistics (RAN2–5)
│   │   │   │   └── phase-{1~11}/   # WG-first phase logs
│   │   │   ├── TSG_RAN/phase-{N}/  # Plenary
│   │   │   └── common/             # Outputs from tools shared by all WGs
│   │   ├── email/                  # RAN email layer logs (§8)
│   │   │   ├── {unit}/             # Crawl and extraction for six flat units
│   │   │   │   └── phase-{1~7}/    # Measured phase outputs for WGs that have started
│   │   │   ├── audit/              # Survey and full ETSI verification (JSON)
│   │   │   └── cron/               # Daily ETSI collection runs
│   │   └── domain-vocab/           # RAN-specific vocabulary updates
│   └── {TSG}/formal/{WG}/          # Other TSG paths appear with their assets
│                                   # Check actual TSGs with ls -1 logs/tsg
│
├── capability/                     # Records organized like the capability code and docs
│   ├── answer/                     # Capability B run records
│   │   └── {output-by-role}/       # See the capability log README for producers and retention
│   └── feature-planning/           # Capability C operation records and probes by case
│
├── common/                         # Shared tool execution records
│   ├── README.md                   # Complete inventory of branches and retention reasons
│   ├── {WG}/                       # WG-specific, from axis.WG_REGISTRY
│   │   ├── release-aware-migration/  # Per-WG release metadata loading outputs
│   │   └── verification/ontology-system-review/{role}/  # Per-WG review evidence
│   ├── {repeatable-output}/          # Corresponding tool under scripts/common/ regenerates the outputs
│   │                                 # Remove old outputs the producer can regenerate
│   │                                 # cq-data-quality, cq-workflow, data-integrity, validation
│   ├── {one-time-cycle-record}/      # Retain referenced conclusions
│   │                                 # Drop interim outputs, journals, and rollback copies once no longer needed
│   │                                 # A restore or successive changes can end a rollback copy's role
│   │                                 # Archive: Git history
│   │                                 # audit, data-axis-restructure, reembedding
│   └── verification/               # Checks and reconciliation by task
│       └── {task}/                 # Summary and evidence tie inputs to changes and validation
│
└── publication/                    # Distribution outputs and delivery verification
    └── internal-release/           # Final internal handoff
        ├── source/                 # Approved release bytes and path contract
        └── delivery/               # Delivery archives and verification evidence
```

- Place WG-specific phase records in `tsg/{TSG}/formal/{WG}/phase-{P}/`.
  Use subdirectories instead of `_RAN{N}` filename suffixes.
- Place WG-specific `logs/common/` files below `logs/common/{WG}/`, using
  the identity in `axis.WG_REGISTRY`.
- Follow producer and consumer contracts for rerunnable outputs and original
  verification records. Under `verification/`, retain actual input, change,
  and validation evidence per task. Preserve records identified by fixed paths
  and hashes as required by their contracts.
- Record every subtree of `logs/common/` in its README. This guide specifies
  placement, while the README records actual components and retention reasons.
  Update it when adding a subtree.
- A self-describing `README.md` belongs at its tree root. The restriction on
  root files applies to run records, not documentation of the directory itself.
- Git ignores runtime content under logs. The explanatory `logs/README.md`
  is a Git exception in development and stays outside the release.
- Classify logs the same way as docs. When a capability changes name or
  structure, update the matching logs subtree and references. Use `common/`
  for global records and `capability/{capability}/` for specific ones.
- Compare `ls -1 docs`, `ls -1 scripts`, and `ls -1 logs` side by side to
  check the work axes. The development layout uses `tsg/`, `capability/`,
  `common/`, and `publication/`. The root READMEs and `pending-tasks/` are
  separate from those axes.
  - Confirm distribution inputs and delivery output paths, lengths, and hashes
    using their manifests.
  - When moving files, check imports, Markdown links, and bases such as
    `Path(__file__).resolve().parents[N]`, and recheck producer and consumer links.
  - `build/` is not at the top of scripts or logs because build tools live
    under the `tsg/` partition where their assets are produced.
- Create `pending-tasks/` when there is material to retain for future work.
  An empty placeholder directory is unnecessary and ignored under logs anyway.

---

### 8. Email Layer (E)

The email layer contains unstructured discussion from 3GPP mailing lists, in
parallel with the formal TDoc, TS, TR, and CR data (layer D). Formal records show
what was decided. Discussions can show why and how. See the
[Email Layer Plan](../../tsg/RAN/email/email_layer_plan.md) for its position
and phases.

The email layer has a separate filesystem subtree and schema from the formal
layer. The allowed direct link between them is `ANCHORS`.

1. **Dedicated paths in scripts, logs, and docs.** Put email artifacts under
   `{tree}/tsg/RAN/email/` for each tree, with a WG-first structure parallel to
   `tsg/RAN/domain-vocab/`. Earlier KG and VDB builders lived under formal
   phase subdirectories such as `…/RAN1/*/emails/` and have moved into the
   email tree.
2. **Separate schemas.** Maintain `ontology/schema/email-ontology.ttl` and
   `ontology/schema/email-ontology-shapes.ttl` independently. Keep the formal
   `ontology/schema/tdoc-ontology.ttl` unchanged in email-layer work,
   without extending it or linking it through `owl:imports`.
3. **Allowed graph link.** `ANCHORS` connects EmailThread or EmailMessage
   nodes to formal nodes in Neo4j. Monitor its state and health. The email
   layer creates no other direct relationship to formal nodes.

Corpus and subsystem paths have distinct roles.

| Axis | Email path | Parallel path |
|---|---|---|
| Data corpus | `email` (`data/corpus/tsg/{TSG}/email/{unit}/`) | `formal` (`data/corpus/tsg/{TSG}/formal/{type}/{WG}/`) |
| Scripts, logs, and documentation subsystem | `email` (`{tree}/tsg/RAN/email/`) | Domain vocabulary (`{tree}/tsg/RAN/domain-vocab/`) |

In data, `email` and `formal` are separate corpora below
`data/corpus/tsg/{TSG}/`. Original and extracted material go in each unit's
`source/` and `derived/` slots, and normalized records live in the unit root.
Scripts, logs, and docs use their separate `{tree}/tsg/{TSG}/email/` subsystem
paths (§3 and below).

The six flat units are RAN1, RAN2, RAN3, RAN4, RAN5, and TSG_RAN. They have no
intermediate `tsg_group`. In contrast, formal WG and plenary slots are found
under each data type. The canonical email path functions `unit_path`,
`source_path`, `derived_path`, and `log_path` are in
`scripts/tsg/RAN/email/common/phase-0/common.py`.

```
scripts/tsg/RAN/email/                  # WG-first email scripts, parallel to docs/tsg/RAN/email
├── common/
│   └── phase-0/                      # Collection and extraction shared by six flat units
│       ├── common.py                 # Paths and unit registry
│       ├── 01_crawl_archives.py ~ 10_normalize_threads.py   # Crawl, extract, normalize (run_pipeline.py)
│       ├── verify_emails_etsi.py     # Full comparison with ETSI archives
│       ├── daily_etsi_archives.sh    # Daily collector for cron
│       └── survey/                   # Read-only corpus survey
└── RAN{N}/                           # Build and analyze per WG (RAN1–5)
    ├── phase-1/{neo4j, validation}/  # Email KG load and CQs
    ├── phase-2/{qdrant, validation}/ # Email vector DB load and CQs
    ├── phase-3/{neo4j, qdrant, validation}/  # Hard and deterministic anchors and resolution chunks
    ├── phase-4/neo4j/                # Anchor health: expiration, drift, cohesion
    ├── phase-5/{neo4j, validation}/   # Query-time context injection manifest and validation
    ├── phase-6/{neo4j, qdrant, validation}/ # Deliberation feature analysis
    └── phase-7/{neo4j, model, validation}/  # Feature-to-outcome analysis

data/corpus/tsg/RAN/email/{unit}/source/  # Crawl outputs (archives.jsonl, message_index.jsonl, messages/, attachments/)
data/corpus/tsg/RAN/email/{unit}/derived/ # Cleaned output (quotes removed, threads, attachments, sig_hashes.json)
data/corpus/tsg/RAN/email/{unit}/         # Phase-0 normalized threads at the unit root

logs/tsg/RAN/email/{unit}/              # Crawl and extraction logs, six flat units
logs/tsg/RAN/email/{unit}/phase-{1~7}/  # Measured WG phase outputs (JSON stats)
logs/tsg/RAN/email/audit/               # Survey and ETSI verification results (JSON)
logs/tsg/RAN/email/cron/                # Daily ETSI collector run records

docs/tsg/RAN/email/                     # Subsystem docs
├── email_layer_plan.md                # Layer and phase structure
├── email_layer_process.md             # Implementation process and lessons
├── RAN{N}/phase-*/                    # WG phase documentation, with RAN1 as a reference
├── collection/                        # Upstream collection provenance
└── references/                        # Methodology references for the ontology design

ontology/schema/email-ontology.ttl           # Separate email schema beside the formal schema
ontology/schema/email-ontology-shapes.ttl    # Email SHACL shapes
```

Collection and extraction are shared across all six flat units in
`scripts/tsg/RAN/email/common/phase-0/`. The KG, vector DB, anchors, anchor
health, and context injection components in Phases 1–5 run per WG. The
answering consumer reads the Phase-5 context injection manifest. Phases 6
and 7 analyze deliberation features and outcomes. See §4 of the
[Email Layer Plan](../../tsg/RAN/email/email_layer_plan.md) for design and run
status. For a new WG, prepare the necessary steps and infrastructure registry
entries in its TSG subtree.

**Infrastructure.** Load email KG nodes into the WG's existing Neo4j instance.
Only `ANCHORS` links directly to the formal layer. Use Qdrant collections
such as `ran1_email_chunks` under the `ran{N}_email_*` naming pattern.

- Git ignores runtime data and logs. Refer to the documented exceptions for
  informational log READMEs. Version email code and contracts under
  `docs/tsg/RAN/email/`, `scripts/tsg/RAN/email/`, and
  `ontology/schema/email-ontology*.ttl`.
- `docs/tsg/RAN/email/collection/` describes upstream collection provenance.
  Use this guide for the project's directory layout.
- Preserve path strings from older runs, such as `logs/emails/` in
  `logs/tsg/RAN/email/` runtime records, as historical evidence.

---

## Infrastructure Naming

### Neo4j Instances

`WG_REGISTRY` in `scripts/common/common/axis.py` defines containers, ports,
data and logs volumes, and import roots. Query registry declarations directly.

```bash
python3 -c "
import sys; sys.path.insert(0, 'scripts/common/common'); import axis
for wg in axis.ALL_PARTITIONS:
    try: print(wg, axis.neo4j_instance(wg))
    except axis.UnassignedInstance: pass
"
```

Unassigned partitions raise `UnassignedInstance`. Check declarations before
connecting to the selected partition's graph.

Use names from the registry, including Compose project prefixes where
declared. For example, RAN1 uses `neo4j-tdoc` and `TSG_RAN` uses
`neo4j-tdoc-tsgran`.

The provisioning tool checks container status, image, running user, bind
mount read permissions, volumes, and port mapping. It uses `apoc.load.json` to
verify that an actual mounted file is readable along the load path.

```bash
python3 scripts/common/infra/provision_neo4j_instance.py --wg RAN1 --phase 1 --verify-only
```

### Qdrant Instance

- One instance on port 6333 (REST) and 6334 (gRPC).
- Container name `qdrant`.
- The `qdrant_prefix` in `axis.WG_REGISTRY` distinguishes partitions.
  Register new collections both there and in `embedding_registry`.

---

## Qdrant Collection Coverage

Read coverage and point counts from the active instance. Both depend on the
user's selected scope and load state.

```bash
# Collections
curl -s http://localhost:6333/collections \
  | python3 -c "import json,sys;[print(c['name']) for c in sorted(json.load(sys.stdin)['result']['collections'], key=lambda c: c['name'])]"

# Number of points in a collection
collection=ran1_ts_sections  # Choose a collection from the list above
curl -s "http://localhost:6333/collections/${collection}" \
  | python3 -c "import json,sys;print(json.load(sys.stdin)['result']['points_count'])"
```

Compare the WG's collection list and point counts with the build scope and
phase validation results.

---

## Quick Reference Paths

The table indicates placement and filenames. Use `axis.tree_path()` to
construct actual paths, with `{TSG}`, `{WG}`, and `{P}` set for the run.
See Step 1 for adding a working group. Partition names in examples describe
current assets rather than restrictions of the layout.

Runtime assets are generated under the partition where work runs. Consult the
actual environment to see which files have been created.

| Component | Location |
|:---------|:-----|
| CQ dataset | `logs/tsg/{TSG}/formal/{WG}/phase-{P}/cq_test_dataset.json` |
| CQ results | `logs/tsg/{TSG}/formal/{WG}/phase-{P}/cq_cypher_results.json` |
| TTL schema | `ontology/schema/tdoc-ontology.ttl` (shared across partitions) |
| Base domain synonyms | `ontology/config/domain_synonyms_base.json` (shared) |
| Company aliases | `ontology/intermediate/tsg/{TSG}/formal/{WG}/phase-1/company_aliases.json` |
| Phase-10 pipeline config | `scripts/tsg/{TSG}/formal/{WG}/phase-10/config/pipeline_config.json` |
| Phase-10 state (default configuration) | `logs/tsg/{TSG}/formal/{WG}/phase-10/incremental_state.json` |
| Phase-11 state (default) | `logs/tsg/{TSG}/formal/{WG}/phase-11/phase11_state.json` |
| Qdrant load log | `logs/tsg/{TSG}/formal/{WG}/phase-{P}/qdrant_load.log` for the WG and phase loaded |
| Email path contract | `scripts/tsg/RAN/email/common/phase-0/common.py` (§8) |
| Email ontology schema | `ontology/schema/email-ontology.ttl` and `email-ontology-shapes.ttl` |
| Email phase measurements | `logs/tsg/{TSG}/email/{WG}/phase-{P}/` |
| Feature planning entry point | `docs/capability/feature-planning/README.md` (shared across TSGs) |
| Feature planning layer reference for tools | `docs/capability/feature-planning/steps/layer_axis_map.yaml` |
| Feature planning terminology for readers | `docs/capability/feature-planning/steps/glossary.md` |

The same state paths under `logs` apply when the repository's default settings
are explicitly selected. With an external user configuration, Phase-10 uses
`incremental_state.json` beside that config. Explicit state path options and
`phase11.state_file` take precedence over defaults. Reading state does not
move or write a state file.

---

## Adding a Working Group

Use this checklist to create a new partition for a WG in an existing or new TSG.

### Step 1: Create Directories

Call `axis.tree_path()` to resolve paths in code. `TREE_LAYOUT` in
`axis.py` defines the grammar. These examples show what to create and when.

- [ ] `data/corpus/tsg/{TSG}/formal/{meetings,change-requests,TS,TR}/{WG}/{source,derived}/` when receiving data.
- [ ] `ontology/input/tsg/{TSG}/formal/{meetings,TS,TR,CR}/{WG}/`.
- [ ] `ontology/output/tsg/{TSG}/formal/{parsed_reports,parsed_ts,parsed_tr,parsed_cr,tables,figures,charts}/{WG}/` by phase.
- [ ] `ontology/output/tsg/{TSG}/formal/instances/phase-{N}/{WG}/` by phase. This tree places phase before WG.
- [ ] `scripts/tsg/{TSG}/formal/{WG}/phase-0/{meetings, change-requests, TS, TR, transform}/`.
- [ ] `scripts/tsg/{TSG}/formal/{WG}/phase-{1~11}/{function}/` as phases begin.
- [ ] `scripts/tsg/{TSG}/formal/{WG}/phase-10/config/pipeline_config.json` when Phase-10 starts.
- [ ] `logs/tsg/{TSG}/formal/{WG}/phase-10/incremental_state.json` on the first default state save.
- [ ] `logs/tsg/{TSG}/formal/{WG}/phase-11/phase11_state.json` on the first default state save.
- [ ] `docs/tsg/{TSG}/formal/{WG}/phase-{0~N}/` as work progresses.
- [ ] `logs/tsg/{TSG}/formal/{WG}/phase-{0~N}/` once there is output.

### Step 2: Set Up Docker Infrastructure

- [ ] Add the Neo4j record to `WG_REGISTRY` in `axis.py` with Bolt and HTTP
  ports, data and logs volume names, and the import root. Check both the
  registry and host port usage before assigning ports.
- [ ] Start with `python3 scripts/common/infra/provision_neo4j_instance.py --wg {WG} --phase {N}`.
  Provision after the phase outputs exist, since an empty or missing mount
  source is refused. Then run `--verify-only` to compare declarations with
  runtime details and read a mounted file.
- [ ] For a vector phase, register collection families and the embedding model.
  Consult `axis.qdrant_collections({WG})` for names. RAN1 examples include
  `ran1_{tdoc_chunks,ts_sections,cr_chunks,tr_sections}`.

### Step 3: Name Configuration Files

- [ ] Create `ontology/config/tsg/{TSG}/formal/{WG}/domain_keywords.json`.
- [ ] Create `ontology/config/tsg/{TSG}/formal/{WG}/cr_domain_index.json`.
- [ ] Create `ontology/config/tsg/{TSG}/formal/{WG}/section_domain_mapping.json`.
- [ ] Create `ontology/config/tsg/{TSG}/formal/{WG}/tr_new_domains.json`.
- [ ] Create `ontology/config/tsg/{TSG}/formal/{WG}/domain_synonyms.json`.
- [ ] Create `ontology/intermediate/tsg/{TSG}/formal/{WG}/phase-1/company_aliases.json` and relevant companion files.

### Step 4: Write the Design Specification After Prescanning

Follow this order for each phase. The prescan and checklist are prerequisites
for writing the actual spec.

- [ ] Perform the Phase-0 preliminary investigation
  (`docs/tsg/{TSG}/formal/{WG}/phase-0/{wg-lowercase}_pre_research.md`).
- [ ] Run the prescan,
  `python3 scripts/common/validation/prescan_corpus_shape.py --wg {WG} --phase {P} --reference {reference WG}`.
  - For Phases 3, 4, 5, and 6, also pass `--consumer {pipeline WG}`.
    `--wg` is the data WG, `--consumer` the WG that defines the reading rules,
    and `--reference` the WG used for comparison under those rules.
  - The scanner writes `logs/tsg/{TSG}/formal/{WG}/phase-{P}/prescan_corpus_shape.json`
    according to the path grammar.
  - Record differences from the reference WG and recommended classes and links.
- [ ] Add a `{WG}×phase-{P}` row to
  `docs/common/process/spec_writing_process_checklist.md` with findings,
  differences, and the affected step.
- [ ] After those three steps, write the spec in
  `docs/tsg/{TSG}/formal/{WG}/phase-{N}/design-spec/`.
- [ ] Complete all checks in the `spec_writing_process.md` validation table
  and clear `spec_residue_audit.py --strict` and `wg_defaults_audit.py --strict`
  with zero findings.
- [ ] Begin implementation once validation passes.

Use the prescan to understand WG-specific data and interpretation before
deciding how much shared code applies. Reuse modules for equivalent input,
branching, and output contracts. Give meaningful differences dedicated WG adapters
and checks. Carry forward only assumptions that apply to the new WG.

> Run the prescan and record evidence for the WG and phase in
> `spec_writing_process_checklist.md` before writing the design.
> Where historical evidence is incomplete, use the review procedure in the checklist.

---

## Patterns to Avoid

### Function-First Suffixes

```
# Previous layout
scripts/phase-1/jsonld-RAN1/
scripts/phase-1/jsonld-RAN2/
scripts/phase-1/jsonld-RAN3/

# Working group before phase
scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/
scripts/tsg/RAN/formal/RAN2/phase-1/jsonld/
scripts/tsg/RAN/formal/RAN3/phase-1/jsonld/
```

A function-first layout makes readers search several directories for one WG.
It also isolates WG-specific functions such as `validation-RAN1` and creates
another top-level directory for each function in a new partition.

### Implicit Default Partition

Name the WG explicitly in WG-specific paths and collections.

```
# WG not identified
scripts/phase-1/jsonld/
ontology/config/cr_domain_index.json
Qdrant collection: tdoc_chunks

# Explicit partition
scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/
ontology/config/tsg/RAN/formal/RAN1/cr_domain_index.json
Qdrant collection: ran1_tdoc_chunks
```

The partition path for `cr_domain_index.json` includes RAN1, so it needs no
`_ran1` suffix (§2). The fix is placement. Naming each partition consistently
avoids treating one WG as the implied default and keeps existing paths valid
when a new TSG is added. Phase-0 has followed the `{WG}/` pattern from the start.

### Inconsistent Case

Use the conventions in §2. Examples outside the convention include an
uppercase suffix like `_{uppercase WG}.json`, a lowercase WG directory like
`{lowercase wg}/`, or mixed case like `Ran1`.

---

## Related Documents

- WG data and TDoc numbering: [WG Report Naming Patterns](../../tsg/build/phase-0/wg_report_naming_patterns.md)
- Shared Phase-0 guide: [Collection Guide](../../tsg/build/phase-0/README.md)
- Design spec writing: [Specification Writing Process](../process/spec_writing_process.md)
- Implementation and deployment rules: [SPECTRA Operating Rules](../process/spectra_operations_rulebook.md)
- Documentation: [Documentation Writing Process](../process/docs_writing_process.md)
- Queries: [Query Standards](../../capability/answer/standards/query_standards.md)
- Names: [Naming Conventions](naming_conventions.md)
- Feature planning layout and outputs: [Feature Planning README](../../capability/feature-planning/README.md)

---

## Change History

Review completed layout changes in Git with
`git log --follow -- docs/common/standards/directory_structure_guide.md`.
