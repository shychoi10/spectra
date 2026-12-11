# Ontology verification module

**English** · [한국어](../../../../../../../scripts/common/validation/ontology_verification/README.md)

This module checks TTL syntax, versions, structure, and documentation references. With `--data`, it also runs RDFS inference and local SHACL checks on actual RDF instances. The output identifies the checks and the instance focus scope.

## Checks

| Check | What it verifies |
|---|---|
| `syntax` | Parses TTL with rdflib and counts classes, object properties, and datatype properties. Fails if the input contains neither classes nor properties. |
| `version_sync` | Compares `owl:versionInfo` with the matching schema row in `ontology/README.md` and, if present, the version in the root `progress.md`. Fails on a missing row, missing version, or mismatch. |
| `structure` | Checks object and datatype property domains and object property ranges by full IRI. Also checks union and intersection members and RDF lists, while allowing external class references such as FOAF. Checks some XSD ranges. Warns if the opposite direction of an inverse property is missing, a class lacks a label, or a class is unreferenced. |
| `doc_consistency` | Checks that classes named in the Spec appear in the TTL and verifies Phase designations. Reports classes that appear only in the TTL separately. Element count comparison is disabled. |
| `shacl` | Uses the target TTL and shapes to validate the actual RDF given with `--data`. Applies RDFS inference and records the distinct focus count, focus counts per shape, and violations. An empty input or zero focus nodes fails. |

Static documentation checks use class local names, as do certain structure warnings. Checks for `rdfs:comment` are separate. To confirm that SHACL processed actual instances, see the input triple and focus counts in its results.

## Usage

```bash
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --verbose
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --json
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --check syntax
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --check syntax --report --output /tmp/ontology-check.md
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py --ttl path/to/custom.ttl
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data path/to/instances.ttl --json
python3 -B scripts/common/validation/ontology_verification/validate_ontology.py \
  --check shacl --data path/to/instances.jsonld \
  --required-class 'https://w3id.org/spectra#Procedure' --json
```

The default TTL is `ontology/schema/tdoc-ontology.ttl`. Selecting a single check prints its result. To keep JSON and report output separate from detailed console messages, those outputs take precedence when combined with `--verbose`.

`--check shacl` requires `--data`. Adding `--data` to a full run executes the four static checks and SHACL. Use `--data` with either a full run or `--check shacl`. `--shapes` and `--required-class` also require `--data`. Shapes default to `<name>-shapes.ttl` alongside the target TTL, and `--shapes` can select another file. Repeat `--required-class` as needed. To pass, each specified IRI must have a targetClass shape and matching instances in the input.

Focus counts reflect the input's explicit types, class inheritance, and relationship targets in shapes. The schema itself contributes no instances. The formal shapes target Feature, five specification-body entity classes, Spec, Section, EvidenceAssertion, EvidenceFragment, DecisionDisposition, FeatureAssertion, and TRImpact. For inputs centered on Tdoc, CR, or Meeting, also run that stage's JSON-LD and CQ checks. For email, choose `--ttl ontology/schema/email-ontology.ttl` to use the corresponding shapes. The check validates with the selected local files without downloading OWL imports.

Assertion constraints check approval targets and dispositions, Feature relationship subjects, predicates, and objects, and TR incorporation status and causal edges. A `source_verified` assertion carries the review method, original path, SHA-256, location, and quotation. For multiple references, `hasEvidence` links to individual EvidenceFragment instances. Record SHACL conformance separately from semantic verification against source documents. The assertion generation and loading modules handle the latter with file and excerpt verification and review of domain relationships.

`--json --output` saves JSON. By default, `--report` writes to `logs/common/validation/ontology_verification_report.md`. Override the path with `--output`. Prepare the destination's parent directory. The tool completes a temporary file in that directory before replacing the destination. Use separate runs to test preservation of an existing report and verify a new TTL file.

Full-run JSON contains `checks` and `summary`. Single-check output contains `check` and `result`. Use the current run's class counts, versions, and pass counts instead of old example values.

## Exit status

A run with failed checks exits 1. A run with no failures exits 0, including warnings-only results. Input reading, parsing, and engine exceptions in SHACL appear in `issues` as failures. Each static checker defines which of its exceptions to translate into results.

## Structure and changes

The runner is `validate_ontology.py`. The checkers are `checkers/syntax.py`, `version_sync.py`, `structure.py`, `doc_consistency.py`, and `instances.py`. They use relative imports.

Run the following semantic and scope regression tests. They check preservation of shared identifiers and decision types selected by flags, Feature composition scope, evidence-backed ASN.1 support lists, Spec hubs, releases and key integrity, rejection of empty focus sets, and CLI exit codes.

```bash
python3 -B -m unittest discover -s scripts/common/validation/ontology_verification -p 'test_*.py' -v
```

For a new checker, define its pass criteria and update its result type along with runner registration, output, and exit status. Changing the criteria or ontology semantics is a separate decision.
