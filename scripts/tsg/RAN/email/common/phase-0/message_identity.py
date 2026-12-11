#!/usr/bin/env python3
"""message_identity.py — E층 메시지 신원 키의 단일 정본

Spec: docs/tsg/RAN/email/email_layer_plan.md §4 · docs/tsg/RAN/email/RAN1/phase-2/design-spec/email_vdb_specs.md §5.1
Ontology: ontology/schema/email-ontology.ttl (EmailMessage)
Cycle: email-layer E-1 / E-2

EmailMessage.id · Qdrant chunkId 접두를 만드는 자리는 이 함수 하나다. phase-1 그래프 적재기와
phase-2 Qdrant 적재기 다섯 WG 사본이 모두 이 파일을 경로로 불러 쓴다. 키를 만드는 식이 사본마다
따로 있으면 한 벌만 바뀌어도 그래프의 메시지와 Qdrant 의 청크가 서로 다른 메시지를 가리킨다.

키 = sha1(threadKey)[:16] + "#" + sha1(msg_id)[:12]
  - 앞부분은 스레드 신원이다(threads.jsonl 의 thread_key).
  - 뒷부분은 메시지 신원이다. msg_id 는 ETSI LISTSERV 가 붙인 원문 식별자이고, 08_build_threads 가
    정제 메시지에서 그대로 옮긴 값을 손대지 않고 쓴다(phase-1 적재기가 EmailMessage.messageId 로
    저장하는 값과 같은 문자열).
  - 스레드 안 정렬 위치(index)는 신원에 넣지 않는다. 같은 메시지라도 동률 정렬이나 새 메시지
    합류로 위치가 바뀌면 다른 메시지가 그 키를 물려받기 때문이다. index 는 표시 순서 속성으로만 쓴다.
  - chunkId = 메시지 키 + "#" + chunkIndex 라 `chunkId.rsplit("#", 1)[0]` 로 메시지 키를 되찾는 구조는 그대로다.

LLM 호출: 없음
"""
from __future__ import annotations

import hashlib

THREAD_HASH_LEN = 16
MESSAGE_HASH_LEN = 12


def thread_hash(thread_key: str) -> str:
    """스레드 키 → 메시지 키의 앞부분."""
    return hashlib.sha1(thread_key.encode("utf-8")).hexdigest()[:THREAD_HASH_LEN]


def message_key(thread_key: str, msg_id) -> str:
    """(스레드 키, msg_id 원문) → EmailMessage.id.

    msg_id가 비었거나 문자열이 아니면 ValueError를 발생시킨다.
    스레드 안의 정렬 위치는 메시지 식별자의 대체값으로 사용하지 않는다.
    """
    if not isinstance(msg_id, str) or not msg_id:
        raise ValueError(f"msg_id 가 없는 메시지 — 신원 키를 만들 수 없다 (thread={thread_hash(thread_key)})")
    mh = hashlib.sha1(msg_id.encode("utf-8")).hexdigest()[:MESSAGE_HASH_LEN]
    return f"{thread_hash(thread_key)}#{mh}"


def chunk_key(message_id: str, chunk_index: int) -> str:
    """메시지 키 + 청크 순번 → Qdrant chunkId."""
    return f"{message_id}#{chunk_index}"


class DuplicateMessageKey(ValueError):
    """한 입력 안에서 두 메시지가 같은 신원 키를 얻었다."""


def assert_unique(seen: dict, key: str, where: str) -> None:
    """seen에 메시지 키와 입력 위치를 기록하고, 중복 키이면 예외를 발생시킨다.

    적재 전에 중복을 검출하여 그래프에서 메시지가 합쳐지거나
    벡터 DB의 기존 청크가 덮어써지는 것을 방지한다.
    """
    if key in seen:
        raise DuplicateMessageKey(f"메시지 신원 키 중복: {key} ({seen[key]} 와 {where})")
    seen[key] = where
