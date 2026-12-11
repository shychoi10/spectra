#!/usr/bin/env python3
"""01_validate_email_cq.py — E층(이메일 심의) RAN4 Phase-1 KG-stage CQ 게이트 검증 (S4)

Spec: docs/tsg/RAN/email/RAN4/phase-1/design-spec/email_ontology_specs(Email_thread).md
Ontology: ontology/schema/email-ontology.ttl — D tdoc-ontology.ttl 동결
Cycle: Email Layer E / E-1 / S4 (결과검수 게이트)
배경:
    E층 self-judging CQ 18개(구조무결성 7 + 참여자정체성 5 + easy앵커 6)를
    Neo4j RAN4(bolt://localhost:7690, 공유 인스턴스)에 직접 실행. D층 CQ 러너
    (01_validate_cq_cypher.py)는 PASS=행-존재 판정이라 self-judging boolean
    (actual/expected/pass 컬럼)을 못 읽으므로 별도 러너가 필요(중복 아님).
    각 CQ cypher는 `pass` 컬럼(boolean)을 반환 → 그 값으로 PASS/FAIL 판정.
    §3.5 게이트: N/N(전건) PASS 아니면 exit 1 (다음 단계 금지). N = 데이터셋 크기
    파생(하드코딩 없음) — 세트 크기가 바뀌어도 게이트가 자동 정합.
사용: python3 scripts/tsg/RAN/email/RAN4/phase-1/validation/01_validate_email_cq.py
LLM 호출: 없음

## Changelog
- 1.0.1: CQ 개수를 데이터셋에서 파생(헤더 print 하드코딩 제거). E-CQ2-5(맨 FK 부활
  감지) 추가로 세트가 17→18로 커진 계기 — 개수 리터럴이 다시 stale 되지 않도록 일반화.
"""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

__version__ = "1.0.1"

# scripts/tsg/RAN/email/RAN4/phase-1/validation/ 에서 .git 보유 조상 = 저장소 루트
PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())

# 자격증명의 정본은 저장소 루트의 `.env` 한 벌이고, 그것을 읽는 자리도 한 곳이다.
# 자리마다 평문 대신값을 두면 그 대신값이 곧 두 번째 정본이 되어 정본이 갈린다.
_SCRIPTS_COMMON = PROJECT_ROOT / "scripts" / "common"
if str(_SCRIPTS_COMMON) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_COMMON))
from common import credentials, axis  # noqa: E402

URI = axis.bolt_uri("RAN4")

LOG_DIR = PROJECT_ROOT / "logs" / "tsg" / "RAN" / "email" / "RAN4" / "phase-1"
CQ_DATASET_PATH = LOG_DIR / "cq_test_dataset.json"
OUTPUT_PATH = LOG_DIR / "cq_cypher_results.json"


_COMMON_PHASE = PROJECT_ROOT / "scripts/tsg/RAN/email/common/phase-1"
if str(_COMMON_PHASE) not in sys.path:
    sys.path.insert(0, str(_COMMON_PHASE))
from email_cq import load_questions, run_validation as _run_validation  # noqa: E402


def load_cq_dataset() -> list[dict]:
    return load_questions(CQ_DATASET_PATH)


def run_validation() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    return _run_validation(
        wg="RAN4", root=PROJECT_ROOT, dataset=CQ_DATASET_PATH,
        output=OUTPUT_PATH, version=__version__,
        connect=lambda: GraphDatabase.driver(URI, auth=credentials.neo4j_auth()),
    )


if __name__ == "__main__":
    sys.exit(run_validation())
