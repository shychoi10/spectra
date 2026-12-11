# Choose and switch local embedding models

**English** · [한국어](../../../common/process/internal_embedding_guide.md)

You can keep using the default model, `BAAI/bge-m3`. To compare whether another model better suits your languages,
material, or retrieval goals, follow this guide to **test it in a new collection and connect it to the functions you will use**.
You can compare models while preserving existing collections and document-fragment identifiers, `chunkId`.

An **encoder** is the model and processing configuration that turns text into numerical vectors. A **collection** stores
vectors produced by the same processing; each point also stores a **payload** containing text, provenance, and other fields.
Use the same model/version and registered document/query processing rules when loading text and searching with questions.

| What you want to do | Where to read |
|---|---|
| Add only new documents with the existing model | [Material update guide](internal_update_guide.md) |
| Compare another model on a small scope | [Processing contract](#2-currently-supported-model-processing-contract) → [registration](#3-%EC%B6%94%EA%B0%80-%EB%AA%A8%EB%8D%B8%EA%B3%BC-%EC%BB%AC%EB%A0%89%EC%85%98-%EB%93%B1%EB%A1%9D) → [creation](#4-%EB%A8%BC%EC%A0%80-%EC%9E%91%EC%9D%80-%EB%B2%94%EC%9C%84%EB%A1%9C-%EC%83%88-%EC%BB%AC%EB%A0%89%EC%85%98%EC%9D%84-%EC%83%9D%EC%84%B1) |
| Apply a new model to retrieval and new collection | [Connect functions and recover](#5-%EC%83%88-%EB%AA%A8%EB%8D%B8%EB%A1%9C-%EC%8B%A4%EC%A0%9C-%EA%B2%80%EC%83%89%ED%95%98%EA%B3%A0-%ED%95%84%EC%9A%94%ED%95%9C-%EA%B8%B0%EB%8A%A5%EC%97%90-%EC%97%B0%EA%B2%B0) |

For a first build, complete the [installation guide](internal_install_guide.md) first.
Use the [agent workflow guide](internal_agent_workflow.md) to define your goals and select material.

## 1. What needs to change?

A chunk is a passage split to a size suitable for retrieval; a chunker performs that splitting.

| Goal | Work required |
|---|---|
| Add new meetings/documents | Load the relevant material with the existing model/chunker |
| Add a retrieval-filter property | Update payloads and validate the filter |
| Compare model performance, memory, or language suitability | Compare using a registered profile and separate collection |
| Replace the model for selected material | Regenerate selected source collections with the new model, then connect them to retrieval |
| Change chunk boundaries as well | Rechunk from the canonical parsing tree and update retrieval/relationship material referencing those chunkIds |

Vector dimensionality is the number of numbers in one vector. Even with the same dimensionality, changing models changes the vectors' meaning and
distance scale. Generate a collection's text and query vectors with the same model/version/input processing.

Selected TS/TR build checks inspect dimensions, Cosine distance configuration, finite values, and unit length for
all stored points. One text item per specification/Release is re-encoded with the same encoder and compared against the stored vector;
sample receipts record model version, input SHA, and cosine similarity. This verifies consistency between encoding and storage;
evaluate retrieval relevance separately using your own questions and reference evidence.
Follow the [re-embedding policy](../../tsg/build/standards/reembedding_policy.md) when deciding
which material to process again first.

```mermaid
flowchart TD
    A["Register a fixed model and inputs<br/>Local probe"] --> B["Create a small new collection<br/>Readback validation"]
    B --> C["Compare actual questions with source evidence"]
    C --> D["Connect retrieval and new loading<br/>Load and retrieve a new document"]
    D --> E["Switch validated paths<br/>Keep the prior model and collection"]
    E -->|When recovery is needed| F["Restore prior model, collection, and configuration<br/>Recheck"]
```

At the switch stage in this diagram, check both retrieval of existing material and loading of future material.
Preserve the prior collection and configuration throughout comparison and switching.

## 2. Currently supported model processing contract

Additional profiles target **SentenceTransformer models at fixed Hugging Face commits**.
A commit identifies a specific version of the model files. Both text and questions use
`SentenceTransformer.encode`; the single numerical vector is normalized and stored in a Qdrant collection using
cosine similarity. For models requiring different string prefixes for documents and queries, use `text_prefix` below.
Check the model's actual dimensions and token capacity before execution.

The model loader, tokenizer, and file-hash receipts all use the Hugging Face cache path for the registered commit.
Download model files with the installation tools first; builds and retrieval read that local cache.

Review the following with your approved agent when choosing a model.

- Whether the same `encode` path can process documents and queries, including the model card's recommended input format, prefixes, and actual configuration.
- Your material's languages and lengths, CPU/GPU memory, licensing, and internal usage conditions.
- Retrieval ranking, filters, and links between source text and chunkId on a small set of actual documents/questions.

### 2.1 Apply document/query prefixes

If the model card requires `passage: ` for documents and `query: ` for queries, add the following
`adapter` entry to the encoder declaration created in §3. Set model name, commit, dimensions, and token limit to
the actual values of your selected model. This example illustrates input format; it does not establish a particular model's retrieval quality.

```json
{
  "adapter": {
    "type": "text_prefix",
    "document_prefix": "passage: ",
    "query_prefix": "query: "
  }
}
```

Omitting `adapter` uses the original input. When it is configured, `embed_local()` adds the document prefix
and `embed_query_local()` adds the query prefix once. Spaces following a prefix are part of the configuration.
Each prefix must be a 1–256-character string without control characters.
Pass **inputs before adding prefixes** to loading and `migrate`. The central encoding path calculates length
including prefixes and special tokens; if the limit is exceeded, it shortens the text while preserving the prefix.
If even one text item is truncated, `migrate` stops before creating a new collection.

The implementation is in [`embedding_registry.py`](../../../../scripts/common/common/embedding_registry.py).
In personal features, also use `embed_local(encoder, texts)` for documents and
`embed_query_local(collection, query)` for queries. A retriever that has already selected its encoder can
invoke the same query processing with `embed_local(encoder, [query], input_kind="query")`.
`manage_embeddings.py probe` encodes both documents and queries; `probe`, `migrate`, and `query` record
the model processing configuration, including prefixes, in `encoder` and `encoder_sha256`.

### 2.2 Identify models requiring a separate implementation

`text_prefix` supports only string prefixes and the model's own standard `encode`. Models configured with an implicit default
`prompt_name` are rejected during loading; remote code is also disallowed.
Modules declared in `modules.json` must belong to the installed `sentence_transformers` package, and
module paths must remain inside that cache snapshot.
Candidates using separate pooling, model-specific instruction templates, or sparse/hybrid vectors require
those processing methods to be implemented and validated. Registration rejects such options or unknown adapter types
in the registration JSON. When extending support, align `load_local_encoder()`, `embed_local()`, `embed_query_local()`, and
`manage_embeddings.py` generation/retrieval paths together. Compare retrieval quality using your questions and reference evidence.

Run model comparisons one at a time on small collections. Check memory already used by DBs and other models
before increasing encoding batches or material scope. See
[memory and service checks](internal_agent_workflow.md#resource-safe-execution).

<a id="3-추가-모델과-컬렉션-등록"></a>

## 3. Register additional models and collections

This example uses `sentence-transformers/msmarco-distilbert-base-tas-b`, whose small-sample operation has been checked
on a local CPU. Decide whether to adopt it for your work by comparing actual retrieval results.

**1. Create a profile and inspect its declarations.** Run from the working root using the current data.
Keep `PY` set to the absolute installation-Python path specified in the installation guide/user manual.
If `PY` is not set in a new shell, set it for your installation profile from **the installed distribution root**.
CPU uses `.venv-cpu`; GPU uses `.venv`.

```bash
PY="$PWD/scripts/common/bootstrap/.venv-cpu/bin/python" # CPU profile
# For a GPU-profile installation, use the following instead of the command above.
# PY="$PWD/scripts/common/bootstrap/.venv/bin/python"
```

The small-sample check's `source_only_work_root` has no virtual environment. Even after changing into
that working directory, keep using the distribution's `PY`. Check the path with the commands below, then create the profile.

```bash
: "${PY:?Set the absolute path to the installed Python first}"
test -x "$PY" || { echo "Check the installed Python path: $PY" >&2; exit 1; }
mkdir -p logs/common/embeddings
(
set -C
cat > logs/common/embeddings/profile.json <<'JSON'
{
  "encoders": {
    "tasb-local": {
      "model": "sentence-transformers/msmarco-distilbert-base-tas-b",
      "revision": "b12d9352e776979147078a8975a4885042984fd1",
      "dim": 768,
      "max_tokens": 512
    }
  },
  "collections": {
    "ran1_tasb_ts_sections": "tasb-local"
  }
}
JSON
)
"$PY" -B scripts/common/bootstrap/manage_embeddings.py \
  --config logs/common/embeddings/profile.json \
  inspect --collection ran1_tasb_ts_sections
```

The creation command stops if the profile file already exists. Inspect existing configuration before creating
a new profile under a different filename, or compare changes against the archived original before editing.

Check the model key and new collection name in `inspect` output. Existing model keys and collection declarations
are preserved, and invalid declarations are rejected before the entire registration is applied. Use a 40-character commit for `revision`,
and match `dim` and `max_tokens` to the model's actual configuration.
`max_tokens` includes special tokens added by the model and the configured document/query prefixes.
Encoding checks the tokens remaining for text; a truncated string is combined with the prefix and tokenized again
to verify the limit. Execution is rejected if prefixes and special tokens alone exhaust the limit.

**2. Prepare model files and encode a sentence.** Download the fixed version's weights during preparation
while internet access is available. This command limits files to those needed by the example model.
For another model, derive the file list from its configuration.

```bash
"$PY" -B - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="sentence-transformers/msmarco-distilbert-base-tas-b",
    revision="b12d9352e776979147078a8975a4885042984fd1",
    allow_patterns=["config.json", "config_sentence_transformers.json", "model.safetensors",
                    "modules.json", "sentence_bert_config.json", "special_tokens_map.json",
                    "tokenizer.json", "tokenizer_config.json", "vocab.txt",
                    "1_Pooling/config.json", "README.md"],
)
PY
"$PY" -B scripts/common/bootstrap/manage_embeddings.py \
  --config logs/common/embeddings/profile.json \
  probe --collection ran1_tasb_ts_sections \
  > logs/common/embeddings/model-probe.json
```

`probe` uses only the prepared local cache. Check the following results and retain the file inventory.

- `state: local_encoder_verified`, document `dimension`, and query `query_dimension`.
- The `encoder` configuration including prefixes and its `encoder_sha256`.
- Model commit, each file's size/SHA-256, and the file set's `files_sha256`.

File hashes identify content. The tool hashes files again before and after encoding to
check whether model files changed during execution.
The installation model used by default `doctor --fetch-model` and `install.sh` remains the default BGE-M3.

**3. Pass the profile to the tools you will use.** To use it across multiple tools, set this line in
`.env` and restart the processes. For an individual management command, use `--config` as above.

```dotenv
SPECTRA_EMBEDDING_CONFIG=logs/common/embeddings/profile.json
```

If `SPECTRA_EMBEDDING_CONFIG` is already exported in the current shell, that value takes precedence over `.env`.
To apply the `.env` setting, run `unset SPECTRA_EMBEDDING_CONFIG` in that shell, then restart the tool.

Profiles, weight-validation results, and prior receipts under `logs/` are execution records for your PC. For a reusable team profile,
review the selected model declarations and usage conditions, maintain them as source configuration, and prepare weights on each PC.

<a id="4-먼저-작은-범위로-새-공간을-생성"></a>

<a id="4-먼저-작은-범위로-새-컬렉션을-생성"></a>

## 4. Create a new collection with a small scope

`manage_embeddings.py migrate` reads **the entire selected source collection** to create a new collection.
`--max-points` is a cap on source size, not an option to select an arbitrary subset. Planning stops
if the source exceeds the cap.

Start with an existing small collection or a separate small collection prepared from canonical parsed material.
Check the actual material you will recreate before raising the cap on a production collection.

Explicitly choose one of two embedding input methods.

| Input | When to choose it |
|---|---|
| `--inputs canonical-inputs.jsonl` | Strings actually produced by the canonical loader. Use for material families with titles/context headers |
| `--text-field text` | When the specified payload field itself is the intended embedding input. Use for simple text-only model comparisons |

JSONL contains one line per point: `{"id": 123, "text": "Actual embedding input including title and text"}`.
The point-ID set must exactly match the source. For families such as TSG_RAN TR where titles prepended during loading are absent from payloads,
reconstruct them using the canonical loader's input-generation code. If `--text-field` selects text alone,
record that as a new input policy in the execution receipt and comparison conditions.

The following example assumes you prepared a small source collection with six points. Replace actual names and limits
with values you prepared and verified. Register the new target name in the JSON profile as well.

```bash
"$PY" -B scripts/common/bootstrap/manage_embeddings.py \
  --config logs/common/embeddings/profile.json \
  migrate --url http://localhost:6333 \
  --source ran1_ts_sections_sample --target ran1_tasb_ts_sections \
  --max-points 6 --inputs logs/common/embeddings/canonical-inputs.jsonl
```

**Check the plan:** Read `state: planned`, source/input SHA values, point count, and target encoder.
Add `--execute` to the same verified command to run local encoding and load the new collection.
If the token limit truncates text, the tool stops before creating a new collection. In that case, select a
model that accommodates the text length, or update the canonical parsing tree and the data referencing its chunks together before testing again.

Both planning and execution read the selected Qdrant collection and save sorting/comparison material to temporary disk.
`--max-points` caps the total permitted point count; `--batch-size` sets the number
read and encoded at once. The default batch is four. Processing happens per batch instead of collecting all
vectors into a Python list, allowing batch adjustment while monitoring model and DB memory usage. Temporary directories store
source vectors, new vectors, and readback-validation material, so that disk also needs free space. Temporary files are cleaned
up when the command exits. The new collection is created only after checking every input's token length and vectors.

**Check execution results:** Confirm `state: verified`, `identity_payload_equal: true`, and
`vectors_readback_verified: true`. The tool reads IDs, payloads, and float32 vectors back, and
compares source-content hashes before and after execution. The source collection and existing retrieval connections remain preserved.
Field index datatypes are copied to the new collection; review production-scale index options, optimizer settings, and shard configuration
in a separate capacity plan.

An existing target is rejected. If loading fails, the source and existing retrieval paths are preserved,
and the in-progress target is retained for investigation. After resolving the cause, test again with a new name;
inspect and clean up only failed test collections that you own.

<a id="5-새-모델로-실제-검색하고-필요한-기능에-연결"></a>

## 5. Connect the new model to retrieval and the required functions

```bash
"$PY" -B scripts/common/bootstrap/manage_embeddings.py \
  --config logs/common/embeddings/profile.json \
  query --url http://localhost:6333 \
  --collection ran1_tasb_ts_sections --text 'handover procedure' --top 5
```

First use this query to check the local model connected to `ran1_tasb_ts_sections`. Read the response model,
payloads, chunkIds, and scores, and compare against actual sources. Following sentence encoding and collection creation,
this stage checks whether your work questions retrieve the evidence you need.

When loading again from canonical parsed material, the RAN1 TS loader supports `--collection` and declared dimensions.
This command targets the entire prepared RAN1 TS input scope, so confirm the small test scope first.

```bash
"$PY" -B scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py \
  --collection ran1_tasb_ts_sections
```

The [RAN1 TS search validator](../../../../scripts/tsg/RAN/formal/RAN1/phase-7/validation/01_validate_search.py)
Python `Config(collection_name="...")` also selects that collection's encoder and retrieves the latest text.
For Release-specific queries, use
[`board_semantic_probe.py`](../../../../scripts/capability/answer/answer_pipeline/board_semantic_probe.py) as described in the user manual.
Set `collection` in input JSON to the new name to encode with the same model declaration.
`board_semantic_probe.py` distinguishes TS/TR collections by the `_ts_sections`/`_tr_sections` suffixes.
`release_filter` checks `specReleases` in both families; specification-number filters use TS `specNumber` and
TR `trNumber`. Omitting Release retrieves the latest text while excluding historical-version-only points.
For other tools that determine material type from collection names, also
check those branches and actual filters together.

To query multiple builds or new-model collections through the same reading tools,
specify execution roots, DB addresses, and actual collections per logical name in
[multi-build query configuration](internal_user_manual.md#workspace-queries). Register each actual collection in
its build's embedding profile. This setting applies to `board_workspace.py` retrieval and text recovery;
to also switch new loading and existing functions' default destinations, follow the procedure below.

To switch default models and collection connections across functions, ask your approved agent to do the following.

1. Inventory collections, material families, retrieval functions actually used, and code generating original embedding inputs.
2. Create a newly named collection per material type to switch, and validate model files, inputs, IDs, payloads, and vectors.
3. Connect default collection selection, TS/TR version filters, derived-chunk retrieval, and new-meeting/specification update-loader
   destinations to the same profile. For tools with fixed collection names, add the connection
   through code/configuration. For example,
   [`reconcile_capability_source_rows.py`](../../../../scripts/tsg/RAN/formal/common/phase-7/reconcile_capability_source_rows.py)
   checks existing RAN2 capability vectors as 1024-dimensional. If switching this maintenance path too,
   align that check with actual destinations/model declarations and validate it separately. Also inspect derived artifacts produced from semantic vectors.
4. Run a small set of actual work questions, filters, KG evidence references, and new-material additions, and compare against default-model results.
5. Switch the validated paths' configuration, preserving prior collections, settings, and originals for recovery.

Additional profiles apply when registered collections are used. To change every function's defaults,
update the retrieval/update paths identified above together. Maintain builds with different models or chunkers in
separate runtime source directories with their own validation records. Appending them to a prior bootstrap state causes
a mismatch between execution-time models/inputs and recorded state.

Phase-11 automatic updates pass destinations from production configuration to downstream loaders and precheck
actual destination consistency. Register new collections in local encoder declarations, and align TS/CR/TR configuration
and query destinations together. For supported settings and Phase-10 coverage, follow
the [update guide](internal_update_guide.md#1-confirm-the-target-and-prerequisites).
Verify connections through regressions for new-document loading/retrieval before using them for work.

### Check new material and recovery paths after switching

Before completing the switch, **actually load one new document and find it with the same retriever**.
Also confirm that Phase-10/11 destinations and loaders use the new collection's registered model.
This test establishes whether existing-material retrieval and future additions use the same model/collection.
Revalidate derived artifacts built from semantic vectors, such as email anchors, against the new model/collection too.

For recovery, roll back the same generation's **model, collection, profile, retrieval/loading destinations, and downstream references**
together. Keep the model's fixed revision and file-validation receipts as well. If new material was added only to the new collection,
check that it remains retrievable after returning to the previous path.

Return to preserved configuration/collections, recheck a small retrieval/new-loading example, then set
a retention period for the prior collection. Follow the
[source update procedure](internal_update_guide.md#7-keep-local-changes-when-updating-the-release-source) for source updates and preservation of personal changes.

## 6. Checks to maintain

```bash
"$PY" -B -m unittest discover -s scripts/common/bootstrap -p test_manage_embeddings.py -v
"$PY" -B -m unittest discover -s scripts/common/common -p test_embedding_cardinality.py -v
"$PY" -B -m unittest discover -s scripts/common/common -p test_embedding_consumers.py -v
```

The first check uses in-memory Qdrant and a synthetic encoder to verify registration, new collection dimensions, source preservation, input IDs,
prefix-based document/query processing, truncation rejection, readback validation, and query model connections.
The second checks that input-text counts match tokenization/vectorization result counts and that limits are respected,
including prefixes, special tokens, and string retokenization. The third checks that WG-specific actual retrieval functions and
`board_semantic_probe.py` query processing/caches use registered query prefixes.
All three checks run without network access, actual weights, or production DBs.

Assess an actual model's suitability with `probe`, a small `migrate`, `query`, and work-question evaluation
using your own cache. After testing, clean up temporary inputs, unnecessary logs, and test collections you own; retain only the adopted
profile, required receipts, and operating guidance.
