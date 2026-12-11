#!/usr/bin/env python3
"""planning_common.py — feature-planning 파이프라인 공용 기반 (경로·SoT 로더·Qdrant/Neo4j 접근).

Spec: docs/capability/feature-planning/steps/layer_axis_map.yaml (코드가 읽는 기준 파일)
      docs/capability/feature-planning/README.md §3 (corpus 안/밖 경계)
Ontology: n/a (retrieval 도구)

SoT 분업:
  - spec → 컬렉션 이름 해석은 전부 spec_registry.collection_for_spec() 위임. 이 모듈은
    컬렉션 이름 리터럴을 만들지 않는다(R52 계약).
  - 축 정의·본문 키·census 규약·WI 매칭 규약은 layer_axis_map.yaml 에서만 읽는다.
    feature 이름·spec 번호 리터럴을 코드에 박지 않는다(teaching-to-the-test 금지).

LLM 호출: 없음. 의미검색은 board_semantic_probe.embed의 로컬 임베딩을 재사용한다.

## Changelog
- 초판: 축 지도 로더, 컬렉션 계약 해석기, 단일토큰 AND 어휘 필터, census 카운터,
  의미검색 probe, Neo4j 세션 팩토리.
- 1.1.0: 축 지도 스키마 2 — 절차 순서 근거 축 선언(`procedure_order`)이 들어오면서
  필수 최상위 키에 `exchange_means`·`procedure_order` 를 넣었다. 두 키는 이미
  소비되고 있었는데 검증에서 빠져 있어, 누락 시 조용히 빈 결과로 흘렀다.
- 1.2.0: 부재를 근거로 쓰는 조회를 위한 전량 순회(`qscroll_all`). 표본 상한을 둔 순회는
  "상한 안에서 못 찾음" 을 내놓는데, 그것은 "corpus 에 없음" 과 구분되지 않는다.
- 1.3.0: 회수 기록 경로를 읽기용(`log_dir_ro`)과 쓰기용(`log_dir`)으로 갈랐다. 검사가 부재를
  확인하러 와서 빈 디렉토리를 만들면, 다음 검사에게는 "없다" 가 "있는데 비었다" 로 보인다.
  두 상태의 조치가 다르다 — 회수를 돌린다 / 회수가 0건이었다.
- 1.4.0: `case_dir_resolution`이 경로와 해석 방법을 함께 반환한다. 선언을 찾지 못해
  `cases/<case_id>/`로 폴백한 경우에도 호출자가 이 상태를 기록할 수 있다.
- 1.5.0: 혼합 적재 컬렉션의 산문 키를 점마다 고른다. 어휘 검색은 실제 문자열 필드별
  토큰 AND를 OR로 묶어 최신층·과거 release 층을 함께 찾으며 같은 점은 한 번만 센다.
  한 점의 산문 후보가 서로 다르면 임의 선택하지 않고 중단한다.
"""
from __future__ import annotations

__version__ = "1.5.0"

import hashlib
import json
import os
import re
import sys
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import yaml

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
ANSWER_PIPELINE = PROJECT_ROOT / "scripts/capability/answer/answer_pipeline"
AXIS_MAP_PATH = PROJECT_ROOT / "docs/capability/feature-planning/steps/layer_axis_map.yaml"
# 검색 기록과 본문에 표시할 축 지도 경로를 실제 입력 경로에서 구한다.
AXIS_MAP_REL = AXIS_MAP_PATH.relative_to(PROJECT_ROOT).as_posix()

# answer_pipeline 은 패키지가 아니라 평면 스크립트 묶음이므로 sys.path 삽입 후 flat import.
if str(ANSWER_PIPELINE) not in sys.path:
    sys.path.insert(0, str(ANSWER_PIPELINE))

import spec_registry  # noqa: E402
from board_semantic_probe import (  # noqa: E402
    QDRANT,
    embed,
    load_env,
    qpost,
)

# 저장소 루트의 `.env`를 읽는 공통 자격증명 로더를 사용한다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_text_atomic  # noqa: E402
# 컬렉션별 임베딩 공간의 선언을 레지스트리에서 직접 읽는다. 모델 가중치는 로드하지 않는다.
from common.embedding_registry import encoder_for  # noqa: E402

# WG별 Neo4j 포트는 공통 axis 레지스트리에서 조회한다.
NEO4J_AUTH = credentials.neo4j_auth()


# ---------------------------------------------------------------------------
# 축 지도 SoT
# ---------------------------------------------------------------------------

_REQUIRED_TOP_KEYS = ("schema_version", "axes", "exchange_means", "procedure_order",
                      "collection_contracts", "census", "anchor_identifier_kinds",
                      "wi_matching", "retrieval", "table_rendering")
_SUPPORTED_SCHEMA_VERSION = 2

# 선언 목록을 사전으로 변환할 때 사용할 식별자 필드다. 중복 식별자는 사전에서 앞선 값을
# 덮어쓰므로 변환 전에 거절한다. 각 값은 (목록을 포함한 하위 키 또는 None, 식별자 필드)다.
# 목록이 하위 키에 있는 블록도 같은 중복 검사를 받도록 해당 키를 명시한다.
_IDENTITY_KEYS = {"axes": (None, "id"), "exchange_means": (None, "id"),
                  "normative_actors": ("actors", "surface"),
                  "anchor_identifier_kinds": (None, "id")}


