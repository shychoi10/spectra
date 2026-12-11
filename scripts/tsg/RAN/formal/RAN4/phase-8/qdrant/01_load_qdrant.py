#!/usr/bin/env python3
"""
Phase-8 Step-2: CR Chunks Qdrant 적재

Spec: docs/tsg/RAN/formal/RAN4/phase-8/design-spec/tdoc_vectordb_specs(CR).md §3.9
- ran4_cr_chunks.json 로드 → 임베딩 생성 → Qdrant ran4_cr_chunks 컬렉션에 적재
- 임베딩: 컬렉션 선언(scripts/common/common/embedding_registry.py)이 정하는
         벡터 공간. 로컬 전용이다 — 외부 임베딩 API 는 쓰지 않는다.
- 컬렉션: ran4_cr_chunks, Cosine distance
- 페이로드 인덱스: chunkType, specNumber, tdocNumber, crNumber, category, workItem, meeting, strategy,
  chunkSectionId, clausesAffected (keyword) · chunkIndex, totalChunks, tokenCount (integer)

Input:  vectordb/parsed/cr/RAN4/ran4_cr_chunks.json
Output: Qdrant ran4_cr_chunks 컬렉션

사용법:
    python3 01_load_qdrant.py [--recreate] [--resume]
"""

import hashlib
import argparse
import functools
import time
from pathlib import Path
from typing import Iterator
from dataclasses import dataclass

from dotenv import load_dotenv

# .env 로드
PROJECT_ROOT = Path(__file__).resolve().parents[7]
load_dotenv(PROJECT_ROOT / ".env")

from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams, PointStruct
import sys

# 임베딩 입력 한도는 토큰 단위다. 모든 WG가 scripts/common/common의 공통 청커를 사용한다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
# 청크 JSON을 항목별로 읽는 json_stream은 RAN 공통 모듈이다.
_RAN_COMMON = PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common"
if str(_RAN_COMMON) not in sys.path:
    sys.path.insert(0, str(_RAN_COMMON))
import json_stream  # noqa: E402
from common import qdrant_generation  # noqa: E402
from common.operation_targets import child_qdrant_settings  # noqa: E402

_QDRANT_HOST, _QDRANT_PORT, _CR_COLLECTION = child_qdrant_settings("RAN4", "ran4_cr_chunks")
from common.embedding_registry import (  # noqa: E402
    embed_local,
    encoder_for,
    local_encoder_for,
)
from common.gpu_duty import rested  # noqa: E402
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse


# Qdrant 호출 제한 시간은 120초다. 기존 httpx 기본값 5초를 넘긴 업서트로
# 5시간 적재가 중단된 기록을 반영한다. phase-7 적재기와 같은 값을 사용한다.
QDRANT_TIMEOUT = 120


def _with_retry(fn, *a, **kw):
    """이 적재기의 대기 한도와 시간 함수를 공통 재시도에 전달한다."""
    from common.qdrant_retry import call_with_retry
    return call_with_retry(fn, a, kw, max_wait=QDRANT_TIMEOUT, sleep=time.sleep)


# =============================================================================
# 설정 (Phase-7 패턴)
# =============================================================================

@dataclass
class Config:
    """설정."""
    # Qdrant
    qdrant_host: str = _QDRANT_HOST
    qdrant_port: int = _QDRANT_PORT
    collection_name: str = _CR_COLLECTION  # Spec Step-3 상세 §3.6 · Appendix A [P8-V10]


    # 배치 처리: 등록된 인코더의 provider별 기본값을 적용한다.
    # batch_size는 임베딩·업서트 호출당 청크 수, encode_batch_size는 GPU forward당 문장 수다.
    # 실측(표본 512청크·평균 3,276자·RTX 5070 Ti): 적재 배치 128·인코더 배치 4는
    # 21.3 chunks/s, 적재 배치 4는 13.7, 인코더 배치 32는 1.2 chunks/s였다.
    batch_size: int = 0         # 0 = 등록된 인코더의 provider별 기본값
    encode_batch_size: int = 0  # 0 = 등록된 인코더의 provider별 기본값

    # 경로
    chunks_path: Path = PROJECT_ROOT / "vectordb" / "parsed" / "cr" / "RAN4" / "ran4_cr_chunks.json"

    def __post_init__(self):
        self.encoder = encoder_for(self.collection_name)
        local = self.encoder.provider == "local"
        if not self.batch_size:
            self.batch_size = 128 if local else 30
        if not self.encode_batch_size:
            self.encode_batch_size = 4 if local else self.batch_size

    @property
    def embedding_model(self) -> str:
        return self.encoder.model

    @property
    def embedding_dim(self) -> int:
        return self.encoder.dim


