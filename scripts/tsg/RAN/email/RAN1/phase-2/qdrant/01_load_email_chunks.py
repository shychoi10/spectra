#!/usr/bin/env python3
"""01_load_email_chunks.py — E층(이메일 심의) RAN1 본문 청크 → Qdrant 적재 (E-2 / S3)

Spec: docs/tsg/RAN/email/RAN1/phase-2/design-spec/email_vdb_specs.md (§0 정합·§5 payload·§6 임베딩·§7 흐름·§8 대칭)
Ontology: (VDB 단계 — TTL 무관; KG FK = ontology/schema/email-ontology.ttl EmailMessage.id / Delegate.delegateId)
Cycle: email-layer E-2 / S3
배경: E-0 정규 레코드(data/corpus/tsg/RAN/email/RAN1/threads.jsonl)를 라인 스트리밍하여
      각 EmailMessage 의 body_original 을 D 코퍼스와 동일한 공유 청커(split_giant_section_v2,
      target=2000/overlap=100/hard_max=7500)로 청킹하고 컬렉션에 등록된 인코더(embedding_registry)로
      임베딩해 Qdrant 컬렉션 ran1_email_chunks 에 적재한다. 각 청크 payload 에 KG 역참조 FK
      (chunkId/messageId/threadKey/senderKey)와 스레드-수준 D-앵커 신호(specAnchors/meetingAnchors/
      bracketIds — 그 스레드 모든 메시지 청크로 denormalize)를 부착한다. 빈 본문(body_original_len=0)은
      skip 하고 empty_skipped 로 센다. point_id = int(md5(chunkId)[:16],16) → 결정적·idempotent.
      chunkId = EmailMessage.id + "#" + chunkIndex 이고 EmailMessage.id 는 (threadKey, msg_id) 에서
      만든다(정본 = scripts/tsg/RAN/email/common/phase-0/message_identity.py, phase-1 적재기와 같은 함수).
      payload textSha256 = 청크 본문의 sha256. --resume 은 id 가 있어도 본문 sha 가 다르면 다시
      임베딩하고, 본문이 같고 다른 payload 만 다르면 저장된 벡터를 그대로 두고 payload 만 바꾼다.
      cross-layer 임베딩 정합(기준 B): 모델·차원·거리·청커·파라미터 전부 D 실측 채택값 상속(신규 청커 금지).
사용: python3 scripts/tsg/RAN/email/RAN1/phase-2/qdrant/01_load_email_chunks.py [--estimate] [--recreate] [--resume] [--prune-absent]
      --estimate : 임베딩 미수행 — 청크·토큰 규모만 산출(대량 실행 전 규모 보고, §10).
      --recreate : 기존 컬렉션을 새 세대로 교체한다(§3.6 확인 후). 같은 벡터 설정이면
                   같은 컬렉션에 적재하고 완료 후 전역 잔여 id 를 정리한다. 도중 실패 시
                   이미 반영한 업서트·스레드별 이전 청크 삭제는 유지하며 exit 1. 설정이 다르면
                   임시 컬렉션에 적재한 뒤 최종 컬렉션으로 교체한다.
LLM 호출: 임베딩만이고, 새로 만드는 임베딩은 로컬 전용이다(CLAUDE.md §1.2 — 외부
          임베딩 API 사용 금지). 인코더 설정은 scripts/common/common/embedding_registry.py에서
          해당 컬렉션의 등록 값으로 읽는다.
"""
from __future__ import annotations

__version__ = "2.0.0"

import argparse
import hashlib
import io
import json
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
load_dotenv(_ROOT / ".env")

# 5 WG 공통 청커 (D phase-7 ts-parser 01_parse_ts_sections.py 와 동일 import 경로; 신규 청커 금지 — Spec §0 기준 B)
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common.chunker import count_tokens, split_giant_section_v2, enforce_hard_max  # noqa: E402
from common.embedding_registry import (  # noqa: E402
    embed_local,
    encoder_for,
    local_encoder_for,
)
from common.gpu_duty import rested  # noqa: E402
from common.qdrant_retry import call_with_retry  # noqa: E402
from common import qdrant_generation  # noqa: E402
from common.email_vectors import (  # noqa: E402
    EmailQdrantManager, QdrantSettings, build_message_chunks,
)
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