def validate_axis_map(doc: dict) -> dict:
    """축 지도 최소 스키마 검증. 파일 읽기와 분리해 두어야 변이 입력으로 검증 자체를 확인할 수 있다."""
    if not isinstance(doc, dict):
        raise ValueError(f"{AXIS_MAP_PATH} 최상위 값은 객체여야 합니다")
    missing = [k for k in _REQUIRED_TOP_KEYS if k not in doc]
    if missing:
        raise ValueError(f"{AXIS_MAP_PATH} 최상위 키 누락: {missing}")
    if type(doc["schema_version"]) is not int or doc["schema_version"] != _SUPPORTED_SCHEMA_VERSION:
        raise ValueError(
            f"{AXIS_MAP_PATH} schema_version={doc['schema_version']} "
            f"(이 파이프라인 지원 = {_SUPPORTED_SCHEMA_VERSION})"
        )
    if not isinstance(doc["axes"], list) or not doc["axes"]:
        raise ValueError(f"{AXIS_MAP_PATH} axes는 축을 한 개 이상 담은 배열이어야 합니다")
    for key in ("collection_contracts", "census", "wi_matching", "retrieval", "table_rendering"):
        if not isinstance(doc[key], dict):
            raise ValueError(f"{AXIS_MAP_PATH} {key}는 객체여야 합니다")
    for i, ax in enumerate(doc["axes"]):
        if not isinstance(ax, dict):
            raise ValueError(f"{AXIS_MAP_PATH} axes[{i}]는 객체여야 합니다")
        for k in ("specs", "collection_kinds"):
            values = ax.get(k)
            if (not isinstance(values, list) or not values
                    or any(not isinstance(v, str) or not v.strip() for v in values)):
                raise ValueError(f"{AXIS_MAP_PATH} axes[{i}].{k}는 비어 있지 않은 문자열 배열이어야 합니다")
    for block, (rows_key, key) in _IDENTITY_KEYS.items():
        rows = doc.get(block, [] if rows_key is None else {})
        if rows_key is not None:
            if not isinstance(rows, dict):
                raise ValueError(f"{AXIS_MAP_PATH} {block} 이 사전이 아니다 — "
                                 f"신원 검사가 {rows_key} 를 찾지 못한다")
            rows = rows.get(rows_key, [])
        if not isinstance(rows, list):
            raise ValueError(f"{AXIS_MAP_PATH} {block}"
                             f"{'.' + rows_key if rows_key else ''} 이 목록이 아니다 — "
                             "신원 중복 검사가 대상 0건으로 조용히 통과한다")
        seen: dict[str, int] = {}
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError(f"{AXIS_MAP_PATH} {block}[{i}]는 객체여야 합니다")
            val = row.get(key)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"{AXIS_MAP_PATH} {block}[{i}] 신원 필드 {key} 공란")
            if val != val.strip():
                raise ValueError(f"{AXIS_MAP_PATH} {block}[{i}].{key} 앞뒤 공백은 사용할 수 없습니다")
            if val in seen:
                raise ValueError(
                    f"{AXIS_MAP_PATH} {block} 의 {key}={val!r} 가 "
                    f"[{seen[val]}], [{i}] 에 중복 선언됐다 — 소비자가 사전으로 담을 때 "
                    f"앞선 항목이 덮어써질 수 있으므로 중복 키를 수정해야 한다"
                )
            seen[val] = i
    return doc


def compose_absence_surfaces(doc: dict, vocab: dict | None = None) -> dict:
    """`surface_from: absence_vocabulary` 블록의 표시 문구를 제자리에서 구성한다.

    축 id에 대응하는 문구를 공통 어휘에서 읽는다(`binding.no_local_minting`).
    같은 블록의 문자열은 `{키}`로 다른 항목의 구성된 문구를 참조할 수 있다.
    """
    if vocab is None:
        vocab = (doc or {}).get("absence_vocabulary")
    if vocab is None:                 # 단어집이 다른 파일에 있는 선언 — 그 파일에서 읽는다
        vocab = (yaml.safe_load(AXIS_MAP_PATH.read_text(encoding="utf-8"))
                 or {}).get("absence_vocabulary") or {}
    axes_ = {str(a.get("id")): str(a.get("surface") or "").strip()
             for a in (vocab.get("axes") or []) if a.get("id")}
    form = str((vocab.get("composition") or {}).get("form") or "{axis_surface} — {object}")

    def phrase(entry: dict) -> str:
        aid = str(entry.get("axis") or "")
        if aid not in axes_:
            raise KeyError(f"absence_vocabulary.axes 에 {aid!r} 축 없음 — 표기를 지어 쓰지 않는다")
        obj = str(entry.get("object") or "").strip()
        return (form.replace("{axis_surface}", axes_[aid]).replace("{object}", obj)
                if obj else axes_[aid])

    def walk(node):
        if isinstance(node, list):
            for v in node:
                walk(v)
            return
        if not isinstance(node, dict):
            return
        if node.pop("surface_from", None) == "absence_vocabulary":
            made = {k: phrase(v) for k, v in node.items()
                    if isinstance(v, dict) and v.get("axis")}
            node.update(made)
            for k, v in list(node.items()):
                if isinstance(v, str) and k not in made:
                    for mk, mv in made.items():
                        v = v.replace("{" + mk + "}", mv)
                    node[k] = v
        for v in node.values():
            walk(v)

    walk(doc)
    return doc


@lru_cache(maxsize=1)
def load_axis_map() -> dict:
    """축 지도 YAML을 읽고 표시 문구를 구성한 뒤 필수 필드와 식별자 중복을 검사한다."""
    return validate_axis_map(
        compose_absence_surfaces(yaml.safe_load(AXIS_MAP_PATH.read_text(encoding="utf-8")) or {}))


def axes() -> list[dict]:
    return list(load_axis_map()["axes"])


def axis_ids() -> list[str]:
    return [a["id"] for a in axes()]


def axis(axis_id: str) -> dict:
    for a in axes():
        if a["id"] == axis_id:
            return a
    raise KeyError(f"미정의 축 id={axis_id!r} (정의된 축: {axis_ids()})")


def contract(kind: str) -> dict:
    c = load_axis_map()["collection_contracts"].get(kind)
    if c is None:
        raise KeyError(f"collection_contracts 에 kind={kind!r} 계약 없음")
    return c


def contract_kinds() -> list[str]:
    return sorted(load_axis_map()["collection_contracts"])


def contract_kind_for_collection(collection: str) -> str | None:
    """컬렉션 이름 → collection_contracts 의 kind.

    선언된 p12 샤드는 먼저 해당 kind로 해석한다. 그 밖의 컬렉션은
    ``ran{n}_ts_{kind}`` 또는 ``ran{n}_{kind}`` 접미사 중 가장 긴 일치를 선택한다.
    kind 이름이 다른 kind의 접미사를 포함할 때도 더 구체적인 선언을 선택하기 위한 순서다.
    """
    best = None
    for k in contract_kinds():
        c = load_axis_map()["collection_contracts"][k] or {}
        if collection in ((c.get("p12_shards") or {}).get("collections") or []):
            return k
        if collection.endswith(f"_ts_{k}") or collection.endswith(f"_{k}"):
            if best is None or len(k) > len(best):
                best = k
    return best