# =============================================================================
# 임베딩 클라이언트 (Phase-7 동일)
# =============================================================================

class EmbeddingClient:
    """컬렉션명에 등록된 인코더로 임베딩한다.

    인코더는 scripts/common/common/embedding_registry.py의 컬렉션별 설정으로 조회한다.
    로컬 인코더만 허용하므로
    선언이 원격 인코더이면 local_encoder_for에서 오류를 낸다.
    """

    def __init__(self, config: Config):
        self.config = config
        # local_encoder_for로 적재 시작 전에 로컬 인코더 선언을 확인한다.
        local_encoder_for(config.collection_name)

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """로컬 인코더로 텍스트를 임베딩한다.

        입력 한도에 따른 절단과 절단 건수 집계는 embed_local이 인코더 토크나이저로 처리한다.
        tiktoken으로 사전 절단하면 인코더의 입력 한도와 다를 수 있고,
        사전에 제거한 텍스트는 embed_local의 절단 집계에도 포함되지 않는다.

        빈 입력은 빈 목록을 반환한다. 로컬 호출의 예외는 재시도나 대체 벡터 없이
        호출자에게 전달한다.
        """
        if not texts:
            return []
        return rested(embed_local, self.config.encoder, texts,
                      batch_size=self.config.encode_batch_size)


# 이번 실행이 생성한 임시 컬렉션 관리자. 예외 시 등록된 관리자로 삭제를 시도한다.
_STAGING_OPEN: list = []


def _abandon_staging_on_error(load):
    """적재 예외(SystemExit·KeyboardInterrupt 포함) 시 교체 시작 전의 임시 컬렉션 삭제를 시도하고 예외를 다시 전달한다.

    정상 경로의 abandon_replace 는 적재 루프가 끝까지 돈 뒤에만 불리므로, 루프 도중의 예외는
    일부 입력만 적재된 임시 컬렉션을 남길 수 있다. 정리 시 원 컬렉션은 추가로 수정하지 않는다.
    주의: 옮기기(promote)가 시작된 뒤에는 abandon_replace 가 임시 컬렉션을 지우지 않는다 — 원
    컬렉션이 이미 지워졌을 수 있어 임시 컬렉션이 새 입력을 저장한 유일한 컬렉션이다.
    주의: 프로세스가 강제 종료(SIGKILL · OOM)되면 이 정리도 돌지 않는다. 남은 임시 컬렉션은 다음
    --recreate 가 다시 임시 컬렉션을 고를 때 prepare_staging 이 지운다.
    """
    @functools.wraps(load)
    def run(*args, **kwargs):
        import sys
        start = len(_STAGING_OPEN)
        try:
            return load(*args, **kwargs)
        except BaseException:
            for manager in _STAGING_OPEN[start:]:
                try:
                    manager.abandon_replace()
                except BaseException as e:
                    try:
                        print(f"  ⚠️ 임시 컬렉션 {manager.name} 삭제 실패({e}) — 원래 예외를 다시 전달합니다", flush=True)
                    except BaseException:
                        pass
            raise
        finally:
            active_error = sys.exc_info()[0] is not None
            owned = _STAGING_OPEN[start:]
            del _STAGING_OPEN[start:]
            close_error = None
            for manager in owned:
                try:
                    close = getattr(manager, "close", None)
                    if close is not None:
                        close()
                except BaseException as error:
                    close_error = close_error or error
            if close_error is not None and not active_error:
                raise close_error
    return run


# =============================================================================
# Qdrant 관리 (Phase-7 패턴 + Phase-8 인덱스)
# =============================================================================