# 메시지 신원 키의 정본(phase-1 적재기와 같은 함수). phase-0 디렉토리는 하이픈 때문에 패키지가
# 아니고, sys.path 에 넣으면 그 옆 common.py 가 위의 `common` 패키지를 가린다. 그래서 경로로 부른다.
import importlib.util  # noqa: E402
_MI_SPEC = importlib.util.spec_from_file_location(
    "email_message_identity",
    _ROOT / "scripts" / "tsg" / "RAN" / "email" / "common" / "phase-0" / "message_identity.py")
message_identity = importlib.util.module_from_spec(_MI_SPEC)
_MI_SPEC.loader.exec_module(message_identity)

sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-1"))
from email_kg_input import validate_input  # noqa: E402

from email_kg_rows import display_name, participant_key, stream_threads  # noqa: E402
sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-2"))
from email_chunk_loader import (  # noqa: E402
    VectorSettings, VectorServices, load_email_chunks,
    generate_point_id, text_sha, stored_text_sha, thread_anchor_fields,
)


# Qdrant 호출 제한 시간은 120초다. 기존 httpx 기본값 5초를 넘긴 업서트로
# 5시간 적재가 중단된 기록을 반영한다. phase-7 적재기와 같은 값을 사용한다.
QDRANT_TIMEOUT = 120


def _with_retry(fn, *a, **kw):
    """실행 시점의 대기 한도와 sleep 함수로 공통 재시도 규칙을 적용한다."""
    return call_with_retry(fn, a, kw, max_wait=QDRANT_TIMEOUT, sleep=time.sleep)


JSONL = _ROOT / "data/corpus/tsg/RAN/email/RAN1/threads.jsonl"

# --- Qdrant / 임베딩 정합 상수 (전부 D 실측 채택값 상속 — Spec §0 기준 B; E-2 새로 정하지 않음) ---
COLLECTION = "ran1_email_chunks"
QDRANT_HOST = "localhost"
QDRANT_PORT = 6333
# 모델과 차원은 encoder_for(COLLECTION)에서 읽는다.
# 같은 차원이라도 모델이 다르면 벡터의 의미가 달라질 수 있다.
ENCODER = encoder_for(COLLECTION)
EMBED_MODEL = ENCODER.model
EMBED_DIM = ENCODER.dim
SPLIT_TARGET = 2_000                            # Spec §0 SPLIT_TARGET (phase-7 ts-parser 와 같은 값)
SPLIT_OVERLAP = 100                             # Spec §0 SPLIT_OVERLAP (phase-7 ts-parser 와 같은 값)
HARD_MAX = 7_500                                # Spec §0 HARD_MAX (D 실측 — 라이브러리 기본 6,500 아님)
# 공급자별 배치 설정: 로컬은 GPU 메모리를 고려해 128개, 원격은 30개를 사용한다.
# 실측(표본 512청크): 호출당 128 · GPU 미세배치 4 에서 21.3 chunks/s(peak 2.88 GiB).
# 미세배치를 8/16/32 로 키우면 메모리만 늘고 오히려 느려진다.
BATCH = 128 if ENCODER.provider == "local" else 30
ENCODE_BATCH = 4 if ENCODER.provider == "local" else BATCH


def message_chunks(tk: str, m: dict, anchors: tuple[list, list, list]) -> list[tuple[str, str, dict]]:
    """본문이 있는 메시지 하나 → [(chunkId, 본문, payload)]. 적재기와 이행 스크립트가 같이 쓴다."""
    spec_anchors, meeting_anchors, bracket_ids = anchors
    body = m.get("body_original") or ""
    msg_id = message_identity.message_key(tk, m.get("msg_id"))      # = EmailMessage.id (Spec §5.1)
    sender_key = participant_key(m.get("sender_raw"))
    cks = split_giant_section_v2([body], target=SPLIT_TARGET,      # Spec §0/§7: D 공유 청커
                                 overlap=SPLIT_OVERLAP, hard_max=HARD_MAX)
    # split_giant_section_v2 결과를 enforce_hard_max로 다시 분할한다.
    # bge-m3 토크나이저로 HARD_MAX를 검사하며 chunkId는 아래 chunk_key로 부여한다.
    cks = [c["text"] for c in enforce_hard_max(
        [{"chunkId": f"seg{j}", "text": t} for j, t in enumerate(cks)], hard_max=HARD_MAX)]
    return build_message_chunks(
        tk, m, (spec_anchors, meeting_anchors, bracket_ids),
        message_id=msg_id, sender_key=sender_key, chunks=cks,
        chunk_key=lambda mid, index: message_identity.chunk_key(mid, index),
        text_sha=lambda text: text_sha(text),
        count_tokens=lambda text: count_tokens(text))

