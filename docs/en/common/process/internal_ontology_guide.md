# Building a local ontology from source documents

**English** · [한국어](../../../common/process/internal_ontology_guide.md)

SPECTRA downloads official source documents on each PC, extracts their structure, and builds a knowledge graph and semantic search store.
The core of the build is tracing graph items, relationships, and retrieved passages back to their sources.
This guide explains **the build paths and how to add properties and relationships for your own work**.
For initial installation commands, follow the [internal installation guide](internal_install_guide.md); the authoritative stage order is
[stages.yaml](../../../../scripts/common/bootstrap/stages.yaml).

Run the commands below from the repository root used for the current build. Keep `PY` set to
the absolute path of the installation Python specified in the installation guide. Use the same `PY` in
the small-sample check's `source_only_work_root`. In a new terminal, follow the working-directory and Python
setup in [installation guide §5.1](internal_install_guide.md#51-%EA%B3%B5%EC%8B%9D-ts-%ED%95%9C-%EA%B0%9C%EB%A1%9C-%EC%B2%98%EC%9D%8C-%EA%B2%80%EC%A6%9D%ED%95%9C%EB%8B%A4).

| What you need to do | Where to start |
|---|---|
| Understand how sources become a KG and Vector DB | Build paths and ontology definitions below |
| Prepare relationship-review inputs from your own sources | [Prepare review inputs from your own sources](#prepare-review-inputs-from-your-own-sources) |
| Add properties and relationships and check a small example | [Extend properties and relationships](#extend-properties-and-relationships) |
| Review and update the incorporation evidence for a new TR | [Update TR impact inputs and evidence](#update-tr-impact-inputs-and-evidence) |

## Terms to understand first

| Term | Meaning in SPECTRA | Example |
|---|---|---|
| Source document | Material downloaded from an official site | Meeting ZIP, TS/TR document, CR, email |
| Parsing | Extracting items, structure, and identifiers from sources | Extracting document metadata, specification clauses, tables, and references |
| Ontology | A design defining item types, properties, and relationships | TDoc, Meeting, Section, and their links |
| Instance | A concrete item obtained from a source | A particular meeting, contribution, or version of a clause |
| JSON-LD | A structured file format for parsed items and relationships | An intermediate artifact validated before graph loading |
| RDF | Representing knowledge as subject–predicate–object statements | A triple describing a document's relationship to a meeting |
| IRI | A name identifying an item, property, or relationship | An identifier for a class or relationship |
| KG | A knowledge graph storing instances and relationships | Neo4j nodes and relationships |
| Embedding | A numerical vector representing the meaning of a source passage | A 1024-dimensional vector produced by local bge-m3 |
| VDB | A semantic search store containing vectors and source identifiers | A Qdrant collection |
| payload | Fields stored with a vector, such as text and provenance | Document/clause identifiers and source text |
| SHACL | Rules expressing graph structure and property constraints | Checking required properties, relationships, and value types |
| CQ | A validation question the built knowledge should be able to answer | A query and acceptance conditions about a meeting, document, or relationship |
| Reviewed assertion | A relationship or judgment checked against its source, with a review record | The assertion and evidence that “this Feature uses this Procedure” |
| Execution receipt | A record identifying the inputs and execution results | File paths, SHA-256, check results, and loaded scope |

SHA-256 is a hash identifying file content and allowing changes to be checked.

Ontology definitions are distributed with the code. The actual Neo4j and Qdrant data are
generated from sources downloaded on the installation PC. Even with the same code, the generated scope depends on
the selected WGs, meetings, specification versions, and collection time, so keep the scope and provenance records together.

## Build paths

```mermaid
flowchart TD
  A["Meeting lists and WG specification mappings"] --> B["Download public sources"]
  B --> C["Extract archives and convert documents"]
  C --> D["Parse material"]
  D --> I["Graph loading inputs"]
  I --> E["Neo4j relationship graph"]
  D --> J["Text chunks for retrieval"]
  J --> F["Local bge-m3 embeddings"]
  F --> G["Qdrant semantic search"]
  E --> H["Evidence retrieval by the approved agent"]
  G --> H
```

Graphs and vectors are built from the same sources, and evidence is retrieved from both stores.

Source types include meeting TDocs and final reports, TS, TR, CR, and email. Meeting documents and lists become
build inputs through Phase 0 collection, archive extraction, and conversion. The TS parser reads downloaded and converted
artifacts under `data/corpus`. TR inputs go through a preparation stage that connects the relevant sources to specification-specific inputs.
Parsed results, KGs, and vector files from an existing PC are not used as inputs to this path.

### WG-specific loading inputs and version coverage

TS for RAN1–3 and TR for RAN1–4 are generated as JSON-LD before loading. RAN4/RAN5 TS loads
release-explicit `parsed_ts` JSON directly; RAN5 TR and CR load `parsed_tr` and `parsed_cr` JSON
directly. Although intermediate formats differ, every path checks the actual loader input before building.

| Target | Actual loading input | Material read by build SHACL |
|---|---|---|
| RAN1–3 TS and RAN1–4 TR | Generated JSON-LD | That JSON-LD |
| RAN4/RAN5 TS and RAN5 TR/CR | `parsed_ts`, `parsed_tr`, or `parsed_cr` JSON | Validation RDF constructed from the same input |
| Shared Spec hub connection check | Phase 1 `specs.jsonld`/`releases.jsonld` and Phase 3 inputs | RDF connected by specification and Release |

For RAN4/RAN5 TS, the existing `p3.release_integrity` compares clause, table, and figure identifiers,
references, and version consistency. The shared SHACL gate constructs validation RDF from the same `parsed_ts` input,
representing the clause hierarchy, specification membership, references, and bidirectional table/figure relationships handled by the actual loader.
The document-local value and Spec hub connection profiles described below are applied to this RDF.
Check `files` and `profile` in the result for the input paths and applied profiles.
A full cross-file SHACL audit and comparison against the actual DB graph are
performed separately.

Historical release expansion for TR is currently provided for RAN1, RAN2, RAN4, and RAN5. RAN3 TR uses
the latest-document path. To extend RAN3 to historical TRs, implement release-source selection, clause identifiers,
graph loading, vector payloads, and release retrieval filters together, and check a small version-comparison example.
CQ files define validation questions; check each PC's build/query results for the WGs and scope actually executed.

### How are the graph and vectors connected?

For example, when asked about a particular specification clause, SPECTRA finds related source passages in Qdrant,
then uses their document/clause identifiers to query structure and relationships in Neo4j. The approved agent compares
source passages with clauses, versions, and conditions to write the result, and records retrieval and citation evidence in the execution receipt.
This example explains the processing approach; follow the [user manual](internal_user_manual.md) to actually run a question and check its result.

Identifiers in Qdrant payloads and Neo4j provide the connection. A graph alone supports relationship queries,
and vectors alone support passage retrieval, while the SPECTRA answer workflow retrieves actual evidence from
both stores. Build completion is checked through stage validation results as well as node and vector counts.

## Where ontology definitions live and what they mean

Definitions for formal material are in [tdoc-ontology.ttl](../../../../ontology/schema/tdoc-ontology.ttl), and structural constraints are in
[tdoc-ontology-shapes.ttl](../../../../ontology/schema/tdoc-ontology-shapes.ttl).
Email uses [email-ontology.ttl](../../../../ontology/schema/email-ontology.ttl) and
[email-ontology-shapes.ttl](../../../../ontology/schema/email-ontology-shapes.ttl).
Consult these files and the relevant WG/Phase design for detailed properties and relationships.

The build runs input structure checks, SHACL checks, and stage-specific CQs.
`p4.jsonld.validate` and `p5.jsonld.validate` compare actual CR/TR loading inputs against the material for RAN1–RAN5.
They distinguish WG-specific JSON-LD from RAN5's direct JSON paths, checking missing selected documents,
out-of-scope material, duplicate identifiers, bidirectional CRPack/clause/specification references, TR impact lists, and source evidence.
RAN1 also continues to run its existing detailed checks. These structural checks run before loading;
the WG's subsequent CQs establish whether the selected material can actually be retrieved.

For formal material,
`p1.shacl`, `p3.shacl`, `p4.shacl`, and `p5.shacl` read the selected WG's actual loading inputs in small batches.
Results are saved as `shacl-local-values.json` in the relevant WG/Phase logs.

> **Reading SHACL results:** Build gates check document-local value constraints and Spec hub/Release connections.
> Cross-file relationships, logical constraints, and SPARQL constraints involving other classes are checked separately with
> `validate_ontology.py --check shacl` below. Record these two check results separately.

Build SHACL for formal material checks **document-local value constraints** and the **Spec hub connection contract**.
It applies required fields, allowed values, data types, and relationship identifier (IRI) conditions from local shapes, and checks the types of schema-declared properties.
The default batch size is 250 items. Results record the applied profile, input files, target counts,
and the types/counts of constraints to check in a cross-file audit. A Phase 4 Section document is a partial document
updating an existing clause's `modifiedByCR` relationship; required specification membership is therefore checked
in Phase 3, which reads complete clause inputs. Shapes added for core classes such as documents, meetings, and organizations
check IRI identifiers and the types of provided identifying properties. The metadata provided by each generator follows
the existing parser/loading contracts.

`p3.shacl` also connects actual Phase 1 `specs.jsonld`/`releases.jsonld` to Phase 3
Spec variants. The specification and Release targets for the selected TS must exist in Phase 1 outputs.
If a connection target is missing, check the selected scope and reference generation results, then rebuild.
The validator stores generated RDF identifiers, types, and specification metadata in temporary SQLite,
then reads one Spec and its hub/Release as a small RDF bundle. It does not supplement missing targets from sources or a DB.
It executes the original `SpecHybridShape`/`InReleaseOfHubTargetShape` `sh:class`, `sh:xone`, nested rules, and
SPARQL conditions unchanged to block missing hubs, wrong classes, mixed roles, specification-number mismatches, and Release-name
mismatches. Duplicate `(specNumber, specRelease)` pairs are checked through a temporary index spanning the entire input set.
The result's `connected_spec_hubs` records the applied shapes and counts of checked Specs and variants.
The temporary index is cleaned up on both success and failure.

The small smoke check also passes specification/Release values read from the TS cover to the actual Phase 1 reference generation function,
publishes canonical JSON-LD, and calls the shared production loading function. Immediately after Phase 3 loading,
the `graph-contract` stage rechecks actual DB hub/Release identifiers and connections.
Meeting-list parsing is a separate scope; manual Cypher supplementation of Specs/Releases in the validation DB is not used.

To compare cross-file relationships, logical conditions, and SPARQL constraints involving other classes,
prepare connected RDF inputs and run the [ontology validator](../../reference/scripts/common/validation/ontology_verification/README.md).
Set `SPECTRA_RDF_DATA` below to the actual RDF file path containing relationship targets from the same WG and version.

```bash
SPECTRA_RDF_DATA=''  # Path to the connected RDF input
"$PY" -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data "$SPECTRA_RDF_DATA"
```

This full SHACL check uses local schemas, shapes, and RDFS inference, and records input statement counts and
target counts per rule. Record formal build `document-local-values`/`connected-spec-hubs` acceptance and full SHACL acceptance
separately. Empty input or zero validation targets fail so that input readiness can be checked.

For email, immediately after normalization, `email.p0.shacl` constructs per-thread RDF including messages and senders,
and runs the complete email structural shapes. Properties and identifiers use the actual E-1 loader's shared conversion function.
Results are saved as `shacl-structure.json` in the WG's email Phase 0 logs.
Property and state conditions for `ANCHORS` linking email and formal material are checked by the E-1 loader and email CQs.

`email:companySurface` is an optional property preserving the source spelling of a sender's affiliation. The default E0/E1
path preserves the raw sender text (`sender_raw`); it does not separately extract a company spelling into this property.
To use it in your work, define confirmed source spellings and extraction rules, and extend normalization, loading,
SHACL, and CQs together. Follow [the property/relationship extension procedure](#extend-properties-and-relationships) below to
update E0 normalization, the WG's E1 loader, and email CQs together. Do not populate a company by inference from
the address domain alone.

| Knowledge axis | What it connects |
|---|---|
| Meetings and contributions | Meetings, agendas, TDoc/CR/LS, submitting organizations, and contacts |
| Meeting decisions | Decisions extracted from reports and their related documents/agendas |
| Specification structure and document information | TS versions, clause hierarchies, tables, figures, and references; TR document numbers, titles, and Releases. TR text is searched through the VDB |
| Change requests | CRs and their target specifications, meetings, and related sources |
| Email | Messages, threads, participants, and related document identifiers |
| Domains and Features | Evidence links between specification clauses, domain entities, and feature composition |

**The email path in a full integrated build** follows construction of Specs and Contacts from formal material. E-1 checks source-message
required fields, duplicate IDs, senders, and name links to existing Contacts before loading nodes and relationships
from the validated inputs. If no Contact matches the senders, check the required meeting material and names.
E-2 compares input-text and embedding-result counts before loading vectors.
Updating specification anchors also compares identifying information for each thread's target points; prepare
anchor material for new threads first. Stage success is established by check results for the selected source scope.

**A bounded build of selected messages uses a separate email-only (E-only) path.** It builds the selected messages' text,
senders, and threads into an independent KG/VDB without formal-material Specs/Contacts, while keeping
the formal document graph empty. Selection conditions and checks follow
[installation guide §5.2](internal_install_guide.md#52-select-the-data-for-your-work).

Domain entities include `RRCParameter`, `CapabilityItem`, `Procedure`, `PerformanceRequirement`, and
`ConformanceTest`, with evidence links to `Feature` composition. Entities connect to specification clauses through
`definedInSection`/`hasEntity`. Feature relationships such as `usesIE`, `hasCapability`,
`hasProcedure`, `hasPerfRequirement`, and `hasConformanceTest` follow the meanings in
[the operations rulebook](spectra_operations_rulebook.md) §4 and the relevant designs.
To change relationship target counts (cardinality), classes, or properties, follow the schema extension procedure below.

### Evidence to retain when confirming relationships

Review records for core relationships use `EvidenceAssertion` and `EvidenceFragment`.
Document-specific decision dispositions use `DecisionDisposition`; Feature composition/encoding relationships use
`FeatureAssertion`; and TR incorporation claims use `TRImpact`. Record the review status and method,
source file SHA-256, exact location, and quotation together, and compare them again during generation/loading.
When the source cover and official specification identification differ, compare the official archive/registry information with
the downloaded source on your own PC.
Use the [source identity review template](../../../../ontology/config/tr_source_identity_resolutions.example.json) to
record actual source SHA values, official observations, and text evidence in local `tr_source_identity_resolutions.json`.
The distributed template has an empty `resolutions` list; review again whenever the source changes.

**RAN1 reported agendas.** TDoc registered agenda membership (`belongsTo`) and the agenda under which a report discusses it
(`reportedUnderAgenda`) preserve their respective source contexts. For an initial build, prepare validated parent agendas from the selected report
before fixing expected counts. Reported agendas and their evidence assertions/fragments are linked in one transaction
during role loading.
Candidates with unresolved agendas are stored as evidence under review when the actual target exists. Candidates without a target yet
are retained in `role_agenda_evidence.jsonld` with source location, quotation, and SHA; check
the load result's `deferredIds`, `deferredReason`, and `evidenceArtifactSha256`. Only confirmed claims create actual
`REPORTED_UNDER_AGENDA` relationships, and missing or duplicate confirmed targets are checked before loading.
This design is an application assertion model inspired by
[PROV-O's qualified relationship pattern](https://www.w3.org/TR/prov-o/#description-qualified-terms).
`assertionPredicateIRI` is a literal representing the IRI of the relationship under review;
the loader separately creates the actual relationship for a source-validated claim.

**RAN2 capability source rows.** `p7.aux` prepares row inputs from the selected TS 38.306 source.
On its first run, it compares the cover version, actual owning clause, physical table, and row/column locations to
automatically generate `ontology/input/tsg/RAN/formal/TS/RAN2/capability_source_rows.json`.
Joint definitions in a table preserve the entire row and link each source name through `capability.members`.
The scope of NOTEs following rows is pinned in the distributed
[`capability_source_note_scopes.json`](../../../../ontology/config/tsg/RAN/formal/RAN2/capability_source_note_scopes.json)
using the source SHA, table XML SHA, NOTE text SHA-256, physical row, and source names. This configuration applies to the reviewed
TS 38.306 Rel-19 version; for multi-row NOTEs in a new version, review that source and add scope configuration
before building. The configuration path/SHA is also recorded in the receipt so the same inputs can be revalidated.
After comparing this record to the actual source again, the process creates and loads an empty capability collection; when resuming
with the same inputs, it reuses existing text vectors. If the selected version differs from the existing record, it requests review
and preserves existing material. On failure, it restores this operation's vector points and files; the receipt's
`createdEmptyCollectionRetained` indicates whether the initially created empty collection was retained.

**Feature composition relationships.** Check the catalog's common concepts and source-validated assertions separately.
`load_feature_grounding.py --wg RAN1 --apply` loads assertions after comparing actual endpoint nodes and
available evidence in that graph. Check the receipt's `resolutionScope`,
`sourceFragmentsValidated`, `sourceValidatedAssertions`, and `scopeExcludedAssertions` for the scope validated/loaded
in this run. Out-of-scope assertions retain reasons and missing-evidence paths; missing selected-WG sources
or a SHA/quotation mismatch in a source used by the run causes failure.
Record the definitions of the 22 Features in the default catalog separately from the assertions source-validated in this run.
For a personal catalog, update `ontology/config/feature_catalog.yaml` entries and the local review inputs below
together. The loader checks the graph against the current catalog's item count; each item's
definition and relationships must match the evidence reviewed in your sources.
`build_feature_grounding.py` is a dedicated generator using reviewed source locations for the default catalog.
For a personal catalog, prepare local review inputs with the templates below, then load and validate them.
If the existing graph contains Feature assertions outside this run's validation scope, execution stops before writing.
Restore their reviewed sources or prepare the selected scope in a separate empty graph.
Full loading without arguments and `verify_feature_grounding.py` form a separate completion-check path
using all WGs and the complete reviewed sources. Follow [installation guide §5.2](internal_install_guide.md#52-select-the-data-for-your-work) for the actual build scope and prerequisites.

### Prepare review inputs from your own sources

Each PC creates its own source text, parsed instances, and provenance review results. The following
`.example.json` files under `ontology/config/` are **empty input templates**. For actual review inputs, use local
paths without `.example`; the distribution's `.gitignore` excludes those paths.

| Example template | Inputs to prepare with your AI |
|---|---|
| `feature_grounding_assertions.example.json` | Review feature composition relationships in selected sources and write assertions with actual nodes, versions, locations, SHA values, and exact quotations |
| `procedure_source_assessments.example.json` | Compare your clauses against sources to assess document roles, whether they are actual procedures, and the evidence |
| `ts_source_context_scopes.example.json` | Review the roles and scope of your TS paragraphs, tables, and clauses |
| `tr_source_identity_resolutions.example.json` | Compare official material and record exceptions when cover and official identification differ |
| `tsg/RAN/email/common/e5_direct_channel_questions.example.json` | Prepare questions to validate against your email sources, including message identifiers, body SHA, quotations, and judgment evidence |

Ask the AI: “Compare the [sources/versions] I downloaded to assess [relationships/procedures/questions], and write
review inputs using confirmed facts and quotations. Leave items that the sources cannot establish pending review. Run the relevant
loader/validator on the completed inputs to check the schema, source SHA, quotations, and both relationship endpoints, and report the results.”
Empty templates do not contain review results from the original development PC.
While preparing personal review inputs, mark confirmed Feature relationships and fine-grained Procedure types as pending review.
Check completion of basic clause/text construction separately from completion of these review functions.
After filling the review inputs, rerun the relevant generation, loading, and CQs; confirm completion using actual results from this PC.
The catalog change history `feature_catalog_evidence.json`, which contains existing source quotations, is also local material.

**Procedure review draft.** You can start with a small chunk file generated on this PC. Input is a JSON chunk list
or `{"chunks": [...]}` with actual `chunkId`, text, specification, clause, title, and version.

```bash
"$PY" -B scripts/common/ontology/procedure_evidence.py \
  --wg RAN1 --input "my-local-chunks.json" --release Rel-19 \
  --output logs/common/bootstrap/my-procedure-review-draft.json
```

Replace `my-local-chunks.json` with the actual path and match `--release` to the source version.
This command preserves existing files and leaves the new draft's `unitKind`/`verdict` as `pending`.
Have the AI review actual sources and write roles, procedure judgments, review methods, and reasons, then incorporate them into local
`procedure_source_assessments.json` and check entity loading and related CQs.
To confirm an individual procedure, set `unitKind` to `individual_protocol_procedure` and `verdict` to
`confirmed_procedure`. For other document roles, record the corresponding `unitKind` with a
`reclassify_source_unit` judgment. The loader checks duplicate review entries, empty quotations/judgment reasons,
and SHA, version, or quotation-location differences against source chunks. If a new source differs from the chunks used during review,
that entry returns to pending review.

**Validate RAN1's E5 direct query channel.** Write question JSON using your own source emails.
Record the SHA output by `--question-digest` in `provenance.questions_sha256`, then
run source checks with `--check-review`.

```bash
"$PY" -B scripts/tsg/RAN/email/common/phase-5/prepare_direct_channel_probes.py \
  --question-digest ontology/config/tsg/RAN/email/common/e5_direct_channel_questions.json
"$PY" -B scripts/tsg/RAN/email/common/phase-5/prepare_direct_channel_probes.py --check-review
```

Link each question to message/thread identification, actual body SHA, and an exact quotation. The `--check-review`
field `local_review_source_verified` reports source-input checks; vector measurement and CQs follow afterward.
Fix questions and expected judgments before measuring, and record actual CQ results. New review inputs are included in bootstrap
execution identity, so complete E0 retrieval, normalization, and review before a full run.

### Maintain graphs, vectors, and review evidence together

The Resolution vector channel is synchronized against identifiers and text in the current graph.
`"$PY" -B scripts/common/ontology/reconcile_resolution_vectors.py` computes differences across all five WGs
read-only; `--apply` first preserves payloads/vectors to be replaced, then applies changes.
Vectors with unchanged actual text are reused within the same collection space; new text is encoded with the declared local encoder.
After checking all target chunks in the current graph, it removes previous-generation vector points and
records before/after baseline data hashes, foreign-key checks, and text consistency for each execution.
After the text generation changes, `--anchors-only --apply` on the same runner searches all email chunks
again to update Resolution candidate links and cosine scores. It reuses E-3's existing
tie-breaking order and measured cutoff policy, preserves all prior links and input-generation
hashes, and compares targets, counts, and properties within each WG transaction.

`"$PY" -B scripts/common/ontology/audit_live_semantics.py --output <result-path>` checks,
read-only, the class roles and functional target counts of every edge/data property across RAN1–5 and TSG_RAN.
A source-level `SourceUnit` represents document roles such as message definitions, ASN.1 modules, or procedure collections,
and links to the corresponding source clause through `sourceUnitInSection`.

Reviewed relationships are maintained with their source versions. Phase-11 TS replacement and historical-release migration tools
use `ts_source_bindings.py` to check reviewed assertions and individual-entity evidence linked to the relevant clauses first.
Reassess sources before replacing a version with linked review evidence. This check prevents a new version from
automatically inheriting meaning merely because the clause number is unchanged. SourceUnit, candidate impact, and assertion-target relationships
are also included in the list of external relationships to preserve.

## Build file and data locations

| Location | Role |
|---|---|
| `scripts/common/bootstrap/seeds/` | Tracked copies of meeting lists and WG specification mappings |
| `data/corpus/` | Sources downloaded and converted on this computer |
| `ontology/input/` | Build inputs read by parsers |
| `ontology/output/` | Structured instances and loading inputs produced by parsers |
| Neo4j named volume | Instances and relationships for documents, clauses, TDocs, companies, meetings, etc. |
| Qdrant named volume | Local embeddings and payloads containing source identifiers |
| `logs/common/bootstrap/` | Scope, stage state, and validation receipts generated during a build |

Use [axis.py](../../../../scripts/common/common/axis.py) declarations for WGs, document types,
Phases, DB ports, and import paths. Check the axis registry's functions before constructing paths again
in a new feature. Changing graph schemas and cardinality is separate from installation configuration;
build while preserving the existing ontology's meaning.

## Scope and the first build

Follow [installation guide §5.2](internal_install_guide.md#52-select-the-data-for-your-work) for initial-build
WG/meeting selection syntax, material-specific coverage, WG prerequisites, and CQ conditions.
Selected sources define the KG/VDB evidence scope. Build under the same guide's empty-data and independent-DB
conditions, and establish completion through stage validation results. For additional integration conditions in the current source,
see [final acceptance conditions](internal_deployment_readiness.md#%EC%B5%9C%EC%8B%A0-%EC%9E%91%EC%97%85-%EC%86%8C%EC%8A%A4%EC%9D%98-%EC%B5%9C%EC%A2%85-%EC%9D%B8%EC%88%98-%EC%A1%B0%EA%B1%B4).
Follow the [update guide](internal_update_guide.md) to add meetings or versions to an existing DB.

## Extend properties and relationships

You can extend source scope, retrieval methods, and graph representation separately to suit your goals.
First choose what you want to change.

| Desired change | What to change |
|---|---|
| Analyze more meetings/specifications | Collection/update scope |
| Search using familiar terms/aliases | Manual term/synonym configuration |
| Ask new questions or write new reports from the same material | Query, analysis, and output code |
| Repeatedly store/query a new type of fact | Schema and value generation/loading/validation code |

For additional meetings/specifications, follow the [update guide](internal_update_guide.md); for question/writing workflows,
follow the [agent workflow guide](internal_agent_workflow.md). Maintain terms/synonyms of interest in
`ontology/config/tsg/RAN/formal/<WG>/domain_synonyms_base.json` and `domain_keywords.json`,
and common terms in `ontology/config/domain_synonyms_base.json`.
Choose what to change in [manual configuration](../../reference/ontology/config/README.md), then
regenerate and validate using the [vocabulary tools guide](../../reference/scripts/tsg/RAN/domain-vocab/README.md).
To store a new type of fact, extend both the schema and the code generating that fact as described below.

### Small example: document work tags and prerequisite review documents

This example adds one `engineeringTag` string and a `reviewDependsOn` relationship to TDocs.
The relationship direction is **document to review → document to review first**, with zero or more targets.
These values classify personal work; distinguish them from relationships expressing 3GPP approval or normative dependencies.
The names below illustrate the extension method. The supplied small test adds these definitions to a temporary schema.
Before adopting them for actual work, define meaning, provenance, allowed values, and applicable WGs on a separate Git branch.

```mermaid
flowchart TD
  A["TDoc A<br/>engineeringTag =<br/>beam-management"] -->|reviewDependsOn| B["TDoc B<br/>Document to review first"]
```

The tag above is a document property, and the arrow is a relationship between documents. Reflect this meaning
in the schema, inputs, loader, and checks.

```turtle
tdoc:engineeringTag a owl:DatatypeProperty ;
    rdfs:domain tdoc:Tdoc ; rdfs:range xsd:string .
tdoc:reviewDependsOn a owl:ObjectProperty ;
    rdfs:domain tdoc:Tdoc ; rdfs:range tdoc:Tdoc .
```

<a id="schema-version-management"></a>

When adding compatible properties/relationships to the core schema, increment the MINOR version and update
core/shapes `owl:versionInfo`, `owl:versionIRI`, `owl:priorVersion`, and the shapes import together.
Record meaning and impact scope in this guide's schema version/change description as well.
Set domain, range, and cardinality to match source meaning and existing data.
RDFS domain/range are type inference rules; validate actual required values, target existence, and counts through SHACL and
pre-load checks.

| What to change | Current actual path and role |
|---|---|
| Meaning/constraints | `ontology/schema/tdoc-ontology.ttl`, `tdoc-ontology-shapes.ttl`: new property/relationship, string type and maximum one value, target TDoc identification and self-reference conditions |
| Source/user input → instances | RAN1 example: `create_tdoc_instance()` in `scripts/tsg/RAN/formal/RAN1/phase-1/jsonld/03_tdoc_instances.py`: generate new fields from source rows or separately traceable work inputs |
| JSON-LD semantic binding | `scripts/common/ontology/jsonld_context.py`: use `canonical_document()`, which reads datatypes and ObjectProperty declarations from core TTL |
| Neo4j loading | Relevant WG `phase-1/neo4j/01_load_kg.py`: property SET, target lookup/MERGE for `REVIEW_DEPENDS_ON`, and cleanup of prior relationships |
| RDF review | `scripts/common/ontology/rdf_mapping.py`: declared string datatype and `REVIEW_DEPENDS_ON` → `reviewDependsOn` predicate mapping |
| Actual questions/regressions | Relevant WG `phase-1/validation/01_validate_cq_cypher.py`, `phase-10/validation/post_validate.py`, and the Phase Spec/README |

**Shared code reads TTL declarations to connect JSON-LD/RDF datatypes and relationships.
Actual value generation and Neo4j loading are implemented in WG-specific code.** For example, if the generator emits
the following fields, the shared context expands `reviewDependsOn` as an IRI reference rather than a descriptive string.

```json
{
  "@id": "tdoc:R1-fixture-A", "@type": "Tdoc",
  "tdoc:tdocNumber": "R1-fixture-A",
  "engineeringTag": "beam-management",
  "reviewDependsOn": ["tdoc:R1-fixture-B"]
}
```

Add `t.engineeringTag = item['engineeringTag']` to the loader's existing TDoc `SET`, and retain relationship input
as, for example, `_reviewDependsOn = item['reviewDependsOn']`. Look up both endpoints by their existing `id`
to create `REVIEW_DEPENDS_ON`. Preserve the original TDoc's identifying information.
First validate that all input documents and relationship targets exist; within the same transaction,
reconcile the document's prior `REVIEW_DEPENDS_ON` relationships against the new target set.
Stop if a target is missing. Also test applying the same input twice and removing a relationship from the input.
Existing code for other relationship types continues to manage those types.
For multiple WGs, apply the same meaning and constraints to the target WGs' generators, loaders, and validators,
and check differences in WG paths and input fields.

### Run a small extension check

The repository's [extension regression test](../../../../scripts/common/ontology/test_schema_extension.py) extends actual core definitions
in a temporary file and uses two synthetic TDocs to run JSON-LD, RDF projection, existing shapes, and
new SHACL. It leaves actual DBs, downloads, and default TTL unchanged, and cleans up temporary files on exit.
For the first run, use the installation virtual environment's Python as follows.
Run from the installation distribution root. This example is for CPU installation; GPU installation uses `.venv`.
In the small-sample runtime source directory, keep `PY` set to the absolute path of the original distribution's virtual environment.

```bash
PY="${PY:-$PWD/scripts/common/bootstrap/.venv-cpu/bin/python}"
"$PY" -B -m unittest discover -s scripts/common/ontology -p test_schema_extension.py -v
"$PY" -B -m unittest discover -s scripts/common/ontology -p test_jsonld_context.py -v
"$PY" -B -m unittest discover -s scripts/common/validation/ontology_verification -p test_ontology_semantics.py -v
```

The extension test checks valid strings/IRIs and stable identifying information, and rejects multiple tags, incorrect datatypes,
string-valued relationships, unidentified targets, and self-references. For an actual extension, add failure/rerun tests
for generated inputs and Neo4j loading, then check the relevant CQs and this query in a separate small DB.

```cypher
MATCH (t:Tdoc)-[:REVIEW_DEPENDS_ON]->(prior:Tdoc)
RETURN t.tdocNumber, t.engineeringTag, prior.tdocNumber
```

Validate actual generated RDF with SHACL using the command below. Set `SPECTRA_RDF_DATA` to the path
of your generated JSON-LD or Turtle file. The new TDoc shape must be included in
`tdoc-ontology-shapes.ttl`.

```bash
SPECTRA_RDF_DATA=''  # Enter the RDF file path to validate
: "${SPECTRA_RDF_DATA:?Enter the RDF file path}"
"$PY" -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data "$SPECTRA_RDF_DATA" \
  --required-class 'https://w3id.org/spectra#Tdoc' --json
```

Record the accepted scope together with focus counts and violation results.
RDF export URL-encodes original identifiers to preserve distinct targets for spaces/underscores and `/`/the string `%2F`.
If RDF was created by older code, regenerate the entire set with the same export version
before checking relationships and SHACL. For new relationships representing explicit source facts, preserve existing
`EvidenceAssertion`/`EvidenceFragment` source paths,
SHA-256, locations, quotations, and review statuses. For work classifications, preserve the input that assigned the value and its application history
to distinguish them from source facts.

After small checks and the relevant WG CQs pass, [back up](internal_backup_guide.md) your own build,
reapply only the relevant generation/loading operations, and verify actual questions. For changes limited to KG properties/relationships,
apply their impact only. For changes to searchable text, payloads, or chunk boundaries, separately
identify affected chunks/references and follow the [re-embedding policy](../../tsg/build/standards/reembedding_policy.md).

## Update TR impact inputs and evidence

Connect new TR inputs through WG-specific `ontology/input/tsg/RAN/formal/TR/<WG>/tr_impact_mapping.csv`
and `tr_impact_evidence.json` in the same directory. Compare CSV `trNumber`, `impactType`,
`impactsSpec`, `impactsSection`, and `impactDescription` against actual TR/TS versions.
Preserve CSV quoting when descriptions contain commas. The
[evidence validation implementation](../../../../scripts/tsg/RAN/formal/common/tr_impact_evidence.py) defines the judgment semantics of these inputs.

In evidence JSON `schema: 1`, `wg`, and `claims`, link a `claim` that exactly matches
the CSV's TR, impact type, target specification, and clause. A reviewed causal claim requires the following.

| Field | What to write/check |
|---|---|
| `status: "verified"` | Judgment status after source review |
| `incorporationEvidence` | Source `path`, `sha256`, `locator`, and `quote` |
| `reviewExplanation`/`verifiedImpactDescription` | Judgment rationale and an impact description within the source-reviewed scope |
| `verifiedImpactScope`/`scopeAssessment` | Reviewed incorporation operation. Also fill `scopeAssessment` fields `scope`, `explanation`, and `evidence` |

For version-specific clause targets, also check the target validation record for that version. A claim based on an approved CR
retains evidence of the document's approval disposition. Distinguish changes to existing clauses (`existing_section_change`)
from reuse of existing definitions (`published_definition_reuse`). These values must match the reviewed sources;
the [small test's `fixture()`](../../../../scripts/tsg/RAN/formal/common/test_tr_impact_evidence.py)
shows the minimum valid JSON structure.

In `prepare_tr_mappings.py`, which generates CSV using an approved agent, explicitly include `scopeAssessment`
in the drafted change impacts. Write `scope`, `explanation`, and direct source evidence included in
that impact's `evidence`. Classify `NewTS` as `new_specification`, `NewSection` as
`new_section`, and `ExtendSection` as an existing-clause change or source-confirmed reuse of definitions/analysis.
The independent reviewer compares each change impact's operation scope against sources and accepts it with
`scope_supported: true` in the corresponding `checks`. The generator transfers the judgment to `verifiedImpactScope` and
`scopeAssessment` for subsequent stages, and stores a `sourceEvidence` list allowing
`path`, `sha256`, `locator`, and `quote` to be checked again. Original evidence objects from drafting remain in `sourceQuoteEvidence` and
`claims.json` linked from the acceptance receipt. Do not derive operation scope from type names alone.

Older local drafts/reviews without these fields report the items requiring review through
`scopeAssessment.scope/explanation/evidence` or `checks.scope_supported` errors. Preserve the existing `pack.json`, sources, and acceptance receipts;
move `claims.json`/`review.json` from that pack directory to a separate local archive, then repeat drafting and independent
review against the same sources. There is no need to redownload sources or merely change statuses in existing execution records.

`NoChange` drafted/reviewed through this CSV-generation path remains a `pending` candidate when consumed.
To record `NoChange` as `source_verified`, separately review explicit no-change evidence
(`incorporationEvidence.kind: "explicit_no_change"`), `boundedScope`,
`verifiedImpactScope: "explicit_no_change"`, and a `scopeAssessment` containing its evidence.
An absence of search results does not establish a no-change judgment.

Mappings under review retain `pending` and candidate targets; only source-verified incorporation is
loaded as a formal impact. Recompare file hashes, quotations, and judgment scope for every new version.

The small positive/negative evidence validation test is below. For an actual TR update afterward,
follow review, loading, and CQs in the [Phase-11 update procedure](internal_update_guide.md#4-update-crs-and-trs).

```bash
"$PY" -B -m unittest discover -s scripts/tsg/RAN/formal/common \
  -p test_tr_impact_evidence.py -k test_stale_source_and_invented_quote_are_rejected -v
```

This command uses temporary sources/evidence JSON to check a valid causal claim, overstated descriptions, changed source hashes, and
quotations absent from the source. The full test file also contains checks against provenance in existing builds,
so select the explicit case above for a small first-install check.

Preparation records source-to-input mappings and SHA-256 values for provenance.
Calculate initial JSON-LD expected counts from the selected meetings' original lists and normalization rules first.
Before generation, fix expected identifiers for 11 classes including Meeting, company, Contact, and TDoc/CR/LS;
then compare generated counts, identifiers, required properties, references, and allowed values (enums) using existing validators.
Validation stops if sources or results change; do not use totals from an older PC as the expected answer for a new installation.
Missing sources, formal mappings whose generation paths are not established yet, and `open` entries in `stages.yaml` remain
validation items. Mark items complete when actual execution resolves them. Follow the
[deployment readiness guide](internal_deployment_readiness.md) for each build path's completion-check order.

## What is validated?

| Check | What it verifies | What the next stage checks |
|---|---|---|
| Source/stage graph checks | Included files, SHA, dependencies, arguments, and input/output order | This PC's environment and actual sources |
| Download receipts | Provenance, length, archive integrity, and file SHA | Extracted source content |
| JSON-LD/schema checks | Expected identifiers, required properties, relationships, and value conditions | Loading results and CQs |
| Original CQs | The stage's queries and acceptance criteria | Actual semantic retrieval and functional results |
| Vector build checks | Model identity, dimensions, payloads, and loading results | Evidence retrieval for questions |
| Functional audit, independent review, and final hash recording | Evidence and completion conditions for actual retrieval/writing results | Usage results on the company PC |

Checking the shape of extracted source data and checking the interpretation of an answer are separate tasks.
Each stage executes its original validation procedures and acceptance criteria and records the results. Find execution code and output locations
in stage plans, Phase READMEs, and execution state files.

## Resume and maintenance

The runner checks scope, code, input, model, and store identities and records stage state.
Automatic resume reuses a stage when its completed artifacts satisfy those criteria and checks.
When changing sources, models, or code, assess the impact and rerun the necessary stages.
Completion state is updated from the runner's validation results.
Follow the respective procedures for a first build of a new scope and an update adding material to an existing DB.

Check results through stage exit codes, input/output receipts, and actual graph/vector queries together.
Record environment checks, source package validation, empty-environment builds, and final Q&A validation separately.
A passed check on the current development PC does not substitute for build completion on a new company PC.

The [user manual](internal_user_manual.md) describes answering questions and planning features with a completed local store.
For detailed parsers, relationships, and checks, follow the included `docs/tsg/RAN/` documents and relevant Phase READMEs.

TS chunk `tokenCount` uses actual measurements from the shared encoder tokenizer. If you actually find zero values
in nonempty chunks of your build, inspect the change plan starting with that WG.

```bash
WG=RAN1
"$PY" -B scripts/common/validation/validate_chunk_quality.py --wg "$WG" --repair-zero-token-counts
```

After checking the plan's targets, counts, and recovery backup, add `--apply` to the same command to
update payloads. Preserve text, vectors, and point identities; record pre-change payloads and post-apply readback results.
The command's JSON output identifies the report and preimage paths created on this PC.
