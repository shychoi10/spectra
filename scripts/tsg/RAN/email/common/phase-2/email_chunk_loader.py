"""WG 공통 이메일 벡터 적재 엔진.

Spec: 각 WG email phase-2 설계의 입력 신원·청크·재개·세대 교체 계약.
Ontology: EmailMessage.id와 Qdrant 청크 payload의 연결.
Cycle: 입력 검사 후 임베딩·업서트·이전 청크 정리, 실패 시 미완성 세대 정리.
배경: WG별 경로·공개 API를 유지하면서 적재 알고리즘은 한 구현으로 관리한다.
사용: 각 WG의 phase-2/qdrant/01_load_email_chunks.py에서 호출한다.
LLM 호출: 로컬 임베딩만 사용하며, estimate는 모델과 DB를 열지 않는다.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class VectorSettings:
    """입력·컬렉션·배치 및 기존 WG의 환경 로딩 시점."""

    root: Path
    wg: str
    jsonl: Path
    collection: str
    batch: int
    load_environment_on_run: bool


@dataclass(frozen=True)
class VectorServices:
    """실행 WG에서 선택한 청킹·임베딩·저장 함수."""

    validate_input: Callable
    participant_key: Callable
    identity: Any
    embedding_factory: Callable
    manager_factory: Callable
    stream: Callable
    chunks: Callable
    point_id: Callable
    stored_sha: Callable
    anchor_fields: Callable
    load_environment: Callable


def generate_point_id(chunk_id: str) -> int:
    """chunkId → Qdrant point id (D phase-7 qdrant 적재기 generate_point_id 와 동일 규약)."""
    return int(hashlib.md5(chunk_id.encode()).hexdigest()[:16], 16)

def text_sha(text: str) -> str:
    """청크 본문의 SHA-256. 같은 컬렉션 설정에서 본문 변경 여부를 판정하는 데 사용한다."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def stored_text_sha(payload: dict) -> str | None:
    """저장된 점의 본문 sha. textSha256 이 없는 옛 점은 저장된 text 로 다시 잰다."""
    pl = payload or {}
    if pl.get("textSha256"):
        return pl["textSha256"]
    if isinstance(pl.get("text"), str):
        return text_sha(pl["text"])
    return None

def thread_anchor_fields(d: dict) -> tuple[list, list, list]:
    """Spec §5.2: 스레드-수준 D-앵커 → 그 스레드 모든 메시지 청크로 denormalize."""
    return (sorted(set(d.get("spec_anchors") or [])),
            sorted(set(d.get("meeting_anchors") or [])),
            sorted(set(d.get("bracket_ids") or [])))


def _first_chunked_message(path: Path, services: VectorServices):
    """적재할 청크가 있는지 확인하고 첫 결과만 보관한다. DB·임베딩은 호출하지 않는다."""
    source = services.stream(path)
    try:
        for thread in source:
            key = thread["thread_key"]
            anchors = services.anchor_fields(thread)
            for message in thread.get("messages", []) or []:
                if not message.get("body_original_len"):
                    continue
                chunks = services.chunks(key, message, anchors)
                if chunks:
                    return (key, message["msg_id"]), chunks
        return None
    finally:
        close = getattr(source, "close", None)
        if close is not None:
            close()