# =============================================================================
# 임베딩 클라이언트 (로컬 인코더 배치 호출, 예외는 호출자에게 전달)
# =============================================================================
class EmbeddingClient:
    """컬렉션의 등록된 인코더 설정으로 임베딩한다.

    local_encoder_for가 로컬 인코더 여부를 확인하고 원격 설정이면 오류를 낸다.
    """

    def __init__(self):
        # local_encoder_for로 적재 시작 전에 로컬 인코더 선언을 확인한다.
        local_encoder_for(COLLECTION)

    def embed_texts(self, texts):
        """로컬 인코더로 텍스트를 임베딩한다.

        입력 한도에 따른 절단과 절단 건수 집계는 embed_local이 인코더 토크나이저로 처리한다.
        tiktoken으로 사전 절단하면 인코더의 입력 한도와 다를 수 있고,
        사전에 제거한 텍스트는 embed_local의 절단 집계에도 포함되지 않는다.

        빈 입력은 빈 목록을 반환한다. 로컬 호출의 예외는 재시도나 대체 벡터 없이
        호출자에게 전달한다.
        """
        if not texts:
            return []
        return rested(embed_local, ENCODER, texts, batch_size=ENCODE_BATCH)
# =============================================================================
# Qdrant 관리
# =============================================================================
class QdrantManager(EmailQdrantManager):
    """Bind shared collection management to this WG's live public settings."""

    def __init__(self):
        super().__init__(
            settings=lambda: QdrantSettings(
                COLLECTION, EMBED_DIM, QDRANT_HOST, QDRANT_PORT, QDRANT_TIMEOUT),
            retry=lambda: _with_retry,
            generation=lambda: qdrant_generation)

# =============================================================================
# 메인 (단일 코드 경로 — estimate 는 임베딩/upsert 만 skip)
# =============================================================================
def run(estimate: bool, recreate: bool, resume: bool = False,
        prune_absent: bool = False):
    settings = VectorSettings(
        root=_ROOT, wg="RAN1", jsonl=JSONL, collection=COLLECTION, batch=BATCH,
        load_environment_on_run=False,
    )
    services = VectorServices(
        validate_input=validate_input, participant_key=participant_key,
        identity=message_identity, embedding_factory=EmbeddingClient,
        manager_factory=QdrantManager, stream=stream_threads, chunks=message_chunks,
        point_id=generate_point_id, stored_sha=stored_text_sha,
        anchor_fields=thread_anchor_fields, load_environment=load_dotenv,
    )
    return load_email_chunks(settings, services, estimate=estimate, recreate=recreate,
                             resume=resume, prune_absent=prune_absent)


def main():
    ap = argparse.ArgumentParser(description="E-2 email body chunks → Qdrant")
    ap.add_argument("--estimate", action="store_true",
                    help="임베딩 미수행 — 청크·토큰 규모만 산출(§10)")
    ap.add_argument("--recreate", action="store_true",
                    help="새 세대 적재 완료 후 최종 교체(같은 벡터 설정이면 적재 중 변경은 즉시 반영)")
    ap.add_argument("--resume", action="store_true",
                    help="신원·본문 sha 가 같은 청크는 건너뛰고 본문이 다르면 다시 임베딩한다(--recreate 와 함께면 무시)")
    ap.add_argument("--prune-absent", action="store_true",
                    help="전량을 읽은 뒤 이번 실행이 만들지 않은 id 를 컬렉션에서 지운다(전량 동기화)")
    args = ap.parse_args()
    run(estimate=args.estimate, recreate=args.recreate, resume=args.resume,
        prune_absent=args.prune_absent)


if __name__ == "__main__":
    main()
