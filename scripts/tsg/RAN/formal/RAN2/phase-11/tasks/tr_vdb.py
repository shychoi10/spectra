#!/usr/bin/env python3
"""
Phase-11 Task TR-2: TR 벡터 검색 반영. Spec §3 TR-2 구현.

멱등 전략: "교체 세대 적재 후 정리" — 파싱·청킹·임베딩을 모두 끝낸 뒤 새 포인트를
올리고, trNumber 필터의 legacy 포인트 가운데 새 세대에 없는 것만 지운다.
파싱·청킹·임베딩 단계 실패는 기존 포인트를 보존한다. 적재·정리 단계의 여러 요청
전체는 원자적이지 않아 도중 실패하면 일부 포인트가 갱신될 수 있다.
호출 전략: Phase-9 파서 import (대상 TR만), Qdrant 적재+정리.
선행 조건: Task TR-1 성공 완료.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[7]

sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "tsg" / "RAN" / "formal" / "RAN2" / "phase-11"))

from core.config_ext import Phase11Config  # noqa: E402
from core.state_ext import Phase11StateManager, write_json_atomic  # noqa: E402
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



def _import_phase9_parser(config: Phase11Config):
    """Phase-9 파서 WG-aware 지연 import."""
    import importlib.util
    path = config.phase_script(9, "tr-parser", "01_parse_tr_chunks.py")
    spec = importlib.util.spec_from_file_location(f"parse_tr_chunks_{config.wg_name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _discover_tr_files(p9_parser, config: Phase11Config) -> dict:
    """TR-1 과 같은 입력 루트(config.tr_docx_input_dir)로 Phase-9 파일 분류를 돌린다.

    Phase-9 discover_tr_files 는 모듈 전역 INPUT_DIR(Phase-9 기본 원문 루트)만 훑는다.
    phase11.tr.docx_input_dir 로 루트를 바꾸면 대상 TR 목록과 TR-1(find_tr_docx)은
    바뀐 루트를 읽는데, 이 맵만 기본 루트를 보면 같은 TR 이 두 루트에 다 있을 때
    KG 와 VDB 가 서로 다른 원문으로 만들어진다. 기본 루트를 섞지 않는 것도 같은
    까닭이다. 모듈은 _import_phase9_parser 가 호출마다 새로 만들므로 다른 호출자에게
    새지 않는다. 루트가 없으면 대상 목록도 비므로 빈 맵을 돌려준다.
    """
    if not config.tr_docx_input_dir.exists():
        return {}
    p9_parser.INPUT_DIR = config.tr_docx_input_dir
    return p9_parser.discover_tr_files()


def _import_phase7_qdrant(config: Phase11Config):
    """Phase-7 Qdrant 로더 재사용 (EmbeddingClient, WG-aware)."""
    import importlib.util
    path = config.phase_script(7, "qdrant", "01_load_qdrant.py")
    spec = importlib.util.spec_from_file_location(f"load_qdrant_{config.wg_name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def delete_tr_from_vdb(client, config, tr_number: str, dry_run: bool = False,
                       keep_ids: list | None = None) -> int:
    """Qdrant에서 trNumber 기준 legacy(latest-only) 포인트만 삭제.

    must_not releaseAware — living TR release-aware 가산 포인트
    (tr-release-aware 확장 산출)는 TR-2 갱신 대상이 아니므로 보호.
    release-aware 측 갱신은 release 파이프라인 재실행(멱등 upsert) 수동 절차.
    keep_ids 가 주어지면 그 id(방금 올린 교체 세대)는 지우지 않는다.
    """
    from qdrant_client.models import (Filter, FieldCondition, MatchValue, FilterSelector,
                                      HasIdCondition)

    must_not = [FieldCondition(key="releaseAware", match=MatchValue(value=True))]
    if keep_ids:
        must_not.append(HasIdCondition(has_id=list(keep_ids)))
    legacy_filter = Filter(
        must=[FieldCondition(key="trNumber", match=MatchValue(value=tr_number))],
        must_not=must_not,
    )

    count_result = client.count(
        collection_name=config.tr_collection,
        count_filter=legacy_filter,
    )
    deleted = count_result.count

    if not dry_run and deleted > 0:
        client.delete(
            collection_name=config.tr_collection,
            points_selector=FilterSelector(filter=legacy_filter),
        )

    return deleted


def run_tr_vdb(
    config: Phase11Config,
    state: Phase11StateManager,
    targets: list[str] | None = None,
    dry_run: bool = False,
) -> dict:
    """Task TR-2 실행."""
    from common.chunk_projection import require_chunk_projection

    start_time = datetime.now(timezone.utc)

    # 대상 TR 결정
    if targets is not None:
        trs = targets
    else:
        # 전체: TR 입력 디렉토리에서 추출
        trs = []
        if config.tr_docx_input_dir.exists():
            for d in sorted(config.tr_docx_input_dir.iterdir()):
                if d.is_dir() and not d.name.startswith("."):
                    trs.append(d.name)

    metrics = {
        "status": "SUCCESS",
        "processed_trs": [],
        "skipped_trs": [],
        "failed_trs": [],
        "vdb_points_deleted": 0,
        "vdb_points_created": 0,
        "embedding_failures": 0,
        "start_time": start_time.isoformat(),
    }

    print(f"\n{'=' * 60}")
    print(f"Task TR-2: TR 벡터 검색 반영 ({'DRY-RUN' if dry_run else 'LIVE'})")
    print(f"  대상: {len(trs)}건")
    print(f"{'=' * 60}\n")

    if not trs:
        metrics["status"] = "NO_DATA"
        return metrics

    # Phase-9 모듈 로드 (WG-aware)
    p9_parser = _import_phase9_parser(config)
    p7_qdrant = _import_phase7_qdrant(config)
    PARSED_OUTPUT_DIR = config.parsed_dir("tr_vdb")

    # phase-9와 동일한 파일 분류 및 release/status 메타데이터 로드
    # — 원본 적재와 동일 계약 보장.
    tr_files_map = _discover_tr_files(p9_parser, config)
    tr_release_meta = p9_parser.load_tr_metadata()

    # 단독 TR-2 재개에서는 TR-1 완료 표시와 현재 메타데이터가 다를 수 있다.
    # 실제 적재 대상의 키를 모두 확인한 뒤 파싱·파일·포인트 갱신을 시작한다.
    if not dry_run:
        missing_metadata = [tr for tr in trs
                            if state.is_tr_task_completed(tr, 1) and tr not in tr_release_meta]
        if missing_metadata:
            metrics["status"] = "FAILED"
            metrics["failed_trs"] = missing_metadata
            metrics["reason"] = ("선택한 TR의 Phase-5 메타데이터가 없습니다: "
                                 + ", ".join(missing_metadata) + ". 기존 출력을 보존합니다.")
            print(f"  ERROR: {metrics['reason']}")
            return metrics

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
            collection_name=config.tr_collection,
        )
        # 조회 모드는 포인트 수만 읽는다. 가중치는 실제 적재 경로에서 연다.
        embedding_client = None if dry_run else p7_qdrant.EmbeddingClient(p7_config)

        # 컬렉션 존재 확인. 생성 차원은 임베더가 실제로 쓰는 그 공간에서 가져온다 —
        # 두 자리에 따로 적으면 어긋난 채로 적재되고, Qdrant 는 차원만 맞으면 받는다.
        collections = [c.name for c in client.get_collections().collections]
        if config.tr_collection not in collections:
            print(f"  WARNING: 컬렉션 '{config.tr_collection}' 없음 — 신규 생성")
            if not dry_run:
                from qdrant_client.models import VectorParams, Distance
                client.create_collection(
                    collection_name=config.tr_collection,
                    vectors_config=VectorParams(
                        size=p7_config.embedding_dim,
                        distance=Distance.COSINE,
                    ),
                )

        for i, tr in enumerate(trs, 1):
            print(f"  [{i}/{len(trs)}] {tr}")

            # 선행 Task 확인
            if not state.is_tr_task_completed(tr, 1):
                print("    SKIP: TR-1 미완료")
                metrics["skipped_trs"].append(tr)
                continue

            # 기존 포인트는 교체 세대가 끝까지 만들어진 뒤에만 정리한다(아래 Phase 4).
            # 먼저 지우면 DOCX 부재·파싱 실패·임베딩 실패·빈 결과가 이 문서를 VDB 에서
            # 통째로 또는 일부만 지운 채 남긴다.
            if dry_run:
                try:
                    planned = delete_tr_from_vdb(client, config, tr, dry_run=True)
                    metrics["vdb_points_deleted"] += planned
                    print(f"    교체 대상 기존 포인트: {planned} points")
                except Exception as e:
                    print(f"    ERROR: VDB 조회 실패 — {e}")
                    metrics["failed_trs"].append(tr)
                    continue
                metrics["processed_trs"].append(tr)
                continue

            # Phase 2: 파싱 + 청킹 (Phase-9 generate_chunks 사용)
            try:
                docx_path_main = tr_files_map.get(tr)
                if docx_path_main:
                    # RAN2 discover_tr_files는 {trNumber: Path} (단일 DOCX)
                    sections = p9_parser.parse_tr_for_vectordb(tr, docx_path_main)
                else:
                    # 메타데이터 없으면 단일 파일 파싱
                    # ZIP에 cover page 등 비본문 .docx가 섞이므로 TR-1과 동일한
                    # spec 번호 매칭 선택을 사용 (iterdir 임의 순서 금지).
                    from tasks.tr_kg import find_tr_docx
                    docx_path = find_tr_docx(config, tr)
                    if docx_path is None:
                        print("    SKIP: DOCX 파일 없음")
                        metrics["skipped_trs"].append(tr)
                        continue
                    sections = p9_parser.parse_tr_for_vectordb(tr, docx_path)

                # Phase-9 generate_chunks로 chunkId 포함 dict 생성
                meta = tr_release_meta.get(tr, {})
                chunks_data, chunk_stats = p9_parser.generate_chunks(
                    sections, tr,
                    release=meta.get("release", ""), status=meta.get("status", ""))
                print(f"    파싱: {len(sections)} sections → {len(chunks_data)} chunks")
            except Exception as e:
                print(f"    ERROR: 파싱/청킹 실패 — {e}")
                metrics["failed_trs"].append(tr)
                continue

            try:
                valid_chunks = require_chunk_projection(
                    chunks_data, owner_key="trNumber", owner=tr,
                    point_id=p7_qdrant.generate_point_id)
            except ValueError as exc:
                print(f"    ERROR: {exc} — 기존 chunks.json · 포인트 유지")
                metrics["failed_trs"].append(tr)
                continue

            # 첫 파일·포인트 갱신 전에 지난 전체 완료 표시를 내린다.
            state.reopen_tr(tr)

            # 파싱 결과 저장
            output_dir = PARSED_OUTPUT_DIR / tr
            output_dir.mkdir(parents=True, exist_ok=True)
            write_json_atomic(output_dir / "chunks.json", chunks_data)

            # Phase 3: 임베딩 + 적재
            try:
                from qdrant_client.models import PointStruct
                all_points = []
                failed_texts = 0
                batch_size = p7_config.batch_size  # 공간이 정한다(로컬 128)

                for batch_start in range(0, len(valid_chunks), batch_size):
                    batch_chunks = valid_chunks[batch_start:batch_start + batch_size]
                    batch_texts = [c["text"] for c in batch_chunks]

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
                        # chunkId 기반 point_id (Phase-9 패턴)
                        point_id = p7_qdrant.generate_point_id(chunk["chunkId"])
                        # Phase-9 01_load_qdrant.py payload 스키마와 동일해야 함
                        # (키 이름·full text — 검색/CQ가 이 계약을 전제)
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
                            "chunkIndex": chunk.get("chunkIndex", 1),
                            "totalChunks": chunk.get("totalChunks", 1),
                            "text": chunk["text"],
                            "tokenCount": chunk.get("tokenCount", 0),
                            # release-aware 균일 검색 계약 (tr-release-aware 마이그레이션과 동일):
                            # latest 레이어 = isLatest=true + specReleases=[현 release].
                            # 과거 release 정밀 그룹핑은 phase-9 tr-parser/02 + qdrant/02
                            # 수동 재실행 영역.
                            "isLatest": True,
                        }
                        if chunk.get("release"):
                            payload["specReleases"] = [chunk["release"]]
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
                    _with_retry(client.upsert, collection_name=config.tr_collection,
                                points=all_points[b:b + batch_size])
                metrics["vdb_points_created"] += len(all_points)
                print(f"    적재: {len(all_points)} points")
                deleted = delete_tr_from_vdb(client, config, tr,
                                             keep_ids=[p.id for p in all_points])
                metrics["vdb_points_deleted"] += deleted
                print(f"    정리: 새 세대에 없는 기존 포인트 {deleted} points 삭제")

            except Exception as e:
                print(f"    ERROR: 임베딩/적재 실패 — {e}")
                metrics["failed_trs"].append(tr)
                continue

            metrics["processed_trs"].append(tr)

        # 상태 기록
        if not dry_run:
            for tr in metrics["processed_trs"]:
                state.complete_tr_task(tr, 2, {
                    "embedding_model": p7_config.embedding_model,
                })

        metrics["end_time"] = datetime.now(timezone.utc).isoformat()

        if metrics["failed_trs"]:
            metrics["status"] = "PARTIAL"
        # 처리한 TR 없이 실패만 있으면 부분 성공이 아니다(TR-1 과 같은 규칙).
        if metrics["failed_trs"] and not metrics["processed_trs"]:
            metrics["status"] = "FAILED"

        print(f"\n  Task TR-2 완료: {len(metrics['processed_trs'])}건 처리, "
              f"{metrics['vdb_points_created']} points 적재")
        return metrics
    finally:
        client.close()