def is_item_per_chunk(collection: str) -> bool:
    """그 컬렉션이 '청크 1개 = 항목 1개' 로 선언돼 있는가. 선언 없으면 False."""
    k = contract_kind_for_collection(collection)
    if k is None:
        return False
    return str((contract(k) or {}).get("granularity") or "") in {"item_per_chunk", "source_row_per_chunk"}


def wi_matching() -> dict:
    return load_axis_map()["wi_matching"]


def zero_recovery_policy() -> dict:
    """회수 0건 spec의 본문 표기 규칙을 반환한다. 렌더러와 게이트가 함께 사용한다."""
    return load_axis_map()["census"]["zero_recovery_spec"]


def zero_recovery_specs(axis_entry: dict) -> list:
    """recovered 축의 대상 spec 중 적재돼 있고 모든 probe hit에 없는 spec을 반환한다.

    모든 probe의 hit에서 비어 있지 않은 spec 문자열을 모으며 disposition은 구분하지 않는다.
    축의 specs를 입력 순서대로 확인해 spec_registry.is_in_corpus가 참이고 수집 집합에 없는
    spec을 반환한다. recovered 이외의 verdict에서는 빈 목록을 반환한다.
    렌더러와 게이트가 회수 0건 공시 대상을 같은 조건으로 선택할 때 사용한다.
    """
    if axis_entry.get("verdict") != VERDICT_RECOVERED:
        return []
    seen = set()
    for p in axis_entry.get("probes") or []:
        for h in p.get("hits") or []:
            sp = str(h.get("spec") or "").strip()
            if sp:
                seen.add(sp)
    return [str(x) for x in (axis_entry.get("specs") or [])
            if spec_registry.is_in_corpus(str(x)) and str(x) not in seen]


def cross_axis_kinds() -> frozenset:
    """축 지도의 cross_cutting에 선언된 컬렉션 종류를 반환한다.

    선언이 바뀌면 검색 결과 분류에도 같은 목록을 적용한다.
    """
    return frozenset(
        str(c["collection_kind"]).strip()
        for c in load_axis_map().get("cross_cutting", [])
        if str(c.get("collection_kind") or "").strip()
    )


def collection_kind(collection) -> str:
    """`ran2_cr_chunks` → `cr_chunks`. WG 접두는 회수 종류가 아니라 파티션 이름이다."""
    c = str(collection or "")
    return re.sub(r"^ran\d+_|^tsgran_", "", c) or c


def cross_axis_only_policy() -> dict:
    """범-축 컬렉션에서만 회수된 spec의 본문 표기 규칙을 반환한다."""
    return load_axis_map()["census"]["cross_axis_only_spec"]


def cross_axis_only_specs(axis_entry: dict) -> list:
    """recovered 축의 대상 spec 중 hit 종류가 모두 범-축인 적재 spec을 반환한다.

    probe의 모든 hit에서 spec별 collection 종류를 모은다. hit의 disposition은 구분하지
    않는다. 축의 specs에 있고 spec_registry.is_in_corpus가 참이며, 수집된 종류 집합이
    비어 있지 않고 cross_axis_kinds의 부분집합인 spec을 입력 순서대로 반환한다.
    이 목록은 회수 컬렉션의 종류를 분류하며, 원문이 제안인지 규정인지 판정하지 않는다."""
    if axis_entry.get("verdict") != VERDICT_RECOVERED:
        return []
    cross = cross_axis_kinds()
    kinds: dict = {}
    for p in axis_entry.get("probes") or []:
        k = collection_kind(p.get("collection"))
        for h in p.get("hits") or []:
            sp = str(h.get("spec") or "").strip()
            if sp:
                kinds.setdefault(sp, set()).add(k)
    out = []
    for x in axis_entry.get("specs") or []:
        sp = str(x)
        ks = kinds.get(sp)
        if not ks or not spec_registry.is_in_corpus(sp):
            continue
        if ks <= cross:
            out.append(sp)
    return out


def axis_title_correspondence() -> dict:
    """축 제목과 실제 인용한 spec을 대조하는 공통 규칙을 반환한다."""
    return load_axis_map()["axis_title_correspondence"]


def own_body_specs(axis_entry: dict) -> list:
    """적재된 축 대상 중 검색 결과가 있고 범-축 결과만 있는 경우가 아닌 spec을 반환한다.

    recovered 축에서 회수 0건과 범-축 전용 결과를 제외한다. hit의 disposition과
    원문의 규범성은 이 함수에서 판정하지 않는다. 렌더러와 게이트가 같은 분류를 사용한다.
    """
    if axis_entry.get("verdict") != VERDICT_RECOVERED:
        return []
    out = set(zero_recovery_specs(axis_entry)) | set(cross_axis_only_specs(axis_entry))
    return [str(x) for x in (axis_entry.get("specs") or [])
            if spec_registry.is_in_corpus(str(x)) and str(x) not in out]


def cross_cutting(cc_id: str) -> dict:
    for c in load_axis_map().get("cross_cutting", []):
        if c["id"] == cc_id:
            return c
    raise KeyError(f"미정의 cross_cutting id={cc_id!r}")


# ---------------------------------------------------------------------------
# Qdrant 접근
# ---------------------------------------------------------------------------

