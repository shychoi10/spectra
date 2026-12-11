#!/usr/bin/env python3
"""01_injection_manifest.py — E-5 질의 시점 주입 파라미터 매니페스트 (RAN3)

Spec: docs/tsg/RAN/email/RAN3/phase-5/design-spec/anchor_injection_spec.md
      §3.3(θ = E-4 manifest 재사용, 하드코딩 금지 — 재계산·재도출 X)
      §3.4(top-k = incoming ANCHORS fan-out 분포 + context 예산 도출, 임의 숫자 금지)
      §4.1(4키 사전식 정렬; easy relevance 상수 1.0 = §0.2 B4 퇴화)
      §9.3(top-k 정책 = 사용자 결정 영역; "분리 주입" 결정 하 easy=독립 small cap)
Ontology: ontology/schema/email-ontology.ttl (E층 — D `ontology/schema/tdoc-ontology.ttl` FROZEN).
      본 스크립트는 ANCHORS 엣지 속성(state·channel·relevance_score)만 읽어 easy
      fan-out 분포를 측정한다 — 어떤 저장소에도 쓰기 0(Neo4j/Qdrant write 0).

주입 파라미터 3원(전부 데이터-도출, 코드 리터럴 0):
  (1) hard 의미 3채널 θ_approve  ← E-4 s3_theta_manifest.json (재사용, §3.3)
  (2) hard per-channel p99 cap + 전역 top-k  ← S2 s2_anchor_inventory.json (§3.4)
  (3) easy per-Spec cap  ← 본 스크립트가 live 측정한 EmailThread→Spec active fan-out
      분포의 중심경향(p50). hard 는 relevance 랭킹으로 고가치 꼬리를 capture(p99)하나
      easy 는 relevance 상수 1.0(B4 퇴화)이라 고가치 꼬리 근거 부재 → budget = 중심경향
      (§3.4 "context 예산"). recency(latestDate) 랭킹으로 상위 cap 만 주입.

산출 = logs/tsg/RAN/email/RAN3/phase-5/s3_injection_manifest.json
읽기 전용(§10). 질의 시점 주입 모듈(deliberation_context.py)이 본 매니페스트만 로드한다.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from neo4j import READ_ACCESS, GraphDatabase

_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

import sys
# 자격증명은 공통 헬퍼로 읽는다. 프로세스 환경변수를 우선하고,
# 값이 없으면 루트 `.env`를 확인한다. 호출부에 평문 기본값을 두지 않는다.
_SCRIPTS_COMMON = _ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402
from common.atomic_io import write_json_atomic  # noqa: E402
E4_THETA = _ROOT / "logs/tsg/RAN/email/RAN3/phase-4/s3_theta_manifest.json"
S2_INV = _ROOT / "logs/tsg/RAN/email/RAN3/phase-5/verification/s2_anchor_inventory.json"
OUT_PATH = _ROOT / "logs/tsg/RAN/email/RAN3/phase-5/s3_injection_manifest.json"

NEO4J_URI = axis.bolt_uri("RAN3")
NEO4J_AUTH = credentials.neo4j_auth()


sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-5"))
from email_injection_build import (  # noqa: E402
    InjectionSettings, build_manifest, SEM_CHANNELS, _pct, _measure_easy_fanout,
)


def main():
    settings = InjectionSettings(
        root=_ROOT, wg="RAN3", theta=E4_THETA, output=OUT_PATH,
        uri=NEO4J_URI, auth=NEO4J_AUTH,
    )
    return build_manifest(settings, S2_INV, open_driver=GraphDatabase.driver,
                          publish=write_json_atomic, measure_easy=_measure_easy_fanout)


if __name__ == "__main__":
    main()
