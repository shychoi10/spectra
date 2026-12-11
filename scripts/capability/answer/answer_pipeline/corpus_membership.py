#!/usr/bin/env python3
"""corpus_membership.py — 설정 범위에서 spec 식별자·디렉토리를 조회하고 receipt 출력.

Spec: scripts/capability/answer/answer_pipeline/system_prompt.md §0.5
      (부정/부재 주장은 확인 근거 동반 의무 — 추측 단정 금지)

CLI는 Qdrant 컬렉션 목록을 조회한 뒤 specNumber/trNumber 필드에 정확 매칭 필터를
적용한다. 필드별 최대 1건을 조회하고 첫 적중에서 멈춘다. 적중 없이 어느 필드라도
조회가 실패하면 부재를 판정하지 않는다. membership의 collections 인자는 호출자가
준 목록이므로 CLI 밖에서는 전체 컬렉션 목록이라는 보장이 없다.

디스크 검사는 DISK_ROOTS의 RAN TS/TR에 한정해 {WG}/{source,derived}/{spec}
디렉토리 존재를 확인한다. 디렉토리 존재는 Qdrant 적재나 검색 가능성을 증명하지
않는다. IN/OUT은 이 조회 범위의 결과이며, 더 넓은 코퍼스나 문서 내용의 부재를
인증하지 않는다. 기존 receipt 키와 method 문자열은 호환을 위해 유지한다.

사용:
    python3 corpus_membership.py 37.355 23.032 36.509
    python3 corpus_membership.py 38.331 --out receipt.json
모델 호출: 없음 (로컬 Qdrant HTTP 조회 + 파일시스템).

## Changelog
- 1.0.2: JSON POST를 공통 전송 함수에 위임하고 기존 60초 시간 제한을 유지한다.
- 1.0.1: 적중 없는 불완전한 필드 조회는 오류로 전파하고 CLI receipt 발급을 보류한다.
"""
from __future__ import annotations

__version__ = "1.0.2"

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))
from common.http_json import post_json  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

QDRANT = "http://localhost:6333"
# 조회할 spec 식별 payload 필드 (실제 스키마·전체 코퍼스 범위 보장은 별도).
SPEC_FIELDS = ("specNumber", "trNumber")
DISK_ROOTS = ("data/corpus/tsg/RAN/formal/TS", "data/corpus/tsg/RAN/formal/TR")
SLOTS = ("source", "derived")


def _spec_key(spec: str) -> str:
    """조회 키를 하나의 디렉토리 이름으로 유지한다."""
    if not isinstance(spec, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", spec) is None:
        raise ValueError("spec 식별자는 문자·숫자로 시작하는 한 이름으로 지정하세요 (예: 38.331)")
    return spec


def _qget(path: str) -> dict:
    with urllib.request.urlopen(QDRANT + path, timeout=20) as r:
        return json.loads(r.read().decode())


def _qpost(path: str, body: dict) -> dict:
    return post_json(QDRANT + path, body, timeout=60)


def list_collections() -> list[str]:
    return sorted(c["name"] for c in _qget("/collections")["result"]["collections"])


def collection_hits(collection: str, spec: str) -> dict | None:
    """첫 정확 매칭 적중을 반환한다. 오류 뒤 다른 필드의 적중도 존재 근거다.

    적중이 없고 모든 필드 조회가 성공했을 때만 None을 반환한다. 조회 오류가
    하나라도 남으면 RuntimeError를 전파해 확인 실패와 부재를 구분한다.
    """
    errors: list[tuple[str, Exception]] = []
    for field in SPEC_FIELDS:
        try:
            r = _qpost(f"/collections/{collection}/points/scroll", {
                "filter": {"must": [{"key": field, "match": {"value": spec}}]},
                "limit": 1, "with_payload": ["chunkId", field]})
            pts = r["result"]["points"]
            if not isinstance(pts, list):
                raise TypeError("Invalid points response")
            if pts:
                return {"collection": collection, "field": field,
                        "sample_chunkId": pts[0]["payload"].get("chunkId")}
        except Exception as error:
            errors.append((field, error))
    if errors:
        fields = ", ".join(field for field, _ in errors)
        raise RuntimeError(
            f"Incomplete spec lookup for {spec!r} in {collection!r}: {fields}") from errors[0][1]
    return None


def disk_dirs(spec: str) -> list[str]:
    """설정된 RAN TS/TR 루트의 디렉토리명 정확 매칭만 확인한다.

    `{doctype}/{WG}/{slot}/{spec}` 중 source/derived 디렉토리 존재를 반환한다.
    파일 내용·완전성·Qdrant 적재 여부는 검사하지 않는다.
    """
    spec = _spec_key(spec)
    found = []
    for root in DISK_ROOTS:
        base = PROJECT_ROOT / root
        if not base.is_dir():
            continue
        for wg in base.iterdir():
            if not wg.is_dir():
                continue
            for slot in SLOTS:
                if (wg / slot / spec).is_dir():
                    found.append(f"{root}/{wg.name}/{slot}/{spec}")
    return sorted(found)


def membership(spec: str, collections: list[str]) -> dict:
    """호출자가 준 컬렉션과 설정된 디스크 루트에서 조회한다. 조회 오류는 전파한다."""
    spec = _spec_key(spec)
    qdrant = [h for h in (collection_hits(c, spec) for c in collections) if h]
    disk = disk_dirs(spec)
    return {
        "spec": spec,
        "verdict": "IN" if (qdrant or disk) else "OUT",
        "qdrant_hits": qdrant,
        "disk_dirs": disk,
        "collections_searched": len(collections),
        "method": "exhaustive exact-match over all Qdrant collections "
                  f"(fields={list(SPEC_FIELDS)}) + corpus TS/TR dir exact-match",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="설정 범위의 spec 존재 조회 + receipt")
    ap.add_argument("specs", nargs="+", help="spec 번호 (예: 37.355 23.032)")
    ap.add_argument("--out", help="receipt JSON 출력 파일 (생략 시 stdout)")
    args = ap.parse_args()
    try:
        for spec in args.specs:
            _spec_key(spec)
    except ValueError as exc:
        ap.error(str(exc))
    try:
        collections = list_collections()
    except Exception as e:
        print(f"ERROR: Qdrant 접속 실패 ({e}) — 전수 검사 불가, 판정 보류", file=sys.stderr)
        return 1
    try:
        receipt = {
            "tool": "corpus_membership.py",
            "collections": collections,
            "results": [membership(s, collections) for s in args.specs],
        }
    except RuntimeError as e:
        print(f"ERROR: corpus membership lookup incomplete ({e}) — 판정 보류", file=sys.stderr)
        return 1
    text = json.dumps(receipt, ensure_ascii=False, indent=2)
    if args.out:
        write_json_atomic(Path(args.out), receipt)
        for r in receipt["results"]:
            print(f"{r['spec']}: {r['verdict']} "
                  f"(qdrant {len(r['qdrant_hits'])} colls, disk {len(r['disk_dirs'])})",
                  file=sys.stderr)
        print(f"receipt -> {args.out}", file=sys.stderr)
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
