# Chunking standard for all five WGs

**English** · [한국어](../../../../tsg/build/standards/chunking_standards.md)

> This is the chunker standard for Phase-7, the TS section vector database, and related Phases. It applies to RAN1 through RAN5. Future chunker code follows this standard and uses `scripts/common/common/chunker.py`.
>
> The 4Q use-case evaluation detected a chunker defect. Root-cause analysis led to this shared standard.

## 1. Embedding model limits

| Parameter | Value |
|---|---|
| Embedding model | The encoder declaration in `embedding_registry` is canonical. The model runs locally on GPU. |
| Model token limit | 8,192 tokens |
| Character conversion | **Do not use for final limit checks.** Candidate windows for oversized paragraphs are counted in characters. Check and resplit final pieces using the encoder's actual token counts. Character counts are not a substitute for token counts. In this corpus the median characters per token was 3.3, p05 was 1.9, and the minimum was 1.4. A fixed ratio can undercount dense chunks by up to 2.9 times. |
| **HARD_MAX with a safety margin** | **6,500 tokens, approximately 80% of the 8,192-token limit** |

**Each chunk must fit the embedding limit.** With more than 8K tokens in a chunk, the encoder can represent only its beginning, reducing retrieval accuracy.

## 2. Chunker policy (P7-V06–V12)

| ID | Policy | Value | Application |
|---|---|---|---|
| P7-V06 | SPLIT_THRESHOLD | 10,000 tokens | A section above this total triggers paragraph-level splitting. |
| P7-V07 | SPLIT_TARGET | 2,000 tokens | Desired size of a split chunk. |
| P7-V08 | SPLIT_OVERLAP | 100 tokens | Overlap between split chunks. |
| **P7-V11** | **HARD_MAX** | **6,500 tokens** | Absolute limit for one chunk. Force row- or character-based splitting when a single paragraph exceeds it. Measure accurately with the actual embedding encoder's own tokenizer (`count_tokens`). Counts from different tokenizers cannot be compared as the same measure. If the tokenizer cannot load, stop with `TokenizerUnavailable`. An estimate of `len // 2` is returned only where `estimate_ok=True` is explicit. It is not a token count. |
| **P7-V12** | EMBEDDING_MODEL | From the encoder declaration in `embedding_registry` | The chunker does not define a separate model name and limit. Verify that a chunker policy change matches the encoder declaration's limit. |

## 3. Handle oversized paragraphs (P7-V11)

### 3.1 Identify a table paragraph

```
pipe_count = text.count('|')
line_count = text.count('\n') + 1
is_table = (pipe_count > 50) and (pipe_count / line_count > 2)
```

Split by rows when true. Otherwise, use a sliding window in characters.

### 3.2 Split by rows (`split_huge_paragraph_by_rows`)

For a table paragraph such as 38.306 §4.2.7.2 BandNR parameters (100K tokens):

- Preserve the first row, the header, and include it in each chunk.
- Split at target_tokens.
- Each chunk contains the header and the relevant body rows.

### 3.3 Split by characters (`split_huge_paragraph_by_chars`)

For a non-table paragraph such as a large procedure in 38.331 §5.x:

- Use a sliding window of target_tokens × 4 characters.
- Overlap by overlap_tokens × 4 characters.
- These are character window targets. Check HARD_MAX again in actual tokens. The character-based target and overlap do not imply the same counts in tokens.

### 3.4 Avoid duplicated short leading pieces (`split_giant_section_v2`)

When adding the next paragraph would exceed SPLIT_TARGET, the section splitter normally emits the accumulated body and repeats its last SPLIT_OVERLAP in the next chunk. If the entire accumulated body fits within that overlap, the emitted fragment would appear again in full. In that case, merge it with the next paragraph instead of emitting a duplicate. If the merge would exceed HARD_MAX, emit the accumulated fragment separately and drop overlap where needed to respect HARD_MAX.

> This typically affects a table caption or short introduction before a very large table. For example, 38.521-3 §5.5B.4.2 had a caption-only chunk of 18 tokens and a second chunk with the same caption and its table. Before the fix, there were 58 caption-only chunks in the latest layer and 81 in the release layer of the RAN4 and RAN5 TS chunks, with zero in RAN1 and RAN2. The email loaders that use the same function, under `scripts/tsg/RAN/email/RAN{N}/phase-{2,3}/qdrant/`, apply the same rule the next time they load.

### 3.5 Sources that are short or only refer elsewhere

Length alone does not justify removing source text. Short definitions, equations, and requirements can be evidence. Preserve their wording and section and chunk identifiers. This is different from removing split artifacts under §3.4.

The TS search checker and board search driver check whether a candidate is entirely a reference to another section. For the synthetic example `Example input processing is described
in clause 7.4.3.`, record `7.4.3` as the target and exclude the stub from default answer evidence. The rule applies to whole reference statements such as `See clause …` or `… is described/specified/defined/given in clause …`. Keep chunks that contain explanatory text in addition to a reference.

Retrieve more candidates than requested and choose content-bearing results. The candidate count is `min(512, max(32, top * 8))`, with `top` an integer from 1 to 512. Return an empty result if no suitable body is found. A board probe with `"include_references": true` can return reference-only results with their original scores and order. Read the `evidence_kind` and `reference_targets` fields to see the distinction. Source content, identifiers, and vectors stay unchanged. Retrieve the cited section separately when you need its actual text.

This rule addresses reference stubs crowding out the top results. Use WG-specific CQs to evaluate broader retrieval quality. The small smoke test checks expected-section recall in the top five body results for one pinned TS query. Interpret its result within that scope.

