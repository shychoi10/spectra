#!/usr/bin/env python3
"""email_kg_input.py — 이메일 KG 입력을 쓰기 전에 전부 검사한다.

Spec: email_layer_plan E-1 적재·멱등성 계약.
Ontology: EmailThread/EmailMessage/Delegate 신원과 정규화된 날짜.
Cycle: E-0 정규화 → 입력 검사 → E-1 적재.
배경: 빈 입력이나 뒤쪽의 손상 레코드가 기존 앵커 정리로 이어지는 일을 막는다.
사용: E-1/E-2 로더가 메시지 신원·발신자 정규화 함수를 전달한다.
LLM 호출: 없음. 로컬 JSONL을 읽으며 DB·파일 쓰기는 수행하지 않는다.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path


def _validate_date(value):
    """적재기가 비교하는 UTC 순간까지 표현 가능한 날짜인지 확인한다."""
    parsed = datetime.fromisoformat(value)
    (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def validate_input(path: Path, message_key, participant_key, *, require_body: bool = False,
                   expected_wg: str | None = None) -> dict:
    """전체 레코드의 신원을 검사하고, 선택 WG가 있으면 모든 레코드와 대조한다."""
    threads, messages = set(), set()
    senders, dated_senders, undated_anchors = set(), set(), set()
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                thread = json.loads(line)
                if not isinstance(thread, dict):
                    raise ValueError("스레드는 JSON 객체여야 한다")
                if expected_wg is not None and thread.get("wg") != expected_wg:
                    raise ValueError(f"스레드 wg가 선택 WG {expected_wg}와 일치해야 한다")
                key = thread.get("thread_key")
                if not isinstance(key, str) or not key.strip() or key in threads:
                    raise ValueError("스레드 키가 비어 있거나 중복된다")
                threads.add(key)
                rows = thread.get("messages")
                if not isinstance(rows, list) or not rows:
                    raise ValueError("스레드의 메시지 목록이 비어 있거나 형식이 다르다")
                for field in ("spec_anchors", "meeting_anchors", "bracket_ids"):
                    anchors = thread.get(field)
                    if anchors is None:
                        anchors = []
                    if not isinstance(anchors, list) or any(not isinstance(a, str) for a in anchors):
                        raise ValueError(f"{field} 앵커 목록 형식이 다르다")
                for name in ("earliest_date", "latest_date"):
                    if thread.get(name) is not None:
                        _validate_date(thread[name])
                if not thread.get("latest_date"):
                    undated_anchors.update(thread.get("spec_anchors") or [])
                for row in rows:
                    if not isinstance(row, dict):
                        raise ValueError("메시지는 JSON 객체여야 한다")
                    identity = message_key(key, row.get("msg_id"))
                    sender = participant_key(row.get("sender_raw"))
                    if not sender or identity in messages:
                        raise ValueError("발신자 신원이 비어 있거나 메시지 신원이 중복된다")
                    messages.add(identity)
                    senders.add(sender)
                    if row.get("date_parsed") is not None:
                        _validate_date(row["date_parsed"])
                        dated_senders.add(sender)
                    if require_body:
                        body, size = row.get("body_original"), row.get("body_original_len")
                        if not isinstance(body, str) or type(size) is not int or size != len(body):
                            raise ValueError("메시지 본문과 body_original_len이 일치해야 한다")
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
                raise ValueError(f"이메일 KG 입력 {path.name}:{number}: {exc}") from exc
    if not threads or not messages:
        raise ValueError("이메일 KG 입력에 스레드·메시지가 없다. E-0 수집·정규화를 확인한다")
    return {"senders": senders, "dated_senders": dated_senders, "undated_anchors": undated_anchors}


def validate_references(summary: dict, hubs: set, contacts: dict, *, standalone: bool = False) -> None:
    """D 참조를 읽은 뒤 앵커의 필수 조건을 쓰기 전에 확인한다."""
    if type(standalone) is not bool:
        raise ValueError("standalone은 명시적 bool이어야 한다")
    if standalone:
        if hubs or contacts:
            raise ValueError("메일 단독 구축은 빈 D 참조에서 시작한다")
        return
    if summary["undated_anchors"] & hubs:
        raise ValueError("Spec 앵커를 만드는 스레드에 latest_date가 필요하다")
    matched = summary["senders"] & contacts.keys()
    if not matched:
        raise ValueError("Contact 이름 매칭 0건 — D 참조 범위와 발신자 정규화를 확인한다")
    for sender in matched:
        targets = contacts[sender]
        if len(targets) == 1 and (not targets[0] or sender not in summary["dated_senders"]):
            raise ValueError("contact 앵커에 Contact.id와 발신자의 date_parsed가 필요하다")
