# Shared tools in `scripts/common/`

**English** · [한국어](../../../../../scripts/common/README.md)

This directory holds modules, validators, and build runners shared across TSGs or capabilities. The tables cover all entries in this directory. Update them when adding or moving files or directories.

See `docs/common/standards/directory_structure_guide.md` §1 and §3 for directory conventions. Place this directory directly under `scripts/`. Each PC creates its own execution logs in its local working path.

## What belongs here

`axis.FUNCTIONAL_AXES["common"]` defines a common tool as one used by **at least two workflows**. Tools specific to a capability or TSG belong under that capability or `scripts/tsg/{TSG}/…`.

## A. Shared modules imported by other directories

| Directory | Contents |
|---|---|
| `common/` | `axis.py` defines the directory layout. The package also provides shared chunking, embedding, credentials, file I/O, and transport settings, with standalone tests. See the [shared module inventory](common/README.md) for file-level roles and retention rationale. |
| `llm_quality/` | Search result reranking, cache hashing, and cache consistency checks. See the [search quality tools](llm_quality/README.md) for commands and validation scope. |

## B. Checks and audits for repository data and documentation

| Directory | Contents |
|---|---|
| `data-integrity/` | Data, code, and path integrity checks. See `run_all_integrity_checks.py` for the set run together. |
| `validation/` | Consistency between specifications and code, validation of data, ontology, vector DB, and knowledge graph, and audits of evidence for TR impacts. See the [validation guide](validation/README.md) for each tool's scope and commands. Ontology validation uses the `ontology_verification/` package. |
| `cq/` | Competency-query (CQ) tools in `workflow/` and `data-quality/`, including candidates, tier 2–4 generation, search relevance evaluation, and `run_all`. |

## C. Data pipelines

| Directory | Contents |
|---|---|
| `corpus-collection/` | Standalone collection project. Its email thread builder `08_build_threads.py` is listed as a producer in `check_derived_slot_accountability.py`, and `bootstrap/stages.yaml` names the project as the producer of CR originals. The project supplies collection and regeneration paths. Configure originals, logs, and scheduled jobs locally. Follow both its `COLLECTION_RULES.md` and the repository-wide rules. |
| `ontology/` | Shared ontology loaders, source evidence, RDF mappings, and audits. See [ontology tools](ontology/README.md) for their scope and retention rationale, and [shared RAN classifiers](../tsg/RAN/formal/common/README.md#classification-tools) for WG-specific classType and clause labels. |
| `bootstrap/` | Environment preparation, source collection, ordered Phase execution, installation checks, and internal release preparation. `stages.yaml` orders the existing Phase scripts, and the runner and checks use the same stage resolution. This tool serves every RAN WG and TSG RAN. See the [build runner guide](bootstrap/README.md) for file-level roles and retention rationale. |

## D. Runtime management

| Directory | Contents |
|---|---|
| `infra/` | Builds the Neo4j and Qdrant environments with `provision_neo4j_instance.py` and `qdrant/docker-compose.yml`. The provisioner checks WG ports, mounts, permissions, and connectivity, and stops before loading if the environment differs from the settings. |

## Tools located elsewhere

- TSG- or WG-specific tools live in `scripts/tsg/{TSG}/…`.
- The question-answering pipeline lives in `scripts/capability/answer/`.
- The feature-planning pipeline lives in `scripts/capability/feature-planning/`.

## Directories with their own README

`bootstrap/`, `common/`, `corpus-collection/`, `cq/`, `data-integrity/`, `llm_quality/`, `ontology/`, and `validation/` have their own `README.md`, as does `validation/ontology_verification/`. This overview lists what is available. The per-directory READMEs explain how to use and why to keep each file. See the retention requirements in [the record-keeping standard](../../../common/standards/record_keeping_standard.md) §1.1.

For a directory without a README (`cq/data-quality`, `cq/workflow`, `infra/`, or `validation/ontology_verification/checkers`), its entry in the parent reference serves as its retention rationale. Section 1.1 requires the rationale in either location.
