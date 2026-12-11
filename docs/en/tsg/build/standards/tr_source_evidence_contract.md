# Source evidence and claim records for TRs

**English** · [한국어](../../../../tsg/build/standards/tr_source_evidence_contract.md)

This operating standard applies when building TR impact relationships on a new PC. Verify claims using the original materials downloaded by the user and their review inputs. Keep the source references and assessment scope together.

## Claims and verified relationships

- `TRImpact` preserves the original claim, including `NoChange`. Check the report's `Completed` status and actual incorporation into a TS separately.
- `EvidenceAssertion` and `EvidenceFragment` connect the assessment method with the location, SHA256, and cited text of the original. Each PC prepares its actual source and review inputs.
- Only `source_verified` claims of type `NewTS`, `NewSection`, or `ExtendSection` generate `impactsSpec` or `impactsSection` and their inverse relationships. Candidates use `candidateImpactsSpec` or `candidateImpactsSection`.
- `impactType` records the original proposal category. `verifiedImpactScope` records what the evidence supports. New specifications, new sections, and changes to existing sections use `new_specification`, `new_section`, and `existing_section_change` respectively. Query reuse of definitions or analyses within the supporting evidence scope.
- To verify `NoChange`, provide explicit evidence of no change, or a stated rule and complete evidence across its scope, together with the assessment scope and review method. Use `explicit_no_change` for the verified scope.
- `scopeAssessment` connects the work scope, explanation, and current source evidence. Keep the verified scope unset on `pending` and `rejected` assessments rather than filling it automatically.
- Distinguish evidence of discussion or recommendation with `discussesSpec` or `recommendsChangeToSpec`. Before promoting a claim to actual incorporation, find the source that supports it.

## Inputs and updates

The input file for each WG is `ontology/input/tsg/RAN/formal/TR/{WG}/tr_impact_evidence.json`. Use the [empty identity resolution template](../../../../../ontology/config/tr_source_identity_resolutions.example.json) and the [installation guide](../../../common/process/internal_install_guide.md) to prepare inputs that compare the hashes of your local originals with the official materials.

At generation and load time, check the SHA256 of the current source bytes and verify the citation again. If an original changes, reassess the claim. For additional claims discovered in original materials, the source-discovery record and the input row must have the same claim identity. Record the target counts (denominators) separately for original input claims and newly discovered claims. An `Agreed CR` decision requires `approvalEvidence` from the meeting disposition that approved the document.

`reconcile_tr_impact_evidence.py` and `reconcile_tr_source_identity.py` are read-only by default. `--apply` saves the existing nodes, relationships, vector payload, and any needed full vectors to a new recovery record. It checks that the state has not changed before applying the update. Follow the [update guide](../../../common/process/internal_update_guide.md) to record results and verification for the selected scope.
