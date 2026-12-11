# 로컬 임베딩 모델 선택과 전환

기본 모델 `BAAI/bge-m3`를 그대로 사용할 수 있습니다. 다른 모델이 자신의 언어·자료·검색 목적에
더 적합한지 비교하고 싶을 때 이 안내를 따라 **새 컬렉션에서 시험한 뒤 사용할 기능에 연결**하세요.
기존 컬렉션과 문서 조각의 식별자 `chunkId`는 보존하면서 비교할 수 있습니다.

**인코더**는 텍스트를 수치 벡터로 바꾸는 모델과 처리 설정입니다. **컬렉션**은 같은 처리로 만든
벡터를 모아 두는 저장 단위이며, 각 점에는 본문·출처 등의 **payload**도 함께 저장합니다.
본문을 적재할 때와 질문을 검색할 때 같은 모델·판본과 등록된 문서·질의 처리 규칙을 사용해야 합니다.

| 하려는 일 | 읽을 곳 |
|---|---|
| 기존 모델로 새 문서만 추가하기 | [자료 갱신 안내](internal_update_guide.md) |
| 다른 모델을 작게 비교하기 | [처리 계약](#2-현재-지원하는-모델-처리-계약) → [등록](#3-추가-모델과-컬렉션-등록) → [생성](#4-먼저-작은-범위로-새-컬렉션을-생성) |
| 새 모델을 검색·신규 수집에 적용하기 | [기능 연결과 복구](#5-새-모델로-실제-검색하고-필요한-기능에-연결) |

처음 구축한다면 [설치 안내](internal_install_guide.md)를 먼저 완료하세요.
업무 목적과 자료 선택은 [에이전트 작업 안내](internal_agent_workflow.md)에서 정할 수 있습니다.

## 1. 어떤 변경이 필요한가

청크는 문서를 검색에 사용할 크기로 나눈 본문 조각이고, 청커는 그 분할을 수행하는 도구입니다.

| 목적 | 작업 |
|---|---|
| 새 회의·문서 추가 | 기존 모델·청커로 해당 자료를 적재 |
| 검색 필터용 속성 추가 | payload를 갱신하고 필터를 검증 |
| 모델 성능·메모리·언어 적합성 비교 | 등록 프로필과 별도 컬렉션으로 비교 |
| 선택 자료의 모델 교체 | 선택한 원본 컬렉션을 새 모델로 재생성한 뒤 검색기에 연결 |
| 청크 경계까지 변경 | 기준 파싱 트리에서 재분할하고, 그 chunkId를 참조하는 검색·관계 자료도 갱신 |

벡터 차원은 한 벡터에 들어 있는 수의 개수입니다. 차원이 같아도 모델이 달라지면 벡터의 의미와
거리 기준이 달라지므로, 같은 컬렉션의 본문과 질문은 같은 모델·판본·입력 처리로 생성하세요.

TS/TR 선택 구축의 검사는 저장된 전체 점의 차원·Cosine 거리 설정·유한값·단위 길이를
확인합니다. 규격·Release별 본문 한 건은 같은 인코더로 다시 계산해 저장 벡터와 대조하고,
모델 판본·입력 SHA·코사인 유사도를 표본 기록에 남깁니다. 인코딩·저장이 일치하는지 확인하는
검사이며, 검색 관련성은 자신의 질문과 정답 근거로 별도 평가합니다.
어느 자료부터 다시 처리할지 판단할 때에는 [재임베딩 정책](../../tsg/build/standards/reembedding_policy.md)을
따릅니다.

```mermaid
flowchart TD
    A["고정 모델·입력 등록<br/>로컬 probe"] --> B["새 소량 컬렉션 생성<br/>읽기 검증"]
    B --> C["실제 질문과 원문 근거 비교"]
    C --> D["검색·신규 적재 연결<br/>새 문서 적재와 조회"]
    D --> E["확인한 경로 전환<br/>기존 모델·컬렉션 보관"]
    E -->|복구가 필요할 때| F["이전 모델·컬렉션·설정 복원<br/>재확인"]
```

그림의 전환 단계에서는 기존 자료 검색과 앞으로 들어올 자료의 적재를 함께 확인합니다.
이전 컬렉션과 설정은 비교·전환 과정 전체에서 보존하세요.

## 2. 현재 지원하는 모델 처리 계약

추가 프로필은 Hugging Face의 **고정 commit에 있는 SentenceTransformer 모델**을 대상으로 합니다.
commit은 모델 파일의 특정 판본을 가리킵니다. 본문과 질문에 `SentenceTransformer.encode`
경로를 적용하고, 하나의 수치 벡터를 정규화하여 코사인 유사도를 사용하는 Qdrant 컬렉션에
저장합니다. 본문과 질문에 다른 문자열 접두사가 필요한 모델은 아래 `text_prefix` 설정을 사용합니다.
실행 전에 모델의 실제 차원과 토큰 수용 한도를 확인하세요.

모델 로더·토크나이저·파일 해시 기록은 등록한 commit의 Hugging Face 캐시 경로를 함께
사용합니다. 모델 파일은 설치 도구로 먼저 받고, 구축·검색 중에는 해당 로컬 캐시를 읽습니다.

모델을 고를 때에는 승인 에이전트와 다음을 확인하세요.

- 같은 `encode` 경로로 본문과 질의를 처리할 수 있는지, 접두사 등 모델 카드의 권장 입력 형식과 실제 설정.
- 업무 자료의 언어와 길이, CPU/GPU 메모리, 라이선스와 사내 사용 조건.
- 실제 문서·질문 소량에서의 검색 순위, 필터, 출처 본문과 chunkId 연결.

### 2.1 문서·질의 접두사를 적용한다

모델 카드가 본문에는 `passage: `, 질의에는 `query: `를 요구한다면, 3절에서 만드는 해당
인코더 선언에 다음 `adapter` 항목을 추가합니다. 모델명·commit·차원·토큰 한도는 선택한
모델의 실제 값으로 지정하세요. 아래는 입력 형식의 예시이며 특정 모델의 검색 품질을 뜻하지 않습니다.

```json
{
  "adapter": {
    "type": "text_prefix",
    "document_prefix": "passage: ",
    "query_prefix": "query: "
  }
}
```

`adapter`를 생략하면 원래 입력을 사용합니다. 지정하면 `embed_local()`은 문서 접두사를,
`embed_query_local()`은 질의 접두사를 한 번 붙입니다. 접두사 뒤의 공백도 설정의 일부입니다.
두 접두사는 각각 제어문자를 제외한 1~256자의 문자열로 지정합니다.
적재·`migrate`에는 **접두사를 붙이기 전의 입력**을 전달하세요. 중앙 인코딩 경로가 접두사와
특수 토큰까지 포함해 길이를 계산하고, 한도를 넘으면 접두사를 보존하면서 본문을 줄입니다.
`migrate`는 본문이 한 건이라도 잘리면 새 컬렉션을 만들기 전에 멈춥니다.

처리 구현은 [`embedding_registry.py`](../../../scripts/common/common/embedding_registry.py)에 있습니다.
개인 기능에서도 문서는 `embed_local(encoder, texts)`, 질의는
`embed_query_local(collection, query)`를 사용합니다. 이미 인코더를 선택한 검색기에서는
`embed_local(encoder, [query], input_kind="query")`로 같은 질의 처리를 호출할 수 있습니다.
`manage_embeddings.py probe`는 문서·질의를 모두 인코딩하고, `probe`·`migrate`·`query`의
`encoder`와 `encoder_sha256`에 접두사를 포함한 모델 처리 설정을 기록합니다.

### 2.2 별도 구현이 필요한 모델을 구분한다

`text_prefix`는 문자열 접두사와 모델 자체의 일반 `encode`만 지원합니다. 암묵적인 기본
`prompt_name`이 설정된 모델은 로드 단계에서 거절하며, remote code도 허용하지 않습니다.
`modules.json`에 선언된 모듈은 설치된 `sentence_transformers` 패키지에 속해야 하며,
모듈 경로는 해당 캐시 스냅샷 안에 있어야 합니다.
별도 pooling, 모델별 instruction 템플릿, sparse/hybrid 벡터를 사용하는 후보는 그 처리를
구현하고 검증해야 합니다. 등록 JSON에 이러한 옵션이나 알 수 없는 어댑터 종류를 넣으면 등록을
거절합니다. 확장할 때에는 `load_local_encoder()`·`embed_local()`·`embed_query_local()`과
`manage_embeddings.py`의 생성·검색 경로를 함께 맞추세요. 검색 품질은 자신의 질문과 정답 근거로 비교합니다.

비교할 모델은 작은 컬렉션에서 하나씩 실행하세요. DB와 다른 모델이 사용 중인 메모리를
확인한 뒤 인코딩 배치와 자료 범위를 늘립니다. 점검 방법은
[메모리와 서비스 점검](internal_agent_workflow.md#resource-safe-execution)을 참고하세요.

<a id="3-추가-모델과-컬렉션-등록"></a>

## 3. 추가 모델과 컬렉션을 등록한다

예제는 로컬 CPU에서 소량 동작을 확인한 `sentence-transformers/msmarco-distilbert-base-tas-b`를
사용합니다. 자신의 업무에 채택할지는 실제 검색 결과를 비교해 정하세요.

**1. 프로필을 만들고 선언을 확인하세요.** 현재 데이터를 사용하는 작업 루트에서 실행합니다.
`PY`는 설치 안내·사용자 매뉴얼에서 지정한 설치 Python의 절대 경로를 유지하세요.
새 셸에서 `PY`가 아직 없다면 **설치한 배포본의 루트**에서 설치 프로필에 맞게 지정합니다.
CPU는 `.venv-cpu`, GPU는 `.venv`를 사용합니다.

```bash
PY="$PWD/scripts/common/bootstrap/.venv-cpu/bin/python" # CPU 프로필
# GPU 프로필로 설치했다면 위 명령 대신 다음 명령을 사용합니다.
# PY="$PWD/scripts/common/bootstrap/.venv/bin/python"
```

소량 검증의 `source_only_work_root`에는 가상환경이 없습니다. 그 작업 폴더로 이동해도
설치 배포본의 `PY`를 그대로 사용하고, 아래 명령으로 경로를 확인한 뒤 프로필을 만듭니다.

```bash
: "${PY:?설치한 Python의 절대 경로를 먼저 지정하세요}"
test -x "$PY" || { echo "설치한 Python 경로를 확인하세요: $PY" >&2; exit 1; }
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

프로필 파일이 이미 있으면 생성 명령이 중단됩니다. 기존 설정을 확인한 뒤 다른 파일명으로
새 프로필을 만들거나, 보관한 원본과 변경 내용을 비교해 편집하세요.

`inspect` 출력에서 모델 키와 새 컬렉션 이름을 확인하세요. 기존 모델 키와 컬렉션 선언은
보존되며, 잘못된 선언은 전체 등록 전에 거절합니다. `revision`에는 40자리 commit을 쓰고,
`dim`과 `max_tokens`는 모델의 실제 설정과 맞추세요.
`max_tokens`에는 모델이 붙이는 특수 토큰과 설정한 문서·질의 접두사도 포함됩니다.
인코딩할 때 본문에 남는 토큰 수를 확인하고, 잘라낸 문자열도 접두사와 합친 뒤 다시 토큰화해
한도를 확인합니다. 접두사와 특수 토큰만으로 한도가 소진되면 실행을 거절합니다.

**2. 모델 파일을 준비하고 한 문장을 인코딩하세요.** 인터넷을 사용할 수 있는 준비 단계에서
고정 판본의 가중치를 받습니다. 아래는 예제 모델에 필요한 파일을 한정하는 명령입니다.
다른 모델을 선택했다면 해당 모델의 구성에서 파일 목록을 정하세요.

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

`probe`는 준비된 로컬 캐시만 사용합니다. 결과에서 다음을 확인하고 파일 목록을 보관하세요.

- `state: local_encoder_verified`, 문서의 `dimension`과 질의의 `query_dimension`.
- 접두사를 포함한 `encoder` 설정과 그 `encoder_sha256`.
- 모델 commit, 파일별 크기·SHA-256과 파일 집합의 `files_sha256`.

파일 해시는 내용을 식별하는 값입니다. 도구는 인코딩 전후에 다시 해시하여 실행 중 모델 파일이
바뀌었는지도 확인합니다.
기본 `doctor --fetch-model`과 `install.sh`의 설치 모델은 계속 기본 BGE-M3입니다.

**3. 사용할 도구에 프로필을 전달하세요.** 여러 도구에서 사용하려면 `.env`에 아래 한 줄을
설정하고 프로세스를 새로 시작하세요. 한 번의 관리 명령에는 위의 `--config`를 사용할 수 있습니다.

```dotenv
SPECTRA_EMBEDDING_CONFIG=logs/common/embeddings/profile.json
```

현재 셸에 이미 내보낸 `SPECTRA_EMBEDDING_CONFIG`가 있으면 그 값이 `.env`보다 우선합니다.
`.env`의 설정을 적용하려면 해당 셸에서 `unset SPECTRA_EMBEDDING_CONFIG`를 실행한 뒤 도구를 새로 시작하세요.

`logs/`의 프로필·가중치 검사 결과·이전 실행 기록은 자신의 PC 실행 기록입니다. 재사용할 팀 프로필은
선별한 모델 선언과 사용 조건을 검토하여 소스 설정으로 관리하고, 가중치는 각 PC에서 준비합니다.

<a id="4-먼저-작은-범위로-새-공간을-생성"></a>

<a id="4-먼저-작은-범위로-새-컬렉션을-생성"></a>

## 4. 작은 범위로 새 컬렉션을 생성한다

`manage_embeddings.py migrate`는 **선택한 원본 컬렉션 전체**를 읽어 새 컬렉션을 만듭니다.
`--max-points`는 임의로 일부만 고르는 옵션이 아니라 원본 크기의 상한입니다. 원본이 상한보다
크면 계획 단계에서 멈춥니다.

처음에는 이미 작게 구축한 컬렉션이나 기준 파싱 자료에서 별도로 준비한 소량 컬렉션을
사용하세요. 운영 컬렉션을 지정한 채 상한만 늘리기 전에 실제로 다시 만들 자료 범위를 확인하세요.

임베딩 입력은 두 방식 중 하나로 명시합니다.

| 입력 | 선택 기준 |
|---|---|
| `--inputs canonical-inputs.jsonl` | 기준 적재기가 실제로 만든 문자열. 제목·문맥 머리줄이 있는 계열에 사용 |
| `--text-field text` | 지정한 payload 필드 자체가 원하는 임베딩 입력인 경우. 단순 본문 모델 비교에 사용 |

JSONL은 포인트당 `{"id": 123, "text": "제목과 본문을 포함한 실제 임베딩 입력"}` 한 줄입니다.
포인트 ID 집합이 원본과 정확히 같아야 합니다. TSG_RAN TR처럼 적재 시 붙인 제목이 payload에
없는 계열은 기준 적재기의 입력 생성 코드로 다시 만듭니다. `--text-field`로 본문만 선택하면
그것이 새 입력 정책이라는 사실을 실행 기록과 비교 조건에 남깁니다.

다음은 원본 포인트가 6개인 소량 컬렉션을 준비한 경우의 예시입니다. 실제 이름과 상한은
자신이 준비·확인한 값으로 바꿉니다. JSON 프로필에도 그 새 target 이름을 등록합니다.

```bash
"$PY" -B scripts/common/bootstrap/manage_embeddings.py \
  --config logs/common/embeddings/profile.json \
  migrate --url http://localhost:6333 \
  --source ran1_ts_sections_sample --target ran1_tasb_ts_sections \
  --max-points 6 --inputs logs/common/embeddings/canonical-inputs.jsonl
```

**계획 확인:** `state: planned`, 원본·입력 SHA, 포인트 수와 목표 인코더를 읽으세요.
확인한 같은 명령에 `--execute`를 붙이면 로컬 인코딩과 새 컬렉션 적재를 수행합니다.
토큰 한도로 본문이 잘릴 경우 새 컬렉션을 만들기 전에 멈춥니다. 이때에는 본문 길이를 수용하는
모델을 선택하거나, 기준 파싱 트리와 그 청크를 참조하는 데이터까지 함께 갱신한 뒤 다시 시험하세요.

계획과 실행 모두 Qdrant의 선택 컬렉션을 읽고 임시 디스크에 정렬·대조용 자료를 저장합니다.
`--max-points`는 허용할 전체 포인트 수의 상한이며, `--batch-size`는 한 번에 읽고 인코딩할
건수입니다. 기본 배치는 4건입니다. 전체 벡터를 Python 목록에 모으는 대신 배치마다 처리하므로,
모델과 DB의 메모리 사용량을 확인하면서 배치를 조절할 수 있습니다. 임시 폴더에는 원본·새 벡터·
읽기 검증 자료가 저장되므로 해당 디스크에도 여유가 필요합니다. 임시 파일은 명령 종료 시
정리됩니다. 모든 입력의 토큰 길이와 벡터를 확인한 뒤 새 컬렉션을 생성합니다.

**실행 결과 확인:** `state: verified`, `identity_payload_equal: true`,
`vectors_readback_verified: true`를 확인하세요. 도구는 ID·payload·float32 벡터를 다시 읽고,
원본 내용의 실행 전후 해시도 대조합니다. 원본 컬렉션과 기존 검색 연결은 보존됩니다.
필드 인덱스의 자료형은 새 컬렉션에 복사하며, 운영 규모의 인덱스 옵션·optimizer·shard 설정은
별도 용량 계획에서 검토하세요.

이미 존재하는 target은 거절합니다. 적재 도중 실패하면 원본과 기존 검색 경로를 보존하고,
생성 중인 target은 조사할 수 있도록 남깁니다. 실패 원인을 해결한 뒤 새 이름으로 다시
시험하며, 소유한 실패 시험 컬렉션만 확인 후 정리합니다.

<a id="5-새-모델로-실제-검색하고-필요한-기능에-연결"></a>

## 5. 새 모델을 검색과 필요한 기능에 연결한다

```bash
"$PY" -B scripts/common/bootstrap/manage_embeddings.py \
  --config logs/common/embeddings/profile.json \
  query --url http://localhost:6333 \
  --collection ran1_tasb_ts_sections --text 'handover procedure' --top 5
```

먼저 위 질의로 `ran1_tasb_ts_sections`에 연결된 로컬 모델을 확인하세요. 응답의 모델,
payload·chunkId·점수를 읽고 실제 원문과 대조합니다. 한 문장 인코딩과 컬렉션 생성에 이어,
자신의 업무 질문에서 필요한 근거를 찾을 수 있는지 확인하는 단계입니다.

기준 파싱 자료에서 새로 적재할 때 RAN1 TS 적재기는 `--collection`과 선언된 차원을 지원합니다.
이 명령은 준비된 RAN1 TS 입력 범위 전체를 대상으로 하므로 소량 시험 범위를 먼저 확인합니다.

```bash
"$PY" -B scripts/tsg/RAN/formal/RAN1/phase-7/qdrant/01_load_qdrant.py \
  --collection ran1_tasb_ts_sections
```

[RAN1 TS 검색 검증기](../../../scripts/tsg/RAN/formal/RAN1/phase-7/validation/01_validate_search.py)의
Python `Config(collection_name="...")`도 해당 컬렉션의 인코더를 선택하며 최신 본문을 조회합니다.
Release를 지정해 조회할 때는 사용자 매뉴얼에서 안내하는
[`board_semantic_probe.py`](../../../scripts/capability/answer/answer_pipeline/board_semantic_probe.py)를 사용합니다.
입력 JSON에서 `collection`을 새 이름으로 지정하면 같은 모델 선언으로 인코딩합니다.
`board_semantic_probe.py`는 `_ts_sections`·`_tr_sections` 접미사로 TS·TR 컬렉션을 구분합니다.
`release_filter`는 두 계열의 `specReleases`를 검사하며, 규격 번호 필터는 TS의 `specNumber`와
TR의 `trNumber`를 사용합니다. Release를 생략하면 과거 판본 전용 포인트를 제외한 최신 본문을
조회합니다. 컬렉션 이름으로 자료 유형을 판별하는 다른 도구도
해당 분기와 실제 필터를 함께 점검합니다.

여러 구축본이나 새 모델의 컬렉션을 같은 읽기 도구에서 조회하려면
[여러 구축본 조회 설정](internal_user_manual.md#workspace-queries)에 실행 루트·DB 주소와
논리 이름별 실제 컬렉션을 지정할 수 있습니다. 각 실제 컬렉션은 해당 구축본의 임베딩
프로필에 등록합니다. 이 설정은 `board_workspace.py`의 검색·본문 회수에 적용되며,
신규 적재와 기존 기능의 기본 목적지까지 전환할 때는 아래 절차를 함께 수행합니다.

기능 전반의 기본 모델과 컬렉션 연결을 전환하려면 승인 에이전트에게 다음 범위로 작업을 맡깁니다.

1. 실제 사용하는 컬렉션·자료 계열·검색 기능과 원본 임베딩 입력을 만드는 코드를 목록화합니다.
2. 전환할 자료 유형별 컬렉션을 새 이름으로 생성하고 모델 파일·입력·ID·payload·벡터를 검증합니다.
3. 기능의 기본 컬렉션 선택, TS·TR 판본 필터, 파생 청크 검색, 신규 회의·규격 갱신 적재기의
   목적지를 같은 프로필에 연결합니다. 컬렉션 이름이 고정된 도구에는 해당 연결을
   코드·설정으로 추가합니다. 예를 들어
   [`reconcile_capability_source_rows.py`](../../../scripts/tsg/RAN/formal/common/phase-7/reconcile_capability_source_rows.py)는
   RAN2 capability의 기존 벡터를 1024차원으로 검사합니다. 이 보수 경로까지 전환한다면
   해당 검사와 실제 목적지·모델 선언을 함께 맞추고 별도로 검증합니다. 의미 벡터로 만든 파생 산출물도 점검합니다.
4. 실제 업무 질문·필터·KG 근거 참조·새 자료 추가를 소량으로 실행하고, 기본 모델 결과와 비교합니다.
5. 검증한 경로의 설정을 전환하고 이전 컬렉션·설정·원본을 복구 가능하게 보존합니다.

추가 프로필은 등록한 컬렉션을 사용할 때 적용됩니다. 모든 기능의 기본값까지 전환하려면
위에서 확인한 검색·갱신 경로를 함께 변경하세요. 모델이나 청크 분할기가 달라진 구축은
별도 실행용 코드 폴더와 검증 기록으로 관리합니다. 이전 bootstrap 상태에 이어 붙이면 실행 시점의
모델·입력과 상태가 맞지 않게 됩니다.

Phase-11 자동 갱신은 운영 설정의 목적지를 하위 적재기에 전달하고 실제 대상 일치를
사전 검사합니다. 새 컬렉션은 로컬 인코더 선언에 등록하고, TS·CR·TR별 설정과 조회 목적지를
함께 맞추세요. 지원 설정과 Phase-10의 적용 범위는
[갱신 안내](internal_update_guide.md#1-실행-전에-대상과-선행-상태-확인)를 따릅니다.
새 문서 적재·검색의 회귀 검사로 연결을 확인한 뒤 업무에 적용합니다.

### 전환 후 새 자료와 복구 경로 확인

전환을 완료하기 전에 **새 문서 한 건을 실제 적재한 뒤 같은 검색기로 찾아보세요.**
Phase-10·11의 목적지와 적재기가 새 컬렉션의 등록 모델을 사용하는지도 함께 확인합니다.
이 시험으로 기존 자료 조회와 앞으로 추가할 자료의 적재가 같은 모델·컬렉션을 사용하는지 알 수 있습니다.
이메일 앵커처럼 의미 벡터를 사용해 만든 파생 산출물도 새 모델·컬렉션에서 다시 검증하세요.

복구할 때에는 같은 세대의 **모델·컬렉션·프로필·검색 및 적재 목적지·하류 참조**를 함께
되돌리세요. 모델의 고정 revision과 파일 검증 기록도 보관해야 합니다. 새 자료가 새 컬렉션에만
추가되었다면 이전 경로로 돌아간 뒤 그 자료도 조회할 수 있는지 확인하세요.

보존한 설정과 컬렉션으로 돌아가 소량 검색·신규 적재를 다시 확인한 뒤, 이전 컬렉션의 보관
기간을 정하세요. 소스 자체의 갱신과 개인 변경 보존은
[소스 갱신 절차](internal_update_guide.md#7-배포-소스-갱신과-개인-변경을-함께-유지하기)를 따릅니다.

## 6. 유지할 검사

```bash
"$PY" -B -m unittest discover -s scripts/common/bootstrap -p test_manage_embeddings.py -v
"$PY" -B -m unittest discover -s scripts/common/common -p test_embedding_cardinality.py -v
"$PY" -B -m unittest discover -s scripts/common/common -p test_embedding_consumers.py -v
```

첫 검사는 메모리 안의 Qdrant와 합성 인코더로 등록, 새 컬렉션의 차원, 원본 보존, 입력 ID,
접두사를 적용한 문서·질의 처리, 잘림 거절, 읽기 검증과 질의 모델 연결을 확인합니다.
두 번째 검사는 입력 텍스트 수와 토큰화·벡터화 결과의 수가 맞는지, 접두사·특수 토큰·문자열
재토큰화를 포함해 한도를 지키는지 확인합니다. 세 번째 검사는 WG별 실제 검색 함수와
`board_semantic_probe.py`의 질의 처리·캐시가 등록된 질의 접두사를 사용하는지 확인합니다.
세 검사 모두 네트워크·실제 가중치·운영 DB가 필요하지 않습니다.

실제 모델의 적합성은 자신의 캐시에서 `probe`, 소량 `migrate`, `query`와 업무 질문 평가로
확인하세요. 시험 후 임시 입력·불필요한 로그와 소유한 시험 컬렉션을 정리하고, 채택한
프로필·필수 실행 기록·운용 안내만 보관하세요.
