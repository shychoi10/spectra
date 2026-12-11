#!/usr/bin/env python3
"""board_fetch_chunks.py — (collection, chunkId)로 검색 기록용 payload 본문 조회.

Spec: scripts/capability/answer/answer_pipeline/system_prompt.md Rule 1, §0.6

Qdrant scroll에 chunkId 정확 매칭 필터와 limit=1을 요청해 첫 항목을 선택한다.
본문은 payload의 text/content/asn1 중 첫 비어 있지 않은 문자열이며, 구조 객체는 건너뛴다.
이 함수가 본문을 절단하지는 않지만
원문 전체인지·요청 식별자와 일치하는지·주장을 지지하는지는 별도로 검사해야 한다.

의미검색 probe는 점수와 280자 text_head를 만들고 이 도구는 본문 조회를 맡는다.
CLI는 miss도 text=None인 항목으로 저장하며, 조회 오류가 없으면 miss가 있어도
종료 코드 0이다. 모든 청크 회수나 근거 검증 성공을 뜻하는 종료 코드는 아니다.
공통 JSON POST를 직접 사용하며 임베딩 레지스트리를 import하지 않는다.

사용:
    python3 board_fetch_chunks.py --spec fetch_spec.json --out chunks.json [--assets]
    # fetch_spec.json = [{"collection","chunkId"}, ...]
"""
from __future__ import annotations

__version__ = "1.0.2"

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.http_json import post_json  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
from common.payload_text import first_text_field  # noqa: E402

QDRANT = "http://localhost:6333"


def qpost(path: str, body: dict, timeout: float = 30.0) -> dict:
    return post_json(QDRANT + path, body, timeout=timeout)


def chunk_from_payload(collection: str, payload: dict) -> dict:
    """Project an observed payload without I/O, preserving full source text."""
    text = first_text_field(payload)
    return {
        "collection": collection,
        "chunkId": payload.get("chunkId"),
        "spec": payload.get("trNumber" if collection.endswith("_tr_sections") else "specNumber"),
        "section": payload.get("sectionNumber"),
        "sectionTitle": payload.get("sectionTitle"),
        "release": payload.get("release"),
        "text": text,
        "char_len": len(text),
        **{key: payload[key] for key in ("specReleases", "isLatest", "releaseAware", "sourceFile")
           if key in payload},
    }


def fetch_one(collection: str, chunk_id: str, *, include_assets: bool = False) -> dict | None:
    """첫 매칭 payload에서 본문 필드를 선택한다. 매칭 항목이 없으면 None.

    본문은 문자열 필드에서 고른다. TR 절 컬렉션의 규격 번호는 의미검색과 같이
    trNumber에서 읽고, 그 외에는 기존 specNumber를 사용한다. 판본과 원문 파일
    메타데이터는 payload에 있는 필드만 전달한다. 식별자와 원문의 완전성은
    별도로 확인하며 조회 오류는 전파한다.
    """
    body = {
        "filter": {"must": [{"key": "chunkId", "match": {"value": chunk_id}}]},
        "limit": 1,
        "with_payload": True,
    }
    r = qpost(f"/collections/{collection}/points/scroll", body)
    pts = r["result"]["points"]
    if not pts:
        return None
    pl = pts[0].get("payload", {})
    result = chunk_from_payload(collection, pl)
    if include_assets:
        from common.document_assets import resolve_document_assets
        result["document_assets"] = resolve_document_assets(PROJECT_ROOT, collection, pl)
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True, help="fetch spec JSON [{collection,chunkId}]")
    ap.add_argument("--out", required=True)
    ap.add_argument("--assets", action="store_true", help="조회한 문서의 로컬 표·그림·수식 색인과 파일 위치도 확인")
    args = ap.parse_args()
    spec = json.loads(Path(args.spec).read_text())
    out = []
    for item in spec:
        res = fetch_one(item["collection"], item["chunkId"], include_assets=args.assets)
        if res is None:
            print(f"  MISS {item['collection']} / {item['chunkId']}", file=sys.stderr)
            out.append({"collection": item["collection"], "chunkId": item["chunkId"], "text": None, "char_len": 0})
        else:
            print(f"  OK   {item['collection']} / {item['chunkId']} ({res['char_len']} chars)", file=sys.stderr)
            out.append(res)
    write_json_atomic(Path(args.out), out)
    print(f"wrote {len(out)} chunks -> {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