class QdrantManager:
    """Qdrant 컬렉션 관리."""

    def __init__(self, config: Config):
        self.config = config
        self.client = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port,
            timeout=QDRANT_TIMEOUT,
        )
        # 실제 쓰기 대상 컬렉션명. staging 방식이면 교체 완료 전까지 임시 이름을 사용한다.
        self.name = config.collection_name
        self.mode = None                  # qdrant_generation.ABSENT / IN_PLACE / STAGING
        self.replace_chunk_type = "all"   # 교체 범위("header"/"body" 면 그 chunkType 점만)
        self.upserted: set = set()        # 이번 실행이 실제로 올린 id — 교체의 남길 집합
        self.promoting = False            # finish_replace 가 옮기기를 시작했는가 — 시작 뒤에는 임시 컬렉션을 삭제하지 않는다
        _STAGING_OPEN.append(self)

    def close(self):
        self.client.close()

    def create_collection(self, recreate: bool = False, chunk_type: str = "all"):
        """적재할 컬렉션을 생성하거나 기존 컬렉션을 선택한다.

        recreate=False 면 있는 컬렉션을 그대로 쓰고 없으면 만든다.
        recreate=True 여도 여기서 기존 점을 지우지 않는다. 벡터 설정(차원 · 거리)이 같으면
        같은 컬렉션에 새 세대를 덮어쓰고, 적재가 끝난 뒤 finish_replace 가 이번 실행이 올린
        id에 없는 포인트를 삭제한다. chunk_type 이 "header"/"body" 면 그 chunkType 포인트만 삭제 대상으로
        본다. 설정이 다르면 임시 컬렉션에 적재하고 finish_replace 가 원 이름으로 옮긴다
        (chunkType 부분 교체는 설정이 다르면 다른 chunkType 점을 옮길 수 없어 거부한다).
        in_place 적재 중 같은 ID의 포인트는 즉시 덮어쓴다. 이번 입력에 없는 기존 ID는
        적재 완료 후에만 삭제한다(scripts/common/common/qdrant_generation.py).
        """
        name = self.config.collection_name
        exists = any(c.name == name for c in self.client.get_collections().collections)
        if not exists:
            self._create(name)
            if recreate:
                self.mode = qdrant_generation.ABSENT
                self.replace_chunk_type = chunk_type
            return
        if not recreate:
            print(f"  기존 컬렉션 사용: {name}")
            return
        self.mode = qdrant_generation.plan_replace(
            self.client, name, self.config.embedding_dim, Distance.COSINE)
        self.replace_chunk_type = chunk_type
        if self.mode == qdrant_generation.IN_PLACE:
            self._index(name)
            print(f"  새 입력을 덮어쓴 뒤 이번 실행의 ID에 없는 기존 포인트를 삭제합니다: {name} (chunkType={chunk_type})")
            return
        if chunk_type in ("header", "body"):
            raise RuntimeError(
                f"{name}: 벡터 설정이 달라 chunkType={chunk_type} 부분 교체를 할 수 없다"
                " — 기존 컬렉션을 바꾸지 않는다(--chunk-type all 로 전체를 교체한다)")
        # 주의: prepare_staging 이 임시 컬렉션 생성·색인 실패 시에도 삭제를 시도하도록, 부르기 전에
        # 임시 컬렉션 이름을 먼저 저장하고 이번 실행의 정리 대상에 등록한다.
        self.name = qdrant_generation.staging_name(name)
        self.name = qdrant_generation.prepare_staging(
            self.client, name, self._create, call=_with_retry)
        print(f"  벡터 설정이 달라 임시 컬렉션에 적재한 뒤 원 이름으로 옮긴다: {self.name}")

    def finish_replace(self) -> int:
        """--recreate 의 마지막 단계. 새 입력을 모두 적재한 뒤에만 부른다.

        in_place 면 이번 실행이 올린 id 밖의 점을 지우고, staging 이면 임시 컬렉션을 원
        이름으로 옮긴다. 지우거나 옮긴 점 수를 돌려준다.
        """
        name = self.config.collection_name
        if self.mode == qdrant_generation.IN_PLACE:
            scope = None
            if self.replace_chunk_type in ("header", "body"):
                scope = models.Filter(must=[models.FieldCondition(
                    key="chunkType", match=models.MatchValue(value=self.replace_chunk_type))])
            return qdrant_generation.prune_outside(
                self.client, name, self.upserted, scroll_filter=scope, call=_with_retry)
        if self.mode == qdrant_generation.STAGING:
            self.promoting = True
            moved = qdrant_generation.promote_staging(
                self.client, self.name, name, self._create,
                expected=len(self.upserted), call=_with_retry)
            self.name = name
            return moved
        return 0

    def abandon_replace(self) -> None:
        """교체 시작 전의 임시 컬렉션을 삭제한다. in_place에 이미 반영된 포인트는 복구하지 않는다."""
        name = self.config.collection_name
        # 주의: promote_staging 은 원 컬렉션을 먼저 지우고 옮기므로, 옮기기가 시작된 뒤의 임시
        # 컬렉션은 새 입력을 저장한 유일한 컬렉션일 수 있다. 그때는 삭제하지 않고 보존한다.
        if self.mode == qdrant_generation.STAGING and self.name != name and not self.promoting:
            _with_retry(self.client.delete_collection, self.name)
            self.name = name

    def _create(self, name: str):
        print(f"  컬렉션 생성: {name}")
        self.client.create_collection(
            collection_name=name,
            vectors_config=VectorParams(
                size=self.config.embedding_dim,
                distance=Distance.COSINE,
            ),
        )
        self._index(name)

    def _index(self, name: str):
        """페이로드 인덱스를 만든다. 이미 있는 인덱스에 다시 불러도 된다."""
        # 페이로드 인덱스 (README '페이로드 인덱스')
        print("  인덱스 생성...")
        keyword_fields = [
            "chunkType", "specNumber", "tdocNumber", "crNumber",
            "category", "workItem", "meeting", "strategy",
            "chunkSectionId", "clausesAffected",  # README '페이로드 인덱스'
        ]
        for field_name in keyword_fields:
            self.client.create_payload_index(
                collection_name=name,
                field_name=field_name,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )

        # Integer indexes
        for field_name in ["chunkIndex", "totalChunks", "tokenCount"]:
            self.client.create_payload_index(
                collection_name=name,
                field_name=field_name,
                field_schema=models.PayloadSchemaType.INTEGER,
            )

        print("  컬렉션 및 인덱스 생성 완료")

    def upsert_points(self, points: list[PointStruct]):
        """포인트 적재."""
        if points:
            _with_retry(self.client.upsert,
                collection_name=self.name,
                points=points,
            )
            self.upserted.update(p.id for p in points)

    def get_collection_info(self) -> dict:
        """컬렉션 정보 조회."""
        info = self.client.get_collection(self.name)
        return {
            "vector_size": info.config.params.vectors.size,
            "points_count": info.points_count,
        }

    def existing_point_ids(self, ids: list[int], batch: int = 1000) -> set[int]:
        """주어진 point id 중 컬렉션에 이미 있는 것만 돌려준다.

        재개 시 이미 존재하는 포인트 ID를 확인한다. point id는 chunkId로 계산하므로
        입력을 나열한 순서와 무관하다.
        """
        found: set[int] = set()
        for i in range(0, len(ids), batch):
            got = self.client.retrieve(
                collection_name=self.name,
                ids=ids[i:i + batch],
                with_payload=False,
                with_vectors=False,
            )
            found.update(int(p.id) for p in got)
        return found


