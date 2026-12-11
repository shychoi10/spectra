#!/usr/bin/env python3
"""현재 컬렉션이 선언에 포함되어 있고 그 차원이 선언된 인코더의 차원과 같은지 검사한다.

`scripts/common/common/embedding_registry.py` 에 컬렉션별 인코더가 선언된다.
조회한 컬렉션 이름이 선언에 없으면 설정 요청이나 차원 판정 전에 실패한다.
선언된 컬렉션 가운데 단일 벡터 설정만 차원을 대조하며, 이름 붙은 다중 벡터의
차원은 대상 밖이다. 차원 일치는 실제 적재 모델이나 벡터 공간의 동일성 증명이 아니다.

Qdrant에 연결할 수 없거나 컬렉션이 없으면 검사를 수행하지 않았음을 표시하고 통과한다.
선언은 모두 있지만 대조할 단일 벡터가 없을 때도 SKIP으로 표시한다.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts" / "common"))

from common.embedding_registry import COLLECTION_ENCODER, encoder_for
from common.service_endpoints import QDRANT_URL

DEFAULT_QDRANT = QDRANT_URL


def _get(base: str, path: str, timeout: float = 15.0) -> dict:
    with urllib.request.urlopen(base + path, timeout=timeout) as r:
        return json.loads(r.read().decode())


def _declared_dim(cfg: dict) -> int | None:
    """컬렉션 설정에서 단일 벡터의 차원을 꺼낸다(이름 붙은 다중 벡터는 대상 밖)."""
    if (not isinstance(cfg, dict) or not isinstance(cfg.get("config"), dict)
            or not isinstance(cfg["config"].get("params"), dict)
            or "vectors" not in cfg["config"]["params"]):
        raise ValueError("컬렉션 응답에 config.params.vectors 선언이 필요하다")
    vectors = cfg["config"]["params"]["vectors"]
    if vectors is not None and not isinstance(vectors, dict):
        raise ValueError("vectors는 단일·이름별 설정 객체 또는 null이어야 한다")
    if isinstance(vectors, dict) and "size" in vectors:
        size = vectors["size"]
        # Qdrant VectorParams.size is a nonzero uint64; bool is not a JSON integer.
        if type(size) is not int or not 0 < size < 2**64:
            raise ValueError("size는 1 이상 uint64 범위의 정수여야 한다")
        return size
    return None


def _main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--qdrant", default=DEFAULT_QDRANT)
    args = ap.parse_args()

    try:
        listing = _get(args.qdrant, "/collections")
    except (urllib.error.URLError, OSError) as e:
        print(f"[SKIP] Qdrant에 연결할 수 없어 검사를 수행하지 않았다: {e}")
        return 0

    if (not isinstance(listing, dict) or not isinstance(listing.get("result"), dict)
            or not isinstance(listing["result"].get("collections"), list)):
        raise ValueError("컬렉션 목록 응답에는 result.collections 배열이 필요하다")
    names, seen = [], set()
    for collection in listing["result"]["collections"]:
        name = collection.get("name") if isinstance(collection, dict) else None
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError("컬렉션 이름은 비어 있지 않은 고유 문자열이어야 한다")
        names.append(name)
        seen.add(name)
    names.sort()
    if not names:
        print("[SKIP] 컬렉션이 0개이므로 검사를 수행하지 않았다.")
        return 0

    mismatches: list[str] = []
    unnamed: list[str] = []
    checked = 0

    for name in names:
        if name not in COLLECTION_ENCODER:
            mismatches.append(f"{name}: 선언 없음")
            continue
        try:
            response = _get(args.qdrant, f"/collections/{name}")
            if not isinstance(response, dict) or "result" not in response:
                raise ValueError(f"{name}: 컬렉션 설정 응답에 result가 필요하다")
            info = response["result"]
        except (urllib.error.URLError, OSError) as e:
            mismatches.append(f"{name}: 설정을 읽지 못했다 ({e})")
            continue

        try:
            actual = _declared_dim(info)
        except ValueError as e:
            mismatches.append(f"{name}: 단일 벡터 차원 형식 오류 ({e})")
            continue
        if actual is None:
            unnamed.append(name)
            continue

        checked += 1
        enc = encoder_for(name)
        if actual != enc.dim:
            mismatches.append(
                f"{name}: 실제 {actual} 차원 vs 선언 {enc.dim} 차원 [{enc.key}]"
            )

    print(f"대조한 컬렉션: {checked}개 (단일 벡터 아님 {len(unnamed)}개는 대상 밖)")
    if unnamed:
        print("  대상 밖: " + ", ".join(unnamed))

    if mismatches:
        print(f"\n❌ 선언과 어긋난 컬렉션 {len(mismatches)}개:")
        for m in mismatches:
            print(f"  - {m}")
        print(
            "\n수정 방법: 해당 컬렉션의 실제 생성 모델을 확인하고 "
            "scripts/common/common/embedding_registry.py의 COLLECTION_ENCODER에 기록한다. "
            "로컬 임베딩 공간이 아니면 선언에 추가하지 말고 로컬 모델로 다시 생성한다. "
            "차원만 맞추도록 선언을 변경하면 벡터 공간이 다른 상태에서도 검사를 통과한다."
        )
        return 1

    if checked == 0:
        print("[SKIP] 선언은 확인했지만 대조할 단일 벡터 컬렉션이 없다.")
        return 0
    print("✅ 대조한 단일 벡터 컬렉션은 선언 차원과 일치한다 (실제 적재 모델은 대조하지 않았다).")
    return 0


def main() -> int:
    try:
        return _main()
    except ValueError as exc:
        print(f"[FAIL] Qdrant 선언 응답 형식 오류: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
