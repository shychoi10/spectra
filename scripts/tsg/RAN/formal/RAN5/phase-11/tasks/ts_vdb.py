#!/usr/bin/env python3
"""
Phase-11 Task TS-2: TS 벡터 검색 반영. Spec §3 TS-2 구현.

멱등 전략: "교체 세대 적재 후 정리" — 파싱·청킹·임베딩을 모두 끝낸 뒤 새 포인트를
올리고, specNumber 필터 + must_not releaseAware 의 legacy(latest-only) 포인트 가운데
새 세대에 없는 것만 지운다. 파싱·청킹·임베딩 단계 실패는 기존 포인트를 보존한다.
적재·정리 단계의 여러 요청 전체는 원자적이지 않아 도중 실패하면 일부 포인트가
갱신될 수 있다. release-aware 가산 포인트는 보호
(갱신은 phase-7 05_parse_release_sections.py + 02_load_release_points.py 수동 재실행).
호출 전략: Phase-7 함수 직접 import.
선행 조건: Task TS-1 성공 완료.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN5" / "phase-11"))

from core.config_ext import Phase11Config  # noqa: E402
from core.state_ext import Phase11StateManager  # noqa: E402
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-0"))
import ts_release_slots  # noqa: E402
import time
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse


# Qdrant 한 호출을 기다리는 시간(초). 선언하지 않으면 httpx 기본값 5초가 걸린다.
# 컬렉션이 커질수록 wait=True 업서트가 느려져 5초를 넘을 수 있고, 그러면 긴 적재가
# 느린 호출 한 번의 타임아웃으로 멈춘다. 값은 phase-7 02_load_release_points.py 의
# QDRANT_TIMEOUT 과 같게 둔다.
QDRANT_TIMEOUT = 120


def _with_retry(fn, *a, **kw):
    """이 적재기의 대기 한도와 시간 함수를 공통 재시도에 전달한다."""
    from common.qdrant_retry import call_with_retry
    return call_with_retry(fn, a, kw, max_wait=QDRANT_TIMEOUT, sleep=time.sleep)



def _import_phase7_parser(config: Phase11Config):
    """Phase-7 파서 WG-aware 지연 import."""
    import importlib.util
    path = config.phase_script(7, "ts-parser", "01_parse_ts_sections.py")
    spec = importlib.util.spec_from_file_location(f"parse_ts_sections_{config.wg_name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _import_phase7_qdrant(config: Phase11Config):
    """Phase-7 Qdrant 로더 WG-aware 지연 import."""
    import importlib.util
    path = config.phase_script(7, "qdrant", "01_load_qdrant.py")
    spec = importlib.util.spec_from_file_location(f"load_qdrant_{config.wg_name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_ts_docx_parts(config: Phase11Config, spec_number: str) -> tuple[str, list[Path]] | None:
    """수집 원본에서 spec 의 가장 최신 release 와 그 본문 파트. 없으면 None.

    TS-1(`ts_kg.sync_source`)이 받은 판을 원본 `source/{spec}/{release}` 에 옮겨 둔 뒤라 여기서 읽는다.
    본문 파트를 고르는 규칙(표지 제외 · 분할 파트 전부 · 파일명 순)은 Phase-3 · Phase-7 과 같은
    `ts_release_slots` 한 자리에 있다.
    주의: 받은 판을 잠시 두는 자리(`config.get_ts_docx_dir`)를 읽지 않는다. 그 사본은 수집이 원본만
    갱신하면 옛 판으로 남고, 그 판을 isLatest 로 올리면 최신판 포인트가 옛 판으로 바뀐다. TS-1 이
    더 앞선 release 의 정정판을 옮겨 왔어도 최신 레이어는 원본의 가장 최신 release 그대로다.
    """
    from tasks.ts_kg import TS_DIR
    return ts_release_slots.latest_release(TS_DIR / config.wg_name / "source" / spec_number)


def _capture_enrichment(client, config, spec_number: str) -> dict[str, dict]:
    """삭제 전 기존 legacy 포인트의 enrichment 캡처 (sectionNumber → {key: value}).

    phase-7 qdrant/02_load_release_points.py COPY_FROM_EXISTING 패턴과 동일 —
    classType 등 entity-layer enrichment는 파서 chunk에 없으므로 기존 포인트에서 보존.
    """
    from qdrant_client.models import Filter, FieldCondition, MatchValue

    # 표 · 그림 · 부속서 표시는 파서가 청크마다 내므로 옛 포인트에서 옮기지 않는다.
    copy_keys = ["classType"]
    flt = Filter(
        must=[FieldCondition(key="specNumber", match=MatchValue(value=spec_number))],
        must_not=[FieldCondition(key="releaseAware", match=MatchValue(value=True))],
    )
    out: dict[str, dict] = {}
    offset = None
    while True:
        pts, offset = client.scroll(
            collection_name=config.ts_collection, scroll_filter=flt,
            limit=1000, offset=offset,
            with_payload=["sectionNumber"] + copy_keys, with_vectors=False)
        for p in pts:
            vals = {k: p.payload[k] for k in copy_keys if p.payload.get(k) is not None}
            if vals:
                out[p.payload.get("sectionNumber")] = vals
        if offset is None:
            break
    return out


def delete_ts_from_vdb(client, config, spec_number: str, dry_run: bool = False,
                       keep_ids: list | None = None) -> int:
    """Qdrant에서 specNumber 기준 legacy(latest-only) 포인트만 삭제. Spec §3 TS-2 멱등 전략.

    must_not releaseAware — release-aware 가산 포인트(과거 release divergent 절,
    phase-7 02_load_release_points.py 산출)는 TS-2 갱신 대상이 아니므로 보호.
    releaseAware payload가 없는 legacy 포인트만 삭제 후 재적재한다.
    keep_ids 가 주어지면 그 id(방금 올린 교체 세대)는 지우지 않는다.
    release-aware 측 갱신은 phase-7 05_parse_release_sections.py +
    qdrant/02_load_release_points.py 재실행(수동 절차, 멱등 — md5(chunkId) ID upsert).
    """
    from qdrant_client.models import (Filter, FieldCondition, MatchValue, FilterSelector,
                                      HasIdCondition)

    must_not = [FieldCondition(key="releaseAware", match=MatchValue(value=True))]
    if keep_ids:
        must_not.append(HasIdCondition(has_id=list(keep_ids)))
    legacy_filter = Filter(
        must=[FieldCondition(key="specNumber", match=MatchValue(value=spec_number))],
        must_not=must_not,
    )

    if dry_run:
        # 삭제 대상 수 조회
        result = client.count(
            collection_name=config.ts_collection,
            count_filter=legacy_filter,
        )
        return result.count

    # 삭제 대상 수 먼저 조회
    count_result = client.count(
        collection_name=config.ts_collection,
        count_filter=legacy_filter,
    )
    deleted = count_result.count

    # 삭제 실행
    client.delete(
        collection_name=config.ts_collection,
        points_selector=FilterSelector(filter=legacy_filter),
    )

    return deleted


def run_ts_vdb(
    config: Phase11Config,
    state: Phase11StateManager,
    targets: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    """Task TS-2 실행.

    Args:
        config: Phase-11 설정
        state: Phase-11 상태 관리자
        targets: 대상 TS 번호 목록 (None이면 config.ts_scope_specs 전체)
        dry_run: True이면 검증만

    Returns:
        실행 결과 메트릭 dict
    """
    specs = config.ts_scope_specs if targets is None else targets
    from common.chunk_projection import require_chunk_projection

    start_time = datetime.now(timezone.utc)

    metrics = {
        "status": "SUCCESS",
        "processed_specs": [],
        "skipped_specs": [],
        "failed_specs": [],
        "vdb_points_deleted": 0,
        "vdb_points_created": 0,
        "embedding_failures": 0,
        "start_time": start_time.isoformat(),
    }

    print(f"\n{'=' * 60}")
    print(f"Task TS-2: TS 벡터 검색 반영 ({'DRY-RUN' if dry_run else 'LIVE'})")
    print(f"  대상: {len(specs)}건 — {', '.join(specs)}")
    print(f"{'=' * 60}\n")

    if not specs:
        metrics["status"] = "NO_DATA"
        return metrics

    # Phase-7 모듈 로드 (WG-aware)
    p7_parser = _import_phase7_parser(config)
    p7_qdrant = _import_phase7_qdrant(config)

    # Qdrant 연결
    from qdrant_client import QdrantClient
    client = QdrantClient(host=config.qdrant_host, port=config.qdrant_port,
                          check_compatibility=False,
                          timeout=QDRANT_TIMEOUT,
                          )

    try:
        # 임베딩 공간은 컬렉션 선언(scripts/common/common/embedding_registry.py)이 고른다 —
        # 모델·차원·배치를 이 자리에서 넘기지 않는다. 넘기면 선언이 바뀌어도 이 파일은 옛
        # 공간을 가리킨 채 남고, 차원만 우연히 맞으면 남의 공간 벡터가 섞인다.
        p7_config = p7_qdrant.Config(
            qdrant_host=config.qdrant_host,
            qdrant_port=config.qdrant_port,
            collection_name=config.ts_collection,
        )
        embedding_client = p7_qdrant.EmbeddingClient(p7_config)

        # 컬렉션 존재 확인. 생성 차원은 임베더가 실제로 쓰는 그 공간에서 가져온다 —
        # 두 자리에 따로 적으면 어긋난 채로 적재되고, Qdrant 는 차원만 맞으면 받는다.
        collections = [c.name for c in client.get_collections().collections]
        if config.ts_collection not in collections:
            print(f"  WARNING: 컬렉션 '{config.ts_collection}' 없음 — 신규 생성 필요")
            if not dry_run:
                from qdrant_client.models import VectorParams, Distance
                client.create_collection(
                    collection_name=config.ts_collection,
                    vectors_config=VectorParams(
                        size=p7_config.embedding_dim,
                        distance=Distance.COSINE,
                    ),
                )

        for i, spec in enumerate(specs, 1):
            print(f"  [{i}/{len(specs)}] {spec}")

            # 선행 Task 확인
            if not state.is_ts_task_completed(spec, 1):
                print("    SKIP: TS-1 미완료")
                metrics["skipped_specs"].append(spec)
                continue

            # DOCX 찾기 (multipart list 전수)
            picked = find_ts_docx_parts(config, spec)
            if picked is None:
                print("    SKIP: DOCX 파일 없음")
                metrics["skipped_specs"].append(spec)
                continue

            # enrichment 캡처 (삭제 전 — phase-7 02_load_release_points.py
            # classType 만 기존 포인트에서 보존한다.
            # hasTables · hasFigures · isAnnex 는 파서가 청크마다 새로 낸다)
            enrich = _capture_enrichment(client, config, spec)

            # 기존 포인트는 교체 세대가 끝까지 만들어진 뒤에만 정리한다(아래 Phase 4).
            # 먼저 지우면 파싱 실패·임베딩 실패·빈 결과가 이 문서를 VDB 에서 통째로 또는
            # 일부만 지운 채 남기고, 재시도 때는 기존 포인트에서 옮겨 올 값도 사라진다.
            if dry_run:
                try:
                    planned = delete_ts_from_vdb(client, config, spec, dry_run=True)
                    metrics["vdb_points_deleted"] += planned
                    print(f"    교체 대상 기존 포인트: {planned} points")
                except Exception as e:
                    print(f"    ERROR: VDB 조회 실패 — {e}")
                    metrics["failed_specs"].append(spec)
                    continue
                metrics["processed_specs"].append(spec)
                continue

            # release-aware 균일 검색 계약: 컬렉션 전 포인트가 isLatest/specReleases 를 갖는다
            # (release-pinned 검색이 이 키로 거른다). release 는 TS-1 이 표지에서 판정해 원본을 옮겨 둔
            # 디렉토리 이름이고, 본문 파트도 같은 디렉토리에서 읽는다.
            spec_release, docx_parts = picked

            # Phase 2: 파싱 + 청킹 (분할 파트는 문서 하나로 함께 파싱)
            try:
                sections, _info = p7_parser.parse_ts_document(spec, docx_parts)
                from ts_source_context_publication import producer_source_context, qualify_producer_chunks
                context = producer_source_context(config.wg_name, spec, spec_release, docx_parts, PROJECT_ROOT)
                chunks_data, chunk_stats = p7_parser.generate_chunks(sections, spec, source_context=context)
                chunks_data = qualify_producer_chunks(
                    chunks_data, config.wg_name, spec, spec_release, docx_parts, PROJECT_ROOT)
                chunk_stats = dict(chunk_stats, totalChunks=len(chunks_data))
                print(f"    파싱: {len(sections)} sections → {len(chunks_data)} chunks (from {len(docx_parts)} part(s))")
            except Exception as e:
                import traceback
                print(f"    ERROR: 파싱/청킹 실패 — {e}")
                traceback.print_exc()
                metrics["failed_specs"].append(spec)
                continue

            try:
                valid_chunks = require_chunk_projection(
                    chunks_data, owner_key="specNumber", owner=spec,
                    point_id=p7_qdrant.generate_point_id, text_keys=('text', 'content'))
            except ValueError as exc:
                print(f"    ERROR: {exc} — 기존 chunks.json · 포인트 유지")
                metrics["failed_specs"].append(spec)
                continue

            # 첫 파일·포인트 갱신 전에 지난 전체 완료 표시를 내린다.
            state.reopen_ts(spec)

            # 파싱 결과 저장
            # Phase-7 01 과 같은 꼴(출처 `release` · `sourceFiles` 포함)로 같은 자리에 쓴다.
            try:
                p7_parser.save_chunks(valid_chunks, chunk_stats, spec, spec_release, docx_parts, prepared=True)
            except Exception as exc:
                print(f"    ERROR: 청크 저장 실패 — {exc} — 기존 포인트 유지")
                metrics["failed_specs"].append(spec)
                continue

            # Phase 3: 임베딩 + 적재
            try:
                # phase-7 RAN5 로더와 동일: 'text' 우선, 'content' 폴백 (통일)
                # 배치 처리
                from qdrant_client.models import PointStruct
                all_points = []
                failed_texts = 0
                batch_size = p7_config.batch_size  # 공간이 정한다(로컬 128)

                for batch_start in range(0, len(valid_chunks), batch_size):
                    batch_chunks = valid_chunks[batch_start:batch_start + batch_size]
                    batch_texts = [(c.get("text") or c.get("content", ""))
                                   for c in batch_chunks]

                    try:
                        vectors = embedding_client.embed_texts(batch_texts)
                        if vectors is None or len(vectors) != len(batch_texts):
                            received = None if vectors is None else len(vectors)
                            raise RuntimeError(
                                f"임베딩 응답 수 불일치: {received} != {len(batch_texts)}"
                            )
                    except Exception as e:
                        print(f"    WARNING: 배치 임베딩 실패 ({batch_start}~) — {e}")
                        metrics["embedding_failures"] += len(batch_texts)
                        failed_texts += len(batch_texts)
                        continue

                    points = []
                    for chunk, vector in zip(batch_chunks, vectors):
                        # chunkId 기반 point_id (Phase-7 패턴)
                        point_id = p7_qdrant.generate_point_id(chunk["chunkId"])
                        # Phase-7 RAN5 01_load_qdrant.py payload 계약과 동일해야 함
                        # (full text·tokenCount·isAnnex/hasTables/hasFigures — 검색/CQ 전제)
                        payload = {
                            "chunkId": chunk["chunkId"],
                            "sectionId": chunk["sectionId"],
                            "specNumber": chunk["specNumber"],
                            "sectionNumber": chunk["sectionNumber"],
                            "sectionTitle": chunk["sectionTitle"],
                            "level": chunk["level"],
                            "parentSectionId": chunk.get("parentSectionId", ""),
                            # 주의: isAnnex · hasTables · hasFigures 는 Phase-7 파서가 청크마다 낸다. 기본값을 두면
                            # 파서가 키를 빠뜨려도 모든 포인트가 거짓으로 조용히 실린다.
                            "isAnnex": chunk["isAnnex"],
                            "chunkIndex": chunk["chunkIndex"],
                            "totalChunks": chunk["totalChunks"],
                            "text": chunk.get("text") or chunk.get("content", ""),
                            "tokenCount": chunk.get("tokenCount", 0),
                            "hasTables": chunk["hasTables"],
                            "hasFigures": chunk["hasFigures"],
                            # release-aware 균일 검색 계약: latest 레이어 = isLatest=true
                            # + specReleases=[현 release]. 과거 release 본문-일치 정밀 그룹핑은
                            # phase-7 05_parse_release_sections + 02_load_release_points
                            # 수동 재실행 영역 (본 모듈 docstring 멱등 전략 참조).
                            "isLatest": True,
                        }
                        for key in ("sourceContext", "chunkType"):
                            if key in chunk:
                                payload[key] = chunk[key]
                        if spec_release:
                            payload["specReleases"] = [spec_release]
                        # 파서가 산출 못 한 enrichment만 기존 포인트 값으로 보존
                        for _k, _v in (enrich.get(chunk["sectionNumber"]) or {}).items():
                            if _k not in chunk:
                                payload[_k] = _v
                        points.append(PointStruct(
                            id=point_id,
                            vector=vector,
                            payload=payload,
                        ))

                    all_points.extend(points)

                if failed_texts:
                    # 교체 세대가 온전하지 않으면 기존 포인트를 건드리지 않는다.
                    raise RuntimeError(f"배치 임베딩 실패 {failed_texts}/{len(valid_chunks)} chunks"
                                       " — 기존 포인트 유지")

                # Phase 4: 교체 — 새 포인트를 먼저 올리고, 새 세대에 없는 legacy 포인트만 지운다.
                # 포인트 id 가 chunkId 의 결정적 함수라 같은 chunk 는 덮어쓰이고 사라진 chunk 만 남는다.
                for b in range(0, len(all_points), batch_size):
                    _with_retry(client.upsert, collection_name=config.ts_collection,
                                points=all_points[b:b + batch_size])
                metrics["vdb_points_created"] += len(all_points)
                print(f"    적재: {len(all_points)} points")
                deleted = delete_ts_from_vdb(client, config, spec,
                                             keep_ids=[p.id for p in all_points])
                metrics["vdb_points_deleted"] += deleted
                print(f"    정리: 새 세대에 없는 기존 포인트 {deleted} points 삭제")

            except Exception as e:
                print(f"    ERROR: 임베딩/적재 실패 — {e}")
                metrics["failed_specs"].append(spec)
                continue

            metrics["processed_specs"].append(spec)

        # 상태 기록 (per-spec 메트릭은 파이프라인 전체 합산값이므로 총합 기록)
        if not dry_run and metrics["processed_specs"]:
            # === Phase-7 보조 파이프라인 (정규 프로세스 통합) ===
            # RAN5: IE descriptions V2 (38.523-1/3, 소량)
            try:
                import subprocess as _sp
                from common.operation_targets import child_environment
                _aux = (PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "common" / "phase-7"
                        / "run_phase7_auxiliary.py")
                if not _aux.is_file():
                    raise FileNotFoundError("필수 Phase-7 보조 파이프라인이 없습니다")
                print(f"\n  Phase-7 보조 파이프라인 실행: {config.wg_name}")
                _cmd = [sys.executable, str(_aux), "--wg", config.wg_name, "--apply"]
                for _spec in metrics["processed_specs"]:
                    _cmd += ["--spec", _spec]
                _rc = _sp.run(_cmd,
                              cwd=PROJECT_ROOT, env=child_environment(config)).returncode
                metrics["auxiliary_status"] = "SUCCESS" if _rc == 0 else "PARTIAL"
            except Exception as e:
                print(f"    WARNING: 보조 파이프라인 실행 오류 — {e}")
                metrics["auxiliary_status"] = "FAILED"

            if metrics.get("auxiliary_status") not in ("PARTIAL", "FAILED"):
                for spec in metrics["processed_specs"]:
                    state.complete_ts_task(spec, 2, {
                        "embedding_model": p7_config.embedding_model,
                    })

        metrics["end_time"] = datetime.now(timezone.utc).isoformat()

        if (metrics["failed_specs"]
                or metrics.get("auxiliary_status") in ("PARTIAL", "FAILED")):
            metrics["status"] = "PARTIAL"
        # 처리한 spec 없이 실패만 있으면 부분 성공이 아니다(TS-1 과 같은 규칙).
        if metrics["failed_specs"] and not metrics["processed_specs"]:
            metrics["status"] = "FAILED"

        print(f"\n  Task TS-2 완료: {len(metrics['processed_specs'])}건 처리, "
              f"{metrics['vdb_points_created']} points 적재")
        return metrics
    finally:
        client.close()
