#!/usr/bin/env python3
"""00_anchor_inventory.py — E-5 S2 앵커 인벤토리 실측 (RAN2)

Spec: docs/tsg/RAN/email/RAN2/phase-5/design-spec/anchor_injection_spec.md §3.4
      (top-k = incoming ANCHORS fan-out 분포에서 도출 — 임의 숫자 금지).
Ontology: ontology/schema/email-ontology.ttl (E층). ANCHORS 엣지 속성만 읽음(Neo4j write 0, LLM 0).

주입 매니페스트 생성 코드(01_injection_manifest.py)가 소비하는 fan-out 분포 계약을 KG 에서
직접 측정한다. 두 소비 키:
  - fanout_by_channel_theta.<ch>.p99   : hard 채널별 θ 통과 후보의 target 당 degree p99
                                         (state=candidate ∧ relevance_score≥θ_approve[ch])
  - fanout_semantic_candidate_all.p99  : 3 의미채널 candidate 전체(θ 미적용)의 target 당 degree p99
θ_approve 는 E-4 s3_theta_manifest.json 재사용(재계산 금지, §3.3 정합).

산출 = logs/tsg/RAN/email/RAN2/phase-5/verification/s2_anchor_inventory.json
읽기 전용. deliberation_context.py 는 본 파일을 직접 읽지 않음(01_injection_manifest.py 경유).
"""
from __future__ import annotations

import json
import math
from collections import Counter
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
E4_THETA = _ROOT / "logs/tsg/RAN/email/RAN2/phase-4/s3_theta_manifest.json"
OUT_PATH = _ROOT / "logs/tsg/RAN/email/RAN2/phase-5/verification/s2_anchor_inventory.json"

NEO4J_URI = axis.bolt_uri("RAN2")
NEO4J_AUTH = credentials.neo4j_auth()


sys.path.insert(0, str(_ROOT / "scripts/tsg/RAN/email/common/phase-5"))
from email_injection_build import (  # noqa: E402
    InjectionSettings, build_inventory, SEM_CHANNELS, _pct, _fanout_dist, grouped_counts,
)


def main():
    settings = InjectionSettings(
        root=_ROOT, wg="RAN2", theta=E4_THETA, output=OUT_PATH,
        uri=NEO4J_URI, auth=NEO4J_AUTH,
    )
    return build_inventory(settings, open_driver=GraphDatabase.driver,
                           publish=write_json_atomic, fanout=_fanout_dist)


if __name__ == "__main__":
    main()
