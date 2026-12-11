#!/usr/bin/env python3
"""curated_vocabulary.py — 직접 관리하는 도메인 설정을 추출 사전과 별도로 읽는다.

Spec: docs/tsg/RAN/domain-vocab/domain_mapping_spec.md §5.
Ontology: 기존 domain_synonyms.json 의 synonyms/spec_mappings/work_item_mappings 형식.
수집한 원문에서 Section·CR·TR을 추출한 뒤 직접 관리하는 설정과 병합한다.
배경: 기존 코퍼스에서 확장한 용어·절 목록은 새 설치의 입력으로 사용하지 않는다.
사용: 04 병합과 05 검증에서 load_curated(wg)를 호출한다.
LLM 호출: 없음.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
sys.path.insert(0, str(PROJECT_ROOT / "scripts/common/common"))
import axis  # noqa: E402
from atomic_io import write_json_atomic  # noqa: E402


def read_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        data = json.load(stream)
    if not isinstance(data, dict):
        raise ValueError(f"JSON 객체 필요: {path}")
    return data


def union(left: list, right: list) -> list:
    result = deepcopy(left)
    for item in right:
        if item not in result:
            result.append(deepcopy(item))
    return result


def load_curated(wg: str) -> dict:
    """명시한 공통 그룹과 WG별 설정을 읽는다. 이전 추출 결과는 사용하지 않는다."""
    wg = wg.upper()
    if wg not in {f"RAN{i}" for i in range(1, 6)}:
        raise ValueError(f"지원하지 않는 WG: {wg}")
    global_path = PROJECT_ROOT / "ontology/config/domain_synonyms_base.json"
    local_path = axis.tree_path("ontology_config", wg=wg) / "domain_synonyms_base.json"
    keyword_path = local_path.with_name("domain_keywords.json")
    base, local, keywords = read_json(global_path), read_json(local_path), read_json(keyword_path)
    if local.get("metadata", {}).get("source_boundary") != "curated-v1":
        raise ValueError(f"수동 설정 경계가 선언되지 않음: {local_path}")
    groups = local["metadata"]["global_groups"]
    if not isinstance(groups, list) or not groups or len(set(groups)) != len(groups):
        raise ValueError(f"global_groups 는 중복 없는 비어 있지 않은 목록이어야 함: {local_path}")
    synonyms = {group: deepcopy(base["synonyms"][group]) for group in groups}
    for group, info in local["synonyms"].items():
        evidence = local.get("metadata", {}).get("provenance", {}).get("groups", {}).get(group, {})
        if evidence.get("kind") == "authored-body-alias":
            entry = json.dumps(info, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            if hashlib.sha256(entry).hexdigest() != evidence.get("entry_sha256"):
                raise ValueError(f"수동 설정과 원문 근거 해시 불일치: {wg}/{group}")
        result = synonyms.setdefault(group, {})
        for key, value in info.items():
            result[key] = union(result.get(key, []), value) if key in {"ts_terms", "related_sections"} else deepcopy(value)
        result.setdefault("related_sections", [])
    for group, result in synonyms.items():
        for key in ("section_domain_keywords", "text_domain_keywords", "new_domain_keywords"):
            values = keywords.get(key, {}).get(group, [])
            if isinstance(values, dict):
                values = values.get("keywords", [])
            if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                raise ValueError(f"선언형 용어는 문자열 목록이어야 함: {wg}/{key}/{group}")
            result["ts_terms"] = union(result.get("ts_terms", []), values)
        if not result.get("description") or not result.get("ts_terms"):
            raise ValueError(f"수동 도메인 설명·용어 필요: {wg}/{group}")
    return {
        **{key: deepcopy(value) for key, value in local.items() if key not in {"metadata", "synonyms"}},
        "metadata": {"version": "1.0.0", "wg": wg, "source_boundary": "curated-v1",
                     "curated_sources": [{"path": str(path.relative_to(PROJECT_ROOT)),
                                          "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                                         for path in (global_path, local_path, keyword_path)]},
        "synonyms": synonyms,
    }


def write_json(path: Path, data: dict) -> None:
    """JSON 직렬화와 임시 저장을 마친 뒤 파일을 교체하고 기존 권한을 보존한다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(path, data)
