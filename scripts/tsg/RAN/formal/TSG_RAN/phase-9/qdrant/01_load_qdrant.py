#!/usr/bin/env python3
"""01_load_qdrant.py — TSG_RAN TR Section 청크 → Qdrant `tsgran_tr_sections` 적재.

chunks.json 로드 → 임베딩 → Qdrant 컬렉션 적재. RAN2 phase-9 loader의 per-WG
하드카피(§5.3)로 컬렉션명/입력경로만 TSG_RAN 전환. 임베딩은 로컬 전용이고 답변 합성
LLM 호출은 0건이다.

Spec 참조: docs/tsg/RAN/formal/TSG_RAN/phase-9/design-spec/tr_vectordb_spec.md §1.1 (컬렉션명) · Step 3 (payload 계약) · 컬렉션 설계와 페이로드 인덱스는 RAN2 Phase-9 Spec docs/tsg/RAN/formal/RAN2/phase-9/design-spec/tdoc_vectordb_specs(TR).md §3.7 (TR Section 컬렉션 스키마 공유)
Ontology: ontology/schema/tdoc-ontology.ttl — TechnicalReport(payload release/status)
Cycle: TSG_RAN TR ingestion — RAN2 loader에서 컬렉션·경로 TSG_RAN 전환.
배경: 6번째 동급 타깃 TSG_RAN 의 파싱 청크 전부를 단일 Qdrant 인스턴스(WG prefix 컬렉션) 적재.
LLM 호출: 합성·판정 0건. 임베딩은 scripts/common/common/embedding_registry.py에서
      컬렉션명에 등록된 인코더를 사용한다. 원격 인코더 설정이면 초기화 중 오류를 발생시킨다.

사용:
  python3 scripts/tsg/RAN/formal/TSG_RAN/phase-9/qdrant/01_load_qdrant.py [--recreate] [--resume]

Input:  vectordb/parsed/tr/TSG_RAN/{trNumber}/chunks.json
        ontology/output/tsg/RAN/formal/instances/phase-5/TSG_RAN/tr_ontology.jsonld (TR 제목)
Output: Qdrant tsgran_tr_sections 컬렉션 (본문이 빈 청크는 넣지 않는다.
        지금 파싱에 없는 옛 점은 지우지 않고 끝에 경고로 찍는다.
        --recreate 는 새 입력을 모두 적재한 뒤에만 이번 실행에서 적재하지 않은 포인트를 삭제하고,
        도중에 실패하면 마지막 정리를 수행하지 않고 exit 1.
        같은 컬렉션에 이미 업서트한 점은 남으며, 임시 컬렉션 적재 중의 실패는 원 컬렉션을 보존한다)
"""
from __future__ import annotations

__version__ = "1.0.0"

import json
import hashlib
import argparse
import functools
import time
from pathlib import Path
from dataclasses import dataclass

from dotenv import load_dotenv

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
load_dotenv(PROJECT_ROOT / ".env")

from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams, PointStruct
import sys

# 임베딩 입력 한도는 토큰 단위다. 모든 WG가 scripts/common/common의 공통 청커를 사용한다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.embedding_registry import (  # noqa: E402
    embed_local,
    encoder_for,
    local_encoder_for,
)
from common.gpu_duty import rested  # noqa: E402
from common import qdrant_generation  # noqa: E402
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse


# Qdrant 호출 제한 시간은 120초다. 기존 httpx 기본값 5초를 넘긴 업서트로
# 5시간 적재가 중단된 기록을 반영한다. phase-7 적재기와 같은 값을 사용한다.
QDRANT_TIMEOUT = 120


def _with_retry(fn, *a, **kw):
    """이 적재기의 대기 한도와 시간 함수를 공통 재시도에 전달한다."""
    from common.qdrant_retry import call_with_retry
    return call_with_retry(fn, a, kw, max_wait=QDRANT_TIMEOUT, sleep=time.sleep)



# =============================================================================
# 설정
# =============================================================================

