#!/usr/bin/env python3
"""Spec 앵커 payload 갱신에 쓰는 입력·관측 계약.

Spec: E-2 payload의 specAnchors 동기화 계약.
Ontology: EmailThread.threadKey와 specAnchors.
Cycle: 정규 JSONL 검사 → payload 갱신 → 같은 스레드 모집단 재검사.
사용: 다섯 WG의 02_refresh_spec_anchor_payload.py에서 호출한다.
LLM 호출: 없음. 전달받은 클라이언트로 payload를 조회하며 DB·파일 쓰기는 수행하지 않는다.
"""
from __future__ import annotations

import json
from pathlib import Path


def read_target_anchors(path: Path, *, expected_wg: str | None = None) -> dict[str, list[str]]:
    """빈 입력·WG 불일치·중복 신원·잘못된 앵커를 쓰기 전에 거절한다."""
    targets = {}
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if expected_wg is not None and row.get("wg") != expected_wg:
                    raise ValueError(f"스레드 wg가 선택 WG {expected_wg}와 일치해야 한다")
                key = row.get("thread_key")
                if not isinstance(key, str) or not key.strip() or key in targets:
                    raise ValueError("스레드 키가 비어 있거나 중복된다")
                anchors = row.get("spec_anchors")
                if anchors is None:
                    anchors = []
                if not isinstance(anchors, list) or any(not isinstance(a, str) for a in anchors):
                    raise ValueError("spec_anchors는 문자열 목록이어야 한다")
                targets[key] = sorted(set(anchors))
            except (ValueError, TypeError, AttributeError) as exc:
                raise ValueError(f"{path.name}:{number}: {exc}") from exc
    if not targets:
        raise ValueError("갱신할 스레드가 없다. E-0 수집·정규화를 확인한다")
    return targets


def mismatched_threads(observed: dict, wanted: dict) -> list:
    """갱신 중 새로 나타난 신원도 불일치로 취급한다."""
    return [key for key, slot in observed.items()
            if key not in wanted or slot["variants"] != {tuple(wanted[key])}]


def same_population(before: dict, after: dict) -> bool:
    """스레드별 건수와 point 신원이 모두 유지되었는지 검사한다."""
    return {key: (slot["points"], slot["point_ids"]) for key, slot in before.items()} == {
        key: (slot["points"], slot["point_ids"]) for key, slot in after.items()}


def scan_anchor_population(client, *, collection: str, batch: int,
                           payload_filter=None) -> tuple[dict[str, dict], int]:
    """같은 조회 범위의 전후 exact count와 신원·페이지·payload를 검사한다.

    모든 페이지를 확인한 뒤에만 결과를 반환한다. 빈 중간 페이지는 새로운
    offset이 있으면 계속 읽으며, 실제 0건은 빈 결과로 반환해 호출부가 판단한다.
    """
    if type(batch) is not int or batch < 1:
        raise ValueError("scroll batch는 양의 정수여야 한다")

    def exact_count() -> int:
        count = client.count(collection_name=collection, count_filter=payload_filter,
                             exact=True).count
        if type(count) is not int or count < 0:
            raise ValueError("정확한 point 건수가 올바른 정수가 아니다")
        return count

    expected = exact_count()
    per_thread = {}
    point_ids = set()
    offsets = set()
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=collection, limit=batch, offset=offset,
            scroll_filter=payload_filter,
            with_payload=["threadKey", "specAnchors"], with_vectors=False)
        if not isinstance(points, (list, tuple)):
            raise ValueError("scroll 페이지는 point 목록이어야 한다")
        for point in points:
            point_id = getattr(point, "id", None)
            if (type(point_id) not in (int, str)
                    or isinstance(point_id, int) and point_id < 0
                    or isinstance(point_id, str) and not point_id.strip()
                    or point_id in point_ids):
                raise ValueError("point 신원이 없거나 올바르지 않거나 중복된다")
            payload = getattr(point, "payload", None)
            if not isinstance(payload, dict):
                raise ValueError("point payload는 객체여야 한다")
            key = payload.get("threadKey")
            if not isinstance(key, str) or not key.strip():
                raise ValueError("point threadKey가 비어 있거나 올바르지 않다")
            anchors = payload.get("specAnchors")
            if anchors is None:
                anchors = []
            if not isinstance(anchors, list) or any(not isinstance(a, str) for a in anchors):
                raise ValueError("point specAnchors는 문자열 목록이어야 한다")
            point_ids.add(point_id)
            if len(point_ids) > expected:
                raise ValueError("조회한 point가 정확한 모집단 건수를 초과했다")
            slot = per_thread.setdefault(key, {"points": 0, "variants": set(), "point_ids": set()})
            slot["points"] += 1
            slot["variants"].add(tuple(anchors))
            slot["point_ids"].add(point_id)
        if offset is None:
            current = exact_count()
            if current != expected or len(point_ids) != expected:
                raise ValueError("point 전체 조회가 불완전하거나 조회 중 모집단이 변경됐다: "
                                 f"before={expected}, read={len(point_ids)}, after={current}")
            return per_thread, len(point_ids)
        if (type(offset) not in (int, str)
                or isinstance(offset, int) and offset < 0
                or isinstance(offset, str) and not offset.strip()
                or offset in offsets):
            raise ValueError("scroll offset이 올바르지 않거나 반복됐다")
        offsets.add(offset)
