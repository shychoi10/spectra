#!/usr/bin/env python3
"""
Phase-9 Step-2: TR Section Qdrant 적재 (RAN5).

- 3 TR × sections/chunks.json → Qdrant ran5_tr_sections 컬렉션
- 임베딩: 컬렉션 선언(scripts/common/common/embedding_registry.py)이 정하는 벡터 공간.
         로컬 전용이다 — 외부 임베딩 API 는 쓰지 않는다.
- 페이로드 인덱스: trNumber, sectionId, level, hasTable

사용법: python3 01_load_qdrant.py [--recreate]
"""

import json
import hashlib
import argparse
import functools
import time
from pathlib import Path
from dataclasses import dataclass

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[7]
load_dotenv(PROJECT_ROOT / ".env")

from qdrant_client import QdrantClient
from qdrant_client.http import models
from qdrant_client.http.models import Distance, VectorParams, PointStruct
import sys

# 임베딩 한도는 토큰 단위다. 자르는 도구는 공용 청커 한 곳에만 두어
# WG 마다 사본이 갈라지지 않게 한다(공용 = scripts/common/common).
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import qdrant_generation  # noqa: E402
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



@dataclass
class Config:
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    collection_name: str = "ran5_tr_sections"
    # batch_size는 임베딩·업서트 호출당 청크 수, encode_batch_size는 GPU forward당 문장 수다.
    # 실측(표본 512청크·평균 3,276자·RTX 5070 Ti): 적재 배치 128·인코더 배치 4는
    # 21.3 chunks/s, 적재 배치 4는 13.7, 인코더 배치 32는 1.2 chunks/s였다.
    batch_size: int = 0         # 0 = 등록된 인코더의 provider별 기본값
    encode_batch_size: int = 0  # 0 = 등록된 인코더의 provider별 기본값
    chunks_root: Path = PROJECT_ROOT / "vectordb" / "parsed" / "tr" / "RAN5"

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


class EmbeddingClient:
    """컬렉션이 선언한 벡터 공간으로 임베딩한다.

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
    """적재가 예외(SystemExit · KeyboardInterrupt 포함)로 끝나면 이번 실행이 연 임시 컬렉션을 삭제하고 다시 던진다.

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


class QdrantManager:
    def __init__(self, config: Config):
        self.config = config
        self.client = QdrantClient(host=config.qdrant_host, port=config.qdrant_port, timeout=QDRANT_TIMEOUT)
        # 실제 쓰기 대상 컬렉션명. staging 방식이면 교체 완료 전까지 임시 이름을 사용한다.
        self.name = config.collection_name
        self.mode = None                  # qdrant_generation.ABSENT / IN_PLACE / STAGING
        self.replace_chunk_type = "all"   # 교체 범위("header"/"body" 면 그 chunkType 점만)
        self.upserted: set = set()        # 이번 실행이 실제로 올린 id — 교체의 남길 집합
        self.promoting = False            # finish_replace 가 옮기기를 시작했는가 — 시작 뒤에는 임시 컬렉션을 삭제하지 않는다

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
        _STAGING_OPEN.append(self)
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
            vectors_config=VectorParams(size=self.config.embedding_dim, distance=Distance.COSINE),
        )
        self._index(name)

    def _index(self, name: str):
        """페이로드 인덱스를 만든다. 이미 있는 인덱스에 다시 불러도 된다."""
        for field_name in ["trNumber", "sectionId", "sectionNumber", "trVersion", "trStatus"]:
            self.client.create_payload_index(
                collection_name=name, field_name=field_name,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
        for field_name in ["level", "tokenCount", "chunkIndex"]:
            self.client.create_payload_index(
                collection_name=name, field_name=field_name,
                field_schema=models.PayloadSchemaType.INTEGER,
            )
        self.client.create_payload_index(
            collection_name=name, field_name="hasTable",
            field_schema=models.PayloadSchemaType.BOOL,
        )
        print("  인덱스 생성 완료")

    def upsert_points(self, points):
        if points:
            _with_retry(self.client.upsert, collection_name=self.name, points=points)
            self.upserted.update(p.id for p in points)

    def get_count(self) -> int:
        return self.client.get_collection(self.name).points_count

    def existing_point_ids(self, ids: list[int], batch: int = 1000) -> set[int]:
        """주어진 point id 중 컬렉션에 이미 있는 것만 돌려준다.

        재개 판정을 위치가 아니라 신원으로 하기 위한 것이다. point id 는
        chunkId 의 결정적 함수라 열거 순서와 무관하다.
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


def generate_point_id(chunk_id: str) -> int:
    return int(hashlib.md5(chunk_id.encode()).hexdigest()[:16], 16)


def read_chunks(path: Path) -> list[dict]:
    """chunks.json의 목록 또는 {"chunks": [...]} 형식을 읽는다.

    목록에는 get 메서드가 없으며, 기본값 []를 사용하면 chunks 필드 누락을 빈 입력으로
    처리할 수 있다. 두 형식에 해당하지 않으면 ValueError를 발생시킨다.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("chunks"), list):
        return data["chunks"]
    raise ValueError(
        f"chunks.json 형식 오류 — {path}: 목록 또는 'chunks' 목록 필드가 필요합니다"
    )


