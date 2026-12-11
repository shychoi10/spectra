#!/usr/bin/env python3
"""E-1 입력 레코드 읽기와 속성 매핑을 적재기·RDF SHACL 검사에서 공유한다.

Message identities and sender normalization preserve the existing E-1 contract.
Importing this module reads no .env and opens no database or network connection.
"""
from pathlib import Path
import importlib.util
import io
import json
import re

_identity_path = Path(__file__).resolve().parents[1] / 'phase-0/message_identity.py'
_spec = importlib.util.spec_from_file_location('email_row_message_identity', _identity_path)
message_identity = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(message_identity)

def display_name(participant: str) -> str:
    s = (participant or "").split("<", 1)[0]
    return s.strip().strip('"').strip()


def participant_key(participant: str) -> str:
    return re.sub(r"\s+", " ", display_name(participant).lower()).strip()


def to_message(m: dict, thread_key: str) -> dict:
    """메시지 레코드 → camelCase Cypher 파라미터.

    id = message_identity.message_key(threadKey, msg_id) = sha1(threadKey)[:16] + '#' + sha1(msg_id)[:12].
    msg_id 는 스레드를 넘어서는 고유하지 않을 수 있어 스레드 키와 묶는다. 스레드 안 위치 index 는
    동률 정렬·새 메시지 합류로 바뀌므로 신원에서 빼고 messageIndex(표시 순서)로만 싣는다.
    """
    key = participant_key(m.get("sender_raw"))
    return {
        "id": message_identity.message_key(thread_key, m.get("msg_id")),
        "messageIndex": m.get("index"),
        "messageId": m.get("msg_id"),
        "archiveCode": m.get("archive_code"),
        "sentDate": m.get("date_parsed"),          # date_str 은 raw, date_parsed 가 ISO
        "roundNum": m.get("round_num"),            # nullable
        "subject": m.get("subject"),
        "delegateId": key,
        "nameSurface": display_name(m.get("sender_raw")),
    }


def to_thread(record, *, messages=None):
    """Map a normalized thread to the exact E-1 Cypher property parameters."""
    key = record['thread_key']
    return {'threadKey': key, 'subject': record.get('subject'),
            'totalMessages': record.get('total_messages'),
            'earliestDate': record.get('earliest_date'), 'latestDate': record.get('latest_date'),
            'participantCount': record.get('participant_count'),
            'overmergeSuspect': record.get('overmerge_suspect'),
            'messages': (messages if messages is not None else
                         [to_message(message, key) for message in record.get('messages', []) or []])}


def stream_threads(path: Path):
    """threads.jsonl 을 라인 단위로 yield (전체 로드 금지)."""
    with io.open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)
