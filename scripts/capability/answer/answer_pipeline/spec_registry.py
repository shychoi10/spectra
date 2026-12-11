#!/usr/bin/env python3
"""spec_registry.py — spec → WG/role 매핑의 단일 로더 (LLM 호출 X).

SoT: docs/tsg/build/standards/spec_chapter_map.yaml
  - `spec_chapter_map."<spec>".wg`    : 선언된 소유 WG
  - `spec_chapter_map."<spec>".role`  : spec 기능 역할 (core/test/capability/rrc/rrm/rf/perf)
  - `wg_number_block`                 : 미등재 spec 의 번호-block fallback
  - `spec_series`                     : 인식 대상 3GPP series (spec 참조 정규식 생성 source)

규격 번호와 WG·역할의 매핑은 YAML에서 관리한다. 호출부는 role로 규격 번호를
조회하거나, 규격 번호로 WG·collection 이름을 조회한다.
retrieve / generate_answer / catalog_helpers / test / validate_feature_catalog 가 공유한다.
의존성은 stdlib + yaml 뿐이라 Qdrant 없이도 import 가능하다.
`in_corpus`와 `asn1_partitions`도 YAML 선언을 읽는다. 이 로더는 Qdrant/KG를
조회해 본문 적재나 collection 존재 여부를 실측하지 않는다.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

import yaml

PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())
SPEC_CHAPTER_MAP_PATH = PROJECT_ROOT / "docs/tsg/build/standards/spec_chapter_map.yaml"

_DEFAULT_WG_NUMBER = 1  # SoT 로 해석 불가한 spec 의 최종 fallback (구 동작 보존)


@lru_cache(maxsize=1)
def load_registry() -> dict:
    """spec_chapter_map.yaml 전체를 로드한다 (프로세스당 1회)."""
    return yaml.safe_load(SPEC_CHAPTER_MAP_PATH.read_text(encoding="utf-8")) or {}


def specs() -> dict:
    """spec_number → entry(dict) 전체 매핑."""
    return load_registry().get("spec_chapter_map", {}) or {}


def spec_entry(spec: str) -> dict:
    """단일 spec entry. 미등재면 빈 dict."""
    return specs().get(spec, {}) or {}


def is_registered(spec: str) -> bool:
    return spec in specs()


def is_in_corpus(spec: str) -> bool:
    """해당 spec의 YAML `in_corpus` 선언을 bool로 반환한다."""
    return bool(spec_entry(spec).get("in_corpus"))


# -----------------------------------------------------------------------------
# WG 해석
# -----------------------------------------------------------------------------

def _wg_number_from_label(label: str) -> Optional[int]:
    m = re.fullmatch(r"RAN([1-5])", str(label).strip()) if label else None
    return int(m.group(1)) if m else None


def wg_number_from_spec_number(spec: str) -> Optional[int]:
    """spec 번호의 백단위 block → WG 번호 (SoT `wg_number_block`).

    명시적 `wg` 가 없는 spec 의 fallback 해석. 예: "38.101-1" → block "1" → RAN4.
    """
    m = re.match(r"\d{2}\.(\d)\d{2}(?:-\d+)?$", str(spec).strip())
    if not m:
        return None
    block = load_registry().get("wg_number_block", {}) or {}
    return _wg_number_from_label(block.get(m.group(1), ""))


def wg_number_for_spec(spec: str, default: Optional[int] = _DEFAULT_WG_NUMBER) -> Optional[int]:
    """spec → WG 번호. 명시 `wg` 우선, 없으면 번호-block 규칙, 그래도 없으면 default."""
    n = _wg_number_from_label(spec_entry(spec).get("wg", ""))
    if n:
        return n
    n = wg_number_from_spec_number(spec)
    return n if n else default


def wg_for_spec(spec: str, default: Optional[str] = None) -> Optional[str]:
    """spec → "RAN{N}" 라벨."""
    n = wg_number_for_spec(spec, default=None)
    return f"RAN{n}" if n else default


# -----------------------------------------------------------------------------
# Qdrant collection 해석
# -----------------------------------------------------------------------------

_ASN1_KIND = "asn1_chunks"
_NON_TS_KINDS = ("cr_chunks", "tdoc_chunks", "tr_sections")


def asn1_wg_numbers() -> set:
    """SoT `asn1_partitions`에 선언된 유효 RAN WG 번호."""
    labels = load_registry().get("asn1_partitions", []) or []
    return {n for n in (_wg_number_from_label(x) for x in labels) if n}


def collection_for_spec(spec: str, kind: str = "sections") -> str:
    """spec + chunk kind → Qdrant collection 이름.

    - ASN.1 partition 선언에 없는 WG의 spec에 kind="asn1_chunks"를 물으면
      role="rrc" spec에 선언된 소유 WG로 넘긴다. 반환 이름의 실제 존재 여부는 확인하지 않는다.
    - CR/TDoc/TR collection 은 'ts_' 접두사가 없다 (ran{n}_cr_chunks 등).
    """
    n = wg_number_for_spec(spec) or _DEFAULT_WG_NUMBER
    if kind == _ASN1_KIND and n not in asn1_wg_numbers():
        n = wg_number_for_spec(rrc_spec()) or n
    if kind in _NON_TS_KINDS:
        return f"ran{n}_{kind}"
    return f"ran{n}_ts_{kind}"


# -----------------------------------------------------------------------------
# role별 규격 번호 조회
# -----------------------------------------------------------------------------

def specs_with_role(role: str, in_corpus_only: bool = True) -> list[str]:
    """해당 role의 spec 목록 (기본: YAML `in_corpus` 선언이 참인 항목만)."""
    out = [
        s for s, e in specs().items()
        if e.get("role") == role and (e.get("in_corpus") or not in_corpus_only)
    ]
    return sorted(out)


def spec_for_role(role: str, in_corpus_only: bool = True) -> str:
    """해당 role 의 단일 spec. 0개 또는 2개 이상이면 SoT 결함이므로 즉시 실패시킨다."""
    found = specs_with_role(role, in_corpus_only=in_corpus_only)
    if len(found) != 1:
        raise LookupError(
            f"role={role!r} 에 해당하는 spec 이 {len(found)}개 ({found}). "
            f"{SPEC_CHAPTER_MAP_PATH} 의 role 필드를 정정할 것."
        )
    return found[0]


def _owned_spec_for_role(role: str) -> str:
    """role이 일치하고 유효 WG가 선언된 규격 하나를 반환한다.

    in_corpus 선언은 필터링하지 않는다. 일치 항목이 0개 또는 2개 이상이면
    LookupError를 발생시키며, DB의 실제 적재 상태는 조회하지 않는다.
    """
    found = [number for number in specs_with_role(role, in_corpus_only=False)
             if _wg_number_from_label(spec_entry(number).get("wg")) is not None]
    if len(found) != 1:
        raise LookupError(
            f"role={role!r} 의 명시 소유 WG 규격이 {len(found)}개 ({found}). "
            f"{SPEC_CHAPTER_MAP_PATH} 의 role/wg 필드를 확인할 것."
        )
    return found[0]


def capability_spec() -> str:
    """UE radio access capability 정의 spec (role=capability)."""
    return _owned_spec_for_role("capability")


def rrc_spec() -> str:
    """RRC 프로토콜 spec = ASN.1 IE 정의 원본 (role=rrc)."""
    return _owned_spec_for_role("rrc")


# -----------------------------------------------------------------------------
# spec 참조 정규식 — SoT 의 series 목록에서 생성
# -----------------------------------------------------------------------------

def spec_series_map() -> dict:
    """series 접두 → 그 series 가 무엇인지 서술한 SoT 라벨 (예 "36" → "E-UTRA (LTE)").

    라벨은 사람이 읽는 설명이지만 series 가 어느 기술 계열에 속하는지를 담고 있어,
    소비 측이 계열 판정을 리터럴 없이 SoT 에서 해석할 수 있게 한다. 판정 어휘는
    소비 측이 갖고, 여기서는 원문 라벨만 넘긴다.
    """
    return {str(k): str(v) for k, v in (load_registry().get("spec_series", {}) or {}).items()}


def spec_series() -> list[str]:
    """인식 대상 series 접두 (예 ["36", "37", "38"])."""
    return sorted(spec_series_map().keys())


def release_delta_markers() -> list[str]:
    """YAML의 release_delta_markers를 정규식 문자열 목록으로 반환한다.

    `-rNN` 태그가 붙는 designator 는 태그 자체로 판정되므로 여기 없다. 태그가 없는
    designator는 YAML에 선언된 패턴으로 인식하며, 이 함수가 도입 릴리스를
    판정하지는 않는다. 호출부가 정규식을 컴파일한다. 키가 없으면 빈 목록이다.
    """
    return [str(p) for p in (load_registry().get("release_delta_markers", []) or [])]


def spec_number_pattern(with_part: bool = True) -> str:
    """spec 번호 정규식 조각. 예: "(?:36|37|38)\\.\\d{3}(?:-\\d+)?"."""
    series = spec_series()
    if not series:
        raise LookupError(f"{SPEC_CHAPTER_MAP_PATH} 에 spec_series 가 비어 있음")
    alt = "|".join(re.escape(s) for s in series)
    return rf"(?:{alt})\.\d{{3}}" + (r"(?:-\d+)?" if with_part else "")


def spec_reference_regex(prefix: str = "", suffix: str = "", flags: int = 0) -> re.Pattern:
    """spec 번호를 캡처하는 컴파일된 정규식 (prefix/suffix 는 호출부 문맥)."""
    return re.compile(rf"{prefix}({spec_number_pattern()}){suffix}", flags)


if __name__ == "__main__":
    reg = specs()
    print(f"SoT: {SPEC_CHAPTER_MAP_PATH}")
    print(f"registered specs      : {len(reg)} (in_corpus {sum(1 for e in reg.values() if e.get('in_corpus'))})")
    print(f"with chapters         : {sum(1 for e in reg.values() if e.get('chapters'))}")
    print(f"series                : {spec_series()}  pattern={spec_number_pattern()}")
    print(f"capability spec       : {capability_spec()} → {collection_for_spec(capability_spec())}")
    print(f"rrc spec              : {rrc_spec()} → {collection_for_spec(rrc_spec(), kind='asn1_chunks')}")
    for role in sorted({e.get("role") for e in reg.values() if e.get("role")}):
        print(f"  role={role:11s} n={len(specs_with_role(role))}")
