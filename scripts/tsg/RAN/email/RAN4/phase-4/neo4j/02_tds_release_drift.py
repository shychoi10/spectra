#!/usr/bin/env python3
"""02_tds_release_drift.py — E-4 TDS(release-변형 절 드리프트) 산출 + anchored 교집합 (RAN4)

Spec: docs/tsg/RAN/email/RAN4/phase-4/design-spec/anchor_health_spec.md
      §7(TDS 계약: 그룹 = ran4_ts_sections (spec, 절, chunkIndex); TDS = release 순 정렬한
      인접 변형 벡터 쌍의 1−cos 수열, 크기 2 = 단일값·≥3 = 수열+평균; 입력 = 저장 벡터만,
      신규 임베딩 0; anchored 교집합 = section 채널 candidate 절 ∩ 다중-변형 그룹을
      sectionId 대조로 산출; Spec 허브에는 절-수준 TDS 미적용 — 축 혼용 금지)
      §3-3(θ_drift 는 본 산출 분포에서 후속 도출 — 여기서는 분포·원값 기록만, 판정 없음)
      §9(LLM·임베딩 0) §10(두 TTL·Qdrant·Neo4j 전부 무변경 — 본 스크립트는 읽기 전용)
Ontology: ontology/schema/email-ontology.ttl (E층 분리 — D `ontology/schema/tdoc-ontology.ttl` FROZEN.
      본 스크립트는 어떤 저장소에도 쓰기 없음: Qdrant scroll + Neo4j 읽기 → JSON 산출)
Cycle: Email Layer E-4 S3 — Script ②
배경: 같은 절의 인접 release 변형에서 저장 벡터의 1−cos를 계산한다. 값이 클수록
      본문 임베딩의 방향 차이가 크며, 실제 개정 내용은 해당 원문을 대조해 확인한다.
      θ_drift(§3-3)는 후속 단계에서 이 분포를 이용해 도출한다. 이 스크립트는 각 쌍의 값과
      분포를 기록하며, 앵커 상태를 변경하지 않는다. 교집합을 구할 때 release가 포함된
      Neo4j sectionId는 release 성분을 제거해 Qdrant의 release 공통 식별자와 대조한다.
      `_v2Split`이 표시된 재분할 청크, 동일 release-span의 중복 끝점, 겹치는 release-span은
      §7-1의 release 변형 간 정렬 전제를 확인할 수 없어 TDS 분포에서 제외한다.
      제외된 쌍도 원값과 사유를 기록한다. 중복 적재 여부와 실제 원인은 원문·적재 이력으로
      별도 확인하며, 과거 개발 환경의 분석을 현재 WG의 실측 결과로 사용하지 않는다.
사용: python3 scripts/tsg/RAN/email/RAN4/phase-4/neo4j/02_tds_release_drift.py
      (Qdrant 6333 + Neo4j RAN4 필요 · 읽기 전용 · 재실행 결정론 동일 산출)
재비준: ... 02_tds_release_drift.py --ratify-tds --basis "<왜 다시 비준하는가>"
      (벡터 없는 읽기 전용 scroll 로 tds 절(points · groups · multi_groups · all_pairs)만 다시 재서
      비준 계약에 새 기록을 덧붙이고 끝낸다 — 산출 · 그래프 쓰기 0, 옛 기록은 그대로 남는다)
LLM 호출: 없음 (임베딩 포함 외부 API 호출 0 — Spec §9; 벡터는 기저장분 scroll 재사용)

## Changelog
- 1.2.1: EXPECTED_* 주석을 계약 `tds` 절과 measure_tds_section() 을 가리키게 고쳤다 — 옛 주석은 scroll point 수인 값을
  원본 자료의 고유 chunkId 수라고 적었다. 값과 게이트는 바꾸지 않았다.
- 1.2.0: `--ratify-tds --basis` 재비준 경로(scope_contract.ratify 공통 경로)를 추가했다 — 그룹화를
  `group_points` 로 떼어 본 실행과 재측정이 같은 규칙을 쓴다. [5] Neo4j 세션을 READ 로 열었다.
- 1.1.0: EXPECTED_* 계약치를 코드 리터럴 대신 docs 의 비준 계약(ratified_scope_contract.json, `tds` 절)에서 읽는다 — 값은 바꾸지 않았다.
- 1.0.0: 최초 작성.
"""
from __future__ import annotations

__version__ = "1.2.1"

import argparse
import importlib.util
import json
import math
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from neo4j import READ_ACCESS, GraphDatabase

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 인증 정보는 공용 credentials 모듈에서 읽는다. 프로세스 환경변수가 우선하며,
# 값이 없으면 현재 작업 소스 루트의 .env를 사용한다.
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402

