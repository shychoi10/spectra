#!/usr/bin/env python3
"""5 WG TS Section VectorDB chunk 품질 자동 검증 (재발 방지 게이트).

Phase-7 완료 게이트의 일부. 다음 항목 검증:
  G1. chunk 본문을 공용 토크나이저로 다시 세어 HARD_MAX와 비교 (P7-V11 정책)
  G2. HARD_MAX 초과 chunk 0건 강제
  G3. ASN.1 IE 별도 컬렉션 존재 여부 (RAN2/3/4/5)
  G4. 거대 chunk 발견 시 root cause 자동 분류 (paragraph 단일/표/Annex 본문)

PASS 기준: G1+G2 모두 PASS. G3는 옵션. G4는 정보 출력.

사용법:
    python3 validate_chunk_quality.py --wg RAN2
    python3 validate_chunk_quality.py --all
    python3 validate_chunk_quality.py --wg RAN1 --report-only  # 위반 detail 출력
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import sys
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common" / "common"))
import axis  # noqa: E402

from common.chunker import HARD_MAX_DEFAULT, validate_chunk_size, count_tokens, chunk_body, ChunkShapeError
from common.atomic_io import write_text_atomic
from common.qdrant_generation import check_scroll_progress
from common import review_artifacts

QDRANT_HOST = "localhost"
QDRANT_PORT = 6333


def repair_zero_token_counts(collection: str, *, apply: bool = False) -> dict:
    """Measure nonempty zero-count payloads; journal before metadata-only writes.

    The exact source payload is checked before and after mutation. Vectors,
    text, identifiers, and every other payload property retain their values.
    """
    from qdrant_client import QdrantClient

    client = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT, timeout=120)
    try:
        return _repair_zero_token_counts(client, collection, apply=apply)
    finally:
        client.close()


def _repair_zero_token_counts(client, collection: str, *, apply: bool) -> dict:
    """Inspect and repair using a caller-owned client."""
    from qdrant_client import models as qm

    total = client.count(collection, exact=True).count
    condition = qm.Filter(must=[qm.FieldCondition(key='tokenCount', match=qm.MatchValue(value=0))])
    offset, records, seen, offsets = None, [], set(), set()
    while True:
        points, offset = client.scroll(collection, scroll_filter=condition, offset=offset,
                                       limit=512, with_payload=True, with_vectors=False)
        for point in points:
            if point.id in seen:
                raise ValueError('Duplicate metadata repair source point')
            seen.add(point.id)
            payload = point.payload
            text = chunk_body(payload, f'{collection} point {point.id}')
            measured = count_tokens(text)
            if text.strip() and measured > 0:
                records.append(dict(id=point.id, before=payload, measuredTokenCount=measured))
        if offset is None:
            break
        if isinstance(offset, bool) or not isinstance(offset, (int, str)) or offset in offsets:
            raise ValueError('Metadata repair scroll offset is invalid or repeated')
        offsets.add(offset)
    report = dict(collection=collection, apply=apply, totalPoints=total,
                  zeroCountPointsInspected=len(seen), changes=len(records), status='planned')
    if not records:
        report['status'] = 'verified'
        return report
    ids = [row['id'] for row in records]

    def current():
        return {point.id:point.payload for point in client.retrieve(
            collection, ids=ids, with_payload=True, with_vectors=False)}

    if current() != {row['id']:row['before'] for row in records} or client.count(collection, exact=True).count != total:
        raise RuntimeError('Source generation changed before token metadata repair')
    if apply:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
        owners = [wg for wg, record in axis.WG_REGISTRY.items()
                  if record.get('qdrant_prefix') and collection.startswith(record['qdrant_prefix'] + '_')]
        if len(owners) != 1:
            raise ValueError('Token metadata journal requires one declared collection owner')
        directory = review_artifacts.review_run(PROJECT_ROOT, 'token-metadata', stamp, owners[0])
        directory.mkdir(parents=True, exist_ok=False)
        preimage = directory / 'points.json'
        value = json.dumps(records, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + '\n'
        write_text_atomic(preimage, value)
        report['preimage'] = str(preimage.relative_to(PROJECT_ROOT))
        report['preimageSha256'] = hashlib.sha256(value.encode('utf-8')).hexdigest()
        if current() != {row['id']:row['before'] for row in records} or client.count(collection, exact=True).count != total:
            raise RuntimeError('Source generation changed after token metadata preimage')
        groups = defaultdict(list)
        for row in records:
            groups[row['measuredTokenCount']].append(row['id'])
        for measured, point_ids in groups.items():
            client.set_payload(collection, payload={'tokenCount':measured}, points=point_ids, wait=True)
        expected = {row['id']:dict(row['before'], tokenCount=row['measuredTokenCount']) for row in records}
        if current() != expected or client.count(collection, exact=True).count != total:
            raise RuntimeError('Token metadata readback mismatch; retained preimage permits recovery')
        report['status'] = 'verified'
    return report


def get_collection_chunks(collection: str, limit: int = 50000) -> list[dict]:
    """전체 payload를 읽으며 조회 전후 건수와 조회 중 신원 중복을 검사한다.

    `limit`는 페이지당 최대 건수다. 빈 중간 페이지에도 다음 offset이 있으면
    계속 조회한다. 중복 신원·offset 반복·불완전 응답은 품질 판정 전에 거절한다.
    """
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError("scroll limit는 양의 정수여야 합니다")

    def exact_count() -> int:
        response = requests.post(
            f"http://{QDRANT_HOST}:{QDRANT_PORT}/collections/{collection}/points/count",
            json={"exact": True}, timeout=120,
        )
        if response.status_code != 200:
            raise RuntimeError(f"{collection} exact count 응답 {response.status_code}")
        try:
            value = response.json()
        except ValueError as exc:
            raise RuntimeError(f"{collection} exact count JSON 응답 오류") from exc
        result = value.get("result") if isinstance(value, dict) else None
        count = result.get("count") if isinstance(result, dict) else None
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise RuntimeError(f"{collection} exact count 응답 형식 오류")
        return count

    before = exact_count()
    payloads: list[dict] = []
    offset = None
    seen_ids: set[int | str] = set()
    seen_offsets: set[int | str] = set()
    while True:
        body = {"limit": limit, "with_payload": True, "with_vector": False}
        if offset is not None:
            body["offset"] = offset
        r = requests.post(
            f"http://{QDRANT_HOST}:{QDRANT_PORT}/collections/{collection}/points/scroll",
            json=body,
            timeout=120,
        )
        if r.status_code != 200:
            raise RuntimeError(f"{collection} scroll 응답 {r.status_code}")
        try:
            response = r.json()
        except ValueError as exc:
            raise RuntimeError(f"{collection} scroll JSON 응답 오류") from exc
        result = response.get("result") if isinstance(response, dict) else None
        points = result.get("points") if isinstance(result, dict) else None
        if not isinstance(points, list) or "next_page_offset" not in result:
            raise RuntimeError(f"{collection} scroll payload 응답 형식 오류")
        for point in points:
            if not isinstance(point, dict) or not isinstance(point.get("payload"), dict):
                raise RuntimeError(f"{collection} scroll payload 응답 형식 오류")
            point_id = point.get("id")
            if (isinstance(point_id, bool) or not isinstance(point_id, (int, str))
                    or (isinstance(point_id, int) and point_id < 0)
                    or (isinstance(point_id, str) and not point_id.strip())):
                raise RuntimeError(f"{collection} scroll point ID 응답 형식 오류")
            if point_id in seen_ids:
                raise RuntimeError(f"{collection} scroll point ID 중복")
            seen_ids.add(point_id)
            payloads.append(point["payload"])
        if len(payloads) > before:
            raise RuntimeError(f"{collection} scroll 건수가 사전 exact count를 초과함")
        offset = result["next_page_offset"]
        if offset is None:
            after = exact_count()
            if before != after or len(payloads) != before:
                raise RuntimeError(
                    f"{collection} 전체 조회 불완전 또는 조회 중 건수 변경: "
                    f"before={before}, read={len(payloads)}, after={after}"
                )
            return payloads
        if (isinstance(offset, bool) or not isinstance(offset, (int, str))
                or (isinstance(offset, int) and offset < 0)
                or (isinstance(offset, str) and not offset.strip())):
            raise RuntimeError(f"{collection} scroll offset 응답 형식 오류")
        try:
            check_scroll_progress(offset, seen_offsets)
        except ValueError as exc:
            raise RuntimeError(f"{collection} scroll offset 반복") from exc


def collection_exists(name: str) -> bool:
    r = requests.get(
        f"http://{QDRANT_HOST}:{QDRANT_PORT}/collections/{name}",
        timeout=10,
    )
    if r.status_code == 200:
        return True
    if r.status_code == 404:
        return False
    raise RuntimeError(f"{name} 컬렉션 조회 응답 {r.status_code}")


def classify_giant_chunk(payload: dict) -> str:
    """거대 chunk 발견 시 가능한 root cause 분류 (정보 제공용)."""
    text = payload.get("text") or ""
    if "|" in text and text.count("|") > 50:
        return "거대 표 (행 단위 split 필요)"
    if "::=" in text:
        return "ASN.1 module (별도 컬렉션 분리 필요)"
    if "Annex" in (payload.get("sectionTitle") or "") or (payload.get("sectionNumber", "") or "").startswith("A"):
        return "Annex 본문 (chunker hard_max 적용 필요)"
    return "거대 paragraph (문자 단위 split 필요)"


def validate_wg(wg: str, hard_max: int, report_only: bool) -> dict:
    """단일 WG 검증."""
    print(f"\n{'='*70}")
    print(f"  WG: {wg}")
    print(f"{'='*70}")

    built = axis.qdrant_collections(wg)
    main_col = built.get("ts_sections")
    asn1_col = built.get("ts_asn1_chunks")

    if main_col is None:
        print(f"  ❌ {wg} 에 선언된 ts_sections 컬렉션 없음")
        return {"wg": wg, "pass": False, "reason": "no_collection"}
    try:
        main_exists = collection_exists(main_col)
    except (RuntimeError, requests.RequestException) as e:
        print(f"  컬렉션을 조회하지 못함: {e}")
        return {"wg": wg, "pass": False, "reason": "collection_error"}
    if not main_exists:
        print(f"  ❌ 컬렉션 없음: {main_col}")
        return {"wg": wg, "pass": False, "reason": "no_collection"}

    try:
        payloads = get_collection_chunks(main_col)
    except (RuntimeError, requests.RequestException) as e:
        print(f"  ❌ chunk 를 읽지 못함: {e}")
        return {"wg": wg, "pass": False, "reason": "scroll_error"}
    print(f"  컬렉션 {main_col}: {len(payloads)} chunks")
    # 0건 검사는 통과가 아니다. 빈 컬렉션은 위반 0건으로 읽혀 G1+G2 가 PASS 가 된다.
    if not payloads:
        print("  ❌ 검사할 chunk 0건")
        return {"wg": wg, "pass": False, "reason": "no_chunks"}

    # G1+G2: 공용 청커가 본문에서 토큰 수를 다시 센다.
    try:
        result = validate_chunk_size(payloads, hard_max=hard_max)
    except (RuntimeError, ChunkShapeError) as e:
        print(f"  토큰 수를 재지 못함: {e}")
        return {"wg": wg, "pass": False, "reason": "token_count_error"}
    print(f"  G1 (chunk size): max={result['maxToken']} tokens, hard_max={hard_max}")
    print(f"  G2 (위반 건수): {len(result['violations'])} 건 / 목표 0")

    if result["pass"]:
        print("  ✅ G1+G2 PASS")
    else:
        print("  ❌ G1+G2 FAIL — chunker hard_max 미적용 또는 재인덱싱 미완료")

    # 위반 상세 출력
    if not result["pass"] or report_only:
        print("\n  위반 chunk 상위 10건 (root cause 분류):")
        for v in sorted(result["violations"], key=lambda x: -x["tokenCount"])[:10]:
            # 해당 chunk payload에서 거대 원인 분류
            payload = next((p for p in payloads if p.get("chunkId") == v["chunkId"]), None)
            cause = classify_giant_chunk(payload) if payload else "?"
            print(
                f"    {str(v.get('chunkId')):40s} {v['tokenCount']:>8} tok  sec={str(v.get('sectionNumber') or ''):15s} "
                f"title={(v.get('sectionTitle') or '')[:30]:30s} | {cause}"
            )

    # 조회 실패는 부재와 구별한다. G3는 선택 정보이므로 G1+G2 판정에 넣지 않는다.
    asn1_exists = False
    if asn1_col is not None:
        try:
            asn1_exists = collection_exists(asn1_col)
        except (RuntimeError, requests.RequestException) as e:
            asn1_exists = None
            print(f"\n  G3 (ASN.1 컬렉션): {asn1_col} 조회 실패 ({e})")

    # G3: ASN.1 컬렉션 존재 (RAN2/3/4/5 권장)
    if wg.upper() in ("RAN2", "RAN3", "RAN4", "RAN5"):
        if asn1_col is None:
            print(f"\n  G3 (ASN.1 컬렉션): ⚠️ {wg} 에 선언된 ts_asn1_chunks 없음 (P1.1 미적용)")
        elif asn1_exists:
            try:
                asn1_payloads = get_collection_chunks(asn1_col)
                print(f"\n  G3 (ASN.1 컬렉션): ✅ {asn1_col} 존재 ({len(asn1_payloads)} IEs)")
            except (RuntimeError, requests.RequestException) as e:
                print(f"\n  G3 (ASN.1 컬렉션): ⚠️ {asn1_col} 존재하나 읽지 못함 ({e})")
        elif asn1_exists is False:
            print(f"\n  G3 (ASN.1 컬렉션): ⚠️ {asn1_col} 선언됐으나 없음 (적재 안 됨)")

    return {
        "wg": wg,
        "pass": result["pass"],
        "violations": len(result["violations"]),
        "maxToken": result["maxToken"],
        "asn1Exists": asn1_exists,
    }


def main():
    parser = argparse.ArgumentParser()
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--wg", type=str.upper, choices=axis.wgs_of("RAN"), help="단일 WG 검증")
    scope.add_argument("--all", action="store_true", help="5 WG 모두 검증")
    parser.add_argument(
        "--hard-max",
        type=int,
        default=HARD_MAX_DEFAULT,
        help=f"HARD_MAX 토큰 (기본 {HARD_MAX_DEFAULT})",
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="검증 통과해도 위반 상세 출력 (PASS 시에는 위반 없음)",
    )
    parser.add_argument('--repair-zero-token-counts', action='store_true',
                        help='Audit nonempty tokenCount=0 in main and declared auxiliary TS collections')
    parser.add_argument('--apply', action='store_true', help='Apply journalled token metadata repairs')
    args = parser.parse_args()
    if args.apply and not args.repair_zero_token_counts:
        parser.error('--apply requires --repair-zero-token-counts')

    if args.hard_max < 1:
        parser.error("--hard-max는 양수여야 합니다")

    targets = list(axis.wgs_of("RAN")) if args.all else [args.wg]
    if args.repair_zero_token_counts:
        results = []
        for wg in targets:
            collections = axis.qdrant_collections(wg)
            for kind in ('ts_sections', 'ts_sections_p12'):
                name = collections.get(kind)
                if name and collection_exists(name):
                    results.append(repair_zero_token_counts(name, apply=args.apply))
        report = dict(observedAt=datetime.now(timezone.utc).isoformat(), workgroups=targets,
                      collections=results, applied=args.apply)
        destination = review_artifacts.review_root(PROJECT_ROOT, targets[0] if len(targets) == 1 else None) / 'token_metadata_reconciliation.json'
        write_text_atomic(destination, json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        print(json.dumps(report, ensure_ascii=False))
        return

    results = []
    for wg in targets:
        r = validate_wg(wg, args.hard_max, args.report_only)
        results.append(r)

    print(f"\n{'='*70}\n  종합 결과\n{'='*70}")
    print(f"  {'WG':6s} {'PASS':6s} {'violations':>11s} {'maxTok':>8s} {'ASN.1':>7s}")
    for r in results:
        asn1_status = "?" if "asn1Exists" in r and r["asn1Exists"] is None else ("Y" if r.get("asn1Exists") else "N")
        print(
            f"  {r['wg']:6s} {('✅' if r['pass'] else '❌'):6s} "
            f"{r.get('violations', '?'):>11} {r.get('maxToken', '?'):>8} "
            f"{asn1_status:>7s}"
        )

    all_pass = all(r["pass"] for r in results)
    print(f"\n  {'✅ 종합 PASS' if all_pass else '❌ 종합 FAIL'}")
    sys.exit(0 if all_pass else 1)


if __name__ == "__main__":
    main()
