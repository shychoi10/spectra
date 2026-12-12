# 재임베딩 정책

> **목적**: Qdrant 컬렉션을 재임베딩할 때 영향받는 청크만 다시 처리할 수 있는지 먼저 확인하고, 필요한 범위와 복구 방법을 정한다.
> **적용 범위**: [운영 규칙서 §3.6](../../../common/process/spectra_operations_rulebook.md#36-재임베딩의-범위와-복구-방법을-정한다)의 결정 절차를 구체화한다. 계획에는 영향 청크, 선별 가능성, 복구 방법과 결과 검증 근거를 포함한다. 임베딩 모델은 [로컬 모델 교체 안내](../../../common/process/internal_embedding_guide.md)와 `embedding_registry` 선언을 따른다.

## 1. 핵심 원칙

### 영향받는 청크의 선별 가능성을 먼저 확인한다

변경 사유가 생기면 원문·파싱 트리·적재 ID를 대조해 영향 청크를 식별한다. 그 청크만 재처리할 수 있으면 해당 범위를 선택한다. 전체 재임베딩이 필요한 경우에는 §2.2의 확인 절차를 거쳐 컬렉션별 실행 범위를 정한다.

### 변경 사유별 선별 가능성

| 변경 사유 | 선별 가능 | 선별 방법 |
|---|---|---|
| HARD_MAX 정책 변경 | 가능 | 본문을 다시 토큰화해 위반 청크를 식별한다. 정본 트리에서 재분할한 뒤 적재기의 교체 계약에 따라 기존 청크를 정리하고 새 청크를 업서트한다 |
| 추출 대상 추가 (예: ASN.1 description 표) | 가능 | 원문에서 신규 대상을 추출해 선언된 컬렉션에 적재한다. 기존 청크의 경계도 바뀌면 영향 문서 전체를 비교한다 |
| 임베딩 모델 변경 (승인된 로컬 인코더 간 변경) | 해당 컬렉션 전체 필요 | 새 인코더 공간을 사용하는 컬렉션의 모든 청크를 재임베딩한다 |
| 메타데이터 필드 추가 (예: specVersion) | 벡터 재사용 | Qdrant payload만 갱신한다 |
| 조회용 컬렉션명 추가 | 벡터 재사용 | 기존 컬렉션을 가리키는 Qdrant alias를 추가한다 |
| 파싱 버그 수정 (특정 규격·절만 해당) | 가능 | 영향 규격·절을 식별해 해당 청크를 재처리한다 |
| [수집 범위 계약](data_collection_scope.md) 안의 데이터 카테고리 추가 | 가능 | 선언된 새 컬렉션에 적재한다. 기존 컬렉션과 공유하는 청크·메타데이터의 변경 여부도 확인한다 |

영향 문서를 식별할 수 있는 변경은 선별 재처리를 우선한다. 모델 변경은 새 인코더 공간을 사용하는 컬렉션의 모든 청크를 다시 임베딩한다. 전체 입력에 적용되는 정규화·청크 경계 변경도 실제 영향 범위를 먼저 측정한다.

## 2. 절차

### 2.1 선별 재임베딩 가능 여부 검토

저장소 루트에서 설치 가상환경의 Python을 선택한 뒤 검사한다. 아래 두 검사는 현재 로컬 Qdrant와 입력 자료를 조회한다. 토큰 수 검사에는 기본 BGE-M3 모델의 로컬 토크나이저도 필요하다. 다른 인코더를 쓰는 컬렉션은 해당 인코더의 토크나이저와 한도로 별도 점검한다.

```bash
PY="$PWD/scripts/common/bootstrap/.venv-cpu/bin/python" # CPU 프로필
# GPU 프로필로 설치했다면 다음 경로를 사용합니다.
# PY="$PWD/scripts/common/bootstrap/.venv/bin/python"
# HARD_MAX 변경 시: 위반 청크와 컬렉션별 위반 수를 확인한다.
"$PY" -B scripts/common/validation/validate_chunk_quality.py --all

# 추출 규칙 변경 시 원문과 적재 결과의 참고 집계를 확인한다.
"$PY" -B scripts/common/validation/audit_extraction_completeness.py --all-collections
# 출력: 선택된 DOCX의 패턴 출현 수와 컬렉션 내 패턴 포함 청크 수 (참고 집계)
```

영향 청크는 같은 판본의 원문 항목과 정본 파싱 트리·적재 point ID를 대조해 확정한다. 위 추출 보고서는 원문 출현 수와 패턴 포함 청크 수를 서로 다른 단위로 집계하므로 누락 청크 목록이나 완전성 판정을 대신하지 않는다. 검사 범위와 오류 구분은 [추출 정책 §3.1](extraction_policy.md)을 따른다.

**검토 기준**: 아래 비율은 작업량 판단을 위한 참고값이다. 정확한 교체 범위와 복구 가능성을 함께 확인한다.

- 영향 청크가 전체의 5% 미만이면 선별 재처리를 우선한다.
- 영향 청크가 5% 이상 50% 미만이면 선별 재처리의 작업량과 전체 처리의 작업량을 비교한다.
- 영향 청크가 50% 이상이면 §2.2에 따라 전체 재임베딩의 필요성도 검토한다.

### 2.2 전체 재임베딩이 필요한 경우의 확인 절차

[운영 규칙서 §3.6](../../../common/process/spectra_operations_rulebook.md#36-재임베딩의-범위와-복구-방법을-정한다)에 따라 다음을 확인한다.

1. 현재 검사 결과와 변경 근거를 대조해 재임베딩의 필요성을 확인한다.
2. 샘플 5~10건으로 변경 전후 결과를 비교한다.
3. 실측 처리량으로 시간·메모리·저장 공간을 추산한다. 1만 청크를 넘는 전체 재처리는 마지막 수단으로 검토하며, 실행 전 근거와 대안을 제시해 사용자 확인을 받는다.
4. alias, payload 갱신, 부분 재임베딩으로 목적을 달성할 수 있는지 확인한다.
5. 삭제 전에 스냅샷과 alias를 보존하고 복구 절차를 준비한다.
6. 컬렉션마다 입력과 변경 영향을 확인해 실행 범위를 각각 결정한다.

## 3. 선별 재임베딩 표준 도구 (5 WG 공통)

### 3.1 영향 청크 식별

| 도구 | 사용 시점 |
|---|---|
| `scripts/common/validation/validate_chunk_quality.py` | HARD_MAX 변경, chunker 정책 변경 — 한계 초과 chunks 식별 |
| `scripts/common/validation/audit_extraction_completeness.py` | 추출 패턴 변경 (IE description, capability 행 등) — 원문 출현·패턴 포함 청크 참고 집계. 실제 영향 청크는 동일 판본의 원문 항목·파싱 트리·적재 ID 대조로 식별 |
| `scripts/common/common/chunker.py` (`enforce_hard_max`) | 임베딩 인코더(bge-m3) 자신의 토크나이저로 잰 토큰 수 기반 — 한계 초과 chunk 를 **파싱 트리에서** 쪼갠다. 분할 후 아래 교체 계약에 따라 해당 WG·Phase의 적재기로 다시 적재한다 |

### 3.1.1 정본 파싱 트리에서 청크를 분할한다

적재기는 payload의 식별 정보로 point ID를 계산한다. TDoc 계열은
`md5(f"{tdocNumber}_{chunkIndex}")[:16]`, TS/CR/TR 계열은 `md5(chunkId)[:16]`.
같은 ID의 청크를 다시 적재하면 기존 포인트를 덮어쓴다. 정본 트리를 수정한 뒤 재적재하면 새 입력에 포함된 ID의 본문과 payload가 갱신된다.

업서트만 수행하는 경우 새 입력에 없는 포인트는 남는다. 재파싱으로 청크 수가 줄거나 문서가 입력에서 빠지면, 해당 포인트를 아래 교체 절차와 검증 도구로 확인한다.

| 계열 | 기존 포인트 처리 방식 |
|---|---|
| tdoc | `--recreate` 없이 돌리면 적재기는 지우지 않는다. `--recreate`는 전체 청크를 교체 대상으로 선택한다. 새 세대 적재와 기존 점 정리는 해당 적재기의 `create_collection`·`finish_replace` 계약을 따른다. tdoc 청크에는 chunkType 이 없어 `--chunk-type header`·`body` 는 지우기 전에 빈 선택으로 1 을 반환한다. 적재 뒤 `check_vdb_tree_parity.py` 가 고아(보유 − 트리)를 세어 막는다 |
| TS / CR / TR (Phase-7·8·9 `01_load_qdrant.py`) | `--recreate`로 새 세대를 적재한 뒤 기존 세대를 정리한다. 기본 교체 범위는 컬렉션 전체다. 벡터 설정이 같으면 같은 컬렉션에 업서트한 뒤 새 ID 목록 밖의 점을 지우고, 설정이 다르면 임시 컬렉션의 적재를 마친 뒤 교체한다. chunkType 하나를 통째로 바꾸는 `--chunk-type header`·`body` 는 CR(Phase-8)에만 성립한다. RAN5 CR 의 `body` 는 body 와 body_section 을 함께 고르고 함께 지운다(적재기 `CHUNK_TYPES`). RAN1~4 CR 의 `body` 는 body 만 고른다. 기본 TS·TR 산출물에는 chunkType 이 없어 `header`·`body` 는 지우기 전에 빈 선택으로 1 을 반환한다. 그 밖의 재적재는 줄어든 꼬리를 남기고, 고아를 세는 게이트도 없다 |
| 이메일 본문 · Resolution (E2 · E3 적재기) | 업서트 뒤 부모(threadKey · resolutionId)마다 이번 실행이 만들지 않은 id 를 지운다. 입력에서 빠진 부모는 `--prune-absent` 를 줄 때만 지운다 |

> **재파싱 후의 `--resume` 사용**: Phase-7·8·9 적재기는 ID가 이미 존재하면 본문·payload 변경 여부와 관계없이 해당 청크를 건너뛴다. 재파싱 후에는 적재기가 만들 임베딩 입력과 payload를 기존 포인트와 대조한다. 신규 포인트는 추가하고, 임베딩 입력이 바뀐 포인트는 재임베딩해 갱신한다. payload만 바뀐 포인트는 `set_payload`로 갱신하며, 사용하지 않게 된 키는 `delete_payload`로 정리한다. 기대 목록 밖 포인트는 복구 사본을 준비하고 해당 적재기의 교체 범위에 따라 정리한다. 변경된 포인트를 기존 ID 확인만으로 건너뛰는 실행은 피한다.
>
> Phase-8의 `totalChunks`·`chunkIndex`는 코퍼스 전체 순번이어서 CR 추가가 기존 payload에도 영향을 줄 수 있다. 최신층 표시(`isLatest`·`specReleases`)는 `02_load_release_points.py`가 별도로 갱신하므로 기본 적재기의 payload와 구분해 대조한다. TSG_RAN Phase-9는 TR 제목을 임베딩 입력 앞에 붙이고 그 제목을 payload에 저장하지 않는다. 기존 입력을 컬렉션만으로 복원할 수 없으므로 이 컬렉션은 전체 재임베딩 대상으로 정한다.

분할한 청크를 임의의 순번 ID로 컬렉션에 직접 넣으면 적재기가 계산한 ID와 달라진다. 이후 적재기는 임의 ID의 포인트를 갱신하지 못하고 같은 본문을 다른 ID로 다시 추가할 수 있다. 분할 결과와 ID는 정본 파싱 트리와 해당 적재기의 계산 규칙으로 관리한다.

정본 트리에서 유도한 ID와 컬렉션의 ID를 대조해 중복·누락·기대 목록 밖의 포인트를 확인한다. 정리가 필요한 포인트는 ID와 변경 전 payload·벡터를 기록한 뒤 해당 적재기의 교체 계약에 따라 처리한다. TDoc 계열은 `check_vdb_tree_parity.py`로 트리와 컬렉션의 ID 집합을 확인한다.

청크 본문·경계를 바꾸는 부분 재처리는 정본 트리를 수정하고, 기존 청크와 새 청크를 비교한 뒤 적재기의 교체 계약에 따라 재적재한다. 분할 결과는 임베딩 인코더의 토크나이저로 한도를 다시 확인한다. payload만 바뀌는 경우는 §3.4를 적용한다.

### 3.2 부분 재처리 패턴

아래 의사코드는 처리 순서를 설명한다. 실제 실행에는 해당 WG·문서 종류의 파서와 적재기를 사용한다.

```python
# 1. 위반 포인트의 정본 파싱 트리와 문서 범위를 식별
sources = identify_source_documents_with_violation(collection)
# 2. 트리의 청크를 재분할하고 chunkId·순번·출처를 함께 갱신
for source in sources:
    rebuild_parsed_tree(source)
# 3. 해당 적재기의 교체 계약으로 구 청크 제거·재적재 후 검증
rerun_loader_for_sources(sources)
assert validate(collection).passes
```

### 3.3 Alias 패턴 (네이밍 변경)

```python
from qdrant_client import models

# 기존 컬렉션을 보존하면서 새 조회 이름을 연결한다.
qdrant.update_collection_aliases(change_aliases_operations=[
    models.CreateAliasOperation(create_alias=models.CreateAlias(
        alias_name="new_name", collection_name="old_name"))
])
```

alias는 조회 이름을 연결한다. 임베딩 모델을 바꾸는 작업에는 새 컬렉션과 해당 인코더 선언을 함께 준비한다.

### 3.4 Payload 업데이트 (메타 추가)

```python
# 벡터는 그대로, payload만 갱신
for batch in batched(point_ids, 256):
    qdrant.set_payload(collection_name=collection, payload={"specVersion": "V18.6.0"}, points=batch)
# 기존 벡터를 재사용하므로 임베딩 모델을 호출하지 않는다.
```

## 4. 재임베딩 결정 기록 (의무)

재임베딩을 진행할 때 다음 정보를 `logs/common/reembedding/<date>_<reason>.md`에 기록한다.

| 항목 | 내용 |
|---|---|
| 변경 사유 | (예: 토큰 한도·추출 규칙 변경) |
| Step 0 검토 결과 | 선별 가능 여부와 영향 청크 수 |
| 선택한 절차 | 선별 재처리 / 전체 재임베딩 / 대체 방법 |
| 영향 청크 | 컬렉션별 수치 |
| 자원 추산 | 영향 청크·실측 처리량에 따른 로컬 GPU 처리 시간·메모리·저장 공간 |
| 사용자 확인 | 1만 청크를 넘는 전체 재처리 시 명시적 동의 시점 |
| 결과 검증 | violations / quality 게이트 PASS 증거 |

## 5. 실행 전 확인

실행 계획에 지정된 문서·판본·컬렉션이 실제 입력과 일치하는지 확인한다. 조회 이름만 바뀌는 작업은 alias로 처리하고, 모델이 바뀌는 작업은 새 인코더 선언과 컬렉션을 준비한다. 기존 포인트를 정리하는 작업에는 복구 사본과 변경 전후 ID 목록을 남기며, 완료 후 예상 ID·본문·payload와 검사 결과를 대조한다.

## 6. 참조

- [운영 규칙서 §3.6](../../../common/process/spectra_operations_rulebook.md#36-재임베딩의-범위와-복구-방법을-정한다) (범위 결정과 복구 방법)
- [로컬 임베딩 모델 교체 안내](../../../common/process/internal_embedding_guide.md) (인코더 선언과 새 컬렉션 검증)
- [청킹 표준](chunking_standards.md) (청크 분할과 토큰 한도)
- `scripts/common/validation/audit_extraction_completeness.py` (추출 패턴 참고 집계)
- `scripts/common/validation/validate_chunk_quality.py` (chunk 품질 검증)
- `scripts/common/common/chunker.py` (`enforce_hard_max` — 파싱 트리에서 청크를 분할한다)
- `scripts/common/data-integrity/check_vdb_tree_parity.py` (트리 ↔ 컬렉션 신원 집합 대조)