def qget(path: str, timeout: float = 30.0) -> dict:
    req = urllib.request.Request(QDRANT + path, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


@lru_cache(maxsize=1)
def live_collections() -> tuple:
    return tuple(sorted(c["name"] for c in qget("/collections")["result"]["collections"]))


def collections_for(spec: str, kind: str) -> list[str]:
    """(spec, kind) → 실재하는 Qdrant 컬렉션 목록 (본체 + 선언된 p12 샤드).

    본체 이름은 spec_registry가 해석한다. 본체와 선언된 p12 샤드 중 현재 라이브 목록에
    있는 컬렉션을 반환한다.
    """
    base = spec_registry.collection_for_spec(spec, kind=kind)
    live = set(live_collections())
    out = [base] if base in live else []
    shards = (contract(kind).get("p12_shards") or {}).get("collections") or []
    out += [s for s in shards if s in live and s.startswith(base)]
    return out


@lru_cache(maxsize=256)
def spec_partitions(spec: str) -> tuple:
    """spec → 그 spec 의 청크가 실제로 적재된 라이브 컬렉션 전량 ``((collection, kind, total), …)``.

    라이브 컬렉션 중 spec 필드가 선언된 모든 컬렉션에 해당 spec 필터로 count를 요청하고
    결과가 0보다 큰 항목을 반환한다(census_partitions.rule). 같은 spec의 자료가 두 WG
    컬렉션에 적재된 경우도 각각 포함한다. 예를 들어 38.331의 CR이 ran2와 ran5 양쪽에
    있으면 두 컬렉션을 모두 조회한다.

    spec 필드가 없는 컬렉션(tdoc/email/resolution)은 spec별 계수를 구할 수 없어 제외한다.
    해당 컬렉션 전체를 한 spec의 모집단으로 계산하지 않기 위한 조건이다.
    """
    out = []
    for col in live_collections():
        kind = contract_kind_for_collection(col)
        if not kind or not contract(kind).get("spec_field"):
            continue
        must = spec_condition(spec, kind)
        if not must:
            continue
        n = qcount(col, must)
        if n:
            out.append((col, kind, n))
    return tuple(out)


def _declared_body_fields(collection: str, kind: str) -> list[str]:
    c = contract(kind)
    fields: list[str] = []
    override = (c.get("body_field_overrides") or {}).get(collection)
    if override:
        fields.append(override)
    if c.get("body_field"):
        fields.append(c["body_field"])
    fields += list(c.get("body_fields") or [])
    return list(dict.fromkeys(fields))


@lru_cache(maxsize=256)
def text_fields(collection: str, kind: str) -> tuple[str, ...]:
    """선언된 본문 후보의 문자열 필드를 각각 실측한다.

    최신층과 release-aware 층이 서로 다른 키를 쓰는 컬렉션에서는 첫 점 하나가 전체
    컬렉션의 스키마를 대표하지 않는다. 필드별 비어 있지 않은 점을 물어 구조 객체와 산문을
    구분한다. 조회 실패는 전파하며 빈 필드를 근거가 있는 필드로 만들지 않는다.
    """
    candidates = _declared_body_fields(collection, kind) + ["text", "content"]
    found = []
    for f in dict.fromkeys(candidates):
        offset = None
        seen_offsets = set()
        while True:
            request = {
                "limit": 256, "with_payload": [f], "with_vector": False,
                "filter": {"must_not": [{"is_empty": {"key": f}}]},
            }
            if offset is not None:
                request["offset"] = offset
            result = qpost(f"/collections/{collection}/points/scroll", request)["result"]
            if any(isinstance((point.get("payload") or {}).get(f), str)
                   for point in result["points"]):
                found.append(f)
                break
            offset = result.get("next_page_offset")
            if offset is None:
                break
            key = json.dumps(offset, sort_keys=True)
            if key in seen_offsets:
                raise ValueError(f"{collection}/{f} 본문 탐색 offset이 반복되었습니다")
            seen_offsets.add(key)

    return tuple(found)


def text_field(collection: str, kind: str) -> str | None:
    """단일 키를 보여 주는 기존 사용 코드용 대표값. 실제 검색은 text_fields 전량을 쓴다."""
    return next(iter(text_fields(collection, kind)), None)


def body_of(payload: dict, collection: str, kind: str) -> str:
    """chunk 본문(산문). verbatim span 은 반드시 이 값에서만 취한다(payload 메타데이터 금지)."""
    candidates = _declared_body_fields(collection, kind) + ["text", "content"]
    values = list(dict.fromkeys(payload[f] for f in dict.fromkeys(candidates)
                               if isinstance(payload.get(f), str) and payload[f].strip()))
    if len(values) > 1:
        raise ValueError(f"{collection}/{payload.get('chunkId', '')} 본문 필드가 서로 다름")
    return values[0] if values else ""


BODIES_NAME = "step1_bodies.json"


def body_entries(value) -> list:
    """본문 캐시 값을 `[{collection, kind, axis_id, body}, ...]` 형식으로 읽는다.

    같은 chunkId가 여러 컬렉션에 존재할 수 있으므로 컬렉션별 항목을 유지한다.
    항목 하나를 담은 dict와 본문 문자열을 사용한 이전 캐시 형식도 읽는다.
    """
    if isinstance(value, list):
        return [v for v in value if isinstance(v, dict)]
    if isinstance(value, dict):
        return [value]
    if isinstance(value, str):
        return [{"collection": "", "kind": "", "axis_id": "", "body": value}]
    return []


def body_collection(entry: dict) -> str:
    """캐시 항목의 컬렉션 이름. 컬렉션을 기록하지 않은 이전 형식은 빈 문자열을 반환한다."""
    v = entry.get("collection")
    return v if isinstance(v, str) else ""


def body_text(entry: dict) -> str:
    """body, text, content 순서로 첫 번째 비어 있지 않은 본문 문자열을 반환한다."""
    for k in ("body", "text", "content"):
        v = entry.get(k)
        if isinstance(v, str) and v:
            return v
    return ""


def searchable_text(payload: dict, collection: str, kind: str) -> str:
    """어휘 대조용 텍스트 = 산문 + 구조 필드(JSON object) 직렬화."""
    parts = [body_of(payload, collection, kind)]
    for f in _declared_body_fields(collection, kind):
        v = payload.get(f)
        if isinstance(v, (dict, list)):
            parts.append(json.dumps(v, ensure_ascii=False))
    return "\n".join(p for p in parts if p)


# ---------------------------------------------------------------------------
# 어휘 필터 — 단일 토큰 AND 조합만 허용
# ---------------------------------------------------------------------------

_TOKEN_SPLIT = re.compile(r"[^0-9A-Za-z]+")


def tokenize(text: str, min_len: int = 2) -> list[str]:
    """어휘 검색용 단일 토큰 분해.

    이전 개발 환경에서는 full-text 인덱스가 없는 대상 컬렉션에 다중 단어 프레이즈를
    그대로 넣었을 때 단일 토큰 AND보다 적은 결과가 관측됐다:
      ran1_tr_sections  "L1/L2 triggered mobility" 프레이즈 0건 vs 단일토큰 AND 1건
      ran2_cr_chunks    프레이즈 1,260건 vs 단일토큰 AND 1,473건
      ran2_tdoc_chunks  프레이즈 8,705건 vs 단일토큰 AND 10,976건
    따라서 어휘 검색은 전부 단일 토큰 + AND 조합으로만 구성한다.
    """
    toks = [t for t in _TOKEN_SPLIT.split(text or "") if len(t) >= min_len]
    return list(dict.fromkeys(toks))


def and_text_filter(field: str, tokens: Iterable[str]) -> list[dict]:
    return [{"key": field, "match": {"text": t}} for t in tokens]


def body_text_filter(collection: str, kind: str, tokens: Iterable[str]) -> list[dict]:
    """한 본문 키 안에서 토큰 AND, 본문 키끼리는 OR. 한 점은 한 번만 센다."""
    fields, toks = text_fields(collection, kind), list(tokens)
    if not fields or not toks:
        return []
    groups = [{"must": and_text_filter(f, toks)} for f in fields]
    return groups[0]["must"] if len(groups) == 1 else [{"should": groups}]


def spec_condition(spec: str | None, kind: str) -> list[dict]:
    f = contract(kind).get("spec_field")
    if spec and not f:
        raise ValueError(f"{kind}에는 spec_field가 없어 spec={spec!r} 범위를 적용할 수 없습니다")
    if not spec:
        return []
    return [{"key": f, "match": {"value": spec}}]


def _nonnegative_count(value: Any, field: str) -> int:
    """계수는 JSON 정수다. bool·소수·문자열을 변환하면 census 근거가 달라진다."""
    if type(value) is not int or value < 0:
        raise ValueError(f"{field} count는 0 이상의 정수여야 합니다: {value!r}")
    return value


def qcount(collection: str, must: list[dict]) -> int:
    body: dict = {"exact": True}
    if must:
        body["filter"] = {"must": must}
    value = qpost(f"/collections/{collection}/points/count", body)["result"]["count"]
    return _nonnegative_count(value, collection)


def qscroll(collection: str, must: list[dict], limit: int = 64,
            with_payload: bool = True) -> list[dict]:
    if type(limit) is not int or limit < 1:
        raise ValueError("scroll limit은 양의 정수여야 합니다")
    body: dict = {"limit": limit, "with_payload": with_payload, "with_vector": False}
    if must:
        body["filter"] = {"must": must}
    r = qpost(f"/collections/{collection}/points/scroll", body)
    return [pt.get("payload", {}) for pt in r["result"]["points"]]


def qscroll_all(collection: str, must: list[dict], page: int = 256,
                with_payload: bool = True) -> list[dict]:
    """조건에 맞는 포인트를 scroll 종료 응답까지 수집해 payload 목록으로 반환한다.

    page는 요청별 크기이며 전체 결과 수의 상한이 아니다. 각 응답의 points 배열과
    offset 반복 여부를 검사한다. 별도의 count 대조나 포인트 ID 중복 검사는 수행하지 않는다.
    """
    if type(page) is not int or page < 1:
        raise ValueError("scroll page는 양의 정수여야 합니다")
    out: list[dict] = []
    offset = None
    seen_offsets = set()
    while True:
        body: dict = {"limit": page, "with_payload": with_payload, "with_vector": False}
        if must:
            body["filter"] = {"must": must}
        if offset is not None:
            body["offset"] = offset
        r = qpost(f"/collections/{collection}/points/scroll", body)["result"]
        points = r.get("points")
        if not isinstance(points, list):
            raise ValueError(f"{collection} scroll 응답에 points 배열이 없습니다")
        out.extend(pt.get("payload", {}) for pt in points)
        offset = r.get("next_page_offset")
        if offset is None:
            return out
        key = json.dumps(offset, sort_keys=True)
        if key in seen_offsets:
            raise ValueError(f"{collection} scroll offset이 반복되어 전량 회수를 증명할 수 없습니다")
        seen_offsets.add(key)


def count_matched_total(collection: str, spec: str | None, tokens: Iterable[str],
                        kind: str = "sections") -> dict:
    """census — 결손 주장의 유일한 근거 형식 (matched/total).

    total 은 spec 으로만 좁힌 모집단, matched 는 거기에 단일토큰 AND 를 얹은 수다.

    isLatest 필터를 적용하지 않아 최신층과 release 변종 포인트를 모두 계수한다.
    한 절의 두 chunk 중 isLatest=True 쪽에서
    수식이 추출 과정에 소실되고 release 변종 chunk 에만 verbatim 이 남은 사례를 실측했다
    (38.212 §7.3.1.2.1 의 `38.212-7.3.1.2.1-001` vs `38.212-Rel-18-7.3.1.2.1-001`).
    실측 범위는 그 chunk 1건이며 corpus 전체 일반화는 미확인이다. 그래도 필터가 정답을
    가릴 수 있어 release 변종도 조회 대상에 포함한다. 이 함수의 matched/total은 Qdrant
    포인트 수이며 chunkId 중복 제거를 수행하지 않는다. 검색 hit의 중복 제거는 dedup_hits가
    별도로 담당한다.
    """
    fields = text_fields(collection, kind)
    toks = list(tokens)
    if not fields or not toks:
        raise ValueError(f"{collection} census에는 본문 필드와 검색 토큰이 필요합니다")
    base = spec_condition(spec, kind)
    total = qcount(collection, base)
    matched = qcount(collection, base + body_text_filter(collection, kind, toks))
    return {
        "collection": collection,
        "spec": spec,
        "matched": matched,
        "total": total,
        "tokens": toks,
        "text_field": next(iter(fields), None),
        "text_fields": list(fields),
        "latest_filter_applied": False,
        "method": "qdrant count(exact) — 본문 키별 단일토큰 AND, 키끼리 OR, isLatest 미적용 (프레이즈 매칭 불가; 하한값)",
    }


# ---------------------------------------------------------------------------
# 사람이 읽는 표기 — 로그에 적히는 서술 문자열이 그대로 산출물 본문으로 나간다
# ---------------------------------------------------------------------------


def names(v, empty: str = "없음") -> str:
    """목록을 사람이 읽는 쉼표 구분 문자열로 변환한다.

    기록의 사유·결손 설명이 산출물 표에 그대로 표시되므로 Python repr 대신 사용한다.
    """
    items = [str(x) for x in v] if isinstance(v, (list, tuple, set)) else ([str(v)] if v else [])
    return ", ".join(items) if items else empty


VERDICT_RECOVERED = "recovered"      # 어휘/의미 회수 성공 (used disposition hit 존재)
VERDICT_ABSENT = "absent"            # spec 본문은 적재됨(total>0)인데 전수 0건 — census 근거 보유
VERDICT_OUT_OF_CORPUS = "out_of_corpus"   # spec 본문 자체가 corpus 에 없음 (total==0 또는 컬렉션 부재)
VERDICT_INCONCLUSIVE = "inconclusive"     # 판정을 닫을 근거 형식이 아직 갖춰지지 않음

# 네 값은 retrieval_log 스키마의 어휘다. 사용처마다 같은 값을 리터럴로 두면,
# 토큰을 고칠 때 이전 값이 남으므로 스텝들도 이 선언을 함께 읽는다.
VERDICTS = (VERDICT_RECOVERED, VERDICT_ABSENT, VERDICT_OUT_OF_CORPUS, VERDICT_INCONCLUSIVE)


def census_display() -> dict:
    """census 표의 열 이름과 설명을 반환한다. 필수 선언이 없으면 거절한다."""
    d = (load_axis_map().get("census") or {}).get("display") or {}
    if not d.get("columns") or not str(d.get("note") or "").strip():
        raise ValueError("축 지도 census.display 미선언 — census 표기를 코드가 짓지 않는다")
    return d


def census_claim_format(kind: str = "full") -> str:
    """결손 주장 한 줄의 표기. 선언이 정본이고 생성 코드·게이트는 사본을 두지 않는다.

    `partial` 은 census 가 대표 행만 남은 기록에 쓴다 — 전수 표기와 같은 문장을 쓰면
    세지 않은 어휘 종수가 센 것처럼 읽힌다.
    """
    key = "claim_format" if kind == "full" else f"claim_format_{kind}"
    fmt = str((load_axis_map().get("census") or {}).get(key) or "").strip()
    if not fmt:
        raise ValueError(f"축 지도 census.{key} 미선언 — 결손 주장 표기를 코드가 짓지 않는다")
    return fmt


def census_groups(rows) -> list:
    """census 행을 (spec, collection) 으로 합친다.

    각 그룹에서 identity가 참인 행의 수와 matched 최댓값, 나머지 행의 matched 최댓값,
    전체 total의 최댓값을 따로 계산한다. 여러 어휘에 같은 포인트가 일치할 수 있으므로
    matched나 total을 더하지 않는다. 식별 어휘의 결과와 보조 어휘의 결과를 분리해 표시한다.
    """
    agg: dict = {}
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        key = (str(r.get("spec") or ""), str(r.get("collection") or ""))
        g = agg.setdefault(key, {"spec": key[0], "collection": key[1],
                                 "identity_terms": 0, "matched": 0,
                                 "other_matched": 0, "total": 0})
        m = _nonnegative_count(r.get("matched", 0), "census matched")
        g["total"] = max(g["total"], _nonnegative_count(r.get("total", 0), "census total"))
        if r.get("identity"):
            g["identity_terms"] += 1
            g["matched"] = max(g["matched"], m)
        else:
            g["other_matched"] = max(g["other_matched"], m)
    return [agg[k] for k in sorted(agg)]


def census_claims(rows, partial: bool = False) -> str:
    """합친 census 를 선언된 표기로 잇는다. 자르지 않는다 — 결손 주장의 근거 전량이다."""
    fmt = census_claim_format("partial" if partial else "full")
    return "; ".join(fmt.format(**g) for g in census_groups(rows))


# ---------------------------------------------------------------------------
# 의미검색 probe — score-bearing hits (§0.6 게이트 충족의 유일 근거)
# ---------------------------------------------------------------------------

def semantic_probe(collection: str, query: str, top: int = 16,
                   spec: str | None = None, kind: str = "sections") -> list[dict]:
    """Qdrant vector similarity. 본문 전체를 함께 반환한다(disposition·span 판정용)."""
    load_env()
    body: dict = {"query": embed(query, collection), "limit": top, "with_payload": True}
    must = spec_condition(spec, kind)
    if must:
        body["filter"] = {"must": must}
    r = qpost(f"/collections/{collection}/points/query", body)
    out = []
    for pt in r["result"]["points"]:
        pl = pt.get("payload", {})
        out.append({
            "chunkId": pl.get("chunkId"),
            "score": round(float(pt["score"]), 4),
            "spec": pl.get("specNumber") or pl.get("trNumber"),
            "sectionNumber": pl.get("sectionNumber"),
            "sectionTitle": pl.get("sectionTitle"),
            # 문서 종류별 위치 필드를 공통 목적지 형식으로 해석한다.
            **dict(zip(("destinationKind", "destination"), _destination(pl))),
            "_body": body_of(pl, collection, kind),
            "_searchable": searchable_text(pl, collection, kind),
        })
    return out


def _destination(pl: dict) -> tuple:
    """payload에서 (목적지 종류, 값)을 읽는다. 순환 import를 피하도록 plan_doc을 지연 로드한다."""
    import plan_doc
    return plan_doc.destination_of(pl)


def dedup_hits(hits: list[dict]) -> list[dict]:
    """chunkId 중복 제거 — 본체/샤드 합집합과 release 변종 팬아웃 대응. 최고 score 유지."""
    best: dict[str, dict] = {}
    order: list[str] = []
    for h in hits:
        key = h.get("chunkId") or f"_anon{len(order)}"
        if key not in best:
            best[key] = h
            order.append(key)
        elif h["score"] > best[key]["score"]:
            best[key] = h
    return [best[k] for k in order]


def strip_internal(hits: list[dict]) -> list[dict]:
    return [{k: v for k, v in h.items() if not k.startswith("_")} for h in hits]


# ---------------------------------------------------------------------------
# Neo4j 접근
# ---------------------------------------------------------------------------

def wg_labels() -> list[str]:
    """WI 질의 대상 인스턴스 라벨 — Tdoc 파티션 선언에서 읽고 out_of_scope 를 제외한다."""
    parts = list(contract("tdoc_chunks").get("partitions") or [])
    oos = set(wi_matching().get("out_of_scope_instances") or [])
    return [p for p in parts if p not in oos]


def bolt_uri(wg_label: str) -> str:
    m = re.fullmatch(r"RAN([1-5])", wg_label)
    if not m:
        raise ValueError(f"WG 라벨 해석 불가: {wg_label!r}")
    return axis.bolt_uri(wg_label)


def run_cypher(wg_label: str, query: str, **params) -> list[dict]:
    from neo4j import GraphDatabase

    driver = GraphDatabase.driver(bolt_uri(wg_label), auth=NEO4J_AUTH)
    try:
        with driver.session() as s:
            return [dict(r) for r in s.run(query, **params)]
    finally:
        driver.close()


# ---------------------------------------------------------------------------
# 해시 · 유틸
# ---------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def write_json(path: Path, obj: Any) -> Path:
    """JSON 전체를 준비한 뒤 원자 교체한다. 실패하면 기존 결과와 권한을 보존한다."""
    path = Path(path)
    text = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if path.is_symlink():
        raise ValueError(f"JSON 산출물의 심볼릭 링크는 지원하지 않습니다: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, text)
    return path


def validate_case_id(case_id: str) -> str:
    """A case identifier is one path component; callers choose directories separately."""
    if (not isinstance(case_id, str) or not case_id.strip() or case_id in {".", ".."}
            or any(c in case_id for c in ("/", "\\"))
            or any(ord(c) < 32 for c in case_id)):
        raise ValueError(f"case_id는 비어 있지 않은 단일 경로 성분이어야 합니다: {case_id!r}")
    return case_id


def log_dir_ro(case_id: str) -> Path:
    """회수 기록 경로 — 읽기용. `log_dir` 과 달리 만들지 않는다.

    검사가 부재를 확인하러 와서 빈 디렉토리를 만들면, 그 다음 검사에게는 "없다" 가
    "있는데 비었다" 로 보인다. 두 상태의 조치가 다르다(회수를 돌린다 / 회수가 0건이었다)."""
    root = PROJECT_ROOT / "logs/capability/feature-planning"
    if not root.resolve().is_relative_to(PROJECT_ROOT.resolve()):
        raise ValueError("기록 루트의 상위 심볼릭 링크가 프로젝트 밖을 가리킵니다")
    target = root / validate_case_id(case_id)
    if not target.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"case_id 기록 경로가 기록 루트를 벗어납니다: {case_id!r}")
    return target


def log_dir(case_id: str) -> Path:
    d = log_dir_ro(case_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


CASES_ROOT = PROJECT_ROOT / "docs/capability/feature-planning/cases"


CASE_CONTRACT_NAMES = (
    "00_feature_scope.md",
    "01_feature_plan.md",
    "02_evidence_ledger.md",
    "retrieval_log.json",
    "synthesis.json",
)


def _case_children(root) -> list:
    if root.is_symlink():
        raise ValueError(f"케이스 디렉토리의 심볼릭 링크는 지원하지 않습니다: {root}")
    out = []
    for path in sorted(root.iterdir()):
        if path.name.startswith(".") or not path.is_dir():
            continue
        if path.is_symlink():
            raise ValueError(f"케이스 디렉토리의 심볼릭 링크는 지원하지 않습니다: {path}")
        out.append(path)
    return out


def _is_case_dir(d) -> bool:
    return any((d / n).is_file() for n in CASE_CONTRACT_NAMES)


def _cases_below(root) -> list:
    out = []
    for d in _case_children(root):
        if _is_case_dir(d):
            out.append(d)
        else:
            out.extend(_cases_below(d))
    return out


def walk_case_dirs(root: Path) -> list:
    """중첩 케이스와 빈 그룹을 찾는다. 디렉토리 별칭은 중복·순환을 막기 위해 거절한다."""
    out = []
    for d in _case_children(root):
        if _is_case_dir(d):
            out.append(d)
            continue
        below = _cases_below(d)
        out.extend(below if below else [d])
    return out


def _case_declaration(path: Path) -> dict:
    """케이스 이름은 JSON 객체에서 읽는다. 다른 JSON 값은 선언이 아니다."""
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"케이스 선언은 JSON 객체여야 합니다: {path}")
    return value


def name_resolution_row(case_dir: Path) -> tuple:
    """선언된 case_id로 경로를 해석했을 때 현재 디렉토리를 찾는지 확인한다.

    중첩된 판본 디렉토리에서도 경로 이름 대신 retrieval_log.json의 선언을 사용한다.
    케이스 트리 밖의 직접 지정 경로와 검색 기록이 없는 경로는 사유와 함께 SKIP한다.
    반환되는 artifact 판정은 검사 대상의 식별 결과이며, 내용 검증 결과와 구분한다.
    """
    d = Path(case_dir)
    here = d.resolve()
    if CASES_ROOT.resolve() not in here.parents:
        return ("artifact.name_resolves", "blocking", "SKIP",
                f"케이스 트리 밖 디렉토리를 직접 지목했다({here}) — 되물을 트리가 없으므로 "
                f"판정하지 않는다. 통과가 아니라 대조 대상 없음이다")
    f = d / "retrieval_log.json"
    if not f.is_file():
        return ("artifact.name_resolves", "blocking", "SKIP",
                "회수 기록이 없어 케이스가 이름을 선언한 자리가 없다 — 대조 대상 없음")
    try:
        cid = _case_declaration(f).get("case_id")
    except (OSError, ValueError) as e:
        return ("artifact.name_resolves", "blocking", "FAIL",
                f"회수 기록을 읽지 못해 선언한 이름을 확인할 수 없다: {e}")
    if not cid:
        return ("artifact.name_resolves", "blocking", "FAIL",
                "회수 기록이 case_id 를 선언하지 않았다 — 이 디렉토리를 이름으로 되짚을 길이 없다")
    try:
        got = case_dir_for(str(cid))
    except (OSError, ValueError) as exc:
        return ("artifact.name_resolves", "blocking", "FAIL", str(exc))
    if got.resolve() != here:
        return ("artifact.name_resolves", "blocking", "FAIL",
                f"선언한 이름 {cid!r} 으로 되물으면 다른 자리({got})가 나온다 — "
                f"같은 이름을 두 케이스가 선언했다")
    return ("artifact.name_resolves", "blocking", "PASS",
            f"선언한 이름 {cid!r} 으로 되물으면 제자리로 돌아온다"
            + (f" (디렉토리 이름 {d.name!r} 은 그 이름이 아니다)" if d.name != str(cid) else ""))


def case_label(case_dir: Path) -> str:
    """검색 기록의 case_id를 표시 이름으로 사용한다.

    선언이 없거나 읽을 수 없으면 디렉토리 이름을 사용한다.
    """
    try:
        cid = _case_declaration(Path(case_dir) / "retrieval_log.json").get("case_id")
    except (OSError, ValueError):
        return Path(case_dir).name
    return str(cid) if cid else Path(case_dir).name


def case_dir_resolution(case_id: str) -> tuple:
    """(디렉토리, 해석 방법)을 반환한다.

    case_id를 선언한 기록이 있으면 해당 디렉토리와 'declared'를 반환한다.
    선언을 찾지 못하면 `cases/<case_id>/`와 'fallback'을 반환한다. 호출자는
    새 케이스와 이름 오기를 구분할 수 있도록 폴백 상태를 확인하고 기록해야 한다.
    """
    fallback = CASES_ROOT / validate_case_id(case_id)
    if not fallback.resolve().is_relative_to(CASES_ROOT.resolve()):
        raise ValueError(f"case_id 디렉토리가 케이스 루트를 벗어납니다: {case_id!r}")
    matches = []
    if CASES_ROOT.is_symlink():
        raise ValueError(f"케이스 루트의 심볼릭 링크는 지원하지 않습니다: {CASES_ROOT}")
    try:
        CASES_ROOT.stat()
    except FileNotFoundError:
        return (fallback, "fallback")
    if not CASES_ROOT.is_dir():
        raise NotADirectoryError(CASES_ROOT)

    def walk_error(error):
        raise error

    for parent, dirs, files in os.walk(CASES_ROOT, onerror=walk_error, followlinks=False):
        dirs.sort()
        for name in dirs:
            path = Path(parent) / name
            if path.is_symlink():
                raise ValueError(f"케이스 디렉토리의 심볼릭 링크는 지원하지 않습니다: {path}")
        if "retrieval_log.json" not in files and "retrieval_log.json" not in dirs:
            continue
        f = Path(parent) / "retrieval_log.json"
        if f.is_symlink():
            raise ValueError(f"케이스 선언의 심볼릭 링크는 지원하지 않습니다: {f}")
        try:
            declared_id = validate_case_id(_case_declaration(f).get("case_id"))
            if declared_id == case_id:
                matches.append(f.parent)
        except (OSError, ValueError) as exc:
            raise ValueError(f"케이스 선언을 확인할 수 없어 이름 해소를 중단합니다: {f}: {exc}") from exc
    if len(matches) > 1:
        raise ValueError(f"같은 case_id {case_id!r} 선언이 여러 곳에 있습니다: {matches}")
    if matches:
        if not matches[0].resolve().is_relative_to(CASES_ROOT.resolve()):
            raise ValueError(f"case_id 선언이 케이스 루트를 벗어납니다: {matches[0]}")
        return (matches[0], "declared")
    return (fallback, "fallback")


def case_dir_for(case_id: str) -> Path:
    """case_id를 선언한 검색 기록의 디렉토리를 반환한다.

    중첩 디렉토리도 검색하며, 일치하는 선언이 없을 때는 cases/<case_id> 경로를 반환한다.
    선언의 읽기 오류·중복·심볼릭 링크는 case_dir_resolution에서 거절한다.
    """
    return case_dir_resolution(case_id)[0]


def receipt_collections(log: dict) -> dict:
    """회수 로그의 여러 채널에서 chunkId별 컬렉션 집합을 모은다.

    축 스윕, 레이어 간 조인, 스터디, 제약값 및 정의 자리 기록을 읽는다.
    인용 가능 여부를 계산하는 `synthesize._log_chunk_index`와 채널 범위를 맞춘다."""
    out: dict = {}
    for ax in log.get("axes") or []:
        for pr in ax.get("probes") or []:
            coll = pr.get("collection")
            if not coll:
                continue
            for h in pr.get("hits") or []:
                cid = str(h.get("chunkId") or "")
                if cid:
                    out.setdefault(cid, set()).add(coll)
    for j in log.get("cross_layer_joins") or []:
        for pr in j.get("pairs") or []:
            cid, coll = str(pr.get("chunkId") or ""), pr.get("collection")
            if cid and coll:
                out.setdefault(cid, set()).add(coll)
    for tr in (log.get("study") or {}).get("trs") or []:
        cid, coll = str(tr.get("chunkId") or ""), tr.get("collection")
        if cid and coll:
            out.setdefault(cid, set()).add(coll)
    for b in log.get("bounds_probes") or []:
        for r in b.get("receipts") or []:
            cid, coll = str(r.get("chunkId") or ""), r.get("collection")
            if cid and coll:
                out.setdefault(cid, set()).add(coll)
    for d in log.get("definition_sites") or []:
        for r in d.get("receipts") or []:
            cid, coll = str(r.get("chunkId") or ""), r.get("collection")
            if cid and coll:
                out.setdefault(cid, set()).add(coll)
    return out

if __name__ == "__main__":
    m = load_axis_map()
    print(f"axis map     : {AXIS_MAP_PATH} (schema_version {m['schema_version']})")
    print(f"axes         : {len(m['axes'])} — {', '.join(axis_ids())}")
    print(f"contracts    : {', '.join(sorted(m['collection_contracts']))}")
    print(f"live qdrant  : {len(live_collections())} collections")
    print(f"wg instances : {wg_labels()} (bolt {[bolt_uri(w) for w in wg_labels()]})")
    _encs = sorted({encoder_for(c).key for c in live_collections()})
    print(f"embed spaces : {len(_encs)} 종 — {', '.join(_encs)}"
          " (단일 인코더가 아니다 — 컬렉션마다 선언이 다르다)")
