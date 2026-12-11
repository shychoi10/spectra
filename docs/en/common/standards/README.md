# Common standards

**English** · [한국어](../../../common/standards/README.md)

This directory contains standards shared by at least two of these activities: building
the data, answering questions, and planning features. A standard for just one activity
belongs with that activity, as listed below. Procedures that define the order of work
rather than the format of an output belong in [the process guides](../../../common/process).

The table lists every file in this directory. Update it when a file is added or removed.

| File | What it covers |
|---|---|
| `README.md` | This index and the project's writing standards |
| [Naming conventions](naming_conventions.md) | Names for ontology terms, code, files, and directories (§1–§7) |
| [Versioning standard](versioning_standard.md) | How to label and track versions of code, ontologies, configuration, documents, and lessons, including prohibited patterns |
| [Path standard](path_standard.md) | Default path form, the three cases that allow absolute paths, and how to declare an exception |
| [Record-keeping standard](record_keeping_standard.md) | Where to store audits, handoffs, reviews, and snapshots, and how long to keep them |
| [Directory structure guide](directory_structure_guide.md) | The four top-level areas, `tsg/`, `capability/`, `common/`, and `publication/`, plus their rationale and tree layout by TSG and WG |

## Standards for specific activities

- Data builds: [Data-build standards](../../../tsg/build/standards) cover chunking,
  extraction, re-embedding, meeting ID normalization, collection scope, competency
  question (CQ) validation, and specification lists.
- Question answering: [Answering standards](../../../capability/answer/standards) cover
  Cypher, cross-WG retrieval, English reference queries, WG-specific decision patterns,
  retrieval-augmented generation (RAG) quality, and regression patterns.
- Metric and validation-ID (V-ID) classification and measurement timing:
  [Specification improvement guide](../../tsg/build/process/spec_improve_guide.md).

## Writing standards

Apply these standards to documentation, comments and docstrings, command help, and
diagnostics, including text written by Claude or Codex. Informal shorthand, metaphors,
personification, and literal translation can obscure what the system does, how data
is related, or how a result was determined. Use natural sentences and familiar
technical terms, and name the objects, actions, conditions, and evidence.

### Recurring patterns

These examples show how an edit can clarify meaning in context. Evaluate each
occurrence in its own sentence.

| Pattern | Unclear phrasing | More precise phrasing |
|---|---|---|
| An informal verb hides what happened | Feed the pairs through train/test | Assign the pairs to the training and test splits |
| A preprocessing step sounds incidental | Drop in English canonicalization | Apply English canonicalization |
| Personification obscures the rule | The doctrine knew, but the code disobeyed | The rule is documented, but the implementation violates it |
| A metaphor obscures an evaluation criterion | The record hands judgment over to the corpus | The record bases the judgment on the wording in the corpus |
| An impression substitutes for the result | The main takeaway | The key retrieval results |
| A literal translation invents a label | Methodology receipt | Methodology validation record |
| An imagined conversation replaces a topic | How the spec changed and what we need to put into the implementation | Specification changes and their implications for implementation |
| A statement assumes a model's internal knowledge | Claude/GPT does not know that it does not know | The Claude/GPT response does not identify the items it could not verify |

Metaphors about relationships, hierarchies, and constraints appeared in design
specifications. Instructions and measurement notes often omitted the object of an
action. Evaluation and audit reports sometimes dramatized a check or inferred a
model's internal state, while READMEs sometimes substituted an abstract description
or a hypothetical question for a concrete topic. These are observations about the
documents. They do not identify a defect in a particular model or establish what
caused the wording.

### What to preserve when writing or editing

1. **State the object and the operation.** Distinguish relationship creation, edge
   deletion, label removal, value assignment, and data allocation. If an informal
   verb means removing a label, replacing it with “delete the node” changes the
   operation. Preserve input conditions, exclusions, and ordering.
2. **Replace metaphors with the actual role or state.** Say whether something is an
   upper bound, a containment relationship, a reference field, a changed value, or
   a finalized result. An expression like “the file moved” might mean a content
   edit or a path change. Check which occurred. Say whether `source` refers to
   source code, an original file, the material or its origin, or a configuration
   file. For example, a data source may refer to a document type or where it came
   from, and a source directory may hold original inputs or code. Keep literal
   field and path names such as `source`.
3. **Keep claims within what was observed.** Distinguish plans, hypotheses,
   measurements, and completed work. Observing that a step broke many ties does
   not prove that it is required. Describe the information present in or missing
   from a model response without attributing unobserved knowledge or intent.
4. **Report verification status precisely.** Distinguish the existence of a check
   from whether it ran, passed, detected a particular defect, or covers that
   defect class. Report skipped checks as SKIP, including when there was no input.
   Editing prose does not verify an experiment or a research result.
5. **Read the context before changing terms.** Search for candidates, then inspect
   the paragraph, definitions, code, and results before editing. Avoid blanket
   search-and-replace. Established technical terms such as parent and child,
   anchor, and memory usage remain appropriate in their technical contexts.
6. **Verify scope before reusing text.** Similar sentences across working groups
   (WGs) can describe different relationship types, exclusions, data, or
   measurement scopes. Preserve numbers, units, formulas, code, identifiers,
   links, and the strength of requirements, permissions, and exceptions.
7. **Separate existing evidence from explanatory prose.** Follow the retention
   requirements for actual user questions, quotations, raw generated answers,
   experiment comparisons, and submission evidence. Edit explanatory prose
   instead of hand-editing experimental artifacts to improve their style. Address
   recurring issues in future artifacts through generation instructions and checks.
8. **Align code explanations with actual branches and return values.** Check the
   inputs, conditions, return values, and exceptions against the implementation.
   For example, replace “seal the answer” with “record the answer file's path and
   SHA-256 digest.” Replace “bind to evidence” with “check the claim against the
   source text” or “link citation IDs to the retrieval log,” as appropriate. A
   hash mismatch alone does not establish its cause. CLI help should explain
   option inputs and effects. Diagnostics should name the affected field or
   condition and the next action. Keep option, key, and function names and test
   inputs distinct from explanatory text, and retain the conditions of past
   experiments.

### Review and record cleanup

Identify the document's purpose and reader. Read it paragraph by paragraph for
unclear objects, actions, and evidence. Compare the meaning and conditions before
and after the edit. Verify numbers, code, and links within the changed scope.
See the [documentation writing process](../process/docs_writing_process.md) for the
full procedure.

Review working logs, copies of source text, and interim reports for current use
in SPECTRA. A reference alone does not require retention of the entire record.
Integrate what is needed into the current documentation and update its consumers
before removing duplicate records. Follow the [record-keeping standard](record_keeping_standard.md)
for the scope and location of execution, measurement, and submission evidence.
