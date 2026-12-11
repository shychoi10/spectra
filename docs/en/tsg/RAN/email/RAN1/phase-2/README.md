# E-2: Build the email VDB with message chunk embeddings

**English** · [한국어](../../../../../../tsg/RAN/email/RAN1/phase-2/README.md)

## Purpose, inputs, and outputs

Split normalized message bodies into chunks, create local embeddings, and load them into `ran1_email_chunks`. Link message and participant identifiers in the chunk payloads to the KG.

## Processing and validation

CQs check original-message coverage, foreign keys, point and chunk counts, the token limit, vector settings, and inheritance of anchor signals. See section 9 of the VDB contract for the CQ7 reverse coverage check and empty-body exceptions. CQ8 records the distribution.

Check the selected WG, input scope, and current loading status before running. Keep execution results and measurements in each PC's local records. Verify completion with the required CQs and result files for that run.

## Current contracts

- [Design and CQ contract](design-spec/email_vdb_specs.md)
- [Shared build and validation process](../../email_layer_process.md)

## Tools

- [qdrant/01_load_email_chunks.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-2/qdrant/01_load_email_chunks.py)
- [qdrant/02_refresh_spec_anchor_payload.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-2/qdrant/02_refresh_spec_anchor_payload.py)
- [validation/01_validate_email_vdb_cq.py](../../../../../../../scripts/tsg/RAN/email/RAN1/phase-2/validation/01_validate_email_vdb_cq.py)

## Related phases

[E-0](../phase-0/README.md), [E-1](../phase-1/README.md), [E-3](../phase-3/README.md), [E-4](../phase-4/README.md), and [E-5](../phase-5/README.md)

<!-- Compatibility anchors for links to older sections -->
<a id="개요"></a>
<a id="구축-기록--완료-s0s5"></a>
<a id="최종-통계"></a>
<a id="로컬-이관-당시-측정값--baaibge-m31024-dim-공간"></a>
<a id="cq-검사-s4"></a>
<a id="step-구성"></a>
<a id="파일-구조"></a>
<a id="문서-구조"></a>
<a id="관련-문서"></a>
<a id="다른-단계"></a>