# tr-parser/02_parse_release_chunks.py 가 release_groups.json 을 두는 계획 폴더다.
# 그 계획은 02_load_release_points.py 의 입력이고 이 적재기의 문서 폴더가 아니므로 이름으로 뺀다.
# 다른 폴더에 chunks.json 이 없으면 그대로 no_output 으로 센다.
RELEASE_PLAN_DIR = "release-aware"


def load_all_chunks(config: Config, no_output: list[str] | None = None) -> list[dict]:
    """3 TR의 chunks.json 전부 로드."""
    all_chunks = []
    for tr_dir in sorted(config.chunks_root.iterdir()):
        if not tr_dir.is_dir() or tr_dir.name == RELEASE_PLAN_DIR:
            continue
        chunks_path = tr_dir / "chunks.json"
        if chunks_path.exists():
            all_chunks.extend(read_chunks(chunks_path))
        elif no_output is not None:
            no_output.append(tr_dir.name)
    return all_chunks


def _accept_chunks(chunks: list[dict]) -> None:
    """포인트 삭제 전에 선택된 청크의 ID·본문·필수 필드·중복 여부를 검사한다."""
    required = ('chunkId', 'trNumber', 'sectionId', 'sectionNumber', 'sectionTitle', 'level', 'chunkIndex', 'totalChunks', 'text')
    seen_ids, seen_points = set(), set()
    for chunk in chunks:
        if not isinstance(chunk, dict):
            raise ValueError("청크는 객체여야 합니다")
        if not isinstance(chunk.get("chunkId"), str) or not chunk["chunkId"].strip():
            raise ValueError("chunkId는 문자열이어야 합니다")
        text = chunk.get("text", "")
        if not isinstance(text, str):
            raise ValueError("text는 문자열이어야 합니다")
        point_id = generate_point_id(chunk["chunkId"])
        if chunk["chunkId"] in seen_ids or point_id in seen_points:
            raise ValueError("chunkId 또는 포인트 ID가 중복됩니다")
        seen_ids.add(chunk["chunkId"])
        seen_points.add(point_id)
        if text.strip() and any(key not in chunk for key in required):
            raise ValueError("선택된 청크의 필수 페이로드 필드가 없습니다")


def process_batch(embed_client, texts, chunks):
    if len(texts) != len(chunks):
        raise ValueError("임베딩 본문 수와 청크 수가 다릅니다")
    embeddings = embed_client.embed_texts(texts)
    if embeddings is None or len(embeddings) != len(chunks):
        raise ValueError("반환된 임베딩 수와 청크 수가 다릅니다")
    points = []
    failed = 0
    for chunk, emb in zip(chunks, embeddings):
        if emb is None:
            failed += 1
            continue
        pid = generate_point_id(chunk["chunkId"])
        payload = {k: v for k, v in chunk.items()}
        points.append(PointStruct(id=pid, vector=emb, payload=payload))
    return points, failed