# =============================================================================
# 데이터 로더
# =============================================================================

def load_chunks(chunks_path: Path, chunk_type: str = "all") -> Iterator[dict]:
    """ran4_cr_chunks.json 의 청크를 하나씩 읽는다(header/body 지정 시 그 chunkType 만).

    전체 JSON을 파이썬 객체로 보관하는 메모리를 줄이기 위해 항목별로 읽는다.
    적재는 배치 단위이며, 각 순회에서 파일을 다시 읽는다.
    """
    for c in json_stream.iter_array(chunks_path, "chunks"):
        if chunk_type in ("header", "body") and c.get("chunkType") != chunk_type:
            continue
        yield c


def generate_point_id(chunk_id: str) -> int:
    """chunkId → Qdrant 포인트 ID (64비트 정수). Phase-7 동일."""
    hash_obj = hashlib.md5(chunk_id.encode())
    return int(hash_obj.hexdigest()[:16], 16)


def process_batch(
    embedding_client: EmbeddingClient,
    texts: list[str],
    chunks: list[dict],
) -> tuple[list[PointStruct], int]:
    """배치 임베딩 → PointStruct 리스트 생성."""
    if len(texts) != len(chunks):
        raise ValueError("본문 수와 청크 수가 다릅니다.")
    embeddings = embedding_client.embed_texts(texts)
    if embeddings is None or len(embeddings) != len(chunks):
        raise ValueError("임베딩 결과 수와 청크 수가 다릅니다.")

    points = []

    failed = 0
    for chunk, embedding in zip(chunks, embeddings):
        if embedding is None:
            failed += 1
            continue

        point_id = generate_point_id(chunk["chunkId"])

        # Spec §3.4: 메타데이터 페이로드
        # ran4_cr_chunks.json이 이미 camelCase이므로 직접 pass-through
        payload = {k: v for k, v in chunk.items()}

        points.append(PointStruct(
            id=point_id,
            vector=embedding,
            payload=payload,
        ))

    return points, failed