## 4. Load ASN.1 sections into a separate collection

### 4.1 Earlier exclusion from the main collection

The previous approach skipped all 760 ASN.1 sections in 38.331 from main chunks by detecting headings beginning with a dash.

The 4Q use-case evaluation found that this produced no IE-body results for LTM-Config, CodebookConfig, TCI-State, or BeamFailureRecoveryConfig. It reduced coverage compared with the external Claude model and prevented answers to queries such as “What fields does LTM-Config IE contain?”

### 4.2 Separate collection

| Collection | What it stores |
|---|---|
| `ran{N}_ts_sections` (main) | ASN.1 headings with level and parent metadata. The body remains separate. |
| **`ran{N}_ts_asn1_chunks`** | **IE-level bodies, for example SEQUENCE, CHOICE, ENUMERATED, and INTEGER.** |

### 4.3 ASN.1 IE extraction procedure

```python
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.chunker import HARD_MAX_DEFAULT
# Extract ASN.1 in a separate library or a Phase-7 script.

# 1. Extract ASN.1 IE SEQUENCE/CHOICE/ENUMERATED definitions from the DOCX.
# 2. Create one chunk per IE:
#    chunkId: "{spec}-asn1-{IE_NAME}-001"
#    sectionTitle: "{IE_NAME} IE"
#    text: ASN.1 SEQUENCE { ... } body
#    payload.asn1: {ieName, ieKind}
# 3. Load `ran{N}_ts_asn1_chunks`; hybrid retrieval with sparse BM25 is recommended.
```

### 4.4 Supported auxiliary loads

| WG | ASN.1 IE loading | Other auxiliary loads |
|---|---|---|
| RAN1 | Outside the built-in stages | No built-in stage |
| RAN2 | 38.331 and 38.355 | IE descriptions and Capability rows |
| RAN3 | Extraction targets are 38.413, 38.423, 38.473, and 38.463. Verify actual extraction counts for your input versions. | — |
| RAN4 | Outside the built-in stages | No built-in stage |
| RAN5 | Outside the built-in stages | IE descriptions |

Choose executable stages using `AUX_STEPS` in `run_phase7_auxiliary.py` and each extractor's target list. When adding a specification or WG, extend the source format handling, collection declaration, and regression checks together.

## 5. Phase-7 completion checks

### 5.1 G1 and G2, required

Run `scripts/common/validation/validate_chunk_quality.py --wg {WG}`.

- G1: Retokenize chunk bodies with the shared tokenizer and verify max ≤ HARD_MAX.
- G2: Verify zero violations (token > HARD_MAX).

### 5.2 G3, recommended for RAN2, RAN3, RAN4, and RAN5

The checker reports the presence and count of declared separate ASN.1 collections as reference information. Run key IE retrieval regressions separately in the relevant WG's CQs. See §4.4 for actual built-in auxiliary loading coverage.

### 5.3 Phase-7 completion criteria

G1 and G2 must pass before marking Phase-7 Complete. G3 is recommended.

## 6. Regression gates

### 6.1 When adding a specification

1. After chunking and loading, run `validate_chunk_quality.py --wg {WG}` against the actual collection's body text.
2. When violations > 0, alert the operator and classify the large-chunk root causes, such as tables, annexes, and oversized paragraphs.
3. Commit Phase-7 outputs after the gates pass.

### 6.2 When changing chunker code

1. Verify impact across all five WGs. A pass for a single WG is insufficient.
2. Change the shared `chunker.py` library so the change applies to all five.
3. Run unit tests for all of P7-V06–V12.

Use the same body field for verification and resplitting. If `text` is whitespace and `content` contains the body, check `content`. Body fields are strings or null. When splitting creates new chunks, renumber a document's chunks. Leave existing numbers unchanged for lists already within the limit.

### 6.3 When changing the embedding model

1. Align the encoder declaration, collection mapping, and query encoder as described in the [local embedding model guide](../../../common/process/internal_embedding_guide.md). The shared chunker uses the tokenizer of the current `bge-m3` declaration. Verify that chunking and validation use the new model's same tokenizer and limits when switching models.
2. Check that `chunker.HARD_MAX_DEFAULT` (P7-V11) still stays within the safety margin of the new limit. Keep the limit in one place in the chunker.
3. Parse and resplit a small set in a separate collection with the new model. Validate it before expanding scope. Use the embedding guide's migration procedure for the model switch and rebuilding existing vectors.

## 7. Change history

| Date | Change | Reason |
|---|---|---|
| 2026-04-29 | Added this standard | The 4Q use-case evaluation found a chunker defect. A check across all five WGs found 748 chunks beyond the encoder limit, which needed a shared standard. |
| 2026-04-29 | Added P7-V11 (HARD_MAX) and P7-V12 (EMBEDDING_MODEL) | Fixed the missing split for individual paragraphs larger than the limit. |
| 2026-04-29 | Changed ASN.1 from exclusion in the main collection to separate loading | Fixed missing IE bodies after all 760 ASN.1 sections in 38.331 were excluded. |
| 2026-10-14 | Updated §3.4 to merge a short leading piece with the next paragraph | Removed caption-only chunks that were repeated in full by overlap. |

## 8. References

- `scripts/common/common/chunker.py` (implementation library)
- `scripts/common/validation/validate_chunk_quality.py` (regression gate)
- `docs/tsg/RAN/formal/RAN{N}/phase-7/design-spec/tdoc_vectordb_specs(TS).md` (WG-specific Phase-7 Spec, aligned with this standard)