@_abandon_staging_on_error
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--recreate", action="store_true",
        help="새 입력을 적재하고 완료 후 이번 입력의 ID에 없는 기존 포인트를 삭제합니다")
    parser.add_argument(
        "--chunk-type", choices=["all", "header", "body"], default="all",
        help="재임베딩 대상 chunk type (기본: all). "
             "header/body 는 chunkType 필드가 그 값인 청크만 삭제/적재한다. "
             "이 단계의 파서는 chunkType 을 만들지 않으므로 파서 출력에 쓰면 "
             "선택이 비어 삭제 전에 실패한다."
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    config = Config()
    print("=" * 60)
    print("Phase-9 Step-2: TR Qdrant Loading (RAN5)")
    print(f"  Collection: {config.collection_name}")
    print(f"  Model: {config.embedding_model} ({config.embedding_dim}d)")
    print(f"  Chunk Type: {args.chunk_type}")
    print("=" * 60)

    # 재개 판정은 신원으로 한다.
    #
    # 포인트 수만큼 앞에서 잘라내는 방식은 "열거 순서가 append-only" 라는 전제를
    # 깔면서 그 전제를 검사하지 않는다. 열거는 사전순이라 새로 들어온 것이 목록
    # 끝이 아니라 가운데로 끼어들 수 있고, 그러면 그 청크가 통째로 skip 창 안에
    # 들어가 한 점도 적재하지 않은 채 성공으로 끝난다. point id 는 chunkId 의
    # 결정적 함수이므로 이미 있는 것만 정확히 건너뛸 수 있다.
    resume_by_identity = args.resume and not args.recreate
    print("\n[1] 청크 로드")
    no_output: list[str] = []
    chunks = load_all_chunks(config, no_output=no_output)
    if args.recreate and no_output:
        raise FileNotFoundError("교체 대상 문서의 chunks.json이 없습니다")
    print(f"  총 청크: {len(chunks)}")

    # chunk_type 필터 적용 (header/body 재임베딩 시)
    if args.chunk_type in ("header", "body"):
        before = len(chunks)
        chunks = [c for c in chunks if c.get("chunkType") == args.chunk_type]
        print(f"  chunkType={args.chunk_type} 필터: {before} → {len(chunks)}")

    if not chunks:
        print("  [ERROR] 선택된 청크가 없습니다")
        return 1
    _accept_chunks(chunks)
    if not any(c.get("text", "").strip() for c in chunks):
        # 본문이 모두 비어 있으면 클라이언트나 컬렉션을 만들기 전에 종료한다.
        print("  [ERROR] 본문이 있는 청크가 없습니다. 기존 포인트를 지우지 않습니다.")
        return 1
    embed_client = EmbeddingClient(config)
    qm = QdrantManager(config)
    print("\n[2] 컬렉션 설정")
    if resume_by_identity:
        try:
            print(f"  기존 포인트 수: {qm.get_count()} (신원 대조로 재개)")
        except Exception:
            resume_by_identity = False  # 컬렉션이 없으면 처음부터
    # --recreate 는 기존 세대를 새 세대로 바꾼다. 컬렉션 생성(create_collection)을 첫 배치의
    # 임베딩·포인트 구성 뒤로 미뤄, 모델을 여는 일이나 첫 입력의 임베딩이 실패하면 아무것도
    # 쓰지 않은 채 끝나게 한다. 컬렉션 생성 시에도 기존 포인트는 지우지 않는다.
    # 완료 후 finish_replace에서 입력에 없는 ID를 삭제한다. 같은 ID는 upsert 즉시 덮어쓴다
    # (scripts/common/common/qdrant_generation.py).
    replace_pending = args.recreate
    if not replace_pending:
        qm.create_collection(recreate=False, chunk_type=args.chunk_type)

    def _replace_before_first_upsert():
        nonlocal replace_pending
        if replace_pending:
            qm.create_collection(recreate=True, chunk_type=args.chunk_type)
            replace_pending = False

    # TR별 분포
    from collections import Counter
    tr_dist = Counter(c.get("trNumber", "") for c in chunks)
    for tr, n in sorted(tr_dist.items()):
        print(f"    {tr}: {n}")

    print("\n[3] 임베딩 + 적재")
    total = 0
    batch_texts, batch_chunks = [], []
    start = time.time()

    # 이미 적재된 것을 신원으로 가른다 (위치가 아니라).
    # 주의: 신원만 보므로 다시 파싱해 본문이나 payload 가 바뀐 같은 chunkId 는 옛 벡터·payload
    # 그대로 건너뛴다. 바뀐 점은 먼저 지우고(payload 만 바뀐 점은 set_payload 로 맞추고) 이 경로로 채운다.
    existing_ids: set[int] = set()
    if resume_by_identity:
        existing_ids = qm.existing_point_ids(
            [generate_point_id(c["chunkId"]) for c in chunks]
        )
        print(f"  이미 적재된 청크: {len(existing_ids)}/{len(chunks)}건 (신원 대조)")
    skipped = 0
    # 빈 본문과 임베딩 누락도 각각 집계해 전체 입력 청크 수와 대조한다.
    empty_dropped = 0   # 본문이 비어 임베딩할 것이 없던 청크
    embed_failed = 0    # 임베딩이 돌아오지 않은 청크

    for chunk in chunks:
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
            pts, failed = process_batch(embed_client, batch_texts, batch_chunks)
            _replace_before_first_upsert()
            embed_failed += failed
            if pts:
                qm.upsert_points(pts)
                total += len(pts)
            elapsed = time.time() - start
            done = total + skipped
            print(f"  진행: {done}/{len(chunks)} 청크 처리 (신규 {total}) ({done*100//len(chunks)}%) [{elapsed:.0f}s]")
            batch_texts, batch_chunks = [], []

    if batch_texts:
        pts, failed = process_batch(embed_client, batch_texts, batch_chunks)
        _replace_before_first_upsert()
        embed_failed += failed
        if pts:
            qm.upsert_points(pts)
            total += len(pts)

    _replace_before_first_upsert()
    # --recreate 는 새 입력을 모두 적재했을 때만 기존 포인트를 정리한다. 임베딩 실패가 있거나
    # 올린 점이 0 이면 완결된 세대가 아니므로 원 컬렉션을 그대로 두고 실패로 끝낸다.
    replace_abandoned = False
    accounted = total + skipped + empty_dropped + embed_failed
    if args.recreate:
        if embed_failed or accounted != len(chunks) or not qm.upserted:
            qm.abandon_replace()
            replace_abandoned = True
            print(f"  [ABORT] 새 세대가 완결되지 않아(적재 {len(qm.upserted)}"
                  f" · 임베딩 실패 {embed_failed}) 추가 삭제와 컬렉션 교체를 중단합니다")
        else:
            replaced = qm.finish_replace()
            print(f"  교체: {qm.mode} — 지우거나 옮긴 점 {replaced}")
    elapsed = time.time() - start
    print("\n[4] 적재 결과")
    print(f"  적재 포인트: {total} (신규)")
    print(f"  건너뛴 청크: {skipped} (이미 있음 — 신원 대조)")
    if empty_dropped:
        print(f"  본문이 빈 청크: {empty_dropped} (임베딩하지 않음)")
    if embed_failed:
        print(f"  ⚠️ 임베딩이 돌아오지 않은 청크: {embed_failed}")
    # 입력 청크 수가 적재·건너뜀·빈 본문·임베딩 실패 건수의 합과 같은지 검사한다.
    accounted = total + skipped + empty_dropped + embed_failed
    if accounted != len(chunks):
        print(f"  ⚠️ 청크 수지 불일치: 입력 {len(chunks)} ≠ "
              f"적재 {total} + 건너뜀 {skipped} + 빈 본문 "
              f"{empty_dropped} + 임베딩 실패 {embed_failed} = {accounted}")
    rate = total / elapsed if elapsed > 0 else 0
    print(f"  소요: {elapsed:.1f}s ({rate:.1f} pts/s)")
    try:
        print(f"  컬렉션 포인트: {qm.get_count()}")
    except Exception as e:
        print(f"  [ERROR] 최종 컬렉션 조회 실패: {e}")
        return 1

    return 1 if embed_failed or replace_abandoned or accounted != len(chunks) else 0


if __name__ == "__main__":
    sys.exit(main())