@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "tsgran_tr_sections"  # TSG_RAN Spec §1.1 (WG prefix=tsgran_)



    # batch_size는 임베딩·업서트 호출당 청크 수, encode_batch_size는 GPU forward당 문장 수다.
    # 실측(표본 512청크·평균 3,276자·RTX 5070 Ti): 적재 배치 128·인코더 배치 4는
    # 21.3 chunks/s, 적재 배치 4는 13.7, 인코더 배치 32는 1.2 chunks/s였다.
    batch_size: int = 0         # 0 = 등록된 인코더의 provider별 기본값
    encode_batch_size: int = 0  # 0 = 등록된 인코더의 provider별 기본값

    parsed_base: Path = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "TSG_RAN"
    # TR 제목은 Phase-5 인스턴스에서 읽는다. Phase-5 적재기도 같은 파일을 Neo4j에 적재한다.
    tr_ontology: Path = (PROJECT_ROOT / "ontology" / "output" / "tsg" / "RAN" / "formal"
                         / "instances" / "phase-5" / "TSG_RAN" / "tr_ontology.jsonld")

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
# 임베딩 클라이언트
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
            del _STAGING_OPEN[start:]
    return run


# =============================================================================
# Qdrant 관리
# =============================================================================

class QdrantManager:
    def __init__(self, config: Config):
        self.config = config
        self.client = QdrantClient(
            host=config.qdrant_host,
            port=config.qdrant_port,
        timeout=QDRANT_TIMEOUT,
        )
        # 실제 쓰기 대상 컬렉션명. staging 방식이면 교체 완료 전까지 임시 이름을 사용한다.
        self.name = config.collection_name
        self.mode = None
        self.promoting = False            # finish_replace 가 옮기기를 시작했는가 — 시작 뒤에는 임시 컬렉션을 삭제하지 않는다

    def open_target(self, recreate: bool = False):
        """적재할 컬렉션을 선택한다. 청크 로드와 빈 입력 검사가 끝난 뒤에만 부른다.

        --recreate 여도 여기서 기존 컬렉션을 지우지 않는다. 벡터 설정(차원 · 거리)이 같으면
        같은 컬렉션에 새 세대를 덮어쓰고 finish_replace 가 이번 실행이 올린 id에 없는 포인트를 삭제한다.
        설정이 다르면 임시 컬렉션에 적재하고 finish_replace 가 원 이름으로 옮긴다. 그래서
        같은 컬렉션에서는 실패 전 업서트가 반영될 수 있다. 임시 컬렉션에 적재하는 동안의 실패는
        원 컬렉션을 보존한다(scripts/common/common/qdrant_generation.py).
        """
        name = self.config.collection_name
        exists = any(c.name == name for c in self.client.get_collections().collections)
        if not recreate:
            if exists:
                print(f"  기존 컬렉션 사용: {name}")
            else:
                self._create(name)
            return
        self.mode = qdrant_generation.plan_replace(
            self.client, name, self.config.embedding_dim, Distance.COSINE)
        if self.mode == qdrant_generation.ABSENT:
            self._create(name)
        elif self.mode == qdrant_generation.STAGING:
            # 주의: prepare_staging 이 임시 컬렉션 생성·색인 실패 시에도 삭제를 시도하도록, 부르기 전에
            # 임시 컬렉션 이름을 먼저 저장하고 이번 실행의 정리 대상에 등록한다.
            self.name = qdrant_generation.staging_name(name)
            _STAGING_OPEN.append(self)
            self.name = qdrant_generation.prepare_staging(
                self.client, name, self._create, call=_with_retry)
            print(f"  벡터 설정이 달라 임시 컬렉션에 적재: {self.name}")
        else:
            print(f"  새 입력을 덮어쓴 뒤 이번 실행의 ID에 없는 기존 포인트를 삭제합니다: {name}")

    def finish_replace(self, keep_ids: set) -> int:
        """--recreate 의 마지막 단계. 새 입력을 모두 적재한 뒤에만 부른다.

        in_place 면 이번 실행이 올린 id 밖의 점을 지우고, staging 이면 임시 컬렉션을 원
        이름으로 옮긴다. 지우거나 옮긴 점 수를 돌려준다.
        """
        name = self.config.collection_name
        if self.mode == qdrant_generation.IN_PLACE:
            return qdrant_generation.prune_outside(
                self.client, name, keep_ids, call=_with_retry)
        if self.mode == qdrant_generation.STAGING:
            self.promoting = True
            moved = qdrant_generation.promote_staging(
                self.client, self.name, name, self._create,
                expected=len(keep_ids), call=_with_retry)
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
                distance=Distance.COSINE
            )
        )

        # RAN2 Phase-9 Spec §3.7: 페이로드 인덱스
        print("  인덱스 생성...")

        keyword_fields = [
            "trNumber", "sectionNumber", "parentTrSectionId",
            "trSectionId", "release", "status", "sourceFile"
        ]
        for field in keyword_fields:
            self.client.create_payload_index(
                collection_name=name,
                field_name=field,
                field_schema=models.PayloadSchemaType.KEYWORD
            )

        self.client.create_payload_index(
            collection_name=name,
            field_name="level",
            field_schema=models.PayloadSchemaType.INTEGER
        )

        self.client.create_payload_index(
            collection_name=name,
            field_name="isAnnex",
            field_schema=models.PayloadSchemaType.BOOL
        )

        print("  컬렉션 및 인덱스 생성 완료")

    def upsert_points(self, points: list[PointStruct]):
        if points:
            _with_retry(self.client.upsert,
                collection_name=self.name,
                points=points
            )

    def get_collection_info(self) -> dict:
        info = self.client.get_collection(self.name)
        return {
            "vector_size": info.config.params.vectors.size,
            "points_count": info.points_count
        }

    def point_ids(self, batch: int = 1000) -> set[int]:
        """컬렉션의 point id 전부."""
        found: set[int] = set()
        offset = None
        while True:
            got, offset = self.client.scroll(
                collection_name=self.name,
                limit=batch, offset=offset,
                with_payload=False, with_vectors=False,
            )
            found.update(int(p.id) for p in got)
            if offset is None:
                return found

    def chunk_ids_of(self, ids: list[int]) -> list[str]:
        got = self.client.retrieve(
            collection_name=self.name,
            ids=ids, with_payload=["chunkId"], with_vectors=False,
        )
        return sorted(p.payload.get("chunkId", str(p.id)) for p in got)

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

