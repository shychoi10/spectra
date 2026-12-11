#!/usr/bin/env python3
"""Shared E-2 CQ verdicts from independently measured source, KG and vectors.

Spec: E-2 design-spec/email_vdb_specs.md §9, blocking CQ1–CQ7; CQ8 record only.
Ontology: EmailMessage, Delegate and email chunk payload.
Cycle: observation → pure verdict calculation. No model or service calls.
"""
from __future__ import annotations

import json
from pathlib import Path


def source_body_summary(path: Path, *, wg: str | None = None) -> dict:
    """정규 메일의 신원·본문 길이를 검사하고 실제 빈 본문 스레드를 셉니다.

    E-0의 body_original_len은 인용 제거 후 body_original 문자열의 길이입니다.
    E-2와 같은 길이 0 기준을 사용하며, Qdrant 포인트 부재로 면제를 추정하지 않습니다.
    본문은 한 줄씩 읽고 식별자와 계수만 보관합니다.
    """
    threads, empty_threads, total, empty = set(), set(), 0, 0
    with Path(path).open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                thread = json.loads(line)
                if not isinstance(thread, dict):
                    raise ValueError("스레드는 JSON 객체여야 합니다")
                key, messages = thread.get("thread_key"), thread.get("messages")
                if (not isinstance(key, str) or not key.strip() or key in threads
                        or wg is not None and thread.get("wg") != wg):
                    raise ValueError("스레드 신원·WG가 없거나 중복되었습니다")
                if not isinstance(messages, list) or not messages:
                    raise ValueError("스레드에 실제 메시지 목록이 필요합니다")
                threads.add(key)
                all_empty = True
                for message in messages:
                    if not isinstance(message, dict):
                        raise ValueError("메시지는 JSON 객체여야 합니다")
                    body, size = message.get("body_original"), message.get("body_original_len")
                    if not isinstance(body, str) or type(size) is not int or size != len(body):
                        raise ValueError("메시지 본문과 body_original_len이 다릅니다")
                    total += 1
                    empty += size == 0
                    all_empty = all_empty and size == 0
                if all_empty:
                    empty_threads.add(key)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"정규 메일 본문 검사 {Path(path).name}:{number}: {exc}") from exc
    if not threads:
        raise ValueError("정규 메일 입력에 스레드·메시지가 없습니다")
    return {"threads": threads, "empty_threads": empty_threads,
            "messages_total": total, "messages_empty": empty}

def build_verdicts(neo, qd, empty_body, total_streamed, metrics_chunks,
                   point_count, vec_size, vec_dist,
                   all_empty_body_threads, *, embed_dim, distance_name, hard_max) -> dict[str, dict]:
    kg_msg_count, kg_msg_ids, delegate_ids, anchors = neo
    v: dict[str, dict] = {}

    # CQ1 coverage: distinct messageId == kg_message_count - empty_body(fresh stream)
    expected_cov = kg_msg_count - empty_body
    actual_cov = len(qd["msg_ids"])
    v["CQ1"] = {
        "actual": actual_cov,
        "expected": expected_cov,
        "pass": (total_streamed > 0 and kg_msg_count == total_streamed
                 and actual_cov == expected_cov),
        "detail": {"kg_message_count": kg_msg_count, "empty_body_count": empty_body,
                   "total_streamed": total_streamed},
    }

    # CQ2 fk: chunk messageId ⊆ EmailMessage.id (orphan 0)
    orphan_msg = qd["msg_ids"] - kg_msg_ids
    v["CQ2"] = {
        "actual": len(orphan_msg),
        "expected": 0,
        "pass": len(orphan_msg) == 0,
        "detail": {"orphan_sample": sorted(orphan_msg)[:5]},
    }

    # CQ3 fk: chunk senderKey ⊆ Delegate.delegateId (orphan 0)
    orphan_snd = qd["sender_keys"] - delegate_ids
    v["CQ3"] = {
        "actual": len(orphan_snd),
        "expected": 0,
        "pass": len(orphan_snd) == 0,
        "detail": {"orphan_sample": sorted(orphan_snd)[:5],
                   "distinct_sender_keys": len(qd["sender_keys"])},
    }

    # CQ4 point==chunk: Qdrant point count == 로더 ##METRICS##.chunks
    v["CQ4"] = {
        "actual": point_count,
        "expected": metrics_chunks,
        "pass": (type(metrics_chunks) is int and metrics_chunks >= 0
                 and point_count == metrics_chunks == qd["scrolled"]),
        "detail": {"scrolled": qd["scrolled"],
                   "metrics_source": "load.log ##METRICS##.chunks"
                   if metrics_chunks is not None else "load.log 미발견/미완"},
    }

    # CQ5 token-bound: max tokenCount <= hard_max
    v["CQ5"] = {
        "actual": qd["max_token"],
        "expected": f"<= {hard_max}",
        "pass": qd["max_token"] <= hard_max,
        "detail": {"hard_max": hard_max},
    }

    # CQ6 vector-config: size==선언 차원 AND distance==Cosine
    dist_ok = (vec_dist is not None) and (distance_name.casefold() == vec_dist.casefold())
    v["CQ6"] = {
        "actual": {"size": vec_size, "distance": vec_dist},
        "expected": {"size": embed_dim, "distance": distance_name},
        "pass": (vec_size == embed_dim) and dist_ok,
        "detail": {},
    }

    # CQ7 anchor-signal-inheritance (reverse-containment):
    #   각 스레드의 ANCHORS 대상 Spec.specNumber ⊆ 그 스레드 청크 payload specAnchors 합집합.
    #   ANCHORS 타깃 = spec_anchors 중 hub 매칭 토큰(E-1 로더의 targets) = payload specAnchors 원소와 동일 문자열.
    #   예외: 전-메시지-빈본문 스레드(로더가 청크 0개 산출)는 상속 vehicle 이 구조적으로 없어
    #   검사 대상에서 제외(앵커는 Neo4j 에 무손실 보존). all_empty_body_threads=threads.jsonl
    #   소스 기준(Qdrant 부재 아님=비순환). ≥1 비어있지-않은 메시지를 가진 스레드가 앵커를
    #   흘리면 union 이 그 앵커를 누락 → 여전히 위반(예외는 chunk-less 스레드에서만 발동).
    violations = []
    exempt = []
    for tk, spec_set in anchors.items():
        union = qd["thread_specs"].get(tk, set())
        if spec_set.issubset(union):
            continue
        if tk in all_empty_body_threads:
            exempt.append(tk)
            continue
        violations.append(tk)
    v["CQ7"] = {
        "actual": len(violations),
        "expected": 0,
        "pass": len(violations) == 0,
        "detail": {"anchored_threads": len(anchors),
                   "violation_sample": violations[:5],
                   "exempt_empty_body_threads": len(exempt),
                   "exempt_sample": exempt[:5]},
    }

    # CQ8 chunk-distribution (기록형, 비차단): totalChunks==1 messageId 비율
    single = sum(1 for tc in qd["msg_total_chunks"].values() if tc == 1)
    denom = len(qd["msg_total_chunks"])
    v["CQ8"] = {
        "actual": round(single / denom, 4) if denom else None,
        "expected": "기록형(비차단)",
        "pass": None,   # 비차단
        "detail": {"single_chunk_messages": single, "distinct_messages": denom},
    }
    return v