def load_email_chunks(settings: VectorSettings, services: VectorServices, *,
                      estimate: bool, recreate: bool, resume: bool = False,
                      prune_absent: bool = False):
    """검사·청킹·재개·세대 교체를 실행한다. 모든 WG 입력은 명시적으로 전달한다."""
    JSONL, COLLECTION, BATCH = settings.jsonl, settings.collection, settings.batch
    validate_input, participant_key = services.validate_input, services.participant_key
    message_identity = services.identity
    EmbeddingClient, QdrantManager = services.embedding_factory, services.manager_factory
    stream_threads, message_chunks = services.stream, services.chunks
    generate_point_id, stored_text_sha = services.point_id, services.stored_sha
    thread_anchor_fields = services.anchor_fields
    print("=" * 60)
    print(f"E-2 / S3: Email body chunks → Qdrant ({COLLECTION})"
          + ("  [ESTIMATE — 임베딩 미호출]" if estimate else ""))
    print("=" * 60)

    qm = ec = None
    PointStruct = None
    # 입력 검사와 임베딩 준비가 끝난 뒤 컬렉션을 조회하거나 생성한다.
    if not JSONL.is_file() or JSONL.stat().st_size == 0:
        print(f"  [ABORT] 입력 없음 또는 빈 파일: {JSONL}")
        sys.exit(1)
    validate_input(JSONL, message_identity.message_key, participant_key,
                   require_body=True, expected_wg=settings.wg)
    prepared = None
    if not estimate:
        prepared = _first_chunked_message(JSONL, services)
        if prepared is None:
            raise ValueError("이메일 입력에서 생성할 청크가 0개다. 기존 컬렉션을 변경하지 않는다")
    try:
        if not estimate:
            if settings.load_environment_on_run:
                services.load_environment(settings.root / ".env")
            from qdrant_client.http.models import PointStruct  # noqa
            ec = EmbeddingClient()
            qm = QdrantManager()
            qm.open_target(recreate=recreate)

        t0 = time.time()
        threads = messages = chunks = empty = single = tokens = points = failed = 0
        upserted: set[int] = set()
        skipped = refreshed = reembedded = 0
        stale_deleted = absent_deleted = 0
        buf_ids, buf_texts, buf_payloads = [], [], []
        # 이번 실행에서 스레드마다 만든 id 전체. 같은 부모가 입력에 두 번 나와도 앞서 만든
        # 청크를 지우지 않도록 실행 내내 누적한다. pending 은 청크를 다 만든 부모이고,
        # flush는 업서트 뒤에 해당 스레드의 이전 청크 중 이번 실행에 없는 ID를 삭제한다.
        produced: dict[str, set[int]] = {}
        pending: set[str] = set()

        # 재개 판정은 신원으로 한다. --recreate 는 새 세대를 처음부터 만들므로 건너뛸 것이 없고,
        # --estimate 는 Qdrant 를 열지 않으므로 대조할 상대가 없다.
        resume_by_identity = resume and not recreate and not estimate
        if resume_by_identity:
            print("  재개: 신원과 본문 sha 가 같은 청크는 건너뛰고, 본문이 같고 payload 만 다르면 벡터를 재사용한다")

        def flush():
            nonlocal points, failed, skipped, refreshed, reembedded, stale_deleted
            if not buf_texts and not pending:
                return
            if not estimate:
                if resume_by_identity:
                    # 세 갈래: ① 없음 또는 본문 sha 다름 → 임베딩 ② 본문 같고 payload 다름 → 저장 벡터로
                    # payload만 갱신 ③ 둘 다 같음 → 건너뜀. ②를 ③으로 보내면 meetingAnchors 같은
                    # 스레드 신호가 옛 값으로 남고, ①로 보내면 본문이 같은데도 다시 임베딩한다.
                    pids = [generate_point_id(c) for c in buf_ids]
                    present = qm.existing_payloads(pids)
                    keep, same_text = [], []
                    for i, pid in enumerate(pids):
                        old = present.get(pid)
                        if old is None:
                            keep.append(i)
                        elif stored_text_sha(old) != buf_payloads[i]["textSha256"]:
                            reembedded += 1
                            keep.append(i)
                        elif old != buf_payloads[i]:
                            same_text.append(i)
                        else:
                            skipped += 1
                    if same_text:
                        vecs = qm.vectors([pids[i] for i in same_text])
                        qm.upsert([PointStruct(id=pids[i], vector=vecs[pids[i]], payload=buf_payloads[i])
                                   for i in same_text])
                        refreshed += len(same_text)
                    buf_ids[:] = [buf_ids[i] for i in keep]
                    buf_texts[:] = [buf_texts[i] for i in keep]
                    buf_payloads[:] = [buf_payloads[i] for i in keep]
                embs = ec.embed_texts(buf_texts)
                if not (len(buf_ids) == len(buf_texts) == len(buf_payloads) == len(embs)):
                    raise RuntimeError(f"Embedding cardinality mismatch: inputs={len(buf_texts)}, vectors={len(embs)}")
                if any(emb is None for emb in embs):
                    raise RuntimeError("Embedding returned a missing vector; this batch was not written")
                pts = []
                for cid, emb, pl in zip(buf_ids, embs, buf_payloads):
                    pts.append(PointStruct(id=generate_point_id(cid), vector=emb, payload=pl))
                qm.upsert(pts)
                points += len(pts)
                upserted.update(p.id for p in pts)
                stale_deleted += qm.prune_parents("threadKey", {p: produced[p] for p in pending})
            pending.clear()
            buf_ids.clear()
            buf_texts.clear()
            buf_payloads.clear()

        seen_keys: dict[str, str] = {}      # 메시지 ID → 처음 확인한 스레드·메시지 위치(중복이면 앞 청크를 덮으므로 멈춘다)
        for d in stream_threads(JSONL):                                    # Spec §7 처리 흐름
            threads += 1
            tk = d["thread_key"]
            # 같은 부모를 다시 만나면 이 줄의 청크를 다 만들 때까지 정리 대기에서 뺀다.
            # 그 사이 버퍼가 차서 flush 가 돌면 앞 줄에서 모은 id 집합만으로 정리해,
            # 방금 올린 이 줄의 청크를 지우기 때문이다.
            pending.discard(tk)
            anchors = thread_anchor_fields(d)
            thread_ids: set[int] = set()
            for m in d.get("messages", []) or []:
                if not m.get("body_original_len"):                        # Spec §3.4: 빈 본문 skip (empty_skipped 로 로깅)
                    empty += 1
                    continue
                messages += 1
                if prepared is not None and prepared[0] == (tk, m["msg_id"]):
                    cks = prepared[1]
                    prepared = None
                else:
                    cks = message_chunks(tk, m, anchors)
                message_identity.assert_unique(
                    seen_keys, message_identity.message_key(tk, m.get("msg_id")),
                    f"thread={message_identity.thread_hash(tk)} index={m.get('index')}")
                if len(cks) == 1:
                    single += 1
                for chunk_id, ck, payload in cks:
                    thread_ids.add(generate_point_id(chunk_id))
                    tokens += payload["tokenCount"]
                    chunks += 1
                    buf_ids.append(chunk_id)
                    buf_texts.append(ck)
                    buf_payloads.append(payload)
                    if len(buf_texts) >= BATCH:
                        flush()
            # 스레드별 생성 ID를 모아 삭제된 메시지와 빈 본문으로 사라진 청크도 정리한다.
            produced.setdefault(tk, set()).update(thread_ids)
            pending.add(tk)
            if threads % 1000 == 0:
                print(f"  progress: threads={threads} msgs={messages} chunks={chunks} "
                      f"points={points} skipped={skipped} failed={failed} "
                      f"({time.time() - t0:.0f}s)")
        flush()
        # --recreate 의 전역 잔여 id 정리는 새 세대 적재가 완결된 뒤에만 수행한다.
        # 임베딩 실패 또는 적재 0 이면 최종 교체를 중단한다. in_place 의 기반영 변경은
        # 유지하며, staging 이면 미완성 임시 컬렉션을 삭제하고 실패로 끝낸다.
        replace_status = None
        if recreate and not estimate:
            if failed or not upserted:
                qm.abandon_replace()
                replace_status = "abandoned"
            else:
                replaced = qm.finish_replace(upserted)
                replace_status = f"{qm.mode}:{replaced}"
        elif prune_absent and not estimate:
            keep = set().union(*produced.values())
            if not keep:
                print("  [ABORT] 이번 실행이 만든 id 가 0 이라 --prune-absent 로 지우지 않는다")
                sys.exit(1)
            absent_deleted = qm.prune_absent(keep)

        # 생성 청크 수를 적재·payload 갱신·실패·건너뜀 건수의 합과 비교한다.
        # 본문이 없어 청크 생성 전에 제외한 메시지는 empty_skipped로 별도 집계한다.
        accounted = points + refreshed + failed + skipped
        if not estimate and accounted != chunks:
            print(f"  ⚠️ 청크 수지 불일치: 청크 {chunks} ≠ 적재 {points} + payload 갱신 {refreshed}"
                  f" + 임베딩 실패 {failed} + 이미 있음 {skipped} = {accounted}")

        dt = round(time.time() - t0, 1)
        tag = "##ESTIMATE##" if estimate else "##METRICS##"
        metrics = {
            "threads": threads,
            "messages_chunked": messages,
            "empty_skipped": empty,
            "chunks": chunks,
            "single_chunk_messages": single,
            "single_chunk_ratio": round(single / messages, 4) if messages else None,
            "total_tokens": tokens,
            "est_cost_usd": 0.0,  # 로컬 임베딩 — 토큰당 과금이 없다
            "elapsed_sec": dt,
        }
        if not estimate:
            metrics["points_upserted"] = points
            metrics["already_present_skipped"] = skipped
            metrics["payload_refreshed_vector_reused"] = refreshed
            metrics["reembedded_text_changed"] = reembedded
            metrics["embed_failed"] = failed
            metrics["chunks_accounted"] = accounted == chunks
            metrics["stale_tail_deleted"] = stale_deleted
            metrics["absent_parent_deleted"] = absent_deleted if prune_absent else None
            metrics["qdrant_points_count"] = qm.count()
            metrics["replace"] = replace_status
        print(tag)
        print(json.dumps(metrics, ensure_ascii=False, indent=2))
        if replace_status == "abandoned":
            print(f"  [ABORT] 새 세대가 완결되지 않아(적재 {points} · 임베딩 실패 {failed}) 최종 교체를 중단한다(in_place 에 이미 반영한 변경은 유지)")
            sys.exit(1)
    except BaseException:
        if qm is not None:
            try:
                qm.abandon_replace()
            except Exception as cleanup_error:
                print(f"  [WARN] 미완성 컬렉션 정리 실패: {cleanup_error}", file=sys.stderr)
        raise
    finally:
        if qm is not None:
            qm.client.close()