def read_chunks(path: Path) -> list[dict]:
    """chunks 목록 필드가 있는 JSON 객체에서 청크를 읽는다.

    tr-parser/01_parse_tr_chunks.py의 출력 형식이다. chunks 필드가 없거나 목록이 아니면
    빈 입력으로 처리하는 대신 ValueError를 발생시킨다.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("chunks"), list):
        return data["chunks"]
    raise ValueError(
        f"chunks.json 형식 오류 — {path}: 'chunks' 목록 필드가 있는 객체가 필요합니다"
    )


def load_all_chunks(base_path: Path, no_output: list[str] | None = None) -> list[dict]:
    all_chunks = []

    for item in sorted(base_path.iterdir()):
        if not item.is_dir():
            continue

        chunks_file = item / "chunks.json"
        if not chunks_file.exists():
            if no_output is not None:
                no_output.append(item.name)
            continue

        all_chunks.extend(read_chunks(chunks_file))

    return all_chunks


def load_tr_titles(path: Path) -> dict[str, str]:
    """trNumber → TR 제목. Phase-5 인스턴스의 TechnicalReport 노드에서 읽는다."""
    data = json.loads(path.read_text(encoding="utf-8"))
    graph = data.get("@graph", data) if isinstance(data, dict) else data
    return {n["tdoc:trNumber"]: n["tdoc:trTitle"]
            for n in graph if n.get("@type") == "TechnicalReport"}


def embedding_text(chunk: dict, tr_titles: dict[str, str]) -> str:
    """임베딩에 넣는 텍스트 = TR 번호·제목 + 절 번호·제목 + 본문.

    38.848 §5.1 본문에는 Device A/B/C의 전력 목표값이 있으며 「Ambient IoT」는 없고,
    §1 본문에는 「scope」가 없다. TR 번호·제목과 절 번호·제목을 추가해 본문의 소속과
    제목을 임베딩 입력에 포함한다. payload의 text는 인용할 원문 그대로 보존한다.
    TR 제목이 없으면 입력 형식을 일치시키기 위해 KeyError를 발생시킨다.
    """
    tr = chunk["trNumber"]
    if tr not in tr_titles:
        raise KeyError(f"TR 제목 없음 — {tr}: Phase-5 인스턴스에 TechnicalReport 노드가 없다")
    return (f"3GPP TR {tr}: {tr_titles[tr]}\n"
            f"{chunk['sectionNumber']} {chunk['sectionTitle']}\n\n"
            f"{chunk['text'].strip()}")


def generate_point_id(chunk_id: str) -> int:
    hash_obj = hashlib.md5(chunk_id.encode())
    return int(hash_obj.hexdigest()[:16], 16)


def process_batch(
    embedding_client: EmbeddingClient,
    texts: list[str],
    chunks: list[dict]
) -> tuple[list[PointStruct], int]:
    if len(texts) != len(chunks):
        raise ValueError("Text/chunk cardinality mismatch")
    embeddings = embedding_client.embed_texts(texts)
    if len(embeddings) != len(chunks):
        raise RuntimeError(f"Embedding cardinality mismatch: inputs={len(chunks)}, vectors={len(embeddings)}")

    points = []

    failed = 0
    for chunk, embedding in zip(chunks, embeddings):
        if embedding is None:
            failed += 1
            continue

        point_id = generate_point_id(chunk["chunkId"])

        payload = {
            "chunkId": chunk["chunkId"],
            "trSectionId": chunk["trSectionId"],
            "trNumber": chunk["trNumber"],
            "sectionNumber": chunk["sectionNumber"],
            "sectionTitle": chunk["sectionTitle"],
            "level": chunk["level"],
            "parentTrSectionId": chunk.get("parentTrSectionId") or "",
            "release": chunk.get("release", ""),
            "status": chunk.get("status", ""),
            "isAnnex": chunk.get("isAnnex", False),
            "sourceFile": chunk.get("sourceFile", ""),
            "chunkIndex": chunk["chunkIndex"],
            "totalChunks": chunk["totalChunks"],
            "text": chunk["text"],
            "tokenCount": chunk.get("tokenCount", 0),
        }

        points.append(PointStruct(
            id=point_id,
            vector=embedding,
            payload=payload
        ))

    return points, failed


# =============================================================================
# 메인 로직
# =============================================================================

@_abandon_staging_on_error
def load_to_qdrant(config: Config, recreate: bool = False, resume: bool = False):
    print("=" * 60)
    print("Phase-9 Step-2: TSG_RAN TR Section Qdrant Loading")
    print("=" * 60)
    print(f"  컬렉션: {config.collection_name}")
    print(f"  임베딩: {config.embedding_model} ({config.embedding_dim}d)")
    print(f"  입력: {config.parsed_base}")
    print("=" * 60)

    # 1. 클라이언트 초기화
    print("\n[1] 클라이언트 초기화")
    try:
        embedding_client = EmbeddingClient(config)
        print(f"  임베딩 클라이언트 OK — {config.embedding_model}"
              f" ({config.embedding_dim}d, {config.encoder.provider})")
    except ValueError as e:
        print(f"  [ERROR] {e}")
        sys.exit(1)

    try:
        qdrant_manager = QdrantManager(config)
        print("  Qdrant 클라이언트 OK")
    except Exception as e:
        print(f"  [ERROR] Qdrant 연결 실패: {e}")
        sys.exit(1)

    # 2. 컬렉션 설정
    print("\n[2] 컬렉션 설정")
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

    # 3. 청크 로드
    print("\n[3] 청크 로드")
    no_output: list[str] = []
    chunks = load_all_chunks(config.parsed_base, no_output=no_output)
    if recreate and no_output:
        raise FileNotFoundError("교체 대상 문서의 chunks.json이 없습니다")
    print(f"  총 청크: {len(chunks)}")
    tr_titles = load_tr_titles(config.tr_ontology)
    print(f"  TR 제목: {len(tr_titles)}건 ({config.tr_ontology.relative_to(PROJECT_ROOT)})")

    if not chunks:
        print("  [ERROR] 청크가 없습니다. 01_parse_tr_chunks.py를 먼저 실행하세요.")
        sys.exit(1)

    # 모든 청크 ID·필수 필드·본문 형식을 검사한 뒤 컬렉션을 준비한다. 중복 ID는 upsert 전에 거부한다.
    seen_chunks, seen_points = set(), set()
    required = ("trSectionId", "trNumber", "sectionNumber", "sectionTitle", "level",
                "chunkIndex", "totalChunks", "text")
    for chunk in chunks:
        if not isinstance(chunk, dict) or any(key not in chunk for key in required):
            raise ValueError("TR chunk has missing required fields")
        chunk_id = chunk.get("chunkId")
        if not isinstance(chunk_id, str) or not chunk_id.strip():
            raise ValueError("TR chunkId must be a nonempty string")
        point_id = generate_point_id(chunk_id)
        if chunk_id in seen_chunks or point_id in seen_points:
            raise ValueError(f"Duplicate TR chunk or point identity: {chunk_id}")
        seen_chunks.add(chunk_id)
        seen_points.add(point_id)
        if not isinstance(chunk["text"], str):
            raise ValueError(f"TR chunk text must be a string: {chunk_id}")
        if chunk["text"].strip():
            embedding_text(chunk, tr_titles)

    # 컬렉션은 청크 로드와 빈 입력 검사가 끝난 뒤에만 연다.
    qdrant_manager.open_target(recreate=recreate)

    tr_counts = {}
    for c in chunks:
        tr = c["trNumber"]
        tr_counts[tr] = tr_counts.get(tr, 0) + 1
    for tr, count in sorted(tr_counts.items()):
        print(f"    {tr}: {count} chunks")

    # 4. 임베딩 + 적재
    print("\n[4] 임베딩 생성 및 적재")
    total_loaded = 0
    total_skipped = 0   # 본문이 비어 임베딩할 것이 없던 청크
    # 임베딩 결과가 None인 청크 수를 따로 기록해 전체 입력 수와 대조한다.
    embed_failed = 0
    upserted: set[int] = set()   # 이번 실행이 실제로 올린 id — 교체의 남길 집합
    batch_texts = []
    batch_chunks = []
    start_time = time.time()

    # 이미 존재하는 포인트 ID의 청크는 건너뛴다.
    # 주의: ID만 확인하므로 같은 chunkId의 본문이나 payload가 바뀌어도 기존 벡터·payload
    # 그대로 건너뛴다. 바뀐 점은 먼저 지우고(payload 만 바뀐 점은 set_payload 로 맞추고) 이 경로로 채운다.
    existing_ids: set[int] = set()
    if resume_by_identity:
        existing_ids = qdrant_manager.existing_point_ids(
            [generate_point_id(c["chunkId"]) for c in chunks]
        )
        print(f"  이미 적재된 청크: {len(existing_ids)}/{len(chunks)}건 (포인트 ID 대조)")
    skipped = 0

    for chunk in chunks:
        if existing_ids and generate_point_id(chunk["chunkId"]) in existing_ids:
            skipped += 1
            continue

        text = chunk.get("text", "").strip()
        if not text:
            total_skipped += 1
            continue

        batch_texts.append(embedding_text(chunk, tr_titles))
        batch_chunks.append(chunk)

        if len(batch_texts) >= config.batch_size:
            points, failed = process_batch(embedding_client, batch_texts, batch_chunks)
            embed_failed += failed
            if points:
                qdrant_manager.upsert_points(points)
                total_loaded += len(points)
                upserted.update(p.id for p in points)
            elapsed = time.time() - start_time
            done = total_loaded + skipped
            print(f"  진행: {done}/{len(chunks)} 청크 처리 (신규 {total_loaded}) "
                  f"({done*100//len(chunks)}%) "
                  f"[{elapsed:.0f}s]")
            batch_texts = []
            batch_chunks = []

    # 남은 배치
    if batch_texts:
        points, failed = process_batch(embedding_client, batch_texts, batch_chunks)
        embed_failed += failed
        if points:
            qdrant_manager.upsert_points(points)
            total_loaded += len(points)
            upserted.update(p.id for p in points)

    elapsed = time.time() - start_time

    # --recreate 는 새 입력을 모두 적재했을 때만 기존 포인트를 정리한다. 임베딩 실패가 있거나
    # 올린 점이 0 이면 마지막 정리·승격을 하지 않고 실패로 끝낸다. 같은 컬렉션에 이미
    # 업서트한 점은 남고, 임시 컬렉션 적재 중이면 그 임시 컬렉션만 삭제한다.
    abandoned = False
    if recreate:
        if embed_failed or not upserted:
            qdrant_manager.abandon_replace()
            abandoned = True
        else:
            replaced = qdrant_manager.finish_replace(upserted)
            print(f"  교체: {qdrant_manager.mode} — 지우거나 옮긴 점 {replaced}")

    # 5. 결과 확인
    print("\n[5] 적재 완료")
    print(f"  적재 포인트: {total_loaded} (신규)")
    print(f"  건너뛴 청크: {skipped} (포인트 ID가 이미 존재함)")
    if embed_failed:
        print(f"  ⚠️ 임베딩 결과가 없는 청크: {embed_failed}")
    # 입력 청크 수가 적재·건너뜀·빈 본문·임베딩 실패 건수의 합과 같은지 검사한다.
    accounted = total_loaded + skipped + total_skipped + embed_failed
    if accounted != len(chunks):
        print(f"  ⚠️ 입력·처리 청크 수 불일치: 입력 {len(chunks)} ≠ "
              f"적재 {total_loaded} + 건너뜀 {skipped} + 빈 본문 "
              f"{total_skipped} + 임베딩 실패 {embed_failed} = {accounted}")
    if total_skipped:
        print(f"  빈 텍스트 스킵: {total_skipped}")
    print(f"  소요 시간: {elapsed:.1f}초")
    if elapsed > 0:
        print(f"  처리 속도: {total_loaded / elapsed:.1f} 포인트/초")

    try:
        info = qdrant_manager.get_collection_info()
        print(f"  컬렉션 포인트: {info['points_count']}")
    except Exception as e:
        print(f"  [WARN] 컬렉션 정보 조회 실패: {e}")

    # 업서트는 지금 청크만 덮어쓰고, 지금 파싱에 없는 옛 점은 지우지 않는다. 재파싱으로
    # 절의 청크 수가 줄면 삭제되지 않은 이전 ID의 포인트가 검색 대상에 남는다. 해당 ID의 예를 출력한다.
    expected = {generate_point_id(c["chunkId"]) for c in chunks}
    stale = sorted(qdrant_manager.point_ids() - expected)
    if stale:
        names = qdrant_manager.chunk_ids_of(stale[:10])
        print(f"  ⚠️ 지금 파싱에 없는 점: {len(stale)}개 (예: {', '.join(names)})"
              " — --recreate 로 다시 만들거나 그 점을 지워야 컬렉션이 파싱과 같아진다")
    if embed_failed or accounted != len(chunks):
        raise RuntimeError("TR section loading did not account for every input chunk successfully")
    if abandoned:
        print(f"  [ABORT] 새 세대가 완결되지 않아(적재 {total_loaded} · 임베딩 실패 {embed_failed})"
              " 이전 ID 삭제와 임시 컬렉션의 원 이름 교체를 중단합니다(이미 반영된 upsert는 남을 수 있습니다)")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Phase-9 TSG_RAN TR Section Qdrant 적재")
    parser.add_argument("--recreate", action="store_true",
                        help="새 입력을 적재하고 완료 후 이번 입력의 ID에 없는 기존 포인트를 삭제합니다")
    parser.add_argument("--resume", action="store_true",
                        help="기존 진행 상태에서 재개")

    args = parser.parse_args()

    config = Config()
    load_to_qdrant(config, recreate=args.recreate, resume=args.resume)


if __name__ == "__main__":
    main()