# =============================================================================
# 메인 로직
# =============================================================================

@_abandon_staging_on_error
def load_to_qdrant(config: Config, recreate: bool = False, resume: bool = False,
                   chunk_type: str = "all"):
    """Qdrant 적재 메인 함수.

    chunk_type: "all"/"header"/"body". header/body 지정 시 해당 chunkType만 적재.
    """
    print("=" * 60)
    print("Phase-8 Step-2: CR Chunks Qdrant Loading")
    print("=" * 60)
    print(f"  컬렉션: {config.collection_name}")
    print(f"  임베딩: {config.embedding_model} ({config.embedding_dim}d)")
    print(f"  입력: {config.chunks_path}")
    print(f"  Chunk Type: {chunk_type}")
    print("=" * 60)

    # 1. 청크 로드
    print("\n[1] 청크 로드")
    if not config.chunks_path.exists():
        print(f"  [ERROR] 청크 파일 없음: {config.chunks_path}")
        print("  01_parse_cr_chunks.py를 먼저 실행하세요.")
        return False

    # 첫 순회에서 청크 수·유형·ID·본문 형식을 검사하고, 적재 시 파일을 다시 읽는다.
    total_in = 0
    type_filtered = 0
    type_counts: dict[str, int] = {}
    point_ids: list[int] = []
    seen_ids, seen_points = set(), set()
    n_text = 0  # 적재 루프가 버리지 않을 본문 있는 청크 수
    for c in load_chunks(config.chunks_path):
        total_in += 1
        if not isinstance(c, dict):
            raise ValueError("청크는 객체여야 합니다")
        ct = c.get("chunkType", "unknown")
        if chunk_type in ("header", "body") and ct != chunk_type:
            type_filtered += 1
            continue
        if not isinstance(c.get("text", ""), str):
            raise ValueError("선택한 청크의 text는 문자열이어야 합니다.")
        type_counts[ct] = type_counts.get(ct, 0) + 1
        identity = c.get("chunkId")
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("chunkId는 비어 있지 않은 문자열이어야 합니다")
        point = generate_point_id(identity)
        if identity in seen_ids or point in seen_points:
            raise ValueError("선택한 청크의 chunkId 또는 point id가 중복됩니다")
        seen_ids.add(identity)
        seen_points.add(point)
        point_ids.append(point)
        n_text += bool(c.get("text", "").strip())
    n_chunks = len(point_ids)
    print(f"  총 청크: {total_in} (선택 {n_chunks}, 유형 제외 {type_filtered})")

    # chunk_type 필터 적용 (header/body 재임베딩 시)
    if chunk_type in ("header", "body"):
        print(f"  chunkType={chunk_type} 필터: {total_in} → {n_chunks}")

    if not n_chunks:
        # 빈 입력·빈 유형 선택으로 기존 컬렉션을 지우지 않는다.
        print(f"  [ERROR] chunkType={chunk_type} 청크가 없습니다 (입력 {total_in}건)."
              " 기존 포인트를 지우지 않습니다.")
        return False

    if not n_text:
        # 본문이 모두 비어 있으면 클라이언트나 컬렉션을 만들기 전에 종료한다.
        print(f"  [ERROR] 본문이 있는 청크가 없습니다 (선택 {n_chunks}건)."
              " 기존 포인트를 지우지 않습니다.")
        return False

    if recreate and n_text != n_chunks:
        # 교체 입력에 빈 본문 청크가 하나라도 있으면 포인트를 쓰거나 삭제하기 전에 종료한다.
        print(f"  [ERROR] 교체 입력에 빈 본문 청크가 있습니다 (선택 {n_chunks}건)."
              " 기존 포인트를 지우지 않습니다.")
        return False

    # 2. 클라이언트 초기화
    print("\n[2] 클라이언트 초기화")
    try:
        embedding_client = EmbeddingClient(config)
        print(f"  임베딩 클라이언트 OK — {config.embedding_model}"
              f" ({config.embedding_dim}d, {config.encoder.provider})")
    except ValueError as e:
        print(f"  [ERROR] {e}")
        return False

    try:
        qdrant_manager = QdrantManager(config)
        print("  Qdrant 클라이언트 OK")
    except Exception as e:
        print(f"  [ERROR] Qdrant 연결 실패: {e}")
        return False

    # 3. 컬렉션 설정
    print("\n[3] 컬렉션 설정")
    # 재개할 때는 chunkId로 계산한 포인트 ID가 이미 존재하는지 확인한다.
    #
    # 기존 포인트 수만큼 입력 목록 앞부분을 생략하면, 사전순 목록 중간에 추가된 새 청크도
    # 생략할 수 있다. chunkId로 계산한 포인트 ID를 조회해 실제 존재하는 청크만 건너뛴다.
    resume_by_identity = resume and not recreate
    if resume_by_identity:
        try:
            info = qdrant_manager.get_collection_info()
            print(f"  기존 포인트 수: {info['points_count']} (포인트 ID 대조로 재개)")
        except Exception:
            resume_by_identity = False  # 컬렉션이 없으면 처음부터

    # 입력을 사전 검사하고, 컬렉션 교체는 적재 완료 후 수행한다.
    # --recreate 는 기존 세대를 새 세대로 바꾼다. 컬렉션 생성(create_collection)을 첫 배치의
    # 임베딩·포인트 구성 뒤로 미뤄, 모델을 여는 일이나 첫 입력의 임베딩이 실패하면 아무것도
    # 쓰지 않은 채 끝나게 한다. 컬렉션 생성 시 기존 포인트를 삭제하지 않는다.
    # in_place에서는 같은 ID를 upsert 즉시 덮어쓰고, 입력에 없는 ID는 적재 완료 후에만 삭제한다
    # (scripts/common/common/qdrant_generation.py).
    replace_pending = recreate
    if not replace_pending:
        qdrant_manager.create_collection(recreate=False, chunk_type=chunk_type)

    def _replace_before_first_upsert():
        nonlocal replace_pending
        if replace_pending:
            qdrant_manager.create_collection(recreate=True, chunk_type=chunk_type)
            replace_pending = False

    header_count = type_counts.get("header", 0)
    body_count = type_counts.get("body", 0)
    print(f"    헤더: {header_count}, 본문: {body_count}")

    # 4. 임베딩 + 적재
    print("\n[4] 임베딩 생성 및 적재")
    total_loaded = 0
    batch_texts = []
    batch_chunks = []
    start_time = time.time()

    # 이미 존재하는 포인트 ID의 청크는 건너뛴다.
    # 주의: ID만 확인하므로 같은 chunkId의 본문이나 payload가 바뀌어도 기존 벡터·payload
    # 그대로 건너뛴다. 바뀐 점은 먼저 지우고(payload 만 바뀐 점은 set_payload 로 맞추고) 이 경로로 채운다.
    existing_ids: set[int] = set()
    if resume_by_identity:
        existing_ids = qdrant_manager.existing_point_ids(point_ids)
        print(f"  이미 적재된 청크: {len(existing_ids)}/{n_chunks}건 (포인트 ID 대조)")
    skipped = 0
    # 빈 본문과 임베딩 누락도 각각 집계해 전체 입력 청크 수와 대조한다.
    empty_dropped = 0   # 본문이 비어 임베딩할 것이 없던 청크
    embed_failed = 0    # 임베딩이 돌아오지 않은 청크

    for chunk in load_chunks(config.chunks_path, chunk_type):
        if existing_ids and generate_point_id(chunk["chunkId"]) in existing_ids:
            skipped += 1
            continue

        text = chunk.get("text", "").strip()
        if not text:
            empty_dropped += 1
            continue

        batch_texts.append(text)
        batch_chunks.append(chunk)

        if len(batch_texts) >= config.batch_size:
            points, failed = process_batch(embedding_client, batch_texts, batch_chunks)
            _replace_before_first_upsert()
            embed_failed += failed
            if points:
                qdrant_manager.upsert_points(points)
                total_loaded += len(points)
            elapsed = time.time() - start_time
            done = total_loaded + skipped
            print(f"  진행: {done}/{n_chunks} 청크 처리 (신규 {total_loaded}) "
                  f"({done * 100 // n_chunks}%) "
                  f"[{elapsed:.0f}s]")
            batch_texts = []
            batch_chunks = []

    # 남은 배치
    if batch_texts:
        points, failed = process_batch(embedding_client, batch_texts, batch_chunks)
        _replace_before_first_upsert()
        embed_failed += failed
        if points:
            qdrant_manager.upsert_points(points)
            total_loaded += len(points)

    _replace_before_first_upsert()
    # --recreate 는 새 입력을 모두 적재했을 때만 기존 포인트를 정리한다. 임베딩 실패가 있거나
    # 적재한 포인트가 0이면 추가 삭제·교체를 중단하고 실패로 종료한다. 이미 반영한 upsert는 복구하지 않는다.
    replace_abandoned = False
    if recreate:
        if (embed_failed or empty_dropped or not qdrant_manager.upserted
                or total_loaded + skipped + empty_dropped + embed_failed != n_chunks):
            qdrant_manager.abandon_replace()
            replace_abandoned = True
            print(f"  [ABORT] 새 세대가 완결되지 않아(적재 {len(qdrant_manager.upserted)}"
                  f" · 임베딩 실패 {embed_failed}) 추가 삭제와 컬렉션 교체를 중단합니다")
        else:
            replaced = qdrant_manager.finish_replace()
            print(f"  교체: {qdrant_manager.mode} — 지우거나 옮긴 점 {replaced}")
    elapsed = time.time() - start_time

    # 5. 결과 확인
    print("\n[5] 적재 결과")
    print(f"  적재 포인트: {total_loaded} (신규)")
    print(f"  건너뛴 청크: {skipped} (포인트 ID가 이미 존재함)")
    if empty_dropped:
        print(f"  본문이 빈 청크: {empty_dropped} (임베딩하지 않음)")
    if embed_failed:
        print(f"  ⚠️ 임베딩 결과가 없는 청크: {embed_failed}")
    # 입력 청크 수가 적재·건너뜀·빈 본문·임베딩 실패 건수의 합과 같은지 검사한다.
    accounted = total_loaded + skipped + empty_dropped + embed_failed
    if accounted != n_chunks:
        print(f"  ⚠️ 입력·처리 청크 수 불일치: 입력 {n_chunks} ≠ "
              f"적재 {total_loaded} + 건너뜀 {skipped} + 빈 본문 "
              f"{empty_dropped} + 임베딩 실패 {embed_failed} = {accounted}")
    print(f"  소요 시간: {elapsed:.1f}초")
    if elapsed > 0:
        print(f"  처리 속도: {total_loaded / elapsed:.1f} 포인트/초")

    try:
        info = qdrant_manager.get_collection_info()
        print(f"  컬렉션 포인트: {info['points_count']}")
    except Exception as e:
        print(f"  [ERROR] 컬렉션 정보 조회 실패: {e}")
        return False

    # 들어온 청크가 넷 중 하나로 끝나지 않았거나 임베딩이 돌아오지 않은 청크가
    # 있으면 적재는 끝나지 않은 것이다. 호출자(Phase-11 CR-2)는 종료 코드만 본다.
    return accounted == n_chunks and not embed_failed and not replace_abandoned


def main():
    parser = argparse.ArgumentParser(description="Phase-8 CR Chunks Qdrant 적재")
    parser.add_argument(
        "--collection", default=_CR_COLLECTION,
        help="Qdrant 컬렉션 이름 (기본: ran4_cr_chunks)",
    )
    parser.add_argument(
        "--recreate", action="store_true",
        help="새 입력을 적재하고 완료 후 이번 입력의 ID에 없는 기존 포인트를 삭제합니다",
    )
    parser.add_argument(
        "--chunk-type", choices=["all", "header", "body"], default="all",
        help="재임베딩 대상 chunk type (기본: all). "
             "header/body 지정 시 부분 재임베딩 (해당 chunkType만 삭제/적재).",
    )
    parser.add_argument(
        "--resume", action="store_true",
        help="기존 진행 상태에서 재개",
    )

    args = parser.parse_args()
    config = Config(collection_name=args.collection)
    ok = load_to_qdrant(config, recreate=args.recreate, resume=args.resume,
                        chunk_type=args.chunk_type)
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