# 실측 계약치의 정본 = docs 의 비준 계약(scope_contract.contract_path) 한 벌이다 — 아래 EXPECTED_* 는
# 그 계약의 현재 절을 읽을 뿐 수치를 코드에 다시 적지 않는다(리터럴은 두 번째 정본이 되어 갈린다).
# 불일치 = 코퍼스 변동이므로 spec 재검증 후 재비준이 먼저다.
_CONTRACT_SRC = (axis.tree_path("scripts", tsg="RAN", track="email", root=_ROOT)
                 / "common" / "phase-4" / "scope_contract.py")
_spec = importlib.util.spec_from_file_location("email_e4_scope_contract", _CONTRACT_SRC)
scope_contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scope_contract)
WG = "RAN4"
QDRANT = "http://localhost:6333"
COLLECTION = "ran4_ts_sections"
NEO4J_URI = axis.bolt_uri("RAN4")
NEO4J_AUTH = credentials.neo4j_auth()
STATS_PATH = _ROOT / "logs/tsg/RAN/email/RAN4/phase-4/s3_tds_stats.json"

if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    _TDS, _TDS_META = scope_contract.current(WG, "tds")
# 계약치는 비준 계약(ratified_scope_contract.json)의 `tds` 절이 정본이다 — 값의 정의와 재는 법은
# measure_tds_section() 이 정한다: points = COLLECTION 을 필터 없이 scroll 한 point 수,
# 나머지 셋은 그 point 를 group_points() 로 묶어 잰 값이다. 불일치 = 코퍼스 변동이므로 spec 재검증이 먼저다.
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_POINTS = _TDS["points"]
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_GROUPS = _TDS["groups"]
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_MULTI_GROUPS = _TDS["multi_groups"]
if not globals().get("_EMAIL_E4_MEASUREMENT_ONLY", False):
    EXPECTED_ALL_PAIRS = _TDS["all_pairs"]  # S0 §8 실측 = 그룹당 C(n,2) 총합(전체 쌍) — 인접쌍과 별개

sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-4"))
from tds_engine import (  # noqa: E402
    TdsSettings, TdsServices, build_tds, scroll_points, measure_tds,
    rel_span, one_minus_cos, nearest_rank, canonical_sid, group_points,
    _REL_RE, _SID_RELKEY_RE, CY_ANCHORED_SECTIONS,
)


def scroll_all_points(with_vector: bool = True):
    return scroll_points(QDRANT, COLLECTION, with_vector=with_vector,
                         urlopen=urllib.request.urlopen)


def measure_tds_section():
    return measure_tds(COLLECTION, scroll=scroll_all_points, group=group_points)


def ratify_tds(basis: str) -> dict:
    value, measure = measure_tds_section()
    run_ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    entry = scope_contract.ratify(
        WG, {"tds": value}, script=f"{Path(__file__).name} {__version__}",
        kind="재측정 — 읽기 전용 Qdrant scroll(벡터 없음)", basis=basis,
        ratified_run=run_ts, measure={"tds": measure})
    print("[ratify] 산출 · 그래프 쓰기 0 — 본 실행은 재비준 뒤 옵션 없이 한다")
    return entry


RATIFY_SECTIONS = {"tds": "tds 절(points · groups · multi_groups · all_pairs)을 읽기 전용 scroll 로 다시 잰다"}


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=f"E-4 TDS 산출 + anchored 교집합 ({WG})")
    scope_contract.add_ratify_args(ap, RATIFY_SECTIONS)
    args = ap.parse_args(argv)
    args.ratify = scope_contract.selected_sections(ap, args, RATIFY_SECTIONS)
    return args


def main(argv=None):
    scope_contract.require_execution(globals())
    args = parse_args(argv)
    if args.ratify:
        ratify_tds(args.basis)
        return
    settings = TdsSettings(
        root=_ROOT, collection=COLLECTION, output=STATS_PATH,
        uri=NEO4J_URI, auth=NEO4J_AUTH,
        expected_points=EXPECTED_POINTS, expected_groups=EXPECTED_GROUPS,
        expected_multi_groups=EXPECTED_MULTI_GROUPS, expected_all_pairs=EXPECTED_ALL_PAIRS,
        script=Path(__file__).name, version=__version__,
    )
    services = TdsServices(
        scroll=scroll_all_points, group=group_points, cosine_distance=one_minus_cos,
        percentile=nearest_rank, canonical_sid=canonical_sid,
        open_driver=GraphDatabase.driver, publish=write_json_atomic,
    )
    return build_tds(settings, services)


if __name__ == "__main__":
    main()
