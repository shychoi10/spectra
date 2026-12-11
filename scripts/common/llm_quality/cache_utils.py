#!/usr/bin/env python3
"""
캐시 유틸리티 모듈
- Dataset 해시 계산 및 검증
- 캐시/데이터셋 동기화 지원

Usage:
    from cache_utils import calculate_dataset_hash, verify_cache_hash
"""

import hashlib
import json
from pathlib import Path


def calculate_dataset_hash(dataset_path: Path | str) -> str:
    """데이터셋 파일의 해시 계산 (SHA-256, 앞 16자리).

    Args:
        dataset_path: cq_test_dataset.json 경로

    Returns:
        SHA-256 해시의 앞 16자리 문자열
    """
    dataset_path = Path(dataset_path)
    with open(dataset_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 기존 캐시 형식에 맞춰 SHA-256 해시의 앞 16자리를 식별자로 사용한다.
    full_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()
    return full_hash[:16]


def verify_cache_hash(cache_path: Path | str, dataset_path: Path | str) -> tuple[bool, str]:
    """캐시 파일의 dataset_hash가 현재 데이터셋과 일치하는지 검증.

    Args:
        cache_path: cq_cypher_results.json 경로
        dataset_path: cq_test_dataset.json 경로

    Returns:
        (일치 여부, 상태 메시지)
        - (True, "MATCH") - 해시 일치
        - (False, "MISMATCH") - 해시 불일치
        - (False, "NO_HASH") - 캐시에 해시 없음 (legacy)
        - (False, "NO_CACHE") - 캐시 파일 없음
    """
    cache_path = Path(cache_path)
    dataset_path = Path(dataset_path)

    if not cache_path.exists():
        return False, "NO_CACHE"

    with open(cache_path, 'r', encoding='utf-8') as f:
        cache = json.load(f)

    cache_hash = cache.get("metadata", {}).get("dataset_hash")

    if not cache_hash:
        return False, "NO_HASH"

    current_hash = calculate_dataset_hash(dataset_path)

    if cache_hash == current_hash:
        return True, "MATCH"
    else:
        return False, f"MISMATCH (cache: {cache_hash}, current: {current_hash})"


def get_cache_metadata_with_hash(
    dataset_path: Path | str,
    version: str = "1.0",
    total: int = 0,
    pass_count: int = 0,
    no_data: int = 0,
    fail: int = 0,
    **extra
) -> dict:
    """해시가 포함된 캐시 메타데이터 생성.

    Args:
        dataset_path: 데이터셋 경로
        version: 캐시 버전
        total: 총 CQ 수
        pass_count: PASS 수
        no_data: NO_DATA 수
        fail: FAIL 수
        **extra: 추가 메타데이터

    Returns:
        메타데이터 딕셔너리 (dataset_hash 포함)
    """
    from datetime import datetime

    reserved = {'version', 'date', 'source', 'dataset_hash', 'total', 'pass', 'no_data', 'fail'}
    if reserved.intersection(extra):
        raise ValueError('추가 메타데이터로 계산된 캐시 필드를 덮어쓸 수 없습니다')
    dataset_path = Path(dataset_path)
    dataset_hash = calculate_dataset_hash(dataset_path)

    metadata = {
        "version": version,
        "date": datetime.now().isoformat(),
        "source": str(dataset_path),
        "dataset_hash": dataset_hash,
        "total": total,
        "pass": pass_count,
        "no_data": no_data,
        "fail": fail,
        **extra
    }

    return metadata
